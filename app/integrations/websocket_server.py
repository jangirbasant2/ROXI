"""Lightweight WebSocket + HTTP server for ROXI multi-personality digital identity and connectivity.

Provides:
- GET / → Interactive Multi-Personality Desktop HUD (app/ui/web/index.html)
- GET /health → backend + AI service status
- Static asset serving from app/ui/web/ and assets/avatars/
- Specialized AI companion ecosystem (Rex, Aria, Eva, Victor)
- Automatic intent-based companion routing and manual selection
- Avatar appearance modes (Character, Orb, Off)
- Real-time WS endpoint (/ws) for:
  * Hardware telemetry broadcasting (CPU, RAM, GPU, VRAM)
  * Real-time streaming LLM tokens (Thinking-filtered)
  * Multi-voice synthesis audio transmission (base64 MP3)
  * Assistant state synchronization (IDLE, LISTENING, THINKING, SPEAKING, EXECUTING, SUCCESS, ERROR)
  * Tool execution audit events
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from aiohttp import web, WSMsgType

from app.core.config import PROJECT_ROOT, settings
from app.core.logger import get_logger
from app.models.router import ModelRouter
from app.personalities import personality_manager
from app.voice import RealTimeVoiceSession, get_voice_command_dispatcher
from app.voice.profiles import get_voice_studio
from app.models.gpu_manager import get_gpu_manager
from app.coding.trainer import get_model_trainer

log = get_logger("integrations.websocket_server")

# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────

WEB_HOST = os.getenv("WS_HOST", "127.0.0.1")  # change to "0.0.0.0" for LAN
WEB_PORT = int(os.getenv("WS_PORT", "8765"))
# WS auth token — optional in local dev.
WS_AUTH_TOKEN = os.getenv("WS_AUTH_TOKEN", "").strip()
WEB_DIR = Path(__file__).resolve().parent.parent / "ui" / "web"
AVATARS_DIR = PROJECT_ROOT / "assets" / "avatars"

# ──────────────────────────────────────────────
# Shared state
# ──────────────────────────────────────────────

ws_connections: set[web.WebSocketResponse] = set()
ws_lock = asyncio.Lock()
global_router = ModelRouter()
voice_session = RealTimeVoiceSession(router=global_router)
voice_command_dispatcher = get_voice_command_dispatcher()


# ──────────────────────────────────────────────
# Telemetry
# ──────────────────────────────────────────────

def get_system_telemetry() -> dict[str, Any]:
    """Collects real-time host CPU, RAM, GPU, and VRAM metrics."""
    cpu = 0.0
    ram = 0.0
    try:
        import psutil
        cpu = round(psutil.cpu_percent(interval=None), 1)
        ram = round(psutil.virtual_memory().percent, 1)
    except Exception as e:
        log.debug("psutil telemetry unavailable: %s", e)

    gpu = 0
    vram = "N/A"
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
            text=True,
            timeout=1.5,
            stderr=subprocess.DEVNULL,
        ).strip()
        parts = [x.strip() for x in out.split(",")]
        if len(parts) >= 3:
            gpu = int(parts[0])
            used_mb = float(parts[1])
            tot_mb = float(parts[2])
            vram = f"{used_mb / 1024:.1f}/{tot_mb / 1024:.1f} GB"
    except Exception:
        pass

    return {
        "type": "roxi:system_stats",
        "cpu": cpu,
        "ram": ram,
        "gpu": gpu,
        "vram": vram,
        "model": settings.ollama_model,
        "personality": personality_manager.active_id,
        "avatar_mode": personality_manager.avatar_mode,
        "routing_mode": personality_manager.routing_mode,
        "timestamp": time.time(),
    }


async def _telemetry_loop() -> None:
    """Background task to broadcast telemetry to all connected clients."""
    while True:
        try:
            if ws_connections:
                stats = get_system_telemetry()
                _broadcast_to_all(stats)
        except asyncio.CancelledError:
            break
        except Exception as e:
            log.debug("Telemetry loop error: %s", e)
        await asyncio.sleep(1.5)


# ──────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────

def _auth_ws(handler):
    """Decorator that checks auth for WS connections if token configured."""
    async def wrapped(request: web.Request):
        token = (
            request.query.get("token")
            or (request.headers.get("X-Auth-Token") or "").strip()
        )
        if not WS_AUTH_TOKEN:
            return await handler(request)
        if token == WS_AUTH_TOKEN:
            return await handler(request)
        return web.Response(text="Unauthorized", status=401)
    return wrapped


def _broadcast_to_all(message: str | dict) -> None:
    """Send a message to all connected WS clients."""
    payload = json.dumps(message) if isinstance(message, dict) else message
    dead: list[web.WebSocketResponse] = []
    for ws in list(ws_connections):
        try:
            asyncio.create_task(ws.send_str(payload))
        except Exception:
            dead.append(ws)
    for ws in dead:
        ws_connections.discard(ws)


# ──────────────────────────────────────────────
# HTTP Endpoints
# ──────────────────────────────────────────────

async def _health(request: web.Request) -> web.Response:
    """GET /health → backend + AI service status."""
    from app.models.ollama_provider import OllamaProvider

    ollama = OllamaProvider()
    ollama_ok = ollama.is_available()

    info = {
        "status": "ok",
        "backend": "local-ollama",
        "model": settings.ollama_model,
        "ollama_available": ollama_ok,
        "workspace": str(settings.workspace),
        "personality": personality_manager.active_id,
        "avatar_mode": personality_manager.avatar_mode,
        "timestamp": time.time(),
    }
    if not ollama_ok:
        info["note"] = "Ollama not reachable at " + settings.ollama_host

    return web.json_response(info)


async def _index_handler(request: web.Request) -> web.FileResponse | web.Response:
    """GET / → Serve the ROXI Multi-Personality Desktop HUD."""
    index_file = WEB_DIR / "index.html"
    if not index_file.is_file():
        return web.Response(text="ROXI Digital Face UI not found. Expected at app/ui/web/index.html", status=404)
    return web.FileResponse(index_file)


async def _dashboard_handler(request: web.Request) -> web.FileResponse | web.Response:
    """GET /dashboard → Serve the ROXI Workstation Dashboard."""
    f = WEB_DIR / "dashboard.html"
    return web.FileResponse(f) if f.is_file() else await _index_handler(request)


async def _personality_studio_handler(request: web.Request) -> web.FileResponse | web.Response:
    """GET /personality-studio → Serve the ROXI Personality Studio."""
    f = WEB_DIR / "personality-studio.html"
    return web.FileResponse(f) if f.is_file() else await _index_handler(request)


async def _settings_handler(request: web.Request) -> web.FileResponse | web.Response:
    """GET /settings → Serve the ROXI System Settings."""
    f = WEB_DIR / "settings.html"
    return web.FileResponse(f) if f.is_file() else await _index_handler(request)


async def _telegram_handler(request: web.Request) -> web.FileResponse | web.Response:
    """GET /telegram → Serve the ROXI Telegram Server Control."""
    f = WEB_DIR / "telegram.html"
    return web.FileResponse(f) if f.is_file() else await _index_handler(request)


# ──────────────────────────────────────────────
# WebSocket Message Processing
# ──────────────────────────────────────────────

async def _process_user_message(ws: web.WebSocketResponse, user_text: str) -> None:
    """Process incoming user prompt: route model, stream tokens, and synthesize voice response."""
    from app.models.base import ChatMessage
    from app.models.router import ModelRouter
    from app.memory.profile import owner_block

    user_text = (user_text or "").strip()
    if not user_text:
        return

    log.info("WS user prompt: %s (Current: %s, Mode: %s)", user_text[:120], personality_manager.active_id, personality_manager.routing_mode)

    # 1. Automatic Intent-Based Routing (if in auto mode)
    active_dict, routing_reason, was_switched = personality_manager.auto_route(user_text)
    if was_switched:
        log.info("Query auto-routed to %s: %s", personality_manager.active_id, routing_reason)
        _broadcast_to_all({
            "type": "roxi:personality_changed",
            "active": active_dict,
            "routing_reason": routing_reason,
            "auto_routed": True,
        })

    # 2. State: THINKING
    await ws.send_str(json.dumps({
        "type": "roxi:state",
        "state": "thinking",
        "personality": personality_manager.active_id,
        "routing_reason": routing_reason,
    }))

    # 2. Check for image generation intent
    img_match = re.search(
        r"^\s*(?:generate|create|draw|make)\s+(?:an?\s+)?image\s+(?:of\s+)?(.+)",
        user_text,
        re.IGNORECASE,
    )
    if img_match:
        prompt = img_match.group(1).strip()
        await ws.send_str(json.dumps({"type": "roxi:state", "state": "executing"}))
        await ws.send_str(json.dumps({
            "type": "roxi:tool_event",
            "tool": "image_generate",
            "status": "RUNNING",
            "detail": f"Prompt: {prompt[:80]}",
        }))
        try:
            from app.media.imagegen import generate_image
            # Run in worker thread to prevent blocking event loop
            img_path = await asyncio.to_thread(generate_image, prompt)
            reply = f"I've generated your image and saved it locally to:\n`{img_path}`"
            await ws.send_str(json.dumps({
                "type": "roxi:tool_event",
                "tool": "image_generate",
                "status": "SUCCESS",
                "detail": f"Saved {img_path.name}",
            }))
            await ws.send_str(json.dumps({
                "type": "roxi:response",
                "text": reply,
                "model": "pollinations-flux",
                "provider": "cloud",
            }))
            await ws.send_str(json.dumps({"type": "roxi:state", "state": "success"}))
            # Synthesize short voice confirmation
            await _synthesize_and_send_voice(ws, f"I have generated your image for {prompt[:60]}.")
            return
        except Exception as img_err:
            log.error("Image generation failed in WS: %s", img_err)
            await ws.send_str(json.dumps({
                "type": "roxi:tool_event",
                "tool": "image_generate",
                "status": "ERROR",
                "detail": str(img_err),
            }))
            await ws.send_str(json.dumps({"type": "error", "message": f"Image generation failed: {img_err}"}))
            await ws.send_str(json.dumps({"type": "roxi:state", "state": "error"}))
            return

    # Check for direct computer control commands first
    if voice_command_dispatcher.is_computer_command(user_text):
        await ws.send_str(json.dumps({"type": "roxi:state", "state": "executing"}))
        cmd_res = await asyncio.to_thread(voice_command_dispatcher.execute_voice_command, user_text)
        if cmd_res:
            reply_text = cmd_res.get("speech", "Done.")
            await ws.send_str(json.dumps({
                "type": "roxi:response",
                "text": reply_text,
                "model": "command_engine",
                "provider": "local",
                "verified": cmd_res.get("verified", False),
            }))
            await _synthesize_and_send_voice(ws, reply_text)
            await ws.send_str(json.dumps({"type": "roxi:state", "state": "idle"}))
            return

    # 3. Model routing and response streaming with Personality System Prompt Injection
    router = global_router
    mode = router.detect_mode(user_text)
    mode_instruction = router.get_mode_instruction(user_text)
    chosen_model = router.select_local_model(user_text)

    # Dynamic system prompt based on active personality and rebel mode
    pers_prompt = personality_manager.get_system_prompt()
    owner_info = owner_block()
    system_instruction = f"{pers_prompt}\n\n{owner_info}\n\n{mode_instruction}".strip()

    recent_history = personality_manager.get_transcript(limit=10)
    transcript = [ChatMessage(role="system", content=system_instruction)]
    for m in recent_history:
        transcript.append(ChatMessage(role=m["role"], content=m["content"]))
    transcript.append(ChatMessage(role="user", content=user_text))

    full_text = ""
    provider_name = "ollama"

    try:
        def _get_stream():
            return list(router.stream_chat(transcript, user_text=user_text))

        # Stream tokens with low latency
        chunks = await asyncio.to_thread(_get_stream)
        for chunk in chunks:
            if chunk:
                await ws.send_str(json.dumps({"type": "roxi:token", "text": chunk}))
                full_text += chunk
                await asyncio.sleep(0.01)  # allow UI frame render

        if not full_text.strip():
            # Fallback to direct chat if stream yielded empty
            res = await asyncio.to_thread(router.chat, transcript, user_text=user_text)
            full_text = res.text
            chosen_model = getattr(res, "model", chosen_model)
            provider_name = getattr(res, "provider", provider_name)

        # Store in companion's isolated conversation memory
        personality_manager.add_transcript_message(personality_manager.active_id, "user", user_text)
        personality_manager.add_transcript_message(personality_manager.active_id, "assistant", full_text)

        await ws.send_str(json.dumps({
            "type": "roxi:response",
            "text": full_text,
            "model": chosen_model,
            "provider": provider_name,
            "personality": personality_manager.active_id,
            "routing_reason": routing_reason,
        }))
    except Exception as e:
        log.error("Error processing chat in WS: %s", e, exc_info=True)
        await ws.send_str(json.dumps({"type": "error", "message": str(e)}))
        await ws.send_str(json.dumps({"type": "roxi:state", "state": "error"}))
        return

    # 4. Voice Response Synthesis (TTS with personality prosody)
    if full_text.strip():
        await _synthesize_and_send_voice(ws, full_text)


async def _synthesize_and_send_voice(ws: web.WebSocketResponse, text: str) -> None:
    """Synthesize text into high-bitrate MP3 using active personality voice parameters."""
    from app.integrations.voice import speak_to_mp3

    await ws.send_str(json.dumps({"type": "roxi:state", "state": "speaking"}))
    media_dir = PROJECT_ROOT / "data" / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    out_mp3 = media_dir / f"ws_reply_{int(time.time() * 1000)}.mp3"

    try:
        spoken_sample = text[:350] if len(text) > 350 else text
        voice_name, rate, pitch, volume = personality_manager.get_voice_params(spoken_sample)

        await asyncio.to_thread(
            speak_to_mp3,
            spoken_sample,
            out_mp3,
            voice=voice_name,
            rate=rate,
            pitch=pitch,
            volume=volume,
        )

        if out_mp3.is_file() and out_mp3.stat().st_size > 0:
            b64_audio = base64.b64encode(out_mp3.read_bytes()).decode("ascii")
            await ws.send_str(json.dumps({
                "type": "roxi:audio",
                "audio_base64": b64_audio,
                "personality": personality_manager.active_id,
            }))
        else:
            await ws.send_str(json.dumps({"type": "roxi:state", "state": "idle"}))
    except Exception as e:
        log.warning("Voice synthesis in WS failed: %s", e)
        await ws.send_str(json.dumps({"type": "roxi:state", "state": "idle"}))
    finally:
        out_mp3.unlink(missing_ok=True)


async def _ws_handler(request: web.Request) -> web.WebSocketResponse:
    """Handle a single WS connection with real-time bidirectional communication."""
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    async with ws_lock:
        ws_connections.add(ws)

    log.info("WS client connected. Total connections: %d", len(ws_connections))

    # Send initial status & personality catalog
    try:
        await ws.send_str(json.dumps({"type": "roxi:state", "state": "idle"}))
        await ws.send_str(json.dumps({
            "type": "roxi:personality_init",
            "personalities": personality_manager.list_personalities(),
            "active": personality_manager.get_active_personality(),
            "routing_mode": personality_manager.routing_mode,
        }))
        # Security & Autonomous Task initial state
        try:
            from app.security.gateway import get_security_gateway
            from app.tasks.store import get_task_store
            gw = get_security_gateway()
            t_store = get_task_store()
            await ws.send_str(json.dumps({
                "type": "roxi:security_state",
                "emergency_stop": gw.is_emergency_stop_active,
            }))
            await ws.send_str(json.dumps({
                "type": "roxi:tasks_init",
                "tasks": [t.to_dict() for t in t_store.list_all()[:15]],
            }))
        except Exception as init_sec_err:
            log.debug("Initial security/task state send failed: %s", init_sec_err)

        await ws.send_str(json.dumps(get_system_telemetry()))
        await ws.send_str(json.dumps({
            "type": "roxi:intelligence_mode",
            "mode": global_router.intelligence_mode,
        }))
        await ws.send_str(json.dumps({
            "type": "roxi:voice_session_status",
            "active": voice_session.active,
            "state": voice_session.state,
        }))
        studio = get_voice_studio()
        await ws.send_str(json.dumps({
            "type": "roxi:voice_profiles",
            "profiles": studio.list_voice_profiles(),
            "active_profile": studio.get_active_profile(),
        }))
    except Exception:
        pass

    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                raw = msg.data.strip()
                if not raw:
                    continue

                payload = None
                try:
                    payload = json.loads(raw)
                except Exception:
                    payload = None

                if isinstance(payload, dict):
                    msg_type = payload.get("type", "")

                    if msg_type == "chat:message":
                        user_text = payload.get("text", "")
                        await _process_user_message(ws, user_text)

                    elif msg_type in ("chat:voice", "voice:audio_stream"):
                        # Voice recording from browser mic or stream chunk
                        b64_audio = payload.get("audio_base64", "")
                        if b64_audio:
                            try:
                                raw_bytes = base64.b64decode(b64_audio)

                                async def _send_to_ws(d: dict[str, Any]):
                                    try:
                                        await ws.send_str(json.dumps(d))
                                    except Exception:
                                        pass

                                pid = personality_manager.active_id
                                vcfg = personality_manager._voices.get(pid, {})
                                voice_tuple = (
                                    vcfg.get("voice_en", "en-US-ChristopherNeural"),
                                    vcfg.get("rate", "+0%"),
                                    vcfg.get("pitch", "+0Hz"),
                                    vcfg.get("volume", "+0%"),
                                )
                                pers_prompt = personality_manager.get_system_prompt()
                                owner_info = owner_block()
                                system_instruction = f"{pers_prompt}\n\n{owner_info}".strip()

                                await voice_session.process_voice_audio(
                                    raw_bytes,
                                    send_fn=_send_to_ws,
                                    system_instruction=system_instruction,
                                    voice_params=voice_tuple,
                                )
                            except Exception as v_err:
                                log.error("Voice processing error: %s", v_err)
                                await ws.send_str(json.dumps({"type": "error", "message": f"Voice processing failed: {v_err}"}))
                                await ws.send_str(json.dumps({"type": "roxi:state", "state": "idle"}))

                    # Live Voice Session & Conversational Mode Controls
                    elif msg_type == "voice:start_session":
                        voice_session.start_session()
                        _broadcast_to_all({
                            "type": "roxi:voice_session_status",
                            "active": voice_session.active,
                            "state": voice_session.state,
                            "mode": global_router.intelligence_mode,
                        })

                    elif msg_type == "voice:end_session":
                        voice_session.end_session()
                        _broadcast_to_all({
                            "type": "roxi:voice_session_status",
                            "active": voice_session.active,
                            "state": voice_session.state,
                            "mode": global_router.intelligence_mode,
                        })

                    elif msg_type == "voice:interrupt":
                        res = voice_session.interrupt()
                        _broadcast_to_all({
                            "type": "roxi:voice_state",
                            "state": "interrupted",
                            "latency_ms": res.get("latency_ms", 0),
                        })

                    elif msg_type == "voice:set_mode":
                        mode = payload.get("mode", "fast")
                        global_router.set_intelligence_mode(mode)
                        voice_session.router.set_intelligence_mode(mode)
                        _broadcast_to_all({
                            "type": "roxi:intelligence_mode",
                            "mode": global_router.intelligence_mode,
                        })

                    # Voice Profile Studio Events
                    elif msg_type == "voice_profile:list":
                        studio = get_voice_studio()
                        await ws.send_str(json.dumps({
                            "type": "roxi:voice_profiles",
                            "profiles": studio.list_voice_profiles(),
                            "active_profile": studio.get_active_profile(),
                        }))

                    elif msg_type == "voice_profile:create":
                        name = payload.get("name", "Custom Voice")
                        desc = payload.get("description", "")
                        wav_b64 = payload.get("wav_base64", "")
                        fallback = payload.get("fallback_voice", "en-IN-NeerjaNeural")

                        if wav_b64:
                            try:
                                wav_bytes = base64.b64decode(wav_b64)
                                studio = get_voice_studio()
                                new_prof = studio.create_voice_profile(
                                    name=name,
                                    wav_bytes=wav_bytes,
                                    description=desc,
                                    fallback_voice=fallback,
                                )
                                _broadcast_to_all({
                                    "type": "roxi:voice_profile_created",
                                    "profile": new_prof,
                                    "profiles": studio.list_voice_profiles(),
                                })
                            except Exception as c_err:
                                await ws.send_str(json.dumps({"type": "error", "message": f"Profile creation failed: {c_err}"}))

                    elif msg_type == "voice_profile:set_active":
                        pid = payload.get("profile_id", "default_neural")
                        studio = get_voice_studio()
                        res = studio.set_active_profile(pid)
                        _broadcast_to_all({
                            "type": "roxi:active_voice_profile_changed",
                            "active_profile_id": res.get("active_profile_id"),
                            "active_profile": studio.get_active_profile(),
                            "profiles": studio.list_voice_profiles(),
                        })

                    # GPU Resource Manager & Training Studio Events
                    elif msg_type == "gpu:telemetry":
                        mgr = get_gpu_manager()
                        await ws.send_str(json.dumps({
                            "type": "roxi:gpu_telemetry",
                            "status": mgr.get_manager_status(),
                        }))

                    elif msg_type == "model_training:preflight":
                        from dataclasses import asdict
                        trainer = get_model_trainer()
                        req_mb = float(payload.get("required_vram_mb", 0.0))
                        check = trainer.pre_flight_safety_check(required_vram_mb=req_mb)
                        await ws.send_str(json.dumps({
                            "type": "roxi:training_preflight",
                            "check": asdict(check),
                        }))

                    elif msg_type == "model_training:start":
                        from dataclasses import asdict
                        trainer = get_model_trainer()
                        samples = payload.get("samples", None)
                        train_res = await asyncio.to_thread(trainer.train_custom_classifier, samples)
                        _broadcast_to_all({
                            "type": "roxi:model_trained",
                            "result": asdict(train_res),
                        })

                    elif msg_type == "model_training:predict":
                        trainer = get_model_trainer()
                        q_text = payload.get("text", "")
                        pred = trainer.predict_intent(q_text)
                        await ws.send_str(json.dumps({
                            "type": "roxi:intent_predicted",
                            "query": q_text,
                            "prediction": pred,
                        }))

                    # Personality Selection Events
                    elif msg_type == "personality:set":
                        pid = payload.get("personality_id", "rex")
                        try:
                            active = personality_manager.set_active_personality(pid)
                            _broadcast_to_all({
                                "type": "roxi:personality_changed",
                                "active": active,
                                "auto_routed": False,
                                "routing_mode": personality_manager.routing_mode,
                            })
                        except Exception as p_err:
                            await ws.send_str(json.dumps({"type": "error", "message": str(p_err)}))

                    elif msg_type == "personality:set_routing_mode":
                        mode = payload.get("routing_mode", "auto")
                        try:
                            active = personality_manager.set_routing_mode(mode)
                            _broadcast_to_all({
                                "type": "roxi:routing_mode_changed",
                                "routing_mode": personality_manager.routing_mode,
                                "active": active,
                            })
                        except Exception as r_err:
                            await ws.send_str(json.dumps({"type": "error", "message": str(r_err)}))

                    elif msg_type == "personality:set_mode":
                        mode = payload.get("mode", "eyes")
                        try:
                            active = personality_manager.set_avatar_mode(mode)
                            _broadcast_to_all({
                                "type": "roxi:avatar_mode_changed",
                                "avatar_mode": personality_manager.avatar_mode,
                                "active": active,
                            })
                        except Exception as m_err:
                            await ws.send_str(json.dumps({"type": "error", "message": str(m_err)}))

                    elif msg_type == "personality:set_expression":
                        emotion = payload.get("emotion", "idle")
                        _broadcast_to_all({
                            "type": "roxi:expression",
                            "emotion": emotion,
                        })

                    elif msg_type == "personality:set_rebel_mode":
                        rebel = payload.get("rebel_mode", False)
                        active = personality_manager.set_rebel_mode(rebel)
                        _broadcast_to_all({
                            "type": "roxi:rebel_mode_changed",
                            "rebel_mode": personality_manager.rebel_mode,
                            "active": active,
                        })

                    elif msg_type == "personality:preview_voice":
                        pid = payload.get("personality_id", personality_manager.active_id)
                        vcfg = personality_manager._voices.get(pid, {})
                        preview_text = vcfg.get("preview_text", "Greetings from ROXI.")
                        voice_name = vcfg.get("voice_en", "en-US-ChristopherNeural")
                        rate = vcfg.get("rate", "+0%")
                        pitch = vcfg.get("pitch", "+0Hz")
                        volume = vcfg.get("volume", "+0%")

                        media_dir = PROJECT_ROOT / "data" / "media"
                        media_dir.mkdir(parents=True, exist_ok=True)
                        preview_mp3 = media_dir / f"prev_{pid}_{int(time.time() * 1000)}.mp3"
                        try:
                            from app.integrations.voice import speak_to_mp3
                            await asyncio.to_thread(
                                speak_to_mp3,
                                preview_text,
                                preview_mp3,
                                voice=voice_name,
                                rate=rate,
                                pitch=pitch,
                                volume=volume,
                            )
                            if preview_mp3.is_file():
                                b64_prev = base64.b64encode(preview_mp3.read_bytes()).decode("ascii")
                                await ws.send_str(json.dumps({
                                    "type": "roxi:audio",
                                    "audio_base64": b64_prev,
                                    "preview_for": pid,
                                }))
                        except Exception as prev_err:
                            log.warning("Voice preview failed: %s", prev_err)
                        finally:
                            preview_mp3.unlink(missing_ok=True)

                    # Autonomous Operating System Actions
                    elif msg_type == "security:emergency_stop":
                        from app.security.gateway import get_security_gateway
                        gw = get_security_gateway()
                        gw.engage_emergency_stop(payload.get("reason", "Triggered from Workstation UI"))
                        _broadcast_to_all({
                            "type": "roxi:security_state",
                            "emergency_stop": True,
                        })

                    elif msg_type == "security:emergency_reset":
                        from app.security.gateway import get_security_gateway
                        gw = get_security_gateway()
                        gw.reset_emergency_stop()
                        _broadcast_to_all({
                            "type": "roxi:security_state",
                            "emergency_stop": False,
                        })

                    elif msg_type == "task:create":
                        from app.tasks.engine import get_task_engine
                        t_eng = get_task_engine()
                        goal = payload.get("goal", "")
                        steps = payload.get("steps", [])
                        task = t_eng.create_task(goal=goal, steps=steps)
                        _broadcast_to_all({
                            "type": "roxi:task_created",
                            "task": task.to_dict(),
                        })

                    elif msg_type == "task:step":
                        from app.tasks.engine import get_task_engine
                        t_eng = get_task_engine()
                        task_id = payload.get("task_id", "")
                        step_res = t_eng.step(task_id)
                        _broadcast_to_all({
                            "type": "roxi:task_step_result",
                            "task_id": task_id,
                            "result": step_res,
                        })

                    elif msg_type == "task:approve":
                        from app.tasks.engine import get_task_engine
                        t_eng = get_task_engine()
                        task_id = payload.get("task_id", "")
                        app_res = t_eng.approve(task_id)
                        _broadcast_to_all({
                            "type": "roxi:task_step_result",
                            "task_id": task_id,
                            "result": app_res,
                        })

                    elif msg_type == "task:cancel":
                        from app.tasks.engine import get_task_engine
                        t_eng = get_task_engine()
                        task_id = payload.get("task_id", "")
                        c_res = t_eng.cancel(task_id)
                        _broadcast_to_all({
                            "type": "roxi:task_cancelled",
                            "task_id": task_id,
                            "result": c_res,
                        })

                    elif msg_type == "google:status":
                        from app.integrations.google.auth.oauth import find_client_secret_file, is_authenticated
                        sec = find_client_secret_file()
                        auth = is_authenticated()
                        await ws.send_str(json.dumps({
                            "type": "roxi:google_status",
                            "client_secret_configured": sec is not None,
                            "authenticated": auth,
                        }))

                    elif msg_type == "computer:screenshot":
                        from app.computer.screen import capture_screen
                        saved = capture_screen()
                        await ws.send_str(json.dumps({
                            "type": "roxi:screenshot_taken",
                            "path": str(saved),
                        }))

                    elif msg_type == "command":
                        cmd = payload.get("command", "")
                        if cmd == "/clear":
                            await ws.send_str(json.dumps({"type": "roxi:response", "text": "Context cleared.", "model": "system"}))
                        else:
                            await ws.send_str(json.dumps({"type": "command", "status": "unknown"}))

                    else:
                        text = payload.get("text") or payload.get("message") or ""
                        if text:
                            await _process_user_message(ws, text)

                else:
                    if raw.startswith("/"):
                        await ws.send_str(json.dumps({"type": "command", "status": "received"}))
                    else:
                        await _process_user_message(ws, raw)

            elif msg.type == WSMsgType.ERROR:
                log.warning("WS error: %s", ws.exception())
    except Exception:
        log.warning("WS connection closed or reset: %s", ws.exception())
    finally:
        async with ws_lock:
            ws_connections.discard(ws)
        log.info("WS client disconnected. Total connections: %d", len(ws_connections))
    return ws


# ──────────────────────────────────────────────
# Application setup
# ──────────────────────────────────────────────

TELEMETRY_TASK_KEY = web.AppKey("telemetry_task", asyncio.Task)
BROADCAST_KEY = web.AppKey("broadcast", Any)


async def _on_startup(app: web.Application) -> None:
    """Start telemetry broadcast loop on server startup."""
    app[TELEMETRY_TASK_KEY] = asyncio.create_task(_telemetry_loop())


async def _on_cleanup(app: web.Application) -> None:
    """Cancel telemetry loop on server shutdown."""
    task = app.get(TELEMETRY_TASK_KEY)
    if task and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


def setup_app() -> web.Application:
    """Create and configure the aiohttp web application with UI and API endpoints."""
    app = web.Application()
    app.on_startup.append(_on_startup)
    app.on_cleanup.append(_on_cleanup)

    # Health endpoint
    app.router.add_get("/health", _health)

    # WS endpoint
    app.router.add_get("/ws", _auth_ws(_ws_handler))

    # Web UI roots & individual views
    app.router.add_get("/", _index_handler)
    app.router.add_get("/dashboard", _dashboard_handler)
    app.router.add_get("/personality-studio", _personality_studio_handler)
    app.router.add_get("/settings", _settings_handler)
    app.router.add_get("/telegram", _telegram_handler)

    # Static assets (avatars, character.js, orb.js, face.js, audio.js, app.js, style.css, vendor/three.module.js)
    if AVATARS_DIR.is_dir():
        app.router.add_static("/assets/avatars", path=AVATARS_DIR, follow_symlinks=True, name="avatars_dir")

    if WEB_DIR.is_dir():
        app.router.add_static("/", path=WEB_DIR, follow_symlinks=True, name="web_ui")

    app[BROADCAST_KEY] = _broadcast_to_all
    return app


# ──────────────────────────────────────────────
# Server start/stop
# ──────────────────────────────────────────────

async def start_server() -> web.AppRunner:
    """Start the WS/HTTP server. Returns the AppRunner instance."""
    app = setup_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, WEB_HOST, WEB_PORT)
    await site.start()
    log.info("ROXI Multi-Personality Server started at http://%s:%s", WEB_HOST, WEB_PORT)
    log.info("  Desktop HUD:      http://%s:%s/", WEB_HOST, WEB_PORT)
    log.info("  WebSocket Stream: ws://%s:%s/ws", WEB_HOST, WEB_PORT)
    log.info("  System Health:    http://%s:%s/health", WEB_HOST, WEB_PORT)
    return runner


async def stop_server(runner: web.AppRunner) -> None:
    """Stop the WS/HTTP server."""
    await runner.cleanup()
    log.info("ROXI Multi-Personality Server stopped.")

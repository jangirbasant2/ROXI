"""WebSocket + HTTP server for ROXI Jarvis Multi-Agent OS & Floating Bot/Notch.

Provides:
- GET /       -> Minimal Floating Bot / Notch Frontend (app/ui/web/index.html)
- GET /health -> Backend, Jarvis orchestrator, Ollama & active-app health JSON
- GET /ws     -> Real-time WebSocket stream for:
    * Jarvis central orchestrator + 5 independent specialists (ATLAS, JARVIS-DEV, ATHENA, NOVA, FRIDAY)
    * Active Windows application awareness events (roxi:app_context)
    * Proactive Career Coach randomized startup check-ins (roxi:proactive_checkin)
    * Streaming LLM tokens & neural TTS audio synthesis
    * Voice session control, Voice Profile Studio, GPU Resource Manager & Security Gateway
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from aiohttp import WSMsgType, web

from app.agents.jarvis import AGENT_PROFILES, get_jarvis_orchestrator
from app.agents.proactive import get_proactive_coach
from app.coding.trainer import get_model_trainer
from app.computer.watcher import get_app_watcher
from app.core.autostart import load_bot_settings, save_bot_settings
from app.core.config import PROJECT_ROOT, get_gemini_api_key, mask_api_key, save_gemini_api_key, settings
from app.core.logger import get_logger, redact
from app.integrations.voice import speak_to_mp3
from app.memory.profile import owner_block
from app.models.gpu_manager import get_gpu_manager
from app.models.router import ModelRouter
from app.voice import (
    GeminiLiveVoiceSession,
    LocalContinuousVoiceRunner,
    RealTimeVoiceSession,
    get_voice_command_dispatcher,
)
from app.voice.profiles import get_voice_studio

log = get_logger("integrations.websocket_server")


def _enforce_loopback_host(raw_host: str) -> str:
    clean = (raw_host or "").strip().lower()
    if clean in ("127.0.0.1", "localhost", "::1"):
        return clean
    log.warning("Refusing non-loopback WS_HOST '%s'; binding strictly to 127.0.0.1.", raw_host)
    return "127.0.0.1"


WEB_HOST = _enforce_loopback_host(os.getenv("WS_HOST", "127.0.0.1"))
WEB_PORT = int(os.getenv("WS_PORT", "18765"))
WS_AUTH_TOKEN = os.getenv("WS_AUTH_TOKEN", "").strip()
WEB_DIR = Path(__file__).resolve().parent.parent / "ui" / "web"

ALLOWED_ORIGINS_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "tauri.localhost"})
ALLOWED_ORIGIN_SCHEMES = frozenset({"http", "https", "tauri", "app"})


def is_allowed_origin(origin: str | None) -> bool:
    """Validate HTTP/WebSocket Origin strictly against local Tauri / localhost origins (anti-CSWSH)."""
    if origin is None or origin == "":
        return True  # Non-browser native local clients (still gated by loopback IP check)
    clean = origin.strip()
    if clean.lower() == "null":
        return False
    from urllib.parse import urlparse
    parsed = urlparse(clean)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if scheme not in ALLOWED_ORIGIN_SCHEMES:
        return False
    return host in ALLOWED_ORIGINS_HOSTS


def is_loopback_remote(remote: str | None) -> bool:
    if not remote:
        return True  # In-memory aiohttp TestServer
    r = remote.strip().lower()
    return r in ("127.0.0.1", "::1", "::ffff:127.0.0.1", "localhost")

ws_connections: set[web.WebSocketResponse] = set()
ws_lock = asyncio.Lock()

global_router = ModelRouter()
jarvis_orchestrator = get_jarvis_orchestrator()
jarvis_orchestrator.router = global_router
app_watcher = get_app_watcher()
proactive_coach = get_proactive_coach()
voice_session = RealTimeVoiceSession(router=global_router)
voice_command_dispatcher = get_voice_command_dispatcher()


def get_system_telemetry() -> dict[str, Any]:
    """Collect real-time host CPU, RAM, GPU, and VRAM metrics."""
    cpu = 0.0
    ram = 0.0
    try:
        import psutil
        cpu = round(psutil.cpu_percent(interval=None), 1)
        ram = round(psutil.virtual_memory().percent, 1)
    except Exception:
        pass

    gpu = 0
    vram = "N/A"
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
            text=True,
            timeout=1.5,
            stderr=subprocess.DEVNULL,
            creationflags=0x08000000 if os.name == "nt" else 0,
        ).strip()
        parts = [x.strip() for x in out.split(",")]
        if len(parts) >= 3:
            gpu = int(parts[0])
            used_mb = float(parts[1])
            tot_mb = float(parts[2])
            vram = f"{used_mb / 1024:.1f}/{tot_mb / 1024:.1f} GB"
    except Exception:
        pass

    prof = jarvis_orchestrator.get_profile()
    return {
        "type": "roxi:system_stats",
        "cpu": cpu,
        "ram": ram,
        "gpu": gpu,
        "vram": vram,
        "model": global_router._active_local_model or settings.ollama_model,
        "active_agent": prof.id,
        "agent_name": prof.name,
        "timestamp": time.time(),
    }


def _broadcast_to_all(message: str | dict[str, Any]) -> None:
    payload = json.dumps(message) if isinstance(message, dict) else message
    dead: list[web.WebSocketResponse] = []
    for ws in list(ws_connections):
        try:
            asyncio.create_task(ws.send_str(payload))
        except Exception:
            dead.append(ws)
    for ws in dead:
        ws_connections.discard(ws)


async def _telemetry_loop() -> None:
    while True:
        try:
            if ws_connections:
                stats = await asyncio.to_thread(get_system_telemetry)
                _broadcast_to_all(stats)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            log.debug("Telemetry loop error: %s", exc)
        await asyncio.sleep(2.0)


async def _app_watcher_loop() -> None:
    """Lightweight 1 Hz foreground Windows application watcher."""
    while True:
        try:
            if ws_connections and app_watcher.enabled:
                ctx, changed = await asyncio.to_thread(app_watcher.poll_once)
                if changed:
                    _broadcast_to_all({"type": "roxi:app_context", **ctx})
        except asyncio.CancelledError:
            break
        except Exception as exc:
            log.debug("App watcher loop error: %s", exc)
        await asyncio.sleep(1.0)


async def _proactive_checkin_loop() -> None:
    """Randomized startup Career Coach (ATLAS) check-in trigger."""
    try:
        delay = proactive_coach.choose_startup_delay()
        log.info("ATLAS Career Coach startup check-in armed (delay=%.1fs)", delay)
        await asyncio.sleep(delay)

        # Wait up to 30s for UI WebSocket client to attach
        for _ in range(15):
            if ws_connections:
                break
            await asyncio.sleep(2.0)

        if not ws_connections:
            return

        ctx = app_watcher.get_context()
        checkin = proactive_coach.generate_checkin(active_app=ctx.get("target"))
        if checkin:
            _broadcast_to_all({"type": "roxi:proactive_checkin", **checkin})
            jarvis_orchestrator.add_turn("atlas", "assistant", checkin["message"])
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        log.debug("Proactive check-in loop error: %s", exc)


def _auth_ws(handler):
    async def wrapped(request: web.Request):
        origin = request.headers.get("Origin")
        if not is_loopback_remote(request.remote):
            log.warning("Rejected non-loopback connection from %s", request.remote)
            return web.Response(text="Forbidden: loopback only", status=403)
        if not is_allowed_origin(origin):
            log.warning("Blocked potential CSWSH connection from disallowed Origin: %s", origin)
            return web.Response(text="Forbidden: invalid origin", status=403)
        if not WS_AUTH_TOKEN:
            return await handler(request)
        token = request.query.get("token") or (request.headers.get("X-Auth-Token") or "").strip()
        if token == WS_AUTH_TOKEN:
            return await handler(request)
        return web.Response(text="Unauthorized", status=401)
    return wrapped


@web.middleware
async def _security_middleware(request: web.Request, handler):
    if not is_loopback_remote(request.remote):
        return web.Response(text="Forbidden: loopback only", status=403)
    origin = request.headers.get("Origin")
    if origin is not None and not is_allowed_origin(origin):
        log.warning("Rejected request with disallowed Origin '%s' on %s", origin, request.path)
        return web.Response(text="Forbidden: invalid origin", status=403)
    return await handler(request)


async def _health(request: web.Request) -> web.Response:
    from app.models.ollama_provider import OllamaProvider

    ollama = OllamaProvider()
    ollama_ok = await asyncio.to_thread(ollama.is_available)
    prof = jarvis_orchestrator.get_profile()
    info = {
        "status": "ok",
        "backend": "local-ollama",
        "architecture": "jarvis-floating-bot",
        "port": WEB_PORT,
        "model": global_router._active_local_model or settings.ollama_model,
        "ollama_available": ollama_ok,
        "workspace": str(settings.workspace),
        "active_agent": prof.id,
        "agents": list(AGENT_PROFILES.keys()),
        "app_awareness": app_watcher.enabled,
        "desktop_mode": bool(load_bot_settings().get("desktop_mode", False)),
        "gemini_configured": bool(get_gemini_api_key()),
        "timestamp": time.time(),
    }
    if not ollama_ok:
        info["note"] = "Ollama not reachable at " + settings.ollama_host
    return web.json_response(info)


async def _index_handler(request: web.Request) -> web.FileResponse | web.Response:
    index_file = WEB_DIR / "index.html"
    if not index_file.is_file():
        return web.Response(text="ROXI Floating Bot UI missing at app/ui/web/index.html", status=404)
    return web.FileResponse(index_file)


def _detect_voice_for_agent(agent_id: str, text: str) -> tuple[str, str, str, str]:
    prof = jarvis_orchestrator.get_profile(agent_id)
    has_dev = any("\u0900" <= ch <= "\u097F" for ch in text)
    voice_name = prof.voice_hi if has_dev else prof.voice_en
    return voice_name, prof.voice_rate, "+0Hz", "+0%"


async def _synthesize_and_send_voice(ws: web.WebSocketResponse, text: str, agent_id: str = "roxi") -> None:
    if not ws.closed:
        await ws.send_str(json.dumps({"type": "roxi:state", "state": "speaking"}))
    media_dir = PROJECT_ROOT / "data" / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    out_mp3 = media_dir / f"ws_reply_{int(time.time() * 1000)}.mp3"

    try:
        spoken_sample = text[:320] if len(text) > 320 else text
        voice_name, rate, pitch, volume = _detect_voice_for_agent(agent_id, spoken_sample)
        await asyncio.to_thread(
            speak_to_mp3,
            spoken_sample,
            out_mp3,
            voice=voice_name,
            rate=rate,
            pitch=pitch,
            volume=volume,
        )
        if not ws.closed and out_mp3.is_file() and out_mp3.stat().st_size > 0:
            b64_audio = base64.b64encode(out_mp3.read_bytes()).decode("ascii")
            await ws.send_str(json.dumps({
                "type": "roxi:audio",
                "audio_base64": b64_audio,
                "agent_id": agent_id,
            }))
        elif not ws.closed:
            await ws.send_str(json.dumps({"type": "roxi:state", "state": "idle"}))
    except Exception as exc:
        log.debug("Voice synthesis skipped/failed in WS: %s", exc)
        if not ws.closed:
            await ws.send_str(json.dumps({"type": "roxi:state", "state": "idle"}))
    finally:
        out_mp3.unlink(missing_ok=True)


async def _process_user_message(ws: web.WebSocketResponse, user_text: str) -> None:
    user_text = (user_text or "").strip()
    if not user_text:
        return

    bot_settings = load_bot_settings()
    desktop_mode = bool(bot_settings.get("desktop_mode", False))
    app_ctx = app_watcher.get_context() if (app_watcher.enabled or desktop_mode) else {}
    target_ctx = app_ctx.get("target", {}) if isinstance(app_ctx, dict) else {}

    # 1. Determine delegation plan up front so the floating bot animates & shifts color immediately
    plan = jarvis_orchestrator.plan_delegation(user_text, app_context=target_ctx)
    lead_agent_id, _, reason = plan[0]
    lead_profile = jarvis_orchestrator.get_profile(lead_agent_id)
    delegated = lead_agent_id != "roxi" or len(plan) > 1

    await ws.send_str(json.dumps({
        "type": "roxi:agent_changed",
        "agent": lead_profile.to_public_dict(),
        "delegated": delegated,
        "reason": reason,
    }))
    await ws.send_str(json.dumps({"type": "roxi:state", "state": "delegating" if delegated else "thinking"}))

    # 2. Check direct Voice / Desktop Command Dispatcher for instant FRIDAY execution
    if voice_command_dispatcher.is_computer_command(user_text):
        friday_prof = jarvis_orchestrator.get_profile("friday")
        await ws.send_str(json.dumps({
            "type": "roxi:agent_changed",
            "agent": friday_prof.to_public_dict(),
            "delegated": True,
            "reason": "Direct Windows/Browser Command",
        }))
        await ws.send_str(json.dumps({"type": "roxi:state", "state": "executing"}))

        # Restore target window focus when sending keyboard tab shortcuts
        if any(k in user_text.lower() for k in ("this tab", "new tab")):
            await asyncio.to_thread(app_watcher.focus_target_app)

        cmd_res = await asyncio.to_thread(voice_command_dispatcher.execute_voice_command, user_text)
        if cmd_res:
            reply_text = cmd_res.get("speech", "Done.")
            await ws.send_str(json.dumps({
                "type": "roxi:response",
                "text": reply_text,
                "agent_id": "friday",
                "agent_name": "FRIDAY",
                "model": "command_engine",
                "provider": "local",
                "verified": cmd_res.get("verified", False),
            }))
            await _synthesize_and_send_voice(ws, reply_text, agent_id="friday")
            return

    # 3. Direct image generation shortcut (NOVA)
    img_match = re.search(
        r"^\s*(?:generate|create|draw|make)\s+(?:an?\s+)?image\s+(?:of\s+)?(.+)",
        user_text,
        re.IGNORECASE,
    )
    if img_match:
        nova_prof = jarvis_orchestrator.get_profile("nova")
        await ws.send_str(json.dumps({
            "type": "roxi:agent_changed",
            "agent": nova_prof.to_public_dict(),
            "delegated": True,
            "reason": "Visual Image Creation",
        }))
        await ws.send_str(json.dumps({"type": "roxi:state", "state": "executing"}))
        prompt = img_match.group(1).strip()
        try:
            from app.media.imagegen import generate_image
            img_path = await asyncio.to_thread(generate_image, prompt)
            reply = f"Image created for `{prompt[:50]}`:\n`{img_path}`"
            await ws.send_str(json.dumps({
                "type": "roxi:response",
                "text": reply,
                "agent_id": "nova",
                "agent_name": "NOVA",
                "model": "imagegen",
                "provider": "local",
            }))
            await _synthesize_and_send_voice(ws, f"Generated your image for {prompt[:50]}.", agent_id="nova")
            return
        except Exception as img_err:
            await ws.send_str(json.dumps({"type": "error", "message": f"Image generation failed: {img_err}"}))
            await ws.send_str(json.dumps({"type": "roxi:state", "state": "idle"}))
            return

    # 4. Execute through Jarvis Orchestrator (single or multi-agent)
    try:
        if len(plan) == 1 and not jarvis_orchestrator._is_video_request(user_text) and lead_agent_id != "friday":
            # Stream single-agent tokens directly for lowest latency
            prof = jarvis_orchestrator.get_profile(lead_agent_id)
            model_name = global_router.select_local_model(user_text, task=prof.model_task)
            msgs = jarvis_orchestrator.build_messages_for_agent(lead_agent_id, user_text, app_context=target_ctx)

            def _collect_stream():
                return list(global_router.stream_chat(msgs, user_text=user_text, task=prof.model_task, model=model_name))

            chunks = await asyncio.to_thread(_collect_stream)
            stream_id = f"chat_{int(time.time() * 1000)}"
            full_text = ""
            for chunk in chunks:
                if chunk:
                    await ws.send_str(json.dumps({
                        "type": "roxi:token",
                        "stream_id": stream_id,
                        "agent_name": prof.name,
                        "text": chunk,
                    }))
                    full_text += chunk
                    await asyncio.sleep(0.008)

            if not full_text.strip():
                res = await asyncio.to_thread(global_router.chat, msgs, user_text=user_text, task=prof.model_task, model=model_name)
                full_text = res.text

            jarvis_orchestrator.add_turn(lead_agent_id, "user", user_text)
            jarvis_orchestrator.add_turn(lead_agent_id, "assistant", full_text)

            await ws.send_str(json.dumps({
                "type": "roxi:response",
                "stream_id": stream_id,
                "text": full_text,
                "agent_id": prof.id,
                "agent_name": prof.name,
                "model": model_name,
                "provider": "ollama",
                "reason": reason,
            }))
            await _synthesize_and_send_voice(ws, full_text, agent_id=prof.id)
        else:
            # Compound multi-agent or local NOVA video generation
            await ws.send_str(json.dumps({"type": "roxi:state", "state": "executing"}))
            orch_res = await asyncio.to_thread(
                jarvis_orchestrator.execute_request,
                user_text,
                app_context=target_ctx,
            )
            final_id = orch_res["agent_id"]
            final_prof = jarvis_orchestrator.get_profile(final_id)
            await ws.send_str(json.dumps({
                "type": "roxi:agent_changed",
                "agent": final_prof.to_public_dict(),
                "delegated": True,
                "reason": orch_res.get("reason", ""),
            }))
            await ws.send_str(json.dumps({
                "type": "roxi:response",
                "text": orch_res["text"],
                "agent_id": final_id,
                "agent_name": orch_res["agent_name"],
                "model": orch_res["model"],
                "provider": orch_res["provider"],
                "video": orch_res.get("video"),
            }))
            await _synthesize_and_send_voice(ws, orch_res["text"], agent_id=final_id)

    except Exception as exc:
        log.error("Jarvis WS error: %s", exc, exc_info=True)
        await ws.send_str(json.dumps({"type": "error", "message": str(exc)}))
        await ws.send_str(json.dumps({"type": "roxi:state", "state": "idle"}))


def _enriched_bot_settings() -> dict[str, Any]:
    cfg = dict(load_bot_settings())
    key = get_gemini_api_key()
    cfg["gemini_configured"] = bool(key)
    cfg["gemini_key_masked"] = mask_api_key(key)
    return cfg


async def _ws_handler(request: web.Request) -> web.WebSocketResponse:
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    async with ws_lock:
        ws_connections.add(ws)

    async def _send_to_ws(d: dict[str, Any]):
        try:
            if not ws.closed:
                await ws.send_str(json.dumps(d))
        except Exception:
            pass

    live_factory = request.app.get(GEMINI_LIVE_FACTORY_KEY) or request.app.get("gemini_live_factory")
    live_session = GeminiLiveVoiceSession(
        client_factory=live_factory,
        orchestrator=jarvis_orchestrator,
    )
    local_duplex = LocalContinuousVoiceRunner(
        voice_session=RealTimeVoiceSession(router=global_router),
        silence_threshold_ms=600,
    )

    # Initial state push
    try:
        bot_cfg = _enriched_bot_settings()
        active_prof = jarvis_orchestrator.get_profile()
        await ws.send_str(json.dumps({"type": "roxi:state", "state": "idle"}))
        await ws.send_str(json.dumps({"type": "roxi:bot_settings", "settings": bot_cfg}))
        await ws.send_str(json.dumps({
            "type": "roxi:agent_changed",
            "agent": active_prof.to_public_dict(),
            "delegated": False,
            "reason": "Initialized",
        }))
        await ws.send_str(json.dumps({"type": "roxi:intelligence_mode", "mode": global_router.intelligence_mode}))
        await ws.send_str(json.dumps({
            "type": "roxi:desktop_mode",
            "enabled": bool(bot_cfg.get("desktop_mode", False)),
            "app_context": app_watcher.get_context() if (app_watcher.enabled or bot_cfg.get("desktop_mode")) else {},
        }))
        if app_watcher.enabled:
            await ws.send_str(json.dumps({"type": "roxi:app_context", **app_watcher.get_context()}))

        from app.security.gateway import get_security_gateway
        gw = get_security_gateway()
        await ws.send_str(json.dumps({"type": "roxi:security_state", "emergency_stop": gw.is_emergency_stop_active}))
        await ws.send_str(json.dumps(get_system_telemetry()))
    except Exception:
        pass

    bg_tasks: set[asyncio.Task[Any]] = set()

    def _spawn(coro: Any) -> asyncio.Task[Any]:
        t = asyncio.create_task(coro)
        bg_tasks.add(t)
        t.add_done_callback(bg_tasks.discard)
        return t

    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data.strip()
            if not raw:
                continue
            try:
                payload = json.loads(raw)
            except Exception:
                payload = None

            if not isinstance(payload, dict):
                _spawn(_process_user_message(ws, raw))
                continue

            msg_type = payload.get("type", "")

            if msg_type == "chat:message":
                _spawn(_process_user_message(ws, payload.get("text", "")))

            elif msg_type in ("chat:voice", "voice:audio_stream"):
                b64_audio = payload.get("audio_base64", "")
                if b64_audio:
                    async def _run_voice(encoded: str = b64_audio):
                        try:
                            raw_bytes = base64.b64decode(encoded)

                            async def _send_to_ws(d: dict[str, Any]):
                                try:
                                    if not ws.closed:
                                        await ws.send_str(json.dumps(d))
                                except Exception:
                                    pass

                            active_prof = jarvis_orchestrator.get_profile()
                            voice_tuple = (active_prof.voice_en, active_prof.voice_rate, "+0Hz", "+0%")
                            sys_inst = f"{active_prof.system_prompt}\n\n{owner_block()}".strip()
                            await voice_session.process_voice_audio(
                                raw_bytes,
                                send_fn=_send_to_ws,
                                system_instruction=sys_inst,
                                voice_params=voice_tuple,
                            )
                        except Exception as v_err:
                            if not ws.closed:
                                await ws.send_str(json.dumps({"type": "error", "message": f"Voice error: {v_err}"}))
                                await ws.send_str(json.dumps({"type": "roxi:state", "state": "idle"}))

                    _spawn(_run_voice())

            elif msg_type == "agent:set":
                aid = payload.get("agent_id", "roxi")
                auto_route = payload.get("auto_route")
                try:
                    prof = jarvis_orchestrator.set_active_agent(aid, auto_route=auto_route)
                    _broadcast_to_all({
                        "type": "roxi:agent_changed",
                        "agent": prof.to_public_dict(),
                        "delegated": False,
                        "reason": "Manual Selection" if aid != "roxi" else "Auto Jarvis Mode",
                    })
                except Exception as err:
                    await ws.send_str(json.dumps({"type": "error", "message": str(err)}))

            elif msg_type == "agents:list":
                await ws.send_str(json.dumps({"type": "roxi:agents_list", "agents": jarvis_orchestrator.list_agents()}))

            elif msg_type == "bot:get_settings":
                await ws.send_str(json.dumps({"type": "roxi:bot_settings", "settings": _enriched_bot_settings()}))

            elif msg_type == "bot:set_gemini_key":
                res = save_gemini_api_key(str(payload.get("api_key", "")))
                _broadcast_to_all({"type": "roxi:gemini_status", **res})
                _broadcast_to_all({"type": "roxi:bot_settings", "settings": _enriched_bot_settings()})

            elif msg_type == "bot:save_settings":
                patch = payload.get("settings") or {}
                updated = save_bot_settings(patch)
                if "app_awareness" in updated:
                    app_watcher.set_enabled(bool(updated["app_awareness"]))
                if "proactive_career" in updated:
                    proactive_coach.set_enabled(bool(updated["proactive_career"]))
                if "intel_mode" in updated:
                    global_router.set_intelligence_mode(updated["intel_mode"])
                if "active_agent" in updated and updated["active_agent"] in AGENT_PROFILES:
                    jarvis_orchestrator.set_active_agent(updated["active_agent"])
                if "local_trust_mode" in updated:
                    from app.security.gateway import get_security_gateway
                    get_security_gateway().set_local_trust_mode(bool(updated["local_trust_mode"]))

                _broadcast_to_all({"type": "roxi:bot_settings", "settings": _enriched_bot_settings()})

            elif msg_type == "voice:live_start":
                async def _start_live():
                    active_prof = jarvis_orchestrator.get_profile()
                    use_gemini = bool(get_gemini_api_key()) or (live_factory is not None)
                    if use_gemini:
                        try:
                            await live_session.start(
                                send_fn=_send_to_ws,
                                voice_name=payload.get("voice"),
                                system_instruction=active_prof.system_prompt,
                            )
                            return
                        except Exception as live_err:
                            log.warning("Gemini Live unavailable (%s); starting Local VAD continuous fallback.", redact(str(live_err)))
                            await _send_to_ws({
                                "type": "roxi:command_executed",
                                "action": "voice_fallback",
                                "verified": True,
                                "speech": "Gemini Live unavailable — switched to hands-free local VAD mode.",
                            })
                    voice_tuple = (active_prof.voice_en, active_prof.voice_rate, "+0Hz", "+0%")
                    sys_inst = f"{active_prof.system_prompt}\n\n{owner_block()}".strip()
                    await local_duplex.start(
                        send_fn=_send_to_ws,
                        system_instruction=sys_inst,
                        voice_params=voice_tuple,
                    )
                _spawn(_start_live())

            elif msg_type == "voice:pcm_chunk":
                b64_pcm = payload.get("audio_base64", "")
                if b64_pcm:
                    try:
                        pcm_bytes = base64.b64decode(b64_pcm)
                        srate = int(payload.get("sample_rate", 16000))
                        if live_session.active:
                            await live_session.send_pcm_chunk(pcm_bytes, sample_rate=srate)
                        elif local_duplex.active:
                            await local_duplex.feed_pcm(pcm_bytes, sample_rate=srate)
                    except Exception as pcm_err:
                        log.debug("PCM stream send failed: %s", pcm_err)

            elif msg_type in ("voice:live_end_turn", "voice:audio_stream_end"):
                if live_session.active:
                    await live_session.send_audio_stream_end()

            elif msg_type == "voice:live_stop":
                await live_session.stop()
                await local_duplex.stop()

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
                })

            elif msg_type == "voice:interrupt":
                res = voice_session.interrupt()
                _broadcast_to_all({"type": "roxi:voice_interrupted"})
                _broadcast_to_all({"type": "roxi:voice_state", "state": "interrupted", "latency_ms": res.get("latency_ms", 0)})

            elif msg_type == "voice:set_mode":
                mode = payload.get("mode", "fast")
                global_router.set_intelligence_mode(mode)
                save_bot_settings({"intel_mode": global_router.intelligence_mode}, sync_registry=False)
                _broadcast_to_all({"type": "roxi:intelligence_mode", "mode": global_router.intelligence_mode})

            elif msg_type == "voice_profile:list":
                studio = get_voice_studio()
                await ws.send_str(json.dumps({
                    "type": "roxi:voice_profiles",
                    "profiles": studio.list_voice_profiles(),
                    "active_profile": studio.get_active_profile(),
                }))

            elif msg_type == "voice_profile:create":
                wav_b64 = payload.get("wav_base64", "")
                if wav_b64:
                    studio = get_voice_studio()
                    new_prof = studio.create_voice_profile(
                        name=payload.get("name", "Custom Voice"),
                        wav_bytes=base64.b64decode(wav_b64),
                        description=payload.get("description", ""),
                        fallback_voice=payload.get("fallback_voice", "en-IN-NeerjaNeural"),
                    )
                    _broadcast_to_all({
                        "type": "roxi:voice_profile_created",
                        "profile": new_prof,
                        "profiles": studio.list_voice_profiles(),
                    })

            elif msg_type == "voice_profile:set_active":
                studio = get_voice_studio()
                res = studio.set_active_profile(payload.get("profile_id", "default_neural"))
                _broadcast_to_all({
                    "type": "roxi:active_voice_profile_changed",
                    "active_profile_id": res.get("active_profile_id"),
                    "active_profile": studio.get_active_profile(),
                    "profiles": studio.list_voice_profiles(),
                })

            elif msg_type == "gpu:telemetry":
                await ws.send_str(json.dumps({"type": "roxi:gpu_telemetry", "status": get_gpu_manager().get_manager_status()}))

            elif msg_type == "model_training:preflight":
                from dataclasses import asdict
                check = get_model_trainer().pre_flight_safety_check(float(payload.get("required_vram_mb", 0.0)))
                await ws.send_str(json.dumps({"type": "roxi:training_preflight", "check": asdict(check)}))

            elif msg_type == "model_training:start":
                from dataclasses import asdict
                res = await asyncio.to_thread(get_model_trainer().train_custom_classifier, payload.get("samples"))
                _broadcast_to_all({"type": "roxi:model_trained", "result": asdict(res)})

            elif msg_type == "model_training:predict":
                pred = get_model_trainer().predict_intent(payload.get("text", ""))
                await ws.send_str(json.dumps({"type": "roxi:intent_predicted", "prediction": pred}))

            elif msg_type == "security:emergency_stop":
                from app.security.gateway import get_security_gateway
                get_security_gateway().engage_emergency_stop(payload.get("reason", "Triggered from Floating Bot"))
                _broadcast_to_all({"type": "roxi:security_state", "emergency_stop": True})

            elif msg_type == "security:emergency_reset":
                from app.security.gateway import get_security_gateway
                get_security_gateway().reset_emergency_stop()
                _broadcast_to_all({"type": "roxi:security_state", "emergency_stop": False})

            elif msg_type == "task:create":
                from app.tasks.engine import get_task_engine
                task = get_task_engine().create_task(goal=payload.get("goal", ""), steps=payload.get("steps", []))
                _broadcast_to_all({"type": "roxi:task_created", "task": task.to_dict()})

            elif msg_type == "task:step":
                from app.tasks.engine import get_task_engine
                tid = payload.get("task_id", "")
                _broadcast_to_all({"type": "roxi:task_step_result", "task_id": tid, "result": get_task_engine().step(tid)})

            elif msg_type == "task:approve":
                from app.tasks.engine import get_task_engine
                tid = payload.get("task_id", "")
                _broadcast_to_all({"type": "roxi:task_step_result", "task_id": tid, "result": get_task_engine().approve(tid)})

            elif msg_type == "task:cancel":
                from app.tasks.engine import get_task_engine
                tid = payload.get("task_id", "")
                _broadcast_to_all({"type": "roxi:task_cancelled", "task_id": tid, "result": get_task_engine().cancel(tid)})

            elif msg_type == "computer:screenshot":
                from app.computer.screen import capture_screen
                saved = await asyncio.to_thread(capture_screen)
                await ws.send_str(json.dumps({"type": "roxi:screenshot_taken", "path": str(saved)}))

            elif msg_type == "desktop:set_mode":
                enabled = bool(payload.get("enabled", True))
                updated = save_bot_settings({"desktop_mode": enabled}, sync_registry=False)
                if enabled:
                    app_watcher.set_enabled(True)
                ctx = app_watcher.get_context()
                _broadcast_to_all({"type": "roxi:bot_settings", "settings": updated})
                _broadcast_to_all({
                    "type": "roxi:desktop_mode",
                    "enabled": enabled,
                    "app_context": ctx,
                })

            elif msg_type == "desktop:execute":
                cmd = str(payload.get("command", "active_app")).strip()
                cmd_low = cmd.lower()
                await ws.send_str(json.dumps({"type": "roxi:state", "state": "executing"}))
                try:
                    if cmd_low in ("active_app", "status", "inspect"):
                        app_watcher.set_enabled(True)
                        ctx = await asyncio.to_thread(app_watcher.get_context)
                        target = ctx.get("target", {}) if isinstance(ctx, dict) else {}
                        title = target.get("title") or target.get("process_name") or "Desktop"
                        summary = f"Active window detected: {title} ({target.get('category', 'general')})"
                        await ws.send_str(json.dumps({
                            "type": "roxi:desktop_result",
                            "ok": True,
                            "command": cmd,
                            "summary": summary,
                            "details": ctx,
                        }))
                    elif cmd_low == "window_list":
                        from app.computer.windows import list_open_windows
                        wins = await asyncio.to_thread(list_open_windows)
                        top_titles = [w["title"] for w in wins[:5] if w.get("title")]
                        summary = f"Found {len(wins)} open windows" + (f": {', '.join(top_titles[:3])}" if top_titles else "")
                        await ws.send_str(json.dumps({
                            "type": "roxi:desktop_result",
                            "ok": True,
                            "command": cmd,
                            "summary": summary,
                            "details": {"count": len(wins), "windows": wins[:12]},
                        }))
                    elif cmd_low == "screenshot":
                        from app.computer.screen import capture_screen
                        saved = await asyncio.to_thread(capture_screen)
                        await ws.send_str(json.dumps({
                            "type": "roxi:desktop_result",
                            "ok": True,
                            "command": cmd,
                            "summary": f"Screenshot saved to {Path(str(saved)).name}",
                            "details": {"path": str(saved)},
                        }))
                    else:
                        if any(k in cmd_low for k in ("this tab", "this window", "this app", "current")):
                            await asyncio.to_thread(app_watcher.focus_target_app)
                        cmd_res = await asyncio.to_thread(voice_command_dispatcher.execute_voice_command, cmd)
                        if cmd_res:
                            await ws.send_str(json.dumps({
                                "type": "roxi:desktop_result",
                                "ok": bool(cmd_res.get("verified", True)),
                                "command": cmd,
                                "summary": cmd_res.get("speech", "Executed."),
                                "details": cmd_res,
                            }))
                        else:
                            await _process_user_message(ws, cmd)
                except Exception as d_err:
                    await ws.send_str(json.dumps({
                        "type": "roxi:desktop_result",
                        "ok": False,
                        "command": cmd,
                        "summary": f"Desktop command failed: {d_err}",
                    }))
                finally:
                    await ws.send_str(json.dumps({"type": "roxi:state", "state": "idle"}))

            else:
                text = payload.get("text") or payload.get("message") or ""
                if text:
                    _spawn(_process_user_message(ws, text))

    except Exception as exc:
        log.debug("WS connection closed: %s", exc)
    finally:
        try:
            await live_session.stop()
        except Exception:
            pass
        try:
            await local_duplex.stop()
        except Exception:
            pass
        for t in list(bg_tasks):
            if not t.done():
                t.cancel()
        async with ws_lock:
            ws_connections.discard(ws)
    return ws


TELEMETRY_TASK_KEY = web.AppKey("telemetry_task", asyncio.Task)
WATCHER_TASK_KEY = web.AppKey("watcher_task", asyncio.Task)
PROACTIVE_TASK_KEY = web.AppKey("proactive_task", asyncio.Task)
BROADCAST_KEY = web.AppKey("broadcast", Any)
GEMINI_LIVE_FACTORY_KEY = web.AppKey("gemini_live_factory", Any)


_SERVER_LOOP: asyncio.AbstractEventLoop | None = None


def _input_feedback_hook(event_type: str, payload: dict[str, Any]) -> None:
    loop = _SERVER_LOOP
    msg = {"type": event_type, **payload}
    if loop and loop.is_running():
        try:
            loop.call_soon_threadsafe(_broadcast_to_all, msg)
        except Exception:
            pass


async def _on_startup(app: web.Application) -> None:
    global _SERVER_LOOP
    _SERVER_LOOP = asyncio.get_running_loop()
    from app.computer.input import register_input_hook
    register_input_hook(_input_feedback_hook)

    cfg = load_bot_settings()
    app_watcher.set_enabled(bool(cfg.get("app_awareness", True)))
    proactive_coach.set_enabled(bool(cfg.get("proactive_career", True)))
    global_router.set_intelligence_mode(cfg.get("intel_mode", "fast"))
    if cfg.get("active_agent") in AGENT_PROFILES:
        jarvis_orchestrator.set_active_agent(cfg["active_agent"])

    app[TELEMETRY_TASK_KEY] = asyncio.create_task(_telemetry_loop())
    app[WATCHER_TASK_KEY] = asyncio.create_task(_app_watcher_loop())
    app[PROACTIVE_TASK_KEY] = asyncio.create_task(_proactive_checkin_loop())


async def _on_cleanup(app: web.Application) -> None:
    from app.computer.input import unregister_input_hook
    unregister_input_hook(_input_feedback_hook)
    for key in (TELEMETRY_TASK_KEY, WATCHER_TASK_KEY, PROACTIVE_TASK_KEY):
        task = app.get(key)
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


def setup_app() -> web.Application:
    from app.app import ensure_tools_registered
    ensure_tools_registered(jarvis_orchestrator.tool_registry)
    app = web.Application(middlewares=[_security_middleware])
    app.on_startup.append(_on_startup)
    app.on_cleanup.append(_on_cleanup)

    app.router.add_get("/health", _health)
    app.router.add_get("/ws", _auth_ws(_ws_handler))
    app.router.add_get("/", _index_handler)

    if WEB_DIR.is_dir():
        app.router.add_static("/", path=WEB_DIR, follow_symlinks=True, name="web_ui")

    app[BROADCAST_KEY] = _broadcast_to_all
    return app


async def start_server() -> web.AppRunner:
    app = setup_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, WEB_HOST, WEB_PORT)
    await site.start()
    log.info("ROXI Jarvis Floating Server listening on http://%s:%s", WEB_HOST, WEB_PORT)
    return runner


async def stop_server(runner: web.AppRunner) -> None:
    await runner.cleanup()
    log.info("ROXI Jarvis Floating Server stopped.")

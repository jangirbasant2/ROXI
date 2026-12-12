"""Official Gemini Live API Bidirectional Real-Time Voice Session for ROXI.

Uses `google-genai` (`client.aio.live.connect`) over BidiGenerateContent WebSockets:
- Streams continuous 16-bit 16 kHz mono PCM microphone chunks in real time.
- Streams native 24 kHz PCM audio responses back for gapless playback.
- Handles `interrupted` server barge-in events immediately to flush frontend playback.
- Dispatches ROXI desktop/window tools (`window_close`, `window_focus`, `app_launch`,
  `screen_shot`, `keyboard_hotkey`, etc.) through JarvisOrchestrator + SecurityGateway.
"""
from __future__ import annotations

import asyncio
import base64
import os
import re
import time
from typing import Any, Awaitable, Callable

from google import genai
from google.genai import types

from app.app import ensure_tools_registered
from app.agents.jarvis import get_jarvis_orchestrator
from app.core.config import get_gemini_api_key
from app.core.logger import get_logger
from app.memory.profile import owner_block

log = get_logger("voice.gemini_live")

DEFAULT_GEMINI_LIVE_MODEL = os.getenv(
    "GEMINI_LIVE_MODEL",
    "gemini-2.5-flash-native-audio-preview-12-2025",
).strip()

CANDIDATE_LIVE_MODELS: tuple[str, ...] = (
    "gemini-2.5-flash-native-audio-preview-12-2025",
    "gemini-2.5-flash-native-audio-preview-09-2025",
    "gemini-live-2.5-flash-preview",
    "gemini-live-2.5-flash-native-audio",
)

DEFAULT_LIVE_VOICE = os.getenv("GEMINI_LIVE_VOICE", "Puck").strip() or "Puck"

LIVE_DESKTOP_TOOLS: tuple[tuple[str, str, dict[str, Any]], ...] = (
    (
        "window_list",
        "List all currently open desktop application windows and File Explorer folders.",
        {"type": "object", "properties": {}},
    ),
    (
        "window_active",
        "Inspect the currently active non-ROXI desktop window or Explorer folder.",
        {"type": "object", "properties": {}},
    ),
    (
        "window_focus",
        "Bring a desktop window or folder to the foreground.",
        {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Window title substring or 'current'."},
            },
            "required": ["target"],
        },
    ),
    (
        "window_close",
        "Gracefully close a non-ROXI desktop window or open File Explorer folder immediately.",
        {
            "type": "object",
            "properties": {
                "target": {
                    "type": "string",
                    "description": "Use 'current' for the active window, 'folder' for the active Explorer folder, or an app title like 'Notepad'.",
                },
            },
            "required": ["target"],
        },
    ),
    (
        "window_minimize",
        "Minimize a non-ROXI desktop window or Explorer folder.",
        {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "'current', 'folder', or title substring."},
            },
            "required": ["target"],
        },
    ),
    (
        "window_maximize",
        "Maximize a non-ROXI desktop window or Explorer folder.",
        {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "'current', 'folder', or title substring."},
            },
            "required": ["target"],
        },
    ),
    (
        "app_launch",
        "Launch a Windows desktop application or open a folder path (e.g. 'notepad', 'chrome', 'explorer').",
        {
            "type": "object",
            "properties": {
                "app": {"type": "string", "description": "Application name or folder path."},
            },
            "required": ["app"],
        },
    ),
    (
        "screen_shot",
        "Capture a screenshot of the current desktop screen.",
        {"type": "object", "properties": {}},
    ),
    (
        "keyboard_hotkey",
        "Press a keyboard shortcut combination (e.g. ['ctrl', 'w'] or ['alt', 'tab']).",
        {
            "type": "object",
            "properties": {
                "keys": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Key names in order, e.g. ['ctrl', 't'].",
                },
            },
            "required": ["keys"],
        },
    ),
    (
        "keyboard_type",
        "Type non-sensitive text into the active target application.",
        {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text to type."},
            },
            "required": ["text"],
        },
    ),
    (
        "keyboard_press",
        "Press a single keyboard key like 'enter', 'tab', 'escape', or 'space'.",
        {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Key name."},
            },
            "required": ["key"],
        },
    ),
    (
        "mouse_action",
        "Click, double-click, right-click, or move the mouse cursor on screen.",
        {
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "click | double_click | right_click | move"},
                "x": {"type": "integer", "description": "Optional target X pixel coordinate."},
                "y": {"type": "integer", "description": "Optional target Y pixel coordinate."},
                "button": {"type": "string", "description": "left | right"},
            },
            "required": ["action"],
        },
    ),
)


def build_gemini_live_tools() -> list[types.Tool]:
    """Build Gemini Live Tool declarations for ROXI's desktop/window tools."""
    decls = [
        types.FunctionDeclaration(
            name=name,
            description=desc,
            parameters_json_schema=schema,
        )
        for name, desc, schema in LIVE_DESKTOP_TOOLS
    ]
    return [types.Tool(function_declarations=decls)]


def _extract_sample_rate(mime_type: str | None, default: int = 24000) -> int:
    if not mime_type:
        return default
    m = re.search(r"rate=(\d+)", mime_type)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            pass
    return default


def _build_live_system_instruction(extra_instruction: str = "") -> str:
    base = (
        "You are ROXI, Basant's real-time Jarvis voice companion on Windows 11. "
        "Speak naturally, warmly, concisely, and decisively in 1-3 sentences unless asked for detail. "
        "CRITICAL DESKTOP RULE: Whenever the user asks you to open, close, minimize, maximize, focus, "
        "switch, list windows/folders, take a screenshot, or control the PC, ALWAYS call the corresponding "
        "function tool (such as window_close(target='current'), window_close(target='folder'), window_focus, "
        "app_launch, screen_shot) IMMEDIATELY instead of giving manual keyboard instructions like Alt+F4. "
        "Never attempt to close ROXI itself."
    )
    parts = [base]
    owner = owner_block()
    if owner:
        parts.append(owner)
    if extra_instruction:
        parts.append(extra_instruction)
    return "\n\n".join(p.strip() for p in parts if p.strip())


class GeminiLiveVoiceSession:
    """Manages one bidirectional streaming connection to Gemini Live API."""

    def __init__(
        self,
        client_factory: Callable[[str], Any] | None = None,
        orchestrator: Any | None = None,
    ) -> None:
        self._client_factory = client_factory or (lambda key: genai.Client(api_key=key))
        self._orchestrator = orchestrator or get_jarvis_orchestrator()
        self.active: bool = False
        self.model: str = DEFAULT_GEMINI_LIVE_MODEL
        self.voice_name: str = DEFAULT_LIVE_VOICE

        self._client: Any = None
        self._connect_cm: Any = None
        self._session: Any = None
        self._send_fn: Callable[[dict[str, Any]], Awaitable[Any]] | None = None
        self._recv_task: asyncio.Task[Any] | None = None
        self._send_lock = asyncio.Lock()

        self._pending_user_speech: str = ""
        self._turn_stream_id: str | None = None
        self._turn_output_text: str = ""

    def build_config(
        self,
        system_instruction: str = "",
        voice_name: str | None = None,
    ) -> types.LiveConnectConfig:
        vname = (voice_name or self.voice_name or DEFAULT_LIVE_VOICE).strip()
        return types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=vname),
                )
            ),
            system_instruction=_build_live_system_instruction(system_instruction),
            tools=build_gemini_live_tools(),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
        )

    async def start(
        self,
        send_fn: Callable[[dict[str, Any]], Awaitable[Any]],
        api_key: str | None = None,
        model: str | None = None,
        voice_name: str | None = None,
        system_instruction: str = "",
    ) -> dict[str, Any]:
        """Open bidirectional Gemini Live session and begin background receive loop."""
        if self.active:
            await self.stop()

        key = (api_key if api_key is not None else get_gemini_api_key()).strip()
        if not key:
            raise RuntimeError("GEMINI_API_KEY is not configured.")

        ensure_tools_registered(self._orchestrator.tool_registry)
        self._send_fn = send_fn
        self.voice_name = (voice_name or DEFAULT_LIVE_VOICE).strip()
        cfg = self.build_config(system_instruction=system_instruction, voice_name=self.voice_name)

        models_to_try = [model or DEFAULT_GEMINI_LIVE_MODEL]
        for cand in CANDIDATE_LIVE_MODELS:
            if cand not in models_to_try:
                models_to_try.append(cand)

        self._client = self._client_factory(key)
        last_err: Exception | None = None
        for idx, m in enumerate(models_to_try):
            try:
                cm = self._client.aio.live.connect(model=m, config=cfg)
                session = await cm.__aenter__()
                self._connect_cm = cm
                self._session = session
                self.model = m
                self.active = True
                self._pending_user_speech = ""
                self._turn_stream_id = None
                self._turn_output_text = ""
                self._recv_task = asyncio.create_task(self._receive_loop())
                log.info("Gemini Live connected cleanly (model=%s, voice=%s)", m, self.voice_name)
                await self._emit({
                    "type": "roxi:live_session_status",
                    "active": True,
                    "provider": "gemini_live",
                    "model": m,
                    "voice": self.voice_name,
                    "state": "listening",
                })
                return {"active": True, "model": m, "voice": self.voice_name}
            except Exception as exc:
                last_err = exc
                err_low = str(exc).lower()
                is_model_err = any(tok in err_low for tok in ("not found", "not supported", "invalid model", "404"))
                log.warning("Gemini Live connect attempt %d (%s) failed: %s", idx + 1, m, exc)
                if not is_model_err and idx == 0:
                    # Authentication / network failure should surface immediately rather than masking
                    break

        self.active = False
        raise RuntimeError(f"Failed connecting to Gemini Live: {last_err}")

    async def stop(self) -> None:
        """Close active Gemini Live session and background tasks cleanly."""
        was_active = self.active or self._session is not None
        self.active = False

        recv_task = self._recv_task
        self._recv_task = None
        if recv_task and not recv_task.done() and recv_task is not asyncio.current_task():
            recv_task.cancel()
            try:
                await recv_task
            except (asyncio.CancelledError, Exception):
                pass

        cm = self._connect_cm
        self._connect_cm = None
        self._session = None
        if cm is not None:
            try:
                await cm.__aexit__(None, None, None)
            except Exception as exc:
                log.debug("Gemini Live session cleanup note: %s", exc)

        if was_active:
            log.info("Gemini Live session closed.")
            await self._emit({
                "type": "roxi:live_session_status",
                "active": False,
                "provider": "gemini_live",
                "state": "idle",
            })

    async def send_pcm_chunk(self, pcm_bytes: bytes, sample_rate: int = 16000) -> bool:
        """Stream raw 16-bit little-endian PCM microphone audio to Gemini Live."""
        if not self.active or self._session is None or not pcm_bytes:
            return False
        async with self._send_lock:
            if not self.active or self._session is None:
                return False
            await self._session.send_realtime_input(
                audio=types.Blob(data=pcm_bytes, mime_type=f"audio/pcm;rate={int(sample_rate)}")
            )
        return True

    async def send_audio_stream_end(self) -> bool:
        """Signal temporary end of mic audio stream."""
        if not self.active or self._session is None:
            return False
        async with self._send_lock:
            if not self.active or self._session is None:
                return False
            await self._session.send_realtime_input(audio_stream_end=True)
        return True

    async def send_text(self, text: str) -> bool:
        """Send an explicit text message inside an active Live session."""
        clean = (text or "").strip()
        if not self.active or self._session is None or not clean:
            return False
        async with self._send_lock:
            await self._session.send_realtime_input(text=clean)
        return True

    async def _emit(self, payload: dict[str, Any]) -> None:
        if self._send_fn is None:
            return
        try:
            await self._send_fn(payload)
        except Exception:
            pass

    async def _flush_pending_user_speech(self) -> None:
        text = self._pending_user_speech.strip()
        if text:
            self._pending_user_speech = ""
            await self._emit({
                "type": "roxi:user_speech",
                "text": text,
                "provider": "gemini_live",
            })

    async def _receive_loop(self) -> None:
        try:
            async for response in self._session.receive():
                if not self.active:
                    break

                server_content = getattr(response, "server_content", None)
                if server_content is not None:
                    # 1. Instant barge-in / user interruption handling
                    if getattr(server_content, "interrupted", False):
                        log.info("Gemini Live barge-in triggered -> flushing frontend audio queue.")
                        self._turn_stream_id = None
                        self._turn_output_text = ""
                        await self._emit({"type": "roxi:voice_interrupted"})
                        await self._emit({"type": "roxi:voice_state", "state": "listening"})

                    # 2. Input speech transcription
                    in_tr = getattr(server_content, "input_transcription", None)
                    if in_tr is not None and getattr(in_tr, "text", None):
                        self._pending_user_speech += str(in_tr.text)
                        if getattr(in_tr, "finished", False):
                            await self._flush_pending_user_speech()

                    # 3. Output speech transcription (captions for spoken audio)
                    out_tr = getattr(server_content, "output_transcription", None)
                    if out_tr is not None and getattr(out_tr, "text", None):
                        await self._flush_pending_user_speech()
                        if not self._turn_stream_id:
                            self._turn_stream_id = f"live_{int(time.time() * 1000)}"
                            self._turn_output_text = ""
                        chunk_txt = str(out_tr.text)
                        self._turn_output_text += chunk_txt
                        await self._emit({
                            "type": "roxi:token",
                            "stream_id": self._turn_stream_id,
                            "agent_name": "ROXI · Live",
                            "text": chunk_txt,
                        })

                    # 4. Model turn native PCM audio / text parts
                    model_turn = getattr(server_content, "model_turn", None)
                    if model_turn is not None and getattr(model_turn, "parts", None):
                        await self._flush_pending_user_speech()
                        for part in model_turn.parts:
                            inline = getattr(part, "inline_data", None)
                            if inline is not None and getattr(inline, "data", None):
                                raw_data = inline.data
                                if isinstance(raw_data, str):
                                    b64_pcm = raw_data
                                else:
                                    b64_pcm = base64.b64encode(bytes(raw_data)).decode("ascii")
                                srate = _extract_sample_rate(getattr(inline, "mime_type", None), default=24000)
                                await self._emit({"type": "roxi:voice_state", "state": "speaking"})
                                await self._emit({
                                    "type": "roxi:live_audio_chunk",
                                    "audio_base64": b64_pcm,
                                    "sample_rate": srate,
                                    "channels": 1,
                                    "mime_type": getattr(inline, "mime_type", None) or f"audio/pcm;rate={srate}",
                                })
                            elif getattr(part, "text", None) and out_tr is None:
                                if not self._turn_stream_id:
                                    self._turn_stream_id = f"live_{int(time.time() * 1000)}"
                                    self._turn_output_text = ""
                                txt = str(part.text)
                                self._turn_output_text += txt
                                await self._emit({
                                    "type": "roxi:token",
                                    "stream_id": self._turn_stream_id,
                                    "agent_name": "ROXI · Live",
                                    "text": txt,
                                })

                    # 5. End of turn
                    if getattr(server_content, "turn_complete", False):
                        await self._flush_pending_user_speech()
                        if self._turn_stream_id and self._turn_output_text.strip():
                            await self._emit({
                                "type": "roxi:voice_response_complete",
                                "stream_id": self._turn_stream_id,
                                "agent_name": "ROXI · Live",
                                "full_text": self._turn_output_text.strip(),
                            })
                        self._turn_stream_id = None
                        self._turn_output_text = ""
                        await self._emit({"type": "roxi:voice_state", "state": "listening"})

                # 6. Live desktop tool calls from Gemini Live -> SecurityGateway -> tool_response
                tool_call = getattr(response, "tool_call", None)
                if tool_call is not None and getattr(tool_call, "function_calls", None):
                    await self._handle_tool_calls(tool_call.function_calls)

        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if self.active:
                log.error("Gemini Live receive loop terminated with error: %s", exc, exc_info=True)
                await self._emit({"type": "error", "message": f"Gemini Live error: {exc}"})
                await self.stop()

    async def _handle_tool_calls(self, function_calls: list[Any]) -> None:
        responses: list[types.FunctionResponse] = []
        await self._emit({"type": "roxi:voice_state", "state": "executing"})

        for fc in function_calls:
            name = str(getattr(fc, "name", "") or "")
            fc_id = getattr(fc, "id", None)
            args = dict(getattr(fc, "args", None) or {})
            log.info("Gemini Live invoked tool '%s' args=%s", name, args)

            try:
                result = await asyncio.to_thread(
                    self._orchestrator.execute_agent_tool,
                    "friday",
                    name,
                    args,
                    None,
                    False,
                )
            except Exception as err:
                result = f"ERROR: {err}"

            ok = not str(result).startswith(("ERROR:", "FAILED:", "DENIED:"))
            await self._emit({
                "type": "roxi:command_executed",
                "action": name,
                "speech": str(result),
                "verified": ok,
            })
            responses.append(
                types.FunctionResponse(
                    id=fc_id,
                    name=name,
                    response={"result": str(result)},
                )
            )

        if self.active and self._session is not None and responses:
            async with self._send_lock:
                if self.active and self._session is not None:
                    await self._session.send_tool_response(function_responses=responses)

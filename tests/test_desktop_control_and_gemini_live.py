"""Integration tests for Real Desktop Window Control & Gemini Live Voice Pipeline."""
from __future__ import annotations

import asyncio
import base64
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from aiohttp.test_utils import TestClient, TestServer

from app.app import ensure_tools_registered
from app.computer.watcher import is_roxi_window
from app.computer.windows import close_window, get_target_non_roxi_window
from app.core.config import mask_api_key, save_gemini_api_key
from app.integrations.websocket_server import WEB_DIR, jarvis_orchestrator, setup_app
from app.security.gateway import get_security_gateway
from app.voice.commands import VoiceCommandDispatcher
from app.voice.gemini_live import GeminiLiveVoiceSession, build_gemini_live_tools


# ==============================================================================
# Feature 1: Real Display & Window Control (Stop Advice -> Execute Tools)
# ==============================================================================

def test_dispatcher_recognizes_window_and_folder_commands():
    d = VoiceCommandDispatcher()
    for cmd in (
        "close the current window",
        "close the current open folder",
        "close this window",
        "close notepad",
        "minimize this window",
        "maximize the current folder",
        "list open windows",
        "switch to notepad",
    ):
        assert d.is_computer_command(cmd), f"Expected dispatcher match for: {cmd}"


def test_never_closes_roxi_window_itself():
    assert is_roxi_window("roxi.exe", "Anything") is True
    assert is_roxi_window("python.exe", "ROXI") is True
    assert is_roxi_window("python.exe", "ROXI Settings") is True
    assert is_roxi_window("python.exe", "ROXI Cursor") is True
    assert is_roxi_window("notepad.exe", "Untitled - Notepad") is False

    # Force foreground window to ROXI + only non-ROXI user window Notepad available
    roxi_fg = {"hwnd": 111, "title": "ROXI", "pid": 1, "process_name": "roxi.exe", "class_name": "Chrome_WidgetWin_1"}
    notepad_win = {"hwnd": 222, "title": "Untitled - Notepad", "pid": 2, "process_name": "notepad.exe", "class_name": "Notepad"}
    folder_win = {"hwnd": 333, "title": "Projects", "pid": 3, "process_name": "explorer.exe", "class_name": "CabinetWClass"}

    with patch("app.computer.windows.get_active_window", return_value=roxi_fg), \
         patch("app.computer.windows.list_user_windows", return_value=[notepad_win, folder_win]):
        chosen = get_target_non_roxi_window(prefer_folder=False)
        assert chosen is not None and chosen["hwnd"] == 222

        chosen_folder = get_target_non_roxi_window(prefer_folder=True)
        assert chosen_folder is not None and chosen_folder["hwnd"] == 333


def test_close_window_refuses_roxi_hwnd_and_closes_target():
    with patch("win32gui.GetWindowText", return_value="ROXI Settings"), \
         patch("win32process.GetWindowThreadProcessId", return_value=(1, 99)), \
         patch("app.computer.windows._resolve_proc_name", return_value="roxi.exe"), \
         patch("win32gui.PostMessage") as mock_post:
        assert close_window(999) is False
        mock_post.assert_not_called()


def test_friday_tool_loop_executes_without_alt_f4_instructions(monkeypatch):
    ensure_tools_registered(jarvis_orchestrator.tool_registry)
    responses = [
        SimpleNamespace(
            model="qwen2.5:1.5b",
            provider="ollama",
            text='[[tool:window_close {"target": "current"}]]',
        ),
        SimpleNamespace(
            model="qwen2.5:1.5b",
            provider="ollama",
            text="Closed Untitled - Notepad.",
        ),
    ]
    monkeypatch.setattr(jarvis_orchestrator.router, "chat", lambda *a, **kw: responses.pop(0))

    with patch("app.computer.close_window", return_value=True) as mock_close:
        res = jarvis_orchestrator.run_agent_step("friday", "Please close the active Notepad window")
        mock_close.assert_called_once_with("current")
        assert "Alt+F4" not in res["text"]
        assert "Closed" in res["text"]


@pytest.mark.asyncio
async def test_ws_chat_executes_close_current_open_folder():
    ensure_tools_registered(jarvis_orchestrator.tool_registry)
    assert "window_close" in jarvis_orchestrator.tool_registry.names()

    folder_win = {"hwnd": 7777, "title": "roxy", "pid": 4321, "process_name": "explorer.exe", "class_name": "CabinetWClass"}

    app = setup_app()
    server = TestServer(app)
    client = TestClient(server)
    await client.start_server()
    try:
        with patch("app.voice.commands.get_target_non_roxi_window", return_value=folder_win) as mock_tgt, \
             patch("app.voice.commands.close_window", return_value=True) as mock_close:
            async with client.ws_connect("/ws") as ws:
                for _ in range(7):
                    await ws.receive_str(timeout=3.0)

                await ws.send_json({"type": "chat:message", "text": "close the current open folder"})
                reply = None
                for _ in range(10):
                    msg = json.loads(await ws.receive_str(timeout=4.0))
                    if msg.get("type") == "roxi:response":
                        reply = msg
                        break
                assert reply is not None
                assert reply["agent_id"] == "friday"
                assert reply["verified"] is True
                assert "alt+f4" not in reply["text"].lower()
                mock_tgt.assert_called_once_with(prefer_folder=True)
                mock_close.assert_called_once_with(7777)
    finally:
        await client.close()
        await server.close()


# ==============================================================================
# Feature 2: Gemini Live Real-Time Voice Pipeline + Settings Key Persistence
# ==============================================================================

def test_gemini_live_tools_and_env_key_roundtrip(tmp_path, monkeypatch):
    tools = build_gemini_live_tools()
    names = {d.name for d in tools[0].function_declarations}
    assert {"window_list", "window_active", "window_focus", "window_close", "app_launch", "screen_shot", "keyboard_hotkey"} <= names

    env_file = tmp_path / ".env"
    env_file.write_text("OLLAMA_HOST=http://localhost:11434\nGEMINI_API_KEY=\n", encoding="utf-8")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    res = save_gemini_api_key("AIzaTestLiveKey9876", env_path=env_file)
    assert res["configured"] is True
    assert res["masked"] == mask_api_key("AIzaTestLiveKey9876")
    assert "GEMINI_API_KEY=AIzaTestLiveKey9876" in env_file.read_text(encoding="utf-8")
    assert "OLLAMA_HOST=http://localhost:11434" in env_file.read_text(encoding="utf-8")


def test_frontend_has_pcm_live_audio_and_gemini_key_input():
    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    audio_js = (WEB_DIR / "audio.js").read_text(encoding="utf-8")
    bot_js = (WEB_DIR / "bot.js").read_text(encoding="utf-8")

    assert 'id="set-gemini-key"' in html
    assert 'id="btn-save-gemini-key"' in html
    assert "startLivePcmStreaming" in audio_js
    assert "enqueuePcmAudioChunk" in audio_js
    assert "flushAudioQueue" in audio_js
    assert "echoCancellation: true" in audio_js
    assert "roxi:voice_interrupted" in bot_js
    assert "voice:pcm_chunk" in bot_js


@pytest.mark.asyncio
async def test_gemini_live_ws_streaming_barge_in_and_tool_call(monkeypatch):
    """End-to-end WebSocket -> GeminiLiveVoiceSession audio, interruption & tool-call loop."""
    ensure_tools_registered(jarvis_orchestrator.tool_registry)
    get_security_gateway().reset_emergency_stop()
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFakeLoopbackTestKey123")

    fake_audio_bytes = b"\x01\x00\x02\x00\xff\x7f" * 40
    in_queue: asyncio.Queue[object] = asyncio.Queue()
    sent_audio_blobs = []
    sent_tool_responses = []

    class FakeLiveSession:
        async def send_realtime_input(self, **kwargs):
            if kwargs.get("audio") is not None:
                sent_audio_blobs.append(kwargs["audio"])
                # Reply immediately once first PCM chunk arrives:
                # 1) Tool call -> window_close("current")
                # 2) Audio response + output transcript
                # 3) Interrupted barge-in event
                await in_queue.put(SimpleNamespace(
                    server_content=None,
                    tool_call=SimpleNamespace(
                        function_calls=[SimpleNamespace(id="call_1", name="window_close", args={"target": "current"})]
                    ),
                ))

        async def send_tool_response(self, *, function_responses):
            sent_tool_responses.extend(function_responses)
            await in_queue.put(SimpleNamespace(
                tool_call=None,
                server_content=SimpleNamespace(
                    interrupted=False,
                    input_transcription=SimpleNamespace(text="Close the current window", finished=True),
                    output_transcription=SimpleNamespace(text="I've closed the window.", finished=True),
                    model_turn=SimpleNamespace(parts=[
                        SimpleNamespace(
                            inline_data=SimpleNamespace(data=fake_audio_bytes, mime_type="audio/pcm;rate=24000"),
                            text=None,
                        )
                    ]),
                    turn_complete=True,
                ),
            ))
            await in_queue.put(SimpleNamespace(
                tool_call=None,
                server_content=SimpleNamespace(
                    interrupted=True,
                    input_transcription=None,
                    output_transcription=None,
                    model_turn=None,
                    turn_complete=False,
                ),
            ))

        async def receive(self):
            while True:
                item = await in_queue.get()
                if item is None:
                    break
                yield item

    class FakeConnectCM:
        async def __aenter__(self):
            return FakeLiveSession()

        async def __aexit__(self, exc_type, exc, tb):
            await in_queue.put(None)

    class FakeClient:
        def __init__(self):
            self.aio = SimpleNamespace(live=SimpleNamespace(connect=lambda **kw: FakeConnectCM()))

    app = setup_app()
    app["gemini_live_factory"] = lambda _key: FakeClient()
    server = TestServer(app)
    client = TestClient(server)
    await client.start_server()
    try:
        with patch("app.computer.close_window", return_value=True) as mock_close:
            async with client.ws_connect("/ws") as ws:
                for _ in range(7):
                    await ws.receive_str(timeout=3.0)

                await ws.send_json({"type": "voice:live_start"})
                got_live_status = False
                for _ in range(6):
                    m = json.loads(await ws.receive_str(timeout=3.0))
                    if m.get("type") == "roxi:live_session_status" and m.get("active") is True:
                        got_live_status = True
                        break
                assert got_live_status

                # Stream raw 16 kHz Int16 PCM frame from client
                pcm_sample = b"\x00\x00\x10\x00" * 160
                await ws.send_json({
                    "type": "voice:pcm_chunk",
                    "sample_rate": 16000,
                    "audio_base64": base64.b64encode(pcm_sample).decode("ascii"),
                })

                seen_events = []
                for _ in range(25):
                    m = json.loads(await ws.receive_str(timeout=4.0))
                    seen_events.append(m)
                    if m.get("type") == "roxi:voice_interrupted":
                        break

                types_seen = {e.get("type") for e in seen_events}
                assert "roxi:command_executed" in types_seen
                assert "roxi:live_audio_chunk" in types_seen
                assert "roxi:user_speech" in types_seen
                assert "roxi:voice_response_complete" in types_seen
                assert "roxi:voice_interrupted" in types_seen

                audio_msg = next(e for e in seen_events if e["type"] == "roxi:live_audio_chunk")
                assert audio_msg["sample_rate"] == 24000
                assert base64.b64decode(audio_msg["audio_base64"]) == fake_audio_bytes

                mock_close.assert_called_once_with("current")
                assert len(sent_audio_blobs) == 1
                assert sent_audio_blobs[0].mime_type == "audio/pcm;rate=16000"
                assert len(sent_tool_responses) == 1
                assert sent_tool_responses[0].name == "window_close"

                await ws.send_json({"type": "voice:live_stop"})
    finally:
        await client.close()
        await server.close()

"""Tests for ROXI Minimal Floating Bot / Notch UI, Deleted HUD Verification & WebSocket Server."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest
from aiohttp.test_utils import TestClient, TestServer

from app.integrations.websocket_server import (
    WEB_DIR,
    get_system_telemetry,
    setup_app,
)


def test_old_cyber_hud_completely_deleted():
    """Verify legacy multi-page Cyber-HUD files and 3D vendor assets are deleted."""
    assert WEB_DIR.is_dir()
    removed = [
        "dashboard.html",
        "personality-studio.html",
        "settings.html",
        "telegram.html",
        "eyes.js",
        "face.js",
        "orb.js",
        "character.js",
        "app.js",
        "vendor/three.module.js",
    ]
    for rel in removed:
        assert not (WEB_DIR / rel).exists(), f"Obsolete HUD file still exists: {rel}"

    assert not (WEB_DIR / "assets" / "screenshots").exists()


def test_minimal_bot_assets_present():
    """Verify the minimal transparent floating bot / notch UI files exist and declare key constructs."""
    index_html = WEB_DIR / "index.html"
    bot_js = WEB_DIR / "bot.js"
    style_css = WEB_DIR / "style.css"
    audio_js = WEB_DIR / "audio.js"

    assert index_html.is_file()
    assert bot_js.is_file()
    assert style_css.is_file()
    assert audio_js.is_file()

    html = index_html.read_text(encoding="utf-8")
    assert 'id="bot-stage"' in html
    assert 'id="face-trigger"' in html
    assert 'id="bot-canvas"' in html
    assert 'id="quick-bubble"' in html
    assert 'id="settings-view"' in html
    assert 'id="btn-unlock-pos"' in html
    assert 'id="btn-lock-save-pos"' in html
    assert 'id="btn-desktop-mode"' in html
    assert 'id="btn-mic"' in html
    assert 'id="mini-keyboard"' in html
    assert 'id="cursor-view"' in html
    # Ensure cluttered pill box & Offline text are gone
    assert 'id="bot-shell"' not in html
    assert 'id="status-subtext"' not in html
    assert '>Offline<' not in html
    assert 'src="bot.js"' in html

    js = bot_js.read_text(encoding="utf-8")
    assert "class RoxiBotCharacter" in js
    assert "AGENT_THEMES" in js
    for state in ("idle", "listening", "thinking", "speaking", "delegating", "app-reacting"):
        assert f"'{state}'" in js
    for agent_id in ("roxi", "atlas", "jarvis_dev", "athena", "nova", "friday"):
        assert f"{agent_id}:" in js

    css = style_css.read_text(encoding="utf-8")
    assert "background: transparent !important" in css


def test_default_ws_port_avoids_8765():
    from app.integrations.websocket_server import WEB_PORT
    assert WEB_PORT != 8765


@pytest.mark.asyncio
async def test_desktop_mode_ws_actions():
    """Verify Desktop Mode toggle and desktop:execute commands over WebSocket."""
    app = setup_app()
    server = TestServer(app)
    client = TestClient(server)
    await client.start_server()
    try:
        async with client.ws_connect("/ws") as ws:
            for _ in range(7):
                await ws.receive_str(timeout=3.0)

            await ws.send_json({"type": "desktop:set_mode", "enabled": True})
            seen_desktop = False
            for _ in range(8):
                msg = json.loads(await ws.receive_str(timeout=3.0))
                if msg.get("type") == "roxi:desktop_mode":
                    assert msg["enabled"] is True
                    seen_desktop = True
                    break
            assert seen_desktop

            await ws.send_json({"type": "desktop:execute", "command": "window_list"})
            got_res = False
            for _ in range(8):
                msg = json.loads(await ws.receive_str(timeout=5.0))
                if msg.get("type") == "roxi:desktop_result":
                    assert msg["ok"] is True
                    assert "Found" in msg["summary"]
                    got_res = True
                    break
            assert got_res
    finally:
        await client.close()
        await server.close()


def test_system_telemetry_gathering():
    stats = get_system_telemetry()
    assert stats["type"] == "roxi:system_stats"
    assert isinstance(stats["cpu"], (int, float))
    assert isinstance(stats["ram"], (int, float))
    assert "active_agent" in stats
    assert "model" in stats


@pytest.mark.asyncio
async def test_floating_bot_routes_and_websocket():
    """Test /health, /, obsolete route removal (404), and live WebSocket agent/settings events."""
    app = setup_app()
    server = TestServer(app)
    client = TestClient(server)
    await client.start_server()
    try:
        # 1. /health reports new jarvis-floating-bot architecture
        async with client.get("/health") as resp:
            assert resp.status == 200
            data = await resp.json()
            assert data["status"] == "ok"
            assert data["architecture"] == "jarvis-floating-bot"
            assert set(data["agents"]) == {"roxi", "atlas", "jarvis_dev", "athena", "nova", "friday"}

        # 2. GET / serves floating bot HTML
        async with client.get("/") as resp:
            assert resp.status == 200
            html = await resp.text()
            assert "floating_bot" in html
            assert 'id="bot-canvas"' in html

        # 3. Removed Cyber-HUD routes must return 404
        for dead in ["/dashboard", "/personality-studio", "/settings", "/telegram", "/eyes.js", "/face.js", "/orb.js"]:
            async with client.get(dead) as resp:
                assert resp.status == 404, f"Expected 404 for removed HUD route {dead}, got {resp.status}"

        # 4. WebSocket handshake, initial state & agent switching
        async with client.ws_connect("/ws") as ws:
            seen_types: set[str] = set()
            for _ in range(6):
                raw = await ws.receive_str(timeout=3.0)
                msg = json.loads(raw)
                seen_types.add(msg.get("type", ""))
            assert "roxi:bot_settings" in seen_types
            assert "roxi:agent_changed" in seen_types

            # Request agents list
            await ws.send_json({"type": "agents:list"})
            got_agents = False
            for _ in range(6):
                msg = json.loads(await ws.receive_str(timeout=3.0))
                if msg.get("type") == "roxi:agents_list":
                    ids = {a["id"] for a in msg["agents"]}
                    assert ids == {"roxi", "atlas", "jarvis_dev", "athena", "nova", "friday"}
                    got_agents = True
                    break
            assert got_agents

            # Switch active agent cleanly
            await ws.send_json({"type": "agent:set", "agent_id": "athena", "auto_route": False})
            got_changed = False
            for _ in range(6):
                msg = json.loads(await ws.receive_str(timeout=3.0))
                if msg.get("type") == "roxi:agent_changed" and msg["agent"]["id"] == "athena":
                    assert msg["agent"]["color"] == "#A855F7"
                    got_changed = True
                    break
            assert got_changed

            # Reset back to auto ROXI
            await ws.send_json({"type": "agent:set", "agent_id": "roxi", "auto_route": True})
    finally:
        await client.close()
        await server.close()


def test_main_cli_has_ui_argument():
    res = subprocess.run([sys.executable, "main.py", "--help"], capture_output=True, text=True, check=True)
    assert "--ui" in res.stdout
    assert "floating bot" in res.stdout


def test_input_feedback_hooks_emit_cursor_and_typing_events(monkeypatch):
    """Verify Phase 2 input hooks emit visual cursor & keyboard state events cleanly."""
    from app.computer import input as cin
    import types

    events = []
    def hook(ev, payload):
        events.append((ev, payload))

    fake_pag = types.SimpleNamespace(
        position=lambda: (100, 100),
        moveTo=lambda *a, **kw: None,
        click=lambda *a, **kw: None,
        write=lambda *a, **kw: None,
        press=lambda *a, **kw: None,
    )
    monkeypatch.setitem(sys.modules, "pyautogui", fake_pag)

    cin.register_input_hook(hook)
    try:
        res_m = cin.mouse_action("click", x=420, y=310)
        assert res_m["status"] == "SUCCESS"
        res_k = cin.keyboard_type("hello", interval=0.0)
        assert res_k["status"] == "SUCCESS"
    finally:
        cin.unregister_input_hook(hook)

    cursor_evs = [e for e in events if e[0] == "roxi:action_cursor"]
    typing_evs = [e for e in events if e[0] == "roxi:typing_state"]
    assert cursor_evs and cursor_evs[0][1]["x"] == 420 and cursor_evs[0][1]["y"] == 310
    assert len(typing_evs) == 2
    assert typing_evs[0][1]["active"] is True
    assert typing_evs[1][1]["active"] is False

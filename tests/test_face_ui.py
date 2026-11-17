"""Tests for ROXI Interactive Digital Face, Web UI, and Telemetry WebSocket."""
import json
import pytest
from pathlib import Path
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from app.core.config import PROJECT_ROOT
from app.integrations.websocket_server import (
    WEB_DIR,
    get_system_telemetry,
    setup_app,
)


def test_face_web_assets_exist():
    """Verify all front-end digital face assets are present and self-contained offline."""
    assert WEB_DIR.is_dir(), f"Web UI directory missing: {WEB_DIR}"

    index_html = WEB_DIR / "index.html"
    assert index_html.is_file()
    html_content = index_html.read_text(encoding="utf-8")
    assert "face-canvas" in html_content
    assert "waveform-canvas" in html_content
    assert "model-badge" in html_content
    assert "cpu-val" in html_content
    assert "vram-val" in html_content
    assert "ROXI" in html_content

    style_css = WEB_DIR / "style.css"
    assert style_css.is_file()
    css_content = style_css.read_text(encoding="utf-8")
    assert "--bg-primary: #050608;" in css_content
    assert "--color-cyan: #00D9FF;" in css_content

    face_js = WEB_DIR / "face.js"
    assert face_js.is_file()
    face_code = face_js.read_text(encoding="utf-8")
    assert "class RoxiFace" in face_code
    assert "export const STATES = {" in face_code
    assert "IDLE: 0" in face_code
    assert "SPEAKING: 3" in face_code

    audio_js = WEB_DIR / "audio.js"
    assert audio_js.is_file()
    audio_code = audio_js.read_text(encoding="utf-8")
    assert "class RoxiAudio" in audio_code
    assert "playBase64Audio" in audio_code

    three_js = WEB_DIR / "vendor" / "three.module.js"
    assert three_js.is_file()
    # Offline Three.js library must be non-trivial size (>500KB)
    assert three_js.stat().st_size > 500_000


def test_system_telemetry_gathering():
    """Verify live hardware telemetry collects CPU, RAM, GPU, VRAM, and model info."""
    stats = get_system_telemetry()
    assert isinstance(stats, dict)
    assert stats["type"] == "roxi:system_stats"
    assert "cpu" in stats and isinstance(stats["cpu"], (int, float))
    assert "ram" in stats and isinstance(stats["ram"], (int, float))
    assert "gpu" in stats
    assert "vram" in stats
    assert "model" in stats
    assert "timestamp" in stats


@pytest.mark.asyncio
async def test_web_routes_and_static_serving():
    """Test HTTP health endpoint, root face UI, and static file serving."""
    app = setup_app()
    server = TestServer(app)
    client = TestClient(server)
    await client.start_server()
    try:
        # 1. GET /health
        resp = await client.get("/health")
        assert resp.status == 200
        data = await resp.json()
        assert data["status"] == "ok"
        assert "model" in data

        # 2. GET / (Digital Face index.html)
        resp = await client.get("/")
        assert resp.status == 200
        text = await resp.text()
        assert 'id="face-canvas"' in text
        assert "ROXI" in text

        # 3. GET /style.css
        resp = await client.get("/style.css")
        assert resp.status == 200
        css = await resp.text()
        assert "--color-cyan" in css

        # 4. GET /face.js
        resp = await client.get("/face.js")
        assert resp.status == 200
        js = await resp.text()
        assert "RoxiFace" in js

        # 5. GET Stitch dedicated workstation views
        for path in ["/dashboard", "/personality-studio", "/settings", "/telegram"]:
            async with client.get(path) as view_resp:
                assert view_resp.status == 200, f"Could not load view {path}"
                view_html = await view_resp.text()
                assert "ROXI" in view_html
                await view_resp.read()
    finally:
        await client.close()
        await server.close()


def test_main_cli_has_ui_argument():
    """Verify main.py includes the --ui argument for launching the interactive digital face."""
    import subprocess
    import sys

    res = subprocess.run(
        [sys.executable, "main.py", "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--ui" in res.stdout
    assert "interactive 3D digital face HUD" in res.stdout

"""Unit & Integration tests for ROXI Expressive Robotic Eyes AI Interface."""
import json
import pytest
from pathlib import Path
from aiohttp.test_utils import TestClient, TestServer

from app.core.config import PROJECT_ROOT
from app.personalities import personality_manager, PersonalityManager
from app.integrations.websocket_server import setup_app, WEB_DIR


def test_robotic_eyes_files_present():
    """Verify that eyes.js and character adapter exist and contain core classes."""
    eyes_js = WEB_DIR / "eyes.js"
    assert eyes_js.is_file(), f"Missing eyes.js at {eyes_js}"
    content = eyes_js.read_text(encoding="utf-8")
    assert "class RoxiEyes" in content
    assert "export const ROBOTIC_EMOTIONS = {" in content
    assert "IDLE: 'idle'" in content
    assert "SARCASTIC: 'sarcastic'" in content
    assert "HAPPY: 'happy'" in content
    assert "ANGRY: 'angry'" in content
    assert "CONFUSED: 'confused'" in content
    assert "SURPRISED: 'surprised'" in content

    char_js = WEB_DIR / "character.js"
    assert char_js.is_file()
    char_content = char_js.read_text(encoding="utf-8")
    assert "RoxiCharacter" in char_content
    assert "RoxiEyes" in char_content


def test_personality_robotic_eye_configurations():
    """Verify that each personality has robotic eye parameters configured."""
    expected_personalities = ["rex", "aria", "eva", "victor"]
    dir_path = PROJECT_ROOT / "app" / "personalities"

    for pid in expected_personalities:
        anim_json = dir_path / pid / "animation.json"
        assert anim_json.is_file()
        cfg = json.loads(anim_json.read_text(encoding="utf-8"))

        assert cfg.get("avatar_mode") in ("eyes", "character")
        assert cfg.get("eye_type") == "robotic_expressive"
        assert "color_primary" in cfg
        assert "pupil_style" in cfg
        assert "blink_interval_min" in cfg
        assert "blink_interval_max" in cfg
        assert "signature_emotions" in cfg
        assert len(cfg["signature_emotions"]) >= 6
        assert "default_emotion" in cfg


def test_robotic_eyes_avatar_modes():
    """Verify avatar mode switching supports 'eyes', 'character', 'orb', 'off'."""
    pm = PersonalityManager()

    # Set to eyes
    res = pm.set_avatar_mode("eyes")
    assert pm.avatar_mode == "eyes"
    assert res["avatar_mode"] == "eyes"

    # Set to orb
    pm.set_avatar_mode("orb")
    assert pm.avatar_mode == "orb"

    # Set to off
    pm.set_avatar_mode("off")
    assert pm.avatar_mode == "off"

    # Backwards compatibility: 'character'
    pm.set_avatar_mode("character")
    assert pm.avatar_mode == "character"

    # Reset back to eyes
    pm.set_avatar_mode("eyes")
    assert pm.avatar_mode == "eyes"


@pytest.mark.asyncio
async def test_robotic_eyes_web_endpoints_and_settings():
    """Verify web server serves eyes.js and index.html contains eye settings controls."""
    app = setup_app()
    server = TestServer(app)
    client = TestClient(server)
    await client.start_server()
    try:
        # 1. GET /eyes.js
        async with client.get("/eyes.js") as resp:
            assert resp.status == 200
            js_text = await resp.text()
            assert "class RoxiEyes" in js_text
            assert "ROBOTIC_EMOTIONS" in js_text
            assert "EYE_SHAPES" in js_text

        # 2. GET / and verify robotic eye controls and badges
        async with client.get("/") as resp:
            assert resp.status == 200
            html = await resp.text()

            # Robot Display Enclosure & Screen Bezel
            assert "robot-display-enclosure" in html
            assert "robot-screen-bezel" in html
            assert "screen-glass-glare" in html

            # Eye settings controls
            assert "setting-anim-toggle" in html
            assert "setting-eye-shape" in html
            assert "setting-eye-color" in html
            assert "setting-eye-scale" in html
            assert "setting-eye-glow" in html
            assert "setting-anim-speed" in html
            assert "setting-blink-freq" in html
            assert "setting-expr-intensity" in html
            assert "setting-expr-select" in html

            # Verify 18 emotions are in the select dropdown
            emotions = ["normal", "happy", "excited", "sad", "angry", "confused", "curious",
                        "surprised", "sleepy", "bored", "sarcastic", "thinking", "listening",
                        "speaking", "focused", "loving", "embarrassed", "playful"]
            for em in emotions:
                assert f'value="{em}"' in html, f"Emotion {em} missing from dropdown"

            # Robotic eye badges (no old character photo thumbnails in active cards)
            assert "eye-preview-badge rex-badge" in html
            assert "eye-preview-badge aria-badge" in html
            assert "eye-preview-badge eva-badge" in html
            assert "eye-preview-badge victor-badge" in html

    finally:
        await client.close()
        await server.close()

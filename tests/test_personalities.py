"""Unit & Integration tests for ROXI Multi-Personality AI Companion Ecosystem."""
import json
import pytest
from pathlib import Path
from PIL import Image
from aiohttp.test_utils import TestClient, TestServer

from app.core.config import PROJECT_ROOT
from app.personalities import personality_manager, PersonalityManager
from app.integrations.websocket_server import setup_app, AVATARS_DIR, WEB_DIR


def test_four_new_original_images_authenticated():
    """Verify that all four new companion artwork designs are generated, staged, and intact."""
    expected_personalities = ["rex", "aria", "eva", "victor"]

    for pid in expected_personalities:
        # Check assets/avatars/<pid>/original.png
        p1 = AVATARS_DIR / pid / "original.png"
        assert p1.is_file(), f"Original image missing for {pid}: {p1}"
        assert p1.stat().st_size > 50_000, f"Original image too small for {pid}: {p1.stat().st_size} bytes"

        # Check app/ui/web/assets/avatars/<pid>/original.png
        p2 = WEB_DIR / "assets" / "avatars" / pid / "original.png"
        assert p2.is_file(), f"Web asset missing for {pid}: {p2}"
        assert p2.stat().st_size == p1.stat().st_size

        # Verify image opens with PIL and has valid dimensions
        with Image.open(p1) as img:
            assert img.width >= 500 and img.height >= 500, f"Dimensions too small for {pid}: {img.size}"


def test_companion_configurations_valid():
    """Verify each companion has valid personality.json, voice.json, and animation.json."""
    expected = ["rex", "aria", "eva", "victor"]
    dir_path = PROJECT_ROOT / "app" / "personalities"

    for pid in expected:
        p_json = dir_path / pid / "personality.json"
        v_json = dir_path / pid / "voice.json"
        a_json = dir_path / pid / "animation.json"

        assert p_json.is_file(), f"Missing personality.json for {pid}"
        assert v_json.is_file(), f"Missing voice.json for {pid}"
        assert a_json.is_file(), f"Missing animation.json for {pid}"

        cfg = json.loads(p_json.read_text(encoding="utf-8"))
        assert cfg["id"] == pid
        assert "system_prompt" in cfg and len(cfg["system_prompt"]) > 50
        assert "color_scheme" in cfg

        voice = json.loads(v_json.read_text(encoding="utf-8"))
        assert "voice_en" in voice
        assert "rate" in voice
        assert "pitch" in voice

        anim = json.loads(a_json.read_text(encoding="utf-8"))
        assert "color_primary" in anim
        assert "face_coords" in anim


def test_personality_manager_routing_and_switching():
    """Verify dynamic switching, routing mode, and intent classification."""
    pm = PersonalityManager()

    # 1. Default companion
    assert pm.active_id in ("rex", "aria", "eva", "victor")

    # 2. Manual switch to Aria
    res = pm.set_active_personality("aria")
    assert pm.active_id == "aria"
    assert "aria" in res["name"].lower()
    prompt = pm.get_system_prompt()
    assert "mentor" in prompt.lower() or "thermodynamics" in prompt.lower()
    voice, rate, pitch, vol = pm.get_voice_params("Explain entropy")
    assert "Neerja" in voice or "Swara" in voice

    # 3. Manual switch to Eva
    pm.set_active_personality("eva")
    assert pm.active_id == "eva"
    prompt = pm.get_system_prompt()
    assert "social" in prompt.lower() or "relationship" in prompt.lower()
    voice, rate, pitch, vol = pm.get_voice_params("I felt nervous")
    assert "Ava" in voice or "Swara" in voice

    # 4. Manual switch to Victor
    pm.set_active_personality("victor")
    assert pm.active_id == "victor"
    prompt = pm.get_system_prompt()
    assert "business" in prompt.lower() or "startup" in prompt.lower()
    voice, rate, pitch, vol = pm.get_voice_params("What is CAC?")
    assert "Christopher" in voice or "Prabhat" in voice

    # 5. Manual switch to Rex
    pm.set_active_personality("rex")
    assert pm.active_id == "rex"
    prompt = pm.get_system_prompt()
    assert "brutally honest" in prompt.lower() or "roxi" in prompt.lower()
    voice, rate, pitch, vol = pm.get_voice_params("Wake me up")
    assert "Andrew" in voice or "Madhur" in voice

    # 6. Avatar Mode switching
    pm.set_avatar_mode("orb")
    assert pm.avatar_mode == "orb"
    pm.set_avatar_mode("character")
    assert pm.avatar_mode == "character"


def test_intent_classification_and_auto_routing():
    """Verify auto-routing engine routes correctly based on query intent."""
    pm = PersonalityManager()
    pm.set_routing_mode("auto")
    assert pm.routing_mode == "auto"

    # Engineering / Academics -> Aria
    aria_queries = [
        "Can you explain the Carnot cycle in thermodynamics?",
        "How do I calculate bending moment in a cantilever beam?",
        "Write a Python function to solve differential equations.",
        "Teach me Young's modulus from first principles.",
    ]
    for q in aria_queries:
        target, reason = pm.classify_intent(q)
        assert target == "aria", f"Expected 'aria' for '{q}', got '{target}'"

    # Social / Relationships -> Eva
    eva_queries = [
        "I feel awkward approaching people at events, how do I overcome this?",
        "How do I talk to my crush without getting nervous?",
        "Can we roleplay an uncomfortable conversation with a friend?",
        "How do I set healthy social boundaries?",
    ]
    for q in eva_queries:
        target, reason = pm.classify_intent(q)
        assert target == "eva", f"Expected 'eva' for '{q}', got '{target}'"

    # Business / Startups -> Victor
    victor_queries = [
        "What is my customer acquisition cost (CAC) and LTV ratio?",
        "How should I structure my seed round pitch deck for investors?",
        "How do I analyze the TAM and SAM for an AI SaaS startup?",
        "Review my business model pricing strategy.",
    ]
    for q in victor_queries:
        target, reason = pm.classify_intent(q)
        assert target == "victor", f"Expected 'victor' for '{q}', got '{target}'"

    # General / Daily / Accountability -> Rex
    rex_queries = [
        "Hey what's the weather tomorrow?",
        "I have zero motivation to get out of bed today, roast me.",
        "Tell me a funny joke to kill time.",
        "Remind me to finish my laundry tonight.",
    ]
    for q in rex_queries:
        target, reason = pm.classify_intent(q)
        assert target == "rex", f"Expected 'rex' for '{q}', got '{target}'"


def test_isolated_transcripts():
    """Verify per-companion isolated conversational transcripts."""
    pm = PersonalityManager()

    pm.clear_transcript("rex")
    pm.clear_transcript("aria")

    pm.add_transcript_message("rex", "user", "Rex test message")
    pm.add_transcript_message("rex", "assistant", "Rex reply")

    pm.add_transcript_message("aria", "user", "Aria engineering query")

    rex_hist = pm.get_transcript("rex")
    aria_hist = pm.get_transcript("aria")

    assert len(rex_hist) == 2
    assert rex_hist[0]["content"] == "Rex test message"
    assert len(aria_hist) == 1
    assert aria_hist[0]["content"] == "Aria engineering query"


@pytest.mark.asyncio
async def test_companion_web_routes():
    """Verify server hosts companion HUD, avatar images, and JS engines."""
    app = setup_app()
    server = TestServer(app)
    client = TestClient(server)
    await client.start_server()
    try:
        # 1. GET / serves companion HUD
        async with client.get("/") as resp:
            assert resp.status == 200
            html = await resp.text()
            assert "character-canvas" in html
            assert "orb-canvas" in html
            assert "data-personality" in html
            assert "routing-pill" in html
            assert "Aria" in html
            assert "Eva" in html
            assert "Victor" in html
            assert "Rex" in html

        # 2. GET avatar images
        for pid in ["rex", "aria", "eva", "victor"]:
            async with client.get(f"/assets/avatars/{pid}/original.png") as resp:
                assert resp.status == 200, f"Could not fetch avatar for {pid}"
                assert resp.content_type.startswith("image/png")
                await resp.read()

        # 3. GET character.js & orb.js
        async with client.get("/character.js") as resp:
            assert resp.status == 200
            assert "RoxiCharacter" in (await resp.text())

        async with client.get("/orb.js") as resp:
            assert resp.status == 200
            assert "RoxiOrb" in (await resp.text())

    finally:
        await client.close()
        await server.close()

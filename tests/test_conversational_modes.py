"""Unit tests for ROXI Conversational Intelligence Modes (Fast Mode vs Accurate Mode)."""
import pytest
from app.models.router import (
    ModelRouter,
    FAST_MODE_INSTRUCTION,
    ACCURATE_MODE_INSTRUCTION,
)


def test_default_intelligence_mode():
    router = ModelRouter()
    assert router.intelligence_mode == "fast"
    assert "one or two direct sentences" in FAST_MODE_INSTRUCTION
    assert "10–35 words" in FAST_MODE_INSTRUCTION


def test_set_intelligence_mode():
    router = ModelRouter()
    assert router.set_intelligence_mode("accurate") == "accurate"
    assert router.intelligence_mode == "accurate"
    assert router.set_intelligence_mode("fast") == "fast"
    assert router.intelligence_mode == "fast"

    # Invalid mode falls back safely to current/fast mode
    assert router.set_intelligence_mode("invalid_mode") == "fast"


def test_trigger_based_mode_detection():
    router = ModelRouter()
    router.set_intelligence_mode("fast")

    # Regular conversational prompt remains in Fast Mode
    assert router.detect_mode("What time is it in Tokyo?") == "fast"
    assert router.detect_mode("Tell me a funny joke.") == "fast"

    # Triggers promote query to Accurate Mode
    assert router.detect_mode("Give me the most accurate answer for this problem.") == "accurate"
    assert router.detect_mode("Please think carefully before responding.") == "accurate"
    assert router.detect_mode("verify this calculation for me: 45 * 89") == "accurate"
    assert router.detect_mode("Make sure this is correct.") == "accurate"
    assert router.detect_mode("I need an accurate answer.") == "accurate"


def test_mode_instruction_injection():
    router = ModelRouter()
    router.set_intelligence_mode("fast")

    # Fast mode instructions enforce brevity
    fast_inst = router.get_mode_instruction("What is quantum entanglement?")
    assert "FAST CONVERSATIONAL MODE" in fast_inst
    assert "10–35 words" in fast_inst

    # Accurate mode instructions enforce step-by-step rigor
    acc_inst = router.get_mode_instruction("verify this theorem carefully.")
    assert "ACCURATE MODE" in acc_inst
    assert "Verify facts, calculations" in acc_inst


def test_model_selection_respects_intelligence_mode():
    router = ModelRouter()

    # Fast Mode: Chooses ultra-fast compact models (1.5B)
    router.set_intelligence_mode("fast")
    fast_model = router.select_local_model("Hello, how are you today?")
    assert "1.5b" in fast_model.lower() or "1b" in fast_model.lower()

    # Accurate Mode: Escalates to larger reasoning model (4B/7B)
    router.set_intelligence_mode("accurate")
    acc_model = router.select_local_model("Hello, how are you today?")
    assert "4b" in acc_model.lower() or "7b" in acc_model.lower() or "3b" in acc_model.lower()

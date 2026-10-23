"""Config + permissions + terminal classification (no LLM needed)."""
from app.core.config import settings
from app.security.permissions import (
    PermissionLevel,
    classify_terminal_command,
    needs_confirmation,
)


def test_settings_have_sane_defaults():
    assert settings.ollama_host.startswith("http")
    assert settings.ollama_model  # configured, not hard-coded elsewhere
    assert settings.max_steps >= 1


def test_l2_l3_require_confirmation_by_default():
    assert needs_confirmation(PermissionLevel.L2_CONSEQUENTIAL) is True
    assert needs_confirmation(PermissionLevel.L3_HIGH_RISK) is True


def test_terminal_classifier_blocks_dangerous():
    assert classify_terminal_command("rm -rf /") == PermissionLevel.L3_HIGH_RISK
    assert classify_terminal_command("pip install requests") == PermissionLevel.L2_CONSEQUENTIAL
    assert classify_terminal_command("dir") in (PermissionLevel.L1_LOW_RISK, PermissionLevel.L2_CONSEQUENTIAL)

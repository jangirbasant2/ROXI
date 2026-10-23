"""Logging with secret redaction. Never log API keys, tokens, or passwords."""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path

from app.core.config import PROJECT_ROOT, settings

_SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key\s*[:=]\s*)(['\"]?)([^\s'\"]+)(['\"]?)"),
    re.compile(r"(?i)(bearer\s+)([A-Za-z0-9\-._~+/=]+)"),
    re.compile(r"(?i)(password\s*[:=]\s*)(['\"]?)([^\s'\"]+)(['\"]?)"),
    re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(xox[bpas]-[A-Za-z0-9\-]+)"),
]


def redact(text: str) -> str:
    redacted = text
    for pat in _SECRET_PATTERNS:
        redacted = pat.sub(lambda m: m.group(0)[: min(len(m.group(0)), 12)] + "***REDACTED***" if len(m.groups()) == 1 else "".join(
            g + "***" if i == 2 else g for i, g in enumerate(m.groups())
        ) if m.groups() else "***REDACTED***", redacted)
        # Simpler fallback: mask long token-looking strings is handled above.
    # Extra safety: mask anything explicitly marked
    for secret, label in (
        (settings.gemini_api_key, "***GEMINI_KEY***"),
        (os.getenv("TELEGRAM_BOT_TOKEN", ""), "***TELEGRAM_TOKEN***"),
        (os.getenv("TWILIO_AUTH_TOKEN", ""), "***TWILIO_TOKEN***"),
    ):
        if secret and secret in redacted:
            redacted = redacted.replace(secret, label)
    return redacted


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            if isinstance(record.msg, str):
                record.msg = redact(record.msg)
            if record.args:
                record.args = tuple(redact(str(a)) if isinstance(a, str) else a for a in record.args) if isinstance(record.args, tuple) else redact(str(record.args))
        except Exception:
            pass
        return True


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logger.setLevel(level)

    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
    filt = RedactingFilter()

    console = logging.StreamHandler()
    console.setFormatter(fmt)
    console.addFilter(filt)
    logger.addHandler(console)

    try:
        log_dir = PROJECT_ROOT / "logs"
        log_dir.mkdir(exist_ok=True)
        fh = logging.FileHandler(log_dir / "roxi.log", encoding="utf-8")
        fh.setFormatter(fmt)
        fh.addFilter(filt)
        logger.addHandler(fh)
    except Exception:
        pass

    logger.propagate = False
    return logger

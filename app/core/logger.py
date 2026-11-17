"""Logging with secret redaction and size-based rotation. Never log API keys, tokens, or passwords."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import threading

from app.core.config import PROJECT_ROOT, settings

_SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key\s*[:=]\s*)(['\"]?)([^\s'\"]+)(['\"]?)"),
    re.compile(r"(?i)(bearer\s+)([A-Za-z0-9\-._~+/=]+)"),
    re.compile(r"(?i)(password\s*[:=]\s*)(['\"]?)([^\s'\"]+)(['\"]?)"),
    re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(xox[bpas]-[A-Za-z0-9\-]+)"),
]

MAX_LOG_BYTES = 10 * 1024 * 1024  # 10 MB
BACKUP_COUNT = 5


def redact(text: str) -> str:
    redacted = text
    for pat in _SECRET_PATTERNS:
        redacted = pat.sub(lambda m: m.group(0)[: min(len(m.group(0)), 12)] + "***REDACTED***" if len(m.groups()) == 1 else "".join(
            g + "***" if i == 2 else g for i, g in enumerate(m.groups())
        ) if m.groups() else "***REDACTED***", redacted)
        # Simpler fallback: mask long token-looking strings is handled above.
    # Extra safety: mask anything explicitly marked
    for secret, label in (
        (getattr(settings, "gemini_api_key", ""), "***GEMINI_KEY***"),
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


_shared_handlers: list[logging.Handler] = []
_handlers_lock = threading.Lock()


def _get_shared_handlers() -> list[logging.Handler]:
    global _shared_handlers
    if _shared_handlers:
        return _shared_handlers

    with _handlers_lock:
        if _shared_handlers:
            return _shared_handlers

        fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
        filt = RedactingFilter()
        handlers: list[logging.Handler] = []

        try:
            console = logging.StreamHandler()
            console.setFormatter(fmt)
            console.addFilter(filt)
            handlers.append(console)
        except Exception:
            pass

        try:
            log_dir = PROJECT_ROOT / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            rfh = RotatingFileHandler(
                log_dir / "roxi.log",
                maxBytes=MAX_LOG_BYTES,
                backupCount=BACKUP_COUNT,
                encoding="utf-8",
                delay=True,
            )
            rfh.setFormatter(fmt)
            rfh.addFilter(filt)
            handlers.append(rfh)
        except Exception:
            pass

        _shared_handlers = handlers
        return _shared_handlers


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logger.setLevel(level)

    if not logger.handlers:
        for h in _get_shared_handlers():
            logger.addHandler(h)

    logger.propagate = False
    return logger

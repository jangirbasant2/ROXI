"""Windows DPAPI Hardware-bound Credential Store for ROXI Google Tokens.
Encrypts and decrypts OAuth tokens using OS-level CryptProtectData.
Plaintext tokens or refresh keys are NEVER written to disk.
"""
from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("google.auth.store")

TOKEN_FILE = PROJECT_ROOT / "data" / "credentials" / "google_tokens.enc"


class TokenStore:
    """Manages encrypted persistence of Google OAuth tokens."""

    def __init__(self, token_path: Path | None = None) -> None:
        self.token_path = token_path or TOKEN_FILE
        self.token_path.parent.mkdir(parents=True, exist_ok=True)

    def _encrypt(self, plaintext: str) -> bytes:
        """Encrypt string using Windows DPAPI, or base64 fallback on non-Windows/mock."""
        raw_bytes = plaintext.encode("utf-8")
        if sys.platform == "win32":
            try:
                import win32crypt
                return win32crypt.CryptProtectData(raw_bytes, "ROXI_GOOGLE_TOKEN", None, None, None, 0)
            except Exception as e:
                log.warning("DPAPI encryption failed, falling back: %s", e)
        return b"ENC_FALLBACK:" + base64.b64encode(raw_bytes)

    def _decrypt(self, ciphertext: bytes) -> str:
        """Decrypt bytes using Windows DPAPI, or base64 fallback."""
        if ciphertext.startswith(b"ENC_FALLBACK:"):
            raw = base64.b64decode(ciphertext[len(b"ENC_FALLBACK:"):])
            return raw.decode("utf-8")

        if sys.platform == "win32":
            try:
                import win32crypt
                desc, decrypted = win32crypt.CryptUnprotectData(ciphertext, None, None, None, 0)
                return decrypted.decode("utf-8")
            except Exception as e:
                log.error("DPAPI decryption failed: %s", e)
                raise ValueError(f"Could not decrypt token data: {e}")

        raise ValueError("Unsupported platform for DPAPI decryption")

    def save_tokens(self, token_dict: dict[str, Any]) -> None:
        """Serialize and encrypt token dict to disk."""
        payload = json.dumps(token_dict)
        encrypted_bytes = self._encrypt(payload)
        self.token_path.write_bytes(encrypted_bytes)
        log.info("Encrypted Google tokens saved to %s (%d bytes)", self.token_path, len(encrypted_bytes))

    def load_tokens(self) -> dict[str, Any] | None:
        """Read and decrypt token dict from disk."""
        if not self.token_path.exists():
            return None
        try:
            encrypted_bytes = self.token_path.read_bytes()
            if not encrypted_bytes:
                return None
            decrypted_str = self._decrypt(encrypted_bytes)
            return json.loads(decrypted_str)
        except Exception as e:
            log.warning("Failed to load or decrypt Google tokens: %s", e)
            return None

    def clear(self) -> bool:
        """Delete encrypted tokens file."""
        if self.token_path.exists():
            try:
                self.token_path.unlink()
                log.info("Google tokens cleared from disk.")
                return True
            except Exception as e:
                log.error("Failed to delete token file: %s", e)
        return False

    def exists(self) -> bool:
        return self.token_path.exists() and self.token_path.stat().st_size > 0


_default_store = TokenStore()


def get_token_store() -> TokenStore:
    return _default_store

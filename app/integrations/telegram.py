"""Telegram integration — official Telegram Bot HTTP API.

Token lives ONLY in `.env` as TELEGRAM_BOT_TOKEN (from @BotFather).
Never logged (redacted), never committed.

Tools (interactive CLI, sends always confirmed):
- telegram_status (L0) — bot identity via getMe
- telegram_read   (L0) — peek at pending incoming messages (getUpdates, no consume)
- telegram_draft  (L1) — format a draft WITHOUT sending
- telegram_send   (L2) — sendMessage (always asks confirmation in the CLI)

Conversation mode runs via telegram_listener.py (long-poll + auto-reply).
"""
from __future__ import annotations

import os
from typing import Any

import requests

from app.core.logger import get_logger
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolDefinition

log = get_logger("integrations.telegram")

API = "https://api.telegram.org"
TIMEOUT = 25
MAX_SEND_CHARS = 4000


class TelegramError(RuntimeError):
    pass


def get_token() -> str:
    return os.getenv("TELEGRAM_BOT_TOKEN", "").strip()


def _url(token: str, method: str) -> str:
    return f"{API}/bot{token}/{method}"


class TelegramClient:
    def __init__(self, token: str | None = None):
        tok = (token if token is not None else get_token()).strip()
        if not tok:
            raise TelegramError(
                "TELEGRAM_BOT_TOKEN is not set. Talk to @BotFather on Telegram "
                "to create a bot, then put the token in .env.")
        self._token = tok

    def _call(self, method: str, params: dict[str, Any] | None = None,
              timeout: int = TIMEOUT) -> Any:
        try:
            r = requests.get(_url(self._token, method), params=params or {}, timeout=timeout)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            log.error("Telegram HTTP error in %s", method)
            raise TelegramError(f"Telegram request '{method}' failed: {e}")
        if not data.get("ok"):
            log.warning("Telegram API error in %s: %s", method, data)
            raise TelegramError(f"Telegram API error in {method}: {data.get('description', data)}")
        log.info("Telegram API ok: %s", method)
        return data.get("result")

    # -- read-only -------------------------------------------------------
    def me(self) -> dict[str, Any]:
        return self._call("getMe") or {}

    def get_updates(self, offset: int | None = None, timeout: int = 0,
                    limit: int = 20) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"timeout": timeout, "limit": max(1, min(limit, 100))}
        if offset is not None:
            params["offset"] = offset
        return self._call("getUpdates", params, timeout=timeout + TIMEOUT) or []

    # -- media -----------------------------------------------------------
    def download_file(self, file_id: str, dest: str | object) -> object:
        """Download any Telegram file (photo/voice) to dest path. Returns dest."""
        from pathlib import Path
        info = self._call("getFile", {"file_id": file_id}) or {}
        fpath = info.get("file_path", "")
        if not fpath:
            raise TelegramError("Telegram returned no file path.")
        url = f"{API}/file/bot{self._token}/{fpath}"
        try:
            r = requests.get(url, timeout=60)
            r.raise_for_status()
        except Exception as e:
            raise TelegramError(f"File download failed: {e}")
        dest = Path(str(dest))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(r.content)
        log.info("Downloaded Telegram file %s (%d bytes)", dest.name, len(r.content))
        return dest

    def send_audio(self, chat_id: str | int, mp3_path: str | object,
                   caption: str = "") -> dict[str, Any]:
        """Send an MP3 voice reply (appears as audio message)."""
        from pathlib import Path
        p = Path(str(mp3_path))
        if not p.is_file():
            raise TelegramError("Audio file not found.")
        try:
            with p.open("rb") as f:
                r = requests.post(
                    _url(self._token, "sendAudio"),
                    data={"chat_id": chat_id, "caption": caption[:200], "title": "ROXI voice reply"},
                    files={"audio": (p.name, f, "audio/mpeg")},
                    timeout=60)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            log.error("Telegram sendAudio failed")
            raise TelegramError(f"Audio send failed: {e}")
        if not data.get("ok"):
            raise TelegramError(f"Telegram audio error: {data.get('description', data)}")
        log.info("Telegram audio sent to chat %s", chat_id)
        return {"chat_id": chat_id, "message_id": (data.get("result") or {}).get("message_id")}

    # -- progress + files --------------------------------------------------
    def edit_message(self, chat_id: str | int, message_id: int, text: str) -> None:
        try:
            requests.get(_url(self._token, "editMessageText"),
                         params={"chat_id": chat_id, "message_id": message_id,
                                 "text": text[:4000]}, timeout=20)
        except Exception as e:
            log.warning("editMessage failed: %s", e)

    def _send_file(self, method: str, chat_id: str | int, path: str | object,
                   caption: str = "", field: str = "document") -> dict[str, Any]:
        from pathlib import Path
        p = Path(str(path))
        if not p.is_file():
            raise TelegramError(f"File not found: {p.name}")
        try:
            with p.open("rb") as f:
                r = requests.post(_url(self._token, method),
                                  data={"chat_id": chat_id, "caption": caption[:900]},
                                  files={field: (p.name, f)}, timeout=120)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            raise TelegramError(f"File send failed: {e}")
        if not data.get("ok"):
            raise TelegramError(f"Telegram file error: {data.get('description', data)}")
        log.info("Telegram %s sent to %s: %s", method, chat_id, p.name)
        return {"message_id": (data.get("result") or {}).get("message_id")}

    def send_document(self, chat_id: str | int, path: str | object, caption: str = "") -> dict[str, Any]:
        return self._send_file("sendDocument", chat_id, path, caption)

    def send_photo(self, chat_id: str | int, path: str | object, caption: str = "") -> dict[str, Any]:
        return self._send_file("sendPhoto", chat_id, path, caption, field="photo")

    def send_album(self, chat_id: str | int, paths: list, caption: str = "") -> bool:
        """Send 2-4 photos as one album (media group). Falls back to singles."""
        from pathlib import Path
        paths = [Path(str(p)) for p in paths if Path(str(p)).is_file()][:4]
        if not paths:
            return False
        if len(paths) == 1:
            self.send_photo(chat_id, paths[0], caption)
            return True
        try:
            import requests as _rq
            files, media, handles = {}, [], []
            for i, p in enumerate(paths):
                h = p.open("rb")
                handles.append(h)
                files[f"photo{i}"] = (p.name, h, "image/jpeg")
                item = {"type": "photo", "media": f"attach://photo{i}"}
                if i == 0 and caption:
                    item["caption"] = caption[:900]
                media.append(item)
            import json as _json
            try:
                r = _rq.post(_url(self._token, "sendMediaGroup"),
                             data={"chat_id": chat_id, "media": _json.dumps(media)},
                             files=files, timeout=120)
                r.raise_for_status()
                if not r.json().get("ok"):
                    raise ValueError(r.json())
                return True
            finally:
                for h in handles:
                    try:
                        h.close()
                    except Exception:
                        pass
        except Exception as e:
            log.warning("Album failed, sending singles: %s", e)
            for p in paths:
                try:
                    self.send_photo(chat_id, p)
                except Exception:
                    pass
            return True

    # -- write -----------------------------------------------------------
    def send(self, chat_id: str | int, text: str) -> dict[str, Any]:
        text = (text or "").strip()
        if not text:
            raise TelegramError("Refusing to send an empty message.")
        if len(text) > MAX_SEND_CHARS:
            text = text[:MAX_SEND_CHARS - 1] + "…"
        res = self._call("sendMessage", {"chat_id": chat_id, "text": text}) or {}
        log.info("Telegram message sent to chat %s", chat_id)
        return {"chat_id": chat_id, "message_id": res.get("message_id")}


def _fmt_update(u: dict[str, Any]) -> str:
    msg = u.get("message") or u.get("edited_message") or {}
    chat = msg.get("chat", {})
    frm = msg.get("from", {})
    return (f"[update {u.get('update_id')}] chat={chat.get('id')} "
            f"({chat.get('type')}:{chat.get('title') or chat.get('username') or ''}) "
            f"from={frm.get('username') or frm.get('first_name')}: "
            f"{(msg.get('text') or '[non-text]')[:300]}")


def _client_or_error() -> TelegramClient | str:
    try:
        return TelegramClient()
    except TelegramError as e:
        return str(e)


def _h_status(args: dict[str, Any]) -> str:
    c = _client_or_error()
    if isinstance(c, str):
        return f"Telegram is not configured: {c}"
    try:
        m = c.me()
        return (f"Telegram connected: @{m.get('username')} ({m.get('first_name')}). "
                "Reads work; sending needs confirmation.")
    except TelegramError as e:
        return f"ERROR: {e}"


def _h_read(args: dict[str, Any]) -> str:
    c = _client_or_error()
    if isinstance(c, str):
        return f"Telegram is not configured: {c}"
    try:
        updates = c.get_updates(limit=int(args.get("limit", 10)))
        if not updates:
            return "No pending Telegram messages. (Note: while the listener runs, it consumes messages.)"
        return f"{len(updates)} pending message(s):\n" + "\n".join(_fmt_update(u) for u in updates)
    except TelegramError as e:
        return f"ERROR: {e}"


def _h_draft(args: dict[str, Any]) -> str:
    text = str(args.get("text", "")).strip()
    chat = str(args.get("chat_id", "")).strip() or "(no chat_id given)"
    if not text:
        return "ERROR: pass draft text, e.g. {\"chat_id\": \"12345\", \"text\": \"...\"}."
    return (f"DRAFT (NOT sent) for chat {chat}:\n---\n{text[:2000]}\n---\n"
            f"({len(text)} chars. Use telegram_send to send — it will ask for confirmation.)")


def _h_send(args: dict[str, Any]) -> str:
    c = _client_or_error()
    if isinstance(c, str):
        return f"Telegram is not configured: {c}"
    chat_id = str(args.get("chat_id", "")).strip()
    if not chat_id or not str(args.get("text", "")).strip():
        return "ERROR: pass both chat_id and text."
    try:
        res = c.send(chat_id, str(args.get("text", "")))
        return f"OK: Telegram message sent (id {res['message_id']})."
    except TelegramError as e:
        return f"ERROR: {e}"


TELEGRAM_TOOLS = [
    ToolDefinition(name="telegram_status", description="Check Telegram bot connection.",
                   level=PermissionLevel.L0_READ, parameters={},
                   handler=_h_status),
    ToolDefinition(name="telegram_read", description="Peek at pending incoming Telegram messages.",
                   level=PermissionLevel.L0_READ, parameters={"limit": "optional, default 10"},
                   handler=_h_read),
    ToolDefinition(name="telegram_draft", description="Format a draft WITHOUT sending.",
                   level=PermissionLevel.L1_LOW_RISK,
                   parameters={"chat_id": "target chat id", "text": "message text"},
                   handler=_h_draft, confirm_message="Draft a Telegram message (no send)"),
    ToolDefinition(name="telegram_send", description="Send a Telegram message. Always confirmed.",
                   level=PermissionLevel.L2_CONSEQUENTIAL,
                   parameters={"chat_id": "target chat id", "text": "message text"},
                   handler=_h_send, confirm_message="Send a Telegram message"),
]


def register_telegram_tools(reg) -> None:
    for t in TELEGRAM_TOOLS:
        reg.register(t)

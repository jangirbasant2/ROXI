"""Telegram client + listener tests — network fully mocked."""
import app.integrations.telegram as T
import app.integrations.telegram_listener as TL
from app.integrations.responder import Responder
from app.models.base import ChatResult
from app.tools.registry import ToolRegistry


class FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def _reg():
    reg = ToolRegistry()
    T.register_telegram_tools(reg)
    return reg


def test_levels():
    reg = _reg()
    assert reg.get("telegram_status").level.value == 0
    assert reg.get("telegram_read").level.value == 0
    assert reg.get("telegram_draft").level.value == 1
    assert reg.get("telegram_send").level.value == 2


def test_missing_token(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
    assert "not configured" in _reg().run("telegram_status", {}, auto_approve=True).lower()


def test_status_and_send(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake")
    calls = []

    def fake_get(url, **k):
        calls.append(url)
        if url.endswith("/getMe"):
            return FakeResp({"ok": True, "result": {"username": "TestBot", "first_name": "T"}})
        if url.endswith("/sendMessage"):
            return FakeResp({"ok": True, "result": {"message_id": 7}})
        return FakeResp({"ok": True, "result": []})

    monkeypatch.setattr(T.requests, "get", fake_get)
    reg = _reg()
    assert "TestBot" in reg.run("telegram_status", {}, auto_approve=True)
    draft = reg.run("telegram_draft", {"chat_id": "1", "text": "hi"}, auto_approve=True)
    assert "NOT sent" in draft
    assert not any(u.endswith("/sendMessage") for u in calls)
    out = reg.run("telegram_send", {"chat_id": "1", "text": "hi"}, auto_approve=True)
    assert "id 7" in out


class StubRouter:
    def __init__(self, text="stub-reply"):
        self.text = text

    def chat(self, messages, user_text="", route=None, **k):
        return ChatResult(text=self.text, model="stub", provider="stub")


def _listener(monkeypatch, **env):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    sent: list[tuple[str, str]] = []

    class FakeClient:
        def send(self, chat_id, text):
            sent.append((str(chat_id), text))
            return {"chat_id": chat_id, "message_id": 1}

    return TL.TelegramListener(client=FakeClient(), responder=Responder(router=StubRouter())), sent


def _upd(uid, chat_id, text, username="human", is_bot=False):
    return {"update_id": uid,
            "message": {"chat": {"id": chat_id, "type": "private"},
                        "from": {"username": username, "is_bot": is_bot},
                        "text": text}}


def test_handle_normal_message(monkeypatch):
    lst, sent = _listener(monkeypatch)
    assert lst.handle_update(_upd(1, 111, "hello")) is True
    assert sent == [("111", "stub-reply")]


def test_start_and_clear(monkeypatch):
    lst, sent = _listener(monkeypatch)
    assert lst.handle_update(_upd(1, 111, "/start")) is True
    assert "ROXI" in sent[0][1]
    assert lst.handle_update(_upd(2, 111, "/clear")) is True


def test_skips_bots_and_nontext(monkeypatch):
    lst, sent = _listener(monkeypatch)
    assert lst.handle_update(_upd(1, 111, "hi", is_bot=True)) is False
    assert lst.handle_update({"update_id": 2, "message": {"chat": {"id": 111}, "from": {}}}) is False
    assert sent == []


def test_allowlist_blocks(monkeypatch):
    lst, sent = _listener(monkeypatch, TELEGRAM_ALLOWED_CHATS="999")
    assert lst.handle_update(_upd(1, 111, "hello")) is False
    assert sent == []

"""Owner profile tests — no secrets, no network."""
import app.integrations.telegram_listener as TL
from app.integrations.responder import Responder
from app.memory import profile as P
from app.models.base import ChatResult


def test_profile_file_exists_locally():
    assert P.profile_exists(), "data/master_context.md must exist"
    assert "Basant" in P.owner_block()
    assert "GATE" in P.owner_block()


def test_owner_recognition(monkeypatch):
    monkeypatch.setenv("TELEGRAM_OWNER_USERNAME", "@BxHojrOaq")
    assert P.is_owner("@BxHojrOaq") is True
    assert P.is_owner("BxHojrOaq") is True
    assert P.is_owner("bxhojroaq") is True
    assert P.is_owner("random_person") is False
    assert P.is_owner("") is False
    assert P.is_owner(None) is False


def test_responder_injects_owner_block():
    seen = []

    class CapRouter:
        def chat(self, messages, user_text="", route=None, **k):
            seen.append(messages[0].content)
            return ChatResult(text="ok", model="s", provider="s")

    Responder(router=CapRouter()).reply("c", "hello", owner=True)
    assert "Basant" in seen[-1]


class CapRouter:
    def __init__(self):
        self.systems = []

    def chat(self, messages, user_text="", route=None, **k):
        self.systems.append(messages[0].content)
        return ChatResult(text="ok", model="s", provider="s")


def test_owner_gets_profile_stranger_gets_policy():
    r = CapRouter()
    resp = Responder(router=r)
    resp.reply("owner-chat", "hi", owner=True)
    assert "Basant" in r.systems[-1]
    assert "GUEST" not in r.systems[-1]
    resp.reply("stranger-chat", "hi", owner=False)
    assert "GUEST" in r.systems[-1]
    assert "Basant Jangir" not in r.systems[-1]  # no PII leaks to strangers


def test_owner_first_ordering(monkeypatch):
    monkeypatch.setenv("TELEGRAM_OWNER_USERNAME", "@BxHojrOaq")

    def _u(uid, username):
        return {"update_id": uid, "message": {"chat": {"id": uid},
                "from": {"username": username}, "text": "hi"}}

    batch = [_u(1, "stranger_a"), _u(2, "BxHojrOaq"), _u(3, "stranger_b")]
    ordered = TL._owner_first(batch)
    assert [u["update_id"] for u in ordered] == [2, 1, 3]


def test_listener_marks_owner_and_stranger(monkeypatch, tmp_path):
    from app.security import roles

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake")
    monkeypatch.setenv("TELEGRAM_OWNER_USERNAME", "@BxHojrOaq")
    monkeypatch.setenv("OWNER_TELEGRAM_ID", "")
    monkeypatch.setenv("AUTHORIZED_USER_IDS", "")
    monkeypatch.setattr(roles, "BINDING", tmp_path / "owner_binding.json")
    monkeypatch.setattr(TL, "STATE_FILE", tmp_path / "s.json")
    monkeypatch.setattr(TL, "PROJECT_ROOT", tmp_path)

    sent = []

    class FakeClient:
        def send(self, chat_id, text):
            sent.append((str(chat_id), text))
            return {"message_id": 1}

    router = CapRouter()
    lst = TL.TelegramListener(client=FakeClient(), responder=Responder(router=router))

    def _msg(uid, chat, username):
        return {"update_id": uid, "message": {"chat": {"id": chat},
                "from": {"id": uid, "username": username}, "text": "hello"}}

    assert lst.handle_update(_msg(1, 111, "BxHojrOaq")) is True
    assert "Basant" in router.systems[-1]  # owner: full profile
    assert lst.handle_update(_msg(2, 222, "someone")) is True
    assert "GUEST" in router.systems[-1]  # stranger: locked-down
    assert "Basant Jangir" not in router.systems[-1]
    assert [c for c, _ in sent] == ["111", "222"]

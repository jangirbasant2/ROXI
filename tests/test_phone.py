"""Phone (Twilio) tests — HTTP fully mocked, no real calls."""
import app.integrations.phone as P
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
    P.register_phone_tools(reg)
    return reg


def _env(monkeypatch, **kw):
    base = {"TWILIO_ACCOUNT_SID": "AC123", "TWILIO_AUTH_TOKEN": "tok",
            "TWILIO_FROM_NUMBER": "+15005550006", "MY_PHONE_NUMBER": "+911234567890",
            "PHONE_AUTO_APPROVE": "false"}
    base.update(kw)
    for k, v in base.items():
        monkeypatch.setenv(k, v)


def test_levels():
    reg = _reg()
    assert reg.get("phone_status").level.value == 0
    assert reg.get("phone_call").level.value == 2


def test_not_configured(monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "")
    assert "not configured" in _reg().run("phone_status", {}, auto_approve=True).lower()


def test_status_ok(monkeypatch):
    _env(monkeypatch)
    monkeypatch.setattr(P.requests, "get", lambda *a, **k: FakeResp(
        {"friendly_name": "Test", "status": "active", "type": "Trial"}))
    out = _reg().run("phone_status", {}, auto_approve=True)
    assert "Test" in out and "No call was placed" in out


def test_call_posts_twiml_and_masks_number(monkeypatch):
    _env(monkeypatch)
    posted = {}

    def fake_post(url, **k):
        posted.update(k.get("data", {}))
        assert url.endswith("/Accounts/AC123/Calls.json")
        assert k.get("auth") == ("AC123", "tok")
        assert "<Say" in posted["Twiml"] and "done" in posted["Twiml"]
        return FakeResp({"sid": "CA123", "status": "queued"})

    monkeypatch.setattr(P.requests, "post", fake_post)
    out = _reg().run("phone_call", {"message": "Task done"}, auto_approve=True)
    assert "OK: calling" in out
    assert "+911234567890" not in out  # number masked in output
    assert posted["To"] == "+911234567890" and posted["From"] == "+15005550006"


def test_call_rejects_bad_number(monkeypatch):
    _env(monkeypatch, MY_PHONE_NUMBER="not-a-number")
    monkeypatch.setattr(P.requests, "post", lambda *a, **k: FakeResp({}))
    out = _reg().run("phone_call", {"message": "hi"}, auto_approve=True)
    assert "valid destination" in out


def test_auto_approve_flag(monkeypatch):
    _env(monkeypatch, PHONE_AUTO_APPROVE="true")
    assert P.auto_approve_enabled() is True
    _env(monkeypatch, PHONE_AUTO_APPROVE="false")
    assert P.auto_approve_enabled() is False

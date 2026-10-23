"""Multimodal tests: links, vision, voice wiring — all external calls mocked."""
import app.integrations.linkfetch as L
import app.integrations.telegram_listener as TL
import app.integrations.vision as V
from app.integrations.responder import Responder, VOICE_STYLE
from app.models.base import ChatResult


class FakeResp:
    def __init__(self, payload=None, html="", ctype="text/html", fail=None):
        self._payload = payload
        self._html = html
        self.headers = {"Content-Type": ctype}
        self.encoding = "utf-8"
        self._fail = fail

    def raise_for_status(self):
        if self._fail:
            raise self._fail

    def json(self):
        return self._payload

    @property
    def text(self):
        return self._html

    @property
    def content(self):
        return self._html.encode()


# -- links ---------------------------------------------------------------

def test_extract_urls():
    assert L.extract_urls("see https://example.com/a and http://x.in/b.") == [
        "https://example.com/a", "http://x.in/b"]
    assert L.extract_urls("no links here") == []
    assert len(L.extract_urls(" ".join(f"https://e.com/{i}" for i in range(9)))) == L.MAX_LINKS


def test_attach_links_reads_page(monkeypatch):
    html = "<html><head><title>MATLAB Guide</title></head><body><p>" + "MATLAB rocks. " * 60 + "</p></body></html>"
    monkeypatch.setattr(L.requests, "get", lambda *a, **k: FakeResp(html=html))
    out = L.attach_links("read this https://example.com/m")
    assert "MATLAB Guide" in out and "MATLAB rocks" in out


def test_attach_links_honest_on_failure(monkeypatch):
    import requests as rq
    monkeypatch.setattr(L.requests, "get", lambda *a, **k: (_ for _ in ()).throw(rq.ConnectionError("down")))
    out = L.attach_links("read this https://example.com/m")
    assert "could not be opened" in out


def test_attach_links_no_urls_unchanged():
    assert L.attach_links("plain hello") == "plain hello"


# -- vision ---------------------------------------------------------------

def test_vision_describes_with_mocked_ollama(monkeypatch, tmp_path):
    img = tmp_path / "t.jpg"
    img.write_bytes(b"\xff\xd8fake")
    monkeypatch.setattr(V, "is_available", lambda: True)
    monkeypatch.setattr(V.requests, "post", lambda *a, **k: FakeResp(
        {"response": "A red bicycle near a wall."}))
    assert "bicycle" in V.describe_image(img)


def test_vision_honest_without_model(monkeypatch, tmp_path):
    img = tmp_path / "t.jpg"
    img.write_bytes(b"\xff\xd8fake")
    monkeypatch.setattr(V, "is_available", lambda: False)
    assert "ollama pull" in V.describe_image(img)


# -- responder voice + depth ----------------------------------------------

class CapRouter:
    def __init__(self):
        self.systems = []

    def chat(self, messages, user_text="", route=None, **k):
        self.systems.append(messages[0].content)
        return ChatResult(text="ok", model="s", provider="s")


def test_voice_style_appended_only_for_voice():
    r = CapRouter()
    resp = Responder(router=r)
    resp.reply("c", "hello")
    assert VOICE_STYLE not in r.systems[-1]
    resp.reply("c", "hello", voice=True)
    assert VOICE_STYLE in r.systems[-1]


def test_system_promises_emoji_and_depth():
    from app.integrations.responder import SYSTEM
    assert "emoji" in SYSTEM.lower()
    assert "brief" in SYSTEM.lower() and "research" in SYSTEM.lower()


# -- listener photo/voice paths --------------------------------------------

class FakeMediaClient:
    def __init__(self):
        self.sent: list = []
        self.audios: list = []

    def send(self, chat_id, text):
        self.sent.append((str(chat_id), text))
        return {"message_id": 1}

    def send_audio(self, chat_id, path, caption=""):
        self.audios.append((str(chat_id), str(path)))
        return {"message_id": 2}

    def download_file(self, file_id, dest):
        from pathlib import Path
        p = Path(str(dest))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"fake-bytes")
        return p


def _tlistener(monkeypatch, **env):
    import os
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import tempfile
    tmp = tempfile.mkdtemp()
    monkeypatch.setattr(TL, "STATE_FILE", __import__("pathlib").Path(tmp) / "s.json")
    monkeypatch.setattr(TL, "PROJECT_ROOT", __import__("pathlib").Path(tmp))

    class StubRouter:
        def chat(self, messages, user_text="", route=None, **k):
            return ChatResult(text="deep answer with details", model="s", provider="s")

    return TL.TelegramListener(client=FakeMediaClient(), responder=Responder(router=StubRouter()))


def test_photo_path(monkeypatch):
    import app.integrations.vision as vision_mod
    monkeypatch.setattr(vision_mod, "describe_image", lambda p, q="": "A cat on a sofa.")
    lst = _tlistener(monkeypatch)
    upd = {"update_id": 1, "message": {"chat": {"id": 5}, "from": {"username": "u"},
                                       "photo": [{"file_id": "ph1", "file_size": 99}],
                                       "caption": "ye kya hai?"}}
    assert lst.handle_update(upd) is True
    assert lst.client.sent  # text reply sent


def test_voice_path(monkeypatch):
    import app.integrations.voice as voice_mod
    monkeypatch.setattr(voice_mod, "transcribe_file", lambda p, language="hi": "MATLAB kya hai")
    monkeypatch.setattr(voice_mod, "speak_to_mp3", lambda t, p, voice=None: p)
    lst = _tlistener(monkeypatch)
    upd = {"update_id": 2, "message": {"chat": {"id": 5}, "from": {"username": "u"},
                                       "voice": {"file_id": "v1"}}}
    assert lst.handle_update(upd) is True
    assert lst.client.sent and lst.client.audios  # text + MP3 voice reply

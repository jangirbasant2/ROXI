"""Responder tests — LLM mocked, no network."""
from app.integrations.responder import Responder
from app.models.base import ChatResult


class StubRouter:
    def __init__(self):
        self.calls = 0

    def chat(self, messages, user_text="", route=None, **k):
        self.calls += 1
        assert route == "local"  # serve mode never uses cloud
        return ChatResult(text=f"echo:{user_text}", model="stub", provider="stub")


def test_responder_replies_and_remembers():
    router = StubRouter()
    r = Responder(router=router)
    out = r.reply("c1", "hello")
    assert "hello" in out
    r.reply("c1", "second")
    assert len(r._history("c1")) == 4  # user+assistant x2
    assert router.calls == 2


def test_responder_empty_and_model_failure():
    r = Responder(router=StubRouter())
    assert r.reply("c1", "") != ""

    class Dead:
        def chat(self, *a, **k):
            raise RuntimeError("ollama down")

    assert "unreachable" in Responder(router=Dead()).reply("c", "hi").lower()


def test_responder_clear():
    r = Responder(router=StubRouter())
    r.reply("c1", "hello")
    r.clear("c1")
    assert len(r._history("c1")) == 0

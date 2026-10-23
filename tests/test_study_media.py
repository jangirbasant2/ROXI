"""Study pipeline + web typing + tasks + commands — networks mocked."""
import app.integrations.telegram_listener as TL
import app.web as W
from app.models.base import ChatResult
from app.study import build_notes, detect_time_mode
from app.study.pdfgen import generate_pdf, validate_pdf
from app.study.pyq import analyze_pyqs, extract_questions
from app.tasks import TaskState, manager


class StubRouter:
    def chat(self, messages, user_text="", route=None, **k):
        return ChatResult(text=f"NOTES for: {user_text[:80]}", model="s", provider="s")


def test_time_modes():
    assert detect_time_mode("exam tomorrow, make notes") == "crash"
    assert detect_time_mode("I have one day") == "crash"
    assert detect_time_mode("prepare in a week") == "week"
    assert detect_time_mode("explain deeply") == "deep"


def test_build_notes_crash_and_brief():
    n = build_notes(StubRouter(), "[s.pdf — page 1]\nCarnot cycle", "Exam tomorrow! Unit 1 notes")
    assert "NOTES" in n
    b = build_notes(StubRouter(), "text", "What is in this PDF? short overview")
    assert "NOTES" in b


def test_pyq_priority():
    txt = ("Q1. State Zeroth law of thermodynamics. [5]\n"
           "Q2. Explain Carnot cycle with diagram. [5]\n"
           "Q3. Zeroth law applications in thermometry. [5]\n"
           "OR\nQ4. Derive efficiency of Carnot engine. [5]\n")
    assert len(extract_questions(txt)) >= 3
    out = analyze_pyqs(txt)
    assert "Priority A" in out and "historical repetition" in out
    assert "will appear" not in out.lower()


def test_pdf_generate_and_validate(tmp_path):
    out = tmp_path / "n.pdf"
    generate_pdf("Thermo Unit 1", "## Zeroth Law\n- Systems in equilibrium\n\n| A | B |\n| 1 | 2 |", out)
    ok, report = validate_pdf(out, "Zeroth Law")
    assert ok, report
    ok2, _ = validate_pdf(out, "zz-no-such-topic-zz")
    assert not ok2


def test_classify_and_search_mocked(monkeypatch):
    assert W.classify_url("https://x.pdf") == "pdf"
    assert W.classify_url("https://youtu.be/abc") == "youtube"
    assert W.classify_url("https://chatgpt.com/share/abc") == "chatgpt"
    assert W.classify_url("https://open.spotify.com/track/x") == "spotify"
    assert W.classify_url("https://example.com/a") == "web"

    class FakeResp:
        text = ('<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa">T</a>')
        def raise_for_status(self): pass

    import app.web as Wmod
    monkeypatch.setattr(Wmod.requests, "post", lambda *a, **k: FakeResp())
    assert W.web_search("thermo")[0]["url"] == "https://example.com/a"


def test_task_states_and_cancel():
    t = manager.create("c9", "demo task")
    assert t.state == TaskState.QUEUED and not t.done
    manager.update(t.id, TaskState.PROCESSING, 50, "half")
    assert manager.get(t.id).progress == 50
    assert manager.cancel(t.id) is True
    assert manager.get(t.id).state == TaskState.CANCELLED
    assert manager.cancel(t.id) is False  # already done


class FakeClient:
    def __init__(self):
        self.sent = []

    def send(self, chat_id, text):
        self.sent.append(text)
        return {"message_id": len(self.sent)}

    def edit_message(self, *a, **k): pass


def _cmd_listener(monkeypatch, tmp_path):
    import pathlib
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake")
    monkeypatch.setenv("TELEGRAM_OWNER_USERNAME", "@BxHojrOaq")
    monkeypatch.setenv("OWNER_TELEGRAM_ID", "")
    monkeypatch.setenv("AUTHORIZED_USER_IDS", "")
    monkeypatch.setattr(TL, "STATE_FILE", tmp_path / "s.json")
    monkeypatch.setattr(TL, "PROJECT_ROOT", tmp_path)
    return TL.TelegramListener(client=FakeClient())


def _upd(uid, chat, user, uname, text):
    return {"update_id": uid, "message": {"chat": {"id": chat}, "from": {"id": user, "username": uname}, "text": text}}


def test_owner_commands_and_normal_locks(monkeypatch, tmp_path):
    lst = _cmd_listener(monkeypatch, tmp_path)
    assert lst.handle_update(_upd(1, 1, 100, "BxHojrOaq", "/id")) is True
    assert "100" in lst.client.sent[-1]  # owner sees own numeric ID
    assert lst.handle_update(_upd(2, 2, 200, "stranger", "/users")) is True
    assert "Owner-only" in lst.client.sent[-1]
    assert lst.handle_update(_upd(3, 1, 100, "BxHojrOaq", "/reminders")) is True
    assert lst.handle_update(_upd(4, 1, 100, "BxHojrOaq", "/cancel")) is True


def test_document_refused_for_normal(monkeypatch, tmp_path):
    lst = _cmd_listener(monkeypatch, tmp_path)
    upd = {"update_id": 5, "message": {"chat": {"id": 2}, "from": {"id": 200, "username": "stranger"},
                                       "document": {"file_id": "d1", "file_name": "n.pdf", "file_size": 100}}}
    assert lst.handle_update(upd) is True
    assert "owner/authorized" in lst.client.sent[-1].lower()

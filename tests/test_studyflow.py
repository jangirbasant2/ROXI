"""Study-flow regression tests: the exact reported failures.

1. "Make PDF notes" must DELIVER a PDF (validation needle comes from content).
2. Notes with ZERO files must still work (web research + model).
"""
import app.integrations.telegram_listener as TL
from app.models.base import ChatResult
from app.tasks import manager


class StubRouter:
    def chat(self, messages, user_text="", route=None, **k):
        return ChatResult(
            text="## Zeroth Law\n- Equilibrium concept\n## First Law\n- dU = Q - W",
            model="s", provider="s")


class FakeClient:
    def __init__(self):
        self.sent = []
        self.docs = []
        self._mid = 0

    def send(self, chat_id, text):
        self.sent.append(text)
        self._mid += 1
        return {"message_id": self._mid}

    def edit_message(self, *a, **k):
        pass

    def send_document(self, chat_id, path, caption=""):
        self.docs.append(str(path))
        return {"message_id": 99}


def _listener(monkeypatch, tmp_path):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake")
    monkeypatch.setattr(TL, "STATE_FILE", tmp_path / "s.json")
    monkeypatch.setattr(TL, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr("app.models.router.ModelRouter", StubRouter)
    monkeypatch.setattr("app.web.research", lambda q, max_pages=3: ("WEB: Carnot info", ["src1"]))
    lst = TL.TelegramListener(client=FakeClient())
    return lst


def test_title_hint_from_content():
    assert TL.title_hint("## Zeroth Law of Thermo\n- x") == "Zeroth Law of Thermo"
    assert TL.title_hint("") == ""


def test_nofile_notes_pdf_delivers_pdf(monkeypatch, tmp_path):
    """Reported bug: asked PDF, got only text (validation compared instruction)."""
    import app.documents.session as S
    monkeypatch.setattr(S, "SESSIONS", tmp_path / "sess")
    lst = _listener(monkeypatch, tmp_path)
    task = manager.create("chatX", "Make PDF notes of Thermo Unit 1")
    lst._run_study_task(task.id, "chatX", "tester", "Make PDF notes of Thermo Unit 1", mid=1)
    assert manager.get(task.id).state.value == "COMPLETED"
    assert len(lst.client.docs) == 1, "PDF must be sent as document"
    assert any("Zeroth" in s for s in lst.client.sent), "text notes must also arrive"


def test_nofile_notes_without_pdf(monkeypatch, tmp_path):
    import app.documents.session as S
    monkeypatch.setattr(S, "SESSIONS", tmp_path / "sess")
    lst = _listener(monkeypatch, tmp_path)
    task = manager.create("chatY", "Explain Carnot cycle deeply")
    lst._run_study_task(task.id, "chatY", "tester", "Explain Carnot cycle deeply", mid=1)
    assert manager.get(task.id).state.value == "COMPLETED"
    assert lst.client.docs == []
    assert any("Zeroth" in s for s in lst.client.sent)


def test_trigger_without_files_starts_task(monkeypatch, tmp_path):
    import app.documents.session as S
    monkeypatch.setattr(S, "SESSIONS", tmp_path / "sess")
    lst = _listener(monkeypatch, tmp_path)
    started = []
    monkeypatch.setattr(lst, "_start_study_task",
                        lambda *a, **k: started.append(a) or lst.client.send("c", "started"))
    msg = {"chat": {"id": "c"}, "from": {"id": 1, "username": "u"},
           "text": "Make Unit 1 notes, exam tomorrow"}
    assert lst.handle_update({"update_id": 1, "message": msg}) is True
    assert started, "study intent without files must start a task, not plain chat"

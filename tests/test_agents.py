"""Router + supervisor planning work without a live LLM."""
from app.models.router import ModelRouter
from app.agents.supervisor import Supervisor


def test_router_defaults_local_without_key():
    r = ModelRouter()
    assert r.pick("hello, what files are here?") == "ollama"


def test_router_respects_override():
    r = ModelRouter()
    assert r.pick("anything", override="local") == "ollama"


def test_supervisor_plans_and_tracks():
    s = Supervisor()
    tasks = s.plan("fix the backend API bug")
    assert len(tasks) >= 1
    assert all(t.agent in ("frontend", "backend", "qa", "reviewer") for t in tasks)

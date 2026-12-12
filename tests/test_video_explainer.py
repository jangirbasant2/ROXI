"""Tests for Local Programmatic .mp4 Explainer Video Pipeline (NOVA)."""
from __future__ import annotations

from pathlib import Path

from app.agents.jarvis import JarvisOrchestrator
from app.media.videogen import ExplainerSlide, LocalVideoExplainer
from app.memory.vector_store import JarvisMemoryStore
from app.models.router import ModelRouter


def test_local_explainer_video_creates_valid_mp4(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ROXI_OFFLINE_VIDEO", "1")
    explainer = LocalVideoExplainer(output_dir=tmp_path)

    slides = [
        ExplainerSlide(
            title="Carnot Reversible Cycle",
            bullets=["Two isothermal + two adiabatic processes", "Maximum theoretical efficiency"],
            equation="eta = 1 - T_low / T_high",
            narration="The Carnot cycle sets the theoretical upper bound on heat engine efficiency.",
            chart_points=[0.2, 0.45, 0.65, 0.8],
        ),
        ExplainerSlide(
            title="Entropy & Irreversibility",
            bullets=["Real cycles always generate positive entropy", "Friction & finite delta-T lower eta"],
            narration="Real engines experience heat loss and friction, keeping real efficiency below Carnot.",
        ),
    ]

    result = explainer.create_video(topic="Carnot Cycle", slides=slides, fps=8)
    assert result["status"] == "SUCCESS"
    mp4 = Path(result["path"])
    assert mp4.is_file()
    assert mp4.suffix == ".mp4"
    assert mp4.stat().st_size > 15_000

    # Verify valid MP4 container box header ('ftyp')
    header = mp4.read_bytes()[:16]
    assert b"ftyp" in header


def test_nova_agent_executes_video_explainer(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ROXI_OFFLINE_VIDEO", "1")
    import app.media.videogen as vg
    monkeypatch.setattr(vg, "VIDEOS_DIR", tmp_path)

    class _StubRouter(ModelRouter):
        pass

    mem = JarvisMemoryStore(db_path=tmp_path / "m.db", enable_ollama_embed=False)
    orch = JarvisOrchestrator(router=_StubRouter(), memory_store=mem, sessions_dir=tmp_path / "sess")
    res = orch.run_agent_step("nova", "create a short explainer video on Heat Transfer")
    assert res["agent_id"] == "nova"
    assert res["video"] is not None
    assert res["video"]["status"] == "SUCCESS"
    assert Path(res["video"]["path"]).is_file()

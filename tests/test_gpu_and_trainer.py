"""Unit tests for GPU Resource Manager, VRAM Safety Protection, and Local Model Training Studio."""
import pytest
from pathlib import Path

from app.models.gpu_manager import GPUResourceManager, VRAMAllocationError, VRAMTelemetry
from app.coding.trainer import LocalModelTrainer, PreFlightCheckResult


def test_gpu_manager_telemetry():
    mgr = GPUResourceManager()
    telem = mgr.get_vram_telemetry()
    assert isinstance(telem, VRAMTelemetry)
    assert telem.timestamp > 0
    # On this machine, RTX 3050 is detected
    if telem.total_mb > 0:
        assert "RTX" in telem.gpu_name or "NVIDIA" in telem.gpu_name
        assert telem.total_mb >= 4000.0


def test_gpu_manager_allocation_cpu_fallback():
    mgr = GPUResourceManager()
    # Request huge VRAM (50,000 MB) with CPU fallback allowed
    lease = mgr.request_gpu_allocation(
        workload_id="test_large_job",
        name="Large Experiment",
        required_mb=50000.0,
        fallback_to_cpu=True
    )
    assert lease.target_device == "cpu"
    assert lease.is_fallback is True
    mgr.release_gpu_allocation("test_large_job")


def test_gpu_manager_allocation_hard_error():
    mgr = GPUResourceManager()
    # Request huge VRAM with CPU fallback disabled
    with pytest.raises(VRAMAllocationError):
        mgr.request_gpu_allocation(
            workload_id="test_oom_job",
            name="Impossible Workload",
            required_mb=100000.0,
            fallback_to_cpu=False
        )


def test_local_model_trainer_preflight(tmp_path: Path):
    trainer = LocalModelTrainer(export_dir=tmp_path)
    res = trainer.pre_flight_safety_check(required_vram_mb=0.0)
    assert isinstance(res, PreFlightCheckResult)
    assert res.can_proceed is True
    assert res.device == "cpu"


def test_local_model_trainer_execution_and_predict(tmp_path: Path):
    trainer = LocalModelTrainer(export_dir=tmp_path)
    training_data = [
        {"text": "launch google chrome", "label": "desktop_action"},
        {"text": "open edge browser", "label": "desktop_action"},
        {"text": "close current window", "label": "desktop_action"},
        {"text": "switch personality to rex", "label": "companion_personality"},
        {"text": "set companion to aria", "label": "companion_personality"},
        {"text": "change persona to eva", "label": "companion_personality"},
        {"text": "start voice session", "label": "live_voice"},
        {"text": "activate continuous mic", "label": "live_voice"},
        {"text": "turn on voice conversation", "label": "live_voice"},
    ]

    res = trainer.train_custom_classifier(training_samples=training_data, test_size=0.33, random_state=42)
    assert res.samples_count == 9
    assert res.training_time_sec < 5.0
    assert (tmp_path / "classifier.pkl").exists()
    assert (tmp_path / "model_metadata.json").exists()

    # Predict intent
    pred = trainer.predict_intent("open chrome browser")
    assert pred["status"] == "PREDICTED"
    assert pred["intent"] == "desktop_action"
    assert pred["confidence"] > 0.3

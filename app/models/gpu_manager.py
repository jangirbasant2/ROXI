"""ROXI Central GPU Resource Manager & VRAM Watchdog.

Enforces strict VRAM budget protection for NVIDIA GeForce RTX 3050 (4 GB VRAM).
Monitors live VRAM, tracks active models/workloads, automatically unloads idle models
to free VRAM, safely gates training/inference, and provides seamless CPU fallback.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from dataclasses import asdict, dataclass
from typing import Any

import requests

from app.core.logger import get_logger

log = get_logger("models.gpu_manager")


class VRAMAllocationError(RuntimeError):
    """Raised when a GPU workload exceeds available VRAM and CPU fallback is disabled."""
    pass


@dataclass
class VRAMTelemetry:
    gpu_name: str
    total_mb: float
    used_mb: float
    free_mb: float
    utilization_pct: float
    temperature_c: float
    timestamp: float


@dataclass
class GPUWorkloadLease:
    workload_id: str
    name: str
    allocated_mb: float
    target_device: str  # "cuda:0" or "cpu"
    started_at: float
    is_fallback: bool


class GPUResourceManager:
    """Central supervisor for GPU memory, workload arbitration, and model lifecycle."""

    def __init__(self, min_headroom_mb: float = 350.0, ollama_host: str | None = None) -> None:
        self.min_headroom_mb = min_headroom_mb
        self.ollama_host = ollama_host or os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
        self._active_leases: dict[str, GPUWorkloadLease] = {}

    def get_vram_telemetry(self) -> VRAMTelemetry:
        """Query real-time GPU VRAM telemetry from nvidia-smi."""
        try:
            res = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total,memory.free",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=2.0,
                creationflags=0x08000000 if os.name == "nt" else 0,
            )
            if res.returncode == 0 and res.stdout.strip():
                parts = [p.strip() for p in res.stdout.strip().split(",")]
                if len(parts) >= 6:
                    name = parts[0]
                    util = float(parts[1])
                    temp = float(parts[2])
                    used = float(parts[3])
                    total = float(parts[4])
                    free = float(parts[5])
                    return VRAMTelemetry(
                        gpu_name=name,
                        total_mb=total,
                        used_mb=used,
                        free_mb=free,
                        utilization_pct=util,
                        temperature_c=temp,
                        timestamp=time.time(),
                    )
        except Exception as e:
            log.debug("nvidia-smi query failed: %s", e)

        # Fallback if no NVIDIA GPU or command failed
        return VRAMTelemetry(
            gpu_name="Generic Host Device / CPU",
            total_mb=0.0,
            used_mb=0.0,
            free_mb=0.0,
            utilization_pct=0.0,
            temperature_c=0.0,
            timestamp=time.time(),
        )

    def can_allocate_vram(self, required_mb: float) -> bool:
        """Check if sufficient unallocated VRAM exists including safety headroom."""
        telem = self.get_vram_telemetry()
        if telem.total_mb == 0.0:
            return False  # No GPU available
        return telem.free_mb >= (required_mb + self.min_headroom_mb)

    def list_active_ollama_models(self) -> list[str]:
        """List models currently loaded in Ollama VRAM."""
        try:
            r = requests.get(f"{self.ollama_host}/api/ps", timeout=0.6)
            if r.status_code == 200:
                data = r.json()
                return [m.get("name", "") for m in data.get("models", []) if m.get("name")]
        except Exception:
            pass
        return []

    def unload_idle_models(self, keep_models: list[str] | None = None) -> int:
        """Unload inactive Ollama models to release GPU VRAM immediately."""
        active = self.list_active_ollama_models()
        unloaded = 0
        keep = set(keep_models or [])

        for model in active:
            if model not in keep:
                try:
                    subprocess.run(
                        ["ollama", "stop", model],
                        capture_output=True,
                        timeout=5.0,
                        creationflags=0x08000000 if os.name == "nt" else 0,
                    )
                    log.info("Unloaded idle model from VRAM: %s", model)
                    unloaded += 1
                except Exception as err:
                    log.warning("Failed to stop model %s: %s", model, err)

        # Call torch empty cache if torch is available
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass

        return unloaded

    def request_gpu_allocation(
        self,
        workload_id: str,
        name: str,
        required_mb: float,
        fallback_to_cpu: bool = True,
        priority_models: list[str] | None = None,
    ) -> GPUWorkloadLease:
        """Allocate a GPU memory lease for a model or training task.

        If VRAM is insufficient, automatically unloads idle models.
        If still insufficient, falls back safely to CPU without crashing.
        """
        initial_telem = self.get_vram_telemetry()
        log.info(
            "GPU allocation request '%s' (%s): %.0f MB requested (Free: %.0f MB)",
            workload_id, name, required_mb, initial_telem.free_mb,
        )

        # 1. Direct check
        if self.can_allocate_vram(required_mb):
            lease = GPUWorkloadLease(
                workload_id=workload_id,
                name=name,
                allocated_mb=required_mb,
                target_device="cuda:0",
                started_at=time.time(),
                is_fallback=False,
            )
            self._active_leases[workload_id] = lease
            log.info("Direct GPU lease granted on cuda:0 for %s", workload_id)
            return lease

        # 2. Attempt VRAM recovery by unloading idle models
        log.info("VRAM constrained (%.0f MB free). Evicting idle models...", initial_telem.free_mb)
        self.unload_idle_models(keep_models=priority_models)
        time.sleep(0.5)

        # 3. Re-evaluate post-eviction
        post_telem = self.get_vram_telemetry()
        log.info("Post-eviction VRAM: %.0f MB free", post_telem.free_mb)

        if self.can_allocate_vram(required_mb):
            lease = GPUWorkloadLease(
                workload_id=workload_id,
                name=name,
                allocated_mb=required_mb,
                target_device="cuda:0",
                started_at=time.time(),
                is_fallback=False,
            )
            self._active_leases[workload_id] = lease
            log.info("GPU lease granted on cuda:0 after eviction for %s", workload_id)
            return lease

        # 4. CPU Fallback or Hard Error
        if fallback_to_cpu:
            log.warning(
                "Insufficient VRAM for %s (%.0f MB needed, %.0f MB free). Falling back to CPU.",
                workload_id, required_mb, post_telem.free_mb,
            )
            lease = GPUWorkloadLease(
                workload_id=workload_id,
                name=name,
                allocated_mb=0.0,
                target_device="cpu",
                started_at=time.time(),
                is_fallback=True,
            )
            self._active_leases[workload_id] = lease
            return lease

        raise VRAMAllocationError(
            f"VRAM allocation failed for '{name}': Required {required_mb:.0f} MB, "
            f"available {post_telem.free_mb:.0f} MB (Headroom buffer: {self.min_headroom_mb:.0f} MB)."
        )

    def release_gpu_allocation(self, workload_id: str) -> None:
        """Release a previously granted GPU lease."""
        lease = self._active_leases.pop(workload_id, None)
        if lease:
            log.info("Released GPU workload lease: %s (%s)", workload_id, lease.name)
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except ImportError:
                pass

    def get_manager_status(self) -> dict[str, Any]:
        """Summary of GPU status and active leases for UI telemetry."""
        telem = self.get_vram_telemetry()
        return {
            "telemetry": asdict(telem),
            "active_leases": [asdict(lease) for lease in self._active_leases.values()],
            "active_ollama_models": self.list_active_ollama_models(),
            "safety_headroom_mb": self.min_headroom_mb,
        }


_global_gpu_manager: GPUResourceManager | None = None


def get_gpu_manager() -> GPUResourceManager:
    global _global_gpu_manager
    if _global_gpu_manager is None:
        _global_gpu_manager = GPUResourceManager()
    return _global_gpu_manager

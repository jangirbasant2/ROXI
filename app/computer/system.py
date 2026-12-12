"""System telemetry, process management, and installed applications for ROXI Computer Control.
Queries hardware state, active processes, and Windows registered software.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import winreg
from typing import Any

from app.core.logger import get_logger

log = get_logger("computer.system")


def get_hardware_telemetry() -> dict[str, Any]:
    """Collect real-time CPU, RAM, Disk, and GPU metrics."""
    import psutil

    # 1. CPU & RAM
    cpu_percent = psutil.cpu_percent(interval=None)
    cpu_count = psutil.cpu_count(logical=True)
    ram = psutil.virtual_memory()

    # 2. Disk
    disk = psutil.disk_usage("C:\\" if os.name == "nt" else "/")

    # 3. GPU via nvidia-smi
    gpu_data = {"available": False, "gpu_util": 0, "gpu_temp": 0, "vram_used_mb": 0, "vram_total_mb": 0}
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
            text=True,
            timeout=1.5,
            stderr=subprocess.DEVNULL,
        ).strip()
        parts = [p.strip() for p in out.split(",")]
        if len(parts) >= 4:
            gpu_data = {
                "available": True,
                "gpu_util": int(parts[0]),
                "gpu_temp": int(parts[1]),
                "vram_used_mb": int(parts[2]),
                "vram_total_mb": int(parts[3]),
            }
    except Exception:
        pass

    return {
        "cpu_percent": cpu_percent,
        "cpu_cores": cpu_count,
        "ram_used_gb": round(ram.used / (1024**3), 2),
        "ram_total_gb": round(ram.total / (1024**3), 2),
        "ram_percent": ram.percent,
        "disk_used_gb": round(disk.used / (1024**3), 2),
        "disk_total_gb": round(disk.total / (1024**3), 2),
        "disk_percent": disk.percent,
        "gpu": gpu_data,
    }


def list_running_processes(limit: int = 25, sort_by: str = "cpu") -> list[dict[str, Any]]:
    """List running processes sorted by 'cpu' or 'memory'."""
    import psutil

    procs = []
    for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent", "status"]):
        try:
            info = p.info
            procs.append({
                "pid": info["pid"],
                "name": info["name"] or "unknown",
                "cpu_percent": info["cpu_percent"] or 0.0,
                "memory_percent": round(info["memory_percent"] or 0.0, 1),
                "status": info["status"],
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    if sort_by == "memory":
        procs.sort(key=lambda x: x["memory_percent"], reverse=True)
    else:
        procs.sort(key=lambda x: x["cpu_percent"], reverse=True)

    return procs[:limit]


def find_processes_by_name(name_query: str) -> list[dict[str, Any]]:
    """Find running processes matching a name substring."""
    import psutil

    query = name_query.lower().strip()
    matches = []
    for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
        try:
            p_name = (p.info["name"] or "").lower()
            if query in p_name:
                matches.append(p.info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return matches


def is_protected_roxi_pid(pid: int) -> bool:
    """Return True if PID belongs to ROXI's own backend, parent, or Tauri shell."""
    import os
    import psutil

    if pid in (os.getpid(), os.getppid()):
        return True
    try:
        proc = psutil.Process(pid)
        name = (proc.name() or "").lower()
        if "roxi" in name:
            return True
        if "python" in name:
            cmd = " ".join(proc.cmdline() or []).lower()
            if "main.py" in cmd and "--serve" in cmd:
                return True
    except Exception:
        pass
    return False


def terminate_process(pid: int, force: bool = False) -> dict[str, Any]:
    """Terminate a running process by PID (strictly refuses ROXI own PIDs)."""
    import psutil

    if pid <= 4 or is_protected_roxi_pid(pid):
        return {"status": "REFUSED", "message": f"Refused terminating protected ROXI or system process PID {pid}"}

    try:
        proc = psutil.Process(pid)
        p_name = proc.name()
        if force:
            proc.kill()
        else:
            proc.terminate()
        log.info("Terminated process %s (PID: %d, force: %s)", p_name, pid, force)
        return {"status": "SUCCESS", "message": f"Terminated {p_name} (PID: {pid})"}
    except psutil.NoSuchProcess:
        return {"status": "ERROR", "message": f"Process PID {pid} does not exist"}
    except psutil.AccessDenied:
        return {"status": "ERROR", "message": f"Access denied terminating PID {pid}"}
    except Exception as e:
        return {"status": "ERROR", "message": str(e)}


def list_installed_applications() -> list[dict[str, str]]:
    """Discover registered desktop applications from Windows Registry."""
    apps: dict[str, dict[str, str]] = {}

    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for path in (
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        ):
            try:
                with winreg.OpenKey(root, path) as key:
                    num_subkeys = winreg.QueryInfoKey(key)[0]
                    for i in range(num_subkeys):
                        try:
                            subkey_name = winreg.EnumKey(key, i)
                            with winreg.OpenKey(key, subkey_name) as skey:
                                try:
                                    name, _ = winreg.QueryValueEx(skey, "DisplayName")
                                    if not name or not str(name).strip():
                                        continue
                                    name_str = str(name).strip()
                                    if name_str in apps:
                                        continue

                                    version = ""
                                    try:
                                        version = str(winreg.QueryValueEx(skey, "DisplayVersion")[0])
                                    except Exception:
                                        pass

                                    install_loc = ""
                                    try:
                                        install_loc = str(winreg.QueryValueEx(skey, "InstallLocation")[0])
                                    except Exception:
                                        pass

                                    apps[name_str] = {
                                        "name": name_str,
                                        "version": version,
                                        "install_location": install_loc,
                                    }
                                except Exception:
                                    pass
                        except Exception:
                            continue
            except Exception:
                continue

    sorted_apps = sorted(apps.values(), key=lambda x: x["name"].lower())
    return sorted_apps

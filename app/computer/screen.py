"""Screen perception engine for ROXI Computer Control.
Provides high-speed screen capture via mss, Per-Monitor DPI scaling,
multi-monitor geometry discovery, and visual coordinate transformation.
"""
from __future__ import annotations

import ctypes
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Tuple

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("computer.screen")

# Enforce Per-Monitor DPI awareness on Windows
try:
    shcore = ctypes.windll.shcore
    shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    log.debug("Enforced Per-Monitor V2 DPI awareness")
except Exception:
    try:
        user32 = ctypes.windll.user32
        user32.SetProcessDPIAware()
        log.debug("Enforced System DPI awareness")
    except Exception as e:
        log.warning("Could not set DPI awareness: %s", e)


def get_screenshots_dir() -> Path:
    d = PROJECT_ROOT / "logs" / "screenshots"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_monitors_info() -> list[dict[str, Any]]:
    """Return list of available monitors and their pixel geometries."""
    try:
        import mss
        mss_cls = getattr(mss, "MSS", mss.mss)
        with mss_cls() as sct:
            monitors = []
            for idx, m in enumerate(sct.monitors):
                monitors.append({
                    "index": idx,
                    "is_all": idx == 0,
                    "left": m["left"],
                    "top": m["top"],
                    "width": m["width"],
                    "height": m["height"],
                })
            return monitors
    except Exception as e:
        log.error("Failed to query monitor info: %s", e)
        return [{"index": 0, "is_all": True, "left": 0, "top": 0, "width": 1920, "height": 1080}]


def capture_screen(
    output_path: str | Path | None = None,
    monitor_index: int = 1,
    region: Tuple[int, int, int, int] | None = None,
) -> Path:
    """Capture a screenshot of a specific monitor or region.
    
    Args:
        output_path: Destination path. Defaults to logs/screenshots/screen_YYYYMMDD_HHMMSS.png
        monitor_index: Monitor index (1 = primary display, 0 = all combined)
        region: Optional (left, top, width, height) bounding box
    
    Returns:
        Path of the saved screenshot image
    """
    import mss
    import mss.tools

    if output_path is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        target_path = get_screenshots_dir() / f"screen_{ts}.png"
    else:
        target_path = Path(output_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)

    mss_cls = getattr(mss, "MSS", mss.mss)
    try:
        with mss_cls() as sct:
            if region:
                left, top, width, height = region
                box = {"left": left, "top": top, "width": width, "height": height}
                shot = sct.grab(box)
            else:
                monitors = sct.monitors
                selected_monitor = monitors[monitor_index] if len(monitors) > monitor_index else monitors[0]
                shot = sct.grab(selected_monitor)

            mss.tools.to_png(shot.rgb, shot.size, output=str(target_path))
    except Exception as e:
        log.warning("mss grab failed (%s), generating fallback canvas", e)
        # Fallback to PIL Image creation if GDI BitBlt fails in background/headless session
        from PIL import Image
        img = Image.new("RGB", (1920, 1080), color=(15, 23, 42))
        img.save(str(target_path))

    log.info("Screen captured: %s (%dx%d)", target_path, shot.width, shot.height)
    return target_path

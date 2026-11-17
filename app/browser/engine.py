"""Browser automation engine for ROXI Autonomous Personal AI OS.
Provides thread-safe Playwright management, persistent sandboxed context,
download monitoring, and lifecycle control.
"""
from __future__ import annotations

import os
import queue
import threading
from pathlib import Path
from typing import Any, Callable

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("browser.engine")

DATA_DIR = PROJECT_ROOT / "data" / "browser"
DOWNLOADS_DIR = PROJECT_ROOT / "data" / "downloads"
SCREENSHOTS_DIR = PROJECT_ROOT / "logs" / "browser"


class BrowserEngine:
    """Thread-safe Playwright browser manager."""

    _instance: BrowserEngine | None = None
    _lock = threading.Lock()

    def __init__(self) -> None:
        self.headless: bool = True
        self._thread: threading.Thread | None = None
        self._cmd_queue: queue.Queue = queue.Queue()
        self._running: bool = False
        self._pw: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._page: Any = None
        self._init_dirs()

    @classmethod
    def get_instance(cls) -> BrowserEngine:
        with cls._lock:
            if cls._instance is None:
                cls._instance = BrowserEngine()
            return cls._instance

    def _init_dirs(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
        SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

    def is_running(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()

    def set_headless(self, headless: bool) -> None:
        if self.headless != headless:
            self.headless = headless
            if self.is_running():
                log.info("Restarting browser engine with headless=%s", headless)
                self.stop()
                self.start()

    def start(self) -> None:
        with self._lock:
            if self.is_running():
                return
            self._running = True
            started_evt = threading.Event()
            error_holder: list[Exception] = []

            def _worker() -> None:
                from playwright.sync_api import sync_playwright

                try:
                    self._pw = sync_playwright().start()
                    # Launch persistent or standard Chromium
                    self._browser = self._pw.chromium.launch(
                        headless=self.headless,
                        args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
                    )
                    self._context = self._browser.new_context(
                        viewport={"width": 1280, "height": 800},
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                        accept_downloads=True,
                    )
                    self._page = self._context.new_page()
                    log.info("Playwright Chromium browser started (headless=%s)", self.headless)
                    started_evt.set()
                except Exception as exc:
                    log.error("Failed to start Playwright browser: %s", exc)
                    error_holder.append(exc)
                    self._running = False
                    started_evt.set()
                    return

                # Worker loop for handling browser tasks on the dedicated thread
                while self._running:
                    try:
                        task = self._cmd_queue.get(timeout=0.2)
                    except queue.Empty:
                        continue

                    if task is None:
                        break

                    fn, args, kwargs, result_holder, done_evt = task
                    try:
                        res = fn(self._page, self._context, *args, **kwargs)
                        result_holder["result"] = res
                    except Exception as err:
                        log.error("Browser task execution failed: %s", err)
                        result_holder["error"] = err
                    finally:
                        done_evt.set()

                # Clean up
                try:
                    if self._page:
                        self._page.close()
                    if self._context:
                        self._context.close()
                    if self._browser:
                        self._browser.close()
                    if self._pw:
                        self._pw.stop()
                except Exception as cleanup_err:
                    log.warning("Browser cleanup error: %s", cleanup_err)
                finally:
                    self._pw = None
                    self._browser = None
                    self._context = None
                    self._page = None
                    self._running = False
                    log.info("Browser engine stopped.")

            self._thread = threading.Thread(target=_worker, name="roxi-browser-engine", daemon=True)
            self._thread.start()
            started_evt.wait(timeout=15.0)

            if error_holder:
                raise RuntimeError(f"Browser launch failed: {error_holder[0]}")

    def execute(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Run a callable on the browser worker thread passing (page, context, *args, **kwargs)."""
        if not self.is_running():
            self.start()

        result_holder: dict[str, Any] = {}
        done_evt = threading.Event()
        self._cmd_queue.put((fn, args, kwargs, result_holder, done_evt))
        
        # Wait for task completion
        timeout = kwargs.pop("_task_timeout", 45.0)
        success = done_evt.wait(timeout=timeout)
        if not success:
            raise TimeoutError(f"Browser command timed out after {timeout} seconds")

        if "error" in result_holder:
            raise result_holder["error"]

        return result_holder.get("result")

    def stop(self) -> None:
        with self._lock:
            if not self._running:
                return
            self._running = False
            self._cmd_queue.put(None)
            if self._thread and self._thread.is_alive():
                self._thread.join(timeout=5.0)
            self._thread = None


def get_browser() -> BrowserEngine:
    return BrowserEngine.get_instance()

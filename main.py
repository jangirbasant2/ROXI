"""ROXI entry point.

Interactive chat:       python main.py
Launch Digital Face UI: python main.py --ui
Conversation serve:     python main.py --serve telegram
  (--serve runs the Telegram chat listener: auto-replies using your local
   model. Running it is your standing authorization for auto-sends.
   Ctrl+C stops.)

Serve the local HTTP/WS phone server:
  python main.py --serve websocket
  python main.py --serve all         # Telegram + HTTP/WS server
"""
from __future__ import annotations

import argparse
import asyncio
import os
import signal
import threading
import webbrowser

from app.app import build
from app.core.config import settings
from app.core.logger import get_logger
from app.integrations.websocket_server import (
    WEB_HOST,
    WEB_PORT,
    start_server,
    stop_server,
)

log = get_logger("main")


def _run_telegram_in_thread() -> None:
    """Run the Telegram listener in a daemon thread. Exits when event loop stops."""
    from app.integrations.telegram_listener import TelegramListener
    lst = TelegramListener()
    # serve_forever will check self.running flag; we rely on the outer loop stop
    lst.serve_forever()


def serve(which: str, open_browser: bool = False) -> int:
    """Run one or more long-lived services on a single dedicated event loop.

    The HTTP server must own the loop (``run_until_complete`` / ``run_forever``)
    rather than being scheduled from a background thread: an asyncio loop can
    only run in one thread, and starting it twice raises
    "This event loop is already running".
    """
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    runner = None
    threads: dict[str, threading.Thread] = {}

    try:
        if which in ("websocket", "all"):
            runner = loop.run_until_complete(start_server())

        if which in ("telegram", "all"):
            t = threading.Thread(target=_run_telegram_in_thread,
                                 name="serve-telegram", daemon=True)
            t.start()
            threads["telegram"] = t

        log.info("Serve mode: %s", which)
        log.info("  Telegram listener: %s",
                 "active" if which in ("telegram", "all") else "inactive")
        log.info("  WS+HTTP server: %s",
                 "active" if which in ("websocket", "all") else "inactive")

        if open_browser:
            ui_url = f"http://{WEB_HOST}:{WEB_PORT}/"
            log.info("Opening ROXI Digital Face HUD in browser: %s", ui_url)
            threading.Timer(0.8, lambda: webbrowser.open(ui_url)).start()

        def _stop(sig, frame):
            loop.call_soon_threadsafe(loop.stop)

        signal.signal(signal.SIGINT, _stop)
        signal.signal(signal.SIGTERM, _stop)

        loop.run_forever()
    except KeyboardInterrupt:
        pass
    finally:
        log.info("Shutting down ROXI serve mode...")
        if runner is not None:
            try:
                loop.run_until_complete(stop_server(runner))
            except Exception as exc:  # pragma: no cover - best-effort cleanup
                log.warning("Server cleanup failed: %s", exc)
        loop.close()
        for name, thread in threads.items():
            thread.join(timeout=5)
        log.info("Shutdown complete.")

    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="ROXI — local-first personal AI assistant")
    ap.add_argument("--ui", action="store_true",
                    help="Launch ROXI with the interactive 3D digital face HUD in browser")
    ap.add_argument("--serve", choices=["telegram", "websocket", "all"], default=None,
                    help="Run the Telegram listener, WS/HTTP server, or both")
    args = ap.parse_args()
    log.info("ROXI starting. workspace=%s model=%s", settings.workspace, settings.ollama_model)

    if args.ui:
        return serve("websocket", open_browser=True)

    if args.serve:
        return serve(args.serve)

    cli = build()
    cli.start()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

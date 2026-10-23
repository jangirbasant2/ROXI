"""ROXI entry point.

Interactive chat:   python main.py
Conversation serve: python main.py --serve telegram
  (--serve runs the Telegram chat listener: auto-replies using your local
   model. Running it is your standing authorization for auto-sends.
   Ctrl+C stops.)

Phase 1 addition: WebSocket server for phone connectivity.
"""
from __future__ import annotations

import argparse
import asyncio
import threading
import signal
import sys
import time

from app.integrations.websocket_server import start_server, stop_server
from app.app import build
from app.core.config import settings
from app.core.logger import get_logger

log = get_logger("main")


def _run_telegram_in_thread() -> None:
    """Run the Telegram listener in a daemon thread. Exits when event loop stops."""
    from app.integrations.telegram_listener import TelegramListener
    lst = TelegramListener()
    # serve_forever will check self.running flag; we rely on the outer loop stop
    lst.serve_forever()


def _run_websocket_keepalive(loop: asyncio.AbstractEventLoop) -> None:
    """Keep a thread alive that simply runs the event loop forever."""
    asyncio.set_event_loop(loop)
    loop.run_forever()


def serve(which: str) -> int:
    # Create a dedicated event loop for this serve session
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    # Start the WS/HTTP server (this schedules things inside the loop)
    runner_future = loop.create_task(start_server())

    jobs: list[threading.Thread] = []
    threads: dict[str, threading.Thread] = {}

    if which in ("telegram", "all"):
        t = threading.Thread(target=_run_telegram_in_thread, name="serve-telegram", daemon=True)
        t.start()
        threads["telegram"] = t

    if which in ("websocket", "all"):
        # Thread that keeps the loop running
        kw = {"target": lambda: _run_websocket_keepalive(loop), "name": "serve-websocket", "daemon": True}
        t = threading.Thread(**kw)
        t.start()
        threads["websocket"] = t

    log.info("Serve mode: %s", which)
    log.info("  Telegram listener: %s", "active" if which in ("telegram", "all") else "inactive")
    log.info("  WS+HTTP server: %s", "active" if which in ("websocket", "all") else "inactive")

    # Store references for cleanup
    serve_loop = loop
    serve_runner_future = runner_future
    serve_threads = threads

    def _shutdown() -> None:
        log.info("Shutting down ROXI serve mode...")
        # Stop WS server
        if serve_runner_future and not serve_runner_future.done():
            serve_runner_future.cancel()
        # Stop all threads by stopping the loop
        serve_loop.call_soon_threadsafe(serve_loop.stop)
        # Wait for threads
        for name, th in serve_threads.items():
            th.join(timeout=5)
        # Close the loop
        serve_loop.close()
        log.info("Shutdown complete.")

    # Handle Ctrl+C gracefully
    def _sig_handler(sig, frame):
        _shutdown()
        sys.exit(0)

    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)

    # Run the event loop forever
    try:
        loop.run_forever()
    except KeyboardInterrupt:
        pass
    finally:
        _shutdown()

    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="ROXI — local-first personal AI assistant")
    ap.add_argument("--serve", choices=["telegram", "websocket", "all"], default=None,
                    help="Run the Telegram listener, WS phone server, or both")
    args = ap.parse_args()
    log.info("ROXI starting. workspace=%s model=%s", settings.workspace, settings.ollama_model)
    if args.serve:
        return serve(args.serve)
    cli = build()
    cli.start()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
"""Lightweight WebSocket + HTTP server for phone-to-laptop connectivity.

Runs alongside the Telegram listener. Provides:
- GET /health → backend + AI service status
- WS endpoint for real-time message exchange
- Authentication via token from .env (TELEGRAM_BOT_TOKEN or X-Auth-Token)
- Message routing to the existing task manager / model router

Design goals:
- Zero dependency beyond what's already in requirements.txt (aiohttp is there)
- Works on LAN or USB (phone connects to laptop's local IP)
- USB + Wi-Fi transport-agnostic (the WS transport layer abstracts this)
- No exposure of sensitive info through public endpoints
"""
from __future__ import annotations

import json
import os
import asyncio
import logging
from aiohttp import web, WSMsgType

log = logging.getLogger("integrations.websocket_server")

# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────

WEB_HOST = os.getenv("WS_HOST", "127.0.0.1")  # change to "0.0.0.0" for LAN
WEB_PORT = int(os.getenv("WS_PORT", "8765"))
# WS auth token — dedicated, separate from Telegram bot token.
# Set WS_AUTH_TOKEN in .env to require token auth; leave empty for open testing.
WS_AUTH_TOKEN = os.getenv("WS_AUTH_TOKEN", "").strip()
# TELEGRAM_BOT_TOKEN is NOT used for WS auth (it's for Telegram only).

# ──────────────────────────────────────────────
# Shared state
# ──────────────────────────────────────────────

ws_connections: set[web.WebSocketResponse] = set()
ws_lock = asyncio.Lock()

# ──────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────

def _auth_ws(handler):
    """Decorator that checks auth for WS connections."""
    async def wrapped(request):
        # Check auth token via query string or header
        token = (
            request.query.get("token")
            or (request.headers.get("X-Auth-Token") or "").strip()
        )
        if not WS_AUTH_TOKEN:
            # No WS auth token configured → allow any connection (for testing)
            return await handler(request)
        if token == WS_AUTH_TOKEN:
            return await handler(request)
        return web.Response(text="Unauthorized", status=401)
    return wrapped


def _broadcast_to_all(message: str | dict) -> None:
    """Send a message to all connected WS clients."""
    payload = json.dumps(message) if isinstance(message, dict) else message
    dead: list[web.WebSocketResponse] = []
    for ws in ws_connections:
        try:
            asyncio.create_task(ws.send_str(payload))
        except Exception:
            dead.append(ws)
    for ws in dead:
        ws_connections.discard(ws)


# ──────────────────────────────────────────────
# HTTP health endpoint
# ──────────────────────────────────────────────

async def _health(request: web.Request) -> web.Response:
    """GET /health → backend + AI service status."""
    from app.core.config import settings
    from app.models.ollama_provider import OllamaProvider

    ollama = OllamaProvider()
    ollama_ok = ollama.is_available()

    info = {
        "status": "ok",
        "backend": "local-ollama",
        "model": settings.ollama_model,
        "ollama_available": ollama_ok,
        "workspace": str(settings.workspace),
        "timestamp": __import__("time").time(),
    }
    if not ollama_ok:
        info["note"] = "Ollama not reachable at " + settings.ollama_host

    return web.json_response(info)


# ──────────────────────────────────────────────
# WebSocket message handler
# ──────────────────────────────────────────────

async def _ws_handler(request: web.Request) -> web.WebSocketResponse:
    """Handle a single WS connection with authentication."""
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    async with ws_lock:
        ws_connections.add(ws)

    log.info("WS client connected. Total connections: %d", len(ws_connections))

    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                text = msg.data.strip()
                if text.startswith("/"):
                    # Command handling — delegate to Telegram command logic
                    await ws.send_str('{"type":"command","status":"use-telegram-commands"}')
                    continue

                # Route message to the model router
                try:
                    from app.tasks import manager
                    from app.models.router import ModelRouter

                    router = ModelRouter()
                    result = router.chat(
                        [],  # empty context, will use short-term memory if needed
                        user_text=text,
                    )

                    response_text = result.text if hasattr(result, "text") else str(result)
                    await ws.send_str(
                        json.dumps(
                            {
                                "type": "response",
                                "text": response_text[:4000],
                                "model": getattr(result, "model", "unknown"),
                                "provider": getattr(result, "provider", "unknown"),
                            }
                        )
                    )
                except Exception as e:
                    log.error("WS message processing error: %s", e, exc_info=True)
                    # Send error back if WS still open
                    try:
                        await ws.send_str(json.dumps({"type": "error", "message": str(e)}))
                    except Exception:
                        pass

            elif msg.type == WSMsgType.ERROR:
                log.warning("WS error: %s", ws.exception())
    except Exception:
        log.warning("WS connection error or closed: %s", ws.exception())
    finally:
        ws_connections.discard(ws)
        log.info("WS client disconnected. Total connections: %d", len(ws_connections))
    return ws


# ──────────────────────────────────────────────
# Application setup
# ──────────────────────────────────────────────

def setup_app() -> web.Application:
    """Create and configure the aiohttp web application."""
    app = web.Application()

    # Health endpoint (no auth)
    app.router.add_get("/health", _health)

    # WS endpoint (auth optional based on CONFIG)
    app.router.add_get("/ws", _auth_ws(_ws_handler))

    # Broadcast utility accessible from outside
    app["broadcast"] = _broadcast_to_all

    return app


# ──────────────────────────────────────────────
# Server start/stop
# ──────────────────────────────────────────────

async def start_server() -> web.AppRunner:
    """Start the WS/HTTP server. Returns the AppRunner instance."""
    app = setup_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, WEB_HOST, WEB_PORT)
    await site.start()
    log.info("WS+HTTP server started at http://%s:%s", WEB_HOST, WEB_PORT)
    log.info("  Health:   GET http://%s:%s/health", WEB_HOST, WEB_PORT)
    log.info("  WS:       WS ws://%s:%s/ws?token=YOUR_TOKEN", WEB_HOST, WEB_PORT)
    return runner


async def stop_server(runner: web.AppRunner) -> None:
    """Stop the WS/HTTP server."""
    await runner.cleanup()
    log.info("WS+HTTP server stopped")


# ──────────────────────────────────────────────
# CLI helper
# ──────────────────────────────────────────────

def _cli_help() -> str:
    lines = [
        "ROXI WebSocket Server (Phase 1 — laptop → phone connectivity)",
        "",
        f"Server URL:      ws://{WEB_HOST}:{WEB_PORT}/ws?token=AUTH_TOKEN",
        f"Health endpoint: http://{WEB_HOST}:{WEB_PORT}/health",
        "",
        "Auth:",
        "  • If WS_AUTH_TOKEN is set in .env → require it as ?token= or X-Auth-Tensor header",
        "  • If WS_AUTH_TOKEN is empty → no auth (for testing only)",
        "",
        "Messages:",
        "  • Send plain text → get AI response (via Ollama/router)",
        "  • Send /clear → clear conversation context",
        "  • Any text starting with / → Telegram-style command path",
        "",
        "Transport:",
        "  • Phone connects to laptop's local IP on same network",
        "  • Or via USB: ensure phone and laptop on same network (USB tethering + sharing)",
        "  • WS transport abstracts USB vs Wi-Fi — same code works both",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    """Quick test: python app/integrations/websocket_server.py"""
    import sys
    print(_cli_help())
    # Run the server briefly then exit so we can test with curl
    async def go():
        runner = await start_server()
        # Keep running for demo, then stop
        await asyncio.sleep(15)
        await stop_server(runner)
    asyncio.run(go())
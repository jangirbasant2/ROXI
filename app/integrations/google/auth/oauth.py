"""Google OAuth 2.0 Loopback & Credentials Manager for ROXI.
Implements RFC 8252 loopback authorization with DPAPI encrypted token caching.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger
from app.integrations.google.auth.store import get_token_store

log = get_logger("google.auth.oauth")

CLIENT_SECRET_CANDIDATES = [
    PROJECT_ROOT / "data" / "credentials" / "google_client_secret.json",
    PROJECT_ROOT / "data" / "credentials" / "client_secret.json",
    PROJECT_ROOT / "credentials.json",
]

DEFAULT_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/tasks",
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/presentations",
    "https://www.googleapis.com/auth/contacts.readonly",
]


def find_client_secret_file() -> Path | None:
    """Locate client_secret.json in standard project paths."""
    for cand in CLIENT_SECRET_CANDIDATES:
        if cand.exists() and cand.stat().st_size > 0:
            return cand
    return None


def get_credentials(scopes: list[str] | None = None) -> Credentials | None:
    """Retrieve valid credentials from DPAPI store, refreshing if necessary."""
    target_scopes = scopes or DEFAULT_SCOPES
    store = get_token_store()
    token_data = store.load_tokens()

    creds = None
    if token_data:
        try:
            creds = Credentials.from_authorized_user_info(token_data, target_scopes)
        except Exception as e:
            log.warning("Could not reconstruct credentials from stored tokens: %s", e)

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            # Save updated refreshed tokens back to DPAPI
            store.save_tokens({
                "token": creds.token,
                "refresh_token": creds.refresh_token,
                "token_uri": creds.token_uri,
                "client_id": creds.client_id,
                "client_secret": creds.client_secret,
                "scopes": creds.scopes,
            })
            log.info("Refreshed Google OAuth credentials successfully.")
        except Exception as e:
            log.error("Failed to refresh Google credentials: %s", e)
            creds = None

    if creds and creds.valid:
        return creds

    return None


def is_authenticated() -> bool:
    """Check if valid Google credentials are currently available."""
    creds = get_credentials()
    return creds is not None and creds.valid


def start_loopback_flow(port: int = 8085, open_browser: bool = True) -> dict[str, Any]:
    """Execute interactive OAuth 2.0 loopback flow on 127.0.0.1:port."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    secret_file = find_client_secret_file()
    if not secret_file:
        return {
            "status": "ERROR",
            "message": (
                "Google Client Secret file not found. Please place your client_secret.json in "
                "data/credentials/google_client_secret.json"
            ),
        }

    try:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(secret_file),
            scopes=DEFAULT_SCOPES,
        )
        creds = flow.run_local_server(
            host="127.0.0.1",
            port=port,
            open_browser=open_browser,
            success_message="ROXI Google Authorization Complete! You may close this tab.",
        )

        store = get_token_store()
        store.save_tokens({
            "token": creds.token,
            "refresh_token": creds.refresh_token,
            "token_uri": creds.token_uri,
            "client_id": creds.client_id,
            "client_secret": creds.client_secret,
            "scopes": creds.scopes,
        })
        log.info("Google OAuth loopback flow succeeded and tokens stored via DPAPI.")
        return {"status": "SUCCESS", "message": "Google account linked successfully."}
    except Exception as e:
        log.error("Google OAuth loopback flow failed: %s", e)
        return {"status": "ERROR", "message": f"OAuth flow failed: {e}"}


def logout() -> dict[str, Any]:
    """Delete stored credentials."""
    store = get_token_store()
    cleared = store.clear()
    return {
        "status": "SUCCESS" if cleared else "NOOP",
        "message": "Logged out of Google account." if cleared else "No active Google session found.",
    }

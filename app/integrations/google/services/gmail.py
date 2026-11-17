"""Gmail Service Adapter for ROXI.
Provides email listing, reading, searching, and sending via Google Workspace API.
"""
from __future__ import annotations

import base64
from email.mime.text import MIMEText
from typing import Any

from googleapiclient.discovery import build

from app.core.logger import get_logger
from app.integrations.google.auth.oauth import get_credentials

log = get_logger("google.services.gmail")


def _get_service(creds=None) -> Any:
    credentials = creds or get_credentials()
    if not credentials:
        raise RuntimeError("Google account not authenticated. Please run Google authorization first.")
    return build("gmail", "v1", credentials=credentials, cache_discovery=False)


def list_messages(query: str = "", max_results: int = 10, creds=None) -> list[dict[str, Any]]:
    """List messages matching an optional Gmail query (e.g. 'is:unread', 'from:alice')."""
    service = _get_service(creds)
    results = service.users().messages().list(userId="me", q=query, maxResults=max_results).execute()
    messages = results.get("messages", [])

    detailed: list[dict[str, Any]] = []
    for msg_meta in messages[:max_results]:
        try:
            m = service.users().messages().get(userId="me", id=msg_meta["id"], format="metadata").execute()
            headers = {h["name"].lower(): h["value"] for h in m.get("payload", {}).get("headers", [])}
            detailed.append({
                "id": m["id"],
                "thread_id": m.get("threadId"),
                "snippet": m.get("snippet", ""),
                "subject": headers.get("subject", "(no subject)"),
                "from": headers.get("from", "unknown"),
                "date": headers.get("date", ""),
            })
        except Exception as e:
            log.warning("Could not fetch message %s metadata: %s", msg_meta["id"], e)

    return detailed


def read_message(message_id: str, creds=None) -> dict[str, Any]:
    """Read full content of an email message."""
    service = _get_service(creds)
    m = service.users().messages().get(userId="me", id=message_id, format="full").execute()
    headers = {h["name"].lower(): h["value"] for h in m.get("payload", {}).get("headers", [])}

    body = ""
    payload = m.get("payload", {})
    if "parts" in payload:
        for part in payload["parts"]:
            if part.get("mimeType") == "text/plain" and "data" in part.get("body", {}):
                body = base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", errors="replace")
                break
    elif "data" in payload.get("body", {}):
        body = base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="replace")

    return {
        "id": m["id"],
        "subject": headers.get("subject", "(no subject)"),
        "from": headers.get("from", "unknown"),
        "to": headers.get("to", ""),
        "date": headers.get("date", ""),
        "snippet": m.get("snippet", ""),
        "body": body or m.get("snippet", ""),
    }


def send_message(to: str, subject: str, body_text: str, creds=None) -> dict[str, Any]:
    """Send an email from the authorized user's Gmail account."""
    service = _get_service(creds)
    msg = MIMEText(body_text)
    msg["to"] = to
    msg["subject"] = subject
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")

    sent = service.users().messages().send(userId="me", body={"raw": raw}).execute()
    log.info("Sent email to %s (Message ID: %s)", to, sent.get("id"))
    return {
        "status": "SUCCESS",
        "message_id": sent.get("id"),
        "thread_id": sent.get("threadId"),
        "to": to,
        "subject": subject,
    }

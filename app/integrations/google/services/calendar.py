"""Google Calendar Service Adapter for ROXI.
Provides event listing, creation, and scheduling.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from googleapiclient.discovery import build

from app.core.logger import get_logger
from app.integrations.google.auth.oauth import get_credentials

log = get_logger("google.services.calendar")


def _get_service(creds=None) -> Any:
    credentials = creds or get_credentials()
    if not credentials:
        raise RuntimeError("Google account not authenticated.")
    return build("calendar", "v3", credentials=credentials, cache_discovery=False)


def list_upcoming_events(max_results: int = 10, calendar_id: str = "primary", creds=None) -> list[dict[str, Any]]:
    """List upcoming events starting from now."""
    service = _get_service(creds)
    now = datetime.now(timezone.utc).isoformat()
    events_result = service.events().list(
        calendarId=calendar_id,
        timeMin=now,
        maxResults=max_results,
        singleEvents=True,
        orderBy="startTime",
    ).execute()

    items = events_result.get("items", [])
    events = []
    for item in items:
        start = item.get("start", {}).get("dateTime", item.get("start", {}).get("date"))
        end = item.get("end", {}).get("dateTime", item.get("end", {}).get("date"))
        events.append({
            "id": item["id"],
            "summary": item.get("summary", "(no title)"),
            "start": start,
            "end": end,
            "location": item.get("location", ""),
            "description": item.get("description", ""),
        })
    return events


def create_event(
    summary: str,
    start_iso: str,
    end_iso: str,
    description: str = "",
    calendar_id: str = "primary",
    creds=None,
) -> dict[str, Any]:
    """Schedule a new event on Google Calendar."""
    service = _get_service(creds)
    event_body = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": start_iso},
        "end": {"dateTime": end_iso},
    }
    created = service.events().insert(calendarId=calendar_id, body=event_body).execute()
    log.info("Created Calendar event %r (ID: %s)", summary, created.get("id"))
    return {
        "status": "SUCCESS",
        "event_id": created.get("id"),
        "summary": summary,
        "start": start_iso,
        "end": end_iso,
        "html_link": created.get("htmlLink"),
    }

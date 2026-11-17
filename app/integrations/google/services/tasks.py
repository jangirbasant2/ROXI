"""Google Tasks Service Adapter for ROXI.
Provides task creation, listing, and completion.
"""
from __future__ import annotations

from typing import Any

from googleapiclient.discovery import build

from app.core.logger import get_logger
from app.integrations.google.auth.oauth import get_credentials

log = get_logger("google.services.tasks")


def _get_service(creds=None) -> Any:
    credentials = creds or get_credentials()
    if not credentials:
        raise RuntimeError("Google account not authenticated.")
    return build("tasks", "v1", credentials=credentials, cache_discovery=False)


def list_task_lists(creds=None) -> list[dict[str, Any]]:
    """List task lists for the user."""
    service = _get_service(creds)
    results = service.tasklists().list().execute()
    return results.get("items", [])


def list_tasks(tasklist_id: str = "@default", max_results: int = 20, creds=None) -> list[dict[str, Any]]:
    """List tasks in a specific task list."""
    service = _get_service(creds)
    results = service.tasks().list(tasklist=tasklist_id, maxResults=max_results).execute()
    items = results.get("items", [])
    tasks = []
    for t in items:
        tasks.append({
            "id": t["id"],
            "title": t.get("title", ""),
            "status": t.get("status", "needsAction"),
            "due": t.get("due"),
            "notes": t.get("notes", ""),
        })
    return tasks


def create_task(title: str, notes: str = "", due_iso: str | None = None, tasklist_id: str = "@default", creds=None) -> dict[str, Any]:
    """Create a new task."""
    service = _get_service(creds)
    task_body: dict[str, Any] = {"title": title, "notes": notes}
    if due_iso:
        task_body["due"] = due_iso
    created = service.tasks().insert(tasklist=tasklist_id, body=task_body).execute()
    log.info("Created Google Task %r (ID: %s)", title, created.get("id"))
    return {
        "status": "SUCCESS",
        "task_id": created.get("id"),
        "title": title,
    }

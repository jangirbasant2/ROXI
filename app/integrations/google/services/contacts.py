"""Google People / Contacts Service Adapter for ROXI.
Provides contact listing and searching.
"""
from __future__ import annotations

from typing import Any

from googleapiclient.discovery import build

from app.core.logger import get_logger
from app.integrations.google.auth.oauth import get_credentials

log = get_logger("google.services.contacts")


def _get_service(creds=None) -> Any:
    credentials = creds or get_credentials()
    if not credentials:
        raise RuntimeError("Google account not authenticated.")
    return build("people", "v1", credentials=credentials, cache_discovery=False)


def list_contacts(page_size: int = 25, creds=None) -> list[dict[str, Any]]:
    """List user's contacts."""
    service = _get_service(creds)
    results = service.people().connections().list(
        resourceName="people/me",
        pageSize=page_size,
        personFields="names,emailAddresses,phoneNumbers",
    ).execute()

    connections = results.get("connections", [])
    contacts = []
    for c in connections:
        names = c.get("names", [])
        displayName = names[0].get("displayName", "Unnamed") if names else "Unnamed"
        emails = [e.get("value") for e in c.get("emailAddresses", []) if e.get("value")]
        phones = [p.get("value") for p in c.get("phoneNumbers", []) if p.get("value")]
        contacts.append({
            "resource_name": c.get("resourceName"),
            "name": displayName,
            "emails": emails,
            "phones": phones,
        })
    return contacts


def search_contacts(query: str, creds=None) -> list[dict[str, Any]]:
    """Search contacts by name or email substring."""
    all_contacts = list_contacts(page_size=100, creds=creds)
    q = query.lower().strip()
    matches = []
    for c in all_contacts:
        name_match = q in c["name"].lower()
        email_match = any(q in e.lower() for e in c["emails"])
        if name_match or email_match:
            matches.append(c)
    return matches

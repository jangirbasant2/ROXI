"""Google Docs Service Adapter for ROXI.
Provides reading, creating, and appending text to Google Docs.
"""
from __future__ import annotations

from typing import Any

from googleapiclient.discovery import build

from app.core.logger import get_logger
from app.integrations.google.auth.oauth import get_credentials

log = get_logger("google.services.docs")


def _get_service(creds=None) -> Any:
    credentials = creds or get_credentials()
    if not credentials:
        raise RuntimeError("Google account not authenticated.")
    return build("docs", "v1", credentials=credentials, cache_discovery=False)


def read_doc(document_id: str, creds=None) -> dict[str, Any]:
    """Read full text content from a Google Doc."""
    service = _get_service(creds)
    doc = service.documents().get(documentId=document_id).execute()
    title = doc.get("title", "")
    body = doc.get("body", {}).get("content", [])

    text_parts = []
    for elem in body:
        paragraph = elem.get("paragraph")
        if paragraph:
            for pe in paragraph.get("elements", []):
                text_run = pe.get("textRun")
                if text_run and "content" in text_run:
                    text_parts.append(text_run["content"])

    full_text = "".join(text_parts).strip()
    return {
        "document_id": document_id,
        "title": title,
        "content": full_text,
    }


def create_doc(title: str, creds=None) -> dict[str, Any]:
    """Create a new empty Google Doc."""
    service = _get_service(creds)
    doc = service.documents().create(body={"title": title}).execute()
    log.info("Created Google Doc %r (ID: %s)", title, doc.get("documentId"))
    return {
        "status": "SUCCESS",
        "document_id": doc.get("documentId"),
        "title": title,
    }


def append_text(document_id: str, text: str, creds=None) -> dict[str, Any]:
    """Append text to the end of a Google Doc."""
    service = _get_service(creds)
    doc = service.documents().get(documentId=document_id).execute()
    # End index is at length - 1
    content = doc.get("body", {}).get("content", [])
    end_index = content[-1]["endIndex"] - 1 if content else 1

    requests = [
        {
            "insertText": {
                "location": {"index": max(1, end_index)},
                "text": text + "\n",
            }
        }
    ]
    service.documents().batchUpdate(documentId=document_id, body={"requests": requests}).execute()
    return {
        "status": "SUCCESS",
        "document_id": document_id,
        "appended_length": len(text),
    }

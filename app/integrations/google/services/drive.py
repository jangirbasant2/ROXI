"""Google Drive Service Adapter for ROXI.
Provides file search, listing, uploading, and downloading.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

from app.core.logger import get_logger
from app.integrations.google.auth.oauth import get_credentials

log = get_logger("google.services.drive")


def _get_service(creds=None) -> Any:
    credentials = creds or get_credentials()
    if not credentials:
        raise RuntimeError("Google account not authenticated.")
    return build("drive", "v3", credentials=credentials, cache_discovery=False)


def list_files(query: str = "", page_size: int = 20, creds=None) -> list[dict[str, Any]]:
    """List files in Google Drive matching optional query."""
    service = _get_service(creds)
    q = query if query else "trashed = false"
    res = service.files().list(
        q=q,
        pageSize=page_size,
        fields="files(id, name, mimeType, modifiedTime, size)",
    ).execute()
    return res.get("files", [])


def search_files(name_contains: str, creds=None) -> list[dict[str, Any]]:
    """Search files by name substring."""
    safe_name = name_contains.replace("'", "\\'")
    query = f"name contains '{safe_name}' and trashed = false"
    return list_files(query=query, creds=creds)


def upload_file(local_path: str | Path, parent_folder_id: str | None = None, creds=None) -> dict[str, Any]:
    """Upload a local file to Google Drive."""
    service = _get_service(creds)
    path = Path(local_path)
    if not path.exists():
        raise FileNotFoundError(f"Local file not found: {path}")

    file_metadata: dict[str, Any] = {"name": path.name}
    if parent_folder_id:
        file_metadata["parents"] = [parent_folder_id]

    media = MediaFileUpload(str(path), resumable=True)
    uploaded = service.files().create(body=file_metadata, media_body=media, fields="id, name, size").execute()
    log.info("Uploaded file %s to Drive (ID: %s)", path.name, uploaded.get("id"))
    return {
        "status": "SUCCESS",
        "file_id": uploaded.get("id"),
        "name": uploaded.get("name"),
    }


def download_file(file_id: str, dest_path: str | Path, creds=None) -> dict[str, Any]:
    """Download a binary file from Google Drive."""
    service = _get_service(creds)
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    request = service.files().get_media(fileId=file_id)
    fh = io.FileIO(str(dest), mode="wb")
    downloader = MediaIoBaseDownload(fh, request)
    done = False
    while not done:
        status, done = downloader.next_chunk()

    return {"status": "SUCCESS", "path": str(dest), "file_id": file_id}

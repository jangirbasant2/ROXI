"""Google Sheets Service Adapter for ROXI.
Provides tabular data reading, updating, and row appending.
"""
from __future__ import annotations

from typing import Any

from googleapiclient.discovery import build

from app.core.logger import get_logger
from app.integrations.google.auth.oauth import get_credentials

log = get_logger("google.services.sheets")


def _get_service(creds=None) -> Any:
    credentials = creds or get_credentials()
    if not credentials:
        raise RuntimeError("Google account not authenticated.")
    return build("sheets", "v4", credentials=credentials, cache_discovery=False)


def read_sheet(spreadsheet_id: str, range_name: str, creds=None) -> dict[str, Any]:
    """Read a rectangular cell range (e.g. 'Sheet1!A1:D10') from a spreadsheet."""
    service = _get_service(creds)
    result = service.spreadsheets().values().get(spreadsheetId=spreadsheet_id, range=range_name).execute()
    rows = result.get("values", [])
    return {
        "spreadsheet_id": spreadsheet_id,
        "range": range_name,
        "row_count": len(rows),
        "values": rows,
    }


def write_sheet(spreadsheet_id: str, range_name: str, values: list[list[Any]], creds=None) -> dict[str, Any]:
    """Overwrite cell values in a range."""
    service = _get_service(creds)
    body = {"values": values}
    res = service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=range_name,
        valueInputOption="USER_ENTERED",
        body=body,
    ).execute()
    return {
        "status": "SUCCESS",
        "spreadsheet_id": spreadsheet_id,
        "updated_cells": res.get("updatedCells"),
        "updated_rows": res.get("updatedRows"),
    }


def append_rows(spreadsheet_id: str, range_name: str, values: list[list[Any]], creds=None) -> dict[str, Any]:
    """Append new rows to a table or sheet."""
    service = _get_service(creds)
    body = {"values": values}
    res = service.spreadsheets().values().append(
        spreadsheetId=spreadsheet_id,
        range=range_name,
        valueInputOption="USER_ENTERED",
        body=body,
    ).execute()
    return {
        "status": "SUCCESS",
        "spreadsheet_id": spreadsheet_id,
        "appended_cells": res.get("updates", {}).get("updatedCells"),
        "appended_rows": res.get("updates", {}).get("updatedRows"),
    }

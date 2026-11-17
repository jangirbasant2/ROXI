"""Tests for ROXI Google Workspace Ecosystem (DPAPI TokenStore, OAuth, Services, Tools)."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.integrations.google.auth.oauth import (
    find_client_secret_file,
    get_credentials,
    is_authenticated,
    logout,
)
from app.integrations.google.auth.store import TokenStore
from app.integrations.google.services import (
    calendar as calendar_svc,
    contacts as contacts_svc,
    docs as docs_svc,
    drive as drive_svc,
    gmail as gmail_svc,
    sheets as sheets_svc,
    tasks as tasks_svc,
)
from app.integrations.google import GOOGLE_TOOLS, register_google_tools
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolRegistry


# ==============================================================================
# TokenStore DPAPI Tests
# ==============================================================================

def test_token_store_roundtrip(tmp_path):
    token_file = tmp_path / "test_tokens.enc"
    store = TokenStore(token_path=token_file)

    sample_tokens = {
        "token": "ya29.sample_access_token_12345",
        "refresh_token": "1//sample_refresh_token_67890",
        "token_uri": "https://oauth2.googleapis.com/token",
        "client_id": "test-client.apps.googleusercontent.com",
    }

    # Verify initially empty
    assert store.load_tokens() is None

    # Save and verify encrypted on disk (not plaintext)
    store.save_tokens(sample_tokens)
    assert token_file.exists()
    raw_disk_bytes = token_file.read_bytes()
    assert b"ya29.sample_access_token" not in raw_disk_bytes  # Must be encrypted!

    # Load and verify decrypted matching dictionary
    loaded = store.load_tokens()
    assert loaded == sample_tokens

    # Clear and verify removal
    assert store.clear() is True
    assert not token_file.exists()
    assert store.load_tokens() is None


# ==============================================================================
# OAuth Flow Tests
# ==============================================================================

def test_oauth_auth_check_and_logout(tmp_path):
    store = TokenStore(token_path=tmp_path / "tokens.enc")
    with patch("app.integrations.google.auth.oauth.get_token_store", return_value=store):
        assert not is_authenticated()
        res = logout()
        assert res["status"] in ("NOOP", "SUCCESS")


# ==============================================================================
# Google Services Unit Tests (Mocked Google Discovery APIs)
# ==============================================================================

def test_gmail_service_mocked():
    mock_service = MagicMock()
    mock_msgs = [{"id": "msg_001", "threadId": "th_001"}]
    mock_service.users().messages().list().execute.return_value = {"messages": mock_msgs}
    mock_service.users().messages().get().execute.return_value = {
        "id": "msg_001",
        "snippet": "Test email snippet",
        "payload": {
            "headers": [{"name": "Subject", "value": "Meeting tomorrow"}, {"name": "From", "value": "alice@example.com"}],
            "body": {"data": "SGVsbG8gUk9YSSDinaHvvI8="},  # Base64 "Hello ROXI"
        },
    }

    with patch("app.integrations.google.services.gmail._get_service", return_value=mock_service):
        msgs = gmail_svc.list_messages()
        assert len(msgs) == 1
        assert msgs[0]["subject"] == "Meeting tomorrow"

        read_res = gmail_svc.read_message("msg_001")
        assert read_res["subject"] == "Meeting tomorrow"


def test_drive_service_mocked():
    mock_service = MagicMock()
    mock_service.files().list().execute.return_value = {
        "files": [{"id": "file_123", "name": "project_notes.docx", "mimeType": "application/vnd.google-apps.document"}]
    }

    with patch("app.integrations.google.services.drive._get_service", return_value=mock_service):
        files = drive_svc.list_files()
        assert len(files) == 1
        assert files[0]["name"] == "project_notes.docx"

        search_res = drive_svc.search_files("project")
        assert len(search_res) == 1


def test_docs_service_mocked():
    mock_service = MagicMock()
    mock_service.documents().get().execute.return_value = {
        "title": "ROXI Architecture",
        "body": {
            "content": [
                {"paragraph": {"elements": [{"textRun": {"content": "ROXI Autonomous System Design"}}]}}
            ]
        },
    }
    mock_service.documents().create().execute.return_value = {"documentId": "doc_999"}

    with patch("app.integrations.google.services.docs._get_service", return_value=mock_service):
        doc = docs_svc.read_doc("doc_999")
        assert doc["title"] == "ROXI Architecture"
        assert "ROXI Autonomous System Design" in doc["content"]

        created = docs_svc.create_doc("New Note")
        assert created["status"] == "SUCCESS"
        assert created["document_id"] == "doc_999"


def test_sheets_service_mocked():
    mock_service = MagicMock()
    mock_service.spreadsheets().values().get().execute.return_value = {
        "values": [["ID", "Name", "Score"], ["1", "Alice", "95"], ["2", "Bob", "88"]]
    }
    mock_service.spreadsheets().values().update().execute.return_value = {
        "updatedCells": 6,
        "updatedRows": 2,
    }

    with patch("app.integrations.google.services.sheets._get_service", return_value=mock_service):
        res = sheets_svc.read_sheet("sheet_123", "A1:C3")
        assert res["row_count"] == 3
        assert res["values"][0] == ["ID", "Name", "Score"]

        up_res = sheets_svc.write_sheet("sheet_123", "A2:C2", [["1", "Alice", "99"]])
        assert up_res["status"] == "SUCCESS"
        assert up_res["updated_cells"] == 6


def test_calendar_service_mocked():
    mock_service = MagicMock()
    mock_service.events().list().execute.return_value = {
        "items": [
            {
                "id": "evt_001",
                "summary": "AI Standup Meeting",
                "start": {"dateTime": "2026-11-15T10:00:00Z"},
                "end": {"dateTime": "2026-11-15T10:30:00Z"},
            }
        ]
    }
    mock_service.events().insert().execute.return_value = {
        "id": "evt_002",
        "htmlLink": "https://calendar.google.com/event?eid=123",
    }

    with patch("app.integrations.google.services.calendar._get_service", return_value=mock_service):
        events = calendar_svc.list_upcoming_events()
        assert len(events) == 1
        assert events[0]["summary"] == "AI Standup Meeting"

        created = calendar_svc.create_event("Deep Work", "2026-11-15T14:00:00Z", "2026-11-15T16:00:00Z")
        assert created["status"] == "SUCCESS"
        assert created["event_id"] == "evt_002"


def test_tasks_and_contacts_mocked():
    mock_task_service = MagicMock()
    mock_task_service.tasks().list().execute.return_value = {
        "items": [{"id": "t_01", "title": "Implement Google Workspace", "status": "needsAction"}]
    }
    with patch("app.integrations.google.services.tasks._get_service", return_value=mock_task_service):
        tasks = tasks_svc.list_tasks()
        assert len(tasks) == 1
        assert tasks[0]["title"] == "Implement Google Workspace"

    mock_people_service = MagicMock()
    mock_people_service.people().connections().list().execute.return_value = {
        "connections": [
            {
                "resourceName": "people/c123",
                "names": [{"displayName": "Dr. Sarah Connor"}],
                "emailAddresses": [{"value": "sarah@cyberdyne.org"}],
                "phoneNumbers": [{"value": "+1-555-0199"}],
            }
        ]
    }
    with patch("app.integrations.google.services.contacts._get_service", return_value=mock_people_service):
        contacts = contacts_svc.list_contacts()
        assert len(contacts) == 1
        assert contacts[0]["name"] == "Dr. Sarah Connor"
        assert "sarah@cyberdyne.org" in contacts[0]["emails"]


# ==============================================================================
# Tool Registry Tests
# ==============================================================================

def test_google_tools_registration():
    reg = ToolRegistry()
    register_google_tools(reg)

    names = {t.name for t in GOOGLE_TOOLS}
    assert "google_auth_status" in names
    assert "google_auth_login" in names
    assert "google_auth_logout" in names
    assert "google_gmail_list" in names
    assert "google_gmail_read" in names
    assert "google_gmail_send" in names
    assert "google_drive_list" in names
    assert "google_drive_search" in names
    assert "google_docs_read" in names
    assert "google_docs_create" in names
    assert "google_sheets_read" in names
    assert "google_sheets_write" in names
    assert "google_calendar_events" in names
    assert "google_calendar_create" in names
    assert "google_tasks_list" in names
    assert "google_tasks_create" in names
    assert "google_contacts_list" in names

    # Verify tool levels: state changing and sends must be L2
    assert reg.get("google_gmail_send").level == PermissionLevel.L2_CONSEQUENTIAL
    assert reg.get("google_sheets_write").level == PermissionLevel.L2_CONSEQUENTIAL
    assert reg.get("google_calendar_create").level == PermissionLevel.L2_CONSEQUENTIAL

    # Test status handler
    t_status = reg.get("google_auth_status")
    res = json.loads(t_status.handler({}))
    assert "authenticated" in res
    assert "client_secret_configured" in res

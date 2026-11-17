"""Google Workspace Ecosystem Integration Subsystem for ROXI.
Provides official API tools for Gmail, Drive, Docs, Sheets, Calendar, Tasks, and Contacts.
Enforces Windows DPAPI token encryption and strict L0-L2 permission levels.
"""
from __future__ import annotations

import json
from typing import Any

from app.integrations.google.auth.oauth import (
    find_client_secret_file,
    is_authenticated,
    logout,
    start_loopback_flow,
)
from app.integrations.google.services import (
    calendar as calendar_svc,
    contacts as contacts_svc,
    docs as docs_svc,
    drive as drive_svc,
    gmail as gmail_svc,
    sheets as sheets_svc,
    tasks as tasks_svc,
)
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolDefinition


# ==============================================================================
# Auth Handlers
# ==============================================================================

def _h_auth_status(args: dict[str, Any]) -> str:
    secret = find_client_secret_file()
    auth = is_authenticated()
    return json.dumps({
        "client_secret_configured": secret is not None,
        "client_secret_path": str(secret) if secret else None,
        "authenticated": auth,
        "message": "Google Workspace is linked and operational." if auth else (
            "Google client credentials found. Run 'google_auth_login' to connect your account."
            if secret else
            "Google Client Secret not found. Please place credentials in data/credentials/google_client_secret.json"
        ),
    }, indent=2)


def _h_auth_login(args: dict[str, Any]) -> str:
    port = int(args.get("port", 8085))
    res = start_loopback_flow(port=port)
    return json.dumps(res, indent=2)


def _h_auth_logout(args: dict[str, Any]) -> str:
    res = logout()
    return json.dumps(res, indent=2)


# ==============================================================================
# Service Handlers
# ==============================================================================

def _h_gmail_list(args: dict[str, Any]) -> str:
    q = str(args.get("query", ""))
    max_res = int(args.get("max_results", 10))
    try:
        msgs = gmail_svc.list_messages(query=q, max_results=max_res)
        return json.dumps(msgs, indent=2)
    except Exception as e:
        return f"ERROR querying Gmail: {e}"


def _h_gmail_read(args: dict[str, Any]) -> str:
    msg_id = str(args.get("id", "")).strip()
    if not msg_id:
        return "ERROR: id parameter required"
    try:
        msg = gmail_svc.read_message(message_id=msg_id)
        return json.dumps(msg, indent=2)
    except Exception as e:
        return f"ERROR reading Gmail message {msg_id}: {e}"


def _h_gmail_send(args: dict[str, Any]) -> str:
    to = str(args.get("to", "")).strip()
    subject = str(args.get("subject", "")).strip()
    body = str(args.get("body", "")).strip()
    if not to or not subject or not body:
        return "ERROR: 'to', 'subject', and 'body' parameters required"
    try:
        res = gmail_svc.send_message(to=to, subject=subject, body_text=body)
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR sending email: {e}"


def _h_drive_list(args: dict[str, Any]) -> str:
    q = str(args.get("query", ""))
    limit = int(args.get("limit", 20))
    try:
        files = drive_svc.list_files(query=q, page_size=limit)
        return json.dumps(files, indent=2)
    except Exception as e:
        return f"ERROR querying Drive: {e}"


def _h_drive_search(args: dict[str, Any]) -> str:
    name = str(args.get("name", "")).strip()
    if not name:
        return "ERROR: name parameter required"
    try:
        files = drive_svc.search_files(name_contains=name)
        return json.dumps(files, indent=2)
    except Exception as e:
        return f"ERROR searching Drive: {e}"


def _h_docs_read(args: dict[str, Any]) -> str:
    doc_id = str(args.get("document_id", "")).strip()
    if not doc_id:
        return "ERROR: document_id parameter required"
    try:
        res = docs_svc.read_doc(document_id=doc_id)
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR reading Google Doc: {e}"


def _h_docs_create(args: dict[str, Any]) -> str:
    title = str(args.get("title", "Untitled Document")).strip()
    try:
        res = docs_svc.create_doc(title=title)
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR creating Google Doc: {e}"


def _h_sheets_read(args: dict[str, Any]) -> str:
    sheet_id = str(args.get("spreadsheet_id", "")).strip()
    range_name = str(args.get("range", "Sheet1!A1:Z50")).strip()
    if not sheet_id:
        return "ERROR: spreadsheet_id parameter required"
    try:
        res = sheets_svc.read_sheet(spreadsheet_id=sheet_id, range_name=range_name)
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR reading Google Sheet: {e}"


def _h_sheets_write(args: dict[str, Any]) -> str:
    sheet_id = str(args.get("spreadsheet_id", "")).strip()
    range_name = str(args.get("range", "")).strip()
    values = args.get("values")
    if not sheet_id or not range_name or not isinstance(values, list):
        return "ERROR: spreadsheet_id, range, and values list required"
    try:
        res = sheets_svc.write_sheet(spreadsheet_id=sheet_id, range_name=range_name, values=values)
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR writing Google Sheet: {e}"


def _h_calendar_events(args: dict[str, Any]) -> str:
    limit = int(args.get("limit", 10))
    try:
        events = calendar_svc.list_upcoming_events(max_results=limit)
        return json.dumps(events, indent=2)
    except Exception as e:
        return f"ERROR listing Calendar events: {e}"


def _h_calendar_create(args: dict[str, Any]) -> str:
    summary = str(args.get("summary", "")).strip()
    start = str(args.get("start", "")).strip()
    end = str(args.get("end", "")).strip()
    desc = str(args.get("description", "")).strip()
    if not summary or not start or not end:
        return "ERROR: summary, start (ISO), and end (ISO) parameters required"
    try:
        res = calendar_svc.create_event(summary=summary, start_iso=start, end_iso=end, description=desc)
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR creating Calendar event: {e}"


def _h_tasks_list(args: dict[str, Any]) -> str:
    limit = int(args.get("limit", 20))
    try:
        tasks = tasks_svc.list_tasks(max_results=limit)
        return json.dumps(tasks, indent=2)
    except Exception as e:
        return f"ERROR listing Google Tasks: {e}"


def _h_tasks_create(args: dict[str, Any]) -> str:
    title = str(args.get("title", "")).strip()
    notes = str(args.get("notes", "")).strip()
    due = args.get("due")
    if not title:
        return "ERROR: title parameter required"
    try:
        res = tasks_svc.create_task(title=title, notes=notes, due_iso=due)
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR creating Google Task: {e}"


def _h_contacts_list(args: dict[str, Any]) -> str:
    limit = int(args.get("limit", 25))
    try:
        contacts = contacts_svc.list_contacts(page_size=limit)
        return json.dumps(contacts, indent=2)
    except Exception as e:
        return f"ERROR listing Google Contacts: {e}"


# ==============================================================================
# Tool Definitions
# ==============================================================================

GOOGLE_TOOLS = [
    ToolDefinition(
        name="google_auth_status",
        description="Check Google Workspace configuration and OAuth authentication status.",
        level=PermissionLevel.L0_READ,
        parameters={},
        handler=_h_auth_status,
    ),
    ToolDefinition(
        name="google_auth_login",
        description="Initiate interactive Google OAuth 2.0 loopback flow to connect account.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"port": "Optional loopback port (default 8085)"},
        handler=_h_auth_login,
        confirm_message="Connect Google Workspace Account",
    ),
    ToolDefinition(
        name="google_auth_logout",
        description="Log out and delete encrypted Google Workspace tokens.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={},
        handler=_h_auth_logout,
    ),
    ToolDefinition(
        name="google_gmail_list",
        description="List messages in Gmail matching an optional query.",
        level=PermissionLevel.L0_READ,
        parameters={"query": "Optional query like 'is:unread'", "max_results": "Limit (default 10)"},
        handler=_h_gmail_list,
    ),
    ToolDefinition(
        name="google_gmail_read",
        description="Read the full body and headers of a Gmail message.",
        level=PermissionLevel.L0_READ,
        parameters={"id": "Message ID"},
        handler=_h_gmail_read,
    ),
    ToolDefinition(
        name="google_gmail_send",
        description="Send an email from authorized Gmail account.",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={"to": "Recipient email", "subject": "Email subject", "body": "Body content"},
        handler=_h_gmail_send,
        confirm_message="Send email via Gmail",
    ),
    ToolDefinition(
        name="google_drive_list",
        description="List files and folders in Google Drive.",
        level=PermissionLevel.L0_READ,
        parameters={"query": "Optional query string", "limit": "Max files (default 20)"},
        handler=_h_drive_list,
    ),
    ToolDefinition(
        name="google_drive_search",
        description="Search Google Drive by file name.",
        level=PermissionLevel.L0_READ,
        parameters={"name": "File name substring"},
        handler=_h_drive_search,
    ),
    ToolDefinition(
        name="google_docs_read",
        description="Read plain text content from a Google Doc.",
        level=PermissionLevel.L0_READ,
        parameters={"document_id": "Document ID"},
        handler=_h_docs_read,
    ),
    ToolDefinition(
        name="google_docs_create",
        description="Create a new Google Doc.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"title": "Document title"},
        handler=_h_docs_create,
        confirm_message="Create new Google Doc",
    ),
    ToolDefinition(
        name="google_sheets_read",
        description="Read tabular values from a Google Spreadsheet range.",
        level=PermissionLevel.L0_READ,
        parameters={"spreadsheet_id": "Spreadsheet ID", "range": "Cell range (e.g. 'Sheet1!A1:D10')"},
        handler=_h_sheets_read,
    ),
    ToolDefinition(
        name="google_sheets_write",
        description="Write cell values into a Google Spreadsheet.",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={"spreadsheet_id": "Spreadsheet ID", "range": "Range name", "values": "2D array of values"},
        handler=_h_sheets_write,
        confirm_message="Update Google Spreadsheet data",
    ),
    ToolDefinition(
        name="google_calendar_events",
        description="List upcoming Google Calendar events.",
        level=PermissionLevel.L0_READ,
        parameters={"limit": "Max events to list (default 10)"},
        handler=_h_calendar_events,
    ),
    ToolDefinition(
        name="google_calendar_create",
        description="Create a scheduled event on Google Calendar.",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={"summary": "Event title", "start": "Start time ISO", "end": "End time ISO", "description": "Optional notes"},
        handler=_h_calendar_create,
        confirm_message="Schedule Google Calendar event",
    ),
    ToolDefinition(
        name="google_tasks_list",
        description="List active tasks from Google Tasks.",
        level=PermissionLevel.L0_READ,
        parameters={"limit": "Max tasks to list (default 20)"},
        handler=_h_tasks_list,
    ),
    ToolDefinition(
        name="google_tasks_create",
        description="Create a new task in Google Tasks.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"title": "Task title", "notes": "Optional notes", "due": "Optional due ISO"},
        handler=_h_tasks_create,
        confirm_message="Create Google Task",
    ),
    ToolDefinition(
        name="google_contacts_list",
        description="List user contacts from Google People API.",
        level=PermissionLevel.L0_READ,
        parameters={"limit": "Max contacts (default 25)"},
        handler=_h_contacts_list,
    ),
]


def register_google_tools(reg: Any) -> None:
    for tool in GOOGLE_TOOLS:
        reg.register(tool)

"""Phone calls via the official Twilio REST API (no extra dependency).

ROXI dials a real phone number and speaks a message (text-to-speech).
Trial Twilio accounts are FREE and can call your own verified mobile number —
perfect for "call me when this task is done".

Config (all in .env, never in code):
- TWILIO_ACCOUNT_SID / TWILIO_AUTH_TOKEN — from twilio.com/console
- TWILIO_FROM_NUMBER — the number Twilio gives you
- MY_PHONE_NUMBER — YOUR mobile in +countrycode format (default call target)
- PHONE_AUTO_APPROVE — true = skip the confirmation prompt (your trusted rule;
  you own the phone bill, so default is false = always ask first)

Tools (interactive CLI):
- phone_status (L0) — check credentials/account without placing a call
- phone_call    (L2) — dial + speak. Confirms first, unless PHONE_AUTO_APPROVE.

"Call me when done" flow: tell ROXI, e.g. "compile the report and call me when
done". The model finishes the work, then uses phone_call. In the CLI it asks
Approve? first (unless you enabled PHONE_AUTO_APPROVE=true).
"""
from __future__ import annotations

import os
import xml.sax.saxutils as sax
from typing import Any

import requests

from app.core.logger import get_logger
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolDefinition

log = get_logger("integrations.phone")

API_BASE = "https://api.twilio.com/2010-04-01"
TIMEOUT = 30
MAX_SAY_CHARS = 500


class PhoneError(RuntimeError):
    pass


def _cfg() -> dict[str, str]:
    return {
        "sid": os.getenv("TWILIO_ACCOUNT_SID", "").strip(),
        "token": os.getenv("TWILIO_AUTH_TOKEN", "").strip(),
        "from_number": os.getenv("TWILIO_FROM_NUMBER", "").strip(),
        "my_number": os.getenv("MY_PHONE_NUMBER", "").strip(),
    }


def auto_approve_enabled() -> bool:
    return os.getenv("PHONE_AUTO_APPROVE", "false").lower() == "true"


def _valid_number(n: str) -> bool:
    n = n.strip()
    return n.startswith("+") and n[1:].isdigit() and 8 <= len(n) <= 16


class PhoneClient:
    def __init__(self, sid: str | None = None, token: str | None = None,
                 from_number: str | None = None):
        c = _cfg()
        self.sid = (sid if sid is not None else c["sid"]).strip()
        self._token = (token if token is not None else c["token"]).strip()
        self.from_number = (from_number if from_number is not None else c["from_number"]).strip()
        if not self.sid or not self._token:
            raise PhoneError(
                "Twilio is not configured. Create a free trial at twilio.com/try-twilio, "
                "then set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and TWILIO_FROM_NUMBER in .env.")
        if not _valid_number(self.from_number):
            raise PhoneError("TWILIO_FROM_NUMBER is missing/invalid — use +countrycode format.")

    def status(self) -> dict[str, str]:
        try:
            r = requests.get(f"{API_BASE}/Accounts/{self.sid}.json",
                             auth=(self.sid, self._token), timeout=TIMEOUT)
            r.raise_for_status()
            d = r.json()
        except Exception as e:
            log.error("Twilio account check failed")
            raise PhoneError(f"Twilio account check failed: {e}")
        return {"friendly_name": str(d.get("friendly_name", "")),
                "status": str(d.get("status", "")),
                "type": str(d.get("type", ""))}

    def call(self, message: str, to: str | None = None) -> dict[str, str]:
        c = _cfg()
        dest = (to or c["my_number"]).strip()
        if not _valid_number(dest):
            raise PhoneError(
                "No valid destination number. Set MY_PHONE_NUMBER in .env "
                "(your mobile, e.g. +91...) or pass an explicit number.")
        text = (message or "").strip()
        if not text:
            raise PhoneError("Refusing to place an empty call.")
        if len(text) > MAX_SAY_CHARS:
            text = text[:MAX_SAY_CHARS - 1] + "…"
        twiml = f"<Response><Say voice=\"alice\">{sax.escape(text)}</Say></Response>"
        try:
            r = requests.post(f"{API_BASE}/Accounts/{self.sid}/Calls.json",
                              auth=(self.sid, self._token),
                              data={"To": dest, "From": self.from_number, "Twiml": twiml},
                              timeout=TIMEOUT)
            r.raise_for_status()
            d = r.json()
        except Exception as e:
            log.error("Twilio call failed")
            raise PhoneError(f"Call failed: {e}")
        log.info("Call placed to %s sid=%s", dest[:6] + "***", d.get("sid"))
        return {"to": dest[:6] + "***", "sid": str(d.get("sid", "")),
                "status": str(d.get("status", ""))}


def _client_or_error() -> PhoneClient | str:
    try:
        return PhoneClient()
    except PhoneError as e:
        return str(e)


def _h_status(args: dict[str, Any]) -> str:
    c = _client_or_error()
    if isinstance(c, str):
        return f"Phone calls not configured: {c}"
    try:
        s = c.status()
        return (f"Twilio ready: account '{s['friendly_name']}' ({s['type']}, {s['status']}). "
                "No call was placed.")
    except PhoneError as e:
        return f"ERROR: {e}"


def _h_call(args: dict[str, Any]) -> str:
    c = _client_or_error()
    if isinstance(c, str):
        return f"Phone calls not configured: {c}"
    to_raw = str(args.get("to", "") or "").strip()
    try:
        res = c.call(str(args.get("message", "")), to_raw or None)
        return (f"OK: calling {res['to']} now (Twilio sid {res['sid']}, status {res['status']}). "
                "Your phone should ring within seconds.")
    except PhoneError as e:
        return f"ERROR: {e}"


PHONE_TOOLS = [
    ToolDefinition(name="phone_status", description="Check Twilio setup. Places NO call.",
                   level=PermissionLevel.L0_READ, parameters={},
                   handler=_h_status),
    ToolDefinition(name="phone_call",
                   description=("Call a phone number and speak a message aloud (Twilio voice). "
                                "Use when the user asks to be called, e.g. 'call me when done'. "
                                "Args: message (spoken text), to (optional number, defaults to MY_PHONE_NUMBER)."),
                   level=PermissionLevel.L2_CONSEQUENTIAL,
                   parameters={"message": "text to speak", "to": "optional +countrycode number"},
                   handler=_h_call, confirm_message="Place a real phone call"),
]


def register_phone_tools(reg) -> None:
    for t in PHONE_TOOLS:
        reg.register(t)

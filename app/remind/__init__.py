"""Reminders — natural-language parse + JSON persistence + restore.

Understands: 'in 10 minutes', 'at 8 PM', 'tomorrow at 7 AM',
'on 10 Oct at 5 PM', 'every day at 7 AM', 'every Monday (at 8 AM)'.
Timezone Asia/Kolkata default (TIMEZONE env). Survives restarts: stored in
data/reminders.json, restored on boot. Laptop sleep may delay firing —
stated honestly, never faked.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("remind")

STORE = PROJECT_ROOT / "data" / "reminders.json"
WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
            "friday": 4, "saturday": 5, "sunday": 6}
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
          "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}


def tz() -> ZoneInfo:
    try:
        return ZoneInfo(os.getenv("TIMEZONE", "Asia/Kolkata"))
    except Exception:
        return ZoneInfo("Asia/Kolkata")


def now() -> datetime:
    return datetime.now(tz())


def fmt_time() -> str:
    return now().strftime("%I:%M %p IST, %d %b %Y")


@dataclass
class Reminder:
    id: int
    chat_id: str
    text: str
    run_at: str  # ISO
    repeat: str = "once"  # once | daily | weekly:0-6

    def when(self) -> datetime:
        return datetime.fromisoformat(self.run_at)


def _parse_time_of_day(s: str, base: datetime) -> datetime | None:
    m = re.search(r"at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", s)
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower()
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    return base.replace(hour=h, minute=mi, second=0, microsecond=0)


def parse_reminder(text: str, at: datetime | None = None) -> dict:
    """Returns {ok, run_at, repeat, label} or {ok False, error}."""
    t = (text or "").lower()
    base = at or now()
    label = re.sub(r"^\s*(please\s+)?remind me\s+(to\s+)?", "", text or "",
                   flags=re.IGNORECASE).strip()[:200] or "Reminder"

    m = re.search(r"in\s+(\d+)\s*(minute|hour|min|hr)", t)
    if m:
        n = int(m.group(1)) * (60 if "hour" in m.group(2) or "hr" in m.group(2) else 1)
        return {"ok": True, "run_at": base + timedelta(minutes=n), "repeat": "once", "label": label}

    m = re.search(r"every\s+(day|daily)", t)
    if m:
        run = _parse_time_of_day(t, base) or base.replace(hour=7, minute=0, second=0, microsecond=0)
        if run <= base:
            run += timedelta(days=1)
        return {"ok": True, "run_at": run, "repeat": "daily", "label": label}

    m = re.search(r"every\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)", t)
    if m:
        run = _parse_time_of_day(t, base) or base.replace(hour=8, minute=0, second=0, microsecond=0)
        want = WEEKDAYS[m.group(1)]
        days = (want - base.weekday()) % 7
        run = (run + timedelta(days=days))
        if run <= base:
            run += timedelta(days=7)
        return {"ok": True, "run_at": run, "repeat": f"weekly:{want}", "label": label}

    day = base
    if "tomorrow" in t:
        day = base + timedelta(days=1)
    else:
        m = re.search(r"on\s+(\d{1,2})\s+([a-z]{3,9})", t)
        if m and m.group(2)[:3] in MONTHS:
            y = base.year if MONTHS[m.group(2)[:3]] >= base.month else base.year + 1
            day = base.replace(year=y, month=MONTHS[m.group(2)[:3]], day=int(m.group(1)))
    run = _parse_time_of_day(t, day)
    if run:
        if run <= base:
            run += timedelta(days=1)
        return {"ok": True, "run_at": run, "repeat": "once", "label": label}
    return {"ok": False, "error": ("Samajh nahi aaya. Try: 'remind me in 10 minutes', "
                                   "'at 8 PM', 'tomorrow at 7 AM', 'every day at 7 AM'.")}


class ReminderStore:
    def __init__(self, path: Path = STORE):
        self.path = path
        self.items: list[Reminder] = []
        self._next = 1
        self.load()

    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.items = [Reminder(**d) for d in data.get("items", [])]
            self._next = data.get("next", len(self.items) + 1)
            log.info("Restored %d reminders", len(self.items))
        except Exception:
            self.items = []

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"next": self._next,
                                         "items": [asdict(r) for r in self.items]}, indent=2))

    def add(self, chat_id: str, text: str, run_at: datetime, repeat: str = "once") -> Reminder:
        r = Reminder(id=self._next, chat_id=str(chat_id), text=text,
                     run_at=run_at.isoformat(), repeat=repeat)
        self._next += 1
        self.items.append(r)
        self.save()
        log.info("Reminder #%d at %s repeat=%s", r.id, r.run_at, repeat)
        return r

    def remove(self, rid: int, chat_id: str = "") -> bool:
        before = len(self.items)
        self.items = [r for r in self.items
                      if not (r.id == rid and (not chat_id or r.chat_id == str(chat_id)))]
        if len(self.items) < before:
            self.save()
            return True
        return False

    def for_chat(self, chat_id: str) -> list[Reminder]:
        return sorted([r for r in self.items if r.chat_id == str(chat_id)],
                      key=lambda r: r.run_at)

    def due(self, at: datetime | None = None) -> list[Reminder]:
        at = at or now()
        return [r for r in self.items if r.when() <= at]

    def fired(self, r: Reminder) -> None:
        if r.repeat == "daily":
            r.run_at = (r.when() + timedelta(days=1)).isoformat()
        elif r.repeat.startswith("weekly:"):
            r.run_at = (r.when() + timedelta(days=7)).isoformat()
        else:
            self.items = [x for x in self.items if x.id != r.id]
        self.save()

"""Reminders (parse/store/restore) + roles — deterministic, no network."""
from datetime import datetime

import app.remind as R
import app.security.roles as roles
from app.security.roles import Role


def _at(y=2026, mo=10, d=6, h=12):
    from zoneinfo import ZoneInfo
    return datetime(y, mo, d, h, 0, tzinfo=ZoneInfo("Asia/Kolkata"))


def test_parse_relative():
    r = R.parse_reminder("remind me in 10 minutes", at=_at())
    assert r["ok"] and (r["run_at"] - _at()).total_seconds() == 600
    r = R.parse_reminder("remind me in 2 hours", at=_at())
    assert r["ok"] and (r["run_at"] - _at()).total_seconds() == 7200


def test_parse_absolute_and_daily():
    r = R.parse_reminder("remind me at 8 PM", at=_at())
    assert r["ok"] and r["run_at"].hour == 20
    r = R.parse_reminder("remind me tomorrow at 7 AM", at=_at())
    assert r["ok"] and r["run_at"].day == 7 and r["run_at"].hour == 7
    r = R.parse_reminder("remind me every day at 7 AM", at=_at())
    assert r["ok"] and r["repeat"] == "daily"
    r = R.parse_reminder("remind me every Monday", at=_at())
    assert r["ok"] and r["repeat"] == "weekly:0" and r["run_at"].weekday() == 0
    r = R.parse_reminder("remind me on 10 Oct at 5 PM", at=_at())
    assert r["ok"] and (r["run_at"].month, r["run_at"].day, r["run_at"].hour) == (10, 10, 17)


def test_parse_garbage():
    assert R.parse_reminder("remind me someday maybe", at=_at())["ok"] is False


def test_store_persist_and_fire(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "STORE", tmp_path / "r.json")
    s = R.ReminderStore()
    r = s.add("c1", "take medicine", _at(h=13), "once")
    assert len(s.for_chat("c1")) == 1 and not s.due(_at(h=12))
    assert len(s.due(_at(h=14))) == 1
    s.fired(r)  # once → deleted
    assert s.for_chat("c1") == []
    d = s.add("c1", "class", _at(h=13), "daily")
    s.fired(d)
    assert s.for_chat("c1")[0].when().day == 7  # rescheduled
    s2 = R.ReminderStore()  # restore from disk
    s2.load()
    assert len(s2.for_chat("c1")) == 1
    assert s.remove(d.id, "c1") is True


def test_roles(monkeypatch, tmp_path):
    monkeypatch.setattr(roles, "BINDING", tmp_path / "bind.json")
    monkeypatch.setenv("OWNER_TELEGRAM_ID", "")
    monkeypatch.setenv("AUTHORIZED_USER_IDS", "777")
    monkeypatch.setenv("TELEGRAM_OWNER_USERNAME", "@BxHojrOaq")
    # first sighting by username binds numeric ID
    assert roles.resolve_role("12345", "BxHojrOaq") == Role.OWNER
    # afterwards ID enforced (username alone insufficient)
    assert roles.resolve_role("12345", "anyone") == Role.OWNER
    assert roles.resolve_role("99999", "BxHojrOaq") == Role.NORMAL
    assert roles.resolve_role("777", "x") == Role.AUTHORIZED
    assert roles.can_upload(Role.AUTHORIZED) and not roles.can_upload(Role.NORMAL)
    assert roles.can_dangerous(Role.OWNER) and not roles.can_dangerous(Role.AUTHORIZED)

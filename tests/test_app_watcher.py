"""Tests for Windows Active Application Awareness Watcher."""
from __future__ import annotations

from app.computer.watcher import ForegroundAppWatcher, classify_app, is_roxi_window


def test_app_classification_categories():
    assert classify_app("Code.exe", "bot.js - Visual Studio Code") == "coding"
    assert classify_app("chrome.exe", "Google Search") == "browser"
    assert classify_app("chrome.exe", "Thermodynamics_Notes.pdf - Chrome") == "study_docs"
    assert classify_app("acad.exe", "AutoCAD 2025") == "engineering"
    assert classify_app("MATLAB.exe", "MATLAB R2024b") == "engineering"
    assert classify_app("AcroRd32.exe", "GATE_ME.pdf") == "study_docs"
    assert classify_app("WindowsTerminal.exe", "PowerShell") == "terminal"
    assert classify_app("explorer.exe", "Downloads") == "files"


def test_self_window_exclusion_and_change_detection():
    watcher = ForegroundAppWatcher()

    seq = [
        {"hwnd": 1001, "pid": 500, "process_name": "Code.exe", "title": "main.py - VS Code", "rect": {"left": 0, "top": 0, "right": 800, "bottom": 600}},
        # Identical second poll -> changed=False
        {"hwnd": 1001, "pid": 500, "process_name": "Code.exe", "title": "main.py - VS Code", "rect": {"left": 0, "top": 0, "right": 800, "bottom": 600}},
        # User clicks ROXI notch -> target MUST stay Code.exe, changed=False!
        {"hwnd": 2002, "pid": 600, "process_name": "roxi.exe", "title": "ROXI", "rect": {"left": 400, "top": 0, "right": 700, "bottom": 300}},
        # User switches to Chrome -> target updates cleanly, changed=True!
        {"hwnd": 3003, "pid": 700, "process_name": "chrome.exe", "title": "YouTube - Chrome", "rect": {"left": 0, "top": 0, "right": 1200, "bottom": 900}},
    ]
    idx = {"i": 0}

    def fake_read():
        item = seq[idx["i"]]
        idx["i"] = min(idx["i"] + 1, len(seq) - 1)
        return item

    watcher.read_foreground_raw = fake_read

    ctx1, changed1 = watcher.poll_once()
    assert changed1 is True
    assert ctx1["process_name"] == "Code.exe"
    assert ctx1["category"] == "coding"
    assert ctx1["suggested_agent"] == "jarvis_dev"

    ctx2, changed2 = watcher.poll_once()
    assert changed2 is False

    ctx3, changed3 = watcher.poll_once()
    assert changed3 is False
    assert ctx3["current"]["is_self"] is True
    assert ctx3["target"]["process_name"] == "Code.exe"  # Target preserved!

    ctx4, changed4 = watcher.poll_once()
    assert changed4 is True
    assert ctx4["target"]["process_name"] == "chrome.exe"
    assert ctx4["category"] == "browser"
    assert is_roxi_window("roxi.exe", "ROXI") is True

"""Tests for ROXI Browser Automation Engine (Engine, Actions, Markdown extraction, Security)."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.browser.actions import (
    _html_to_markdown,
    _validate_url,
    click_element,
    close_session,
    download_file,
    extract_content,
    navigate_to,
    take_screenshot,
    type_into_element,
)
from app.browser.engine import BrowserEngine, get_browser
from app.browser import BROWSER_TOOLS, register_browser_tools
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolRegistry


# ==============================================================================
# URL Validation & Security Tests
# ==============================================================================

def test_validate_url_success():
    assert _validate_url("https://example.com") == "https://example.com"
    assert _validate_url("http://localhost:8080") == "http://localhost:8080"
    assert _validate_url("google.com") == "https://google.com"


def test_validate_url_forbidden_schemes():
    with pytest.raises(ValueError):
        _validate_url("file:///C:/Windows/System32")

    with pytest.raises(ValueError):
        _validate_url("javascript:alert(1)")


# ==============================================================================
# HTML to Markdown Conversion Tests
# ==============================================================================

def test_html_to_markdown_clean():
    html = """
    <html>
      <head><script>alert('bad');</script><style>body { color: red; }</style></head>
      <body>
        <nav><a href="/home">Home</a></nav>
        <h1>Welcome to ROXI</h1>
        <p>This is an <b>autonomous</b> personal AI operating system.</p>
        <ul>
          <li>Screen control</li>
          <li>Browser automation</li>
        </ul>
        <a href="https://roxi.ai">Official Site</a>
        <footer>Footer noise</footer>
      </body>
    </html>
    """
    md = _html_to_markdown(html)
    assert "# Welcome to ROXI" in md
    assert "autonomous" in md
    assert "- Screen control" in md
    assert "- Browser automation" in md
    assert "[Official Site](https://roxi.ai)" in md
    # Stripped items
    assert "alert('bad')" not in md
    assert "color: red" not in md
    assert "Footer noise" not in md


def test_html_to_markdown_truncation():
    long_html = "<p>" + ("A" * 2000) + "</p>"
    md = _html_to_markdown(long_html, max_length=500)
    assert len(md) < 650
    assert "Content truncated" in md


# ==============================================================================
# Engine Lifecycle Tests
# ==============================================================================

def test_browser_engine_singleton():
    e1 = get_browser()
    e2 = get_browser()
    assert e1 is e2


def test_browser_engine_mock_execute():
    engine = BrowserEngine()
    engine._running = True
    engine._thread = MagicMock(is_alive=lambda: True)

    def sample_task(page, context, val):
        return f"result_{val}"

    # Mock queue execute
    with patch.object(engine, "_cmd_queue") as mock_q:
        def fake_put(item):
            fn, args, kwargs, holder, evt = item
            holder["result"] = fn(None, None, *args, **kwargs)
            evt.set()

        mock_q.put.side_effect = fake_put
        res = engine.execute(sample_task, 42)
        assert res == "result_42"


# ==============================================================================
# High-Level Actions Tests
# ==============================================================================

def test_navigate_to_mocked():
    mock_engine = MagicMock()
    mock_engine.execute.return_value = {
        "status": "SUCCESS",
        "url": "https://example.com",
        "title": "Example Domain",
        "http_status": 200,
        "message": "Navigated to https://example.com ('Example Domain')",
    }
    with patch("app.browser.actions.get_browser", return_value=mock_engine):
        res = navigate_to("https://example.com")
        assert res["status"] == "SUCCESS"
        assert res["url"] == "https://example.com"


def test_extract_content_mocked():
    mock_engine = MagicMock()
    mock_engine.execute.return_value = {
        "status": "SUCCESS",
        "url": "https://example.com",
        "title": "Example Domain",
        "content": "# Example Domain\n\nThis domain is for use in illustrative examples.",
        "length": 65,
    }
    with patch("app.browser.actions.get_browser", return_value=mock_engine):
        res = extract_content()
        assert res["status"] == "SUCCESS"
        assert "Example Domain" in res["content"]


def test_click_and_type_mocked():
    mock_engine = MagicMock()
    mock_engine.execute.return_value = {"status": "SUCCESS", "message": "done"}
    with patch("app.browser.actions.get_browser", return_value=mock_engine):
        res_c = click_element("#submit-btn")
        assert res_c["status"] == "SUCCESS"

        res_t = type_into_element("#search-box", "ROXI documentation")
        assert res_t["status"] == "SUCCESS"


def test_type_credential_refusal():
    res = type_into_element("#pwd-box", "secret_password_123")
    assert res["status"] == "REFUSED"
    assert "credential" in res["message"].lower()


def test_take_screenshot_mocked(tmp_path):
    target = tmp_path / "browser_shot.png"
    mock_engine = MagicMock()
    mock_engine.execute.return_value = {
        "status": "SUCCESS",
        "path": str(target),
        "url": "https://example.com",
        "message": "saved",
    }
    with patch("app.browser.actions.get_browser", return_value=mock_engine):
        res = take_screenshot(output_path=target)
        assert res["status"] == "SUCCESS"
        assert res["path"] == str(target)


def test_download_file_mocked(tmp_path):
    dest = tmp_path / "doc.pdf"
    mock_engine = MagicMock()
    mock_engine.execute.return_value = {
        "status": "SUCCESS",
        "path": str(dest),
        "filename": "doc.pdf",
        "message": "downloaded",
    }
    with patch("app.browser.actions.get_browser", return_value=mock_engine):
        res = download_file("https://example.com/doc.pdf", output_path=dest)
        assert res["status"] == "SUCCESS"
        assert res["filename"] == "doc.pdf"


def test_close_session():
    mock_engine = MagicMock()
    with patch("app.browser.actions.get_browser", return_value=mock_engine):
        res = close_session()
        assert res["status"] == "SUCCESS"
        mock_engine.stop.assert_called_once()


# ==============================================================================
# Tool Registry Tests
# ==============================================================================

def test_browser_tools_registration():
    reg = ToolRegistry()
    register_browser_tools(reg)

    names = {t.name for t in BROWSER_TOOLS}
    assert "browser_navigate" in names
    assert "browser_extract" in names
    assert "browser_click" in names
    assert "browser_type" in names
    assert "browser_screenshot" in names
    assert "browser_download" in names
    assert "browser_close" in names
    # Aliases
    assert "browser_goto" in names
    assert "browser_snapshot" in names

    # Verify tool execution via registry with mocked navigate
    t_nav = reg.get("browser_navigate")
    assert t_nav.level == PermissionLevel.L1_LOW_RISK

    with patch("app.browser.actions.navigate_to") as mock_nav:
        mock_nav.return_value = {"status": "SUCCESS", "url": "https://example.com"}
        out = t_nav.handler({"url": "https://example.com"})
        data = json.loads(out)
        assert data["status"] == "SUCCESS"

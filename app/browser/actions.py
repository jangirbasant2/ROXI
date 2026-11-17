"""High-level browser actions for ROXI Web Automation.
Provides navigation, markdown conversion, clicking, form handling, and downloads.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from app.browser.engine import DOWNLOADS_DIR, SCREENSHOTS_DIR, get_browser
from app.core.logger import get_logger

log = get_logger("browser.actions")

FORBIDDEN_SCHEMES = {"file", "javascript", "data"}
SENSITIVE_KEYWORDS = {"password", "passwd", "otp", "mfa", "pin", "captcha", "cvv"}


def _validate_url(url: str) -> str:
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme and parsed.scheme.lower() in FORBIDDEN_SCHEMES:
        raise ValueError(f"Forbidden URL scheme: {parsed.scheme}")

    if not cleaned.startswith(("http://", "https://")):
        cleaned = "https://" + cleaned
        parsed = urlparse(cleaned)

    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError(f"Invalid URL scheme: {parsed.scheme}")

    return cleaned


def _html_to_markdown(html_content: str, max_length: int = 10000) -> str:
    """Convert HTML string to clean markdown, stripping scripts, styles, and chrome."""
    soup = BeautifulSoup(html_content, "html.parser")

    # Remove unwanted tags
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg", "iframe"]):
        tag.decompose()

    # Format headings
    for h in range(1, 7):
        for tag in soup.find_all(f"h{h}"):
            text = tag.get_text().strip()
            if text:
                tag.replace_with(f"\n\n{'#' * h} {text}\n")

    # Format links
    for a in soup.find_all("a", href=True):
        text = a.get_text().strip()
        href = a["href"]
        if text and href and not href.startswith("#"):
            a.replace_with(f"[{text}]({href})")

    # Format lists
    for li in soup.find_all("li"):
        text = li.get_text().strip()
        if text:
            li.replace_with(f"\n- {text}")

    # Format paragraphs
    for p in soup.find_all("p"):
        text = p.get_text().strip()
        if text:
            p.replace_with(f"\n\n{text}\n")

    text = soup.get_text()
    # Normalize excessive newlines and whitespace
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    if len(text) > max_length:
        text = text[:max_length] + f"\n\n... [Content truncated at {max_length} characters]"
    return text


def navigate_to(url: str, timeout_ms: int = 30000) -> dict[str, Any]:
    """Navigate to a URL and wait for domcontentloaded."""
    clean_url = _validate_url(url)
    engine = get_browser()

    def _worker(page: Any, context: Any) -> dict[str, Any]:
        response = page.goto(clean_url, timeout=timeout_ms, wait_until="domcontentloaded")
        page.wait_for_timeout(1000)
        status = response.status if response else 200
        title = page.title()
        current_url = page.url
        return {
            "status": "SUCCESS",
            "url": current_url,
            "title": title,
            "http_status": status,
            "message": f"Navigated to {current_url} ({title!r})",
        }

    return engine.execute(_worker)


def extract_content(selector: str | None = None, as_markdown: bool = True, max_chars: int = 10000) -> dict[str, Any]:
    """Extract page content as markdown or raw text."""
    engine = get_browser()

    def _worker(page: Any, context: Any) -> dict[str, Any]:
        current_url = page.url
        title = page.title()
        if selector:
            element = page.query_selector(selector)
            if not element:
                return {"status": "ERROR", "message": f"Element not found for selector: {selector}"}
            html = element.inner_html()
        else:
            html = page.content()

        if as_markdown:
            content = _html_to_markdown(html, max_length=max_chars)
        else:
            content = page.inner_text("body")[:max_chars]

        return {
            "status": "SUCCESS",
            "url": current_url,
            "title": title,
            "content": content,
            "length": len(content),
        }

    return engine.execute(_worker)


def click_element(selector: str, timeout_ms: int = 5000) -> dict[str, Any]:
    """Click an element identified by CSS selector or text."""
    engine = get_browser()

    def _worker(page: Any, context: Any) -> dict[str, Any]:
        # Support text= selector format or css
        page.wait_for_selector(selector, timeout=timeout_ms)
        page.click(selector, timeout=timeout_ms)
        page.wait_for_timeout(500)
        return {
            "status": "SUCCESS",
            "selector": selector,
            "current_url": page.url,
            "title": page.title(),
            "message": f"Clicked element matching '{selector}'",
        }

    return engine.execute(_worker)


def type_into_element(selector: str, text: str, clear_first: bool = True) -> dict[str, Any]:
    """Fill text into an input field with safety checks."""
    if not text:
        return {"status": "ERROR", "message": "Text to type cannot be empty"}

    lowered = text.lower()
    if any(k in lowered for k in SENSITIVE_KEYWORDS):
        return {"status": "REFUSED", "message": "Refused typing sensitive credentials/passwords into browser form"}

    engine = get_browser()

    def _worker(page: Any, context: Any) -> dict[str, Any]:
        page.wait_for_selector(selector, timeout=5000)
        if clear_first:
            page.fill(selector, "")
        page.type(selector, text, delay=20)
        return {
            "status": "SUCCESS",
            "selector": selector,
            "typed_length": len(text),
            "message": f"Typed text into '{selector}'",
        }

    return engine.execute(_worker)


def take_screenshot(output_path: str | Path | None = None, full_page: bool = False) -> dict[str, Any]:
    """Capture page screenshot."""
    engine = get_browser()

    if output_path is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        target_path = SCREENSHOTS_DIR / f"browser_{ts}.png"
    else:
        target_path = Path(output_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)

    def _worker(page: Any, context: Any) -> dict[str, Any]:
        page.screenshot(path=str(target_path), full_page=full_page)
        return {
            "status": "SUCCESS",
            "path": str(target_path),
            "url": page.url,
            "message": f"Screenshot saved to {target_path}",
        }

    return engine.execute(_worker)


def download_file(url: str, output_path: str | Path | None = None) -> dict[str, Any]:
    """Trigger a file download and save to the downloads directory."""
    clean_url = _validate_url(url)
    engine = get_browser()

    def _worker(page: Any, context: Any) -> dict[str, Any]:
        with page.expect_download(timeout=30000) as download_info:
            page.goto(clean_url)
        download = download_info.value
        dest = Path(output_path) if output_path else DOWNLOADS_DIR / download.suggested_filename
        dest.parent.mkdir(parents=True, exist_ok=True)
        download.save_as(str(dest))
        return {
            "status": "SUCCESS",
            "path": str(dest),
            "filename": download.suggested_filename,
            "message": f"File downloaded to {dest}",
        }

    return engine.execute(_worker)


def close_session() -> dict[str, Any]:
    """Close browser session."""
    engine = get_browser()
    engine.stop()
    return {"status": "SUCCESS", "message": "Browser session closed"}

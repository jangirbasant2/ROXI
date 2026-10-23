"""Link opener — fetches shared URLs as readable text for the model.

When a chat message contains http(s) links, the listener downloads each page
(max 2 per message, 15s timeout) and attaches "[Linked page]" context so ROXI
can discuss what's actually in the link.

Honest limits: JS-rendered pages (e.g. chatgpt.com/share links need a logged-in
browser session) can't be read by a plain downloader. In that case the model is
told exactly that instead of hallucinating content.
"""
from __future__ import annotations

import re
from html import unescape

import requests

from app.core.logger import get_logger

log = get_logger("integrations.linkfetch")

URL_RE = re.compile(r"https?://[^\s<>\]\)\"']+")
MAX_LINKS = 2
MAX_CHARS = 6000
TIMEOUT = 15
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ROXI/1.0"}


def extract_urls(text: str) -> list[str]:
    seen: list[str] = []
    for m in URL_RE.finditer(text or ""):
        url = m.group(0).rstrip(".,;:!?\"')")
        if url not in seen:
            seen.append(url)
    return seen[:MAX_LINKS]


def _html_to_text(html: str) -> tuple[str, str]:
    title = ""
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    if m:
        title = unescape(re.sub(r"\s+", " ", m.group(1))).strip()[:300]
    # drop scripts/styles/nav, then strip tags
    cleaned = re.sub(r"(?is)<(script|style|nav|footer|header|noscript)[^>]*>.*?</\1>", " ", html)
    cleaned = re.sub(r"(?s)<[^>]+>", " ", cleaned)
    text = unescape(re.sub(r"\s+", " ", cleaned)).strip()
    return title, text


def _browser_text(url: str) -> str:
    """Playwright render fallback for JS pages. Honest error if unavailable."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        raise RuntimeError("Playwright not installed (pip install playwright).")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(url, timeout=30000, wait_until="domcontentloaded")
            page.wait_for_timeout(3000)
            title = page.title()
            text = (page.inner_text("body") or "").strip()
        finally:
            browser.close()
    text = re.sub(r"\s+", " ", text)
    if len(text) < 100:
        raise RuntimeError("page still empty after browser render (login/paywall likely)")
    return title, text


def fetch_url_to_text(url: str) -> str:
    """Returns 'TITLE: ... CONTENT: ...' or an honest failure note."""
    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
    except Exception as e:
        log.warning("Link fetch failed for %s", url[:80])
        return (f"[Linked page {url}: could not be opened ({e}). "
                "If it needs a login, ask the user to paste the text instead.]")
    ctype = r.headers.get("Content-Type", "")
    if "html" not in ctype and ctype:
        return f"[Linked page {url}: not a web page (content: {ctype}). Cannot read it as text.]"
    try:
        html = r.content.decode(r.encoding or "utf-8", errors="replace")
    except Exception:
        html = r.text
    title, text = _html_to_text(html)
    if len(text) < 100:
        # JS-rendered page? Try a real browser before giving up.
        try:
            log.info("Trying browser render for %s", url[:80])
            title, text = _browser_text(url)
        except Exception as e:
            return (f"[Linked page {url} (title: {title or 'unknown'}): needs JavaScript "
                    f"and browser render failed ({e}). If login is required, say so honestly "
                    "and ask the user to paste the important text.]")
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS] + "… [page truncated]"
    log.info("Link fetched: %s chars=%d", url[:80], len(text))
    return f"[Linked page {url} (title: {title or 'unknown'})]\n{text}"


def attach_links(text: str) -> str:
    """Append fetched link content to a chat message. No URLs → unchanged."""
    urls = extract_urls(text)
    if not urls:
        return text
    parts = [text]
    for u in urls:
        parts.append("\n" + fetch_url_to_text(u))
    return "\n".join(parts)

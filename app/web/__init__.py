"""Web research — DuckDuckGo (no key) + page fetch + typed links.

classify_url(): web | pdf | youtube | image | github | drive | chatgpt |
spotify | doc. Router logic: pdf → download+read; youtube/spotify → metadata
only (no DRM/auth bypass, ever); chatgpt → Playwright attempt, auth honesty;
else fetch (+Playwright fallback for JS pages when installed).
"""
from __future__ import annotations

import re
import urllib.parse as up

import requests

from app.core.logger import get_logger

log = get_logger("web.research")

DDG = "https://html.duckduckgo.com/html/"


def classify_url(url: str) -> str:
    u = url.lower()
    if u.endswith(".pdf") or "export=download" in u:
        return "pdf"
    if "youtube.com" in u or "youtu.be" in u:
        return "youtube"
    if re.search(r"\.(png|jpe?g|gif|webp|svg)(\?|$)", u):
        return "image"
    if "github.com" in u:
        return "github"
    if "drive.google.com" in u or "docs.google.com" in u:
        return "drive"
    if "chatgpt.com/share" in u or "chat.openai.com/share" in u:
        return "chatgpt"
    if "open.spotify.com" in u:
        return "spotify"
    return "web"


def web_search(query: str, count: int = 5) -> list[dict[str, str]]:
    """DuckDuckGo HTML search, Wikipedia fallback. Returns [{title, url, snippet}]."""
    out = _search_ddg(query, count)
    if out:
        return out
    log.info("DDG empty/blocked — Wikipedia fallback")
    return _search_wikipedia(query, count)


def _search_ddg(query: str, count: int) -> list[dict[str, str]]:
    try:
        r = requests.post(DDG, data={"q": query}, timeout=20,
                          headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        r.raise_for_status()
    except Exception as e:
        log.warning("Web search failed: %s", e)
        return []
    out = []
    for m in re.finditer(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r.text, re.DOTALL):
        raw, title = m.group(1), re.sub(r"<[^>]+>", "", m.group(2)).strip()
        if raw.startswith("//duckduckgo.com/l/?uddg="):
            raw = up.parse_qs(up.urlparse("https:" + raw).query).get("uddg", [raw])[0]
        out.append({"title": title[:150], "url": raw[:500], "snippet": ""})
        if len(out) >= count:
            break
    log.info("Web search '%s' → %d results", query[:60], len(out))
    return out


def _search_wikipedia(query: str, count: int) -> list[dict[str, str]]:
    """Wikipedia API search — reliable, no key, academic-friendly."""
    import html as _html
    try:
        r = requests.get("https://en.wikipedia.org/w/api.php", params={
            "action": "query", "list": "search", "srsearch": query,
            "format": "json", "srlimit": count}, timeout=20,
            headers={"User-Agent": "ROXI/1.0 (personal assistant; contact: local)"})
        r.raise_for_status()
        hits = (r.json().get("query") or {}).get("search", [])
    except Exception as e:
        log.warning("Wikipedia search failed: %s", e)
        return []
    out = []
    for h in hits[:count]:
        title = h.get("title", "")
        url = "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")
        snip = re.sub(r"<[^>]+>", "", h.get("snippet", "")).strip()
        out.append({"title": f"{title} (Wikipedia)", "url": url, "snippet": _html.unescape(snip)[:200]})
    log.info("Wikipedia search '%s' → %d results", query[:60], len(out))
    return out


def research(query: str, max_pages: int = 3) -> tuple[str, list[str]]:
    """Search + fetch top pages. Returns (combined_text, sources_used)."""
    from app.integrations.linkfetch import fetch_url_to_text
    results = web_search(query)
    texts, sources = [], []
    for r in results[:max_pages]:
        texts.append(f"\n[web: {r['title']} — {r['url']}]\n" + fetch_url_to_text(r["url"])[:4000])
        sources.append(f"{r['title']} — {r['url']}")
    if not texts:
        return "(web research unavailable — continuing from files only)", []
    return "".join(texts), sources

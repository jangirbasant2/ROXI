"""Programmatic visual renderer — text-exact sheets & diagrams (PIL).

Why programmatic: generative models garble formulas/text. For study material,
ACCURACY beats art: headings, bullets, formulas rendered pixel-perfect with
real fonts (Windows Arial + Nirmala UI for Devanagari, auto-probed).
Multi-page when content overflows (never shrink-to-unreadable).
"""
from __future__ import annotations

import re
from pathlib import Path

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("visual.render")

_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\Nirmala.ttf",
    r"C:\Windows\Fonts\mangal.ttf", r"C:\Windows\Fonts\NirmalaB.ttf",
]


def fonts() -> dict[str, str]:
    found = [f for f in _FONT_CANDIDATES if Path(f).is_file()]
    latin = next((f for f in found if "arial" in f.lower()), (found or [""])[0])
    hindi = next((f for f in found if "nirmala" in f.lower() or "mangal" in f.lower()), latin)
    return {"latin": latin, "hindi": hindi}


def _font(size: int, bold: bool = False):
    from PIL import ImageFont
    f = fonts()
    path = f["latin"]
    if bold:
        b = path.replace("arial.ttf", "arialbd.ttf")
        path = b if Path(b).is_file() else path
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def _has_devanagari(s: str) -> bool:
    return any("\u0900" <= c <= "\u097f" for c in s)


def _ffont(size: int, sample: str = "", bold: bool = False):
    from PIL import ImageFont
    if _has_devanagari(sample):
        p = fonts()["hindi"]
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return _font(size, bold)


def _wrap(draw, text: str, font, width: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        trial = (cur + " " + w_).strip()
        if draw.textlength(trial, font=font) <= width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w_
    if cur:
        lines.append(cur)
    return lines or [""]


def parse_notes_to_sections(text: str) -> list[dict]:
    """Markdown-ish notes → [{heading, bullets[]}]. Never empty."""
    sections, cur = [], {"heading": "Notes", "bullets": []}
    for line in (text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        m = re.match(r"^#{1,4}\s+(.*)", s)
        if m:
            if cur["bullets"] or cur["heading"] != "Notes":
                sections.append(cur)
            cur = {"heading": m.group(1)[:80], "bullets": []}
        elif re.match(r"^(\-|\*|\d+[.)])\s+", s):
            cur["bullets"].append(re.sub(r"^(\-|\*|\d+[.)])\s+", "", s)[:220])
        elif len(s) > 200:
            cur["bullets"].append(s[:220])
        else:
            cur["bullets"].append(s[:220])
    if cur["bullets"] or not sections:
        sections.append(cur)
    return sections[:40]


def render_sheet(title: str, sections: list[dict], size: tuple[int, int] = (1240, 1754),
                 style: str = "academic") -> list[Path]:
    """A4-style revision sheets. Returns page paths (same style every page)."""
    from PIL import Image, ImageDraw
    W, H = size
    dark = style in ("dark",)
    bg, ink, accent = ((18, 18, 24), (240, 240, 245), (90, 180, 255)) if dark else (
        (255, 255, 252), (25, 25, 30), (0, 110, 180))
    pages: list[Path] = []
    M, y, idx = 70, 0, 0
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    f_title = _ffont(54, title, True)
    f_head = _ffont(38, "", True)
    d.rectangle([0, 0, W, 150], fill=accent)
    for ln in _wrap(d, title[:90], f_title, W - 2 * M)[:2]:
        d.text((M, 30 + y * 60), ln, font=f_title, fill=(255, 255, 255))
        y += 1
    y = 190
    footer = _font(24)

    def new_page():
        nonlocal img, d, y
        _finish()
        img = Image.new("RGB", (W, H), bg)
        d = ImageDraw.Draw(img)
        y = 60

    def _finish():
        nonlocal idx
        d.text((M, H - 50), f"ROXI • page {idx + 1}", font=footer, fill=(130, 130, 140))
        p = PROJECT_ROOT / "data" / "media" / f"sheet_{idx}_{id(sections) % 99999}.png"
        p.parent.mkdir(parents=True, exist_ok=True)
        img.save(p)
        pages.append(p)
        idx += 1

    for sec in sections:
        head = sec.get("heading", "")[:80]
        lines = _wrap(d, head, f_head, W - 2 * M)
        need = 50 + len(lines) * 48
        if y + need > H - 100:
            new_page()
        d.rectangle([M - 14, y - 8, W - M + 14, y + need - 14], outline=accent, width=3)
        for ln in lines:
            d.text((M, y), ln, font=_ffont(38, ln, True), fill=accent)
            y += 48
        for b in sec.get("bullets", [])[:14]:
            f_b = _ffont(30, b)
            for ln in _wrap(d, "• " + b, f_b, W - 2 * M - 30):
                if y + 44 > H - 100:
                    new_page()
                d.text((M + 20, y), ln, font=_ffont(30, ln), fill=ink)
                y += 44
        y += 26
    _finish()
    for p in pages:  # validate readability: opens + min size
        from PIL import Image as I
        im = I.open(p)
        assert im.size == (W, H), f"bad size {im.size}"
    log.info("Rendered %d sheet pages", len(pages))
    return pages


def render_mindmap(topic: str, branches: list[tuple[str, list[str]]]) -> Path:
    """Radial mind map: center topic + branch bubbles."""
    from PIL import Image, ImageDraw
    W, H = 1280, 960
    img = Image.new("RGB", (W, H), (248, 250, 255))
    d = ImageDraw.Draw(img)
    cx, cy = W // 2, H // 2
    import math
    f_c = _ffont(44, topic, True)
    d.ellipse([cx - 200, cy - 70, cx + 200, cy + 70], fill=(0, 110, 180))
    for ln in _wrap(d, topic[:40], f_c, 360)[:2]:
        d.text((cx - 180, cy - 30), ln, font=f_c, fill="white")
    n = max(len(branches), 1)
    colors = [(200, 60, 60), (40, 140, 70), (200, 130, 20), (110, 70, 200),
              (20, 130, 160), (190, 60, 140)]
    for i, (name, kids) in enumerate(branches[:6]):
        ang = 2 * math.pi * i / n - math.pi / 2
        bx, by = int(cx + 430 * math.cos(ang)), int(cy + 330 * math.sin(ang))
        col = colors[i % len(colors)]
        d.line([cx, cy, bx, by], fill=col, width=6)
        d.ellipse([bx - 170, by - 55, bx + 170, by + 55], fill=col)
        f_b = _ffont(32, name, True)
        d.text((bx - 150, by - 25), name[:22], font=f_b, fill="white")
        f_k = _ffont(24, "")
        for j, k in enumerate(kids[:3]):
            kx = bx - 150 + (j % 2) * 160
            ky = by + 70 + (j // 2) * 32
            d.text((kx, ky), "• " + k[:26], font=f_k, fill=(30, 30, 40))
    out = PROJECT_ROOT / "data" / "media" / "mindmap.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out


def render_flowchart(title: str, steps: list[str]) -> Path:
    """Vertical flowchart: title + boxes + arrows."""
    from PIL import Image, ImageDraw
    W = 1000
    f_t = _ffont(46, title, True)
    f_s = _ffont(32, "")
    tmp = Image.new("RGB", (10, 10))
    dd = ImageDraw.Draw(tmp)
    wrapped = [_wrap(dd, s[:120], f_s, W - 240) for s in steps[:10]]
    H = 220 + sum(90 + len(wl) * 44 for wl in wrapped) + 80
    img = Image.new("RGB", (W, H), (255, 255, 252))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 140], fill=(0, 110, 180))
    d.text((60, 40), title[:50], font=f_t, fill="white")
    y = 190
    for i, wl in enumerate(wrapped):
        top = y
        h = len(wl) * 44 + 30
        d.rounded_rectangle([90, top, W - 90, top + h], radius=18, outline=(0, 110, 180), width=4)
        for ln in wl:
            d.text((120, y + 12), ln, font=_ffont(32, ln), fill=(25, 25, 30))
            y += 44
        y = top + h + 20
        if i < len(wrapped) - 1:
            d.polygon([(W // 2, y), (W // 2 - 16, y - 22), (W // 2 + 16, y - 22)], fill=(0, 110, 180))
            y += 34
    out = PROJECT_ROOT / "data" / "media" / "flowchart.png"
    img.save(out)
    return out

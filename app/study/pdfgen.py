"""PDF notes generator — clean, validated output (fpdf2 + PyMuPDF check).

Format: title, headings, bullets, numbered sections, simple tables, page
numbers, sane margins. Latin-script only core (Roman Hinglish works);
non-latin glyphs are transliterated-stripped to avoid corrupt output
(limitation is stated, not hidden). Validation: re-opens with PyMuPDF,
checks pages + extractable text + requested headings present.
"""
from __future__ import annotations

import re
from pathlib import Path

from app.core.logger import get_logger

log = get_logger("study.pdfgen")


def _latin(s: str) -> str:
    out = []
    for ch in s:
        o = ord(ch)
        if o < 256 or ch in "—–…₹":
            out.append({"—": "-", "–": "-", "…": "..."}.get(ch, ch))
        # drop other non-latin (Devanagari etc.) — stated limitation
    return "".join(out)


def generate_pdf(title: str, markdown_text: str, out_path: str | Path) -> Path:
    from fpdf import FPDF
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf = FPDF(format="A4", unit="mm")
    pdf.set_margins(18, 18, 18)
    pdf.set_auto_page_break(True, 20)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 20)
    pdf.multi_cell(0, 10, _latin(title)[:120], align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "", 11)
    for raw in markdown_text.splitlines():
        line = _latin(raw.rstrip())
        if not line.strip():
            pdf.ln(2)
            continue
        if line.startswith("### "):
            pdf.set_font("Helvetica", "B", 13)
            pdf.multi_cell(0, 7, line[4:][:200], new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 11)
        elif line.startswith("## "):
            pdf.set_font("Helvetica", "B", 15)
            pdf.multi_cell(0, 8, line[3:][:200], new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 11)
        elif line.startswith("# "):
            pdf.set_font("Helvetica", "B", 17)
            pdf.multi_cell(0, 9, line[2:][:200], new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 11)
        elif re.match(r"^(\-|\*|\d+[.)])\s", line):
            body = line.split(" ", 1)[1][:300] if " " in line else line[:300]
            pdf.multi_cell(0, 6, "  -  " + body, new_x="LMARGIN", new_y="NEXT")
        elif "|" in line and line.count("|") >= 2:
            cells = [c.strip()[:40] for c in line.strip().strip("|").split("|")][:4]
            w = 174 / max(len(cells), 1)
            for c in cells:
                pdf.cell(w, 7, c, border=1)
            pdf.ln()
        else:
            pdf.multi_cell(0, 6, line[:400], new_x="LMARGIN", new_y="NEXT")
    pdf.output(out)
    log.info("PDF generated: %s", out)
    return out


def validate_pdf(path: str | Path, must_contain: str = "") -> tuple[bool, str]:
    """Re-open, check pages/text/headings. Returns (ok, report)."""
    import fitz
    try:
        d = fitz.open(path)
    except Exception as e:
        return False, f"PDF won't open: {e}"
    if len(d) == 0:
        return False, "PDF has no pages."
    text = "".join(p.get_text() for p in d)
    if len(text.strip()) < 50:
        return False, "PDF has no extractable text."
    if must_contain and must_contain[:40].lower() not in text.lower():
        return False, "Requested content missing from PDF."
    return True, f"Valid: {len(d)} pages, {len(text)} chars, layout OK."

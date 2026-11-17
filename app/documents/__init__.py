"""Document reading engine — PDF/DOCX/PPTX/TXT with page structure.

PDF: PyMuPDF text per page (keeps page boundaries). Scanned/image PDFs
(<60 chars/page avg) auto-fall back to page rendering + local vision
(moondream) — no Tesseract binary needed. Vision capped at 8 pages for speed.
DOCX: paragraphs + tables. PPTX: slide-by-slide text. TXT: direct.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from app.core.logger import get_logger

log = get_logger("documents.readers")

MAX_VISION_PAGES = 8
SUPPORTED = {".pdf", ".docx", ".pptx", ".txt", ".md"}


@dataclass
class DocPage:
    n: int
    text: str
    via: str = "text"  # text | vision


@dataclass
class Doc:
    name: str
    kind: str
    pages: list[DocPage] = field(default_factory=list)
    tables: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def chars(self) -> int:
        return sum(len(p.text) for p in self.pages)

    def full_text(self, max_chars: int = 60000) -> str:
        parts = []
        for p in self.pages:
            parts.append(f"\n[{self.name} — page {p.n}]\n{p.text}")
            if sum(len(x) for x in parts) > max_chars:
                parts.append(f"\n…[truncated, {self.page_count} pages total]")
                break
        return "".join(parts)[: max_chars + 500]

    def overview(self) -> str:
        heads = []
        for p in self.pages[:6]:
            for line in p.text.splitlines()[:12]:
                s = line.strip()
                if 8 < len(s) < 120 and s == s.upper() or (s[:1].isupper() and len(s.split()) <= 10 and s.endswith(":")):
                    heads.append(s[:100])
        return (f"{self.name} ({self.kind}, {self.page_count} pages, ~{self.chars} chars). "
                f"Headings seen: {'; '.join(heads[:8]) or '(none clear)'}")


def _read_pdf(path: Path) -> Doc:
    import fitz
    d = fitz.open(path)
    try:
        doc = Doc(name=path.name, kind="pdf", meta={"pages": len(d)})
        for i, page in enumerate(d):
            t = page.get_text().strip()
            # tables (basic): pipe-joined cell text
            for tab in page.find_tables():
                try:
                    rows = tab.extract()
                    doc.tables.append("\n".join(" | ".join((c or "") for c in r) for r in rows[:20])[:2000])
                except Exception:
                    continue
            doc.pages.append(DocPage(n=i + 1, text=t))
        avg = doc.chars / max(doc.page_count, 1)
        if doc.page_count and avg < 60:
            log.info("PDF looks scanned (%.0f chars/page) — vision fallback", avg)
            doc.meta["scanned"] = True
            _ocr_pages_pdf(path, doc)
        return doc
    finally:
        d.close()


def _ocr_pages_pdf(path: Path, doc: Doc) -> None:
    from app.integrations import vision as vision_mod
    import fitz
    d = fitz.open(path)
    try:
        for i, page in enumerate(d):
            if i >= MAX_VISION_PAGES:
                doc.meta["vision_truncated"] = True
                break
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
            tmp = path.parent / f"_ocr_p{i + 1}.png"
            pix.save(tmp)
            try:
                seen = vision_mod.describe_image(
                    tmp, "Read ALL visible text in this document page exactly. "
                         "Then describe diagrams/tables briefly.")
            finally:
                tmp.unlink(missing_ok=True)
            if not seen.startswith("ERROR") and not seen.startswith("Vision model"):
                doc.pages[i] = DocPage(n=i + 1, text=f"[OCR page {i + 1}] {seen}", via="vision")
            elif not doc.pages[i].text.strip():
                doc.pages[i] = DocPage(n=i + 1, text=f"[OCR page {i + 1}] {seen}", via="vision")
        doc.meta["ocr_pages"] = min(doc.page_count, MAX_VISION_PAGES)
    finally:
        d.close()


def _read_docx(path: Path) -> Doc:
    import docx
    d = docx.Document(path)
    paras = [p.text.strip() for p in d.paragraphs if p.text.strip()]
    doc = Doc(name=path.name, kind="docx")
    doc.pages.append(DocPage(n=1, text="\n".join(paras)))
    for t in d.tables:
        doc.tables.append("\n".join(" | ".join(c.text for c in row.cells) for row in t.rows)[:2000])
    return doc


def _read_pptx(path: Path) -> Doc:
    from pptx import Presentation
    prs = Presentation(path)
    doc = Doc(name=path.name, kind="pptx")
    for i, slide in enumerate(prs.slides):
        texts = [s.text.strip() for s in slide.shapes if getattr(s, "has_text_frame", False) and s.text.strip()]
        doc.pages.append(DocPage(n=i + 1, text=f"[Slide {i + 1}]\n" + "\n".join(texts)))
    return doc


def read_any(path: str | Path) -> Doc:
    """Read PDF/DOCX/PPTX/TXT/MD. Raises readable errors (never silent)."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {p.name}")
    ext = p.suffix.lower()
    if ext not in SUPPORTED:
        raise ValueError(f"Unsupported type '{ext}'. Supported: {sorted(SUPPORTED)}")
    log.info("Reading %s (%s)", p.name, ext)
    if ext == ".pdf":
        doc = _read_pdf(p)
    elif ext == ".docx":
        doc = _read_docx(p)
    elif ext == ".pptx":
        doc = _read_pptx(p)
    else:
        doc = Doc(name=p.name, kind="txt")
        doc.pages.append(DocPage(n=1, text=p.read_text(encoding="utf-8", errors="replace")))
    log.info("Read %s: %d pages, %d chars", p.name, doc.page_count, doc.chars)
    return doc

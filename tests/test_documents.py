"""Document engine + sessions — real files, vision mocked."""
import app.integrations.vision as vision_mod
from app.documents import read_any
from app.documents.session import FileSession


def _make_pdf(path, pages):
    import fitz
    d = fitz.open()
    for t in pages:
        p = d.new_page()
        p.insert_text((50, 50), t)
    d.save(path)


def test_pdf_text_with_pages(tmp_path):
    f = tmp_path / "a.pdf"
    _make_pdf(f, ["Thermo Unit 1: Zeroth law", "Entropy and Carnot cycle"])
    doc = read_any(f)
    assert doc.page_count == 2 and "Carnot" in doc.full_text()
    assert "page 2" in doc.full_text()


def test_scanned_pdf_falls_back_to_vision(monkeypatch, tmp_path):
    import fitz
    f = tmp_path / "scan.pdf"
    d = fitz.open()
    p = d.new_page()
    pix = p.get_pixmap()
    p2 = d.new_page()
    p2.insert_text((50, 50), "")  # blank-ish
    d.save(f)
    monkeypatch.setattr(vision_mod, "describe_image", lambda *a, **k: "OCR: Zeroth law of thermodynamics")
    doc = read_any(f)
    assert doc.meta.get("scanned") is True
    assert "Zeroth law" in doc.full_text()


def test_docx_pptx_txt(tmp_path):
    import docx as dx
    f = tmp_path / "n.docx"
    d = dx.Document()
    d.add_paragraph("Material Science: dislocations")
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Property", "Steel"
    d.save(f)
    assert "dislocations" in read_any(f).full_text()
    assert "Steel" in read_any(f).tables[0]

    from pptx import Presentation
    g = tmp_path / "s.pptx"
    prs = Presentation()
    sl = prs.slides.add_slide(prs.slide_layouts[5])
    sl.shapes.title.text = "MOS: Stress strain curve"
    prs.save(g)
    assert "Stress" in read_any(g).full_text()

    h = tmp_path / "s.txt"
    h.write_text("Syllabus Unit 3: governors")
    assert "governors" in read_any(h).full_text()


def test_unsupported_and_missing(tmp_path):
    import pytest
    bad = tmp_path / "x.exe"
    bad.write_bytes(b"MZfake")
    with pytest.raises(ValueError):
        read_any(bad)
    with pytest.raises(FileNotFoundError):
        read_any(tmp_path / "no.pdf")


def test_session_accumulates(tmp_path, monkeypatch):
    import app.documents.session as S
    monkeypatch.setattr(S, "SESSIONS", tmp_path / "sess")
    s = FileSession("chat9")
    a = tmp_path / "p1.pdf"
    _make_pdf(a, ["Unit 1 content"])
    s.add_file(a, "notes.pdf")
    s.add_file(a, "notes.pdf")  # dup name → notes_1.pdf
    assert len(s.files()) == 2
    text, docs = s.combined_text()
    assert "Unit 1" in text and "[source" not in text and "notes.pdf" in text
    s.clear()
    assert s.files() == []

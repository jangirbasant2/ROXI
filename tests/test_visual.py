"""Visual Engine tests — providers mocked, no network, no model downloads."""
import app.visual.history as VH
from app.visual import VisualSpec, is_visual_request, parse_request


def test_parse_sizes():
    s = parse_request("Generate an A4 portrait image of my Unit 1 notes")
    assert (s.size_key, s.width, s.height) == ("a4-portrait", 1240, 1754)
    assert s.intent == "DOCUMENT_TO_IMAGE"
    s = parse_request("Create a 16:9 YouTube thumbnail")
    assert (s.size_key, s.width, s.height) == ("16:9", 1280, 720)
    s = parse_request("Generate 1920x1080")
    assert (s.width, s.height) == (1920, 1080)
    s = parse_request("phone wallpaper", False)
    assert (s.width, s.height) == (720, 1280)


def test_parse_intents():
    assert parse_request("Remove the background", True).intent == "REMOVE_BACKGROUND"
    assert parse_request("Remove the background", False).needs_ref is True
    assert parse_request("Make background blur", True).intent == "CHANGE_BACKGROUND"
    assert parse_request("Make the shirt black", True).intent == "CHANGE_COLOR"
    assert parse_request("Keep the face exactly the same", True).intent == "FACE_PRESERVATION"
    assert parse_request("Upscale this image", True).intent == "UPSCALE"
    assert parse_request("Make this cinematic", True).intent == "RESTYLE"
    v = parse_request("Create 3 different versions")
    assert v.intent == "VARIATION" and v.variations == 3
    assert parse_request("Combine these three images", True).intent == "COMPOSITE"
    assert parse_request("Turn notes into a mind map").intent == "DIAGRAM"
    g = parse_request("Generate a futuristic lab", False)
    assert g.intent == "GENERATE_NEW"
    # bare "Make it red" is GENERATE_NEW at parser level; the listener resolves
    # "it" against image history and re-subjects the prompt (tested live).
    assert parse_request("Make it red", False).intent == "GENERATE_NEW"


def test_is_visual_request():
    assert is_visual_request("A4 poster banao")
    assert is_visual_request("upscale this photo")
    assert not is_visual_request("What is thermodynamics?")
    assert not is_visual_request("remind me in 10 minutes")


def test_render_sheet_multipage(tmp_path, monkeypatch):
    import app.visual.render as R
    monkeypatch.setattr(R, "PROJECT_ROOT", tmp_path)
    secs = [{"heading": f"Topic {i}", "bullets": [f"point {j} of topic {i} formula F=ma" for j in range(12)]} for i in range(8)]
    pages = R.render_sheet("Thermo Unit 1", secs, (874, 1240))
    assert len(pages) >= 2  # overflow → multiple pages, never shrunk
    from PIL import Image
    for p in pages:
        im = Image.open(p)
        assert im.size == (874, 1240)


def test_render_diagrams(tmp_path, monkeypatch):
    import app.visual.render as R
    monkeypatch.setattr(R, "PROJECT_ROOT", tmp_path)
    m = R.render_mindmap("Thermodynamics", [("Laws", ["Zeroth", "First"]), ("Cycles", ["Carnot"])])
    f = R.render_flowchart("Carnot", ["Heat in", "Expand", "Work out"])
    from PIL import Image
    assert Image.open(m).size[0] > 500 and Image.open(f).size[1] > 300


def test_history(tmp_path, monkeypatch):
    monkeypatch.setattr(VH, "STORE", tmp_path / "h.json")
    assert VH.last_image("c1") is None
    VH.add("c1", "bike poster", "POSTER", [], ["out1.jpg"], "pollinations")
    VH.add("c1", "make it red", "EDIT_EXISTING", ["out1.jpg"], ["out2.jpg"], "local")
    assert VH.last_image("c1") == "out2.jpg"
    assert len(VH.entries("c1")) == 2
    VH.clear("c1")
    assert VH.last_image("c1") is None


def test_continuation_subject(tmp_path, monkeypatch):
    import app.visual.pipeline as P
    monkeypatch.setattr(VH, "STORE", tmp_path / "h.json")
    assert P.continuation_subject("make version 2 more realistic", "c9") is None
    VH.add("c9", "futuristic bike", "GENERATE_NEW", [], ["bike.jpg"], "pollinations")
    s = P.continuation_subject("make version 2 more realistic", "c9")
    assert s and "futuristic bike" in s and "version 2" in s
    assert P.continuation_subject("what is thermodynamics?", "c9") is None


def test_pipeline_refusals_honest(tmp_path, monkeypatch):
    import app.visual.pipeline as P
    monkeypatch.setattr(VH, "STORE", tmp_path / "h.json")
    import pytest
    for intent in ("REMOVE_OBJECT", "CHANGE_COLOR", "EDIT_EXISTING", "FACE_PRESERVATION"):
        spec = VisualSpec(intent=intent, subject="x", raw="x")
        with pytest.raises(RuntimeError) as e:
            P.run_visual(spec, ["ref.jpg"], "", "c1")
        assert "nahi hai" in str(e.value)  # honest Hindi fallback, never faked


def test_pipeline_document_and_composite(tmp_path, monkeypatch):
    import app.visual.pipeline as P
    import app.visual.render as R
    monkeypatch.setattr(VH, "STORE", tmp_path / "h.json")
    monkeypatch.setattr(R, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(P, "VH", VH)
    from app.core.config import PROJECT_ROOT as PR
    # composite two real images
    from PIL import Image
    a = tmp_path / "a.jpg"
    b = tmp_path / "b.jpg"
    Image.new("RGB", (400, 400), "red").save(a)
    Image.new("RGB", (400, 400), "blue").save(b)
    spec = VisualSpec(intent="COMPOSITE", width=800, height=400, size_key="custom", raw="combine")
    outs, report = P.run_visual(spec, [a, b], "", "c1")
    assert Image.open(outs[0]).size == (800, 400)
    assert "Done" in report
    # document → image renders sheets (outputs under tmp via render patch above is partial;
    # pipeline writes via PROJECT_ROOT — just check it runs and validates)
    spec2 = VisualSpec(intent="DOCUMENT_TO_IMAGE", width=874, height=1240,
                       size_key="a5", subject="Unit 1", raw="Unit 1 notes image banao")
    notes = "## Zeroth Law\n- Equilibrium concept\n## First Law\n- dU = Q - W"
    outs2, _ = P.run_visual(spec2, [], notes, "c1")
    assert len(outs2) >= 1 and VH.last_image("c1") == str(outs2[-1])


def test_pillow_ops_and_bg_mock(tmp_path, monkeypatch):
    import sys
    import types
    from PIL import Image
    from app.visual.providers import PillowProvider, RembgProvider
    src = tmp_path / "s.jpg"
    Image.new("RGB", (200, 100), "green").save(src)
    p = PillowProvider()
    up = p.upscale(src, 2)
    assert Image.open(up).size == (400, 200)
    assert Image.open(p.enhance(src)).size == (200, 100)
    assert Image.open(p.grade(src, "cinematic")).size == (200, 100)

    # fake rembg (avoid 170MB model download in tests)
    fake = types.ModuleType("rembg")
    fake.remove = lambda img: img.convert("RGBA")
    monkeypatch.setitem(sys.modules, "rembg", fake)
    rb = RembgProvider()
    out = rb.remove_background(src)
    assert Image.open(out).mode == "RGBA"
    out2 = rb.replace_background(src, "white")
    assert Image.open(out2).size == (200, 100)

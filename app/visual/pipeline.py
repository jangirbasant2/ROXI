"""Visual pipeline — spec → provider → validate → history.

Honesty rules (hard):
- Pixel edits without an img2img backend (remove object, change clothes,
  inpainting, face-swap) are REFUSED with alternatives — never faked.
- Mask-based bg ops preserve foreground pixels exactly (faces safe by design).
- Text-heavy sheets render programmatically (never AI-garbled text).
- Cloud generations are labeled as cloud.
"""
from __future__ import annotations

from pathlib import Path

from app.core.logger import get_logger
from app.visual import VisualSpec
from app.visual import history as VH
from app.visual.providers import PillowProvider, PollinationsProvider, RembgProvider

log = get_logger("visual.pipeline")

REFUSALS = {
    "REMOVE_OBJECT": ("🎯 Object removal needs inpainting AI, jo mere paas abhi nahi hai. "
                      "Kar sakta hoon: background change/blur/white, ya poori nayi image. Bolo kya karu? 🙂"),
    "CHANGE_COLOR": ("🎨 Selective recolor (shirt only) needs inpainting AI — abhi nahi hai. "
                     "Kar sakta hoon: full-image color grade, background ops. 🙂"),
    "EDIT_EXISTING": ("✏️ Is edit ke liye generative img2img chahiye, jo abhi nahi hai. "
                      "Kar sakta hoon: background remove/replace/blur, upscale, cinematic grade. 🙂"),
}


def _validate(paths: list[Path], spec: VisualSpec) -> None:
    from PIL import Image
    for p in paths:
        im = Image.open(p)
        im.verify()
    im = Image.open(paths[0])
    w, h = im.size
    if abs(w / h - spec.width / spec.height) > 0.08 and spec.intent in (
            "GENERATE_NEW", "VARIATION", "POSTER", "THUMBNAIL", "WALLPAPER"):
        log.warning("Aspect drift: got %dx%d want %dx%d", w, h, spec.width, spec.height)


def _fit_size(path: Path, spec: VisualSpec) -> Path:
    """Closest supported ratio + intelligent resize/crop, never distort."""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    tw, th = spec.width, spec.height
    if abs(im.size[0] / im.size[1] - tw / th) < 0.02 and im.size == (tw, th):
        return path
    # cover-resize then center-crop (no distortion)
    scale = max(tw / im.size[0], th / im.size[1])
    nw, nh = int(im.size[0] * scale + 0.5), int(im.size[1] * scale + 0.5)
    im = im.resize((nw, nh), Image.LANCZOS)
    x, y = (nw - tw) // 2, (nh - th) // 2
    im.crop((x, y, x + tw, y + th)).save(path, quality=90)
    return path


def continuation_subject(text: str, chat_id: str | int) -> str | None:
    """'version 2 more realistic' / 'use previous...' → base prompt + modification."""
    import re
    if not re.search(r"(version|previous|pehle|usko|isko|\bit\b)", (text or "").lower()):
        return None
    prev = VH.entries(chat_id, 1)
    if not prev:
        return None
    return f"{prev[0]['prompt']}. Modification: {text[:200]}"


PIXEL_INTENTS = {"EDIT_EXISTING", "RESTYLE", "UPSCALE", "REMOVE_OBJECT",
                 "REMOVE_BACKGROUND", "CHANGE_BACKGROUND", "CHANGE_COLOR",
                 "FACE_PRESERVATION", "VARIATION", "COMPOSITE"}


def run_visual(spec: VisualSpec, ref_paths: list[str | Path], notes_text: str,
               chat_id: str | int) -> tuple[list[Path], str]:
    """Execute. Returns (output_paths, human_report). May raise honest errors."""
    outs: list[Path] = []
    provider = "local"
    intent = spec.intent
    log.info("Visual run: %s size=%dx%d style=%s", intent, spec.width, spec.height, spec.style)

    if intent in REFUSALS:
        raise RuntimeError(REFUSALS[intent])

    if intent in ("DOCUMENT_TO_IMAGE", "DIAGRAM", "INFOGRAPHIC", "POSTER") and notes_text.strip():
        from app.visual.render import parse_notes_to_sections, render_flowchart, render_mindmap, render_sheet
        low = spec.raw.lower()
        if "mind" in low and "map" in low:
            secs = parse_notes_to_sections(notes_text)
            branches = [(s["heading"], s["bullets"][:3]) for s in secs[:6]]
            outs = [render_mindmap(spec.subject[:40] or "Mind Map", branches)]
        elif any(k in low for k in ("flowchart", "process", "steps", "cycle")):
            lines = [b for s in parse_notes_to_sections(notes_text) for b in
                     ([s["heading"]] + s["bullets"][:3])][:10]
            outs = [render_flowchart(spec.subject[:40] or "Flowchart", lines or [spec.subject])]
        else:
            secs = parse_notes_to_sections(notes_text)
            outs = render_sheet(spec.subject[:60] or "Study Notes", secs,
                                (spec.width, spec.height), spec.style or "academic")
        provider = "programmatic-local"
    elif intent == "COMPOSITE" and ref_paths:
        outs = [_composite([Path(p) for p in ref_paths[:4]], (spec.width, spec.height))]
        provider = "pillow-local"
    elif intent in ("REMOVE_BACKGROUND",):
        if not ref_paths:
            raise RuntimeError("Reference image chahiye — photo bhejo phir bolo. 🙂")
        outs = [RembgProvider().remove_background(ref_paths[0])]
        provider = "rembg-local"
    elif intent == "CHANGE_BACKGROUND":
        if not ref_paths:
            raise RuntimeError("Reference image chahiye — photo bhejo phir bolo. 🙂")
        low = spec.raw.lower()
        mode = "blur" if "blur" in low else ("transparent" if spec.transparent else "white")
        outs = [RembgProvider().replace_background(ref_paths[0], mode)]
        provider = "rembg-local"
    elif intent in ("UPSCALE",):
        if not ref_paths:
            raise RuntimeError("Reference image chahiye — photo bhejo phir bolo. 🙂")
        p = PillowProvider()
        outs = [p.enhance(p.upscale(ref_paths[0], 2))]
        provider = "pillow-local"
    elif intent in ("RESTYLE",):
        if not ref_paths:
            raise RuntimeError("Reference image chahiye — photo bhejo phir bolo. 🙂")
        outs = [PillowProvider().grade(ref_paths[0], spec.style or "cinematic")]
        provider = "pillow-local (filter grade — generative restyle nahi)"
    else:  # GENERATE_NEW / VARIATION / THUMBNAIL / WALLPAPER / POSTER / FACE_PRESERVATION-note
        from app.media.imagegen import clean_image_prompt
        prompt = clean_image_prompt(spec.subject)
        if spec.style and spec.style.lower() not in prompt.lower():
            prompt += f", {spec.style} style"
        prompt += ", high quality, detailed"
        if intent == "FACE_PRESERVATION":
            raise RuntimeError("🎭 Face-preserving generative edit ke liye img2img AI chahiye — abhi nahi hai. "
                               "Background ops (remove/replace/blur) me face pixels exact same rehte hain, wo kar sakta hoon. 🙂")
        pp = PollinationsProvider()
        n = max(spec.variations, 2) if intent == "VARIATION" else 1
        outs = pp.variations(prompt, spec.width, spec.height, n) if n > 1 else [
            pp.generate(prompt, spec.width, spec.height)]
        provider = "pollinations-cloud(free)"

    for o in outs:
        _fit_size(o, spec)
    _validate(outs, spec)
    VH.add(chat_id, spec.raw, intent, [str(p) for p in ref_paths], [str(p) for p in outs], provider)
    report = (f"✅ Done ({provider}): {len(outs)} image(s), "
              f"{spec.width}×{spec.height} ({spec.size_key}).")
    return outs, report


def _composite(paths: list[Path], size: tuple[int, int]) -> Path:
    from PIL import Image
    from app.core.config import PROJECT_ROOT
    import time
    n = len(paths)
    cols = 2 if n > 1 else 1
    rows = (n + cols - 1) // cols
    W, H = size
    cw, ch = W // cols, H // rows
    canvas = Image.new("RGB", (W, H), (240, 240, 245))
    for i, p in enumerate(paths):
        im = Image.open(p).convert("RGB")
        s = max(cw / im.size[0], ch / im.size[1])
        im = im.resize((int(im.size[0] * s + 0.5), int(im.size[1] * s + 0.5)), Image.LANCZOS)
        x, y = (im.size[0] - cw) // 2, (im.size[1] - ch) // 2
        canvas.paste(im.crop((x, y, x + cw, y + ch)), ((i % cols) * cw, (i // cols) * ch))
    out = PROJECT_ROOT / "data" / "media" / f"composite_{int(time.time())}.jpg"
    canvas.save(out, quality=90)
    return out

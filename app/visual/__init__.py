"""Visual spec — natural-language request → structured generation plan.

Deterministic keyword parser (offline, fast, testable). Extracts:
intent, size/aspect, style, variation count, preservation rules, subject.
The LLM is NOT needed: "A4 portrait" etc. parse exactly. Ambiguous edit
requests without a reference image return needs_ref=True (ask, don't guess).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.core.logger import get_logger

log = get_logger("visual.specs")

# aspect → (w, h) render pixels (pollinations takes any size; sheets use these)
SIZES = {
    "a4-portrait": (1240, 1754), "a4": (1240, 1754), "a4-landscape": (1754, 1240),
    "a3": (1754, 2480), "a5": (874, 1240),
    "1:1": (1024, 1024), "square": (1024, 1024),
    "4:3": (1280, 960), "3:4": (960, 1280),
    "16:9": (1280, 720), "9:16": (720, 1280),
    "3:2": (1296, 864), "2:3": (864, 1296),
    "phone": (720, 1280), "wallpaper-phone": (720, 1280),
    "desktop": (1600, 900), "wallpaper-desktop": (1600, 900),
    "youtube": (1280, 720), "thumbnail": (1280, 720),
    "slide": (1280, 720), "presentation": (1280, 720),
    "poster": (960, 1280), "banner": (1600, 600), "social": (1080, 1080),
}

STYLES = ["photorealistic", "cinematic", "anime", "illustration", "watercolor",
          "sketch", "pencil", "3d", "minimalist", "minimal", "corporate",
          "professional", "academic", "technical", "blueprint", "dark", "clean",
          "futuristic", "vintage", "handwritten", "cartoon", "oil painting"]


@dataclass
class VisualSpec:
    intent: str = "GENERATE_NEW"
    subject: str = ""
    size_key: str = "1:1"
    width: int = 1024
    height: int = 1024
    style: str = ""
    variations: int = 1
    preserve: list[str] = field(default_factory=list)
    edit_target: str = ""
    needs_ref: bool = False
    transparent: bool = False
    raw: str = ""


def _size_from(text: str) -> tuple[str, int, int]:
    t = text.lower()
    m = re.search(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", t)
    if m:  # explicit dimensions win
        w, h = min(int(m.group(1)), 2048), min(int(m.group(2)), 2048)
        return "custom", w, h
    if "a4" in t:
        key = "a4-landscape" if "landscape" in t else "a4-portrait"
        w, h = SIZES[key]
        return key, w, h
    for ratio in ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "1:1"):
        if ratio in t:
            w, h = SIZES[ratio]
            return ratio, w, h
    for key in ("phone", "desktop", "youtube", "thumbnail", "slide",
                "presentation", "poster", "banner", "social", "square",
                "wallpaper", "a3", "a5"):
        if key in t:
            if key == "wallpaper":
                key = "wallpaper-phone" if "phone" in t else "wallpaper-desktop"
            w, h = SIZES[key]
            return key, w, h
    if "portrait" in t:
        return "3:4", *SIZES["3:4"]
    if "landscape" in t:
        return "16:9", *SIZES["16:9"]
    return "1:1", *SIZES["1:1"]


def _intent_from(text: str, has_ref: bool) -> tuple[str, bool, list[str], str]:
    t = text.lower()
    preserve: list[str] = []
    if re.search(r"(notes|cheat.?sheet|formula.?sheet|revision|mind.?map|flowchart|infographic|poster of|diagram).*(image|poster|sheet|map|tasveer|banao|make|create|generate)", t) or \
       re.search(r"(image|poster|sheet|tasveer).*(notes|unit|chapter|formula|pyq)", t):
        if "mind" in t and "map" in t:
            return "DIAGRAM", False, [], ""
        if any(k in t for k in ("diagram", "flowchart", "mind", "infograph")):
            return "DIAGRAM", False, [], ""
        return "DOCUMENT_TO_IMAGE", False, [], ""
    if re.search(r"(remove|hatao|nikalo).*(background|bg|pichhe)", t):
        return "REMOVE_BACKGROUND", True, [], ""
    if re.search(r"(background|bg).*(change|replace|white|blur|transparent|beach|classroom|banao|badlo)", t) or \
       re.search(r"(transparent|white background|blur.*background)", t):
        return "CHANGE_BACKGROUND", True, ["person", "face", "foreground"], t
    if re.search(r"(upscale|sharper|enhance|quality|restore|clarity|hd\b|better quality)", t):
        return "UPSCALE", True, [], ""
    if re.search(r"(remove|erase|delete|hatao).*(person|object|man|woman|car|logo|watermark|left|right)", t):
        return "REMOVE_OBJECT", True, [], t
    if re.search(r"(shirt|clothes|dress|kapde).*(change|blue|black|red|color|badlo)", t):
        return "CHANGE_COLOR", True, ["face", "hair", "body", "background"], t
    if re.search(r"(face|chehra).*(same|unchanged|preserve|mat badlo|same rakho)", t):
        return "FACE_PRESERVATION", True, ["face", "identity"], ""
    if re.search(r"(cinematic|professional|better|improve|beautiful|stunning|poster look)", t) and has_ref:
        return "RESTYLE", True, [], ""
    if re.search(r"(variation|version|different|alag|doosra|\b[2-9]\b.*(banao|images?|versions?))", t):
        return "VARIATION", has_ref, [], ""
    if re.search(r"(combine|merge|composite|together|collage|teeno|dono)", t):
        return "COMPOSITE", True, [], ""
    if re.search(r"(edit|change|modify|badlo|fix|thik karo|make.*into)", t):
        return "EDIT_EXISTING", True, [], t
    return "GENERATE_NEW", False, [], ""


def parse_request(text: str, has_ref: bool = False) -> VisualSpec:
    """Natural language → VisualSpec. Never raises."""
    t = (text or "").strip()
    intent, needs_ref, preserve, target = _intent_from(t, has_ref)
    size_key, w, h = _size_from(t)
    style = next((s for s in STYLES if s in t.lower()), "")
    n = 1
    m = re.search(r"(\d+)\s*(versions?|images?|variations?|alga?|different)", t.lower())
    if m:
        n = max(1, min(int(m.group(1)), 4))
    if intent == "REMOVE_BACKGROUND" or "transparent png" in t.lower():
        transparent = True
    else:
        transparent = "transparent" in t.lower()
    if needs_ref and not has_ref:
        intent = "EDIT_EXISTING"  # caller will ask for the image
    spec = VisualSpec(intent=intent, subject=t[:300], size_key=size_key,
                      width=w, height=h, style=style, variations=n,
                      preserve=preserve, edit_target=target[:200],
                      needs_ref=(needs_ref and not has_ref),
                      transparent=transparent, raw=t[:300])
    log.info("Visual spec: %s %dx%d style=%s n=%d", intent, w, h, style, n)
    return spec


def is_visual_request(text: str) -> bool:
    low = (text or "").lower().strip()
    # Guard against pure informational questions about images
    if re.search(r"^(what is|explain|define|tell me about|kaise kaam karta hai|kya hota hai)\b", low):
        if not re.search(r"\b(generate|create|make|draw|render|banao)\b", low):
            return False
    return bool(re.search(
        r"(\b(generate|create|make|draw|render|produce|banao|dikhao|chahiye)\b.*(image|photo|picture|tasveer|poster|wallpaper|thumbnail|diagram|flowchart|mind\s*map|cheat\s*sheet))|"
        r"((image|photo|picture|tasveer|poster|wallpaper|thumbnail|diagram|flowchart|mind\s*map|cheat\s*sheet).*(generate|create|make|draw|render|banao|dikhao))|"
        r"(remove.*background|change.*background|background.*(blur|white|transparent|hatao|badlo))|"
        r"(upscale|sharper|cinematic look)", low))

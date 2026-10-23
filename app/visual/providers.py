"""Image providers behind one abstraction — swap backends without rewriting.

Providers:
- PollinationsProvider (cloud, free, no key): text→image + seed variations.
- PillowProvider (local): upscale (Lanczos), enhance, cinematic/professional grade.
- RembgProvider (local): remove/replace/blur/whiten background (mask-exact:
  foreground pixels incl. faces are preserved by construction).
- ProgrammaticProvider: text-heavy sheets + diagrams (see render.py).

UnsupportedOp → caller falls back or reports honestly (never fake an edit).
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("visual.providers")


class UnsupportedOp(RuntimeError):
    pass


class ImageProvider(Protocol):
    name: str

    def generate(self, prompt: str, w: int, h: int, seed: int = 0) -> Path: ...


def _out(name: str, ext: str = "jpg") -> Path:
    import time
    d = PROJECT_ROOT / "data" / "media"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"vis_{name}_{int(time.time() * 1000) % 1000000}.{ext}"


class PollinationsProvider:
    """Free cloud text-to-image. No key. Labeled as cloud in reports."""
    name = "pollinations"

    def generate(self, prompt: str, w: int, h: int, seed: int = 0) -> Path:
        import time
        from urllib.parse import quote
        import requests
        seed = seed or int(time.time()) % 99999
        url = (f"https://image.pollinations.ai/prompt/{quote(prompt[:800])}"
               f"?width={w}&height={h}&nologo=true&seed={seed}")
        try:
            r = requests.get(url, timeout=180)
            r.raise_for_status()
            if len(r.content) < 20000 or "image" not in r.headers.get("Content-Type", ""):
                raise ValueError("empty/non-image response")
        except Exception as e:
            log.error("Pollinations failed: %s", e)
            raise RuntimeError(f"Image service unavailable ({e}). Try again later.")
        out = _out("gen")
        out.write_bytes(r.content)
        log.info("Generated %dx%d (%d bytes)", w, h, len(r.content))
        return out

    def variations(self, prompt: str, w: int, h: int, n: int) -> list[Path]:
        import random
        seeds = random.sample(range(100000), min(max(n, 1), 4))
        return [self.generate(prompt, w, h, s) for s in seeds]


class PillowProvider:
    """Local classic enhancement: upscale, sharpen, grade. Instant, offline."""
    name = "pillow-local"

    @staticmethod
    def _open(path: str | Path):
        from PIL import Image
        p = Image.open(path)
        return p.convert("RGB")

    def upscale(self, path: str | Path, factor: int = 2) -> Path:
        from PIL import Image
        img = self._open(path)
        w, h = img.size
        factor = max(1, min(factor, 3))
        out = _out("up")
        img.resize((w * factor, h * factor), Image.LANCZOS).save(out, quality=92)
        log.info("Upscaled %s → %s", img.size, (w * factor, h * factor))
        return out

    def enhance(self, path: str | Path, sharp: float = 1.6, contrast: float = 1.15,
                color: float = 1.1) -> Path:
        from PIL import ImageEnhance
        img = self._open(path)
        img = ImageEnhance.Sharpness(img).enhance(sharp)
        img = ImageEnhance.Contrast(img).enhance(contrast)
        img = ImageEnhance.Color(img).enhance(color)
        out = _out("enh")
        img.save(out, quality=92)
        return out

    def grade(self, path: str | Path, style: str = "cinematic") -> Path:
        """Cinematic/professional look via color science (honest: filter grade)."""
        from PIL import Image, ImageEnhance, ImageDraw
        img = self._open(path).convert("RGB")
        if style in ("cinematic", "dramatic"):
            img = ImageEnhance.Contrast(img).enhance(1.25)
            img = ImageEnhance.Color(img).enhance(1.15)
            r, g, b = img.split()
            r = r.point(lambda v: min(255, int(v * 1.05)))
            b = b.point(lambda v: int(v * 0.95))
            img = Image.merge("RGB", (r, g, b))
            w, h = img.size  # vignette
            vig = Image.new("L", (w, h), 0)
            ImageDraw.Draw(vig).ellipse((-w // 4, -h // 4, w * 5 // 4, h * 5 // 4), fill=255)
            from PIL import ImageFilter
            vig = vig.filter(ImageFilter.GaussianBlur(w // 8))
            black = Image.new("RGB", (w, h), (0, 0, 0))
            img = Image.composite(img, black, vig)
        else:  # professional/clean
            img = ImageEnhance.Contrast(img).enhance(1.1)
            img = ImageEnhance.Color(img).enhance(1.05)
            img = ImageEnhance.Brightness(img).enhance(1.03)
            img = ImageEnhance.Sharpness(img).enhance(1.3)
        out = _out("grade")
        img.save(out, quality=92)
        return out


class RembgProvider:
    """Local background ops (u2net, ~170MB first run). Foreground pixels —
    faces included — are preserved EXACTLY (mask composite, not regeneration)."""
    name = "rembg-local"

    def _mask(self, path: str | Path):
        from PIL import Image
        import rembg
        img = Image.open(path).convert("RGB")
        import numpy as np
        fg = rembg.remove(img)  # RGBA
        a = fg.split()[-1]
        return img, fg, a

    def remove_background(self, path: str | Path) -> Path:
        _, fg, _ = self._mask(path)
        out = _out("nobg", "png")
        fg.save(out)
        return out

    def replace_background(self, path: str | Path, mode: str = "white",
                           color: tuple = (255, 255, 255)) -> Path:
        from PIL import Image, ImageFilter
        img, fg, a = self._mask(path)
        if mode == "blur":
            bg = img.filter(ImageFilter.GaussianBlur(25))
        elif mode == "transparent":
            out = _out("nobg", "png")
            fg.save(out)
            return out
        else:  # white / solid / beach-ish gradient fallback
            bg = Image.new("RGB", img.size, color)
        bg.paste(img, mask=a)
        out = _out("bg")
        bg.save(out, quality=92)
        return out

"""Signed-distance-field fonts for the engine.

The atlases are built from Arcadium's own typeface by ``tools/build_sdf_fonts.py``
(one per weight, 56 px per em, 8 px of distance each side). Text drawn from
them stays sharp at any size and can take outlines, glows and shadows.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "fonts"
WEIGHTS = ("regular", "medium", "semibold", "bold")


class Glyph:
    __slots__ = ("advance", "left", "top", "w", "h", "u0", "v0", "u1", "v1")


class FontData:
    """Metrics, glyph boxes and kerning for one weight (no GPU objects)."""

    def __init__(self, weight: str = "regular"):
        meta = json.loads((DATA / f"sans-{weight}.json").read_text(encoding="utf-8"))
        self.weight = weight
        self.image_path = DATA / f"sans-{weight}.png"
        self.base = meta["base"]
        self.spread = meta["spread"]
        self.upm = meta["upm"]
        self.cap = meta["cap"]
        self.xheight = meta["xheight"]
        self.line_ascent = meta["line_ascent"]
        self.line_descent = meta["line_descent"]
        aw, ah = meta["atlas"]
        self.kern = meta["kern"]
        self.glyphs: dict[str, Glyph] = {}
        for ch, g in meta["glyphs"].items():
            gl = Glyph()
            gl.advance = g["advance"]
            if "w" in g:
                gl.left, gl.top, gl.w, gl.h = g["left"], g["top"], g["w"], g["h"]
                gl.u0, gl.v0 = g["x"] / aw, g["y"] / ah
                gl.u1, gl.v1 = (g["x"] + g["w"]) / aw, (g["y"] + g["h"]) / ah
            else:
                gl.w = gl.h = 0
                gl.left = gl.top = 0
                gl.u0 = gl.v0 = gl.u1 = gl.v1 = 0.0
            self.glyphs[ch] = gl
        self.fallback = self.glyphs.get("?")

    def glyph(self, ch: str) -> Glyph:
        return self.glyphs.get(ch) or self.fallback

    def measure(self, text: str, size: float, tracking: float = 0.0) -> float:
        """Width in pixels of ``text`` at ``size`` (pixels per em)."""
        k = size / self.upm
        width, prev = 0.0, ""
        for ch in text:
            width += (self.glyph(ch).advance + self.kern.get(prev + ch, 0)) * k + tracking
            prev = ch
        return max(0.0, width - (tracking if text else 0.0))

    def layout(self, text: str, size: float, tracking: float = 0.0):
        """Yield (glyph, pen_x) for each visible glyph, pen_x from the start of the line."""
        k = size / self.upm
        pen, prev = 0.0, ""
        for ch in text:
            g = self.glyph(ch)
            pen += self.kern.get(prev + ch, 0) * k
            if g.w:
                yield g, pen
            pen += g.advance * k + tracking
            prev = ch


@lru_cache(maxsize=8)
def font_data(weight: str = "regular") -> FontData:
    return FontData(weight if weight in WEIGHTS else "regular")

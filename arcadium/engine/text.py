"""Signed-distance-field fonts for the engine.

The atlases are built from Arcadium's own typeface, and for the interface from Inter,
by ``tools/build_sdf_fonts.py`` (one per weight, 56 px per em, 8 px of distance each side). Text drawn from
them stays sharp at any size and can take outlines, glows and shadows.
"""

from __future__ import annotations

import json
import math
from functools import cached_property, lru_cache
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent / "data" / "fonts"
WEIGHTS = ("regular", "medium", "semibold", "bold")
UI = tuple("ui-" + w for w in (*WEIGHTS, "display"))          # the interface's own family, cut from Inter


class Glyph:
    __slots__ = ("advance", "left", "top", "w", "h", "u0", "v0", "u1", "v1")


class FontData:
    """Metrics, glyph boxes and kerning for one weight (no GPU objects)."""

    def __init__(self, weight: str = "regular"):
        ours = not weight.startswith("ui-")
        weight = f"sans-{weight}" if ours else weight
        meta = json.loads((DATA / f"{weight}.json").read_text(encoding="utf-8"))
        self.weight = weight
        self.image_path = DATA / f"{weight}.png"
        self.base = meta["base"]
        self.spread = meta["spread"]
        self.upm = meta["upm"]
        self.cap = meta["cap"]
        self.xheight = meta["xheight"]
        self.line_ascent = meta["line_ascent"]
        self.line_descent = meta["line_descent"]
        aw, ah = meta["atlas"]
        self.kern = dict(meta["kern"])
        for ch in meta["glyphs"]:                    # figures are all as wide as each other, so a narrow 1 stands apart from what is not a figure
            if ours and not ch.isdigit():
                self.kern.setdefault("1" + ch, -110)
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

    @lru_cache(maxsize=4096)            # noqa: B019 - fonts are loaded once and kept
    def measure(self, text: str, size: float, tracking: float = 0.0) -> float:
        """Width in pixels of ``text`` at ``size`` (pixels per em)."""
        k = size / self.upm
        width, prev = 0.0, ""
        for ch in text:
            width += (self.glyph(ch).advance + self.kern.get(prev + ch, 0)) * k + tracking
            prev = ch
        return max(0.0, width - (tracking if text else 0.0))

    @lru_cache(maxsize=4096)            # noqa: B019 - most of a screen's text is the same frame after frame
    def layout(self, text: str, size: float, tracking: float = 0.0) -> list:
        """(glyph, pen_x) for each visible glyph, pen_x from the start of the line."""
        k = size / self.upm
        pen, prev, out = 0.0, "", []
        for ch in text:
            g = self.glyph(ch)
            pen += self.kern.get(prev + ch, 0) * k
            if g.w:
                out.append((g, pen))
            pen += g.advance * k + tracking
            prev = ch
        return out

    @cached_property
    def field(self) -> np.ndarray:
        """The atlas's distances (H x W, 0..1, 0.5 on the outline), read once for ``paint``."""
        import pygame

        img = pygame.image.load(str(self.image_path))
        return pygame.surfarray.array_red(img).T.astype(np.float32) / 255.0

    def paint(self, text: str, size: float, tracking: float = 0.0, pad: int = 2) -> np.ndarray:
        """A line of text as coverage (H x W, 0..1), for painting letters into textures: printed pages, keys, signs.

        ``size`` is pixels per em. The picture is the line's ascent and descent tall, plus ``pad`` all round. Uses
        no OpenGL, so it can run on any thread.
        """
        k, ke = size / self.base, size / self.upm
        w = math.ceil(self.measure(text, size, tracking)) + 2 * pad
        up = self.line_ascent * ke
        h = math.ceil(up - self.line_descent * ke) + 2 * pad
        out = np.zeros((h, w), np.float32)
        ah, aw = self.field.shape
        for g, pen in self.layout(text, size, tracking):
            x0, y0 = pad + pen + g.left * k, pad + up - g.top * k          # the glyph's box, in the picture
            c0, c1 = max(0, math.floor(x0)), min(w, math.ceil(x0 + g.w * k))
            r0, r1 = max(0, math.floor(y0)), min(h, math.ceil(y0 + g.h * k))
            if c1 <= c0 or r1 <= r0:
                continue
            u = np.clip((np.arange(c0, c1) + 0.5 - x0) / k, 0.5, g.w - 0.5) + g.u0 * aw - 0.5
            v = np.clip((np.arange(r0, r1) + 0.5 - y0) / k, 0.5, g.h - 0.5) + g.v0 * ah - 0.5
            i, j = np.floor(v).astype(int), np.floor(u).astype(int)
            fv, fu = (v - i)[:, None], (u - j)[None, :]
            i1, j1 = np.minimum(i + 1, ah - 1), np.minimum(j + 1, aw - 1)
            f = self.field
            d = ((f[np.ix_(i, j)] * (1 - fu) + f[np.ix_(i, j1)] * fu) * (1 - fv)
                 + (f[np.ix_(i1, j)] * (1 - fu) + f[np.ix_(i1, j1)] * fu) * fv)
            cover = np.clip((d - 0.5) * 2 * self.spread * k + 0.5, 0.0, 1.0)
            out[r0:r1, c0:c1] = np.maximum(out[r0:r1, c0:c1], cover)
        return out


@lru_cache(maxsize=8)
def font_data(weight: str = "regular") -> FontData:
    return FontData(weight if weight in WEIGHTS or weight in UI else "regular")

"""Build signed-distance-field font atlases for the engine from Arcadium's typeface.

The typeface is generated in code (``arcadium/gfx/typeface.py``). For each
weight this script fills every glyph with the non-zero winding rule at 8x
resolution (glyphs are unions of overlapping strokes), measures each atlas
texel's distance to the filled shape's true boundary, packs the glyphs into
one atlas and writes:

    arcadium/engine/data/fonts/sans-<weight>.png    distance atlas (grey)
    arcadium/engine/data/fonts/sans-<weight>.json   metrics, glyph boxes, kerning

Run it after changing the typeface:  python tools/build_sdf_fonts.py
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "arcadium" / "engine" / "data" / "fonts"
BASE = 56          # atlas pixels per em
SPREAD = 8         # distance encoded each side of the outline, in atlas pixels
SS = 8             # supersampling of the filled shape
ATLAS_W = 1024
CHUNK = 1024       # texels per distance batch


def fill_nonzero(contours, w: int, h: int) -> np.ndarray:
    """Boolean mask of the shape (pixel centres), with the non-zero winding rule. Points are (x, y), y down."""
    segs = []
    for c in contours:
        n = len(c)
        for i in range(n):
            x0, y0 = c[i]
            x1, y1 = c[(i + 1) % n]
            if y0 != y1:
                segs.append((x0, y0, x1, y1))
    mask = np.zeros((h, w), dtype=bool)
    if not segs:
        return mask
    s = np.array(segs, dtype=np.float64)
    x0, y0, x1, y1 = s[:, 0], s[:, 1], s[:, 2], s[:, 3]
    lo, hi = np.minimum(y0, y1), np.maximum(y0, y1)
    direction = np.where(y1 > y0, 1, -1)
    xs = np.arange(w) + 0.5
    for row in range(h):
        y = row + 0.5
        sel = (lo <= y) & (y < hi)
        if not sel.any():
            continue
        t = (y - y0[sel]) / (y1[sel] - y0[sel])
        cx = x0[sel] + t * (x1[sel] - x0[sel])
        order = np.argsort(cx)
        cx, wd = cx[order], direction[sel][order]
        winding = np.cumsum(wd)
        for k in range(len(cx) - 1):
            if winding[k] != 0:
                mask[row, (xs >= cx[k]) & (xs < cx[k + 1])] = True
    return mask


def boundary_points(mask: np.ndarray) -> np.ndarray:
    """Centres of mask pixels that touch the outside (the shape's edge), as (x, y)."""
    pad = np.pad(mask, 1, constant_values=False)
    inner = pad[1:-1, 1:-1]
    edge = inner & ~(pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:])
    ys, xs = np.nonzero(edge)
    return np.stack([xs + 0.5, ys + 0.5], axis=1)


def glyph_sdf(contours, scale: float):
    """Distance image for one glyph: (image uint8, left, top, w, h) with left/top relative to the pen at the baseline."""
    pts = [p for c in contours for p in c]
    x_min, x_max = min(p[0] for p in pts), max(p[0] for p in pts)
    y_min, y_max = min(p[1] for p in pts), max(p[1] for p in pts)
    left = math.floor(x_min * scale) - SPREAD
    top = math.ceil(y_max * scale) + SPREAD               # font units are y up
    w = math.ceil(x_max * scale) - math.floor(x_min * scale) + 2 * SPREAD
    h = math.ceil(y_max * scale) - math.floor(y_min * scale) + 2 * SPREAD
    hs = [[((x * scale - left) * SS, (top - y * scale) * SS) for x, y in c] for c in contours]
    mask = fill_nonzero(hs, w * SS, h * SS)
    edge = boundary_points(mask)
    ty, tx = np.mgrid[0:h, 0:w]
    centres = np.stack([(tx.ravel() + 0.5) * SS, (ty.ravel() + 0.5) * SS], axis=1)
    dist = np.empty(len(centres))
    for i in range(0, len(centres), CHUNK):
        c = centres[i:i + CHUNK]
        d2 = ((c[:, None, :] - edge[None, :, :]) ** 2).sum(axis=2)
        dist[i:i + CHUNK] = np.sqrt(d2.min(axis=1)) / SS
    inside = mask[np.clip((centres[:, 1]).astype(int), 0, mask.shape[0] - 1),
                  np.clip((centres[:, 0]).astype(int), 0, mask.shape[1] - 1)]
    signed = np.where(inside, dist, -dist)
    img = np.clip(0.5 + signed / (2 * SPREAD), 0.0, 1.0)
    return (img.reshape(h, w) * 255 + 0.5).astype(np.uint8), left, top, w, h


def pack(sizes: dict) -> tuple[dict, int]:
    """Shelf-pack glyph boxes into a fixed-width atlas. Returns positions and the atlas height."""
    pos, x, y, shelf = {}, 1, 1, 0
    for ch in sorted(sizes, key=lambda c: -sizes[c][1]):
        w, h = sizes[ch]
        if x + w + 1 > ATLAS_W:
            x, y, shelf = 1, y + shelf + 1, 0
        pos[ch] = (x, y)
        x += w + 1
        shelf = max(shelf, h)
    height = 1 << max(6, math.ceil(math.log2(y + shelf + 1)))
    return pos, height


def build(weight: str) -> Path:
    from arcadium.gfx import typeface as T

    scale = BASE / T.UPM
    outlines = T.glyph_outlines(weight)
    glyphs, images = {}, {}
    for ch, (advance, contours) in sorted(outlines.items(), key=lambda kv: ord(kv[0])):
        if contours:
            img, left, top, w, h = glyph_sdf(contours, scale)
            images[ch] = img
            glyphs[ch] = {"advance": advance, "left": left, "top": top, "w": w, "h": h}
        else:
            glyphs[ch] = {"advance": advance}
    pos, height = pack({ch: (im.shape[1], im.shape[0]) for ch, im in images.items()})
    atlas = np.zeros((height, ATLAS_W), dtype=np.uint8)
    for ch, im in images.items():
        x, y = pos[ch]
        atlas[y:y + im.shape[0], x:x + im.shape[1]] = im
        glyphs[ch]["x"], glyphs[ch]["y"] = x, y
    OUT.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame

    surf = pygame.Surface((ATLAS_W, height))
    rgb = np.repeat(atlas.T[:, :, None], 3, axis=2)
    pygame.surfarray.blit_array(surf, rgb)
    png = OUT / f"sans-{weight}.png"
    pygame.image.save(surf, str(png))
    meta = {
        "base": BASE, "spread": SPREAD, "upm": T.UPM, "cap": T.CAP, "xheight": T.XH,
        "ascent": T.ASC, "descent": T.DESC, "line_ascent": T.LINE_ASC, "line_descent": T.LINE_DESC,
        "atlas": [ATLAS_W, height],
        "glyphs": glyphs,
        "kern": {a + b: v for (a, b), v in T.KERN.items() if v},
    }
    (OUT / f"sans-{weight}.json").write_text(json.dumps(meta, separators=(",", ":"), ensure_ascii=False),
                                             encoding="utf-8")
    return png


def main() -> int:
    sys.path.insert(0, str(ROOT))
    from arcadium.gfx import typeface as T

    for weight in T.WEIGHTS:
        png = build(weight)
        print(f"{weight:9} -> {png.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Build signed-distance-field font atlases for the engine: Arcadium's typeface, and Inter for the interface.

The typeface is generated in code (``arcadium/gfx/typeface.py``). For each
weight this script fills every glyph with the non-zero winding rule at 8x
resolution (glyphs are unions of overlapping strokes), measures each atlas
texel's distance to the filled shape's true boundary, packs the glyphs into
one atlas and writes:

    arcadium/engine/data/fonts/sans-<weight>.png    distance atlas (grey)
    arcadium/engine/data/fonts/sans-<weight>.json   metrics, glyph boxes, kerning

Run it after changing the typeface:  python tools/build_sdf_fonts.py
The interface's family (``ui-<weight>``) is cut from the font Inter (SIL Open Font License, ``ui-LICENSE.txt``), which
has to be installed for that:  python tools/build_sdf_fonts.py /usr/share/fonts/inter/Inter.ttc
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
    return mask_sdf(fill_nonzero(hs, w * SS, h * SS), w, h), left, top, w, h


def mask_sdf(mask: np.ndarray, w: int, h: int) -> np.ndarray:
    """The distance image (uint8, w x h) of a shape drawn ``SS`` times as large."""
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
    return (img.reshape(h, w) * 255 + 0.5).astype(np.uint8)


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
    glyphs, images = {}, {}
    for ch, (advance, contours) in sorted(T.glyph_outlines(weight).items(), key=lambda kv: ord(kv[0])):
        glyphs[ch] = {"advance": advance}
        if contours:
            images[ch], left, top, w, h = glyph_sdf(contours, scale)
            glyphs[ch] |= {"left": left, "top": top, "w": w, "h": h}
    return save(f"sans-{weight}", glyphs, images, {
        "upm": T.UPM, "cap": T.CAP, "xheight": T.XH, "ascent": T.ASC, "descent": T.DESC, "line_ascent": T.LINE_ASC,
        "line_descent": T.LINE_DESC, "kern": {a + b: v for (a, b), v in T.KERN.items() if v}})


# the interface's family, cut from Inter's own files: our name for a weight, and Inter's (family, style)
UI = {"regular": ("Inter", "Regular"), "medium": ("Inter", "Medium"), "semibold": ("Inter", "SemiBold"),
      "bold": ("Inter", "Bold"), "display": ("Inter Display", "SemiBold")}


def shaper(path: str, index: int):
    """How far the pen moves for a text, kerning included, asked of HarfBuzz (font files keep kerning in a table of rules)."""
    import ctypes as C
    import ctypes.util

    hb = C.CDLL(ctypes.util.find_library("harfbuzz"))
    for name in ("blob_create_from_file", "face_create", "font_create", "buffer_create", "buffer_get_glyph_positions"):
        getattr(hb, "hb_" + name).restype = C.c_void_p
    p = C.c_void_p
    font = p(hb.hb_font_create(p(hb.hb_face_create(p(hb.hb_blob_create_from_file(path.encode())), index))))

    def advance(text: str) -> int:
        buf, n = p(hb.hb_buffer_create()), C.c_uint()
        raw = text.encode()
        hb.hb_buffer_add_utf8(buf, raw, len(raw), 0, len(raw))
        hb.hb_buffer_guess_segment_properties(buf)
        hb.hb_shape(font, buf, None, 0)
        got = C.cast(p(hb.hb_buffer_get_glyph_positions(buf, C.byref(n))), C.POINTER(C.c_int32))
        total = sum(got[i * 5] for i in range(n.value))
        hb.hb_buffer_destroy(buf)
        return total

    return advance


def build_ui(path: str, weight: str) -> Path:
    from pygame import freetype

    from arcadium.gfx import typeface as T

    freetype.init()
    index = next(i for i in range(64) if (f := freetype.Font(path, font_index=i)).name == UI[weight][0] and _style(f, path, i) == UI[weight][1])
    font, advance = freetype.Font(path, font_index=index), shaper(path, index)
    big = BASE * SS
    glyphs, images = {}, {}
    for ch in sorted(T.glyph_outlines("regular")):
        glyphs[ch] = {"advance": advance(ch)}
        raw, (gw, gh) = font.render_raw(ch, size=big)
        ink = np.frombuffer(raw, np.uint8).reshape(gh, gw) if gw and gh else np.zeros((0, 0), np.uint8)
        if not ink.any():
            continue
        box = font.get_rect(ch, size=big)
        left, top = math.floor(box.x / SS) - SPREAD, math.ceil(box.y / SS) + SPREAD
        w = math.ceil((box.x + gw) / SS) + SPREAD - left
        h = top - math.floor((box.y - gh) / SS) + SPREAD
        mask = np.zeros((h * SS, w * SS), bool)
        y0, x0 = top * SS - box.y, box.x - left * SS
        mask[y0:y0 + gh, x0:x0 + gw] = ink > 127
        images[ch] = mask_sdf(mask, w, h)
        glyphs[ch] |= {"left": left, "top": top, "w": w, "h": h}
    upm = 2048
    tall = lambda ch: round(font.get_rect(ch, size=big).h / big * upm)  # noqa: E731
    letters = [ch for ch in glyphs if ch.isascii() and not ch.isspace()]
    kern = {a + b: v for a in letters for b in letters if (v := advance(a + b) - glyphs[a]["advance"] - glyphs[b]["advance"])}
    return save(f"ui-{weight}", glyphs, images, {
        "upm": upm, "cap": tall("H"), "xheight": tall("x"), "ascent": 1984, "descent": -494, "line_ascent": 1984, "line_descent": -494, "kern": kern})


def _style(font, path: str, index: int) -> str:
    """A face's style, from the file's own name table (names 17 and 2)."""
    import struct

    data = Path(path).read_bytes()
    at = struct.unpack_from(">I", data, 12 + 4 * index)[0]
    names = next(struct.unpack_from(">I", data, at + 12 + 16 * i + 8)[0] for i in range(struct.unpack_from(">H", data, at + 4)[0])
                 if data[at + 12 + 16 * i:at + 16 + 16 * i] == b"name")
    count, text = struct.unpack_from(">HH", data, names + 2)
    found = {}
    for i in range(count):
        plat, _enc, _lang, name, size, off = struct.unpack_from(">6H", data, names + 6 + 12 * i)
        if plat == 3:
            found[name] = data[names + text + off:names + text + off + size].decode("utf-16-be")
    return found.get(17, found.get(2, "")).replace(" ", "")


def save(name: str, glyphs: dict, images: dict, metrics: dict) -> Path:
    """Write the atlas and what the engine needs to know about it."""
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
    png = OUT / f"{name}.png"
    pygame.image.save(surf, str(png))
    meta = {"base": BASE, "spread": SPREAD, "atlas": [ATLAS_W, height], "glyphs": glyphs, **metrics}
    (OUT / f"{name}.json").write_text(json.dumps(meta, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    return png


def main() -> int:
    sys.path.insert(0, str(ROOT))
    from arcadium.gfx import typeface as T

    if len(sys.argv) > 1:
        made = [build_ui(sys.argv[1], weight) for weight in (sys.argv[2:] or UI)]
    else:
        made = [build(weight) for weight in T.WEIGHTS]
    for png in made:
        print(png.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

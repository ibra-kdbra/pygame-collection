"""Sprite atlases: many images packed into one texture, drawn in one batch.

Each sprite is packed with its edge pixels repeated into a small border, so
linear filtering and the first mip levels never pick up a neighbour.
Animation strips and grids become numbered frames (``"run:0"``, ``"run:1"``...).

    atlas = Atlas(ctx)
    atlas.add("coin", "coin.png")
    atlas.add_sheet("run", "hero_run.png", 64, 64)
    atlas.build()
    canvas.sprite(atlas, "run:3", x, y)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import textures

PAD = 4          # repeated edge pixels around every sprite


@dataclass(frozen=True)
class Region:
    """Where a sprite sits in the atlas: its size in pixels and its uv rectangle."""

    w: int
    h: int
    u0: float
    v0: float
    u1: float
    v1: float

    @property
    def uv(self) -> tuple[float, float, float, float]:
        return (self.u0, self.v0, self.u1, self.v1)


class Atlas:
    """Collects images, then packs them into one texture with ``build()``."""

    def __init__(self, ctx, *, srgb: bool = True, max_size: int = 8192):
        self.ctx = ctx
        self.srgb = srgb
        self.max_size = max_size
        self._pending: dict[str, np.ndarray] = {}
        self.regions: dict[str, Region] = {}
        self.texture: textures.Texture | None = None

    # ------------------------------------------------------------------ input
    def add(self, name: str, image) -> None:
        """Add an image: a file path, a pygame surface or an H x W x 3/4 array."""
        self._pending[name] = _as_rgba(image)

    def add_sheet(self, name: str, image, frame_w: int, frame_h: int, count: int | None = None) -> int:
        """Split a strip or grid into frames ``name:0``, ``name:1``... (row by row). Returns the frame count."""
        rgba = _as_rgba(image)
        rows, cols = rgba.shape[0] // frame_h, rgba.shape[1] // frame_w
        total = rows * cols if count is None else min(count, rows * cols)
        for i in range(total):
            r, c = divmod(i, cols)
            self._pending[f"{name}:{i}"] = rgba[r * frame_h:(r + 1) * frame_h, c * frame_w:(c + 1) * frame_w]
        return total

    # ------------------------------------------------------------------ packing
    def build(self) -> textures.Texture:
        """Pack everything added so far (with anything packed before) into one texture."""
        if self.texture is not None:
            self.texture.release()
        items = sorted(self._pending.items(), key=lambda kv: (-kv[1].shape[0], -kv[1].shape[1], kv[0]))
        width = _choose_width(items, self.max_size)
        places, height = _shelf_pack([(img.shape[1] + PAD * 2, img.shape[0] + PAD * 2) for _, img in items], width)
        if height > self.max_size:
            raise ValueError(f"atlas would be {width}x{height}, over the {self.max_size} limit")
        height = _next_pow2(height)
        sheet = np.zeros((height, width, 4), np.uint8)
        self.regions = {}
        for (name, img), (x, y) in zip(items, places, strict=True):
            h, w = img.shape[:2]
            padded = np.pad(img, ((PAD, PAD), (PAD, PAD), (0, 0)), mode="edge")
            sheet[y:y + h + PAD * 2, x:x + w + PAD * 2] = padded
            x0, y0 = x + PAD, y + PAD
            self.regions[name] = Region(w, h, x0 / width, y0 / height, (x0 + w) / width, (y0 + h) / height)
        self.texture = textures.from_array(self.ctx, sheet, srgb=self.srgb, bleed=False, name="atlas")
        self.texture.gl.build_mipmaps(0, 2)        # the edge border covers two mip levels
        return self.texture

    def __getitem__(self, name: str) -> Region:
        return self.regions[name]

    def __contains__(self, name: str) -> bool:
        return name in self.regions

    def frames(self, name: str) -> list[str]:
        """The frame names of an animation added with ``add_sheet``."""
        out, i = [], 0
        while f"{name}:{i}" in self.regions:
            out.append(f"{name}:{i}")
            i += 1
        return out

    def release(self) -> None:
        if self.texture is not None:
            self.texture.release()
            self.texture = None


def _as_rgba(image) -> np.ndarray:
    if isinstance(image, np.ndarray):
        arr = image
        if arr.ndim == 3 and arr.shape[2] == 3:
            arr = np.concatenate([arr, np.full(arr.shape[:2] + (1,), 255, np.uint8)], axis=2)
        return np.ascontiguousarray(arr, dtype=np.uint8)
    if hasattr(image, "get_size"):
        return textures.surface_to_rgba(image)
    return textures.load_rgba(image)


def _next_pow2(n: int) -> int:
    p = 1
    while p < n:
        p <<= 1
    return p


def _choose_width(items, max_size: int) -> int:
    area = sum((img.shape[0] + PAD * 2) * (img.shape[1] + PAD * 2) for _, img in items)
    widest = max((img.shape[1] + PAD * 2 for _, img in items), default=1)
    width = _next_pow2(max(widest, int(area ** 0.5)))
    return min(max(width, 64), max_size)


def _shelf_pack(sizes, width: int):
    """Place boxes (already sorted tallest first) on shelves. Returns positions and the used height."""
    places, x, y, shelf = [], 0, 0, 0
    for w, h in sizes:
        if w > width:
            raise ValueError(f"a {w}px-wide sprite does not fit a {width}px atlas")
        if x + w > width:
            x, y, shelf = 0, y + shelf, 0
        places.append((x, y))
        x += w
        shelf = max(shelf, h)
    return places, y + shelf

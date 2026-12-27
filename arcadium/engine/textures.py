"""Textures: images on the GPU, loaded from files, pygame surfaces or arrays.

Colour images are stored as sRGB textures, so the GPU filters and mipmaps them
in linear light (no dark fringes when scaled down) and shaders read linear
values. Data images (normal maps, masks, heights) are stored as they are.

Transparent pixels take the colour of their nearest visible neighbour before
upload ("alpha bleeding"), so filtering never pulls a dark or random colour in
around a sprite's edge.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

GL_SRGB8_ALPHA8 = 0x8C43


class Texture:
    """A GPU texture plus how to read it.

    ``linear`` is True when sampling returns linear light (sRGB colour images),
    False when it returns the stored values (data, or colour kept as sRGB).
    """

    def __init__(self, gl, *, linear: bool, mipmaps: bool = False, name: str = ""):
        self.gl = gl
        self.linear = linear
        self.mipmaps = mipmaps
        self.name = name

    @property
    def size(self) -> tuple[int, int]:
        return self.gl.size

    @property
    def width(self) -> int:
        return self.gl.size[0]

    @property
    def height(self) -> int:
        return self.gl.size[1]

    def use(self, location: int = 0) -> None:
        self.gl.use(location)

    def write(self, rgba: np.ndarray) -> None:
        """Replace the pixels (same size, H x W x 4 uint8, top row first)."""
        self.gl.write(np.ascontiguousarray(rgba, dtype=np.uint8).tobytes())
        if self.mipmaps:
            self.gl.build_mipmaps()

    def release(self) -> None:
        self.gl.release()


def bleed_alpha(rgba: np.ndarray, passes: int = 8) -> np.ndarray:
    """Give fully transparent pixels the average colour of nearby visible ones.

    Each pass grows the coloured area by one pixel; the rest of the transparent
    area takes the image's mean visible colour. Alpha is left unchanged.
    """
    out = rgba.copy()
    alpha = out[..., 3]
    known = alpha > 0
    if known.all() or not known.any():
        return out
    rgb = out[..., :3].astype(np.float32)
    h, w = known.shape
    ways = ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1))
    for _ in range(passes):
        near = np.zeros_like(known)
        for dy, dx in ways:
            near |= np.roll(known, (dy, dx), (0, 1))
        y, x = np.nonzero(near & ~known)                    # only the rim that grows: a picture is large, and its edges are not
        if not len(y):
            break
        total, count = np.zeros((len(y), 3), np.float32), np.zeros(len(y), np.float32)
        for dy, dx in ways:
            v, u = (y - dy) % h, (x - dx) % w
            k = known[v, u]
            total += rgb[v, u] * k[:, None]
            count += k
        rgb[y, x] = total / count[:, None]
        known = known.copy()
        known[y, x] = True
    if (~known).any():
        rgb[~known] = rgb[alpha > 0].mean(axis=0)
    out[..., :3] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
    return out


def surface_to_rgba(surface) -> np.ndarray:
    """A pygame surface as an H x W x 4 uint8 array, top row first."""
    import pygame

    w, h = surface.get_size()
    raw = pygame.image.tobytes(surface, "RGBA")
    return np.frombuffer(raw, np.uint8).reshape(h, w, 4).copy()


def load_rgba(path) -> np.ndarray:
    """Read an image file (PNG, JPG, ...) as H x W x 4 uint8."""
    import pygame

    return surface_to_rgba(pygame.image.load(str(path)))


def from_array(ctx, rgba: np.ndarray, *, srgb: bool = True, mipmaps: bool = True, bleed: bool = True,
               repeat: bool = False, nearest: bool = False, anisotropy: float = 8.0, name: str = "") -> Texture:
    """Upload an H x W x 4 (or x 3) uint8 array, top row first."""
    arr = np.asarray(rgba)
    if arr.ndim != 3 or arr.shape[2] not in (3, 4):
        raise ValueError(f"expected an H x W x 3/4 image, got {arr.shape}")
    if arr.shape[2] == 3:
        arr = np.concatenate([arr, np.full(arr.shape[:2] + (1,), 255, arr.dtype)], axis=2)
    arr = np.ascontiguousarray(arr, dtype=np.uint8)
    if bleed:
        arr = bleed_alpha(arr)
    h, w = arr.shape[:2]
    tex = ctx.texture((w, h), 4, arr.tobytes(), internal_format=GL_SRGB8_ALPHA8 if srgb else None)
    tex.repeat_x = tex.repeat_y = repeat
    mipmaps = mipmaps and not nearest
    if nearest:
        tex.filter = (ctx.NEAREST, ctx.NEAREST)
    elif mipmaps:
        tex.build_mipmaps()
        tex.filter = (ctx.LINEAR_MIPMAP_LINEAR, ctx.LINEAR)
        if anisotropy > 1.0:
            try:
                tex.anisotropy = anisotropy
            except Exception:  # noqa: BLE001, S110 - anisotropic filtering is optional
                pass
    else:
        tex.filter = (ctx.LINEAR, ctx.LINEAR)
    return Texture(tex, linear=srgb, mipmaps=mipmaps, name=name)


class Later:
    """A texture whose picture is ready but not on the GPU yet: it goes up the first time something draws with it.

    Takes ``from_array``'s arguments. Making one uses no OpenGL, so textures can be painted ahead of time on
    another thread, and materials can hold them straight away.
    """

    def __init__(self, ctx, rgba: np.ndarray, **kw):
        self.ctx = ctx
        self.name = kw.get("name", "")
        if kw.get("bleed", True) and np.shape(rgba)[2] == 4:            # the slow part of an upload: done here, on whichever thread this is
            rgba, kw = bleed_alpha(np.asarray(rgba, np.uint8)), {**kw, "bleed": False}
        self._waiting = (rgba, kw)
        self._texture: Texture | None = None

    @property
    def uploaded(self) -> bool:
        return self._waiting is None

    def upload(self) -> None:
        """Send it to the GPU now, if it isn't there yet."""
        if self._texture is None:
            rgba, kw = self._waiting
            self._texture, self._waiting = from_array(self.ctx, rgba, **kw), None

    @property
    def gl(self):
        self.upload()
        return self._texture.gl

    def release(self) -> None:
        if self._texture is not None:
            self._texture.release()


def from_surface(ctx, surface, **kw) -> Texture:
    """Upload a pygame surface (the bridge uses this for legacy frames)."""
    return from_array(ctx, surface_to_rgba(surface), **kw)


def load(ctx, path, **kw) -> Texture:
    """Load an image file as a texture (``srgb=False`` for normal maps and other data)."""
    kw.setdefault("name", Path(path).stem)
    return from_array(ctx, load_rgba(path), **kw)


def normal_map_from_height(height: np.ndarray, strength: float = 2.0) -> np.ndarray:
    """Tangent-space normal map (H x W x 4 uint8, green up) from a 0..1 height field."""
    h = np.asarray(height, np.float32)
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5
    nx, ny, nz = -dx * strength, dy * strength, np.ones_like(h)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    n = np.stack([nx * inv, ny * inv, nz * inv], axis=-1)
    out = np.empty(h.shape + (4,), np.uint8)
    out[..., :3] = np.clip((n * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    out[..., 3] = 255
    return out

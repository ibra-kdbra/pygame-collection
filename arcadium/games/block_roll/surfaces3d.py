"""The painted surfaces of Tumble Block: old stone and its carvings, baked clay, lake beds, water, ice, leaves and snow.

Everything is painted with noise when it is needed: there are no picture files. Nothing here uses OpenGL, so a lake can be
painted on another thread. Pictures are H x W x 4 uint8, top row first; repeating ones wrap round. Most are only light and
dark: the colour comes from the material, so the same stone serves all four places.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import procedural, textures
from ...engine.painting import colour, mix, rgba, step

F32 = np.float32
FACES = 2                                            # the carved tops come as a picture of so many by so many floors
_fbm = procedural.fbm


def _norm(height, strength: float) -> np.ndarray:
    return textures.normal_map_from_height(height, strength)


# ---------------------------------------------------------------------------- stone
def _weather(size: int, seed: int, worn: float = 1.0):
    """What every piece of old stone has: (its tone, its relief), both about 0..1. It repeats. ``worn``: how pitted it is."""
    broad, stain = _fbm(size, size, 3, 5, 0.55, seed), _fbm(size, size, 5, 4, 0.55, seed + 1)
    grain = _fbm(size, size, 44, 3, 0.62, seed + 2)
    pits = step(0.6, 0.8, _fbm(size, size, 19, 5, 0.62, seed + 3)) * worn
    tone = 0.83 + 0.24 * (broad - 0.5) + 0.2 * (grain - 0.5) - 0.2 * pits - 0.16 * step(0.55, 0.95, stain)
    return tone, 0.5 * broad + 0.34 * grain - 0.6 * pits


def stone(size: int = 512, seed: int = 11):
    """Dressed stone that has stood in the weather. (colour, normals)"""
    tone, relief = _weather(size, seed)
    warm = _fbm(size, size, 4, 3, 0.5, seed + 7)[..., None]
    rgb = tone[..., None] * (1 + (warm - 0.5) * np.array((0.07, 0.0, -0.11), F32))
    return rgba(rgb), _norm(relief, 4.2)


def _segment(x, y, a, b):
    """How far each point is from the line from ``a`` to ``b``."""
    ax, ay, bx, by = *a, *b
    dx, dy = bx - ax, by - ay
    k = np.clip(((x - ax) * dx + (y - ay) * dy) / max(dx * dx + dy * dy, 1e-9), 0, 1)
    return np.hypot(x - ax - dx * k, y - ay - dy * k)


def _groove(d, wide: float):
    """A line cut into the stone: 1 in its middle, 0 outside."""
    return 1 - step(wide * 0.35, wide, np.abs(d))


MOTIFS = ("plain", "leaf", "moth", "star", "thread")


def motif(kind: str, x, y):
    """The lines of a carving, 0..1, on a floor that runs from -1 to 1 both ways."""
    edge = np.maximum(np.abs(x), np.abs(y))
    a = np.arctan2(y, x)
    out = _groove(edge - 0.8, 0.042)
    if kind == "leaf":                               # a leaf with its veins, blown there and pressed into the stone
        u, v = (x + y) * 0.7071 + 0.04, (y - x) * 0.7071
        long = np.clip((u + 0.50) / 1.06, 0, 1)
        half = 0.33 * np.sin(long * math.pi) ** 0.8 * (1.15 - 0.45 * long)
        inside = (u > -0.50) & (u < 0.56)
        out = np.maximum(out, _groove(np.abs(v) - half, 0.030) * inside)
        out = np.maximum(out, 1 - step(0.016, 0.040, _segment(u, v, (-0.68, 0.0), (0.54, 0.0))))
        for at in (-0.30, -0.12, 0.06, 0.24):
            vein = 1 - step(0.012, 0.030, _segment(u, np.abs(v), (at, 0.0), (at + 0.20, 0.26)))
            out = np.maximum(out, vein * (np.abs(v) < half) * inside)
    elif kind == "moth":                             # a moth with its wings spread
        u = np.abs(x)
        upper = np.hypot((u - 0.32) / 0.3, (y - 0.14 - 0.35 * (u - 0.3)) / 0.22) - 1
        lower = np.hypot((u - 0.2) / 0.2, (y + 0.24) / 0.2) - 1
        out = np.maximum(out, _groove(np.minimum(upper, lower) * 0.24, 0.032))
        out = np.maximum(out, _groove(np.hypot(u - 0.36, y - 0.17) - 0.07, 0.028))
        out = np.maximum(out, 1 - step(0.02, 0.05, _segment(x, y, (0, -0.38), (0, 0.34))))
        out = np.maximum(out, 1 - step(0.014, 0.034, _segment(u, y, (0.0, 0.34), (0.16, 0.54))))
    elif kind == "star":                             # frost: six arms with their barbs
        for k in range(6):
            t = k * math.pi / 3 + math.pi / 6
            u, v = x * math.cos(t) + y * math.sin(t), np.abs(-x * math.sin(t) + y * math.cos(t))
            out = np.maximum(out, 1 - step(0.016, 0.042, _segment(u, v, (0, 0), (0.62, 0))))
            for at, long in ((0.24, 0.13), (0.42, 0.15)):
                out = np.maximum(out, 1 - step(0.014, 0.036, _segment(u, v, (at, 0), (at + long * 0.6, long))))
    elif kind == "thread":                           # one line that never crosses itself
        for far in (0.56, 0.3):
            gap = np.abs(((a / (math.pi / 2)) + (0.5 if far > 0.4 else 0.0)) % 1 - 0.5) < 0.07 / far
            out = np.maximum(out, _groove(edge - far, 0.036) * ~gap)
        out = np.maximum(out, 1 - step(0.05, 0.1, edge))
    return out


def carved(kind: str = "plain", size: int = 1024, seed: int = 31):
    """The tops of the floors, ``FACES`` x ``FACES`` of them, each worn in its own way: a line round the edge, and what is carved
    inside it. (colour, normals, the lines alone on black)"""
    tone, relief = _weather(size, seed, 0.35)
    k = size // FACES
    y, x = (np.mgrid[0:size, 0:size] % k + 0.5) / k * 2 - 1
    wander = (_fbm(size, size, 26, 2, 0.5, seed + 5) - 0.5) * 0.02                       # no line is quite straight any more
    cut = motif(kind, x + wander, -y + wander.T)
    worn = step(0.2, 0.62, _fbm(size, size, 7, 4, 0.55, seed + 6))                         # and here and there feet have rubbed it away
    depth = cut * (0.45 + 0.55 * worn)
    edge = np.maximum(np.abs(x), np.abs(y))
    tone = tone * (1 - 0.42 * depth) * (1 - 0.2 * step(0.88, 1.0, edge)) * (1.03 - 0.05 * edge)
    lines = np.repeat((cut * (0.72 + 0.28 * worn))[..., None], 3, axis=2)
    return rgba(np.repeat(tone[..., None], 3, axis=2)), _norm(relief * 0.8 - 0.85 * depth, 3.8), rgba(lines)


def clay(size: int = 512, seed: int = 61):
    """Baked clay, dry and old, with hair cracks all over. (colour, normals)"""
    broad, grain = _fbm(size, size, 4, 4, 0.55, seed), _fbm(size, size, 50, 3, 0.65, seed + 1)
    web = 1 - np.abs(_fbm(size, size, 7, 4, 0.55, seed + 2) * 2 - 1)
    hair = step(0.955, 0.99, web)
    tone = 0.86 + 0.3 * (broad - 0.5) + 0.2 * (grain - 0.5) - 0.42 * hair
    rgb = tone[..., None] * (1 + (broad - 0.5)[..., None] * np.array((0.0, -0.2, -0.3), F32))
    return rgba(rgb), _norm(0.4 * broad + 0.3 * grain - 0.8 * hair, 4.0)


def enamel(size: int = 256, seed: int = 71):
    """Glaze over hammered metal: normals only."""
    return _norm(0.7 * _fbm(size, size, 9, 2, 0.4, seed) + 0.1 * _fbm(size, size, 40, 2, 0.5, seed + 1), 2.2)


# ---------------------------------------------------------------------------- the lake and its shore
def bed(size: int = 512, seed: int = 81):
    """The bottom of a lake: sand in low ripples, coarser here and there, four metres of it. (colour, normals)"""
    broad, grain = _fbm(size, size, 4, 4, 0.55, seed), _fbm(size, size, 72, 3, 0.7, seed + 1)
    y, _x = np.mgrid[0:size, 0:size] / size
    rolls = 0.5 + 0.5 * np.sin((y * 11 + broad * 3.4) * math.tau)
    coarse = step(0.45, 0.8, _fbm(size, size, 6, 4, 0.55, seed + 2))
    tone = 0.76 + 0.09 * rolls * (1 - coarse) + (0.12 + 0.22 * coarse) * (grain - 0.5) + 0.2 * (broad - 0.5) - 0.12 * coarse
    rgb = tone[..., None] * (1 - coarse[..., None] * np.array((0.02, 0.06, 0.14), F32))
    return rgba(rgb), _norm(0.35 * rolls * (1 - coarse) + (0.25 + 0.5 * coarse) * grain, 3.4)


def caustics(size: int = 512, seed: int = 91) -> np.ndarray:
    """The net of light that ripples throw on the ground below them, on black."""
    a, b = _fbm(size, size, 7, 2, 0.45, seed), _fbm(size, size, 9, 2, 0.45, seed + 1)
    net = (1 - np.abs(a * 2 - 1)) ** 9 + 0.8 * (1 - np.abs(b * 2 - 1)) ** 9
    return rgba(np.clip(net * 0.8, 0, 1))


def turf(size: int = 512, seed: int = 101):
    """Grass and moss from above. (colour, normals)"""
    fine, tuft, broad = _fbm(size, size, 64, 3, 0.7, seed), _fbm(size, size, 15, 4, 0.6, seed + 1), _fbm(size, size, 4, 3, 0.5, seed + 2)
    tone = 0.5 + 0.34 * fine + 0.42 * (tuft - 0.5) + 0.3 * (broad - 0.5)
    rgb = tone[..., None] * (1 + (broad - 0.5)[..., None] * np.array((0.5, 0.1, -0.3), F32))
    return rgba(rgb), _norm(0.45 * fine + 0.9 * tuft, 5.0)


def ripples(size: int = 512, seed: int = 111) -> np.ndarray:
    """The skin of a quiet lake: normals."""
    return _norm(0.6 * _fbm(size, size, 6, 3, 0.45, seed) + 0.32 * _fbm(size, size, 21, 2, 0.5, seed + 1), 2.6)


def ice(size: int = 1024, seed: int = 121):
    """A frozen lake: dark clear ice, white cracks through it, and old snow blown across. (colour, normals, roughness)"""
    broad, fine = _fbm(size, size, 4, 5, 0.55, seed), _fbm(size, size, 36, 3, 0.6, seed + 1)
    crack = np.zeros((size, size), F32)
    for k, (cells, thin, much) in enumerate(((4, 0.012, 1.0), (7, 0.012, 0.75), (13, 0.014, 0.45))):
        n = _fbm(size, size, cells, 4, 0.42, seed + 10 + k)
        crack = np.maximum(crack, (1 - step(thin * 0.25, thin, np.abs(n - 0.5))) * much)
    milk = (1 - step(0.0, 0.09, np.abs(_fbm(size, size, 4, 4, 0.42, seed + 10) - 0.5))) * 0.35            # the ice is cloudy along its cracks
    snow = step(0.52, 0.72, 0.75 * broad + 0.25 * fine)
    deep, pale, white = colour((36, 92, 138)), colour((132, 196, 224)), colour((236, 244, 252))
    rgb = mix(np.broadcast_to(deep, (size, size, 3)), pale, np.clip(0.2 + 0.7 * (broad - 0.35) + milk, 0, 1))
    rgb = mix(rgb, np.broadcast_to(white, rgb.shape), np.clip(np.maximum(crack * 0.9, snow * (0.8 + 0.3 * fine)), 0, 1))
    rough = np.zeros((size, size, 3), F32)
    rough[..., 1] = np.clip(0.1 + 0.8 * snow + 0.5 * crack, 0, 1)
    rough[..., 2] = 1.0
    return rgba(rgb), _norm(0.5 * snow * (0.7 + 0.5 * fine) - 0.25 * crack + 0.04 * broad, 3.4), rgba(rough)


def snow(size: int = 512, seed: int = 131):
    """Snow: soft, with a little sparkle. (colour, normals)"""
    broad, fine = _fbm(size, size, 5, 4, 0.5, seed), _fbm(size, size, 80, 2, 0.6, seed + 1)
    return rgba(0.93 + 0.08 * (broad - 0.5) + 0.06 * (fine - 0.5)), _norm(0.7 * broad + 0.12 * fine, 3.0)


def pad(size: int = 256, seed: int = 151) -> np.ndarray:
    """A lily pad: a round leaf with one notch, and veins that run out from its stalk."""
    y, x = ((np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1).astype(F32)
    r, a = np.hypot(x, y), np.arctan2(y, x)
    veins = 1 - step(0.02, 0.09, np.abs(((a / math.tau * 17) % 1) - 0.5) * r)
    tone = 0.74 + 0.2 * r + 0.16 * (_fbm(size, size, 9, 3, 0.5, seed) - 0.5) - 0.1 * veins
    rim = step(0.86, 0.96, r)[..., None]
    rgb = tone[..., None] * (1 - rim * np.array((0.0, 0.28, 0.2), F32))
    notch = np.abs(a) < 0.2 * step(0.02, 0.5, r) + 0.02
    return rgba(rgb, step(1.0, 0.975, r + 0.012 * np.sin(a * 9)) * ~notch)


def glow(size: int = 128) -> np.ndarray:
    """A soft round light, on black."""
    y, x = ((np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1).astype(F32)
    a = np.clip(1 - np.hypot(x, y), 0, 1)
    return rgba(0.7 * a ** 2.4 + 0.3 * a ** 7)


def lit_wall(size: int = 64) -> np.ndarray:
    """A wall inside the block, lit by what floats before its middle: never quite dark, even in its corners."""
    y, x = ((np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1).astype(F32)
    return rgba(np.clip(0.3 + 0.75 * np.exp(-(x * x + y * y) * 1.6), 0, 1))


def honey(size: int = 128, seed: int = 181):
    """A pane of the block, as deep as honey: thick towards its edges, clearer before the light that floats behind its middle.
    (colour and how much it hides, what shines through)"""
    y, x = ((np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1).astype(F32)
    r2 = x * x + y * y
    flow = _fbm(size, size, 3, 4, 0.5, seed) - 0.5
    clear = np.exp(-r2 * 2.6)
    edge = step(0.72, 1.0, np.maximum(np.abs(x), np.abs(y)))
    tone = 0.82 + 0.3 * flow - 0.25 * edge
    lit = np.clip(0.34 + 0.72 * np.exp(-r2 * 1.5) + 0.35 * flow - 0.16 * edge, 0, 1)
    warm = np.stack([lit, lit ** 1.25, lit ** 1.7], axis=-1)                          # it reddens where it is thick
    return rgba(np.repeat(tone[..., None], 3, axis=2), np.clip(0.93 - 0.55 * clear + 0.25 * flow, 0, 1)), rgba(warm)


def beam(size: int = 64) -> np.ndarray:
    """Light that rises and thins out: bright in the last row, gone in the first. On black."""
    y = (np.arange(size, dtype=F32)[:, None] + 0.5) / size
    return rgba(np.repeat(y ** 2.6, 8, axis=1))


def aurora(size: int = 512, seed: int = 171) -> np.ndarray:
    """The northern lights as still ice shows them: curtains of green that turn violet at their far edge, on black."""
    y, x = ((np.mgrid[0:size, 0:size] + 0.5) / size).astype(F32)
    out = np.zeros((size, size, 3), F32)
    for k, (at, wide, much) in enumerate(((0.3, 0.11, 1.0), (0.62, 0.085, 0.8), (0.82, 0.06, 0.5))):
        bend = at + 0.09 * np.sin(x * math.tau + k * 2.1) + 0.035 * np.sin(x * math.tau * 3 + k) + 0.07 * (_fbm(size, size, 4, 2, 0.5, seed + k)[size // 3][None, :] - 0.5)
        up = (bend - y) / wide                       # 0 at the sharp lower hem, 1 where it has thinned out
        body = np.exp(-np.maximum(up, 0) * 1.7) * step(-0.12, 0.05, up)
        rays = 0.45 + 0.75 * _fbm(size, size, 24, 3, 0.6, seed + 9 + k)[size // 2][None, :]
        hue = mix(colour((70, 255, 170)), colour((150, 84, 255)), step(0.2, 1.7, up))
        out += (body * rays * much)[..., None] * hue
    return rgba(np.clip(out * step(0, 0.06, np.minimum(y, 1 - y))[..., None], 0, 1))


def mist(size: int = 256, seed: int = 161) -> np.ndarray:
    """A bank of mist from above: white, thick in the middle and frayed at its edges."""
    y, x = ((np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1).astype(F32)
    n = _fbm(size, size, 4, 5, 0.55, seed)
    a = step(1.0, 0.15, np.hypot(x, y)) * step(0.25, 0.85, n)
    return rgba(np.ones((size, size, 3), F32), a)


def shades(colours, seed: int = 0, wide: int = 64, root: float = 0.5, tip: float = 1.12) -> np.ndarray:
    """A chart of colours for leaves or grass: a colour of its own in each column, dark at the root (the last row) and
    light at the tip. ``colours`` is a list of (colour, how common)."""
    rng = np.random.default_rng(seed)
    names = [colour(c) for c, _n in colours]
    share = np.array([n for _c, n in colours], np.float64)
    row = np.stack([names[i] for i in rng.choice(len(names), wide, p=share / share.sum())]) * rng.uniform(0.86, 1.14, (wide, 1))
    return rgba(np.clip(row[None] * np.linspace(tip, root, 16)[:, None, None], 0, 1))


def petals() -> np.ndarray:
    """What the colour of a flower is multiplied by, from the tips of its petals (the first row) to its button (the last)."""
    v = np.linspace(0, 1, 32)[:, None]
    rgb = np.where(v < 0.78, 1.06 - 0.42 * v, np.array((0.95, 0.52, 0.16)))
    return rgba(np.repeat(np.clip(rgb, 0, 1)[:, None], 4, axis=1))


# ---------------------------------------------------------------------------- letters
_LETTERS = {"A": (((-0.42, -0.6), (0.0, 0.62)), ((0.0, 0.62), (0.42, -0.6)), ((-0.25, -0.14), (0.25, -0.14))),
            "B": (((-0.34, -0.6), (-0.34, 0.6)), ((-0.34, 0.6), (0.08, 0.6)), ((-0.34, 0.04), (0.12, 0.04)), ((-0.34, -0.6), (0.12, -0.6)))}


def letter(name: str, size: int = 128) -> np.ndarray:
    """A or B, inlaid: white on nothing."""
    y, x = ((np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1).astype(F32)
    y = -y
    d = np.min([_segment(x, y, a, b) for a, b in _LETTERS[name]], axis=0)
    if name == "B":                                  # its two bows
        for cx, cy, r in ((0.08, 0.32, 0.28), (0.12, -0.28, 0.32)):
            d = np.minimum(d, np.where(x > cx, np.abs(np.hypot(x - cx, y - cy) - r), 9.0))
    return rgba(np.ones((size, size, 3), F32), step(0.135, 0.105, d))

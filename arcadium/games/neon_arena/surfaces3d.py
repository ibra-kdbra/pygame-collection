"""The painted surfaces of Neon Arena's yard: wet asphalt, puddles, old paint and sheet metal.

Everything is painted with noise when it is needed: there are no picture files. Nothing here uses OpenGL, so it can all be
made on another thread. Pictures are H x W x 4 uint8, top row first; repeating ones wrap round.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import procedural, textures
from ...engine.painting import colour, mix, rgba, step

F32 = np.float32
ASPHALT = 6.0                                        # metres one picture of the asphalt covers
PAINT = (27.0, 13.5)                                 # and an old sign's face
_fbm = procedural.fbm


def _data(rough, metal=0.0) -> np.ndarray:
    """Roughness and metal as a material wants them."""
    out = np.zeros((*rough.shape, 4), np.uint8)
    out[..., 1] = np.clip(rough * 255, 0, 255)
    out[..., 2] = np.clip(np.broadcast_to(np.asarray(metal, F32), rough.shape) * 255, 0, 255)
    out[..., 3] = 255
    return out


def asphalt(size: int = 1536, seed: int = 5):
    """Old tarmac after rain: stones in tar, and a film of water in every hollow. (colour, normals, roughness)"""
    stones = procedural.value_noise(size, size, size // 6, seed) * 0.6 + procedural.value_noise(size, size, size // 3, seed + 1) * 0.4
    broad = _fbm(size, size, 3, 4, 0.55, seed + 2)
    pale = step(0.66, 0.92, stones)
    tone = 0.30 + 0.12 * (broad - 0.5) + 0.28 * pale + 0.18 * (stones - 0.5)
    rgb = tone[..., None] * np.array((0.98, 1.0, 1.06), F32)
    wet = step(0.35, 0.75, 1.0 - broad) * (1.0 - 0.6 * pale)
    rough = np.clip(0.60 - 0.30 * wet + 0.12 * pale, 0.2, 0.9)
    return rgba(np.clip(rgb, 0.02, 1.0)), textures.normal_map_from_height(0.6 * stones + 0.25 * broad, 2.6), _data(rough)


def puddles(size=(2560, 1760), seed: int = 21):
    """What lies on the asphalt only once: standing water, and cracks that were sealed with tar. The alpha is how much of it
    there is. (colour and alpha, normals, roughness and metal)"""
    w, h = size
    lie = _fbm(w, h, 11, 4, 0.5, seed) * 0.82 + _fbm(w, h, 34, 3, 0.55, seed + 1) * 0.18
    deep = step(0.575, 0.625, lie)
    vein = np.abs(_fbm(w, h, 4, 4, 0.42, seed + 5) - 0.5)
    tar = (1.0 - step(0.0016, 0.0034, vein)) * step(0.44, 0.56, _fbm(w, h, 7, 2, 0.5, seed + 6)) * (1.0 - deep)
    out = np.zeros((h, w, 4), np.uint8)
    out[..., :3] = np.where((tar > deep)[..., None], (20, 20, 24), (104, 110, 126))        # the water is a dark, soft mirror: nothing in it may be taken for the thing itself
    out[..., 3] = np.clip(np.maximum(deep * 214, tar * 215), 0, 255)
    ripple = _fbm(w, h, 60, 3, 0.55, seed + 2)
    dry = tar > deep
    return out, textures.normal_map_from_height(ripple, 0.9), _data(np.where(dry, 0.34, 0.32), np.where(dry, 0.0, 1.0))


# ---------------------------------------------------------------------------- the faces of old signs, lying under the net
def _star(cx, cy, r, points=5, inner=0.42, turn=-math.pi / 2):
    return [(cx + math.cos(turn + k * math.pi / points) * r * (inner if k % 2 else 1.0),
             cy + math.sin(turn + k * math.pi / points) * r * (inner if k % 2 else 1.0)) for k in range(points * 2)]


def _sun(pg, s, ink):
    """Motel: a big striped sun going down behind two palms."""
    cx, cy, r = 1024, 560, 330
    for k in range(24):
        a = k * math.tau / 24
        b = math.tau / 96
        pg.draw.polygon(s, ink[1], [(cx + math.cos(a - b) * 390, cy + math.sin(a - b) * 390), (cx + math.cos(a - b * 1.6) * 1100, cy + math.sin(a - b * 1.6) * 1100),
                                    (cx + math.cos(a + b * 1.6) * 1100, cy + math.sin(a + b * 1.6) * 1100), (cx + math.cos(a + b) * 390, cy + math.sin(a + b) * 390)])
    pg.draw.circle(s, ink[0], (cx, cy), r)
    for k in range(6):
        pg.draw.rect(s, (0, 0, 0, 0), (cx - r - 4, cy + 30 + k * 50, 2 * r + 8, 9 + k * 5))
    for px, py, lean, k in ((430, 960, 70, 1.0), (1620, 980, -90, 1.12)):
        top = (px + lean, py - 520 * k)
        for t in range(26):
            u = t / 25
            x, y = px + lean * u * u, py - 520 * k * u
            pg.draw.circle(s, ink[2], (x, y), 25 - 10 * u)
        for a in (-2.9, -2.4, -1.75, -1.15, -0.6, -0.1, 3.4):
            tip = (top[0] + math.cos(a) * 270 * k, top[1] + math.sin(a) * 190 * k + 90)
            bend = (top[0] + math.cos(a) * 160 * k, top[1] + math.sin(a) * 190 * k - 20)
            leaf = []
            for side in (-1, 1):
                pts = []
                for t in range(13):
                    u = t / 12
                    x = (1 - u) ** 2 * top[0] + 2 * u * (1 - u) * bend[0] + u * u * tip[0]
                    y = (1 - u) ** 2 * top[1] + 2 * u * (1 - u) * bend[1] + u * u * tip[1]
                    pts.append((x, y + side * 26 * math.sin(math.pi * min(1.0, u * 1.05))))
                leaf += pts if side < 0 else pts[::-1]
            pg.draw.polygon(s, ink[2], leaf)


def _cup(pg, s, ink):
    """Diner: a cup of coffee on its saucer, steaming, between two stars."""
    cx, cy = 1024, 560
    pg.draw.ellipse(s, ink[1], (cx - 560, cy + 210, 1120, 210))
    pg.draw.ellipse(s, (0, 0, 0, 0), (cx - 470, cy + 236, 940, 130))
    pg.draw.ellipse(s, ink[0], (cx + 250, cy - 120, 330, 290))
    pg.draw.ellipse(s, (0, 0, 0, 0), (cx + 310, cy - 62, 208, 174))
    pg.draw.polygon(s, ink[0], [(cx - 390, cy - 180), (cx + 390, cy - 180), (cx + 350, cy + 60), (cx + 210, cy + 290), (cx - 210, cy + 290), (cx - 350, cy + 60)])
    pg.draw.rect(s, ink[2], (cx - 372, cy - 60, 744, 54))
    pg.draw.rect(s, ink[2], (cx - 356, cy + 22, 712, 20))
    for k in (-1, 0, 1):
        pts = [(cx + k * 190 + math.sin(t / 40 * math.tau) * 44, cy - 240 - t * 6) for t in range(41)]
        for i, p in enumerate(pts):
            pg.draw.circle(s, ink[1], p, 26 - abs(i - 20) * 0.7)
    for x in (270, 1778):
        pg.draw.polygon(s, ink[2], _star(x, 330, 190))
        pg.draw.polygon(s, (0, 0, 0, 0), _star(x, 330, 110))
        pg.draw.polygon(s, ink[1], _star(x, 760, 120))


def _pins(pg, s, ink):
    """Lanes: a ball on its way into three pins."""
    for k in range(5):
        y = 420 + k * 90
        pg.draw.polygon(s, ink[1], [(60 + k * 60, y), (640, y - 6), (640, y + 34 - k * 2), (60 + k * 60, y + 10)])
    pg.draw.circle(s, ink[0], (820, 600), 290)
    for dx, dy, r in ((-30, -130, 36), (70, -90, 36), (-4, -20, 40)):
        pg.draw.circle(s, (0, 0, 0, 0), (820 + dx, 600 + dy), r)
    for px, py, tilt in ((1330, 600, 0.0), (1560, 560, 0.24), (1800, 640, 0.6)):
        ca, sa = math.cos(tilt), math.sin(tilt)
        side = [(0, -410, 1), (52, -395, 1), (70, -330, 1), (48, -230, 1), (74, -120, 1), (112, 10, 1), (106, 140, 1), (66, 270, 1), (0, 280, 1)]
        body = [(x, y) for x, y, _ in side] + [(-x, y) for x, y, _ in side[::-1]]
        pg.draw.polygon(s, ink[2], [(px + x * ca - y * sa, py + x * sa + y * ca) for x, y in body])
        for y in (-250, -215):
            band = [(-62, y), (62, y), (62, y + 16), (-62, y + 16)]
            pg.draw.polygon(s, ink[0], [(px + x * ca - v * sa, py + x * sa + v * ca) for x, v in band])
    pg.draw.polygon(s, ink[1], _star(1180, 260, 150, 8, 0.5))


def _luck(pg, s, ink):
    """Lucky: a horseshoe, two dice and a clover."""
    cx, cy = 1024, 520
    pg.draw.ellipse(s, ink[0], (cx - 400, cy - 420, 800, 860))
    pg.draw.ellipse(s, (0, 0, 0, 0), (cx - 230, cy - 260, 460, 640))
    pg.draw.rect(s, (0, 0, 0, 0), (cx - 420, cy + 260, 840, 220))
    for side in (-1, 1):
        pg.draw.rect(s, ink[0], (cx + side * 292 - 104, cy + 236, 208, 60))
        for y, x in ((-250, 200), (-90, 306), (90, 322), (200, 306)):
            pg.draw.circle(s, (0, 0, 0, 0), (cx + side * x, cy + y), 24)
    for px, py, a, dots in ((360, 600, 0.3, ((0, 0), (-1, -1), (1, 1), (-1, 1), (1, -1))), (1700, 560, -0.24, ((-1, -1), (0, 0), (1, 1)))):
        ca, sa, h = math.cos(a), math.sin(a), 210
        pg.draw.polygon(s, ink[2], [(px + (x * ca - y * sa) * h, py + (x * sa + y * ca) * h) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
        for x, y in dots:
            pg.draw.circle(s, (0, 0, 0, 0), (px + (x * ca - y * sa) * 118, py + (x * sa + y * ca) * 118), 40)
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2
        pg.draw.circle(s, ink[1], (cx + math.cos(a) * 74, cy + 40 + math.sin(a) * 74), 82)
    pg.draw.polygon(s, ink[1], [(cx - 12, cy + 60), (cx + 14, cy + 60), (cx + 60, cy + 250), (cx + 24, cy + 256)])


FACES = {"motel": _sun, "diner": _cup, "lanes": _pins, "lucky": _luck}


def face(kind: str, ink, seed: int = 31) -> tuple:
    """A sign's face as the years have left it: paint in three colours, flaked off down to the asphalt. (colour and alpha,
    roughness)"""
    import pygame

    s = pygame.Surface((2048, 1024), pygame.SRCALPHA)
    FACES[kind](pygame, s, [(*c, 255) for c in ink])
    got = np.asarray(textures.surface_to_rgba(s), F32) / 255.0
    w, h = 2048, 1024
    flake = _fbm(w, h, 26, 5, 0.6, seed) * 0.6 + _fbm(w, h, 5, 3, 0.5, seed + 1) * 0.4
    worn = 1.0 - step(0.57, 0.66, flake)
    grain = _fbm(w, h, 180, 2, 0.6, seed + 2)
    alpha = got[..., 3] * worn * (0.55 + 0.3 * grain)
    out = np.zeros((h, w, 4), np.uint8)
    out[..., :3] = np.clip(got[..., :3] * (0.7 + 0.5 * grain[..., None]) * 255, 0, 255)
    out[..., 3] = np.clip(alpha * 255, 0, 255)
    return out, _data(0.5 + 0.3 * grain)


def sheet(paint, rust: float = 0.4, size: int = 512, seed: int = 41) -> tuple:
    """Painted sheet steel, chipped and rusty. (colour, normals, roughness and metal)"""
    broad = _fbm(size, size, 4, 5, 0.55, seed)
    fine = _fbm(size, size, 40, 3, 0.6, seed + 1)
    chip = step(1.0 - rust * 0.55, 1.03 - rust * 0.5, broad * 0.75 + fine * 0.25)
    streak = _fbm(size, size, 30, 3, 0.6, seed + 2) * step(0.5, 0.9, _fbm(size, size, 6, 3, 0.5, seed + 3))
    rgb = colour(paint) * (0.8 + 0.25 * fine[..., None])
    rgb = mix(rgb, colour((104, 52, 28)) * (0.6 + 0.7 * fine[..., None]), np.clip(chip + 0.35 * streak, 0, 1))
    return rgba(np.clip(rgb, 0, 1)), textures.normal_map_from_height(-0.5 * chip + 0.12 * fine, 2.4), _data(0.36 + 0.5 * chip + 0.1 * fine, 0.0)

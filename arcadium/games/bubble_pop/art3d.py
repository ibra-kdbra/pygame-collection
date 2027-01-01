"""Bubble Pop's place in 3D: the hot room of an old bathhouse, before anybody has come. Its dome is set with round eyes of coloured glass,
the sun comes through them into the steam, and under a marble lintel between two columns hang soap bubbles with flowers in them.

Everything is made here, in metres. The bubbles' plane is z = 0 and the player looks at it from +z. ``at`` turns the rules' pixels into places.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.bubbles import Bubbles
from ...engine.environment import Environment, _clamp_sun, _float_texture, equirect_dirs, sun_direction
from ...engine.frame import Focus
from ...engine.material import Material, srgb_to_linear
from ...engine.painting import rgba, step
from ...engine.procedural import fbm
from ...engine.renderer3d import Camera, Fog, PointLight
from ...engine.stain import Stain
from ..blockfall import surfaces3d as sf
from .logic import BAND, BOMB, COLS, DY, R, RAINBOW, STONE, WIDTH

F32 = np.float32
BALL = 0.05                                          # a bubble's radius, in metres
S = BALL / R                                         # metres to one of the rules' pixels
TOP = 1.62                                           # where the field begins
HALF = WIDTH * S / 2
LAUNCH = (0.0, TOP - 560.0 * S)                      # where the pipe turns
NEXT = (-104.0 * S, TOP - 580.0 * S)
LINE = TOP - (BAND + R + 12 * DY + R) * S            # the lowest that bubbles may hang
LEDGE = 0.175                                        # the top of the marble that the pipe stands on
FLOOR, MIDDLE, WIDE, SPRING = -0.42, -3.9, 3.3, 1.30 # the hall: its floor, where it is, how wide, and where its dome begins

POST = {"bloom": 0.07, "threshold": 1.1, "contrast": 1.04, "saturation": 1.05, "vignette": 0.30}
COLOURS = {1: (56, 150, 255), 2: (255, 66, 160), 3: (255, 222, 44), 4: (96, 206, 92), 5: (158, 98, 255), 6: (255, 116, 26), BOMB: (255, 120, 40), RAINBOW: (236, 240, 255), STONE: (150, 146, 140)}
GLASS = ((255, 176, 84), (92, 214, 196), (255, 236, 208), (236, 92, 84), (96, 156, 255))


def lin(c, k: float = 1.0) -> tuple:
    return tuple(srgb_to_linear(v) * k for v in c[:3])


def at(x: float, y: float) -> tuple[float, float]:
    """A place of the rules' field, across and up."""
    return x * S - HALF, TOP - y * S


@dataclass(frozen=True)
class Hour:
    key: str
    name: str
    sun: tuple                                       # up, round (degrees), colour, strength
    eyes: float                                      # how brightly the dome's glass shines
    room: tuple                                      # what light there is in the room
    level: float
    lamps: float
    steam: tuple                                     # its colour, and how thick it is
    beams: float
    sky: tuple = (214, 230, 244)                     # what stands in the doorway behind the player
    exposure: float = 1.0


HOURS = {h.key: h for h in (
    Hour("morning", "Morning", (52, 236, (255, 232, 200), 34.0), 5.5, (206, 204, 198), 0.085, 0.42, ((66, 84, 94), 0.046), 0.34, (214, 230, 244), 1.12),
    Hour("evening", "Evening", (43, 228, (255, 160, 84), 30.0), 4.0, (222, 168, 136), 0.060, 0.70, ((92, 58, 46), 0.050), 0.30),
    Hour("night", "Night", (60, 250, (150, 176, 255), 9.0), 0.55, (104, 124, 190), 0.060, 0.95, ((24, 32, 62), 0.050), 0.36, (120, 146, 220), 1.15),
)}


# ---------------------------------------------------------------------------- what is in the bubbles
def petal(long: float, wide: float, cup: float, curl: float, tip: float = 1.0, n: int = 7) -> mesh.MeshData:
    """One petal that grows along +x from the middle, its face up (+z). ``cup``: how hollow it is, ``curl``: how far its end rises."""
    u, v = np.meshgrid(np.linspace(0, 1, n), np.linspace(-1, 1, n))
    w = wide * np.sin(np.pi * np.clip(u * 0.86 + 0.08, 0, 1)) ** 0.75 * (1 - (1 - tip) * u)
    p = np.stack([long * u, v * w / 2, cup * v ** 2 * w + curl * u ** 2], -1).reshape(-1, 3)
    idx = mesh._grid_indices(n - 1, n - 1)
    data = mesh.MeshData(p, np.tile((0.0, 0.0, 1.0), (len(p), 1)), np.stack([u, v * 0.5 + 0.5], -1).reshape(-1, 2), idx)
    t = np.asarray(idx).reshape(-1, 3)
    if np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])[:, 2].mean() < 0:
        data.indices = t[:, ::-1].reshape(-1)
    du, dv = np.gradient(p.reshape(n, n, 3), axis=1), np.gradient(p.reshape(n, n, 3), axis=0)
    nor = np.cross(du, dv).reshape(-1, 3)
    data.normals = (nor / np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)).astype(F32)
    return data


def _ring(data, n: int, tilt: float, turn: float = 0.0, lift: float = 0.0, out: float = 0.0) -> list:
    return [data.transformed(m3.rotate_z(turn + i * math.tau / n) @ m3.translate(out, 0, lift) @ m3.rotate_y(-tilt)) for i in range(n)]


def _ball(r: float, x=0.0, y=0.0, z=0.0, sy=1.0, turn=0.0) -> mesh.MeshData:
    return mesh.sphere(r, 12, 8).transformed(m3.translate(x, y, z) @ m3.rotate_z(turn) @ m3.scale(1, sy, 1))


def flowers() -> dict:
    """What each colour carries, as {colour: {material: shape}}. They face the player and are as large as the bubble lets them: each has an
    outline of its own, so that nobody has to go by the colour."""
    m, k = mesh.merge, 1.0
    rose = _ring(petal(0.028, 0.030, 0.5, 0.004), 5, 0.25) + _ring(petal(0.021, 0.026, 0.7, 0.006), 5, 0.75, 0.6, 0.002) + _ring(petal(0.014, 0.020, 0.9, 0.006), 4, 1.15, 0.2, 0.003)
    corn = _ring(petal(0.035, 0.0105, -0.4, 0.004, 1.25), 7, 0.16, 0.0, 0.0, 0.002) + _ring(petal(0.015, 0.006, 0.5, 0.004), 7, 0.75, 0.45, 0.002, 0.002)
    laurel = [petal(0.036, 0.017, 0.25, 0.003).transformed(m3.translate(0.0, -0.020, 0.002 * i) @ m3.rotate_z(a) @ m3.scale(s)) for i, (a, s) in enumerate(((math.pi / 2, 1.18), (math.pi / 2 - 0.95, 1.0), (math.pi / 2 + 0.95, 1.0)))]
    lavender, stalk = [], [mesh.cylinder(0.0011, 0.030, 8).transformed(m3.translate(0, -0.022, 0))]
    for i in range(6):
        y, r = -0.008 + 0.0078 * i, 0.0078 - 0.0008 * i
        lavender += [_ball(0.0056 - 0.0004 * i, r * math.cos(a + i * 0.5), y, r * math.sin(a + i * 0.5), 1.25) for a in np.arange(5) * math.tau / 5]
    lavender.append(_ball(0.0036, 0, 0.040, 0, 1.3))
    orange = [petal(0.026, 0.021, 0.45, 0.007, 0.8).transformed(m3.rotate_z(i * math.tau / 5 + math.pi / 2) @ m3.translate(0.003, 0, 0) @ m3.rotate_y(-0.15)) for i in range(5)]
    lavender, stalk = ([d.transformed(m3.translate(0, -0.003, 0) @ m3.scale(0.92)) for d in part] for part in (lavender, stalk))
    return {1: {"blue": m(corn), "dark blue": _ball(0.0055, 0, 0, 0.004)}, 2: {"rose": m(rose)},
            3: {"lemon": mesh.cylinder(0.030 * k, 0.007, 40).transformed(m3.rotate_x(math.pi / 2))}, 4: {"leaf": m(laurel)},
            5: {"lavender": m(lavender), "stalk": m(stalk)}, 6: {"blossom": m(orange), "stamen": m([_ball(0.0030, 0.005 * math.cos(a), 0.005 * math.sin(a), 0.006) for a in np.arange(6) * math.tau / 6] + [_ball(0.0035, 0, 0, 0.006)])}}


def slice_of_lemon(px: int = 256) -> np.ndarray:
    """What the cut side of one looks like: rind, pith, ten wedges."""
    v, u = (np.mgrid[0:px, 0:px].astype(F32) + 0.5) / px * 2 - 1
    r, a = np.hypot(u, v), np.arctan2(v, u)
    wedge = np.abs((a / math.tau * 10) % 1 - 0.5) * 2                # 1 on the walls between two
    gap = (1 - wedge) * r * math.pi / 10
    flesh = step(0.018, 0.045, gap) * step(0.84, 0.79, r) * step(0.05, 0.12, r)
    cells = fbm(px, px, 26, 3, 0.5, 4).astype(F32)
    c = np.array((255, 246, 206), F32) * np.ones((px, px, 1), F32)
    c += (np.array((255, 196, 26), F32) * (0.80 + 0.45 * cells)[..., None] - c) * flesh[..., None]
    c += (np.array((246, 184, 12), F32) - c) * step(0.92, 0.95, r)[..., None]
    return rgba(np.clip(c / 255, 0, 1))


def embers(px: int = 256) -> np.ndarray:
    """A coal: black crust, with fire in its cracks."""
    a = np.abs(fbm(px, px, 5, 4, 0.55, 31).astype(F32) - 0.5) * 2
    k = step(0.20, 0.02, a) + 0.30 * step(0.45, 0.10, a)
    return rgba(np.clip(np.array((1.0, 0.36, 0.09), F32) * k[..., None] + np.array((0.0, 0.16, 0.10), F32) * (k ** 4)[..., None], 0, 1))


def pores(px: int = 512) -> np.ndarray:
    """Pumice: grey, and full of holes."""
    f, g = fbm(px, px, 22, 3, 0.55, 12).astype(F32), fbm(px, px, 5, 3, 0.5, 13).astype(F32)
    k = (0.74 + 0.40 * g) * (1 - 0.48 * step(0.52, 0.74, f))
    return rgba(np.clip(np.stack([k, k * 0.985, k * 0.96], -1), 0, 1))


# ---------------------------------------------------------------------------- the frame they hang in, and the pipe
def _block(w, h, d, x=0.0, y=0.0, z=0.0, r=0.006, span=0.6) -> mesh.MeshData:
    return sf.boxed(mesh.rounded_box(w, h, d, min(r, w / 2.01, h / 2.01, d / 2.01), 3).transformed(m3.translate(x, y + h / 2, z)), span)


def lintel() -> dict:
    """The marble that the bubbles hang from. It comes down between the columns when they have been left too long. Its underside is cut into
    shallow shells, and a line of brass runs along it."""
    low, n = TOP - BAND * S, COLS
    pts = [(-HALF, 0.16)]
    for i in range(n):
        x0, w = -HALF + i * 2 * BALL, 2 * BALL
        pts += [(x0 + w * k, 0.026 * math.sin(math.pi * k) ** 0.8) for k in (0.0, 0.05, 0.12, 0.22, 0.35, 0.5, 0.65, 0.78, 0.88, 0.95)]
    pts += [(HALF, 0.0), (HALF, 0.16)]
    face, edge = mesh.extrude(pts, 0.17, 0.004, 0.5)
    shells = mesh.merge([face, edge]).transformed(m3.translate(0, low, -0.085))
    upper = [_block(2 * HALF - 0.004, 0.030, 0.20, 0, low + 0.085, 0, 0.008), _block(2 * HALF - 0.004, 0.9, 0.16, 0, low + 0.16, 0, 0.004)]
    return {"marble": mesh.merge([sf.boxed(shells, 0.6), *upper]), "brass": mesh.merge([_block(2 * HALF - 0.01, 0.006, 0.006, 0, low + y, 0.086, 0.002) for y in (0.050, 0.068)])}


def columns() -> dict:
    """Two columns that the bubbles bounce off, the ledge, and the brass rod that marks how low they may hang."""
    r = 0.062
    shaft = mesh.revolve([(0, 0.0), (r + 0.030, 0.0), (r + 0.030, 0.045), (r + 0.016, 0.055), (r + 0.022, 0.075), (r + 0.004, 0.095), (r, 0.12), (r - 0.003, 1.75), (r + 0.02, 1.80), (0, 1.80)], 48, 0.8)
    stone, brass = [], []
    for s in (-1, 1):
        x = s * (HALF + r)
        stone.append(shaft.transformed(m3.translate(x, LEDGE, 0)))
        for y in (LEDGE + 0.150, LINE):
            brass.append(mesh.torus(r + 0.001, 0.0065, 48, 10).transformed(m3.translate(x, y, 0)))
    brass.append(mesh.cylinder(0.0030, 2 * HALF, 12).transformed(m3.translate(0, LINE, -0.060) @ m3.rotate_z(math.pi / 2)))
    stone.append(_block(9.0, 1.6, 0.5, 0, LEDGE + 1.79, -0.02, 0.02))                                     # what they carry
    ledge = [_block(7.0, 0.07, 0.62, 0, LEDGE - 0.07, 0.02, 0.016), _block(7.0, 1.2, 0.50, 0, LEDGE - 1.27, 0.0, 0.01)]
    return {"column": mesh.merge(stone), "marble": mesh.merge(ledge), "brass": mesh.merge(brass)}


def pipe() -> dict:
    """What blows the bubbles: a brass pipe on a ball joint, its mouth a ring that the film hangs in. It points up; the joint is at the origin."""
    b = [mesh.revolve([(0, -0.036), (0.030, -0.036), (0.041, -0.014), (0.041, 0.014), (0.030, 0.034), (0.019, 0.044), (0.0155, 0.060), (0.0155, 0.105), (0.021, 0.112), (0.021, 0.120), (0.014, 0.124), (0, 0.124)], 40, 0.9)]
    b.append(mesh.torus(0.0425, 0.0045, 48, 10).transformed(m3.rotate_x(math.pi / 2)))
    return {"brass": mesh.merge(b)}


def stand() -> dict:
    """The foot it turns on, the dish that the next bubble waits in, and what bathers will need: soap in cubes, a bowl, a folded cloth."""
    x, y = LAUNCH
    foot = mesh.revolve([(0, 0), (0.115, 0), (0.115, 0.012), (0.080, 0.022), (0.040, 0.050), (0.026, 0.085), (0.032, y - LEDGE - 0.036), (0, y - LEDGE - 0.030)], 48, 0.85).transformed(m3.translate(x, LEDGE, 0))
    nx, ny = NEXT
    dish = mesh.revolve([(0, 0), (0.045, 0), (0.045, 0.006), (0.012, 0.014), (0.009, ny - LEDGE - 0.058), (0.030, ny - LEDGE - 0.046), (0.034, ny - LEDGE - 0.034), (0.031, ny - LEDGE - 0.034), (0.022, ny - LEDGE - 0.043), (0, ny - LEDGE - 0.046)], 40, 0.85).transformed(m3.translate(nx, LEDGE, 0))
    rng = np.random.default_rng(4)
    soap = []
    for row, count in enumerate((4, 3, 2)):
        for i in range(count):
            soap.append(_block(0.078, 0.058, 0.078, 0, 0, 0, 0.006, 0.25).transformed(m3.translate(-1.06 + (i - (count - 1) / 2) * 0.086, LEDGE + row * 0.0585, 0.06 + 0.01 * rng.normal()) @ m3.rotate_y(0.10 * rng.normal())))
    bowl = mesh.revolve([(0, 0), (0.055, 0), (0.058, 0.006), (0.105, 0.040), (0.128, 0.085), (0.124, 0.086), (0.100, 0.044), (0.050, 0.012), (0, 0.010)], 56, 0.8).transformed(m3.translate(0.98, LEDGE, 0.05))
    cloth = mesh.merge([_block(0.26, 0.020, 0.17, 1.28 + 0.004 * i, LEDGE + 0.0205 * i, 0.0, 0.0095) for i in range(4)])
    return {"brass": mesh.merge([foot, dish]), "soap": mesh.merge(soap), "copper": bowl, "cloth": cloth}


# ---------------------------------------------------------------------------- the hall
def eyes() -> list:
    """Every round glass in the dome: (place, which way it looks, which glass). None is where the bubbles are in front of it: one of them
    would look like a bubble there."""
    out, eye = [], np.array((0.0, 0.95, 3.9))
    for k, (up, n) in enumerate(((14, 18), (29, 15), (44, 12), (59, 8), (74, 4))):
        for i in range(n):
            a, e = (i + 0.5 * (k % 2)) * math.tau / n, math.radians(up)
            way = np.array((math.cos(e) * math.sin(a), math.sin(e), math.cos(e) * math.cos(a)))
            p = np.array((0, SPRING, MIDDLE)) + way * WIDE
            f = eye[2] / (eye[2] - p[2])
            x, y = eye[0] + (p[0] - eye[0]) * f, eye[1] + (p[1] - eye[1]) * f
            if p[2] < eye[2] - 1 and abs(x) < HALF + 0.10 and y < TOP + 0.10:
                continue
            out.append((p, -way, (i * 2 + k) % len(GLASS)))
    return out


EYE = 0.105                                          # how large one is


def hall() -> dict:
    """The round room behind: a wet floor with a pool in it, tiles up to the shoulder, plaster, and the dome."""
    def turned(profile, seg=96, crisp=0.8):
        d = mesh.revolve(profile, seg, crisp)
        t = np.asarray(d.indices).reshape(-1, 3)
        keep = d.positions[t][:, :, 2].min(axis=1) < 1.55       # the side towards us is open
        d.indices = t[keep].reshape(-1)
        return d.transformed(m3.translate(0, 0, MIDDLE))
    w, f = WIDE, FLOOR
    out = {"tile": turned([(w, f), (w + 0.2, f), (w + 0.2, 0.46), (w, 0.46)]), "marble": [turned([(w - 0.03, 0.46), (w + 0.1, 0.46), (w + 0.1, 0.50), (w - 0.03, 0.50)]), turned([(w - 0.06, SPRING - 0.06), (w + 0.1, SPRING - 0.06), (w + 0.1, SPRING + 0.02), (w - 0.03, SPRING + 0.02)])],
           "plaster": [turned([(w, 0.50), (w + 0.2, 0.50), (w + 0.2, SPRING), (w, SPRING)])]}
    a = np.linspace(0, math.pi / 2, 25)
    inner, outer = [(w * math.cos(t), SPRING + w * math.sin(t)) for t in a], [((w + 0.2) * math.cos(t), SPRING + (w + 0.2) * math.sin(t)) for t in a]
    out["plaster"].append(turned([*inner[::-1], *outer]))
    for i in range(12):                                         # niches round the wall, between half columns
        b = (i + 0.5) * math.tau / 12
        x, z = math.sin(b), math.cos(b)
        if z > 0.35:
            continue
        foot = m3.translate(x * (w - 0.04), 0, MIDDLE + z * (w - 0.04)) @ m3.rotate_y(b)
        out["marble"].append(mesh.revolve([(0, f), (0.13, f), (0.13, f + 0.06), (0.095, f + 0.10), (0.088, 0.36), (0.14, 0.44), (0.14, 0.50), (0, 0.50)], 20, 0.8).transformed(foot))
        c = (i + 1) * math.tau / 12                             # and the arch to the next one
        x, z, half = math.sin(c), math.cos(c), (w - 0.04) * math.sin(math.pi / 12)
        if z < 0.30:
            bow = [(half * math.cos(t), 0.50 + 0.86 * half * math.sin(t), 0.0) for t in np.linspace(0, math.pi, 21)]
            out["marble"].append(mesh.sweep(bow, 0.085, 12).transformed(m3.translate(x * (w - 0.02) * math.cos(math.pi / 12), 0, MIDDLE + z * (w - 0.02) * math.cos(math.pi / 12)) @ m3.rotate_y(c)))
    oct_ = [(1.30 * math.cos(t), 1.30 * math.sin(t)) for t in (np.arange(8) + 0.5) * math.tau / 8]
    rim = []
    for (x0, z0), (x1, z1) in zip(oct_, oct_[1:] + oct_[:1], strict=True):
        long, way = math.hypot(x1 - x0, z1 - z0), math.atan2(z1 - z0, x1 - x0)
        rim.append(_block(long + 0.06, 0.24, 0.16, 0, 0, 0, 0.02).transformed(m3.translate((x0 + x1) / 2, f, MIDDLE + 0.3 + (z0 + z1) / 2) @ m3.rotate_y(-way)))
    out["marble"] += rim
    out["marble"].append(mesh.revolve([(0, 0), (0.10, 0), (0.06, 0.06), (0.045, 0.42), (0.07, 0.46), (0.26, 0.53), (0.27, 0.56), (0.24, 0.56), (0.05, 0.50), (0, 0.50)], 48, 0.8).transformed(m3.translate(0, f + 0.10, MIDDLE + 0.3)))
    out["water"] = mesh.cylinder(1.26, 0.01, 8).transformed(m3.translate(0, f + 0.19, MIDDLE + 0.3) @ m3.rotate_y(math.pi / 8))
    for s in (-1, 1):                                           # and the wall that the arch is in, for wide windows
        out["plaster"].append(_block(9.0, 6.0, 0.3, s * (w + 4.02), f, MIDDLE + 1.55, 0.02, 0.5))
    ring, glass = [], [[] for _ in GLASS]
    for p, way, k in eyes():
        turn = np.eye(4, dtype=F32)
        side = np.cross((0.0, 1.0, 0.0), way)
        side /= np.linalg.norm(side)
        turn[:3, 0], turn[:3, 1], turn[:3, 2], turn[:3, 3] = side, np.cross(way, side), way, p
        ring.append(mesh.torus(EYE + 0.012, 0.022, 28, 10).transformed(turn @ m3.rotate_x(math.pi / 2)))
        glass[k].append(mesh.sphere(EYE, 20, 10).transformed(turn @ m3.scale(1, 1, 0.34)))
    out["marble"] += ring
    out |= {f"glass{k}": mesh.merge(v) for k, v in enumerate(glass) if v}
    return {k: mesh.merge(v) if isinstance(v, list) else v for k, v in out.items()}


# ---------------------------------------------------------------------------- light
PANE, ACROSS = 5.2, 16.0                             # a level pane over everything, and how wide it is: only what falls through an eye comes in
NEAR = ((-1.10, LEDGE, 0.10, 0), (1.05, LEDGE, 0.08, 2), (-0.63, 1.25, 0.06, 2), (0.10, LEDGE, 0.22, 0), (0.66, 0.75, 0.05, 1))       # where light from the eyes over our own heads falls


def sunlight(hour: Hour, px: int = 1024) -> np.ndarray:
    """What the pane lets through: a round of coloured light for every eye, where the sun's way to it goes through the pane."""
    s = np.asarray(sun_direction(math.radians(hour.sun[0]), math.radians(hour.sun[1])), float)
    out = np.zeros((px, px, 3), F32)
    v, u = (np.mgrid[0:px, 0:px].astype(F32) + 0.5) / px
    spots = [(p, k, EYE) for p, _w, k in eyes()] + [(np.array(q[:3]), q[3], EYE * 0.8) for q in NEAR]
    for p, k, r in spots:
        q = p + s * ((PANE - p[1]) / s[1])
        x, z = (q[0] + ACROSS / 2) / ACROSS, (MIDDLE + ACROSS / 2 - q[2]) / ACROSS
        d = np.hypot(u - x, v - z) * ACROSS
        out += step(r, r - 0.03, d)[..., None] * (0.35 * np.array((1, 1, 1), F32) + 0.65 * np.array(lin(GLASS[k]), F32)) * (0.75 + 0.25 * np.cos(d / r * 3))[..., None]
    return np.minimum(out, 1.0)


def surroundings(hour: Hour, wide: int = 2048) -> np.ndarray:
    """The hall as the film sees it: dim stone all round, and overhead ring after ring of round windows. In linear light."""
    d = equirect_dirs(wide, wide // 2).astype(F32)
    y = d[..., 1]
    room = np.array(lin(hour.room, hour.level), F32)
    rgb = room * (0.65 + 0.55 * np.clip(y, -1, 1))[..., None]
    warm = np.array(lin((196, 150, 116), hour.level * 0.9), F32)
    k = step(-0.05, -0.30, y)[..., None]
    rgb = rgb * (1 - k) + warm * k
    day = np.array(lin(hour.sun[2]), F32)
    for up, round_, k in ((30, 150, 1), (34, 205, 0), (52, 176, 2), (60, 118, 4), (58, 240, 1)):      # eyes behind the bubbles: they show near a bubble's rim
        a, e = math.radians(round_), math.radians(up)
        way = np.array((math.cos(e) * math.sin(a), math.sin(e), math.cos(e) * math.cos(a)), F32)
        far = np.arccos(np.clip(d @ way, -1, 1))
        rgb = rgb + (np.array(lin(GLASS[k]), F32) * 0.6 + 0.4 * day) * hour.eyes * 2.0 * step(0.17, 0.13, far)[..., None]
    x, z = d[..., 0], d[..., 2]                      # and one tall window, high over the shoulder of whoever plays
    a, up = np.arctan2(x, z) + 1.00, np.arcsin(np.clip(y, -1, 1))
    arch = step(0.34, 0.31, np.where(up > 0.95, np.hypot(a, (up - 0.95) * 1.3), np.abs(a))) * step(0.42, 0.46, up) * step(0.014, 0.024, np.abs(a)) * step(0.014, 0.024, np.abs(up - 0.82))
    rgb = rgb + np.array(lin(hour.sky), F32) * (hour.eyes * 1.3 * arch)[..., None]
    for x in (-0.55, 0.55):                          # the lamps, one to each side
        way = np.array((x, 0.25, 0.80), F32)
        far = np.arccos(np.clip(d @ (way / np.linalg.norm(way)), -1, 1))
        rgb = rgb + np.array(lin((255, 178, 96), 14.0 * hour.lamps), F32) * np.exp(-((far / 0.07) ** 2))[..., None]
    return rgb.astype(F32)


def environment(ctx, hour: Hour, rgb: np.ndarray | None = None) -> Environment:
    sun = sun_direction(math.radians(hour.sun[0]), math.radians(hour.sun[1]))
    rgb = surroundings(hour) if rgb is None else rgb

    def send(p):
        t = _float_texture(ctx, (p.shape[1], p.shape[0]), np.dstack([p, np.ones(p.shape[:2], F32)]).astype(F32))
        t.build_mipmaps()
        return t
    env = Environment(ctx, send(_clamp_sun(rgb[::2, ::2])), sun=sun, sun_color=lin(hour.sun[2], hour.sun[3]), background=send(rgb), samples=64)
    env.sun_disc = False
    return env


def camera(aspect: float, sway=(0.0, 0.0)) -> Camera:
    """Straight at the bubbles, from a little above the ledge. A narrow window steps back."""
    fov = 27.0
    high = max(1.74, (2 * HALF + 0.30) / aspect)
    back = high / 2 / math.tan(math.radians(fov / 2))
    mid = TOP + 0.055 - 1.74 / 2
    return Camera(position=(sway[0], mid + 0.04 + sway[1], back), target=(sway[0] * 0.2, mid, 0.0), fov=fov, near=0.3, far=60.0)


def focus(cam: Camera) -> Focus:
    far = float(np.linalg.norm(np.subtract(cam.position, cam.target)))
    return Focus(far + 0.35, far + 5.0, 0.010, cam.near, cam.far)


def fog(hour: Hour) -> Fog:
    return Fog(density=hour.steam[1], height_falloff=0.0, color=hour.steam[0], start=3.9, sun_scatter=0.0)


class Bathhouse:
    """The shapes and materials. ``scene`` queues the place, ``bubbles`` what hangs in it."""

    LAMPS = ((-1.16, 1.28, 0.05), (1.16, 1.28, 0.05))

    def __init__(self, ctx):
        self.ctx, self.made = ctx, []
        mk, pic = self._mk, self._pic
        self.parts = {k: {n: mk(d) for n, d in v.items()} for k, v in {"lintel": lintel(), "columns": columns(), "pipe": pipe(), "stand": stand(), "hall": hall()}.items()}
        self.floor = mk(mesh.plane(26, 16, 1, 1.0).transformed(m3.translate(0, FLOOR, -5.0)))
        self.inside = {k: {n: mk(d) for n, d in v.items()} for k, v in flowers().items()}
        self.coal, self.stone = mk(mesh.sphere(0.027, 28, 16)), mk(self._pumice())
        self.lamp = {"brass": mk(mesh.merge([mesh.revolve([(0, -0.085), (0.012, -0.085), (0.030, -0.070), (0.052, -0.055), (0.050, -0.050), (0, -0.056)], 32, 0.8), mesh.revolve([(0, 0.060), (0.046, 0.050), (0.050, 0.055), (0.020, 0.085), (0.006, 0.095), (0, 0.095)], 32, 0.8), mesh.cylinder(0.0022, 0.9, 8).transformed(m3.translate(0, 0.54, 0))])),
                     "flame": mk(mesh.revolve([(0, -0.055), (0.036, -0.052), (0.056, -0.010), (0.048, 0.050), (0, 0.055)], 32, 0.5))}
        self.card = mk(mesh.MeshData([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [(0, 0, 1)] * 4, [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3]))
        pale = sf.marble((214, 206, 194), (186, 176, 164), 5, None, 0.16)
        grey = sf.marble((74, 84, 88), (120, 126, 126), 9, None, 0.10)
        tile = sf.hexagons((((12, 74, 88), 5), ((18, 96, 102), 4), ((10, 48, 78), 3)), (120, 122, 112), 8, 12)
        wall = sf.plaster((214, 190, 162), (184, 154, 126), 64)
        floor = sf.flags((150, 144, 136), (196, 188, 176), 3, 4, 0.10)
        brass = dict(metallic=1.0, roughness=0.24)
        thin = dict(roughness=0.55, translucency=0.55, double_sided=True, casts_shadow=False)
        self.mat = {
            "marble": self._skin("marble", pale), "column": self._skin("column", grey), "tile": self._skin("tile", tile, uv_scale=(0.55, 0.55), casts_shadow=False, coat=0.6),
            "plaster": self._skin("plaster", wall, uv_scale=(0.3, 0.3), casts_shadow=False), "floor": self._skin("floor", floor, uv_scale=(9.0, 5.6), casts_shadow=False, planar_reflection=0.75),
            "water": Material("water", base_color=(18, 74, 84), roughness=0.05, planar_reflection=0.9, casts_shadow=False),
            "brass": Material("brass", base_color=(232, 178, 92), **brass), "copper": Material("copper", base_color=(226, 128, 88), **brass),
            "soap": Material("soap", base_color=(150, 142, 84), roughness=0.62), "cloth": Material("cloth", base_color=(232, 224, 210), roughness=0.95, sheen_strength=0.4),
            "flame": Material("flame", base_color=(255, 196, 120), roughness=0.4, emissive=(255, 168, 80), emissive_strength=1.0, casts_shadow=False),
            "rose": Material("rose", base_color=(255, 62, 140), **thin), "blue": Material("blue", base_color=(44, 92, 255), **thin), "dark blue": Material("dark blue", base_color=(34, 24, 110), roughness=0.7, casts_shadow=False),
            "leaf": Material("leaf", base_color=(58, 150, 58), **{**thin, "roughness": 0.35}), "lavender": Material("lavender", base_color=(142, 84, 246), roughness=0.7, casts_shadow=False), "stalk": Material("stalk", base_color=(96, 140, 84), roughness=0.7, casts_shadow=False),
            "blossom": Material("blossom", base_color=(255, 104, 20), **thin), "stamen": Material("stamen", base_color=(255, 226, 120), roughness=0.6, casts_shadow=False),
            "lemon": Material("lemon", roughness=0.35, base_color_tex=pic(slice_of_lemon(), repeat=False), translucency=0.4, casts_shadow=False),
            "coal": Material("coal", base_color=(30, 22, 20), roughness=0.9, emissive=(255, 255, 255), emissive_tex=pic(embers()), emissive_strength=7.0, casts_shadow=False),
            "pumice": Material("pumice", base_color=(196, 190, 182), roughness=0.95, base_color_tex=pic(pores()), uv_scale=(2.0, 1.0)),
        }
        for k, c in enumerate(GLASS):
            self.mat[f"glass{k}"] = Material(f"glass{k}", base_color=(10, 10, 10), roughness=0.2, emissive=c, emissive_strength=1.0, casts_shadow=False)
        self.film = None
        self.stains: dict = {}

    @staticmethod
    def _pumice() -> mesh.MeshData:
        p, idx = mesh.icosphere(4)
        from ...engine.procedural import noise3
        p = np.asarray(p, np.float64)
        q = p * (1 + 0.10 * (noise3(p * 1.7, 2, 0.5, 3) - 0.5) - 0.10 * np.clip(noise3(p * 7.0, 2, 0.5, 9) - 0.52, 0, 1)[:])[:, None] * BALL * 0.93
        d = mesh.MeshData(q, p, np.stack([np.arctan2(p[:, 0], p[:, 2]) / math.tau * 2, p[:, 1] * 0.5], -1), np.asarray(idx).reshape(-1))
        t = np.asarray(d.indices).reshape(-1, 3)
        n = np.zeros_like(q)
        f = np.cross(q[t[:, 1]] - q[t[:, 0]], q[t[:, 2]] - q[t[:, 0]])
        for i in range(3):
            np.add.at(n, t[:, i], f)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        d.normals = (n * np.sign((n * p).sum(1).mean())).astype(F32)
        return d

    def _mk(self, data):
        self.made.append(out := mesh.Mesh(self.ctx, data))
        return out

    def _pic(self, img, **kw):
        self.made.append(out := textures.Later(self.ctx, img, **{"repeat": True, "bleed": False, "mipmaps": True, **kw}))
        return out

    def _skin(self, name: str, s, **kw) -> Material:
        return Material(name, **{"metallic": 1.0, "roughness": 1.0, "base_color_tex": self._pic(s.colour), "metal_rough_tex": self._pic(s.surface, srgb=False), "normal_tex": self._pic(s.normal, srgb=False), **kw})

    def release(self) -> None:
        for thing in (*self.made, *self.stains.values(), *([self.film] if self.film else [])):
            thing.release()

    # ------------------------------------------------------------------------ drawing
    def lights(self, hour: Hour, t: float) -> list:
        out = []
        for i, p in enumerate(self.LAMPS):
            k = hour.lamps * (1 + 0.05 * math.sin(t * 6.3 + i * 2) + 0.03 * math.sin(t * 11.1 + i))
            out.append(PointLight((p[0], p[1], p[2] + 0.12), (255, 176, 96), 1.6 * k, 4.5, soft=0.2, seen=False))
        out.append(PointLight((-0.5, 1.5, 1.7), hour.room, 3.4 * hour.level + 0.10 + 0.95 * max(0.0, hour.lamps - 0.5), 4.5, soft=0.6, seen=False))
        out.append(PointLight((0, 1.5, MIDDLE + 0.2), hour.room if hour.key != "night" else (255, 170, 90), 7.0 * hour.level + 0.55 * hour.lamps, 7.0, soft=0.6, seen=False))
        return out

    def set_up(self, r, hour: Hour) -> None:
        """Before the renderer begins: the steam, the sun's way in."""
        if hour.key not in self.stains:
            s = self.stains[hour.key] = Stain(self.ctx, (1024, 1024), (-ACROSS / 2, PANE, MIDDLE - ACROSS / 2), (ACROSS, 0, 0), (0, 0, ACROSS), soft=0.010)
            s.write(sunlight(hour))
        r.stain, r.beams, r.dust = self.stains[hour.key], hour.beams, 0.0035 * hour.lamps
        r.reflection_plane = FLOOR

    def scene(self, r, hour: Hour, t: float, aim: float = -math.pi / 2, recoil: float = 0.0, down: float = 0.0) -> None:
        """``aim``: the rules' angle; ``down``: how many metres the lintel has come down."""
        m, parts = self.mat, self.parts
        for k in range(len(GLASS)):
            m[f"glass{k}"].emissive_strength = hour.eyes
        for k, shape in parts["hall"].items():
            r.draw(shape, m[k])
        r.draw(self.floor, m["floor"])
        for k, shape in parts["columns"].items():
            r.draw(shape, m[k])
        for k, shape in parts["lintel"].items():
            r.draw(shape, m[k], m3.translate(0, -down, 0))
        for k, shape in parts["stand"].items():
            r.draw(shape, m[k])
        r.draw(parts["pipe"]["brass"], m["brass"], m3.translate(*LAUNCH, 0) @ m3.rotate_z(-aim - math.pi / 2) @ m3.translate(0, -0.02 * recoil, 0))
        m["flame"].emissive_strength = 3.2 * hour.lamps * (1 + 0.05 * math.sin(t * 6.3))
        for i, p in enumerate(self.LAMPS):
            q = m3.translate(p[0], p[1] + 0.99, p[2]) @ m3.rotate_z(0.010 * math.sin(t * 0.8 + i)) @ m3.translate(0, -0.99, 0)
            r.draw(self.lamp["brass"], m["brass"], q)
            r.draw(self.lamp["flame"], m["flame"], q)

    def bubbles(self, r, pieces, t: float, hour: Hour) -> None:
        """``pieces``: (kind, across, up, towards us, size, a number of its own, how far burst) for each."""
        if self.film is None:
            self.film = Bubbles(self.ctx)
        film = self.film
        film.clear()
        film.lamps = [((x, y, z + 0.1), lin((255, 184, 104), 9.0 * hour.lamps), 500.0) for x, y, z in self.LAMPS]
        by: dict = {}
        places, radii, colours, seeds, burst, glow = [], [], [], [], [], []
        for kind, x, y, z, size, seed, gone in pieces:
            turn = 0.35 * math.sin(seed * 9.1) + 0.05 * math.sin(t * 0.9 + seed * 5)
            lean = 0.12 * math.sin(t * 0.7 + seed * 3.3)
            q = m3.translate(x, y, z) @ m3.rotate_y(lean) @ m3.rotate_x(-0.10) @ m3.rotate_z(turn) @ m3.scale(size * 1.12 * (1 - gone))
            by.setdefault(kind, []).append(q)
            if kind == STONE:
                continue
            places.append((x, y, z))
            radii.append(BALL * 0.985 * size)
            body = {RAINBOW: 0.10, BOMB: 0.60}.get(kind, 1.0)
            colours.append((*lin(COLOURS[kind]), body))
            seeds.append(seed)
            burst.append(gone)
            glow.append({RAINBOW: 0.1}.get(kind, 0.85))
        for kind, ms in by.items():
            ms = np.array(ms, F32)
            if kind == BOMB:
                r.draw_instanced(self.coal, self.mat["coal"], ms)
            elif kind == STONE:
                r.draw_instanced(self.stone, self.mat["pumice"], ms)
            else:
                for n, shape in self.inside.get(kind, {}).items():
                    r.draw_instanced(shape, self.mat[n], ms)
        if places:
            film.put(places, radii, colours, seeds, burst, glow)
            r.draw_extra(film)

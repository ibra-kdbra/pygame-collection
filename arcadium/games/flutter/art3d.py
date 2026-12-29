"""The drowned colonnade, for the engine: the moth, the broken columns, the arcade behind them, and four hours of the day.

One metre is a hundred of the game's pixels, and the moth stays at x = 0: everything else comes towards it. Nothing here is
loaded from a file. Without a GL context the shapes are plain data, so tests can measure them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields

import numpy as np

from ...engine import mesh, procedural, textures
from ...engine import math3d as m3
from ...engine.environment import Environment, _clamp_sun, _float_texture, equirect_dirs, sun_direction
from ...engine.material import Material, srgb_to_linear
from ...engine.painting import rgba, step
from ...engine.renderer3d import Camera, Fog
from ..block_roll import lake3d as lk
from ..block_roll import surfaces3d as sf
from ..block_roll.temple3d import hewn

F32 = np.float32
PX = 0.01                                            # metres to a pixel of the game
WATER = 650                                          # the row of the game's field where the water is
SHAFT, CAP, LIP = 0.42, 0.32, 0.52                   # half a column's width, how high its end is, and half as wide
BEAM = (6.44, 8.6)                                   # the underside and the top of the beam the upper halves hang from
BAY = 4.4                                            # one arch of the arcade behind
AROUND = 88.0                                        # after so many metres the same water comes round again
WARM, COOL = (255, 168, 78), (96, 196, 255)          # the light in a still gate, and in one that moves


def lin(c, k: float = 1.0) -> tuple:
    return tuple(srgb_to_linear(v) * k for v in c[:3])


def at(px: float, py: float, z: float = 0.0) -> tuple:
    """A place in the game's field, seen from the moth."""
    return ((px - 150) * PX, (WATER - py) * PX, z)


# ---------------------------------------------------------------------------- the four hours
@dataclass(frozen=True)
class Hour:
    key: str
    name: str
    phase: float                                     # where it is in the game's day
    zenith: tuple
    horizon: tuple
    glow: tuple                                      # round the sun or the moon
    light: tuple                                     # its colour, and how strong
    sun: tuple                                       # up, round: in degrees; -90 is straight ahead
    cloud: tuple                                     # lit, in shadow, how much of the sky
    level: float                                     # how bright the sky is
    fog: tuple                                       # colour, density
    water: tuple
    stone: tuple
    fill: float                                      # light from the side you look from
    lamps: float                                     # how much the gates' own light does
    stars: float = 0.0
    disc: float = 0.0                                # the sun's or the moon's size, in degrees
    exposure: float = 1.0


HOURS = {h.key: h for h in (
    Hour("dawn", "Dawn", 0.06, (84, 128, 200), (255, 212, 186), (255, 176, 116), ((255, 190, 140), 2.8), (8.5, -74), ((255, 222, 198), (164, 156, 190), 0.5), 0.95,
         ((240, 204, 196), 0.018), (44, 60, 72), (238, 228, 220), 0.55, 0.7, disc=1.4),
    Hour("day", "Midday", 0.25, (38, 104, 186), (190, 222, 240), (255, 250, 236), ((255, 244, 224), 4.4), (48, 62), ((255, 255, 255), (190, 210, 230), 0.40), 1.05,
         ((170, 208, 232), 0.011), (12, 66, 72), (240, 234, 222), 0.2, 0.4),
    Hour("dusk", "Dusk", 0.5, (40, 62, 138), (255, 186, 140), (255, 132, 70), ((255, 156, 92), 2.6), (6.0, -79), ((255, 158, 132), (96, 88, 150), 0.40), 0.80,
         ((186, 132, 150), 0.017), (34, 40, 66), (228, 210, 206), 0.6, 1.0, stars=0.25, disc=1.7),
    Hour("night", "Night", 0.75, (6, 12, 36), (40, 70, 116), (110, 150, 220), ((158, 190, 255), 1.5), (11.5, -77), ((120, 148, 200), (22, 32, 66), 0.42), 0.95,
         ((44, 74, 122), 0.022), (10, 20, 34), (206, 210, 222), 0.45, 1.35, stars=1.0, disc=0.95, exposure=1.12),
)}


def between(a, b, t: float):
    """Numbers, and whatever is made of them, ``t`` of the way from one to the other."""
    if isinstance(a, tuple):
        return tuple(between(x, y, t) for x, y in zip(a, b, strict=True))
    return a + (b - a) * t


def day(phase: float) -> tuple[Hour, str, str, float]:
    """The hour at a time of the game's day, the two it lies between, and how far along. Each stays a while before it turns into
    the next. The sun crosses the sky from dawn to dusk, sets and makes room for the moon."""
    order = tuple(HOURS)
    k = (phase % 1.0) * 4
    first, then = order[int(k) % 4], order[(int(k) + 1) % 4]
    leave = 0.45 if first == "dawn" else 0.3                     # a run begins at dawn: time to see it. The night is there when the rules say so
    t = float(step(leave, leave + 0.4, k % 1.0))
    a, b = HOURS[first], HOURS[then]
    if t in (0.0, 1.0):
        return (b if t else a), first, then, t
    made = {f.name: between(getattr(a, f.name), getattr(b, f.name), t) for f in fields(Hour) if f.name not in ("key", "name", "phase")}
    near = a if t < 0.5 else b
    if "night" in (first, then):                                 # one sets, the other rises, and for a moment there is neither
        up = float(step(0.0, 1.0, abs(1 - 2 * t)))
        made.update(sun=(between(-3.0, near.sun[0], up), near.sun[1]), light=(near.light[0], near.light[1] * up), disc=near.disc)
    return Hour(key=near.key, name=near.name, phase=phase % 1.0, **made), first, then, t


def shine(hour: Hour) -> tuple:
    """Which way the hour's light comes from, never from below, and its colour."""
    return sun_direction(math.radians(max(2.0, hour.sun[0])), math.radians(hour.sun[1])), lin(*hour.light)


def sky(hour: Hour, wide: int = 2048) -> np.ndarray:
    """The sky all round (linear light): its colours, its clouds, and the glow where the light comes from."""
    d = equirect_dirs(wide, wide // 2).astype(F32)
    y = d[..., 1]
    up = np.clip(y, 0, 1)[..., None]
    near, far = np.array(lin(hour.horizon), F32), np.array(lin(hour.zenith), F32)
    rgb = near + (far - near) * (1 - np.exp(-up * 7.0)) ** 0.85
    sun = sun_direction(math.radians(hour.sun[0]), math.radians(hour.sun[1]))
    to = np.clip(d @ sun, 0, 1)[..., None]
    glow = np.array(lin(hour.glow), F32)
    rgb = rgb + glow * (0.16 * to ** 10 + 0.5 * to ** 70 + 1.5 * to ** 900)
    lit, dark, cover = hour.cloud
    high = y > 0.012
    p = d[high]
    p = np.stack([p[:, 0], p[:, 2] * 1.5], axis=1) / (p[:, 1:2] + 0.10)
    q = np.stack([p[:, 0], np.full(len(p), 3.7, F32), p[:, 1]], axis=1)
    n = procedural.noise3(q * F32(0.75), 6, 0.55, seed=len(hour.name))
    thick = step(1.0 - cover, 1.24 - cover, n)
    thin = step(1.0 - cover, 1.55 - cover, n)                    # the edges let the light through
    away = to[high][:, 0]
    k = np.clip(1.1 - thin * 1.5 + 0.7 * away ** 6, 0, 1)[:, None]
    paint = np.array(lin(dark), F32) * (1 - k) + np.array(lin(lit), F32) * k * (0.9 + 1.3 * away[:, None] ** 30)
    a = (thick * step(0.012, 0.11, y[high]) * 0.92)[:, None]
    rgb[high] = rgb[high] * (1 - a) + paint * a
    rgb = np.where(y[..., None] < 0, near * 0.35, rgb)
    return (rgb * hour.level).astype(F32)


def painted(hour: Hour) -> tuple:
    """The sky as the graphics card wants it, all worked out beforehand: the picture, and a small one to light things by."""
    big = small = sky(hour)
    while small.shape[1] > 512:
        small = 0.25 * (small[0::2, 0::2] + small[1::2, 0::2] + small[0::2, 1::2] + small[1::2, 1::2])
    return tuple(np.dstack([rgb, np.ones(rgb.shape[:2], F32)]).astype(np.float16) for rgb in (big, _clamp_sun(small)))


def environment(ctx, hour: Hour, pictures=None):
    """Sends the sky of an hour to the graphics card, a step at a time; the last step is the ``Environment``."""
    sun, colour = shine(hour)
    big, small = pictures or painted(hour)
    high, wide = big.shape[:2]
    picture = _float_texture(ctx, (wide, high))
    for y in range(0, high, 128):                                # 2 MB at a time: a frame never waits for the whole sky
        picture.write(big[y:y + 128].tobytes(), viewport=(0, y, wide, 128))
        yield None
    picture.build_mipmaps()
    yield None
    env = Environment(ctx, _float_texture(ctx, (small.shape[1], small.shape[0]), small), sun=sun, sun_color=colour, background=picture, samples=64)
    env.sun_disc = False                                         # ``Garden.scenery`` draws it
    yield env


def fog(hour: Hour) -> Fog:
    c, density = hour.fog
    return Fog(density=density, height_falloff=0.10, color=tuple(min(255.0, v * hour.level ** 0.45) for v in c), sun_scatter=0.35, start=15.5, max_opacity=0.96)


def camera(aspect: float, sway=(0.0, 0.0)) -> Camera:
    """Level, so that columns stand upright, through a long lens slid upwards. On a narrow screen it steps back."""
    fov, back = 27.0, 15.8
    high = back * math.tan(math.radians(fov / 2))                 # half of what the picture shows, up and down, where the moth flies
    wide = high * aspect
    if wide < 2.4:                                               # upright screens: the width the game always had
        back *= 2.4 / wide
        high, wide = high * 2.4 / wide, 2.4
    eye, mid = 2.25, max(3.28, high - 0.52)
    return Camera(position=(wide * 0.46 + sway[0], eye + sway[1], back), target=(wide * 0.46 + sway[0] * 0.7, eye + sway[1], 0.0), fov=fov, near=2.0, far=900.0,
                  shift=(0.0, (mid - eye) / high))


# ---------------------------------------------------------------------------- stone
def shaft(length: float = 7.0, seed: int = 0) -> mesh.MeshData:
    """A fluted column from y = 0 down, in drums that don't quite sit straight on each other."""
    rng = np.random.default_rng(seed)
    n, flutes = 120, 20
    a = np.linspace(0, math.tau, n, endpoint=False)
    hollow = 1 - 0.075 * np.abs(np.sin(a * flutes / 2)) ** 0.7
    out, y = [], -CAP + 0.02
    while y > -length:
        h = rng.uniform(0.8, 1.25)
        off, turn = rng.normal(0, 0.006, 2), rng.normal(0, 0.03)
        rows = []
        for t, k in ((0.0, 0.955), (0.022, 1.0), (h * 0.5, 1.0), (h - 0.03, 1.0), (h - 0.008, 0.955)):
            r = SHAFT * k * hollow
            rows.append(np.stack([off[0] + r * np.cos(a + turn), np.full(n, y - t), off[1] - r * np.sin(a + turn)], axis=1))
        body = mesh.loft(rows[::-1], u_repeat=2.0)
        uv = body.uvs.copy()
        uv[:, 1] = -body.positions[:, 1] / 1.4 + rng.random()
        out.append(mesh.MeshData(body.positions, body.normals, uv, body.indices, body.tangents).shaded(rng.uniform(0.86, 1.05)))
        y -= h
    return mesh.merge(out)


def end() -> dict:
    """Where a column was cut through: a stone cushion, a bronze ring, and the lamp of alabaster set into it. Its face is at y = 0."""
    c, w = CAP, LIP
    stone = [(0.0, -c), (SHAFT + 0.005, -c), (SHAFT + 0.03, -c + 0.035), (SHAFT + 0.012, -c + 0.065), (SHAFT + 0.03, -c + 0.11), (w - 0.015, -0.125), (w - 0.03, -0.11), (0.0, -0.11)]
    bronze = [(w - 0.10, -0.115), (w - 0.012, -0.115), (w, -0.103), (w, -0.082), (w - 0.018, -0.074), (w - 0.10, -0.074)]
    rim = [(w - 0.085, -0.03), (w - 0.02, -0.03), (w - 0.004, -0.018), (w - 0.012, 0.0), (w - 0.085, 0.0)]
    glass = [(0.0, -0.08), (w - 0.035, -0.08), (w - 0.022, -0.054), (w - 0.035, -0.028), (w - 0.08, -0.010), (0.0, -0.004)]
    return {"stone": mesh.revolve(stone, 72), "bronze": mesh.merge([mesh.revolve(bronze, 72), mesh.revolve(rim, 72)]), "glass": mesh.revolve(glass, 72)}


def chevrons() -> mesh.MeshData:
    """Three marks round a column that moves, one above the other: told by shape, not only by colour."""
    out = []
    for k in range(3):
        y = -0.62 - 0.2 * k
        for turn in range(5):
            p = [(-0.12, y - 0.10, SHAFT + 0.004), (0.0, y, SHAFT + 0.022), (0.12, y - 0.10, SHAFT + 0.004)]
            out.append(mesh.sweep(p, 0.013, 6).transformed(m3.rotate_y((turn - 2) * math.tau / 5)))
    return mesh.merge(out)


def _run(x0: float, x1: float, y: float, h: float, z: float, deep: float, rng, long: float = 1.6, bevel: float = 0.022) -> list:
    """A course of blocks from x0 to x1."""
    n = max(1, round((x1 - x0) / long))
    cuts = np.linspace(x0, x1, n + 1)
    cuts[1:-1] += rng.uniform(-0.18, 0.18, n - 1) * long
    return [hewn(b - a - 0.012, h - 0.012, deep + rng.uniform(-0.02, 0.02), bevel, shift=tuple(rng.random(2) * 4))
            .transformed(m3.translate((a + b) / 2, y + h / 2, z)).shaded(rng.uniform(0.8, 1.06)) for a, b in zip(cuts, cuts[1:], strict=False)]


def beam(seed: int = 3, long: float = 22.0) -> mesh.MeshData:
    """The beam overhead, from one end of the picture to the other; it repeats after ``long`` metres."""
    rng, lo = np.random.default_rng(seed), BEAM[0]
    out = _run(0, long, lo + 0.16, 0.5, 0.0, 1.06, rng, 2.75) + _run(0, long, lo + 0.66, 0.12, 0.0, 1.22, rng, 2.75, 0.03)
    out += _run(0, long, lo, 0.16, 0.0, 0.94, rng, 2.75, 0.03)
    for k in range(3):
        out += _run(0, long, lo + 0.78 + 0.46 * k, 0.46, 0.0, 1.0, rng, 1.375)
    return mesh.merge(out)


def bay(kind: int) -> mesh.MeshData:
    """One arch of the arcade: whole (0, 1), its arch fallen in (2), or only the pier left (3, 4)."""
    rng = np.random.default_rng(40 + kind)
    out, deep, half, spring = [], 1.1, 0.52, 2.7
    tall = (99, 99, 99, 1.5, 2.3)[kind]
    y = -0.9
    while y < min(spring, tall) - 0.05:
        h = min(rng.uniform(0.42, 0.62), spring - y)
        out += _run(-half, half, y, h, 0, deep, rng, 0.8 if rng.random() < 0.6 else 1.3)
        y += h
    if kind >= 3:                                    # and what is left of the next course: nothing breaks off level
        out += [d.shaded(0.95) for d in _run(-half, half * rng.uniform(-0.4, 0.3), y, 0.44, 0.06, deep * 0.8, rng, 0.8)]
        out.append(hewn(0.5, 0.36, 0.55, 0.05).transformed(m3.translate(half * 0.5, y + 0.15, -0.1) @ m3.rotate_z(0.22) @ m3.rotate_y(0.5)))
        return mesh.merge(out)
    out += _run(-half - 0.08, half + 0.08, spring, 0.17, 0, deep + 0.16, rng, 1.3)
    foot, r = spring + 0.17, BAY / 2 - half
    ring, stones = 0.42, 15
    for k in range(stones):
        if kind == 2 and k <= 11:
            continue
        a = math.pi * (k + 0.5) / stones
        w = math.pi * (r + ring / 2) / stones
        out.append(hewn(w - 0.012, ring * rng.uniform(0.96, 1.04), deep + 0.05, 0.02, shift=tuple(rng.random(2) * 4))
                   .transformed(m3.translate(BAY / 2 + math.cos(a) * (r + ring / 2), foot + math.sin(a) * (r + ring / 2), 0) @ m3.rotate_z(a - math.pi / 2)).shaded(rng.uniform(0.84, 1.06)))
    top, y = foot + r + ring, foot
    while y < top - 0.02:
        h = min(0.38, top - y)
        x = math.sqrt(max(0.0, (r + ring - 0.10) ** 2 - (y - foot + h) ** 2)) if y - foot + h < r + ring - 0.10 else 0.0
        edge = BAY / 2 - x
        if kind == 2:
            edge = min(edge, 0.55 + 0.45 * rng.random()) if y - foot < 1.0 else 0
        for s in (0, 1):
            if edge > 0.12 and not (kind == 2 and s):
                a, b = (0.0, edge) if s == 0 else (BAY - edge, BAY)
                out += _run(a, b, y, h, 0, deep - 0.06, rng, 0.9)
        y += h
    if kind != 2:
        out += _run(0, BAY, top, 0.16, 0, deep + 0.22, rng, 1.5) + _run(0, BAY, top + 0.16, 0.42 if kind == 0 else 0.0001, 0, deep - 0.2, rng, 1.1)[: 99 if kind == 0 else 2]
    return mesh.merge(out)


def cypress(seed: int) -> dict:
    """A cypress eight metres tall: a dark flame of leaves on a short trunk."""
    rng = np.random.default_rng(seed)
    n = 2600
    t, a = rng.random(n) ** 0.85, rng.uniform(0, math.tau, n)
    lump = 1 + 0.16 * np.sin(a * 3 + t * 17 + seed) + 0.10 * np.sin(a * 5 - t * 31)
    r = 0.86 * np.sin(np.clip(t * 0.93 + 0.07, 0, 1) ** 0.62 * math.pi) ** 0.75 * lump * rng.uniform(0.72, 1.0, n)
    p = np.stack([r * np.cos(a), 0.5 + t * 7.4, r * np.sin(a)], axis=1)
    out = np.stack([np.cos(a), np.full(n, 0.55), np.sin(a)], axis=1)
    shade = np.clip(0.55 + 0.5 * (r / 0.9) + 0.15 * t, 0.4, 1.15)
    core = mesh.tube([(0.4, 0.2, 0.2), (1.6, 0.5, 0.5), (4.5, 0.46, 0.46), (7.0, 0.14, 0.14)], 10)
    return {"leaf": lk.leaves(p, lk._unit(out), rng, 0.46, 0.17, 0.45, shade), "trunk": mesh.merge([mesh.tube([(-0.6, 0.17, 0.17), (1.4, 0.12, 0.12)], 9), core.shaded(0.3)])}


def hills(seed: int, high: float, long: float) -> mesh.MeshData:
    """A line of hills as a standing sheet that meets itself after ``long`` metres."""
    n = 512
    u = np.arange(n + 1) / n * math.tau
    ring = np.stack([np.cos(u), np.sin(u), np.full(n + 1, seed * 1.7)], axis=1)
    top = high * (0.35 + 0.65 * procedural.noise3(ring * 1.6, 3, 0.5, seed)) + 0.05 * high * procedural.noise3(ring * 34, 3, 0.6, seed + 1)
    x = np.arange(n + 1) / n * long
    p = np.concatenate([np.stack([x, np.full(n + 1, -1.0), np.zeros(n + 1)], 1), np.stack([x, top, np.zeros(n + 1)], 1)])
    i = np.arange(n)
    idx = np.stack([i, i + 1, i + n + 2, i, i + n + 2, i + n + 1], axis=1).reshape(-1)
    return mesh.MeshData(p, np.tile((0.0, 0.3, 0.954), (len(p), 1)), p[:, :2] / 8, idx, np.tile((1.0, 0.0, 0.0, 1.0), (len(p), 1)))


# ---------------------------------------------------------------------------- the moth
def _curve(points, t):
    """Through four control points (a Bezier curve), at each of ``t``."""
    a, b, c, d = (np.asarray(p, float) for p in points)
    t = np.asarray(t)[..., None]
    return a * (1 - t) ** 3 + 3 * b * t * (1 - t) ** 2 + 3 * c * t * t * (1 - t) + d * t ** 3


def wing(front: bool, side: int) -> mesh.MeshData:
    """A wing lying flat, its hinge along x and its tip out towards z x ``side``. u runs from root to tip, v from the leading edge back."""
    if front:
        lead, trail = ((0.055, 0), (0.17, 0.10), (0.25, 0.32), (0.13, 0.50)), ((-0.05, 0), (-0.13, 0.15), (-0.08, 0.30), (0.13, 0.50))
    else:
        lead, trail = ((0.0, 0), (0.0, 0.16), (-0.06, 0.30), (-0.20, 0.345)), ((-0.07, 0), (-0.20, 0.04), (-0.30, 0.16), (-0.20, 0.345))
    nu, nv = 24, 14
    u, v = np.meshgrid(np.linspace(0, 1, nu + 1), np.linspace(0, 1, nv + 1), indexing="ij")
    a, b = _curve(lead, u[:, 0]), _curve(trail, u[:, 0])
    p = a[:, None] * (1 - v[..., None]) + b[:, None] * v[..., None]
    scallop = 0.012 * np.sin(u * 28) * v ** 6 * np.sin(u * math.pi)
    y = 0.055 * np.sin(u * math.pi * 0.9) * (1 - 0.7 * v) - 0.03 * u * u + 0.006 * np.sin(v * 21)     # bowed, and ribbed by its veins
    pos = np.stack([p[..., 0] - scallop, y, p[..., 1] * side], axis=2).reshape(-1, 3)
    idx = mesh._grid_indices(nu, nv).reshape(-1)
    if side < 0:
        idx = idx.reshape(-1, 3)[:, ::-1].reshape(-1)
    return mesh.MeshData(pos, None, np.stack([u, v], axis=2).reshape(-1, 2), idx)


def moth() -> dict:
    """Everything of the moth but its wings, heading for +x. A pixel of the game is a centimetre, so it is a very large one."""
    rng = np.random.default_rng(4)
    n = 1500
    d = lk._unit(rng.normal(0, 1, (n, 3)))
    size, mid = np.array((0.105, 0.075, 0.075)), np.array((0.02, 0.005, 0.0))
    fur = lk.leaves(mid + d * size, lk._unit(d + (-0.7, 0, 0)), rng, 0.062, 0.011, 0.45, np.clip(0.75 + 0.3 * d[:, 1] + rng.normal(0, 0.08, n), 0.4, 1.2))
    d = lk._unit(rng.normal(0, 1, (260, 3)))
    head = lk.leaves(np.array((0.125, 0.008, 0)) + d * 0.036, d, rng, 0.03, 0.007, 0.5, np.full(260, 0.95))
    tail = [(-0.05, 0.062), (-0.09, 0.072), (-0.15, 0.074), (-0.21, 0.066), (-0.265, 0.050), (-0.31, 0.030), (-0.34, 0.008)]
    rings = []
    for (x, r), (x1, r1) in zip(tail, tail[1:], strict=False):
        for k in (0.0, 0.35, 0.72, 0.9):
            q = (r + (r1 - r) * k) * (0.93 if k == 0.0 else 1.0)
            rings.append((-(x + (x1 - x) * k), q, q))
    belly = mesh.tube(rings, 24).transformed(m3.rotate_z(math.pi / 2 + 0.10))
    core = mesh.sphere(1.0, 20, 12).transformed(m3.translate(*mid) @ m3.scale(0.09, 0.062, 0.062))
    eyes = mesh.merge([mesh.sphere(0.0145, 14, 10).transformed(m3.translate(0.143, 0.014, s * 0.030)) for s in (-1, 1)])
    feelers = []
    for s in (-1, 1):
        t = np.linspace(0, 1, 15)
        p = _curve(((0.145, 0.032, s * 0.014), (0.20, 0.10, s * 0.03), (0.25, 0.13, s * 0.09), (0.30, 0.10, s * 0.13)), t)
        feelers.append(mesh.sweep(p, np.linspace(0.0034, 0.0012, 15), 5))
        for i in range(2, 15):
            long = 0.036 * math.sin(math.pi * (i - 1) / 14.5)
            feelers += [mesh.sweep([p[i], p[i] + np.array((0.45, -0.3, w)) * long], 0.0013, 3) for w in (-0.9, 0.9)]
    legs = [mesh.sweep(_curve(((0.05 - 0.04 * k, -0.05, s * 0.03), (0.04 - 0.04 * k, -0.11, s * 0.06), (-0.03 - 0.05 * k, -0.10, s * 0.05), (-0.08 - 0.05 * k, -0.13, s * 0.04)), np.linspace(0, 1, 7)), 0.0036, 5)
            for k in range(3) for s in (-1, 1)]
    return {"fur": mesh.merge([fur, head]), "core": core, "belly": belly, "eyes": eyes, "dark": mesh.merge(feelers + legs)}


def wing_picture(front: bool, size: int = 512) -> tuple:
    """Silk and scales: (its colours, what the lantern behind it lights up). Columns run from root to tip."""
    v, u = ((np.mgrid[0:size, 0:size] + 0.5) / size).astype(F32)
    grain = procedural.fbm(size, size, 60, 2, 0.6, 5) - 0.5
    broad = procedural.fbm(size, size, 6, 4, 0.55, 6) - 0.5
    ivory, peach, wine, teal = (np.array(c, F32) / 255 for c in ((250, 238, 212), (242, 178, 122), (112, 34, 42), (40, 120, 132)))

    def over(a, b, k):
        return a * (1 - k[..., None]) + b * k[..., None]

    rgb = over(np.broadcast_to(ivory, (size, size, 3)), peach, np.clip(0.85 - 1.5 * u + broad, 0, 1))
    bent = u + 0.10 * np.sin(v * math.pi) + 0.03 * broad
    rgb = over(rgb, peach * 0.82, step(0.05, 0.0, np.abs(bent - 0.86) - 0.012) * 0.9)
    rgb = over(rgb, wine, step(0.90, 0.955, bent) * 0.8)
    rgb = over(rgb, wine * 0.8, step(0.022, 0.006, np.abs(bent - 0.36 - 0.03 * np.sin(v * 17))) * 0.75)
    vein = step(0.030, 0.006, np.abs(((v * 7.0 + 0.5 * u) % 1) - 0.5) * (0.35 + u))
    rgb = over(rgb, wine * 1.15, vein * 0.42 * (1 - 0.5 * u))
    if front:
        rgb = over(rgb, wine, step(0.10, 0.045, v + 0.02 * broad) * 0.95)
    eye = 1.25 * np.hypot((u - 0.62) * 1.25, (v - (0.45 if front else 0.52)) * 0.62)
    for r, c in ((0.108, wine * 0.55), (0.092, peach * 1.04), (0.066, teal), (0.040, wine * 0.25)):
        rgb = over(rgb, c, step(r, r - 0.022, eye + 0.018 * broad) * 0.88)
    rgb = over(rgb, ivory, step(0.013, 0.007, np.hypot((u - 0.60) * 1.25, (v - 0.42) * 0.62)))
    rgb = rgb * (1 + 0.26 * grain + 0.25 * broad)[..., None]
    shine = np.clip(1 - u * 1.05, 0, 1) ** 1.7 * (1 - 0.55 * vein)
    return rgba(rgb), rgba(rgb * shine[..., None] * np.array((1.0, 0.72, 0.42), F32))


def belly_picture(size: int = 256) -> tuple:
    """The lantern: honey between dark bands. (colours, light)"""
    v = ((np.arange(size) + 0.5) / size).astype(F32)[:, None]
    band = step(0.30, 0.46, np.abs(((v * 6) % 1) - 0.5))
    hot = np.clip(np.sin(v * math.pi) * 1.15, 0, 1) ** 0.7 * (1 - 0.86 * band)
    k = np.broadcast_to(hot, (size, size))[..., None]
    return rgba(np.array((0.36, 0.14, 0.08), F32) * (1 - k) + np.array((1.0, 0.68, 0.30), F32) * k), rgba(k * np.array((1.0, 0.70, 0.34), F32))


def moon_picture(size: int = 512) -> np.ndarray:
    y, x = ((np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1).astype(F32) * 1.02
    r = np.hypot(x, y)
    z = np.sqrt(np.clip(1 - r * r, 0, 1))
    p = np.stack([x, y, z], axis=2)
    sea, rough = procedural.noise3(p * 1.5, 4, 0.55, 12), procedural.noise3(p * 9, 4, 0.6, 13)
    tone = 0.92 - 0.42 * step(0.48, 0.66, sea) + 0.24 * (rough - 0.5)
    return rgba((tone * (0.72 + 0.28 * z))[..., None] * np.array((1.0, 0.985, 0.95), F32), step(1.0, 0.985, r))


# ---------------------------------------------------------------------------- the whole place
class Garden:
    """The shapes and materials of the colonnade, and where everything stands."""

    def __init__(self, ctx):
        self.ctx, self.made, self.waiting = ctx, [], {}
        mk, pic = self._mk, self._pic
        self.shafts = [mk(shaft(seed=k)) for k in range(3)]
        self.end = {k: mk(d) for k, d in end().items()}
        self.marks, self.beam = mk(chevrons()), mk(beam())
        self.bays = [mk(bay(k)) for k in range(5)]
        self.trees = [{k: mk(d) for k, d in cypress(s).items()} for s in (1, 2)]
        self.hills = [(mk(hills(3, 15.0, 260.0)), -120.0, 260.0), (mk(hills(8, 34.0, 420.0)), -230.0, 420.0)]
        self.moth = {k: mk(d) for k, d in moth().items()}
        self.wings = {(f, s): mk(wing(f, s)) for f in (True, False) for s in (-1, 1)}
        self.water, self.card = mk(mesh.plane(900.0, 420.0)), mk(mesh.MeshData([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [(0, 0, 1)] * 4, [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3], [(1, 0, 0, 1)] * 4))
        self.orb = mk(mesh.sphere(1.0, 16, 10))
        self.plants = {"pad": mk(lk.card()), "lotus": mk(lk.lotus(11, 0.8)), "rock": mk(lk.boulder(41)), "reed0": mk(lk.tuft(20, 22, 1.5, 0.22, 0.20, 0.034)), "reed1": mk(lk.tuft(21, 16, 1.1, 0.18, 0.28, 0.034)),
                       "ivy0": mk(lk.ivy(60, 110, 0.55)), "ivy1": mk(lk.ivy(61, 150, 1.5)), "ivy2": mk(lk.ivy(62, 170, 2.2))}
        paint, bumps = sf.stone(1024)
        paint = (paint * 0.5 + np.uint8(226) * 0.5).astype(np.uint8)              # marble, not granite
        paint[..., 3] = 255
        self.paint, self.bumps = pic(paint), pic(bumps, srgb=False)
        self.ring = pic(ring_picture(), repeat=False)
        dents = pic(sf.enamel(), srgb=False)
        self.halo = pic(fx_glow(), repeat=False)
        light = dict(base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False)
        old = dict(base_color_tex=self.paint, normal_tex=self.bumps)
        self.mat = {
            "stone": Material("stone", roughness=0.8, normal_scale=0.9, **old), "far stone": Material("far stone", roughness=0.9, normal_scale=1.1, **old),
            "bronze": Material("bronze", base_color=(196, 134, 78), metallic=0.85, roughness=0.34, normal_tex=dents, normal_scale=0.5),
            "glass": Material("alabaster", base_color=(255, 232, 200), roughness=0.35, emissive=(255, 255, 255), emissive_strength=1.0),
            "light": Material("light", **light),
            "halo": Material("halo", alpha_mode="add", base_color_tex=self.halo, double_sided=True, fog=0.0, soft=0.2, **light),
            "ring": Material("ring", alpha_mode="add", base_color_tex=self.ring, double_sided=True, **light),
            "leaf": Material("leaf", roughness=0.62, translucency=0.5, double_sided=True, sway=0.04, base_color_tex=pic(sf.shades(((( 74, 116, 62), 3), ((104, 140, 70), 2), ((142, 150, 78), 1)), 5), repeat=False, mipmaps=False)),
            "needle": Material("needle", casts_shadow=False, roughness=0.8, translucency=0.25, double_sided=True, base_color_tex=pic(sf.shades((((34, 62, 50), 3), ((48, 78, 56), 2)), 6), repeat=False, mipmaps=False)),
            "reed": Material("reed", casts_shadow=False, roughness=0.7, translucency=0.5, double_sided=True, sway=0.10, base_color_tex=pic(sf.shades((((96, 122, 66), 3), ((138, 146, 82), 2), ((164, 142, 88), 1)), 7, tip=1.25), repeat=False, mipmaps=False)),
            "pad": Material("pad", base_color=(82, 132, 80), roughness=0.5, alpha_mode="mask", base_color_tex=pic(sf.pad(), repeat=False, bleed=True), double_sided=True),
            "lotus": Material("lotus", base_color=(255, 226, 232), roughness=0.5, translucency=0.6, double_sided=True, emissive=(255, 200, 210), emissive_strength=0.05),
            "bark": Material("bark", casts_shadow=False, base_color=(92, 72, 58), roughness=0.9, **old), "hill": Material("hill", base_color=(54, 72, 70), roughness=1.0, casts_shadow=False),
            "water": Material("water", roughness=0.25, normal_tex=pic(sf.ripples(), srgb=False), normal_scale=0.5, planar_reflection=0.94, uv_scale=(260.0, 120.0), sunlit=0.03, casts_shadow=False),
            "fur": Material("fur", base_color=(255, 240, 214), roughness=0.85, translucency=0.5, double_sided=True, emissive=(255, 176, 104), emissive_strength=0.16),
            "core": Material("core", base_color=(214, 168, 126), roughness=0.9), "eye": Material("eye", base_color=(20, 8, 8), roughness=0.08),
            "dark": Material("dark", base_color=(92, 48, 34), roughness=0.7, emissive=(255, 160, 90), emissive_strength=0.05),
            "moon": Material("moon", base_color=(0, 0, 0), roughness=1.0, alpha_mode="blend", base_color_tex=(m := pic(moon_picture(), repeat=False)), emissive=(255, 255, 255), emissive_tex=m, casts_shadow=False, fog=0.0),
        }
        hot, lit = belly_picture()
        self.mat["belly"] = Material("belly", roughness=0.4, base_color_tex=pic(hot, repeat=False), emissive=(255, 255, 255), emissive_strength=1.5, emissive_tex=pic(lit, repeat=False))
        for f in (True, False):
            a, b = wing_picture(f)
            self.mat["wing", f] = Material("wing", roughness=0.6, translucency=0.8, double_sided=True, base_color_tex=pic(a, repeat=False), emissive=(255, 255, 255), emissive_strength=0.8, emissive_tex=pic(b, repeat=False))
        self._plant()

    def _mk(self, data):
        self.made.append(out := mesh.Mesh(self.ctx, data))
        return out

    def _pic(self, img, **kw):
        self.made.append(out := textures.Later(self.ctx, img, **{"repeat": True, "bleed": False, "mipmaps": True, **kw}))
        return out

    def release(self) -> None:
        for thing in self.made:
            thing.release()

    def _plant(self) -> None:
        """Where everything stands along the water: (shape, material) to (matrices, tints), once round."""
        rng = np.random.default_rng(12)
        self.along: dict = {}

        def put(key, mat, p, size, tint=None, turn=None, lean=None, tall=None):
            p = np.asarray(p, float)
            k = rng.uniform(0.8, 1.1, len(p)) if tint is None else tint
            turn = rng.uniform(0, math.tau, len(p)) if turn is None else turn
            self.along.setdefault((key, mat), []).append((lk.turned(p, size, turn, lean, tall), np.stack([k, k, k, np.ones(len(p))], axis=1)))

        kinds = np.array([0, 1, 0, 2, 3, 0, 1, 1, 0, 2, 4, 3, 0, 0, 2, 0, 1, 0, 2, 4])
        x = np.arange(len(kinds)) * BAY - AROUND / 2
        for k in range(5):
            p = np.stack([x[kinds == k], np.zeros((kinds == k).sum()), np.full((kinds == k).sum(), -11.5)], axis=1)
            put(("bay", k), "far stone", p, 1.0, turn=np.zeros(len(p)))
        whole = x[kinds < 2]
        p = np.stack([whole + BAY / 2 + rng.uniform(-1.6, 1.6, len(whole)), np.full(len(whole), 5.55), np.full(len(whole), -11.43)], axis=1)
        put("ivy1", "leaf", p, rng.uniform(1.0, 1.5, len(p)), turn=np.zeros(len(p)))
        put("ivy2", "leaf", p + (0.8, 0.0, 0.0), rng.uniform(0.8, 1.2, len(p)), turn=np.zeros(len(p)))
        for low, high, count, size in ((-9.5, -2.4, 46, (0.35, 0.95)), (-20, -14, 18, (0.8, 1.8))):
            p = np.stack([rng.uniform(-AROUND / 2, AROUND / 2, count), np.full(count, -0.02), rng.uniform(low, high, count)], axis=1)
            put("rock", "stone", p, rng.uniform(*size, count), lean=rng.normal(0, 0.15, (count, 2)), tall=0.75)
        spots = np.stack([rng.uniform(-AROUND / 2, AROUND / 2, 42), rng.uniform(-9.5, -2.2, 42)], axis=1)
        for shape in ("reed0", "reed1"):
            q = np.repeat(spots, 6, axis=0) + rng.normal(0, 0.42, (252, 2))
            put(shape, "reed", np.stack([q[:, 0], np.full(252, -0.05), np.minimum(q[:, 1], -1.6)], axis=1), rng.uniform(0.6, 1.15, 252))
        beds = np.stack([rng.uniform(-AROUND / 2, AROUND / 2, 46), rng.uniform(-9.0, 2.2, 46)], axis=1)
        q = np.repeat(beds, 13, axis=0) + rng.normal(0, 0.85, (598, 2)) * (1.5, 0.8)
        keep = [0]
        for i in range(1, len(q)):
            if np.min(np.hypot(*(q[keep] - q[i]).T)) > 0.42:
                keep.append(i)
        q = q[keep]
        put("pad", "pad", np.stack([q[:, 0], 0.012 + 0.006 * rng.random(len(q)), q[:, 1]], axis=1), rng.uniform(0.34, 0.72, len(q)))
        q = q[rng.random(len(q)) < 0.14]
        put("lotus", "lotus", np.stack([q[:, 0], np.full(len(q), 0.03), q[:, 1]], axis=1), rng.uniform(0.32, 0.5, len(q)))
        for k in range(2):
            c = np.stack([rng.uniform(-AROUND, AROUND, 26), np.full(26, -0.3), rng.uniform(-52, -19, 26)], axis=1)
            size = rng.uniform(0.6, 1.25, 26)
            turn = rng.uniform(0, math.tau, 26)
            put(("tree", k, "leaf"), "needle", c, size, turn=turn)
            put(("tree", k, "trunk"), "bark", c, size, turn=turn)
        self.along = {k: tuple(np.concatenate(v).astype(F32) for v in zip(*rows, strict=True)) for k, rows in self.along.items()}
        self.creeper = [(rng.uniform(0, 22.0, 9), rng.uniform(0.7, 1.3, 9)) for _ in range(2)]
        self.stars = lk._unit(np.stack([rng.uniform(-0.9, 0.9, 700), rng.uniform(0.02, 0.6, 700), np.full(700, -1.0)], axis=1)), rng.random(700) ** 5

    def _shape(self, key):
        if isinstance(key, str):
            return self.plants[key]
        return self.bays[key[1]] if key[0] == "bay" else self.trees[key[1]][key[2]]

    def dress(self, hour: Hour) -> None:
        """Sets what the hour changes on the materials."""
        m = self.mat
        # the arrows of a gate that moves shine in the dark, and are painted a deep blue on marble in full sun
        self.arrow = (*between(lin((0, 62, 150)), lin(COOL, 1.5), float(step(0.4, 0.7, hour.lamps))), 1.0)
        m["water"].base_color, m["stone"].base_color, m["far stone"].base_color = hour.water, hour.stone, tuple(int(v * 0.86) for v in hour.stone)

    # ------------------------------------------------------------------------ drawing
    def scenery(self, r, hour: Hour, gone: float, t: float) -> None:
        """All but the gates and the moth, ``gone`` metres after the start."""
        far = np.array(r.camera.position)
        for (key, mat), (ms, ts) in self.along.items():
            around = AROUND * (2 if key[0] == "tree" else 1)
            m = ms.copy()
            m[:, 0, 3] = (m[:, 0, 3] - gone + around / 2 - 4) % around - around / 2 + 4
            r.draw_instanced(self._shape(key), self.mat[mat], m, ts)
        for k in range(-1, 2):
            r.draw(self.beam, self.mat["stone"], m3.translate(k * 22.0 - gone % 22.0, 0, 0))
        for shape, (x, size) in zip(("ivy0", "ivy1"), self.creeper, strict=True):
            for k in range(2):
                p = np.stack([x + k * 22.0 - gone % 22.0 - 2, np.full(9, BEAM[0] + 0.66), np.full(9, 0.12)], axis=1)
                if shape == "ivy0":
                    r.draw_instanced(self.plants[shape], self.mat["leaf"], lk.turned(p, size, np.zeros(9)))
        for shape, z, long in self.hills:
            for k in range(-1, 2):
                r.draw(shape, self.mat["hill"], m3.translate(k * long - gone % long, 0, z))
        r.draw(self.water, self.mat["water"], m3.translate(0, 0, -190.0))
        if hour.disc:
            to = sun_direction(math.radians(hour.sun[0]), math.radians(hour.sun[1])) * 700.0
            size = 700.0 * math.tan(math.radians(hour.disc))
            c = lin(hour.light[0] if hour.key != "night" else (236, 240, 255), 1.5 if hour.key == "night" else 7.0)
            mat = self.mat["moon"] if hour.key == "night" else self.mat["halo"]
            r.draw(self.card, mat, m3.translate(*(far + to)) @ m3.scale(size, size, 1), tint=(*c, 1.0))
        if hour.stars:
            d, big = self.stars
            glint = (0.5 + 0.5 * np.sin(t * 2.0 + np.arange(len(big)) * 2.4)) * 0.5 + 0.5
            m = np.tile(np.eye(4, dtype=F32), (len(d), 1, 1))
            m[:, 0, 0] = m[:, 1, 1] = 0.55 + 1.5 * big
            m[:, :3, 3] = far + d * 690.0
            k = (0.5 + 5.0 * big) * glint * hour.stars * np.clip(d[:, 1] * 9, 0, 1)
            r.draw_instanced(self.card, self.mat["halo"], m, np.stack([k * 0.85, k * 0.93, k, np.ones(len(k))], axis=1).astype(F32))

    def gate(self, x: float, top: float, bottom: float, moving: bool, kind: int, power: float, z: float = 0.0) -> None:
        """Puts down a column without its middle, for ``draw_all``: ``top`` and ``bottom`` are the heights of the two lamps."""
        colour = COOL if moving else WARM
        glow = (*lin(colour, power), 1.0)
        for y, m in ((bottom, m3.translate(x, bottom, z) @ m3.rotate_y(kind * 1.3)), (top, m3.translate(x, top, z) @ m3.rotate_y(kind * 2.1) @ m3.rotate_z(math.pi))):
            self._add(self.shafts[kind % 3], "stone", m)
            self._add(self.end["stone"], "stone", m)
            self._add(self.end["bronze"], "bronze", m)
            self._add(self.end["glass"], "glass", m, tint=glow)
            self._add(self.card, "halo", m3.translate(x, y, z + 0.6) @ m3.scale(1.5, 0.55, 1), tint=(*lin(colour, 0.13 * power), 1.0))
            if moving:
                self._add(self.marks, "light", m, tint=self.arrow)

    def spark(self, at_, t: float, big: float = 1.0) -> None:
        self._add(self.orb, "light", m3.translate(*at_) @ m3.scale(0.034 * big), tint=(*lin((255, 226, 150), 7.0), 1.0))
        k = (0.20 + 0.03 * math.sin(t * 5 + at_[0])) * big
        self._add(self.card, "halo", m3.translate(*at_) @ m3.scale(k, k, 1), tint=(*lin((255, 196, 100), 0.8), 1.0))

    def _add(self, shape, mat: str, m, tint=(1.0, 1.0, 1.0, 1.0)) -> None:
        self.waiting.setdefault((shape, mat), []).append((m, tint))

    def draw_all(self, r) -> None:
        """Draws the gates and sparks put down for this frame, all that are alike at once."""
        for (shape, mat), rows in self.waiting.items():
            ms, ts = zip(*rows, strict=True)
            r.draw_instanced(shape, self.mat[mat], np.array(ms, F32), np.array(ts, F32))
        self.waiting = {}

    def fly(self, r, at_, pitch: float, beat: float, size: float = 1.5, glow: float = 1.0) -> None:
        """The moth. ``beat``: -1 wings down, 1 wings up. ``glow``: how much of its light is left."""
        lit = (*[0.25 + 0.75 * glow] * 3, 1.0)
        body = m3.translate(*at_) @ m3.rotate_z(pitch) @ m3.rotate_y(-0.50) @ m3.rotate_x(-0.12) @ m3.scale(size)
        for k, mat in (("fur", "fur"), ("core", "core"), ("belly", "belly"), ("eyes", "eye"), ("dark", "dark")):
            r.draw(self.moth[k], self.mat[mat], body, tint=lit)
        up = math.radians(48 + 34 * beat)
        for (front, s), shape in self.wings.items():
            a = up * (1.0 if front else 0.82) + (0.0 if front else -0.06)
            r.draw(shape, self.mat["wing", front], body @ m3.translate(0.03 if front else -0.03, 0.045, s * 0.035) @ m3.rotate_x(-s * a) @ m3.rotate_y(s * (0.10 if front else -0.05)) @ m3.scale(1.25), tint=lit)
        r.draw(self.card, self.mat["halo"], m3.translate(at_[0] - 0.15, at_[1], at_[2] - 0.5) @ m3.scale(1.15, 1.15, 1), tint=(*lin((255, 160, 80), 0.55 * glow), 1.0))


def fx_glow(size: int = 256) -> np.ndarray:
    """A soft round light on black, round at its edge as well."""
    y, x = ((np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1).astype(F32)
    a = np.clip(1 - np.hypot(x, y), 0, 1)
    return rgba(np.ones((size, size, 3), F32), 0.35 * a ** 2 + 0.65 * a ** 6)


def ring_picture(size: int = 256) -> np.ndarray:
    """A ripple seen from above: one bright crest and a fainter one inside it, on black."""
    y, x = ((np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1).astype(F32)
    d = np.hypot(x, y)
    return rgba(np.ones((size, size, 3), F32), np.exp(-((d - 0.86) / 0.045) ** 2) + 0.4 * np.exp(-((d - 0.62) / 0.05) ** 2))

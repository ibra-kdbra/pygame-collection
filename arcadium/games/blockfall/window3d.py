"""The window: how its openings are shaped, the wall they are cut into, the glass in them, and the light that comes through.

Five openings stand side by side. The middle one holds the field, ten settings by twenty, and above it a dial
of coloured glass that only tall screens see whole. In the narrow one to its left waits the stone that is held, in the one to its right the next five. The two outermost
have no glass at all: that is where the hour outside is seen.

The shapes here know nothing of OpenGL; ``Glass`` and ``Light`` put them on the graphics card.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ...engine import mesh
from ...engine.material import Material
from ...engine.painting import colour, mix, rgba, step
from ...engine.procedural import fbm
from . import art3d
from . import logic as L
from .art3d import SIDE, SILL, STONES, TOP
from .stones3d import bands

F32 = np.float32
RIM = 0.05                                           # the frame round the field
GLASS = -0.055                                       # how deep the panes lie
HEAD = 56                                            # points along each half of an arch


# ---------------------------------------------------------------------------- openings
@dataclass(frozen=True)
class Opening:
    x: float
    half: float
    base: float
    spring: float                                    # where its head begins
    rise: float                                      # and how high that is
    head: str


def _head(kind: str, high: float) -> np.ndarray:
    """The right half of an arch, from (1, 0) up to (0, 1): ``high`` is how high it is for a width of 1 to either side."""
    t = np.linspace(0, 1, HEAD)
    if kind == "flat":                               # hardly an arch: its corners are round, and the rest is nearly level
        turn = t * math.pi / 2
        return np.stack([np.cos(turn) ** 0.36, np.sin(turn) ** 0.50], axis=1)
    if kind == "wide":                               # a basket's handle
        turn = t * math.pi / 2
        return np.stack([np.cos(turn) ** 0.72, np.sin(turn) ** 0.80], axis=1)
    if kind == "round":
        return np.stack([np.cos(t * math.pi / 2), np.sin(t * math.pi / 2)], axis=1)
    if kind == "broken":                             # ice doesn't break in curves
        knots = np.array([(1.0, 0.0), (1.0, 0.50), (0.94, 0.58), (0.96, 0.76), (0.83, 0.80), (0.74, 0.98), (0.50, 0.87), (0.33, 1.0), (0.14, 0.90), (0.0, 0.94)])
        k = np.linspace(0, len(knots) - 1, HEAD)
        return np.stack([np.interp(k, range(len(knots)), knots[:, i]) for i in (0, 1)], axis=1)
    if kind in ("canted", "square"):                 # straight lines: with its corners cut off, or without
        knots = np.array([(1.0, 0.0), (1.0, 0.36), (0.52, 1.0), (0.0, 1.0)] if kind == "canted" else [(1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
        run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(knots, axis=0), axis=1))])
        near = np.linspace(0, run[-1], HEAD)
        for corner in run[1:-1]:                     # (a point at every corner, and no two at one place)
            near[np.argmin(np.abs(near - corner))] = corner
        return np.stack([np.interp(near, run, knots[:, i]) for i in (0, 1)], axis=1)
    raise ValueError(kind)


def right_side(o: Opening) -> np.ndarray:
    """Its right half from the sill to the top (N x 2)."""
    head = _head(o.head, o.rise / o.half) * (o.half, o.rise)
    side = np.stack([np.full(2, o.half), (o.base, o.spring)], axis=1)[:1]
    return np.concatenate([side, head + (0.0, o.spring)])


def loop(o: Opening, grow: float = 0.0) -> np.ndarray:
    """All round it, counter-clockwise seen from the hall, ``grow`` metres further out than the opening itself."""
    right = right_side(o)
    left = right[-2::-1] * (-1, 1)
    p = np.concatenate([right, left])
    if grow:
        q = np.roll(p, -1, 0) - p
        size = np.linalg.norm(q, axis=1, keepdims=True)
        # a point that coincides with the next takes that one's direction
        for i in np.nonzero(size[:, 0] < 1e-9)[0][::-1]:
            q[i], size[i] = q[(i + 1) % len(q)], size[(i + 1) % len(q)]
        q = q / np.maximum(size, 1e-9)
        out = np.stack([q[:, 1], -q[:, 0]], axis=1)
        before = np.roll(out, 1, 0)
        mid = out + before
        p = p + mid / np.maximum(1 + (out * before).sum(1, keepdims=True), 0.6) * grow
    return p + (o.x, 0.0)


def _sides(line: np.ndarray):
    """A closed line as two chains from its lowest point to its highest: (left, right), each with rising y."""
    top = int(np.argmax(line[:, 1]))
    right, left = line[:top + 1], np.concatenate([line[top:], line[:1]])[::-1]
    out = []
    for chain in (left, right):
        y = np.maximum.accumulate(chain[:, 1])
        out.append((y + np.arange(len(y)) * 1e-9, chain[:, 0]))
    return out


def _across(chain, ys) -> list:
    """Where a chain is at each of these heights. (All of them in one go: a wall has more than two thousand.)"""
    return np.interp(ys, *chain).tolist()


def pierced(lines, x0: float, x1: float, y0: float, y1: float, z: float = 0.0) -> mesh.MeshData:
    """A flat wall with holes in it: ``lines`` are the holes' outlines, from left to right, none wider at one height than one stretch."""
    chains = [_sides(np.asarray(p, np.float64)) for p in lines]
    ys = np.concatenate([[y0, y1], *(c[0] for pair in chains for c in pair)])
    ys = np.unique(np.round(np.clip(ys, y0, y1), 5))
    los, his, quads = ys[:-1] + 4e-6, ys[1:] - 4e-6, []
    holes = [(float(left[0][0]), float(left[0][-1]), *(list(zip(_across(side, los), _across(side, his), strict=True)) for side in (left, right))) for left, right in chains]
    for i, (a, b) in enumerate(zip(ys[:-1].tolist(), ys[1:].tolist(), strict=True)):
        if b - a < 2e-5:
            continue
        spans, at = [], (x0, x0)
        lo, hi = a + 4e-6, b - 4e-6
        for low, high, left, right in holes:
            if hi <= low or lo >= high or (a + b) / 2 < low or (a + b) / 2 > high:
                continue
            spans.append((at, left[i]))
            at = right[i]
        spans.append((at, (x1, x1)))
        for p, q in spans:                           # (where two holes meet there is no wall between them)
            q = max(p[0], q[0]), max(p[1], q[1])
            if q[0] - p[0] + q[1] - p[1] > 1e-6:
                quads.append(((p[0], a), (q[0], a), (q[1], b), (p[1], b)))
    return _flat(quads, z)


def filled(line, z: float = 0.0) -> mesh.MeshData:
    """The pane that closes an opening."""
    (ly, lx), (ry, rx) = _sides(np.asarray(line, np.float64))
    ys = np.unique(np.round(np.concatenate([ly, ry]), 5))
    lo, hi = ys[:-1] + 4e-6, ys[1:] - 4e-6
    corners = [np.stack([np.interp(at, *side), y], axis=1) for at, side, y in ((lo, (ly, lx), ys[:-1]), (lo, (ry, rx), ys[:-1]), (hi, (ry, rx), ys[1:]), (hi, (ly, lx), ys[1:]))]
    return _flat(np.stack(corners, axis=1), z)


def _flat(quads, z: float) -> mesh.MeshData:
    q = np.asarray(quads, F32).reshape(-1, 4, 2)
    n = len(q)
    p = np.concatenate([q.reshape(-1, 2), np.full((n * 4, 1), z, F32)], axis=1)
    i = np.arange(n)[:, None] * 4 + np.array([[0, 1, 2, 0, 2, 3]])
    tangent = np.repeat(np.float32([[1, 0, 0, 1]]), n * 4, 0)
    return mesh.MeshData(p, np.repeat(np.float32([[0, 0, 1]]), n * 4, 0), p[:, :2] * (1, -1), i.reshape(-1), tangent)


def head_at(o: Opening, x: float) -> float:
    """How high it is, so far from its middle."""
    side = right_side(o)[2:][::-1]
    return float(np.interp(x, side[:, 0], side[:, 1]))


def reveal(o: Opening, profile, crisp: float = 0.80) -> mesh.MeshData:
    """What lines an opening from the wall's face to its outside: ``profile`` is (how far out, z) from the face inwards."""
    lines = []
    for grow, z in profile:
        xy = loop(o, max(grow, 0.0))
        lines.append(np.concatenate([xy, np.full((len(xy), 1), z)], axis=1))
    return bands(lines, crisp)


def openings(look: art3d.Look) -> dict:
    """The five openings of a hall's window."""
    main = look.head if look.head == "broken" else "round"                # (the dial above the field wants a round one)
    return {
        "field": Opening(0.0, SIDE + RIM, SILL - RIM, TOP + 0.30, 1.40, main),
        "held": Opening(-art3d.LANCET, art3d.LANCET_HALF, SILL - RIM, 4.95, 0.72, look.head),
        "next": Opening(art3d.LANCET, art3d.LANCET_HALF, SILL - RIM, 4.95, 0.72, look.head),
        "left": Opening(-art3d.CLEAR, art3d.CLEAR_HALF, SILL - RIM, 3.95, 1.30, look.head),
        "right": Opening(art3d.CLEAR, art3d.CLEAR_HALF, SILL - RIM, 3.95, 1.30, look.head),
    }


# (how far out, z), from the wall's face to its outside
MOULD = ((0.105, art3d.FACE - 0.01), (0.105, art3d.FACE + 0.028), (0.088, art3d.FACE + 0.040), (0.066, art3d.FACE + 0.030), (0.056, art3d.FACE - 0.012),
         (0.040, art3d.FACE - 0.022), (0.030, 0.045), (0.012, 0.030), (0.0, 0.004), (0.0, GLASS), (0.0, art3d.BACK))
PLAIN = ((0.10, art3d.FACE - 0.01), (0.10, art3d.FACE + 0.02), (0.09, art3d.FACE + 0.03), (0.02, art3d.FACE + 0.03), (0.0, art3d.FACE + 0.01), (0.0, art3d.BACK))


def frame() -> mesh.MeshData:
    """The metal round the field. Its inner edge is the rules' own: nothing of a cell is hidden."""
    out = []
    for grow, z in ((RIM, GLASS), (RIM, 0.030), (RIM - 0.010, 0.046), (0.016, 0.046), (0.006, 0.034), (0.0, 0.034), (0.0, GLASS)):
        a, b0, b1 = SIDE + grow, SILL - grow, TOP + grow
        out.append(np.array([(a, b0, z), (a, b1, z), (-a, b1, z), (-a, b0, z)]))
    return bands(out)


# ---------------------------------------------------------------------------- pictures in the glass
def field_picture(look: art3d.Look, cell: int = 56) -> dict:
    """The dark glass of the field: hand-made, so that no two panes are quite alike, with thin lead between them and a stud wherever
    four settings meet."""
    w, h = L.COLS * cell, L.VISIBLE * cell
    x, y = np.arange(w, dtype=F32)[None] + 0.5, np.arange(h, dtype=F32)[:, None] + 0.5
    fx, fy = np.abs((x / cell) % 1.0 - 0.5), np.abs((y / cell) % 1.0 - 0.5)
    rng = np.random.default_rng(look.vista + 40)
    tone = rng.uniform(0.78, 1.22, (L.VISIBLE, L.COLS)).astype(F32).repeat(cell, 0).repeat(cell, 1)
    streak = fbm(w, w, 6, 4, 0.5, 3 + look.vista)
    streak = np.concatenate([streak, streak])[:h]
    k = np.maximum(fx, fy)
    lead = step(0.482, 0.490, k)
    # studs, eight-sided
    cx, cy = 0.5 - fx, 0.5 - fy
    stud = step(0.085, 0.065, np.maximum(np.maximum(cx, cy), (cx + cy) * 0.72))
    checks = ((np.floor(x / cell) + np.floor(y / cell)) % 2).astype(F32)
    glass = colour(look.smoke)[None, None] * (tone * (0.80 + 0.36 * streak) * (0.90 + 0.18 * checks) * (1.0 - 0.30 * step(0.30, 0.50, k)))[..., None]
    rgb = mix(glass, colour(look.metal) * 0.30, lead)
    rgb = mix(rgb, colour(look.metal) * 0.62, stud)
    held = np.maximum(lead, stud)
    mr = np.zeros((h, w, 3), F32)
    mr[..., 1], mr[..., 2] = 0.34 + 0.10 * streak - 0.02 * held, held
    up = np.pad(np.clip(lead * 0.6 + stud, 0, 1) + 0.12 * streak, 1, mode="edge")
    from ...engine.textures import normal_map_from_height
    return {"colour": rgba(rgb, 0.945 + 0.055 * held), "surface": rgba(mr), "normal": normal_map_from_height(up, 1.6)[1:-1, 1:-1]}


def lattice_picture(look: art3d.Look, px: int = 512, span: float = 1.0) -> dict:
    """The side lights' glass, a square metre of it: small panes in a net of lead that is another in every hall."""
    a = (np.arange(px, dtype=F32) + 0.5) / px
    x, y = a[None, :], a[:, None]
    u, v = x * 5, y * 5
    if look.head == "wide":                          # waves
        far = np.abs((v * 1.2 + 0.20 * np.sin(u * math.tau * 0.6)) % 1.0 - 0.5) / 1.2
    elif look.head == "round":                       # rows of upright panes
        fx, fy = np.abs((u + 0.5 * (np.floor(v / 1.25) % 2)) % 1.0 - 0.5), np.abs((v / 1.25) % 1.0 - 0.5)
        far = np.minimum(0.5 - fx, (0.5 - fy) * 1.25)
    elif look.head == "canted":                      # roundels
        far = np.abs(np.hypot(u % 1.0 - 0.5, v % 1.0 - 0.5) - 0.44)
    elif look.head == "square":                      # tall panes side by side
        far = np.minimum(0.5 - np.abs(u % 1.0 - 0.5), (0.5 - np.abs((v / 2.5) % 1.0 - 0.5)) * 2.5)
    elif look.head == "broken":                      # cracks
        n = fbm(px, px, 5, 3, 0.5, 9)
        far = np.minimum(np.abs(n - 0.5), np.abs(fbm(px, px, 4, 3, 0.5, 12) - 0.5)) * 2.4
    else:                                            # diamonds
        far = np.minimum(np.abs((u + v) % 1.0 - 0.5), np.abs((u - v) % 1.0 - 0.5)) * 0.7071
    lead = step(0.034, 0.022, far)
    streak = fbm(px, px, 8, 4, 0.5, 21)
    rgb = colour(look.smoke)[None, None] * (0.85 + 0.55 * streak)[..., None]
    rgb = mix(rgb, colour(look.metal) * 0.16, lead)
    mr = np.zeros((px, px, 3), F32)
    mr[..., 1], mr[..., 2] = 0.30 + 0.16 * streak, lead
    from ...engine.textures import normal_map_from_height
    up = np.pad(lead * 0.8 + 0.25 * streak, 1, mode="wrap")
    return {"colour": rgba(rgb, 0.94 + 0.06 * lead), "surface": rgba(mr), "normal": normal_map_from_height(up, 2.2)[1:-1, 1:-1], "span": span}


DIAL = TOP + 0.90                                    # the middle of the dial above the field, and how wide its picture is
WIDE = 2.7
HOURS = "JIOLZTSJIOLZ"                               # the stones that its twelve hours have their colours from, beginning at twelve


def dial_picture(look: art3d.Look, px: int = 512) -> np.ndarray:
    """The window above the field: a clock of coloured glass, 1.56 m across, whose hands stand at the hour that this hall looks out
    on. Linear colours of the light that comes through; the lead and the hands are black."""
    a = ((np.arange(px, dtype=F32) + 0.5) / px - 0.5) * WIDE
    x, y = a[None, :], -a[:, None]
    r, t = np.hypot(x, y), np.arctan2(x, y) / math.tau % 1.0              # (once round, clockwise from twelve)
    glow = np.stack([colour(STONES[k].light) ** 2.2 for k in HOURS])
    over, half, low = (np.float32(art3d.lin(c)) for c in look.sky[:3])
    hour = np.floor(t * 12 + 0.5).astype(int) % 12
    to_hour, to_minute = np.abs((t * 12 + 0.5) % 1.0 - 0.5) / 12, np.abs((t * 60 + 0.5) % 1.0 - 0.5) / 60
    along = r * math.tau                                                   # (metres to a whole turn, this far out)

    def bar(turn: float, back: float, long: float, wide: float):
        """How far a point is outside of a hand, in metres."""
        dx, dy = math.sin(turn * math.tau), math.cos(turn * math.tau)
        on, off = x * dx + y * dy, np.abs(x * dy - y * dx)
        return np.maximum(off - wide * (1.0 - 0.55 * np.clip(on / long, 0, 1)), np.maximum(on - long, -back - on))

    out = np.empty((px, px, 3), F32)
    out[:] = half * 0.9                                                    # small upright panes all round it
    out[r < 0.78] = over * 1.2
    ring = (r > 0.30) & (r < 0.66)
    out = np.where(ring[..., None], glow[hour] * (0.70 + 0.55 * np.clip(r / 0.66, 0, 1))[..., None], out)
    out = np.where((r < 0.30)[..., None], low * 1.25, out)
    white = np.float32((1.0, 0.95, 0.84)) * 1.5
    mark = np.maximum(step(0.012, 0.007, to_minute * along) * (np.abs(r - 0.72) < 0.026), step(0.026, 0.020, to_hour * along) * (np.abs(r - 0.72) < 0.042))
    out = mix(out, white, mark)
    lead = step(0.017, 0.009, np.minimum(np.minimum(np.abs(r - 0.30), np.abs(r - 0.66)), np.abs(r - 0.78)))
    lead = np.maximum(lead, step(0.014, 0.007, (1 / 24 - to_hour) * along) * ring)
    panes = np.minimum(0.5 - np.abs((x / 0.22) % 1.0 - 0.5), (0.5 - np.abs((y / 0.36) % 1.0 - 0.5)) * 0.36 / 0.22) * 0.22
    lead = np.maximum(lead, step(0.011, 0.006, panes) * (r > 0.78))
    hours, minutes = look.clock
    for turn, back, long, wide in (((hours % 12 + minutes / 60) / 12, 0.10, 0.50, 0.034), (minutes / 60, 0.14, 0.69, 0.024)):
        lead = np.maximum(lead, step(0.004, -0.004, bar(turn, back, long, wide)))
    lead = np.maximum(lead, step(0.052, 0.044, r))
    streak = fbm(px, px, 10, 4, 0.5, 5)
    return out * ((1 - lead) * (0.55 + 0.75 * streak))[..., None]


# ---------------------------------------------------------------------------- the light that comes through
PER = 32                                             # pixels to a metre: eight for every cell
ACROSS, TALL = 5.0, 7.5                              # how far to either side of the middle, and how high, the picture goes
LOW = SILL - 20 / PER


class Light:
    """What the window does to the light: every stone colours it, the smoked glass holds nearly all of it back, and the outermost
    openings let it through as it is. ``renderer.stain`` shows it on the floor, the walls and in the air. Made on any thread: it
    needs the graphics card from the first ``show`` on."""

    def __init__(self, ctx, look: art3d.Look):
        self.ctx = ctx
        self.size = _w, h = int(ACROSS * 2 * PER), int(TALL * PER)
        self.base = self._base(look)
        self.tile = {k: self._tile(k) for k in STONES}
        self.col0, self.row0 = int(round((ACROSS - SIDE) * PER)), int(round(h - (TOP - LOW) * PER))
        self._shown = self._stain = None

    @property
    def stain(self):
        from ...engine.stain import Stain

        if self._stain is None:
            self._stain = Stain(self.ctx, self.size, corner=(-ACROSS, LOW, 0.0), right=(ACROSS * 2, 0.0, 0.0), up=(0.0, TALL, 0.0))
            self._stain.write(self.base)
        return self._stain

    def _base(self, look) -> np.ndarray:
        w, h = self.size
        out = np.full((h, w, 3), 0.5, F32)
        x = (np.arange(w) + 0.5) / PER - ACROSS
        y = LOW + TALL - (np.arange(h) + 0.5) / PER
        smoke = colour(look.smoke) ** 2.2
        out[:, np.abs(x) < SIDE + 0.12] = smoke * 1.5
        side = np.abs(np.abs(x) - art3d.LANCET) < art3d.LANCET_HALF + 0.08
        out[:, side] = smoke * 3 + 0.02
        dial = dial_picture(look, int(WIDE * PER))
        top = int(round(h - (DIAL + WIDE / 2 - LOW) * PER))
        left = int(round((ACROSS - WIDE / 2) * PER))
        for j in range(dial.shape[0]):
            row = top + j
            if 0 <= row < h and y[row] > TOP + 0.10:
                out[row, left:left + dial.shape[1]] = dial[j] * 0.8
        return out

    @staticmethod
    def _tile(kind: str, px: int = PER // 4) -> np.ndarray:
        a = np.abs((np.arange(px) + 0.5) / px * 2 - 1)
        far = np.maximum(a[None], a[:, None])
        body = colour(STONES[kind].light) ** 2.2
        k = step(1.02, 0.80, far)[..., None]
        return (body * k * 3.4 + body.mean() * 0.12 * k).astype(F32)

    def show(self, cells: dict, bright: dict | None = None) -> None:
        """``cells``: (column, visible row from the top) -> kind. ``bright``: how much more than usual comes through a row (a full
        one lets everything go)."""
        key = (tuple(sorted(cells.items())), tuple(sorted((bright or {}).items())))
        if key == self._shown:
            return
        self._shown = key
        out = self.base.copy()
        px = PER // 4
        for (c, r), kind in cells.items():
            if 0 <= r < L.VISIBLE and 0 <= c < L.COLS:
                y, x = self.row0 + r * px, self.col0 + c * px
                k = (bright or {}).get(r, 0.0)
                out[y:y + px, x:x + px] = self.tile[kind] * (1 + k) + k * 0.8
        self.stain.write(out)

    def release(self) -> None:
        if self._stain is not None:
            self._stain.release()
            self._stain = self._shown = None


class Glass:
    """The panes, on the graphics card."""

    def __init__(self, ctx, look: art3d.Look, line=None):
        from ...engine.textures import Later

        self.look = look
        o = line or openings(look)
        f = field_picture(look)
        self.pictures = []

        def tex(picture, **kw):
            self.pictures.append(Later(ctx, picture, **{"bleed": False, **kw}))
            return self.pictures[-1]

        lit = art3d.lin(look.sky[1])
        self.field_mat = Material("the field's glass", alpha_mode="blend", metallic=1.0, roughness=1.0, base_color_tex=tex(f["colour"]),
                                  metal_rough_tex=tex(f["surface"], srgb=False), normal_tex=tex(f["normal"], srgb=False), normal_scale=0.6, casts_shadow=False)
        g = lattice_picture(look)
        self.side_mat = Material("the side lights' glass", alpha_mode="blend", metallic=1.0, roughness=1.0, base_color_tex=tex(g["colour"], repeat=True),
                                 metal_rough_tex=tex(g["surface"], srgb=False, repeat=True), normal_tex=tex(g["normal"], srgb=False, repeat=True),
                                 normal_scale=0.6, casts_shadow=False)
        dial = np.clip(dial_picture(look, 768), 0, None)
        top = float(max(dial.max(), 1e-3))
        self.dial_mat = Material("the dial", base_color=(8, 8, 10), roughness=0.22, emissive=(255, 255, 255), emissive_strength=top * look.bright * 0.42,
                                 emissive_tex=tex(rgba((dial / top) ** (1 / 2.2))), casts_shadow=False)
        self.lit = lit
        quad = mesh.MeshData([(-SIDE, SILL, GLASS), (SIDE, SILL, GLASS), (SIDE, TOP, GLASS), (-SIDE, TOP, GLASS)], np.repeat(np.float32([[0, 0, 1]]), 4, 0),
                             [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3])
        self.field = mesh.Mesh(ctx, quad)
        self.side = mesh.Mesh(ctx, mesh.merge([filled(loop(o[k]), GLASS) for k in ("held", "next")]))
        head = o["field"]
        above = filled(_above(loop(head), TOP + RIM), GLASS)
        p = above.positions
        uv = np.stack([p[:, 0] / WIDE + 0.5, 0.5 - (p[:, 1] - DIAL) / WIDE], axis=1)
        self.dial = mesh.Mesh(ctx, mesh.MeshData(p, above.normals, uv, above.indices))

    def draw(self, r) -> None:
        r.draw(self.field, self.field_mat)
        r.draw(self.side, self.side_mat)
        r.draw(self.dial, self.dial_mat)

    def release(self) -> None:
        for m in (self.field, self.side, self.dial):
            m.release()
        for t in self.pictures:
            if t.uploaded:
                t.release()


def _above(line: np.ndarray, y: float) -> np.ndarray:
    """What of a closed line lies above ``y``."""
    out = []
    for a, b in zip(line, np.roll(line, -1, 0), strict=True):
        if a[1] >= y:
            out.append(a)
        if (a[1] - y) * (b[1] - y) < 0:
            out.append(a + (b - a) * (y - a[1]) / (b[1] - a[1]))
    out = np.array(out)
    # begin at the lower right corner, as every line here does
    low = np.nonzero(out[:, 1] < y + 1e-6)[0]
    first = low[np.argmax(out[low, 0])]
    return np.roll(out, -first, 0)

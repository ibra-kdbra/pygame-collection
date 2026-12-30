"""The window: how its openings are shaped, the wall they are cut into, the glass in them, and the light that comes through.

Five openings stand side by side. The middle one holds the field, ten settings by twenty, and a rose above it that only tall
screens see. In the narrow one to its left waits the stone that is held, in the one to its right the next five. The two outermost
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
    foils: int = 0                                   # cusps along the inside of its head


def _head(kind: str, high: float) -> np.ndarray:
    """The right half of an arch, from (1, 0) up to (0, 1): ``high`` is how high it is for a width of 1 to either side."""
    t = np.linspace(0, 1, HEAD)
    if kind == "pointed" or kind == "foiled":
        a = max(high * high - 1.0, 0.0) / 2
        turn = t * (math.acos(a / (1 + a)) if a > 0 else math.pi / 2)
        return np.stack([np.cos(turn) * (1 + a) - a, np.sin(turn) * (1 + a) / math.sqrt((1 + a) ** 2 - a * a)], axis=1)
    if kind == "round":
        return np.stack([np.cos(t * math.pi / 2), np.sin(t * math.pi / 2)], axis=1)
    if kind == "broken":                             # ice doesn't break in curves
        knots = np.array([(1.0, 0.0), (0.97, 0.14), (0.84, 0.30), (0.80, 0.46), (0.60, 0.60), (0.52, 0.76), (0.27, 0.86), (0.16, 0.97), (0.0, 1.0)])
        k = np.linspace(0, len(knots) - 1, HEAD)
        return np.stack([np.interp(k, range(len(knots)), knots[:, i]) for i in (0, 1)], axis=1)
    if kind == "stepped":
        steps = 4
        knots = [(1.0, 0.0)]
        for i in range(steps):
            y = (i + 1) / steps
            knots += [(1 - i / steps * 0.92, y), (1 - (i + 1) / steps * 0.92 if i < steps - 1 else 0.0, y)]
        knots = np.array(knots)
        run = np.concatenate([[0], np.cumsum(np.abs(np.diff(knots, axis=0)).sum(1))])
        near = np.unique(np.concatenate([np.linspace(0, run[-1], HEAD - len(run) + 2), run]))
        near = np.sort(np.concatenate([near, np.linspace(0.01, 0.02, HEAD - len(near))])) if len(near) < HEAD else near[:HEAD]
        return np.stack([np.interp(near, run, knots[:, i]) for i in (0, 1)], axis=1)
    if kind == "battered":                           # a lintel, on sides that lean in
        return np.stack([1 - t * t, np.minimum(t * 8, 1.0)], axis=1)
    raise ValueError(kind)


def right_side(o: Opening, inside: bool = False) -> np.ndarray:
    """Its right half from the sill to the top (N x 2). ``inside``: with its cusps."""
    head = _head(o.head, o.rise / o.half) * (o.half, o.rise)
    if inside and o.foils:
        s = np.linspace(0, 1, HEAD)
        d = np.gradient(head, axis=0)
        n = np.stack([-d[:, 1], d[:, 0]], axis=1) / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)       # (inwards)
        lobes = np.abs(np.sin((s * (o.foils / 2) + (0.5 if o.foils % 2 else 0.0)) * math.pi)) ** 0.7
        head = head + n * ((1 - lobes) * o.half * 0.17 * step(0.0, 0.05, s))[:, None]
        head[:, 0] = np.maximum(head[:, 0], 0.0)
        head[-1, 0] = 0.0
    side = np.stack([np.full(2, o.half), (o.base, o.spring)], axis=1)[:1]
    line = np.concatenate([side, head + (0.0, o.spring)])
    if o.head == "battered":
        y = line[:, 1]
        line[:, 0] *= 1.10 - 0.22 * (y - o.base) / (o.spring + o.rise - o.base)
    return line


def loop(o: Opening, grow: float = 0.0, inside: bool = False) -> np.ndarray:
    """All round it, counter-clockwise seen from the hall, ``grow`` metres further out than the opening itself."""
    right = right_side(o, inside)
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


def pierced(lines, x0: float, x1: float, y0: float, y1: float, z: float = 0.0) -> mesh.MeshData:
    """A flat wall with holes in it: ``lines`` are the holes' outlines, from left to right, none wider at one height than one stretch."""
    chains = [_sides(np.asarray(p, np.float64)) for p in lines]
    ys = np.concatenate([[y0, y1], *(c[0] for pair in chains for c in pair)])
    ys = np.unique(np.round(np.clip(ys, y0, y1), 5))
    quads = []
    for a, b in zip(ys[:-1], ys[1:], strict=True):
        if b - a < 2e-5:
            continue
        spans, at = [], (x0, x0)
        lo, hi = a + 4e-6, b - 4e-6
        for (ly, lx), (ry, rx) in chains:
            if hi <= ly[0] or lo >= ly[-1] or (a + b) / 2 < ly[0] or (a + b) / 2 > ly[-1]:
                continue
            spans.append((at, (float(np.interp(lo, ly, lx)), float(np.interp(hi, ly, lx)))))
            at = (float(np.interp(lo, ry, rx)), float(np.interp(hi, ry, rx)))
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
    quads = []
    for a, b in zip(ys[:-1], ys[1:], strict=True):
        lo, hi = a + 4e-6, b - 4e-6
        quads.append(((np.interp(lo, ly, lx), a), (np.interp(lo, ry, rx), a), (np.interp(hi, ry, rx), b), (np.interp(hi, ly, lx), b)))
    return _flat(quads, z)


def _flat(quads, z: float) -> mesh.MeshData:
    q = np.asarray(quads, F32).reshape(-1, 4, 2)
    n = len(q)
    p = np.concatenate([q.reshape(-1, 2), np.full((n * 4, 1), z, F32)], axis=1)
    i = np.arange(n)[:, None] * 4 + np.array([[0, 1, 2, 0, 2, 3]])
    tangent = np.repeat(np.float32([[1, 0, 0, 1]]), n * 4, 0)
    return mesh.MeshData(p, np.repeat(np.float32([[0, 0, 1]]), n * 4, 0), p[:, :2] * (1, -1), i.reshape(-1), tangent)


def reveal(o: Opening, profile, crisp: float = 0.80) -> mesh.MeshData:
    """What lines an opening from the wall's face to its outside: ``profile`` is (how far out, z) from the face inwards. The last
    points of it follow the cusps."""
    lines = []
    for grow, z in profile:
        xy = loop(o, max(grow, 0.0), inside=grow <= 0.0)
        lines.append(np.concatenate([xy, np.full((len(xy), 1), z)], axis=1))
    return bands(lines, crisp)


def openings(look: art3d.Look) -> dict:
    """The five openings of a hall's window."""
    foils = {"pointed": 6, "foiled": 10}.get(look.head, 0)
    main = "round" if look.head in ("battered", "stepped") else look.head
    return {
        "field": Opening(0.0, SIDE + RIM, SILL - RIM, TOP + 0.30, 1.40, main),
        "held": Opening(-art3d.LANCET, art3d.LANCET_HALF, SILL - RIM, 4.95, 0.72, look.head, foils),
        "next": Opening(art3d.LANCET, art3d.LANCET_HALF, SILL - RIM, 4.95, 0.72, look.head, foils),
        "left": Opening(-art3d.CLEAR, art3d.CLEAR_HALF, SILL - RIM, 3.95, 1.30, look.head, foils),
        "right": Opening(art3d.CLEAR, art3d.CLEAR_HALF, SILL - RIM, 3.95, 1.30, look.head, foils),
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
    if look.head == "foiled":                        # stars and crosses
        fx, fy = np.abs(u % 1.0 - 0.5), np.abs(v % 1.0 - 0.5)
        far = np.abs(np.minimum(np.maximum(fx, fy), (fx + fy) * 0.7071) - 0.345)
    elif look.head == "round":                       # rows of upright panes
        fx, fy = np.abs((u + 0.5 * (np.floor(v / 1.25) % 2)) % 1.0 - 0.5), np.abs((v / 1.25) % 1.0 - 0.5)
        far = np.minimum(0.5 - fx, (0.5 - fy) * 1.25)
    elif look.head == "stepped":                     # circles that overlap
        far = np.minimum(np.abs(np.hypot(u % 1.0 - 0.5, v % 1.0 - 0.5) - 0.5),
                         np.abs(np.hypot((u + 0.5) % 1.0 - 0.5, (v + 0.5) % 1.0 - 0.5) - 0.5))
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


def rose_picture(look: art3d.Look, px: int = 512) -> np.ndarray:
    """The window above the field, 2.7 m wide and as high: a wheel of twelve petals in all the stones' colours, the hall's own hour
    in the middle of it. Linear colours of the light that comes through; the lead is black."""
    a = ((np.arange(px, dtype=F32) + 0.5) / px * 2 - 1) * 1.35
    x, y = a[None, :], -a[:, None]
    r, t = np.hypot(x, y), np.arctan2(y, x)
    kinds = tuple(STONES)
    light = np.stack([colour(STONES[k].light) ** 2.2 for k in kinds])
    sky = [np.float32(art3d.lin(c)) for c in look.sky]
    out = np.empty((px, px, 3), F32)
    out[:] = sky[0] * 1.1
    lead = np.zeros((px, px), F32)

    def pane(inside, tint):
        """``inside``: how far a point is inside of it, in metres."""
        out[:] = np.where((inside > 0)[..., None], tint, out)
        np.maximum(lead, step(0.020, 0.011, np.abs(inside)), out=lead)

    n = 12
    turn = (t / math.tau * n) % 1.0 - 0.5
    which = np.floor(t / math.tau * n).astype(int) % n
    order = np.array([0, 5, 2, 4, 6, 1, 3, 5, 0, 2, 4, 6])
    pane(0.80 - r, sky[1][None, None] * 1.1)
    wide = np.abs(turn) * math.tau / n
    petal = np.minimum(np.minimum((r - 0.27), (0.74 - r)), 0.105 * np.maximum(np.sin(np.clip((r - 0.25) / 0.51, 0, 1) * math.pi), 0) ** 0.7 + 0.012 - wide * r)
    pane(petal, light[order[which]] * (0.75 + 0.7 * np.clip(r / 0.74, 0, 1))[..., None])
    mid = 0.90
    ring = np.hypot(r * np.cos(turn * math.tau / n) - mid, r * np.sin(turn * math.tau / n))
    pane(1.02 - r + 0 * t, np.where((r > 0.80)[..., None], sky[0] * 1.5, out))
    pane(0.085 - ring, light[order[(which + 5) % n]] * 1.3)
    pane(0.235 - r, sky[2][None, None] * 1.5)
    pane(0.12 - np.abs(np.hypot(x, y)) + 0.035 * np.cos(t * 8), np.float32((1.0, 0.72, 0.30)) * 1.6)
    np.maximum(lead, step(0.018, 0.010, np.abs(r - 0.80)), out=lead)
    # outside of the wheel: small diamonds
    far = np.minimum(np.abs((x * 3 + y * 3) % 1.0 - 0.5), np.abs((x * 3 - y * 3) % 1.0 - 0.5)) * 0.7071 / 3
    np.maximum(lead, step(0.012, 0.007, far) * (r > 1.02), out=lead)
    streak = fbm(px, px, 10, 4, 0.5, 5)
    return out * ((1 - lead) * (0.55 + 0.75 * streak))[..., None]


# ---------------------------------------------------------------------------- the light that comes through
PER = 32                                             # pixels to a metre: eight for every cell
ACROSS, TALL = 5.0, 7.5                              # how far to either side of the middle, and how high, the picture goes
LOW = SILL - 20 / PER


class Light:
    """What the window does to the light: every stone colours it, the smoked glass holds nearly all of it back, and the outermost
    openings let it through as it is. ``renderer.stain`` shows it on the floor, the walls and in the air."""

    def __init__(self, ctx, look: art3d.Look):
        from ...engine.stain import Stain

        self.size = w, h = int(ACROSS * 2 * PER), int(TALL * PER)
        self.stain = Stain(ctx, self.size, corner=(-ACROSS, LOW, 0.0), right=(ACROSS * 2, 0.0, 0.0), up=(0.0, TALL, 0.0))
        self.base = self._base(look)
        self.tile = {k: self._tile(k) for k in STONES}
        self.col0, self.row0 = int(round((ACROSS - SIDE) * PER)), int(round(h - (TOP - LOW) * PER))
        self._shown = None
        self.show({})

    def _base(self, look) -> np.ndarray:
        w, h = self.size
        out = np.full((h, w, 3), 0.5, F32)
        x = (np.arange(w) + 0.5) / PER - ACROSS
        y = LOW + TALL - (np.arange(h) + 0.5) / PER
        smoke = colour(look.smoke) ** 2.2
        out[:, np.abs(x) < SIDE + 0.12] = smoke * 1.5
        side = np.abs(np.abs(x) - art3d.LANCET) < art3d.LANCET_HALF + 0.08
        out[:, side] = smoke * 3 + 0.02
        rose = rose_picture(look, int(2.7 * PER))
        top = int(round(h - (TOP + 0.80 + 1.35 - LOW) * PER))
        left = int(round((ACROSS - 1.35) * PER))
        for j in range(rose.shape[0]):
            row = top + j
            if 0 <= row < h and y[row] > TOP + 0.10:
                out[row, left:left + rose.shape[1]] = rose[j] * 0.8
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
        self.stain.release()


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
        rose = np.clip(rose_picture(look), 0, None)
        top = float(max(rose.max(), 1e-3))
        self.rose_mat = Material("the rose", base_color=(8, 8, 10), roughness=0.22, emissive=(255, 255, 255), emissive_strength=top * look.bright * 0.42,
                                 emissive_tex=tex(rgba((rose / top) ** (1 / 2.2))), casts_shadow=False)
        self.lit = lit
        quad = mesh.MeshData([(-SIDE, SILL, GLASS), (SIDE, SILL, GLASS), (SIDE, TOP, GLASS), (-SIDE, TOP, GLASS)], np.repeat(np.float32([[0, 0, 1]]), 4, 0),
                             [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3])
        self.field = mesh.Mesh(ctx, quad)
        self.side = mesh.Mesh(ctx, mesh.merge([filled(loop(o[k]), GLASS) for k in ("held", "next")]))
        head = o["field"]
        above = filled(_above(loop(head), TOP + RIM), GLASS)
        p = above.positions
        uv = np.stack([p[:, 0] / 2.7 + 0.5, 0.5 - (p[:, 1] - (TOP + 0.80)) / 2.7], axis=1)
        self.rose = mesh.Mesh(ctx, mesh.MeshData(p, above.normals, uv, above.indices))

    def draw(self, r) -> None:
        r.draw(self.field, self.field_mat)
        r.draw(self.side, self.side_mat)
        r.draw(self.rose, self.rose_mat)

    def release(self) -> None:
        for m in (self.field, self.side, self.rose):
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

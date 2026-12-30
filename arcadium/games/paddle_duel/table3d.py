"""The table: lacquer, veneer and brass, the two paddles, the ball with its light, and the tower that counts the points.

The top lies at y = 0, x to the right and z towards the player, in metres. Everything the rules care about is as big as they
say: the ball, the paddles however far they have shrunk, and the court between the rails.
"""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.material import Material
from ...engine.renderer3d import PointLight
from . import art3d, surfaces3d
from .art3d import BALL, END, FLOOR, GLOW, HALF, RIM, SIDES

LIP = 0.021                                          # how high the rails stand: low enough that the near one hides nothing of the ball
PADDLE = (0.040, 0.280, 0.046)                       # a paddle at its full size: thick, long, high
LEAST = 0.45                                         # and the share of its length that is left in a long rally
COLLAR = 0.043                                       # half the length of the brass collar its two ends slide into
SCORE = 7                                            # points to a match, and so lamps to either side
LAMPS = [0.235 + i * 0.128 for i in range(SCORE)]    # where they are along the far rail, from the middle outwards
NAME = (0.420, 0.048)                                # the brass plate with the table's name on it
TOWER_Z = -(HALF[1] + RIM + 0.030)                   # the score tower stands behind the far rail


def _mk(ctx, data):
    return mesh.Mesh(ctx, data) if ctx is not None else data


def together(parts) -> list:
    """Things that never move, as few pieces as will do: (shape, material, matrix) each. Every material becomes one piece, and a
    last one that nobody sees casts the shadows of them all: the ball's lamp is on the move and looks at everything afresh, all
    round it, in every frame."""
    by: dict = {}
    for data, material, m in parts:
        by.setdefault(id(material), (material, []))[1].append(data.transformed(m))
    out = [(mesh.merge(shapes), replace(material, casts_shadow=False)) for material, shapes in by.values() if not material.shadow_only]
    cast = [shape for material, shapes in by.values() if material.casts_shadow and not material.transparent for shape in shapes]
    if cast:
        out.append((mesh.merge(cast), Material("shadows", shadow_only=True)))
    return out


def moulding(profile, x0: float, x1: float, along: str = "x") -> mesh.MeshData:
    """A bar with an outline of its own, given as (z, y), from one x to another, or from one z to another with an outline of
    (x, y). Its picture runs along it: a metre of it is a metre of the bar."""
    pts = np.array([(-z, y) if along == "x" else (z, y) for z, y in profile], np.float64)
    if float((pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1]).sum()) < 0:
        pts = pts[::-1]
    faces, _edge = mesh.extrude([tuple(p) for p in pts], x1 - x0, 0.0, 0.5)
    pos, nor, uv, idx = [], [], [], []
    down = 0.0
    for (ax, ay), (bx, by) in zip(pts, np.roll(pts, -1, axis=0), strict=True):
        long = math.hypot(bx - ax, by - ay)
        if long < 1e-9:
            continue
        n, k = ((by - ay) / long, (ax - bx) / long, 0.0), len(pos)
        for (px, py), v in (((ax, ay), down), ((bx, by), down + long)):
            for z, u in ((0.0, x0), (x1 - x0, x1)):
                pos.append((px, py, z))
                nor.append(n)
                uv.append((u, v))
        idx += [k, k + 2, k + 3, k, k + 3, k + 1]
        down += long
    side = mesh.MeshData(pos, nor, uv, idx)
    lo = float(faces.positions[:, 2].min())
    whole = mesh.merge([faces.transformed(m3.translate(0, 0, -lo)), side])
    if along == "z":
        return whole.transformed(m3.translate(0, 0, x0))
    return whole.transformed(m3.translate(x0, 0, 0) @ m3.rotate_y(math.pi / 2))


class Table:
    """Everything of the table that keeps its place, and what moves on it."""

    def __init__(self, ctx, look: art3d.Look):
        self.ctx, self.look = ctx, look
        self.kept: list = []
        self.still: list = []                        # (mesh, material) that never move
        self._materials()
        self._build()
        if ctx is not None:
            self.still = [(self.mk(data), material) for data, material in together([(data, material, m3.identity()) for data, material in self.still])]

    # ---------------------------------------------------------------- what it is made of
    def tex(self, picture, **kw):
        if self.ctx is None:
            return None
        t = textures.Later(self.ctx, picture, **kw)
        self.kept.append(t)
        return t

    def mk(self, data):
        part = _mk(self.ctx, data)
        self.kept.append(part)
        return part

    def _materials(self) -> None:
        look = self.look
        real = self.ctx is not None
        colour, surface, relief = surfaces3d.TOPS[look.top]() if real else (None,) * 3
        # the top: whatever is laid into it glints in the depth of a varnish that mirrors the room; and light runs through its metal
        self.lacquer = Material("lacquer", base_color_tex=self.tex(colour, bleed=False), metal_rough_tex=self.tex(surface, srgb=False, bleed=False), normal_tex=self.tex(relief, srgb=False, bleed=False),
                                metallic=1.0, roughness=1.0, coat=1.0, coat_roughness=0.045, planar_reflection=1.0, pulse=1.0)
        wood = surfaces3d.veneer(*look.wood, seed=look.seed, size=(2048, 512), rings=5) if real else None
        grain = None if wood is None else self.tex(surfaces3d.rgba(wood), repeat=True, bleed=False)
        self.wood = Material("wood", base_color_tex=grain, roughness=0.42, uv_scale=(0.8, 3.0), coat=1.0, coat_roughness=0.10)
        self.block = replace(self.wood, name="wood of the feet", uv_scale=(0.55, 1.6), planar_reflection=0.0)
        self.brass = Material("brass", base_color=look.metal, metallic=1.0, roughness=0.22, pulse=0.5)
        self.turned = replace(self.brass, name="turned brass", roughness=0.30, brushed=0.75)
        self.dull = Material("dull brass", base_color=tuple(int(c * 0.62) for c in look.metal), metallic=1.0, roughness=0.42)
        self.rubber = Material("rubber", base_color=(26, 24, 26), roughness=0.72)
        hide = self.tex(textures.normal_map_from_height(surfaces3d.leather(), 3.0) if real else None, srgb=False, repeat=True)
        self.hide = Material("hide", base_color=(74, 24, 18) if look.top != "midnight" else (24, 27, 48), roughness=0.55, normal_tex=hide, uv_scale=(5.0, 5.0), sheen=(255, 190, 150), sheen_strength=0.10)
        self.cream = Material("cream leather", base_color=(238, 226, 200), roughness=0.55, normal_tex=hide, uv_scale=(3.0, 0.4), sheen=(255, 240, 214), sheen_strength=0.18)
        # clear enamel over metal that a lathe has cut lines into
        shade, up = surfaces3d.guilloche() if real else (None, None)
        cut = self.tex(None if up is None else textures.normal_map_from_height(up, 5.0), srgb=False, repeat=True)
        self.enamel = [Material(f"enamel {i}", base_color=c, base_color_tex=self.tex(None if shade is None else surfaces3d.rgba(shade), repeat=True, bleed=False) if i == 0 else None, normal_tex=cut,
                                metallic=0.72, roughness=0.36, coat=1.0, coat_roughness=0.05, uv_scale=(3.0, 1.0), emissive=c, emissive_strength=0.05) for i, c in enumerate(SIDES)]
        self.enamel[1].base_color_tex = self.enamel[0].base_color_tex
        self.tube = [Material(f"tube {i}", base_color=(20, 20, 22), roughness=0.3, emissive=c, emissive_strength=2.4, casts_shadow=False) for i, c in enumerate(GLOW)]
        self.unlit = [Material(f"unlit {i}", base_color=tuple(int(v * 0.30 + 16) for v in c), roughness=0.12) for i, c in enumerate(SIDES)]
        self.lit = [Material(f"lit {i}", base_color=(30, 30, 30), roughness=0.2, emissive=c, emissive_strength=4.5, casts_shadow=False) for i, c in enumerate(GLOW)]
        self.glass = Material("glass", base_color=(255, 250, 240), alpha=0.28, alpha_mode="blend", roughness=0.03, casts_shadow=False, single_layer=True,
                              rim=(255, 240, 214), rim_strength=0.5, rim_power=2.4)
        self.spark = Material("filament", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=1.0, casts_shadow=False)
        self.hoop = Material("hoop", base_color=look.metal, metallic=1.0, roughness=0.2, casts_shadow=False)

    # ---------------------------------------------------------------- how it is built
    def _build(self) -> None:
        x, z = HALF
        end = x + END
        still = self.still
        # the top, its picture lying exactly on the court
        top = mesh.MeshData([(-x, 0, -z), (x, 0, -z), (x, 0, z), (-x, 0, z)], [(0, 1, 0)] * 4, [(0, 0), (1, 0), (1, 1), (0, 1)], [0, 2, 1, 0, 3, 2])
        still.append((top, self.lacquer))
        # the rails: a lip of rubber, a strip of brass, wood falling away to the outside, and the apron under it
        for s in (-1, 1):
            q = lambda *pts, s=s: [(s * (z + a), b) for a, b in pts]  # noqa: E731
            still.append((moulding(q((0.0, -0.02), (0.0, LIP - 0.004), (0.004, LIP), (0.014, LIP), (0.014, -0.02)), -end, end), self.rubber))
            still.append((moulding(q((0.014, -0.02), (0.014, LIP + 0.0015), (0.022, LIP + 0.0015), (0.022, -0.02)), -end, end), self.brass))
            still.append((moulding(q((0.022, -0.03), (0.022, LIP), (0.088, LIP - 0.0008), (0.098, LIP - 0.004), (0.1055, LIP - 0.010), (0.111, LIP - 0.018), (RIM, LIP - 0.030), (RIM, -0.056), (0.112, -0.064), (0.104, -0.070), (0.096, -0.073), (0.096, -0.165), (0.022, -0.165)), -end - 0.066, end + 0.066), self.wood))
            still.append((moulding(q((0.095, -0.088), (0.0995, -0.088), (0.0995, -0.096), (0.095, -0.096)), -end - 0.05, end + 0.05), self.brass))
            still.append((moulding(q((0.095, -0.146), (0.0985, -0.146), (0.0985, -0.151), (0.095, -0.151)), -end - 0.05, end + 0.05), self.brass))
        # the ends: a trough lined with hide, and a rail behind it
        for s in (-1, 1):
            trough = [mesh.box(END, 0.02, 2 * z, 1.0).transformed(m3.translate(s * (x + END / 2), -0.085, 0)),
                      mesh.box(0.012, 0.09, 2 * z, 1.0).transformed(m3.translate(s * (x - 0.006), -0.0455, 0))]
            still.append((mesh.merge(trough), self.hide))
            still.append((mesh.box(0.008, 0.006, 2 * z).transformed(m3.translate(s * (x - 0.0035), -0.0012, 0)), self.brass))
            rail = [(end + a, b) for a, b in ((0.0, -0.165), (0.0, LIP - 0.004), (0.004, LIP), (0.050, LIP), (0.059, LIP - 0.004), (0.065, LIP - 0.012), (0.066, LIP - 0.024), (0.066, -0.165))]
            still.append((moulding([(s * a, b) for a, b in rail], -z - 0.022, z + 0.022, "z"), self.wood))
            still.append((mesh.box(0.010, 0.004, 2 * z + 0.02).transformed(m3.translate(s * (end + 0.030), LIP + 0.0008, 0)), self.brass))
            # stitches along the lining, and brass over the corners, in steps
            still.append((mesh.merge([mesh.box(0.003, 0.0016, 0.012).transformed(m3.translate(s * (x + END - 0.016), -0.0745, k)) for k in np.arange(-z + 0.03, z - 0.02, 0.022)]), self.cream))
            cap = []
            for near in (-1, 1):
                for k, (a, b, high) in enumerate(((0.118, 0.034, 0.0030), (0.096, 0.052, 0.0048), (0.070, 0.066, 0.0066))):
                    cap.append(mesh.rounded_box(a, high * 2, b, 0.0014, 1).transformed(m3.translate(s * (end + 0.064 - a / 2), LIP, near * (z + 0.020 + b / 2 + 0.002 * k))))
                cap.append(mesh.rounded_box(0.030, 0.012, 0.030, 0.003, 1).transformed(m3.translate(s * (end + 0.038), LIP + 0.004, near * (z + 0.052))))
                cap.append(mesh.rounded_box(0.012, 0.100, 0.064, 0.003, 1).transformed(m3.translate(s * (end + 0.0625), -0.075, near * (z + 0.055))))
            still.append((mesh.merge(cap), self.brass))
        # its feet: two stepped blocks with a shelf of brass between them
        foot = []
        for s in (-1, 1):
            for wide, deep, y0, y1 in ((0.30, 0.86, -0.17, -0.30), (0.22, 0.70, -0.30, FLOOR + 0.12), (0.30, 0.84, FLOOR + 0.12, FLOOR + 0.05), (0.38, 0.98, FLOOR + 0.05, FLOOR)):
                foot.append(mesh.rounded_box(wide, y0 - y1, deep, 0.008, 1).transformed(m3.translate(s * 0.92, (y0 + y1) / 2, 0)))
        still.append((mesh.merge(foot), self.block))
        bands = [mesh.box(0.228, 0.012, 0.708).transformed(m3.translate(s * 0.92, y, 0)) for s in (-1, 1) for y in (-0.33, FLOOR + 0.15)]
        still.append((mesh.merge(bands), self.brass))
        # lamps along the far rail: one for every point
        bezel = mesh.revolve([(0.0125, 0.0), (0.0195, 0.0), (0.0180, 0.0045), (0.0125, 0.0045)], 24)
        spots = [(s * at, LIP, -(z + 0.052)) for s in (-1, 1) for at in LAMPS]
        still.append((mesh.merge([bezel.transformed(m3.translate(*p)) for p in spots]), self.brass))
        self.lamp_at = [[(s * at, LIP + 0.001, -(z + 0.052)) for at in LAMPS] for s in (-1, 1)]
        dome = mesh.sphere(0.0132, 20, 10)
        self.dome = self.mk(dome.transformed(m3.scale(1, 0.62, 1)))
        # the table's name, let into the near rail
        plate = mesh.MeshData([(-0.5, 0, -0.5), (0.5, 0, -0.5), (0.5, 0, 0.5), (-0.5, 0, 0.5)], [(0, 1, 0)] * 4, [(0, 0), (1, 0), (1, 1), (0, 1)], [0, 2, 1, 0, 3, 2])
        colour, surface = nameplate(self.look.name, self.look.metal) if self.ctx is not None else (None, None)
        name = Material("nameplate", base_color_tex=self.tex(colour, bleed=False), metal_rough_tex=self.tex(surface, srgb=False, bleed=False), metallic=1.0, roughness=1.0)
        still.append((plate.transformed(m3.translate(0, LIP + 0.0006, z + 0.054) @ m3.scale(NAME[0], 1, NAME[1])), name))
        # arrows on the lacquer that say who the next ball goes to
        arrow = [(-0.013, -0.024), (0.002, -0.024), (0.018, 0.0), (0.002, 0.024), (-0.013, 0.024), (0.003, 0.0)]
        faces, _edge = mesh.extrude(arrow, 0.001)
        self.arrow = self.mk(faces.transformed(m3.rotate_x(-math.pi / 2)))
        self._paddles()
        self._ball()
        self._tower()

    # ---------------------------------------------------------------- the paddles
    def _paddles(self) -> None:
        """Each is two ends that slide into a collar. They are built for the left side, and turned round for the right."""
        t, _long_, h = PADDLE
        # an end: a bar with a rounded tip, from z = 0 to 1 (drawn out to its length; the tip is a piece of its own)
        bar = mesh.rounded_box(t - 0.010, h, 1.0, 0.007, 2, 0.0)
        self.bar = self.mk(mesh.MeshData(bar.positions + (-0.005, h / 2, 0.5), bar.normals, bar.uvs, bar.indices))
        pad = mesh.rounded_box(0.011, h * 0.80, 1.0, 0.004, 2, 0.0)                    # what meets the ball: cream leather
        self.pad = self.mk(mesh.MeshData(pad.positions + (t / 2 - 0.0055, h * 0.46, 0.5), pad.normals, pad.uvs, pad.indices))
        half = t / 2
        rings = [mesh.ring(r, r * 0.55, y, 24) for r, y in ((half * 0.92, 0.0), (half, 0.004), (half, h - 0.006), (half * 0.86, h - 0.001), (half * 0.5, h))]
        self.tip = self.mk(mesh.loft(rings))
        tube = mesh.rounded_box(0.0052, 0.0052, 1.0, 0.0024, 2, 0.0)
        self.light = self.mk(mesh.MeshData(tube.positions + (-0.004, h + 0.0004, 0.5), tube.normals, tube.uvs, tube.indices))
        collar = [mesh.rounded_box(t + 0.004, h + 0.008, 2 * COLLAR, 0.006, 2).transformed(m3.translate(0, (h + 0.008) / 2, 0))]
        collar += [mesh.box(t + 0.009, h + 0.002, 0.004).transformed(m3.translate(0, h / 2 + 0.004, z)) for z in np.linspace(-COLLAR + 0.012, COLLAR - 0.012, 5)]
        self.collar = self.mk(mesh.merge(collar))
        self.badge = self.mk(mesh.cylinder(0.0145, 0.006, 24).transformed(m3.translate(0, h + 0.010, 0)))
        # the rod it is moved by, out over the end of the table to a knob
        out = -(HALF[0] + END + 0.066 - surfaces3d.SLOT + 0.010)
        rod = mesh.sweep([(-0.02, h * 0.62, 0), (out * 0.5, h * 0.62, 0), (out, h * 0.62, 0)], 0.0065, 10)
        grip = mesh.tube([(0.0, 0.010, 0.010), (0.006, 0.015, 0.015), (0.030, 0.021, 0.021), (0.062, 0.017, 0.017), (0.078, 0.021, 0.021), (0.092, 0.016, 0.016), (0.097, 0.006, 0.006)], 20)
        self.rod = self.mk(rod)
        self.grip = self.mk(grip.transformed(m3.translate(out + 0.012, h * 0.62, 0) @ m3.rotate_z(math.pi / 2)))
        self.knob = (out - 0.040, h * 0.62)                                            # its middle, from the paddle's own

    def knob_at(self, side: int, z: float) -> np.ndarray:
        """Where a hand has to be to hold a paddle."""
        x, y = self.knob
        s = -1 if side == 0 else 1
        return np.array((s * (surfaces3d.SLOT - x), y, z))

    def draw_paddle(self, r, side: int, z: float, long: float = PADDLE[1], flash: float = 0.0, press: float = 0.0, back: float = 0.0, turn: float = 0.0) -> None:
        """A paddle whose middle is at ``z`` and that is ``long`` metres from tip to tip. ``flash``: the ball has just met it.
        ``press``: how far its leather is pushed in. ``back``: how far that has knocked it out along its rod (metres), and ``turn``
        how far round (radians)."""
        s = -1 if side == 0 else 1
        base = m3.translate(s * (surfaces3d.SLOT + back), 0.0, z)
        if side:
            base = base @ m3.rotate_y(math.pi)
        r.draw(self.rod, self.turned, base)
        r.draw(self.grip, self.wood, base)
        if turn:
            base = base @ m3.rotate_y(turn)
        half = long / 2
        round_ = 0.011                                                                # the tip's own length
        reach = max(half - round_, 0.004)
        glow = 1.0 + 3.0 * flash
        for e in (-1, 1):
            end = m3.translate(0, 0, min(0.0, e * reach)) @ m3.scale(1, 1, reach)
            r.draw(self.bar, self.enamel[side], base @ end)
            r.draw(self.pad, self.cream, base @ m3.translate(-0.004 * press, 0, 0) @ end)
            r.draw(self.light, self.tube[side], base @ end, (glow, glow, glow, 1.0))
            r.draw(self.tip, self.turned, base @ m3.translate(0, 0, e * reach))
        r.draw(self.collar, self.turned, base)
        r.draw(self.badge, self.enamel[side], base)

    # ---------------------------------------------------------------- the ball
    def _ball(self) -> None:
        self.shell = self.mk(mesh.sphere(BALL, 40, 24))
        self.core = self.mk(mesh.sphere(BALL * 0.62, 20, 12))
        band = mesh.revolve([(BALL * 0.965, -0.0021), (BALL * 1.012, -0.0021), (BALL * 1.012, 0.0021), (BALL * 0.965, 0.0021)], 40)
        pole = mesh.sphere(0.0044, 12, 8)
        self.band = self.mk(mesh.merge([band, *(pole.transformed(m3.translate(0, y, 0) @ m3.scale(1, 0.5, 1)) for y in (-BALL * 0.99, BALL * 0.99))]))

    def draw_ball(self, r, at, turn, light, power: float = 1.0) -> None:
        """The ball: ``turn`` is how it has rolled (3 x 3), ``light`` the colour of what burns in it (linear)."""
        m = m3.translate(*at)
        roll = np.identity(4, np.float32)
        roll[:3, :3] = turn
        r.draw(self.core, self.spark, m, (*(c * 6.4 * power for c in light), 1.0))
        r.draw(self.band, self.hoop, m @ roll)
        r.draw(self.shell, self.glass, m, (*(min(1.0, 0.45 + 0.55 * c / max(light)) for c in light), 1.0))

    @staticmethod
    def ball_lamps(at, light, power: float = 1.0) -> list:
        """What it throws on the table: one light that casts long shadows from where it is, and a softer one that reaches up."""
        x, y, z = at
        c = tuple(max(0.0, v) for v in light)
        top = max(c)
        srgb = tuple(255.0 * (v / top) ** (1 / 2.2) for v in c)
        return [PointLight((x, y + 0.020, z), srgb, 0.50 * top * power, 2.6, soft=0.05, shadows=True, size=0.02, haze=1.0, seen=True),
                PointLight((x, y + 0.30, z), srgb, 0.80 * top * power, 2.6, soft=0.12, haze=0.0, seen=True, above=art3d.UNDER)]

    # ---------------------------------------------------------------- the score
    def _tower(self) -> None:
        """A tower of brass in steps, with a window for either side's points."""
        lean = m3.translate(0, LIP - 0.012, TOWER_Z) @ m3.rotate_x(-0.42)
        self.tower_m = lean
        blocks = [(0.340, 0.018, 0.075, 0.009), (0.310, 0.150, 0.050, 0.090), (0.190, 0.030, 0.044, 0.176), (0.110, 0.030, 0.038, 0.204), (0.044, 0.030, 0.030, 0.232)]
        body = [mesh.rounded_box(w, h, d, 0.005, 2).transformed(m3.translate(0, y, 0)) for w, h, d, y in blocks]
        self.still.append((mesh.merge(body).transformed(lean), self.wood))
        trim = [mesh.box(w + 0.006, 0.004, d + 0.006).transformed(m3.translate(0, y + h / 2, 0)) for w, h, d, y in blocks]
        trim += [mesh.box(0.005, 0.205 - 0.03 * abs(k), 0.006).transformed(m3.translate(k * 0.0105, 0.105 + 0.015 * (3 - abs(k)), 0.0255)) for k in range(-3, 4)]
        for s in (-1, 1):
            for a, b, w, h in ((0, 0.056, 0.112, 0.004), (0, -0.056, 0.112, 0.004), (0.054, 0, 0.004, 0.116), (-0.054, 0, 0.004, 0.116)):
                trim.append(mesh.box(w, h, 0.007).transformed(m3.translate(s * 0.094 + a, 0.090 + b, 0.026)))
        trim.append(mesh.tube([(0.247, 0.008, 0.008), (0.262, 0.011, 0.011), (0.275, 0.006, 0.006), (0.325, 0.001, 0.001)], 14))
        satin = Material("satin brass", base_color=self.look.metal, metallic=1.0, roughness=0.46)               # (it doesn't throw the ball's light back in one spot)
        self.still.append((mesh.merge(trim).transformed(lean), satin))
        self.pane = self.mk(_card(0.106, 0.110))
        self.digits: list = []
        for side in (0, 1):
            row = []
            for n in range(SCORE + 1):
                row.append(Material(f"score {side} {n}", base_color=(12, 12, 14), roughness=0.60, emissive=(255, 255, 255), emissive_strength=2.6,
                                    emissive_tex=self.tex(None if self.ctx is None else numeral(n, GLOW[side]), bleed=False), casts_shadow=False))
            self.digits.append(row)

    def draw_score(self, r, scores, pop=(0.0, 0.0), glow=None) -> None:
        """Both numbers in the tower, and the lamps along the far rail: the last one flares up when it has just come on. ``glow``:
        how bright a side's lamp is (side, which one), for the end of a match."""
        for side in (0, 1):
            n = max(0, min(SCORE, int(scores[side])))
            k = 1.0 + 1.6 * pop[side]
            r.draw(self.pane, self.digits[side][n], self.tower_m @ m3.translate((-1 if side == 0 else 1) * 0.094, 0.090, 0.0256), (k, k, k, 1.0))
            on = [m3.translate(*p) for p in self.lamp_at[side][:n]]
            bright = [1.0 if glow is None else glow(side, i) for i in range(n)]
            if on:
                bright[-1] += 2.5 * pop[side]
            off = [m3.translate(*p) for p in self.lamp_at[side][n:]]
            if on:
                r.draw_instanced(self.dome, self.lit[side], np.stack(on), np.float32([(k, k, k, 1.0) for k in bright]))
            if off:
                r.draw_instanced(self.dome, self.unlit[side], np.stack(off))

    def draw_serve(self, r, to: int, time: float = 0.0) -> None:
        """Three arrows of light, running from the middle to the side (0 or 1) that has to meet the ball."""
        s = -1 if to == 0 else 1
        for i in range(3):
            k = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(time * 8 - i * 1.1))
            m = m3.translate(s * (0.062 + i * 0.042), 0.0006, 0.0)
            r.draw(self.arrow, self.lit[to], m if s > 0 else m @ m3.rotate_y(math.pi), (k, k, k, 1.0))

    # ---------------------------------------------------------------- the picture
    def draw(self, r) -> None:
        for part, material in self.still:
            r.draw(part, material)

    def release(self) -> None:
        for thing in self.kept:
            if thing is not None and hasattr(thing, "release"):
                thing.release()
        self.kept, self.still = [], []


def _card(w: float, h: float) -> mesh.MeshData:
    """An upright card facing the player, its picture the right way up."""
    x, y = w / 2, h / 2
    return mesh.MeshData([(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)], [(0, 0, 1)] * 4, [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3])


def letters(text: str, weight: str, px: float) -> np.ndarray:
    """Words in the house's own letters, white (1) on black (0), cut close all round."""
    from ...engine.text import font_data

    mask = np.asarray(font_data(weight).paint(text, px))
    a = mask.astype(np.float32) / (255.0 if mask.dtype == np.uint8 else 1.0)
    a = a if a.ndim == 2 else a[..., -1]
    ys, xs = np.nonzero(a > 0.5)
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def nameplate(name: str, metal) -> tuple:
    """A brass plate with a name cut into it, lines of a deco kind to either side: (its colour, how rough and how much metal it is)."""
    h, w = 96, int(96 * NAME[0] / NAME[1])
    ink = np.zeros((h, w), np.float32)
    mask = letters(" ".join(name.upper()).replace("   ", "    "), "bold", 58)
    if mask.shape[1] > w - 220:                                                       # a long name with its letters closer together
        mask = letters(name.upper().replace(" ", "  "), "bold", 58)
        mask = mask if mask.shape[1] <= w - 180 else letters(name.upper().replace(" ", "  "), "bold", 58 * (w - 180) / mask.shape[1])
    y, x = (h - mask.shape[0]) // 2, (w - mask.shape[1]) // 2
    ink[y:y + mask.shape[0], x:x + mask.shape[1]] = mask
    for k, (inset, dy) in enumerate(((0, 0), (14, 11), (28, 22))):                    # three lines that shorten away from the middle one
        for s in {dy, -dy}:
            a, b = 26 + inset, x - 26 - inset
            if b > a:
                ink[h // 2 + s - 2:h // 2 + s + 2 - k // 2, a:b] = 1.0
                ink[h // 2 + s - 2:h // 2 + s + 2 - k // 2, w - b:w - a] = 1.0
    ink[5:9, 8:-8] = ink[-9:-5, 8:-8] = ink[5:-5, 8:12] = ink[5:-5, -12:-8] = 1.0
    k = ink[..., None]
    colour = np.float32(metal) / 255 * (1 - k) + np.float32((0.02, 0.014, 0.012)) * k
    surface = np.zeros((h, w, 3), np.float32)
    surface[..., 1] = 0.34 + 0.5 * ink
    surface[..., 2] = 1.0 - ink
    return surfaces3d.rgba(colour), surfaces3d.rgba(surface)


def numeral(n: int, tone, px: int = 256) -> np.ndarray:
    """A number as it glows behind ground glass."""
    a = letters(str(n), "bold", px * 0.86)
    h, w = a.shape
    out = np.zeros((px, px), np.float32)
    y, x = (px - h) // 2, (px - w) // 2
    out[y:y + h, x:x + w] = a[:px, :px]
    glow = out.copy()                                                               # what the ground glass spreads round it
    for step in (2, 5, 11, 19):
        glow = (glow + np.roll(glow, step, 0) + np.roll(glow, -step, 0) + np.roll(glow, step, 1) + np.roll(glow, -step, 1)) / 5
    lines = 0.86 + 0.14 * np.cos(np.arange(px) * math.tau / 8)[:, None]
    k = np.clip(out * lines + glow * 0.16, 0, 1)[..., None]
    c = np.float32(tone) / 255
    return surfaces3d.rgba(np.clip(k * (c * (1 - 0.35 * out[..., None]) + 0.35 * out[..., None]), 0, 1) + np.float32((0.012, 0.012, 0.014)))


class Roll:
    """How the ball turns as it rolls: about the way across its path, as far as it goes, and round its upright axis by its spin."""

    def __init__(self):
        self.turn = m3.rotate_z(0.5)[:3, :3].astype(np.float64)

    def step(self, dx: float, dz: float, twist: float = 0.0) -> np.ndarray:
        far = math.hypot(dx, dz)
        if far > 1e-9:
            self.turn = m3.rotate_axis((dz / far, 0.0, -dx / far), far / BALL)[:3, :3] @ self.turn
        if twist:
            self.turn = m3.rotate_y(-twist)[:3, :3] @ self.turn
        u, _s, v = np.linalg.svd(self.turn)                                        # (rounding never makes it lean)
        self.turn = u @ v
        return self.turn

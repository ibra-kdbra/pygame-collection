"""The four rooms of the hotel that have a table: the winter garden, the salon, the midnight room and the terrace.

The camera looks down over the table, so what is seen of a room is its floor, whatever stands behind the table, and the foot of
the far wall, or what lies outside its windows. Everything here is built once and keeps still; what moves in a room, and who comes
by, is ``life3d``.

Metres, with the table's top at y = 0 and its middle at the origin; the floor is at ``art3d.FLOOR``.
"""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, procedural, textures
from ...engine.material import Material
from ...engine.painting import colour, mix, rgba, rough, step
from ...engine.renderer3d import PointLight
from . import art3d, furniture3d, life3d, surfaces3d
from .art3d import FLOOR
from .table3d import together

F32 = np.float32
WALL = -2.30                                         # where the far wall stands
CEILING = 3.36                                       # how high it is, from the floor. The camera is higher up and sees its back, which isn't drawn: only polished things show it
WIDE = 15.2                                          # how far a room goes from left to right: past the edges of a screen of 32:9


def at(x: float, y: float, z: float, turn: float = 0.0, size: float = 1.0) -> np.ndarray:
    """A place in the room: ``y`` above its floor, ``turn`` degrees round."""
    return m3.translate(x, FLOOR + y, z) @ m3.rotate_y(math.radians(turn)) @ m3.scale(size)


def block(w: float, h: float, d: float, x: float = 0.0, y: float = 0.0, z: float = 0.0, r: float = 0.01, steps: int = 2, uv: float = 1.0) -> mesh.MeshData:
    """A rounded block standing on ``y``."""
    return mesh.rounded_box(w, h, d, r, steps, uv).transformed(m3.translate(x, y + h / 2, z))


def lathe(*outline, sides: int = 28) -> mesh.MeshData:
    """Something turned: (height, radius) from its foot up."""
    return mesh.tube([(y, r, r) for y, r in outline], sides)


def frond(long: float = 0.85, leaves: int = 26, wide: float = 0.26, droop: float = 0.55, rise: float = 0.9) -> mesh.MeshData:
    """One leaf of a palm, from its root at the origin up and out along +x, its leaflets hanging to either side."""
    t = np.linspace(0, 1, 24)
    x = long * t * math.cos(rise) + long * 0.30 * t ** 2
    y = long * t * math.sin(rise) - long * droop * t ** 2.4
    spine = np.stack([x, y, np.zeros_like(t)], axis=1)
    pos, nor, uv, idx = [], [], [], []
    for i in range(leaves):
        k = 0.22 + 0.78 * (i + 0.5) / leaves
        p = np.array([np.interp(k, t, spine[:, c]) for c in range(3)])
        q = np.array([np.interp(min(k + 0.04, 1.0), t, spine[:, c]) for c in range(3)])
        ahead = (q - p) / max(np.linalg.norm(q - p), 1e-9)
        reach = wide * math.sin(math.pi * min(1.0, 0.16 + 0.80 * k)) ** 0.7
        for s in (-1, 1):
            way = ahead * 0.62 + np.array((0, 0.10, 0.0)) + np.array((0, 0, s * 1.0))
            way /= np.linalg.norm(way)
            b = len(pos)
            for j, (u, half) in enumerate(((0.0, 0.25), (0.35, 1.0), (0.75, 0.62), (1.0, 0.0))):
                c = p + way * reach * u + np.array((0, -0.34 * reach * u ** 2, 0))
                side = ahead * 0.0088 * half
                n = np.cross(way, ahead) * s
                n = n / np.linalg.norm(n) + np.array((0, 0.4, 0))
                n /= np.linalg.norm(n)
                pos += [c - side, c + side]
                nor += [n, n]
                uv += [(0, 1 - u), (1, 1 - u)]
                if j:
                    m = b + 2 * j
                    idx += [m - 2, m - 1, m + 1, m - 2, m + 1, m] if s < 0 else [m - 2, m + 1, m - 1, m - 2, m, m + 1]
    leafy = mesh.MeshData(pos, nor, uv, idx)
    stem = mesh.sweep(spine, np.linspace(0.0075, 0.0015, len(t)), 5)
    return mesh.merge([leafy, stem])


class Room:
    """A room, built for its look: ``draw`` puts it into the picture, ``lights`` are its lamps."""

    def __init__(self, ctx, look: art3d.Look, place: str):
        self.ctx, self.look, self.place = ctx, look, place
        self.kept: list = []
        self.still: list = []                        # (shape, material, matrix)
        self.many: list = []                         # (mesh, material, matrices, tints, what the renderer keeps of them)
        self.free: dict = {}                         # what moves, by name: (mesh, material). ``life3d`` says where it is
        self.lights: list = []
        self.flickering: list = []                   # which of these never burn quite the same, and by how much: (its number, share)
        self.beacons = None
        self.parked: dict = {}                       # what the renderer keeps of the cars while they stand still,
        self.untouched: dict = {}                    # and of the piano's keys while nobody plays
        self.brass = Material("fittings", base_color=look.metal, metallic=1.0, roughness=0.26)
        self.seat_of_the_cat: tuple | None = None    # where the hotel's cat has made itself at home: (x, y, z, degrees)
        getattr(self, f"_{place}")()
        life3d.furnish(self)
        if ctx is not None:
            self._join()

    def _join(self) -> None:
        """All of it in as few pieces as will do. What there are many of is still drawn as many, but casts its shadow with the rest."""
        copies = [(data, material, m) for data, material, places, _tints, _kept in self.many if material.casts_shadow for m in places]
        *seen, shadows = together(self.still)
        if copies:
            shadows = mesh.merge([shadows[0], *(data.transformed(m) for data, _mat, m in copies)]), shadows[1]
        self.still = [(self.mk(data), material, m3.identity()) for data, material in (*seen, shadows)]
        self.many = [(self.mk(data), replace(material, casts_shadow=False), places, tints, kept) for data, material, places, tints, kept in self.many]
        self.free = {name: (self.mk(data), material) for name, (data, material) in self.free.items()}

    def mk(self, data):
        part = mesh.Mesh(self.ctx, data)
        self.kept.append(part)
        return part

    # ---------------------------------------------------------------- putting things in
    def tex(self, picture, **kw):
        if self.ctx is None:
            return None
        t = textures.Later(self.ctx, picture, **{"bleed": False, "repeat": True, **kw})
        self.kept.append(t)
        return t

    def put(self, data, material: Material, *places) -> None:
        """A thing, once or in several places."""
        if len(places) > 1:
            self.many.append((data, material, np.stack(places), None, {}))
        else:
            self.still.append((data, material, places[0] if places else m3.identity()))

    def loose(self, name: str, data, material: Material) -> None:
        """A thing that moves: it is never made one with the rest."""
        self.free[name] = data, material

    def relief(self, height, strength: float = 2.0):
        """A picture of how something stands up, 0-1, as a material wants it."""
        return self.tex(None if self.ctx is None else textures.normal_map_from_height(height, strength), srgb=False)

    def rug(self, colours, seed: int, size, at_z: float = 0.02) -> Material:
        """A carpet under the table, its pile cut along the lines of its pattern."""
        woven, pile = surfaces3d.carpet(*colours, seed)
        wool = Material("rug", base_color_tex=self.tex(rgba(woven)), normal_tex=self.relief(pile, 5.0), roughness=0.95,
                        sheen=colours[2], sheen_strength=0.10, sheen_roughness=0.5)
        data = mesh.rounded_box(size[0], 0.016, size[1], 0.007, 1)
        data.uvs = np.asarray(data.positions)[:, (0, 2)] / 0.86
        self.put(data, wool, m3.translate(0, FLOOR + 0.008, at_z))
        return wool

    def ceiling(self, picture, lamps, strength: float, tile: float = 1.68, deep: float = 5.0) -> None:
        """What is over everybody's heads. Nobody sees it but the varnish: ``picture`` is its plaster, ``lamps`` what shines in it."""
        if self.ctx is None:
            return
        data = mesh.plane(WIDE, deep).transformed(m3.rotate_x(math.pi))
        data.uvs = np.asarray(data.positions)[:, (0, 2)] / tile
        self.put(data, Material("ceiling", base_color=(0, 0, 0), roughness=0.9, emissive=(255, 255, 255), emissive_strength=1.0, emissive_tex=self.tex(rgba(picture)), casts_shadow=False),
                 m3.translate(0, FLOOR + CEILING, WALL + deep / 2))
        for shape, tone, power in lamps:
            self.put(shape, Material("ceiling lamp", base_color=(0, 0, 0), roughness=0.9, emissive=tone, emissive_strength=strength * power, casts_shadow=False), m3.translate(0, FLOOR + CEILING, 0))

    def floor(self, picture, roughness, tile: float, normal=None, size=(WIDE, 7.5), at_z: float = -0.4, **kw) -> None:
        """The floor, its picture ``tile`` metres wide."""
        w, d = size
        data = mesh.plane(w, d)
        data.uvs = np.asarray(data.positions)[:, (0, 2)] / tile
        rough_ = surfaces3d.surface(0.0, np.broadcast_to(np.float32(roughness), (4, 4)) if np.ndim(roughness) == 0 else roughness)
        self.put(data, Material("floor", base_color_tex=self.tex(rgba(picture)), metal_rough_tex=self.tex(rough_, srgb=False), roughness=1.0, metallic=1.0,
                                normal_tex=normal, **kw), m3.translate(0, FLOOR, at_z))

    def draw(self, r) -> None:
        """What keeps still in it."""
        for part, material, m in self.still:
            r.draw(part, material, m)
        for part, material, places, tints, kept in self.many:
            r.draw_instanced(part, material, places, tints, still=kept)

    def release(self) -> None:
        for thing in self.kept:
            if hasattr(thing, "release"):
                thing.release()
        self.kept, self.still, self.many = [], [], []

    # ---------------------------------------------------------------- furniture
    def armchair(self, cloth: Material, *places, cord: Material | None = None) -> None:
        """Club chairs, facing +z: buttons in their backs, piping along every seam, and nails round their arms."""
        for i, place in enumerate(places):           # (no two have been sat in alike)
            made = furniture3d.club_chair(i * 20)
            self.put(made["cloth"], cloth, place)
            self.put(made["cord"], cord or cloth, place)
            self.put(made["brass"], self.brass, place)

    def side_table(self, top: Material, *places, high: float = 0.56, wide: float = 0.24) -> None:
        self.put(lathe((high - 0.024, wide * 0.98), (high - 0.018, wide), (high - 0.004, wide), (high, wide * 0.98), sides=48), top, *places)
        self.put(mesh.merge([lathe((0, 0.155), (0.012, 0.155), (0.018, 0.13), (0.030, 0.13), (0.036, 0.10), (0.046, 0.10), (0.060, 0.022), (high - 0.05, 0.018), (high - 0.024, 0.05)),
                             mesh.torus(wide, 0.006, 48, 8).transformed(m3.translate(0, high - 0.012, 0))]), self.brass, *places)

    def lamp(self, x: float, y: float, z: float, tone=None, power: float = 1.0, size: float = 1.0) -> None:
        """A table lamp under a dome of frosted glass."""
        tone = tone or self.look.lamp[0]
        glass = Material("lamp glass", base_color=(240, 226, 200), roughness=0.35, emissive=tone, emissive_strength=2.3 * power * self.look.lamp[1], casts_shadow=False)
        dome = mesh.tube([(0.170, 0.108, 0.108), (0.176, 0.112, 0.112), (0.196, 0.106, 0.106), (0.218, 0.082, 0.082), (0.234, 0.046, 0.046), (0.240, 0.010, 0.010)], 32)
        self.put(dome, glass, at(x, y, z, size=size))
        self.put(lathe((0, 0.062), (0.010, 0.062), (0.014, 0.050), (0.024, 0.050), (0.030, 0.014), (0.120, 0.010), (0.170, 0.030)), self.brass, at(x, y, z, size=size))
        self.put(lathe((0.239, 0.012), (0.250, 0.014), (0.262, 0.004)), self.brass, at(x, y, z, size=size))
        self.lights.append(PointLight((x, FLOOR + y + 0.13 * size, z), tone, 0.75 * power * self.look.lamp[1], 2.6, soft=0.12, haze=0.8, seen=True))

    def palm(self, pot: Material, x: float, z: float, size: float = 1.0, seed: int = 0, count: int = 11) -> None:
        """A palm in a pot."""
        rng = np.random.default_rng(seed)
        self.put(lathe((0, 0.12), (0.02, 0.135), (0.05, 0.128), (0.27, 0.172), (0.29, 0.186), (0.32, 0.186), (0.322, 0.165), (0.300, 0.160), (0.299, 0.0), sides=32), pot, at(x, 0, z, size=size))
        if not hasattr(self, "leaf"):
            y = np.arange(64, dtype=F32)[:, None] / 64
            c = mix(np.ones((64, 16, 3), F32) * colour((44, 106, 40)), colour((112, 158, 62)), np.broadcast_to(1 - y, (64, 16)))
            c = c * (1.0 - 0.25 * np.exp(-((np.arange(16) - 7.5) / 1.6) ** 2))[None, :, None]
            self.leaf = Material("palm", base_color_tex=self.tex(rgba(c), repeat=False), roughness=0.55, double_sided=True, translucency=0.6, sway=0.035, coat=0.5, coat_roughness=0.32)
        for rise, share in ((1.16, 0.45), (0.80, 0.55)):
            n = max(3, round(count * share))
            places = [at(x, 0.29 * size, z, i * 360 / n + rng.uniform(-14, 14) + rise * 50, size * rng.uniform(0.85, 1.12)) for i in range(n)]
            self.put(frond(rise=rise, droop=0.42 + 0.3 * (1.2 - rise)), self.leaf, *places)

    def panelling(self, wood: Material, cloth: Material, high: float = CEILING, step_: float = 0.84) -> None:
        """A wall of wood with panels of silk in it, strips of brass, and a skirting."""
        z = WALL
        self.put(mesh.plane(WIDE, high).transformed(m3.translate(0, FLOOR + high / 2, z) @ m3.rotate_x(math.pi / 2)), wood)
        self.put(block(WIDE, 0.13, 0.05, 0, FLOOR, z + 0.025, 0.006, 1, 1.0), wood)
        n = int(WIDE / 2 / step_)
        self.put(block(step_ - 0.17, 1.14, 0.035, 0, 0.0, z + 0.012, 0.010, 1), cloth, *[at(i * step_, y, 0) for i in range(-n, n + 1) for y in (0.26, 1.50)])
        self.put(mesh.merge([mesh.box(WIDE, 0.008, 0.012).transformed(m3.translate(0, FLOOR + y, z + 0.052)) for y in (0.135, 2.78)]), self.brass)
        frame = [mesh.box(w, h, 0.010).transformed(m3.translate(x_, 0.57 + y_, z + 0.032)) for w, h, x_, y_ in
                 ((step_ - 0.21, 0.006, 0, -0.545), (step_ - 0.21, 0.006, 0, 0.545), (0.006, 1.09, 0.105 - step_ / 2, 0), (0.006, 1.09, step_ / 2 - 0.105, 0))]
        self.put(mesh.merge(frame), self.brass, *[at(i * step_, y, 0) for i in range(-n, n + 1) for y in (0.26, 1.50)])
        self.put(mesh.merge([mesh.box(0.010, high, 0.016).transformed(m3.translate(dx, high / 2, z + 0.008)) for dx in (-0.024, 0.0, 0.024)]), self.brass, *[at((i + 0.5) * step_, 0, 0) for i in range(-n, n)])

    # ---------------------------------------------------------------- the salon
    def _salon(self) -> None:
        c, rg = surfaces3d.herringbone((64, 34, 18), (142, 86, 46), 2)
        self.floor(c, rg, 1.05, planar_reflection=0.7, mirror=1, coat=0.7, coat_roughness=0.20)
        self.rug(((124, 16, 26), (176, 50, 40), (232, 182, 100)), 1, (4.5, 2.55))
        edge = Material("rug's edge", base_color=(46, 10, 16), roughness=0.95)
        self.put(mesh.merge([mesh.box(4.66, 0.012, 2.71)]), edge, m3.translate(0, FLOOR + 0.006, 0.02))
        gold = Material("rug's gold", base_color=(196, 148, 74), roughness=0.9)
        self.put(mesh.merge([mesh.box(w, 0.0168, d).transformed(m3.translate(x, 0, z)) for w, d, x, z in ((4.52, 0.022, 0, -1.31), (4.52, 0.022, 0, 1.31), (0.022, 2.6, -2.29, 0), (0.022, 2.6, 2.29, 0))]), gold, m3.translate(0, FLOOR + 0.0085, 0.02))
        wood = Material("panels", base_color_tex=self.tex(rgba(surfaces3d.veneer((54, 26, 13), (122, 68, 32), 5, rings=7))), roughness=0.45, uv_scale=(0.9, 1.4), coat=0.8, coat_roughness=0.16)
        fans, thread = surfaces3d.carpet((14, 62, 104), (22, 82, 132), (186, 156, 96), 6)
        silk = Material("silk", base_color_tex=self.tex(rgba(fans)), normal_tex=self.relief(thread, 2.2), roughness=0.55, uv_scale=(2.6, 2.6),
                        sheen=(150, 190, 255), sheen_strength=0.22)
        self.panelling(wood, silk)
        self._fireplace(0.0)
        hide = Material("club leather", base_color_tex=self.tex(rgba(surfaces3d.hide((40, 88, 62), 3))), roughness=0.5, normal_tex=self.relief(surfaces3d.leather(), 1.6), uv_scale=(3.0, 3.0), coat=0.6, coat_roughness=0.30)
        self.armchair(hide, at(-1.12, 0, -1.50, 34), at(1.12, 0, -1.50, -34))
        self.seat_of_the_cat = (-1.09, 0.395, -1.45, 34)
        top = Material("table top", base_color=(18, 12, 10), roughness=0.4, coat=1.0, coat_roughness=0.06)
        self.side_table(top, at(-1.92, 0, -1.62), at(1.92, 0, -1.62))
        self.lamp(-1.92, 0.56, -1.62)
        self.lamp(1.92, 0.56, -1.62)
        self._gramophone(-2.36, -0.62, 90)
        self.lights.append(PointLight((-2.9, 0.9, 1.1), (112, 150, 255), 9.0, 5.0, soft=0.5, haze=0.0))              # (the evening, through a window nobody sees)
        # two chandeliers, each three rings of glass rods, hanging from gilded coffers
        rods = [mesh.box(0.016, 0.10, 0.006).transformed(m3.translate(cx, -0.30 - 0.07 * k, -1.42) @ m3.rotate_y(a) @ m3.translate(0, 0, r))
                for cx in (-1.75, 1.75) for k, (r, n) in enumerate(((0.44, 44), (0.31, 32), (0.18, 20))) for a in np.linspace(0, math.tau, n, endpoint=False)]
        rings = [mesh.torus(r, 0.008, 48, 6).transformed(m3.translate(cx, -0.35 - 0.07 * k, -1.42)) for cx in (-1.75, 1.75) for k, r in enumerate((0.445, 0.315, 0.185))]
        self.ceiling(coffers((58, 34, 20), (214, 158, 78)), [(mesh.merge(rods), (255, 214, 160), 1.0), (mesh.merge(rings), (255, 190, 116), 0.5)], 1.5)

    def _fireplace(self, x: float) -> None:
        """A chimneypiece in steps of black marble and brass, with a fire in it."""
        z = WALL
        stone = Material("black marble", base_color_tex=self.tex(rgba(surfaces3d.marble((22, 24, 28), (226, 222, 214), 1024, 1024, 4, 0.8))), roughness=0.4, coat=1.0, coat_roughness=0.07)
        parts = []
        for k, (half, wide, high) in enumerate(((0.36, 0.13, 0.62), (0.49, 0.09, 0.78), (0.58, 0.07, 0.92))):
            deep = 0.24 - 0.06 * k
            parts += [block(wide, high, deep, x + s * (half + wide / 2), FLOOR, z + deep / 2, 0.006, 1) for s in (-1, 1)]
            parts.append(block(2 * half + 0.002, 0.13 - 0.02 * k, deep, x, FLOOR + high - 0.13 + 0.02 * k, z + deep / 2, 0.006, 1))
        parts.append(block(1.40, 0.045, 0.62, x, FLOOR, z + 0.31, 0.008, 1))
        self.put(mesh.merge(parts), stone)
        soot = Material("soot", base_color=(14, 10, 9), roughness=0.95)
        self.put(mesh.box(0.72, 0.50, 0.02).transformed(m3.translate(x, FLOOR + 0.29, z + 0.012)), soot)
        trim = [mesh.box(0.012, 0.50, 0.012).transformed(m3.translate(x + s * 0.366, FLOOR + 0.29, z + 0.245)) for s in (-1, 1)]
        trim.append(mesh.box(0.744, 0.012, 0.012).transformed(m3.translate(x, FLOOR + 0.545, z + 0.245)))
        for k, (half, high) in enumerate(((0.49, 0.62), (0.58, 0.78), (0.65, 0.92))):                       # a line of brass along every step, and reeds down the pillars
            deep = 0.243 - 0.06 * k
            trim += [mesh.box(0.006, high, 0.006).transformed(m3.translate(x + s * (half - 0.004), FLOOR + high / 2, z + deep)) for s in (-1, 1)]
            trim.append(mesh.box(2 * half, 0.006, 0.006).transformed(m3.translate(x, FLOOR + high - 0.004, z + deep)))
        trim += [mesh.box(0.005, 0.44, 0.008).transformed(m3.translate(x + s * (0.405 + 0.014 * i), FLOOR + 0.27, z + 0.242)) for s in (-1, 1) for i in range(5)]
        fender = [mesh.sweep([(x - 0.44, FLOOR + y, z + 0.30), (x - 0.44, FLOOR + y, z + 0.56), (x + 0.44, FLOOR + y, z + 0.56), (x + 0.44, FLOOR + y, z + 0.30)], 0.007, 8) for y in (0.07, 0.15)]
        fender += [mesh.sweep([(x + dx, FLOOR + 0.045, z + 0.56), (x + dx, FLOOR + 0.15, z + 0.56)], 0.004, 6) for dx in np.linspace(-0.40, 0.40, 9)]
        self.put(mesh.merge(trim + fender), self.brass)
        bark = Material("logs", base_color=(46, 26, 18), roughness=0.9, emissive=(255, 74, 14), emissive_strength=0.25)
        logs = [mesh.tube([(-0.24, 0.036, 0.036), (0.24, 0.042, 0.042)], 9).transformed(m3.translate(x + dx, FLOOR + y, z + dz) @ m3.rotate_y(a) @ m3.rotate_z(math.pi / 2 + b))
                for dx, y, dz, a, b in ((-0.02, 0.085, 0.10, 0.1, 0.02), (0.03, 0.085, 0.19, -0.14, 0.0))]
        self.put(mesh.merge(logs), bark)
        self.loose("log", mesh.tube([(-0.24, 0.036, 0.036), (0.24, 0.042, 0.042)], 9), replace(bark, casts_shadow=False))         # (the one on top never lies quite safely)
        flames = Material("flames", base_color=(0, 0, 0), alpha_mode="add", emissive=(255, 255, 255), emissive_strength=3.0, emissive_tex=self.tex(flame_picture(), repeat=False), double_sided=True, casts_shadow=False)
        card = mesh.MeshData([(-0.5, 0, 0), (0.5, 0, 0), (0.5, 1, 0), (-0.5, 1, 0)], [(0, 0, 1)] * 4, [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3])
        self.loose("flames", card, flames)
        self.flickering.append((len(self.lights), 0.09))
        self.lights += [PointLight((x, FLOOR + 0.26, z + 0.34), (255, 118, 40), 2.1, 3.2, soft=0.25, haze=0.7, seen=True)]

    def _gramophone(self, x: float, z: float, turn: float) -> None:
        """A cabinet with a gramophone on it, its horn open to the room."""
        wood = Material("cabinet", base_color_tex=self.tex(rgba(surfaces3d.veneer((60, 28, 14), (132, 74, 36), 8))), roughness=0.45, coat=1.0, coat_roughness=0.08)
        self.put(mesh.merge([block(0.46, 0.56, 0.44, y=0.03, r=0.01), block(0.50, 0.03, 0.48, y=0.0, r=0.006, steps=1), block(0.50, 0.025, 0.48, y=0.59, r=0.006, steps=1), block(0.36, 0.10, 0.36, y=0.615, r=0.012)]), wood, at(x, 0, z, turn))
        disc = Material("record", base_color=(16, 16, 18), roughness=0.42, metallic=0.35, brushed=0.85)
        self.put(lathe((0.722, 0.15), (0.727, 0.15), (0.7275, 0.0), sides=48), disc, at(x, 0, z, turn))
        label = Material("label", base_color=(176, 36, 32), roughness=0.6)
        self.put(lathe((0.7274, 0.045), (0.7285, 0.045), (0.7286, 0.0), sides=32), label, at(x, 0, z, turn))
        self.at_the_record = at(x, 0.7288, z, turn)
        self.loose("mark", mesh.box(0.066, 0.0006, 0.012), Material("mark", base_color=(240, 222, 180), roughness=0.6, casts_shadow=False))      # (by this you see that it turns)
        horn = [(0.0, 0.016), (0.10, 0.020), (0.20, 0.034), (0.28, 0.062), (0.34, 0.110), (0.375, 0.170), (0.385, 0.200)]
        petals = [mesh.ring(r, r, y, 48, 0.0, [1 + 0.07 * (r / 0.2) ** 2 * abs(math.sin(4 * a)) for a in np.linspace(0, math.tau, 48, endpoint=False)]) for y, r in horn]
        inside = [mesh.ring(r * 0.97, r * 0.97, y + 0.002, 48, 0.0, [1 + 0.07 * (r / 0.2) ** 2 * abs(math.sin(4 * a)) for a in np.linspace(0, math.tau, 48, endpoint=False)]) for y, r in reversed(horn)]
        place = at(x, 0, z, turn) @ m3.translate(0.0, 0.86, -0.12) @ m3.rotate_x(0.95)
        self.put(mesh.loft(petals + inside, caps=False), self.brass, place)
        self.put(mesh.sweep([(0.13, 0.735, 0.05), (0.14, 0.78, -0.02), (0.08, 0.83, -0.10), (0.0, 0.862, -0.12)], [0.006, 0.009, 0.012, 0.016], 10), self.brass, at(x, 0, z, turn))

    # ---------------------------------------------------------------- the winter garden
    def _garden(self) -> None:
        c, rg = surfaces3d.chequers(((226, 220, 204), (158, 156, 144)), ((44, 82, 68), (128, 166, 146)), 3, 1024, 4)
        self.floor(c, rg, 2.0, at_z=WALL + 3.75, planar_reflection=0.85, mirror=1)
        z = WALL
        plaster = Material("wall", base_color=(222, 214, 194), roughness=0.7)
        self.put(mesh.merge([block(WIDE, 0.36, 0.16, 0, FLOOR, z - 0.02, 0.012, 1), block(WIDE, 0.045, 0.24, 0, FLOOR + 0.36, z - 0.02, 0.012, 1)]), plaster)
        iron = Material("iron", base_color=(232, 236, 226), roughness=0.4)
        bars = [mesh.box(0.045, 1.9, 0.05).transformed(m3.translate(i * 0.92, FLOOR + 1.35, z - 0.02)) for i in range(-8, 9)]
        bars += [mesh.box(0.018, 1.9, 0.03).transformed(m3.translate((i + 0.5) * 0.92, FLOOR + 1.35, z - 0.02)) for i in range(-8, 8)]
        bars += [mesh.box(WIDE, 0.022, 0.03).transformed(m3.translate(0, FLOOR + y, z - 0.02)) for y in (0.80, 1.20, 1.60, 2.0)]
        self.put(mesh.merge(bars), iron)
        # the bars of the roof are over the camera's head: only their shadows are in the picture
        roof = Material("roof bars", shadow_only=True)
        self.put(mesh.merge([mesh.box(0.022, 0.03, 9.0).transformed(m3.translate(i * 0.92 - 1.1, 1.72, -1.0)) for i in range(-6, 7)] + [mesh.box(WIDE, 0.03, 0.022).transformed(m3.translate(0, 1.72, -4.5 + i * 0.8)) for i in range(10)]), roof)
        self.ceiling(*_glass_roof())
        self._outside()
        pot = Material("glazed pot", base_color=(30, 88, 104), roughness=0.5, coat=1.0, coat_roughness=0.06, rim=(140, 220, 230), rim_strength=0.05)
        clay = Material("clay pot", base_color=(178, 92, 58), roughness=0.62)
        for i, (x, far, size, which) in enumerate(((-2.45, -1.75, 1.25, pot), (-1.28, -1.98, 1.0, clay), (0.42, -1.98, 0.86, clay), (1.42, -1.96, 1.1, pot), (2.55, -1.65, 1.3, clay), (-2.62, -0.30, 1.05, clay), (2.72, 0.55, 1.1, pot))):
            self.palm(which, x, far, size, seed=i + 3, count=11)
        wicker = Material("wicker", base_color_tex=self.tex(wicker_picture()), normal_tex=self.relief(wicker_height(), 6.0), roughness=0.5, uv_scale=(5.0, 5.0), coat=0.5, coat_roughness=0.25)
        cushion = self._linen((214, 98, 66))
        self._wicker(wicker, cushion, at(-0.72, 0, -1.52, 24), at(1.86, 0, -1.62, -34))
        self.seat_of_the_cat = (-0.72, 0.402, -1.50, 24)
        white = Material("white top", base_color_tex=self.tex(rgba(surfaces3d.marble((232, 228, 218), (120, 122, 124), 512, 512, 14, 0.7))), roughness=0.4, uv_scale=(1.6, 1.6), coat=1.0, coat_roughness=0.08)
        self.side_table(white, at(-0.02, 0, -1.60), high=0.52, wide=0.21)
        self._tea(-0.02, 0.52, -1.60)

    def _outside(self) -> None:
        """The lawn beyond the glass, with clipped hedges and a gravel path."""
        px = 512
        x = np.arange(px, dtype=F32)[None] / px
        grass = mix(np.ones((px, px, 3), F32) * colour((92, 138, 50)), colour((140, 176, 74)), 0.6 * procedural.fbm(px, px, 40, 4, seed=5) + 0.4 * np.broadcast_to(np.floor(x * 8) % 2, (px, px)))
        lawn = Material("lawn", base_color_tex=self.tex(rgba(grass)), roughness=0.95, fur=0.05, layers=8, hairs=30.0, combed=0.35)
        data = mesh.plane(40, 16)
        data.uvs = np.asarray(data.positions)[:, (0, 2)] / 4.0
        self.put(data, lawn, m3.translate(0, FLOOR - 0.35, WALL - 8.1))
        leaves = mix(np.ones((256, 256, 3), F32) * colour((26, 70, 28)), colour((92, 146, 58)), procedural.fbm(256, 256, 40, 3, seed=9))
        hedge = Material("hedge", base_color_tex=self.tex(rgba(leaves)), roughness=0.8, uv_scale=(2.0, 2.0), fur=0.055, layers=12, hairs=34.0, combed=0.2)
        self.put(mesh.rounded_box(1.9, 0.7, 0.5, 0.12, 3), hedge, *[m3.translate(x_, FLOOR, WALL - 1.9) for x_ in (-9.2, -6.9, -4.6, -2.3, 2.3, 4.6, 6.9, 9.2)])
        self.put(mesh.sphere(0.42, 24, 16), hedge, *[m3.translate(x_, FLOOR + 0.05, WALL - 1.6) for x_ in (-1.0, 1.0)])
        stones = procedural.fbm(256, 256, 48, 2, seed=15)
        gravel = Material("gravel", base_color_tex=self.tex(rgba(colour((222, 204, 168)) * (0.62 + 0.5 * stones)[..., None])), normal_tex=self.relief(stones, 5.0), roughness=0.95)
        data = mesh.plane(1.1, 14.0)
        data.uvs = np.asarray(data.positions)[:, (0, 2)] / 0.8
        self.put(data, gravel, m3.translate(0, FLOOR - 0.30, WALL - 7.4))

    def _wicker(self, wicker: Material, cushion: Material, *places) -> None:
        """A cane chair with a fan for a back."""
        a = np.linspace(math.pi * 0.0, math.pi, 25)
        back = [(0.34 * math.cos(t) * 1.02, 0.42 + 0.44 * math.sin(t), -0.30) for t in a]
        outline = [(0.33 * math.cos(t), 0.36 + 0.46 * math.sin(t)) for t in a]
        faces, edge = mesh.extrude(outline, 0.022, 0.004)
        parts = [faces.transformed(m3.translate(0, 0, -0.32)), edge.transformed(m3.translate(0, 0, -0.32)), mesh.sweep(back, 0.020, 8), block(0.64, 0.16, 0.60, y=0.16, r=0.04, steps=3)]
        for s in (-1, 1):
            parts.append(mesh.sweep([(s * 0.33, 0.52, -0.30), (s * 0.35, 0.50, 0.0), (s * 0.34, 0.47, 0.24), (s * 0.32, 0.30, 0.29)], 0.026, 8))
            parts += [mesh.sweep([(s * 0.29, 0.18, z), (s * 0.30, 0.0, z * 1.05)], 0.018, 8) for z in (-0.26, 0.26)]
        self.put(mesh.merge(parts), wicker, *places)
        for i, place in enumerate(places):
            pad, cord = furniture3d.seat_pad(seed=i + 3)
            self.put(pad, cushion, place @ m3.translate(0, 0.305, 0.01))
            self.put(cord, replace(cushion, name="cushion's cord", base_color=tuple(min(255, int(c * 0.6 + 100)) for c in cushion.base_color)), place @ m3.translate(0, 0.305, 0.01))

    def _linen(self, tone) -> Material:
        """The cloth of a garden cushion."""
        return Material("cushion", base_color=tone, normal_tex=self.relief(surfaces3d.weave(), 1.4), roughness=0.9, uv_scale=(7.0, 7.0), sheen=(255, 236, 210), sheen_strength=0.16, sheen_roughness=0.5)

    def _tea(self, x: float, y: float, z: float) -> None:
        china = Material("china", base_color=(244, 240, 230), roughness=0.4, coat=1.0, coat_roughness=0.05)
        pot = [mesh.tube([(0.0, 0.026, 0.026), (0.006, 0.030, 0.030), (0.03, 0.045, 0.045), (0.055, 0.042, 0.042), (0.072, 0.026, 0.026), (0.078, 0.024, 0.024), (0.084, 0.010, 0.010), (0.092, 0.008, 0.008), (0.096, 0.002, 0.002)], 24),
               mesh.sweep([(0.036, 0.03, 0), (0.062, 0.040, 0), (0.072, 0.066, 0)], [0.010, 0.007, 0.005], 8), mesh.sweep([(-0.036, 0.055, 0), (-0.066, 0.058, 0), (-0.068, 0.028, 0), (-0.040, 0.022, 0)], 0.004, 8)]
        cup = [lathe((0, 0.034), (0.003, 0.040), (0.006, 0.042), (0.0065, 0.0), sides=24), lathe((0.006, 0.014), (0.010, 0.020), (0.030, 0.030), (0.032, 0.028), (0.014, 0.017), (0.013, 0.0), sides=24)]
        self.put(mesh.merge(pot), china, at(x, y, z, 30))
        self.put(mesh.merge(cup), china, at(x - 0.10, y, z + 0.09), at(x + 0.11, y, z + 0.06))

    # ---------------------------------------------------------------- the midnight room
    def _midnight(self) -> None:
        c = surfaces3d.marble((34, 38, 58), (120, 134, 182), 1024, 1024, 11, 0.55)
        y, x = np.mgrid[0:1024, 0:1024].astype(F32) / 1024
        d = np.minimum(np.abs((x + y) % 0.5 - 0.25), np.abs((x - y) % 0.5 - 0.25))            # a lattice of steel in the marble
        inlay = np.clip(0.5 - (d - 0.0022) * 1024 * 0.7, 0, 1)
        c = mix(c, colour((150, 164, 196)), inlay)
        w, dd = WIDE, 7.5
        data = mesh.plane(w, dd)
        data.uvs = np.asarray(data.positions)[:, (0, 2)] / 2.2
        self.put(data, Material("floor", base_color_tex=self.tex(rgba(c)), metal_rough_tex=self.tex(surfaces3d.surface(inlay, 0.10 + 0.12 * inlay), srgb=False), roughness=1.0, metallic=1.0, planar_reflection=0.9, mirror=1), m3.translate(0, FLOOR, WALL + dd / 2 - 0.30))
        self.rug(((24, 28, 70), (50, 64, 134), (176, 190, 226)), 7, (4.3, 2.4))
        self._skyline()
        z = WALL - 0.30
        steel = [mesh.box(0.06, 2.6, 0.08).transformed(m3.translate(i * 1.25, FLOOR + 1.25, z)) for i in range(-6, 7)]
        steel += [mesh.box(WIDE, 0.07, 0.10).transformed(m3.translate(0, FLOOR + 0.035, z)), mesh.box(WIDE, 0.03, 0.05).transformed(m3.translate(0, FLOOR + 0.95, z))]
        self.put(mesh.merge(steel), self.brass)
        plush = (0.70 + 0.55 * procedural.fbm(512, 512, 7, 4, seed=17))[..., None] * colour((30, 38, 118))              # (stroked this way here, and that way there)
        velvet = Material("velvet", base_color_tex=self.tex(rgba(plush)), roughness=0.95, uv_scale=(1.4, 1.4), sheen=(128, 150, 255), sheen_strength=0.85, sheen_roughness=0.30)
        self.armchair(velvet, at(0.98, 0, -1.52, -26), at(2.12, 0, -1.40, -50))
        self.seat_of_the_cat = (0.98, 0.395, -1.48, -26)
        top = Material("table top", base_color=(16, 18, 30), roughness=0.4, coat=1.0, coat_roughness=0.05)
        self.side_table(top, at(1.58, 0, -1.72), at(-2.45, 0, 0.30))
        self.lamp(1.58, 0.56, -1.72)
        self.lamp(-2.45, 0.56, 0.30, power=0.8)
        self._piano(-1.25, -1.42)
        bars = [mesh.box(1.5 - 0.34 * k, 0.03, 0.022).transformed(m3.translate(cx, -0.05 - 0.05 * k, -1.35 + s * (0.06 + 0.075 * k))) for cx in (-1.9, 1.9) for k in range(3) for s in (-1, 1)]
        self.ceiling(coffers((14, 18, 40), (120, 140, 196)), [(mesh.merge(bars), (190, 212, 255), 1.0)], 2.0)
        self.lights.append(PointLight((-1.75, 0.75, -1.05), self.look.lamp[0], 1.1, 2.6, soft=0.25, haze=0.0))        # (a lamp for the pianist, just over the picture's edge)

    def _piano(self, x: float, z: float) -> None:
        """A grand piano with its lid up."""
        black = Material("piano", base_color=(10, 11, 18), roughness=0.4, coat=1.0, coat_roughness=0.045, rim=(120, 150, 255), rim_strength=0.12, rim_power=3.0)
        t = np.linspace(0, 1, 30)[1:-1]
        tail = [(-0.60 + 0.02, 0.0), (0.62, 0.0), (0.62, 0.42)]
        curve = [(0.62 - 0.52 * (3 * k * k - 2 * k ** 3), 0.42 + 0.72 * k) for k in t]
        end = [(0.10 - 0.66 * math.sin(a) * 0.5 - 0.0, 1.14 + 0.22 * math.sin(a) - 0.0) for a in np.linspace(0, math.pi, 12)[1:-1]]
        outline = tail + curve + end + [(-0.58, 1.10)]
        faces, edge = mesh.extrude(outline, 0.26, 0.008)
        lay = m3.translate(0, 0.86, 0) @ m3.rotate_x(-math.pi / 2) @ m3.translate(0, 0, -0.26)
        place = at(x, 0, z, 64)
        self.put(mesh.merge([faces, edge]).transformed(lay), black, place)
        lid, rim = mesh.extrude(outline, 0.018, 0.004)
        hinge = m3.translate(-0.58, 0.885, 0) @ m3.rotate_z(0.72) @ m3.translate(0.58, 0, 0) @ m3.rotate_x(-math.pi / 2)
        self.put(mesh.merge([lid, rim]).transformed(hinge), black, place)
        gold = Material("piano's frame", base_color=(214, 164, 82), metallic=1.0, roughness=0.34)
        inner = [(px * 0.90, 0.10 + pz * 0.88) for px, pz in outline]
        plate, _e = mesh.extrude(inner, 0.004)
        self.put(plate.transformed(m3.translate(0, 0.8605, 0) @ m3.rotate_x(-math.pi / 2)), gold, place)
        strings = [mesh.box(0.0025, 0.0025, long).transformed(m3.translate(dx, 0.868, -0.20 - long / 2)) for dx, long in zip(np.linspace(-0.46, 0.50, 30), np.linspace(0.98, 0.26, 30), strict=True)]
        self.put(mesh.merge(strings), Material("strings", base_color=(226, 214, 190), metallic=1.0, roughness=0.3), place)
        ivory = Material("keys", base_color=(240, 236, 224), roughness=0.25)
        self.put(mesh.merge([block(1.16, 0.10, 0.20, 0.01, 0.62, 0.09, 0.008, 1), *(lathe((0, 0.03), (0.02, 0.034), (0.10, 0.026), (0.60, 0.050)).transformed(m3.translate(px, 0, pz)) for px, pz in ((-0.46, -0.05), (0.48, -0.05), (-0.18, -1.05)))]), black, place)
        self.loose("key", mesh.box(0.0205, 0.012, 0.13).transformed(m3.translate(0, 0, 0.065)), replace(ivory, casts_shadow=False))
        self.keys_at = np.stack([place @ m3.translate(-0.49 + i * 0.0222, 0.728, 0.040) for i in range(life3d.KEYS)]).astype(F32)
        self.put(mesh.merge([mesh.box(0.012, 0.016, 0.080).transformed(m3.translate(-0.479 + i * 0.0222, 0.738, 0.080)) for i in range(44) if i % 7 not in (2, 6)]), black, place)
        # the lid's prop, a desk with the music open on it, a strip of brass along its case, and the pedals
        prop = [mesh.sweep([(0.54, 0.875, -0.62), (0.36, 1.60, -0.50)], 0.008, 8), *(mesh.box(w_, 0.006, 0.010).transformed(m3.translate(0.01, y_, 0.006)) for w_, y_ in ((1.22, 0.845), (1.22, 0.625)))]
        prop += [mesh.rounded_box(0.026, 0.008, 0.10, 0.003, 1).transformed(m3.translate(dx, 0.06, 0.10)) for dx in (-0.05, 0.01, 0.07)]
        self.put(mesh.merge(prop), gold, place)
        self.put(mesh.merge([mesh.rounded_box(0.72, 0.20, 0.014, 0.005, 1).transformed(m3.translate(0.02, 0.97, -0.13) @ m3.rotate_x(-0.28)), block(0.20, 0.52, 0.05, 0.01, 0.07, 0.03, 0.01, 1)]), black, place)
        pages = [mesh.rounded_box(0.17, 0.205, 0.003, 0.001, 1).transformed(m3.translate(0.02 + s * 0.088, 0.985, -0.113) @ m3.rotate_x(-0.28) @ m3.rotate_y(-s * 0.10)) for s in (-1, 1)]
        self.put(mesh.merge(pages), Material("music", base_color=(240, 232, 212), roughness=0.9, translucency=0.2), place)
        velvety = Material("piano's stool", base_color=(26, 32, 96), roughness=0.95, sheen=(128, 150, 255), sheen_strength=0.7)
        self.put(furniture3d.cushion(0.60, 0.09, 0.31, furniture3d.buttons_on(0.60, 0.31, 4, 2), "y", 0.014, 0.012, n=30).transformed(m3.translate(0.02, 0.475, 0.52)), velvety, place)
        self.put(mesh.merge([block(0.62, 0.035, 0.32, 0.02, 0.405, 0.52, 0.010, 2), *(lathe((0, 0.014), (0.42, 0.022)).transformed(m3.translate(0.02 + sx * 0.26, 0, 0.52 + sz * 0.12)) for sx in (-1, 1) for sz in (-1, 1))]), black, place)

    def _skyline(self) -> None:
        """The city far below the windows, all its lights on."""
        stone, light = surfaces3d.city(5)
        tower = Material("towers", base_color_tex=self.tex(stone), roughness=0.7, emissive=(255, 255, 255), emissive_strength=1.5, emissive_tex=self.tex(light), casts_shadow=False)
        rng = np.random.default_rng(12)
        data = mesh.box(1.0, 1.0, 1.0)
        # its sides show the windows, its roof the dark corner between them
        up = np.abs(np.asarray(data.normals)[:, 1]) > 0.5
        data.uvs[up] = 0.002
        data = mesh.MeshData(data.positions, data.normals, data.uvs, data.indices)
        places, tints = [], []
        for i in range(-13, 14):
            for j in range(12):
                x, z = i * 15 + rng.uniform(-3, 3), -26 - j * 15 + rng.uniform(-3, 3)
                w, d, h = rng.uniform(8, 11.5), rng.uniform(8, 11.5), rng.uniform(10, 34) * (1.0 + 0.6 * (rng.random() < 0.16))
                places.append(m3.translate(x, -92 + h / 2, z) @ m3.scale(w, h, d))
                k = rng.uniform(0.6, 1.25)
                tints.append((k, k, k * rng.uniform(0.9, 1.1), 1.0))
        top = sorted(((m[1, 3] + m[1, 1] / 2, m[0, 3], m[2, 3]) for m in places if -130 < m[2, 3] < -80 and abs(m[0, 3]) < 75), reverse=True)[:9]
        self.beacons = np.stack([m3.translate(x, y + 0.9, z) @ m3.scale(0.34) for y, x, z in top]).astype(F32)
        self.many.append((data, tower, np.stack(places), np.float32(tints), {}))
        # the streets between them are rivers of light
        px = 512
        y, x = np.mgrid[0:px, 0:px].astype(F32) / px
        lane = np.exp(-(np.minimum(np.abs(x - 0.5), np.abs(y - 0.5)) / 0.030) ** 2)
        cars = rough(px, px, 60, 2, 3) ** 3
        glow = np.clip(lane * (0.35 + 2.2 * cars), 0, 1)[..., None] * F32((1.0, 0.62, 0.30))
        street = Material("streets", base_color=(8, 8, 14), roughness=0.9, emissive=(255, 255, 255), emissive_strength=1.6, emissive_tex=self.tex(rgba(glow)), casts_shadow=False)
        data = mesh.plane(420, 240)
        data.uvs = np.asarray(data.positions)[:, (0, 2)] / 15.0 + np.float32((0.0, 26 / 15 + 0.5))
        self.put(data, street, m3.translate(0, -92, -130))

    # ---------------------------------------------------------------- the terrace
    def _terrace(self) -> None:
        c, height = surfaces3d.paving(((150, 122, 92), (206, 176, 138)), 6)
        self.floor(c, 0.66, 1.5, normal=self.tex(textures.normal_map_from_height(height, 2.4), srgb=False), size=(WIDE, 7.0), at_z=WALL + 3.5)
        grit = procedural.fbm(256, 256, 12, 5, seed=19)
        stone = Material("balustrade", base_color_tex=self.tex(rgba(colour((232, 212, 180)) * (0.84 + 0.20 * grit)[..., None])), normal_tex=self.relief(procedural.fbm(256, 256, 40, 3, seed=20), 2.0), roughness=0.8, uv_scale=(2.0, 2.0))
        z = WALL + 0.12
        self.put(mesh.merge([block(WIDE, 0.10, 0.26, 0, FLOOR, z, 0.015, 1), block(WIDE, 0.075, 0.28, 0, FLOOR + 0.70, z, 0.02, 2)]), stone)
        self.put(lathe((0.10, 0.050), (0.13, 0.050), (0.15, 0.030), (0.19, 0.034), (0.28, 0.066), (0.34, 0.060), (0.46, 0.028), (0.60, 0.024), (0.64, 0.044), (0.70, 0.050), sides=16), stone,
                 *[at(x, 0, z) for x in np.arange(-39, 40) * 0.195 if abs(((x + 0.8) % 1.6) - 0.8) > 0.14])
        posts = [i * 1.6 for i in range(-5, 6)]
        self.put(mesh.merge([block(0.24, 0.82, 0.30, r=0.012, steps=1), block(0.29, 0.05, 0.35, y=0.80, r=0.012, steps=1)]), stone, *[at(x, 0, z) for x in posts])
        # a lantern on every other post
        for x in (-3.2, 0.0, 3.2):
            self._lantern(x, 0.85, z)
        self._sea()
        pot = Material("terracotta", base_color=(186, 96, 60), roughness=0.65)
        for i, (x, far, size) in enumerate(((-2.45, -1.55, 1.15), (2.45, -1.55, 1.15), (0.0, -1.78, 0.75))):
            self.palm(pot, x, far, size, seed=i + 21, count=12)
        wicker = Material("wicker", base_color_tex=self.tex(wicker_picture()), normal_tex=self.relief(wicker_height(), 6.0), roughness=0.5, uv_scale=(5.0, 5.0), coat=0.5, coat_roughness=0.25)
        cushion = self._linen((34, 74, 146))
        self._wicker(wicker, cushion, at(-1.20, 0, -1.42, 28), at(1.20, 0, -1.42, -28))
        self.seat_of_the_cat = (-1.20, 0.402, -1.40, 28)
        top = Material("table top", base_color=(232, 224, 206), roughness=0.3)
        self.side_table(top, at(-0.62, 0, -1.62), high=0.50, wide=0.19)
        self._drinks(-0.62, 0.50, -1.62)

    def _lantern(self, x: float, y: float, z: float) -> None:
        tone = self.look.lamp[0]
        frame = [block(0.13, 0.014, 0.13, y=0.0, r=0.004, steps=1), block(0.13, 0.014, 0.13, y=0.20, r=0.004, steps=1), lathe((0.214, 0.075), (0.245, 0.030), (0.262, 0.012), sides=4)]
        frame += [mesh.box(0.008, 0.20, 0.008).transformed(m3.translate(a * 0.058, 0.107, b * 0.058)) for a in (-1, 1) for b in (-1, 1)]
        self.put(mesh.merge(frame), self.brass, at(x, y, z))
        glow = Material("lantern", base_color=(255, 230, 190), roughness=0.4, emissive=tone, emissive_strength=2.6, casts_shadow=False)
        self.put(lathe((0.014, 0.036), (0.10, 0.040), (0.17, 0.030), sides=16), glow, at(x, y, z))
        self.flickering.append((len(self.lights), 0.10))
        self.lights.append(PointLight((x, FLOOR + y + 0.12, z + 0.05), tone, 0.9 * self.look.lamp[1], 2.4, soft=0.12, haze=0.8, seen=True))

    def _drinks(self, x: float, y: float, z: float) -> None:
        glass = Material("glass", base_color=(255, 250, 244), alpha=0.25, alpha_mode="blend", roughness=0.03, casts_shadow=False, rim=(255, 230, 200), rim_strength=0.6)
        red = Material("a drink", base_color=(226, 70, 28), roughness=0.05, emissive=(226, 60, 20), emissive_strength=0.25)
        places = [at(x - 0.05, y, z + 0.05), at(x + 0.07, y, z - 0.03)]
        self.put(lathe((0, 0.030), (0.003, 0.028), (0.006, 0.004), (0.055, 0.004), (0.065, 0.018), (0.100, 0.042), sides=24), glass, *places)
        self.put(lathe((0.062, 0.012), (0.090, 0.034), (0.0905, 0.0), sides=24), red, *places)

    def _sea(self) -> None:
        """The bay far below, with the last of the sun on it, and boats coming home."""
        h = surfaces3d.ripples(512, 4)
        water = Material("sea", base_color=(40, 70, 118), roughness=0.24, normal_tex=self.tex(textures.normal_map_from_height(h, 5.0), srgb=False), casts_shadow=False)
        data = mesh.plane(420, 300)
        data.uvs = np.asarray(data.positions)[:, (0, 2)] / 11.0
        self.loose("sea", data, water)
        hull = Material("hull", base_color=(238, 230, 214), roughness=0.5, casts_shadow=False)
        sail = Material("sail", base_color=(255, 236, 206), roughness=0.8, double_sided=True, translucency=0.5, casts_shadow=False)
        self.loose("hull", mesh.loft([[(x, y0, zz * w) for x, zz in ((-1.6 * k, 0.0), (-0.9 * k, 0.45), (0.6, 0.5), (1.4, 0.35), (1.4, -0.35), (0.6, -0.5), (-0.9 * k, -0.45))] for y0, k, w in ((0.0, 0.8, 0.7), (0.5, 1.0, 1.0))]), hull)
        self.loose("sail", mesh.MeshData([(0.1, 0.8, 0), (1.5, 0.8, 0.25), (0.1, 5.0, 0.1), (-0.1, 0.8, 0), (-1.5, 0.7, 0.15), (-0.05, 4.2, 0.1)], [(0, 0.196, 0.9806)] * 6, [(0, 1), (1, 1), (0, 0)] * 2, [0, 1, 2, 3, 5, 4]), sail)


# ---------------------------------------------------------------------------- pictures only rooms need
def coffers(ground, gilt, px: int = 256) -> np.ndarray:
    """A square of a ceiling that is set in steps, a line of gilt along each: as bright as it is seen."""
    y, x = np.mgrid[0:px, 0:px].astype(F32) / px
    d = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))                    # how far from the edge
    c = colour(ground) * (0.35 + 0.65 * np.floor(np.clip(d / 0.5, 0, 1) * 5) / 4)[..., None] ** 1.5
    lines = np.clip(sum(np.exp(-((d - k) / 0.006) ** 2) for k in (0.02, 0.10, 0.20, 0.30)), 0, 1)
    return mix(c, colour(gilt), lines * 0.8)


def _glass_roof() -> tuple:
    """The sky, and clouds, through the panes of a glass roof: (its picture, lamps, how bright they are)."""
    px = 512
    y, x = np.mgrid[0:px, 0:px].astype(F32) / px
    clouds = procedural.fbm(px, px, 3, 5, seed=16)
    c = mix(np.ones((px, px, 3), F32) * colour((128, 178, 222)), colour((255, 252, 244)), step(0.42, 0.72, clouds))
    bar = lambda v, n, half: np.minimum((v * n) % 1.0, 1 - (v * n) % 1.0) / n < half  # noqa: E731
    iron = bar(x, 2, 0.022) | bar(y, 2, 0.022) | bar(x, 6, 0.006) | bar(y, 6, 0.006)
    return np.where(iron[..., None], colour((60, 74, 66)), c), [], 1.0


def flame_picture(px: int = 128) -> np.ndarray:
    """A tongue of fire on black."""
    y, x = np.mgrid[0:px, 0:px].astype(F32) / px
    up = 1 - y
    wob = (rough(px, px, 4, 3, 5) - 0.5) * 0.5 * up
    half = 0.40 * np.clip(np.sin(np.clip(up * 0.92 + 0.10, 0, 1) * math.pi), 0, 1) ** 0.8 * (1 - up * 0.5)
    d = np.abs(x - 0.5 + wob) / np.maximum(half, 1e-3)
    k = np.clip(1 - d, 0, 1) * step(0.0, 0.10, up) * step(1.0, 0.55, up)
    c = np.stack([np.clip(k * 2.2, 0, 1), np.clip(k * 1.5 - 0.18, 0, 1) * 0.86, np.clip(k * 1.2 - 0.62, 0, 1)], axis=-1)
    return rgba(c, k)


def wicker_height(px: int = 128) -> np.ndarray:
    """Cane woven over and under: how it stands up, 0-1."""
    y, x = np.mgrid[0:px, 0:px].astype(F32) / px * 4
    over = ((np.floor(x) + np.floor(y)) % 2 == 0)
    across, along = np.where(over, y % 1.0, x % 1.0), np.where(over, x % 1.0, y % 1.0)
    return np.sqrt(np.clip(1 - (across * 2 - 1) ** 2, 0, 1)) * (0.55 + 0.45 * np.sin(along * math.pi))


def wicker_picture(px: int = 128) -> np.ndarray:
    """And how it looks: every cane a little different from the next."""
    cane = np.random.default_rng(4).uniform(0.82, 1.12, (4, 4)).astype(F32)
    i = (np.arange(px) * 4 // px)
    return rgba(np.clip(colour((226, 190, 132)) * ((0.22 + 0.78 * wicker_height(px)) * cane[i][:, i])[..., None], 0, 1))

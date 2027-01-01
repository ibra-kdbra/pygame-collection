"""The three houses of the Glasshouse: the floor that the serpent lives on, the edge round it, and what grows beyond.

Metres, with the middle of the floor at the origin, x to the right and z towards the camera. What stands beyond the edge is only seen in
a narrow strip on a usual screen, and all of it on a tall or a wide one: so the beds go on for a few metres on every side.

The roof is never in the picture, but its shadow is: iron ribs and glazing bars, and the crowns of palms that stand outside of it.
"""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.material import Material
from . import art3d, plants3d
from . import surfaces3d as sf
from .art3d import CELL, DEEP, KERB, RISE, WIDE
from .layouts import COLS, ROWS

F32 = np.float32
ROOF = 3.3                                           # how high it is
BEYOND = 7.6                                         # how far the beds go on


def at(x: float, y: float, z: float, turn: float = 0.0, size: float = 1.0) -> np.ndarray:
    return m3.translate(x, y, z) @ m3.rotate_y(turn) @ m3.scale(size)


def laid(data: mesh.MeshData, span: float = 1.0) -> mesh.MeshData:
    """The same shape with a picture laid over it from the front, the sides and above, ``span`` metres of it to a repeat."""
    p, n = np.asarray(data.positions, F32), np.asarray(data.normals, F32)
    a = np.abs(n)
    side, flat = (a[:, 0] > a[:, 1]) & (a[:, 0] > a[:, 2]), (a[:, 1] >= a[:, 0]) & (a[:, 1] > a[:, 2])
    u = np.where(side, -p[:, 2] * np.sign(n[:, 0]), p[:, 0])
    v = np.where(flat, p[:, 2], -p[:, 1])
    return mesh.MeshData(p, n, np.stack([u, v], axis=1) / span, data.indices)


def block(x0: float, x1: float, z0: float, z1: float, low: float, high: float, r: float = 0.016) -> mesh.MeshData:
    return mesh.rounded_box(x1 - x0, high - low, z1 - z0, r, 2).transformed(m3.translate((x0 + x1) / 2, (low + high) / 2, (z0 + z1) / 2))


# ---------------------------------------------------------------------------- the edge
def kerb(rng, wide: float = KERB, rise: float = RISE, low: float = -0.05) -> mesh.MeshData:
    """Long stones all round the floor, each a little different, with a square one at every corner. Their inner side is the rules' own: what
    touches it is dead."""
    out = []

    def stone(x0, x1, z0, z1):
        gap, up = 0.004, rng.uniform(-0.006, 0.006)
        shade = rng.uniform(0.90, 1.06)
        out.append(block(x0 + gap, x1 - gap, z0 + gap, z1 - gap, low, rise + up, 0.020).shaded(shade))

    for s in (-1, 1):
        for line, along in ((WIDE, True), (DEEP, False)):
            n = round(2 * line / 0.75)
            cuts = np.linspace(-line, line, n + 1)
            cuts[1:-1] += rng.uniform(-0.08, 0.08, n - 1)
            for a, b in zip(cuts[:-1], cuts[1:], strict=True):
                near, far = sorted((s * (DEEP if along else WIDE), s * ((DEEP if along else WIDE) + wide)))
                stone(*((a, b, near, far) if along else (near, far, a, b)))
        for t in (-1, 1):
            x, z = sorted((s * WIDE, s * (WIDE + wide))), sorted((t * DEEP, t * (DEEP + wide)))
            stone(*x, *z)
    return laid(mesh.merge(out), 0.8)


def beds(high: float = 0.05, hills: float = 0.10, seed: int = 3) -> mesh.MeshData:
    """The ground beyond the edge."""
    n = 110
    x, z = np.meshgrid(np.linspace(-WIDE - BEYOND, WIDE + BEYOND, n), np.linspace(-DEEP - BEYOND, DEEP + BEYOND, n))
    from ...engine.procedural import noise3

    bump = noise3(np.stack([x.ravel() * 1.4, np.zeros(n * n), z.ravel() * 1.4], axis=1), 3, seed=seed).reshape(n, n)
    inside = (np.abs(x) < WIDE + 0.12) & (np.abs(z) < DEEP + 0.12)
    y = np.where(inside, -0.25, high + hills * (bump - 0.3))
    pos = np.stack([x, y, z], axis=-1).reshape(-1, 3)
    return mesh.MeshData(pos, None, np.stack([x, z], axis=-1).reshape(-1, 2) / 1.1, mesh._grid_indices(n - 1, n - 1)[:, [0, 2, 1, 3, 5, 4]].reshape(-1))


# ---------------------------------------------------------------------------- the roof, of which only the shadow is seen
def roof() -> mesh.MeshData:
    """Ribs from front to back and purlins across. (The bars between the panes would only make the floor harder to read.)"""
    out = []
    for i in range(-5, 6):
        out.append(mesh.box(0.085, 0.05, 16.0).transformed(m3.translate(i * 2.1 + 0.35, ROOF, 0)))
    for j in range(-4, 5):
        out.append(mesh.box(20.0, 0.03, 0.045).transformed(m3.translate(0, ROOF, j * 1.9 + 0.5)))
    return mesh.merge(out)


# ---------------------------------------------------------------------------- a house
class Kit:
    """The materials and shapes of one house, painted when it is made."""

    def __init__(self, ctx, house: str):
        self.ctx, self.house, self.look = ctx, house, art3d.LOOKS[house]
        self.pictures, self.shapes, self.made = [], [], {}

    def tex(self, picture, **kw):
        from ...engine.textures import Later

        self.pictures.append(Later(self.ctx, picture, **{"repeat": True, "bleed": False, **kw}))
        return self.pictures[-1]

    def skin(self, name: str, s=None, **kw) -> Material:
        if name not in self.made:
            glow = {} if s.glow is None else dict(emissive_tex=self.tex(s.glow))
            self.made[name] = Material(name, metallic=1.0, roughness=1.0, base_color_tex=self.tex(s.colour), metal_rough_tex=self.tex(s.surface, srgb=False),
                                       normal_tex=self.tex(s.normal, srgb=False), **{**glow, **kw})
        return self.made[name]

    def leaf(self, name: str, s=None, **kw) -> Material:
        """Leaves are cut out of their picture, are seen from both sides, let light through and move in the air."""
        if name not in self.made:
            glow = {} if s.glow is None else dict(emissive_tex=self.tex(s.glow, repeat=False))
            self.made[name] = Material(name, metallic=1.0, roughness=1.0, base_color_tex=self.tex(s.colour, repeat=False, bleed=True), metal_rough_tex=self.tex(s.surface, srgb=False, repeat=False),
                                       normal_tex=self.tex(s.normal, srgb=False, repeat=False), alpha_mode="mask", double_sided=True, **{**dict(translucency=0.55, sway=0.03), **glow, **kw})
        return self.made[name]

    def plain(self, name: str, colour, rough: float = 0.6, **kw) -> Material:
        if name not in self.made:
            self.made[name] = Material(name, base_color=colour, roughness=rough, **kw)
        return self.made[name]

    def shape(self, data: mesh.MeshData) -> mesh.Mesh:
        self.shapes.append(mesh.Mesh(self.ctx, data))
        return self.shapes[-1]


class House:
    """One of the three, built and planted. ``draw`` queues it."""

    def __init__(self, ctx, house: str):
        self.kit = kit = Kit(ctx, house)
        self.look, self.house = kit.look, house
        self.things: list = []                       # (shape, material, where): the same in every frame
        self.many: list = []                         # (shape, material, [where], what the renderer remembers of them)
        self.lamps: list = []                        # what shines by itself: (x, y, z, colour)
        self.under: list = []                        # and lamps under the water: (x, y, z)
        self.pots = self.water = None
        self.rng = np.random.default_rng({"palm": 7, "lily": 11, "night": 23}[house])
        self.green = kit.leaf("a fruit's leaf", sf.striped(dark=(30, 104, 40), light=(120, 180, 80), under=(60, 120, 40)), sway=0.0)
        {"palm": palm, "lily": lily, "night": night}[house](self)

    def put(self, data: mesh.MeshData, skin: Material, where=None) -> None:
        self.things.append((self.kit.shape(data), skin, where))

    def plant(self, made: dict, skins: dict, spots) -> None:
        """The same plant in many places: (x, y, z, turn, size) each."""
        where = [at(*s) for s in aside(made, spots)]
        if where:
            for part, data in made.items():
                self.many.append((self.kit.shape(data), skins[part], np.array(where, F32), {}))

    def draw(self, r, clock: float = 0.0) -> None:
        if self.water is not None:
            self.water.uv_shift = (clock * 0.013, clock * 0.008)
        for shape, skin, where in self.things:
            r.draw(shape, skin, where)
        for shape, skin, where, kept in self.many:
            r.draw_instanced(shape, skin, where, still=kept)

    @property
    def kept(self) -> list:
        return [*self.kit.pictures, *self.kit.shapes]

    def release(self) -> None:
        for thing in self.kept:
            thing.release()


# ---------------------------------------------------------------------------- where things grow
def scattered(rng, count: int, near: float, far: float, apart: float, sides: str = "nsew", taken=None) -> list:
    """Places in the beds, between ``near`` and ``far`` metres from the edge of the floor, and at least ``apart`` from each other: (x, z, how far)."""
    taken = [] if taken is None else taken
    out, tries = [], 0
    while len(out) < count and tries < count * 60:
        tries += 1
        x, z = rng.uniform(-WIDE - far, WIDE + far), rng.uniform(-DEEP - far, DEEP + far)
        dx, dz = abs(x) - WIDE, abs(z) - DEEP
        off = max(dx, dz) if min(dx, dz) < 0 else math.hypot(dx, dz)
        if not near <= off <= far:
            continue
        side = ("n" if z < 0 else "s") if dz > dx else ("w" if x < 0 else "e")
        if side not in sides or any((x - a) ** 2 + (z - b) ** 2 < max(apart, c) ** 2 for a, b, c in taken):
            continue
        out.append((x, z, off))
        taken.append((x, z, apart))
    return out


def outwards(x: float, z: float) -> float:
    """Which way is away from the floor (radians round y, from z towards x)."""
    dx, dz = max(abs(x) - WIDE, 0.0) * (1 if x > 0 else -1), max(abs(z) - DEEP, 0.0) * (1 if z > 0 else -1)
    return math.atan2(dx, dz)


def aside(made: dict, spots, reach: float = 1.6) -> list:
    """The same spots, but further away wherever a leaf would hang between somebody's eyes and the floor: every cell of it is always seen."""
    eye = np.asarray(art3d.camera().position, np.float64)
    p = np.concatenate([np.asarray(d.positions, np.float64) for d in made.values()])
    out = []
    for x, y, z, turn, size in spots:
        for _ in range(4):
            beside, before = abs(x) - WIDE, z - DEEP
            if max(beside, before) > reach or z < -DEEP:
                break
            q = (at(x, y, z, turn, size) @ np.concatenate([p, np.ones((len(p), 1))], axis=1).T).T[:, :3]
            q = q[q[:, 1] > SEEN]
            q = eye + (q - eye) * ((eye[1] - SEEN) / (eye[1] - q[:, 1]))[:, None]        # what of the floor (or of a fruit on it) is behind it
            over = np.minimum(WIDE - np.abs(q[:, 0]), DEEP - q[:, 2])
            over = over[q[:, 2] > -DEEP].max(initial=-1.0)
            if over <= 0.03:
                break
            if before > beside:
                z += over
            else:
                x += math.copysign(over, x)
        out.append((x, y, z, turn, size))
    return out


def wild(h: House, skins: dict, taken: list) -> None:
    """Far from the floor everything is bigger, and nobody has counted it: only tall and wide screens see so far."""
    rng = h.rng
    skins = {k: replace(v, casts_shadow=False) for k, v in skins.items()}       # (so far away nobody misses their shadows, and there are thousands of leaves)
    for k, (n, make, size) in enumerate(((54, plants3d.banana(71, 8, 1.0), (1.1, 1.6)), (70, plants3d.monstera(72), (1.1, 1.6)), (90, plants3d.fern(73), (1.0, 1.7)))):
        h.plant(make, skins, [(x, 0.03, z, rng.uniform(0, math.tau), rng.uniform(*size)) for x, z, _o in scattered(rng, n, 2.8, 7.0, 0.85 - 0.2 * k, taken=taken)])


def greenery(kit: Kit) -> dict:
    return {"monstera": kit.leaf("monstera", sf.monstera()), "banana": kit.leaf("banana", sf.banana(), sway=0.05), "fern": kit.leaf("fern", sf.fern()),
            "striped": kit.leaf("striped", sf.striped()), "blade": kit.leaf("blade", sf.blade()), "petal": kit.leaf("petal", sf.petal(), translucency=0.7),
            "stalk": kit.plain("stalk", (74, 112, 48)), "stamen": kit.plain("stamen", (255, 214, 60))}


def palm(h: House) -> None:
    """The Palm House: a floor of cement tiles between beds, late on a sunny day."""
    kit, rng, skins = h.kit, h.rng, greenery(h.kit)
    floor = kit.skin("floor", sf.tiles((216, 205, 180), (184, 186, 162), (112, 106, 92)), planar_reflection=0.20)
    h.put(mesh.plane(2 * WIDE, 2 * DEEP, 1, 1 / (8 * CELL)), floor)
    h.put(kerb(rng), kit.skin("kerb", sf.stone((112, 104, 90), (186, 176, 154), moss=0.30)))
    h.put(beds(), kit.skin("soil", sf.soil()))
    taken: list = []
    for i, (n, near, far, apart, make, size, y) in enumerate((
            (20, 0.95, 4.6, 0.95, lambda k: plants3d.banana(k, 8, 1.0), (0.9, 1.35), 0.02),
            (34, 0.60, 3.8, 0.62, lambda k: plants3d.monstera(k), (0.85, 1.20), 0.02),
            (64, 0.38, 3.0, 0.32, lambda k: plants3d.fern(k), (0.60, 0.95), 0.03),
            (120, 0.29, 2.4, 0.19, lambda k: plants3d.striped(k), (0.50, 0.85), 0.04))):
        spots = scattered(rng, n, near, far, apart, taken=taken)
        for k in range(2):
            h.plant(make(10 * i + k), skins, [(x, y, z, rng.uniform(0, math.tau), rng.uniform(*size) * (0.8 if z > 0 else 1.0)) for x, z, _o in spots[k::2]])
    wild(h, skins, taken)
    blooms = scattered(rng, 46, 0.34, 1.6, 0.16, taken=[])
    h.plant(plants3d.flower(3), skins, [(x, rng.uniform(0.26, 0.40), z, rng.uniform(0, math.tau), rng.uniform(0.75, 1.15)) for x, z, _o in blooms])
    # what is only a shadow: the roof, and the crowns of two palms that lean over the floor
    dark = kit.plain("a shadow", (0, 0, 0), shadow_only=True)
    h.put(roof(), dark)
    feather = plants3d.frond(1.9, 24, 1)
    unseen = kit.leaf("an unseen leaf", sf.blade(64), shadow_only=True, sway=0.05)
    for x, z in ((-5.3, -2.3), (1.7, -4.4)):
        h.plant({"blade": feather["blade"]}, {"blade": unseen}, [(x, ROOF - 0.5, z, i * 2.399, 1.0) for i in range(9)])


# ---------------------------------------------------------------------------- the Lily House
SHALLOW, MURKY = 0.10, 0.85                          # how deep the basin is inside the rope, and beyond it
LEVEL = 0.012                                        # how high the water stands: the serpent looks out of it


def basin(deep: float) -> mesh.MeshData:
    """The bottom inside the rope. It lies a little nearer to the camera than the cells it shows, so that through the water its lines are where
    the rules' are."""
    return mesh.plane(2 * WIDE, 2 * DEEP, 1, 1 / (8 * CELL)).transformed(m3.translate(0.0, -deep, -deep / math.tan(art3d.PITCH)))


def pads(seed: int) -> mesh.MeshData:
    """One of the giant leaves, a metre across, with its edge turned up."""
    r, a = np.meshgrid(np.array((0.0, 0.25, 0.5, 0.75, 0.90, 0.955, 0.985)), np.linspace(0, math.tau, 49), indexing="ij")
    rng = np.random.default_rng(seed)
    y = 0.012 * np.sin(a * 3 + rng.uniform(0, 6)) * r + 0.05 * np.clip((r - 0.90) / 0.085, 0, 1) ** 1.5
    pos = np.stack([r * np.cos(a) * 0.5, y, r * np.sin(a) * 0.5], axis=-1).reshape(-1, 3)
    uv = np.stack([0.5 + 0.5 * r * np.cos(a), 0.5 + 0.5 * r * np.sin(a)], axis=-1).reshape(-1, 2)
    return mesh.MeshData(pos, None, uv, mesh._grid_indices(6, 48)[:, [0, 1, 2, 3, 4, 5]].reshape(-1))


def reeds(seed: int, count: int = 11, high: float = 0.85) -> dict:
    """Papyrus: bare stalks with a mop of threads on each."""
    rng = np.random.default_rng(seed)
    stalks, mops = [], []
    for i in range(count):
        a = i * 2.399
        root = np.array((math.sin(a), 0.0, math.cos(a))) * 0.07 * math.sqrt(i)
        tall = high * rng.uniform(0.7, 1.1)
        lean = np.array((math.sin(a), 0.0, math.cos(a))) * tall * rng.uniform(0.10, 0.34)
        way = np.array([root + (0, -0.3, 0), root + (0, 0.02, 0), root + lean * 0.35 + (0, tall * 0.55, 0), root + lean + (0, tall, 0)])
        stalks.append(mesh.sweep(way, (0.008, 0.008, 0.007, 0.005), 5, caps=False))
        for k in range(16):
            b = k * 2.399 + i
            mops.append(plants3d.strip(plants3d.bow(way[-1], b, 1.15 - 0.9 * k / 16, rng.uniform(0.15, 0.22), 1.25, 5), (0, 1, 0), 0.006, cols=1))
    return {"stalk": mesh.merge(stalks), "blade": mesh.merge(mops)}


def spike(seed: int, high: float = 0.34) -> dict:
    """A blue flower that stands up out of the water like a brush, between two leaves."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(46):
        k = i / 45
        a = i * 2.399
        y = high * (0.55 + 0.45 * k)
        out.append(plants3d.strip(plants3d.bow((0, y, 0), a, 0.6, 0.036 * (1.15 - 0.6 * k) * rng.uniform(0.85, 1.15), 0.7, 3), (0, 1, 0), 0.012, cols=1))
    leaves = [plants3d.strip(plants3d.bow((0, 0, 0), t, 1.2, 0.30, 0.8, 7), (0, 1, 0), 0.055, cols=2, fold=0.2) for t in (0.6, 2.9, 4.7)]
    return {"petal": mesh.merge(out), "striped": mesh.merge(leaves), "stalk": mesh.sweep([(0, -0.1, 0), (0, high, 0)], 0.007, 5)}


def rope() -> tuple[mesh.MeshData, list, list]:
    """A rope round the floor, and where the floats on it are: every second one is of another colour."""
    a, b = WIDE + 0.055, DEEP + 0.055
    line = [(-a, 0, -b), (a, 0, -b), (a, 0, b), (-a, 0, b)]
    out, floats = [], ([], [])
    count = 0
    for i, p in enumerate(line):
        q = line[(i + 1) % 4]
        out.append(mesh.sweep([(p[0], 0.018, p[2]), ((p[0] + q[0]) / 2, 0.018, (p[2] + q[2]) / 2), (q[0], 0.018, q[2])], 0.008, 6))
        n = COLS if p[2] == q[2] else ROWS
        for k in range(n):
            t = (k + 0.5) / n
            turn = 0.0 if p[2] == q[2] else math.pi / 2
            floats[count % 2].append((p[0] + (q[0] - p[0]) * t, 0.020, p[2] + (q[2] - p[2]) * t, turn, 1.0))
            count += 1
    return mesh.merge(out), *floats


def lily(h: House) -> None:
    """The Lily House at dusk: a basin whose middle is roped off, with giant leaves lying round it."""
    kit, rng = h.kit, h.rng
    skins = {**greenery(kit), "petal": kit.leaf("a blue petal", sf.petal(128, 14, (58, 44, 170), (130, 128, 255), (220, 220, 255)), translucency=0.7, sway=0.02)}
    paint = sf.mosaic((96, 206, 200), (62, 176, 186), (158, 206, 200))
    # lamps under the water: at dusk the basin is brighter than the sky
    tiles = kit.skin("mosaic", paint, emissive=(150, 255, 250), emissive_strength=0.62)
    tiles.emissive_tex = tiles.base_color_tex
    h.put(basin(SHALLOW), tiles)
    # beyond the rope the bottom goes down, and is only murk
    murk = kit.plain("murk", (8, 40, 60), 0.9, emissive=(10, 70, 96), emissive_strength=0.5)
    for s in (-1, 1):
        h.put(block(-WIDE - 9, WIDE + 9, *sorted((s * (DEEP + 0.10), s * (DEEP + 9))), -MURKY - 0.1, -MURKY), murk)
        h.put(block(*sorted((s * (WIDE + 0.10), s * (WIDE + 9))), -DEEP - 9, DEEP + 9, -MURKY - 0.1, -MURKY), murk)
    edge = kit.skin("the basin's edge", sf.stone((40, 92, 96), (92, 156, 150), 22, moss=0.2, damp=1.0))
    h.put(laid(mesh.merge([block(-WIDE - 0.05, WIDE + 0.05, *sorted((s * DEEP, s * (DEEP + 0.05))), -MURKY, -SHALLOW + 0.004) for s in (-1, 1)]
                          + [block(*sorted((s * WIDE, s * (WIDE + 0.05))), -DEEP, DEEP, -MURKY, -SHALLOW + 0.004) for s in (-1, 1)])), edge)
    net = Material("light on the bottom", alpha_mode="add", base_color_tex=kit.tex(sf.caustics()), base_color=(255, 255, 255), alpha=0.16, emissive=(190, 255, 246), emissive_strength=0.30, roughness=1.0, uv_scale=(0.62, 0.62), casts_shadow=False)
    net.emissive_tex = net.base_color_tex
    h.put(mesh.plane(2 * WIDE, 2 * DEEP, 1, 1.0).transformed(m3.translate(0, -SHALLOW + 0.004, 0)), net)
    h.water = Material("water", base_color=(10, 82, 108), alpha=0.86, emissive=(8, 84, 116), emissive_strength=0.55, roughness=0.05, normal_tex=kit.tex(sf.ripples(), srgb=False), normal_scale=0.55, alpha_mode="blend", soft=0.62,
                       planar_reflection=0.75, casts_shadow=False, uv_scale=(0.55, 0.55))
    h.put(mesh.plane(2 * WIDE + 18, 2 * DEEP + 18, 1, 1.0).transformed(m3.translate(0, LEVEL, 0)), h.water)
    # some of the basin's light gets out under the rope, and shines through the leaves beside it from below
    for s in (-1, 1):
        h.under += [(x, -0.30, s * (DEEP + 0.22)) for x in np.linspace(-WIDE + 0.5, WIDE - 0.5, 6)] + [(s * (WIDE + 0.22), -0.30, z) for z in np.linspace(-DEEP + 0.6, DEEP - 0.6, 4)]
    line, red, white = rope()
    h.put(line, kit.plain("rope", (232, 214, 176), 0.85))
    cork = mesh.tube([(-0.074, 0.018, 0.018), (-0.066, 0.034, 0.034), (0.066, 0.034, 0.034), (0.074, 0.018, 0.018)], 16).transformed(m3.rotate_z(math.pi / 2))
    h.plant({"a": cork}, {"a": kit.plain("a red float", (232, 74, 52), 0.34, coat=0.6)}, red)
    h.plant({"a": cork}, {"a": kit.plain("a white float", (246, 236, 214), 0.34, coat=0.6)}, white)
    taken: list = []
    leaf = kit.leaf("a giant leaf", sf.pad(), sway=0.0, translucency=0.75, coat=0.25, coat_roughness=0.2, casts_shadow=False)       # (it lies on the water)
    for i, (n, near, far, apart, size) in enumerate(((70, 0.56, 7.2, 0.96, (0.80, 1.00)), (190, 0.34, 6.8, 0.47, (0.38, 0.52)), (420, 0.20, 5.6, 0.24, (0.16, 0.27)))):
        h.plant({"a": pads(i)}, {"a": leaf}, [(x, LEVEL + 0.010 + 0.002 * i, z, rng.uniform(0, math.tau), rng.uniform(*size)) for x, z, _o in scattered(rng, n, near, far, apart, taken=taken)])
    wet: list = [(a, b, 0.12) for a, b, _c in taken]
    h.plant(reeds(3), skins, [(x, LEVEL, z, rng.uniform(0, math.tau), rng.uniform(0.75, 1.1)) for x, z, _o in scattered(rng, 34, 0.75, 6.4, 0.8, "nwe", wet)])
    for k in range(2):
        h.plant(spike(k), skins, [(x, LEVEL, z, rng.uniform(0, math.tau), rng.uniform(0.7, 1.05)) for x, z, _o in scattered(rng, 40, 0.30, 2.4, 0.18, taken=wet)])
    h.put(roof(), kit.plain("a shadow", (0, 0, 0), shadow_only=True))


# ---------------------------------------------------------------------------- the Night House
SEEN = 0.05                                          # how high over the floor things on it are seen
POT = 0.150                                          # how high the pots are
TEAL, VIOLET, AMBER = (70, 236, 220), (190, 110, 255), (255, 196, 96)


def pot() -> dict:
    """A square one, as wide as one of the rules' cells: what stands in one is a wall. Its rim is brass."""
    w = CELL * 0.94
    walls = mesh.rounded_box(w, POT - 0.02, w, 0.022, 2).transformed(m3.translate(0, (POT - 0.02) / 2, 0))
    rim = [mesh.rounded_box(w + 0.008, 0.026, 0.030, 0.008, 1).transformed(m3.translate(0, POT - 0.010, s * (w / 2 - 0.013))) for s in (-1, 1)]
    rim += [mesh.rounded_box(0.030, 0.026, w - 0.050, 0.008, 1).transformed(m3.translate(s * (w / 2 - 0.013), POT - 0.010, 0)) for s in (-1, 1)]
    return {"glaze": laid(walls, 0.5), "brass": mesh.merge(rim), "earth": laid(mesh.box(w - 0.04, 0.02, w - 0.04).transformed(m3.translate(0, POT - 0.026, 0)), 0.8)}


def toadstools(seed: int, count: int = 5) -> dict:
    """Their caps shine from below."""
    rng = np.random.default_rng(seed)
    caps, stems = [], []
    for i in range(count):
        a = i * 2.399 + 0.4
        x, z, high, wide = math.sin(a) * 0.030 * math.sqrt(i) * 1.4, math.cos(a) * 0.030 * math.sqrt(i) * 1.4, rng.uniform(0.055, 0.12), rng.uniform(0.026, 0.044)
        stems.append(mesh.sweep([(x, 0, z), (x * 1.1, high * 0.6, z * 1.1), (x * 1.25, high, z * 1.25)], (0.009, 0.007, 0.006), 6))
        cap = mesh.tube([(0.0, wide * 0.30, wide * 0.30), (-0.006, wide * 0.98, wide * 0.98), (0.004, wide, wide), (0.016, wide * 0.80, wide * 0.80), (0.026, wide * 0.44, wide * 0.44), (0.030, 0.002, 0.002)], 16)
        caps.append(cap.transformed(m3.translate(x * 1.25, high, z * 1.25)))
    return {"cap": mesh.merge(caps), "stem": mesh.merge(stems)}


class Pots:
    """What the rules call obstacles: pots with plants that shine, one on each of their cells."""

    KINDS = ("leaves", "caps", "bells", "ferns")

    def __init__(self, h: House):
        kit = h.kit
        glow = dict(emissive=(255, 255, 255), sway=0.012)
        green = {"stalk": kit.plain("a night stalk", (30, 60, 66)), "stem": kit.plain("a pale stem", (206, 226, 230), 0.5, emissive=TEAL, emissive_strength=0.25),
                 "cap": kit.plain("a shining cap", (60, 190, 190), 0.35, coat=0.6, emissive=(30, 200, 190), emissive_strength=0.75, rim=TEAL, rim_strength=1.6, rim_power=1.6),
                 "striped": kit.leaf("a night leaf", sf.night_leaf(), emissive_strength=1.3, **glow), "petal": kit.leaf("a night petal", sf.night_petal(), emissive_strength=1.9, **glow),
                 "stamen": kit.plain("a night stamen", (255, 226, 150), 0.5, emissive=AMBER, emissive_strength=2.2),
                 "fern": kit.leaf("a night fern", sf.shining(sf.fern(256), (70, 236, 220), np.repeat(np.linspace(1.0, 0.0, 256)[:, None] ** 2, 256, 1)), base_color=(110, 150, 190), emissive_strength=1.6, **glow)}
        base = {"glaze": kit.skin("glazed clay", sf.glaze((92, 128, 196), (44, 62, 124)), coat=0.7, coat_roughness=0.10, ground_light=0.8), "brass": kit.plain("brass", (226, 178, 96), 0.28, metallic=1.0),
                "earth": kit.skin("dark earth", sf.soil(27, 256, (16, 13, 16), (46, 38, 42), 0.5))}
        up = m3.translate(0.0, POT - 0.014, 0.0)
        made = {"leaves": plants3d.striped(31, 9, 0.125), "caps": toadstools(33), "ferns": plants3d.fern(35, 11, 0.165), "bells": plants3d.flower(37, 0.088)}
        made["bells"] = {k: v.transformed(m3.translate(0, 0.055, 0)) for k, v in made["bells"].items()}
        made["bells"]["striped"] = plants3d.striped(39, 6, 0.10)["striped"]
        self.pot = [(kit.shape(d), base[k]) for k, d in pot().items()]
        self.plants = {name: [(kit.shape(d.transformed(up)), green[k]) for k, d in parts.items()] for name, parts in made.items()}
        self.light = {"leaves": TEAL, "caps": TEAL, "ferns": TEAL, "bells": VIOLET}

    @staticmethod
    def kind(cell) -> str:
        """Which plant stands in it: always the same one."""
        x, y = cell
        return Pots.KINDS[(x * 7 + y * 13 + x * y) % 11 % 4]

    def draw(self, r, cells, up: float = 1.0) -> list:
        """``up``: how far they have come up out of the floor. Returns the light they give: (x, y, z, colour) each."""
        where: dict = {}
        for c in cells:
            x, z = art3d.at_cell(*c)
            where.setdefault(self.kind(c), []).append(at(x, (up - 1.0) * (POT + 0.16), z, ((c[0] * 5 + c[1] * 3) % 4) * math.pi / 2))
        every = [m for some in where.values() for m in some]
        if every:
            for shape, skin in self.pot:
                r.draw_instanced(shape, skin, every)
        for kind, some in where.items():
            for shape, skin in self.plants[kind]:
                r.draw_instanced(shape, skin, some)
        return [(float(m[0, 3]), float(m[1, 3]) + 0.20, float(m[2, 3]), self.light[k]) for k, some in where.items() for m in some]


def night(h: House) -> None:
    """The Night House: dark slate under the moon, and plants that shine."""
    kit, rng = h.kit, h.rng
    h.put(mesh.plane(2 * WIDE, 2 * DEEP, 1, 1 / (8 * CELL)), kit.skin("slate", sf.tiles((112, 122, 156), (88, 98, 132), (36, 40, 62), 12, leaf=0.14), planar_reflection=0.30, ground_light=1.0))
    h.put(kerb(rng), kit.skin("kerb", sf.stone((78, 84, 112), (136, 144, 172), 23, moss=0.25), ground_light=0.8))
    h.put(beds(), kit.skin("soil", sf.soil(26, dark=(12, 12, 16), light=(36, 34, 40), moss=0.5), ground_light=0.8))
    h.pots = Pots(h)
    green, glow = greenery(kit), dict(emissive=(255, 255, 255))
    shine = {**green, "monstera": kit.leaf("a night monstera", sf.monstera(), base_color=(120, 160, 210)), "striped": kit.leaf("a wild night leaf", sf.night_leaf(seed=19), emissive_strength=0.9, **glow),
             "petal": kit.leaf("a wild night petal", sf.night_petal(), emissive_strength=1.8, **glow), "stamen": kit.made["a night stamen"], "cap": kit.made["a shining cap"], "stem": kit.made["a pale stem"],
             "fern": kit.leaf("a wild night fern", sf.fern(), base_color=(120, 160, 210)), "banana": kit.leaf("a night banana", sf.banana(), base_color=(110, 150, 200), sway=0.05), "stalk": kit.made["a night stalk"]}
    taken: list = []
    for i, (n, near, far, apart, make, size, y) in enumerate((
            (18, 0.95, 4.6, 0.95, lambda k: plants3d.banana(k, 8, 1.0), (0.9, 1.3), 0.02), (32, 0.60, 3.8, 0.62, lambda k: plants3d.monstera(k), (0.85, 1.2), 0.02),
            (60, 0.38, 3.0, 0.32, lambda k: plants3d.fern(k), (0.60, 0.95), 0.03), (90, 0.29, 2.4, 0.20, lambda k: plants3d.striped(k), (0.50, 0.85), 0.04),
            (60, 0.30, 1.8, 0.14, lambda k: toadstools(k, 6), (0.9, 1.7), 0.05))):
        spots = scattered(rng, n, near, far, apart, taken=taken)
        for k in range(2):
            h.plant(make(50 * i + k), shine, [(x, y, z, rng.uniform(0, math.tau), rng.uniform(*size)) for x, z, _o in spots[k::2]])
        if i > 2:
            h.lamps += [(x, 0.20, z, TEAL) for x, z, o in spots if o < 1.2]
    wild(h, shine, taken)
    blooms = scattered(rng, 40, 0.34, 1.6, 0.16, taken=[])
    h.plant(plants3d.flower(3, 0.11), shine, [(x, rng.uniform(0.22, 0.36), z, rng.uniform(0, math.tau), rng.uniform(0.75, 1.15)) for x, z, _o in blooms])
    h.lamps += [(x, 0.32, z, VIOLET) for x, z, o in blooms if o < 1.2]
    h.put(roof(), kit.plain("a shadow", (0, 0, 0), shadow_only=True))

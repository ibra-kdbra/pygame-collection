"""Who walks the Depths: you with the lantern, and the eleven that would rather you had not come.

Everyone stands on y = 0 round the middle of their tile and faces +z. ``pose`` returns (surface, mesh, matrix, tint) for each
piece, in metres; ``turned`` puts that on a tile and turns it. They are seen from above and small, so each has one shape and one
colour of its own, in the light and out of it, and shows by its stance alone what it is about to do: a blow is drawn back, a
charge is crouched for, a fuse burns down.

* ``gait``    0 to 1, how far through a step (0: standing)
* ``wind``    0 to 1, a blow being drawn back
* ``strike``  0 to 1, a blow landing (0: none)
* ``sleep``   0 to 1, how fast asleep
* ``fuse``    0 to 1, how close to going off: the keg's cord, and the Warden with its head down for a charge
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.figure import Figure, between, drape, limb
from . import props3d
from .art3d import HEIGHT, lin
from .props3d import _at, _bar, _block, facets

TAU = math.tau
BACK = (-math.pi / 2, 3 * math.pi / 2)             # once round, beginning and ending in front

# surfaces only the living use (``halls3d.Kit`` makes them): what they are made of, and which of the pictures they wear
SKINS = {
    "cloak": dict(base_color=(58, 104, 196), roughness=0.92, picture="cloth", uv_scale=(6.0, 3.0), normal_scale=0.45, double_sided=True, rim=(120, 176, 255), rim_strength=0.34, rim_power=2.2),
    "scarf": dict(base_color=(232, 164, 62), roughness=0.9, picture="cloth", uv_scale=(6.0, 3.0), normal_scale=0.45, double_sided=True),
    "boots": dict(base_color=(74, 50, 38), roughness=0.7), "glove": dict(base_color=(126, 84, 54), roughness=0.7),
    "gape": dict(base_color=(12, 10, 14), roughness=1.0), "glint": dict(base_color=(90, 90, 90), roughness=0.3, emissive=(255, 255, 255), emissive_strength=1.35, casts_shadow=False),
    "lampglass": dict(base_color=(255, 214, 150), roughness=0.1, emissive=(255, 178, 92), emissive_strength=5.0, casts_shadow=False),
    "lampbrass": dict(base_color=(232, 176, 92), roughness=0.34, metallic=0.75, casts_shadow=False), "crook": dict(base_color=(140, 96, 62), roughness=0.7, casts_shadow=False),
    "slime": dict(base_color=(84, 186, 108), roughness=0.10, emissive=(46, 150, 74), emissive_strength=0.16, rim=(190, 255, 196), rim_strength=0.75, rim_power=1.8),
    "slimecore": dict(base_color=(190, 246, 170), roughness=0.2, emissive=(120, 255, 130), emissive_strength=0.35),
    "eyeball": dict(base_color=(244, 246, 236), roughness=0.12, emissive=(244, 246, 236), emissive_strength=0.22), "pupil": dict(base_color=(14, 12, 18), roughness=0.05),
    "chitin": dict(base_color=(214, 126, 50), roughness=0.3, rim=(255, 214, 140), rim_strength=0.4, rim_power=2.2), "shell": dict(base_color=(96, 46, 28), roughness=0.28, rim=(255, 180, 110), rim_strength=0.3, rim_power=2.2),
    "keg": dict(base_color=(196, 74, 48), roughness=0.6, picture="wood", rim=(255, 170, 120), rim_strength=0.24, rim_power=2.2), "hoops": dict(base_color=(70, 66, 74), roughness=0.4, metallic=0.8),
    "powder": dict(base_color=(255, 120, 50), roughness=1.0, emissive=(255, 104, 34), emissive_strength=3.2, casts_shadow=False), "fusecord": dict(base_color=(214, 196, 160), roughness=0.95),
    "robe": dict(base_color=(82, 88, 206), roughness=0.9, picture="cloth", uv_scale=(6.0, 3.0), normal_scale=0.45, double_sided=True, rim=(170, 184, 255), rim_strength=0.36, rim_power=2.1),
    "orb": dict(base_color=(170, 184, 255), roughness=0.08, emissive=(134, 152, 255), emissive_strength=3.4, casts_shadow=False), "flesh": dict(base_color=(172, 160, 196), roughness=0.6),
    "hide": dict(base_color=(170, 164, 140), roughness=0.95, picture="rock", rim=(220, 230, 190), rim_strength=0.16, rim_power=2.4), "spine": dict(base_color=(176, 128, 88), roughness=0.4, rim=(255, 190, 110), rim_strength=0.3, rim_power=2.0), "pelt": dict(base_color=(120, 176, 72), roughness=1.0, picture="moss", rim=(200, 240, 140), rim_strength=0.24, rim_power=2.2), "horn": dict(base_color=(232, 216, 178), roughness=0.45),
    "shroud": dict(base_color=(176, 200, 236), roughness=0.9, picture="cloth", uv_scale=(6.0, 3.0), normal_scale=0.45, double_sided=True, emissive=(120, 160, 240), emissive_strength=0.16, alpha=0.80, alpha_mode="blend", casts_shadow=False, rim=(214, 232, 255), rim_strength=0.9, rim_power=1.7),
    "claw": dict(base_color=(214, 228, 255), roughness=0.4, emissive=(150, 190, 255), emissive_strength=0.30, casts_shadow=False),
    "vestment": dict(base_color=(162, 50, 138), roughness=0.88, picture="cloth", uv_scale=(6.0, 3.0), normal_scale=0.45, double_sided=True, rim=(255, 160, 232), rim_strength=0.30, rim_power=2.2), "stole": dict(base_color=(226, 160, 84), roughness=0.85, double_sided=True),
    "impskin": dict(base_color=(236, 62, 96), roughness=0.4, rim=(255, 170, 180), rim_strength=0.4, rim_power=2.0), "wing": dict(base_color=(150, 30, 62), roughness=0.6, double_sided=True, translucency=0.4),
    "plate": dict(base_color=(176, 44, 44), roughness=0.34, metallic=0.55, rim=(255, 150, 130), rim_strength=0.30, rim_power=2.2), "darkplate": dict(base_color=(64, 54, 60), roughness=0.4, metallic=0.7, rim=(255, 140, 120), rim_strength=0.22, rim_power=2.4),
    "cape": dict(base_color=(118, 18, 24), roughness=0.95, picture="cloth", uv_scale=(6.0, 3.0), normal_scale=0.45, double_sided=True), "ember": dict(base_color=(255, 150, 60), roughness=0.4, emissive=(255, 116, 36), emissive_strength=3.0, casts_shadow=False),
    "maw": dict(base_color=(54, 42, 50), roughness=0.32, picture="basalt", rim=(255, 176, 90), rim_strength=0.45, rim_power=2.0), "gullet": dict(base_color=(110, 24, 12), roughness=0.5, emissive=(255, 150, 60), emissive_strength=1.6, molten=True, uv_scale=(2.0, 1.0), casts_shadow=False),
    "fang": dict(base_color=(250, 232, 196), roughness=0.3, emissive=(255, 200, 130), emissive_strength=0.12),
}


SCALE = {"player": 1.22, "imp": 1.25, "scuttler": 1.12, "boss1": 1.2, "boss2": 1.35, "mimic": 1.1}      # everyone else: 1.18


def facing(yaw: float) -> float:
    """How far round someone is shown to stand who faces ``yaw``: turned a little towards you, so that you see more of the faces
    than of the backs. Straight up, down and across the picture are still told apart."""
    yaw = (yaw + math.pi) % TAU - math.pi
    return yaw * 0.8


def turned(parts, x: float, z: float, yaw: float = 0.0, scale: float = 1.0, y: float = 0.0, tint=None) -> list:
    """A pose put down somewhere in the world, turned to face ``yaw`` (0 is towards +z, a quarter turn towards +x)."""
    m = m3.translate(x, y, z) @ m3.rotate_y(yaw)
    if scale != 1.0:
        m = m @ m3.scale(scale)
    if tint is None:
        return [(s, p, m @ k, c) for s, p, k, c in parts]
    return [(s, p, m @ k, tuple(a * b for a, b in zip(c or (1, 1, 1, 1), tint, strict=True))) for s, p, k, c in parts]


def _m(x=0.0, y=0.0, z=0.0, turn=0.0, lean=0.0, tip=0.0, s=None) -> np.ndarray:
    m = m3.translate(x, y, z)
    if turn:
        m = m @ m3.rotate_y(turn)
    if lean:
        m = m @ m3.rotate_x(lean)
    if tip:
        m = m @ m3.rotate_z(tip)
    return m if s is None else m @ (m3.scale(*s) if isinstance(s, tuple) else m3.scale(s))


def _col(c, k: float = 1.0) -> tuple:
    r, g, b = lin(c, k)
    return (float(r), float(g), float(b), 1.0)


def _horn(points, r: float) -> mesh.MeshData:
    return mesh.sweep(points, [r * (1 - k / (len(points) - 1)) + 0.004 for k in range(len(points))], 8)


def _strip(points, wide: float) -> mesh.MeshData:
    """A band of cloth down through some points, as wide as that along x."""
    p = [(x + s * wide / 2, y, z) for x, y, z in points for s in (-1, 1)]
    idx = [i for k in range(0, len(p) - 2, 2) for i in (k, k + 2, k + 1, k + 1, k + 2, k + 3)]
    return mesh.MeshData(p, None, [(j % 2, j // 2) for j in range(len(p))], idx)


def _point(m) -> np.ndarray:
    return np.asarray(m, np.float64)[:3, 3]


class Someone(Figure):
    """What they have in common."""

    kind = ""
    size = 1.0                 # how wide the tile's shadow and the like are to be

    def pose(self, t: float = 0.0, *, gait: float = 0.0, wind: float = 0.0, strike: float = 0.0, sleep: float = 0.0, fuse: float = 0.0) -> list:
        raise NotImplementedError

    @staticmethod
    def _step(gait: float) -> tuple:
        """How high the body rides, and how far each foot is ahead and off the ground."""
        a = gait * TAU
        return abs(math.sin(a)) * 0.05, (math.sin(a) * 0.17, max(0.0, math.cos(a)) * 0.10 * (gait > 0)), (-math.sin(a) * 0.17, max(0.0, -math.cos(a)) * 0.10 * (gait > 0))


# ---------------------------------------------------------------------------- you
class Hero(Someone):
    """A small figure in a blue hooded cloak. The lantern hangs from a crook held high in the left hand, and the right one has
    whatever you wield; what you wear shows where the cloak is open."""

    kind = "player"
    LAMP = (-0.36, HEIGHT, 0.40)                     # where the flame is, when standing still
    REACH = (0.41, 0.69, 0.70, 0.76, 0.88, 1.05)     # from the hand to the end of what you wield

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.cloak = self.mk(drape((0.155, 0.12), (0.37, 0.35), 0.80, (BACK[0] + 0.62, BACK[1] - 0.62), 9, 0.07, 9, 46, 1.25))
        self.cape = self.mk(drape((0.10, 0.09), (0.265, 0.215), 0.23, BACK, 9, 0.04, 5, 46, 0.72))
        self.body = self.mk(mesh.tube([(0.24, 0.185, 0.14), (0.40, 0.165, 0.125), (0.50, 0.152, 0.115), (0.70, 0.185, 0.130), (0.86, 0.15, 0.11), (0.92, 0.06, 0.06)], 16))
        self.skirt = self.mk(drape((0.155, 0.12), (0.22, 0.185), 0.28, BACK, 8, 0.06, 4, 32, 1.0))
        self.belt = self.mk(mesh.tube([(0.485, 0.166, 0.128), (0.53, 0.166, 0.128)], 16, caps=False))
        self.pads = self.mk(mesh.merge([_at(mesh.sphere(1.0, 12, 8).transformed(m3.scale(0.085, 0.065, 0.085)), s * 0.205, 0.855, 0.01, 0, 0, -s * 0.4) for s in (-1, 1)]))
        hood = mesh.merge([mesh.loft([[(x * w, y, z * d + back) for x, _y, z in mesh.ring(1, 1, 0, 20)] for y, w, d, back in
                                      ((-0.12, 0.125, 0.115, 0.0), (-0.03, 0.172, 0.165, 0.0), (0.07, 0.182, 0.182, -0.012), (0.16, 0.150, 0.160, -0.04), (0.225, 0.085, 0.100, -0.085), (0.265, 0.03, 0.04, -0.135))][::1])])
        self.hood = self.mk(hood)
        self.rim = self.mk(_at(mesh.torus(0.124, 0.030, 24, 8).transformed(m3.scale(1.0, 1.0, 1.12)), 0, 0.035, 0.130, 0, math.pi / 2 - 0.28))
        self.face = self.mk(_at(mesh.sphere(1.0, 16, 10).transformed(m3.scale(0.118, 0.132, 0.055)), 0, 0.032, 0.128, 0, -0.28))
        self.eyes = self.mk(mesh.merge([mesh.sphere(1.0, 8, 6).transformed(m3.translate(s * 0.046, 0.048, 0.178) @ m3.scale(0.017, 0.025, 0.012)) for s in (-1, 1)]))
        self.scarf = self.mk(_at(mesh.torus(0.112, 0.042, 22, 8), 0, 0.905, 0.01))
        self.tail = self.mk(mesh.sweep([(0.08, 0.90, -0.10), (0.11, 0.84, -0.22), (0.10, 0.70, -0.30), (0.13, 0.56, -0.34)], [0.035, 0.034, 0.034, 0.05], 6).transformed(m3.scale(1, 1, 1)))
        self.boot = self.mk(mesh.merge([mesh.tube([(0.0, 0.056, 0.06), (0.10, 0.058, 0.06), (0.30, 0.068, 0.068)], 10), mesh.sphere(1.0, 10, 7).transformed(m3.translate(0, 0.045, 0.055) @ m3.scale(0.056, 0.046, 0.09))]))
        self.sleeve = self.mk(mesh.tube([(0.0, 0.058, 0.058), (0.21, 0.054, 0.054)], 9))
        self.cuff = self.mk(mesh.tube([(0.0, 0.050, 0.050), (0.13, 0.066, 0.066), (0.19, 0.070, 0.070)], 9))
        self.hand = self.ball(0.052, 10, 7)
        top = 2.02
        self.crook = self.mk(mesh.sweep([(0, -0.74, 0), (0, 0.4, 0.0), (0, 1.05, -0.02), (0, 1.20, 0.03), (0, 1.27, 0.14), (0, 1.25, 0.25), (0, 1.19, 0.29)], [0.017, 0.019, 0.019, 0.018, 0.017, 0.015, 0.011], 8))
        cage = [mesh.tube([(-0.135, 0.078, 0.078), (-0.115, 0.088, 0.088), (-0.10, 0.070, 0.070)], 12), mesh.tube([(0.09, 0.078, 0.078), (0.10, 0.096, 0.096), (0.155, 0.040, 0.040), (0.185, 0.02, 0.02)], 12), _at(mesh.torus(0.028, 0.008, 12, 5), 0, 0.205, 0, 0, math.pi / 2)]
        cage += [_bar((math.cos(a) * 0.072, -0.11, math.sin(a) * 0.072), (math.cos(a) * 0.072, 0.10, math.sin(a) * 0.072), 0.0075, 5) for a in np.arange(6) / 6 * TAU]
        self.cage = self.mk(mesh.merge(cage))
        self.glass = self.mk(mesh.tube([(-0.10, 0.05, 0.05), (-0.05, 0.062, 0.062), (0.05, 0.060, 0.060), (0.095, 0.045, 0.045)], 12))
        self.top = top
        self.arms = [[(s, self.mk(d)) for s, d in props3d.weapon(k)] for k in range(6)]
        self.flame = np.array(self.LAMP)

    def pose(self, t: float = 0.0, *, gait: float = 0.0, wind: float = 0.0, strike: float = 0.0, sleep: float = 0.0, fuse: float = 0.0, weapon: int = 0, armour: int = 0, oil: float = 1.0, swing: tuple | None = None) -> list:
        """``swing``: how far the lantern hangs off straight down, along +z and +x, if somebody has worked that out."""
        rise, left, right = self._step(gait)
        breath = math.sin(t * 2.1) * 0.006
        lunge = math.sin(min(1.0, strike) * math.pi)
        lean = 0.05 + 0.10 * (gait > 0) + 0.20 * lunge
        body = _m(0, rise + breath, 0, 0, lean)
        out = [("boots", self.boot, _m(-0.085, left[1], left[0], 0.12), None), ("boots", self.boot, _m(0.085, right[1], right[0], -0.12), None)]
        worn = props3d.ARMOUR[armour][0]
        sway = math.sin(t * 1.3) * 0.02 + 0.05 * math.sin(gait * TAU)
        out += [(worn, self.body, body, None), (worn if armour < 3 else "leather", self.skirt, body @ _m(0, 0.52, 0), None), ("leather", self.belt, body, None),
                ("cloak", self.cloak, body @ _m(0, 0.885, 0, 0, -0.10 * (gait > 0), sway), None), ("cloak", self.cape, body @ _m(0, 0.925, 0), None)]
        if armour >= 3:
            out.append((worn if armour > 3 else "mail", self.pads, body, None))
        out += [("scarf", self.scarf, body, None), ("scarf", self.tail, body @ _m(tip=sway * 2), None)]
        head = body @ _m(0, 1.03, 0.012, math.sin(t * 0.7) * 0.10, -0.04 - lean * 0.6)
        out += [("cloak", self.hood, head, None), ("cloak", self.rim, head, None), ("gape", self.face, head, None), ("glint", self.eyes, head, _col((255, 226, 170)))]
        # the crook
        grip = np.array([-0.36, 0.78 + rise + breath, 0.16 + 0.05 * math.sin(gait * TAU)])
        self._arm(out, body, -1, grip, "cloak")
        staff = _m(*grip, 0, -0.03 + 0.03 * math.sin(gait * TAU))
        out.append(("crook", self.crook, staff, None))
        tip = _point(staff @ _m(0, 1.18, 0.29))
        ahead, aside = swing or (-0.10 * math.sin(gait * TAU), 0.0)
        lamp = _m(*tip, 0, math.sin(t * 2.3) * 0.05 - ahead, math.sin(t * 1.7) * 0.05 + aside) @ _m(0, -0.215, 0)
        self.tip = tip
        self.flame = _point(lamp)
        out += [("lampbrass", self.cage, lamp, None), ("lampglass", self.glass, lamp, tuple([0.12 + 0.88 * min(1.0, oil * 1.6)] * 3 + [1.0]))]
        # what you wield: held ready, drawn back, brought down
        hand, held = self._held(lunge, rise + breath, wind, weapon)
        self._arm(out, body, 1, hand, "cloak")
        out += [(s, p, held, None) for s, p in self.arms[weapon]]
        return out

    @staticmethod
    def _held(lunge: float, up: float, wind: float, weapon: int) -> tuple:
        """Where the right hand is, and what it holds."""
        hand = np.array([0.33, 0.60 + up - 0.06 * lunge, 0.20 + 0.26 * lunge])
        cut = 0.55 - 1.1 * wind + 1.05 * lunge
        return hand, _m(*hand, 0.10 - 0.5 * lunge, cut, -0.62 + 0.45 * lunge) @ _m(s=0.92 if weapon == 5 else 1.0)

    def sweep(self, strike: float, weapon: int, n: int = 12, rows: int = 9) -> tuple:
        """The way the blade has just come, in a blow that is ``strike`` through: (rows x n points, how fresh each is, 0 to 1);
        nothing when it is over."""
        head, tail = min(strike, 0.5), max(0.0, strike - 0.42)
        if head - tail < 0.02:
            return None, None
        at = np.linspace(tail, head, n)
        held = np.array([self._held(math.sin(float(a) * math.pi), 0.0, 0.0, weapon)[1] for a in at], np.float64)
        reach = np.linspace(0.45, 1.0, rows) * self.REACH[weapon]
        return held[None, :, :3, 3] + held[None, :, :3, 1] * reach[:, None, None], (at - tail) / (head - tail) * (1.0 - tail * 2.0)

    def _arm(self, out, body, side: int, hand, surface: str) -> None:
        shoulder = _point(body @ _m(side * 0.17, 0.84, 0.0))
        elbow = limb(shoulder, hand, 0.21, 0.21, (side * 0.8, -0.8, -0.5))
        out += [(surface, self.sleeve, between(shoulder, elbow, 0.21), None), (surface, self.cuff, between(elbow, hand, 0.21), None), ("glove", self.hand, _m(*hand), None)]


# ---------------------------------------------------------------------------- the small ones
class Gloomling(Someone):
    """A lump of green jelly with two big eyes and a mouth. It gets about by squashing itself."""

    kind = "grunt"

    def __init__(self, ctx=None):
        super().__init__(ctx)
        rows = [(0.0, 0.40), (0.03, 0.455), (0.10, 0.47), (0.22, 0.435), (0.36, 0.365), (0.48, 0.27), (0.56, 0.17), (0.615, 0.075), (0.65, 0.012)]
        rings = [[(math.cos(a) * r * (1 + 0.07 * math.cos(3 * a + y * 5) * (1 - y)), y, -math.sin(a) * r * (1 + 0.05 * math.sin(2 * a))) for a in np.arange(28) / 28 * TAU] for y, r in rows]
        self.body = self.mk(mesh.loft(rings))
        self.drips = self.mk(mesh.merge([mesh.sphere(1.0, 12, 8).transformed(m3.translate(math.cos(a) * d, 0.02, math.sin(a) * d) @ m3.scale(r, r * 0.42, r)) for a, d, r in ((0.5, 0.47, 0.11), (2.4, 0.49, 0.09), (3.9, 0.46, 0.12), (5.2, 0.50, 0.07))]))
        self.spots = self.mk(mesh.merge([mesh.sphere(r, 10, 7).transformed(m3.translate(*p)) for p, r in (((-0.24, 0.36, -0.12), 0.055), ((0.20, 0.44, -0.12), 0.045), ((0.02, 0.53, -0.14), 0.05), ((0.33, 0.20, -0.12), 0.05), ((-0.36, 0.16, 0.02), 0.04))]))
        self.eye, self.pupil = self.ball(0.105, 16, 10), self.ball(0.055, 12, 8)
        self.lid = self.mk(mesh.sphere(0.110, 16, 6))
        smile = [(math.sin(a) * 0.18, 0.27 - math.cos(a) * 0.075, math.sqrt(0.437 ** 2 - (math.sin(a) * 0.18) ** 2)) for a in np.linspace(-1.2, 1.2, 9)]
        self.mouth = self.mk(mesh.sweep(smile, [0.012, 0.028, 0.036, 0.040, 0.042, 0.040, 0.036, 0.028, 0.012], 8))
        self.teeth = self.mk(mesh.merge([facets(mesh.tube([(0, 0.022, 0.014), (0.06, 0.002, 0.002)], 5)).transformed(m3.translate(x, 0.232, 0.452) @ m3.rotate_x(math.pi)) for x in (-0.07, 0.075)]))

    def pose(self, t=0.0, *, gait=0.0, wind=0.0, strike=0.0, sleep=0.0, fuse=0.0) -> list:
        lunge = math.sin(min(1.0, strike) * math.pi)
        k = 1 + math.sin(t * 2.6) * 0.035 + 0.20 * math.sin(gait * TAU) + 0.18 * lunge - 0.22 * sleep
        body = _m(0, 0.06 * max(0.0, math.sin(gait * TAU)), 0, 0, 0.10 * lunge) @ m3.scale(1 / math.sqrt(k), k, 1 / math.sqrt(k))
        out = [("slime", self.body, body, None), ("slime", self.drips, _m(), None), ("slimecore", self.spots, body, None), ("gape", self.mouth, body, None), ("fang", self.teeth, body, None)]
        for s in (-1, 1):
            at = body @ _m(s * 0.135, 0.43, 0.235)
            if sleep < 0.5:
                out += [("eyeball", self.eye, at, None), ("pupil", self.pupil, at @ _m(-s * 0.012, 0.012, 0.062), None)]
            else:
                out.append(("slime", self.lid, at, None))
        return out


class Scuttler(Someone):
    """An amber spider, quick and shy."""

    kind = "scuttler"

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.abdomen = self.mk(mesh.sphere(1.0, 20, 14).transformed(m3.scale(0.235, 0.20, 0.285)))
        self.stripes = self.mk(mesh.merge([_at(mesh.torus(r, 0.028, 22, 6).transformed(m3.scale(1.0, 1.0, 0.86)), 0, 0, z, 0, math.pi / 2) for r, z in ((0.200, 0.10), (0.222, -0.02), (0.186, -0.14))]))
        self.head = self.mk(mesh.sphere(1.0, 16, 10).transformed(m3.scale(0.145, 0.115, 0.15)))
        self.eyes = self.mk(mesh.merge([mesh.sphere(r, 8, 6).transformed(m3.translate(x, y, z)) for x, y, z, r in ((-0.05, 0.055, 0.118, 0.030), (0.05, 0.055, 0.118, 0.030), (-0.098, 0.062, 0.075, 0.021), (0.098, 0.062, 0.075, 0.021), (-0.03, 0.095, 0.075, 0.017), (0.03, 0.095, 0.075, 0.017))]))
        self.fangs = self.mk(mesh.merge([_horn([(s * 0.05, -0.02, 0.12), (s * 0.06, -0.06, 0.18), (s * 0.03, -0.13, 0.20)], 0.028) for s in (-1, 1)]))
        self.thigh = self.mk(mesh.tube([(0, 0.030, 0.030), (0.05, 0.036, 0.036), (0.33, 0.022, 0.022)], 7))
        self.shin = self.mk(mesh.tube([(0, 0.024, 0.024), (0.06, 0.026, 0.026), (0.42, 0.006, 0.006)], 6))

    def pose(self, t=0.0, *, gait=0.0, wind=0.0, strike=0.0, sleep=0.0, fuse=0.0) -> list:
        lunge = math.sin(min(1.0, strike) * math.pi)
        up = 0.30 - 0.14 * sleep + math.sin(t * 5.0) * 0.008
        body = _m(0, up, 0.02 + 0.10 * lunge, 0, -0.10 + 0.25 * lunge)
        out = [("chitin", self.abdomen, body @ _m(0, 0.05, -0.27, 0, 0.28), None), ("shell", self.stripes, body @ _m(0, 0.05, -0.27, 0, 0.28), None), ("shell", self.head, body, None),
               ("glint", self.eyes, body, _col((255, 206, 90), 0.15 if sleep > 0.5 else 1.0)), ("fang", self.fangs, body, None)]
        for i in range(8):
            s, k = (-1 if i % 2 else 1), i // 2
            a = (0.62, 1.22, 1.85, 2.48)[k]
            beat = gait * TAU * 2 + (math.pi if (k + (i % 2)) % 2 else 0.0)
            root = _point(body @ _m(s * 0.10, 0.0, 0.06 - k * 0.045))
            r = 0.60 - 0.12 * sleep
            foot = np.array([s * math.sin(a) * r, 0.05 * max(0.0, math.sin(beat)) * (gait > 0), math.cos(a) * r + 0.10 * math.cos(beat) * (gait > 0)])
            knee = limb(root, foot, 0.33, 0.42, (s * 0.35, 1.0, 0))
            out += [("shell", self.thigh, between(root, knee, 0.33), None), ("chitin", self.shin, between(knee, foot, 0.42), None)]
        return out


class PowderKeg(Someone):
    """A barrel that has got up on its feet, with a cord in its lid. Lit, it swells and glows through every seam."""

    kind = "bloat"

    def __init__(self, ctx=None):
        super().__init__(ctx)
        n = 14
        rows = [(-0.36, 0.235), (-0.30, 0.262), (-0.15, 0.315), (0.0, 0.335), (0.15, 0.315), (0.30, 0.262), (0.36, 0.235)]
        staves = []
        for i in range(n):
            a0, a1 = TAU * i / n + 0.018, TAU * (i + 1) / n - 0.018
            rings = [[(math.cos(a0) * r, y, -math.sin(a0) * r), (math.cos(a1) * r, y, -math.sin(a1) * r), (math.cos(a1) * r * 0.86, y, -math.sin(a1) * r * 0.86), (math.cos(a0) * r * 0.86, y, -math.sin(a0) * r * 0.86)] for y, r in rows]
            staves.append(facets(mesh.loft(rings)).shaded(0.80 + 0.22 * ((i * 7) % 5) / 4))
        lid = facets(mesh.tube([(0.29, 0.21, 0.21), (0.325, 0.21, 0.21)], 14))
        self.barrel = self.mk(mesh.merge([*staves, lid]))
        self.hoops = self.mk(mesh.merge([mesh.tube([(y - 0.030, r0, r0), (y - 0.030, r0 + 0.016, r0 + 0.016), (y + 0.030, r1 + 0.016, r1 + 0.016), (y + 0.030, r1, r1)], 26, caps=False) for y, r0, r1 in ((-0.24, 0.274, 0.296), (0.24, 0.296, 0.274))]))
        self.glow = self.mk(mesh.tube([(-0.34, 0.19, 0.19), (0.0, 0.284, 0.284), (0.30, 0.215, 0.215)], 16))
        self.brow = self.mk(mesh.merge([mesh.box(0.135, 0.030, 0.05).transformed(m3.translate(s * 0.10, 0.118, 0.318) @ m3.rotate_z(s * 0.42)) for s in (-1, 1)]))
        self.eyes = self.mk(mesh.merge([mesh.sphere(1.0, 10, 7).transformed(m3.translate(s * 0.10, 0.052, 0.312) @ m3.scale(0.052, 0.042, 0.025)) for s in (-1, 1)]))
        grin = [(x, -0.10 + (0.022 if i % 2 else -0.022), math.sqrt(max(0.0, 0.330 ** 2 - x * x)) + 0.004) for i, x in enumerate(np.linspace(-0.15, 0.15, 9))]
        self.grin = self.mk(mesh.sweep(grin, 0.015, 6))
        self.foot = self.mk(mesh.merge([mesh.tube([(0.0, 0.05, 0.05), (0.18, 0.045, 0.045)], 9), mesh.sphere(1.0, 10, 7).transformed(m3.translate(0, 0.035, 0.05) @ m3.scale(0.075, 0.045, 0.115))]))
        self.cord = [(0, 0.32, 0), (0.02, 0.42, 0.0), (0.07, 0.49, 0.03), (0.13, 0.47, 0.06), (0.15, 0.40, 0.07)]
        self.fusecord = self.mk(mesh.sweep(self.cord, 0.017, 7))
        self.spark = self.ball(0.05, 10, 7)

    def pose(self, t=0.0, *, gait=0.0, wind=0.0, strike=0.0, sleep=0.0, fuse=0.0) -> list:
        rise, left, right = self._step(gait)
        shake = fuse * math.sin(t * 46) * 0.022
        k = 1 + 0.14 * fuse * (0.75 + 0.25 * math.sin(t * 17)) + 0.012 * math.sin(t * 2.4)
        body = _m(shake, 0.52 * k + rise - 0.16 * sleep, 0, 0, 0.06 - 0.10 * fuse, 0.06 * math.sin(gait * TAU)) @ m3.scale(k)
        hot = 0.05 + 2.2 * fuse * (0.7 + 0.3 * math.sin(t * 21))
        out = [("keg", self.barrel, body, None), ("hoops", self.hoops, body, None), ("powder", self.glow, body @ m3.scale(0.985), (hot, hot, hot, 1.0)), ("gape", self.brow, body, None),
               ("glint", self.eyes, body, _col((255, 190, 90), 0.1 if sleep > 0.5 else 1.0)), ("powder", self.grin, body, (0.35 + fuse, 0.35 + fuse, 0.35 + fuse, 1.0)), ("fusecord", self.fusecord, body, None)]
        if sleep < 0.5:
            tip = self.cord[4 if fuse <= 0 else 3 if fuse < 0.5 else 1]
            s = (0.7 + 0.25 * math.sin(t * 31)) * (0.6 + 1.3 * fuse)
            out.append(("powder", self.spark, body @ _m(*tip, s=s), (2.0, 2.4, 2.6, 1.0)))
        out += [("boots", self.foot, _m(-0.13, left[1], left[0] + 0.02, 0.15), None), ("boots", self.foot, _m(0.13, right[1], right[0] + 0.02, -0.15), None)]
        return out


class Mimic(Someone):
    """The very chest you would find anywhere else. Then it opens."""

    kind = "mimic"

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.box = [(s, self.mk(d)) for s, d in props3d.chest_box()]
        self.lid = [(s, self.mk(d)) for s, d in props3d.chest_lid()]
        low, high, tongue = props3d.fangs()
        self.low, self.high, self.tongue = self.mk(low), self.mk(high), self.mk(tongue)
        self.eye, self.pupil = self.ball(0.075, 14, 9), self.ball(0.040, 10, 7)
        self.leg = self.mk(mesh.merge([facets(mesh.tube([(0.0, 0.03, 0.05), (0.05, 0.055, 0.06), (0.14, 0.04, 0.04)], 6)), *[_horn([(x, 0.03, 0.04), (x, 0.045, 0.10), (x, 0.0, 0.14)], 0.018) for x in (-0.03, 0.03)]]))

    def pose(self, t=0.0, *, gait=0.0, wind=0.0, strike=0.0, sleep=1.0, fuse=0.0) -> list:
        if sleep >= 1.0:                                            # as good as gold
            return [(s, p, _m(), None) for s, p in self.box] + [(s, p, _m(*props3d.HINGE), None) for s, p in self.lid]
        lunge = math.sin(min(1.0, strike) * math.pi)
        hop = 0.10 + 0.10 * abs(math.sin(gait * TAU)) + 0.06 * lunge
        gape = 0.86 + 0.10 * math.sin(t * 3.1) + 0.35 * wind - 0.75 * lunge
        body = _m(0, hop, 0.16 * lunge, 0, -0.10 + 0.30 * lunge)
        lid = body @ _m(*props3d.HINGE) @ m3.rotate_x(-gape)
        out = [(s, p, body, None) for s, p in self.box] + [(s, p, lid, None) for s, p in self.lid]
        out += [("fang", self.low, body, None), ("fang", self.high, lid, None), ("impskin", self.tongue, body @ _m(math.sin(t * 2.2) * 0.03, 0, 0, math.sin(t * 1.9) * 0.16), None)]
        for s in (-1, 1):
            at = lid @ _m(s * 0.17, 0.045, 0.30)
            out += [("eyeball", self.eye, at, None), ("pupil", self.pupil, at @ _m(0, -0.040, 0.035), None)]
        for i, (x, z) in enumerate(((-0.30, 0.18), (0.30, 0.18), (-0.30, -0.16), (0.30, -0.16))):
            out.append(("shell", self.leg, _m(x, 0.03 * max(0.0, math.sin(gait * TAU * 2 + i * math.pi / 2)), z, math.atan2(x, abs(z) + 0.2) * 0.7), None))
        return out


class GlimMage(Someone):
    """A small mage under a very wide hat, with a light of their own between the hands."""

    kind = "caster"

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.robe = self.mk(drape((0.13, 0.11), (0.33, 0.31), 0.74, BACK, 9, 0.09, 9, 54, 1.15))
        self.cape = self.mk(drape((0.09, 0.08), (0.25, 0.20), 0.20, BACK, 8, 0.05, 4, 40, 0.8))
        self.head = self.mk(mesh.sphere(1.0, 14, 9).transformed(m3.scale(0.115, 0.13, 0.115)))
        self.eyes = self.mk(mesh.merge([mesh.sphere(1.0, 8, 6).transformed(m3.translate(s * 0.045, 0.0, 0.105) @ m3.scale(0.022, 0.027, 0.014)) for s in (-1, 1)]))
        brim = [[(x * r, y + 0.035 * math.cos(2 * a), z * r) for a, (x, _y, z) in zip(np.arange(30) / 30 * TAU, mesh.ring(1, 1, 0, 30), strict=True)] for r, y in ((0.13, -0.022), (0.36, -0.012), (0.372, 0.0), (0.355, 0.012), (0.15, 0.030), (0.135, 0.07), (0.10, 0.22), (0.06, 0.36))]
        bend = [(0.03, 0.47, -0.05), (0.012, 0.54, -0.13)]
        for r, y, z in bend:
            brim.append([(x * r, y, z + q * r) for x, _y, q in mesh.ring(1, 1, 0, 30)])
        self.hat = self.mk(mesh.loft(brim))
        self.band = self.mk(mesh.tube([(0.034, 0.152, 0.152), (0.085, 0.138, 0.138)], 20, caps=False))
        self.beard = self.mk(mesh.tube([(-0.28, 0.008, 0.008), (-0.18, 0.055, 0.035), (-0.05, 0.085, 0.05), (0.0, 0.07, 0.04)], 10))
        self.sleeve = self.mk(mesh.tube([(0.0, 0.05, 0.05), (0.16, 0.055, 0.055), (0.31, 0.095, 0.095)], 10))
        self.hand, self.orb = self.ball(0.042, 9, 6), self.ball(0.105, 18, 12)
        self.shard = self.mk(facets(mesh.tube([(-0.05, 0.001, 0.001), (0.0, 0.020, 0.020), (0.05, 0.001, 0.001)], 4)))

    def pose(self, t=0.0, *, gait=0.0, wind=0.0, strike=0.0, sleep=0.0, fuse=0.0) -> list:
        rise, _l, _r = self._step(gait)
        lunge = math.sin(min(1.0, strike) * math.pi)
        y = rise + math.sin(t * 1.9) * 0.010 - 0.06 * sleep
        body = _m(0, y, 0, 0, 0.04 + 0.12 * lunge)
        head = body @ _m(0, 0.90, 0.02, math.sin(t * 0.9) * 0.12, 0.35 * sleep - 0.06)
        out = [("robe", self.robe, body @ _m(0, 0.80, 0), None), ("robe", self.cape, body @ _m(0, 0.83, 0), None), ("gape", self.head, head, None), ("claw", self.beard, head @ _m(0, -0.045, 0.085, 0, -0.25), None),
               ("glint", self.eyes, head, _col((190, 206, 255), 0.05 if sleep > 0.5 else 1.0)), ("robe", self.hat, head @ _m(0, 0.075, -0.01, 0, -0.14), None), ("gold", self.band, head @ _m(0, 0.075, -0.01, 0, -0.14), None)]
        orb = np.array([0.0, 0.66 + y + 0.03 * math.sin(t * 2.7) + 0.35 * wind, 0.38 + 0.26 * lunge])
        for s in (-1, 1):
            shoulder, hand = _point(body @ _m(s * 0.13, 0.74, 0.02)), orb + (s * 0.15, -0.035, -0.05)
            out += [("robe", self.sleeve, between(shoulder, hand, 0.31), None), ("flesh", self.hand, _m(*hand), None)]
        k = (0.45 + 0.9 * wind + 0.10 * math.sin(t * 9)) if sleep < 0.5 else 0.05
        out.append(("orb", self.orb, _m(*orb, s=0.72 + 0.30 * wind), (k, k, k, 1.0)))
        if sleep < 0.5:
            out += [("orb", self.shard, _m(*(orb + (math.cos(a) * 0.19, math.sin(a * 2) * 0.05, math.sin(a) * 0.19)), a, 0.4), None) for a in (t * 2.2 + i * TAU / 3 for i in range(3))]
        return out


class Wraith(Someone):
    """A pale hood with nothing below it but cloth that thins out into the air, and long hands."""

    kind = "wraith"

    def __init__(self, ctx=None):
        super().__init__(ctx)
        rows = 12
        rings = []
        for j in range(rows + 1):
            v = j / rows
            r = 0.17 + 0.17 * math.sin(v * 2.2) - 0.20 * max(0.0, v - 0.62) / 0.38
            rings.append([(math.cos(a) * r * (1 + 0.13 * v * math.cos(7 * a)), -0.95 * v - 0.08 * v * math.cos(5 * a + 1), -math.sin(a) * r * (1 + 0.13 * v * math.cos(7 * a)) - 0.50 * v * v) for a in np.arange(35) / 35 * TAU])
        self.shroud = self.mk(mesh.loft(rings[::-1], caps=False))
        self.hood = self.mk(mesh.loft([[(x * w, y, z * d + back) for x, _y, z in mesh.ring(1, 1, 0, 20)] for y, w, d, back in ((-0.13, 0.15, 0.13, 0.0), (0.0, 0.178, 0.17, 0.0), (0.10, 0.165, 0.17, -0.03), (0.18, 0.115, 0.13, -0.09), (0.24, 0.045, 0.06, -0.19))]))
        self.face = self.mk(_at(mesh.sphere(1.0, 14, 9).transformed(m3.scale(0.115, 0.135, 0.05)), 0, 0.02, 0.135, 0, -0.25))
        self.eyes = self.mk(mesh.merge([mesh.sphere(1.0, 8, 6).transformed(m3.translate(s * 0.047, 0.045, 0.180) @ m3.rotate_z(s * 0.4) @ m3.scale(0.030, 0.019, 0.012)) for s in (-1, 1)]))
        self.sleeve = self.mk(mesh.tube([(0.0, 0.04, 0.04), (0.18, 0.055, 0.05), (0.36, 0.10, 0.075)], 12, caps=False))
        self.claw = self.mk(mesh.merge([_horn([(x * 0.5, 0, 0), (x, 0.07, 0.02), (x * 1.15, 0.15, 0.0), (x * 1.0, 0.22, -0.05)], 0.017) for x in (-0.055, -0.018, 0.02, 0.058)]))

    def pose(self, t=0.0, *, gait=0.0, wind=0.0, strike=0.0, sleep=0.0, fuse=0.0) -> list:
        lunge = math.sin(min(1.0, strike) * math.pi)
        body = _m(math.sin(t * 1.1) * 0.03, 1.10 + math.sin(t * 1.9) * 0.05 * (1 - sleep) - 0.12 * sleep, 0, 0, 0.16 + 0.25 * lunge + 0.15 * (gait > 0))
        dim = 0.10 if sleep > 0.5 else 1.0
        out = [("gape", self.face, body, None), ("glint", self.eyes, body, _col((120, 210, 255), dim * 1.4))]
        for s in (-1, 1):
            shoulder = _point(body @ _m(s * 0.14, -0.10, 0.04))
            reach = np.array([s * (0.27 - 0.07 * lunge), 0.80 + 0.24 * wind + 0.05 * math.sin(t * 2.3 + s) - 0.35 * sleep, 0.36 + 0.24 * lunge])
            d = reach - shoulder
            arm = between(shoulder, reach, 0.36)
            out += [("shroud", self.sleeve, arm, None), ("claw", self.claw, between(reach, reach + d / np.linalg.norm(d)) @ m3.rotate_y(0.0), None)]
        out += [("shroud", self.shroud, body @ _m(0, -0.05, 0, 0, 0.05 * math.sin(t * 2.0)), None), ("shroud", self.hood, body, None)]
        return out


class Priest(Someone):
    """A tall robe and a crown with no one in them, and a staff that calls."""

    kind = "summoner"

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.robe = self.mk(drape((0.13, 0.11), (0.36, 0.33), 0.98, BACK, 11, 0.08, 10, 66, 1.3))
        self.mantle = self.mk(drape((0.10, 0.09), (0.32, 0.23), 0.26, BACK, 10, 0.05, 5, 50, 0.7))
        self.stole = self.mk(mesh.merge([_strip([(s * 0.075, 0.0, 0.115), (s * 0.085, -0.22, 0.175), (s * 0.095, -0.48, 0.225), (s * 0.105, -0.70, 0.285)], 0.05) for s in (-1, 1)]))
        self.cowl = self.mk(mesh.loft([[(x * w, y, z * d + back) for x, _y, z in mesh.ring(1, 1, 0, 20)] for y, w, d, back in ((-0.14, 0.12, 0.11, 0.0), (0.0, 0.148, 0.145, 0.0), (0.10, 0.138, 0.14, -0.02), (0.17, 0.08, 0.09, -0.04))]))
        self.face = self.mk(_at(mesh.sphere(1.0, 14, 9).transformed(m3.scale(0.10, 0.125, 0.04)), 0, 0.0, 0.122, 0, -0.18))
        self.ring = self.mk(_at(mesh.torus(0.078, 0.013, 24, 7).transformed(m3.scale(1, 1, 1.25)), 0, 0.0, 0.158, 0, math.pi / 2 - 0.18))
        crown = [mesh.tube([(0.0, 0.142, 0.140), (0.0, 0.156, 0.154), (0.06, 0.164, 0.162), (0.06, 0.148, 0.146)], 22, caps=False)]
        crown += [facets(mesh.tube([(0, 0.034, 0.014), (0.15 if k % 2 == 0 else 0.09, 0.002, 0.002)], 4)).transformed(m3.rotate_y(TAU * k / 8) @ m3.translate(0, 0.05, 0.154) @ m3.rotate_x(0.16)) for k in range(8)]
        self.crown = self.mk(mesh.merge(crown))
        self.sleeve = self.mk(mesh.tube([(0.0, 0.05, 0.05), (0.18, 0.06, 0.06), (0.36, 0.105, 0.085)], 11))
        self.hand = self.ball(0.042, 9, 6)
        half = [(math.cos(a) * 0.15, 0.86 + math.sin(a) * 0.15, 0) for a in np.linspace(-1.25, math.pi + 1.25, 16)]
        self.staff = self.mk(mesh.merge([mesh.tube([(-0.72, 0.016, 0.016), (0.70, 0.020, 0.020), (0.74, 0.04, 0.04)], 8), mesh.sweep(half, [0.006] + [0.022] * 14 + [0.006], 7)]))
        self.gem = self.mk(facets(mesh.tube([(-0.09, 0.002, 0.002), (-0.01, 0.062, 0.062), (0.03, 0.055, 0.055), (0.09, 0.002, 0.002)], 6)))

    def pose(self, t=0.0, *, gait=0.0, wind=0.0, strike=0.0, sleep=0.0, fuse=0.0) -> list:
        rise, _l, _r = self._step(gait)
        y = rise * 0.6 + math.sin(t * 1.6) * 0.012 - 0.06 * sleep
        lunge = math.sin(min(1.0, strike) * math.pi)
        body = _m(0, y, 0, 0, 0.03 + 0.12 * lunge)
        head = body @ _m(0, 1.17, 0.02, math.sin(t * 0.8) * 0.08, 0.35 * sleep)
        dim = 0.05 if sleep > 0.5 else 1.0
        out = [("vestment", self.robe, body @ _m(0, 1.03, 0), None), ("vestment", self.mantle, body @ _m(0, 1.07, 0), None), ("stole", self.stole, body @ _m(0, 0.98, 0.01), None), ("vestment", self.cowl, head, None),
               ("gape", self.face, head, None), ("glint", self.ring, head, _col((255, 120, 226), dim)), ("gold", self.crown, head @ _m(0, 0.095, -0.015, 0, -0.10), None)]
        grip = np.array([0.36, 0.76 + y + 0.24 * wind, 0.20 + 0.12 * lunge])
        other = np.array([-0.33, 0.72 + y + 0.30 * wind + 0.03 * math.sin(t * 2.4), 0.26])
        for s, hand in ((1, grip), (-1, other)):
            shoulder = _point(body @ _m(s * 0.15, 0.97, 0.02))
            out += [("vestment", self.sleeve, between(shoulder, hand, 0.36), None), ("flesh", self.hand, _m(*hand), None)]
        staff = _m(*grip, 0, 0.05 + 0.4 * lunge)
        glow = dim * (0.8 + 0.25 * math.sin(t * 4) + 1.6 * wind)
        out += [("gold", self.staff, staff, None), ("glint", self.gem, staff @ _m(0, 0.86 + 0.012 * math.sin(t * 3), 0, t * 1.4), _col((255, 96, 214), glow))]
        return out


class Imp(Someone):
    """A pest: all head, horns and wings."""

    kind = "imp"

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.head = self.mk(mesh.sphere(1.0, 18, 12).transformed(m3.scale(0.185, 0.165, 0.165)))
        self.body = self.mk(mesh.tube([(-0.20, 0.03, 0.03), (-0.12, 0.085, 0.075), (0.0, 0.095, 0.08), (0.08, 0.05, 0.05)], 10))
        self.horns = self.mk(mesh.merge([_horn([(s * 0.10, 0.11, 0.0), (s * 0.17, 0.20, 0.01), (s * 0.19, 0.30, 0.06), (s * 0.15, 0.37, 0.11)], 0.038) for s in (-1, 1)]))
        self.ears = self.mk(mesh.merge([facets(mesh.tube([(0, 0.05, 0.02), (0.17, 0.003, 0.003)], 5)).transformed(m3.translate(s * 0.16, 0.02, -0.02) @ m3.rotate_z(-s * 1.35)) for s in (-1, 1)]))
        self.eyes = self.mk(mesh.merge([mesh.sphere(1.0, 10, 7).transformed(m3.translate(s * 0.075, 0.03, 0.142) @ m3.rotate_z(s * 0.35) @ m3.scale(0.048, 0.036, 0.022)) for s in (-1, 1)]))
        self.teeth = self.mk(mesh.merge([facets(mesh.tube([(0, 0.016, 0.01), (0.05, 0.002, 0.002)], 4)).transformed(m3.translate(x, -0.055, 0.150) @ m3.rotate_x(math.pi)) for x in (-0.06, -0.02, 0.02, 0.06)]))
        self.limb_ = self.mk(mesh.tube([(0, 0.026, 0.026), (0.20, 0.020, 0.020), (0.23, 0.034, 0.034), (0.26, 0.01, 0.01)], 7))
        self.tail = self.mk(mesh.merge([mesh.sweep([(0, 0, 0), (0, -0.06, -0.14), (0.05, 0.02, -0.28), (0.09, 0.15, -0.33)], [0.022, 0.017, 0.013, 0.010], 6), facets(mesh.tube([(0, 0.045, 0.012), (0.10, 0.002, 0.002)], 4)).transformed(m3.translate(0.09, 0.14, -0.33))]))
        shape = [(0.0, 0.0), (0.12, 0.17), (0.34, 0.24), (0.31, 0.10), (0.24, 0.05), (0.21, -0.05), (0.13, -0.04), (0.08, -0.10)]
        self.wing = self.mk(mesh.extrude(shape, 0.008, 0.0)[0])
        self.wing2 = self.mk(mesh.extrude([(-x, y) for x, y in shape][::-1], 0.008, 0.0)[0])

    def pose(self, t=0.0, *, gait=0.0, wind=0.0, strike=0.0, sleep=0.0, fuse=0.0) -> list:
        lunge = math.sin(min(1.0, strike) * math.pi)
        up = 0.60 + 0.05 * math.sin(t * 5.2) - 0.24 * sleep
        body = _m(0, up, 0.14 * lunge, 0, 0.12 + 0.35 * lunge)
        flap = 0.35 + 0.55 * math.sin(t * 19) * (sleep < 0.5)
        out = [("impskin", self.head, body @ _m(0, 0.16, 0.02), None), ("impskin", self.body, body, None), ("horn", self.horns, body @ _m(0, 0.16, 0.02), None), ("impskin", self.ears, body @ _m(0, 0.16, 0.02), None),
               ("glint", self.eyes, body @ _m(0, 0.16, 0.02), _col((255, 228, 110), 0.05 if sleep > 0.5 else 1.0)), ("fang", self.teeth, body @ _m(0, 0.16, 0.02), None), ("impskin", self.tail, body @ _m(0, -0.12, -0.05, 0.2 * math.sin(t * 3)), None),
               ("wing", self.wing, body @ _m(0.05, 0.03, -0.07, flap), None), ("wing", self.wing2, body @ _m(-0.05, 0.03, -0.07, -flap), None)]
        for s in (-1, 1):
            a = _point(body @ _m(s * 0.08, 0.02, 0.03))
            out.append(("impskin", self.limb_, between(a, a + (s * 0.10, -0.02 + 0.10 * wind, 0.22)), None))
            b = _point(body @ _m(s * 0.05, -0.15, 0.0))
            out.append(("impskin", self.limb_, between(b, b + (s * 0.03, -0.22, 0.05 * math.sin(t * 5 + s))), None))
        return out


# ---------------------------------------------------------------------------- the big ones
class Brute(Someone):
    """A boulder of a thing with moss down its back, short legs and fists that reach the floor. Both go up before they come
    down."""

    kind = "brute"
    size = 1.2

    def __init__(self, ctx=None):
        super().__init__(ctx)
        rng = np.random.default_rng(3)

        def lump(rows, sides=14, rough=0.05):
            rings = [[(math.cos(a) * w * k, y, -math.sin(a) * d * k + back) for a, k in zip(np.arange(sides) / sides * TAU, rng.uniform(1 - rough, 1 + rough, sides), strict=True)] for y, w, d, back in rows]
            data = mesh.loft(rings)
            return mesh.MeshData(data.positions, data.normals, data.uvs * (2, 1), data.indices)

        self.trunk = self.mk(lump([(0.24, 0.20, 0.17, 0.0), (0.34, 0.30, 0.25, 0.0), (0.54, 0.36, 0.29, 0.0), (0.76, 0.44, 0.31, -0.02), (0.92, 0.42, 0.28, -0.04), (1.02, 0.25, 0.17, -0.05), (1.06, 0.08, 0.06, -0.05)]))
        self.moss = self.mk(lump([(0.40, 0.10, 0.05, -0.22), (0.56, 0.31, 0.16, -0.17), (0.78, 0.43, 0.23, -0.14), (0.97, 0.40, 0.25, -0.10), (1.08, 0.24, 0.18, -0.08), (1.13, 0.07, 0.06, -0.08)], 18, 0.09))
        self.head = self.mk(lump([(-0.13, 0.09, 0.08, 0.02), (-0.08, 0.145, 0.13, 0.02), (0.02, 0.155, 0.14, 0.0), (0.10, 0.12, 0.11, -0.01), (0.14, 0.05, 0.05, -0.01)], 12, 0.04))
        self.horns = self.mk(mesh.merge([_horn([(s * 0.11, 0.07, 0.0), (s * 0.24, 0.10, 0.02), (s * 0.31, 0.20, 0.07), (s * 0.29, 0.31, 0.12)], 0.052) for s in (-1, 1)]))
        self.eyes = self.mk(mesh.merge([mesh.sphere(1.0, 8, 6).transformed(m3.translate(s * 0.062, 0.02, 0.135) @ m3.scale(0.026, 0.019, 0.014)) for s in (-1, 1)]))
        self.brow = self.mk(facets(mesh.tube([(-0.15, 0.03, 0.03), (0.0, 0.045, 0.05), (0.15, 0.03, 0.03)], 6)).transformed(m3.translate(0, 0.062, 0.115) @ m3.rotate_z(math.pi / 2)))
        self.tusks = self.mk(mesh.merge([_horn([(s * 0.07, -0.08, 0.11), (s * 0.085, -0.04, 0.16), (s * 0.075, 0.02, 0.17)], 0.024) for s in (-1, 1)]))
        self.upper = self.mk(lump([(0.0, 0.115, 0.115, 0), (0.12, 0.135, 0.13, 0), (0.30, 0.10, 0.10, 0), (0.34, 0.085, 0.085, 0)], 10))
        self.fore = self.mk(lump([(0.0, 0.085, 0.085, 0), (0.12, 0.12, 0.115, 0), (0.28, 0.13, 0.125, 0), (0.36, 0.11, 0.11, 0)], 10))
        self.fist = self.mk(lump([(-0.12, 0.07, 0.07, 0), (-0.07, 0.15, 0.14, 0), (0.04, 0.165, 0.155, 0), (0.12, 0.10, 0.10, 0)], 9, 0.07))
        self.pad = self.mk(lump([(-0.05, 0.17, 0.16, 0), (0.04, 0.16, 0.15, 0), (0.10, 0.09, 0.09, 0), (0.13, 0.02, 0.02, 0)], 14, 0.10))
        self.leg = self.mk(lump([(0.0, 0.13, 0.17, 0.02), (0.08, 0.135, 0.16, 0.02), (0.26, 0.13, 0.13, 0), (0.36, 0.11, 0.11, 0)], 10))

    def pose(self, t=0.0, *, gait=0.0, wind=0.0, strike=0.0, sleep=0.0, fuse=0.0) -> list:
        rise, left, right = self._step(gait)
        lunge = math.sin(min(1.0, strike) * math.pi)
        y = rise + math.sin(t * 1.5) * 0.012 - 0.12 * sleep
        body = _m(0, y, -0.06 * wind, 0, 0.12 - 0.30 * wind + 0.38 * lunge, 0.05 * math.sin(gait * TAU))
        head = body @ _m(0, 1.02, 0.34, math.sin(t * 0.7) * 0.1, 0.10 + 0.35 * sleep - 0.25 * wind)
        out = [("hide", self.trunk, body, None), ("pelt", self.moss, body, None), ("hide", self.head, head, None), ("horn", self.horns, head, None), ("hide", self.brow, head, None), ("horn", self.tusks, head, None),
               ("glint", self.eyes, head, _col((255, 214, 90) if wind < 0.4 else (255, 90, 50), 0.05 if sleep > 0.5 else 1.0 + wind)),
               ("hide", self.leg, _m(-0.19, left[1] * 0.6, left[0] * 0.7, 0.15), None), ("hide", self.leg, _m(0.19, right[1] * 0.6, right[0] * 0.7, -0.15), None)]
        for s, swing in ((-1, right[0]), (1, left[0])):
            shoulder = _point(body @ _m(s * 0.42, 0.87, 0.0))
            low = np.array([s * 0.56, 0.24 + 0.02 * math.sin(t * 1.5), 0.20 + swing * 0.8])
            high = np.array([s * 0.33, 1.42, -0.08])
            down = np.array([s * 0.24, 0.22, 0.62])
            hand = low + (high - low) * wind + (down - low) * lunge * (1 - wind)
            elbow = limb(shoulder, hand, 0.34, 0.36, (s, 0.1, -0.5))
            hand = elbow + (hand - elbow) / max(1e-6, np.linalg.norm(hand - elbow)) * 0.36
            out += [("hide", self.upper, between(shoulder, elbow, 0.34), None), ("hide", self.fore, between(elbow, hand, 0.36), None), ("hide", self.fist, _m(*hand, s * 0.3), None), ("pelt", self.pad, _m(*shoulder, 0, 0, -s * 0.55), None)]
        return out


class Warden(Someone):
    """The Warden of the Hollow: red plate, a horned helm with a fire inside it, a cape and an axe as long as you are tall. It
    lifts the axe over its shoulder before a blow, and puts its head down before a charge."""

    kind = "boss1"
    size = 1.7

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.chest = self.mk(mesh.tube([(0.74, 0.21, 0.17), (0.84, 0.235, 0.19), (1.06, 0.33, 0.25), (1.26, 0.36, 0.25), (1.38, 0.26, 0.19), (1.44, 0.12, 0.11)], 18))
        self.gut = self.mk(mesh.tube([(0.60, 0.24, 0.19), (0.70, 0.235, 0.185), (0.80, 0.215, 0.175)], 16))
        self.belt = self.mk(mesh.merge([mesh.tube([(0.665, 0.252, 0.205), (0.735, 0.250, 0.203)], 20, caps=False), mesh.sphere(1.0, 12, 8).transformed(m3.translate(0, 0.70, 0.205) @ m3.scale(0.065, 0.065, 0.03))]))
        plates = []
        for k in range(8):
            a = TAU * k / 8 + TAU / 16
            plates.append(_block((0, -0.15, 0), (0.17, 0.30, 0.035), np.random.default_rng(k), 0.012).transformed(m3.rotate_y(a) @ m3.translate(0, 0.70, 0.225) @ m3.rotate_x(-0.30)))
        self.skirt = self.mk(mesh.merge(plates))
        sun = mesh.extrude([(math.cos(a) * r, math.sin(a) * r) for a, r in zip(np.arange(16) / 16 * TAU, [0.13, 0.07] * 8, strict=True)], 0.02)[0]
        self.trim = self.mk(mesh.merge([sun.transformed(m3.translate(0, 1.17, 0.250) @ m3.rotate_x(-0.18)), _at(mesh.torus(1.0, 0.05, 26, 7).transformed(m3.scale(0.30, 0.4, 0.215)), 0, 1.345, 0)]))
        helm = [(-0.17, 0.135, 0.135), (-0.12, 0.165, 0.175), (0.02, 0.172, 0.185), (0.10, 0.150, 0.165), (0.18, 0.075, 0.085), (0.21, 0.012, 0.012)]
        self.helm = self.mk(mesh.merge([mesh.tube(helm, 18), facets(mesh.tube([(-0.16, 0.02, 0.035), (0.06, 0.03, 0.05), (0.24, 0.012, 0.09)], 5)).transformed(m3.translate(0, 0.02, -0.02))]))
        self.visor = self.mk(mesh.merge([mesh.box(0.29, 0.055, 0.06).transformed(m3.translate(0, 0.015, 0.160)), mesh.box(0.05, 0.16, 0.06).transformed(m3.translate(0, -0.07, 0.158))]))
        self.eyes = self.mk(mesh.merge([mesh.sphere(1.0, 10, 6).transformed(m3.translate(s * 0.075, 0.015, 0.184) @ m3.scale(0.046, 0.017, 0.012)) for s in (-1, 1)]))
        self.horns = self.mk(mesh.merge([_horn([(s * 0.14, 0.05, 0.0), (s * 0.33, 0.07, 0.02), (s * 0.44, 0.22, 0.06), (s * 0.42, 0.42, 0.14)], 0.062) for s in (-1, 1)]))
        self.pad = self.mk(mesh.merge([mesh.sphere(1.0, 16, 10).transformed(m3.scale(0.215, 0.155, 0.205)), _at(mesh.torus(0.185, 0.022, 22, 6), 0, -0.045, 0), *[facets(mesh.tube([(0, 0.045, 0.045), (0.19, 0.003, 0.003)], 6)).transformed(m3.translate(x, 0.12, z)) for x, z in ((0.0, 0.0), (0.0, 0.11), (0.0, -0.11))]]))
        self.upper = self.mk(mesh.tube([(0, 0.095, 0.095), (0.34, 0.085, 0.085)], 11))
        self.fore = self.mk(mesh.tube([(0, 0.085, 0.085), (0.08, 0.115, 0.115), (0.30, 0.105, 0.105), (0.36, 0.125, 0.125)], 12))
        self.fist = self.ball(0.105, 12, 8)
        self.leg = self.mk(mesh.merge([mesh.tube([(0.0, 0.115, 0.13), (0.10, 0.10, 0.11), (0.34, 0.125, 0.125), (0.42, 0.10, 0.10), (0.68, 0.12, 0.12)], 12), mesh.sphere(1.0, 12, 8).transformed(m3.translate(0, 0.06, 0.10) @ m3.scale(0.115, 0.065, 0.19)), mesh.sphere(0.115, 12, 8).transformed(m3.translate(0, 0.40, 0.04))]))
        self.cape = self.mk(drape((0.30, 0.17), (0.62, 0.52), 1.16, (0.18, math.pi - 0.18), 9, 0.08, 12, 44, 1.1))
        self.haft = self.mk(mesh.merge([mesh.tube([(-0.62, 0.028, 0.028), (1.02, 0.030, 0.030)], 9), facets(mesh.tube([(-0.74, 0.002, 0.002), (-0.62, 0.045, 0.045)], 6)), facets(mesh.tube([(1.02, 0.045, 0.045), (1.24, 0.002, 0.002)], 6))]))
        side = [(0.03, 0.62), (0.08, 0.72), (0.20, 0.70), (0.36, 0.47), (0.45, 0.72), (0.45, 0.86), (0.36, 1.11), (0.20, 0.90), (0.08, 0.88), (0.03, 0.98)]
        blades = [mesh.merge(mesh.extrude([(k * x, y) for x, y in (side if k > 0 else side[::-1])], 0.05, 0.018)) for k in (1, -1)]
        self.blade = self.mk(facets(mesh.merge([b.transformed(m3.translate(0, 0, -0.025)) for b in blades])))
        self.runes = self.mk(mesh.merge([mesh.box(0.018, 0.20, 0.062).transformed(m3.translate(s * 0.25, 0.80, 0)) for s in (-1, 1)] + [mesh.sphere(0.055, 12, 8).transformed(m3.translate(0, 0.80, 0))]))

    def pose(self, t=0.0, *, gait=0.0, wind=0.0, strike=0.0, sleep=0.0, fuse=0.0) -> list:
        rise, left, right = self._step(gait)
        lunge = math.sin(min(1.0, strike) * math.pi)
        y = rise + math.sin(t * 1.4) * 0.012 - 0.10 * sleep - 0.08 * fuse
        body = _m(0, y, -0.18 * fuse, -0.30 * wind + 0.42 * lunge, 0.06 - 0.12 * wind + 0.32 * lunge + 0.62 * fuse)
        head = body @ _m(0, 1.52, 0.05, 0.25 * wind, 0.05 + 0.4 * sleep + 0.30 * fuse)
        left, right = (left[0] + 0.20 * fuse, left[1]), (right[0] - 0.22 * fuse, right[1])
        hot = 0.05 if sleep > 0.5 else 1.0 + 1.4 * max(wind, fuse) + 0.15 * math.sin(t * 7)
        out = [("plate", self.chest, body, None), ("darkplate", self.gut, body, None), ("gold", self.belt, body, None), ("plate", self.skirt, body, None), ("gold", self.trim, body, None), ("plate", self.helm, head, None), ("gape", self.visor, head, None),
               ("ember", self.eyes, head, (hot, hot, hot, 1.0)), ("horn", self.horns, head, None), ("cape", self.cape, body @ _m(0, 1.36, -0.05, 0, 0.10 + 0.03 * math.sin(t * 1.7) + 0.25 * (gait > 0)), None),
               ("darkplate", self.leg, _m(-0.17, left[1], left[0] * 1.4, 0.18), None), ("darkplate", self.leg, _m(0.17, right[1], right[0] * 1.4, -0.18), None)]
        # the axe: across the body, over the shoulder, down
        rest, high, low, trail = (np.array([0.42, 0.92, 0.34]), 0.30, -0.92), (np.array([0.40, 1.52, -0.10]), -0.95, -0.35), (np.array([0.10, 0.80, 0.62]), 1.75, -0.10), (np.array([0.52, 0.74, 0.10]), -1.70, -0.45)
        if fuse > 0:                                                  # before a charge it trails behind
            high, wind = trail, fuse
        k0, k1 = (rest, high) if lunge <= 0 else (high if wind > 0 else rest, low)
        k = wind if lunge <= 0 else lunge
        k = k * k * (3 - 2 * k)
        grip, lean, tip = k0[0] + (k1[0] - k0[0]) * k, k0[1] + (k1[1] - k0[1]) * k, k0[2] + (k1[2] - k0[2]) * k
        axe = _m(grip[0], grip[1] + y, grip[2], 0, lean, tip)
        out += [("oak", self.haft, axe, None), ("steel", self.blade, axe, None), ("ember", self.runes, axe, (hot * 0.6, hot * 0.6, hot * 0.6, 1.0))]
        for s, along in ((1, 0.0), (-1, 0.40 if lunge or wind else 0.46)):
            shoulder = _point(body @ _m(s * 0.38, 1.28, 0.0))
            hand = _point(axe @ _m(0, along, 0))
            elbow = limb(shoulder, hand, 0.34, 0.36, (s, -0.5, -0.4))
            hand = elbow + (hand - elbow) / max(1e-6, np.linalg.norm(hand - elbow)) * 0.36
            out += [("darkplate", self.upper, between(shoulder, elbow, 0.34), None), ("plate", self.fore, between(elbow, hand, 0.36), None), ("darkplate", self.fist, _m(*hand), None), ("plate", self.pad, _m(shoulder[0], shoulder[1] + 0.05, shoulder[2], 0, 0, -s * 0.42), None)]
        return out


class LanternEater(Someone):
    """The Lantern Eater: a hill of black hide that is mostly mouth, lit from inside by everything it has swallowed. The last
    lantern still hangs from a stalk over its head, to bring in the next one."""

    kind = "boss2"
    size = 2.1

    def __init__(self, ctx=None):
        super().__init__(ctx)
        rng = np.random.default_rng(8)

        def hill(rows, sides=26, rough=0.03, u=3):
            rings = []
            for y, w, d, back in rows:
                k = rng.uniform(1 - rough, 1 + rough, sides)
                rings.append([(math.cos(a) * w * j, y, -math.sin(a) * d * j + back) for a, j in zip(np.arange(sides) / sides * TAU, k, strict=True)])
            data = mesh.loft(rings)
            return mesh.MeshData(data.positions, data.normals, data.uvs * (u, 1.5), data.indices)

        self.jaw = self.mk(hill([(0.02, 0.62, 0.56, -0.05), (0.10, 0.80, 0.74, -0.03), (0.26, 0.90, 0.84, 0.0), (0.42, 0.88, 0.84, 0.03), (0.50, 0.82, 0.79, 0.05), (0.47, 0.70, 0.67, 0.05), (0.34, 0.52, 0.50, 0.04)]))
        # the upper half hangs on a hinge at the back: y = 0 is the line of the mouth
        self.crown = self.mk(hill([(0.13, 0.52, 0.50, 0.70), (0.02, 0.72, 0.69, 0.72), (0.0, 0.84, 0.82, 0.73), (0.10, 0.90, 0.88, 0.71), (0.30, 0.86, 0.84, 0.66), (0.52, 0.70, 0.70, 0.60), (0.70, 0.44, 0.46, 0.53), (0.79, 0.14, 0.16, 0.48)]))
        self.gullet = self.mk(mesh.sphere(1.0, 24, 14).transformed(m3.scale(0.74, 0.20, 0.70)))
        self.throat = self.mk(mesh.sphere(1.0, 24, 14).transformed(m3.scale(0.66, 0.34, 0.62)))

        def teeth(r, d, n, big, up):
            out = []
            for i, a in enumerate(np.linspace(math.pi + 0.18, TAU - 0.18, n)):
                t = big * (0.72 + 0.28 * math.sin(i * 2.4) ** 2) * (1.15 if i in (2, n - 3) else 1.0)
                m = m3.translate(math.cos(a) * r, 0, -math.sin(a) * d) @ m3.rotate_y(a + math.pi / 2) @ (m3.rotate_x(0.12) if up else m3.rotate_x(math.pi - 0.12))
                out.append(facets(mesh.tube([(-0.03, 0.070, 0.046), (t * 0.55, 0.044, 0.030), (t, 0.003, 0.003)], 6)).transformed(m))
            return mesh.merge(out)

        self.low, self.high = self.mk(teeth(0.76, 0.74, 11, 0.30, True)), self.mk(teeth(0.78, 0.76, 12, 0.34, False))
        spikes = []
        for a, h, t in ((1.57, 0.60, 0.50), (0.75, 0.52, 0.42), (2.39, 0.52, 0.42), (1.57, 0.30, 0.36), (0.35, 0.30, 0.36), (2.79, 0.30, 0.36), (1.10, 0.26, 0.32), (2.04, 0.26, 0.32), (1.57, 0.78, 0.36)):
            r = 0.86 * math.sqrt(max(0.05, 1 - (h / 0.84) ** 2))
            d = np.array([math.cos(a) * r, h * 0.9 + 0.12, -math.sin(a) * r * 0.9])
            d /= np.linalg.norm(d)
            spikes.append(facets(mesh.tube([(-0.05, 0.085, 0.085), (t, 0.004, 0.004)], 6)).transformed(between((math.cos(a) * r, h, -math.sin(a) * r + 0.60), (math.cos(a) * r + d[0], h + d[1], -math.sin(a) * r + 0.60 + d[2]))))
        self.spikes = self.mk(mesh.merge(spikes))
        self.eyes = self.mk(mesh.merge([mesh.sphere(1.0, 12, 8).transformed(m3.translate(s * x, y, z) @ m3.scale(r, r * 0.8, r * 0.6)) for s in (-1, 1) for x, y, z, r in ((0.40, 0.34, 1.36, 0.085), (0.62, 0.40, 1.20, 0.055), (0.24, 0.52, 1.26, 0.050))]))
        self.lids = self.mk(mesh.merge([facets(mesh.tube([(-0.15, 0.03, 0.03), (0.0, 0.085, 0.09), (0.15, 0.03, 0.03)], 6)).transformed(m3.translate(s * 0.41, 0.425, 1.345) @ m3.rotate_z(math.pi / 2 + s * 0.45)) for s in (-1, 1)]))
        self.lure = [(0, 0.76, 0.55), (0, 1.18, 0.62), (0, 1.42, 0.92), (0, 1.40, 1.24), (0, 1.28, 1.36)]
        self.stalk = self.mk(mesh.sweep(self.lure, [0.075, 0.052, 0.036, 0.024, 0.014], 9))
        cage = [mesh.tube([(-0.135, 0.078, 0.078), (-0.115, 0.092, 0.092), (-0.10, 0.070, 0.070)], 12), mesh.tube([(0.09, 0.078, 0.078), (0.10, 0.100, 0.100), (0.155, 0.040, 0.040), (0.185, 0.02, 0.02)], 12)]
        cage += [_bar((math.cos(a) * 0.075, -0.11, math.sin(a) * 0.075), (math.cos(a) * 0.075, 0.10, math.sin(a) * 0.075), 0.009, 5) for a in np.arange(6) / 6 * TAU]
        self.cage = self.mk(mesh.merge(cage))
        self.glass = self.mk(mesh.tube([(-0.10, 0.05, 0.05), (-0.05, 0.064, 0.064), (0.05, 0.062, 0.062), (0.095, 0.045, 0.045)], 12))
        self.core = self.mk(mesh.merge([mesh.sphere(1.0, 14, 9).transformed(m3.translate(x, y, z) @ m3.scale(r, r * 0.7, r)) for x, y, z, r in ((-0.30, 0.44, 0.30, 0.11), (0.05, 0.46, 0.42, 0.13), (0.34, 0.44, 0.22, 0.10), (-0.06, 0.45, 0.02, 0.12))]))
        self.eaten = self.mk(mesh.merge([mesh.merge(cage).transformed(_m(x, y, z, turn, lean, tip, 1.25)) for x, y, z, turn, lean, tip in ((-0.30, 0.62, 0.30, 0.3, 0.5, 0.5), (0.05, 0.62, 0.42, 0.0, 0.3, -0.35), (0.34, 0.62, 0.22, 0.9, -0.3, -0.7), (-0.06, 0.60, 0.02, 0.4, 0.9, 0.2))]))
        self.lights = self.mk(mesh.merge([mesh.tube([(-0.10, 0.05, 0.05), (-0.05, 0.064, 0.064), (0.05, 0.062, 0.062), (0.095, 0.045, 0.045)], 10).transformed(_m(x, y, z, turn, lean, tip, 1.25)) for x, y, z, turn, lean, tip in ((-0.30, 0.62, 0.30, 0.3, 0.5, 0.5), (0.05, 0.62, 0.42, 0.0, 0.3, -0.35), (0.34, 0.62, 0.22, 0.9, -0.3, -0.7), (-0.06, 0.60, 0.02, 0.4, 0.9, 0.2))]))
        self.upper = self.mk(mesh.tube([(0, 0.13, 0.13), (0.10, 0.145, 0.145), (0.44, 0.10, 0.10)], 10))
        self.fore = self.mk(mesh.tube([(0, 0.10, 0.10), (0.12, 0.125, 0.12), (0.40, 0.10, 0.10)], 10))
        self.paw = self.mk(mesh.merge([mesh.sphere(1.0, 12, 8).transformed(m3.scale(0.16, 0.09, 0.17)), *[_horn([(x, 0.02, 0.10), (x * 1.3, 0.05, 0.22), (x * 1.4, -0.05, 0.32)], 0.042) for x in (-0.10, -0.03, 0.04, 0.11)]]))
        self.tail = self.mk(mesh.sweep([(0, 0.32, -0.70), (0.10, 0.22, -1.02), (0.30, 0.13, -1.22), (0.56, 0.09, -1.24), (0.74, 0.10, -1.10)], [0.30, 0.20, 0.13, 0.075, 0.02], 11))

    def pose(self, t=0.0, *, gait=0.0, wind=0.0, strike=0.0, sleep=0.0, fuse=0.0) -> list:
        rise, left, right = self._step(gait)
        lunge = math.sin(min(1.0, strike) * math.pi)
        breath = math.sin(t * 1.3)
        gape = 0.40 + 0.05 * breath + 0.38 * wind - 0.42 * lunge - 0.33 * sleep
        body = _m(0, 0.04 + rise + 0.01 * breath, 0.12 * lunge, 0, 0.10 * lunge - 0.06 * wind, 0.03 * math.sin(gait * TAU))
        top = body @ _m(0, 0.50, -0.72) @ m3.rotate_x(-gape)
        hot = (0.30 if sleep > 0.5 else 0.9) + 0.15 * math.sin(t * 5.1) + 1.6 * wind
        fire = (hot, hot, hot, 1.0)
        out = [("maw", self.jaw, body, None), ("maw", self.crown, top, None), ("gullet", self.gullet, body @ _m(0, 0.37, 0.03), fire), ("gullet", self.throat, top @ _m(0, 0.12, 0.66), (hot * 0.45, hot * 0.45, hot * 0.45, 1.0)),
               ("fang", self.low, body @ _m(0, 0.47, 0.05), None), ("fang", self.high, top @ _m(0, 0.04, 0.73), None), ("spine", self.spikes, top, None), ("maw", self.tail, body @ _m(tip=0.04 * math.sin(t * 1.7)), None),
               ("glint", self.eyes, top, _col((255, 196, 70), 0.03 if sleep > 0.5 else 1.0 + wind)), ("maw", self.lids, top, None), ("maw", self.stalk, top, None)]
        dim = 0.10 * hot
        inside = body @ _m(0, -0.10 - 0.10 * lunge - 0.12 * sleep, 0)
        out += [("lampbrass", self.eaten, inside, None), ("lampglass", self.lights, inside, (0.32 * hot, 0.26 * hot, 0.20 * hot, 1.0)), ("ember", self.core, inside, (dim, dim, dim, 1.0))]
        tip = _point(top @ _m(*self.lure[-1]))
        lamp = _m(tip[0], tip[1], tip[2], 0, 0.10 * math.sin(t * 2.1), 0.10 * math.sin(t * 1.6)) @ _m(0, -0.20, 0, s=1.25)
        glow = 0.10 if sleep > 0.5 else 0.8 + 0.12 * math.sin(t * 11)
        out += [("lampbrass", self.cage, lamp, None), ("lampglass", self.glass, lamp, (glow, glow, glow, 1.0))]
        self.lamp = _point(lamp)
        for s, foot in ((-1, right), (1, left)):
            shoulder = _point(body @ _m(s * 0.76, 0.42, 0.20))
            hand = np.array([s * (1.02 - 0.10 * lunge), 0.10 + foot[1], 0.62 + foot[0] + 0.22 * lunge])
            elbow = limb(shoulder, hand, 0.44, 0.40, (s, 0.9, -0.2))
            hand = elbow + (hand - elbow) / max(1e-6, np.linalg.norm(hand - elbow)) * 0.40
            out += [("maw", self.upper, between(shoulder, elbow, 0.44), None), ("maw", self.fore, between(elbow, hand, 0.40), None), ("maw", self.paw, _m(hand[0], hand[1], hand[2], -s * 0.15), None)]
        return out


KINDS = {c.kind: c for c in (Hero, Gloomling, Scuttler, PowderKeg, Mimic, GlimMage, Brute, Wraith, Priest, Imp, Warden, LanternEater)}


class Cast:
    """Everyone, made when first met. ``add`` puts someone on the stage and ``draw`` hands the lot to the renderer."""

    def __init__(self, kit):
        self.kit = kit
        self._made: dict = {}
        self.queue: list = []

    def __getitem__(self, kind: str) -> Someone:
        if kind not in self._made:
            self._made[kind] = KINDS[kind](self.kit.ctx)
        return self._made[kind]

    def add(self, parts) -> None:
        self.queue += parts

    def draw(self, r) -> int:
        """The same piece several times over goes out in one call."""
        by: dict = {}
        for surface, part, m, tint in self.queue:
            by.setdefault((surface, id(part)), (part, [], []))
            _p, mats, tints = by[(surface, id(part))]
            mats.append(m)
            tints.append(tint or (1.0, 1.0, 1.0, 1.0))
        for (surface, _i), (part, mats, tints) in by.items():
            r.draw_instanced(part, self.kit.surface(surface), np.array(mats, np.float32), np.array(tints, np.float32))
        self.queue = []
        return len(by)

    def release(self) -> None:
        for one in self._made.values():
            one.release()
        self._made = {}

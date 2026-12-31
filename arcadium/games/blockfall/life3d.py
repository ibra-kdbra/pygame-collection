"""What goes on in the House of Hours beside the game: lamps on ropes swing, small worlds go round, dust hangs in the light. And now
and then somebody comes by: a robin on the sill, an orange that has decided to go swimming, a train across the harbour.

Nothing here knows the rules, or takes from the game's dice. All of it keeps to the two outermost openings and to what is in front of
them (``EDGE``), so nothing ever comes between you and the window. Whatever can be heard (``sound.FAR``) can be seen as well:
``Life.heard`` tells when it begins. With little motion wanted, nobody comes by and nothing moves.

Metres, as in the hall.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ...engine import fx3d, mesh
from ...engine import math3d as m3
from ...engine.renderer3d import PointLight
from . import art3d, window3d
from .effects3d import Bits, ease
from .halls3d import at, block, lathe, rod, together

F32 = np.float32
EDGE = art3d.LANCET + art3d.LANCET_HALF + 0.12       # nothing that lives is ever seen nearer to the middle than this
IN = art3d.CLEAR_HALF
BASE = art3d.SILL - window3d.RIM                     # the outermost openings' sills
# how long each of them stays, in seconds
LASTS = {"bf_robin": 5.4, "bf_globe": 2.6, "bf_page": 2.2, "bf_orange": 3.4, "bf_gull": 4.4, "bf_boat": 12.3, "bf_train": 6.4, "bf_pigeon": 6.0, "bf_steam": 3.6,
         "bf_sled": 7.0, "bf_icicle": 1.0, "bf_groan": 2.4, "bf_orrery": 5.0, "bf_comet": 1.7, "bf_scope": 1.6, "bf_shutter": 1.4, "bf_hawk": 11.0, "bf_dune": 4.2}
STAY = 3                                             # so many pages, or oranges, lie about before somebody tidies up
DROP = 0.42, 0.84, 1.28                              # an orange: it lands, it lands again, and then there is water
LET_GO, BREAKS = 0.08, 0.86                          # an icicle


@dataclass(frozen=True)
class Air:
    """What hangs in a hall's air."""
    many: int
    size: float
    light: tuple                                     # linear
    fall: float = 0.0                                # metres a second
    drift: float = 0.0
    top: float = 4.7
    sway: float = 0.03


AIRS = {"dawn": Air(110, 0.013, (0.50, 0.30, 0.14), 0.012, 0.018), "noon": Air(44, 0.012, (0.34, 0.32, 0.26), 0.010, 0.012), "dusk": Air(80, 0.013, (0.44, 0.22, 0.09), 0.010, -0.015),
        "aurora": Air(150, 0.022, (0.42, 0.54, 0.62), 0.26, 0.03, sway=0.12), "stars": Air(60, 0.012, (0.24, 0.27, 0.42), 0.004, 0.006), "eclipse": Air(120, 0.012, (0.46, 0.22, 0.09), 0.03, 0.30, 2.6, 0.05)}
TURNS = {"a hanging world, 0.78": 0.10, "a hanging world, 0.56": -0.17, "a hanging world, 0.34": 0.31, "a small world, 0.026": 0.36, "a small world, 0.02": 0.36, "a small world, 0.016": -0.62}


def through(side: float, u: float, y: float, back: float = 0.0) -> np.ndarray:
    """A point ``back`` metres outside that is seen in the opening on this ``side`` (-1: left, 1: right). ``u`` is where in it: -1 at
    its outer edge, 1 at its inner one, and ``y`` how high over the hall's floor it seems to be."""
    eye = np.array((0.0, art3d.EYE, art3d.AWAY))
    seen = np.array((side * (art3d.CLEAR - u * IN), y, 0.0))
    return eye + (seen - eye) * (art3d.AWAY + back) / art3d.AWAY


def smaller(back: float) -> float:
    """How much bigger something has to be, so far outside, to look as if it were in the opening."""
    return (art3d.AWAY + back) / art3d.AWAY


def heading(dx: float, dz: float) -> float:
    """How far round something that looks along +x has to turn to look that way."""
    return math.atan2(-dz, dx)


# ---------------------------------------------------------------------------- who comes by
def bird(kit, name: str, back, breast, belly, beak, long: float = 1.0, span: float = 1.0, light: float = 0.0) -> None:
    """Looking along +x with its feet at the origin, 14 cm long. Its wings (one of them, twice) are a thing of their own. ``light``: how
    much of it is seen against the sky, where nothing in the hall shines on it."""
    skin = {k: kit.plain(f"{name}'s {k}", c, 0.7, emissive=c, emissive_strength=light) for k, c in (("back", back), ("breast", breast), ("belly", belly), ("beak", beak))}

    def ball(r, where, scale=(1, 1, 1)):
        return mesh.sphere(r, 14, 10).transformed(m3.translate(*where) @ m3.scale(scale))

    parts = [(ball(0.040, (0.0, 0.056, 0), (1.35, 0.95, 0.95)), skin["belly"]), (ball(0.040, (-0.008, 0.066, 0), (1.35, 0.86, 1.0)), skin["back"]), (ball(0.032, (0.026, 0.066, 0), (1.0, 1.05, 0.92)), skin["breast"]),
             (ball(0.027, (0.046, 0.104, 0)), skin["back"]), (ball(0.023, (0.056, 0.098, 0), (1.0, 1.0, 0.95)), skin["breast"]),
             (mesh.tube([(0, 0.006, 0.006), (0.020, 0.001, 0.001)], 8).transformed(m3.translate(0.076, 0.100, 0) @ m3.rotate_z(-math.pi / 2)), skin["beak"]),
             (mesh.box(0.075 * long, 0.006, 0.026).transformed(m3.translate(-0.055 - 0.037 * long, 0.062, 0) @ m3.rotate_z(-0.25)), skin["back"])]
    for s in (-1, 1):
        parts += [(ball(0.0045, (0.062, 0.110, s * 0.021)), kit.dark), (mesh.box(0.004, 0.030, 0.004).transformed(m3.translate(0.006, 0.015, s * 0.014)), skin["beak"])]
    kit.loose(name, together(parts))
    wing = mesh.sphere(1.0, 14, 8).transformed(m3.translate(-0.006, 0, 0.060 * span) @ m3.scale((0.032, 0.0045, 0.064 * span)))
    if span > 2.0:                                   # one that sails: the outer half of its wing leans back
        hand = mesh.sphere(1.0, 14, 8).transformed(m3.translate(-0.010, 0, 0.105 * span) @ m3.rotate_y(-0.42) @ m3.translate(0, 0, 0.034 * span) @ m3.scale((0.022, 0.0040, 0.046 * span)))
        wing = mesh.merge([wing, hand])
    kit.loose(f"{name}'s wings", [(wing, skin["back"])])


def furnish(kit) -> None:
    """What comes by in this hall and what lies about in it, for ``halls3d.Hall``: none of it has a place of its own."""
    {"dawn": _library, "noon": _bath, "dusk": _station, "aurora": _ice, "stars": lambda _kit: None, "eclipse": _lookout}[kit.hall](kit)


def _library(kit) -> None:
    bird(kit, "a robin", (112, 84, 58), (232, 92, 34), (236, 226, 208), (70, 58, 48))
    n = 5                                            # a page: it isn't quite flat any more
    x = np.linspace(-0.5, 0.5, n)
    p = np.array([(a * 0.17, 0.016 * (1 - 4 * a * a), b * 0.23) for b in (-0.5, 0.5) for a in x], F32)
    idx = np.array([(i, i + n, i + n + 1, i, i + n + 1, i + 1) for i in range(n - 1)]).reshape(-1)
    kit.loose("a page", [(mesh.MeshData(p, None, p[:, [0, 2]], idx), kit.plain("a loose page", (240, 226, 194), 0.8, double_sided=True, translucency=0.4))])


def _bath(kit) -> None:
    kit.loose("an orange", [(mesh.sphere(0.056, 18, 12), kit.plain("oranges", (255, 142, 30), 0.42, translucency=0.2))])
    bird(kit, "a gull", (196, 206, 218), (250, 248, 244), (250, 248, 244), (240, 176, 40), 1.0, 2.7, 0.55)
    white, blue, red = (kit.plain(f"a boat's {part}", c, 0.5, emissive=c, emissive_strength=0.5, double_sided=True) for part, c in (("cabin", (250, 248, 240)), ("hull", (30, 74, 128)), ("funnel", (214, 58, 40))))
    # a metre long, looking along +x, the water at 0
    side = np.array([(-0.50, 0.10), (-0.48, -0.03), (0.36, -0.03), (0.52, 0.14)])
    hull = []
    for wide0, wide1 in ((0.13, 0.13),):
        a = np.array([(x_, y_, wide0 * (0.25 if x_ > 0.5 else 1.0)) for x_, y_ in side], F32)
        b = a * (1, 1, -wide1 / wide0)
        for i in range(4):
            j = (i + 1) % 4
            hull.append(mesh.MeshData([a[i], b[i], b[j], a[j]], None, [(0, 0)] * 4, [0, 1, 2, 0, 2, 3]))
        hull += [mesh.MeshData(a, None, a[:, :2], [0, 1, 2, 0, 2, 3]), mesh.MeshData(b, None, b[:, :2], [0, 2, 1, 0, 3, 2])]
    out = [(h, blue) for h in hull]
    out += [(block(0.94, 0.022, 0.27, -0.02, 0.095, 0, 0.004, 1), white), (block(0.42, 0.13, 0.19, -0.10, 0.11, 0, 0.01, 1), white), (block(0.18, 0.09, 0.15, 0.03, 0.24, 0, 0.008, 1), white),
            (block(0.36, 0.045, 0.195, -0.10, 0.165, 0, 0.002, 1), blue), (lathe((0.0, 0.042), (0.15, 0.038), sides=14).transformed(at(-0.17, 0.24, 0)), red),
            (rod([(0.30, 0.1, 0), (0.30, 0.44, 0)], 0.006, 6), white)]
    kit.loose("a boat", together(out))


def _station(kit) -> None:
    bird(kit, "a pigeon", (126, 136, 156), (84, 116, 118), (158, 166, 182), (206, 128, 98), 1.2, 1.3, 0.10)


def _ice(kit) -> None:
    fur, dark, wood, coat = (kit.plain(name, c, 0.85, emissive=c, emissive_strength=0.30) for name, c in (("a dog's fur", (214, 222, 236)), ("a dog's back", (84, 92, 120)), ("a sled", (150, 96, 52)), ("a driver's coat", (206, 62, 44))))
    # a metre long, looking along +x
    dog = [(block(0.62, 0.22, 0.20, 0, 0.36, 0, 0.09, 3), fur), (block(0.56, 0.10, 0.19, -0.02, 0.50, 0, 0.05, 2), dark), (block(0.22, 0.18, 0.16, 0.40, 0.52, 0, 0.06, 2), dark), (block(0.16, 0.09, 0.10, 0.54, 0.52, 0, 0.03, 2), fur),
           (rod([(-0.28, 0.50, 0), (-0.42, 0.64, 0), (-0.34, 0.76, 0)], 0.045, 8), fur)]
    legs = [mesh.box(0.06, 0.40, 0.06).transformed(m3.translate(px, 0.19, s * 0.07) @ m3.rotate_z(lean)) for px, s, lean in ((0.24, 1, 0.55), (0.24, -1, 0.25), (-0.24, 1, -0.45), (-0.24, -1, -0.15))]
    kit.loose("a dog", together(dog + [(leg, fur) for leg in legs]))
    sled = [(rod([(-0.75, 0.05, s * 0.2), (0.62, 0.05, s * 0.2), (0.86, 0.26, s * 0.2)], 0.030, 6), wood) for s in (-1, 1)] + [(block(1.2, 0.05, 0.44, 0, 0.24, 0, 0.01, 1), wood), (block(0.8, 0.30, 0.38, 0.12, 0.29, 0, 0.06, 2), kit.plain("a sled's load", (92, 110, 84), 0.9))]
    sled += [(block(0.26, 0.78, 0.36, -0.56, 0.30, 0, 0.10, 3), coat), (mesh.sphere(0.15, 14, 10).transformed(at(-0.52, 1.20, 0)), kit.plain("a driver's hood", (236, 226, 208), 0.9)), (rod([(-0.40, 0.95, 0), (-0.16, 0.86, 0)], 0.05, 6), coat)]
    kit.loose("a sled", together(sled))
    kit.loose("an icicle", [(lathe((0.0, 0.002), (0.13, 0.015), (0.30, 0.030), (0.42, 0.041), sides=9), kit.plain("a falling icicle", (206, 236, 250), 0.08, alpha=0.78, alpha_mode="blend", rim=(220, 245, 255), rim_strength=1.0, emissive=(120, 200, 230), emissive_strength=0.25))])


def _lookout(kit) -> None:
    bird(kit, "a hawk", (46, 30, 28), (70, 44, 34), (84, 54, 40), (40, 30, 26), 1.1, 2.9)


# ---------------------------------------------------------------------------- the air
class Motes:
    """Dust, snow or sand to either side of the window, that shows where the light is."""

    def __init__(self, rng, air: Air, amount: float):
        n = round(air.many * amount)
        self.air = air
        self.side = np.where(np.arange(n) % 2, 1.0, -1.0)
        self.x, self.y, self.z = rng.uniform(EDGE + 0.05, art3d.WALL - 0.05, n), rng.uniform(0.05, air.top, n), rng.uniform(0.15, 3.0, n)
        self.turn, self.speed = rng.uniform(0, math.tau, n), rng.uniform(0.6, 1.4, n)
        self.size = air.size * rng.uniform(0.6, 1.4, n)
        self.waves: list = []                        # light that runs outwards through it: [seconds, how strong]

    def update(self, dt: float, time: float, gust: float) -> None:
        a = self.air
        for w in self.waves:
            w[0] += dt
        self.waves = [w for w in self.waves if w[0] < 1.4]
        push = sum((w[1] * self._near(w[0]) for w in self.waves), np.zeros(len(self.x)))
        swing = np.cos(self.turn + time * 0.7 * self.speed) * a.sway
        self.x += (self.side * a.drift * (1 + 7 * gust) * self.speed + swing + 0.9 * push) * dt
        self.y += (-a.fall * self.speed + 0.4 * a.sway * np.sin(self.turn * 2 + time * 0.5) + 0.35 * push) * dt
        wide = art3d.WALL - EDGE - 0.10
        self.x = EDGE + 0.05 + (self.x - EDGE - 0.05) % wide
        self.y = 0.02 + (self.y - 0.02) % (a.top - 0.02)

    def _near(self, t: float) -> np.ndarray:
        far = np.hypot(self.x, self.y - 2.6)
        return np.exp(-((far - 2.0 - 5.0 * t) / 0.55) ** 2) * math.exp(-1.6 * t)

    def draw(self, r, bits: Bits, time: float, power: float, gust: float) -> None:
        if not len(self.x):
            return
        k = (0.55 + 0.45 * np.sin(self.turn + time * self.speed)) * power * (1.0 + 2.5 * gust)
        for t, strong in self.waves:
            k = k + 5.0 * strong * self._near(t)
        cards(r, bits, np.stack([self.side * self.x, self.y, self.z], axis=1), self.size, np.float32(self.air.light)[None] * k[:, None])


def cards(r, bits: Bits, where, size, light) -> None:
    """Soft spots of light, as many as there are places (N x 3)."""
    n = len(where)
    m = np.zeros((n, 4, 4), F32)
    m[:, 0, 0] = m[:, 1, 1] = size
    m[:, 2, 2] = m[:, 3, 3] = 1.0
    m[:, :3, 3] = where
    r.draw_instanced(bits.spot, bits.soft, m, np.concatenate([np.asarray(light, F32), np.ones((n, 1), F32)], axis=1))


# ---------------------------------------------------------------------------- all of it
@dataclass
class Visit:
    what: str
    pan: float                                       # from which side it is heard (-1: left, 1: right)
    t: float = 0.0                                   # seconds since it began
    done: int = 0                                    # how many of its moments are over

    @property
    def side(self) -> float:
        return -1.0 if self.pan < 0 else 1.0


class Life:
    """What goes on in one hall, apart from the game."""

    def __init__(self, seed: int = 31, amount: float = 1.0):
        self.rng = np.random.default_rng(seed)
        self.amount = amount                         # the setting for how many particles
        self.hall = ""
        self.enter("dawn")

    def enter(self, hall: str) -> None:
        """Another hall: whoever was here stays behind."""
        if hall == self.hall:
            return
        self.hall, self.time = hall, 0.0
        self.now: list[Visit] = []
        self.motes = Motes(self.rng, AIRS[hall], self.amount)
        self.grains = fx3d.Pool(220, gravity=6.5, drag=0.8)
        self.puffs = fx3d.Pool(40, gravity=-0.25, drag=0.9)
        self.left: list = []                         # what lies about: [x, z, how it is turned, seconds]
        self.rings: list = []                        # on the water: [x, z, seconds]
        self.globe = self.scope = self.wound = self.world = 0.0
        self.aim = 0.0, 0.0                          # where the telescope looks, and where it did before
        self.swing = {}                              # what hangs: name -> (how far it is out, how fast it moves), N x 2 each
        self.flash = 0.0
        self.gust = 0.0

    @property
    def quiet(self) -> bool:
        return not self.now and not self.left and not self.rings

    # ------------------------------------------------------------------ moments
    def heard(self, what: str, pan: float) -> None:
        """This has just begun, over there."""
        if what not in LASTS:
            return
        v = Visit(what, pan)
        self.now = [*(w for w in self.now if w.what != what), v]
        if what in ("bf_page", "bf_orange"):
            self.left = self.left[1 - STAY:] if len(self.left) >= STAY else self.left
        elif what == "bf_scope":
            old = self.aim[0]
            new = float(self.rng.uniform(-0.55, 0.55))
            self.aim = (new if abs(new - old) > 0.25 else old + (0.4 if old < 0 else -0.4)), old
        elif what == "bf_groan":
            n, rng = round(56 * self.amount), self.rng
            if n:
                side = np.where(np.arange(n) % 2, 1.0, -1.0)
                self.grains.spawn(np.stack([side * rng.uniform(3.0, 4.6, n), rng.uniform(4.2, 4.6, n), rng.uniform(-0.05, 0.12, n)], axis=1), np.stack([rng.normal(0, 0.12, n), rng.uniform(-0.6, 0.1, n), rng.uniform(0, 0.2, n)], axis=1),
                                  rng.uniform(0.7, 1.7, n), rng.uniform(0.006, 0.014, n), (0.62, 0.78, 0.90, 1.0), floor=BASE + 0.01)

    def shake(self, power: float) -> None:
        """Something heavy has landed in the window, and whatever hangs in the hall knows it."""
        for _out, fast in self.swing.values():
            fast += self.rng.normal(0.0, 1.0, fast.shape) * 0.05 * power

    def shine(self, power: float) -> None:
        """A lot of light has just come through the window."""
        self.motes.waves.append([0.0, power])

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, calm: bool = False) -> None:
        if calm:
            self.now, self.left, self.rings, self.swing, self.time, self.gust, self.flash = [], [], [], {}, 0.0, 0.0, 0.0
            self.motes.waves = []
            self.globe = self.world = 0.0
            self.aim = 0.0, 0.0
            self.grains.clear()
            self.puffs.clear()
            return
        self.time += dt
        for v in self.now:
            v.t += dt
            self._go_on(v, dt)
        self.now = [v for v in self.now if v.t < LASTS[v.what]]
        self.wound = max(0.0, self.wound - dt / 4.5)
        self.world += dt * (1.0 + 7.0 * ease(self.wound))
        v = self.of("bf_dune")
        self.gust = 0.0 if v is None else math.sin(math.pi * v.t / LASTS[v.what]) ** 1.5
        self.flash *= math.exp(-14.0 * dt)
        self.motes.update(dt, self.time, self.gust)
        self.grains.update(dt)
        self.puffs.update(dt)
        for it in self.left:
            it[3] += dt
        for ring in self.rings:
            ring[2] += dt
        self.rings = [ring for ring in self.rings if ring[2] < 1.9]
        for name, (out, fast) in self.swing.items():
            quick, slow = (8.1, 1.1) if "chain" in name else (1.35, 0.30)
            i = np.arange(len(out))[:, None] * 1.7 + np.array([[0.0, 2.1]])
            fast += (-(quick ** 2) * (out - 0.005 * np.sin(self.time * 0.41 + i)) - slow * fast) * dt
            out += fast * dt

    def of(self, what: str) -> Visit | None:
        return next((v for v in self.now if v.what == what), None)

    def _go_on(self, v: Visit, dt: float) -> None:
        """What happens once, or bit by bit, while somebody is here."""
        rng, s = self.rng, v.side
        if v.what == "bf_globe":
            self.globe += dt * 5.2 * max(0.0, 1.0 - v.t / 2.1) ** 1.3
        elif v.what == "bf_orrery" and v.done == 0:
            v.done, self.wound = 1, 1.0
        elif v.what == "bf_page" and v.t >= LASTS[v.what] - dt and v.done == 0:
            v.done = 1
            (x, _y, z), turn = page(v)
            self.left.append([x, z, turn, 0.0])
        elif v.what == "bf_orange" and v.t >= DROP[2] and v.done == 0:
            v.done = 1
            x, _y, z = orange(v)
            self.left.append([x, z, 0.0, 0.0])
            self.rings += [[x, z, 0.0], [x, z, -0.22], [x, z, -0.48]]
            n = round(26 * self.amount)
            if n:
                a = rng.uniform(0, math.tau, n)
                out = rng.uniform(0.15, 0.75, n)
                self.grains.spawn(np.tile((x, 0.03, z), (n, 1)), np.stack([np.cos(a) * out, rng.uniform(0.9, 2.4, n), np.sin(a) * out], axis=1), rng.uniform(0.4, 0.8, n), rng.uniform(0.006, 0.014, n), (0.62, 0.92, 0.98, 1.0), floor=0.012)
        elif v.what == "bf_icicle" and v.t >= BREAKS and v.done == 0:
            v.done = 1
            n = round(34 * self.amount)
            if n:
                self.grains.spawn(np.stack([np.full(n, s * 3.95), np.full(n, BASE + 0.03), rng.uniform(-0.1, 0.1, n)], axis=1), np.stack([rng.normal(0, 0.8, n), rng.uniform(0.5, 2.6, n), rng.uniform(-0.1, 1.2, n)], axis=1),
                                  rng.uniform(0.5, 1.1, n), rng.uniform(0.008, 0.022, n), (0.60, 0.86, 1.0, 1.0), floor=BASE + 0.012)
        elif v.what == "bf_steam" and v.t < 2.0 and v.t >= 0.11 * v.done:
            v.done += 1
            self.puffs.spawn((s * 4.75, 0.12, 0.75), (-s * rng.uniform(0.15, 0.55), rng.uniform(0.55, 1.0), rng.uniform(-0.05, 0.2)), 1.7, 0.10, (1.0, 0.86, 0.78, 0.42), grow=0.32)
        elif v.what == "bf_shutter":
            for i, t in enumerate((0.62, 0.80)):
                if v.t >= t and v.done == i:
                    v.done, self.flash = i + 1, 1.0 - 0.3 * i

    # ------------------------------------------------------------------ where everything is
    def places(self, rest: dict) -> dict:
        """Where whatever can move is just now: name -> N x 4 x 4. ``rest``: where it belongs."""
        out = {}
        for name, home in rest.items():
            if name.startswith(("a lamp's chain", "a lamp on a rope")):
                if name not in self.swing:
                    self.swing[name] = np.zeros((len(home), 2)), np.zeros((len(home), 2))
                own = np.stack([m3.rotate_z(a) @ m3.rotate_x(b) for a, b in self.swing[name][0]])
            elif name == "a globe":
                own = m3.rotate_y(self.globe)
            elif name == "a telescope":
                v = self.of("bf_scope")
                k = 1.0 if v is None else ease(v.t / 1.45)
                own = m3.rotate_y(self.aim[1] + (self.aim[0] - self.aim[1]) * k)
            elif name in TURNS:
                own = m3.rotate_y(TURNS[name] * self.world)
            elif name.startswith("a clock's"):
                own = m3.rotate_z(-self.hand(name))
            else:
                continue
            out[name] = (home @ own).astype(F32)
        for v in self.now:
            for name, where in self._visitor(v).items():
                out[name] = np.stack([*out[name], *where] if name in out else where).astype(F32)
        what = {"dawn": "a page", "noon": "an orange"}.get(self.hall)
        if what and self.left:
            lying = [m3.translate(x, 0.004 + 0.002 * i, z) @ m3.rotate_y(turn) if what == "a page" else m3.translate(*self.afloat(x, z, t)) for i, (x, z, turn, t) in enumerate(self.left)]
            out[what] = np.stack([*out.get(what, []), *lying]).astype(F32)
        return out

    def hand(self, name: str) -> float:
        """How far a hand of the station's clock has gone since you came."""
        whole = math.floor(self.time)
        seconds = whole + ease((self.time - whole) / 0.09)                      # (it jumps)
        return {"a clock's seconds": math.tau * seconds / 60, "a clock's minutes": math.tau * self.time / 3600, "a clock's hours": math.tau * self.time / 43200}[name]

    def afloat(self, x: float, z: float, t: float) -> tuple:
        """An orange in the pool, so long after it went in."""
        dip = 0.09 * math.exp(-2.4 * t) * math.cos(9.0 * t) * (t > 0)
        return x - math.copysign(0.10 * (1 - math.exp(-t * 0.2)), x) + 0.05 * math.sin(t * 0.23), 0.030 - dip + 0.006 * math.sin(t * 1.9), z + 0.05 * math.sin(t * 0.17 + 1)

    def _visitor(self, v: Visit) -> dict:
        s, t = v.side, v.t
        if v.what in FLIGHTS:
            name, size, path = FLIGHTS[v.what]
            return {name: [body := flying(size, *path(s, t))], f"{name}'s wings": wings(body, path(s, t)[-1])}
        if v.what == "bf_page" and v.done == 0:
            where, turn = page(v)
            k = 1.0 - ease((t - 1.8) / 0.4)
            return {"a page": [m3.translate(*where) @ m3.rotate_y(turn) @ m3.rotate_z(0.55 * k * math.cos(4.3 * t)) @ m3.rotate_x(0.5 * k * math.sin(3.1 * t))]}
        if v.what == "bf_orange" and v.done == 0:
            return {"an orange": [m3.translate(*orange(v)) @ m3.rotate_z(-v.side * 9 * t)]}
        if v.what == "bf_boat":
            u, back = -1.45 + 0.225 * t, 60.0
            if u > 1.3:                              # it is behind the wall now
                return {}
            size = 0.50 * smaller(back)
            return {"a boat": [m3.translate(*through(s, u, 1.60 + 0.006 * math.sin(1.7 * t), back)) @ m3.rotate_y(math.pi if s > 0 else 0.0) @ m3.rotate_z(0.02 * math.sin(1.3 * t)) @ m3.scale(size)]}
        if v.what == "bf_sled":
            back = 30.0
            size, turn = 0.21 * smaller(back), math.pi if s > 0 else 0.0
            out: dict = {"a dog": [], "a sled": []}
            for i, off in enumerate((0.0, 0.25, 0.50, 0.75, 1.14)):
                u = -1.15 + (0.62 * t - off) / IN
                if not -1.6 < u < 1.05:
                    continue
                hop = 0.0 if i == 4 else abs(math.sin(9.5 * t + 1.9 * i))
                m = m3.translate(*through(s, u, 1.70 + 0.012 * hop, back)) @ m3.rotate_y(turn) @ m3.rotate_z(0.0 if i == 4 else 0.16 * math.cos(9.5 * t + 1.9 * i)) @ m3.scale(size)
                out["a sled" if i == 4 else "a dog"].append(m)
            return {k: w for k, w in out.items() if w}
        if v.what == "bf_icicle" and v.done == 0:
            fall = max(0.0, t - LET_GO)
            return {"an icicle": [m3.translate(s * 3.95, 4.18 - (4.18 - BASE) * (fall / (BREAKS - LET_GO)) ** 2, 0.02)]}
        return {}

    def lamps(self) -> list:
        """The light that somebody brings along."""
        if self.flash < 0.02:
            return []
        return [PointLight((4.20, 1.45, 1.20), (255, 236, 206), 7.0 * self.flash, 5.0, soft=0.4, haze=0.8, seen=True)]

    # ------------------------------------------------------------------ light, steam and small things
    def draw(self, r, bits: Bits, power: float = 1.0) -> None:
        """Everything that isn't a thing in the hall's own list."""
        self.motes.draw(r, bits, self.time, power, self.gust)
        p, i = self.grains, self.grains.alive
        if len(i):
            tint = p.color[i].copy()
            tint[:, :3] *= (0.25 + 0.75 * p.fade(i))[:, None]
            speed = np.linalg.norm(p.vel[i], axis=1)
            r.draw_instanced(bits.box, bits.hot, fx3d.streak_matrices(p.pos[i], p.vel[i], p.scale[i] + speed * 0.010, p.scale[i], (0, 0, 0)).astype(F32), tint)
        p, i = self.puffs, self.puffs.alive
        if len(i):
            tint = p.color[i].copy()
            tint[:, 3] *= np.sin(np.pi * p.fade(i)) ** 0.8
            m = np.zeros((len(i), 4, 4), F32)
            m[:, 0, 0] = m[:, 1, 1] = p.scale[i]
            m[:, 2, 2] = m[:, 3, 3] = 1.0
            m[:, :3, 3] = p.pos[i]
            r.draw_instanced(bits.spot, bits.puff, m, tint)
        if self.rings:
            shown = [(x, z, t) for x, z, t in self.rings if t > 0]
            if shown:
                m = np.stack([m3.translate(x, 0.016, z) @ m3.rotate_x(-math.pi / 2) @ m3.scale(0.05 + 0.42 * t) for x, z, t in shown]).astype(F32)
                k = [0.30 * (1 - t / 1.9) ** 1.5 for _x, _z, t in shown]
                r.draw_instanced(bits.ring, bits.soft, m, np.float32([(0.7 * c, 0.95 * c, c, 1.0) for c in k]))
        for v in self.now:
            if v.what == "bf_comet":
                self._comet(r, bits, v)
            elif v.what == "bf_train":
                self._train(r, bits, v)
            elif v.what == "bf_sled":
                u = -1.15 + (0.62 * v.t - 1.05) / IN
                if -1.6 < u < 1.05:
                    cards(r, bits, through(v.side, u, 1.70 + 0.13, 30.0)[None], 0.11 * smaller(30.0), [(1.6, 0.85, 0.35)])

    def _comet(self, r, bits: Bits, v: Visit) -> None:
        k, back = v.t / 1.25, 80.0
        if k >= 1.0:
            return
        a, b = through(v.side, -0.80, 2.95, back), through(v.side, 0.80, 1.55, back)
        head, way, big = a + (b - a) * k, (b - a) / np.linalg.norm(b - a), smaller(back)
        light, long = math.sin(math.pi * min(1.0, k * 1.1)) ** 0.7, 0.75 * big * min(1.0, k * 3)
        turn = m3.rotate_z(math.atan2(way[1], way[0]))
        m = [m3.translate(*(head - way * long * 0.42)) @ turn @ m3.scale((long * 0.5, 0.020 * big, 1.0)), m3.translate(*head) @ m3.scale((0.05 * big, 0.05 * big, 1.0))]
        r.draw_instanced(bits.spot, bits.soft, np.stack(m).astype(F32), np.float32([(1.2 * light, 1.5 * light, 2.4 * light, 1.0), (2.2 * light, 2.6 * light, 3.4 * light, 1.0)]))

    def _train(self, r, bits: Bits, v: Visit) -> None:
        """Lit windows along the harbour, and what the water makes of them."""
        back, m, tint = 60.0, [], []
        big, front = smaller(back), -1.0 * IN + 0.86 * v.t
        for coach in range(4):
            for i in range(10):
                d = front - 0.10 - coach * 0.62 - i * 0.055
                u = d / IN
                if not -1.1 < u < 0.98:
                    continue
                x, y, z = through(v.side, u, 2.045, back)
                m.append(m3.translate(x, y, z) @ m3.scale((0.032 * big, 0.040 * big, 1.0)))
                tint.append((3.0, 1.75, 0.70, 1.0) if (coach * 7 + i * 3) % 11 else (0.5, 0.3, 0.12, 1.0))
                x, y, z = through(v.side, u + 0.008 * math.sin(11 * v.t + 3 * i), 1.925, back)
                m.append(m3.translate(x, y, z) @ m3.scale((0.026 * big, 0.085 * big, 1.0)))
                tint.append((0.60, 0.33, 0.13, 1.0))
        if m:
            r.draw_instanced(bits.card, bits.white, np.stack(m).astype(F32), np.float32(tint))
        if -1.1 < front / IN < 0.98:
            cards(r, bits, through(v.side, front / IN, 2.04, back)[None], 0.085 * big, [(2.4, 1.9, 1.2)])


# ---------------------------------------------------------------------------- ways
def page(v: Visit) -> tuple:
    """Where a loose page is on its way down, and how it is turned."""
    k = min(1.0, v.t / 1.85)
    n = 0.35 * v.pan                                 # (a little elsewhere each time, but it comes from the shelves on the right)
    return (4.75 - 1.15 * k + 0.24 * math.sin(6.4 * k) + 0.3 * n, 0.01 + 3.0 * (1 - k) ** 1.15 * (1.0 + 0.10 * math.sin(13 * k)), 1.15 + 0.75 * k + n), 0.4 + 2.6 * k + n


def orange(v: Visit) -> tuple:
    """Where an orange is that has let go of its tree."""
    s, t, (a, b, c), r = v.side, v.t, DROP, 0.056
    if t < a:
        return s * (3.86 - 0.16 * t / a), r + 0.98 * (1 - (t / a) ** 2), 1.45 + 0.1 * t / a
    if t < b:
        k = (t - a) / (b - a)
        return s * (3.70 - 0.72 * k), r + 0.26 * 4 * k * (1 - k), 1.55 + 0.22 * k
    k = min(1.0, (t - b) / (c - b))
    return s * (2.98 - 1.12 * k), r + 0.24 * 4 * k * (1 - k), 1.77 + 0.25 * k


def _between(a, b, k: float, up: float = 0.0) -> np.ndarray:
    a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
    return a + (b - a) * k + np.array((0.0, up * math.sin(math.pi * k), 0.0))


def _to_and_from(s: float, t: float, away, perch, gone, there: float, leaves: float, back: float, look) -> tuple:
    """A bird that lands, stays a while and leaves again: where it is, how it is turned, and how far up its wings are (None: folded)."""
    if t < there:
        k = 1 - (1 - t / there) ** 1.6
        way = np.asarray(perch) - np.asarray(away)
        return _between(away, perch, k, -0.15), heading(way[0], way[2]), 0.5 * k, 0.0, 0.25 + 0.75 * math.sin(38 * t)
    if t < leaves:
        w = t - there
        hop = max(0.0, math.sin(2.3 * w)) ** 18
        turn = heading(*look) + 0.45 * math.sin(1.1 * w) + 0.25 * math.sin(3.3 * w)
        return np.asarray(perch) + (0, 0.035 * hop, 0), turn, 0.10 * math.sin(7.0 * w) ** 9, 0.0, None
    k = min(1.0, (t - leaves) / back) ** 1.4
    way = np.asarray(gone) - np.asarray(perch)
    return _between(perch, gone, k), heading(way[0], way[2]), 0.45, 0.0, 0.25 + 0.75 * math.sin(38 * t)


def robin(s: float, t: float) -> tuple:
    return _to_and_from(s, t, (s * 5.9, 3.0, -3.4), (s * 4.02, BASE, -0.12), (s * 5.7, 4.4, -3.6), 0.78, 4.4, 1.0, (-s * 0.5, 0.8))


def pigeon(s: float, t: float) -> tuple:
    perch = (4.02, 1.00, 1.10) if s > 0 else (-4.12, 0.455, 1.12)
    return _to_and_from(s, t, (s * 5.4, 3.9, 1.5), perch, (s * 5.6, 3.6, 1.6), 0.80, 4.9, 1.0, (-s * 0.8, 0.5))


def gull(s: float, t: float) -> tuple:
    """Across the opening from its outer edge, and out of sight over the top."""
    k, back = t / 4.4, 16.0
    here, soon = (through(s, -1.5 + 2.1 * q, 2.5 + 0.5 * q + 2.1 * q ** 3, back) for q in (k, k + 0.02))
    way = soon - here
    flap = 0.18 + 0.10 * math.sin(2.0 * t) + (0.55 * math.sin(11 * t) if 0.35 < k < 0.62 else 0.0)
    return here, heading(way[0], way[2] + 0.55 * abs(way[0])), math.atan2(way[1], math.hypot(way[0], way[2])) * 0.5, -s * (0.35 + 0.15 * math.sin(1.2 * t)), flap


def hawk(s: float, t: float) -> tuple:
    """Round and round. It hardly moves its wings."""
    back = 24.0
    come, go = 1.0 - ease(t / 1.6), ease((t - 9.0) / 2.0)
    a = 0.95 * t

    def where(a):
        return through(s, -0.05 - 1.9 * come + 0.42 * math.cos(a) - 0.4 * go, 3.55 + 0.13 * math.sin(a) + 1.7 * go + 0.02 * t, back)

    way = where(a + 0.05) - where(a)
    return where(a), heading(way[0], -abs(math.sin(a)) * 0.6 * np.sign(math.cos(a)) * abs(way[0]) if abs(way[0]) > 1e-9 else 0.0), 0.05, -0.55, 0.16 + (0.4 * math.sin(9 * t) if go > 0 else 0.0)


# who flies: what it is called, how much bigger than 14 cm, and its way
FLIGHTS = {"bf_robin": ("a robin", 1.55, robin), "bf_pigeon": ("a pigeon", 2.1, pigeon), "bf_gull": ("a gull", 3.7, gull), "bf_hawk": ("a hawk", 4.0, hawk)}


def flying(size: float, where, turn: float, pitch: float, bank: float, _flap) -> np.ndarray:
    return m3.translate(*where) @ m3.rotate_y(turn) @ m3.rotate_z(pitch) @ m3.rotate_x(bank) @ m3.scale(size)


def wings(body: np.ndarray, flap: float | None) -> list:
    """Both of them, spread and so far up (radians), or folded."""
    out = []
    for s in (1, -1):
        root = body @ m3.translate(0.004, 0.076, s * 0.026) @ (np.eye(4) if s > 0 else m3.rotate_y(math.pi))
        out.append(root @ (m3.rotate_x(0.30) @ m3.rotate_y(-1.35 * s) if flap is None else m3.rotate_x(-flap)))
    return out

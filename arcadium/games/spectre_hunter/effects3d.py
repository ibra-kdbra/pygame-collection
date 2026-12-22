"""Spectre Hunter's 3D effects: lantern sparks and embers, smoke, dust, chips and torn pages, rings of light, the
spectres' last moments, and what drifts in the air of each place.

Everything is in the stage's metres (x along it, y up, the play line at z = 0). Every effect uses its own random
numbers, never the game's, so a daily challenge plays the same in both windows.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine.fx3d import Pool, streak_matrices
from ...engine.renderer3d import PointLight
from .art3d import lin

AMBER, ICE, WHITE = (255, 184, 92), (170, 220, 255), (255, 246, 226)
NEVER = -1e9                     # no floor to land on

# what the ground of each place gives up underfoot: dust (colour, how thick), and bits (colour, how many)
UNDERFOOT = {
    "town": (((128, 132, 164), 0.32), None),
    "graveyard": (((150, 156, 122), 0.36), ((92, 146, 62), 3)),
    "manor": (((168, 112, 96), 0.34), None),
    "roofs": (((112, 124, 158), 0.34), None),
    "vaults": (((120, 176, 190), 0.26), ((150, 220, 235), 3)),
    "finale": (((190, 178, 214), 0.4), None),
}
# what each thing a poltergeist throws breaks into: a book, a bottle, a candlestick
WRECKS = ((170, 44, 56), (80, 210, 160), (226, 176, 90))
# the light each spectre goes out with
SOULS = {"wisp": (90, 190, 255), "shade": (255, 96, 60), "poltergeist": (190, 150, 255), "bat": (255, 96, 170)}


class Effects:
    """Every 3D effect of one scene."""

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density                              # the player's Particles setting
        self.rng = np.random.default_rng(seed)
        self.smoke = Pool(240, gravity=-0.5, drag=1.7)      # soft puffs: they drift up, slow and spread
        self.glows = Pool(120, gravity=-0.3, drag=2.0)      # soft light
        self.embers = Pool(360, gravity=-0.9, drag=1.5)     # specks of light that rise and wander
        self.sparks = Pool(260, gravity=9.0, drag=1.2)      # hot sparks: they streak, fall and bounce
        self.chips = Pool(200, gravity=15.0, drag=0.3)      # solid bits: stone, wood, glass, grass
        self.pages = Pool(60, gravity=1.5, drag=2.2)        # paper: it flutters down
        self.pools = (self.smoke, self.glows, self.embers, self.sparks, self.chips, self.pages)
        self.turn = self.rng.uniform(-9.0, 9.0, (200, 3))     # how fast each chip and page spins, about each axis
        self.rings: list = []                                  # [x, y, z, colour, radius, brightness, left, in all]
        self.flashes: list = []                                # [x, y, z, colour, strength, reach, left, in all]
        self.t = 0.0

    # ------------------------------------------------------------------ what everything is made of
    def _many(self, n: int) -> int:
        return max(1, round(n * self.density)) if n else 0

    def _around(self, x, y, n: int, spread: float, z: float = 0.25) -> np.ndarray:
        return np.array([x, y, z]) + self.rng.normal(0.0, spread, (n, 3)) * np.array([1.0, 1.0, 0.6])

    def _fling(self, n: int, speed: float, aim: float | None = None, cone: float = 0.5) -> np.ndarray:
        """``n`` velocities up to about ``speed``: all round, or within ``cone`` radians of ``aim`` (0 is +x)."""
        rng = self.rng
        a = rng.uniform(0.0, math.tau, n) if aim is None else rng.normal(aim, cone * 0.6, n)
        v = speed * rng.uniform(0.25, 1.0, n)
        return np.stack([np.cos(a) * v, np.sin(a) * v, rng.normal(0.0, 0.25, n) * v], axis=1)

    def puff(self, x, y, n: int, colour, size: float, alpha: float, vel=(0.0, 0.5, 0.0), spread: float = 0.12,
             life: float = 0.7, grow: float = 1.0, z: float = 0.25) -> None:
        """``n`` soft puffs of smoke or dust ``size`` metres across, drifting with ``vel``."""
        rng, n = self.rng, self._many(n)
        v = np.asarray(vel, np.float64) + rng.normal(0.0, 0.3, (n, 3)) * np.array([1.0, 0.6, 0.6])
        self.smoke.spawn(self._around(x, y, n, spread, z), v, life * rng.uniform(0.7, 1.3, n),
                         1.5 * size * rng.uniform(0.7, 1.3, n), (*lin(colour)[:3], min(1.0, 1.6 * alpha)), NEVER, 2.2 * grow * size)

    def ember(self, x, y, n: int, colour, speed: float = 1.5, k: float = 5.0, spread: float = 0.08, life: float = 0.8,
              aim: float | None = None, cone: float = 0.5, rise: float = 0.4) -> None:
        """``n`` specks of light."""
        rng, n = self.rng, self._many(n)
        v = self._fling(n, speed, aim, cone)
        v[:, 1] += rise
        self.embers.spawn(self._around(x, y, n, spread), v, life * rng.uniform(0.5, 1.2, n), rng.uniform(0.5, 1.2, n),
                          lin(colour, k))

    def spark(self, x, y, n: int, colour, speed: float, aim: float | None = None, cone: float = 0.6, k: float = 7.0,
              floor: float = NEVER, life: float = 0.4) -> None:
        """``n`` hot sparks, thrown towards ``aim``."""
        rng, n = self.rng, self._many(n)
        self.sparks.spawn(self._around(x, y, n, 0.03), self._fling(n, speed, aim, cone), life * rng.uniform(0.5, 1.3, n),
                          rng.uniform(0.6, 1.2, n), lin(colour, k), floor)

    def bits(self, x, y, n: int, colour, size: float, speed: float, floor: float = NEVER, up: float = 1.5,
             life: float = 1.0, spread: float = 0.12) -> None:
        """``n`` solid chips about ``size`` metres across, thrown up and falling to ``floor``."""
        rng, n = self.rng, self._many(n)
        v = self._fling(n, 1.35 * speed)
        v[:, 1] = np.abs(v[:, 1]) * 0.7 + 1.7 * up * rng.uniform(0.3, 1.1, n)
        shade = np.tile(np.asarray(lin(colour), np.float32), (n, 1))
        shade[:, :3] *= rng.uniform(0.6, 1.25, (n, 1))
        self.chips.spawn(self._around(x, y, n, spread), v, life * rng.uniform(0.7, 1.3, n), 1.4 * size * rng.uniform(0.5, 1.2, n),
                         shade, floor + 0.02)

    def pop(self, x, y, colour, size: float, k: float, life: float = 0.18, z: float = 0.35) -> None:
        """A soft burst of light, gone in ``life`` seconds."""
        self.glows.spawn((x, y, z), (0.0, 0.0, 0.0), life, size, lin(colour, k), NEVER, size * 0.8 / life)

    def ring(self, x, y, colour, radius: float, k: float = 3.0, life: float = 0.4, z: float = 0.3, who=None) -> None:
        """A ring of light spreading to ``radius``; ``who()`` says where it is now, if it moves."""
        self.rings = [*self.rings[-11:], [x, y, z, colour, radius, 0.7 * k, life, life, who]]

    def flash(self, x, y, colour, strength: float, reach: float = 6.0, life: float = 0.2, z: float = 1.0) -> None:
        """A light that fades in ``life`` seconds."""
        self.flashes = [*self.flashes[-7:], [x, y, z, colour, strength, reach, life, life]]

    # ------------------------------------------------------------------ the blaster
    def shoot(self, x, y, aim: float, big: bool = False) -> None:
        """A bolt leaves the blaster: a flare, a few sparks and a curl of lamp smoke."""
        k = 1.5 if big else 1.0
        self.pop(x, y, AMBER, 0.34 * k, 2.6, 0.09)
        self.spark(x, y, 5, AMBER, 5.0 * k, aim, 0.35, 6.0, life=0.16)
        self.puff(x, y, 1, (150, 140, 150), 0.14, 0.22, (math.cos(aim) * 0.7, math.sin(aim) * 0.7 + 0.35, 0.0), 0.02, 0.6)
        self.flash(x, y, (255, 200, 130), 16.0 * k, 5.0, 0.09)

    def trail(self, x, y, vx, vy, big: bool = False) -> None:
        """Embers shed by a bolt in flight."""
        self.ember(x, y, 1, AMBER, 0.5, 4.5 if big else 3.2, 0.04, 0.35, math.atan2(vy, vx) + math.pi, 0.4, 0.1)

    def ping(self, x, y, aim: float, floor: float = NEVER) -> None:
        """A bolt meets a wall: sparks thrown back, and a wisp of smoke."""
        self.pop(x, y, AMBER, 0.42, 1.8, 0.14)
        self.spark(x, y, 10, AMBER, 5.5, aim + math.pi, 0.9, 7.0, floor)
        self.puff(x, y, 2, (132, 126, 140), 0.16, 0.3, (0.0, 0.5, 0.0), 0.05, 0.6)
        self.flash(x, y, AMBER, 9.0, 4.0, 0.14)

    def gather(self, x, y, charge: float) -> None:
        """Light drawn into the blaster as it charges."""
        colour = tuple(p + (q - p) * charge for p, q in zip(AMBER, ICE, strict=True))
        self.draw_in(x, y, 0.9 - 0.45 * charge, colour, 4.0 + 4.0 * charge)

    def draw_in(self, x, y, reach: float, colour, k: float = 6.0) -> None:
        """A speck of light drawn to (x, y) from ``reach`` metres round it."""
        a = self.rng.uniform(0.0, math.tau)
        out = np.array([[math.cos(a), math.sin(a), 0.0]])
        life = 0.18 + 0.09 * reach                                  # it is slowed on the way (the pool's drag)
        self.embers.spawn(np.array([[x, y, 0.3]]) + out * reach, -out * reach / life * 1.25, life, 0.8, lin(colour, k))

    def ready(self, x, y) -> None:
        """Fully charged."""
        self.ring(x, y, ICE, 0.75, 2.6, 0.28)
        self.pop(x, y, ICE, 0.5, 1.6, 0.16)
        self.ember(x, y, 8, ICE, 2.2, 6.0, 0.03, 0.4)

    def beam(self, a, b) -> None:
        """The charged beam from ``a`` to ``b``: a flare, light left hanging along it, and sparks where it ends."""
        rng = self.rng
        aim = math.atan2(b[1] - a[1], b[0] - a[0])
        self.pop(*a, ICE, 0.9, 2.6, 0.16)
        self.ring(*a, ICE, 0.9, 2.2, 0.25)
        n = self._many(int(min(70, 8 + 3.2 * math.dist(a, b))))
        u = rng.uniform(0.0, 1.0, (n, 1))
        at = np.array([[*a, 0.24]]) + (np.array([[*b, 0.24]]) - np.array([[*a, 0.24]])) * u + rng.normal(0, 0.05, (n, 3))
        v = rng.normal(0.0, 0.45, (n, 3)) + np.array([math.cos(aim) * 0.9, math.sin(aim) * 0.9 + 0.2, 0.0])
        self.embers.spawn(at, v, rng.uniform(0.3, 0.95, n), rng.uniform(0.4, 1.0, n), lin(ICE, 5.0))
        self.puff(*a, 4, (160, 168, 190), 0.2, 0.34, (math.cos(aim) * 1.1, 0.7, 0.0), 0.05, 0.9)
        self.spark(*b, 22, (210, 234, 255), 7.5, aim + math.pi, 1.1, 8.0, life=0.5)
        self.puff(*b, 4, (120, 124, 146), 0.26, 0.4, (0.0, 0.6, 0.0), 0.1, 0.8)
        self.pop(*b, ICE, 0.8, 2.4, 0.2)
        self.flash(*b, ICE, 26.0, 7.0, 0.3)

    # ------------------------------------------------------------------ the hunter
    def step(self, x, y, place: str, speed: float, way: int) -> None:
        """A footfall."""
        (dust, thick), bits = UNDERFOOT[place]
        self.puff(x, y + 0.05, 1, dust, 0.13 + 0.06 * speed, thick, (-0.5 * way * speed, 0.25, 0.0), 0.04, 0.5)
        if bits and speed > 0.5:
            self.bits(x, y + 0.03, bits[1], bits[0], 0.035, 1.0, y, 1.6, 0.5, 0.05)

    def leap(self, x, y, place: str) -> None:
        """The hunter springs up."""
        (dust, thick), bits = UNDERFOOT[place]
        for s in (-1, 1):
            self.puff(x, y + 0.05, 2, dust, 0.2, thick, (0.9 * s, 0.2, 0.0), 0.05, 0.5)
        if bits:
            self.bits(x, y + 0.03, 2 * bits[1], bits[0], 0.04, 1.3, y, 2.2, 0.6, 0.08)

    def land(self, x, y, place: str, impact: float) -> None:
        """The hunter lands: dust rolls out to both sides, more of it the harder the landing (0..1)."""
        (dust, thick), bits = UNDERFOOT[place]
        for s in (-1, 1):
            self.puff(x + 0.12 * s, y + 0.05, 2 + int(4 * impact), dust, 0.18 + 0.16 * impact, thick * (0.8 + 0.5 * impact),
                      ((0.7 + 2.0 * impact) * s, 0.2, 0.0), 0.06, 0.6)
        if bits:
            self.bits(x, y + 0.03, int(bits[1] * (1 + 3 * impact)), bits[0], 0.04, 1.6, y, 1.2 + 2.0 * impact, 0.6, 0.1)

    def skid(self, x, y, place: str, way: float) -> None:
        """Turning on the heel at a run: dust thrown the way the hunter was going."""
        (dust, thick), _bits = UNDERFOOT[place]
        self.puff(x + 0.1 * way, y + 0.05, 1, dust, 0.18, thick, (1.6 * way, 0.25, 0.0), 0.05, 0.45)

    def hurt(self, x, y, way: float) -> None:
        """The hunter is struck, and knocked ``way``."""
        self.pop(x, y, (255, 90, 96), 0.9, 1.6, 0.18)
        self.spark(x, y, 14, (255, 150, 110), 5.0, 0.0 if way > 0 else math.pi, 1.1, 6.0)
        self.ember(x, y, 8, AMBER, 2.4, 5.0, 0.1, 0.8)
        self.flash(x, y, (255, 100, 90), 14.0, 6.0, 0.2)

    def fallen(self, x, y) -> None:
        """The lantern goes out: its last light scatters upwards."""
        self.pop(x, y, AMBER, 1.5, 2.0, 0.35)
        self.ring(x, y, AMBER, 1.9, 2.0, 0.5)
        self.ember(x, y, 34, AMBER, 3.2, 6.0, 0.16, 1.5, rise=1.0)
        self.puff(x, y, 6, (112, 116, 150), 0.32, 0.4, (0.0, 0.7, 0.0), 0.2, 1.3)
        self.flash(x, y, AMBER, 30.0, 8.0, 0.5)

    def rekindle(self, x, y) -> None:
        """Back on your feet: light gathers from the ground up."""
        self.ring(x, y + 0.8, AMBER, 1.4, 2.0, 0.5)
        self.pop(x, y + 0.8, AMBER, 1.2, 1.2, 0.4)
        self.ember(x, y + 0.2, 20, AMBER, 1.1, 5.0, 0.25, 1.1, math.pi / 2, 0.5, 1.2)
        self.flash(x, y + 1.0, AMBER, 20.0, 7.0, 0.5)

    def mote(self, x, y) -> None:
        """A mote of light caught."""
        self.pop(x, y, AMBER, 0.24, 1.3, 0.16)
        self.ember(x, y, 3, AMBER, 1.2, 4.5, 0.04, 0.4)

    def radiant(self, x, y) -> None:
        """The lantern is full."""
        self.ring(x, y, AMBER, 2.2, 3.0, 0.45)
        self.pop(x, y, WHITE, 1.4, 1.8, 0.3)
        self.ember(x, y, 26, AMBER, 3.4, 6.5, 0.12, 1.0)
        self.flash(x, y, AMBER, 34.0, 9.0, 0.45)

    def shimmer(self, x, y) -> None:
        """Embers rising off a radiant hunter."""
        self.ember(x + self.rng.normal(0.0, 0.22), y + self.rng.uniform(0.0, 1.4), 1, AMBER, 0.3, 5.0, 0.02, 0.8, rise=0.7)

    def heart(self, x, y) -> None:
        """A heart taken up."""
        self.ring(x, y, (255, 110, 140), 0.9, 2.4, 0.35)
        self.pop(x, y, (255, 110, 140), 0.8, 1.6, 0.25)
        self.ember(x, y, 14, (255, 130, 160), 1.8, 5.0, 0.08, 0.9)

    def lantern(self, x, y) -> None:
        """A checkpoint's lantern catches."""
        self.pop(x, y, AMBER, 1.3, 2.2, 0.35)
        self.ring(x, y, AMBER, 1.7, 2.6, 0.5)
        self.ember(x, y, 24, AMBER, 1.6, 6.0, 0.1, 1.3, math.pi / 2, 0.8, 0.9)
        self.puff(x, y + 0.2, 3, (150, 140, 140), 0.2, 0.3, (0.0, 0.9, 0.0), 0.06, 0.9)
        self.flash(x, y, AMBER, 40.0, 9.0, 0.6)

    def won(self, x, y) -> None:
        """Through the gate."""
        self.ring(x, y, (214, 226, 255), 3.0, 2.6, 0.7)
        self.pop(x, y, (214, 226, 255), 2.2, 1.6, 0.6)
        self.ember(x, y - 0.6, 44, (226, 232, 255), 2.4, 6.0, 0.35, 1.7, math.pi / 2, 1.0, 0.9)
        self.flash(x, y, (214, 226, 255), 50.0, 11.0, 0.9)

    # ------------------------------------------------------------------ spectres
    def hit(self, x, y, way: int, colour) -> None:
        """A bolt strikes home."""
        aim = 0.0 if way > 0 else math.pi
        self.pop(x, y, WHITE, 0.4, 2.0, 0.1)
        self.spark(x, y, 9, WHITE, 6.0, aim, 0.8, 7.0, life=0.3)
        self.ember(x, y, 4, colour, 2.0, 5.0, 0.08, 0.5, aim, 0.9)

    def banish(self, kind: str, x, y, floor: float = NEVER) -> None:
        """A spectre's end. The figure itself goes in the view's ``passing``; this is what it leaves in the air."""
        soul = SOULS.get(kind, WHITE)
        self.pop(x, y, soul, 0.95, 2.2, 0.2)
        self.ring(x, y, soul, 1.25, 2.4, 0.34)
        self.flash(x, y, soul, 22.0, 7.0, 0.28)
        if kind == "wisp":                                         # its fire scatters, and it is snuffed out
            self.ember(x, y, 20, soul, 3.0, 6.0, 0.1, 0.9)
            self.puff(x, y + 0.1, 3, (110, 130, 170), 0.2, 0.34, (0.0, 1.0, 0.0), 0.05, 1.0)
        elif kind == "shade":                                      # the dark pours out of its robe
            self.puff(x, y - 0.2, 12, (62, 44, 92), 0.42, 0.62, (0.0, 1.0, 0.0), 0.3, 1.1)
            self.ember(x, y + 0.4, 12, soul, 1.8, 6.0, 0.12, 1.0)
        elif kind == "poltergeist":
            self.puff(x, y, 8, (186, 164, 236), 0.36, 0.42, (0.0, 0.8, 0.0), 0.25, 0.9)
            self.ember(x, y, 18, soul, 2.8, 5.0, 0.2, 1.0)
        elif kind == "bat":
            self.puff(x, y, 5, (150, 70, 130), 0.24, 0.45, (0.0, 0.5, 0.0), 0.12, 0.7)
            self.bits(x, y, 7, (196, 70, 140), 0.07, 2.2, floor, 1.6, 0.9)

    def smash(self, kind: int, x, y, floor: float = NEVER) -> None:
        """What a poltergeist threw breaks: a book's pages, a bottle's glass, a candlestick's sparks."""
        kind %= 3
        y = max(y, floor + 0.12)
        self.puff(x, y, 3, (150, 140, 150), 0.2, 0.32, (0.0, 0.5, 0.0), 0.08, 0.6)
        if kind == 0:
            rng, n = self.rng, self._many(11)
            v = self._fling(n, 3.4)
            v[:, 1] = np.abs(v[:, 1]) + 1.8
            self.pages.spawn(self._around(x, y, n, 0.08), v, rng.uniform(1.0, 1.9, n), rng.uniform(0.7, 1.1, n),
                             lin((246, 232, 204)), floor + 0.02)
            self.bits(x, y, 4, WRECKS[0], 0.1, 1.8, floor)
        elif kind == 1:
            self.bits(x, y, 14, WRECKS[1], 0.07, 3.0, floor, 2.0)
            self.spark(x, y, 8, (150, 255, 210), 3.6, None, 1.0, 4.0, floor)
        else:
            self.bits(x, y, 5, WRECKS[2], 0.1, 2.4, floor, 2.2)
            self.spark(x, y, 16, AMBER, 5.0, math.pi / 2, 1.3, 7.0, floor, 0.55)
            self.flash(x, y, AMBER, 9.0, 4.0, 0.2)

    def orb(self, x, y) -> None:
        """An orb bursts."""
        pink = (255, 120, 220)
        self.pop(x, y, pink, 0.6, 2.0, 0.16)
        self.ring(x, y, pink, 0.7, 1.8, 0.25)
        self.ember(x, y, 10, pink, 2.6, 5.5, 0.05, 0.6)

    def heels(self, x, y, way: int, place: str) -> None:
        """A shade charging: dust off its hem, and the dark streaming behind it."""
        (dust, thick), _bits = UNDERFOOT[place]
        self.puff(x - 0.25 * way, y + 0.1, 1, dust, 0.26, thick, (-1.0 * way, 0.35, 0.0), 0.08, 0.6)
        self.puff(x - 0.3 * way, y + 0.8, 1, (74, 50, 110), 0.3, 0.5, (-0.5 * way, 0.3, 0.0), 0.25, 0.6)
        if self.rng.random() < 0.4:
            self.ember(x, y + 1.2, 1, (255, 70, 40), 0.6, 6.0, 0.08, 0.5)

    def slam(self, x, y, way: int, stone, floor: float = NEVER) -> None:
        """A shade runs into a wall: dust and chips off it."""
        self.puff(x + 0.35 * way, y, 7, (150, 146, 160), 0.3, 0.42, (-1.2 * way, 0.6, 0.0), 0.3, 0.8)
        self.bits(x + 0.35 * way, y + 0.3, 9, stone, 0.09, 2.2, floor, 1.6)

    def summon(self, x, y) -> None:
        """A wisp is called up."""
        self.ring(x, y, SOULS["wisp"], 1.3, 3.0, 0.4)
        self.pop(x, y, SOULS["wisp"], 1.1, 2.0, 0.3)
        self.ember(x, y, 14, SOULS["wisp"], 2.0, 5.0, 0.2, 0.8)

    # ------------------------------------------------------------------ the bosses
    def volley(self, x, y, colour) -> None:
        """Orbs leave a boss's hands."""
        self.ring(x, y, colour, 2.3, 2.0, 0.35)
        self.pop(x, y, colour, 1.6, 1.4, 0.2)

    def strike(self, x, floor: float, stone) -> None:
        """A pillar of light lands."""
        gold = (255, 200, 110)
        self.pop(x, floor + 0.3, gold, 1.8, 2.0, 0.25)
        for s in (-1, 1):
            self.puff(x + 0.5 * s, floor + 0.12, 4, (190, 176, 170), 0.34, 0.42, (2.4 * s, 0.35, 0.0), 0.12, 0.8)
        self.bits(x, floor + 0.05, 9, stone, 0.1, 3.0, floor, 3.4, 1.1, 0.3)
        self.ember(x, floor + 0.2, 14, gold, 3.4, 6.5, 0.3, 1.0, math.pi / 2, 0.8)

    def vanish(self, x, y, colour) -> None:
        """A boss goes, or comes back."""
        self.puff(x, y, 9, tuple(c * 0.45 for c in colour), 0.6, 0.45, (0.0, 0.7, 0.0), 0.7, 0.9)
        self.ember(x, y, 18, colour, 2.0, 5.0, 0.8, 1.0)

    def rush(self, x, y, way: int, colour) -> None:
        """A boss tearing across the arena."""
        dy = self.rng.uniform(-1.6, 1.4)
        self.puff(x - 0.5 * way, y + dy, 1, tuple(c * 0.5 for c in colour), 0.55, 0.5, (-1.6 * way, 0.2, 0.0), 0.25, 0.55)
        self.ember(x, y + dy, 2, colour, 1.6, 6.0, 0.3, 0.7, math.pi if way > 0 else 0.0, 0.5)

    def awaken(self, x, y, colour, who=None) -> None:
        """A boss loses a third of itself, and takes it badly; ``who()`` is where it has got to."""
        self.ring(x, y, colour, 5.5, 3.4, 0.6, who=who)
        self.ring(x, y, WHITE, 3.4, 2.4, 0.4, who=who)
        self.pop(x, y, colour, 3.0, 2.2, 0.4)
        self.ember(x, y, 54, colour, 6.0, 6.5, 0.6, 1.3)
        self.puff(x, y, 10, tuple(c * 0.4 for c in colour), 0.7, 0.5, (0.0, 0.8, 0.0), 0.8, 1.2)
        self.flash(x, y, colour, 90.0, 15.0, 0.5, 2.0)

    def crack(self, x, y, colour) -> None:
        """Light breaking out of a dying boss."""
        self.pop(x, y, WHITE, 0.9, 2.4, 0.2)
        self.ring(x, y, colour, 1.5, 2.6, 0.35)
        self.spark(x, y, 12, colour, 7.0, None, 1.0, 7.0)
        self.ember(x, y, 9, colour, 3.0, 6.0, 0.2, 1.0)
        self.flash(x, y, colour, 34.0, 10.0, 0.25, 1.6)

    def finale(self, x, y, colour) -> None:
        """A boss is banished."""
        for radius, tint, life in ((9.0, colour, 1.0), (6.0, WHITE, 0.7), (3.4, colour, 0.5)):
            self.ring(x, y, tint, radius, 3.0, life)
        self.pop(x, y, WHITE, 3.4, 1.8, 0.45)
        self.ember(x, y, 110, colour, 7.5, 7.0, 0.7, 2.3, rise=0.8)
        self.spark(x, y, 40, WHITE, 10.0, None, 1.0, 7.0, life=0.7)
        self.puff(x, y, 14, tuple(c * 0.5 for c in colour), 0.9, 0.5, (0.0, 0.9, 0.0), 1.0, 1.7)
        self.flash(x, y, colour, 160.0, 20.0, 1.0, 2.5)

    # ------------------------------------------------------------------ the floor
    def grains(self, x, y, stone) -> None:
        """Grit falling from under a loose slab."""
        self.bits(x + self.rng.uniform(-0.4, 0.4), y - 0.3, 1, stone, 0.04, 0.2, NEVER, 0.0, 0.7, 0.03)

    def cave_in(self, x, y, stone) -> None:
        """A slab gives way: it goes down in pieces."""
        self.bits(x, y, 13, stone, 0.2, 1.3, NEVER, 0.6, 1.1, 0.26)
        self.puff(x, y, 6, (140, 134, 136), 0.34, 0.44, (0.0, 0.3, 0.0), 0.28, 0.9)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        self.t += dt
        for pool in self.pools:
            pool.update(dt)
        live = self.pages.alive
        if len(live):                                               # paper slides from side to side as it falls
            self.pages.pos[live, 0] += np.sin(self.t * 5.0 + live) * 0.7 * dt
        for r in self.rings:
            r[6] -= dt
            if r[8] is not None:
                r[0], r[1] = r[8]()
        for f in self.flashes:
            f[6] -= dt
        self.rings = [r for r in self.rings if r[6] > 0]
        self.flashes = [f for f in self.flashes if f[6] > 0]

    def lights(self) -> list:
        return [PointLight((x, y, z), colour, k * (left / total), reach)
                for x, y, z, colour, k, reach, left, total in self.flashes]

    def draw(self, r, cast) -> None:
        """Everything in at most a draw a pool, and one for the rings."""
        self._cards(r, cast.card, cast.haze, self.smoke, swell=True, turn=self.turn[:, 0])
        self._cards(r, cast.card, cast.soft, self.glows)
        for pool, size, stretch in ((self.embers, 0.02, 0.012), (self.sparks, 0.018, 0.035)):
            idx = pool.alive
            if not len(idx):
                continue
            k = pool.fade(idx)
            v = pool.vel[idx]
            width = size * pool.scale[idx] * (0.4 + 0.6 * k)
            length = width + np.minimum(np.linalg.norm(v, axis=1), 14.0) * stretch
            tints = pool.color[idx].copy()
            tints[:, :3] *= k[:, None]
            r.draw_instanced(cast.block, cast.hot, streak_matrices(pool.pos[idx], v, 2 * length, 2 * width, np.zeros(3)), tints)
        for pool, shape, mat, flat in ((self.chips, cast.block, cast.chip, 0.6), (self.pages, cast.block, cast.chip, 0.05)):
            idx = pool.alive
            if not len(idx):
                continue
            k = np.clip(pool.fade(idx) * 4.0, 0.0, 1.0)              # they shrink away at the end
            mats = tumble(pool.pos[idx], self.turn[idx] * (pool.max[idx] - pool.life[idx])[:, None])
            size = (pool.scale[idx] * k)[:, None]
            across = np.array([[1.0, flat, 0.8]]) if flat > 0.1 else np.array([[0.2, 0.008, 0.26]])
            mats[:, :3, :3] *= (size * across)[:, None, :]
            r.draw_instanced(shape, mat, mats, pool.color[idx])
        if self.rings:
            mats, tints = [], []
            for x, y, z, colour, radius, k, left, total, _who in self.rings:
                u = 1.0 - left / total
                s = radius * (1.0 - (1.0 - u) ** 2.4) + 0.05
                mats.append(m3.translate(x, y, z) @ m3.scale(s, s, 1.0))
                tints.append(lin(colour, k * (1.0 - u) ** 1.6))
            r.draw_instanced(cast.hoop, cast.band, mats, tints)

    @staticmethod
    def _cards(r, card, mat, pool, swell: bool = False, turn=None) -> None:
        idx = pool.alive
        if not len(idx):
            return
        k = pool.fade(idx)
        mats = np.zeros((len(idx), 4, 4))
        size = pool.scale[idx]
        if turn is None:
            mats[:, 0, 0] = mats[:, 1, 1] = size
        else:                                                       # each puff its own way up, turning slowly
            a = turn[idx % len(turn)] * (1.0 - 0.08 * k)
            mats[:, 0, 0] = mats[:, 1, 1] = np.cos(a) * size
            mats[:, 1, 0] = np.sin(a) * size
            mats[:, 0, 1] = -mats[:, 1, 0]
        mats[:, 2, 2] = mats[:, 3, 3] = 1.0
        mats[:, :3, 3] = pool.pos[idx]
        tints = pool.color[idx].copy()
        if swell:
            tints[:, 3] *= k * (2.0 - k)
        else:
            tints[:, :3] *= (k * k)[:, None]
        r.draw_instanced(card, mat, mats, tints)

    def clear(self) -> None:
        for pool in self.pools:
            pool.clear()
        self.rings, self.flashes = [], []


def tumble(pos, angles) -> np.ndarray:
    """Matrices turned by ``angles`` (N x 3, about x, then y, then z) and standing at ``pos``."""
    (cx, cy, cz), (sx, sy, sz) = np.cos(angles).T, np.sin(angles).T
    m = np.zeros((len(pos), 4, 4))
    m[:, 0, 0], m[:, 0, 1], m[:, 0, 2] = cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx
    m[:, 1, 0], m[:, 1, 1], m[:, 1, 2] = sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx
    m[:, 2, 0], m[:, 2, 1], m[:, 2, 2] = -sy, cy * sx, cy * cx
    m[:, :3, 3] = pos
    m[:, 3, 3] = 1.0
    return m


# ---------------------------------------------------------------------------- the air of each place
class Air:
    """What drifts about each place: moths round the street lamps, fireflies over the graves, dust in the manor's
    moonlight, leaves over the roofs, drips in the vaults and pale ash rising at the last. It is worked out from the
    time alone, so it costs a few small sums and one draw."""

    COUNT = {"town": 4, "graveyard": 26, "manor": 70, "roofs": 18, "vaults": 9, "finale": 56}       # town: a lamp

    def __init__(self, theme: str, seed: int = 5):
        self.theme = theme
        rng = np.random.default_rng(seed)
        n = self.COUNT[theme] if theme != "town" else 64
        self.u = rng.uniform(0.0, 1.0, (n, 3))                   # where each one is in its box
        self.w = rng.uniform(0.6, 1.4, (n, 3))                   # and its own pace

    def draw(self, r, cast, cx: float, t: float, half_w: float, ground: float, lamps=(), calm: bool = False) -> None:
        getattr(self, "_" + self.theme)(r, cast, cx, t, half_w + 2.0, ground, lamps, calm)

    def _spread(self, cx: float, half: float, wind=0.0) -> np.ndarray:
        """Each one's place along the stage: fixed in the world but for the wind, and always somewhere on screen."""
        wide = 2.0 * half
        return cx - half + (self.u[:, 0] * wide + wind - cx + half) % wide

    @staticmethod
    def _specks(r, cast, x, y, z, size, tints) -> None:
        mats = np.zeros((len(x), 4, 4))
        mats[:, 0, 0] = mats[:, 1, 1] = size
        mats[:, 2, 2] = mats[:, 3, 3] = 1.0
        mats[:, 0, 3], mats[:, 1, 3], mats[:, 2, 3] = x, y, z
        r.draw_instanced(cast.card, cast.soft, mats, tints)

    @staticmethod
    def _tint(colour, k) -> np.ndarray:
        """One colour at many strengths."""
        out = np.tile(np.asarray(lin(colour), np.float32), (len(k), 1))
        out[:, :3] *= np.asarray(k)[:, None]
        return out

    def _town(self, r, cast, cx, t, half, ground, lamps, calm) -> None:
        near = [(x, y) for x, y in lamps if abs(x - cx) < half][:16]
        n = 4 * len(near)
        if not n:
            return
        at = np.repeat(np.array(near), 4, axis=0)
        seed = (np.repeat(np.array([int(x * 7) for x, _y in near]), 4) + np.arange(n)) % 64
        w, u = self.w[seed], self.u[seed] * math.tau
        a = t * 2.6 * w + u
        far = 0.42 + 0.3 * np.sin(a[:, 1] * 0.7 + u[:, 2])
        pos = np.stack([at[:, 0] + np.cos(a[:, 0]) * far + 0.08 * np.sin(t * 17 * w[:, 0]),
                        at[:, 1] + 3.45 + 0.3 * np.sin(a[:, 1]) + 0.07 * np.sin(t * 23 * w[:, 2] + u[:, 0]),
                        -1.0 + np.sin(a[:, 0]) * far], axis=1)
        mats = tumble(pos, np.stack([np.sin(t * 40.0 + u[:, 0]) * 1.1, a[:, 0], u[:, 1]], axis=1))
        mats[:, :3, :3] *= np.array([[[0.085, 0.01, 0.055]]])
        r.draw_instanced(cast.block, cast.chip, mats, self._tint((236, 216, 188), np.ones(n)))

    def _graveyard(self, r, cast, cx, t, half, ground, _lamps, calm) -> None:
        w, u = self.w, self.u * math.tau
        x = self._spread(cx, half) + 0.7 * np.sin(t * 0.5 * w[:, 0] + u[:, 1])
        y = ground + 0.35 + 2.1 * self.u[:, 1] + 0.3 * np.sin(t * 0.9 * w[:, 1] + u[:, 0])
        z = -5.0 * self.u[:, 2] + 0.5
        k = np.clip(np.sin(t * 1.3 * w[:, 2] + u[:, 1]), 0.0, 1.0) ** 2
        self._specks(r, cast, x, y, z, 0.13, self._tint((196, 255, 110), 3.4 * k))

    def _manor(self, r, cast, cx, t, half, ground, _lamps, calm) -> None:
        w, u = self.w, self.u * math.tau
        x = self._spread(cx, half, t * 0.12) + 0.3 * np.sin(t * 0.3 * w[:, 0] + u[:, 1])
        y = ground + 0.3 + (self.u[:, 1] * 6.2 - t * 0.05 * w[:, 1]) % 6.2
        z = -3.6 * self.u[:, 2]
        k = 0.35 + 0.65 * np.sin(t * 0.8 * w[:, 2] + u[:, 2]) ** 2
        self._specks(r, cast, x, y, z, 0.035, self._tint((255, 226, 190), 0.75 * k))

    def _roofs(self, r, cast, cx, t, half, ground, _lamps, calm) -> None:
        w, u = self.w, self.u * math.tau
        pace = 1.1 if calm else 4.2
        wide = 2.0 * half
        x = cx - half + (self.u[:, 0] * wide + t * pace * w[:, 0] - cx + half) % wide
        y = ground + 0.6 + (self.u[:, 1] * 8.0 - t * 0.55 * w[:, 1]) % 8.0 + 0.5 * np.sin(t * 1.9 * w[:, 1] + u[:, 0])
        z = 1.6 - 6.0 * self.u[:, 2]
        mats = tumble(np.stack([x, y, z], axis=1), np.stack([t * 2.3 * w[:, 0] + u[:, 0], t * 1.7 * w[:, 1], u[:, 2]], axis=1))
        mats[:, :3, :3] *= np.array([[[0.17, 0.012, 0.1]]])
        r.draw_instanced(cast.block, cast.chip, mats, self._tint((206, 122, 64), 0.6 + 0.6 * self.u[:, 1]))

    def _vaults(self, r, cast, cx, t, half, ground, _lamps, calm) -> None:
        high, fall = 6.4, 1.05
        x = self._spread(cx, half)
        k = (t / (2.6 * self.w[:, 0]) + self.u[:, 1]) % 1.0 * 2.6 * self.w[:, 0]        # seconds since it let go
        y = ground + high - 0.5 * 11.6 * k * k
        z = -2.4 - 1.2 * self.u[:, 2]
        on = k < fall
        if on.any():
            mats = np.zeros((int(on.sum()), 4, 4))
            mats[:, 0, 0] = mats[:, 2, 2] = 0.016
            mats[:, 1, 1] = 0.05 + 0.16 * k[on]
            mats[:, 0, 3], mats[:, 1, 3], mats[:, 2, 3], mats[:, 3, 3] = x[on], y[on], z[on], 1.0
            r.draw_instanced(cast.block, cast.hot, mats, self._tint((150, 226, 240), np.full(len(mats), 0.9)))
        since = (k - fall) / 0.4
        wet = (since >= 0) & (since < 1)
        if wet.any():                                               # a ripple where it landed
            s = 0.05 + 0.34 * since[wet]
            mats = np.zeros((int(wet.sum()), 4, 4))
            mats[:, 0, 0], mats[:, 2, 1], mats[:, 1, 2], mats[:, 3, 3] = s, -s, 1.0, 1.0      # a hoop laid flat
            mats[:, 0, 3], mats[:, 1, 3], mats[:, 2, 3] = x[wet], ground + 0.03, z[wet]
            r.draw_instanced(cast.hoop, cast.band, mats, self._tint((150, 226, 240), 0.8 * (1.0 - since[wet])))

    def _finale(self, r, cast, cx, t, half, ground, _lamps, calm) -> None:
        w, u = self.w, self.u * math.tau
        x = self._spread(cx, half, t * 0.2) + 0.5 * np.sin(t * 0.6 * w[:, 0] + u[:, 1])
        y = ground + (self.u[:, 1] * 11.0 + t * 0.45 * w[:, 1]) % 11.0
        z = 1.2 - 7.0 * self.u[:, 2]
        k = 0.4 + 0.6 * np.sin(t * 1.1 * w[:, 2] + u[:, 2]) ** 2
        self._specks(r, cast, x, y, z, 0.05, self._tint((226, 206, 255), 1.3 * k))


__all__ = ["Air", "Effects", "SOULS", "UNDERFOOT"]

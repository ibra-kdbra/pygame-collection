"""What flies, burns and falls in the Depths: chips from a blow, fire, smoke, motes of a potion, rings, shots, and the dead.

It only shows what the rules have settled already, and has a chance of its own. Places are the game's tiles; ``up`` is in metres.
Everything lights what is round it for a moment, but only in the parts of a floor you know: the veil of ``halls3d.Sight`` covers
the rest.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import fx3d, mesh
from ...engine import math3d as m3
from ...engine.material import Material
from ...engine.renderer3d import PointLight
from . import art3d, data
from .stone3d import TILE

F32 = np.float32
FIRE, SPARK, VIOLET, MEND, GOLD = (255, 128, 44), (255, 214, 150), (156, 120, 255), (110, 255, 150), (255, 200, 90)
BLOOD = (255, 84, 70)
WATER, STONE, SOOT = (190, 224, 228), (196, 180, 156), (150, 118, 104)
STEEL, GLASS = (206, 220, 255), (110, 214, 255)
DYING, BOSS_DYING = 0.5, 1.5               # seconds it takes to be gone
MOST_LIGHTS = 14


class Bits:
    """The few shapes and surfaces it is all made of, shared by every game in the window."""

    def __init__(self, ctx):
        self.box, self.ball = mesh.Mesh(ctx, mesh.box()), mesh.Mesh(ctx, mesh.sphere(1.0, 8, 6))
        self.hoop, self.card = mesh.Mesh(ctx, fx3d.hoop(72, 0.30)), mesh.Mesh(ctx, mesh.plane(1.0, 1.0, uv_scale=1.0).transformed(m3.rotate_x(math.pi / 2)))
        self.disc = fx3d.soft_disc(ctx)
        self.hot = Material("spark", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False)
        self.wave = Material("wave", base_color=(0, 0, 0), base_color_tex=self.disc, roughness=1.0, alpha_mode="add", emissive=(255, 255, 255), double_sided=True, casts_shadow=False)
        self.smoke = Material("smoke", base_color=(150, 140, 136), base_color_tex=self.disc, roughness=1.0, alpha=0.7, alpha_mode="blend", soft=0.5, casts_shadow=False, ground_light=0.6)

    def release(self) -> None:
        for thing in (self.box, self.ball, self.hoop, self.card, self.disc):
            thing.release()


class Effects:
    def __init__(self, seed: int, amount: float = 1.0):
        self.rng = np.random.default_rng(seed)
        self.amount = amount                              # the player's setting
        self.chips, self.motes, self.puffs = fx3d.Pool(1200, gravity=7.0, drag=1.7), fx3d.Pool(500, gravity=-0.4, drag=1.2), fx3d.Pool(90, gravity=-0.35, drag=1.4)
        self.rings: list = []                             # [place, seconds so far, seconds in all, metres, light]
        self.lights: list = []                            # [place, colour, power, range, seconds so far, seconds in all]
        self.fallen: list = []                            # [who, seconds so far, seconds in all]
        self.soon: list = []                              # [seconds until then, what to do]

    # ------------------------------------------------------------------ the stuff
    def _n(self, n: float) -> int:
        n *= self.amount
        return int(n) + int(self.rng.random() < n % 1)

    def burst(self, x, y, colour, n: int, fast=(1.0, 3.4), up: float = 0.8, life=(0.25, 0.6), way=None, wide: float = math.pi, bright=(1.4, 4.0), size=(0.018, 0.036)) -> None:
        """Bright chips. ``way`` (radians, 0 along +x of the tiles) sends them that way, within ``wide`` of it."""
        n, rng = self._n(n), self.rng
        if not n:
            return
        a = rng.uniform(-wide, wide, n) + (way or 0.0)
        v = rng.uniform(*fast, n)
        light = np.concatenate([art3d.lin(colour)[None] * rng.uniform(*bright, (n, 1)), np.ones((n, 1))], axis=1)
        self.chips.spawn(np.array(art3d.at(x, y, up)) + rng.normal(0, 0.08, (n, 3)), np.stack([np.cos(a) * v, rng.uniform(0.4, 1.0, n) * fast[1], np.sin(a) * v], axis=1),
                         rng.uniform(*life, n), rng.uniform(*size, n), light, floor=0.03)

    def rise(self, x, y, colour, n: int, wide: float = 0.45, tall=(0.2, 1.4), speed=(0.4, 1.3), life=(0.5, 1.2), bright=(1.2, 3.0)) -> None:
        """Motes that drift up round somebody."""
        n, rng = self._n(n), self.rng
        if not n:
            return
        a, r = rng.uniform(0, math.tau, n), wide * np.sqrt(rng.random(n))
        px, _up, pz = art3d.at(x, y)
        light = np.concatenate([art3d.lin(colour)[None] * rng.uniform(*bright, (n, 1)), np.ones((n, 1))], axis=1)
        self.motes.spawn(np.stack([px + np.cos(a) * r, rng.uniform(*tall, n), pz + np.sin(a) * r], axis=1), np.stack([-np.sin(a) * 0.25, rng.uniform(*speed, n), np.cos(a) * 0.25], axis=1),
                         rng.uniform(*life, n), rng.uniform(0.016, 0.034, n), light)

    def stream(self, a, b, colour, n: int, fast: float = 5.0) -> None:
        """Motes from one place (in metres) to another."""
        n, rng = self._n(n), self.rng
        a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
        far = float(np.linalg.norm(b - a))
        if not n or far < 0.1:
            return
        light = np.concatenate([art3d.lin(colour)[None] * rng.uniform(1.5, 4.0, (n, 1)), np.ones((n, 1))], axis=1)
        at = a[None] + rng.normal(0, 0.07, (n, 3)) + (b - a)[None] * rng.uniform(0.0, 0.35, (n, 1))
        self.motes.spawn(at, (b - at) * (fast / far), far / fast * rng.uniform(0.7, 1.0, n), rng.uniform(0.02, 0.04, n), light)

    def puff(self, x, y, n: int, shade: float = 1.0, up: float = 0.5, wide: float = 0.5, size=(0.35, 0.8), life=(0.7, 1.5)) -> None:
        n, rng = self._n(n), self.rng
        if not n:
            return
        px, _up, pz = art3d.at(x, y)
        self.puffs.spawn(np.stack([px + rng.normal(0, wide, n), up + rng.uniform(-0.2, 0.4, n), pz + rng.normal(0, wide, n)], axis=1), np.stack([rng.normal(0, 0.5, n), rng.uniform(0.2, 0.8, n), rng.normal(0, 0.5, n)], axis=1),
                         rng.uniform(*life, n), rng.uniform(*size, n), (shade, shade, shade, 0.6), grow=0.7)

    def ring(self, x, y, colour, tiles: float, seconds: float, up: float = 0.12, k: float = 3.0) -> None:
        self.rings.append([art3d.at(x, y, up), 0.0, seconds, tiles * TILE, art3d.lin(colour, k)])

    def light(self, x, y, colour, power: float, tiles: float, seconds: float, up: float = 1.0) -> None:
        self.lights = [*self.lights[1 - MOST_LIGHTS:], [art3d.at(x, y, up), colour, power, tiles * TILE, 0.0, seconds]]

    def then(self, seconds: float, do) -> None:
        self.soon.append([seconds, do])

    # ------------------------------------------------------------------ moments
    def hit(self, x, y, kind: str, how: str, way: float) -> None:
        """A blow lands on somebody; ``way`` is where it drives them."""
        colour = data.MONSTERS[kind]["color"]
        hard = how != "hit"
        self.burst(x, y, colour, 30 if hard else 18, (1.0, 4.4), way=way, wide=0.9, size=(0.022, 0.044))
        self.burst(x, y, FIRE if how == "fire" else SPARK, 18 if hard else 10, (0.6, 3.4), life=(0.14, 0.34), bright=(3.0, 8.0))
        self.light(x, y, FIRE if how == "fire" else (255, 226, 190), 26.0 if hard else 10.0, 2.4, 0.22)
        if how == "crit":
            self.ring(x, y, GOLD, 0.95, 0.3, 0.7)

    def hurt(self, x, y) -> None:
        self.burst(x, y, BLOOD, 16, (0.8, 3.0), up=1.0, size=(0.02, 0.04))

    def death(self, who) -> None:
        boss = who.kind.startswith("boss")
        colour = data.MONSTERS[who.kind]["color"]
        self.fallen.append([who, 0.0, BOSS_DYING if boss else DYING])
        self.burst(who.x, who.y, colour, 60 if boss else 16, (1.0, 5.5 if boss else 3.4), life=(0.3, 1.1 if boss else 0.7))
        self.puff(who.x, who.y, 10 if boss else 3, 0.8, wide=0.7 if boss else 0.3)
        if boss:
            for k in range(5):
                self.then(0.2 * k, lambda k=k: (self.ring(who.x, who.y, colour, 2.0 + 0.8 * k, 0.6), self.burst(who.x, who.y, GOLD, 26, (1.5, 6.0)), self.light(who.x, who.y, GOLD, 70.0, 6.0, 0.5)))

    def explode(self, x, y) -> None:
        """The square of nine tiles round a Powder Keg goes up."""
        self.light(x, y, (255, 160, 80), 190.0, 6.5, 0.5)
        self.ring(x, y, FIRE, 1.6, 0.4, 0.2, 7.0)
        self.burst(x, y, FIRE, 70, (1.5, 7.5), life=(0.3, 0.9), bright=(3.0, 9.0), size=(0.02, 0.05))
        self.burst(x, y, (150, 104, 70), 22, (1.0, 5.0), life=(0.5, 1.1), bright=(0.2, 0.5), size=(0.03, 0.07))           # staves
        self.puff(x, y, 12, 0.9, wide=0.8, size=(0.5, 1.1))

    def struck(self, x, y, colour) -> None:
        """A shot has arrived."""
        self.burst(x, y, colour, 14, (1.0, 3.6), up=1.0, life=(0.15, 0.4), bright=(2.0, 6.0))
        self.light(x, y, colour, 40.0, 2.8, 0.25)

    # ------------------------------------------------------------------ underfoot, and what comes down on the floor
    def ripple(self, x, y, tiles: float, seconds: float = 0.7, k: float = 0.22) -> None:
        self.ring(x, y, WATER, tiles, seconds, 0.02, k)

    def splash(self, x, y, n: int, fast: float) -> None:
        self.burst(x, y, WATER, n, (0.3 * fast, fast), up=0.06, life=(0.18, 0.42), bright=(0.15, 0.6), size=(0.014, 0.028))

    def step(self, x, y, realm: str) -> None:
        """A boot comes down: a ring in the water, a little dust, or cinders."""
        if realm == "sunken":
            self.ripple(x, y, 0.55)
            self.splash(x, y, 6, 1.5)
        elif realm == "ember":
            self.burst(x, y, FIRE, 3, (0.3, 1.1), up=0.05, life=(0.2, 0.5), bright=(0.8, 2.4), size=(0.012, 0.022))
        else:
            self.puff(x, y, 1, 0.75 if realm == "undercroft" else 0.4, 0.08, 0.12, (0.14, 0.26), (0.35, 0.7))

    def tread(self, x, y, realm: str) -> None:
        """Somebody heavy does."""
        if realm == "sunken":
            self.ripple(x, y, 1.2, 0.9, 0.35)
            self.splash(x, y, 12, 2.6)
            return
        self.puff(x, y, 3, 0.7 if realm == "undercroft" else 0.45, 0.12, 0.35, (0.22, 0.45), (0.5, 1.0))
        self.burst(x, y, FIRE if realm == "ember" else STONE, 6, (0.6, 2.0), up=0.05, life=(0.2, 0.45), bright=(0.8, 2.4) if realm == "ember" else (0.1, 0.35))

    def slam(self, x, y, realm: str) -> None:
        """A blow that somebody drew back for comes down, on you or on the stones where you were."""
        self.ring(x, y, WATER if realm == "sunken" else STONE, 1.1, 0.35, 0.06, 0.8)
        self.burst(x, y, WATER if realm == "sunken" else STONE, 22, (1.0, 4.2), up=0.1, life=(0.25, 0.6), bright=(0.15, 0.7), size=(0.02, 0.045))
        self.puff(x, y, 4, 0.7, 0.15, 0.4, (0.25, 0.5), (0.5, 1.0))
        for _ in range(3):
            self.burst(x, y, SPARK, 4, (1.0, 3.4), up=0.1, life=(0.12, 0.3), bright=(2.0, 5.0))

    def trail(self, x0, y0, x1, y1, seconds: float, realm: str) -> None:
        """Somebody has run from there to here."""
        n = max(1, round(2 * max(abs(x1 - x0), abs(y1 - y0))))
        for k in range(n):
            x, y = x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n
            self.then(seconds * k / n, lambda x=x, y=y: (self.tread(x, y, realm), self.burst(x, y, SPARK, 5, (0.6, 2.6), up=0.08, life=(0.15, 0.4), bright=(1.5, 5.0))))

    # ------------------------------------------------------------------ and what a place does by itself (``life3d``)
    def drop(self, x, y) -> None:
        self.ripple(x, y, 0.45, 0.9, 0.28)
        self.splash(x, y, 4, 0.9)

    def grit(self, x, y) -> None:
        self.burst(x, y, STONE, 12, (0.02, 0.25), up=2.3, life=(0.55, 0.9), bright=(0.10, 0.30), size=(0.012, 0.03))
        self.puff(x, y, 2, 0.6, 1.9, 0.12, (0.2, 0.4), (0.8, 1.4))

    def sparks(self, x, y) -> None:
        self.rise(x, y, FIRE, 6, 0.3, (0.0, 0.1), (0.6, 1.5), (0.7, 1.5), (0.8, 2.4))

    def flare(self, x, y) -> None:
        self.rise(x, y, FIRE, 26, 0.10, (0.0, 0.15), (1.0, 2.8), (0.25, 0.6), (1.5, 4.5))
        self.light(x, y, FIRE, 9.0, 2.0, 0.6, 0.4)

    def pickup(self, x, y, kind: str) -> None:
        self.rise(x, y, {"oil": FIRE}.get(kind, GOLD), 14, 0.3, (0.1, 0.6), (0.9, 2.2), (0.3, 0.7))
        if kind == "oil":
            self.light(x, y, FIRE, 40.0, 4.0, 0.6)

    def open(self, x, y) -> None:
        self.burst(x, y, GOLD, 24, (0.4, 2.2), up=0.4, life=(0.4, 0.9))
        self.light(x, y, GOLD, 34.0, 3.0, 0.7, 0.8)

    def reveal(self, x, y) -> None:
        self.burst(x, y, (190, 128, 74), 20, (1.0, 3.6), up=0.4, bright=(0.3, 0.8), size=(0.03, 0.06))
        self.puff(x, y, 3, 0.8, 0.3, 0.3)

    def drink(self, x, y, colour) -> None:
        self.rise(x, y, colour, 26, 0.4, (0.2, 1.2), (0.5, 1.5))
        self.light(x, y, colour, 22.0, 2.6, 0.7)

    def heal(self, x, y) -> None:
        self.rise(x, y, MEND, 22, 0.5, (0.1, 0.9), (0.7, 1.7))
        self.light(x, y, MEND, 24.0, 2.8, 0.7)

    def blink(self, x, y) -> None:
        """Where somebody was, or is now, who went there without walking."""
        self.rise(x, y, VIOLET, 46, 0.45, (0.0, 1.8), (1.0, 3.6), (0.3, 0.9), (2.0, 5.0))
        self.ring(x, y, VIOLET, 1.5, 0.5, k=5.0)
        self.light(x, y, VIOLET, 70.0, 4.5, 0.6)

    def mapped(self, x, y) -> None:
        for k in range(3):
            self.then(0.14 * k, lambda: self.ring(x, y, (90, 230, 180), 9.0, 0.9, k=2.2))
        self.rise(x, y, (90, 230, 180), 24)

    def fire(self, x, y) -> None:
        """The scroll: it burns whoever you see within six tiles."""
        self.light(x, y, (255, 150, 70), 260.0, 8.5, 0.7, 1.4)
        self.ring(x, y, FIRE, 6.4, 0.5, 0.3, 7.0)
        for k in range(3):
            self.then(0.05 * k, lambda k=k: self.burst(x, y, FIRE, 70, (4.0 + 2 * k, 13.0), up=0.5, life=(0.25, 0.75), bright=(3.0, 9.0), size=(0.02, 0.05)))

    def summon(self, x, y) -> None:
        self.rise(x, y, (230, 90, 210), 20, 0.45, (0.0, 0.8), (0.6, 2.0), (0.4, 0.8))
        self.puff(x, y, 3, 0.6, 0.4, 0.25)
        self.light(x, y, (230, 90, 210), 26.0, 2.4, 0.5)

    def dark(self, x, y) -> None:
        """The dark bites: it closes in on you."""
        a, rng = self.rng.uniform(0, math.tau, self._n(26)), self.rng
        for t in a:
            r = rng.uniform(0.9, 1.5)
            px, _u, pz = art3d.at(x, y)
            self.stream((px + math.cos(t) * r, rng.uniform(0.2, 1.8), pz + math.sin(t) * r), (px, 0.8, pz), VIOLET, 1, 2.6)

    def sicken(self, x, y) -> None:
        self.rise(x, y, (120, 210, 60), 9, 0.3, (0.4, 1.2), (0.3, 0.8))

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        due = [s for s in self.soon if s[0] <= dt]
        self.soon = [[s[0] - dt, s[1]] for s in self.soon if s[0] > dt]
        for _t, do in due:
            do()
        for pool in (self.chips, self.motes, self.puffs):
            pool.update(dt)
        for group, at in ((self.rings, 1), (self.lights, 4), (self.fallen, 1)):
            for one in group:
                one[at] += dt
            group[:] = [one for one in group if one[at] < one[at + 1]]

    @property
    def quiet(self) -> bool:
        """Whether nothing is going on at all."""
        return not (self.rings or self.lights or self.fallen or self.soon or any(len(p.alive) for p in (self.chips, self.motes, self.puffs)))

    def clear(self) -> None:
        for pool in (self.chips, self.motes, self.puffs):
            pool.clear()
        self.rings, self.lights, self.fallen, self.soon = [], [], [], []

    def lamps(self) -> list:
        return [PointLight(place, colour, power * (1 - t / life) ** 2, far, soft=0.9, haze=0.04) for place, colour, power, far, t, life in self.lights]

    def draw(self, r, bits: Bits, cam) -> None:
        i = self.chips.alive
        if len(i):
            speed = np.linalg.norm(self.chips.vel[i], axis=1)
            r.draw_instanced(bits.box, bits.hot, fx3d.streak_matrices(self.chips.pos[i], self.chips.vel[i], 0.05 + speed * 0.03, self.chips.scale[i], (0, 0, 0)), self._tint(self.chips, i))
        i = self.motes.alive
        if len(i):
            r.draw_instanced(bits.ball, bits.hot, _balls(self.motes.pos[i], self.motes.scale[i]), self._tint(self.motes, i))
        i = self.puffs.alive
        if len(i):
            back = np.asarray(cam.position, np.float64) - np.asarray(cam.target)
            back /= np.linalg.norm(back)
            right = np.cross((0.0, 1.0, 0.0), back)
            right /= np.linalg.norm(right)
            tint = self.puffs.color[i].copy()
            k = self.puffs.fade(i)
            tint[:, 3] *= np.clip(k * 1.6, 0, 1) * np.clip((1 - k) * 8, 0, 1)
            r.draw_instanced(bits.card, bits.smoke, fx3d.card_matrices(self.puffs.pos[i], self.puffs.scale[i], right, np.cross(back, right), back, (0, 0, 0)), tint)
        for (x, up, z), age, life, size, light in self.rings:
            k = age / life
            r.draw(bits.hoop, bits.wave, m3.translate(x, up, z) @ m3.rotate_x(-math.pi / 2) @ m3.scale(0.2 + size * (1 - (1 - k) ** 2)), tint=(*(light * (1 - k) ** 2), 1.0))

    @staticmethod
    def _tint(pool, i) -> np.ndarray:
        tint = pool.color[i].copy()
        tint[:, :3] *= pool.fade(i)[:, None]
        return tint


def shot(x0, y0, x1, y1, colour, u: float) -> tuple:
    """A bolt on its way, ``u`` from 0 to 1: its light, and the balls its tail is made of (matrices, tints)."""
    x, _up, z = art3d.at(x0 + (x1 - x0) * u, y0 + (y1 - y0) * u)
    d = np.array([x1 - x0, 0.0, y1 - y0], np.float64)
    far = max(1e-6, float(np.linalg.norm(d)))
    back = np.arange(26) / 26
    tail = min(1.7, far * TILE * u)
    at = np.array([x, 1.0, z]) - d[None] / far * back[:, None] * tail
    tint = np.concatenate([np.tile(art3d.lin(colour), (26, 1)) * (0.4 + 4.0 * (1 - back[:, None]) ** 2), np.ones((26, 1))], axis=1)
    return PointLight((x, 1.0, z), colour, 30.0, 4.0, soft=0.5, haze=0.10), _balls(at, 0.17 * (1 - back) ** 0.8 + 0.01), tint.astype(F32)


def swoosh(points, fresh, colour, k: float) -> tuple:
    """The air a blade has cut (``cast3d.Hero.sweep``, in the world): (matrices, tints) of the streaks it is drawn with."""
    a, b = points[:, :-1].reshape(-1, 3), points[:, 1:].reshape(-1, 3)
    rows, n = points.shape[0], points.shape[1] - 1
    wide = float(np.linalg.norm(points[-1, -1] - points[0, -1])) / max(1, rows - 1)
    far = np.linalg.norm(b - a, axis=1)
    light = np.outer(np.linspace(0.35, 1.0, rows), np.asarray(fresh)[1:] ** 2).reshape(-1)
    tint = np.concatenate([art3d.lin(colour)[None] * (k * light)[:, None], np.ones((rows * n, 1))], axis=1)
    return fx3d.streak_matrices((a + b) / 2, b - a, far + 1e-4, np.full(len(a), wide), (0, 0, 0)), tint.astype(F32)


def _balls(at, size) -> np.ndarray:
    m = np.zeros((len(at), 4, 4), F32)
    m[:, 0, 0] = m[:, 1, 1] = m[:, 2, 2] = size
    m[:, 3, 3] = 1.0
    m[:, :3, 3] = at
    return m

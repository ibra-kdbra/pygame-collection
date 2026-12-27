"""Who else is in Neon Arena's yard at night.

Whoever is heard is seen, and on that side: the drop that falls into a puddle, the dead letter that tries once more, the train
behind the wall, of which only the light of its windows gets into the yard; the steam from under the kitchen, a tin the wind
has found, and the cat; a ball that rolls into ten pins that nobody set up; a coin, and somebody's whole hand of cards.

Nothing here is in the way or means anything. Everyone keeps to the strip behind the net's far edge, below the net, and none
of them glows like glass with gas in it. ``Folk`` holds the pieces, ``Life`` says who is about and where. It has its own random
numbers, keeps still with reduced motion, and thins out with the Particles setting.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.fx3d import Pool, tumble
from ...engine.material import Material
from .cast3d import lin
from .yard3d import FLOOR, LAMPS

F32 = np.float32
LANE = -8.72                                         # where they come along: just behind the frame, in front of the scrap
EDGE, SIGN = 17.6, 6.0                               # how far out they come from, and where the sign begins
WALK, RUN = 1.55, 6.5                                # metres a second a cat goes, and one that has had a fright
LOOKS = 1.7                                          # seconds it stands and looks at you
ROLL, CRASH = 1.86, 0.62                             # seconds a ball rolls, and the pins take to fall (as they are heard)
DOWN = 6.5                                           # seconds the pins lie before somebody sets them up again
TRAIN, WINDOWS = 9.0, 11                             # metres a second, and how many windows go by
BUZZ = 1.7                                           # seconds a dead letter tries
MOTHS = 4                                            # round each of the lamps next to the sign
PINS = np.array([(row * 0.30, (k - row / 2) * 0.32) for row in range(4) for k in range(row + 1)])      # the first of them towards the ball
SUITS = ((235, 232, 222), (235, 232, 222), (150, 40, 44))      # two cards in three lie face up


def _blob(x, y, z, rx, ry, rz, turn: float = 0.0) -> mesh.MeshData:
    return mesh.sphere(1.0, 12, 8).transformed(m3.translate(x, y, z) @ m3.rotate_y(turn) @ m3.scale(rx, ry, rz))


class Folk:
    """The pieces. Whoever goes somewhere looks along +x. Making them uses no OpenGL until they are first drawn."""

    def __init__(self, ctx):
        def mk(data):
            return mesh.Mesh(ctx, data)

        lying = m3.rotate_z(-math.pi / 2)            # built upwards, then laid down towards +x
        back = [(-0.34, 0.012), (-0.325, 0.05), (-0.28, 0.092), (-0.20, 0.112), (-0.10, 0.100), (0.0, 0.082), (0.10, 0.088), (0.18, 0.094), (0.25, 0.076), (0.29, 0.042), (0.30, 0.010)]
        trunk = mesh.tube([(y, r * 1.08, r) for y, r in back], 16).transformed(m3.translate(0, 0.30, 0) @ lying)
        neck = mesh.sweep(np.array([(0.18, 0.31, 0.0), (0.26, 0.36, 0.0), (0.32, 0.40, 0.0)]), np.array([0.075, 0.062, 0.055]), sides=12)
        hips = [_blob(x, 0.25, s * 0.062, 0.085, 0.10, 0.045) for x in (-0.20, 0.17) for s in (-1, 1)]
        self.cat = mk(mesh.merge([trunk, neck, *hips]))
        ears = [mesh.tube([(0.0, 0.035, 0.02), (0.075, 0.004, 0.004)], 5).transformed(m3.translate(0.01, 0.06, s * 0.05)) for s in (-1, 1)]
        self.head = mk(mesh.merge([_blob(0, 0, 0, 0.085, 0.08, 0.085), _blob(0.07, -0.02, 0, 0.04, 0.035, 0.045), *ears]))
        self.eyes = mk(mesh.merge([_blob(0.075, 0.028, s * 0.036, 0.013, 0.013, 0.013) for s in (-1, 1)]))
        self.leg = mk(mesh.tube([(-0.26, 0.026, 0.026), (-0.12, 0.024, 0.024), (0.02, 0.036, 0.034)], 7))
        a = np.linspace(0, 1, 9)
        self.tail = mk(mesh.sweep(np.stack([-0.46 * a, 0.10 * a + 0.16 * a ** 2, 0.10 * np.sin(a * 3.6)], 1), 0.024 - 0.012 * a, sides=7))
        self.tin = mk(mesh.tube([(-0.17, 0.10, 0.10), (-0.165, 0.112, 0.112), (-0.15, 0.104, 0.104), (0.15, 0.104, 0.104), (0.165, 0.112, 0.112), (0.17, 0.09, 0.09)], 18))
        self.label = mk(mesh.tube([(-0.11, 0.107, 0.107), (0.11, 0.107, 0.107)], 18, caps=False))
        pin = [(0.0, 0.05), (0.10, 0.082), (0.18, 0.092), (0.30, 0.058), (0.36, 0.040), (0.42, 0.046), (0.49, 0.050), (0.55, 0.022)]
        self.pin = mk(mesh.tube([(y, r, r) for y, r in pin], 14))
        self.neck = mk(mesh.merge([mesh.tube([(y, r, r), (y + 0.028, r - 0.002, r - 0.002)], 14, caps=False) for y, r in ((0.335, 0.052), (0.385, 0.050))]))
        self.ball = mk(mesh.sphere(0.24, 28, 16))
        self.holes = mk(mesh.merge([_blob(x, 0.232, z, 0.034, 0.012, 0.034) for x, z in ((0.03, -0.045), (0.03, 0.045), (-0.055, 0.0))]))
        self.coin = mk(mesh.tube([(-0.016, 0.155, 0.155), (-0.016, 0.17, 0.17), (0.016, 0.17, 0.17), (0.016, 0.155, 0.155)], 28))
        self.card = mk(mesh.plane(0.30, 0.42))
        wing = [(0.0, 0.0, -0.05), (0.085, 0.0, -0.085), (0.10, 0.0, 0.01), (0.05, 0.0, 0.07), (0.0, 0.0, 0.03)]
        p = np.array([(s * x, y, z) for s in (1, -1) for x, y, z in wing], F32)
        tri = np.array([(0, 1, 2), (0, 2, 3), (0, 3, 4), (5, 7, 6), (5, 8, 7), (5, 9, 8)]).reshape(-1)
        self.moth = mk(mesh.MeshData(p[tri], None, p[tri][:, [0, 2]], np.arange(len(tri))))
        lit = dict(ground_light=2.6)                 # (all the light there is comes from the frame and the lamps)
        self.fur = Material("fur", base_color=(104, 94, 98), roughness=0.85, rim=(150, 160, 200), rim_strength=0.6, rim_power=2.0, **lit)
        self.shine = Material("eyes", base_color=(0, 0, 0), roughness=1.0, emissive=(196, 255, 120), emissive_strength=1.6, casts_shadow=False)
        self.steel = Material("tin", base_color=(180, 184, 190), metallic=0.7, roughness=0.35, **lit)
        self.paper = Material("label", base_color=(176, 52, 40), roughness=0.7, **lit)
        self.white = Material("pin", base_color=(226, 220, 206), roughness=0.3, **lit)
        self.red = Material("pin's neck", base_color=(190, 34, 36), roughness=0.4, **lit)
        self.marbled = Material("ball", base_color=(46, 40, 120), roughness=0.12, **lit)
        self.black = Material("holes", base_color=(8, 8, 12), roughness=0.9)
        self.gold = Material("coin", base_color=(226, 172, 80), metallic=0.5, roughness=0.3, emissive=(200, 130, 40), emissive_strength=0.12, **lit)
        self.pasteboard = Material("cards", base_color=(255, 255, 255), roughness=0.6, double_sided=True, **lit)
        self.dust = Material("moths", base_color=(120, 104, 84), roughness=0.9, double_sided=True, emissive=(120, 92, 60), emissive_strength=0.25, casts_shadow=False)
        self.made = [v for v in vars(self).values() if isinstance(v, mesh.Mesh)]

    def release(self) -> None:
        for thing in self.made:
            thing.release()


class Life:
    """Who is about, in one quarter after another."""

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density                       # the player's Particles setting
        self.rng = np.random.default_rng(seed)
        self.t = 0.0
        self.steam = Pool(60, drag=0.7)
        self.cards = Pool(40, gravity=0.0, drag=0.25)
        self.turn, self.spin = self.rng.uniform(0, math.tau, (40, 3)), self.rng.normal(0, 5.0, (40, 3))
        self.phase = self.rng.uniform(0, math.tau, (2 * MOTHS, 3))
        self.clear("")

    def clear(self, key: str) -> None:
        """Another quarter: nobody has come along yet."""
        self.key = key
        self.steam.clear()
        self.cards.clear()
        self.rings: list = []                        # on the water: [seconds (below 0: still to come), x, z, how bright]
        self.drops: list = []                        # and what makes them: [seconds, x, z]
        self.owed = 1.0                              # seconds until the next drop that nobody hears
        self.train: list | None = None               # [seconds, the side it comes from]
        self.buzz: list | None = None                # [seconds, which piece of scrap]
        self.vent: list | None = None                # [seconds, x]
        self.tins = {s: [s * 7.0, s * 7.0, 9.0] for s in (-1, 1)}         # one on each side: [from, to, seconds it has rolled]
        self.cat: dict | None = None
        self.bowl: list | None = None                # [seconds, side, how each pin falls]
        self.coins: list = []                        # [seconds, x, z, the way it leans]

    # ------------------------------------------------------------------ whoever is heard is seen
    def heard(self, what: str, pan: float) -> None:
        """Something was heard, on the left (-1) or the right (1): here it is."""
        rng, side = self.rng, -1 if pan < 0 else 1
        if what == "ne_drip":
            x, z = side * rng.uniform(4.0, 13.0), rng.uniform(-5.0, 5.0)
            self.drops.append([0.0, x, z])
            self.rings += [[-late, x, z, k] for late, k in ((0.0, 1.0), (0.24, 0.6), (0.5, 0.35))]
        elif what == "ne_buzz":
            self.buzz = [0.0, 0 if side < 0 else 1]
        elif what == "ne_train":
            self.train = [0.0, side]
        elif what == "ne_steam":
            self.vent = [0.0, side * rng.uniform(9.8, 10.6)]
        elif what == "ne_can":
            a, b, t = self.tins[side]
            at = b if t > 1.7 else a
            self.tins[side] = [at, side * (rng.uniform(6.8, 7.6) if abs(at) > 8.6 else rng.uniform(9.4, 10.6)), 0.0]
        elif what == "ne_cat" and self.cat is None:
            self.cat = dict(side=side, x=side * EDGE, stop=side * rng.uniform(8.6, 11.0), rest=LOOKS, fast=WALK, beat=0.0, turned=0.0)
        elif what == "ne_ball" and (self.bowl is None or self.bowl[0] > ROLL + DOWN + 1.5):
            self.bowl = [0.0, side, rng.uniform(-1.0, 1.0, (10, 3))]
        elif what == "ne_coin":
            self.coins = [*self.coins[-5:], [0.0, side * rng.uniform(6.8, 10.5), LANE + rng.uniform(-0.25, 0.25), rng.uniform(0, math.tau)]]
        elif what == "ne_cards":
            n = round(16 * self.density)
            if n:
                x = side * (EDGE - rng.uniform(0.0, 5.0, n))
                at = np.stack([x, FLOOR + rng.uniform(0.06, 0.7, n), LANE - rng.uniform(-0.2, 2.6, n)], axis=1)
                speed = np.stack([-side * rng.uniform(4.0, 7.5, n), rng.uniform(-0.1, 0.25, n), rng.uniform(-0.6, 0.15, n)], axis=1)
                tint = np.array([(*lin(SUITS[i % 3]), 1.0) for i in range(n)], F32)
                self.cards.spawn(at, speed, rng.uniform(1.8, 2.7, n), rng.uniform(0.85, 1.1, n), tint, floor=FLOOR + 0.05)

    def fright(self) -> None:
        """A bang: the cat makes off."""
        if self.cat is not None:
            self.cat["rest"], self.cat["fast"] = 0.0, RUN

    @property
    def bad(self) -> tuple:
        """The piece of scrap that has current just now, and how much of it."""
        if self.buzz is None:
            return -1, 0.0
        t, which = self.buzz
        on = math.sin(t * 31.0) + math.sin(t * 19.0 + 1.0) > (0.3 if not 0.75 < t < 1.2 else -0.9)
        return which, (0.55 if on else 0.05)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, key: str, calm: bool = False) -> None:
        if key != self.key:
            self.clear(key)
        if calm:                                     # what lies about lies still, and nobody comes
            self.steam.clear()
            self.cards.clear()
            self.rings, self.drops, self.coins = [], [], []
            self.train = self.buzz = self.vent = self.cat = self.bowl = None
            for tin in self.tins.values():
                tin[2] = 9.0
            return
        rng = self.rng
        self.t += dt
        if key in ("motel", "lanes") and self.density > 0:           # it has only just stopped raining
            self.owed -= dt * self.density
            if self.owed <= 0.0:
                self.owed = float(rng.uniform(0.35, 1.6))
                self.rings.append([0.0, rng.uniform(-13.5, 13.5), rng.uniform(-6.5, 6.0), rng.uniform(0.25, 0.55)])
        for things, life in ((self.rings, 1.2), (self.drops, 0.1)):
            for it in things:
                it[0] += dt
            things[:] = [it for it in things if it[0] < life]
        for name, life in (("train", (2 * EDGE + WINDOWS * 2.2) / TRAIN), ("buzz", BUZZ), ("vent", 1.5)):
            it = getattr(self, name)
            if it is not None:
                it[0] += dt
                if it[0] > life:
                    setattr(self, name, None)
        if self.vent is not None and rng.random() < 34.0 * self.density * dt:
            self.steam.spawn((self.vent[1] + rng.normal(0, 0.05), FLOOR + 0.1, LANE), (rng.normal(0.7, 0.5), rng.uniform(0.6, 1.5), rng.normal(-0.35, 0.35)), rng.uniform(0.9, 1.9),
                             rng.uniform(0.5, 1.0), (*lin((190, 214, 220), 0.075), 1.0), grow=2.0)
        self.steam.update(dt)
        self.cards.update(dt)
        self.turn += self.spin * dt
        for tin in self.tins.values():
            tin[2] += dt
        for coin in self.coins:
            coin[0] += dt
        if self.bowl is not None:
            self.bowl[0] += dt
        if self.cat is not None:
            self._go(dt)

    def _go(self, dt: float) -> None:
        c = self.cat
        way = -c["side"]                             # towards the sign, and behind it
        if c["rest"] > 0.0 and (c["x"] - c["stop"]) * way >= 0.0:
            c["rest"] -= dt
            c["turned"] = min(1.0, c["turned"] + dt * 5.0)
            return
        c["turned"] = max(0.0, c["turned"] - dt * 6.0)
        c["x"] += way * c["fast"] * dt
        c["beat"] += c["fast"] * dt * 7.5
        if c["x"] * c["side"] < SIGN - 2.0:
            self.cat = None

    # ------------------------------------------------------------------ the picture
    def tin(self, side: int) -> tuple:
        """Where a tin is, and how far it has rolled (radians)."""
        a, b, t = self.tins[side]
        k = 1.0 - (1.0 - min(1.0, t / 1.7)) ** 2
        return a + (b - a) * k, -(b - a) * k / 0.112

    def pins(self) -> list:
        """The ten pins as matrices, and the ball's place and roll (or None)."""
        t, side, how = self.bowl or (0.0, 1, np.zeros((10, 3)))
        out = []
        for i, (row, across) in enumerate(PINS):
            x, z, lean, way = side * (8.1 - row), LANE + across, 0.0, 0.0
            hit = t - ROLL - 0.12 * row / 0.3
            if self.bowl is not None and hit > 0.0:
                fall = min(1.0, hit / (0.35 + 0.1 * abs(how[i, 2])))
                up = min(1.0, max(0.0, (t - ROLL - DOWN - 0.12 * i) / 0.4))      # somebody sets them up again
                k = (1.0 - (1.0 - fall) ** 2) * (1.0 - up)
                x, z = x - side * k * (0.35 + 0.5 * abs(how[i, 0])), z + k * 0.45 * how[i, 1]
                lean, way = k * math.pi / 2 * 0.97, how[i, 1] * 1.1 + (math.pi if side > 0 else 0.0)
            out.append(m3.translate(x, FLOOR + 0.09 * math.sin(lean), z) @ m3.rotate_y(-way) @ m3.rotate_z(-lean))
        ball = None
        if self.bowl is not None and t < ROLL + 1.6:
            far = EDGE - (EDGE - 8.1) * t / ROLL if t < ROLL else 8.1 - 3.4 * (t - ROLL)
            ball = side * far, -side * (EDGE - far) / 0.24
        return out, ball

    def coin(self, c) -> np.ndarray:
        """A coin turns on its edge, lower and lower, and lies down."""
        t, x, z, way = c
        k = min(1.0, t / 1.55)
        lean = (1.0 - k) ** 0.6 * 1.25
        turn = way + 14.0 * t + 16.0 * k * k * t
        high = max(0.0, 0.5 - 5.0 * t * t)
        return m3.translate(x, FLOOR + 0.02 + 0.165 * math.sin(lean) + high, z) @ m3.rotate_y(turn if k < 1.0 else way) @ m3.rotate_z(lean)

    def draw(self, r, folk: Folk, bits, ground, look, power: float = 1.0) -> None:
        """Everybody, by the light there is. ``power``: how much of its current the yard has."""
        for age, x, z, bright in self.rings:
            if age >= 0.0:
                k = age / 1.2
                at = m3.translate(x, FLOOR + 0.014, z) @ m3.rotate_x(-math.pi / 2) @ m3.scale(0.06 + 0.85 * k ** 0.7)
                r.draw(bits.line, bits.glow, at, tint=(*(lin(look.lamp, 0.35) + lin(look.net[0], 1.1)) * bright * (1.0 - k) ** 1.5, 1.0))
        if self.train is not None:
            t, side = self.train
            x = side * (EDGE + 3.0 - TRAIN * t + 2.2 * np.arange(WINDOWS))
            k = np.clip(x * side / 5.0, 0.0, 1.0) * np.clip((EDGE + 4.0 - x * side) / 3.0, 0.0, 1.0)      # only on the side it is heard on
            for z, strong in ((-10.6, 5.0), (-9.0, 2.2)):
                ground.add(np.stack([x, np.full(WINDOWS, FLOOR + 0.8), np.full(WINDOWS, z)], 1), lin((255, 204, 132), strong)[None] * k[:, None], 2.0)
        p, i = self.steam, self.steam.alive
        if len(i):
            m = np.zeros((len(i), 4, 4), F32)
            m[:, 0, 0] = m[:, 2, 2] = p.scale[i]
            m[:, 1, 1] = m[:, 3, 3] = 1.0
            m[:, :3, 3] = p.pos[i]
            tint = p.color[i].copy()
            k = p.fade(i)
            tint[:, :3] *= (np.minimum(1.0, (1.0 - k) * 5.0) * k ** 1.3)[:, None] * (0.3 + 0.7 * power)
            r.draw_instanced(bits.puff, bits.glow, m, tint)
        p, i = self.cards, self.cards.alive
        if len(i):
            m = tumble(p.pos[i], self.turn[i])
            m[:, :3, :3] *= (p.scale[i] * np.minimum(1.0, p.fade(i) * 5.0))[:, None, None]
            r.draw_instanced(folk.card, folk.pasteboard, m.astype(F32), p.color[i])
        if self.key == "diner":
            for side in (-1, 1):
                x, turn = self.tin(side)
                m = m3.translate(x, FLOOR + 0.112, LANE + 0.1) @ m3.rotate_y(0.16 * side) @ m3.rotate_z(turn) @ m3.rotate_x(math.pi / 2)
                r.draw(folk.tin, folk.steel, m)
                r.draw(folk.label, folk.paper, m)
        if self.key == "lanes":
            at, ball = self.pins()
            m = np.stack(at).astype(F32)
            r.draw_instanced(folk.pin, folk.white, m)
            r.draw_instanced(folk.neck, folk.red, m)
            if ball is not None:
                b = m3.translate(ball[0], FLOOR + 0.24, LANE) @ m3.rotate_z(ball[1])
                r.draw(folk.ball, folk.marbled, b)
                r.draw(folk.holes, folk.black, b)
        for c in self.coins:
            r.draw(folk.coin, folk.gold, self.coin(c))
        if self.cat is not None:
            self._cat(r, folk)
        self._moths(r, folk, power)

    def _cat(self, r, folk: Folk) -> None:
        c = self.cat
        beat, turned, run = c["beat"], c["turned"], c["fast"] > WALK
        stride = 0.0 if turned > 0.0 else 0.75 if run else 0.5
        at = m3.translate(c["x"], FLOOR - 0.02 + 0.012 * math.sin(beat * 2), LANE + 0.12) @ m3.rotate_y(0.0 if c["side"] < 0 else math.pi) @ m3.scale(1.35)
        r.draw(folk.cat, folk.fur, at)
        for k, (x, z) in enumerate(((0.17, -0.05), (0.17, 0.05), (-0.20, -0.055), (-0.20, 0.055))):
            swing = stride * math.sin(beat + (0.0 if k in (0, 3) else math.pi))
            r.draw(folk.leg, folk.fur, at @ m3.translate(x, 0.27, z) @ m3.rotate_z(swing))
        look = turned * turned * (3 - 2 * turned)
        way = (-1.35 if c["side"] < 0 else 1.35) * look                          # over its shoulder, at you
        head = at @ m3.translate(0.32, 0.40, 0.0) @ m3.rotate_y(way) @ m3.rotate_z(0.55 * look)
        r.draw(folk.head, folk.fur, head)
        if look > 0.4:
            r.draw(folk.eyes, folk.shine, head)
        r.draw(folk.tail, folk.fur, at @ m3.translate(-0.28, 0.33, 0.0) @ m3.rotate_y(0.5 * math.sin(self.t * 2.3)) @ m3.rotate_z(0.35 if run else 0.0))

    def _moths(self, r, folk: Folk, power: float) -> None:
        n = round(MOTHS * min(1.0, self.density))
        if self.t <= 0.0 or not n or power < 0.05:
            return
        t, rows = self.t, []
        for lamp in (0, 1):
            home = np.array(LAMPS[lamp])
            for q in self.phase[lamp * MOTHS:lamp * MOTHS + n]:
                a = t * (2.1 + 0.4 * math.sin(q[2])) + q[0]
                far = 0.42 + 0.20 * math.sin(t * 1.7 + q[1])
                p = home + (math.cos(a) * far, 0.35 + 0.18 * math.sin(t * 3.1 + q[2]), math.sin(a * 1.3 + q[1]) * far)
                flap = 0.35 + 0.65 * abs(math.sin(t * 21.0 + q[0]))
                rows.append(m3.translate(*p) @ m3.rotate_y(-a - math.pi / 2) @ m3.scale(flap, 1.0, 1.0))
        r.draw_instanced(folk.moth, folk.dust, np.stack(rows).astype(F32))

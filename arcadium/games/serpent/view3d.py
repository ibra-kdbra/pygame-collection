"""Serpent in the engine window: which house, who is in it, and where everything is between two steps of the rules.

The rules know cells. ``Sight`` knows what is seen between them: a serpent on its way, a fruit that falls down and is snapped up, pots that
come up and sink. ``compose`` puts one moment into the renderer, ``Kit`` has what is kept from game to game, and ``GlassView`` is what the
game itself deals with. Nothing here changes anything about the rules.
"""

from __future__ import annotations

import functools
import math
import random
import time

import numpy as np

from ...engine import textures
from ...engine.ahead import Ahead
from ...engine.frame import DEFAULT_POST
from ...engine.groundlight import GroundLight
from ...engine.renderer3d import PointLight, Renderer3D
from ...shell.kit import Icons
from . import art3d, effects3d, fruit3d, houses3d, life3d, serpent3d
from . import game as rules
from .hud3d import Hud, small_pictures
from .layouts import COLS, ROWS

KEPT = 2                                             # houses that are kept when another mode is chosen
FALL, HIGH = 0.30, 0.95                              # seconds that a fruit falls, and from how high
LUNGE, SHUT = 0.20, 0.10                             # how far its head darts ahead for a fruit, in cells, and seconds until its mouth is shut again
RUN, SHINE = 0.60, 26.0                              # the least seconds that light takes to run along it, and how many cells a second it comes
SNAP = 0.07                                          # and until it is in the serpent's mouth
SINK = 0.34                                          # seconds that a pot sinks,
RISEN, SET = 0.50, 0.12                              # how far a new one comes up while it is only a warning (only its plant), and seconds for the rest
NOSE = serpent3d.SKULL[-1][0] * serpent3d.BIG         # how far ahead of its middle its head ends, in cells,
FREE = {"wall": 0.5, "pot": 0.4, "body": 0.61}        # and how far away from the middle of its cell the thing in its way begins
SWING = 0.15                                         # seconds that it takes to turn round before its first step
COME, FAR = 1.15, COLS // 2 + 5                      # and to come out from under the leaves, from so many cells away
BUMP = 0.42                                          # seconds from the blow until the first leaf
ROW = 0.035                                          # and from cell to cell, at most
BIG = 1.12                                           # fruit is a little bigger than it is made
SWALLOWED = 0.34                                     # how much thicker it is where a fruit is on its way
DUST = {"palm": (178, 156, 122), "lily": (200, 250, 246), "night": (176, 190, 240)}            # what rises from the floor of each house
AREA = (-8.0, -6.0, 16.0, 12.0)                      # the floor that shining things light


def ease(k: float) -> float:
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


# ---------------------------------------------------------------------------- what is on the graphics card
class Place:
    """A house with its serpent and its fruit. Made on any thread."""

    def __init__(self, ctx, key: str):
        self.key, self.look = key, art3d.LOOKS[key]
        art3d.surroundings(key)                      # (what polished things show of it: painted here, and kept for ``environment``)
        self.house = houses3d.House(ctx, key)
        self.serpent, self.fruit = serpent3d.Serpent(ctx, self.look.coat), fruit3d.Fruit(ctx, self.house.green)
        self.guests = life3d.Guests(ctx, key)
        self.kept = [*self.house.kept, *self.serpent.kept, *self.fruit.kept, *self.guests.kept]

    def release(self) -> None:
        for thing in (self.house, self.serpent, self.fruit, self.guests):
            thing.release()


class Kit:
    """What every game shares for as long as the window is open."""

    def __init__(self, host):
        self.ctx = ctx = host.ctx
        self.maker = Ahead(threaded=not host.headless)
        self.r = r = Renderer3D(ctx, (1280, 720), shadow_size=2048, cascades=1)
        r.ssao_radius, r.ssao_strength, r.shadow_softness = 0.12, 1.2, 1.2
        self.ground = GroundLight(ctx, AREA, (512, 384))
        self.ground.wrap = 0.6
        self.bits = effects3d.Bits(ctx)
        self.icons = Icons(ctx)
        self.pictures = textures.from_surface(ctx, small_pictures())                          # of everything that is eaten, for the interface
        self.houses: list[str] = []                  # those asked for, the last ones first
        self._air: dict = {}                         # a house's light: small, and kept for good
        self._sent: set = set()                      # what is on the graphics card already

    def want(self, key: str) -> None:
        """This house will be needed. Of the others, those that have not been used for longest are given up."""
        self.houses = [key, *(k for k in self.houses if k != key)]
        self.houses = self.houses[:KEPT] + [old for old in self.houses[KEPT:] if not self._give_up(old)]
        self.maker.ask(key, lambda: Place(self.ctx, key))

    def _give_up(self, key: str, wait: bool = False) -> bool:
        """Let go of a house. One that is being made at this moment can't be stopped: False, and it stays until the next time."""
        m = self.maker
        if not wait and m.has(key) and not m.ready(key) and not m.cancel(key):
            return False
        made = m.drop(key)
        if made is not None:
            made.release()
        self._sent.discard(key)
        return True

    def place(self, key: str) -> Place:
        return self.maker.get(key)

    def air(self, key: str):
        if key not in self._air:
            self._air[key] = art3d.environment(self.ctx, key)
        return self._air[key]

    def get_ready(self, key: str, seconds: float) -> bool:
        """True once everything in this house is on the graphics card; until then, send about ``seconds``' worth of it."""
        if key in self._sent:
            return True
        if not self.maker.ready(key):
            return False
        threaded = self.maker.threaded
        end = time.perf_counter() + seconds if threaded else math.inf
        for piece in [*self.place(key).kept, *self.bits.kept]:
            while not piece.uploaded:
                if threaded and hasattr(piece, "upload_part"):
                    piece.upload_part()
                else:
                    piece.upload()
                if time.perf_counter() > end:
                    return False
        self.air(key)
        self._sent.add(key)
        return True

    def release(self) -> None:
        for key in self.houses:
            self.maker.cancel(key)
        for key in self.houses:
            self._give_up(key, wait=True)
        for thing in (self.maker, self.r, self.bits, self.ground, self.icons, self.pictures, *self._air.values()):
            thing.release()


# ---------------------------------------------------------------------------- what is seen between the rules' own cells
class Sight:
    """What there is to see of a game besides what the rules know. ``event`` hears of moments, and ``step`` moves everything on."""

    def __init__(self, house: str, much: float = 1.0, seed: int | None = None):
        self.house, self.look = house, art3d.LOOKS[house]
        self.fx = effects3d.Effects(much, seed)
        self.dice = random.Random(seed)              # (its own, for which fruit it is: to the rules they are all the same)
        self.kinds: dict = {}                        # an item -> which of ``fruit3d``'s it is
        self.put: dict = {}                          # and where it is, with how old it was when it came there
        self.falling: set = set()                    # those that are still in the air
        self.last_kind = ""
        self.snapped: list = []                      # [kind, x, z, how big it was, seconds since]: on its way into the mouth
        self.gone: list = []                         # the same, for what nobody came for
        self.eaten: list[int] = []                   # at which steps something was swallowed
        self.sinking: list = []                      # [cells, how far they were up, seconds since]
        self.fresh, self.set_t = frozenset(), 9.0    # the last pots that came up, and seconds since they are walls
        self.slow = 0.0                              # how slow everything is, eased
        self.hold = 0.0                              # how far its head stays back, in cells, because there is something in its way
        self.bump = None                             # what it ran into
        self.dead, self.held = 0.0, 0.0              # seconds since, and how far its head stayed back then
        self.shed = 0                                # how many of its cells have turned into leaves
        self.swing, self.swung = 0.0, SWING          # by how much it has to turn round before it sets off (radians), and seconds since
        self.face = 0.0                              # where its head looks, as the rules measure it
        self.come, self.rest = COME, 0.0             # seconds since it set out from under the leaves, and how many cells it still has to go
        self.gaze = [0.0, 0.0]
        self.mouth = (0.0, 0.1, 0.0)
        self.life = life3d.Life(house, seed)         # who else is there
        self.bite = 9.0                              # seconds since its last bite,
        self.reach = 0.0                             # how far its head is out for the next one (0-1),
        self.hiss = 9.0                              # seconds since it was close,
        self.rattle = 9.0                            # and since it shook the end of its tail
        self.lick, self.wait = 9.0, 0.8              # seconds since its tongue came out, and until it does so again
        self.gleams: list = []                       # light on its way along it: [seconds, linear colour]
        self.shock = 0.0                             # how much of the blow is still in the picture
        self.pulse = 0.0                             # and of a moment that is bright
        self.wake = 0.0                              # seconds until the next ring behind its head, in the water
        self.calm = False                            # nothing flies about for somebody who asked for less motion
        self.time = 0.0

    # ------------------------------------------------------------------ what lies there
    def kind(self, it) -> str:
        """Which fruit this is: never the same one twice in a row."""
        if it.kind != rules.APPLE:
            return it.kind
        if id(it) not in self.kinds:
            self.last_kind = self.kinds[id(it)] = self.dice.choice([k for k in self.look.fruit if k != self.last_kind])
        return self.kinds[id(it)]

    def _forget(self, it) -> None:
        """It isn't there any more, and the next one may get its number."""
        self.kinds.pop(id(it), None)
        self.put.pop(id(it), None)
        self.falling.discard(id(it))

    def age(self, it) -> float:
        """How long it has been lying where it is: a pot that comes up under it throws it somewhere else, where it falls down once more."""
        pos, born = self.put.get(id(it), (it.pos, 0.0))
        if pos != it.pos:
            self.put[id(it)] = it.pos, born = it.pos, it.age
        return it.age - born + self.dead

    def lies(self, it, calm: bool = False) -> tuple[float, float]:
        """(how high over its cell it is, how big): it falls down, bounces once, and what is not eaten in time gets smaller."""
        size, high, age = BIG, 0.0, self.age(it)
        if calm:
            size *= ease(age / 0.2)
        elif age < FALL:
            high, size = HIGH * (1.0 - (age / FALL) ** 2), BIG * min(1.0, 0.4 + age / FALL)
        elif age < FALL + 0.24:
            high = 0.05 * math.sin((age - FALL) / 0.24 * math.pi)
        if it.ttl is not None:
            left = it.ttl - it.age
            if left < 2.5 and not calm:              # soon it will be gone: it gets restless, but one can always see it
                size *= 1.0 - 0.13 * (0.5 + 0.5 * math.sin(self.time * 14.0))
            size *= 0.55 + 0.45 * ease(left / 0.6)
        return high, size

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        fx = self.fx
        if kind == "eat":
            it = kw["item"]
            x, z = art3d.at_cell(*it.pos)
            what = self.kind(it)
            self.snapped.append([what, x, z, self.lies(it)[1], 0.0])
            self.eaten.append(self.steps)
            self.bite = 0.0
            colour = fruit3d.LIGHT[what]
            much = 0.05 + 0.03 * max(1, kw.get("streak", 1)) + (0.12 if it.kind != rules.APPLE else 0.0)
            self.gleams.append([0.0, art3d.lin(colour, much)])
            del self.gleams[:-3]
            if self.calm:
                self._forget(it)
                return
            fx.splash(x, 0.10, z, (colour, colour, (255, 240, 220)), 34 if it.kind != rules.APPLE else 22)
            if it.kind != rules.APPLE:
                fx.ring(x, 0.05, z, colour, 0.75, 1.6)
            if self.house == "lily":
                fx.ring(x, houses3d.LEVEL + 0.004, z, (200, 255, 250), 0.5, 0.5)
            elif it.kind != rules.SLOW:
                fx.stain(x, z, colour, 0.44 if it.kind == rules.GOLD else 0.36)
            self._forget(it)
        elif kind == "gone":
            it = kw["item"]
            self.gone.append([self.kind(it), *art3d.at_cell(*it.pos), 0.55 * BIG, 0.0])
            self._forget(it)
        elif kind == "sink":
            self.sinking.append([frozenset(kw["cells"]), 1.0, 0.0])
        elif kind == "shift":
            new = kw["new"]
            self.fresh, self.set_t = frozenset(new), 0.0
            for c in new if not self.calm else ():
                x, z = art3d.at_cell(*c)
                fx.raise_dust(x, z, DUST[self.house], 2)
                fx.splash(x, 0.14, z, ((150, 104, 72), (188, 140, 100), (110, 76, 56)), 4, 0.6)           # (crumbs of soil)
        elif kind == "close":
            self.hiss = 0.0
        elif kind == "faster":
            self.rattle = 0.0
        elif kind == "awake":
            self.pulse = 1.0
        elif kind == "start":
            (ax, ay), (bx, by) = kw["was"], self.dir
            self.swing, self.swung = math.atan2(ax * by - ay * bx, ax * bx + ay * by), 0.0
        elif kind == "bump":
            self.bump, self.dead, self.shed, self.held = kw["hit"], 0.0, 0, self.hold
            self.shock, self.reach = 1.0, 0.0
            self.life.scare()
            if not self.calm:
                fx.raise_dust(self.mouth[0], self.mouth[2], DUST[self.house], 9)

    steps, dir = 0, (1, 0)                           # how far it has come, and where to: what moments need to know before the next ``step``

    def step(self, g, dt: float, calm: bool = False) -> None:
        self.time += dt
        self.calm = calm
        self.fx.update(dt)
        self.steps, self.dir = g.steps, g.dir
        self.swung += dt
        self.come += dt
        # somebody who is in a hurry doesn't have to wait: it is there at once
        self.rest = self.rest * math.exp(-20.0 * dt) if g.started else FAR * max(0.0, 1.0 - self.come / COME) ** 2.4
        if self.rest < 0.02:
            self.rest = 0.0
        self.bite, self.hiss, self.rattle, self.lick = self.bite + dt, self.hiss + dt, self.rattle + dt, self.lick + dt
        self.shock, self.pulse = self.shock * math.exp(-1.9 * dt), self.pulse * math.exp(-3.5 * dt)
        for one in self.gleams:
            one[0] += dt
        long = max(RUN, len(g.body) / SHINE)
        self.gleams = [one for one in self.gleams if one[0] < long]
        self.slow += ((1.0 if g.slow_t > 0 else 0.0) - self.slow) * (1.0 - math.exp(-6.0 * dt))
        for some, long in ((self.snapped, SNAP), (self.gone, 0.25)):
            for one in some:
                one[4] += dt
            some[:] = [one for one in some if one[4] < long]
        self.set_t += dt
        for one in self.sinking:
            one[2] += dt
        self.sinking = [one for one in self.sinking if one[2] < SINK]
        self._around(g, dt * (1.0 - 0.45 * self.slow), calm)
        alive = {id(it) for it in g.items}
        self.kinds = {k: v for k, v in self.kinds.items() if k in alive}
        self.put = {id(it): self.put.get(id(it), (it.pos, 0.0)) for it in g.items}
        self.eaten = [n for n in self.eaten if g.steps - n < len(g.body) + 1]
        # it looks at what is nearest
        look = (0.0, 0.0)
        if g.items and not g.dying:
            hx, hy = g.body[0]
            dx, dy = min(((it.pos[0] - hx, it.pos[1] - hy) for it in g.items), key=lambda d: d[0] ** 2 + d[1] ** 2)
            far, a = math.hypot(dx, dy) or 1.0, g.head_angle
            look = (-math.sin(a) * dx + math.cos(a) * dy) / far, (math.cos(a) * dx + math.sin(a) * dy) / far
        k = 1.0 - math.exp(-9.0 * dt)
        self.gaze = [v + (w - v) * k for v, w in zip(self.gaze, look, strict=True)]
        if not g.dying:                              # there is no place for its head where something is: it waits before it, for as long as the rules let it turn
            hit = g.ahead()[1] if g.started else ""
            self.hold = max(self.hold * math.exp(-11.0 * dt), self.progress(g) + NOSE - 1.0 - FREE[hit] if hit else 0.0)
            cell = g.ahead()[0] if g.started else None
            near = ease((self.progress(g) - 0.15) / 0.75) if not calm and g.steps and any(i.pos == cell for i in g.items) else 0.0
            self.reach = max(near, self.reach - dt / SHUT)
            self.face = g.head_angle
        if g.dying and self.bump is not None:        # (it still turns towards what it has run into)
            to = math.atan2(g.dir[1], g.dir[0])
            self.face += ((to - self.face + math.pi) % math.tau - math.pi) * min(1.0, dt * 22)
            self.dead += dt
            due = min(len(g.body), int(max(0.0, self.dead - BUMP) / self.pace(g)) + 1) if self.dead > BUMP else 0
            while self.shed < due:
                if not calm:
                    self.fx.scatter(*art3d.at_cell(*g.body[self.shed]), self.look.coat, 12 if len(g.body) < 40 else 7)
                self.shed += 1

    @staticmethod
    def pace(g) -> float:
        """Seconds from cell to cell as it turns into leaves: a long one is done before the results come, too."""
        return min(ROW, 1.45 / max(1, len(g.body)))

    def _around(self, g, dt: float, calm: bool) -> None:
        """What goes on beside the floor, and what something that falls down or swims does to it."""
        fx = self.fx
        for what, x, z in self.life.step(dt, calm):
            if what in ("fish", "splash"):
                fx.ring(x, houses3d.LEVEL + 0.004, z, (190, 235, 255), 0.55, 0.55)
                fx.splash(x, 0.02, z, ((170, 215, 235), (220, 245, 255)), 9, 0.8)
            elif what == "plink":
                fx.ring(x, houses3d.LEVEL + 0.004, z, (190, 235, 255), 0.42, 0.45)
            elif what == "drop":
                fx.splash(x, 0.30, z, ((190, 220, 235),), 5, 0.45)
        if calm:
            return
        for it in g.items:                           # a fruit has come down
            age = self.age(it)
            if age < FALL:
                self.falling.add(id(it))
            elif id(it) in self.falling:
                self.falling.discard(id(it))
                x, z = art3d.at_cell(*it.pos)
                if self.house == "lily":
                    fx.ring(x, houses3d.LEVEL + 0.004, z, (200, 255, 250), 0.55, 0.6)
                    fx.splash(x, 0.02, z, ((200, 255, 250), (150, 230, 235)), 8, 0.7)
                else:
                    fx.raise_dust(x, z, DUST[self.house], 4)
        if self.house == "lily" and g.started and not g.dying:
            self.wake -= dt
            if self.wake <= 0.0:
                self.wake = 0.11
                fx.ring(self.mouth[0], houses3d.LEVEL + 0.003, self.mouth[2], (190, 250, 246), 0.30, 0.16)
        self.wait -= dt
        if self.wait <= 0.0:                         # it tastes the air, and more often the closer it gets
            close = min((abs(i.pos[0] - g.body[0][0]) + abs(i.pos[1] - g.body[0][1]) for i in g.items), default=99) < 7
            self.lick, self.wait = 0.0, self.dice.uniform(0.7, 1.3) if close else self.dice.uniform(1.4, 2.8)

    # ------------------------------------------------------------------ the serpent
    @staticmethod
    def progress(g) -> float:
        """How much of the way to its next cell is done. (Until its first step it stays where it is.)"""
        return min(1.0, max(0.0, g.acc / max(1e-6, g.interval()))) if g.steps else 1.0

    def recoil(self, calm: bool) -> float:
        """How far its head is from where it was heading, after it ran into something: right into it, and back."""
        touch, t = NOSE - FREE[self.bump], self.dead
        if calm:
            return touch
        if t < 0.07:
            return self.held + (touch - 0.12 - self.held) * math.sin(t / 0.07 * math.pi / 2)
        return touch + 0.06 - 0.18 * math.exp(-(t - 0.07) * 14.0)

    def pose(self, g, serpent: serpent3d.Serpent, calm: bool = False) -> bool:
        """Lay the serpent down as it lies now. False if there is nothing left of it."""
        wet = art3d.dive if self.house == "lily" else None
        turn = math.pi / 2 - self.face
        if g.dying:
            cells, _b, end = serpent3d.lying(g.body, g.left, 1.0, g.goes)
            begin, tongue = 0.0, 0.0
            if self.bump is not None:                # it goes on until it feels it, and recoils
                cells = np.concatenate([[cells[0] + g.dir], cells])
                back = self.recoil(calm)
                begin, end = 1.0 + back, end + 1.0 + back
            front = 0.0 if calm else max(0.0, self.dead - BUMP) / self.pace(g)
            if front >= end - begin - 0.8:
                return False
            hurt = 0.0 if calm else math.exp(-5.0 * self.dead)
            serpent.pose(cells, begin, end, g.steps + (self.bump is not None), turn, self.lumps(g, 1.0), tongue, (0.0, 0.0), wet, front, gape=0.45 * hurt, shut=1.0 if self.dead > 0.05 else 0.0)
            return True
        k = self.progress(g)
        cells, begin, end = serpent3d.lying(g.body, g.left, k, g.goes)
        if self.swung < SWING and not calm:          # it turns round where it stands
            a = -self.swing * (1.0 - ease(self.swung / SWING))
            pivot = np.array((COLS // 2, ROWS // 2), np.float64)
            cells = pivot + (cells - pivot) @ np.array(((math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))))
        begin, end, steps = begin + self.hold, end + self.hold, g.steps
        if self.rest > 0.0:                          # it isn't quite there yet: its way is longer, and it lies further back
            back = cells[-1] - cells[-2]
            cells = np.concatenate([cells, cells[-1] + back * np.arange(1, math.ceil(self.rest) + 3)[:, None]])
            begin, end, wet = begin + self.rest, end + self.rest, wet or art3d.climb
        if self.reach > 0.0:                         # its head darts ahead, and the rest of it comes after
            cells, begin, end, steps = np.concatenate([[cells[0] + g.dir], cells]), begin + 1.0 - LUNGE * self.reach, end + 1.0, steps + 1
        out = flick = 0.0
        if self.lick < 0.55:                         # twice, and up and down
            out, flick = math.sin(self.lick / 0.55 * math.tau) ** 2, 0.35 * math.sin(self.lick * 38.0)
        if self.hiss < 0.45:
            out = max(out, math.sin(self.hiss / 0.45 * math.pi))
        gape, nod = self.reach, -0.10 * self.reach
        if self.bite < 0.5:                          # it bites, chews once more, and swallows
            b = self.bite
            gape = max(gape, 0.30 * math.exp(-(((b - 0.20) / 0.055) ** 2)))
            nod += 0.16 * math.exp(-(((b - 0.06) / 0.05) ** 2)) - 0.14 * math.exp(-(((b - 0.33) / 0.08) ** 2))
        if self.hiss < 0.45:
            gape, nod = max(gape, 0.38 * math.sin(self.hiss / 0.45 * math.pi)), nod - 0.12 * math.sin(self.hiss / 0.45 * math.pi)
        if calm:
            out = flick = gape = nod = 0.0
        long = max(RUN, len(g.body) / SHINE)
        gleams = [(serpent3d.BEHIND + t * (len(g.body) + 1.0) / long, tuple(c * (1.0 - t / long) ** 0.7 for c in colour)) for t, colour in self.gleams if not calm]
        shake = (0.16 * math.sin(min(1.0, self.rattle / 0.5) * math.pi), self.rattle * 150.0) if self.rattle < 0.5 and not calm else (0.0, 0.0)
        serpent.pose(cells, begin, end, steps, turn, self.lumps(g, k), 0.0 if self.snapped or self.reach > 0.3 else out, tuple(self.gaze), wet, twice=not self.rest, gape=gape, nod=nod, shut=1.0 if g.blink_t < 0 else 0.0, flick=flick, rattle=shake, gleams=gleams)
        at = serpent.heads[0]
        self.mouth = tuple(float(v) for v in (at @ np.array((0.0, serpent3d.MOUTH * art3d.CELL, 0.64 * art3d.CELL, 1.0)))[:3])
        return True

    def over_after(self, g) -> float:
        """How many seconds after the blow there is nothing more to see of it."""
        return max(1.0, BUMP + len(g.body) * self.pace(g))

    def lumps(self, g, k: float) -> list:
        return [(g.steps + k - n, SWALLOWED * ease((g.steps + k - n) / 1.2)) for n in self.eaten]


# ---------------------------------------------------------------------------- the picture
def pots(g, sight: Sight) -> list:
    """(cells, how far they are up) for all pots that are to be seen."""
    fresh = g.obstacles & sight.fresh if sight.set_t < SET else frozenset()
    out = [(g.obstacles - fresh, 1.0), (fresh, RISEN + (1.0 - RISEN) * ease(sight.set_t / SET))]
    left = sight.fresh - g.obstacles if sight.set_t < SINK else frozenset()                   # those that would have come up right before its nose
    out.append((left, RISEN * (1.0 - ease(sight.set_t / SINK))))
    coming, rise = frozenset(), 0.0
    if g.incoming:
        coming, rise = g.incoming - g.obstacles, RISEN * ease((1.0 - max(0.0, g.incoming_t) / rules.WARN_TIME) * 1.15)
    for cells, up, t in sight.sinking:
        sink = up * (1.0 - ease(t / SINK))
        out += [(cells - g.obstacles - coming, sink), (cells & coming, max(sink, rise))]      # (the next one may come up where one goes down)
        coming -= cells
    out.append((coming, rise))
    return [(cells, up) for cells, up in out if cells and up > 0.01]


@functools.lru_cache(maxsize=64)
def _linear(colour: tuple) -> tuple:
    return art3d.lin(colour)


def compose(r, place: Place, env, ground: GroundLight, bits, g, sight: Sight, cam, clock: float, calm: bool = False) -> None:
    """One moment of a game, as the renderer is to draw it."""
    house, look, key = place.house, place.look, place.key
    wet, dark = key == "lily", key == "night"
    r.reflection_plane, r.beams, r.dust = houses3d.LEVEL if wet else 0.0, look.beams * art3d.nearness(cam) ** 2, 0.0
    r.wind = (0.0, 0.0) if calm else (0.6 * math.sin(clock * 0.7), 0.4 * math.cos(clock * 0.5))
    r.back_light = ((0.5, 0.45, -0.75), art3d.lin((120, 150, 255), 0.7)) if dark else None
    shine, lie = [], []                              # what lights the floor: (x, y, z, colour, how much), and what lies on it
    for it in g.items:
        x, z = art3d.at_cell(*it.pos)
        kind, (high, size) = sight.kind(it), sight.lies(it, calm)
        if wet:
            high += -0.02 + (0.0 if calm else 0.007 * math.sin(clock * 2.1 + it.pos[0]))
        lie.append((kind, x, z, 0.0 if it.kind == rules.SLOW else 0.6 if calm else clock * 1.1 if it.kind == rules.GOLD else 0.4 + it.pos[0], size, high))
        shine.append((x, 0.16 + high, z, fruit3d.LIGHT[kind], (0.16 if it.kind == rules.APPLE else 0.24) * min(1.0, sight.age(it) / FALL)))
    for kind, x, z, size, t in sight.snapped:        # it is pulled into the mouth
        k = ease(t / SNAP)
        mx, my, mz = sight.mouth
        lie.append((kind, x + (mx - x) * k, z + (mz - z) * k, 0.4, size * (1.0 - 0.80 * k), my * 0.5 * k))
    for kind, x, z, size, t in sight.gone:
        lie.append((kind, x, z, 0.4, size * (1.0 - ease(t / 0.25)), 0.0))
    lamps = [PointLight(p, (90, 255, 240), 0.55, 1.3, soft=0.25, seen=True) for p in house.under]
    if dark:
        lamps += [PointLight((x, y + 0.26, z + 0.16), colour, 0.5, 0.9, soft=0.1, seen=True) for x, y, z, colour, _m in shine]
    r.begin(cam, env, lights=lamps, time=clock)
    house.draw(r, clock)
    if house.pots is not None:
        shine += [(*spot, 0.13) for spot in house.lamps]
        for cells, up in pots(g, sight):
            shine += [(x, max(0.10, y), z, colour, 0.13 * up) for x, y, z, colour in house.pots.draw(r, cells, up)]
        if g.incoming:
            sight.fx.marks(r, bits, g.incoming - g.obstacles, 1.0 - g.incoming_t / rules.WARN_TIME, clock, calm)
    for one in lie:
        place.fruit.draw(r, *one)
    place.guests.draw(r, sight.life, cam)
    if sight.pose(g, place.serpent, calm):
        place.serpent.draw(r)
    sight.fx.draw(r, bits, cam)
    if dark:
        ground.begin()
        ground.add([one[:3] for one in shine], [[v * much for v in _linear(colour)] for *_at, colour, much in shine], 1.5)
        ground.render()
    r.ground = ground if dark else None


def post(look: art3d.Look, slow: float = 0.0, shock: float = 0.0, pulse: float = 0.0) -> dict:
    """How the picture is finished. ``slow``: when everything is slow it is cooler, and paler. ``shock``: after a blow the colours are gone for a
    moment. ``pulse``: and when everything wakes up again they are stronger."""
    out = {**DEFAULT_POST, **art3d.POST, **look.post}
    out["saturation"] *= 1.0 - 0.16 * slow
    out["tint"] = (1.0 - 0.17 * slow, 1.0 - 0.05 * slow, 1.0 + 0.04 * slow)
    out["vignette"] += 0.18 * slow + 0.22 * shock
    out["saturation"] *= 1.0 - 0.45 * shock + 0.18 * pulse
    out["exposure"] = out.get("exposure", 1.0) * (1.0 + 0.10 * pulse - 0.06 * shock)
    return out


class GlassView:
    """Draws one game, from the first step to the last."""

    swipe = rules.SWIPE * 1.5                        # (the interface is 1080 pixels high here, and not 720)

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("serpent.kit", lambda _ctx: Kit(host))
        self.r = self.kit.r
        self.ui_size = host.gfx.ui_size
        self.key = art3d.house_of(game.mode)
        self.kit.want(self.key)
        self.sight = Sight(self.key, game.app.settings["particles"])
        self.sight.calm = self.calm
        if not self.calm:
            self.sight.come, self.sight.rest = 0.0, float(FAR)
        self.last, self.clock = None, 0.0
        self.cam = art3d.camera(self.aspect)
        self.hud, self.show_hud = Hud(self, self.kit.icons, self.kit.pictures), True
        self.loaded = self.kit.get_ready(self.key, 0.0)         # False while the house is still being built: the game waits

    # ------------------------------------------------------------------ where things are
    @property
    def calm(self) -> bool:
        return self.game.reduced_motion

    @property
    def aspect(self) -> float:
        return self.ui_size[0] / self.ui_size[1]

    @property
    def look(self) -> art3d.Look:
        return art3d.LOOKS[self.key]

    def screen(self, col: float, row: float, high: float = 0.0) -> tuple[float, float]:
        """Where in the interface (UI pixels) a place on the floor is seen, in cells."""
        x, z = art3d.at_cell(col, row)
        u, v = art3d.on_screen(self.cam, self.aspect, x, high, z)
        return u * self.ui_size[0], v * self.ui_size[1]

    def floor(self, pos) -> tuple[float, float]:
        """And the other way round: which place on the floor a point of the interface shows, in cells. It may lie beyond the edge."""
        return art3d.on_floor(self.cam, self.aspect, pos[0] / self.ui_size[0], pos[1] / self.ui_size[1])

    # ------------------------------------------------------------------ moments
    def heard(self, name: str, pan: float) -> float:
        """Somebody of the house is about to be heard: from where they are."""
        return self.sight.life.heard(name, pan, self.calm)

    def event(self, kind: str, **kw) -> None:
        self.sight.steps, self.sight.dir = self.game.steps, self.game.dir
        self.hud.event(kind, **kw)                   # (first: which fruit it was is forgotten once it is eaten)
        self.sight.event(kind, **kw)

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last is None else max(0.0, min(0.1, g.time - self.last))
        self.last = g.time
        if not self.loaded:
            self.loaded = self.kit.get_ready(self.key, 0.012)
            if not self.loaded:
                self.cam = art3d.camera(self.aspect)
                self.hud.loading(gfx, dt)
                return
        calm = self.calm
        self.clock += 0.0 if calm else dt * (1.0 - 0.55 * self.sight.slow)
        self.sight.step(g, dt, calm)
        self.cam = art3d.camera(self.aspect, self.sway(), self.jolt())
        self.shoot(gfx)
        if self.show_hud:
            self.hud.draw(gfx, dt)

    def sway(self) -> tuple:
        """The camera is never quite still. The floor is, whatever the camera does."""
        return (0.0, 0.0) if self.calm else (0.10 * math.sin(self.clock * 0.21), 0.05 * math.sin(self.clock * 0.17))

    def jolt(self) -> tuple:
        """When it runs into something, the whole picture feels it."""
        sx, sy = self.game.shake.offset
        return (0.0, 0.0) if self.calm else (sx / 640.0, sy / 360.0)

    def shoot(self, gfx) -> None:
        kit, r = self.kit, self.r
        frame = gfx.frame(4)
        frame.post = post(self.look, self.sight.slow, 0.0 if self.calm else self.sight.shock, 0.0 if self.calm else self.sight.pulse)                              # the frame is everybody's: start from its own look
        r.shadow_near, r.shadow_distance = 5.0, max(30.0, math.dist(self.cam.position, (0, 0, 0)) + 8.0)
        compose(r, kit.place(self.key), kit.air(self.key), kit.ground, kit.bits, self.game, self.sight, self.cam, self.clock, self.calm)
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)

    def release(self) -> None:
        """The game is over and gone (the house stays for the next one)."""
        self.sight.fx.clear()

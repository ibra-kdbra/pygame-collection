"""Skyline Stack drawn by the engine: the tower, the slab that is carried in, what falls, and the climb.

The view only reads the game's state; the rules stay in ``game.py`` and ``rules.py`` and are the same in both windows.
Moments it should react to (a drop, a landing, the end) arrive through ``event``. The camera is the classic game's own, and
how high it is decides where in the climb the world is (``world3d``).

The camera never shakes or dips, since it is what you aim with: what has weight gives instead (``motion3d``), and the place
is busy by itself (``life3d``). With reduced motion all of that rests.

Nothing big is made while you play. ``Kit`` belongs to the window: a background thread paints the city while the game
waits for it, then the clouds and the Earth while the first floors go up, and they are sent to the GPU a few milliseconds
at a time. A floor takes under two milliseconds to make, and the one that is carried in next is made a frame after the drop.
"""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from ...engine import math3d as m3
from ...engine.ahead import Ahead
from ...engine.environment import EnvironmentBlend
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import Camera, Renderer3D
from . import art3d, floor_color, rules, world3d
from . import tower3d as t3
from .effects3d import Bits, Effects
from .hud3d import Hud, ease
from .life3d import Fauna, Life
from .motion3d import BANK, Sway, dying, lean, tipped, woken

SEEN = 14                       # floors of the tower that can be in the picture while you play
STILL = 1.0                     # seconds a floor has to have stood before it is joined to its neighbours
GROWS = 0.6                     # seconds a new bush takes to come up
LET_GO = 1.1                    # seconds the lifters are seen after they have let go
HOME_FOR = 2.1                  # seconds the climb takes to come back down to the city, when a run is over
DARK = 0.28                     # with reduced motion the picture goes dark in this long instead, and comes back
RINGS = 7                       # rings of light that run up a finished tower, one behind the other


class Kit:
    """What every game shares for as long as the window is open, made ahead of time."""

    def __init__(self, host):
        self.ctx = host.ctx
        self.ahead = Ahead(threaded=not host.headless)
        self.r = r = Renderer3D(host.ctx, (1280, 720), shadow_size=2048, cascades=3)
        r.ssao_radius, r.ssao_strength = 0.4, 1.3
        r.shadow_softness = 1.2
        self._envs: dict = {}
        self.ready = False                              # whether a game can begin
        self.whole = False                              # and whether nothing is left to make
        self.world = world3d.World(lambda: self.tower, self.ahead)
        self.ahead.ask("tower", lambda: art3d.Kit(self.ctx))
        self.ahead.ask("bits", lambda: Bits(self.ctx))
        self.ahead.ask("fauna", lambda: Fauna(self.ctx))
        self.world.ask("city", "clouds", "earth")

    @property
    def tower(self) -> art3d.Kit:
        return self.ahead.get("tower", lambda: art3d.Kit(self.ctx))

    @property
    def bits(self) -> Bits:
        return self.ahead.get("bits", lambda: Bits(self.ctx))

    @property
    def fauna(self) -> Fauna:
        return self.ahead.get("fauna", lambda: Fauna(self.ctx))

    def env(self, now: world3d.Air):
        """The light at one point of the climb."""
        a, b = (self._env(k.key) for k in (now.a, now.b))
        return a if now.t <= 0.0 else b if now.t >= 1.0 else EnvironmentBlend(a, b, now.t)

    def _env(self, key: str):
        if key not in self._envs:
            self._envs[key] = art3d.environment(self.ctx, art3d.LOOKS[key])
        return self._envs[key]

    def get_ready(self, seconds: float) -> bool:
        """Before a game: the tower's things, the city and the light of all five heights, a slice at a time."""
        if self.ready:
            return True
        slow = self.ahead.threaded                      # (when nothing is threaded, all at once: tests and screenshots go by frames)
        for name in ("tower", "bits", "fauna"):
            if not self.ahead.ready(name) or not world3d.send(getattr(self, name).things, seconds if slow else math.inf):
                return False
        if slow:
            for key in art3d.PLACES:
                if key not in self._envs:
                    self._env(key)                      # it can't be cut into slices: one in each frame
                    return False
        self.ready = self.world.warm("city", seconds)
        return self.ready

    def go_on(self, seconds: float = 0.002) -> None:
        """During a game: what is waiting further up."""
        if self.ahead.threaded and not self.whole:
            self.whole = all(self.world.warm(name, seconds) for name in ("clouds", "earth"))

    def release(self) -> None:
        self.world.release()
        self.ahead.release()
        self.r.release()
        for env in self._envs.values():
            env.release()


class TowerView:
    """Draws one game, from the first floor to the last results."""

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("skyline_stack.kit", lambda _ctx: Kit(host))
        self.r = self.kit.r
        self.ui_size = host.gfx.ui_size
        self.fx3d = Effects(31, game.app.settings["particles"])
        self.life = Life(37, game.app.settings["particles"])
        self.sway = Sway()
        self.topped = False                             # light has run all the way up the finished tower
        self.hud = Hud(self, host)
        self.show_hud = True
        self.last, self.dt = None, 1 / 60
        self.loaded = self.kit.get_ready(0.0)           # False while the city is still being built: the game waits
        self.blocks: dict[int, art3d.Block] = {}        # floors that stand by themselves, by number ...
        self.sections: list[art3d.Section] = []         # ... and those below them, joined
        self.planted: dict[int, float] = {}             # seconds since the bushes of a floor were planted
        self.count = 0                                  # floors seen so far
        self.carried: art3d.Block | None = None         # the slab in the air
        self.wait = False                               # its successor is made in the next frame
        self.falling: dict[int, tuple] = {}             # pieces on their way down: (the game's, its block)
        self.flown: list = []                           # lifters that have let go: [seconds, at, size, y, floor]
        self.climb = rules.climb(game.cam_ty)
        self.from_ = self.climb                         # where the climb was when the run was over
        self.cam: Camera | None = None

    @property
    def calm(self) -> bool:
        return self.game.reduced_motion

    @property
    def grounded(self) -> bool:
        """Whether the square is where the foot of the tower is."""
        return world3d.sink(self.climb) < 0.3

    @property
    def dark(self) -> float:
        """How dark the picture is: with reduced motion it goes out and comes back, where otherwise the view travels (0-1)."""
        g = self.game
        if not (g.pull and self.calm):
            return 0.0
        return ease(g.pull_t / DARK) if g.pull_t < DARK else 1.0 - ease((g.pull_t - DARK) / 0.4)

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        fx = self.fx3d
        if kind == "drop":
            d, at, size, y = kw["drop"], kw["at"], kw["size"], kw["y"]
            self.flown = [*self.flown[-2:], [0.0, at, size, y, kw["floor"]]]
            self.wait = True
            if d.kind == "cut":
                line = list(d.centre)
                line[d.axis] += d.side * d.size[d.axis] / 2
                fx.cut(line, size, d.axis, d.side, y, kw["floor"], d.share)
        elif kind == "land":
            f = kw["floor"]
            y = (f.idx + 1) * rules.SLAB_H
            if f.info.get("kind") == "perfect":
                fx.perfect(f.c, f.s, y, kw["chain"])
                if f.info.get("grew"):
                    fx.grow(f.c, f.s, y, f.idx)
            else:
                fx.land(f.c, f.s, f.idx * rules.SLAB_H, f.info.get("piece", 0.0))
            if not self.calm:
                self.sway.land(f.s[0] * f.s[1] / rules.START_SIZE ** 2 * (0.6 if f.info.get("kind") == "perfect" else 1.0))
            if f.idx == 1:
                self.life.scatter()
            if f.idx % 10 == 0:
                fx.ten(f.c, f.s, y, f.idx)
        elif kind == "crash":
            p = kw["piece"]
            fx.crash((p.p[0], p.p[2]), p.s, p.idx)
        elif kind == "heard":
            if kw["what"] == "sk_gust":
                self.sway.blow()
            elif not self.calm:
                self.life.heard(kw["what"], self.climb, self.cam, kw["side"])
            return
        elif kind == "end":
            self.from_ = self.climb
        self.hud.event(kind, **kw)

    def screen(self, x: float, y: float, z: float) -> tuple | None:
        """Where a point is in the picture, in UI pixels (x and z as the game has them)."""
        if self.cam is None:
            return None
        u, v = self.screens([(x, y, z)])[0]
        return None if u != u else (float(u), float(v))

    def screens(self, points) -> np.ndarray:
        """Where many points (x, y, z) are at once: one row of two each, and not a number for what is behind the camera."""
        w, h = self.ui_size
        p = np.asarray(points, dtype=float).reshape(-1, 3)
        q = np.column_stack((p[:, 0], p[:, 1], -p[:, 2], np.ones(len(p)))) @ np.asarray(self.cam.projection(w / h) @ self.cam.view(), float).T
        deep = np.where(q[:, 3] > 0, q[:, 3], np.nan)
        return np.column_stack(((q[:, 0] / deep * 0.5 + 0.5) * w, (0.5 - q[:, 1] / deep * 0.5) * h))

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last is None else max(0.0, min(0.1, g.time - self.last))
        self.last, self.dt = g.time, dt
        if not self.loaded:
            self.loaded = self.kit.get_ready(0.012)
            if not self.loaded:
                self.hud.loading(gfx, dt)
                return
        self.build(dt)
        self.fx3d.update(dt)
        self.look()
        self.sway.update(dt, self.calm)
        self.life.update(dt, self.climb, self.calm)
        self.shoot(gfx, 0.0 if self.calm else g.time)
        if self.show_hud:
            self.hud.draw(gfx, dt)
        self.kit.go_on()

    def release(self) -> None:
        """The game is over and gone (the city stays for the next one)."""
        for thing in [*self.blocks.values(), *self.sections, *(b for _p, b in self.falling.values()), *([self.carried] if self.carried else [])]:
            thing.release()
        self.blocks, self.sections, self.falling, self.carried = {}, [], {}, None
        self.fx3d.clear()
        self.r.wind = self.r.lean = (0.0, 0.0)

    # ------------------------------------------------------------------ the tower, as the game has it
    def build(self, dt: float) -> None:
        """Keep up with the game: new floors, new pieces, the next slab, and old floors joined."""
        g, kit = self.game, self.kit.tower
        for p in g.pieces:
            if id(p) not in self.falling:
                self.falling[id(p)] = p, self._piece(p)
        there = {id(p) for p in g.pieces}
        for key in [k for k in self.falling if k not in there]:
            self.falling.pop(key)[1].release()
        for f in g.floors[self.count:]:
            self.blocks[f.idx] = self._floor(f)
        self.count = len(g.floors)
        first = len(self.sections) * art3d.JOINED
        for f in g.floors[first + 1:]:                  # the bushes of a floor come up once the one above it is down
            if f.landed and f.idx - 1 not in self.planted:
                self._plant(f.idx - 1, 0.0 if f.idx > len(g.floors) - 4 else 9.0)       # (or they were there before anyone looked)
        for k in self.planted:
            self.planted[k] += dt
        some = range(first, first + art3d.JOINED)
        if all(self.planted.get(k, 0.0) > STILL for k in some):
            blocks = [self.blocks.pop(k) for k in some]
            self.sections.append(art3d.Section(kit, blocks))
            for b in blocks:
                b.release()
            self.planted = {k: v for k, v in self.planted.items() if k > some[-1]}
        self._carry()
        for q in self.flown:
            q[0] += dt
        self.flown = [q for q in self.flown if q[0] < LET_GO]

    def _plant(self, n: int, age: float = 0.0) -> None:
        above = self.game.floors[n + 1]
        self.blocks[n].grow((above.c, above.s))
        self.planted[n] = age

    def _take(self, size, floor: int) -> art3d.Block | None:
        """The slab that was in the air, if nothing was cut off it."""
        b = self.carried
        if b is None or b.floor != floor or not np.allclose(b.size, size):
            return None
        self.carried = None
        return b

    def _floor(self, f) -> art3d.Block:
        info = f.info
        whole = info.get("kind", "perfect") == "perfect"
        b = self._take(f.s, f.idx) if whole else None
        if b is not None:
            b.centre = tuple(f.c)
            return b
        at = info.get("at", f.c)
        cuts = () if whole else ((info["axis"], info["side"]),)
        off = (0.0, 0.0) if whole else (f.c[0] - at[0], f.c[1] - at[1])
        return art3d.Block(self.kit.tower, f.c, f.s, f.idx, off, cuts)

    def _piece(self, p) -> art3d.Block:
        b = None if p.cut else self._take(p.s, p.idx)
        return b or art3d.Block(self.kit.tower, (p.p[0], p.p[2]), p.s, p.idx, p.off, ((p.axis, -p.side),) if p.cut else ())

    def _carry(self) -> None:
        """The slab in the air. After a drop the next one is made a frame later: a drop has enough to do."""
        g, b = self.game, self.carried
        if g.over:
            return
        s = g.slab
        if b is not None and b.floor == s["idx"] and np.allclose(b.size, s["size"]):
            return
        if self.wait and self.kit.ahead.threaded:
            self.wait = False
            return
        if b is not None:
            b.release()
        self.carried = art3d.Block(self.kit.tower, (0.0, 0.0), s["size"], s["idx"])

    # ------------------------------------------------------------------ the camera and the climb
    def look(self) -> None:
        """Where the player's eye is, and how far up the climb that is."""
        g = self.game
        back = g.pull_t if g.pull else 0.0
        self.whole = 0.0
        if g.pull and self.calm:                        # no journey: dark for a moment, and there it is
            if back < DARK and self.cam is not None:
                return
            self.whole, self.climb = 1.0, min(self.from_, world3d.HOME)
            self.cam = self._aside(art3d.tower_view(len(g.floors)))
            return
        if g.pull:
            self.whole = ease(back / HOME_FOR)
            self.climb = self.from_ + (min(self.from_, world3d.HOME) - self.from_) * self.whole
        else:
            self.climb = rules.climb(g.cam_ty)
        cam = art3d.aimed(t3.place((g.cam_cx, g.cam_cz), g.cam_ty), g.cam_dist, g.cam_pitch, g.cam.yaw)
        self.cam = self._aside(cam) if g.pull else cam

    def _aside(self, cam: Camera) -> Camera:
        """The finished tower makes room for how the run went: the lens slides (the eye stays on its line, so nothing comes in
        between), and the camera steps back a little further."""
        (dx, dy), more = self.hud.room()
        k, (w, h) = self.whole, self.ui_size
        eye, to = np.asarray(cam.position, float), np.asarray(cam.target, float)
        return replace(cam, position=tuple(to + (eye - to) * (1.0 + (more - 1.0) * k)), shift=(-2.0 * dx / w * k, 2.0 * dy / h * k))

    # ------------------------------------------------------------------ the picture
    def shoot(self, gfx, t: float) -> None:
        r, kit, g, cam = self.r, self.kit, self.game, self.cam
        now = world3d.air(self.climb)
        frame = gfx.frame(4)
        frame.post = {**DEFAULT_POST, **art3d.POST, **now.post}         # the frame is everybody's: start from its own look
        far = math.dist(cam.position, cam.target)
        r.shadow_near, r.shadow_distance = max(1.0, far * 0.5), far + 60.0 + 30.0 * self.whole
        kit.tower.set_light(now.mix("rooms"))
        r.begin(cam, kit.env(now), lights=world3d.lights(now) + self.fx3d.lights(), fog=world3d.fog(now, cam, self.climb), time=t)
        r.wind, r.lean = ((0.0, 0.0), (0.0, 0.0)) if self.calm else (self.sway.wind(self.climb), self.sway.lean())
        kit.world.draw(r, self.climb, cam, t, self.ui_size[0] / self.ui_size[1], whole=self.whole > 0.5, bolt=self.life.lightning())
        self.life.draw(r, kit.fauna, kit.bits, cam, self.climb, self.calm)
        self.draw_tower(r)
        if not g.over:
            self.draw_carried(r, t)
        for age, at, size, y, floor in self.flown:
            up = 0.0 if self.calm else age
            if not (self.calm and age > 0.1):
                kit.tower.draw_lifters(r, at, size, y, g.time, floor_color(floor), lift=0.5 * up + 5.2 * up * up, away=0.9 * up * up)
        self.draw_pieces(r)
        for age, cx, cz, w, d, y, delay in g.ripples:
            if age > delay and age - delay < 0.7:
                kit.tower.draw_ripple(r, (cx, cz), (w, d), y - 0.02, (age - delay) / 0.7)
        if g.pull and not self.calm:
            self.draw_run(r, (g.pull_t - rules.LIT_FROM) / rules.LIT_FOR)
        self.fx3d.draw(r, kit.bits, cam)
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)

    def draw_tower(self, r) -> None:
        """Every floor that can be in the picture. Those that have stood for a while are joined, eight to a piece."""
        g = self.game
        lo = 0 if g.pull else max(0, len(g.floors) - 1 - SEEN)
        gardens = []
        for s in self.sections:
            if s.first + s.count > lo:
                s.draw(r)
                gardens.append(s.bushes)
        for f in g.floors[max(lo, len(self.sections) * art3d.JOINED):]:
            b = self.blocks.get(f.idx)
            if b is None:
                continue
            m, up = self.stand(f, b), 0.0
            if f.landed:                                # it gives with the rest of the tower
                foot, up = self.give(f.idx), self.give(f.idx + 1)
                if up:
                    y = f.idx * rules.SLAB_H
                    m = m3.translate(0, y + foot, 0) @ m3.scale(1.0, 1.0 + (up - foot) / rules.SLAB_H, 1.0) @ m3.translate(0, -y, 0) @ m
            b.draw(r, m, f.flash, woken(f.t) if f.landed and not self.calm else 1.0)
            age = self.planted.get(f.idx)
            if age is not None and b.bushes:
                mats = b.bushes if age >= GROWS or self.calm else [self._sprout(m, ease(age / GROWS)) for m in b.bushes]
                gardens.append([self._lifted(m, up) for m in mats] if up else mats)
        self.kit.tower.draw_bushes(r, gardens, far=self.whole > 0.5 and len(g.floors) > 20)
        deep = world3d.depth(self.climb, self.cam)
        if g.pull and deep > 0.0 and self.sections:     # while the city is still coming up to meet its foot, it goes on below
            self.sections[0].draw_under(r, deep)

    def give(self, level: int) -> float:
        """How far the edge between two storeys is out of its place just now: the tower below what is joined never moves."""
        g = self.game
        top = len(g.floors) if g.top.landed else len(g.floors) - 1
        return self.sway.at(min(level, top), len(self.sections) * art3d.JOINED, top)

    def draw_run(self, r, k: float) -> None:
        """Light runs up the finished tower, ``k`` of the way (0 to 1), and leaves it at the top."""
        g = self.game
        n = len(g.floors)
        far = math.dist(self.cam.position, self.cam.target) / art3d.DISTANCE
        if k >= 1.0 and not self.topped:
            self.topped = True
            self.fx3d.topped(g.top.c, g.top.s, n * rules.SLAB_H, far)
        if not 0.0 < k < 1.35:
            return
        rings = []
        for i in range(RINGS):
            at = k * (n + 1) - i * max(0.5, n / 34)
            if 0.0 <= at < n:
                f = g.floors[int(at)]
                dim = (1.0 - i / RINGS) ** 2 * 1.6
                rings.append((f.c, f.s, at * rules.SLAB_H, 0.03 * far, 0.022 * far, 0.05 * far, (dim, dim, dim)))
        self.kit.tower.draw_rings(r, rings)

    @staticmethod
    def _lifted(mats, up: float):
        if mats is None:
            return None
        out = mats.copy()
        out[:, 1, 3] += up
        return out

    @staticmethod
    def _sprout(mats, k: float):
        if mats is None:
            return None
        out = mats.copy()
        out[:, :3, :3] *= max(k, 0.02)
        return out

    @staticmethod
    def stand(f, b: art3d.Block) -> np.ndarray:
        """Where a floor is: falling, just down (it gives a little), or at rest. One that landed dead centre slides there from
        where it was let go, and one that grew does so as it lands."""
        info = f.info
        if f.landed and f.t >= 0.7:
            return b.matrix()
        squash = 0.2 * math.exp(-9 * f.t) * math.cos(24 * f.t) if f.landed else 0.0
        m = b.matrix(f.idx * rules.SLAB_H + max(0.0, f.drop), squash)
        if info.get("kind") == "perfect":
            left = 0.0 if f.landed else ease(max(0.0, f.drop) / max(info["drop"], 1e-6))
            x, _y, z = t3.place((info["at"][0] - f.c[0], info["at"][1] - f.c[1]))
            m = m3.translate(x * left, 0.0, z * left) @ m
            if info.get("grew"):
                k = ease(f.t / 0.3) if f.landed else 0.0
                sx, sz = (o / s + (1 - o / s) * k for o, s in zip(info["of"], f.s, strict=True))
                m = m @ m3.scale(sx, 1.0, sz)
        return m

    def draw_carried(self, r, t: float) -> None:
        """The slab in the air, its lifters, and its shade on the roof below."""
        g, b = self.game, self.carried
        s, top = g.slab, g.top
        if b is None or b.floor != s["idx"]:
            return
        at = list(top.c)
        at[s["axis"]] = s["pos"]
        y = s["idx"] * rules.SLAB_H + rules.HOVER + (1.0 - min(1.0, max(0.0, s["spawn"]))) ** 2 * 3.0
        m, bank = self.hang(at, y), None
        if not self.calm:
            bank = tipped(s["axis"], lean(self.off, g._omega(), BANK))
        b.draw(r, m)
        self.kit.tower.draw_lifters(r, at, b.size, y, t, floor_color(b.floor), frame=m, bank=bank)
        if top.landed:
            self.kit.tower.draw_shade(r, (top.c, top.s), at, b.size, (top.idx + 1) * rules.SLAB_H + self.give(top.idx + 1))

    @property
    def off(self) -> float:
        """How far the slab is from the middle of its swing (-1 to 1)."""
        s = self.game.slab
        return (s["pos"] - self.game.top.c[s["axis"]]) / rules.AMP

    def hang(self, at, y: float) -> np.ndarray:
        """Where the slab hangs: it leans into its swing, and is level over the middle."""
        x, _y, z = t3.place(at)
        m, half = m3.translate(x, y, z), rules.SLAB_H / 2
        if self.calm:
            return m
        return m @ m3.translate(0, half, 0) @ tipped(self.game.slab["axis"], lean(self.off, self.game._omega())) @ m3.translate(0, -half, 0)

    def draw_pieces(self, r) -> None:
        for p, b in self.falling.values():
            x, y, z = t3.place((p.p[0], p.p[2]), p.p[1])
            spin = m3.rotate_z(-p.side * p.ang) if p.axis == 0 else m3.rotate_x(-p.side * p.ang)
            twist = m3.rotate_y(0.12 * p.ang * (1 if p.idx % 2 else -1))
            b.draw(r, m3.translate(x, y, z) @ twist @ spin @ m3.translate(0, -rules.SLAB_H / 2, 0), lit=1.0 if self.calm else dying(p.age))

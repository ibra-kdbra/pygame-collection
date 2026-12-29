"""Astro Drift drawn by the engine: a world far below, a belt of rocks on the way down to it, gas and stars, and everything that flies
between them and you.

The view only reads the game's state; the rules stay in ``game.py`` and are the same in both windows. Moments it should react to
(a rock splits, a ship is lost, somebody jumps) arrive through ``event``. Things are drawn exactly where the game has them: 40 of
its pixels are a metre, and ``aim`` is the way back, from the pointer to the place on the field under it.

Every three waves the game flies on to another place. That takes the pause between two waves: the world slides out of the
picture, the stars draw out into lines, and the next world slides in, in the light of its own sun. The next wave's rocks rise
towards the field out of the dark below it, so they are seen well before they can touch anybody.

Nothing big is made while you play. ``Kit`` belongs to the window: a background thread cuts the rocks while the game waits for
them (well under a second), and the graphics card works out the gas of a place, once, a strip in each frame. The next place is
made long before anybody gets there.
"""

from __future__ import annotations

import math
import time

import numpy as np

from ...engine.ahead import Ahead
from ...engine.environment import EnvironmentBlend
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import Renderer3D
from . import art3d, cast3d, life3d, motion3d, rocks3d, sky3d
from .effects3d import Bits, Effects
from .field3d import METRE
from .game import ZEN_SECONDS
from .hud3d import Hud, ease
from .portraits3d import NAMES, Portraits

TRIP = 2.1                      # seconds from one place to the next; it has to fit into the pause between two waves
RISE = 1.25                     # seconds the rocks of a wave take to come up to the field
CATCH_UP = 0.22                 # and one that had to go elsewhere at the last moment, because your ship was in its way
FAR_STARS = 0.35                # how much slower than the worlds the stars go by
BACK = 0.05                     # how much further away the camera is halfway there
FRINGE = 0.010                  # how far colours part towards the picture's edges, as in any lens; a hit adds to it


class Kit:
    """What every game shares for as long as the window is open, made ahead of time."""

    def __init__(self, host):
        self.host = host
        self.ctx = ctx = host.ctx
        self.ahead = Ahead(threaded=not host.headless)
        self.r = r = Renderer3D(ctx, (1280, 720), shadow_size=2048, cascades=1)
        r.ssao_radius, r.ssao_strength, r.shadow_softness = 0.35, 1.0, 1.2
        self._envs: dict = {}
        self._sent: set = set()                         # what is on the GPU already
        self.faces = Portraits(ctx)
        self.ahead.ask("stock", self._make_stock)

    # ------------------------------------------------------------------ things, by name
    def _make_stock(self) -> tuple:
        """What is the same in every place: the ships (dressed for one place or another), the lamps of the edge, what flies off things,
        whoever else is out there, the belt, and what paints the skies."""
        look = art3d.LOOKS["rings"]
        return (cast3d.Cast(self.ctx, look, rocks3d.Rocks(None, look)), sky3d.Edge(self.ctx), Bits(self.ctx), life3d.Folk(self.ctx), sky3d.Belt(self.ctx), sky3d.Heavens(self.ctx))

    @property
    def stock(self) -> tuple:
        return self.ahead.get("stock", self._make_stock)

    @property
    def heavens(self) -> sky3d.Heavens:
        return self.stock[5]

    def want(self, key: str) -> None:
        """This place will be needed."""
        self.ahead.ask(("rocks", key), lambda: rocks3d.Rocks(self.ctx, art3d.LOOKS[key]), first=True)

    def rocks(self, key: str) -> rocks3d.Rocks:
        return self.ahead.get(("rocks", key))

    def env(self, key: str):
        """The light in a place."""
        if key not in self._envs:
            self._envs[key] = art3d.environment(self.ctx, art3d.LOOKS[key], None if key != "home" else 0.0)
        return self._envs[key]

    # ------------------------------------------------------------------ to the GPU, a little at a time
    def warm(self, name, seconds: float = 0.002) -> bool:
        """Send a thing's pieces to the GPU, about ``seconds``' worth at a time; True once all of them are there."""
        if name in self._sent:
            return True
        if not self.ahead.ready(name):
            return False
        thing = self.ahead.get(name)
        end = time.perf_counter() + seconds if self.ahead.threaded else math.inf        # (all at once for tests and screenshots, which go by frames)
        for piece in [m for t in thing for m in t.made] if name == "stock" else thing.made:
            if not piece.uploaded:
                piece.upload()
                if time.perf_counter() > end:
                    return False
        self._sent.add(name)
        return True

    def sky(self, key: str, rows: int = sky3d.STRIP) -> bool:
        """The next strip of a place's gas; True once its sky is all there."""
        if not self.warm("stock"):
            return False
        high = min(self.host.window_size[1], self.host.quality.lines)
        return self.heavens.make(key, high, rows if self.ahead.threaded else None)

    def get_ready(self, key: str, zen: bool, seconds: float) -> bool:
        """Before a game: ships and rocks, and what can't be cut into slices, one of it a frame: the light of every place it goes to, and
        what their worlds are painted with. Then the first place's gas, faster than beside a game."""
        if not (self.warm("stock", seconds) and self.warm(("rocks", key), seconds)):
            return False
        places = ("home",) if zen else art3d.PLACES
        for other in places:
            if other not in self._envs:
                self.env(other)
                if self.ahead.threaded:
                    return False
        for other in places:
            kind = self.heavens.sky(other).planet.kind
            if kind not in self.heavens.cosmos.kinds:
                self.heavens.cosmos.program(kind)
                if self.ahead.threaded:
                    return False
        return self.sky(key, 4 * sky3d.STRIP)

    def release(self) -> None:
        for thing in (self.faces, *(self.ahead.drop("stock") or ()), self.ahead, self.r, *self._envs.values()):
            thing.release()


class DriftView:
    """Draws one game, from the first rock to the last."""

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("astro_drift.kit", lambda _ctx: Kit(host))
        self.r = self.kit.r
        self.ui_size = host.gfx.ui_size
        self.here = self.where()                        # the place in the picture
        self.trip: list | None = None                   # [where from, where to, seconds since it left]
        self.kit.want(self.here)
        self.last, self.dt = None, 1 / 60
        self.cam = art3d.camera(self.aspect)
        self.fx = Effects(self.look, 31, game.app.settings["particles"])
        self.flight, self.sway, self.fresh, self.gaze = motion3d.Flight(), motion3d.Sway(), motion3d.Fresh(), motion3d.Gaze()
        self.life = life3d.Life(47, game.app.settings["particles"])
        self.pulse = 0.0                                # how much brighter than usual the lamps of the edge are
        self.hud = Hud(self, host)
        self.show_hud = True
        self.dressed = None
        self.depth: dict = {}                           # rocks on their way up to the field: how deep they are, 1 to 0
        self.loaded = self.kit.get_ready(self.here, game.zen, 0.0)  # False while the rocks are still being cut: the game waits
        if not game.started and not self.calm:
            self.gaze.open()

    @property
    def calm(self) -> bool:
        return self.game.reduced_motion

    @property
    def aspect(self) -> float:
        return self.ui_size[0] / self.ui_size[1]

    @property
    def look(self) -> art3d.Look:
        return art3d.LOOKS[self.here]

    # ------------------------------------------------------------------ where the game is
    def where(self) -> str:
        """The place the game is in, or on its way to."""
        g = self.game
        return art3d.place_of(g.coming_wave if g.wave_state == "gap" else g.wave, g.zen)

    def aim(self, pos) -> tuple:
        """The place in the game's pixels that is under a point of the window (UI pixels)."""
        w, h = self.ui_size
        return art3d.aim(self.cam, self.aspect, pos[0] / w, pos[1] / h)

    def screen(self, x: float, y: float) -> tuple:
        """And back: where in the window a place on the field is seen."""
        u, v = art3d.on_screen(self.cam, self.aspect, x, y)
        return u * self.ui_size[0], v * self.ui_size[1]

    def portrait(self, name: str):
        """A small picture of the tug, a rock from here or a saucer, for the interface; None until it has been taken."""
        return self.kit.faces.get(name, self.here)

    def dress(self) -> bool:
        """Everybody in the light of the place, and the next picture of them that there is none of yet, one in a frame. True if one was taken."""
        kit, here = self.kit, self.here
        cast, rocks = kit.stock[0], kit.rocks(here)
        if self.dressed != here:
            cast.wear(self.look, rocks)
            kit.stock[4].wear(rocks)
            self.dressed = here
        name = next((n for n in NAMES if kit.faces.get(n, here) is None), None)
        if name is not None:
            kit.faces.take(name, here, cast, rocks, kit.env(here))
        return name is not None

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g, fx = self.game, self.fx
        if kind == "split":
            fx.split(kw["rock"])
        elif kind == "fire":
            x, y, vx, vy, _t = g.bullets[-1]
            fx.muzzle(x, y, math.atan2(vy, vx))
            self.flight.fired(self.calm)
        elif kind == "pieces":
            self.fresh.born(kw["rocks"])
        elif kind == "shot_at":
            fx.shot_at(kw["saucer"], kw["way"])
            self.sway.fired(kw["saucer"], kw["way"], self.calm)
        elif kind == "near":
            fx.near(g.sx, g.sy, kw["rock"])
            if not self.calm:
                self.flight.shiver((1.0, 0.7, 0.4)[kw["rock"].size])
        elif kind == "wait":
            if not self.calm:
                self.flight.shiver(0.5)
        elif kind == "ready":
            fx.ready(g.sx, g.sy)
        elif kind == "ship":
            fx.gift(g.sx, g.sy)
        elif kind == "heard":
            if self.trip is None:
                self.life.heard(kw["what"], kw["pan"], self.aspect, self.calm)
        elif kind in ("beat", "step"):
            self.pulse = 0.5 if kind == "beat" else 1.6
        elif kind == "lost":
            fx.lost(kw["x"], kw["y"], g.svx, g.svy)
        elif kind in ("back", "jump", "arrive"):
            getattr(fx, kind)(kw["x"], kw["y"], g.sang)
            if kind != "jump":
                self.flight.arrive()
        elif kind == "saucer":
            fx.come(kw["saucer"])
        elif kind in ("gone", "wreck"):
            getattr(fx, kind)(kw["saucer"])
        self.hud.event(kind, **kw)

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last is None else max(0.0, min(0.1, g.time - self.last))
        self.last, self.dt = g.time, dt
        if not self.loaded:
            self.loaded = self.kit.get_ready(self.here, g.zen, 0.012) and not (self.kit.ahead.threaded and self.dress())
            if not self.loaded:
                self.cam = art3d.camera(self.aspect)
                self.hud.loading(gfx, dt)
                return
        self.fx.update(dt)
        self.travel(dt)
        self.rise(dt)
        self.move(dt)
        self.shoot(gfx)
        if self.show_hud:
            self.hud.draw(gfx, dt)

    def release(self) -> None:
        """The game is over and gone (the places stay for the next one)."""
        self.fx.clear()
        self.depth = {}

    def move(self, dt: float) -> None:
        """How the ships and rocks hang together, what goes on below them, and where the camera is because of all that."""
        g, calm = self.game, self.calm
        flying = cast3d.here(g)
        if flying:
            self.flight.update(g, dt, calm)
            if not calm:
                if g.thrusting:
                    self.fx.wake(g.sx, g.sy, g.sang, g.svx, g.svy, dt)
                self.fx.follow(g.sx, g.sy, g.sang, self.flight.flame)
        self.sway.update(g.saucers, dt, calm)
        self.fresh.update(g.rocks, dt)
        self.pulse *= math.exp(-6.0 * dt)
        self.life.update(dt, self.here, self.aspect, self.speed(), calm)
        lean = self.gaze.update(g, dt, calm)
        if calm:
            self.cam = art3d.camera(self.aspect)
            return
        shake = tuple(v / METRE for v in g.shake.offset)
        back = 0.0 if self.trip is None else BACK * math.sin(math.pi * min(1.0, self.trip[2] / TRIP)) ** 2
        swing, nearer = self.gaze.pose()
        self.cam = art3d.camera(self.aspect, (lean[0] + shake[0], lean[1] + shake[1]), back + nearer, swing)

    def speed(self) -> float:
        """How fast the worlds go by on a trip, in half pictures' heights a second."""
        if self.trip is None or self.calm:
            return 0.0
        return 2.0 * self._room() * (1.0 - math.cos(math.tau * min(1.0, self.trip[2] / TRIP))) / TRIP

    def travel(self, dt: float) -> None:
        """The way to the next place, and the place after that, made in good time."""
        kit, key = self.kit, self.where()
        if self.trip is None:
            if key != self.here:
                kit.want(key)
                if kit.warm(("rocks", key), 0.004) and kit.sky(key):
                    self.trip = [self.here, key, 0.0]
                    self.game.fly()
            elif not self.game.zen and kit.ahead.threaded:                              # (otherwise it is made when it is needed)
                after = art3d.PLACES[(art3d.PLACES.index(self.here) + 1) % len(art3d.PLACES)]
                kit.want(after)
                if kit.warm(("rocks", after)):
                    kit.sky(after)
        else:
            self.trip[2] += dt
            _old, new, t = self.trip
            if t >= TRIP / 2 and self.here != new:
                self.here = new
                self.fx.look = self.look
                self.hud.event("place", wave=self.game.coming_wave if self.game.wave_state == "gap" else self.game.wave)
            if t >= TRIP:
                self.trip = None

    def rise(self, dt: float) -> None:
        """How deep under the field the next wave's rocks still are. Whatever would come up too close to your ship hangs back: the
        rules send it somewhere else, and it comes up there."""
        g, depth = self.game, {}
        if g.wave_state == "gap" and g.wave_t < RISE:
            for k in g.coming:
                depth[id(k)] = max(ease(g.wave_t / RISE), 0.45 if g.too_near(k.x, k.y) else 0.0)
        for k in g.rocks:
            left = self.depth.get(id(k), 0.0) - dt / CATCH_UP
            if left > 0.0:
                depth[id(k)] = left
        self.depth = depth

    # ------------------------------------------------------------------ the picture
    def light(self) -> tuple:
        """(the light just now, how far through a trip it is or None)."""
        kit, g = self.kit, self.game
        if self.trip is not None:
            old, new, t = self.trip
            k = min(1.0, t / TRIP)
            return EnvironmentBlend(kit.env(old), kit.env(new), ease(k)), k
        env = kit.env(self.here)
        if g.zen:                                       # three minutes of sunrise
            env.sun, env.sun_color = art3d.sun_of(self.look, 1.0 - g.zen_left / ZEN_SECONDS)
        return env, None

    def shoot(self, gfx) -> None:
        r, g, cam, look = self.r, self.game, self.cam, self.look
        cast, edge, bits, folk, belt, heavens = self.kit.stock
        self.dress()
        env, k = self.light()
        clock = 0.0 if self.calm else g.time
        frame = gfx.frame(4)
        view = art3d.window(cam, self.aspect)
        far = math.dist(cam.position, cam.target)
        r.shadow_near, r.shadow_distance = far - 12.0, far + 12.0
        cast.depth, cast.lights = self.depth, []
        cast.flight, cast.sway, cast.fresh, cast.calm = self.flight, self.sway, self.fresh, self.calm
        glare = self._sky(r, env, k, clock, belt)
        frame.post = {**DEFAULT_POST, **art3d.POST, **look.post, "glare": glare, "fringe": FRINGE + (0.0 if self.calm else 0.05 * self.fx.hurt()),
                      "waves": () if self.calm else self.fx.lens(cam, self.aspect)}        # the frame is everybody's: start from its own look
        edge.draw(r, look, cast.everything(g), np.full(len(edge.edge), 1.0 + self.pulse))
        if not self.calm:
            self.life.draw(r, folk, self.aspect, self.speed())
        blaze = heavens.blaze
        blaze.clear(g.time)
        cast.draw(r, g, view, g.time, blaze)
        self.fx.draw(r, bits, cast.rocks, view, blaze, cam)
        r.draw_extra(blaze)
        r.lights = (cast.lights + self.fx.lamps(view))[:64]
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)

    def _sky(self, r, env, k, clock: float, belt):
        """Begin the picture with the world, the stars and the belt, wherever a trip has got to. Returns the far sun's light in the lens."""
        slide = gone = speed = 0.0
        shine = gas = 1.0
        if k is not None:
            if self.calm:                               # nothing flies past: one place goes dark, and another comes out of it
                shine = gas = ease(abs(1.0 - 2.0 * k))
            else:
                way = 2.0 * self._room()
                done = k - math.sin(math.tau * k) / math.tau
                slide = way * ((0.0 if self.here == self.trip[0] else 1.0) - done)
                gone, speed = -slide * FAR_STARS, FAR_STARS * self.speed()
                gas = ease(abs(1.0 - 2.0 * k) * 1.4)
        heavens = self.kit.heavens
        r.begin(self.cam, env, time=clock)
        glare = heavens.show(r, self.here, self.cam, self.aspect, clock, shine, slide, gone, speed, gas)
        belt.draw(r, self.aspect, clock, heavens.sky(self.here).place.gas.slope, -slide, gas * shine, self.fx.density)
        return glare

    def _room(self) -> float:
        """How far a world has to go, in half pictures' heights, so that the old one is out of the picture and the new one not in it yet."""
        old, new = (art3d.LOOKS[k].world for k in self.trip[:2])
        reach = [w.size * (w.ring[1] if w.ring else 1.15) for w in (old, new)]
        return self.aspect + max(old.at[0] + reach[0], reach[1] - new.at[0])

"""Neon Arena drawn by the engine: the yard, the net over it, and everything that lights up on it.

The view only reads the game's state; the rules stay in ``game.py`` and ``waves.py`` and are the same in both windows. Moments
it should react to (a kill, a hit, a bomb) arrive through ``event``. Things are drawn exactly where the game has them: 40 of its
pixels are a metre, and ``aim`` is the way back, from the pointer to the place on the net under it.

Every five waves (or levels of Survival) the game moves on to another quarter of the yard. The old one's current is cut for a
moment, and when it comes back the new one is there. Whatever moves is lit by itself, so nothing is ever hidden by that.

Nothing big is made while you play. ``Kit`` belongs to the window: a background thread makes the first quarter while the game
waits for it, and the other three during the first seconds of play. They go to the GPU a few milliseconds at a time.
"""

from __future__ import annotations

import math
import time

from ...core.tween import out_cubic
from ...engine.ahead import Ahead
from ...engine.frame import DEFAULT_POST
from ...engine.groundlight import GroundLight
from ...engine.renderer3d import Renderer3D
from ...engine.wires import WireNet
from . import art3d, cast3d, life3d, motion3d, net3d, yard3d
from .effects3d import Bits, Effects
from .game import BOMB_RADIUS, BOMB_TIME
from .hud3d import Hud, ease

ALL_LIT = 1.5                   # seconds the whole sign burns before the yard goes dark, when it hasn't yet
OUT, DARK, IN = 0.22, 0.12, 0.8  # seconds the current takes to go, how long it is gone, and to come back
SETTLE = 0.9                    # and until the last of the lamps burns as it should
SAFE = 2.6                      # seconds nothing can touch a ship that has just arrived (as the rules have it)
PIXELS = 40.0                   # of the classic window's shake in a metre


class Kit:
    """What every game shares for as long as the window is open, made ahead of time."""

    def __init__(self, host):
        self.ctx = ctx = host.ctx
        self.ahead = Ahead(threaded=not host.headless)
        self.r = r = Renderer3D(ctx, (1280, 720), shadow_size=2048, cascades=2)
        r.ssao_radius, r.ssao_strength, r.shadow_softness = 0.4, 1.2, 1.6
        r.reflection_plane = yard3d.FLOOR
        self.ground = r.ground = GroundLight(ctx, (-26, -18, 52, 32), (512, 320), floor=yard3d.FLOOR)
        self.wires = WireNet(ctx, int(net3d.D * net3d.FINE) + 1, int(net3d.W * net3d.FINE) + 1, every=net3d.FINE, strong=5, width=(0.022, 0.032))
        self._bits: Bits | None = None
        self._envs: dict = {}
        self._sent: set = set()                         # quarters whose every piece is on the GPU
        self.ahead.ask("cast", self._make_cast)
        self.ahead.ask("stock", self._make_stock)
        self.ahead.ask("folk", self._make_folk)
        for key in art3d.QUARTERS:
            self.ahead.ask(("yard", key), self._maker(key))

    # ------------------------------------------------------------------ things, by name
    def _make_cast(self) -> cast3d.Cast:
        return cast3d.Cast(self.ctx)

    def _make_stock(self) -> yard3d.Stock:
        return yard3d.Stock(self.ctx)

    def _make_folk(self) -> life3d.Folk:
        return life3d.Folk(self.ctx)

    def _maker(self, key: str):
        return lambda: yard3d.Yard(self.ctx, art3d.LOOKS[key], self.stock)

    @property
    def cast(self) -> cast3d.Cast:
        return self.ahead.get("cast", self._make_cast)

    @property
    def stock(self) -> yard3d.Stock:
        return self.ahead.get("stock", self._make_stock)

    @property
    def folk(self) -> life3d.Folk:
        return self.ahead.get("folk", self._make_folk)

    @property
    def bits(self) -> Bits:
        if self._bits is None:
            self._bits = Bits(self.ctx, self.cast)
        return self._bits

    def yard(self, key: str) -> yard3d.Yard:
        return self.ahead.get(("yard", key), self._maker(key))

    def env(self, key: str, power: float = 1.0):
        """The night over a quarter. Without current the yard is darker still."""
        if key not in self._envs:
            env = art3d.environment(self.ctx, art3d.LOOKS[key])
            self._envs[key] = env, env.sun_color, env.intensity
        env, moon, sky = self._envs[key]
        k = 0.12 + 0.88 * power
        env.sun_color, env.intensity = tuple(c * k for c in moon), sky * k
        return env

    # ------------------------------------------------------------------ to the GPU, a little at a time
    def warm(self, key: str, seconds: float = 0.002) -> bool:
        """Send a quarter's pieces to the GPU, about ``seconds``' worth at a time; True once all of them are there."""
        if key in self._sent:
            return True
        if not all(self.ahead.ready(n) for n in ("cast", "stock", "folk", ("yard", key))):
            return False
        end = time.perf_counter() + seconds if self.ahead.threaded else math.inf       # (all at once for tests and screenshots, which go by frames)
        for thing in (*self.cast.made, *self.bits.made, *self.stock.made, *self.folk.made, *self.yard(key).made):
            if not thing.uploaded:
                thing.upload()
                if time.perf_counter() > end:
                    return False
        self._sent.add(key)
        return True

    def get_ready(self, key: str, seconds: float) -> bool:
        """Before a game: its first quarter, and the light of all four, which can't be cut into slices: one in each frame."""
        if not self.warm(key, seconds):
            return False
        for other in art3d.QUARTERS:
            if other not in self._envs:
                self.env(other)
                if self.ahead.threaded:
                    return False
        return True

    def go_on(self) -> None:
        """During a game: the other quarters, whenever they are done."""
        if self.ahead.threaded and len(self._sent) < len(art3d.QUARTERS):
            for key in art3d.QUARTERS:
                if not self.warm(key):
                    return

    def release(self) -> None:
        self.ahead.release()
        for thing in (self._bits, self.wires, self.ground, self.r, *(e[0] for e in self._envs.values())):
            if thing is not None:
                thing.release()


class ArenaView:
    """Draws one game, from the first letter to the last."""

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("neon_arena.kit", lambda _ctx: Kit(host))
        self.r = self.kit.r
        self.ui_size = host.gfx.ui_size
        self.net = net3d.Net()                          # the rules tell it what the classic window's grid is told
        self.fx = Effects(31, game.app.settings["particles"])
        self.flight, self.glass = motion3d.Flight(), motion3d.Glass()
        self.life = life3d.Life(47, game.app.settings["particles"])
        self.here, n = self.where()                     # the quarter in the picture ...
        self.current = motion3d.Current(n)              # ... and what its wiring does
        self.move: float | None = None                  # seconds since the way to another quarter began
        self.feeds = [1.0] * 5                          # how much current each of the work lamps has, and the frame
        self.sagged = 1.0                               # what a bomb or a lost ship leaves of the yard's light just now
        self.last, self.dt = None, 1 / 60
        self.cam = art3d.camera(self.aspect)
        self.hud = Hud(self, host)
        self.show_hud = True
        self.loaded = self.kit.get_ready(self.here, 0.0)            # False while the yard is still being made: the game waits

    @property
    def calm(self) -> bool:
        return self.game.reduced_motion

    @property
    def lit(self) -> list:
        """How bright each letter of the sign is, 0 to 1."""
        return self.current.lit

    @lit.setter
    def lit(self, values) -> None:
        self.current.lit, self.current.since = list(values), [9.0 if v > 0.98 else 0.0 for v in values]

    @property
    def aspect(self) -> float:
        return self.ui_size[0] / self.ui_size[1]

    @property
    def look(self) -> art3d.Look:
        return art3d.LOOKS[self.here]

    # ------------------------------------------------------------------ where the game is
    def where(self) -> tuple:
        """The quarter the game is in, and how many of its letters burn: one for every wave cleared, or level done with."""
        g = self.game
        key, n = art3d.quarter(g.level)
        return key, n + int(g.waves_mode and (g.wave_state == "break" or (g.over and g.lives > 0)))

    def aim(self, pos) -> tuple:
        """The place in the game's pixels that is under a point of the window (UI pixels)."""
        w, h = self.ui_size
        return art3d.aim(self.cam, self.aspect, pos[0] / w, pos[1] / h)

    def screen(self, x: float, y: float) -> tuple:
        """And back: where in the window a place on the field is seen."""
        u, v = art3d.on_screen(self.cam, self.aspect, x, y)
        return u * self.ui_size[0], v * self.ui_size[1]

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g, fx = self.game, self.fx
        if kind == "kill":
            fx.kill(kw["enemy"], kw["key"])
            self.glass.broke(kw["enemy"], kw["key"])
            if kw["key"] == "h":
                self.life.fright()
        elif kind == "hit":
            fx.hit(kw["x"], kw["y"], cast3d.GAS[kw["enemy"].kind], kw["way"])
            self.glass.hit(kw["enemy"], kw["way"])
        elif kind == "shot":
            self.flight.fired(self.calm)
        elif kind == "heard":
            if not self.calm:
                self.life.heard(kw["what"], kw["pan"])
        elif kind == "empty":
            fx.empty(g.px, g.py)
        elif kind in ("clink", "wall"):
            getattr(fx, kind)(kw["x"], kw["y"], kw["way"])
        elif kind == "born":
            fx.born(kw["enemy"])
        elif kind == "swallow":
            fx.swallow(kw["hole"], kw["enemy"])
        elif kind in ("gem", "link"):
            getattr(fx, kind)(kw["x"], kw["y"])
        elif kind in ("lost", "back", "bomb"):
            getattr(fx, kind)(g.px, g.py)
            if kind != "back":
                self.current.took_by(kind)
                self.life.fright()
        self.hud.event(kind, **kw)

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last is None else max(0.0, min(0.1, g.time - self.last))
        self.last, self.dt = g.time, dt
        if not self.loaded:
            self.loaded = self.kit.get_ready(self.here, 0.012)
            if not self.loaded:
                self.cam = art3d.camera(self.aspect)
                self.hud.loading(gfx, dt)
                return
        self.fx.update(dt)
        self.glass.update(dt)
        self.flight.update(g, dt, self.calm)
        if g.alive and not self.calm:
            self.fx.wake(g.px, g.py, self.flight.push, dt)
        power = self.travel(dt)
        self.life.update(dt, self.here, self.calm)
        sway = (0.0, 0.0) if self.calm else tuple(v / PIXELS for v in g.shake.offset)
        self.cam = art3d.camera(self.aspect, sway)
        self.kit.cast.pose(g, g.time, (self.flight, self.glass), self.calm)
        self.shoot(gfx, power)
        if self.show_hud:
            self.hud.draw(gfx, dt)
        self.kit.go_on()

    def release(self) -> None:
        """The game is over and gone (the yard stays for the next one)."""
        self.fx.clear()
        self.life.clear("")

    def travel(self, dt: float) -> float:
        """The way to the next quarter, and the letters coming on. Returns how much of its current the yard has (0 to 1)."""
        key, n = self.where()
        power, since = 1.0, None
        if key != self.here and self.move is None and self.kit.warm(key, 0.004):       # (if it is late, the game goes on in the old one)
            self.move = 0.0 if min(self.lit) < 0.5 else ALL_LIT
        if self.move is not None:
            before, self.move = self.move - ALL_LIT, self.move + dt
            t = self.move - ALL_LIT
            if before <= 0.0 < t:                       # (the lights are the view's, so it says when the switch is heard)
                self.game.switch(False)
            if t < 0.0:
                n = 5
            elif t < OUT:
                n, power = 5, 1.0 - ease(t / OUT)
            else:
                since = t - OUT - DARK
                power = ease(since / IN)
                if self.here != key:
                    self.here = key
                    self.lit = [1.0 if i < n else 0.0 for i in range(5)]
                    self.hud.event("yard", look=self.look)
                if before < OUT + DARK <= t:
                    self.game.switch(True)
                if since > SETTLE:
                    self.move, power, since = None, 1.0, None
        elif key != self.here:
            n = 5
        for i in self.current.letters(n, dt, self.calm):
            at = self.kit.yard(self.here).letters[i][0]
            corners = self.fx.rng.uniform((-0.6, 0.0), (0.6, yard3d.TALL), (12, 2))
            self.fx.catch([(at @ (x, y, 0.25, 1.0))[:3] for x, y in corners], self.look.tubes[0])
        left = self.current.left(dt, self.calm)
        self.feeds = [v * left for v in self.current.lamps(power, since, self.calm)]
        self.sagged = left
        return power

    # ------------------------------------------------------------------ the picture
    def shoot(self, gfx, power: float) -> None:
        r, kit, g, cam, look = self.r, self.kit, self.game, self.cam, self.look
        frame = gfx.frame(4)
        frame.post = {**DEFAULT_POST, **art3d.POST, **look.post}        # the frame is everybody's: start from its own look
        yard, ground, bits, wires = kit.yard(self.here), kit.ground, kit.bits, kit.wires
        burns, bad = power * self.sagged, self.life.bad
        cold, hot = art3d.net_colours(look)
        wires.cold, wires.hot = tuple(c * (0.35 + 0.65 * burns) for c in cold), hot
        wires.set(self.net.points, self.net.heat)
        far = math.dist(cam.position, cam.target)
        r.shadow_near, r.shadow_distance = far - 14.0, far + 16.0
        r.begin(cam, kit.env(self.here, power), lights=yard.lamps(self.lit, burns, self.feeds), fog=art3d.fog(look), time=0.0 if self.calm else g.time)
        ground.begin()
        yard.shine(ground, self.lit, g.border_pulse, burns, self.feeds, bad)
        yard.draw(r, self.lit, g.border_pulse, burns, self.feeds, bad)
        self.life.draw(r, kit.folk, bits, ground, look, burns)
        kit.cast.draw(r, ground)
        self.fx.draw(r, bits, ground)
        if g.alive and g.invuln > 0:
            self.fx.shield(r, bits, g.px, g.py, min(1.0, g.invuln / SAFE))
        if g.bomb_t >= 0:
            t = min(1.0, g.bomb_t / BOMB_TIME)
            self.fx.blast(r, bits, ground, g.px, g.py, BOMB_RADIUS * out_cubic(t), t)
        r.draw_extra(wires)
        ground.render()
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)

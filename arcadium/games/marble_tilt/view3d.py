"""Marble Garden drawn by the engine: the gardens, the marble, what happens on the lawns, and the course select.

The view only reads the game's state; the rules stay in ``game.py`` and ``physics.py`` and are the same in both
windows. Moments it should react to (a gem, a fall, a checkpoint) arrive through ``event``. The garden leans by the
game's own tilt, with a little of its own weight on top (``motion3d``), and the marble rolls by exactly as far as the
game moved it.

Nothing is made while you play. ``Kit`` belongs to the window: it paints the gardens and plants the courses on a
background thread, the ones wanted soonest first, and sends them to the GPU a few milliseconds at a time.
"""

from __future__ import annotations

import math
import time

import numpy as np

from ...engine import math3d as m3
from ...engine.ahead import Ahead
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import Camera, Renderer3D
from ...shell.kit import damp
from . import art3d, physics
from .effects3d import Bits, Effects, pale
from .hud3d import Hud, ease
from .levels import COURSES
from .life3d import Beasts, Life
from .menu3d import Menu
from .motion3d import Swing, Trail, rattle

KEEP = 5                        # planted courses kept: 20 to 45 MB each
RISE = 0.7                      # seconds a new garden takes to come up through the clouds
DEEP = 5.0                      # and from how far below, in metres
TAKE = 0.32                     # seconds a gem takes to go
OPEN = 0.4                      # and a checkpoint's buds to open
CUP_DEEP = 0.42                 # how far the marble drops into the cup


class Kit:
    """What every game shares for as long as the window is open, made ahead of time."""

    def __init__(self, host):
        self.ctx = host.ctx
        self.ahead = Ahead(threaded=not host.headless)
        self.r = r = Renderer3D(host.ctx, (1280, 720), shadow_size=2048, cascades=2)
        r.ssao_radius, r.ssao_strength = 0.35, 1.2
        r.shadow_softness = 1.4
        self._envs: dict = {}
        self._sent: set = set()                         # courses whose every piece is on the GPU
        self._recent: list = []                         # courses asked for, the latest first

    # ------------------------------------------------------------------ things, by name
    def common(self) -> art3d.Common:
        return self.ahead.get("common", lambda: art3d.Common(self.ctx))

    def bits(self) -> Bits:
        return self.ahead.get("bits", lambda: Bits(self.ctx))

    def beasts(self) -> Beasts:
        return self.ahead.get("beasts", lambda: Beasts(self.ctx))

    def _garden(self, key: str) -> art3d.Kit:
        return art3d.Kit(self.ctx, art3d.LOOKS[key], self.common())

    def garden(self, key: str) -> art3d.Kit:
        return self.ahead.get(("garden", key), lambda: self._garden(key))

    def _plot(self, i: int) -> art3d.Plot:
        return art3d.Plot(self.garden(garden_of(i)), COURSES[i], seed=i)

    def plot(self, i: int) -> art3d.Plot:
        return self.ahead.get(("course", i), lambda: self._plot(i))

    def ask(self, i: int, first: bool = False) -> None:
        """Have a course planted, and its garden painted if it isn't yet. ``first``: before everything else."""
        jobs = [("common", lambda: art3d.Common(self.ctx)), ("bits", lambda: Bits(self.ctx)), ("beasts", lambda: Beasts(self.ctx)),
                (("garden", garden_of(i)), lambda: self._garden(garden_of(i))), (("course", i), lambda: self._plot(i))]
        for name, make in reversed(jobs) if first else jobs:        # the last to push in is the first to be made
            self.ahead.ask(name, make, first)
        self._recent = [i, *(n for n in self._recent if n != i)]
        for old in self._recent[KEEP:]:
            if self.ahead.cancel(("course", old)):                  # nobody wants it any more
                self._recent.remove(old)
            elif self.ahead.ready(("course", old)):                 # (never wait for one that is still being planted)
                self.forget(old)

    def forget(self, i: int) -> None:
        plot = self.ahead.drop(("course", i))
        if plot is not None:
            plot.release()
        self._sent.discard(i)
        self._recent = [n for n in self._recent if n != i]

    def env(self, key: str):
        if key not in self._envs:
            self._envs[key] = art3d.environment(self.ctx, art3d.LOOKS[key])
        return self._envs[key]

    # ------------------------------------------------------------------ to the GPU, a little at a time
    def sent(self, i: int) -> bool:
        return i in self._sent

    def warm(self, i: int, seconds: float = 0.003, sky: bool = True) -> bool:
        """Send a course's pieces to the GPU, about ``seconds``' worth at a time; True once all of them are there.
        ``sky``: whether now is a good moment to work out a new garden's light, which can't be cut into slices."""
        if i in self._sent:
            return True
        key = garden_of(i)
        if not all(self.ahead.ready(n) for n in ("common", "bits", "beasts", ("garden", key), ("course", i))):
            return False
        whole = not self.ahead.threaded                         # all at once: tests and screenshots go by frames, not by seconds
        end = math.inf if whole else time.perf_counter() + seconds
        plot = self.plot(i)                                     # (made here and now when nothing is threaded)
        for thing in [*self.common().things(), *self.bits().pieces, *self.beasts().pieces, *self.garden(key).things(), *plot.things()]:
            if not thing.uploaded:
                thing.upload()
                if time.perf_counter() > end:
                    return False
        if key not in self._envs:
            if not sky:
                return False
            self.env(key)
            if not whole:
                return False
        self._sent.add(i)
        return True

    def release(self) -> None:
        for i in list(self._recent):
            self.forget(i)
        self.ahead.release()
        self.r.release()
        for env in self._envs.values():
            env.release()


def garden_of(i: int) -> str:
    """The garden a course is planted in."""
    return art3d.WORLDS[COURSES[i].world]


def roll(dx: float, dz: float, angle: float) -> np.ndarray:
    """The turn of a ball that has rolled towards (dx, dz)."""
    a = math.atan2(-dz, dx)
    return m3.rotate_y(a) @ m3.rotate_z(-angle) @ m3.rotate_y(-a)


def sunk(mb, drop_y: float) -> float:
    """How far below its place on the lawn the marble is (above it: less than nothing)."""
    if mb.state == "falling":
        return 7.0 * mb.fall_t ** 2
    if mb.state == "won":
        return min(CUP_DEEP, 6.0 * mb.exit_t ** 2)
    return -drop_y


class GardenView:
    """Draws one game, from the course select to the last results."""

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("marble_tilt.kit", lambda _ctx: Kit(host))
        self.r = self.kit.r
        self.ui_size = host.gfx.ui_size
        self.fx3d = Effects(23, game.app.settings["particles"])
        self.life = Life(29, game.app.settings["particles"])
        self.swing = Swing()
        self.trail: Trail | None = None
        self.hud, self.menu = Hud(self, host), Menu(self, host)
        self.show_hud = True
        self.last, self.dt = None, 1 / 60
        self.loaded = True                              # False while a course is still being made: the game waits
        self.shown: int | None = None                   # the course that stands there
        self.risen = 9.0                                # seconds since it came
        self.near = 0.0                                 # the camera: 0 as in the course select, 1 as in play
        self.tilt, self.left_over = (0.0, 0.0), (0.0, 0.0)
        self.cam, self.board = None, m3.identity()
        self._cameras: dict = {}
        self._fresh(None)

    def _fresh(self, marble) -> None:
        """A new marble, and a course as it was before anyone played it."""
        self.marble = marble
        self.at = None if marble is None else (marble.x, marble.z)
        self.turn, self.rate = m3.rotate_y(0.7) @ m3.rotate_x(0.5), (0.0, 0.0, 0.0)
        self.lit: dict = {}
        self.taken: dict = {}
        self.on = "stone"                               # what the marble rolls over
        self.home = self.flare = 0.0                    # how much the cup calls, and the northern lights blaze
        self.swing.fresh()

    @property
    def calm(self) -> bool:
        return self.game.reduced_motion

    # ------------------------------------------------------------------ courses, ready before they are needed
    def enter(self, i: int) -> None:
        """A course is being opened: the game waits for it if it isn't ready."""
        self.kit.ask(i, first=True)
        self.loaded = self.kit.warm(i, 0.0)
        self.hud.waited = 0.0

    def browse(self) -> None:
        """The course select is up."""
        self.kit.ask(self.game.sel, first=True)

    def ready_for(self, i: int) -> bool:
        """Whether a course can be opened without a wait."""
        self.kit.ask(i, first=True)
        return self.kit.warm(i, 0.012)

    def live(self, i: int) -> bool:
        """Whether the course select can show the garden itself (and not a picture of it)."""
        return self.kit.sent(i) or self.kit.warm(i, 0.006)

    def _ahead(self) -> None:
        """The course after this one, while this one is played."""
        if not self.kit.ahead.threaded:
            return                                      # tests and screenshots make things when they are needed
        n = self.game.idx + 1
        if n < len(COURSES):
            self.kit.ask(n)
            self.kit.warm(n, 0.0015, sky=self.game.phase != "run")

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g, fx = self.game, self.fx3d
        course, look = g.course if g.screen == "play" else None, None
        if course is not None:
            look = art3d.LOOKS[art3d.WORLDS[course.world]]
        if kind == "gem":
            self.taken[kw["cell"]] = 0.0
            fx.gem((*self._spot(kw["cell"], 0.4),))
        elif kind == "flag":
            fx.flag(self._spot(kw["cell"], 0.12))
        elif kind == "pad":
            fx.pad(self._spot(kw["cell"], 0.08), course.pads[kw["cell"]])
        elif kind == "bump":
            x, z = kw["at"]
            i = min(range(len(g.marble.bumpers)), key=lambda k: math.dist((g.marble.bumpers[k].x, g.marble.bumpers[k].z), (x, z)))
            dx, dz = x - g.marble.x, z - g.marble.z
            far = max(math.hypot(dx, dz), 1e-6)
            self.swing.bounce(i, dx / far, dz / far)
            fx.bump(self._place(x, z, 0.34))
        elif kind == "hit":
            touch = physics.touching(course, g.marble.x, g.marble.z)
            if touch is not None:
                x, z, hedge = touch
                dx, dz = (x - g.marble.x) / physics.R, (z - g.marble.z) / physics.R
                self.swing.knock(dx, dz, min(1.0, kw["power"] / 8.0) * (0.6 if hedge else 1.0))
                if kw["power"] > 2.4:
                    fx.hit(self._place(x, z, 0.26 if hedge else 0.12), kw["power"], [c for c, _n in look.hedge] if hedge else None, (-dx, -dz))
        elif kind == "land":
            self.swing.drop(0.8 * kw["k"])
            x, y, z = self._place(g.marble.x, g.marble.z, 0.04)
            fx.land((x, y, z), [c for c, _n in look.grass], kw["k"])
            if self.trail is not None:
                self.trail.stamp(x, z, 1.5, 0.8 * kw["k"])
        elif kind == "fall":
            self.swing.drop(-0.7)                       # it is lighter, all of a sudden
            fx.fall(self._spot(kw["cell"], 0.03), [c for c, _n in look.grass])
        elif kind == "exit":
            self.swing.drop(0.7)
            fx.cup(self._spot(course.exit, 0.1), [f[0] for f in look.flowers])
        elif kind == "heard":
            self._heard(kw["what"])
        elif kind == "locked":
            self.menu.refuse(kw["course"])
        self.hud.event(kind, **kw)

    def _heard(self, what: str) -> None:
        """Something far off was heard, and some of it can be seen."""
        if self.calm or self.shown is None or not self.kit.sent(self.shown):
            return
        self.life.passing(what)
        plot = self.kit.plot(self.shown)
        if what in ("mt_slip", "mt_apple") and plot.course.walls:
            walls = sorted(plot.course.walls)
            x, z = plot.plan.at(walls[int(self.fx3d.rng.integers(len(walls)))])
            self.fx3d.slip((x, art3d.gd.HEDGE_H, z), ((240, 246, 255), (222, 232, 250)) if what == "mt_slip" else pale([c for c, _n in plot.look.hedge]))
        elif what == "mt_lights":
            self.flare = 1.0

    @staticmethod
    def haze(i: int) -> tuple:
        """The colour of the distance round course ``i``."""
        colour, _much, bright = art3d.LOOKS[garden_of(i)].haze
        return tuple(min(255, int(v * min(1.0, bright))) for v in colour)

    def _place(self, x: float, z: float, y: float) -> tuple:
        """The game's coordinates in the garden's own frame."""
        c = self.game.course
        return x - c.w / 2, y, z - c.h / 2

    def _spot(self, cell, y: float) -> tuple:
        return self._place(*physics.centre(cell), y)

    def screen(self, x: float, z: float, y: float = 0.0) -> tuple | None:
        """Where a point of the course is in the picture, in UI pixels."""
        if self.cam is None:
            return None
        w, h = self.ui_size
        q = self.cam.projection(w / h) @ self.cam.view() @ self.board @ np.array([*self._place(x, z, y), 1.0])
        return ((q[0] / q[3] * 0.5 + 0.5) * w, (0.5 - q[1] / q[3] * 0.5) * h)

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last is None else max(0.0, min(0.1, g.time - self.last))
        self.last, self.dt = g.time, dt
        if g.screen == "select":
            self.menu.draw(gfx, dt)
            return
        if not self.loaded:
            self.loaded = self.kit.warm(g.idx, 0.012)
            if not self.loaded:
                self.hud.loading(gfx, dt)
                return
        self._play(gfx, dt)
        self.hud.draw(gfx, dt)
        self._ahead()

    def release(self) -> None:
        """The game is over and gone (the gardens stay for the next one)."""
        self.fx3d.clear()
        self.life.clear(None)
        if self.trail is not None:
            self.kit.r.tread = None
            self.trail.release()
            self.trail = None

    # ------------------------------------------------------------------ the camera
    def camera(self, i: int, near: float) -> Camera:
        """Between where the course select watches from (0) and where you play (1)."""
        w, h = self.ui_size
        key = (i, round(w / h, 4))
        if key not in self._cameras:
            c = COURSES[i]
            a, b = art3d.camera(c, w / h, self.menu.stage()), art3d.camera(c, w / h)
            self._cameras = {k: v for k, v in self._cameras.items() if k[1] == key[1]}
            self._cameras[key] = tuple(np.array(v, np.float64) for v in (a.position, a.target, b.position, b.target))
        p0, t0, p1, t1 = self._cameras[key]
        k = ease(near)
        return Camera(position=tuple(p0 + (p1 - p0) * k), target=tuple(t0 + (t1 - t0) * k), fov=art3d.FOV, near=1.0, far=260.0)

    # ------------------------------------------------------------------ the garden
    def _stand(self, i: int, near: float) -> art3d.Plot:
        """The course that is up. A new one rises through the clouds, seen from where it is wanted."""
        plot = self.kit.plot(i)
        if self.shown != i:
            self.shown, self.risen, self.near = i, 0.0, near
            self.fx3d.clear()
            self.swing.still()
            self.life.clear(plot)
            if self.trail is not None:
                self.trail.release()
            self.trail = Trail(self.kit.ctx, plot.course, plot.look.springs, plot.look.trail)
        return plot

    def _play(self, gfx, dt: float) -> None:
        g = self.game
        mb = g.marble
        plot = self._stand(g.idx, 1.0)
        self.near = 1.0 if self.calm else min(1.0, self.near + dt / 0.75)
        if mb is not self.marble:                       # a new start: the garden swings level, it doesn't jump
            self._fresh(mb)
            self.left_over = (self.tilt[0] - mb.tilt[0], self.tilt[1] - mb.tilt[1]) if self.risen > 0 else (0.0, 0.0)
        self.left_over = tuple(damp(v, 0.0, 9, dt) for v in self.left_over)
        self.tilt = (mb.tilt[0] + self.left_over[0], mb.tilt[1] + self.left_over[1])
        self.swing.update(dt, mb.tilt, self.calm)
        was = self.at
        self._follow(mb, dt)
        for f in mb.flags_seen:
            self.lit[f] = 1.0 if self.calm else min(1.0, self.lit.get(f, 0.0) + dt / OPEN)
        self.taken = {c: k + dt / TAKE for c, k in self.taken.items() if k < 1.0 and not self.calm}
        on_lawn = mb.state == "play" and g.drop_y <= 0
        x, _y, z = self._place(mb.x, mb.z, 0.0)
        speed = (mb.vx, mb.vz) if on_lawn else (0.0, 0.0)
        self._wet(mb, on_lawn, speed, dt)
        self.trail.update(dt)
        if on_lawn:
            back = self._place(*was, 0.0) if math.dist(was, self.at) < 1.0 else (x, 0.0, z)
            self.trail.roll((back[0], back[2]), (x, z))
        self.fx3d.update(dt, (x, 0.0, z), speed if self._grass_at((int(mb.x), int(mb.z))) else (0.0, 0.0), [c for c, _n in plot.look.grass])
        self.life.update(dt, (x, z) if on_lawn else None, self.calm)
        last = not mb.gems and bool(g.course.gems) and mb.state != "won"
        self.home = float(last) if self.calm else damp(self.home, float(last), 4, dt)
        if self.home > 0.5 and not self.calm:
            self.fx3d.call(dt, self._spot(g.course.exit, 0.05))
        down = sunk(mb, g.drop_y)
        spot = 0.0 if down > 0 else 1.0 / (1.0 + 3.0 * abs(down))
        rx, rz = rattle(mb.exit_t) if mb.state == "won" and not self.calm else (0.0, 0.0)
        self.scene(gfx, plot, self.camera(g.idx, self.near), self.tilt, mb, (art3d.marble_at(plot.plan, mb.x + rx, mb.z + rz, down), self.turn, spot), dt)

    def _wet(self, mb, rolls: bool, speed, dt: float) -> None:
        """Into the stream, through it, and out."""
        on = physics.ground(self.game.course, mb.x, mb.z) if rolls else "stone"
        x, _y, z = self._place(mb.x, mb.z, 0.0)
        if on == "water":
            if self.on != "water":
                self.fx3d.splash((x, art3d.gd.WATER_Y + 0.02, z), min(1.0, math.hypot(*speed) / 6.0), speed)
            self.fx3d.wade(dt, x, z, speed)
        self.on = on

    def _grass_at(self, cell, room: int = 0) -> bool:
        """Whether there is nothing but lawn at a cell (and for ``room`` cells round it)."""
        c = self.game.course
        busy = (c.ramps, c.pads, c.flags, c.holes, c.walls, (c.start, c.exit))
        near = [(cell[0] + dx, cell[1] + dz) for dx in range(-room, room + 1) for dz in range(-room, room + 1)]
        return not any(q in some for q in near for some in busy)

    def _follow(self, mb, dt: float) -> None:
        """Turn the marble by as much as it has rolled; in the air it goes on as it was."""
        dx, dz = mb.x - self.at[0], mb.z - self.at[1]
        self.at = (mb.x, mb.z)
        far = math.hypot(dx, dz)
        if mb.state == "play" and far < 1.0:            # (further, and it was put back at a checkpoint)
            self.rate = (dx / far, dz / far, far / physics.R / dt) if far > 1e-7 and dt > 0 else (0.0, 0.0, 0.0)
        ux, uz, fast = self.rate
        if fast > 0 and dt > 0:
            t = np.asarray(roll(ux, uz, fast * dt) @ self.turn, np.float64)
            x = t[:3, 0] / np.linalg.norm(t[:3, 0])     # kept square, however long it rolls
            y = t[:3, 1] - x * (x @ t[:3, 1])
            y /= np.linalg.norm(y)
            t[:3, 0], t[:3, 1], t[:3, 2] = x, y, np.cross(x, y)
            self.turn = t

    def preview(self, gfx, i: int, marble, t: float, dt: float) -> None:
        """The course select's garden: nobody plays it, it only rocks a little."""
        plot = self._stand(i, 0.0)
        self.near = 0.0 if self.calm else max(0.0, self.near - dt / 0.75)
        if marble is not self.marble:
            self._fresh(marble)
        self.tilt = (0.0, 0.0) if self.calm else (0.6 * math.sin(t * 0.9), 0.5 * math.cos(t * 0.7))
        self.fx3d.update(dt)
        self.swing.update(dt, (0.0, 0.0), self.calm)
        self.trail.update(dt)
        self.life.update(dt, None, self.calm)
        self.home = 0.0
        self.scene(gfx, plot, self.camera(i, self.near), self.tilt, marble, (art3d.marble_at(plot.plan, marble.x, marble.z), self.turn, 1.0), dt)

    def scene(self, gfx, plot: art3d.Plot, cam: Camera, tilt, mb, marble, dt: float) -> None:
        """One picture of a garden: the country, the clouds, the course and the marble."""
        t = 0.0 if self.calm else self.game.time
        self.risen += dt
        self.flare = max(0.0, self.flare - dt / 3.2)
        up = 0.0 if self.calm else -DEEP * (1.0 - ease(self.risen / RISE)) ** 2
        (dx, dy, dz), (ox, oz) = ((0.0, 0.0, 0.0), (0.0, 0.0)) if self.calm else (self.swing.place(t), self.swing.lean())
        board = m3.translate(dx, up + dy, dz) @ art3d.lean((tilt[0] + ox) * art3d.TILT, (tilt[1] + oz) * art3d.TILT)
        self.cam, self.board = cam, board
        self.shoot(gfx, plot, cam, board, t, mb, marble)

    def shoot(self, gfx, plot: art3d.Plot, cam: Camera, board, t: float, mb, marble) -> None:
        """Take the picture."""
        r, kit = self.r, self.kit
        env = kit.env(plot.look.key)
        frame = gfx.frame(4)
        frame.post = {**DEFAULT_POST, **art3d.POST, **plot.look.post}       # the frame is everybody's: start from its own look
        far = float(np.linalg.norm(cam.position))
        r.shadow_near, r.shadow_distance = far - 12.0, far + 13.0
        flare = 0.8 * math.sin(math.pi * min(1.0, self.flare)) if self.flare > 0 else 0.0
        r.begin(cam, env, lights=plot.lights(board, t, self.home, flare) + self.fx3d.lights(board), fog=None, time=t)
        bend = self.swing.bend()
        r.wind = (0.0, 0.0) if self.calm else plot.look.wind
        r.lean = (bend[0] * 2.4, bend[1] * 2.4)
        r.tread = None
        if self.trail is not None and self.trail.tex is not None:
            self.trail.send()
            r.tread = (self.trail.tex, self.trail.place)
        plot.kit.draw_sky(r, cam, t, aspect=self.ui_size[0] / self.ui_size[1])
        plot.draw(r, board, t, gems=mb.gems, lit=self.lit, marble=marble, sun=env.sun, bumpers=[self._stool(i, b) for i, b in enumerate(mb.bumpers)], taken=self.taken, bend=bend, home=self.home)
        if self.trail is not None:
            self.trail.draw(r, board)
        bits = kit.bits()
        self.fx3d.draw(r, bits, cam, board)
        if not self.calm:
            self.life.draw(r, kit.beasts(), bits.card, bits.spark, cam, board)
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)

    def _stool(self, i: int, b) -> tuple:
        """A toadstool as it is drawn: where it is, how flat, and which way it leans."""
        if self.calm:
            return b.x, b.z, 0.0, (0.0, 0.0)
        flat, (dx, dz) = self.swing.stool(i)
        ix, iz = self.swing.into(b)
        return b.x, b.z, flat, (dx + ix, dz + iz)

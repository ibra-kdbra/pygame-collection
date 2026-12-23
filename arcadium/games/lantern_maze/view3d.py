"""Lantern Maze drawn by the engine: the halls in stone, the lantern in your hand, the crystals and the portal.

The view only reads the game's state; the rules stay in ``game.py`` and are the same in both windows. Moments it should
react to (a crystal picked up, the portal reached, the next floor) arrive through ``event``.

The light is the game's own: the lantern shines exactly as far as ``light_radius`` says, and everything else about it
(the flame, the oil in the glass) follows the same number of percent.

Nothing is made while you walk. ``Kit`` belongs to the window: it makes the pieces, and builds the next floor out of
them, on a background thread. A floor that isn't ready yet only keeps the portal's light up a little longer.
"""

from __future__ import annotations

import math
import time

from ...core.tween import clamp
from ...engine import math3d as m3
from ...engine.ahead import Ahead
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import Renderer3D
from . import art3d, cast3d
from .art3d import CELL
from .effects3d import FLY, Bits, Effects
from .hud3d import Hud, ease
from .maze import is_dim_floor

CRYSTAL_Y = 1.05                # how high a crystal floats
DIVE = 0.72                     # seconds from the portal's step to the middle of its light
INSIDE = 0.34                   # how near the middle that is, in metres
SET = ("lantern", "crystals", "portal", "bits")


class Kit:
    """What every game shares for as long as the window is open, made ahead of time."""

    def __init__(self, host):
        self.ctx = host.ctx
        self.ahead = Ahead(threaded=not host.headless)
        self.r = r = Renderer3D(host.ctx, (1280, 720), shadow_size=16, cascades=0)      # there is no sun down here
        r.ssao_radius = 0.3
        self.art = art3d.Kit(host.ctx)
        self._env = None
        self._sent: set = set()                                 # floors whose every piece is on the GPU
        self._asked: set = set()
        self.runs = 0                                           # games started: each has floors of its own

    # ------------------------------------------------------------------ things, by name
    def _make(self, name):
        return {"lantern": lambda: cast3d.Lantern(self.ctx), "crystals": lambda: cast3d.Crystals(self.ctx), "bits": lambda: Bits(self.ctx),
                "portal": self._portal}[name]

    def _portal(self):
        with self.art.lock:
            step = self.art.picture("slate")
        return cast3d.Portal(self.ctx, step)

    def get(self, name):
        return self.ahead.get(name, self._make(name))

    def ask(self, floor: tuple, make) -> None:
        """Have a floor built: ``make()`` gives its level. ``floor`` is its name: (which run, which floor)."""
        def build():
            level = make()
            return art3d.Halls(self.art, level, art3d.place_for(level.floor, level.dim))

        self._asked.add(floor)
        self.ahead.ask(("floor", *floor), build)
        for name in SET:
            self.ahead.ask(name, self._make(name))

    def halls(self, floor: tuple) -> art3d.Halls:
        return self.ahead.get(("floor", *floor))

    def keep(self, run: int, floors: tuple = ()) -> None:
        """Forget every floor of a run but these. (They are only lists: the pieces stay for the next ones.)"""
        for floor in [f for f in self._asked if f[0] == run and f[1] not in floors]:
            self.ahead.drop(("floor", *floor))
            self._asked.discard(floor)
            self._sent.discard(floor)

    @property
    def env(self):
        if self._env is None:
            self._env = art3d.dark(self.ctx)
        return self._env

    # ------------------------------------------------------------------ to the GPU, a little at a time
    def warm(self, floor: tuple, seconds: float = 0.003) -> bool:
        """Send a floor's pieces to the GPU, about ``seconds``' worth at a time; True once all of them are there."""
        if floor in self._sent:
            return True
        if not all(self.ahead.ready(n) for n in (("floor", *floor), *SET)):
            return False
        whole = not self.ahead.threaded                         # all at once: tests and screenshots go by frames, not by seconds
        end = math.inf if whole else time.perf_counter() + seconds
        for thing in self._things(self.halls(floor)):
            if not thing.uploaded:
                thing.upload()
                if time.perf_counter() > end:
                    return False
        if self._env is None:
            self.env                                            # noqa: B018 - paints the dark and works out its light
            if not whole:
                return False
        self._sent.add(floor)
        return True

    def _things(self, halls):
        """Every mesh and picture needed to show a floor."""
        for name in SET:
            thing = self.get(name)
            yield from thing.pieces
            for mat in vars(thing).values():
                if hasattr(mat, "base_color_tex"):
                    yield from art3d.pictures(mat)
        for part, mat, *_ in halls.batches:
            yield part
            yield from art3d.pictures(mat)

    def release(self) -> None:
        self.ahead.release()
        self.art.release()
        self.r.release()
        if self._env is not None:
            self._env.release()


class MazeView:
    """Draws one game, from the first floor to the lantern going out."""

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("lantern_maze.kit", lambda _ctx: Kit(host))
        self.r = self.kit.r
        self.ui_size = host.gfx.ui_size
        self.hud = Hud(self, host)
        self.show_hud = True
        self.fx3d = Effects(17, game.app.settings["particles"])
        self.kit.runs += 1
        self.run = self.kit.runs
        self.last, self.dt = None, 1 / 60
        self.floor = game.floor                         # the floor that is shown
        self.halls: art3d.Halls | None = None
        self.back = 0.0                                 # how far the lantern is drawn in
        self.pace = 0.0
        self.entered = None                             # where the explorer stood when the portal took them
        self.tris = 0
        self.flame = (0.0, 1.4, 0.0)
        self._ask(self.floor)
        self.loaded = self.kit.warm(self._name(self.floor), seconds=0.0)
        if self.loaded:
            self._ask(self.floor + 1)

    @property
    def calm(self) -> bool:
        return self.game.reduced_motion

    # ------------------------------------------------------------------ floors
    def _name(self, floor: int) -> tuple:
        return (self.run, floor)

    def _ask(self, floor: int) -> None:
        self.kit.ask(self._name(floor), lambda: self.game.level_for(floor))

    def ready_for(self, floor: int) -> bool:
        """Whether a floor can be walked into without a wait."""
        self._ask(floor)
        return self.kit.warm(self._name(floor), 0.012)

    def _floors(self) -> None:
        """Follow the game to its floor, and send the next one ahead."""
        kit, now = self.kit, self.game.floor
        if self.halls is None or self.floor != now:
            self._ask(now)
            self.halls = kit.halls(self._name(now))
            if self.floor != now:
                kit.keep(self.run, (now, now + 1))
                self.fx3d.clear()
            self.floor, self.back = now, art3d.drawn_in(self.halls.level, self.game.px, self.game.py, self.game.ang)
            self._ask(now + 1)
        elif kit.ahead.threaded:
            kit.warm(self._name(now + 1), 0.0015)

    @property
    def place(self) -> art3d.Place:
        g = self.game
        return art3d.place_for(g.floor, is_dim_floor(g.floor))

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g = self.game
        if kind == "crystal":
            x, y, big = kw["at"]
            self.fx3d.take(big, (x * CELL, CRYSTAL_Y, y * CELL), x + y, self.calm)
        elif kind == "portal":
            self.entered = (g.px, g.py, g.ang)
        elif kind == "floor":
            self.entered = None
        self.hud.event(kind, **kw)

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last is None else max(0.0, min(0.1, g.time - self.last))
        self.last, self.dt = g.time, dt
        if not self.loaded:
            self.loaded = self.kit.warm(self._name(g.floor), seconds=0.012)
            if not self.loaded:
                self.hud.loading(gfx, dt)
                return
        self._floors()
        self._scene(gfx, dt)
        self.hud.draw(gfx, dt)

    def release(self) -> None:
        """The game is over and gone (the pieces stay for the next one)."""
        self.fx3d.clear()
        self.kit.keep(self.run)

    # ------------------------------------------------------------------ where the explorer is
    def stand(self) -> tuple:
        """The eye: x and y in the maze, the way it looks, how much it bobs, and how high it is."""
        g = self.game
        if self.entered is not None and not self.calm:          # drawn into the middle of the portal, turning to face it
            ex, ey = g.level.exit_pos()
            x, y, ang = self.entered
            dx, dy = ex - x, ey - y
            far = math.hypot(dx, dy)
            k = ease(min(1.0, g.state_t / DIVE) ** 1.4)
            if far > 1e-3:
                keep = max(0.0, 1.0 - k) * (1.0 - INSIDE / CELL / far) + INSIDE / CELL / far if far * CELL > INSIDE else 1.0
                turn = (math.atan2(dy, dx) - ang + math.pi) % math.tau - math.pi
                x, y, ang = ex - dx * keep, ey - dy * keep, ang + turn * ease(min(1.0, g.state_t / 0.42))
            return x, y, ang, 0.0, art3d.EYE + (cast3d.CORE_Y - art3d.EYE) * k
        if self.calm:
            return g.px, g.py, g.ang, 0.0, art3d.EYE
        ox, _oy = g.shake.offset
        ang, bob = g.ang + ox * 0.0008, 0.028 * math.sin(g.walk_phase) * self.pace
        if not g.started:                                       # looking about while nobody has moved yet
            ang, bob = ang + 0.18 * math.sin(g.time * 0.6), 0.008 * math.sin(g.time * 1.4)
        return g.px, g.py, ang, bob, art3d.EYE

    def _burning(self) -> float:
        """How much flame there is, besides what the oil allows: 1, and less as it goes out."""
        g = self.game
        if g.state != "dying":
            return 1.0
        if g.state_t > 1.0 and (g.state_t >= 1.2 or int(g.state_t * 14) % 2):
            return 0.0                                          # it catches once or twice more, then it is out
        return max(0.0, 1.0 - g.state_t / 1.3)

    # ------------------------------------------------------------------ the scene
    def _put(self, pieces, at) -> None:
        for part, mat, m, tint in pieces:
            self.r.draw(part, mat, at @ m, **({} if tint is None else {"tint": tint}))

    def _scene(self, gfx, dt: float) -> None:
        g, r, kit, halls, place = self.game, self.r, self.kit, self.halls, self.place
        t = 0.0 if self.calm else g.time
        aspect = gfx.size[0] / max(1, gfx.size[1])
        fov = art3d.lens(aspect)
        pace = clamp(abs(g.fwd_v) / 3.0 + abs(g.str_v) / 2.4 * 0.5) if g.started and g.state == "play" else 0.0
        self.pace += (pace - self.pace) * min(1.0, dt * 9)
        x, y, ang, bob, height = self.stand()
        cam = art3d.camera(x, y, ang, bob, fov=fov, height=height)
        # the lantern is drawn in quickly when a wall comes near, and held out again at leisure
        want = art3d.drawn_in(halls.level, x, y, ang)
        self.back += (want - self.back) * min(1.0, dt * (24 if want > self.back else 7))
        held, self.flame = art3d.carry(x, y, ang, bob, back=self.back)
        burning = self._burning()
        flick = 1.0 if self.calm else 1 + 0.02 * math.sin(t * 9.1) + 0.012 * math.sin(t * 23.7)
        lights = art3d.lamp(place, self.flame, g.light_radius() * CELL, flick * burning) if burning > 0 else []
        # what shows of the crystals and the portal
        ex, ey = g.level.exit_pos()
        near = halls.see(x, y)
        cell = lambda cx, cy: int(cy) * g.level.gw + int(cx)  # noqa: E731
        portal = bool(near[cell(ex, ey)])
        spills = not g.hard and halls.lit_by_portal(x, y)
        if spills or portal:
            lights.append(art3d.portal_light(ex, ey, inside=g.hard))
        shown = [c for c in g.crystals if near[cell(c[0], c[1])]]
        lights += [art3d.crystal_light(*c) for c in shown] + self.fx3d.lights()
        env = kit.env
        frame = gfx.frame(4)
        frame.post = dict(DEFAULT_POST)                         # the frame is everybody's: start from its own look
        art3d.set_place(env, r, frame, place)
        r.begin(cam, env, lights=lights, fog=None, time=t)
        self.tris = halls.draw(r, x, y, ang, spread=art3d.spread(aspect, fov), portal=spills)
        gems = kit.get("crystals")
        for cx, cy, kind in shown:
            self._put(gems.pose(kind, t, cx + cy), m3.translate(cx * CELL, CRYSTAL_Y, cy * CELL))
        if portal or spills:
            opening = ease(g.state_t / 0.3) if self.entered is not None and not self.calm else 0.0
            self._put(kit.get("portal").pose(t, opening=opening, toward=(math.cos(ang), math.sin(ang))), m3.translate(ex * CELL, 0, ey * CELL))
        dive = self.entered is not None and not self.calm
        if not dive or g.state_t < 0.3:
            swing, sway = (0.05 * math.sin(g.walk_phase) * self.pace, 0.035 * math.sin(g.walk_phase * 0.5) * self.pace) if not self.calm else (0.0, 0.0)
            self._put(kit.get("lantern").pose(g.fuel / 100.0, t, swing=swing, sway=sway, lit=burning), held)
        fx = self.fx3d
        fx.update(dt, cam.position, self.flame, lambda px, pz: g.level.open(int(px / CELL), int(pz / CELL)),
                  (ex * CELL, 0.0, ey * CELL) if portal and not self.calm else None)
        for f in fx.flying:
            k = 1.0 - 0.8 * (f[3] / FLY)
            self._put(gems.pose(f[0], t, f[1]), m3.translate(*fx.at(f, self.flame)) @ m3.scale(k))
        if not self.calm:
            fx.draw(r, kit.get("bits"), cam, self.flame, place.lamp, burning)
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)

    def portal_in_sight(self) -> bool:
        """Whether the portal itself is in the picture, or would be but for a pillar."""
        g, h = self.game, self.halls
        ex, ey = g.level.exit_pos()
        me = int(ey) * g.level.gw + int(ex)
        w, hh = self.ui_size
        return h is not None and bool(h.see(g.px, g.py)[me] and h.in_view(g.px, g.py, g.ang, art3d.spread(w / hh, art3d.lens(w / hh)))[me])

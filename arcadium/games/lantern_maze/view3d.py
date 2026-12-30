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
from .life3d import Beasts, Life
from .maze import is_dim_floor
from .motion3d import Motion

CRYSTAL_Y = 1.05                # how high a crystal floats
DIVE = 0.72                     # seconds from the portal's step to the middle of its light
INSIDE = 0.34                   # how near the middle that is, in metres
LIGHTING = 0.85                 # seconds the wick takes to catch, on the first floor
SET = ("lantern", "crystals", "portal", "bits", "beasts")


class Kit:
    """What every game shares for as long as the window is open, made ahead of time."""

    def __init__(self, host):
        self.ctx = host.ctx
        self.ahead = Ahead(threaded=not host.headless)
        self.r = r = Renderer3D(host.ctx, (1280, 720), shadow_size=16, cascades=0)      # there is no sun down here
        r.depth_first = True                         # (walls behind walls)
        r.ssao_radius = 0.3
        self.art = art3d.Kit(host.ctx)
        self._env = None
        self._sent: set = set()                                 # floors whose every piece is on the GPU
        self._asked: set = set()
        self.runs = 0                                           # games started: each has floors of its own

    # ------------------------------------------------------------------ things, by name
    def _make(self, name):
        return {"lantern": lambda: cast3d.Lantern(self.ctx), "crystals": lambda: cast3d.Crystals(self.ctx), "bits": lambda: Bits(self.ctx),
                "beasts": lambda: Beasts(self.ctx), "portal": self._portal}[name]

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
        self.life = Life(23, game.app.settings["particles"])
        self.motion = Motion()
        self.awake: dict = {}                           # crystal -> [how far it has woken, how far it has turned since]
        self.portal_t = self.pulse = 0.0                # the portal's own time, and its breath of light as it calls
        self.drip_t = self.smoke_t = 0.0
        self.kit.runs += 1
        self.run = self.kit.runs
        self.last, self.dt = None, 1 / 60
        self.floor = game.floor                         # the floor that is shown
        self.halls: art3d.Halls | None = None
        self.back = 0.0                                 # how far the lantern is drawn in
        self.arriving = False                           # out of the portal's light in a moment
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
                self.life.clear()
                self.awake.clear()
            self.floor, self.back = now, art3d.drawn_in(self.halls.level, self.game.px, self.game.py, self.game.ang)
            self._ask(now + 1)
        elif kit.ahead.threaded:
            kit.warm(self._name(now + 1), 0.0015)

    @property
    def place(self) -> art3d.Place:
        g = self.game
        return art3d.place_for(g.floor, is_dim_floor(g.floor))

    def dry(self, x: float, y: float) -> bool:
        """Whether there is a stone clear of the water under this spot."""
        return self.halls is not None and (int(x), int(y)) in self.halls.dry

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g = self.game
        calm, fx, body = self.calm, self.fx3d, self.motion
        if kind == "crystal":
            x, y, big = kw["at"]
            fx.take(big, (x * CELL, CRYSTAL_Y, y * CELL), x + y, calm)
            body.lift(1.0 + 0.4 * big)
        elif kind == "portal":
            self.entered = (g.px, g.py, g.ang)
            self.arriving = not calm
            if not calm:
                ex, ey = g.level.exit_pos()
                fx.rush((ex * CELL, cast3d.CORE_Y, ey * CELL))
        elif kind == "floor":
            self.entered = None
        elif kind == "hum":
            self.pulse = 1.0
        elif calm:
            pass
        elif kind == "step":
            body.step(kw["side"], kw["speed"])
            if self.place.water and not self.dry(g.px, g.py):
                fx.ripple(g.px * CELL, g.py * CELL, 3.4, 0.55 + 0.45 * kw["speed"], 1.5)
        elif kind == "bump":
            self._bumped(kw["speed"])
        elif kind == "low":
            fx.embers(self.flame, 8)
        elif kind == "out":
            fx.embers(self.flame, 14)
        self.hud.event(kind, **kw)

    def _bumped(self, speed: float) -> None:
        g = self.game
        go = max(1e-6, math.hypot(g.fwd_v, g.str_v))
        ahead, right = g.fwd_v / go, g.str_v / go
        self.motion.bump(speed, ahead, right)
        c, s = math.cos(g.ang), math.sin(g.ang)
        wx, wz = c * ahead - s * right, s * ahead + c * right
        far = 0.0                                               # as far as the wall is
        while far < 0.6 and g.level.open(int(g.px + wx * far), int(g.py + wz * far)):
            far += 0.05
        self.fx3d.scuff(((g.px + wx * (far - 0.04)) * CELL, 1.25, (g.py + wz * (far - 0.04)) * CELL), (-wx, 0.15, -wz))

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
        """Where the explorer stands and looks: x and y in the maze, the angle, and how high the eye is."""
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
            return x, y, ang, art3d.EYE + (cast3d.CORE_Y - art3d.EYE) * k
        if self.calm:
            return g.px, g.py, g.ang, art3d.EYE
        ang = g.ang + g.shake.offset[0] * 0.0008
        if not g.started:                                       # looking about while nobody has moved yet
            ang += 0.18 * math.sin(g.time * 0.6)
        return g.px, g.py, ang, art3d.EYE

    def _burning(self) -> float:
        """How much flame there is, besides what the oil allows: 1, less as it is lit, and less as it goes out."""
        g = self.game
        if g.state != "dying":
            k = min(1.0, g.awake / LIGHTING)
            return 1.0 if self.calm or k >= 1.0 else k * k * (3 - 2 * k) * (1.0 + 0.25 * math.sin(k * 21.0) * (1.0 - k))
        if g.state_t > 1.0 and (g.state_t >= 1.2 or int(g.state_t * 14) % 2):
            return 0.0                                          # it catches once or twice more, then it is out
        return max(0.0, 1.0 - g.state_t / 1.3)

    def _move(self, dt: float, ang: float) -> None:
        """The body and the lantern go on by ``dt``."""
        g, body = self.game, self.motion
        if self.calm:
            body.still()
            return
        going = g.started and g.state == "play"
        body.shake(clamp(min((g.state_t - 0.36) / 0.08, (0.86 - g.state_t) / 0.12)) if g.state == "dying" else 0.0)
        body.update(dt, ang, g.fwd_v if going else 0.0, g.str_v if going else 0.0)
        if body.creak and self.entered is None:
            g.hear("lm_bail", 0.35 + 0.45 * body.creak, 0.92 + 0.16 * body.creak, pan=0.25)

    # ------------------------------------------------------------------ the scene
    def _put(self, pieces, at) -> None:
        for part, mat, m, tint in pieces:
            self.r.draw(part, mat, at @ m, **({} if tint is None else {"tint": tint}))

    def _scene(self, gfx, dt: float) -> None:
        g, r, kit, halls, place = self.game, self.r, self.kit, self.halls, self.place
        t = 0.0 if self.calm else g.time
        aspect = gfx.size[0] / max(1, gfx.size[1])
        fov = art3d.lens(aspect)
        x, y, ang, height = self.stand()
        body = self.motion
        if self.arriving and self.entered is None:              # out of the light, on to the next floor
            self.arriving = False
            body.still()
            body.land()
            self.fx3d.spill((x * CELL, height, y * CELL), ang)
        self._move(dt, ang)
        bob = 0.0
        if self.entered is None and not self.calm:
            ahead, right, bob = body.eye(g.walk_phase, t)
            c, s = math.cos(ang), math.sin(ang)
            x, y = x + (c * ahead - s * right) / CELL, y + (s * ahead + c * right) / CELL
        cam = art3d.camera(x, y, ang, bob, fov=fov, height=height)
        # the lantern is drawn in quickly when a wall comes near, and held out again at leisure
        want = art3d.drawn_in(halls.level, x, y, ang)
        self.back += (want - self.back) * min(1.0, dt * (24 if want > self.back else 7))
        swing, sway, *rush = body.hang(t)
        held, self.flame = art3d.carry(x, y, ang, bob, back=self.back, off=(0.0, 0.0, 0.0) if self.calm else body.hand(t), swing=swing, sway=sway)
        burning = self._burning()
        flick = 1.0 if self.calm else 1 + 0.02 * math.sin(t * 9.1) + 0.012 * math.sin(t * 23.7)
        lights = art3d.lamp(place, self.flame, g.light_radius() * CELL, flick * burning) if burning > 0 else []
        # what shows of the crystals and the portal
        ex, ey = g.level.exit_pos()
        near = halls.see(x, y)
        cell = lambda cx, cy: int(cy) * g.level.gw + int(cx)  # noqa: E731
        portal = bool(near[cell(ex, ey)])
        spills = not g.hard and halls.lit_by_portal(x, y)
        self.pulse = 0.0 if self.calm else self.pulse * math.exp(-2.6 * dt)
        if not self.calm:                                       # the nearer you are, the faster its rings go round
            self.portal_t += dt * (1.0 + 1.8 * clamp(1.0 - math.hypot(ex - x, ey - y) / 5.0) ** 1.5)
        breath = self.pulse * (0.4 + 0.6 * g.exit_close)
        if spills or portal:
            lights.append(art3d.portal_light(ex, ey, 1.0 + 0.3 * breath, inside=g.hard))
        shown = [c for c in g.crystals if near[cell(c[0], c[1])]]
        woken = [self._wake(c, x, y, dt) for c in shown]
        lights += [art3d.crystal_light(*c, 1.0 + 0.4 * w) for c, (w, _turned) in zip(shown, woken, strict=True)] + self.fx3d.lights()
        env = kit.env
        frame = gfx.frame(4)
        frame.post = dict(DEFAULT_POST)                         # the frame is everybody's: start from its own look
        art3d.set_place(env, r, frame, place)
        r.begin(cam, env, lights=lights, fog=None, time=t)
        self.tris = halls.draw(r, x, y, ang, spread=art3d.spread(aspect, fov), portal=spills)
        gems = kit.get("crystals")
        for (cx, cy, kind), (wake, turned) in zip(shown, woken, strict=True):
            self._put(gems.pose(kind, t, cx + cy, wake, turned), m3.translate(cx * CELL, CRYSTAL_Y, cy * CELL))
        if portal or spills:
            opening = ease(g.state_t / 0.3) if self.entered is not None and not self.calm else 0.0
            self._put(kit.get("portal").pose(self.portal_t, opening=opening, toward=(math.cos(ang), math.sin(ang)), pulse=breath), m3.translate(ex * CELL, 0, ey * CELL))
        dive = self.entered is not None and not self.calm
        if not dive or g.state_t < 0.3:
            fuel = g.fuel / 100.0
            ember = clamp(min(g.state_t / 0.3, (1.9 - g.state_t) / 0.9)) if g.state == "dying" else 0.0
            self._put(kit.get("lantern").pose(fuel, t, swing=swing, sway=sway, lit=burning, rush=tuple(rush), ember=ember, short=(g.low_at + 2) / 100), held)
        fx = self.fx3d
        landed = len(fx.flying)
        is_open = lambda px, pz: g.level.open(int(px / CELL), int(pz / CELL))  # noqa: E731
        met = fx.update(dt, cam.position, self.flame, is_open, (ex * CELL, 0.0, ey * CELL) if portal and not self.calm else None)
        if landed > len(fx.flying):
            body.catch()
        for px, pz in met:
            g.hear("lm_plink", 0.55, 0.84 + 0.4 * float(fx.rng.random()), at=(px / CELL, pz / CELL))
        if not self.calm:
            self._alive(dt, x, y, ang, held, burning, is_open)
        for f in fx.flying:
            k = 1.0 - 0.8 * (f[3] / FLY)
            self._put(gems.pose(f[0], t, f[1]), m3.translate(*fx.at(f, self.flame)) @ m3.scale(k))
        if not self.calm:
            fx.draw(r, kit.get("bits"), cam, self.flame, place.lamp, burning)
            beasts = kit.get("beasts")
            self._put(self.life.pose(beasts), m3.identity())
            for part, mat, mats, tints in self.life.flock(beasts):
                r.draw_instanced(part, mat, mats, tints)
            mats, tints = self.life.drift()
            if mats is not None:
                r.draw_instanced(beasts.blade, beasts.leaf, mats, tints)
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)

    def _wake(self, c, x: float, y: float, dt: float) -> tuple:
        """How far a crystal has noticed you, and how far it has turned for joy."""
        if self.calm:
            return 0.0, 0.0
        a = self.awake.setdefault((c[0], c[1]), [0.0, 0.0])
        near = clamp((3.4 - math.hypot(c[0] - x, c[1] - y)) / 2.0)
        a[0] += (near - a[0]) * min(1.0, dt * 5.0)
        a[1] += a[0] * 3.4 * dt
        return a[0], a[1]

    def _alive(self, dt: float, x: float, y: float, ang: float, held, burning: float, is_open) -> None:
        """The place goes about its business: who comes by, what drips, and the smoke of a flame that is short of oil."""
        g, fx, place = self.game, self.fx3d, self.place
        if g.state == "play" and self.entered is None:
            for who, vx, vy, sound in self.life.update(dt, place.key, g.level, x, y, ang, self.flame, self.motion.pace):
                if who == "grit":
                    fx.trickle(vx * CELL, vy * CELL)
                if sound:
                    g.hear(sound, 0.9, float(self.life.rng.uniform(0.94, 1.06)), at=(vx, vy))
            if place.water and fx.density > 0:
                self.drip_t -= dt
                if self.drip_t <= 0.0:
                    self.drip_t = float(fx.rng.uniform(0.35, 1.5)) / fx.density
                    far, aside = float(fx.rng.uniform(2.6, 9.0)), float(fx.rng.uniform(-1.2, 1.2))
                    px, pz = x * CELL + math.cos(ang) * far - math.sin(ang) * aside, y * CELL + math.sin(ang) * far + math.cos(ang) * aside
                    if is_open(px, pz) and not self.dry(px / CELL, pz / CELL):
                        fx.drip(px, pz)
        low = 1.0 if g.state == "dying" else clamp(1.0 - g.fuel / g.low_at)
        self.smoke_t -= dt
        if low > 0.0 and self.smoke_t <= 0.0 and self.entered is None:
            self.smoke_t = 0.09
            chimney = held @ m3.rotate_x(self.motion.swing) @ m3.rotate_z(self.motion.sway) @ m3.translate(0.0, -0.09, 0.0)
            fx.smoke(chimney[:3, 3], (0.03 + 0.05 * low) * (0.4 + 0.6 * burning))

    def portal_in_sight(self) -> bool:
        """Whether the portal itself is in the picture, or would be but for a pillar."""
        g, h = self.game, self.halls
        ex, ey = g.level.exit_pos()
        me = int(ey) * g.level.gw + int(ex)
        w, hh = self.ui_size
        return h is not None and bool(h.see(g.px, g.py)[me] and h.in_view(g.px, g.py, g.ang, art3d.spread(w / hh, art3d.lens(w / hh)))[me])

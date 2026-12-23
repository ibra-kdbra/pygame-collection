"""Spectre Hunter drawn by the engine: the stages from ``stage3d``, the figures from ``cast3d`` and a HUD at the
screen's resolution.

The view only reads the game's state; the rules stay in ``game.py`` and ``actors.py`` and are the same in both
windows. The game works in pixels of its tile map, 40 to a tile, y down from the top row. Here a tile is one metre,
y is up from the bottom row and everything the rules test lies on the play line z = 0, which the camera shows
exactly as the classic one does: 32 x 18 m on a 16:9 screen, more on any other shape, never less.

Nothing is made while you wait. ``Kit`` belongs to the window: it paints the textures and builds the figures and the
stages on a background thread while the stage select or the results are up, and sends them to the GPU a few
milliseconds at a time. An Endless course is built twelve columns at a time, well ahead of the screen.
"""

from __future__ import annotations

import math
import time

import numpy as np

from ...engine import math3d as m3
from ...engine.ahead import Ahead
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import PointLight, Renderer3D
from . import levels as L
from . import stage3d as S
from .art import make_decor
from .art3d import CAM_DIST, M
from .cast3d import Cast
from .effects3d import NEVER, Air, Effects
from .hud3d import Hud
from .menu3d import Menu
from .surfaces3d import Surfaces

SHOT_Z = 0.24                   # shots fly in front of the blaster's barrel, nearer than the play line
BACK_IN = 0.4                   # a fallen slab fades back in this many seconds before it holds you again
AMBER, ICE = (255, 200, 110), (200, 245, 255)
SHADES = {"patrol": "walk", "wind": "wind", "charge": "charge", "stun": "stun"}
GATHER = {"fan": 0.55, "ring": 0.7, "summon": 0.9, "rain": 0.9}          # seconds a boss's spell takes to gather
PASSING = {"wisp": 0.32, "shade": 0.75, "poltergeist": 0.6, "bat": 0.8}    # seconds a spectre takes to go
TURN, SETTLE = 0.12, 0.11       # seconds the hunter takes to turn round, and to move from one pose into the next
PUSH = 0.075                    # how far in the camera eases for an ending, as a share of its distance
VISITS = {"town": 26.0, "graveyard": 30.0, "manor": 18.0, "roofs": 24.0, "vaults": 18.0, "finale": 26.0}   # menu views
STALE = 0.25                    # a moment nobody drew within this many seconds is forgotten


class Kit:
    """What every scene of the game shares for as long as the window is open, made ahead of time."""

    def __init__(self, host):
        self.ctx = host.ctx
        self.surf = Surfaces(host.ctx)
        self.ahead = Ahead(threaded=not host.headless)
        self.r = Renderer3D(host.ctx, (1280, 720), shadow_size=2048, cascades=1)
        self.r.shadow_near, self.r.shadow_distance = 24.0, 62.0    # from just before the play line to the far wall
        self._sent: set = set()

    # each stage is (theme, index of the story stage, or None for Endless)
    def ask(self, theme: str, stage: int | None = None) -> None:
        """Have a stage made, after whatever was asked for before it."""
        self.ahead.ask("cast", self._cast)
        self.ahead.ask(("look", theme), lambda: self._look(theme))
        if stage is not None:
            self.ahead.ask(("ground", stage), lambda: self._ground(stage))

    def _cast(self) -> Cast:
        return Cast(self.ctx, self.surf)

    def _look(self, theme: str) -> S.Stage:
        return S.Stage(self.ctx, self.surf, theme)

    def _ground(self, stage: int) -> S.Ground:
        return S.Ground(self.look(L.STAGES[stage]["theme"]), L.build_stage(stage))

    def cast(self) -> Cast:
        return self.ahead.get("cast", self._cast)

    def look(self, theme: str) -> S.Stage:
        return self.ahead.get(("look", theme), lambda: self._look(theme))

    def ground(self, stage: int) -> S.Ground:
        return self.ahead.get(("ground", stage), lambda: self._ground(stage))

    def warm(self, theme: str, stage: int | None = None, seconds: float = 0.004) -> bool:
        """Send a finished stage to the GPU, about ``seconds``' worth at a time; True once all of it is there."""
        if (theme, stage) in self._sent:
            return True
        names = ["cast", ("look", theme)] + ([] if stage is None else [("ground", stage)])
        if not all(self.ahead.ready(n) for n in names):
            return False
        end = time.perf_counter() + seconds
        look = self.look(theme)
        things = self.surf.all() + self.cast().meshes() + look.meshes()
        if stage is not None:
            things += self.ground(stage).meshes()
        for thing in things:
            if not thing.uploaded:
                thing.upload()
                if time.perf_counter() > end:
                    return False
        if not look.lit_up():
            look.env                                    # noqa: B018 - paints the sky and works out its light
            return False
        self._sent.add((theme, stage))
        return True

    def release(self) -> None:
        self.ahead.release()
        self.surf.release()
        self.r.release()


class SpectreView:
    """Draws one scene of the game, from the stage select to the last frame of a run."""

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("spectre_hunter.kit", lambda _ctx: Kit(host))
        self.r = self.kit.r
        self.ui_size = host.gfx.ui_size
        self.menu, self.hud = Menu(self, host), Hud(self, host)
        self.show_hud = True
        self.shot = None                                # the screenshot tool's own framing: (x, y, how close)
        self.loaded = not self.kit.ahead.threaded       # False while a stage is still being made: the game waits
        self.place = None                               # (theme, story stage) being played
        self.course = None                              # an Endless run's own ground
        self.rng = np.random.default_rng(29)            # the view's own chance: never the game's random numbers
        self.at = (16.0, 9.0)                           # where the camera is, in the world
        self.half_w = 16.0                              # half the width it shows, in metres
        self.last = None
        self.fx3d = Effects(29, game.app.settings["particles"])
        self.airs: dict = {}
        self.dressed = None                             # the stage standing behind the stage select
        self.fresh()

    def fresh(self) -> None:
        """A new world: nothing left over from the last one, and everyone standing still."""
        self.fx3d.clear()
        self.moments: list = []                         # what happened since the last frame: (when, what, where, how)
        self.passing: list = []                         # spectres on their way out
        self.struck: dict = {}                          # who was just hit: how long ago, and which way
        self.owed: dict = {}                            # parts of an effect due from a steady stream (see _due)
        self.jolt, self.jolt_v = [0.0, 0.0], [0.0, 0.0]     # the camera knocked aside, in metres, springing back
        self.push = 0.0                                 # how far in it has eased, 0..1 of PUSH
        self.squash, self.squash_v = 0.0, 0.0           # the hunter stretched (+) or squashed (-), springing back
        self.way, self.turned = 0, 9.0                  # which way it faces, and seconds since it turned
        self.kind, self.settled = "", 9.0               # its pose, and seconds since it changed
        self.shown = self.before = None                 # its pieces as last drawn, and as they were before that change
        self.raised, self.aimed = 0.0, 0.0              # how far the blaster is up, and where it last pointed
        self.muzzle = (0.0, 0.0)
        self.down_t = 0.0                               # seconds since the lantern went out
        self.won_t = 0.0                                # seconds since the gate was reached
        self.dressed = None
        self.hud.fresh()

    # ------------------------------------------------------------------ stages, ready before they are needed
    def browse(self, first: int, unlocked: int) -> None:
        """The stage select is up: make every open stage, the one under the cursor first."""
        for i in sorted(range(unlocked), key=lambda i: (abs(i - first), i)):
            self.kit.ask(L.STAGES[i]["theme"], i)

    def enter(self) -> None:
        """A stage has begun (or an Endless run): the scene waits for it if it isn't ready."""
        g = self.game
        self.place = (g.theme, g.stage_idx)
        self.kit.ask(*self.place)
        self.loaded = not self.kit.ahead.threaded or self.kit.warm(*self.place, seconds=0.0)

    def _next(self) -> None:
        """A stage was won: get the next one ready behind the results."""
        i = self.place[1]
        if i is not None and i + 1 < min(len(L.STAGES), self.game.unlocked):
            after = (L.STAGES[i + 1]["theme"], i + 1)
            self.kit.ask(*after)
            if self.kit.ahead.threaded:
                self.kit.warm(*after)

    def _idle(self) -> None:
        """While the stage select is up, send finished stages to the GPU a little at a time."""
        g = self.game
        if self.kit.ahead.threaded:
            for i in sorted(range(g.unlocked), key=lambda i: (abs(i - g.cursor), i)):
                if not self.kit.warm(L.STAGES[i]["theme"], i):
                    return

    # ------------------------------------------------------------------ the game's pixels, the world and the screen
    @property
    def base(self) -> float:
        """How many metres of an Endless course have slid off the map's left end."""
        return float(getattr(self.game, "shifted", 0)) if self.game.endless else 0.0

    @property
    def aspect(self) -> float:
        return self.ui_size[0] / self.ui_size[1]

    def world(self, px: float, py: float) -> tuple[float, float]:
        """A point of the game's map in metres."""
        return px / M + self.base, self.game.m.rows - py / M

    def eye(self) -> tuple[float, float]:
        """The middle of the picture without the shake: where the classic camera has it."""
        g = self.game
        return S.eye(g.m, g.cam.x, g.cam.y, self.aspect, self.base)

    @property
    def dist(self) -> float:
        """How far the camera stands from the play line."""
        return CAM_DIST * (self.shot[2] if self.shot else 1.0 - PUSH * self.push)

    def half(self) -> tuple[float, float]:
        """Half the width and height of the play line on screen, in metres."""
        hw, hh = S.half_view(self.aspect)
        k = self.dist / CAM_DIST
        return hw * k, hh * k

    def project(self, px: float, py: float) -> tuple[float, float]:
        """Where a point of the game's map shows, in UI pixels."""
        x, y = self.world(px, py)
        w, h = self.ui_size
        hw, hh = self.half()
        return w / 2 * (1 + (x - self.at[0]) / hw), h / 2 * (1 - (y - self.at[1]) / hh)

    def pick(self, pos) -> tuple[float, float]:
        """The point of the game's map under a pointer (UI pixels)."""
        cx, cy = self.eye()
        w, h = self.ui_size
        hw, hh = self.half()
        x, y = cx + (2 * pos[0] / w - 1) * hw, cy + (1 - 2 * pos[1] / h) * hh
        return (x - self.base) * M, (self.game.m.rows - y) * M

    def _near(self, x: float, y: float, z: float = SHOT_Z) -> tuple[float, float, float]:
        """A point ``z`` nearer than the play line that shows exactly over (x, y) on it."""
        k = 1.0 - z / self.dist
        return self.at[0] + (x - self.at[0]) * k, self.at[1] + (y - self.at[1]) * k, z

    # ------------------------------------------------------------------ frame
    def _tick(self) -> float:
        """The game's time since the last frame."""
        t = self.game.time
        dt = 1 / 60 if self.last is None else max(0.0, min(0.1, t - self.last))
        self.last = t
        return dt

    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        dt = self._tick()
        if g.state == "select":
            self._idle()
            self.menu.draw(gfx, dt)
            return
        if not self.loaded:
            self.loaded = self.kit.warm(*self.place, seconds=0.012)
            if not self.loaded:
                self.menu.loading(gfx, dt)
                return
        if g.over:
            self._next()
        self._motion(dt)
        self._scene(gfx)
        if self.show_hud:
            self.hud.draw(gfx, dt)

    def _scene(self, gfx) -> None:
        g, r = self.game, self.r
        self.stage = st = self.kit.look(self.place[0])
        self.cast = self.kit.cast()
        self.at = cx, cy = self._look()
        self.half_w = S.half_view(self.aspect)[0]
        self._set(st)
        # everyone first: what they carry lights the stage
        self.groups: dict = {}
        self.loose: list = []
        self.lights: list = self.fx3d.lights()                      # first: the renderer takes so many and no more
        self._figures()
        self._passing()
        frame = self._frame(gfx, st)
        lights = self.lights + st.lights(cx, g.time, self.lit, self.half_w)
        r.begin(S.camera(self.aspect, cx, cy, self.dist), st.env, lights=lights, fog=st.fog, time=g.time)
        st.draw(r, cx, cy, g.time, self.lit, gate_open=g.exit_open, half_w=self.half_w)
        self._floor(st, r)
        for part, mat, at, tints in self.groups.values():
            if len(at) == 1:
                r.draw(part, mat, at[0], tint=tints[0])
            else:
                r.draw_instanced(part, mat, at, tints)
        for part, mat, at, tint in self.loose:
            r.draw(part, mat, at, tint=tint)
        self.airs.setdefault(st.look.theme, Air(st.look.theme)).draw(
            r, self.cast, cx, g.time, self.half_w, S.GROUND, st.lamps, calm=g.reduced_motion)
        self.fx3d.draw(r, self.cast)
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)

    @staticmethod
    def _frame(gfx, st):
        frame = gfx.frame(4)
        frame.post = {**DEFAULT_POST, "bloom": 0.12, "threshold": 1.0, "vignette": 0.35, "contrast": 1.05, **st.look.post}
        return frame

    # ------------------------------------------------------------------ behind the stage select
    def can_visit(self, i: int) -> bool:
        """Whether stage ``i`` is ready to be shown behind the stage select without a wait."""
        return not self.kit.ahead.threaded or (L.STAGES[i]["theme"], i) in self.kit._sent

    def visit(self, gfx, i: int, t: float) -> None:
        """A story stage with nobody in it: the camera strolls a little way along it and back."""
        g, r, theme = self.game, self.r, L.STAGES[i]["theme"]
        st = self.kit.look(theme)
        if self.dressed != i:
            self.dressed = i
            m = L.build_stage(i)
            st.ground = self.kit.ground(i)
            st.dress(m, [(name, x, y) for _spr, x, y, name in make_decor(m, theme, seed=11 + i)])
        hw, hh = S.half_view(self.aspect)
        cx = VISITS[theme] + (0.0 if g.reduced_motion else 13.0 * (1.0 - math.cos(t * 0.09)))
        frame = self._frame(gfx, st)
        r.begin(S.camera(self.aspect, cx, hh), st.env, lights=st.lights(cx, t, (), hw), fog=st.fog, time=t)
        st.draw(r, cx, hh, t, half_w=hw)
        self.airs.setdefault(theme, Air(theme)).draw(r, self.kit.cast(), cx, t, hw, S.GROUND, st.lamps, calm=g.reduced_motion)
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)

    def _set(self, st) -> None:
        """Dress the stage from the game's own lists."""
        g = self.game
        if g.endless:
            if self.course is None:
                self.course = S.Ground(st)
                self.course.grow(g.m, g.gen_col, g.shifted, most=99)
            else:
                self.course.grow(g.m, g.gen_col, g.shifted)
            self.course.forget(self.at[0] - self.half_w - 12)
            st.ground = self.course
        else:
            st.ground = self.kit.ground(self.place[1])
        st.lamps = [self.world(x, y) for x, y in g.lamps]
        st.lanterns = [self.world(ln["x"], ln["y"]) for ln in g.lanterns]
        self.lit = {i for i, ln in enumerate(g.lanterns) if ln["lit"]}
        st.gate_at = self.world(*g.exit_pos) if g.exit_pos else None
        st.dressing = [(name, *self.world(x, y)) for _spr, x, y, name in g.decor if name != "sconce"]
        st.crumbles = st.crumbles[:0]

    def _floor(self, st, r) -> None:
        """The parts of the map that come and go: crumbling slabs, and the light that seals an arena."""
        g = self.game
        near = self.half_w + 2
        slabs = []
        for cell in g.crumble_cells:
            c, row = cell
            x, y = c + self.base + 0.5, g.m.rows - row - 0.5
            if abs(x - self.at[0]) > near:
                continue
            if g.m.get(c, row) == L.T_CRUMBLE:
                if cell in g.crumble:                               # it shakes, and sinks a little, until it goes
                    k = min(1.0, g.crumble[cell] / 0.5)
                    dx, tilt = self.rng.uniform(-0.03, 0.03), self.rng.uniform(-0.05, 0.05)
                    slabs.append((x + dx, y - 0.06 * k, tilt * (0.4 + k), 1.0))
                else:
                    slabs.append((x, y, 0.0, 1.0))
            elif 0.0 < g.gone.get(cell, 9.0) < BACK_IN:
                slabs.append((x, y, 0.0, 1.0 - g.gone[cell] / BACK_IN))
        if slabs:
            st.slabs(r, slabs)
        if g.seal_cells and g.boss is not None:
            cells = [(c + self.base + 0.5, g.m.rows - row - 1.0) for c, row in g.seal_cells]
            r.lights += st.curtain(r, cells, g.time, g.boss.spec["col"])[:max(0, 64 - len(r.lights))]

    # ------------------------------------------------------------------ who and what is in it
    def put(self, pieces, x: float = 0.0, y: float = 0.0, fade: float = 1.0, shape=None) -> None:
        """Queue a figure's pieces at (x, y); copies of a solid piece go in one draw. ``fade`` (0..1) is how much of
        it is there and ``shape`` a matrix applied about its own origin."""
        at = m3.translate(x, y, 0.0)
        if shape is not None:
            at = at @ shape
        for part, mat, m, tint in pieces:
            tint = (1.0, 1.0, 1.0, 1.0) if tint is None else tint
            if fade < 1.0:
                tint = (*tint[:3], tint[3] * fade)
            if mat.alpha_mode == "blend":                           # sorted one by one, from the back
                self.loose.append((part, mat, at @ m, tint))
                continue
            _p, _m, ms, tints = self.groups.setdefault((id(part), id(mat)), (part, mat, [], []))
            ms.append(at @ m)
            tints.append(tint)

    # ------------------------------------------------------------------ feel: moments, springs and what they leave
    def fx(self, kind: str, x: float, y: float, **kw) -> None:
        """Something happened at (x, y) in the game's pixels: it shows with the next frame."""
        self.hud.event(kind, x, y, **kw)
        if kind == "banish":                                        # the spectre itself is gone by then
            e = kw.pop("who")
            kw.update(who=e.kind, state=getattr(e, "state", ""), clock=e.t, face=e.face, spin=getattr(e, "vx", 0.0),
                      feet=self.world(0, e.b.y + e.b.h)[1] if e.kind == "shade" else None)
        if "end" in kw:
            kw["end"] = self.world(*kw["end"])
        self.moments = [*self.moments[-63:], (self.game.time, kind, self.world(x, y), kw)]

    def ground(self, x: float, y: float) -> float:
        """The floor under a point of the world (or none for a long way)."""
        m = self.game.m
        c, r = int(x - self.base), int(m.rows - y)
        for k in range(max(0, r), min(m.rows, r + 14)):
            if m.kind_at(c, k) in ("solid", "platform"):
                return float(m.rows - k)
        return NEVER

    def _kick(self, x: float, y: float) -> None:
        """Knock the camera: metres a second, sprung back at once. Not under Reduced motion."""
        if not self.game.reduced_motion:
            self.jolt_v = [self.jolt_v[0] + x, self.jolt_v[1] + y]

    def _due(self, key, rate: float, dt: float) -> int:
        """How many parts of a steady effect, ``rate`` a second, are due this frame."""
        owed = self.owed.get(key, self.rng.uniform(0.0, 1.0)) + rate * dt
        self.owed[key] = owed % 1.0
        return int(owed)

    def _motion(self, dt: float) -> None:
        """Play what happened since the last frame, then move everything that springs, drifts or fades."""
        g, p = self.game, self.game.player
        self.stage = self.kit.look(self.place[0])
        now, self.moments = self.moments, []
        for when, kind, (x, y), kw in now:
            if g.time - when < STALE:
                getattr(self, "_on_" + kind)(x, y, **kw)
        if len(self.owed) > 200:
            self.owed.clear()
        self._streams(dt)
        self.fx3d.update(dt)
        # springs, in steps small enough to stay steady on a slow frame
        n = max(1, math.ceil(dt / 0.008))
        for _ in range(n):
            h = dt / n
            for i in (0, 1):
                self.jolt_v[i] += (-620.0 * self.jolt[i] - 30.0 * self.jolt_v[i]) * h
                self.jolt[i] += self.jolt_v[i] * h
            self.squash_v += (-900.0 * self.squash - 34.0 * self.squash_v) * h
            self.squash += self.squash_v * h
        for ghost in self.passing:
            ghost["t"] += dt
        self.passing = [q for q in self.passing if q["t"] < PASSING[q["who"]]]
        self.struck = {k: (t + dt, way) for k, (t, way) in self.struck.items() if t < 0.3}
        ending = p.dead or (g.over and not g.endless) or (g.boss is not None and g.boss.dying > 0 and not g.boss.dead)
        goal = 1.0 if ending and not g.reduced_motion else 0.0
        self.push += (goal - self.push) * (1.0 - math.exp(-(2.2 if goal else 5.0) * dt))
        self.down_t = self.down_t + dt if p.dead else 0.0
        self.won_t = self.won_t + dt if g.over and not p.dead else 0.0
        # the hunter's turn, its change of pose and the blaster coming up and going down
        self.turned += dt
        self.settled += dt
        if p.facing != self.way:
            self.way, self.turned = p.facing, (0.0 if self.way else 9.0)
        busy = p.dead or p.on_ladder
        if (p.aim_t > 0 or p.holding) and not busy:
            self.aimed = -p.aim
            self.raised = 1.0 if p.kick > 0.6 else min(1.0, self.raised + dt / 0.07)      # up at once for a shot
        else:
            self.raised = max(0.0, self.raised - dt / 0.16)

    def _look(self) -> tuple[float, float]:
        """The middle of the picture: the classic camera's, with the shake, the knocks and the easing in."""
        g = self.game
        if self.shot:
            return self.shot[:2]
        cx, cy = self.eye()
        sx, sy = g.shake.offset
        if self.push > 0.001:                                        # towards whoever it is about
            who = g.boss if g.boss is not None and g.boss.dying > 0 and not g.player.dead else g.player
            x, y = self.world(who.cx, who.cy)
            k = 0.16 * self.push
            cx, cy = cx + (x - cx) * k, cy + (y - cy) * k
        return cx - sx / M + self.jolt[0], cy + sy / M + self.jolt[1]

    def _streams(self, dt: float) -> None:
        """The effects that go on for as long as something does."""
        g, fx, p = self.game, self.fx3d, self.game.player
        near = self.half_w + 1
        cx = self.at[0]
        for b in g.bolts:
            x, y = self.world(b.x, b.y)
            for _ in range(self._due("trail", 55.0, dt)):
                fx.trail(x, y, b.vx, -b.vy, b.big)
        x, y = self.world(p.cx, p.feet)
        if not p.dead and not g.over:
            if 0.1 < p.charge < 1.0:
                for _ in range(self._due("gather", 42.0, dt)):
                    fx.gather(*self.muzzle, p.charge)
            if g.radiant > 0:
                for _ in range(self._due("shimmer", 16.0, dt)):
                    fx.shimmer(x, y)
            if p.b.on_ground and p.b.vx * p.facing < -120:            # still sliding the way it was going
                for _ in range(self._due("skid", 34.0, dt)):
                    fx.skid(x, y, g.theme, math.copysign(1.0, p.b.vx))
        for e in g.enemies:
            ex, ey = self.world(e.cx, e.cy)
            if abs(ex - cx) > near and e.kind != "boss":
                continue
            if e.kind == "shade" and e.state == "charge":
                for _ in range(self._due("heels", 34.0, dt)):
                    fx.heels(ex, self.world(0, e.b.y + e.b.h)[1], e.dir, g.theme)
            elif e.kind == "wisp":
                for _ in range(self._due("wisp", 7.0, dt)):
                    fx.ember(ex - 0.15 * e.face, ey + 0.25, 1, (90, 190, 255), 0.5, 3.4, 0.1, 0.7, rise=0.9)
            elif e.kind == "boss" and not e.dying:
                rim = self.kit.cast().bosses[e.kind_name].SPEC[e.kind_name]["rim"]
                if e.state in GATHER and e.st < GATHER[e.state]:
                    for _ in range(self._due("spell", 60.0, dt)):
                        fx.draw_in(ex, ey, 2.6, rim)
                elif e.state == "dashing":
                    for _ in range(self._due("rush", 60.0, dt)):
                        fx.rush(ex, ey, 1 if e.vel_x > 0 else -1, rim)
        stone = self.stage.look.side[1]
        for (c, row), _k in g.crumble.items():
            for _ in range(self._due(("grains", c, row), 26.0, dt)):
                fx.grains(c + self.base + 0.5, g.m.rows - row - 0.5, stone)
        if g.seal_cells and g.boss is not None:
            for _ in range(self._due("seal", 22.0, dt)):
                c, row = g.seal_cells[int(self.rng.integers(len(g.seal_cells)))]
                fx.ember(c + self.base + 0.5, g.m.rows - row - 0.5, 1, g.boss.spec["col"], 0.8, 4.5, 0.2, 0.8)

    # what the view makes of each moment (see SpectreHunter.fx); (x, y) is where it happened, in the world
    def _on_shoot(self, x, y, aim, big, **_kw) -> None:
        self.fx3d.shoot(x, y, -aim, big)
        self._kick(-math.cos(aim) * 1.2, math.sin(aim) * 1.2)

    def _on_ping(self, x, y, vx, vy, **_kw) -> None:
        self.fx3d.ping(x, y, math.atan2(-vy, vx), self.ground(x - 0.2 * np.sign(vx), y))

    def _on_ready(self, x, y, **_kw) -> None:
        self.fx3d.ready(x, y)

    def _on_beam(self, x, y, end, aim, **_kw) -> None:
        self.fx3d.beam((x, y), end)
        self._kick(-math.cos(aim) * 7.0, math.sin(aim) * 7.0)

    def _on_step(self, x, y, force, way, **_kw) -> None:
        self.fx3d.step(x, y, self.game.theme, force, way)

    def _on_leap(self, x, y, **_kw) -> None:
        self.fx3d.leap(x, y, self.game.theme)
        self.squash_v += 3.4

    def _on_land(self, x, y, force, **_kw) -> None:
        self.fx3d.land(x, y, self.game.theme, force)
        self.squash_v -= 2.6 + 3.4 * force
        self._kick(0.0, -6.0 * force)

    def _on_hurt(self, x, y, way, **_kw) -> None:
        self.fx3d.hurt(x, y, way)
        self._kick(6.0 * way, 2.0)

    def _on_fallen(self, x, y, **_kw) -> None:
        self.fx3d.fallen(x, y)

    def _on_rekindle(self, x, y, **_kw) -> None:
        self.fx3d.rekindle(x, y)

    def _on_mote(self, x, y, **_kw) -> None:
        self.fx3d.mote(x, y)

    def _on_radiant(self, x, y, **_kw) -> None:
        self.fx3d.radiant(x, y)

    def _on_heart(self, x, y, **_kw) -> None:
        self.fx3d.heart(x, y)

    def _on_lantern(self, x, y, **_kw) -> None:
        self.fx3d.lantern(x, y)

    def _on_won(self, x, y, **_kw) -> None:
        self.fx3d.won(*((self.stage.gate_at[0], self.stage.gate_at[1] + 1.4) if self.stage.gate_at else (x, y)))

    def _on_hit(self, x, y, who, way, **_kw) -> None:
        colour = who.spec["col"] if who.kind == "boss" else (255, 226, 170)
        self.fx3d.hit(x - 0.8 * who.hw / M * way, y, way, colour)
        self.struck[id(who)] = (0.0, way)

    def _on_banish(self, x, y, who, **kw) -> None:
        if who not in PASSING:
            return
        self.fx3d.banish(who, x, y, self.ground(x, y))
        self.passing = [*self.passing[-15:], dict(kw, who=who, x=x, y=y, t=0.0, pieces=None)]

    def _on_broken(self, x, y, thing, **_kw) -> None:
        if thing is None:
            self.fx3d.orb(x, y)
        else:
            self.fx3d.smash(thing, x, y, self.ground(x, y + 0.5))

    def _on_slam(self, x, y, way, **_kw) -> None:
        self.fx3d.slam(x, y, way, self.stage.look.side[1], self.ground(x, y))
        self._kick(4.0 * way, 0.0)

    def _on_summon(self, x, y, **_kw) -> None:
        self.fx3d.summon(x, y)

    def _on_volley(self, x, y, col, **_kw) -> None:
        self.fx3d.volley(x, y, col)

    def _on_strike(self, x, y, **_kw) -> None:
        self.fx3d.strike(x, y, self.stage.look.side[1])
        self._kick(0.0, -1.0)

    def _on_vanish(self, x, y, col, **_kw) -> None:
        self.fx3d.vanish(x, y, col)

    def _on_rush(self, x, y, way, **_kw) -> None:
        self._kick(5.0 * way, 0.0)

    def _on_seal(self, x, y, col, **_kw) -> None:
        self.fx3d.volley(x, y, col)
        self._kick(0.0, -5.0)

    def _on_awaken(self, x, y, col, **_kw) -> None:
        boss = self.game.boss
        self.fx3d.awaken(x, y, col, who=lambda: self.world(boss.cx, boss.cy))
        self._kick(0.0, 8.0)

    def _on_crack(self, x, y, col, **_kw) -> None:
        self.fx3d.crack(x, y, col)

    def _on_finale(self, x, y, col, **_kw) -> None:
        self.fx3d.finale(x, y, col)
        self._kick(0.0, -10.0)

    def _on_cave_in(self, x, y, **_kw) -> None:
        self.fx3d.cave_in(x, y, self.stage.look.side[1])

    def _passing(self) -> None:
        """Banished spectres, seen out: a wisp drawn up into nothing, a shade's robe sinking empty to the floor, a
        poltergeist wrung out, a bat tumbling down."""
        cast = self.cast
        for q in self.passing:
            who, t = q["who"], q["t"]
            k = t / PASSING[who]
            if q["pieces"] is None:
                face, clock = q["face"], q["clock"]
                q["pieces"] = (cast.wisp.pose(clock, face, 1.0) if who == "wisp" else
                               cast.shade.pose("stun", clock, face, 0.0) if who == "shade" else
                               cast.poltergeist.pose("throw", clock, face, 0.6) if who == "poltergeist" else
                               cast.bat.pose(clock, face, 15.0, 1.0, 0.0))
            x, y = q["x"], q["y"]
            fade = 1.0 - k * k
            if who == "wisp":
                shape = m3.translate(0, 0.5 * k, 0) @ m3.scale(1 - 0.9 * k, 1 + 1.3 * k, 1 - 0.9 * k)
            elif who == "shade":
                y = q["feet"]
                shape = m3.scale(1 + 0.45 * k, max(0.06, 1 - 0.94 * k ** 1.5), 1 + 0.45 * k)
            elif who == "poltergeist":
                thin = 1 - 0.8 * k ** 0.8
                shape = m3.translate(0, 0.7 * k * k, 0) @ m3.rotate_y(13.0 * k * k) @ m3.scale(thin, 1 + 1.1 * k, thin)
            else:
                y += 1.6 * t - 13.0 * t * t
                x += max(-3.0, min(3.0, q["spin"] / M * 0.3)) * t
                y = max(y, self.ground(q["x"], q["y"]) + 0.12)
                shape = m3.rotate_z(-8.0 * t * q["face"])
            self.put(q["pieces"], x, y, max(0.0, fade), shape)

    def light(self, x: float, y: float, z: float, colour, strength: float, reach: float) -> None:
        self.lights.append(PointLight((x, y, z), colour, strength, reach))

    def _figures(self) -> None:
        g, cast, t = self.game, self.cast, self.game.time
        near = self.half_w + 3
        cx = self.at[0]
        self._hunter()
        for b in g.bolts:
            x, y, z = self._near(*self.world(b.x, b.y))
            big = m3.scale(1.35) if b.big else None
            self.put(cast.bolt(0, 0, math.atan2(-b.vy, b.vx), z), x, y, shape=big)
            self.light(x, y, 1.0, (255, 200, 130), 9.0 if b.big else 7.0, 5.0)
        for bm in g.beams:
            k = max(0.0, bm.life / bm.max_life)
            a, b = self._near(*self.world(bm.x, bm.y)), self._near(*self.world(*bm.end))
            self.put(cast.beam(a, b, k))
            n = max(1, min(6, round(math.dist(a, b) / 4)))
            for i in range(n):
                u = (i + 0.5) / n
                self.light(a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, 1.2, (170, 215, 255), 14.0 * k, 6.5)
        for e in g.enemies:
            x, y = self.world(e.cx, e.cy)
            if e.kind == "boss":
                self._boss(e, x, y)
            elif abs(x - cx) < near and not e.dead:                 # one just banished is seen out by _passing
                getattr(self, "_" + e.kind)(e, x, y)
        for s in g.eshots:
            x, y = self.world(s.x, s.y)
            if s.kind == "orb":
                self.put(cast.orb(x, y, s.r / M))
                self.light(x, y, 0.8, (255, 130, 225), 3.0, 4.0)
            else:
                self.put(cast.poltergeist.item(s.variant, m3.rotate_z(-s.spin)), x, y)
                self.put(cast.halo(x, y, 0.7, (255, 214, 150), 0.3))
        for mote in g.motes:
            x, y = self.world(mote.x, mote.y)
            if abs(x - cx) < near:
                self.put(cast.mote(x, y, t + mote.bob))
        for h in g.hearts:
            x, y = self.world(h.x, h.y)
            if abs(x - cx) < near:
                self.put(cast.heart(x, y, h.t))

    def _hunter(self) -> None:
        g, cast = self.game, self.cast
        p = g.player
        x, y = self.world(p.cx, p.feet)
        kind, _frame = p.pose()
        busy = kind in ("dead", "climb", "hurt")
        radiant = g.radiant > 0
        there = 1.0
        clock = p.anim / 8 if kind == "run" else g.time
        if self.won_t > 0:                                          # into the light of the gate
            k = min(1.0, self.won_t / 0.9)
            there = 1.0 - k ** 3
            if self.stage.gate_at is not None:
                x += (self.stage.gate_at[0] - x) * (k * (2 - k))
                y += (self.stage.gate_at[1] - y) * min(1.0, 3 * k)
            kind, busy, clock = "run", False, p.anim / 8 + 1.7 * self.won_t
        if kind == "dead" and g.over:                               # the rules stop with an Endless run: it still falls
            y = max(y + 10.75 * self.down_t - 28.75 * self.down_t ** 2, self.ground(x, y))
        aim = self.aimed if self.raised > 0 and not busy else None
        pieces = cast.hunter.pose(kind, clock, facing=p.facing, aim=aim, raised=_smooth(self.raised),
                                  speed=min(1.2, abs(p.b.vx) / 292.0), vy=-p.b.vy / M, charge=p.charge,
                                  oil=1.0 if radiant else g.oil / 100, kick=p.kick, climb=p.anim * 0.3,
                                  fallen=_smooth(self.down_t / 0.4))
        if kind != self.kind:                                       # move into a new pose from wherever it was
            self.before, self.settled = (self.shown if self.kind else None), 0.0
            self.kind = kind
        if self.before is not None and self.settled < SETTLE and len(self.before) == len(pieces):
            mats = morph(self.before, np.array([q[2] for q in pieces]), _smooth(self.settled / SETTLE))
            pieces = [(part, mat, at, tint) for (part, mat, _at, tint), at in zip(pieces, mats, strict=True)]
            self.shown = mats
        else:
            self.shown = np.array([q[2] for q in pieces])
        shape = None
        if abs(self.squash) > 0.002:
            shape = m3.scale(1 - 0.5 * self.squash, 1 + self.squash, 1 - 0.5 * self.squash)
        if self.turned < TURN and p.kick < 0.6 and kind not in ("climb", "dead"):
            # round the short way, towards you; a shot fired as it turns points where it should at once
            spin = m3.rotate_y(-p.facing * (math.pi - 1.0) * (1.0 - _smooth(self.turned / TURN)))
            shape = spin if shape is None else shape @ spin
        blink = p.inv > 0 and not p.dead and int(p.inv * 14) % 2 == 0
        self.put(pieces, x, y, fade=(0.5 if blink else 1.0) * there, shape=shape)
        mx, my, mz = cast.hunter.muzzle()
        self.muzzle = (x + mx, y + my)
        if there < 0.5:
            return
        if radiant:
            self.put(cast.halo(x, y + 0.85, 1.9, (255, 196, 96), 0.3 + 0.08 * math.sin(g.time * 9)))
        if kind == "dead":
            return
        # the blaster's lamp falls on whoever stands near, and on the street
        gun = cast.hunter.gun @ np.array([0.2, 0, 0, 1.0])
        ahead = 0.35 * p.facing
        self.light(x + gun[0] + ahead, y + gun[1] + 0.1, 1.9, (255, 206, 150), 5.0 + 10 * p.charge + 5 * radiant,
                   7.0 + 3 * p.charge)
        if p.charge > 0.05 and not busy:
            colour = tuple(a + (b - a) * p.charge for a, b in zip(AMBER, ICE, strict=True))
            self.put(cast.halo(x + mx, y + my, 0.3 + 0.55 * p.charge, colour, 0.5 + 0.9 * p.charge, z=mz + 0.1))

    def _wisp(self, e, x: float, y: float) -> None:
        self.put(self.cast.wisp.pose(e.t, e.face, float(e.flash > 0)), x, y, shape=self.flinch(e, 0.4))
        self.put(self.cast.halo(x, y, 1.5, (70, 170, 255), 0.45))
        self.light(x, y, 0.9, (110, 200, 255), 9.0, 6.5)

    def _shade(self, e, x: float, _y: float) -> None:
        cast = self.cast
        feet = self.world(0, e.b.y + e.b.h)[1]
        kind = SHADES[e.state]
        self.put(cast.shade.pose(kind, e.t, e.face, float(e.flash > 0)), x, feet, shape=self.flinch(e, 0.12))
        eye = cast.shade.EYES[kind]
        hot = kind in ("wind", "charge")
        self.light(x + e.face * 0.6, feet + 1.3, 0.8, eye, 6.0 if hot else 2.0, 4.0)
        if kind == "wind":
            k = min(1.0, e.st / 0.7)
            self.put(cast.alarm(x, feet + 1.95, (0.6 + 0.4 * math.sin(e.t * 30)) * (0.5 + 0.5 * k)))
            self.put(cast.lane(x + e.face * 0.35, feet, e.face * self.reach(e), k))

    def reach(self, e) -> float:
        """How many metres a shade's charge will cover before a wall or a ledge stops it."""
        m, b = self.game.m, e.b
        full = 430 * e.speed * 0.85 / M
        row, foot = int((b.y + b.h - 4) // M), int((b.y + b.h + 2) // M)
        d = 0.0
        while d < full:
            c = int((e.cx + e.face * (b.w / 2 + d * M)) // M)
            if m.kind_at(c, row) == "solid" or m.kind_at(c, foot) not in ("solid", "platform"):
                break
            d += 0.25
        return max(0.5, min(full, d))

    def _poltergeist(self, e, x: float, y: float) -> None:
        fade = 0.32 if e.phased else 1.0
        self.put(self.cast.poltergeist.pose(e.state, e.t, e.face, float(e.flash > 0), e.thing), x, y, fade,
                 self.flinch(e, 0.3))
        self.put(self.cast.halo(x, y, 1.4, (150, 110, 255), 0.3 * fade))
        self.light(x, y + 0.3, 1.1, (176, 130, 255), 6.0 * fade, 5.0)
        if e.state == "wind":                                       # what it holds up shines, so you see it coming
            self.put(self.cast.halo(x + e.face * 0.15, y + 1.0, 0.9, (255, 226, 150), 0.35 + 0.5 * min(1.0, e.st / 0.65)))

    def _bat(self, e, x: float, y: float) -> None:
        dive = min(1.0, e.st / 0.12) if e.state == "dive" else max(0.0, 1 - e.st / 0.2) if e.state == "rise" else 0.0
        self.put(self.cast.bat.pose(e.t, e.face, 15.0, float(e.flash > 0), dive), x, y, shape=self.flinch(e, 0.6))
        self.put(self.cast.halo(x, y, 0.8, (255, 80, 150), 0.22))

    def _boss(self, e, x: float, y: float) -> None:
        cast, t = self.cast, self.game.time
        left, right, floor = self.world(e.arena[0], 0)[0], self.world(e.arena[1], 0)[0], self.world(0, e.arena[2])[1]
        top = self.at[1] + S.half_view(self.aspect)[1] + 1
        for sx, age, struck in e.strikes:
            at = self.world(sx, 0)[0]
            if struck:
                k = 1.0 if age < 1.25 else max(0.0, 1 - (age - 1.25) / 0.1)     # full while it can hurt, then gone
                self.put(cast.pillar(at, floor, top, 22 / M, k))
                self.light(at, floor + 1.2, 1.6, (255, 206, 130), 22.0 * k, 7.0)
            else:
                self.put(cast.omen(at, floor, top, 22 / M, min(1.0, age / 0.9)))
        if e.state == "reappear":
            self.put(cast.sweep(left, right, self.world(0, e.lane)[1], 1 if e.side < 0 else -1, t, 0.6 + 0.4 * math.sin(e.t * 24)))
        fade = e.fade
        if e.inv > 0:
            fade *= 0.55 + 0.45 * math.sin(e.t * 40)
        if e.dying:
            fade = 1.0 - (e.dying / 2.2) ** 2
            x, y = x + self.rng.uniform(-0.08, 0.08), y + self.rng.uniform(-0.08, 0.08)
        if fade <= 0.02:
            return
        fade = min(1.0, fade)
        kind, wind = "idle", 0.0
        if e.state in GATHER:
            kind, wind = "cast", min(1.0, e.st / GATHER[e.state])
        elif e.lean > 0:
            kind = "dash"
        boss = cast.bosses[e.kind_name]
        self.put(boss.pose(kind, e.t, e.face, wind, float(e.flash > 0), _smooth(e.lean)), x, y, fade, self.flinch(e, 0.05))
        rim = boss.SPEC[e.kind_name]["rim"]
        self.put(cast.halo(x, y, 3.4 + 0.8 * wind, rim, (0.24 + 0.3 * wind) * fade, z=-1.2))
        self.light(x + e.face * 1.5, y + 1.6, 3.0, rim, (18.0 + 16.0 * wind) * fade, 10.0)

    def flinch(self, e, most: float):
        """A spectre just struck rocks back: its shape, or None."""
        t, way = self.struck.get(id(e), (9.0, 1))
        return m3.rotate_z(-way * most * math.exp(-13.0 * t)) if t < 0.3 else None

    # ------------------------------------------------------------------ tidying up
    def release(self) -> None:
        if self.course is not None:
            self.course.release()
            self.course = None
        self.hud.release()


def _smooth(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3.0 - 2.0 * k)


def morph(a: np.ndarray, b: np.ndarray, k: float) -> np.ndarray:
    """Matrices part of the way (``k`` 0..1) from ``a`` to ``b``: places and sizes in a straight line, turns kept
    square so that nothing shears. A piece turned right round goes straight to ``b``."""
    m = a + (b - a) * k
    size = np.linalg.norm(a[:, :3, :3], axis=1) * (1 - k) + np.linalg.norm(b[:, :3, :3], axis=1) * k
    x, y = m[:, :3, 0], m[:, :3, 1]
    nx = np.linalg.norm(x, axis=1, keepdims=True)
    x = x / np.maximum(nx, 1e-9)
    y = y - x * (x * y).sum(axis=1, keepdims=True)
    ny = np.linalg.norm(y, axis=1, keepdims=True)
    y = y / np.maximum(ny, 1e-9)
    z = np.cross(x, y) * np.sign(np.linalg.det(b[:, :3, :3]))[:, None]
    out = m.copy()
    out[:, :3, 0], out[:, :3, 1], out[:, :3, 2] = x * size[:, :1], y * size[:, 1:2], z * size[:, 2:]
    lost = (nx[:, 0] < 0.25 * size[:, 0]) | (ny[:, 0] < 0.25 * size[:, 1])
    out[lost, :3, :3] = b[lost, :3, :3]
    return out

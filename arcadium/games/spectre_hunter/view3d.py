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
from .art3d import CAM_DIST, M
from .cast3d import Cast
from .hud3d import Hud
from .surfaces3d import Surfaces

SHOT_Z = 0.24                   # shots fly in front of the blaster's barrel, nearer than the play line
BACK_IN = 0.4                   # a fallen slab fades back in this many seconds before it holds you again
AMBER, ICE = (255, 200, 110), (200, 245, 255)
SHADES = {"patrol": "walk", "wind": "wind", "charge": "charge", "stun": "stun"}
GATHER = {"fan": 0.55, "ring": 0.7, "summon": 0.9, "rain": 0.9}          # seconds a boss's spell takes to gather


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
        self.hud = Hud(self, host)
        self.show_hud = True
        self.loaded = not self.kit.ahead.threaded       # False while a stage is still being made: the game waits
        self.place = None                               # (theme, story stage) being played
        self.course = None                              # an Endless run's own ground
        self.rng = np.random.default_rng(29)            # the view's own chance: never the game's random numbers
        self.at = (16.0, 9.0)                           # where the camera is, in the world
        self.half_w = 16.0                              # half the width it shows, in metres
        self.last = None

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

    def project(self, px: float, py: float) -> tuple[float, float]:
        """Where a point of the game's map shows, in UI pixels."""
        x, y = self.world(px, py)
        w, h = self.ui_size
        hw, hh = S.half_view(self.aspect)
        return w / 2 * (1 + (x - self.at[0]) / hw), h / 2 * (1 - (y - self.at[1]) / hh)

    def pick(self, pos) -> tuple[float, float]:
        """The point of the game's map under a pointer (UI pixels)."""
        cx, cy = self.eye()
        w, h = self.ui_size
        hw, hh = S.half_view(self.aspect)
        x, y = cx + (2 * pos[0] / w - 1) * hw, cy + (1 - 2 * pos[1] / h) * hh
        return (x - self.base) * M, (self.game.m.rows - y) * M

    def _near(self, x: float, y: float, z: float = SHOT_Z) -> tuple[float, float, float]:
        """A point ``z`` nearer than the play line that shows exactly over (x, y) on it."""
        k = (CAM_DIST - z) / CAM_DIST
        return self.at[0] + (x - self.at[0]) * k, self.at[1] + (y - self.at[1]) * k, z

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last is None else max(0.0, min(0.1, g.time - self.last))
        self.last = g.time
        if g.state == "select":
            self._idle()
            self.hud.select(gfx, dt)
            return
        if not self.loaded:
            self.loaded = self.kit.warm(*self.place, seconds=0.012)
            if not self.loaded:
                self.hud.loading(gfx, dt)
                return
        if g.over:
            self._next()
        self._scene(gfx)
        if self.show_hud:
            self.hud.draw(gfx, dt)

    def _scene(self, gfx) -> None:
        g, r = self.game, self.r
        self.stage = st = self.kit.look(self.place[0])
        self.cast = self.kit.cast()
        cx, cy = self.eye()
        sx, sy = g.shake.offset
        self.at = cx, cy = cx - sx / M, cy + sy / M
        self.half_w = S.half_view(self.aspect)[0]
        self._set(st)
        # everyone first: what they carry lights the stage
        self.groups: dict = {}
        self.loose: list = []
        self.lights: list = []
        self._figures()
        frame = gfx.frame(4)
        frame.post = {**DEFAULT_POST, "bloom": 0.12, "threshold": 1.0, "vignette": 0.35, "contrast": 1.05, **st.look.post}
        lights = self.lights + st.lights(cx, g.time, self.lit, self.half_w)
        r.begin(S.camera(self.aspect, cx, cy), st.env, lights=lights, fog=st.fog, time=g.time)
        st.draw(r, cx, cy, g.time, self.lit, gate_open=g.exit_open, half_w=self.half_w)
        self._floor(st, r)
        for part, mat, at, tints in self.groups.values():
            if len(at) == 1:
                r.draw(part, mat, at[0], tint=tints[0])
            else:
                r.draw_instanced(part, mat, at, tints)
        for part, mat, at, tint in self.loose:
            r.draw(part, mat, at, tint=tint)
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
            elif abs(x - cx) < near:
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
        aim = -p.aim if (p.aim_t > 0 or p.holding) and not busy else None
        pieces = cast.hunter.pose(kind, p.anim / 8 if kind == "run" else g.time, facing=p.facing, aim=aim,
                                  speed=min(1.2, abs(p.b.vx) / 292.0), vy=-p.b.vy / M, charge=p.charge,
                                  oil=1.0 if radiant else g.oil / 100, kick=p.kick, climb=p.anim * 0.3)
        k = p.land_t / 0.12 if kind in ("idle", "run") else 0.0
        blink = p.inv > 0 and not p.dead and int(p.inv * 14) % 2 == 0
        self.put(pieces, x, y, fade=0.5 if blink else 1.0, shape=m3.scale(1 + 0.1 * k, 1 - 0.08 * k, 1 + 0.1 * k) if k else None)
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
            mx, my, mz = cast.hunter.muzzle()
            colour = tuple(a + (b - a) * p.charge for a, b in zip(AMBER, ICE, strict=True))
            self.put(cast.halo(x + mx, y + my, 0.3 + 0.55 * p.charge, colour, 0.5 + 0.9 * p.charge, z=mz + 0.1))

    def _wisp(self, e, x: float, y: float) -> None:
        self.put(self.cast.wisp.pose(e.t, e.face, float(e.flash > 0)), x, y)
        self.put(self.cast.halo(x, y, 1.5, (70, 170, 255), 0.45))
        self.light(x, y, 0.9, (110, 200, 255), 9.0, 6.5)

    def _shade(self, e, x: float, _y: float) -> None:
        cast = self.cast
        feet = self.world(0, e.b.y + e.b.h)[1]
        kind = SHADES[e.state]
        self.put(cast.shade.pose(kind, e.t, e.face, float(e.flash > 0)), x, feet)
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
        self.put(self.cast.poltergeist.pose(e.state, e.t, e.face, float(e.flash > 0), e.thing), x, y, fade)
        self.put(self.cast.halo(x, y, 1.4, (150, 110, 255), 0.3 * fade))
        self.light(x, y + 0.3, 1.1, (176, 130, 255), 6.0 * fade, 5.0)
        if e.state == "wind":                                       # what it holds up shines, so you see it coming
            self.put(self.cast.halo(x + e.face * 0.15, y + 1.0, 0.9, (255, 226, 150), 0.35 + 0.5 * min(1.0, e.st / 0.65)))

    def _bat(self, e, x: float, y: float) -> None:
        dive = min(1.0, e.st / 0.12) if e.state == "dive" else max(0.0, 1 - e.st / 0.2) if e.state == "rise" else 0.0
        self.put(self.cast.bat.pose(e.t, e.face, 15.0, float(e.flash > 0), dive), x, y)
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
            self.put(cast.sweep(left, right, floor, 1 if e.side < 0 else -1, t, 0.6 + 0.4 * math.sin(e.t * 24)))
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
        elif e.state in ("reappear", "dashing"):
            kind = "dash"
        boss = cast.bosses[e.kind_name]
        self.put(boss.pose(kind, e.t, e.face, wind, float(e.flash > 0)), x, y, fade)
        rim = boss.SPEC[e.kind_name]["rim"]
        self.put(cast.halo(x, y, 3.4 + 0.8 * wind, rim, (0.24 + 0.3 * wind) * fade, z=-1.2))
        self.light(x + e.face * 1.5, y + 1.6, 3.0, rim, (18.0 + 16.0 * wind) * fade, 10.0)

    # ------------------------------------------------------------------ tidying up
    def release(self) -> None:
        if self.course is not None:
            self.course.release()
            self.course = None
        self.hud.release()

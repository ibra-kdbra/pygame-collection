"""Hex Pulse drawn by the engine: the place the craft is in, the rings where the game has them, and the falls between.

The view only reads the game's state; the rules stay in ``game.py`` and ``track.py`` and are the same in both windows. An
angle in the game is the same angle here, and ``UNIT`` of its units make a metre along the floor.
"""

from __future__ import annotations

import math
from collections import deque

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.ahead import Ahead
from ...engine.frame import DEFAULT_POST
from ...engine.material import Material, srgb_to_linear
from ...engine.renderer3d import Camera, PointLight, Renderer3D
from .effects3d import Effects
from .game import _ang_dist
from .hud3d import Hud, Pictures
from .life3d import Life
from .places import FLOOR, UNIT, Place, Walls, craft
from .render import HEX_A, ORBIT, SECTOR
from .track import PLACES, TOUCH

EYE = np.array((0.0, 18.6, 7.6))
LOOK = np.array((0.0, 0.0, 0.85))
FOV = 57.0
DIVE, ARRIVE = 5.0, 7.0          # steps the fall takes: down through the core, and out over the next place
ORBIT_M = ORBIT / UNIT
CORE_M = HEX_A / UNIT * 0.86
TRAIL = 22


def lin(c, k: float = 1.0, a: float = 1.0) -> tuple:
    return (srgb_to_linear(c[0]) * k, srgb_to_linear(c[1]) * k, srgb_to_linear(c[2]) * k, a)


def ease(k: float) -> float:
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


class Art:
    """The places and the craft, made once and shared by every run."""

    def __init__(self, ctx, threaded: bool = True):
        self.ahead = Ahead(threaded=threaded)
        for name in PLACES:
            self.ahead.ask(name, lambda name=name: self._made(ctx, name))
        self.sending = (step for i in range(len(PLACES) if threaded else 0) for step in self._send(i))
        self.box = mesh.Mesh(ctx, mesh.box())
        self.gem = mesh.Mesh(ctx, mesh.cylinder(0.34, 0.5, 6))
        self.orb = mesh.Mesh(ctx, mesh.sphere(0.5, 32, 16))
        self.mote = mesh.Mesh(ctx, mesh.sphere(0.5, 8, 5))
        self.craft = mesh.Mesh(ctx, craft())
        self.shard = mesh.Mesh(ctx, mesh.box(1.0, 0.35, 0.7))
        self.white = Material("craft", base_color=(246, 247, 250), roughness=0.22, emissive=(255, 255, 255), emissive_strength=0.22)
        self.neon = Material("spark", base_color=(0, 0, 0), emissive=(255, 255, 255))
        self.echo = Material("trail", base_color=(0, 0, 0), emissive=(255, 255, 255), alpha_mode="add", casts_shadow=False)
        self.ice = Material("splinter", base_color=(190, 232, 250), roughness=0.12, emissive=(130, 215, 255), emissive_strength=0.5)

    @staticmethod
    def _made(ctx, name: str) -> tuple:
        p = Place(ctx, name)
        return p, Walls(ctx, p)

    def place(self, i: int) -> tuple:
        """The place ``i`` and what builds its walls."""
        return self.ahead.get(PLACES[i])

    def _send(self, i: int):
        while not self.ahead.ready(PLACES[i]):
            yield
        yield from self.place(i)[0].send()

    def work(self) -> None:
        """A little every frame, so that no place has to be sent to the GPU all at once when the craft falls into it."""
        next(self.sending, None)

    def release(self) -> None:
        self.sending = iter(())
        for name in PLACES:
            for thing in self.ahead.drop(name) or ():
                thing.release()
        for m in (self.box, self.gem, self.orb, self.mote, self.craft, self.shard):
            m.release()


class HexView:
    """Draws one run."""

    def __init__(self, host, game):
        self.game = game
        self.art = host.shared("hex_pulse.art", lambda c: Art(c, threaded=not host.headless))
        self.r = host.shared("hex_pulse.renderer", lambda c: Renderer3D(c, (1280, 720), shadow_size=2048, cascades=3))
        self.r.shadow_distance, self.r.ssao_radius = 60.0, 0.6
        self.ui_size = host.gfx.ui_size
        self.show_hud = True
        self.fx3d = Effects(7, game.app.settings["particles"])
        self.life = Life(13, game.app.settings["particles"])
        self.trail: deque = deque(maxlen=TRAIL)
        self.bank = self.bank_v = 0.0
        self.stage = game.stage
        self.since = 99.0                    # steps since the craft came into this place
        self.hot: dict = {}                  # wall -> how brightly it answers: it landed, or it was brushed past
        self.jolt = 0.0                      # a wall that lands shakes the floor a little
        self.dolly = 0.0
        self.last_t = None
        self.dt = 1 / 60
        self.view_proj = np.eye(4)
        self.exit_side = None                # after the end: (how far out, which way) the opening was
        self.hud = Hud(self, host.gfx.icons, host.shared("hex_pulse.pictures", Pictures))

    # ------------------------------------------------------------------ moments
    def fx(self, kind: str, **kw) -> None:
        """A moment worth showing: ``start``, ``place``, ``level``, ``wall``, ``beat``, ``far``, ``touch``, ``break``, ``close`` or ``end``."""
        g = self.game
        at = self.spot(0.35)
        if kind in ("level", "place"):
            self.stage = g.stage
            self.since = 0.0 if kind == "level" else ARRIVE - 3.0
            self.trail.clear()
            self.fx3d.clear()
            self.life.clear()
        elif kind == "beat":
            self.life.beat(0.35)
        elif kind == "wall":
            row = kw["row"]
            self.jolt = 1.0
            self.hot[id(row)] = 0.7
            self.life.beat(1.0)
            self.fx3d.land(PLACES[self.stage], [((s + 0.5) * SECTOR + g.rot, row.a / UNIT) for s in range(6) if (row.mask >> s) & 1])
        elif kind == "far":
            self.life.far(PLACES[self.stage], kw["angle"])
        elif kind == "touch":
            self.jolt = 2.2
            self.life.beat(1.6)
            self.fx3d.touch(at, PLACES[self.stage], g.accent)
        elif kind == "break":
            self.fx3d.shatter((kw["sector"] + 0.5) * SECTOR + g.rot, kw["row"].a / UNIT)
        elif kind == "close":
            self.hot[id(kw["row"])] = 1.0
            self.fx3d.close(at, g.rot + g.pa, kw["side"], g.accent)
        elif kind == "end":
            self.fx3d.end(at, g.accent)
        self.hud.event(kind, **kw)

    def spot(self, y: float = 0.0) -> tuple:
        a = self.game.rot + self.game.pa
        return math.cos(a) * ORBIT_M, y, math.sin(a) * ORBIT_M

    def _motion(self) -> None:
        g = self.game
        dt = 1 / 60 if self.last_t is None else max(0.0, min(0.1, g.time - self.last_t))
        self.last_t, self.dt = g.time, dt
        self.since += dt / g.track.step
        self.jolt *= math.exp(-dt * 11)
        for _ in range(4):                                        # it leans into a turn, swings a little past, and comes back
            self.bank_v += ((g.pv / g.omega - self.bank) * 420 - self.bank_v * 24) * dt / 4
            self.bank += self.bank_v * dt / 4
        self.dolly += ((1.0 if g.dead else 0.0) - self.dolly) * min(1.0, dt * 3.2)
        for k in list(self.hot):
            self.hot[k] *= math.exp(-dt * 4.0)
            if self.hot[k] < 0.02:
                del self.hot[k]
        if not g.dead and not g.frozen:
            self.trail.append(g.rot + g.pa)
        self.fx3d.update(dt)
        self.life.update(dt)

    # ------------------------------------------------------------------ the camera
    def falling(self) -> tuple[float, float]:
        """(how far down through the core the camera is, how far above the new place), both 0 to 1."""
        g = self.game
        if not g.started or g.dead:
            down = 0.0
        else:
            down = min(1.0, max(0.0, 1 - g.fall / DIVE)) ** 2.4
        return down, max(0.0, 1 - self.since / ARRIVE) ** 3

    def drop(self) -> float:
        """How high the craft still is over a new floor: it comes down with the camera, and touches when the game says so."""
        return 3.4 * max(0.0, 1 - self.since / TOUCH) ** 2 if self.game.started else 0.0

    def camera(self) -> Camera:
        g = self.game
        lean = 0.0 if g.reduced_motion else 1.0
        t = g.time
        eye = EYE + np.array((0.45 * math.sin(t * 0.31), -0.10 * g.pulse - 0.10 * self.jolt, 0.3 * math.cos(t * 0.23))) * lean
        at = LOOK.copy()
        down, above = (q * lean for q in self.falling())
        eye = eye * (1 - down) + np.array((0.0, 1.5, 0.35)) * down + np.array((0.0, 24.0, 5.0)) * above
        at = at * (1 - down)
        c = np.array(self.spot(0.3)) + (0.0, 0.0, 2.3)            # a little below the craft: the panel takes the foot of the picture
        q = 0.40 * self.dolly
        eye, at = eye * (1 - q) + (c + (0, 0, 1)) * q, at * (1 - 2 * q) + c * 2 * q
        ox, oy = g.shake.offset
        jog = np.array((ox * 0.01, 0.0, oy * 0.01))
        aspect = self.ui_size[0] / self.ui_size[1]
        half = math.tan(math.radians(FOV / 2)) * max(1.0, 1.32 / aspect)     # a tall window: as much to the sides
        return Camera(position=tuple(eye + jog), target=tuple(at + jog), fov=math.degrees(2 * math.atan(half)), near=0.3, far=400.0)

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g, art, r = self.game, self.art, self.r
        self.ui_size = gfx.ui_size
        self._motion()
        art.work()
        p, walls = art.place(self.stage)
        frame = gfx.frame(4)
        down, above = self.falling()
        light = p.post.get("exposure", 1.0) * (1 - 0.35 * self.dolly)
        light *= 1 + 5.0 * down ** 1.5 + 4.0 * max(0.0, 1 - self.since / 2.2) ** 2 if not g.reduced_motion else 1.0
        frame.post = {**DEFAULT_POST, "bloom": 0.06, "vignette": 0.3, **p.post, "exposure": light, "saturation": 1.0 - 0.6 * self.dolly}
        beat = 0.0 if g.reduced_motion else g.pulse
        colour, power = p.glow
        cam = self.camera()
        lights = [PointLight((0, 1.6, 0), colour, power * (1 + 0.6 * beat), 12.0, soft=0.8, seen=True), *p.lights]
        if not g.dead:
            x, _y, z = self.spot()
            lights.append(PointLight((x, 1.1, z), (235, 242, 255), 2.6, 3.5, soft=0.4, seen=True))
        lights += self.fx3d.lights()
        sides = self.sides()
        if p.shine:                                              # what a wall gives off falls on the floor before it
            for a, th, up, q, *_rest in sorted(sides)[:max(0, 34 - len(lights))]:
                lights.append(PointLight((math.cos(q) * (a + th / 2), 0.35, math.sin(q) * (a + th / 2)), colour, power * p.shine * up, 4.2, soft=0.7, seen=True))
        r.cascades, r.reflection_plane = p.shadow, p.mirror
        r.begin(cam, p.env, lights=lights, fog=p.fog, time=g.time)
        self._place(p, beat)
        walls.draw(r, sides)
        if not g.dead:
            self._craft(colour)
        if self.exit_side is not None:                           # after the end: here is where it could have gone
            far, q = self.exit_side
            r.draw(art.box, art.neon, m3.rotate_y(-q) @ m3.translate(far, 0.05, 0) @ m3.scale(0.16, 0.05, 2 * far * math.tan(SECTOR / 2) * 0.86), tint=lin((120, 255, 190), 2.6 * self.dolly))
        self.fx3d.draw(r, art, cam)
        if not g.reduced_motion:
            self.life.draw(r, art, PLACES[self.stage])
        self.view_proj = cam.projection(gfx.size[0] / max(1, gfx.size[1])) @ cam.view()
        frame.begin((0.0, 0.0, 0.0))
        r.render(frame)
        frame.end(gfx.screen)
        if self.show_hud:
            self.hud.draw(gfx, self.dt)

    def project(self, p) -> tuple[float, float]:
        """Where a place in the world is on the screen, in UI pixels."""
        v = self.view_proj @ np.array([*p, 1.0])
        w = max(v[3], 1e-6)
        return ((v[0] / w * 0.5 + 0.5) * self.ui_size[0], (0.5 - v[1] / w * 0.5) * self.ui_size[1])

    # ------------------------------------------------------------------ pieces
    def _place(self, p: Place, beat: float) -> None:
        g, r = self.game, self.r
        turn = m3.rotate_y(-g.rot)
        life, still, line = self.life, g.reduced_motion, 0
        glow = 1.0 if still else life.glow()
        for m, k in p.still:
            q = 1.0
            if k == "dim":
                q, line = 1.0 if still else life.line(line), line + 1
            elif k == "melt":
                q = glow
            r.draw(m, p.mat[k], turn if still or k != "cloud" else turn @ life.shift(k), tint=(q, q, q, 1.0))
        for m, k, ms, ts in p.many:
            if k == "glass":
                ts = np.tile((glow, glow, glow, 1.0), (len(ms), 1))
            r.draw_instanced(m, p.mat[k], turn[None] @ ms, ts)
        hand = g._hand(g.now if g.started else g.idle)
        for i, (m, k, at, speed, phase) in enumerate(p.wheels):   # the wheels go round by a tooth or so on every beat
            slip = 0.0 if still or i != life.slipping else 0.22 * life.slip * math.cos(life.slip * 9)
            r.draw(m, p.mat[k], turn @ m3.translate(*at) @ m3.rotate_y(phase + hand * speed * 0.5 + slip))
        s = 1 + 0.12 * beat
        dim = 1.0 - 0.7 * self.dolly
        r.draw(self.art.orb if p.name == "above" else self.art.gem, p.mat["core"], turn @ m3.rotate_y(SECTOR / 2) @ m3.translate(0, 0.28, 0) @ m3.scale(s), tint=(dim, dim, dim, 1.0))
        # the core's rim fills, side by side, until the craft falls through
        full = 6 * (1 - g.fall / (g.track.end - g.track.start)) if g.started else 0.0
        k = np.clip(full - np.arange(6), 0.0, 1.0)
        ms, ts = [], []
        glow = np.array(lin(p.glow[0])[:3])
        for i in range(6):
            wide = 2 * CORE_M * math.tan(SECTOR / 2)
            base = turn @ m3.rotate_y(-(i + 0.5) * SECTOR)
            ms.append(base @ m3.translate(CORE_M, 0.02, 0) @ m3.scale(0.05, 0.03, wide))
            ts.append((*(glow * 0.25), 1.0))
            if k[i] > 0.01:
                ms.append(base @ m3.translate(CORE_M, 0.035, wide * (k[i] - 1) / 2) @ m3.scale(0.08, 0.04, wide * k[i]))
                ts.append((*(glow * 3.0 * dim), 1.0))
        r.draw_instanced(self.art.box, self.art.neon, np.array(ms), np.array(ts))

    def sides(self) -> list:
        """Every closed side of every wall that can be seen just now, as ``places.Walls`` wants them (tests read it too)."""
        g = self.game
        out = []
        for n, row in enumerate(g.rows):
            a, th = row.a / UNIT, row.th / UNIT
            if not row.mask or a > FLOOR - 0.15 or a + th < CORE_M + 0.1:
                continue
            end = min(a + th, FLOOR - 0.12)
            a0 = max(a, CORE_M)                                   # what has gone into the core is not seen
            up = ease((FLOOR - 0.1 - a) / 0.9) * min(1.0, 0.25 + (a + th - CORE_M) / 0.6)
            up *= 1 + 0.12 * self.hot.get(id(row), 0.0)
            q0 = g.rot + row.twist(g.now)
            for s in range(6):
                if not (row.mask >> s) & 1:
                    continue
                thin = (row.thin >> s) & 1
                left, right = (((row.mask >> n_) & 1) and ((row.thin >> n_) & 1) == thin for n_ in ((s - 1) % 6, (s + 1) % 6))
                out.append((a0, end - a0, up * (0.62 if thin else 1.0), q0 + (s + 0.5) * SECTOR, int(row.T) + s, thin, not left, not right))
        gap = self.way_out() if g.dead else None
        self.exit_side = None if gap is None else (g.hit_row.a / UNIT, (gap + 0.5) * SECTOR + g.rot)
        return out

    def _craft(self, colour) -> None:
        g, art, r = self.game, self.art, self.r
        q = g.rot + g.pa
        lean = 0.0 if g.reduced_motion else self.bank
        x, y, z = self.spot(0.34 + (0.0 if g.reduced_motion else self.drop()))
        m = m3.translate(x, y, z) @ m3.rotate_y(-q + 0.32 * lean) @ m3.rotate_x(-0.45 * lean) @ m3.scale(1.75) @ m3.translate(-0.14, 0, 0)
        cold = min(1.0, g.chill * 3)
        r.draw(art.craft, art.white, m, tint=(1 - 0.55 * cold, 1 - 0.12 * cold, 1.0, 1.0))
        r.draw(art.box, art.neon, m @ m3.translate(-0.17 - 0.09 * abs(lean), 0.03, 0) @ m3.scale(0.07 + 0.18 * abs(lean), 0.05, 0.2), tint=lin(colour, 5.0 * (1 - 0.8 * cold)))
        n = len(self.trail)
        if n > 2:
            a = np.array(self.trail)
            p = np.stack([np.cos(a), np.zeros(n), np.sin(a)], 1) * (ORBIT_M - 0.36) + (0, 0.30, 0)
            d = np.diff(p, axis=0)
            ln = np.linalg.norm(d, axis=1)
            keep = (ln > 0.004) & (ln < 1.2)
            if keep.any():
                mid, ang = ((p[1:] + p[:-1]) / 2)[keep], np.arctan2(d[keep, 2], d[keep, 0])
                k = (np.arange(1, n) / n)[keep] ** 2
                w = np.zeros((len(mid), 4, 4))
                w[:, 0, 0], w[:, 2, 0] = np.cos(ang) * ln[keep] * 1.05, np.sin(ang) * ln[keep] * 1.05
                w[:, 1, 1] = 0.02
                w[:, 0, 2], w[:, 2, 2] = -np.sin(ang) * (0.03 + 0.09 * k), np.cos(ang) * (0.03 + 0.09 * k)
                w[:, :3, 3], w[:, 3, 3] = mid, 1.0
                tint = np.ones((len(mid), 4))
                tint[:, :3] = np.array(lin(colour)[:3]) * (1.4 * k)[:, None]
                r.draw_instanced(art.box, art.echo, w, tint)

    def way_out(self):
        """After the end: the open side of the wall that was hit nearest to the craft, or None."""
        g = self.game
        row = g.hit_row
        gaps = [] if row is None else [s for s in range(6) if not (row.mask >> s) & 1]
        return min(gaps, key=lambda s: _ang_dist(g.pa, (s + 0.5) * SECTOR)) if gaps else None

    def release(self) -> None:
        self.fx3d.clear()

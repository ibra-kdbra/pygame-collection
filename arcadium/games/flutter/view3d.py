"""Flutter drawn by the engine: the drowned colonnade, one day going by in it, the wind, and a moth with its own light.

The view only reads the game's state; the rules stay in ``game.py`` and are the same in both windows. A gate is drawn exactly
where the game has it: 100 of its pixels are a metre (``art3d``). Moments worth showing arrive through ``fx``.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import fx3d
from ...engine import math3d as m3
from ...engine.ahead import Ahead
from ...engine.environment import EnvironmentBlend, sun_direction
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import PointLight, Renderer3D
from . import art3d
from .game import MOTH_X, _ease
from .hud3d import Hud

RINGS = 1.7                                         # seconds a ripple lasts
SCALES = np.array((*art3d.lin((255, 190, 104), 3.2), 1.0))      # what comes off its wings


class Kit:
    """What every run shares for as long as the window is open. The four skies are painted on a background thread and sent to
    the graphics card one in a frame, so that no hour has to be waited for while you fly."""

    def __init__(self, host):
        self.ctx = ctx = host.ctx
        self.ahead = Ahead(threaded=not host.headless)
        self.skies: dict = {}
        for key, hour in art3d.HOURS.items():
            self.ahead.ask(key, lambda hour=hour: art3d.painted(hour))
        self.sending = {key: self._send(key) for key in art3d.HOURS}
        self.garden = art3d.Garden(ctx)
        self.r = r = Renderer3D(ctx, (1280, 720), shadow_size=2048, cascades=2)
        r.reflection_plane, r.reflection_scale = 0.0, 0.5
        r.shadow_distance, r.shadow_near, r.ssao_radius = 46.0, 8.0, 0.35

    def _send(self, key: str):
        for env in art3d.environment(self.ctx, art3d.HOURS[key], self.ahead.get(key)):
            if env is not None:
                self.skies[key] = env
                self.ahead.drop(key)
            yield

    def sky(self, key: str):
        while key not in self.skies:
            next(self.sending[key])
        return self.skies[key]

    def work(self) -> None:
        """One step in a frame."""
        for key in art3d.HOURS:
            if key not in self.skies and self.ahead.threaded:
                if self.ahead.ready(key):
                    next(self.sending[key])
                return

    def release(self) -> None:
        for env in self.skies.values():
            env.release()
        self.garden.release()
        self.r.release()


class FlutterView:
    """Draws one run."""

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("flutter.kit", lambda _c: Kit(host))
        self.ui_size = host.gfx.ui_size
        self.much = float(game.app.settings["particles"])
        self.rng = np.random.default_rng(2)
        self.dust = fx3d.Pool(500, gravity=0.35, drag=0.9)          # scales in the light
        self.drops = fx3d.Pool(260, gravity=9.0, drag=0.2)          # water and chips
        self.air = fx3d.Pool(420, drag=0.0)                         # what a gust carries
        self.rings: list = []                                       # [x, z, age, how large]
        self.hour = art3d.day(game.phase)[0]
        self.last_t, self.dt = None, 1 / 60
        self.glow, self.fallen, self.pitch, self.breeze = 1.0, 0.0, 0.0, 0.0
        self.push, self.brush = 0.0, 0.0                            # how far the wind has carried the camera; a close call fading
        self.view_proj = np.eye(4)
        self.show_hud = True
        self.hud = Hud(self, host.gfx.icons)

    @property
    def long_score(self) -> bool:
        """Whether an upright screen has room for the score alone."""
        return self.game.score >= 1000

    # ------------------------------------------------------------------ moments
    def fx(self, kind: str, **kw) -> None:
        """A moment worth showing: ``flap``, ``gate``, ``spark``, ``hour``, ``hit`` or ``splash``."""
        g = self.game
        x, y, _z = art3d.at(MOTH_X, g.my)
        if kind == "flap":
            self._scales(4, 0.35)
        elif kind == "gate":                                        # its air reaches the water at the foot of the column
            self.rings.append([x, 0.35, 0.0, 1.5])
            if kw["close"]:                                         # brushed the marble: scales come off
                self._scales(26, 0.9)
                self.brush = 1.0
        elif kind == "spark":
            x, y, _z = art3d.at(*kw["spot"])
            self._burst(self.dust, (x, y, 0.1), 12, 1.1, (0.35, 0.8), (0.014, 0.030), (*art3d.lin((255, 214, 130), 5.0), 1.0))
        elif kind == "hit":
            self._scales(40, 1.3)
            if not kw["ground"]:                                    # dust and chips off the marble
                stone = np.array(art3d.lin(self.hour.stone, 0.5 * self.hour.level))
                self._burst(self.drops, (x + 0.12, y, 0.2), 26, 1.8, (0.5, 1.1), (0.012, 0.034), (*stone, 1.0))
        elif kind == "splash":
            n = int(46 * self.much)
            a, out = self.rng.uniform(0, math.tau, n), self.rng.uniform(0.35, 1.25, n)
            vel = np.stack([np.cos(a) * out, self.rng.uniform(1.6, 3.9, n), np.sin(a) * out], axis=1)
            colour = (*np.array(art3d.lin(self.hour.horizon, 3.0 * self.hour.level)), 1.0)
            self.drops.spawn(np.tile((x, 0.03, self._aside()), (n, 1)), vel, self.rng.uniform(0.5, 1.0, n), self.rng.uniform(0.024, 0.062, n), colour)
            self.rings += [[x, self._aside(), -0.16 * k, 2.6 - 0.5 * k] for k in range(3)]
        self.hud.event(kind, self.project((x, y, 0.0)), **kw)

    def _burst(self, pool, p, n: int, speed: float, life, size, colour) -> None:
        n = int(n * self.much)
        way = self.rng.normal(size=(n, 3))
        way *= speed * self.rng.uniform(0.3, 1.0, (n, 1)) / np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-6)
        pool.spawn(np.tile(p, (n, 1)), way, self.rng.uniform(*life, n), self.rng.uniform(*size, n), colour)

    def _scales(self, n: int, spread: float) -> None:
        n = int(n * self.much)
        x, y, _z = art3d.at(MOTH_X, self.game.my)
        self.dust.spawn(np.array((x - 0.2, y, self._aside())) + self.rng.normal(0, 0.07, (n, 3)), (-self._pace() * 0.55, -0.05, 0.0) + self.rng.normal(0, spread, (n, 3)),
                        self.rng.uniform(0.7, 2.0, n), self.rng.uniform(0.012, 0.028, n), SCALES)

    def _flare(self, gate) -> float:
        """The lamps of a gate leap up in the air you leave behind as you pass between them."""
        return 1.0 + 0.9 * math.exp((gate.x - MOTH_X) / 70.0) if gate.passed else 1.0

    def _pace(self) -> float:
        g = self.game
        return g.speed * art3d.PX if g.started and not g.dead else 0.0

    def _aside(self) -> float:
        """Out of the row of columns: whoever hits one falls past the front of it, not through it."""
        return 1.0 * float(_ease(min(1.0, self.fallen / 0.4)))

    # ------------------------------------------------------------------ what moves by itself
    def _motion(self) -> None:
        g = self.game
        dt = 1 / 60 if self.last_t is None else max(0.0, min(0.1, g.time - self.last_t))
        self.last_t, self.dt = g.time, dt
        self.hour = art3d.day(g.phase)[0]
        if g.dead and not g.frozen:
            self.fallen += dt
        self.glow += ((0.0 if g.landed else 0.55 if g.dead else 1.0) - self.glow) * min(1.0, dt * (5.0 if g.landed else 9.0))
        self.pitch = self.pitch * math.exp(-dt * 7) if g.landed else math.radians(g.angle) * 0.8
        # a warning stirs the reeds; the gust itself bends them
        want = 0.0 if g.dead else {"calm": 0.0, "warn": 0.35, "gust": 1.0}[g.wind_state]
        self.breeze += (want - self.breeze) * min(1.0, dt * 4)
        self.push += ((0.0 if g.dead else -g.wind_dir * g.wind_level) - self.push) * min(1.0, dt * 2.5)
        self.brush *= math.exp(-dt * 6)
        carried = -self._pace() * dt
        for pool in (self.dust, self.drops, self.air):
            pool.update(dt)
        self.drops.life[(self.drops.pos[:, 1] < 0.0) & (self.drops.vel[:, 1] < 0.0)] = 0.0       # back in the water
        for q in self.rings:
            q[0] += carried
            q[2] += dt
        self.rings = [q for q in self.rings if q[2] < RINGS]
        if not g.dead and self.rng.random() < dt * 34 * self.much:
            self._scales(1, 0.16)
        if self.breeze > 0.05 and not g.reduced_motion:
            self._gust(dt)

    def _gust(self, dt: float) -> None:
        """Air has no colour: it is seen by the drops it tears off the water, or the petals it shakes from the ivy overhead."""
        n = self.rng.poisson(170 * dt * self.breeze * self.much)
        if not n:
            return
        up = self.game.wind_dir < 0
        x, z = self.rng.uniform(-3.5, 11.0, n), self.rng.uniform(-4.0, 1.6, n)
        y = np.zeros(n) + 0.03 if up else np.full(n, art3d.BEAM[0] - 0.1)
        rise = self.rng.uniform(4.6, 7.4, n) * (1 if up else -1) * (0.45 + 0.55 * self.breeze)
        colour = np.array((*art3d.lin((206, 228, 255) if up else (255, 206, 214), (2.0 if up else 2.3) * (0.35 + 0.65 * self.hour.level)), 1.0))
        self.air.spawn(np.stack([x, y, z], axis=1), np.stack([np.full(n, -0.5) - self._pace() * 0.5, rise, np.zeros(n)], axis=1), 6.4 / np.abs(rise), self.rng.uniform(0.016, 0.034, n), colour)

    # ------------------------------------------------------------------ the picture
    def light(self):
        """The sky and the light of this moment."""
        _hour, a, b, t = art3d.day(self.game.phase)
        kit = self.kit
        if t in (0.0, 1.0):
            return kit.sky(b if t else a)
        env = EnvironmentBlend(kit.sky(a), kit.sky(b), t)
        env.sun, env.sun_color = art3d.shine(self.hour)
        return env

    def camera(self):
        g, t = self.game, self.game.time
        sway = (0.0, 0.0) if g.reduced_motion else (0.05 * math.sin(t * 0.4) + 0.05 * self.brush * math.sin(t * 60), 0.03 * math.sin(t * 0.31) + 0.16 * self.push)
        ox, oy = g.shake.offset
        return art3d.camera(self.ui_size[0] / self.ui_size[1], (sway[0] + ox * 0.006, sway[1] + oy * 0.006))

    def draw(self, gfx) -> None:
        g, kit = self.game, self.kit
        self.ui_size = gfx.ui_size
        self._motion()
        kit.work()
        r, garden, hour, t = kit.r, kit.garden, self.hour, g.time
        garden.dress(hour)
        aspect = self.ui_size[0] / self.ui_size[1]
        cam = self.camera()
        self.view_proj = cam.projection(aspect) @ cam.view()
        x, y, _z = art3d.at(MOTH_X, g.my)
        moth = (x, y, self._aside())
        flicker = 1.0 if g.reduced_motion else 1 + 0.05 * math.sin(t * 9) + 0.25 * g.flap_pop
        lights = [PointLight((x - 0.15, y + 0.02, moth[2] + 0.6), (255, 176, 96), 2.6 * hour.lamps * flicker * self.glow, 5.5, soft=0.9, seen=True)]
        near = (-(cam.position[0]) / art3d.PX - 900 * max(1.0, aspect), 300 + 610 * aspect)
        shown = [(k, *(art3d.at(k.x, k.gy + s * k.gh / 2)[:2] for s in (-1, 1))) for k in g.gates if near[0] < k.x < near[1]]
        for k, top, low in shown:
            colour = art3d.COOL if k.amp else art3d.WARM
            flare = self._flare(k)
            for (gx, gy), way in ((top, -1), (low, 1)):
                lights.append(PointLight((gx, gy + 0.30 * way, 0.45), colour, 1.5 * hour.lamps * flare, 3.6, soft=0.4, seen=True))
        r.wind = (0.5 + 2.4 * self.breeze, 0.2 + 0.5 * self.breeze)
        garden.mat["water"].normal_scale = 0.5 + 0.7 * self.breeze
        r.begin(cam, self.light(), lights=lights, fog=art3d.fog(hour), time=t)
        r.back_light = (sun_direction(math.radians(28), math.radians(118)), art3d.lin(hour.stone, hour.fill * hour.level * 1.6))
        garden.scenery(r, hour, g.scroll * art3d.PX, t)
        for k, top, low in shown:
            garden.gate(top[0], top[1], low[1], bool(k.amp), int(k.base) % 3, 2.2 * (0.55 + 0.45 * hour.lamps) * self._flare(k))
        for sx, sy, ph, missed in g.sparks:
            if near[0] < sx < near[1]:
                garden.spark(art3d.at(sx, sy + 4 * math.sin(t * 3 + ph)), t + ph, 0.6 if missed else 1.0)
        garden.draw_all(r)
        garden.fly(r, moth, self.pitch, self._beat(), glow=self.glow)
        self._loose(r)
        frame = gfx.frame(4)
        frame.post = {**DEFAULT_POST, "bloom": 0.075, "exposure": hour.exposure, "vignette": 0.28, "contrast": 1.03}
        frame.begin((0.0, 0.0, 0.0))
        r.render(frame)
        frame.end(gfx.screen)
        if self.show_hud:
            self.hud.draw(gfx, self.dt)

    def _beat(self) -> float:
        """How high its wings are: a full stroke after a press, a slow hover before the start, spread out on the water."""
        g = self.game
        if g.landed:
            return -1.15
        if g.dead:
            return 0.5 * math.sin(g.time * 34)
        if g.flap_pop < 0.02:
            return 0.55 + 0.25 * math.cos(g.wing * 0.9)
        k = min(1.0, g.flap_pop * 2)
        return math.cos((1 - g.flap_pop) * math.tau) * (0.25 + 0.75 * k) + 0.55 * (1 - k)

    def _loose(self, r) -> None:
        """Scales, drops, what the wind carries, and ripples."""
        garden, zero = self.kit.garden, np.zeros(3)
        for pool, long in ((self.dust, 1.0), (self.drops, 1.0), (self.air, 14.0)):
            idx = pool.alive
            if not len(idx):
                continue
            m = fx3d.card_matrices(pool.pos[idx], pool.scale[idx], *np.eye(3), zero)
            m[:, 1, 1] *= long                                      # the air is drawn out along its way
            c = pool.color[idx].copy()
            c[:, :3] *= (pool.fade(idx) if long == 1.0 else np.sin(math.pi * pool.fade(idx)))[:, None]
            r.draw_instanced(garden.card, garden.mat["halo"], m.astype(np.float32), c.astype(np.float32))
        seen = [q for q in self.rings if q[2] > 0]
        if seen:
            colour = np.array(art3d.lin(self.hour.horizon, 0.75 * self.hour.level))
            ms = np.array([m3.translate(x, 0.03, z) @ m3.rotate_x(-math.pi / 2) @ m3.scale(0.15 + size * (1 - (1 - age / RINGS) ** 2)) for x, z, age, size in seen], np.float32)
            ts = np.array([(*(colour * (1 - age / RINGS) ** 1.5), 1.0) for _x, _z, age, _s in seen], np.float32)
            r.draw_instanced(garden.card, garden.mat["ring"], ms, ts)

    def project(self, p) -> tuple[float, float]:
        """Where a place in the world is on the screen, in UI pixels."""
        v = self.view_proj @ np.array([*p, 1.0])
        w = max(v[3], 1e-6)
        return (v[0] / w * 0.5 + 0.5) * self.ui_size[0], (0.5 - v[1] / w * 0.5) * self.ui_size[1]

    def release(self) -> None:
        for pool in (self.dust, self.drops, self.air):
            pool.clear()

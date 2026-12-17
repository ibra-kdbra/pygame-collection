"""Hyperdrive drawn by the engine: the sector worlds from ``art3d`` and a HUD at the screen's resolution.

The view only reads the game's state; the rules stay in ``game.py`` and are the
same in both windows. The game measures everything by distance along the run
(``d``), ahead of the ship at ``d - dist``; here forward is -z, so a hazard
stands at z = -(d - dist) with the ship at z = 0. Positions the game keeps for
effects (floating text, particles) are in its 1280 x 720 frame; ``project``
places them for this camera and the HUD maps them to UI pixels.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine.environment import Environment
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import Camera, Fog, PointLight, Renderer3D
from ...gfx.particles import COLOR, END, KIND, LIFE, MAX, SIZE, VX, VY, X, Y
from ...shell import kit
from .art3d import Art, lin, sector_for
from .effects3d import Effects

CLASSIC = (1280, 720)
SIGHT = 105.0                 # hazards rise out of the grid this far ahead (the classic window's fog line)
RISE = 16.0                   # ... and stand at full height this much closer
LANE_EDGE = 7.1               # the lines either side of the lane (the classic window's rails)


def _mix(a, b, t: float) -> tuple:
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(len(a)))


def _smooth(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


class HyperView:
    """Owns the sector skies of one run; draws one frame of the game."""

    def __init__(self, host, game):
        self.ctx = host.ctx
        self.game = game
        # made once per window and kept between runs: restarting a run costs nothing
        self.art = host.shared("hyperdrive.art", Art)
        self.r = host.shared("hyperdrive.renderer", lambda c: Renderer3D(c, (1280, 720), shadow_size=1024,
                                                                         cascades=0))
        self.envs: dict = {}
        self.ui_size = (1920.0, 1080.0)
        self.rng = np.random.default_rng(5)        # scenery only: never the game's random numbers
        self.props: dict = {}
        self.sky_props: dict = {}
        self.view_proj = None
        self.show_hud = True
        self.fx3d = Effects(seed=11)
        self.last_t = None
        self.last_dist = game.dist
        self.cam_x = game.x * 0.6           # the camera trails the ship sideways
        self.fov_kick = 0.0                 # a moment's change of field of view (degrees): passes, boosts, crashes
        self.roll_kick = 0.0                # a moment's tilt of the camera (radians): crashes
        self.tilt = [0.0, 0.0]              # the ship's flinch away from a block it scraped past: angle, rate
        self.crash_at = None                # (distance, time) of the crash: the camera stops there
        self._environment(0)

    # ------------------------------------------------------------------ moments
    def fx(self, kind: str, **kw) -> None:
        """A moment in the game worth showing: ``launch``, ``near``, ``wall``, ``orb``, ``sector`` or ``crash``."""
        g = self.game
        calm = 0.4 if g.reduced_motion else 1.0
        pal = g.pal
        if kind == "launch":
            self.fov_kick += 5.0 * calm
        elif kind == "near":
            side, close = kw["side"], kw["close"]
            self.fx3d.near(g.x, side, kw["colour"], close)
            self.fov_kick += (1.5 + 2.0 * close) * calm
            self.tilt[1] += side * (0.6 + 0.8 * close) * calm       # the wing on the block's side lifts away
        elif kind == "wall":
            self.fov_kick += 1.2 * calm
        elif kind == "orb":
            self.fx3d.orb((kw["x"], kw["y"], -kw["z"]), pal["orb"])
            if kw.get("boost"):
                self.fx3d.boost(g.x, pal["accent"])
                self.fov_kick += 4.0 * calm
        elif kind == "crash":
            self.crash_at = (g.dist, g.time)
            self.fx3d.crash(g.x, (pal["accent"], (255, 255, 255), pal["orb"], (255, 90, 90)), g.v)
            self.fov_kick -= 6.0 * calm
            self.roll_kick += 0.07 * calm * (1.0 if g.bank >= 0 else -1.0)

    def _motion(self) -> None:
        """Advance the camera, the ship's flinch and the effects by the game's time since the last frame."""
        g = self.game
        dt = 1 / 60 if self.last_t is None else max(0.0, min(0.1, g.time - self.last_t))
        self.last_t = g.time
        step = max(0.0, g.dist - self.last_dist)
        self.last_dist = g.dist
        self.cam_x += (g.x * 0.6 - self.cam_x) * min(1.0, dt * 7.0)
        self.fov_kick *= math.exp(-dt * 3.5)
        self.roll_kick *= math.exp(-dt * 5.0)
        t = self.tilt                                       # a stiff spring that settles with one small rebound
        t[1] += (-t[0] * 140.0 - t[1] * 11.0) * dt
        t[0] += t[1] * dt
        self.fx3d.update(dt, step)

    def warp(self) -> float:
        """How strongly lines of light stream past (0..1): near top speed, under boost and in a jump."""
        g = self.game
        if g.reduced_motion:
            return 0.0
        return max(max(0.0, min(1.0, (g.v - 40.0) / 30.0)), 0.9 * g.boost_k, self.jump())

    # ------------------------------------------------------------------ sectors
    def _environment(self, i: int) -> Environment:
        s = sector_for(i)
        env = self.envs.get(s.key)
        if env is None:
            env = self.envs[s.key] = Environment.night(
                self.ctx, zenith=s.zenith, horizon=s.horizon, glow=s.glow, ground=s.floor, moon_intensity=0.15,
                moon_elevation=math.radians(55), stars=s.stars, size=(1024, 512), samples=48)
        return env

    def shown(self) -> int:
        """The sector whose world is on screen: the new one from halfway through a change."""
        g = self.game
        return g.pal_to if g.pal_mix >= 0.5 else g.pal_from

    def jump(self) -> float:
        """How bright the jump between two worlds is (0..1); it peaks as the worlds swap."""
        g = self.game
        if g.pal_mix >= 1.0 or g.pal_from == g.pal_to:
            return 0.0
        return _smooth(1.0 - abs(g.pal_mix - 0.5) / 0.24)

    def _street(self, s, dist: float) -> list:
        """Props that stream past (monoliths, crystals), kept as distances and moved ahead once passed."""
        got = self.props.get(s.key)
        rng = self.rng
        span = 1100.0 if s.scenery == "monoliths" else 920.0
        if got is None:
            got = []
            if s.scenery == "monoliths":
                for _ in range(46):
                    got.append([rng.choice((-1, 1)) * rng.uniform(30, 260), dist + rng.uniform(40, span),
                                rng.uniform(5, 14), rng.uniform(25, 120)])
            elif s.scenery == "crystals":
                for _ in range(70):
                    got.append([rng.choice((-1, 1)) * rng.uniform(18, 220), dist + rng.uniform(20, span),
                                rng.uniform(2, 9), rng.uniform(4, 34)])
            self.props[s.key] = got
        for p in got:
            while p[1] - dist < -30:
                p[1] += span
        return got

    def _sky_props(self, s) -> list:
        """Props that hang in the sky with the sun (rings, flares): placed once per sector."""
        got = self.sky_props.get(s.key)
        if got is None:
            rng = np.random.default_rng(9)
            if s.scenery == "rings":
                got = [(rng.uniform(-260, 260), -260 - i * 140, rng.uniform(30, 90), rng.uniform(20, 120))
                       for i in range(7)]
            else:
                got = [(rng.uniform(-500, 500), -700 - rng.uniform(0, 200), rng.uniform(60, 160),
                        rng.uniform(-0.6, 0.6)) for _ in range(5)]
            self.sky_props[s.key] = got
        return got

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        idx = self.shown()
        s = sector_for(idx)
        if g.started and g.run_time % 30.0 > 20.0:
            self._environment(g.sector + 1)               # the next world's sky, ready well before it is needed
        if g.pal_mix >= 1.0 and len(self.envs) > 2:       # skies left behind are freed (they come round again later)
            keep = {s.key, sector_for(g.sector + 1).key}
            for key in [k for k in self.envs if k not in keep]:
                self.envs.pop(key).release()
        art, r = self.art, self.r
        mats = art.sector(s)
        pal = g.pal
        a, b = sector_for(g.pal_from), sector_for(g.pal_to)
        mix = g.pal_mix
        jump = self.jump()
        self._motion()
        frame = gfx.frame(4)
        post = dict(DEFAULT_POST)
        post.update(bloom=0.1, threshold=1.0, vignette=0.36, contrast=1.05)
        for key in set(a.post) | set(b.post):
            pa, pb = a.post.get(key, post.get(key)), b.post.get(key, post.get(key))
            post[key] = _mix(pa, pb, mix) if isinstance(pa, tuple) else pa + (pb - pa) * mix
        post["exposure"] = post.get("exposure", 1.0) * (1.0 + 2.2 * jump)
        frame.post = post
        cam = self.camera()
        r.reflection_plane = 0.0 if s.mirror > 0 else None
        fog = Fog(density=a.density + (b.density - a.density) * mix, height_falloff=0.02, color=_mix(a.fog, b.fog, mix),
                  sun_scatter=0.3, max_opacity=0.97)
        r.begin(cam, self._environment(idx), lights=self._lights(pal), fog=fog, time=g.time)
        floor = mats["floor"]
        if s.key != "solar":                              # the grid lines follow the game's colour blend
            floor.emissive = tuple(int(c) for c in pal["grid"])
        # the floor follows the ship, snapped to its 4 m grid so the lines stay put in the world
        r.draw(art.floor, floor, m3.translate(0, 0, -480 + (g.dist % 4.0)))
        edge = [m3.translate(sx * LANE_EDGE, 0.015, -100.0) @ m3.scale(0.07, 0.01, 220.0) for sx in (-1, 1)]
        r.draw_instanced(art.cube, art.glow, edge, [lin(pal["rail"], 0.5)] * 2)
        self._scenery(r, s, mats, g.dist)
        self._hazards(r, pal, mats)
        self._extras(r, pal)
        self.fx3d.draw(r, art, pal["accent"], self.warp())
        if not g.dead:
            self._ship(r, pal)
        aspect = gfx.size[0] / max(1, gfx.size[1])
        self.view_proj = cam.projection(aspect) @ cam.view()
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)
        if self.show_hud:
            self._hud(gfx, pal, jump)

    def camera(self) -> Camera:
        """A chase camera 6 m behind and 2.25 m above the ship. It trails the ship sideways, rolls with it, drops
        back under boost, widens with speed and with each kick, and shivers near top speed."""
        g = self.game
        reduced = g.reduced_motion
        hum = 0.0 if g.dead else math.sin(g.time * 31) * 0.012 * g.boost_k
        ox, oy = g.shake.offset
        jx, jy = ox * 0.01, -oy * 0.01
        k = 0.0 if reduced else max(0.0, min(1.0, (g.v - 45.0) / 30.0))
        jx += math.sin(g.time * 53.0) * 0.007 * k
        jy += math.sin(g.time * 71.0 + 1.3) * 0.012 * k
        roll = (0.0 if reduced else 0.04 * g.bank) + self.roll_kick
        back, rise = 0.0, 0.0
        if self.crash_at is not None:                     # it stops where the ship crashed, and lifts a little,
            back = g.dist - self.crash_at[0]              # while the wreck carries on ahead
            rise = 0.9 * _smooth((g.time - self.crash_at[1]) / 1.2)
        eye = (self.cam_x + jx, 2.25 - 0.15 * g.boost_k + hum + jy + rise, 6.0 + 0.7 * g.boost_k + back)
        target = (g.x * 0.45 + jx * 0.5, 1.0, -14.0 + back)
        fov = 56.0 + (g.fov - 64.0) * 0.8                 # the game's field of view, from its speed and boost
        fov += self.fov_kick + 9.0 * self.jump() * (0.4 if reduced else 1.0)
        return Camera(position=eye, target=target, up=(math.sin(roll), math.cos(roll), 0.0), fov=fov, near=0.2,
                      far=2200.0)

    def project(self, x: float, y: float, z: float):
        """Where a point of the game's world (z ahead of the ship) is in its 1280 x 720 frame, or None."""
        cam = self.camera()
        v = cam.projection(CLASSIC[0] / CLASSIC[1]) @ cam.view() @ np.array([x, y, -z, 1.0])
        if v[3] <= 1e-6:
            return None
        return (CLASSIC[0] / 2 * (1 + v[0] / v[3]), CLASSIC[1] / 2 * (1 - v[1] / v[3]))

    def _lights(self, pal) -> list:
        g = self.game
        # the engines light the floor under the ship; a key light just above it lights the ship alone (it reaches
        # no further, so walls passing the camera stay dark)
        lights = [PointLight((g.x, 0.4, 0.9), pal["accent"], 6.0 + 6.0 * g.boost_k, 5.0),
                  PointLight((g.x, 2.0, 1.0), (255, 255, 255), 7.0, 4.0)]
        if g.dead:
            lights = []
        orbs = sorted((o for o in g.orbs if not o[3] and -5 < o[1] - g.dist < 60), key=lambda o: o[1])[:8]
        for orb in orbs:
            lights.append(PointLight((orb[0], 0.95, -(orb[1] - g.dist)), pal["orb"], 3.0, 6.0))
        posts = 0
        for o in g.obs:
            ahead = o.d - g.dist
            if o.kind != "bar" or not -6 < ahead < 60 or posts >= 10:
                continue
            for side in (-1, 1):
                edge = o.x + side * o.hx
                if abs(edge) < 9.5:                              # in the gap, lighting its floor (not the wall)
                    lights.append(PointLight((edge + side * 1.5, 0.6, -ahead), pal["rail"], 5.0, 7.0))
                    posts += 1
        if g.shock and g.shock < 0.5:
            lights.append(PointLight((g.x, 1.0, self._wreck_z()), (255, 255, 255), 80.0 * (1 - g.shock / 0.5), 16.0))
        return lights + self.fx3d.lights()

    def _wreck_z(self) -> float:
        """Where the ship crashed, relative to where it would be now (the world kept moving after it)."""
        return 0.0 if self.crash_at is None else self.game.dist - self.crash_at[0]

    def _scenery(self, r, s, mats, dist: float) -> None:
        """The sector's horizon: the sun, mountains, rings and flares hang with the sky; monoliths and
        crystals stream past."""
        art, t = self.art, self.game.time
        sc = s.scenery
        if "sun" in mats:
            size = 420 if sc == "ridges" else 760
            r.draw(art.card, mats["sun"], m3.translate(0, 110 if sc == "ridges" else 150, -1500)
                   @ m3.scale(size, size, 1))
        if sc == "ridges":
            r.draw(art.ridges[0], mats["ridge"], m3.translate(120, 0, -700))
            r.draw(art.ridges[1], mats["ridge"], m3.translate(-200, 0, -980) @ m3.scale(1.4, 1.6, 1.0))
        elif sc == "monoliths":
            ms = [m3.translate(x, h / 2 - 2, -(d - dist)) @ m3.scale(w, h, w) for x, d, w, h in self._street(s, dist)]
            r.draw_instanced(art.cube, mats["monolith"], ms)
        elif sc == "crystals":
            ms = [m3.translate(x, -0.5, -(d - dist)) @ m3.rotate_y(x * 0.3) @ m3.scale(w, h, w)
                  for x, d, w, h in self._street(s, dist)]
            r.draw_instanced(art.crystal, mats["crystal"], ms)
            for i, mat in enumerate(mats["aurora"]):
                r.draw(art.card, mat, m3.translate(-150 + i * 380, 190 + i * 30, -1300 - i * 120)
                       @ m3.rotate_y(0.25 - i * 0.5) @ m3.scale(900, 260, 1))
        elif sc == "rings":
            ms = [m3.translate(x, y + 40, z) @ m3.rotate_x(math.pi / 2 + 0.3 * math.sin(i))
                  @ m3.rotate_z(0.4 * i + t * 0.05) @ m3.scale(rad) for i, (x, z, rad, y) in enumerate(self._sky_props(s))]
            r.draw_instanced(art.torus, mats["ring"], ms)
        elif sc == "corona":
            ms = [m3.translate(x, -20, z) @ m3.rotate_y(tilt) @ m3.rotate_z(t * 0.03) @ m3.scale(rad)
                  for x, z, rad, tilt in self._sky_props(s)]
            r.draw_instanced(art.torus, mats["flare"], ms)

    def _hazards(self, r, pal, mats) -> None:
        """Every hazard at the size the game tests against; each gap in a wall is marked by pylons of light.
        Hazards rise out of the grid as they come into sight, where the classic window's fog hides them."""
        g, art = self.game, self.art
        groups: dict = {}
        posts, post_tints = [], []
        rail = pal["rail"]
        for o in g.obs:
            ahead = o.d - g.dist
            if ahead > SIGHT or ahead < -9:
                continue
            k = _smooth((SIGHT - ahead) / RISE)
            if k <= 0.01:
                continue
            z, h = -ahead, o.h * k
            if o.kind == "pyramid":
                key, m = "pyramid", m3.translate(o.x, 0.0, z) @ m3.scale(o.hx * 2, h, o.hz * 2)
            else:
                key, m = "cube", m3.translate(o.x, h / 2, z) @ m3.scale(o.hx * 2, h, o.hz * 2)
            ms, tints = groups.setdefault((key, o.ci % 3), ([], []))
            ms.append(m)
            tints.append(lin(pal["obs"][o.ci % 3], k))
            if o.kind == "bar":
                flare = 1.0 + 1.5 * max(0.0, 1.0 - abs(ahead + 1.0) / 5.0)   # the gap lights up as the ship passes
                for edge in (o.x - o.hx, o.x + o.hx):
                    if abs(edge) < 9.5:                          # the end at the gap, not at the far wall
                        for dz in (-o.hz, o.hz):                 # a slim column at each corner of that end
                            posts.append(m3.translate(edge, (h + 0.6) / 2, z + dz) @ m3.scale(0.14, h + 0.6, 0.14))
                            post_tints.append(lin(rail, 1.1 * k * flare))
        for (key, _ci), (ms, tints) in groups.items():
            r.draw_instanced(art.cube if key == "cube" else art.pyramid, mats["block"], ms, tints)
        if posts:
            r.draw_instanced(art.cube, art.glow, posts, post_tints)

    def _extras(self, r, pal) -> None:
        """Orbs, speed streaks, and the pieces and shock ring of a wrecked ship."""
        g, art = self.game, self.art
        orbs, tints = [], []
        for orb in g.orbs:
            ahead = orb[1] - g.dist
            if orb[3] or ahead > SIGHT or ahead < -9:
                continue
            k = _smooth((SIGHT - ahead) / RISE) * _smooth(1.0 + ahead / 2.5)     # missed orbs fade past the ship
            if k <= 0.01:
                continue
            orbs.append(m3.translate(orb[0], 0.95 + 0.18 * math.sin(orb[2]), -ahead) @ m3.scale(0.62 * k))
            tints.append(lin(pal["orb"], 1.5))
        if orbs:
            r.draw_instanced(art.orb, art.glow, orbs, tints)
        length = min(7.0, 0.5 + g.v * 0.05) * (1 + 0.7 * g.boost_k)
        streaks = []
        for sx, sy, sz in g.streaks:
            near = max(sz, -1.5)                         # cut where it would sweep across the camera
            if sz + length - near > 0.05:
                streaks.append(m3.translate(sx, sy, -(near + sz + length) / 2) @ m3.scale(0.03, 0.03, sz + length - near))
        tint = lin(_mix(pal["accent"], (255, 255, 255), 0.55), 0.35 + 0.3 * g.boost_k)
        r.draw_instanced(art.cube, art.glow, streaks, [tint] * len(streaks))
        if g.shards:
            ms, tints = [], []
            for s in g.shards:
                fade = max(0.0, min(1.0, 1.0 - (s[10] - 0.9) / 0.9))
                size = 0.4 + 0.8 * fade
                ms.append(m3.translate(s[0], s[1], -s[2]) @ m3.rotate_y(s[6]) @ m3.rotate_x(s[7])
                          @ m3.scale(0.3 * size, 0.12 * size, 0.38 * size))
                tints.append(lin(s[11], 0.4 + 1.2 * fade))
            r.draw_instanced(art.cube, art.glow, ms, tints)
        if g.shock and g.shock < 0.7:
            k = g.shock / 0.7
            r.draw(art.torus, art.glow, m3.translate(g.x, 0.6, self._wreck_z()) @ m3.scale(0.5 + 14 * k ** 0.6),
                   tint=lin((255, 255, 255), 2.0 * (1 - k)))

    def ship_matrix(self) -> np.ndarray:
        """The ship hovering over the grid, banked and turned into its steering as in the classic window. It
        flinches away from blocks it scrapes past, lifts its nose under boost and trembles near top speed."""
        g = self.game
        k = 0.0 if g.reduced_motion else max(0.0, min(1.0, (g.v - 45.0) / 30.0))
        y = 0.55 + 0.05 * math.sin(g.time * 3.1) + 0.012 * k * math.sin(g.time * 47.0)
        return (m3.translate(g.x, y, 0.0) @ m3.rotate_y(-g.bank * 0.08) @ m3.rotate_z(-g.bank * 0.48 + self.tilt[0])
                @ m3.rotate_x(0.05 * g.boost_k))

    def _ship(self, r, pal) -> None:
        g, art = self.game, self.art
        ship = art.ship
        m = self.ship_matrix()
        r.draw(ship.hull, art.hull_mat, m)
        r.draw(ship.canopy, art.canopy_mat, m)
        r.draw(ship.wings, art.wing_mat, m)
        accent = pal["accent"]
        r.draw(art.cube, art.glow, m @ ship.spine, tint=lin(accent, 1.2))
        for e in ship.engines:
            r.draw(art.cylinder, art.glow, m @ e, tint=lin(accent, 1.6 + 1.2 * g.boost_k))
        for t in ship.tips:
            r.draw(art.cube, art.glow, m @ t, tint=lin(accent, 1.2))
        # the exhaust: a short, fading line of light behind each engine that stretches with speed and boost
        seg = 0.16 + 0.0025 * g.v + 0.14 * g.boost_k
        trail, tints = [], []
        for sx in (-0.26, 0.26):
            for k in range(2):
                trail.append(m @ m3.translate(sx, 0.05, 0.98 + seg * (k + 0.5)) @ m3.scale(0.1 - k * 0.035, 0.06, seg))
                tints.append(lin(accent, (1.1 + 0.6 * g.boost_k) * (1 - k / 2)))
        r.draw_instanced(art.cube, art.glow, trail, tints)

    # ------------------------------------------------------------------ interface
    def to_ui(self, x: float, y: float) -> tuple[float, float]:
        """A position in the game's 1280 x 720 frame, in UI pixels."""
        w = self.ui_size[0]
        return (w / 2 + (x - CLASSIC[0] / 2) * 1.5, y * 1.5)

    def _hud(self, gfx, pal, jump: float) -> None:
        from .game import SECTOR_NAMES, SECTOR_TIME

        g = self.game
        c = gfx.begin_ui()
        W, H = self.ui_size
        if jump > 0.01:                                     # the jump to the next world, bright as the worlds swap
            glow = _mix((255, 255, 255), sector_for(g.pal_to).glow, 0.3)
            c.rect(0, 0, W, H, (*(int(v) for v in glow), int(215 * jump ** 1.5)))
        self._effects(c)
        accent = tuple(int(v) for v in pal["grid"])
        pattern = SECTOR_NAMES[min(g.sector, len(SECTOR_NAMES) - 1)]
        # sector card: the world, its pattern and the time to the next sector
        kit.glass(c, 48, 40, 420, 112)
        c.text(f"SECTOR {g.sector + 1}", 76, 80, 19, accent, weight="semibold", tracking=0.12)
        c.text(pattern.upper(), 448 - 28, 80, 16, kit.DIM, weight="semibold", align="right", tracking=0.08)
        c.text(sector_for(g.pal_to).name, 76, 118, 30, kit.TEXT, weight="bold")      # where the run is headed
        prog = max(0.0, min(1.0, (g.run_time - SECTOR_TIME * g.sector) / SECTOR_TIME)) if g.started else 0.0
        c.rect(76, 132, 364, 6, (255, 255, 255, 40), radius=3)
        if prog > 0.01:
            c.rect(76, 132, 364 * prog, 6, accent, radius=3)
        # score and best
        c.text("SCORE", W / 2, 66, 19, kit.DIM, weight="semibold", align="center", tracking=0.14)
        c.text(f"{g.score:,}", W / 2, 144, 80, kit.TEXT, weight="bold", align="center",
               shadow=(0, 6, 18, (0, 0, 0, 140)))
        best = g.best
        if best is not None:
            c.text(f"Best  {g.info.fmt(best, g.mode)}", W / 2, 182, 19, kit.DIM, align="center")
        # near misses, the chain and orbs
        right = W - 48
        c.text("NEAR MISSES", right, 66, 19, kit.DIM, weight="semibold", align="right", tracking=0.14)
        c.text(f"{g.near_total}", right, 118, 46, kit.TEXT, weight="bold", align="right")
        y = 138
        if g.near_chain >= 2:
            label = f"×{g.near_chain} NEAR MISS"
            pw = c.measure(label, 22, "bold") + 44
            c.rect(right - pw, y, pw, 44, (*tuple(int(v) for v in pal["obs"][1]), 230), radius=22)
            c.text(label, right - pw / 2, y + 22, 22, (20, 8, 20), weight="bold", align="center", anchor="middle")
            y += 56
        if g.orbs_got:
            c.text(f"{g.orbs_got} {'orb' if g.orbs_got == 1 else 'orbs'}", right, y + 28, 19, kit.DIM, align="right")
        # speed and boost
        cx, cy = W - 210, H - 180
        c.text(f"{g.v * 3.6:.0f}", cx, cy + 18, 76, kit.TEXT, weight="bold", align="center")
        c.text("KM/H", cx, cy + 58, 20, kit.DIM, weight="semibold", align="center", tracking=0.12)
        orb = tuple(int(v) for v in pal["orb"])
        c.rect(cx - 120, cy + 84, 240, 8, (255, 255, 255, 40), radius=4)
        if g.boost_k > 0.01:
            c.rect(cx - 120, cy + 84, 240 * min(1.0, g.boost_k), 8, orb, radius=4)
        c.text("BOOST", cx, cy + 118, 18, kit.DIM, weight="semibold", align="center", tracking=0.12)
        # the new sector's banner, the start prompt and the first tip
        if g.banner > 0:
            a = max(0.0, min(1.0, min((3.2 - g.banner) * 4, g.banner * 1.5)))
            title, sub = f"Sector {g.sector + 1}", f"{sector_for(g.pal_to).name}  ·  {pattern}"
            tw = max(c.measure(title, 54, "bold"), c.measure(sub, 24, "semibold")) + 96
            kit.glass(c, W / 2 - tw / 2, 252, tw, 124, fill=(22, 24, 33, int(168 * a)),
                      border=(255, 255, 255, int(30 * a)), shadow=0.6 * a)
            c.text(title, W / 2, 314, 54, (*kit.TEXT, int(255 * a)), weight="bold", align="center")
            c.text(sub, W / 2, 352, 24, (*accent, int(255 * a)), weight="semibold", align="center")
        if not g.started:
            breathe = 0.72 + 0.28 * (0.5 + 0.5 * math.sin(g.time * 3.2))
            self._pill(c, "Steer to launch", W / 2, H - 196, kit.TEXT, breathe)          # below the ship
            kw = max(c.measure("A D", 16, "semibold") + 18, 30) + 10 + c.measure("Steer", 18) + 26
            kit.keycap(c, W / 2 - (kw - 26) / 2, H - 142, "A D", "Steer")
        elif g.run_time < 8 and not g.dead:
            a = max(0.0, min(1.0, 1.6 - g.run_time / 5))
            c.text("Dodge the blocks. Grab glowing orbs for a boost.", W / 2, H - 110, 24, (*kit.DIM, int(255 * a)),
                   align="center")
        if g.flash.alpha >= 2:
            c.rect(0, 0, W, H, (*g.flash.color, int(g.flash.alpha * 0.8)))
        c.end()

    def _effects(self, c) -> None:
        """The game's 2D sparks and floating text, placed by ``project`` and mapped to UI pixels."""
        g = self.game
        for p in g.particles.items:
            k = p[LIFE] / p[MAX]
            size = (p[END] + (p[SIZE] - p[END]) * k) * 1.5
            if size < 0.8:
                continue
            x, y = self.to_ui(p[X], p[Y])
            col = p[COLOR]
            if p[KIND] == "spark":
                ln = math.hypot(p[VX], p[VY]) or 1.0
                tail = (min(1.0, ln / 300) * 14 * k + 2) * 1.5
                c.line(x, y, x - p[VX] / ln * tail, y - p[VY] / ln * tail, max(1.5, size), (*col[:3], int(255 * k)))
            else:
                c.circle(x, y, size, (*col[:3], int(255 * min(1.0, k * 1.6))))
        for x, y, txt, col, size, life, max_life, _ in g.floaters.items:
            k = life / max_life
            ux, uy = self.to_ui(x, y)
            a = int(255 * min(1.0, k * 2.5))
            c.text(txt, ux, uy, size * 1.6, (*col[:3], a), weight="bold", align="center", anchor="middle",
                   shadow=(0, 3, 10, (0, 0, 0, int(a * 0.5))))

    @staticmethod
    def _pill(c, text, x, y, color, a=1.0, size=26) -> None:
        tw = c.measure(text, size, "bold") + 56
        c.rect(x - tw / 2, y - 26, tw, 52, (22, 24, 33, int(200 * a)), radius=26, border=1.2,
               border_color=(*color[:3], int(160 * a)))
        c.text(text, x, y, size, (*color[:3], int(255 * a)), weight="bold", align="center", anchor="middle")

    def release(self) -> None:
        """Free this run's skies (the shared art and renderer stay for the next run)."""
        for env in self.envs.values():
            env.release()
        self.envs.clear()
        self.fx3d.clear()

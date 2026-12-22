"""Dune Runner drawn by the engine: the desert from ``art3d`` and a HUD at the screen's resolution.

The view only reads the game's state; the rules stay in ``game.py`` and are the same in both windows. The game
works in its 1280 x 720 frame: the fox stands at FOX_X with its feet at ``fy`` and obstacles slide in from the
right. Here one metre is 100 of those pixels: the fox is at x = 0 on the run line z = 0, the sand is at y = 0,
and a point of the frame is at ((px - FOX_X) / 100, (GROUND_Y - py) / 100). The camera keeps 12.8 m of run
across the screen, so the run line lines up with the classic frame at every screen shape, and ``project``
places the game's 2D effects (dust, text) on the same spot.

The world under the run is fixed in place and the camera travels: the ground's texture, the dunes, the pebbles
and the buttes on the horizon all stay put as the fox runs past them. A sinkhole is cut into the run strip at
the place it occupies in the world, which stays the same while it slides past.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.environment import EnvironmentBlend
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import Camera, Fog, PointLight, Renderer3D
from .art3d import (DUNE_PERIOD, LOOKS, PIT_MARGIN, STRIP_HALF, Art, Skies, light_at, lin, look_at, pit_data,
                    sky_bodies, strip_data)
from .effects3d import Effects
from .game import FOX_X, GROUND_Y
from .hud3d import Hud

M = 100.0                       # classic pixels per metre
VIEW_W = 12.8                   # metres of run across the screen (the classic window's 1280 px)
FOX_AT = FOX_X / 1280.0         # the fox's place across the screen, from the left
CAM_DIST = 11.6                 # the camera's distance from the run line
CAM_Y = 2.0                     # and its height: level, so the sand line sits where the classic frame has it
CAM_X = VIEW_W * (0.5 - FOX_AT)
STRIP_SPAN = 140.0              # metres of run strip built at a time (rebuilt as the run goes, or a sinkhole comes)
MESA_SPACING, MESAS = 140.0, 5  # buttes on the horizon: they come round again every 700 m, out of sight
PEBBLE_TILE = 28.0              # pebbles are scattered by tiles of the world, the same each time they come round
SKY_FAR = 1500.0                # the sun and moon hang this far from the camera, ignoring the fog


def _mix(a, b, t: float):
    if isinstance(a, tuple):
        return tuple(x + (y - x) * t for x, y in zip(a, b, strict=False))
    return a + (b - a) * t


def _smooth(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


class DuneView:
    """Owns the run strip and the sinkholes of one run; draws one frame of the game."""

    def __init__(self, host, game):
        self.ctx = host.ctx
        self.game = game
        # made once per window and kept between runs: restarting a run costs nothing
        self.art = host.shared("dune_runner.art", Art)
        self.r = host.shared("dune_runner.renderer", lambda c: Renderer3D(c, (1280, 720), shadow_size=2048,
                                                                          cascades=2))
        self.skies = host.shared("dune_runner.skies", Skies)
        self.env = EnvironmentBlend(self.skies[0], self.skies[1], 0.0)
        self.ui_size = (1920.0, 1080.0)
        self.aspect = 16 / 9
        self.strip = None                   # (mesh, first metre, holes) of the run strip as built
        self.pits: dict = {}                # key -> (meshes, middle in the world) of each sinkhole in sight
        self.placed: dict = {}              # id -> (obstacle, left edge in the world): fixed when first seen
        self.view_proj = None
        self.show_hud = True
        self.cover = False                  # the launcher's cover: a closer camera on the fox (the screenshot tool)
        self.dt = 1 / 60
        self.last_t = None
        self.hud = Hud(self)
        # feel: effects, and the springs and states that move the fox and the camera
        self.fx3d = Effects(seed=17)
        self.rng = np.random.default_rng(23)            # effects only: never the game's random numbers
        self.last_dist = game.dist / M
        self.step_beat = 0
        self.lift = 0.0                     # the camera rising a little with the fox's jumps
        self.dip = [0.0, 0.0]               # the camera's dip on a hard landing: offset, speed (a spring)
        self.squash = [0.0, 0.0]            # the fox squashing as it lands (+) and stretching as it springs (-)
        self.last_kind = "run"
        self.last_local = None              # the fox's parts as last drawn, for blending into a new pose
        self.blend_from = None
        self.blend_t = 1.0
        self.crash_at = None                # (time, distance) of the crash
        self.tumble = None                  # the fox knocked flying: position, speeds, angle (see _tumble)
        self.fall = 0.0                     # how far below the game's slump the fox has dropped into a sinkhole

    # ------------------------------------------------------------------ the game's frame in metres
    @property
    def dist(self) -> float:
        """How far the run has come, in metres: the world's offset under the fox."""
        return self.game.dist / M

    @staticmethod
    def metres(px: float, py: float) -> tuple[float, float]:
        """A point of the game's 1280 x 720 frame on the run line, in metres from the fox's feet."""
        return (px - FOX_X) / M, (GROUND_Y - py) / M

    def camera(self) -> Camera:
        """Side on and level: 12.8 m of run across the screen, the fox a fifth of the way in. It rises a little
        with a jump and dips on a hard landing; after a crash it moves in on the fox (and looks down into a
        sinkhole), unless Reduced motion is on."""
        g = self.game
        if self.cover:                                       # a closer, lower look at the fox for the launcher
            fov = math.degrees(2 * math.atan(4.4 / 7.2 / self.aspect))
            return Camera(position=(2.2, 1.3, 7.2), target=(2.2, 1.5, 0.0), fov=fov, near=0.3, far=4000.0)
        ox, oy = g.shake.offset
        fov = math.degrees(2 * math.atan(VIEW_W / 2 / CAM_DIST / self.aspect))
        x, y, z, look = CAM_X - ox / M, CAM_Y + oy / M + self.lift + self.dip[0], CAM_DIST, 0.0
        if self.crash_at is not None and not g.reduced_motion:
            k = _smooth((g.time - self.crash_at[0]) / 0.9)
            x += (self.fox_x() + 2.2 - CAM_X) * k            # towards the fox, wherever it was knocked to
            z -= 1.8 * k
            y -= (0.45 if g.pit_death else 0.25) * k
            look = (0.5 if g.pit_death else 0.15) * k
        return Camera(position=(x, y, z), target=(x, y - look, 0.0), fov=fov, near=0.3, far=4000.0)

    def project(self, px: float, py: float):
        """Where a point of the game's frame (on the run line) shows, in UI pixels; None behind the camera."""
        if self.view_proj is None:
            cam = self.camera()
            self.view_proj = cam.projection(self.aspect) @ cam.view()
        x, y = self.metres(px, py)
        v = self.view_proj @ np.array([x, y, 0.0, 1.0])
        if v[3] <= 1e-6:
            return None
        w, h = self.ui_size
        return (w / 2 * (1 + v[0] / v[3]), h / 2 * (1 - v[1] / v[3]))

    # ------------------------------------------------------------------ the day
    def day(self):
        """The two looks either side of the sky's phase, how far between them, and the light now."""
        a, b, f = look_at(self.game.sky_phase)
        return a, b, f, light_at(self.game.sky_phase)

    def _sky(self, a, b, f, light) -> None:
        """Cross-fade the painted skies and move the key light (sun or moon) along its arc."""
        env = self.env
        env.a, env.b = self.skies[LOOKS.index(a)], self.skies[LOOKS.index(b)]
        env.set(f)
        direction, colour, _moon, _el = light
        env.sun = np.asarray(direction, np.float32)
        env.sun_color = tuple(float(c) for c in colour)
        env.sun_disc = False                            # the sun and moon on screen are drawn in the sky below

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        self.aspect = gfx.size[0] / max(1, gfx.size[1])
        dt = 1 / 60 if self.last_t is None else max(0.0, min(0.1, g.time - self.last_t))
        self.last_t, self.dt = g.time, dt
        art, r = self.art, self.r
        self._motion(dt)
        a, b, f, light = self.day()
        self._sky(a, b, f, light)
        art.tint(a, b, f)
        frame = gfx.frame(4)
        post = dict(DEFAULT_POST)
        post.update(bloom=0.08, threshold=1.0, vignette=0.3, contrast=1.04)
        for key in set(a.post) | set(b.post):
            pa, pb = a.post.get(key, post.get(key)), b.post.get(key, post.get(key))
            post[key] = _mix(pa, pb, f)
        frame.post = post
        cam = self.camera()
        self.view_proj = cam.projection(self.aspect) @ cam.view()
        r.shadow_distance = 30.0
        fog = Fog(density=_mix(a.density, b.density, f), height_falloff=0.08, color=_mix(a.fog, b.fog, f),
                  sun_scatter=0.7, max_opacity=0.92)
        r.begin(cam, self.env, lights=self._lights(a, b, f), fog=fog, time=g.time)
        self._ground(r)
        self._horizon(r, cam, light)
        self._obstacles(r)
        self._fox(r, a, b, f)
        self.fx3d.draw(r, art, art.sand.base_color, self.wind())
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)
        if self.show_hud:
            self.hud.draw(gfx, dt)

    # ------------------------------------------------------------------ the world
    def _ground(self, r) -> None:
        """The dunes (one 100 m period drawn side by side), the run strip with its sinkholes, and pebbles."""
        art, d = self.art, self.dist
        off = d % DUNE_PERIOD
        for k in (-1, 0, 1, 2):
            r.draw(art.terrain, art.sand, m3.translate(k * DUNE_PERIOD - off, 0, 0))
        strip, x0 = self._strip()
        r.draw(strip, art.strip_mat, m3.translate(x0 - d, 0, 0))
        for meshes, middle in self.pits.values():
            at = m3.translate(middle - d, 0, 0)
            r.draw(meshes["collar"], art.strip_mat, at)
            r.draw(meshes["walls"], art.pit_wall, at)
            r.draw(meshes["floor"], art.pit_floor, at)
        pebbles = self._pebbles(d)
        if pebbles:
            r.draw_instanced(art.rock_pebble, art.pebble, pebbles)

    def _holes(self) -> list:
        """The sinkholes in play, in metres of the world: (left, right, width in px, key).

        Each one's place is worked out once, when it first shows, and kept: worked out afresh every frame it
        would drift by rounding (the run's distance and the sinkhole's position change by the same step in
        opposite directions), and the strip would be rebuilt every frame."""
        d = self.dist
        out, seen = [], set()
        for o in self.game.obstacles:
            if o.kind != "pit":
                continue
            key = id(o)
            got = self.placed.get(key)
            if got is None or got[0] is not o:
                got = self.placed[key] = (o, d + (o.x - FOX_X) / M)
            seen.add(key)
            left = got[1]
            out.append((left, left + o.w / M, o.w, key))
        for key in [k for k in self.placed if k not in seen]:
            del self.placed[key]
        return out

    def _strip(self):
        """The run strip for the stretch in sight, with a hole for each sinkhole: rebuilt when one comes or goes
        and when the run nears the end of the stretch built (a few quads each time)."""
        d = self.dist
        holes = self._holes()
        cuts = tuple((left - PIT_MARGIN, right + PIT_MARGIN) for left, right, _w, _k in holes)
        built = self.strip
        if built is None or built[2] != cuts or not built[1] + 20.0 < d < built[1] + STRIP_SPAN - 40.0:
            if built is not None:
                built[0].release()
            x0 = math.floor((d - 30.0) / 10.0) * 10.0
            data = strip_data(0.0, STRIP_SPAN, [(a - x0, b - x0) for a, b in cuts], u0=x0)
            self.strip = built = (mesh.Mesh(self.ctx, data), x0, cuts)
        keys = set()
        for left, right, w, key in holes:
            keys.add(key)
            if key not in self.pits:
                middle = (left + right) / 2
                data = pit_data(w / M, u0=middle, seed=int(middle * 10) % 997)
                self.pits[key] = ({k: mesh.Mesh(self.ctx, v) for k, v in data.items()}, middle)
        for key in [k for k in self.pits if k not in keys]:
            for m in self.pits.pop(key)[0].values():
                m.release()
        return built[0], built[1]

    def _pebbles(self, d: float) -> list:
        """Pebbles on the sand either side of the trail, fixed in the world (each tile scatters the same ones
        every time), kept out of the sinkholes."""
        holes = [(a - 0.6, b + 0.6) for a, b, _w, _k in self._holes()]
        out = []
        for tile in range(int((d - 10.0) // PEBBLE_TILE), int((d + 22.0) // PEBBLE_TILE) + 1):
            rng = np.random.default_rng(tile % 10007 + 17)
            for _ in range(9):
                x = tile * PEBBLE_TILE + rng.uniform(0, PEBBLE_TILE)
                z, turn, size = rng.uniform(-3.4, 3.4), rng.uniform(0, 6.28), rng.uniform(0.6, 1.6)
                if abs(z) < 0.7 or any(a < x < b for a, b in holes) or not -10.0 < x - d < 22.0:
                    continue
                out.append(m3.translate(x - d, 0, z) @ m3.rotate_y(turn) @ m3.scale(size))
        return out

    def _horizon(self, r, cam, light) -> None:
        """Buttes far off in the haze (real parallax: they creep by), and the sun and moon crossing the sky as
        in the classic window, rising from and sinking behind the far dunes."""
        art, d = self.art, self.dist
        for i in range(MESAS):
            x = (i * MESA_SPACING - d) % (MESA_SPACING * MESAS) - MESA_SPACING * MESAS / 2
            r.draw(art.mesas[i % len(art.mesas)], art.mesa, m3.translate(x + CAM_X, -4, -380 - 90 * (i % 2)))
        half = math.atan(VIEW_W / 2 / CAM_DIST)
        eye = np.asarray(cam.position, np.float32)
        for kind, across, el in sky_bodies(self.game.sky_phase):
            ang = (across - 0.5) * 2 * half
            e = math.radians(el)
            direction = np.array([math.sin(ang) * math.cos(e), math.sin(e), -math.cos(ang) * math.cos(e)])
            pos = eye + direction * SKY_FAR
            if kind == "moon":
                r.draw(art.moon, art.moon_mat, m3.translate(*pos) @ m3.scale(30.0))
                r.draw(art.halo, art.halo_mat, m3.translate(*(pos - direction * 40)) @ m3.scale(110.0),
                       tint=lin((120, 140, 210), 0.35))
                continue
            warm = _smooth((el + 1.0) / 9.0)                   # deep orange on the horizon, pale gold high up
            colour = tuple(int(c + (w - c) * warm) for c, w in zip((255, 120, 60), (255, 226, 170), strict=True))
            core = tuple(int(c + (w - c) * warm) for c, w in zip((255, 170, 110), (255, 248, 226), strict=True))
            r.draw(art.moon, art.sun_mat, m3.translate(*pos) @ m3.scale(34.0), tint=lin(core, 2.2 + 2.0 * warm))
            r.draw(art.halo, art.halo_mat, m3.translate(*(pos - direction * 40)) @ m3.scale(230.0),
                   tint=lin(colour, 0.7))

    def _obstacles(self, r) -> None:
        """Every spire, cactus and drone where the game has it, at the size of its sprite."""
        art, g = self.art, self.game
        groups: dict = {}
        flowers = []
        for o in g.obstacles:
            if o.kind == "pit":
                continue
            if o.flyer:
                x, y = self.drone_at(o)
                at = m3.translate(x, y, 0)
                for part, mat, m, tint in art.drone(o.kind, g.time + o.phase, hover=False):
                    r.draw(part, mat, at @ m, tint=tint)
                continue
            x = (o.x + o.w / 2 - FOX_X) / M
            if not -9.0 < x < 14.0:
                continue
            groups.setdefault(o.kind, []).append(m3.translate(x, 0, 0))
            if o.kind.startswith("cactus"):
                top = 0.85 if o.kind == "cactus_a" else 0.65
                flowers.append(m3.translate(x, top, 0))
        for kind, ms in groups.items():
            r.draw_instanced(art.obstacles[kind], art.cactus if kind.startswith("cactus") else art.rock, ms)
        if flowers:
            r.draw_instanced(art.flower, art.flower_mat, flowers)

    @staticmethod
    def drone_at(o) -> tuple[float, float]:
        """The middle of a drone's hit box, where its hull is centred (the game bobs it 4 px)."""
        ox, oy, w, h = o.hit
        bob = math.sin(o.phase) * 4
        return (o.x + ox + w / 2 - FOX_X) / M, (GROUND_Y - (o.y + oy + h / 2 + bob)) / M

    # ------------------------------------------------------------------ feel
    def speed_k(self) -> float:
        return max(0.0, min(1.0, (self.game.speed - 150.0) / 990.0))

    def wind(self) -> float:
        """How strongly the wind's streaks race past (0..1): near top speed; none with Reduced motion."""
        g = self.game
        if g.reduced_motion or g.dead:
            return 0.0
        return max(0.0, min(1.0, (g.speed - 650.0) / 450.0))

    def fx(self, kind: str, **kw) -> None:
        """A moment in the game worth showing: ``jump``, ``land``, ``duck``, ``clear``, ``milestone``, ``code``
        (a secret word) or ``crash``. The HUD hears of each too."""
        self.hud.event(kind, **kw)
        g = self.game
        calm = 0.3 if g.reduced_motion else 1.0
        sp = self.speed_k()
        if kind == "jump":
            self.fx3d.take_off(sp)
            self.squash = [-0.6, 0.0]
        elif kind == "land":
            impact = kw.get("impact", 0.5)
            self.fx3d.land(impact)
            self.squash = [0.5 + 0.7 * impact, 0.0]
            self.dip[1] -= 0.5 * impact * calm
        elif kind == "duck":
            self.fx3d.duck(sp)
        elif kind == "crash":
            self.crash_at = (g.time, self.dist)
            what = kw.get("what", "")
            if what != "pit":
                y = (GROUND_Y - g.fy) / M
                hit_low = what == "drone_low" or not what.startswith("drone")
                back = 0.6 if g.reduced_motion else 2.2 + 1.2 * sp
                self.tumble = dict(x=0.0, y=y, vx=-back, vy=3.6 + (1.0 if hit_low else 0.3), ang=0.0,
                                   spin=7.0 + 3.0 * sp, bounces=0)
                self.fx3d.crash(what, self.art.rock.base_color, self.art.cactus.base_color, sp)

    def _motion(self, dt: float) -> None:
        """Advance the effects, the springs and a crash by the game's time since the last frame."""
        g = self.game
        d = self.dist
        step = max(0.0, d - self.last_dist)
        self.last_dist = d
        self.fx3d.update(dt, step, self.wind())
        sp = self.speed_k()
        alive = g.started and not g.dead
        beat = int(g.run_clock / (2.0 if g.ducking else 3.0))
        if beat != self.step_beat:
            self.step_beat = beat
            if alive and g.on_ground and not g.ducking:
                self.fx3d.footfall(sp)
        if alive and g.on_ground and g.ducking:
            self.fx3d.slide(dt, sp)
        for o in g.obstacles:
            if o.kind == "drone_low":
                x, _y = self.drone_at(o)
                if -9.0 < x < 14.0:
                    self.fx3d.wash(x, dt)
        holes = [(a - d, b - d) for a, b, _w, _k in self._holes()]
        for a, b in holes:
            if a < 0.0 < b and not g.on_ground and alive and self.rng.random() < dt * 18:
                rz = min(STRIP_HALF - 0.45, 1.6 + (b - a) * 0.3)
                self.fx3d.crumble(self.rng.uniform(-0.3, 0.3), float(self.rng.choice((-1.0, 1.0))) * rz * 0.95)
        if g.dead and g.pit_death and self.crash_at is not None:
            since = g.time - self.crash_at[0]
            self.fall = min(0.9, 1.6 * max(0.0, since - 0.15) ** 1.5)
            if since < 1.4:
                for a, b in holes:
                    if a < 0.5 and b > -0.5:
                        self.fx3d.cascade(a + 0.2, b - 0.2, dt)
        # springs: the squash settles with a bounce, the camera's dip with less of one
        s = self.squash
        s[1] += (-s[0] * 420.0 - s[1] * 17.0) * dt
        s[0] += s[1] * dt
        c = self.dip
        c[1] += (-c[0] * 160.0 - c[1] * 15.0) * dt
        c[0] += c[1] * dt
        follow = 0.0 if g.reduced_motion else 0.16 * max(0.0, (GROUND_Y - g.fy) / M)
        self.lift += (follow - self.lift) * min(1.0, dt * 6.0)
        self._tumble(dt)
        self.blend_t += dt

    def _tumble(self, dt: float) -> None:
        """The fox knocked flying by what it hit: back over its tail, bouncing twice on the sand and coming to
        rest feet up. Its place is kept against the ground, which coasts on to a stop."""
        t = self.tumble
        if t is None:
            return
        t["vy"] -= 22.0 * dt
        t["y"] += t["vy"] * dt
        t["x"] += t["vx"] * dt
        t["ang"] += t["spin"] * dt
        if t["bounces"] >= 2:
            t["vx"] *= math.exp(-dt * 5.0)
            rest = round((t["ang"] - math.pi) / math.tau) * math.tau + math.pi
            t["ang"] += (rest - t["ang"]) * min(1.0, dt * 7.0)
            t["spin"] = 0.0

    def fox_x(self) -> float:
        """Where the fox is across the screen's run (metres from its running spot): knocked back by a crash and
        carried on by the coasting ground, or where it always is. With Reduced motion the camera stays put, so
        the fox keeps the classic window's spot and only a small knock-back, and never leaves the screen."""
        t = self.tumble
        if t is None:
            return 0.0
        if self.game.reduced_motion:
            return t["x"]
        return t["x"] - (self.dist - self.crash_at[1])

    def _tumble_matrix(self, parts) -> np.ndarray:
        """Where the tumbling fox is now, resting on the sand when it reaches it (bouncing if it is falling)."""
        t = self.tumble
        pivot = 0.5

        def place(y):
            return (m3.translate(self.fox_x(), y + pivot, 0.0) @ m3.rotate_z(t["ang"])
                    @ m3.translate(0.0, -pivot, 0.0))

        m = place(t["y"])
        low = self.art.fox.lowest([(p, mat, m @ pm) for p, mat, pm in parts])
        if low < 0.0:
            t["y"] -= low
            if t["vy"] < -0.8 and t["bounces"] < 2:          # a real impact: bounce, lose speed and spin
                t["vy"] = -t["vy"] * 0.3
                t["vx"] *= 0.55
                t["spin"] *= 0.45
                t["bounces"] += 1
                if t["bounces"] == 1:
                    self.fx3d.land(0.6)
            elif t["vy"] < 0.0:                              # resting on the sand
                t["vy"] = 0.0
                t["bounces"] = 2
            m = place(t["y"])
        return m

    def fox_pose(self) -> tuple[str, float, float]:
        """The fox's pose from the game: run, jump or duck; its stride; its vertical speed in m/s (up is +)."""
        g = self.game
        if not g.on_ground:
            kind = "jump"
        elif g.ducking:
            kind = "duck"
        else:
            kind = "run"
        return kind, g.run_clock / 6.0, -g.vy / M

    def _fox(self, r, a, b, f) -> None:
        """The fox in its pose, blending into each new one over a tenth of a second, squashing as it lands;
        knocked flying by a crash, or dropping into a sinkhole."""
        g, art = self.game, self.art
        kind, stride, vy = self.fox_pose()
        y = (GROUND_Y - g.fy) / M
        if g.dead and g.pit_death:
            kind, vy = "jump", -6.0                          # nose down, legs out, into the dark
            y -= self.fall
        elif self.tumble is not None:
            kind, vy = "jump", 0.0
        glow = max(_mix(a.scarf_glow, b.scarf_glow, f), g.night)
        parts = art.fox.pose(kind, stride, vy, self.speed_k(), glow)
        local = [m for _p, _mat, m in parts]
        if kind != self.last_kind:
            self.blend_from, self.blend_t = self.last_local, 0.0
            self.last_kind = kind
        k = _smooth(self.blend_t / 0.12)
        if self.blend_from is not None and k < 1.0 and len(self.blend_from) == len(local):
            local = [p + (q - p) * k for p, q in zip(self.blend_from, local, strict=True)]
        self.last_local = local
        sq = max(-1.0, min(1.0, self.squash[0]))
        squash = m3.scale(1.0 + 0.07 * sq, 1.0 - 0.13 * sq, 1.0)
        posed = [(p, mat, squash @ m) for (p, mat, _m), m in zip(parts, local, strict=True)]
        at = self._tumble_matrix(posed) if self.tumble is not None else m3.translate(0.0, y, 0.0)
        for part, mat, m in posed:
            r.draw(part, mat, at @ m)

    def _lights(self, a, b, f) -> list:
        """The scarf's glow at night, and each drone's eye."""
        g = self.game
        lights = []
        glow = max(_mix(a.scarf_glow, b.scarf_glow, f), g.night)
        if glow > 0.05:
            y = (GROUND_Y - g.fy) / M
            lights.append(PointLight((0.1, y + 0.5, 0.25), (140, 236, 230), 0.1 * glow, 1.0))
        for o in g.obstacles:
            if o.flyer:
                x, y = self.drone_at(o)
                if -8.0 < x < 12.0:
                    eye = (255, 190, 70) if o.kind == "drone_low" else (255, 70, 90)
                    lights.append(PointLight((x - 0.36, y, 0.1), eye, 0.3, 1.0))
        return lights + self.fx3d.lights()

    def release(self) -> None:
        """Free this run's strip and sinkholes (the shared art, skies and renderer stay for the next run)."""
        if self.strip is not None:
            self.strip[0].release()
            self.strip = None
        for meshes, _middle in self.pits.values():
            for m in meshes.values():
                m.release()
        self.pits.clear()
        self.placed.clear()
        self.fx3d.clear()


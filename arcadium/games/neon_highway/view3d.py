"""Neon Highway drawn by the engine: the 3D world from ``world3d`` and a HUD at the screen's resolution.

The view only reads the game's state (``pos``, ``px``, ``speed``, the cars...);
the rules, physics and scoring stay in ``game.py`` and are the same in both
windows. Positions the game keeps for effects (``car_screen``, floating text,
particles) are in its 1280 x 720 frame; the HUD maps them to UI pixels.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine.environment import Environment
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import Camera, Fog, PointLight, Renderer3D, SpotLight
from .art import TRUCK
from .effects3d import Effects
from .hud3d import Hud
from .render import PLAYER_Z
from .world3d import (AMBER, PINK, TRAFFIC_PAINT, Library, M, Stage, lateral, lin, poses)

BEHIND = 45.0                 # metres of road kept behind the car
HOT = (255, 90, 120)
CLASSIC = (1280, 720)


def _right(h: float) -> np.ndarray:
    return np.array([math.cos(h), 0.0, math.sin(h)])


def _forward(h: float, ph: float = 0.0) -> np.ndarray:
    return np.array([math.sin(h) * math.cos(ph), math.sin(ph), -math.cos(h) * math.cos(ph)])


class HighwayView:
    """Owns the 3D renderer and the stages around the car; draws one frame of the game."""

    def __init__(self, host, game):
        self.ctx = ctx = host.ctx
        self.game = game
        # made once per window and kept between runs: restarting a run costs nothing
        self.lib = host.shared("neon_highway.library", Library)
        self.r = host.shared("neon_highway.renderer", lambda c: Renderer3D(c, (1280, 720), shadow_size=2048,
                                                                            cascades=2))
        self.r.reflection_scale = 0.5
        self.r.shadow_distance = 70.0
        self.stage = Stage(ctx, self.lib, game.track, game.stage).build_now()
        self.env = self._environment(self.stage)
        self.prev = self.prev_env = None
        self.next = self.next_env = None
        self.origin = np.zeros(3)
        self.fov = 58.0
        self.cam_lat = 0.0
        self.roll = 0.0
        self.last_t = None
        self.ui_size = (1920.0, 1080.0)
        self.view_proj = None
        self.fx3d = Effects(ctx, self.lib, seed=self.stage.seed)
        self.last_speed = None
        self.acc = 0.0                       # the car's acceleration, smoothed (share of top speed a second)
        self.fov_kick = 0.0                  # a moment's change of field of view (degrees): passes, crashes
        self.roll_kick = 0.0                 # a moment's tilt of the camera (radians): crashes
        self.body = [0.0, 0.0, 0.0, 0.0]     # the car's pitch, pitch rate, roll and roll rate on its springs
        self.traffic: dict = {}              # id(car) -> [last speed, seconds of brake light left]
        self.streak_boost = 0.0              # speed lines shown regardless of speed (a new stage)
        self._building = None                # [stage, sky] of a next stage still being prepared
        self.hud = Hud(self)
        self.show_hud = True                 # off for clean pictures (the launcher's cover art)
        for k in self.stage.chunk_range(0, 400 / M):
            self.stage.chunk(k)

    @property
    def rain(self) -> float:
        """How hard it rains on this stage (0: dry)."""
        return self.stage.look.rain

    # ------------------------------------------------------------------ moments
    def fx(self, kind: str, **kw) -> None:
        """A moment in the game worth showing: ``crash``, ``pass``, ``checkpoint`` or ``stage``."""
        g = self.game
        front = g.pos + PLAYER_Z
        p, h, ph = self.world(front)
        fwd = _forward(h, ph)
        car = p + _right(h) * float(lateral(g.px))
        floor = float(p[1])
        calm = 0.4 if g.reduced_motion else 1.0
        if kind == "crash":
            other = kw.get("car")
            if other is not None:
                ahead = g._rel(other.z, front) > 0
                side = 1.0 if other.x > g.px else -1.0
                at = car + (fwd * 2.2 if ahead else _right(h) * side * 0.9) + np.array([0.0, 0.5, 0.0])
            else:
                side = 1.0 if g.px > 0 else -1.0
                at = car + _right(h) * side * 1.0 + np.array([0.0, 0.5, 0.0])
            self.fx3d.crash(at, fwd, floor, kw.get("speed", 0.5))
            self.fov_kick -= 6.0 * calm
            self.roll_kick += 0.07 * calm * (1 if int(g.time * 1000) % 2 else -1)
        elif kind == "pass":
            if kw.get("close"):
                other = kw["car"]
                side = 1.0 if other.x > g.px else -1.0
                self.fx3d.scrape(car + _right(h) * side * 0.95 + np.array([0.0, 0.45, 0.0]) - fwd * 1.5, fwd, floor)
                self.fov_kick += 2.5 * calm
        elif kind == "checkpoint":
            self.fx3d.confetti(car + fwd * 4.0 + np.array([0.0, 7.2, 0.0]), fwd, 9.0, floor)
            self.fov_kick += 3.5 * calm
        elif kind == "stage":
            self.streak_boost = 1.0
            self.fov_kick += 4.0 * calm
        self.hud.event(kind, **kw)

    # ------------------------------------------------------------------ stages
    def _environment(self, st: Stage) -> Environment:
        ctx, look = self.ctx, st.look
        ahead = st.path.head[0] - math.pi / 2           # sky azimuth straight down the road at the stage's start
        kw = dict(size=(1024, 512), samples=64)
        if look.sky == "night":
            return Environment.night(ctx, horizon=(54, 24, 86), glow=(170, 60, 150), moon_intensity=0.3,
                                     moon_azimuth=ahead + 0.8, **kw)
        if look.sky == "fog":
            return Environment.night(ctx, zenith=(8, 16, 24), horizon=(30, 60, 74), glow=(60, 150, 170),
                                     moon_intensity=0.2, stars=0.3, moon_azimuth=ahead - 0.6, **kw)
        if look.sky == "sunset":
            return Environment.sky(ctx, elevation=math.radians(2.0), azimuth=ahead, haze=2.2, sun_intensity=5.0, **kw)
        return Environment.sky(ctx, elevation=math.radians(7.0), azimuth=ahead + 0.5, haze=1.4, sun_intensity=5.0,
                               brightness=0.9, **kw)

    def prepare(self, track, number: int):
        """Lay out the next stage while the current one finishes (a generator, one step a frame)."""
        st = Stage(self.ctx, self.lib, track, number, self.stage.path.end)
        self._building = [st, None]                       # freed by release() if the run ends half-way
        yield
        for _ in st.build():
            yield
        self._building[1] = self._environment(st)
        yield
        for k in st.chunk_range(0, 300 / M):
            st.chunk(k)
            yield
        self.next, self.next_env = self._building
        self._building = None

    def commit(self) -> None:
        """The car has crossed into the prepared stage."""
        if self.next is None:                             # not prepared yet (never expected): build it now
            for _ in self.prepare(self.game._next_track, self.game.stage + 1):
                pass
        if self.prev is not None:
            self.prev.release()
            if self.prev_env is not None and self.prev_env is not self.env:
                self.prev_env.release()
        self.fx3d.streak_d -= self.stage.length              # speed lines are measured along the stage
        self.prev, self.prev_env = self.stage, self.env
        self.stage, self.env = self.next, self.next_env
        self.next = self.next_env = None

    def world(self, d: float):
        """Centre point, heading and pitch ``d`` world units into the current stage (before or after it too)."""
        st = self.stage
        if d >= st.length and self.next is not None:
            return self.next.path.sample(d - st.length)
        if d < 0 and self.prev is not None:
            return self.prev.path.sample(d + self.prev.length)
        return st.path.sample(d)

    def spans(self, front: float) -> list:
        """(stage, the car's distance in it, lowest, highest) for each stage near the car."""
        st = self.stage
        out = [(st, front, -1e12, st.length if self.next is not None else 1e12)]
        if self.next is not None:
            out.append((self.next, front - st.length, 0.0, 1e12))
        if self.prev is not None and front < 600 / M:
            out.append((self.prev, front + self.prev.length, -1e12, self.prev.length))
        return out

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        dt = 1 / 60 if self.last_t is None else max(0.0, min(0.1, g.time - self.last_t))
        self.last_t = g.time
        self.ui_size = gfx.ui_size
        look = self.stage.look
        front = g.pos + PLAYER_Z
        if self.next is not None and front >= self.stage.length + 600 / M:
            self.commit()                                   # safety net: the game normally commits on time
        self._motion(dt)
        frame = gfx.frame(4)
        post = dict(DEFAULT_POST)
        post.update(bloom=0.085, threshold=1.0, vignette=0.38, contrast=1.04)
        post.update(look.post)
        frame.post = post
        cam = self._camera(front, dt)
        draw_far = min(900.0, max(260.0, 5.0 / look.density))
        r = self.r
        r.cascades = 2 if look.shadows else 0
        lights = self._lights(front, draw_far)
        lights.extend(self.fx3d.lights(self.origin))
        r.begin(cam, self.env, lights=lights[:64],
                fog=Fog(density=look.density, height_falloff=0.03, color=look.fog, sun_scatter=0.6, max_opacity=0.95),
                time=g.time)
        self._world(front, draw_far)
        self._cars(front, draw_far)
        view = cam.view()
        self._world_fx(front, dt, view)
        aspect = gfx.size[0] / max(1, gfx.size[1])
        self.view_proj = cam.projection(aspect) @ view
        self._track_car_on_screen(gfx)
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)
        if self.show_hud:
            self.hud.draw(gfx, dt)

    def _camera(self, front: float, dt: float) -> Camera:
        g = self.game
        sp = g.speed / 12000.0
        p, h, ph = self.world(front)
        self.origin = p + _right(h) * float(lateral(g.px))
        self.cam_lat += (float(lateral(g.px)) * 0.85 - self.cam_lat) * min(1.0, dt * 9)
        # the camera lags as the car accelerates and closes in as it brakes
        far = getattr(g, "camera_far", False)
        back = 6.4 + 0.5 * sp + max(-0.6, min(0.5, self.acc * 2.5)) + (2.4 if far else 0.0)
        cp, ch, _ = self.world(front - back / M)
        eye = cp + _right(ch) * self.cam_lat + np.array([0.0, 2.0 + 0.12 * sp + (0.8 if far else 0.0), 0.0])
        tp, th, _ = self.world(front + (9.0 + 5.0 * sp) / M)
        target = tp + _right(th) * float(lateral(g.px)) * 0.9 + np.array([0.0, 0.85, 0.0])
        seg = int(front // 200) % g.track.n
        curve = g.track.curve[seg] if 0 <= front < g.track.length else 0.0
        reduced = g.reduced_motion
        want_roll = 0.0 if reduced else max(-0.05, min(0.05, curve * sp * 0.012))
        self.roll += (want_roll - self.roll) * min(1.0, dt * 3)
        self.fov_kick *= math.exp(-dt * 3.5)
        self.roll_kick *= math.exp(-dt * 5.0)
        ox, oy = g.shake.offset
        right = _right(ch)
        jolt = right * ox * 0.012 + np.array([0.0, -oy * 0.012, 0.0])
        bounce = 0.0 if reduced else g.bounce * 0.004
        # a fine shiver near top speed
        k = 0.0 if reduced else max(0.0, sp - 0.8) * 5.0
        hum = np.array([math.sin(g.time * 53.0) * 0.6, math.sin(g.time * 71.0 + 1.3), 0.0]) * 0.012 * k
        eye = eye + jolt + np.array([0.0, bounce, 0.0]) + hum
        target = target + jolt * 0.5
        roll = self.roll + self.roll_kick
        up = np.array([0.0, 1.0, 0.0]) * math.cos(roll) + right * math.sin(roll)
        self.fov += (56.0 + 13.0 * sp - self.fov) * min(1.0, dt * 4)
        fov = self.fov + self.fov_kick
        return Camera(position=tuple(eye - self.origin), target=tuple(target - self.origin), up=tuple(up),
                      fov=fov, near=0.2, far=1800.0)

    def _motion(self, dt: float) -> None:
        """The car's acceleration and its body on the springs: squats as it speeds up, dives as it brakes,
        leans out of bends."""
        g = self.game
        if dt <= 0:
            return
        last = g.speed if self.last_speed is None else self.last_speed
        self.last_speed = g.speed
        a = (g.speed - last) / dt / 12000.0
        self.acc += (a - self.acc) * min(1.0, dt * 6)
        sp = g.speed / 12000.0
        seg = int((g.pos + PLAYER_Z) // 200) % g.track.n
        calm = 0.0 if g.reduced_motion else 1.0
        want_pitch = max(-0.045, min(0.03, self.acc * 0.12)) * calm
        want_roll = (g.steer * 0.03 + g.track.curve[seg] * sp * sp * 0.006) * calm
        body = self.body
        for i, want in ((0, want_pitch), (2, want_roll)):
            # a stiff spring, a little under-damped: the body settles with one small rebound
            body[i + 1] += ((want - body[i]) * 160.0 - body[i + 1] * 16.0) * dt
            body[i] += body[i + 1] * dt
        self.streak_boost = max(0.0, self.streak_boost - dt * 1.2)
        self.fx3d.update(dt)

    def _lights(self, front: float, draw_far: float) -> list:
        g, look = self.game, self.stage.look
        lights = []
        if look.lamps > 0:
            for st, local, lo, hi in self.spans(front):
                a, b = np.searchsorted(st.lamp_d, (max(lo, local - 30 / M), min(hi, local + min(260.0, draw_far) / M)))
                for pos in st.lamp_pos[a:b][:28 - len(lights)]:
                    lights.append(PointLight(tuple(pos - self.origin), (255, 196, 140), look.lamps, 34.0))
        # traffic tail lights light the road behind each car
        for c in g.cars:
            rel = g._rel(c.z, front) * M
            if 6.0 < rel < 140.0 and len(lights) < 54:          # cars alongside would light the player's car
                p, h, _ = self.world(front + rel / M)
                tail = p + _right(h) * float(lateral(c.x)) + np.array([0.0, 0.8, 0.0]) - _forward(h) * (
                    6.6 if c.kind == TRUCK else 2.6)
                lights.append(PointLight(tuple(tail - self.origin), (255, 40, 60), 5.0, 8.0))
        p, h, ph = self.world(front)
        car = self.origin
        fwd = _forward(h, ph)
        lights.append(PointLight(tuple(car + np.array([0.0, 0.45, 0.0]) - self.origin), PINK, 4.0, 5.0))
        if g.braking:
            lights.append(PointLight(tuple(car - fwd * 2.8 + np.array([0.0, 0.6, 0.0]) - self.origin),
                                     (255, 30, 60), 10.0, 7.0))
        lights.append(SpotLight(tuple(car + fwd * 2.45 + np.array([0.0, 0.55, 0.0]) - self.origin),  # headlights
                                tuple(fwd + np.array([0.0, -0.12, 0.0])), (230, 240, 255), 900.0, 70.0,
                                math.radians(24), 0.5))
        return lights

    def _world(self, front: float, draw_far: float) -> None:
        r, lib = self.r, self.lib
        look = self.stage.look
        mirror = look.wet > 0
        if mirror:
            p, h, ph = self.world(front + 18.0 / M)
            n = np.cross(_right(h), _forward(h, ph))
            n /= np.linalg.norm(n)
            q = p - self.origin
            r.reflection_plane = (float(n[0]), float(n[1]), float(n[2]), -float(n @ q))
        else:
            r.reflection_plane = None
        if self.prev is not None and front >= 600 / M and self.prev.chunks:
            self.prev.drop_chunks(())                     # the last stage is out of sight: give its road back
        for st, local, lo, hi in self.spans(front):
            mats = st.mats
            a, b = max(lo, local - BEHIND / M), min(hi, local + draw_far / M)
            if b > a:
                keep = set(st.chunk_range(a, b))
                for k in sorted(keep):
                    origin, meshes = st.chunk(k)
                    model = m3.translate(*(origin - self.origin))
                    for name, mesh_ in meshes.items():
                        mat = {"road": mats["asphalt"], "verge": mats["verge"], "barrier": lib.concrete,
                               "marks": mats["markings"]}[name]
                        r.draw(mesh_, mat, model)
                # one piece of road ahead is meshed early, so none appears all at once
                ahead = st.chunk_range(b, min(hi, b + 150 / M))
                for k in ahead:
                    if k not in st.chunks:
                        st.chunk(k)
                        break
                keep.update(ahead)
                st.drop_chunks(keep | set(st.chunk_range(a - 120 / M, a)))
            for grp in st.groups:
                ga = max(lo, local - grp.behind / M)
                gb = min(hi, local + (min(grp.ahead, draw_far * 1.3) if grp.ahead < 1500 else grp.ahead) / M)
                if gb <= ga:
                    continue
                mats_, tints = grp.between(ga, gb)
                if mats_ is None:
                    continue
                m = mats_.copy()
                m[:, :3, 3] -= self.origin
                r.draw_instanced(grp.mesh, grp.material, m, tints)

    def _cars(self, front: float, draw_far: float) -> None:
        g, r, lib = self.game, self.r, self.lib
        sedan, sport = lib.sedan, lib.sport
        bodies, body_tints, cabins, wheels, tails, heads = [], [], [], [], [], []
        cabs, cab_tints, trailers, chassis, markers, big_wheels = [], [], [], [], [], []
        blink_on = (g.time * 1.6) % 1.0 < 0.5
        blinkers, braking = [], []
        for c in g.cars:
            state = self.traffic.setdefault(id(c), [c.speed, 0.0])
            if c.speed < state[0] - 1.0:
                state[1] = 0.8                                   # it slowed down: brake lights for a moment
            state[0] = c.speed
            state[1] = max(0.0, state[1] - 1 / 60)
            rel = g._rel(c.z, front) * M
            if rel < -25.0 or rel > draw_far:
                continue
            p, h, ph = self.world(front + rel / M)
            turn = 0.0 if c.x == c.target else math.copysign(0.05, c.target - c.x)
            m = poses(p, h, ph, float(lateral(c.x)), 0.0, yaw=turn)[0]
            m[:3, 3] -= self.origin
            if c.kind == TRUCK:
                cabs.append(m @ m3.translate(0, 1.7, -5.15) @ m3.scale(2.3, 2.6, 2.4))
                cab_tints.append(lin(TRAFFIC_PAINT[int(c.z) % len(TRAFFIC_PAINT)]))
                trailers.append(m @ m3.translate(0, 2.15, 1.35) @ m3.scale(2.46, 3.1, 9.9))
                chassis.append(m @ m3.translate(0, 0.62, -0.3) @ m3.scale(2.2, 0.42, 12.6))
                for zz in (-5.0, 3.4, 5.0):
                    for sx in (-1, 1):
                        big_wheels.append(m @ m3.translate(sx * 1.02, 0.48, zz) @ m3.rotate_z(math.pi / 2)
                                          @ m3.scale(1.4, 1.2, 1.4))
                (braking if state[1] > 0 else tails).append(m @ m3.translate(0, 1.0, 6.32) @ m3.scale(2.2, 1.4, 1))
                if blink_on and (c.signal > 0 or c.x != c.target):
                    side = 1 if c.target > c.x else -1
                    blinkers.append(m @ m3.translate(side * 1.2, 1.0, 6.34) @ m3.scale(0.2, 0.2, 0.05))
                for k in range(5):
                    for sx in (-1, 1):
                        markers.append(m @ m3.translate(sx * 1.25, 0.9, -3.0 + k * 2.1) @ m3.scale(0.08))
                continue
            bodies.append(m)
            body_tints.append(lin(TRAFFIC_PAINT[c.kind % len(TRAFFIC_PAINT)]))
            cabins.append(m)
            wheels.extend(m @ w for w in sedan.wheels)
            (braking if state[1] > 0 else tails).append(m @ sedan.tail)
            heads.extend(m @ hd for hd in sedan.heads)
            if blink_on and (c.signal > 0 or c.x != c.target):
                blinkers.extend(m @ b for b in sedan.blinkers[1 if c.target > c.x else -1])
        if bodies:
            r.draw_instanced(sedan.body, lib.paint, bodies, body_tints)
            r.draw_instanced(sedan.cabin, lib.glass, cabins)
        if cabs:
            r.draw_instanced(lib.cube, lib.paint, cabs, cab_tints)
            r.draw_instanced(lib.cube, lib.trailer, trailers)
            r.draw_instanced(lib.cube, lib.dark, chassis)
            r.draw_instanced(lib.wheel, lib.tyre, big_wheels)
            r.draw_instanced(lib.cube, lib.neon, markers, [lin(AMBER)] * len(markers))
        # the player's car
        blink = g.invuln > 0 and int(g.time * 14) % 2 == 0
        if not blink:
            m = self.player_matrix(front)
            m[:3, 3] -= self.origin
            body = m @ m3.rotate_x(self.body[0]) @ m3.rotate_z(self.body[2])
            r.draw(sport.body, lib.player_paint, body)
            r.draw(sport.cabin, lib.glass, body)
            steer = m3.rotate_y(-g.steer * 0.32)
            for k, w in enumerate(sport.wheels):                     # the front wheels turn with the steering
                front_wheel = k % 2 == 0
                wheels.append(m @ (m3.translate(*w[:3, 3]) @ steer @ m3.rotate_z(math.pi / 2) if front_wheel else w))
            m = body
            heads.extend(m @ hd for hd in sport.heads)
            r.draw(lib.bar, lib.brake if g.braking else lib.tail, m @ sport.tail)
            r.draw(lib.skirt, lib.underglow, m @ m3.translate(0, 0.12, 0))
        if wheels:
            r.draw_instanced(lib.wheel, lib.tyre, wheels)
        if tails:
            r.draw_instanced(lib.bar, lib.tail, tails)
        if braking:
            r.draw_instanced(lib.bar, lib.brake, braking)
        if heads:
            r.draw_instanced(lib.lamp, lib.head, heads)
        if blinkers:
            r.draw_instanced(lib.lamp, lib.neon, blinkers, [lin(AMBER, 1.6)] * len(blinkers))

    def player_matrix(self, front: float) -> np.ndarray:
        """The player's car in world space (before the springs): on the road, turned a little into its steering."""
        g = self.game
        p, h, ph = self.world(front)
        bounce = 0.0 if g.reduced_motion else g.bounce * 0.01
        return poses(p, h, ph, float(lateral(g.px)), bounce, yaw=g.steer * 0.08)[0]

    def _world_fx(self, front: float, dt: float, view) -> None:
        """Smoke, dust, spray, rain and speed lines for this frame, then every effect drawn."""
        g, fx = self.game, self.fx3d
        sp = g.speed / 12000.0
        p, h, ph = self.world(front)
        fwd = _forward(h, ph)
        floor = float(p[1])
        m = self.player_matrix(front)
        wheels = [m[:3, :3] @ w + m[:3, 3] for w in self.lib.sport.rear_wheels]
        drift = fwd * (g.speed * M) * 0.8                   # smoke and spray ride the car's slipstream for a moment
        if g.state == "drive" and g.squeal > 0.35:
            for w in wheels:
                fx.puffs(w, 45 * g.squeal, (1.0, 1.0, 1.05, 1.0), dt, size=(0.45, 0.8), grow=1.6, back=drift)
        if g.offroad:
            for w in wheels:
                fx.puffs(w, 30, (0.42, 0.36, 0.46, 0.9), dt, spread=0.6, rise=0.9, size=(0.4, 0.8), back=drift)
        look = self.stage.look
        if look.wet > 0 and sp > 0.3:
            for w in wheels:
                fx.puffs(w + np.array([0.0, 0.1, 0.0]), 70 * sp * look.wet, (0.8, 0.85, 0.95, 0.35), dt, spread=0.5,
                         rise=0.5, life=(0.25, 0.45), size=(0.25, 0.45), grow=2.0, back=drift)
        fx.rain(self.origin, fwd, _right(h), floor, look.rain, dt)
        cam_right, cam_up, cam_back = view[0, :3], view[1, :3], view[2, :3]
        rain_dir = np.array([0.6, -11.0, 0.0]) - fwd * (g.speed * M)
        cam_pos = self.origin + np.asarray(self.r.camera.position)
        fx.draw(self.r, self.origin, cam_right, cam_up, cam_back, rain_dir, sp, cam_pos)
        # lines of light streaming past near top speed
        k = max(self.streak_boost, (sp - 0.75) / 0.25)
        fx.streaks(front, sp)
        if k > 0.02 and not g.reduced_motion:
            ps, hs, phs = self.world_many(fx.streak_d)
            length = 2.0 + 16.0 * k
            mats = poses(ps, hs, phs, fx.streak_lat, fx.streak_up, size=(0.03, 0.03, length))
            mats[:, :3, 3] -= self.origin
            tint = lin((190, 225, 255), 0.16 * min(1.0, k))
            self.r.draw_instanced(self.lib.cube, self.lib.neon, mats, [tint] * len(mats))

    def world_many(self, d):
        """``world`` for an array of distances (all in the current stage or the one after it)."""
        st = self.stage
        d = np.asarray(d, np.float64)
        if self.next is not None and (d >= st.length).any():
            p, h, ph = st.path.sample(d)
            beyond = d >= st.length
            p2, h2, ph2 = self.next.path.sample(d[beyond] - st.length)
            p[beyond], h[beyond], ph[beyond] = p2, h2, ph2
            return p, h, ph
        return st.path.sample(d)

    def _track_car_on_screen(self, gfx) -> None:
        """Keep the game's ``car_screen`` (1280 x 720 frame) on the car, for the effects it places there."""
        v = self.view_proj @ np.array([0.0, 0.6, 0.0, 1.0])
        if v[3] <= 1e-6:
            return
        x, y = v[0] / v[3], v[1] / v[3]
        w, h = self.ui_size
        ux, uy = (x * 0.5 + 0.5) * w, (0.5 - y * 0.5) * h
        self.game.car_screen = (int(CLASSIC[0] / 2 + (ux - w / 2) / 1.5), int(uy / 1.5))

    # ------------------------------------------------------------------ interface
    def to_ui(self, x: float, y: float) -> tuple[float, float]:
        """A position in the game's 1280 x 720 frame, in UI pixels."""
        w = self.ui_size[0]
        return (w / 2 + (x - CLASSIC[0] / 2) * 1.5, y * 1.5)

    def release(self) -> None:
        """Free this run's stages, skies and effects (the shared library and renderer stay for the next run)."""
        half = self._building or [None, None]
        for st in {id(s): s for s in (self.prev, self.stage, self.next, half[0]) if s is not None}.values():
            st.release()
        envs = (self.prev_env, self.env, self.next_env, half[1])
        for env in {id(e): e for e in envs if e is not None}.values():
            env.release()
        self.fx3d.release()
        self.prev = self.next = self.prev_env = self.next_env = self._building = None

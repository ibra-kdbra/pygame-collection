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
from ...gfx.particles import COLOR, END, KIND, LIFE, MAX, SIZE, VX, VY, X, Y
from ...shell import kit
from .art import TRUCK
from .effects3d import Effects
from .render import PLAYER_Z
from .world3d import (AMBER, CYAN, PINK, TRAFFIC_PAINT, Library, M, Stage, lateral, lin, look_for, poses)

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
        yield
        for _ in st.build():
            yield
        env = self._environment(st)
        yield
        for k in st.chunk_range(0, 300 / M):
            st.chunk(k)
            yield
        self.next, self.next_env = st, env

    def commit(self) -> None:
        """The car has crossed into the prepared stage."""
        if self.next is None:
            return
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
        self._hud(gfx)

    def _camera(self, front: float, dt: float) -> Camera:
        g = self.game
        sp = g.speed / 12000.0
        p, h, ph = self.world(front)
        self.origin = p + _right(h) * float(lateral(g.px))
        self.cam_lat += (float(lateral(g.px)) * 0.85 - self.cam_lat) * min(1.0, dt * 9)
        # the camera lags as the car accelerates and closes in as it brakes
        back = 6.4 + 0.5 * sp + max(-0.6, min(0.5, self.acc * 2.5))
        cp, ch, _ = self.world(front - back / M)
        eye = cp + _right(ch) * self.cam_lat + np.array([0.0, 2.0 + 0.12 * sp, 0.0])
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
        lights.append(SpotLight(tuple(car + fwd * -2.2 + np.array([0.0, 0.6, 0.0]) - self.origin),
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

    def _hud(self, gfx) -> None:
        g = self.game
        c = gfx.begin_ui()
        W, H = self.ui_size
        t = g.time
        pulse = 0.5 + 0.5 * math.sin(t * 10)
        self._effects(c)
        self._stage_card(c)
        self._clock(c, gfx, W, pulse)
        self._score(c, W)
        self._speed(c, W, H)
        self._banners(c, W, H, pulse)
        self._prompts(c, gfx, W, H)
        if g.flash.alpha >= 2:
            c.rect(0, 0, W, H, (*g.flash.color, int(g.flash.alpha * 0.8)))
        c.end()

    def _effects(self, c) -> None:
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

    def _stage_card(self, c) -> None:
        g = self.game
        n = len(g.track.gates)
        look = look_for(g.stage)
        x, y, w, h = 48, 40, 400, 112
        kit.glass(c, x, y, w, h)
        c.text(f"STAGE {g.stage}", x + 28, y + 40, 19, PINK, weight="semibold", tracking=0.12)
        c.text(f"{min(g.gate_i + 1, n)} / {n}", x + w - 28, y + 40, 19, kit.DIM, weight="semibold", align="right")
        c.text(look.name, x + 28, y + 78, 30, kit.TEXT, weight="bold")
        prev_g = g.track.gates[g.gate_i - 1] if 0 < g.gate_i <= n else 0
        nxt_g = g.track.gates[min(g.gate_i, n - 1)] if g.gate_i < n else g.track.n
        f = ((g.pos + PLAYER_Z) / 200 - prev_g) / max(1, nxt_g - prev_g)
        f = max(0.0, min(1.0, f))
        c.rect(x + 28, y + 92, w - 56, 6, (255, 255, 255, 40), radius=3)
        if f > 0.01:
            c.rect(x + 28, y + 92, (w - 56) * f, 6, PINK, radius=3)

    def _clock(self, c, gfx, W: float, pulse: float) -> None:
        g = self.game
        if g.endless:
            c.text("SCORE", W / 2, 66, 19, kit.DIM, weight="semibold", align="center", tracking=0.14)
            c.text(f"{int(g.points):,}", W / 2, 140, 72, kit.TEXT, weight="bold", align="center",
                   shadow=(0, 6, 18, (0, 0, 0, 140)))
            for i in range(3):
                alive = i >= g.hits
                gfx.icons.draw(c, "heart" if alive else "heart_outline", W / 2 - 40 + i * 40, 176, 28,
                               PINK if alive else kit.FAINT)
            return
        low = g.time_left < 10 and g.started
        col = kit.mix(kit.TEXT, (255, 80, 90), pulse) if low else kit.TEXT
        value = f"{g.time_left:.1f}" if g.time_left < 10 else f"{int(math.ceil(g.time_left))}"
        c.text("TIME", W / 2, 66, 19, kit.DIM, weight="semibold", align="center", tracking=0.14)
        c.text(value, W / 2, 146, 84, col, weight="bold", align="center", shadow=(0, 6, 18, (0, 0, 0, 140)))
        if g.banner and str(g.banner[1]).startswith("+"):
            a = int(255 * max(0.0, min(1.0, g.banner[3] / 0.4)))
            c.text(f"{g.banner[1]} at the checkpoint", W / 2, 190, 24, (*CYAN, a), weight="semibold", align="center")

    def _score(self, c, W: float) -> None:
        g = self.game
        right = W - 56
        c.text("DISTANCE", right, 66, 19, kit.DIM, weight="semibold", align="right", tracking=0.14)
        c.text(f"{g.km:.1f} km", right, 118, 46, kit.TEXT, weight="bold", align="right",
               shadow=(0, 4, 12, (0, 0, 0, 140)))
        y = 138
        combo = g.pass_combo
        if combo >= (1 if g.endless else 2) and g.state == "drive":
            label = f"×{combo} CHAIN"
            if g.endless:
                label += f"   score ×{1.0 + 0.25 * min(combo, 8):.2f}"
            tw = c.measure(label, 22, "bold")
            c.rect(right - tw - 44, y, tw + 44, 44, (*PINK, 230), radius=22)
            c.text(label, right - tw / 2 - 22, y + 22, 22, (20, 8, 20), weight="bold", align="center", anchor="middle")
            y += 56
        best = g.best
        if best is not None:
            c.text(f"Best  {g.info.fmt(best, g.mode)}", right, y + 28, 19, kit.DIM, align="right")

    def _speed(self, c, W: float, H: float) -> None:
        g = self.game
        sp = g.speed / 12000.0
        cx, cy, rad = W - 210, H - 170, 124
        lit = int(round(sp * 36))
        for i in range(36):
            ang = math.radians(150 + i * 240 / 35)
            x0, y0 = cx + math.cos(ang) * rad, cy + math.sin(ang) * rad
            x1, y1 = cx + math.cos(ang) * (rad - 18), cy + math.sin(ang) * (rad - 18)
            col = ((255, 60, 170) if i > 28 else (140, 230, 255)) if i < lit else (255, 255, 255, 46)
            c.line(x0, y0, x1, y1, 5, col)
        if g.bend and g.state == "drive":
            ang = math.radians(150 + g.bend[1] * 240)
            c.line(cx + math.cos(ang) * (rad + 8), cy + math.sin(ang) * (rad + 8), cx + math.cos(ang) * (rad - 26),
                   cy + math.sin(ang) * (rad - 26), 5, AMBER)
        c.text(f"{int(sp * 310)}", cx, cy + 18, 72, kit.TEXT, weight="bold", align="center")
        c.text("KM/H", cx, cy + 56, 19, kit.DIM, weight="semibold", align="center", tracking=0.12)
        if g.auto:
            kit.chip(c, cx - 52, cy + 84, "AUTO", CYAN, size=17)

    def _banners(self, c, W: float, H: float, pulse: float) -> None:
        g = self.game
        if g.banner:
            title, sub, col, left_t = g.banner
            a = max(0.0, min(1.0, left_t / 0.4))
            tw = max(c.measure(title, 54, "bold"), c.measure(str(sub), 24, "semibold")) + 96
            kit.glass(c, W / 2 - tw / 2, 252, tw, 124, fill=(22, 24, 33, int(168 * a)),
                      border=(255, 255, 255, int(30 * a)), shadow=0.6 * a)
            c.text(title, W / 2, 314, 54, (*kit.TEXT, int(255 * a)), weight="bold", align="center")
            c.text(str(sub), W / 2, 352, 24, (*col[:3], int(255 * a)), weight="semibold", align="center")
        hint = g.bend_hint()
        if hint is not None:
            d, text, too_fast, _teach = hint
            col = AMBER if too_fast else kit.DIM
            tw = c.measure(text, 24, "bold") + 120
            y = 408 if not g.banner else 450
            kit.glass(c, W / 2 - tw / 2, y, tw, 56, radius=28)
            c.text(text, W / 2 - d * 22, y + 28, 24, kit.TEXT if too_fast else kit.DIM, weight="bold",
                   align="center", anchor="middle")
            a = int(150 + 105 * pulse) if too_fast else 170
            gx = W / 2 + d * (tw / 2 - 40)
            for k in range(3):
                kit.chevron(c, gx + (k - 1) * 13, y + 28, 22, d, (*col[:3], a), 3.6)
            if too_fast:                                    # and an arrow at the screen's edge
                ex = W - 110 if d > 0 else 110
                for k in range(3):
                    kit.chevron(c, ex + d * (k - 1) * 26, H / 2, 64, d, (*AMBER, int((120 + 100 * pulse) * (0.5 + k * 0.25))),
                                7.0)
        if g.offroad:
            self._pill(c, "Off road", W / 2, H - 170, AMBER, 0.66 + 0.34 * pulse)
        if g.state in ("timeup", "crashed"):
            text = "Time up" if g.state == "timeup" else "Wrecked"
            c.text(text, W / 2, H / 2 - 20, 104, (255, 80, 90), weight="bold", align="center",
                   shadow=(0, 8, 30, (0, 0, 0, 170)))

    def _pill(self, c, text, x, y, color, a=1.0, size=24) -> None:
        tw = c.measure(text, size, "bold") + 56
        c.rect(x - tw / 2, y - 26, tw, 52, (22, 24, 33, int(200 * a)), radius=26, border=1.2,
               border_color=(*color[:3], int(160 * a)))
        c.text(text, x, y, size, (*color[:3], int(255 * a)), weight="bold", align="center", anchor="middle")

    def _prompts(self, c, gfx, W: float, H: float) -> None:
        g = self.game
        pointer = g.input.last_device in ("mouse", "touch")
        if not g.started:
            a = 0.72 + 0.28 * (0.5 + 0.5 * math.sin(g.time * 3.2))
            self._pill(c, "Hold to drive" if pointer else "Hold Up or W to drive", W / 2, H / 2 + 110, kit.TEXT, a, 26)
            hints = [("Mouse", "Steer")] if pointer else [("← →", "Steer"), ("↓", "Brake"), ("C", "Auto-throttle")]
            widths = [max(c.measure(k, 16, "semibold") + 18, 30) + 36 + c.measure(label, 18) for k, label in hints]
            x = W / 2 - sum(widths) / 2
            for (k, label), w in zip(hints, widths, strict=True):
                kit.keycap(c, x, H / 2 + 168, k, label)
                x += w
        if not pointer or g.state != "drive":
            return
        if g.ptr_mode == "brake":
            self._pill(c, "Braking", W / 2, H * 0.24 + 40, kit.TEXT, 0.9, 20)
        if g._ptr_active:
            x = max(40.0, min(W - 40.0, g.ptr_x))
            c.line(x, H - 225, x, H - 30, 3, (255, 255, 255, 120))
            gfx.icons.draw(c, "back", W / 2 - 330, H - 105, 32, (*kit.TEXT, 130))
            gfx.icons.draw(c, "forward", W / 2 + 330, H - 105, 32, (*kit.TEXT, 130))

    def release(self) -> None:
        """Free this run's stages and skies (the shared library and renderer stay for the next run)."""
        for st in (self.prev, self.stage, self.next):
            if st is not None:
                st.release()
        for env in {id(e): e for e in (self.prev_env, self.env, self.next_env) if e is not None}.values():
            env.release()
        self.prev = self.next = self.prev_env = self.next_env = None

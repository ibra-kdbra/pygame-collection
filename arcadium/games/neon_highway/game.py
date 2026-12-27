"""Neon Highway gameplay: outrun the clock through checkpoints, or survive the endless run."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp
from ...gfx import icons, theme
from ...gfx.text import draw_vtext
from ...ui import hud
from ..base import GameScene
from .art import TRUCK
from .render import CAM_H, FOV_DEPTH, HORIZON, HY, PLAYER_Z, Renderer
from .track import SEG, Track

MAX_SPEED = 12000.0                 # world units per second (60 segments)
ACCEL = MAX_SPEED / 5
BRAKE = MAX_SPEED * 0.95
COAST = MAX_SPEED / 6
OFFROAD_DECEL = MAX_SPEED / 2.2
OFFROAD_LIMIT = MAX_SPEED / 4
CENTRIFUGAL = 0.34
KMH = 310                           # speed shown at MAX_SPEED
KM_PER_UNIT = 6.5e-6                # one world unit in kilometres, so top speed is about 280 km/h of "real" distance
START_TIME = 30.0
STEER_RATE = 2.1                    # road units per second of sideways travel at full speed and full lock
BEND_MARGIN = 0.8                   # share of steering authority a bend may use, leaving room for traffic
BEND_WARN = 2.6                     # curve strength that earns a warning
BEND_LOOK = 80                      # segments ahead that are checked for bends
PAR_SCORE_PER_KM = 100              # Endless points per kilometre before the chain multiplier
LANE_X = (-0.66, 0.0, 0.66)
CAR_HIT_W = 0.26                    # half the combined width of two cars in road units
CAR_HIT_LEN = 230.0                 # half the combined length of two cars in world units (the classic sprites)
FOLLOW_GAP = 1600.0                 # traffic slows behind a slower car in its lane closer than this
ENGINE_SPACING = 1.3                # traffic spacing in the engine window, where cars are drawn at their real
                                    # size and fill more of the road (measured with tools/neon_highway_playtest.py)
MAX_HITS = 3
HOT = (255, 90, 120)

SFX = {
    "nh_rumble": dict(wave="noise", freq=260, freq_end=120, duration=0.12, attack=0.004, decay=0.05, sustain=0.5,
                      release=0.04, volume=0.4, lowpass=0.2),
    "nh_crash": dict(wave="noise", freq=420, freq_end=50, duration=0.45, attack=0.002, decay=0.2, sustain=0.2,
                     release=0.2, volume=0.55, lowpass=0.3),
    "nh_tick": dict(wave="square", freq=1500, duration=0.05, attack=0.001, decay=0.03, sustain=0.0, release=0.02,
                    volume=0.14, duty=0.4),
}
SIGNAL_TIME = 0.8                   # traffic shows its indicator this long before changing lanes


def crash_cost(stage: int) -> float:
    """Seconds a crash takes off the Arcade clock; it grows a little with the stage."""
    return 3.0 + 0.5 * min(stage - 1, 4)


def checkpoint_pace(stage: int) -> float:
    """Checkpoint time as a multiple of the full-speed time for the next section.

    Generous on the first two stages, then it tightens until the clock only rewards clean, quick driving.
    """
    if stage <= 2:
        return 1.35 - 0.05 * (stage - 1)
    return max(1.04, 1.18 - 0.035 * (stage - 3))


def safe_speed(curve: float) -> float:
    """Largest speed (fraction of MAX_SPEED) at which steering can still hold a bend of this strength.

    Steering authority is STEER_RATE * (0.1 + 0.9 * speed); the push outwards is
    2 * speed^2 * curve * CENTRIFUGAL. Solve authority = push for the speed.
    """
    c = abs(curve)
    if c < 1e-6:
        return 1.0
    a = 2 * c * CENTRIFUGAL
    auth = BEND_MARGIN * STEER_RATE
    b, d = auth * 0.9, auth * 0.1
    return min(1.0, (b + math.sqrt(b * b + 4 * a * d)) / (2 * a))


def chain_multiplier(chain: int) -> float:
    """Endless score multiplier for a run of close passes."""
    return 1.0 + 0.25 * min(chain, 8)


class Car:
    """One piece of traffic. ``z`` is the absolute position along the stage."""

    __slots__ = ("z", "x", "speed", "kind", "target", "change_t", "passed", "signal")

    def __init__(self):
        self.z = self.x = self.speed = 0.0
        self.kind = 0
        self.target = 0.0
        self.change_t = 0.0
        self.passed = False
        self.signal = 0.0               # seconds of indicator left before a lane change starts


class NeonHighway(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.endless = mode == "Endless"
        for name, params in SFX.items():
            self.audio.define(name, **params)
        self.audio.warm("win", "powerup", "hit", "whoosh", "bell", "tick", "zap", "nh_rumble", "nh_crash")
        for key, make in self._loop_sounds().items():
            self.audio.warm_loop(key, make)
        host = getattr(app, "engine", None)
        self.r = None if host is not None else Renderer()   # the classic window's pseudo-3D road
        self.view = None                                    # the engine window's 3D world (view3d)
        self.view_size = (WIDTH, HEIGHT)                    # pointer coordinates: the classic frame or UI pixels
        self.stage = 1
        self.track = Track(1, random.Random(random.getrandbits(32)))
        self._next_track = None
        self._prep = None
        if self.r is not None:
            self.r.set_palette(self.track.palette)
        self.pos = 0.0
        self.speed = 0.0
        self.px = 0.0
        self.steer = 0.0
        self.lean = 0
        self.braking = False
        self.scroll = 0.0
        self.started = False
        self.state = "drive"            # drive | timeup | crashed
        self.state_t = 0.0
        self.time_left = START_TIME
        self.km = 0.0
        self.gate_i = 0
        self.checkpoints = 0
        self.top_speed = 0.0
        self.passed = 0
        self.hits = 0
        self.stage_hits = 0             # crashes on the current stage, for the spotless-stage trophy
        self.invuln = 0.0
        self.bounce = 0.0
        self.low_tick = 0
        self.squeal = 0.0               # how hard the tyres are working (0..1): braking hard or at the bend's limit
        self.rumble_t = 0.0
        self.offroad = False
        self.banner = None              # (title, sub, colour, time_left)
        self.pass_combo = 0
        self.combo_t = 0.0
        self.best_chain = 0
        self.points = 0.0               # Endless score: distance points times the close-pass multiplier
        self.auto = bool(self.data.get("auto", False))
        self.bend = None                # (direction, safe speed fraction) while a bend is coming up
        self.bends_seen = 0
        self.bend_taught = False
        self._ptr_active = False
        self.ptr_mode = None
        self.ptr_x = WIDTH / 2
        self._scaled = None
        self.spacing_scale = ENGINE_SPACING if host is not None else 1.0
        self.cars = [Car() for _ in range(14)]
        self._place_cars()
        self.car_screen = (WIDTH // 2, int(2 * (HORIZON + FOV_DEPTH / PLAYER_Z * CAM_H * HY)) - 36)
        if host is not None:
            from .view3d import HighwayView
            from .world3d import hit_box

            self.native = True
            self.toast_corner = True            # trophy notices bottom-left, clear of the car
            self.camera_far = bool(self.data.get("camera_far", False))
            self._hit_box = hit_box
            self.view = HighwayView(host, self)
            # sparks, smoke and dust happen in the 3D world instead; the calls stay so the run's random
            # numbers are drawn exactly as in the classic window (daily challenges match in both)
            self.particles.limit = 0

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

    def stage_name(self) -> str:
        if self.view is not None:
            from .world3d import look_for

            return look_for(self.stage).name
        return self.track.palette.name

    def _hit(self, c: Car) -> tuple[float, float]:
        """How close (along the road, sideways) a car can come before it touches the player."""
        if self.view is not None:
            return self._hit_box(c.kind)
        return CAR_HIT_LEN, CAR_HIT_W

    # ------------------------------------------------------------------ traffic
    @property
    def spacing(self) -> float:
        base = 12500 - 900 * (self.stage - 1)
        if self.endless:
            base -= min(5200, self.km * 120)
        return max(4600.0, base) * self.spacing_scale

    def _place_cars(self) -> None:
        z = self.pos + PLAYER_Z + 7000
        for c in self.cars:
            self._spawn(c, z)
            z += self.spacing * random.uniform(0.8, 1.25)

    def _spawn(self, c: Car, z: float) -> None:
        c.z = z % self.track.length
        c.x = random.choice(LANE_X)
        c.target = c.x
        c.change_t = random.uniform(4, 10)
        c.signal = 0.0
        c.kind = TRUCK if random.random() < 0.14 else random.randrange(7)
        top = min(0.6, 0.4 + 0.015 * self.stage)
        c.speed = MAX_SPEED * (random.uniform(0.16, 0.24) if c.kind == TRUCK else random.uniform(0.2, top))
        c.passed = False

    def _rel(self, z: float, front: float) -> float:
        L = self.track.length
        return (z - front + L / 2) % L - L / 2

    def _update_cars(self, dt: float, front: float) -> None:
        L = self.track.length
        furthest = max(self._rel(c.z, front) for c in self.cars)
        for c in self.cars:
            # keep a gap to a slower car ahead in the same lane instead of driving through it
            for o in self.cars:
                if o is not c and o.speed < c.speed and abs(o.x - c.x) < 0.3 and 0 < self._rel(o.z, c.z) < FOLLOW_GAP:
                    c.speed = o.speed
            c.z = (c.z + c.speed * dt) % L
            rel = self._rel(c.z, front)
            # occasional lane change when the target lane is clear
            c.change_t -= dt
            if c.change_t <= 0 and c.target == c.x:
                c.change_t = random.uniform(5, 12)
                lane = random.choice(LANE_X)
                if lane != c.x and all(o is c or abs(o.x - lane) > 0.3 or abs(self._rel(o.z, c.z)) > 1400
                                       for o in self.cars) and self._clear_of_player(c, lane, front):
                    c.target = lane
                    c.signal = SIGNAL_TIME          # indicate first, then move over
            if c.x != c.target:
                if c.signal > 0:
                    c.signal -= dt
                else:
                    step = 0.45 * dt
                    c.x += max(-step, min(step, c.target - c.x))
            if rel < -2600:
                furthest += self.spacing * random.uniform(0.8, 1.3)
                self._spawn(c, front + max(furthest, 24000))
            elif not c.passed and rel < 0 and self.started:
                c.passed = True
                self._on_pass(c)
            elif c.passed and rel > 600:
                c.passed = False

    def _clear_of_player(self, c: Car, lane: float, front: float) -> bool:
        """Traffic never cuts into the player's lane while the player is alongside or closing in on it."""
        if abs(self.px - lane) > 0.45:
            return True
        rel = self._rel(front, c.z)                         # where the player is, seen from the car
        closing = max(0.0, self.speed - c.speed)
        # the indicator and the move across take about 2.3 s; keep that much of the player's approach clear
        return not (-(1400 + closing * (SIGNAL_TIME + 1.5)) < rel < 1400)

    def _on_pass(self, c: Car) -> None:
        self.passed += 1
        gap = abs(c.x - self.px)
        side = 1 if c.x > self.px else -1
        # the closer and faster the pass, the louder and higher the whoosh
        closing = clamp((self.speed - c.speed) / MAX_SPEED)
        near = clamp(1.0 - gap / 1.2)
        self.audio.play("whoosh", 0.2 + 0.3 * near + 0.25 * closing,
                        pitch=0.85 + 0.45 * closing + random.uniform(-0.05, 0.05), pan=side * 0.7, cooldown=0.12)
        # once time is up or the car is wrecked, passes no longer earn time or chain
        close = gap < 0.56 and self.speed > MAX_SPEED * 0.35 and self.state == "drive"
        self._fx("pass", car=c, close=close)
        if close:
            self.input.rumble(0.0, 0.35, 70)
            self.pass_combo = self.pass_combo + 1 if self.combo_t > 0 else 1
            self.best_chain = max(self.best_chain, self.pass_combo)
            self.combo_t = 3.5
            if self.pass_combo >= 3:
                self.unlock("slipstream")
            bonus = 0.5 if not self.endless else 0.0
            self.time_left += bonus
            txt = "Close pass" + (f"  +{bonus:.1f}s" if bonus else "")
            if self.endless:
                pts = 25 * chain_multiplier(self.pass_combo)
                self.points += pts
                txt += f"  +{int(pts)}"
            if self.pass_combo >= 2:
                txt += f"  x{self.pass_combo}"
            self._note("pass", txt, theme.AMBER, self.car_screen[0] + side * 150, self.car_screen[1] - 90, 18, 1.0, 50)
            self.audio.play("zap", 0.5, pitch=1.0 + 0.1 * min(self.pass_combo, 6))
            self.particles.sparks(self.car_screen[0] + side * 80, self.car_screen[1] - 20, theme.AMBER, 4,
                                  direction=270 + side * 30, spread=40)

    # ------------------------------------------------------------------ input
    def _controls(self):
        inp = self.input
        ax, _ = inp.axis()
        throttle = inp.held("up") or inp.held("action") or inp.key_held(pygame.K_w)
        brake = inp.held("down") or inp.held("action2")
        if inp.pressed("action3"):
            self._toggle_auto()
        if self.auto and self.started:
            throttle = True
        target = ax
        if inp.clicked(1):
            self._ptr_active = True
        if not inp.mouse_down(1):
            self._ptr_active = False
        self.ptr_mode = None
        if self._ptr_active:
            mx, my = inp.mouse_pos
            vw, vh = self.view_size
            self.ptr_x = mx
            # the pointer picks a lane position and the car steers towards it
            wanted = clamp((mx - vw / 2) / (vw * 0.3), -1.25, 1.25)
            target = clamp((wanted - self.px) * 3.0, -1, 1)
            if my < vh * 0.24:
                brake = True
                self.ptr_mode = "brake"
            else:
                throttle = True
                self.ptr_mode = "gas"
        return target, throttle, brake

    def _toggle_auto(self) -> None:
        """Auto-throttle keeps the pedal down so only steering and braking are needed."""
        self.auto = not self.auto
        self.data["auto"] = self.auto
        self.save()
        self._note("auto", "Auto-throttle on" if self.auto else "Auto-throttle off", theme.TEXT, WIDTH // 2,
                   HEIGHT // 2 + 20, 18, 1.0, 30)
        self.audio.play("toggle", 0.7)

    def _toggle_camera(self) -> None:
        """The engine window's chase camera: close behind the car, or further back and higher."""
        self.camera_far = not self.camera_far
        self.data["camera_far"] = self.camera_far
        self.save()
        self.audio.play("toggle", 0.7)

    def pause_actions(self) -> list:
        actions = [(f"Auto-throttle: {'on' if self.auto else 'off'}", "bolt", self._toggle_auto)]
        if self.view is not None:
            actions.append((f"Camera: {'far' if self.camera_far else 'near'}", "eye", self._toggle_camera))
        return actions

    def _note(self, kind: str, text: str, color, x, y, size, life, rise) -> None:
        """A short message: floating text in the classic window, the HUD's notes in the engine window."""
        if self.view is not None:
            self.view.hud.note(kind, text, color)
        else:
            self.floaters.add(x, y, text, color, size, life, rise)

    def _scan_bend(self, seg: int) -> None:
        """Look down the road for a bend that full throttle cannot hold, and note a safe speed for it."""
        track = self.track
        worst = 0.0
        for k in range(0, BEND_LOOK, 4):
            c = track.curve[(seg + k) % track.n]
            if abs(c) > abs(worst):
                worst = c
        if abs(worst) >= BEND_WARN and safe_speed(worst) < 0.97:
            if self.bend is None:
                self.bends_seen += 1
            self.bend = (1 if worst > 0 else -1, safe_speed(worst))
        else:
            self.bend = None

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.frozen or self.over:
            return
        target, throttle, brake = self._controls()
        if not self.started and (target or throttle or brake or self.input.tap()):
            self.started = True
        self.scroll += 6.0 * dt if not self.started else 0.0
        self.banner = (*self.banner[:3], self.banner[3] - dt) if self.banner and self.banner[3] > dt else None
        self.invuln = max(0.0, self.invuln - dt)
        self.bounce = damp(self.bounce, 0.0, 12, dt)
        self.combo_t = max(0.0, self.combo_t - dt)
        if self.combo_t <= 0:
            self.pass_combo = 0
        track = self.track
        front = self.pos + PLAYER_Z
        sp = self.speed / MAX_SPEED
        if self.state != "drive":
            throttle, brake, target = False, True, 0.0
            self.state_t += dt
            if self.state_t > (1.4 if self.state == "timeup" else 1.0) and not self.over:
                self._finish()
        if not self.started:
            throttle = brake = False
        self.braking = brake and self.speed > 200

        # --- steering (the steering rate scales with speed, like a real car)
        self.steer = damp(self.steer, target, 11 if self._ptr_active else 9, dt)
        self.lean = 0 if abs(self.steer) < 0.25 else (1 if self.steer > 0 else -1)
        seg = int(front // SEG) % track.n
        slope = (track.y[seg + 1] - track.y[seg]) / SEG
        self.px += self.steer * dt * STEER_RATE * (0.1 + 0.9 * sp if self.speed > 100 else 0.0)
        self.px -= dt * 2 * sp * sp * track.curve[seg] * CENTRIFUGAL
        self._scan_bend(seg)

        # --- speed
        off = abs(self.px) > 1.0
        self.offroad = off and self.speed > 800
        if throttle:
            self.speed += ACCEL * dt * clamp(1.0 - slope * 0.9, 0.55, 1.25)
        elif brake:
            self.speed -= BRAKE * dt
        else:
            self.speed -= COAST * dt
        if off and self.speed > OFFROAD_LIMIT:
            # grass drags you down to a crawl but never to a standstill, so you can always steer back
            self.speed = max(OFFROAD_LIMIT, self.speed - OFFROAD_DECEL * dt)
        self.speed = clamp(self.speed, 0.0, MAX_SPEED)
        self.px = clamp(self.px, -2.6, 2.6)
        self.top_speed = max(self.top_speed, self.speed)

        prev_front = front
        step = self.speed * dt
        # long frames are split so a fast car cannot skip over traffic
        parts = max(1, int(step // 220) + 1)
        for _ in range(parts):
            self.pos += step / parts
            if self.state == "drive" and parts > 1 and self.pos < track.length:
                self._collide(self.pos + PLAYER_Z)
        if self.started:
            self.km += step * KM_PER_UNIT
            if self.endless:
                self.points += step * KM_PER_UNIT * PAR_SCORE_PER_KM * chain_multiplier(self.pass_combo)
                self.score = int(self.points)
                if self.km >= 20:
                    self.unlock("long_haul")
            else:
                self.score = self.km
        if self.pos >= track.length:
            self._next_stage()
        front = self.pos + PLAYER_Z
        self.scroll += track.curve[seg] * sp * dt * 38

        if self.started and not self.endless and self.state == "drive":
            self.time_left -= dt
            if self.time_left <= 0:
                self.time_left = 0.0
                self._time_up()
            elif self.time_left < 10:
                n = int(math.ceil(self.time_left))
                if n != self.low_tick:
                    self.low_tick = n
                    self.audio.play("nh_tick", 1.0, pitch=1.0 + (10 - n) * 0.05)
        # --- checkpoints
        gates = self.track.gates
        if self.state == "drive" and self.gate_i < len(gates) and front >= gates[self.gate_i] * SEG > prev_front - 1:
            self._checkpoint()
        # --- world interaction
        if self.state == "drive":
            self._collide(front)
        self._update_cars(dt, front)
        self._effects(dt, sp, off, throttle)
        if self._prep is not None:
            try:
                next(self._prep)
            except StopIteration:
                self._prep = None

    # ------------------------------------------------------------------ events
    def _checkpoint(self) -> None:
        track = self.track
        final = self.gate_i == len(track.gates) - 1
        self.gate_i += 1
        self.checkpoints += 1
        self.unlock("first_gate")
        if final and not self.endless:
            if self.stage_hits == 0:
                self.unlock("clean_stage")
            if self.stage >= 3:
                self.unlock("three_stages")
        if final:
            self._prepare_next()
        nxt = track.section_len[self.gate_i] if self.gate_i < len(track.gates) else 900
        # time to drive the next section at a "par" pace; par gets stricter with each stage
        pace = checkpoint_pace(self.stage)
        bonus = nxt * SEG / MAX_SPEED * pace
        if self.endless:
            title = f"Stage {self.stage} clear" if final else "Checkpoint"
            sub = f"{self.km:.1f} km"
        else:
            self.time_left += bonus
            title = f"Stage {self.stage} clear" if final else "Checkpoint"
            sub = f"+{bonus:.0f} seconds"
        self.banner = (title, sub, theme.CYAN if not final else theme.AMBER, 2.0)
        self.audio.play("win", 0.8)
        self.audio.play("bell", 0.6)
        # the banner already shows the bonus, so no floating copy of it
        self.flash.trigger((120, 230, 255), 0.2)
        self.input.rumble(0.15, 0.3, 120)
        self._fx("checkpoint", final=final, bonus=0.0 if self.endless else bonus)
        self.particles.burst(WIDTH // 2, 260, theme.CYAN, 20, 1.2, colors=[theme.CYAN, theme.WHITE, theme.PINK])

    def _prepare_next(self) -> None:
        """Build the next stage ahead of time; its assets are made a piece per frame."""
        self._next_track = Track(self.stage + 1, random.Random(random.getrandbits(32)))
        if self.view is not None:
            self._prep = self.view.prepare(self._next_track, self.stage + 1)
        else:
            self._prep = self.r.prepare(self._next_track.palette)

    def _next_stage(self) -> None:
        old = self.track.length
        if self._next_track is None:
            self._prepare_next()
        if self._prep is not None:   # finish whatever is left (normally nothing)
            for _ in self._prep:
                pass
        if self.view is not None:
            self.view.commit()
        else:
            self.r.commit()
        # traffic keeps its place relative to the car: cars ahead have already wrapped onto the old stage's
        # start, so shifting every car by the old length would make them jump
        front = self.pos + PLAYER_Z
        rels = [self._rel(c.z, front) for c in self.cars]
        self.stage += 1
        self.track, self._next_track, self._prep = self._next_track, None, None
        self.pos -= old
        front = self.pos + PLAYER_Z
        for c, rel in zip(self.cars, rels, strict=True):
            c.z = (front + rel) % self.track.length
        self.gate_i = 0
        self.stage_hits = 0
        self.banner = (f"Stage {self.stage}", self.stage_name(), theme.PINK, 2.4)
        self.audio.play("powerup", 0.8)
        self.flash.trigger((255, 255, 255), 0.3, decay=6.0)
        self._fx("stage")

    def _collide(self, front: float) -> None:
        if self.invuln > 0:
            return
        for c in self.cars:
            rel = self._rel(c.z, front)
            reach, width = self._hit(c)
            if -reach < rel < reach and abs(c.x - self.px) < width:
                self._crash(c)
                return
        # solid roadside props
        if abs(self.px) > 1.25 and self.speed > 1500:
            seg = int(front // SEG)
            for k in (-1, 0, 1):
                for key, off, solid in self.track.props.get((seg + k) % self.track.n, ()):
                    if solid and abs(off - self.px) < 0.34:
                        self._crash(None, key)
                        return

    def _crash(self, car: Car | None, prop: str | None = None) -> None:
        self.hits += 1
        self.stage_hits += 1
        self.invuln = 1.3
        self.pass_combo = 0
        self.combo_t = 0.0
        cost = 0.0 if self.endless else crash_cost(self.stage)
        self.time_left = max(0.0, self.time_left - cost)
        cx, cy = self.car_screen
        sp = self.speed / MAX_SPEED
        if car is not None:
            side = 1 if self.px >= car.x else -1
            self.px += side * 0.18
            self.speed = min(self.speed, car.speed) * 0.5
            self.pos = max(0.0, self.pos - max(180.0, 400 * sp))
            car.speed *= 1.15
        else:
            self.speed *= 0.3
            self.px = clamp(self.px * 0.8, -1.2, 1.2) if abs(self.px) > 1.3 else self.px
        self.shake.add(0.3 + 0.2 * sp)
        self.hitstop(0.07)
        self.input.rumble(0.8, 1.0, 320)
        self._fx("crash", car=car, prop=prop, speed=sp, cost=cost)
        self.flash.trigger((255, 90, 90), 0.25)
        self.particles.burst(cx, cy - 30, HOT, 16, 1.1, colors=[HOT, theme.AMBER, theme.WHITE])
        self.particles.sparks(cx, cy - 10, theme.AMBER, 10, direction=270, spread=120)
        self.audio.play("nh_crash", 1.0)
        self.audio.play("hit", 0.6)
        self.shockwave(cx, cy - 30, 1.0)
        self._note("crash", "Crash" + (f"  -{cost:.0f}s" if cost else ""), HOT, cx, cy - 170, 28, 0.9, 50)
        if self.endless and self.hits >= MAX_HITS:
            self.state = "crashed"
            self.state_t = 0.0
            self.shake.add(0.8)
            self.audio.play("explode", 1.0)
            self.particles.burst(cx, cy - 30, theme.AMBER, 30, 1.6, colors=[HOT, theme.AMBER, theme.WHITE])

    def _time_up(self) -> None:
        self.state = "timeup"
        self.state_t = 0.0
        self.audio.play("lose", 0.8)
        self.flash.trigger((255, 120, 80), 0.2)

    def _finish(self) -> None:
        self.score = int(self.points) if self.endless else round(self.km, 1)
        top = f"{int(self.top_speed / MAX_SPEED * KMH)} km/h"
        if self.endless:
            stats = [("Distance", f"{self.km:.1f} km"), ("Best chain", f"x{self.best_chain}"), ("Top speed", top),
                     ("Cars passed", self.passed)]
        else:
            stats = [("Stage", f"{self.stage} · {self.stage_name()}"), ("Checkpoints", self.checkpoints), ("Top speed", top),
                     ("Cars passed", self.passed)]
        self.game_over(self.score, title="Crashed out" if self.state == "crashed" else "Time up",
                       subtitle="Three crashes ended the run." if self.state == "crashed" else "The clock beat you.",
                       stats=stats)

    @staticmethod
    def _loop_sounds() -> dict:
        from . import sound

        loops = {f"nh_engine{i}": (lambda rate, hz=hz, i=i: sound.engine_layer(rate, hz, seed=i))
                 for i, hz in enumerate(sound.ENGINE_HZ)}
        loops.update(nh_wind=sound.wind, nh_tyres=sound.tyres, nh_rain=sound.rain)
        return loops

    def _sounds(self, dt: float, sp: float, throttle: bool) -> None:
        """The continuous sounds: engine layers crossfaded by speed, wind, tyres and (in the rain) rain."""
        from . import sound

        self.audio.intensity = sp if self.state == "drive" else 0.5       # the faster, the more of the band plays
        loops = self._loop_sounds()
        level = (0.5 + 0.4 * sp) if throttle and self.started else (0.32 + 0.25 * sp)
        if self.state != "drive":
            level *= 0.7
        for i, w in sound.engine_mix(sp):
            key = f"nh_engine{i}"
            self.audio.loop(key, loops[key], level * w)
        self.audio.loop("nh_wind", loops["nh_wind"], 0.4 * sp * sp)
        self.audio.loop("nh_tyres", loops["nh_tyres"], 0.55 * self.squeal)
        rain = self.view.rain if self.view is not None else 0.0
        if rain > 0:
            self.audio.loop("nh_rain", loops["nh_rain"], 0.28 * rain)

    def _grip(self, sp: float) -> float:
        """How hard the tyres work: braking from speed, or a bend pushing near the edge of the steering."""
        if self.offroad or self.speed < 300:
            return 0.0
        brake = clamp((sp - 0.35) * 1.6) if self.braking else 0.0
        seg = int((self.pos + PLAYER_Z) // SEG) % self.track.n
        push = 2 * sp * sp * abs(self.track.curve[seg]) * CENTRIFUGAL
        hold = STEER_RATE * (0.1 + 0.9 * sp)
        corner = clamp((push / hold - 0.55) * 2.2)
        return max(brake, corner)

    def _fx(self, kind: str, **kw) -> None:
        """Tell the 3D view about a moment worth showing (crash, pass, checkpoint, new stage)."""
        if self.view is not None:
            self.view.fx(kind, **kw)

    def _effects(self, dt: float, sp: float, off: bool, throttle: bool = False) -> None:
        """Engine note, rumble, skids, dust and the bumpy ride."""
        self.squeal = damp(self.squeal, self._grip(sp), 10, dt)
        self._sounds(dt, sp, throttle)
        cx, cy = self.car_screen
        if self.offroad:
            self.rumble_t -= dt
            self.shake.add(0.6 * dt * sp + 0.02)
            if self.rumble_t <= 0:
                self.rumble_t = 0.09
                self.audio.play("nh_rumble", 0.7, pitch=random.uniform(0.9, 1.1))
                self.input.rumble(0.35, 0.12, 110)
            if random.random() < 0.6:
                col = random.choice(((120, 96, 150), (90, 70, 120), (160, 120, 170)))
                self.particles.emit(cx + random.choice((-60, 60)), cy - 4, 1, col, speed=(40, 160), angle=(200, 340),
                                    life=(0.3, 0.7), size=(3, 7), end_size=0.1, drag=2.0)
            self.bounce = random.uniform(-3, 3)
        elif self.speed > MAX_SPEED * 0.3 and abs(self.steer) > 0.6 and abs(self.px) > 0.55:
            self.bounce = random.uniform(-1, 1)
        if self.braking and self.speed > MAX_SPEED * 0.4:
            self.particles.emit(cx + random.choice((-62, 62)), cy - 2, 1, (200, 200, 220), speed=(10, 60),
                                angle=(180, 360), life=(0.2, 0.4), size=(2, 4), drag=3)

    # ------------------------------------------------------------------ drawing
    def draw_gpu(self, gfx) -> None:
        """The engine window: the 3D world and its HUD (``view3d``)."""
        self.view_size = gfx.ui_size
        self.view.draw(gfx)

    def draw(self, surf):
        sp = self.speed / MAX_SPEED
        bounce = 0.0 if self.reduced_motion else self.bounce + (
            math.sin(self.time * 40) * 0.5 * sp if self.speed > 400 else math.sin(self.time * 9) * 0.4)
        blink = 1.0 if (self.invuln > 0 and int(self.time * 14) % 2 == 0) else 0.0
        view = self.r.render(self.track, self.pos, self.px, self.scroll, [(c.z, c.x, c.kind) for c in self.cars],
                             (self.lean, self.braking, bounce, blink), self.track.gates[-1])
        ox, oy = self.shake.offset
        if ox or oy:
            if self._scaled is None or self._scaled.get_size() != surf.get_size():
                self._scaled = pygame.Surface(surf.get_size())
            pygame.transform.scale(view, surf.get_size(), self._scaled)
            surf.fill((0, 0, 0))
            surf.blit(self._scaled, (ox, oy))
        else:
            pygame.transform.scale(view, surf.get_size(), surf)
            if surf.get_flags() & pygame.SRCALPHA:      # scaling copies the view's empty alpha byte
                surf.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MAX)
        self.draw_fx(surf)
        self._draw_hud(surf)
        self._draw_pointer_hints(surf)
        if not self.started:
            pointer = self.input.last_device in ("mouse", "touch")
            self.draw_prompt(surf, "Hold to drive" if pointer else "Hold Up or W to drive", y=HEIGHT // 2 + 60)
            hints = ([("Mouse", "Steer")] if pointer else [("Left Right", "Steer"), ("Down", "Brake"), ("C", "Auto-throttle")])
            hud.keycaps(surf, hints, ((WIDTH - hud.keycaps_width(hints)) // 2, HEIGHT // 2 + 106))

    def _readout(self, surf, rect, label, value, color=theme.TEXT, size=24):
        """A HUD tile with a small label over a value."""
        hud.stat(surf, rect, label, value, color, size)

    def _draw_hud(self, surf) -> None:
        low = (not self.endless) and self.time_left < 10 and self.started
        pulse = 0.5 + 0.5 * math.sin(self.time * 10)
        # --- top centre: the clock (or distance in endless mode)
        if not self.endless:
            col = theme.mix(theme.TEXT, theme.RED, pulse) if low else theme.TEXT
            value = f"{self.time_left:.1f}" if self.time_left < 10 else f"{int(math.ceil(self.time_left))}"
            self._readout(surf, pygame.Rect(WIDTH // 2 - 80, 28, 160, 76), "TIME LEFT", value, col, 32)
        else:
            self._readout(surf, pygame.Rect(WIDTH // 2 - 80, 28, 160, 76), "SCORE", f"{int(self.points):,}", theme.TEXT, 28)
            for i in range(MAX_HITS):
                icons.draw_icon(surf, "heart" if i >= self.hits else "heart_outline", (WIDTH // 2 - 30 + i * 30, 124), 20,
                                theme.PINK if i >= self.hits else theme.TEXT_FAINT)
        # --- top left: stage and checkpoint progress
        n = len(self.track.gates)
        left = pygame.Rect(32, 28, 232, 76)
        hud.tile(surf, left)
        draw_vtext(surf, f"Stage {self.stage}", (left.x + 16, left.y + 22), 15, theme.TEXT, anchor="midleft", weight=1.2)
        draw_vtext(surf, f"{min(self.gate_i + 1, n)} / {n}", (left.right - 16, left.y + 22), 12, theme.TEXT_DIM,
                   anchor="midright", weight=1.1)
        prev_g = self.track.gates[self.gate_i - 1] if 0 < self.gate_i <= n else 0
        nxt_g = self.track.gates[min(self.gate_i, n - 1)] if self.gate_i < n else self.track.n
        f = clamp(((self.pos + PLAYER_Z) / SEG - prev_g) / max(1, nxt_g - prev_g))
        draw_vtext(surf, "CHECKPOINT", (left.x + 16, left.y + 46), 10, theme.TEXT_FAINT, anchor="midleft", weight=1.05)
        hud.bar(surf, pygame.Rect(left.x + 16, left.y + 58, left.w - 32, 5), f)
        # --- top right: distance (or cars passed) and best
        right = pygame.Rect(WIDTH - 32 - 160, 28, 160, 76)
        self._readout(surf, right, "DISTANCE", f"{self.km:.1f} km", theme.TEXT, 28)
        if self.endless and self.state == "drive":
            chain = hud.tile(surf, pygame.Rect(32, 112, 232, 36))
            mult = chain_multiplier(self.pass_combo)
            on = self.pass_combo > 0
            draw_vtext(surf, f"Chain x{self.pass_combo}" if on else "Chain", (chain.x + 16, chain.centery), 13,
                       theme.AMBER if on else theme.TEXT_DIM, anchor="midleft", weight=1.15)
            draw_vtext(surf, f"score x{mult:.2f}", (chain.right - 16, chain.centery), 13,
                       theme.TEXT if on else theme.TEXT_FAINT, anchor="midright", weight=1.1)
        self.draw_best(surf, (WIDTH - 32, 120), "topright")
        # --- bottom right: speed
        kmh = int(self.speed / MAX_SPEED * KMH)
        box = pygame.Rect(WIDTH - 32 - 220, HEIGHT - 32 - 84, 220, 84)
        hud.tile(surf, box)
        draw_vtext(surf, str(kmh), (box.x + 98, box.y + 32), 36, theme.TEXT, anchor="midright", weight=1.15)
        draw_vtext(surf, "KM/H", (box.x + 110, box.y + 38), 10, theme.TEXT_FAINT, anchor="midleft", weight=1.05)
        bar = pygame.Rect(box.x + 16, box.bottom - 22, box.w - 32, 5)
        hud.bar(surf, bar, self.speed / MAX_SPEED)
        if self.bend and self.state == "drive":
            # a tick on the speed bar marks the speed the coming bend can be taken at
            tx = bar.x + int(bar.w * self.bend[1])
            pygame.draw.line(surf, theme.AMBER, (tx, bar.y - 5), (tx, bar.bottom + 4), 2)
        if self.offroad:
            hud.banner(surf, "Off road", (WIDTH // 2, HEIGHT - 150), 18, color=theme.AMBER,
                       alpha=int(170 + 85 * pulse))
        # --- banner
        if self.banner:
            title, sub, col, left_t = self.banner
            a = int(255 * clamp(left_t / 0.4))
            hud.banner(surf, title, (WIDTH // 2, 208), 30, sub=sub, alpha=a)
        self._draw_bend_warning(surf, pulse)
        if self.state == "timeup":
            hud.banner(surf, "Time up", (WIDTH // 2, HEIGHT // 2 - 40), 36, color=theme.RED)
        if self.state == "crashed":
            hud.banner(surf, "Wrecked", (WIDTH // 2, HEIGHT // 2 - 40), 36, color=theme.RED)

    def bend_hint(self):
        """(direction, text, too fast, teaching) for the bend ahead, or None: the speed that holds it,
        wordier on the first bends of a run."""
        if not self.bend or self.state != "drive" or not self.started:
            return None
        d, safe = self.bend
        too_fast = self.speed / MAX_SPEED > safe + 0.04
        kmh = int(safe * KMH / 5) * 5
        teach = self.stage == 1 and self.bends_seen <= 2
        if too_fast:
            text = f"Lift off to {kmh}" if teach else f"Slow to {kmh}"
        else:
            text = f"Hold {kmh}"
        return d, text, too_fast, teach

    def _draw_bend_warning(self, surf, pulse: float) -> None:
        """Chevrons pointing into the bend plus the speed that holds it."""
        hint = self.bend_hint()
        if hint is None:
            return
        d, text, too_fast, teach = hint
        w = 250 if teach and too_fast else 210
        r = pygame.Rect(WIDTH // 2 - w // 2, 282, w, 44)
        hud.tile(surf, r)
        col = theme.AMBER if too_fast else theme.TEXT_DIM
        name = "chevron_right" if d > 0 else "chevron_left"
        a = int(150 + 105 * pulse) if too_fast else 170
        gx = r.centerx + d * (r.w // 2 - 40)
        for k in range(3):
            icons.draw_icon(surf, name, (gx + (k - 1) * 12, r.centery), 20, col, alpha=a)
        draw_vtext(surf, text, (r.centerx - d * 20, r.centery), 14, theme.TEXT if too_fast else theme.TEXT_DIM,
                   anchor="center", weight=1.15)

    def _draw_pointer_hints(self, surf) -> None:
        """Quiet feedback for pointer steering: the brake state and the steering line, no instructions."""
        if self.input.last_device not in ("mouse", "touch") or self.state != "drive":
            return
        if self.ptr_mode == "brake":
            hud.banner(surf, "Braking", (WIDTH // 2, int(HEIGHT * 0.24) + 24), 16)
        if self._ptr_active:
            x = int(clamp(self.ptr_x, 40, WIDTH - 40))
            pygame.draw.line(surf, (255, 255, 255, 120), (x, HEIGHT - 150), (x, HEIGHT - 20), 2)
            icons.draw_icon(surf, "left", (WIDTH // 2 - 220, HEIGHT - 70), 22, theme.TEXT, alpha=130)
            icons.draw_icon(surf, "right", (WIDTH // 2 + 220, HEIGHT - 70), 22, theme.TEXT, alpha=130)



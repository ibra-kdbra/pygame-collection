"""Neon Highway gameplay: outrun the clock through checkpoints, or survive the endless run."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp
from ...gfx import draw, icons, theme
from ...gfx.text import draw_text, draw_vtext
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
LANE_X = (-0.66, 0.0, 0.66)
CAR_HIT_W = 0.26                    # half the combined width of two cars in road units
MAX_HITS = 3
HOT = (255, 90, 120)

SFX = {f"nh_eng{i}": dict(wave="saw", freq=58 + i * 16, duration=0.24, attack=0.03, decay=0.06, sustain=0.8,
                          release=0.09, volume=0.16, lowpass=0.12 + i * 0.03) for i in range(8)}
SFX.update({
    "nh_rumble": dict(wave="noise", freq=260, freq_end=120, duration=0.12, attack=0.004, decay=0.05, sustain=0.5,
                      release=0.04, volume=0.4, lowpass=0.2),
    "nh_skid": dict(wave="noise", freq=2600, freq_end=1700, duration=0.2, attack=0.01, decay=0.08, sustain=0.5,
                    release=0.08, volume=0.13, lowpass=0.5),
    "nh_crash": dict(wave="noise", freq=420, freq_end=50, duration=0.45, attack=0.002, decay=0.2, sustain=0.2,
                     release=0.2, volume=0.55, lowpass=0.3),
    "nh_tick": dict(wave="square", freq=1500, duration=0.05, attack=0.001, decay=0.03, sustain=0.0, release=0.02,
                    volume=0.14, duty=0.4),
})


class Car:
    """One piece of traffic. ``z`` is the absolute position along the stage."""

    __slots__ = ("z", "x", "speed", "kind", "target", "change_t", "passed")

    def __init__(self):
        self.z = self.x = self.speed = 0.0
        self.kind = 0
        self.target = 0.0
        self.change_t = 0.0
        self.passed = False


class NeonHighway(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.endless = mode == "Endless"
        for name, params in SFX.items():
            self.audio.define(name, **params)
        self.audio.warm("win", "powerup", "hit", "whoosh", "bell", "tick", "zap", "nh_rumble", "nh_crash",
                        "nh_eng0", "nh_eng3", "nh_eng7")
        self.r = Renderer()
        self.stage = 1
        self.track = Track(1, random.Random())
        self._next_track = None
        self._prep = None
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
        self.invuln = 0.0
        self.bounce = 0.0
        self.low_tick = 0
        self.eng_t = 0.0
        self.rumble_t = 0.0
        self.skid_t = 0.0
        self.offroad = False
        self.banner = None              # (title, sub, colour, time_left)
        self.pass_combo = 0
        self.combo_t = 0.0
        self._ptr_active = False
        self.ptr_mode = None
        self.ptr_x = WIDTH / 2
        self._scaled = None
        self.cars = [Car() for _ in range(14)]
        self._place_cars()
        self.car_screen = (WIDTH // 2, int(2 * (HORIZON + FOV_DEPTH / PLAYER_Z * CAM_H * HY)) - 36)

    # ------------------------------------------------------------------ traffic
    @property
    def spacing(self) -> float:
        base = 12500 - 900 * (self.stage - 1)
        if self.endless:
            base -= min(5200, self.km * 120)
        return max(4600.0, base)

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
            c.z = (c.z + c.speed * dt) % L
            rel = self._rel(c.z, front)
            # occasional lane change when the target lane is clear
            c.change_t -= dt
            if c.change_t <= 0 and c.target == c.x:
                c.change_t = random.uniform(5, 12)
                lane = random.choice(LANE_X)
                if lane != c.x and all(o is c or abs(o.x - lane) > 0.3 or abs(self._rel(o.z, c.z)) > 1400
                                       for o in self.cars):
                    c.target = lane
            if c.x != c.target:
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

    def _on_pass(self, c: Car) -> None:
        self.passed += 1
        gap = abs(c.x - self.px)
        side = 1 if c.x > self.px else -1
        self.audio.play("whoosh", 0.35, pitch=random.uniform(0.9, 1.2), pan=side * 0.6, cooldown=0.12)
        if gap < 0.5 and self.speed > MAX_SPEED * 0.35:
            self.pass_combo = self.pass_combo + 1 if self.combo_t > 0 else 1
            self.combo_t = 3.0
            bonus = 0.5 if not self.endless else 0.0
            self.time_left += bonus
            txt = "CLOSE PASS" + (f"  +{bonus:.1f}s" if bonus else "")
            if self.pass_combo >= 2:
                txt += f"  x{self.pass_combo}"
            self.floaters.add(self.car_screen[0] + side * 150, self.car_screen[1] - 90, txt, theme.AMBER, 18, 1.0, 50)
            self.audio.play("zap", 0.5, pitch=1.0 + 0.1 * min(self.pass_combo, 6))
            self.particles.sparks(self.car_screen[0] + side * 80, self.car_screen[1] - 20, theme.AMBER, 6,
                                  direction=270 + side * 30, spread=40)

    # ------------------------------------------------------------------ input
    def _controls(self):
        inp = self.input
        ax, _ = inp.axis()
        throttle = inp.held("up") or inp.held("action") or inp.key_held(pygame.K_w)
        brake = inp.held("down") or inp.held("action2")
        target = ax
        if inp.clicked(1):
            self._ptr_active = True
        if not inp.mouse_down(1):
            self._ptr_active = False
        self.ptr_mode = None
        if self._ptr_active:
            mx, my = inp.mouse_pos
            self.ptr_x = mx
            # the pointer picks a lane position and the car steers towards it
            wanted = clamp((mx - WIDTH / 2) / (WIDTH * 0.3), -1.25, 1.25)
            target = clamp((wanted - self.px) * 3.0, -1, 1)
            if my < HEIGHT * 0.24:
                brake = True
                self.ptr_mode = "brake"
            else:
                throttle = True
                self.ptr_mode = "gas"
        return target, throttle, brake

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
        self.px += self.steer * dt * 2.1 * (0.1 + 0.9 * sp if self.speed > 100 else 0.0)
        self.px -= dt * 2 * sp * sp * track.curve[seg] * CENTRIFUGAL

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
        if self.gate_i < len(gates) and front >= gates[self.gate_i] * SEG > prev_front - 1:
            self._checkpoint()
        # --- world interaction
        if self.state == "drive":
            self._collide(front)
        self._update_cars(dt, front)
        self._effects(dt, sp, off)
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
        if final:
            self._prepare_next()
        nxt = track.section_len[self.gate_i] if self.gate_i < len(track.gates) else 900
        # time to drive the next section at a "par" pace; par gets stricter with each stage
        pace = max(1.15, 1.35 - 0.025 * (self.stage - 1))
        bonus = nxt * SEG / MAX_SPEED * pace
        if self.endless:
            title = f"STAGE {self.stage} CLEAR" if final else "CHECKPOINT"
            sub = f"{self.km:.1f} km"
        else:
            self.time_left += bonus
            title = f"STAGE {self.stage} CLEAR" if final else "CHECKPOINT"
            sub = f"+{bonus:.0f} SECONDS"
        self.banner = (title, sub, theme.CYAN if not final else theme.AMBER, 2.0)
        self.audio.play("win", 0.8)
        self.audio.play("bell", 0.6)
        self.flash.trigger((120, 230, 255), 0.25)
        self.floaters.add(WIDTH // 2, 190, sub, theme.WHITE, 22, 1.3, 40)
        self.particles.burst(WIDTH // 2, 260, theme.CYAN, 36, 1.3, colors=[theme.CYAN, theme.WHITE, theme.PINK])

    def _prepare_next(self) -> None:
        """Build the next stage ahead of time; its assets are made a piece per frame."""
        self._next_track = Track(self.stage + 1, random.Random())
        self._prep = self.r.prepare(self._next_track.palette)

    def _next_stage(self) -> None:
        old = self.track.length
        if self._next_track is None:
            self._prepare_next()
        if self._prep is not None:   # finish whatever is left (normally nothing)
            for _ in self._prep:
                pass
        self.r.commit()
        self.stage += 1
        self.track, self._next_track, self._prep = self._next_track, None, None
        self.pos -= old
        for c in self.cars:
            c.z = (c.z - old) % self.track.length
        self.gate_i = 0
        self.banner = (f"STAGE {self.stage}", self.track.palette.name.upper(), theme.PINK, 2.4)
        self.audio.play("powerup", 0.8)
        self.flash.trigger((255, 255, 255), 0.7, decay=6.0)

    def _collide(self, front: float) -> None:
        if self.invuln > 0:
            return
        for c in self.cars:
            rel = self._rel(c.z, front)
            if -230 < rel < 230 and abs(c.x - self.px) < CAR_HIT_W:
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
        self.invuln = 1.3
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
        self.shake.add(0.45 + 0.3 * sp)
        self.hitstop(0.07)
        self.flash.trigger((255, 90, 90), 0.3)
        self.particles.burst(cx, cy - 30, HOT, 26, 1.2, colors=[HOT, theme.AMBER, theme.WHITE])
        self.particles.sparks(cx, cy - 10, theme.AMBER, 16, direction=270, spread=120)
        self.audio.play("nh_crash", 1.0)
        self.audio.play("hit", 0.6)
        self.floaters.add(cx, cy - 170, "CRASH!", HOT, 28, 0.9, 50)
        if self.endless and self.hits >= MAX_HITS:
            self.state = "crashed"
            self.state_t = 0.0
            self.shake.add(0.8)
            self.audio.play("explode", 1.0)
            self.particles.burst(cx, cy - 30, theme.AMBER, 50, 1.8, colors=[HOT, theme.AMBER, theme.WHITE])

    def _time_up(self) -> None:
        self.state = "timeup"
        self.state_t = 0.0
        self.audio.play("lose", 0.8)
        self.flash.trigger((255, 120, 80), 0.3)

    def _finish(self) -> None:
        self.score = round(self.km, 1)
        stats = [("Stage", self.stage), ("Checkpoints", self.checkpoints),
                 ("Top speed", f"{int(self.top_speed / MAX_SPEED * KMH)} km/h"), ("Cars passed", self.passed)]
        self.game_over(self.score, title="Crashed Out" if self.state == "crashed" else "Time Up",
                       subtitle="Three crashes ended the run." if self.state == "crashed" else "The clock beat you.",
                       stats=stats)

    def _effects(self, dt: float, sp: float, off: bool) -> None:
        """Engine note, rumble, skids, dust and the bumpy ride."""
        self.eng_t -= dt
        if self.eng_t <= 0:
            lvl = min(7, int(sp * 8.5)) if self.started else 0
            self.eng_t = 0.12 - 0.05 * sp
            self.audio.play(f"nh_eng{lvl}", 0.35 + 0.65 * sp + (0.0 if self.started else -0.1))
        cx, cy = self.car_screen
        if self.offroad:
            self.rumble_t -= dt
            self.shake.add(0.6 * dt * sp + 0.02)
            if self.rumble_t <= 0:
                self.rumble_t = 0.09
                self.audio.play("nh_rumble", 0.7, pitch=random.uniform(0.9, 1.1))
            if random.random() < 0.6:
                col = random.choice(((120, 96, 150), (90, 70, 120), (160, 120, 170)))
                self.particles.emit(cx + random.choice((-60, 60)), cy - 4, 1, col, speed=(40, 160), angle=(200, 340),
                                    life=(0.3, 0.7), size=(3, 7), end_size=0.1, drag=2.0)
            self.bounce = random.uniform(-3, 3)
        elif self.speed > MAX_SPEED * 0.3 and abs(self.steer) > 0.6 and abs(self.px) > 0.55:
            self.bounce = random.uniform(-1, 1)
        if self.braking and self.speed > MAX_SPEED * 0.4:
            self.skid_t -= dt
            if self.skid_t <= 0:
                self.skid_t = 0.18
                self.audio.play("nh_skid", 0.8)
            self.particles.emit(cx + random.choice((-62, 62)), cy - 2, 1, (200, 200, 220), speed=(10, 60),
                                angle=(180, 360), life=(0.2, 0.4), size=(2, 4), drag=3)

    # ------------------------------------------------------------------ drawing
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
        surf.blit(_scrim(), (0, 0))
        self.draw_fx(surf)
        self._draw_hud(surf)
        self._draw_pointer_hints(surf)
        if not self.started:
            if self.input.last_device in ("mouse", "touch"):
                txt = "Hold the mouse button to drive, move left or right to steer"
            else:
                txt = "Hold Up / W to drive     Left / Right to steer     Down to brake"
            self.draw_prompt(surf, txt, y=HEIGHT // 2 + 60)

    def _draw_hud(self, surf) -> None:
        low = (not self.endless) and self.time_left < 10 and self.started
        pulse = 0.5 + 0.5 * math.sin(self.time * 10)
        # --- top centre: the clock (or distance in endless mode)
        if not self.endless:
            col = theme.mix(theme.TEXT, theme.RED, pulse) if low else theme.TEXT
            size = 60 + (6 * pulse if low else 0)
            draw_vtext(surf, f"{self.time_left:.1f}" if self.time_left < 10 else f"{int(math.ceil(self.time_left))}",
                       (WIDTH // 2, 58), size, col, anchor="center", weight=1.15, glow=theme.RED if low else theme.CYAN,
                       glow_strength=0.7 if low else 0.35, shadow=True)
            draw_vtext(surf, "TIME LEFT", (WIDTH // 2, 112), 12, theme.RED if low else theme.TEXT_DIM, anchor="center")
        else:
            draw_vtext(surf, f"{self.km:.1f} km", (WIDTH // 2, 54), 46, theme.TEXT, anchor="center", weight=1.15,
                       glow=theme.CYAN, glow_strength=0.4, shadow=True)
            draw_vtext(surf, "DISTANCE", (WIDTH // 2, 94), 12, theme.TEXT_DIM, anchor="center")
            for i in range(MAX_HITS):
                icons.draw_icon(surf, "heart" if i >= self.hits else "heart_outline", (WIDTH // 2 - 34 + i * 34, 124), 24,
                                theme.PINK if i >= self.hits else theme.TEXT_FAINT)
        # --- top left: stage and checkpoint progress
        draw_vtext(surf, f"STAGE {self.stage}", (32, 28), 24, theme.TEXT, weight=1.0, glow=theme.PINK, glow_strength=0.4)
        n = len(self.track.gates)
        draw_vtext(surf, f"CHECKPOINT {min(self.gate_i + 1, n)}/{n}", (32, 62), 13, theme.TEXT_DIM)
        bar = pygame.Rect(32, 86, 200, 8)
        draw.round_rect(surf, bar, (*theme.SURFACE, 220), 4, 1, theme.BORDER)
        prev_g = self.track.gates[self.gate_i - 1] if 0 < self.gate_i <= n else 0
        nxt_g = self.track.gates[min(self.gate_i, n - 1)] if self.gate_i < n else self.track.n
        f = clamp(((self.pos + PLAYER_Z) / SEG - prev_g) / max(1, nxt_g - prev_g))
        if f > 0.02:
            draw.round_rect(surf, pygame.Rect(bar.x + 1, bar.y + 1, max(6, int((bar.w - 2) * f)), bar.h - 2), theme.CYAN, 3)
        # --- top right: distance and best
        if not self.endless:
            draw_vtext(surf, f"{self.km:.1f} km", (WIDTH - 32, 28), 30, theme.TEXT, anchor="topright", weight=1.1)
            draw_vtext(surf, "DISTANCE", (WIDTH - 32, 64), 12, theme.TEXT_DIM, anchor="topright")
            self.draw_best(surf, (WIDTH - 32, 84), "topright")
        else:
            self.draw_best(surf, (WIDTH - 32, 28), "topright")
            draw_vtext(surf, f"CARS PASSED {self.passed}", (WIDTH - 32, 56), 13, theme.TEXT_DIM, anchor="topright")
        # --- bottom right: speed
        kmh = int(self.speed / MAX_SPEED * KMH)
        draw.round_rect(surf, pygame.Rect(WIDTH - 262, HEIGHT - 118, 234, 92), (*theme.BG, 120), 16)
        draw_vtext(surf, str(kmh), (WIDTH - 118, HEIGHT - 76), 52, theme.TEXT, anchor="midright", weight=1.15,
                   glow=theme.PINK, glow_strength=0.4, shadow=True)
        draw_vtext(surf, "KM/H", (WIDTH - 32, HEIGHT - 66), 14, theme.TEXT_DIM, anchor="midright")
        sp = self.speed / MAX_SPEED
        for i in range(20):
            on = (i + 1) / 20 <= sp + 0.001
            col = theme.mix(theme.CYAN, theme.PINK, i / 19) if on else (*theme.SURFACE_3,)
            surf.fill(col, (WIDTH - 232 + i * 10, HEIGHT - 40, 8, 10 + (i // 4)))
        if self.offroad:
            draw_vtext(surf, "OFF ROAD", (WIDTH // 2, HEIGHT - 150), 18, theme.AMBER, anchor="center",
                       alpha=int(160 + 95 * pulse))
        # --- banner
        if self.banner:
            title, sub, col, left = self.banner
            a = int(255 * clamp(left / 0.4))
            pill = pygame.Rect(0, 0, 460, 100)
            pill.center = (WIDTH // 2, 208)
            draw.round_rect(surf, pill, (*theme.BG, int(150 * a / 255)), 20)
            draw_vtext(surf, title, (WIDTH // 2, 190), 42, col, anchor="center", weight=1.1, glow=col, glow_strength=0.6,
                       alpha=a, shadow=True)
            draw_vtext(surf, sub, (WIDTH // 2, 232), 16, theme.TEXT, anchor="center", alpha=a)
        if self.state == "timeup":
            draw_vtext(surf, "TIME UP", (WIDTH // 2, HEIGHT // 2 - 40), 64, theme.RED, anchor="center", weight=1.2,
                       glow=theme.RED, glow_strength=0.7, shadow=True)
        if self.state == "crashed":
            draw_vtext(surf, "WRECKED", (WIDTH // 2, HEIGHT // 2 - 40), 64, theme.RED, anchor="center", weight=1.2,
                       glow=theme.RED, glow_strength=0.7, shadow=True)

    def _draw_pointer_hints(self, surf) -> None:
        if self.input.last_device not in ("mouse", "touch") or self.state != "drive":
            return
        a = 70 if self._ptr_active else 40
        band = pygame.Rect(24, 12, WIDTH - 48, int(HEIGHT * 0.24) - 12)
        if self.started:
            draw.round_rect(surf, pygame.Rect(band.x, HEIGHT - 120, band.w, 90), (255, 255, 255, 5), 18, 1, (255, 255, 255, a // 2))
        draw_text(surf, "HOLD HERE TO BRAKE" if self.ptr_mode != "brake" else "BRAKING", (WIDTH - 40, band.bottom - 10),
                  12, theme.TEXT_DIM, anchor="bottomright", alpha=a + 80)
        if self._ptr_active:
            x = int(clamp(self.ptr_x, 40, WIDTH - 40))
            pygame.draw.line(surf, (255, 255, 255, 120), (x, HEIGHT - 150), (x, HEIGHT - 20), 2)
            icons.draw_icon(surf, "left", (WIDTH // 2 - 220, HEIGHT - 70), 22, theme.TEXT, alpha=130)
            icons.draw_icon(surf, "right", (WIDTH // 2 + 220, HEIGHT - 70), 22, theme.TEXT, alpha=130)
        else:
            draw_text(surf, "HOLD TO DRIVE, MOVE SIDEWAYS TO STEER", (WIDTH // 2, HEIGHT - 150), 13, theme.TEXT_DIM,
                      anchor="center", alpha=130)


def _scrim():
    """Soft dark band behind the top HUD so text stays readable over the bright sun."""

    def make():
        s = pygame.Surface((WIDTH, 150), pygame.SRCALPHA)
        for y in range(150):
            s.fill((6, 4, 20, int(120 * (1 - y / 150) ** 1.6)), (0, y, WIDTH, 1))
        return s

    return draw.cached(("nh_scrim",), make)

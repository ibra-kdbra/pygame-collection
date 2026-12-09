"""Rush Hour gameplay: weave through traffic, honk the car ahead out of the way, grab coins."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import approach, clamp, damp, in_out_cubic
from ...gfx import draw, icons, theme
from ...gfx.text import draw_text, draw_vtext, measure, text_width
from ...ui import hud
from ..base import GameScene
from .art import (CX, KINDS, LANE_W, LANES, ROAD_L, ROAD_R, TILE_H, TILE_PAD, TRAFFIC_COLORS, car_rotated,
                  cone_surface, world_tile)

PLAYER_Y = 548
PLAYER_COLOR = theme.AMBER
KMH = 0.36                       # 1 px/s on screen reads as 0.36 km/h
POINTS_PER_PX = 1 / 48.0         # distance converts to score
LANE_SPEED = (262, 222, 184, 146)
COIN_FRAMES = 8
HORN_COOLDOWN = 4.5

# touch / mouse controls live in the side panels so the road stays clear
BTN = {
    "left": pygame.Rect(32, 506, 170, 150),
    "right": pygame.Rect(214, 506, 170, 150),
    "brake": pygame.Rect(896, 506, 170, 150),
    "gas": pygame.Rect(1078, 506, 170, 150),
}
HORN_C = (1072, 332)
HORN_R = 78


def lane_x(lane: int) -> float:
    return ROAD_L + lane * LANE_W + LANE_W / 2


class Car:
    """One piece of traffic. Lane changes run through a tiny state machine: idle, signal, move."""

    __slots__ = ("kind", "color", "w", "h", "lane", "x", "y", "base", "speed", "phase", "timer", "dur", "dir",
                 "from_x", "next_change", "swerve", "min_gap", "scored", "tilt", "honk", "dead")

    def __init__(self, kind, color, lane, y, speed, swerve):
        self.kind = kind
        self.color = color
        self.w, self.h = KINDS[kind]
        self.lane = lane
        self.x = lane_x(lane)
        self.y = y
        self.base = speed
        self.speed = speed
        self.phase = 0
        self.timer = 0.0
        self.dur = 0.0
        self.dir = 0
        self.from_x = self.x
        self.next_change = random.uniform(0.15, 1.1)
        self.swerve = swerve
        self.min_gap = 999.0
        self.scored = False
        self.tilt = 0.0
        self.honk = 0.0
        self.dead = False


class RushHour(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.night = mode == "Night"
        self.state = "idle"             # idle | run | crash
        self.run_time = 0.0
        self.v = 300.0                  # player speed in px/s
        self.road_off = 0.0
        self.p_lane = random.choice((1, 2))
        self.p_x = lane_x(self.p_lane)
        self.p_vx = 0.0
        self.p_angle = 0.0
        self.cars: list[Car] = []
        self.coins: list[list[float]] = []      # [x, y, phase]
        self.spawn_dist = 260.0
        self.coin_dist = 700.0
        self.dist_px = 0.0
        self.bonus = 0.0
        self.coin_count = 0
        self.close_passes = 0
        self.near_misses = 0
        self.top_kmh = 0
        self.chain = 0
        self.chain_t = 0.0
        self.horn_cd = 0.0
        self.horn_flash = 0.0
        self.waves: list[float] = []            # horn sound rings: ages in seconds
        self.honked = False
        self.hint_t = 0.0
        self.pedal_gas = 0.0
        self.pedal_brake = 0.0
        self.btn_down = None
        self.btn_repeat = 0.0
        self.engine_t = 0.0
        self.crash_spin = 0.0
        self.crash_car = None
        self.car_spin = 0.0
        self.crash_vx = 0.0
        self.crash_cx = 0.0
        self.crash_cy = 0.0
        self.smoke_t = 0.0
        self.lines = [[random.uniform(0, WIDTH), random.uniform(0, HEIGHT), random.uniform(0.6, 1.4)] for _ in range(26)]
        self.backdrop_t = 0.0
        self.road_vignette = draw.vignette((WIDTH, HEIGHT), 190 if self.night else 140)
        self.app.audio.warm("horn", "coin", "hit", "explode", "engine", "zap", "pop")
        self._engine_levels = 5

    # ------------------------------------------------------------------ difficulty helpers
    def _pace(self) -> float:
        """0 -> 1 over roughly three minutes; drives speed, density and lane-changers."""
        return clamp(self.run_time / 170.0)

    def _cruise(self) -> float:
        return 340.0 + 330.0 * (1 - math.exp(-self.run_time / 85.0))

    # ------------------------------------------------------------------ input
    def _button_at(self, pos):
        for name, r in BTN.items():
            if r.collidepoint(pos):
                return name
        if math.hypot(pos[0] - HORN_C[0], pos[1] - HORN_C[1]) <= HORN_R + 8:
            return "horn"
        return None

    def _steer(self, direction: int):
        new = int(clamp(self.p_lane + direction, 0, LANES - 1))
        if new != self.p_lane:
            self.p_lane = new
            self.app.audio.play("tick", 0.35, pitch=1.0 + 0.1 * direction, cooldown=0.05)
        return new

    def _read_input(self, dt):
        inp = self.input
        steer = 0
        if inp.nav("left"):
            steer = -1
        elif inp.nav("right"):
            steer = 1
        horn = inp.pressed("action") or inp.pressed("confirm")
        gas = inp.held("up")
        brake = inp.held("down")
        pos = inp.mouse_pos
        if inp.clicked(1):
            hit = self._button_at(pos)
            if hit in ("left", "right"):
                steer = -1 if hit == "left" else 1
                self.btn_down, self.btn_repeat = hit, 0.38
            elif hit == "horn":
                horn = True
            elif hit in ("gas", "brake"):
                self.btn_down = hit
                if hit == "gas":
                    self.pedal_gas = 0.3
                else:
                    self.pedal_brake = 0.3
            elif ROAD_L - 30 <= pos[0] <= ROAD_R + 30:
                lane = int(clamp((pos[0] - ROAD_L) // LANE_W, 0, LANES - 1))
                if lane != self.p_lane:
                    self.p_lane = lane
                    self.app.audio.play("tick", 0.35, cooldown=0.05)
            else:
                steer = -1 if pos[0] < self.p_x else 1
        if self.btn_down:
            if inp.mouse_down(1):
                if self.btn_down in ("left", "right"):
                    self.btn_repeat -= dt
                    if self.btn_repeat <= 0:
                        self.btn_repeat = 0.2
                        steer = -1 if self.btn_down == "left" else 1
                elif self.btn_down == "gas":
                    self.pedal_gas = max(self.pedal_gas, 0.05)
                else:
                    self.pedal_brake = max(self.pedal_brake, 0.05)
            else:
                self.btn_down = None
        if steer:
            self._steer(steer)
        self.pedal_gas = max(0.0, self.pedal_gas - dt)
        self.pedal_brake = max(0.0, self.pedal_brake - dt)
        return horn, gas or self.pedal_gas > 0, brake or self.pedal_brake > 0

    # ------------------------------------------------------------------ spawning
    def _lane_free(self, lane, y, h, ignore=None, margin=40.0, player_gap=0.0):
        lx = lane_x(lane)
        for o in self.cars:
            if o is ignore:
                continue
            if (o.lane == lane or abs(o.x - lx) < 50) and abs(o.y - y) < (o.h + h) / 2 + margin:
                return False
        near_player = player_gap and abs(self.p_x - lx) < 56 and abs(PLAYER_Y - y) < (100 + h) / 2 + player_gap
        return not near_player

    def _spawn_traffic(self):
        pace = self._pace()
        kinds, weights = ["sedan", "hatch"], [4.0, 3.0]
        if self.run_time > 14:
            kinds.append("van")
            weights.append(1.3)
        if self.run_time > 24:
            kinds.append("truck")
            weights.append(1.0)
        kind = random.choices(kinds, weights)[0]
        h = KINDS[kind][1]
        y = -h / 2 - 24
        occupied = {c.lane for c in self.cars if c.y < 340}
        cap = 2 if pace < 0.2 else 3
        lanes = [ln for ln in range(LANES) if self._lane_free(ln, y, h, margin=170 + h * 0.3)
                 and (ln in occupied or len(occupied) < cap)]
        if self.run_time < 12 and len(lanes) > 1 and self.p_lane in lanes:
            lanes.remove(self.p_lane)           # first seconds: do not drop a car straight onto the player
        if not lanes:
            self.spawn_dist = 90.0
            return
        lane = random.choice(lanes)
        speed = LANE_SPEED[lane] * (1 + 0.45 * pace) * random.uniform(0.9, 1.1)
        if kind in ("truck", "van"):
            speed *= 0.82
        swerve = self.run_time > 16 and random.random() < 0.18 + 0.4 * pace
        color = random.choice(TRAFFIC_COLORS)
        self.cars.append(Car(kind, color, lane, y, speed, swerve))

    def _spawn_coins(self):
        free = [ln for ln in range(LANES) if self._lane_free(ln, -120, 300, margin=60)]
        if not free:
            self.coin_dist = 120.0
            return
        lane = random.choice(free)
        n = random.randint(3, 5)
        for i in range(n):
            self.coins.append([lane_x(lane), -30 - i * 58, random.random() * COIN_FRAMES])
        self.coin_dist = random.uniform(900, 1500)

    # ------------------------------------------------------------------ traffic behaviour
    def _lead_of(self, c: Car):
        lead, gap = None, 1e9
        for o in self.cars:
            if o is c or o.y >= c.y or abs(o.x - c.x) > 46:
                continue
            g = c.y - o.y - (c.h + o.h) / 2
            if g < gap:
                gap, lead = g, o
        return lead, gap

    def _update_car(self, c: Car, dt: float):
        c.y += (self.v - c.speed) * dt
        lead, gap = self._lead_of(c)
        target = c.base
        if lead is not None and gap < 120:
            target = min(target, lead.speed * (0.9 if gap < 45 else 1.0))
        c.speed = approach(c.speed, target, 300 * dt)
        c.honk = max(0.0, c.honk - dt)
        if c.phase == 0:
            c.tilt = damp(c.tilt, 0.0, 10, dt)
            c.next_change -= dt
            if c.swerve and c.next_change <= 0 and 0 < c.y < 400 and self.run_time > 16:
                options = [d for d in (-1, 1) if 0 <= c.lane + d < LANES
                           and self._lane_free(c.lane + d, c.y, c.h, c, 70, 240)]
                if options:
                    c.dir = random.choice(options)
                    c.phase, c.timer = 1, 0.85
                else:
                    c.next_change = random.uniform(1.0, 2.5)
        elif c.phase == 1:
            c.timer -= dt
            if c.timer <= 0:
                if self._lane_free(c.lane + c.dir, c.y, c.h, c, 60, 200):
                    self._begin_move(c, 0.7)
                else:
                    c.phase = 0
                    c.next_change = random.uniform(2, 4)
        else:
            c.timer += dt
            k = clamp(c.timer / c.dur)
            c.x = c.from_x + (lane_x(c.lane) - c.from_x) * in_out_cubic(k)
            c.tilt = c.dir * math.sin(k * math.pi) * 9
            if k >= 1:
                c.phase = 0
                c.next_change = random.uniform(3, 6)

    def _begin_move(self, c: Car, dur: float):
        c.phase, c.timer, c.dur = 2, 0.0, dur
        c.from_x = c.x
        c.lane += c.dir

    # ------------------------------------------------------------------ player actions
    def _honk(self):
        self.honked = True
        self.audio.play("horn", 0.85)
        self.horn_flash = 0.35
        self.waves.append(0.0)
        lead, best = None, 1e9
        for o in self.cars:
            if abs(o.x - self.p_x) < 46 and o.y < PLAYER_Y - 60 and PLAYER_Y - o.y < best:
                lead, best = o, PLAYER_Y - o.y
        moved = False
        if lead is not None:
            sides = [d for d in (-1, 1) if 0 <= lead.lane + d < LANES
                     and self._lane_free(lead.lane + d, lead.y, lead.h, lead, 70)]
            if sides:
                lead.dir = random.choice(sides)
                self._begin_move(lead, 0.42)
                lead.honk = 0.6
                lead.swerve = False
                moved = True
                self.unlock("move_it")
                self.floaters.add(lead.x, lead.y - lead.h / 2 - 8, "Move!", theme.AMBER, 16, 0.8)
                self.particles.sparks(lead.x, lead.y + lead.h / 2, theme.AMBER, 8, 90, 80)
        self.horn_cd = HORN_COOLDOWN if moved else 1.0

    def _register_chain(self):
        self.chain += 1
        self.chain_t = 3.2

    @property
    def mult(self) -> int:
        return 1 + min(3, self.chain // 4)

    def _add_bonus(self, pts, x, y, text, color, size=16):
        gain = pts * self.mult
        self.bonus += gain
        self.floaters.add(x, y, f"{text} +{gain}" if text else f"+{gain}", color, size, 0.9, 54)

    # ------------------------------------------------------------------ crash
    def _crash(self, car: Car):
        self.state = "crash"
        cx, cy = (self.p_x + car.x) / 2, (PLAYER_Y + car.y) / 2
        self.crash_cx, self.crash_cy = cx, cy
        self.crash_spin = random.choice((-1, 1)) * random.uniform(380, 560)
        self.crash_car = car
        self.car_spin = -math.copysign(random.uniform(160, 300), self.crash_spin)
        car.swerve = False
        car.phase = 0
        self.crash_vx = (self.p_x - car.x) * 5 + random.uniform(-40, 40)
        self.hitstop(0.1)
        self.shake.add(0.8)
        self.flash.trigger(theme.RED, 0.3)
        self.particles.burst(cx, cy, theme.ORANGE, 22, 1.3, colors=[theme.ORANGE, theme.AMBER, theme.WHITE, theme.RED])
        self.particles.emit(cx, cy, 10, theme.WHITE, speed=(80, 420), life=(0.5, 1.1), size=(2.5, 4.5), gravity=420,
                            drag=1.2, kind="square", spin=(-700, 700), colors=[PLAYER_COLOR, car.color, (50, 54, 70)])
        self.particles.sparks(cx, cy, theme.AMBER, 14, 270, 180, 1.2)
        self.audio.play("explode", 0.9)
        self.audio.play("hit", 0.9)
        km = self.dist_px / 10000
        self.game_over(delay=1.5, title="Game over", subtitle="", stats=[
            ("Distance", f"{km:.2f} km"), ("Top speed", f"{self.top_kmh} km/h"),
            ("Close passes", self.close_passes), ("Coins", self.coin_count)])

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.frozen:
            return
        self.backdrop_t += dt
        self.horn_flash = max(0.0, self.horn_flash - dt)
        for i in range(len(self.waves)):
            self.waves[i] += dt
        self.waves = [a for a in self.waves if a < 0.7]

        if self.state == "crash":
            self._update_crash(dt)
            return

        horn, gas, brake = self._read_input(dt)
        if self.state == "idle":
            self.v = approach(self.v, 300.0, 100 * dt)
            if self.input.any_pressed():
                self.state = "run"
                self.audio.play("engine", 0.5)
        else:
            self.run_time += dt
        running = self.state == "run"

        # speed: gas / brake inside limits, otherwise settle to the cruising pace
        if running:
            cruise = self._cruise()
            vmax, vmin = min(cruise + 280, 1000), max(190.0, cruise - 190)
            if brake:
                self.v -= 560 * dt
            elif gas:
                self.v += 330 * dt
            else:
                self.v = approach(self.v, cruise, 150 * dt)
            self.v = clamp(self.v, vmin, vmax)
            self.top_kmh = max(self.top_kmh, int(self.v * KMH))
            self.dist_px += self.v * dt
            self.engine_t -= dt
            if self.engine_t <= 0:
                self.engine_t = 0.32
                lvl = int((self.v - 190) / 160)
                self.audio.play("engine", 0.1, pitch=1.0 + 0.12 * min(lvl, self._engine_levels))
        self.score = int(self.dist_px * POINTS_PER_PX + self.bonus)
        if self.night and running and self.score >= 1500:
            self.unlock("night_1500")
        self.road_off = (self.road_off + self.v * dt) % TILE_H

        # lateral motion of the player: eased pursuit of the target lane
        tx = lane_x(self.p_lane)
        prev = self.p_x
        self.p_x = approach(self.p_x, tx, 470 * dt)
        if abs(tx - self.p_x) > 1:
            self.p_x += (tx - self.p_x) * min(1.0, dt * 9) * 0.5
        self.p_vx = (self.p_x - prev) / dt if dt > 0 else 0.0
        self.p_angle = damp(self.p_angle, clamp(self.p_vx / 470, -1, 1) * -9, 14, dt)

        if running:
            if horn and self.horn_cd <= 0:
                self._honk()
            elif horn and self.horn_cd > 0:
                self.audio.play("tick", 0.25, pitch=0.6, cooldown=0.2)
            self.horn_cd = max(0.0, self.horn_cd - dt)
            self.chain_t -= dt
            if self.chain_t <= 0:
                self.chain = 0
            self.spawn_dist -= self.v * dt
            if self.spawn_dist <= 0:
                pace = self._pace()
                if self.run_time < 1.2:
                    self.spawn_dist = 200
                else:
                    self._spawn_traffic()
                    if self.spawn_dist <= 0:
                        self.spawn_dist = (560 - 290 * pace) * random.uniform(0.75, 1.3)
            self.coin_dist -= self.v * dt
            if self.coin_dist <= 0:
                self._spawn_coins()

        # traffic & collisions
        for c in self.cars:
            self._update_car(c, dt)
            if not running:
                continue
            dy = c.y - PLAYER_Y
            if abs(dy) < (100 + c.h) / 2 + 6 and not c.scored:
                gap = abs(c.x - self.p_x) - (56 + c.w) / 2
                c.min_gap = min(c.min_gap, gap)
            if abs(c.x - self.p_x) < 25 + c.w * 0.45 and abs(dy) < 46 + c.h * 0.46:
                self._crash(c)
                return
            if dy > (100 + c.h) / 2 + 6 and not c.scored:
                c.scored = True
                self._score_pass(c)
            if c.y > HEIGHT + c.h or c.y < -700:
                c.dead = True
        self.cars = [c for c in self.cars if not c.dead]
        self._update_coins(dt, running)

        # hints
        self.hint_t += dt if running else 0
        # speed lines and horn waves are pure visuals (updated in draw)

    def _score_pass(self, c: Car):
        if c.min_gap >= 999:
            return
        px, py = c.x, PLAYER_Y + 20
        if c.min_gap <= 14:
            self.near_misses += 1
            if self.near_misses >= 5:
                self.unlock("near_five")
            self.close_passes += 1
            self._register_chain()
            self._add_bonus(30, px, py, "Near miss", theme.PINK, 18)
            self.audio.play("zap", 0.7, pitch=1.0 + min(self.chain, 10) * 0.04)
            self.particles.sparks(px, py - 30, theme.PINK, 10, 270, 70)
            self.shake.add(0.08)
        elif c.min_gap <= 46:
            self.close_passes += 1
            self._register_chain()
            self._add_bonus(10, px, py, "Close", theme.CYAN, 15)
            self.audio.play("blip", 0.5, pitch=1.0 + min(self.chain, 10) * 0.05, cooldown=0.04)

    def _update_coins(self, dt, running):
        keep = []
        for co in self.coins:
            co[1] += self.v * dt
            co[2] += dt * 10
            if running and abs(co[0] - self.p_x) < 36 and abs(co[1] - PLAYER_Y) < 58:
                self.coin_count += 1
                self.unlock("first_coin")
                self._register_chain()
                self._add_bonus(5, co[0], co[1] - 24, "", theme.AMBER, 16)
                self.audio.play("coin", 0.55, pitch=1.0 + min(self.chain, 14) * 0.035, cooldown=0.03)
                self.particles.burst(co[0], co[1], theme.AMBER, 8, 0.45, glow=False)
                continue
            if co[1] < HEIGHT + 40:
                keep.append(co)
        self.coins = keep

    def _update_crash(self, dt):
        self.v = damp(self.v, 0.0, 2.6, dt)
        self.road_off = (self.road_off + self.v * dt) % TILE_H
        self.crash_cx += self.crash_vx * dt
        self.crash_vx = damp(self.crash_vx, 0, 2.0, dt)
        self.p_x += self.crash_vx * dt
        self.p_angle += self.crash_spin * dt
        self.crash_spin = damp(self.crash_spin, 0, 2.4, dt)
        self.smoke_t -= dt
        if self.smoke_t <= 0:
            self.smoke_t = 0.04
            self.particles.emit(self.p_x, PLAYER_Y, 1, (110, 114, 130), speed=(10, 50), angle=(240, 300),
                                life=(0.6, 1.2), size=(5, 9), end_size=2.2, drag=1.0)
        for c in self.cars:
            c.y += (self.v - c.speed * 0.2) * dt * (1 if self.v > 30 else 0)
        hit = self.crash_car
        if hit is not None:
            self.car_spin = damp(self.car_spin, 0, 2.2, dt)
            hit.tilt += self.car_spin * dt
            hit.x += -self.crash_vx * 0.6 * dt
        for co in self.coins:
            co[1] += self.v * dt

    # ------------------------------------------------------------------ drawing: world
    def _draw_world(self, surf, ox, oy):
        tile = world_tile(self.night)
        y = int(self.road_off) - TILE_H + oy
        while y > 0:
            y -= TILE_H
        while y < HEIGHT:
            surf.blit(tile, (ox - TILE_PAD, y))
            y += TILE_H
        if self.night:
            for ly in (60, 420):
                yy = (ly + self.road_off) % TILE_H
                for lx in (ROAD_L - 30, ROAD_R + 30):
                    draw.glow(surf, (lx + ox, yy + oy), 120, (255, 206, 120), 0.3)
                    draw.glow(surf, (lx + ox, yy + oy + TILE_H), 120, (255, 206, 120), 0.3)
                    draw.glow(surf, (lx + ox, yy + oy - TILE_H), 120, (255, 206, 120), 0.3)

    def _draw_speed_lines(self, surf, ox, oy, dt):
        k = clamp((self.v - 240) / 640)
        if k < 0.04 or self.reduced_motion:
            return
        base = (150, 170, 210) if self.night else (210, 220, 236)
        road = (22, 24, 34) if self.night else (66, 70, 84)
        col = theme.mix(road, base, 0.12 + 0.34 * k)
        for ln in self.lines:
            ln[1] = (ln[1] + self.v * 1.5 * ln[2] * dt) % (HEIGHT + 200)
            x = ln[0]
            if not (ROAD_L - 40 < x < ROAD_R + 40) and ln[0] % 3 > 1.5:
                continue
            length = 14 + 70 * k * ln[2]
            y = ln[1] - 100
            pygame.draw.line(surf, col, (x + ox, y + oy), (x + ox, y + length + oy), 2)

    def _draw_car(self, surf, c: Car, ox, oy):
        spr = car_rotated(c.kind, c.color, False, c.tilt)
        shake = math.sin(self.time * 60) * 2 * min(1.0, c.honk * 3) if c.honk > 0 else 0
        x, y = c.x + ox + shake, c.y + oy
        surf.blit(spr, spr.get_rect(center=(round(x), round(y))))
        if c.phase == 1 and int(self.time * 5) % 2 == 0:       # indicator blinks on the side it will move to
            for yy in (-c.h / 2 + 6, c.h / 2 - 6):
                bx = x + c.dir * (c.w / 2 - 1)
                draw.glow(surf, (bx, y + yy), 16, (255, 170, 30), 0.7)
                pygame.draw.circle(surf, (255, 190, 60), (bx, y + yy), 3)

    def _draw_player(self, surf, ox, oy):
        spr = car_rotated("sport", PLAYER_COLOR, True, self.p_angle)
        x, y = self.p_x + ox, PLAYER_Y + oy
        surf.blit(spr, spr.get_rect(center=(round(x), round(y))))
        if self.horn_flash > 0:
            a = self.horn_flash / 0.35
            draw.glow(surf, (x, y - 46), 30, theme.AMBER, 0.5 * a)

    def _draw_lights(self, surf, ox, oy, lane_cars):
        """Night only: cones from every car plus a hot glow on tail lights."""
        cone = cone_surface(130, 250, 0.5)
        surf.blit(cone, (self.p_x + ox - cone.get_width() / 2, PLAYER_Y + oy - 40 - cone.get_height()),
                  special_flags=pygame.BLEND_ADD)
        small = cone_surface(92, 150, 0.32)
        for c in lane_cars:
            if -80 < c.y < HEIGHT + 60:
                surf.blit(small, (c.x + ox - small.get_width() / 2, c.y + oy - c.h / 2 - small.get_height() + 12),
                          special_flags=pygame.BLEND_ADD)

    def _draw_taillights(self, surf, ox, oy):
        for c in self.cars:
            for sx in (-1, 1):
                draw.glow(surf, (c.x + ox + sx * (c.w / 2 - 11), c.y + oy + c.h / 2 - 7), 24, (255, 40, 50), 0.6)
        for sx in (-1, 1):
            draw.glow(surf, (self.p_x + ox + sx * 17, PLAYER_Y + oy + 43), 26, (255, 40, 50), 0.65)

    def _draw_horn_waves(self, surf, ox, oy):
        for age in self.waves:
            k = age / 0.7
            r = 26 + 120 * k
            col = theme.mix(theme.AMBER, (70, 74, 90) if not self.night else (20, 22, 32), clamp(k * 1.1))
            cx, cy = self.p_x + ox, PLAYER_Y + oy - 52 - 90 * k
            draw.arc(surf, col, (cx, cy + r * 0.5), r, -math.pi * 0.82, -math.pi * 0.18, 4)
            draw.arc(surf, col, (cx, cy + r * 0.5 + 24), r * 0.7, -math.pi * 0.8, -math.pi * 0.2, 3)

    def draw(self, surf):
        ox, oy = self.shake.offset
        dt = 1 / 60
        self._draw_world(surf, ox, oy)
        sorted_cars = sorted(self.cars, key=lambda c: c.y)
        if self.night and self.state != "crash":
            self._draw_lights(surf, ox, oy, sorted_cars)
        for co in self.coins:
            if -40 < co[1] < HEIGHT + 40:
                frame = int(co[2]) % COIN_FRAMES
                spr = _coin_frame(frame)
                surf.blit(spr, spr.get_rect(center=(round(co[0] + ox), round(co[1] + oy))))
                if self.night:
                    draw.glow(surf, (co[0] + ox, co[1] + oy), 22, theme.AMBER, 0.35)
        self._draw_speed_lines(surf, ox, oy, dt)
        for c in sorted_cars:
            self._draw_car(surf, c, ox, oy)
        self._draw_player(surf, ox, oy)
        if self.night:
            self._draw_taillights(surf, ox, oy)
        self._draw_horn_waves(surf, ox, oy)
        surf.blit(self.road_vignette, (0, 0))
        self.particles.draw(surf, (ox, oy))
        self.floaters.draw(surf, (ox, oy))
        self._draw_hud(surf)
        self.flash.draw(surf)
        if self.state == "idle":
            hints = [("Left / Right", "Change lane"), ("Space", "Horn")]
            kw = hud.keycaps_width(hints)
            hud.tile(surf, pygame.Rect(CX - kw // 2 - 14, HEIGHT - 112, kw + 28, 28), 200)
            hud.keycaps(surf, hints, (CX - kw // 2, HEIGHT - 98))
            self.draw_prompt(surf, "Tap or press any key", y=HEIGHT - 64)

    # ------------------------------------------------------------------ drawing: HUD
    def _draw_hud(self, surf):
        # left column: score, speed, combo
        r = hud.tile(surf, (32, 32, 352, 138))
        draw_vtext(surf, "SCORE", (r.x + 20, r.y + 22), 10, theme.TEXT_FAINT, weight=1.05)
        draw_vtext(surf, f"{self.score:,}", (r.x + 20, r.y + 70), 44, theme.TEXT, anchor="midleft", weight=1.2)
        if self.best is not None:
            draw_text(surf, f"Best  {self.info.fmt(self.best)}", (r.x + 20, r.bottom - 22), 13, theme.TEXT_DIM,
                      anchor="midleft")
        draw_text(surf, "Night" if self.night else "Day", (r.right - 20, r.y + 22), 13, theme.TEXT_DIM,
                  anchor="midright")

        r = hud.tile(surf, (32, 184, 352, 104))
        kmh = int(self.v * KMH)
        draw_vtext(surf, "SPEED", (r.x + 20, r.y + 22), 10, theme.TEXT_FAINT, weight=1.05)
        draw_vtext(surf, f"{kmh}", (r.x + 20, r.y + 58), 30, theme.TEXT, anchor="midleft", weight=1.2)
        draw_vtext(surf, "KM/H", (r.x + 20 + measure(str(kmh), 30, 1.2) + 10, r.y + 64), 10, theme.TEXT_FAINT,
                   anchor="midleft", weight=1.05)
        k = clamp((self.v - 190) / 810)
        # the bar warms from cool to hot with speed, which is a state signal rather than decoration
        hud.bar(surf, (r.x + 20, r.bottom - 24, r.w - 40, 8), k,
                theme.mix(theme.CYAN, theme.RED, clamp((k - 0.35) / 0.65)))

        r = hud.tile(surf, (32, 302, 352, 96))
        active = self.chain > 0
        draw_vtext(surf, "COMBO", (r.x + 20, r.y + 22), 10, theme.TEXT_FAINT, weight=1.05)
        draw_vtext(surf, f"x{self.mult}", (r.x + 20, r.y + 56), 28, theme.TEXT if active else theme.TEXT_FAINT,
                   anchor="midleft", weight=1.2)
        hud.bar(surf, (r.x + 20, r.bottom - 22, r.w - 40, 8), clamp(self.chain_t / 3.2) if active else 0.0,
                theme.ACCENT)
        if active:
            draw_text(surf, f"{self.chain} chain", (r.right - 20, r.y + 22), 13, theme.TEXT_DIM, anchor="midright")

        # right column: distance and coins
        km = self.dist_px / 10000
        r = hud.tile(surf, (896, 32, 352, 100))
        draw_vtext(surf, "DISTANCE", (r.x + 20, r.y + 22), 10, theme.TEXT_FAINT, weight=1.05)
        draw_vtext(surf, f"{km:.2f}", (r.x + 20, r.y + 62), 30, theme.TEXT, anchor="midleft", weight=1.2)
        draw_vtext(surf, "KM", (r.x + 20 + measure(f"{km:.2f}", 30, 1.2) + 10, r.y + 68), 10, theme.TEXT_FAINT,
                   anchor="midleft", weight=1.05)
        r = hud.tile(surf, (896, 146, 352, 70))
        pygame.draw.circle(surf, theme.AMBER, (r.x + 34, r.centery), 11)
        pygame.draw.circle(surf, theme.shade(theme.AMBER, 0.6), (r.x + 34, r.centery), 6)
        draw_vtext(surf, f"{self.coin_count}", (r.x + 62, r.centery), 24, theme.TEXT, anchor="midleft", weight=1.2)
        draw_vtext(surf, "COINS", (r.right - 20, r.centery), 10, theme.TEXT_FAINT, anchor="midright", weight=1.05)

        self._draw_horn_button(surf)
        mx, my = self.input.mouse_pos
        for name, rect in BTN.items():
            self._draw_pedal(surf, name, rect, rect.collidepoint((mx, my)))
        self._draw_hint(surf)

    def _draw_pedal(self, surf, name, rect, hover):
        """Touch pad: a flat tile, one shade lighter while pressed. Small icon and label only."""
        if name == "left":
            held = self.input.held("left")
        elif name == "right":
            held = self.input.held("right")
        elif name == "gas":
            held = self.input.held("up") or self.pedal_gas > 0
        else:
            held = self.input.held("down") or self.pedal_brake > 0
        down = held or (self.btn_down == name)
        r = rect.inflate(-6, -6) if down else rect
        hud.tile(surf, r, 235, theme.SURFACE_3 if down else (theme.mix(theme.SURFACE_2, theme.SURFACE_3, 0.4)
                                                              if hover else theme.SURFACE_2))
        icon = {"left": "left", "right": "right", "gas": "up", "brake": "down"}[name]
        icons.draw_icon(surf, icon, (r.centerx, r.centery - 14), 30, theme.TEXT if down else theme.TEXT_DIM, 2.6)
        label = {"left": "Left", "right": "Right", "gas": "Gas", "brake": "Brake"}[name]
        draw_vtext(surf, label, (r.centerx, r.bottom - 34), 13, theme.TEXT if down else theme.TEXT_DIM,
                   anchor="center", weight=1.15)

    def _draw_horn_button(self, surf):
        cx, cy = HORN_C
        ready = self.horn_cd <= 0
        hover = math.hypot(self.input.mouse_pos[0] - cx, self.input.mouse_pos[1] - cy) <= HORN_R
        pressed = self.horn_flash > 0.15
        r = HORN_R - (5 if pressed else 0)
        draw.circle(surf, (*(theme.SURFACE_3 if pressed else (theme.SURFACE_2 if ready or not hover
                                                              else theme.SURFACE_3)), 235), (cx, cy), r)
        k = 1.0 if ready else clamp(1 - self.horn_cd / HORN_COOLDOWN)
        if not ready and k > 0.01:
            # neutral cooldown sweep; the button is ready again when the ring closes
            draw.arc(surf, theme.TEXT_FAINT, (cx, cy), r - 5, -math.pi / 2, -math.pi / 2 + math.tau * k, 3)
        icons.draw_icon(surf, "volume", (cx, cy - 12), 30, theme.TEXT if (ready or pressed) else theme.TEXT_FAINT, 2.6)
        draw_vtext(surf, "Horn", (cx, cy + 22), 13, theme.TEXT if ready else theme.TEXT_FAINT, anchor="center",
                   weight=1.15)
        if not ready and k < 1:
            draw_text(surf, f"{self.horn_cd:.1f}s", (cx, cy + 44), 13, theme.TEXT_DIM, anchor="center")

    def _draw_hint(self, surf):
        """Teaching tips in plain sentences. Controls live in the How to play panel."""
        text = None
        if self.state == "run":
            if 6 <= self.hint_t < 12:
                text = "Gas scores more, brake is safer"
            elif not self.honked and self.horn_cd <= 0:
                for o in self.cars:
                    if abs(o.x - self.p_x) < 40 and 80 < PLAYER_Y - o.y < 330:
                        text = "Honk to move the car ahead"
                        break
        if text:
            w = text_width(text, 14) + 40
            rect = pygame.Rect(0, 0, min(w, ROAD_R - ROAD_L + 20), 34)
            rect.midtop = (CX, 40)
            hud.tile(surf, rect, 225)
            draw_text(surf, text, rect.center, 14, theme.TEXT, anchor="center")


_COIN_CACHE: dict[int, pygame.Surface] = {}


def _coin_frame(i: int) -> pygame.Surface:
    """Spinning coin: the cached disc squashed horizontally by a cosine."""
    spr = _COIN_CACHE.get(i)
    if spr is None:
        from .art import coin_sprite

        base = coin_sprite(13)
        k = abs(math.cos(i / COIN_FRAMES * math.pi))
        spr = pygame.transform.smoothscale(base, (max(4, int(base.get_width() * (0.25 + 0.75 * k))), base.get_height()))
        _COIN_CACHE[i] = spr
    return spr


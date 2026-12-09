"""Brickstorm gameplay: paddle, balls, bricks, capsules, stage flow."""

from __future__ import annotations

import math
import random

import pygame

from ...core.tween import clamp, damp, out_cubic
from ...gfx import draw, icons, theme
from ...gfx.text import draw_text, draw_vtext
from ...ui import hud
from ..base import GameScene
from . import art
from .levels import LEVELS, get_stage, parse

FIELD = pygame.Rect(250, 36, 780, 648)
GRID_Y = FIELD.y + 66
BW, BH = art.BW, art.BH
PAD_TOP = FIELD.bottom - 56
BALL_R = 8
MAX_ANGLE = math.radians(64)
MIN_DX = 0.12            # a paddle bounce always drifts sideways, so a straight-up loop cannot miss forever
STALL_T = 12.0           # seconds without a break before the paddle steers the ball toward a brick
PAD_W = 120
PAD_WIDE = 190
PAD_SHRUNK = 76
KEY_SPEED = 980.0
START_LIVES = 3
MAX_LIVES = 5
MAX_BALLS = 12
TIMERS = {"wide": 14.0, "shrink": 9.0, "slow": 10.0, "laser": 10.0, "sticky": 14.0}
DROP_WEIGHTS = [("wide", 18), ("multi", 15), ("slow", 14), ("laser", 14), ("sticky", 12), ("life", 3), ("shrink", 9)]
LASER_COOLDOWN = 0.24
CAPSULE_W, CAPSULE_H = 56, 26


class Ball:
    __slots__ = ("x", "y", "dx", "dy", "stuck", "off", "hold", "trail", "combo", "serve")

    def __init__(self, x, y):
        self.x, self.y = float(x), float(y)
        self.dx, self.dy = 0.0, -1.0
        self.stuck = False
        self.off = 0.0
        self.hold = 0.0
        self.trail: list[tuple[float, float]] = []
        self.combo = 0
        self.serve = False


class Brick:
    __slots__ = ("col", "row", "kind", "hp", "maxhp", "color", "flash", "x0", "y", "delay", "alive")

    def __init__(self, col, row, kind, hp, color):
        self.col, self.row, self.kind = col, row, kind
        self.hp = self.maxhp = hp
        self.color = color
        self.flash = 0.0
        self.x0 = FIELD.x + col * BW
        self.y = GRID_Y + row * BH
        self.delay = 0.0
        self.alive = True


class Brickstorm(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.endless = mode == "Endless"
        self.seed = random.randrange(1, 9999)
        self.lives = START_LIVES
        self.stage = 1
        self.highest = 1
        if not self.endless:
            try:
                self.highest = max(1, min(len(LEVELS), int(self.data.get("highest", 1))))
            except (TypeError, ValueError):
                self.highest = 1
            self.stage = self.highest
        self.px = float(FIELD.centerx)
        self.pad_vx = 0.0
        self.pad_w = float(PAD_W)
        self.pad_mode = "key"
        self.bricks: list[Brick] = []
        self.by_row: dict[int, list[Brick]] = {}
        self.slides: dict[int, tuple[float, float, float]] = {}
        self.row_off: dict[int, float] = {}
        self.balls: list[Ball] = []
        self.caps: list[list] = []
        self.bolts: list[list] = []
        self.pending: list[list] = []       # chained explosions: [timer, brick, mult]
        self.timers = {k: 0.0 for k in TIMERS}
        self.speed = 460.0
        self.base_speed = 460.0
        self.fire_cd = 0.0
        self.since_drop = 0
        self.state = "serve"
        self.launched_once = False
        self.stage_t = 0.0
        self.stage_time = 0.0
        self.since_break = 0.0
        self.total_bricks = 0
        self.stage_combo = 0
        self.best_combo = 0
        self.broken = 0
        self.stage_name = ""
        self.banner_t = 0.0
        self.sweep = 0.0
        self.tally: list[tuple[str, int]] = []
        self.tally_t = 0.0
        self.tally_shown = 0
        self.tally_ready = False
        self.life_flash = 0.0
        self.wall_flash: list[list] = []
        self.hint_t = 0.0
        self.ui_hit = False
        self.shown_score = 0.0
        self._tap_t = 0.0
        self._define_sounds()
        self._load_stage(self.stage)

    # ------------------------------------------------------------------ setup
    def _define_sounds(self):
        a = self.audio
        a.define("bk_pad", wave="triangle", freq=190, freq_end=290, duration=0.1, attack=0.001, decay=0.06,
                 sustain=0.1, release=0.03, volume=0.4)
        a.define("bk_brick", wave="square", freq=560, duration=0.07, attack=0.001, decay=0.05, sustain=0.0,
                 release=0.02, volume=0.16, duty=0.5)
        a.define("bk_tough", wave="square", freq=250, freq_end=170, duration=0.09, attack=0.001, decay=0.06,
                 sustain=0.0, release=0.02, volume=0.2, duty=0.3, noise_mix=0.4)
        a.define("bk_metal", wave="bell", freq=1250, duration=0.25, attack=0.001, decay=0.2, sustain=0.0,
                 release=0.05, volume=0.16)
        a.define("bk_wall", wave="sine", freq=260, freq_end=200, duration=0.05, attack=0.001, decay=0.03,
                 sustain=0.0, release=0.02, volume=0.2)
        a.define("bk_laser", wave="saw", freq=1500, freq_end=400, duration=0.11, attack=0.001, decay=0.07,
                 sustain=0.0, release=0.03, volume=0.1)
        a.warm("bk_pad", "bk_brick", "bk_wall", "explode", "powerup", "hurt")

    def _load_stage(self, n: int):
        self.stage = n
        if not self.endless and n > self.highest:
            self.highest = n
        if not self.endless and n >= self.data.get("highest", 1):
            self.data["highest"] = n
            self.save()
        if self.endless and n >= 8:
            self.unlock("endless_8")
        spec = get_stage(n, self.endless, self.seed)
        # Level names are stored in title case; the interface shows sentence case.
        name = spec["name"]
        self.stage_name = name[:1] + name[1:].lower()
        self.bricks = []
        self.by_row = {}
        for col, row, kind, hp, color in parse(spec["rows"]):
            b = Brick(col, row, kind, hp, color)
            b.delay = 0.04 * row + 0.012 * col
            self.bricks.append(b)
            self.by_row.setdefault(row, []).append(b)
        self.slides = {}
        for row, direction in spec.get("slide", {}).items():
            row_bricks = self.by_row.get(row)
            if not row_bricks:
                continue
            left = min(b.x0 for b in row_bricks) - FIELD.x
            right = FIELD.right - (max(b.x0 for b in row_bricks) + BW)
            amp = min(78.0, left - 2, right - 2)
            if amp >= 10:
                self.slides[row] = (amp, 1.15 + 0.01 * min(n, 20), 0.0 if direction > 0 else math.pi)
        self.row_off = dict.fromkeys(self.by_row, 0.0)
        self.total_bricks = sum(1 for b in self.bricks if b.kind != "m")
        self.stage_t = 0.0
        self.stage_time = 0.0
        self.since_break = 0.0
        self.stage_combo = 0
        self.banner_t = 2.2
        self.caps.clear()
        self.bolts.clear()
        self.pending.clear()
        self.state = "serve"
        self._tap_t = 0.0
        self.base_speed = min(600.0, 430.0 + 8.0 * min(n, 26)) if not self.endless else min(620.0, 430.0 + 9.0 * n)
        self._new_serve()
        self.hint_t = 0.0

    def _new_serve(self):
        self.timers = {k: 0.0 for k in TIMERS}
        self.speed = self.base_speed
        b = Ball(self.px, PAD_TOP - BALL_R)
        b.stuck = True
        b.serve = True
        self.balls = [b]
        self.state = "serve"

    # ------------------------------------------------------------------ helpers
    @property
    def left(self) -> int:
        return sum(1 for b in self.bricks if b.alive and b.kind != "m")

    @property
    def cur_speed(self) -> float:
        return self.speed * (0.68 if self.timers["slow"] > 0 else 1.0)

    def brick_rect(self, b: Brick) -> pygame.Rect:
        return pygame.Rect(int(b.x0 + self.row_off.get(b.row, 0.0)) + 2, b.y + 2, art.SW, art.SH)

    @staticmethod
    def _dir_for(offset: float, lean: float = 0.0):
        ang = clamp(offset + lean, -1, 1) * MAX_ANGLE
        return math.sin(ang), -math.cos(ang)

    def _take_tap(self) -> bool:
        """A tap stays valid for a few frames so a hitstop freeze cannot swallow it."""
        hit = self._tap_t > 0
        self._tap_t = 0.0
        return hit

    # ------------------------------------------------------------------ paddle
    def _move_paddle(self, dt):
        inp = self.input
        ax = inp.axis()[0]
        old = self.px
        if ax:
            self.pad_mode = "key"
            self.px += ax * KEY_SPEED * dt
        else:
            if inp.last_device in ("mouse", "touch") and (inp.mouse_moved or inp.mouse_down(1)):
                self.pad_mode = "pointer"
            if self.pad_mode == "pointer" and inp.last_device in ("mouse", "touch"):
                tx = inp.mouse_pos[0]
                self.px += (tx - self.px) * min(1.0, dt * 28)
        half = self.pad_w / 2
        self.px = clamp(self.px, FIELD.x + half + 2, FIELD.right - half - 2)
        self.pad_vx = damp(self.pad_vx, (self.px - old) / dt if dt > 0 else 0.0, 18, dt)
        target = PAD_SHRUNK if self.timers["shrink"] > 0 else (PAD_WIDE if self.timers["wide"] > 0 else PAD_W)
        self.pad_w = damp(self.pad_w, target, 14, dt)

    # ------------------------------------------------------------------ main loop
    def update(self, dt):
        super().update(dt)
        self.shown_score += (self.score - self.shown_score) * min(1.0, dt * 10)
        self._tap_t = max(0.0, self._tap_t - dt)
        if self.input.tap():
            self._tap_t = 0.15
        if self.over:
            return
        self.life_flash = max(0.0, self.life_flash - dt * 2.5)
        for w in self.wall_flash:
            w[2] -= dt * 4
        self.wall_flash = [w for w in self.wall_flash if w[2] > 0]
        if self.frozen:
            return
        self.stage_t += dt
        self.banner_t = max(0.0, self.banner_t - dt)
        self.hint_t += dt
        for b in self.bricks:
            if b.flash > 0:
                b.flash = max(0.0, b.flash - dt * 7)
        for row, (amp, sp, ph) in self.slides.items():
            self.row_off[row] = amp * math.sin(self.time * sp + ph)

        if self.state in ("clear", "tally"):
            self._update_clear(dt)
            self._move_paddle(dt)
            return

        self._move_paddle(dt)
        for k in self.timers:
            if self.timers[k] > 0:
                self.timers[k] = max(0.0, self.timers[k] - dt)
        if self.state == "play":
            self.stage_time += dt
            self.since_break += dt

        self.ui_hit = False
        self._stage_picker()
        if self.ui_hit:
            self._tap_t = 0.0
        else:
            self._handle_launch_and_fire(dt)

        self._update_balls(dt)
        self._update_bolts(dt)
        self._update_caps(dt)
        self._update_pending(dt)
        if self.state == "play" and not self.balls:
            self._lose_life()
        elif self.state in ("play", "serve") and self.left == 0 and not self.pending:
            self._begin_clear()

    # ------------------------------------------------------------------ stage picker (campaign, before launch)
    def _picker_rects(self):
        cy = FIELD.y + 26
        return (pygame.Rect(FIELD.centerx - 190, cy - 18, 40, 36), pygame.Rect(FIELD.centerx + 150, cy - 18, 40, 36))

    def _can_pick(self):
        return (not self.endless and self.state == "serve" and not self.launched_once and self.highest > 1
                and self.stage_t > 0.1)

    def _stage_picker(self):
        if not self._can_pick():
            return
        inp = self.input
        step = 0
        if inp.pressed("tab_prev"):
            step = -1
        elif inp.pressed("tab_next"):
            step = 1
        if inp.clicked(1):
            lr, rr = self._picker_rects()
            if lr.collidepoint(inp.mouse_pos):
                step = -1
            elif rr.collidepoint(inp.mouse_pos):
                step = 1
            if step:
                self.ui_hit = True
        if step:
            n = self.stage + step
            if 1 <= n <= self.highest:
                self.audio.play("click", 0.5)
                self._load_stage(n)
                self.banner_t = 1.2

    # ------------------------------------------------------------------ launch / fire / release
    def _handle_launch_and_fire(self, dt):
        inp = self.input
        tap = self._take_tap()
        stuck = [b for b in self.balls if b.stuck]
        if tap and stuck:
            for b in stuck:
                self._release(b)
            if self.state == "serve":
                self.state = "play"
                self.launched_once = True
            return
        # sticky balls let go on their own so touch players are never trapped
        for b in stuck:
            if not b.serve:
                b.hold -= dt
                if b.hold <= 0:
                    self._release(b)
        self.fire_cd -= dt
        if self.timers["laser"] > 0 and self.state == "play":
            want = inp.held("action") or inp.mouse_down(1)
            if want and self.fire_cd <= 0:
                self._fire_laser()

    def _release(self, b: Ball):
        if not b.stuck:
            return
        b.stuck = False
        lean = clamp(self.pad_vx / 1100, -0.4, 0.4)
        if b.serve:
            b.dx, b.dy = self._dir_for(0.0, lean if abs(lean) > 0.05 else random.choice((-0.12, 0.12)))
        else:
            b.dx, b.dy = self._dir_for(b.off / (self.pad_w / 2), lean * 0.5 + (0.06 if abs(b.off) < 4 else 0))
        b.serve = False
        b.y = PAD_TOP - BALL_R - 1
        self.audio.play("bk_pad", 0.8, pitch=1.2)
        self.particles.emit(b.x, b.y + 6, 6, theme.WHITE, speed=(40, 160), angle=(200, 340), life=(0.15, 0.3),
                            size=(1.5, 3), drag=3.0)

    def _fire_laser(self):
        self.fire_cd = LASER_COOLDOWN
        for sx in (-1, 1):
            x = self.px + sx * (self.pad_w / 2 - 11)
            self.bolts.append([x, PAD_TOP - 8])
            self.particles.emit(x, PAD_TOP - 10, 3, (255, 150, 150), speed=(30, 120), angle=(240, 300),
                                life=(0.1, 0.2), size=(1.5, 2.5), drag=3)
        self.audio.play("bk_laser", 0.8, cooldown=0.05)

    # ------------------------------------------------------------------ balls
    def _update_balls(self, dt):
        sp = self.cur_speed
        keep = []
        for b in self.balls:
            if b.stuck:
                b.x = self.px + (b.off if not b.serve else 0.0)
                b.x = clamp(b.x, self.px - self.pad_w / 2 + 4, self.px + self.pad_w / 2 - 4)
                b.y = PAD_TOP - BALL_R
                keep.append(b)
                continue
            dist = sp * dt
            n = max(1, int(dist // 4) + 1)
            h = dt / n
            alive = True
            for _ in range(n):
                b.x += b.dx * sp * h
                b.y += b.dy * sp * h
                if not self._ball_walls(b):
                    alive = False
                    break
                self._ball_paddle(b)
                if b.stuck:
                    break
                self._ball_bricks(b)
            if alive:
                b.trail.append((b.x, b.y))
                if len(b.trail) > 7:
                    b.trail.pop(0)
                keep.append(b)
        self.balls = keep

    def _ball_walls(self, b: Ball) -> bool:
        hit = False
        if b.x < FIELD.x + BALL_R:
            b.x = FIELD.x + BALL_R
            b.dx = abs(b.dx)
            hit = True
        elif b.x > FIELD.right - BALL_R:
            b.x = FIELD.right - BALL_R
            b.dx = -abs(b.dx)
            hit = True
        if b.y < FIELD.y + BALL_R:
            b.y = FIELD.y + BALL_R
            b.dy = abs(b.dy)
            hit = True
        if hit:
            self._keep_angle(b)
            self.audio.play("bk_wall", 0.6, cooldown=0.04)
            self.wall_flash.append([b.x, b.y, 1.0])
            self.particles.emit(b.x, b.y, 3, theme.WHITE, speed=(40, 140), life=(0.12, 0.25), size=(1.5, 2.5),
                                drag=4)
        return b.y < FIELD.bottom + 24

    @staticmethod
    def _keep_angle(b: Ball):
        """Stop near-horizontal rallies that would take forever."""
        if abs(b.dy) < 0.22:
            b.dy = 0.22 if b.dy >= 0 else -0.22
            k = 1 / math.hypot(b.dx, b.dy)
            b.dx *= k
            b.dy *= k

    def _ball_paddle(self, b: Ball):
        if b.dy <= 0:
            return
        half = self.pad_w / 2
        if b.y + BALL_R < PAD_TOP or b.y - BALL_R > PAD_TOP + 14 or abs(b.x - self.px) > half + BALL_R * 0.6:
            return
        off = clamp((b.x - self.px) / half, -1, 1)
        self.best_combo = max(self.best_combo, b.combo)
        b.combo = 0
        b.y = PAD_TOP - BALL_R
        self.speed = min(self.base_speed + 170, self.speed + 4)
        self.audio.play("bk_pad", 0.9, pitch=1.0 + 0.05 * off)
        self.particles.emit(b.x, PAD_TOP, 5, theme.CYAN, speed=(50, 200), angle=(200, 340), life=(0.15, 0.3),
                            size=(1.5, 3), drag=3)
        if self.timers["sticky"] > 0:
            b.stuck = True
            b.off = b.x - self.px
            b.hold = 3.0
            return
        dx, dy = self._dir_for(off, clamp(self.pad_vx / 2600, -0.12, 0.12))
        target = self._stall_target(b) if self.since_break > STALL_T else None
        if target is not None:
            ax, ay = target[0] - b.x, target[1] - b.y
            n = math.hypot(ax, ay) or 1.0
            dx, dy = dx * 0.35 + ax / n * 0.65, dy * 0.35 + ay / n * 0.65
        elif abs(dx) < MIN_DX:
            side = (1 if dx > 0 else -1) if dx else random.choice((-1, 1))
            dx = MIN_DX * side
        dy = min(dy, -0.3)                      # always leave the paddle upwards
        k = 1 / math.hypot(dx, dy)
        b.dx, b.dy = dx * k, dy * k

    def _stall_target(self, b: Ball):
        """Centre of the nearest brick that can still break, or None."""
        best, best_d = None, 0.0
        for br in self.bricks:
            if br.alive and br.kind != "m":
                cx, cy = self.brick_rect(br).center
                d = (cx - b.x) ** 2 + (cy - b.y) ** 2
                if best is None or d < best_d:
                    best, best_d = (cx, cy), d
        return best

    def _ball_bricks(self, b: Ball):
        r0 = int((b.y - BALL_R - GRID_Y) // BH)
        r1 = int((b.y + BALL_R - GRID_Y) // BH)
        best = None
        for row in range(r0, r1 + 1):
            for br in self.by_row.get(row, ()):
                if not br.alive:
                    continue
                rc = self.brick_rect(br)
                nx = clamp(b.x, rc.x, rc.right)
                ny = clamp(b.y, rc.y, rc.bottom)
                d2 = (b.x - nx) ** 2 + (b.y - ny) ** 2
                if d2 < BALL_R * BALL_R and (best is None or d2 < best[0]):
                    best = (d2, br, rc, nx, ny)
        if best is None:
            return
        d2, br, rc, nx, ny = best
        if d2 > 1e-6:
            d = math.sqrt(d2)
            nxn, nyn = (b.x - nx) / d, (b.y - ny) / d
            b.x, b.y = nx + nxn * (BALL_R + 0.1), ny + nyn * (BALL_R + 0.1)
        else:
            # centre inside the brick: push out along the shallowest axis
            pens = [(b.x - rc.x, -1, 0), (rc.right - b.x, 1, 0), (b.y - rc.y, 0, -1), (rc.bottom - b.y, 0, 1)]
            _, nxn, nyn = min(pens)
            b.x += nxn * BALL_R
            b.y += nyn * BALL_R
        dot = b.dx * nxn + b.dy * nyn
        if dot < 0:
            b.dx -= 2 * dot * nxn
            b.dy -= 2 * dot * nyn
        self._keep_angle(b)
        self._hit_brick(br, 1, b)

    # ------------------------------------------------------------------ bricks
    def _hit_brick(self, br: Brick, dmg: int, ball: Ball | None, mult: int | None = None):
        cx, cy = self.brick_rect(br).center
        if br.kind != "m":
            self.since_break = 0.0
        if br.kind == "m":
            br.flash = 0.6
            self.audio.play("bk_metal", 0.7, pitch=1.0 + random.choice((0, 0.12, -0.1)), cooldown=0.05)
            self.particles.emit(cx, cy, 4, (200, 210, 235), speed=(60, 220), life=(0.12, 0.3), size=(1.5, 2.5),
                                kind="spark", drag=4)
            return
        if ball is not None:
            ball.combo += 1
            self.stage_combo = max(self.stage_combo, ball.combo)
            self.best_combo = max(self.best_combo, ball.combo)
            m = 1 + min(4, ball.combo // 4)
        else:
            m = mult or 1
        br.hp -= dmg
        br.flash = 0.8
        self.speed = min(self.base_speed + 170, self.speed + 0.5)
        if br.hp > 0:
            self.score += 5 * m
            self.audio.play("bk_tough", 0.8, pitch=1.0 + 0.04 * br.hp)
            col = art.TOUGH_COLORS.get(br.maxhp, theme.WHITE)
            self._chips(cx, cy, col, 5)
            return
        br.alive = False
        self.broken += 1
        self.unlock("first_crack")
        base = {"n": 10, "t": 25 * br.maxhp, "x": 40}.get(br.kind, 10)
        pts = base * m
        self.score += pts
        col = {"x": art.BOMB, "t": art.TOUGH_COLORS.get(br.maxhp, theme.WHITE)}.get(br.kind) or art.PALETTE[br.color % 8]
        self._chips(cx, cy, col, 12)
        self.floaters.add(cx, cy - 8, f"+{pts}" if m == 1 else f"+{pts} x{m}", theme.WHITE if m == 1 else theme.AMBER,
                          14 if m == 1 else 17, 0.7, 36)
        step = min(12, ball.combo) if ball else 0
        self.audio.play("bk_brick", 0.9, pitch=round(1.0 + 0.05 * step, 2))
        self.shake.add(0.04)
        if br.kind == "x":
            self._detonate(br, m)
        else:
            self._maybe_drop(cx, cy)

    def _chips(self, x, y, color, n):
        self.particles.emit(x, y, n, color, speed=(70, 300), life=(0.4, 0.85), size=(2, 4.5), gravity=900, drag=1.0,
                            kind="square", spin=(-500, 500), colors=[color, theme.shade(color, 1.3), theme.shade(color, 0.7)])
        self.particles.emit(x, y, 3, theme.WHITE, speed=(80, 260), life=(0.12, 0.25), size=(1.5, 2.5), kind="spark",
                            drag=4)

    def _detonate(self, br: Brick, mult: int):
        """Explosive brick: damages its 3x3 neighbourhood after a short delay so chains read clearly."""
        cx, cy = self.brick_rect(br).center
        self.hitstop(0.045)
        self.shake.add(0.3)
        self.shockwave(cx, cy, 0.9)
        self.flash.trigger((255, 190, 120), 0.18)
        self.audio.play("explode", 0.55, pitch=1.2, cooldown=0.04)
        self.particles.emit(cx, cy, 1, theme.AMBER, kind="ring", size=(BW * 1.7,) * 2, end_size=0.15,
                            life=(0.3, 0.3), speed=(0, 0), drag=0)
        self.particles.burst(cx, cy, theme.ORANGE, 14, 0.8, glow=False, colors=[theme.ORANGE, theme.AMBER, theme.RED])
        for other in self.bricks:
            if other.alive and other is not br and other.kind != "m" and abs(other.col - br.col) <= 1 \
                    and abs(other.row - br.row) <= 1 and not any(p[1] is other for p in self.pending):
                self.pending.append([0.09 if other.kind == "x" else 0.03, other, mult])

    def _update_pending(self, dt):
        if not self.pending:
            return
        due = []
        for p in self.pending:
            p[0] -= dt
            if p[0] <= 0:
                due.append(p)
        for p in due:
            self.pending.remove(p)
            if p[1].alive:
                self._hit_brick(p[1], 2, None, p[2])
                if p[1].kind == "x" and not p[1].alive:
                    self.unlock("chain_reaction")

    # ------------------------------------------------------------------ capsules
    def _maybe_drop(self, x, y):
        self.since_drop += 1
        chance = 0.11 + 0.012 * self.since_drop
        if random.random() > chance:
            return
        self.since_drop = 0
        pool = [(k, w) for k, w in DROP_WEIGHTS if not (k == "shrink" and self.stage < 3 and not self.endless)
                and not (k == "life" and self.lives >= MAX_LIVES)]
        if len(self.balls) >= 5:
            pool = [(k, w) for k, w in pool if k != "multi"]
        kinds, weights = zip(*pool, strict=True)
        self.caps.append([x, y, random.choices(kinds, weights)[0], 0.0])
        self.audio.play("blip", 0.3, pitch=0.8)

    def _update_caps(self, dt):
        keep = []
        prect = pygame.Rect(0, 0, int(self.pad_w) + 8, 20)
        prect.midtop = (int(self.px), PAD_TOP - 2)
        for c in self.caps:
            c[1] += 170 * dt
            c[3] += dt
            crect = pygame.Rect(0, 0, CAPSULE_W - 8, CAPSULE_H)
            crect.center = (int(c[0]), int(c[1]))
            if self.state in ("serve", "play") and crect.colliderect(prect):
                self._apply(c[2], c[0], c[1])
            elif c[1] < FIELD.bottom + 30:
                keep.append(c)
        self.caps = keep

    def _apply(self, kind: str, x: float, y: float):
        col, label = art.CAPSULES[kind]
        bad = kind == "shrink"
        self.score += 0 if bad else 50
        self.floaters.add(x, PAD_TOP - 40, label, theme.ORANGE if bad else col, 18, 1.0, 40)
        self.audio.play("hurt" if bad else "powerup", 0.45 if bad else 0.7, pitch=1.0 if bad else 1.1)
        self.particles.emit(x, PAD_TOP - 6, 1, col, kind="ring", size=(60, 60), end_size=0.2, life=(0.3, 0.3),
                            speed=(0, 0), drag=0)
        self.particles.emit(x, PAD_TOP - 6, 14, col, speed=(80, 260), angle=(200, 340), life=(0.25, 0.5),
                            size=(2, 3.5), drag=3)
        if bad:
            self.shake.add(0.2)
        if kind == "wide":
            self.timers["wide"] = TIMERS["wide"]
            self.timers["shrink"] = 0.0
        elif kind == "shrink":
            self.timers["shrink"] = TIMERS["shrink"]
            self.timers["wide"] = 0.0
        elif kind == "multi":
            self._split_balls()
        elif kind == "life":
            self.lives = min(MAX_LIVES, self.lives + 1)
            self.flash.trigger(theme.PINK, 0.15)
        else:
            self.timers[kind] = TIMERS[kind]
            if kind == "laser":
                self.fire_cd = 0.0

    def _split_balls(self):
        fresh = []
        for b in list(self.balls):
            if b.stuck:
                self._release(b)
                if self.state == "serve":
                    self.state = "play"
                    self.launched_once = True
            for side in (-0.42, 0.42):
                if len(self.balls) + len(fresh) >= MAX_BALLS:
                    break
                ang = math.atan2(b.dy, b.dx) + side
                nb = Ball(b.x, b.y)
                nb.dx, nb.dy = math.cos(ang), math.sin(ang)
                if abs(nb.dy) < 0.25:
                    nb.dy = -0.25
                    k = 1 / math.hypot(nb.dx, nb.dy)
                    nb.dx, nb.dy = nb.dx * k, nb.dy * k
                nb.combo = b.combo
                fresh.append(nb)
        self.balls += fresh

    # ------------------------------------------------------------------ lasers
    def _update_bolts(self, dt):
        keep = []
        for bolt in self.bolts:
            bolt[1] -= 980 * dt
            hit = False
            row = int((bolt[1] - GRID_Y) // BH)
            for br in self.by_row.get(row, ()):
                if br.alive and self.brick_rect(br).collidepoint(bolt[0], bolt[1]):
                    hit = True
                    self.particles.emit(bolt[0], bolt[1], 4, (255, 150, 150), speed=(60, 200), life=(0.1, 0.25),
                                        size=(1.5, 2.5), kind="spark", drag=4)
                    self._hit_brick(br, 1, None, 1)
                    break
            if not hit and bolt[1] > FIELD.y:
                keep.append(bolt)
        self.bolts = keep

    # ------------------------------------------------------------------ life / clear flow
    def _lose_life(self):
        self.lives -= 1
        self.life_flash = 1.0
        self.shake.add(0.55)
        self.hitstop(0.08)
        self.flash.trigger(theme.RED, 0.3)
        self.audio.play("hurt", 0.8)
        self.particles.burst(self.px, PAD_TOP + 10, theme.RED, 14, 0.8, glow=False)
        self.floaters.add(self.px, PAD_TOP - 50, "Ball lost", theme.RED, 20, 1.0, 30)
        self.caps.clear()
        self.bolts.clear()
        if self.lives <= 0:
            self.audio.play("lose", 0.7)
            self._finish(False)
            return
        self._new_serve()

    def _finish(self, won: bool):
        mins, secs = divmod(int(self.play_time), 60)
        self.game_over(won=won, title="Storm cleared" if won else None,
                       subtitle="All 20 stages complete" if won else "",
                       stats=[("Stage", self.stage), ("Bricks broken", self.broken), ("Best chain", self.best_combo),
                              ("Time", f"{mins}:{secs:02d}")], delay=1.0)

    def _begin_clear(self):
        self.unlock("wall_down")
        if self.stage >= len(LEVELS) and not self.endless:
            self.unlock("storm_breaker")
        self.state = "clear"
        self.sweep = 0.0
        self.caps.clear()
        self.bolts.clear()
        self.audio.play("clear", 0.8)
        self.audio.play("win", 0.5)
        self.flash.trigger(theme.WHITE, 0.2)
        for b in self.balls:
            self.particles.burst(b.x, b.y, theme.WHITE, 8, 0.6, glow=False)
        self.balls = []
        par = 40 + self.total_bricks * 1.4
        speed_bonus = int(max(0.0, par - self.stage_time) * 6)
        lines = [("Stage clear", 200 + 50 * self.stage), ("Lives left", 250 * max(0, self.lives)),
                 ("Chain bonus", 25 * self.stage_combo), ("Speed bonus", speed_bonus)]
        self.tally = lines
        self.tally_t = 0.0
        self.tally_shown = 0
        self.tally_ready = False

    def _update_clear(self, dt):
        if self.state == "clear":
            prev = self.sweep
            self.sweep += dt / 1.0
            y_prev = FIELD.y + prev * FIELD.h
            y_now = FIELD.y + min(1.0, self.sweep) * FIELD.h
            for b in self.bricks:
                if b.alive and b.kind == "m" and y_prev <= b.y + BH / 2 <= y_now:
                    b.alive = False
                    cx, cy = self.brick_rect(b).center
                    self._chips(cx, cy, art.METAL, 8)
            if self.sweep > 0.0 and random.random() < 0.8:
                x = random.uniform(FIELD.x + 20, FIELD.right - 20)
                self.particles.emit(x, y_now, 2, random.choice(art.PALETTE), speed=(40, 200), angle=(200, 340),
                                    life=(0.3, 0.7), size=(2, 4), gravity=300, drag=1.5)
            if self.sweep >= 1.15:
                self.state = "tally"
                self.tally_t = 0.0
        else:
            self.tally_t += dt
            want = min(len(self.tally), int(self.tally_t / 0.45))
            while self.tally_shown < want:
                label, val = self.tally[self.tally_shown]
                self.tally_shown += 1
                self.score += val
                self.audio.play("score", 0.6, pitch=1.0 + 0.1 * self.tally_shown)
                self.particles.burst(FIELD.centerx + 120, 330 + 34 * self.tally_shown, theme.AMBER, 4, 0.5,
                                     glow=False)
            if self.tally_shown >= len(self.tally):
                self.tally_ready = True
            if self.tally_t > 0.25 and self._take_tap():
                if not self.tally_ready:
                    self.tally_t = len(self.tally) * 0.45 + 0.01
                elif self.stage >= len(LEVELS) and not self.endless:
                    self._finish(True)
                else:
                    self.audio.play("whoosh", 0.4)
                    self._load_stage(self.stage + 1)

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        surf.blit(art.background(self.stage, FIELD, ""), (0, 0))
        ox, oy = self.shake.offset
        surf.set_clip(FIELD)
        self._draw_world(surf, ox, oy)
        surf.set_clip(None)
        self.draw_side_panels(surf, FIELD, stats=[("Stage", self.stage if self.endless else f"{self.stage} / 20"),
                                                  ("Bricks", self.left)])
        self._draw_hud(surf)
        self.draw_fx(surf, (0, 0))
        self._draw_overlays(surf)

    def _draw_world(self, surf, ox, oy):
        for x, y, a in self.wall_flash:
            draw.glow(surf, (x + ox, y + oy), 18, theme.WHITE, 0.35 * a)
        intro = self.stage_t
        for br in self.bricks:
            if not br.alive:
                continue
            t = clamp((intro - br.delay) / 0.4)
            if t <= 0:
                continue
            rc = self.brick_rect(br)
            spr = art.brick(br.kind, br.color, max(1, br.hp) if br.kind == "t" else 1, br.maxhp if br.kind == "t" else 1,
                            br.flash > 0.35, br.row in self.slides)
            dy = -(1 - out_cubic(t)) * 120
            if t < 1:
                spr = spr.copy()
                spr.set_alpha(int(255 * t))
            surf.blit(spr, (rc.x + ox, rc.y + oy + dy))
        # capsules
        for x, y, kind, age in self.caps:
            spr = art.capsule(kind)
            wob = math.sin(age * 6) * 2
            col = art.CAPSULES[kind][0]
            draw.glow(surf, (x + ox, y + oy), 24, col, 0.3)
            surf.blit(spr, (x - CAPSULE_W / 2 + ox, y - CAPSULE_H / 2 + wob + oy))
        # lasers
        for x, y in self.bolts:
            pygame.draw.line(surf, (255, 120, 130), (x + ox, y + oy), (x + ox, y + 18 + oy), 3)
            pygame.draw.line(surf, (255, 240, 240), (x + ox, y + oy), (x + ox, y + 9 + oy), 1)
        # paddle
        if self.state != "tally":
            w = max(40, int(round(self.pad_w / 4)) * 4)
            spr = art.paddle(w, self.timers["laser"] > 0, self.timers["sticky"] > 0, self.timers["shrink"] > 0)
            draw.glow(surf, (self.px + ox, PAD_TOP + 8 + oy), int(w * 0.5), theme.ORANGE if self.timers["shrink"] > 0
                      else theme.CYAN, 0.18)
            surf.blit(spr, (self.px - w / 2 + ox, PAD_TOP - 8 + oy))
        # balls
        hot = self.cur_speed > self.base_speed + 90
        for b in self.balls:
            for i, (tx, ty) in enumerate(b.trail):
                k = (i + 1) / (len(b.trail) + 1)
                d = draw.circle_surface(BALL_R * k * 0.9, (255, 255, 255, int(70 * k)))
                surf.blit(d, (tx + ox - d.get_width() / 2, ty + oy - d.get_height() / 2))
            draw.glow(surf, (b.x + ox, b.y + oy), 20, theme.AMBER if hot else theme.CYAN, 0.4)
            spr = art.ball_sprite(BALL_R, hot)
            surf.blit(spr, (b.x + ox - spr.get_width() / 2, b.y + oy - spr.get_height() / 2))
            if b.stuck and b.serve:
                lean = clamp(self.pad_vx / 1100, -0.4, 0.4)
                dx, dy = self._dir_for(0.0, lean)
                art.dotted_line(surf, (b.x + ox, b.y + oy - 14), (b.x + dx * 110 + ox, b.y + dy * 110 + oy),
                                (255, 255, 255, 160), self.time)
            elif b.stuck:
                ring = clamp(b.hold / 3.0)
                draw.arc(surf, theme.LIME, (b.x + ox, b.y + oy), BALL_R + 6, -math.pi / 2,
                         -math.pi / 2 + math.tau * ring, 2)
        # sweep band
        if self.state == "clear":
            y = FIELD.y + min(1.0, self.sweep) * FIELD.h
            band = draw.vgradient((FIELD.w, 90), (0, 0, 0), (70, 90, 130))
            surf.blit(band, (FIELD.x, y - 90), special_flags=pygame.BLEND_ADD)
            pygame.draw.line(surf, (255, 255, 255), (FIELD.x, y), (FIELD.right, y), 3)

    def _draw_hud(self, surf):
        # stage name and picker
        cy = FIELD.y + 26
        draw_vtext(surf, f"Stage {self.stage}  /  {self.stage_name}", (FIELD.centerx, cy), 14, theme.TEXT_DIM,
                   anchor="center", weight=1.1)
        if self._can_pick():
            lr, rr = self._picker_rects()
            mouse = self.input.mouse_pos
            for rect, name, ok in ((lr, "chevron_left", self.stage > 1), (rr, "chevron_right", self.stage < self.highest)):
                hov = rect.collidepoint(mouse) and self.input.last_device in ("mouse", "touch")
                draw.round_rect(surf, rect, theme.SURFACE_3 if hov else theme.SURFACE_2, theme.RADIUS_S)
                icons.draw_icon(surf, name, rect.center, 20, theme.TEXT if ok else theme.TEXT_FAINT, 2.4)
        # right panel: lives and chain, below the shared score / best / stage / bricks tiles
        first = 4 if self.best is not None else 3
        box = self.side_slot(FIELD, first)
        self.draw_stat_box(surf, box, "Lives")
        n = max(START_LIVES, self.lives)
        for i in range(n):
            x = box.centerx + (i - (n - 1) / 2) * 30
            pop = 1.0 + 0.4 * self.life_flash if i == self.lives else 1.0
            art.heart(surf, (x, box.y + 46), int(22 * pop), i < self.lives)
        best_live = max((b.combo for b in self.balls), default=0)
        m = 1 + min(4, best_live // 4)
        self.draw_stat_box(surf, self.side_slot(FIELD, first + 1), "Chain", f"{best_live}  x{m}",
                           theme.AMBER if m > 1 else theme.TEXT)
        # left panel: active effects
        y = 470
        for key, t in self.timers.items():
            if t <= 0:
                continue
            col = art.CAPSULES[key][0]
            chip = pygame.Rect(0, 0, 180, 36)
            chip.midtop = (FIELD.x // 2, y)
            hud.tile(surf, chip)
            small = pygame.transform.smoothscale(art.capsule(key), (42, 20))
            surf.blit(small, (chip.x + 8, chip.y + 8))
            draw_vtext(surf, art.CAPSULES[key][1], (chip.x + 58, chip.y + 12), 12, theme.TEXT, anchor="midleft",
                       weight=1.1)
            hud.bar(surf, (chip.x + 58, chip.y + 24, 112, 5), clamp(t / TIMERS[key]), col)
            y += 42

    def _draw_overlays(self, surf):
        pointer = self.input.last_device in ("mouse", "touch")
        if self.state == "serve" and self.stage_t > 0.4:
            txt = "Click or tap to launch" if pointer else "Press Space to launch"
            self.draw_prompt(surf, txt, y=FIELD.bottom - 116)
            # one quiet hint row above the prompt while waiting to start
            hints = []
            if self.stage == 1 and not self.launched_once and self.hint_t > 1.0 and not pointer:
                hints.append(("A D", "Move"))
            if self._can_pick() and not pointer:
                hints.append(("Q E", "Choose stage"))
            if hints:
                hud.keycaps(surf, hints, (FIELD.centerx - hud.keycaps_width(hints) // 2, FIELD.bottom - 160))
            elif self.stage == 1 and not self.launched_once and self.hint_t > 1.0:
                draw_text(surf, "Drag to move the paddle", (FIELD.centerx, FIELD.bottom - 160), 13,
                          theme.TEXT_FAINT, anchor="center")
        if self.banner_t > 0 and self.state == "serve":
            a = clamp(self.banner_t / 0.5)
            hud.banner(surf, f"Stage {self.stage}", (FIELD.centerx, 400), 28, sub=self.stage_name, alpha=int(255 * a))
        if self.state == "tally":
            self._draw_tally(surf)

    def _draw_tally(self, surf):
        panel = pygame.Rect(0, 0, 440, 332)
        panel.center = (FIELD.centerx, 360)
        draw.shadow(surf, panel, 18, 30, (0, 8), 150)
        draw.round_rect(surf, panel, (*theme.SURFACE, 245), theme.RADIUS_L)
        draw_vtext(surf, f"Stage {self.stage} clear", (panel.centerx, panel.y + 40), 26, theme.TEXT, anchor="center",
                   weight=1.2)
        y = panel.y + 92
        total = 0
        for i, (label, val) in enumerate(self.tally):
            if i < self.tally_shown:
                shown = val
                total += val
                col = theme.TEXT
            else:
                shown = 0
                col = theme.TEXT_FAINT
            draw_vtext(surf, label, (panel.x + 40, y), 14, theme.TEXT_DIM, anchor="midleft", weight=1.0)
            draw_vtext(surf, f"+{shown:,}", (panel.right - 40, y), 18, col, anchor="midright", weight=1.0)
            y += 34
        pygame.draw.line(surf, theme.LINE, (panel.x + 40, y - 8), (panel.right - 40, y - 8), 1)
        draw_vtext(surf, "Total bonus", (panel.x + 40, y + 22), 14, theme.TEXT_DIM, anchor="midleft", weight=1.0)
        draw_vtext(surf, f"{total:,}", (panel.right - 40, y + 22), 22, theme.AMBER, anchor="midright", weight=1.1)
        if self.tally_ready:
            pointer = self.input.last_device in ("mouse", "touch")
            last = self.stage >= len(LEVELS) and not self.endless
            txt = "Click to finish" if last and pointer else ("Press Space to finish" if last else
                  ("Click to continue" if pointer else "Press Space to continue"))
            a = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(self.time * 4))
            draw_vtext(surf, txt, (panel.centerx, panel.bottom - 30), 14, theme.TEXT, anchor="center", weight=1.05,
                       alpha=int(255 * a))

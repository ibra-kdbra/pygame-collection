"""Spin Cycle gameplay.

A pivot at the centre carries an arm whose length breathes in and out, so its
tip draws a spirograph. Only the tip cuts: lines appear around the arena and
are cut when the tip crosses them. Most start off the path the tip is on, so a
tap (which reverses the spin) is how you steer the tip through them. Holding
one direction builds the spin multiplier and every reversal costs two steps of
it, which is the trade-off at the heart of the game. Bouncing balls end the run
when they touch the tip; the dotted guides show where the tip will be, both ways.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp, out_back
from ...gfx import draw, theme
from ...gfx.text import draw_text
from ...ui import hud
from ..base import GameScene

CX, CY = WIDTH // 2, 360
ARENA = 262
TIP_R = 11
ARM_MIN, ARM_MAX = 60, 238
ACCENT = theme.LIME
LINE_COL = theme.CYAN
GOLD = theme.AMBER
ORBIT_COL = theme.VIOLET
BALL_COL = theme.RED
TAU = math.tau
PITCHES = (1.0, 1.122, 1.26, 1.498, 1.682, 2.0)
STEP = math.pi / 2             # spin needed for each multiplier step (a quarter turn)
CHAIN_BONUS = 3                # most extra points a cut chain can add before the multiplier
GUIDE_TIME = 0.95              # seconds of tip path drawn ahead
ON_PATH_SHARE = 0.2            # share of lines that lie on the tip's current path
REVERSE_COST = 2               # multiplier steps lost on every reversal
HARD_GOAL = 150                # score for the Hard trophy
VALUE = {"std": 1, "gold": 3, "orbit": 2}


class Line:
    """A cuttable line. Gold ones are worth three; orbiting ones drift round the pivot and are worth two."""

    __slots__ = ("x", "y", "phi", "hl", "age", "life", "kind", "r0", "a0", "w", "tilt")

    def __init__(self, r0, a0, tilt, hl, life, kind, w=0.0):
        self.r0, self.a0, self.tilt, self.w = r0, a0, tilt, w
        self.hl = hl
        self.age = 0.0
        self.life = life
        self.kind = kind
        self.x = self.y = self.phi = 0.0
        self.place()

    @property
    def gold(self):
        return self.kind == "gold"

    @property
    def value(self):
        return VALUE[self.kind]

    def place(self):
        """Orbiting lines turn with their angle so they keep facing the pivot the same way."""
        a = self.a0 + self.w * self.age
        self.x, self.y = CX + math.cos(a) * self.r0, CY + math.sin(a) * self.r0
        self.phi = a + self.tilt

    def ends(self, scale=1.0):
        dx, dy = math.cos(self.phi) * self.hl * scale, math.sin(self.phi) * self.hl * scale
        return (self.x - dx, self.y - dy), (self.x + dx, self.y + dy)


class Ball:
    __slots__ = ("x", "y", "vx", "vy", "r", "age")

    def __init__(self, x, y, vx, vy, r):
        self.x, self.y, self.vx, self.vy, self.r = x, y, vx, vy, r
        self.age = 0.0


def _orient(ax, ay, bx, by, cx, cy):
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def _pt_seg_dist(px, py, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    ln = dx * dx + dy * dy
    t = 0.0 if ln == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / ln))
    return math.hypot(px - (ax + dx * t), py - (ay + dy * t))


def seg_hit(p0, p1, a, b, pad):
    """True when segment p0-p1 crosses or comes within ``pad`` of segment a-b."""
    d1 = _orient(*p0, *p1, *a)
    d2 = _orient(*p0, *p1, *b)
    d3 = _orient(*a, *b, *p0)
    d4 = _orient(*a, *b, *p1)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return True
    return (_pt_seg_dist(*p0, a, b) < pad or _pt_seg_dist(*p1, a, b) < pad
            or _pt_seg_dist(*a, p0, p1) < pad or _pt_seg_dist(*b, p0, p1) < pad)




class SpinCycle(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.hard = mode == "Hard"
        self.started = False
        self.dead = False
        self.angle = -math.pi / 2
        self.dir = 1
        self.omega = 0.9
        self.phase = 0.0
        self.turn_acc = 0.0
        self.steps = 0                # quarter-turns since the last reversal: each one is a multiplier step
        self.total_turns = 0.0
        self.best_mult = 1
        self.lines: list[Line] = []
        self.balls: list[Ball] = []
        self.ghosts: list[list] = []   # [x, y, vx, vy, r, time_left, total] incoming balls
        self.cut = 0
        self.chain = 0                 # lines cut in a row; one running out resets it
        self.best_chain = 0
        self.line_no = 0
        self.run_t = 0.0
        self.line_cd = 0.0
        self.ball_cd = 0.0
        self.squash = 0.0
        self.mult_pop = 0.0
        self.history: list[tuple[float, float]] = []
        self.hist_cd = 0.0
        self.bg = self._build_bg()
        self.tip = self.prev_tip = (CX, CY - ARM_MIN)
        for _ in range(3):
            self._spawn_line(initial=True)
        self.app.audio.warm("swap", "coin", "boom", "pickup", "error")

    # ------------------------------------------------------------------ setup
    def _build_bg(self):
        bg = pygame.Surface((WIDTH, HEIGHT))
        bg.blit(draw.vgradient((WIDTH, HEIGHT), theme.mix(theme.BG, ACCENT, 0.05), theme.BG), (0, 0))
        draw.glow(bg, (CX, CY), 320, ACCENT, 0.07)
        disc = pygame.Surface((ARENA * 2 + 8, ARENA * 2 + 8), pygame.SRCALPHA)
        pygame.draw.circle(disc, (10, 14, 22, 170), (ARENA + 4, ARENA + 4), ARENA)
        bg.blit(disc, (CX - ARENA - 4, CY - ARENA - 4))
        for r in (ARM_MIN + 20, 120, 180, ARM_MAX):
            draw.circle(bg, (28, 42, 40), (CX, CY), r, 1)
        for k in range(48):
            a = k * TAU / 48
            r0, r1 = ARENA - (12 if k % 4 == 0 else 6), ARENA
            pygame.draw.line(bg, (60, 90, 80) if k % 4 == 0 else (36, 54, 50),
                             (CX + math.cos(a) * r0, CY + math.sin(a) * r0), (CX + math.cos(a) * r1, CY + math.sin(a) * r1), 2)
        draw.circle(bg, (80, 124, 108), (CX, CY), ARENA + 2, 3)
        return bg

    # ------------------------------------------------------------------ helpers
    @property
    def mult(self):
        return 1 + min(4, self.steps)

    def _difficulty(self):
        return clamp(self.run_t / 140.0)

    def _breathe(self):
        return 1.5 if self.hard else 1.25

    def _spin_speed(self, mult):
        base = (1.75 if self.hard else 1.55) + 0.5 * self._difficulty()
        return base * (1 + 0.1 * (mult - 1))

    @staticmethod
    def _arm_at(phase):
        mid, amp = (ARM_MAX + ARM_MIN) / 2, (ARM_MAX - ARM_MIN) / 2
        return mid + amp * math.sin(phase)

    def _arm_len(self):
        return self._arm_at(self.phase)

    def project(self, direction, seconds=GUIDE_TIME, step=0.075, mult=None):
        """Tip positions over the next moments if the spin runs ``direction``. Same maths as ``update``."""
        angle, omega, phase = self.angle, self.omega, self.phase
        if mult is None:
            mult = self.mult if direction == self.dir else 1 + min(4, max(0, self.steps - REVERSE_COST))
        target = direction * self._spin_speed(mult)
        pts = []
        for _ in range(int(seconds / step)):
            omega = damp(omega, target, 12, step)
            angle += omega * step
            phase += self._breathe() * step
            ln = self._arm_at(phase)
            pts.append((CX + math.cos(angle) * ln, CY + math.sin(angle) * ln))
        return pts

    def _spawn_line(self, initial=False):
        self.line_no += 1
        gold = self.line_no % 6 == 0
        orbit = not gold and self.run_t >= 20 and self.line_no % 3 == 0
        hl = {"std": 28, "gold": 34, "orbit": 28}["gold" if gold else "orbit" if orbit else "std"]
        # Some lines sit on the path the tip is about to draw (hold your spin and cash them at the
        # multiplier), the rest start well off it, so reaching them takes a tap and costs the multiplier.
        fast = self.project(self.dir, 6.0, 0.1, mult=5)
        # the spin speeds up as the multiplier builds, so keep clear of the in-between paths too
        route = fast + self.project(self.dir, 6.0, 0.1) + self.project(self.dir, 6.0, 0.1, mult=3)
        on_path = random.random() < ON_PATH_SHARE and not initial
        best, best_clear = (150.0, 0.0), -1.0
        for _ in range(30):
            if on_path:
                px, py = random.choice(fast[25:58])
                a = math.atan2(py - CY, px - CX)
                r = clamp(math.hypot(px - CX, py - CY), 85, 215)
            else:
                r = random.uniform(85, 215)
                a = random.uniform(0, TAU)
            x, y = CX + math.cos(a) * r, CY + math.sin(a) * r
            if initial and abs(((a - self.angle) + math.pi) % TAU - math.pi) < 0.8:
                continue
            if any(math.hypot(o.x - x, o.y - y) < 100 for o in self.lines):
                continue
            if any(math.hypot(b.x - x, b.y - y) < 70 for b in self.balls):
                continue
            if on_path:
                best = (r, a)
                break
            # off the path: keep the candidate that lies furthest from it, stop at the first that is clear
            clear = min(math.hypot(px - x, py - y) for px, py in route)
            if clear > best_clear:
                best, best_clear = (r, a), clear
            if clear > hl + 16:
                break
        r, a = best
        kind = "gold" if gold else "orbit" if orbit else "std"
        d = self._difficulty()
        life = {"std": 8.0 - 2.0 * d, "gold": 6.5 - 1.0 * d, "orbit": 7.5 - 1.5 * d}[kind]
        if initial:
            life = 10.0
        # mostly facing the pivot so the sweeping tip crosses it, with some slants for variety
        tilt = random.choice((0.0, 0.0, 0.7, -0.7)) + random.uniform(-0.25, 0.25)
        w = random.choice((-1, 1)) * random.uniform(0.35, 0.55) if kind == "orbit" else 0.0
        self.lines.append(Line(r, a, tilt, hl, life, kind, w))

    def _telegraph(self):
        return 1.7 - 0.4 * self._difficulty()

    def _spawn_ball(self):
        tx, ty = self.tip
        for _ in range(10):
            a = random.uniform(0, TAU)
            x, y = CX + math.cos(a) * (ARENA - 30), CY + math.sin(a) * (ARENA - 30)
            if math.hypot(x - tx, y - ty) > 170:       # never appear right next to the tip
                break
        speed = (80 if not self.hard else 105) * (1 + 0.8 * self._difficulty()) * random.uniform(0.9, 1.15)
        toward = a + math.pi + random.uniform(-0.9, 0.9)
        tele = self._telegraph()
        self.ghosts.append([x, y, math.cos(toward) * speed, math.sin(toward) * speed,
                            random.uniform(12, 16), tele, tele])
        self.audio.play("charge", 0.2, cooldown=0.4)

    # ------------------------------------------------------------------ events
    def _flip(self):
        self.dir = -self.dir
        self.squash = 1.0
        x, y = self.tip
        old = self.mult
        self.steps = max(0, self.steps - REVERSE_COST)
        self.turn_acc = 0.0
        if self.mult < old:
            self.floaters.add(x, y - 30, f"Spin x{old} to x{self.mult}", theme.RED, 16, 0.9, 20)
            self.audio.play("error", 0.3)
        self.audio.play("swap", 0.5, pitch=1.0 if self.dir > 0 else 0.84)
        self.particles.emit(x, y, 1, theme.WHITE, speed=(0, 0), life=(0.3, 0.3), size=(16, 16), kind="ring")
        self.particles.sparks(x, y, ACCENT, 8, direction=math.degrees(self.angle) + 90 * self.dir, spread=50, power=0.7)

    def _cut(self, line):
        self.chain += 1
        self.best_chain = max(self.best_chain, self.chain)
        bonus = min(CHAIN_BONUS, (self.chain - 1) // 2)
        gain = self.mult * (line.value + bonus)
        self.score += gain
        self.unlock("first_cut")
        if line.gold:
            self.unlock("gold_line")
        if self.chain >= 8:
            self.unlock("clean_sweep")
        if self.hard and self.score >= HARD_GOAL:
            self.unlock("hard_120")
        self.cut += 1
        col = GOLD if line.gold else ORBIT_COL if line.kind == "orbit" else LINE_COL
        a, b = line.ends()
        for k in range(5):
            t = k / 4
            self.particles.burst(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, col, 3, 0.7,
                                 colors=[col, theme.WHITE])
        self.floaters.add(line.x, line.y - 26, f"+{gain}", GOLD if line.gold or self.mult > 1 else theme.WHITE,
                          26 if line.gold else 20)
        self.audio.play("coin", 0.7, pitch=PITCHES[(self.chain - 1) % 6])
        self.shake.add(0.03)

    def _die(self):
        self.dead = True
        x, y = self.tip
        self.hitstop(0.1)
        self.shake.add(0.6)
        self.flash.trigger(theme.RED, 0.3)
        self.particles.burst(x, y, theme.WHITE, 22, 1.2, colors=[theme.WHITE, ACCENT, theme.RED])
        self.audio.play("boom")
        self.audio.play("hurt", 0.5)
        self.game_over(stats=[("Lines cut", self.cut), ("Best spin", f"x{self.best_mult}"),
                              ("Best chain", self.best_chain), ("Time", f"{int(self.run_t)}s")])

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.frozen:
            return
        self.squash = damp(self.squash, 0.0, 9, dt)
        self.mult_pop = damp(self.mult_pop, 0.0, 6, dt)
        if self.dead:
            return
        tapped = self.input.tap() or self.input.pressed("down")
        breathe = self._breathe()
        if not self.started:
            self.angle = (self.angle + self.dir * 0.9 * dt) % TAU
            self.phase += breathe * 0.6 * dt
            for ln in self.lines:
                ln.age = min(ln.age + dt, 1.0)
                ln.place()
            self._update_tip(dt)
            if tapped:
                self.started = True
                self.audio.play("pickup", 0.5)
            return
        if tapped:
            self._flip()
        self.run_t += dt
        target = self.dir * self._spin_speed(self.mult)
        self.omega = damp(self.omega, target, 12, dt)
        self.angle = (self.angle + self.omega * dt) % TAU
        self.phase += breathe * dt
        self.total_turns += abs(self.omega) * dt / TAU
        self.turn_acc += abs(self.omega) * dt
        if self.turn_acc >= STEP:
            self.turn_acc -= STEP
            if self.steps < 4:
                self.steps += 1
                self.best_mult = max(self.best_mult, self.mult)
                if self.mult >= 5:
                    self.unlock("full_spin")
                self.mult_pop = 1.0
                x, y = self.tip
                self.floaters.add(x, y - 30, f"Spin x{self.mult}", ACCENT, 20, 1.0, 30)
                self.audio.play("powerup", 0.35, pitch=0.8 + 0.1 * self.steps)
        self._update_tip(dt)
        self._step_lines(dt)
        self._step_balls(dt)

    def _update_tip(self, dt):
        ln = self._arm_len()
        self.prev_tip = self.tip
        self.tip = (CX + math.cos(self.angle) * ln, CY + math.sin(self.angle) * ln)
        self.hist_cd -= dt
        if self.hist_cd <= 0:
            self.hist_cd = 0.016
            self.history.append(self.tip)
            if len(self.history) > 14:
                self.history.pop(0)

    def _step_lines(self, dt):
        want = 3 + (self.run_t >= 45) + (self.run_t >= 100)
        self.line_cd -= dt
        if len(self.lines) < want and self.line_cd <= 0:
            self.line_cd = 0.9
            self._spawn_line()
        keep = []
        for ln in self.lines:
            ln.age += dt
            ln.place()
            if ln.age > ln.life:
                if self.chain >= 3:
                    self.floaters.add(ln.x, ln.y, "Chain broken", theme.TEXT_DIM, 14, 0.8)
                    self.audio.play("error", 0.25)
                self.chain = 0
                self.particles.burst(ln.x, ln.y, theme.TEXT_FAINT, 6, 0.4)
                continue
            scale = out_back(clamp(ln.age / 0.3))
            # only the tip cuts: test the stretch of path it covered this frame, so it cannot skip through
            if scale > 0.6 and seg_hit(self.prev_tip, self.tip, *ln.ends(scale), 5):
                self._cut(ln)
                continue
            keep.append(ln)
        self.lines = keep

    def _step_balls(self, dt):
        d = self._difficulty()
        first = 9.0 if self.hard else 14.0
        cap = min(7 if self.hard else 5, 1 + int((self.run_t - first) // 16)) if self.run_t > first else 0
        self.ball_cd -= dt
        if len(self.balls) + len(self.ghosts) < cap and self.ball_cd <= 0:
            self.ball_cd = 3.5 - 1.2 * d
            self._spawn_ball()
        for g in self.ghosts[:]:
            g[5] -= dt
            if g[5] <= 0:
                self.ghosts.remove(g)
                self.balls.append(Ball(g[0], g[1], g[2], g[3], g[4]))
        tx, ty = self.tip
        for b in self.balls:
            b.age += dt
            b.x += b.vx * dt
            b.y += b.vy * dt
            dx, dy = b.x - CX, b.y - CY
            dist = math.hypot(dx, dy)
            lim = ARENA - b.r
            if dist > lim:
                nx, ny = dx / dist, dy / dist
                dot = b.vx * nx + b.vy * ny
                if dot > 0:
                    b.vx -= 2 * dot * nx
                    b.vy -= 2 * dot * ny
                b.x, b.y = CX + nx * lim, CY + ny * lim
                self.particles.emit(b.x, b.y, 3, BALL_COL, speed=(30, 90), life=(0.2, 0.3), size=(1.5, 2.5), drag=3)
            # a ball is harmless while it pops in, so it can never appear already touching the tip
            if b.age > 0.3 and math.hypot(b.x - tx, b.y - ty) < TIP_R + b.r - 3:
                self._die()
                return

    # ------------------------------------------------------------------ drawing
    def _draw_line(self, surf, ln, sx, sy):
        scale = out_back(clamp(ln.age / 0.3))
        left = ln.life - ln.age
        if left < 2.2 and int(left * 8) % 2 == 0:
            return
        a, b = ln.ends(scale)
        col = GOLD if ln.gold else ORBIT_COL if ln.kind == "orbit" else LINE_COL
        width = 7 if ln.gold else 6
        mid = (ln.x + sx, ln.y + sy)
        draw.glow(surf, mid, 44 if ln.gold else 36, col, 0.3 + 0.1 * math.sin(self.time * 6))
        a = (a[0] + sx, a[1] + sy)
        b = (b[0] + sx, b[1] + sy)
        draw.line(surf, theme.mix(col, theme.BG, 0.45), a, b, width + 4)
        draw.line(surf, col, a, b, width)
        draw.line(surf, theme.WHITE, a, b, 2)
        if ln.gold:
            # a small star marks the bonus line so it reads without colour
            draw.polygon(surf, theme.WHITE, draw.star_points(mid, 9, 4, 5, rotation=self.time))
        elif ln.kind == "orbit":
            # arrowheads at the ends show a line that moves, and which way
            sgn = 1 if ln.w > 0 else -1
            ux, uy = -math.sin(ln.a0 + ln.w * ln.age) * sgn, math.cos(ln.a0 + ln.w * ln.age) * sgn
            tip = (mid[0] + ux * 17, mid[1] + uy * 17)
            pygame.draw.polygon(surf, theme.WHITE, [tip, (mid[0] + uy * 6, mid[1] - ux * 6),
                                                    (mid[0] - uy * 6, mid[1] + ux * 6)])

    def _draw_ball(self, surf, b, sx, sy):
        x, y = b.x + sx, b.y + sy
        pop = out_back(clamp(b.age / 0.3))
        r = b.r * pop
        draw.glow(surf, (x, y), int(b.r * 2.4), BALL_COL, 0.35)
        # spikes make the ball read as dangerous
        spin = self.time * 3 + b.x * 0.01
        for k in range(8):
            a = spin + k * TAU / 8
            pygame.draw.line(surf, theme.mix(BALL_COL, theme.WHITE, 0.3), (x + math.cos(a) * r * 0.8, y + math.sin(a) * r * 0.8),
                             (x + math.cos(a) * (r + 5), y + math.sin(a) * (r + 5)), 2)
        draw.circle(surf, BALL_COL, (x, y), r)
        draw.circle(surf, theme.mix(BALL_COL, theme.WHITE, 0.6), (x - r * 0.3, y - r * 0.3), r * 0.35)

    def _draw_ghost(self, surf, g, sx, sy):
        """An incoming ball: where it will appear, which way it will travel, and a countdown ring."""
        x, y, vx, vy, r, left, total = g
        k = clamp(left / total)
        blink = 0.5 + 0.5 * math.sin(self.time * 22)
        col = theme.mix(theme.BG, BALL_COL, 0.55 + 0.45 * blink)
        draw.circle(surf, col, (x + sx, y + sy), r + 14 * k, 2)
        draw.circle(surf, theme.mix(theme.BG, BALL_COL, 0.4), (x + sx, y + sy), r * (1 - k) + 2)
        # dashed path up to the first wall, so the player can read where it will cross
        sp = math.hypot(vx, vy)
        ux, uy = vx / sp, vy / sp
        b_ = (x - CX) * ux + (y - CY) * uy
        c_ = (x - CX) ** 2 + (y - CY) ** 2 - (ARENA - r) ** 2
        reach = -b_ + math.sqrt(max(0.0, b_ * b_ - c_))
        for i in range(int(reach // 22)):
            d0 = 14 + i * 22
            pygame.draw.line(surf, col, (x + ux * d0 + sx, y + uy * d0 + sy), (x + ux * (d0 + 10) + sx, y + uy * (d0 + 10) + sy), 2)
        pygame.draw.polygon(surf, col, [(x + ux * (r + 16) + sx, y + uy * (r + 16) + sy),
                                        (x + ux * (r + 6) - uy * 6 + sx, y + uy * (r + 6) + ux * 6 + sy),
                                        (x + ux * (r + 6) + uy * 6 + sx, y + uy * (r + 6) - ux * 6 + sy)])

    def _draw_guides(self, surf, sx, sy):
        """Dotted tip path ahead: bright for the current spin, faint for what a tap would do."""
        if self.started:
            for i, (x, y) in enumerate(self.project(-self.dir)):
                if i % 2 == 0:
                    pygame.draw.circle(surf, theme.mix(theme.BG, theme.TEXT_DIM, 0.45 * (1 - i / 14)), (x + sx, y + sy), 2)
        for i, (x, y) in enumerate(self.project(self.dir)):
            pygame.draw.circle(surf, theme.mix(theme.BG, ACCENT, 0.9 * (1 - i / 14)), (x + sx, y + sy), 3 - (i > 7))

    def draw(self, surf):
        sx, sy = self.shake.offset
        surf.blit(self.bg, (sx, sy))
        for g in self.ghosts:
            self._draw_ghost(surf, g, sx, sy)
        for ln in self.lines:
            self._draw_line(surf, ln, sx, sy)
        if not self.dead:
            self._draw_guides(surf, sx, sy)
        for b in self.balls:
            self._draw_ball(surf, b, sx, sy)
        self._draw_arm(surf, sx, sy)
        self.draw_fx(surf)
        self._draw_hud(surf)

    def _draw_arm(self, surf, sx, sy):
        if self.dead:
            return
        tx, ty = self.tip[0] + sx, self.tip[1] + sy
        for i, (x, y) in enumerate(self.history):
            k = (i + 1) / (len(self.history) + 1)
            draw.circle(surf, theme.mix(theme.BG, ACCENT, k * 0.65), (x + sx, y + sy), TIP_R * k * 0.85)
        pv = (CX + sx, CY + sy)
        # the arm itself is harmless and drawn quietly; the tip is the blade
        draw.line(surf, theme.mix(theme.BG, ACCENT, 0.3), pv, (tx, ty), 4)
        r = TIP_R * (1 + 0.3 * self.squash)
        draw.glow(surf, (tx, ty), 34, ACCENT, 0.5)
        draw.circle(surf, theme.WHITE, (tx, ty), r)
        draw.circle(surf, ACCENT, (tx, ty), r, 3)
        # hub with a notch that rotates with the arm
        draw.circle(surf, theme.SURFACE_2, pv, 20)
        draw.circle(surf, ACCENT, pv, 20, 3)
        a = self.angle
        pygame.draw.line(surf, theme.WHITE, (pv[0] + math.cos(a) * 6, pv[1] + math.sin(a) * 6),
                         (pv[0] + math.cos(a) * 15, pv[1] + math.sin(a) * 15), 3)

    def _draw_hud(self, surf):
        self.draw_score(surf, size=48)
        self.draw_best(surf, (WIDTH - 32, 32))
        col = ACCENT if self.mult > 1 else theme.TEXT
        tile = hud.stat(surf, pygame.Rect(32, 22, 120, 72), "Spin max" if self.mult >= 5 else "Spin", f"x{self.mult}",
                        col, size=24 + 4 * self.mult_pop)
        # progress of the current quarter-turn towards the next multiplier step
        if self.mult < 5 and self.started:
            hud.bar(surf, (tile.x + 14, tile.bottom - 11, tile.w - 28, 4), clamp(self.turn_acc / STEP), color=col)
        if self.chain >= 2:
            hud.stat(surf, pygame.Rect(32, 102, 120, 64), "Chain", self.chain, GOLD if self.chain >= 5 else theme.TEXT,
                     size=22)
        if not self.started:
            box = hud.tile(surf, pygame.Rect(CX - 270, CY + ARENA - 96, 540, 60))
            draw_text(surf, "Only the glowing tip cuts. Tap to reverse and steer it through a line.",
                      (CX, box.y + 19), 14, theme.TEXT, anchor="center")
            draw_text(surf, "Keep spinning one way to build x5. Each reversal costs two steps.",
                      (CX, box.y + 41), 14, theme.TEXT_DIM, anchor="center")
            self.draw_prompt(surf, "Tap or press Space to start", y=HEIGHT - 44)

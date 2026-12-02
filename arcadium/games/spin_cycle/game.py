"""Spin Cycle gameplay.

A pivot at the centre carries an arm whose length breathes in and out, so its
tip draws a spirograph. A tap reverses the spin. Lines appear around the arena
and are cut when the arm sweeps through them. Every full turn in one direction
raises the multiplier; reversing resets it. Bouncing balls end the run when
they touch the tip.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp, out_back
from ...gfx import draw, theme
from ...gfx.text import draw_vtext
from ..base import GameScene

CX, CY = WIDTH // 2, 360
ARENA = 262
TIP_R = 11
ARM_MIN, ARM_MAX = 60, 238
ACCENT = theme.LIME
LINE_COL = theme.CYAN
GOLD = theme.AMBER
BALL_COL = theme.RED
TAU = math.tau
PITCHES = (1.0, 1.122, 1.26, 1.498, 1.682, 2.0)


class Line:
    """A cuttable line segment. Gold ones are worth three."""

    __slots__ = ("x", "y", "phi", "hl", "age", "life", "gold")

    def __init__(self, x, y, phi, hl, life, gold):
        self.x, self.y, self.phi, self.hl = x, y, phi, hl
        self.age = 0.0
        self.life = life
        self.gold = gold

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
        self.turns_dir = 0            # full turns since the last reversal
        self.total_turns = 0.0
        self.best_mult = 1
        self.lines: list[Line] = []
        self.balls: list[Ball] = []
        self.ghosts: list[list] = []   # [x, y, vx, vy, r, time_left] incoming balls
        self.cut = 0
        self.chain = 0
        self.gold_counter = 0
        self.run_t = 0.0
        self.line_cd = 0.0
        self.ball_cd = 0.0
        self.squash = 0.0
        self.mult_pop = 0.0
        self.flipped_once = False
        self.history: list[tuple[float, float]] = []
        self.hist_cd = 0.0
        self.bg = self._build_bg()
        self.tip = (CX, CY - ARM_MIN)
        for _ in range(2):
            self._spawn_line(initial=True)
        self.app.audio.warm("swap", "coin", "boom", "pickup")

    # ------------------------------------------------------------------ setup
    def _build_bg(self):
        bg = pygame.Surface((WIDTH, HEIGHT))
        bg.blit(draw.vgradient((WIDTH, HEIGHT), (14, 26, 24), theme.BG), (0, 0))
        draw.glow(bg, (CX, CY), 440, ACCENT, 0.13)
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
        return 1 + min(4, self.turns_dir)

    def _difficulty(self):
        return clamp(self.run_t / 140.0)

    def _arm_len(self):
        mid, amp = (ARM_MAX + ARM_MIN) / 2, (ARM_MAX - ARM_MIN) / 2
        return mid + amp * math.sin(self.phase)

    def _spawn_line(self, initial=False):
        for _ in range(20):
            r = random.uniform(80, 220)
            a = random.uniform(0, TAU)
            x, y = CX + math.cos(a) * r, CY + math.sin(a) * r
            if initial and abs(((a - self.angle) + math.pi) % TAU - math.pi) < 0.8:
                continue
            if any(math.hypot(o.x - x, o.y - y) < 110 for o in self.lines):
                continue
            if any(math.hypot(b.x - x, b.y - y) < 70 for b in self.balls):
                continue
            break
        self.gold_counter += 1
        gold = self.gold_counter % 6 == 0
        hl = 46 if not gold else 56
        life = (8.0 - 2.5 * self._difficulty()) if not initial else 9.0
        # mostly tangential so the sweeping arm crosses it cleanly, with some variety
        phi = a + math.pi / 2 + random.uniform(-0.5, 0.5)
        self.lines.append(Line(x, y, phi, hl, life, gold))

    def _spawn_ball(self):
        a = random.uniform(0, TAU)
        r = ARENA - 30
        x, y = CX + math.cos(a) * r, CY + math.sin(a) * r
        speed = (95 if not self.hard else 125) * (1 + 0.8 * self._difficulty()) * random.uniform(0.9, 1.15)
        toward = a + math.pi + random.uniform(-0.9, 0.9)
        self.ghosts.append([x, y, math.cos(toward) * speed, math.sin(toward) * speed,
                            random.uniform(12, 16), 1.1])
        self.audio.play("charge", 0.2, cooldown=0.4)

    # ------------------------------------------------------------------ events
    def _flip(self):
        self.dir = -self.dir
        self.flipped_once = True
        self.squash = 1.0
        if self.mult > 1:
            self.floaters.add(CX, CY - ARENA - 18, "SPIN RESET", theme.TEXT_DIM, 16, 0.8, 20)
        self.turns_dir = 0
        self.turn_acc = 0.0
        x, y = self.tip
        self.audio.play("swap", 0.5, pitch=1.0 if self.dir > 0 else 0.84)
        self.particles.emit(x, y, 1, theme.WHITE, speed=(0, 0), life=(0.3, 0.3), size=(16, 16), kind="ring")
        self.particles.sparks(x, y, ACCENT, 8, direction=math.degrees(self.angle) + 90 * self.dir, spread=50, power=0.7)

    def _cut(self, line):
        gain = self.mult * (3 if line.gold else 1)
        self.score += gain
        self.cut += 1
        self.chain += 1
        col = GOLD if line.gold else LINE_COL
        a, b = line.ends()
        for k in range(5):
            t = k / 4
            self.particles.burst(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, col, 5, 0.8,
                                 colors=[col, theme.WHITE])
        self.floaters.add(line.x, line.y - 26, f"+{gain}", GOLD if line.gold or self.mult > 1 else theme.WHITE,
                          26 if line.gold else 20)
        self.audio.play("coin", 0.7, pitch=PITCHES[(self.chain - 1) % 6])
        self.shake.add(0.08)

    def _die(self):
        self.dead = True
        x, y = self.tip
        self.hitstop(0.1)
        self.shake.add(0.8)
        self.flash.trigger(theme.RED, 0.4)
        self.particles.burst(x, y, theme.WHITE, 36, 1.3, colors=[theme.WHITE, ACCENT, theme.RED])
        self.audio.play("boom")
        self.audio.play("hurt", 0.5)
        self.game_over(stats=[("Lines cut", self.cut), ("Best spin", f"x{self.best_mult}"),
                              ("Turns", int(self.total_turns)), ("Time", f"{int(self.run_t)}s")])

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
        breathe = 1.5 if self.hard else 1.25
        if not self.started:
            self.angle = (self.angle + self.dir * 0.9 * dt) % TAU
            self.phase += breathe * 0.6 * dt
            for ln in self.lines:
                ln.age = min(ln.age + dt, 1.0)
            self._update_tip(dt)
            if tapped:
                self.started = True
                self.audio.play("pickup", 0.5)
            return
        if tapped:
            self._flip()
        self.run_t += dt
        base = (1.75 if self.hard else 1.55) + 0.5 * self._difficulty()
        target = self.dir * base * (1 + 0.1 * (self.mult - 1))
        self.omega = damp(self.omega, target, 12, dt)
        self.angle = (self.angle + self.omega * dt) % TAU
        self.phase += breathe * dt
        self.total_turns += abs(self.omega) * dt / TAU
        self.turn_acc += abs(self.omega) * dt
        if self.turn_acc >= TAU:
            self.turn_acc -= TAU
            if self.turns_dir < 4:
                self.turns_dir += 1
                self.best_mult = max(self.best_mult, self.mult)
                self.mult_pop = 1.0
                self.floaters.add(CX, CY - ARENA - 18, f"SPIN x{self.mult}", ACCENT, 22, 1.0, 30)
                self.audio.play("powerup", 0.4)
                self.flash.trigger(ACCENT, 0.08)
        self._update_tip(dt)
        self._step_lines(dt)
        self._step_balls(dt)

    def _update_tip(self, dt):
        ln = self._arm_len()
        self.tip = (CX + math.cos(self.angle) * ln, CY + math.sin(self.angle) * ln)
        self.hist_cd -= dt
        if self.hist_cd <= 0:
            self.hist_cd = 0.016
            self.history.append(self.tip)
            if len(self.history) > 14:
                self.history.pop(0)

    def _step_lines(self, dt):
        want = 2 + min(2, int(self.run_t // 45))
        self.line_cd -= dt
        if len(self.lines) < want and self.line_cd <= 0:
            self.line_cd = 1.0
            self._spawn_line()
        pivot = (CX, CY)
        keep = []
        for ln in self.lines:
            ln.age += dt
            if ln.age > ln.life:
                if self.chain >= 3:
                    self.floaters.add(ln.x, ln.y, "CHAIN BROKEN", theme.TEXT_DIM, 14, 0.8)
                self.chain = 0
                self.particles.burst(ln.x, ln.y, theme.TEXT_FAINT, 6, 0.4)
                continue
            scale = out_back(clamp(ln.age / 0.3))
            if scale > 0.6 and seg_hit(pivot, self.tip, *ln.ends(scale), 4):
                self._cut(ln)
                continue
            keep.append(ln)
        self.lines = keep

    def _step_balls(self, dt):
        d = self._difficulty()
        first = 5.0 if self.hard else 9.0
        cap = min(8 if self.hard else 6, 1 + int((self.run_t - first) // 14)) if self.run_t > first else 0
        self.ball_cd -= dt
        if len(self.balls) + len(self.ghosts) < cap and self.ball_cd <= 0:
            self.ball_cd = 3.0 - 1.2 * d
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
            if math.hypot(b.x - tx, b.y - ty) < TIP_R + b.r - 3:
                self._die()
                return

    # ------------------------------------------------------------------ drawing
    def _draw_line(self, surf, ln, sx, sy):
        scale = out_back(clamp(ln.age / 0.3))
        left = ln.life - ln.age
        if left < 2.2 and int(left * 8) % 2 == 0:
            return
        a, b = ln.ends(scale)
        col = GOLD if ln.gold else LINE_COL
        width = 7 if ln.gold else 6
        mid = (ln.x + sx, ln.y + sy)
        draw.glow(surf, mid, 64 if ln.gold else 52, col, 0.55 + 0.15 * math.sin(self.time * 6))
        a = (a[0] + sx, a[1] + sy)
        b = (b[0] + sx, b[1] + sy)
        draw.line(surf, theme.mix(col, theme.BG, 0.45), a, b, width + 4)
        draw.line(surf, col, a, b, width)
        draw.line(surf, theme.WHITE, a, b, 2)
        if ln.gold:
            # a small star marks the bonus line so it reads without colour
            draw.polygon(surf, theme.WHITE, draw.star_points(mid, 9, 4, 5, rotation=self.time))

    def _draw_ball(self, surf, b, sx, sy):
        x, y = b.x + sx, b.y + sy
        pop = out_back(clamp(b.age / 0.3))
        r = b.r * pop
        draw.glow(surf, (x, y), int(b.r * 3.2), BALL_COL, 0.65)
        # spikes make the ball read as dangerous
        spin = self.time * 3 + b.x * 0.01
        for k in range(8):
            a = spin + k * TAU / 8
            pygame.draw.line(surf, theme.mix(BALL_COL, theme.WHITE, 0.3), (x + math.cos(a) * r * 0.8, y + math.sin(a) * r * 0.8),
                             (x + math.cos(a) * (r + 5), y + math.sin(a) * (r + 5)), 2)
        draw.circle(surf, BALL_COL, (x, y), r)
        draw.circle(surf, theme.mix(BALL_COL, theme.WHITE, 0.6), (x - r * 0.3, y - r * 0.3), r * 0.35)

    def draw(self, surf):
        sx, sy = self.shake.offset
        surf.blit(self.bg, (sx, sy))
        for g in self.ghosts:
            k = clamp(g[5] / 1.1)
            blink = 0.5 + 0.5 * math.sin(self.time * 22)
            col = theme.mix(theme.BG, BALL_COL, 0.55 + 0.45 * blink)
            draw.circle(surf, col, (g[0] + sx, g[1] + sy), g[4] + 14 * k, 2)
            pygame.draw.line(surf, col, (g[0] + sx, g[1] + sy), (g[0] + g[2] * 0.5 + sx, g[1] + g[3] * 0.5 + sy), 2)
        for ln in self.lines:
            self._draw_line(surf, ln, sx, sy)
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
        draw.line(surf, theme.mix(theme.BG, ACCENT, 0.35), pv, (tx, ty), 7)
        draw.line(surf, theme.mix(ACCENT, theme.WHITE, 0.4), pv, (tx, ty), 3)
        r = TIP_R * (1 + 0.3 * self.squash)
        draw.glow(surf, (tx, ty), 56, ACCENT, 0.95)
        draw.circle(surf, theme.WHITE, (tx, ty), r)
        draw.circle(surf, ACCENT, (tx, ty), r, 3)
        # hub with a notch that rotates with the arm
        draw.circle(surf, theme.SURFACE_2, pv, 20)
        draw.circle(surf, ACCENT, pv, 20, 3)
        a = self.angle
        pygame.draw.line(surf, theme.WHITE, (pv[0] + math.cos(a) * 6, pv[1] + math.sin(a) * 6),
                         (pv[0] + math.cos(a) * 15, pv[1] + math.sin(a) * 15), 3)

    def _draw_hud(self, surf):
        self.draw_score(surf, size=48, glow=ACCENT)
        self.draw_best(surf, (WIDTH - 32, 32))
        col = ACCENT if self.mult > 1 else theme.TEXT
        size = 36 + 8 * self.mult_pop
        draw_vtext(surf, f"x{self.mult}", (32, 28), size, col, weight=1.1, glow=col if self.mult > 1 else None,
                   glow_strength=0.5)
        draw_vtext(surf, "SPIN", (34, 28 + 36 + 12 + 8), 12, theme.TEXT_DIM)
        # progress of the current turn towards the next multiplier step
        if self.mult < 5 and self.started:
            k = clamp(self.turn_acc / TAU)
            pygame.draw.rect(surf, theme.SURFACE_3, (32, 102, 84, 6), border_radius=3)
            if k > 0.01:
                pygame.draw.rect(surf, col, (32, 102, int(84 * k), 6), border_radius=3)
        elif self.mult >= 5:
            draw_vtext(surf, "MAX", (32, 100), 12, ACCENT)
        if not self.started or not self.flipped_once:
            a = 0.55 + 0.35 * math.sin(self.time * 4)
            draw_vtext(surf, "TAP TO REVERSE SPIN", (CX, CY + ARENA - 40), 14, theme.mix(theme.BG, theme.TEXT, a),
                       anchor="center")
        if not self.started:
            self.draw_prompt(surf, "Tap or press Space to start", y=HEIGHT - 44)

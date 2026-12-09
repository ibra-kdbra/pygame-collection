"""Ring Drift gameplay.

The rider circles a ring and a tap reverses its direction. The rider's colour
(and shape) is the dot it needs next; collecting it advances the colour cycle.
Grabbing a wrong dot breaks the combo and lights a hazard arc on the spot, so a
mistake makes the ring more crowded; sweeping arcs cost a life.

The run keeps changing: sweepers arrive early, dots start to drift, a fourth
shape joins the cycle, then wide and twin sweepers appear.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp, out_back
from ...gfx import draw, icons, theme
from ...gfx.text import draw_text, draw_vtext
from ...ui import hud
from ..base import GameScene

CX, CY = WIDTH // 2, 392
R = 214
BAND = 11
RIDER_R = 13
DOT_R = 13
HIT = 0.125                      # angular reach for pickups (radians)
COLORS = (theme.CYAN, theme.PINK, theme.AMBER, theme.GREEN)
STAR = 4
STAR_COL = (255, 232, 140)
PITCHES = (1.0, 1.122, 1.26, 1.498, 1.682, 2.0)
TAU = math.tau
DRIFT_AT = 30.0                  # seconds in when dots start to drift
WIDE_AT = 75.0                   # wide sweepers
TWIN_AT = 105.0                  # twin sweepers
RAMP = 240.0                     # seconds over which speeds reach their top value
MAX_MISTAKE_ARCS = 2
HARD_GOAL = 100                  # score for the Hard trophy (mistake arcs make Hard runs shorter than they were)


def adiff(a, b):
    return (a - b + math.pi) % TAU - math.pi


def shape(surf, kind, x, y, r, col):
    """Colour-blind friendly: every colour has its own shape (circle, diamond, triangle, square, star)."""
    if kind == 0:
        draw.circle(surf, col, (x, y), r)
    elif kind == 1:
        draw.polygon(surf, col, [(x, y - r * 1.25), (x + r * 1.05, y), (x, y + r * 1.25), (x - r * 1.05, y)])
    elif kind == 2:
        draw.polygon(surf, col, [(x, y - r * 1.2), (x + r * 1.15, y + r * 0.85), (x - r * 1.15, y + r * 0.85)])
    elif kind == 3:
        h = r * 0.95
        draw.polygon(surf, col, [(x - h, y - h), (x + h, y - h), (x + h, y + h), (x - h, y + h)])
    else:
        draw.polygon(surf, col, draw.star_points((x, y), r * 1.35, r * 0.6, 5))


def pos_on_ring(a, radius=R):
    return CX + math.cos(a) * radius, CY + math.sin(a) * radius


class Dot:
    __slots__ = ("ang", "kind", "age", "life", "drift")

    def __init__(self, ang, kind, life, drift=0.0):
        self.ang = ang
        self.kind = kind
        self.age = 0.0
        self.life = life
        self.drift = drift


class Sweeper:
    """A red arc that travels around the ring. It telegraphs before turning deadly."""

    __slots__ = ("ang", "width", "speed", "age", "tele", "life", "mistake")

    def __init__(self, ang, width, speed, life, tele=1.4, mistake=False):
        self.ang = ang
        self.width = width
        self.speed = speed
        self.age = 0.0
        self.tele = tele
        self.life = life
        self.mistake = mistake      # lit by a wrong pickup rather than by the clock

    @property
    def armed(self):
        return self.tele <= self.age < self.tele + self.life


class RingDrift(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.hard = mode == "Hard"
        self.started = False
        self.dead = False
        self.angle = -math.pi / 2
        self.dir = 1
        self.omega = 0.55
        self.need = 0
        self.ncol = 3                # shapes in the cycle; a fourth joins later
        self.dots: list[Dot] = []
        self.sweepers: list[Sweeper] = []
        self.combo = 0
        self.best_combo = 0
        self.chain = 0.0
        self.lives = self.max_lives = 2 if self.hard else 3
        self.invuln = 0.0
        self.run_t = 0.0
        self.dot_cd = 0.0
        self.sweep_cd = 0.0
        self.collected = 0
        self.wrong = 0
        self.stars = 0
        self.squash = 0.0
        self.mult_pop = 0.0
        self.need_pop = 0.0
        self.history: list[tuple[float, float]] = []
        self.hist_cd = 0.0
        self.bg = self._build_bg()
        for _ in range(3):
            self._spawn_dot(initial=True)
        self.app.audio.warm("swap", "coin", "boom", "error", "hurt")

    # ------------------------------------------------------------------ setup
    def _build_bg(self):
        bg = pygame.Surface((WIDTH, HEIGHT))
        bg.blit(draw.vgradient((WIDTH, HEIGHT), theme.mix(theme.BG, theme.VIOLET, 0.07), theme.BG), (0, 0))
        draw.glow(bg, (CX, CY), 320, theme.VIOLET, 0.08)
        for k in range(3):
            draw.circle(bg, theme.SURFACE, (CX, CY), 70 + k * 50, 1)
        for k in range(72):
            a = k * TAU / 72
            r0, r1 = R + BAND + 8, R + BAND + (16 if k % 6 == 0 else 11)
            pygame.draw.line(bg, theme.SURFACE_3 if k % 6 == 0 else theme.SURFACE_2,
                             pos_on_ring(a, r0), pos_on_ring(a, r1), 2)
        draw.circle(bg, theme.SURFACE_2, (CX, CY), R, BAND * 2)
        draw.circle(bg, theme.BORDER, (CX, CY), R + BAND, 2)
        draw.circle(bg, theme.BORDER, (CX, CY), R - BAND, 2)
        return bg

    # ------------------------------------------------------------------ helpers
    @property
    def mult(self):
        return 1 + min(5, self.combo // 3)

    def _difficulty(self):
        return clamp(self.run_t / RAMP)

    def _speed(self):
        return (1.9 if self.hard else 1.65) + 0.7 * self._difficulty()

    def _fourth_at(self):
        return 40.0 if self.hard else 55.0

    def _free_angle(self, margin=0.5):
        for _ in range(16):
            a = random.uniform(0, TAU)
            if abs(adiff(a, self.angle)) < 0.7:
                continue
            if any(abs(adiff(a, d.ang)) < margin for d in self.dots):
                continue
            if any(abs(adiff(a, s.ang)) < s.width / 2 + 0.3 for s in self.sweepers):
                continue
            return a
        return random.uniform(0, TAU)

    def _spawn_dot(self, initial=False):
        kinds = [d.kind for d in self.dots]
        nxt = (self.need + 1) % self.ncol
        if self.need not in kinds:
            kind = self.need
        elif nxt not in kinds:
            kind = nxt                    # the one after next is always on the ring, so there is a route to plan
        elif not initial and self.run_t > 12 and random.random() < 0.08 and STAR not in kinds:
            kind = STAR
        else:
            # mostly the shapes that are wanted soon, so the ring is not a wall of wrong dots
            kind = random.choices(range(self.ncol), [4 if i == self.need else 3 if i == nxt else 2
                                                      for i in range(self.ncol)])[0]
        life = 11.0 - 3.0 * self._difficulty()
        drift = 0.0
        if kind == STAR and self.run_t > 20:
            drift = random.choice((-1, 1)) * 0.45         # a star on the move is worth the chase
            life = 8.0
        elif self.run_t > DRIFT_AT and random.random() < 0.4:
            drift = random.choice((-1, 1)) * random.uniform(0.15, 0.3)
        dot = Dot(self._free_angle(), kind, life, drift)
        if initial:
            dot.ang = self.angle + 1.0 + len(self.dots) * 1.9
        self.dots.append(dot)

    def _spawn_sweeper(self):
        d = self._difficulty()
        width = random.uniform(0.55, 0.85) + (0.1 if self.hard else 0)
        speed = (0.55 + 0.45 * d + (0.2 if self.hard else 0)) * random.choice((-1, 1))
        life = random.uniform(8, 11)
        a = self.angle + random.choice((-1, 1)) * random.uniform(1.4, 2.6)
        roll = random.random()
        if self.run_t >= TWIN_AT and roll < 0.25:
            # two arcs half a turn apart: the gaps are narrower and move together
            self.sweepers.append(Sweeper(a, width, speed, life))
            self.sweepers.append(Sweeper(a + math.pi, width, speed, life))
        elif self.run_t >= WIDE_AT and roll < 0.5:
            self.sweepers.append(Sweeper(a, random.uniform(1.3, 1.6), speed * 0.6, life))
        else:
            self.sweepers.append(Sweeper(a, width, speed, life))
        self.audio.play("charge", 0.25, cooldown=0.3)

    # ------------------------------------------------------------------ events
    def _flip(self):
        self.dir = -self.dir
        self.squash = 1.0
        x, y = pos_on_ring(self.angle)
        self.audio.play("swap", 0.5, pitch=1.0 if self.dir > 0 else 0.84)
        self.particles.emit(x, y, 1, theme.WHITE, speed=(0, 0), life=(0.3, 0.3), size=(16, 16), kind="ring")
        self.particles.sparks(x, y, COLORS[self.need], 8, direction=math.degrees(self.angle) + 90 * self.dir, spread=50,
                              power=0.7)

    def _chain_time(self):
        return 5.0 - 1.5 * self._difficulty()

    def _collect(self, dot):
        x, y = pos_on_ring(dot.ang)
        if dot.kind == STAR:
            self.stars += 1
            self.combo += 1
            gain = 5 * self.mult
            col = STAR_COL
            self.audio.play("powerup", 0.6)
            self.flash.trigger(STAR_COL, 0.12)
        else:
            self.combo += 1
            gain = self.mult
            col = COLORS[dot.kind]
            self.audio.play("coin", 0.7, pitch=PITCHES[(self.combo - 1) % 6])
            self.need = (self.need + 1) % self.ncol
            self.need_pop = 1.0
        self.collected += 1
        old_mult = self.mult
        self.best_combo = max(self.best_combo, self.combo)
        self.score += gain
        if dot.kind == STAR:
            self.unlock("star_catcher")
        else:
            self.unlock("first_match")
            if dot.kind == 3:
                self.unlock("fourth_shape")
        if self.mult >= 6:
            self.unlock("full_chain")
        if self.hard and self.score >= HARD_GOAL:
            self.unlock("hard_300")
        self.chain = self._chain_time()
        self.particles.burst(x, y, col, 12, 0.9, colors=[col, theme.WHITE])
        self.floaters.add(x * 0.9 + CX * 0.1, y * 0.9 + CY * 0.1, f"+{gain}", theme.WHITE, 22 if dot.kind != STAR else 28)
        self.shake.add(0.03)
        self.mult_pop = 1.0
        if self.mult > old_mult:
            self.floaters.add(CX, CY - 120, f"Multiplier x{self.mult}", theme.AMBER, 22, 1.1, 30)

    def _wrong(self, dot):
        """A wrong shape: the combo breaks and the spot flares into a hazard arc that now patrols the ring."""
        self.wrong += 1
        x, y = pos_on_ring(dot.ang)
        self.floaters.add(x * 0.9 + CX * 0.1, y * 0.9 + CY * 0.1, "Wrong shape", theme.RED, 16, 0.9)
        self.combo = 0
        self.chain = 0.0
        self.audio.play("error", 0.6)
        self.shake.add(0.12)
        self.particles.burst(x, y, theme.RED, 10, 0.7, colors=[theme.RED, theme.TEXT_DIM])
        if sum(s.mistake for s in self.sweepers) < (1 if self.run_t < 40 else MAX_MISTAKE_ARCS):
            self.sweepers.append(Sweeper(dot.ang, 0.55, random.choice((-1, 1)) * 0.4, 4.0, tele=1.3, mistake=True))

    def _hurt(self):
        self.lives -= 1
        x, y = pos_on_ring(self.angle)
        self.shake.add(0.4)
        self.hitstop(0.07)
        self.flash.trigger(theme.RED, 0.3)
        self.particles.burst(x, y, theme.RED, 14, 1.0, colors=[theme.RED, theme.WHITE, COLORS[self.need]])
        self.combo = 0
        self.chain = 0.0
        if self.lives <= 0:
            self.dead = True
            self.hitstop(0.1)
            self.shake.add(0.6)
            self.particles.burst(x, y, theme.WHITE, 22, 1.2, colors=[theme.WHITE, COLORS[self.need], theme.RED])
            self.audio.play("boom")
            self.game_over(stats=[("Dots", self.collected), ("Best chain", self.best_combo), ("Stars", self.stars),
                                  ("Time", f"{int(self.run_t)}s")])
        else:
            self.invuln = 1.6
            self.audio.play("hurt", 0.7)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.frozen:
            return
        self.squash = damp(self.squash, 0.0, 9, dt)
        self.mult_pop = damp(self.mult_pop, 0.0, 6, dt)
        self.need_pop = damp(self.need_pop, 0.0, 7, dt)
        if self.dead:
            return
        tapped = self.input.tap() or self.input.pressed("down")
        if not self.started:
            self.angle = (self.angle + self.dir * 0.5 * dt) % TAU
            for d in self.dots:
                d.age = min(d.age + dt, 1.0)
            if tapped:
                self.started = True
                self.audio.play("pickup", 0.5)
            self._record(dt)
            return
        if tapped:
            self._flip()
        self.run_t += dt
        self.invuln = max(0.0, self.invuln - dt)
        self.omega = damp(self.omega, self.dir * self._speed(), 14, dt)
        self.angle = (self.angle + self.omega * dt) % TAU
        self._record(dt)
        if self.ncol == 3 and self.run_t >= self._fourth_at():
            self.ncol = 4
            self.floaters.add(CX, CY + 120, "A fourth shape joins the cycle", theme.WHITE, 20, 2.0, 24)
            self.audio.play("powerup", 0.6)
            self.flash.trigger(COLORS[3], 0.15)
        if self.combo and self.chain > 0:
            self.chain -= dt
            if self.chain <= 0:
                self.combo = 0
                self.floaters.add(CX, CY - 120, "Chain lost", theme.TEXT_DIM, 16, 0.9)
        self._step_dots(dt)
        self._step_sweepers(dt)

    def _step_dots(self, dt):
        self.dot_cd -= dt
        want = 4 + min(3, int(self.run_t // 40))
        if len(self.dots) < want and self.dot_cd <= 0:
            self.dot_cd = 0.5
            self._spawn_dot()
        keep = []
        for d in self.dots:
            d.age += dt
            d.ang = (d.ang + d.drift * dt) % TAU
            if d.age > d.life:
                x, y = pos_on_ring(d.ang)
                self.particles.burst(x, y, theme.TEXT_FAINT, 6, 0.4)
                continue
            if abs(adiff(self.angle, d.ang)) < HIT:
                if d.kind == STAR or d.kind == self.need:
                    self._collect(d)
                else:
                    self._wrong(d)
                continue
            keep.append(d)
        self.dots = keep

    def _record(self, dt):
        self.hist_cd -= dt
        if self.hist_cd <= 0:
            self.hist_cd = 0.016
            self.history.append((self.angle, self.dir))
            if len(self.history) > 12:
                self.history.pop(0)

    def _step_sweepers(self, dt):
        d = self._difficulty()
        first = 10.0 if self.hard else 14.0
        regular = sum(not s.mistake for s in self.sweepers)
        cap = min(6, 1 + int((self.run_t - first) // 28)) if self.run_t > first else 0
        self.sweep_cd -= dt
        if regular < cap and self.sweep_cd <= 0:
            self.sweep_cd = max(2.8, 7.0 - 4 * d)
            self._spawn_sweeper()
        alive = []
        for s in self.sweepers:
            s.age += dt
            if s.age >= s.tele:
                s.ang = (s.ang + s.speed * dt) % TAU
            if s.age > s.tele + s.life + 0.4:
                continue
            if s.armed and self.invuln <= 0 and abs(adiff(self.angle, s.ang)) < s.width / 2 + 0.06:
                self._hurt()
                if self.dead:
                    return
            alive.append(s)
        self.sweepers = alive

    # ------------------------------------------------------------------ drawing
    def _band(self, surf, a0, a1, r0, r1, col, fill=True):
        n = max(4, int((a1 - a0) / 0.07))
        pts = [pos_on_ring(a0 + (a1 - a0) * i / n, r1) for i in range(n + 1)]
        pts += [pos_on_ring(a0 + (a1 - a0) * i / n, r0) for i in range(n, -1, -1)]
        if fill:
            pygame.draw.polygon(surf, col, pts)
        pygame.draw.aalines(surf, theme.mix(col, theme.WHITE, 0.35), True, pts)

    def _draw_sweeper(self, surf, s):
        a0, a1 = s.ang - s.width / 2, s.ang + s.width / 2
        if s.age < s.tele:
            k = s.age / s.tele
            blink = 0.5 + 0.5 * math.sin(s.age * 18)
            col = theme.mix(theme.BG, theme.RED, 0.25 + 0.5 * blink)
            self._band(surf, a0, a1, R - BAND - 6, R + BAND + 6, col, fill=False)
            if blink > 0.5 and k > 0.2:
                x, y = pos_on_ring(s.ang)
                draw_vtext(surf, "!", (x * 0.82 + CX * 0.18, y * 0.82 + CY * 0.18), 18, theme.RED, anchor="center",
                           weight=1.2)
            return
        fade = 1.0 if s.age < s.tele + s.life else max(0.0, 1 - (s.age - s.tele - s.life) / 0.4)
        col = theme.mix(theme.BG, theme.RED, 0.35 + 0.65 * fade)
        x, y = pos_on_ring(s.ang)
        draw.glow(surf, (x, y), 60, theme.RED, 0.25 * fade)
        self._band(surf, a0, a1, R - BAND - 3, R + BAND + 3, col)
        # bright leading edge shows which way it is travelling
        lead = a1 if s.speed > 0 else a0
        pygame.draw.line(surf, theme.WHITE, pos_on_ring(lead, R - BAND - 3), pos_on_ring(lead, R + BAND + 3), 3)
        # stripes keep the hazard readable without relying on colour
        for k in range(1, 5):
            a = a0 + (a1 - a0) * k / 5
            pygame.draw.line(surf, theme.mix(col, theme.BG, 0.5), pos_on_ring(a, R - BAND), pos_on_ring(a, R + BAND), 2)

    def draw(self, surf):
        sx, sy = self.shake.offset
        surf.blit(self.bg, (sx, sy))
        for s in self.sweepers:
            self._draw_sweeper(surf, s)
        self._draw_dots(surf)
        self._draw_rider(surf)
        self._draw_centre(surf)
        self.draw_fx(surf)
        self._draw_hud(surf)

    def _draw_dots(self, surf):
        need = self.need
        for d in self.dots:
            x, y = pos_on_ring(d.ang)
            pop = out_back(clamp(d.age / 0.35))
            left = d.life - d.age
            if left < 2.5 and int(left * 8) % 2 == 0:
                continue
            col = STAR_COL if d.kind == STAR else COLORS[d.kind]
            wanted = d.kind == need or d.kind == STAR
            if wanted:
                # the dot to grab: big, bright, ringed and pulsing
                r = DOT_R * pop * (1.3 + 0.1 * math.sin(self.time * 7))
                draw.glow(surf, (x, y), 36, col, 0.55)
                draw.circle(surf, theme.WHITE, (x, y), r + 6 + 2 * math.sin(self.time * 7), 2)
                shape(surf, d.kind, x, y, r, col)
            else:
                # everything else is smaller and dull: touching it lights a hazard
                shape(surf, d.kind, x, y, DOT_R * pop * 0.78, theme.mix(col, theme.BG, 0.55))

    def _draw_rider(self, surf):
        if self.dead:
            return
        col = COLORS[self.need]
        blink = self.invuln > 0 and int(self.invuln * 14) % 2 == 0
        for i, (a, _) in enumerate(self.history):
            k = (i + 1) / (len(self.history) + 1)
            x, y = pos_on_ring(a)
            draw.circle(surf, theme.mix(theme.BG, col, k * 0.7), (x, y), RIDER_R * k * 0.9)
        x, y = pos_on_ring(self.angle)
        if blink:
            return
        r = RIDER_R * (1 + 0.3 * self.squash)
        draw.glow(surf, (x, y), 36, col, 0.5)
        draw.circle(surf, theme.WHITE, (x, y), r + 2)
        shape(surf, self.need, x, y, r * 0.72, col)
        # chevron ahead of the rider shows the heading
        ta = self.angle + self.dir * (0.16 + 0.01 * math.sin(self.time * 10))
        tip = pos_on_ring(ta)
        back = [pos_on_ring(ta - self.dir * 0.05, R - 8), pos_on_ring(ta - self.dir * 0.05, R + 8)]
        pygame.draw.polygon(surf, theme.mix(col, theme.WHITE, 0.5), [tip, *back])

    def _draw_centre(self, surf):
        col = theme.AMBER if self.mult > 1 else theme.TEXT
        # chain timer ring
        if self.combo and self._chain_time() > 0:
            k = clamp(self.chain / self._chain_time())
            if k > 0.02:
                pygame.draw.arc(surf, theme.mix(theme.BG, col, 0.8), (CX - 86, CY - 86, 172, 172),
                                math.pi / 2 - TAU * k, math.pi / 2, 5)
        draw.circle(surf, theme.SURFACE_2, (CX, CY), 86, 2)
        size = 44 + 10 * self.mult_pop
        draw_vtext(surf, f"x{self.mult}", (CX, CY - 12), size, col, anchor="center", weight=1.2)
        draw_vtext(surf, "COMBO " + str(self.combo), (CX, CY + 28), 10, theme.TEXT_FAINT, anchor="center",
                   weight=1.05)

    def _draw_need(self, surf):
        """The shape to grab, large and under the score, with the cycle it belongs to."""
        n = self.ncol
        gap = 58
        w = 142 + (n - 1) * gap
        tile = hud.tile(surf, pygame.Rect(CX - w // 2, 92, w, 56))
        draw_vtext(surf, "GRAB", (tile.x + 18, tile.centery), 10, theme.TEXT_FAINT, anchor="midleft", weight=1.05)
        x0 = tile.x + 104
        for i in range(n):
            x, y = x0 + i * gap, tile.centery
            on = i == self.need
            c = COLORS[i]
            if on:
                r = 14 + 3 * self.need_pop
                draw.circle(surf, theme.WHITE, (x, y), r + 8, 2)
                shape(surf, i, x, y, r, c)
            else:
                shape(surf, i, x, y, 8, theme.mix(c, theme.BG, 0.6))
            if i < n - 1:
                pygame.draw.polygon(surf, theme.TEXT_FAINT, [(x + 25, y - 4), (x + 31, y), (x + 25, y + 4)])

    def _draw_hud(self, surf):
        self.draw_score(surf, size=48)
        self.draw_best(surf, (WIDTH - 32, 32))
        # lives sit on a standard tile so they line up with other games
        hud.tile(surf, pygame.Rect(28, 24, 20 + self.max_lives * 36, 40))
        for i in range(self.max_lives):
            icons.draw_icon(surf, "heart" if i < self.lives else "heart_outline", (56 + i * 36, 44), 24,
                            theme.RED if i < self.lives else theme.TEXT_FAINT)
        self._draw_need(surf)
        if not self.started:
            a = 0.55 + 0.35 * math.sin(self.time * 4)
            draw_text(surf, "Tap to reverse direction", (CX, CY + 110), 14, theme.mix(theme.BG, theme.TEXT_DIM, a),
                      anchor="center")
            draw_text(surf, "Grab the shape shown above. A wrong one lights a hazard.", (CX, CY + 132), 14,
                      theme.mix(theme.BG, theme.TEXT_DIM, a), anchor="center")
            self.draw_prompt(surf, "Tap or press Space to start", y=HEIGHT - 44)

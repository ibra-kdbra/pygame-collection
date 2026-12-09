"""Orbit Dash gameplay."""

from __future__ import annotations

import math
import random

import pygame

from ...config import CENTER, HEIGHT, WIDTH
from ...core.tween import clamp, damp, lerp_color
from ...gfx import draw, theme
from ...ui import hud
from ..base import GameScene

RING_STEP = 72
RINGS = 4
OUTER = RING_STEP * RINGS
PLAYER_R = 11
HAZARD_R = 13
DASH_OUT = 1050.0
DASH_BACK = 820.0
STAGE_COLORS = [theme.PINK, theme.CYAN, theme.AMBER, theme.GREEN, theme.VIOLET, theme.ORANGE]


class Ring:
    def __init__(self, index: int, count: int, speed: float, flip_every: int):
        self.radius = RING_STEP * (index + 1)
        self.count = count
        self.speed = speed
        self.flip_every = flip_every
        self.phase = random.uniform(0, math.tau)

    def positions(self):
        cx, cy = CENTER
        for k in range(self.count):
            a = self.phase + k * math.tau / self.count
            yield cx + math.cos(a) * self.radius, cy + math.sin(a) * self.radius


class OrbitDash(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.hard = mode == "Hard"
        self.started = False
        self.state = "home"      # home | out | back | dead
        self.dist = 0.0
        self.angle = 0.0
        self.target_angle = 0.0
        self.taps = 0
        self.streak = 0
        self.best_streak = 0
        self.home_time = 0.0
        self.buffered = 0.0
        self.near_miss_cd = 0.0
        self.color = STAGE_COLORS[0]
        self.stage = 0
        self.ring_pulse = [0.0] * RINGS
        self.trail: list[tuple[float, float]] = []
        self.rings = self._make_rings(0)
        self._pick_target(first=True)
        self._static = None
        self.app.audio.warm("coin", "hit", "whoosh", "boom")

    # ------------------------------------------------------------------ setup
    def _make_rings(self, level: int) -> list[Ring]:
        base = 0.85 + (0.35 if self.hard else 0.0) + 0.07 * level
        rings = []
        for i in range(RINGS - 1):
            count = 1 + (i + level // 3) % 3 + (1 if (self.hard and i == 2) else 0)
            speed = base * (1.25 - i * 0.18) * (1 if i % 2 == 0 else -1)
            rings.append(Ring(i, count, speed, (2, 3, 5)[i]))
        return rings

    def _pick_target(self, first: bool = False):
        choices = [k * math.tau / 8 for k in range(8)]
        if not first:
            choices = [a for a in choices if abs((a - self.target_angle + math.pi) % math.tau - math.pi) > 0.1]
        self.target_angle = random.choice(choices)
        self.target_pop = 0.0
        self.tweens.to(self, "target_pop", 1.0, 0.35)

    def _restage(self):
        stage = self.score // 5
        if stage != self.stage:
            self.stage = stage
            old = [r.speed for r in self.rings]
            self.rings = self._make_rings(stage)
            for r, s in zip(self.rings, old, strict=False):
                r.speed = math.copysign(abs(r.speed), s)
            self.app.audio.play("powerup", 0.7)
            self.floaters.add(CENTER[0], CENTER[1] - OUTER - 30, f"Level {stage + 1}", theme.WHITE, 22, 1.4, 30)
            self.flash.trigger(STAGE_COLORS[stage % len(STAGE_COLORS)], 0.2)

    # ------------------------------------------------------------------ helpers
    @property
    def player_pos(self):
        return (CENTER[0] + math.cos(self.angle) * self.dist, CENTER[1] + math.sin(self.angle) * self.dist)

    @property
    def target_pos(self):
        return (CENTER[0] + math.cos(self.target_angle) * OUTER, CENTER[1] + math.sin(self.target_angle) * OUTER)

    def dash(self):
        self.started = True
        self.state = "out"
        self.angle = self.target_angle
        self.taps += 1
        for ring in self.rings:
            if self.taps % ring.flip_every == 0:
                ring.speed = -ring.speed
        self.app.audio.play("whoosh", 0.5)

    def die(self, pos):
        self.state = "dead"
        self.hitstop(0.09)
        self.shake.add(0.6)
        self.flash.trigger(theme.RED, 0.3)
        self.particles.burst(pos[0], pos[1], theme.WHITE, 22, 1.2, colors=[theme.WHITE, self.color, theme.RED])
        self.app.audio.play("boom")
        self.game_over(stats=[("Dashes", self.taps), ("Level", self.stage + 1), ("Best streak", self.best_streak)])

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.frozen:
            return
        self.color = lerp_color(self.color, STAGE_COLORS[self.stage % len(STAGE_COLORS)], min(1.0, dt * 2))
        for i in range(RINGS):
            self.ring_pulse[i] = damp(self.ring_pulse[i], 0.0, 5, dt)
        if self.state == "dead":
            return
        tapped = self.input.tap()
        if tapped:
            self.buffered = 0.15
        self.buffered = max(0.0, self.buffered - dt)
        if self.started or tapped:
            for ring in self.rings:
                ring.phase += ring.speed * dt
        if self.state == "home" and self.started:
            # the streak rewards rhythm: idle on the hub too long and it resets
            self.home_time += dt
            if self.home_time > 1.4 and self.streak >= 3:
                self.floaters.add(CENTER[0], CENTER[1] - 50, "Streak lost", theme.TEXT_DIM, 14, 0.8)
                self.streak = 0
            elif self.home_time > 1.4:
                self.streak = 0
        if self.state == "home" and self.buffered > 0:
            self.buffered = 0.0
            self.home_time = 0.0
            self.dash()
        elif self.state == "out":
            self.dist += DASH_OUT * dt
            if self.dist >= OUTER:
                self.dist = OUTER
                self.collect()
        elif self.state == "back":
            self.dist -= DASH_BACK * dt
            if self.dist <= 0:
                self.dist = 0
                self.state = "home"
        px, py = self.player_pos
        if self.state != "home":
            self.trail.append((px, py))
        if len(self.trail) > 10 or (self.trail and self.state == "home"):
            self.trail.pop(0)
        # collisions & near misses
        self.near_miss_cd = max(0.0, self.near_miss_cd - dt)
        if self.state in ("out", "back"):
            for ring in self.rings:
                for hx, hy in ring.positions():
                    d = math.hypot(hx - px, hy - py)
                    if d < PLAYER_R + HAZARD_R - 3:
                        self.die((px, py))
                        return
                    if d < PLAYER_R + HAZARD_R + 14 and self.near_miss_cd <= 0:
                        self.near_miss_cd = 0.4
                        self.score += 1
                        self.unlock("close_call")
                        self._score_trophies()
                        self.floaters.add(px, py - 30, "Close! +1", theme.AMBER, 16, 0.8)
                        self.app.audio.play("zap", 0.5)
                        self.particles.sparks(px, py, theme.AMBER, 8)

    def _score_trophies(self):
        if self.hard and self.score >= 40:
            self.unlock("hard_nerves")

    def collect(self):
        self.streak += 1
        self.best_streak = max(self.best_streak, self.streak)
        gain = 1 + (self.streak >= 5) + (self.streak >= 10)
        self.score += gain
        self.unlock("first_contact")
        if self.streak >= 10:
            self.unlock("in_rhythm")
        self._score_trophies()
        tx, ty = self.target_pos
        self.particles.burst(tx, ty, theme.AMBER, 14, 0.9, colors=[theme.AMBER, theme.WHITE, self.color])
        self.floaters.add(tx, ty - 28, f"+{gain}", theme.WHITE, 22)
        self.app.audio.play("coin", 0.8, pitch=1.0 + min(self.streak, 12) * 0.04)
        self.shake.add(0.05)
        self.ring_pulse[RINGS - 1] = 1.0
        self.state = "back"
        self._pick_target()
        self._restage()

    # ------------------------------------------------------------------ drawing
    def _static_layer(self):
        """Rings and spokes never move: render them once per stage colour."""
        key = tuple(STAGE_COLORS[self.stage % len(STAGE_COLORS)])
        if self._static is None or self._static[0] != key:
            s = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            for k in range(8):
                a = k * math.tau / 8
                draw.line(s, (255, 255, 255, 18), CENTER,
                          (CENTER[0] + math.cos(a) * OUTER, CENTER[1] + math.sin(a) * OUTER), 2)
            for i in range(RINGS):
                draw.circle(s, (*theme.mix(key, theme.WHITE, 0.25), 150), CENTER, RING_STEP * (i + 1), 3)
            self._static = (key, s)
        return self._static[1]

    def draw(self, surf):
        ox, oy = self.shake.offset
        surf.blit(draw.vgradient((WIDTH, HEIGHT), theme.mix(theme.BG_2, self.color, 0.05), theme.BG), (0, 0))
        draw.glow(surf, (CENTER[0] + ox, CENTER[1] + oy), OUTER + 60, self.color, 0.09)
        surf.blit(self._static_layer(), (ox, oy))
        for i, p in enumerate(self.ring_pulse):
            if p > 0.02:
                draw.circle(surf, (*theme.WHITE, int(160 * p)), (CENTER[0] + ox, CENTER[1] + oy),
                            RING_STEP * (i + 1) + 10 * (1 - p), 2)
        # target + guide
        tx, ty = self.target_pos
        tx, ty = tx + ox, ty + oy
        if self.state in ("home", "back"):
            a = 0.35 + 0.25 * math.sin(self.time * 6)
            draw.line(surf, (*theme.AMBER, int(110 * a)), (CENTER[0] + ox, CENTER[1] + oy), (tx, ty), 2)
        pop = clamp(getattr(self, "target_pop", 1.0))
        r = 9 * (0.6 + 0.4 * pop) + 1.5 * math.sin(self.time * 7)
        draw.glow(surf, (tx, ty), int(30 * pop) + 4, theme.AMBER, 0.5)
        draw.circle(surf, theme.AMBER, (tx, ty), r)
        draw.circle(surf, theme.WHITE, (tx, ty), r * 0.45)
        # hazards
        hz = theme.mix(theme.RED, theme.PINK, 0.4)
        for ring in self.rings:
            for hx, hy in ring.positions():
                draw.glow(surf, (hx + ox, hy + oy), 24, hz, 0.3)
                draw.circle(surf, hz, (hx + ox, hy + oy), HAZARD_R)
                draw.circle(surf, theme.mix(hz, theme.WHITE, 0.6), (hx + ox - 4, hy + oy - 4), 4)
        # hub
        draw.circle(surf, theme.SURFACE_2, (CENTER[0] + ox, CENTER[1] + oy), 22)
        draw.circle(surf, theme.mix(self.color, theme.WHITE, 0.3), (CENTER[0] + ox, CENTER[1] + oy), 22, 2)
        # player
        if self.state != "dead":
            for i, (x, y) in enumerate(self.trail):
                k = (i + 1) / (len(self.trail) + 1)
                draw.circle(surf, theme.mix(theme.BG, theme.CYAN, k), (x + ox, y + oy), PLAYER_R * k)
            px, py = self.player_pos
            draw.glow(surf, (px + ox, py + oy), 28, theme.CYAN, 0.45)
            draw.circle(surf, theme.WHITE, (px + ox, py + oy), PLAYER_R)
        self.draw_fx(surf, (0, 0))
        # HUD: standard tiles in the top corners
        hud.stat(surf, pygame.Rect(32, 28, 140, 72), "Score", self.info.fmt(self.score, self.mode), size=30)
        best = self.best
        if best is not None:
            hud.stat(surf, pygame.Rect(32, 108, 140, 64), "Best", self.info.fmt(best, self.mode), size=22)
        hud.stat(surf, pygame.Rect(WIDTH - 32 - 140, 28, 140, 72), "Level", self.stage + 1, size=30)
        if self.streak >= 3:
            hud.stat(surf, pygame.Rect(WIDTH - 32 - 140, 108, 140, 64), "Streak", f"x{self.streak}", size=22)
        if not self.started:
            self.draw_prompt(surf, "Tap or press Space to dash")

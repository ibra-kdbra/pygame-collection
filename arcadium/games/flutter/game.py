"""Flutter gameplay: a lantern moth, lit pillars, drifting sparks and a day/night cycle."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp, lerp
from ...gfx import draw, theme
from ...gfx.fx import Backdrop
from ..base import GameScene
from . import art

FW, FH = 460, 720                       # the portrait play field
FX = (WIDTH - FW) // 2
FIELD = pygame.Rect(FX, 0, FW, FH)
GROUND_Y = 650
MOTH_X = 150
MOTH_R = 12
GRAVITY = 1650.0
FLAP_V = -470.0
MAX_FALL = 780.0
PW = art.PW
CAP_W, CAP_H = art.CAP_W, art.CAP_H
DAY_LENGTH = 100.0                      # seconds for a full dawn -> night cycle

# sky keyframes (top, bottom) at phase 0, .25, .5, .75: dawn, day, dusk, night
SKY = [((58, 56, 120), (255, 160, 130)), ((34, 86, 168), (130, 206, 232)),
       ((52, 36, 104), (255, 118, 112)), ((6, 8, 26), (26, 34, 82))]
FAR = [(120, 88, 150), (66, 138, 170), (130, 70, 120), (16, 24, 58)]
NEAR = [(86, 62, 118), (38, 110, 120), (84, 42, 92), (10, 16, 40)]
GROUND = [(46, 40, 76), (24, 72, 86), (50, 28, 70), (6, 10, 26)]
CLOUD_ALPHA = [200, 235, 190, 45]
PHASE_NAMES = [(0.44, "Dusk"), (0.7, "Night"), (0.94, "Dawn")]


def _ease(f):
    return f * f * (3 - 2 * f)


def _blend(table, phase):
    """Interpolate a four-keyframe colour table around the cycle."""
    k = (phase % 1.0) * 4
    i = int(k) % 4
    f = _ease(k - int(k))
    a, b = table[i], table[(i + 1) % 4]
    return tuple(int(a[j] + (b[j] - a[j]) * f) for j in range(3))


class Gate:
    __slots__ = ("x", "gy", "gh", "passed", "margin")

    def __init__(self, x, gy, gh):
        self.x = x
        self.gy = gy
        self.gh = gh
        self.passed = False
        self.margin = 999.0     # closest approach so far, for the near-miss bonus

    def rects(self):
        top = self.gy - self.gh / 2
        bot = self.gy + self.gh / 2
        return (pygame.Rect(self.x - PW / 2, -40, PW, top + 40 - CAP_H),
                pygame.Rect(self.x - CAP_W / 2, top - CAP_H, CAP_W, CAP_H),
                pygame.Rect(self.x - PW / 2, bot + CAP_H, PW, GROUND_Y - bot),
                pygame.Rect(self.x - CAP_W / 2, bot, CAP_W, CAP_H))


def _circle_rect_gap(cx, cy, r, rect):
    dx = max(rect.left - cx, 0, cx - rect.right)
    dy = max(rect.top - cy, 0, cy - rect.bottom)
    return math.hypot(dx, dy) - r


class Flutter(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.started = False
        self.dead = False
        self.my = FH * 0.46
        self.vy = 0.0
        self.angle = 0.0
        self.wing = 0.0               # animation clock
        self.flap_pop = 0.0
        self.gates: list[Gate] = []
        self.sparks: list[list] = []  # [x, y, phase]
        self.scroll = 0.0
        self.speed = 40.0
        self.next_x = FW + 140.0
        self.last_gy = FH * 0.42
        self.gate_count = 0
        self.spawned = 0
        self.spark_count = 0
        self.graze_count = 0
        self.chain = 0
        self.best_chain = 0
        self.phase = 0.06
        self.last_phase_name = None
        self.fall_spin = 0.0
        self.trail_t = 0.0
        rnd = random.Random(8)
        self.stars = [(rnd.uniform(0, FW), rnd.uniform(0, GROUND_Y - 120), rnd.random(), rnd.uniform(1.5, 4.0))
                      for _ in range(70)]
        self.clouds = [(rnd.uniform(0, FW + 260), rnd.uniform(60, 330), rnd.randrange(3), rnd.uniform(0.25, 0.7))
                       for _ in range(6)]
        self.flies = [(rnd.uniform(0, FW), rnd.uniform(300, 620), rnd.uniform(0, 6.28), rnd.uniform(0.5, 1.4))
                      for _ in range(12)]
        self.sky = pygame.Surface((FW, FH))
        self._strip = pygame.Surface((1, 72))
        self._sky_tick = -1
        self._tint_key = None
        self._layers: dict[str, pygame.Surface] = {}
        self.outer = self._make_outer()
        self._refresh_sky()
        self._refresh_tints()
        self.app.audio.warm("flap", "pickup", "score", "hit", "land", "zap")

    # ------------------------------------------------------------------ difficulty
    @property
    def gap(self) -> float:
        return 244.0 - min(66.0, self.gate_count * 2.2)

    @property
    def target_speed(self) -> float:
        return 150.0 + min(80.0, self.gate_count * 2.4)

    # ------------------------------------------------------------------ world generation
    def _spawn_gates(self):
        spacing = 262.0 + min(40.0, self.gate_count)
        while self.next_x < FW + 260:
            gh = self.gap
            margin = gh / 2 + CAP_H + 44
            lo, hi = margin, GROUND_Y - margin
            reach = lerp(110.0, 210.0, clamp(self.gate_count / 30.0))
            if self.spawned == 0:
                gy = FH * 0.45
            else:
                gy = clamp(self.last_gy + random.uniform(-reach, reach), lo, hi)
            if abs(gy - self.last_gy) < 40 and self.gate_count > 0:
                gy = clamp(gy + random.choice((-1, 1)) * 70, lo, hi)
            self.gates.append(Gate(self.next_x, gy, gh))
            # a short ribbon of sparks on the way to the gate
            if self.spawned == 0 or random.random() < 0.8:
                n = 3 if random.random() < 0.6 else 2
                for i in range(n):
                    u = (i + 1) / (n + 1)
                    sx = self.next_x - spacing * (1 - u)
                    sy = self.last_gy + (gy - self.last_gy) * _ease(u) - math.sin(u * math.pi) * 26
                    self.sparks.append([sx, sy, random.uniform(0, 6.28), False])
            self.last_gy = gy
            self.next_x += spacing
            self.spawned += 1

    # ------------------------------------------------------------------ actions
    def _flap(self):
        self.vy = FLAP_V
        self.flap_pop = 1.0
        self.app.audio.play("flap", 0.45, pitch=random.uniform(0.95, 1.08))
        x, y = FX + MOTH_X - 14, self.my + 8
        self.particles.emit(x, y, 5, (255, 214, 140), speed=(30, 120), angle=(95, 175), life=(0.3, 0.6),
                            size=(1.8, 3.4), drag=2.5)

    def _die(self, ground=False):
        self.dead = True
        self.hitstop(0.08)
        self.shake.add(0.5)
        self.flash.trigger(theme.RED if not ground else theme.WHITE, 0.3)
        x, y = FX + MOTH_X, self.my
        self.particles.burst(x, y, (255, 200, 120), 22, 1.1, colors=[(255, 200, 120), theme.WHITE, theme.ORANGE])
        self.particles.emit(x, y, 10, (255, 240, 220), speed=(40, 200), life=(0.6, 1.2), size=(3, 6),
                            gravity=500, drag=1.2, kind="square", spin=(-400, 400))
        self.app.audio.play("hit", 0.9)
        self.app.audio.play("hurt", 0.5)
        if not ground:
            self.vy = -240.0
        self.fall_spin = random.choice((-1, 1)) * 420
        self.game_over(stats=[("Gates", self.gate_count), ("Sparks", self.spark_count),
                              ("Near misses", self.graze_count), ("Best chain", self.best_chain)])

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.phase += dt / DAY_LENGTH
        self.wing += dt * (16 if (self.flap_pop > 0.4 or not self.started) else 9)
        self.flap_pop = damp(self.flap_pop, 0.0, 7, dt)
        self._announce_time()
        if self.frozen:
            return
        goal = 0.0 if self.dead else (self.target_speed if self.started else 40.0)
        self.speed = damp(self.speed, goal, 2.5 if not self.dead else 4.0, dt)
        self.scroll += self.speed * dt

        if self.dead:
            self.vy = min(MAX_FALL, self.vy + GRAVITY * dt)
            if self.my + MOTH_R < GROUND_Y:
                self.my += self.vy * dt
                self.angle += self.fall_spin * dt
            else:
                self.my = GROUND_Y - MOTH_R
                if abs(self.fall_spin) > 0:
                    self.fall_spin = 0.0
                    self.app.audio.play("land", 0.6)
                    self.particles.emit(FX + MOTH_X, GROUND_Y - 4, 8, (255, 220, 170), speed=(30, 120),
                                        angle=(200, 340), life=(0.3, 0.6), size=(2, 4), drag=2.0)
            return

        tapped = self.input.tap()
        if not self.started:
            self.my = FH * 0.46 + math.sin(self.time * 3.2) * 9
            self.angle = math.sin(self.time * 3.2 + 1) * 4
            if tapped:
                self.started = True
                self._flap()
            self._ambient(dt)
            return
        if tapped:
            self._flap()
        self.vy = min(MAX_FALL, self.vy + GRAVITY * dt)
        self.my += self.vy * dt
        if self.my < MOTH_R:               # the ceiling is soft
            self.my = MOTH_R
            self.vy = max(self.vy, 0.0)
        self.angle = damp(self.angle, clamp(-self.vy * 0.06, -50, 30), 14, dt)

        dx = self.speed * dt
        for g in self.gates:
            g.x -= dx
        for s in self.sparks:
            s[0] -= dx
        self.next_x -= dx
        self._spawn_gates()
        self._collide()
        self._ambient(dt)
        self.score = self.gate_count + self.spark_count + self.graze_count

    def _ambient(self, dt):
        self.trail_t -= dt
        if self.trail_t <= 0 and not self.dead:
            self.trail_t = 0.05
            self.particles.emit(FX + MOTH_X - 6, self.my + 18, 1, (255, 190, 110), speed=(0, 20), life=(0.35, 0.6),
                                size=(2, 3.4), drag=0.5, spread=3)
        if self.gates and self.gates[0].x < -CAP_W:
            self.gates.pop(0)
        self.sparks = [s for s in self.sparks if s[0] > -30]

    def _announce_time(self):
        p = self.phase % 1.0
        name = None
        for at, label in PHASE_NAMES:
            if p >= at:
                name = label
        if name != self.last_phase_name:
            if self.last_phase_name is not None and name:
                self.floaters.add(FX + FW / 2, 190, name, theme.TEXT, 22, 1.8, 14)
                self.app.audio.play("bell", 0.18, pitch=0.8 if name == "Night" else 1.0)
            self.last_phase_name = name

    def _collide(self):
        r = MOTH_R
        mx, my = MOTH_X, self.my
        if my + r >= GROUND_Y:
            self.my = GROUND_Y - r
            self._die(ground=True)
            return
        for g in self.gates:
            if abs(g.x - mx) < CAP_W / 2 + r + 24:
                gap = min(_circle_rect_gap(mx, my, r, rc) for rc in g.rects())
                if gap <= 0:
                    self._die()
                    return
                g.margin = min(g.margin, gap)
            if not g.passed and g.x < mx:
                g.passed = True
                self.gate_count += 1
                self._passed_gate(g)
        for s in self.sparks[:]:
            if math.hypot(s[0] - mx, s[1] - my) < 26:
                self.sparks.remove(s)
                self._collect_spark(s)
        # sparks that slip past break the chain
        for s in self.sparks:
            if s[0] < mx - 40 and not s[3]:
                s[3] = True
                self.chain = 0

    def _passed_gate(self, g: Gate):
        x, y = FX + MOTH_X, self.my
        self.app.audio.play("score", 0.4, pitch=1.0 + min(self.gate_count, 20) * 0.015)
        self.floaters.add(x + 40, y - 50, "+1", theme.WHITE, 20, 0.8, 50)
        self.unlock("first_gate")
        if self.gate_count >= 25:
            self.unlock("gate_runner")
        if self.night > 0.5:
            self.unlock("night_flier")
        if 0 < g.margin < 11:
            self.graze_count += 1
            if self.graze_count >= 3:
                self.unlock("close_shave")
            self.floaters.add(x + 56, y - 78, "Close! +1", theme.AMBER, 15, 0.9, 40)
            self.particles.sparks(x + 8, y, theme.AMBER, 10, direction=0, spread=180)
            self.app.audio.play("zap", 0.4)
            self.flash.trigger(theme.AMBER, 0.08)

    def _collect_spark(self, s):
        self.spark_count += 1
        self.chain += 1
        self.best_chain = max(self.best_chain, self.chain)
        if self.chain >= 10:
            self.unlock("spark_trail")
        x, y = FX + s[0], s[1]
        self.particles.burst(x, y, (255, 230, 150), 8, 0.6, colors=[(255, 230, 150), theme.WHITE, theme.CYAN])
        self.floaters.add(x, y - 24, "+1", (255, 236, 170), 16, 0.7, 50)
        self.app.audio.play("pickup", 0.55, pitch=1.0 + min(self.chain, 10) * 0.06, cooldown=0.04)

    # ------------------------------------------------------------------ cached backdrops
    @staticmethod
    def _make_outer():
        """Everything outside the field: backdrop, field shadow, and border are baked once."""
        bg = pygame.Surface((WIDTH, HEIGHT))
        Backdrop(colors=(theme.AMBER, theme.VIOLET, theme.BLUE), seed=14, blob_strength=0.18).draw(bg, motion=False)
        draw.shadow(bg, FIELD.inflate(-6, 0), 4, 30, (0, 0), 190)
        return bg

    def _refresh_sky(self):
        tick = int(self.phase * 400)
        if tick == self._sky_tick:
            return
        self._sky_tick = tick
        top = _blend([c[0] for c in SKY], self.phase)
        bot = _blend([c[1] for c in SKY], self.phase)
        strip = self._strip
        n = strip.get_height()
        for y in range(n):
            t = (y / (n - 1)) ** 1.5
            strip.set_at((0, y), tuple(int(top[j] + (bot[j] - top[j]) * t) for j in range(3)))
        pygame.transform.smoothscale(strip, (FW, FH), self.sky)

    def _refresh_tints(self):
        key = int(self.phase * 160)
        if key == self._tint_key:
            return
        self._tint_key = key
        for name, table in (("far", FAR), ("near", NEAR), ("ground", GROUND)):
            col = _blend(table, self.phase)
            s = art.hill_mask(name, FW).copy()
            s.fill((*col, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self._layers[name] = s

    # ------------------------------------------------------------------ drawing
    @property
    def night(self) -> float:
        d = abs(((self.phase - 0.75 + 0.5) % 1.0) - 0.5)
        return clamp(1.0 - d / 0.17)

    def draw(self, surf):
        ox, oy = self.shake.offset
        self._refresh_sky()
        self._refresh_tints()
        surf.blit(self.outer, (0, 0))
        surf.set_clip(FIELD)
        night = self.night
        surf.blit(self.sky, (FX, 0))
        self._draw_sky_objects(surf, night)
        self._draw_hills(surf, "far", GROUND_Y - 228, 0.08, ox, oy)
        self._draw_hills(surf, "near", GROUND_Y - 160, 0.22, ox, oy)
        self._draw_gates(surf, ox, oy)
        self._draw_sparks(surf, ox, oy)
        self._draw_hills(surf, "ground", GROUND_Y - 30, 1.0, ox, oy)
        if night > 0.1:
            self._draw_fireflies(surf, night, ox, oy)
        self._draw_moth(surf, ox, oy)
        self.particles.draw(surf, (ox, oy))
        self.floaters.draw(surf, (ox, oy))
        surf.set_clip(None)
        pygame.draw.rect(surf, theme.LINE, FIELD.inflate(2, 0), 1)
        self.flash.draw(surf)
        self._draw_hud(surf)

    def _draw_sky_objects(self, surf, night):
        t = self.time
        if night > 0.04:
            for x, y, ph, sp in self.stars:
                a = night * (0.55 + 0.45 * math.sin(t * sp + ph * 6.28))
                c = int(255 * a)
                if c > 20:
                    surf.fill((c, c, min(255, c + 30)), (FX + int(x), int(y), 2 if ph > 0.8 else 1, 2 if ph > 0.8 else 1))
        # sun by day, moon by night, riding one arc across the sky
        p = self.phase % 1.0
        u = (p % 0.5) / 0.5
        bx = FX + FW * (0.14 + 0.72 * u)
        by = GROUND_Y - 120 - math.sin(u * math.pi) * 400
        if p < 0.5:
            horizon = clamp(1.0 - abs(u - 0.5) * 2.0)
            col = theme.mix((255, 120, 70), (255, 236, 170), clamp(horizon * 2.0))
            draw.glow(surf, (bx, by), 84, col, 0.3)
            draw.circle(surf, col, (bx, by), 26)
            draw.circle(surf, theme.mix(col, theme.WHITE, 0.45), (bx, by), 15)
        else:
            draw.glow(surf, (bx, by), 80, (170, 190, 255), 0.25)
            draw.circle(surf, (232, 236, 255), (bx, by), 22)
            draw.circle(surf, (200, 206, 238), (bx - 7, by - 4), 5)
            draw.circle(surf, (200, 206, 238), (bx + 6, by + 7), 3.5)
        alpha = int(lerp(CLOUD_ALPHA[int(p * 4) % 4], CLOUD_ALPHA[(int(p * 4) + 1) % 4], _ease((p * 4) % 1.0)))
        for x, y, kind, f in self.clouds:
            sprite = art.cloud(kind)
            cx = (x - self.scroll * 0.05 * f - t * 6 * f) % (FW + 260) - 130
            sprite.set_alpha(alpha)
            surf.blit(sprite, (FX + cx, y))

    def _draw_hills(self, surf, name, y, factor, ox, oy):
        layer = self._layers[name]
        off = int(self.scroll * factor) % FW
        surf.blit(layer, (FX - off + ox, y + oy))
        surf.blit(layer, (FX - off + FW + ox, y + oy))
        if name == "ground":
            floor = layer.get_height() + y
            if floor < FH:
                surf.fill(_blend(GROUND, self.phase), (FX, floor + oy, FW, FH - floor + 4))

    def _draw_gates(self, surf, ox, oy):
        body = art.pillar_body()
        cap_up = art.pillar_cap(False)
        cap_dn = art.pillar_cap(True)
        for g in self.gates:
            if g.x < -CAP_W or g.x > FW + CAP_W:
                continue
            top = g.gy - g.gh / 2
            bot = g.gy + g.gh / 2
            x = FX + g.x + ox
            hb = int(top - CAP_H)
            if hb > 0:
                surf.blit(body, (x - PW / 2, oy), (0, body.get_height() - hb, PW, hb))
            surf.blit(cap_dn, (x - CAP_W / 2, top - CAP_H + oy))
            surf.blit(body, (x - PW / 2, bot + CAP_H + oy), (0, 0, PW, GROUND_Y - bot - CAP_H + 10))
            surf.blit(cap_up, (x - CAP_W / 2, bot + oy))
            # warm light spills from the lit lips into the gap
            glow = 0.18 + 0.06 * math.sin(self.time * 3 + g.x * 0.02)
            draw.glow(surf, (x, top - 2 + oy), 52, (255, 176, 90), glow)
            draw.glow(surf, (x, bot + 2 + oy), 52, (255, 176, 90), glow)

    def _draw_sparks(self, surf, ox, oy):
        sprite = art.spark_sprite(8)
        for sx, sy, ph, _ in self.sparks:
            x, y = FX + sx + ox, sy + oy + math.sin(self.time * 3 + ph) * 4
            draw.glow(surf, (x, y), 22, (255, 220, 120), 0.4 + 0.15 * math.sin(self.time * 5 + ph))
            surf.blit(sprite, sprite.get_rect(center=(round(x), round(y))))

    def _draw_fireflies(self, surf, night, ox, oy):
        t = self.time
        for x, y, ph, sp in self.flies:
            fx = FX + (x + math.sin(t * 0.6 * sp + ph) * 30 - self.scroll * 0.3) % FW + ox
            fy = y + math.sin(t * 0.9 * sp + ph * 2) * 22 + oy
            if (math.sin(t * 2.0 * sp + ph) > -0.2):
                draw.glow(surf, (fx, fy), 16, (200, 255, 150), 0.55 * night)

    def _draw_moth(self, surf, ox, oy):
        x, y = FX + MOTH_X + ox, self.my + oy
        draw.glow(surf, (x, y + 6), 52, (255, 170, 80), 0.3 + 0.08 * math.sin(self.time * 6) + 0.15 * self.flap_pop)
        frame = art.moth_frame(int(self.wing) % art.FRAMES)
        scale = 1.3 + 0.1 * self.flap_pop
        img = pygame.transform.rotozoom(frame, self.angle, scale)
        surf.blit(img, img.get_rect(center=(round(x), round(y))))

    def _draw_hud(self, surf):
        self.draw_side_panels(surf, FIELD, [("Sparks", self.spark_count), ("Near misses", self.graze_count),
                                            ("Gates", self.gate_count)])
        self.draw_score(surf, center=(FX + FW // 2, 78), size=56)
        if not self.started:
            self.draw_prompt(surf, "Tap, click or press Space", 560)

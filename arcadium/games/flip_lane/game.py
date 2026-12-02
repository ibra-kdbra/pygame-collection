"""Flip Lane gameplay.

Two orbs (cyan A, pink B) are joined by a tether and always occupy opposite
lanes. Each tap rotates the pair half a turn, swapping lanes. A coloured square
is collected only by the orb of the same colour; a striped bar only hurts the
orb of the same colour. Every column on the rails is generated around a
"required side" so a safe answer always exists.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp
from ...gfx import draw, theme
from ...gfx.text import draw_text, draw_vtext
from ..base import GameScene

CY = HEIGHT // 2
LANE_R = 120
LANE_Y = (CY - LANE_R, CY + LANE_R)
OX = 340                     # x of the orb pair
BULGE = 52                   # sideways swing while rotating
ORB_R = 18
SQ = 38                      # square size
BAR_H = 40
SPAWN_X = WIDTH + 90
COLORS = (theme.CYAN, theme.PINK)
PITCHES = (1.0, 1.122, 1.26, 1.498, 1.682, 2.0)   # pentatonic steps for the combo


class Item:
    __slots__ = ("kind", "col", "lane", "x", "w", "done")

    def __init__(self, kind, col, lane, x, w):
        self.kind = kind     # "sq" or "bar"
        self.col = col       # which orb it concerns: 0 cyan, 1 pink
        self.lane = lane     # 0 top, 1 bottom
        self.x = x
        self.w = w
        self.done = False


def _sprite(kind, col, w, h):
    """Cached item sprite. Squares are solid; bars are striped. A dot or ring glyph repeats the colour."""
    key = ("fl_item", kind, col, w, h)

    def make():
        pad = 4
        s = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
        c = COLORS[col]
        rect = pygame.Rect(pad, pad, w, h)
        if kind == "sq":
            pygame.draw.rect(s, theme.shade(c, 0.55), rect, border_radius=8)
            pygame.draw.rect(s, c, rect.inflate(-6, -6), border_radius=6)
            pygame.draw.rect(s, theme.mix(c, theme.WHITE, 0.55), (rect.x + 8, rect.y + 7, w - 16, 4), border_radius=2)
        else:
            pygame.draw.rect(s, theme.mix(theme.BG, c, 0.22), rect, border_radius=9)
            s.set_clip(rect.inflate(-4, -4))
            for x in range(-h, w + h, 18):
                pygame.draw.line(s, theme.mix(theme.BG, c, 0.65), (rect.x + x, rect.bottom), (rect.x + x + h, rect.y), 7)
            s.set_clip(None)
            pygame.draw.rect(s, c, rect, 3, border_radius=9)
        cx, cy = rect.center
        if kind == "bar":
            pygame.draw.circle(s, (14, 16, 32), (cx, cy), 13)
        if col == 0:
            pygame.draw.circle(s, theme.WHITE, (cx, cy), 6)
        else:
            pygame.draw.circle(s, theme.WHITE, (cx, cy), 8, 3)
        return s

    return draw.cached(key, make)


def _circle_rect_dist(cx, cy, rx, ry, rw, rh):
    nx = max(rx, min(cx, rx + rw))
    ny = max(ry, min(cy, ry + rh))
    return math.hypot(cx - nx, cy - ny)


class FlipLane(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.hard = mode == "Hard"
        self.started = False
        self.angle = 0.0
        self.target_angle = 0.0
        self.flips = 0
        self.plan = 0                  # side the last spawned column expects
        self.items: list[Item] = []
        self.cols = 0
        self.gap_left = 0.0
        self.run_t = 0.0
        self.v = 260.0
        self.scroll = 0.0
        self.combo = 0
        self.best_combo = 0
        self.squares = 0
        self.gates = 0
        self.orb_pulse = [0.0, 0.0]
        self.tether_flash = 0.0
        self.trail_cd = 0.0
        self.dead = False
        self.orbs = [(OX, LANE_Y[0]), (OX, LANE_Y[1])]
        self.bg = draw.vgradient((WIDTH, HEIGHT), (22, 15, 44), theme.BG)
        self.app.audio.warm("swap", "coin", "boom", "zap")
        self.app.audio.define("fl_miss", wave="triangle", freq=300, freq_end=150, duration=0.12, volume=0.18)

    # ------------------------------------------------------------------ helpers
    @property
    def mult(self):
        return 1 + min(4, self.combo // 5)

    def _difficulty(self):
        return clamp(self.run_t / 100.0)

    def _lane_of(self, col, side):
        return side if col == 0 else 1 - side

    def _orb_positions(self):
        out = []
        for i in (0, 1):
            a = -math.pi / 2 + self.angle + i * math.pi
            out.append((OX + math.cos(a) * BULGE, CY + math.sin(a) * LANE_R))
        self.orbs = out

    # ------------------------------------------------------------------ spawning
    def _spawn_column(self):
        d = self._difficulty()
        idx = self.cols
        self.cols += 1
        # first columns teach: free pickup, pickup that needs a swap, then a gate that needs a swap
        if idx == 0:
            kind, side = "harvest", self.plan
        elif idx == 1:
            kind, side = "harvest", 1 - self.plan
        elif idx == 2:
            kind, side = "gate", 1 - self.plan
        else:
            flip_p = 0.6 if self.hard else 0.5
            side = 1 - self.plan if random.random() < flip_p else self.plan
            p_double = (0.08 + 0.3 * d) if self.hard else (0.04 + 0.18 * d)
            p_harvest = 0.5 - 0.2 * d
            roll = random.random()
            kind = "double" if roll < p_double else ("harvest" if roll < p_double + p_harvest else "gate")
        self.plan = side
        x0 = SPAWN_X
        length = SQ
        if kind == "harvest":
            n = 1 if idx < 3 else random.choice((1, 2, 2, 3))
            for col in (0, 1):
                lane = self._lane_of(col, side)
                for k in range(n):
                    self.items.append(Item("sq", col, lane, x0 + k * 70, SQ))
            length = (n - 1) * 70 + SQ
        else:
            bw = random.randint(110, 170) + (30 if self.hard else 0)
            length = bw
            hazards = (random.choice((0, 1)),) if kind == "gate" else (0, 1)
            for col in hazards:
                # the bar sits in the lane where the *other* orb rides, so the right answer is safe
                lane = 1 - self._lane_of(col, side)
                self.items.append(Item("bar", col, lane, x0, bw))
            if kind == "gate":
                col = hazards[0]
                self.items.append(Item("sq", col, self._lane_of(col, side), x0, SQ))
        gap_t = (1.55 - 0.85 * d) if self.hard else (2.0 - 1.0 * d)
        if kind == "double":
            gap_t += 0.2
        self.gap_left = length + self.v * gap_t

    # ------------------------------------------------------------------ events
    def _flip(self):
        self.flips += 1
        self.target_angle += math.pi
        self.tether_flash = 1.0
        self.audio.play("swap", 0.55, pitch=1.0 if self.flips % 2 else 1.18)
        self.particles.emit(OX, CY, 1, theme.WHITE, speed=(0, 0), life=(0.35, 0.35), size=(26, 26), kind="ring")
        self.particles.emit(OX, CY, 8, theme.WHITE, speed=(80, 220), life=(0.2, 0.4), size=(1.5, 3), drag=4, glow=True)

    def _collect(self, it):
        it.done = True
        self.squares += 1
        self.combo += 1
        self.best_combo = max(self.best_combo, self.combo)
        gain = self.mult
        self.score += gain
        x, y = it.x, LANE_Y[it.lane]
        c = COLORS[it.col]
        self.particles.burst(x, y, c, 18, 0.9, colors=[c, theme.WHITE])
        self.floaters.add(x + 10, y - 34, f"+{gain}", theme.WHITE if gain == 1 else theme.AMBER, 20 + gain * 2)
        step = PITCHES[min(len(PITCHES) - 1, (self.combo - 1) % 6)]
        self.audio.play("coin", 0.7, pitch=step)
        self.orb_pulse[it.col] = 1.0
        self.shake.add(0.06)
        if self.combo and self.combo % 5 == 0:
            self.floaters.add(OX + 120, CY, f"COMBO x{self.mult}", theme.AMBER, 24, 1.1, 40)
            self.flash.trigger(c, 0.12)
            self.audio.play("powerup", 0.5)

    def _miss(self, it):
        it.done = True
        if self.combo >= 3:
            self.floaters.add(OX, LANE_Y[it.lane] - 40, "MISSED", theme.TEXT_DIM, 16, 0.8)
        self.combo = 0
        self.audio.play("fl_miss", 0.8)
        self.particles.emit(OX - 30, LANE_Y[it.lane], 6, theme.TEXT_FAINT, speed=(30, 90), life=(0.3, 0.5),
                            size=(2, 3), drag=3)

    def _clear_gate(self, it):
        it.done = True
        self.gates += 1
        self.score += 1
        y = LANE_Y[it.lane]
        self.floaters.add(OX + 10, y + (44 if it.lane == 1 else -44), "CLEAN +1", COLORS[it.col], 14, 0.7, 30)
        self.particles.sparks(OX, y, COLORS[it.col], 8, direction=0, spread=40)
        self.audio.play("zap", 0.35, cooldown=0.05)

    def _die(self, i, it):
        self.dead = True
        pos = self.orbs[i]
        self.hitstop(0.09)
        self.shake.add(0.8)
        self.flash.trigger(theme.RED, 0.4)
        for k in (0, 1):
            self.particles.burst(self.orbs[k][0], self.orbs[k][1], COLORS[k], 26 if k == i else 14, 1.3,
                                 colors=[COLORS[k], theme.WHITE])
        self.particles.sparks(pos[0], pos[1], theme.WHITE, 16, direction=180, spread=80)
        self.audio.play("boom")
        self.audio.play("hurt", 0.5)
        self.game_over(stats=[("Squares", self.squares), ("Best combo", self.best_combo),
                              ("Gates cleared", self.gates), ("Time", f"{int(self.run_t)}s")])

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.frozen:
            return
        self.angle = damp(self.angle, self.target_angle, 20, dt)
        self._orb_positions()
        for i in (0, 1):
            self.orb_pulse[i] = damp(self.orb_pulse[i], 0.0, 7, dt)
        self.tether_flash = damp(self.tether_flash, 0.0, 5, dt)
        if self.dead:
            return
        tapped = self.input.tap() or self.input.pressed("down")
        if not self.started:
            self.scroll += 70 * dt
            if tapped:
                self.started = True
                self.gap_left = 1.3 * self.v
                self.audio.play("pickup", 0.5)
            return
        if tapped:
            self._flip()
        self.run_t += dt
        d = self._difficulty()
        self.v = (340 + 380 * d) if self.hard else (280 + 300 * d)
        move = self.v * dt
        self.scroll += move
        self.gap_left -= move
        if self.gap_left <= 0:
            self._spawn_column()
        self.trail_cd -= dt
        if self.trail_cd <= 0:
            self.trail_cd = 0.045
            for i in (0, 1):
                self.particles.emit(self.orbs[i][0], self.orbs[i][1], 1, COLORS[i], speed=(10, 30), angle=(150, 210),
                                    life=(0.2, 0.3), size=(3, 4.5), drag=1)
        alive = []
        for it in self.items:
            it.x -= move
            if not it.done:
                self._interact(it)
                if self.dead:
                    return
            if it.x + it.w / 2 > -60 and not (it.done and it.kind == "sq"):
                alive.append(it)
        self.items = alive

    def _interact(self, it):
        """Test one item against the orb of its own colour."""
        ox, oy = self.orbs[it.col]
        y = LANE_Y[it.lane]
        if it.kind == "sq":
            r = _circle_rect_dist(ox, oy, it.x - SQ / 2, y - SQ / 2, SQ, SQ)
            if r < ORB_R + 3:
                self._collect(it)
            elif it.x + SQ / 2 < OX - ORB_R - 8:
                self._miss(it)
        else:
            r = _circle_rect_dist(ox, oy, it.x - it.w / 2, y - BAR_H / 2, it.w, BAR_H)
            if r < ORB_R - 3:
                self._die(it.col, it)
            elif it.x + it.w / 2 < OX - ORB_R - 10:
                self._clear_gate(it)

    # ------------------------------------------------------------------ drawing
    def _draw_rails(self, surf, sx, sy):
        for y in LANE_Y:
            pygame.draw.line(surf, (44, 50, 92), (0, y + sy), (WIDTH, y + sy), 3)
            pygame.draw.line(surf, (96, 104, 170), (0, y + sy), (WIDTH, y + sy), 1)
        off = self.scroll % 90
        for y in LANE_Y:
            for k in range(-1, WIDTH // 90 + 2):
                x = k * 90 - off + sx
                pygame.draw.line(surf, (70, 78, 130), (x, y - 7 + sy), (x, y + 7 + sy), 2)
        if not self.reduced_motion and self.started:
            streak = self.scroll * 1.8
            for k in range(10):
                x = (k * 211 - streak * (0.6 + (k % 3) * 0.25)) % (WIDTH + 100) - 50
                y = 40 + (k * 137) % (HEIGHT - 80)
                if y < 120 or abs(y - LANE_Y[0]) < 40 or abs(y - LANE_Y[1]) < 40:
                    continue
                pygame.draw.line(surf, (34, 38, 70), (x, y), (x + 30 + self.v * 0.05, y), 2)

    def _draw_item(self, surf, it, sx, sy):
        y = LANE_Y[it.lane] + sy
        x = it.x + sx
        h = SQ if it.kind == "sq" else BAR_H
        spr = _sprite(it.kind, it.col, it.w, h)
        c = COLORS[it.col]
        bob = math.sin(self.time * 5 + it.x * 0.02) * 2 if it.kind == "sq" else 0
        draw.glow(surf, (x, y), int(it.w * 0.55) + 20, c, 0.38 if it.kind == "bar" else 0.55)
        surf.blit(spr, (x - spr.get_width() / 2, y - spr.get_height() / 2 + bob))

    def _draw_pair(self, surf, sx, sy):
        a, b = self.orbs
        ax, ay, bx, by = a[0] + sx, a[1] + sy, b[0] + sx, b[1] + sy
        # tether: coloured gradient that jitters a little, brighter right after a swap
        amp = 1.5 + 4.0 * self.tether_flash
        n = 10
        prev = (ax, ay)
        nxt = (bx - ax, by - ay)
        ln = math.hypot(*nxt) or 1
        px, py = -nxt[1] / ln, nxt[0] / ln
        for i in range(1, n + 1):
            k = i / n
            w = math.sin(self.time * 40 + i * 1.7) * amp * math.sin(k * math.pi)
            p = (ax + nxt[0] * k + px * w, ay + nxt[1] * k + py * w)
            col = theme.mix(COLORS[0], COLORS[1], (i - 0.5) / n)
            pygame.draw.line(surf, theme.mix(theme.BG, col, 0.5), prev, p, 7)
            pygame.draw.line(surf, theme.mix(col, theme.WHITE, 0.55 + 0.4 * self.tether_flash), prev, p, 3)
            prev = p
        # a bead runs along the tether to show it is alive
        bead = (self.time * 1.3) % 1
        draw.glow(surf, (ax + nxt[0] * bead, ay + nxt[1] * bead), 20, theme.WHITE, 0.6)
        draw.circle(surf, theme.SURFACE_2, (OX + sx, CY + sy), 9)
        draw.circle(surf, theme.TEXT_DIM, (OX + sx, CY + sy), 9, 2)
        for i, (x, y) in enumerate(((ax, ay), (bx, by))):
            if self.dead:
                break
            r = ORB_R * (1 + 0.3 * self.orb_pulse[i])
            draw.glow(surf, (x, y), 52, COLORS[i], 0.8 + 0.3 * self.orb_pulse[i])
            draw.circle(surf, COLORS[i], (x, y), r)
            if i == 0:
                draw.circle(surf, theme.WHITE, (x, y), 6)
            else:
                draw.circle(surf, theme.WHITE, (x, y), 8, 3)

    def draw(self, surf):
        sx, sy = self.shake.offset
        surf.blit(self.bg, (0, 0))
        draw.glow(surf, (OX, CY), 330, theme.VIOLET, 0.12)
        self._draw_rails(surf, sx, sy)
        for it in self.items:
            if it.x - it.w / 2 < WIDTH + 40:
                self._draw_item(surf, it, sx, sy)
        self._draw_pair(surf, sx, sy)
        self.draw_fx(surf)
        self._draw_hud(surf)

    def _draw_hud(self, surf):
        self.draw_score(surf, size=48, glow=theme.CYAN)
        self.draw_best(surf, (WIDTH - 32, 32))
        if self.combo >= 2:
            col = theme.AMBER if self.mult > 1 else theme.TEXT
            draw_vtext(surf, f"x{self.mult}", (32, 32), 30, col, weight=1.1, glow=col if self.mult > 1 else None,
                       glow_strength=0.5)
            draw_vtext(surf, f"COMBO {self.combo}", (32, 76), 13, theme.TEXT_DIM)
            nxt = self.combo % 5
            for i in range(5):
                on = i < nxt
                draw.circle(surf, col if on else theme.SURFACE_3, (38 + i * 16, 108), 4)
        if not self.started or self.run_t < 14:
            y = CY + 4
            a = 0.55 + 0.35 * math.sin(self.time * 4)
            draw_vtext(surf, "TAP TO SWAP LANES", (OX + 82, y), 14, theme.mix(theme.BG, theme.TEXT, a), anchor="midleft")
        if not self.started or self.run_t < 12:
            draw_text(surf, "Squares are collected by the orb of the same colour.", (WIDTH // 2, HEIGHT - 190), 16,
                      theme.TEXT_DIM, anchor="center")
            draw_text(surf, "Striped bars only hurt the orb of the same colour.", (WIDTH // 2, HEIGHT - 164), 16,
                      theme.TEXT_DIM, anchor="center")
        if not self.started:
            self.draw_prompt(surf, "Tap or press Space to start")

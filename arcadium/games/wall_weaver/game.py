"""Wall Weaver gameplay.

The ball runs sideways at constant speed and bounces off the field edges. A tap
reverses it. Walls fall from the top: their two halves slide in from the side
edges until only the gap remains. Orbs float between walls; collecting them in
a row builds a multiplier.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp, out_cubic
from ...gfx import draw, theme
from ...gfx.text import draw_text
from ...ui import hud
from ..base import GameScene

FIELD_W = 560
FX0 = (WIDTH - FIELD_W) // 2
FX1 = FX0 + FIELD_W
FIELD = pygame.Rect(FX0, 0, FIELD_W, HEIGHT)
PY = 540                     # fixed height of the ball
BALL_R = 14
WALL_H = 36
ACCENT = theme.TEAL
WALL_COL = theme.mix(theme.SURFACE_3, theme.BLUE, 0.28)
PITCHES = (1.0, 1.122, 1.26, 1.498, 1.682, 2.0)


class Wall:
    __slots__ = ("y", "cx", "gw", "age", "amp", "freq", "phase", "passed")

    def __init__(self, cx, gw, amp, freq):
        self.y = -WALL_H
        self.cx = cx
        self.gw = gw
        self.age = 0.0
        self.amp = amp
        self.freq = freq
        self.phase = random.uniform(0, math.tau)
        self.passed = False

    def gap_center(self):
        if not self.amp:
            return self.cx
        c = self.cx + self.amp * math.sin(self.phase + self.age * self.freq)
        return max(FX0 + self.gw / 2 + 12, min(FX1 - self.gw / 2 - 12, c))

    def rects(self):
        """Left and right wall segments; they grow in from the field edges while sliding."""
        s = out_cubic(clamp(self.age / 0.75))
        gc = self.gap_center()
        gl, gr = gc - self.gw / 2, gc + self.gw / 2
        wl = (gl - FX0) * s
        wr = (FX1 - gr) * s
        top = self.y - WALL_H / 2
        return pygame.Rect(FX0, top, wl, WALL_H), pygame.Rect(FX1 - wr, top, wr, WALL_H), gl, gr


class Orb:
    __slots__ = ("x", "y", "done")

    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.done = False


def _hit_rect(cx, cy, r, rect):
    nx = max(rect.left, min(cx, rect.right))
    ny = max(rect.top, min(cy, rect.bottom))
    return (cx - nx) ** 2 + (cy - ny) ** 2 < r * r


class WallWeaver(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.hard = mode == "Hard"
        self.started = False
        self.x = float(WIDTH // 2 - 90)
        self.vx = 0.0
        self.dir = 1
        self.squash = 0.0
        self.edge_flash = [0.0, 0.0]
        self.walls: list[Wall] = []
        self.orbs: list[Orb] = []
        self.walls_made = 0
        self.walls_passed = 0
        self.orbs_got = 0
        self.combo = 0
        self.best_combo = 0
        self.run_t = 0.0
        self.dist = 0.0
        self.spacing = 400.0
        self.scroll = 0.0
        self.flipped_once = False
        self.trail_cd = 0.0
        self.dead = False
        self.next_cx = float(WIDTH // 2 + random.choice((-70, 70)))
        self.hint_orb = Orb(WIDTH // 2 + 120, PY - 150)
        self.bg = self._build_bg()
        self.app.audio.warm("swap", "coin", "boom", "blip")

    # ------------------------------------------------------------------ helpers
    @property
    def mult(self):
        return 1 + min(4, self.combo // 3)

    def _params(self):
        n = self.walls_passed
        k = 1 - math.exp(-n / 35)
        if self.hard:
            return 250 + 300 * k, 260 - 100 * k, 1.6 - 0.6 * k, 400.0
        return 190 + 230 * k, 280 - 110 * k, 1.9 - 0.7 * k, 360.0

    def _build_bg(self):
        bg = pygame.Surface((WIDTH, HEIGHT))
        bg.blit(draw.vgradient((WIDTH, HEIGHT), theme.BG_2, theme.BG), (0, 0))
        panel = draw.vgradient((FIELD_W, HEIGHT), theme.SURFACE, theme.BG_2)
        bg.blit(panel, (FX0, 0))
        for k in range(1, 8):
            x = FX0 + FIELD_W * k // 8
            pygame.draw.line(bg, theme.LINE, (x, 0), (x, HEIGHT), 1)
        return bg

    # ------------------------------------------------------------------ spawning
    def _spawn_wall(self):
        v, gw, t_gap, _ = self._params()
        n = self.walls_made
        self.walls_made += 1
        if n == 0:
            gw = 340
        # reachable shift between consecutive gaps at the current pace
        reach = 0.5 * self._params()[3] * (self.spacing / max(v, 1))
        cx = self.next_cx
        lo, hi = FX0 + gw / 2 + 16, FX1 - gw / 2 - 16
        nxt = cx + random.uniform(-reach, reach)
        if abs(nxt - cx) < 60:
            nxt = cx + math.copysign(60, random.choice((-1, 1)))
        self.next_cx = max(lo, min(hi, nxt))
        amp = 0.0
        if self.hard and n >= 6:
            amp = min(70.0, 20 + n * 2.0)
        elif not self.hard and n >= 15:
            amp = min(40.0, 14 + (n - 15))
        wall = Wall(max(lo, min(hi, cx)), gw, amp, random.uniform(0.9, 1.5))
        self.walls.append(wall)
        # an orb halfway to the following wall, roughly along the route between the two gaps
        if n >= 1:
            ox = wall.cx + (self.next_cx - wall.cx) * random.uniform(0.3, 0.8)
            ox = max(FX0 + 40, min(FX1 - 40, ox))
            self.orbs.append(Orb(ox, -WALL_H - self.spacing * 0.5))

    # ------------------------------------------------------------------ events
    def _set_dir(self, d):
        if d == self.dir:
            return
        self.dir = d
        self.squash = 1.0
        self.flipped_once = True
        self.audio.play("swap", 0.5, pitch=1.0 if d > 0 else 0.84)
        self.particles.emit(self.x, PY, 1, theme.WHITE, speed=(0, 0), life=(0.3, 0.3), size=(18, 18), kind="ring")
        self.particles.sparks(self.x, PY, ACCENT, 8, direction=0 if d > 0 else 180, spread=50, power=0.7)

    def _score_trophies(self):
        if self.hard and self.score >= 250:
            self.unlock("hard_250")

    def _collect(self, orb):
        orb.done = True
        self.orbs_got += 1
        self.combo += 1
        self.best_combo = max(self.best_combo, self.combo)
        gain = 2 * self.mult
        self.score += gain
        if self.combo >= 5:
            self.unlock("orb_chain")
        self._score_trophies()
        self.particles.burst(orb.x, orb.y, theme.WHITE, 12, 0.8, colors=[theme.WHITE, ACCENT, theme.AMBER])
        self.floaters.add(orb.x, orb.y - 30, f"+{gain}", theme.AMBER if self.mult > 1 else theme.WHITE, 20 + self.mult * 2)
        self.audio.play("coin", 0.7, pitch=PITCHES[(self.combo - 1) % 6])
        self.shake.add(0.03)
        if self.combo % 3 == 0:
            self.floaters.add(self.x, PY - 70, f"Combo x{self.mult}", theme.AMBER, 22, 1.0, 40)
            self.flash.trigger(ACCENT, 0.1)

    def _die(self):
        self.dead = True
        self.hitstop(0.09)
        self.shake.add(0.6)
        self.flash.trigger(theme.RED, 0.3)
        self.particles.burst(self.x, PY, theme.WHITE, 22, 1.2, colors=[theme.WHITE, ACCENT, theme.RED])
        self.audio.play("boom")
        self.audio.play("hurt", 0.5)
        self.game_over(stats=[("Walls passed", self.walls_passed), ("Orbs", self.orbs_got),
                              ("Best combo", self.best_combo), ("Time", f"{int(self.run_t)}s")])

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.frozen:
            return
        self.squash = damp(self.squash, 0.0, 9, dt)
        for i in (0, 1):
            self.edge_flash[i] = damp(self.edge_flash[i], 0.0, 6, dt)
        if self.dead:
            return
        inp = self.input
        tapped = inp.tap() or inp.pressed("down")
        if not self.started:
            # idle demo: the ball cruises slowly side to side until the first input
            self.scroll += 60 * dt
            self.x += self.dir * 110 * dt
            if self.x > FX1 - 150 or self.x < FX0 + 150:
                self.dir = -self.dir
            if tapped:
                self.started = True
                self.vx = self.dir * 200
                self.audio.play("pickup", 0.5)
            return
        v, _, _, speed_x = self._params()
        if tapped:
            self._set_dir(-self.dir)
        if inp.pressed("left"):
            self._set_dir(-1)
        if inp.pressed("right"):
            self._set_dir(1)
        self.run_t += dt
        self.vx = damp(self.vx, self.dir * speed_x, 16, dt)
        self.x += self.vx * dt
        lo, hi = FX0 + BALL_R, FX1 - BALL_R
        if self.x < lo or self.x > hi:
            side = 0 if self.x < lo else 1
            self.x = max(lo, min(hi, self.x))
            self.dir = 1 if side == 0 else -1
            self.vx = self.dir * abs(self.vx) * 0.6
            self.edge_flash[side] = 1.0
            self.squash = 0.6
            self.audio.play("tick", 0.4, cooldown=0.08)
            self.particles.sparks(self.x, PY, ACCENT, 6, direction=0 if side == 0 else 180, spread=60, power=0.6)
        # world scroll
        move = v * dt
        self.scroll += move
        self.dist += move
        self.spacing = v * self._params()[2]
        first_delay = 1.0 * v if self.walls_made == 0 else self.spacing
        if self.dist >= first_delay:
            self.dist = 0.0
            self._spawn_wall()
        self.trail_cd -= dt
        if self.trail_cd <= 0:
            self.trail_cd = 0.03
            self.particles.emit(self.x, PY, 1, ACCENT, speed=(5, 20), life=(0.22, 0.32), size=(4, 6), drag=0)
        self._step_world(dt, move)

    def _step_world(self, dt, move):
        for w in self.walls:
            w.y += move
            w.age += dt
            left, right, gl, gr = w.rects()
            if _hit_rect(self.x, PY, BALL_R - 2, left) or _hit_rect(self.x, PY, BALL_R - 2, right):
                self._die()
                return
            if not w.passed and w.y - WALL_H / 2 > PY + BALL_R:
                w.passed = True
                self.walls_passed += 1
                self.score += 1
                self.unlock("first_gap")
                if self.walls_passed >= 30:
                    self.unlock("wall_runner")
                self._score_trophies()
                self.audio.play("blip", 0.25, cooldown=0.05)
                # a near squeeze through a gap earns a flourish
                if min(abs(self.x - gl), abs(gr - self.x)) < BALL_R + 10 and w.age > 1.0:
                    self.floaters.add(self.x, PY - 40, "Close", theme.TEXT_DIM, 14, 0.6, 30)
        self.walls = [w for w in self.walls if w.y < HEIGHT + WALL_H]
        for o in self.orbs:
            o.y += move
            if o.done:
                continue
            if (o.x - self.x) ** 2 + (o.y - PY) ** 2 < (BALL_R + 13) ** 2:
                self._collect(o)
            elif o.y > PY + 40:
                o.done = True
                if self.combo >= 3:
                    self.floaters.add(o.x, PY + 10, "Missed", theme.TEXT_DIM, 14, 0.7)
                self.combo = 0
        self.orbs = [o for o in self.orbs if not o.done and o.y < HEIGHT + 30]

    # ------------------------------------------------------------------ drawing
    def _draw_wall(self, surf, w, sx, sy):
        left, right, gl, gr = w.rects()
        left.move_ip(sx, sy)
        right.move_ip(sx, sy)
        for rc, edge_x in ((left, left.right), (right, right.left)):
            if rc.w < 3:
                continue
            pygame.draw.rect(surf, WALL_COL, rc, border_radius=9)
            pygame.draw.rect(surf, theme.mix(WALL_COL, theme.WHITE, 0.3), (rc.x + 4, rc.y + 3, rc.w - 8, 3), border_radius=2)
            pygame.draw.rect(surf, theme.mix(theme.BG, WALL_COL, 0.5), rc, 2, border_radius=9)
            draw.glow(surf, (edge_x, rc.centery), 30, ACCENT, 0.3)
            pygame.draw.line(surf, ACCENT, (edge_x, rc.y + 4), (edge_x, rc.bottom - 4), 3)
        # chevrons over the gap so the opening reads from afar
        gc = (gl + gr) / 2 + sx
        if w.y < PY - 100:
            a = 0.5 + 0.3 * math.sin(self.time * 6)
            col = theme.mix(theme.BG, ACCENT, a)
            for dx in (-14, 0, 14):
                pts = [(gc + dx - 5, w.y + sy + 36), (gc + dx, w.y + sy + 42), (gc + dx + 5, w.y + sy + 36)]
                pygame.draw.lines(surf, col, False, pts, 2)

    def draw(self, surf):
        sx, sy = self.shake.offset
        surf.blit(self.bg, (0, 0))
        off = self.scroll % 80
        for y in range(-80, HEIGHT + 80, 80):
            pygame.draw.line(surf, theme.LINE, (FX0, y + off), (FX1, y + off), 1)
        for i, x in enumerate((FX0, FX1)):
            f = self.edge_flash[i]
            col = theme.mix(theme.shade(ACCENT, 0.6), theme.WHITE, f)
            pygame.draw.line(surf, col, (x + sx, 0), (x + sx, HEIGHT), 3 + int(3 * f))
            draw.glow(surf, (x + sx, PY), 80, ACCENT, 0.12 + 0.3 * f)
        for w in self.walls:
            self._draw_wall(surf, w, sx, sy)
        orbs = self.orbs if self.started else [self.hint_orb]
        for o in orbs:
            bob = math.sin(self.time * 4 + o.x) * 2
            draw.glow(surf, (o.x + sx, o.y + sy + bob), 26, theme.WHITE, 0.4)
            draw.circle(surf, theme.WHITE, (o.x + sx, o.y + sy + bob), 9 + math.sin(self.time * 6 + o.x))
            draw.circle(surf, theme.mix(theme.WHITE, ACCENT, 0.5), (o.x + sx, o.y + sy + bob), 9, 2)
        if not self.dead:
            self._draw_ball(surf, sx, sy)
        self.draw_fx(surf)
        self._draw_hud(surf)

    def _draw_ball(self, surf, sx, sy):
        r = BALL_R * (1 + 0.25 * self.squash)
        bx, by = self.x + sx, PY + sy
        draw.glow(surf, (bx, by), 34, ACCENT, 0.5)
        draw.circle(surf, theme.WHITE, (bx, by), r)
        draw.circle(surf, theme.mix(ACCENT, theme.WHITE, 0.3), (bx, by), r, 3)
        # arrow ahead of the ball shows where it is heading
        d = self.dir
        ax = bx + d * (r + 12 + 2 * math.sin(self.time * 10))
        pts = [(ax - d * 6, by - 6), (ax + d * 2, by), (ax - d * 6, by + 6)]
        pygame.draw.polygon(surf, theme.mix(ACCENT, theme.WHITE, 0.5), pts)

    def _draw_hud(self, surf):
        stats = [("Combo", f"x{self.mult}"), ("Walls", self.walls_passed)]
        self.draw_side_panels(surf, FIELD, stats)
        if self.combo >= 2:
            # progress towards the next multiplier step; the multiplier itself is in the side panel
            col = theme.AMBER if self.mult > 1 else theme.TEXT
            tile = hud.tile(surf, pygame.Rect(FX0 + 16, 16, 76, 28))
            nxt = self.combo % 3
            for i in range(3):
                draw.circle(surf, col if i < nxt else theme.SURFACE_3, (tile.x + 20 + i * 18, tile.centery), 4)
        if not self.started:
            a = 0.55 + 0.35 * math.sin(self.time * 4)
            draw_text(surf, "Tap to reverse", (max(FX0 + 90, min(FX1 - 90, self.x)), PY + 46), 14,
                      theme.mix(theme.BG, theme.TEXT_DIM, a), anchor="center")
            self.draw_prompt(surf, "Tap or press Space to start", y=HEIGHT - 70)

"""Tile Rush gameplay: hop across a crumbling board toward the star tile."""

from __future__ import annotations

import math
import random
from collections import deque

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp, lerp_color, out_back
from ...gfx import draw, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_vtext
from ...ui import hud
from ..base import GameScene
from . import art

COLS, ROWS, TS = 9, 6, 80
TILE = TS - 8
BOARD = pygame.Rect((WIDTH - COLS * TS) // 2, 134, COLS * TS, ROWS * TS)
HOP_TIME = 0.14
HOLE_LIFE = 4.2          # a pit grows back on its own so nobody gets trapped for good
FALL_TIME = 0.3

FLOOR, HOLE, TARGET, BLOCK = range(4)

# Sweeper layouts per level (level 1 is hazard free): (col, row, arms, reach in tiles, angular speed)
LEVELS = [
    [(4, 2, 1, 2.5, 0.9)],
    [(4, 2, 2, 2.5, 0.95)],
    [(2, 2, 1, 2.4, 1.0), (6, 3, 1, 2.4, -1.0)],
    [(2, 3, 2, 2.2, 1.05), (6, 2, 2, 2.2, -1.05)],
    [(4, 2, 3, 2.7, 1.1)],
    [(1, 3, 2, 2.3, 1.25), (4, 2, 2, 2.3, -1.25), (7, 2, 2, 2.3, 1.25)],
]

_DOT_UNITS = [(math.cos(i * math.tau / 44), math.sin(i * math.tau / 44)) for i in range(44)]


class Sweeper:
    """A spinning blade bar anchored on a hub tile."""

    __slots__ = ("gx", "gy", "arms", "reach", "omega", "angle", "warm")

    def __init__(self, gx, gy, arms, reach, omega, warm):
        self.gx, self.gy = gx, gy
        self.arms = arms
        self.reach = reach
        self.omega = omega
        self.angle = random.uniform(0, math.tau)
        self.warm = warm        # seconds until the blades are live

    @property
    def pivot(self):
        return centre(self.gx, self.gy)

    def tips(self):
        px, py = self.pivot
        r = self.reach * TS
        return [(px + math.cos(self.angle + i * math.tau / self.arms) * r,
                 py + math.sin(self.angle + i * math.tau / self.arms) * r) for i in range(self.arms)]


def centre(gx, gy):
    return BOARD.x + gx * TS + TS / 2, BOARD.y + gy * TS + TS / 2


def cell_at(pos):
    if not BOARD.collidepoint(pos):
        return None
    return (pos[0] - BOARD.x) // TS, (pos[1] - BOARD.y) // TS


def _seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    t = ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(p[0] - (ax + dx * t), p[1] - (ay + dy * t))


class TileRush(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        n = COLS * ROWS
        self.state = [FLOOR] * n
        self.age = [9.0] * n            # seconds since the tile last changed (drives animations)
        self.life = [0.0] * n           # remaining time of a pit
        self.nudge = [0.0] * n          # little shake when a move is refused
        self.gx, self.gy = 1, ROWS // 2
        self.hop = None                 # [from, to, progress]
        self.path: list[tuple[int, int]] = []
        self.buffer = None
        self.buffer_t = 0.0
        self.face = (1, 0)
        self.squash = 0.0
        self.stand_t = 0.0
        self.started = False
        self.dead = False
        self.fall_t = 0.0
        self.death = ""
        self.targets = 0
        self.level = 1
        self.streak = 0
        self.best_streak = 0
        self.hops = 0
        self.rush_t = 0.0
        self.par = 5.0
        self.target = (0, 0)
        self.sweepers: list[Sweeper] = []
        self.intro = 0.0
        self.regrow_cd = 0.0
        self.bg = self._make_background()
        self.hover = None
        self._spawn_target(first=True)
        self.app.audio.warm("bounce", "step", "coin", "drop", "error")

    @staticmethod
    def _make_background():
        """Backdrop, shadow and board plate never change, so they are baked into one surface."""
        bg = pygame.Surface((WIDTH, HEIGHT))
        Backdrop(colors=(theme.TEAL, theme.BLUE, theme.VIOLET), seed=21).draw(bg, motion=False)
        plate = BOARD.inflate(28, 28)
        draw.shadow(bg, plate, 24, 24, (0, 10), 150)
        draw.round_rect(bg, plate, (*theme.BG_2, 245), theme.RADIUS_L)
        return bg

    # ------------------------------------------------------------------ board helpers
    @staticmethod
    def idx(gx, gy):
        return gy * COLS + gx

    @staticmethod
    def inside(gx, gy):
        return 0 <= gx < COLS and 0 <= gy < ROWS

    @property
    def dwell(self) -> float:
        return max(3.4, 5.0 - 0.2 * (self.level - 1))

    def _bfs(self, start, passable):
        """Distances (and parents) from ``start`` over tiles accepted by ``passable``."""
        dist = {start: 0}
        parent = {}
        q = deque([start])
        while q:
            c = q.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (c[0] + dx, c[1] + dy)
                if n in dist or not self.inside(*n) or not passable(self.state[self.idx(*n)]):
                    continue
                dist[n] = dist[c] + 1
                parent[n] = c
                q.append(n)
        return dist, parent

    def _spawn_target(self, first=False):
        start = (self.gx, self.gy)
        dist, _ = self._bfs(start, lambda s: s != BLOCK)
        lo, hi = (3, 4) if first else (3, min(10, 4 + self.level))
        cands = [c for c, d in dist.items() if lo <= d <= hi and c != self.target]
        if not cands:
            cands = [c for c, d in dist.items() if d >= 2]
        self.target = random.choice(cands)
        i = self.idx(*self.target)
        self.state[i] = TARGET
        self.age[i] = 0.0
        d = dist[self.target]
        self.par = 1.6 + d * 0.75 + (1.2 if self.level > 1 else 0.0)
        self.rush_t = 0.0

    def _apply_level(self):
        for sw in self.sweepers:
            i = self.idx(sw.gx, sw.gy)
            if self.state[i] == BLOCK:
                self.state[i] = FLOOR
                self.age[i] = 0.0
        self.sweepers = []
        if self.level < 2:
            return
        cfg = LEVELS[min(self.level - 2, len(LEVELS) - 1)]
        boost = 1.0 + 0.07 * max(0, self.level - 2 - len(LEVELS) + 1)
        for gx, gy, arms, reach, omega in cfg:
            while (gx, gy) in ((self.gx, self.gy), self.target) or (
                    self.hop and (gx, gy) == tuple(self.hop[1])):
                gx = (gx + 1) % COLS
            self.sweepers.append(Sweeper(gx, gy, arms, reach, omega * boost, 1.8))
            i = self.idx(gx, gy)
            self.state[i] = BLOCK
            self.age[i] = 0.0
            self.path = [c for c in self.path if c != (gx, gy)]

    # ------------------------------------------------------------------ movement
    def _bump(self, gx, gy):
        if self.inside(gx, gy):
            self.nudge[self.idx(gx, gy)] = 0.25
        self.app.audio.play("error", 0.4, cooldown=0.1)
        self.shake.add(0.05)

    def _begin_hop(self, dx, dy) -> bool:
        nx, ny = self.gx + dx, self.gy + dy
        if not self.inside(nx, ny) or self.state[self.idx(nx, ny)] == BLOCK:
            self._bump(nx, ny)
            self.path.clear()
            return False
        origin = self.idx(self.gx, self.gy)
        if self.state[origin] in (FLOOR, HOLE):      # the tile we leave is gone for a while
            self.state[origin] = HOLE
            # it must grow back before the stand-still timer runs out, or a boxed-in player has no way out
            self.life[origin] = min(HOLE_LIFE, self.dwell - 0.6)
            self.age[origin] = 0.0
            ox, oy = centre(self.gx, self.gy)
            self.particles.emit(ox, oy, 7, theme.SURFACE_3, speed=(30, 120), life=(0.35, 0.6), size=(3, 6),
                                kind="square", gravity=420, drag=1.5, spin=(-300, 300))
        self.hop = [(self.gx, self.gy), (nx, ny), 0.0]
        self.face = (dx, dy)
        self.hops += 1
        self.stand_t = 0.0
        if not self.started:
            self.started = True
            self.rush_t = 0.0
        pitch = 1.0 + min(self.streak, 10) * 0.03
        self.app.audio.play("bounce", 0.5, pitch=pitch)
        self.app.audio.play("drop", 0.18, pitch=1.4, cooldown=0.08)
        return True

    def _want(self, dx, dy):
        self.path.clear()
        if self.hop:
            self.buffer = (dx, dy)
            self.buffer_t = 0.22
        else:
            self._begin_hop(dx, dy)

    def _click(self, pos):
        cell = cell_at(pos)
        if cell is None:
            return
        start = tuple(self.hop[1]) if self.hop else (self.gx, self.gy)
        if cell == start:
            return
        s = self.state[self.idx(*cell)]
        if s in (HOLE, BLOCK):
            self._bump(*cell)
            return
        _, parent = self._bfs(start, lambda st: st in (FLOOR, TARGET))
        if cell not in parent:
            self._bump(*cell)
            return
        steps = [cell]
        while parent[steps[-1]] != start:
            steps.append(parent[steps[-1]])
        steps.reverse()
        self.path = steps
        self.buffer = None
        if not self.hop:
            self._next_step()

    def _next_step(self):
        """Take the next queued step (from a clicked path or a buffered key)."""
        if self.buffer is not None:
            dx, dy = self.buffer
            self.buffer = None
            self._begin_hop(dx, dy)
        elif self.path:
            nx, ny = self.path[0]
            if self.state[self.idx(nx, ny)] in (HOLE, BLOCK) or abs(nx - self.gx) + abs(ny - self.gy) != 1:
                self.path.clear()
                return
            self.path.pop(0)
            self._begin_hop(nx - self.gx, ny - self.gy)

    def _land(self):
        self.gx, self.gy = self.hop[1]
        self.hop = None
        self.stand_t = 0.0
        self.squash = 1.0
        i = self.idx(self.gx, self.gy)
        x, y = centre(self.gx, self.gy)
        if self.state[i] == HOLE:
            self._die("fall", x, y)
            return
        self.particles.emit(x, y + 14, 5, theme.TEXT_DIM, speed=(30, 90), angle=(200, 340), life=(0.2, 0.4),
                            size=(2, 4), drag=3.0)
        self.app.audio.play("step", 0.45, cooldown=0.03)
        if self.state[i] == TARGET:
            self._collect(x, y)
        self._next_step()

    def _collect(self, x, y):
        bonus = max(0, math.ceil(10 * (1 - self.rush_t / self.par)))
        self.streak = self.streak + 1 if bonus > 0 else 1
        self.best_streak = max(self.best_streak, self.streak)
        points = 10 + bonus + min(self.streak - 1, 10)
        self.score += points
        self.targets += 1
        self.unlock("first_star")
        if self.streak >= 8:
            self.unlock("on_a_roll")
        if self.score >= 400:
            self.unlock("score_400")
        i = self.idx(self.gx, self.gy)
        self.state[i] = FLOOR
        self.age[i] = 0.0
        self.floaters.add(x, y - 38, f"+{points}", theme.WHITE, 24)
        if bonus >= 7:
            self.floaters.add(x, y - 74, "Rush!", theme.AMBER, 16, 0.9, 40)
        self.particles.burst(x, y, theme.AMBER, 16, 0.9, colors=[theme.AMBER, theme.WHITE, theme.TEAL])
        self.particles.emit(x, y, 1, theme.AMBER, speed=(0, 0), life=(0.5, 0.5), size=(10, 10), end_size=6.0,
                            kind="ring")
        self.app.audio.play("coin", 0.8, pitch=1.0 + min(self.streak, 12) * 0.04)
        self.shake.add(0.06)
        # the whole floor rebuilds in a wave that starts at the star
        for j in range(COLS * ROWS):
            if self.state[j] == HOLE:
                d = abs(j % COLS - self.gx) + abs(j // COLS - self.gy)
                self.life[j] = min(self.life[j], 0.15 + d * 0.06)
        self.regrow_cd = 0.0
        old_level = self.level
        self.level = 1 + self.targets // 3
        if self.level != old_level:
            self._level_up()
        self._spawn_target()

    def _level_up(self):
        if self.level >= 5:
            self.unlock("blade_dancer")
        self._apply_level()
        self.app.audio.play("powerup", 0.6)
        self.flash.trigger(theme.TEAL, 0.22)
        cx = WIDTH // 2
        self.floaters.add(cx, BOARD.y - 20, f"Level {self.level}", theme.WHITE, 26, 1.4, 24)
        if self.sweepers:
            self.floaters.add(cx, BOARD.y + 12, "Blades arming", theme.PINK, 14, 1.4, 24)

    def _die(self, kind, x, y):
        self.dead = True
        self.death = kind
        self.hop = None
        self.path.clear()
        if kind == "fall":
            self.shake.add(0.3)
            self.particles.emit(x, y, 10, theme.SURFACE_3, speed=(40, 160), life=(0.4, 0.8), size=(3, 6),
                                kind="square", gravity=500, drag=1.5, spin=(-400, 400))
            self.app.audio.play("drop", 0.8, pitch=0.7)
            self.app.audio.play("hurt", 0.5)
        else:
            self.hitstop(0.08)
            self.shake.add(0.6)
            self.flash.trigger(theme.RED, 0.3)
            self.particles.burst(x, y, theme.WHITE, 22, 1.2, colors=[theme.CYAN, theme.PINK, theme.WHITE])
            self.app.audio.play("boom", 0.9)
        self.game_over(stats=[("Stars", self.targets), ("Best streak", self.best_streak), ("Level", self.level),
                              ("Hops", self.hops)])

    # ------------------------------------------------------------------ frame
    def player_pos(self):
        """Ground position of the hopper and the hop height."""
        if self.hop:
            (ax, ay), (bx, by), t = self.hop
            k = t * t * (3 - 2 * t)
            a, b = centre(ax, ay), centre(bx, by)
            return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, math.sin(math.pi * t) * 20
        x, y = centre(self.gx, self.gy)
        return x, y, 0.0

    def update(self, dt):
        super().update(dt)
        self.intro += dt
        self._tiles(dt)
        for sw in self.sweepers:
            sw.angle += sw.omega * dt
            if sw.warm > 0:
                sw.warm -= dt
                if sw.warm <= 0:
                    self.app.audio.play("zap", 0.4)
        self.squash = damp(self.squash, 0.0, 14, dt)
        if self.dead:
            self.fall_t += dt
            return
        if self.frozen:
            return

        inp = self.input
        for name, d in (("left", (-1, 0)), ("right", (1, 0)), ("up", (0, -1)), ("down", (0, 1))):
            if inp.pressed(name):
                self._want(*d)
        if inp.clicked(1):
            self._click(inp.mouse_pos)
        self.hover = cell_at(inp.mouse_pos) if inp.last_device == "mouse" else None
        if self.buffer is not None:
            self.buffer_t -= dt
            if self.buffer_t <= 0:
                self.buffer = None

        if self.hop:
            self.hop[2] += dt / HOP_TIME
            if self.hop[2] >= 1.0:
                self.hop[2] = 1.0
                self._land()
                if self.dead:
                    return
        if self.started:
            self.rush_t += dt
            if not self.hop:
                self.stand_t += dt
                limit = self.dwell
                if self.stand_t > limit:
                    x, y = centre(self.gx, self.gy)
                    self._die("fall", x, y)
                    return
                if self.stand_t > limit * 0.6:
                    self.app.audio.play("tick", 0.25, pitch=1.0 + self.stand_t / limit * 0.6,
                                        cooldown=0.35 if self.stand_t < limit * 0.8 else 0.18)
        px, py, _ = self.player_pos()
        for sw in self.sweepers:
            if sw.warm > 0:
                continue
            pv = sw.pivot
            for tip in sw.tips():
                if _seg_dist((px, py), pv, tip) < 20:
                    self._die("blade", px, py)
                    return

    def _tiles(self, dt):
        self.regrow_cd -= dt
        for i in range(COLS * ROWS):
            self.age[i] += dt
            if self.nudge[i] > 0:
                self.nudge[i] = max(0.0, self.nudge[i] - dt)
            if self.state[i] == HOLE:
                self.life[i] -= dt
                if self.life[i] <= 0:
                    self.state[i] = FLOOR
                    self.age[i] = 0.0
                    x, y = centre(i % COLS, i // COLS)
                    self.particles.emit(x, y, 3, theme.TEAL, speed=(10, 60), life=(0.3, 0.55), size=(2, 3.5),
                                        drag=2.0, glow=True)
                    if self.regrow_cd <= 0:
                        self.regrow_cd = 0.12
                        self.app.audio.play("pop", 0.18, pitch=1.3)

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        ox, oy = self.shake.offset
        surf.blit(self.bg, (0, 0))

        mouse_cell = self.hover
        for gy in range(ROWS):
            for gx in range(COLS):
                self._draw_tile(surf, gx, gy, ox, oy)
        if mouse_cell is not None and not self.dead:
            s = self.state[self.idx(*mouse_cell)]
            col = theme.TEAL if s in (FLOOR, TARGET) else theme.RED
            r = pygame.Rect(BOARD.x + mouse_cell[0] * TS + 4, BOARD.y + mouse_cell[1] * TS + 4, TILE, TILE)
            draw.outline_rect(surf, r.move(ox, oy), col, TILE // 6, 3)
        if self.path:
            for gx, gy in self.path:
                x, y = centre(gx, gy)
                draw.circle(surf, theme.mix(theme.TEAL, theme.WHITE, 0.4), (x + ox, y + oy), 5)

        # sweepers
        for sw in self.sweepers:
            self._draw_sweeper(surf, sw, ox, oy)
        if not self.dead or self.death == "fall":
            self._draw_player(surf, ox, oy)
        self.draw_fx(surf, (ox, oy))
        self._draw_hud(surf)

    def _draw_tile(self, surf, gx, gy, ox, oy):
        i = self.idx(gx, gy)
        s = self.state[i]
        age = self.age[i]
        x = BOARD.x + gx * TS + 4 + ox
        y = BOARD.y + gy * TS + 4 + oy
        # tiles pop in at the start and shake a little when a move is refused
        if self.intro < 0.9:
            k = clamp((self.intro - (gx + gy) * 0.035) / 0.3)
            if k < 1:
                size = max(2, int(TILE * out_back(k)))
                if k > 0:
                    img = pygame.transform.scale(art.floor(TILE, (gx + gy) % 2 == 0), (size, size))
                    surf.blit(img, (x + (TILE - size) // 2, y + (TILE - size) // 2))
                return
        if self.nudge[i] > 0:
            x += int(math.sin(self.nudge[i] * 60) * 4)
        if s == HOLE:
            surf.blit(art.hole(TILE), (x, y))
            if age < FALL_TIME:                      # the floor drops away
                k = age / FALL_TIME
                size = max(2, int(TILE * (1 - 0.45 * k)))
                img = pygame.transform.scale(art.floor(TILE, (gx + gy) % 2 == 0), (size, size))
                img.set_alpha(int(255 * (1 - k)))
                surf.blit(img, (x + (TILE - size) // 2, y + (TILE - size) // 2 + int(10 * k)))
            if self.life[i] < 1.0:                   # about to grow back
                a = 0.5 + 0.5 * math.sin(self.time * 18)
                g = art.ghost(TILE)
                g.set_alpha(int(90 + 160 * a))
                surf.blit(g, (x, y))
            return
        if s == FLOOR:
            tile = art.floor(TILE, (gx + gy) % 2 == 0)
            if age < 0.3:                            # regrow pop
                k = out_back(clamp(age / 0.3))
                size = max(2, int(TILE * k))
                surf.blit(pygame.transform.scale(tile, (size, size)), (x + (TILE - size) // 2, y + (TILE - size) // 2))
            else:
                surf.blit(tile, (x, y))
            if (gx, gy) == (self.gx, self.gy) and self.started and not self.hop and not self.dead:
                prog = self.stand_t / self.dwell
                if prog > 0.45:
                    stage = 1 if prog < 0.75 else 2
                    shake = int(math.sin(self.time * 50) * (1 + 2 * prog)) if prog > 0.75 else 0
                    surf.blit(art.cracks(TILE, stage), (x + shake, y))
        elif s == TARGET:
            pulse = 0.5 + 0.5 * math.sin(self.time * 5)
            draw.glow(surf, (x + TILE / 2, y + TILE / 2), 44, theme.AMBER, 0.3 + 0.2 * pulse)
            k = out_back(clamp(age / 0.35))
            if k < 1:
                size = max(2, int(TILE * k))
                surf.blit(pygame.transform.scale(art.target(TILE), (size, size)),
                          (x + (TILE - size) // 2, y + (TILE - size) // 2))
            else:
                surf.blit(art.target(TILE), (x, y + int(math.sin(self.time * 4 + gx) * 1.5)))
        elif s == BLOCK:
            surf.blit(art.block(TILE), (x, y))

    def _draw_sweeper(self, surf, sw, ox, oy):
        px, py = sw.pivot
        px, py = px + ox, py + oy
        live = sw.warm <= 0
        # a dotted ring shows how far the blades reach
        ring = theme.mix(theme.SURFACE_3, theme.PINK, 0.55 if live else 0.25)
        r = sw.reach * TS
        for ux, uy in _DOT_UNITS:
            x, y = px + ux * r, py + uy * r
            if BOARD.left - 14 < x < BOARD.right + 14 and BOARD.top - 14 < y < BOARD.bottom + 14:
                pygame.draw.circle(surf, ring, (x, y), 2)
        blink = live or int(self.time * 10) % 2 == 0
        for tx, ty in sw.tips():
            tx, ty = tx + ox, ty + oy
            if live:
                draw.line(surf, theme.mix(theme.BG, theme.RED, 0.55), (px, py), (tx, ty), 18)
                draw.line(surf, theme.mix(theme.PINK, theme.WHITE, 0.15), (px, py), (tx, ty), 10)
                draw.line(surf, theme.mix(theme.PINK, theme.WHITE, 0.7), (px, py), (tx, ty), 3)
                draw.glow(surf, (tx, ty), 28, theme.PINK, 0.4)
                draw.circle(surf, theme.WHITE, (tx, ty), 8)
                draw.circle(surf, theme.PINK, (tx, ty), 8, 3)
            elif blink:
                n = 10
                for k in range(1, n + 1):
                    pygame.draw.circle(surf, theme.mix(theme.SURFACE_3, theme.PINK, 0.6),
                                       (px + (tx - px) * k / n, py + (ty - py) * k / n), 3, 1)
        draw.circle(surf, theme.mix(theme.PINK, theme.WHITE, 0.4), (px, py), 12)
        draw.circle(surf, theme.BG, (px, py), 5)

    def _draw_player(self, surf, ox, oy):
        px, py, h = self.player_pos()
        px += ox
        py += oy
        k = 1.0
        if self.dead and self.death == "fall":
            k = max(0.0, 1.0 - self.fall_t * 2.6)
            if k <= 0:
                return
        # shadow stays on the ground and shrinks while the hopper is in the air
        sw = int(40 * (1 - 0.3 * h / 20) * k) // 4 * 4
        if sw > 4:
            sh = art.shadow(sw)
            surf.blit(sh, sh.get_rect(center=(round(px), round(py + 16))))
        bob = 0 if (self.hop or self.dead) else math.sin(self.time * 3.2) * 1.5
        sq = self.squash
        sx = (1 + 0.2 * sq) * k
        sy = (1 - 0.22 * sq + (0.1 * math.sin(math.pi * self.hop[2]) if self.hop else 0)) * k
        sprite = art.hopper(46)
        w, hgt = sprite.get_size()
        img = pygame.transform.smoothscale(sprite, (max(2, int(w * sx)), max(2, int(hgt * sy))))
        cy = py - h - 4 + bob + (hgt - img.get_height()) / 2
        draw.glow(surf, (px, cy), 38, theme.CYAN, 0.3 * k)
        surf.blit(img, img.get_rect(center=(round(px), round(cy))))
        # eyes look where the hopper is heading
        fx, fy = self.face
        for ex in (-8, 8):
            c = (px + ex * sx + fx * 2, cy - 2 * sy + fy * 2)
            pygame.draw.circle(surf, theme.WHITE, c, max(2, 6 * sx))
            pygame.draw.circle(surf, theme.TEXT_DARK, (c[0] + fx * 2, c[1] + fy * 2), max(1, 3 * sx))
        # standing too long: a shrinking ring around the feet
        if self.started and not self.hop and not self.dead:
            prog = self.stand_t / self.dwell
            if prog > 0.45:
                col = lerp_color(theme.AMBER, theme.RED, clamp((prog - 0.45) / 0.45))
                rect = pygame.Rect(0, 0, 60, 60)
                rect.center = (px, py + 4)
                pygame.draw.arc(surf, col, rect, math.pi / 2, math.pi / 2 + math.tau * (1 - prog), 4)

    def _draw_hud(self, surf):
        self.draw_side_panels(surf, BOARD, [("Level", self.level), ("Streak", f"x{self.streak}")])
        if self.started and not self.dead:
            bonus = max(0, math.ceil(10 * (1 - self.rush_t / self.par)))
            frac = clamp(1 - self.rush_t / self.par)
            bar = pygame.Rect(0, 0, 360, 8)
            bar.midtop = (WIDTH // 2, 84)
            hud.bar(surf, bar, frac, color=lerp_color(theme.ORANGE, theme.LIME, frac))
            draw_vtext(surf, f"Rush bonus +{bonus}", (WIDTH // 2, 62), 14, theme.TEXT if bonus else theme.TEXT_DIM,
                       anchor="center", weight=1.1)
        if not self.started:
            self.draw_prompt(surf, "Arrow keys or click a tile to start", HEIGHT - 50)

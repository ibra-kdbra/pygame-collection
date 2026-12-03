"""Twofold gameplay: slide the whole board, merge equal tiles, reach the goal tile and beyond."""

from __future__ import annotations

import math
import random

import pygame

from ...config import WIDTH
from ...core.soundspec import midi_to_freq
from ...core.tween import clamp, damp, lerp, out_back, out_cubic
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_vtext, measure
from ..base import GameScene
from . import art
from . import logic as L

BOARD_PX = 480
BX = (WIDTH - BOARD_PX) // 2
BY = 150
BOARD = pygame.Rect(BX, BY, BOARD_PX, BOARD_PX)
PANEL = BOARD.inflate(28, 28)

SLIDE_T = 0.11              # seconds a slide takes; the next queued move waits for it
POP_T = 0.24
MODES = {"4x4": 4, "5x5": 5, "6x6": 6}
GAPS = {4: 12, 5: 10, 6: 8}
START_TILES = {4: 2, 5: 3, 6: 4}
SPAWNS = {4: 1, 5: 1, 6: 2}          # a 6x6 board needs two new tiles per move to stay tense
P_FOUR = {4: 0.10, 5: 0.12, 6: 0.14}
UNDOS = 3
NOTES = [60, 62, 64, 67, 69, 72, 74, 76, 79, 81, 84, 86, 88]


def fmt_time(t: float) -> str:
    t = int(t)
    return f"{t // 60}:{t % 60:02d}"


class VTile(L.Tile):
    """A tile with animation state: ``x`` / ``y`` are the visual cell position."""

    __slots__ = ("x", "y", "sx", "sy", "tx", "ty", "mt", "show", "kind", "pop", "gain")

    def __init__(self, value: int):
        super().__init__(value)
        self.x = self.y = self.sx = self.sy = self.tx = self.ty = 0.0
        self.mt = -1.0        # slide time elapsed, -1 when settled
        self.show = 0.0       # delay before the tile appears (merge results and new tiles wait for the slide)
        self.kind = ""        # "merge" | "spawn" | "undo": how it pops in
        self.pop = 1.0        # 0..1 pop progress
        self.gain = 0         # points to announce when this merge result appears (one popup per move)


class Twofold(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.mode = mode if mode in MODES else "4x4"
        self.n = MODES[self.mode]
        self.goal = L.GOALS[self.n]
        self.cell = BOARD_PX // self.n
        self.tile_px = self.cell - GAPS[self.n]
        self.rng = random.Random()
        self.backdrop = Backdrop(colors=(theme.AMBER, theme.PINK, theme.VIOLET), blob_strength=0.2, seed=9)
        self.grid = L.new_grid(self.n)
        self.ghosts: list = []         # [value, x0, y0, x1, y1, t] tiles sliding into a merge
        self.pops: list = []           # score popups
        self.queue: list = []
        self.anim_t = 99.0
        self.points = 0
        self.shown = 0.0
        self.moves = 0
        self.merges = 0
        self.undos_left = UNDOS
        self.undo_state = None
        self.state = "play"            # play | won | over
        self.reached = False           # has the goal tile been made
        self.prompt_sel = 0
        self.prompt_t = 0.0
        self.swipe = None              # (start_pos, fired)
        self.bump = [0.0, 0.0]
        self.bump_v = [0.0, 0.0]
        self.banner = None
        self.started = False
        self.hover = None
        self.btn_hover = {}
        self.finish_pending = None
        self._panel_img = self._build_panel()
        self.rects = self._make_rects()

        a = self.audio
        for e, m in enumerate(NOTES, start=1):
            a.define(f"tf_n{e}", wave="bell" if e > 4 else "triangle", freq=midi_to_freq(m), duration=0.5, attack=0.002,
                     decay=0.35, sustain=0.0, release=0.1, volume=0.3)
        a.define("tf_slide", wave="noise", freq=1400, freq_end=2600, duration=0.09, attack=0.01, decay=0.05,
                 sustain=0.2, release=0.03, volume=0.12, lowpass=0.22)
        a.define("tf_bump", wave="sine", freq=140, freq_end=90, duration=0.08, attack=0.001, decay=0.05, sustain=0.1,
                 volume=0.3)
        a.define("tf_spawn", wave="sine", freq=900, freq_end=1300, duration=0.05, attack=0.001, decay=0.03,
                 sustain=0.1, volume=0.12)
        a.warm("tf_slide", "tf_bump", "tf_spawn", *[f"tf_n{e}" for e in range(1, 8)], "rotate", "win", "lose")

        for _ in range(START_TILES[self.n]):
            res = L.spawn(self.grid, self.rng, P_FOUR[self.n], VTile)
            self._place_new(*res, delay=0.05 * _ + 0.1, kind="spawn")
        for v in (2, 4, 8, 16):
            art.tile_sprite(v, self.tile_px)

    # ------------------------------------------------------------------ geometry
    def cell_pos(self, col: float, row: float) -> tuple[float, float]:
        return BX + (col + 0.5) * self.cell, BY + (row + 0.5) * self.cell

    def _build_panel(self) -> pygame.Surface:
        pad = 40
        surf = pygame.Surface((PANEL.w + pad * 2, PANEL.h + pad * 2), pygame.SRCALPHA)
        rect = pygame.Rect(pad, pad, PANEL.w, PANEL.h)
        draw.shadow(surf, rect, 28, 24, (0, 8), 130)
        draw.round_rect(surf, rect, (*theme.SURFACE, 220), 28, 1, (*theme.BORDER, 220))
        gap = GAPS[self.n]
        for r in range(self.n):
            for c in range(self.n):
                x = pad + 14 + c * self.cell + gap // 2
                y = pad + 14 + r * self.cell + gap // 2
                draw.round_rect(surf, (x, y, self.tile_px, self.tile_px), (*theme.BG_2, 255), max(6, int(self.tile_px * 0.14)))
        return surf

    # ------------------------------------------------------------------ tiles
    def _place_new(self, cell, tile: VTile, delay: float, kind: str):
        r, c = cell
        tile.x = tile.tx = float(c)
        tile.y = tile.ty = float(r)
        tile.show = delay
        tile.kind = kind
        tile.pop = 0.0

    def _apply_move(self, direction: str):
        before = L.snapshot(self.grid)
        mv = L.slide(self.grid, direction, VTile)
        if not mv.moved:
            self._blocked(direction)
            return
        self.started = True
        self.undo_state = (before, self.points, self.moves, self.merges)
        self.moves += 1
        self.anim_t = 0.0
        merging = set()
        for ta, tb in ((m[2], m[3]) for m in mv.merges):
            merging.add(id(ta))
            merging.add(id(tb))
        for tile, a, b in mv.slides:
            if id(tile) in merging:
                self.ghosts.append([tile.value, float(a[1]), float(a[0]), float(b[1]), float(b[0]), 0.0])
            else:
                tile.sx, tile.sy = float(a[1]), float(a[0])
                tile.tx, tile.ty = float(b[1]), float(b[0])
                tile.mt = 0.0
        for dest, tile, _ta, _tb in mv.merges:
            tile.x = tile.tx = float(dest[1])
            tile.y = tile.ty = float(dest[0])
            tile.show = SLIDE_T * 0.92
            tile.kind = "merge"
            tile.pop = 0.0
        self.merges += len(mv.merges)
        self.points += mv.gain
        if mv.merges:
            lead = max(mv.merges, key=lambda m: m[1].value)
            lead[1].gain = mv.gain
        for _ in range(SPAWNS[self.n]):
            res = L.spawn(self.grid, self.rng, P_FOUR[self.n], VTile)
            if res:
                self._place_new(*res, delay=SLIDE_T + 0.03, kind="spawn")
        self.audio.play("tf_slide", 1.0, cooldown=0.04)
        dx, dy = L.DIRS[direction]
        self.bump_v = [dx * 70.0, dy * 70.0]
        if not L.can_move(self.grid):
            self.state = "over"
            self.finish_pending = 0.9
        if any(m[1].value >= self.goal for m in mv.merges) and not self.reached:
            self.reached = True
            self.state = "won"
            self.prompt_sel = 0
            self.prompt_t = 0.0
            self.finish_pending = None
            self._celebrate()

    def _blocked(self, direction: str):
        dx, dy = L.DIRS[direction]
        self.bump_v = [dx * 120.0, dy * 120.0]
        self.audio.play("tf_bump", 1.0, cooldown=0.1)

    def _celebrate(self):
        self.audio.play("win", 0.7)
        self.flash.trigger(theme.AMBER, 0.2)
        self.shake.add(0.5)
        for _ in range(3):
            self.particles.burst(BOARD.centerx + self.rng.randint(-170, 170), BOARD.centery + self.rng.randint(-120, 120),
                                 theme.AMBER, 26, 1.3, colors=[theme.AMBER, theme.PINK, theme.CYAN, theme.WHITE])

    def _tile_appears(self, t: VTile):
        """A merge result or new tile becomes visible: pop, particles, sound."""
        x, y = self.cell_pos(t.x, t.y)
        if t.kind == "merge":
            e = art.exponent(t.value)
            color = art.tile_color(t.value)
            n = 8 + 2 * min(e, 11)
            self.particles.emit(x, y, n, color, speed=(80, 120 + 24 * e), life=(0.3, 0.7), size=(2, 4.5), gravity=300,
                                drag=2.4, kind="square", spin=(-360, 360),
                                colors=[color, theme.mix(color, theme.WHITE, 0.55), color])
            self.particles.emit(x, y, 1, color, speed=(0, 0), life=(0.4, 0.4), size=(self.cell * 0.62, self.cell * 0.62),
                                end_size=0.3, kind="ring", drag=0)
            self.audio.play(f"tf_n{min(e, len(NOTES))}", 1.0, cooldown=0.02)
            if t.gain:
                self._pop(x, y - self.cell * 0.5, f"+{t.gain:,}", 18 + min(12, e + 2))
            if e >= 7:
                self.shake.add(min(0.35, 0.04 * (e - 4)))
            if e >= 9:
                self.hitstop(0.04)
        elif t.kind == "undo":
            pass
        else:
            self.audio.play("tf_spawn", 1.0, cooldown=0.03)

    def undo(self):
        if self.state != "play" or self.undos_left <= 0 or self.undo_state is None:
            if self.undos_left <= 0 or self.undo_state is None:
                self.audio.play("error", 0.4, cooldown=0.1)
            return
        values, points, moves, merges = self.undo_state
        self.undo_state = None
        self.undos_left -= 1
        self.points, self.moves, self.merges = points, moves, merges
        self.grid = L.restore(values, VTile)
        self.ghosts.clear()
        self.queue.clear()
        for r, row in enumerate(self.grid):
            for c, t in enumerate(row):
                if t is not None:
                    self._place_new((r, c), t, delay=0.02 * (r + c), kind="undo")
        self.anim_t = 99.0
        self.audio.play("rotate", 0.7, pitch=1.0)
        self.audio.play("back", 0.4)
        self.flash.trigger(theme.CYAN, 0.06)

    # ------------------------------------------------------------------ popups & banner
    def _pop(self, x, y, text, size):
        x = min(max(x, BX + 40), BOARD.right - 40)
        self.pops.append([x, y, text, size, 0.9, 0.9])

    def _banner(self, text, color, size, life):
        self.banner = [text, color, size, life, life]

    # ------------------------------------------------------------------ input
    def _queue(self, direction: str):
        if self.state != "play":
            return
        if len(self.queue) < 2:
            self.queue.append(direction)

    @staticmethod
    def _make_rects():
        cx = (PANEL.right + WIDTH) // 2
        undo = pygame.Rect(0, 0, WIDTH - PANEL.right - 70, 48)
        undo.center = (cx, 454)
        return {
            "up": pygame.Rect(cx - 28, 508, 56, 52),
            "left": pygame.Rect(cx - 90, 566, 56, 52),
            "down": pygame.Rect(cx - 28, 566, 56, 52),
            "right": pygame.Rect(cx + 34, 566, 56, 52),
            "undo": undo,
        }

    def _prompt_rects(self):
        w, h = 210, 54
        cy = BOARD.centery + 56
        return [pygame.Rect(BOARD.centerx - w - 10, cy, w, h), pygame.Rect(BOARD.centerx + 10, cy, w, h)]

    def _handle_input(self):
        inp = self.input
        rects = self.rects
        mouse = inp.mouse_pos
        if self.state == "won":
            self._prompt_input(mouse)
            return
        if self.state != "play":
            return
        for name in ("left", "right", "up", "down"):
            if inp.nav(name):
                self._queue(name)
        if inp.key_pressed(pygame.K_u) or inp.key_pressed(pygame.K_z):
            self.undo()
        if inp.clicked(1):
            hit = None
            for k, r in rects.items():
                if r.collidepoint(mouse):
                    hit = k
            if hit == "undo":
                self.undo()
            elif hit:
                self._queue(hit)
            else:
                self.swipe = [mouse, False]
        sw = self.swipe
        if sw is not None:
            if inp.mouse_down(1) and not sw[1]:
                dx, dy = mouse[0] - sw[0][0], mouse[1] - sw[0][1]
                if max(abs(dx), abs(dy)) > 46:
                    sw[1] = True
                    self._queue(("right" if dx > 0 else "left") if abs(dx) > abs(dy) else ("down" if dy > 0 else "up"))
            if inp.mouse_up(1) or not inp.mouse_down(1):
                self.swipe = None

    def _prompt_input(self, mouse):
        inp = self.input
        rects = self._prompt_rects()
        if self.prompt_t < 0.5:
            return
        if inp.nav("left") or inp.nav("up"):
            self.prompt_sel = 0
            self.audio.play("hover", 0.4)
        if inp.nav("right") or inp.nav("down"):
            self.prompt_sel = 1
            self.audio.play("hover", 0.4)
        choice = None
        if inp.mouse_moved:
            for i, r in enumerate(rects):
                if r.collidepoint(mouse):
                    self.prompt_sel = i
        if inp.pressed("confirm"):
            choice = self.prompt_sel
        elif inp.clicked(1):
            for i, r in enumerate(rects):
                if r.collidepoint(mouse):
                    choice = i
        if choice == 0:
            self.audio.play("click", 0.6)
            if L.can_move(self.grid):
                self.state = "play"
            else:                       # the winning move also filled the board
                self.state = "over"
                self.finish_pending = 0.5
        elif choice == 1:
            self._finish(True, "Goal reached")

    def _finish(self, won: bool, title: str):
        self.state = "over"
        self.finish_pending = None
        best = max((t.value for row in self.grid for t in row if t is not None), default=0)
        stats = [("Best tile", f"{best:,}"), ("Moves", self.moves), ("Merges", self.merges),
                 ("Time", fmt_time(self.play_time))]
        sub = f"You built the {self.goal:,} tile" if won and best == self.goal else f"The board filled up with a {best:,} tile"
        self.audio.play("win" if won else "lose", 0.6)
        self.game_over(self.points, won=won, title=title, subtitle=sub, stats=stats, delay=0.8)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        if self.frozen:
            return
        self.anim_t += dt
        self.prompt_t += dt
        for row in self.grid:
            for t in row:
                if t is None:
                    continue
                if t.mt >= 0:
                    t.mt += dt
                    k = min(1.0, t.mt / SLIDE_T)
                    e = out_cubic(k)
                    t.x = lerp(t.sx, t.tx, e)
                    t.y = lerp(t.sy, t.ty, e)
                    if k >= 1.0:
                        t.mt = -1.0
                        t.x, t.y = t.tx, t.ty
                if t.show > 0:
                    t.show -= dt
                    if t.show <= 0:
                        self._tile_appears(t)
                elif t.pop < 1.0:
                    t.pop = min(1.0, t.pop + dt / POP_T)
        for g in self.ghosts:
            g[5] += dt
        self.ghosts = [g for g in self.ghosts if g[5] < SLIDE_T]
        for pp in self.pops:
            pp[4] -= dt
            pp[1] -= 46 * dt
        self.pops = [pp for pp in self.pops if pp[4] > 0]
        if self.banner is not None:
            self.banner[3] -= dt
            if self.banner[3] <= 0:
                self.banner = None
        # the bump springs back like a rubber band
        for i in range(2):
            self.bump[i] += self.bump_v[i] * dt * 0.1
            self.bump_v[i] = damp(self.bump_v[i], 0.0, 12, dt)
            self.bump[i] = damp(self.bump[i], 0.0, 14, dt)
        self.shown = damp(self.shown, self.points, 10, dt)
        if abs(self.shown - self.points) < 0.5:
            self.shown = float(self.points)
        self.score = int(round(self.shown))
        for k, r in self.rects.items():
            self.btn_hover[k] = damp(self.btn_hover.get(k, 0.0), 1.0 if r.collidepoint(self.input.mouse_pos) else 0.0, 16, dt)
        if self.over:
            return
        if self.finish_pending is not None and self.state == "over":
            self.finish_pending -= dt
            if self.finish_pending <= 0:
                self._finish(self.reached, "Beyond the goal" if self.reached else "No moves left")
                return
        self._handle_input()
        if self.queue and self.anim_t >= SLIDE_T and self.state == "play":
            self._apply_move(self.queue.pop(0))

    # ------------------------------------------------------------------ drawing
    def _draw_tile(self, surf, t: VTile, ox: float, oy: float):
        if t.show > 0:
            return
        px, py = self.cell_pos(t.x, t.y)
        s = 1.0
        if t.kind == "spawn" and t.pop < 1:
            s = out_back(t.pop)
        elif t.kind == "undo" and t.pop < 1:
            s = out_cubic(t.pop)
        elif t.kind == "merge" and t.pop < 1:
            s = 1 + 0.22 * math.sin(t.pop * math.pi) * (1 - t.pop * 0.4)
        sprite = art.tile_sprite(t.value, self.tile_px)
        if self.reduced_motion:
            s = 1.0
        if abs(s - 1) > 0.012:
            w = max(2, int(self.tile_px * s))
            sprite = pygame.transform.smoothscale(sprite, (w, w))
        if art.exponent(t.value) >= 11:
            draw.glow(surf, (px + ox, py + oy), int(self.cell * 0.85), art.tile_color(t.value), 0.5)
        surf.blit(sprite, sprite.get_rect(center=(round(px + ox), round(py + oy))))

    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        sx, sy = self.shake.offset
        self.draw_side_panels(surf, PANEL, self._side_stats())
        surf.blit(self._panel_img, (PANEL.x - 40 + sx, PANEL.y - 40 + sy))
        ox, oy = sx + self.bump[0], sy + self.bump[1]
        for g in self.ghosts:
            v, x0, y0, x1, y1, t = g
            e = out_cubic(min(1.0, t / SLIDE_T))
            px, py = self.cell_pos(lerp(x0, x1, e), lerp(y0, y1, e))
            sprite = art.tile_sprite(v, self.tile_px)
            surf.blit(sprite, sprite.get_rect(center=(round(px + ox), round(py + oy))))
        popping = []
        for row in self.grid:
            for t in row:
                if t is None:
                    continue
                if t.kind == "merge" and t.pop < 1 or t.mt >= 0:
                    popping.append(t)
                else:
                    self._draw_tile(surf, t, ox, oy)
        for t in popping:
            self._draw_tile(surf, t, ox, oy)
        self.draw_fx(surf)
        self._draw_pops(surf)
        self._draw_hud(surf)
        if self.state == "won":
            self._draw_prompt(surf)

    def _side_stats(self):
        best = max((t.value for row in self.grid for t in row if t is not None), default=0)
        return [("Best tile", f"{best:,}"), ("Moves", self.moves)]

    @staticmethod
    def _outlined(surf, text, pos, size, color, alpha=255):
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (2, 2)):
            draw_vtext(surf, text, (pos[0] + dx, pos[1] + dy), size, (10, 12, 24), anchor="center", weight=1.1, alpha=alpha)
        draw_vtext(surf, text, pos, size, color, anchor="center", weight=1.1, alpha=alpha)

    def _draw_pops(self, surf):
        for x, y, text, size, life, mx in self.pops:
            k = life / mx
            self._outlined(surf, text, (x, y), size, theme.TEXT, int(255 * min(1.0, k * 3)))
        b = self.banner
        if b is not None:
            text, color, size, life, mx = b
            age = mx - life
            k = out_back(clamp(age / 0.3))
            alpha = int(255 * min(1.0, life / 0.4))
            w = measure(text, size, 1.1) + 70
            rect = pygame.Rect(0, 0, int(w * k), int((size + 40) * k))
            rect.center = (BOARD.centerx, BOARD.y + 90)
            if rect.w > 4:
                draw.round_rect(surf, rect, (*theme.BG, int(215 * alpha / 255)), 20, 2, (*color, alpha))
            if k > 0.6:
                draw_vtext(surf, text, (BOARD.centerx, BOARD.y + 90), size, color, anchor="center", weight=1.1,
                           glow=color, glow_strength=0.5, alpha=alpha)

    def _bar(self, surf, rect, frac, color):
        draw.round_rect(surf, rect, (*theme.SURFACE_3, 230), rect.h // 2)
        if frac > 0.001:
            draw.round_rect(surf, (rect.x, rect.y, max(rect.h, int(rect.w * clamp(frac))), rect.h), color, rect.h // 2)

    def _draw_hud(self, surf):
        left, width = PANEL.x, PANEL.w
        best = max((t.value for row in self.grid for t in row if t is not None), default=2)
        goal_frac = art.exponent(best) / art.exponent(self.goal)
        draw_vtext(surf, f"BEYOND {self.goal:,}" if self.reached and self.state != "won" else f"GOAL  {self.goal:,}",
                   (left + 4, 40), 16,
                   theme.AMBER if self.reached else theme.TEXT, weight=1.05)
        label = f"MODE  {self.mode}"
        draw_vtext(surf, label, (left + width - 4, 40), 14, theme.TEXT_DIM, anchor="topright")
        self._bar(surf, pygame.Rect(left, 68, width, 10), min(1.0, goal_frac), theme.AMBER)
        if not self.started and self.state == "play":
            self.draw_prompt(surf, "Swipe or press an arrow key", y=108)
        # d-pad and undo for mouse and touch players
        rects = self.rects
        ready = self.undos_left > 0 and self.undo_state is not None and self.state == "play"
        for name in ("up", "left", "down", "right"):
            self._chip(surf, rects[name], self.btn_hover.get(name, 0.0), f"chevron_{name}")
        u = rects["undo"]
        hov = self.btn_hover.get("undo", 0.0)
        grow = u.inflate(int(6 * hov), int(4 * hov))
        draw.round_rect(surf, grow, (*theme.SURFACE_2, 235 if ready else 150), 14, 1,
                        theme.CYAN if hov > 0.5 and ready else theme.BORDER)
        icons.draw_icon(surf, "undo", (grow.x + 26, grow.centery), 22, theme.AMBER if ready else theme.TEXT_FAINT)
        draw_vtext(surf, "UNDO  (U)", (grow.x + 48, grow.centery), 14, theme.TEXT if ready else theme.TEXT_FAINT,
                   anchor="midleft", weight=1.0)
        for i in range(UNDOS):
            full = i < self.undos_left
            cx = grow.right - 24 - (UNDOS - 1 - i) * 16
            draw.circle(surf, theme.AMBER if full else theme.SURFACE_3, (cx, grow.centery), 5)

    def _chip(self, surf, rect, hover, icon):
        grow = rect.inflate(int(6 * hover), int(4 * hover))
        draw.round_rect(surf, grow, (*theme.SURFACE_2, 235), 14, 1, theme.CYAN if hover > 0.5 else theme.BORDER)
        icons.draw_icon(surf, icon, grow.center, 26, theme.TEXT if hover > 0.5 else theme.TEXT_DIM)

    def _draw_prompt(self, surf):
        k = out_cubic(clamp(self.prompt_t / 0.35))
        draw.dim(surf, int(140 * k))
        card = pygame.Rect(0, 0, 470, 230)
        card.center = (BOARD.centerx, BOARD.centery + 10)
        draw.shadow(surf, card, 24, 24, (0, 10), 150)
        draw.round_rect(surf, card, (*theme.SURFACE, 245), 24, 2, theme.AMBER)
        draw_vtext(surf, f"{self.goal:,}!", (card.centerx, card.y + 52), 40, theme.AMBER, anchor="center", weight=1.1,
                   glow=theme.AMBER, glow_strength=0.5)
        draw_vtext(surf, "YOU MADE THE GOAL TILE", (card.centerx, card.y + 94), 14, theme.TEXT, anchor="center")
        draw_vtext(surf, "KEEP GOING FOR A HIGHER SCORE?", (card.centerx, card.y + 118), 12, theme.TEXT_DIM, anchor="center")
        for i, (r, label) in enumerate(zip(self._prompt_rects(), ("Keep going", "Finish"), strict=True)):
            sel = self.prompt_sel == i
            draw.round_rect(surf, r, theme.AMBER if sel and i == 0 else (theme.SURFACE_3 if not sel else theme.CYAN), 16,
                            2, theme.WHITE if sel else theme.BORDER)
            draw_vtext(surf, label.upper(), r.center, 16, theme.TEXT_DARK if sel else theme.TEXT, anchor="center", weight=1.05)


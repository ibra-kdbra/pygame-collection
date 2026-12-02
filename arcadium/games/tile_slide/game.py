"""Tile Slide gameplay: restore the picture by sliding tiles into the gap."""

from __future__ import annotations

import math
import random

import pygame

from ...config import WIDTH
from ...core.tween import clamp, damp, out_back
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_paragraph, draw_vtext, measure
from ..base import GameScene
from . import art

GAP = 6
BOARD_TARGET = 552
BOARD_Y = 130
ACCENT = theme.TEAL

BASE_POINTS = {3: 1000, 4: 2500, 5: 5000}
PAR_TIME = {3: 60.0, 4: 170.0, 5: 400.0}
MIN_SCRAMBLE = {3: 12, 4: 28, 5: 52}        # manhattan distance the shuffle must reach
SCRAMBLE_STEPS = {3: 90, 4: 160, 5: 260}


def fmt_time(t: float) -> str:
    t = int(t)
    return f"{t // 60}:{t % 60:02d}"


def manhattan(grid, n) -> int:
    total = 0
    for pos, tid in enumerate(grid):
        if tid != n * n - 1:
            total += abs(pos % n - tid % n) + abs(pos // n - tid // n)
    return total


def scramble(n: int, rnd: random.Random | None = None) -> list[int]:
    """Random legal walk from the solved board, never stepping straight back.

    Starting from the solved state guarantees the result is solvable.
    """
    rnd = rnd or random
    size = n * n
    grid = list(range(size))
    blank = size - 1
    prev = -1
    steps = 0
    while True:
        x, y = blank % n, blank // n
        options = []
        if x > 0:
            options.append(blank - 1)
        if x < n - 1:
            options.append(blank + 1)
        if y > 0:
            options.append(blank - n)
        if y < n - 1:
            options.append(blank + n)
        if prev in options and len(options) > 1:
            options.remove(prev)
        nxt = rnd.choice(options)
        grid[blank], grid[nxt] = grid[nxt], grid[blank]
        prev, blank = blank, nxt
        steps += 1
        if steps >= SCRAMBLE_STEPS[n] and manhattan(grid, n) >= MIN_SCRAMBLE[n] and grid != list(range(size)):
            return grid
        if steps > 4000:        # cannot happen in practice, but never loop forever
            return grid


class Button:
    def __init__(self, rect, label, key, icon, hold=False):
        self.rect = pygame.Rect(rect)
        self.label, self.key, self.icon, self.hold = label, key, icon, hold
        self.hover = 0.0
        self.press = 0.0
        self.on = False

    def draw(self, surf, accent, active=False):
        r = self.rect
        lift = self.hover
        bg = theme.mix(theme.SURFACE, theme.SURFACE_2, lift)
        if self.press > 0.5:
            bg = theme.mix(bg, accent, 0.25)
        draw.round_rect(surf, r, (*bg, 235), 14, 1, accent if (active or lift > 0.5) else theme.BORDER)
        icons.draw_icon(surf, self.icon, (r.x + 28, r.centery), 20, accent if active else theme.TEXT_DIM)
        draw_vtext(surf, self.label, (r.x + 50, r.centery), 13, theme.TEXT, anchor="midleft", weight=1.0)
        kw = measure(self.key, 11, 1.0) + 14
        kr = pygame.Rect(0, 0, kw, 22)
        kr.midright = (r.right - 12, r.centery)
        draw.round_rect(surf, kr, theme.SURFACE_3, 6)
        draw_vtext(surf, self.key, kr.center, 11, theme.TEXT_DIM, anchor="center", weight=1.0)


class TileSlide(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.n = {"3x3": 3, "4x4": 4, "5x5": 5}.get(mode or "3x3", 3)
        n = self.n
        self.tile = (BOARD_TARGET - GAP * (n - 1)) // n
        self.size = self.tile * n + GAP * (n - 1)
        self.bx = (WIDTH - self.size) // 2
        self.by = BOARD_Y
        self.board = pygame.Rect(self.bx, self.by, self.size, self.size)
        self.radius = 12 if n == 3 else 10 if n == 4 else 8
        self.backdrop = Backdrop(colors=(ACCENT, theme.BLUE, theme.VIOLET), blob_strength=0.2)
        self.numbers = bool(self.data.get("numbers", False))
        self.art_index = random.randrange(len(art.RENDERERS) - 1)   # picture styles; "Numbers" is picked manually
        self.badges: dict[int, pygame.Surface] = {}
        self._plate = None
        self._build_art()
        # buttons
        self.btn_peek = Button((60, 420, 232, 48), "PEEK", "H", "eye", hold=True)
        self.btn_numbers = Button((60, 478, 232, 48), "NUMBERS", "N", "list")
        self.btn_art = Button((60, 536, 232, 48), "PICTURE", "T", "puzzle")
        self.buttons = [self.btn_peek, self.btn_numbers, self.btn_art]
        self.peek_btn_down = False
        self.peek = 0.0
        self.band = self._make_band()
        self.app.audio.warm("swap", "pickup", "error", "win", "whoosh", "tick")
        self._reset_run()

    # ------------------------------------------------------------------ setup
    def _build_art(self):
        n, t = self.n, self.tile
        self.art = art.render(self.art_index, self.size)
        self.numbers_style = self.art_index == len(art.RENDERERS) - 1
        mask = draw.round_rect_surface((t, t), self.radius, (255, 255, 255, 255))
        self.tiles: list[pygame.Surface] = []
        for i in range(n * n):
            c, r = i % n, i // n
            surf = pygame.Surface((t, t), pygame.SRCALPHA)
            surf.blit(self.art, (0, 0), (c * (t + GAP), r * (t + GAP), t, t))
            if self.numbers_style and i < n * n - 1:
                label = str(i + 1)
                img = draw_vtext_surface(label, t * 0.3)
                surf.blit(img[1], img[1].get_rect(center=(t // 2, t // 2 + 3)))
                surf.blit(img[0], img[0].get_rect(center=(t // 2, t // 2)))
            surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            draw.outline_rect(surf, surf.get_rect(), (255, 255, 255, 60), self.radius, 2)
            self.tiles.append(surf)
        full = pygame.Surface((self.size, self.size), pygame.SRCALPHA)
        full.blit(self.art, (0, 0))
        full.blit(draw.round_rect_surface((self.size, self.size), 16, (255, 255, 255, 255)), (0, 0),
                  special_flags=pygame.BLEND_RGBA_MULT)
        self.full = full
        self.shadow = draw.shadow_surface((t, t), self.radius, 10, 130)
        self._plate = None

    def _make_band(self):
        """Diagonal shine that sweeps over the finished picture."""
        w = 150
        band = pygame.Surface((w, self.size + 200), pygame.SRCALPHA)
        for x in range(w):
            a = int(110 * math.sin(math.pi * x / w) ** 2)
            pygame.draw.line(band, (255, 255, 255, a), (x, 0), (x, band.get_height()))
        return pygame.transform.rotate(band, -18)

    def _reset_run(self):
        n = self.n
        self.tweens.clear()
        self.grid = list(range(n * n))
        self.pos = [[*self._cell_xy(i)] for i in range(n * n)]
        self.rate = [16.0] * (n * n)
        self.shake_t = [0.0] * (n * n)
        self.state = "intro"
        self.state_t = 0.0
        self.moves = 0
        self.clock = 0.0
        self.clock_running = False
        self.par_moves = 0
        self.missing = 1.0          # visibility of the last tile while the puzzle is complete
        self.solved_t = 0.0
        self.gap_pulse = 0.0
        self.gap_shake = 0.0
        self.hud_pop = 0.0
        self.score = self._potential()
        self.score_shown = float(self.score)
        self.glow = 0.0

    def _cell_xy(self, pos):
        n = self.n
        return (pos % n) * (self.tile + GAP), (pos // n) * (self.tile + GAP)

    @property
    def blank(self) -> int:
        return self.grid.index(self.n * self.n - 1)

    def _in_place(self) -> int:
        return sum(1 for pos, tid in enumerate(self.grid) if pos == tid and tid != self.n * self.n - 1)

    def _potential(self) -> int:
        """Score if the puzzle were finished right now; it only falls as moves and time pile up."""
        base = BASE_POINTS[self.n]
        par_moves = self.par_moves or 20
        move_k = min(1.5, par_moves / max(1, self.moves))
        time_k = min(1.5, PAR_TIME[self.n] / max(8.0, self.clock))
        return int(round(base * (0.15 + 0.55 * move_k + 0.30 * time_k) / 10.0)) * 10

    # ------------------------------------------------------------------ run flow
    def _start_scramble(self):
        n = self.n
        self.grid = scramble(n)
        self.par_moves = int(manhattan(self.grid, n) * 2.0) + 4
        self.state = "scramble"
        self.state_t = 0.0
        for i in range(n * n):
            self.rate[i] = random.uniform(5.0, 9.0)
        self.tweens.to(self, "missing", 0.0, 0.35)
        self.app.audio.play("whoosh", 0.5)
        self.shake.add(0.12)

    def _change_art(self):
        self.art_index = (self.art_index + 1) % len(art.RENDERERS)
        self._build_art()
        self.app.audio.play("toggle", 0.6)
        self.floaters.add(WIDTH // 2, self.by + self.size // 2, art.NAMES[self.art_index].upper(), theme.WHITE, 22, 1.1, 30)
        self._reset_run()
        self.state_t = 0.6          # shorter memorise pause: the player already knows the drill

    # ------------------------------------------------------------------ moves
    def _slide_line(self, pos) -> bool:
        """Slide the line of tiles between ``pos`` and the gap by one cell. Returns True if anything moved."""
        n = self.n
        b = self.blank
        if pos == b:
            return False
        bx, by, px, py = b % n, b // n, pos % n, pos // n
        if bx != px and by != py:
            return False
        step = (1 if px > bx else -1) if by == py else (n if py > by else -n)
        order = []
        cur = b
        while cur != pos:
            order.append(cur + step)
            cur += step
        for dest in order:                    # move the tile nearest the gap first
            self.grid[dest - step], self.grid[dest] = self.grid[dest], self.grid[dest - step]
        for dest in order:
            tid = self.grid[dest - step]
            self.rate[tid] = 18.0
            tx, ty = self._cell_xy(dest - step)
            self.particles.emit(self.bx + tx + self.tile / 2, self.by + ty + self.tile / 2, 3, (255, 255, 255),
                                speed=(30, 100), life=(0.2, 0.4), size=(1.5, 3), drag=4)
        count = len(order)
        self.moves += 1
        self.clock_running = True
        self.app.audio.play("swap", 0.7, pitch=max(0.7, 1.05 - 0.07 * (count - 1)))
        self.gap_pulse = 1.0
        # reward tiles that just landed in their final cell
        for dest in order:
            cell = dest - step
            if self.grid[cell] == cell and self.grid[cell] != n * n - 1:
                x, y = self._cell_xy(cell)
                cx, cy = self.bx + x + self.tile / 2, self.by + y + self.tile / 2
                self.particles.burst(cx, cy, theme.AMBER, 8, 0.5)
                self.app.audio.play("pickup", 0.35, pitch=1.2, cooldown=0.1)
        if self.grid == list(range(n * n)):
            self._solve()
        return True

    def _key_move(self, dx, dy):
        """Arrow pressed: the tile on the opposite side of the gap moves in that direction."""
        n = self.n
        b = self.blank
        x, y = b % n - dx, b // n - dy
        if 0 <= x < n and 0 <= y < n:
            self._slide_line(y * n + x)
        else:
            self.gap_shake = 0.35
            self.app.audio.play("error", 0.3, pitch=1.4, cooldown=0.12)

    def _solve(self):
        self.state = "solved"
        self.state_t = 0.0
        self.clock_running = False
        self.solved_t = 0.0
        score = self._potential()
        self.score = score
        self.score_shown = float(score)
        stats = [("Time", fmt_time(self.clock)), ("Moves", self.moves), ("Par moves", self.par_moves),
                 ("Par time", fmt_time(PAR_TIME[self.n]))]
        self.game_over(score, won=True, title="Picture restored", subtitle=f"{self.n} x {self.n} puzzle solved",
                       stats=stats, delay=2.6)
        self.app.audio.play("win", 0.9)
        self.flash.trigger(theme.WHITE, 0.25)

    # ------------------------------------------------------------------ input
    def _tile_at(self, p):
        """Board cell (index) under screen point ``p`` or None."""
        x, y = p[0] - self.bx, p[1] - self.by
        if x < 0 or y < 0 or x >= self.size or y >= self.size:
            return None
        step = self.tile + GAP
        c, r = int(x // step), int(y // step)
        if x - c * step >= self.tile or y - r * step >= self.tile:
            return None
        return r * self.n + c

    def _handle_input(self, dt):
        inp = self.input
        if inp.key_pressed(pygame.K_n):
            self._toggle_numbers()
        if inp.key_pressed(pygame.K_t) and self.state in ("play", "intro", "scramble"):
            self._change_art()
        mouse_peek = False
        for b in self.buttons:
            inside = b.rect.collidepoint(inp.mouse_pos)
            b.hover = damp(b.hover, 1.0 if inside and inp.last_device == "mouse" else 0.0, 16, dt)
            b.press = damp(b.press, 0.0, 12, dt)
        if inp.clicked(1):
            if self.btn_peek.rect.collidepoint(inp.mouse_pos):
                self.peek_btn_down = True
            elif self.btn_numbers.rect.collidepoint(inp.mouse_pos):
                self._toggle_numbers()
                self.btn_numbers.press = 1.0
            elif self.btn_art.rect.collidepoint(inp.mouse_pos) and self.state in ("play", "intro", "scramble"):
                self._change_art()
                self.btn_art.press = 1.0
        if not inp.mouse_down(1):
            self.peek_btn_down = False
        if self.peek_btn_down:
            mouse_peek = True
        want_peek = mouse_peek or inp.key_held(pygame.K_h) or inp.held("confirm")
        self.btn_peek.press = 1.0 if want_peek else self.btn_peek.press
        self.peek = damp(self.peek, 1.0 if want_peek and self.state != "solved" else 0.0, 18, dt)
        if self.state == "intro":
            on_button = any(b.rect.collidepoint(inp.mouse_pos) for b in self.buttons)
            wants = inp.tap() or any(inp.pressed(a) for a in ("left", "right", "up", "down"))
            if wants and self.state_t > 0.3 and not (on_button and inp.clicked(1)):
                self._start_scramble()
            return
        if self.state != "play":
            return
        for name, dx, dy in (("left", -1, 0), ("right", 1, 0), ("up", 0, -1), ("down", 0, 1)):
            if inp.nav(name):
                self._key_move(dx, dy)
        if inp.clicked(1) and not any(b.rect.collidepoint(inp.mouse_pos) for b in self.buttons):
            cell = self._tile_at(inp.mouse_pos)
            if cell is not None and cell != self.blank and not self._slide_line(cell):
                self.shake_t[self.grid[cell]] = 0.4
                self.app.audio.play("error", 0.35, pitch=1.3, cooldown=0.1)

    def _toggle_numbers(self):
        self.numbers = not self.numbers
        self.data["numbers"] = self.numbers
        self.save()
        self.app.audio.play("toggle", 0.6)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        self.state_t += dt
        self._handle_input(dt)
        if self.state == "intro" and self.state_t > 1.4:
            self._start_scramble()
        elif self.state == "scramble" and self.state_t > 1.3:
            self.state = "play"
            self.state_t = 0.0
        if self.clock_running:
            self.clock += dt
        if self.state in ("play", "scramble", "intro"):
            self.score = self._potential()
        self.score_shown = damp(self.score_shown, self.score, 10, dt)
        self.gap_pulse = damp(self.gap_pulse, 0.0, 5, dt)
        self.gap_shake = max(0.0, self.gap_shake - dt)
        self.hud_pop = damp(self.hud_pop, 0.0, 6, dt)
        for i, p in enumerate(self.pos):
            tx, ty = self._cell_xy(self.grid.index(i))
            k = 1 - math.exp(-self.rate[i] * dt)
            p[0] += (tx - p[0]) * k
            p[1] += (ty - p[1]) * k
            if abs(tx - p[0]) < 0.3:
                p[0] = tx
            if abs(ty - p[1]) < 0.3:
                p[1] = ty
            if self.shake_t[i] > 0:
                self.shake_t[i] = max(0.0, self.shake_t[i] - dt)
        if self.state == "solved":
            self.solved_t += dt
            if self.solved_t - dt < 0.5 <= self.solved_t:
                self._burst_edges()
            if not self.reduced_motion and random.random() < dt * 16 and self.solved_t > 0.5:
                x = random.randint(self.board.x, self.board.right)
                self.particles.emit(x, self.board.y - 10, 3, theme.AMBER, speed=(30, 140), angle=(60, 120),
                                    life=(1.0, 1.8), size=(3, 6), gravity=300, drag=0.6, kind="square", spin=(-300, 300),
                                    colors=theme.VIBRANT)
            self.glow = min(1.0, self.glow + dt * 2.5)

    def _burst_edges(self):
        b = self.board
        for x, y in ((b.x, b.y), (b.right, b.y), (b.x, b.bottom), (b.right, b.bottom), (b.centerx, b.centery)):
            self.particles.burst(x, y, theme.AMBER, 22, 1.1, colors=[theme.AMBER, theme.WHITE, theme.CYAN, theme.PINK])
        self.shake.add(0.3)

    # ------------------------------------------------------------------ drawing
    def _plate_surface(self):
        if self._plate is None:
            pad = 12
            w = self.size + pad * 2
            s = pygame.Surface((w, w), pygame.SRCALPHA)
            s.blit(draw.round_rect_surface((w, w), 22, theme.SURFACE, 1, theme.BORDER), (0, 0))
            for i in range(self.n * self.n):
                x, y = self._cell_xy(i)
                s.blit(draw.round_rect_surface((self.tile, self.tile), self.radius, (*theme.BG, 255)), (pad + x, pad + y))
            self._plate = s
        return self._plate

    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        ox, oy = self.shake.offset
        plate = self._plate_surface()
        pr = pygame.Rect(0, 0, *plate.get_size())
        pr.center = self.board.center
        draw.shadow(surf, pr.move(ox, oy), 22, 26, (0, 10), 150)
        if self.glow > 0:
            draw.glow(surf, (self.board.centerx + ox, self.board.centery + oy), int(self.size * 0.85), theme.AMBER, 0.5 * self.glow)
        surf.blit(plate, (pr.x + ox, pr.y + oy))
        n = self.n
        bx, by = self.bx + ox, self.by + oy
        moving, still = [], []
        for tid in range(n * n):
            if tid == n * n - 1 and self.state not in ("intro", "solved") and self.missing <= 0.01:
                continue
            p = self.pos[tid]
            tx, ty = self._cell_xy(self.grid.index(tid))
            (moving if abs(tx - p[0]) + abs(ty - p[1]) > 1.5 else still).append(tid)
        self._draw_gap_cue(surf, bx, by)
        for tid in still:
            self._draw_tile(surf, tid, bx, by, False)
        for tid in moving:
            self._draw_tile(surf, tid, bx, by, True)
        self._draw_hover(surf, bx, by)
        self._draw_overlays(surf, ox, oy)
        self.draw_fx(surf)
        self._draw_hud(surf)
        self._draw_panels(surf)

    def _draw_tile(self, surf, tid, bx, by, lifted):
        n = self.n
        last = tid == n * n - 1
        x, y = self.pos[tid]
        img = self.tiles[tid]
        alpha = 255
        scale = 1.0
        if last:
            if self.state == "solved":
                k = clamp(self.solved_t / 0.5)
                e = out_back(k)
                x += (1 - e) * self.tile * 0.7
                y += (1 - e) * self.tile * 0.7
                alpha = int(255 * clamp(k * 2))
                scale = 0.7 + 0.3 * e
            else:
                alpha = int(255 * self.missing)
                scale = 0.85 + 0.15 * self.missing
        if self.shake_t[tid] > 0 and not self.reduced_motion:
            x += math.sin(self.shake_t[tid] * 60) * 5 * (self.shake_t[tid] / 0.4)
        if scale < 0.99:
            w = max(2, int(self.tile * scale))
            img = pygame.transform.smoothscale(img, (w, w))
            x += (self.tile - w) / 2
            y += (self.tile - w) / 2
        if lifted:
            surf.blit(self.shadow, (bx + x - 20, by + y - 12))
        if alpha < 255:
            img = img.copy()
            img.set_alpha(alpha)
        surf.blit(img, (bx + x, by + y))
        if self.numbers and not self.numbers_style and not last:
            badge = self._badge(tid + 1)
            surf.blit(badge, (bx + x + 6, by + y + 6))

    def _badge(self, number: int) -> pygame.Surface:
        b = self.badges.get(number)
        if b is None:
            h = max(22, int(self.tile * 0.17))
            label = str(number)
            w = max(h, measure(label, h * 0.5, 1.0) + 14)
            b = pygame.Surface((w, h), pygame.SRCALPHA)
            b.blit(draw.round_rect_surface((w, h), h // 2, (10, 12, 22, 200), 1, (255, 255, 255, 150)), (0, 0))
            draw_vtext(b, label, (w // 2, h // 2), h * 0.5, theme.WHITE, anchor="center", weight=1.1)
            self.badges[number] = b
        return b

    def _draw_gap_cue(self, surf, bx, by):
        """A pulsing frame marks the gap so keyboard players always know where tiles go."""
        if self.state not in ("play",):
            return
        x, y = self._cell_xy(self.blank)
        wob = math.sin(self.gap_shake * 50) * 5 * (self.gap_shake / 0.35) if self.gap_shake > 0 else 0
        pulse = 0.5 + 0.5 * math.sin(self.time * 4)
        r = pygame.Rect(bx + x + wob, by + y, self.tile, self.tile)
        draw.outline_rect(surf, r, (*ACCENT, int(110 + 100 * pulse)), self.radius, 3)
        icons.draw_icon(surf, "sparkle", r.center, int(self.tile * 0.22), (*ACCENT,), alpha=int(70 + 80 * pulse))

    def _draw_hover(self, surf, bx, by):
        inp = self.input
        if self.state != "play" or inp.last_device not in ("mouse", "touch") or self.peek > 0.1:
            return
        cell = self._tile_at(inp.mouse_pos)
        if cell is None or cell == self.blank:
            return
        n = self.n
        b = self.blank
        if cell % n != b % n and cell // n != b // n:
            return
        x, y = self._cell_xy(cell)
        r = pygame.Rect(bx + x, by + y, self.tile, self.tile)
        draw.outline_rect(surf, r, (255, 255, 255, 230), self.radius, 3)
        dx = (b % n) - (cell % n)
        dy = (b // n) - (cell // n)
        name = ("chevron_right" if dx > 0 else "chevron_left") if dy == 0 else ("chevron_down" if dy > 0 else "chevron_up")
        icons.draw_icon(surf, name, r.center, int(self.tile * 0.3), theme.WHITE, 3.0, alpha=220)

    def _draw_overlays(self, surf, ox, oy):
        b = self.board.move(ox, oy)
        if self.state == "solved":
            k = clamp((self.solved_t - 0.35) / 0.55)
            if k > 0:
                self.full.set_alpha(int(255 * k))
                surf.blit(self.full, b.topleft)
            sweep = self.solved_t - 0.7
            if 0 < sweep < 1.1:
                band = self.band
                prev = surf.get_clip()
                surf.set_clip(b)
                px = b.x - band.get_width() + (self.size + band.get_width() * 1.2) * sweep / 1.1
                surf.blit(band, (px, b.centery - band.get_height() // 2))
                surf.set_clip(prev)
            if k > 0:
                a = int(255 * k * (0.7 + 0.3 * math.sin(self.time * 5)))
                draw.outline_rect(surf, b.inflate(8, 8), (*theme.AMBER, a), 18, 4)
        if self.peek > 0.02:
            self.full.set_alpha(int(255 * self.peek))
            surf.blit(self.full, b.topleft)
            draw.outline_rect(surf, b.inflate(6, 6), (*theme.WHITE, int(200 * self.peek)), 18, 3)
            if self.peek > 0.5:
                tag = pygame.Rect(0, 0, 120, 30)
                tag.midtop = (b.centerx, b.y + 12)
                draw.round_rect(surf, tag, (10, 12, 22, 190), 15)
                draw_vtext(surf, "PEEKING", tag.center, 13, theme.WHITE, anchor="center", weight=1.0)

    # ------------------------------------------------------------------ HUD
    def _chip(self, surf, center, label, value, w=150):
        rect = pygame.Rect(0, 0, w, 58)
        rect.center = center
        draw.round_rect(surf, rect, (*theme.SURFACE, 215), 14, 1, (*theme.BORDER, 220))
        draw_vtext(surf, label.upper(), (rect.centerx, rect.y + 16), 12, theme.TEXT_DIM, anchor="center")
        draw_vtext(surf, value, (rect.centerx, rect.y + 40), 22, theme.TEXT, anchor="center", weight=1.05)

    def _status(self):
        if self.state == "intro":
            return "MEMORISE THE PICTURE", "eye"
        if self.state == "scramble":
            return "SHUFFLING...", "shuffle"
        if self.state == "solved":
            return "PICTURE RESTORED", "star"
        if self.moves == 0:
            if self.input.last_device in ("keyboard", "gamepad"):
                return "ARROWS MOVE A TILE INTO THE GAP", "keyboard"
            return "CLICK A TILE NEXT TO THE GAP", "mouse"
        return f"{self._in_place()} / {self.n * self.n - 1} IN PLACE", "puzzle"

    def _draw_hud(self, surf):
        self._chip(surf, (self.board.x + 75, 52), "Time", fmt_time(self.clock))
        self._chip(surf, (self.board.right - 75, 52), "Moves", str(self.moves))
        draw_vtext(surf, f"{int(round(self.score_shown)):,}", (WIDTH // 2, 46), 38, theme.TEXT, anchor="center", weight=1.1,
                   glow=ACCENT, glow_strength=0.5, shadow=True)
        draw_vtext(surf, "SCORE", (WIDTH // 2, 84), 12, theme.TEXT_DIM, anchor="center")
        txt, icon = self._status()
        w = measure(txt, 13, 1.0) + 58
        rect = pygame.Rect(0, 0, w, 28)
        rect.center = (WIDTH // 2, 107)
        draw.round_rect(surf, rect, (*theme.SURFACE, 225), 14, 1, theme.BORDER)
        icons.draw_icon(surf, icon, (rect.x + 19, rect.centery), 15, ACCENT)
        draw_vtext(surf, txt, (rect.x + 34, rect.centery), 13, theme.TEXT, anchor="midleft", weight=1.0)

    def _draw_panels(self, surf):
        # left: target picture + helpers
        cx = 176
        draw_vtext(surf, "TARGET", (cx, 126), 12, theme.TEXT_DIM, anchor="center")
        ref = self._reference()
        rr = ref.get_rect(center=(cx, 252))
        draw.shadow(surf, rr, 16, 16, (0, 8), 130)
        surf.blit(ref, rr)
        draw_vtext(surf, art.NAMES[self.art_index].upper(), (cx, 390), 13, theme.TEXT, anchor="center", weight=1.0)
        self.btn_peek.draw(surf, ACCENT, self.peek > 0.3)
        self.btn_numbers.draw(surf, ACCENT, self.numbers)
        self.btn_art.draw(surf, ACCENT)
        on = pygame.Rect(0, 0, 36, 22)
        on.midright = (self.btn_numbers.rect.right - 46, self.btn_numbers.rect.centery)
        draw_vtext(surf, "ON" if self.numbers else "OFF", on.center, 11, ACCENT if self.numbers else theme.TEXT_FAINT, anchor="center")
        # right: par and tips
        rx = 1104
        draw_vtext(surf, "PROGRESS", (rx, 126), 12, theme.TEXT_DIM, anchor="center")
        box = pygame.Rect(0, 0, 232, 74)
        box.midtop = (rx, 146)
        draw.round_rect(surf, box, (*theme.SURFACE, 215), 14, 1, (*theme.BORDER, 220))
        total = self.n * self.n - 1
        placed = self._in_place() if self.state in ("play", "solved") else 0
        if self.state == "solved":
            placed = total
        draw_vtext(surf, f"{placed} / {total}", (box.centerx, box.y + 26), 22, theme.TEXT, anchor="center", weight=1.05)
        bar = pygame.Rect(box.x + 16, box.y + 54, box.w - 32, 8)
        draw.round_rect(surf, bar, theme.SURFACE_3, 4)
        if placed:
            draw.round_rect(surf, (bar.x, bar.y, max(8, int(bar.w * placed / total)), 8), ACCENT, 4)
        rows = [("Par moves", str(self.par_moves) if self.par_moves else "-"), ("Par time", fmt_time(PAR_TIME[self.n]))]
        if self.best is not None:
            rows.append(("Best score", self.info.fmt(self.best)))
        y = 238
        for label, value in rows:
            r = pygame.Rect(0, 0, 232, 40)
            r.midtop = (rx, y)
            draw.round_rect(surf, r, (*theme.SURFACE, 180), 12)
            draw_vtext(surf, label.upper(), (r.x + 14, r.centery), 12, theme.TEXT_DIM, anchor="midleft")
            draw_vtext(surf, value, (r.right - 14, r.centery), 15, theme.TEXT, anchor="midright", weight=1.05)
            y += 48
        y += 14
        tips = [("Click a tile to slide it and every tile in its line toward the gap.", "mouse"),
                ("Arrows / WASD move a tile into the gap.", "keyboard"),
                ("Hold H or Space to peek at the picture.", "eye")]
        for text, icon in tips:
            icons.draw_icon(surf, icon, (rx - 108, y + 10), 18, theme.TEXT_FAINT)
            used = draw_paragraph(surf, text, (rx - 88, y, 200, 60), 14, theme.TEXT_DIM, 1.3)
            y += max(34, used + 12)

    def _reference(self):
        key = ("ts_ref", id(self.art))
        ref = draw.cached(key, lambda: _make_reference(self.art))
        return ref


def _make_reference(src: pygame.Surface) -> pygame.Surface:
    size = 232
    img = pygame.transform.smoothscale(src, (size, size))
    out = pygame.Surface((size, size), pygame.SRCALPHA)
    out.blit(img, (0, 0))
    out.blit(draw.round_rect_surface((size, size), 16, (255, 255, 255, 255)), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    draw.outline_rect(out, out.get_rect(), (255, 255, 255, 90), 16, 2)
    return out


def draw_vtext_surface(label: str, size: float):
    """White digits plus a soft shadow copy, as two surfaces for painting onto a tile."""
    from ...gfx.text import vtext

    return vtext(label, size, theme.WHITE, 1.3), vtext(label, size, (0, 0, 0, 110), 1.3)


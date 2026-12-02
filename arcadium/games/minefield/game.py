"""Minefield gameplay: reveal safe squares, flag mines, clear the board fast."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_text, draw_vtext
from ..base import GameScene
from .logic import FLAG, HIDDEN, OPEN, Field

SIZES = {"Beginner": (9, 9, 10), "Intermediate": (16, 16, 40), "Expert": (30, 16, 99)}
NUM_COLORS = {
    1: (104, 164, 255), 2: (72, 226, 150), 3: (255, 96, 104), 4: (182, 136, 255),
    5: (255, 150, 70), 6: (52, 214, 204), 7: (255, 126, 196), 8: (214, 218, 240),
}
LONG_PRESS = 0.42
RIPPLE_STEP = 0.028
POP_TIME = 0.26
PAD = 40

# visual cell states (they lag the logic state during animations)
V_HIDDEN, V_OPEN, V_FLAG, V_MINE, V_BOOM, V_WRONG = range(6)


def pop_burst(particles, x, y, color, count=14, power=1.0, colors=None):
    """Particle burst without per-particle glow textures (those are costly to build when sizes vary)."""
    particles.emit(x, y, count, color, speed=(80 * power, 300 * power), life=(0.3, 0.7), size=(2, 4.5), drag=3.0,
                   colors=colors)
    particles.emit(x, y, max(2, count // 4), color, speed=(20, 80 * power), life=(0.4, 0.8), size=(4, 7), drag=4.0,
                   colors=colors)


def pop_sparks(particles, x, y, color, count=8, direction=270.0, spread=60.0, power=1.0):
    particles.emit(x, y, count, color, speed=(150 * power, 400 * power), angle=(direction - spread, direction + spread),
                   life=(0.15, 0.4), size=(1.5, 3), kind="spark", drag=4.0)


# --------------------------------------------------------------------------- sprites


def _ss(size: int, fn, ss: int = 3) -> pygame.Surface:
    big = pygame.Surface((size * ss, size * ss), pygame.SRCALPHA)
    fn(big, ss)
    return pygame.transform.smoothscale(big, (size, size))


def flag_sprite(size: int) -> pygame.Surface:
    def make():
        def paint(big, ss):
            s = size * ss
            pole = (232, 236, 255)
            pygame.draw.rect(big, pole, (s * 0.34, s * 0.2, s * 0.07, s * 0.6), border_radius=int(s * 0.03))
            pts = [(s * 0.39, s * 0.2), (s * 0.78, s * 0.36), (s * 0.39, s * 0.52)]
            pygame.draw.polygon(big, (255, 96, 104), pts)
            pygame.draw.rect(big, pole, (s * 0.24, s * 0.78, s * 0.3, s * 0.07), border_radius=int(s * 0.03))
        return _ss(size, paint)

    return draw.cached(("mf_flag", size), make)


def mine_sprite(size: int, hot: bool = False) -> pygame.Surface:
    def make():
        def paint(big, ss):
            s = size * ss
            c = s / 2
            body = (255, 244, 236) if hot else (30, 34, 56)
            rim = (255, 190, 110) if hot else (170, 178, 220)
            for k in range(8):
                a = k * math.pi / 4
                pygame.draw.line(big, rim, (c, c), (c + math.cos(a) * s * 0.36, c + math.sin(a) * s * 0.36),
                                 max(1, int(s * 0.07)))
            pygame.draw.circle(big, rim, (c, c), s * 0.27)
            pygame.draw.circle(big, body if not hot else (60, 20, 24), (c, c), s * 0.23)
            pygame.draw.circle(big, (255, 255, 255), (c - s * 0.08, c - s * 0.08), s * 0.06)
        return _ss(size, paint)

    return draw.cached(("mf_mine", size, hot), make)


def cross_sprite(size: int) -> pygame.Surface:
    def make():
        def paint(big, ss):
            s = size * ss
            for a, b in (((0.28, 0.28), (0.72, 0.72)), ((0.72, 0.28), (0.28, 0.72))):
                pygame.draw.line(big, (255, 96, 104), (s * a[0], s * a[1]), (s * b[0], s * b[1]), max(2, int(s * 0.09)))
        return _ss(size, paint)

    return draw.cached(("mf_cross", size), make)


def face_sprite(kind: str, size: int) -> pygame.Surface:
    """Restart button face: idle, worry (while pressing), dead, cool."""
    def make():
        def paint(big, ss):
            s = size * ss
            c = s / 2
            fill = (255, 206, 92)
            pygame.draw.circle(big, (255, 160, 60), (c, c), s * 0.48)
            pygame.draw.circle(big, fill, (c, c - s * 0.015), s * 0.45)
            ink = (40, 30, 24)
            ew = max(2, int(s * 0.05))
            if kind == "dead":
                for dx in (-0.16, 0.16):
                    x, y = c + s * dx, c - s * 0.08
                    d = s * 0.06
                    pygame.draw.line(big, ink, (x - d, y - d), (x + d, y + d), ew)
                    pygame.draw.line(big, ink, (x + d, y - d), (x - d, y + d), ew)
            elif kind == "cool":
                pygame.draw.rect(big, ink, (c - s * 0.31, c - s * 0.15, s * 0.28, s * 0.14), border_radius=int(s * 0.04))
                pygame.draw.rect(big, ink, (c + s * 0.03, c - s * 0.15, s * 0.28, s * 0.14), border_radius=int(s * 0.04))
                pygame.draw.line(big, ink, (c - s * 0.05, c - s * 0.12), (c + s * 0.05, c - s * 0.12), ew)
            else:
                r = s * (0.07 if kind == "worry" else 0.055)
                for dx in (-0.16, 0.16):
                    pygame.draw.circle(big, ink, (c + s * dx, c - s * 0.08), r)
            if kind == "worry":
                pygame.draw.circle(big, ink, (c, c + s * 0.2), s * 0.06, ew)
            elif kind == "dead":
                pygame.draw.arc(big, ink, (c - s * 0.16, c + s * 0.12, s * 0.32, s * 0.2), math.radians(20),
                                math.radians(160), ew)
            else:
                pygame.draw.arc(big, ink, (c - s * 0.2, c + s * 0.02, s * 0.4, s * 0.28), math.radians(200),
                                math.radians(340), ew)
        return _ss(size, paint)

    return draw.cached(("mf_face", kind, size), make)


# --------------------------------------------------------------------------- scene


class Minefield(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.cols, self.rows, self.mines = SIZES.get(mode or "Beginner", SIZES["Beginner"])
        self.backdrop = Backdrop(colors=(theme.ORANGE, theme.VIOLET, theme.CYAN), seed=9)
        self.rng = random.Random()
        self.field = Field(self.cols, self.rows, self.mines, self.rng)
        self.cell = int(min(56, (WIDTH - 64) // self.cols, (HEIGHT - 176) // self.rows))
        self.bw, self.bh = self.cols * self.cell, self.rows * self.cell
        self.ox = (WIDTH - self.bw) // 2
        self.oy = 128 + (HEIGHT - 128 - 20 - self.bh) // 2
        self.vis = [V_HIDDEN] * self.field.n
        # one surface holds panel, shadow and every tile, so the whole field is a single blit per frame
        self.bg = pygame.Surface((self.bw + 2 * PAD, self.bh + 2 * PAD), pygame.SRCALPHA)
        panel = pygame.Rect(PAD, PAD, self.bw, self.bh).inflate(24, 24)
        draw.shadow(self.bg, panel, 18, blur=14, offset=(0, 8), alpha=110)
        draw.round_rect(self.bg, panel, (*theme.BG_2, 235), 16, 1, (*theme.BORDER, 160))
        self.board = self.bg.copy()
        self.phase = "ready"            # ready | play | boom | win | over
        self.elapsed = 0.0
        self.flag_mode = False
        self.cursor = (self.cols // 2, self.rows // 2)   # (col, row)
        self.hover: int | None = None
        self.press: dict | None = None
        self.pending: list[tuple[float, int]] = []       # (time to show, cell) for ripple reveals
        self.pops: dict[int, float] = {}
        self.warn: dict[int, float] = {}
        self.boom_queue: list[tuple[float, int]] = []
        self.win_wave: list[tuple[float, int]] = []
        self.end_timer = 0.0
        self.clicks = 0
        self.flags_placed = 0
        self.face_hold = False
        self.face_rect = pygame.Rect(0, 0, 60, 60)
        self.face_rect.center = (WIDTH // 2, 54)
        self.seg_rect = pygame.Rect(236, 30, 212, 48)
        for i in range(self.field.n):
            self._paint(i)

        a = self.audio
        a.define("mf_open", wave="triangle", freq=720, freq_end=520, duration=0.06, attack=0.001, decay=0.03,
                 sustain=0.2, volume=0.25)
        a.define("mf_flag", wave="square", freq=420, freq_end=620, duration=0.07, duty=0.3, volume=0.2)
        a.define("mf_unflag", wave="square", freq=520, freq_end=330, duration=0.07, duty=0.3, volume=0.18)
        a.warm("mf_open", "mf_flag", "mf_unflag", "explode", "win", "lose", "error")

    # ------------------------------------------------------------------ geometry
    def cell_rect(self, i: int) -> pygame.Rect:
        r, c = divmod(i, self.cols)
        return pygame.Rect(self.ox + c * self.cell, self.oy + r * self.cell, self.cell, self.cell)

    def cell_at(self, pos) -> int | None:
        x, y = pos[0] - self.ox, pos[1] - self.oy
        if 0 <= x < self.bw and 0 <= y < self.bh:
            return (y // self.cell) * self.cols + x // self.cell
        return None

    # ------------------------------------------------------------------ painting (cached tiles)
    def _tile(self, kind: str, checker: int) -> pygame.Surface:
        size = self.cell - 2

        def make():
            if kind == "hidden":
                top = theme.mix(theme.SURFACE_3, theme.BORDER, 0.5 + 0.18 * checker)
                bot = theme.mix(theme.SURFACE_2, theme.SURFACE_3, 0.2 + 0.25 * checker)
                s = draw.gradient_round_rect((size, size), 6, top, bot).copy()
                hl = pygame.Surface((size - 8, 2), pygame.SRCALPHA)
                hl.fill((255, 255, 255, 46))
                s.blit(hl, (4, 2))
                return s
            if kind == "hot":
                return draw.gradient_round_rect((size, size), 6, (255, 110, 100), (196, 40, 62))
            if kind == "mine":
                return draw.round_rect_surface((size, size), 6, theme.mix(theme.BG_2, theme.RED, 0.22), 1,
                                               (*theme.mix(theme.BORDER, theme.RED, 0.5), 255))
            return draw.round_rect_surface((size, size), 6, theme.mix(theme.BG, theme.SURFACE, 0.55), 1,
                                           (*theme.mix(theme.SURFACE_2, theme.BG, 0.5), 255))

        return draw.cached(("mf_tile", kind, size, checker), make)

    def _paint(self, i: int) -> None:
        r, c = divmod(i, self.cols)
        x, y = PAD + c * self.cell + 1, PAD + r * self.cell + 1
        s = self.cell - 2
        v = self.vis[i]
        self.board.blit(self.bg, (x - 1, y - 1), (x - 1, y - 1, self.cell, self.cell))
        chk = (r + c) % 2
        mid = (x + s // 2, y + s // 2)
        if v in (V_HIDDEN, V_FLAG):
            self.board.blit(self._tile("hidden", chk), (x, y))
            if v == V_FLAG:
                fs = int(s * 0.82)
                spr = flag_sprite(fs)
                self.board.blit(spr, spr.get_rect(center=mid))
        elif v == V_OPEN:
            self.board.blit(self._tile("open", chk), (x, y))
            n = self.field.count[i]
            if n:
                img = _digit(n, self.cell)
                self.board.blit(img, img.get_rect(center=mid))
        elif v in (V_MINE, V_BOOM):
            self.board.blit(self._tile("hot" if v == V_BOOM else "mine", chk), (x, y))
            spr = mine_sprite(int(s * 0.84), v == V_BOOM)
            self.board.blit(spr, spr.get_rect(center=mid))
        elif v == V_WRONG:
            self.board.blit(self._tile("hidden", chk), (x, y))
            spr = flag_sprite(int(s * 0.82))
            self.board.blit(spr, spr.get_rect(center=mid))
            cs = cross_sprite(s)
            self.board.blit(cs, cs.get_rect(center=mid))

    def _set_vis(self, i: int, v: int) -> None:
        if self.vis[i] != v:
            self.vis[i] = v
            self._paint(i)

    # ------------------------------------------------------------------ actions
    def start_if_needed(self) -> None:
        if self.phase == "ready":
            self.phase = "play"

    def act(self, i: int, force_flag: bool = False) -> None:
        """Primary action on a cell: reveal, flag (in flag mode), or chord on a number."""
        f = self.field
        if self.phase not in ("ready", "play"):
            return
        st = f.state[i]
        if st == OPEN:
            self.chord(i)
            return
        if force_flag or self.flag_mode:
            self.flag(i)
            return
        if st == FLAG:
            self.audio.play("error", 0.35, cooldown=0.12)
            self.warn[i] = self.time
            return
        self.reveal(i)

    def flag(self, i: int) -> None:
        f = self.field
        if self.phase not in ("ready", "play") or f.state[i] == OPEN:
            return
        st = f.toggle_flag(i)
        self.clicks += 1
        self._set_vis(i, V_FLAG if st == FLAG else V_HIDDEN)
        self.pops[i] = self.time
        r = self.cell_rect(i)
        if st == FLAG:
            self.flags_placed += 1
            self.audio.play("mf_flag", 1.0)
            pop_sparks(self.particles, r.centerx, r.centery, theme.RED, 6, 270, 60, 0.4)
        else:
            self.audio.play("mf_unflag", 1.0)

    def reveal(self, i: int) -> None:
        f = self.field
        self.start_if_needed()
        self.clicks += 1
        cells, hit = f.reveal(i)
        self._after_open(cells, hit, i)

    def chord(self, i: int) -> None:
        f = self.field
        targets = f.chord_targets(i)
        if targets is None:
            # numbers and flags disagree: wiggle the neighbours so the player sees why nothing happened
            self.audio.play("error", 0.35, cooldown=0.12)
            for j in f.nbrs[i]:
                if f.state[j] == HIDDEN:
                    self.warn[j] = self.time
            self.warn[i] = self.time
            return
        if not targets:
            return
        self.clicks += 1
        cells, hit = f.chord(i)
        self._after_open(cells, hit, i)

    def _after_open(self, cells, hit: bool, origin: int) -> None:
        f = self.field
        if not cells:
            return
        for i, d in cells:
            if f.mine[i]:
                continue
            self.pending.append((self.time + min(d, 30) * RIPPLE_STEP, i))
        if len(cells) > 3:
            self.audio.play("mf_open", 0.6, pitch=0.8)
        else:
            self.audio.play("mf_open", 0.8)
        if hit:
            self._start_boom()
        elif f.won:
            self._start_win(origin)

    # ------------------------------------------------------------------ boom / win
    def _start_boom(self) -> None:
        f = self.field
        self.phase = "boom"
        hit = f.exploded
        hr, hc = divmod(hit, self.cols)
        mines = [i for i in range(f.n) if f.mine[i] and f.state[i] != FLAG and i != hit]
        mines.sort(key=lambda i: math.hypot(i // self.cols - hr, i % self.cols - hc))
        n = max(1, len(mines))
        # the chain starts slowly and speeds up, so it reads as a spreading blast
        self.boom_queue = [(self.time + 0.55 + 1.3 * ((k / n) ** 0.8), i) for k, i in enumerate(mines)]
        self._explode(hit, big=True)
        self.shake.add(0.8)
        self.flash.trigger(theme.RED, 0.35)
        self.hitstop(0.08)
        self.pending = [(t, i) for t, i in self.pending if i != hit]

    def _explode(self, i: int, big: bool = False) -> None:
        r = self.cell_rect(i)
        self._set_vis(i, V_BOOM if big else V_MINE)
        cols = [theme.ORANGE, theme.AMBER, theme.RED, theme.WHITE]
        pop_burst(self.particles, r.centerx, r.centery, theme.ORANGE, 26 if big else 9, 1.0 if big else 0.55, colors=cols)
        self.particles.emit(r.centerx, r.centery, 1, theme.ORANGE, speed=(0, 0), life=(0.3, 0.4), size=(self.cell * 0.3, 0),
                            end_size=1.6, kind="ring", drag=0)
        self.audio.play("explode", 0.7 if big else 0.4, pitch=self.rng.choice((0.85, 1.0, 1.15)), cooldown=0.0 if big else 0.05)
        self.shake.add(0.12 if not big else 0.0)

    def _start_win(self, origin: int) -> None:
        f = self.field
        self.phase = "win"
        hr, hc = divmod(origin, self.cols)
        order = [i for i in range(f.n) if f.mine[i] and f.state[i] != FLAG]
        for i in order:
            f.state[i] = FLAG
            f.flags += 1
        cells = list(range(f.n))
        cells.sort(key=lambda i: math.hypot(i // self.cols - hr, i % self.cols - hc))
        self.win_wave = [(self.time + 0.25 + 0.9 * k / len(cells), i) for k, i in enumerate(cells)]
        self.audio.play("win", 0.9)
        self.flash.trigger(theme.GREEN, 0.12)

    def _finish(self) -> None:
        f = self.field
        t = round(self.elapsed, 2)
        bbbv = f.bbbv() if f.placed else 0
        opened = f.opened
        if self.phase == "win":
            stats = [("Time", f"{t:.1f}s"), ("3BV", bbbv), ("3BV per sec", f"{bbbv / max(t, 0.1):.2f}"),
                     ("Clicks", self.clicks)]
            self.game_over(t, won=True, title="Field cleared", subtitle=f"{self.mode}: {t:.1f} seconds", stats=stats,
                           delay=1.0)
        else:
            pct = int(100 * opened / max(1, f.n - f.mines))
            stats = [("Time", f"{t:.1f}s"), ("Cleared", f"{pct}%"), ("Flags placed", self.flags_placed),
                     ("Clicks", self.clicks)]
            self.game_over(t, won=False, title="Boom!", subtitle="You hit a mine. Wrong flags are crossed out.",
                           stats=stats, delay=0.7, submit=False)
        self.phase = "over"

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        if self.frozen:
            return
        if self.phase == "play":
            self.elapsed += dt
            self.score = self.elapsed
        self._tick_effects()
        if self.phase in ("ready", "play"):
            self._input(dt)
        if self.phase == "boom" and not self.boom_queue:
            self.end_timer += dt
            if self.end_timer > 0.5:
                self._wrong_flags()
                self._finish()
        elif self.phase == "win" and not self.win_wave and not self.pending:
            self.end_timer += dt
            if self.end_timer > 0.25:
                self._finish()
        if self.input.pressed("restart") and not self.over:
            self.restart()

    def _wrong_flags(self) -> None:
        f = self.field
        for i in range(f.n):
            if f.state[i] == FLAG and not f.mine[i]:
                self._set_vis(i, V_WRONG)

    def _tick_effects(self) -> None:
        f = self.field
        if self.pending:
            keep = []
            for t, i in self.pending:
                if t <= self.time:
                    if f.state[i] == OPEN:
                        self._set_vis(i, V_OPEN)
                        self.pops[i] = self.time
                else:
                    keep.append((t, i))
            self.pending = keep
        if self.boom_queue:
            keep = []
            for t, i in self.boom_queue:
                if t <= self.time:
                    self._explode(i)
                else:
                    keep.append((t, i))
            self.boom_queue = keep
        if self.win_wave:
            keep = []
            for t, i in self.win_wave:
                if t <= self.time:
                    if f.state[i] == FLAG and self.vis[i] != V_FLAG:
                        self._set_vis(i, V_FLAG)
                        r = self.cell_rect(i)
                        pop_sparks(self.particles, r.centerx, r.centery, theme.GREEN, 4, 270, 80, 0.5)
                    self.pops[i] = self.time
                else:
                    keep.append((t, i))
            self.win_wave = keep
        if self.pops:
            self.pops = {i: t for i, t in self.pops.items() if self.time - t < POP_TIME}
        if self.warn:
            self.warn = {i: t for i, t in self.warn.items() if self.time - t < 0.4}

    # ------------------------------------------------------------------ input
    def _input(self, dt: float) -> None:
        inp = self.input
        f = self.field
        mx, my = inp.mouse_pos
        # header widgets
        if inp.clicked(1):
            if self.face_rect.collidepoint(inp.mouse_pos):
                self.audio.play("click")
                self.restart()
                return
            if self.seg_rect.collidepoint(inp.mouse_pos):
                self._toggle_mode()
                return
        if inp.pressed("tab_next"):
            self._toggle_mode()
        # mouse / touch
        if inp.last_device == "mouse":
            self.hover = self.cell_at((mx, my))
        else:
            self.hover = None
        if inp.clicked(1):
            i = self.cell_at(inp.mouse_pos)
            if i is not None:
                self.press = {"i": i, "t": 0.0, "fired": False}
                if inp.last_device == "mouse":
                    self.cursor = (i % self.cols, i // self.cols)
        if self.press is not None:
            self.press["t"] += dt
            self.face_hold = True
            p = self.press
            if inp.mouse_down(1) and not p["fired"] and p["t"] >= LONG_PRESS and f.state[p["i"]] != OPEN:
                p["fired"] = True
                self.flag(p["i"])
                self.shake.add(0.06)
            if inp.mouse_up(1):
                i = self.cell_at(inp.mouse_pos)
                if not p["fired"] and i == p["i"]:
                    self.act(i)
                self.press = None
                self.face_hold = False
            elif not inp.mouse_down(1):
                self.press = None
                self.face_hold = False
        if inp.clicked(3):
            i = self.cell_at(inp.mouse_pos)
            if i is not None:
                self.cursor = (i % self.cols, i // self.cols)
                self.flag(i)
        if inp.clicked(2):
            i = self.cell_at(inp.mouse_pos)
            if i is not None and f.state[i] == OPEN:
                self.chord(i)
        # keyboard
        moved = False
        for name, dx, dy in (("left", -1, 0), ("right", 1, 0), ("up", 0, -1), ("down", 0, 1)):
            if inp.nav(name):
                cx = int(clamp(self.cursor[0] + dx, 0, self.cols - 1))
                cy = int(clamp(self.cursor[1] + dy, 0, self.rows - 1))
                if (cx, cy) != self.cursor:
                    self.cursor = (cx, cy)
                    moved = True
        if moved:
            self.audio.play("hover", 0.35, cooldown=0.03)
        ci = self.cursor[1] * self.cols + self.cursor[0]
        if inp.pressed("confirm"):
            self.act(ci)
        if inp.key_pressed(pygame.K_f):
            self.flag(ci)

    def _toggle_mode(self) -> None:
        self.flag_mode = not self.flag_mode
        self.audio.play("toggle")

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        sx, sy = self.shake.offset
        self._draw_header(surf)
        surf.blit(self.board, (self.ox - PAD + sx, self.oy - PAD + sy))
        self._draw_overlays(surf, sx, sy)
        self.draw_fx(surf)

    def _draw_overlays(self, surf, sx, sy):
        t = self.time
        f = self.field
        if self.pops:
            for i, t0 in self.pops.items():
                k = (t - t0) / POP_TIME
                a = max(0, min(255, int(120 * (1 - min(k, 1.0)) ** 2)))
                if a > 4:
                    r = self.cell_rect(i).move(sx, sy).inflate(-2, -2)
                    draw.round_rect(surf, r, (255, 255, 255, a - a % 12), 6)
        for i, t0 in self.warn.items():
            k = (t - t0) / 0.4
            r = self.cell_rect(i).move(sx, sy).inflate(-2, -2)
            a = max(0, min(255, int(150 * (1 - k))))
            if a > 4:
                draw.round_rect(surf, r, (255, 96, 104, a - a % 12), 6)
        show_cursor = self.phase in ("ready", "play") and (self.input.last_device in ("keyboard", "gamepad")
                                                           or self.hover is not None)
        if show_cursor:
            if self.hover is not None and self.input.last_device == "mouse":
                ci = self.hover
            else:
                ci = self.cursor[1] * self.cols + self.cursor[0]
            r = self.cell_rect(ci).move(sx, sy)
            pulse = 0.5 if self.reduced_motion else 0.5 + 0.5 * math.sin(self.time * 6)
            col = theme.RED if self.flag_mode else theme.CYAN
            draw.round_rect(surf, r.inflate(-2, -2), (*col, 40), 6)
            draw.outline_rect(surf, r.inflate(2, 2), (*col, int(180 + 70 * pulse)), 8, 2)
            # chord preview: show which neighbours would open
            if f.state[ci] == OPEN and f.count[ci] and f.flag_count_around(ci) == f.count[ci]:
                for j in f.nbrs[ci]:
                    if f.state[j] == HIDDEN:
                        draw.outline_rect(surf, self.cell_rect(j).move(sx, sy).inflate(-4, -4), (*theme.GREEN, 170), 6, 2)
        if self.press is not None and self.press["t"] > 0.12 and not self.press["fired"] \
                and f.state[self.press["i"]] != OPEN:
            # long-press ring: fills up as the flag is about to be placed
            r = self.cell_rect(self.press["i"]).move(sx, sy)
            k = clamp(self.press["t"] / LONG_PRESS)
            draw.arc(surf, theme.AMBER, r.center, self.cell * 0.42, -math.pi / 2, -math.pi / 2 + math.tau * k, 3)

    def _draw_header(self, surf):
        f = self.field
        cy = 54
        # mine counter
        left = f.mines - f.flags
        icons.draw_icon(surf, "bomb", (88, cy), 30, theme.ORANGE)
        draw_vtext(surf, f"{left:03d}" if left >= 0 else f"-{abs(left):02d}", (116, cy), 28, theme.TEXT, anchor="midleft",
                   weight=1.1, glow=theme.ORANGE, glow_strength=0.4)
        draw_vtext(surf, "MINES LEFT", (66, cy + 38), 12, theme.TEXT_DIM, anchor="midleft")
        # dig / flag toggle (touch friendly)
        seg = self.seg_rect
        draw.round_rect(surf, seg, theme.SURFACE, 14, 1, theme.BORDER)
        half = pygame.Rect(seg.x + 3, seg.y + 3, seg.w // 2 - 3, seg.h - 6)
        on = half.move(0 if not self.flag_mode else seg.w // 2, 0)
        accent = theme.RED if self.flag_mode else theme.CYAN
        draw.round_rect(surf, on, (*accent, 255), 11)
        icons.draw_icon(surf, "search", (half.x + 30, seg.centery), 20,
                        theme.TEXT_DARK if not self.flag_mode else theme.TEXT_DIM)
        draw_vtext(surf, "DIG", (half.x + 48, seg.centery), 15, theme.TEXT_DARK if not self.flag_mode else theme.TEXT_DIM,
                   anchor="midleft", weight=1.1)
        h2 = half.move(seg.w // 2, 0)
        icons.draw_icon(surf, "flag", (h2.x + 28, seg.centery), 20, theme.TEXT if self.flag_mode else theme.TEXT_DIM)
        draw_vtext(surf, "FLAG", (h2.x + 46, seg.centery), 15, theme.TEXT if self.flag_mode else theme.TEXT_DIM,
                   anchor="midleft", weight=1.1)
        draw_vtext(surf, "E / TAB TO SWITCH", (seg.centerx, cy + 38), 12, theme.TEXT_DIM, anchor="center")
        # face
        kind = {"boom": "dead", "over": "dead" if not self.field.won else "cool", "win": "cool"}.get(self.phase)
        if kind is None:
            kind = "worry" if self.face_hold else "idle"
        hot = self.face_rect.collidepoint(self.input.mouse_pos) and self.input.last_device == "mouse"
        size = 56 + (4 if hot else 0)
        spr = face_sprite(kind, size)
        draw.glow(surf, self.face_rect.center, 52, theme.AMBER, 0.25 if hot else 0.12)
        surf.blit(spr, spr.get_rect(center=self.face_rect.center))
        if self.phase in ("ready", "play"):      # the status line below needs the room once a round ends
            draw_vtext(surf, "R: RESTART", (self.face_rect.centerx, cy + 38), 12, theme.TEXT_DIM, anchor="center")
        # timer + best
        secs = min(int(self.elapsed), 999)
        icons.draw_icon(surf, "timer", (WIDTH - 214, cy), 28, theme.CYAN)
        draw_vtext(surf, f"{secs:03d}", (WIDTH - 66, cy), 28, theme.TEXT, anchor="midright", weight=1.1,
                   glow=theme.CYAN, glow_strength=0.4)
        best = self.best
        txt = f"BEST {self.info.fmt(best)}" if best is not None else "NO BEST YET"
        draw_vtext(surf, txt, (WIDTH - 66, cy + 38), 12, theme.TEXT_DIM, anchor="midright")
        # help line (becomes the start prompt until the first dig)
        if self.phase == "ready":
            a = int(150 + 105 * (0.5 + 0.5 * math.sin(self.time * 4)))
            start = "TAP ANY SQUARE" if self.input.last_device in ("mouse", "touch") else "PRESS SPACE ON ANY SQUARE"
            draw_vtext(surf, f"{start}: THE FIRST DIG IS ALWAYS SAFE", (WIDTH // 2, 112), 14, theme.TEXT,
                       anchor="center", weight=1.0, alpha=a)
        elif self.phase in ("win", "over") and f.won:
            draw_vtext(surf, "FIELD CLEARED", (WIDTH // 2, 112), 16, theme.GREEN, anchor="center", weight=1.1,
                       glow=theme.GREEN, glow_strength=0.6)
        elif self.phase in ("boom", "over"):
            draw_vtext(surf, "BOOM!", (WIDTH // 2, 112), 16, theme.RED, anchor="center", weight=1.1,
                       glow=theme.RED, glow_strength=0.6)
        elif self.phase == "play":
            draw_text(surf, "Click reveal   Right-click, long-press or F flag   Click a number to chord",
                      (WIDTH // 2, 112), 14, theme.TEXT_FAINT, anchor="center")


def _digit(n: int, cell: int) -> pygame.Surface:
    from ...gfx.text import vtext

    return vtext(str(n), cell * 0.44, NUM_COLORS[n], 1.25)

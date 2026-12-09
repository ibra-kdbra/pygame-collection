"""Noughts & Crosses gameplay: classic 3x3 and the 9x9 ultimate variant, best of five."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, out_back, out_cubic
from ...gfx import draw, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_text, draw_vtext, measure
from ...ui import hud
from ..base import GameScene
from .rules import (
    FULL,
    UBoard,
    UltimateSearch,
    WIN,
    classic_cpu_move,
    opening_move,
    winning_line,
)

CROSS, NOUGHT = 1, 2
COLORS = {CROSS: theme.CYAN, NOUGHT: theme.PINK}
ROUNDS = 5
TO_WIN = 3
STROKE_TIME = 0.30
LINE_TIME = 0.5


def pop_burst(particles, x, y, color, count=14, power=1.0, colors=None):
    """Particle burst without per-particle glow textures (those are costly to build when sizes vary)."""
    particles.emit(x, y, count, color, speed=(80 * power, 300 * power), life=(0.3, 0.7), size=(2, 4.5), drag=3.0,
                   colors=colors)
    particles.emit(x, y, max(2, count // 4), color, speed=(20, 80 * power), life=(0.4, 0.8), size=(4, 7), drag=4.0,
                   colors=colors)


def pop_sparks(particles, x, y, color, count=8, direction=270.0, spread=60.0, power=1.0):
    particles.emit(x, y, count, color, speed=(150 * power, 400 * power), angle=(direction - spread, direction + spread),
                   life=(0.15, 0.4), size=(1.5, 3), kind="spark", drag=4.0)


# --------------------------------------------------------------------------- mark sprites


def _ss_mark(kind: int, r: float, color, ss: int = 3) -> pygame.Surface:
    """Anti-aliased finished mark with a soft halo, centred on a square surface."""
    pad = int(r * 0.9) + 6
    size = int(2 * r) + 2 * pad
    big = pygame.Surface((size * ss, size * ss), pygame.SRCALPHA)
    c = size * ss / 2
    w = max(3.0, r * 0.34) * ss
    col = (*color[:3], 255)
    if kind == CROSS:
        k = r * ss * 0.86
        for a, b in (((-k, -k), (k, k)), ((k, -k), (-k, k))):
            pygame.draw.line(big, col, (c + a[0], c + a[1]), (c + b[0], c + b[1]), int(w))
            pygame.draw.circle(big, col, (c + a[0], c + a[1]), w / 2)
            pygame.draw.circle(big, col, (c + b[0], c + b[1]), w / 2)
    else:
        pygame.draw.circle(big, col, (c, c), r * ss, int(w))
    base = pygame.transform.smoothscale(big, (size, size))
    halo = pygame.transform.gaussian_blur(base, max(2, int(r * 0.28)))
    halo.fill((255, 255, 255, 110), special_flags=pygame.BLEND_RGBA_MULT)
    halo.blit(base, (0, 0))
    return halo


def mark_sprite(kind: int, r: float, color=None) -> pygame.Surface:
    color = color or COLORS[kind]
    return draw.cached(("nmark", kind, round(r), tuple(color)), lambda: _ss_mark(kind, round(r), color))


def draw_mark_anim(surf, kind: int, cx: float, cy: float, r: float, color, t: float) -> None:
    """Draw a mark being stroked in (t = 0..1) directly with anti-aliased primitives."""
    w = max(3, int(r * 0.34))
    if kind == CROSS:
        k = r * 0.86
        a = clamp(t * 2.0)
        b = clamp(t * 2.0 - 1.0)
        if a > 0:
            draw.line(surf, color, (cx - k, cy - k), (cx - k + 2 * k * a, cy - k + 2 * k * a), w)
        if b > 0:
            draw.line(surf, color, (cx + k, cy - k), (cx + k - 2 * k * b, cy - k + 2 * k * b), w)
    elif t > 0.02:
        draw.arc(surf, color, (cx, cy), r, -math.pi / 2, -math.pi / 2 + math.tau * t, w)
    tip = (cx, cy)
    draw.glow(surf, tip, int(r * 1.5), color, 0.22 * (1 - abs(t - 0.5) * 0.4))


# --------------------------------------------------------------------------- scene


class Noughts(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.ultimate = mode == "Ultimate"
        self.two_player = mode == "2 Players"
        self.humans = {CROSS, NOUGHT} if self.two_player else {CROSS}
        self.names = {CROSS: "Player 1", NOUGHT: "Player 2"} if self.two_player else {CROSS: "You", NOUGHT: "CPU"}
        self.backdrop = Backdrop(colors=(theme.CYAN, theme.VIOLET, theme.PINK), seed=11)
        self.rng = random.Random(random.getrandbits(32))

        # board geometry (1280x720 canvas)
        if self.ultimate:
            self.cell, self.gap, self.tile = 54, 14, 48
        else:
            self.cell, self.gap, self.tile = 148, 0, 136
        self.side = 3 * self.cell if not self.ultimate else 9 * self.cell + 2 * self.gap
        self.ox = (WIDTH - self.side) // 2
        self.oy = (HEIGHT - self.side) // 2 + (22 if self.ultimate else 14)
        self.mark_r = self.cell * 0.27 if not self.ultimate else 12.5
        self.big_r = 0.0 if not self.ultimate else 56.0
        self._static = self._build_static()

        # match state
        self.round = 0
        self.wins = {CROSS: 0, NOUGHT: 0}
        self.draws = 0
        self.results: list[int] = []     # winner per finished round: 1, 2 or 3 (draw)
        self.moves = {CROSS: 0, NOUGHT: 0}
        self.phase = "play"              # play | round_end | match_end
        self.cursor = (1, 1) if not self.ultimate else (4, 4)
        self.hover: tuple[int, int] | None = None
        self.placed_any = False
        self.round_t = 0.0
        self.banner = ""
        self.banner_color = theme.TEXT
        self.intro = 0.0
        self.deny_t = -9.0
        self.win_pop = {CROSS: -9.0, NOUGHT: -9.0}
        self.hint_flash = ""
        self._new_round()

        a = self.audio
        a.define("nc_x", wave="triangle", freq=640, freq_end=900, duration=0.1, attack=0.002, decay=0.05,
                 sustain=0.3, volume=0.34)
        a.define("nc_o", wave="triangle", freq=470, freq_end=330, duration=0.12, attack=0.002, decay=0.06,
                 sustain=0.3, volume=0.34)
        a.define("nc_local", wave="square", freq=700, freq_end=None, duration=0.2, volume=0.22, duty=0.25,
                 arp=((0.07, 1.25), (0.14, 1.5)))
        a.warm("nc_x", "nc_o", "win", "lose", "error", "tick", "nc_local")

    # ------------------------------------------------------------------ geometry
    def _cell_origin(self, gr: int, gc: int) -> tuple[int, int]:
        g = self.gap
        return self.ox + gc * self.cell + (gc // 3) * g, self.oy + gr * self.cell + (gr // 3) * g

    def cell_rect(self, gr: int, gc: int) -> pygame.Rect:
        x, y = self._cell_origin(gr, gc)
        return pygame.Rect(x, y, self.cell, self.cell)

    def cell_center(self, gr: int, gc: int) -> tuple[float, float]:
        x, y = self._cell_origin(gr, gc)
        return x + self.cell / 2, y + self.cell / 2

    def board_rect(self, b: int) -> pygame.Rect:
        x, y = self._cell_origin((b // 3) * 3, (b % 3) * 3)
        return pygame.Rect(x, y, 3 * self.cell, 3 * self.cell)

    def idx_to_rc(self, idx: int) -> tuple[int, int]:
        if not self.ultimate:
            return divmod(idx, 3)
        b, c = divmod(idx, 9)
        return (b // 3) * 3 + c // 3, (b % 3) * 3 + c % 3

    def rc_to_idx(self, gr: int, gc: int) -> int:
        if not self.ultimate:
            return gr * 3 + gc
        return ((gr // 3) * 3 + gc // 3) * 9 + (gr % 3) * 3 + gc % 3

    def hit_test(self, pos) -> tuple[int, int] | None:
        n = 9 if self.ultimate else 3
        for gr in range(n):
            for gc in range(n):
                if self.cell_rect(gr, gc).collidepoint(pos):
                    return gr, gc
        return None

    # ------------------------------------------------------------------ static layer
    def _build_static(self) -> pygame.Surface:
        pad = 28
        surf = pygame.Surface((self.side + pad * 2, self.side + pad * 2), pygame.SRCALPHA)
        n = 9 if self.ultimate else 3
        if self.ultimate:
            for b in range(9):
                r = self.board_rect(b).move(pad - self.ox, pad - self.oy).inflate(8, 8)
                draw.round_rect(surf, r, (*theme.SURFACE, 215), 14, 1, (*theme.BORDER, 200))
        else:
            r = pygame.Rect(pad, pad, self.side, self.side).inflate(18, 18)
            draw.round_rect(surf, r, (*theme.SURFACE, 150), 26, 1, (*theme.BORDER, 150))
        inset = (self.cell - self.tile) // 2
        for gr in range(n):
            for gc in range(n):
                x, y = self._cell_origin(gr, gc)
                t = pygame.Rect(x - self.ox + pad + inset, y - self.oy + pad + inset, self.tile, self.tile)
                shade = theme.SURFACE_2 if (gr + gc) % 2 == 0 else theme.mix(theme.SURFACE_2, theme.SURFACE, 0.5)
                draw.round_rect(surf, t, (*shade, 255 if self.ultimate else 235), 8 if self.ultimate else 20)
        return surf

    # ------------------------------------------------------------------ round flow
    def _new_round(self) -> None:
        self.starter = CROSS if self.round % 2 == 0 else NOUGHT
        self.turn = self.starter
        self.m = {CROSS: 0, NOUGHT: 0}           # classic masks
        self.ub = UBoard(self.starter)  # ultimate board
        self.marks: dict[int, list] = {}  # idx -> [player, t0]
        self.closed: dict[int, list] = {}  # ultimate: small board -> [status, t0]
        self.win_line: tuple | None = None
        self.last_idx = -1
        self.think_t = 0.0
        self.think_delay = 0.0
        self.search: UltimateSearch | None = None
        self.cpu_pick = -1
        self.phase = "play"
        self.round_t = 0.0
        self.intro = 0.0
        self._start_turn()

    def legal(self) -> list[int]:
        if self.ultimate:
            return self.ub.legal()
        used = self.m[CROSS] | self.m[NOUGHT]
        return [i for i in range(9) if not used & (1 << i)]

    def _start_turn(self) -> None:
        self.think_t = 0.0
        self.search = None
        self.cpu_pick = -1
        if self.turn not in self.humans:
            lo, hi = (0.75, 1.15) if self.ultimate else (0.5, 0.85)
            self.think_delay = self.rng.uniform(lo, hi)
            if self.ultimate:
                if self.moves_in_round() == 0:
                    self.cpu_pick = opening_move(self.ub, self.rng)
                else:
                    self.search = UltimateSearch(self.ub, self.rng, max_depth=5)
            else:
                self.cpu_pick = classic_cpu_move(self.m[self.turn], self.m[3 - self.turn], self.rng, 0.2)
        else:
            self._snap_cursor()

    def moves_in_round(self) -> int:
        return len(self.marks)

    def _snap_cursor(self) -> None:
        legal = [self.idx_to_rc(i) for i in self.legal()]
        if not legal or self.cursor in legal:
            return
        cr, cc = self.cursor
        self.cursor = min(legal, key=lambda p: (p[0] - cr) ** 2 + (p[1] - cc) ** 2)

    def _nav(self, dx: int, dy: int) -> bool:
        legal = [self.idx_to_rc(i) for i in self.legal()]
        cr, cc = self.cursor
        best, best_cost = None, 1e9
        for gr, gc in legal:
            ddx, ddy = gc - cc, gr - cr
            along = ddx * dx + ddy * dy
            if along <= 0:
                continue
            across = abs(ddx * dy) + abs(ddy * dx)
            cost = along + 1.6 * across
            if cost < best_cost:
                best, best_cost = (gr, gc), cost
        if best:
            self.cursor = best
            return True
        return False

    # ------------------------------------------------------------------ moves
    def place(self, idx: int) -> None:
        who = self.turn
        gr, gc = self.idx_to_rc(idx)
        cx, cy = self.cell_center(gr, gc)
        self.placed_any = True
        self.marks[idx] = [who, self.time]
        self.last_idx = idx
        self.moves[who] += 1
        color = COLORS[who]
        self.audio.play("nc_x" if who == CROSS else "nc_o")
        pop_burst(self.particles, cx, cy, color, 10 if not self.ultimate else 6, 0.45)
        self.shake.add(0.02 if self.ultimate else 0.04)
        winner = 0
        line_cells: list[tuple[float, float]] = []
        if self.ultimate:
            b = idx // 9
            before = self.ub.status[b]
            self.ub.play(idx)
            if self.ub.status[b] != before and self.ub.status[b] != 0:
                self.closed[b] = [self.ub.status[b], self.time]
                br = self.board_rect(b)
                if self.ub.status[b] == CROSS:
                    self.unlock("small_board")
                if self.ub.status[b] in (CROSS, NOUGHT):
                    pop_burst(self.particles, br.centerx, br.centery, COLORS[self.ub.status[b]], 12, 0.7)
                    self.audio.play("nc_local")
                    self.floaters.add(br.centerx, br.y - 8, "Board", COLORS[self.ub.status[b]], 16, 0.8, 24)
                    self.flash.trigger(COLORS[self.ub.status[b]], 0.06)
                    self.hitstop(0.04)
            if self.ub.winner:
                winner = self.ub.winner
                line = self.ub.macro_win_line()
                if line:
                    line_cells = [(self.board_rect(b2).centerx, self.board_rect(b2).centery) for b2 in line]
        else:
            self.m[who] |= 1 << idx
            if WIN[self.m[who]]:
                winner = who
                line = winning_line(self.m[who])
                line_cells = [self.cell_center(*self.idx_to_rc(i)) for i in line]
            elif (self.m[CROSS] | self.m[NOUGHT]) == FULL:
                winner = 3
        if winner:
            self._finish_round(winner, line_cells)
        else:
            self.turn = 3 - who
            self._start_turn()

    def _finish_round(self, winner: int, line_cells) -> None:
        self.phase = "round_end"
        self.round_t = 0.0
        self.results.append(winner)
        if winner == 3:
            self.draws += 1
            self.banner = "Round drawn"
            self.banner_color = theme.TEXT_DIM
            self.audio.play("tick", 0.8, pitch=0.7)
        else:
            self.wins[winner] += 1
            self.win_pop[winner] = self.time
            who = self.names[winner]
            self.banner = f"{who} win the round" if who == "You" else f"{who} wins the round"
            self.banner_color = COLORS[winner]
            good = winner in self.humans
            if winner == CROSS and not self.two_player:
                self.unlock("round_win")
            self.audio.play("win" if good else "lose", 0.8)
            self.flash.trigger(COLORS[winner], 0.12)
            self.shake.add(0.2 if not good else 0.12)
            if line_cells:
                self.win_line = (line_cells[0], line_cells[-1], winner, self.time)
                for px, py in line_cells:
                    pop_burst(self.particles, px, py, COLORS[winner], 10, 0.8, colors=[COLORS[winner], theme.WHITE])
        self.score = self.wins[CROSS]
        decided = self.wins[CROSS] >= TO_WIN or self.wins[NOUGHT] >= TO_WIN or len(self.results) >= ROUNDS
        if decided:
            self.phase = "match_end"
            self._end_match()

    def _end_match(self) -> None:
        wx, wo = self.wins[CROSS], self.wins[NOUGHT]
        if self.two_player:
            if wx == wo:
                title, won = "Match drawn", False
            else:
                title, won = f"Player {1 if wx > wo else 2} wins the match", True
            stats = [("Player 1 rounds", wx), ("Player 2 rounds", wo), ("Draws", self.draws),
                     ("Moves", self.moves[CROSS] + self.moves[NOUGHT])]
            self.game_over(wx, won=won, title=title, subtitle=f"{wx} - {wo}", stats=stats, delay=1.7, submit=False)
            return
        won = wx > wo
        if won:
            self.unlock("match_win")
            if wo == 0:
                self.unlock("clean_sweep")
            if self.ultimate:
                self.unlock("ultimate_win")
        title = "Match won" if won else ("Match drawn" if wx == wo else "Match lost")
        stats = [("Rounds won", wx), ("Rounds lost", wo), ("Draws", self.draws), ("Your moves", self.moves[CROSS])]
        self.game_over(wx, won=won, title=title, subtitle=f"{wx} - {wo} over {len(self.results)} rounds",
                       stats=stats, delay=1.7)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        if self.frozen:
            return
        self.intro = min(1.0, self.intro + dt * 3.0)
        if self.phase == "play":
            self._update_play(dt)
        elif self.phase == "round_end":
            self.round_t += dt
            skip = self.round_t > 0.7 and (self.input.clicked(1) or self.input.pressed("confirm"))
            if self.round_t > 2.3 or skip:
                self.round += 1
                self._new_round()
        else:
            self.round_t += dt

    def _update_play(self, dt: float) -> None:
        if self.turn in self.humans:
            self._human_turn()
            return
        # CPU turn: a believable pause, with the search spread across frames
        self.think_t += dt
        if self.search is not None and self.think_t > 0.08:
            self.search.step(0.003)
            ready = self.search.depth_done >= 3 or self.search.finished or self.think_t >= 1.8
            if ready and self.think_t >= self.think_delay:
                self.cpu_pick = self.search.choose()
        if self.cpu_pick >= 0 and self.think_t >= self.think_delay:
            pick = self.cpu_pick
            self.cpu_pick = -1
            if pick not in self.legal():
                pick = self.rng.choice(self.legal())
            self.place(pick)

    def _human_turn(self) -> None:
        inp = self.input
        legal = {self.idx_to_rc(i) for i in self.legal()}
        if inp.mouse_moved and inp.last_device == "mouse":
            cell = self.hit_test(inp.mouse_pos)
            self.hover = cell if cell in legal else None
            if self.hover:
                self.cursor = self.hover
        for name, dx, dy in (("left", -1, 0), ("right", 1, 0), ("up", 0, -1), ("down", 0, 1)):
            if inp.nav(name):
                self.hover = None
                if not self._nav(dx, dy):
                    self.audio.play("tick", 0.3, pitch=0.6, cooldown=0.08)
                else:
                    self.audio.play("hover", 0.5, cooldown=0.03)
        target = None
        if inp.clicked(1):
            cell = self.hit_test(inp.mouse_pos)
            if cell is not None:
                if cell in legal:
                    target = cell
                else:
                    self._deny(cell)
        elif inp.pressed("confirm"):
            if self.cursor in legal:
                target = self.cursor
            else:
                self._deny(self.cursor)
        if target is not None:
            self.hover = None
            self.place(self.rc_to_idx(*target))

    def _deny(self, cell) -> None:
        self.audio.play("error", 0.5, cooldown=0.15)
        self.deny_t = self.time
        self.shake.add(0.04)
        if self.ultimate and self.ub.next >= 0:
            self.hint_flash = "Play in the glowing board"
        else:
            self.hint_flash = "That square is taken"

    # ------------------------------------------------------------------ drawing
    def _pulse(self, speed: float = 3.0) -> float:
        return 0.5 if self.reduced_motion else 0.5 + 0.5 * math.sin(self.time * speed)

    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        sx, sy = self.shake.offset
        self._draw_header(surf)
        self._draw_cards(surf)
        self._draw_board(surf, sx, sy)
        self.draw_fx(surf)
        self._draw_footer(surf)

    # -- header
    def _draw_header(self, surf):
        cx = WIDTH // 2
        ty = 38 if self.ultimate else 52
        if self.phase in ("round_end", "match_end"):
            k = out_back(clamp(self.round_t / 0.35))
            size = 20 * (0.85 + 0.15 * k)
            # a small dot in the winner's colour; the text itself stays neutral
            w = measure(self.banner, size, 1.2)
            x0 = cx - (w + 22) // 2
            draw.circle(surf, self.banner_color, (x0 + 5, ty), 5)
            draw_vtext(surf, self.banner, (x0 + 22, ty), size, theme.TEXT, anchor="midleft", weight=1.2)
        else:
            draw_vtext(surf, f"Round {min(self.round + 1, ROUNDS)} of {ROUNDS}", (cx, ty), 20, theme.TEXT,
                       anchor="center", weight=1.2)
            if not self.ultimate:
                draw_vtext(surf, f"First to {TO_WIN} wins", (cx, 82), 12, theme.TEXT_DIM, anchor="center")
        py = 76 if self.ultimate else 118
        for i in range(ROUNDS):
            px = cx + (i - (ROUNDS - 1) / 2) * 34
            if i < len(self.results):
                r = self.results[i]
                if r == 3:
                    draw.circle(surf, theme.TEXT_FAINT, (px, py), 8, 2)
                    pygame.draw.line(surf, theme.TEXT_FAINT, (px - 4, py), (px + 4, py), 2)
                else:
                    draw.circle(surf, COLORS[r], (px, py), 9)
                    sprite = mark_sprite(r, 4, theme.TEXT_DARK)
                    surf.blit(sprite, sprite.get_rect(center=(px, py)))
            else:
                active = i == len(self.results) and self.phase == "play"
                col = theme.TEXT_DIM if active else theme.SURFACE_3
                draw.circle(surf, col, (px, py), 8 + (1.2 * self._pulse(4) if active else 0), 2)

    # -- cards
    def _draw_cards(self, surf):
        for who, x in ((CROSS, 48), (NOUGHT, WIDTH - 48 - 204)):
            rect = pygame.Rect(x, 190, 204, 270)
            active = self.phase == "play" and self.turn == who
            col = COLORS[who]
            # the player to move gets a lighter tile; no outline or halo
            hud.tile(surf, rect, color=theme.SURFACE_2 if active else theme.SURFACE)
            sprite = mark_sprite(who, 24, col)
            surf.blit(sprite, sprite.get_rect(center=(rect.centerx, rect.y + 66)))
            draw_vtext(surf, self.names[who], (rect.centerx, rect.y + 124), 16, theme.TEXT, anchor="center", weight=1.15)
            draw_vtext(surf, "ROUNDS", (rect.centerx, rect.y + 160), 10, theme.TEXT_FAINT, anchor="center", weight=1.05)
            pop = 1.0 + 0.25 * max(0.0, 1 - (self.time - self.win_pop[who]) * 3)
            draw_vtext(surf, str(self.wins[who]), (rect.centerx, rect.y + 198), 34 * pop, theme.TEXT, anchor="center",
                       weight=1.2)
            # status
            if self.phase == "play":
                human = who in self.humans
                if active:
                    if human:
                        txt = "Your turn" if not self.two_player else "Your move"
                        draw_vtext(surf, txt, (rect.centerx, rect.bottom - 24), 14, theme.TEXT, anchor="center",
                                   weight=1.1)
                    else:
                        self._draw_thinking(surf, rect.centerx, rect.bottom - 24, theme.TEXT_DIM)
            if who == self.starter and self.phase == "play":
                draw_vtext(surf, "STARTS", (rect.centerx, rect.y + 20), 10, theme.TEXT_FAINT, anchor="center",
                           weight=1.05)

    def _draw_thinking(self, surf, cx, cy, col):
        label = "Thinking"
        tw = measure(label, 13, 1.0)
        x0 = cx - (tw + 26) // 2
        draw_vtext(surf, label, (x0, cy), 13, col, anchor="midleft", weight=1.05)
        for i in range(3):
            ph = self.time * 6 - i * 0.9
            dy = -4 * max(0.0, math.sin(ph)) if not self.reduced_motion else 0
            draw.circle(surf, col, (x0 + tw + 8 + i * 8, cy + 5 + dy), 2)

    # -- board
    def _draw_board(self, surf, sx, sy):
        pad = 28
        stat = self._static
        if self.intro < 1.0:
            stat = stat.copy()
            stat.set_alpha(int(255 * out_cubic(self.intro)))
        surf.blit(stat, (self.ox - pad + sx, self.oy - pad + sy))
        human_turn = self.phase == "play" and self.turn in self.humans
        mover_col = COLORS[self.turn]
        legal = {self.idx_to_rc(i) for i in self.legal()} if self.phase == "play" else set()

        if self.ultimate:
            self._draw_board_focus(surf, sx, sy, mover_col)
        # hover / cursor highlight and ghost mark
        if human_turn:
            active = self.hover if (self.hover and self.input.last_device == "mouse") else self.cursor
            show = self.input.last_device in ("keyboard", "gamepad") or (self.hover is not None)
            if show and active in legal:
                r = self.cell_rect(*active).move(sx, sy)
                tile = r.inflate(-(self.cell - self.tile), -(self.cell - self.tile))
                a = int(34 + 26 * self._pulse(5))
                draw.round_rect(surf, tile, (*mover_col, a), 8 if self.ultimate else 20)
                draw.outline_rect(surf, tile.inflate(4, 4), (*mover_col, 230), 10 if self.ultimate else 22, 2)
                ghost = mark_sprite(self.turn, self.mark_r, mover_col)
                ghost = ghost.copy()
                ghost.set_alpha(80)
                surf.blit(ghost, ghost.get_rect(center=r.center))
        # marks
        for idx, (who, t0) in self.marks.items():
            gr, gc = self.idx_to_rc(idx)
            cx, cy = self.cell_center(gr, gc)
            cx += sx
            cy += sy
            if self.ultimate and idx // 9 in self.closed and self.closed[idx // 9][0] in (CROSS, NOUGHT):
                dim = 0.35
            else:
                dim = 1.0
            t = (self.time - t0) / STROKE_TIME
            if t < 1.0:
                draw_mark_anim(surf, who, cx, cy, self.mark_r, COLORS[who], t)
            else:
                spr = mark_sprite(who, self.mark_r, COLORS[who])
                if dim < 1.0:
                    spr = spr.copy()
                    spr.set_alpha(int(255 * dim))
                surf.blit(spr, spr.get_rect(center=(cx, cy)))
        if self.ultimate:
            self._draw_closed_boards(surf, sx, sy)
        # last move ring
        if self.last_idx >= 0 and self.phase == "play" and not (self.ultimate and self.last_idx // 9 in self.closed):
            gr, gc = self.idx_to_rc(self.last_idx)
            rr = self.cell_rect(gr, gc).move(sx, sy)
            draw.outline_rect(surf, rr.inflate(-(self.cell - self.tile) + 2, -(self.cell - self.tile) + 2),
                              (*COLORS[3 - self.turn], 90), 9 if self.ultimate else 21, 2)
        # win line
        if self.win_line:
            (ax, ay), (bx, by), who, t0 = self.win_line
            t = out_cubic(clamp((self.time - t0 - 0.15) / LINE_TIME))
            dx, dy = bx - ax, by - ay
            ln = math.hypot(dx, dy) or 1
            ext = (self.cell * 0.34) if not self.ultimate else self.cell * 1.3
            ux, uy = dx / ln, dy / ln
            p0 = (ax - ux * ext + sx, ay - uy * ext + sy)
            p1 = (ax - ux * ext + sx + (dx + 2 * ext * ux) * t, ay - uy * ext + sy + (dy + 2 * ext * uy) * t)
            col = COLORS[who]
            w = 9 if not self.ultimate else 12
            if t > 0:
                draw.line(surf, theme.mix(col, theme.BG, 0.5), p0, p1, w + 8)
                draw.line(surf, col, p0, p1, w)
                draw.line(surf, theme.mix(col, theme.WHITE, 0.6), p0, p1, max(2, w // 3))
                draw.glow(surf, p1, 32, col, 0.4)

    def _draw_board_focus(self, surf, sx, sy, col):
        """Dim boards you cannot play in and pulse the one(s) you can."""
        if self.phase != "play":
            return
        ub = self.ub
        pulse = self._pulse(4)
        for b in range(9):
            if ub.status[b] != 0:
                continue
            br = self.board_rect(b).move(sx, sy).inflate(8, 8)
            playable = ub.next < 0 or ub.next == b
            if playable:
                a = (150 + 90 * pulse) if ub.next == b else (50 + 50 * pulse)
                draw.outline_rect(surf, br, (*col, int(a)), 14, 3 if ub.next == b else 2)
            else:
                draw.round_rect(surf, br, (*theme.BG, 120), 14)

    def _draw_closed_boards(self, surf, sx, sy):
        for b, (status, t0) in self.closed.items():
            br = self.board_rect(b).move(sx, sy)
            t = clamp((self.time - t0) / 0.4)
            k = out_back(t)
            if status in (CROSS, NOUGHT):
                col = COLORS[status]
                draw.round_rect(surf, br.inflate(8, 8), (*theme.mix(theme.BG, col, 0.22), int(225 * t)), 14, 2,
                                (*col, int(200 * t)))
                spr = mark_sprite(status, self.big_r, col)
                if t < 1.0:
                    sz = max(2, int(spr.get_width() * k))
                    spr = pygame.transform.smoothscale(spr, (sz, sz))
                    spr.set_alpha(int(255 * t))
                surf.blit(spr, spr.get_rect(center=br.center))
            else:
                draw.round_rect(surf, br.inflate(8, 8), (*theme.BG, int(200 * t)), 14)
                for dy in (-6, 6):
                    pygame.draw.line(surf, theme.TEXT_FAINT, (br.centerx - 22, br.centery + dy),
                                     (br.centerx + 22, br.centery + dy), 4)

    # -- footer
    def _draw_footer(self, surf):
        y = HEIGHT - 34
        if self.hint_flash and self.time - self.deny_t < 1.4:
            draw_text(surf, self.hint_flash, (WIDTH // 2, y), 14, theme.AMBER, anchor="center")
            return
        if self.phase == "round_end" and self.round_t > 0.7:
            draw_text(surf, "Space or click for next round", (WIDTH // 2, y), 14, theme.TEXT_DIM, anchor="center")
            return
        if self.phase != "play":
            return
        if not self.placed_any and self.turn in self.humans:
            hint = "Tap a square" if self.input.last_device in ("mouse", "touch") else "Arrows and Space to place"
            self.draw_prompt(surf, hint, y)
            return
        if self.ultimate:
            if self.ub.next >= 0:
                txt = "Play inside the glowing board"
            else:
                txt = "Free choice: play in any open board"
            draw_text(surf, txt, (WIDTH // 2, y), 14, theme.TEXT_DIM, anchor="center")

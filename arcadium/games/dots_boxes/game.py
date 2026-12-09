"""Dots & Boxes gameplay: draw lines, close boxes, go again."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, out_back, out_cubic
from ...gfx import draw, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_vtext, measure
from ...ui import hud
from ..base import GameScene
from .rules import Board, _greedy_capture_count, cpu_move
from .smart import Planner, capture_pending, is_double_deal

THINK_TAKE = 0.16          # a forced capture needs no thought
THINK_DECLINE = (0.45, 0.65)
THINK_LINE = (0.55, 0.85)

COLORS = {1: theme.CYAN, 2: theme.AMBER}
DOT_COLOR = (206, 212, 240)
GUIDE = (70, 78, 124)
LINE_TIME = 0.17
BOX_TIME = 0.42
PAD = 52


def pop_burst(particles, x, y, color, count=14, power=1.0, colors=None):
    """Particle burst without per-particle glow textures (those are costly to build when sizes vary)."""
    particles.emit(x, y, count, color, speed=(80 * power, 300 * power), life=(0.3, 0.7), size=(2, 4.5), drag=3.0,
                   colors=colors)
    particles.emit(x, y, max(2, count // 4), color, speed=(20, 80 * power), life=(0.4, 0.8), size=(4, 7), drag=4.0,
                   colors=colors)


def pop_sparks(particles, x, y, color, count=8, direction=270.0, spread=60.0, power=1.0):
    particles.emit(x, y, count, color, speed=(150 * power, 400 * power), angle=(direction - spread, direction + spread),
                   life=(0.15, 0.4), size=(1.5, 3), kind="spark", drag=4.0)


def owner_mark(kind: int, r: float, color) -> pygame.Surface:
    """Cached mark that tells the two owners apart without colour: ring versus diamond."""
    def make():
        ss = 3
        size = int(2 * r) + 10
        big = pygame.Surface((size * ss, size * ss), pygame.SRCALPHA)
        c = size * ss / 2
        col = (*color[:3], 255)
        w = max(3, int(r * 0.3 * ss))
        if kind == 1:
            pygame.draw.circle(big, col, (c, c), r * ss, w)
        else:
            k = r * ss * 1.08
            pts = [(c, c - k), (c + k, c), (c, c + k), (c - k, c)]
            pygame.draw.polygon(big, col, pts, w)
            for p in pts:
                pygame.draw.circle(big, col, p, w / 2)
        return pygame.transform.smoothscale(big, (size, size))

    return draw.cached(("dbmark", kind, round(r), tuple(color)), make)


class DotsBoxes(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.n = 6 if mode and mode.startswith("Large") else 4
        self.two_player = mode == "2 Players"
        self.easy = bool(mode) and "Easy" in mode
        self.humans = {1, 2} if self.two_player else {1}
        self.names = {1: "Player 1", 2: "Player 2"} if self.two_player else {1: "You", 2: "CPU"}
        self.backdrop = Backdrop(colors=(theme.VIOLET, theme.CYAN, theme.AMBER), seed=5)
        self.rng = random.Random(random.getrandbits(32))
        self.board = Board(self.n)
        self.planner: Planner | None = None
        self.solver_memo: dict[int, int] = {}
        self.g = self.board.g
        self.cell = 124 if self.n == 4 else 84
        self.dot_r = 6 if self.n == 4 else 5
        self.line_w = self.dot_r + 2
        self.side = self.n * self.cell
        self.ox = (WIDTH - self.side) // 2
        self.oy = 130 if self.n == 4 else 128

        self.turn = 1
        self.phase = "play"
        self.line_events: dict[int, list] = {}
        self.box_events: list[list] = []
        self.combo = 0
        self.extra_t = -9.0
        self.last_edge = -1
        self.last_t = -9.0
        self.think_t = 0.0
        self.think_delay = 0.7
        self.cpu_plan: int | None = None
        self.placed_any = False
        self.hover: int | None = None
        # keyboard cursor: always rests on a free line (arrows jump to the nearest one in that direction)
        self.anchor = self.n
        self.cur = self._nearest_free(self.n, self.n)
        self.score_pop = {1: -9.0, 2: -9.0}
        self.lines_drawn = {1: 0, 2: 0}
        self.best_run = {1: 0, 2: 0}
        self.end_t = 0.0
        self._static = self._build_static()
        self.layer = pygame.Surface(self._static.get_size(), pygame.SRCALPHA)
        for c in range(self.n + 1):
            for r in range(self.n + 1):
                self._stamp_dot(c, r)

        a = self.audio
        a.define("db_p1", wave="triangle", freq=520, freq_end=760, duration=0.09, attack=0.002, decay=0.05,
                 sustain=0.3, volume=0.34)
        a.define("db_p2", wave="triangle", freq=400, freq_end=560, duration=0.09, attack=0.002, decay=0.05,
                 sustain=0.3, volume=0.34)
        a.warm("db_p1", "db_p2", "coin", "win", "lose", "tick", "error")

    # ------------------------------------------------------------------ geometry
    def dot(self, c: int, r: int) -> tuple[float, float]:
        return self.ox + c * self.cell, self.oy + r * self.cell

    def _layer_dot(self, c: int, r: int) -> tuple[float, float]:
        return PAD + c * self.cell, PAD + r * self.cell

    def edge_ends(self, e: int):
        (c1, r1), (c2, r2) = self.g.ends[e]
        return self.dot(c1, r1), self.dot(c2, r2)

    def edge_mid(self, e: int) -> tuple[float, float]:
        a, b = self.edge_ends(e)
        return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2

    def box_rect(self, b: int, inset: int = 0) -> pygame.Rect:
        r, c = divmod(b, self.n)
        x, y = self.dot(c, r)
        return pygame.Rect(x + inset, y + inset, self.cell - 2 * inset, self.cell - 2 * inset)

    def _build_static(self) -> pygame.Surface:
        size = self.side + PAD * 2
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        panel = pygame.Rect(PAD, PAD, self.side, self.side).inflate(PAD, PAD)
        draw.round_rect(s, panel, (*theme.SURFACE, 150), theme.RADIUS_L)
        for e in range(self.g.ne):
            (c1, r1), (c2, r2) = self.g.ends[e]
            a, b = self._layer_dot(c1, r1), self._layer_dot(c2, r2)
            draw.line(s, (*GUIDE, 120), a, b, 2)
        return s

    def _stamp_dot(self, c: int, r: int) -> None:
        x, y = self._layer_dot(c, r)
        draw.circle(self.layer, DOT_COLOR, (x, y), self.dot_r)

    def _stamp_line(self, e: int, who: int) -> None:
        (c1, r1), (c2, r2) = self.g.ends[e]
        a, b = self._layer_dot(c1, r1), self._layer_dot(c2, r2)
        draw.line(self.layer, COLORS[who], a, b, self.line_w)
        self._stamp_dot(c1, r1)
        self._stamp_dot(c2, r2)

    def _stamp_box(self, b: int, who: int) -> None:
        r = self.box_rect(b, 11).move(PAD - self.ox, PAD - self.oy)
        col = COLORS[who]
        draw.round_rect(self.layer, r, (*theme.mix(theme.BG, col, 0.26), 255), 10, 2, (*col, 150))
        spr = owner_mark(who, self.cell * 0.2, col)
        self.layer.blit(spr, spr.get_rect(center=r.center))

    # ------------------------------------------------------------------ cursor / picking
    def _nearest_free(self, x: float, y: float) -> int:
        """Free line whose midpoint (in half-dot units) is closest to ``(x, y)``."""
        best, best_d = -1, 1e9
        for e, d in enumerate(self.board.drawn):
            if not d:
                mx, my = self.g.mid[e]
                dist = (mx - x) ** 2 + (my - y) ** 2
                if dist < best_d:
                    best, best_d = e, dist
        return best

    def set_cursor(self, e: int) -> None:
        self.cur = e
        self.anchor = self.g.mid[e][0]

    def cursor_edge(self) -> int | None:
        """The line the keyboard cursor rests on (moved to a free one whenever it gets drawn)."""
        if self.cur < 0 or self.board.drawn[self.cur]:
            if self.board.done:
                return None
            mx, my = self.g.mid[self.cur] if self.cur >= 0 else (self.n, self.n)
            self.set_cursor(self._nearest_free(mx, my))
        return self.cur

    def step_cursor(self, dx: int, dy: int) -> bool:
        """Arrows hop between lines. Left/right walk along a row of lines; up/down go to the next row
        (box tops, box sides, box tops...) at the column the cursor is aiming for."""
        here = self.cursor_edge()
        if here is None:
            return False
        cx, cy = self.g.mid[here]
        free = [e for e, d in enumerate(self.board.drawn) if not d and e != here]
        if dx:
            row = [e for e in free if self.g.mid[e][1] == cy and (self.g.mid[e][0] - cx) * dx > 0]
            if not row:
                return False
            self.set_cursor(min(row, key=lambda e: abs(self.g.mid[e][0] - cx)))
            return True
        rows = sorted({self.g.mid[e][1] for e in free if (self.g.mid[e][1] - cy) * dy > 0},
                      key=lambda y: abs(y - cy))
        if not rows:
            return False
        # on a tie between two lines either side of the target column, the right-hand one wins
        pick = min((e for e in free if self.g.mid[e][1] == rows[0]),
                   key=lambda e: (abs(self.g.mid[e][0] - self.anchor), -self.g.mid[e][0]))
        self.cur = pick
        return True

    def cycle_cursor(self, step: int) -> bool:
        """Tab: the next free line in reading order (top to bottom, left to right)."""
        here = self.cursor_edge()
        if here is None:
            return False
        order = sorted((e for e, d in enumerate(self.board.drawn) if not d),
                       key=lambda e: (self.g.mid[e][1], self.g.mid[e][0]))
        if len(order) < 2:
            return False
        self.set_cursor(order[(order.index(here) + step) % len(order)])
        return True

    def edge_at(self, pos, touch: bool = False) -> int | None:
        """Nearest free edge to a point, if close enough to a line to be a clear choice."""
        n, cell = self.n, self.cell
        gx, gy = (pos[0] - self.ox) / cell, (pos[1] - self.oy) / cell
        if gx < -0.45 or gy < -0.45 or gx > n + 0.45 or gy > n + 0.45:
            return None
        bc = int(clamp(math.floor(gx), 0, n - 1))
        br = int(clamp(math.floor(gy), 0, n - 1))
        thr = cell * (0.36 if touch else 0.3)
        best, best_d = None, thr
        for e in self.g.edges_of[br * n + bc]:
            if self.board.drawn[e]:
                continue
            (x1, y1), (x2, y2) = self.edge_ends(e)
            d = math.hypot(pos[0] - min(max(pos[0], min(x1, x2)), max(x1, x2)),
                           pos[1] - min(max(pos[1], min(y1, y2)), max(y1, y2)))
            if d < best_d:
                best, best_d = e, d
        return best

    def _cursor_feedback(self, moved: bool) -> None:
        if moved:
            self.audio.play("hover", 0.4, cooldown=0.03)
        else:
            self.audio.play("tick", 0.25, pitch=0.6, cooldown=0.08)

    # ------------------------------------------------------------------ moves
    def play_edge(self, e: int) -> None:
        who = self.turn
        self.placed_any = True
        self.lines_drawn[who] += 1
        declined = who not in self.humans and is_double_deal(self.board, e)
        done = self.board.play(e, who)
        if declined:
            # the CPU hands over the last two boxes on purpose; say so, so the move reads as a decision
            mx, my = self.edge_mid(e)
            self.floaters.add(mx, my - 26, "Double-deal", theme.WHITE, 18, 1.4, 30)
        self.line_events[e] = [who, self.time]
        self.last_edge, self.last_t = e, self.time
        self.audio.play("db_p1" if who == 1 else "db_p2")
        mx, my = self.edge_mid(e)
        pop_sparks(self.particles, mx, my, COLORS[who], 6, 270, 180, 0.5)
        if done:
            self.combo += len(done)
            self.best_run[who] = max(self.best_run[who], self.combo)
            if not self.two_player and who == 1:   # two players could be one person playing both sides
                self.unlock("first_box")
                if self.combo >= 5:
                    self.unlock("long_run")
            for i, b in enumerate(done):
                self.box_events.append([b, who, self.time + LINE_TIME + 0.03 * i, False, self.combo - len(done) + i])
        else:
            self.turn = 3 - who
            self.combo = 0
        self.think_t = 0.0
        self.cpu_plan = None
        if self.board.done:
            self.phase = "end"
            self.end_t = 0.0
        elif done:
            self.extra_t = self.time

    def _fire_box(self, ev: list) -> None:
        b, who, _t0, _fired, idx = ev
        r = self.box_rect(b)
        col = COLORS[who]
        self.audio.play("coin", 0.8, pitch=1.0 + 0.12 * min(idx, 8))
        pop_burst(self.particles, r.centerx, r.centery, col, 10, 0.6, colors=[col, theme.WHITE, theme.mix(col, theme.WHITE, 0.5)])
        self.floaters.add(r.centerx, r.centery - 6, "+1", theme.WHITE, 24, 0.9, 40)
        self.shake.add(0.04)
        self.score_pop[who] = self.time
        if idx >= 1:
            self.floaters.add(r.centerx, r.centery + 22, f"x{idx + 1}", col, 16, 0.9, 30)

    def _finish_match(self) -> None:
        s1, s2 = self.board.score[1], self.board.score[2]
        if self.two_player:
            if s1 == s2:
                title, won = "It's a draw", False
            else:
                title, won = f"Player {1 if s1 > s2 else 2} wins", True
            stats = [("Player 1 boxes", s1), ("Player 2 boxes", s2), ("Biggest run P1", self.best_run[1]),
                     ("Biggest run P2", self.best_run[2])]
            self.game_over(s1, won=won, title=title, subtitle=f"{s1} - {s2}", stats=stats, delay=1.3, submit=False)
            return
        won = s1 > s2
        if won:
            self.unlock("beat_cpu")
            if self.n == 6:
                self.unlock("big_board")
            if s1 - s2 >= 8:
                self.unlock("landslide")
        title = "You win" if won else ("A draw" if s1 == s2 else "CPU wins")
        stats = [("Your boxes", s1), ("CPU boxes", s2), ("Biggest run", self.best_run[1]),
                 ("Lines drawn", self.lines_drawn[1])]
        self.game_over(s1, won=won, title=title, subtitle=f"{s1} - {s2}", stats=stats, delay=1.3)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        if self.frozen:
            return
        self._advance_events()
        if self.phase == "end":
            self.end_t += dt
            if not self.over and not self.box_events and not self.line_events:
                s1, s2 = self.board.score[1], self.board.score[2]
                good = (s1 > s2) if not self.two_player else (s1 != s2)
                self.audio.play("win" if good else ("tick" if s1 == s2 else "lose"), 0.8)
                if good:
                    self.flash.trigger(theme.WHITE, 0.1)
                self._finish_match()
            return
        if self.turn in self.humans:
            self._human_turn()
        else:
            if self.cpu_plan is None and not self.line_events:
                self._plan_cpu()
            self.think_t += dt
            if self.cpu_plan is not None and self.think_t >= self.think_delay and not self.line_events:
                self.play_edge(self.cpu_plan)

    def _plan_cpu(self) -> None:
        """Choose the CPU's line and how long it pretends to think: forced captures are quick.

        The smart CPU plans in slices over several frames; its thinking time already covers them.
        """
        if self.easy:
            e = cpu_move(self.board, self.rng)
            self.think_t = 0.0
        else:
            if self.planner is None:
                self.planner = Planner(self.board, self.rng, self.solver_memo)
                self.think_t = 0.0          # the pause runs from the start of planning
            e = self.planner.step()
            if e is None:
                return
            self.planner = None
        self.cpu_plan = e
        if any(self.board.sides[b] == 3 for b in self.g.boxes_of[e]):
            self.think_delay = THINK_TAKE
        elif capture_pending(self.board):
            self.think_delay = self.rng.uniform(*THINK_DECLINE)
        else:
            self.think_delay = self.rng.uniform(*THINK_LINE)

    def _advance_events(self) -> None:
        for e in [e for e, (_w, t0) in self.line_events.items() if self.time - t0 >= LINE_TIME]:
            who, _ = self.line_events.pop(e)
            self._stamp_line(e, who)
        keep = []
        for ev in self.box_events:
            if self.time >= ev[2]:
                if not ev[3]:
                    ev[3] = True
                    self._fire_box(ev)
                if self.time - ev[2] >= BOX_TIME:
                    self._stamp_box(ev[0], ev[1])
                    continue
            keep.append(ev)
        self.box_events = keep

    def _human_turn(self) -> None:
        inp = self.input
        drawn = self.board.drawn
        self.hover = self.edge_at(inp.mouse_pos) if inp.last_device == "mouse" else None
        for name, dx, dy in (("left", -1, 0), ("right", 1, 0), ("up", 0, -1), ("down", 0, 1)):
            if inp.nav(name):
                self.hover = None
                self._cursor_feedback(self.step_cursor(dx, dy))
        if inp.key_pressed(pygame.K_TAB):
            back = inp.key_held(pygame.K_LSHIFT) or inp.key_held(pygame.K_RSHIFT)
            self.hover = None
            self._cursor_feedback(self.cycle_cursor(-1 if back else 1))
        target = None
        if inp.clicked(1):
            target = self.edge_at(inp.mouse_pos, touch=inp.last_device == "touch")
            if target is None and self.on_board(inp.mouse_pos):
                self.audio.play("error", 0.3, cooldown=0.15)
        elif inp.pressed("confirm"):
            e = self.cursor_edge()
            if e is not None and not drawn[e]:
                target = e
            else:
                self.audio.play("error", 0.4, cooldown=0.15)
        if target is not None:
            self.hover = None
            self.play_edge(target)

    def on_board(self, pos) -> bool:
        """True when a click landed on the board but not close enough to a free line."""
        n, cell = self.n, self.cell
        gx, gy = (pos[0] - self.ox) / cell, (pos[1] - self.oy) / cell
        return -0.3 <= gx <= n + 0.3 and -0.3 <= gy <= n + 0.3

    # ------------------------------------------------------------------ drawing
    def _pulse(self, speed=4.0) -> float:
        return 0.5 if self.reduced_motion else 0.5 + 0.5 * math.sin(self.time * speed)

    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        sx, sy = self.shake.offset
        self._draw_header(surf)
        self._draw_cards(surf)
        self._draw_board(surf, sx, sy)
        self.draw_fx(surf)
        self._draw_footer(surf)

    def _draw_header(self, surf):
        cx = WIDTH // 2
        s1, s2 = self.board.score[1], self.board.score[2]
        if self.phase == "end":
            if s1 == s2:
                txt, col = "All square: a draw", None
            else:
                w = 1 if s1 > s2 else 2
                txt = f"{self.names[w]} win" if self.names[w] == "You" else f"{self.names[w]} wins"
                col = COLORS[w]
            k = out_back(clamp(self.end_t / 0.4))
            self._status_line(surf, txt, col, 22 * (0.85 + 0.15 * k))
        else:
            col = COLORS[self.turn]
            if self.turn in self.humans:
                txt = "Your turn" if not self.two_player else f"{self.names[self.turn]}'s turn"
                self._status_line(surf, txt, col, 22)
            else:
                label = "CPU thinking"
                tw = measure(label, 22, 1.2)
                x0 = cx - (tw + 62) // 2
                draw.circle(surf, col, (x0 + 6, 36), 6)
                draw_vtext(surf, label, (x0 + 24, 36), 22, theme.TEXT, anchor="midleft", weight=1.2)
                for i in range(3):
                    dy = -5 * max(0.0, math.sin(self.time * 6 - i * 0.9)) if not self.reduced_motion else 0
                    draw.circle(surf, theme.TEXT_DIM, (x0 + 24 + tw + 12 + i * 11, 44 + dy), 2.5)
            if self.combo and self.time - self.extra_t < 2.5:
                a = 0.6 + 0.4 * self._pulse(8)
                draw_vtext(surf, "Extra turn: go again", (cx, 62), 13, theme.mix(theme.TEXT_FAINT, theme.TEXT, a),
                           anchor="center", weight=1.05)
        # share bar
        w, h = 360, 8
        bar = pygame.Rect(0, 0, w, h)
        bar.center = (cx, 86)
        draw.round_rect(surf, bar, theme.SURFACE_3, 4)
        total = self.g.nb
        for who, left in ((1, True), (2, False)):
            ww = int(w * self.board.score[who] / total)
            if ww >= 4:
                part = pygame.Rect(bar.x if left else bar.right - ww, bar.y, ww, h)
                draw.round_rect(surf, part, COLORS[who], 4)

    def _status_line(self, surf, txt, col, size):
        """Centred status text, with a small dot in the acting player's colour instead of coloured letters."""
        cx = WIDTH // 2
        if col is None:
            draw_vtext(surf, txt, (cx, 36), size, theme.TEXT, anchor="center", weight=1.2)
            return
        w = measure(txt, size, 1.2)
        x0 = cx - (w + 22) // 2
        draw.circle(surf, col, (x0 + 6, 36), 6)
        draw_vtext(surf, txt, (x0 + 22, 36), size, theme.TEXT, anchor="midleft", weight=1.2)

    def _draw_cards(self, surf):
        for who, x in ((1, 48), (2, WIDTH - 48 - 204)):
            rect = pygame.Rect(x, 190, 204, 270)
            active = self.phase == "play" and self.turn == who
            col = COLORS[who]
            # the player to move gets a lighter tile; no outline or halo
            hud.tile(surf, rect, color=theme.SURFACE_2 if active else theme.SURFACE)
            spr = owner_mark(who, 20, col)
            surf.blit(spr, spr.get_rect(center=(rect.centerx, rect.y + 56)))
            draw_vtext(surf, self.names[who], (rect.centerx, rect.y + 112), 16, theme.TEXT, anchor="center",
                       weight=1.15)
            draw_vtext(surf, "BOXES", (rect.centerx, rect.y + 150), 10, theme.TEXT_FAINT, anchor="center",
                       weight=1.05)
            pop = 1.0 + 0.3 * max(0.0, 1 - (self.time - self.score_pop[who]) * 3.5)
            draw_vtext(surf, str(self.board.score[who]), (rect.centerx, rect.y + 184), 34 * pop, theme.TEXT,
                       anchor="center", weight=1.2)
            draw_vtext(surf, f"of {self.g.nb}", (rect.centerx, rect.y + 224), 12, theme.TEXT_FAINT, anchor="center")
            if active:
                if who in self.humans:
                    txt = "Your turn" if not self.two_player else "Your move"
                    draw_vtext(surf, txt, (rect.centerx, rect.bottom - 22), 13, theme.TEXT, anchor="center",
                               weight=1.1)
                else:
                    draw_vtext(surf, "Thinking", (rect.centerx, rect.bottom - 22), 13, theme.TEXT_DIM,
                               anchor="center", weight=1.1)
                if self.combo:
                    draw_vtext(surf, f"RUN x{self.combo}", (rect.centerx, rect.y + 24), 10, theme.TEXT_DIM,
                               anchor="center", weight=1.05)

    def _draw_board(self, surf, sx, sy):
        bx, by = self.ox - PAD + sx, self.oy - PAD + sy
        surf.blit(self._static, (bx, by))
        surf.blit(self.layer, (bx, by))
        # boxes appearing
        for b, who, t0, fired, _idx in self.box_events:
            if not fired:
                continue
            t = clamp((self.time - t0) / BOX_TIME)
            k = out_back(clamp(t * 1.4))
            r = self.box_rect(b, 11).move(sx, sy)
            col = COLORS[who]
            sz = max(2, int(r.w * k))
            rr = pygame.Rect(0, 0, sz, sz)
            rr.center = r.center
            draw.round_rect(surf, rr, (*theme.mix(theme.BG, col, 0.26), int(255 * clamp(t * 3))), 10, 2,
                            (*col, int(200 * (1 - t) + 150 * t)))
            spr = owner_mark(who, self.cell * 0.2, col)
            m = clamp((t - 0.25) / 0.6)
            if m > 0:
                s2 = max(2, int(spr.get_width() * out_back(m)))
                scaled = pygame.transform.smoothscale(spr, (s2, s2))
                surf.blit(scaled, scaled.get_rect(center=r.center))
        # lines drawing in
        for e, (who, t0) in self.line_events.items():
            p = out_cubic(clamp((self.time - t0) / LINE_TIME))
            a, b = self.edge_ends(e)
            tip = (a[0] + (b[0] - a[0]) * p + sx, a[1] + (b[1] - a[1]) * p + sy)
            col = COLORS[who]
            draw.line(surf, col, (a[0] + sx, a[1] + sy), tip, self.line_w)
            draw.glow(surf, tip, 24, col, 0.4)
            for c, r in self.g.ends[e]:
                x, y = self.dot(c, r)
                draw.circle(surf, DOT_COLOR, (x + sx, y + sy), self.dot_r)
        # last move glow
        if self.last_edge >= 0 and self.time - self.last_t < 1.2 and self.phase == "play":
            mx, my = self.edge_mid(self.last_edge)
            draw.glow(surf, (mx + sx, my + sy), 28, theme.WHITE, 0.2 * (1 - (self.time - self.last_t) / 1.2))
        if self.phase == "play" and self.turn in self.humans:
            self._draw_preview(surf, sx, sy)

    def gift_count(self, e: int) -> int:
        """Boxes the rival could take if line ``e`` is drawn now (0 when it closes a box: you go again)."""
        sides = self.board.sides
        boxes = self.g.boxes_of[e]
        if any(sides[b] == 3 for b in boxes) or not any(sides[b] == 2 for b in boxes):
            return 0
        return _greedy_capture_count(self.g, self.board.drawn, sides, self.board.owner, e)

    def _draw_preview(self, surf, sx, sy):
        inp = self.input
        col = COLORS[self.turn]
        e = None
        if self.hover is not None and inp.last_device == "mouse":
            e = self.hover
        elif inp.last_device in ("keyboard", "gamepad"):
            e = self.cursor_edge()
        if e is None:
            return
        sides = self.board.sides
        closes = [b for b in self.g.boxes_of[e] if sides[b] == 3]
        # a line that gives a box its third side hands the rival that box (and maybe a whole chain)
        gift = self.gift_count(e)
        for b in closes:
            r = self.box_rect(b, 11).move(sx, sy)
            draw.round_rect(surf, r, (*col, int(40 + 30 * self._pulse(6))), 10)
        if gift:
            for b in self.g.boxes_of[e]:
                if sides[b] == 2:
                    r = self.box_rect(b, 11).move(sx, sy)
                    draw.outline_rect(surf, r, (*theme.RED, int(110 + 60 * self._pulse(6))), 10, 2)
        a, b = self.edge_ends(e)
        pa, pb = (a[0] + sx, a[1] + sy), (b[0] + sx, b[1] + sy)
        glow_col = theme.WHITE if closes else (theme.RED if gift else col)
        ghost = theme.mix(theme.SURFACE_2, glow_col, 0.55 + 0.2 * self._pulse(6))
        draw.line(surf, ghost, pa, pb, self.line_w)
        draw.glow(surf, ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2), int(self.cell * 0.45), glow_col, 0.18)
        for p in (pa, pb):
            draw.circle(surf, theme.mix(DOT_COLOR, glow_col, 0.5), p, self.dot_r + 2)
        mx, my = (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2
        if closes:
            draw_vtext(surf, f"+{len(closes)}", (mx, my - 22), 14, theme.WHITE, anchor="center", weight=1.1, shadow=True)
        elif gift:
            draw_vtext(surf, f"Gives {gift}", (mx, my - 28), 14, theme.mix(theme.RED, theme.WHITE, 0.55),
                       anchor="center", weight=1.1, shadow=True)

    def _draw_footer(self, surf):
        y = HEIGHT - 34
        # the how-to-play panel explains the rules; only the start prompt is drawn here
        if self.phase != "play":
            return
        if self.turn in self.humans and sum(self.lines_drawn[h] for h in self.humans) < 3:
            lead = "Tap near a line" if self.input.last_device in ("mouse", "touch") else "Arrows and Space to draw"
            self.draw_prompt(surf, f"{lead}. Avoid a box's third side", y)

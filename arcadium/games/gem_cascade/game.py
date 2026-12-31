"""Gem Cascade gameplay: swap gems, chain cascades, build special gems.

Modes
-----
Timed  90 seconds; every level-up adds a few seconds.
Moves  30 swaps; every level-up adds a few swaps.
Zen    no clock and no limit. The score is only recorded if the player ends the
       session on purpose (Finish button or C), so quitting from the pause menu
       never costs anything and nothing nags them to stop.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import WIDTH
from ...core.tween import clamp, damp, in_out_cubic, out_back
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_vtext, measure
from ...ui import hud
from ..base import GameScene
from . import art, sound
from . import board as B

CELL = 66
GEM = 56
BX = (WIDTH - B.N * CELL) // 2
BY = 136
BOARD = pygame.Rect(BX, BY, B.N * CELL, B.N * CELL)
PANEL = BOARD.inflate(24, 24)

GRAVITY = 64.0              # cells per second squared (gems fall in free fall, so stacks stay ordered)
SWAP_TIME = 0.14
POP_TIME = 0.24
CHAIN_STEP = 0.09           # delay between chain-reaction generations
HINT_AFTER = 6.0
EARLY = 0.7                 # seconds a hand may be ahead of the stones
LESSON, LESSONS = 7.0, 2     # seconds a gold stone is explained for, and how many times each sort is
TIMED_START = 90.0
MOVES_START = 30

MODES = ("Timed", "Moves", "Zen")
COMBO_COLORS = [theme.TEXT, theme.AMBER, theme.ORANGE, theme.PINK, theme.VIOLET, theme.CYAN]
PRAISE = {3: "Sweet!", 4: "Brilliant!", 5: "Dazzling!", 6: "Spectacular!"}
# how a moment feels in the hands: low and high motor (0..1), milliseconds, and which of two at once is felt
RUMBLE = {"match": (0.0, 0.16, 40, 0), "cascade": (0.18, 0.28, 80, 1), "bad": (0.28, 0.0, 70, 1), "made": (0.0, 0.40, 70, 2), "jet": (0.30, 0.45, 150, 3),
          "level": (0.25, 0.35, 220, 3), "end": (0.45, 0.10, 260, 3), "prism": (0.35, 0.60, 260, 4), "bomb": (0.85, 0.45, 260, 5)}


def goal(level: int) -> int:
    """Score needed to finish ``level`` (1000, 2500, 4500, 7000 ...)."""
    return 500 * level * (level + 3) // 2


def fmt_time(t: float) -> str:
    t = max(0, int(math.ceil(t)))
    return f"{t // 60}:{t % 60:02d}"


class Piece(B.Gem):
    """A gem with animation state. ``x`` is the column and ``y`` the row, as floats."""

    __slots__ = ("x", "y", "mv", "land", "amp", "pop", "pop_delay", "pop_to", "born", "wiggle", "far")

    def __init__(self, kind: int, special: int = B.PLAIN):
        super().__init__(kind, special)
        self.x = 0.0
        self.y = 0.0
        self.mv = None          # [x0, y0, x1, y1, t, dur, mode, delay]
        self.land = -1.0        # seconds since landing (drives the squash), -1 when idle
        self.amp = 0.14
        self.pop = -1.0         # seconds since the clear animation began, -1 = not clearing
        self.pop_delay = -1.0   # countdown before the clear animation begins
        self.pop_to = None      # cell it slides toward while merging into a new special
        self.born = 1.0         # 0..1 spawn-in progress
        self.wiggle = 0.0
        self.far = 0.0          # rows it fell last


class GemCascade(GameScene):
    instead = sound.INSTEAD

    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.mode = mode if mode in MODES else "Timed"
        self.rng = random.Random(random.getrandbits(32))              # for the stones and nothing else: a daily is the same for everybody
        self.columns = [random.Random(self.rng.getrandbits(32)) for _ in range(B.N)]     # what comes down each column, whoever plays
        self.backdrop = Backdrop(colors=(theme.VIOLET, theme.CYAN, theme.PINK), blob_strength=0.2, seed=5)
        self.grid = B.random_board(self.rng, Piece)
        self.phase = "intro"          # intro | idle | swap | back | clear | fall | shuffle | end
        self.pt = 0.0
        self.started = False
        self.points = 0               # true score; ``self.score`` is the rolling display value
        self.shown = 0.0
        self.level = 1
        self.time_left = TIMED_START
        self.moves_left = MOVES_START
        self.timeup = False
        self.cascade = 0
        self.best_combo = 0
        self.cleared = 0
        self.specials_made = 0
        self.selected: tuple | None = None
        self.cursor = (3, 3)
        self.cursor_pos = [float(BX + 3.5 * CELL), float(BY + 3.5 * CELL)]
        self.drag = None
        self.early = None             # a swap begun while stones still move: [cell, its stone, where it was pressed, where it was let go, how long ago]
        self.leaving = False          # a Zen session is ended as soon as the stones lie still
        self.swap_info = None
        self.plan = None
        self.clear_len = 0.0
        self.events: list = []        # (time, kind, data) fired during a clear
        self.beams: list = []
        self.pops: list = []          # score popups: [x, y, text, color, size, life, max_life, sub, subcolor]
        self.banner = None            # [text, color, size, life, max_life, sub, priority]
        self.bolts: list = []
        self.idle_t = 0.0
        self.hint = None
        self.moves_cache: list = []
        self.level_pop = 0.0
        self.tick_sec = -1
        self.finish_hover = 0.0
        self.hint_hover = 0.0
        self.last_tick = 99
        self._panel_img = self._build_panel()
        self._beam_h = None

        self.flow = 0.0               # 0..1, how much stronger the water runs than usual
        self.pull = None              # the stone that follows the finger: [cell, columns, rows]
        self.turns: list = []         # each swap that counted: [points, stones it took of each kind, steps, level it reached]
        self.fired = 0                # powers that went off
        self.lesson = None            # what the last gold stone does, the first times one is made: [power, stone, seconds left]
        self._felt = [0, 0.0]         # weight of the last rumble, and how long it goes on
        sound.begin(self.audio, self.mode)
        self.view = None              # the engine window's fountain wall (view3d)
        for r in range(B.N):
            for c in range(B.N):
                p = self.grid[r][c]
                p.x = float(c)
                p.y = r - B.N - 1 - random.random() * 1.2     # start above the board and drop in
                self._fall(p, r, 0.045 * c + 0.015 * (B.N - r))
        host = getattr(app, "engine", None)
        if host is not None:
            from .view3d import CascadeView

            self.native = True
            self.toast_corner = True                        # trophy notices stay clear of the board
            self.particles.limit = 0                        # drops of water fly in the scene instead
            self.view = CascadeView(host, self)
            return
        for k in range(B.KINDS):
            art.gem_sprite(k, 0, GEM)

    # ------------------------------------------------------------------ the engine window
    @property
    def toast_low(self) -> float:
        """How far up trophy notices are: clear of the buttons, of a lesson and of the panel at the end."""
        if self.view is None:
            return 40.0
        if self.phase == "end":
            return self.view.hud.above
        return 196.0 if self.view.hud.upright and self.lesson is not None else 116.0 if self.view.ui_size[0] < 900 else 40.0

    def draw_gpu(self, gfx) -> None:
        """The engine window: the fountain wall and its interface (``view3d``)."""
        self.view.draw(gfx)

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

    def feel(self, kind: str) -> None:
        """Let the hands feel a moment, unless something heavier is still going on."""
        low, high, ms, weight = RUMBLE[kind]
        if self._felt[1] > 0.0 and weight < self._felt[0]:
            return
        self._felt = [weight, ms / 1000.0]
        self.input.rumble(low, high, ms)

    def _fx(self, kind: str, **kw) -> None:
        """Tell the 3D view about a moment worth showing (``land``, ``pop``, ``fire``, ``made``, ``level``)."""
        if self.view is not None:
            self.view.fx(kind, **kw)

    # ------------------------------------------------------------------ geometry
    @staticmethod
    def cell_center(col: float, row: float) -> tuple[float, float]:
        return BX + (col + 0.5) * CELL, BY + (row + 0.5) * CELL

    def on_board(self, pos) -> tuple[float, float]:
        """Column and row under the pointer, with fractions; the board is 0 to 8 both ways."""
        return self.view.on_board(pos) if self.view is not None else ((pos[0] - BX) / CELL, (pos[1] - BY) / CELL)

    def cell_at(self, pos):
        col, row = (math.floor(v) for v in self.on_board(pos))
        return (row, col) if B.in_board(row, col) else None

    def piece_at(self, col: float, row: float):
        return self.grid[round(row)][round(col)]

    def _build_panel(self) -> pygame.Surface:
        pad = 40
        surf = pygame.Surface((PANEL.w + pad * 2, PANEL.h + pad * 2), pygame.SRCALPHA)
        rect = pygame.Rect(pad, pad, PANEL.w, PANEL.h)
        draw.shadow(surf, rect, theme.RADIUS_L, 24, (0, 8), 110)
        draw.round_rect(surf, rect, (*theme.SURFACE, 235), theme.RADIUS_L)
        for r in range(B.N):
            for c in range(B.N):
                cell = pygame.Rect(pad + 12 + c * CELL + 2, pad + 12 + r * CELL + 2, CELL - 4, CELL - 4)
                shade = theme.SURFACE_2 if (r + c) % 2 == 0 else theme.mix(theme.SURFACE, theme.SURFACE_2, 0.45)
                draw.round_rect(surf, cell, (*shade, 255), 12)
        return surf

    # ------------------------------------------------------------------ piece motion
    def _fall(self, p: Piece, to_row: int, delay: float = 0.0):
        d = to_row - p.y
        if d <= 0.001:
            p.y = float(to_row)
            return
        dur = math.sqrt(2 * d / GRAVITY)
        p.mv = [p.x, p.y, p.x, float(to_row), 0.0, dur, "fall", delay]
        p.far = d
        p.amp = 0.08 + 0.015 * min(d, 8)

    def _slide(self, p: Piece, tx: float, ty: float, dur: float, delay: float = 0.0):
        p.mv = [p.x, p.y, tx, ty, 0.0, dur, "ease", delay]

    def _step_piece(self, p: Piece, dt: float) -> bool:
        """Advance one piece; returns True while it is still moving."""
        m = p.mv
        if m is not None:
            if m[7] > 0:
                m[7] -= dt
                return True
            m[4] += dt
            k = min(1.0, m[4] / m[5])
            e = k * k if m[6] == "fall" else in_out_cubic(k)
            p.x = m[0] + (m[2] - m[0]) * e
            p.y = m[1] + (m[3] - m[1]) * e
            if k >= 1.0:
                p.mv = None
                p.x, p.y = m[2], m[3]
                if m[6] == "fall":
                    p.land = 0.0
                    if p.y >= 0:
                        sound.land(self, p.x, p.far)
                        self._fx("land", cell=(p.y, p.x), far=p.far)
        if p.land >= 0:
            p.land += dt
            if p.land > 0.6:
                p.land = -1.0
        if p.born < 1.0:
            p.born = min(1.0, p.born + dt / 0.35)
        if p.wiggle > 0:
            p.wiggle = max(0.0, p.wiggle - dt)
        return p.mv is not None

    # ------------------------------------------------------------------ rules
    def _try_swap(self, a, b) -> bool:
        if self.phase != "idle" or not B.adjacent(a, b):
            return False
        ga, gb = self.grid[a[0]][a[1]], self.grid[b[0]][b[1]]
        if ga is None or gb is None:
            return False
        if self.timeup:
            return False
        self.started = True
        self.hint = None
        self.idle_t = 0.0
        valid = B.swap_is_valid(self.grid, a, b)
        B._swap(self.grid, a, b)
        self._slide(ga, b[1], b[0], SWAP_TIME)
        self._slide(gb, a[1], a[0], SWAP_TIME)
        self.swap_info = (a, b, valid)
        self.phase = "swap"
        self.pt = 0.0
        self.audio.play("gc_swap", 0.9, pan=sound.side((a[1] + b[1]) / 2))
        return True

    def _after_swap(self):
        a, b, valid = self.swap_info
        ga, gb = self.grid[a[0]][a[1]], self.grid[b[0]][b[1]]     # already swapped: ga came from b
        if not valid:
            B._swap(self.grid, a, b)
            self._slide(ga, b[1], b[0], SWAP_TIME + 0.02)    # undo the swap: each gem goes home
            self._slide(gb, a[1], a[0], SWAP_TIME + 0.02)
            ga.wiggle = gb.wiggle = 0.3
            self.audio.play("gc_bad", 0.9, pan=sound.side((a[1] + b[1]) / 2))
            self.feel("bad")
            self.phase = "back"
            self.pt = 0.0
            return
        if self.mode == "Moves":
            self.moves_left -= 1
        self.cascade = 0
        self.turns.append([0, [0] * B.KINDS, 0, self.level])
        if ga.special == B.PRISM or gb.special == B.PRISM or (ga.special and gb.special):
            plan = B.plan_swap_special(self.grid, a, b)
        else:
            plan = B.plan_matches(self.grid, [a, b])
        self._start_clear(plan)

    def _start_clear(self, plan: B.ClearPlan):
        self.plan = plan
        self.cascade += 1
        self.best_combo = max(self.best_combo, self.cascade)
        n = len(plan.cells)
        gain = (10 * n + plan.bonus + 10 * max(0, sum(len(g.cells) - 3 for g in plan.groups))) * self.cascade
        self.points += gain
        self.cleared += n
        self.specials_made += len(plan.spawns)
        self._note(plan, gain)
        self.unlock("first_match")
        if plan.spawns:
            self.unlock("forge")
        if any(special == B.PRISM for _kind, special in plan.spawns.values()):
            self.unlock("prism")
        if self.cascade >= 6:
            self.unlock("cascade_6")
        if self.mode == "Timed" and self.points >= 10000:
            self.unlock("timed_10k")
        max_depth = max(plan.depth.values()) if plan.depth else 0
        self.clear_len = POP_TIME + 0.08 + CHAIN_STEP * max_depth
        # gems that merge into a new special slide toward it
        for cell, _spec in plan.spawns.items():
            for g in plan.groups:
                if cell in g.cells:
                    for rc in g.cells:
                        if rc != cell:
                            self.grid[rc[0]][rc[1]].pop_to = cell
        self.events = []
        for cell, depth in plan.depth.items():
            p = self.grid[cell[0]][cell[1]]
            p.pop_delay = depth * CHAIN_STEP
            p.pop = -1.0
        for cell, special, depth in plan.activations:
            self.events.append([depth * CHAIN_STEP, special, cell])
        if plan.prism_from is not None:
            self.events.append([0.0, B.PRISM, plan.prism_from])
        # score popups at the centre of what was cleared
        cx = sum(c for _r, c in plan.cells) / n
        cy = sum(r for r, _c in plan.cells) / n
        px, py = self.cell_center(cx, cy)
        combo_col = COMBO_COLORS[min(self.cascade - 1, len(COMBO_COLORS) - 1)]
        self._pop(px, py, f"+{gain:,}", theme.TEXT, 22 + min(8, n), f"x{self.cascade}" if self.cascade >= 2 else None,
                  combo_col)
        if self.cascade >= 3:
            self._banner(PRAISE[min(self.cascade, 6)], theme.TEXT, 26, 1.2, priority=1)
        sound.match(self, cx, n)
        self.feel("match" if self.cascade < 3 else "cascade")
        self.flow = max(self.flow, min(1.0, 0.22 * (self.cascade - 1)))
        if self.cascade >= 3:
            self.shake.add(min(0.35, 0.08 * self.cascade))
        self._check_level()
        self.turns[-1][3] = self.level
        self.phase = "clear"
        self.pt = 0.0

    def _note(self, plan: B.ClearPlan, gain: int) -> None:
        """What this step adds to the story of the run, which is told at its end."""
        if not self.turns:                                  # (a board that goes off by itself)
            self.turns.append([0, [0] * B.KINDS, 0, self.level])
        turn = self.turns[-1]
        turn[0] += gain
        turn[2] = self.cascade
        for r, c in plan.cells:
            p = self.grid[r][c]
            if p is not None and p.kind >= 0:
                turn[1][p.kind] += 1
        self.fired += len(plan.activations) + (plan.prism_from is not None)
        if self.lesson is not None and (plan.activations or plan.prism_from is not None):
            self.lesson = None                              # it is happening before your eyes

    def _teach(self, special: int, p: Piece) -> None:
        """A gold stone is explained the first ``LESSONS`` times one of its sort is made."""
        if self.view is None:
            return
        sort = {B.BOMB: "bomb", B.PRISM: "prism"}.get(special, "line")
        taught = self.data.setdefault("taught", {})
        if taught.get(sort, 0) < LESSONS:
            taught[sort] = taught.get(sort, 0) + 1
            self.save()
            self.lesson = [special, p, LESSON]

    def _gem_pop_fx(self, p: Piece, col: int, row: int):
        x, y = self.cell_center(col, row)
        color = art.COLORS[p.kind] if p.kind >= 0 else theme.WHITE
        bright = theme.mix(color, theme.WHITE, 0.55)
        self._fx("pop", cell=(row, col), stone=p.kind)
        self.particles.emit(x, y, 5, color, speed=(70, 260), life=(0.35, 0.75), size=(2.0, 4.5), gravity=520,
                            drag=1.4, kind="square", spin=(-420, 420), colors=[color, bright, color])
        self.particles.emit(x, y, 2, bright, speed=(10, 80), life=(0.25, 0.45), size=(4, 6), drag=3.0, glow=True)

    def _fire_event(self, special: int, cell):
        r, c = cell
        x, y = self.cell_center(c, r)
        self._fx("fire", cell=cell, special=special)
        sound.power(self, special, c)
        self.feel("bomb" if special == B.BOMB else "prism" if special == B.PRISM else "jet")
        if special in (B.LINE_H, B.LINE_V):
            self.beams.append({"h": special == B.LINE_H, "i": r if special == B.LINE_H else c, "t": 0.0})
            self.shake.add(0.16)
            self.particles.emit(x, y, 8, theme.WHITE, speed=(120, 420), life=(0.2, 0.5), size=(1.5, 3), kind="spark",
                                drag=3.0, glow=True)
        elif special == B.BOMB:
            self.particles.emit(x, y, 1, theme.WHITE, speed=(0, 0), life=(0.45, 0.45), size=(CELL * 2.6, CELL * 2.6),
                                end_size=0.12, kind="ring", drag=0)
            self.particles.emit(x, y, 11, theme.AMBER, speed=(100, 380), life=(0.3, 0.7), size=(2.5, 5), drag=3.5,
                                glow=True, colors=[theme.AMBER, theme.ORANGE, theme.WHITE])
            self.shake.add(0.3)
            self.flash.trigger(theme.AMBER, 0.08)
        else:
            self.shake.add(0.2)
            self.flash.trigger(theme.WHITE, 0.1)
            plan = self.plan
            if plan is not None:
                for rr, cc in plan.cells:
                    if (rr, cc) != cell:
                        tx, ty = self.cell_center(cc, rr)
                        jag = [(x, y)]
                        for k in range(1, 4):
                            f = k / 4
                            jag.append((x + (tx - x) * f + random.uniform(-12, 12),
                                        y + (ty - y) * f + random.uniform(-12, 12)))
                        jag.append((tx, ty))
                        g = self.grid[rr][cc]
                        col = art.COLORS[g.kind] if g is not None and g.kind >= 0 else theme.WHITE
                        self.bolts.append([jag, 0.0, col])

    def _finish_clear(self):
        plan = self.plan
        B.apply_clear(self.grid, plan, Piece)
        for (r, c), (kind, special) in plan.spawns.items():
            p = self.grid[r][c]
            p.x, p.y = float(c), float(r)
            p.born = 0.0
            x, y = self.cell_center(c, r)
            col = art.COLORS[kind] if kind >= 0 else theme.WHITE
            self.particles.emit(x, y, 1, col, speed=(0, 0), life=(0.4, 0.4), size=(CELL * 0.9, CELL * 0.9),
                                end_size=0.2, kind="ring", drag=0)
            self.particles.burst(x, y, col, 9, 0.8, colors=[col, theme.WHITE])
            self._fx("made", cell=(r, c), stone=kind)
            self._teach(special, p)
            self.audio.play("gc_made", 0.9, pan=sound.side(c), cooldown=0.05)
            self.feel("made")
        moves = B.collapse(self.grid, self.columns, Piece)
        for g, fr, to, c in moves:
            g.x = float(c)
            if fr < 0:
                g.y = float(fr)
                self._fall(g, to, 0.02 * abs(c - 3.5))
            else:
                self._fall(g, to)
        self.plan = None
        self.phase = "fall"
        self.pt = 0.0

    def _settle(self):
        """Board is still: cascade, or finish the turn."""
        if B.any_match(self.grid):
            self._start_clear(B.plan_matches(self.grid))
            return
        if self.cascade >= 4:
            self._banner(f"{self.cascade}x cascade", theme.TEXT, 26, 1.3, priority=1)
        self.cascade = 0
        if self.mode == "Timed" and self.time_left <= 0:
            self._finish("Time's up")
            return
        if self.mode == "Moves" and self.moves_left <= 0:
            self._finish("Out of swaps")
            return
        moves = B.find_moves(self.grid)
        if not moves:
            self._reshuffle()
            return
        self.moves_cache = moves
        self.phase = "idle"
        self.idle_t = 0.0
        self.hint = None

    def _reshuffle(self):
        self._banner("No moves, shuffling", theme.TEXT, 22, 1.3, priority=2)
        self.audio.play("gc_shuffle", 0.9)
        moves = B.reshuffle(self.grid, self.rng)
        for k, (g, _old, (r, c)) in enumerate(moves):
            self._slide(g, float(c), float(r), 0.55, 0.004 * k)
            g.wiggle = 0.0
        self.selected = None
        self.phase = "shuffle"
        self.pt = 0.0
        self.moves_cache = B.find_moves(self.grid)

    def _check_level(self):
        while self.points >= goal(self.level):
            self.level += 1
            bonus_text = ""
            if self.mode == "Timed":
                self.time_left += 6
                if self.timeup:
                    self.timeup, self.banner = False, None      # time won with the last stones counts
                bonus_text = "+6 sec"
            elif self.mode == "Moves":
                self.moves_left += 4
                bonus_text = "+4 swaps"
            self.level_pop = 1.0
            self._fx("level")
            self.audio.play("gc_level", 0.9)
            self.feel("level")
            self.flow = 1.0
            self.flash.trigger(theme.CYAN, 0.08)
            self._banner(f"Level {self.level}", theme.TEXT, 30, 1.8, sub=bonus_text, priority=3)
            for _ in range(2):
                self.particles.burst(BOARD.centerx + random.randint(-160, 160), BOARD.y + 40, theme.CYAN, 10, 1.0,
                                     colors=[theme.CYAN, theme.VIOLET, theme.WHITE])

    def _finish(self, title: str):
        self.phase = "end"
        self.selected = None
        stats = [("Level", self.level), ("Longest cascade", f"x{self.best_combo}"), ("Cleared", self.cleared),
                 ("Specials", self.specials_made)]
        sub = {"Timed": "Score as much as you can in 90 seconds", "Moves": "Make every one of your 30 swaps count",
               "Zen": "A calm session"}[self.mode]
        self.audio.play("gc_end", 0.9)
        self.feel("end")
        if self.view is not None:                           # the panel over the wall tells the run first
            self.lesson = self.drag = None
            title, sub = self.view.hud.finish(title)
        self.game_over(self.points, won=self.level > 1, title=title, subtitle=sub, stats=stats, delay=0.9 if self.view is None else 14.0)

    def _after(self) -> bool:
        """The end in the engine window: play again, or go on to the results, which come by themselves after a while."""
        if self._results is None or self.view.hud.end_age < 0.9:      # (whoever was still swapping has let go by then)
            return False
        inp = self.input
        on = self.view.hud.at(inp.mouse_pos) if inp.clicked(1) else None
        if on == "results" or inp.key_pressed(pygame.K_RETURN) or inp.key_pressed(pygame.K_KP_ENTER) or inp.pressed("pause"):
            self._results_delay = 0.0
        elif on == "again" or inp.pressed("restart") or inp.pressed("confirm"):
            self.restart()
            return True
        return False

    # ------------------------------------------------------------------ popups
    def _pop(self, x, y, text, color, size, sub=None, subcolor=theme.TEXT):
        x = min(max(x, BX + 56), BOARD.right - 56)
        y = min(max(y, BY + 40), BOARD.bottom - 40)
        self.pops.append([x, y, text, color, size, 1.1, 1.1, sub, subcolor])

    def _banner(self, text, color, size, life, sub=None, priority=0):
        """One big message at a time; a higher priority message replaces a lower one."""
        cur = self.banner
        if cur is not None and cur[3] > 0.35 and cur[6] > priority:
            return
        self.banner = [text, color, size, life, life, sub, priority]

    # ------------------------------------------------------------------ hints & input
    def show_hint(self):
        if self.phase != "idle":
            return
        moves = self.moves_cache or B.find_moves(self.grid)
        if moves:
            self.hint = random.choice(moves)

    def _early_input(self, dt):
        """While stones still move: the cursor travels, buttons answer, and a swap can be begun on a stone that lies still already."""
        inp = self.input
        if self.selected is None:
            for name, dr, dc in (("left", 0, -1), ("right", 0, 1), ("up", -1, 0), ("down", 1, 0)):
                if inp.nav(name) and B.in_board(self.cursor[0] + dr, self.cursor[1] + dc):
                    self.cursor = (self.cursor[0] + dr, self.cursor[1] + dc)
        if self.mode == "Zen" and inp.pressed("action3"):
            self.leaving = True
        if self.early is not None:
            self.early[4] += dt
            if self.early[3] is None:
                if inp.mouse_down(1):
                    self.early[4] = 0.0
                else:
                    self.early[3] = self.on_board(inp.mouse_pos)
        if inp.clicked(1):
            pos, self.early = inp.mouse_pos, None
            chip, cell = self._chip_hit(pos), self.cell_at(pos)
            if chip == "pause":
                self.app.auto_pause()
            elif chip == "finish":
                self.leaving = True
            elif chip is None and cell is not None:
                p = self.grid[cell[0]][cell[1]]
                if p is not None and p.mv is None and p.pop_delay < 0 and p.pop < 0:
                    self.early = [cell, p, self.on_board(pos), None if inp.mouse_down(1) else self.on_board(pos), 0.0]

    def _board_input(self):
        inp = self.input
        acted = False
        early, self.early = self.early, None
        if early is not None and (self.grid[early[0][0]][early[0][1]] is not early[1] or early[4] > EARLY):
            early = None                                        # another stone lies there now, or it was long ago
        elif early is not None and early[3] is None and not inp.mouse_down(1):
            early[3] = self.on_board(inp.mouse_pos)             # let go in the very moment they came to rest
        # keyboard: arrows move the cursor, or swap once a gem is picked up
        for name, dr, dc in (("left", 0, -1), ("right", 0, 1), ("up", -1, 0), ("down", 1, 0)):
            if inp.nav(name):
                acted = True
                r, c = self.cursor
                nr, nc = r + dr, c + dc
                if not B.in_board(nr, nc):
                    continue
                if self.selected is not None:
                    src = self.selected
                    dst = (src[0] + dr, src[1] + dc)
                    if B.in_board(*dst):
                        self.selected = None
                        valid = B.swap_is_valid(self.grid, src, dst)
                        if self._try_swap(src, dst):
                            self.cursor = dst if valid else src
                else:
                    self.cursor = (nr, nc)
        if inp.pressed("confirm"):
            acted = True
            self.selected = None if self.selected == self.cursor else self.cursor
            self.audio.play("gc_lift", 0.8)
        if inp.key_pressed(pygame.K_h):
            self.show_hint()
            self.idle_t = HINT_AFTER
            return
        if self.mode == "Zen" and inp.pressed("action3"):
            self._finish("Session complete")
            return
        # pointer: click to pick up then click a neighbour, or drag/swipe toward one
        if inp.clicked(1):
            acted = True
            pos = inp.mouse_pos
            if self._chip_hit(pos) == "hint":
                self.show_hint()
                self.idle_t = HINT_AFTER
                return
            if self._chip_hit(pos) == "finish":
                self._finish("Session complete")
                return
            if self._chip_hit(pos) == "pause":
                self.app.auto_pause()
                return
            cell = self.cell_at(pos)
            self.drag = None
            if cell is not None:
                if self.selected is not None and B.adjacent(self.selected, cell):
                    self._try_swap(self.selected, cell)
                    self.selected = None
                else:
                    self.drag = {"cell": cell, "at": self.on_board(pos), "was": self.selected == cell, "done": False}
                    self.selected = cell
                    self.cursor = cell
        elif early is not None:
            self.drag = {"cell": early[0], "at": early[2], "was": False, "done": False}
            self.selected = self.cursor = early[0]
        d = self.drag
        if d is not None:
            acted = True
            gone = early[3] if early is not None else None       # it was let go before the stones lay still
            if (gone is not None or inp.mouse_down(1)) and not d["done"]:
                dx, dy = (now - then for now, then in zip(gone or self.on_board(inp.mouse_pos), d["at"], strict=True))
                if max(abs(dx), abs(dy)) > 0.38:
                    if abs(dx) > abs(dy):
                        dr, dc = 0, (1 if dx > 0 else -1)
                    else:
                        dr, dc = (1 if dy > 0 else -1), 0
                    src = d["cell"]
                    dst = (src[0] + dr, src[1] + dc)
                    d["done"] = True
                    self.selected = None
                    if B.in_board(*dst) and self._try_swap(src, dst):
                        self._let_go(src, dst)
                else:
                    self.pull = [d["cell"], dx, 0.0] if abs(dx) > abs(dy) else [d["cell"], 0.0, dy]
            if inp.mouse_up(1) or not inp.mouse_down(1):
                if not d["done"]:
                    self.audio.play("gc_lift", 0.8)          # a click: it is picked up, or put down
                    if d["was"]:
                        self.selected = None
                self.drag = None
        if acted:
            self.idle_t = 0.0
            self.hint = None

    def _let_go(self, src, dst):
        """The dragged stone goes on from where the finger brought it, which only the engine window shows."""
        if self.view is not None and self.pull is not None and self.pull[0] == src:
            p = self.grid[dst[0]][dst[1]]
            p.x, p.y = p.mv[0], p.mv[1] = p.x + self.pull[1], p.y + self.pull[2]
        self.pull = None

    def _chip_hit(self, pos):
        if self.view is not None:
            return self.view.hud.at(pos)
        if self._hint_rect().collidepoint(pos):
            return "hint"
        if self.mode == "Zen" and self._finish_rect().collidepoint(pos):
            return "finish"
        return None

    @staticmethod
    def _right_cx() -> int:
        return (PANEL.right + WIDTH) // 2

    def _hint_rect(self) -> pygame.Rect:
        r = pygame.Rect(0, 0, WIDTH - PANEL.right - 70, 48)
        r.center = (self._right_cx(), 540)
        return r

    def _finish_rect(self) -> pygame.Rect:
        r = self._hint_rect()
        return r.move(0, 60)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.view is not None and not self.view.loaded:
            self.play_time = 0.0          # the fountain is still being made: nothing begins before you can see it
            return
        if self.view is not None and self.phase == "end" and self._after():
            return
        if self.lesson is not None:
            self.lesson[2] -= dt
            if self.lesson[2] <= 0:
                self.lesson = None
        self.backdrop.update(dt)
        sound.place(self)
        self._felt[1] -= dt
        self.flow = damp(self.flow, 0.0, 1.1, dt)
        if self.pull is not None and (self.drag is None or self.phase != "idle"):       # let go without a swap: it goes back
            self.pull[1:] = (damp(v, 0.0, 16, dt) for v in self.pull[1:])
            if max(map(abs, self.pull[1:])) < 0.01:
                self.pull = None
        busy = False
        for row in self.grid:
            for p in row:
                if p is None:
                    continue
                if self._step_piece(p, dt):
                    busy = True
                if p.pop_delay >= 0:
                    p.pop_delay -= dt
                    if p.pop_delay < 0:
                        p.pop = 0.0
                        self._gem_pop_fx(p, int(round(p.x)), int(round(p.y)))
                elif p.pop >= 0:
                    p.pop += dt
        for b in self.beams:
            b["t"] += dt
        self.beams = [b for b in self.beams if b["t"] < 0.4]
        for b in self.bolts:
            b[1] += dt
        self.bolts = [b for b in self.bolts if b[1] < 0.4]
        for pp in self.pops:
            pp[5] -= dt
            pp[1] -= 34 * dt
        self.pops = [pp for pp in self.pops if pp[5] > 0]
        if self.banner is not None:
            self.banner[3] -= dt
            if self.banner[3] <= 0:
                self.banner = None
        self.level_pop = damp(self.level_pop, 0.0, 4, dt)
        self.shown = damp(self.shown, self.points, 8, dt)
        if abs(self.shown - self.points) < 0.5:
            self.shown = float(self.points)
        self.score = int(round(self.shown))
        tx, ty = self.cell_center(self.cursor[1], self.cursor[0])
        self.cursor_pos[0] = damp(self.cursor_pos[0], tx, 24, dt)
        self.cursor_pos[1] = damp(self.cursor_pos[1], ty, 24, dt)
        mouse = self.input.mouse_pos
        self.finish_hover = damp(self.finish_hover, 1.0 if self._finish_rect().collidepoint(mouse) else 0.0, 16, dt)
        self.hint_hover = damp(self.hint_hover, 1.0 if self._hint_rect().collidepoint(mouse) else 0.0, 16, dt)
        if self.over or self.phase == "end":
            return
        # the clock runs from the first swap, through animations, until the run ends
        if self.mode == "Timed" and self.started and not self.timeup:
            self.time_left = max(0.0, self.time_left - dt)
            whole = int(math.ceil(self.time_left))
            if whole <= 10 and whole != self.tick_sec:
                self.tick_sec = whole
                if whole > 0:
                    self.audio.play("gc_tick", 0.6 + 0.04 * (10 - whole))
            if self.time_left <= 0:
                self.timeup = True
                self._banner("Time!", theme.RED, 30, 1.4, priority=4)
        self.pt += dt
        ph = self.phase
        if ph == "intro":
            if not busy and self.pt > 0.2:
                self.phase = "idle"
                self.moves_cache = B.find_moves(self.grid)
        elif ph == "idle":
            if self.timeup:
                self._finish("Time's up")
                return
            self.idle_t += dt
            if self.idle_t > HINT_AFTER and self.hint is None and self.moves_cache:
                self.show_hint()
            if self.leaving:
                self._finish("Session complete")
                return
            self._board_input()
        if ph not in ("intro", "idle"):
            self._early_input(dt)
        if ph == "swap":
            if not busy:
                self._after_swap()
        elif ph == "back":
            if not busy:
                self.phase = "idle"
                self.idle_t = 0.0
        elif ph == "clear":
            for ev in self.events:
                if ev[0] >= 0 and self.pt >= ev[0]:
                    self._fire_event(ev[1], ev[2])
                    ev[0] = -1.0
            if self.pt >= self.clear_len:
                self._finish_clear()
        elif ph == "fall":
            if not busy:
                self._settle()
        elif ph == "shuffle" and not busy:
            self.phase = "idle"
            self.idle_t = 0.0

    # ------------------------------------------------------------------ drawing
    def _piece_draw(self, surf, p: Piece, ox: int, oy: int):
        px, py = self.cell_center(p.x, p.y)
        if py < BY - CELL:
            return
        sx = sy = 1.0
        dy = 0.0
        dx = 0.0
        if p.born < 1.0:
            sx = sy = max(0.01, out_back(p.born))
        if p.pop >= 0:
            k = clamp(p.pop / POP_TIME)
            s = 1 + 0.25 * k / 0.3 if k < 0.3 else 1.25 * (1 - (k - 0.3) / 0.7) ** 1.6
            sx = sy = s
            if p.pop_to is not None:
                tx, ty = self.cell_center(p.pop_to[1], p.pop_to[0])
                e = k * k
                px += (tx - px) * e
                py += (ty - py) * e
        elif p.land >= 0 and not self.reduced_motion:
            sq = math.exp(-9 * p.land) * math.cos(26 * p.land) * p.amp
            sx, sy = 1 + sq, 1 - sq
            dy = (1 - sy) * GEM / 2          # keep the base planted on the cell floor
        if p.wiggle > 0 and not self.reduced_motion:
            dx = math.sin(p.wiggle * 60) * 4 * (p.wiggle / 0.3)
        cell = (int(round(p.y)), int(round(p.x)))
        is_sel = self.selected == cell and self.phase == "idle"
        if is_sel:
            bob = 1.08 + 0.04 * math.sin(self.time * 9)
            sx *= bob
            sy *= bob
        hint = self.hint
        if hint and self.phase == "idle" and not self.reduced_motion:
            for i, hc in enumerate(hint):
                if hc == cell:
                    other = hint[1 - i]
                    f = 0.5 - 0.5 * math.cos(self.time * 5)
                    dx += (other[1] - cell[1]) * CELL * 0.16 * f
                    dy += (other[0] - cell[0]) * CELL * 0.16 * f
                    sx *= 1 + 0.06 * f
                    sy *= 1 + 0.06 * f
        phase = int(self.time * 3) % 6
        sprite = art.gem_sprite(p.kind, p.special, GEM, phase)
        if p.special:
            col = art.COLORS[p.kind] if p.kind >= 0 else art.COLORS[phase]
            pulse = 0.5 + 0.5 * math.sin(self.time * 4 + p.x * 1.7)
            draw.glow(surf, (px + ox + dx, py + oy + dy), 40, col, round(0.2 + 0.25 * pulse, 1))
        if abs(sx - 1) > 0.01 or abs(sy - 1) > 0.01:
            w, h = max(2, int(sprite.get_width() * sx)), max(2, int(sprite.get_height() * sy))
            sprite = pygame.transform.smoothscale(sprite, (w, h))
        surf.blit(sprite, sprite.get_rect(center=(round(px + ox + dx), round(py + oy + dy))))
        if p.pop >= 0 and p.pop < 0.09:
            # a quick bright flash as the gem breaks
            col = art.COLORS[p.kind] if p.kind >= 0 else theme.WHITE
            draw.glow(surf, (px + ox, py + oy), 40, col, 0.4)

    def _draw_beam(self, surf, b, ox, oy):
        life = clamp(b["t"] / 0.4)
        k = (1 - life) ** 0.6
        thick = max(2, int(CELL * 0.9 * k))
        if b["h"]:
            img = self._beam_surface(True)
            img = pygame.transform.scale(img, (BOARD.w, thick))
            surf.blit(img, (BX + ox, BY + (b["i"] + 0.5) * CELL - thick // 2 + oy), special_flags=pygame.BLEND_ADD)
        else:
            img = self._beam_surface(False)
            img = pygame.transform.scale(img, (thick, BOARD.h))
            surf.blit(img, (BX + (b["i"] + 0.5) * CELL - thick // 2 + ox, BY + oy), special_flags=pygame.BLEND_ADD)

    def _beam_surface(self, horizontal: bool) -> pygame.Surface:
        def make():
            s = pygame.Surface((8, 64) if horizontal else (64, 8))
            for i in range(64):
                k = 1 - abs(i - 31.5) / 32
                v = int(255 * k ** 1.5)
                col = (v, v, min(255, v + 20))
                if horizontal:
                    pygame.draw.line(s, col, (0, i), (7, i))
                else:
                    pygame.draw.line(s, col, (i, 0), (i, 7))
            return s

        return draw.cached(("gc_beam", horizontal), make)

    def _draw_cursor(self, surf, ox, oy):
        if self.phase not in ("idle",) or self.input.last_device not in ("keyboard", "gamepad"):
            return
        x, y = self.cursor_pos
        rect = pygame.Rect(0, 0, CELL - 2, CELL - 2)
        rect.center = (round(x + ox), round(y + oy))
        sel = self.selected == self.cursor
        pulse = 0.5 + 0.5 * math.sin(self.time * 7)
        # the cursor is interface, so it gets the shared white focus ring rather than a gem colour
        draw.outline_rect(surf, rect, (*theme.FOCUS, int(190 + 65 * pulse)), 14, 3 if sel else 2)

    def _draw_hover(self, surf, ox, oy):
        if self.phase != "idle" or self.input.last_device not in ("mouse", "touch"):
            return
        cell = self.cell_at(self.input.mouse_pos)
        if cell is not None:
            rect = pygame.Rect(BX + cell[1] * CELL + 2, BY + cell[0] * CELL + 2, CELL - 4, CELL - 4).move(ox, oy)
            draw.outline_rect(surf, rect, (255, 255, 255, 70), 12, 2)

    def _draw_selected(self, surf, ox, oy):
        if self.selected is None or self.phase != "idle":
            return
        r, c = self.selected
        rect = pygame.Rect(BX + c * CELL + 2, BY + r * CELL + 2, CELL - 4, CELL - 4).move(ox, oy)
        draw.outline_rect(surf, rect, (255, 255, 255, 255), 12, 3)
        # neighbours light up so it is obvious where the gem can go
        for dr, dc in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            nr, nc = r + dr, c + dc
            if B.in_board(nr, nc):
                cx, cy = self.cell_center(nc, nr)
                draw.circle(surf, (255, 255, 255, 140), (cx + ox, cy + oy), 4)

    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        ox, oy = self.shake.offset
        self.draw_side_panels(surf, PANEL, self._side_stats())
        surf.blit(self._panel_img, (PANEL.x - 40 + ox, PANEL.y - 40 + oy))
        self._draw_hover(surf, ox, oy)
        clip = surf.get_clip()
        surf.set_clip(BOARD.inflate(10, 6).move(ox, oy - 3))
        rows = self.grid
        moving = []
        for row in rows:
            for p in row:
                if p is None:
                    continue
                if p.mv is not None or p.pop >= 0 or p.land >= 0 or p.born < 1:
                    moving.append(p)
                else:
                    self._piece_draw(surf, p, ox, oy)
        for p in moving:
            self._piece_draw(surf, p, ox, oy)
        self._draw_selected(surf, ox, oy)
        for b in self.beams:
            self._draw_beam(surf, b, ox, oy)
        surf.set_clip(clip)
        for jag, t, col in self.bolts:
            k = 1 - clamp(t / 0.4)
            pts = [(x + ox, y + oy) for x, y in jag]
            fade = k ** 0.4
            draw.polyline(surf, theme.mix(theme.BG, theme.mix(col, theme.WHITE, 0.75), fade), pts, 4 if k > 0.5 else 2)
        self._draw_cursor(surf, ox, oy)
        self.draw_fx(surf)
        self._draw_pops(surf)
        self._draw_hud(surf)


    @staticmethod
    def _outlined(surf, text, pos, size, color, alpha=255):
        """Text with a dark outline so it stays readable on top of bright gems."""
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (2, 2)):
            draw_vtext(surf, text, (pos[0] + dx, pos[1] + dy), size, (10, 12, 24), anchor="center", weight=1.2, alpha=alpha)
        draw_vtext(surf, text, pos, size, color, anchor="center", weight=1.2, alpha=alpha)

    def _draw_pops(self, surf):
        for x, y, text, color, size, life, mx, sub, subcolor in self.pops:
            k = life / mx
            alpha = int(255 * min(1.0, k * 3))
            grow = 1.2 if k > 0.88 else 1.0     # two sizes only: every new size is a fresh text render
            self._outlined(surf, text, (x, y), int(size * grow), color, alpha)
            if sub:
                self._outlined(surf, sub, (x, y + size * 1.25), size * 0.95, subcolor, alpha)
        b = self.banner
        if b is not None:
            text, color, size, life, mx, sub, _prio = b
            alpha = int(255 * min(1.0, life / 0.3, (mx - life) / 0.12 + 0.05))
            hud.banner(surf, text, (BOARD.centerx, BOARD.y + 76), size, sub=sub or "", color=color, alpha=max(0, alpha))

    def _side_stats(self):
        if self.mode == "Timed":
            return [("Time", fmt_time(self.time_left)), ("Longest cascade", f"x{max(1, self.best_combo)}")]
        if self.mode == "Moves":
            return [("Swaps left", self.moves_left), ("Longest cascade", f"x{max(1, self.best_combo)}")]
        return [("Gems cleared", self.cleared), ("Longest cascade", f"x{max(1, self.best_combo)}")]

    def _draw_hud(self, surf):
        left, width = PANEL.x, PANEL.w
        base = goal(self.level - 1) if self.level > 1 else 0
        top = goal(self.level)
        frac = (self.shown - base) / (top - base)
        pop = self.level_pop
        draw_vtext(surf, f"Level {self.level}", (left + 4, 34), 16 + int(4 * pop), theme.TEXT, weight=1.2)
        draw_vtext(surf, f"Next at {top:,}", (left + width - 4, 36), 13, theme.TEXT_DIM, anchor="topright",
                   weight=1.05)
        hud.bar(surf, pygame.Rect(left, 62, width, 8), clamp(frac))
        if not self.started and self.phase in ("intro", "idle"):
            self.draw_prompt(surf, "Swap two gems to start", y=98)
        elif self.mode == "Timed":
            low = self.time_left <= 10 and self.started
            col = theme.RED if low else theme.TEXT
            if low and int(self.time * 4) % 2 == 0:
                col = theme.ORANGE
            icons.draw_icon(surf, "timer", (left + 14, 98), 20, col)
            draw_vtext(surf, fmt_time(self.time_left), (left + 32, 98), 16, col, anchor="midleft", weight=1.15)
            hud.bar(surf, pygame.Rect(left + 96, 94, width - 96, 8), self.time_left / TIMED_START,
                    theme.RED if low else theme.ACCENT)
        elif self.mode == "Moves":
            low = self.moves_left <= 5
            col = theme.RED if low else theme.TEXT
            icons.draw_icon(surf, "sparkle", (left + 14, 98), 20, col)
            label = f"{self.moves_left} swaps"
            draw_vtext(surf, label, (left + 32, 98), 16, col, anchor="midleft", weight=1.15)
            bx = left + 32 + measure(label, 16, 1.15) + 16
            hud.bar(surf, pygame.Rect(bx, 94, left + width - bx, 8), self.moves_left / MOVES_START,
                    theme.RED if low else theme.ACCENT)
        else:
            icons.draw_icon(surf, "sparkle", (left + 14, 98), 20, theme.TEXT_DIM)
            draw_vtext(surf, "Zen: no clock, no pressure", (left + 32, 98), 14, theme.TEXT_DIM, anchor="midleft",
                       weight=1.1)
        self._draw_chip(surf, self._hint_rect(), "bulb", "Hint", "H", self.hint_hover)
        if self.mode == "Zen":
            self._draw_chip(surf, self._finish_rect(), "flag", "Finish", "C", self.finish_hover)

    def _draw_chip(self, surf, rect, icon, label, key, hover):
        grow = rect.inflate(int(6 * hover), int(4 * hover))
        hud.tile(surf, grow, color=theme.mix(theme.SURFACE, theme.SURFACE_2, 0.5 + 0.5 * hover))
        icons.draw_icon(surf, icon, (grow.x + 26, grow.centery), 20, theme.TEXT if hover > 0.5 else theme.TEXT_DIM)
        draw_vtext(surf, label, (grow.x + 48, grow.centery), 13, theme.TEXT, anchor="midleft", weight=1.1)
        hud.keycaps(surf, [(key, "")], (grow.right - 38, grow.centery))

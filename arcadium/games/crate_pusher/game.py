"""Crate Courier gameplay: push every crate onto a goal pad.

Progress is saved in ``self.data["done"]`` as ``{level_index: {"stars": n, "moves": m}}``.
The score is the total number of stars; a result is submitted after every level.
"""

from __future__ import annotations

import math
import random
from collections import deque

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp, out_cubic
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_paragraph, draw_text, draw_vtext
from ...ui import hud
from ..base import GameScene
from . import art
from .levels import CHAPTERS, LEVELS
from .solver import DIRS, Level, Solver, dir_between, flood, path_cells

ACCENT = theme.AMBER
STEP = 0.115                 # seconds per courier step
BOARD = pygame.Rect(292, 124, 696, 564)
PER_CHAPTER = 10
KEYS = {"up": 0, "down": 1, "left": 2, "right": 3}


def stars_for(moves: int, par: int) -> int:
    if moves <= par + max(3, par * 0.12):
        return 3
    if moves <= par * 1.6 + 10:
        return 2
    return 1


class Mover:
    """Linear tween of a sprite between two cells (in tile units)."""

    __slots__ = ("x", "y", "fx", "fy", "tx", "ty", "t", "dur")

    def __init__(self, x, y):
        self.x = self.fx = self.tx = float(x)
        self.y = self.fy = self.ty = float(y)
        self.t = self.dur = 1.0

    def go(self, tx, ty, dur):
        self.fx, self.fy, self.tx, self.ty = self.x, self.y, float(tx), float(ty)
        self.t, self.dur = 0.0, dur

    def snap(self, x, y):
        self.x = self.fx = self.tx = float(x)
        self.y = self.fy = self.ty = float(y)
        self.t = self.dur = 1.0

    @property
    def progress(self):
        return clamp(self.t / self.dur)

    def update(self, dt):
        if self.t < self.dur:
            self.t = min(self.dur, self.t + dt)
            k = self.t / self.dur
            self.x = self.fx + (self.tx - self.fx) * k
            self.y = self.fy + (self.ty - self.fy) * k


class Button:
    def __init__(self, rect, label, key, icon):
        self.rect = pygame.Rect(rect)
        self.label, self.key, self.icon = label, key, icon
        self.hover = 0.0
        self.press = 0.0
        self.enabled = True

    def draw(self, surf, active=False):
        r = self.rect
        bg = theme.mix(theme.SURFACE_2, theme.SURFACE_3, self.hover)
        if self.press > 0.5:
            bg = theme.SURFACE_3
        alpha = 235 if self.enabled else 120
        draw.round_rect(surf, r, (*bg, alpha), theme.RADIUS_M)
        if active:
            draw.outline_rect(surf, r.inflate(4, 4), theme.FOCUS, theme.RADIUS_M + 2, 2)
        tint = theme.TEXT if active else (theme.TEXT_DIM if self.enabled else theme.TEXT_FAINT)
        icons.draw_icon(surf, self.icon, (r.x + 28, r.centery), 20, tint)
        draw_vtext(surf, self.label, (r.x + 50, r.centery), 14, theme.TEXT if self.enabled else theme.TEXT_FAINT,
                   anchor="midleft", weight=1.15)


class CrateCourier(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.backdrop = Backdrop(colors=(theme.AMBER, theme.ORANGE, theme.TEAL), blob_strength=0.18, seed=5)
        self._parsed: dict[int, Level] = {}
        self.done: dict = self.data.setdefault("done", {})
        self.state = "select"
        self.idx = 0
        self.cursor = self._first_open()
        self.select_t = 0.0
        self.hover_cell = -1
        self.btns = {
            "undo": Button((40, 196, 224, 48), "Undo", "U", "undo"),
            "restart": Button((40, 254, 224, 48), "Restart", "R", "restart"),
            "hint": Button((40, 312, 224, 48), "Hint", "H", "bulb"),
            "levels": Button((40, 370, 224, 48), "Levels", "L", "grid"),
        }
        self.btn_cells: dict[int, pygame.Rect] = {}
        self.app.audio.warm("step", "drop", "pickup", "swap", "error", "win", "tick", "click")
        self._reset_play_state()
        self.score = self.total_stars()

    # ------------------------------------------------------------------ progress
    def total_stars(self) -> int:
        return sum(int(v.get("stars", 0)) for v in self.done.values())

    def is_done(self, i) -> bool:
        return str(i) in self.done

    def is_open(self, i) -> bool:
        """A level opens once one of the three before it is finished, so a hard one never blocks the way."""
        return i == 0 or any(self.is_done(j) for j in range(max(0, i - 3), i)) or self.is_done(i)

    def _first_open(self) -> int:
        for i in range(len(LEVELS)):
            if not self.is_done(i) and self.is_open(i):
                return i
        return 0

    def level_obj(self, i) -> Level:
        lv = self._parsed.get(i)
        if lv is None:
            lv = self._parsed[i] = Level(LEVELS[i]["rows"])
        return lv

    # ------------------------------------------------------------------ level loading
    def _reset_play_state(self):
        self.lv = None
        self.crates: list[int] = []
        self.player = 0
        self.facing = 1
        self.history: list = []
        self.moves = self.pushes = self.undos = 0
        self.queue: deque = deque()
        self.buffer = None
        self.hold_dir = None
        self.hold_t = 0.0
        self.undo_hold = 0.0
        self.hint_solver = None
        self.hint_plan = None
        self.hint_on = False
        self.hint_msg = ""
        self.stuck = 0.0
        self.bump = (0.0, 0, 0.0)           # (time left, direction, strength)
        self.won_t = 0.0
        self.walked = 0.0
        self.stars_earned = 0
        self.hinted = False                 # a hint voids the clean-clear trophy for this attempt
        self.path_preview: list = []
        self._preview_key = None

    def load_level(self, idx: int):
        self.idx = idx
        self.over = False
        self._results = None
        self.state = "play"
        self.tweens.clear()
        self._reset_play_state()
        self.lv = self.level_obj(idx)
        lv = self.lv
        self.crates = list(lv.crates)
        self.player = lv.player
        self.facing = 1
        cells = [i for i in range(lv.w * lv.h) if lv.floor[i] or lv.shown[i]]
        xs, ys = [i % lv.w for i in cells], [i // lv.w for i in cells]
        self.box = (min(xs), min(ys), max(xs), max(ys))
        cols, rows = self.box[2] - self.box[0] + 1, self.box[3] - self.box[1] + 1
        self.ts = max(28, min(76, BOARD.w // cols, BOARD.h // rows))
        self.ox = BOARD.centerx - cols * self.ts // 2
        self.oy = BOARD.centery - rows * self.ts // 2 + 8
        self.board_surf = art.render_board(lv, self.ts, self.box)
        self.pm = Mover(*self._tile(self.player))
        self.cm = [Mover(*self._tile(c)) for c in self.crates]
        self.lit = [1.0 if c in lv.goals else 0.0 for c in self.crates]
        self.pop = [0.0] * len(self.crates)
        self.intro = 0.0
        self.step_phase = 0.0
        self.cheer = 0.0
        self.app.audio.play("open", 0.35, pitch=1.2)

    def restart(self) -> None:
        """Retry the current level in place (also used by the pause menu and results screen)."""
        if self.lv is not None:
            self.load_level(self.idx)
        else:
            super().restart()

    def _tile(self, cell):
        lv = self.lv
        return cell % lv.w - self.box[0], cell // lv.w - self.box[1]

    def _screen(self, tx, ty):
        return self.ox + tx * self.ts, self.oy + ty * self.ts

    def _cell_at(self, p):
        lv = self.lv
        tx, ty = (p[0] - self.ox) // self.ts, (p[1] - self.oy) // self.ts
        cx, cy = int(tx) + self.box[0], int(ty) + self.box[1]
        if cx < self.box[0] or cy < self.box[1] or cx > self.box[2] or cy > self.box[3]:
            return -1
        return cy * lv.w + cx

    # ------------------------------------------------------------------ moves
    def ready(self) -> bool:
        return self.pm.t >= self.pm.dur * 0.55

    def try_move(self, d: int, direct: bool = True) -> bool:
        """Step (or push) one cell in direction ``d``. Returns False when blocked."""
        lv = self.lv
        if self.state != "play":
            return False
        dx, dy = DIRS[d]
        step = dy * lv.w + dx
        nxt = self.player + step
        self.facing = d
        pushed = -1
        if lv.wall[nxt]:
            return self._blocked(d, direct, 0.5)
        if nxt in self.crates:
            beyond = nxt + step
            if lv.wall[beyond] or beyond in self.crates:
                return self._blocked(d, direct, 1.0)
            pushed = self.crates.index(nxt)
        self.history.append((self.player, tuple(self.crates), self.facing, pushed >= 0))
        self.player = nxt
        self.moves += 1
        self.pm.go(*self._tile(nxt), STEP)
        self.walked += 1
        self.app.audio.play("step", 0.35, pitch=0.9 + 0.2 * random.random(), cooldown=0.04)
        if pushed >= 0:
            self._push(pushed, nxt + step, d)
        else:
            self._dust(self.pm.fx, self.pm.fy, d, 2)
        if pushed >= 0 and self.hint_on:
            self.hint_msg = ""
        self._check_win()
        return True

    def _blocked(self, d, direct, strength):
        if direct:
            self.bump = (0.16, d, strength)
            self.app.audio.play("error", 0.25 * strength + 0.1, pitch=1.2, cooldown=0.12)
            self.stuck = 0.2
        self.queue.clear()
        return False

    def _push(self, ci, dest, d):
        lv = self.lv
        was_lit = self.crates[ci] in lv.goals
        self.crates[ci] = dest
        self.pushes += 1
        self.cm[ci].go(*self._tile(dest), STEP)
        self.app.audio.play("drop", 0.5, pitch=0.85 + 0.1 * random.random(), cooldown=0.04)
        self._dust(self.cm[ci].fx, self.cm[ci].fy, d, 4)
        on = dest in lv.goals
        if on and not was_lit:
            self.pop[ci] = 1.0
            cx, cy = self._screen(*(v + 0.5 for v in self._tile(dest)))
            self.particles.emit(cx, cy, 9, theme.GREEN, speed=(80, 220), life=(0.3, 0.7), size=(2, 4.5), drag=3.0,
                                colors=[theme.GREEN, theme.WHITE, theme.LIME])
            self.particles.emit(cx, cy, 1, theme.GREEN, speed=(0, 0), life=(0.4, 0.4), size=(self.ts * 0.2, self.ts * 0.2),
                                end_size=2.4, kind="ring", drag=0)
            self.floaters.add(cx, cy - self.ts * 0.5, "+1", theme.GREEN, 18, 0.8, 34)
            delivered = sum(1 for c in self.crates if c in lv.goals)
            self.app.audio.play("pickup", 0.7, pitch=0.9 + 0.08 * delivered)
            self.shake.add(0.05)
        elif was_lit and not on:
            self.app.audio.play("tick", 0.3, pitch=0.7)

    def _dust(self, tx, ty, d, n):
        dx, dy = DIRS[d]
        cx, cy = self._screen(tx + 0.5 - dx * 0.25, ty + 0.75 - dy * 0.25)
        self.particles.emit(cx, cy, n, (150, 160, 200), speed=(10, 50), angle=(0, 360), life=(0.2, 0.4),
                            size=(1.5, 3), drag=3.0)

    def undo(self):
        if not self.history or self.state != "play":
            self.app.audio.play("error", 0.2, pitch=1.4, cooldown=0.15)
            return
        player, crates, facing, pushed = self.history.pop()
        self.queue.clear()
        self.buffer = None
        self.moves -= 1
        self.undos += 1
        if pushed:
            self.pushes -= 1
        lv = self.lv
        self.player = player
        self.facing = facing
        self.pm.go(*self._tile(player), 0.09)
        for i, c in enumerate(crates):
            if c != self.crates[i]:
                self.cm[i].go(*self._tile(c), 0.09)
                self.lit[i] = 1.0 if c in lv.goals else 0.0
        self.crates = list(crates)
        self.app.audio.play("swap", 0.45, pitch=0.8, cooldown=0.03)

    def _check_win(self):
        if all(c in self.lv.goals for c in self.crates):
            self._win()

    def _win(self):
        self.state = "won"
        self.won_t = 0.0
        self.queue.clear()
        e = LEVELS[self.idx]
        self.stars_earned = stars_for(self.moves, e["par"])
        prev = self.done.get(str(self.idx), {})
        best_stars = max(self.stars_earned, int(prev.get("stars", 0)))
        best_moves = min(self.moves, int(prev.get("moves", 10**6)))
        self.done[str(self.idx)] = {"stars": best_stars, "moves": best_moves}
        self.save()
        self.score = self.total_stars()
        self._award_trophies(e)
        for g in self.lv.goals:
            cx, cy = self._screen(*(v + 0.5 for v in self._tile(g)))
            self.particles.burst(cx, cy, theme.GREEN, 8, 0.7, glow=False, colors=[theme.GREEN, theme.AMBER, theme.WHITE])
        self.shake.add(0.12)
        self.flash.trigger(theme.GREEN, 0.14)
        self.app.audio.play("win", 0.8)
        chapter_done = all(self.is_done(j) for j in self._chapter_range(self.idx))
        nxt = self.idx + 1 if self.idx + 1 < len(LEVELS) else None
        title = "Chapter clear" if chapter_done else "Level clear"
        if all(self.is_done(j) for j in range(len(LEVELS))):
            title = "All cleared"
        sub = f"{CHAPTERS[e['chapter']][0]}  ·  level {self.idx % PER_CHAPTER + 1}  ·  {self.stars_earned} of 3 stars"
        stats = [("Moves", self.moves), ("Pushes", self.pushes), ("Par", e["par"]), ("Undos", self.undos)]
        self.game_over(self.score, won=True, title=title, subtitle=sub, stats=stats, delay=1.5,
                       next_action=(lambda: self.load_level(nxt)) if nxt is not None else None, next_label="Next level")

    def _award_trophies(self, e):
        self.unlock("first_level")
        if all(self.is_done(j) for j in range(PER_CHAPTER)):
            self.unlock("dock_cleared")
        if sum(1 for v in self.done.values() if int(v.get("stars", 0)) >= 3) >= 10:
            self.unlock("gold_10")
        if e["chapter"] == 2 and self.undos == 0 and not self.hinted:
            self.unlock("hub_clean")
        if all(self.is_done(j) for j in range(len(LEVELS))):
            self.unlock("all_cleared")

    @staticmethod
    def _chapter_range(i):
        c = i // PER_CHAPTER
        return range(c * PER_CHAPTER, (c + 1) * PER_CHAPTER)

    # ------------------------------------------------------------------ taps and pathing
    def tap_cell(self, cell):
        lv = self.lv
        if cell < 0 or lv.wall[cell]:
            self.app.audio.play("error", 0.2, pitch=1.3, cooldown=0.15)
            return
        self.queue.clear()
        self.buffer = None
        if cell == self.player:
            return
        d = dir_between(lv, self.player, cell)
        if d >= 0:
            if self.ready():
                self.try_move(d)
            else:
                self.buffer = d
            return
        seen = flood(lv, self.crates, self.player)
        if cell in self.crates:
            best = None
            for di, (dx, dy) in enumerate(DIRS):
                step = dy * lv.w + dx
                stand, target = cell - step, cell + step
                free = stand in seen and not lv.wall[target] and target not in self.crates
                if free and (best is None or seen[stand][0] < best[0]):
                    best = (seen[stand][0], stand, di)
            if best is None:
                self.app.audio.play("error", 0.25, pitch=1.2, cooldown=0.15)
                return
            _, stand, di = best
            self._queue_path(seen, stand)
            self.queue.append(di)
        elif cell in seen:
            self._queue_path(seen, cell)
        else:
            self.app.audio.play("error", 0.25, pitch=1.2, cooldown=0.15)

    def _queue_path(self, seen, target):
        cells = path_cells(seen, target)
        for a, b in zip(cells, cells[1:], strict=False):
            self.queue.append(dir_between(self.lv, a, b))

    def _update_preview(self):
        """Dotted route under the mouse so walking taps are predictable."""
        inp = self.input
        cell = self._cell_at(inp.mouse_pos) if inp.last_device == "mouse" else -1
        key = (cell, self.player, tuple(self.crates))
        if key == self._preview_key:
            return
        self._preview_key = key
        self.path_preview = []
        lv = self.lv
        if cell < 0 or lv.wall[cell] or cell == self.player or cell in self.crates:
            return
        seen = flood(lv, self.crates, self.player)
        if cell in seen:
            self.path_preview = path_cells(seen, cell)[1:]

    # ------------------------------------------------------------------ hint
    def request_hint(self):
        if self.state != "play":
            return
        self.hint_on = True
        self.hinted = True
        self.hint_msg = ""
        self.app.audio.play("toggle", 0.4)
        self._hint_refresh()

    def _hint_refresh(self):
        key = tuple(sorted(self.crates))
        if self.hint_plan is not None and key in self.hint_plan:
            return
        if self.hint_solver is None or tuple(sorted(self.hint_solver.nodes[0][2])) != key:
            self.hint_solver = Solver(self.lv, key, self.player, weight=1.6, max_nodes=120000)

    def _hint_work(self):
        s = self.hint_solver
        if s is None or not self.hint_on:
            return
        if not s.done:
            s.run(0.003)
        if s.done:
            if s.solution is not None:
                self.hint_plan = s.plan
                self.hint_msg = ""
            else:
                self.hint_msg = "NO WAY FORWARD - TRY UNDO"
            self.hint_solver = None

    def _hint_step(self):
        """(crate cell, direction, stand cell) of the suggested push, or None."""
        if not self.hint_on or not self.hint_plan:
            return None
        got = self.hint_plan.get(tuple(sorted(self.crates)))
        if got is None:
            return None
        stand, d = got
        dx, dy = DIRS[d]
        return stand + dy * self.lv.w + dx, d, stand

    # ------------------------------------------------------------------ input
    def _handle_buttons(self, dt):
        inp = self.input
        for b in self.btns.values():
            inside = b.rect.collidepoint(inp.mouse_pos)
            b.hover = damp(b.hover, 1.0 if inside and inp.last_device == "mouse" else 0.0, 16, dt)
            b.press = damp(b.press, 0.0, 12, dt)
        self.btns["undo"].enabled = bool(self.history)
        self.btns["hint"].enabled = self.state == "play"
        if inp.clicked(1):
            for name, b in self.btns.items():
                if b.rect.collidepoint(inp.mouse_pos):
                    b.press = 1.0
                    self._press_button(name)
                    inp.consume()
                    return True
        return False

    def _press_button(self, name):
        self.app.audio.play("click", 0.5)
        if name == "undo":
            self.undo()
        elif name == "restart":
            self.restart()
        elif name == "hint":
            self.request_hint()
        elif name == "levels":
            self.open_select()

    def open_select(self):
        self.state = "select"
        self.select_t = 0.0
        self.cursor = self.idx if self.lv is not None else self.cursor

    def _play_input(self, dt):
        inp = self.input
        if self._handle_buttons(dt):
            return
        if inp.pressed("restart"):
            self.restart()
            return
        if inp.key_pressed(pygame.K_l) or inp.key_pressed(pygame.K_TAB):
            self.open_select()
            return
        if inp.key_pressed(pygame.K_h):
            self.request_hint()
        undo_keys = (pygame.K_u, pygame.K_z, pygame.K_BACKSPACE)
        if any(inp.key_pressed(k) for k in undo_keys):
            self.undo()
            self.undo_hold = -0.3
        elif any(inp.key_held(k) for k in undo_keys):
            self.undo_hold += dt
            if self.undo_hold > 0.07:
                self.undo_hold = 0.0
                self.undo()
        else:
            self.undo_hold = 0.0
        if self.state != "play":
            return
        for name, d in KEYS.items():
            if inp.pressed(name):
                self.queue.clear()
                self.buffer = d
                self.hold_dir, self.hold_t = d, 0.0
        if self.hold_dir is not None:
            name = ("up", "down", "left", "right")[self.hold_dir]
            if inp.held(name):
                self.hold_t += dt
                if self.hold_t > 0.17 and self.buffer is None:
                    self.buffer = self.hold_dir
            else:
                self.hold_dir = None
        if inp.clicked(1) and BOARD.inflate(120, 40).collidepoint(inp.mouse_pos):
            self.tap_cell(self._cell_at(inp.mouse_pos))
        if self.ready():
            if self.buffer is not None:
                d, self.buffer = self.buffer, None
                self.try_move(d)
            elif self.queue and not self.try_move(self.queue.popleft(), direct=False):
                self.queue.clear()

    # ------------------------------------------------------------------ select screen input
    def _select_input(self, dt):
        inp = self.input
        n = len(LEVELS)
        moved = False
        for name, dx, dy in (("left", -1, 0), ("right", 1, 0), ("up", 0, -1), ("down", 0, 1)):
            if inp.nav(name):
                c, r = self.cursor % PER_CHAPTER, self.cursor // PER_CHAPTER
                if dx:
                    c = (c + dx) % PER_CHAPTER
                else:
                    r = (r + dy) % (n // PER_CHAPTER)
                self.cursor = r * PER_CHAPTER + c
                moved = True
        if inp.pressed("tab_next"):
            self.cursor = (self.cursor + PER_CHAPTER) % n
            moved = True
        if inp.pressed("tab_prev"):
            self.cursor = (self.cursor - PER_CHAPTER) % n
            moved = True
        if moved:
            self.app.audio.play("tick", 0.4, pitch=1.2)
        play = False
        if inp.clicked(1):
            for i, r in self.btn_cells.items():
                if r.collidepoint(inp.mouse_pos):
                    self.cursor = i
                    play = True
        if inp.pressed("confirm"):
            play = True
        if inp.mouse_moved and inp.last_device == "mouse":
            for i, r in self.btn_cells.items():
                if r.collidepoint(inp.mouse_pos) and i != self.cursor:
                    self.cursor = i
                    self.app.audio.play("hover", 0.15)
        if play and self.select_t > 0.25:
            if self.is_open(self.cursor):
                self.load_level(self.cursor)
            else:
                self.app.audio.play("error", 0.3)
                self.floaters.add(WIDTH // 2, HEIGHT - 70, "FINISH AN EARLIER LEVEL FIRST", theme.TEXT, 14, 1.0, 20)
        if inp.key_pressed(pygame.K_BACKSPACE) and self.lv is not None:
            self.state = "play"

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        if self.state == "select":
            self.select_t += dt
            self._select_input(dt)
            return
        self._play_input(dt)
        self._hint_work()
        if self.hint_on and self.state == "play":
            self._hint_refresh()
        self.intro = min(1.0, self.intro + dt * 2.4)
        self.pm.update(dt)
        for i, m in enumerate(self.cm):
            m.update(dt)
            goal = self.crates[i] in self.lv.goals
            self.lit[i] = damp(self.lit[i], 1.0 if goal else 0.0, 12, dt)
            self.pop[i] = damp(self.pop[i], 0.0, 7, dt)
        self.stuck = max(0.0, self.stuck - dt)
        t, d, s = self.bump
        self.bump = (max(0.0, t - dt), d, s)
        self.cheer = damp(self.cheer, 1.0 if self.state == "won" else 0.0, 8, dt)
        if self.state == "won":
            self.won_t += dt
            if not self.reduced_motion and random.random() < dt * 14:
                cx, cy = self._screen(*(v + 0.5 for v in self._tile(random.choice(list(self.lv.goals)))))
                self.particles.emit(cx, cy, 2, theme.AMBER, speed=(40, 120), angle=(240, 300), life=(0.5, 1.0),
                                    size=(2, 4), gravity=240, drag=1.0, kind="square", spin=(-300, 300),
                                    colors=theme.VIBRANT)
        self.step_phase += dt * 11 if self.pm.t < self.pm.dur else 0
        if self.input.last_device == "mouse":
            self._update_preview()
        elif self.path_preview:
            self.path_preview = []
            self._preview_key = None

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        if self.state == "select":
            self._draw_select(surf)
            self.draw_fx(surf)
            return
        self._draw_board(surf)
        self.draw_fx(surf)
        self._draw_hud(surf)
        self._draw_side(surf)

    def _draw_board(self, surf):
        ox, oy = self.shake.offset
        k = out_cubic(self.intro)
        ts = self.ts
        bw, bh = self.board_surf.get_size()
        plate = pygame.Rect(self.ox - 14 + ox, self.oy - 14 + oy, bw + 28, bh + 28)
        draw.shadow(surf, plate, 22, 24, (0, 10), int(130 * k))
        draw.round_rect(surf, plate, (*theme.BG_2, 215), theme.RADIUS_L + 4)
        if k < 1:
            img = self.board_surf.copy()
            img.set_alpha(int(255 * k))
            surf.blit(img, (self.ox + ox, self.oy + oy + int((1 - k) * 14)))
        else:
            surf.blit(self.board_surf, (self.ox + ox, self.oy + oy))
        # hover route and target
        if self.path_preview:
            for c in self.path_preview:
                x, y = self._screen(*(v + 0.5 for v in self._tile(c)))
                draw.circle(surf, (*theme.AMBER, 150), (x + ox, y + oy), max(2, ts * 0.07))
        # goal glow under the crates
        pulse = 0.5 + 0.5 * math.sin(self.time * 4)
        for i in range(len(self.crates)):
            if self.lit[i] > 0.02:
                m = self.cm[i]
                x, y = self._screen(m.x + 0.5, m.y + 0.5)
                draw.glow(surf, (x + ox, y + oy), int(ts * (0.95 + 0.12 * pulse)), theme.GREEN, 0.28 * self.lit[i])
        hint = self._hint_step()
        if hint:
            self._draw_hint_route(surf, hint, ox, oy)
        # crates and courier, sorted by row so overlaps stack naturally
        items = [("c", i, self.cm[i].y) for i in range(len(self.crates))]
        items.append(("p", 0, self.pm.y + 0.01))
        items.sort(key=lambda it: it[2])
        for kind, i, _ in items:
            if kind == "c":
                self._draw_crate(surf, i, ox, oy)
            else:
                self._draw_player(surf, ox, oy)
        if hint:
            self._draw_hint_arrow(surf, hint, ox, oy)

    def _draw_crate(self, surf, i, ox, oy):
        ts = self.ts
        m = self.cm[i]
        x, y = self._screen(m.x, m.y)
        lit = self.lit[i] > 0.5
        img = art.crate(ts, lit)
        pop = self.pop[i]
        if self.state == "won":
            pop = max(pop, 0.45 * (0.5 + 0.5 * math.sin(self.won_t * 9 - i)))
        if pop > 0.02:
            s = 1.0 + 0.16 * pop
            w = int(ts * s)
            img = pygame.transform.smoothscale(img, (w, w))
            x -= (w - ts) / 2
            y -= (w - ts) / 2
        surf.blit(img, (x + ox, y + oy))

    def _draw_player(self, surf, ox, oy):
        ts = self.ts
        m = self.pm
        x, y = self._screen(m.x, m.y)
        moving = m.t < m.dur
        frame = int(self.step_phase) % 4 if moving else 0
        bump_t, bump_d, bump_s = self.bump
        if bump_t > 0 and not self.reduced_motion:
            dx, dy = DIRS[bump_d]
            amt = math.sin(bump_t / 0.16 * math.pi) * ts * 0.1 * bump_s
            x += dx * amt
            y += dy * amt
        img = art.robot(ts, self.facing, frame)
        sq = 0.0
        if moving:
            sq = math.sin(m.progress * math.pi) * 0.06
        hop = 0.0
        if self.cheer > 0.05:
            hop = abs(math.sin(self.won_t * 8)) * ts * 0.22 * self.cheer
        elif not moving:
            hop = math.sin(self.time * 3) * ts * 0.012
        if sq > 0.005:
            w, h = int(ts * (1 - sq * 0.5)), int(ts * (1 + sq))
            img = pygame.transform.smoothscale(img, (w, h))
            x += (ts - w) / 2
            y += ts - h
        surf.blit(img, (x + ox, y + oy - hop))
        if self.state == "won":
            art.cheer_arms(surf, x + ox + ts / 2, y + oy - hop, ts, self.won_t)

    def _draw_hint_route(self, surf, hint, ox, oy):
        crate, d, stand = hint
        lv = self.lv
        seen = flood(lv, self.crates, self.player)
        if stand in seen:
            pts = path_cells(seen, stand)
            for c in pts[1:]:
                x, y = self._screen(*(v + 0.5 for v in self._tile(c)))
                draw.circle(surf, (*theme.CYAN, 170), (x + ox, y + oy), max(2, self.ts * 0.07))

    def _draw_hint_arrow(self, surf, hint, ox, oy):
        crate, d, _ = hint
        tx, ty = self._tile(crate)
        x, y = self._screen(tx, ty)
        pulse = 0.5 + 0.5 * math.sin(self.time * 6)
        r = pygame.Rect(x + ox, y + oy, self.ts, self.ts)
        draw.outline_rect(surf, r.inflate(4, 4), (*theme.CYAN, int(150 + 100 * pulse)), 8, 3)
        # a bold arrow lying on the crate shows which way to push
        dx, dy = DIRS[d]
        c = r.center
        n = self.ts * (0.26 + 0.03 * pulse)
        tip = (c[0] + dx * n, c[1] + dy * n)
        base = (c[0] - dx * n * 0.7, c[1] - dy * n * 0.7)
        px, py = -dy, dx
        pts = [tip, (base[0] + px * n * 0.8, base[1] + py * n * 0.8), (base[0] - px * n * 0.8, base[1] - py * n * 0.8)]
        draw.polygon(surf, theme.CYAN, pts, 2, (10, 30, 50))

    # ------------------------------------------------------------------ HUD
    def _chip(self, surf, center, label, value, w=140, color=theme.TEXT):
        rect = pygame.Rect(0, 0, w, 58)
        rect.center = center
        hud.stat(surf, rect, label, value, color, size=20)

    def _draw_hud(self, surf):
        e = LEVELS[self.idx]
        ch = CHAPTERS[e["chapter"]][0]
        draw_vtext(surf, f"{e['chapter'] + 1}-{self.idx % PER_CHAPTER + 1}  {e['name']}", (40, 32), 22, theme.TEXT,
                   weight=1.2)
        draw_text(surf, ch, (40, 70), 14, theme.TEXT_DIM)
        # over par is a state worth a colour; the par tile beside it keeps the number readable
        over_par = self.moves > e["par"]
        self._chip(surf, (WIDTH // 2 - 156, 52), "Moves", self.moves, color=theme.AMBER if over_par else theme.TEXT)
        self._chip(surf, (WIDTH // 2, 52), "Pushes", self.pushes)
        self._chip(surf, (WIDTH // 2 + 156, 52), "Par", e["par"])
        # stars for this level and the running total
        best = int(self.done.get(str(self.idx), {}).get("stars", 0))
        tile = pygame.Rect(0, 23, 150, 58)
        tile.right = WIDTH - 40
        hud.tile(surf, tile)
        draw_vtext(surf, "BEST HERE", (tile.centerx, tile.y + 18), 10, theme.TEXT_FAINT, anchor="center", weight=1.05)
        for k in range(3):
            art.star(surf, (tile.centerx - 30 + k * 30, tile.y + 40), 10, k < best)
        draw_text(surf, f"Total {self.total_stars()} / {len(LEVELS) * 3}", (tile.right, 96), 13, theme.TEXT_DIM,
                  anchor="midright")

    def _draw_side(self, surf):
        for name, b in self.btns.items():
            b.draw(surf, active=(name == "hint" and self.hint_on and self.state == "play"))
        # hint status under the buttons
        y = 432
        if self.hint_on and self.state == "play":
            if self.hint_msg:
                draw_paragraph(surf, self.hint_msg, (44, y, 216, 40), 13, theme.RED, 1.3)
            elif self._hint_step() is None:
                n = int(self.time * 4) % 4
                draw_text(surf, "Thinking" + "." * n, (46, y + 4), 14, theme.TEXT_DIM)
            else:
                draw_text(surf, "Hint on: follow the arrow", (46, y + 4), 14, theme.TEXT_DIM)
        if self.input.last_device in ("keyboard", "gamepad"):
            hud.keycaps(surf, [("U", "Undo"), ("R", "Restart")], (40, HEIGHT - 30))
        # crate progress on the right
        rx = 1130
        box = pygame.Rect(0, 0, 200, 104)
        box.midtop = (rx, 138)
        hud.tile(surf, box)
        total = len(self.crates)
        placed = sum(1 for c in self.crates if c in self.lv.goals)
        draw_vtext(surf, "DELIVERED", (box.centerx, box.y + 18), 10, theme.TEXT_FAINT, anchor="center", weight=1.05)
        draw_vtext(surf, f"{placed} / {total}", (box.centerx, box.y + 44), 22, theme.TEXT, anchor="center", weight=1.15)
        sz = min(24, (box.w - 32) // max(1, total) - 4)
        x0 = box.centerx - (total * (sz + 4) - 4) / 2
        for i in range(total):
            r = pygame.Rect(x0 + i * (sz + 4), box.y + 68, sz, sz)
            on = i < placed
            draw.round_rect(surf, r, theme.GREEN if on else theme.SURFACE_3, 5)
            if on:
                icons.draw_icon(surf, "check", r.center, int(sz * 0.8), theme.TEXT_DARK, 3.0)
        e = LEVELS[self.idx]
        draw_vtext(surf, "STAR GOALS", (rx, 280), 10, theme.TEXT_FAINT, anchor="center", weight=1.05)
        par = e["par"]
        rows = [(3, f"Up to {par + max(3, int(par * 0.12))} moves"), (2, f"Up to {int(par * 1.6 + 10)} moves"),
                (1, "Any finish")]
        y = 298
        for n, text in rows:
            r = pygame.Rect(0, 0, 200, 38)
            r.midtop = (rx, y)
            hud.tile(surf, r)
            for k in range(3):
                art.star(surf, (r.x + 18 + k * 17, r.centery), 6.5, k < n)
            draw_text(surf, text, (r.x + 74, r.centery), 13, theme.TEXT_DIM, anchor="midleft")
            y += 46

    # ------------------------------------------------------------------ level select
    def _draw_select(self, surf):
        t = self.select_t
        k = out_cubic(clamp(t / 0.45))
        draw_vtext(surf, "Crate Courier", (WIDTH // 2, 54), 30, theme.TEXT, anchor="center", weight=1.2)
        stars_txt = f"{self.total_stars()} / {len(LEVELS) * 3}"
        icons.draw_icon(surf, "star", (WIDTH // 2 - 28, 96), 16, theme.AMBER)
        draw_vtext(surf, stars_txt, (WIDTH // 2 - 14, 96), 14, theme.TEXT_DIM, anchor="midleft", weight=1.15)
        cw, ch, gap = 96, 104, 10
        total_w = PER_CHAPTER * cw + (PER_CHAPTER - 1) * gap
        x0 = (WIDTH - total_w) // 2
        y = 134
        self.btn_cells = {}
        for c, (cname, ctag) in enumerate(CHAPTERS):
            done = sum(1 for j in range(c * PER_CHAPTER, (c + 1) * PER_CHAPTER) if self.is_done(j))
            hy = y + int((1 - k) * 18 * (c + 1))
            draw_vtext(surf, f"Chapter {c + 1}  \u00b7  {cname}", (x0, hy), 15, theme.TEXT, weight=1.15)
            draw_text(surf, f"{done} / {PER_CHAPTER} done  \u00b7  {ctag.capitalize()}", (x0 + total_w, hy + 9), 13,
                      theme.TEXT_DIM, anchor="midright")
            for j in range(PER_CHAPTER):
                i = c * PER_CHAPTER + j
                r = pygame.Rect(x0 + j * (cw + gap), hy + 28, cw, ch)
                self.btn_cells[i] = r
                self._draw_cell(surf, i, r, k)
            y += ch + 56
        if self.input.last_device != "mouse":
            hints = [("Arrows", "Move"), ("Enter", "Play"), ("Q E", "Chapter")]
            hud.keycaps(surf, hints, ((WIDTH - hud.keycaps_width(hints)) // 2, HEIGHT - 32))
        else:
            draw_text(surf, "Click a level to play", (WIDTH // 2, HEIGHT - 32), 14, theme.TEXT_FAINT, anchor="center")

    def _draw_cell(self, surf, i, r, k):
        open_ = self.is_open(i)
        sel = i == self.cursor
        lift = 5 if sel else 0
        rr = r.move(0, -lift)
        e = LEVELS[i]
        done = self.done.get(str(i))
        base = theme.mix(theme.SURFACE, theme.SURFACE_2, 1.0 if sel else 0.0)
        draw.shadow(surf, rr, 12, 10, (0, 6), 90 if sel else 50)
        draw.round_rect(surf, rr, (*base, 240), theme.RADIUS_M)
        if sel:
            draw.outline_rect(surf, rr.inflate(4, 4), theme.FOCUS, theme.RADIUS_M + 2, 2)
        prev = art.preview(self.level_obj(i), rr.w - 16, rr.h - 62, f"{i}")
        if open_:
            surf.blit(prev, prev.get_rect(center=(rr.centerx, rr.y + 12 + (rr.h - 62) // 2)))
        else:
            dim = prev.copy()
            dim.fill((70, 70, 90, 255), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(dim, dim.get_rect(center=(rr.centerx, rr.y + 12 + (rr.h - 62) // 2)))
            icons.draw_icon(surf, "lock", (rr.centerx, rr.y + 12 + (rr.h - 62) // 2), 26, theme.TEXT_DIM)
        draw_vtext(surf, f"{i % PER_CHAPTER + 1}", (rr.x + 10, rr.y + 10), 13, theme.TEXT if open_ else theme.TEXT_FAINT,
                   weight=1.15)
        stars = int(done.get("stars", 0)) if done else 0
        for s in range(3):
            art.star(surf, (rr.centerx - 24 + s * 24, rr.bottom - 26), 8.5, s < stars)
        if sel:
            draw_vtext(surf, e["name"], (WIDTH // 2, HEIGHT - 96), 20, theme.TEXT, anchor="center", weight=1.2)
            n_crates = len(self.level_obj(i).crates)
            if done:
                info = f"Best {done['moves']} moves  \u00b7  Par {e['par']}"
            else:
                info = f"Par {e['par']} moves  \u00b7  {n_crates} {'crate' if n_crates == 1 else 'crates'}"
            draw_text(surf, info if open_ else "Locked", (WIDTH // 2, HEIGHT - 68), 14, theme.TEXT_DIM, anchor="center")

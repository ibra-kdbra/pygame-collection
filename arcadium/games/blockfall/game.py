"""Blockfall gameplay: falling-block puzzle with hold, ghost, kicks and lock delay."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT
from ...core.tween import clamp, damp, out_cubic
from ...gfx import draw, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_text, draw_vtext
from ...ui import hud
from ..base import GameScene
from . import logic as L
from .sprites import PALETTE, gem, gem_index

C = 30                       # board cell size in px
BX, BY = 490, 60             # board top-left (visible area)
BW, BH = L.COLS * C, L.VISIBLE * C
BOARD = pygame.Rect(BX, BY, BW, BH)

DAS = 0.16                   # delay before auto-shift starts
ARR = 0.026                  # seconds between auto-shift steps
SOFT_FACTOR = 18.0           # soft drop is this many times faster than gravity
MAX_RESETS = 15              # lock-delay resets allowed per piece
CLEAR_TIME = 0.32
ULTRA_TIME = 120.0
MARATHON_GOAL = 150
STARS = 64

HOLD_RECT = pygame.Rect(250, 60, 220, 124)
STATS_RECT = pygame.Rect(250, 196, 220, 464)
NEXT_RECT = pygame.Rect(810, 60, 220, 484)
TIME_RECT = pygame.Rect(810, 556, 220, 104)
GOAL_RECT = pygame.Rect(1050, 60, 190, 104)

BUTTONS = {
    "left": pygame.Rect(40, 488, 91, 92),
    "right": pygame.Rect(139, 488, 91, 92),
    "down": pygame.Rect(40, 588, 190, 72),
    "ccw": pygame.Rect(1050, 396, 91, 92),
    "cw": pygame.Rect(1149, 396, 91, 92),
    "hard": pygame.Rect(1050, 498, 190, 80),
    "hold": pygame.Rect(1050, 588, 190, 72),
}
HELD_BUTTONS = ("left", "right", "down")


class Blockfall(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.view = None             # the engine's picture of the game, where there is an engine window
        self.ultra = mode == "Ultra"
        self.rng = random.Random(random.getrandbits(32))
        self.bag = L.Bag(self.rng)
        self.grid = L.new_grid()
        self.piece: L.Piece | None = None
        self.hold_kind: str | None = None
        self.can_hold = True
        self.started = False
        self.state = "play"          # play | clear | dead
        self.level = 1
        self.lines = 0
        self.pieces = 0
        self.combo = -1
        self.best_combo = 0
        self.quads = 0
        self.b2b = False
        self.run_time = 0.0
        self.time_left = ULTRA_TIME
        self._last_sec = int(ULTRA_TIME)

        # piece control state
        self.fall_acc = 0.0
        self.lock_t = 0.0
        self.resets = 0
        self.lowest_y = 0
        self.last_rot = False
        self.ghost_y = 0
        self.das_dir = 0
        self.das_t = 0.0
        self.arr_t = 0.0
        self.px_off = 0.0            # horizontal slide offset (px) that decays after a shift
        self.hold_pop = 0.0
        self.spawn_pop = 0.0

        # visual state
        self.clear_rows: list[int] = []
        self.clear_t = 0.0
        self.pending_tspin: str | None = None
        self.row_shift = [0] * L.ROWS
        self.row_anim = 1.0
        self.lock_flash: list[list] = []     # [col, row, age]
        self.trails: list[list] = []         # [x, y0, y1, color, age]
        self.frame_glow = 0.0
        self.banner: list | None = None      # [text, sub, color, age]
        self.dead_t = 0.0
        self.combo_pop = 0.0
        self.b2b_pop = 0.0
        self.level_pop = 0.0
        self.score_pop = 0.0

        # virtual (on-screen) buttons
        self.vpressed: set[str] = set()
        self.vheld: set[str] = set()
        self.hover: str | None = None
        self.holding: dict = {}              # finger (or "mouse") -> the button it holds down
        self.fingers: dict = {}              # where fingers are in the engine window, which has no bars at its sides

        self.audio.warm("rotate", "drop", "land", "clear", "match", "swap", "powerup", "lose", "tick")
        self._spawn()
        host = getattr(app, "engine", None)
        if host is None:
            self._prerender()
        else:
            from .view3d import FallView

            self.native = True
            self.particles.limit = 0         # the hall has splinters of its own
            self.view = FallView(host, self)

    # ------------------------------------------------------------------ the engine window
    toast_corner = True                      # trophies are told in the corner: what happens at the window is told below it

    @property
    def toast_low(self) -> float:
        """And how far over the lower edge."""
        return 40.0 if self.view is None else self.view.hud.notices()

    def draw_gpu(self, gfx) -> None:
        """The engine window: the hall with its window, and the HUD (``view3d``)."""
        self.view.draw(gfx)

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

    def handle(self, event) -> None:
        if self.view is not None and event.type in (pygame.FINGERDOWN, pygame.FINGERMOTION):
            w, h = self.view.ui_size
            self.fingers[event.finger_id] = (event.x * w, event.y * h)

    def _tell(self, kind: str, **kw) -> bool:
        """Let the engine window's hall react to a moment; False in the classic window, which shows its own."""
        if self.view is None:
            return False
        self.view.event(kind, **kw)
        return True

    # ------------------------------------------------------------------ prerender
    def _prerender(self) -> None:
        """What the classic window draws with."""
        self.backdrop = Backdrop(colors=(theme.VIOLET, theme.BLUE, theme.PINK), grid=False, blob_strength=0.2)
        self._stars = self._make_stars()
        self._board_base = self._make_board_base()
        for kind in L.KINDS:
            for size in (C, 24, 17):
                gem(kind, size)
            gem(kind, C, "ghost")
            gem(kind, C, "white")
            gem(kind, C, "gray")

    def _make_stars(self):
        rnd = random.Random(11)
        return [(rnd.uniform(4, BW - 4), rnd.uniform(4, BH - 4), rnd.uniform(0, math.tau), rnd.uniform(0.35, 1.0))
                for _ in range(STARS)]

    def _make_board_base(self) -> pygame.Surface:
        pad = 14
        s = pygame.Surface((BW + pad * 2, BH + pad * 2), pygame.SRCALPHA)
        inner = pygame.Rect(pad, pad, BW, BH)
        draw.round_rect(s, inner.inflate(10, 10), (*theme.BG, 240), theme.RADIUS_M)
        field = draw.vgradient((BW, BH), (14, 16, 38), (8, 10, 24)).copy()
        for x, y, _, b in self._stars:
            c = int(60 + 120 * b)
            pygame.draw.circle(field, (c, c, min(255, c + 30)), (x, y), 0.9 + b * 0.5)
        grid = pygame.Surface((BW, BH), pygame.SRCALPHA)
        for i in range(1, L.COLS):
            pygame.draw.line(grid, (120, 130, 200, 16), (i * C, 0), (i * C, BH))
        for j in range(1, L.VISIBLE):
            pygame.draw.line(grid, (120, 130, 200, 16), (0, j * C), (BW, j * C))
        field.blit(grid, (0, 0))
        s.blit(field, inner.topleft)
        return s

    # ------------------------------------------------------------------ helpers
    def _fall_interval(self) -> float:
        return L.fall_interval(self.level)

    def fall_time(self) -> float:
        """Seconds that the piece in hand takes for a row just now."""
        interval = self._fall_interval()
        return min(interval, max(0.02, interval / SOFT_FACTOR)) if self._held("down") else interval

    def _spawn(self, kind: str | None = None):
        kind = kind or self.bag.pop()
        p = L.Piece(kind)
        self.piece = p
        self.fall_acc = 0.0
        self.lock_t = 0.0
        self.resets = 0
        self.lowest_y = p.y
        self.last_rot = False
        self.px_off = 0.0
        self.spawn_pop = 1.0
        if L.collides(self.grid, p.kind, p.rot, p.x, p.y):
            self._die()
            return
        self._refresh_ghost()

    def _refresh_ghost(self):
        if self.piece:
            self.ghost_y = L.drop_y(self.grid, self.piece)

    def _grounded(self) -> bool:
        p = self.piece
        return L.collides(self.grid, p.kind, p.rot, p.x, p.y + 1)

    def _on_adjust(self):
        """After a successful shift/rotation: refresh the ghost and apply lock-delay reset."""
        self._refresh_ghost()
        if self._grounded() and self.resets < MAX_RESETS:
            self.resets += 1
            self.lock_t = 0.0

    # ------------------------------------------------------------------ input
    def _read_buttons(self):
        """Translate what the mouse and every finger press into virtual button presses."""
        inp = self.input
        self.vpressed.clear()
        self.fingers = {f: at for f, at in self.fingers.items() if f in inp.touches}
        touched = bool(inp.touches or inp.touches_started or inp.touches_ended)     # (the system plays the first finger as a mouse as well)
        if touched:
            down = {**inp.touches, **self.fingers}
            started = {f: down.get(f, at) for f, at in inp.touches_started.items()}
        else:
            down = {"mouse": inp.mouse_pos} if inp.mouse_down(1) else {}
            started = {"mouse": inp.mouse_pos} if inp.clicked(1) else {}
        self.hover = None if touched else self._button_at(inp.mouse_pos)
        for who, at in started.items():
            hit = self._button_at(at)
            if hit is None and self.view is None and HOLD_RECT.collidepoint(at):
                hit = "hold"
            if hit:
                self.vpressed.add(hit)
                if hit in HELD_BUTTONS:
                    self.holding[who] = hit
        self.holding = {who: name for who, name in self.holding.items() if who in down}
        self.vheld = set(self.holding.values())

    def _button_at(self, at) -> str | None:
        if self.view is not None:
            return self.view.hud.at(at)
        return next((n for n, r in BUTTONS.items() if r.collidepoint(at)), None)

    def _act(self, name: str) -> bool:
        """Pressed-this-frame for an action (keyboard, pad or on-screen button)."""
        inp = self.input
        if name in self.vpressed:
            return True
        if name == "left":
            return inp.pressed("left")
        if name == "right":
            return inp.pressed("right")
        if name == "cw":
            return inp.pressed("up") or inp.key_pressed(pygame.K_x) or inp.key_pressed(pygame.K_k) or 1 in inp.pressed_pad
        if name == "ccw":
            return inp.key_pressed(pygame.K_z) or inp.key_pressed(pygame.K_j) or 3 in inp.pressed_pad
        if name == "hard":
            return inp.key_pressed(pygame.K_SPACE) or 0 in inp.pressed_pad
        if name == "hold":
            return (inp.key_pressed(pygame.K_c) or inp.key_pressed(pygame.K_l) or inp.key_pressed(pygame.K_LSHIFT)
                    or inp.key_pressed(pygame.K_RSHIFT) or 2 in inp.pressed_pad or 10 in inp.pressed_pad)
        return False

    def _held(self, name: str) -> bool:
        return name in self.vheld or self.input.held(name)

    # ------------------------------------------------------------------ actions
    def _shift(self, dx: int) -> bool:
        p = self.piece
        if L.try_move(self.grid, p, dx, 0):
            self.last_rot = False
            self.px_off = clamp(self.px_off - dx * C * 0.55, -C, C)
            self._on_adjust()
            self.audio.play("tick", 0.55, pitch=1.0 + 0.03 * (p.x % 5), cooldown=0.02)
            return True
        self.px_off = clamp(self.px_off + dx * 4, -C, C)   # tiny nudge: the wall pushed back
        return False

    def _rotate(self, direction: int):
        p = self.piece
        if p.kind == "O":
            self.audio.play("tick", 0.4, pitch=0.8, cooldown=0.05)
            return
        x, y = p.x, p.y
        kick = L.try_rotate(self.grid, p, direction)
        if kick is None:
            self.audio.play("error", 0.25, pitch=1.4, cooldown=0.08)
            return
        self.last_rot = True
        self._tell("turn", way=direction, dx=p.x - x, dy=p.y - y)
        self._on_adjust()
        self.audio.play("rotate", 0.8, pitch=1.0 + (0.08 if direction > 0 else -0.06))
        if kick and p.kind == "T":
            self.audio.play("swap", 0.3, pitch=1.4)

    def _hold(self):
        if not self.can_hold:
            self.audio.play("error", 0.35, cooldown=0.1)
            return
        p = self.piece
        old = self.hold_kind
        self.hold_kind = p.kind
        self.can_hold = False
        self.hold_pop = 1.0
        self.audio.play("swap", 0.7)
        cx, cy = BX + (p.x + 2) * C, BY + (p.y - L.HIDDEN + 1) * C
        self.particles.burst(cx, max(BY, cy), PALETTE[p.kind], 10, 0.5)
        if old is None:
            self._tell("next")
        self._spawn(old)
        self.can_hold = False

    def _hard_drop(self):
        p = self.piece
        dist = self.ghost_y - p.y
        top_px = BY + (p.y - L.HIDDEN) * C
        if not self._tell("drop", stone=p.kind, cells=p.cells(y=self.ghost_y), rows=dist):
            for cx in {c for c, _ in p.cells()}:
                self.trails.append([BX + cx * C, top_px, BY + (self.ghost_y - L.HIDDEN) * C, PALETTE[p.kind], 0.0])
        p.y = self.ghost_y
        self.score += 2 * dist
        if dist > 0:
            self.score_pop = 0.6
        self.shake.add(0.1 + min(0.2, dist * 0.012))
        self.audio.play("drop", 0.9)
        cells = set(p.cells())
        for gx, gy in cells:
            if (gx, gy + 1) not in cells and gy >= L.HIDDEN:
                sx, sy = BX + gx * C + C / 2, BY + (gy - L.HIDDEN + 1) * C
                self.particles.sparks(sx, sy, PALETTE[p.kind], 3, 270, 70, 0.7)
        self._lock()

    def _lock(self):
        p = self.piece
        tspin = L.tspin_kind(self.grid, p, self.last_rot)
        above = L.lock_piece(self.grid, p)
        for gx, gy in p.cells():
            self.lock_flash.append([gx, gy, 0.0])
        self.piece = None
        self.can_hold = True
        self.pieces += 1
        rows = L.full_rows(self.grid)
        self.audio.play("land", 0.7, pitch=1.1, cooldown=0.03)
        if above and not rows:
            self._die()
            return
        if rows:
            self._start_clear(rows, tspin)
            return
        self.combo = -1
        if tspin:
            pts, label, _ = L.clear_score(0, tspin, self.b2b, 0, self.level)
            self._award(pts, label, theme.VIOLET)
            self.audio.play("match", 0.8, pitch=0.9)
        self._tell("next")
        self._spawn()

    def _award(self, pts: int, label: str, color, sub: str = "", b2b: bool = False, combo: int = 0):
        self.score += pts
        self.score_pop = 1.0
        if label:
            self._tell("award", label=label, points=pts, b2b=b2b, combo=combo)
            self.banner = [label, sub or (f"+{pts:,}" if pts else ""), color, 0.0]

    def _start_clear(self, rows: list[int], tspin: str | None):
        n = len(rows)
        self.state = "clear"
        self.clear_rows = rows
        self.clear_t = 0.0
        self.pending_tspin = tspin
        self.combo += 1
        self.best_combo = max(self.best_combo, self.combo)
        pts, label, difficult = L.clear_score(n, tspin, self.b2b, self.combo, self.level)
        had_b2b = self.b2b and difficult
        self.b2b = difficult
        self.lines += n
        self.unlock("first_line")
        if n == 4:
            self.quads += 1
            self.unlock("quad")
        if tspin == "full":
            self.unlock("t_spin")
        colors = {1: theme.CYAN, 2: theme.GREEN, 3: theme.AMBER, 4: theme.PINK}
        col = theme.VIOLET if tspin else colors[n]
        sub = f"+{pts:,}"
        if had_b2b:
            sub = "Back-to-back  " + sub
            self.b2b_pop = 1.0
        self._award(pts, label, col, sub, had_b2b, self.combo)
        self._tell("clear", rows={y: [L.KINDS[v - 1] for v in self.grid[y]] for y in rows}, spin=bool(tspin))
        if self.combo >= 1:
            self.combo_pop = 1.0
            self.floaters.add(BX + BW / 2, BY + BH * 0.62, f"Combo x{self.combo}", theme.AMBER, 18, 1.0, 40)
        # feedback scaled by size of the clear
        self.shake.add((0.12, 0.2, 0.32, 0.55)[n - 1])
        self.flash.trigger(col, 0.04 + 0.03 * n)
        self.frame_glow = 1.0
        if n == 4 or tspin:
            self.hitstop(0.07)
        self.audio.play("clear", 0.9, pitch=1.0 + 0.1 * (n - 1))
        if n >= 3 or tspin:
            self.audio.play("powerup", 0.6, pitch=1.0 + 0.05 * n)
        if self.combo >= 1:
            self.audio.play("match", 0.7, pitch=1.0 + 0.07 * min(self.combo, 10))
        # burst of squares from every cleared cell
        for y in rows:
            for x in range(L.COLS):
                color = PALETTE[L.KINDS[self.grid[y][x] - 1]]
                sx, sy = BX + x * C + C / 2, BY + (y - L.HIDDEN) * C + C / 2
                self.particles.emit(sx, sy, 1, color, speed=(60, 260), life=(0.4, 0.9), size=(2.5, 4.5), gravity=520,
                                    drag=1.2, kind="square", glow=n >= 3, spin=(-400, 400))
        # level up is announced right away; gravity changes at the next piece
        new_level = 1 + self.lines // 10
        if new_level > self.level:
            self.level = new_level
            self.level_pop = 1.0
            self.floaters.add(BX + BW / 2, BY + 90, f"Level {self.level}", theme.TEXT, 24, 1.4, 30)
            self.audio.play("powerup", 0.8)
            self.flash.trigger(theme.WHITE, 0.1)

    def _finish_clear(self):
        self.row_shift = L.remove_rows(self.grid, self.clear_rows)
        self.row_anim = 0.0
        self.clear_rows = []
        self.state = "play"
        if not any(any(r) for r in self.grid):
            self.unlock("all_clear")
            bonus = 1500 * self.level
            self._award(bonus, "All clear", theme.AMBER)
            self.flash.trigger(theme.AMBER, 0.25)
            self.audio.play("win", 0.8)
            self.particles.burst(BX + BW / 2, BY + BH * 0.6, theme.AMBER, 24, 1.4)
        if not self.ultra and self.lines >= MARATHON_GOAL:
            self.unlock("marathon_done")
            self._finish(True, "Marathon complete")
            return
        self._tell("next")
        self._spawn()

    def _finish(self, won: bool, title: str):
        self.state = "dead" if not won else self.state
        self.audio.play("win" if won else "lose")
        self.game_over(won=won, title=title, stats=self._stats(), delay=1.2 if won else 1.5)

    def _stats(self):
        mins, secs = divmod(int(self.run_time), 60)
        rows = [("Lines", self.lines), ("Level", self.level), ("Best combo", self.best_combo)]
        rows.append(("Quads", self.quads) if self.ultra else ("Time", f"{mins}:{secs:02d}"))
        return rows

    def _die(self):
        if self.over:
            return
        self.state = "dead"
        self.dead_t = 0.0
        self.piece = None
        self.shake.add(0.7)
        self.flash.trigger(theme.RED, 0.3)
        self.audio.play("boom", 0.8)
        self.audio.play("lose", 0.8)
        self.particles.burst(BX + BW / 2, BY + 40, theme.RED, 20, 1.2)
        self.game_over(title="Stacked out", stats=self._stats(), delay=1.6)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.view is not None and not self.view.loaded:
            return                    # the hall is still being built: nothing begins before you can see it
        self._tick_visuals(dt)
        if self.over:
            if self.state == "dead":
                self.dead_t += dt
            return
        if self.frozen:
            return
        self._read_buttons()
        inp = self.input
        if "pause" in self.vpressed:
            self.app.auto_pause()
            return
        if not self.started:
            if inp.any_pressed() or self.vpressed or inp.touches_started:
                self.started = True   # the key that starts the run is not also a move (Space would hard drop)
            return
        self.run_time += dt
        if self.ultra:
            self.time_left -= dt
            sec = int(math.ceil(self.time_left))
            if sec != self._last_sec and 0 < sec <= 5:
                self.audio.play("blip", 0.4, pitch=0.8 + (5 - sec) * 0.08)
            self._last_sec = sec
            if self.time_left <= 0:
                self.time_left = 0.0
                self._finish(True, "Time Up")
                return
        if self.state == "clear":
            self.clear_t += dt
            if self.clear_t >= CLEAR_TIME:
                self._finish_clear()
            return
        if self.piece is None:
            return
        self._control(dt)

    def _control(self, dt: float):
        left_p, right_p = self._act("left"), self._act("right")
        left_h, right_h = self._held("left"), self._held("right")
        if self._act("hold"):
            self._hold()
            if self.piece is None:      # the held piece could not spawn: the run just ended
                return
        # horizontal movement with DAS / ARR; the most recent press wins
        if left_p:
            self.das_dir, self.das_t, self.arr_t = -1, 0.0, 0.0
            self._shift(-1)
        elif right_p:
            self.das_dir, self.das_t, self.arr_t = 1, 0.0, 0.0
            self._shift(1)
        if self.das_dir == -1 and not left_h:
            self.das_dir = 1 if right_h else 0
            self.das_t = self.arr_t = 0.0
        elif self.das_dir == 1 and not right_h:
            self.das_dir = -1 if left_h else 0
            self.das_t = self.arr_t = 0.0
        if self.das_dir and self.piece:
            self.das_t += dt
            if self.das_t >= DAS:
                self.arr_t += dt
                while self.arr_t >= ARR and self.piece:
                    self.arr_t -= ARR
                    if not self._shift(self.das_dir):
                        self.arr_t = 0.0
                        break
        if self.piece is None:
            return
        if self._act("cw"):
            self._rotate(1)
        elif self._act("ccw"):
            self._rotate(-1)
        if self._act("hard"):
            self._hard_drop()
            return
        self._gravity(dt)

    def _gravity(self, dt: float):
        p = self.piece
        soft = self._held("down")
        interval = self.fall_time()
        if self._grounded():
            self.fall_acc = 0.0
            self.lock_t += dt
            if self.lock_t >= L.lock_delay(self.level):
                self._lock()
            return
        self.fall_acc += dt
        steps = 0
        while self.fall_acc >= interval and steps < L.ROWS:
            if not L.try_move(self.grid, p, 0, 1):
                break
            self.fall_acc -= interval
            steps += 1
            self.last_rot = False
            if soft:
                self.score += 1
            if p.y > self.lowest_y:
                self.lowest_y = p.y
                self.resets = 0
        if steps and soft:
            self.audio.play("tick", 0.3, pitch=0.7, cooldown=0.05)
        if self._grounded():
            self.fall_acc = 0.0
            self.lock_t = 0.0
            self.audio.play("land", 0.25, pitch=1.4, cooldown=0.05)

    def _tick_visuals(self, dt: float):
        if self.view is None:
            self.backdrop.update(dt)
        self.px_off = damp(self.px_off, 0.0, 28, dt)
        self.frame_glow = damp(self.frame_glow, 0.0, 3.5, dt)
        self.hold_pop = max(0.0, self.hold_pop - dt * 5)
        self.spawn_pop = max(0.0, self.spawn_pop - dt * 8)
        self.combo_pop = max(0.0, self.combo_pop - dt * 2.2)
        self.b2b_pop = max(0.0, self.b2b_pop - dt * 2.2)
        self.level_pop = max(0.0, self.level_pop - dt * 1.6)
        self.score_pop = max(0.0, self.score_pop - dt * 3.0)
        if self.row_anim < 1.0:
            self.row_anim = min(1.0, self.row_anim + dt / 0.2)
        for f in self.lock_flash:
            f[2] += dt
        self.lock_flash = [f for f in self.lock_flash if f[2] < 0.22]
        for t in self.trails:
            t[4] += dt
        self.trails = [t for t in self.trails if t[4] < 0.22]
        if self.banner:
            self.banner[3] += dt
            if self.banner[3] > 1.5:
                self.banner = None

    # ------------------------------------------------------------------ drawing: board
    @staticmethod
    def _shrunk(kind: str, step: int) -> pygame.Surface:
        """White gem scaled down in 8 cached steps: the pop-out at the end of a line clear."""
        def make():
            size = max(2, int(C * (1 - step / 8 * 0.92)))
            return pygame.transform.smoothscale(gem(kind, C, "white"), (size, size))

        return draw.cached(("bf_s", kind, step), make)

    @staticmethod
    def _white(kind: str, alpha: int) -> pygame.Surface:
        """White gem at a quantised alpha (cached, so flashes never allocate per frame)."""
        step = max(0, min(15, alpha // 16))

        def make():
            spr = gem(kind, C, "white").copy()
            spr.set_alpha(step * 17)
            return spr

        return draw.cached(("bf_w", kind, step), make)

    def _draw_board(self, surf, ox, oy):
        base = self._board_base
        surf.blit(base, (BX - 14 + ox, BY - 14 + oy))
        # the frame stays flat; a clear only brightens its edge a touch
        if self.frame_glow > 0.02:
            draw.outline_rect(surf, BOARD.move(ox, oy).inflate(8, 8), (*theme.WHITE, int(40 * self.frame_glow)),
                              theme.RADIUS_M, 2)
        # twinkling stars in the empty field
        t = self.time
        for x, y, ph, b in self._stars[::3]:
            k = 0.5 + 0.5 * math.sin(t * (0.8 + b) + ph)
            c = int(30 + 90 * k * b)
            surf.fill((c, c, min(255, c + 30)), (BX + x + ox, BY + y + oy, 1, 1), special_flags=pygame.BLEND_ADD)

        clip = surf.get_clip()
        surf.set_clip(BOARD.move(ox, oy))
        dead_rows = int(self.dead_t / 0.035) if self.state == "dead" else 0
        grid = self.grid
        sprites = []
        for r in range(L.HIDDEN, L.ROWS):
            row = grid[r]
            clearing = r in self.clear_rows
            off = 0.0
            if self.row_anim < 1.0 and self.row_shift[r]:
                off = -self.row_shift[r] * C * (1 - self.row_anim * self.row_anim)
            y = BY + (r - L.HIDDEN) * C + off + oy
            gray = self.state == "dead" and (L.ROWS - 1 - r) < dead_rows
            for c in range(L.COLS):
                v = row[c]
                if v:
                    variant = "gray" if gray else ""
                    if clearing:
                        # blink white, then fade out
                        k = self.clear_t / CLEAR_TIME
                        if k < 0.55:
                            sprites.append((gem_index(v, C, "white"), (BX + c * C + ox, y)))
                        else:
                            spr = self._shrunk(L.KINDS[v - 1], int((k - 0.55) / 0.45 * 7.99))
                            sprites.append((spr, (BX + c * C + ox + (C - spr.get_width()) / 2,
                                                  y + (C - spr.get_height()) / 2)))
                    else:
                        sprites.append((gem_index(v, C, variant), (BX + c * C + ox, y)))
        if sprites:
            surf.fblits(sprites)
        # row flash bars
        for r in self.clear_rows:
            k = self.clear_t / CLEAR_TIME
            v = int(150 * math.sin(clamp(k) * math.pi))
            if v > 0:
                surf.fill((v, v, v), (BX + ox, BY + (r - L.HIDDEN) * C + oy, BW, C), special_flags=pygame.BLEND_ADD)
        # lock flashes
        for gx, gy, age in self.lock_flash:
            if gy >= L.HIDDEN and self.grid[gy][gx]:
                kind = L.KINDS[self.grid[gy][gx] - 1]
                surf.blit(self._white(kind, int(200 * (1 - age / 0.22))), (BX + gx * C + ox, BY + (gy - L.HIDDEN) * C + oy))
        # hard-drop beams
        for x, y0, y1, color, age in self.trails:
            h = int(max(2, y1 - y0))
            k = 1 - age / 0.22
            if h > 4:
                beam = draw.vgradient((C - 6, h), (*color, 0), (*color, 90))
                beam.set_alpha(int(255 * k))
                surf.blit(beam, (x + 3 + ox, y0 + oy))
        # ghost + active piece
        p = self.piece
        if p and self.state == "play":
            if self.ghost_y != p.y:
                for gx, gy in p.cells(y=self.ghost_y):
                    if gy >= L.HIDDEN:
                        surf.blit(gem(p.kind, C, "ghost"), (BX + gx * C + ox, BY + (gy - L.HIDDEN) * C + oy))
            interval = self._fall_interval()
            frac = 0.0 if self._grounded() else clamp(self.fall_acc / interval) * 0.9
            if self._held("down"):
                frac = 0.0
            slide = self.px_off
            spr = gem(p.kind, C)
            pop = self.spawn_pop
            warn = 0.0
            if self._grounded():
                warn = clamp(self.lock_t / L.lock_delay(self.level))
            for gx, gy in p.cells():
                if gy < L.HIDDEN - 1:
                    continue
                px = BX + gx * C + slide + ox
                py = BY + (gy - L.HIDDEN + frac) * C + oy
                if pop > 0.02:
                    s2 = spr if pop < 0.05 else pygame.transform.smoothscale(spr, (int(C * (1 + 0.18 * pop)),) * 2)
                    surf.blit(s2, (px - (s2.get_width() - C) / 2, py - (s2.get_height() - C) / 2))
                else:
                    surf.blit(spr, (px, py))
                if warn > 0.4:
                    k = (warn - 0.4) / 0.6 * (0.6 + 0.4 * math.sin(self.time * 30))
                    surf.blit(self._white(p.kind, int(150 * k)), (px, py))
        surf.set_clip(clip)
        # a hint on the top edge when pieces peek above the field
        if p and self.state == "play" and any(gy < L.HIDDEN for _, gy in p.cells()):
            draw.glow(surf, (BX + (p.x + 2) * C + ox, BY + oy), 32, PALETTE[p.kind], 0.35)

    def _draw_banner(self, surf):
        if not self.banner:
            return
        text, sub, _color, age = self.banner
        a = clamp(1 - (age - 1.1) / 0.4)
        y = BY + 150 - 14 * out_cubic(clamp(age / 0.6))
        hud.banner(surf, text, (BX + BW / 2, y), 24, sub=sub, color=theme.TEXT, alpha=int(255 * a))

    # ------------------------------------------------------------------ drawing: panels
    def _panel(self, surf, rect, label=None):
        hud.tile(surf, rect)
        if label:
            draw_vtext(surf, label, (rect.x + 18, rect.y + 22), 10, theme.TEXT_FAINT, anchor="midleft", weight=1.05)

    def _preview(self, surf, kind, center, cell, variant="", alpha=255):
        cells = L.ROTATIONS[kind][0]
        xs = [c[0] for c in cells]
        ys = [c[1] for c in cells]
        w = (max(xs) - min(xs) + 1) * cell
        h = (max(ys) - min(ys) + 1) * cell
        x0 = center[0] - w / 2 - min(xs) * cell
        y0 = center[1] - h / 2 - min(ys) * cell
        spr = gem(kind, cell, variant)
        if alpha < 255:
            spr = spr.copy()
            spr.set_alpha(alpha)
        surf.fblits([(spr, (x0 + cx * cell, y0 + cy * cell)) for cx, cy in cells])

    def _draw_hold(self, surf):
        self._panel(surf, HOLD_RECT, "HOLD")
        if self.hold_kind:
            pop = 1 + 0.25 * self.hold_pop
            cell = int(24 * pop)
            self._preview(surf, self.hold_kind, (HOLD_RECT.centerx, HOLD_RECT.y + 74), cell,
                          "" if self.can_hold else "gray")
        else:
            draw_vtext(surf, "Empty", (HOLD_RECT.centerx, HOLD_RECT.y + 74), 12, theme.TEXT_FAINT, anchor="center", weight=1.05)

    def _draw_next(self, surf):
        r = NEXT_RECT
        self._panel(surf, r, "NEXT")
        queue = self.bag.peek(5)
        self._preview(surf, queue[0], (r.centerx, r.y + 88), 24)
        y = r.y + 184
        for kind in queue[1:]:
            self._preview(surf, kind, (r.centerx, y), 17, alpha=215)
            y += 74

    def _stat_row(self, surf, y, label, value, color=theme.TEXT):
        x0, x1 = STATS_RECT.x + 18, STATS_RECT.right - 18
        draw_vtext(surf, label, (x0, y), 10, theme.TEXT_FAINT, anchor="midleft", weight=1.05)
        draw_vtext(surf, value, (x1, y), 20, color, anchor="midright", weight=1.15)

    def _draw_stats(self, surf):
        r = STATS_RECT
        self._panel(surf, r)
        cx = r.centerx
        draw_vtext(surf, "SCORE", (cx, r.y + 26), 10, theme.TEXT_FAINT, anchor="center", weight=1.05)
        size = int(30 + 6 * self.score_pop)
        draw_vtext(surf, f"{self.score:,}", (cx, r.y + 66), size, theme.TEXT, anchor="center", weight=1.2)
        best = self.best
        draw_vtext(surf, f"Best  {self.info.fmt(best) if best is not None else '-'}", (cx, r.y + 104), 12,
                   theme.TEXT_DIM, anchor="center", weight=1.05)
        pygame.draw.line(surf, theme.LINE, (r.x + 18, r.y + 126), (r.right - 18, r.y + 126))
        lvl_col = theme.mix(theme.TEXT, theme.AMBER, self.level_pop)
        self._stat_row(surf, r.y + 158, "LEVEL", str(self.level), lvl_col)
        # progress to the next level
        hud.bar(surf, pygame.Rect(r.x + 18, r.y + 178, r.w - 36, 5), (self.lines % 10) / 10)
        self._stat_row(surf, r.y + 226, "LINES", str(self.lines))
        self._stat_row(surf, r.y + 266, "PIECES", str(self.pieces))
        # combo / back-to-back chips
        self._chip(surf, pygame.Rect(r.x + 18, r.y + 318, r.w - 36, 48), "COMBO",
                   f"x{self.combo}" if self.combo >= 1 else "-", self.combo >= 1, self.combo_pop)
        self._chip(surf, pygame.Rect(r.x + 18, r.y + 378, r.w - 36, 48), "BACK-TO-BACK",
                   "x1.5" if self.b2b else "-", self.b2b, self.b2b_pop)

    def _draw_time(self, surf):
        if self.ultra:
            left = max(0.0, self.time_left)
            col = theme.TEXT
            if left <= 10:
                col = theme.mix(theme.TEXT, theme.RED, 0.5 + 0.5 * math.sin(self.time * 8))
            m, s = divmod(int(math.ceil(left)), 60)
            hud.stat(surf, TIME_RECT, "TIME LEFT", f"{m}:{s:02d}", col, 30)
        else:
            m, s = divmod(int(self.run_time), 60)
            hud.stat(surf, TIME_RECT, "TIME", f"{m}:{s:02d}", theme.TEXT, 30)

    def _chip(self, surf, rect, label, value, active, pop):
        """A quiet inset row; it brightens while the combo or bonus is live."""
        rect = rect.inflate(int(8 * pop), int(6 * pop))
        draw.round_rect(surf, rect, theme.SURFACE_3 if active else theme.SURFACE_2, theme.RADIUS_S + 2)
        draw_vtext(surf, label, (rect.x + 14, rect.centery), 10, theme.TEXT_DIM if active else theme.TEXT_FAINT,
                   anchor="midleft", weight=1.05)
        draw_vtext(surf, value, (rect.right - 14, rect.centery), 16, theme.TEXT if active else theme.TEXT_FAINT,
                   anchor="midright", weight=1.15)

    def _draw_left_right_titles(self, surf):
        draw_vtext(surf, "Blockfall", (135, 84), 24, theme.TEXT, anchor="center", weight=1.2)
        draw_vtext(surf, self.mode or "Marathon", (135, 120), 13, theme.TEXT_DIM, anchor="center", weight=1.1)
        goal = "2 minute score attack" if self.ultra else f"Clear {MARATHON_GOAL} lines"
        draw_text(surf, goal, (135, 148), 13, theme.TEXT_DIM, anchor="center")
        draw_text(surf, "Fill rows to clear them.", (135, 178), 13, theme.TEXT_FAINT, anchor="center")
        draw_text(surf, "Spin a T into a tight gap", (135, 198), 13, theme.TEXT_FAINT, anchor="center")
        draw_text(surf, "for big bonuses.", (135, 216), 13, theme.TEXT_FAINT, anchor="center")
        # top-right goal tile
        if self.ultra:
            hud.stat(surf, GOAL_RECT, "LINES", f"{self.lines}", size=28)
        else:
            r = hud.stat(surf, GOAL_RECT, "GOAL", f"{self.lines} / {MARATHON_GOAL}", size=24)
            hud.bar(surf, pygame.Rect(r.x + 20, r.bottom - 22, r.w - 40, 5), self.lines / MARATHON_GOAL)

    # ------------------------------------------------------------------ drawing: buttons
    def _draw_button_icon(self, surf, name, c, col, s):
        cx, cy = c
        if name in ("left", "right"):
            d = -1 if name == "left" else 1
            pts = [(cx + d * s * 0.55, cy), (cx - d * s * 0.4, cy - s * 0.6), (cx - d * s * 0.4, cy + s * 0.6)]
            draw.polygon(surf, col, pts)
        elif name == "down":
            for dy in (-s * 0.22, s * 0.28):
                pts = [(cx, cy + dy + s * 0.32), (cx - s * 0.6, cy + dy - s * 0.28), (cx + s * 0.6, cy + dy - s * 0.28)]
                draw.polyline(surf, col, pts[1:2] + pts[0:1] + pts[2:], 3)
        elif name in ("cw", "ccw"):
            d = 1 if name == "cw" else -1
            if d > 0:
                draw.arc(surf, col, c, s * 0.62, -2.6, 0.9, 3)
                tip = (cx + math.cos(0.9) * s * 0.62, cy + math.sin(0.9) * s * 0.62)
                draw.polygon(surf, col, [(tip[0] + s * 0.38, tip[1] - s * 0.1), (tip[0] - s * 0.36, tip[1] - s * 0.18),
                                         (tip[0] + s * 0.02, tip[1] + s * 0.4)])
            else:
                draw.arc(surf, col, c, s * 0.62, math.pi - 0.9, math.pi + 2.6, 3)
                tip = (cx + math.cos(math.pi - 0.9) * s * 0.62, cy + math.sin(math.pi - 0.9) * s * 0.62)
                draw.polygon(surf, col, [(tip[0] - s * 0.38, tip[1] - s * 0.1), (tip[0] + s * 0.36, tip[1] - s * 0.18),
                                         (tip[0] - s * 0.02, tip[1] + s * 0.4)])
        elif name == "hard":
            draw.line(surf, col, (cx, cy - s * 0.5), (cx, cy + s * 0.3), 4)
            draw.polygon(surf, col, [(cx, cy + s * 0.62), (cx - s * 0.5, cy + s * 0.1), (cx + s * 0.5, cy + s * 0.1)])
            pygame.draw.line(surf, col, (cx - s * 0.6, cy + s * 0.78), (cx + s * 0.6, cy + s * 0.78), 3)
        elif name == "hold":
            pygame.draw.rect(surf, col, (cx - s * 0.75, cy - s * 0.62, s * 1.5, s * 1.24), 3, border_radius=6)
            pygame.draw.rect(surf, col, (cx - s * 0.3, cy - s * 0.25, s * 0.6, s * 0.5), 0, border_radius=3)

    def _draw_buttons(self, surf):
        touch = self.input.last_device in ("mouse", "touch")
        labels = {"left": "Left", "right": "Right", "down": "Soft drop", "ccw": "Spin left", "cw": "Spin right",
                  "hard": "Hard drop", "hold": "Hold"}
        for name, rect in BUTTONS.items():
            down = name in self.vheld or name in self.vpressed
            hot = self.hover == name
            base = theme.SURFACE_3 if down else (theme.SURFACE_2 if hot else theme.SURFACE)
            alpha = 235 if touch or hot or down else 110
            wide = rect.w > 100
            r = rect.move(0, 3 if down else 0)
            draw.round_rect(surf, r, (*base, alpha), theme.RADIUS_M)
            if down:
                draw.outline_rect(surf, r, theme.FOCUS, theme.RADIUS_M, 2)
            col = theme.TEXT if (touch or hot or down) else theme.TEXT_DIM
            if wide:
                ic = (r.x + 46, r.centery)
                self._draw_button_icon(surf, name, ic, col, 14)
                draw_vtext(surf, labels[name], (r.x + 76, r.centery), 12, col, anchor="midleft", weight=1.1)
            else:
                self._draw_button_icon(surf, name, (r.centerx, r.centery - 8), col, 15)
                draw_vtext(surf, labels[name], (r.centerx, r.bottom - 14), 11, theme.TEXT_DIM, anchor="center", weight=1.05)

    # ------------------------------------------------------------------ draw
    def draw(self, surf):
        ox, oy = self.shake.offset
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        self._draw_left_right_titles(surf)
        self._draw_hold(surf)
        self._draw_stats(surf)
        self._draw_next(surf)
        self._draw_time(surf)
        self._draw_board(surf, ox, oy)
        self._draw_buttons(surf)
        self._draw_banner(surf)
        self.draw_fx(surf, (ox, oy))
        if not self.started:
            self.draw_prompt(surf, "Press any key or tap to start", HEIGHT - 28)

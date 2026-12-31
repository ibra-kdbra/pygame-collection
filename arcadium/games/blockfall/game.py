"""Blockfall gameplay: falling-block puzzle with hold, ghost, kicks and lock delay."""

from __future__ import annotations

import math
import random
from collections import deque
from statistics import median

import pygame

from ...config import HEIGHT
from ...core.tween import approach, clamp, damp, out_cubic
from ...gfx import draw, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_text, draw_vtext
from ...ui import hud
from ..base import GameScene
from . import logic as L
from . import sound, story
from .hands import Hands, Moves
from .sprites import PALETTE, gem, gem_index

C = 30                       # board cell size in px
BX, BY = 490, 60             # board top-left (visible area)
BW, BH = L.COLS * C, L.VISIBLE * C
BOARD = pygame.Rect(BX, BY, BW, BH)

DAS = 0.16                   # delay before auto-shift starts, for quick hands,
DAS_SLOW, DAS_NEW = 0.22, 0.20       # for slow ones, and for those that nobody knows yet
TAP_LONG = 0.28              # a direction held for longer than this was no tap,
TAPS, TAP_ROOM = (8, 24), 1.9        # and of these many it takes how long this player's last: the delay is so many times as long
ARR = 0.026                  # seconds between auto-shift steps
SOFT_FACTOR = 18.0           # soft drop is this many times faster than gravity
MAX_RESETS = 15              # lock-delay resets allowed per piece
LATE = 0.15                  # seconds after a piece has locked by itself in which a drop is not taken: it was meant for that one
CLEAR_TIME = 0.32
ULTRA_TIME = 120.0
MARATHON_GOAL = story.GOAL
STARS = 64
LAST = 10                    # Ultra's last seconds: every one of them is heard
LOOK_FOR = 12.0              # seconds that the engine window tells how a run went, before the results come,
SKIP_AFTER = 2.9             # unless something is pressed after this much of it; R starts again without them
HINTS = 18.0, 24.0, 6.5      # seconds until the first hint of a run, from one to the next, and for how long it can be read
TWICE = 2                    # in so many runs one is given, and then never again
TALL = 12, 19                # from so many rows on the window begins to groan, and with so many it can't take much more
FAR_DOWN = 9                 # a piece dropped from so many rows up is felt in the frame
RUMBLE = {                   # what each moment does to a gamepad: (low, high, ms), and how much it matters: a small thing never cuts a big one short
    "set": (0.0, 0.12, 30, 1), "stuck": (0.0, 0.16, 40, 1), "slip": (0.12, 0.30, 60, 2), "drop": (0.42, 0.26, 70, 2), "tick": (0.0, 0.24, 40, 2),
    "row1": (0.16, 0.30, 110, 3), "row2": (0.28, 0.40, 160, 3), "row3": (0.46, 0.52, 240, 4), "row4": (0.78, 0.70, 400, 5), "level": (0.12, 0.40, 160, 3), "best": (0.20, 0.46, 220, 4),
    "hour": (0.45, 0.22, 620, 6), "empty": (0.50, 0.70, 480, 6), "won": (0.60, 0.70, 640, 7), "lost": (0.90, 0.30, 640, 7)}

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
LEAST_STEP = 30.0            # a finger goes at least so far for a column, however small the window is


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
        self.twists = 0              # rows that an amethyst filled by being turned into its place
        self.holds = self.drops = self.backs = 0             # how often a piece was put aside, dropped, and turned the other way
        self.clears: list[story.Clear] = []                  # every time that rows let their light go
        self.b2b = False
        self.run_time = 0.0
        self.time_left = ULTRA_TIME
        self._last_sec = int(ULTRA_TIME)

        # what was known before this run
        best = self.best
        self.before = best if isinstance(best, (int, float)) and not isinstance(best, bool) and best > 0 else None
        self.far = self._known("lines", mode or "Marathon")   # the most lines in this mode,
        self.fast = self._known("fast", "seconds")            # the shortest time from dawn to the stars,
        self.runs = self._known("runs", mode or "Marathon")   # and how many runs were begun
        got = self.data.get("told")
        self.told_before = [t for t in got if isinstance(t, str)] if isinstance(got, list) else []
        self.told = ""               # which of its tips the end gave
        self.passed = False          # whether the best score has been left behind
        self.beaten = False          # and whether it stayed that way
        self.over_t = 0.0            # seconds since the run was over
        self.hint = ""               # what the engine window says would help just now
        self.hinted: list[str] = []  # the names of all that were given in this run
        self.hint_t = HINTS[0]       # seconds until the next one, or until this one goes

        # piece control state
        self.fall_acc = 0.0
        self.lock_t = 0.0
        self.resets = 0
        self.lowest_y = 0
        self.last_rot = False
        self.since = 9.0             # seconds since a piece locked by itself, and not because it was dropped
        self.ghost_y = 0
        self.das_dir = 0
        self.das_t = 0.0
        self.arr_t = 0.0
        self.taps: deque = deque(maxlen=TAPS[1])             # how long the last ones were
        self.tap_t: float | None = None                      # how long a direction has been down that may become one
        tap = self._known("taps", "ms") / 1000.0
        self.das = clamp(TAP_ROOM * tap, DAS, DAS_SLOW) if tap else DAS_NEW
        self._kept: list[str] = []   # what was pressed while full rows burned: it is for the next piece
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
        self.hands = Hands()                 # and what those (and a mouse) that are on no button want of the piece,
        self.moves = Moves()                 # just now
        self.led = False                     # whether whoever plays by mouse or touch led the piece last, or used the buttons

        self._make_sounds()
        self._spawn()
        host = getattr(app, "engine", None)
        if host is None:
            self._prerender()
        else:
            from .view3d import FallView

            self.native = True
            self.particles.limit = 0         # the hall has splinters of its own
            self.view = FallView(host, self)

    # ------------------------------------------------------------------ what is remembered from run to run
    def _known(self, what: str, key: str) -> int:
        """A count from the save file, which may hold anything."""
        got = self.data.get(what)
        n = got.get(key, 0) if isinstance(got, dict) else 0
        return n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else 0

    def _note_down(self, what: str, key: str, n: int) -> None:
        got = self.data.get(what)
        self.data[what] = {**(got if isinstance(got, dict) else {}), key: n}
        self.save()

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

    def resume(self) -> None:
        super().resume()
        self.hands.clear()                   # (whatever was held before the pause means nothing any more)
        self.tap_t = None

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

    # ------------------------------------------------------------------ what is heard, and felt
    def _make_sounds(self) -> None:
        a = self.audio
        for name, recipe in sound.SHOTS.items():
            a.define(name, recipe)
        a.warm(*sound.SOON)
        self.hall = sound.hall(self.ultra, 0)           # the one whose air is heard
        self._loops = sound.loops()
        first = sound.air(self.hall)
        a.prepare_loops({k: self._loops[k] for k in (first, "bf_strain", *(("bf_sand",) if self.ultra else ()))})
        self._ear = random.Random(random.random())      # what is heard has a chance of its own
        self._level = {first: 0.0, "bf_strain": 0.0, "bf_sand": 0.0}            # how loud what goes on and on is just now
        self._far_t = self._ear.uniform(7.0, 12.0)
        self._last_far = ""
        self._soon: list = []                           # sounds on their way: [seconds, name, volume, pitch, pan]
        self._felt = [0, 0.0]                           # how much the rumble matters that is still going, and its seconds left
        self._heat = 0.2                                # how much of the band plays

    def feel(self, kind: str, k: float = 1.0) -> None:
        """Shake the gamepad for a moment, ``k`` as hard as it can be, unless something that matters more is still doing so."""
        low, high, ms, weight = RUMBLE[kind]
        if self._felt[1] > 0.0 and weight < self._felt[0]:
            return
        self._felt[:] = weight, ms / 1000.0
        self.input.rumble(low * k, high * k, ms)

    def hear(self, name: str, volume: float, pitch: float = 1.0, pan: float = 0.0, after: float = 0.0, cooldown: float = 0.0) -> None:
        """Play a sound, now or ``after`` some seconds."""
        if after > 0.0:
            self._soon.append([after, name, volume, pitch, pan])
        else:
            self.audio.play(name, volume, pitch=pitch, pan=pan, cooldown=cooldown)

    def _pan(self) -> float:
        """From where the piece in hand is heard (-1: left, 1: right)."""
        p = self.piece
        return 0.0 if p is None else clamp((p.x + (L.BOX[p.kind] - L.COLS) / 2) / (L.COLS / 2), -1.0, 1.0) * 0.55

    def danger(self) -> float:
        """How close the window is to being full (0-1)."""
        tall = next((L.ROWS - y for y, row in enumerate(self.grid) if any(row)), 0)
        return clamp((tall - TALL[0]) / (TALL[1] - TALL[0]))

    def _hums(self, danger: float) -> dict:
        """How loud what goes on and on ought to be: the hall, a window that is nearly full, and the sand in Ultra's hourglasses."""
        out = dict.fromkeys(self._level, 0.0)           # (the hall that was left dies away)
        out[sound.air(self.hall)] = sound.BED_LEVEL[self.hall] * (1.0 - 0.45 * danger)
        going = self.started and not self.over
        out["bf_strain"] = 0.17 * danger if going else 0.0
        out["bf_sand"] = (0.045 + 0.09 * clamp((LAST - self.time_left) / 3.0)) if self.ultra and going else 0.0
        return out

    def _sounds(self, dt: float) -> None:
        """What goes on and on, something in the hall now and then, and whatever was on its way."""
        a = self.audio
        here = sound.hall(self.ultra, self.lines) if self.view is None else self.view.here
        if here != self.hall:                           # another hour: in the engine window, when its light is seen to come
            self.hall = here
            self._level.setdefault(sound.air(here), 0.0)
            self.hear("bf_hour", 0.8)
            self.feel("hour")
            self._far_t = max(self._far_t, 6.0)
        danger = self.danger()
        for name, want in self._hums(danger).items():
            level = self._level[name] = approach(self._level[name], want, dt * (0.11 if want > 0.0 else 0.16))
            if level > 0.004:
                a.loop(name, self._loops[name], level)
        close = self.ultra and self.time_left <= LAST
        heat = 0.2 if not self.started or self.over else min(1.0, 0.34 + 0.32 * clamp((self.level - 1) / 12) + 0.34 * danger + 0.08 * clamp(self.combo, 0, 4) + 0.5 * close)
        self._heat += (heat - self._heat) * min(1.0, dt * 1.5)
        a.intensity = self._heat                        # the faster it gets, the more of the band plays
        self._far_t -= dt
        if danger > 0.5 or close:
            self._far_t = max(self._far_t, 3.0)         # (nobody disturbs you now)
        if self._far_t <= 0.0 and not self.over:
            what, least, most = sound.FAR[self.hall]
            self._far_t = self._ear.uniform(least, most)
            name, volume = self._ear.choice([w for w in what if w[0] != self._last_far])          # (never the same one twice in a row)
            self._last_far = name
            pan = sound.WHERE.get(name)
            if pan is None:
                pan = self._ear.choice((-1.0, 1.0)) * self._ear.uniform(0.45, 0.8)
            self._tell("heard", what=name, pan=pan)
            self.hear(name, volume, 1.0 if name in sound.TUNED else self._ear.choice((0.97, 1.0, 1.03)), pan, after=sound.LEAD.get(name, 0.0))
        self._felt[1] -= dt
        for it in self._soon:
            it[0] -= dt
        for _t, name, volume, pitch, pan in [it for it in self._soon if it[0] <= 0.0]:
            a.play(name, volume, pitch=pitch, pan=pan)
        self._soon = [it for it in self._soon if it[0] > 0.0]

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
        self.hands.fresh()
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
    def _read_buttons(self, dt: float):
        """Translate what the mouse and every finger press into virtual button presses, and what they do beside them into moves."""
        inp = self.input
        self.vpressed.clear()
        self.fingers = {f: at for f, at in self.fingers.items() if f in inp.touches or f in inp.touches_started}
        touched = bool(inp.touches or inp.touches_started or inp.touches_ended)     # (the system plays the first finger as a mouse as well)
        if touched:
            down = {f: self.fingers.get(f, at) for f, at in inp.touches.items()}
            started = {f: self.fingers.get(f, at) for f, at in inp.touches_started.items()}          # (one may be gone again already)
        else:
            down = {"mouse": inp.mouse_pos} if inp.mouse_down(1) else {}
            started = {"mouse": inp.mouse_pos} if inp.clicked(1) else {}
        self.hover = None if touched else self._button_at(inp.mouse_pos)
        free = {}
        for who, at in started.items():
            hit = self._button_at(at)
            if hit is None and self.view is None and HOLD_RECT.collidepoint(at):
                hit = "hold"
            if hit:
                self.vpressed.add(hit)
                if hit in HELD_BUTTONS:
                    self.holding[who] = hit
                self.led = self.led and hit == "pause"
            else:
                free[who] = at
        self.holding = {who: name for who, name in self.holding.items() if who in down}
        self.vheld = set(self.holding.values())
        if not self.started:
            self.moves = Moves()             # (the press that starts the run does nothing else)
            return
        self.moves = m = self.hands.update(dt, down, free, *self._reach())
        if not touched and self.hover is None:
            if inp.wheel:
                m.turns += [1 if inp.wheel < 0 else -1] * min(2, abs(inp.wheel))
            m.hold = m.hold or inp.clicked(3)
        if m:
            self.led = True
            if m.at is not None:
                self._tell("hand", at=m.at)

    def _reach(self) -> tuple[float, float]:
        """How far a finger goes for a column, and where the middle of the window is, on the screen."""
        if self.view is None:
            return max(LEAST_STEP, C), BX + BW / 2
        cell, middle = self.view.reach()
        return max(LEAST_STEP, cell), middle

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
    def _shift(self, dx: int, pressed: bool = False) -> bool:
        """One column on. ``pressed``: by a key that has just been pressed, not by one that is held."""
        p = self.piece
        if L.try_move(self.grid, p, dx, 0):
            self.last_rot = False
            self.px_off = clamp(self.px_off - dx * C * 0.55, -C, C)
            self._on_adjust()
            self.hear("bf_slide", 0.62 if pressed else 0.42, 0.96 + 0.04 * (p.x % 3), self._pan(), cooldown=0.02)
            return True
        self.px_off = clamp(self.px_off + dx * 4, -C, C)   # tiny nudge: the wall pushed back
        if pressed:
            self.hear("bf_stuck", 0.30, 1.0, self._pan(), cooldown=0.08)
        return False

    def _rotate(self, direction: int):
        p = self.piece
        self.backs += direction < 0
        if p.kind == "O":
            self.hear("bf_turn", 0.28, 0.96, self._pan(), cooldown=0.05)
            return
        x, y = p.x, p.y
        kick = L.try_rotate(self.grid, p, direction)
        if kick is None:
            self._tell("stuck", way=direction)
            self.hear("bf_stuck", 0.55, 1.0, self._pan(), cooldown=0.08)
            self.feel("stuck")
            return
        self.last_rot = True
        self._tell("turn", way=direction, dx=p.x - x, dy=p.y - y)
        self._on_adjust()
        self.hear("bf_turn", 0.62, 1.04 if direction > 0 else 0.96, self._pan())
        if kick and p.kind == "T":
            self.hear("bf_slip", 0.55, 1.0, self._pan())
            self.feel("slip")

    def _hold(self):
        if not self.can_hold:
            self.hear("bf_stuck", 0.5, 0.96, -0.5, cooldown=0.1)
            self.feel("stuck")
            return
        p = self.piece
        old = self.hold_kind
        self.hold_kind = p.kind
        self.can_hold = False
        self.holds += 1
        self.hold_pop = 1.0
        self.hear("bf_hold" if old is None else "bf_swap", 0.7, 1.0, -0.4)
        cx, cy = BX + (p.x + 2) * C, BY + (p.y - L.HIDDEN + 1) * C
        self.particles.burst(cx, max(BY, cy), PALETTE[p.kind], 10, 0.5)
        if old is None:
            self._tell("next")
        self._spawn(old)
        self.can_hold = False

    def _hard_drop(self):
        p = self.piece
        dist = self.ghost_y - p.y
        self.drops += 1
        top_px = BY + (p.y - L.HIDDEN) * C
        if not self._tell("drop", stone=p.kind, cells=p.cells(y=self.ghost_y), rows=dist):
            for cx in {c for c, _ in p.cells()}:
                self.trails.append([BX + cx * C, top_px, BY + (self.ghost_y - L.HIDDEN) * C, PALETTE[p.kind], 0.0])
        p.y = self.ghost_y
        self.last_rot = self.last_rot and not dist               # (turned first and dropped then: that is no spin)
        self.score += 2 * dist
        if dist > 0:
            self.score_pop = 0.6
        self.shake.add(0.1 + min(0.2, dist * 0.012))
        deep, pan = clamp(dist / 16.0), self._pan()
        self.hear("bf_drop", 0.42 + 0.44 * deep, 1.06 if dist < 4 else 1.0 if dist < 11 else 0.94, pan)
        if dist >= FAR_DOWN:
            self.hear("bf_thud", 0.30 + 0.45 * deep, 1.0, pan * 0.5)
        self.feel("drop", 0.35 + 0.65 * deep)
        cells = set(p.cells())
        for gx, gy in cells:
            if (gx, gy + 1) not in cells and gy >= L.HIDDEN:
                sx, sy = BX + gx * C + C / 2, BY + (gy - L.HIDDEN + 1) * C
                self.particles.sparks(sx, sy, PALETTE[p.kind], 3, 270, 70, 0.7)
        self._lock()

    def _lock(self):
        p, pan = self.piece, self._pan()
        tspin = L.tspin_kind(self.grid, p, self.last_rot)
        above = L.lock_piece(self.grid, p)
        for gx, gy in p.cells():
            self.lock_flash.append([gx, gy, 0.0])
        self.piece = None
        self.can_hold = True
        self.pieces += 1
        rows = L.full_rows(self.grid)
        self.hear("bf_set", 0.62, 1.0, pan)
        self.feel("set")
        if above and not rows:
            self._die()
            return
        if rows:
            if tspin:
                self._tell("twist", cells=p.cells())
            self._start_clear(rows, tspin)
            return
        self.hear("bf_note", 0.34, sound.note(p.kind), pan)
        self.combo = -1
        if tspin:
            pts, label, _ = L.clear_score(0, tspin, self.b2b, 0, self.level)
            self._award(pts, label, theme.VIOLET)
            self._tell("twist", cells=p.cells())
            self.hear("bf_twist", 0.6, 1.0, pan)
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
        self.clears.append(story.Clear(self.run_time, n, bool(tspin), story.hour_of(self.lines)))
        self.lines += n
        self.twists += bool(tspin)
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
        if not self.ultra and self.lines - n < MARATHON_GOAL - LAST <= self.lines < MARATHON_GOAL:
            self._tell("last")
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
        self.hear(f"bf_row{n}", 0.85)
        self.feel(f"row{n}")
        if tspin:
            self.hear("bf_twist", 0.6)
        if had_b2b:
            self.hear("bf_again", 0.5, after=0.14)
        if self.combo >= 1:
            self.hear("bf_combo", 0.55, sound.climb(self.combo), after=0.07)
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
            self._tell("level")
            if sound.hall(self.ultra, self.lines) == sound.hall(self.ultra, self.lines - n):       # (another hour says it louder)
                self.hear("bf_level", 0.6, after=0.36)
                self.feel("level")
            self.flash.trigger(theme.WHITE, 0.1)

    def _finish_clear(self):
        self.row_shift = L.remove_rows(self.grid, self.clear_rows)
        self.row_anim = 0.0
        if any(shift and any(row) for shift, row in zip(self.row_shift, self.grid, strict=True)):
            self.hear("bf_fall", 0.38 + 0.08 * len(self.clear_rows), after=0.17)                  # when it is seen to have come down
        self.clear_rows = []
        self.state = "play"
        if not any(any(r) for r in self.grid):
            self.unlock("all_clear")
            bonus = 1500 * self.level
            self._award(bonus, "All clear", theme.AMBER)
            self.flash.trigger(theme.AMBER, 0.25)
            self._tell("empty")
            self.hear("bf_empty", 0.8)
            self.feel("empty")
            self.particles.burst(BX + BW / 2, BY + BH * 0.6, theme.AMBER, 24, 1.4)
        if not self.ultra and self.lines >= MARATHON_GOAL:
            self.unlock("marathon_done")
            self._finish()
            return
        self._tell("next")
        self._spawn()

    def _finish(self):
        """The end that everybody hopes for: the last line of Marathon, or the last second of Ultra."""
        self._tell("won")
        self.hear("bf_time" if self.ultra else "bf_won", 0.85)
        self.feel("won")
        self._end(True, 1.2)

    def _end(self, won: bool, delay: float) -> None:
        """The run is over. ``delay``: how long the classic window looks at it before the results come."""
        self.beaten = self.score > (self.before or 0)
        title, tip = story.title(self), story.tip(self)
        self.data["told"] = [*self.told_before[-1:], self.told]
        mode = self.mode or "Marathon"
        if self.lines > self.far:
            self._note_down("lines", mode, self.lines)
        if len(self.taps) >= TAPS[0]:
            self._note_down("taps", "ms", max(1, round(1000 * median(self.taps))))
        if won and not self.ultra and not 0 < self.fast <= self.run_time:
            self._note_down("fast", "seconds", max(1, int(self.run_time)))
        self.save()
        self.ending = title, tip
        self.game_over(won=won, title=title, subtitle=tip, stats=self._stats(), delay=delay if self.view is None else LOOK_FOR)

    def _stats(self):
        mins, secs = divmod(int(self.run_time), 60)
        rows = [("Lines", self.lines), ("Level", self.level), ("Best combo", self.best_combo)]
        rows.append(("Four at once", self.quads) if self.ultra else ("Time", f"{mins}:{secs:02d}"))
        return rows

    def _die(self):
        if self.over:
            return
        self.state = "dead"
        self.dead_t = 0.0
        self.piece = None
        self.shake.add(0.7)
        self.flash.trigger(theme.RED, 0.3)
        self._tell("dead")
        self.hear("bf_out", 0.85)
        self.hear("bf_lost", 0.7, after=0.6)
        self.feel("lost")
        self.particles.burst(BX + BW / 2, BY + 40, theme.RED, 20, 1.2)
        self._end(False, 1.6)

    def _look_on(self) -> bool:
        """How the run went is up for a look, in the engine window: a press goes on to the results, and R starts the next one without
        them. True when this scene is done."""
        if self.view is None or self._results is None:
            return False
        if self.over_t > 0.8 and self.input.pressed("restart"):
            self.input.consume()
            self.restart()
            return True
        if self.over_t > SKIP_AFTER and (self.input.any_pressed() or self.input.pressed("pause")):
            self._results_delay = 0.0
        return False

    def _teach(self, dt: float) -> None:
        """One hint at a time, while there is time to read it, and every one of them in two runs at most."""
        self.hint_t -= dt
        if self.hint:
            if self.hint_t <= 0 or self.hinted[-1] not in dict(story.hints(self)):        # (or it has been done meanwhile)
                self.hint, self.hint_t = "", HINTS[1]
            return
        if self.hint_t > 0 or self.view is None:
            return
        for name, words in story.hints(self):
            if name not in self.hinted and self._known("tips", name) < TWICE:
                self.hinted.append(name)
                self._note_down("tips", name, self._known("tips", name) + 1)
                self.hint, self.hint_t = words, HINTS[2]
                return
        self.hint_t = 3.0

    def _past_the_best(self) -> None:
        """More points than ever, and the run goes on."""
        self.passed = True
        self._tell("best")
        for i, semi in enumerate((0, 7, 12)):                 # G, D and G again
            self.hear("bf_note", 0.42 + 0.06 * i, 2.0 ** (semi / 12), after=0.30 + 0.11 * i)
        self.feel("best")

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.view is not None and not self.view.loaded:
            return                    # the hall is still being built: nothing begins before you can see it
        self._tick_visuals(dt)
        self._sounds(dt)
        if self.over:
            self.over_t += dt
            if self.state == "dead":
                self.dead_t += dt
            self._look_on()
            return
        self._read_buttons(dt)
        inp = self.input
        if "pause" in self.vpressed:
            self.hands.clear()
            self.app.auto_pause()
            return
        if not self.started:
            if inp.any_pressed() or self.vpressed or inp.touches_started:
                self.started = True   # the key that starts the run is not also a move (Space would hard drop)
                self._note_down("runs", self.mode or "Marathon", self.runs + 1)
                self._tell("start")
                self.hear("bf_start", 0.6)
            return
        if self.frozen:                  # (only ever for a blink, as rows begin to burn)
            self._keep(dt)
            return
        self.run_time += dt
        self.since += dt
        if self.before is not None and not self.passed and self.score > self.before:
            self._past_the_best()
        self._teach(dt)
        if self.ultra:
            self.time_left -= dt
            sec = int(math.ceil(self.time_left))
            if sec != self._last_sec and 0 < sec <= LAST:
                self.hear("bf_tick", 0.36 + 0.034 * (LAST - sec), sound.last(sec))
                if sec <= LAST // 2:
                    self.feel("tick")
            self._last_sec = sec
            if self.time_left <= 0:
                self.time_left = 0.0
                self._finish()
                return
        if self.state == "clear":
            self._keep(dt)
            self.clear_t += dt
            if self.clear_t >= CLEAR_TIME:
                self._finish_clear()
            return
        if self.piece is None:
            return
        self._control(dt)

    def _tapped(self, seconds: float) -> None:
        """A direction has been let go of. Whoever presses for longer gets a longer delay: else a tap that was meant for one column
        becomes two. Quick hands lose nothing by it."""
        if seconds > TAP_LONG:
            return
        self.taps.append(seconds)
        if len(self.taps) >= TAPS[0]:
            self.das = clamp(TAP_ROOM * median(self.taps), DAS, DAS_SLOW)

    def _direct(self, dt: float) -> int:
        """Which way a piece is to slide: the most recent press wins. -1 or 1 if that was just now, else 0."""
        left_h, right_h = self._held("left"), self._held("right")
        pressed = -1 if self._act("left") else 1 if self._act("right") else 0
        if pressed:
            self.tap_t = 0.0
        elif self.tap_t is not None:
            self.tap_t += dt
            if not (left_h or right_h):
                self._tapped(self.tap_t)
                self.tap_t = None
        if pressed:
            self.das_dir, self.das_t, self.arr_t = pressed, 0.0, 0.0
        if self.das_dir == -1 and not left_h:
            self.das_dir = 1 if right_h else 0
            self.das_t = self.arr_t = 0.0
        elif self.das_dir == 1 and not right_h:
            self.das_dir = -1 if left_h else 0
            self.das_t = self.arr_t = 0.0
        return pressed

    def _keep(self, dt: float) -> None:
        """Rows are burning, and there is no piece in hand for a third of a second. What is pressed meanwhile is for the next one: a
        direction, a turn, the hold. (But not a drop: that would be over before anybody has seen the piece.)"""
        pressed = self._direct(dt)
        if self.das_dir:
            self.das_t += dt                         # whoever holds a direction has waited long enough by then
        if pressed:
            self._kept.append("left" if pressed < 0 else "right")
        self._kept += [name for name in ("hold", "cw", "ccw") if self._act(name)]
        m = self.moves
        self._kept += ["left" if m.steps < 0 else "right"] * abs(m.steps) + ["cw" if way > 0 else "ccw" for way in m.turns] + ["hold"] * m.hold

    def _control(self, dt: float):
        kept, self._kept = self._kept, []
        pressed = self._direct(dt)
        if "hold" in kept or self._act("hold"):
            self._hold()
            if self.piece is None:      # the held piece could not spawn: the run just ended
                return
        for name in kept:               # in the order they were pressed
            if name in ("left", "right"):
                self._shift(-1 if name == "left" else 1, True)
            elif name != "hold":
                self._rotate(1 if name == "cw" else -1)
        # horizontal movement with DAS / ARR
        if pressed:
            self._shift(pressed, True)
        if self.das_dir and self.piece:
            self.das_t += dt
            if self.das_t >= self.das:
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
        if self._act("hard") and self.since > LATE:
            self._hard_drop()
            return
        if self.moves and self._by_hand():
            return
        self._gravity(dt)

    def _by_hand(self) -> bool:
        """What a finger or the mouse does with the piece itself. True when that was the end of it."""
        m, was = self.moves, self.piece
        if m.hold:
            self._hold()
            return self.piece is not was
        for way in m.turns:
            self._rotate(way)
        for i in range(abs(m.steps)):
            if not self._shift(1 if m.steps > 0 else -1, i == 0):
                break
        if m.drop and self.since - m.began > LATE:
            self._hard_drop()
            return True
        for _ in range(m.rows):
            if self._grounded():
                break
            L.try_move(self.grid, self.piece, 0, 1)
            self.fall_acc = 0.0
            self._sunk(1, True)
        return False

    def _gravity(self, dt: float):
        p = self.piece
        soft = self._held("down")
        interval = self.fall_time()
        if self._grounded():
            self.fall_acc = 0.0
            self.lock_t += dt
            if self.lock_t >= L.lock_delay(self.level):
                self.since = 0.0
                self._lock()
            return
        self.fall_acc += dt
        steps = 0
        while self.fall_acc >= interval and steps < L.ROWS:
            if not L.try_move(self.grid, p, 0, 1):
                break
            self.fall_acc -= interval
            steps += 1
        self._sunk(steps, soft)

    def _sunk(self, steps: int, soft: bool) -> None:
        """The piece has come down by so many rows. ``soft``: because it was told to."""
        p = self.piece
        if steps:
            self.last_rot = False
            self.score += steps * soft
            if p.y > self.lowest_y:
                self.lowest_y = p.y
                self.resets = 0
        if steps and soft:
            self.hear("bf_sink", 0.42, 1.0, self._pan(), cooldown=0.05)
        if self._grounded():
            self.fall_acc = 0.0
            self.lock_t = 0.0
            self.hear("bf_touch", 0.42, 1.0, self._pan(), cooldown=0.05)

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

"""Serpent gameplay: smooth grid snake with bonus fruit, slow-mo and shifting mazes."""

from __future__ import annotations

import math
import random
from collections import deque

import pygame

from ...core.input import ACTIONS
from ...core.tween import clamp, out_back
from ...gfx import draw, icons, theme
from ...gfx.text import draw_vtext
from ..base import GameScene
from . import sound, story
from .layouts import COLS, LAYOUTS, ROWS

CELL = 32
FIELD = pygame.Rect((1280 - COLS * CELL) // 2, 72, COLS * CELL, ROWS * CELL)
FW, FH = FIELD.w, FIELD.h

BASE_STEP = 0.165            # seconds per cell at the start
MIN_STEP = 0.072
FASTEST = 28                 # fruits until it can't get any faster,
TOP = 1 + FASTEST // 4       # and which speed that is
SLOW_FACTOR = 1.75           # step time multiplier while slow-mo is active
SLOW_TIME = 6.0
GOLD_TTL = 8.0
SLOW_TTL = 10.0
STREAK_WINDOW = 4.0
MAZE_EVERY = 5               # fruit between layout changes
WARN_TIME = 2.0
SHOWN = 14.0                 # seconds that the engine window tells of a run, before the results come by themselves
PATIENCE = 0.9               # and until one can do something about it: whoever was still steering has let go by then
LESSON, LESSONS = 4.5, 2     # seconds that something new is explained, and how often, ever
GRACE = 0.08                 # seconds that it waits before something deadly, for a turn that is on its way
EASED = SLOW_FACTOR          # how much slower a streak and whatever lies there run out while everything is slow
SWIPE = 36                   # how far a finger goes, in the classic window's pixels, until that is a direction
STILL, TAP = 9, 0.05         # a finger that hasn't gone further than that after so many seconds means a tap

DIRS = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}
PRESSES = {pygame.KEYDOWN: "key", getattr(pygame, "CONTROLLERBUTTONDOWN", -1): "button"}                 # an event -> what of it says which one it was
HEAD_COL = (176, 246, 92)
TAIL_COL = (36, 184, 150)
RIM_COL = (8, 40, 40)
BODY_R = 13

APPLE, GOLD, SLOW = "apple", "gold", "slow"


def center(cx: float, cy: float) -> tuple[float, float]:
    return FIELD.x + (cx + 0.5) * CELL, FIELD.y + (cy + 0.5) * CELL


class Pointer:
    """A finger that is down, or the mouse while its button is."""

    __slots__ = ("at", "now", "age", "used", "turn")

    def __init__(self, pos):
        self.at = self.now = pos     # where it came down, or turned the last corner; and where it is
        self.age = 0.0
        self.used = False            # whether it has steered already,
        self.turn = None             # and where to, if that was a tap


class Item:
    __slots__ = ("kind", "pos", "age", "ttl", "born")

    def __init__(self, kind, pos, ttl=None):
        self.kind = kind
        self.pos = pos
        self.age = 0.0
        self.ttl = ttl
        self.born = 0.0              # how old it was when it fell down where it is; None once that has been heard


class Serpent(GameScene):
    instead = sound.INSTEAD

    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.view = None             # the engine's picture of the game, where there is an engine window
        self.dice = random.getrandbits(32)                   # where fruit falls: every fruit has dice of its own,
        self.fallen = 0                                      # so that the tenth one of a daily run is the tenth for everybody
        self.mode_name = mode or "Classic"
        self.wrap = self.mode_name == "Wrap"
        self.maze = self.mode_name == "Maze"
        self.obstacles: frozenset = LAYOUTS[0] if self.maze else frozenset()
        self.incoming: frozenset | None = None
        self.incoming_t = 0.0
        self.stage = 0

        mid = (COLS // 2, ROWS // 2)
        self.dir = (1, 0)
        self.body = [(mid[0] - i, mid[1]) for i in range(3)]
        self.h_old = self.body[0]
        self.t_old = self.body[-1]
        self.steps = 0               # how many cells it has come,
        self.left: deque = deque(maxlen=3)                   # the last ones that its tail has left,
        self.goes = False            # and whether its tail moved in the last step (not while it grows)
        self.queue: list[tuple[int, int]] = []
        self.asked: list[str] = []   # the directions of this frame's keys, in the order they came
        self.resting = False         # after a pause it waits until somebody steers
        self.acc = 0.0
        self.waited = 0.0            # how long it has been waiting before something deadly
        self.grow = 0
        self.started = False
        self.run_time = 0.0
        self.dying = False
        self.death_t = 0.0
        self.hit = None              # what it ran into: (the cell, "wall", "pot" or "body")
        self.before = self.best      # the best run until now
        self.meals: list[tuple] = []                         # every bite of the run: (kind, points, streak, seconds since its first step)
        self.told = False            # whether the panel at the end has come
        self.wasted = 0              # golden fruit that nobody came for
        self.set_at = -9.0           # when the last pots came up
        self.lesson: list | None = None                      # what is being explained in the engine window: [what, seconds left, where it lies]
        self.death_pts: list[tuple[float, float]] = []
        self._dk = 0
        self._dpath: list | None = None
        self._slow_tint: pygame.Surface | None = None

        self.items: list[Item] = []
        self.eaten = 0
        self.golds = 0
        self.apples_since_gold = 0
        self.streak = 0
        self.streak_t = 0.0
        self.best_streak = 0
        self.slow_t = 0.0
        self.speed_level = 1
        self.head_angle = 0.0
        self.turn_pop = 0.0
        self.eat_pop = 0.0
        self.score_pop = 0.0
        self.ptr: Pointer | None = None                      # the mouse while its button is down,
        self.fingers: dict[int, Pointer] = {}                # and every finger that is
        self.blink_t = random.uniform(1.5, 3.5)
        self.tongue_t = random.uniform(0.5, 2.0)

        self.house = sound.house(mode)
        sound.begin(self.audio, self.house)
        self.place = sound.Place(self.house)
        self.soon: list = []         # sounds on their way: [seconds, name, volume, pitch, pan]
        self.felt = [0, 0.0]         # how much the rumble matters that is still going, and its seconds left
        self.late = 0.0              # how late somebody turned before something in its way (0-1, 1: at the last moment)
        self._spawn_apple()
        host = getattr(app, "engine", None)
        if host is not None:
            from .view3d import GlassView

            self.native = True
            self.particles.limit = 0         # the houses have effects of their own
            self.view = GlassView(host, self)
            if not self.reduced_motion:      # somebody comes out from under the leaves
                self.hear(f"sp_turn_{self.house}", 0.8, pan=-0.6, after=0.15)
            return
        self._field_surf = self._make_field()
        if self.maze:
            # warm the obstacle sprites so the first warning never stutters
            tmp = pygame.Surface((CELL, CELL), pygame.SRCALPHA)
            self._draw_obstacles(tmp, [(0, 0)], -FIELD.x, -FIELD.y)
            for step in range(5):
                self.time = step * 0.13
                self._draw_obstacles(tmp, [(0, 0)], -FIELD.x, -FIELD.y, warn=1.0)
            self.time = 0.0

    # ------------------------------------------------------------------ the engine window
    @property
    def toast_row(self):
        """Trophies are told over the floor, never on it: strips, each (from, to, how far down)."""
        return None if self.view is None else self.view.hud.notices()

    def draw_gpu(self, gfx) -> None:
        """The engine window: the house with everybody in it, and the interface (``view3d``)."""
        self.view.draw(gfx)

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

    def resume(self) -> None:
        super().resume()
        self.resting = self.started and not self.dying
        self.asked.clear()
        self.ptr = None                      # (a finger that was down before the pause means nothing any more)
        self.fingers.clear()

    @property
    def beaten(self) -> bool:
        """This is the best run so far. (Somebody's first one is nothing to compare with.)"""
        return self.before is not None and self.score > self.before

    def _teach(self, what: str, pos=None) -> None:
        """Explain something, the first few times that it is there."""
        if self.view is None:
            return
        taught = self.data.setdefault("taught", {})
        if taught.get(what, 0) < LESSONS and (self.lesson is None or what != "ring"):
            taught[what] = taught.get(what, 0) + 1
            self.save()
            self.lesson = [what, LESSON, pos]

    def _tell(self, kind: str, **kw) -> None:
        """Let the engine window's picture react to a moment."""
        if self.view is not None:
            self.view.event(kind, **kw)

    # ------------------------------------------------------------------ what is heard, and felt
    def hear(self, name: str, volume: float = 1.0, pitch: float = 1.0, pan: float = 0.0, after: float = 0.0) -> None:
        """Play a sound, now or ``after`` some seconds. While everything is slow it is deeper."""
        if after > 0.0:
            self.soon.append([after, name, volume, pitch, pan])
        else:
            self.audio.play(name, volume, pitch=pitch * (sound.SLOW if self.slow_t > 0 else 1.0), pan=pan)

    def heard(self, name: str, pan: float) -> float:
        """Something of the house is about to be heard. Where from, if the engine window's picture has it somewhere."""
        return pan if self.view is None else self.view.heard(name, pan)

    def feel(self, kind: str, k: float = 1.0) -> None:
        """Shake the gamepad for a moment, unless something that matters more is still doing so."""
        low, high, ms, weight = sound.RUMBLE[kind]
        if self.felt[1] > 0.0 and weight < self.felt[0]:
            return
        self.felt[:] = weight, ms / 1000.0
        self.input.rumble(low * k, high * k, ms)

    def _side(self) -> float:
        return sound.side(self.body[0][0])

    def _sounds(self, dt: float) -> None:
        """Whatever was on its way, fruit that comes down, and something of the house now and then."""
        self.felt[1] -= dt
        for it in self.soon:
            it[0] -= dt
        due, self.soon = [it for it in self.soon if it[0] <= 0.0], [it for it in self.soon if it[0] > 0.0]
        for _t, name, volume, pitch, pan in due:
            self.hear(name, volume, pitch, pan)
        for it in self.items:
            if it.born is not None and it.age - it.born >= sound.LAND:
                it.born = None
                self.hear(f"sp_fall_{self.house}", 0.9 if it.kind == APPLE else 1.0, 1.0 if it.kind == APPLE else 1.12, sound.side(it.pos[0]))
                self.feel("land")
        if not self.dying:
            self.place.update(self, dt)

    # ------------------------------------------------------------------ setup
    def _make_field(self) -> pygame.Surface:
        pad = 12
        s = pygame.Surface((FW + pad * 2, FH + pad * 2), pygame.SRCALPHA)
        draw.round_rect(s, (pad - 6, pad - 6, FW + 12, FH + 12), (10, 18, 24, 255), 14)
        base = pygame.Surface((FW, FH))
        for j in range(ROWS):
            for i in range(COLS):
                c = (17, 30, 37) if (i + j) % 2 == 0 else (14, 25, 32)
                base.fill(c, (i * CELL, j * CELL, CELL, CELL))
        dots = pygame.Surface((FW, FH), pygame.SRCALPHA)
        for j in range(ROWS):
            for i in range(COLS):
                pygame.draw.circle(dots, (120, 200, 190, 22), (i * CELL + CELL // 2, j * CELL + CELL // 2), 1.5)
        base.blit(dots, (0, 0))
        s.blit(base, (pad, pad))
        return s

    def interval(self) -> float:
        step = max(MIN_STEP, BASE_STEP - 0.0034 * self.eaten)
        return step * (SLOW_FACTOR if self.slow_t > 0 else 1.0)

    def _occupied(self) -> set:
        occ = set(self.body) | set(self.obstacles)
        if self.incoming:
            occ |= self.incoming
        occ |= {i.pos for i in self.items}
        return occ

    def _free_cell(self, min_head_dist: int = 3, dice=None):
        occ = self._occupied()
        hx, hy = self.body[0]
        dice = dice or self._next_dice()
        for _ in range(200):
            c = (dice.randrange(COLS), dice.randrange(ROWS))
            if c in occ:
                continue
            if abs(c[0] - hx) + abs(c[1] - hy) < min_head_dist:
                continue
            return c
        for y in range(ROWS):
            for x in range(COLS):
                if (x, y) not in occ:
                    return (x, y)
        return None

    def _next_dice(self) -> random.Random:
        self.fallen += 1
        return random.Random(self.dice * 4096 + self.fallen)

    def _spawn_apple(self):
        c = self._free_cell()
        if c:
            self.items.append(Item(APPLE, c))

    def _maybe_spawn_bonus(self):
        kinds = {i.kind for i in self.items}
        dice = random.Random(f"bonus {self.dice} {self.eaten}")
        if GOLD not in kinds and self.apples_since_gold >= 5 and dice.random() < 0.6:
            c = self._free_cell(4, dice)
            if c:
                self.items.append(Item(GOLD, c, GOLD_TTL))
                self._teach("gold", c)
                self.apples_since_gold = 0
        elif SLOW not in kinds and self.slow_t <= 0 and self.eaten >= 6 and dice.random() < 0.09:
            c = self._free_cell(4, dice)
            if c:
                self.items.append(Item(SLOW, c, SLOW_TTL))
                self._teach("slow", c)

    # ------------------------------------------------------------------ input
    def _after(self) -> None:
        """The end in the engine window: play again, or go on to the results, which come by themselves after a while."""
        inp, hud = self.input, self.view.hud
        if self._results is None or self.death_t < PATIENCE:
            return
        if hud.opened > 0.0 and not self.told:
            self.told = True
            if self.beaten:                              # the results will tell it again, but once is enough to hear it
                self.hear("sp_best")
                self.audio.instead = {**self.instead, "powerup": None}
        on = hud.at(inp.mouse_pos) if inp.clicked(1) else None
        if on == "results" or inp.key_pressed(pygame.K_RETURN) or inp.key_pressed(pygame.K_KP_ENTER) or inp.pressed("pause"):
            self._results_delay = 0.0
        elif on == "again" or inp.pressed("restart") or inp.pressed("confirm"):
            self.restart()

    def _paused(self) -> bool:
        """Somebody without a keyboard has touched the pause button."""
        if self.view is not None and self.input.clicked(1) and self.view.hud.at(self.input.mouse_pos) == "pause":
            self.app.auto_pause()
            return True
        return False

    def _queue_dir(self, d) -> bool:
        ref = self.queue[-1] if self.queue else self.dir
        if d == ref:
            return False
        if d[0] == -ref[0] and d[1] == -ref[1]:
            if not self.queue:
                return False
            self.queue.pop()                     # up, and down before it has turned: the first one was a mistake
            before = self.queue[-1] if self.queue else self.dir
            if d == before or (d[0] == -before[0] and d[1] == -before[1]):
                return False
        if len(self.queue) >= 2:
            return False
        if self.started and not self.queue and self.ahead()[1]:
            self.late = clamp(self.acc / self.interval())
        self.queue.append(d)
        return True

    def _begin(self, d):
        """First input: any direction is allowed, the serpent simply faces it."""
        self.started = True
        was, self.dir = self.dir, d
        mid = (COLS // 2, ROWS // 2)
        self.body = [(mid[0] - d[0] * i, mid[1] - d[1] * i) for i in range(3)]
        self.h_old = self.body[0]
        self.t_old = self.body[-1]
        self.left.clear()
        self.soon.clear()
        self.hear(f"sp_turn_{self.house}", 1.0)
        self._tell("start", was=was)

    def _cell_at(self, pos) -> tuple[float, float]:
        """Which place on the floor, in cells, a point of the screen shows."""
        if self.view is not None:
            return self.view.floor(pos)
        return (pos[0] - FIELD.x) / CELL - 0.5, (pos[1] - FIELD.y) / CELL - 0.5

    def _tap_direction(self, pos):
        (hx, hy), (px, py) = self._head_cell_float(), self._cell_at(pos)
        dx, dy = px - hx, py - hy
        ref = (0, 0) if not self.started else (self.queue[-1] if self.queue else self.dir)
        if abs(dx) >= abs(dy):
            major, minor = (1 if dx > 0 else -1, 0), (0, 1 if dy > 0 else -1)
            minor_amount = abs(dy)
        else:
            major, minor = (0, 1 if dy > 0 else -1), (1 if dx > 0 else -1, 0)
            minor_amount = abs(dx)
        # a tap ahead or behind turns toward the side it is leaning to
        if major[0] * ref[0] + major[1] * ref[1] != 0:
            return minor if minor_amount > 0.4 else None
        return major

    def _read_input(self):
        inp = self.input
        asked, self.asked = self.asked, []
        for name in (*asked, *(n for n in DIRS if n not in asked)):             # (two keys in one frame: the first one first)
            if inp.pressed(name):
                self._steer(DIRS[name])
        # the mouse: a click beside its head counts at once (fingers have come to ``handle`` already)
        pos = inp.mouse_pos
        if inp.last_device == "touch":
            self.ptr = None
        elif inp.clicked(1):
            self.ptr = Pointer(pos)
            self._tap(self.ptr)
        elif self.ptr is not None and inp.mouse_down(1):
            self._drag(self.ptr, pos)
        if self.ptr is not None and inp.mouse_up(1):
            self._let_go(self.ptr, pos)
            self.ptr = None
        if inp.any_pressed() and not inp.mouse_pressed:
            self.resting = False
            if not self.started:
                self._begin(self.dir)

    def handle(self, event):
        """Keys, in the order in which they come. And fingers, each for itself: the next one may come down before the last one is up."""
        super().handle(event)
        if event.type in PRESSES:
            self.asked += [name for name in DIRS if getattr(event, PRESSES[event.type]) in ACTIONS[name][event.type != pygame.KEYDOWN]]
            return
        if event.type not in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP) or self.dying or self.view is not None and not self.view.loaded:
            return
        pos = self.input.finger_pos(event) if self.view is None else (event.x * self.view.ui_size[0], event.y * self.view.ui_size[1])
        if event.type == pygame.FINGERDOWN:
            if self.view is None or self.view.hud.at(pos) is None:          # (a button is no place to steer from)
                self.fingers[event.finger_id] = Pointer(pos)
        elif event.finger_id in self.fingers:
            if event.type == pygame.FINGERMOTION:
                self._drag(self.fingers[event.finger_id], pos)
            else:
                self._let_go(self.fingers.pop(event.finger_id), pos)

    def _steer(self, d):
        self.resting = False
        if self.started:
            self._queue_dir(d)
        else:
            self._begin(d)

    def _rest(self, dt: float) -> None:
        """A finger that came down and stays where it is won't be a swipe any more."""
        far = STILL if self.view is None else self.view.swipe * STILL / SWIPE
        for p in self.fingers.values():
            p.age += dt
            if not p.used and p.age >= TAP and math.dist(p.at, p.now) < far:
                self._tap(p)

    def _tap(self, p: Pointer) -> None:
        """Beside its head: turn there."""
        p.used = True
        d = self._tap_direction(p.now)
        if d or self.resting or not self.started:
            self._steer(d or self.dir)
            p.turn = d

    def _drag(self, p: Pointer, pos) -> None:
        """It is moved. It may stay down, and turn one corner after another."""
        p.now = pos
        dx, dy = pos[0] - p.at[0], pos[1] - p.at[1]
        if math.hypot(dx, dy) >= (SWIPE if self.view is None else self.view.swipe):
            way = (1 if dx > 0 else -1, 0) if abs(dx) >= abs(dy) else (0, 1 if dy > 0 else -1)
            if p.turn and self.queue and self.queue[-1] == p.turn != way:
                self.queue.pop()             # (so it wasn't meant as a click)
            p.at, p.used, p.turn = pos, True, None
            self._steer(way)

    def _let_go(self, p: Pointer, pos) -> None:
        self._drag(p, pos)
        if not p.used:
            self._tap(p)

    # ------------------------------------------------------------------ simulation
    def _head_cell_float(self):
        """Interpolated head position in cell units (unwrapped near the new cell)."""
        p = clamp(self.acc / max(1e-6, self.interval())) if self.started and not self.dying else 0.0
        hx, hy = self.body[0]
        ox, oy = self.h_old
        if abs(hx - ox) > COLS / 2:
            ox += -COLS if hx < ox else COLS
        if abs(hy - oy) > ROWS / 2:
            oy += -ROWS if hy < oy else ROWS
        return ox + (hx - ox) * p, oy + (hy - oy) * p

    def ahead(self, way=None) -> tuple[tuple[int, int], str]:
        """Which cell comes next, and what is in its way there: "wall", "pot", "body", or nothing. ``way``: if it turned there."""
        dx, dy = way or self.dir
        x, y = self.body[0][0] + dx, self.body[0][1] + dy
        if self.wrap:
            x, y = x % COLS, y % ROWS
        elif not (0 <= x < COLS and 0 <= y < ROWS):
            return (x, y), "wall"
        growing = self.grow > 0 or any(i.pos == (x, y) and i.kind in (APPLE, GOLD) for i in self.items)
        if (x, y) in (self.body if growing else self.body[:-1]):         # (its tail moves out of the way, unless it grows)
            return (x, y), "body"
        return (x, y), "pot" if (x, y) in self.obstacles else ""

    def _step(self):
        if self.queue:
            nd = self.queue.pop(0)
            if nd != self.dir:
                self.dir = nd
                self.turn_pop = 1.0
                if self.late > sound.LATE:               # that was close
                    self._tell("close")
                    self.hear("sp_close", 0.5 + 0.5 * self.late, pan=self._side())
                    self.feel("close")
                else:
                    self._tell("turn")
                    self.hear(f"sp_turn_{self.house}", 0.8, pan=self._side())
                    self.feel("turn")
            self.late = 0.0
        new, hit = self.ahead()
        if hit:
            self._die(new, hit)
            return
        eating = next((i for i in self.items if i.pos == new), None)
        self.h_old = self.body[0]
        self.t_old = self.body[-1]
        self.body.insert(0, new)
        self.steps += 1
        self.goes = self.grow <= 0
        if self.grow > 0:
            self.grow -= 1
        else:
            self.left.appendleft(self.body.pop())
        if eating:
            self._eat(eating)

    def _eat(self, item: Item):
        self.items.remove(item)
        x, y = center(*item.pos)
        self.eat_pop = 1.0
        if item.kind == APPLE:
            self.streak = min(5, self.streak + 1) if self.streak_t > 0 else 1
            self.streak_t = STREAK_WINDOW
            self.best_streak = max(self.best_streak, self.streak)
            pts = 10 * self.streak
            self.grow += 1
            self.eaten += 1
            self.apples_since_gold += 1
            self.particles.burst(x, y, theme.RED, 10, 0.8, colors=[theme.RED, theme.PINK, theme.WHITE])
            self.hear("sp_bite", 0.75 + 0.05 * self.streak, sound.bite(self.streak), sound.side(item.pos[0]))
            self.feel("bite", 0.6 + 0.08 * self.streak)
            self._spawn_apple()
            self._maybe_spawn_bonus()
            if self.lesson is None:
                self._teach("ring", next((i.pos for i in self.items if i.kind == APPLE), None))
        elif item.kind == GOLD:
            self.streak = min(5, self.streak + 1) if self.streak_t > 0 else 1
            self.streak_t = STREAK_WINDOW
            self.best_streak = max(self.best_streak, self.streak)
            left = max(0.0, (item.ttl or 0) - item.age)
            pts = (50 + int(left * 5)) * self.streak
            self.grow += 2
            self.eaten += 1
            self.golds += 1
            self.particles.burst(x, y, theme.AMBER, 20, 1.0, colors=[theme.AMBER, theme.WHITE, theme.ORANGE])
            self.particles.emit(x, y, 1, theme.AMBER, kind="ring", size=(18, 18), end_size=3.0, life=(0.5, 0.5), speed=(0, 0))
            self.hear("sp_gold", 1.0, pan=sound.side(item.pos[0]))
            self.feel("gold")
            self.shake.add(0.1)
            self.flash.trigger(theme.AMBER, 0.14)
        else:
            pts = 25
            self.hear("sp_snail", 1.0, pan=sound.side(item.pos[0]))
            self.feel("slow")
            self.slow_t = SLOW_TIME
            self.particles.burst(x, y, theme.CYAN, 16, 0.9, colors=[theme.CYAN, theme.WHITE, theme.BLUE])
            self.flash.trigger(theme.CYAN, 0.12)
            self.floaters.add(x, y - 36, "Slow-mo", theme.CYAN, 20, 1.2, 30)
        self.score += pts
        self.score_pop = 1.0
        self.meals.append((item.kind, pts, self.streak if item.kind != SLOW else 0, self.run_time))
        if self.lesson is not None and self.lesson[2] == item.pos:
            self.lesson[1] = min(self.lesson[1], 0.25)       # (it has been understood)
        self._tell("eat", item=item, points=pts, streak=self.streak if item.kind != SLOW else 0)
        if item.kind != SLOW:
            self.unlock("first_fruit")
            if item.kind == GOLD:
                self.unlock("golden")
            if self.streak >= 5:
                self.unlock("streak_5")
            if self.eaten >= 30 and self.mode_name == "Classic":
                self.unlock("classic_30")
            if self.eaten >= 15 and self.maze:
                self.unlock("maze_15")
        label = f"+{pts}" + (f"  x{self.streak}" if item.kind != SLOW and self.streak > 1 else "")
        self.floaters.add(x, y - 14, label, theme.AMBER if item.kind == GOLD else theme.WHITE, 22, 0.9, 50)
        # speed milestones
        level = min(TOP, 1 + self.eaten // 4)
        if level > self.speed_level:
            self.speed_level = level
            self.floaters.add(FIELD.centerx, FIELD.y + 40, "Speed up", theme.GREEN, 20, 1.1, 24)
            self._tell("faster")
            self.hear("sp_faster", 0.8, pan=self._side(), after=0.34)
            self.feel("faster")
        if self.maze and item.kind != SLOW and self.eaten % MAZE_EVERY == 0 and self.incoming is None:
            self._begin_layout_change()

    def _begin_layout_change(self):
        self.stage += 1
        nxt = LAYOUTS[self.stage % len(LAYOUTS)]
        self.incoming = nxt - set(self.body) - {i.pos for i in self.items}
        self.incoming_t = WARN_TIME
        # the old ones go at once: until the new ones are there, only the squares that light up have to be watched
        self._tell("sink", cells=self.obstacles)
        self.obstacles = frozenset()
        self._teach("pots")
        self.hear("sp_warn", 0.9, after=0.12)
        self.feel("warn")
        self.floaters.add(FIELD.centerx, FIELD.centery - 70, "Maze shift", theme.VIOLET, 24, 1.4, 20)

    def _solidify_layout(self):
        # never drop a wall directly in front of the head: keep the next few cells open
        hx, hy = self.body[0]
        safe = {(hx + self.dir[0] * k, hy + self.dir[1] * k) for k in range(1, 5)}
        self._tell("shift", new=self.incoming or frozenset())
        self.obstacles = frozenset(c for c in (self.incoming or ()) if c not in safe and c not in self.body)
        for x, y in self.obstacles:
            px, py = center(x, y)
            self.particles.emit(px, py, 1, theme.VIOLET, speed=(20, 80), life=(0.3, 0.5), size=(3, 5))
        self.incoming = None
        self.set_at = self.run_time
        self.shake.add(0.15)
        self.hear("sp_pots", 1.0)
        self.feel("pots")
        # fruit that ended up inside a wall moves to a free tile
        for it in self.items:
            if it.pos in self.obstacles:
                c = self._free_cell(dice=random.Random(f"moved {self.dice} {self.stage} {it.kind}"))
                if c:
                    it.pos, it.born = c, it.age

    def _die(self, bump_cell, hit: str = "wall"):
        self.dying = True
        self.death_t = 0.0
        self.hit, self.lesson = (bump_cell, hit), None
        self.queue.clear()
        self.soon.clear()
        self.hear(f"sp_{hit}", 1.0, pan=self._side())
        self.hear("sp_leaves", 1.0, pan=self._side() * 0.6, after=sound.LEAVES)
        self.feel("crash")
        self.shake.add(0.8)
        self._tell("bump", cell=bump_cell, hit=hit)
        self.hitstop(0.09)
        self.flash.trigger(theme.RED, 0.3)
        # frozen snapshot of the body for the break-apart animation
        self.death_pts = [center(*c) for c in self.body]
        dur = max(sound.LOST + 0.45, 0.6 + 0.035 * len(self.body))        # (one has seen it all, and heard the door)
        title, said, delay = "Game over", "", min(2.2, dur)
        if self.view is not None:                        # the panel over the floor tells the run first
            (title, said), delay = self.view.hud.finish(), delay + SHOWN
        self.game_over(title=title, subtitle=said, delay=delay, stats=[
            ("Length", len(self.body)), ("Fruit", self.eaten), ("Best streak", f"x{self.best_streak}"), ("Time", story.clock(self.run_time))])
        if not (self._results["new_best"] if self.view is None else self.beaten):                # (if it is the best one, that is told aloud)
            self.hear("sp_lost", 0.9, after=sound.LOST)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.view is not None and not self.view.loaded:
            return                           # the house is still being built: nothing begins before you can see it
        self._sounds(dt)
        self.turn_pop = max(0.0, self.turn_pop - dt * 6)
        self.eat_pop = max(0.0, self.eat_pop - dt * 5)
        self.score_pop = max(0.0, self.score_pop - dt * 3)
        if self.dying:
            self.death_t += dt
            k = int(self.death_t / 0.035)
            done = self._dk
            while done < min(k, len(self.death_pts)):
                x, y = self.death_pts[done]
                c = theme.mix(HEAD_COL, TAIL_COL, done / max(1, len(self.death_pts) - 1))
                self.particles.burst(x, y, c, 5, 0.7, colors=[c, theme.WHITE])
                done += 1
            self._dk = done
            if self.view is not None:
                self._after()
            return
        if self.frozen:
            return
        # eyes and tongue idle animation
        self.blink_t -= dt
        if self.blink_t < -0.12:
            self.blink_t = random.uniform(2.0, 4.5)
        self.tongue_t -= dt
        if self.tongue_t < -0.5:
            self.tongue_t = random.uniform(1.0, 2.4)
        target = math.atan2(self.dir[1], self.dir[0])
        diff = (target - self.head_angle + math.pi) % math.tau - math.pi
        self.head_angle += diff * min(1.0, dt * 22)
        if self._paused():
            return
        self._rest(dt)
        self._read_input()
        if self.resting:
            return                           # (nothing runs out meanwhile)
        eased = dt / EASED if self.slow_t > 0 else dt
        for it in self.items:
            it.age += eased if it.ttl else dt
        for it in list(self.items):
            if it.ttl is not None and it.age >= it.ttl:
                self.items.remove(it)
                self.wasted += it.kind == GOLD
                self._tell("gone", item=it)
                self.hear("sp_gone", 0.8, pan=sound.side(it.pos[0]))
                x, y = center(*it.pos)
                self.particles.burst(x, y, theme.TEXT_DIM, 8, 0.4)
        if self.lesson is not None and not self.view.hud.hushed:
            self.lesson[1] -= dt
            if self.lesson[1] <= 0.0:
                self.lesson = None
        if not self.started:
            return
        self.run_time += dt
        if self.streak_t > 0:
            self.streak_t -= eased
            if self.streak_t <= 0:
                self.streak = 0
        if self.slow_t > 0:
            was = self.interval()
            self.slow_t -= dt
            if self.slow_t <= 0:
                self.acc *= self.interval() / was        # (it is as far on its way as it was, and goes on faster from there)
                self._tell("awake")
                self.hear("sp_awake", 0.9)
                self.feel("awake")
        if self.incoming is not None:
            self.incoming_t -= dt
            if self.incoming_t <= 0:
                self._solidify_layout()
        self.acc += dt
        steps = 0
        while self.acc >= self.interval() and steps < 3 and not self.dying:
            if self.waited < GRACE and self.ahead(self.queue[0] if self.queue else None)[1]:
                self.waited += self.acc - self.interval()                       # there is still a moment to turn away,
                self.acc = self.interval()       # and it isn't made up for afterwards
                break
            self.acc -= self.interval()
            self.waited = 0.0
            self._step()
            steps += 1
        if self.dying:
            self.acc = 0.0

    # ------------------------------------------------------------------ drawing
    def _unwrapped_points(self):
        """Path of the tube in cell units, head first, continuous across wrap seams."""
        p = clamp(self.acc / max(1e-6, self.interval())) if self.started else 0.0
        raw = [self._head_cell_float()]
        raw.extend((float(c[0]), float(c[1])) for c in self.body[1:])
        tx, ty = self.body[-1]
        ox, oy = self.t_old
        if (ox, oy) != (tx, ty):
            # the tail is still sliding out of its old cell (nearest image, so it never sweeps across a wrap seam)
            if abs(tx - ox) > COLS / 2:
                ox += -COLS if tx < ox else COLS
            if abs(ty - oy) > ROWS / 2:
                oy += -ROWS if ty < oy else ROWS
            raw.append((tx + (ox - tx) * (1 - p), ty + (oy - ty) * (1 - p)))
        out = [raw[0]]
        for x, y in raw[1:]:
            px, py = out[-1]
            if x - px > COLS / 2:
                x -= COLS
            elif x - px < -COLS / 2:
                x += COLS
            if y - py > ROWS / 2:
                y -= ROWS
            elif y - py < -ROWS / 2:
                y += ROWS
            out.append((x, y))
        return out

    def _draw_tube(self, surf, pts, ox, oy, first=0):
        n = len(pts)
        px = [(FIELD.x + (x + 0.5) * CELL + ox, FIELD.y + (y + 0.5) * CELL + oy) for x, y in pts]
        radii = []
        for i in range(n):
            tail_k = min(1.0, (n - 1 - i) / 2.0)
            radii.append(BODY_R * (0.72 + 0.28 * tail_k))
        cols = [theme.mix(HEAD_COL, TAIL_COL, i / max(1, n - 1)) for i in range(n)]
        # four passes: dark rim, shaded base, lit face, highlight ridge
        for stage in range(4):
            dx, dy = ((0, 0), (0, 0), (-1.5, -2.0), (-3.5, -4.5))[stage]
            for i in range(n - 1, first - 1, -1):
                col = cols[i]
                if stage == 0:
                    r, c = radii[i] + 2.5, RIM_COL
                elif stage == 1:
                    r, c = radii[i], theme.shade(col, 0.7)
                elif stage == 2:
                    r, c = radii[i] * 0.8, col
                else:
                    r, c = radii[i] * 0.28, theme.mix(col, theme.WHITE, 0.42)
                x, y = px[i][0] + dx, px[i][1] + dy
                if i < n - 1:
                    x2, y2 = px[i + 1][0] + dx, px[i + 1][1] + dy
                    scale = (radii[i + 1] + 2.5) / radii[i + 1] if stage == 0 else (
                        0.8 if stage == 2 else 0.28 if stage == 3 else 1.0)
                    rr = min(r, radii[i + 1] * scale if stage != 0 else radii[i + 1] + 2.5)
                    if abs(x2 - x) + abs(y2 - y) < CELL * 1.6:
                        if abs(x2 - x) >= abs(y2 - y):
                            rect = pygame.Rect(round(min(x, x2)), round(y - rr), round(abs(x2 - x)) + 1, round(rr * 2))
                        else:
                            rect = pygame.Rect(round(x - rr), round(min(y, y2)), round(rr * 2), round(abs(y2 - y)) + 1)
                        surf.fill(c, rect)
                disc = draw.circle_surface(r, c)
                surf.blit(disc, (x - disc.get_width() / 2, y - disc.get_height() / 2))
        return px

    def _draw_head(self, surf, pos):
        x, y = pos
        a = self.head_angle
        fx, fy = math.cos(a), math.sin(a)
        sx, sy = -fy, fx
        pop = 1 + 0.12 * self.eat_pop
        r = 16.5 * pop
        # tongue flick
        if self.tongue_t < 0:
            k = math.sin(clamp(-self.tongue_t / 0.5) * math.pi)
            ln = 14 * k
            tx, ty = x + fx * (r - 2 + ln), y + fy * (r - 2 + ln)
            pygame.draw.line(surf, theme.PINK, (x + fx * (r - 4), y + fy * (r - 4)), (tx, ty), 2)
            for sg in (-1, 1):
                pygame.draw.line(surf, theme.PINK, (tx, ty), (tx + fx * 4 * k + sx * sg * 4 * k, ty + fy * 4 * k + sy * sg * 4 * k), 2)
        disc = draw.circle_surface(r + 2.5, RIM_COL)
        surf.blit(disc, (x - disc.get_width() / 2, y - disc.get_height() / 2))
        disc = draw.circle_surface(r, HEAD_COL)
        surf.blit(disc, (x - disc.get_width() / 2, y - disc.get_height() / 2))
        # snout bump toward the heading
        sn = draw.circle_surface(r * 0.72, HEAD_COL)
        surf.blit(sn, (x + fx * r * 0.35 - sn.get_width() / 2, y + fy * r * 0.35 - sn.get_height() / 2))
        hl = draw.circle_surface(r * 0.4, theme.mix(HEAD_COL, theme.WHITE, 0.45))
        surf.blit(hl, (x - 4 - hl.get_width() / 2, y - 5 - hl.get_height() / 2))
        # eyes look at the nearest fruit
        look = (0.0, 0.0)
        best = 1e9
        for it in self.items:
            ix, iy = center(*it.pos)
            d = math.hypot(ix - x, iy - y)
            if d < best:
                best = d
                look = ((ix - x) / (d or 1), (iy - y) / (d or 1))
        blinking = -0.12 < self.blink_t < 0
        for sg in (-1, 1):
            ex = x + fx * 5 + sx * sg * 8.5
            ey = y + fy * 5 + sy * sg * 8.5
            if blinking:
                pygame.draw.line(surf, RIM_COL, (ex - sx * 4, ey - sy * 4), (ex + sx * 4, ey + sy * 4), 2)
                continue
            pygame.draw.circle(surf, theme.WHITE, (ex, ey), 5.6)
            pygame.draw.circle(surf, (14, 18, 30), (ex + look[0] * 2.2, ey + look[1] * 2.2), 3.0)

    def _draw_item(self, surf, it: Item, ox, oy):
        x, y = center(*it.pos)
        x += ox
        y += oy
        pop = out_back(clamp(it.age / 0.3))
        bob = math.sin(self.time * 4 + it.pos[0]) * 1.5
        if it.kind == APPLE:
            r = 11 * pop
            draw.glow(surf, (x, y), 26, theme.RED, 0.3)
            draw.circle(surf, theme.mix(theme.RED, (60, 0, 20), 0.35), (x, y + bob), r + 1.5)
            draw.circle(surf, theme.mix(theme.RED, theme.PINK, 0.25), (x, y + bob), r)
            draw.circle(surf, theme.mix(theme.RED, theme.WHITE, 0.55), (x - r * 0.35, y + bob - r * 0.35), max(1, r * 0.3))
            pygame.draw.line(surf, theme.GREEN, (x, y + bob - r), (x + 3, y + bob - r - 5), 2)
            leaf = [(x + 3, y + bob - r - 3), (x + 9, y + bob - r - 7), (x + 6, y + bob - r - 1)]
            pygame.draw.polygon(surf, theme.LIME, leaf)
        elif it.kind == GOLD:
            left = (it.ttl or 1) - it.age
            if left < 2.5 and int(self.time * 8) % 2 == 0:
                return
            draw.glow(surf, (x, y), 40, theme.AMBER, 0.45)
            spin = self.time * 1.5
            draw.polygon(surf, theme.AMBER, draw.star_points((x, y + bob), 14 * pop, 6.5 * pop, 5, spin - math.pi / 2),
                         1, theme.WHITE)
            draw.circle(surf, theme.mix(theme.AMBER, theme.WHITE, 0.6), (x, y + bob), 3.5 * pop)
            # countdown ring
            draw.arc(surf, theme.AMBER, (x, y), 19, -math.pi / 2, -math.pi / 2 + math.tau * clamp(left / (it.ttl or 1)), 2)
        else:
            left = (it.ttl or 1) - it.age
            if left < 2.5 and int(self.time * 8) % 2 == 0:
                return
            draw.glow(surf, (x, y), 38, theme.CYAN, 0.4)
            draw.circle(surf, (14, 40, 60), (x, y), 14 * pop)
            draw.circle(surf, theme.CYAN, (x, y), 14 * pop, 2)
            icons.draw_icon(surf, "timer", (x, y), int(18 * pop), theme.WHITE)
            draw.arc(surf, theme.CYAN, (x, y), 19, -math.pi / 2, -math.pi / 2 + math.tau * clamp(left / (it.ttl or 1)), 2)

    def _draw_obstacles(self, surf, cells, ox, oy, warn: float | None = None):
        for x, y in cells:
            rect = pygame.Rect(FIELD.x + x * CELL + ox, FIELD.y + y * CELL + oy, CELL, CELL).inflate(-3, -3)
            if warn is None:
                draw.round_rect(surf, rect, (96, 78, 150), 7, 2, (150, 130, 220))
                draw.round_rect(surf, rect.inflate(-10, -10), (68, 54, 112), 4)
            else:
                a = 60 + 24 * int(4 * (0.5 + 0.5 * math.sin(self.time * 12)))
                draw.round_rect(surf, rect, (*theme.AMBER, a // 4), 7, 2, (*theme.AMBER, a))

    def draw(self, surf):
        ox, oy = self.shake.offset
        surf.blit(draw.vgradient((1280, 720), (12, 26, 32), theme.BG), (0, 0))
        surf.blit(self._field_surf, (FIELD.x - 12 + ox, FIELD.y - 12 + oy))
        # border: deadly walls glow warm, wrap edges glow cool and dashed
        edge = FIELD.move(ox, oy)
        if self.wrap:
            col = theme.mix(theme.CYAN, theme.BG, 0.25)
            pygame.draw.rect(surf, col, edge.inflate(6, 6), 2, border_radius=8)
            for i in range(0, FW, 16):
                a = 90 + int(90 * math.sin(self.time * 4 - i * 0.05))
                for yy in (edge.y - 6, edge.bottom + 4):
                    surf.fill((a // 2, a, a), (edge.x + i, yy, 8, 2), special_flags=pygame.BLEND_ADD)
            for j in range(0, FH, 16):
                a = 90 + int(90 * math.sin(self.time * 4 - j * 0.05))
                for xx in (edge.x - 6, edge.right + 4):
                    surf.fill((a // 2, a, a), (xx, edge.y + j, 2, 8), special_flags=pygame.BLEND_ADD)
        else:
            pygame.draw.rect(surf, theme.mix(theme.RED, theme.BG, 0.35), edge.inflate(6, 6), 3, border_radius=8)
        clip = surf.get_clip()
        surf.set_clip(edge)
        self._draw_obstacles(surf, self.obstacles, ox, oy)
        if self.incoming:
            self._draw_obstacles(surf, self.incoming, ox, oy, warn=1.0)
        for it in self.items:
            self._draw_item(surf, it, ox, oy)
        self._draw_snake(surf, ox, oy)
        surf.set_clip(clip)
        if self.slow_t > 0:
            self._draw_slow_overlay(surf)
        self.draw_fx(surf, (ox, oy))
        self._draw_hud(surf)
        if not self.started:
            self.draw_prompt(surf, "Press an arrow key, or tap the board", FIELD.bottom + 34)
        elif self.resting:
            self.draw_prompt(surf, "Press an arrow key, or tap the board, to go on", FIELD.bottom + 34)

    def _draw_snake(self, surf, ox, oy):
        if self.dying:
            k = int(self.death_t / 0.035)
            pts = self._death_path()
            if k >= len(pts):
                return
            px = self._draw_tube(surf, pts, ox, oy, first=k)
            self._draw_head(surf, px[k])
            return
        pts = self._unwrapped_points()
        offsets = [(0, 0)]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        if min(xs) < -0.5:
            offsets.append((FW, 0))
        if max(xs) > COLS - 0.5:
            offsets.append((-FW, 0))
        if min(ys) < -0.5:
            offsets.append((0, FH))
        if max(ys) > ROWS - 0.5:
            offsets.append((0, -FH))
        for dx, dy in offsets:
            px = self._draw_tube(surf, pts, ox + dx, oy + dy)
            self._draw_head(surf, px[0])

    def _death_path(self):
        if self._dpath is None:
            self._dpath = [((x - FIELD.x) / CELL - 0.5, (y - FIELD.y) / CELL - 0.5) for x, y in self.death_pts]
        return self._dpath

    def _draw_slow_overlay(self, surf):
        if self._slow_tint is None:
            self._slow_tint = _tint((1280, 720), (30, 160, 230))
        self._slow_tint.set_alpha(int(255 * min(1.0, self.slow_t / 0.5)))
        surf.blit(self._slow_tint, (0, 0))

    def _draw_hud(self, surf):
        # shared side panels: title and controls on the left, stat tiles on the right
        self.draw_side_panels(surf, FIELD, stats=[("Length", len(self.body)), ("Speed", self.speed_level),
                                                  ("Streak", f"x{self.streak}" if self.streak > 1 else "-")])
        draw_vtext(surf, self.mode_name, (FIELD.x, 36), 14, theme.TEXT_DIM, anchor="midleft", weight=1.1)
        # streak window bar and slow-mo timer, centred above the board
        cx = FIELD.centerx
        if self.streak > 1:
            w = 160
            bar = pygame.Rect(0, 0, w, 6)
            bar.center = (cx - 130, 36)
            draw.round_rect(surf, bar, theme.SURFACE_3, 3)
            fill = int(w * clamp(self.streak_t / STREAK_WINDOW))
            if fill > 2:
                draw.round_rect(surf, (bar.x, bar.y, fill, 6), theme.AMBER, 3)
            draw_vtext(surf, f"Streak x{self.streak}", (bar.x - 14, 36), 14, theme.AMBER, anchor="midright", weight=1.1)
        if self.slow_t > 0:
            draw_vtext(surf, f"Slow-mo {self.slow_t:0.1f}", (FIELD.right - 4, 36), 14, theme.CYAN, anchor="midright",
                       weight=1.1)
        if self.maze and self.incoming is not None:
            draw_vtext(surf, f"Maze shift {max(0.0, self.incoming_t):0.1f}", (cx + 40, 36), 14, theme.AMBER,
                       anchor="midleft", weight=1.1)


def _tint(size, color):
    """Soft edge tint used while time is slowed."""
    s = pygame.Surface(size, pygame.SRCALPHA)
    vig = draw.vignette(size, 150).copy()
    vig.fill((*color, 255), special_flags=pygame.BLEND_RGB_MAX)
    s.blit(vig, (0, 0))
    return s

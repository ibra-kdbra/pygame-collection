"""Measure Serpent: how far players of different strength get, what ends a run, how often a turn comes too late, and what the modes are worth.

    python tools/serpent_playtest.py                                  # every part, on every core
    python tools/serpent_playtest.py --only runs,late --out report.md # the parts are listed under --help

Four made-up players play the game itself, frame by frame. They see where the next fruit lies, think of a way there, and press a key at
every corner. They aim at the moment when its head is seen at the corner, and nobody hits that exactly. They slip, notice it, and need a
moment until they know what to do next, and the serpent doesn't wait for them. Good ones look whether there is a way out behind the fruit.
How quick and how exact each of them is, is assumed: what counts is one number against another.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache, partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")      # (else nothing but force stops it)

FPS = 60
COLS, ROWS = 28, 18
DIRS = ((1, 0), (0, 1), (-1, 0), (0, -1))
NAMES = {(-1, 0): "left", (1, 0): "right", (0, -1): "up", (0, 1): "down"}
MODES = ("Classic", "Wrap", "Maze")

# ``react``: seconds from seeing something new to knowing what to do about it. ``lead``: how long before its head is seen at a corner they
# aim to press, as a share of a step (half a step is the middle of the time in which the game takes it), and ``aim``: how far off they are, in
# seconds (one standard deviation). ``key``: seconds between two keys. ``care``: how often they look whether there is a way out behind a fruit, and
# ``ahead``: whether they know where to go after it. ``learnt``: how much of the time that a swipe or a tap takes they allow for. ``slip``: how many corners get the wrong key, and ``check``: how soon that is noticed.
PLAYERS = {
    "expert": dict(react=0.21, lead=0.50, aim=0.020, key=0.055, care=1.0, ahead=1.0, learnt=0.8, slip=0.002, check=0.12),
    "average": dict(react=0.27, lead=0.40, aim=0.032, key=0.085, care=0.85, ahead=0.9, learnt=0.6, slip=0.006, check=0.16),
    "novice": dict(react=0.35, lead=0.28, aim=0.046, key=0.120, care=0.5, ahead=0.6, learnt=0.4, slip=0.014, check=0.21),
    "first time": dict(react=0.47, lead=0.18, aim=0.066, key=0.170, care=0.15, ahead=0.3, learnt=0.2, slip=0.030, check=0.28),
}
OWN = dict(react=0.12, aim=0.16, key=0.12)  # how much two players of a kind differ (a factor, one standard deviation of its logarithm)
MARGIN = 1                                  # steps that they leave themselves where the end of its tail is only just out of the way
LONG = 1800.0                               # seconds after which a run is long enough


def person(kind: str, seed, **other) -> dict:
    """Somebody of this kind. No two of them are quite alike."""
    rnd = random.Random(f"person {kind} {seed}")
    return {**PLAYERS[kind], **{k: PLAYERS[kind][k] * rnd.lognormvariate(0.0, sd) for k, sd in OWN.items()}, **other}


# ---------------------------------------------------------------- the floor, as numbers
@lru_cache(maxsize=2)
def beside(wrap: bool) -> list:
    """For every cell its neighbours: [(cell, which way), ...]."""
    out = []
    for y in range(ROWS):
        for x in range(COLS):
            some = []
            for k, (dx, dy) in enumerate(DIRS):
                a, b = x + dx, y + dy
                if wrap:
                    a, b = a % COLS, b % ROWS
                elif not (0 <= a < COLS and 0 <= b < ROWS):
                    continue
                some.append((b * COLS + a, k))
            out.append(some)
    return out


def num(c) -> int:
    return c[1] * COLS + c[0]


class Mind:
    """Where to go."""

    def __init__(self, g, player: dict, seed):
        self.__dict__.update(player)
        self.g, self.rnd = g, random.Random(f"mind {seed}")
        self.next = beside(g.wrap)

    def walls(self) -> dict:
        """cell -> the step from which on it is free (a big number: never)."""
        g = self.g
        n, more = len(g.body), g.grow
        full = {num(c): n - i + more for i, c in enumerate(g.body)}
        for c in g.obstacles:
            full[num(c)] = 99999
        if g.incoming:
            for c in g.incoming:
                full[num(c)] = 99999
        return full

    def way(self, goals: dict, full: dict, exact: bool):
        """The shortest way to one of these cells, straight on where that makes no difference: [(cell, which way it was entered), ...]."""
        g = self.g
        head, face = num(g.body[0]), DIRS.index(g.dir)
        came = {head: None}
        row = [(head, face)]
        steps = 0
        while row:
            steps += 1
            new = []
            for cell, way in row:
                for c, k in sorted(self.next[cell], key=lambda o: o[1] != way):
                    if c in came or (steps == 1 and k == (face + 2) % 4):
                        continue
                    free = full.get(c)
                    if free is not None and (free + MARGIN > steps or not exact and free > 3):
                        continue
                    came[c] = (cell, way)
                    if c in goals:
                        out = [(c, k)]
                        at = came[c]
                        while at is not None and at[0] != head:
                            out.append(at)
                            at = came[at[0]]
                        return out[::-1]
                    new.append((c, k))
            row = new
        return None

    def room(self, start: int, full, tail: int, need: int) -> int:
        """How many free cells can be reached from there: enough, if the end of its tail is beside one of them."""
        seen, todo = {start}, [start]
        while todo and len(seen) < need:
            for c, _k in self.next[todo.pop()]:
                if c == tail:
                    return need
                if c not in seen and c not in full:
                    seen.add(c)
                    todo.append(c)
        return len(seen)

    def safe(self, path: list) -> bool:
        """Whether there is a way out once it has gone there."""
        g = self.g
        n = len(g.body) + 1
        cells = [c for c, _k in path[::-1]] + [num(c) for c in g.body]
        after = cells[:n]
        full = set(after) | {num(c) for c in g.obstacles} | {num(c) for c in g.incoming or ()}
        return max((self.room(c, full, after[-1], min(n + 4, 200)) for c, _k in self.next[after[0]] if c not in full or c == after[-1]), default=0) >= min(n + 4, 200)

    def plan(self) -> list:
        """The way from here on: [(cell, which way it is entered), ...]."""
        from arcadium.games.serpent import game as R

        g, full = self.g, self.walls()
        head, face = num(g.body[0]), DIRS.index(g.dir)
        careful = self.rnd.random() < self.care
        pace, goals = g.interval(), {}
        for it in g.items:
            goals[num(it.pos)] = it
        best = None
        gold = next((i for i in g.items if i.kind == R.GOLD), None)
        for some in ([gold] if gold else [], [i for i in g.items if i.kind != R.GOLD]):
            path = self.way({num(i.pos): i for i in some}, full, careful) if some else None
            if path is None:
                continue
            if some == [gold] and len(path) * pace > (gold.ttl - gold.age) * 0.92:
                continue                                    # (that will be gone by then)
            if careful and not self.safe(path):
                best = best or None
                continue
            best = path
            break
        if best is None and not careful:
            best = self.way(goals, full, False)
        if best is None:
            return self.wait(full, head, face)
        return best + self.onwards(best, full)

    def onwards(self, path: list, full: dict) -> list:
        """What comes after the fruit: straight on, unless there is something in the way. Whoever doesn't think of it goes straight on."""
        cell, k = path[-1]
        taken = {c for c, _k in path} | {c for c, free in full.items() if free + MARGIN + 2 > len(path)}            # (it will have grown)
        out, turn = [], self.rnd.random() < self.ahead
        for i in range(7):
            there = dict((w, c) for c, w in self.next[cell])
            free = [w for w in (k, (k + 1) % 4, (k + 3) % 4) if w in there and there[w] not in taken]
            if k in free and (i or not turn or self._far(cell, k, taken) > 4):
                pass
            elif turn and free:
                k = max(free, key=lambda w: self._far(cell, w, taken))
            elif k not in there:
                break
            cell = there[k]
            taken.add(cell)
            out.append((cell, k))
        return out

    def _far(self, cell: int, k: int, taken) -> int:
        n = 0
        while n < 9:
            cell = next((c for c, w in self.next[cell] if w == k), None)
            if cell is None or cell in taken:
                break
            n += 1
        return n

    def wait(self, full: dict, head: int, face: int) -> list:
        """There is no good way to the fruit now: go where there is the most room, and along its own body, so that little is cut off."""
        g, out = self.g, []
        cells = [num(c) for c in g.body]
        rocks = {num(c) for c in g.obstacles} | {num(c) for c in g.incoming or ()}
        for _ in range(6):
            n, best = len(g.body), None
            body = set(cells[:n - 1]) | rocks
            for c, k in self.next[cells[0]]:
                if k == (face + 2) % 4 or c in body:
                    continue
                room = self.room(c, body | {c}, cells[n - 1], min(n + 6, 220))
                close = sum(o in body for o, _w in self.next[c]) + 4 - len(self.next[c])
                mark = room + 1.5 * close + (0.8 if k == face else 0.0)
                if best is None or mark > best[0]:
                    best = mark, c, k
            if best is None:
                break
            _m, c, face = best
            cells.insert(0, c)
            out.append((c, face))
        return out


# ---------------------------------------------------------------- the game, without its picture
_APP: dict = {}
BARE = ("_sounds", "hear", "feel", "_tell", "_paused")       # what the rules can do without


def app():
    if not _APP:
        from arcadium.app import App
        from arcadium.core.storage import Storage

        _APP["app"] = a = App(headless=True, audio=False, storage=Storage(memory=True))
        a.storage.game("serpent")["seen_help"] = True
    return _APP["app"]


def _nothing(*_a, **_k) -> None:
    pass


def seat(mode: str, seed, real: bool = False):
    """The game, about to begin. Unless ``real``, what is only seen or heard is left out, and nobody looks at the keyboard."""
    from arcadium.games.base import by_id

    a = app()
    if a.current_game is not None:
        a.back_to_hub()
    a.input.release_all()                       # (whoever played before may have kept a key down)
    saved = a.storage.game("serpent")
    for k in [k for k in saved if k.startswith("best")]:
        del saved[k]
    a.launch(by_id("serpent"), mode)
    g = a.current_game
    g.dice, g.fallen = random.Random(f"fruit {seed}").getrandbits(32), 0
    g.items.clear()
    g._spawn_apple()
    if real:
        g.draw = _nothing                       # (nobody looks)
        a.step(5)
    else:
        for name in BARE:
            setattr(g, name, _nothing)
        g.shake.add = g.particles.burst = g.particles.emit = g.floaters.add = g.flash.trigger = _nothing
    return g


# ---------------------------------------------------------------- hands
class Keys:
    """Somebody at the keyboard or with a gamepad's cross: what they mean to press, and when. ``todo``: [when, which way, for which corner]."""

    lag = 0.0                                   # seconds from the hand's decision until the game hears of it

    def __init__(self, g, player: dict, seed):
        self.__dict__.update(player)
        self.g, self.mind, self.rnd = g, Mind(g, player, seed), random.Random(f"hands {seed}")
        self.now, self.todo, self.pressed = 0.0, [], []
        self.path: list = []                    # where it is meant to go from its head on
        self.think_at = self.react * 1.4        # when the next plan is made (None: nothing new to think about)
        self.last = self.did = -9.0             # when the last key is meant to be pressed, and when one was
        self.steps, self.there = g.steps, [(i.kind, i.pos) for i in g.items]
        self.doubt = None                       # a corner that was passed while the key for it was still on its way
        self.count = dict(turns=0, ok=0, saved=0, late=0, early=0, slips=0, fixed=0, plans=0)
        self.aimed: set = set()                 # corners that a key is meant for already
        self.turned: dict = {}                  # corner -> how it is meant to be passed, until it is known how that went

    # ------------------------------------------------------------ deciding
    def news(self, k: float = 1.0) -> None:
        """Something is different from what was expected: it takes a moment until there is a new plan."""
        at = self.now + self.react * k * self.rnd.lognormvariate(0.0, 0.18)
        self.think_at = at if self.think_at is None else min(self.think_at, at)

    def decide(self) -> None:
        self.count["plans"] += 1
        self.think_at = None
        self.path = self.mind.plan()
        self.todo = []
        if not self.g.started:
            if self.path:
                self.todo = [[self.now, self.path[0][1], None]]
            return
        face, entry = DIRS.index(self.g.dir), self.g.acc / self.g.interval()
        self.aimed.clear()
        self.last = self.did                    # (what was meant before doesn't count any more)
        self.corners(face, entry)

    def corners(self, face: int, entry: float) -> None:
        """When to press for the corners that are near: the game takes a turn while the cell that its head is about to reach is the corner."""
        pace, at = self.g.interval(), self.now - entry * self.g.interval()         # (since then it has been on its way into the cell where the rules have it)
        cell = num(self.g.body[0])
        for i, (c, k) in enumerate(self.path[:4]):
            if k != face and (cell, k) not in self.aimed:
                self.aimed.add((cell, k))
                self.meet(cell, k, face, at + (i + 1) * pace, pace)                # (its head is seen there at the end of that step)
            cell, face = c, k

    def meet(self, cell: int, k: int, face: int, seen: float, pace: float) -> None:
        """One corner: which key, and when."""
        when = seen - self.lead * pace + self.rnd.gauss(0.0, self.aim) + self.lag
        when = max(when, self.now + self.lag, self.last + self.key)
        self.last = when
        self.count["turns"] += 1
        self.turned[cell] = k
        if self.rnd.random() < self.slip:
            self.count["slips"] += 1
            self.todo.append([when, (k + 2) % 4, cell])
            when += self.check * self.rnd.lognormvariate(0.0, 0.25)
            self.last = when
        self.todo.append([when, k, cell])

    def back(self) -> None:
        """Back from a pause: where was I?"""
        self.path, self.turned, self.doubt, self.todo = [], {}, None, []
        self.think_at = self.now + 0.15 + self.react * 1.5 * self.rnd.lognormvariate(0.0, 0.2)

    # ------------------------------------------------------------ one frame
    def frame(self, dt: float) -> None:
        g = self.g
        if g.resting and self.think_at is None and not self.todo:
            self.todo.append([self.now, self.path[0][1] if self.path else DIRS.index(g.dir), None])            # (it waits for somebody to steer)
        if g.steps != self.steps:
            for _ in range(g.steps - self.steps):
                self.stepped()
            self.steps = g.steps
        elif self.doubt and not any(t[2] == self.doubt[0] for t in self.todo):
            was, want, meant = self.doubt       # the key has come: was it still in time?
            self.doubt = None
            if num(g.body[0]) == meant:
                self.count["saved"] += 1
                self.goes_on(want)
            else:
                self.count["late"] += 1
                self.astray()
        there = [(i.kind, i.pos) for i in g.items]
        if there != self.there:                 # something has come, or is gone
            self.there = there
            self.news()
        self.now += dt
        if self.think_at is not None and self.now >= self.think_at:
            self.decide()
        due = [t for t in self.todo if t[0] <= self.now]
        if due:
            self.todo = [t for t in self.todo if t[0] > self.now]
            due.sort(key=lambda t: t[0])
            self.did = due[-1][0]
        self.pressed = [t[1] for t in due]

    def stepped(self) -> None:
        """It has reached the next cell. Is that the one that was meant?"""
        g = self.g
        if self.doubt:                          # (a whole step too late)
            self.count["late"] += 1
            self.astray()
            return
        here, was = num(g.body[0]), num(g.body[1])
        meant = self.path.pop(0) if self.path else None
        want = self.turned.pop(was, None)
        way = DIRS.index(g.dir)
        if want is not None and (want == way or not any(t[2] == was for t in self.todo)):
            self.count["ok" if want == way else "late"] += 1
        if meant is None or meant[0] != here:
            if want is not None and want != way and meant is not None and any(t[2] == was for t in self.todo):
                self.doubt = was, want, meant[0]                                                   # (the key is only just coming: nobody has noticed yet)
                return
            if want is None and meant is not None:
                self.count["early"] += 1
            self.astray()
            return
        self.goes_on(way)

    def astray(self) -> None:
        """It isn't where it was meant to be. The fingers go on for a moment."""
        self.path, self.turned, self.doubt = [], {}, None
        self.todo = [t for t in self.todo if t[0] < self.now + self.react * 0.7]
        self.news()

    def goes_on(self, way: int) -> None:
        g = self.g
        if self.think_at is None and len(self.path) * g.interval() < self.react * 1.7:
            self.news()                                                                             # (it is time to think about what comes then)
        if self.path and self.think_at is None or len(self.path) > 1:
            self.corners(way, g.acc / g.interval())


def held(g, h):
    """What the game does with the keys of one frame, without a keyboard."""
    def read():
        for k in h.pressed:
            g._steer(DIRS[k])
    return read


class Finger(Keys):
    """A finger on the glass: a swipe for every corner. The game hears of it once the finger has gone far enough."""

    pause = 1.5                                 # how much longer it takes between two of them, than with keys
    takes = 0.045                               # seconds from when they begin until the game has heard of it

    def __init__(self, g, player: dict, seed):
        super().__init__(g, player, seed)
        self.key *= self.pause
        self.speed = 1900.0 * self.rnd.lognormvariate(0.0, 0.25)              # of a finger that is under way, in the classic window's pixels a second (a phone is 1280 of them wide)
        self.moves: list = []                   # [when it began, which way, where, what the game knows of it]

    def frame(self, dt: float) -> None:
        super().frame(dt)
        for k in self.pressed:                  # (they have learnt to begin a little earlier than with a key, but not by all of it)
            self.moves.append(self.move(self.now - self.takes * self.learnt, k))
        self.pressed = []

    def move(self, begun: float, k: int) -> list:
        at = 640 + self.rnd.gauss(0, 60), 400 + self.rnd.gauss(0, 60)
        return [begun, k, at, None]

    def hear(self) -> None:
        """What the game is told in this frame."""
        from arcadium.games.serpent.game import Pointer

        for m in list(self.moves):
            begun, k, (x, y), finger = m
            if finger is None:
                finger = m[3] = Pointer((x, y))
            t, (dx, dy) = self.now - begun, DIRS[k]
            far = self.speed * (t * t / 0.08 if t < 0.04 else t - 0.02)       # (it takes 40 milliseconds to get going)
            at = x + dx * far + dy * far * 0.12, y + dy * far + dx * far * 0.12
            if t < 0.10:
                self.g._drag(finger, at)
            else:
                self.g._let_go(finger, at)
                self.moves.remove(m)


class Tap(Finger):
    """A tap beside its head. It counts as soon as it is known that it won't be a swipe."""

    pause, takes = 2.2, 0.05

    def move(self, begun: float, k: int) -> list:
        from arcadium.games.serpent.game import center

        (hx, hy), (dx, dy), far = center(*self.g._head_cell_float()), DIRS[k], self.rnd.gauss(130, 25)
        at = hx + dx * far + self.rnd.gauss(0, 24), hy + dy * far + self.rnd.gauss(0, 24)
        return [begun + self.takes, k, at, None]

    def hear(self) -> None:
        from arcadium.games.serpent.game import Pointer

        for m in [m for m in self.moves if m[0] <= self.now]:
            self.g._tap(Pointer(m[2]))
            self.moves.remove(m)


class Mouse(Tap):
    """A click beside its head, which counts at once. But the hand has to go there first."""

    pause, takes = 3.0, 0.0


def handed(g, h):
    """The same for a finger or the mouse."""
    def read():
        if not g.started and h.moves:
            g._steer(DIRS[h.moves.pop(0)[1]])
            h.moves.clear()
        h.hear()
    return read


class OldTap(Tap):
    """As it was: a tap counted when the finger left the glass,"""

    takes = 0.085


class OldMouse(Mouse):
    """and a click when the button came up again."""

    takes = 0.080


WITH = {"keys": Keys, "swipes": Finger, "taps": Tap, "mouse": Mouse, "taps, as it was": OldTap, "mouse, as it was": OldMouse}


# ---------------------------------------------------------------- one run
def play(player: dict, mode: str, seed, fps: float = FPS, change=None, hands=Keys, real: bool = False, most: float = LONG, stop: bool = False) -> dict:
    """One run from the first step to the last. ``change(g)`` may make the game another one first. ``real``: with the real keyboard's
    events, through the whole program. ``stop``: they pause once, somewhere, and look at something else for a while."""
    from arcadium.games.serpent import game as R
    from arcadium.games.serpent import story

    g = seat(mode, seed, real)
    if change is not None:
        change(g)
    h, dt = hands(g, player, seed), 1.0 / fps
    if not real:
        g._read_input = (handed if isinstance(h, Finger) else held)(g, h)
    maps, broke, streak, was_slow, paused = 0, [], 0, False, None
    when = random.Random(f"pause {seed}").randint(6, 30) if stop else 999
    while not g.dying and g.run_time < most:
        h.frame(dt)
        if real:
            _type(g, h)
            g.app.step(1, dt)
        else:
            g.update(dt)
        if g.eaten >= when and paused is None and h.think_at is None and not g.queue:
            paused = g.run_time
            g.resume()
            h.back()
        if g.incoming is not None and maps == g.stage - 1:
            maps = g.stage
            h.news()
        if streak > 0 and g.streak == 0:
            broke.append(g.slow_t > 0 or was_slow)
        streak, was_slow = g.streak, g.slow_t > 0
    out = dict(eaten=g.eaten, score=g.score, time=round(g.run_time, 2), length=len(g.body), golds=g.golds, wasted=g.wasted, streak=g.best_streak, steps=g.steps, maps=g.stage,
               slow=sum(m[0] == R.SLOW for m in g.meals), gold_points=sum(m[1] for m in g.meals if m[0] == R.GOLD), broke=len(broke), broke_slow=sum(broke), at=[round(m[3], 1) for m in g.meals], after=None if paused is None or not g.dying else round(g.run_time - paused, 2), **h.count)
    if not g.dying:
        return {**out, "hit": "", "open": False, "missed": None, "fresh": False}
    ways = story.ways(g)
    need = min(story.ENOUGH, len(g.body) + 2)
    good = {DIRS.index(d) for d, cells in ways if cells >= need}
    # how much later would the key have come that saves it?
    t = min((t for t, k, _c in h.todo if k in good), default=None)
    fast = None if t is None else round(t - h.now, 4)
    return {**out, "hit": g.hit[1], "open": bool(good), "missed": fast, "fresh": g.hit[1] == "pot" and g.run_time - g.set_at < story.FRESH}


def _type(g, h) -> None:
    """What the hands do, as a keyboard says it."""
    import pygame

    for k in h.pressed:
        key = getattr(pygame, f"K_{NAMES[DIRS[k]].upper()}")
        for kind in (pygame.KEYDOWN, pygame.KEYUP):
            pygame.event.post(pygame.event.Event(kind, key=key, mod=0, unicode="", scancode=0))


# ---------------------------------------------------------------- the game with other rules
FIFTH = ((13, 0, 2, 5), (3, 6, 6, 1), (3, 7, 1, 2), (20, 4, 5, 1))                                            # the fifth set of pots as it was


def rules(g, fifth=None, patches=(), **other) -> None:
    """Every run begins with the game's own rules (a process plays many), and ``other`` ones only if it is told so."""
    from arcadium.games.serpent import game as R
    from arcadium.games.serpent import layouts as L

    if not _KEPT:
        _KEPT.update({k: getattr(R, k) for k in ("GRACE", "EASED", "SWIPE")}, fifth=R.LAYOUTS[4])
        raw, L._RAW[4] = L._RAW[4], dict(rects=FIFTH, mirror=True)
        _KEPT["old fifth"] = L._build()[4]
        L._RAW[4] = raw
    for k in ("GRACE", "EASED", "SWIPE"):
        setattr(R, k, other.get(k, _KEPT[k]))
    R.LAYOUTS[4] = _KEPT["old fifth" if fifth else "fifth"]
    for patch in patches:
        patch(g)


_KEPT: dict = {}


def final(g) -> None:
    """A wrong key can't be taken back."""
    queue = g._queue_dir
    g._queue_dir = lambda d: False if g.queue and (d[0] + g.queue[-1][0], d[1] + g.queue[-1][1]) == (0, 0) else queue(d)


def stays(g) -> None:
    """The old pots stand until the new ones are there."""
    begin = g._begin_layout_change

    def change():
        old = g.obstacles
        begin()
        g.obstacles = old
    g._begin_layout_change = change


def rushes(g) -> None:
    """After a pause it goes on at once."""
    g.resume = _nothing


def turns_back(seconds: float, g) -> None:
    """A game that takes a turn at a corner which its head has passed only just now."""
    queue = g._queue_dir

    def late(d):
        ref = g.queue[-1] if g.queue else g.dir
        across = d != ref and (d[0] + ref[0], d[1] + ref[1]) != (0, 0)
        if across and not g.queue and g.steps and g.acc < seconds and len(g.body) > 3 and not (g.meals and g.meals[-1][3] > g.run_time - g.acc - 0.02):
            x, y = g.body[1][0] + d[0], g.body[1][1] + d[1]
            if g.wrap:
                x, y = x % COLS, y % ROWS
            if 0 <= x < COLS and 0 <= y < ROWS and (x, y) not in g.obstacles and (x, y) not in g.body:
                g.body.pop(0)
                if g.goes:
                    g.body.append(g.left.popleft())
                else:
                    g.grow += 1
                g.steps -= 1
                g.queue.append(d)
                g._step()
                return True
        return queue(d)
    g._queue_dir = late


BEFORE = dict(GRACE=0.0, EASED=1.0, fifth=True, patches=(final, stays, rushes))


# ---------------------------------------------------------------- what is measured
PARTS = ("runs", "grace", "late", "slips", "rolls", "snail", "hands", "pause", "frames", "maps", "check")
GRACES = (0.0, 0.04, 0.08, 0.12)


def _alone() -> None:
    """Whoever asked for this is gone: then nobody needs it any more."""
    if os.getppid() == 1:
        os._exit(1)


def one(job):
    """One job for one core: (part, a dict that says which, other rules, how to play)."""
    _alone()
    part, tag, other, how = job
    how = dict(how)
    who, mode, seed = tag["who"], tag["mode"], tag["seed"]
    hands, player = WITH[how.pop("hands", "keys")], person(who, seed)
    if part == "check":
        bare, same = (play(player, mode, seed, change=partial(rules, **other), hands=hands, real=real, **how) for real in (False, True))
        return part, [{**tag, "same": bare == same, "eaten": bare["eaten"]}]
    return part, [{**tag, **play(player, mode, seed, change=partial(rules, **other), hands=hands, **how)}]


def jobs(parts, n: int) -> list:
    out = []

    def add(part, runs, other=None, modes=("Classic",), who=tuple(PLAYERS), how=None, **tag):
        out.extend((part, dict(who=w, mode=m, seed=s, **tag), other or {}, how or {}) for m in modes for w in who for s in range(max(1, int(runs))))

    if "runs" in parts:
        add("runs", n, modes=MODES, rule="now")
        add("runs", n, BEFORE, modes=MODES, rule="before")
    if "grace" in parts:
        for t in GRACES:
            add("grace", n / 2, dict(GRACE=t), rule=t)
    if "late" in parts:
        for t in (0.0, 0.02, 0.03, 0.05):
            add("late", n / 4, dict(patches=(partial(turns_back, t),)), modes=("Classic", "Wrap"), rule=t)
    if "slips" in parts:
        for name, other in (("taken back", {}), ("kept", dict(patches=(final,)))):
            add("slips", n / 2, other, rule=name)
    if "snail" in parts:
        for name, other in (("everything is slow", {}), ("only the serpent", dict(EASED=1.0))):
            add("snail", n / 2, other, rule=name)
    if "hands" in parts:
        for name in WITH:
            add("hands", n / 3, how=dict(hands=name), by=name)
        for px in (24, 16):
            add("hands", n / 3, dict(SWIPE=px), how=dict(hands="swipes"), by=f"swipes of {px} pixels")
    if "pause" in parts:
        for name, other in (("waits", {}), ("goes on at once", dict(patches=(rushes,)))):
            add("pause", n, other, how=dict(stop=True), rule=name)
    if "frames" in parts:
        for f in (30, 60, 144):
            add("frames", n / 2, how=dict(fps=float(f)), fps=f)
    if "maps" in parts:
        for name, other in (("now", {}), ("old pots stay", dict(patches=(stays,))), ("old fifth set", dict(fifth=True)), ("both as before", dict(fifth=True, patches=(stays,)))):
            add("maps", n, other, modes=("Maze",), who=("expert", "average", "novice"), rule=name)
    if "check" in parts:
        add("check", 2, modes=MODES)
        add("check", 1, modes=("Classic",), how=dict(fps=144.0))
    return out


def rolls(n: int) -> list:
    """Two fingers roll over two keys for a narrow turn, through the real program: how often does it get both of them? [gap, pictures a second, in order?, how many of 100]."""
    import pygame

    out = []
    for order in (True, False):
        for fps in (30, 60, 144):
            for gap in (0.020, 0.035, 0.050):
                rnd, good = random.Random(f"rolls {fps} {gap}"), 0
                g = seat("Wrap", 1, real=True)
                rules(g)
                g._spawn_apple = g._maybe_spawn_bonus = _nothing
                g.items.clear()
                g._begin((1, 0))
                if not order:                   # (as it was: it asked for left, right, up and down, one after the other)
                    handle = g.handle
                    g.handle = lambda e, g=g, handle=handle: (handle(e), g.asked.clear())
                for i in range(n):
                    g._begin(DIRS[i % 4])       # (from every side)
                    g.queue.clear()
                    g.acc = 0.0
                    first, then = rnd.choice([(i + 1) % 4, (i + 3) % 4]), (i + 2) % 4
                    at = [rnd.uniform(0.0, 0.1), 0.0]
                    at[1] = at[0] + max(0.004, rnd.gauss(gap, gap * 0.25))
                    t, keys = 0.0, [first, then]
                    for _f in range(int(0.45 * fps)):
                        t += 1 / fps
                        while at and at[0] <= t:
                            key = getattr(pygame, f"K_{NAMES[DIRS[keys.pop(0)]].upper()}")
                            at.pop(0)
                            for kind in (pygame.KEYDOWN, pygame.KEYUP):
                                pygame.event.post(pygame.event.Event(kind, key=key, mod=0, unicode="", scancode=0))
                        g.app.step(1, 1 / fps)
                    good += DIRS.index(g.dir) == then
                out.append(dict(gap=gap, fps=fps, order=order, good=100.0 * good / n))
    return out


def measure(args) -> dict:
    parts = args.only.split(",") if args.only else list(PARTS)
    out: dict = {}
    with ProcessPoolExecutor(args.jobs) as pool:
        two = pool.submit(rolls, 300) if "rolls" in parts else None
        for part, some in pool.map(one, jobs(parts, args.runs), chunksize=8):
            out.setdefault(part, []).extend(some)
        if two is not None:
            out["rolls"] = two.result()
    return out


# ---------------------------------------------------------------- the report
def _table(head: list, rows: list) -> str:
    return "\n".join(["| " + " | ".join(map(str, r)) + " |" for r in (head, ["---"] * len(head), *rows)]) + "\n"


def _mean(v) -> float:
    v = list(v)
    return sum(v) / max(1, len(v))


def _share(v, k: float):
    v = sorted(v)
    return v[min(len(v) - 1, int(k * len(v)))] if v else 0


def _spread(v, form="{:.0f}") -> str:
    v = list(v)
    return " / ".join(form.format(_share(v, k)) for k in (0.1, 0.5, 0.9))


def _pct(v) -> str:
    return f"{_mean(v):.0%}"


def _of(rows, **tag) -> list:
    return [r for r in rows if all(r[k] == v for k, v in tag.items())]


def _off(rows, *what) -> str:
    """So many of every hundred corners."""
    return f"{100 * sum(r[w] for r in rows for w in what) / max(1, sum(r['turns'] for r in rows)):.1f}"


def _hazard(rows, size: int, most: int) -> list[str]:
    """Of a hundred fruits that somebody reaches, at how many the run ends, for the first ``size``, the next ones and so on."""
    alive, over = [0] * (most + 1), [0] * (most + 1)
    for r in rows:
        for n in range(r["eaten"] + 1):
            alive[min(most, n // size)] += 1
        if r["hit"]:
            over[min(most, r["eaten"] // size)] += 1
    return [f"{100 * o / a:.1f}" if a >= 60 else "-" for a, o in zip(alive, over, strict=True)]


def report(res: dict, args) -> str:
    out = ["# Serpent: what made-up players measured\n",
           f"Made by `python tools/serpent_playtest.py --runs {args.runs}`. Three numbers beside each other are the run of the worst ten of a hundred, the one in the middle, and the one of the best ten.\n"]

    def part(title, *text):
        out.extend([f"## {title}\n", *text])

    if "runs" in res:
        rows = res["runs"]
        part("How far they get", _table(["Player", "Mode", "Fruits", "before", "Seconds", "Points", "before", "Length"], [
            [w, m, _spread(r["eaten"] for r in now), _spread(r["eaten"] for r in old), _spread(r["time"] for r in now), _spread((r["score"] for r in now), "{:,.0f}"), _spread((r["score"] for r in old), "{:,.0f}"), _spread(r["length"] for r in now)]
            for w in PLAYERS for m in MODES for now, old in [(_of(rows, who=w, mode=m, rule="now"), _of(rows, who=w, mode=m, rule="before"))]]))
        part("What ends a run", "Of 100 runs. *A way was open*: turning would have saved it.\n", _table(["Player", "Mode", "Edge", "before", "Pot", "before", "Itself", "before", "A way was open", "before"], [
            [w, m, *(x for hit in ("wall", "pot", "body") for x in (_pct(r["hit"] == hit for r in now), _pct(r["hit"] == hit for r in old))), _pct(r["open"] for r in now), _pct(r["open"] for r in old)]
            for w in PLAYERS for m in MODES for now, old in [(_of(rows, who=w, mode=m, rule="now"), _of(rows, who=w, mode=m, rule="before"))]]))
        part("How hard each speed is", "Of 100 fruits that somebody reaches at this speed, at how many the run ends before the next. The last column is from the 32nd fruit on.\n",
             _table(["Player", "Mode", *(f"Speed {i}" for i in range(1, 9)), "32nd on"], [[w, m, *_hazard(_of(rows, who=w, mode=m, rule="now"), 4, 8)] for w in PLAYERS for m in MODES]))
        part("Corners", "Of 100 corners, how many are turned one cell too late or too early.\n", _table(["Player", "Mode", "Too late", "Too early"], [
            [w, m, _off(now, "late"), _off(now, "early")] for w in PLAYERS for m in MODES for now in [_of(rows, who=w, mode=m, rule="now")]]))
        part("Trophies", "Of 100 runs in the mode that they belong to (the first three in Classic).\n", _table(["Player", "First bite", "Golden touch", "Hot streak", "Long and strong", "before", "Maze runner", "before"], [
            [w, _pct(r["eaten"] > 0 for r in c), _pct(r["golds"] > 0 for r in c), _pct(r["streak"] >= 5 for r in c), _pct(r["eaten"] >= 30 for r in c), _pct(r["eaten"] >= 30 for r in o), _pct(r["eaten"] >= 15 for r in z), _pct(r["eaten"] >= 15 for r in y)]
            for w in PLAYERS for c, o, z, y in [[_of(rows, who=w, mode=m, rule=k) for m, k in (("Classic", "now"), ("Classic", "before"), ("Maze", "now"), ("Maze", "before"))]]]))
        part("Where the points come from", _table(["Player", "Golden fruit's share of all points", "Golden fruits in a run", "that faded", "Snails in a run"], [
            [w, f"{sum(r['gold_points'] for r in c) / max(1, sum(r['score'] for r in c)):.0%}", f"{_mean(r['golds'] for r in c):.1f}", f"{_mean(r['wasted'] for r in c):.2f}", f"{_mean(r['slow'] for r in c):.1f}"]
            for w in PLAYERS for c in [_of(rows, who=w, mode="Classic", rule="now")]]))
    if "grace" in res:
        part("A moment before something deadly", "Fruits in Classic, by how many seconds it waits.\n", _table(["Player", *(f"{t:.2f} s" for t in GRACES)], [[w, *(_spread(r["eaten"] for r in _of(res["grace"], who=w, rule=t)) for t in GRACES)] for w in PLAYERS]))
    if "late" in res:
        part("A turn that still counts after the corner (not in the game)", "Fruits, and how many of 100 corners are turned too early then.\n", _table(["Player", "Mode", *(f"{t:.2f} s" for t in (0.0, 0.02, 0.03, 0.05))], [
            [w, m, *(f"{_spread(r['eaten'] for r in some)} ({_off(some, 'early')})" for t in (0.0, 0.02, 0.03, 0.05) for some in [_of(res["late"], who=w, mode=m, rule=t)])] for w in PLAYERS for m in ("Classic", "Wrap")]))
    if "slips" in res:
        part("A wrong key", _table(["Player", "Wrong keys in 100 corners", "Fruits, if it can be taken back", "if not"], [
            [w, _off(_of(res["slips"], who=w, rule="taken back"), "slips"), *(_spread(r["eaten"] for r in _of(res["slips"], who=w, rule=k)) for k in ("taken back", "kept"))] for w in PLAYERS]))
    if "rolls" in res:
        part("Two keys at once", "Two fingers roll over two keys to turn round. Of 100 times, how often both were heard.\n", _table(["Between the keys", "Pictures a second", "In the order they come", "As it was"], [
            [f"{gap * 1000:.0f} ms", fps, *(f"{_of(res['rolls'], gap=gap, fps=fps, order=o)[0]['good']:.0f}" for o in (True, False))] for gap in (0.020, 0.035, 0.050) for fps in (30, 60, 144)]))
    if "snail" in res:
        part("The snail", "How many streaks broke while it was slow, for every 100 snails.\n", _table(["Player", "Everything is slow", "Points", "Only the serpent was", "Points"], [
            [w, *(x for k in ("everything is slow", "only the serpent") for some in [_of(res["snail"], who=w, rule=k)]
                  for x in (f"{100 * sum(r['broke_slow'] for r in some) / max(1, sum(r['slow'] for r in some)):.0f}", f"{_mean(r['score'] for r in some):,.0f}"))] for w in PLAYERS]))
    if "hands" in res:
        part("Keys, fingers and the mouse", "Fruits in Classic.\n", _table(["By", *PLAYERS], [[by, *(_spread(r["eaten"] for r in _of(res["hands"], who=w, by=by)) for w in PLAYERS)] for by in dict.fromkeys(r["by"] for r in res["hands"])]))
    if "pause" in res:
        part("After a pause", "Of 100 runs that were paused once, how many ended within two seconds after it.\n", _table(["Player", "It waits for you", "It goes on at once"], [
            [w, *(_pct(r["after"] is not None and r["after"] < 2.0 for r in _of(res["pause"], who=w, rule=k) if r["after"] is not None) for k in ("waits", "goes on at once"))] for w in PLAYERS]))
    if "frames" in res:
        part("Pictures a second", "Fruits in Classic.\n", _table(["Player", 30, 60, 144], [[w, *(_spread(r["eaten"] for r in _of(res["frames"], who=w, fps=f)) for f in (30, 60, 144))] for w in PLAYERS]))
    if "maps" in res:
        part("When the pots change places", "Of 100 fruits that somebody reaches between two changes, at how many the run ends.\n", _table(["Player", "Rule", *(f"{i * 5} to {i * 5 + 4}" for i in range(6)), "30 on"], [
            [w, k, *_hazard(_of(res["maps"], who=w, rule=k), 5, 6)] for w in ("expert", "average", "novice") for k in ("now", "old pots stay", "old fifth set", "both as before")]))
    if "check" in res:
        part("The same with a real keyboard", f"{sum(r['same'] for r in res['check'])} of {len(res['check'])} runs came out the same, to the last point, when they were played through the whole program with the events of a real keyboard.\n")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=300, help="runs of each kind of player (fewer for some parts)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--only", help=f"parts to measure, of {', '.join(PARTS)}")
    ap.add_argument("--out", help="write the report here as well")
    ap.add_argument("--data", help="write the figures here, as JSON")
    args = ap.parse_args(argv)
    begun = time.time()
    res = measure(args)
    text = report(res, args)
    print(text)
    print(f"({time.time() - begun:.0f} s)", file=sys.stderr)
    if args.out:
        Path(args.out).write_text(text.rstrip() + "\n")
    if args.data:
        Path(args.data).write_text(json.dumps(res, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())

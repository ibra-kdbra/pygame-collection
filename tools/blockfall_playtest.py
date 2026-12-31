"""Measure Blockfall: how far players of different strength get, what ends a run, what two minutes are worth, and what the hand does to it.

    python tools/blockfall_playtest.py                                 # every part, on every core
    python tools/blockfall_playtest.py --only marathon --out report.md # the parts are listed under --help

Four made-up players play the game itself, frame by frame, with the keys, or with a made-up finger. They see a piece, think about
where it goes, some with a look at the next one, and press one key after the other. They judge badly when they are in a hurry, slip,
and sometimes notice it. When a piece locks before they are done, their fingers go on for a moment, and the next piece gets what was
meant for the one before. How quick and how careful each of them is, is assumed: what counts is one number against another.
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")      # (else nothing but force stops it)

FPS = 60
COLS, ROWS, FULL = 10, 22, (1 << 10) - 1

# ``think``: seconds from seeing a piece to the first key. ``ahead``: how much of that is done while the piece before is still on its
# way. ``key``: seconds between two keys, and ``tap``: how long one stays down. ``noise``: how far off a judgement is (one standard deviation, in units of ``judge``).
# ``see``: how many of the next pieces count. ``hold``: how often putting a piece aside is thought of. ``slip``: how often a piece gets
# one key too many or too few, and ``check``: how often that is seen before it is let go. ``notice``: seconds until the fingers stop
# when a piece has locked under them. ``down``: how a piece is sent down. ``well``: keeps the right column open for a long piece.
# ``back``: turns both ways. ``spins``: looks for places that an amethyst can be turned into.
PLAYERS = {
    "expert": dict(think=0.30, ahead=0.8, key=0.070, tap=0.060, noise=4.0, see=1, hold=1.0, slip=0.008, check=0.9, notice=0.16, down="drop", well=True, back=True, spins=True),
    "average": dict(think=0.55, ahead=0.5, key=0.115, tap=0.080, noise=11.0, see=1, hold=0.7, slip=0.025, check=0.7, notice=0.22, down="drop", well=True, back=True, spins=False),
    "novice": dict(think=0.90, ahead=0.2, key=0.160, tap=0.095, noise=14.5, see=0, hold=0.3, slip=0.05, check=0.6, notice=0.28, down="drop", well=False, back=False, spins=False),
    "first time": dict(think=1.30, ahead=0.0, key=0.220, tap=0.110, noise=19.0, see=0, hold=0.05, slip=0.08, check=0.5, notice=0.35, down="soft", well=False, back=False, spins=False),
}
OWN = dict(think=0.18, key=0.12, tap=0.12, noise=0.16)     # how much two players of a kind differ (a factor, one standard deviation of its logarithm)
EVERY = 0.25                                # and how much one tap differs from the next, in length
LOOK = 0.20                                 # seconds a new piece has been in sight before anybody drops it


def person(kind: str, seed, **other) -> dict:
    """Somebody of this kind. No two of them are quite alike."""
    rnd = random.Random(f"person {kind} {seed}")
    return {**PLAYERS[kind], **{k: PLAYERS[kind][k] * rnd.lognormvariate(0.0, sd) for k, sd in OWN.items()}, **other}


# ---------------------------------------------------------------- a window full of stones, as bits
def _shapes() -> dict:
    from arcadium.games.blockfall import logic as L

    out = {}
    for kind in L.KINDS:
        turns = []
        for rot in range(4):
            cells = L.ROTATIONS[kind][rot]
            low = {}
            for x, y in cells:
                low[x] = max(low.get(x, -9), y)
            x0, x1 = min(low), max(low)
            rows = {}
            for x, y in cells:
                rows[y] = rows.get(y, 0) | 1 << (x - x0)
            turns.append((x0, x1 - x0 + 1, tuple(low[x] for x in range(x0, x1 + 1)), tuple(sorted(rows.items()))))
        out[kind] = turns
    return out


_SHAPES: dict = {}


def shapes() -> dict:
    if not _SHAPES:
        _SHAPES.update(_shapes())
    return _SHAPES


def bits(grid) -> list[int]:
    return [sum(1 << x for x, v in enumerate(row) if v) if any(row) else 0 for row in grid]


def tops(rows) -> list[int]:
    """The first row from above that is taken, for each column."""
    out, seen = [ROWS] * COLS, 0
    for y, r in enumerate(rows):
        new = r & ~seen
        while new:
            b = new & -new
            out[b.bit_length() - 1] = y
            new ^= b
        seen |= r
        if seen == FULL:
            break
    return out


def put(rows, shape, x, y) -> tuple[list[int], int]:
    """The window with a piece in it, and how many rows that filled."""
    out, n = rows[:], 0
    for dy, mask in shape[3]:
        if 0 <= y + dy < ROWS:
            out[y + dy] |= mask << x
    for dy, _mask in shape[3]:
        if 0 <= y + dy < ROWS and out[y + dy] == FULL:
            n += 1
    if n:
        out = [r for r in out if r != FULL]
        out = [0] * (ROWS - len(out)) + out
    return out, n


def gaps(rows) -> int:
    """How many places lie empty under a stone."""
    seen, n = 0, 0
    for r in rows:
        seen |= r
        n += (seen & ~r).bit_count()
    return n


def judge(rows, well: bool) -> float:
    """How bad a window looks: gaps above all, then steps and deep shafts, and height the more, the more there is of it."""
    cost, seen, above, deep, high = 0.0, 0, 0, [0] * COLS, 0
    last = 1 << COLS - 1 if well else 0                     # (a column that is kept open counts as if it were a wall)
    for y in range(ROWS):
        r = rows[y] | (last if rows[y] else 0)
        if not seen and not r:
            continue
        if not seen:
            high = ROWS - y
        seen |= r
        cost += 7.9 * (seen & ~r).bit_count()                                                  # gaps, however deep they lie
        cost += 9.3 * ((r ^ above) & above).bit_count()                                        # (and every roof over one)
        line = r << 1 | 1 | 1 << COLS + 1
        cost += 3.2 * ((line ^ line >> 1) & (1 << COLS + 1) - 1).bit_count()
        shaft = ~r & (r << 1 | 1) & (r >> 1 | 1 << COLS - 1) & FULL
        for c in range(COLS):
            if shaft >> c & 1:
                deep[c] += 1
                cost += 3.4 * deep[c]
            else:
                deep[c] = 0
        above = r
    return cost + 0.9 * high + 2.2 * max(0, high - 9) ** 1.5


class Mind:
    """Where a piece goes."""

    def __init__(self, player: dict, seed):
        self.__dict__.update(player)
        self.rnd = random.Random(f"mind {seed}")

    def spots(self, rows, kind, hurry: float = 1.0) -> list:
        """Every place that a piece can be dropped into: [cost, turn, x (of the box), window after it, rows filled]."""
        out, top, sh = [], tops(rows), shapes()[kind]
        high = ROWS - min(top)
        well = self.well and high < 13 and not any(rows[y] & 1 << COLS - 1 for y in range(ROWS))
        turns = (0,) if kind == "O" else ((0, 1) if not self.back else (0, 3)) if kind in "ISZ" else (0, 1, 2, 3)
        for rot in turns:
            x0, wide, low, _cells = sh[rot]
            for x in range(COLS - wide + 1):
                y = min(top[x + i] - 1 - low[i] for i in range(wide))
                after, n = put(rows, sh[rot], x, y)
                keep = well and x + wide != COLS
                cost = judge(after, keep) - (40.0 if n == 4 else 3.4 * n)
                if well and not keep and n < 4:
                    cost += 12.0
                if min(y + dy for dy, _m in sh[rot][3]) < 2:
                    cost += 200.0                                       # (over the edge)
                out.append([cost + (self.rnd.gauss(0.0, self.noise * hurry) if self.noise else 0.0), rot, x - x0, after, n])
        return out

    def choose(self, rows, kind, held, may_hold, coming, hurry=1.0):
        """(put it aside first?, turn, x, turn once more when it is down)."""
        first = self.spots(rows, kind, hurry)
        ways = [(s, False) for s in first]
        if may_hold and self.rnd.random() < self.hold:
            other = held or (coming[0] if coming else None)
            if other and other != kind:
                ways += [(s, True) for s in self.spots(rows, other, hurry)]
        ways.sort(key=lambda w: w[0][0])
        if self.see and coming:
            best = None
            for s, aside in ways[:5]:
                nxt = coming[1] if aside and not held and len(coming) > 1 else coming[0]
                cost = 0.4 * s[0] + min(o[0] for o in self.spots(s[3], nxt, hurry))
                if best is None or cost < best[0]:
                    best = cost, s, aside
            _c, s, aside = best
        else:
            s, aside = ways[0]
        if self.spins:
            slot = self.slot(rows, held if held and may_hold and held == "T" else kind)
            if slot is not None and (kind == "T" or (held == "T" and may_hold)):
                return kind != "T", *slot
        return aside, s[1], s[2], 0

    def slot(self, rows, kind):
        """A place where an amethyst can lie flat and be turned into a gap, so that it fills rows: (turn, x, way), or None."""
        from arcadium.games.blockfall import logic as L

        if kind != "T" or not any(r.bit_count() >= 7 for r in rows):
            return None
        grid, top, best = [[r >> x & 1 for x in range(COLS)] for r in rows], tops(rows), None
        for rot in range(4):
            x0, wide, low, _cells = shapes()["T"][rot]
            for x in range(COLS - wide + 1):
                y = min(top[x + i] - 1 - low[i] for i in range(wide))
                for way in (1, -1):
                    p = L.Piece("T", rot, x - x0, y)
                    if L.try_rotate(grid, p, way) is None or not L.collides(grid, "T", p.rot, p.x, p.y + 1) or L.tspin_kind(grid, p, True) != "full":
                        continue
                    full = [row[:] for row in grid]
                    L.lock_piece(full, p)
                    n = len(L.full_rows(full))
                    if n and (best is None or n > best[0]):
                        best = n, rot, x - x0, way
        return best[1:] if best and best[0] >= 2 else None


# ---------------------------------------------------------------- a table to play at
_APP: dict = {}
BARE = ("_tick_visuals", "_sounds", "hear", "feel", "_read_buttons")        # what the rules can do without
KEYS = {"left": "K_LEFT", "right": "K_RIGHT", "down": "K_DOWN", "cw": "K_UP", "ccw": "K_z", "hard": "K_SPACE", "hold": "K_c"}


def app():
    if not _APP:
        from arcadium.app import App
        from arcadium.core.storage import Storage

        _APP["app"] = a = App(headless=True, audio=False, storage=Storage(memory=True))
        a.storage.game("blockfall")["seen_help"] = True
    return _APP["app"]


def _nothing(*_a, **_k) -> None:
    pass


def seat(mode: str, seed, real: bool = False, known: bool = False):
    """The game, about to begin. Unless ``real``, what is only seen or heard is left out, and nobody looks at the keyboard. ``known``: what
    the save file holds from the last run stays there."""
    from arcadium.games.base import by_id
    from arcadium.games.blockfall import logic as L

    a = app()
    if a.current_game is not None:
        a.back_to_hub()
    a.input.release_all()                       # (whoever played before may have kept a key down)
    if not known:
        data, saved = a.storage.game_data("blockfall"), a.storage.game("blockfall")
        data.clear()
        for k in [k for k in saved if k.startswith("best")]:
            del saved[k]
    a.launch(by_id("blockfall"), mode)
    g = a.current_game
    g.rng = random.Random(f"pieces {seed}")
    g.bag = L.Bag(g.rng)
    g._spawn()
    if real:
        g.draw = _nothing                       # (nobody looks)
        a.step(5)
    g.started = True
    if not real:
        for name in BARE:
            setattr(g, name, _nothing)
        g.shake.add = g.particles.burst = g.particles.emit = g.particles.sparks = g.floaters.add = g.flash.trigger = _nothing
    return g


# ---------------------------------------------------------------- hands
class Keys:
    """Somebody at the keyboard or with a gamepad: what they mean to press, and when. ``todo`` is a list of [when, what], and what is one
    of left, right, cw, ccw, hold and drop, or (side, seconds) for a key that is held down, or "soft" and "spin"."""

    presses_early = True                        # whether those who think ahead also press ahead, while rows burn

    def __init__(self, g, player: dict, seed):
        self.__dict__.update(player)
        self.g, self.mind, self.rnd = g, Mind(player, seed), random.Random(f"hands {seed}")
        self.now, self.todo = 0.0, []
        self.pressed: set = set()               # in this frame,
        self.up: dict = {}                      # and what is down, with the time at which it comes up again
        self.piece, self.seen_at = None, 0.0    # the one that all of it is meant for, and since when it has been in sight
        self.goal = None                        # (turn, x) that it should have when it is let go
        self.looked = self.early = self.burn = self.idle = False
        self.late_until = 0.0                   # until then the fingers go on with what was meant for the last one
        self.free_at = 0.0                      # since when there has been time to think about the next one
        self.count = dict(late=0, late_drops=0, fixed=0, wrong=0, spins=0, again=0)
        g._act = lambda name: name in self.pressed
        g._held = lambda name: name in self.up

    # ------------------------------------------------------------ deciding
    def hurry(self) -> float:
        """How much of the time that one would like there is: 1 is all of it."""
        from arcadium.games.blockfall import logic as L

        top = min(tops(bits(self.g.grid)))
        there = max(1, top - 3) * L.fall_interval(self.g.level) + 0.5 * L.lock_delay(self.g.level)
        return min(1.0, max(0.35, 0.45 * there / self.think))

    def begins(self, had: float) -> float:
        """Seconds until the first key, when the piece has been known for ``had`` of them."""
        t = self.think * self.hurry() * self.rnd.lognormvariate(0.0, 0.3)
        return max(0.10, t - min(had, self.ahead * t))

    def decide(self, rows, kind, may_hold, coming, t, at=None) -> None:
        """What to press for this piece, from ``t`` on. ``at``: its turn and x now, unless it isn't there yet."""
        from arcadium.games.blockfall import logic as L

        g, self.todo, self.looked = self.g, [], False
        aside, rot, x, spin = self.mind.choose(rows, kind, g.hold_kind, may_hold, coming, 1.0 / self.hurry())
        if aside:
            self.todo.append([t, "hold"])
            t += self.gap() + 0.06
            kind, at = g.hold_kind or coming[0], None
        self.goal = rot, x, spin
        t = self.way(t, kind, *(at or (0, L.spawn_x(kind))), rot, x, self.rnd.random() < self.slip)
        self.todo.append([t + self.gap(), "spin" if spin else self.down])
        self.count["spins"] += bool(spin)

    def gap(self) -> float:
        return self.key * self.rnd.lognormvariate(0.0, 0.22)

    def way(self, t, kind, rot0, x0, rot, x, slip) -> float:
        """The turns first, then to the side; when the last of it is done."""
        from arcadium.games.blockfall import game

        n, d = (rot - rot0) % 4, x - x0
        keys = ["ccw"] if n == 3 and self.back else ["cw"] * n
        if slip and keys and self.rnd.random() < 0.3:
            keys.pop()
        elif slip:
            d += self.rnd.choice((-1, 1))
        side, sh = "right" if d > 0 else "left", shapes()[kind][rot]
        if abs(d) >= 4 and not slip and x + sh[0] == (COLS - sh[1] if d > 0 else 0):            # all the way: the wall stops it
            long = getattr(self.g, "das", game.DAS) + game.ARR * (abs(d) + 1) + 0.03
            keys.append((side, long))
        else:
            keys += [side] * abs(d)
        for k in keys:
            self.todo.append([t, k])
            t += self.gap() if isinstance(k, str) else k[1] + 0.02
        return t

    # ------------------------------------------------------------ doing it, frame by frame
    def frame(self, dt: float) -> None:
        g, p = self.g, self.g.piece
        self.now += dt
        now = self.now
        self.pressed.clear()
        for k in [k for k, t in self.up.items() if t <= now]:
            del self.up[k]
        if g.state == "clear" and not self.burn:
            self.burning()
        self.burn = g.state == "clear"
        if p is not None and p is not self.piece:
            self.meet(p)
        if self.idle and p is not None and g.state == "play" and (now >= self.late_until or not self.todo):
            self.idle = False
            begin = max(now, self.late_until) + self.begins(now - self.free_at)
            self.decide(bits(g.grid), p.kind, g.can_hold, g.bag.peek(5), begin, (p.rot, p.x))
            self.free_at = begin                # (from the first key on there is time for the next one)
        if self.todo and self.todo[0][0] <= now and self.may(self.todo[0][1], p):
            what = self.todo.pop(0)[1]
            if what == "drop" and now < self.late_until:
                self.count["late_drops"] += 1
            self.do(what)

    def may(self, what, p) -> bool:
        """Whether it can be done now, or something has to happen first."""
        g, now = self.g, self.now
        if what in self.up:                     # (a finger has to come up before it can go down again)
            return False
        if what not in ("drop", "soft", "spin") or now < self.late_until:
            return True
        if g.state != "play" or p is None or now < self.seen_at + LOOK:
            return False                        # nobody lets go of what they haven't seen
        if what == "spin":
            if g._grounded():
                self.up.pop("down", None)
                self.todo = [[now, what], [now, "ccw" if self.goal[2] < 0 else "cw"], [now + self.key, "drop"]]
                self.goal = None
                return True
            self.up["down"] = now + 1.0
            return False
        if self.looked or self.goal is None or (p.rot, p.x) == self.goal[:2]:
            return True
        self.looked = True                      # it is not where it should be: is that noticed?
        if self.rnd.random() > self.check:
            self.count["wrong"] += 1
            return True
        self.count["fixed"] += 1
        self.todo = []
        t = self.way(now + 0.18, p.kind, p.rot, p.x, *self.goal[:2], False)
        self.todo.append([t + self.gap(), what])
        return False

    def do(self, what) -> None:
        if isinstance(what, tuple):
            self.press(*what)
        elif what in ("left", "right"):
            self.press(what, self.tap * self.rnd.lognormvariate(0.0, EVERY))
        elif what == "soft":
            self.up["down"] = math.inf
        elif what != "spin":
            self.pressed.add("hard" if what == "drop" else what)

    def press(self, side: str, seconds: float) -> None:
        for other in ("left", "right"):         # (one finger for both)
            self.up.pop(other, None)
        self.pressed.add(side)
        self.up[side] = self.now + seconds

    def burning(self) -> None:
        """Rows burn, and the next piece is known: whoever thinks ahead begins with it."""
        g, self.todo, self.free_at = self.g, [], self.now
        self.up.clear()
        if self.presses_early and self.rnd.random() < self.ahead:
            rows = [r for r in bits(g.grid) if r != FULL]
            kind, *coming = g.bag.peek(5)
            self.early = True
            self.decide([0] * (ROWS - len(rows)) + rows, kind, True, coming, self.now + self.begins(0.32))

    def meet(self, p) -> None:
        """There is another piece."""
        g, now, last = self.g, self.now, self.piece
        self.piece, self.seen_at = p, now
        if self.early or (last is not None and not g.can_hold and g.hold_kind == last.kind and self.todo):
            self.early = False                  # it was expected: from the hold, or since rows burned
            return
        self.up.clear()
        self.idle = True
        if self.todo and last is not None:      # the last one has locked before all of it was done
            self.count["late"] += 1
            self.late_until = now + self.notice
            self.todo = [t for t in self.todo if t[0] < self.late_until and t[1] not in ("soft", "spin")]


class Buttons(Keys):
    """Two thumbs on the buttons of a touch screen."""

    def __init__(self, g, player: dict, seed):
        super().__init__(g, {**player, "key": max(0.13, 1.25 * player["key"]), "tap": 1.1 * player["tap"], "spins": False}, seed)


# A finger on a screen, and a hand on a mouse. ``reach``: seconds for a drag, and how many more for twice as far. ``rest``: between two
# gestures. ``miss``: how far off a drag ends, in columns. ``lean``: degrees by which a flick isn't straight. ``fast``: how fast one is at its
# best, in columns a second, and ``swing``: seconds it takes. (One standard deviation, where something varies.)
HANDS = {
    "touch": dict(reach=(0.13, 0.10), rest=0.11, miss=0.20, lean=9.0, fast=75.0, swing=0.15, wobble=3.0),
    "mouse": dict(reach=(0.09, 0.08), rest=0.08, miss=0.15, lean=11.0, fast=95.0, swing=0.12, wobble=1.0),
}
WINDOW = {"engine": (40.0, 960.0, 700.0), "classic": (30.0, 640.0, 470.0)}          # a column's width, the middle, and where a hand begins


def eased(k: float) -> float:
    """A hand's way from here to there: slowly, fast, and slowly again."""
    k = min(1.0, max(0.0, k))
    return k * k * k * (10.0 - 15.0 * k + 6.0 * k * k)


class Gesture:
    """One press of a hand on the screen: where it is, so many seconds after it began. None once it is up."""

    def __init__(self, what, hand: dict, slow: float, rnd, at, step: float):
        self.x, self.y, self.until, self.long = *at, 1.0, 0.08 * slow
        if isinstance(what, int):
            self.long = (hand["reach"][0] + hand["reach"][1] * math.log2(abs(what) + 1)) * slow
            self.to = (what + max(-0.9, min(0.9, rnd.gauss(0.0, hand["miss"])))) * step, 0.08 * abs(what) * step * rnd.gauss(0.0, 1.0)
        elif what in ("drop", "hold"):                                                          # it leaves the glass while it is still fast
            lean, far = math.radians(rnd.gauss(0.0, hand["lean"])), hand["fast"] * rnd.lognormvariate(0.0, 0.2) * hand["swing"] / 1.875 * step
            self.long, self.until, self.to = hand["swing"], 0.78, (math.sin(lean) * far, math.cos(lean) * far * (1 if what == "drop" else -1))
        else:
            self.to = rnd.gauss(0.0, hand["wobble"]), rnd.gauss(0.0, hand["wobble"])

    def at(self, t: float):
        k = t / self.long
        return None if k > self.until else (self.x + self.to[0] * eased(k), self.y + self.to[1] * eased(k))


class Finger(Keys):
    """The same person, who plays by dragging, tapping and flicking."""

    device, window = "touch", "engine"

    def __init__(self, g, player: dict, seed):
        super().__init__(g, {**player, "spins": False, "down": "drop"}, seed)
        self.slow = player["key"] / PLAYERS["average"]["key"]           # (whoever is slow with keys is slow with this)
        self.hand, (self.step, self.middle, self.high) = HANDS[self.device], WINDOW[self.window]
        self.gesture, self.since = None, 0.0
        g._reach = lambda: (self.step, self.middle)

    def gap(self) -> float:
        return self.hand["rest"] * self.slow

    def way(self, t, kind, rot0, x0, rot, x, slip) -> float:
        n, d = (rot - rot0) % 4, x - x0 + (self.rnd.choice((-1, 1)) if slip else 0)
        for what in (["ccw"] if n == 3 and self.back else ["cw"] * n) + ([d] if d else []):
            self.todo.append([t, what])
            t += self.gap() + (0.08 * self.slow if isinstance(what, str) else (self.hand["reach"][0] + self.hand["reach"][1] * math.log2(abs(d) + 1)) * self.slow)
        return t

    def frame(self, dt: float) -> None:
        super().frame(dt)
        g, down, started, wheel = self.g, {}, {}, self.wheel
        self.wheel = 0
        if self.flicked and self.now > self.flicked + 0.45:                                     # nothing has happened: once more
            if g.piece is self.piece and g.state == "play" and not self.todo:
                self.todo = [[self.now, "drop"]]
                self.count["again"] += 1
            self.flicked = 0.0
        if self.gesture is not None:
            at = self.gesture.at(self.now - self.since)
            if at is None:
                self.gesture = None
            else:
                down = {self.device: at}
                started = down if self.now == self.since else {}
        g.moves = g.hands.update(dt, down, started, self.step, self.middle)
        g.moves.turns += [wheel] if wheel else []

    wheel, flicked = 0, 0.0

    def may(self, what, p) -> bool:
        return self.gesture is None and super().may(what, p)

    def do(self, what) -> None:
        if what == "ccw" and self.device == "mouse":
            self.wheel = -1
            return
        if what == "drop":
            self.flicked = self.now
        side = -6.0 if what == "ccw" else 6.0
        at = self.middle + side * self.step + self.rnd.gauss(0, self.step), self.high + self.rnd.gauss(0, 60)
        self.gesture, self.since = Gesture(what, self.hand, self.slow, self.rnd, at, self.step), self.now


class Mouse(Finger):
    device = "mouse"


WITH = {"keys": Keys, "buttons": Buttons, "touch": Finger, "mouse": Mouse}


# ---------------------------------------------------------------- one run
def play(player: dict, mode: str, seed, fps: float = FPS, change=None, hands=Keys, known: bool = False, real: bool = False, most: float = 3600.0) -> dict:
    """One run from the first piece to the last. ``change(g)`` may make the game another one first. ``real``: with the real keyboard's
    events, through the whole program."""
    g = seat(mode, seed, real, known)
    if change is not None:
        change(g)
    h, dt = hands(g, player, seed), 1.0 / fps
    if real:
        del g._act, g._held
        down: set = set()
    lines, pieces, holes, bad, levels, tall, said = 0, 0, 0, 0, [], [], []
    award = g._award
    g._award = lambda pts, label, *a, **k: (said.append(label), award(pts, label, *a, **k))
    while not g.over and g.run_time < most:
        h.frame(dt)
        if real:
            down = _type(h, down)
            g.app.step(1, dt)
        else:
            g.update(dt)
        if g.pieces != pieces and g.state == "play":
            pieces, now = g.pieces, bits(g.grid)
            bad, holes = bad + (gaps(now) > holes), gaps(now)
            tall.append(ROWS - min(tops(now)))
        if g.lines != lines:
            lines = g.lines
            levels += [round(g.run_time, 2)] * (lines // 10 - len(levels))
    minutes = max(g.run_time, 0.1) / 60
    return dict(lines=g.lines, score=g.score, time=round(g.run_time, 2), pieces=g.pieces, pace=round(g.pieces / minutes, 1), quads=g.quads, twists=g.twists, combo=g.best_combo, holds=g.holds,
                won=bool(not g.ultra and g.lines >= 150), levels=levels, bad=bad, high=sum(t > 12 for t in tall), title=g.ending[0] if g.over else "", told=g.told,
                hinted=list(g.hinted), empty=said.count("All clear"), full=sum(s.startswith("T-spin ") for s in said), small=sum(s.startswith("Mini") for s in said), rows=[c.rows for c in g.clears], das=round(g.das, 3), at=g.level, **h.count)


def _type(h, down: set) -> set:
    """What the hands do, as a keyboard says it."""
    import pygame

    want = {KEYS[k] for k in (*h.pressed, *h.up)}
    for k in down:
        if k not in want or k in {KEYS[p] for p in h.pressed}:
            pygame.event.post(pygame.event.Event(pygame.KEYUP, key=getattr(pygame, k), mod=0, unicode="", scancode=0))
    for k in want:
        if k not in down or k in {KEYS[p] for p in h.pressed}:
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=getattr(pygame, k), mod=0, unicode="", scancode=0))
    return want


# ---------------------------------------------------------------- what is measured
HOURS = (0, 30, 60, 90, 120, 150)
DELAYS = (0.12, 0.16, 0.20, 0.24)
SKILL, PACES = (2, 6, 10, 13, 16, 20), (0.6, 1.0, 1.5, 2.2, 3.0)
VISIONS = {                                 # how colours look to those who lack one kind of cone (Machado and others, 2009; for light, not for pixel values)
    "all colours": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "no red": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "no green": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "no blue": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}


def stiff(seconds: float, g) -> None:
    """A game whose delay before a piece slides is the same for everybody."""
    g.das, g._tapped = seconds, _nothing


def deaf(g) -> None:
    """The game as it once was: what is pressed while rows burn is lost."""
    g._keep = _nothing


def rash(g) -> None:
    """A game that takes every drop at its word."""
    lock = g._lock

    def at_once():
        g.since = 9.0
        lock()
    g._lock = at_once


def fast(g) -> None:
    """A run that begins where it gets hard."""
    g.lines, g.level = 110, 12


def talks(g) -> None:
    """The engine window's hints, without the window."""
    from types import SimpleNamespace

    from arcadium.games.blockfall import game

    g.view = SimpleNamespace(loaded=True, event=_nothing, release=_nothing, reach=lambda: (40.0, 960.0))
    g._teach = lambda dt, g=g: game.Blockfall._teach(g, dt)


def _alone() -> None:
    """Whoever asked for this is gone: then nobody needs it any more."""
    if os.getppid() == 1:
        os._exit(1)


def one(job):
    """One job for one core: (part, a dict that says which, how to play)."""
    _alone()
    part, tag, how = job
    how = dict(how)
    who, seed, mode = tag["who"], tag["seed"], tag["mode"]
    player = how.pop("player", None) or person(who, seed)
    if part == "told":
        return part, [{**tag, "run": i, **play(player, mode, f"{seed} {i}", known=i > 0, change=talks)} for i in range(4)]
    if part == "check":
        bare = play(player, mode, seed, **how)
        same = play(player, mode, seed, real=True, **how)
        skip = ("told", "title", "hinted")
        return part, [{**tag, "same": all(bare[k] == same[k] for k in bare if k not in skip), "lines": bare["lines"]}]
    early = how.pop("early", True)
    cls = WITH[how.pop("with", "keys")]
    hands = cls if early else type("Patient", (cls,), dict(presses_early=False))
    return part, [{**tag, **play(player, mode, seed, hands=hands, **how)}]


def jobs(parts, n: int) -> list:
    out = []

    def add(part, runs, modes=("Marathon", "Ultra"), who=tuple(PLAYERS), **tag):
        how = tag.pop("how", {})
        out.extend((part, dict(who=w, mode=m, seed=s, **tag), how) for m in modes for w in who for s in range(max(1, int(runs))))

    if "runs" in parts:
        add("runs", n)
    if "speed" in parts:
        for noise in SKILL:
            for k in PACES:
                p = dict(PLAYERS["average"], noise=noise, think=0.55 * k, key=0.115 * k ** 0.6, tap=0.08, well=noise < 12, see=int(noise < 12))
                out.extend(("speed", dict(who="average", mode="Marathon", seed=s, noise=noise, k=k), dict(player=p)) for s in range(max(1, n // 6)))
    if "burning" in parts:
        for name, how in (("kept", {}), ("lost", dict(change=deaf)), ("waits", dict(early=False))):
            add("burning", n // 2, who=("expert", "average"), how=how, rule=name)
    if "delay" in parts:
        for name, how in (*((f"{d:.2f} s", dict(change=partial(stiff, d))) for d in DELAYS), ("learnt", {})):
            add("delay", n // 3, how=how, rule=name)
    if "late" in parts:
        for name, how in (("taken", dict(change=rash)), ("not taken", {})):
            add("late", n, ("Marathon",), how=how, rule=name)
    if "hands" in parts:
        for name in WITH:
            add("hands", n // 3, how={"with": name}, by=name)
    if "frames" in parts:
        for f in (30, 60, 144):
            add("frames", n, ("Marathon",), ("expert", "average", "novice"), how=dict(fps=f, change=fast), fps=f)
            add("frames", n // 3, ("Ultra",), ("expert", "average", "novice"), how=dict(fps=f), fps=f)
    if "told" in parts:
        add("told", n // 6)
    if "check" in parts:
        add("check", 2)
        add("check", 2, ("Marathon",), how=dict(fps=144.0))
    return out


# ---------------------------------------------------------------- gestures, one by one
def _one_gesture(what, device: str, fps: float, rnd) -> tuple:
    from arcadium.games.blockfall import hands

    step, middle, high = WINDOW["engine"]
    h, t, out, at = hands.Hands(), 0.0, [], (middle + (-6 if what == "ccw" else 6) * step, high)
    g = Gesture(what, HANDS[device], 1.0, rnd, at, step)
    while True:
        p = g.at(t)
        down = {device: p} if p else {}
        out.append(h.update(1.0 / fps, down, down if t == 0.0 else {}, step, middle))
        if p is None:
            return sum(m.steps for m in out), [w for m in out for w in m.turns], sum(m.drop for m in out), sum(m.hold for m in out)
        t += 1.0 / fps


def gestures(n: int) -> list:
    """How often the game understands what a hand meant."""
    meant = {"drag by 1": (1, (1, [], 0, 0)), "drag by 4": (4, (4, [], 0, 0)), "drag by 7": (7, (7, [], 0, 0)), "tap": ("cw", (0, [1], 0, 0)), "flick down": ("drop", (0, [], 1, 0)), "flick up": ("hold", (0, [], 0, 1))}
    out = []
    for device in HANDS:
        for fps in (30, 60, 144):
            rnd = random.Random(f"{device} {fps}")
            out.append(dict(device=device, fps=fps, **{name: sum(_one_gesture(what, device, fps, rnd) == want for _ in range(n)) / n for name, (what, want) in meant.items()}))
    return out


# ---------------------------------------------------------------- can the pieces be told apart?
def _light(rgb):
    import numpy as np

    v = np.asarray(rgb, np.float32) / 255.0
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def _seen(light, vision):
    """A picture as somebody sees it: in OKLab, where equal steps look equally large."""
    import numpy as np

    v = np.clip(light @ np.float32(vision).T, 0.0, 1.0)
    lms = np.cbrt(v @ np.float32([[0.4122215, 0.5363325, 0.0514460], [0.2119035, 0.6806995, 0.1073970], [0.0883025, 0.2817188, 0.6299787]]).T)
    return lms @ np.float32([[0.2104543, 0.7936178, -0.0040720], [1.9779985, -2.4285922, 0.4505937], [0.0259040, 0.7827718, -0.8086758]]).T


def _blur(a, sx: float, sy: float):
    import numpy as np

    for axis, s in ((0, sy), (1, sx)):
        n = int(3 * s) + 1
        k = np.exp(-0.5 * (np.arange(-n, n + 1) / s) ** 2)
        wide = np.pad(a, [(n, n) if i == axis else (0, 0) for i in range(3)], mode="edge")
        a = sum(w * np.take(wide, range(i, i + a.shape[axis]), axis) for i, w in enumerate((k / k.sum()).astype(np.float32)))
    return a


def _glances(see: dict, rnd, times: int = 40, noise: float = 0.10):
    """How often one of these pictures is taken for another, when it is a little beside where it is expected and covered with noise; and for
    which."""
    import numpy as np

    kinds, moves = list(see), [(y, x) for y in (-2, -1, 0, 1, 2) for x in (-2, -1, 0, 1, 2)]
    known = np.stack([np.roll(see[k], m, (0, 1)).ravel() for k in kinds for m in moves])
    size, wrong, worst = (known ** 2).sum(1), 0, {}
    for i, k in enumerate(kinds):
        shown = known[i * len(moves) + rnd.integers(0, len(moves), times)] + rnd.normal(0.0, noise, (times, known.shape[1])).astype(np.float32)
        for guess in np.argmin(size - 2.0 * shown @ known.T, axis=1) // len(moves):
            if guess != i:
                wrong += 1
                worst[k + kinds[guess]] = worst.get(k + kinds[guess], 0) + 1
    return wrong / (times * len(kinds)), max(worst, key=worst.get) if worst else ""


def stones() -> list:
    """Every piece as it waits beside the window and as it falls, in every hall, photographed in the engine: how bad a glimpse may be until
    one in ten is taken for another."""
    import numpy as np
    from blockfall_shots import Stager

    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.base import by_id
    from arcadium.games.blockfall import art3d, view3d
    from arcadium.games.blockfall import logic as L

    a = App(headless=True, audio=False, engine=True, storage=Storage(memory=True))
    a.engine.window._size = (1920, 1080)
    a.engine.window._offscreen = a.engine.ctx.framebuffer(color_attachments=[a.engine.ctx.texture((1920, 1080), 4)])
    a.settings["reduced_motion"] = True                 # (nothing on its way: one picture is enough)
    out, rnd = [], np.random.default_rng(7)
    for i, hall in enumerate((*art3d.HALLS, "eclipse")):
        _alone()
        stage = Stager(a, by_id("blockfall"), True)
        stage.begin(**(dict(mode="Ultra") if hall == "eclipse" else dict(lines=30 * i)))
        g, wait, fall = stage.g, {}, {}
        g.grid = L.new_grid()
        for kind in L.KINDS:
            g.piece = L.Piece(kind, 0, 3, 9)
            g._refresh_ghost()
            g.bag.queue[:1] = [kind]
            a.step(1, 1 / 60)
            shot = _light(np.asarray(a.engine.read())[..., :3])
            _k, x, y, *_ = view3d.waiting(g)[-5]
            for box, (cx, cy), (w, h) in ((wait, g.view.screen(x, y), (72, 48)), (fall, g.view.screen(*art3d.at_cell(4.5, 10)), (96, 60))):
                cx, cy = round(cx), round(cy)
                box[kind] = shot[cy - h:cy + h, cx - w:cx + w]
        for place, box, (sx, sy) in (("waits", wait, (6.0, 6.0)), ("falls", fall, (4.0, 8.0))):
            for name, vision in VISIONS.items():
                see = {k: _blur(_seen(p, vision), sx, sy)[::3, ::3] for k, p in box.items()}
                noise, step, worst = 0.2, 1.6, ""
                for _ in range(9):                      # closer and closer to the noise at which one in ten is mistaken
                    wrong, pair = _glances(see, rnd, noise=noise)
                    worst = pair if wrong > 0.02 else worst
                    noise *= step if wrong < 0.10 else 1 / step
                    step = max(1.06, step ** 0.8)
                apart = min((float(np.sqrt(((see[p] - see[q]) ** 2).sum(-1).mean())), p + q) for p in see for q in see if p < q)
                out.append(dict(hall=hall, place=place, vision=name, bears=noise, apart=apart, worst=worst))
    return out


# ---------------------------------------------------------------- while the next hall is built
def building() -> dict:
    """The frames of a run through all the halls. Everything takes place but the drawing itself."""
    import moderngl

    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.base import by_id
    from arcadium.games.blockfall import logic as L

    a = App(headless=True, audio=False, engine=True, storage=Storage(memory=True))
    a.engine.headless = False                           # (so that halls are built on a thread, as in a real window)
    w, small = a.engine.window, (96, 54)
    w._size, w._offscreen = small, w.ctx.framebuffer(color_attachments=[w.ctx.texture(small, 4)])
    real = moderngl.VertexArray.render, moderngl.VertexArray.render_indirect
    moderngl.VertexArray.render = moderngl.VertexArray.render_indirect = _nothing
    a.storage.game("blockfall")["seen_help"] = True
    out = {True: [], False: []}
    try:
        a.launch(by_id("blockfall"), "Marathon")
        g, began = a.current_game, time.perf_counter()
        while not g.view.loaded and time.perf_counter() < began + 60:
            a.step(1)
            time.sleep(0.004)
        out["load"], g.started = time.perf_counter() - began, True
        for lines in (0, 30, 60, 90, 120):
            g.lines, g.level, g.grid = lines, 1 + lines // 10, L.new_grid()
            g._spawn()
            until = time.perf_counter() + 6.0
            while time.perf_counter() < until:
                t = time.perf_counter()
                a.step(1)
                ms = 1000 * (time.perf_counter() - t)
                out[not g.view.kit.maker.idle()].append(ms)
                time.sleep(max(0.0, 1 / 60 - ms / 1000))
    finally:
        moderngl.VertexArray.render, moderngl.VertexArray.render_indirect = real
    return dict(load=out["load"], built=out[True], quiet=out[False])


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


def _who(rows) -> list:
    return [p for p in PLAYERS if any(r["who"] == p for r in rows)]


def _per(rows, what) -> str:
    """So many for every hundred pieces."""
    return f"{100 * sum(r[what] for r in rows) / max(1, sum(r['pieces'] for r in rows)):.1f}"


def report(res: dict, args) -> str:
    from arcadium.games.blockfall import story

    out = ["# Blockfall playtest measurements\n", "Written by `tools/blockfall_playtest.py`. The players are made up: see the file for how each of them thinks and presses. They play the game itself. "
           "Three numbers in a cell are one in ten / the middle one / nine in ten.\n"]
    rows = res.get("runs", [])
    if rows:
        out.append(f"## Marathon\n\n{len(_of(rows, who=_who(rows)[0], mode='Marathon'))} runs of each kind of player.\n")
        table, reach, hard = [], [], []
        for p in _who(rows):
            rs = _of(rows, who=p, mode="Marathon")
            table.append([p, _spread(r["lines"] for r in rs), _spread((r["time"] / 60 for r in rs), "{:.1f}"), f"{_mean(r['pace'] for r in rs):.0f}", _spread((r["score"] for r in rs), "{:,.0f}"), f"{_mean(r['quads'] for r in rs):.1f}", _per(rs, "bad"), _per(rs, "wrong")])
            reach.append([p, *(_pct(r["lines"] >= n for r in rs) for n in HOURS[1:])])
            hard.append([p, *(f"{sum(lo <= r['lines'] < lo + 30 for r in rs) / max(1, sum(r['lines'] >= lo for r in rs)):.0%}" for lo in HOURS[:-1])])
        out.append(_table(["Player", "Lines", "Minutes", "Pieces a minute", "Points", "Four at once", "Gaps left, of 100 pieces", "Put down wrong, of 100"], table))
        out.append("### Which hour they reach\n\nHow many runs see each hall, and the end.\n\n" + _table(["Player", *(h[0].upper() + h[1:] for h in story.HOURS[1:]), "All 150 lines"], reach))
        out.append("### Where runs end\n\nOf those that come into an hour, how many end in it.\n\n" + _table(["Player", *(h[0].upper() + h[1:] for h in story.HOURS)], hard))
        table = []
        for p in _who(rows):
            rs = _of(rows, who=p, mode="Ultra")
            table.append([p, _spread(r["lines"] for r in rs), f"{_mean(r['pace'] for r in rs):.0f}", _spread((r["score"] for r in rs), "{:,.0f}"), f"{_mean(r['quads'] for r in rs):.1f}", _pct(r["time"] < 119.9 for r in rs),
                          f"{_share([r['score'] for r in rs], 0.5) / max(1, _share([r['score'] / r['time'] * 120 for r in _of(rows, who=p, mode='Marathon')], 0.5)):.2f}"])
        out.append("## Ultra\n\n*Against Marathon*: points in two minutes of Ultra, over what two minutes of a Marathon bring on average.\n\n"
                   + _table(["Player", "Lines", "Pieces a minute", "Points", "Four at once", "Full before the end", "Against Marathon"], table))
        table = []
        for p in _who(rows):
            rs = _of(rows, who=p)
            table.append([p, *(_pct(f(r) for r in rs) for f in (lambda r: r["lines"] > 0, lambda r: r["quads"] > 0, lambda r: r["full"] > 0, lambda r: r["won"], lambda r: r["empty"] > 0))])
        out.append("## Trophies\n\nIn how many runs of either mode each of them is won.\n\n" + _table(["Player", "Row cleared", "Four at once", "Tight twist", "Marathon master", "Spotless"], table))
    if speed := res.get("speed"):
        out.append("## How well, and how quickly\n\nMarathon lines of the middle run, and how many runs last to the end. To the right: how many pieces a minute somebody would like to put down. Downwards: how far off "
                   "they are when they judge a place (the expert above: 4, the first time: 19), and the gaps that leaves in 100 pieces.\n")
        table = []
        for noise in SKILL:
            some = _of(speed, noise=noise)
            table.append([f"off by {noise}: {_per(some, 'bad')} gaps", *(f"{_share([r['lines'] for r in _of(some, k=k)], 0.5)} ({_pct(r['won'] for r in _of(some, k=k))})" for k in PACES)])
        out.append(_table(["", *(f"{_mean(r['pace'] for r in _of(speed, k=k)):.0f} a minute" for k in PACES)], table))
    if burn := res.get("burning"):
        out.append("## Keys while rows burn\n\n*Kept*: as the game is. *Lost*: as it was before phase 3, for somebody who presses all the same. *Waits*: somebody who never presses until the next piece is there.\n")
        table = [[p, name, _spread(r["lines"] for r in _of(burn, who=p, rule=name, mode="Marathon")), _pct(r["won"] for r in _of(burn, who=p, rule=name, mode="Marathon")), _spread((r["score"] for r in _of(burn, who=p, rule=name, mode="Ultra")), "{:,.0f}"),
                  _per(_of(burn, who=p, rule=name), "wrong")] for p in _who(burn) for name in ("kept", "waits", "lost")]
        out.append(_table(["Player", "Keys", "Marathon, lines", "To the end", "Ultra, points", "Put down wrong, of 100"], table))
    if delay := res.get("delay"):
        names = [*(f"{d:.2f} s" for d in DELAYS), "learnt"]
        out.append("## How long a key is held before a piece slides\n\nThe same for everybody, or learnt from how long somebody taps.\n")
        for mode, what, form in (("Marathon", "lines", "{:.1f}"), ("Ultra", "score", "{:,.0f}")):
            out.append(f"{mode}, {'lines' if what == 'lines' else 'points'}, on average:\n\n" + _table(["Player", *names], [[p, *(form.format(_mean(r[what] for r in _of(delay, who=p, rule=n, mode=mode))) for n in names)] for p in _who(delay)]))
        out.append("Put down wrong, of 100 pieces:\n\n" + _table(["Player", *names, "learnt, s"], [[p, *(_per(_of(delay, who=p, rule=n), "wrong") for n in names), _spread((r["das"] for r in _of(delay, who=p, rule="learnt")), "{:.2f}")] for p in _who(delay)]))
    if late := res.get("late"):
        out.append("## A drop that was meant for the piece before\n\nMarathon. A piece locks by itself just before it would have been dropped, and the key hits the next one.\n")
        out.append(_table(["Player", "Such a drop is", "Lines, on average", "To the end", "Such a key, in a run"], [[p, n, f"{_mean(r['lines'] for r in _of(late, who=p, rule=n)):.1f}", _pct(r["won"] for r in _of(late, who=p, rule=n)), f"{_mean(r['late_drops'] for r in _of(late, who=p, rule=n)):.2f}"]
                                                                                                     for p in _who(late) for n in ("taken", "not taken")]))
    if hand := res.get("hands"):
        out.append("## Keys, buttons, a finger and a mouse\n\nThe same players with each of them.\n")
        table = [[p, w, f"{_mean(r['pace'] for r in _of(hand, who=p, by=w, mode='Ultra')):.0f}", _spread(r["lines"] for r in _of(hand, who=p, by=w, mode="Marathon")), _pct(r["won"] for r in _of(hand, who=p, by=w, mode="Marathon")),
                  _spread((r["score"] for r in _of(hand, who=p, by=w, mode="Ultra")), "{:,.0f}"), _per(_of(hand, who=p, by=w), "wrong")] for p in _who(hand) for w in WITH]
        out.append(_table(["Player", "Plays with", "Pieces a minute", "Marathon, lines", "To the end", "Ultra, points", "Put down wrong, of 100"], table))
    if seen := res.get("gestures"):
        names = [k for k in seen[0] if k not in ("device", "fps")]
        out.append("### Does the game understand what a hand meant?\n\n" + _table(["", "Frames a second", *names], [[r["device"], r["fps"], *(f"{r[k]:.1%}" for k in names)] for r in seen]))
    if frames := res.get("frames"):
        out.append("## A slower or a faster picture\n\nMarathon begins at line 110 here, where every moment counts.\n\n" + _table(["Player", "Frames a second", "Marathon, lines", "To the end", "Ultra, points"], [[p, f, _spread(r["lines"] for r in _of(frames, who=p, fps=f, mode="Marathon")), _pct(r["won"] for r in _of(frames, who=p, fps=f, mode="Marathon")),
                                                                                                                                                         _spread((r["score"] for r in _of(frames, who=p, fps=f, mode="Ultra")), "{:,.0f}")] for p in _who(frames) for f in (30, 60, 144)]))
    if told := res.get("told"):
        names = ("drop", "hold", "four", "back", "twist")
        out.append("## What they are told\n\nFour runs of each player, one after the other. Hints in a run, and in how many of the four runs' players each came at all.\n")
        table = []
        for p in _who(told):
            rs = _of(told, who=p)
            people = {(r["seed"], r["mode"]) for r in rs}
            table.append([p, *(f"{_mean(len(r['hinted']) for r in _of(rs, run=i)):.1f}" for i in range(4)), *(_pct(any(n in r["hinted"] for r in rs if (r["seed"], r["mode"]) == one) for one in people) for n in names),
                          f"{sum(r['high'] for r in rs) / max(1, sum(r['pieces'] for r in rs)):.0%}"])
        out.append(_table(["Player", "1st run", "2nd", "3rd", "4th", *(f"*{n}*" for n in names), "Too full for hints"], table))
        out.append("The title a run gets, and the tip under it, by how often:\n")
        table = []
        for p in _who(told):
            rs = _of(told, who=p)
            for what in ("title", "told"):
                c: dict = {}
                for r in rs:
                    c[r[what]] = c.get(r[what], 0) + 1
                table.append([p, "Title" if what == "title" else "Tip", ", ".join(f"{k} {v / len(rs):.0%}" for k, v in sorted(c.items(), key=lambda i: -i[1])[:6])])
        out.append(_table(["Player", "", "Most often"], table))
    if apart := res.get("stones"):
        out.append("## Can the pieces be told apart at a glance?\n\nPhotographed in every hall. *Waits*: the next piece, seen from the corner of the eye. *Falls*: in the window at the highest speed. Both are blurred as an eye would blur them, moved a little, and covered with noise. "
                   "How much noise a glimpse can bear until one in ten is taken for another piece, against what eyes with all colours bear in the same hall: on average, and in the worst hall. And which two are most alike.\n")
        table = []
        full = {(r["hall"], r["place"]): r["bears"] for r in apart if r["vision"] == "all colours"}
        for name in VISIONS:
            line = [name]
            for place in ("waits", "falls"):
                rs = [r for r in apart if r["vision"] == name and r["place"] == place]
                left = {r["hall"]: r["bears"] / full[r["hall"], place] for r in rs}
                near = min(rs, key=lambda r: r["apart"][0])
                line += [f"{_mean(left.values()):.0%}, {min(left.values()):.0%} ({min(left, key=left.get)})", f"{near['apart'][1][0]} and {near['apart'][1][1]} ({near['hall']})"]
            table.append(line)
        out.append(_table(["Eyes with", "Waits: bears", "most alike", "Falls: bears", "most alike"], table))
    if build := res.get("building"):
        out.append("## Frames while the next hall is built\n\nOn this machine, without the drawing itself. Milliseconds.\n")
        out.append(_table(["", "Frames", "The middle one", "95 of 100 under", "The longest five", "Over 16.7"], [[name, len(v), f"{_share(v, 0.5):.1f}", f"{_share(v, 0.95):.1f}", ", ".join(f"{x:.0f}" for x in sorted(v, reverse=True)[:5]), sum(x > 16.7 for x in v)]
                                                                                                             for name, v in (("A hall is being built", build["built"]), ("Nothing is built", build["quiet"]))]))
    if same := res.get("check"):
        out.append(f"## Against the whole program\n\nWhat only shows or sounds is left out above. {len(same)} of these runs, played again through the whole program with the events of a real keyboard: {sum(r['same'] for r in same)} came out the same, to the last point.\n")
    return "\n".join(out)


PARTS = ("runs", "speed", "burning", "delay", "late", "hands", "gestures", "frames", "told", "stones", "building", "check")


def measure(args) -> dict:
    parts = args.only.split(",") if args.only else list(PARTS)
    out: dict = {}
    fresh = multiprocessing.get_context("spawn")        # (OpenGL doesn't survive a process that is split in two)
    if "building" in parts:                             # alone: it measures time
        with ProcessPoolExecutor(1, fresh) as pool:
            out["building"] = pool.submit(building).result()
    with ProcessPoolExecutor(args.jobs) as pool, ProcessPoolExecutor(1, fresh) as painter:
        photos = painter.submit(stones) if "stones" in parts else None
        for part, some in pool.map(one, jobs(parts, args.runs), chunksize=4):
            out.setdefault(part, []).extend(some)
        if photos is not None:
            out["stones"] = photos.result()
    if "gestures" in parts:
        out["gestures"] = gestures(10 * args.runs)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=200, help="runs of each kind of player (fewer for some parts)")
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

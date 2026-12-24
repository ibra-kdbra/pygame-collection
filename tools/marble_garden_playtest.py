"""Measure Marble Garden: how long the courses take against how long the clock gives, what the stars ask for, and what goes wrong.

    python tools/marble_garden_playtest.py                                  # every part, on every core
    python tools/marble_garden_playtest.py --only courses --out report.md   # the parts are listed under --help

The courses are played on the real game logic, without a window, by three made-up players. Each sees the marble a moment late,
decides a few times a second, leans the garden with keys or a stick, and misses by a little, some more than others. They know
the whole course from the start, as anybody does who looks at it before leaning: the clock waits.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import statistics
import sys
import time
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from functools import cache, lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

DT = 1 / 60
PARTS = ("courses", "home", "stick", "attack")

# ``lag``: seconds until what the marble does is seen and answered. ``feel``: how much of that is made up for by knowing how the
# marble runs on. ``beat``: seconds between two decisions. ``pace``: the speed in the open, in cells a second, and ``turn`` in a
# right-angled corner. ``nerve``: the speed beside a hole. ``hand``: how hard a wrong speed is answered. ``brake``: how much of the
# lean is counted on to slow down. ``aim``: how far off the lean is, in degrees, and ``grip``: as a share of itself. ``room``: how
# wide a berth a hole gets, in cells from its middle, and ``fear``: what a cell beside one costs, in cells of a detour.
# ``pause``: seconds of thought after each gem. ``slip``: how many times a minute a key is held for a moment too long.
PLAYERS = {
    "expert": dict(lag=0.18, feel=0.85, beat=0.08, pace=5.0, turn=2.3, nerve=3.3, hand=0.5, brake=0.55, aim=6.0, grip=0.1, room=0.75, fear=0.8, pause=0.0, slip=1.0),
    "average": dict(lag=0.27, feel=0.65, beat=0.13, pace=3.5, turn=1.6, nerve=2.2, hand=0.4, brake=0.4, aim=11.0, grip=0.18, room=0.85, fear=1.5, pause=0.2, slip=4.0),
    "novice": dict(lag=0.35, feel=0.45, beat=0.19, pace=2.5, turn=1.2, nerve=1.5, hand=0.32, brake=0.3, aim=16.0, grip=0.26, room=0.95, fear=3.0, pause=0.5, slip=8.0),
}
WAYS = ((1, 0), (-1, 0), (0, 1), (0, -1))
FINE = 10                                   # samples to a cell on the map of what is in the way
EVENTS = {"bump": "a toadstool", "pad": "a speed plate"}


# ---------------------------------------------------------------- the course, as a player sees it
class Chart:
    """What is in the way on a course, for somebody who gives holes so much ``room`` and shuns the lawn beside them by ``fear``."""

    def __init__(self, course, room: float, fear: float):
        from arcadium.games.marble_tilt.physics import R, centre

        self.course, self.room = course, room
        self.stools = {(int(b[0]), int(b[1])) for b in course.bumper_defs if not (len(b) > 2 and b[2].get("axis"))}
        self.rails = set()
        for b in course.bumper_defs:
            o = b[2] if len(b) > 2 else {}
            if o.get("axis"):
                for k in range(-10, 11):
                    a = o["amp"] * k / 10
                    self.rails.add((int(b[0] + (a if o["axis"] == "x" else 0)), int(b[1] + (a if o["axis"] == "z" else 0))))
        self.near = {(x + dx, z + dz) for x, z in course.holes for dx in (-1, 0, 1) for dz in (-1, 0, 1)} - course.holes
        self.fear = fear
        # where the middle of the marble can be, finely
        self.free = [[self._room_at((i + 0.5) / FINE, (j + 0.5) / FINE, R + 0.03, centre) for i in range(course.w * FINE)] for j in range(course.h * FINE)]
        self.maps = {c: self._map(c) for c in (*course.gems, course.exit)}

    def _room_at(self, x, z, wide, centre) -> bool:
        c, cx, cz = self.course, int(x), int(z)
        for gx in range(cx - 1, cx + 2):
            for gz in range(cz - 1, cz + 2):
                if c.is_wall((gx, gz)):
                    if math.hypot(x - min(max(x, gx), gx + 1), z - min(max(z, gz), gz + 1)) < wide:
                        return False
                elif (gx, gz) in c.holes and math.dist((x, z), centre((gx, gz))) < self.room or (gx, gz) in self.stools and math.dist((x, z), centre((gx, gz))) < 0.7:
                    return False
        return True

    def _against(self, cell, dx, dz) -> bool:
        w = self.course.ramps.get(cell) or self.course.pads.get(cell)
        return w is not None and w[0] * dx + w[1] * dz < -0.1

    def _map(self, goal) -> dict:
        """The way to ``goal`` from everywhere it can be reached from: {cell: (cost, the next cell)}."""
        import heapq

        c, far, todo = self.course, {goal: (0.0, goal)}, [(0.0, goal)]
        while todo:
            d, at = heapq.heappop(todo)
            if d > far[at][0]:
                continue
            for dx, dz in WAYS:
                p = (at[0] - dx, at[1] - dz)
                if c.is_wall(p) or p in c.holes or p in self.stools or self._against(p, dx, dz) or self._against(at, dx, dz):
                    continue
                step = d + 1.0 + self.fear * (p in self.near) + 1.5 * (p in self.rails)
                if step < far.get(p, (1e9,))[0]:
                    far[p] = (step, at)
                    heapq.heappush(todo, (step, p))
        return far

    def cost(self, a, b) -> float:
        return self.maps[b].get(a, (math.inf,))[0]

    def way(self, a, b) -> list:
        out, on = [], self.maps[b]
        while a != b and a in on:
            a = on[a][1]
            out.append(a)
        return out

    def clear(self, x, z, tx, tz) -> bool:
        """Whether the marble can roll straight from one point to the other."""
        dx, dz = tx - x, tz - z
        n = max(1, int(math.hypot(dx, dz) / 0.12))
        d = math.hypot(dx, dz) or 1.0
        free, w, h = self.free, self.course.w * FINE, self.course.h * FINE
        for k in range(1, n + 1):
            px, pz = x + dx * k / n, z + dz * k / n
            i, j = int(px * FINE), int(pz * FINE)
            if not (0 <= i < w and 0 <= j < h):
                return False
            if not free[j][i] and k * 0.12 > 0.3:           # where the marble is now is where it is
                return False
            if self._against((int(px), int(pz)), dx / d, dz / d):
                return False
        return True

    @lru_cache(maxsize=4096)                                # noqa: B019  (charts are kept for as long as the tool runs)
    def order(self, cell, gems: frozenset) -> tuple:
        """The shortest round of every gem that can still be had on the way home, and what it costs."""
        end = self.course.exit
        gems = tuple(sorted(g for g in gems if self.cost(cell, g) < math.inf and self.cost(g, end) < math.inf))
        while True:
            best = {(1 << i, i): (self.cost(cell, g), (g,)) for i, g in enumerate(gems)}
            for _ in range(len(gems) - 1):
                more: dict = {}
                for (mask, i), (d, way) in best.items():
                    for j, g in enumerate(gems):
                        if not mask >> j & 1:
                            to = d + self.cost(gems[i], g)
                            key = (mask | 1 << j, j)
                            if to < more.get(key, (math.inf,))[0]:
                                more[key] = (to, (*way, g))
                best = more
            ends = [(d + self.cost(way[-1], end), way) for d, way in best.values()]
            got = min(ends, default=(math.inf, ()))
            if got[0] < math.inf or not gems:
                return (*got[1], end)
            gems = min((tuple(g for g in gems if g != o) for o in gems), key=lambda left: sum(self.cost(cell, g) for g in left))    # one must be left behind


@cache
def chart(i: int, room: float, fear: float) -> Chart:
    from arcadium.games.marble_tilt.levels import COURSES

    return Chart(COURSES[i], room, fear)


# ---------------------------------------------------------------- the player
class Player:
    """Leans the garden the way somebody would who sees the marble a moment late."""

    def __init__(self, g, kind: str, seed: int, gems: str = "all", stick: bool = False):
        self.g, self.kind, self.rng, self.gems, self.stick = g, PLAYERS[kind], random.Random(seed), gems, stick
        self.enter()

    def enter(self) -> None:
        g = self.g
        self.marble, self.chart = g.marble, chart(g.idx, self.kind["room"], self.kind["fear"])
        self.seen: deque = deque()
        self.t = self.next = self.wait = 0.0
        self.caught = -9.0                                  # when something last came as a surprise
        self.want = (0.0, 0.0)
        self.late = False
        self.slant = self.squeeze = 0.0
        self.got = g.marble.collected
        self.stuck, self.spot = 0.0, (g.marble.x, g.marble.z)

    def _estimate(self) -> tuple[float, float, float, float]:
        """Where the marble is and how it rolls, as this player believes it."""
        mb, k = self.marble, self.kind
        now = (mb.x, mb.z, mb.vx, mb.vz)
        old = self.seen[0][1] if self.seen else now
        sure = 0.0 if self.t - self.caught < k["lag"] else k["feel"]
        return tuple(a + (b - a) * sure for a, b in zip(old, now, strict=True))

    def _route(self, cell) -> tuple[list, tuple]:
        """The cells ahead, and the first place on the way that must not be missed."""
        g, c = self.g, self.chart
        gems = frozenset(self.marble.gems) if self.gems == "all" else frozenset()
        if gems and not self.late:                          # time to go home? Once it is, nothing else counts
            self.late = g.time_left < len(c.way(cell, c.course.exit)) / (0.5 * self.kind["pace"]) + 2.0
        if self.late:
            gems = frozenset()
        goals = c.order(cell, gems)
        path, at = [], cell
        for goal in goals:
            path += c.way(at, goal)
            at = goal
            if len(path) > 30:
                break
        return path or [goals[0]], goals[0]

    def _think(self) -> None:
        from arcadium.games.marble_tilt.physics import G, centre

        k, c, rng = self.kind, self.chart, self.rng
        x, z, vx, vz = self._estimate()
        cell = (int(x), int(z))
        if cell not in c.maps[c.course.exit]:                # over a hole's edge, or in a stream there is no way back from
            cell = min(c.maps[c.course.exit], key=lambda q: math.dist(centre(q), (x, z)))
            path, goal = [cell, *self._route(cell)[0]], cell
        else:
            path, goal = self._route(cell)
        # the furthest point of the way that can be rolled to straight
        last = path.index(goal) if goal in path else 0
        aim = 0
        for i in range(last + 1):
            if c.clear(x, z, *centre(path[i])):
                aim = i
            elif i > aim + 6:
                break
        ax, az = centre(path[aim])
        dx, dz = ax - x, az - z
        d = math.hypot(dx, dz) or 1e-6
        # how fast: what can be braked for the corner there, and less beside a hole
        speed = k["pace"]
        if aim + 1 < len(path):
            q = centre(path[min(aim + 2, len(path) - 1)])
            bx, bz = q[0] - ax, q[1] - az
            n = math.hypot(bx, bz)
            bend = 1.0 if n < 1e-6 else (1.0 - (dx * bx + dz * bz) / (d * n)) / 2.0         # 0 straight on, 0.5 a right angle, 1 back again
            corner = k["pace"] + (k["turn"] - k["pace"]) * min(1.0, bend * 2.0)
            speed = min(speed, math.sqrt(corner * corner + 2.0 * G * k["brake"] * max(0.0, d - 0.3)))
        lead = (int(x + vx * 0.25), int(z + vz * 0.25))
        if cell in c.near or lead in c.near or lead in c.course.holes:
            speed = min(speed, k["nerve"])
        lx, lz = (dx / d * speed - vx) * k["hand"], (dz / d * speed - vz) * k["hand"]
        # the hand is a little off, and stays off the same way for a while
        self.slant = 0.7 * self.slant + 0.7 * rng.gauss(0, math.radians(k["aim"]))
        self.squeeze = 0.7 * self.squeeze + 0.7 * rng.gauss(0, k["grip"])
        much, ang = math.hypot(lx, lz) * max(0.2, 1.0 + self.squeeze), math.atan2(lz, lx) + self.slant
        lx, lz = math.cos(ang) * much, math.sin(ang) * much
        if self.stick:
            n = max(1.0, math.hypot(lx, lz))
            self.want = (lx / n, lz / n)
        else:                                               # arrow keys: down or not
            kx, kz = ((lx > 0.3) - (lx < -0.3)) * 1.0, ((lz > 0.3) - (lz < -0.3)) * 1.0
            n = max(1.0, math.hypot(kx, kz))
            self.want = (kx / n, kz / n)

    def act(self) -> tuple[float, float]:
        g, k = self.g, self.kind
        if g.marble is not self.marble:
            self.enter()
        self.t += DT
        if g.phase not in ("ready", "run"):
            self.seen.clear()                               # the marble comes back somewhere else, and nobody misses that
            self.want = (0.0, 0.0)
            return self.want
        mb = self.marble
        self.seen.append((self.t, (mb.x, mb.z, mb.vx, mb.vz)))
        while self.seen[0][0] < self.t - k["lag"]:
            self.seen.popleft()
        if any(e[0] in ("bump", "pad") or (e[0] == "hit" and e[1] > 3.0) for e in mb.events):
            self.caught = self.t
        if mb.collected != self.got:
            self.got, self.wait = mb.collected, k["pause"] * self.rng.uniform(0.4, 1.6)
        self.wait -= DT
        self.next -= DT
        if self.next <= 0.0:
            self.next = k["beat"] * self.rng.uniform(0.7, 1.3)
            if self.want != (0.0, 0.0) and self.rng.random() < k["slip"] / 60.0 * k["beat"]:
                self.next = self.rng.uniform(0.3, 0.6)      # the same lean for longer than was meant
            elif self.wait > 0.0:
                self.want = (0.0, 0.0)
            else:
                self._think()
        return self.want


# ---------------------------------------------------------------- runs
_APP: dict = {}


def _game(mode: str):
    """The game itself, launched once in each process."""
    if not _APP:
        from arcadium.app import App
        from arcadium.core.storage import Storage

        _APP["app"] = App(headless=True, audio=False, storage=Storage(memory=True))
    if _APP.get("mode") != mode:
        from arcadium.games.base import by_id

        _APP["app"].launch(by_id("marble_tilt"), mode)
        _APP["mode"], _APP["game"] = mode, _APP["app"].current_game
    return _APP["game"]


def close() -> None:
    """Done with the game."""
    if _APP:
        _APP["app"].running = False
        _APP.clear()


def _roll(g, bot, log: dict) -> None:
    """One frame, and what it brought."""
    was, mb = g.phase, g.marble
    g._update_play(DT)
    log["t"] += DT
    if was not in ("ready", "run") or g.marble is not mb:
        return
    for e in mb.events:
        if e[0] in ("bump", "pad"):
            log["last"] = (log["t"], e[0])
            log[e[0]] += 1
        elif e[0] == "fall":
            when, what = log["last"]
            log["falls"].append((EVENTS[what] if log["t"] - when < 1.2 else "the player", log["t"] - log["back"] < 1.5, *e[1]))
    if was == "run":
        log["way"] += math.hypot(mb.vx, mb.vz) * DT
        if math.dist((mb.x, mb.z), log["spot"][1]) > 0.8:
            log["spot"] = (log["t"], (mb.x, mb.z))
        log["still"] = max(log["still"], log["t"] - log["spot"][0])


def _log(g) -> dict:
    return dict(t=0.0, falls=[], last=(-9.0, ""), back=-9.0, bump=0, pad=0, way=0.0, spot=(0.0, (g.marble.x, g.marble.z)), still=0.0)


def play(kind: str, i: int, seed: int, gems: str = "all", stick: bool = False, limit: float | None = None) -> dict:
    """One go at a course."""
    g = _game("Courses")
    g.data["courses"] = {}
    g.load_course(i)
    if limit:
        g.limit = g.time_left = limit
    bot = Player(g, kind, seed * 7919 + i * 101 + list(PLAYERS).index(kind), gems, stick)
    g._read_input = bot.act
    log = _log(g)
    while g.phase not in ("win", "lose") and log["t"] < 400:
        was = g.phase
        _roll(g, bot, log)
        if was == "fall" and g.phase == "run":
            log["back"] = log["t"]
    won = g.phase == "win"
    return dict(player=kind, course=i, seed=seed, gems=gems, stick=stick, won=won, time=g.run_time, left=g.time_left, limit=g.limit, got=g.marble.collected,
                all=g.total_gems, stars=g.done["stars"] if won else 0, used=g.done["used"] if won else None, falls=log["falls"], bumps=log["bump"], way=log["way"],
                still=log["still"], title=g.ending()[0])


def attack(kind: str, seed: int, gems: str = "all") -> dict:
    """All twelve in a row, as Time Attack has it."""
    _APP.pop("mode", None)
    g = _game("Time Attack")
    bot = Player(g, kind, seed * 7919 + 1300 + list(PLAYERS).index(kind), gems)
    g._read_input = bot.act
    log, real, course, falls = _log(g), 0.0, [], 0
    mb = g.marble
    while not g.over and log["t"] < 1500:
        was = g.phase
        _roll(g, bot, log)
        real += DT
        if was == "run" and g.phase in ("win", "lose"):
            course.append((g.idx, g.phase == "win", g.time_left, g.limit))
            falls += g.falls
        if g.marble is not mb:
            mb, log["spot"] = g.marble, (log["t"], (g.marble.x, g.marble.z))
    _APP.pop("mode", None)
    return dict(player=kind, seed=seed, gems=gems, won=g.ta_idx >= 12, courses=g.ta_idx, total=g.ta_ms / 1000, real=real, falls=falls, log=course)


def job(a) -> tuple:
    what, *rest = a
    return what, (attack if what == "attack" else play)(*rest)


# ---------------------------------------------------------------- the report
def _median(xs):
    xs = list(xs)
    return statistics.median(xs) if xs else 0.0


def _mean(xs):
    xs = list(xs)
    return statistics.fmean(xs) if xs else 0.0


def _share(xs, q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else 0.0


def _table(head: list, rows: list) -> str:
    return "\n".join(["| " + " | ".join(map(str, r)) + " |" for r in (head, ["---"] * len(head), *rows)]) + "\n"


def _name(i: int) -> str:
    from arcadium.games.marble_tilt.levels import COURSES

    return f"{i + 1} {COURSES[i].name}"


def _pick(rows, **kw) -> list:
    return [r for r in rows if all(r[k] == v for k, v in kw.items())]


def _middle(rows, key: str) -> str:
    """The middle of what the runs that got home needed."""
    home = [r[key] for r in rows if r["won"]]
    return f"{_median(home):.0f}" if home else "none"


def _pct(xs) -> str:
    return f"{_mean(xs):.0%}"


def _players(rows) -> list:
    return [p for p in PLAYERS if any(r["player"] == p for r in rows)]


def _triple(rows, players, f) -> str:
    return " / ".join(f(_pick(rows, player=p)) for p in players)


def report(res: dict, args) -> str:
    from arcadium.games.marble_tilt.physics import FALL_PENALTY, GEM_BONUS

    out = ["# Marble Garden playtest measurements\n",
           "Written by `tools/marble_garden_playtest.py`. The players are made up: see the file for how each one sees and leans.\n"]
    if rows := res.get("courses"):
        who = _players(rows)
        names = " / ".join(who)
        out.append(f"## The courses, going for every gem\n\n{args.runs} goes for each player on each course, with arrow keys. Each cell is {names}. *Time* is what the "
                   f"clock counts: with {GEM_BONUS:g} s off for each gem and {FALL_PENALTY:g} s added for each fall.\n")
        table = []
        for i in sorted({r["course"] for r in rows}):
            rs = _pick(rows, course=i)
            table.append([_name(i), f"{rs[0]['limit']:.0f} s", _triple(rs, who, lambda q: _middle(q, "time")), _triple(rs, who, lambda q: _pct(r["won"] for r in q)),
                          _triple(rs, who, lambda q: _middle(q, "used")), _triple(rs, who, lambda q: f"{_median(r['left'] / r['limit'] for r in q):.0%}"),
                          _triple(rs, who, lambda q: _pct(r["stars"] >= 2 for r in q)), _triple(rs, who, lambda q: _pct(r["stars"] == 3 for r in q)),
                          _triple(rs, who, lambda q: f"{_mean(len(r['falls']) for r in q):.1f}")])
        out.append(_table(["Course", "Limit", "Rolling, s", "Home", "Time, s", "Left on the clock", "Two stars or more", "Three stars", "Falls"], table))
        out.append("## What it takes to open and to finish the garden\n\nFrom the shares above: goes until each course is cleared once, goes until each has all its "
                   "stars, and the time in play that is.\n")
        table = []
        for p in who:
            goes, never = [0.0, 0.0, 0.0, 0.0], 0
            for i in sorted({r["course"] for r in rows}):
                rs = _pick(rows, course=i, player=p)
                each = _mean(r["time"] for r in rs) + 5.0
                never += not any(r["stars"] == 3 for r in rs)
                for k, least in ((0, 1), (2, 3)):
                    n = 1.0 / max(0.5 / len(rs), _mean(r["stars"] >= least for r in rs))
                    goes[k] += n
                    goes[k + 1] += n * each / 60
            table.append([p, f"{goes[0]:.0f}", f"{goes[1]:.0f} min", *((f"none of {args.runs} on {never} courses", "only with practice") if never else (f"{goes[2]:.0f}", f"{goes[3]:.0f} min"))])
        out.append(_table(["Player", "Goes to clear all twelve", "In", "Goes to win all 36 stars", "In"], table))
        out.append("## Falls\n\nA fall is put down to a toadstool or a plate if one was touched in the 1.2 s before. *At once* is within 1.5 s of coming back from the fall before.\n")
        table = []
        for i in sorted({r["course"] for r in rows}):
            rs = _pick(rows, course=i)
            falls = [f for r in rs for f in r["falls"]]
            if falls:
                where: dict = {}
                for f in falls:
                    where[f[2], f[3]] = where.get((f[2], f[3]), 0) + 1
                worst = sorted(where.items(), key=lambda t: -t[1])[:3]
                table.append([_name(i), len(falls), *(_pct(f[0] == w for f in falls) for w in ("the player", *EVENTS.values())), _pct(f[1] for f in falls),
                              ", ".join(f"{c} {n / len(falls):.0%}" for c, n in worst)])
        out.append(_table(["Course", "Falls", "By the player", *("After " + w for w in EVENTS.values()), "At once", "The holes that take most"], table))
        still = [r for r in rows if r["still"] > 6.0]
        out.append(f"**Stuck:** the marble stayed within 0.8 of a cell for more than 6 s in {len(still)} of {len(rows)} goes"
                   + (": " + ", ".join(sorted({f"{_name(r['course'])} ({r['player']}, {r['still']:.0f} s)" for r in still})[:12]) if still else "") + ".\n")
    if home := res.get("home"):
        out.append("## Are the gems worth it?\n\nStraight for the cup against every gem first: the time on the clock, and the stars.\n")
        table = []
        for i in sorted({r["course"] for r in home}):
            row = [_name(i)]
            for p in _players(home):
                a, b = _pick(home, course=i, player=p), _pick(res.get("courses", []), course=i, player=p)
                row += [f"{_middle(a, 'used')} / {_middle(b, 'used')}", f"{_pct(r['stars'] >= 2 for r in a)} / {_pct(r['stars'] >= 2 for r in b)}"]
            table.append(row)
        out.append(_table(["Course", *(t for p in _players(home) for t in (f"{p}: time, s", "second star"))], table))
    if stick := res.get("stick"):
        out.append("## Keys against a stick\n\nThe same players with a stick or a finger, which lean by degrees, going for every gem. Each cell is keys / stick.\n")
        table = []
        for i in sorted({r["course"] for r in stick}):
            row = [_name(i)]
            for p in _players(stick):
                a, b = _pick(res.get("courses", []), course=i, player=p), _pick(stick, course=i, player=p)
                row += [f"{_pct(r['won'] for r in a)} / {_pct(r['won'] for r in b)}", f"{_middle(a, 'used')} / {_middle(b, 'used')}"]
            table.append(row)
        out.append(_table(["Course", *(t for p in _players(stick) for t in (f"{p}: home", "time, s"))], table))
    if ta := res.get("attack"):
        out.append("## Time Attack\n\nAll twelve in a row; when the clock runs out on one, the run is over.\n")
        table = []
        for p in _players(ta):
            for way in ("all", "home"):
                rs = _pick(ta, player=p, gems=way)
                if not rs:
                    continue
                done = [r for r in rs if r["won"]]
                ends: dict = {}
                for r in rs:
                    if not r["won"]:
                        ends[r["courses"]] = ends.get(r["courses"], 0) + 1
                table.append([p, {"all": "every gem", "home": "straight home"}[way], len(rs), _pct(r["won"] for r in rs), f"{_median(r['courses'] for r in rs):.0f}",
                              f"{_median(r['total'] for r in done) / 60:.1f} min" if done else "none", f"{min((r['total'] for r in done), default=0) / 60:.1f} min" if done else "none",
                              f"{_median(r['real'] for r in rs) / 60:.1f} min", ", ".join(f"{_name(i)} {n}" for i, n in sorted(ends.items(), key=lambda t: -t[1])[:3]) or "nowhere"])
        out.append(_table(["Player", "Way", "Runs", "All twelve", "Courses cleared", "Total", "Best total", "A run takes", "Most go out on"], table))
    return "\n".join(out)


def measure(args) -> dict:
    parts = args.only.split(",") if args.only else list(PARTS)
    who = args.players.split(",")
    courses = [int(c) - 1 for c in args.courses.split(",")] if args.courses else list(range(12))
    n = args.runs
    todo: list = []
    if {"courses", "home", "stick"} & set(parts):                               # the other two are held against it
        todo += [("courses", p, i, s) for s in range(n) for p in who for i in courses]
    if "home" in parts:
        todo += [("home", p, i, s, "none") for s in range(max(1, n // 2)) for p in who if p != "novice" for i in courses]
    if "stick" in parts:
        todo += [("stick", p, i, s, "all", True) for s in range(max(1, n // 2)) for p in who if p != "expert" for i in courses]
    if "attack" in parts:
        todo += [("attack", p, s, way) for s in range(max(1, n // 2)) for p in who for way in (("all", "home") if p == "expert" else ("all",))]
    out: dict = {}
    with ProcessPoolExecutor(args.jobs) as pool:
        for what, row in pool.map(job, todo, chunksize=4):
            out.setdefault(what, []).append(row)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=40, help="goes per player and course (half as many for the other parts)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--players", default="expert,average,novice", help=f"of {', '.join(PLAYERS)}")
    ap.add_argument("--courses", help="only these courses, such as 1,5,12")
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

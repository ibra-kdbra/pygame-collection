"""Measure Tumble Block: how hard each level is, whether they come in a good order, what a fall, a hint and an undo are worth, and how quick a hand the controls can follow.

    python tools/tumble_block_playtest.py                                 # every part, on every core
    python tools/tumble_block_playtest.py --only levels --out report.md   # the parts are listed under --help

Three made-up players see where home is and what is in the way, but not how the block will lie when it gets there. They roll it on
in their heads for as many positions as they can keep there, go to the one that looks best, and look again. What they find out
about a place stays with them (this is RTAA*, a search made for looking ahead only a little). Now and then they take an edge for
a floor or press the wrong key. How far a person sees ahead is assumed, so one part changes all that is assumed, one after the other.
Levels are played by the game's own rules, roll by roll. ``check`` plays some goes again in the game itself, and ``hands``
presses the keys there.
"""

from __future__ import annotations

import argparse
import copy
import heapq
import json
import os
import random
import statistics
import sys
import time
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

PARTS = ("levels", "others", "stars", "ideas", "hints", "hands", "check")
FALL, HOME = "fall", "home"
LOST = 2000                                 # rolls after which a go is given up
GOES = 12                                   # goes at a level to win its three stars

# ``ahead``: how many positions are thought through before a plan is made. ``blur``: how far off the look of a position is (one
# standard deviation, in rolls). ``forget``: how often something learnt about a place is gone again, per roll. ``misread``: how
# often a deadly roll looks safe, until it was tried. ``slip``: how often another key is pressed than was meant. ``undo``: how
# often a way back is taken with undo and not by rolling. ``think`` and ``mull``: seconds for a plan, and for each position in
# it. ``pace``: seconds from one roll to the next.
PLAYERS = {
    "expert": dict(ahead=60, blur=0.5, forget=0.0, misread=0.003, slip=0.002, undo=0.9, think=0.8, mull=0.1, pace=0.3),
    "average": dict(ahead=14, blur=1.0, forget=0.004, misread=0.015, slip=0.006, undo=0.4, think=1.2, mull=0.25, pace=0.45),
    "novice": dict(ahead=5, blur=1.8, forget=0.015, misread=0.05, slip=0.015, undo=0.1, think=1.5, mull=0.4, pace=0.65),
}
OTHERS = {                                  # the same players with one thing about them changed
    "sees half as far": lambda p: dict(ahead=max(2, p["ahead"] // 2)),
    "sees twice as far": lambda p: dict(ahead=p["ahead"] * 2),
    "judges better": lambda p: dict(blur=p["blur"] / 2),
    "judges worse": lambda p: dict(blur=p["blur"] * 1.7),
    "forgets nothing": lambda p: dict(forget=0.0),
    "forgets more": lambda p: dict(forget=p["forget"] * 2 + 0.002),
    "never slips": lambda p: dict(misread=0.0, slip=0.0),
}
SINK, DROP, RISE = 0.95, 0.6, 1.0           # seconds the game takes for a fall, for the block to come down again, and for a level to rise


# ---------------------------------------------------------------- a level, as it is and as it looks
class Maze:
    """Every position of a level with where each roll leads, and how far from home it looks."""

    def __init__(self, level):
        from arcadium.games.block_roll import rules

        self.level, self.start = level, level.initial()
        self.moves: dict = {self.start: ()}
        queue = deque([self.start])
        while queue:
            s = queue.popleft()
            out = {}
            for cube in ((0,) if s[0] == 0 else (0, 1)):
                for d in range(4):
                    r = rules.step(level, s, d, cube)
                    if r is None:
                        continue
                    to = FALL if r.fell else HOME if r.won else r.state
                    out[(None if s[0] == 0 else cube, d)] = to
                    if not (r.fell or r.won) and to not in self.moves:
                        self.moves[to] = ()
                        queue.append(to)
            self.moves[s] = out
        self.looks = self._looks()

    def _walk(self, goals: dict) -> dict:
        """How many steps it is on foot to the nearest of ``goals``, for every floor and every way the bridges can be. Plates are
        pressed if one likes: this is what can be seen, not what can be done."""
        from arcadium.games.block_roll import rules

        level, far, queue = self.level, dict(goals), deque(goals)
        while queue:
            c, up = at = queue.popleft()
            kind, group = level.tiles[c]
            other = (c, up ^ 1 << group)
            if kind in (rules.SOFT, rules.HARD) and other not in far:
                far[other] = far[at]
                queue.appendleft(other)
            for dx, dz in rules.DIRS:
                n = ((c[0] + dx, c[1] + dz), up)
                if n not in far and level.has_floor(*n):
                    far[n] = far[at] + 1
                    queue.append(n)
        return far

    def _looks(self) -> dict:
        """How many rolls from home a position looks: three floors take two rolls."""
        from arcadium.games.block_roll import rules

        level, never = self.level, 99
        ups = range(1 << (max(level.groups, default=-1) + 1))
        home = self._walk({(level.goal, up): 0 for up in ups})
        if level.has_tele:                          # the cubes have to meet, and then get there together
            ring = next(c for c, t in level.tiles.items() if t[0] == rules.TELE)
            ringed = self._walk({(ring, up): 0 for up in ups})
            meet = {c: self._walk({(c, 0): 0}) for c in level.tiles}

            def apart(a, b):
                return max(0, meet[b].get((a, 0), never) - 1) + min(home.get((a, 0), never), home.get((b, 0), never)) / 1.5

            after = apart(*level.cube_spawn) + 1
        out = {}
        for s in self.moves:
            if s[0] == 1:
                out[s] = apart((s[1], s[2]), (s[3], s[4]))
                continue
            on = [(c, s[-1]) for c in rules.cells(s)]
            out[s] = min(home.get(c, never) for c in on) / 1.5
            if level.has_tele:
                out[s] = min(out[s], min(ringed.get(c, never) for c in on) / 1.5 + after)
        return out


# ---------------------------------------------------------------- a player
class Player:
    """Somebody at one level. What was found out stays from one go to the next."""

    def __init__(self, maze: Maze, kind: str | dict, seed: int):
        self.__dict__.update(PLAYERS[kind] if isinstance(kind, str) else kind)
        self.maze, self.rnd = maze, random.Random(f"player {seed}")
        self.learnt: dict = {}              # position -> at least so many rolls from home
        self.eye: dict = {}                 # position -> how far off it is judged
        self.fooled: dict = {}              # deadly roll -> whether it looks safe
        self.ways: dict = {}                # position -> the rolls that were made there

    def feels(self, s) -> float:
        """How many rolls from home a position feels."""
        if s not in self.eye:
            self.eye[s] = self.rnd.gauss(0.0, self.blur)
        return max(self.learnt.get(s, 0.0), 0.5, self.maze.looks[s] + self.eye[s])

    def plan(self, s) -> tuple[list, int]:
        """The rolls to make from here, [(roll, where it should lead)], and how many positions that took to think of."""
        rnd, moves = self.rnd, self.maze.moves
        far, came, done = {s: 0}, {}, []
        queue = [(self.feels(s), 0, rnd.random(), s)]
        while True:
            f, _, _, u = heapq.heappop(queue)
            if u in done:
                continue
            if u == HOME or u not in moves or len(done) >= self.ahead:          # home, a step into nothing that looks safe, or as far as one can see
                break
            done.append(u)
            for roll, to in moves[u].items():
                if to == FALL:
                    if self.fooled.setdefault((u, roll), rnd.random() < self.misread) is False:
                        continue
                    to, feels = (u, roll), max(0.0, self.feels(u) - 1.0)
                else:
                    feels = 0.0 if to == HOME else self.feels(to)
                if far[u] + 1 < far.get(to, LOST):
                    far[to], came[to] = far[u] + 1, (u, roll)
                    heapq.heappush(queue, (far[to] + feels, -far[to], rnd.random(), to))
        for c in done:                                                          # it is at least that far from all of these
            self.learnt[c] = max(self.learnt.get(c, 0.0), f - far[c])
        way = []
        while u != s:
            before, roll = came[u]
            way.append((roll, u))
            u = before
        return way[::-1], len(done)

    def way_back(self, to) -> list:
        """From the start to where one has been, the shortest way one knows."""
        came, queue = {self.maze.start: None}, deque([self.maze.start])
        while queue and to not in came:
            u = queue.popleft()
            for roll, v in self.ways.get(u, {}).items():
                if v not in came:
                    came[v] = (u, roll)
                    queue.append(v)
        way = []
        while came.get(to):
            before, roll = came[to]
            way.append((roll, to))
            to = before
        return way[::-1]

    def go(self, step_back: bool) -> dict:
        """One go at the level, from the start to home. ``step_back``: a fall costs a step, not the whole way."""
        maze, rnd = self.maze, self.rnd
        s, trail = maze.start, [maze.start]                 # ``trail``: what undo can take back
        spent, rolls, again, falls, undos, log = RISE, 0, 0, 0, 0, []
        known: list = []                                    # the way back after a fall
        while rolls < LOST:
            if known:
                way, known, going_back = known, [], True
            else:
                (way, n), going_back = self.plan(s), False
                spent += self.think + self.mull * n
            for roll, meant in way:
                if meant in trail and rnd.random() < self.undo:
                    n = len(trail) - 1 - trail.index(meant)
                    undos, spent = undos + n, spent + 0.2 * n
                    del trail[len(trail) - n:]
                    log += ["undo"] * n
                    s = meant
                    continue
                if rnd.random() < self.slip:
                    roll = rnd.choice(list(maze.moves[s]))
                rolls, again, spent = rolls + 1, again + going_back, spent + self.pace
                log.append(roll)
                to = maze.moves[s][roll]
                if to == FALL:
                    falls, spent = falls + 1, spent + SINK + DROP
                    self.fooled[(s, roll)] = False
                    if not step_back:
                        known, trail, s = self.way_back(s), [maze.start], maze.start
                    break
                if to == HOME:
                    return dict(home=True, moves=len(trail), rolls=rolls, again=again, falls=falls, undos=undos, time=spent, log=log)
                self.ways.setdefault(s, {})[roll] = to
                s = to
                trail.append(s)
                for c in [c for c in self.learnt if self.forget and rnd.random() < self.forget]:
                    del self.learnt[c]
                if s != meant:
                    break
        return dict(home=False, moves=len(trail) - 1, rolls=rolls, again=again, falls=falls, undos=undos, time=spent, log=log)

    def look_again(self) -> None:
        """Before another go: what was judged wrongly may be judged better this time."""
        self.eye = {}
        self.learnt = {c: v * 0.8 for c, v in self.learnt.items()}


# ---------------------------------------------------------------- in the game itself
_APP: dict = {}


def _game():
    if not _APP:
        from arcadium.app import App
        from arcadium.core.storage import Storage
        from arcadium.games.base import by_id

        _APP["app"] = App(headless=True, audio=False, engine=False, storage=Storage(memory=True))
        _APP["app"].storage.game("block_roll")["seen_help"] = True
        _APP["app"].launch(by_id("block_roll"))
    app = _APP["app"]
    return app, app.current_game


def close() -> None:
    """Done with the game."""
    if _APP:
        _APP["app"].running = False
        _APP.clear()


def _open(i: int):
    app, g = _game()
    while app.top is not g:
        app.pop()
    g.over, g._results = False, None
    g.load_level(i)
    app.step(80, 1 / 60)
    return app, g


def _still(app, g) -> None:
    for _ in range(400):
        if g.phase in ("idle", "win"):
            return
        app.step(1, 1 / 60)


def played(i: int, log: list) -> dict:
    """The same rolls and undos in the game: what it counted."""
    app, g = _open(i)
    for do in log:
        if do == "undo":
            g._undo()
        else:
            cube, d = do
            if cube is not None and cube != g.active:
                g._set_active(cube)
            g._start_roll(d)
        _still(app, g)
    return dict(home=g.phase == "win", moves=g.moves, undos=g.undos, falls=g.falls)


def steps_back() -> bool:
    """What the game does after a fall: whether the block comes back to where it was, or to the start."""
    from arcadium.games.block_roll import rules
    from arcadium.games.block_roll.levels import LEVELS

    app, g = _open(1)
    g._start_roll(rules.solve(LEVELS[1])[0][1])
    _still(app, g)
    before = g.state
    d = next(d for d in range(4) if rules.step(LEVELS[1], before, d).fell)
    g._start_roll(d)
    _still(app, g)
    return g.state == before


def _keys(g, d: int) -> int:
    import pygame

    return (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT)[next(s for s in range(4) if g._grid_dir(s) == d)]


def _press(key: int, down: bool) -> None:
    import pygame

    pygame.event.post(pygame.event.Event(pygame.KEYDOWN if down else pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))


def typed(i: int, rate: float) -> str:
    """Somebody who knows the way types it, so many keys a second: "home", "fall", or "stuck" when a roll got lost."""
    import pygame

    from arcadium.games.block_roll import rules
    from arcadium.games.block_roll.levels import LEVELS

    app, g = _open(i)
    keys, at, s, active = [], 0.0, LEVELS[i].initial(), 0
    for cube, d in rules.solve(LEVELS[i]):
        for key in ([pygame.K_TAB] if cube not in (None, active) else []) + [_keys(g, d)]:
            keys.append((at, key))
            at += 1 / rate
        r = rules.step(LEVELS[i], s, d, cube or 0)
        s, active = r.state, 0 if r.split or cube is None else cube
        if r.split:                                             # nobody types on before the cubes can be seen
            at += 1.0
    for n in range(int((at + 4) * 60)):
        while keys and n / 60 >= keys[0][0]:
            key = keys.pop(0)[1]
            _press(key, True)
            _press(key, False)
        app.step(1, 1 / 60)
        if g.phase == "win" or g.falls:
            break
    return HOME if g.phase == "win" else FALL if g.falls else "stuck"


def held(i: int, seconds: float) -> int:
    """How often the block falls when the key of the first roll is held down for so long."""
    from arcadium.games.block_roll import rules
    from arcadium.games.block_roll.levels import LEVELS

    app, g = _open(i)
    key = _keys(g, rules.solve(LEVELS[i])[0][1])
    _press(key, True)
    app.step(int(seconds * 60), 1 / 60)
    _press(key, False)
    app.step(150, 1 / 60)
    return g.falls


def asked(i: int) -> dict:
    """Somebody who asks for a hint before every roll, and does what it says: the stars, and how long the way was."""
    app, g = _open(i)
    n = 0
    while g.phase != "win" and n < 100:
        g._show_hint()
        cube, d = g.hint
        if cube is not None and cube != g.active:
            g._set_active(cube)
            g.hint = (cube, d)
        g._start_roll(d)
        _still(app, g)
        n += 1
    app.step(200, 1 / 60)
    got = g._stars(i)
    return dict(level=i, stars=got, hints=g.hints, moves=n)


# ---------------------------------------------------------------- measuring
def stars(moves: int, par: int) -> int:
    from arcadium.games.block_roll.game import stars_for

    return stars_for(moves, par)


_MAZES: dict = {}


def maze(i: int, idea: str = "") -> Maze:
    """A level; ``idea``: without what makes it special, clay ("clay") or bridges that have to be brought up ("bridge")."""
    from arcadium.games.block_roll import rules
    from arcadium.games.block_roll.levels import LEVELS

    if (i, idea) not in _MAZES:
        level = LEVELS[i]
        if idea:
            level = copy.copy(level)
            level.tiles = {c: (rules.NORMAL, 0) if t[0] == (rules.FRAGILE if idea == "clay" else rules.BRIDGE) else t for c, t in level.tiles.items()}
        _MAZES[i, idea] = Maze(level)
    return _MAZES[i, idea]


def job(todo: tuple) -> tuple:
    """One part of the work, in a process of its own: (what, its rows)."""
    from arcadium.games.block_roll import rules
    from arcadium.games.block_roll.levels import PARS

    part, what, *rest = todo
    if part == "go":
        i, who, seeds, back, change = rest
        kind = PLAYERS[who] | (OTHERS[change](PLAYERS[who]) if change else {})
        rows = []
        for seed in seeds:
            r = Player(maze(i), kind, seed).go(back)
            r.pop("log")
            rows.append(dict(r, level=i, player=who, change=change, stars=stars(r["moves"], PARS[i]) if r["home"] else 0))
        return what, rows
    if part == "goes":
        i, who, seeds, back, undo = rest
        rows = []
        for seed in seeds:
            one, best, spent = Player(maze(i), PLAYERS[who] | dict(undo=undo), seed), [], 0.0
            for _ in range(GOES):
                r = one.go(back)
                spent += r["time"]
                best.append(max(best[-1] if best else 0, stars(r["moves"], PARS[i]) if r["home"] else 0))
                if best[-1] == 3:
                    break
                one.look_again()
            rows.append(dict(level=i, player=who, undo=undo, best=best, time=spent))
        return what, rows
    if part == "ideas":
        i, who, seeds, back, idea = rest
        m = maze(i, idea)
        way = rules.solve(m.level)
        return what, [dict(level=i, player=who, idea=idea, fewest=len(way), time=statistics.median(Player(m, who, seed).go(back)["time"] for seed in seeds))]
    if part == "check":
        i, who, seed, back = rest
        r = Player(maze(i), who, seed).go(back)
        g = played(i, r["log"])
        want = dict(home=r["home"], moves=r["moves"], undos=r["undos"], falls=r["falls"])
        close()
        return what, [g == want]
    if part == "hands":
        rate, some = rest
        rows = [dict(rate=rate, level=i, end=typed(i, rate)) for i in some]
        close()
        return what, rows
    if part == "held":
        seconds, some = rest
        rows = [dict(seconds=seconds, level=i, falls=held(i, seconds)) for i in some]
        close()
        return what, rows
    if part == "hints":
        rows = [asked(i) for i in rest[0]]
        close()
        return what, rows
    raise ValueError(part)


def measure(args) -> dict:
    from arcadium.games.block_roll import rules
    from arcadium.games.block_roll.levels import LEVELS, PARS

    parts = args.only.split(",") if args.only else list(PARTS)
    who, n, every = args.players.split(","), args.runs, range(len(LEVELS))
    back = steps_back() if args.fall == "game" else args.fall == "step"
    close()
    seeds, half = tuple(range(n)), tuple(range(max(1, n // 2)))
    todo: list = []
    if "check" in parts:
        todo += [("check", "check", i, p, 7, back) for i in every for p in who]
    if "hands" in parts:
        todo += [("hands", "hands", r, tuple(every)) for r in (3, 4, 5, 6, 7, 8)] + [("held", "held", t, tuple(range(18))) for t in (0.3, 0.6, 1.0, 3.0)]
    if "hints" in parts:
        todo += [("hints", "hints", tuple(every)[k::4]) for k in range(4)]
    if "levels" in parts:
        todo += [("go", "levels", i, p, seeds, b, "") for b in {back, False} for i in every for p in who]
    if "others" in parts:
        todo += [("go", "others", i, p, half, back, c) for i in every for p in who for c in OTHERS]
    if "stars" in parts:
        todo += [("goes", "stars", i, p, half, back, u) for i in every for p in who for u in (0.0, 1.0)]
    if "ideas" in parts:
        kinds = [{t[0] for t in lv.tiles.values()} for lv in LEVELS]
        todo += [("ideas", "ideas", i, p, seeds, back, idea) for i in every for p in who for idea in ("", "clay", "bridge")
                 if not idea or (rules.FRAGILE if idea == "clay" else rules.BRIDGE) in kinds[i]]
    out: dict = {"back": back, "parts": parts, "names": [lv.name for lv in LEVELS], "worlds": [lv.world for lv in LEVELS], "pars": list(PARS)}
    with ProcessPoolExecutor(args.jobs) as pool:
        for (part, _what, *rest), (what, rows) in zip(todo, pool.map(job, todo), strict=True):
            if part == "go" and what == "levels":
                what = "levels" if rest[3] == back else "to the start"
            out.setdefault(what, []).extend(rows)
    if back is False and "levels" in out:
        out["to the start"] = out["levels"]
    return out


# ---------------------------------------------------------------- the report
def _mid(xs) -> float:
    return statistics.median(list(xs))


def _mean(xs) -> float:
    xs = list(xs)
    return sum(xs) / max(1, len(xs))


def _table(head: list, rows: list) -> str:
    return "\n".join(["| " + " | ".join(map(str, r)) + " |" for r in (head, ["---"] * len(head), *rows)]) + "\n"


def _who(rows) -> list:
    return [p for p in PLAYERS if any(r["player"] == p for r in rows)]


def _rows(rows, **want) -> list:
    return [r for r in rows if all(r[k] == v for k, v in want.items())]


def _clock(seconds: float) -> str:
    return f"{seconds / 60:.0f} min"


def in_order(times: list) -> float:
    """How well a row of levels gets harder: of all pairs, how many have the harder one later (1: all of them, 0.5: no order at all)."""
    pairs = [(a, b) for i, a in enumerate(times) for b in times[i + 1:]]
    return sum(1.0 if a < b else 0.5 if a == b else 0.0 for a, b in pairs) / len(pairs)


def report(res: dict, args) -> str:
    from arcadium.games.block_roll.art3d import PLACES

    names, pars, worlds = res["names"], res["pars"], res["worlds"]
    every = range(len(names))
    out = ["# Tumble Block playtest measurements\n",
           "Written by `tools/tumble_block_playtest.py`. The players are made up: see the file for how each one sees and thinks. How long they take is a guess; what counts is one level against another.\n",
           f"After a fall the block goes back to {'where it stood' if res['back'] else 'the start'}.\n"]
    if first := res.get("levels"):
        who = _who(first)
        out.append(f"## The first go at each level\n\n{args.runs} players of each kind. Seconds and rolls are those of the player in the middle, falls and stars are averages.\n")
        table = []
        for i in every:
            row = [f"{i + 1} {names[i]}", pars[i]]
            for p in who:
                rs = _rows(first, level=i, player=p)
                row.append(f"{_mid(r['time'] for r in rs):.0f} s, {_mid(r['rolls'] for r in rs):.0f} rolls, {_mean(r['falls'] for r in rs):.1f} falls, {_mean(r['stars'] for r in rs):.1f} stars")
            table.append(row)
        table.append(["All 24", sum(pars), *(f"{_clock(sum(_mid(r['time'] for r in _rows(first, level=i, player=p)) for i in every))}, "
                                             f"{sum(_mean(r['falls'] for r in _rows(first, level=i, player=p)) for i in every):.0f} falls, "
                                             f"{sum(_mean(r['stars'] for r in _rows(first, level=i, player=p)) for i in every):.0f} stars" for p in who)])
        out.append(_table(["Level", "Fewest rolls", *who], table))
        lost = [f"{p}: {sum(not r['home'] for r in _rows(first, player=p))}" for p in who]
        out.append(f"Goes given up after {LOST} rolls: {', '.join(lost)}.\n")
        out.append("## Does each place get harder?\n\nOf all pairs of levels in a place, how many have the harder one later. 100%: every level is harder than all before it. 50%: there is no order.\n")
        kinds = [(p, "") for p in who] + [(p, c) for p in _who(res.get("others", [])) for c in OTHERS]
        table = []
        for p, c in kinds:
            rows = _rows(res["others"], player=p, change=c) if c else _rows(first, player=p)
            times = [_mid(r["time"] for r in rows if r["level"] == i) for i in every]
            table.append([p + (f", {c}" if c else ""), *(f"{in_order([t for t, w in zip(times, worlds, strict=True) if w == k]):.0%}" for k in range(len(PLACES)))])
        out.append(_table(["Player", *(x.capitalize() for x in PLACES)], table))
        start = res["to the start"]
        out.append("## What a fall costs\n\n*Again*: rolls that only led back to where the block had fallen, when every fall goes back to the start.\n")
        table = []
        for p in who:
            a, b = _rows(start, player=p), _rows(first, player=p)
            row = [p, f"{_mean(r['falls'] for r in a):.1f}", f"{sum(r['again'] for r in a) / sum(r['rolls'] for r in a):.0%}", f"{_mean(r['rolls'] for r in a):.0f}", f"{_mean(r['time'] for r in a):.0f}"]
            table.append(row + ([f"{_mean(r['falls'] for r in b):.1f}", f"{_mean(r['rolls'] for r in b):.0f}", f"{_mean(r['time'] for r in b):.0f}"] if res["back"] else []))
        out.append(_table(["Player", "Falls a level", "Again", "Rolls", "Seconds"] + (["Falls, one step back", "Rolls", "Seconds"] if res["back"] else []), table))
    if goes := res.get("stars"):
        out.append(f"## Goes to win three stars\n\nThe same player at a level again and again, up to {GOES} times. *Undo* takes every way back that it can.\n")
        table = []
        for p in _who(goes):
            for u in (0.0, 1.0):
                rs = _rows(goes, player=p, undo=u)
                need = [len(r["best"]) if r["best"][-1] == 3 else GOES + 1 for r in rs]
                table.append([p, "undo" if u else "no undo", f"{24 * _mean(r['best'][0] for r in rs):.0f}", f"{_mean(k == 1 for k in need):.0%}", f"{_mean(k <= 3 for k in need):.0%}",
                              f"{_mean(k <= GOES for k in need):.0%}", _clock(sum(_mean(r["time"] for r in _rows(rs, level=i)) for i in every))])
        out.append(_table(["Player", "", "Stars of 72 after one go each", "Three stars at once", "within 3 goes", f"within {GOES}", "Time for all of it"], table))
    if ideas := res.get("ideas"):
        out.append("## What the clay and the bridges do\n\nThe fewest rolls and the seconds of a first go, as the level is, and with floor in place of what makes it special.\n")
        who, table = _who(ideas), []
        for i in every:
            for idea in ("clay", "bridge"):
                if rs := _rows(ideas, level=i, idea=idea):
                    was = _rows(ideas, level=i, idea="")
                    table.append([f"{i + 1} {names[i]}", idea, f"{was[0]['fewest']} → {rs[0]['fewest']}", *(f"{_rows(was, player=p)[0]['time']:.0f} → {_rows(rs, player=p)[0]['time']:.0f}" for p in who)])
        out.append(_table(["Level", "Without the", "Fewest rolls", *who], table))
    if hints := res.get("hints"):
        out.append(f"## A hint before every roll\n\nIn the game itself: {sum(r['stars'] for r in hints)} of 72 stars, with {sum(r['hints'] for r in hints)} hints and {sum(r['moves'] for r in hints)} rolls in all.\n")
    if hand := res.get("hands"):
        out.append("## How quick a hand the controls can follow\n\nIn the game itself: somebody who knows the shortest way types it, on all 24 levels.\n")
        table = [[r, *(Counter(x["end"] for x in hand if x["rate"] == r)[k] for k in (HOME, FALL, "stuck"))] for r in sorted({x["rate"] for x in hand})]
        out.append(_table(["Keys a second", "Home", "Fell", "A roll got lost"], table))
        out.append("The key of the first roll held down, on the first 18 levels:\n")
        out.append(_table(["Seconds", "Falls"], [[t, sum(x["falls"] for x in res["held"] if x["seconds"] == t)] for t in sorted({x["seconds"] for x in res["held"]})]))
    if same := res.get("check"):
        out.append(f"## Against the game itself\n\n{len(same)} of these goes, played again in the game, roll by roll: {sum(same)} came out the same.\n")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=200, help="players of each kind (fewer for some parts)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--players", default="expert,average,novice", help=f"of {', '.join(PLAYERS)}")
    ap.add_argument("--fall", choices=("game", "start", "step"), default="game", help="after a fall: what the game does, back to the start, or one step back")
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
        Path(args.out).write_text(text.rstrip() + "\n", encoding="utf-8")
    if args.data:
        Path(args.data).write_text(json.dumps(res, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

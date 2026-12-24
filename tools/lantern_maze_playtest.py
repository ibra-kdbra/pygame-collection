"""Measure Lantern Maze: how long the oil lasts against how long the mazes are, how deep people get, and what stops them.

    python tools/lantern_maze_playtest.py                                  # every part, on every core
    python tools/lantern_maze_playtest.py --only runs --out report.md      # the parts are listed under --help

The runs are played on the real game logic, without a window, by three made-up explorers who know no more than the game shows
them: what the lantern lights, the map, a crystal's or the portal's glow down a hall, and the portal's hum.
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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

DT = 1 / 20
PARTS = ("floors", "runs", "drop", "aids", "ways", "dailies")
GLOW = 12                       # cells: how far down a hall a crystal or the portal is seen shining
SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))

# ``think``: seconds of standing still where the way divides. ``idle``: the share of the walk spent looking about.
# ``slip``: how often a wrong turn is taken, and ``stray``: how many cells further away than the nearest way it may lead.
# ``blur``: how far off, in cells, a guess at the length of a way is. ``ear``: how much the hum counts against the walk, and
# ``deaf``: how far off its place is guessed, as a share of how far away it is; a crystal's ringing counts half as much.
# ``eye``: how much the blue glow at the edge of the picture counts. ``memory``: seconds until a hall is forgotten without a map. ``glance``: how much of that a map puts right. ``gems``: how a crystal is judged: worth its oil, near, or seen.
PLAYERS = {
    "expert": dict(think=0.15, idle=0.03, slip=0.03, stray=6, blur=1.0, ear=1.0, eye=1.0, deaf=0.15, memory=150.0, glance=1.0, gems="worth", turn=6.0),
    "average": dict(think=0.5, idle=0.12, slip=0.12, stray=12, blur=3.0, ear=0.6, eye=0.8, deaf=0.35, memory=70.0, glance=0.95, gems="near", turn=4.0),
    "novice": dict(think=1.0, idle=0.25, slip=0.25, stray=18, blur=6.0, ear=0.25, eye=0.5, deaf=0.60, memory=35.0, glance=0.75, gems="seen", turn=3.0),
}


# ---------------------------------------------------------------- the explorer
class Explorer:
    """Walks the way people do: on into the dark, towards what shines, and by ear when the hum is near."""

    def __init__(self, g, name: str, seed: int, no: str = "", way: str = ""):
        self.g, self.kind = g, dict(PLAYERS[name])
        self.no, self.way = no, way
        self.rng = random.Random(seed * 7919 + len(name))
        self.map = not g.hard and no != "map"
        if no == "hum":
            self.kind["ear"] = 0.0
        self.clock = 0.0
        self.wait = 0.0
        self.enter()

    def enter(self) -> None:
        """A new floor: nothing is known yet."""
        g = self.g
        self.level = g.level
        self.seen: dict = {}                    # open cell -> when it was last seen
        self.walls: set = set()
        self.lost: set = set()                  # cells a glance at the map does not bring back
        self.gems: set = set()
        self.portal = False
        self.cell = None
        self.path: list = []
        self.goal = None
        self.views: dict = {}
        a, r = self.rng.uniform(0, math.tau), self.rng.gauss(0, 1)
        self.off = (math.cos(a) * r, math.sin(a) * r)
        self.noise: dict = {}
        self.stuck = 0.0

    # ------------------------------------------------------------------ what can be seen
    def _view(self, cell, reach: float) -> tuple[list, list]:
        """Open cells and walls in sight of a cell, as far as the light reaches; and what could be seen shining further on."""
        key = (cell, int(reach))
        got = self.views.get(key)
        if got is None:
            lv, opened, walls = self.level, set(), set()
            x0, y0 = cell[0] + 0.5, cell[1] + 0.5
            for i in range(48):
                a = i * math.tau / 48
                dx, dy = math.cos(a) * 0.3, math.sin(a) * 0.3
                x, y = x0, y0
                for _ in range(int(int(reach) / 0.3)):
                    x, y = x + dx, y + dy
                    c = (int(x), int(y))
                    if lv.open(*c):
                        opened.add(c)
                    else:
                        walls.add(c)
                        break
            opened.add(cell)
            far = set()
            for dx, dy in SIDES:
                x, y = cell
                for _ in range(GLOW):
                    x, y = x + dx, y + dy
                    if not lv.open(x, y):
                        break
                    far.add((x, y))
            got = self.views[key] = (opened, walls, far | opened)
        return got

    def look(self) -> bool:
        """Take in what is in sight of this cell. True if something new shines."""
        g, now = self.g, self.clock
        opened, walls, glow = self._view(self.cell, min(8.5, max(2.0, g.light_radius())))
        for c in opened:
            self.seen[c] = now
        self.walls |= walls
        self.lost -= opened
        fresh = False
        for c in g.crystals:
            at = (int(c[0]), int(c[1]))
            if at in glow and at not in self.gems:
                self.gems.add(at)
                self._remember_way(at)
                fresh = True
        if self.level.exit in glow and not self.portal:
            self.portal = fresh = True
            self._remember_way(self.level.exit)
        return fresh

    def _remember_way(self, at) -> None:
        """The straight hall to something that shines is open, though the light does not reach all of it."""
        x, y = self.cell
        dx, dy = (at[0] > x) - (at[0] < x), (at[1] > y) - (at[1] < y)
        if dx and dy:
            return
        while (x, y) != at:
            x, y = x + dx, y + dy
            self.seen.setdefault((x, y), self.clock)

    def forget(self) -> None:
        """Which ways were tried where the halls divide slips the mind after a while; a map brings most of it back."""
        limit = self.clock - self.kind["memory"]
        keep = self.kind["glance"] if self.map else 0.0
        for c, t in list(self.seen.items()):
            if t < limit and c not in self.lost:
                if self.rng.random() >= keep and any(self._fork(c[0] + dx, c[1] + dy) for dx, dy in SIDES):
                    self.lost.add(c)
                else:
                    self.seen[c] = self.clock                   # read off the map again, or nothing to mix up

    def _fork(self, x: int, y: int) -> bool:
        return (x, y) in self.seen and sum((x + dx, y + dy) in self.seen for dx, dy in SIDES) > 2

    # ------------------------------------------------------------------ where to
    def reach(self) -> tuple[dict, dict]:
        """How far every known cell is on foot, and the way back from it."""
        seen, dist, back = self.seen, {self.cell: 0}, {}
        q = deque([self.cell])
        while q:
            c = q.popleft()
            for dx, dy in SIDES:
                n = (c[0] + dx, c[1] + dy)
                if n in seen and n not in dist:
                    dist[n], back[n] = dist[c] + 1, c
                    q.append(n)
        return dist, back

    def _edge(self, c) -> bool:
        """Does a known cell lead on to something not seen, or forgotten?"""
        if c in self.lost:
            return True
        return any((c[0] + dx, c[1] + dy) not in self.seen and (c[0] + dx, c[1] + dy) not in self.walls for dx, dy in SIDES)

    def _guess(self):
        """Where the portal seems to be and how much that counts: by the glow at the edge of the picture, which shows the
        side it is on, or by its hum. None out of range of both."""
        from arcadium.games.lantern_maze import game as lm

        g = self.g
        ex, ey = self.level.exit_pos()
        d = math.hypot(ex - g.px, ey - g.py)
        if not g.hard and d < lm.GLOW_RANGE:
            k = max(0.2, 1.0 + self.off[0] * self.kind["deaf"])              # the side is plain to see, not how far it is
            return g.px + (ex - g.px) * k, g.py + (ey - g.py) * k, max(self.kind["ear"], self.kind["eye"])
        if self.kind["ear"] <= 0.0 or g.exit_close <= 0.0:
            return None
        d *= self.kind["deaf"]
        return ex + self.off[0] * d, ey + self.off[1] * d, self.kind["ear"]

    def _ringing(self):
        """Where a crystal rings, near by and out of sight, and how much that counts. None if there is none or no need."""
        g = self.g
        if self.kind["ear"] <= 0.0 or g.fuel > 75 or self.way == "dive":
            return None
        for x, y, _big in g.crystals:                                        # the one the game lets ring
            d = math.hypot(x - g.px, y - g.py)
            if d < g.light_radius() * 1.3:
                return x + self.off[0] * d * self.kind["deaf"], y + self.off[1] * d * self.kind["deaf"], self.kind["ear"] / 2
        return None

    def _gem_worth(self, at, d: int) -> float:
        """What a crystal in sight is worth going for, in oil; nothing if it isn't."""
        from arcadium.games.lantern_maze import game as lm

        g = self.g
        if self.way == "dive" and g.fuel > 35:
            return 0.0
        big = any(c[2] for c in g.crystals if (int(c[0]), int(c[1])) == at)
        gain = min(lm.crystal_fuel(big, g.hard), lm.MAX_FUEL - g.fuel + d / lm.SPEED * g.drain)
        how = "seen" if self.way == "sweep" else self.kind["gems"]
        if how == "worth":
            return gain - 1.6 * d / lm.SPEED * g.drain * 1.15
        if how == "near":
            return gain if d <= 10 or (g.fuel < 50 and d <= 24) else 0.0
        return gain if d <= 16 or g.fuel < 40 else 0.0

    def choose(self) -> None:
        """Pick the next place to walk to."""
        from arcadium.games.lantern_maze import game as lm

        g, kind, rng = self.g, self.kind, self.rng
        self.forget()
        dist, back = self.reach()
        self.gems &= {(int(c[0]), int(c[1])) for c in g.crystals}
        near = [(self._gem_worth(c, dist[c]) / (dist[c] + 3.0), c) for c in self.gems if c in dist]
        near = [n for n in near if n[0] > 0.0]
        goal = max(near)[1] if near else None
        afford = g.fuel / g.drain * lm.SPEED * 0.8                       # cells the oil lasts for
        way_out = dist.get(self.level.exit) if self.portal else None
        if way_out is not None and self.way != "sweep":
            # through it, unless the lantern can be filled first
            first = goal is not None and way_out + 2 * dist[goal] < afford and (g.fuel <= 72 if kind["gems"] == "worth" else g.fuel < 50 and dist[goal] <= 8)
            goal = goal if first else self.level.exit
        edges = [c for c in dist if c != self.cell and self._edge(c)] if goal is None else ()
        if goal is None and self.way == "sweep" and way_out is not None and (not edges or way_out * 1.5 + 12 > afford):
            goal = self.level.exit
        if goal is None and edges:
            calls = [c for c in (self._guess(), self._ringing()) if c is not None]

            def cost(c):
                if c not in self.noise:
                    self.noise[c] = rng.gauss(0, kind["blur"])
                v = dist[c] + self.noise[c]
                for x, y, much in calls:
                    v += much * 1.6 * math.hypot(c[0] + 0.5 - x, c[1] + 0.5 - y)
                return v

            goal = min(edges, key=cost)
            if rng.random() < kind["slip"]:                              # a wrong turn, here and not at the other end of the maze
                here = min(dist[c] for c in edges)
                goal = rng.choice([c for c in edges if dist[c] <= here + kind["stray"]])
            if goal in self.lost:
                self.lost.discard(goal)                                  # going to see
                self.seen[goal] = self.clock
        if goal is None:                                                 # everything is known and there is no way out: look again
            self.seen, self.walls, self.lost = {self.cell: self.clock}, set(), set()
            self.look()
            return
        self.goal = goal
        path = [goal]
        while path[-1] in back:
            path.append(back[path[-1]])
        self.path = path[-2::-1]
        ways = sum(1 for dx, dy in SIDES if self.level.open(self.cell[0] + dx, self.cell[1] + dy))
        if ways > 2:
            self.wait = kind["think"] * rng.uniform(0.5, 1.5)

    # ------------------------------------------------------------------ hands on the controls
    def act(self) -> tuple[float, float, float, float]:
        g = self.g
        self.clock += DT
        if g.level is not self.level:
            self.enter()
        if g.state != "play":
            return 0.0, 0.0, 0.0, 0.0
        cell = (int(g.px), int(g.py))
        if cell != self.cell:
            self.cell, self.stuck = cell, 0.0
            idle = self.kind["idle"]
            if self.rng.random() < idle / (1.0 - idle) * 0.6:            # a cell takes a third of a second: 0.55 s now and then
                self.wait = 0.55
            fresh = self.look()
            while self.path and self.path[0] == cell:
                self.path.pop(0)
            if fresh or not self.path or self.path[0] not in self.seen or (
                    self.goal not in self.gems and self.goal != self.level.exit and not self._edge(self.goal)):
                self.choose()
        elif not self.path:
            self.choose()
        self.stuck += DT
        if self.stuck > 4.0:
            self.stuck = 0.0
            self.choose()
        if self.wait > 0.0:
            self.wait -= DT
            return 0.0, 0.0, 0.0, 0.0
        # aim down the straight as far as it goes
        aim = self.path[0] if self.path else cell
        for c in self.path[1:]:
            if c[0] != cell[0] and c[1] != cell[1]:
                break
            aim = c
        tx, ty = aim[0] + 0.5, aim[1] + 0.5
        off = (math.atan2(ty - g.py, tx - g.px) - g.ang + math.pi) % math.tau - math.pi
        if abs(off) > 2.6 and not g.spin and self.kind["think"] < 0.8:
            g._turn_round()
        turn = max(-1.0, min(1.0, off * self.kind["turn"] / 3.0))
        return turn, (1.0 if abs(off) < 0.5 else 0.35 if abs(off) < 1.0 else 0.0), 0.0, 0.0


# ---------------------------------------------------------------- runs
_APP = None


def _app():
    global _APP
    if _APP is None:
        from arcadium.app import App
        from arcadium.core.storage import Storage

        _APP = App(headless=True, audio=False, storage=Storage(memory=True))
    return _APP


def play(name: str, mode: str, seed: int, minutes: float, no: str = "", way: str = "", floor: int = 1, fuel: float | None = None,
         floors: int = 0, who: int | None = None) -> dict:
    """One run on the real rules, and what each floor of it took."""
    from arcadium.games.base import by_id

    app = _app()
    app.storage.trophies("lantern_maze").clear()                                # so each run earns its own
    app.launch(by_id("lantern_maze"), mode)
    g = app.current_game
    g.seed, g.floor = (seed * 1_000_003 + 17) & (2 ** 48 - 1), floor - 1
    g._new_floor()
    g.started, g.banner_t = True, 0.0
    if fuel is not None:
        g.fuel = fuel
    bot = Explorer(g, name, seed if who is None else who, no, way)
    g._read_input = bot.act
    log: list = []
    now = dict(floor=g.floor, came=g.fuel)
    t0 = walked = 0.0
    clock, got, limit = 0.0, 0, minutes * 60
    oil = 0.0
    before = g.fuel
    chain = 0

    def close(out: bool):
        now.update(seconds=clock - t0, cells=g.walked - walked, short=lv.dist[lv.exit], gems=g.crystals_got - got, all=len(lv.crystals),
                   oil=oil, left=before, out=out)
        log.append(dict(now))

    lv = g.level
    while clock < limit:
        state = g.state
        before = g.fuel
        gems = g.crystals_got
        g.update(DT)
        clock += DT
        chain = max(chain, g.combo)
        if g.crystals_got != gems:
            oil += g.fuel - before + g.drain * DT
        if state == "play" and g.state == "cleared":
            close(True)
            if floors and len(log) >= floors:
                break
        elif g.level is not lv:
            lv, t0, walked, got, oil = g.level, clock, g.walked, g.crystals_got, 0.0
            now = dict(floor=g.floor, came=g.fuel)
        elif g.state == "dying":
            close(False)
            break
    out = dict(player=name, mode=mode, seed=seed, no=no, way=way, floor=g.floor, seconds=clock, score=g.score, crystals=g.crystals_got,
               ended=g.state == "dying", chain=chain, log=log, title=g.ending()[0] if g.state == "dying" else "",
               trophies=[t for t in ("deep_delver", "hardcore_dive", "crystal_chain", "close_call") if g.unlocked(t)])
    app.back_to_hub()
    return out


def runs_job(a) -> dict:
    return play(*a)


def drop_job(a) -> dict:
    """A floor on its own, entered with the oil a portal gives an empty lantern."""
    from arcadium.games.lantern_maze import game as lm

    name, mode, floor, seed = a
    return play(name, mode, seed, 15.0, floor=floor, fuel=lm.portal_fuel(mode == "Hardcore"), floors=1)


def daily_job(a) -> dict:
    """One day's mazes, walked by one of many average players."""
    day, k, minutes = a
    return play("average", "Explorer", 3000 + day, minutes, who=10_000 + 100 * day + k)


def floors_job(a) -> dict:
    """What a floor holds, whoever walks it."""
    from arcadium.games.lantern_maze import game as lm
    from arcadium.games.lantern_maze.maze import Level

    floor, n = a
    rows = []
    for seed in range(n):
        lv = Level(floor, random.Random(seed * 1_000_003 + floor))
        first = min((lv.dist[(int(c[0]), int(c[1]))] for c in lv.crystals), default=0)
        rows.append((lv.cw, lv.dist[lv.exit], len(lv.crystals), sum(lm.crystal_fuel(c[2] == 1, False) for c in lv.crystals), first, len(lv.dist)))
    return dict(floor=floor, rows=rows, dim=Level(floor, random.Random(1)).dim)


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


def _by(rows: list, *keys) -> dict:
    out: dict = {}
    for r in rows:
        out.setdefault(tuple(r[k] for k in keys), []).append(r)
    return out


BANDS = ((1, 2), (3, 4), (5, 6), (7, 8), (9, 10), (11, 12), (13, 14), (15, 16), (17, 20), (21, 24), (25, 32), (33, 60))


def run_rows(by: dict) -> list:
    rows = []
    for key, rs in by.items():
        fl = [r["floor"] for r in rs]
        rows.append([*key, f"{_median(fl):.0f}", f"{_share(fl, 0.1)}-{_share(fl, 0.9)}", f"{max(fl)}", f"{_median(r['seconds'] for r in rs) / 60:.1f}",
                     f"{_median(r['score'] for r in rs):,.0f}", f"{_mean(r['ended'] for r in rs):.0%}"])
    return rows


def report(res: dict, args) -> str:
    from arcadium.games.lantern_maze import game as lm

    over = f"Over within {args.minutes:.0f} min"
    out = ["# Lantern Maze playtest measurements\n",
           "Written by `tools/lantern_maze_playtest.py`. The explorers are made up: see the file for what each one knows.\n"]
    if "floors" in res:
        out.append("## What a floor holds\n")
        out.append("The middle maze of many for each floor. A cell is 3 m. Seconds are at walking pace without a stop, and nobody can "
                   "walk all halls end to end: dead ends have to be walked twice. Light is for Explorer.\n")
        rows = []
        for r in sorted(res["floors"], key=lambda r: r["floor"]):
            f, mid = r["floor"], [_median(x[i] for x in r["rows"]) for i in range(6)]
            drain = lm.drain_rate(f, False)
            rows.append([f"{f}{' (dark)' if r['dim'] else ''}", f"{mid[0]:.0f} x {mid[0]:.0f}", f"{mid[1] * lm.STEP_M:.0f} m", f"{mid[1] / lm.SPEED:.0f} s",
                         f"{mid[5] / lm.SPEED:.0f} s", f"{lm.MAX_FUEL / drain:.0f} s", f"{lm.portal_fuel(False) / drain:.0f} s", f"{mid[2]:.0f}",
                         f"{mid[3] / drain:.0f} s", f"{mid[4] * lm.STEP_M:.0f} m"])
        out.append(_table(["Floor", "Rooms", "Shortest way", "Walking it", "All its halls, end to end", "A full lantern", "The portal's oil", "Crystals",
                           "All of them", "The nearest"], rows))
    if "runs" in res:
        out.append("## Runs\n")
        by = _by(res["runs"], "player", "mode")
        out.append(_table(["Player", "Mode", "Floor reached", "eight in ten", "best", "Minutes", "Score", over], run_rows(by)))
        out.append("How likely a floor is to end the run, for those who reach it:\n")
        head = ["Player", "Mode", *(f"{a}-{b}" for a, b in BANDS)]
        rows, oil, lost = [], [], []
        for key, rs in by.items():
            legs = [leg for r in rs for leg in r["log"]]
            row, row2, row3 = [*key], [*key], [*key]
            for a, b in BANDS:
                part = [leg for leg in legs if a <= leg["floor"] <= b]
                safe = _mean(leg["out"] for leg in part)
                row.append(f"{1 - safe:.0%}" if len(part) >= 12 else "-")
                row2.append(f"{_median(leg['left'] for leg in part):.0f}" if len(part) >= 12 else "-")
                row3.append(f"{_median(leg['seconds'] for leg in part):.0f}" if len(part) >= 12 else "-")
            rows.append(row)
            oil.append(row2)
            lost.append(row3)
        out.append(_table(head, rows))
        out.append("Oil left on reaching the portal, in per cent (the middle one, 0 for a run that ended there):\n")
        out.append(_table(head, oil))
        out.append("Seconds a floor takes:\n")
        out.append(_table(head, lost))
        rows = []
        for key, rs in by.items():
            legs = [leg for r in rs for leg in r["log"] if leg["out"]]
            spilt = _mean(max(0.0, leg["left"] + lm.portal_fuel(key[1] == "Hardcore") - lm.MAX_FUEL) for leg in legs)
            ends = [r["title"] for r in rs if r["ended"]]
            hard = key[1] == "Hardcore"
            low = _mean(leg["left"] < max(lm.LOW_OIL, lm.LOW_FOR * lm.drain_rate(leg["floor"], hard)) for leg in legs)
            rows.append([*key, f"{spilt:.0f} of {lm.portal_fuel(key[1] == 'Hardcore'):.0f}", f"{_mean(leg['gems'] / leg['all'] for leg in legs):.0%}",
                         f"{_mean(leg['cells'] / leg['short'] for leg in legs):.1f}x", f"{low:.0%}",
                         *(f"{_mean(t == e for e in ends):.0%}" for t in ("So close", "One crystal short", "Out of oil", "Lantern out"))])
        out.append(_table(["Player", "Mode", "Portal's oil that finds no room", "Crystals taken", "Walked, against the shortest way",
                           "Portals reached low on oil", "So close", "One crystal short", "Out of oil", "Lantern out"], rows))
        out.append("Trophies, by share of runs that earn them:\n")
        names = ("deep_delver", "hardcore_dive", "crystal_chain", "close_call")
        out.append(_table(["Player", "Mode", *names], [[*key, *(f"{_mean(t in r['trophies'] for r in rs):.0%}" for t in names)] for key, rs in by.items()]))
    if "drop" in res:
        out.append("## Coming in on the last drop\n")
        out.append("How often a floor is left again when the lantern was empty at the portal, so that only the portal's own oil is in it:\n")
        by = _by(res["drop"], "player", "mode")
        floors = sorted({r["log"][0]["floor"] for r in res["drop"] if r["log"]})
        rows = []
        for key, rs in by.items():
            each = {f: [r["log"][0]["out"] for r in rs if r["log"] and r["log"][0]["floor"] == f] for f in floors}
            rows.append([*key, *(f"{_mean(each[f]):.0%}" for f in floors)])
        out.append(_table(["Player", "Mode", *(f"Floor {f}" for f in floors)], rows))
    if "aids" in res:
        out.append("## What the map and the hum are worth\n")
        names = {"": "both", "map": "no map", "hum": "deaf to the hum"}
        by = {(p, m, names[no]): rs for (p, m, no), rs in _by(res["aids"], "player", "mode", "no").items()}
        out.append(_table(["Player", "Mode", "With", "Floor reached", "eight in ten", "best", "Minutes", "Score", over], run_rows(by)))
    if "ways" in res:
        out.append("## Ways to play\n")
        names = {"": "as they do", "dive": "straight for the portal", "sweep": "every crystal first"}
        by = {(p, names[w]): rs for (p, w), rs in _by(res["ways"], "player", "way").items()}
        rows = [[*r, f"{_mean(x['score'] / x['seconds'] * 60 for x in rs):.0f}"] for r, rs in zip(run_rows(by), by.values(), strict=True)]
        out.append(_table(["Player", "Way", "Floor reached", "eight in ten", "best", "Minutes", "Score", over, "Points a minute"], rows))
    if "dailies" in res:
        out.append("## Daily challenges\n")
        days = _by(res["dailies"], "seed")
        mids = [_median(r["floor"] for r in rs) for rs in days.values()]
        inside = _mean(statistics.pstdev([r["floor"] for r in rs]) for rs in days.values())
        out.append(f"{len(days)} days, each played {len(next(iter(days.values())))} times by average players: the middle floor of a day is between "
                   f"{min(mids):.0f} and {max(mids):.0f}, and {_median(mids):.0f} on most. Runs on one day are {inside:.1f} floors apart as a rule, "
                   f"and days {statistics.pstdev(mids):.1f}.\n")
    return "\n".join(out)


def measure(args) -> dict:
    only = set(args.only.split(",")) if args.only else set(PARTS)
    who, n, m = args.players.split(","), args.runs, args.minutes
    both = ("Explorer", "Hardcore")
    todo: dict = {}
    with ProcessPoolExecutor(args.jobs) as pool:
        def share(fn, jobs):
            return [pool.submit(fn, j) for j in jobs]

        if "floors" in only:
            todo["floors"] = share(floors_job, [(f, 60) for f in (*range(1, 21), 24, 28, 32, 40)])
        if "runs" in only:
            todo["runs"] = share(runs_job, [(p, md, s, m) for s in range(n) for p in who for md in both])
        if "drop" in only:
            todo["drop"] = share(drop_job, [(p, md, f, s) for p in who for md in both for f in (2, 4, 6, 8, 10, 13, 16, 20, 24) for s in range(n)])
        if "aids" in only:
            todo["aids"] = share(runs_job, [(p, md, 500 + s, m, no) for p in who for md in both for no in ("", "map", "hum")
                                            if (md, no) != ("Hardcore", "map") for s in range(n // 2)])
        if "ways" in only:
            todo["ways"] = share(runs_job, [(p, "Explorer", 900 + s, m, "", w) for p in who for w in ("", "dive", "sweep") for s in range(n // 2)])
        if "dailies" in only:
            todo["dailies"] = share(daily_job, [(d, k, m) for d in range(max(1, n // 2)) for k in range(8)])
        return {key: [f.result() for f in fs] for key, fs in todo.items()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=40, help="runs per player and mode")
    ap.add_argument("--minutes", type=float, default=60.0, help="the longest run")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--players", default="expert,average,novice", help=f"of {', '.join(PLAYERS)}")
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

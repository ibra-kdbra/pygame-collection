"""Measure Neon Arena: how far each kind of player gets in Survival and Waves, what takes their ships, and what smart bombs, the
multiplier and a slow computer are worth.

    python tools/neon_arena_playtest.py                                # every part, on every core (some minutes)
    python tools/neon_arena_playtest.py --only goes --out report.md    # the parts are listed under --help

Three made-up players fly in the game itself, without its picture and sound. They look at the field a few times a second, think
some way ahead for the few things they keep an eye on, and what they decide happens only a moment later. The numbers for how
quick, exact and far-sighted they are have been assumed, so what counts is one thing against another: two modes, two rules, two
computers.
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
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

PARTS = ("goes", "skill", "bombs", "back", "keys", "frames", "days")
LONGEST = 900.0                             # seconds until a run is broken off
SOON = 0.7                                  # seconds after its protection ends in which a new ship is lost "at once"

# ``react``: seconds from seeing to doing. ``every``: seconds between two looks. ``heed``: how many things are kept an eye on.
# ``far``: how many seconds ahead. ``blur``: how far off a place is judged (px, one standard deviation), and ``aim`` a direction
# (radians). ``lead``: how much of a target's way until the shot arrives is allowed for. ``greed``: what a gem is worth. ``nerve``:
# how often a smart bomb comes to mind, at a look, when there is no way out. ``slip``: how often a look leads to nothing.
PLAYERS = {
    "expert": dict(react=0.19, every=0.09, heed=12, far=0.85, blur=4.0, aim=0.045, lead=1.0, greed=1.0, nerve=0.8, slip=0.01),
    "average": dict(react=0.28, every=0.16, heed=6, far=0.6, blur=12.0, aim=0.1, lead=0.6, greed=0.7, nerve=0.45, slip=0.08),
    "novice": dict(react=0.38, every=0.22, heed=4, far=0.4, blur=18.0, aim=0.16, lead=0.2, greed=0.4, nerve=0.2, slip=0.15),
}


def skill(k: float) -> dict:
    """Somebody between a novice (0) and an expert (1), or beyond either."""
    a, b = PLAYERS["novice"], PLAYERS["expert"]
    return {n: max(0.0, a[n] + (b[n] - a[n]) * k) for n in a} | {"heed": max(2, round(a["heed"] + (b["heed"] - a["heed"]) * k))}


WAYS = np.array([(0.0, 0.0)] + [(math.cos(i * math.tau / 16), math.sin(i * math.tau / 16)) for i in range(16)])
AHEAD = np.array([0.08, 0.18, 0.3, 0.45, 0.6, 0.85])


# ---------------------------------------------------------------- a player
class Hand:
    """Stands in for the keys, sticks and mouse of one game. ``bombs``: "panic" sets one off when there is no way out, "never",
    and "early" as soon as it gets crowded."""

    def __init__(self, g, kind: str | float, seed: int, bombs: str = "panic", arrows: bool = False):
        self.__dict__.update(PLAYERS[kind] if isinstance(kind, str) else skill(kind))
        self.g, self.bombs, self.arrows = g, bombs, arrows
        self.rnd = random.Random(f"hand {seed}")
        self.t = 0.0
        self.look_t = 0.0
        self.plans: deque = deque()                 # (when, way, target, bomb)
        self.now = ((0.0, 0.0), None, False)
        self.off = 0.0                              # how far off the aim is just now
        self.after = None

    def __call__(self):
        g = self.g
        if self.t >= self.look_t:
            self.look_t = self.t + self.every * self.rnd.uniform(0.7, 1.3)
            if g.alive and self.rnd.random() >= self.slip:
                self.plans.append((self.t + self.react * self.rnd.uniform(0.85, 1.2), self._think()))
        bomb = False
        while self.plans and self.plans[0][0] <= self.t:
            self.now = self.plans.popleft()[1]
            self.off = self.rnd.gauss(0.0, self.aim)
            bomb = bomb or self.now[2]
        way, target, _ = self.now
        aim = None
        if target is not None:
            x, y, vx, vy, seen = target
            late = (self.t - seen) * min(1.0, 0.4 + 0.6 * self.lead)
            x, y = x + vx * late, y + vy * late
            fly = math.hypot(x - g.px, y - g.py) / 1000.0 * self.lead
            a = math.atan2(y + vy * fly - g.py, x + vx * fly - g.px) + self.off
            if self.arrows:
                a = round(a / (math.pi / 4)) * math.pi / 4
            aim = (math.cos(a), math.sin(a))
        return way[0], way[1], aim, aim is not None, bomb

    def tick(self, dt: float) -> None:
        self.t += dt

    def _blurred(self, v: float) -> float:
        return v + self.rnd.gauss(0.0, self.blur)

    def _think(self):
        """Look at the field once: which way to go, what to shoot at, and whether this is a case for a smart bomb."""
        g, px, py = self.g, self.g.px, self.g.py
        things = []                                 # what hurts: distance, x, y, vx, vy, reach, from when on
        foes = []
        for e in g.enemies:
            if e.dead:
                continue
            d = math.hypot(e.x - px, e.y - py)
            vx, vy = e.vx, e.vy
            if e.kind == "n":
                sp = 150 * min(1.6, 1.0 + 0.045 * (g.level - 1))
                vx, vy = math.cos(e.ang) * sp, math.sin(e.ang) * sp
                things += [(math.hypot(s[0] - px, s[1] - py), s[0], s[1], vx * 0.6, vy * 0.6, 15.0, 0.0) for s in e.segs[1::3]]
            reach = {"c": 17.0, "w": 18.0, "s": 24.0, "n": 20.0, "h": 60.0}[e.kind]
            things.append((d, e.x, e.y, vx, vy, reach, max(0.0, 0.4 - e.born)))
            foes.append((d, e, vx, vy))
        things += [(math.hypot(s[0] - px, s[1] - py) + 60.0, s[0], s[1], 0.0, 0.0, 20.0, s[3] + 0.3) for s in g.spawns]
        things.sort(key=lambda k: k[0])
        gems = sorted((math.hypot(k[0] - px, k[1] - py), k[0], k[1]) for k in g.geoms)[:4]
        cost = np.zeros(len(WAYS))
        times = AHEAD[self.far + 0.01 >= AHEAD] if self.far >= 0.1 else AHEAD[:1]
        at = np.array((px, py)) + WAYS[:, None, :] * (400.0 * np.maximum(0.0, times - 0.03))[None, :, None]
        out = np.maximum(0.0, np.maximum(np.maximum(50.0 - at[..., 0] + 10, at[..., 0] - 1220.0), np.maximum(110.0 - at[..., 1], at[..., 1] - 670.0)))
        at[..., 0] = np.clip(at[..., 0], 49.0, 1231.0)
        at[..., 1] = np.clip(at[..., 1], 99.0, 681.0)
        cost += out.max(axis=1) * 0.012
        room = 999.0
        near = things[:self.heed]
        if near:
            a = np.array([(self._blurred(k[1]), self._blurred(k[2]), *k[3:]) for k in near])
            to = times + self.react                 # by the time the ship turns, it has all moved on
            fx = a[:, 0, None] + a[:, 2, None] * to
            fy = a[:, 1, None] + a[:, 3, None] * to
            gap = np.hypot(at[:, None, :, 0] - fx[None], at[:, None, :, 1] - fy[None]) - a[None, :, 4, None] - 8.0
            gap = np.where(to[None, None, :] < a[None, :, 5, None], gap + 60.0, gap)
            danger = np.exp(-np.maximum(gap, -20.0) / 26.0) * (1.15 - times / 1.6)[None, None, :]
            cost += danger.max(axis=2).sum(axis=1) * 3.0
            room = float(gap.min(axis=(1, 2)).max())
        far = np.hypot(at[:, -1, 0] - 640.0, at[:, -1, 1] - 390.0)
        cost += far * 0.0006
        for i, (d, x, y) in enumerate(gems):
            step = np.hypot(at[:, -1, 0] - x, at[:, -1, 1] - y)
            cost += step / (120.0 + d) * 0.28 * self.greed * (1.0 if i == 0 else 0.4)
        k = int(np.argmin(cost + np.array([self.rnd.random() for _ in range(len(cost))]) * 0.03))
        bomb = False
        if g.bombs > 0 and g.invuln <= 0.0 and g.bomb_t < 0.0 and self.bombs != "never":
            close = sum(1 for d, e, *_ in foes if d < 170.0 and e.kind != "h")
            if self.bombs == "early":
                bomb = close >= 3 and self.rnd.random() < self.nerve
            else:
                spare = g.bombs - 2                 # who has plenty is quicker to spend one
                bomb = (room < 6.0 + 5.0 * spare or close >= 7 - spare) and self.rnd.random() < self.nerve
        target = None
        if foes:
            def worth(f):
                d, e, *_ = f
                off = abs((math.atan2(e.y - py, e.x - px) / (math.pi / 4) + 0.5) % 1.0 - 0.5) * math.pi / 4 if self.arrows else 0.0      # (between two keys)
                return d + {"h": 160.0, "w": 60.0, "n": 40.0}.get(e.kind, 0.0) + self.rnd.uniform(0.0, 40.0) + max(0.0, math.sin(off) * d - 14.0) * 4.0

            foes.sort(key=worth)
            d, e, vx, vy = foes[0]
            target = (self._blurred(e.x), self._blurred(e.y), vx, vy, self.t)
        return tuple(WAYS[k]), target, bomb


# ---------------------------------------------------------------- a game without its picture
class _Net:
    """The net bends, but nothing ever depends on it."""

    def __getattr__(self, _name):
        return lambda *_a, **_k: None


@cache
def _app():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    app = App(headless=True, audio=False, storage=Storage(memory=True))
    app.storage.game("neon_arena")["seen_help"] = True
    return app


def new_run(mode: str, seed: int, dice: int | None = None):
    """A game that plays the same for the same seed. ``dice``: another seed for what comes and where."""
    from arcadium.games.base import by_id
    from arcadium.games.neon_arena import game as ng

    random.seed(seed)
    g = ng.NeonArena(_app(), by_id("neon_arena"), mode)
    if dice is not None:
        random.seed(dice)
        g = ng.NeonArena(_app(), by_id("neon_arena"), mode)
        random.seed(seed)
    g.grid = _Net()
    g.particles.emit = g.floaters.add = lambda *_a, **_k: None
    g._sounds = lambda _dt: None
    g.hear = g.feel = g.shockwave = lambda *_a, **_k: None
    g.won = {}
    g.unlock = lambda name: g.won.setdefault(name, g.play_t)
    g.app.progress.run_finished = lambda *_a, **_k: None
    return g


def frames(fps: float, rnd: random.Random):
    """How long pictures take. A clock counts whole milliseconds, and a slow computer is never quite even."""
    left = 0.0
    while True:
        t = 1000.0 / fps * (1.0 if fps >= 59 else rnd.uniform(0.92, 1.08)) + left
        ms = int(t)
        left = t - ms
        yield min(ms, 50) / 1000.0                  # (the game never takes a longer step)


def play(job) -> dict:
    """One run from the first move to the last ship."""
    kind, mode, seed, more = job
    g = new_run(mode, seed, more.get("dice"))
    hand = Hand(g, kind, seed, more.get("bombs", "panic"), more.get("arrows", False))
    g._read_input = hand
    g.started = True
    lost, marks, kill, back = [], [], g._kill_player, [0.0]
    respawn = g._respawn

    def _kill_player(by="c"):
        if g.alive:
            hit = min((e for e in g.enemies if e.kind == by and not e.dead), default=None,
                      key=lambda e: min([math.hypot(e.x - g.px, e.y - g.py) - e.r, *(math.hypot(s[0] - g.px, s[1] - g.py) - 7 for s in e.segs)]))
            lost.append(dict(at=g.play_t, by=by + ("m" if hit and hit.mini else ""), born=hit.born if hit else 9.0, mult=g.mult, bombs=g.bombs, level=g.level,
                             since=g.play_t - back[0], near=sum(1 for e in g.enemies if math.hypot(e.x - g.px, e.y - g.py) < 200), score=g.score, lives=g.lives))
        kill(by)

    def _respawn():
        respawn()
        back[0] = g.play_t + g.invuln

    g._kill_player, g._respawn = _kill_player, _respawn
    top, shots, shoot, given = 3, [0], g._shoot, [0, 0]

    def _shoot():
        shots[0] += 1
        shoot()

    g._shoot = _shoot
    clock = frames(more.get("fps", 60.0), hand.rnd)
    longest, mark = more.get("longest", LONGEST), 0.0
    empty = 0.0
    while not g.over and g.play_t < longest:
        dt = next(clock)
        lives, bombs = g.lives, g.bombs
        g.update(dt)
        hand.tick(dt)
        empty += dt * (not g.enemies and not g.spawns)
        given[0] += max(0, g.lives - lives)
        given[1] += max(0, g.bombs - bombs) if g.alive and g.bombs != 2 else 0
        top = max(top, g.lives)
        if g.play_t >= mark:
            mark += 5.0
            marks.append((round(g.play_t), g.level, g.score, g.mult, g.lives, g.bombs, len(g.enemies)))
    return dict(kind=kind, empty=empty, mode=mode, seed=seed, more=more, time=g.play_t, level=g.level, wave=g.lit, score=g.score,
                won=g.waves_mode and g.over and g.alive, over=g.over, kills=g.kills, best_mult=g.best_mult, got=g.gems_got, gone=g.gems_gone, bombed=len(g.bombed),
                ships=given[0], lost=lost, since=None if g.over else g.play_t - back[0], marks=marks, trophies=dict(g.won), shots=shots[0], downed=dict(g.downed), top=top)


# ---------------------------------------------------------------- the report
SKILLS = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.3, 1.6)       # (0 is the novice and 1 the expert; nobody we know is beyond 1.3)
RATES = (20.0, 30.0, 60.0, 144.0)
NAMES = {"c": "diamond", "w": "pinwheel", "s": "splitter", "sm": "piece of a splitter", "n": "snake", "h": "well"}
SINCE = ((0.0, 0.1), (0.1, 0.7), (0.7, 2.0), (2.0, 5.0), (5.0, 10.0), (10.0, 1e9))


def _spread(xs, form="{:.0f}") -> str:
    """One in ten, the middle one, and nine in ten."""
    cuts = statistics.quantiles(xs, n=10, method="inclusive") if len(xs) > 1 else [xs[0]] * 9
    return " / ".join(form.format(cuts[i]) for i in (0, 4, 8))


def _mid(xs, form="{:.0f}") -> str:
    return form.format(statistics.median(xs)) if xs else "-"


def _mean(rs, key) -> float:
    return statistics.mean(key(r) for r in rs)


def _table(head, rows) -> str:
    return "\n".join("| " + " | ".join(str(x) for x in row) + " |" for row in (head, ["---"] * len(head), *rows)) + "\n"


def _short(n: float) -> str:
    return f"{n / 1e6:.1f} M" if n >= 1e6 else f"{n / 1e3:.0f} k"


def _score(rs) -> str:
    cuts = statistics.quantiles([r["score"] for r in rs], n=10, method="inclusive")
    return " / ".join(_short(cuts[i]) for i in (0, 4, 8))


def plan(args) -> dict:
    """What has to be played for each part: jobs by (part, what it is called there). Short runs differ more, and cost less: the
    average player gets twice as many as the expert, and the novice four times."""
    few = max(4, args.runs * 3 // 5)

    def times(kind, n: int) -> range:
        k = {"novice": 0.0, "average": 0.4, "expert": 1.0}.get(kind, kind)
        return range(n * (4 if k < 0.2 else 2 if k < 0.6 else 1))

    both = ("Survival", "Waves")
    parts = {
        "goes": {(p, m): [(p, m, s, {}) for s in times(p, args.runs)] for m in both for p in PLAYERS},
        "skill": {(k, m): [(k, m, s, {"longest": args.longest}) for s in times(k, few)] for m in both for k in SKILLS},
        "bombs": {(p, h): [(p, "Survival", s, {"bombs": h}) for s in times(p, few)] for p in ("average", "novice") for h in ("never", "panic", "early")},
        "back": {(p, "Survival"): [(p, "Survival", s, {}) for s in times(p, args.runs)] for p in PLAYERS},
        "keys": {(p, a): [(p, "Survival", s, {"arrows": a}) for s in times(p, few)] for p in ("average", "novice") for a in (False, True)},
        "frames": {(p, f): [(p, "Survival", s, {"fps": f}) for s in times(p, few)] for p in ("average", "novice") for f in RATES},
        "days": {(p, d): [(p, "Survival", 100 * d + s, {"dice": d}) for s in times(p, max(2, few // 4))] for p in ("average", "novice") for d in range(12)},
    }
    only = args.only.split(",") if args.only else PARTS
    return {k: v for k, v in parts.items() if k in only}


def _key(job) -> str:
    """Two jobs that come to the same run are played once."""
    kind, mode, seed, more = job
    same = {"bombs": "panic", "arrows": False, "fps": 60.0, "longest": LONGEST}
    return json.dumps([kind, mode, seed, {k: v for k, v in sorted(more.items()) if same.get(k) != v}])


def measure(args) -> dict:
    parts = plan(args)
    jobs = {_key(j): j for names in parts.values() for js in names.values() for j in js}
    order = sorted(jobs, key=lambda k: -(jobs[k][0] if isinstance(jobs[k][0], float) else {"expert": 1.0, "average": 0.5}.get(jobs[k][0], 0.0)))
    with ProcessPoolExecutor(args.jobs) as pool:                                # (the long ones first, so that no core waits for the last)
        done = dict(zip(order, pool.map(play, [jobs[k] for k in order]), strict=True))
    return {part: {name: [done[_key(j)] for j in js] for name, js in names.items()} for part, names in parts.items()}


def report(res: dict, args) -> str:
    out = ["# Neon Arena playtest measurements\n", "Written by `tools/neon_arena_playtest.py`. The players are made up: see the file for how each one sees, thinks and steers.\n",
           "Three numbers in a cell are one in ten / the middle one / nine in ten.\n"]
    if "goes" in res:
        for mode, survival in (("Survival", True), ("Waves", False)):
            mine = {p: rs for (p, m), rs in res["goes"].items() if m == mode}
            out.append(f"## {mode}\n")
            what = "Level" if survival else "Letters lit"
            out.append(_table(["Player", "Runs", "Seconds", what, "Score", "Best multiplier", "Ships won", "Bombs used", "First ship lost after, s", "No end" if survival else "All 20 waves", "Nobody on the field"], [
                [p, len(rs), _spread([r["time"] for r in rs]), _spread([r["level"] if survival else r["wave"] for r in rs]), _score(rs), _spread([r["best_mult"] for r in rs]),
                 f"{_mean(rs, lambda r: r['ships']):.1f}", f"{_mean(rs, lambda r: r['bombed']):.1f}", _spread([r["lost"][0]["at"] if r["lost"] else r["time"] for r in rs]),
                 f"{100 * statistics.mean(not r['over'] if survival else bool(r['won']) for r in rs):.0f}%", f"{100 * sum(r['empty'] for r in rs) / sum(r['time'] for r in rs):.0f}%"]
                for p, rs in mine.items()]))
        out.append("## What takes ships\n")
        rows = []
        for (p, m), rs in res["goes"].items():
            by = Counter(x["by"] for r in rs for x in r["lost"])
            n = sum(by.values()) or 1
            rows.append([p, m, n, *(f"{100 * by[k] / n:.0f}%" for k in NAMES)])
        out.append(_table(["Player", "Mode", "Ships", *(v.capitalize() for v in NAMES.values())], rows))
        out.append("## Trophies\n\nHow many of the runs win each, and after how many seconds in the middle.\n")
        names = ("first_blast", "multiplier_x8", "well_breaker", "long_stand", "wave_ten")
        rows = []
        for (p, m), rs in res["goes"].items():
            got = [[r["trophies"][k] for r in rs if k in r["trophies"]] for k in names]
            rows.append([p, m, *(f"{100 * len(x) / len(rs):.0f}% ({_mid(x)} s)" if x else "-" for x in got)])
        out.append(_table(["Player", "Mode", "First blast", "Gem magnet", "Well breaker", "Long stand", "Wave ten"], rows))
    if "skill" in res:
        out.append(f"## From a novice (0) to an expert (1), and beyond\n\nBroken off after {args.longest:.0f} seconds.\n")
        rows = []
        for k in SKILLS:
            a, b = res["skill"][k, "Survival"], res["skill"][k, "Waves"]
            rows.append([k, _spread([r["time"] for r in a]), _score(a), _mid([r["best_mult"] for r in a]), f"{100 * _mean(a, lambda r: not r['over']):.0f}%",
                         _spread([r["wave"] for r in b]), f"{100 * _mean(b, lambda r: bool(r['won'])):.0f}%"])
        out.append(_table(["Skill", "Survival, s", "Score", "Best multiplier", "No end", "Waves done", "All 20"], rows))
    if "bombs" in res:
        out.append("## Smart bombs\n\n*Panic*: when there is no way out. *Early*: as soon as it gets crowded. *Unused* is what was left when a ship was lost.\n")
        out.append(_table(["Player", "Habit", "Survival, s", "Score", "Bombs used", "Unused"], [
            [p, h, _spread([r["time"] for r in rs]), _score(rs), f"{_mean(rs, lambda r: r['bombed']):.1f}", f"{statistics.mean([x['bombs'] for r in rs for x in r['lost']] or [0]):.1f}"]
            for (p, h), rs in res["bombs"].items()]))
    if "back" in res:
        out.append("## A new ship\n\nHow many ships a minute are lost, by how long ago the protection ended (and how many that were). The first ship of a run does not count.\n")
        rows = []
        for (p, _m), rs in res["back"].items():
            row = [p]
            later = [x["since"] for r in rs for x in r["lost"][1:]]
            flown = later + [r["since"] for r in rs if r["since"] is not None and r["lost"]]       # (and those that were still flying)
            for a, b in SINCE:
                time_in = sum(max(0.0, min(b, s) - a) for s in flown)
                n = sum(a <= s < b for s in later) + (sum(s < 0.0 for s in later) if a == 0.0 else 0)
                row.append(f"{60 * n / time_in:.1f} ({n})" if time_in > 0 else "-")
            rows.append(row)
        out.append(_table(["Player", *(f"{a:g} to {b:g} s" if b < 1e8 else f"after {a:g} s" for a, b in SINCE)], rows))
    if "keys" in res:
        out.append("## Aiming with the arrow keys\n\nEight directions instead of all.\n")
        out.append(_table(["Player", "Aims with", "Survival, s", "Score"], [
            [p, "arrow keys" if a else "mouse or stick", _spread([r["time"] for r in rs]), _score(rs)] for (p, a), rs in res["keys"].items()]))
    if "frames" in res:
        out.append("## Slower and faster computers\n\nThe same players on a machine that draws so many pictures a second (below 60, give or take 8%).\n")
        out.append(_table(["Player", "Pictures a second", "Survival, s", "Score", "Shots a second"], [
            [p, f"{f:.0f}", _spread([r["time"] for r in rs]), _score(rs), f"{sum(r['shots'] for r in rs) / sum(r['time'] for r in rs):.1f}"] for (p, f), rs in res["frames"].items()]))
    if "days" in res:
        out.append("## Daily challenges\n\nTwelve days with the same players. *Between days* is how far the days' averages are apart (one standard deviation), and *within a day* how far runs of the same day are.\n")
        rows = []
        for p in ("average", "novice"):
            days = [[r["time"] for r in rs] for (q, _d), rs in res["days"].items() if q == p]
            means = [statistics.mean(d) for d in days]
            within = math.sqrt(statistics.mean(statistics.variance(d) for d in days))
            chance = within / math.sqrt(len(days[0]))                       # what the averages would differ by if all days were alike
            rows.append([p, len(days[0]), f"{min(means):.0f} to {max(means):.0f}", f"{math.sqrt(max(0.0, statistics.variance(means) - chance ** 2)):.0f}", f"{within:.0f}"])
        out.append(_table(["Player", "Runs a day", "Average seconds, worst to best day", "Between days, s", "Within a day, s"], rows))
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=25, help="runs of the expert in each mode (more of the others, fewer for some parts)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--longest", type=float, default=1200.0, help="seconds after which the best players' runs are broken off")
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
        Path(args.data).write_text(json.dumps({part: [dict(name=name, runs=rs) for name, rs in names.items()] for part, names in res.items()}, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())

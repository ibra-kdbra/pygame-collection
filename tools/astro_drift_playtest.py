"""Measure Astro Drift: how far each kind of player gets, what takes their ships, how the waves differ, and what a jump, a hunt for
saucers, the mouse and a slow computer are worth.

    python tools/astro_drift_playtest.py                                # every part, on every core (some minutes)
    python tools/astro_drift_playtest.py --only goes --out report.md    # the parts are listed under --help

Three made-up players fly in the game itself, without its picture and sound. They look at the field a few times a second, think
some way ahead for the few things they keep an eye on, and what they decide happens only a moment later. The ship fires where it
points, so whoever dodges can't aim: they shoot what comes at them if there is time, else they get out of its way, and when there
is no way out they may jump. The numbers for how quick, exact and far-sighted they are have been assumed, so what counts is one
thing against another: two modes, two rules, two computers.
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

PARTS = ("goes", "waves", "skill", "jumps", "hunt", "back", "mouse", "frames", "days")
W, H = 1280.0, 720.0
LONGEST = 1200.0                            # seconds until a run is broken off
SOON = 1.35                                 # seconds after a jump in which a lost ship was lost to the jump (nothing can touch it for the first 0.35)

# ``react``: seconds from seeing to doing. ``every``: seconds between two looks. ``heed``: how many things are kept an eye on.
# ``far``: how many seconds ahead. ``blur``: how far off a place is judged (px, one standard deviation), and ``aim`` a direction
# (radians). ``lead``: how much of a target's way until the shot arrives is allowed for. ``sure``: how far off the nose may be when
# they fire. ``nerve``: how often a jump comes to mind, at a look, when there is no way out. ``slip``: how often a look leads to
# nothing. ``order``: how much they would rather finish what is broken than break something new. ``close``: how near to its target the
# ship is flown (px), and ``pace`` how fast it may get before the brake comes to mind (px/s): beginners fly about far too much.
PLAYERS = {
    "expert": dict(react=0.19, every=0.09, heed=12, far=1.5, blur=4.0, aim=0.03, lead=1.0, sure=0.06, nerve=0.85, slip=0.01, order=1.0, close=520.0, pace=180.0),
    "average": dict(react=0.28, every=0.16, heed=6, far=1.0, blur=10.0, aim=0.07, lead=0.7, sure=0.14, nerve=0.5, slip=0.06, order=0.5, close=420.0, pace=230.0),
    "novice": dict(react=0.38, every=0.22, heed=4, far=0.65, blur=16.0, aim=0.12, lead=0.35, sure=0.25, nerve=0.25, slip=0.12, order=0.0, close=260.0, pace=330.0),
}


def skill(k: float) -> dict:
    """Somebody between a novice (0) and an expert (1), or beyond either."""
    a, b = PLAYERS["novice"], PLAYERS["expert"]
    return {n: max(0.0, a[n] + (b[n] - a[n]) * k) for n in a} | {"heed": max(2, round(a["heed"] + (b["heed"] - a["heed"]) * k))}


HEADS = np.arange(16) * math.tau / 16
AHEAD = np.array([0.08, 0.18, 0.3, 0.45, 0.65, 0.9, 1.2, 1.5])
REACH = 700.0                               # px a shot flies before it goes out, near enough


def _wrap(d, size):
    """The short way round, from one thing to another."""
    return (d + size / 2) % size - size / 2


# ---------------------------------------------------------------- a player
class Hand:
    """Stands in for the keys or the mouse of one game. ``jumps``: "panic" jumps when there is no way out, "never", and "often" as
    soon as something has to be dodged. ``hunt`` leaves the last small rock of a wave alone and waits for saucers."""

    def __init__(self, g, kind: str | float, seed: int, jumps: str = "panic", mouse: bool = False, hunt: bool = False):
        from arcadium.games.astro_drift import game as ad

        self.__dict__.update(PLAYERS[kind] if isinstance(kind, str) else skill(kind))
        self.ad, self.g, self.jumps, self.mouse, self.hunt = ad, g, jumps, mouse, hunt
        self.turn = ad.TURN_POINTER if mouse else ad.TURN_KEYS
        self.rnd = random.Random(f"hand {seed}")
        self.t = self.look_t = 0.0
        self.dt = 1 / 60
        self.plans: deque = deque()                 # (when, what)
        self.now: tuple = ("wait", None, 0)
        self.off = 0.0                              # how far off the aim is just now
        self.dodged = 0.0

    def tick(self, dt: float) -> None:
        self.t += dt
        self.dt = dt

    def __call__(self) -> dict:
        g = self.g
        out = {"rot": 0.0, "thrust": False, "brake": False, "fire": False, "jump": False, "aim": None, "any": False}
        if self.t >= self.look_t:
            self.look_t = self.t + self.every * self.rnd.uniform(0.7, 1.3)
            if g.alive and g.jump_t <= 0 and self.rnd.random() >= self.slip:
                self.plans.append((self.t + self.react * self.rnd.uniform(0.85, 1.2), self._think()))
        while self.plans and self.plans[0][0] <= self.t:
            self.now = self.plans.popleft()[1]
            self.off = self.rnd.gauss(0.0, self.aim)
            out["jump"] = out["jump"] or self.now[0] == "jump"
        if not g.alive or g.jump_t > 0:
            self.plans.clear()
            self.now = ("wait", None, 0)
            return out
        what, target, gas = self.now
        if what == "dodge":
            self.dodged += self.dt
            diff = _wrap(target - g.sang, math.tau)
            out["thrust"] = gas > 0 and abs(diff) < 0.5
            out["brake"] = gas < 0
            out["fire"] = True                      # (whoever is in a hurry holds the button down)
        elif what == "fight":
            x, y, vx, vy, r, seen = target
            late = (self.t - seen) * min(1.0, 0.4 + 0.6 * self.lead)
            dx, dy = _wrap(x + vx * late - g.sx, W), _wrap(y + vy * late - g.sy, H)
            fly = math.hypot(dx, dy) / self.ad.BULLET_SPEED * self.lead
            far = math.hypot(dx, dy)
            want = math.atan2(dy + (vy - 0.4 * g.svy) * fly, dx + (vx - 0.4 * g.svx) * fly) + self.off
            diff = _wrap(want - g.sang, math.tau)
            near = abs(diff) < self.sure + r / max(far, r)
            out["fire"] = near and far < REACH + r
            out["thrust"] = gas > 0 and abs(diff) < 0.3
            out["brake"] = gas < 0
        else:
            return out
        step = self.turn * self.dt
        if self.mouse:
            a = g.sang + diff                       # (the ship turns to the pointer by itself)
            out["aim"] = (g.sx + math.cos(a) * 200.0, g.sy + math.sin(a) * 200.0)
        elif abs(diff) > 0.012:
            out["rot"] = max(-1.0, min(1.0, diff / step))
        return out

    def _blurred(self, v: float) -> float:
        return v + self.rnd.gauss(0.0, self.blur)

    def _seen(self) -> tuple[list, list]:
        """What hurts, as (distance, x, y, vx, vy, reach), and what can be shot at, with the thing itself."""
        g = self.g
        hurts, marks = [], []
        for o in g.rocks:
            d = math.hypot(_wrap(o.x - g.sx, W), _wrap(o.y - g.sy, H))
            hurts.append((d - o.r, o.x, o.y, o.vx, o.vy, o.r * 0.85 + 9.6))
            marks.append((d, o))
        for s in g.saucers:
            d = math.hypot(_wrap(s.x - g.sx, W), _wrap(s.y - g.sy, H))
            hurts.append((d - s.r, s.x, s.y, s.vx, s.vy, s.r + 9.6))
            if 0.0 < s.x < W:
                marks.append((d, s))
        for b in g.ebullets:
            d = math.hypot(_wrap(b[0] - g.sx, W), _wrap(b[1] - g.sy, H))
            hurts.append((d - 40.0, b[0], b[1], b[2], b[3], 12.6))
        return hurts, marks

    def _think(self) -> tuple:
        """Look at the field once, and settle what to do: ("fight", target, gas), ("dodge", heading, gas) or ("jump", None, 0). ``gas``
        is 1 for thrust and -1 for the brake."""
        g, rnd = self.g, self.rnd
        hurts, marks = self._seen()
        hurts.sort(key=lambda k: k[0])
        near = hurts[:self.heed]
        speed = math.hypot(g.svx, g.svy)
        gaps = None
        if near:
            a = np.array([(self._blurred(k[1]), self._blurred(k[2]), *k[3:]) for k in near])
            times = AHEAD[self.far + 0.01 >= AHEAD]
            to = times + self.react                                             # by the time the ship does it, everything has moved on
            x0, y0 = g.sx + g.svx * self.react, g.sy + g.svy * self.react
            late = np.maximum(0.0, times[None, :] - np.abs(_wrap(HEADS - g.sang, math.tau))[:, None] / self.turn)
            half = 0.5 * self.ad.THRUST * late ** 2
            px = np.vstack([x0 + g.svx * times + np.cos(HEADS)[:, None] * half, x0 + g.svx * times, x0 + g.svx * (1 - np.exp(-self.ad.BRAKE * times)) / self.ad.BRAKE])
            py = np.vstack([y0 + g.svy * times + np.sin(HEADS)[:, None] * half, y0 + g.svy * times, y0 + g.svy * (1 - np.exp(-self.ad.BRAKE * times)) / self.ad.BRAKE])
            fx, fy = a[:, 0, None] + a[:, 2, None] * to, a[:, 1, None] + a[:, 3, None] * to
            gaps = np.hypot(_wrap(px[:, None, :] - fx[None], W), _wrap(py[:, None, :] - fy[None], H)) - a[None, :, 4, None]
        safe = 14.0 + 0.5 * self.blur
        idle = len(HEADS)                                                       # (the ways: sixteen headings under thrust, gliding on, braking)
        gas, threat = 0, None
        if gaps is not None and g.invuln < 0.5:
            glide, stop = gaps[idle], gaps[idle + 1]
            if float(glide.min()) < safe or speed > self.pace:
                gas = -1 if float(stop.min()) >= min(safe, float(glide.min())) else 0
            mine = stop if gas < 0 else glide
            if float(mine.min()) < safe:
                i, j = np.unravel_index(int(np.argmin(np.where(mine < safe, times[None, :] * 1000.0, 1e9 + mine))), mine.shape)
                threat = (near[i], float(times[j]))
        elif speed > self.pace:
            gas = -1
        target = self._pick(marks, threat)
        if threat is not None:
            thing, when = threat
            shoot = None
            if target is not None and target[1] is not None:                    # is there time to shoot it?
                d, o = target
                turn = abs(_wrap(math.atan2(_wrap(o.y - g.sy, H), _wrap(o.x - g.sx, W)) - g.sang, math.tau)) / self.turn
                shoot = turn + max(0.0, d - o.r) / (self.ad.BULLET_SPEED + 100.0) + 0.1
                shoot = shoot if (o.x, o.y) == (thing[1], thing[2]) else None
            if self.jumps == "often" and g.jump_cd <= 0 and (shoot is None or shoot > when):
                return ("jump", None, 0)
            if shoot is None or shoot > when - 0.1:
                cost = (np.exp(-np.maximum(gaps, -20.0) / 24.0) * (1.6 - times)[None, None, :]).max(axis=2).sum(axis=1)
                cost += np.array([rnd.random() for _ in range(len(cost))]) * 0.05 * (1.0 + self.blur / 8.0)
                cost[:idle] += 0.06                                             # (all else being equal, stay where you are)
                k = int(np.argmin(cost))
                if float(gaps[k].min()) < 3.0 and self.jumps != "never" and g.jump_cd <= 0 and rnd.random() < self.nerve:
                    return ("jump", None, 0)
                if k < idle:
                    return ("dodge", float(HEADS[k]), 1)
                return ("dodge", g.sang, 0 if k == idle else -1)
        if target is None:
            return ("wait", None, 0) if gas == 0 else ("dodge", g.sang, gas)
        d, o = target
        if gas == 0 and d > self.close and speed < 0.9 * self.pace:
            gas = 1
        return ("fight", (self._blurred(o.x), self._blurred(o.y), o.vx, o.vy, o.r, self.t), gas)

    def _pick(self, marks: list, threat) -> tuple | None:
        """What to shoot at: whatever is about to hit, a saucer, or what takes least time."""
        g = self.g
        if threat is not None:
            for d, o in marks:
                if (o.x, o.y) == (threat[0][1], threat[0][2]):
                    return d, o
        if self.hunt and g.wave >= 3 and len(g.rocks) == 1 and g.rocks[0].size == 2:
            marks = [m for m in marks if not hasattr(m[1], "size")]
        best, least = None, 1e9
        for d, o in marks:
            turn = abs(_wrap(math.atan2(_wrap(o.y - g.sy, H), _wrap(o.x - g.sx, W)) - g.sang, math.tau)) / self.turn
            cost = turn + d / 700.0 + max(0.0, d - 600.0) / 150.0 + self.rnd.uniform(0.0, 0.3)
            size = getattr(o, "size", None)
            cost += {None: -0.6 if o.r > 20 else -1.2, 0: 0.7 * self.order, 1: 0.35 * self.order, 2: 0.0}[size]
            if cost < least:
                best, least = (d, o), cost
        return best


# ---------------------------------------------------------------- a game without its picture
@cache
def _app():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    app = App(headless=True, audio=False, storage=Storage(memory=True))
    app.storage.game("astro_drift")["seen_help"] = True
    return app


def new_run(mode: str, seed: int, dice: int | None = None):
    """A game that plays the same for the same seed. ``dice``: another seed for what comes and where, as in a daily challenge."""
    from arcadium.games.astro_drift import game as ad
    from arcadium.games.base import by_id

    def quiet(g):
        g.particles.emit = g.floaters.add = g.shake.add = lambda *_a, **_k: None
        g._sounds = g._update_stars = lambda _dt: None
        g.hear = g.feel = g.shockwave = g._shard = g._shaves = g.fly = lambda *_a, **_k: None
        return g

    random.seed(seed if dice is None else dice)
    g = quiet(ad.AstroDrift(_app(), by_id("astro_drift"), mode))
    if dice is not None:
        g.luck = random.Random(seed)                # (where hyperspace leads is not part of the day)
    g.won = {}
    g.unlock = lambda name: g.won.setdefault(name, round(g.flown, 1))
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


def _field(g) -> dict:
    """How a wave begins: how many rocks, and how much they fly the same way (0: all ways, 1: one way)."""
    ways = [math.atan2(k.vy, k.vx) for k in g.rocks]
    return dict(rocks=len(ways), together=math.hypot(sum(map(math.cos, ways)), sum(map(math.sin, ways))) / max(1, len(ways)))


def play(job) -> dict:
    """One run from the first move to the last ship."""
    from arcadium.games.astro_drift.game import MULT_MOST

    kind, mode, seed, more = job
    g = new_run(mode, seed, more.get("dice"))
    hand = Hand(g, kind, seed, more.get("jumps", "panic"), more.get("mouse", False), more.get("hunt", False))
    g._controls = hand
    g.started, g.invuln = True, 2.8
    lost, jumps, waves = [], [], []
    kill, arrive, spawn = g._kill_ship, g._arrive, g._spawn_wave
    back, came = [2.8], [-9.0]

    def _kill_ship(by="large", edge=False):
        if g.alive:
            lost.append(dict(at=g.flown, wave=g.wave, by=by, edge=edge, since=g.flown - back[0], rocks=len(g.rocks), jumped=g.flown - came[0], lives=g.lives, score=g.score))
            if jumps and jumps[-1]["end"] is None and g.flown - came[0] < SOON:
                jumps[-1]["end"] = by
        kill(by, edge)

    def _arrive():
        jumps.append(dict(at=g.flown, wave=g.wave, risk=g.jump_risk, rocks=len(g.rocks), end=None))
        came[0] = g.flown
        arrive()

    def _spawn_wave(n):
        waves.append(dict(n=n, at=g.flown, score=g.score, lost=len(g.losses), saucers=seen[0], most=0, few=0.0, dodged=hand.dodged))
        spawn(n)
        waves[-1] |= _field(g)

    seen = [0]
    waves.append(dict(n=1, at=0.0, score=0, lost=0, saucers=0, most=0, few=0.0, dodged=0.0) | _field(g))
    g._kill_ship, g._arrive, g._spawn_wave = _kill_ship, _arrive, _spawn_wave
    clock = frames(more.get("fps", 60.0), hand.rnd)
    longest = more.get("longest", LONGEST)
    was, ships, prev = True, 0, 0
    while not g.over and g.flown < longest:
        dt = next(clock)
        lives, there = g.lives, set(map(id, g.saucers))
        g.update(dt)
        hand.tick(dt)
        ships += max(0, g.lives - lives)
        seen[0] += sum(id(s) not in there for s in g.saucers)
        if g.alive and not was:
            back[0] = g.flown + g.invuln
        was = g.alive
        w = waves[-1]
        w["most"] = max(w["most"], len(g.rocks))
        w["few"] += dt * (g.wave_state == "active" and len(g.rocks) <= 2 and not g.saucers)
        prev = len(g.rocks)
    waves.append(dict(n=0, done=g.wave_state == "gap", at=g.flown, score=g.score, lost=len(g.losses), saucers=seen[0], most=prev, few=0.0, dodged=hand.dodged))
    top = [b - a for (a, m), (b, _m) in zip(g.climb, [*g.climb[1:], (g.flown, 0.0)], strict=True) if m >= MULT_MOST]
    return dict(kind=kind, mode=mode, seed=seed, more=more, time=g.flown, wave=g.wave, score=g.score, over=g.over, kills=g.kills, shots=g.shots, hits=g.hits,
                ships=ships, lost=lost, jumps=jumps, waves=waves, saucers=seen[0], downed=dict(g.downed), flawless=list(g.flawless), best_mult=g.best_mult,
                climb=g.climb, top=sum(top), trophies=dict(g.won), since=None if g.over else g.flown - back[0], dodged=hand.dodged)


# ---------------------------------------------------------------- the report
SKILLS = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.3)            # (0 is the novice and 1 the expert; nobody we know is beyond 1.3)
RATES = (20.0, 30.0, 60.0, 144.0)
NAMES = {"large": "large rock", "middle": "medium rock", "small": "small rock", "big": "large saucer", "little": "small saucer", "jump": "failed jump"}
SINCE = ((0.0, 0.1), (0.1, 0.7), (0.7, 2.0), (2.0, 5.0), (5.0, 10.0), (10.0, 1e9))
BANDS = ((1, 1), (2, 3), (4, 6), (7, 9), (10, 12), (13, 15), (16, 18), (19, 24), (25, 999))
TROPHIES = {"first_crack": "First crack", "small_target": "Small target", "clean_sweep": "Clean sweep", "full_multiplier": "Full multiplier"}


def _spread(xs, form="{:.0f}".format) -> str:
    """One in ten, the middle one, and nine in ten."""
    if not xs:
        return "-"
    cuts = statistics.quantiles(xs, n=10, method="inclusive") if len(xs) > 1 else [xs[0]] * 9
    return " / ".join(form(cuts[i]) for i in (0, 4, 8))


def _mid(xs, form="{:.0f}") -> str:
    return form.format(statistics.median(xs)) if xs else "-"


def _mean(rs, key) -> float:
    return statistics.mean(key(r) for r in rs)


def _table(head, rows) -> str:
    return "\n".join("| " + " | ".join(str(x) for x in row) + " |" for row in (head, ["---"] * len(head), *rows)) + "\n"


def _short(n: float) -> str:
    return f"{n / 1e6:.1f} M" if n >= 1e6 else f"{n / 1e3:.1f} k"


def _score(rs) -> str:
    return _spread([r["score"] for r in rs], _short)


def _share(rs, test) -> str:
    return f"{100 * _mean(rs, lambda r: bool(test(r))):.0f}%"


def _spells(rs) -> list[dict]:
    """Every wave of some runs, with what happened in it. (The last one of a run is hardly ever finished.)"""
    out = []
    for r in rs:
        for a, b in zip(r["waves"], r["waves"][1:], strict=False):
            out.append(dict(n=a["n"], time=b["at"] - a["at"], score=b["score"] - a["score"], lost=b["lost"] - a["lost"], saucers=b["saucers"] - a["saucers"], rocks=a["rocks"], together=a["together"],
                            most=a["most"], few=a["few"], dodged=b["dodged"] - a["dodged"], done=b.get("done", True)))
    return out


def plan(args) -> dict:
    """What has to be played for each part: jobs by (part, what it is called there). Short runs differ more, and cost less: the
    average player gets twice as many as the expert, and the novice four times."""
    few = max(4, args.runs * 3 // 5)

    def times(kind, n: int) -> range:
        k = {"novice": 0.0, "average": 0.4, "expert": 1.0}.get(kind, kind)
        return range(n * (4 if k < 0.2 else 2 if k < 0.6 else 1))

    both, most = ("Classic", "Zen"), ("average", "novice")
    goes = {(p, m): [(p, m, s, {}) for s in times(p, args.runs)] for m in both for p in PLAYERS}
    parts = {
        "goes": goes,
        "waves": {(p, "Classic"): goes[p, "Classic"] for p in PLAYERS},
        "skill": {(k, m): [(k, m, s, {"longest": args.longest}) for s in times(k, few)] for m in both for k in SKILLS},
        "jumps": {(p, h): [(p, "Classic", s, {"jumps": h}) for s in times(p, args.runs)] for p in PLAYERS for h in ("never", "panic", "often")},
        "hunt": {(p, m, h): [(p, "Classic", s, {"hunt": h, "mouse": m} | ({"longest": 2 * args.longest} if m else {})) for s in times(p, few)]
                 for p, m in (("expert", True), ("expert", False), ("average", False)) for h in (False, True)},
        "back": {(p, "Classic"): goes[p, "Classic"] for p in PLAYERS},
        "mouse": {(p, m, a): [(p, m, s, {"mouse": a}) for s in times(p, few)] for m in both for p in PLAYERS for a in (False, True)},
        "frames": {(p, f): [(p, "Classic", s, {"fps": f}) for s in times(p, args.runs)] for p in most for f in RATES},
        "days": {(p, d): [(p, "Classic", 100 * d + s, {"dice": d}) for s in times(p, max(2, few // 4))] for p in most for d in range(12)},
    }
    only = args.only.split(",") if args.only else PARTS
    return {k: v for k, v in parts.items() if k in only}


def _key(job) -> str:
    """Two jobs that come to the same run are played once."""
    kind, mode, seed, more = job
    same = {"jumps": "panic", "mouse": False, "hunt": False, "fps": 60.0, "longest": LONGEST}
    return json.dumps([kind, mode, seed, {k: v for k, v in sorted(more.items()) if same.get(k) != v}])


def measure(args) -> dict:
    parts = plan(args)
    jobs = {_key(j): j for names in parts.values() for js in names.values() for j in js}
    order = sorted(jobs, key=lambda k: -(jobs[k][0] if isinstance(jobs[k][0], float) else {"expert": 1.0, "average": 0.5}.get(jobs[k][0], 0.0)))
    with ProcessPoolExecutor(args.jobs) as pool:                                # (the long ones first, so that no core waits for the last)
        done = dict(zip(order, pool.map(play, [jobs[k] for k in order]), strict=True))
    return {part: {name: [done[_key(j)] for j in js] for name, js in names.items()} for part, names in parts.items()}


def report(res: dict, args) -> str:
    from arcadium.games.astro_drift.game import character

    out = ["# Astro Drift playtest measurements\n", "Written by `tools/astro_drift_playtest.py`. The players are made up: see the file for how each one sees, thinks and steers.\n",
           "Three numbers in a cell are one in ten / the middle one / nine in ten.\n"]
    if "goes" in res:
        for mode in ("Classic", "Zen"):
            zen = mode == "Zen"
            mine = {p: rs for (p, m), rs in res["goes"].items() if m == mode}
            out.append(f"## {mode}\n")
            head = ["Player", "Runs", *(() if zen else ("Seconds",)), "Wave", "Score", "Shots that hit", *(("Best multiplier", "Time with the highest") if zen else ("Ships won",)), "Ships lost", "First ship lost after, s",
                    "Waves without a lost ship", *(() if zen else ("No end",))]
            out.append(_table(head, [
                [p, len(rs), *(() if zen else (_spread([r["time"] for r in rs]),)), _spread([r["wave"] for r in rs]), _score(rs), f"{100 * sum(r['hits'] for r in rs) / max(1, sum(r['shots'] for r in rs)):.0f}%",
                 *((_spread([r["best_mult"] for r in rs], "{:.1f}".format), f"{100 * sum(r['top'] for r in rs) / sum(r['time'] for r in rs):.0f}%") if zen else (f"{_mean(rs, lambda r: r['ships']):.1f}",)), f"{_mean(rs, lambda r: len(r['lost'])):.1f}",
                 _spread([r["lost"][0]["at"] if r["lost"] else r["time"] for r in rs]), f"{100 * sum(len(r['flawless']) for r in rs) / max(1, sum(s['done'] for s in _spells(rs))):.0f}%",
                 *(() if zen else (_share(rs, lambda r: not r["over"]),))]
                for p, rs in mine.items()]))
        out.append("## What takes ships\n\n*Round the edge* is how many of them were hit by something that came round it.\n")
        rows = []
        for (p, m), rs in res["goes"].items():
            by = Counter(x["by"] for r in rs for x in r["lost"])
            n = sum(by.values()) or 1
            rows.append([p, m, n, *(f"{100 * by[k] / n:.0f}%" for k in NAMES), f"{100 * sum(x['edge'] for r in rs for x in r['lost']) / n:.0f}%"])
        out.append(_table(["Player", "Mode", "Ships", *(v.capitalize() for v in NAMES.values()), "Round the edge"], rows))
        out.append("## Trophies\n\nHow many of the runs win each, and after how many seconds in the middle.\n")
        rows = []
        for (p, m), rs in res["goes"].items():
            got = [[r["trophies"][k] for r in rs if k in r["trophies"]] for k in TROPHIES]
            rows.append([p, m, *(f"{100 * len(x) / len(rs):.0f}% ({_mid(x)} s)" if x else "-" for x in got)])
        out.append(_table(["Player", "Mode", *TROPHIES.values()], rows))
    if "waves" in res:
        out.append("## Wave by wave\n\nOnly waves that were finished, except for the ships. *Hardly anything left* is the time with one or two rocks and no saucer.\n")
        rows = []
        for (p, _m), rs in res["waves"].items():
            spells = _spells(rs)
            for lo, hi in BANDS:
                all_ = [s for s in spells if lo <= s["n"] <= hi]
                done = [s for s in all_ if s["done"]]
                if len(done) < 5:
                    continue
                rows.append([p, f"{lo}" if lo == hi else f"{lo} to {hi}" if hi < 900 else f"{lo} and up", len(done), _spread([s["time"] for s in done]), f"{_mean(done, lambda s: s['most']):.0f}", f"{_mean(done, lambda s: s['saucers']):.1f}",
                             f"{_mean(done, lambda s: s['score']):,.0f}", f"{sum(s['lost'] for s in all_) / len(all_):.2f}", f"{60 * sum(s['lost'] for s in all_) / sum(s['time'] for s in all_):.1f}",
                             f"{100 * sum(s['few'] for s in done) / sum(s['time'] for s in done):.0f}%"])
        out.append(_table(["Player", "Waves", "How many", "Seconds", "Most rocks", "Saucers", "Points", "Ships lost in one", "Ships lost a minute", "Hardly anything left"], rows))
        out.append("What the waves are like, from wave 4 to wave 12. *Rocks* is how many a wave begins with, *one way* how much they all fly the same way (0 to 1), and *dodging* how much of the time "
                   "something has to be dodged.\n")
        rows = []
        for (p, _m), rs in res["waves"].items():
            for kind in dict.fromkeys(character(n) for n in range(4, 13)):
                all_ = [s for s in _spells(rs) if 4 <= s["n"] <= 12 and character(s["n"]) == kind]
                if len(all_) >= 20:
                    rows.append([p, kind.capitalize(), len(all_), f"{_mean(all_, lambda s: s['rocks']):.0f}", f"{_mean(all_, lambda s: s['together']):.2f}", f"{_mean(all_, lambda s: s['most']):.0f}",
                                 f"{100 * sum(s['dodged'] for s in all_) / sum(s['time'] for s in all_):.0f}%", f"{60 * sum(s['lost'] for s in all_) / sum(s['time'] for s in all_):.1f}"])
        out.append(_table(["Player", "Wave", "How many", "Rocks", "One way", "Most rocks", "Dodging", "Ships lost a minute"], rows))
    if "skill" in res:
        out.append(f"## From a novice (0) to an expert (1), and beyond\n\nBroken off after {args.longest:.0f} seconds.\n")
        rows = []
        for k in SKILLS:
            a, b = res["skill"][k, "Classic"], res["skill"][k, "Zen"]
            rows.append([k, _spread([r["time"] for r in a]), _spread([r["wave"] for r in a]), _score(a), _share(a, lambda r: not r["over"]), _score(b), _spread([len(r["lost"]) for r in b])])
        out.append(_table(["Skill", "Classic, s", "Wave", "Score", "No end", "Zen, score", "Zen, ships lost"], rows))
    if "jumps" in res:
        out.append("## Jumps\n\n*Panic*: when there is no way out. *Often*: as soon as something has to be dodged. *Said* is the risk the dial shows, *went wrong* how often it did, and "
                   f"*landed badly* how often the ship was lost within {SOON:g} seconds of a jump that had gone well. (For the first 0.35 of them nothing can touch it.)\n")
        rows = []
        for (p, h), rs in res["jumps"].items():
            js = [j for r in rs for j in r["jumps"]]
            n = len(js) or 1
            bad, hard = sum(j["end"] == "jump" for j in js), sum(j["end"] not in (None, "jump") for j in js)
            rows.append([p, h, _spread([r["time"] for r in rs]), _score(rs), f"{len(js) / len(rs):.1f}", f"{100 * sum(j['risk'] for j in js) / n:.0f}%" if js else "-", f"{100 * bad / n:.0f}%" if js else "-", f"{100 * hard / n:.0f}%" if js else "-"])
        out.append(_table(["Player", "Habit", "Classic, s", "Score", "Jumps a run", "Said", "Went wrong", "Landed badly"], rows))
        rows = []
        every = [j for rs in res["jumps"].values() for r in rs for j in r["jumps"]]
        for lo, hi in ((1, 5), (6, 10), (11, 15), (16, 20), (21, 30), (31, 99)):
            js = [j for j in every if lo <= j["rocks"] <= hi]
            if len(js) >= 30:
                rows.append([f"{lo} to {hi}", len(js), f"{100 * _mean(js, lambda j: j['risk']):.0f}%", f"{100 * _mean(js, lambda j: j['end'] == 'jump'):.0f}%", f"{100 * _mean(js, lambda j: j['end'] not in (None, 'jump')):.0f}%"])
        out.append("By how many rocks there were, all players together:\n")
        out.append(_table(["Rocks", "Jumps", "Said", "Went wrong", "Landed badly"], rows))
    if "hunt" in res:
        out.append("## Hunting saucers\n\nFrom wave 3 on, the hunter leaves the last small rock of a wave alone and waits for saucers. (With the mouse, runs are broken off "
                   f"after {2 * args.longest:.0f} seconds.)\n")
        out.append(_table(["Player", "Steers with", "Hunts", "Classic, s", "Wave", "Score", "Points a minute", "Saucers shot down", "Ships won", "Ships lost a minute", "No end"], [
            [p, "mouse" if m else "keys", "yes" if h else "no", _spread([r["time"] for r in rs]), _spread([r["wave"] for r in rs]), _score(rs), f"{60 * sum(r['score'] for r in rs) / sum(r['time'] for r in rs):,.0f}",
             f"{_mean(rs, lambda r: r['downed']['big'] + r['downed']['little']):.0f}", f"{_mean(rs, lambda r: r['ships']):.1f}", f"{60 * sum(len(r['lost']) for r in rs) / sum(r['time'] for r in rs):.1f}",
             _share(rs, lambda r: not r["over"])] for (p, m, h), rs in res["hunt"].items()]))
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
    if "mouse" in res:
        out.append("## Keys or mouse\n\nWith the mouse the ship turns nearly twice as fast.\n")
        out.append(_table(["Player", "Mode", "Steers with", "Seconds", "Wave", "Score"], [
            [p, m, "mouse" if a else "keys", _spread([r["time"] for r in rs]) if m == "Classic" else "180", _spread([r["wave"] for r in rs]), _score(rs)] for (p, m, a), rs in res["mouse"].items()]))
    if "frames" in res:
        out.append("## Slower and faster computers\n\nThe same players on a machine that draws so many pictures a second (below 60, give or take 8%).\n")
        out.append(_table(["Player", "Pictures a second", "Classic, s", "Score", "Shots that hit"], [
            [p, f"{f:.0f}", _spread([r["time"] for r in rs]), _score(rs), f"{100 * sum(r['hits'] for r in rs) / max(1, sum(r['shots'] for r in rs)):.0f}%"] for (p, f), rs in res["frames"].items()]))
    if "days" in res:
        out.append("## Daily challenges\n\nTwelve days with the same players. *Between days* is how far the days' averages are apart (one standard deviation), and *within a day* how far runs of the same day are.\n")
        rows = []
        for p in ("average", "novice"):
            days = [[r["score"] for r in rs] for (q, _d), rs in res["days"].items() if q == p]
            means = [statistics.mean(d) for d in days]
            within = math.sqrt(statistics.mean(statistics.variance(d) for d in days))
            chance = within / math.sqrt(len(days[0]))                       # what the averages would differ by if all days were alike
            rows.append([p, len(days[0]), f"{min(means):,.0f} to {max(means):,.0f}", f"{math.sqrt(max(0.0, statistics.variance(means) - chance ** 2)):,.0f}", f"{within:,.0f}"])
        out.append(_table(["Player", "Runs a day", "Average score, worst to best day", "Between days", "Within a day"], rows))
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

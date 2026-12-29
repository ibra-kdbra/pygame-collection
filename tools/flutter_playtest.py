"""Made-up players fly Flutter's own rules, with no window, and every gate is checked for a way through.

    python tools/flutter_playtest.py                       # prints the report, on eight cores
    python tools/flutter_playtest.py --out docs/remakes/flutter-playtest.md

The players see the next gate a moment after the last one is behind them, judge its height a little wrong, beat the wings a
little too soon or too late, and forget a beat now and then. How well they do each of these is an assumption.

Fairness is worked out exactly, not left to them: from the start of a run the tool keeps every height and speed somebody could
have who beats the wings at most seven times a second, and takes away what each gate, the water and the ceiling hit. If nothing
were ever left, the game would have made a gate nobody could pass.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
from multiprocessing import get_context
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"

import numpy as np  # noqa: E402

DT = 1 / 60
HOP = 67.0               # how high one beat of the wings lifts
SEASONED = 20            # goes after which nobody gets any better here
NARROW, WIDE = 490.0, 1500.0     # how far a gate can be seen: in the old field, and in the engine's window


class Player(NamedTuple):
    """Somebody made up. Seconds, and pixels of the old field."""

    turn: float          # from one gate being past to going for the next
    hand: float          # a beat comes this much too soon or too late
    eye: float           # a height is judged this much wrong, for each gate anew
    rest: float          # the shortest time between two beats
    lapse: float         # chance, for each beat, that it is forgotten for a quarter of a second
    foresee: float       # how much of a moving gate's way until it is there is thought of
    lift: float          # it has learned to stay this much above the middle: a late beat costs more than an early one
    plan: bool           # does the gate after the next one count?


PLAYERS = {"master": Player(0.04, 0.012, 4, 0.13, 0.0002, 0.95, 0, True), "expert": Player(0.10, 0.022, 8, 0.15, 0.0008, 0.8, 6, True),
           "average": Player(0.18, 0.036, 14, 0.19, 0.003, 0.5, 13, True), "beginner": Player(0.30, 0.058, 22, 0.24, 0.010, 0.2, 17, False)}


def fresh(app, mode: str, seed: int):
    from arcadium.games.base import by_id
    from arcadium.games.flutter.game import BEHIND, BEYOND, Flutter

    random.seed(seed)
    app.storage.game_data("flutter").clear()                   # every run by itself: no day that goes on, no furthest gate
    g = Flutter(app, by_id("flutter"), mode)
    g.started, g.ahead, g.edge = True, BEYOND, BEHIND            # laid as in the engine's window: they are the same gates
    g._spawn_gates()
    nothing = lambda *a, **k: None  # noqa: E731
    g.save = g.game_over = g.unlock = g.feel = g.particles.emit = g.particles.sparks = g.floaters.add = nothing
    return g


class End(NamedTuple):
    gates: int
    t: float
    dead: bool
    cause: str           # "water", "top" or "bottom"
    moving: bool         # was it a moving gate?
    wind: bool           # was there a gust?
    score: int
    close: int
    drop: float          # how much lower (or higher, below 0) the gate that ended it was than the one before


def fly(app, mode: str, who: Player, seed: int, limit: float, go: int = SEASONED, sight: float = WIDE, dt: float = DT) -> End:
    """One run of a made-up player, on its ``go``-th try."""
    from arcadium.games.flutter import game as rules

    g = fresh(app, mode, seed)
    rng = random.Random(seed * 7 + 1)
    worse = 1 + 0.6 * math.exp(-(go - 1) / 6)                  # what is still new makes everything a little worse
    reach = rules.CAP_W / 2 + rules.MOTH_R
    press = False
    g.input.tap = lambda: press
    to, eye, seen_at, late, since, t = None, 0.0, 0.0, 0.0, 9.0, 0.0
    aim = g.my + 20
    while not g.dead and t < limit:
        ahead = [k for k in g.gates if k.x + reach > rules.MOTH_X]
        if ahead[0] is not to:
            to, eye, seen_at = ahead[0], rng.gauss(0, who.eye * worse), t + (who.turn * worse if to else 0.0)
        if t >= seen_at:
            left = max(0.0, (to.x - rules.MOTH_X) / max(60.0, g.speed))
            gy = to.gy
            if to.amp:
                gy += who.foresee * (to.base + to.amp * math.sin(to.phase + (g.clock + left) * to.omega) - to.gy)
            aim = gy + HOP / 2 - who.lift + eye                           # the lowest point of its hops
            if who.plan and len(ahead) > 1 and ahead[1].x < sight:
                room = max(0.0, to.gh / 2 - HOP / 2 - rules.MOTH_R - 30)
                aim += max(-room, min(room, (ahead[1].base - to.base) * 0.35))
        since += dt
        press = since >= who.rest * worse and g.my >= aim + max(0.0, g.vy) * late
        if press and rng.random() < who.lapse * worse:
            press, since = False, who.rest * worse - 0.25
        if press:
            since, late = 0.0, rng.gauss(0, who.hand * worse)
        g.update(dt)
        t += dt
    k = g.hit
    return End(g.gate_count, t, g.dead, g.cause, bool(k and k.amp), g.wind_level > 0.5, g.score, g.graze_count,
               k.base - g.stones[-1][0] if k and g.stones else 0.0)


def fairness(app, mode: str, seed: int, seconds: float, rest: float = 1 / 7) -> tuple[int, int, float]:
    """(the fewest heights ever left open, at which gate, gates flown), over one endless run."""
    from arcadium.games.flutter import game as rules

    g = fresh(app, mode, seed)
    g.input.tap = lambda: False
    g._collide = lambda: None
    y = np.arange(rules.FH, dtype=float)
    ways = [[0.0, rules.FLAP_V, 9.0, np.abs(y - g.my) < 1]]         # way since its beat, speed, age, and the heights it was beaten at
    least, where, t = 9999, 0, 0.0
    while t < seconds:
        g.my, g.vy = 300.0, 0.0
        g.update(DT)
        t += DT
        pull = rules.GRAVITY + g.wind_dir * g.tune["wind_a"] * g.wind_level
        wrong = np.zeros((3, rules.FH), bool)
        for k in g.gates:
            if not k.passed and k.x < rules.MOTH_X:
                k.passed, g.gate_count = True, g.gate_count + 1
            if abs(k.x - rules.MOTH_X) < rules.CAP_W / 2 + rules.MOTH_R:
                for r in k.rects():
                    dx = max(r.left - rules.MOTH_X, 0, rules.MOTH_X - r.right)
                    wrong[0] |= np.hypot(dx, np.maximum(np.maximum(r.top - y, y - r.bottom), 0)) <= rules.MOTH_R
        bad = wrong[0] | (y + rules.MOTH_R >= rules.GROUND_Y) | (y < rules.MOTH_R)
        now, beat = np.zeros(rules.FH, bool), np.zeros(rules.FH, bool)
        kept = []
        for way in ways:
            way[1] = min(rules.MAX_FALL, way[1] + pull * DT)
            way[0] += way[1] * DT
            way[2] += DT
            at = np.nonzero(way[3])[0] + round(way[0])
            ok = (at >= 0) & (at < rules.FH)
            ok[ok] &= ~bad[at[ok]]
            here = at[ok]
            if not len(here):
                continue
            way[3] = np.zeros(rules.FH, bool)
            way[3][here - round(way[0])] = True
            now[here] = True
            if way[2] >= rest:
                beat[here] = True
            kept.append(way)
        if beat.any():
            kept.append([0.0, rules.FLAP_V, 0.0, beat])
        ways = kept
        if (n := int(now.sum())) < least and t > 2:             # it begins at one height
            least, where = n, g.gate_count
        if not n:
            break
    return least, where, g.gate_count


_app = None


def _start() -> None:
    from arcadium.app import App
    from arcadium.core.storage import Storage

    global _app
    _app = App(headless=True, audio=False, engine=False, storage=Storage(memory=True))


def _job(job):
    kind, *args = job
    return fly(_app, *args) if kind == "fly" else fairness(_app, *args)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=80, help="runs behind each number")
    p.add_argument("--limit", type=float, default=240.0, help="seconds after which a run is stopped")
    p.add_argument("--fair", type=int, default=8, help="endless runs per mode for the fairness check")
    p.add_argument("--modes", default="Normal,Hard")
    p.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1))
    p.add_argument("--out")
    args = p.parse_args(argv)
    modes, seeds = args.modes.split(","), range(1, args.runs + 1)
    want = {}
    for m in modes:
        for who, player in PLAYERS.items():
            want[m, who, 1] = [("fly", m, player, s, args.limit, 1) for s in seeds]
            want[m, who, SEASONED] = [("fly", m, player, s, args.limit) for s in seeds]
            want[m, who, "narrow"] = [("fly", m, player, s, args.limit, SEASONED, NARROW) for s in seeds]
        want[m, "slow"] = [("fly", m, PLAYERS["average"], s, args.limit, SEASONED, WIDE, 1 / 30) for s in seeds]
        want[m, "fair"] = [("fair", m, 100 + s, 200.0) for s in range(args.fair)]
    flat = sorted(((k, i, j) for k, js in want.items() for i, j in enumerate(js)), key=lambda x: x[2][0] != "fair" and "master" not in x[0])
    with get_context("spawn").Pool(args.jobs, initializer=_start) as pool:
        got = {(k, i): r for (k, i, _), r in zip(flat, pool.map(_job, [j for *_, j in flat], chunksize=4), strict=True)}
    res = {k: [got[k, i] for i in range(len(js))] for k, js in want.items()}

    q = lambda xs, f=0.5: f"{np.quantile(list(xs), f):.0f}"      # noqa: E731
    share = lambda xs: f"{100 * sum(xs) / max(1, len(xs)):.0f}%"  # noqa: E731
    lines = [f"Made by `python tools/flutter_playtest.py`: made-up players on the game's own rules, {args.runs} runs behind each number.", "",
             f"| Mode | Player | Gates, first go | Gates after twenty goes (half of them between) | Seconds | Over within 3 gates | Flights until the first night | Still flying after {args.limit:g} s |",
             "|---" * 8 + "|"]
    for m in modes:
        for who in PLAYERS:
            new, old = res[m, who, 1], res[m, who, SEASONED]
            lines.append(f"| {m} | {who} | {q(e.gates for e in new)} | {q(e.gates for e in old)} ({q((e.gates for e in old), .25)}–{q((e.gates for e in old), .75)}) | {q(e.t for e in old)} | "
                         f"{share([e.gates <= 3 for e in new])} of first goes, {share([e.gates <= 3 for e in old])} later | {math.ceil(60 / max(1.0, float(np.median([e.t for e in old]))))} | {share([not e.dead for e in old])} |")
    lines += ["", "What ends a run (after twenty goes):", "", "| Mode | Player | Too high | Too low | Water | At a moving gate | In a gust | A gate much lower than the last | much higher |", "|---" * 9 + "|"]
    for m in modes:
        for who in PLAYERS:
            es = [e for e in res[m, who, SEASONED] if e.dead]
            if es:
                lines.append(f"| {m} | {who} | " + " | ".join(share([f(e) for e in es]) for f in (
                    lambda e: e.cause == "top", lambda e: e.cause == "bottom", lambda e: e.cause == "water", lambda e: e.moving, lambda e: e.wind,
                    lambda e: e.drop > 100, lambda e: e.drop < -100)) + " |")
    bins = [(0, 5), (5, 14), (14, 22), (22, 30), (30, 45), (45, 60), (60, 90)]
    lines += ["", "Of a hundred who get to these gates, how many fall at each one:", "", "| Mode | Player | " + " | ".join(f"{a + 1}–{b}" for a, b in bins) + " |", "|---" * (len(bins) + 2) + "|"]
    for m in modes:
        for who in PLAYERS:
            es = res[m, who, SEASONED]
            row = []
            for a, b in bins:
                flown = sum(max(0, min(e.gates + e.dead, b) - a) for e in es)
                row.append(f"{100 * sum(e.dead and a <= e.gates < b for e in es) / flown:.1f}" if flown >= 40 else "")
            lines.append(f"| {m} | {who} | " + " | ".join(row) + " |")
    lines += ["", "Gates in the middle of all runs:", "", "| Mode | Player | Seeing as far as the old field | Seeing as far as the engine's window |", "|---|---|---|---|"]
    for m in modes:
        for who in PLAYERS:
            lines.append(f"| {m} | {who} | {q(e.gates for e in res[m, who, 'narrow'])} | {q(e.gates for e in res[m, who, SEASONED])} |")
    lines += ["", "An average player at 30 pictures a second: " + ", ".join(f"{q(e.gates for e in res[m, 'slow'])} gates in {m}" for m in modes) + ".",
              "", "| Mode | Runs checked | Gates nobody could pass | Fewest heights ever left |", "|---|---|---|---|"]
    for m in modes:
        if f := res[m, "fair"]:
            lines.append(f"| {m} | {len(f)} of 200 s, {sum(x[2] for x in f)} gates | {sum(x[0] == 0 for x in f)} | {min(f)[0]}, at gate {min(f)[1]} |")
    text = "\n".join(lines)
    print(text)
    if args.out:
        Path(args.out).write_text("# Flutter playtest report\n\n" + text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

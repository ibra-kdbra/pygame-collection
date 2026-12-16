"""Measure Neon Highway with bot drivers: how far each kind of player gets, and why they crash.

    python tools/neon_highway_playtest.py                     # 8 runs per driver, both modes, both rule sets
    python tools/neon_highway_playtest.py --runs 20 --out report.md

Three drivers play the real game logic (no window, no drawing):

- **expert**: sees 220 m ahead, reacts in 0.12 s, brakes exactly to each bend's safe speed;
- **average**: sees 120 m, reacts in 0.3 s, brakes a little late and overshoots bends;
- **novice**: sees 70 m, reacts in 0.55 s, often keeps the throttle down into bends.

Each plays Arcade (until the clock runs out) and Endless (until the third crash), under the classic window's
contact rules and the engine window's (where cars touch when their 3D bodies do). A Harbour Fog test repeats
the average driver with sight limited to what the fog shows. The report lists stages cleared, time to spare at
each checkpoint, crashes per kilometre and what caused each crash.
"""

from __future__ import annotations

import argparse
import os
import random
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

DRIVERS = {
    "expert": dict(sight=220.0, react=0.12, bend_margin=0.0, bend_late=0.0, ignore_bends=0.0, lane_gap=70.0),
    "average": dict(sight=120.0, react=0.30, bend_margin=0.04, bend_late=0.35, ignore_bends=0.1, lane_gap=45.0),
    "novice": dict(sight=70.0, react=0.55, bend_margin=0.08, bend_late=0.7, ignore_bends=0.45, lane_gap=28.0),
}
MAX_SECONDS = 600.0


class Bot:
    """Plays through ``_controls``: returns (steer target, throttle, brake) like the keyboard would."""

    def __init__(self, game, nh, w3, rules: str, sight: float, react: float, bend_margin: float, bend_late: float,
                 ignore_bends: float, lane_gap: float, rng: random.Random):
        self.g, self.nh, self.w3 = game, nh, w3
        self.engine = rules == "engine"
        self.sight = sight / w3.M
        self.react = react
        self.bend_margin = bend_margin
        self.bend_late = bend_late
        self.ignore = rng.random() < ignore_bends
        self.lane_gap = lane_gap / w3.M
        self.rng = rng
        self.lane = 0.0
        self.wait = 0.0
        self.braking = False

    def _hit(self, c):
        return self.w3.hit_box(c.kind) if self.engine else (self.nh.CAR_HIT_LEN, self.nh.CAR_HIT_W)

    def _room(self, lane: float, front: float) -> float:
        """Seconds until the car would reach the next car in lane ``lane`` (0: a car is alongside)."""
        g = self.g
        best = 99.0
        for c in g.cars:
            near = min(abs(c.x - lane), abs(c.target - lane) if (c.signal > 0 or c.x != c.target) else 9)
            if near > 0.4:
                continue
            rel = g._rel(c.z, front)
            reach, _ = self._hit(c)
            if -reach * 1.2 < rel < reach * 1.25:
                return 0.0
            if reach < rel < self.sight:
                closing = max(g.speed - c.speed, 300.0)
                best = min(best, (rel - reach) / closing)
        return best

    def controls(self, dt: float):
        g, nh = self.g, self.nh
        sp = g.speed / nh.MAX_SPEED
        front = g.pos + nh.PLAYER_Z
        self.wait -= dt
        if self.wait <= 0:
            self.wait = self.react * self.rng.uniform(0.8, 1.2)
            here = min(nh.LANE_X, key=lambda x: abs(x - g.px))
            rooms = {lane: self._room(lane, front) for lane in nh.LANE_X}
            need = self.lane_gap / max(g.speed, 3000.0) + self.react * 2      # seconds of room the driver wants
            if rooms[self.lane] < need:
                reachable = [lane for lane in nh.LANE_X if abs(lane - here) < 0.7]
                if abs(here) > 0.3 and rooms[0.0] > need:              # cross the middle when it is clear
                    reachable = list(nh.LANE_X)
                self.lane = max(reachable, key=lambda x: (rooms[x], -abs(x - g.px)))
            self.braking = False
            if g.bend is not None and not self.ignore:                 # slow for a bend the driver can see coming
                safe = g.bend[1] - self.bend_margin
                if sp > safe + 0.02 + self.bend_late * 0.1:
                    self.braking = True
            if rooms[self.lane] < 0.6 + self.react:                    # boxed in: ease off behind the car ahead
                self.braking = True
        # steer towards the chosen lane, leaning against the bend's push
        seg = int(front // nh.SEG) % g.track.n
        push = 2 * sp * sp * g.track.curve[seg] * nh.CENTRIFUGAL
        hold = nh.STEER_RATE * (0.1 + 0.9 * sp) if g.speed > 100 else 1.0
        target = max(-1.0, min(1.0, (self.lane - g.px) * 4.0 + push / max(hold, 1e-3)))
        return target, not self.braking, self.braking


def classify(g, car, prop, nh) -> str:
    """Why a crash happened, as best the state can tell."""
    if car is None:
        return "roadside"
    front = g.pos + nh.PLAYER_Z
    rel = g._rel(car.z, front)
    if car.x != car.target or car.signal > 0:
        return "car changing lanes"
    if rel > 0 and abs(car.x - g.px) < 0.2:
        return "rear of a car ahead"
    return "side of a car"


def run(mode: str, driver: str, rules: str, seed: int, sight=None, stages=None):
    import pygame

    from arcadium.games.base import by_id
    from arcadium.games.neon_highway import game as nh
    from arcadium.games.neon_highway import world3d as w3

    app = run.app
    random.seed(seed)
    g = nh.NeonHighway(app, by_id("neon_highway"), mode)
    if rules == "engine":                       # the engine window's rules: real-size cars, spaced to suit
        g._hit = lambda c: w3.hit_box(c.kind)
        g.spacing_scale = nh.ENGINE_SPACING
        g._place_cars()
    p = dict(DRIVERS[driver])
    if sight is not None:
        p["sight"] = sight
    bot = Bot(g, nh, w3, rules, rng=random.Random(seed * 7 + 1), **p)
    dt = 1 / 60
    g._controls = lambda: bot.controls(dt)
    g.started = True
    crashes: Counter = Counter()
    margins: list = []
    orig_crash, orig_checkpoint = g._crash, g._checkpoint

    def crash(car, prop=None):
        crashes[classify(g, car, prop, nh)] += 1
        orig_crash(car, prop)

    def checkpoint():
        margins.append((g.stage, g.time_left))
        orig_checkpoint()

    g._crash, g._checkpoint = crash, checkpoint
    t = 0.0
    while not g.over and t < MAX_SECONDS:
        g.update(dt)
        t += dt
        if stages is not None and g.stage > stages:
            break
    pygame.event.clear()
    return dict(mode=mode, driver=driver, rules=rules, stage=g.stage, km=g.km, crashes=crashes, margins=margins,
                passes=g.passed, chain=g.best_chain, points=g.points, seconds=t, checkpoints=g.checkpoints)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=8, help="runs per driver, mode and rule set")
    p.add_argument("--out", default=None, help="write the report here (markdown) as well as printing it")
    p.add_argument("--seed", type=int, default=1)
    args = p.parse_args(argv)
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    from arcadium.app import App
    from arcadium.core.storage import Storage

    run.app = App(headless=True, audio=False, engine=False, storage=Storage(memory=True))
    lines = ["# Neon Highway playtest", "", f"{args.runs} runs per row; seeds from {args.seed}.", ""]
    results = []
    for rules in ("classic", "engine"):
        for driver in DRIVERS:
            for mode in ("Arcade", "Endless"):
                rows = [run(mode, driver, rules, args.seed + i) for i in range(args.runs)]
                results.append(rows)
    lines += ["## Arcade", "", "| Rules | Driver | Stages cleared (median, range) | km (median) | Crashes per km | "
              "Seconds to spare at checkpoints, stage 1 / 2 / 3 / 4 | Out of time on stage |", "|---|---|---|---|---|---|---|"]
    for rows in results:
        if rows[0]["mode"] != "Arcade":
            continue
        cleared = [r["stage"] - 1 for r in rows]
        km = [r["km"] for r in rows]
        crash_rate = sum(sum(r["crashes"].values()) for r in rows) / max(0.01, sum(km))
        spare = []
        for s in range(1, 5):
            vals = [m for r in rows for st, m in r["margins"] if st == s]
            spare.append(f"{statistics.median(vals):.0f}" if vals else "–")
        died = Counter(r["stage"] for r in rows)
        lines.append(f"| {rows[0]['rules']} | {rows[0]['driver']} | {statistics.median(cleared):.0f} ({min(cleared)}–"
                     f"{max(cleared)}) | {statistics.median(km):.1f} | {crash_rate:.2f} | {' / '.join(spare)} | "
                     f"{', '.join(f'{k}×{v}' for k, v in sorted(died.items()))} |")
    lines += ["", "## Endless", "", "| Rules | Driver | km (median, range) | Score (median) | Best chain (median) | "
              "Crash causes |", "|---|---|---|---|---|---|"]
    for rows in results:
        if rows[0]["mode"] != "Endless":
            continue
        km = [r["km"] for r in rows]
        causes = Counter()
        for r in rows:
            causes.update(r["crashes"])
        lines.append(f"| {rows[0]['rules']} | {rows[0]['driver']} | {statistics.median(km):.1f} ({min(km):.1f}–"
                     f"{max(km):.1f}) | {statistics.median(r['points'] for r in rows):,.0f} | "
                     f"{statistics.median(r['chain'] for r in rows):.0f} | "
                     f"{', '.join(f'{k} {v}' for k, v in causes.most_common())} |")
    # Harbour Fog: the average driver, sighted as far as the fog shows tail lights, against a clear night
    lines += ["", "## Sight", "", "The average driver in Endless (engine rules), seeing 120 m (a clear night) or "
              "70 m (Harbour Fog).", "", "| Sight | km (median) | Crashes per km |", "|---|---|---|"]
    for sight in (120.0, 70.0):
        rows = [run("Endless", "average", "engine", args.seed + 100 + i, sight=sight) for i in range(args.runs)]
        km = [r["km"] for r in rows]
        rate = sum(sum(r["crashes"].values()) for r in rows) / max(0.01, sum(km))
        lines.append(f"| {sight:.0f} m | {statistics.median(km):.1f} | {rate:.2f} |")
    text = "\n".join(lines) + "\n"
    print(text)
    if args.out:
        Path(args.out).write_text(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

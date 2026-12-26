"""Bots fly Hex Pulse's own rules, with no window, and check that every wall can be got through.

    python tools/hex_pulse_playtest.py                       # prints the report
    python tools/hex_pulse_playtest.py --runs 24 --out docs/remakes/hex-pulse-playtest.md

Fairness is worked out exactly, not left to a bot: from the start of a run the tool keeps every angle a perfect player
could be at, spreads it by the game's own steering and takes away what each wall hits. If nothing were ever left, the
game would have made a wall nobody could pass. Thin ice counts as solid there: the way round it must always be open too.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"

import numpy as np  # noqa: E402

DT = 1 / 60
SPOTS = 720
# how long before it answers what it sees, how far out it looks (game units), how many walls ahead it plans
BOTS = {"expert": (0.13, 520.0, 3), "average": (0.22, 440.0, 2), "novice": (0.33, 360.0, 1)}


def fresh(app, mode: str, seed: int, first: int = 0):
    from arcadium.games.base import by_id
    from arcadium.games.hex_pulse.game import HexPulse

    random.seed(seed)
    g = HexPulse(app, by_id("hex_pulse"), mode)
    g.reached = first
    if first:
        g.choose(-1)                                           # from the first place back to the last reached
    g.started = True
    g.save = lambda *a, **k: None
    g.game_over = lambda *a, **k: None
    g._time_trophies = lambda: None
    return g


def hit_angles(g, row) -> np.ndarray:
    """Which of ``SPOTS`` angles this wall would hit just now, by the game's own test."""
    from arcadium.games.hex_pulse.game import HIT_MARGIN, ORBIT
    from arcadium.games.hex_pulse.render import SECTOR

    out = np.zeros(SPOTS, bool)
    base = (np.arange(SPOTS) + 0.5) / SPOTS * math.tau
    for off in (-HIT_MARGIN, 0.0, HIT_MARGIN):
        ang = (base + off) % math.tau
        sector = (ang / SECTOR).astype(int) % 6
        dist = ORBIT * np.cos(ang - (sector + 0.5) * SECTOR)
        out |= ((row.mask >> sector) & 1).astype(bool) & (row.a - 5 < dist) & (dist < row.a + row.th + 5)
    return out


def fairness(app, mode: str, seed: int, seconds: float, first: int = 0) -> tuple[float, float]:
    """(the smallest share of the circle ever left open to a perfect player, when), over one endless run."""
    from arcadium.games.hex_pulse.game import ORBIT

    g = fresh(app, mode, seed, first)
    g._hits = lambda row: False
    open_ = np.ones(SPOTS, bool)
    least, when, carry = 1.0, 0.0, 0.0
    while g.t < seconds:
        g._advance(DT)
        carry += g.omega * DT * 0.96 / math.tau * SPOTS        # a little less than full speed: it takes a moment to turn round
        n, carry = int(carry), carry % 1
        spread = open_.copy()
        for k in range(1, n + 1):
            spread |= np.roll(open_, k) | np.roll(open_, -k)
        open_ = spread
        for row in g.rows:
            if row.a < ORBIT + 8 and row.a + row.th > ORBIT * 0.8 - 9:
                open_ &= ~hit_angles(g, row)
        share = open_.mean()
        if share < least:
            least, when = float(share), g.t
        if share == 0.0:
            break
    return least, when


def fly(app, mode: str, bot: str, seed: int, limit: float, first: int = 0):
    """One run of a bot that steers like a hand on two keys. Returns the game when it is over."""
    from arcadium.games.hex_pulse.game import ORBIT, SLOW
    from arcadium.games.hex_pulse.render import SECTOR

    late, sight, plan = BOTS[bot]
    g = fresh(app, mode, seed, first)
    rng = random.Random(seed * 7 + 1)
    keys: list = [0.0] * max(1, round(late / DT))              # what it decided is pressed this much later
    aim = 0.0
    while not g.dead and g.t < limit:
        ahead = [r for r in g.rows if r.a + r.th > ORBIT * 0.87 - 9 and r.a < sight and r.mask]
        bend = len(ahead) > 1 and ahead[1].T == ahead[0].T + ahead[0].D      # a lane that goes on, a side further along
        ahead = ahead[:max(plan, 2 if bend else 1)]
        want = 0.0
        if ahead:
            # by the time a key is felt the craft has moved on: decide from there
            now = g.pa + sum(keys) * g.omega * DT
            best = None
            for s in range(6):
                if (ahead[0].mask >> s) & 1:
                    continue
                d = ((s + 0.5) * SECTOR - now + math.pi) % math.tau - math.pi
                cost = abs(d)
                at = s
                for i, r in enumerate(ahead[1:]):              # and how far the walls after it would be from there
                    gaps = [q for q in range(6) if not (r.mask >> q) & 1]
                    hop = min(gaps, key=lambda q: min((q - at) % 6, (at - q) % 6))
                    cost += (1.5 if bend and not i else 0.35) * min((hop - at) % 6, (at - hop) % 6) * SECTOR
                    at = hop
                if best is None or cost < best[0]:
                    best = (cost, d)
            if rng.random() < DT * 2:
                aim = rng.uniform(-1, 1) * {"expert": 0.08, "average": 0.16, "novice": 0.24}[bot]
            if best is not None and abs(best[1] + aim) > 0.10:
                want = math.copysign(1.0, best[1] + aim)
        keys.append(want)
        g.chill = max(0.0, g.chill - DT)
        g.pv += (keys.pop(0) * g.omega * (SLOW if g.chill > 0 else 1.0) - g.pv) * (1 - math.exp(-30 * DT))
        for _ in range(2):
            g._advance(DT / 2)
            if g.dead:
                break
    return g


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=16)
    p.add_argument("--limit", type=float, default=120.0, help="seconds after which a run is stopped")
    p.add_argument("--fair", type=int, default=10, help="endless runs per mode for the fairness check")
    p.add_argument("--modes", default="Normal,Hard,Hyper")
    p.add_argument("--out")
    args = p.parse_args(argv)

    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.hex_pulse.track import NAMES

    app = App(headless=True, audio=False, engine=False, storage=Storage(memory=True))
    modes, places = args.modes.split(","), range(len(NAMES))
    lines = [f"Made by `python tools/hex_pulse_playtest.py --runs {args.runs}`: bots flying the game's own rules.", "",
             "| Mode | Pilot | Time, s (median, range) | Places seen (median) | Close calls (median) | Still flying at the end |", "|---|---|---|---|---|---|"]
    for mode in modes:
        for bot in BOTS:
            runs = [fly(app, mode, bot, s, args.limit) for s in range(1, args.runs + 1)]
            ts = [g.t for g in runs]
            lines.append(f"| {mode} | {bot} | {median(ts):.1f} ({min(ts):.1f}–{max(ts):.1f}) | {median(g.level for g in runs):g} | "
                         f"{median(g.close_calls for g in runs):g} | {sum(not g.dead for g in runs)} of {len(runs)} |")
    lines += ["", "How long an average pilot lasts when a run begins in each place, in seconds (median):", "",
              "| Mode | " + " | ".join(NAMES) + " |", "|---" * (len(NAMES) + 1) + "|"]
    for mode in modes:
        lines.append(f"| {mode} | " + " | ".join(f"{median(fly(app, mode, 'average', s, args.limit, i).t for s in range(1, args.runs + 1)):.1f}" for i in places) + " |")
    lines += ["", "| Mode | Runs checked | Walls nobody could pass | Least of the circle ever left to a perfect player |", "|---|---|---|---|"]
    for mode in modes:
        got = [fairness(app, mode, 100 + s, args.limit, s % len(NAMES)) for s in range(args.fair)]
        lines.append(f"| {mode} | {len(got)} of {args.limit:g} s | {sum(x == 0 for x, _ in got)} | {min(got)[0]:.1%}, {min(got)[1]:.0f} s in |")
    text = "\n".join(lines)
    print(text)
    if args.out:
        Path(args.out).write_text("# Hex Pulse playtest report\n\n" + text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Made-up players fly Hex Pulse's own rules, with no window, and every wall is checked for a way through.

    python tools/hex_pulse_playtest.py                       # prints the report, on eight cores
    python tools/hex_pulse_playtest.py --out docs/remakes/hex-pulse-playtest.md

The players look at a wall only once the one before it is behind them, let go of a key a little too soon or too late, go
the wrong way now and then, and on their first goes don't know that the clockwork's rings still turn.

Fairness is worked out exactly, not left to them: from the start of a run the tool keeps every angle a perfect player
could be at, spreads it by the game's own steering and takes away what each wall hits. If nothing were ever left, the
game would have made a wall nobody could pass. Thin ice counts as solid there: the way round it must always be open too.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
from multiprocessing import get_context
from pathlib import Path
from statistics import median
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"

import numpy as np  # noqa: E402

DT = 1 / 60
SPOTS = 720


class Player(NamedTuple):
    """Somebody made up. All times in seconds."""

    turn: float          # from one wall being past to answering the next, and how much that varies
    vary: float
    hand: float          # a key is let go this much too soon or too late
    slip: float          # chance, at each wall, of going the wrong way at first
    notice: float        # and how long until that is noticed
    plan: int            # how many walls ahead count when there are two ways to go


PLAYERS = {"master": Player(0.035, 0.012, 0.008, 0.0005, 0.12, 3), "expert": Player(0.07, 0.03, 0.015, 0.002, 0.16, 3), "average": Player(0.16, 0.06, 0.030, 0.010, 0.24, 2),
           "beginner": Player(0.28, 0.10, 0.050, 0.030, 0.34, 1)}
SEASONED = 20            # goes after which nobody gets any better here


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


class End(NamedTuple):
    t: float
    dead: bool
    level: int
    close: int
    ice: int
    place: int           # where it ended
    inside: float        # and how long after getting there
    sides: int           # how many sides away the way out was when the wall before it was past
    spent: tuple         # seconds flown in each place
    why: str             # "slip", "late" (it was on its way) or "hand" (it stood there, not well enough)


def fly(app, mode: str, who: Player, seed: int, limit: float, first: int = 0, go: int = SEASONED, dt: float = DT) -> End:
    """One run of a made-up player, on its ``go``-th try."""
    from arcadium.games.hex_pulse.game import ORBIT
    from arcadium.games.hex_pulse.render import SECTOR

    g = fresh(app, mode, seed, first)
    rng = random.Random(seed * 7 + 1)
    green = 0.5 * math.exp(-(go - 1) / 6)                     # what is still new costs time
    row = None                                                 # the wall it is looking at
    act_at, aim, press, let_go, slipped, sides = 0.0, 0.0, 0.0, 0.0, False, 0

    def off(angle: float) -> float:
        return (angle - g.pa + math.pi) % math.tau - math.pi

    def choose(ahead) -> float:
        """The middle of the side it goes for."""
        r = ahead[0]
        shown = g._shown(r) if go <= 3 else r.mask            # a beginner goes where the gap is just now
        gaps = [s for s in range(6) if not (r.mask >> s) & 1 or not (shown >> s) & 1] if shown == r.mask else [s for s in range(6) if not (shown >> s) & 1]
        joined = len(ahead) > 1 and ahead[1].T == ahead[0].T + ahead[0].D

        def cost(s: int) -> float:
            c, at = abs(off((s + 0.5) * SECTOR)), s
            for i, q in enumerate(ahead[1:max(who.plan, 2 if joined else 1)]):
                hop = min(min((o - at) % 6, (at - o) % 6) for o in range(6) if not (q.mask >> o) & 1)
                c += (1.5 if joined and not i else 0.35) * hop * SECTOR
            return c

        best = min(gaps, key=cost)
        if r.thin:                                             # not enough time to go round: through the ice
            left = (r.a - ORBIT) / g.track.pace * g.track.step
            if abs(off((best + 0.5) * SECTOR)) / g.omega > left:
                best = min(gaps + [s for s in range(6) if (r.thin >> s) & 1], key=lambda s: abs(off((s + 0.5) * SECTOR)))
        return (best + 0.5) * SECTOR

    while not g.dead and g.t < limit:
        ahead = [r for r in g.rows if r.a + r.th > ORBIT * 0.87 - 9 and r.mask]
        if ahead and ahead[0] is not row:
            row = ahead[0]
            act_at = g.t + max(0.02, rng.gauss(who.turn, who.vary) * (1 + green))
            slipped, sides = False, min(round(abs(off((s + 0.5) * SECTOR)) / SECTOR) for s in range(6) if not (row.mask >> s) & 1)
        if row is not None and g.t >= act_at and row.a < 700:
            aim = choose(ahead) if ahead else aim
            d = off(aim)
            if press == 0.0 and abs(d) > 0.2:
                press = math.copysign(1.0, d)
                let_go = rng.gauss(0.0, who.hand) * g.omega
                if not slipped and rng.random() < who.slip * (1 + green):
                    slipped, press = True, -press
                    act_at = g.t + who.notice                  # not looked at again until then
            elif press and (abs(d) < 0.10 + let_go or d * press < 0) and abs(d) < 2.6:
                press = 0.0
                act_at = g.t + who.turn * 0.6                  # is it well placed? If not, a second press
        g._fly(dt, press)
    ice = sum(k == "break" for _t, k in g.marks)
    spent = [0.0] * 5
    for (place, since), until in zip(g.visits, [t for _p, t in g.visits[1:]] + [g.t], strict=True):
        spent[place] += until - since
    return End(g.t, g.dead, g.level, g.close_calls, ice, g.stage, g.t - g.visits[-1][1], sides, tuple(spent), "slip" if slipped else "late" if press or g.t < act_at else "hand")


_app = None


def _start() -> None:
    from arcadium.app import App
    from arcadium.core.storage import Storage

    global _app
    _app = App(headless=True, audio=False, engine=False, storage=Storage(memory=True))


def _job(job):
    kind, *args = job
    return fly(_app, *args) if kind == "fly" else fairness(_app, *args)


def mid(xs, q: float = 0.5) -> float:
    return float(np.quantile(list(xs), q))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=60, help="runs behind each number")
    p.add_argument("--limit", type=float, default=400.0, help="seconds after which a run is stopped")
    p.add_argument("--fair", type=int, default=10, help="endless runs per mode for the fairness check")
    p.add_argument("--modes", default="Normal,Hard,Hyper")
    p.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1))
    p.add_argument("--out")
    args = p.parse_args(argv)

    from arcadium.games.hex_pulse.track import NAMES

    modes, places = args.modes.split(","), range(len(NAMES))
    seeds = range(1, args.runs + 1)
    want = {}                                                  # what is asked for: a name -> jobs
    for m in modes:
        for who, player in PLAYERS.items():
            for go in (1, SEASONED):
                want[m, who, go] = [("fly", m, player, s, args.limit, 0, go) for s in seeds]
        for i in places:
            want[m, "from", i] = [("fly", m, PLAYERS["average"], s, args.limit, i) for s in seeds]
        want[m, "slow"] = [("fly", m, PLAYERS["average"], s, args.limit, 0, SEASONED, 1 / 30) for s in seeds]
        want[m, "fair"] = [("fair", m, 100 + s, 330.0, s % len(NAMES)) for s in range(args.fair)]
    flat = sorted(((k, i, j) for k, js in want.items() for i, j in enumerate(js)), key=lambda x: x[2][0] != "fair" and not {"expert", "master"} & set(x[0]))
    with get_context("spawn").Pool(args.jobs, initializer=_start) as pool:
        got = {(k, i): r for (k, i, _), r in zip(flat, pool.map(_job, [j for *_, j in flat], chunksize=4), strict=True)}
    res = {k: [got[k, i] for i in range(len(js))] for k, js in want.items()}

    lines = [f"Made by `python tools/hex_pulse_playtest.py`: made-up players on the game's own rules, {args.runs} runs behind each number.", "",
             "| Mode | Player | First go, s | After twenty goes, s (half of them between) | Places | Close calls | Ice broken | Over in 10 s | Still flying after "
             f"{args.limit:g} s |", "|---|---|---|---|---|---|---|---|---|"]
    share = lambda xs: f"{100 * sum(xs) / len(xs):.0f}%"        # noqa: E731
    for m in modes:
        for who in PLAYERS:
            new, old = res[m, who, 1], res[m, who, SEASONED]
            lines.append(f"| {m} | {who} | {mid(e.t for e in new):.0f} | {mid(e.t for e in old):.0f} ({mid((e.t for e in old), .25):.0f}–{mid((e.t for e in old), .75):.0f}) | "
                         f"{mid(e.level for e in old):.0f} | {mid(e.close for e in old):.0f} | {np.mean([e.ice for e in old]):.1f} | {share([e.t < 10 for e in new])} of first goes, "
                         f"{share([e.t < 10 for e in old])} later | {share([not e.dead for e in old])} |")
    lines += ["", "What ends a run (after twenty goes): the way out was so many sides away when the wall before was past, and what went wrong.", "",
              "| Mode | Player | 0 | 1 | 2 | 3 | Wrong way at first | Not there in time | Not well placed |", "|---|---|---|---|---|---|---|---|---|"]
    for m in modes:
        for who in PLAYERS:
            es = [e for e in res[m, who, SEASONED] if e.dead]
            if es:
                lines.append(f"| {m} | {who} | " + " | ".join(share([e.sides == k for e in es]) for k in range(4)) + " | "
                             + " | ".join(share([e.why == k for e in es]) for k in ("slip", "late", "hand")) + " |")
    lines += ["", "Ends for every minute flown in a place, over all runs of average players and beginners:", "",
              "| Mode | Player | " + " | ".join(NAMES) + " | First 3 s of a place | The rest of it |", "|---" * (len(NAMES) + 4) + "|"]
    for m in modes:
        for who in ("average", "beginner"):
            es = [e for go in (1, SEASONED) for e in res[m, who, go]] + ([e for i in places for e in res[m, "from", i]] if who == "average" else [])
            rate = [60 * sum(e.dead and e.place == i for e in es) / max(1e-9, sum(e.spent[i] for e in es)) for i in places]
            young = sum(e.dead and e.inside < 3 for e in es) / max(1e-9, sum(3 * (e.level - 1) + min(3, e.inside) for e in es) / 60)
            rest = sum(e.dead and e.inside >= 3 for e in es) / max(1e-9, sum(e.t - 3 * (e.level - 1) - min(3, e.inside) for e in es) / 60)
            lines.append(f"| {m} | {who} | " + " | ".join(f"{x:.1f}" for x in (*rate, young, rest)) + " |")
    lines += ["", "How long an average player lasts when a run begins in each place, in seconds:", "", "| Mode | " + " | ".join(NAMES) + " | From the first, at 30 pictures a second |",
              "|---" * (len(NAMES) + 2) + "|"]
    for m in modes:
        lines.append(f"| {m} | " + " | ".join(f"{mid(e.t for e in res[m, 'from', i]):.0f}" for i in places) + f" | {mid(e.t for e in res[m, 'slow']):.0f} |")
    lines += ["", "| Mode | Runs checked | Walls nobody could pass | Least of the circle ever left to a perfect player |", "|---|---|---|---|"]
    for m in modes:
        f = res[m, "fair"]
        if not f:
            continue
        lines.append(f"| {m} | {len(f)} of 330 s | {sum(x == 0 for x, _ in f)} | {min(f)[0]:.1%}, {min(f)[1]:.0f} s in |")
    text = "\n".join(lines)
    print(text)
    if args.out:
        Path(args.out).write_text("# Hex Pulse playtest report\n\n" + text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Made-up players play Gem Cascade's own rules, with no window.

    python tools/gem_cascade_playtest.py                       # prints the report, on eight cores
    python tools/gem_cascade_playtest.py --out docs/remakes/gem-cascade-playtest.md

The players look over a board that has come to rest and notice one possible swap after another, the most obvious ones not
sooner than the rest. Once they have looked long enough they take the best they have noticed, by what they know of the game.
Now and then they swap two stones that do nothing. How fast they are and what they know is an assumption.
"""

from __future__ import annotations

import argparse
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

DT = 1 / 30
CALM = 4                 # without a clock everybody looks this much longer


class Player(NamedTuple):
    """Somebody made up. Times in seconds."""

    find: float          # how long it takes, on average, to notice any one swap that is there
    look: float          # and how long the board is looked at when something has been found already
    hand: float          # from knowing to swapping
    slip: float          # chance that a swap does nothing
    knows: int           # 0: takes what it sees first, 1: likes four and gold, 2: counts what goes, 3: and what falls together after it


PLAYERS = {"master": Player(3.0, 0.9, 0.20, 0.002, 3), "expert": Player(6.0, 0.9, 0.28, 0.01, 2),
           "average": Player(14.0, 0.8, 0.38, 0.03, 1), "beginner": Player(34.0, 0.3, 0.55, 0.08, 0)}


def fresh(app, mode: str, seed: int):
    from arcadium.games.base import by_id
    from arcadium.games.gem_cascade.game import GemCascade

    random.seed(seed)
    g = GemCascade(app, by_id("gem_cascade"), mode)
    nothing = lambda *a, **k: None  # noqa: E731
    g.save = g.game_over = g.feel = g._board_input = g._gem_pop_fx = nothing
    g.particles.emit = g.particles.burst = g.backdrop.update = nothing
    g.won = set()
    g.unlock = g.won.add
    return g


def worth(grid, move, knows: int) -> float:
    """What a player thinks of a swap."""
    from arcadium.games.gem_cascade import board as B

    if not knows:
        return 0.0
    a, b = move
    B._swap(grid, a, b)
    try:
        ga, gb = grid[a[0]][a[1]], grid[b[0]][b[1]]
        both = B.PRISM in (ga.special, gb.special) or (ga.special and gb.special)
        plan = B.plan_swap_special(grid, a, b) if both else B.plan_matches(grid, [a, b])
        if knows == 1:
            return len(plan.spawns) * 2 + len(plan.activations) + (plan.prism_from is not None) * 2
        points = 10 * len(plan.cells) + plan.bonus + 60 * len(plan.spawns)
        if knows == 3:                                         # what falls together without the stones nobody can know yet
            now = [[B.Gem(g.kind, g.special) for g in row] for row in grid]
            step = 1
            while plan.cells and step < 8:
                B.apply_clear(now, plan)
                for c in range(B.N):
                    left = [now[r][c] for r in range(B.N) if now[r][c] is not None]
                    left = [None] * (B.N - len(left)) + left
                    for r in range(B.N):
                        now[r][c] = left[r]
                plan, step = B.plan_matches(now), step + 1
                points += step * (10 * len(plan.cells) + plan.bonus)
        return points
    finally:
        B._swap(grid, a, b)


class Run(NamedTuple):
    points: int
    level: int
    t: float
    swaps: int
    waited: float        # seconds the board was moving and nobody could do anything
    made: int
    fired: int
    longest: int
    won: frozenset
    hints: int
    shuffles: int
    choices: float       # swaps there were to choose from, on average
    after: int           # points from cascades: every step after the first


def play(app, mode: str, who: Player, seed: int, limit: float, dt: float = DT) -> Run:
    g = fresh(app, mode, seed)
    rng = random.Random(seed * 7 + 1)
    t = waited = 0.0
    hints = shuffles = after = 0
    choices = []
    seen, at, still = [], 0.0, None
    note = g._note

    def noted(plan, gain):
        nonlocal after
        after += gain if g.cascade > 1 else 0
        note(plan, gain)
    g._note = noted
    while g.phase != "end" and t < limit:
        if g.phase == "idle":
            if still is None:                                  # it has come to rest: when each swap would be noticed
                still = 0.0
                seen = sorted((rng.expovariate(1 / who.find), m) for m in g.moves_cache)
                choices.append(len(seen))
                first = seen[0][0]
                if first > 6.5:                                # the hint comes first
                    hints, first = hints + 1, 6.5 + 0.4
                at = max(first, who.look * (1 if mode == "Timed" else CALM)) + who.hand * rng.uniform(0.7, 1.3)
            still += dt
            if still >= at:
                if rng.random() < who.slip:                    # two stones that do nothing
                    good = set(g.moves_cache)
                    bad = [((r, c), (r, c + 1)) for r in range(8) for c in range(7) if ((r, c), (r, c + 1)) not in good]
                    g._try_swap(*rng.choice(bad))
                else:
                    known = [m for s, m in seen if s <= at] or [g.hint or seen[0][1]]
                    g._try_swap(*max(known, key=lambda m: worth(g.grid, m, who.knows)))
                still = None
        elif g.started:
            waited += dt
        was = g.phase
        g.update(dt)
        shuffles += g.phase == "shuffle" != was
        t += dt * g.started
    return Run(g.points, g.level, t, len(g.turns), waited, g.specials_made, g.fired, g.best_combo, frozenset(g.won), hints, shuffles, float(np.mean(choices)), after)


_app = None


def _start() -> None:
    from arcadium.app import App
    from arcadium.core.storage import Storage

    global _app
    _app = App(headless=True, audio=False, engine=False, storage=Storage(memory=True))


def _job(job) -> Run:
    return play(_app, *job)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=60, help="runs behind each number")
    p.add_argument("--limit", type=float, default=300.0, help="seconds after which a run is stopped (Zen has no end of its own)")
    p.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1))
    p.add_argument("--out")
    args = p.parse_args(argv)
    modes = ("Timed", "Moves", "Zen")
    want = [(m, who, s) for s in range(1, args.runs + 1) for m in modes for who in PLAYERS]
    with get_context("spawn").Pool(args.jobs, initializer=_start) as pool:
        got = pool.map(_job, [(m, PLAYERS[who], s, args.limit) for m, who, s in want], chunksize=4)
        pool.close()                                           # (asked to stop, a worker with pygame in it may not)
        pool.join()
    res = {(m, who): [r for (a, b, _s), r in zip(want, got, strict=True) if (a, b) == (m, who)] for m in modes for who in PLAYERS}

    q = lambda xs, f=0.5: f"{np.quantile(list(xs), f):,.0f}"      # noqa: E731
    share = lambda xs: f"{100 * np.mean(list(xs)):.0f}%"         # noqa: E731
    lines = [f"Made by `python tools/gem_cascade_playtest.py`: made-up players on the game's own rules, {args.runs} runs behind each number. Zen is stopped after {args.limit:g} s.", "",
             "| Mode | Player | Points (half of them between) | Level | Seconds | Swaps | Points a swap | From cascades | Time the board moves |", "|---" * 9 + "|"]
    for (m, who), rs in res.items():
        lines.append(f"| {m} | {who} | {q(r.points for r in rs)} ({q((r.points for r in rs), .25)}–{q((r.points for r in rs), .75)}) | {q(r.level for r in rs)} | {q(r.t for r in rs)} | {q(r.swaps for r in rs)} | "
                     f"{sum(r.points for r in rs) / sum(r.swaps for r in rs):.0f} | {100 * sum(r.after for r in rs) / sum(r.points for r in rs):.0f}% | {100 * sum(r.waited for r in rs) / sum(r.t for r in rs):.0f}% |")
    lines += ["", "| Mode | Player | Gold stones made | Set off | Longest cascade | Hints | Runs with a shuffle | Swaps to choose from | Avalanche | Prism maker | Gem rush |", "|---" * 11 + "|"]
    for (m, who), rs in res.items():
        lines.append(f"| {m} | {who} | {q(r.made for r in rs)} | {q(r.fired for r in rs)} | {q(r.longest for r in rs)} | {np.mean([r.hints for r in rs]):.1f} | {share(r.shuffles > 0 for r in rs)} | {np.mean([r.choices for r in rs]):.0f} | "
                     + " | ".join(share(k in r.won for r in rs) for k in ("cascade_6", "prism", "timed_10k")) + " |")
    lines += ["", "How often the better player has more points, one run each:", "", "| Mode | " + " | ".join(f"{a} over {b}" for a, b in zip(list(PLAYERS), list(PLAYERS)[1:], strict=False)) + " |", "|---" * 4 + "|"]
    for m in modes:
        lines.append(f"| {m} | " + " | ".join(share(x.points > y.points for x in res[m, a] for y in res[m, b]) for a, b in zip(list(PLAYERS), list(PLAYERS)[1:], strict=False)) + " |")
    text = "\n".join(lines)
    print(text)
    if args.out:
        Path(args.out).write_text("# Gem Cascade playtest report\n\n" + text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

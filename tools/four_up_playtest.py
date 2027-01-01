"""Made-up players play Four Up's own matches against its CPU, with no window.

    python tools/four_up_playtest.py                       # prints the report, on eight cores
    python tools/four_up_playtest.py --out docs/remakes/four-up-playtest.md

A player sees a four that can be made, by either side, more or less surely, and one on a slope less surely than one that lies or
stands. Whoever plans looks some discs ahead, and misjudges what comes after. How well they see and plan is an assumption.
The hard CPU thinks for as long as it does in the game, so a number in its rows is a little different each time.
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


class Player(NamedTuple):
    """Somebody made up."""

    own: float           # chance to see a four of their own
    theirs: float        # to see one that has to be stopped
    under: float         # to see that a disc lets the other side in on top of it
    ahead: int           # how many discs they look ahead
    vague: float         # how far off they are about what comes after that
    think: float         # seconds over a disc, the middle of many


PLAYERS = {"master": Player(1.0, 1.0, 1.0, 9, 0.5, 5.0), "expert": Player(1.0, 0.995, 0.98, 6, 2.0, 4.5), "good": Player(0.99, 0.97, 0.9, 4, 4.0, 4.0),
           "average": Player(0.96, 0.9, 0.7, 2, 7.0, 3.0), "beginner": Player(0.88, 0.7, 0.3, 0, 12.0, 2.5)}
MODES = ("Vs CPU", "Vs CPU Hard")


def choose(b, who: Player, dice: random.Random) -> int:
    """The column this player would drop into."""
    from arcadium.games.four_up import logic as L

    def seen(stones: int, chance: float, cells: int) -> list:
        out = []
        for c in range(L.W):
            bit = cells & L._COL[c]
            if bit and L.winning_cells(stones, b.mask) & bit:
                slope = not any(L.has_four(stones | bit) and _plain(stones | bit, n) for n in (1, L.H1))
                if dice.random() < (chance ** 2 if slope else chance):
                    out.append(c)
        return out
    free, theirs = L.playable(b.mask), b.pos ^ b.mask
    for stones, chance in ((b.pos, who.own), (theirs, who.theirs)):
        if got := seen(stones, chance, free):
            return dice.choice(got)
    bad = set(seen(theirs, who.under, free << 1 & L.BOARD_MASK))
    best, pick = -1e9, b.legal()[0]
    eye = L.Search(b, 1, {}, dice)
    eye._deadline = math.inf
    for c in b.legal():
        pos, mask = b.pos ^ b.mask, b.mask | (b.mask + L.bottom_cell(c))
        worth = -eye._nm(pos, mask, who.ahead - 1, -L.WIN * 2, L.WIN * 2, 1, b.moves + 1) if who.ahead else 3 - abs(3 - c)
        worth += dice.gauss(0, who.vague) - (5000 if c in bad else 0)
        if worth > best:
            best, pick = worth, c
    return pick


def _plain(stones: int, step: int) -> bool:
    m = stones & (stones >> step)
    return bool(m & (m >> 2 * step))


class Round(NamedTuple):
    winner: int | None
    began: int
    discs: int           # the winner's
    columns: tuple
    why: str             # why it was lost, if it was


class Match(NamedTuple):
    won: bool
    rounds: list
    t: float             # seconds from the first disc to the last
    mine: float          # of them: your turn
    thinks: float        # the CPU's turn, until it lets go
    trophies: frozenset


def play(app, mode: str, who: Player, seed: int, dt: float = 1 / 60) -> Match:
    from arcadium.games.base import by_id
    from arcadium.games.four_up import logic as L
    from arcadium.games.four_up.game import FourUp

    random.seed(seed)
    g = FourUp(app, by_id("four_up"), mode)
    nothing = lambda *a, **k: None  # noqa: E731
    g.game_over = g.feel = g._handle_input = nothing
    g.particles.emit = g.particles.burst = g.backdrop.update = g.place.update = nothing
    won = set()
    g.unlock = won.add
    dice = random.Random(seed * 7 + 1)
    t = mine = thinks = 0.0
    wait = None
    while g.state != "match_end":
        g.update(dt)
        t += dt
        if g.state != "turn":
            wait = None
        elif g.human_turn:
            mine += dt
            if wait is None:
                wait = who.think * math.exp(dice.gauss(0, 0.5))
            wait -= dt
            if wait <= 0:
                g._drop(choose(g.board, who, dice))
        else:
            thinks += dt
    rounds = [Round(r.winner, r.first, r.discs, tuple(r.columns), L.turning(r.first, r.columns)[0] if r.winner == 1 else "") for r in g.told_rounds]
    return Match(g.wins[0] > g.wins[1], rounds, t, mine, thinks, frozenset(won))


_app = None


def _start() -> None:
    from arcadium.app import App
    from arcadium.core.storage import Storage

    global _app
    _app = App(headless=True, audio=False, engine=False, storage=Storage(memory=True))


def _job(job) -> Match:
    return play(_app, *job)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--matches", type=int, default=100, help="matches behind each number against the CPU")
    p.add_argument("--hard", type=int, default=32, help="and against the hard one, which takes its time")
    p.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1))
    p.add_argument("--out")
    args = p.parse_args(argv)
    want = [(m, who, s) for m in MODES for who in PLAYERS for s in range(1, 1 + (args.hard if m == MODES[1] else args.matches))]
    with get_context("spawn").Pool(args.jobs, initializer=_start) as pool:
        got = pool.map(_job, [(m, PLAYERS[who], s) for m, who, s in want], chunksize=1)
        pool.close()                                           # (asked to stop, a worker with pygame in it may not)
        pool.join()

    share = lambda xs: f"{100 * np.mean(list(xs)):.0f}%"         # noqa: E731
    lines = [f"Made by `python tools/four_up_playtest.py`: made-up players in the real game, {args.matches} matches behind each row against the CPU and {args.hard} against the hard one.", "",
             "| Against | Player | Matches won | Rounds won | when they begin | when it begins | Drawn | Minutes | Discs in a round | Your turn | CPU's turn |", "|---" * 11 + "|"]
    more = ["", "Why rounds were lost (see `logic.turning`), how different rounds are, and trophies:", "",
            "| Against | Player | Own four missed | Not stopped | Let in on top | Nothing helped | The same round twice | Four in a line | Quick four | Match winner | Clean sweep |", "|---" * 11 + "|"]
    for m in MODES:
        for who in PLAYERS:
            ms = [r for (a, b, _s), r in zip(want, got, strict=True) if (a, b) == (m, who)]
            rs = [r for x in ms for r in x.rounds]
            lost = [r.why for r in rs if r.winner == 1]
            lines.append(f"| {m} | {who} | {share(x.won for x in ms)} | {share(r.winner == 0 for r in rs)} | {share(r.winner == 0 for r in rs if r.began == 0)} | {share(r.winner == 0 for r in rs if r.began == 1)} | "
                         f"{share(r.winner is None for r in rs)} | {np.median([x.t for x in ms]) / 60:.1f} | {np.median([len(r.columns) for r in rs]):.0f} | {share(x.mine / x.t for x in ms)} | {share(x.thinks / x.t for x in ms)} |")
            more.append(f"| {m} | {who} | " + " | ".join(share(w == k for w in lost) if lost else "-" for k in ("win", "block", "opened", "double"))
                        + f" | {100 * (1 - len({r.columns for r in rs}) / len(rs)):.0f}% | " + " | ".join(share(k in x.trophies for x in ms) for k in ("first_round", "quick_four", "beat_cpu", "sweep")) + " |")
    text = "\n".join(lines + more)
    print(text)
    if args.out:
        Path(args.out).write_text("# Four Up playtest report\n\n" + text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

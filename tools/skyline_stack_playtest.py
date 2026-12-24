"""Measure Skyline Stack: how high towers get, what ends them, how soon each height and trophy comes, and what a slow picture costs.

    python tools/skyline_stack_playtest.py                                 # every part, on every core
    python tools/skyline_stack_playtest.py --only goes --out report.md     # the parts are listed under --help

Three made-up players press a button when the slab looks right to them. What they see is a little old: a picture is worked out,
sent to the screen and shown, and the press waits for the next frame. They press as if it were not, see on which side the cut
falls, and learn from it, some quicker than others. How exactly a hand can time a press is assumed, so one part goes through the
whole range. The towers are worked out by the game's own rules, one drop at a time, and ``check`` plays some of them again in
the game itself, frame by frame.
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
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

PARTS = ("goes", "ends", "hands", "frames", "zen", "check")
ENDLESS = 400                               # a tower this high is taken down
GOES = 30                                   # one player's goes, one after the other: what was learnt is kept
FPS = 60

# ``hand``: how far off a press is (one standard deviation, in seconds). ``eye``: the same for judging the middle, in the game's
# units (the first floor is 4 wide). ``habit``: how much of the delay between a slab and its picture the player is used to before
# the first go, and ``learn``: how much of a cut's lateness goes into the next drop. ``look``: seconds a new slab is looked at
# before it can be let go. ``wait``: how often another pass is waited for. ``slip``: how often a press is a good deal off.
PLAYERS = {
    "expert": dict(hand=0.012, eye=0.03, habit=0.7, learn=0.25, look=0.32, wait=0.02, slip=0.004),
    "average": dict(hand=0.025, eye=0.05, habit=0.3, learn=0.12, look=0.45, wait=0.1, slip=0.015),
    "novice": dict(hand=0.05, eye=0.08, habit=0.0, learn=0.06, look=0.6, wait=0.25, slip=0.04),
}
SLIP = 0.12                                 # how far off a slip is (one standard deviation, in seconds)
PANEL, WIRE = 0.008, 0.004                  # seconds a screen takes to show a picture, and a key press to arrive
THIN = 0.8                                  # a floor narrower than this (a fifth of a full one) is thin


# ---------------------------------------------------------------- a player
class Player:
    """``ahead``: how many frames after the last picture the game lets a slab go (``frames_ahead`` measures it)."""

    def __init__(self, kind: str | dict, seed: int, fps: float = FPS, ahead: int = 0):
        self.__dict__.update(PLAYERS[kind] if isinstance(kind, str) else kind)
        self.rnd = random.Random(f"player {seed}")
        self.fps, self.ahead = fps, ahead
        self.shown = 1.5 / fps + PANEL      # a picture is on its way for one frame, and then stands still for another
        self.used_to = self.habit * (self.shown + WIRE + (ahead - 0.5) / fps)      # (a press waits half a frame, and acts on the picture before it)

    def press(self, phase: float, speed: float) -> float:
        """When this player presses, in seconds after a slab appeared at ``phase``."""
        from arcadium.games.skyline_stack import rules

        rnd = self.rnd
        at = ((math.pi if phase > 0 else 0.0) - phase) / speed              # the first time it is over the middle
        while at < self.look or rnd.random() < self.wait:
            at += math.pi / speed
        off = rnd.gauss(0.0, self.hand) + rnd.gauss(0.0, self.eye) / (rules.AMP * speed)
        if rnd.random() < self.slip:
            off += rnd.gauss(0.0, SLIP)
        return max(0.05, at + self.shown - self.used_to + off)

    def saw(self, late: float) -> None:
        """A cut shows how late it was (seconds, less than nothing when early). A perfect landing doesn't: it snaps into place."""
        self.used_to += self.learn * max(-0.1, min(0.1, late))


# ---------------------------------------------------------------- one go, by the rules
def tower(player: Player, seed: int, zen: bool = False) -> dict:
    from arcadium.games.skyline_stack import rules

    sides = random.Random(f"sides {seed}")
    centre, size, n, chain, best_chain, spent = [0.0, 0.0], [rules.START_SIZE] * 2, 0, 0, 0, 0.0
    drops, misses, grown = [], 0, 0
    while n < (rules.ZEN_FLOORS if zen else ENDLESS):
        speed, axis = rules.omega(n, zen), rules.axis_of(n)
        phase = sides.choice((-1, 1)) * rules.START
        t = player.press(phase, speed) + WIRE
        k = max(math.ceil(0.2 * player.fps), math.ceil(t * player.fps))     # the frame that hears of it (a new slab can't be let go at once)
        let_go = phase + speed * (k - 1 + player.ahead) / player.fps
        d = rules.drop(centre, size, axis, rules.swing(centre[axis], let_go), chain, zen, n)
        late, past = rules.aside(let_go, speed)
        spent += k / player.fps
        drops.append((n, d.kind, late if past else -late, size[axis], d.share))
        if d.kind == "miss":
            misses, chain = misses + 1, 0
            if not zen:
                break
            continue
        if d.kind == "cut":
            player.saw(late if past else -late)
        chain = chain + 1 if d.kind == "perfect" else 0
        best_chain, grown = max(best_chain, chain), grown + d.grew
        centre, size, n = d.centre, d.size, n + 1
    return dict(floors=n, time=spent, drops=drops, chain=best_chain, grown=grown, misses=misses, size=size, perfect=sum(d[1] == "perfect" for d in drops))


# ---------------------------------------------------------------- the same go, in the game
_APP: dict = {}


def _game(zen: bool = False):
    if not _APP:
        from arcadium.app import App
        from arcadium.core.storage import Storage

        _APP["app"] = App(headless=True, audio=False, storage=Storage(memory=True))
    from arcadium.games.base import by_id

    _APP["app"].launch(by_id("skyline_stack"), "Zen" if zen else "Classic")
    return _APP["app"].current_game


def close() -> None:
    """Done with the game."""
    if _APP:
        _APP["app"].running = False
        _APP.clear()


def _tap(g, frames: int = 1) -> None:
    """A frame in which a tap arrives."""
    import pygame

    g.input.begin_frame()
    g.input.pressed_keys.add(pygame.K_SPACE)
    g.update(1 / FPS)
    g.input.begin_frame()


def frames_ahead() -> int:
    """How many frames after the last picture the game lets a slab go: measured, by letting one go."""
    g = _game()
    for _ in range(20):
        g.input.begin_frame()
        g.update(1 / FPS)
    seen, axis, step = g.slab["phase"], g.slab["axis"], g._omega() / FPS
    got: list = []
    from arcadium.games.skyline_stack import rules

    real = rules.drop
    rules.drop = lambda centre, size, a, at, *rest: (got.append(at), real(centre, size, a, at, *rest))[1]
    try:
        _tap(g)
    finally:
        rules.drop = real
    return min(range(4), key=lambda k: abs(rules.swing(g.floors[0].c[axis], seen + k * step) - got[0]))


def replay(player: Player, seed: int, zen: bool = False) -> dict:
    """The same go as ``tower``, in the game itself."""
    g = _game(zen)
    g.sides = random.Random(f"sides {seed}")
    g._spawn_slab()
    chains = 0
    while not g.over and len(g.floors) <= ENDLESS:
        s, drops, before = g.slab, len(g.floors) + g.misses, g.combo
        k = max(math.ceil(0.2 * FPS), math.ceil((player.press(s["phase"], g._omega()) + WIRE) * FPS))
        for _ in range(k - 1):
            g.input.begin_frame()
            g.update(1 / FPS)
        _tap(g)
        if len(g.floors) + g.misses == drops:
            break                           # (a tap that went nowhere: the towers will differ)
        top = g.floors[-1]
        if top.info.get("kind") == "cut" and s is not g.slab and g.misses + len(g.floors) == drops + 1 and g.combo == 0:
            from arcadium.games.skyline_stack import rules

            axis = top.info["axis"]
            off = (top.info["at"][axis] - (g.floors[-2].c[axis])) / rules.AMP
            late = math.asin(max(-1.0, min(1.0, abs(off)))) / rules.omega(len(g.floors) - 2, zen)
            going = -1 if math.cos(s["phase"]) < 0 else 1
            player.saw(late if off * going > 0 else -late)
        chains = max(chains, g.combo, before)
    return dict(floors=len(g.floors) - 1, perfect=g.perfects, misses=g.misses, chain=chains)


# ---------------------------------------------------------------- jobs
def goes(kind: str, seed: int, ahead: int, fps: float = FPS, zen: bool = False, many: int = GOES, uneven: float = 0.0) -> list:
    """One player's goes, one after the other. ``uneven``: by how much of itself the frame rate differs from go to go."""
    p, out, rate = Player(kind, seed, fps, ahead), [], random.Random(f"rate {seed}")
    for i in range(many):
        p.fps = fps * (1.0 + rate.uniform(-uneven, uneven))
        r = tower(p, seed * 1000 + i, zen)
        thin = next((n for n, _, _, wide, _ in r["drops"] if wide < THIN), None)
        last = r["drops"][-1]
        cuts = [d[2] for d in r["drops"] if d[1] == "cut"]
        out.append(dict(player=kind, go=i, floors=r["floors"], time=r["time"], perfect=r["perfect"], chain=r["chain"], grown=r["grown"], misses=r["misses"],
                        drops=len(r["drops"]), thin=thin, wide=last[3], behind=sum(c > 0 for c in cuts), cuts=len(cuts)))
    return out


def hands(ms: float, seed: int, ahead: int) -> dict:
    """Somebody whose presses are off by so many milliseconds, with a perfect eye, and used to the delay."""
    r = tower(Player(dict(PLAYERS["expert"], hand=ms / 1000, eye=0.0, slip=0.0, habit=1.0), seed, ahead=ahead), seed)
    return dict(ms=ms, floors=r["floors"], time=r["time"], perfect=r["perfect"], drops=len(r["drops"]))


def check(kind: str, seed: int, zen: bool, ahead: int) -> bool:
    a, b = tower(Player(kind, seed, ahead=ahead), seed, zen), replay(Player(kind, seed, ahead=ahead), seed, zen)
    return all(a[k] == b[k] for k in b)


def job(a) -> tuple:
    what, f, *rest = a
    out = {"goes": goes, "hands": hands, "check": check}[f](*rest)
    return what, out if isinstance(out, list) else [out]


# ---------------------------------------------------------------- the report
def _mean(xs):
    xs = list(xs)
    return statistics.fmean(xs) if xs else 0.0


def _share(xs, q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else 0.0


def _pct(xs) -> str:
    return f"{_mean(xs):.0%}"


def _spread(xs) -> str:
    xs = list(xs)
    return f"{_share(xs, 0.1):.0f} / {_share(xs, 0.5):.0f} / {_share(xs, 0.9):.0f}"


def _table(head: list, rows: list) -> str:
    return "\n".join(["| " + " | ".join(map(str, r)) + " |" for r in (head, ["---"] * len(head), *rows)]) + "\n"


def _who(rows) -> list:
    return [p for p in PLAYERS if any(r["player"] == p for r in rows)]


def _until(rows, reached) -> str:
    """In which go something happened first, for the player in the middle, and the middle of the time played by all who took so many."""
    took: dict = {}
    for i in range(0, len(rows), GOES):
        one = rows[i:i + GOES]
        n = next((k for k, r in enumerate(one) if reached(r)), GOES)
        took.setdefault(n, []).append(sum(r["time"] for r in one[:n + 1]))
    n = _share([k for k, spent in took.items() for _ in spent], 0.5)
    return f"not in {GOES}" if n >= GOES else f"{n + 1} ({_share(took[n], 0.5) / 60:.1f} min)"


def report(res: dict, args) -> str:
    from arcadium.games.skyline_stack import rules

    out = ["# Skyline Stack playtest measurements\n",
           "Written by `tools/skyline_stack_playtest.py`. The players are made up: see the file for how each one sees and presses.\n",
           f"The game lets a slab go {res['ahead']} frame{'' if res['ahead'] == 1 else 's'} after the last picture the player saw.\n"]
    rows = res.get("goes", [])
    if rows and "goes" in res["parts"]:
        out.append(f"## Classic\n\n{args.runs} players of each kind, {GOES} goes each, one after the other. Three numbers in a cell are one in ten / the middle one / nine in ten.\n")
        table = []
        for p in _who(rows):
            for name, some in (("first", lambda r: r["go"] == 0), (f"{GOES - 9} to {GOES}", lambda r: r["go"] >= GOES - 10)):
                rs = [r for r in rows if r["player"] == p and some(r)]
                table.append([p, name, _spread(r["floors"] for r in rs), _spread(r["time"] for r in rs), f"{sum(r['perfect'] for r in rs) / sum(r['drops'] for r in rs):.0%}",
                              f"{_mean(r['chain'] for r in rs):.1f}", f"{_mean(r['grown'] for r in rs):.1f}", f"{sum(r['behind'] for r in rs) / max(1, sum(r['cuts'] for r in rs)):.0%}",
                              _pct(r["floors"] >= ENDLESS for r in rs)])
        out.append(_table(["Player", "Go", "Floors", "Time, s", "Perfect", "Best chain", "Floor grew", "Cuts on the far side", f"{ENDLESS} floors"], table))
        out.append(f"## In which go each height and trophy comes\n\nFor the player in the middle, with the time played by then. *Not in {GOES}*: half the players had not got there.\n")
        table = []
        for p in _who(rows):
            rs = [r for r in rows if r["player"] == p]
            table.append([p, *(_until(rs, lambda r, n=n: r["floors"] >= n) for k, n in rules.HEIGHTS.items() if n), _until(rs, lambda r: r["floors"] >= 15), _until(rs, lambda r: r["floors"] >= 35),
                          _until(rs, lambda r: r["chain"] >= 5)])
        out.append(_table(["Player", *(f"{rules.NAMES[k]} ({n})" for k, n in rules.HEIGHTS.items() if n), "15 floors", "35 floors", "Five perfect in a row"], table))
    if rows and "ends" in res["parts"]:
        out.append(f"## What ends a run\n\n*Thin* is less than {THIN / rules.START_SIZE:.0%} of a full floor along the way the slab slides. A tower that was *still wide* ended with one bad press.\n")
        table = []
        for p in _who(rows):
            rs = [r for r in rows if r["player"] == p and r["floors"] < ENDLESS]
            thin = [r for r in rs if r["thin"] is not None]
            table.append([p, _pct(r["wide"] < THIN for r in rs), _pct(r["wide"] >= 0.4 * rules.START_SIZE for r in rs), f"{_share([r['thin'] for r in thin], 0.5):.0f}",
                          _spread(r["floors"] - r["thin"] for r in thin)])
        out.append(_table(["Player", "Ended thin", "Still 40% wide or more", "First thin at floor", "Floors after that"], table))
    if hand := res.get("hands"):
        out.append("## How exactly a hand can time it\n\nSomebody with a perfect eye who is used to the delay, and whose presses are off by so many milliseconds (one standard deviation). Waiting for the next frame comes on top.\n")
        table = []
        for ms in sorted({r["ms"] for r in hand}):
            rs = [r for r in hand if r["ms"] == ms]
            table.append([ms, _spread(r["floors"] for r in rs), f"{_share([r['time'] for r in rs], 0.5) / 60:.1f}", f"{sum(r['perfect'] for r in rs) / sum(r['drops'] for r in rs):.0%}",
                          _pct(r["floors"] >= ENDLESS for r in rs)])
        out.append(_table(["Off by, ms", "Floors", "Minutes", "Perfect", f"{ENDLESS} floors"], table))
    if slow := res.get("frames"):
        out.append("## A slower picture\n\nThe same players in Classic on a machine that draws fewer pictures a second, give or take 6%: floors in the first go, and in the last ten.\n")
        rates = sorted({r["fps"] for r in slow})
        table = []
        for p in _who(slow):
            for name, some in (("first", lambda r: r["go"] == 0), (f"{GOES - 9} to {GOES}", lambda r: r["go"] >= GOES - 10)):
                table.append([p, name, *(_spread(r["floors"] for r in slow if r["player"] == p and r["fps"] == f and some(r)) for f in rates)])
        out.append(_table(["Player", "Go", *(f"{f} a second" for f in rates)], table))
    if zen := res.get("zen"):
        out.append(f"## Zen\n\n{rules.ZEN_FLOORS} floors, ten goes each.\n")
        table = []
        for p in _who(zen):
            rs = [r for r in zen if r["player"] == p]
            table.append([p, _spread(r["time"] for r in rs), f"{sum(r['perfect'] for r in rs) / sum(r['drops'] for r in rs):.0%}", _spread(r["misses"] for r in rs), _spread(r["chain"] for r in rs)])
        out.append(_table(["Player", "Time, s", "Perfect", "Misses", "Best chain"], table))
    if same := res.get("check"):
        out.append(f"## Against the game itself\n\n{len(same)} of these goes, played again in the game, frame by frame: {sum(same)} came out the same.\n")
    return "\n".join(out)


def measure(args) -> dict:
    parts = args.only.split(",") if args.only else list(PARTS)
    who, n, ahead = args.players.split(","), args.runs, frames_ahead()
    todo: list = []
    if {"goes", "ends"} & set(parts):
        todo += [("goes", "goes", p, s, ahead) for p in who for s in range(n)]
    if "hands" in parts:
        todo += [("hands", "hands", ms, s, ahead) for ms in (5, 8, 12, 16, 20, 25, 30, 40, 50, 60, 80) for s in range(n)]
    if "zen" in parts:
        todo += [("zen", "goes", p, s, ahead, FPS, True, 10) for p in who for s in range(max(1, n // 4))]
    if "check" in parts:
        todo += [("check", "check", p, s, zen, ahead) for p in who for s in range(8) for zen in (False, True)]
    if "frames" in parts:
        todo += [(f"frames {f}", "goes", p, s, ahead, f, False, GOES, 0.06) for f in (30, 45, 60) for p in who for s in range(max(1, n // 2))]
    out: dict = {"ahead": ahead, "parts": parts}
    with ProcessPoolExecutor(args.jobs) as pool:
        for what, some in pool.map(job, todo, chunksize=4):
            name, *f = what.split()
            out.setdefault(name, []).extend([dict(r, fps=int(f[0])) for r in some] if f else some)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=200, help="players of each kind (fewer for some parts)")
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

"""Measure Word Rescue: how hard each word is, how long a run lasts and what ends it, and how soon words come back.

    python tools/word_rescue_playtest.py                                  # every part, on every core
    python tools/word_rescue_playtest.py --only runs --out report.md      # the parts are listed under --help

The runs are played on the real game logic, without a window, by three made-up players.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import random
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

DT = 1 / 20
PARTS = ("words", "runs", "hints", "repeats", "dailies")
AZ = "abcdefghijklmnopqrstuvwxyz"

# ``mid``: how much of a word has to show before it comes to mind, half the time. ``rare``: how much more a less known word
# takes. ``knows``: the share of the less known words the player knows at all. ``sense``: how far a guess goes by the
# letters beside it instead of by common letters alone. ``blur``: how often a second-best letter is taken for the best.
# ``think``: seconds a guess. ``brink``: with this many balloons left and no idea, the player asks for a hint; ``asks``: how often.
PLAYERS = {
    "expert": dict(mid=0.38, rare=0.10, knows=0.97, sense=1.0, blur=0.15, think=1.2, brink=3, asks=1.0),
    "average": dict(mid=0.52, rare=0.15, knows=0.80, sense=0.7, blur=0.35, think=2.2, brink=2, asks=0.7),
    "novice": dict(mid=0.68, rare=0.20, knows=0.50, sense=0.35, blur=0.60, think=3.5, brink=1, asks=0.4),
}


# ---------------------------------------------------------------- what the players know
@cache
def lexicon() -> dict:
    """Every word of the game as arrays, and how letters go together in them."""
    from arcadium.games.word_rescue import words as W

    pairs = W.pool("Mixed")
    n = len(pairs)
    grid = np.full((n, W.MAX_LEN), -1, np.int8)
    has = np.zeros((n, 26), bool)
    after = np.ones((27, 26))                         # how often a letter follows another; 26 is the start of a word
    before = np.ones((27, 26))                        # how often it comes before another; 26 is the end
    for i, (w, _cat) in enumerate(pairs):
        ids = [AZ.index(c) for c in w]
        grid[i, :len(ids)] = ids
        has[i, ids] = True
        for a, b in zip([26, *ids], ids, strict=False):
            after[a, b] += 1
        for a, b in zip(ids, [*ids[1:], 26], strict=True):
            before[b, a] += 1
    common = has.sum(0) + 1.0
    return dict(index={w: i for i, (w, _c) in enumerate(pairs)}, words=[w for w, _c in pairs], subject=np.array([c for _w, c in pairs]),
                grid=grid, has=has, size=np.array([len(w) for w, _c in pairs]), rare=np.array([w in W.LESS_KNOWN for w, _c in pairs]),
                after=after / after.sum(1, keepdims=True), before=before / before.sum(1, keepdims=True), common=common / common.sum())


class Player:
    """Guesses the way people do: a word that comes to mind, else what the letters around suggest, else common letters."""

    def __init__(self, name: str, seed):
        self.name, self.kind = name, PLAYERS[name]
        self.rng = np.random.default_rng(abs(hash(seed)) if not isinstance(seed, int) else seed)
        lex = lexicon()
        self.known = ~lex["rare"] | (self.rng.random(len(lex["words"])) < self.kind["knows"])
        self.mid = self.kind["mid"] + self.kind["rare"] * lex["rare"]
        self.new_word()

    def new_word(self) -> None:
        self.luck = self.rng.random(len(self.known))        # how readily each word comes today
        self.asked: set = set()

    def ideas(self, shown: list, wrong: set, subject: str) -> np.ndarray:
        """The words that fit and have come to mind: ``shown`` has a letter's number at each place, or -1."""
        lex = lexicon()
        n = len(shown)
        fit = (lex["size"] == n) & (lex["subject"] == subject) & self.known
        found = {c for c in shown if c >= 0}
        for i, c in enumerate(shown):
            fit &= lex["grid"][:, i] == c if c >= 0 else ~np.isin(lex["grid"][:, i], list(found))
        if wrong:
            fit &= ~lex["has"][:, list(wrong)].any(1)
        share = sum(c >= 0 for c in shown) / n
        ready = 1 / (1 + np.exp(-(share - self.mid) / 0.08))
        return np.flatnonzero(fit & (self.luck < ready))

    def letter(self, shown: list, wrong: set, subject: str) -> tuple[int, bool]:
        """The next letter to try, and whether a word was in mind."""
        lex = lexicon()
        tried = np.zeros(26, bool)
        tried[[c for c in shown if c >= 0] + list(wrong)] = True
        score = np.zeros(26)
        ends = [26, *shown], [*shown[1:], 26]
        miss = np.ones(26)
        for i, c in enumerate(shown):
            if c >= 0:
                continue
            p = lex["common"].copy()
            for near, table in ((ends[0][i], lex["after"]), (ends[1][i], lex["before"])):
                if near >= 0:
                    p = p * table[near] / lex["common"]
            p[tried] = 0
            miss *= 1 - p / p.sum()
        score = (1 - self.kind["sense"]) * lex["common"] / lex["common"].max() + self.kind["sense"] * (1 - miss) / (1 - miss).max()
        score = np.log(score + 1e-6) + self.kind["blur"] * self.rng.gumbel(size=26)
        mind = self.ideas(shown, wrong, subject)
        if len(mind):
            score = lex["has"][mind].mean(0) * 100 + score
        score[tried] = -np.inf
        return int(score.argmax()), bool(len(mind))

    def wants_hint(self, left: int, idea: bool) -> bool:
        """No idea and few balloons left: some ask, some press on."""
        if idea or left > self.kind["brink"] or left in self.asked:
            return False
        self.asked.add(left)
        return self.rng.random() < self.kind["asks"]

    def pause(self, idea: bool, first: bool) -> float:
        """How long the next guess takes, in seconds: longer over a fresh word, and without an idea."""
        return self.kind["think"] * (0.7 + 0.6 * self.rng.random()) * (1.5 if first else 1.0) * (0.6 if idea else 1.0)


def solo(player: Player, word: str, subject: str, balloons: int) -> tuple[bool, int]:
    """One word without the game or its hints: whether it was saved, and how many wrong letters it took."""
    goal = [AZ.index(c) for c in word]
    shown, wrong = [-1] * len(goal), set()
    player.new_word()
    while -1 in shown and len(wrong) < balloons:
        c, _idea = player.letter(shown, wrong, subject)
        if c in goal:
            shown = [g if g == c or s >= 0 else -1 for g, s in zip(goal, shown, strict=True)]
        else:
            wrong.add(c)
    return -1 not in shown, len(wrong)


# ---------------------------------------------------------------- the measurements
def words_job(job) -> dict:
    """Wrong letters each word took, over many tries by fresh players."""
    name, lot, tries = job
    lex = lexicon()
    out = {}
    for i in lot:
        got = []
        for k in range(tries):
            got.append(solo(Player(name, 1000 * i + k), lex["words"][i], str(lex["subject"][i]), 26)[1])
        out[lex["words"][i]] = got
    return dict(player=name, missed=out)


def new_app():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    app = App(headless=True, audio=False, engine=False, storage=Storage(memory=True))
    app.storage.game("word_rescue")["seen_help"] = True
    return app


def play(app, name: str, mode: str, seed: int, minutes: float, daily=None, most: int = 10 ** 6, hints: str = "") -> dict:
    """A run on the real game, as far as it goes: every word met, how it went and how long it took."""
    from arcadium.games.base import by_id

    if daily is None:
        random.seed(seed)
        state = random.getstate()
    data = app.storage.game_data("word_rescue")
    before = list(data.get("met", []))
    app.launch(by_id("word_rescue"), mode, daily=daily, replace=app.current_game is not None)
    g = app.current_game
    if daily is None:                                    # begun again, so that a run's words come from its seed
        data["met"] = before
        random.setstate(state)
        g.__init__(app, g.info, mode)
    p = Player(name, seed)
    if hints == "never":
        p.kind = {**p.kind, "asks": 0.0}
    met, t, wait, idle = [], 0.0, None, 0.0
    word = None
    while not g.over and t < minutes * 60 and len(met) <= most:
        if g.word != word:
            word = g.word
            p.new_word()
            met.append(dict(word=word, subject=g.category, solved=g.words_solved, cap=g.cap, lives=g.lives, at=t, won=False, wrong=0, hints=0))
            wait = None
            before = g.score
        if g.state == "play":
            shown = [AZ.index(c.lower()) if c in g.revealed else -1 for c in g.letters]
            wrong = {AZ.index(c.lower()) for c in g.wrong}
            if wait is None:
                c, idea = p.letter(shown, wrong, g.category)
                wait = p.pause(idea, "gain" not in met[-1])
            wait -= DT
            if wait <= 0:
                ask = g.hints_left and (hints == "first" or (hints != "never" and p.wants_hint(g.alive, idea))) and g.can_hint()
                if ask:
                    g.use_hint()
                else:
                    g.guess(AZ[c])
                wait = None
                m = met[-1]
                m.update(won=g.state == "win", wrong=g.wrong_count, hints=g.hints_used, gain=g.score - before, t=t - m["at"],
                         hidden=len(g._unrevealed()))
        else:
            idle += DT
        g.update(DT)
        t += DT
    return dict(player=name, mode=mode, seed=seed, seconds=t, idle=idle, score=g.score, words=g.words_solved, perfect=g.perfect,
                hints=g.hints_total, ended=g.lives == 0, met=met)


def runs_job(job) -> dict:
    name, mode, seed, minutes, hints = job
    return dict(play(new_app(), name, mode, seed, minutes, hints=hints), way=hints)


def repeats_job(job) -> dict:
    """One person playing run after run: which words come back, and how soon."""
    name, mode, seed, runs, minutes = job
    app = new_app()
    met = [[m["word"] for m in play(app, name, mode, 100 * seed + k, minutes)["met"]] for k in range(runs)]
    return dict(player=name, mode=mode, seed=seed, met=met)


def dailies_job(job) -> dict:
    from arcadium.core.progress import DailyChallenge

    name, day, used = job
    when = datetime.date(2026, 3, 1) + datetime.timedelta(days=day)
    app = new_app()
    for k in range(used):                                # someone who has played before
        play(app, "average", "Mixed", 9000 + 10 * day + k, 5)
    r = play(app, name, "Mixed", 77 + day, 10, daily=DailyChallenge(when, "word_rescue", "Mixed", 5000 + day), most=16)
    return dict(player=name, day=day, used=used, met=[(m["solved"], m["word"]) for m in r["met"]])


# ---------------------------------------------------------------- the report
def _median(xs):
    xs = list(xs)
    return statistics.median(xs) if xs else 0.0


def _mean(xs):
    xs = list(xs)
    return statistics.fmean(xs) if xs else 0.0


def _table(head: list, rows: list) -> str:
    return "\n".join(["| " + " | ".join(map(str, r)) + " |" for r in (head, ["---"] * len(head), *rows)]) + "\n"


def _rank(xs) -> np.ndarray:
    return np.argsort(np.argsort(np.asarray(xs, float), kind="stable"), kind="stable").astype(float)


def saved(missed: list, balloons: int) -> float:
    """The share of tries in which ``balloons`` were enough."""
    return _mean(m < balloons for m in missed)


def word_figures(rows: list) -> dict:
    """Wrong letters a word, for each player, and each fifth of the game's own order from easy to hard."""
    from arcadium.games.word_rescue import words as W

    out: dict = {}
    for r in rows:
        out.setdefault(r["player"], {}).update(r["missed"])
    order = [w for w, _c in W.ranked("Mixed")]
    fig = {}
    for name, missed in out.items():
        avg = [_mean(missed[w]) for w in order]
        fifths = [order[i * len(order) // 5:(i + 1) * len(order) // 5] for i in range(5)]
        fig[name] = dict(order=float(np.corrcoef(_rank(avg), np.arange(len(order)))[0, 1]),
                         fifths=[(_mean(_mean(missed[w]) for w in f), [_mean(saved(missed[w], b) for w in f) for b in (6, 5, 4)]) for f in fifths],
                         avg=dict(zip(order, avg, strict=True)))
    return fig


def again(met: list, last: int = 5) -> tuple[float, list]:
    """The share of words met in one of the ``last`` runs before, from the sixth run on; and how many runs later each came."""
    back, gaps, n = 0, [], 0
    seen: dict = {}
    for k, run in enumerate(met):
        for w in run:
            if w in seen:
                gaps.append(k - seen[w])
            if k >= last:
                n += 1
                back += w in seen and 0 < k - seen[w] <= last
        for w in run:
            seen[w] = k
    return back / max(1, n), gaps


def report(res: dict, args) -> str:
    from arcadium.games.word_rescue import words as W

    out = ["# Word Rescue playtest measurements\n",
           "Written by `tools/word_rescue_playtest.py`. The players are made up: see the file for what each one knows.\n"]
    if "words" in res:
        fig = word_figures(res["words"])
        out.append("## How hard the words are\n")
        out.append("Every word, many times over, with fresh players and no hints. Wrong letters a word, and the share saved with six, five "
                   "and four balloons, over the game's own order of difficulty.\n")
        rows = []
        for name, f in fig.items():
            for i, (miss, share) in enumerate(f["fifths"]):
                rows.append([name if not i else "", ("easiest fifth", "second", "middle", "fourth", "hardest fifth")[i], f"{miss:.1f}",
                             *(f"{s:.0%}" for s in share)])
        out.append(_table(["Player", "Words", "Wrong letters", "Saved with 6", "with 5", "with 4"], rows))
        out.append("How well the game's order agrees with what each player found hard (1 is perfectly): "
                   + ", ".join(f"{n} {f['order']:.2f}" for n, f in fig.items()) + ".\n")
        avg = fig.get("average") or next(iter(fig.values()))
        order = [w for w, _c in W.ranked("Mixed")]
        off = _rank([avg["avg"][w] for w in order]) - np.arange(len(order))
        first = [order[i] for i in np.argsort(-off, kind="stable")[:16]]
        last = [order[i] for i in np.argsort(off, kind="stable")[:16]]
        out.append(f"Dealt too early: {', '.join(first)}.\n\nDealt too late: {', '.join(last)}.\n")
    if "runs" in res:
        out.append("## Runs\n")
        by: dict = {}
        for r in res["runs"]:
            by.setdefault((r["player"], r["mode"]), []).append(r)
        rows = []
        for (name, mode), rs in by.items():
            rows.append([name, mode, f"{_median(r['words'] for r in rs):.0f}", f"{min(r['words'] for r in rs)}-{max(r['words'] for r in rs)}",
                         f"{_median(r['seconds'] for r in rs) / 60:.1f}", f"{_median(r['score'] for r in rs):,.0f}",
                         f"{_mean(r['ended'] for r in rs):.0%}", f"{_mean(r['idle'] / r['seconds'] for r in rs):.0%}",
                         f"{sum(r['hints'] for r in rs) / max(1, sum(len(r['met']) for r in rs)):.2f}"])
        out.append(_table(["Player", "Subject", "Words saved", "from-to", "Minutes", "Score", f"Over within {args.minutes:.0f} min",
                           "Time waiting", "Hints a word"], rows))
        out.append("Share of words saved, by how many were saved before it in the run (all subjects):\n")
        steps = ((0, 3), (3, 6), (6, 12), (12, 21), (21, 30), (30, 40), (40, 10 ** 6))
        rows = []
        for name in dict.fromkeys(r["player"] for r in res["runs"]):
            met = [m for r in res["runs"] if r["player"] == name for m in (r["met"] if r["ended"] else r["met"][:-1])]
            row = [name]
            for lo, hi in steps:
                part = [m["won"] for m in met if lo <= m["solved"] < hi]
                row.append(f"{_mean(part):.0%}" if len(part) >= 20 else "-")
            rows.append(row)
        out.append(_table(["Player", *(f"{lo}-{hi - 1}" if hi < 10 ** 6 else f"{lo}+" for lo, hi in steps)], rows))
        lost = Counter(m["word"] for r in res["runs"] for m in r["met"] if not m["won"] and "hidden" in m)
        out.append("Lost most often: " + ", ".join(f"{w} ({n})" for w, n in lost.most_common(20)) + ".\n")
    if "hints" in res:
        out.append("## Hints\n")
        rows = []
        by = {}
        for r in res["hints"]:
            by.setdefault((r["player"], r["way"]), []).append(r)
        for (name, way), rs in by.items():
            rows.append([name, {"": "when stuck", "never": "never", "first": "both at once, every word"}[way], f"{_median(r['words'] for r in rs):.0f}",
                         f"{_median(r['score'] for r in rs):,.0f}", f"{_mean(r['score'] / max(1, r['words']) for r in rs):.0f}",
                         f"{_mean(r['ended'] for r in rs):.0%}"])
        out.append(_table(["Player", "Asks for hints", "Words saved", "Score", "Points a word", f"Over within {args.minutes:.0f} min"], rows))
    if "repeats" in res:
        out.append("## How soon words come back\n")
        by = {}
        for r in res["repeats"]:
            by.setdefault((r["player"], r["mode"]), []).append(again(r["met"]))
        rows = []
        for (name, mode), rs in by.items():
            gaps = [g for _b, gs in rs for g in gs]
            rows.append([name, mode, f"{_mean(b for b, _g in rs):.0%}", f"{_median(gaps):.0f}" if gaps else "none did"])
        out.append(_table(["Player", "Subject", "Met in the last five runs", "Runs until a word returns (median)"], rows))
    if "dailies" in res:
        out.append("## Daily challenges\n")
        days: dict = {}
        for r in res["dailies"]:
            days.setdefault(r["day"], []).append(r)
        same = total = 0
        for rs in days.values():
            first = [dict(reversed(r["met"])) for r in rs]            # the word that came first after so many saved
            for n in set.intersection(*(set(f) for f in first)):
                total += 1
                same += len({f[n] for f in first}) == 1
        out.append(f"Each daily played by {len(next(iter(days.values())))} different players: the same word came after the same number saved "
                   f"in {same} of {total} places.\n")
    return "\n".join(out)


def measure(args) -> dict:
    from arcadium.games.word_rescue import words as W

    only = set(args.only.split(",")) if args.only else set(PARTS)
    who = args.players.split(",")
    todo: dict = {}
    with ProcessPoolExecutor(args.jobs) as pool:
        def share(fn, jobs):
            return [pool.submit(fn, j) for j in jobs]

        if "words" in only:
            n = len(W.pool("Mixed"))
            todo["words"] = share(words_job, [(p, range(i, n, 24), args.tries) for p in who for i in range(24)])
        if "runs" in only:
            todo["runs"] = share(runs_job, [(p, m, s, args.minutes, "") for p in who for m in W.MODES for s in range(args.runs)])
        if "hints" in only:
            todo["hints"] = share(runs_job, [(p, "Mixed", 500 + s, args.minutes, w) for p in who for w in ("", "never", "first") for s in range(args.runs)])
        if "repeats" in only:
            todo["repeats"] = share(repeats_job, [(p, m, s, 16, 8) for p in who for m in W.MODES for s in range(max(1, args.runs // 8))])
        if "dailies" in only:
            todo["dailies"] = share(dailies_job, [(p, d, u) for d in range(args.runs) for p, u in (("expert", 0), ("average", 2), ("novice", 0))])
        return {key: [f.result() for f in fs] for key, fs in todo.items()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=16, help="runs per player and subject")
    ap.add_argument("--tries", type=int, default=20, help="tries at each word per player")
    ap.add_argument("--minutes", type=float, default=30.0, help="the longest run")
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

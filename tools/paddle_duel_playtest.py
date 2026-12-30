"""Measure Paddle Duel: who beats whom and how high, how long matches and rallies are, what wins points, and what the device, the
angle you see the table at, a trick or a slow computer is worth.

    python tools/paddle_duel_playtest.py                                # every part, on every core (some minutes)
    python tools/paddle_duel_playtest.py --only matches --out report.md # the parts are listed under --help

Made-up players play the game itself, without its picture and sound. They look at the ball a few times a second, make out where it
is going to arrive, less exactly the further off it is and the more often it bounces, and what they decide happens only a moment
later. Keys can't be pressed for less than a moment, a hand on a mouse doesn't stop quite where it was meant to, and a ball that is
met by a moving paddle has to be timed. The numbers for how quick and exact they are have been assumed, so what counts is one thing
against another: two opponents, two rules, two computers.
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

PARTS = ("matches", "skill", "serves", "tricks", "devices", "angle", "frames", "two", "evenings")
MODES = ("Vs CPU Easy", "Vs CPU", "Vs CPU Hard")
LONGEST = 900.0                             # seconds until a match is broken off

# ``react``: seconds from seeing to doing. ``every``: seconds between two looks. ``see``: how far off the ball is seen (pixels of a
# 1080p screen, one standard deviation), and ``way`` its direction (radians). ``wall``: how far off its path is after each bounce
# (the game's pixels). ``bend``: how much of a curve is allowed for. ``hand``: how much too far or too short a movement gets, as a part
# of it. ``timing``: how exactly the moment of a hit is met (seconds). ``corner``: how far from the middle of the paddle they mean to
# meet the ball, to send it away from whoever is across (0 to 1), and how often. ``swipe``: how often they mean to curve it. ``home``:
# how often they go back to the middle after a hit. ``slip``: how often a look leads to nothing.
PLAYERS = {
    "expert": dict(react=0.20, every=0.08, see=3.0, way=0.018, wall=5.0, bend=0.8, hand=0.05, timing=0.020, corner=0.72, aims=0.85, swipe=0.35, home=0.95, slip=0.01),
    "average": dict(react=0.27, every=0.14, see=6.0, way=0.045, wall=16.0, bend=0.4, hand=0.10, timing=0.032, corner=0.55, aims=0.5, swipe=0.12, home=0.6, slip=0.04),
    "novice": dict(react=0.36, every=0.22, see=11.0, way=0.09, wall=40.0, bend=0.0, hand=0.18, timing=0.050, corner=0.0, aims=0.0, swipe=0.0, home=0.2, slip=0.10),
}
SHORTEST = 0.05                             # seconds: nobody taps a key more quickly


def skill(k: float) -> dict:
    """Somebody between a novice (0) and an expert (1), or beyond either."""
    a, b = PLAYERS["novice"], PLAYERS["expert"]
    out = {n: max(0.0, a[n] + (b[n] - a[n]) * k) for n in a}
    return out | {"corner": min(0.85, out["corner"]), "bend": min(1.0, out["bend"]), "home": min(1.0, out["home"]), "aims": min(1.0, out["aims"])}


# ---------------------------------------------------------------- what is seen of the court
@cache
def _grid(angle: str):
    """How many pixels of a 1080p screen one pixel of the court is up and down, over the whole court: flat in the classic window, and
    seen from a chair in the engine's."""
    from arcadium.games.paddle_duel.game import FIELD

    if angle == "flat":
        return lambda x, y: 1.5
    from arcadium.games.paddle_duel import art3d

    cam, aspect = art3d.camera(16 / 9), 16 / 9

    def at(x, y):
        a, b = art3d.on_table(x, y)
        return art3d.on_screen(cam, aspect, a, art3d.BALL, b)[1] * 1080.0

    ys = [FIELD.y + FIELD.h * i / 12 for i in range(13)]
    rows = [(at(640.0, y + 4) - at(640.0, y - 4)) / 8 for y in ys]

    def scale(x, y):
        k = min(11.999, max(0.0, (y - FIELD.y) / FIELD.h * 12))
        i = int(k)
        return rows[i] + (rows[i + 1] - rows[i]) * (k - i)
    return scale


def _arrives(b, x_at: float, top: float, bottom: float, spin: bool):
    """Where the ball crosses the line of a paddle, after how many seconds and bounces: as it really will, or as if it flew straight."""
    from arcadium.games.paddle_duel.game import CURVE, SPIN_DECAY

    x, y, vx, vy, w = b.x, b.y, b.vx, b.vy, b.spin if spin else 0.0
    if vx == 0 or (x_at - x) / vx <= 0:
        return y, 0.0, 0
    t, n, h = 0.0, 0, 0.012 if spin and w else 0.0
    speed = math.hypot(vx, vy)
    if not h:
        t = (x_at - x) / vx
        span, u = bottom - top, y + vy * t - top
        n = abs(int(u // span))
        u %= 2 * span
        return top + (u if u <= span else 2 * span - u), t, n
    while (x_at - x) * vx > 0 and t < 4.0:
        turn = w * CURVE * speed * h * (1 if vx > 0 else -1)
        c, s = math.cos(turn), math.sin(turn)
        a, e = vx * c - vy * s, vx * s + vy * c
        if abs(e) < 0.95 * speed:
            vx, vy = a, e
        w *= 1 - SPIN_DECAY * h
        x, y, t = x + vx * h, y + vy * h, t + h
        if (y < top and vy < 0) or (y > bottom and vy > 0):
            y, vy, n = min(max(y, top), bottom), -vy, n + 1
    return y, t, n


# ---------------------------------------------------------------- a player
class Hand:
    """Whoever has hold of one paddle. ``how``: "keys", "stick" or "mouse". ``angle``: "chair" (the engine window) or "flat" (the
    classic one). ``trick``: "" plays like a person, "still" never moves, "middle" only ever meets the ball with the middle of the
    paddle, "ends" always means to use the ends, "swipes" always curves, and "follows" keeps the paddle at the ball's height."""

    def __init__(self, g, side: int, kind: str | float, seed: int, how: str = "keys", angle: str = "chair", trick: str = ""):
        from arcadium.games.paddle_duel import game as pd

        self.__dict__.update(PLAYERS[kind] if isinstance(kind, str) else skill(kind))
        if trick == "middle":
            self.aims = self.swipe = 0.0
        elif trick == "ends":
            self.aims, self.corner, self.swipe = 1.0, 0.85, 0.0
        elif trick == "swipes":
            self.swipe = 1.0
        self.pd, self.g, self.side, self.how, self.trick = pd, g, side, how, trick
        self.scale = _grid(angle)
        self.rnd = random.Random(f"hand {seed} {side}")
        self.t = self.look_t = 0.0
        self.plans: deque = deque()                 # (when, where the paddle ought to go, and what for)
        self.axis, self.until = 0.0, 0.0            # a key that is held down, and until when
        self.goal: float | None = None              # where a stick or a hand on a mouse is on its way to
        self.at = float(pd.FIELD.centery)           # and where that hand is
        self.shot = -1                              # the ball that is coming, counted by the rally,
        self.want = (0.0, 0)                        # what is to be done with it: (how far from the middle of the paddle, which way to swipe)
        self.bias = (0.0, 0.0, 0.0)                 # and how it is misjudged: (its place, its way, its bounces)
        self.homed = False
        self.margin = 1.8 * (self.see / 0.86 + self.way * 260)       # pixels by which they know they can be off

    def _new_shot(self) -> None:
        r, g, pd = self.rnd, self.g, self.pd
        self.shot = g.rally
        self.bias = r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 1)
        self.homed = r.random() < self.home
        far = g.paddle_y[1 - self.side] - pd.FIELD.centery
        away = -math.copysign(1.0, far) if abs(far) > 30 else r.choice((-1.0, 1.0))      # (where the other one is not)
        off = self.corner * away * r.uniform(0.7, 1.1) if r.random() < self.aims else r.uniform(-0.25, 0.25)
        most = max(0.2, 1 - self.margin / (g.ph / 2 + pd.BALL_R)) if self.trick != "ends" else 0.9      # (as far as they trust themselves)
        self.want = max(-most, min(most, off)), (r.choice((-1, 1)) if r.random() < self.swipe else 0)

    def _think(self):
        """Where the paddle ought to be, and when, as far as can be seen at this moment. None: it may stay where it is."""
        g, pd, r = self.g, self.pd, self.rnd
        b, x = g.ball, g.paddle_x(self.side)
        mine = g.state == "play" and (b.vx < 0) == (self.side == 0)
        if self.trick == "follows":
            return b.y if g.state == "play" else float(pd.FIELD.centery), 9.0, 0
        if not mine:
            self.shot = -1
            if g.state == "play" and not self.homed:
                return None
            return float(pd.FIELD.centery), 9.0, 0
        if self.shot != g.rally:
            self._new_shot()
        top, bottom = pd.FIELD.y + pd.BALL_R, pd.FIELD.bottom - pd.BALL_R
        face = x + (1 if self.side == 0 else -1) * (pd.PADDLE_W / 2 + pd.BALL_R)
        straight, t, n = _arrives(b, face, top, bottom, False)
        if t <= 0.0:
            return None
        y = straight
        if b.spin and self.bend:
            y += (_arrives(b, face, top, bottom, True)[0] - straight) * self.bend
        a, w, c = self.bias
        way = abs(face - b.x)
        blur = self.see / self.scale(b.x, b.y)
        turn = self.way * 1.5 / self.scale(b.x, b.y) * way * (1 + (b.vy / b.vx) ** 2)       # (a steep ball is harder to follow)
        y += 0.6 * a * blur + r.gauss(0, 0.8 * blur) + (0.8 * w + r.gauss(0, 0.6)) * turn + c * self.wall * min(2, n)
        y = min(bottom + 20, max(top - 20, y))
        half = g.ph / 2 + pd.BALL_R
        return y - self.want[0] * half, t, self.want[1]

    def tick(self, dt: float) -> None:
        self.t += dt
        r = self.rnd
        if self.t >= self.look_t and self.trick != "still":
            self.look_t = self.t + self.every * r.uniform(0.7, 1.3)
            if r.random() >= self.slip:
                plan = self._think()
                if plan is not None:
                    late = self.react * r.uniform(0.85, 1.2)
                    self.plans.append((self.t + late, plan[0], plan[1] - late, plan[2]))
        while self.plans and self.plans[0][0] <= self.t:
            _when, y, left, swipe = self.plans.popleft()
            self._begin(y, left, swipe)

    def _begin(self, y: float, left: float, swipe: int) -> None:
        """A movement begins. ``left``: seconds until the ball is there."""
        g, pd, r = self.g, self.pd, self.rnd
        lo, hi = g._limits()
        y = min(hi, max(lo, y))
        v = g.paddle_vy[self.side]
        now = g.paddle_y[self.side] + v * abs(v) / (2 * pd.PADDLE_ACCEL)              # (whoever has played for a while knows how far it glides on)
        if swipe and left < 2.0:                    # the paddle waits beside the place, and goes through it as the ball arrives
            run = 0.13
            start = y - swipe * pd.PLAYER_SPEED * (run - 0.045)
            if lo <= start <= hi:
                if left > run + 0.03:
                    y = start
                    self.go = self.t + left - run + r.gauss(0, self.timing), swipe
                elif self.go is not None:
                    return
            else:
                self.go = None
        else:
            self.go = None
        way = y - now
        if self.how == "keys":
            if abs(way) < 11:
                self.until = min(self.until, self.t)
                return
            long = math.sqrt(abs(way) / pd.PADDLE_ACCEL) if abs(way) < pd.PLAYER_SPEED ** 2 / pd.PADDLE_ACCEL else abs(way) / pd.PLAYER_SPEED
            self.axis, self.until = math.copysign(1.0, way), self.t + max(SHORTEST, long * (1 + r.gauss(0, self.hand)) + r.gauss(0, 0.008))
        else:
            self.goal = y + way * r.gauss(0, self.hand * 0.7) + r.gauss(0, 3.0)

    go: tuple | None = None

    def move(self, dt: float):
        """What the device says in this frame: how far a key or a stick is pressed, or the height a pointer is at."""
        g = self.g
        if self.go is not None and self.t >= self.go[0]:
            way = self.go[1]
            if self.t >= self.go[0] + 0.24:
                self.go = None
            elif self.how == "mouse":
                self.at += way * 1500.0 * dt
                self.goal = None
                return self.at
            else:
                self.until = 0.0
                self.goal = None
                return float(way)
        if self.how == "keys":
            return self.axis if self.t < self.until else 0.0
        if self.goal is None:
            return self.at if self.how == "mouse" else 0.0
        if self.how == "stick":
            way = self.goal - g.paddle_y[self.side]
            return 0.0 if abs(way) < 12 else max(-1.0, min(1.0, way / 85.0))
        way = self.goal - self.at
        self.at += max(-2600.0 * dt, min(2600.0 * dt, way * min(1.0, 16.0 * dt)))
        return self.at


# ---------------------------------------------------------------- one match
_APP: list = []


def _app():
    if not _APP:
        from arcadium.app import App
        from arcadium.core.storage import Storage
        from arcadium.games.base import by_id

        app, info = App(headless=True, audio=False, storage=Storage(memory=True)), by_id("paddle_duel")
        app.storage.game("paddle_duel")["seen_help"] = True
        app.launch(info, "Vs CPU")
        _APP.extend((app, info, type(app.current_game)))
    return _APP


def _forget(app) -> None:
    """Somebody new sits down: no best result, and no match behind them."""
    app.storage.game_data("paddle_duel").clear()
    saved = app.storage.game("paddle_duel")
    for k in [k for k in saved if k.startswith("best")]:
        del saved[k]


def play(job: tuple) -> dict:
    """One match, or with ``long`` that many in a row at the same table. ``job``: (mode, who, seed, how it is played); ``who`` is one
    player or, for two people, a pair."""
    mode, who, seed, kw = job
    kw = dict(kw)
    from arcadium.games.paddle_duel import game as pd

    app, info, Game = _app()
    many = kw.pop("long", 1)
    if many > 1:
        _forget(app)
        return dict(row=[play((mode, who, seed * 1000 + i, tuple(kw.items()) + (("kept", True),))) for i in range(many)])
    fps, pads = kw.pop("fps", 60.0), kw.pop("pads", ("keys", "keys"))
    random.seed(f"game {seed}")
    if not kw.pop("kept", False):
        _forget(app)
    g = app.stack[-1] = Game(app, info, mode)
    g.dice.seed(seed)
    if g.cpu:
        g.cpu.dice = random.Random(seed + 7)
    g.serve_dir = g.dice.choice((-1, 1))
    got: dict = {}
    g.unlock = lambda what: got.setdefault(what, round(g.play_time, 1))
    g._sounds = lambda _dt: None
    g._pointer_targets = lambda: False
    if g.two_players:
        hands = [Hand(g, s, who[s], seed, how=pads[s], **kw) for s in (0, 1)]
    else:
        hands = [Hand(g, 0, who, seed, **kw)]
    jitter = random.Random(f"frames {seed}")
    points, took, served, shots, rally = [], 0.0, g.serve_dir, Counter(), 0
    said = [0.0, 0.0]
    g._keyboard_axes = lambda: (said[0], said[1])
    g.state, g.last_count = "serve", 99
    g.serve_len = g.serve_t = pd.SERVE_TIME
    while g.play_time < LONGEST and not g.over:
        dt = 1 / fps * (jitter.uniform(0.92, 1.08) if fps < 60 else 1.0)
        for h in hands:
            h.tick(dt)
            v = h.move(dt)
            if h.how == "mouse":
                g.target_y[h.side], said[h.side] = v, 0.0
            else:
                said[h.side] = v
        was = g.state
        if was == "serve":
            served = g.serve_dir                    # (which way the next one goes is settled as soon as a point is made)
        g.update(dt)
        took += dt * (was == "play")
        if g.rally > rally:                         # (what kind of hit each of the first player's was, as the game itself tells them apart)
            side, off, spin = g.struck
            if side == 0:
                shots["curve" if abs(spin) > pd.SWIPE else "end" if abs(off) > pd.END_FROM else ""] += 1
        rally = g.rally
        if len(g.points) > len(points):
            q = g.points[-1]
            points.append(dict(side=q.side, to=0 if served < 0 else 1, hits=q.hits, how=q.how, off=round(q.off), speed=round(q.speed), t=round(took, 2)))
            took = 0.0
    title, tip = g.ending() if g.over else ("", "")
    return dict(scores=tuple(g.scores), won=g.winner == 0, over=g.over, time=g.play_time, points=points, shots=dict(shots), best=g.best_rally, top=g.top_speed, returns=g.returns,
                curved=g.curved, ended=g.ended, trophies=got, title=title, tip=tip)


# ---------------------------------------------------------------- which matches
SKILLS = (0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5)
TRICKS = {"": "nothing", "middle": "always meets it with the middle", "ends": "always aims with the ends", "swipes": "always curves", "follows": "keeps level with the ball", "still": "never moves"}
RATES = (20.0, 30.0, 60.0, 144.0)
PAIRS = (("novice", "novice"), ("average", "average"), ("expert", "expert"), ("average", "novice"), ("expert", "average"))


def plan(args) -> dict:
    """Every part as {name: [job, ...]}. Jobs that several parts want are played once."""
    n, out = args.runs, {}

    def some(mode, who, many=n, **kw):
        return [(mode, who, s, tuple(sorted(kw.items()))) for s in range(max(4, round(many)))]
    want = args.only.split(",") if args.only else PARTS
    if {"matches", "serves"} & set(want):
        out["matches"] = {(m, p, how): some(m, p, how=how) for m in MODES for p in PLAYERS for how in ("keys", "mouse")}
    if "skill" in want:
        out["skill"] = {(m, k, how): some(m, k, n * 0.7, how=how) for m in MODES for k in SKILLS for how in ("keys", "mouse")}
    if "tricks" in want:
        out["tricks"] = {(m, p, t): some(m, p, n * 0.7, how="mouse", trick=t) for m in MODES for p in ("average", "expert") for t in TRICKS if t != "still" or p == "expert"}
    if "devices" in want:
        out["devices"] = {(p, how): some(m, p, how=how) for p, m in (("novice", MODES[0]), ("average", MODES[1]), ("expert", MODES[2])) for how in ("keys", "stick", "mouse")}
    if "angle" in want:
        out["angle"] = {(p, a): some(m, p, how="mouse", angle=a) for p, m in (("novice", MODES[0]), ("average", MODES[1]), ("expert", MODES[2])) for a in ("flat", "chair")}
    if "frames" in want:
        out["frames"] = {(p, f): some(m, p, how="mouse", fps=f) for p, m in (("novice", MODES[0]), ("average", MODES[1]), ("expert", MODES[2])) for f in RATES}
    if "evenings" in want:
        out["evenings"] = {(m, p): some(m, p, n * 0.3, how=how, long=12) for m, p, how in ((MODES[0], "novice", "keys"), (MODES[1], "novice", "keys"), (MODES[1], "average", "mouse"), (MODES[2], "average", "mouse"), (MODES[2], "expert", "keys"))}
    if "two" in want:
        out["two"] = {(a, b): some("2 Players", (a, b), n * 0.7) for a, b in PAIRS}
    return out


def _key(job) -> str:
    mode, who, seed, kw = job
    usual = dict(how="keys", angle="chair", trick="", fps=60.0)
    return repr((mode, who, seed, sorted((k, v) for k, v in dict(kw).items() if usual.get(k) != v)))


def measure(args) -> dict:
    parts = plan(args)
    jobs = {_key(j): j for names in parts.values() for js in names.values() for j in js}
    keys = sorted(jobs, key=lambda k: jobs[k][0] != "Vs CPU Hard")              # (the long ones first, so that no core waits for the last)
    with ProcessPoolExecutor(args.jobs) as pool:
        done = dict(zip(keys, pool.map(play, [jobs[k] for k in keys], chunksize=3), strict=True))
    return {part: {name: [done[_key(j)] for j in js] for name, js in names.items()} for part, names in parts.items()}


# ---------------------------------------------------------------- the report
def _table(head, rows) -> str:
    return "\n".join(["| " + " | ".join(map(str, r)) + " |" for r in (head, ["---"] * len(head), *rows)]) + "\n"


def _quant(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else 0


def _spread(xs, f="{:.0f}".format) -> str:
    return " / ".join(f(_quant(xs, q)) for q in (0.1, 0.5, 0.9)) if xs else "-"


def _share(xs, f=bool) -> str:
    xs = list(xs)
    return f"{100 * sum(map(bool, map(f, xs))) / len(xs):.0f}%" if xs else "-"


def _score(rs) -> str:
    return "{:.1f} : {:.1f}".format(*(statistics.mean(r["scores"][i] for r in rs) for i in (0, 1)))


def _points(rs) -> list:
    return [p for r in rs for p in r["points"]]


def _behind(r) -> bool:
    """Whether the winner had been three points behind."""
    at, won = [0, 0], 0 if r["won"] else 1
    for p in r["points"]:
        at[p["side"]] += 1
        if at[1 - won] - at[won] >= 3:
            return r["over"]
    return False


def _clock(s) -> str:
    return f"{int(s) // 60}:{int(s) % 60:02d}"


def _best(r) -> int:
    from arcadium.games.paddle_duel import as_score

    return as_score(*r["scores"])


def report(res: dict, args) -> str:
    from arcadium.games.paddle_duel import INFO

    out = ["# Paddle Duel playtest measurements\n", "Written by `tools/paddle_duel_playtest.py`. The players are made up: see the file for how each one sees, thinks and moves.\n",
           "Three numbers in a cell are one in ten / the middle one / nine in ten.\n"]
    want = args.only.split(",") if args.only else PARTS
    if "matches" in want:
        out.append("## Who beats whom\n\n*At match point* is how many of the matches got to six all, and *behind* how often whoever won had been three points behind.\n")
        rows = []
        for (m, p, how), rs in res["matches"].items():
            hits = [q["hits"] for q in _points(rs)]
            rows.append([m, p, how, len(rs), _share(rs, lambda r: r["won"]), _score(rs), _spread([r["time"] for r in rs], _clock), _spread(hits), max(hits), _share(rs, lambda r: min(r["scores"]) == 6),
                         _share(rs, _behind), _share(rs, lambda r: not r["over"])])
        out.append(_table(["Opponent", "Player", "Device", "Matches", "Won", "Points", "Minutes", "Hits in a rally", "Longest", "At match point", "Behind", "No end"], rows))
        out.append("## How points are made\n\n*Tired* is how many of the points came after the sixth hit, when both paddles shrink.\n")
        rows = []
        for (m, p, how), rs in res["matches"].items():
            ps = _points(rs)
            for side, who in ((0, "yours"), (1, "his")):
                mine = [q for q in ps if q["side"] == side]
                if len(mine) >= 20:
                    rows.append([m, p, how, who, len(mine), *(_share(mine, lambda q, h=h: q["how"] == h) for h in ("serve", "curve", "end", "")), _share(mine, lambda q: q["hits"] > 6), _spread([q["hits"] for q in mine]),
                                 _spread([q["off"] for q in mine]), f"{statistics.median(q['speed'] for q in mine) / 10:.0f}"])
        out.append(_table(["Opponent", "Player", "Device", "Points", "How many", "From the serve", "Curved", "Off the end", "Plain", "Tired", "Hits", "Missed by, px", "Ball's speed"], rows))
        out.append("## What a hit is worth\n\nHow often each kind of hit wins the point there and then, and how many of a player's hits are of that kind.\n")
        rows = []
        for (m, p, how), rs in res["matches"].items():
            hits = [sum(r["shots"].get(h, 0) for r in rs) for h in ("", "end", "curve")]
            won = [sum(q["side"] == 0 and q["how"] == h and q["hits"] > 0 for q in _points(rs)) for h in ("", "end", "curve")]
            rows.append([m, p, how, *(x for h, w in zip(hits, won, strict=True) for x in (f"{100 * w / max(1, h):.0f}%", f"{100 * h / max(1, sum(hits)):.0f}%"))])
        out.append(_table(["Opponent", "Player", "Device", "Plain", "of all", "Off the end", "of all", "Curved", "of all"], rows))
        out.append("## Trophies\n\nHow many of the matches win each.\n")
        out.append(_table(["Opponent", "Player", "Device", *(a.title for a in INFO.achievements)], [
            [m, p, how, *(_share(rs, lambda r, a=a: a.id in r["trophies"]) for a in INFO.achievements)] for (m, p, how), rs in res["matches"].items()]))
    if "skill" in res:
        out.append("## From a novice (0) to an expert (1), and beyond\n\nHow many matches are won, and how long the middle one takes.\n")
        rows = []
        for how in ("keys", "mouse"):
            for k in SKILLS:
                row = [how, k]
                for m in MODES:
                    rs = res["skill"][m, k, how]
                    row += [_share(rs, lambda r: r["won"]), _score(rs), _clock(_quant([r["time"] for r in rs], 0.5))]
                rows.append(row)
        out.append(_table(["Device", "Skill", *(x for m in MODES for x in (f"{m}: won", "points", "minutes"))], rows))
    if "serves" in want:
        out.append("## Serves\n\nHow many of the points go to you, by whom the ball was served to. It is always served to whoever lost the last point.\n")
        rows = []
        for (m, p, how), rs in res["matches"].items():
            ps = _points(rs)
            a, b = ([q for q in ps if q["to"] == side] for side in (0, 1))
            rows.append([m, p, how, _share(a, lambda q: q["side"] == 0), _share(b, lambda q: q["side"] == 0), _share(a, lambda q: q["side"] == 1 and q["hits"] == 0), _share(b, lambda q: q["side"] == 0 and q["hits"] == 0)])
        out.append(_table(["Opponent", "Player", "Device", "Served to you", "Served to him", "Lost without a touch", "He lost without a touch"], rows))
    if "tricks" in res:
        out.append("## Tricks\n\nThe same players, with the mouse, if they always do the same thing.\n")
        out.append(_table(["Player", "What they do", *(x for m in MODES for x in (f"{m}: won", "points"))], [
            [p, words, *(x for m in MODES for x in (_share(res["tricks"][m, p, t], lambda r: r["won"]), _score(res["tricks"][m, p, t])))]
            for p in ("average", "expert") for t, words in TRICKS.items() if (MODES[0], p, t) in res["tricks"]]))
    for part, title, col, words in (("devices", "Devices", "Device", "Each player against the opponent who suits them."), ("angle", "The angle", "Seen", "*Flat* is the classic window, where the court is seen from straight above. *Chair* is the engine's, where it is lower and "
                                     "its far side further away. The players see just as sharply in both, and the table takes up less of the screen in the second."),
                                    ("frames", "Slower and faster computers", "Pictures a second", "The same players on a machine that draws so many pictures a second (below 60, give or take 8%).")):
        if part in res:
            out.append(f"## {title}\n\n{words}\n")
            out.append(_table(["Player", col, "Matches", "Won", "Points", "Minutes", "Hits in a rally", "Of your hits: curved", "off the end"], [
                [p, f"{x:.0f}" if isinstance(x, float) else x, len(rs), _share(rs, lambda r: r["won"]), _score(rs), _spread([r["time"] for r in rs], _clock), _spread([q["hits"] for q in _points(rs)]),
                 f"{100 * sum(r['curved'] for r in rs) / max(1, sum(r['returns'] for r in rs)):.0f}%", f"{100 * sum(r['ended'] for r in rs) / max(1, sum(r['returns'] for r in rs)):.0f}%"] for (p, x), rs in res[part].items()]))
    if "two" in res:
        out.append("## Two players\n\nBoth with keys. The first of a pair sits at the left.\n")
        out.append(_table(["Pair", "Matches", "The first one wins", "Points", "Minutes", "Hits in a rally", "Longest", "More than 20 hits", "Six all"], [
            [f"{a}, {b}", len(rs), _share(rs, lambda r: r["won"]), _score(rs), _spread([r["time"] for r in rs], _clock), _spread([q["hits"] for q in _points(rs)]), max(q["hits"] for q in _points(rs)),
             _share(_points(rs), lambda q: q["hits"] > 20), _share(rs, lambda r: min(r["scores"]) == 6)] for (a, b), rs in res["two"].items()]))
    if "evenings" in res:
        out.append("## An evening at the same table\n\nTwelve matches in a row. *New bests* is how often the best result changes after the first match, and *the same words* how often the tip at the end is the one from the match before.\n")
        rows = []
        for (m, p), es in res["evenings"].items():
            es = [e["row"] for e in es]
            first = [next((i + 1 for i, r in enumerate(e) if r["won"]), 99) for e in es]
            bests = [sum(_best(r) > max(map(_best, e[:i])) for i, r in enumerate(e) if i) for e in es]
            tips = [["".join("N" if c.isdigit() else c for c in r["tip"].split(". ")[-1]) for r in e] for e in es]
            a = _quant(first, 0.5)
            rows.append([m, p, len(es), a if a < 99 else "none", _share(first, lambda n: n < 99), f"{statistics.mean(sum(r['won'] for r in e) for e in es):.1f}", f"{statistics.mean(bests):.1f}",
                         f"{statistics.mean(len(set(t)) for t in tips):.1f}", _share([a == b for t in tips for a, b in zip(t, t[1:], strict=False)])])
        out.append(_table(["Opponent", "Player", "Evenings", "First win in match", "Win at least one", "Won", "New bests", "Different tips", "The same words"], rows))
        out.append("## What is said at the end\n\nAfter how many of the matches of these evenings.\n")
        for m in MODES:
            rs = [r for (n, _p), es in res["evenings"].items() if n == m for e in es for r in e["row"]]
            told = Counter(t for r in rs for t in (r["title"], "".join("N" if c.isdigit() else c for c in r["tip"])))
            out.append(_table([m, "Matches"], [[t, f"{100 * k / len(rs):.0f}%"] for t, k in told.most_common() if t]))
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=100, help="matches of each player against each opponent (fewer for some parts)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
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

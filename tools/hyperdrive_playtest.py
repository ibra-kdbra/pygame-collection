"""Measure Hyperdrive with bot pilots: how far each kind of player gets, what ends their runs, and how fair it is.

    python tools/hyperdrive_playtest.py                       # 8 runs per pilot, both modes
    python tools/hyperdrive_playtest.py --runs 20 --out report.md

Three pilots fly the real game logic (no window, no drawing). Each sees a hazard only once it has been in sight
for its reaction time, plans a line through the rows of hazards ahead and steers like a keyboard player
(left, right or nothing):

- **expert**: reacts in 0.15 s, plans 100 m ahead, leads moving gates exactly, aims within about 8 cm, passes
  15 cm from blocks (it scrapes past for near misses) and takes orbs;
- **average**: reacts in 0.3 s, plans 60 m and two rows ahead, leads gates 70 % of the way, aims within about
  25 cm, keeps 35 cm and prefers the middle of a gap;
- **novice**: reacts in 0.5 s, plans 50 m and two rows ahead, steers for where a gate's gap is now, aims
  within about 45 cm, keeps 60 cm and keeps to the middle.

Every pilot sees a hazard late by its reaction time but keeps its plan up to date every frame, as a player who
knows where the next gap is moves the moment the last wall is behind them.

Rules are the same in the classic and the engine window, so one set of runs covers both. Besides distance,
sectors and near misses, the report says which pattern and which side each crash came from, and how the ship's
model meets the blocks: how many frames the hull was visibly inside a block before a crash, and how deep the
wings went into a block on a near miss.

Fairness is checked exactly, not by a bot: after every crash, ``escapable`` tries every way of steering from
the moment the fatal hazard rose into sight (100 m ahead), with the game's own sideways physics and collision
test. A crash it cannot escape means the game made an impossible situation. For the others it finds the last
moment an escape was still possible, so the report can say how long a player had to react.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

PILOTS = {
    "expert": dict(react=0.15, horizon=100.0, rows=99, noise=0.08, margin=0.15, room=0.3, predict=1.0, orbs=1.0),
    "average": dict(react=0.30, horizon=60.0, rows=2, noise=0.25, margin=0.35, room=1.0, predict=0.7, orbs=0.5),
    "novice": dict(react=0.50, horizon=50.0, rows=2, noise=0.45, margin=0.60, room=1.5, predict=0.0, orbs=0.0),
}
# for the moving gates only: the average pilot, but steering for where a gate's gap is now instead of leading it
PILOTS["reacting"] = dict(PILOTS["average"], predict=0.0)
DEADBAND = 0.05                # it lets go of the key once it would stop this close to its aim (m)


def reach(seconds):
    """How far the ship can move sideways from rest in ``seconds``: the game eases its sideways speed towards
    13 m/s at a rate of 11 a second, so it takes about a tenth of a second to get going."""
    import numpy as np

    t = np.maximum(np.asarray(seconds, float), 0.0)
    return 13.0 * (t - (1.0 - np.exp(-11.0 * t)) / 11.0) * 0.95
MAX_SECONDS = 330.0            # eleven sectors: long enough to see every pattern at full speed
DT = 1 / 60
GRID = 0.1                     # the planner's steps across the lane (m)


class Pilot:
    """Plans a line through the hazards it has seen and steers along it like a keyboard player."""

    def __init__(self, game, hd, react, horizon, rows, noise, margin, room, predict, orbs, rng):
        import numpy as np

        self.np = np
        self.g, self.hd = game, hd
        self.react, self.horizon, self.rows, self.noise = react, horizon, rows, noise
        self.margin, self.room, self.predict, self.orb_weight = margin, room, predict, orbs
        self.rng = rng
        self.xs = np.arange(-hd.LANE, hd.LANE + 1e-6, GRID)
        self.seen: dict = {}            # id(obstacle) -> run time it came into sight
        self.target = 0.0
        self.next_plan = 0.0

    def _x_at(self, o, t: float):
        """Where a hazard's middle and half-width will be ``t`` seconds from now (gates slide)."""
        g, hd = self.g, self.hd
        gate = o.gate
        if not gate or not self.predict:
            return o.x, o.hx
        c = gate["amp"] * math.sin(gate["ph"] + gate["sp"] * (g.run_time + t * self.predict))   # how far it leads
        x1, x2 = (-hd.WALL, c - gate["w"] / 2) if o.side == 0 else (c + gate["w"] / 2, hd.WALL)
        return (x1 + x2) / 2, max(0.05, (x2 - x1) / 2)

    def _rows(self):
        """The hazards it knows about, grouped into rows by distance: [(seconds away, [hazards])]."""
        g, hd = self.g, self.hd
        v = max(g.v, 1.0)
        known = []
        for o in g.obs:
            ahead = o.d - g.dist
            if ahead + o.hz < -hd.SHIP_HZ or ahead > self.horizon:
                continue
            first = self.seen.setdefault((id(o), o.d), g.run_time)
            if g.run_time - first >= self.react:
                known.append(o)
        known.sort(key=lambda o: o.d)
        rows: list = []
        for o in known:
            if rows and o.d - rows[-1][-1].d < 2.5:
                rows[-1].append(o)
            else:
                rows.append([o])
        out = []
        for row in rows[: self.rows]:
            t = max(0.0, (min(o.d - o.hz for o in row) - g.dist - hd.SHIP_HZ) / v)
            out.append((t, row))
        return out

    def _cleared(self, row, t: float) -> float:
        """When the ship is past a row whose front reaches it at ``t`` (it must hold its line until then)."""
        g = self.g
        back = max(o.d + o.hz for o in row) - g.dist + self.hd.SHIP_HZ
        return max(t, back / max(g.v, 1.0))

    def plan(self) -> None:
        """The cheapest line (least steering) through the rows it knows, each row passed where nothing blocks it,
        and each move between rows within what the ship can steer in the time; the target is the first row's
        point on that line."""
        np, g, hd = self.np, self.g, self.hd
        xs = self.xs
        rows = self._rows()
        if not rows:
            self.target = self._orb_x(g.x * 0.7) if self.orb_weight else g.x * 0.7      # drift back towards the middle
            return
        steps, links = [], []
        prev_t = 0.0
        prev_row = None
        for t, row in rows:
            blocked = np.zeros(len(xs), bool)
            for o in row:
                passing = (2 * o.hz + 2 * hd.SHIP_HZ) / max(g.v, 1.0)     # a gate keeps sliding while it passes
                for when in ((t, t + passing / 2, t + passing) if o.gate else (t,)):
                    ox, ohx = self._x_at(o, when)
                    blocked |= np.abs(xs - ox) < ohx + hd.SHIP_HX - 0.08 + self.margin
            # a move beyond what the ship can steer in the time is not ruled out, only very costly, so a tight
            # line still beats giving up
            if not steps:
                move = np.abs(xs - g.x)
                cost = move + 40.0 * np.maximum(0.0, move - reach(t))
                link = np.full(len(xs), -1)
            else:
                diff = np.abs(xs[:, None] - xs[None, :])            # [from, to]
                total = steps[-1][:, None] + diff + 40.0 * np.maximum(0.0, diff - reach(t - self._cleared(prev_row, prev_t)))
                link = total.argmin(axis=0)
                cost = total[link, np.arange(len(xs))]
            if self.room and blocked.any():                     # it likes room around it, up to 1.2 m
                edges = xs[blocked]
                clear = np.abs(xs[:, None] - edges[None, :]).min(axis=1)
                cost = cost + self.room * np.maximum(0.0, 1.2 - clear)
            cost = np.where(blocked, np.inf, cost)
            if not np.isfinite(cost).any():
                if not steps:                                       # nothing reachable is safe: the least bad
                    cost = np.where(blocked, 1e6, 0.0) + np.abs(xs - g.x)
                else:
                    break                                           # plan only as far as it can see a way
            steps.append(cost)
            links.append(link)
            prev_t, prev_row = t, row
        i = int(np.argmin(steps[-1]))
        for r in range(len(steps) - 1, 0, -1):                     # follow the line back to the first row
            i = int(links[r][i])
        target = float(xs[i])
        if self.orb_weight:
            target = self._orb_x(target, limit=rows[0][0])
        self.target = target + self.rng.gauss(0.0, self.noise)

    def _orb_x(self, x: float, limit: float = 99.0) -> float:
        """Lean towards an orb on the way, if one lies before the next row and close to the line."""
        g = self.g
        v = max(g.v, 1.0)
        for ox, d, _spin, taken in g.orbs:
            t = (d - g.dist) / v
            if not taken and 0.1 < t < limit and abs(ox - x) < 2.0 * self.orb_weight:
                return ox
        return x

    def steer(self) -> int:
        g = self.g
        if g.run_time >= self.next_plan:            # its plan is kept up to date; what it knows of is not
            self.plan()
            self.next_plan = g.run_time + DT
        stop = g.x + g.vx / 11.0                                   # where it would come to rest if it let go
        gap = self.target - stop
        return 1 if gap > DEADBAND else -1 if gap < -DEADBAND else 0


def escapable(hd, obs, x, vx, dists, times, speeds, until: float) -> bool:
    """Whether any steering at all (left, right or nothing, changed every two frames) gets the ship from (x, vx)
    past every hazard in ``obs`` up to distance ``until``, with the game's own sideways physics and collision
    test. ``dists``, ``times`` and ``speeds`` are the run's distance, clock and speed for each frame ahead."""
    import numpy as np

    keep = math.exp(-11.0 * DT)
    xs = np.array([x], float)
    vxs = np.array([vx], float)
    gates = [o for o in obs if o.gate]
    for k in range(len(dists)):
        if dists[k] > until:
            return True
        if k % 2 == 0:                                         # a choice every two frames
            n = len(xs)
            xs = np.repeat(xs, 3)
            vxs = np.repeat(vxs, 3)
            choice = np.tile(np.array([-1.0, 0.0, 1.0]), n)
        target = choice * hd.MAXV
        vxs = target + (vxs - target) * keep
        xs = xs + vxs * DT
        over = np.abs(xs) > hd.LANE
        xs = np.clip(xs, -hd.LANE, hd.LANE)
        vxs = np.where(over & (vxs * xs > 0), 0.0, vxs)
        alive = np.ones(len(xs), bool)
        step = speeds[k] * DT
        for o in obs:
            z = o.d - dists[k]
            if not (z - o.hz < hd.SHIP_HZ and z + o.hz + step > -hd.SHIP_HZ):
                continue
            ox, ohx = o.x, o.hx
            if o in gates:
                gate = o.gate
                c = gate["amp"] * math.sin(gate["ph"] + gate["sp"] * times[k])
                x1, x2 = (-hd.WALL, c - gate["w"] / 2) if o.side == 0 else (c + gate["w"] / 2, hd.WALL)
                ox, ohx = (x1 + x2) / 2, max(0.05, (x2 - x1) / 2)
            alive &= np.abs(ox - xs) >= ohx - 0.08 + hd.SHIP_HX
        xs, vxs, choice = xs[alive], vxs[alive], choice[alive]
        if not len(xs):
            return False
        if k % 2 == 1:                                         # merge ships in (nearly) the same state
            key = np.round(xs / 0.02) * 1000 + np.round(vxs / 0.25)
            _, first = np.unique(key, return_index=True)
            xs, vxs = xs[first], vxs[first]
            if len(xs) > 6000:
                pick = np.linspace(0, len(xs) - 1, 6000).astype(int)
                xs, vxs = xs[pick], vxs[pick]
    return True


def _hull(art3d):
    """The ship's hull outline: half-widths along its length (forward is +), from the model itself."""
    rings = art3d.ship_rings()
    fwd = [-r[0][2] for r in rings]
    half = [max(p[0] for p in r) for r in rings]
    order = sorted(range(len(fwd)), key=lambda i: fwd[i])
    return [fwd[i] for i in order], [half[i] for i in order]


def _overlap(o, x, dist, hull, np) -> float:
    """How far into hazard ``o`` the visible hull reaches (m); negative: the gap between them."""
    fwd, half = hull
    z = o.d - dist
    lo, hi = max(z - o.hz, fwd[0]), min(z + o.hz, fwd[-1])
    side = abs(o.x - x) - o.hx
    if lo > hi:
        return -min(abs(lo - fwd[-1]), abs(hi - fwd[0])) - max(side, 0.0)
    f = np.linspace(lo, hi, 12)
    return float(np.interp(f, fwd, half).max() - side)


def _old_gates(g, hd):
    """The gate rule before the playtest: narrowing and quickening with the run's clock from its start, so the
    first gates (two minutes in, in Normal) came at their narrowest and fastest."""
    from arcadium.core.tween import clamp, lerp

    def gate(d, gap_d):
        k = clamp(g.run_time / 120)
        gw = lerp(5.4, 4.6, k)
        g._wall(d, 0.0, gw, 2.2, 2, dict(amp=3.2, sp=lerp(1.7, 2.4, k), ph=random.uniform(0, math.tau), w=gw))
        g.safe_x = 0.0
        return 0.0, 4.0

    g._pat_gate = gate


def fly(app, by_id, hd, art3d, pilot: str, mode: str, seed: int, old_gates: bool = False) -> dict:
    """One run: until the crash, or MAX_SECONDS."""
    import numpy as np

    random.seed(seed)
    g = hd.Hyperdrive(app, by_id("hyperdrive"), mode)        # the game alone: no window, no scene stack
    if old_gates:
        _old_gates(g, hd)
    rng = random.Random(seed * 7919 + 13)
    bot = Pilot(g, hd, rng=rng, **PILOTS[pilot])
    tags: dict = {}                                    # id(hazard) -> its pattern
    passed: Counter = Counter()
    for name in ("scatter", "corridor", "zigzag", "slalom", "gate"):
        orig = getattr(g, "_pat_" + name)

        def tagged(d, gap_d, orig=orig, name=name):
            before = len(g.obs)
            out = orig(d, gap_d)
            for o in g.obs[before:]:
                tags[id(o)] = name
            return out

        setattr(g, "_pat_" + name, tagged)
    gaps: list = []
    orig_near = g._near_miss

    def near(o, side, gap=None):
        gaps.append(gap)
        return orig_near(o, side, gap)

    g._near_miss = near
    hull = _hull(art3d)
    axis = [0]
    g.input.axis = lambda: (axis[0], 0)
    g._begin()
    inside: dict = {}                                  # id(hazard) -> frames the hull was visibly inside it
    done_grps = set()
    crash = None
    history: list = []                                 # (x, vx, distance, clock, speed) before each frame
    while not g.dead and g.run_time < MAX_SECONDS:
        axis[0] = bot.steer()
        prev = {id(o): abs(o.x - g.x) < o.hx - 0.08 + hd.SHIP_HX for o in g.obs}
        history.append((g.x, g.vx, g.dist, g.run_time, g.v))
        g.update(DT)
        for o in g.obs:
            ahead = o.d - g.dist
            if -3 < ahead < 3 and _overlap(o, g.x, g.dist, hull, np) > 0:
                inside[id(o)] = inside.get(id(o), 0) + 1
            if o.done and o.grp not in done_grps:
                done_grps.add(o.grp)
                passed[tags.get(id(o), "?")] += 1
        if g.dead:
            step = g.v * DT
            for o in g.obs:
                z = o.d - g.dist
                front = z - o.hz
                if front < hd.SHIP_HZ and z + o.hz + step > -hd.SHIP_HZ and abs(o.x - g.x) < o.hx - 0.08 + hd.SHIP_HX:
                    head_on = prev.get(id(o), False)
                    seen = inside.get(id(o), 0)
                    # the test sweeps the frame's travel, so judge the contact along it: before and after the step
                    px, _pvx, pdist, _pt, _pv = history[-1]
                    reach_in = max(_overlap(o, g.x, g.dist, hull, np), _overlap(o, px, pdist, hull, np),
                                   _overlap(o, (px + g.x) / 2, (pdist + g.dist) / 2, hull, np))
                    crash = dict(pattern=tags.get(id(o), "?"), kind=o.kind, way="head-on" if head_on else "side",
                                 frames_inside=max(0, seen - 1), gap=reach_in,
                                 speed=g.v, **_escape(hd, g, o, history))
                    break
    return dict(sector=g.sector + 1, km=g.dist / 1000, score=g.score, seconds=g.run_time, near=g.near_total,
                chain=g.best_chain, orbs=g.orbs_got, crash=crash, passed=passed,
                gaps=[x for x in gaps if x is not None], survived=not g.dead)


def _escape(hd, g, culprit, history) -> dict:
    """Could the crash have been avoided from the moment the hazard rose into sight (100 m ahead), and until
    when: ``window`` is the seconds between sighting it and the last moment any steering still escaped."""
    start = 0
    for i, (_x, _vx, dist, _t, _v) in enumerate(history):
        if culprit.d - dist <= 100.0:
            start = i
            break
    frames = history + [(g.x, g.vx, g.dist, g.run_time, g.v)]
    for _ in range(90):                                        # and a little beyond, at the same speed
        x, vx, dist, t, v = frames[-1]
        frames.append((x, vx, dist + v * DT, t + DT, v))
    until = culprit.d + culprit.hz + hd.SHIP_HZ + 0.5
    near = [o for o in g.obs if abs(o.d - culprit.d) < 60.0]

    def from_frame(i: int) -> bool:
        tail = frames[i + 1:]
        return escapable(hd, near, frames[i][0], frames[i][1], [f[2] for f in tail], [f[3] for f in tail],
                         [f[4] for f in tail], until)

    if not from_frame(start):
        return dict(avoidable=False, window=0.0)
    lo, hi = start, len(history)                               # escapable at lo; find the last such frame
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if from_frame(mid):
            lo = mid
        else:
            hi = mid
    return dict(avoidable=True, window=frames[lo][3] - frames[start][3])


def _median(xs):
    return statistics.median(xs) if xs else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=8, help="runs per pilot and mode")
    p.add_argument("--out", default=None, help="write the report (Markdown) here")
    p.add_argument("--pilots", default="expert,average,novice")
    p.add_argument("--modes", default="Normal,Insane")
    args = p.parse_args(argv)
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.base import by_id
    from arcadium.games.hyperdrive import art3d
    from arcadium.games.hyperdrive import game as hd

    app = App(headless=True, audio=False, storage=Storage(memory=True))
    pilots = args.pilots.split(",")
    modes = args.modes.split(",")
    lines = ["# Hyperdrive playtest report", "",
             f"Made by `python tools/hyperdrive_playtest.py --runs {args.runs}`: bot pilots flying the real game "
             f"logic (see the tool for what each can see and how fast it reacts). {args.runs} runs per row; seeds "
             f"from 1. Runs stop after {MAX_SECONDS:.0f} s. The findings are in "
             "[hyperdrive.md](hyperdrive.md#phase-5-playtest).", ""]
    all_runs: dict = {}
    for mode in modes:
        for pilot in pilots:
            runs = [fly(app, by_id, hd, art3d, pilot, mode, seed) for seed in range(1, args.runs + 1)]
            all_runs[(mode, pilot)] = runs
            crashes = [r["crash"] for r in runs if r["crash"]]
            print(f"{mode:6s} {pilot:8s} sector {_median([r['sector'] for r in runs])} "
                  f"km {_median([r['km'] for r in runs]):.2f} near {_median([r['near'] for r in runs])} "
                  f"survived {sum(r['survived'] for r in runs)}/{len(runs)} "
                  f"crashes {Counter(c['pattern'] for c in crashes).most_common()}", flush=True)
    # ---------------------------------------------------------------- report
    lines += ["## How far they get", "",
              "| Mode | Pilot | Sector reached (median, range) | Distance, km (median) | Score (median) | "
              "Near misses (median) | Best chain (median) | Orbs (median) | Flew the whole time |",
              "|---|---|---|---|---|---|---|---|---|"]
    for (mode, pilot), runs in all_runs.items():
        secs = [r["sector"] for r in runs]
        lines.append(f"| {mode} | {pilot} | {_median(secs):g} ({min(secs)}–{max(secs)}) | "
                     f"{_median([r['km'] for r in runs]):.1f} | {_median([r['score'] for r in runs]):,.0f} | "
                     f"{_median([r['near'] for r in runs]):g} | {_median([r['chain'] for r in runs]):g} | "
                     f"{_median([r['orbs'] for r in runs]):g} | {sum(r['survived'] for r in runs)} of {len(runs)} |")
    lines += ["", "## What ends the runs", "",
              "Crashes by the pattern the hazard belonged to, and per hundred of that pattern flown through.", "",
              "| Mode | Pilot | Crashes by pattern | Per 100 flown through | Head-on / side |", "|---|---|---|---|---|"]
    for (mode, pilot), runs in all_runs.items():
        crashes = [r["crash"] for r in runs if r["crash"]]
        flown: Counter = Counter()
        for r in runs:
            flown.update(r["passed"])
        by = Counter(c["pattern"] for c in crashes)
        for c in crashes:
            flown[c["pattern"]] += 1
        rate = ", ".join(f"{k} {100 * by[k] / max(flown[k], 1):.1f}" for k, _ in by.most_common())
        ways = Counter(c["way"] for c in crashes)
        lines.append(f"| {mode} | {pilot} | {', '.join(f'{k} {n}' for k, n in by.most_common()) or '–'} | "
                     f"{rate or '–'} | {ways['head-on']} / {ways['side']} |")
    lines += ["", "## Fairness", "",
              "For every crash, every way of steering was tried from the moment the fatal hazard rose into sight. "
              "Unavoidable: no way out existed (the game's fault). Time to react: how long after sighting it the "
              "last escape still existed (the pilot's margin for error).", "",
              "| Mode | Pilot | Crashes | Unavoidable | Time to react, s (median, shortest) | Shortest by pattern |",
              "|---|---|---|---|---|---|"]
    for (mode, pilot), runs in all_runs.items():
        crashes = [r["crash"] for r in runs if r["crash"]]
        windows = [c["window"] for c in crashes if c["avoidable"]]
        shortest: dict = {}
        for c in crashes:
            if c["avoidable"]:
                shortest[c["pattern"]] = min(shortest.get(c["pattern"], 99.0), c["window"])
        per = ", ".join(f"{k} {v:.2f}" for k, v in sorted(shortest.items(), key=lambda kv: kv[1]))
        lines.append(f"| {mode} | {pilot} | {len(crashes)} | {sum(not c['avoidable'] for c in crashes)} | "
                     f"{_median(windows):.2f} ({min(windows, default=0):.2f}) | {per or '–'} |")
    lines += ["", "## How the ship meets the blocks", "",
              "At a crash: how many frames the hull's outline was already inside the block before the crash "
              "registered (a slim nose runs past the hit box), and how often the crash came before the hull "
              "visibly touched. On a near miss: how far past the block's face the wing tips reached (they "
              "reach 1.44 m from the centre).", "",
              "| Mode | Pilot | Crashes | Frames inside before the crash (median, most) | Crashes before visible "
              "contact (widest gap) | Near misses | Wing tip inside the block (median, most) |",
              "|---|---|---|---|---|---|---|"]
    wing = art3d.WING_REACH - 0.01
    for (mode, pilot), runs in all_runs.items():
        crashes = [r["crash"] for r in runs if r["crash"]]
        frames = [c["frames_inside"] for c in crashes]
        early = [-c["gap"] for c in crashes if c["gap"] <= 0]
        gaps = [x for r in runs for x in r["gaps"]]
        depth = [wing - (hd.SHIP_HX + x) for x in gaps]
        lines.append(f"| {mode} | {pilot} | {len(crashes)} | {_median(frames):g} ({max(frames, default=0)}) | "
                     f"{len(early)} ({max(early, default=0):.2f} m) | {len(gaps)} | {_median(depth):.2f} m "
                     f"({max(depth, default=0):.2f} m) |")
    # ---------------------------------------------------------------- the gate rule, before and after
    lines += ["", "## Moving gates, before and after", "",
              "Normal mode, the rule before the playtest (gates narrowed and quickened with the run's clock, so "
              "the first ones came at their hardest) against the rule now (they start at their easiest when the "
              "first one comes). The average pilot leads a gate 70 % of the way; the reacting pilot is the same "
              "pilot steering for where the gap is now.", "",
              "| Gate rule | Pilot | Sector reached (median) | Distance, km (median) | Runs ended at a gate | "
              "Gate crashes per 100 flown through |", "|---|---|---|---|---|---|"]
    for old in (True, False):
        for pilot in ("average", "reacting"):
            runs = None if old else all_runs.get(("Normal", pilot))
            if runs is None:
                runs = [fly(app, by_id, hd, art3d, pilot, "Normal", seed, old_gates=old)
                        for seed in range(1, args.runs + 1)]
            gate_crashes = sum(1 for r in runs if r["crash"] and r["crash"]["pattern"] == "gate")
            flown = sum(r["passed"]["gate"] for r in runs) + gate_crashes
            lines.append(f"| {'before' if old else 'now'} | {pilot} | {_median([r['sector'] for r in runs]):g} | "
                         f"{_median([r['km'] for r in runs]):.1f} | {gate_crashes} of {len(runs)} | "
                         f"{100 * gate_crashes / max(flown, 1):.1f} |")
    text = "\n".join(lines) + "\n"
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"report: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Measure Spectre Hunter: what can be reached, how far each kind of player gets, and what stops them.

    python tools/spectre_hunter_playtest.py                                  # every part, about seven minutes on four cores
    python tools/spectre_hunter_playtest.py --only bosses --out report.md    # the parts are listed under --help

Everything runs on the real game logic, without a window.
"""

from __future__ import annotations

import argparse
import copy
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

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

DT = 1 / 60
W, H, T = 22, 40, 40                             # the hunter's body, and a tile
SOLID, PLATFORM, HAZARD = 1, 2, 3
PAD = 4                                          # empty rows and solid columns kept round a map
NEVER = 10 ** 6

# how late each player sees things, how far off they judge a place (px) and a moment (s), and how fast they fire
PLAYERS = {
    "machine": dict(react=0.0, blur=0.0, slip=0.0, rate=5.2),
    "expert": dict(react=0.18, blur=5.0, slip=0.015, rate=5.0),
    "average": dict(react=0.28, blur=12.0, slip=0.035, rate=4.0),
    "novice": dict(react=0.42, blur=24.0, slip=0.07, rate=2.8),
}


# ---------------------------------------------------------------- many hunters at once
class Ground:
    """A tile map as arrays: what each cell does, and where the ladders are."""

    def __init__(self, m, crumble: bool = True):
        from arcadium.games.spectre_hunter import levels as L

        kinds = {"solid": SOLID, "platform": PLATFORM, "hazard": HAZARD}
        self.rows, self.cols = m.rows, m.cols
        self.kind = np.zeros((m.rows + 2 * PAD, m.cols + 2 * PAD), np.int8)
        self.kind[PAD:-PAD, :PAD] = self.kind[PAD:-PAD, -PAD:] = SOLID
        self.ladder = np.zeros_like(self.kind, bool)
        self.top = np.zeros_like(self.kind, bool)
        self.loose = np.zeros_like(self.kind, bool)
        for r in range(m.rows):
            for c in range(m.cols):
                v = m.grid[r][c]
                if not v or (v == L.T_CRUMBLE and not crumble):
                    continue
                self.kind[r + PAD, c + PAD] = kinds.get(m.kind(v), 0)
                self.ladder[r + PAD, c + PAD] = v in (L.T_LADDER, L.T_LADDER_TOP)
                self.top[r + PAD, c + PAD] = v == L.T_LADDER_TOP
                self.loose[r + PAD, c + PAD] = v == L.T_CRUMBLE

    def at(self, grid, c, r):
        """What ``grid`` holds at cells counted from the padding's corner, as ``_cell`` gives them."""
        return grid.ravel().take(r * grid.shape[1] + c, mode="clip")


def _cell(v):
    """The cell a coordinate is in, counted from the padding's corner."""
    return np.floor(np.asarray(v) / T).astype(np.int64) + PAD


def _edge(c):
    """Where a cell begins, in pixels."""
    return (c - PAD) * float(T)


class Crowd:
    """Many hunters moving at once by the rules of ``actors.Player`` (without its weapon), one frame at a time."""

    FIELDS = ("x", "y", "vx", "vy", "ground", "coyote", "buf", "jumping", "lad", "free")

    def __init__(self, land: Ground, x, y, vx=0.0, vy=0.0, ground=True, coyote=0.1, buf=0.0, jumping=False, lad=False,
                 free=0.0):
        n = len(x)
        self.land = land
        self.x, self.y = np.array(x, float), np.array(y, float)
        for name, v, kind in (("vx", vx, float), ("vy", vy, float), ("ground", ground, bool), ("coyote", coyote, float),
                              ("buf", buf, float), ("jumping", jumping, bool), ("lad", lad, bool), ("free", free, float)):
            setattr(self, name, np.array(np.broadcast_to(v, n), kind))

    def take(self, keep) -> None:
        for name in self.FIELDS:
            setattr(self, name, getattr(self, name)[keep])

    def ladder_here(self):
        g, col = self.land, _cell(self.x + W / 2)
        return g.at(g.ladder, col, _cell(self.y + 4)) | g.at(g.ladder, col, _cell(self.y + H - 2))

    def _solid_side(self, x, right: bool):
        g = self.land
        c = _cell(x + W - 0.01) if right else _cell(x)
        r0, r1 = _cell(self.y), _cell(self.y + H - 0.01)
        return c, (g.at(g.kind, c, r0) == SOLID) | (g.at(g.kind, c, r1) == SOLID)

    def _move(self, dx, dy, through):
        """``TileMap.move`` for steps shorter than half a tile. Returns (hit a side, hit the ceiling)."""
        g = self.land
        x = self.x + dx
        rc, rs = self._solid_side(x, True)
        lc, ls = self._solid_side(x, False)
        right, left = rs & (dx > 0), ls & (dx < 0)
        self.x = np.where(right, _edge(rc) - W, np.where(left, _edge(lc + 1), x))
        c0, c1 = _cell(self.x), _cell(self.x + W - 0.01)
        prev = self.y + H
        y = self.y + dy
        r = _cell(y + H - 0.01)
        k0, k1 = g.at(g.kind, c0, r), g.at(g.kind, c1, r)
        onto = ~through & (prev <= _edge(r) + 0.5)
        lands = (dy > 0) & ((k0 == SOLID) | (k1 == SOLID) | (((k0 == PLATFORM) | (k1 == PLATFORM)) & onto))
        u = _cell(y)
        bumps = (dy < 0) & ((g.at(g.kind, c0, u) == SOLID) | (g.at(g.kind, c1, u) == SOLID))
        self.y = np.where(lands, _edge(r) - H, np.where(bumps, _edge(u + 1), y))
        self.ground = lands
        return right | left, bumps

    def step(self, mv, up, down, press, hold) -> None:
        from arcadium.games.spectre_hunter import actors as A

        g, was = self.land, self.ground
        # ladders are taken hold of first, unless it jumps past one or has just let go
        here = self.ladder_here()
        self.free = np.maximum(self.free - DT, 0.0)
        may = ~self.lad & (self.free <= 0)
        past = may & (up | down) & here & press & self.ground & (np.abs(mv) > 0.5)
        self.free = np.where(past, 0.25, self.free)
        col = _cell(self.x + W / 2)
        below = g.at(g.top, col, _cell(self.y + H + 2))
        grab = may & ~past & (up | down) & here
        descend = may & ~past & ~grab & down & self.ground & below
        both = grab | descend
        self.x = np.where(both, _edge(col) + (T - W) / 2, self.x)
        self.vx, self.vy = np.where(both, 0.0, self.vx), np.where(both, 0.0, self.vy)
        self.y = np.where(descend, self.y + 6, self.y)
        self.jumping &= ~both
        off = self.lad & press                           # jumps off, and moves from the next frame on
        self.free = np.where(off, 0.25, self.free)
        self.lad = self.lad | both
        climbing = self.lad & ~off
        walking = ~self.lad
        climb = down.astype(float) - up.astype(float)
        # walking and falling
        target = mv * A.RUN
        slow, turn = np.abs(target) < 1, target * self.vx < 0
        acc = np.where(slow, np.where(was, 3600.0, 1100.0), np.where(turn, np.where(was, 4800.0, 2600.0), np.where(was, 3000.0, 2200.0)))
        wvx = self.vx + np.clip(target - self.vx, -acc * DT, acc * DT)
        buf = np.where(walking, np.maximum(np.where(press, 0.13, self.buf) - DT, 0.0), self.buf)
        leap = walking & (buf > 0) & (self.coyote > 0)
        self.coyote = np.where(leap, 0.0, self.coyote)
        self.buf = np.where(leap, 0.0, buf)
        self.jumping = (self.jumping | leap | off)
        wvy = np.where(leap, -A.JUMP_V, self.vy)
        wvy = np.where(self.jumping & ~hold & (wvy < -260), -260.0, wvy)
        wvy = np.minimum(wvy + A.GRAV * DT, 940.0)
        vx = np.where(walking, wvx, np.where(off, mv * A.RUN * 0.9, 0.0))
        vy = np.where(walking, wvy, np.where(off, -A.JUMP_V * 0.78, climb * A.CLIMB))
        still = self.x, self.y
        side, ceiling = self._move(np.where(off, 0.0, vx * DT), np.where(off, 0.0, vy * DT), np.where(walking, down, True))
        self.x, self.y = np.where(off, still[0], self.x), np.where(off, still[1], self.y)
        self.ground = np.where(off, was, self.ground)
        self.lad &= ~off
        self.jumping &= ~(walking & ceiling)
        vy = np.where(walking & ceiling, np.maximum(vy, 0.0), vy)
        vy = np.where(walking & self.ground & (vy > 0), 0.0, vy)
        self.vx, self.vy = np.where(walking & side, 0.0, vx), vy
        # the ends of a ladder
        gone = climbing & ~self.ladder_here()
        r = _cell(self.y + H + 3)
        head = gone & (climb < 0) & g.at(g.top, _cell(self.x + W / 2), r)
        self.y = np.where(head, _edge(r) - H, self.y)
        self.ground |= head
        foot = climbing & ~gone & self.ground & (((climb >= 0) & (np.abs(mv) > 0.2)) | (climb > 0))
        self.lad &= ~(gone | foot)
        self.ground &= ~self.lad
        self.coyote = np.where(self.ground, 0.1, np.maximum(self.coyote - DT, 0.0))
        self.jumping &= ~self.ground

    def spiked(self):
        """Whose body is on spikes, as ``SpectreHunter._hazards``."""
        g = self.land
        left, top = np.trunc(self.x + 2), np.trunc(self.y + 3)
        out = np.zeros(len(self.x), bool)
        for c in (_cell(left), _cell(left + W - 4 - 0.01)):
            for r in (_cell(top), _cell(top + H - 4 - 0.01)):
                on = g.at(g.kind, c, r) == HAZARD
                if on.any():
                    x, y = _edge(c), _edge(r)
                    out |= on & (left < x + 34) & (left + W - 4 > x + 6) & (top < y + 40) & (top + H - 4 > y + 14)
        return out


# ---------------------------------------------------------------- everywhere the hunter can get to
class Script:
    """A move made without looking: which way, when it jumps and for how long, when it changes its mind."""

    __slots__ = ("mv", "press", "hold", "mv2", "turn", "up", "down", "frames", "name")

    def __init__(self, name, mv=0, press=NEVER, hold=0, mv2=None, turn=NEVER, up=(0, 0), down=(0, 0), frames=NEVER):
        self.name, self.mv, self.press, self.hold = name, mv, press, hold
        self.mv2, self.turn = mv if mv2 is None else mv2, turn
        self.up, self.down, self.frames = up, down, frames      # up, down: held from .. to ..; frames: a walk's length

    def at(self, f: int):
        """(move, up, down, jump pressed, jump held) on frame ``f``."""
        return (self.mv if f < self.turn else self.mv2, self.up[0] <= f < self.up[1], self.down[0] <= f < self.down[1],
                f == self.press and self.name != "steer", self.press <= f < self.press + self.hold)


def _scripts() -> list:
    out = [Script("walk", mv, frames=8) for mv in (-1, 1)]
    for mv in (-1, 0, 1):
        for hold in (3, 14, 60):
            out.append(Script("jump", mv, 0, hold))
            for turn in (12, 26):
                for mv2 in {-1, 0, 1} - {mv}:
                    out.append(Script("jump", mv, 0, hold, mv2, turn))
        out.append(Script("drop", mv, down=(0, 10)))
        if mv:                                   # onto a ladder in passing
            out.append(Script("catch", mv, 0, 14, up=(16, NEVER)))
    out.append(Script("climb", up=(0, NEVER)))
    out.append(Script("descend", down=(0, NEVER)))
    for k in (24, 48, 80, 120):
        for mv in (-1, 1):
            out.append(Script("leave ladder", 0, k, 14, mv, k, up=(0, k)))
            out.append(Script("leave ladder", 0, k, 14, mv, k, down=(0, k)))
    return out


SCRIPTS = _scripts()
LADDER = ("climb", "descend", "leave ladder")
STEP = 10.0                                      # a place to stand every quarter of a tile


def play(crowd: Crowd, scripts, limit: int = 420, been=None):
    """Run each hunter's script until it stands again (or its walk ends). Returns arrays: the frame it ended on, how
    (STOOD, FELL, SPIKED or LOST), where, and how fast it was going. ``been`` (a grid of 10 px cells) is marked wherever a middle passes."""
    n = len(crowd.x)
    ids = np.arange(n)
    field = {k: np.array([getattr(s, k) for s in scripts]) for k in ("mv", "press", "hold", "mv2", "turn", "frames")}
    up0, up1, down1 = (np.array([getattr(s, a)[i] for s in scripts]) for a, i in (("up", 0), ("up", 1), ("down", 1)))
    last = np.where(field["frames"] < NEVER, field["frames"], 30 + np.where(field["press"] < NEVER, field["press"], 0))
    end, how = np.full(n, limit), np.full(n, 3)
    ex, ey, ev = np.array(crowd.x), np.array(crowd.y), np.zeros(n)
    left = np.zeros(n, bool)                     # has been off the ground (or is a walk)
    floor = crowd.land.rows * T + 60
    for f in range(limit):
        k = {a: v[ids] for a, v in field.items()}
        crowd.step(np.where(f < k["turn"], k["mv"], k["mv2"]).astype(float), (up0[ids] <= f) & (f < up1[ids]), f < down1[ids], k["press"] == f,
                   (f >= k["press"]) & (f < k["press"] + k["hold"]))
        left[ids] |= ~crowd.ground
        if been is not None:
            been[np.clip((crowd.y + H / 2) / STEP, 0, been.shape[0] - 1).astype(int),
                 np.clip((crowd.x + W / 2) / STEP, 0, been.shape[1] - 1).astype(int)] = True
        spiked, fell = crowd.spiked(), crowd.y > floor
        done = (crowd.ground & left[ids]) | (crowd.ground & (f + 1 >= last[ids]))
        stop = spiked | fell | done
        if stop.any():
            j = ids[stop]
            end[j], ex[j], ey[j], ev[j] = f + 1, crowd.x[stop], crowd.y[stop], crowd.vx[stop]
            how[j] = np.where(spiked[stop], 2, np.where(fell[stop], 1, 0))
            ids = ids[~stop]
            crowd.take(~stop)
            if not len(ids):
                break
    return end, how, ex, ey, ev


STOOD, FELL, SPIKED, LOST = 0, 1, 2, 3


def pace(vx):
    """Standing (1), or running left (0) or right (2)."""
    return np.where(np.asarray(vx) < -150, 0, np.where(np.asarray(vx) > 150, 2, 1))


class Routes:
    """Every place to stand on a map (standing still there, or running left or right), every way between them, and
    the way out from each."""

    def __init__(self, m, goal, crumble: bool = True):
        self.land = land = Ground(m, crumble)
        cols = int(m.cols * T / STEP)
        xs, rs = np.meshgrid(np.arange(cols) * STEP, np.arange(1, m.rows + 1))
        xs, rs = xs.ravel(), rs.ravel()
        c0, c1 = _cell(xs), _cell(xs + W - 0.01)
        under = [land.at(land.kind, c, rs + PAD) for c in (c0, c1)]
        body = [land.at(land.kind, c, rs + PAD - 1) for c in (c0, c1)]
        ok = ((under[0] == SOLID) | (under[0] == PLATFORM) | (under[1] == SOLID) | (under[1] == PLATFORM))
        ok &= (body[0] != SOLID) & (body[1] != SOLID)
        stand = Crowd(land, xs, rs * T - H)
        ok &= ~stand.spiked()
        self.x, self.y = xs[ok], (rs * T - H)[ok].astype(float)
        self.n = len(self.x)
        self.index = np.full((m.rows + 2, cols + 2), -1)
        self.index[rs[ok], (xs[ok] / STEP).astype(int)] = np.arange(self.n)
        self._link()
        self.solve(np.array([goal(x, y) for x, y in zip(self.x, self.y, strict=True)]))

    def find(self, x, y):
        """The place nearest to a body standing at (x, y), or -1."""
        i = np.clip(np.round(np.asarray(x) / STEP).astype(int), 0, self.index.shape[1] - 2)
        r = np.clip(np.round((np.asarray(y) + H) / T).astype(int), 0, self.index.shape[0] - 1)
        out = self.index[r, i]
        for d in (1, -1):
            out = np.where(out < 0, self.index[r, np.clip(i + d, 0, self.index.shape[1] - 1)], out)
        return out

    def _link(self) -> None:
        a, s, v = [], [], []
        here = Crowd(self.land, self.x, self.y).ladder_here()
        middle, feet = _cell(self.x + W / 2), _cell(self.y + H + 2)
        head = here | self.land.at(self.land.top, middle, feet)
        soft = (self.land.at(self.land.kind, _cell(self.x), feet) != SOLID) & (
            self.land.at(self.land.kind, _cell(self.x + W - 0.01), feet) != SOLID)
        for k, sc in enumerate(SCRIPTS):
            ladder = sc.name in LADDER
            who = np.nonzero((here if sc.up[1] else head) if ladder else soft if sc.name == "drop" else np.ones(self.n, bool))[0]
            for d in ((1,) if ladder or sc.name == "drop" else (0, 1, 2)):
                a.append(who)
                s.append(np.full(len(who), k))
                v.append(np.full(len(who), d))
        a, s, v = np.concatenate(a), np.concatenate(s), np.concatenate(v)
        crowd = Crowd(self.land, self.x[a], self.y[a], vx=(v - 1) * 292.0)
        end, how, ex, ey, ev = play(crowd, [SCRIPTS[k] for k in s])
        b = np.where(how == STOOD, self.find(ex, ey), -1)
        self.a, self.s, self.v, self.how, self.b = a, s, v, how, b
        self.to = np.where(b >= 0, b * 3 + pace(ev), -1)
        # how forgiving a move is: how many of the same moves begun a little earlier or later also come down safely
        kinds = s * 3 + v
        move = np.full((3 * len(SCRIPTS), self.n + 1), -1)
        move[kinds, a] = np.arange(len(a))
        bad = np.zeros(len(a))
        for d in (-3, -2, -1, 1, 2, 3):
            q = move[kinds, self.find(self.x[a] + d * STEP, self.y[a])]
            bad += (q >= 0) & np.isin(how[q], (FELL, SPIKED))
        walk = np.array([sc.name == "walk" for sc in SCRIPTS])[s]
        self.risk = np.where(walk, 0.0, bad / 6)
        self.cost = end + np.where(walk, 0.0, 6.0) + 400.0 * self.risk

    def solve(self, goal) -> None:
        """The quickest safe way to a goal from everywhere: ``value`` in frames, and the move to make first, for each
        place and pace (place * 3 + pace)."""
        import heapq

        into: list = [[] for _ in range(3 * self.n)]
        for j in np.nonzero(self.to >= 0)[0].tolist():
            into[self.to[j]].append(j)
        value, best = [math.inf] * (3 * self.n), [-1] * (3 * self.n)
        frm, cost = (self.a * 3 + self.v).tolist(), self.cost.tolist()
        heap = []
        for i in np.nonzero(goal)[0].tolist():
            for d in range(3):
                value[i * 3 + d] = 0.0
                heap.append((0.0, i * 3 + d))
        while heap:
            v, i = heapq.heappop(heap)
            if v > value[i]:
                continue
            for j in into[i]:
                a, w = frm[j], v + cost[j]
                if w < value[a] - 1e-9:
                    value[a], best[a] = w, j
                    heapq.heappush(heap, (w, a))
        self.goal, self.value, self.best = goal, np.array(value), np.array(best)
        # where the next move is a jump, or soon will be: those are judged from the exact place
        self.care = np.zeros(self.n, bool)
        jumps = np.array([sc.name != "walk" for sc in SCRIPTS] + [False])
        at = np.nonzero(jumps[np.append(self.s, -1)[self.best]].reshape(-1, 3).any(axis=1))[0]
        for d in range(-7, 8):
            i = self.find(self.x[at] + d * STEP, self.y[at])
            self.care[i[i >= 0]] = True
        # and where a few steps more would go over an edge, or into spikes
        at = self.a[jumps[self.s] == 0]
        at = at[np.isin(self.how[jumps[self.s] == 0], (FELL, SPIKED))]
        for d in range(-3, 4):
            i = self.find(self.x[at] + d * STEP, self.y[at])
            self.care[i[i >= 0]] = True

    def value_at(self, x, y, vx=0.0):
        i = self.find(x, y)
        return np.where(i >= 0, self.value[i * 3 + pace(vx)], np.inf)

    def reach(self, x, y):
        """Every place and pace that can be had from standing at (x, y), as a mask of (place, pace)."""
        out = [[] for _ in range(3 * self.n)]
        frm = self.a * 3 + self.v
        for j in np.nonzero(self.to >= 0)[0].tolist():
            out[frm[j]].append(int(self.to[j]))
        seen = np.zeros(3 * self.n, bool)
        todo = [int(self.find(x, y)) * 3 + 1]
        seen[todo] = True
        while todo:
            for b in out[todo.pop()]:
                if not seen[b]:
                    seen[b] = True
                    todo.append(b)
        return seen.reshape(-1, 3)

    def been(self, seen):
        """Where the middle of a hunter who can stand at the places ``seen`` can pass, as a grid of 10 px cells."""
        grid = np.zeros((int(self.land.rows * T / STEP), int(self.land.cols * T / STEP)), bool)
        j = np.nonzero(seen[self.a, self.v])[0]
        play(Crowd(self.land, self.x[self.a[j]], self.y[self.a[j]], vx=(self.v[j] - 1) * 292.0), [SCRIPTS[k] for k in self.s[j]], been=grid)
        return grid


def near(grid, x, y, radius: float) -> bool:
    """Whether any marked cell of ``grid`` is within ``radius`` px of (x, y)."""
    r, c = np.nonzero(grid[max(0, int((y - radius) / STEP)):int((y + radius) / STEP) + 1,
                           max(0, int((x - radius) / STEP)):int((x + radius) / STEP) + 1])
    r, c = r + max(0, int((y - radius) / STEP)), c + max(0, int((x - radius) / STEP))
    return bool((((c + 0.5) * STEP - x) ** 2 + ((r + 0.5) * STEP - y) ** 2 < radius ** 2).any())


def at_exit(m):
    e = m.find("exit")[0]
    x, y = e["c"] * T + T / 2, (e["r"] + 1) * T
    return lambda px, py: px + 2 < x + 28 and px + W - 2 > x - 28 and py + 3 < y and py + H - 1 > y - 120


@cache
def stage_routes(i: int) -> Routes:
    from arcadium.games.spectre_hunter import levels as L

    m = L.build_stage(i)
    return Routes(m, at_exit(m))


# ---------------------------------------------------------------- where to go next
class Guide:
    """The way through a stage: how far each place is from the exit (in frames), and the move to make there."""

    def __init__(self, routes: Routes):
        self.routes, self.land = routes, copy.copy(routes.land)
        self.land.kind = self.land.kind.copy()
        self.gone: set = set()

    def refresh(self, g) -> None:
        """Loose floor that has fallen in, or come back, since the last frame."""
        gone = {(r + PAD, c + PAD) for c, r in g.gone}
        for cell in gone ^ self.gone:
            self.land.kind[cell] = 0 if cell in gone else SOLID
            self.land.loose[cell] = True
        self.gone = gone

    def value_at(self, x, y, vx=0.0):
        return self.routes.value_at(x, y, vx)

    def move_at(self, x, y, vx: float):
        r = self.routes
        i = int(r.find(x, y))
        j = int(r.best[i * 3 + int(pace(vx))]) if i >= 0 else -1
        return SCRIPTS[r.s[j]] if j >= 0 else None

    def care_at(self, x, y) -> bool:
        """Whether the next move there should be judged with care."""
        i = int(self.routes.find(x, y))
        return bool(self.gone) or i < 0 or bool(self.routes.care[i])


FLAT = 10                                        # columns of plain ground put round a chunk to work out its ways


@cache
def chunk_map(i: int):
    from arcadium.core.tilemap import TileMap
    from arcadium.games.spectre_hunter import levels as L

    rows = L.CHUNKS[i][0]
    flat = L.sec("\n".join(["." * FLAT] * (len(rows) - L.GROUND_ROWS)))
    art = L._join([flat, rows, flat], 18)
    return L._finish(TileMap.from_ascii(art, L.LEGEND, L.ENTITIES, tile=T, kinds=L.KINDS))


@cache
def chunk_routes(i: int) -> Routes:
    m = chunk_map(i)
    end = (m.cols - FLAT + 1) * T
    return Routes(m, lambda x, y: x >= end)


ROUTES: dict = {}                                # worked out once, before the runs are shared out


def routes_for(key) -> Routes:
    if key not in ROUTES:
        ROUTES[key] = stage_routes(key[1]) if key[0] == "stage" else chunk_routes(key[1])
    return ROUTES[key]


class CourseGuide(Guide):
    """The same for Endless, chunk by chunk."""

    def __init__(self, g):
        from arcadium.games.spectre_hunter import levels as L

        self.chunks: list = []                   # (first column, its routes, frames to its end from the start of the run)
        self.total = 0.0
        self.key, self.gone = None, set()
        place, shift = g._place, g._shift
        known = {id(rows): i for i, (rows, _) in enumerate(L.CHUNKS)}

        def _place(rows, col0):
            self._add(known.get(id(rows)), col0, len(rows[0]))
            place(rows, col0)

        def _shift(cols):
            self.chunks = [(c - cols, w, r, v) for c, w, r, v in self.chunks if c - cols + w > 0]
            shift(cols)

        g._place, g._shift = _place, _shift

    def _add(self, i, col, w) -> None:
        r = routes_for(("chunk", i)) if i is not None else None
        long = w * T / 292 * 60 if r is None else float(r.value_at(FLAT * T, 14 * T - H, 292.0))
        self.total += long
        self.chunks.append((col, w, r, self.total))

    def refresh(self, g) -> None:
        key = (g.gen_col, g.shifted)
        if key != self.key:
            self.key, self.land, self.gone = key, Ground(g.m), {(r + PAD, c + PAD) for c, r in g.gone}
            for cell in self.gone:
                self.land.loose[cell] = True
        super().refresh(g)

    def _split(self, x):
        cols = np.array([c for c, *_ in self.chunks])
        return np.clip(np.searchsorted(cols, np.asarray(x) / T, side="right") - 1, 0, len(cols) - 1)

    def value_at(self, x, y, vx=0.0):
        x, y = np.atleast_1d(np.asarray(x, float)), np.atleast_1d(np.asarray(y, float))
        vx = np.broadcast_to(vx, x.shape)
        k = self._split(x)
        out = np.full(len(x), np.inf)
        for j in np.unique(k).tolist():
            col, w, r, total = self.chunks[j]
            on = k == j
            if r is None:
                out[on] = ((col + w) * T - x[on]) / 292 * 60 - total
            else:
                out[on] = r.value_at(x[on] + (FLAT - col) * T, y[on], vx[on]) - total
        return out

    def move_at(self, x, y, vx: float):
        col, _w, r, _t = self.chunks[int(self._split(x))]
        if r is None:
            return WALK[1]
        self.routes = r
        return super().move_at(x + (FLAT - col) * T, y, vx)

    def care_at(self, x, y) -> bool:
        col, _w, r, _t = self.chunks[int(self._split(x))]
        if r is None:
            return False
        self.routes = r
        return super().care_at(x + (FLAT - col) * T, y)


# ---------------------------------------------------------------- what is coming
def look(g) -> list:
    """What can be seen this frame, as plain values."""
    p, out = g.player, []
    for e in g.enemies:
        if abs(e.cx - g.view_cx) > 680 or e.dead:
            continue
        if e.kind == "boss":
            if e.engaged:
                out.append(("boss", id(e), e.x, e.y, e.vel_x, 0.0, e.state, e.st, (e.side, e.phase, (*e.arena[:2], e.arena[2] if e.state == "vanish" else e.lane), e.deadly, e.vulnerable)))
                out.extend(("strike", id(s), s[0], 0.0, 0.0, 0.0, "", s[1], e.arena[2]) for s in e.strikes)
        elif e.kind == "shade":
            out.append(("shade", id(e), e.cx, e.cy, e.b.vx, e.b.vy, e.state, e.st, (e.face, e.speed)))
        elif e.kind == "wisp":
            out.append(("wisp", id(e), e.x, e.y, 0.0, 0.0, "", e.t, (e.hx, e.hy, e.rate, e.amp)))
        else:
            out.append((e.kind, id(e), e.x, e.y, e.vx, e.vy, e.state, e.st, getattr(e, "phased", False)))
    for s in g.eshots:
        if abs(s.x - p.cx) < 700:
            out.append((s.kind, id(s), s.x, s.y, s.vx, s.vy, "", 0.0, s.r))
    return out


def ahead(o, t):
    """Where one seen thing will be ``t`` seconds after it was seen: (x, y, half width, half height), as arrays."""
    from arcadium.games.spectre_hunter.actors import Boss

    kind, _i, x, y, vx, vy, state, st, extra = o
    still = np.zeros_like(t)
    if kind == "wisp":
        hx, hy, rate, amp = extra
        return hx + np.sin((st + t) * 0.8) * 78, hy + np.sin((st + t) * rate) * amp, 11, 11
    if kind == "shade":
        face, speed = extra
        run = {"wind": np.clip(t - (0.7 - st), 0, 0.85), "charge": np.clip(t, 0, max(0.0, 0.85 - st))}.get(state)
        if run is None:
            return x + vx * np.minimum(t, 0.6), y + still, 10, 24
        lunge = (run > 0) & (run < 0.85)         # low and stretched out while it charges
        return (x + face * (430 * speed * run + 12 * lunge), y + 5 * lunge, np.where(lunge, 18, 10), np.where(lunge, 19, 24))
    if kind == "bat":
        k = {"dive": 1.0, "rise": 0.5}.get(state, 0.0)
        return x + vx * k * t, y + vy * k * t, 9, 7
    if kind == "poltergeist":
        return x + vx * np.minimum(t, 0.4), y + vy * np.minimum(t, 0.4), 14, 22
    if kind == "object":
        return x + vx * t, y + vy * t + 400 * t * t, 15, 15
    if kind == "orb":
        return x + vx * t, y + vy * t, 13, 13
    if kind == "strike":
        on = (st + t > 0.9) & (st + t < 1.25)
        return np.where(on, x, -1e6), still + extra / 2, 22, extra / 2
    side, phase, (x0, x1, floor), deadly, _v = extra            # the boss: in its dash it flies low, flat out
    speed = 1.0 + 0.25 * phase
    way = 1 if side < 0 else -1
    dash = floor - Boss.LOW + 3 + still
    if state == "reappear":
        run = np.clip(t - (0.9 / speed - st), 0, None)
        return np.clip(x + way * 700 * speed * run, x0 + 50, x1 - 50) + way * 14 + np.where(run > 0, 0, -1e6), dash, 50, 35
    if state == "vanish":
        run = np.clip(t - (0.5 - st + 0.9 / speed), 0, None)
        at = x0 + 90 if side < 0 else x1 - 90
        return np.clip(at + way * 700 * speed * run, x0 + 50, x1 - 50) + way * 14 + np.where(run > 0, 0, -1e6), dash, 50, 35
    if state == "dashing":
        return np.clip(x + vx * t, x0 + 50, x1 - 50) + way * 14, dash, 50, 35
    return x + still + (0 if deadly else -1e6), y + still, 38, 60


WALK = {mv: SCRIPTS[0 if mv < 0 else 1] for mv in (-1, 1)}
DODGES = ([Script("wait", 0, frames=10), Script("walk", -1, frames=10), Script("walk", 1, frames=10),
           Script("walk", -1, frames=26), Script("walk", 1, frames=26)]
          + [s for s in SCRIPTS if s.name == "jump" and s.hold != 14 and s.turn != 26])
# a jump to come: a player picks the moment ahead, and then misses it by a little
LATER = [Script("jump", mv, k, hold) for mv in (-1, 1) for k in (5, 10, 15, 20) for hold in (14, 60)]
STEERS = [Script("steer", mv, 0, hold) for mv in (-1, 0, 1) for hold in (0, 60)]
LOOK = 50                                        # frames looked ahead


class Hunter:
    """A player: follows the quickest safe way, shoots what is in front, and gets out of the way of what it saw."""

    def __init__(self, g, guide, react: float, blur: float, slip: float, rate: float, rng):
        self.g, self.guide, self.rng = g, guide, rng
        self.react, self.blur, self.slip, self.rate = react, blur, slip, rate
        self.seen: deque = deque(maxlen=int(round(react / DT)) + 1)
        self.script, self.f = None, 0
        self.fire_t = 0.0
        self.think = 0
        self.off: dict = {}                      # how far off it judges each thing
        self.met: dict = {}                      # all it has met, kept so that no two things share an id
        self.held = False
        self.value = 5000.0                      # how far the exit was when it last stood
        self.been: deque = deque(maxlen=12)      # where it has just been, so it does not go to and fro

    # what it does this frame ---------------------------------------------------------------
    def act(self):
        from arcadium.games.spectre_hunter import actors as A

        g, p = self.g, self.g.player
        c = A.Controls()
        g.started = True
        self.guide.refresh(g)
        self.met.update((id(e), e) for e in (*g.enemies, *g.eshots, *(g.boss.strikes if g.boss else ())))
        self.seen.append(look(g))
        if p.dead or p.lock > 0:
            self.script = None
            return c
        seen = self.seen[0] if len(self.seen) == self.seen.maxlen else []
        self.think -= 1
        threats = [o for o in seen if (abs(o[2] - p.cx) < 420 or o[0] in ("boss", "strike"))
                   and not (o[0] == "poltergeist" and o[8])]            # one inside a wall hurts nobody
        ended = self.script is None or (p.b.on_ground and self.f > 2 and self.script.name != "climb"
                                        and self.script.name != "descend" and self.f >= min(self.script.frames, 30))
        if self.script is not None and self.script.name in LADDER and not p.on_ladder and self.f > 3:
            ended = p.b.on_ground
        busy = p.on_ladder or (self.script is not None and self.script.name in LADDER)
        if threats and not busy and (ended or self.think <= 0):
            self.think = 6
            self._start(self._choose(threats, p))
            ended = False
        if ended and p.b.on_ground and not p.on_ladder:
            if not self._fighting():
                here = float(np.ravel(self.guide.value_at(np.array([p.b.x]), np.array([p.b.y]), p.b.vx))[0])
                self.value = here if math.isfinite(here) else self.value
            pick = self.guide.move_at(p.b.x, p.b.y, p.b.vx) if not self._fighting() else None
            if not self._fighting() and (pick is None or pick.name != "walk" or pick.mv * p.b.vx < 0 or self.guide.care_at(p.b.x, p.b.y)):
                pick = self._choose([], p)       # the next jump is judged from exactly here
            self._start(pick)
        elif ended and p.on_ladder and self.script is None:
            self._start(Script("climb", up=(0, NEVER)))
        mv = 0.0
        if self.script is not None:
            mv, c.up, c.down, c.jump_pressed, c.jump_held = self.script.at(self.f)
            c.hop = c.jump_pressed               # with the jump key, not with Up
            self.f += 1
        c.move = float(mv)
        self._shoot(c, seen, p)
        return c

    def _start(self, script) -> None:
        self.script, self.f = script, 0
        if script is not None and script.press < 60 and script.name in ("jump", "catch") and self.slip:
            off = max(-script.press, round(self.rng.gauss(0.0, self.slip) / DT))
            self.script = script = copy.copy(script)
            script.press += off
            script.turn += off
            script.up = (script.up[0] + off, script.up[1])

    def _fighting(self) -> bool:
        return self.g.arena_sealed and not self.g.boss_done

    # shooting ------------------------------------------------------------------------------
    def _shoot(self, c, seen, p) -> None:
        g = self.g
        self.fire_t -= DT
        side = p.facing if abs(c.move) < 0.2 else (1 if c.move > 0 else -1)
        want = turn = None
        for o in seen:
            if o[0] in ("orb", "object", "strike") or (o[0] == "poltergeist" and o[8]) or (o[0] == "boss" and not o[8][4]):
                continue
            dx, dy = o[2] - p.cx, o[3] - (p.cy - 4)
            if abs(dx) < 40 or math.hypot(dx, dy) > 600 or abs(math.atan2(dy, abs(dx))) > 0.5:
                continue
            if not g.m.line_of_sight((p.cx, p.cy - 4), (o[2], o[3])):
                continue
            if (dx > 0) == (side > 0):
                want = o
            else:
                turn = dx
        if want is None and turn is not None and abs(c.move) < 0.2 and p.b.on_ground:
            c.move = 0.3 if turn > 0 else -0.3   # a tap to turn round
            return
        if want is not None and self.fire_t <= 0:
            c.fire_pressed = c.fire_held = True
            self.fire_t = 1 / self.rate * self.rng.uniform(0.85, 1.25)

    # getting out of the way ----------------------------------------------------------------
    def _choose(self, threats, p):
        """The best of many moves over the next moment, by the hunter's own rules of movement."""
        guide, land = self.guide, self.guide.land
        air, calm = not p.b.on_ground, not threats
        fighting = self._fighting()
        if air:
            scripts = STEERS
        else:
            crowd = Crowd(land, [p.b.x], [p.b.y])
            low = land.at(land.top, _cell(np.array([p.b.x + W / 2])), _cell(np.array([p.b.y + H + 2])))[0]
            up, down = bool(crowd.ladder_here()[0]), bool(crowd.ladder_here()[0] or low)
            scripts = [s for s in (SCRIPTS + LATER + DODGES[:1] if calm else DODGES + LATER) if s.name not in LADDER
                       or (up if s.up[1] else down)]
            way = guide.move_at(p.b.x, p.b.y, p.b.vx) if not calm and not fighting else None
            if way is not None:
                scripts.append(way)
        kinds, tries = len(scripts), 1 if air else 3         # from here, and from a little to each side: it can be off
        scripts = scripts * tries
        n = len(scripts)
        crowd = Crowd(land, np.full(n, p.b.x), np.full(n, p.b.y), vx=p.b.vx, vy=p.b.vy, ground=p.b.on_ground,
                      coyote=p.coyote, jumping=p.jumping, free=p.let_go)
        if not air:
            aside = np.repeat([0.0, -1.0, 1.0], kinds) * (6 + 292 * self.slip)
            aside = np.where(crowd._solid_side(crowd.x + aside, True)[1] | crowd._solid_side(crowd.x + aside, False)[1], 0, aside)
            crowd.x = crowd.x + aside
        frames = 90 if calm else LOOK
        boxes = self._boxes(threats, frames)     # (frame, thing, 4)
        cost, done, hit, near = np.zeros(n), np.zeros(n, bool), np.zeros(n, bool), np.zeros(n)
        ex, ey, ev, end = np.array(crowd.x), np.array(crowd.y), np.zeros(n), np.full(n, frames)
        left = np.full(n, air)
        k = {a: np.array([getattr(s, a) for s in scripts]) for a in ("mv", "press", "hold", "mv2", "turn", "frames")}
        up0, up1, down1 = (np.array([getattr(s, a)[i] for s in scripts]) for a, i in (("up", 0), ("up", 1), ("down", 1)))
        floor = land.rows * T
        for f in range(frames):
            go = ~done
            crowd.step(np.where(done, 0, np.where(f < k["turn"], k["mv"], k["mv2"])).astype(float),
                       (up0 <= f) & (f < up1) & go, (f < down1) & go, (k["press"] == f) & go & (not air),
                       (f >= k["press"]) & (f < k["press"] + k["hold"]))
            left |= ~crowd.ground
            if threats:
                x0, y0, b = crowd.x[:, None] + 2, crowd.y[:, None] + H - 1 - p.TALL, boxes[f]
                gap = np.maximum(np.maximum(b[None, :, 0] - x0 - W + 4, x0 - b[None, :, 2]),
                                 np.maximum(b[None, :, 1] - y0 - p.TALL, y0 - b[None, :, 3])).min(axis=1)
                open_ = p.inv < (f + 1) * DT
                now = (gap < 0) & ~hit & open_
                cost += now * np.where(done, 120.0, 340.0 - 3.0 * f)
                hit |= now
                near = np.maximum(near, np.clip(18 - gap, 0, 18) * open_)
            bad = (crowd.spiked() | (crowd.y > floor)) & go
            cost += bad * 320.0
            hit |= bad
            stop = go & (bad | (crowd.ground & left) | (crowd.ground & (f + 1 >= k["frames"])))
            ex[stop], ey[stop], ev[stop], end[stop] = crowd.x[stop], crowd.y[stop], crowd.vx[stop], f + 1
            ex[bad], ey[bad] = p.b.x, p.b.y      # back to where it last stood
            done |= stop
            if calm and done.all():
                break
        ex, ey = np.where(done, ex, crowd.x), np.where(done, ey, crowd.y)
        cost += near * 2.0
        if fighting:
            cost += self._stance(ex, threats) + 0.15 * end
        else:
            there = guide.value_at(ex, ey, ev)
            for j in np.nonzero(crowd.lad & ~done)[0]:
                there[j] = self._ladder_end(crowd.x[j], crowd.y[j], up1[j] > 0)
            cost += np.where(np.isfinite(there), there, self.value + np.where(done, 300.0, 40.0)) + end
            for x, count in Counter(self.been).items():
                cost += 14.0 * count * (np.abs(ex - x) < 12)
            for o in threats:
                if o[0] in ("shade", "poltergeist", "wisp"):
                    cost += np.clip(150 - np.abs(ex + W / 2 - o[2]), 0, None) * 0.5 * (abs(o[3] - p.cy) < 120)
        cost += self._footing(land, p, ex, ey, end)
        cost += np.array([0.0 if s.name in ("walk", "wait") else 4.0 for s in scripts])
        cost = cost.reshape(tries, kinds).mean(axis=0) + np.array([self.rng.gauss(0, 1.0 + self.blur * 0.4) for _ in range(kinds)])
        if not air:
            self.been.append(round(p.b.x))
        return scripts[int(np.argmin(cost))]

    def _footing(self, land, p, x, y, end):
        """Loose slabs are no place to stay, shaking ones will be gone, and with some missing ahead it is worth a wait."""
        cost, row = np.zeros(len(x)), _cell(y + H + 2)
        cols = _cell(x + 2), _cell(x + W - 2)
        loose = land.at(land.loose, cols[0], row) | land.at(land.loose, cols[1], row)
        if not loose.any():
            return cost
        here, feet = _cell(np.array([p.b.x + W / 2])), _cell(np.array([p.b.y + H + 2]))
        firm = p.b.on_ground and not land.at(land.loose, here, feet)[0]
        missing = any(0 < c - here[0] < 16 for _r, c in self.guide.gone)
        cost += loose * (80.0 if firm and missing else 10.0)
        last = np.full(len(x), -1.0)             # how long the floor there will still hold
        for col in cols:
            solid = land.at(land.kind, col, row) != 0
            life = [0.5 - self.g.crumble.get((c - PAD, r - PAD), -99.0) for c, r in zip(col.tolist(), row.tolist(), strict=True)]
            last = np.maximum(last, np.where(solid, life, -1.0))
        return cost + loose * 160.0 * (last < end * DT + 0.1)

    def _ladder_end(self, x: float, y: float, up: bool) -> float:
        """How far the exit is from part of the way along a ladder, by the end it is climbing to."""
        from arcadium.games.spectre_hunter.actors import CLIMB

        land, col = self.guide.land, _cell(x + W / 2)
        r = _cell(y + H / 2)
        r = r if land.at(land.ladder, col, r) else r + 1
        while land.at(land.ladder, col, r - 1 if up else r + 1):
            r += -1 if up else 1
        stand = _edge(r if up else r + 1) - H
        return float(np.ravel(self.guide.value_at(np.array([x]), np.array([stand])))[0]) + abs(y - stand) / (CLIMB * DT)

    def _boxes(self, threats, frames: int):
        t = self.react + (np.arange(frames) + 1) * DT
        boxes = []
        for o in threats:
            if o[1] not in self.off or self.rng.random() < 0.1:
                self.off[o[1]] = (self.rng.gauss(0, self.blur), self.rng.gauss(0, self.blur))
            x, y, hw, hh = ahead(o, t)
            ox, oy = self.off[o[1]] if o[0] != "strike" else (self.off[o[1]][0], 0)
            boxes.append(np.stack([x + ox - hw, y + oy - hh, x + ox + hw, y + oy + hh], axis=-1))
        return np.stack(boxes, axis=1) if boxes else None

    def _stance(self, x, threats):
        """In a boss's arena: a clear shot at it, not too close, and room on both sides."""
        x0, x1, _ = self.g.arena
        cost = np.clip(x0 + 130 - x, 0, None) * 0.25 + np.clip(x - x1 + 130, 0, None) * 0.25
        for o in threats:
            if o[0] == "boss":
                d = np.abs(x + W / 2 - o[2])
                cost = cost + np.clip(300 - d, 0, None) * 0.2 + np.clip(d - 520, 0, None) * 0.15
        return cost


# ---------------------------------------------------------------- runs on the real game logic
def new_app():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    app = App(headless=True, audio=False, storage=Storage(memory=True))
    app.storage.game("spectre_hunter")["seen_help"] = True
    return app


def new_run(app, seed: int, mode: str = "Story", stage: int = 0, daily=None):
    from arcadium.games.base import by_id

    if mode == "Story":
        app.storage.game("spectre_hunter").setdefault("data", {}).update(unlocked=6, retry=stage)
    app.launch(by_id("spectre_hunter"), mode, daily=daily)
    if daily is None:
        random.seed(seed)
    return app.current_game


def _watch(g) -> dict:
    """Keeps count of what hurts the hunter, and where."""
    log = dict(hits=[], met=Counter())
    hurt = g.hurt_player

    def hurt_player(dmg, src_x, by=""):
        p = g.player
        x, y = p.cx, p.feet
        before = p.inv
        if by == "fall":
            p.inv = 0.0
        got = hurt(dmg, src_x, by)
        if got:
            log["hits"].append((by, int((x + g.shifted * T if g.endless else x) // T), int(y // T), round(g.stage_time, 2), p.hp))
        elif by == "fall":
            p.inv = before
        return got

    g.hurt_player = hurt_player
    return log


def stage_run(job) -> dict:
    """One player on one stage, until the exit or the boss's arena, ten deaths, or it gets no further for a minute."""
    player, stage, seed = job
    g = new_run(new_app(), seed, "Story", stage)
    log = _watch(g)
    bot = Hunter(g, Guide(routes_for(("stage", stage))), rng=random.Random(seed * 7919 + stage), **PLAYERS[player])
    g._controls = bot.act
    spectres = sum(e.kind != "boss" for e in g.enemies)
    motes, far, since = len(g.motes), 1e9, 0.0
    while not g.over and not g.arena_sealed and g.deaths < 10 and g.stage_time - since < 60:
        g.update(DT)
        if bot.value < far - 1:
            far, since = bot.value, g.stage_time
    p = g.player
    return dict(player=player, stage=stage, seed=seed, won=g.over or g.arena_sealed, t=g.stage_time, deaths=g.deaths,
                hits=log["hits"], hp=p.hp, kills=g.kills, spectres=spectres, motes=g.motes_got, all_motes=motes, shots=p.shots,
                landed=g.shots_hit, score=g.score, at=int(p.cx // T))


def boss_run(job) -> dict:
    """One fight against a boss with all five hearts, from the lantern before its arena."""
    player, stage, seed = job
    g = new_run(new_app(), seed, "Story", stage)
    lantern = max((ln for ln in g.lanterns if ln["x"] < g.arena[0] + 5 * T), key=lambda ln: ln["x"])
    g.enemies = [e for e in g.enemies if e.kind == "boss"]
    g.checkpoint = (lantern["x"], lantern["y"])
    g.started = True
    g.respawn()
    log = _watch(g)
    bot = Hunter(g, Guide(routes_for(("stage", stage))), rng=random.Random(seed * 7919 + stage), **PLAYERS[player])
    g._controls = bot.act
    begun, met, was = None, Counter(), ""
    while not g.boss.dying and not g.deaths and g.stage_time < 240:
        g.update(DT)
        if begun is None and g.arena_sealed:
            begun = g.stage_time
        b = g.boss
        if b.state != was:
            was = b.state
            met[was] += was in ("fan", "ring", "summon", "rain", "dashing")
    p = g.player
    return dict(player=player, stage=stage, seed=seed, won=bool(g.boss.dying), t=g.stage_time - (begun or 0), hits=log["hits"],
                hp=p.hp, left=g.boss.hp / g.boss.max_hp, met=met, shots=p.shots, landed=g.shots_hit)


def endless_run(job) -> dict:
    """One player in Endless until its lantern goes out, or ``limit`` seconds."""
    player, seed, limit = job
    app = new_app()
    from arcadium.games.base import by_id

    guide = {}
    cls = by_id("spectre_hunter").load_scene()
    begin = cls.start_endless

    def start_endless(g):
        guide["g"] = CourseGuide(g)
        random.seed(seed)
        begin(g)

    cls.start_endless = start_endless
    try:
        g = new_run(app, seed, "Endless")
    finally:
        cls.start_endless = begin
    log = _watch(g)
    bot = Hunter(g, guide["g"], rng=random.Random(seed * 7919), **PLAYERS[player])
    g._controls = bot.act
    curve, stuck, far = [], 0.0, 0.0
    while not g.over and g.stage_time < limit and stuck < 20:
        g.update(DT)
        if g.distance > far + 1:
            far, stuck = g.distance, 0.0
        else:
            stuck += DT
        if len(curve) <= int(g.stage_time // 15):
            curve.append((round(g.distance), round(g.diff, 2), g.player.hp))
    return dict(player=player, seed=seed, t=g.stage_time, dist=int(g.distance), motes=g.motes_got, kills=g.kills, score=g.score,
                hits=log["hits"], by=g.ended_by if g.over else ("stuck" if stuck >= 20 else ""), curve=curve,
                full=next((15 * k for k, (_, d, _) in enumerate(curve) if d >= 5), None))


# ---------------------------------------------------------------- how long there is to jump
def _longest(ok) -> int:
    best = run = 0
    for v in ok:
        run = run + 1 if v else 0
        best = max(best, run)
    return best


def gap_window(kind: str, width: int) -> float:
    """For how long (ms) one held jump at full speed clears ``width`` tiles of spikes, or a pit that wide."""
    from arcadium.core.tilemap import TileMap
    from arcadium.games.spectre_hunter import levels as L

    n = 14 + width + 14
    pits = [(14, width)] if kind == "pit" else ()
    top = "." * n if kind == "pit" else "." * 14 + "^" * width + "." * 14
    m = TileMap.from_ascii(L._join([L.sec("\n".join(["." * n] * 3 + [top]), pits=pits)], 18), L.LEGEND, L.ENTITIES, tile=T, kinds=L.KINDS)
    land = Ground(m)
    x = np.arange(9 * T, 9 * T + 292 * DT, 0.25)     # every place a frame can fall on, and every frame to jump on
    good = np.zeros((len(x), 70), bool)
    for f in range(70):
        s = Script("jump", 1, f, 60)
        _end, how, ex, *_ = play(Crowd(land, x, np.full(len(x), 14.0 * T - H), vx=292.0), [s] * len(x))
        good[:, f] = (how == STOOD) & (ex > (14 + width) * T - W)
    return float(np.mean([_longest(row) for row in good]) * 1000 * DT)


def _trial(g, k: int, frames: int) -> bool:
    """Whether a hunter standing still, who jumps on frame ``k`` and holds it, is unhurt after ``frames`` frames."""
    from arcadium.games.spectre_hunter import actors as A

    f = {"n": 0}

    def controls():
        c = A.Controls()
        c.jump_pressed, c.jump_held = f["n"] == k, k <= f["n"] < k + 40
        f["n"] += 1
        return c

    p = g.player
    p.hp, p.inv, p.lock, p.jump_buf, p.jumping, p.dead = 5, 0.0, 0.0, 0.0, False, False
    g._controls, g.started, g._hitstop = controls, True, 0.0
    hits = g.hits_taken
    for _ in range(frames):
        g.update(DT)
        if g.hits_taken > hits:
            return False
    return True


def boss_window(job) -> dict:
    """How long there is to jump over a boss's dash, standing in the middle of the arena (its balconies taken away)."""
    from arcadium.games.spectre_hunter import levels as L

    stage, phase = job
    g = new_run(new_app(), 1, "Story", stage)
    b, p = g.boss, g.player
    g.enemies = [b]
    for row in g.m.grid:
        row[:] = bytearray(0 if v == L.T_PLATFORM else v for v in row)
    p.teleport(b.cx0 + 1, b.arena[2])
    g.started = True
    g._seal_arena()
    speed = 1 + 0.25 * phase
    ok = []
    for k in range(130):
        p.teleport(b.cx0 + 1, b.arena[2])
        g.eshots, b.strikes = [], []
        b.phase, b.hp, b.inv, b.fade = phase, b.max_hp * (0.5 if phase == 1 else 0.2), 0.0, 1.0
        b.x, b.y = b.cx0, b.home_y
        b._begin(g, "dash")
        ok.append(_trial(g, k, int((0.5 + 0.9 / speed + 0.7) / DT)))
    return dict(stage=stage, phase=phase, ms=_longest(ok) * 1000 * DT, warned=0.9 / speed)


def shade_window(diff: float) -> dict:
    """How long there is to jump over a shade's charge from 300 px away, standing still."""
    from arcadium.games.spectre_hunter import actors as A

    g = new_run(new_app(), 1, "Story", 0)
    x, floor = g.player.cx, g.player.feet
    g.diff = diff
    ok = []
    for k in range(130):
        g.player.teleport(x, floor)
        s = A.Shade(g, x + 300, floor)
        s.state, s.st, s.face, s.hp = "wind", 0.0, -1, 99
        g.enemies = [s]
        ok.append(_trial(g, k, 110))
    return dict(diff=diff, ms=_longest(ok) * 1000 * DT)


# ---------------------------------------------------------------- the same daily for everyone?
def daily_run(job) -> list:
    """The course of a daily challenge as one player meets it: every spectre placed, and how it starts out."""
    import datetime

    from arcadium.core.progress import DailyChallenge
    from arcadium.games.base import by_id
    from arcadium.games.spectre_hunter import actors as A

    player, wait, fps, day, seconds = job
    dt = 1 / fps
    cls = by_id("spectre_hunter").load_scene()
    got: list = []
    box = {}
    begin, spawn = cls.start_endless, cls._spawn

    def start_endless(g):
        box["guide"] = CourseGuide(g)
        begin(g)

    def _spawn(g, kind, c, r, *a):
        n = len(g.enemies)
        spawn(g, kind, c, r, *a)
        col = c + g.shifted
        if len(g.enemies) > n:
            e = g.enemies[-1]
            got.append((kind, col, r, getattr(e, "dir", 0), round(getattr(e, "cd", 0.0), 3), round(getattr(e, "amp", 0.0), 3)))
        else:
            got.append((kind, col, r, 0, 0, 0))

    cls.start_endless, cls._spawn = start_endless, _spawn
    try:
        app = new_app()
        g = new_run(app, 0, "Endless", daily=DailyChallenge(datetime.date(2031, 3, 4), "spectre_hunter", "Endless", 12345 + 7919 * day))
        g.hurt_player = lambda *a, **k: False          # it runs on through what hits it, to compare the whole course
        bot = Hunter(g, box["guide"], rng=random.Random(5), **PLAYERS[player])
        g._controls = A.Controls
        for _ in range(int(wait / dt)):
            g.update(dt)
        g._controls = bot.act
        while g.stage_time < seconds:
            g.update(dt)
            if g.player.b.y > g.m.height + 60:
                g.player.teleport(*g.player.safe)
    finally:
        cls.start_endless, cls._spawn = begin, spawn
    return got


# ---------------------------------------------------------------- what you see against what the game tests
SCALE = 100                                      # pixels per metre when shapes are compared
M = 40.0                                         # game pixels per metre


def _mask(parts):
    """The outline of posed parts (positions, triangles) seen from the side, as a mask with its origin (m)."""
    import pygame

    pts = [np.asarray(p)[:, :2] for p, _ in parts]
    lo = np.min([p.min(axis=0) for p in pts], axis=0) - 0.02
    hi = np.max([p.max(axis=0) for p in pts], axis=0) + 0.02
    surf = pygame.Surface(tuple(int(v) for v in np.ceil((hi - lo) * SCALE)), pygame.SRCALPHA)
    for p, (_, idx) in zip(pts, parts, strict=True):
        q = np.stack([(p[:, 0] - lo[0]) * SCALE, (hi[1] - p[:, 1]) * SCALE], axis=1)
        for tri in np.asarray(idx).reshape(-1, 3):
            pygame.draw.polygon(surf, (255, 255, 255, 255), q[tri].tolist())
    return pygame.mask.from_surface(surf), (lo[0], hi[1])


def _posed(pieces, skip=()) -> list:
    return [(np.asarray(q[0].positions) @ q[2][:3, :3].T + q[2][:3, 3], q[0].indices) for q in pieces if q[1].name not in skip]


SOFT = ("glow", "beam", "band", "haze", "pour")   # light, not body


def figures() -> dict:
    """Each spectre as it is drawn, in the poses it hurts in, with the box the game tests: name -> [(mask, origin,
    (left, right, low, high) about the drawn origin, in metres)]."""
    from types import SimpleNamespace

    from arcadium.games.spectre_hunter import actors as A
    from arcadium.games.spectre_hunter import cast3d as c3

    cast, out = c3.Cast(), {}
    g = SimpleNamespace(spectre_dice=lambda: random.Random(1), spawn_diff=1.0)
    kinds = {"wisp": A.Wisp, "shade": A.Shade, "poltergeist": A.Poltergeist, "bat": A.Bat}

    def add(name, poses, skip=SOFT, state=""):
        e = kinds[name.split()[0]](g, 0, 0) if name.split()[0] in kinds else A.Boss.__new__(A.Boss)
        if isinstance(e, A.Boss):
            e.__dict__.update(x=0.0, y=0.0, st=0.0, face=1, dying=0.0)
        if state:
            e.state, e.dir = state, 1
        r = e.touch_rect()
        out[name] = [(*_mask(_posed(p, skip)), (r.left / M, r.right / M, -r.bottom / M, -r.top / M)) for p in poses]

    ts = np.linspace(0, 1.5, 5)
    add("wisp", [cast.wisp.pose(t, 1) for t in ts])
    for kind, state in (("walk", "patrol"), ("charge", "charge")):
        add(f"shade ({kind})", [cast.shade.pose(kind, t, 1) for t in ts], state=state)
    add("poltergeist", [cast.poltergeist.pose("float", t, 1) for t in ts])
    add("bat", [cast.bat.pose(t, 1, 15.0, 0.0, 1.0) for t in ts])
    for who in ("duchess", "regent"):
        for state, kind in (("idle", "idle"), ("dashing", "dash")):
            add(f"{who} ({kind})", [cast.bosses[who].pose(kind, t, 1) for t in ts],
                (*SOFT, "veil") if kind == "dash" else (*SOFT, "silk", "veil"), state)
    return out


def hunter_shapes() -> list:
    """The hunter as drawn, standing, running and in the air, with its hit box (left, right, low, high) in metres."""
    from arcadium.games.spectre_hunter import cast3d as c3

    from arcadium.games.spectre_hunter.actors import Player

    h, box = c3.Hunter(), Player(0, 0).hurt_rect()
    poses = [("idle", 0.0, 0.0), *[("run", t, 0.0) for t in np.linspace(0, 1, 4, endpoint=False)], ("up", 0.0, 10.0), ("fall", 0.0, -8.0)]
    return [(*_mask(_posed(h.pose(k, t, facing=1, speed=float(k == "run"), vy=v), SOFT)), (box.left / M, box.right / M, -box.bottom / M, -box.top / M))
            for k, t, v in poses]


def contact(name: str) -> dict:
    """The visible hunter against one visible spectre, at every distance and height, beside the hit boxes."""
    from arcadium.games.spectre_hunter.actors import Boss

    worst_gap, worst_clip, hits, bare, over_only, overs = 0.0, 0.0, 0, 0, 0, 0
    gap_at = clip_at = None
    for fmask, forg, (l0, r0, b0, t0) in hunter_shapes():
        fout = np.array(fmask.outline(2), float)
        for omask, oorg, (l1, r1, b1, t1) in figures()[name][::2]:
            outline = np.concatenate([np.array(c.outline(2), float) for c in omask.connected_components(20)])
            reach = max(r1 - l1, omask.get_size()[0] / SCALE) / 2 + 0.7
            tall = max(t1, oorg[1]) + 0.2
            low = min(b1, oorg[1] - omask.get_size()[1] / SCALE)
            # the hunter's feet, from the spectre's origin: a dash runs along what the hunter stands on, never above it
            for dy in np.arange(-Boss.LOW / M if "dash" in name else low - 1.8, tall, 0.12):
                for dx in np.arange(-reach, reach, 0.08):
                    hit = l0 + dx < r1 and r0 + dx > l1 and b0 + dy < t1 and t0 + dy > b1
                    off = (int(round((oorg[0] - dx - forg[0]) * SCALE)), int(round((forg[1] + dy - oorg[1]) * SCALE)))
                    over = fmask.overlap(omask, off) is not None
                    overs += over
                    if hit:
                        hits += 1
                        if not over:
                            bare += 1
                            d = fout[::3, None, :] - (outline[::3] + off)[None, :, :]
                            gap = float(np.sqrt((d ** 2).sum(axis=2)).min()) / SCALE
                            if gap > worst_gap:
                                worst_gap, gap_at = gap, (round(float(dx), 2), round(float(dy), 2))
                    elif over:
                        over_only += 1
                        r = fmask.overlap_mask(omask, off).get_bounding_rects()
                        depth = max((min(b.width, b.height) for b in r), default=0) / SCALE
                        if depth > worst_clip:
                            worst_clip, clip_at = depth, (round(float(dx), 2), round(float(dy), 2))
    return dict(kind=name, gap=worst_gap, gap_at=gap_at, clip=worst_clip, clip_at=clip_at, bare=100.0 * bare / max(1, hits),
                spared=100.0 * over_only / max(1, overs))


# ---------------------------------------------------------------- everywhere worth going
def places(key) -> dict:
    """What can be reached on a stage (or an Endless chunk), and whether there is always a way on from there."""
    from arcadium.games.spectre_hunter import levels as L

    r = routes_for(key)
    if key[0] == "stage":
        m = L.build_stage(key[1])
        start = m.find("start")[0]
        x, y = start["c"] * T + T / 2 - W / 2, (start["r"] + 1) * T - H
    else:
        m = chunk_map(key[1])
        x, y = 2.0 * T, 14.0 * T - H
    seen = r.reach(x, y)
    grid = r.been(seen)
    missed = [(e["type"], e["c"], e["r"]) for e in m.entities if e["type"] in ("mote", "heart", "lantern")
              and not near(grid, e["c"] * T + T / 2, e["r"] * T + T / 2, 95 if e["type"] == "mote" else 28)]
    # platforms nobody can stand on: runs of places on the same row
    never = ~seen.any(axis=1)
    spots = sorted({(int((b + H) // T), int((a + W / 2) // T)) for a, b in zip(r.x[never], r.y[never], strict=True)
                    if m.kind_at(int((a + W / 2) // T), int((b + H) // T)) == "platform"})
    shelves: list = []
    for row, c in spots:
        if shelves and shelves[-1][0] == row and c - shelves[-1][2] <= 1:
            shelves[-1][2] = c
        else:
            shelves.append([row, c, c])
    return dict(key=key, places=r.n, stuck=int((seen & ~np.isfinite(r.value.reshape(-1, 3))).sum()), missed=missed, shelves=shelves,
                pickups=sum(e["type"] in ("mote", "heart", "lantern") for e in m.entities), out=float(r.value_at(x, y)) / 60)


# ---------------------------------------------------------------- the report
def _mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def _by(rs, *keys) -> dict:
    out: dict = {}
    for r in rs:
        out.setdefault(tuple(r[k] for k in keys), []).append(r)
    return out


def _causes(rs, most: int = 6) -> str:
    c = Counter(h[0] for r in rs for h in r["hits"])
    return ", ".join(f"{k} {n / len(rs):.1f}" for k, n in c.most_common(most)) or "none"


BOSSES = {2: "The Mourning Duchess", 5: "The Pale Regent"}


def report(res: dict, args) -> str:
    out = ["# Spectre Hunter playtest report", "",
           f"Made by `python tools/spectre_hunter_playtest.py --runs {args.runs}` (see the tool for how each part measures). "
           "The findings are in [spectre-hunter.md](spectre-hunter.md#phase-5-playtest).", ""]
    if "places" in res:
        out += ["## Can everything be reached?", "",
                "Every place the hunter can stand on a map, and every way between them, found with the game's own rules of "
                "movement. A dead end is a place with no way on to the exit.", "",
                "| Map | Places to stand | Dead ends | Pickups out of reach | Balconies out of reach |", "|---|---|---|---|---|"]
        chunks = [r for r in res["places"] if r["key"][0] == "chunk"]
        rows = [(f"Stage {r['key'][1] + 1}", [r]) for r in res["places"] if r["key"][0] == "stage"]
        for name, rs in [*rows, (f"Endless, {len(chunks)} kinds of ground", chunks)]:
            out.append(f"| {name} | {sum(r['places'] for r in rs):,} | {sum(r['stuck'] for r in rs)} | "
                       f"{sum(len(r['missed']) for r in rs)} of {sum(r['pickups'] for r in rs)} | {sum(len(r['shelves']) for r in rs)} |")
        out.append("")
    if "windows" in res:
        w = res["windows"]
        out += ["## How long there is to jump", "",
                "In milliseconds, with one held jump: at full speed over spikes and pits, and standing still for what comes at you.", "",
                "| | " + " | ".join(f"{n} wide" for n in range(1, 7)) + " |", "|---|" + "---|" * 6]
        for kind in ("spikes", "pit"):
            out.append(f"| {kind} | " + " | ".join(f"{w['gaps'][f'{kind} {n}']:.0f}" for n in range(1, 7)) + " |")
        out += ["", "| Comes at you | To jump it, ms | Warned for, ms |", "|---|---|---|"]
        for r in w["boss"]:
            out.append(f"| {BOSSES[r['stage']]}'s dash, phase {r['phase'] + 1} | {r['ms']:.0f} | {1000 * r['warned']:.0f} |")
        for r in w["shade"]:
            out.append(f"| A shade's charge from 7.5 m, difficulty {r['diff']:.0f} | {r['ms']:.0f} | 700 |")
        out.append("")
    if "stages" in res:
        out += ["## How the stages play", "",
                "Each player from the start to the exit (or to the boss's arena), with five hearts, going back to the last lantern "
                "when they run out.", "",
                "| Stage | Player | Got there | Time, s | Lanterns lost | Hearts lost | To what (per run) | Spectres banished | Shots that hit |",
                "|---|---|---|---|---|---|---|---|---|"]
        for (stage, player), rs in sorted(_by(res["stages"], "stage", "player").items(), key=lambda kv: (kv[0][0], list(PLAYERS).index(kv[0][1]))):
            out.append(f"| {stage + 1} | {player} | {sum(r['won'] for r in rs)} of {len(rs)} | {_mean(r['t'] for r in rs):.0f} | "
                       f"{_mean(r['deaths'] for r in rs):.1f} | {_mean(len(r['hits']) for r in rs):.1f} | {_causes(rs)} | "
                       f"{_mean(r['kills'] for r in rs):.0f} of {rs[0]['spectres']} | "
                       f"{100 * sum(r['landed'] for r in rs) / max(1, sum(r['shots'] for r in rs)):.0f} % |")
        out.append("")
    if "bosses" in res:
        out += ["## The bosses", "", "One fight each, from the lantern before the arena with all five hearts.", "",
                "| Boss | Player | Won | Time, s | Hearts lost | To what (per fight) | Boss's strength left when lost |", "|---|---|---|---|---|---|---|"]
        for (stage, player), rs in sorted(_by(res["bosses"], "stage", "player").items(), key=lambda kv: (kv[0][0], list(PLAYERS).index(kv[0][1]))):
            lost = [r["left"] for r in rs if not r["won"]]
            out.append(f"| {BOSSES[stage]} | {player} | {sum(r['won'] for r in rs)} of {len(rs)} | {_mean(r['t'] for r in rs):.0f} | "
                       f"{_mean(len(r['hits']) for r in rs):.1f} | {_causes(rs)} | {f'{100 * _mean(lost):.0f} %' if lost else ''} |")
        out.append("")
    if "endless" in res:
        out += ["## Endless", "", f"{2 * args.runs} runs each. A run stops after {args.seconds:.0f} s.", "",
                "| Player | Distance, m (median, range) | Time, s | Spectres | Score | Ended by |", "|---|---|---|---|---|---|"]
        for (player,), rs in _by(res["endless"], "player").items():
            d = sorted(r["dist"] for r in rs)
            ends = Counter(r["by"] or "still running" for r in rs)
            out.append(f"| {player} | {statistics.median(d):.0f} ({d[0]}–{d[-1]}) | {_mean(r['t'] for r in rs):.0f} | "
                       f"{_mean(r['kills'] for r in rs):.0f} | {_mean(r['score'] for r in rs):.0f} | "
                       f"{', '.join(f'{k} {n}' for k, n in ends.most_common())} |")
        out += ["", "The difficulty along the way (1 at the start, 8 at the most), for the average player:", "",
                "| Seconds in | 0 | 30 | 60 | 90 | 120 | 180 | 240 | 300 |", "|---|---|---|---|---|---|---|---|---|"]
        rs = [r for r in res["endless"] if r["player"] == "average"] or res["endless"]
        cells = [[r["curve"][s // 15][1] for r in rs if len(r["curve"]) > s // 15] for s in (0, 30, 60, 90, 120, 180, 240, 300)]
        out += ["| Difficulty | " + " | ".join(f"{_mean(c):.1f}" if c else "" for c in cells) + " |", ""]
    if "contact" in res:
        out += ["## Hits against what you see", "",
                "The drawn hunter against each drawn spectre at every distance and height. Air: hits while nothing you see is "
                "touching, and the widest such gap. Spared: how deep the two can overlap without a hit.", "",
                "| Spectre | Hits in the air | Widest gap, cm | Deepest overlap spared, cm |", "|---|---|---|---|"]
        for r in res["contact"]:
            out.append(f"| {r['kind']} | {r['bare']:.0f} % | {100 * r['gap']:.0f} | {100 * r['clip']:.0f} |")
        out.append("")
    if "dailies" in res:
        rows = res["dailies"]
        out += ["## Is a daily challenge the same for everyone?", "",
                f"{len(rows)} dailies, {rows[0]['seconds']:.0f} s each, against an average player who starts at once at 60 frames a second:", "",
                "| Player | Waits first | Frames a second | Same course | Same spectres, starting the same way |", "|---|---|---|---|---|"]
        for (player, wait, fps), rs in _by(rows, "player", "wait", "fps").items():
            out.append(f"| {player} | {wait:.1f} s | {fps} | {sum(r['course'] for r in rs)} of {len(rs)} | {sum(r['detail'] for r in rs)} of {len(rs)} |")
        out.append("")
    return "\n".join(out)


PARTS = ("places", "windows", "stages", "bosses", "endless", "contact", "dailies")


def measure(args) -> dict:
    from arcadium.games.spectre_hunter import levels as L

    only = set(args.only.split(",")) if args.only else set(PARTS)
    who = args.players.split(",")
    seeds = range(args.runs)
    with ProcessPoolExecutor(args.jobs) as pool:         # the ways through every map first, shared by all that follows
        keys = [("stage", i) for i in range(len(L.STAGES))] + [("chunk", i) for i in range(len(L.CHUNKS))]
        for key, r in zip(keys, pool.map(routes_for, keys), strict=True):
            ROUTES[key] = r
    res: dict = {}
    with ProcessPoolExecutor(args.jobs) as pool:
        def share(fn, jobs):
            return [pool.submit(fn, j) for j in jobs]

        todo: dict = {}
        if "stages" in only:
            todo["stages"] = share(stage_run, [(p, i, s) for s in seeds for i in range(len(L.STAGES)) for p in who])
        if "bosses" in only:
            todo["bosses"] = share(boss_run, [(p, i, s) for s in range(2 * args.runs) for i in BOSSES for p in who])
        if "endless" in only:
            todo["endless"] = share(endless_run, [(p, s, args.seconds) for s in range(2 * args.runs) for p in who])
        if "places" in only:
            todo["places"] = share(places, keys)
        if "contact" in only:
            todo["contact"] = share(contact, list(figures()))
        if "windows" in only:
            gaps = [(k, n) for k in ("spikes", "pit") for n in range(1, 7)]
            got = [pool.submit(gap_window, *j) for j in gaps]
            boss = share(boss_window, [(i, ph) for i in BOSSES for ph in (1, 2)])
            shade = share(shade_window, [1.0, 5.0, 8.0])
            res["windows"] = dict(gaps={f"{k} {n}": f.result() for (k, n), f in zip(gaps, got, strict=True)},
                                  boss=[f.result() for f in boss], shade=[f.result() for f in shade])
        if "dailies" in only:
            ways = [("average", 0.0, 60), ("expert", 0.0, 144), ("novice", 2.0, 30), ("average", 0.7, 60)]
            days = range(max(2, args.runs))
            runs = {(d, w): pool.submit(daily_run, (*w, d, 60.0)) for d in days for w in ways}
            rows = []
            for d in days:
                base = runs[d, ways[0]].result()
                for w in ways[1:]:
                    got = runs[d, w].result()
                    n = min(len(base), len(got))
                    rows.append(dict(player=w[0], wait=w[1], fps=w[2], seconds=60.0, course=[r[:3] for r in got[:n]] == [r[:3] for r in base[:n]],
                                     detail=got[:n] == base[:n]))
            res["dailies"] = rows
        for key, fs in todo.items():
            res[key] = [f.result() for f in fs]
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=4, help="runs per player and stage (twice as many of the bosses and Endless)")
    ap.add_argument("--seconds", type=float, default=600.0, help="the longest Endless run")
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

"""Measure Ember Depths: how deep each kind of player gets, what ends their runs, whether the oil lasts, and what the bosses, the
finds and different ways to play are worth.

    python tools/ember_depths_playtest.py                              # every part, on every core (some minutes)
    python tools/ember_depths_playtest.py --only goes --out report.md  # the parts are listed under --help

Made-up players play by the game's own rules (``world.World``), without its picture and sound. They know what a player sees and no
more: the tiles they have seen, whoever is in the light, what stands over their heads, and the look of a potion they have not
tried. How careful, attentive and forgetful they are has been assumed, so what counts is one thing against another: two ways to
play, two rules, two floors.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from arcadium.games.depths import data, dungeon  # noqa: E402
from arcadium.games.depths.world import World  # noqa: E402

PARTS = ("goes", "skill", "ways", "bosses", "light", "days")
LONGEST = 6000                              # turns until a run is broken off
W, H = dungeon.W, dungeon.H
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))
BLOWS = ("brute", "boss1", "boss2")         # who shows it before a blow

# ``slip``: how often a turn in a fight is not thought about at all. ``heed``: how often a sign over somebody's head is taken in.
# ``care``: how much a wound counts against a blow of one's own. ``low``: from how little health on something has to be done, and
# ``mind``: how often one thinks of what is in the pack then. ``rest``: up to how much health one rests, and ``light``: how many
# turns of light one keeps for that. ``keep``: with how little light left one leaves a floor whose stairs are known. ``tries``: how
# often an unknown potion is tried while all is well. ``narrow``: how often one backs into a passage before a crowd. ``runs``: how
# often one runs for the stairs when nothing else is left. ``hurry``: how often one takes the stairs as soon as they are found.
# ``careful``: whether one lets a powder keg swell where there is room to step away, and never strikes it.
PLAYERS = {
    "expert": dict(slip=0.02, heed=0.97, care=0.45, low=0.40, mind=0.95, rest=0.6, light=150, keep=100, tries=0.95, narrow=0.9, runs=0.9, hurry=0.0, careful=1),
    "average": dict(slip=0.11, heed=0.6, care=0.35, low=0.33, mind=0.5, rest=0.4, light=165, keep=50, tries=0.45, narrow=0.2, runs=0.35, hurry=0.2, careful=1),
    "novice": dict(slip=0.18, heed=0.35, care=0.25, low=0.25, mind=0.3, rest=0.2, light=180, keep=25, tries=0.3, narrow=0.05, runs=0.1, hurry=0.4, careful=0),
}


def skill(k: float) -> dict:
    """Somebody between a novice (0) and an expert (1)."""
    a, b = PLAYERS["novice"], PLAYERS["expert"]
    return {n: a[n] + (b[n] - a[n]) * k for n in a} | dict(careful=k > 0.4)


# ---------------------------------------------------------------- what is known of a floor
_ways: dict = {}


def _near(f) -> list:
    """For each tile, where one step leads from there."""
    key = id(f)
    if key not in _ways or _ways[key][0] is not f:
        if len(_ways) > 24:
            _ways.clear()
        out: list = [()] * (W * H)
        for y in range(H):
            for x in range(W):
                if f.walkable(x, y):
                    out[y * W + x] = tuple((y + b) * W + x + a for a, b in DIRS
                                           if f.walkable(x + a, y + b) and not (a and b and not f.walkable(x + a, y) and not f.walkable(x, y + b)))
        _ways[key] = (f, out)
    return _ways[key][1]


def _steps(f, sx: int, sy: int, limit: int = 999, through_walls: bool = False) -> dict:
    """``dungeon.distance_map``, only faster: the rules ask for it nearly every turn."""
    near, start = _near(f), sy * W + sx
    row, found, d = [start], {start}, 0
    out = {(sx, sy): 0}
    while row and d < limit:
        d += 1
        nxt = []
        for i in row:
            for j in near[i]:
                if j not in found:
                    found.add(j)
                    nxt.append(j)
        for i in nxt:
            out[i % W, i // W] = d
        row = nxt
    return out


_fov = dungeon.fov
_seen: dict = {}


def _sight(f, x: int, y: int, radius: float) -> dict:
    """``dungeon.fov``, and whoever stands still sees what they saw. (Distances are counted in whole tiles, squared.)"""
    key = (x, y, int(radius * radius), int(radius + 0.99))
    if _seen.get("of") is not f or len(_seen) > 400:
        _seen.clear()
        _seen["of"] = f
    if key not in _seen:
        _seen[key] = _fov(f, x, y, radius)
    return _seen[key]


dungeon.distance_map, dungeon.fov = _steps, _sight


def _around(a, r: int) -> list:
    """For each tile, the sum of a table over all that is up to ``r`` tiles away."""
    sums = np.zeros((H + 1, W + 1), int)
    sums[1:, 1:] = a.cumsum(0).cumsum(1)
    x0, x1 = np.clip(np.arange(W) - r, 0, W), np.clip(np.arange(W) + r + 1, 0, W)
    y0, y1 = np.clip(np.arange(H) - r, 0, H)[:, None], np.clip(np.arange(H) + r + 1, 0, H)[:, None]
    return (sums[y1, x1] - sums[y0, x1] - sums[y1, x0] + sums[y0, x0]).ravel().tolist()


def _far(a, b) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


class Player:
    """Takes one turn a call. ``way``: "finds" looks at every floor as far as the light allows, "dives" goes down as soon as it can.
    ``boss``: "fights", "sneaks" past, or "able" (fights when well and carrying something that heals). ``farms``: leaves the Hollow
    Caller alone and strikes down its imps for as long as the light allows."""

    farms = False
    dice = 0                                # another person in the same dungeon

    def __init__(self, w, kind: str | float | dict, seed: int, way: str = "finds", boss: str = "able", **more):
        self.__dict__.update((kind if isinstance(kind, dict) else PLAYERS[kind] if isinstance(kind, str) else skill(kind)) | more)
        self.w, self.way, self.boss = w, way, boss
        self.rnd = random.Random(f"player {seed} {self.dice}" if self.dice else f"player {seed}")
        self.path: list = []
        self.goal = None                    # what the path is for: (what, tile)
        self.made: dict = {}                # what has been made up one's mind about
        self.depth = 0
        self.done = False                   # nothing is left to be found on this floor
        self.unseen: dict = {}              # who acts from out of the dark: where from ("caster", "summoner"), and when it was noticed
        self.met: set = set()               # imps that have been seen

    # ---- what is seen
    def _visible(self) -> list:
        return [m for m in self.w.mons if m.alive and not m.disguised and self.w.monster_visible(m)]

    def _once(self, key, chance: float) -> bool:
        """Something that is made up one's mind about once."""
        if key not in self.made:
            self.made[key] = self.rnd.random() < chance
        return self.made[key]

    def _flasks(self) -> int:
        w = self.w
        return sum(1 for (x, y), it in w.items.items() if it.k == "oil" and w.explored[y * W + x])

    def _slot(self, k: str, what: str | None = None) -> int | None:
        """Where something is in the pack: a potion by its name only if that is known."""
        w = self.w
        for i, it in enumerate(w.inv):
            if it["k"] == k and (what is None or it.get("id") == what and (k != "potion" or what in w.known)):
                return i
        return None

    def _unknown(self) -> int | None:
        return next((i for i, it in enumerate(self.w.inv) if it["k"] == "potion" and it["id"] not in self.w.known), None)

    # ---- a turn
    def __call__(self) -> None:
        w = self.w
        if w.depth != self.depth:
            self.depth, self.done, self.path, self.goal, self.unseen = w.depth, False, [], None, {}
        foes = self._visible()
        here = (w.px, w.py)
        self._listen(foes, here)
        near = [m for m in foes if m.awake and (_far((m.x, m.y), here) <= 9)]
        if self.farms and w.light_turns > 60 and w.hp > 0.5 * w.max_hp and (not near or all(m.kind == "summoner" for m in near)) \
                and any(m.kind in ("summoner", "imp") for m in foes):
            w.wait()
        elif near or self.unseen and self._once(("after", w.depth, w.turn // 30), self.heed):
            self.path = []
            self._fight(near)
        else:
            self._calm(foes)

    def _listen(self, foes, here) -> None:
        """A bolt shows where it was shot, and imps come from where their caller stands."""
        w = self.w
        for e in w.events:
            if e[0] == "bolt" and (e[1], e[2]) not in w.visible:
                self.unseen["caster"] = ((e[1], e[2]), w.turn)
        for m in foes:
            if m.kind == "imp" and m.uid not in self.met:
                self.met.add(m.uid)
                self.unseen["summoner"] = ((m.x, m.y), w.turn)
        if self.farms:
            self.unseen.pop("summoner", None)
        for kind, (at, turn) in list(self.unseen.items()):
            if w.turn - turn > 14 or at == here or any(m.kind == kind for m in foes) or at in w.visible and _far(at, here) <= 2:
                del self.unseen[kind]

    def _use(self, i: int | None) -> bool:
        return i is not None and self.w.use_item(i)

    def _step(self, to) -> None:
        self.w.player_move(to[0] - self.w.px, to[1] - self.w.py)

    # ---- somebody is awake and near
    def _hurts(self, m) -> float:
        """What one blow of somebody's takes."""
        lo, hi = m.dmg
        d = self.w.defence if m.kind not in ("caster", "wraith", "bloat") else 0
        return sum(max(1, n - d) for n in range(lo, hi + 1)) / (hi - lo + 1)

    def _risk(self, at, foes, signs) -> float:
        """What it may cost to stand there when the others have had their turn. What has been announced counts in full."""
        f, cost, full = self.w.floor, 0.0, 1.0 / self.care
        stands = {(m.x, m.y) for m in foes}
        for m in foes:
            d = _far((m.x, m.y), at)
            k = m.kind
            if k == "scuttler":
                cost += self._hurts(m) * (0.9 if d <= 1 else 0.7 if d == 2 else 0.0)
            elif k == "bloat":
                if m.fuse and signs[m.uid]:
                    cost += full * self._hurts(m) if d <= 1 else 0.0
                elif d <= 2 and self.careful and signs[m.uid]:      # (let it swell where there is room to step away then)
                    near = _near(f)[at[1] * W + at[0]]
                    room = any(_far((m.x, m.y), (i % W, i // W)) >= 2 and (i % W, i // W) not in stands for i in near)
                    cost += 0.6 * self._hurts(m) * full if not room else -0.8 if d <= 1 else 0.0
                elif d <= 1:
                    cost += 0.3 * self._hurts(m)
            elif k in BLOWS:
                hit = self._hurts(m)
                if k == "boss1" and m.wind and signs[m.uid]:
                    x, y = m.x, m.y
                    for _ in range(5):
                        x, y = x + m.wdir[0], y + m.wdir[1]
                        if (x, y) == at:
                            cost += full * (hit + 3)
                        if not f.walkable(x, y):
                            break
                elif d <= 1:
                    raised = (m.wind if k == "brute" else m.rear) and signs[m.uid]
                    cost += full * hit if raised else 0.12 * hit
                if k == "boss2" and 2 <= d <= 7:
                    cost += 1.5
            elif k == "caster":
                if d <= 7 and dungeon.line_clear(f, m.x, m.y, *at):
                    cost += 0.27 * self._hurts(m)
            elif k == "summoner":
                cost += 0.6 if d <= 9 else 0.0
            elif d <= 1:
                cost += self._hurts(m) + (0.8 if k == "wraith" else 0.0)
            elif d == 2 and k != "wraith":
                cost += 0.12 * self._hurts(m)
        return cost

    def _worth(self, m) -> float:
        """How much is won when somebody is gone."""
        return {"scuttler": 3.0, "bloat": 2.0, "caster": 5.0, "summoner": 6.0, "imp": 2.5, "wraith": 5.0, "brute": 4.0}.get(m.kind, 4.0)

    def _fight(self, foes) -> None:
        w, rnd = self.w, self.rnd
        here = (w.px, w.py)
        near = _near(w.floor)
        taken = {(m.x, m.y) for m in w.mons if m.alive and (m.disguised or w.monster_visible(m))}
        chest = {p for p, it in w.items.items() if it.k == "chest"}
        beside = [m for m in foes if _far((m.x, m.y), here) <= 1]
        steps = [(i % W, i // W) for i in near[here[1] * W + here[0]]]
        free = [p for p in steps if p not in taken and p not in chest and p not in (w.floor.start, w.floor.exit)]
        if rnd.random() < self.slip:
            if beside and rnd.random() < 0.7:
                m = rnd.choice(beside)
                return self._step((m.x, m.y))
            return self._step(rnd.choice(free)) if free else w.wait()
        signs = {m.uid: rnd.random() < self.heed for m in foes}
        now = self._risk(here, foes, signs)
        worst = sum(m.dmg[1] for m in beside)
        crowd = sum(1 for m in foes if m.kind not in ("caster", "summoner"))
        if (w.hp <= self.low * w.max_hp or w.hp <= worst) and rnd.random() < self.mind:
            if self._use(self._slot("potion", "heal")):
                return None
            if (beside or now > 1.5) and (self._use(self._slot("scroll", "fire")) or self._use(self._slot("scroll", "teleport"))):
                return None
            if self._use(self._unknown()):
                return None
        great = any(m.kind.startswith("boss") for m in foes)
        if (crowd >= 3 or great) and self._slot("scroll", "fire") is not None and rnd.random() < 0.5 * self.mind and self._use(self._slot("scroll", "fire")):
            return None
        if great and self.boss == "sneaks" and w.stairs_known():
            path = self._path(w.floor.exit, taken)
            if path:
                return self._step(path[0])
        if w.hp <= self.low * w.max_hp and self._once(("runs", w.depth, w.turn // 40), self.runs) and self._run(foes, taken):
            return None
        lo, hi = w.atk_range
        best, act = -99.0, None
        for m in beside:
            if m.kind == "bloat" and self.careful and signs[m.uid]:
                continue                                    # (it bursts all the same: let it swell, and step away)
            kills = sum(1 for n in range(lo, hi + 1) if n >= m.hp) / (hi - lo + 1)
            done = min(1.0, (lo + hi) / 2 / m.hp)
            left = [o for o in foes if o is not m]
            cost = self._risk(here, left, signs) + (1.0 - kills) * self._risk(here, [m], signs)
            if m.kind == "bloat" and kills > 0:
                cost += kills * self._hurts(m)
            score = self._worth(m) * (0.45 * done + 0.55 * kills) + 0.6 - self.care * cost
            if score > best:
                best, act = score, (m.x, m.y)
        shooters = [m for m in foes if m.kind == "caster" or m.kind == "summoner" and not self.farms]
        to = self._way(foes, taken, chest, crowd, shooters)
        for p in [here, *free]:
            cost = self._risk(p, foes, signs)
            score = -self.care * cost
            if to is not None and p == to:
                score += 1.0
            if p != here:
                score -= 0.15
            if crowd >= 2:
                score -= 0.12 * self.care * sum(1 for i in near[p[1] * W + p[0]] if (i % W, i // W) not in taken)
            if score > best:
                best, act = score, p
        if act is None or act == here:
            w.wait()
        else:
            self._step(act)
        return None

    def _way(self, foes, taken, chest, crowd, shooters):
        """Which step is wanted, whatever it costs: to somebody who shoots, into a passage, or to whoever does not come."""
        w = self.w
        here = (w.px, w.py)
        if crowd >= 2 and "summoner" not in self.unseen and self._once(("narrow", w.depth, w.turn // 25), self.narrow):
            spot = self._passage(taken, chest)
            if spot is not None:
                return spot if spot != here else None
        if shooters:
            m = min(shooters, key=lambda m: _far((m.x, m.y), here))
            path = self._path((m.x, m.y), taken - {(m.x, m.y)} | chest)
            return path[0] if path else None
        if self.unseen and not any(_far((m.x, m.y), here) <= 1 for m in foes):
            at = next(iter(self.unseen.values()))[0]
            path = self._path(at, taken - {at} | chest) or self._path_near(at, taken | chest)
            return path[0] if path else None
        if not foes:
            return None
        m = min(foes, key=lambda m: _far((m.x, m.y), here))
        d = _far((m.x, m.y), here)
        if d <= 2:                                     # (it comes by itself, and whoever waits strikes first)
            return None
        path = self._path((m.x, m.y), taken - {(m.x, m.y)} | chest)
        return path[0] if path else None

    def _path_near(self, at, stop) -> list:
        """As close to a place in the dark as the known tiles lead."""
        w = self.w
        near, seen = _near(w.floor), w.explored
        start = w.py * W + w.px
        no = {y * W + x for x, y in stop} | {t[1] * W + t[0] for t in (w.floor.start, w.floor.exit)}
        prev, row, best = {start: -1}, [start], (_far(at, (w.px, w.py)), 0, start)
        for n in range(1, 16):
            nxt = []
            for i in row:
                for j in near[i]:
                    if j not in prev and seen[j] and j not in no:
                        prev[j] = i
                        nxt.append(j)
                        best = min(best, (_far(at, (j % W, j // W)), n, j))
            row = nxt
        return self._back(prev, best[2], start)

    def _passage(self, taken, chest):
        """The next step to the nearest place where few can get at you, or here."""
        w = self.w
        near = _near(w.floor)
        start = w.py * W + w.px
        if len(near[start]) <= 3:
            return (w.px, w.py)
        prev, row, stop = {start: -1}, [start], {y * W + x for x, y in taken | chest}
        for _ in range(6):
            nxt = []
            for i in row:
                for j in near[i]:
                    if j in prev or j in stop or not w.explored[j]:
                        continue
                    prev[j] = i
                    if len(near[j]) <= 3 and w.floor.tiles[j] == dungeon.FLOOR:
                        while prev[j] != start:
                            j = prev[j]
                        return j % W, j // W
                    nxt.append(j)
            row = nxt
        return None

    def _run(self, foes, taken) -> bool:
        """Off to stairs you know, if it can be done: nobody comes after you."""
        w = self.w
        ends = []
        if w.stairs_known() and w.depth + 1 not in (5, 10):
            ends.append(w.floor.exit)
        if w.depth in (5, 10):
            ends.append(w.floor.start)
            if w.stairs_known():
                ends.append(w.floor.exit)
        best = None
        for end in ends:
            path = self._path(end, taken)
            if path and len(path) <= 25 and (best is None or len(path) < len(best)):
                best = path
        if best is None:
            return False
        self._step(best[0])
        return True

    # ---- nobody is after you
    def _path(self, goal, stop=frozenset()) -> list:
        """The shortest way over tiles you know."""
        w = self.w
        near, seen = _near(w.floor), w.explored
        start, end = w.py * W + w.px, goal[1] * W + goal[0]
        no = {y * W + x for x, y in stop} | {t[1] * W + t[0] for t in (w.floor.start, w.floor.exit)}
        no.discard(end)
        prev, row = {start: -1}, [start]
        while row and end not in prev:
            nxt = []
            for i in row:
                for j in near[i]:
                    if j not in prev and seen[j] and j not in no:
                        prev[j] = i
                        nxt.append(j)
            row = nxt
        if end not in prev:
            return []
        out = []
        while end != start:
            out.append((end % W, end // W))
            end = prev[end]
        return out[::-1]

    def _wants(self, it) -> bool:
        """Whether something that lies about is worth a walk."""
        w = self.w
        if it.k == "oil":
            return w.oil <= data.OIL_MAX - (0.4 * data.OIL_FLASK if self.careful else 6.0)
        if it.k == "chest":
            return w.depth < 3 or w.hp >= 0.5 * w.max_hp or not self.careful
        if it.k in ("weapon", "armour"):
            return it.d["tier"] > (w.weapon if it.k == "weapon" else w.armour)["tier"]
        if it.k == "potion":
            if it.d["id"] in w.known and it.d["id"] in ("poison", "murk"):
                return False
            return len(w.inv) < data.INV_SLOTS
        if it.k == "scroll":
            return len(w.inv) < data.INV_SLOTS
        return True

    def _edge(self, x: int, y: int) -> bool:
        """Whether something beside a tile is not known yet."""
        seen = self.w.explored
        return any(not seen[(y + b) * W + x + a] for a, b in DIRS if 0 <= x + a < W and 0 <= y + b < H)

    def _next(self, taken, dive: bool) -> tuple | None:
        """What to go to next: (what, path). Oil if the light is getting short, then whatever lies near, then where the most is
        still dark for the way there, and what lies further off when nothing much is dark any more."""
        w = self.w
        near, items = _near(w.floor), w.items
        dark = 1 - np.frombuffer(bytes(w.explored), np.uint8).reshape(H, W).astype(int)
        edge, gain = _around(dark, 1), _around(dark, max(2, min(5, int(w.light_radius() - 1))))
        start = w.py * W + w.px
        no = {y * W + x for x, y in taken} | {t[1] * W + t[0] for t in (w.floor.start, w.floor.exit)}
        mimics = {m.y * W + m.x for m in w.mons if m.alive and m.disguised}
        brave = w.hp >= 0.5 * w.max_hp or not self.careful
        prev, row, n, find, oil, best = {start: -1}, [start], 0, None, None, (0.0, 0)
        known = w.explored
        while row:
            nxt = []
            for i in row:
                x, y = i % W, i // W
                it = items.get((x, y))
                if i != start:
                    if i in mimics or it is not None and it.k == "chest":
                        if find is None and brave and (not dive or n <= 3):
                            find = (n, i)
                        continue                                # (nobody walks through a chest)
                    if it is not None and self._wants(it) and (not dive or n <= 3 or it.k == "oil" and w.light_turns < 60):
                        if it.k == "oil" and oil is None:
                            oil = (n, i)
                        find = find or (n, i)
                    if edge[i]:
                        best = max(best, (gain[i] / (n + 4.0), i))
                for j in near[i]:
                    if j not in prev and known[j] and j not in no:
                        prev[j] = i
                        nxt.append(j)
            row, n = nxt, n + 1
        if oil is not None and w.light_turns < oil[0] + 45:
            return "find", self._back(prev, oil[1], start)
        if find is not None and (find[0] <= 12 or best[0] < 0.6):
            return "find", self._back(prev, find[1], start)
        if best[1] and (best[0] >= 0.35 or not w.stairs_known()):
            return "edge", self._back(prev, best[1], start)
        return ("find", self._back(prev, find[1], start)) if find is not None else None

    @staticmethod
    def _back(prev, i, start) -> list:
        out = []
        while i != start:
            out.append((i % W, i // W))
            i = prev[i]
        return out[::-1]

    def _calm(self, foes) -> None:
        w, rnd = self.w, self.rnd
        here = (w.px, w.py)
        taken = {(m.x, m.y) for m in foes}
        it = w.items.get(here)
        if it is not None and it.k not in ("gold", "oil", "chest") and self._wants(it) and w.pickup():
            return None
        for i, own in enumerate(w.inv):                         # what is always good is taken at once
            if own["k"] == "potion" and own["id"] in w.known and own["id"] in ("vigor", "might"):
                return self._use(i)
        well = w.hp >= 0.7 * w.max_hp
        i = self._unknown()
        if i is not None and well and not foes and self._once(("try", w.depth, id(w.inv[i])), self.tries):
            return self._use(i)
        if len(w.inv) >= data.INV_SLOTS:                        # no room: whatever is of least use goes
            for i, own in enumerate(w.inv):
                if own["k"] in ("weapon", "armour") or own["k"] == "potion" and own["id"] in w.known and own["id"] in ("poison", "murk"):
                    w.drop_item(i)
                    break
        flasks = self._flasks()
        light = w.light_turns + 80 * flasks
        ahead = w.depth + 1 in (5, 10) and self.goal == "down"
        rest = max(self.rest, 0.8 if self.careful else 0.0) if ahead else self.rest
        if w.hp < rest * w.max_hp and light > self.light and not foes and (w.light_turns > 70 or w.oil > 0 and not flasks):
            return w.wait()
        if w.hp <= w.max_hp - 18 and w.hp < 0.5 * w.max_hp and light <= self.light and rnd.random() < 0.3 * self.mind and self._use(self._slot("potion", "heal")):
            return None
        if self._slot("scroll", "map") is not None and not w.stairs_known() and rnd.random() < 0.2 * self.mind:
            return self._use(self._slot("scroll", "map"))
        asleep = [m for m in foes if not m.awake and self._takes_on(m)]
        if asleep and not self.path:
            m = min(asleep, key=lambda m: _far((m.x, m.y), here))
            path = self._path((m.x, m.y), taken - {(m.x, m.y)})
            if path:
                return self._step(path[0])
        # where to: what lies about, then what is not known yet, then down
        stop = taken | {p for p in ((m.x + a, m.y + b) for m in foes for a, b in DIRS) if p != here} if foes else taken
        if self.path and (self.path[0] in taken or _far(self.path[0], here) != 1 or self.goal == "edge" and not self._edge(*self.path[-1])):
            self.path = []
        if not self.path:
            self._plan(stop, taken, light)
        if not self.path:
            return w.wait()
        to = self.path.pop(0)
        return self._step(to)

    def _takes_on(self, m) -> bool:
        """Whether somebody who sleeps is struck, or left alone."""
        w = self.w
        if m.kind.startswith("boss"):
            if self.boss == "able":
                return w.hp >= 0.8 * w.max_hp and self._slot("potion", "heal") is not None or not self.careful
            return self.boss == "fights"
        if self.way == "dives" or m.kind == "bloat" and self.careful:
            return False
        return w.hp >= 0.45 * w.max_hp or not self.careful

    def _plan(self, stop, taken, light) -> None:
        w = self.w
        down = self._path(w.floor.exit, taken) if w.stairs_known() else []
        dive = self.way == "dives" or self._once(("hurry", w.depth), self.hurry)
        enough = bool(down) and (dive or light < len(down) + self.keep)
        if not enough and not self.done:
            for no in (stop, taken):
                got = self._next(no, dive)
                if got is not None:
                    self.goal, self.path = got[0], got[1]
                    return
            self.done = True
        self.goal, self.path = "down", down
        if not down:
            got = self._next(taken, False)
            self.path = got[1] if got is not None else []


# ---------------------------------------------------------------- a run
def play(kind, seed: int, longest: int = LONGEST, **more) -> dict:
    """One run from the first floor on, and what is to be told of it."""
    w = World(seed)
    p = Player(w, kind, seed, **more)
    floors: dict = {}
    trophies: dict = {}
    boss: dict = {}
    r = dict(kind=kind, seed=seed, more=more, floors=floors, trophies=trophies, boss=boss, drunk={}, bolts=0, unseen=0, imps=0, low=None)
    stuck = 0
    while w.alive and not w.won and w.turn < longest:
        d = w.depth
        f = floors.get(d)
        if f is None:
            f = floors[d] = dict(hp=w.hp, most=w.max_hp, oil=w.oil, weapon=w.weapon["tier"], armour=w.armour["tier"], pack=len(w.inv), turn=w.turn, walk=0, fight=0, rest=0,
                                 dark=0, flasks=0, lost=0)
        turn, hurt, at, oil, n = w.turn, w.damage_taken, (w.px, w.py), w.oil, len(w.events)
        near = any(m.awake and w.monster_visible(m) for m in w.mons)
        great = next((m for m in w.mons if m.kind.startswith("boss")), None)
        if great is not None and great.awake and d not in boss:
            boss[d] = dict(turn=turn, hp=w.hp, hurt=hurt, how="ended there")
        if stuck > 4:                       # (nothing that takes time could be done)
            w.wait()
        else:
            p()
        del w.events[:n]                    # (what has just happened stays: that is what one hears and sees)
        for e in w.events:
            if e[0] == "pickup" and e[3] == "oil":
                f["flasks"] += 1
            elif e[0] == "drink":
                r["drunk"][e[1]] = r["drunk"].get(e[1], 0) + 1
            elif e[0] == "bolt":
                r["bolts"] += 1
                r["unseen"] += (e[1], e[2]) not in w.visible
            elif e[0] == "reveal":
                trophies.setdefault("too_good", w.turn)
            elif e[0] == "boss_dead":
                if d == 5:
                    trophies.setdefault("warden_felled", w.turn)
                b = boss.setdefault(d, dict(turn=turn, hp=w.hp, hurt=hurt))
                b |= dict(how="felled", took=w.turn - b["turn"], cost=w.damage_taken - b["hurt"])
        if w.turn > turn:
            f["fight" if near else "rest" if at == (w.px, w.py) else "walk"] += w.turn - turn
            f["dark"] += oil <= 0
            f["lost"] += w.damage_taken - hurt
            stuck = 0
        else:
            stuck += 1
            p.path = []
        if r["low"] is None and w.oil <= data.WARN_OIL:
            r["low"] = w.turn
        for name, on in (("going_down", w.max_depth >= 2), ("halfway", w.max_depth >= 5), ("out_of_the_dark", w.won)):
            if on:
                trophies.setdefault(name, w.turn)
    for d, b in boss.items():
        if b["how"] == "ended there" and (w.max_depth > d or w.won):
            b["how"] = "passed"
    score = getattr(w, "score", w.score_depth * 1000 + w.gold + 50 * w.kills)          # (before the Playtest the game itself added it up)
    return r | dict(depth=w.max_depth, won=w.won, alive=w.alive, turns=w.turn, score=score, gold=w.gold, kills=w.kills, bosses=getattr(w, "bosses", 0), imps=w.kills_by.get("imp", 0),
                    paid=0 if hasattr(w, "bosses") else 50 * w.kills_by.get("imp", 0),
                    by="" if w.alive else w.last_hit_by, hurt=dict(w.hurt_by), felled=dict(w.kills_by), most=w.max_hp, might=w.might)


def empty(seed: int, depth: int, oil: float) -> dict:
    """A floor with nobody on it, seen as far as an expert looks at it, with the light held where it is: what it costs and what it gives."""
    w = World(seed)
    if depth > 1:
        w.descend_to(depth)
    begun, there, got = w.turn, sum(1 for it in w.items.values() if it.k == "oil"), 0
    p = Player(w, "expert", seed)
    for _ in range(2500):
        w.mons, w.mon_at, w.oil = [], {}, oil
        w.max_hp = w.hp = 500
        n = len(w.events)
        p()
        del w.events[:n]
        got += sum(1 for e in w.events if e[0] == "pickup" and e[3] == "oil")
        if w.depth != depth or w.won:
            break
    return dict(depth=depth, turns=w.turn - begun, there=there, got=got)


# ---------------------------------------------------------------- the report
SKILLS = (0.0, 0.25, 0.5, 0.75, 1.0)
WAYS = {"as they do": {}, "dives": dict(way="dives"), "never rests": dict(rest=0.0), "rests until well": dict(rest=0.95, light=60),
        "tries no potion": dict(tries=0.0), "tries every potion": dict(tries=1.0), "leaves the caller to its imps": dict(farms=True)}
BOSS = {"when able": {}, "always": dict(boss="fights"), "never": dict(boss="sneaks")}
NAMES = {"the dark": "The dark", "a Glim Mage": "Glim Mage", "an Imp": "Imp", "an exploding Powder Keg": "Powder Keg", "a Mimic": "Mimic", "a Pale Wraith": "Pale Wraith",
         "a Moss Brute": "Moss Brute", "a Gloomling": "Gloomling", "a Scuttler": "Scuttler", "a Hollow Caller": "Hollow Caller", "the Warden of the Hollow": "Warden",
         "the Lantern Eater": "Lantern Eater", "poison": "Poison"}
TROPHIES = {"going_down": "Going down", "halfway": "Deeper still", "warden_felled": "Warden felled", "out_of_the_dark": "Out of the dark", "too_good": "Too good to be true"}


def _spread(xs, form="{:,.0f}") -> str:
    """One in ten, the middle one, and nine in ten."""
    xs = list(xs)
    cuts = statistics.quantiles(xs, n=10, method="inclusive") if len(xs) > 1 else [xs[0]] * 9
    return " / ".join(form.format(cuts[i]) for i in (0, 4, 8))


def _mid(xs, form="{:,.0f}") -> str:
    xs = list(xs)
    return form.format(statistics.median(xs)) if xs else "-"


def _share(n: float, of: float) -> str:
    return f"{n / of:.0%}" if of else "-"


def _part(rs, test) -> str:
    return _share(sum(1 for r in rs if test(r)), len(rs))


def _mean(xs, form="{:.0f}") -> str:
    xs = list(xs)
    return form.format(statistics.mean(xs)) if xs else "-"


def _table(head, rows) -> str:
    return "\n".join("| " + " | ".join(str(x) for x in row) + " |" for row in (head, ["---"] * len(head), *rows)) + "\n"


def plan(args) -> dict:
    """What has to be played for each part: (kind, seed, more) by part and by what it is called there."""
    n, few = args.runs, max(4, args.runs * 3 // 5)
    parts = {
        "goes": {p: [(p, s, {}) for s in range(n)] for p in PLAYERS},
        "skill": {k: [(k, s, {}) for s in range(n)] for k in SKILLS},
        "ways": {(p, name): [(p, s, m) for s in range(few)] for p in ("expert", "novice") for name, m in WAYS.items()},
        "bosses": {(p, name): [(p, s, m) for s in range(n)] for p in PLAYERS for name, m in BOSS.items()},
        "light": {(oil, d): [("empty", s, dict(depth=d, oil=oil)) for s in range(max(4, n // 4))] for oil in (100.0, 50.0) for d in range(1, data.MAX_DEPTH + 1)},
        "days": {d: [("average", 90000 + d, dict(dice=i)) for i in range(max(4, n // 8))] for d in range(12)},
    }
    only = args.only.split(",") if args.only else PARTS
    return {k: v for k, v in parts.items() if k in only}


def _job(job) -> dict:
    kind, seed, more = json.loads(job)
    if kind == "empty":
        return empty(seed, more["depth"], more["oil"])
    if "dice" in more:
        return play(kind, seed, dice=more["dice"] + 1)
    return play(kind, seed, **more)


def _key(kind, seed, more) -> str:
    """Two jobs that come to the same run are played once."""
    return json.dumps([{0.0: "novice", 1.0: "expert"}.get(kind, kind), seed, {k: v for k, v in sorted(more.items()) if (k, v) != ("boss", "able")}])


def measure(args) -> dict:
    todo = plan(args)
    jobs = list(dict.fromkeys(_key(*job) for names in todo.values() for js in names.values() for job in js))
    jobs.sort(key=lambda j: (j.startswith('["empty"'), j.startswith('["novice"')))      # (the long ones first)
    with ProcessPoolExecutor(args.jobs) as ex:
        done = dict(zip(jobs, ex.map(_job, jobs, chunksize=2), strict=True))
    return {part: {name: [done[_key(*job)] for job in js] for name, js in names.items()} for part, names in todo.items()}


def report(res: dict, args) -> str:
    out = ["# Ember Depths playtest measurements\n",
           "Written by `tools/ember_depths_playtest.py`. The players are made up: see the file for what each one sees, thinks of and forgets.\n",
           "Three numbers in a cell are one in ten / the middle one / nine in ten.\n"]
    floors = range(1, data.MAX_DEPTH + 1)
    if "goes" in res:
        g = res["goes"]
        out.append("## How far they get\n")
        out.append(_table(["Player", "Runs", "Deepest floor", "Out alive", "Turns", "Score", "of it for depth", "for bosses", "for gold", "for kills", "for imps", "Still going"], [
            [p, len(rs), _spread(r["depth"] for r in rs), _part(rs, lambda r: r["won"]), _spread(r["turns"] for r in rs), _spread(r["score"] for r in rs),
             *(_share(sum(x(r) for r in rs), sum(r["score"] for r in rs)) for x in (
                 lambda r: 1000 * (r["depth"] + r["won"]), lambda r: 1000 * r["bosses"], lambda r: r["gold"], lambda r: 50 * r["kills"] - _imps(r), _imps)),
             _part(rs, lambda r: r["alive"] and not r["won"])] for p, rs in g.items()]))
        out.append("### Who reaches which floor\n")
        out.append(_table(["Player", *floors, "Out"], [[p, *(_part(rs, lambda r, d=d: r["depth"] >= d) for d in floors), _part(rs, lambda r: r["won"])] for p, rs in g.items()]))
        out.append("### What ends their runs, and what their health goes to\n")
        who = sorted(NAMES, key=lambda n: -sum(r["hurt"].get(n, 0) for rs in g.values() for r in rs))
        rows = []
        for p, rs in g.items():
            ends, hurt = Counter(r["by"] for r in rs if r["by"]), Counter()
            for r in rs:
                hurt.update(r["hurt"])
            rows.append([p, "ends", *(_share(ends[n], sum(ends.values())) for n in who)])
            rows.append([p, "health", *(_share(hurt[n], sum(hurt.values())) for n in who)])
        out.append(_table(["Player", "Share of", *(NAMES[n] for n in who)], rows))
        for p, rs in g.items():
            out.append(f"### Floor by floor: {p}\n")
            out.append(_table(["Floor", "Came there", "Health", "Oil", "Weapon", "Armour", "Turns walked", "fought", "rested", "without light", "Flasks taken", "Health lost"], [
                [d, len(fs), *(_mean(100 * f["hp"] / f["most"] for f in fs) + " %" if k == "hp" else _mean((f[k] for f in fs), form) for k, form in (
                    ("hp", ""), ("oil", "{:.0f}"), ("weapon", "{:.1f}"), ("armour", "{:.1f}"), ("walk", "{:.0f}"), ("fight", "{:.0f}"), ("rest", "{:.0f}"), ("dark", "{:.0f}"),
                    ("flasks", "{:.1f}"), ("lost", "{:.0f}")))] for d in floors if (fs := [r["floors"][d] for r in rs if d in r["floors"]])]))
        out.append("### Bolts\n")
        out.append(_table(["Player", "Bolts a run", "from somebody not to be seen"], [
            [p, _mean((r["bolts"] for r in rs), "{:.1f}"), _share(sum(r["unseen"] for r in rs), sum(r["bolts"] for r in rs))] for p, rs in g.items()]))
        out.append("### Trophies\n\nHow many runs win each, and after how many turns in the middle.\n")
        out.append(_table(["Player", *TROPHIES.values()], [[p, *(_won(rs, t) for t in TROPHIES)] for p, rs in g.items()]))
    if "skill" in res:
        out.append("## From a novice (0) to an expert (1)\n")
        out.append(_table(["Skill", "Deepest floor", "Out alive", "Turns", "Score"], [
            [k, _mean((r["depth"] for r in rs), "{:.1f}"), _part(rs, lambda r: r["won"]), _mid(r["turns"] for r in rs), _spread(r["score"] for r in rs)] for k, rs in res["skill"].items()]))
    if "ways" in res:
        out.append("## Ways to play\n")
        out.append(_table(["Player", "Way", "Deepest floor", "Out alive", "Turns", "without light", "Score", "for imps"], [
            [p, name, _mean((r["depth"] for r in rs), "{:.1f}"), _part(rs, lambda r: r["won"]), _mid(r["turns"] for r in rs), _mean(sum(f["dark"] for f in r["floors"].values()) for r in rs),
             _spread(r["score"] for r in rs), _share(sum(_imps(r) for r in rs), sum(r["score"] for r in rs))] for (p, name), rs in res["ways"].items()]))
    if "bosses" in res:
        out.append("## The bosses\n\nOf those who woke them.\n")
        rows = []
        for (p, name), rs in res["bosses"].items():
            for d, who in ((5, "Warden"), (10, "Lantern Eater")):
                bs = [b for r in rs if (b := r["boss"].get(d))]
                there = sum(1 for r in rs if r["depth"] >= d)
                felled = [b for b in bs if b["how"] == "felled"]
                rows.append([p, name, who, there, _share(len(bs), there), _share(len(felled), len(bs)), _share(sum(b["how"] == "passed" for b in bs), len(bs)),
                             _share(sum(b["how"] == "ended there" for b in bs), len(bs)), _mid(b["took"] for b in felled), _mid(b["cost"] for b in felled), _part(rs, lambda r: r["won"]), _spread(r["score"] for r in rs)])
        out.append(_table(["Player", "Fights", "Boss", "Came there", "Woke it", "Felled", "Got past", "Ended there", "Turns", "Health", "Out alive", "Score"], rows))
    if "light" in res:
        out.append(f"## What a floor costs in light\n\nFloors with nobody on them. A flask burns for {data.OIL_FLASK / data.OIL_PER_TURN:.0f} turns.\n")
        out.append(_table(["Floor", "Flasks there", "Turns to see it, bright", "with half the light", "Flasks taken then", "worth, in turns"], [
            [d, _mean((r["there"] for r in a), "{:.1f}"), _spread(r["turns"] for r in a), _spread(r["turns"] for r in b), _mean((r["got"] for r in b), "{:.1f}"),
             _mean(r["got"] * data.OIL_FLASK / data.OIL_PER_TURN for r in b)] for d in floors for a, b in [(res["light"][100.0, d], res["light"][50.0, d])]]))
    if "days" in res:
        out.append("## Daily challenges\n\nTwelve days, each met by several average players.\n")
        days = list(res["days"].values())
        means = [statistics.mean(r["depth"] for r in rs) for rs in days]
        out.append(_table(["Players a day", "Average floor, worst to best day", "Between days", "Within a day"], [
            [len(days[0]), f"{min(means):.1f} to {max(means):.1f}", f"{statistics.stdev(means):.1f}", f"{statistics.mean(statistics.stdev(r['depth'] for r in rs) for rs in days):.1f}"]]))
    return "\n".join(out)


def _imps(r) -> int:
    """How much of a score is for imps. (They have been worth nothing since the Playtest.)"""
    return r["paid"]


def _won(rs, t) -> str:
    turns = [r["trophies"][t] for r in rs if t in r["trophies"]]
    return f"{_share(len(turns), len(rs))} ({statistics.median(turns):,.0f})" if turns else "-"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=100, help="runs of each player (fewer for some parts)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--only", help=f"parts to measure, of {', '.join(PARTS)}")
    ap.add_argument("--out", help="write the report here as well")
    args = ap.parse_args(argv)
    begun = time.time()
    text = report(measure(args), args)
    print(text)
    print(f"({time.time() - begun:.0f} s)", file=sys.stderr)
    if args.out:
        Path(args.out).write_text(text.rstrip() + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

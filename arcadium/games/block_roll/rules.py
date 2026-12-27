"""Pure puzzle rules for Tumble Block (no pygame): level parsing, moves and a breadth-first solver.

The game and the throwaway level checks share this module so what the player can do is exactly
what the solver explored.

State tuples
    merged block : (0, x, z, o, mask)        o = 0 upright, 1 lying along x, 2 lying along z
    split cubes  : (1, ax, az, bx, bz, mask) two 1x1x1 cubes, a and b
``mask`` has bit g set when bridge group g (0-based) is currently extended.
"""

from __future__ import annotations

import textwrap
from collections import deque

# Roll directions in grid space: x to the right, z away from a viewer at yaw 0.
DIRS = ((0, 1), (0, -1), (-1, 0), (1, 0))
UP, DOWN, LEFT, RIGHT = range(4)

NORMAL, FRAGILE, GOAL, TELE, SOFT, HARD, BRIDGE = range(7)
STAND, LIE_X, LIE_Z = range(3)

_SWITCH_SOFT = "abc"
_SWITCH_HARD = "ABC"
_BRIDGE = "123"


class Level:
    """A parsed level: ``tiles`` maps (x, z) -> (kind, group)."""

    def __init__(self, name, grid, world=0, open_groups=(), note="", lake=0):
        rows = textwrap.dedent(grid).strip("\n").split("\n")
        width = max(len(r) for r in rows)
        self.name = name
        self.world = world
        self.note = note
        self.lake = lake                    # what its surroundings are made from: they stay with it wherever it comes
        self.height = len(rows)
        self.width = width
        self.tiles: dict[tuple[int, int], tuple[int, int]] = {}
        self.start = None
        self.cube_spawn: list[tuple[int, int]] = []
        for r, row in enumerate(rows):
            z = len(rows) - 1 - r
            for x, ch in enumerate(row.ljust(width)):
                t = self._kind(ch)
                if t is None:
                    continue
                self.tiles[(x, z)] = t
                if ch == "S":
                    self.start = (x, z)
                elif ch in "pq":
                    self.cube_spawn.append((x, z))
        self.cube_spawn.sort()
        self.goal = next(c for c, t in self.tiles.items() if t[0] == GOAL)
        self.groups = sorted({g for k, g in self.tiles.values() if k in (SOFT, HARD, BRIDGE)})
        self.start_mask = sum(1 << g for g in open_groups)
        self.has_tele = any(t[0] == TELE for t in self.tiles.values())

    @staticmethod
    def _kind(ch):
        if ch in ".  ":
            return None
        if ch in "#Spq":
            return (NORMAL, 0)
        if ch == "f":
            return (FRAGILE, 0)
        if ch == "G":
            return (GOAL, 0)
        if ch == "T":
            return (TELE, 0)
        if ch in _SWITCH_SOFT:
            return (SOFT, _SWITCH_SOFT.index(ch))
        if ch in _SWITCH_HARD:
            return (HARD, _SWITCH_HARD.index(ch))
        if ch in _BRIDGE:
            return (BRIDGE, _BRIDGE.index(ch))
        raise ValueError(f"bad tile character {ch!r}")

    # ------------------------------------------------------------------ queries
    def initial(self):
        return (0, self.start[0], self.start[1], STAND, self.start_mask)

    def has_floor(self, cell, mask):
        t = self.tiles.get(cell)
        if t is None:
            return False
        return t[0] != BRIDGE or bool(mask >> t[1] & 1)


def cells(state):
    """Grid cells occupied by the state (one or two)."""
    if state[0] == 0:
        _, x, z, o, _m = state
        if o == STAND:
            return ((x, z),)
        return ((x, z), (x + 1, z)) if o == LIE_X else ((x, z), (x, z + 1))
    return ((state[1], state[2]), (state[3], state[4]))


def mask_of(state):
    return state[-1]


class Result:
    """Outcome of one move."""

    __slots__ = ("state", "fell", "why", "toggled", "split", "merged", "won", "d", "cube")

    def __init__(self, state, d, cube):
        self.state = state
        self.d = d
        self.cube = cube
        self.fell = False
        self.why = ""
        self.toggled: list[int] = []
        self.split = False
        self.merged = False
        self.won = False


def _roll_block(x, z, o, d):
    dx, dz = DIRS[d]
    if o == STAND:
        if dx > 0:
            return x + 1, z, LIE_X
        if dx < 0:
            return x - 2, z, LIE_X
        if dz > 0:
            return x, z + 1, LIE_Z
        return x, z - 2, LIE_Z
    if o == LIE_X:
        if dx > 0:
            return x + 2, z, STAND
        if dx < 0:
            return x - 1, z, STAND
        return x, z + dz, LIE_X
    if dz > 0:
        return x, z + 2, STAND
    if dz < 0:
        return x, z - 1, STAND
    return x + dx, z, LIE_Z


def step(level: Level, state, d: int, cube: int = 0):
    """Apply a roll in direction ``d`` (``cube`` picks which cube when split).

    Returns a Result, or None when the move is blocked (a cube rolling into the other one).
    """
    res = Result(state, d, cube if state[0] == 1 else None)
    dx, dz = DIRS[d]
    mask = state[-1]
    if state[0] == 0:
        x, z, o = _roll_block(state[1], state[2], state[3], d)
        new = (0, x, z, o, mask)
    else:
        a, b = (state[1], state[2]), (state[3], state[4])
        if cube == 0:
            a = (a[0] + dx, a[1] + dz)
            if a == b:
                return None
        else:
            b = (b[0] + dx, b[1] + dz)
            if a == b:
                return None
        new = (1, a[0], a[1], b[0], b[1], mask)
    res.state = new
    if not _supported(level, new, res):
        return res
    # switches: soft on any contact, hard only under the full upright block
    upright = new[0] == 0 and new[3] == STAND
    covered = cells(new) if new[0] == 0 else (cells(new)[cube],)
    for c in covered:
        k, g = level.tiles[c]
        if k == SOFT or (k == HARD and upright):
            mask ^= 1 << g
            res.toggled.append(g)
    if res.toggled:
        new = new[:-1] + (mask,)
        res.state = new
        if not _supported(level, new, res):
            return res
    if new[0] == 0 and upright:
        k = level.tiles[(new[1], new[2])][0]
        if k == TELE and len(level.cube_spawn) == 2:
            (ax, az), (bx, bz) = level.cube_spawn
            res.state = (1, ax, az, bx, bz, mask)
            res.split = True
            return res
        if k == GOAL:
            res.won = True
            return res
    if new[0] == 1 and abs(new[1] - new[3]) + abs(new[2] - new[4]) == 1:
        x, z = min(new[1], new[3]), min(new[2], new[4])
        res.state = (0, x, z, LIE_X if new[2] == new[4] else LIE_Z, mask)
        res.merged = True
    return res


def _supported(level, state, res) -> bool:
    mask = state[-1]
    for c in cells(state):
        if not level.has_floor(c, mask):
            res.fell = True
            res.why = "void"
            return False
    if state[0] == 0 and state[3] == STAND and level.tiles[(state[1], state[2])][0] == FRAGILE:
        res.fell = True
        res.why = "fragile"
        return False
    return True


def _norm(state):
    return state


def solve(level: Level, state=None, limit: int = 400_000):
    """Shortest move list from ``state`` to the goal as [(cube, dir), ...], or None.

    Cube choice is part of the move, so the same list works for a player who switches cubes freely.
    """
    start = state or level.initial()
    seen = {start: None}
    queue = deque([start])
    while queue and len(seen) < limit:
        s = queue.popleft()
        for cube in ((0,) if s[0] == 0 else (0, 1)):
            for d in range(4):
                r = step(level, s, d, cube)
                if r is None or r.fell:
                    continue
                if r.won:
                    path = [(None if s[0] == 0 else cube, d)]
                    cur = s
                    while seen[cur] is not None:
                        prev, mv = seen[cur]
                        path.append(mv)
                        cur = prev
                    path.reverse()
                    return path
                if r.state not in seen:
                    seen[r.state] = (s, (None if s[0] == 0 else cube, d))
                    queue.append(r.state)
    return None


def ways_home(level: Level) -> dict:
    """The fewest moves home from every state one can get into (one with no way home is left out; no level has any)."""
    start = level.initial()
    before: dict = {start: []}                          # state -> those it can be come to from
    left: dict = {}
    queue = deque([start])
    while queue:
        s = queue.popleft()
        for cube in ((0,) if s[0] == 0 else (0, 1)):
            for d in range(4):
                r = step(level, s, d, cube)
                if r is None or r.fell:
                    continue
                if r.won:
                    left[s] = 1
                    continue
                if r.state not in before:
                    before[r.state] = []
                    queue.append(r.state)
                before[r.state].append(s)
    queue = deque(left)
    while queue:
        s = queue.popleft()
        for b in before[s]:
            if b not in left:
                left[b] = left[s] + 1
                queue.append(b)
    return left

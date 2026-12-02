"""Pure grid logic for Crate Courier: parsing, walking and an incremental push solver.

Cells are flat indexes ``y * w + x`` on a grid padded by one wall cell, so
neighbour lookups never need bounds checks.
"""

from __future__ import annotations

import heapq
import time
from collections import deque

# up, down, left, right: the index doubles as the courier's facing
DIRS = ((0, -1), (0, 1), (-1, 0), (1, 0))
LETTERS = "udlr"


class Level:
    """A parsed warehouse. ``wall`` blocks movement, ``shown`` marks walls worth drawing."""

    def __init__(self, rows):
        rows = [r.rstrip("\n") for r in rows]
        self.w = max(len(r) for r in rows) + 2
        self.h = len(rows) + 2
        n = self.w * self.h
        self.wall = bytearray([1]) * n
        self.floor = bytearray(n)
        goals, crates, player = set(), set(), None
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                i = (y + 1) * self.w + x + 1
                if ch == "#":
                    continue
                self.wall[i] = 0
                if ch in ".*+":
                    goals.add(i)
                if ch in "$*":
                    crates.add(i)
                if ch in "@+":
                    player = i
        if player is None or len(goals) != len(crates):
            raise ValueError("level needs one player and as many crates as goals")
        # Floor outside the reachable room is just void: treat it as solid and do not draw it.
        seen = {player}
        todo = [player]
        while todo:
            c = todo.pop()
            for dx, dy in DIRS:
                nb = c + dy * self.w + dx
                if not self.wall[nb] and nb not in seen:
                    seen.add(nb)
                    todo.append(nb)
        for i in range(n):
            if not self.wall[i] and i not in seen:
                self.wall[i] = 1
        for i in seen:
            self.floor[i] = 1
        self.goals = frozenset(goals)
        self.crates = tuple(sorted(crates))
        self.player = player
        self.shown = bytearray(n)
        for i in range(n):
            if self.wall[i]:
                x, y = i % self.w, i // self.w
                for oy in (-1, 0, 1):
                    for ox in (-1, 0, 1):
                        j = (y + oy) * self.w + x + ox
                        if 0 <= j < n and self.floor[j]:
                            self.shown[i] = 1
        self.push_dist = self._push_distances()

    def xy(self, i):
        return i % self.w, i // self.w

    def _push_distances(self):
        """Fewest pushes needed to bring a lone crate from each cell to any goal (None = dead square)."""
        w = self.w
        dist = [None] * (self.w * self.h)
        todo = deque()
        for g in self.goals:
            dist[g] = 0
            todo.append(g)
        while todo:
            x = todo.popleft()
            for dx, dy in DIRS:
                d = dy * w + dx
                c = x - d          # crate came from c; the courier stood on c - d
                if not self.wall[c] and not self.wall[c - d] and dist[c] is None:
                    dist[c] = dist[x] + 1
                    todo.append(c)
        return dist

    def start_rows(self):
        return rows_of(self, self.crates, self.player)


def rows_of(level, crates, player):
    out = []
    cs = set(crates)
    for y in range(1, level.h - 1):
        row = []
        for x in range(1, level.w - 1):
            i = y * level.w + x
            if level.wall[i]:
                row.append("#" if level.shown[i] else " ")
            else:
                g = i in level.goals
                if i in cs:
                    row.append("*" if g else "$")
                elif i == player:
                    row.append("+" if g else "@")
                else:
                    row.append("." if g else " ")
        out.append("".join(row).rstrip())
    return out


def flood(level, crates, start):
    """Cells the courier can walk to without pushing. Returns {cell: (distance, previous)}."""
    w = level.w
    blocked = set(crates)
    seen = {start: (0, -1)}
    todo = deque([start])
    while todo:
        c = todo.popleft()
        d0 = seen[c][0] + 1
        for dx, dy in DIRS:
            nb = c + dy * w + dx
            if nb not in seen and not level.wall[nb] and nb not in blocked:
                seen[nb] = (d0, c)
                todo.append(nb)
    return seen


def path_cells(seen, target):
    out = []
    while target != -1:
        out.append(target)
        target = seen[target][1]
    out.reverse()
    return out


def dir_between(level, a, b):
    d = b - a
    for i, (dx, dy) in enumerate(DIRS):
        if d == dy * level.w + dx:
            return i
    return -1


def _frozen(level, crates, cell):
    """Cheap deadlock test: a pushed crate in a 2x2 block of walls and crates can never move again."""
    w = level.w
    for ox, oy in ((0, 0), (-1, 0), (0, -1), (-1, -1)):
        base = cell + oy * w + ox
        block = (base, base + 1, base + w, base + w + 1)
        if all(level.wall[b] or b in crates for b in block) and any(
                b in crates and b not in level.goals for b in block):
            return True
    return False


class Solver:
    """A* over crate pushes, run in short slices so a hint never stalls a frame.

    Cost is courier moves (walking plus pushing), so the answer doubles as a par
    value. ``weight`` > 1 trades optimality for speed (used for live hints).
    """

    def __init__(self, level, crates=None, player=None, weight=1.0, max_nodes=400000):
        self.level = level
        crates = tuple(sorted(level.crates if crates is None else crates))
        player = level.player if player is None else player
        self.weight = weight
        self.max_nodes = max_nodes
        self.nodes = []          # (parent, moves, crates, player)
        self.heap = []
        self.closed = set()
        self.solution = None
        self.plan = {}
        self.failed = False
        self.expanded = 0
        h = self._h(crates)
        self.nodes.append((-1, "", crates, player))
        heapq.heappush(self.heap, (h * weight, 0, 0, 0))

    def _h(self, crates):
        pd = self.level.push_dist
        total = 0
        for c in crates:
            v = pd[c]
            if v is None:
                return 10**6
            total += v
        return total

    @property
    def done(self):
        return self.solution is not None or self.failed

    def run(self, budget: float = 0.003) -> bool:
        """Search for up to ``budget`` seconds. Returns True once finished (solved or hopeless)."""
        if self.done:
            return True
        level = self.level
        w = level.w
        goals = level.goals
        end = time.perf_counter() + budget
        counter = len(self.nodes)
        while self.heap:
            if time.perf_counter() > end:
                return False
            _, g, _, idx = heapq.heappop(self.heap)
            _, _, crates, player = self.nodes[idx]
            seen = flood(level, crates, player)
            key = (crates, min(seen))
            if key in self.closed:
                continue
            self.closed.add(key)
            self.expanded += 1
            if self.expanded > self.max_nodes:
                break
            cset = set(crates)
            if cset <= goals:
                self._finish(idx)
                return True
            for c in crates:
                for di, (dx, dy) in enumerate(DIRS):
                    d = dy * w + dx
                    stand = c - d
                    if stand not in seen:
                        continue
                    t = c + d
                    if level.wall[t] or t in cset or level.push_dist[t] is None:
                        continue
                    new = tuple(sorted((cset - {c}) | {t}))
                    nset = set(new)
                    if _frozen(level, nset, t):
                        continue
                    h = self._h(new)
                    if h >= 10**6:
                        continue
                    walk = _walk_letters(level, seen, stand)
                    ng = g + seen[stand][0] + 1
                    self.nodes.append((idx, walk + LETTERS[di].upper(), new, c))
                    heapq.heappush(self.heap, (ng + h * self.weight, ng, counter, counter))
                    counter += 1
        self.failed = True
        return True

    def _finish(self, idx):
        chain = []
        while idx > 0:
            chain.append(idx)
            idx = self.nodes[idx][0]
        chain.reverse()
        self.solution = "".join(self.nodes[i][1] for i in chain)
        # Hint lookup: crates before each push -> (cell the courier must stand on, push direction).
        self.plan = {}
        w = self.level.w
        for i in chain:
            parent, moves, _, _ = self.nodes[i]
            pos = self.nodes[parent][3]
            for m in moves[:-1]:
                dx, dy = DIRS[LETTERS.index(m)]
                pos += dy * w + dx
            self.plan[self.nodes[parent][2]] = (pos, LETTERS.index(moves[-1].lower()))


def _walk_letters(level, seen, stand):
    cells = path_cells(seen, stand)
    return "".join(LETTERS[dir_between(level, a, b)] for a, b in zip(cells, cells[1:], strict=False))


def solve(level, weight=1.0, max_nodes=400000, budget=60.0):
    """Blocking solve for tests and level building: returns the move string or None."""
    s = Solver(level, weight=weight, max_nodes=max_nodes)
    end = time.perf_counter() + budget
    while not s.run(0.5):
        if time.perf_counter() > end:
            return None
    return s.solution


def replay(level, moves):
    """Apply a move string; returns True when it ends with every crate on a goal."""
    crates = set(level.crates)
    p = level.player
    for m in moves:
        d = DIRS[LETTERS.index(m.lower())]
        step = d[1] * level.w + d[0]
        n = p + step
        if level.wall[n]:
            return False
        if n in crates:
            t = n + step
            if level.wall[t] or t in crates:
                return False
            crates.remove(n)
            crates.add(t)
        p = n
    return crates <= level.goals

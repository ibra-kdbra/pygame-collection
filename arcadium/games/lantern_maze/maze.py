"""Maze generation and level layout for Lantern Maze.

The map is a flat list of ints, ``grid[y * gw + x]``: 0 is open floor, 1..3 is
a wall (the number picks the wall texture). Rooms and corridors are one unit
wide and walls are one unit thick, so a ``cw x ch`` maze needs a
``(2cw+1) x (2ch+1)`` grid.
"""

from __future__ import annotations

import random
from collections import deque


class Level:
    """One generated floor: walls, start, exit and crystal positions."""

    CRYSTAL_BASE = 3        # crystals on a floor = base + cells / divisor
    CRYSTAL_DIV = 9

    def __init__(self, floor: int, rng: random.Random | None = None):
        rng = rng or random
        self.floor = floor
        # floors grow by one cell per side until they reach a cap
        self.cw = self.ch = min(5 + floor, 17)
        self.gw, self.gh = self.cw * 2 + 1, self.ch * 2 + 1
        self.grid = [1] * (self.gw * self.gh)
        self._carve(rng)
        self.dist = self._bfs(self.start)
        far = max(self.dist.values())
        # the exit sits near the far end so the whole floor has to be explored
        cands = [c for c, d in self.dist.items() if d >= far * 0.85 and c != self.start]
        self.exit = rng.choice(cands)
        self.crystals = self._place_crystals(rng)
        self._texture(rng)

    # ------------------------------------------------------------------ build
    def _carve(self, rng) -> None:
        """Iterative recursive backtracker: always a perfect maze (one path between any two cells)."""
        gw = self.gw
        sx, sy = rng.randrange(self.cw) * 2 + 1, rng.randrange(self.ch) * 2 + 1
        self.start = (sx, sy)
        self.grid[sy * gw + sx] = 0
        stack = [(sx, sy)]
        while stack:
            x, y = stack[-1]
            opts = []
            for dx, dy in ((2, 0), (-2, 0), (0, 2), (0, -2)):
                nx, ny = x + dx, y + dy
                if 0 < nx < gw - 1 and 0 < ny < self.gh - 1 and self.grid[ny * gw + nx]:
                    opts.append((dx, dy))
            if not opts:
                stack.pop()
                continue
            dx, dy = rng.choice(opts)
            self.grid[(y + dy // 2) * gw + x + dx // 2] = 0
            self.grid[(y + dy) * gw + x + dx] = 0
            stack.append((x + dx, y + dy))

    def open(self, x: int, y: int) -> bool:
        return 0 <= x < self.gw and 0 <= y < self.gh and self.grid[y * self.gw + x] == 0

    def neighbors(self, x: int, y: int):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if self.open(x + dx, y + dy):
                yield x + dx, y + dy

    def _bfs(self, src) -> dict:
        dist = {src: 0}
        q = deque([src])
        while q:
            c = q.popleft()
            for n in self.neighbors(*c):
                if n not in dist:
                    dist[n] = dist[c] + 1
                    q.append(n)
        return dist

    def dead_ends(self) -> list:
        out = []
        for y in range(1, self.gh, 2):
            for x in range(1, self.gw, 2):
                if self.open(x, y) and sum(1 for _ in self.neighbors(x, y)) == 1:
                    out.append((x, y))
        return out

    def _place_crystals(self, rng) -> list:
        """Crystals favour dead ends (a reward for exploring) with a few along the way.

        Each entry is [x, y, kind] with kind 0 = small, 1 = large.
        """
        cells = self.cw * self.ch
        want = int(self.CRYSTAL_BASE + cells / self.CRYSTAL_DIV)
        taken = {self.start, self.exit}
        spots = [c for c in self.dead_ends() if c not in taken]
        rng.shuffle(spots)
        picked = spots[: int(want * 0.7)]
        taken.update(picked)
        rest = [c for c in self.dist if c not in taken and c[0] % 2 and c[1] % 2 and self.dist[c] > 4]
        rng.shuffle(rest)
        picked += rest[: want - len(picked)]
        out = [[x + 0.5, y + 0.5, 0] for x, y in picked]
        # one big crystal per floor, far from the start
        out.sort(key=lambda c: self.dist[(int(c[0]), int(c[1]))])
        if out:
            out[-1 - rng.randrange(min(3, len(out)))][2] = 1
        return out

    def _texture(self, rng) -> None:
        """Wall texture per cell in coarse patches so stone, brick and moss form believable zones."""
        gw = self.gw
        seed = rng.randrange(1 << 20)
        weights = ((0.62, 0.18), (0.30, 0.55), (0.15, 0.20), (0.45, 0.40))[(self.floor - 1) % 4]
        for y in range(self.gh):
            for x in range(gw):
                if self.grid[y * gw + x]:
                    h = ((x // 3) * 73856093 ^ (y // 3) * 19349663 ^ seed) % 1000 / 1000
                    if rng.random() < 0.12:
                        h = rng.random()
                    if h < weights[0]:
                        t = 1
                    elif h < weights[0] + weights[1]:
                        t = 2
                    else:
                        t = 3
                    self.grid[y * gw + x] = t

    # ------------------------------------------------------------------ queries
    def start_pos(self):
        return self.start[0] + 0.5, self.start[1] + 0.5

    def exit_pos(self):
        return self.exit[0] + 0.5, self.exit[1] + 0.5

    def start_angle(self) -> float:
        """Face the open direction with the longest straight view."""
        import math

        best, best_len = 0.0, -1
        for k, (dx, dy) in enumerate(((1, 0), (0, 1), (-1, 0), (0, -1))):
            n, x, y = 0, self.start[0], self.start[1]
            while self.open(x + dx, y + dy):
                x, y, n = x + dx, y + dy, n + 1
            if n > best_len:
                best, best_len = k * math.pi / 2, n
        return best

    def shortest_len(self) -> int:
        return self.dist[self.exit]

"""Maze generation and level layout for Lantern Maze.

The map is a flat list of ints, ``grid[y * gw + x]``: 0 is open floor, 1..3 is
a wall (the number picks the wall texture). Rooms and corridors are one unit
wide and walls are one unit thick, so a ``cw x ch`` maze needs a
``(2cw+1) x (2ch+1)`` grid.
"""

from __future__ import annotations

import math
import random
from collections import deque


def floor_size(floor: int) -> int:
    """Cells per side: 6 on the first two floors, 7 on the third, then one more every four floors up to 21."""
    return 6 if floor < 3 else min(21, 7 + (floor - 2) // 4)


def braid_chance(floor: int) -> float:
    """Share of dead ends opened into loops; starts on floor 7 and tops out at 60%."""
    return min(0.6, max(0.0, 0.1 * (floor - 6)))


def hall_count(floor: int) -> int:
    return 0 if floor < 9 else min(4, 1 + (floor - 9) // 3)


SCATTER = 12                    # places looked at for each crystal; more spread them more evenly


def crystal_count(floor: int) -> int:
    """How many crystals a floor has: four or five on the first ones, and about one to every eight cells further down."""
    want = max(4, floor_size(floor) ** 2 // 7 - 2)
    return int(want * 1.3) if is_dim_floor(floor) else want         # dark floors pay back with more crystals


def is_dim_floor(floor: int) -> bool:
    """Every fourth floor after 12 is a low-light floor."""
    return floor > 12 and floor % 4 == 0


CYCLE = ("crypt", "cellars", "roots", "cisterns")


def place_key(floor: int, dim: bool = False) -> str:
    """The place a floor is in: four that take turns, as the walls' kinds do, and the Deep for the dark floors."""
    return "deep" if dim else CYCLE[(floor - 1) % 4]


class Level:
    """One generated floor: walls, start, exit and crystal positions. ``cells`` is its size, if not the floor's own."""

    def __init__(self, floor: int, rng: random.Random | None = None, cells: int = 0):
        rng = rng or random
        self.floor = floor
        self.cw = self.ch = cells or floor_size(floor)
        self.gw, self.gh = self.cw * 2 + 1, self.ch * 2 + 1
        self.grid = [1] * (self.gw * self.gh)
        self.dim = is_dim_floor(floor)
        self._carve(rng)
        # past the growth cap the layout itself changes: loops first, then open halls
        self._braid(rng, braid_chance(floor))
        self._halls(rng, hall_count(floor))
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

    def _braid(self, rng, chance: float) -> None:
        """Knock through some dead ends so the maze has loops (a wall-follower can no longer be sure to win)."""
        if chance <= 0:
            return
        gw = self.gw
        for x, y in self.dead_ends():
            if rng.random() >= chance:
                continue
            opts = []
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                wx, wy, nx, ny = x + dx, y + dy, x + 2 * dx, y + 2 * dy
                if 0 < nx < gw - 1 and 0 < ny < self.gh - 1 and self.grid[wy * gw + wx]:
                    opts.append((wx, wy))
            if opts:
                wx, wy = rng.choice(opts)
                self.grid[wy * gw + wx] = 0

    def _halls(self, rng, count: int) -> None:
        """Open a few pillared halls: wide rooms where the corridors lose their guide walls."""
        gw = self.gw
        for _ in range(count):
            w, h = rng.choice((2, 3)), rng.choice((2, 2, 3))
            cx, cy = rng.randrange(self.cw - w + 1), rng.randrange(self.ch - h + 1)
            for y in range(cy * 2 + 1, (cy + h) * 2):
                for x in range(cx * 2 + 1, (cx + w) * 2):
                    # keep a pillar on every wall junction so the hall is not a bare field
                    if x % 2 == 0 and y % 2 == 0:
                        continue
                    self.grid[y * gw + x] = 0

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
        want = crystal_count(self.floor)
        taken = {self.start, self.exit}
        spots = [c for c in self.dead_ends() if c not in taken]
        near: dict = {}
        picked = self._spread(rng, spots, int(want * 0.7), near)
        taken.update(picked)
        rest = [c for c in self.dist if c not in taken and c[0] % 2 and c[1] % 2 and self.dist[c] > 4]
        picked += self._spread(rng, rest, want - len(picked), near)
        taken.update(picked)
        out = [[x + 0.5, y + 0.5, 0] for x, y in picked]
        if self.floor == 1:
            teach = self._teach_spot(taken)
            if teach:
                out.append([teach[0] + 0.5, teach[1] + 0.5, 0])
        # one big crystal per floor, far from the start
        out.sort(key=lambda c: self.dist[(int(c[0]), int(c[1]))])
        if out:
            out[-1 - rng.randrange(min(3, len(out)))][2] = 1
        return out

    def _spread(self, rng, spots: list, want: int, near: dict) -> list:
        """Up to ``want`` of the ``spots``, scattered evenly: of a few picked at random, always the one furthest on foot from
        the crystals there are, so that no part of a floor is without. ``near`` keeps how far every cell is from one."""
        spots, out = list(spots), []
        while spots and len(out) < want:
            few = rng.sample(range(len(spots)), min(SCATTER, len(spots)))
            c = spots.pop(max(few, key=lambda i: near.get(spots[i], 1 << 30)))
            out.append(c)
            near[c] = 0
            q = deque([c])
            while q:
                at = q.popleft()
                for n in self.neighbors(*at):
                    if near.get(n, 1 << 30) > near[at] + 1:
                        near[n] = near[at] + 1
                        q.append(n)
        return out

    def _teach_spot(self, taken):
        """A cell a few steps down the opening corridor, so floor 1 shows a crystal before anything else."""
        dx, dy = ((1, 0), (0, 1), (-1, 0), (0, -1))[round(self.start_angle() / (math.pi / 2)) % 4]
        x, y = self.start
        spot = None
        for n in range(1, 9):
            x, y = x + dx, y + dy
            if not self.open(x, y):
                break
            if n >= 2 and x % 2 and y % 2 and (x, y) not in taken:
                spot = (x, y)
                if n >= 6:
                    break
        return spot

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

"""Pure minesweeping rules: mine placement, flood fill, chording and 3BV (no pygame)."""

from __future__ import annotations

import random
from collections import deque

HIDDEN, OPEN, FLAG = 0, 1, 2


class Field:
    def __init__(self, cols: int, rows: int, mines: int, rng: random.Random | None = None):
        self.cols, self.rows, self.mines = cols, rows, mines
        self.n = cols * rows
        self.rng = rng or random.Random(random.getrandbits(32))
        self.mine = [False] * self.n
        self.count = [0] * self.n
        self.state = [HIDDEN] * self.n
        self.placed = False
        self.opened = 0
        self.flags = 0
        self.exploded = -1
        self.nbrs = [self._neighbours(i) for i in range(self.n)]

    def _neighbours(self, i: int) -> tuple[int, ...]:
        r, c = divmod(i, self.cols)
        out = []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr or dc:
                    rr, cc = r + dr, c + dc
                    if 0 <= rr < self.rows and 0 <= cc < self.cols:
                        out.append(rr * self.cols + cc)
        return tuple(out)

    # ------------------------------------------------------------------ setup
    def place(self, safe: int) -> None:
        """Lay the mines after the first click so that click (and ideally its ring) is clear."""
        banned = {safe, *self.nbrs[safe]}
        if self.n - len(banned) < self.mines:      # tiny boards: only protect the clicked cell
            banned = {safe}
        pool = [i for i in range(self.n) if i not in banned]
        for i in self.rng.sample(pool, self.mines):
            self.mine[i] = True
        for i in range(self.n):
            self.count[i] = sum(1 for j in self.nbrs[i] if self.mine[j])
        self.placed = True

    # ------------------------------------------------------------------ actions
    def toggle_flag(self, i: int) -> int:
        """Flip a flag on a hidden cell. Returns the new state, or -1 if the cell is open."""
        if self.state[i] == OPEN:
            return -1
        if self.state[i] == FLAG:
            self.state[i] = HIDDEN
            self.flags -= 1
        else:
            self.state[i] = FLAG
            self.flags += 1
        return self.state[i]

    def reveal(self, i: int) -> tuple[list[tuple[int, int]], bool]:
        """Open a cell. Returns ([(cell, depth)...], hit_a_mine); zero cells flood outward."""
        if self.state[i] != HIDDEN:
            return [], False
        if not self.placed:
            self.place(i)
        return self._open_many([i])

    def flag_count_around(self, i: int) -> int:
        return sum(1 for j in self.nbrs[i] if self.state[j] == FLAG)

    def chord_targets(self, i: int) -> list[int] | None:
        """Hidden neighbours a chord would open, or None if the numbers do not match."""
        if self.state[i] != OPEN or self.count[i] == 0 or self.flag_count_around(i) != self.count[i]:
            return None
        return [j for j in self.nbrs[i] if self.state[j] == HIDDEN]

    def chord(self, i: int) -> tuple[list[tuple[int, int]], bool]:
        targets = self.chord_targets(i)
        if not targets:
            return [], False
        return self._open_many(targets)

    def _open_many(self, starts: list[int]) -> tuple[list[tuple[int, int]], bool]:
        opened: list[tuple[int, int]] = []
        hit = False
        queue: deque[tuple[int, int]] = deque()
        for s in starts:
            if self.state[s] != HIDDEN:
                continue
            self.state[s] = OPEN
            self.opened += 1
            opened.append((s, 0))
            if self.mine[s]:
                hit = True
                if self.exploded < 0:
                    self.exploded = s
                continue
            if self.count[s] == 0:
                queue.append((s, 0))
        while queue:
            i, d = queue.popleft()
            for j in self.nbrs[i]:
                if self.state[j] == HIDDEN and not self.mine[j]:
                    self.state[j] = OPEN
                    self.opened += 1
                    opened.append((j, d + 1))
                    if self.count[j] == 0:
                        queue.append((j, d + 1))
        return opened, hit

    @property
    def won(self) -> bool:
        return self.placed and self.exploded < 0 and self.opened == self.n - self.mines

    # ------------------------------------------------------------------ stats
    def bbbv(self) -> int:
        """Board Benchmark Value: minimum number of clicks needed to clear the board."""
        seen = [False] * self.n
        total = 0
        for i in range(self.n):
            if self.mine[i] or self.count[i] != 0 or seen[i]:
                continue
            total += 1
            stack = [i]
            seen[i] = True
            while stack:
                k = stack.pop()
                for j in self.nbrs[k]:
                    if not seen[j] and not self.mine[j]:
                        seen[j] = True
                        if self.count[j] == 0:
                            stack.append(j)
        for i in range(self.n):
            if not self.mine[i] and not seen[i]:
                total += 1
        return total

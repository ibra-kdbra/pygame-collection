"""Pure rules and CPU player for Dots & Boxes (no pygame).

Edges are flat ids: horizontal edges first (``row * n + col``, rows 0..n), then
vertical edges (``nh + row * (n + 1) + col``, cols 0..n). Boxes are ``row * n + col``.
"""

from __future__ import annotations

import random
from functools import lru_cache


class Geo:
    """Immutable layout tables for an ``n`` x ``n`` box grid."""

    def __init__(self, n: int):
        self.n = n
        self.nh = (n + 1) * n
        self.ne = self.nh + n * (n + 1)
        self.nb = n * n
        self.ends: list[tuple[tuple[int, int], tuple[int, int]]] = []   # dot coords as (col, row)
        self.mid: list[tuple[int, int]] = []                             # midpoint in half-dot units
        boxes_of: list[list[int]] = [[] for _ in range(self.ne)]
        edges_of: list[tuple[int, int, int, int]] = []
        for r in range(n + 1):
            for c in range(n):
                self.ends.append(((c, r), (c + 1, r)))
                self.mid.append((2 * c + 1, 2 * r))
        for r in range(n):
            for c in range(n + 1):
                self.ends.append(((c, r), (c, r + 1)))
                self.mid.append((2 * c, 2 * r + 1))
        for r in range(n):
            for c in range(n):
                b = r * n + c
                top, bottom = r * n + c, (r + 1) * n + c
                left, right = self.nh + r * (n + 1) + c, self.nh + r * (n + 1) + c + 1
                edges_of.append((top, bottom, left, right))
                for e in (top, bottom, left, right):
                    boxes_of[e].append(b)
        self.boxes_of = [tuple(b) for b in boxes_of]
        self.edges_of = edges_of


@lru_cache(maxsize=4)
def geo(n: int) -> Geo:
    return Geo(n)


class Board:
    """Mutable game state: which edges are drawn and who owns each box."""

    def __init__(self, n: int):
        self.g = geo(n)
        self.drawn = [False] * self.g.ne
        self.sides = [0] * self.g.nb
        self.owner = [0] * self.g.nb
        self.score = {1: 0, 2: 0}

    def free_edges(self) -> list[int]:
        return [e for e, d in enumerate(self.drawn) if not d]

    @property
    def done(self) -> bool:
        return self.score[1] + self.score[2] == self.g.nb

    def play(self, e: int, who: int) -> list[int]:
        """Draw edge ``e`` for player ``who``; returns the boxes it completed."""
        if self.drawn[e]:
            raise ValueError("edge already drawn")
        self.drawn[e] = True
        done = []
        for b in self.g.boxes_of[e]:
            self.sides[b] += 1
            if self.sides[b] == 4:
                self.owner[b] = who
                self.score[who] += 1
                done.append(b)
        return done


# --------------------------------------------------------------------------- CPU


def _missing_edge(g: Geo, drawn, b: int) -> int:
    for e in g.edges_of[b]:
        if not drawn[e]:
            return e
    return -1


def _greedy_capture_count(g: Geo, drawn: list[bool], sides: list[int], owner: list[int], e: int) -> int:
    """How many boxes an opponent grabs if edge ``e`` is drawn and they take everything on offer."""
    drawn = drawn[:]
    sides = sides[:]
    taken = 0
    stack = [e]
    while stack:
        edge = stack.pop()
        if drawn[edge]:
            continue
        drawn[edge] = True
        for b in g.boxes_of[edge]:
            sides[b] += 1
            if sides[b] == 4:
                taken += 1
            elif sides[b] == 3 and not owner[b]:
                stack.append(_missing_edge(g, drawn, b))
    return taken


def cpu_move(board: Board, rng: random.Random | None = None) -> int:
    """Take free boxes; else make a safe line; else give away the fewest boxes."""
    rng = rng or random
    g, sides, drawn = board.g, board.sides, board.drawn
    free = board.free_edges()
    captures = [e for e in free if any(sides[b] == 3 for b in g.boxes_of[e])]
    if captures:
        # a line that closes two boxes at once is always worth more
        def gain(e: int) -> int:
            return sum(1 for b in g.boxes_of[e] if sides[b] == 3)

        best = max(gain(e) for e in captures)
        return rng.choice([e for e in captures if gain(e) == best])
    safe = [e for e in free if all(sides[b] <= 1 for b in g.boxes_of[e])]
    if safe:
        # lines next to empty boxes keep more safe moves alive, so they are mildly preferred
        calm = [e for e in safe if all(sides[b] == 0 for b in g.boxes_of[e])]
        pool = calm if calm and rng.random() < 0.7 else safe
        return rng.choice(pool)
    costs = {e: _greedy_capture_count(g, drawn, sides, board.owner, e) for e in free}
    low = min(costs.values())
    return rng.choice([e for e, c in costs.items() if c == low])

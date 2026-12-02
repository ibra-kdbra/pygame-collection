"""Twofold rules: pure logic, no pygame.

The board is ``grid[row][col]`` holding tiles (anything with a ``value``) or
``None``. A slide mutates the grid in place and describes what happened so the
scene can animate it.
"""

from __future__ import annotations

import random

DIRS = {"left": (0, -1), "right": (0, 1), "up": (-1, 0), "down": (1, 0)}
# Goal tile per board size: bigger boards have room to climb higher.
GOALS = {4: 1024, 5: 4096, 6: 8192}


class Tile:
    """A numbered tile. The scene subclasses it to hold animation state."""

    __slots__ = ("value",)

    def __init__(self, value: int):
        self.value = value


class Move:
    """Result of one slide."""

    __slots__ = ("slides", "merges", "gain", "moved")

    def __init__(self):
        self.slides: list = []      # (tile, (r0, c0), (r1, c1)) for tiles that travel (merging tiles included)
        self.merges: list = []      # ((r, c), new_tile, tile_a, tile_b)
        self.gain = 0               # points scored: the sum of every merged tile's new value
        self.moved = False


def new_grid(n: int):
    return [[None] * n for _ in range(n)]


def _line_cells(n: int, direction: str, k: int):
    """Cells of line ``k`` ordered from the edge tiles slide toward."""
    if direction == "left":
        return [(k, c) for c in range(n)]
    if direction == "right":
        return [(k, c) for c in range(n - 1, -1, -1)]
    if direction == "up":
        return [(r, k) for r in range(n)]
    return [(r, k) for r in range(n - 1, -1, -1)]


def slide(grid, direction: str, factory=Tile) -> Move:
    """Slide every tile as far as it goes; equal neighbours merge once per move."""
    n = len(grid)
    result = Move()
    for k in range(n):
        cells = _line_cells(n, direction, k)
        tiles = [(cell, grid[cell[0]][cell[1]]) for cell in cells if grid[cell[0]][cell[1]] is not None]
        placed = []        # (tile, sources) in landing order
        i = 0
        while i < len(tiles):
            cell, tile = tiles[i]
            if i + 1 < len(tiles) and tiles[i + 1][1].value == tile.value:
                other_cell, other = tiles[i + 1]
                merged = factory(tile.value * 2)
                placed.append((merged, [(cell, tile), (other_cell, other)]))
                i += 2
            else:
                placed.append((tile, [(cell, tile)]))
                i += 1
        for r, c in cells:
            grid[r][c] = None
        for slot, (tile, sources) in enumerate(placed):
            dest = cells[slot]
            grid[dest[0]][dest[1]] = tile
            if len(sources) == 2:
                (ca, ta), (cb, tb) = sources
                result.merges.append((dest, tile, ta, tb))
                result.gain += tile.value
                result.slides.append((ta, ca, dest))
                result.slides.append((tb, cb, dest))
                result.moved = True
            else:
                src = sources[0][0]
                if src != dest:
                    result.slides.append((tile, src, dest))
                    result.moved = True
    return result


def empty_cells(grid):
    return [(r, c) for r, row in enumerate(grid) for c, t in enumerate(row) if t is None]


def spawn(grid, rng: random.Random, p4: float = 0.1, factory=Tile):
    """Drop a 2 (or occasionally a 4) on a random empty cell. Returns (cell, tile) or None."""
    free = empty_cells(grid)
    if not free:
        return None
    r, c = rng.choice(free)
    tile = factory(4 if rng.random() < p4 else 2)
    grid[r][c] = tile
    return (r, c), tile


def can_move(grid) -> bool:
    n = len(grid)
    for r in range(n):
        for c in range(n):
            t = grid[r][c]
            if t is None:
                return True
            if c + 1 < n and grid[r][c + 1] is not None and grid[r][c + 1].value == t.value:
                return True
            if r + 1 < n and grid[r + 1][c] is not None and grid[r + 1][c].value == t.value:
                return True
    return False


def max_tile(grid) -> int:
    return max((t.value for row in grid for t in row if t is not None), default=0)


def snapshot(grid):
    return [[t.value if t is not None else 0 for t in row] for row in grid]


def restore(values, factory=Tile):
    return [[factory(v) if v else None for v in row] for row in values]

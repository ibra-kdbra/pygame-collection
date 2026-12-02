"""Pure rules for Blockfall: shapes, rotation with kicks, bag, gravity and scoring.

Nothing here touches pygame, so it can be unit-checked on its own.
"""

from __future__ import annotations

import random

COLS = 10
HIDDEN = 2                 # rows above the visible field where pieces spawn
VISIBLE = 20
ROWS = VISIBLE + HIDDEN
KINDS = "IOTSZJL"

# Cells of each shape in rotation 0, inside an n x n box (x right, y down).
_SHAPES: dict[str, tuple[int, list[tuple[int, int]]]] = {
    "I": (4, [(0, 1), (1, 1), (2, 1), (3, 1)]),
    "O": (4, [(1, 0), (2, 0), (1, 1), (2, 1)]),
    "T": (3, [(1, 0), (0, 1), (1, 1), (2, 1)]),
    "S": (3, [(1, 0), (2, 0), (0, 1), (1, 1)]),
    "Z": (3, [(0, 0), (1, 0), (1, 1), (2, 1)]),
    "J": (3, [(0, 0), (0, 1), (1, 1), (2, 1)]),
    "L": (3, [(2, 0), (0, 1), (1, 1), (2, 1)]),
}


def _build() -> dict[str, list[tuple[tuple[int, int], ...]]]:
    out = {}
    for kind, (n, cells) in _SHAPES.items():
        rots = [tuple(cells)]
        if kind != "O":
            cur = cells
            for _ in range(3):
                # clockwise quarter turn inside the box
                cur = [(n - 1 - y, x) for x, y in cur]
                rots.append(tuple(cur))
        else:
            rots = rots * 4
        out[kind] = rots
    return out


ROTATIONS = _build()
BOX = {k: v[0] for k, v in _SHAPES.items()}

# Kick tests tried in order after a plain rotation fails. Clockwise turns prefer
# nudging left first (and vice versa) so the piece slides away from the obstacle
# it just bumped into; floor kicks come after the sideways ones.
KICKS_CW = [(0, 0), (-1, 0), (1, 0), (0, -1), (-1, -1), (1, -1), (-2, 0), (2, 0), (0, -2)]
KICKS_CCW = [(0, 0), (1, 0), (-1, 0), (0, -1), (1, -1), (-1, -1), (2, 0), (-2, 0), (0, -2)]


def spawn_x(kind: str) -> int:
    return (COLS - BOX[kind]) // 2


SPAWN_Y = HIDDEN - 1


class Piece:
    __slots__ = ("kind", "rot", "x", "y")

    def __init__(self, kind: str, rot: int = 0, x: int | None = None, y: int = SPAWN_Y):
        self.kind = kind
        self.rot = rot
        self.x = spawn_x(kind) if x is None else x
        self.y = y

    def cells(self, rot=None, x=None, y=None):
        rot = self.rot if rot is None else rot
        x = self.x if x is None else x
        y = self.y if y is None else y
        return [(x + cx, y + cy) for cx, cy in ROTATIONS[self.kind][rot]]

    def copy(self) -> Piece:
        return Piece(self.kind, self.rot, self.x, self.y)


def new_grid() -> list[list[int]]:
    return [[0] * COLS for _ in range(ROWS)]


def collides(grid, kind: str, rot: int, x: int, y: int) -> bool:
    for cx, cy in ROTATIONS[kind][rot]:
        gx, gy = x + cx, y + cy
        if gx < 0 or gx >= COLS or gy >= ROWS:
            return True
        if gy >= 0 and grid[gy][gx]:
            return True
    return False


def drop_y(grid, piece: Piece) -> int:
    """Row the piece would land on if hard-dropped."""
    y = piece.y
    while not collides(grid, piece.kind, piece.rot, piece.x, y + 1):
        y += 1
    return y


def try_move(grid, piece: Piece, dx: int, dy: int) -> bool:
    if collides(grid, piece.kind, piece.rot, piece.x + dx, piece.y + dy):
        return False
    piece.x += dx
    piece.y += dy
    return True


def try_rotate(grid, piece: Piece, direction: int) -> int | None:
    """Rotate with kick tests. Returns the index of the kick used, or None on failure."""
    if piece.kind == "O":
        return None
    new_rot = (piece.rot + direction) % 4
    kicks = KICKS_CW if direction > 0 else KICKS_CCW
    for i, (dx, dy) in enumerate(kicks):
        if not collides(grid, piece.kind, new_rot, piece.x + dx, piece.y + dy):
            piece.rot = new_rot
            piece.x += dx
            piece.y += dy
            return i
    return None


def _filled(grid, x: int, y: int) -> bool:
    return x < 0 or x >= COLS or y >= ROWS or (y >= 0 and grid[y][x] != 0)


# Corners of the T box that sit in front of the nub for each rotation.
_FRONT = {0: ((0, 0), (2, 0)), 1: ((2, 0), (2, 2)), 2: ((0, 2), (2, 2)), 3: ((0, 0), (0, 2))}


def tspin_kind(grid, piece: Piece, last_was_rotation: bool) -> str | None:
    """Return "full", "mini" or None for a T piece that is about to lock."""
    if piece.kind != "T" or not last_was_rotation:
        return None
    corners = [_filled(grid, piece.x + cx, piece.y + cy) for cx, cy in ((0, 0), (2, 0), (0, 2), (2, 2))]
    if sum(corners) < 3:
        return None
    front = all(_filled(grid, piece.x + cx, piece.y + cy) for cx, cy in _FRONT[piece.rot])
    return "full" if front else "mini"


def lock_piece(grid, piece: Piece) -> bool:
    """Write the piece into the grid. Returns True if it locked fully above the visible field."""
    idx = KINDS.index(piece.kind) + 1
    above = True
    for gx, gy in piece.cells():
        if 0 <= gy < ROWS:
            grid[gy][gx] = idx
        if gy >= HIDDEN:
            above = False
    return above


def full_rows(grid) -> list[int]:
    return [y for y in range(ROWS) if all(grid[y])]


def remove_rows(grid, rows: list[int]) -> list[int]:
    """Delete rows and return, for every new row index, how many rows it fell."""
    cleared = set(rows)
    keep = [r for y, r in enumerate(grid) if y not in cleared]
    shifts = [0] * ROWS
    below = 0
    # walk from the bottom: rows above a cleared row fall by the count cleared beneath them
    new_y = ROWS - 1
    for y in range(ROWS - 1, -1, -1):
        if y in cleared:
            below += 1
            continue
        shifts[new_y] = below
        new_y -= 1
    grid[:] = [[0] * COLS for _ in range(len(cleared))] + keep
    return shifts


class Bag:
    """7-bag randomiser with a look-ahead queue."""

    def __init__(self, rng: random.Random | None = None):
        self.rng = rng or random
        self.queue: list[str] = []
        self._refill()

    def _refill(self) -> None:
        while len(self.queue) < 14:
            bag = list(KINDS)
            self.rng.shuffle(bag)
            self.queue.extend(bag)

    def pop(self) -> str:
        kind = self.queue.pop(0)
        self._refill()
        return kind

    def peek(self, n: int) -> list[str]:
        return self.queue[:n]


def fall_interval(level: int) -> float:
    """Seconds per row of natural gravity (smooth curve, never below ~1 frame)."""
    lvl = max(1, min(level, 20))
    return max(0.0125, (0.9 - (lvl - 1) * 0.0065) ** (lvl - 1) * 1.0)


def lock_delay(level: int) -> float:
    return 0.5 if level < 15 else 0.4


_BASE = {1: 100, 2: 300, 3: 500, 4: 800}
_TSPIN = {0: 400, 1: 800, 2: 1200, 3: 1600}
_MINI = {0: 100, 1: 200, 2: 400}


def clear_score(lines: int, tspin: str | None, b2b: bool, combo: int, level: int):
    """Return (points, label, is_difficult) for a lock that cleared ``lines`` rows."""
    if tspin == "full":
        base, label = _TSPIN[lines], {0: "T-SPIN", 1: "T-SPIN SINGLE", 2: "T-SPIN DOUBLE", 3: "T-SPIN TRIPLE"}[lines]
    elif tspin == "mini":
        base, label = _MINI[min(lines, 2)], "MINI T-SPIN" if lines == 0 else f"MINI T-SPIN {'SINGLE' if lines == 1 else 'DOUBLE'}"
    elif lines:
        base = _BASE[lines]
        label = {1: "SINGLE", 2: "DOUBLE", 3: "TRIPLE", 4: "QUAD"}[lines]
    else:
        return 0, "", False
    difficult = lines == 4 or (tspin is not None and lines > 0)
    pts = base * level
    if difficult and b2b:
        pts = int(pts * 1.5)
    if lines and combo > 0:
        pts += 50 * combo * level
    return pts, label, difficult

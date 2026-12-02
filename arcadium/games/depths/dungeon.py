"""Procedural floors for Lantern Depths: BSP rooms, corridors, field of view and paths."""

from __future__ import annotations

import random
from collections import deque

W, H = 56, 36
WALL, FLOOR, DOWN, UP = 0, 1, 2, 3
MIN_LEAF_W, MIN_LEAF_H = 11, 9


class Floor:
    def __init__(self, depth: int):
        self.depth = depth
        self.w, self.h = W, H
        self.tiles = bytearray(W * H)
        self.rooms: list[tuple[int, int, int, int]] = []     # x, y, w, h
        self.start = (0, 0)
        self.exit = (0, 0)
        self.boss_room: tuple[int, int, int, int] | None = None
        self.variant = bytearray(W * H)                       # cosmetic per-tile variety

    def at(self, x: int, y: int) -> int:
        if 0 <= x < W and 0 <= y < H:
            return self.tiles[y * W + x]
        return WALL

    def walkable(self, x: int, y: int) -> bool:
        return self.at(x, y) != WALL

    def opaque(self, x: int, y: int) -> bool:
        return self.at(x, y) == WALL


class _Node:
    __slots__ = ("x", "y", "w", "h", "left", "right", "room")

    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h
        self.left = self.right = None
        self.room = None


def _split(node: _Node, rng: random.Random, depth: int = 0) -> None:
    can_h = node.w >= MIN_LEAF_W * 2
    can_v = node.h >= MIN_LEAF_H * 2
    if depth > 5 or (not can_h and not can_v) or (depth > 2 and rng.random() < 0.25):
        return
    horizontal = can_h and (not can_v or node.w / node.h > 1.2 or (node.w / node.h > 0.8 and rng.random() < 0.5))
    if horizontal:
        cut = rng.randint(MIN_LEAF_W, node.w - MIN_LEAF_W)
        node.left = _Node(node.x, node.y, cut, node.h)
        node.right = _Node(node.x + cut, node.y, node.w - cut, node.h)
    else:
        cut = rng.randint(MIN_LEAF_H, node.h - MIN_LEAF_H)
        node.left = _Node(node.x, node.y, node.w, cut)
        node.right = _Node(node.x, node.y + cut, node.w, node.h - cut)
    _split(node.left, rng, depth + 1)
    _split(node.right, rng, depth + 1)


def _leaves(node: _Node):
    if node.left is None:
        yield node
    else:
        yield from _leaves(node.left)
        yield from _leaves(node.right)


def _any_room(node: _Node, rng: random.Random):
    return rng.choice([leaf.room for leaf in _leaves(node)])


def _carve_room(f: Floor, r) -> None:
    x, y, w, h = r
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            f.tiles[yy * W + xx] = FLOOR


def _corridor(f: Floor, a, b, rng: random.Random) -> None:
    ax, ay = a[0] + a[2] // 2, a[1] + a[3] // 2
    bx, by = b[0] + b[2] // 2, b[1] + b[3] // 2
    horizontal_first = rng.random() < 0.5
    pts = []
    if horizontal_first:
        pts += [(x, ay) for x in range(min(ax, bx), max(ax, bx) + 1)]
        pts += [(bx, y) for y in range(min(ay, by), max(ay, by) + 1)]
    else:
        pts += [(ax, y) for y in range(min(ay, by), max(ay, by) + 1)]
        pts += [(x, by) for x in range(min(ax, bx), max(ax, bx) + 1)]
    for x, y in pts:
        if 0 < x < W - 1 and 0 < y < H - 1:
            f.tiles[y * W + x] = FLOOR


def _connect(f: Floor, node: _Node, rng: random.Random) -> None:
    if node.left is None:
        return
    _connect(f, node.left, rng)
    _connect(f, node.right, rng)
    _corridor(f, _any_room(node.left, rng), _any_room(node.right, rng), rng)


def distance_map(f: Floor, sx: int, sy: int, limit: int = 999, through_walls: bool = False) -> dict:
    """Breadth-first step distances from (sx, sy) over walkable tiles."""
    dist = {(sx, sy): 0}
    q = deque([(sx, sy)])
    while q:
        x, y = q.popleft()
        d = dist[(x, y)]
        if d >= limit:
            continue
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            nx, ny = x + dx, y + dy
            if (nx, ny) in dist or not f.walkable(nx, ny):
                continue
            # no squeezing diagonally between two wall corners
            if dx and dy and not f.walkable(x + dx, y) and not f.walkable(x, y + dy):
                continue
            dist[(nx, ny)] = d + 1
            q.append((nx, ny))
    return dist


def generate(rng: random.Random, depth: int, boss: bool = False) -> Floor:
    """Build one connected floor. Boss floors put the stairs in the largest far room."""
    for _attempt in range(30):
        f = Floor(depth)
        root = _Node(1, 1, W - 2, H - 2)
        _split(root, rng)
        leaves = list(_leaves(root))
        if len(leaves) < 5:
            continue
        for leaf in leaves:
            rw = rng.randint(max(5, leaf.w // 2), leaf.w - 3)
            rh = rng.randint(max(4, leaf.h // 2), leaf.h - 3)
            rx = leaf.x + rng.randint(1, leaf.w - rw - 1)
            ry = leaf.y + rng.randint(1, leaf.h - rh - 1)
            leaf.room = (rx, ry, rw, rh)
            _carve_room(f, leaf.room)
            f.rooms.append(leaf.room)
        _connect(f, root, rng)
        # a couple of extra loops make fleeing and flanking possible
        for _ in range(2):
            a, b = rng.sample(f.rooms, 2)
            _corridor(f, a, b, rng)
        # pillars in big rooms break up line of sight
        for x, y, w, h in f.rooms:
            if w >= 8 and h >= 7:
                for _ in range(rng.randint(1, 3)):
                    px, py = rng.randint(x + 2, x + w - 3), rng.randint(y + 2, y + h - 3)
                    f.tiles[py * W + px] = WALL
        start_room = rng.choice(f.rooms)
        f.start = (start_room[0] + start_room[2] // 2, start_room[1] + start_room[3] // 2)
        f.tiles[f.start[1] * W + f.start[0]] = UP
        dist = distance_map(f, *f.start)
        ranked = sorted((r for r in f.rooms if r is not start_room),
                        key=lambda r: -dist.get((r[0] + r[2] // 2, r[1] + r[3] // 2), 0))
        if not ranked:
            continue
        exit_room = ranked[0]
        if boss:
            big = [r for r in ranked[:max(2, len(ranked) // 2)] if r[2] * r[3] >= 36]
            if not big:
                continue
            exit_room = max(big, key=lambda r: r[2] * r[3])
            f.boss_room = exit_room
        ex, ey = exit_room[0] + exit_room[2] // 2, exit_room[1] + exit_room[3] // 2
        if f.tiles[ey * W + ex] == WALL:
            ex, ey = exit_room[0], exit_room[1]
        f.exit = (ex, ey)
        f.tiles[ey * W + ex] = DOWN
        if f.at(*f.exit) != DOWN or dist.get(f.exit) is None:
            continue
        for i in range(W * H):
            f.variant[i] = rng.randrange(4)
        return f
    raise RuntimeError("floor generation failed")


# --------------------------------------------------------------------------- field of view

_MULT = (
    (1, 0, 0, -1, -1, 0, 0, 1),
    (0, 1, -1, 0, 0, -1, 1, 0),
    (0, 1, 1, 0, 0, -1, -1, 0),
    (1, 0, 0, 1, -1, 0, 0, -1),
)


def fov(f: Floor, ox: int, oy: int, radius: float) -> dict:
    """Recursive shadowcasting. Returns {(x, y): distance} of lit, visible tiles."""
    seen = {(ox, oy): 0.0}
    r_int = int(radius + 0.99)
    r2 = radius * radius

    def cast(row, start, end, xx, xy, yx, yy):
        if start < end:
            return
        blocked = False
        new_start = start
        for j in range(row, r_int + 1):
            dy = -j
            dx = -j - 1
            while dx <= 0:
                dx += 1
                mx, my = ox + dx * xx + dy * xy, oy + dx * yx + dy * yy
                l_slope = (dx - 0.5) / (dy + 0.5)
                r_slope = (dx + 0.5) / (dy - 0.5)
                if start < r_slope:
                    continue
                if end > l_slope:
                    break
                d2 = dx * dx + dy * dy
                if d2 <= r2 and 0 <= mx < W and 0 <= my < H:
                    seen[(mx, my)] = d2 ** 0.5
                opaque = f.opaque(mx, my)
                if blocked:
                    if opaque:
                        new_start = r_slope
                        continue
                    blocked = False
                    start = new_start
                elif opaque and j < r_int:
                    blocked = True
                    cast(j + 1, start, l_slope, xx, xy, yx, yy)
                    new_start = r_slope
            if blocked:
                break

    for octant in range(8):
        cast(1, 1.0, 0.0, _MULT[0][octant], _MULT[1][octant], _MULT[2][octant], _MULT[3][octant])
    return seen


def line_clear(f: Floor, x0: int, y0: int, x1: int, y1: int) -> bool:
    """Bresenham line of sight between two tiles (walls block)."""
    dx, dy = abs(x1 - x0), abs(y1 - y0)
    sx, sy = (1 if x1 > x0 else -1), (1 if y1 > y0 else -1)
    err = dx - dy
    x, y = x0, y0
    while (x, y) != (x1, y1):
        if (x, y) != (x0, y0) and f.opaque(x, y):
            return False
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x += sx
        if e2 < dx:
            err += dx
            y += sy
    return True


def find_path(f: Floor, start, goal, blocked=frozenset()) -> list | None:
    """Shortest 8-way path from start to goal (excluding start). ``blocked`` tiles are avoided."""
    if start == goal:
        return []
    prev = {start: None}
    q = deque([start])
    while q:
        cur = q.popleft()
        if cur == goal:
            break
        x, y = cur
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            n = (x + dx, y + dy)
            if n in prev or not f.walkable(*n) or (n in blocked and n != goal):
                continue
            if dx and dy and not f.walkable(x + dx, y) and not f.walkable(x, y + dy):
                continue
            prev[n] = cur
            q.append(n)
    if goal not in prev:
        return None
    path = []
    cur = goal
    while cur != start:
        path.append(cur)
        cur = prev[cur]
    path.reverse()
    return path

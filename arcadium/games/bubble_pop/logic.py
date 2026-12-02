"""Pure rules for Bubble Pop: the hex grid, matching, support checks and shot tracing.

Coordinates are relative to the play field's top-left corner. Row ``r`` is shifted half a bubble
when ``(r + parity) % 2 == 1``; shifted rows hold one bubble fewer. Inserting a row at the top
flips ``parity`` so every existing bubble keeps its horizontal position.
"""

from __future__ import annotations

import math
from collections import deque

R = 22                        # bubble radius
DX = 2 * R
DY = R * math.sqrt(3)
COLS = 11
WIDTH = COLS * DX             # field width in pixels
BAND = 14                     # ceiling plate thickness above row 0
HIT = 1.84 * R                # centre distance at which a flying bubble sticks

COLOR_MAX = 6
BOMB, RAINBOW, STONE = 7, 8, 9


class Bubble:
    """One bubble. ``v``: 1..6 colour, 7 bomb, 8 rainbow, 9 stone. jx/jy are a visual wobble spring."""

    __slots__ = ("v", "jx", "jy", "vx", "vy")

    def __init__(self, v):
        self.v = v
        self.jx = self.jy = self.vx = self.vy = 0.0


class Grid:
    def __init__(self, parity=0):
        self.rows: list[list] = []
        self.parity = parity
        self.ceil = 0                       # rows 0..ceil-1 are solid ceiling

    # ------------------------------------------------------------------ geometry
    def cols_in(self, r):
        return COLS - ((r + self.parity) % 2)

    def center(self, r, c):
        off = R if (r + self.parity) % 2 else 0
        return R + c * DX + off, BAND + R + r * DY

    def ensure(self, r):
        while len(self.rows) <= r:
            self.rows.append([None] * self.cols_in(len(self.rows)))

    def get(self, r, c):
        if r < 0 or r >= len(self.rows) or c < 0 or c >= len(self.rows[r]):
            return None
        return self.rows[r][c]

    def valid(self, r, c):
        return r >= self.ceil and 0 <= c < self.cols_in(r)

    def neighbors(self, r, c):
        """In-bounds neighbour cells (valid positions, occupied or not)."""
        shift = (r + self.parity) % 2
        cand = [(r, c - 1), (r, c + 1)]
        for rr in (r - 1, r + 1):
            cand += [(rr, c) if shift == 0 else (rr, c + 1), (rr, c - 1) if shift == 0 else (rr, c)]
        return [(rr, cc) for rr, cc in cand if self.valid(rr, cc)]

    def cells(self):
        for r, row in enumerate(self.rows):
            for c, b in enumerate(row):
                if b is not None:
                    yield r, c, b

    def count(self):
        return sum(1 for _ in self.cells())

    def colors_present(self):
        return sorted({b.v for _, _, b in self.cells() if b.v <= COLOR_MAX})

    def lowest_row(self):
        low = -1
        for r, _, _ in self.cells():
            low = max(low, r)
        return low

    # ------------------------------------------------------------------ editing
    def put(self, r, c, v):
        self.ensure(r)
        b = Bubble(v)
        self.rows[r][c] = b
        return b

    def remove(self, r, c):
        self.rows[r][c] = None

    def insert_top(self, fill=None):
        """Push everything down one row. ``fill`` is a list of values for the new row (or None for a ceiling plate)."""
        self.parity ^= 1
        row = [None] * self.cols_in(0)
        self.rows.insert(0, row)
        if fill is None:
            self.ceil += 1
        else:
            for c in range(len(row)):
                if fill[c % len(fill)]:
                    row[c] = Bubble(fill[c % len(fill)])

    # ------------------------------------------------------------------ rules
    def cluster(self, r, c):
        """Connected bubbles sharing the colour at (r, c)."""
        b = self.get(r, c)
        if b is None or b.v > COLOR_MAX:
            return []
        seen = {(r, c)}
        todo = deque([(r, c)])
        while todo:
            cr, cc = todo.popleft()
            for nr, nc in self.neighbors(cr, cc):
                nb = self.get(nr, nc)
                if nb is not None and nb.v == b.v and (nr, nc) not in seen:
                    seen.add((nr, nc))
                    todo.append((nr, nc))
        return sorted(seen)

    def unsupported(self):
        """Bubbles that no chain of bubbles links to the ceiling."""
        held = set()
        todo = deque()
        if self.ceil < len(self.rows):
            for c, b in enumerate(self.rows[self.ceil]):
                if b is not None:
                    held.add((self.ceil, c))
                    todo.append((self.ceil, c))
        while todo:
            r, c = todo.popleft()
            for nr, nc in self.neighbors(r, c):
                if self.get(nr, nc) is not None and (nr, nc) not in held:
                    held.add((nr, nc))
                    todo.append((nr, nc))
        return sorted((r, c) for r, c, _ in self.cells() if (r, c) not in held)

    def best_rainbow_color(self, r, c):
        """The neighbouring colour that would make the biggest group around (r, c)."""
        best, best_n = None, -1
        seen = set()
        for nr, nc in self.neighbors(r, c):
            nb = self.get(nr, nc)
            if nb is None or nb.v > COLOR_MAX or nb.v in seen:
                continue
            seen.add(nb.v)
            n = self._group_size_with(r, c, nb.v)
            if n > best_n:
                best, best_n = nb.v, n
        return best

    def _group_size_with(self, r, c, color):
        seen = {(r, c)}
        todo = deque([(r, c)])
        while todo:
            cr, cc = todo.popleft()
            for nr, nc in self.neighbors(cr, cc):
                nb = self.get(nr, nc)
                if nb is not None and nb.v == color and (nr, nc) not in seen:
                    seen.add((nr, nc))
                    todo.append((nr, nc))
        return len(seen)

    def blast(self, r, c, radius=4.1 * R):
        """Cells within a bomb's reach (excluding empty ones)."""
        cx, cy = self.center(r, c)
        out = []
        for rr, cc, _ in self.cells():
            x, y = self.center(rr, cc)
            if (x - cx) ** 2 + (y - cy) ** 2 <= radius * radius:
                out.append((rr, cc))
        return out

    # ------------------------------------------------------------------ shots
    def landing_cell(self, x, y):
        """Nearest free valid cell to a stopped bubble at (x, y)."""
        row0 = int(round((y - BAND - R) / DY))
        best, best_d = None, 1e18
        for r in range(max(self.ceil, row0 - 2), row0 + 3):
            self.ensure(r)
            for c in range(self.cols_in(r)):
                if self.rows[r][c] is not None:
                    continue
                cx, cy = self.center(r, c)
                d = (cx - x) ** 2 + (cy - y) ** 2
                if d < best_d:
                    best, best_d = (r, c), d
        return best

    def trace(self, x, y, angle, max_bounces=5):
        """Straight-line flight with wall bounces until the shot touches a bubble or the ceiling.

        Returns ``(points, end)``; ``points`` is the polyline and ``end`` the resting position.
        ``angle`` is in radians with 0 pointing right and -pi/2 straight up.
        """
        dx, dy = math.cos(angle), math.sin(angle)
        pts = [(x, y)]
        left, right = R, WIDTH - R
        ceil_y = BAND + R + self.ceil * DY      # centre height of a bubble touching the ceiling
        targets = [(self.center(r, c)) for r, c, _ in self.cells()]
        for _ in range(max_bounces + 1):
            # distance to the side wall
            if dx > 1e-9:
                tw = (right - x) / dx
            elif dx < -1e-9:
                tw = (left - x) / dx
            else:
                tw = 1e9
            tc = (ceil_y - y) / dy if dy < -1e-9 else 1e9
            th, hit = 1e9, False
            for bx, by in targets:
                ox, oy = bx - x, by - y
                t = ox * dx + oy * dy
                if t < 0:
                    continue
                perp2 = ox * ox + oy * oy - t * t
                if perp2 < HIT * HIT:
                    t -= math.sqrt(HIT * HIT - perp2)
                    if t < th:
                        th, hit = max(t, 0.0), True
            t_end = min(tw, tc, th)
            x, y = x + dx * t_end, y + dy * t_end
            pts.append((x, y))
            if t_end == tw and tw < min(tc, th):
                dx = -dx
                x = min(max(x, left), right)
                continue
            if hit or t_end == tc:
                break
        return pts, (x, y)

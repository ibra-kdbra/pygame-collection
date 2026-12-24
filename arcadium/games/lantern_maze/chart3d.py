"""The explorer's own map: brown ink on old paper, only as far as the lantern has shown.

It is drawn in the corner as you go (``Map.draw``), and unrolled once more when the lantern has gone out
(``Map.look_back``), with the way you came and the way there still was to go.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import procedural
from ...engine.canvas import Strokes

INK, PAINT, ROUTE = (62, 38, 22), ((0, 118, 150), (190, 104, 0)), (186, 34, 18)
PORTAL_INK = (26, 74, 190)
SOAK = 0.45                                             # seconds new ink takes to soak in
WOOD = ((74, 44, 24), (176, 118, 70))
UNROLL, WALK, ONWARD = 0.5, 1.1, 0.6                    # the look back: the paper opens, the way you came, the way on


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def parchment(size: int = 512) -> np.ndarray:
    """Old paper: mottled, burnt a little along its edges, and worn ragged there."""
    a, b = procedural.fbm(size, size, 4, 5, 0.55, 2), procedural.fbm(size, size, 40, 3, 0.6, 3)
    y, x = np.mgrid[0:size, 0:size] / (size - 1)
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    k = np.clip(0.45 + 0.6 * a + 0.18 * (b - 0.5) - 0.55 * np.exp(-edge * 17) * (0.6 + 0.8 * a), 0, 1)
    out = np.full((size, size, 4), 255, np.uint8)
    out[..., :3] = procedural.colorize(k, [(0.0, (92, 58, 30)), (0.4, (176, 134, 84)), (0.75, (214, 180, 128)), (1.0, (232, 206, 160))])[..., :3]
    worn = 0.004 + 0.022 * np.clip(b * 1.5 - 0.35, 0, 1)
    out[..., 3] = (np.clip((edge - worn) / 0.006, 0, 1) * 255).astype(np.uint8)
    return out


def dashes(points: list, dash: float = 0.42, gap: float = 0.3, lane: float = 0.13) -> list:
    """A walk as dashes, each ``(x0, y0, x1, y1)`` in cells, a little to the right of the way it went: there and back
    are two lines and not one."""
    out: list = []
    left, on = dash, True
    sx = sy = None
    for (ax, ay), (bx, by) in zip(points, points[1:], strict=False):
        long = math.hypot(bx - ax, by - ay)
        if long < 1e-6:
            continue
        ux, uy = (bx - ax) / long, (by - ay) / long
        ox, oy = -uy * lane, ux * lane
        at = 0.0
        if on:
            sx, sy = ax + ox, ay + oy
        while long - at > left:
            at += left
            x, y = ax + ux * at + ox, ay + uy * at + oy
            if on:
                out.append((sx, sy, x, y))
            else:
                sx, sy = x, y
            on = not on
            left = dash if on else gap
        left -= long - at
        if on:                                          # round the corner: this side of it is a dash of its own
            out.append((sx, sy, bx + ox, by + oy))
    return out


class Map:
    """The ink is kept from frame to frame (``Strokes``) and each newly seen cell only adds to it."""

    def __init__(self, paper):
        self.paper = paper
        self.ink, self.wash = Strokes(), Strokes()
        self.fresh: list = []                           # ink still soaking in: [age, lines]
        self._for = None                                # what the ink was drawn for: the level, and where on the screen
        self._level = None
        self._all = False                               # drawn before, somewhere else: it needs no soaking in again
        self._done = np.zeros(0, bool)
        self.found: dict = {}                           # what has been seen: seconds since
        self.back = None                                # the look back: (dashes, dashes of the way on)

    # ------------------------------------------------------------------ ink
    def _start(self, c, level, x: float, y: float, size: float) -> None:
        now = (id(level), x, y, size, c.scale)
        if self._for == now:
            return
        self._for = now
        self._all = self._level is level
        if not self._all:
            self.found = {}
        self._level = level
        self.ink, self.wash, self.fresh = Strokes(), Strokes(), []
        self._done = np.zeros(level.gw * level.gh, bool)
        self.cell = size * 0.84 / max(level.gw, level.gh)
        self.ox, self.oy = x + (size - self.cell * level.gw) / 2, y + (size - self.cell * level.gh) / 2
        rnd = np.random.default_rng(7)                  # an unsteady hand: every corner is a little off
        self.jog = rnd.uniform(-0.09, 0.09, (level.gh + 1, level.gw + 1, 2)) * self.cell

    def _corner(self, i: int, j: int) -> tuple:
        dx, dy = self.jog[j, i]
        return self.ox + i * self.cell + dx, self.oy + j * self.cell + dy

    def _add(self, c, level, explored, soak: bool) -> None:
        """Ink in what has been seen since the last time."""
        seen = np.frombuffer(explored, np.uint8) != 0
        new = np.nonzero(seen & ~self._done)[0]
        if not len(new):
            return
        gw, k = level.gw, self.cell
        lines = []
        for at in new.tolist():
            i, j = at % gw, at // gw
            open_here = level.open(i, j)
            if open_here:
                with c.record(self.wash):
                    c.rect(self.ox + i * k, self.oy + j * k, k + 0.4, k + 0.4, (120, 84, 44, 46))
            self._done[at] = True
            # a line between air and stone, once both have been seen
            for di, dj, a, b in ((1, 0, (1, 0), (1, 1)), (-1, 0, (0, 0), (0, 1)), (0, 1, (0, 1), (1, 1)), (0, -1, (0, 0), (1, 0))):
                ni, nj = i + di, j + dj
                if 0 <= ni < gw and 0 <= nj < level.gh and self._done[nj * gw + ni] and level.open(ni, nj) != open_here:
                    lines.append((*self._corner(i + a[0], j + a[1]), *self._corner(i + b[0], j + b[1])))
        if lines:
            if soak:
                self.fresh.append([0.0, lines])
            else:
                self._dry(c, lines)

    def _dry(self, c, lines) -> None:
        with c.record(self.ink):
            for line in lines:
                c.line(*line, self.pen, INK)

    @property
    def pen(self) -> float:
        """How thick the ink is."""
        return max(1.6, self.cell * 0.17)

    def _ink(self, c, level, explored, dt: float | None) -> None:
        self._add(c, level, explored, soak=dt is not None and not self._all)
        self._all = False
        c.replay(self.wash)
        c.replay(self.ink)
        still = []
        for lot in self.fresh:
            lot[0] += dt or 0.0
            k = ease(lot[0] / SOAK)
            for line in lot[1]:
                c.line(*line, self.pen * (1.5 - 0.5 * k), (*INK, int(255 * k)))
            if lot[0] < SOAK:
                still.append(lot)
            else:
                self._dry(c, lot[1])
        self.fresh = still

    # ------------------------------------------------------------------ what is marked on it
    def _spot(self, x: float, y: float) -> tuple:
        return self.ox + x * self.cell, self.oy + y * self.cell

    def _pop(self, what, dt: float | None) -> float:
        """How big something is drawn: a little too big as it is first put down."""
        if dt is None:
            return 1.0
        age = self.found[what] = self.found.get(what, 0.0) + dt
        return 1.0 + 0.9 * max(0.0, 1.0 - age / 0.35) ** 2

    def _marks(self, c, level, explored, crystals, t: float, dt: float | None) -> None:
        """The crystals, those that have been taken as well, and the portal: as far as they have been seen."""
        k, gw = self.cell, level.gw
        here = {(q[0], q[1]) for q in crystals}
        for qx, qy, kind in level.crystals:
            if not explored[int(qy) * gw + int(qx)]:
                continue
            px, py = self._spot(qx, qy)
            if (qx, qy) in here:
                s = k * (0.6 + 0.16 * kind) * self._pop((qx, qy), dt)
                c.rect(px - s / 2, py - s / 2, s, s, PAINT[kind], rotation=math.pi / 4)
            else:                                       # only the hollow it left
                s = k * (0.5 + 0.16 * kind)
                c.rect(px - s / 2, py - s / 2, s, s, (0, 0, 0, 0), border=max(1.2, k * 0.1), border_color=(*INK, 110), rotation=math.pi / 4)
        ex, ey = level.exit_pos()
        if explored[int(ey) * gw + int(ex)]:
            px, py = self._spot(ex, ey)
            grow = self._pop("portal", dt)
            c.ring(px, py, k * (0.8 + 0.12 * math.sin(t * 5)) * grow, max(1.8, k * 0.17), PORTAL_INK)
            c.circle(px, py, k * 0.24 * grow, PORTAL_INK)

    def draw(self, c, x: float, y: float, size: float, level, explored, crystals, at, ang: float, t: float = 0.0, dt: float | None = None) -> None:
        """The map as it stands; ``dt`` lets new ink soak in, and without it everything is simply there."""
        self._start(c, level, x, y, size)
        k = self.cell
        c.shadow(x + 4, y + 4, size - 8, size - 8, radius=6, blur=26, color=(0, 0, 0, 170))
        c.image(self.paper, x, y, size, size)
        self._ink(c, level, explored, dt)
        self._marks(c, level, explored, crystals, t, dt)
        px, py = self._spot(*at)
        r = max(8.0, k * 0.8)
        ca, sa = math.cos(ang), math.sin(ang)
        tip = (px + ca * r, py + sa * r)
        for s in (-1, 1):
            c.line(*tip, px + math.cos(ang + s * 2.5) * r * 0.8, py + math.sin(ang + s * 2.5) * r * 0.8, 3.6, ROUTE)
        c.line(px - ca * r * 0.25, py - sa * r * 0.25, *tip, 3.6, ROUTE)

    # ------------------------------------------------------------------ the look back
    def look_back(self, c, x: float, y: float, size: float, level, explored, crystals, walk: list, onward: list, t: float) -> None:
        """The map of the last floor, ``t`` seconds after it is taken out: it unrolls, the way you came is walked again,
        and then ``onward`` (the cells from where you stood to the portal, if they may be told) shows how far there was to go."""
        self._start(c, level, x, y, size)
        k = self.cell
        if self.back is None:
            came, on = Strokes(), Strokes()
            pen = max(2.4, k * 0.17)
            with c.record(came):
                for x0, y0, x1, y1 in dashes(walk):
                    c.line(*self._spot(x0, y0), *self._spot(x1, y1), pen, ROUTE)
            with c.record(on):
                for i, j in onward[1:-1]:
                    c.circle(*self._spot(i + 0.5, j + 0.5), max(2.4, k * 0.17), PORTAL_INK)
            self.back = (came, on)
        came, on = self.back
        wide = size * ease(t / UNROLL)
        if wide < 2.0:
            return
        left = x + (size - wide) / 2
        c.shadow(left, y + 6, wide, size - 12, radius=6, blur=40, color=(0, 0, 0, 200))
        with c.clip(left, y - 20, wide, size + 40):
            c.image(self.paper, x, y, size, size)
            if onward:                                  # halls nobody has seen: a hint of them, under the way through
                for i, j in onward:
                    if not explored[j * level.gw + i]:
                        c.rect(self.ox + i * k, self.oy + j * k, k + 0.4, k + 0.4, (120, 84, 44, int(26 * ease((t - UNROLL - WALK) / 0.3))))
            self._ink(c, level, explored, None)
            told = (t - UNROLL - WALK) / ONWARD
            self._marks(c, level, explored, crystals, 0.0, None)
            c.replay(came, math.ceil(came.count * max(0.0, min(1.0, (t - UNROLL) / WALK))))
            c.replay(on, math.ceil(on.count * max(0.0, min(1.0, told))))
            if onward and told > 0.8:
                px, py = self._spot(onward[-1][0] + 0.5, onward[-1][1] + 0.5)
                pop = 1.0 + 0.8 * max(0.0, 1.0 - (told - 0.8) / 0.6) ** 2
                c.ring(px, py, k * 0.8 * pop, max(1.8, k * 0.17), PORTAL_INK)
                c.circle(px, py, k * 0.24 * pop, PORTAL_INK)
            if walk:
                sx, sy = self._spot(*walk[0])
                c.circle(sx, sy, max(4.0, k * 0.3), ROUTE)
                if t > UNROLL + WALK - 0.1:             # and here it went dark
                    px, py = self._spot(*walk[-1])
                    r = max(7.0, k * 0.5) * (1.0 + 0.8 * max(0.0, 1.0 - (t - UNROLL - WALK + 0.1) / 0.25))
                    for s in (-1, 1):
                        c.line(px - r, py - r * s, px + r, py + r * s, max(3.4, k * 0.24), (232, 206, 160, 210))
                    for s in (-1, 1):
                        c.line(px - r, py - r * s, px + r, py + r * s, max(3.0, k * 0.2) * 0.8, ROUTE)
        for rx in (left, left + wide):                  # the two sticks it is rolled on
            c.shadow(rx - 9, y - 10, 18, size + 20, radius=9, blur=16, color=(0, 0, 0, 150), offset=(0, 4))
            c.gradient(rx - 9, y - 12, 9, size + 24, WOOD[0], WOOD[1], angle=0.0, radius=4)
            c.gradient(rx, y - 12, 9, size + 24, WOOD[1], WOOD[0], angle=0.0, radius=4)

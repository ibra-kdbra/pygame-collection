"""Warping background grid.

The grid is a fixed lattice of points. Each frame a handful of "sources" (shock
rings, gravity wells, the ship) displace the points near them and the lattice is
drawn as polylines. Only points inside a source's reach are touched, so the cost
scales with how much is happening rather than with the arena size.
"""

from __future__ import annotations

import math

import pygame

from ...gfx import theme

BASE = (17, 25, 64)
BRIGHT = (96, 160, 255)


class WarpGrid:
    def __init__(self, rect: pygame.Rect, spacing: int = 40):
        self.rect = rect
        self.sp = spacing
        self.nx = rect.w // spacing + 1
        self.ny = rect.h // spacing + 1
        self.px = [rect.x + i * spacing for i in range(self.nx)]
        self.py = [rect.y + j * spacing for j in range(self.ny)]
        self.dx = [0.0] * (self.nx * self.ny)
        self.dy = [0.0] * (self.nx * self.ny)
        # colour ramps indexed by how far a line is displaced (avoids a colour mix per line per frame)
        self._lut = [theme.mix(BASE, BRIGHT, i / 16) for i in range(17)]
        self._lut_acc = {}
        self.rings: list[list] = []        # x, y, age, strength, speed, width
        self.statics: list[tuple] = []     # x, y, strength, radius (negative strength pulls)

    # ------------------------------------------------------------------ sources
    def ring(self, x, y, strength=26.0, speed=520.0, width=70.0):
        """A shockwave: a band of outward push that expands and fades."""
        if len(self.rings) < 10:
            self.rings.append([x, y, 0.0, strength, speed, width])

    def bump(self, x, y, strength=10.0):
        self.ring(x, y, strength, 300.0, 40.0)

    def well(self, x, y, strength, radius):
        """Per-frame source: positive pushes points away, negative pulls them in."""
        if len(self.statics) < 14:
            self.statics.append((x, y, strength, radius))

    def update(self, dt: float) -> None:
        for r in self.rings:
            r[2] += dt
        self.rings = [r for r in self.rings if r[2] * 1.0 < 0.9]

    # ------------------------------------------------------------------ field
    def _apply_static(self, x, y, strength, radius):
        sp = self.sp
        i0 = max(0, int((x - radius - self.rect.x) // sp))
        i1 = min(self.nx - 1, int((x + radius - self.rect.x) // sp) + 1)
        j0 = max(0, int((y - radius - self.rect.y) // sp))
        j1 = min(self.ny - 1, int((y + radius - self.rect.y) // sp) + 1)
        r2 = radius * radius
        for j in range(j0, j1 + 1):
            gy = self.py[j]
            base = j * self.nx
            for i in range(i0, i1 + 1):
                ddx = self.px[i] - x
                ddy = gy - y
                d2 = ddx * ddx + ddy * ddy
                if d2 >= r2 or d2 < 1:
                    continue
                d = math.sqrt(d2)
                k = (1 - d / radius)
                k = k * k * strength / d
                self.dx[base + i] += ddx * k
                self.dy[base + i] += ddy * k

    def _apply_ring(self, x, y, age, strength, speed, width):
        sp = self.sp
        radius = speed * age
        reach = radius + width * 2
        fade = max(0.0, 1.0 - age / 0.9)
        i0 = max(0, int((x - reach - self.rect.x) // sp))
        i1 = min(self.nx - 1, int((x + reach - self.rect.x) // sp) + 1)
        j0 = max(0, int((y - reach - self.rect.y) // sp))
        j1 = min(self.ny - 1, int((y + reach - self.rect.y) // sp) + 1)
        inv_w2 = 1.0 / (width * width)
        amp = strength * fade * fade
        for j in range(j0, j1 + 1):
            gy = self.py[j]
            base = j * self.nx
            for i in range(i0, i1 + 1):
                ddx = self.px[i] - x
                ddy = gy - y
                d = math.sqrt(ddx * ddx + ddy * ddy)
                if d < 1:
                    continue
                off = d - radius
                if off * off > 4 * width * width:
                    continue
                k = amp * math.exp(-off * off * inv_w2) / d
                self.dx[base + i] += ddx * k
                self.dy[base + i] += ddy * k

    def solve(self):
        n = self.nx * self.ny
        self.dx = [0.0] * n
        self.dy = [0.0] * n
        for s in self.statics:
            self._apply_static(*s)
        for r in self.rings:
            self._apply_ring(*r)
        self.statics = []

    # ------------------------------------------------------------------ drawing
    def draw(self, surf: pygame.Surface, ox: int = 0, oy: int = 0, emphasis: float = 0.0) -> None:
        self.solve()
        nx, ny = self.nx, self.ny
        dx, dy, px, py = self.dx, self.dy, self.px, self.py
        mix = theme.mix
        key = round(emphasis, 2)
        acc = self._lut_acc.get(key)
        if acc is None:
            acc = self._lut_acc[key] = [mix(mix(BASE, BRIGHT, 0.18 + emphasis), BRIGHT, i / 16) for i in range(17)]
        lut = self._lut
        # every fourth line is a little brighter so the lattice has rhythm
        for j in range(ny):
            base = j * nx
            pts = []
            m = 0.0
            for i in range(nx):
                a, b = dx[base + i], dy[base + i]
                pts.append((px[i] + a + ox, py[j] + b + oy))
                if a > m:
                    m = a
                elif -a > m:
                    m = -a
                if b > m:
                    m = b
                elif -b > m:
                    m = -b
            q = int(m * 0.72) if m < 22 else 16
            pygame.draw.lines(surf, (lut if (j % 4) else acc)[q], False, pts, 1)
        for i in range(nx):
            pts = []
            m = 0.0
            for j in range(ny):
                a, b = dx[j * nx + i], dy[j * nx + i]
                pts.append((px[i] + a + ox, py[j] + b + oy))
                if a > m:
                    m = a
                elif -a > m:
                    m = -a
                if b > m:
                    m = b
                elif -b > m:
                    m = -b
            q = int(m * 0.72) if m < 22 else 16
            pygame.draw.lines(surf, (lut if (i % 4) else acc)[q], False, pts, 1)

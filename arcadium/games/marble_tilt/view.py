"""Meshes, palettes and cached geometry for Marble Garden.

Everything static (lawn, hedges, pits, frame, ramp stripes) is merged once per course into a few
meshes, so a frame costs a handful of ``Renderer.add`` calls however big the board is. Board-local
coordinates: x to the right, z away from the player, y up, origin at the middle of the board.
"""

from __future__ import annotations

import math

from ...gfx import three as T

WALL_H = 0.55
PIT_D = 0.55
CHEVRON_PHASES = 8

# lawn stripes, hedge top, hedge side, frame, soil, ramp tint, sky (top, bottom), glow, accent
PALETTES = [
    dict(name="Meadow", floor=((126, 204, 98), (112, 190, 88)), hedge=((72, 160, 88), (58, 140, 76)),
         hedge_side=(38, 108, 64), frame=(176, 122, 78), soil=(118, 80, 56), ramp=(104, 168, 206),
         sky=((28, 66, 120), (150, 212, 222)), glow=(190, 240, 200), accent=(255, 214, 100)),
    dict(name="Dusk", floor=((200, 164, 220), (188, 152, 210)), hedge=((92, 128, 176), (78, 112, 162)),
         hedge_side=(50, 76, 124), frame=(150, 104, 96), soil=(96, 66, 78), ramp=(150, 206, 232),
         sky=((38, 22, 86), (240, 128, 146)), glow=(255, 172, 160), accent=(255, 168, 120)),
    dict(name="Orchard", floor=((226, 200, 122), (214, 188, 108)), hedge=((126, 168, 72), (108, 150, 60)),
         hedge_side=(78, 118, 48), frame=(160, 108, 66), soil=(122, 82, 50), ramp=(150, 198, 214),
         sky=((46, 52, 104), (250, 196, 132)), glow=(255, 214, 150), accent=(255, 120, 130)),
    dict(name="Lantern", floor=((92, 124, 170), (80, 112, 158)), hedge=((52, 140, 140), (42, 124, 128)),
         hedge_side=(26, 80, 92), frame=(90, 78, 110), soil=(46, 44, 72), ramp=(150, 190, 240),
         sky=((6, 10, 32), (48, 58, 118)), glow=(120, 150, 255), accent=(255, 224, 120)),
    dict(name="Aurora", floor=((128, 150, 228), (114, 136, 216)), hedge=((64, 164, 170), (52, 146, 156)),
         hedge_side=(30, 98, 118), frame=(110, 100, 150), soil=(60, 56, 98), ramp=(176, 224, 250),
         sky=((6, 24, 56), (74, 168, 168)), glow=(120, 255, 200), accent=(150, 255, 210)),
]
GEM = (90, 226, 246)
GEM_DARK = (54, 170, 214)
PAD = (255, 176, 60)
FLAG_OFF = (236, 132, 190)
FLAG_ON = (110, 236, 150)
EXIT_GOLD = (255, 214, 100)
BUMPER = (255, 120, 120)
PIT = (12, 9, 22)


class Builder:
    """Collects faces with explicitly oriented normals into one Mesh."""

    def __init__(self):
        self.v: list = []
        self.f: list = []
        self.c: list = []

    def quad(self, pts, color, normal=(0, 1, 0)):
        if T.dot(T._newell(pts), normal) < 0:
            pts = pts[::-1]
        b = len(self.v)
        self.v.extend(pts)
        self.f.append(tuple(range(b, b + len(pts))))
        self.c.append(color)

    def mesh(self):
        return T.Mesh(self.v, self.f, self.c, orient=None)


def shade(c, k):
    return (max(0, min(255, int(c[0] * k))), max(0, min(255, int(c[1] * k))), max(0, min(255, int(c[2] * k))))


def mix(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


def gem_mesh():
    """Slim octahedron with alternating facet tones."""
    h, r = 0.26, 0.17
    top, bot = (0, h, 0), (0, -h * 0.8, 0)
    ring = [(r, 0, 0), (0, 0, r), (-r, 0, 0), (0, 0, -r)]
    verts = [top, bot] + ring
    faces, cols = [], []
    for i in range(4):
        a, b = 2 + i, 2 + (i + 1) % 4
        faces.append((0, b, a))
        cols.append(GEM if i % 2 == 0 else mix(GEM, (255, 255, 255), 0.45))
        faces.append((1, a, b))
        cols.append(GEM_DARK)
    return T.Mesh(verts, faces, cols, orient="center", emissive=[True] * len(faces))


def flag_mesh(color, height=0.8, size=1.0, pole=(232, 232, 240)):
    """A pole with a double-sided pennant and a flat base disc."""
    b = Builder()
    pw = 0.035
    p = T.box(pw * 2, height, pw * 2, pole).transformed(pos=(0, height / 2, 0))
    s = size
    top = height - 0.02
    pts = [(pw, top, 0), (pw, top - 0.3 * s, 0), (0.42 * s, top - 0.15 * s, 0)]
    b.v.extend(pts)
    b.f.extend([(0, 1, 2), (2, 1, 0)])
    b.c.extend([color, shade(color, 0.85)])
    pennant = T.Mesh(b.v, b.f, b.c, orient=None, emissive=[True, True])
    base = Builder()
    n = 10
    ring = [(math.cos(i * math.tau / n) * 0.26, 0.012, math.sin(i * math.tau / n) * 0.26) for i in range(n)]
    base.quad(ring, shade(color, 0.7))
    return T.merge(p, pennant, base.mesh())


def bumper_mesh():
    body = T.cylinder(0.36, 0.5, BUMPER, sides=10, top=(255, 214, 214)).transformed(pos=(0, 0.25, 0))
    cap = T.cylinder(0.2, 0.1, (255, 240, 200), sides=8).transformed(pos=(0, 0.55, 0))
    return T.merge(body, cap)


def _chevron_pts(cx, cz, d, s, off, y=0.012):
    """Arrow-head outline pointing along local direction ``d`` (dx, dz), centred at (cx, cz)."""
    px, pz = -d[1], d[0]
    shape = [(0.17, 0.0), (-0.13, 0.27), (-0.13, 0.13), (0.03, 0.0), (-0.13, -0.13), (-0.13, -0.27)]
    out = []
    for a, bb in shape:
        a, bb = a * s, bb * s
        out.append((cx + d[0] * (a + off) + px * bb, y, cz + d[1] * (a + off) + pz * bb))
    return out


class CourseView:
    """Static scenery for one course plus lazily built animated stripe meshes."""

    def __init__(self, course, index):
        self.course = course
        self.index = index
        self.W, self.H = course.w, course.h
        self.pal = PALETTES[course.world % len(PALETTES)]
        self._chev: dict[int, T.Mesh] = {}
        self.floor = self._build_floor()
        self.pits = self._build_pits()
        self.walls = self._build_walls()
        self.decals = self._build_decals()
        self.base = self._build_base()
        self.exit_flag = flag_mesh(EXIT_GOLD, 1.15, 1.8, (250, 244, 220))
        self.flags_off = flag_mesh(FLAG_OFF, 0.78, 1.3)
        self.flags_on = flag_mesh(FLAG_ON, 0.78, 1.3)

    # -- coordinates
    def local(self, u, v):
        return (u - self.W / 2, self.H / 2 - v)

    def cell_centre(self, cell):
        return self.local(cell[0] + 0.5, cell[1] + 0.5)

    def _is_wall(self, i, j):
        return (i, j) in self.course.walls

    def _is_hole(self, i, j):
        return (i, j) in self.course.holes

    # -- floor
    def _build_floor(self):
        b = Builder()
        W, H = self.W, self.H
        cols = self.pal["floor"]
        for j in range(H):
            z1, z0 = H / 2 - j, H / 2 - j - 1
            i = 0
            while i < W:
                if self._is_hole(i, j):
                    i += 1
                    continue
                k = i
                while k < W and not self._is_hole(k, j):
                    k += 1
                x0, x1 = i - W / 2, k - W / 2
                b.quad([(x0, 0, z0), (x1, 0, z0), (x1, 0, z1), (x0, 0, z1)], cols[j % 2])
                i = k
        return b.mesh()

    def _build_pits(self):
        b = Builder()
        W, H = self.W, self.H
        side = shade(self.pal["soil"], 0.55)
        for j in range(H):
            z1, z0 = H / 2 - j, H / 2 - j - 1
            i = 0
            while i < W:
                if not self._is_hole(i, j):
                    i += 1
                    continue
                k = i
                while k < W and self._is_hole(k, j):
                    k += 1
                x0, x1 = i - W / 2, k - W / 2
                b.quad([(x0, -PIT_D, z0), (x1, -PIT_D, z0), (x1, -PIT_D, z1), (x0, -PIT_D, z1)], PIT)
                # far wall of the pit (the one the camera sees), merged along x
                m = i
                while m < k:
                    if self._is_hole(m, j - 1):
                        m += 1
                        continue
                    n = m
                    while n < k and not self._is_hole(n, j - 1):
                        n += 1
                    xa, xb = m - W / 2, n - W / 2
                    b.quad([(xa, 0, z1), (xb, 0, z1), (xb, -PIT_D, z1), (xa, -PIT_D, z1)], side, (0, 0, -1))
                    m = n
                i = k
        # side walls, one per hole cell that borders floor
        for j in range(H):
            z1, z0 = H / 2 - j, H / 2 - j - 1
            for i in range(W):
                if not self._is_hole(i, j):
                    continue
                if not self._is_hole(i - 1, j):
                    x = i - W / 2
                    b.quad([(x, 0, z0), (x, 0, z1), (x, -PIT_D, z1), (x, -PIT_D, z0)], side, (1, 0, 0))
                if not self._is_hole(i + 1, j):
                    x = i + 1 - W / 2
                    b.quad([(x, 0, z0), (x, 0, z1), (x, -PIT_D, z1), (x, -PIT_D, z0)], side, (-1, 0, 0))
        return b.mesh() if b.f else None

    # -- hedges
    def _build_walls(self):
        b = Builder()
        W, H = self.W, self.H
        top_cols = self.pal["hedge"]
        side = self.pal["hedge_side"]
        chunk = 3
        for j in range(H):
            z1, z0 = H / 2 - j, H / 2 - j - 1
            i = 0
            n_run = 0
            while i < W:
                if not self._is_wall(i, j):
                    i += 1
                    continue
                k = i
                while k < W and self._is_wall(k, j) and k - i < chunk:
                    k += 1
                x0, x1 = i - W / 2, k - W / 2
                tc = top_cols[(i // chunk + j + n_run) % 2]
                b.quad([(x0, WALL_H, z0), (x1, WALL_H, z0), (x1, WALL_H, z1), (x0, WALL_H, z1)], tc)
                n_run += 1
                # south face for the cells in this chunk whose southern neighbour is open
                m = i
                while m < k:
                    if self._is_wall(m, j + 1):
                        m += 1
                        continue
                    n = m
                    while n < k and not self._is_wall(n, j + 1):
                        n += 1
                    xa, xb = m - W / 2, n - W / 2
                    b.quad([(xa, 0, z0), (xb, 0, z0), (xb, WALL_H, z0), (xa, WALL_H, z0)], side, (0, 0, -1))
                    m = n
                i = k
            for i in range(W):
                if not self._is_wall(i, j):
                    continue
                if not self._is_wall(i - 1, j):
                    x = i - W / 2
                    b.quad([(x, 0, z0), (x, 0, z1), (x, WALL_H, z1), (x, WALL_H, z0)], side, (-1, 0, 0))
                if not self._is_wall(i + 1, j):
                    x = i + 1 - W / 2
                    b.quad([(x, 0, z0), (x, 0, z1), (x, WALL_H, z1), (x, WALL_H, z0)], side, (1, 0, 0))
        return b.mesh() if b.f else None

    # -- decals (ramp tint, pad cells, exit ring, start mark)
    def _build_decals(self):
        b = Builder()
        W, H = self.W, self.H
        c = self.course
        tint = self.pal["ramp"]
        floor = self.pal["floor"]
        # ramps: one tinted quad per run of equal direction along a row
        for j in range(H):
            i = 0
            while i < W:
                d = c.ramps.get((i, j))
                if d is None:
                    i += 1
                    continue
                k = i
                while k < W and c.ramps.get((k, j)) == d:
                    k += 1
                z1, z0 = H / 2 - j - 0.03, H / 2 - j - 0.97
                x0, x1 = i - W / 2 + 0.03, k - W / 2 - 0.03
                col = mix(floor[j % 2], tint, 0.62)
                b.quad([(x0, 0.006, z0), (x1, 0.006, z0), (x1, 0.006, z1), (x0, 0.006, z1)], col)
                i = k
        for (i, j), _d in c.pads.items():
            x0, z0 = i - W / 2 + 0.06, H / 2 - j - 0.94
            b.quad([(x0, 0.006, z0), (x0 + 0.88, 0.006, z0), (x0 + 0.88, 0.006, z0 + 0.88), (x0, 0.006, z0 + 0.88)],
                   (96, 56, 20))
            b.quad([(x0 + 0.05, 0.008, z0 + 0.05), (x0 + 0.83, 0.008, z0 + 0.05), (x0 + 0.83, 0.008, z0 + 0.83),
                    (x0 + 0.05, 0.008, z0 + 0.83)], PAD)
        # exit: dark hole ringed in gold and white
        ex, ez = self.cell_centre(c.exit)
        n = 12
        for i in range(n):
            a0, a1 = i * math.tau / n, (i + 1) * math.tau / n
            ro, ri = 0.47, 0.34
            col = EXIT_GOLD if i % 2 == 0 else (255, 246, 214)
            b.quad([(ex + math.cos(a0) * ri, 0.008, ez + math.sin(a0) * ri),
                    (ex + math.cos(a1) * ri, 0.008, ez + math.sin(a1) * ri),
                    (ex + math.cos(a1) * ro, 0.008, ez + math.sin(a1) * ro),
                    (ex + math.cos(a0) * ro, 0.008, ez + math.sin(a0) * ro)], col)
        b.quad([(ex + math.cos(i * math.tau / n) * 0.34, 0.01, ez + math.sin(i * math.tau / n) * 0.34)
                for i in range(n)], (26, 16, 44))
        # start mark: a faint ring
        sx, sz = self.cell_centre(c.start)
        n = 10
        for i in range(n):
            if i % 2:
                continue
            a0, a1 = i * math.tau / n, (i + 1) * math.tau / n
            ro, ri = 0.4, 0.33
            b.quad([(sx + math.cos(a0) * ri, 0.007, sz + math.sin(a0) * ri),
                    (sx + math.cos(a1) * ri, 0.007, sz + math.sin(a1) * ri),
                    (sx + math.cos(a1) * ro, 0.007, sz + math.sin(a1) * ro),
                    (sx + math.cos(a0) * ro, 0.007, sz + math.sin(a0) * ro)],
                   shade(self.pal["floor"][c.start[1] % 2], 0.84))
        return b.mesh()

    def chevrons(self, phase):
        """Animated arrow-heads for ramps and speed pads; ``phase`` in 0..CHEVRON_PHASES-1."""
        m = self._chev.get(phase)
        if m is not None:
            return m
        b = Builder()
        c = self.course
        p = phase / CHEVRON_PHASES
        floor = self.pal["floor"]
        for (i, j), d in c.ramps.items():
            cx, cz = self.cell_centre((i, j))
            ld = (d[0], -d[1])
            base = mix(floor[j % 2], self.pal["ramp"], 0.62)
            for q in (p, (p + 0.5) % 1.0):
                off = (q - 0.5) * 0.7
                k = math.sin(math.pi * q) ** 0.7
                b.quad(_chevron_pts(cx, cz, ld, 0.82, off), mix(base, (240, 252, 255), 0.25 + 0.7 * k), (0, 1, 0))
        for (i, j), d in c.pads.items():
            cx, cz = self.cell_centre((i, j))
            ld = (d[0], -d[1])
            for n, off in enumerate((-0.2, 0.18)):
                k = 0.5 + 0.5 * math.sin((p - n * 0.25) * math.tau)
                b.quad(_chevron_pts(cx, cz, ld, 0.8, off, 0.014), mix((255, 120, 30), (255, 252, 220), k), (0, 1, 0))
        m = b.mesh() if b.f else None
        self._chev[phase] = m or False
        return m

    # -- frame and floating island
    def _build_base(self):
        W, H = self.W, self.H
        pal = self.pal
        w, d = W + 0.7, H + 0.7
        frame = T.box(w, 0.9, d, pal["frame"], top=shade(pal["frame"], 1.08), sides=shade(pal["soil"], 1.1),
                      bottom=shade(pal["soil"], 0.5)).transformed(pos=(0, -0.45 - 0.005, 0))
        # tapered rock under the frame: steep so its front slopes stay visible from above
        top_y, bot_y = -0.91, -3.2
        tw, td = w / 2 - 0.1, d / 2 - 0.1
        bw, bd = w * 0.26, d * 0.2
        verts = [(-tw, top_y, -td), (tw, top_y, -td), (tw, top_y, td), (-tw, top_y, td),
                 (-bw, bot_y, -bd), (bw, bot_y, -bd), (bw, bot_y, bd), (-bw, bot_y, bd)]
        soil = pal["soil"]
        faces = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)]
        cols = [shade(soil, 1.05), shade(soil, 0.8), shade(soil, 0.7), shade(soil, 0.9), shade(soil, 0.5)]
        rock = T.Mesh(verts, faces, cols, orient="center")
        return T.merge(frame, rock)

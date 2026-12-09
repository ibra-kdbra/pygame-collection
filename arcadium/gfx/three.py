"""A small flat-shaded 3D renderer for low-poly games.

Everything is drawn with 2D polygons: meshes are transformed and lit in pure
Python, sorted back to front (painter's algorithm) and filled with
``pygame.draw.polygon``. That keeps it portable (it runs unchanged in the
browser build) and fast enough for stylised scenes of a few hundred visible
faces.

Coordinate system: x to the right, y up, z forward (away from the viewer).
Angles are radians. ``yaw`` turns right, ``pitch`` tilts up, ``roll`` banks.

Typical use::

    cam = Camera((0, 3, -8)); cam.look_at((0, 0, 0))
    r = Renderer(fog=(theme.BG, 20, 60))
    r.begin(cam)
    r.add(ground, layer=0)
    r.add(cube_mesh, pos=(0, 1, 0), rot=(t, 0, 0))
    r.flush(surface)
"""

from __future__ import annotations

import math
from operator import itemgetter

import pygame

Vec3 = tuple[float, float, float]

# The GPU presenter while GPU effects are on (set by the app). Renderers then record what is queued
# and the presenter draws it with OpenGL when they flush onto its frame; anywhere else (launcher
# thumbnails, small previews) the record is replayed through the software path below.
GPU = None

_first = itemgetter(0)


# --------------------------------------------------------------------------- vector helpers


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def scale(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def length(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def normalize(a):
    n = length(a)
    return (0.0, 0.0, 0.0) if n == 0 else (a[0] / n, a[1] / n, a[2] / n)


def lerp3(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


# --------------------------------------------------------------------------- matrices (row-major 3x3 tuples)

IDENTITY = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)


def mat_mul(a, b):
    return (
        a[0] * b[0] + a[1] * b[3] + a[2] * b[6], a[0] * b[1] + a[1] * b[4] + a[2] * b[7], a[0] * b[2] + a[1] * b[5] + a[2] * b[8],
        a[3] * b[0] + a[4] * b[3] + a[5] * b[6], a[3] * b[1] + a[4] * b[4] + a[5] * b[7], a[3] * b[2] + a[4] * b[5] + a[5] * b[8],
        a[6] * b[0] + a[7] * b[3] + a[8] * b[6], a[6] * b[1] + a[7] * b[4] + a[8] * b[7], a[6] * b[2] + a[7] * b[5] + a[8] * b[8],
    )


def mat_apply(m, v):
    x, y, z = v
    return (m[0] * x + m[1] * y + m[2] * z, m[3] * x + m[4] * y + m[5] * z, m[6] * x + m[7] * y + m[8] * z)


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return (c, 0.0, s, 0.0, 1.0, 0.0, -s, 0.0, c)


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return (1.0, 0.0, 0.0, 0.0, c, s, 0.0, -s, c)


def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return (c, -s, 0.0, s, c, 0.0, 0.0, 0.0, 1.0)


def rotation(yaw=0.0, pitch=0.0, roll=0.0):
    """Object orientation: roll first, then pitch, then yaw."""
    m = IDENTITY
    if roll:
        m = rot_z(roll)
    if pitch:
        m = mat_mul(rot_x(pitch), m)
    if yaw:
        m = mat_mul(rot_y(yaw), m)
    return m


def forward(yaw, pitch=0.0):
    """Unit vector an object with this yaw/pitch is facing."""
    cp = math.cos(pitch)
    return (math.sin(yaw) * cp, math.sin(pitch), math.cos(yaw) * cp)


# --------------------------------------------------------------------------- meshes


def _newell(points):
    """Robust polygon normal (works for quads and n-gons, any winding)."""
    nx = ny = nz = 0.0
    n = len(points)
    for i in range(n):
        x0, y0, z0 = points[i]
        x1, y1, z1 = points[(i + 1) % n]
        nx += (y0 - y1) * (z0 + z1)
        ny += (z0 - z1) * (x0 + x1)
        nz += (x0 - x1) * (y0 + y1)
    return normalize((nx, ny, nz))


class Mesh:
    """Vertices + polygon faces (index tuples) with one colour per face.

    Faces are oriented so their normals point away from the mesh centre
    (``orient="center"``), which is right for every convex primitive here.
    Pass ``orient=None`` when the faces are already wound correctly.
    """

    __slots__ = ("verts", "faces", "colors", "normals", "radius", "emissive", "center")

    def __init__(self, verts, faces, colors=None, color=(200, 200, 200), orient="center", emissive=None):
        self.verts = [(float(v[0]), float(v[1]), float(v[2])) for v in verts]
        self.faces = [tuple(f) for f in faces]
        if colors is None:
            colors = [color] * len(self.faces)
        self.colors = [tuple(c[:3]) for c in colors]
        self.emissive = list(emissive) if emissive else [False] * len(self.faces)
        n = max(1, len(self.verts))
        self.center = (sum(v[0] for v in self.verts) / n, sum(v[1] for v in self.verts) / n,
                       sum(v[2] for v in self.verts) / n)
        normals = []
        for i, f in enumerate(self.faces):
            pts = [self.verts[j] for j in f]
            nrm = _newell(pts)
            if orient == "center":
                c = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts),
                     sum(p[2] for p in pts) / len(pts))
                if dot(nrm, sub(c, self.center)) < 0:
                    self.faces[i] = f = tuple(reversed(f))
                    nrm = (-nrm[0], -nrm[1], -nrm[2])
            normals.append(nrm)
        self.normals = normals
        self.radius = max((length(v) for v in self.verts), default=0.0)

    def recolor(self, color):
        """Copy of this mesh with every face in one colour."""
        return Mesh(self.verts, self.faces, [color] * len(self.faces), orient=None, emissive=self.emissive)

    def transformed(self, pos=(0, 0, 0), rot=None, size=1.0):
        """Bake a transform into a new mesh (for building static scenery)."""
        m = _model_matrix(rot)
        sx, sy, sz = _scale3(size)
        verts = [add(mat_apply(m, (v[0] * sx, v[1] * sy, v[2] * sz)), pos) for v in self.verts]
        return Mesh(verts, self.faces, self.colors, orient=None, emissive=self.emissive)


def merge(*meshes):
    """Combine several meshes (already positioned) into one, keeping face orientation."""
    verts, faces, colors, emissive = [], [], [], []
    for m in meshes:
        base = len(verts)
        verts.extend(m.verts)
        faces.extend(tuple(i + base for i in f) for f in m.faces)
        colors.extend(m.colors)
        emissive.extend(m.emissive)
    return Mesh(verts, faces, colors, orient=None, emissive=emissive)


def box(w=1.0, h=1.0, d=1.0, color=(200, 200, 200), top=None, sides=None, bottom=None):
    """Axis-aligned box centred on the origin. ``top``/``sides`` override face colours."""
    x, y, z = w / 2, h / 2, d / 2
    v = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    faces = [(0, 1, 2, 3), (5, 4, 7, 6), (4, 0, 3, 7), (1, 5, 6, 2), (3, 2, 6, 7), (4, 5, 1, 0)]
    side = sides or color
    colors = [side, side, side, side, top or color, bottom or side]
    return Mesh(v, faces, colors)


def pyramid(base=1.0, height=1.0, color=(200, 200, 200), sides=4):
    """Pyramid / cone with ``sides`` faces, base centred at y=0."""
    r = base / 2 / math.cos(math.pi / sides) if sides == 4 else base / 2
    off = math.pi / sides if sides == 4 else 0.0
    v = [(math.cos(off + i * math.tau / sides) * r, 0.0, math.sin(off + i * math.tau / sides) * r) for i in range(sides)]
    v.append((0.0, height, 0.0))
    faces = [(i, (i + 1) % sides, sides) for i in range(sides)] + [tuple(range(sides))]
    return Mesh(v, faces, color=color)


def cone(radius=0.5, height=1.0, color=(200, 200, 200), sides=10):
    return pyramid(radius * 2, height, color, sides)


def prism(radius=0.5, height=1.0, color=(200, 200, 200), sides=8, top=None, rotation_offset=0.0):
    """Regular n-sided prism (a low-poly cylinder), centred on the origin."""
    h = height / 2
    ring = [(math.cos(rotation_offset + i * math.tau / sides) * radius,
             math.sin(rotation_offset + i * math.tau / sides) * radius) for i in range(sides)]
    v = [(x, -h, z) for x, z in ring] + [(x, h, z) for x, z in ring]
    faces = [(i, (i + 1) % sides, sides + (i + 1) % sides, sides + i) for i in range(sides)]
    faces += [tuple(range(sides - 1, -1, -1)), tuple(range(sides, sides * 2))]
    colors = [color] * sides + [color, top or color]
    return Mesh(v, faces, colors)


def cylinder(radius=0.5, height=1.0, color=(200, 200, 200), sides=12, top=None):
    return prism(radius, height, color, sides, top)


def sphere(radius=0.5, color=(200, 200, 200), detail=1, colors=None):
    """Icosphere: ``detail`` 0 = 20 faces, 1 = 80, 2 = 320."""
    t = (1 + math.sqrt(5)) / 2
    verts = [normalize(p) for p in [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t),
                                    (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
             (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5),
             (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    for _ in range(detail):
        cache: dict = {}

        def mid(a, b, cache=cache):
            key = (a, b) if a < b else (b, a)
            if key not in cache:
                verts.append(normalize(lerp3(verts[a], verts[b], 0.5)))
                cache[key] = len(verts) - 1
            return cache[key]

        new = []
        for a, b, c in faces:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            new += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = new
    verts = [scale(v, radius) for v in verts]
    if colors:
        cols = [colors[i % len(colors)] for i in range(len(faces))]
        return Mesh(verts, faces, cols)
    return Mesh(verts, faces, color=color)


def plane(w=1.0, d=1.0, color=(200, 200, 200)):
    """Flat upward-facing quad at y=0."""
    x, z = w / 2, d / 2
    return Mesh([(-x, 0, -z), (x, 0, -z), (x, 0, z), (-x, 0, z)], [(3, 2, 1, 0)], color=color, orient=None)


def grid_plane(w, d, nx, nz, color, alt=None):
    """Ground made of ``nx * nz`` tiles (checkered with ``alt``).

    Splitting the ground into tiles is what makes painter's sorting work for
    objects standing on it.
    """
    verts, faces, colors = [], [], []
    tw, td = w / nx, d / nz
    for iz in range(nz):
        for ix in range(nx):
            x0, z0 = -w / 2 + ix * tw, -d / 2 + iz * td
            b = len(verts)
            verts += [(x0, 0, z0), (x0 + tw, 0, z0), (x0 + tw, 0, z0 + td), (x0, 0, z0 + td)]
            faces.append((b + 3, b + 2, b + 1, b))
            colors.append(alt if alt is not None and (ix + iz) % 2 else color)
    return Mesh(verts, faces, colors, orient=None)


def extrude(outline, height, color=(200, 200, 200), top=None, side=None):
    """Extrude a 2D polygon ``[(x, z), ...]`` upwards from y=0 to y=height.

    Works for concave outlines too: caps are drawn as single polygons.
    """
    n = len(outline)
    area = sum(outline[i][0] * outline[(i + 1) % n][1] - outline[(i + 1) % n][0] * outline[i][1] for i in range(n))
    ccw = area > 0
    verts = [(x, 0.0, z) for x, z in outline] + [(x, float(height), z) for x, z in outline]
    faces, colors = [], []
    for i in range(n):
        j = (i + 1) % n
        f = (i, j, n + j, n + i)
        ex, ez = outline[j][0] - outline[i][0], outline[j][1] - outline[i][1]
        out = (ez, 0.0, -ex) if ccw else (-ez, 0.0, ex)
        pts = [verts[k] for k in f]
        if dot(_newell(pts), out) < 0:
            f = tuple(reversed(f))
        faces.append(f)
        colors.append(side or color)
    bottom = tuple(range(n))
    topf = tuple(range(n, 2 * n))
    if _newell([verts[k] for k in topf])[1] < 0:
        topf = tuple(reversed(topf))
    if _newell([verts[k] for k in bottom])[1] > 0:
        bottom = tuple(reversed(bottom))
    faces += [topf, bottom]
    colors += [top or color, side or color]
    return Mesh(verts, faces, colors, orient=None)


# --------------------------------------------------------------------------- camera


class Camera:
    """Position + yaw/pitch/roll and a vertical field of view in degrees."""

    def __init__(self, pos=(0.0, 2.0, -6.0), yaw=0.0, pitch=0.0, fov=70.0, roll=0.0):
        self.pos = tuple(float(c) for c in pos)
        self.yaw = yaw
        self.pitch = pitch
        self.roll = roll
        self.fov = fov

    def look_at(self, target):
        dx, dy, dz = sub(target, self.pos)
        self.yaw = math.atan2(dx, dz)
        self.pitch = math.atan2(dy, math.hypot(dx, dz))
        return self

    @property
    def forward(self):
        return forward(self.yaw, self.pitch)

    def view_matrix(self):
        m = mat_mul(rot_x(-self.pitch), rot_y(-self.yaw))
        if self.roll:
            m = mat_mul(rot_z(-self.roll), m)
        return m


# --------------------------------------------------------------------------- renderer


def _model_matrix(rot):
    if rot is None:
        return IDENTITY
    if len(rot) == 9:
        return rot
    return rotation(*rot)


def _scale3(size):
    if isinstance(size, (int, float)):
        return (float(size), float(size), float(size))
    return (float(size[0]), float(size[1]), float(size[2]))


def _clip_near(pts, near):
    """Clip a camera-space polygon against the plane z = near."""
    out = []
    n = len(pts)
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        ain, bin_ = a[2] >= near, b[2] >= near
        if ain:
            out.append(a)
        if ain != bin_:
            t = (near - a[2]) / (b[2] - a[2])
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, near))
    return out


def _clip_edge(pts, axis, value, keep_greater):
    out = []
    n = len(pts)
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        ain = (a[axis] >= value) if keep_greater else (a[axis] <= value)
        bin_ = (b[axis] >= value) if keep_greater else (b[axis] <= value)
        if ain:
            out.append(a)
        if ain != bin_:
            t = (value - a[axis]) / (b[axis] - a[axis])
            if axis == 0:
                out.append((value, a[1] + (b[1] - a[1]) * t))
            else:
                out.append((a[0] + (b[0] - a[0]) * t, value))
    return out


def clip_to_rect(pts, x0, y0, x1, y1):
    """Clip a screen polygon to a rectangle.

    Polygons that cross the near plane project to huge coordinates and
    pygame would scan every one of those rows; clipping keeps fills cheap.
    """
    for axis, value, greater in ((0, x0, True), (0, x1, False), (1, y0, True), (1, y1, False)):
        pts = _clip_edge(pts, axis, value, greater)
        if len(pts) < 3:
            return pts
    return pts


class Renderer:
    """Collects polygons for one frame, then sorts and draws them.

    ``light`` is the direction light travels (towards the scene); ``ambient``
    and ``diffuse`` set the shading range. ``fog=(color, start, end)`` blends
    faces towards ``color`` with distance and culls beyond ``end``.
    """

    def __init__(self, size=None, light=(-0.4, -1.0, 0.55), ambient=0.42, diffuse=0.62, fog=None,
                 near=0.15, far=None, center=None):
        from ..config import HEIGHT, WIDTH

        self.size = size or (WIDTH, HEIGHT)
        self.center = center or (self.size[0] / 2, self.size[1] / 2)
        self.light = normalize(scale(light, -1))  # stored as direction towards the light
        self.ambient = ambient
        self.diffuse = diffuse
        self.fog = fog
        self.near = near
        self.far = far if far is not None else (fog[2] if fog else 200.0)
        self.camera = Camera()
        self._layers: dict[int, list] = {}
        self._shadows: list = []
        self._view = IDENTITY
        self._focal = 1.0
        self.faces_drawn = 0
        self._records = None

    # -- frame setup

    def begin(self, camera: Camera) -> None:
        self.camera = camera
        self._view = camera.view_matrix()
        self._focal = (self.size[1] / 2) / math.tan(math.radians(camera.fov) / 2)
        self._tan_x = (self.size[0] / 2) / self._focal
        self._tan_y = (self.size[1] / 2) / self._focal
        self._layers = {}
        self._shadows = []
        self._records = [] if GPU is not None and getattr(GPU, "can_draw_3d", False) else None

    def to_view(self, p):
        return mat_apply(self._view, sub(p, self.camera.pos))

    def project(self, p):
        """World point -> (screen_x, screen_y, depth), or None when behind the camera."""
        x, y, z = self.to_view(p)
        if z < self.near:
            return None
        f = self._focal / z
        return (self.center[0] + x * f, self.center[1] - y * f, z)

    def pixels_per_unit(self, depth):
        return self._focal / max(depth, self.near)

    def horizon_y(self):
        """Screen row of the horizon for the current camera pitch."""
        return self.center[1] + self._focal * math.tan(self.camera.pitch)

    # -- colour

    def _shade(self, color, nx, ny, nz, depth, emissive):
        r, g, b = color
        if not emissive:
            lx, ly, lz = self.light
            k = nx * lx + ny * ly + nz * lz
            # Hemisphere ambient: faces pointing up catch a bit more sky light.
            k = self.ambient * (0.82 + 0.18 * ny) + self.diffuse * (k if k > 0 else 0.0)
            r, g, b = r * k, g * k, b * k
        fog = self.fog
        if fog and depth > fog[1]:
            t = (depth - fog[1]) / (fog[2] - fog[1])
            if t > 1:
                t = 1.0
            fc = fog[0]
            r += (fc[0] - r) * t
            g += (fc[1] - g) * t
            b += (fc[2] - b) * t
        return (255 if r > 255 else int(r), 255 if g > 255 else int(g), 255 if b > 255 else int(b))

    def fog_color(self, color, depth):
        """Fog a colour by depth only (for sprites/points drawn by the game)."""
        return self._shade(color, 0, 1, 0, depth, True)

    # -- submitting geometry

    def add(self, mesh: Mesh, pos=(0.0, 0.0, 0.0), rot=None, size=1.0, color=None, emissive=False,
            outline=None, layer=1, cull=True, depth_bias=0.0, tint=None, solid=False):
        """Queue a mesh instance.

        ``rot`` is ``(yaw, pitch, roll)`` or a 3x3 matrix. ``size`` is a number
        or per-axis tuple. ``color`` replaces every face colour, ``tint`` is
        multiplied in. ``outline`` draws polygon edges in that colour.
        ``solid`` sorts the whole mesh by its centre instead of face by face, which
        keeps stacked or touching convex objects (tower floors, crates) in order.
        """
        if self._records is not None:
            self._records.append(("add", mesh, pos, rot, size, color, emissive, outline, layer, cull, depth_bias,
                                  tint, solid))
            return
        cam = self.camera
        view = self._view
        rel = (pos[0] - cam.pos[0], pos[1] - cam.pos[1], pos[2] - cam.pos[2])
        tx, ty, tz = mat_apply(view, rel)
        sx, sy, sz = _scale3(size)
        rad = mesh.radius * max(abs(sx), abs(sy), abs(sz))
        # Bounding-sphere culling against the near/far planes and the view cone.
        if tz + rad < self.near or tz - rad > self.far:
            return
        if abs(tx) - rad > (tz + rad) * self._tan_x + rad or abs(ty) - rad > (tz + rad) * self._tan_y + rad:
            return
        model = _model_matrix(rot)
        m = mat_mul(view, model)
        m0, m1, m2, m3, m4, m5, m6, m7, m8 = m
        # Fold the scale into the matrix columns for vertices.
        a0, a1, a2 = m0 * sx, m1 * sy, m2 * sz
        a3, a4, a5 = m3 * sx, m4 * sy, m5 * sz
        a6, a7, a8 = m6 * sx, m7 * sy, m8 * sz
        cv = [(a0 * x + a1 * y + a2 * z + tx, a3 * x + a4 * y + a5 * z + ty, a6 * x + a7 * y + a8 * z + tz)
              for x, y, z in mesh.verts]
        # Normals: model rotation only (world space for lighting), with inverse scale.
        r0, r1, r2, r3, r4, r5, r6, r7, r8 = model
        isx, isy, isz = 1.0 / sx if sx else 0.0, 1.0 / sy if sy else 0.0, 1.0 / sz if sz else 0.0
        uniform = sx == sy == sz
        near = self.near
        far = self.far
        focal = self._focal
        cx, cy = self.center
        # Screen bounds (with slack for shake offsets) used to drop and clip faces.
        bx0, by0, bx1, by1 = -32.0, -32.0, self.size[0] + 32.0, self.size[1] + 32.0
        bucket = self._layers.setdefault(layer, [])
        verts = cv
        normals = mesh.normals
        colors = mesh.colors
        emis = mesh.emissive
        shade = self._shade
        tr = tint
        for i, face in enumerate(mesh.faces):
            nx, ny, nz = normals[i]
            if not uniform:
                nx, ny, nz = nx * isx, ny * isy, nz * isz
            wx = r0 * nx + r1 * ny + r2 * nz
            wy = r3 * nx + r4 * ny + r5 * nz
            wz = r6 * nx + r7 * ny + r8 * nz
            if not uniform:
                ln = math.sqrt(wx * wx + wy * wy + wz * wz) or 1.0
                wx, wy, wz = wx / ln, wy / ln, wz / ln
            p0 = verts[face[0]]
            if cull:
                # View-space normal dotted with the vector to the face: back faces point away.
                vx = view[0] * wx + view[1] * wy + view[2] * wz
                vy = view[3] * wx + view[4] * wy + view[5] * wz
                vz = view[6] * wx + view[7] * wy + view[8] * wz
                if vx * p0[0] + vy * p0[1] + vz * p0[2] >= 0:
                    continue
            pts = [verts[j] for j in face]
            zmin = min(p[2] for p in pts)
            if zmin < near:
                if max(p[2] for p in pts) < near:
                    continue
                pts = _clip_near(pts, near)
                if len(pts) < 3:
                    continue
            depth = sum(p[2] for p in pts) / len(pts)
            if depth > far:
                continue
            base = color or colors[i]
            if tr is not None:
                base = (base[0] * tr[0] // 255, base[1] * tr[1] // 255, base[2] * tr[2] // 255)
            col = shade(base, wx, wy, wz, depth, emissive or emis[i])
            screen = [(cx + p[0] * focal / p[2], cy - p[1] * focal / p[2]) for p in pts]
            xs = [q[0] for q in screen]
            ys = [q[1] for q in screen]
            mnx, mxx, mny, mxy = min(xs), max(xs), min(ys), max(ys)
            if mxx < bx0 or mnx > bx1 or mxy < by0 or mny > by1:
                continue
            if mnx < bx0 - 64 or mxx > bx1 + 64 or mny < by0 - 64 or mxy > by1 + 64:
                screen = clip_to_rect(screen, bx0, by0, bx1, by1)
                if len(screen) < 3:
                    continue
            bucket.append(((tz if solid else depth) + depth_bias, col, screen, outline))

    def add_line(self, a, b, color, width=2, layer=1, fog=True):
        """3D line segment (clipped to the near plane)."""
        if self._records is not None:
            self._records.append(("line", a, b, color, width, layer, fog))
            return
        va, vb = self.to_view(a), self.to_view(b)
        near = self.near
        if va[2] < near and vb[2] < near:
            return
        if va[2] < near or vb[2] < near:
            t = (near - va[2]) / (vb[2] - va[2])
            cut = lerp3(va, vb, t)
            if va[2] < near:
                va = cut
            else:
                vb = cut
        depth = (va[2] + vb[2]) / 2
        if depth > self.far:
            return
        f = self._focal
        cx, cy = self.center
        pa = (cx + va[0] * f / va[2], cy - va[1] * f / va[2])
        pb = (cx + vb[0] * f / vb[2], cy - vb[1] * f / vb[2])
        col = self.fog_color(color, depth) if fog else color
        self._layers.setdefault(layer, []).append((depth, col, (pa, pb), ("line", width)))

    def add_sprite(self, pos, draw_fn, layer=1, depth_bias=0.0):
        """Queue a custom draw callback ``draw_fn(surf, x, y, pixels_per_unit, depth)`` at a world point.

        Lets games draw glows, particles or billboards correctly interleaved
        with geometry. With GPU effects on, sprites are drawn over the 3D scene, in depth order.
        """
        if self._records is not None:
            self._records.append(("sprite", pos, draw_fn, layer, depth_bias))
            return
        p = self.project(pos)
        if p is None or p[2] > self.far:
            return
        x, y, z = p
        self._layers.setdefault(layer, []).append((z + depth_bias, None, (x, y, self._focal / z), draw_fn))

    def add_shadow(self, pos, radius, alpha=80, segments=12, color=(0, 0, 0)):
        """Soft-edged blob shadow on the ground under an object (drawn after layer 0)."""
        if self._records is not None:
            self._records.append(("shadow", pos, radius, alpha, segments, color))
            return
        x, y, z = pos
        pts = []
        for i in range(segments):
            a = i * math.tau / segments
            p = self.project((x + math.cos(a) * radius, y, z + math.sin(a) * radius))
            if p is None:
                return
            pts.append((p[0], p[1]))
        self._shadows.append((pts, alpha, color))

    # -- drawing

    def flush(self, surf: pygame.Surface, offset=(0, 0)) -> int:
        """Sort and draw everything queued since ``begin``. Returns faces drawn."""
        if self._records is not None:
            records, self._records = self._records, None
            gpu = GPU
            if gpu is not None and surf is gpu.surface:
                drawn = gpu.draw_3d(self, records, offset, surf)
                if drawn is not None:
                    return drawn
            self._replay(records)
        ox, oy = offset
        drawn = 0
        poly = pygame.draw.polygon
        lines = pygame.draw.lines
        for layer in sorted(self._layers):
            items = self._layers[layer]
            items.sort(key=_first, reverse=True)
            for depth, col, pts, extra in items:
                if col is None:
                    x, y, ppu = pts
                    extra(surf, x + ox, y + oy, ppu, depth)
                    continue
                if extra and extra.__class__ is tuple and extra[0] == "line":
                    pygame.draw.line(surf, col, (pts[0][0] + ox, pts[0][1] + oy), (pts[1][0] + ox, pts[1][1] + oy),
                                     max(1, int(extra[1])))
                    continue
                if ox or oy:
                    pts = [(x + ox, y + oy) for x, y in pts]
                poly(surf, col, pts)
                if extra:
                    lines(surf, extra, True, pts, 1)
                drawn += 1
            if layer == 0 and self._shadows:
                self._draw_shadows(surf, ox, oy)
        if 0 not in self._layers and self._shadows:
            self._draw_shadows(surf, ox, oy)
        self.faces_drawn = drawn
        return drawn

    def _replay(self, records) -> None:
        """Queue recorded calls through the software path (the GPU did not take them)."""
        for rec in records:
            kind = rec[0]
            if kind == "add":
                _, mesh, pos, rot, size, color, emissive, outline, layer, cull, depth_bias, tint, solid = rec
                self.add(mesh, pos, rot, size, color, emissive, outline, layer, cull, depth_bias, tint, solid)
            elif kind == "line":
                self.add_line(*rec[1:])
            elif kind == "sprite":
                self.add_sprite(*rec[1:])
            elif kind == "shadow":
                self.add_shadow(*rec[1:])

    def _draw_shadows(self, surf, ox, oy):
        for pts, alpha, color in self._shadows:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            x0, y0 = int(min(xs)) - 1, int(min(ys)) - 1
            w, h = int(max(xs)) - x0 + 2, int(max(ys)) - y0 + 2
            if w <= 1 or h <= 1 or w > 2000 or h > 2000:
                continue
            s = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.polygon(s, (*color, alpha), [(x - x0, y - y0) for x, y in pts])
            surf.blit(s, (x0 + ox, y0 + oy))
        self._shadows = []


def sky(surf, renderer: Renderer, top, horizon, ground=None, glow=None):
    """Vertical sky gradient that meets the horizon line of the current camera.

    ``ground`` fills below the horizon; ``glow`` adds a soft band at the horizon.
    """
    from . import draw

    w, h = surf.get_size()
    hy = int(renderer.horizon_y())
    if hy > 0:
        grad = draw.vgradient((w, max(2, min(h, hy))), top, horizon)
        surf.blit(grad, (0, 0))
    if ground is not None and hy < h:
        surf.fill(ground, (0, max(0, hy), w, h - max(0, hy)))
    if glow is not None and 0 <= hy <= h:
        band = draw.cached(("sky-band", w, glow), lambda: _band(w, glow))
        surf.blit(band, (0, hy - band.get_height() // 2), special_flags=pygame.BLEND_ADD)


def _band(w, color, height=120):
    s = pygame.Surface((w, height))
    for y in range(height):
        k = 1 - abs(y - height / 2) / (height / 2)
        k = k * k * 0.55
        s.fill((int(color[0] * k), int(color[1] * k), int(color[2] * k)), (0, y, w, 1))
    return s

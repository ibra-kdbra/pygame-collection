"""Tumble Block: tip a 1x2 block across floating platforms until it stands in the goal hole."""

import math

import pygame

from ...gfx import covers, draw, theme
from ..base import Achievement, GameInfo
from .rules import DIRS, LIE_X, LIE_Z, STAND, _roll_block

COVER = covers.path("block_roll")
_SKY = ((24, 40, 96), (110, 170, 200))
_TOP = ((104, 204, 146), (92, 190, 134))
_SIDE = (54, 120, 92)
_BODY = (255, 168, 64)
_CAP = (255, 214, 124)

# the demo block's route over the demo platform (grid moves)
_START = (1, 0)
_ROUTE = [(0, 1), (0, 1), (1, 0), (1, 0)]
_TILES = {(x, z) for x in range(5) for z in range(5)} - {(0, 0), (4, 0), (0, 4), (4, 4)}
_GOAL = (4, 3)
_CYCLE_STEP = 0.5


def _shade(c, k):
    return (min(255, int(c[0] * k)), min(255, int(c[1] * k)), min(255, int(c[2] * k)))


def _poses():
    """Precompute (x, z, orientation) after each route step."""
    x, z, o = _START[0], _START[1], STAND
    out = [(x, z, o)]
    for dx, dz in _ROUTE:
        d = DIRS.index((dx, dz))
        x, z, o = _roll_block(x, z, o, d)
        out.append((x, z, o))
    return out


_POSES = _poses()


def _rot_pts(pts, pivot, axis, th):
    """Rotate points about a horizontal axis through ``pivot`` (Rodrigues), same maths as the game."""
    ax, ay, az = axis
    c, s = math.cos(th), math.sin(th)
    t = 1 - c
    out = []
    for x, y, z in pts:
        x -= pivot[0]
        y -= pivot[1]
        z -= pivot[2]
        rx = (t * ax * ax + c) * x + (t * ax * ay - s * az) * y + (t * ax * az + s * ay) * z
        ry = (t * ax * ay + s * az) * x + (t * ay * ay + c) * y + (t * ay * az - s * ax) * z
        rz = (t * ax * az - s * ay) * x + (t * ay * az + s * ax) * y + (t * az * az + c) * z
        out.append((rx + pivot[0], ry + pivot[1], rz + pivot[2]))
    return out


def _box_pts(cx, cy, cz, hx, hy, hz):
    return [(cx + sx * hx, cy + sy * hy, cz + sz * hz) for sy in (-1, 1) for sz in (-1, 1) for sx in (-1, 1)]


# vertex indices of the six faces of _box_pts and their outward normals
_FACES = (((0, 1, 3, 2), (0, -1, 0)), ((4, 5, 7, 6), (0, 1, 0)), ((0, 1, 5, 4), (0, 0, -1)),
          ((2, 3, 7, 6), (0, 0, 1)), ((0, 2, 6, 4), (-1, 0, 0)), ((1, 3, 7, 5), (1, 0, 0)))


def _hull(points):
    """Convex hull (monotone chain) of 2D points."""
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def thumbnail(surf, t):
    """The cover: the block about to stand up at home, rendered by the engine (``tools/tumble_block_shots.py --cover``)."""
    art = covers.scaled(COVER, surf.get_size())
    if art is None:
        return _drawn(surf, t)
    covers.drift(surf, art, t)


def _drawn(surf, t):
    """Without the cover's file, a hand-projected preview: a block tipping along a floating path to a glowing hole."""
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), _SKY[0], _SKY[1]), (0, 0))
    u = min(w / 9.0, h / 7.2)
    kx, ky = 0.87 * u, 0.5 * u
    ox, oy = w * 0.5, h * 0.5 - 1.3 * u

    def proj(x, y, z):
        return (ox + (x - z) * kx, oy + (x + z) * ky - y * u)

    # tiles, back to front
    for gx, gz in sorted(_TILES, key=lambda c: c[0] + c[1]):
        x0, x1, z0, z1 = gx - 0.5, gx + 0.5, gz - 0.5, gz + 0.5
        top = [proj(x0, 0, z0), proj(x1, 0, z0), proj(x1, 0, z1), proj(x0, 0, z1)]
        th = 0.42
        pygame.draw.polygon(surf, _SIDE, [proj(x0, 0, z1), proj(x1, 0, z1), proj(x1, -th, z1), proj(x0, -th, z1)])
        pygame.draw.polygon(surf, _shade(_SIDE, 0.78), [proj(x1, 0, z0), proj(x1, 0, z1), proj(x1, -th, z1),
                                                        proj(x1, -th, z0)])
        pygame.draw.polygon(surf, _TOP[(gx + gz) % 2], top)
        if (gx, gz) == _GOAL:
            pygame.draw.polygon(surf, (255, 214, 100), [proj(gx - 0.32, 0, gz - 0.32), proj(gx + 0.32, 0, gz - 0.32),
                                                        proj(gx + 0.32, 0, gz + 0.32), proj(gx - 0.32, 0, gz + 0.32)])
            pygame.draw.polygon(surf, (10, 8, 20), [proj(gx - 0.24, 0, gz - 0.24), proj(gx + 0.24, 0, gz - 0.24),
                                                    proj(gx + 0.24, 0, gz + 0.24), proj(gx - 0.24, 0, gz + 0.24)])
    # block pose along the route: ride the current step with an eased tip
    n = len(_ROUTE)
    cyc = (n + 2) * _CYCLE_STEP
    tt = t % cyc
    step = int(tt / _CYCLE_STEP)
    f = (tt - step * _CYCLE_STEP) / _CYCLE_STEP
    if step >= n:
        step, f = n, 0.0
    x, z, o = _POSES[step]
    sink = 0.0
    if step == n:
        sink = min(1.0, (tt - n * _CYCLE_STEP) / (_CYCLE_STEP * 1.5))
    hx, hy, hz = {STAND: (0.45, 1.0, 0.45), LIE_X: (1.0, 0.45, 0.45), LIE_Z: (0.45, 0.45, 1.0)}[o]
    # cell-centre of the pose
    cx = x + (0.5 if o == LIE_X else 0.0)
    cz = z + (0.5 if o == LIE_Z else 0.0)
    pts = _box_pts(cx, hy, cz, hx, hy if o != STAND else 1.0, hz)
    if step < n and f > 0:
        e = f * f * (1.6 - 0.6 * f)
        dx, dz = _ROUTE[step]
        # pivot on the far bottom edge of the footprint
        if dx:
            edge = (x + (1 if o == LIE_X else 0) + 0.5) if dx > 0 else x - 0.5
            pivot = (edge, 0, cz)
        else:
            edge = (z + (1 if o == LIE_Z else 0) + 0.5) if dz > 0 else z - 0.5
            pivot = (cx, 0, edge)
        pts = _rot_pts(pts, pivot, (dz, 0, -dx), e * math.pi / 2)
    if sink:
        k = 1 - sink
        pts = [(cx + (px - cx) * k, py * k, cz + (pz - cz) * k) for px, py, pz in pts]
    if sink < 1:
        hull = _hull([(p[0], p[2]) for p in pts])
        poly = [proj(px, 0, pz) for px, pz in hull]
        xs, ys = [q[0] for q in poly], [q[1] for q in poly]
        x0, y0 = int(min(xs)) - 1, int(min(ys)) - 1
        tmp = pygame.Surface((int(max(xs)) - x0 + 2, int(max(ys)) - y0 + 2), pygame.SRCALPHA)
        pygame.draw.polygon(tmp, (0, 20, 30, int(70 * (1 - sink))), [(q[0] - x0, q[1] - y0) for q in poly])
        surf.blit(tmp, (x0, y0))
    scr = [proj(*p) for p in pts]
    mid = tuple(sum(p[k] for p in pts) / 8 for k in range(3))
    faces = []
    for idx, _n in _FACES:
        fc = tuple(sum(pts[i][k] for i in idx) / 4 - mid[k] for k in range(3))
        # the camera looks down the (-1, -1, -1) diagonal, so a face is visible when it points along (1, 1, 1)
        lit = fc[0] + fc[1] + fc[2]
        if lit > 0:
            faces.append((lit, [scr[i] for i in idx], fc[1]))
    for lit, poly, up in sorted(faces, key=lambda it: it[0]):
        col = _CAP if up > 0.4 else _BODY
        pygame.draw.polygon(surf, _shade(col, 0.62 + 0.38 * min(1.0, lit / 1.6)), poly)
    sx, sy = proj(cx, 0, cz)
    if sink > 0:
        draw.glow(surf, (sx, sy), max(4, int(u * 1.3)), (255, 214, 100), 0.7 * sink)


INFO = GameInfo(
    id="block_roll",
    title="Tumble Block",
    tagline="Tip the block home across floating tiles.",
    description="Roll a 1x2 block edge over edge across floating platforms and finish standing upright on the glowing "
                "hole. Fragile tiles crack under the upright block, switches slide bridges in and out, and "
                "teleporters split the block into two cubes you steer one at a time. 24 handmade levels with par "
                "scores, and hints for when you are stuck.",
    category="3d",
    post_fx={'bloom': 0.3, 'threshold': 0.9, 'white': 0.05, 'vignette': 0.15},
    entry="game:TumbleBlock",
    controls=[("Arrows / WASD", "Roll the block"), ("Swipe / drag", "Roll toward the swipe"),
              ("Q E / LB RB", "Turn the view"), ("Tab / A", "Steer the other cube"), ("U / B", "Undo"),
              ("R / View", "Restart level"), ("H / X", "Show a hint"), ("L / Y", "Level select")],
    color=theme.AMBER,
    thumbnail=thumbnail,
    score_label="Stars",
    higher_is_better=True,
    format_score=lambda v: f"{int(v)}/72",
    music="block_roll",
    order=30,
    year_style="3D rolling puzzle",
    achievements=[
        Achievement("first_clear", "First tumble", "Clear your first level."),
        Achievement("par_clear", "Right on par", "Win three stars without undo, a hint or a fall."),
        Achievement("halfway", "Halfway home", "Clear 12 levels."),
        Achievement("all_clear", "Block master", "Clear all 24 levels."),
        Achievement("star_collector", "Star collector", "Earn 60 stars across all levels."),
    ],
)

"""The launcher's room: the arch of the mark, big enough to play in, and beside it the shelves with a toy for every game.

None of it moves, so it is drawn once and kept as a picture. The wall takes the chosen game's colour, so it is kept apart: the
light the room sends back whatever the wall's colour, and the light it sends back because of the wall."""

from __future__ import annotations

import colorsys
import math

import numpy as np

from ..engine import math3d as m3
from ..engine import mesh
from ..engine.bake import Baked
from ..engine.material import Material
from .toys3d import _brick, _shape

COLS, PITCH = 8, 0.605                               # places on a shelf, and how far apart
LEFT, LOW, STEP, NEAR = -0.34, 0.72, 0.655, 0.16      # the first place on the lowest shelf, how far apart the shelves are, and how near
SMALL = 0.25                                        # a toy's size on the shelf
HERO, HERO_SIZE = (-2.51, 0.72, 0.35), 1.28          # and on the stage: in the middle of the arch as the camera sees it
ARCH = (-2.8, 1.76, 0.22)                           # the arch: its middle, its outer radius and how wide its band is
SPRING, BACK = 2.36, -1.25                           # where its curve starts, and how far back the wall is
FRONT = 2.3                                          # the stage's face
CREAM = (250, 240, 220)


def place(shelf: int, col: int) -> tuple:
    """Where a toy stands: shelf 0 is the top one."""
    return LEFT + col * PITCH, LOW + (4 - shelf) * STEP, NEAR


def small(shelf: int, col: int, top: float) -> np.ndarray:
    """On the shelf, no taller than the shelf above allows (``top`` is its height at full size)."""
    x, y, z = place(shelf, col)
    a = 0.14 + 0.07 * (4 - shelf)                    # the higher the shelf, the more a toy leans out to be seen
    return m3.translate(x, y + SMALL * math.sin(a) * 0.8, z - 0.03) @ m3.rotate_x(a) @ m3.rotate_y(-0.22) @ m3.scale(min(SMALL, 0.44 / top))


def hero() -> np.ndarray:
    return m3.translate(*HERO) @ m3.rotate_y(0.14) @ m3.scale(HERO_SIZE)


def flight(shelf: int, col: int, k: float) -> np.ndarray:
    """The matrix of a toy on its way from the shelf to the stage, ``k`` from 0 to 1."""
    k = min(1.0, max(0.0, k))
    e = 1 - (1 - k) ** 3
    a, b = np.array(place(shelf, col)), np.array(HERO)
    p = a + (b - a) * e + np.array([0, 0.75, 1.1]) * 4 * k * (1 - k) * 0.5
    bounce = 1 + 0.07 * math.sin(k * math.pi * 2) * k
    return m3.translate(*p) @ m3.rotate_y(-0.22 + 0.36 * e) @ m3.scale((SMALL + (HERO_SIZE - SMALL) * e) * bounce)


def wall_colour(rgb) -> tuple:
    """A game's colour as the room's paint: deep enough for cream letters, whatever it was. Linear."""
    h, s, _v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb[:3]))
    if 0.1 < h < 0.2:                                # yellow paint this deep is mud: violet, which sets the yellow sun off
        h = 0.74
    r, g, b = colorsys.hsv_to_rgb(h, min(0.8, s * 0.8 + 0.2), 0.54 if 0.2 < h < 0.5 else 0.66)
    return tuple(float(c) ** 2.2 for c in (r, g, b))


def bulbs() -> list:
    """Where the arch's bulbs are, from its left foot over the top to its right one."""
    x, outer, wide = ARCH
    mid = outer - wide / 2
    side = np.linspace(SPRING - 0.9, SPRING, 4)[:-1]
    bend = [(-mid * math.cos(t), SPRING + mid * math.sin(t)) for t in np.linspace(0, math.pi, 19)]
    return [(x + a, b, BACK + 0.5) for a, b in [(-mid, y) for y in side] + bend + [(mid, y) for y in side[::-1]]]


def _band(outer: float, inner: float, foot: float, spring: float, depth: float, n: int = 48) -> list:
    """An arch's band, as pieces: two uprights and the bend."""
    a = np.linspace(0, math.pi, n + 1)
    path = [(math.cos(t), math.sin(t)) for t in a]
    out = []
    for i in range(n):
        quad = [(inner * path[i][0], inner * path[i][1]), (outer * path[i][0], outer * path[i][1]), (outer * path[i + 1][0], outer * path[i + 1][1]), (inner * path[i + 1][0], inner * path[i + 1][1])]
        out.append(mesh.merge(mesh.extrude(quad, depth)).transformed(m3.translate(0, spring, 0)))
    wide = outer - inner
    for s in (-1, 1):
        out.append(mesh.box(wide, spring - foot, depth).transformed(m3.translate(s * (outer + inner) / 2, (spring + foot) / 2, depth / 2)))
    return out


class Room:
    """All that stands still. ``white`` says how bright the wall's paint is: the picture is made with 1 and with 0."""

    def __init__(self, ctx, white: float):
        mk = lambda d: mesh.Mesh(ctx, d)  # noqa: E731
        lit = tuple(round(255 * white) for _ in range(3))
        dim = tuple(round(148 * white) for _ in range(3))
        wall = Material("wall", base_color=lit, roughness=0.9)
        deep = Material("deep", base_color=dim, roughness=0.9)
        cream = Material("cream", base_color=CREAM, roughness=0.5)
        sun = Material("sun", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 166, 40), emissive_strength=1.5)
        bulb = Material("bulb", base_color=(255, 226, 170), roughness=0.4, emissive=(255, 206, 120), emissive_strength=4.2)
        x, outer, wide = ARCH
        inner = outer - wide

        def paint(r):
            plank = mk(_brick(0.62, 9.0, 0.12, 0.018))
            for i in range(-14, 15):                 # the wall, board by board
                r.draw(plank, wall, m3.translate(i * 0.625, 2.5, BACK - 0.06))
            r.draw(mk(mesh.merge(_band(outer, inner, 0.0, SPRING, 0.42))), cream, m3.translate(x, 0, BACK))
            # inside the arch, a darker place with the mark's sun in it
            disc = mk(mesh.revolve([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)], 96))
            up = m3.rotate_x(math.pi / 2)
            r.draw(disc, deep, m3.translate(x, SPRING, BACK) @ up @ m3.scale(inner + 0.02, 0.02, inner + 0.02))
            r.draw(mk(mesh.box(inner * 2 + 0.04, SPRING, 0.02)), deep, m3.translate(x, SPRING / 2, BACK + 0.01))
            r.draw(disc, sun, m3.translate(x, SPRING + 0.22, BACK + 0.02) @ up @ m3.scale(1.08, 0.05, 1.08))
            globe, cup = mk(_shape("ball")), mk(_shape("rod"))
            for bx, by, bz in bulbs():
                r.draw(cup, cream, m3.translate(bx, by, bz - 0.06) @ up @ m3.scale(0.17, 0.05, 0.17))
                r.draw(globe, bulb, m3.translate(bx, by, bz) @ m3.scale(0.115))
            # the shelves, on cheeks of their own
            span = (COLS - 1) * PITCH
            middle = LEFT + span / 2
            board, lip = mk(_brick(span + 0.78, 0.07, 1.36, 0.02)), mk(_brick(span + 0.8, 0.165, 0.05, 0.02))
            for shelf in range(5):
                _x, y, z = place(shelf, 0)
                r.draw(board, cream, m3.translate(middle, y - 0.036, z - 0.42))
                r.draw(lip, cream, m3.translate(middle, y - 0.075, z + 0.27))
            cheek = mk(_brick(0.075, 5 * STEP + 0.1, 1.5, 0.03))
            for s in (-1, 1):
                r.draw(cheek, cream, m3.translate(middle + s * (span / 2 + 0.41), LOW - 0.1 + 2.5 * STEP, NEAR - 0.44))
            r.draw(mk(_brick(span + 0.95, 0.09, 1.56, 0.03)), cream, m3.translate(middle, LOW + 5 * STEP - 0.03, NEAR - 0.43))
            # the stage's floor, and its face, where the words are
            r.draw(mk(_brick(40.0, 0.12, 4.0, 0.03)), cream, m3.translate(0, 0.655, FRONT - 1.98))
            r.draw(mk(mesh.box(40.0, 4.0, 0.1)), deep, m3.translate(0, -1.42, FRONT - 0.12))
            r.draw(cup, cream, m3.translate(x, 0.72, HERO[2]) @ m3.scale(2.84, 0.06, 2.84))

        self.still = Baked(ctx, paint)

    def draw(self, r) -> None:
        self.still.put(r)

"""The painted cloth behind each toy on the launcher's stage: the place its game happens in, in flat shapes like a toy theatre's.

A cloth is square. The arch shows its middle; its foot is the stage's floor."""

from __future__ import annotations

import math

import numpy as np
import pygame

from ..engine.kept import kept

SIZE = 768
_BIG = 2048                                           # painted at twice the size, for smooth edges


def _rgb(c, k: float = 1.0) -> tuple:
    return tuple(max(0, min(255, round(v * k))) for v in c)


def _fade(s, *stops) -> None:
    """From the top to the foot, evenly through the colours."""
    y = np.linspace(0, len(stops) - 1, 256)
    row = np.stack([np.interp(y, range(len(stops)), [c[i] for c in stops]) for i in range(3)], axis=1)
    strip = pygame.Surface((1, 256), 0, 24)
    for i, c in enumerate(row):
        strip.set_at((0, i), tuple(int(v) for v in c))
    pygame.transform.smoothscale(strip, s.get_size(), s)


def _disc(s, c, x, y, r) -> None:
    pygame.draw.circle(s, c, (x * _BIG, y * _BIG), r * _BIG)


def _poly(s, c, points) -> None:
    pygame.draw.polygon(s, c, [(x * _BIG, y * _BIG) for x, y in points])


def _hills(s, c, y, high, waves, phase) -> None:
    x = np.linspace(0, 1, 90)
    _poly(s, c, [(0, 1), *((a, y - high * (0.6 * math.sin(a * waves + phase) + 0.4 * math.sin(a * waves * 2.3 + phase * 2))) for a in x), (1, 1)])


def _cloud(s, c, x, y, k) -> None:
    for dx, dy, r in ((-0.09, 0.012, 0.045), (-0.035, -0.02, 0.062), (0.04, -0.005, 0.052), (0.095, 0.018, 0.036)):
        _disc(s, c, x + dx * k, y + dy * k, r * k)
    pygame.draw.rect(s, c, ((x - 0.12 * k) * _BIG, (y + 0.012 * k) * _BIG, 0.24 * k * _BIG, 0.045 * k * _BIG), border_radius=int(0.022 * k * _BIG))


def _stars(s, seed, n=46, c=(255, 246, 214)) -> None:
    rng = np.random.default_rng(seed)
    for x, y, r in rng.uniform(0, 1, (n, 3)):
        _disc(s, c, x, y * 0.9, 0.0015 + 0.004 * r ** 3)


# ---------------------------------------------------------------------------- the places
def night_road(s, top, low, sun) -> None:
    _fade(s, top, low, low)
    _stars(s, 4)
    _disc(s, sun, 0.5, 0.5, 0.29)
    for i in range(6):                               # the sun, cut by the haze
        pygame.draw.rect(s, low, (0, (0.5 + i * 0.05) * _BIG, _BIG, (0.007 + 0.005 * i) * _BIG))
    pygame.draw.rect(s, _rgb(top, 0.7), (0, 0.74 * _BIG, _BIG, _BIG))
    for i in range(-14, 15):
        pygame.draw.line(s, sun, ((0.5 + i * 0.045) * _BIG, 0.74 * _BIG), ((0.5 + i * 0.22) * _BIG, _BIG), 7)
    for i in range(6):
        y = 0.74 + 0.26 * (i / 5) ** 1.8
        pygame.draw.line(s, sun, (0, y * _BIG), (_BIG, y * _BIG), 7)


def space(s, top, low, planet) -> None:
    _fade(s, top, low)
    _stars(s, 7, 90)
    _disc(s, planet, 0.7, 0.27, 0.15)
    _disc(s, _rgb(planet, 0.78), 0.735, 0.3, 0.105)
    _disc(s, planet, 0.71, 0.275, 0.1)
    pygame.draw.ellipse(s, _rgb(planet, 1.35), (0.44 * _BIG, 0.235 * _BIG, 0.52 * _BIG, 0.075 * _BIG), 14)
    _disc(s, _rgb(low, 1.6), 0.2, 0.62, 0.055)


def meadow(s, sky, haze, hill) -> None:
    _fade(s, sky, haze, haze)
    _disc(s, (255, 236, 150), 0.72, 0.24, 0.085)
    _cloud(s, (255, 255, 255), 0.3, 0.27, 1.1)
    _cloud(s, (255, 255, 255), 0.62, 0.43, 0.75)
    _hills(s, _rgb(hill, 1.25), 0.66, 0.05, 9, 0.6)
    _hills(s, hill, 0.77, 0.045, 7, 2.6)
    _hills(s, _rgb(hill, 0.8), 0.9, 0.03, 10, 4.4)


def jungle(s, sky, haze, leaf) -> None:
    _fade(s, sky, haze)
    for y, k, seed in ((0.62, 0.62, 1), (0.8, 0.45, 2), (0.98, 0.32, 3)):
        rng = np.random.default_rng(seed)
        c = _rgb(leaf, k * 1.5)
        for i in range(9):
            x = i / 8 + rng.uniform(-0.04, 0.04)
            pygame.draw.rect(s, c, ((x - 0.012) * _BIG, (y - 0.2) * _BIG, 0.024 * _BIG, _BIG))
            for a in np.linspace(-2.9, -0.25, 7):
                tip = x + 0.15 * math.cos(a), y - 0.2 + 0.13 * math.sin(a) + 0.05 * abs(math.cos(a))
                n = (-math.sin(a) * 0.018, math.cos(a) * 0.018)
                mid = (x + tip[0]) / 2, (y - 0.2 + tip[1]) / 2 - 0.018
                _poly(s, c, [(x, y - 0.2), (mid[0] + n[0], mid[1] + n[1]), tip, (mid[0] - n[0], mid[1] - n[1])])
        _hills(s, c, y, 0.03, 12, seed)
    for x, long in ((0.16, 0.42), (0.36, 0.24), (0.66, 0.3), (0.86, 0.5)):
        pygame.draw.line(s, _rgb(leaf, 0.7), (x * _BIG, 0), (x * _BIG, long * _BIG), 18)
        _disc(s, _rgb(leaf, 0.9), x, long, 0.018)


def desert(s, sky, haze, sand) -> None:
    _fade(s, sky, haze, haze)
    _disc(s, (255, 232, 128), 0.5, 0.45, 0.25)
    for x, w, h in ((0.12, 0.2, 0.26), (0.82, 0.26, 0.2)):
        _poly(s, _rgb(sand, 0.72), [(x - w / 2, 0.8), (x - w / 2 + 0.03, 0.8 - h), (x + w / 2 - 0.03, 0.8 - h), (x + w / 2, 0.8)])
    _hills(s, _rgb(sand, 0.86), 0.76, 0.035, 8, 1.0)
    _hills(s, sand, 0.87, 0.04, 6, 3.0)


def city(s, sky, haze, wall, window) -> None:
    _fade(s, sky, haze)
    rng = np.random.default_rng(5)
    for y, k in ((0.44, 1.3), (0.58, 1.0)):
        x = -0.02
        while x < 1:
            w, h = rng.uniform(0.085, 0.14), y + rng.uniform(-0.13, 0.13)
            c = _rgb(wall, k)
            pygame.draw.rect(s, c, (x * _BIG, h * _BIG, (w - 0.008) * _BIG, _BIG))
            for i in range(int(w / 0.03) - 1):
                for j in range(14):
                    if rng.random() < 0.55:
                        pygame.draw.rect(s, window if k == 1.0 else _rgb(window, 0.8), ((x + 0.018 + i * 0.03) * _BIG, (h + 0.03 + j * 0.036) * _BIG, 0.014 * _BIG, 0.018 * _BIG))
            x += w


def clouds(s, top, low) -> None:
    _fade(s, top, low)
    for x, y, k, v in ((0.24, 0.22, 1.0, 0.9), (0.78, 0.36, 1.2, 0.93), (0.3, 0.55, 0.9, 0.96), (0.1, 0.84, 1.9, 1), (0.52, 0.9, 2.2, 1), (0.95, 0.83, 1.9, 1)):
        _cloud(s, _rgb((255, 255, 255), v), x, y, k)


def stones(s, wall, gap, glow) -> None:
    """A wall of cut stone with a way out in it."""
    s.fill(gap)
    rng = np.random.default_rng(2)
    for j in range(12):
        for i in range(-1, 7):
            x, y = (i + 0.5 * (j % 2)) / 6, j / 12
            pygame.draw.rect(s, _rgb(wall, rng.uniform(0.82, 1.12)), ((x + 0.004) * _BIG, (y + 0.004) * _BIG, (1 / 6 - 0.008) * _BIG, (1 / 12 - 0.008) * _BIG), border_radius=22)
    for r, c in ((0.2, _rgb(wall, 0.6)), (0.165, glow)):
        _disc(s, c, 0.5, 0.46, r)
        pygame.draw.rect(s, c, ((0.5 - r) * _BIG, 0.46 * _BIG, 2 * r * _BIG, _BIG))


def moonlit(s, sky, haze, dark) -> None:
    _fade(s, sky, haze)
    _stars(s, 9)
    _disc(s, (255, 244, 206), 0.62, 0.32, 0.15)
    _hills(s, _rgb(dark, 1.5), 0.72, 0.05, 7, 1.0)
    _poly(s, dark, [(0.12, 1), (0.12, 0.55), (0.2, 0.42), (0.28, 0.55), (0.28, 0.6), (0.42, 0.6), (0.42, 1)])
    for x in (0.17, 0.33):
        pygame.draw.rect(s, (255, 190, 80), (x * _BIG, 0.66 * _BIG, 0.05 * _BIG, 0.08 * _BIG), border_radius=20)
    _hills(s, dark, 0.86, 0.02, 12, 2.0)


def rays(s, a, b) -> None:
    s.fill(a)
    for i in range(12):
        t = i * math.tau / 12 + 0.13
        _poly(s, b, [(0.5, 0.52), (0.5 + 1.2 * math.cos(t), 0.52 + 1.2 * math.sin(t)), (0.5 + 1.2 * math.cos(t + 0.262), 0.52 + 1.2 * math.sin(t + 0.262))])


def rings(s, a, b) -> None:
    for i in range(9, 0, -1):
        _disc(s, a if i % 2 else b, 0.5, 0.52, i * 0.088)


def spots(s, a, b) -> None:
    s.fill(a)
    for j in range(11):
        for i in range(11):
            _disc(s, b, (i + 0.5 * (j % 2)) / 10, j / 10, 0.022)


def curtain(s, a, b) -> None:
    folds = 11
    x = np.linspace(0, folds, _BIG)
    k = (0.5 + 0.5 * np.sin(x * math.tau))[:, None]
    row = np.asarray(a) * (1 - k) + np.asarray(b) * k
    s.blit(pygame.surfarray.make_surface(np.repeat(row[:, None], _BIG, axis=1).astype(np.uint8)), (0, 0))
    for i in range(6):                               # the frill along its top
        _disc(s, _rgb(b, 1.1), i / 5, 0.0, 0.13)
        _disc(s, b, i / 5, -0.012, 0.115)


def paper(s, page, line) -> None:
    s.fill(page)
    for i in range(1, 18):
        for ends in (((i / 18, 0), (i / 18, 1)), ((0, i / 18), (1, i / 18))):
            pygame.draw.line(s, line, *[(x * _BIG, y * _BIG) for x, y in ends], 7)


def checks(s, a, b) -> None:
    s.fill(a)
    for j in range(8):
        for i in range(8):
            if (i + j) % 2:
                pygame.draw.rect(s, b, (i / 8 * _BIG, j / 8 * _BIG, _BIG / 8 + 1, _BIG / 8 + 1))


NAVY, PLUM, DUSK = (20, 24, 66), (58, 22, 84), (44, 24, 92)
PLACES = {
    "astro_drift": (space, (14, 18, 52), (46, 40, 112), (236, 120, 92)),
    "block_roll": (meadow, (92, 184, 232), (206, 238, 236), (44, 140, 146)),
    "bubble_pop": (spots, (52, 36, 120), (72, 52, 152)),
    "depths": (stones, (92, 78, 112), (38, 28, 54), (24, 16, 40)),
    "dots_boxes": (paper, (250, 240, 214), (190, 206, 232)),
    "dune_runner": (desert, (242, 120, 78), (255, 200, 116), (228, 148, 84)),
    "flip_lane": (rays, (30, 34, 92), (42, 48, 122)),
    "flutter": (meadow, (120, 200, 246), (222, 242, 248), (110, 186, 84)),
    "four_up": (rays, (255, 190, 70), (255, 206, 104)),
    "gem_cascade": (rays, (54, 26, 104), (74, 38, 136)),
    "grove_quest": (meadow, (150, 214, 220), (236, 244, 206), (74, 146, 92)),
    "hex_pulse": (rings, (40, 18, 78), (58, 28, 108)),
    "hyperdrive": (space, (30, 10, 64), (122, 34, 128), (84, 196, 236)),
    "jungle_leap": (jungle, (178, 224, 170), (238, 244, 178), (36, 118, 78)),
    "key_rush": (curtain, (112, 18, 48), (190, 38, 70)),
    "lantern_maze": (stones, (84, 90, 122), (30, 32, 52), (255, 196, 104)),
    "marble_tilt": (meadow, (110, 196, 240), (230, 246, 240), (88, 168, 74)),
    "neon_arena": (night_road, (12, 14, 52), (40, 30, 110), (60, 190, 250)),
    "neon_highway": (night_road, (40, 14, 84), (190, 44, 128), (255, 176, 72)),
    "noughts": (paper, (30, 74, 86), (52, 104, 116)),
    "orbit_dash": (space, (22, 14, 58), (70, 32, 104), (90, 210, 190)),
    "paddle_duel": (rays, (240, 120, 74), (250, 144, 96)),
    "pair_up": (spots, (250, 176, 84), (255, 200, 122)),
    "patience": (curtain, (18, 84, 62), (34, 130, 94)),
    "pulse_runner": (night_road, (22, 12, 60), (112, 36, 140), (255, 110, 170)),
    "rebound": (meadow, (104, 196, 244), (214, 240, 250), (84, 180, 96)),
    "ring_drift": (rings, (28, 22, 74), (42, 34, 104)),
    "rps_duel": (rays, (40, 128, 176), (54, 150, 200)),
    "rush_hour": (city, (255, 176, 112), (255, 220, 168), (108, 92, 148), (255, 222, 130)),
    "sky_ace": (clouds, (62, 160, 232), (182, 226, 248)),
    "skyline_stack": (city, (112, 190, 240), (226, 240, 246), (126, 164, 204), (232, 244, 252)),
    "spectre_hunter": (moonlit, (26, 24, 78), (112, 72, 140), (22, 16, 44)),
    "spin_cycle": (rings, (24, 58, 62), (34, 80, 82)),
    "tile_rush": (clouds, (92, 74, 190), (240, 164, 190)),
    "tile_slide": (checks, (232, 214, 184), (244, 230, 204)),
    "wall_weaver": (rays, (22, 28, 74), (32, 40, 100)),
    "word_rescue": (clouds, (86, 184, 226), (232, 240, 214)),
}


@kept
def cloth(game: str) -> np.ndarray:
    """The game's cloth, (SIZE, SIZE, 3) bytes, its top row first."""
    paint, *colours = PLACES[game]
    s = pygame.Surface((_BIG, _BIG), 0, 24)
    paint(s, *colours)
    small = pygame.transform.smoothscale(s, (SIZE, SIZE))
    return np.ascontiguousarray(pygame.surfarray.array3d(small).swapaxes(0, 1))

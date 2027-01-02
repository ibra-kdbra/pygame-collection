"""Serpent: a smooth, grid-based snake game with bonus fruit and three modes."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

HEAD = (170, 244, 90)
TAIL = (40, 190, 150)


def _loop_point(s, cols, rows, x0, y0, x1, y1):
    """Point at arc-length ``s`` along a rectangle path with rounded progress (cells)."""
    w, h = x1 - x0, y1 - y0
    per = 2 * (w + h)
    s %= per
    if s < w:
        return x0 + s, y0
    s -= w
    if s < h:
        return x1, y0 + s
    s -= h
    if s < w:
        return x1 - s, y1
    s -= w
    return x0, y1 - s


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (14, 30, 34), theme.BG), (0, 0))
    cols, rows = 12, 7
    cell = min(w / (cols + 1.2), h / (rows + 1.2))
    fw, fh = cell * cols, cell * rows
    fx, fy = (w - fw) / 2, (h - fh) / 2
    field = pygame.Rect(round(fx), round(fy), round(fw), round(fh))
    # checkerboard field, drawn as two big rectangles per row pair to stay cheap
    pygame.draw.rect(surf, (14, 24, 30), field, border_radius=max(2, int(cell * 0.4)))
    for j in range(rows):
        for i in range(j % 2, cols, 2):
            surf.fill((18, 31, 38), (round(fx + i * cell), round(fy + j * cell), max(1, round(cell)), max(1, round(cell))))
    pygame.draw.rect(surf, theme.mix(theme.BORDER, theme.GREEN, 0.5), field.inflate(2, 2), 1, border_radius=max(2, int(cell * 0.4)))

    # the snake chases an apple around a rectangular lap, one cell per 0.18 s
    x0, y0, x1, y1 = 1.5, 1.5, cols - 1.5, rows - 1.5
    speed = 4.0
    length = 9
    head_s = t * speed
    per = 2 * ((x1 - x0) + (y1 - y0))
    lap = int(head_s // per)
    # apple sits a fixed distance ahead on the lap and respawns after being eaten
    apple_s = (lap * 0.37 + 0.55) % 1.0 * per
    eaten = (head_s % per) > apple_s
    pts = []
    for i in range(length * 3 + 1):
        s = head_s - i * (length / (length * 3))
        px, py = _loop_point(s, cols, rows, x0, y0, x1, y1)
        pts.append((fx + px * cell, fy + py * cell))
    if not eaten:
        ax, ay = _loop_point(apple_s, cols, rows, x0, y0, x1, y1)
        ax, ay = fx + ax * cell, fy + ay * cell
        draw.glow(surf, (ax, ay), int(cell * 2.2), theme.RED, 0.6)
        draw.circle(surf, theme.mix(theme.RED, theme.PINK, 0.3), (ax, ay), max(2, cell * 0.45))
        draw.circle(surf, theme.WHITE, (ax - cell * 0.15, ay - cell * 0.18), max(1, cell * 0.12))
    else:
        k = ((head_s % per) - apple_s) / 1.2
        if 0 <= k < 1:
            ax, ay = _loop_point(apple_s, cols, rows, x0, y0, x1, y1)
            draw.glow(surf, (fx + ax * cell, fy + ay * cell), int(cell * (2 + 3 * k)), theme.AMBER, 0.7 * (1 - k))
    width = max(3, int(cell * 0.86))
    n = len(pts)
    for i in range(n - 1, 0, -1):
        c = theme.mix(HEAD, TAIL, i / n)
        a, b = pts[i], pts[i - 1]
        if abs(a[0] - b[0]) < cell * 3 and abs(a[1] - b[1]) < cell * 3:
            pygame.draw.line(surf, c, a, b, max(2, int(width * (1 - 0.3 * i / n))))
        pygame.draw.circle(surf, c, a, max(1, width * (1 - 0.3 * i / n) / 2))
    hx, hy = pts[0]
    pygame.draw.circle(surf, HEAD, (hx, hy), max(2, width * 0.68))
    if cell >= 4:
        nx, ny = pts[0][0] - pts[2][0], pts[0][1] - pts[2][1]
        ln = math.hypot(nx, ny) or 1
        nx, ny = nx / ln, ny / ln
        for sgn in (-1, 1):
            ex = hx + nx * cell * 0.18 - ny * sgn * cell * 0.3
            ey = hy + ny * cell * 0.18 + nx * sgn * cell * 0.3
            pygame.draw.circle(surf, theme.WHITE, (ex, ey), max(1, cell * 0.2))
            pygame.draw.circle(surf, (10, 14, 24), (ex + nx * cell * 0.07, ey + ny * cell * 0.07), max(1, cell * 0.1))


INFO = GameInfo(
    id="serpent",
    title="Serpent",
    tagline="Glide, grow and never bite your tail.",
    description="Steer a gleaming serpent around the board, eating fruit to grow longer and faster. Chain quick "
                "bites for a score multiplier, grab the golden fruit before it fades, and catch the rare slow-mo "
                "pickup when it gets hectic. Classic walls kill, Wrap lets you slip through the edges, and Maze "
                "throws shifting obstacle layouts in your way.",
    category="classic",
    daily=True,
    entry="game:Serpent",
    controls=[("Arrows / WASD", "Steer"), ("Click / Tap", "Turn toward point"), ("Swipe", "Turn that way"),
              ("Esc / P", "Pause")],
    color=theme.GREEN,
    thumbnail=thumbnail,
    modes=["Classic", "Wrap", "Maze"],
    music=None,                               # the glasshouse is heard instead (sound.py)
    order=10,
    replaces="Snake",
    year_style="Grid snake",
    achievements=[
        Achievement("first_fruit", "First bite", "Eat your first fruit."),
        Achievement("golden", "Golden touch", "Eat a golden fruit before it fades."),
        Achievement("streak_5", "Hot streak", "Chain fruit up to a x5 multiplier."),
        Achievement("classic_30", "Long and strong", "Eat 30 fruit in one Classic run."),
        Achievement("maze_15", "Maze runner", "Eat 15 fruit in one Maze run."),
    ],
)

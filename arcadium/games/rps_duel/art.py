"""Procedural gesture icons: stylised hands drawn from capsules, circles and polygons.

Each icon is described in a 100x100 design space, rendered supersampled with a dark outline, and cached.
"""

from __future__ import annotations

import pygame

from ...gfx import draw, theme

GESTURE_COLORS = {
    "rock": (255, 202, 76),
    "paper": (226, 234, 255),
    "scissors": (255, 96, 170),
    "fire": (255, 112, 64),
    "water": (84, 150, 255),
}
LABELS = {"rock": "Rock", "paper": "Paper", "scissors": "Scissors", "fire": "Fire", "water": "Water"}


def _chaikin(points, rounds=2):
    pts = list(points)
    for _ in range(rounds):
        out = []
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            out.append((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]))
            out.append((0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))
        pts = out
    return pts


_FLAME = _chaikin([(50, 5), (57, 17), (67, 29), (75, 46), (73, 60), (64, 69), (50, 73), (36, 69), (27, 60), (25, 46),
                   (32, 37), (38, 43), (43, 27)])
_FLAME_IN = _chaikin([(50, 34), (59, 48), (62, 58), (56, 67), (50, 69), (44, 67), (38, 58), (42, 47)])

# shapes: ("cap", x1, y1, x2, y2, width) | ("circ", x, y, r) | ("rr", x0, y0, x1, y1, radius) | ("poly", pts)
SHAPES = {
    "rock": ([("rr", 22, 34, 78, 82, 14), ("circ", 30, 36, 9.5), ("circ", 43.5, 32, 9.5), ("circ", 57, 32, 9.5),
              ("circ", 70, 36, 9.5), ("cap", 27, 64, 61, 58, 13)],
             [], [(37, 33, 37, 47), (50, 30, 50, 46), (63, 33, 63, 47)]),
    "paper": ([("rr", 28, 52, 72, 90, 12), ("cap", 33, 58, 33, 29, 10.5), ("cap", 44, 58, 44, 18, 10.5),
               ("cap", 55, 58, 55, 14, 10.5), ("cap", 66, 58, 66, 22, 10.5), ("cap", 75, 74, 90, 53, 11)],
              [], [(38.5, 34, 38.5, 54), (49.5, 24, 49.5, 54), (60.5, 24, 60.5, 54), (36, 74, 58, 70)]),
    "scissors": ([("rr", 26, 58, 74, 90, 12), ("cap", 42, 64, 31, 15, 11), ("cap", 58, 64, 69, 15, 11),
                  ("cap", 27, 80, 55, 74, 12)],
                 [], [(66, 62, 66, 78)]),
    "fire": ([("poly", _FLAME), ("rr", 20, 80, 80, 93, 7)],
             [(("poly", _FLAME_IN), "light")], []),
    "water": ([("circ", 50, 56, 20), ("poly", [(50, 8), (33.5, 44), (66.5, 44)]), ("rr", 20, 80, 80, 93, 7)],
              [(("cap", 41, 52, 41, 64, 3.4), "white")],
              [(27, 87, 34, 83.5), (34, 83.5, 41, 87), (41, 87, 48, 83.5), (48, 83.5, 55, 87), (55, 87, 62, 83.5),
               (62, 83.5, 69, 87), (69, 87, 74, 84.5)]),
}


def _paint(big, k, shape, col, grow):
    t = shape[0]
    if t == "cap":
        _, x1, y1, x2, y2, w = shape
        r = (w / 2 + grow) * k
        pygame.draw.line(big, col, (x1 * k, y1 * k), (x2 * k, y2 * k), max(1, int(r * 2)))
        pygame.draw.circle(big, col, (x1 * k, y1 * k), r)
        pygame.draw.circle(big, col, (x2 * k, y2 * k), r)
    elif t == "circ":
        _, x, y, r = shape
        pygame.draw.circle(big, col, (x * k, y * k), (r + grow) * k)
    elif t == "rr":
        _, x0, y0, x1, y1, rad = shape
        rect = pygame.Rect(int((x0 - grow) * k), int((y0 - grow) * k), int((x1 - x0 + 2 * grow) * k),
                           int((y1 - y0 + 2 * grow) * k))
        pygame.draw.rect(big, col, rect, border_radius=int((rad + grow) * k))
    else:
        pts = [(x * k, y * k) for x, y in shape[1]]
        pygame.draw.polygon(big, col, pts)
        if grow:
            w = max(1, int(grow * 2 * k))
            pygame.draw.lines(big, col, True, pts, w)
            for p in pts:
                pygame.draw.circle(big, col, p, grow * k)


def _render(kind: str, size: int, color, ss: int = 3) -> pygame.Surface:
    shapes, extras, lines = SHAPES[kind]
    big = pygame.Surface((size * ss, size * ss), pygame.SRCALPHA)
    k = size * ss / 100
    outline = theme.shade(color, 0.36)
    dark = theme.shade(color, 0.62)
    light = theme.mix(color, (255, 255, 255), 0.6)
    for sh in shapes:
        _paint(big, k, sh, outline, 2.6)
    for sh in shapes:
        _paint(big, k, sh, color, 0)
    palette = {"light": light, "white": (255, 255, 255), "dark": dark}
    for sh, key in extras:
        _paint(big, k, sh, palette[key], 0)
    for ln in lines:
        x1, y1, x2, y2 = ln[:4]
        w = max(1, int(2.0 * k))
        pygame.draw.line(big, dark, (x1 * k, y1 * k), (x2 * k, y2 * k), w)
        pygame.draw.circle(big, dark, (x1 * k, y1 * k), w / 2)
        pygame.draw.circle(big, dark, (x2 * k, y2 * k), w / 2)
    return pygame.transform.smoothscale(big, (size, size))


def gesture_sprite(kind: str, size: int, flip: bool = False) -> pygame.Surface:
    """Cached gesture icon (square, transparent). ``flip`` mirrors it for the opponent's side."""
    size = int(size)

    def make():
        img = _render(kind, size, GESTURE_COLORS[kind])
        return pygame.transform.flip(img, True, False) if flip else img

    return draw.cached(("rd_icon", kind, size, flip), make)


def gesture_tinted(kind: str, size: int, color) -> pygame.Surface:
    """A flat single-colour silhouette (for the rule wheel and disabled states)."""
    size = int(size)

    def make():
        return _render(kind, size, color)

    return draw.cached(("rd_tint", kind, size, tuple(color)), make)

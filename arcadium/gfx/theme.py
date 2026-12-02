"""Design tokens shared by the launcher and every game."""

# Surfaces (dark, slightly blue)
BG = (10, 12, 22)
BG_2 = (16, 19, 36)
SURFACE = (24, 28, 50)
SURFACE_2 = (33, 38, 66)
SURFACE_3 = (45, 52, 88)
BORDER = (58, 66, 108)
SHADOW = (0, 0, 0)

# Text
TEXT = (238, 241, 255)
TEXT_DIM = (156, 164, 204)
TEXT_FAINT = (98, 106, 146)
TEXT_DARK = (14, 16, 30)

# Accents
CYAN = (82, 214, 255)
BLUE = (88, 140, 255)
VIOLET = (156, 112, 255)
PINK = (255, 88, 170)
RED = (255, 82, 98)
ORANGE = (255, 146, 66)
AMBER = (255, 202, 76)
LIME = (178, 240, 84)
GREEN = (60, 226, 156)
TEAL = (48, 210, 200)
WHITE = (255, 255, 255)

ACCENT = CYAN
SUCCESS = GREEN
WARNING = AMBER
DANGER = RED

CATEGORIES = {
    "arcade": ("Arcade", PINK),
    "puzzle": ("Puzzle", CYAN),
    "classic": ("Classic", AMBER),
    "action": ("Action", GREEN),
    "3d": ("3D", VIOLET),
}

CATEGORY_ORDER = ["arcade", "action", "puzzle", "classic", "3d"]

# Vibrant set for game objects (distinct hues, readable on dark backgrounds)
VIBRANT = [CYAN, PINK, AMBER, GREEN, VIOLET, ORANGE, BLUE, LIME, RED, TEAL]

RADIUS_S = 8
RADIUS_M = 14
RADIUS_L = 22


def with_alpha(color, alpha: int):
    return (color[0], color[1], color[2], alpha)


def shade(color, factor: float):
    """factor < 1 darkens, > 1 lightens (towards white)."""
    if factor <= 1:
        return tuple(max(0, int(c * factor)) for c in color[:3])
    f = factor - 1
    return tuple(min(255, int(c + (255 - c) * f)) for c in color[:3])


def mix(c1, c2, t: float):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))

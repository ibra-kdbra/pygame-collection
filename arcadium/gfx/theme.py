"""Design tokens shared by the launcher and every game.

The interface is quiet on purpose: neutral graphite surfaces, light text,
one warm accent for small details (active tab, slider fill, badges), and white
for selection and focus. Colour belongs to the games; the chrome stays out of
their way.
"""

# Surfaces (neutral graphite, darkest first)
BG = (13, 13, 16)
BG_2 = (19, 19, 23)
SURFACE = (25, 25, 30)
SURFACE_2 = (34, 34, 40)
SURFACE_3 = (47, 47, 55)
BORDER = (56, 56, 65)
LINE = (38, 38, 45)          # hairline dividers on SURFACE
SHADOW = (0, 0, 0)

# Text
TEXT = (238, 238, 242)
TEXT_DIM = (160, 160, 171)
TEXT_FAINT = (104, 104, 116)
TEXT_DARK = (17, 17, 21)

# Interface accent and states
EMBER = (255, 122, 84)
ACCENT = EMBER
FOCUS = (244, 244, 247)
PRIMARY = (238, 238, 242)    # primary button fill (with TEXT_DARK labels)

# Game colours (distinct hues, readable on dark backgrounds)
CYAN = (84, 206, 244)
BLUE = (98, 148, 250)
VIOLET = (162, 126, 248)
PINK = (246, 104, 168)
RED = (244, 90, 98)
ORANGE = (250, 148, 74)
AMBER = (250, 200, 86)
LIME = (178, 228, 98)
GREEN = (74, 212, 150)
TEAL = (58, 200, 190)
WHITE = (255, 255, 255)

SUCCESS = GREEN
WARNING = AMBER
DANGER = RED

# Category labels and their (muted) marker colours
CATEGORIES = {
    "arcade": ("Arcade", (236, 118, 136)),
    "puzzle": ("Puzzle", (104, 170, 240)),
    "classic": ("Classic", (230, 186, 96)),
    "action": ("Action", (108, 200, 142)),
    "3d": ("3D", (166, 140, 240)),
}

CATEGORY_ORDER = ["arcade", "action", "puzzle", "classic", "3d"]

VIBRANT = [CYAN, PINK, AMBER, GREEN, VIOLET, ORANGE, BLUE, LIME, RED, TEAL]

RADIUS_S = 8
RADIUS_M = 12
RADIUS_L = 18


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

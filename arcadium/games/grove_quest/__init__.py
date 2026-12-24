"""Grove Quest: a compact top-down action adventure. Heal the corrupted grove."""

import math

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

_CORRUPT = {"top": (88, 84, 116), "bot": (66, 62, 94), "path": (130, 120, 142), "tree": (50, 42, 82), "tree_hi": (86, 74, 128),
            "hero": (236, 236, 224)}
_LUSH = {"top": (110, 190, 98), "bot": (72, 150, 80), "path": (222, 196, 138), "tree": (38, 116, 66), "tree_hi": (96, 176, 92),
         "hero": (240, 244, 230)}


def _mix(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def thumbnail(surf, t):
    """Cheap top-down scene: the grove slowly flickers between grey-violet and green."""
    w, h = surf.get_size()
    k = 0.5 + 0.5 * math.sin(t * 0.7)
    k = k * k * (3 - 2 * k)
    c = {n: _mix(_CORRUPT[n], _LUSH[n], k) for n in _CORRUPT}
    surf.blit(draw.vgradient((w, h), c["top"], c["bot"]), (0, 0))
    pw = max(6, int(w * 0.17))
    surf.fill(c["path"], (int(w * 0.42), 0, pw, h))
    surf.fill(c["path"], (0, int(h * 0.56), w, max(5, int(h * 0.16))))
    # trees in the corners with soft shadows
    r = max(5, int(h * 0.17))
    for fx, fy in ((0.08, 0.14), (0.9, 0.1), (0.1, 0.9), (0.88, 0.86), (0.3, 0.3)):
        x, y = int(w * fx), int(h * fy)
        draw.circle(surf, _mix(c["bot"], (0, 0, 0), 0.35), (x + r * 0.3, y + r * 0.55), r)
        draw.circle(surf, c["tree"], (x, y), r)
        draw.circle(surf, c["tree_hi"], (x - r * 0.3, y - r * 0.3), r * 0.55)
    # slime hops toward the warden
    sx = w * (0.76 - 0.1 * ((t * 0.5) % 1.0))
    hop = abs(math.sin(t * 3.0)) * h * 0.08
    sy = h * 0.5 - hop
    sr = max(4, h * 0.07)
    draw.circle(surf, (176, 96, 216), (sx, sy), sr)
    draw.circle(surf, (255, 255, 255), (sx - sr * 0.35, sy - sr * 0.15), max(1, sr * 0.28))
    draw.circle(surf, (255, 255, 255), (sx + sr * 0.35, sy - sr * 0.15), max(1, sr * 0.28))
    # the warden swings a blade
    hx, hy = w * 0.5, h * 0.52
    hr = max(5, h * 0.09)
    draw.circle(surf, (40, 110, 130), (hx, hy + hr * 0.2), hr * 1.05)
    draw.circle(surf, c["hero"], (hx, hy + hr * 0.3), hr * 0.8)
    draw.circle(surf, (244, 204, 164), (hx, hy - hr * 0.5), hr * 0.62)
    draw.circle(surf, (136, 86, 54), (hx, hy - hr * 0.78), hr * 0.58)
    a = -0.6 + ((t * 1.4) % 2.0) * 0.9
    if (t * 1.4) % 2.0 < 1.4:
        draw.arc(surf, (235, 248, 255), (hx, hy), hr * 2.4, a - 0.5, a + 0.5, max(2, int(h * 0.03)))
    # hearts
    for i in range(3):
        draw.circle(surf, theme.RED, (w * 0.07 + i * w * 0.07, h * 0.07), max(2, h * 0.03))


INFO = GameInfo(
    id="grove_quest",
    title="Grove Quest",
    tagline="Mend a sick forest, one room at a time.",
    description="A young warden walks a corrupted grove of sixteen rooms and delves a dungeon beneath the Thorn Gate. "
                "Cut brush, solve crystal and plate puzzles, win a sling, bomb seeds, a dash cloak and a key ring, "
                "then face the Blightroot. Defeat it and the colour returns. Progress is saved.",
    category="action",
    post_fx={'bloom': 0.3, 'threshold': 0.85, 'white': 0.05, 'saturation': 1.05},
    entry="game:GroveQuest",
    controls=[("WASD / Arrows", "Move"), ("Space / J", "Attack, talk, open"), ("K / X", "Use selected item"),
              ("Q / E", "Cycle items"), ("Tab / M", "Map"), ("Drag left, buttons right", "Mouse and touch"),
              ("Esc / P", "Pause")],
    color=theme.GREEN,
    thumbnail=thumbnail,
    modes=["Adventure", "Hard"],
    score_label="Score",
    higher_is_better=True,
    music="grove_quest",
    order=20,
    replaces="Zelda-2d",
    year_style="Top-down action adventure",
    achievements=[
        Achievement("brush_cutter", "Brush cutter", "Cut down a bush with your blade."),
        Achievement("under_the_gate", "Under the gate", "Step into the dungeon beneath the Thorn Gate."),
        Achievement("sharp_eyes", "Sharp eyes", "Find all six secret chests."),
        Achievement("grove_healed", "Colour returns", "Defeat the Blightroot."),
        Achievement("unbroken", "Unbroken", "Defeat the Blightroot without falling once."),
    ],
)

"""Hand Duel: a best-to-five gesture showdown against a CPU that learns your habits."""

import math

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

_PERIOD = 6.0
_SEQ = ("rock", "scissors", "paper")


def _clamp(v):
    return 0.0 if v < 0 else 1.0 if v > 1 else v


def thumbnail(surf, t):
    from .art import GESTURE_COLORS, gesture_sprite

    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (34, 18, 46), theme.BG), (0, 0))
    unit = min(w, h)
    draw.glow(surf, (w / 2, h / 2), int(unit * 0.9), theme.PINK, 0.14)
    lt = t % _PERIOD
    rnd = int(lt // 2)
    lr = lt - rnd * 2                      # 0..2 inside a round: pump, pump, reveal
    size = max(16, int(unit * 0.62))
    pump = lr < 1.2
    me, cpu = _SEQ[rnd % 3], _SEQ[(rnd + 2) % 3]      # rock beats scissors, scissors beat paper...
    spread = w * 0.22
    for side in (-1, 1):
        kind = "rock" if pump else (me if side < 0 else cpu)
        y = h / 2
        x = w / 2 + side * spread
        if pump:
            y -= abs(math.sin(lr * math.pi / 0.4)) * unit * 0.12
            x -= side * unit * 0.05
        else:
            k = _clamp((lr - 1.2) / 0.3)
            x -= side * unit * 0.05 * (1 - k)
        spr = gesture_sprite(kind, size, flip=side > 0)
        surf.blit(spr, spr.get_rect(center=(round(x), round(y))))
        if not pump:
            winner_left = (me, cpu) in (("rock", "scissors"), ("scissors", "paper"), ("paper", "rock"))
            if (side < 0) == winner_left:
                draw.glow(surf, (x, y), int(size * 0.8), GESTURE_COLORS[kind], 0.4)
    if pump:
        n = min(2, int(lr / 0.4))
        draw.circle(surf, theme.AMBER, (w / 2 + (n - 1) * unit * 0.06, h * 0.14), max(2, unit * 0.025))


INFO = GameInfo(
    id="rps_duel",
    title="Hand Duel",
    tagline="First to five. The CPU learns how you play.",
    description="Pick a gesture, ride the 3-2-1 countdown, and reveal together. Rock, paper and scissors in Classic; "
                "Elements adds fire and water for a five-way showdown. The CPU studies your move frequencies and "
                "the patterns in your last two throws, so mix it up. First to five points takes the match.",
    category="classic",
    entry="game:HandDuel",
    controls=[("1-3 / 1-5", "Choose a gesture"), ("Arrows + Space", "Move and confirm"), ("Click / Tap", "Choose a card"),
              ("Esc / P", "Pause")],
    color=theme.PINK,
    thumbnail=thumbnail,
    modes=["Classic", "Elements"],
    score_label="Rounds won",
    music="rps_duel",
    order=40,
    replaces="Rock Paper Scissor",
    year_style="Mind game",
    achievements=[
        Achievement("first_round", "First blood", "Win a round against the CPU."),
        Achievement("win_classic", "Mind reader", "Win a match in Classic."),
        Achievement("win_elements", "Five-way victor", "Win a match in Elements."),
        Achievement("hot_hand", "Hot hand", "Win 4 rounds in a row."),
        Achievement("shutout", "Perfect read", "Win a match 5-0."),
    ],
)

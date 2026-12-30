"""Paddle Duel: two-paddle rally game against the CPU or a friend."""

import pygame

from ...gfx import covers, draw, theme
from ...gfx.text import draw_vtext
from ..base import Achievement, GameInfo

COVER = covers.path("paddle_duel")
WIN = 7                      # points that win a match


def as_score(yours: int, theirs: int) -> int:
    """How a match ended, as one number that is higher the better it went. A match you lost counts your points, 0 to 6; one you won
    counts from 8 (by a single point) to 14 (they got none). Seven alone is a win from before anybody wrote down how high it was."""
    return 2 * WIN - theirs if yours > theirs else yours


def result(score, _mode=None) -> str:
    """And how that is said: 7–2, or 5–7."""
    n = int(score)
    return "Won" if n == WIN else f"{WIN}–{2 * WIN - n}" if n > WIN else f"{n}–{WIN}"


def _tri(x):
    """Triangle wave 0..1..0 with period 1."""
    x %= 1.0
    return 1 - abs(2 * x - 1)


def _ball_at(t, w, h, fx, fy, fw, fh, r):
    """Ball position inside the field at time ``t`` (bounces between walls and paddles)."""
    x = fx + r + (fw - 2 * r) * _tri(t * 0.42)
    y = fy + r + (fh - 2 * r) * _tri(t * 0.67 + 0.2)
    return x, y


def thumbnail(surf, t):
    """The cover: a rally in the Winter Garden, rendered by the engine (``tools/paddle_duel_shots.py --cover``)."""
    art = covers.scaled(COVER, surf.get_size())
    if art is None:
        return _drawn(surf, t)
    covers.drift(surf, art, t)


def _drawn(surf, t):
    """Without the cover's file, a preview drawn by hand: two paddles and a ball that never gets past them."""
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (20, 18, 46), theme.BG), (0, 0))
    m = max(3, int(min(w, h) * 0.09))
    fx, fy = m, int(h * 0.24)
    fw, fh = w - 2 * m, h - fy - m
    field = pygame.Rect(fx, fy, fw, fh)
    pygame.draw.rect(surf, (12, 15, 32), field, border_radius=max(2, m // 2))
    pygame.draw.rect(surf, theme.mix(theme.BORDER, theme.CYAN, 0.35), field, 1, border_radius=max(2, m // 2))
    dash = max(2, fh // 9)
    for i in range(0, fh, dash * 2):
        surf.fill((70, 80, 120), (fx + fw // 2 - 1, fy + i + 1, max(1, dash // 4), dash))
    r = max(2.0, fh * 0.055)
    ph = fh * 0.3
    pw = max(2, int(fw * 0.025))
    inset = fw * 0.06
    # ball and a short fading trail
    for k in range(6, -1, -1):
        bx, by = _ball_at(t - k * 0.03, w, h, fx + inset, fy, fw - 2 * inset, fh, r)
        c = theme.mix((24, 28, 56), theme.WHITE, 1 - k / 7)
        pygame.draw.circle(surf, c, (bx, by), max(1.0, r * (1 - k * 0.08)))
    bx, by = _ball_at(t, w, h, fx + inset, fy, fw - 2 * inset, fh, r)
    draw.glow(surf, (bx, by), int(r * 5), theme.AMBER, 0.6)
    # paddles follow the ball with a little lag
    for side, col in ((0, theme.CYAN), (1, theme.PINK)):
        _, ly = _ball_at(t - 0.18 - 0.05 * side, w, h, fx, fy, fw, fh, r)
        py = min(max(ly, fy + ph / 2), fy + fh - ph / 2)
        px = fx + inset * 0.6 if side == 0 else fx + fw - inset * 0.6
        rect = pygame.Rect(0, 0, pw, int(ph))
        rect.center = (round(px), round(py))
        draw.glow(surf, rect.center, int(ph * 0.9), col, 0.35)
        pygame.draw.rect(surf, col, rect, border_radius=max(1, pw // 2))
    # tiny scoreboard; digits appear only when there is room for them
    if h >= 70:
        size = max(8, int(h * 0.11))
        draw_vtext(surf, str(3 + int(t / 6) % 4), (w * 0.4, fy * 0.5), size, theme.CYAN, anchor="center", weight=1.1)
        draw_vtext(surf, str(2 + int(t / 9) % 5), (w * 0.6, fy * 0.5), size, theme.PINK, anchor="center", weight=1.1)
    else:
        pygame.draw.rect(surf, theme.CYAN, (w // 2 - 6, fy // 3, 4, max(2, fy // 3)))
        pygame.draw.rect(surf, theme.PINK, (w // 2 + 2, fy // 3, 4, max(2, fy // 3)))


INFO = GameInfo(
    id="paddle_duel",
    title="Paddle Duel",
    tagline="Rally, spin and race to seven.",
    description="A fast two-paddle rally. Where the ball meets your paddle sets its angle, swiping the paddle as "
                "you hit bends the ball's flight, and every return makes it quicker. Rallies that run long shrink "
                "both paddles, so points are won with skill. Pick an Easy, standard or Hard CPU, or share the "
                "keyboard with a friend. First to seven points wins.",
    category="classic",
    post_fx={'bloom': 0.75, 'spread': 1.2, 'threshold': 0.55},
    entry="game:PaddleDuel",
    controls=[("W / S or Up / Down", "Move paddle"), ("Mouse / Touch", "It follows"),
              ("Gamepad", "Left stick or the cross"), ("2 Players", "W / S vs Up / Down, or a gamepad each"),
              ("Move as you hit", "The ball curves"), ("Esc / P / Menu", "Pause")],
    color=theme.CYAN,
    thumbnail=thumbnail,
    modes=["Vs CPU Easy", "Vs CPU", "Vs CPU Hard", "2 Players"],
    default_mode=1,
    score_label="Final score",
    format_score=result,
    counts_up=False,
    music="paddle_duel",
    order=20,
    replaces="Pong",
    year_style="Two-paddle classic",
    achievements=[
        Achievement("first_point", "On the board", "Score your first point against the CPU."),
        Achievement("beat_cpu", "Seven and out", "Win a match against the CPU."),
        Achievement("long_rally", "Rally on", "Keep one rally going for 20 hits against the CPU."),
        Achievement("hard_win", "Hard return", "Win a match in Vs CPU Hard."),
        Achievement("clean_sheet", "Clean sheet", "Win 7-0 in Vs CPU or Vs CPU Hard."),
    ],
)

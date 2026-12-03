"""Procedural sprites for Brickstorm. Everything is built once and cached."""

from __future__ import annotations

import math

import pygame

from ...gfx import draw, icons, theme
from .levels import theme_for

BW, BH = 60, 26                   # grid cell
SW, SH = 56, 22                   # drawn brick size inside a cell
PALETTE = [theme.CYAN, theme.BLUE, theme.VIOLET, theme.PINK, theme.ORANGE, theme.AMBER, theme.LIME, theme.GREEN]
TOUGH_COLORS = {2: (214, 150, 255), 3: (255, 200, 90)}
METAL = (150, 160, 184)
BOMB = (255, 96, 70)

# capsule kinds: key -> (colour, label for the how-to / HUD)
CAPSULES = {
    "wide": (theme.CYAN, "Wide"),
    "multi": (theme.VIOLET, "Multi-ball"),
    "slow": (theme.BLUE, "Slow"),
    "laser": (theme.RED, "Laser"),
    "sticky": (theme.LIME, "Sticky"),
    "life": (theme.PINK, "Extra life"),
    "shrink": (theme.ORANGE, "Shrink"),
}


def _spr(key, factory):
    return draw.cached(("bs",) + key, factory)


def brick(kind: str, color: int, hp: int, maxhp: int, lit: bool = False, moving: bool = False) -> pygame.Surface:
    """Brick sprite. Tough bricks gain cracks as hp falls; ``lit`` is the white hit flash."""
    return _spr(("brick", kind, color, hp, maxhp, lit, moving), lambda: _make_brick(kind, color, hp, maxhp, lit, moving))


def _make_brick(kind, color, hp, maxhp, lit, moving):
    s = pygame.Surface((SW, SH), pygame.SRCALPHA)
    if kind == "m":
        base = METAL
    elif kind == "x":
        base = BOMB
    elif kind == "t":
        base = TOUGH_COLORS.get(maxhp, TOUGH_COLORS[2])
    else:
        base = PALETTE[color % len(PALETTE)]
    if lit:
        base = theme.mix(base, theme.WHITE, 0.7)
    top = theme.shade(base, 1.25)
    bot = theme.shade(base, 0.62)
    body = draw.gradient_round_rect((SW, SH), 5, top, bot)
    s.blit(body, (0, 0))
    # soft top highlight keeps the silhouette crisp on a dark field
    pygame.draw.line(s, (*theme.shade(base, 1.6), 200), (5, 2), (SW - 6, 2), 1)
    pygame.draw.rect(s, (*theme.shade(base, 0.45), 255), (0, 0, SW, SH), 1, border_radius=5)
    if kind == "t":
        # plated frame: an inner outline reads as armour even without colour
        pygame.draw.rect(s, (*theme.shade(base, 0.45), 255), (4, 4, SW - 8, SH - 8), 1, border_radius=3)
        for x in (7, SW - 8):
            pygame.draw.circle(s, theme.shade(base, 1.5), (x, SH // 2), 1.5)
        pips = hp
        for i in range(pips):
            cx = SW / 2 + (i - (pips - 1) / 2) * 7
            pygame.draw.circle(s, theme.shade(base, 1.8), (cx, SH / 2), 2)
        if hp < maxhp:
            _cracks(s, maxhp - hp)
    elif kind == "m":
        for x in range(-SH, SW, 9):
            pygame.draw.line(s, (*theme.shade(base, 0.7), 160), (x, SH), (x + SH, 0), 2)
        for x, y in ((5, 5), (SW - 6, 5), (5, SH - 6), (SW - 6, SH - 6)):
            pygame.draw.circle(s, theme.shade(base, 1.7), (x, y), 2)
            pygame.draw.circle(s, theme.shade(base, 0.4), (x, y), 2, 1)
    elif kind == "x":
        pts = draw.star_points((SW / 2, SH / 2), 8.5, 3.6, 8, 0)
        pygame.draw.polygon(s, (255, 236, 150), pts)
        pygame.draw.polygon(s, (120, 30, 20), pts, 1)
        for i in range(0, SW, 8):  # dashed border: a second non-colour cue
            pygame.draw.line(s, (255, 214, 160), (i, 1), (i + 3, 1), 1)
            pygame.draw.line(s, (255, 214, 160), (i, SH - 2), (i + 3, SH - 2), 1)
    if moving:
        for sign in (-1, 1):
            cx = SW // 2 + sign * (SW // 2 - 9) if kind in ("n",) else SW // 2 + sign * (SW // 2 - 6)
            if kind == "n" or kind == "x" or kind == "m":
                pygame.draw.polygon(s, (255, 255, 255, 150), [(cx - sign * 3, SH // 2 - 4), (cx + sign * 3, SH // 2),
                                                                (cx - sign * 3, SH // 2 + 4)])
    return s


def _cracks(s, level):
    w, h = s.get_size()
    col = (10, 10, 20, 230)
    pts = [(w * 0.5, 1), (w * 0.44, h * 0.35), (w * 0.55, h * 0.55), (w * 0.47, h - 2)]
    pygame.draw.lines(s, col, False, pts, 2)
    if level >= 2:
        pygame.draw.lines(s, col, False, [(w * 0.44, h * 0.35), (w * 0.22, h * 0.5), (w * 0.14, h - 2)], 2)
        pygame.draw.lines(s, col, False, [(w * 0.55, h * 0.55), (w * 0.78, h * 0.4), (w * 0.9, 2)], 2)


def capsule(kind: str) -> pygame.Surface:
    return _spr(("cap", kind), lambda: _make_capsule(kind))


def _make_capsule(kind):
    w, h = 56, 26
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    col = CAPSULES[kind][0]
    hazard = kind == "shrink"
    body = draw.gradient_round_rect((w, h), 13, theme.shade(col, 1.2), theme.shade(col, 0.55))
    s.blit(body, (0, 0))
    if hazard:
        # diagonal hazard stripes make the bad capsule recognisable by pattern
        stripes = pygame.Surface((w, h), pygame.SRCALPHA)
        for x in range(-h, w, 12):
            pygame.draw.polygon(stripes, (20, 10, 10, 150), [(x, h), (x + 6, h), (x + h + 6, 0), (x + h, 0)])
        mask = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, w, h), border_radius=13)
        stripes.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        s.blit(stripes, (0, 0))
    border = (255, 255, 255, 230) if not hazard else (255, 230, 120, 255)
    pygame.draw.rect(s, border, (0, 0, w, h), 2, border_radius=13)
    pygame.draw.line(s, (255, 255, 255, 110), (10, 4), (w - 11, 4), 2)
    cx, cy = w // 2, h // 2
    white = (255, 255, 255)
    if kind == "wide":
        pygame.draw.line(s, white, (cx - 11, cy), (cx + 11, cy), 2)
        pygame.draw.polygon(s, white, [(cx - 14, cy), (cx - 8, cy - 5), (cx - 8, cy + 5)])
        pygame.draw.polygon(s, white, [(cx + 14, cy), (cx + 8, cy - 5), (cx + 8, cy + 5)])
    elif kind == "multi":
        for dx, dy in ((-9, 3), (0, -3), (9, 3)):
            pygame.draw.circle(s, white, (cx + dx, cy + dy), 4)
    elif kind == "slow":
        icons.draw_icon(s, "timer", (cx, cy), 18, white, 2.4)
    elif kind == "laser":
        icons.draw_icon(s, "bolt", (cx, cy), 18, white, 2.4)
    elif kind == "sticky":
        pygame.draw.circle(s, white, (cx, cy - 4), 4)
        pygame.draw.line(s, white, (cx - 11, cy + 5), (cx + 11, cy + 5), 3)
    elif kind == "life":
        icons.draw_icon(s, "heart", (cx, cy), 17, white, 2.4)
    else:
        pygame.draw.line(s, white, (cx - 8, cy), (cx + 8, cy), 3)
        pygame.draw.polygon(s, white, [(cx - 14, cy - 5), (cx - 14, cy + 5), (cx - 9, cy)])
        pygame.draw.polygon(s, white, [(cx + 14, cy - 5), (cx + 14, cy + 5), (cx + 9, cy)])
    return s


def paddle(width: int, laser: bool, sticky: bool, shrunk: bool) -> pygame.Surface:
    return _spr(("pad", width, laser, sticky, shrunk), lambda: _make_paddle(width, laser, sticky, shrunk))


def _make_paddle(width, laser, sticky, shrunk):
    h = 22
    s = pygame.Surface((width, h + 8), pygame.SRCALPHA)
    base = theme.ORANGE if shrunk else theme.CYAN
    body = draw.gradient_round_rect((width, 16), 8, theme.shade(base, 1.35), theme.shade(base, 0.55))
    s.blit(body, (0, 8))
    pygame.draw.rect(s, (255, 255, 255, 230), (0, 8, width, 16), 2, border_radius=8)
    pygame.draw.line(s, (255, 255, 255, 140), (10, 12), (width - 11, 12), 2)
    # centre stripe marks the sweet spot for aiming
    pygame.draw.rect(s, (255, 255, 255, 110), (width // 2 - 7, 14, 14, 6), border_radius=3)
    if laser:
        for x in (8, width - 14):
            pygame.draw.rect(s, (255, 90, 100), (x, 0, 6, 12), border_radius=2)
            pygame.draw.rect(s, (255, 230, 230), (x + 1, 0, 4, 3), border_radius=1)
    if sticky:
        for x in range(10, width - 8, 14):
            pygame.draw.circle(s, theme.LIME, (x, 10), 4)
        pygame.draw.rect(s, theme.LIME, (6, 8, width - 12, 3), border_radius=2)
    return s


def ball_sprite(r: int, hot: bool) -> pygame.Surface:
    return _spr(("ball", r, hot), lambda: _make_ball(r, hot))


def _make_ball(r, hot):
    d = r * 2 + 4
    s = pygame.Surface((d, d), pygame.SRCALPHA)
    c = d / 2
    col = (255, 214, 150) if hot else (255, 255, 255)
    pygame.draw.aacircle(s, col, (c, c), r)
    pygame.draw.aacircle(s, theme.shade(col, 0.7), (c, c), r, 1)
    pygame.draw.aacircle(s, (255, 255, 255), (c - r * 0.3, c - r * 0.3), r * 0.35)
    return s


def background(stage: int, field: pygame.Rect, title: str) -> pygame.Surface:
    """Full-screen backdrop for a stage theme: gradient, soft grid, framed field."""
    name, top, bot = theme_for(stage)
    return _spr(("bg", name, field.size), lambda: _make_bg(top, bot, field))


def _make_bg(top, bot, field):
    from ...config import HEIGHT, WIDTH

    s = pygame.Surface((WIDTH, HEIGHT))
    s.blit(draw.vgradient((WIDTH, HEIGHT), theme.mix(theme.BG, top, 0.35), theme.BG), (0, 0))
    inner = pygame.Surface(field.size, pygame.SRCALPHA)
    inner.blit(draw.vgradient(field.size, (*top, 255), (*bot, 255)), (0, 0))
    lines = pygame.Surface(field.size, pygame.SRCALPHA)
    for x in range(0, field.w, 60):
        pygame.draw.line(lines, (255, 255, 255, 9), (x, 0), (x, field.h))
    for y in range(0, field.h, 26):
        pygame.draw.line(lines, (255, 255, 255, 7), (0, y), (field.w, y))
    inner.blit(lines, (0, 0))
    # a faint wash of light from the top ties the field to the brick colours
    glow = draw.glow_surface(380, theme.mix(top, theme.WHITE, 0.25), 0.5)
    inner.blit(glow, (field.w // 2 - 380, -300), special_flags=pygame.BLEND_ADD)
    draw.shadow(s, field, 6, 30, (0, 0), 120)
    s.blit(inner, field.topleft)
    pygame.draw.rect(s, theme.mix(top, theme.WHITE, 0.45), field.inflate(6, 6), 3, border_radius=4)
    pygame.draw.rect(s, (255, 255, 255), field.inflate(-2, -2), 1, border_radius=3)
    return s


def thumb_brick_color(i: int):
    return PALETTE[i % len(PALETTE)]


def heart(surf, pos, size, filled=True):
    icons.draw_icon(surf, "heart" if filled else "heart_outline", pos, size, theme.PINK if filled else theme.TEXT_FAINT)


def dotted_line(surf, a, b, color, t):
    n = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 14))
    for i in range(n):
        k = ((i + t * 3) % n) / n
        x = a[0] + (b[0] - a[0]) * k
        y = a[1] + (b[1] - a[1]) * k
        pygame.draw.circle(surf, color, (x, y), 2)

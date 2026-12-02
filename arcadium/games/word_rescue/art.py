"""Procedural artwork for Word Rescue: twilight scene, balloons and the explorer."""

from __future__ import annotations

import math
import random

import pygame

from ...gfx import draw, theme

SS = 3   # supersampling factor for the hand-drawn sprites

BALLOON_COLORS = [theme.RED, theme.ORANGE, theme.AMBER, theme.GREEN, theme.CYAN, theme.VIOLET]


def _big(w, h):
    return pygame.Surface((w * SS, h * SS), pygame.SRCALPHA)


def _down(big, w, h):
    return pygame.transform.smoothscale(big, (w, h))


# --------------------------------------------------------------------------- scene


def scene_background(w: int, h: int, net_y: int) -> pygame.Surface:
    """Sky, stars, setting sun, hills and ground; rendered once and clipped to rounded corners."""
    rnd = random.Random(11)
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    stops = [(0.0, (26, 24, 74)), (0.42, (92, 56, 138)), (0.72, (236, 112, 140)), (0.88, (255, 176, 126)), (1.0, (255, 208, 140))]
    horizon = int(net_y * 0.9)
    for y in range(horizon):
        t = y / max(1, horizon - 1)
        for (t0, c0), (t1, c1) in zip(stops, stops[1:], strict=False):
            if t <= t1:
                col = theme.mix(c0, c1, (t - t0) / (t1 - t0))
                break
        else:
            col = stops[-1][1]
        pygame.draw.line(s, col, (0, y), (w, y))
    for _ in range(46):
        x, y = rnd.uniform(0, w), rnd.uniform(0, horizon * 0.45)
        b = rnd.randint(120, 255)
        pygame.draw.circle(s, (b, b, 255), (x, y), rnd.choice((1, 1, 1.4)))
    sx, sy = w * 0.74, horizon - 18
    draw.glow(s, (sx, sy), 190, (255, 150, 90), 0.8)
    draw.glow(s, (sx, sy), 90, (255, 220, 150), 0.9)
    pygame.draw.circle(s, (255, 238, 190), (sx, sy), 30)
    for color, base, amp in (((120, 70, 140), horizon + 6, 46), ((84, 52, 116), horizon + 14, 32), ((52, 38, 92), horizon + 22, 22)):
        pts = [(0, h)]
        for x in range(0, w + 20, 20):
            pts.append((x, base - amp * (0.5 + 0.5 * math.sin(x * 0.013 + base) * math.cos(x * 0.031 + base * 0.2))))
        pts.append((w, h))
        pygame.draw.polygon(s, color, pts)
    # ground
    for y in range(net_y + 8, h):
        t = (y - net_y - 8) / max(1, h - net_y - 8)
        pygame.draw.line(s, theme.mix((46, 70, 86), (20, 30, 48), t), (0, y), (w, y))
    for _ in range(40):
        x = rnd.uniform(0, w)
        y = rnd.uniform(net_y + 12, h - 4)
        pygame.draw.line(s, (70, 110, 110), (x, y), (x + rnd.uniform(-3, 3), y - rnd.uniform(4, 9)), 2)
    mask = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, w, h), border_radius=22)
    s.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return s


def cloud(w: int = 120, h: int = 40) -> pygame.Surface:
    big = _big(w, h)
    for cx, cy, rx, ry in ((0.3, 0.62, 0.26, 0.28), (0.5, 0.45, 0.24, 0.36), (0.7, 0.62, 0.26, 0.28), (0.5, 0.72, 0.42, 0.22)):
        pygame.draw.ellipse(big, (255, 226, 226, 120), ((cx - rx) * w * SS, (cy - ry) * h * SS, rx * 2 * w * SS, ry * 2 * h * SS))
    return _down(big, w, h)


# --------------------------------------------------------------------------- balloons


def balloon(color, w: int = 62, h: int = 78) -> pygame.Surface:
    """Glossy balloon with a knot at the bottom centre."""
    big = _big(w, h)
    sc = SS
    body_h = h - 10
    base = color
    dark = theme.shade(color, 0.62)
    light = theme.mix(color, (255, 255, 255), 0.6)
    pygame.draw.ellipse(big, dark, (2 * sc, 1 * sc, (w - 4) * sc, (body_h) * sc))
    pygame.draw.ellipse(big, base, (2 * sc, 1 * sc, (w - 12) * sc, (body_h - 4) * sc))
    pygame.draw.polygon(big, dark, [((w / 2 - 5) * sc, (body_h - 1) * sc), ((w / 2 + 5) * sc, (body_h - 1) * sc), (w / 2 * sc, (h - 3) * sc)])
    pygame.draw.polygon(big, base, [((w / 2 - 5) * sc, (body_h - 2) * sc), ((w / 2 + 2) * sc, (body_h - 2) * sc), (w / 2 * sc, (h - 5) * sc)])
    pygame.draw.ellipse(big, light, (w * 0.2 * sc, h * 0.12 * sc, w * 0.2 * sc, h * 0.26 * sc))
    pygame.draw.ellipse(big, (255, 255, 255), (w * 0.24 * sc, h * 0.16 * sc, w * 0.08 * sc, h * 0.1 * sc))
    return _down(big, w, h)


# --------------------------------------------------------------------------- explorer

ES = 1.2                          # on-screen scale of the explorer sprite
EXPLORER_W, EXPLORER_H = int(100 * ES), int(116 * ES)
PANTS = (58, 74, 128)
SKIN = (255, 212, 170)
SHIRT = (46, 176, 170)
BOOT = (70, 48, 52)


def explorer(mood: str) -> pygame.Surface:
    """Head, hat, scarf and torso. Legs and arms are drawn per frame so they can swing."""
    w, h = 100, 116
    big = _big(w, h)
    sc = SS

    def P(x, y):
        return (x * sc, y * sc)

    # backpack and torso
    pygame.draw.rect(big, (255, 150, 70), (26 * sc, 68 * sc, 48 * sc, 32 * sc), border_radius=8 * sc)
    pygame.draw.rect(big, SHIRT, (33 * sc, 64 * sc, 34 * sc, 40 * sc), border_radius=10 * sc)
    pygame.draw.rect(big, theme.shade(SHIRT, 0.7), (33 * sc, 92 * sc, 34 * sc, 12 * sc), border_radius=6 * sc)
    pygame.draw.line(big, (130, 84, 60), P(38, 66), P(60, 100), 4 * sc)
    pygame.draw.line(big, (130, 84, 60), P(62, 66), P(40, 100), 4 * sc)
    pygame.draw.circle(big, (255, 214, 110), P(50, 83), 4 * sc)
    pygame.draw.rect(big, PANTS, (34 * sc, 100 * sc, 32 * sc, 14 * sc), border_radius=5 * sc)
    pygame.draw.line(big, theme.shade(PANTS, 0.7), P(50, 104), P(50, 114), 2 * sc)
    # scarf
    pygame.draw.ellipse(big, (240, 84, 100), (32 * sc, 58 * sc, 36 * sc, 11 * sc))
    pygame.draw.polygon(big, (214, 60, 84), [P(56, 64), P(70, 70), P(66, 80), P(58, 72)])
    # head
    pygame.draw.circle(big, SKIN, P(50, 42), 20 * sc)
    pygame.draw.circle(big, (255, 150, 150), P(38, 50), 4 * sc)
    pygame.draw.circle(big, (255, 150, 150), P(62, 50), 4 * sc)
    ink = (52, 34, 54)
    ex, ey = (42, 44), (58, 44)
    if mood == "happy":
        pygame.draw.arc(big, ink, ((ex[0] - 4) * sc, (ey[1] - 3) * sc, 8 * sc, 8 * sc), 0.2, math.pi - 0.2, 2 * sc)
        pygame.draw.arc(big, ink, ((ey[0] - 4) * sc, (ey[1] - 3) * sc, 8 * sc, 8 * sc), 0.2, math.pi - 0.2, 2 * sc)
        pygame.draw.ellipse(big, ink, (44 * sc, 52 * sc, 12 * sc, 8 * sc))
        pygame.draw.ellipse(big, (240, 100, 110), (46 * sc, 56 * sc, 8 * sc, 4 * sc))
    elif mood == "dizzy":
        for cx, cy in (ex, ey):
            pygame.draw.line(big, ink, P(cx - 3, cy - 3), P(cx + 3, cy + 3), 2 * sc)
            pygame.draw.line(big, ink, P(cx - 3, cy + 3), P(cx + 3, cy - 3), 2 * sc)
        pygame.draw.lines(big, ink, False, [P(43, 57), P(47, 54), P(51, 58), P(55, 54), P(58, 57)], 2 * sc)
    elif mood in ("worried", "scared"):
        r = 4 if mood == "scared" else 3
        for cx, cy in (ex, ey):
            pygame.draw.circle(big, (255, 255, 255), P(cx, cy), (r + 2) * sc)
            pygame.draw.circle(big, ink, P(cx, cy + 0.5), r * sc)
        pygame.draw.line(big, ink, P(37, 36), P(46, 38), 2 * sc)
        pygame.draw.line(big, ink, P(63, 36), P(54, 38), 2 * sc)
        pygame.draw.ellipse(big, ink, (46 * sc, 53 * sc, 8 * sc, (9 if mood == "scared" else 6) * sc))
    else:
        for cx, cy in (ex, ey):
            pygame.draw.circle(big, ink, P(cx, cy), 3 * sc)
            pygame.draw.circle(big, (255, 255, 255), P(cx + 1, cy - 1), 1 * sc)
        pygame.draw.arc(big, ink, (44 * sc, 49 * sc, 12 * sc, 8 * sc), math.pi + 0.3, math.tau - 0.3, 2 * sc)
    # explorer hat
    pygame.draw.ellipse(big, (214, 168, 90), (16 * sc, 22 * sc, 68 * sc, 17 * sc))
    pygame.draw.ellipse(big, (176, 128, 66), (16 * sc, 30 * sc, 68 * sc, 8 * sc), 0)
    pygame.draw.ellipse(big, (214, 168, 90), (16 * sc, 22 * sc, 68 * sc, 15 * sc))
    pygame.draw.ellipse(big, (232, 190, 110), (28 * sc, 4 * sc, 44 * sc, 34 * sc))
    pygame.draw.rect(big, (214, 168, 90), (28 * sc, 20 * sc, 44 * sc, 14 * sc))
    pygame.draw.rect(big, (150, 82, 62), (28 * sc, 24 * sc, 44 * sc, 7 * sc))
    pygame.draw.polygon(big, (255, 214, 110), [(50 * sc, (22.5) * sc), (52 * sc, 27 * sc), (50 * sc, 31.5 * sc), (48 * sc, 27 * sc)])
    pygame.draw.ellipse(big, (244, 210, 140), (36 * sc, 7 * sc, 12 * sc, 7 * sc))
    return _down(big, EXPLORER_W, EXPLORER_H)


def net_post(h: int = 56) -> pygame.Surface:
    w = 14
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(s, (236, 232, 244), (3, 0, 8, h), border_radius=4)
    for y in range(6, h, 14):
        pygame.draw.rect(s, (240, 84, 100), (3, y, 8, 7))
    pygame.draw.circle(s, (255, 214, 110), (7, 3), 5)
    return s


def key_sprite(letter: str, state: str, w: int, h: int) -> pygame.Surface:
    """One on-screen keyboard key. ``state``: idle | ok | bad. Never relies on colour alone: icons mark ok/bad."""
    from ...gfx import icons
    from ...gfx.text import vtext

    if state == "ok":
        top, bottom, border, ink = (34, 110, 86), (22, 70, 62), theme.GREEN, theme.TEXT
    elif state == "bad":
        top, bottom, border, ink = (46, 34, 56), (28, 22, 40), (170, 70, 84), theme.TEXT_FAINT
    else:
        top, bottom, border, ink = theme.SURFACE_3, theme.SURFACE_2, theme.BORDER, theme.TEXT
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    s.blit(draw.round_rect_surface((w, h), 12, border), (0, 0))
    s.blit(draw.gradient_round_rect((w - 4, h - 4), 10, top, bottom), (2, 2))
    if state == "idle":
        pygame.draw.line(s, (255, 255, 255, 36), (10, 4), (w - 10, 4), 2)
    img = vtext(letter, 22, ink, 1.15)
    s.blit(img, img.get_rect(center=(w // 2, h // 2 + 1)))
    if state == "ok":
        pygame.draw.circle(s, theme.GREEN, (w - 12, 12), 8)
        icons.draw_icon(s, "check", (w - 12, 12), 11, theme.TEXT_DARK, 2.6)
    elif state == "bad":
        pygame.draw.line(s, (220, 90, 104), (12, h - 12), (w - 12, 12), 3)
        pygame.draw.circle(s, (170, 70, 84), (w - 12, 12), 8)
        icons.draw_icon(s, "close", (w - 12, 12), 10, theme.TEXT, 2.6)
    return s

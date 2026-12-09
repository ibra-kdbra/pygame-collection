"""Procedural icon set drawn on a 24x24 grid, cached per size and colour."""

from __future__ import annotations

import math

import pygame

from . import draw, theme


class _Pen:
    def __init__(self, surf: pygame.Surface, scale: float, color, weight: float):
        self.s = surf
        self.k = scale
        self.c = color
        self.w = max(1.0, weight * scale)

    def p(self, x, y):
        return (x * self.k, y * self.k)

    def line(self, pts, w=None):
        pts = [self.p(*q) for q in pts]
        width = self.w if w is None else w * self.k
        for i in range(len(pts) - 1):
            (ax, ay), (bx, by) = pts[i], pts[i + 1]
            dx, dy = bx - ax, by - ay
            ln = math.hypot(dx, dy) or 1
            nx, ny = -dy / ln * width / 2, dx / ln * width / 2
            pygame.draw.polygon(self.s, self.c, [(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)])
        for q in pts:
            pygame.draw.circle(self.s, self.c, q, width / 2)

    def poly(self, pts, color=None):
        pygame.draw.polygon(self.s, color or self.c, [self.p(*q) for q in pts])

    def circle(self, cx, cy, r, w=0, color=None):
        pygame.draw.circle(self.s, color or self.c, self.p(cx, cy), r * self.k, int(w * self.k) if w else 0)

    def rect(self, x, y, w, h, r=0, width=0, color=None):
        pygame.draw.rect(self.s, color or self.c, (x * self.k, y * self.k, w * self.k, h * self.k),
                         int(width * self.k) if width else 0, border_radius=int(r * self.k))

    def arc(self, cx, cy, r, a0, a1, w=None, n=24):
        pts = [(cx + math.cos(a0 + (a1 - a0) * i / n) * r, cy + math.sin(a0 + (a1 - a0) * i / n) * r) for i in range(n + 1)]
        self.line(pts, w)

    def erase_circle(self, cx, cy, r):
        pygame.draw.circle(self.s, (0, 0, 0, 0), self.p(cx, cy), r * self.k)


def _heart(cx, cy, s):
    pts = []
    for i in range(60):
        t = i / 60 * math.tau
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + x * s, cy + y * s))
    return pts


def _gear(pen: _Pen):
    pts = []
    teeth = 8
    for i in range(teeth * 4):
        a = i / (teeth * 4) * math.tau
        r = 10 if (i % 4) in (0, 1) else 7.6
        pts.append((12 + math.cos(a) * r, 12 + math.sin(a) * r))
    pen.poly(pts)
    pen.erase_circle(12, 12, 3.6)


def _draw(name: str, pen: _Pen):
    L = pen.line
    if name == "play":
        pen.poly([(7, 4.5), (19.5, 12), (7, 19.5)])
    elif name == "pause":
        pen.rect(6, 4.5, 4.2, 15, r=1.2)
        pen.rect(13.8, 4.5, 4.2, 15, r=1.2)
    elif name == "back":
        L([(19, 12), (5.5, 12)])
        L([(11, 6), (5, 12), (11, 18)])
    elif name == "forward":
        L([(5, 12), (18.5, 12)])
        L([(13, 6), (19, 12), (13, 18)])
    elif name == "close":
        L([(6, 6), (18, 18)])
        L([(18, 6), (6, 18)])
    elif name == "restart":
        pen.arc(12, 12, 7, math.radians(-40), math.radians(250))
        pen.poly([(16.5, 2.5), (20.5, 8.2), (13.6, 8.8)])
    elif name == "home":
        L([(3.5, 11.5), (12, 4), (20.5, 11.5)])
        L([(6, 10), (6, 20), (18, 20), (18, 10)])
        L([(10.2, 20), (10.2, 14.5), (13.8, 14.5), (13.8, 20)])
    elif name == "heart":
        pen.poly(_heart(12, 12.8, 0.56))
    elif name == "heart_outline":
        pts = _heart(12, 12.8, 0.52)
        L(pts + [pts[0]], 2.0)
    elif name == "star":
        pen.poly(draw.star_points((12, 12.6), 10.2, 4.4))
    elif name == "settings":
        _gear(pen)
    elif name == "trophy":
        pen.poly([(6.5, 3.5), (17.5, 3.5), (17, 9.5), (14.5, 13.5), (9.5, 13.5), (7, 9.5)])
        pen.arc(6.5, 7.5, 3, math.radians(90), math.radians(270), 1.6)
        pen.arc(17.5, 7.5, 3, math.radians(-90), math.radians(90), 1.6)
        pen.rect(10.8, 13, 2.4, 4.5)
        pen.rect(7.5, 17.5, 9, 3, r=1)
    elif name == "volume":
        pen.poly([(3.5, 9), (7.5, 9), (12.5, 4.5), (12.5, 19.5), (7.5, 15), (3.5, 15)])
        pen.arc(13, 12, 4, -0.9, 0.9, 1.8)
        pen.arc(13, 12, 7.5, -0.9, 0.9, 1.8)
    elif name == "mute":
        pen.poly([(3.5, 9), (7.5, 9), (12.5, 4.5), (12.5, 19.5), (7.5, 15), (3.5, 15)])
        L([(15.5, 9), (21, 15)], 1.8)
        L([(21, 9), (15.5, 15)], 1.8)
    elif name == "music":
        pen.circle(7.5, 17.5, 3.2)
        pen.circle(17.5, 15.5, 3.2)
        L([(10.5, 17.5), (10.5, 5.5), (20.5, 3.5), (20.5, 15.5)], 2)
    elif name == "fullscreen":
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            cx, cy = 12 - 7.5 * sx, 12 - 7.5 * sy
            L([(cx, cy + 5 * sy), (cx, cy), (cx + 5 * sx, cy)])
    elif name == "info":
        pen.circle(12, 12, 9.5, 2)
        pen.circle(12, 7.5, 1.5)
        L([(12, 11), (12, 17)], 2.4)
    elif name == "help":
        pen.circle(12, 12, 9.5, 2)
        pen.arc(12, 9.5, 3, math.radians(180), math.radians(400), 2.2)
        L([(13.3, 12.2), (12, 13.5), (12, 14.5)], 2.2)
        pen.circle(12, 17.3, 1.4)
    elif name == "check":
        L([(5, 12.5), (10, 17.5), (19.5, 6.5)])
    elif name == "lock":
        pen.rect(5, 10.5, 14, 10, r=2)
        pen.arc(12, 10.5, 4.6, math.pi, math.tau, 2.2)
        L([(7.4, 10.5), (7.4, 9.5)], 2.2)
        L([(16.6, 10.5), (16.6, 9.5)], 2.2)
    elif name == "search":
        pen.circle(10.5, 10.5, 6.5, 2.2)
        L([(15.5, 15.5), (20, 20)], 2.6)
    elif name in ("chevron_left", "chevron_right", "chevron_up", "chevron_down"):
        pts = {"chevron_left": [(15, 5), (8, 12), (15, 19)], "chevron_right": [(9, 5), (16, 12), (9, 19)],
               "chevron_up": [(5, 15), (12, 8), (19, 15)], "chevron_down": [(5, 9), (12, 16), (19, 9)]}[name]
        L(pts)
    elif name in ("up", "down", "left", "right"):
        rot = {"up": 0, "right": 90, "down": 180, "left": 270}[name]
        a = math.radians(rot)

        def r(x, y):
            x, y = x - 12, y - 12
            return (12 + x * math.cos(a) - y * math.sin(a), 12 + x * math.sin(a) + y * math.cos(a))

        pen.poly([r(12, 4), r(19.5, 13), r(14.5, 13), r(14.5, 20), r(9.5, 20), r(9.5, 13), r(4.5, 13)])
    elif name == "plus":
        L([(12, 5), (12, 19)])
        L([(5, 12), (19, 12)])
    elif name == "minus":
        L([(5, 12), (19, 12)])
    elif name == "grid":
        for x, y in ((4, 4), (13, 4), (4, 13), (13, 13)):
            pen.rect(x, y, 7, 7, r=2)
    elif name == "list":
        for y in (6, 12, 18):
            pen.circle(5, y, 1.6)
            L([(9, y), (20, y)], 2)
    elif name == "keyboard":
        pen.rect(2.5, 6, 19, 12, r=2.5, width=2)
        for x in (6, 9.3, 12.6, 15.9):
            pen.rect(x - 0.9, 9, 1.8, 1.8)
        L([(7.5, 14.5), (16.5, 14.5)], 1.8)
    elif name == "gamepad":
        pts = [(6, 7), (18, 7), (21.5, 16.5), (19.5, 19), (16, 16), (8, 16), (4.5, 19), (2.5, 16.5)]
        pen.poly(pts)
        pen.rect(6.2, 9.4, 1.6, 5, color=(0, 0, 0, 0))
        pen.rect(4.5, 11.1, 5, 1.6, color=(0, 0, 0, 0))
        pen.erase_circle(16, 10.2, 1.1)
        pen.erase_circle(18.2, 12.4, 1.1)
    elif name == "mouse":
        pen.rect(6.5, 3.5, 11, 17, r=5.5, width=2)
        L([(12, 6.5), (12, 10)], 2)
    elif name == "touch":
        pen.circle(10, 7, 3.5, 1.8)
        L([(10, 7), (10, 17)], 2.6)
        L([(10, 12), (17, 13.5), (17, 19.5), (12, 21)], 2.2)
    elif name == "timer":
        pen.circle(12, 13, 8.5, 2.2)
        L([(12, 13), (12, 8.5)], 2.2)
        L([(12, 13), (15, 15)], 2.2)
        L([(10, 2.8), (14, 2.8)], 2.2)
    elif name == "flag":
        L([(6, 21), (6, 3.5)], 2.2)
        pen.poly([(6, 4), (19, 7.5), (6, 12)])
    elif name == "bomb":
        pen.circle(11, 14, 7)
        L([(15.5, 9), (18, 5.5)], 2.2)
        pen.circle(19.5, 4, 1.8)
    elif name == "eye":
        pts = [(2.5, 12), (7, 7), (12, 5.5), (17, 7), (21.5, 12), (17, 17), (12, 18.5), (7, 17), (2.5, 12)]
        L(pts, 2)
        pen.circle(12, 12, 3.4)
    elif name == "sparkle":
        pen.poly([(12, 2), (14, 10), (22, 12), (14, 14), (12, 22), (10, 14), (2, 12), (10, 10)])
    elif name == "flame":
        def curve(*segs):
            pts = []
            for p0, c1, c2, p1 in segs:
                for i in range(12):
                    t = i / 12
                    u = 1 - t
                    pts.append((u ** 3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * p1[0],
                                u ** 3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * p1[1]))
            return pts

        pen.poly(curve(((12, 22), (17.6, 22), (19.6, 16.4), (17, 12)),
                       ((17, 12), (15.4, 9.4), (15.6, 6.2), (12.6, 2)),
                       ((12.6, 2), (12.4, 6), (9, 8), (7.2, 11.4)),
                       ((7.2, 11.4), (5, 15.6), (5.6, 22), (12, 22))))
        pen.poly(curve(((12, 20.4), (15, 20.4), (15.8, 17.6), (14.2, 15.1)),
                       ((14.2, 15.1), (13.4, 13.8), (13, 12.6), (12.4, 10.6)),
                       ((12.4, 10.6), (11.8, 12.8), (10, 13.8), (9.7, 15.8)),
                       ((9.7, 15.8), (9.1, 18.4), (10, 20.4), (12, 20.4))), color=(0, 0, 0, 0))
    elif name == "bolt":
        pen.poly([(13.5, 2), (5, 13.5), (11, 13.5), (9.5, 22), (19, 9.5), (13, 9.5)])
    elif name == "user":
        pen.circle(12, 8, 4.3)
        pen.arc(12, 21, 8, math.pi, math.tau, 2.4)
    elif name == "undo":
        pen.arc(12.5, 13.5, 6.8, math.radians(-90), math.radians(140), 2.2)
        L([(12.5, 6.7), (6, 6.7)], 2.2)
        pen.poly([(4, 6.7), (9.5, 2.2), (9.5, 11.2)])
    elif name == "redo":
        pen.arc(11.5, 13.5, 6.8, math.radians(40), math.radians(270), 2.2)
        L([(11.5, 6.7), (18, 6.7)], 2.2)
        pen.poly([(20, 6.7), (14.5, 2.2), (14.5, 11.2)])
    elif name == "brush":
        L([(19.5, 4.5), (11, 13)], 2.6)
        pen.poly([(9, 12), (12.5, 15.5), (9.5, 19.5), (4, 20.5), (5, 15)])
    elif name == "eraser":
        pen.poly([(13, 4), (21, 12), (13, 20), (5, 12)])
        pen.poly([(9, 8), (17, 16), (13, 20), (5, 12)], color=(0, 0, 0, 0))
        L([(13, 4), (21, 12), (13, 20), (5, 12), (13, 4)], 1.8)
        L([(9, 20.5), (20, 20.5)], 1.8)
    elif name == "fill":
        L([(5, 11), (12, 4), (19, 11), (12, 18), (5, 11)], 2)
        pen.poly([(5, 11), (19, 11), (12, 18)])
        pen.circle(20.5, 17.5, 2.2)
        pen.poly([(18.3, 17.5), (20.5, 12.5), (22.7, 17.5)])
    elif name == "move":
        L([(12, 3.5), (12, 20.5)], 2)
        L([(3.5, 12), (20.5, 12)], 2)
        for pts in (((12, 2), (8.8, 5.6), (15.2, 5.6)), ((12, 22), (8.8, 18.4), (15.2, 18.4)),
                    ((2, 12), (5.6, 8.8), (5.6, 15.2)), ((22, 12), (18.4, 8.8), (18.4, 15.2))):
            pen.poly(list(pts))
    elif name == "copy":
        pen.rect(8.5, 8.5, 12, 12.5, r=2.4, width=2.1)
        L([(15.5, 5.6), (15.5, 4.6), (14.6, 3.5), (5.4, 3.5), (4, 4.9), (4, 14.4), (5.2, 15.6), (6.2, 15.6)], 2.1)
    elif name == "paste":
        pen.rect(4.5, 5.5, 15, 16, r=2.6, width=2.1)
        pen.rect(8.5, 3, 7, 4.6, r=1.6)
        L([(12, 10), (12, 17.2)], 2.1)
        L([(8.8, 14.2), (12, 17.4), (15.2, 14.2)], 2.1)
    elif name == "trash":
        L([(4, 6.5), (20, 6.5)], 2)
        L([(9.5, 6.5), (9.5, 3.5), (14.5, 3.5), (14.5, 6.5)], 1.8)
        pen.poly([(6, 8.5), (18, 8.5), (16.8, 20.5), (7.2, 20.5)])
        L([(10.2, 11), (10.5, 18)], 1.4)
        L([(13.8, 11), (13.5, 18)], 1.4)
    elif name in ("zoom_in", "zoom_out"):
        pen.circle(10, 10, 6.5, w=2.2)
        L([(15, 15), (20.5, 20.5)], 2.6)
        L([(7, 10), (13, 10)], 2)
        if name == "zoom_in":
            L([(10, 7), (10, 13)], 2)
    elif name == "bulb":
        pen.circle(12, 10, 6.5)
        pen.rect(9, 15, 6, 3.5)
        L([(9.5, 20.5), (14.5, 20.5)], 2)
    elif name == "shuffle":
        L([(3, 7), (8, 7), (16, 17), (20, 17)], 2)
        L([(3, 17), (8, 17), (16, 7), (20, 7)], 2)
        pen.poly([(21.5, 7), (18, 4), (18, 10)])
        pen.poly([(21.5, 17), (18, 14), (18, 20)])
    elif name == "cube":
        L([(12, 3), (20, 7.5), (20, 16.5), (12, 21), (4, 16.5), (4, 7.5), (12, 3)], 2)
        L([(4, 7.5), (12, 12), (20, 7.5)], 2)
        L([(12, 12), (12, 21)], 2)
    elif name == "puzzle":
        pen.rect(4, 7, 13, 13, r=2)
        pen.circle(10.5, 6, 3)
        pen.circle(18, 13.5, 3)
    elif name == "joystick":
        pen.circle(12, 7, 4)
        L([(12, 10), (12, 16)], 2.4)
        pen.rect(4, 15.5, 16, 5.5, r=2)
    elif name == "sword":
        L([(5, 19), (18, 6)], 2.4)
        L([(17, 4), (20, 7)], 2.4)
        L([(4.5, 14.5), (9.5, 19.5)], 2.4)
    elif name == "dice":
        pen.rect(3.5, 3.5, 17, 17, r=4)
        for x, y in ((8, 8), (16, 8), (12, 12), (8, 16), (16, 16)):
            pen.erase_circle(x, y, 1.7)
    elif name == "power":
        pen.arc(12, 13, 7.5, math.radians(-50), math.radians(230), 2.2)
        L([(12, 3.5), (12, 11)], 2.2)
    else:
        pen.circle(12, 12, 4)


def icon(name: str, size: int, color=theme.TEXT, weight: float = 2.2) -> pygame.Surface:
    key = ("icon", name, size, tuple(color), weight)

    def make():
        ss = 4
        big = pygame.Surface((size * ss, size * ss), pygame.SRCALPHA)
        pen = _Pen(big, size * ss / 24, color, weight)
        _draw(name, pen)
        return pygame.transform.smoothscale(big, (size, size))

    return draw.cached(key, make)


def draw_icon(surf, name, center, size=24, color=theme.TEXT, weight=2.2, alpha=None) -> pygame.Rect:
    img = icon(name, size, color, weight)
    if alpha is not None and alpha < 255:
        img = img.copy()
        img.set_alpha(int(alpha))
    rect = img.get_rect(center=(round(center[0]), round(center[1])))
    surf.blit(img, rect)
    return rect

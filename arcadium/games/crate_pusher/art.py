"""Crate Courier sprites. Everything is drawn in code and cached per tile size."""

from __future__ import annotations

import math

import pygame

from ...gfx import draw, theme

WALL = (56, 64, 102)
WALL_TOP = (92, 104, 152)
WALL_DARK = (30, 35, 62)
FLOOR_A = (44, 53, 86)
FLOOR_B = (50, 60, 96)
GOAL = theme.GREEN
CRATE = (232, 148, 62)
CRATE_DARK = (150, 84, 36)
CRATE_LIT = (96, 236, 150)
ROBOT = theme.CYAN
ROBOT_DARK = (38, 112, 150)


def _rr(surf, rect, color, radius, border=0, border_color=None):
    surf.blit(draw.round_rect_surface((int(rect[2]), int(rect[3])), int(radius), color, border, border_color),
              (int(rect[0]), int(rect[1])))


def render_board(level, ts, box):
    """Floor, walls and goal pads for the whole room as one surface (rebuilt per level)."""
    x0, y0, x1, y1 = box
    w, h = (x1 - x0 + 1) * ts, (y1 - y0 + 1) * ts
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    inset = max(1, ts // 24)
    wall_depth = max(3, ts // 6)
    for cy in range(y0, y1 + 1):
        for cx in range(x0, x1 + 1):
            i = cy * level.w + cx
            px, py = (cx - x0) * ts, (cy - y0) * ts
            if level.floor[i]:
                col = FLOOR_A if (cx + cy) % 2 else FLOOR_B
                _rr(s, (px + inset, py + inset, ts - inset * 2, ts - inset * 2), col, max(2, ts // 9))
            elif level.shown[i]:
                below_wall = level.shown[i + level.w] and not level.floor[i + level.w]
                face = pygame.Rect(px, py, ts, ts)
                pygame.draw.rect(s, WALL_DARK, face)
                top = pygame.Rect(px, py, ts, ts - (0 if below_wall else wall_depth))
                pygame.draw.rect(s, WALL, top)
                pygame.draw.rect(s, WALL_TOP, (px, py, ts, max(2, ts // 12)))
                # brick seams, offset every other row
                seam = (48, 56, 90)
                for row in range(2):
                    ry = py + (row + 1) * (top.h // 3)
                    pygame.draw.line(s, seam, (px, ry), (px + ts - 1, ry), 1)
                    off = (ts // 2) if (cy + row) % 2 else ts // 4
                    for bx in (off, off + ts // 2):
                        if 0 < bx < ts:
                            pygame.draw.line(s, seam, (px + bx, ry), (px + bx, ry - top.h // 3), 1)
    for g in level.goals:
        cx, cy = g % level.w, g // level.w
        _goal_pad(s, (cx - x0) * ts, (cy - y0) * ts, ts)
    return s


def _goal_pad(s, px, py, ts):
    c = (px + ts / 2, py + ts / 2)
    r = ts * 0.34
    pts = [(c[0], c[1] - r), (c[0] + r, c[1]), (c[0], c[1] + r), (c[0] - r, c[1])]
    pygame.draw.polygon(s, theme.mix(FLOOR_A, GOAL, 0.22), pts)
    draw.polyline(s, GOAL, pts, max(2, ts // 16), closed=True)
    draw.circle(s, GOAL, c, ts * 0.07)


def crate(ts, lit):
    """A wooden crate; when ``lit`` it turns mint green and shows a check mark (shape cue, not colour only)."""
    def make():
        s = pygame.Surface((ts, ts), pygame.SRCALPHA)
        pad = max(2, int(ts * 0.09))
        size = ts - pad * 2
        base = CRATE_LIT if lit else CRATE
        dark = theme.mix(base, (20, 24, 40), 0.55)
        _rr(s, (pad, pad + 2, size, size), (0, 0, 0, 70), ts * 0.14)
        _rr(s, (pad, pad, size, size), dark, ts * 0.14)
        _rr(s, (pad + 2, pad + 2, size - 4, size - 4), base, ts * 0.11)
        inner = pygame.Rect(pad + ts * 0.14, pad + ts * 0.14, size - ts * 0.28, size - ts * 0.28)
        pygame.draw.rect(s, theme.mix(base, dark, 0.35), inner, max(2, ts // 16), border_radius=max(2, ts // 14))
        if lit:
            c = inner.center
            u = ts * 0.12
            draw.polyline(s, (14, 60, 40), [(c[0] - u * 1.4, c[1]), (c[0] - u * 0.3, c[1] + u * 1.1), (c[0] + u * 1.6, c[1] - u * 1.2)],
                          max(3, ts // 10))
        else:
            draw.line(s, theme.mix(base, dark, 0.45), inner.topleft, inner.bottomright, max(2, ts // 14))
            draw.line(s, theme.mix(base, dark, 0.45), inner.topright, inner.bottomleft, max(2, ts // 14))
        for bx, by in ((pad + 5, pad + 5), (ts - pad - 5, pad + 5), (pad + 5, ts - pad - 5), (ts - pad - 5, ts - pad - 5)):
            draw.circle(s, theme.mix(base, theme.WHITE, 0.5), (bx, by), max(1.5, ts * 0.035))
        return s

    return draw.cached(("cc_crate", ts, lit), make)


def robot(ts, facing, frame):
    """The courier. facing: 0 up, 1 down, 2 left, 3 right. frame 0..3 swings the treads while walking."""
    def make():
        s = pygame.Surface((ts, ts), pygame.SRCALPHA)
        u = ts / 64.0
        cx = ts / 2
        swing = (0, 1, 0, -1)[frame % 4]
        bob = 0 if frame % 2 == 0 else -1.5 * u
        side = facing in (2, 3)
        sgn = -1 if facing == 2 else 1
        pygame.draw.ellipse(s, (0, 0, 0, 80), (cx - 22 * u, ts - 15 * u, 44 * u, 10 * u))
        # treads
        tw = 15 * u if not side else 20 * u
        for k, off in enumerate((-12, 12) if not side else (-7, 7)):
            lift = swing * 3 * u * (1 if k else -1) if not side else 0
            sx = swing * 4 * u * (1 if k else -1) if side else 0
            _rr(s, (cx + off * u - tw / 2 + sx, ts - 21 * u + lift, tw, 13 * u), (34, 40, 66), 5 * u)
        # body
        bw = 38 * u if not side else 30 * u
        by = 31 * u + bob
        _rr(s, (cx - bw / 2, by, bw, 22 * u), ROBOT_DARK, 8 * u)
        _rr(s, (cx - bw / 2 + 2 * u, by, bw - 4 * u, 19 * u), ROBOT, 7 * u)
        pygame.draw.rect(s, theme.AMBER, (cx - 6 * u + (sgn * 4 * u if side else 0), by + 7 * u, 12 * u, 5 * u), border_radius=int(2 * u))
        # arm on the visible side
        if side:
            ax = cx - sgn * 2 * u
            draw.circle(s, ROBOT_DARK, (ax, by + 11 * u), 6 * u)
            draw.circle(s, ROBOT, (ax, by + 10.5 * u), 4.6 * u)
        else:
            for sx in (-1, 1):
                draw.circle(s, ROBOT_DARK, (cx + sx * (bw / 2 + 1 * u), by + 10 * u), 5.5 * u)
        # head
        hw = 44 * u if not side else 38 * u
        hy = 11 * u + bob
        _rr(s, (cx - hw / 2, hy, hw, 26 * u), ROBOT_DARK, 10 * u)
        _rr(s, (cx - hw / 2 + 2 * u, hy, hw - 4 * u, 23 * u), theme.mix(ROBOT, theme.WHITE, 0.25), 9 * u)
        if facing == 1:
            _rr(s, (cx - 16 * u, hy + 5 * u, 32 * u, 14 * u), (16, 22, 44), 6 * u)
            for sx in (-6, 6):
                draw.circle(s, theme.AMBER, (cx + sx * u, hy + 12 * u), 3.1 * u)
        elif facing == 0:
            _rr(s, (cx - 14 * u, hy + 6 * u, 28 * u, 11 * u), theme.mix(ROBOT, ROBOT_DARK, 0.5), 5 * u)
            for k in range(3):
                pygame.draw.line(s, ROBOT_DARK, (cx - 8 * u + k * 8 * u, hy + 8 * u), (cx - 8 * u + k * 8 * u, hy + 15 * u), max(1, int(1.4 * u)))
        else:
            vx = cx + sgn * 5 * u
            _rr(s, (vx - 11 * u, hy + 5 * u, 22 * u, 14 * u), (16, 22, 44), 6 * u)
            draw.circle(s, theme.AMBER, (vx + sgn * 3.5 * u, hy + 12 * u), 3.1 * u)
        # antenna
        ax = cx + (sgn * 8 * u if side else 10 * u)
        pygame.draw.line(s, ROBOT_DARK, (ax, hy), (ax, hy - 6 * u), max(1, int(2 * u)))
        draw.circle(s, theme.PINK, (ax, hy - 7 * u), 3.2 * u)
        return s

    return draw.cached(("cc_robot", ts, facing, frame % 4), make)


def star(surf, center, r, filled, color=theme.AMBER):
    """Five-point star, filled when earned and outlined when not (shape cue plus brightness)."""
    def make():
        size = int(r * 2) + 6
        img = pygame.Surface((size, size), pygame.SRCALPHA)
        pts = draw.star_points((size / 2, size / 2 + r * 0.06), r, r * 0.45)
        if filled:
            draw.polygon(img, color, pts)
        else:
            draw.polyline(img, theme.mix(theme.BG_2, theme.TEXT_FAINT, 0.9), pts, max(1.4, r * 0.18), closed=True)
        return img

    img = draw.cached(("cc_star", round(r, 1), filled, tuple(color)), make)
    surf.blit(img, (round(center[0] - img.get_width() / 2), round(center[1] - img.get_height() / 2)))


def preview(level, w, h, key):
    """Tiny map of a level for the level-select grid."""
    def make():
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        xs = [i % level.w for i in range(level.w * level.h) if level.shown[i] or level.floor[i]]
        ys = [i // level.w for i in range(level.w * level.h) if level.shown[i] or level.floor[i]]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        cell = max(2, min(w // (x1 - x0 + 1), h // (y1 - y0 + 1)))
        ox = (w - cell * (x1 - x0 + 1)) // 2
        oy = (h - cell * (y1 - y0 + 1)) // 2
        for cy in range(y0, y1 + 1):
            for cx in range(x0, x1 + 1):
                i = cy * level.w + cx
                r = pygame.Rect(ox + (cx - x0) * cell, oy + (cy - y0) * cell, cell, cell)
                if level.floor[i]:
                    pygame.draw.rect(s, FLOOR_B, r)
                    if i in level.goals:
                        pygame.draw.rect(s, GOAL, r.inflate(-max(0, cell - 3), -max(0, cell - 3)))
                    if i in level.crates:
                        pygame.draw.rect(s, CRATE, r.inflate(-1, -1))
                elif level.shown[i]:
                    pygame.draw.rect(s, WALL, r)
        return s

    return draw.cached(("cc_prev", key, w, h), make)


def cheer_arms(surf, cx, cy, ts, t):
    """Little sparkles above the courier after a delivery."""
    for k in range(3):
        a = t * 5 + k * 2.1
        draw.circle(surf, theme.AMBER, (cx + math.cos(a) * ts * 0.35, cy - ts * 0.4 + math.sin(a * 1.3) * ts * 0.12), max(1.5, ts * 0.04))

"""Procedural sprites for Circuit Siege: towers, enemies and the circuit board.

Everything is drawn once at 4x and cached, so a frame only blits.
"""

from __future__ import annotations

import math
import random

import pygame

from ...gfx import draw, theme
from .data import CELL, COLS, ENEMIES, ROWS, TOWERS

SS = 4
ANGLE_STEPS = 24
_cache: dict = {}


def _surf(w: int, h: int, fn, ss: int = SS) -> pygame.Surface:
    big = pygame.Surface((w * ss, h * ss), pygame.SRCALPHA)
    fn(big, ss)
    return pygame.transform.smoothscale(big, (w, h))


def _poly(s, color, pts, k, width=0):
    pygame.draw.polygon(s, color, [(x * k, y * k) for x, y in pts], width)


def _rrect(s, color, rect, k, radius, width=0):
    x, y, w, h = rect
    pygame.draw.rect(s, color, (x * k, y * k, w * k, h * k), int(width * k), border_radius=int(radius * k))


def _circ(s, color, c, r, k, width=0):
    pygame.draw.circle(s, color, (c[0] * k, c[1] * k), r * k, int(width * k) if width else 0)


# --------------------------------------------------------------------------- towers


def tower_base(kind: str, level: int) -> pygame.Surface:
    key = ("tbase", kind, level)
    if key in _cache:
        return _cache[key]
    col = TOWERS[kind]["color"]
    dim = theme.mix(theme.BG, col, 0.28)
    mid = theme.mix(theme.BG, col, 0.55)

    def fn(s, k):
        _rrect(s, (24, 28, 50), (3, 3, 34, 34), k, 7)
        rim = theme.mix(col, theme.AMBER, 0.65) if level >= 3 else (col if level >= 1 else mid)
        _rrect(s, rim, (3, 3, 34, 34), k, 7, width=2 if level else 1.4)
        if level >= 2:
            _rrect(s, (*col, 150), (5.2, 5.2, 29.6, 29.6), k, 5.5, width=1)
            stud = theme.AMBER if level >= 3 else col
            for sx, sy in ((7.5, 7.5), (32.5, 7.5), (7.5, 32.5), (32.5, 32.5)):
                _circ(s, stud, (sx, sy), 1.7, k)
        c = (20, 20)
        if kind == "pulse":
            _circ(s, dim, c, 12, k)
            _circ(s, mid, c, 12, k, width=1.4)
        elif kind == "rail":
            _poly(s, dim, [(20, 5), (35, 20), (20, 35), (5, 20)], k)
            _poly(s, mid, [(20, 5), (35, 20), (20, 35), (5, 20)], k, width=int(1.4 * k))
        elif kind == "mortar":
            _rrect(s, dim, (8, 8, 24, 24), k, 3)
            for rx, ry in ((10, 10), (30, 10), (10, 30), (30, 30)):
                _circ(s, mid, (rx, ry), 1.5, k)
        elif kind == "field":
            _poly(s, dim, [(20 + 14 * math.cos(math.pi / 8 + i * math.pi / 4),
                            20 + 14 * math.sin(math.pi / 8 + i * math.pi / 4)) for i in range(8)], k)
            _poly(s, mid, [(20 + 14 * math.cos(math.pi / 8 + i * math.pi / 4),
                            20 + 14 * math.sin(math.pi / 8 + i * math.pi / 4)) for i in range(8)], k,
                  width=int(1.4 * k))
        else:
            _poly(s, dim, [(20, 6), (35, 33), (5, 33)], k)
            _poly(s, mid, [(20, 6), (35, 33), (5, 33)], k, width=int(1.4 * k))
        # tier pips: filled count == upgrades bought
        for i in range(level):
            _circ(s, theme.AMBER, (20 + (i - (level - 1) / 2) * 5.5, 35.2), 1.7, k)

    _cache[key] = _surf(40, 40, fn)
    return _cache[key]


def tower_turret(kind: str, level: int, idx: int) -> tuple[pygame.Surface, pygame.Rect]:
    """The rotating head, pre-rotated in 15 degree steps. Returns (surface, rect centred at origin)."""
    key = ("tturret", kind, level, idx % ANGLE_STEPS)
    hit = _cache.get(key)
    if hit:
        return hit
    col = TOWERS[kind]["color"]
    bright = theme.mix(col, theme.WHITE, 0.55)
    lv = level

    def fn(s, k):
        c = (24, 24)
        if kind == "pulse":
            ln = 14 + lv * 2
            for off in (-3.2, 3.2):
                _rrect(s, bright, (c[0], c[1] + off - 1.5, ln, 3), k, 1)
            _circ(s, col, c, 7 + lv * 0.4, k)
            _circ(s, theme.WHITE, c, 2.6, k)
        elif kind == "rail":
            ln = 17 + lv * 2.5
            _rrect(s, bright, (c[0] - 4, c[1] - 2, ln, 4), k, 1.5)
            _rrect(s, col, (c[0] - 7, c[1] - 4.5, 9, 9), k, 2)
            for i in range(min(lv, 3)):
                _poly(s, col, [(c[0] + 3 + i * 4, c[1] - 2), (c[0] + 5 + i * 4, c[1] - 6), (c[0] + 7 + i * 4, c[1] - 2)], k)
                _poly(s, col, [(c[0] + 3 + i * 4, c[1] + 2), (c[0] + 5 + i * 4, c[1] + 6), (c[0] + 7 + i * 4, c[1] + 2)], k)
        elif kind == "mortar":
            _circ(s, col, c, 9 + lv * 0.7, k)
            _circ(s, theme.shade(col, 0.5), c, 6 + lv * 0.5, k)
            _rrect(s, bright, (c[0] + 1, c[1] - 4.5, 11 + lv, 9), k, 3)
            _rrect(s, theme.shade(col, 0.4), (c[0] + 6 + lv, c[1] - 3, 5, 6), k, 2)
        elif kind == "field":
            r = 11 + lv * 0.5
            for i in range(3):
                a0 = i * math.tau / 3
                pts = [(c[0] + math.cos(a0 + j * 0.12) * r, c[1] + math.sin(a0 + j * 0.12) * r) for j in range(7)]
                for p, q in zip(pts, pts[1:], strict=False):
                    pygame.draw.line(s, bright, (p[0] * k, p[1] * k), (q[0] * k, q[1] * k), int(2.6 * k))
            _circ(s, col, c, 4 + lv * 0.5, k)
            _circ(s, theme.WHITE, c, 1.8, k)
        else:
            for i in range(3):
                a = i * math.tau / 3
                tip = (c[0] + math.cos(a) * (11 + lv), c[1] + math.sin(a) * (11 + lv))
                pygame.draw.line(s, col, (c[0] * k, c[1] * k), (tip[0] * k, tip[1] * k), int(2.4 * k))
                _circ(s, bright, tip, 2.2, k)
            _circ(s, theme.shade(col, 0.55), c, 5, k)
            _circ(s, theme.WHITE, c, 2.4, k)

    base = _surf(48, 48, fn)
    ang = -idx * 360 / ANGLE_STEPS
    img = pygame.transform.rotate(base, ang)
    out = (img, img.get_rect())
    _cache[key] = out
    return out


def draw_tower(surf, kind: str, level: int, cx: float, cy: float, angle: float, recoil: float = 0.0, pulse: float = 0.0,
               alpha: int | None = None):
    base = tower_base(kind, level)
    if alpha is not None:
        base = base.copy()
        base.set_alpha(alpha)
    surf.blit(base, (cx - 20, cy - 20))
    idx = int(round(angle / math.tau * ANGLE_STEPS)) % ANGLE_STEPS
    img, rect = tower_turret(kind, level, idx)
    back = recoil * 2.5 if kind in ("mortar", "rail") else recoil * 1.2
    ox = -math.cos(angle) * back if kind != "field" else 0
    oy = -math.sin(angle) * back if kind != "field" else 0
    if alpha is not None:
        img = img.copy()
        img.set_alpha(alpha)
    surf.blit(img, (cx - rect.w / 2 + ox, cy - rect.h / 2 + oy))
    if pulse > 0:
        draw.circle(surf, (255, 255, 255, int(160 * pulse)), (cx, cy), 14 + 14 * (1 - pulse), 2)


# --------------------------------------------------------------------------- enemies


def enemy_sprite(kind: str, flash: bool = False, idx: int = 0) -> tuple[pygame.Surface, pygame.Rect]:
    key = ("esprite", kind, flash, idx % 16 if kind in ("runner", "shard") else 0)
    hit = _cache.get(key)
    if hit:
        return hit
    st = ENEMIES[kind]
    r = st["radius"]
    col = st["color"]
    size = int(r * 2 + 10)
    mid = size / 2
    dark = theme.shade(col, 0.35)
    light = theme.mix(col, theme.WHITE, 0.5)

    def fn(s, k):
        c = (mid, mid)
        if kind == "runner":
            pts = [(mid + r, mid), (mid - r * 0.85, mid - r * 0.85), (mid - r * 0.3, mid), (mid - r * 0.85, mid + r * 0.85)]
            _poly(s, dark, [(x - 0.8, y) for x, y in pts], k)
            _poly(s, col, pts, k)
            _circ(s, light, (mid + r * 0.1, mid), r * 0.28, k)
        elif kind == "armoured":
            hexp = [(mid + r * math.cos(i * math.pi / 3), mid + r * math.sin(i * math.pi / 3)) for i in range(6)]
            _poly(s, dark, hexp, k)
            _poly(s, col, [(mid + r * 0.8 * math.cos(i * math.pi / 3), mid + r * 0.8 * math.sin(i * math.pi / 3))
                           for i in range(6)], k)
            _poly(s, (50, 56, 84), [(mid + r * 0.45 * math.cos(i * math.pi / 3), mid + r * 0.45 * math.sin(i * math.pi / 3))
                                    for i in range(6)], k)
            for i in range(6):
                _circ(s, (70, 76, 108), (mid + r * 0.9 * math.cos(i * math.pi / 3 + 0.5),
                                         mid + r * 0.9 * math.sin(i * math.pi / 3 + 0.5)), 1.1, k)
        elif kind == "shielded":
            _circ(s, dark, c, r, k)
            _circ(s, col, c, r * 0.78, k)
            _circ(s, (24, 34, 70), c, r * 0.42, k)
            _circ(s, light, c, r * 0.2, k)
        elif kind == "swarm":
            _rrect(s, dark, (mid - r, mid - r * 0.8, r * 2, r * 1.6), k, r * 0.5)
            _rrect(s, col, (mid - r * 0.8, mid - r * 0.62, r * 1.6, r * 1.2), k, r * 0.4)
            _circ(s, (20, 40, 10), (mid + r * 0.25, mid - r * 0.2), r * 0.2, k)
            _circ(s, (20, 40, 10), (mid + r * 0.25, mid + r * 0.2), r * 0.2, k)
        elif kind == "healer":
            _circ(s, dark, c, r, k)
            _circ(s, col, c, r * 0.82, k)
            _rrect(s, theme.WHITE, (mid - r * 0.15, mid - r * 0.55, r * 0.3, r * 1.1), k, 0.6)
            _rrect(s, theme.WHITE, (mid - r * 0.55, mid - r * 0.15, r * 1.1, r * 0.3), k, 0.6)
        elif kind == "splitter":
            d = [(mid, mid - r * 1.1), (mid + r, mid), (mid, mid + r * 1.1), (mid - r, mid)]
            _poly(s, dark, d, k)
            _poly(s, col, [(mid, mid - r * 0.85), (mid + r * 0.78, mid), (mid, mid + r * 0.85), (mid - r * 0.78, mid)], k)
            pygame.draw.line(s, dark, (mid * k, (mid - r) * k), (mid * k, (mid + r) * k), int(1.6 * k))
            pygame.draw.line(s, dark, ((mid - r * 0.7) * k, mid * k), ((mid + r * 0.7) * k, mid * k), int(1.6 * k))
        elif kind == "shard":
            tri = [(mid + r, mid), (mid - r * 0.8, mid - r * 0.8), (mid - r * 0.8, mid + r * 0.8)]
            _poly(s, dark, tri, k)
            _poly(s, col, [(mid + r * 0.6, mid), (mid - r * 0.5, mid - r * 0.5), (mid - r * 0.5, mid + r * 0.5)], k)
        else:  # boss
            pts = []
            for i in range(24):
                rr = r * (1.0 if i % 2 == 0 else 0.78)
                a = i * math.tau / 24
                pts.append((mid + rr * math.cos(a), mid + rr * math.sin(a)))
            _poly(s, dark, pts, k)
            _circ(s, col, c, r * 0.68, k)
            _circ(s, theme.AMBER, c, r * 0.68, k, width=1.6)
            _circ(s, (40, 10, 24), c, r * 0.4, k)
            _circ(s, theme.AMBER, c, r * 0.2, k)

    img = _surf(size, size, fn)
    if kind in ("runner", "shard"):
        img = pygame.transform.rotate(img, -(idx % 16) * 360 / 16)
    if flash:
        img = img.copy()
        img.fill((140, 140, 140, 0), special_flags=pygame.BLEND_RGB_ADD)
    out = (img, img.get_rect())
    _cache[key] = out
    return out


def draw_enemy(surf, e, t: float):
    idx = 0
    if e.kind in ("runner", "shard"):
        idx = int(round(math.atan2(e.dy, e.dx) / math.tau * 16)) % 16
    img, rect = enemy_sprite(e.kind, e.flash > 0, idx)
    bob = math.sin(t * 9 + e.wob) * 1.2 if e.kind in ("swarm", "shard") else 0.0
    surf.blit(img, (e.x - rect.w / 2, e.y - rect.h / 2 + bob))


def enemy_icon(kind: str, size: int) -> pygame.Surface:
    """Upright icon for panels (not rotated)."""
    key = ("eicon", kind, size)
    hit = _cache.get(key)
    if hit:
        return hit
    img, _ = enemy_sprite(kind, False, 0)
    scale = size / max(img.get_size())
    out = pygame.transform.smoothscale(img, (max(1, int(img.get_width() * scale)), max(1, int(img.get_height() * scale))))
    _cache[key] = out
    return out


# --------------------------------------------------------------------------- range rings


def ring(radius: float, color, alpha: int = 255, fill_alpha: int = 28) -> pygame.Surface:
    r = int(radius)
    key = ("ring", r // 2, tuple(color), alpha, fill_alpha)
    hit = _cache.get(key)
    if hit:
        return hit
    size = r * 2 + 6
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    if fill_alpha:
        pygame.draw.circle(s, (*color, fill_alpha), (size // 2, size // 2), r)
    pygame.draw.aacircle(s, (*color, alpha), (size // 2, size // 2), r, 2)
    _cache[key] = s
    return s


# --------------------------------------------------------------------------- board


def bake_board(m: dict) -> pygame.Surface:
    """Static layer: PCB texture, traces, lanes, chips and ports."""
    w, h = COLS * CELL, ROWS * CELL
    rnd = random.Random(m["seed"])
    board = pygame.Surface((w, h))
    board.blit(draw.vgradient((w, h), (12, 26, 36), (9, 17, 30)), (0, 0))
    deco = pygame.Surface((w, h), pygame.SRCALPHA)
    # decorative copper traces in the free areas
    for _ in range(46):
        c, r = rnd.randrange(COLS), rnd.randrange(ROWS)
        horiz = rnd.random() < 0.5
        ln = rnd.randint(2, 6)
        pts = []
        for i in range(ln):
            cc, rr = (c + i, r) if horiz else (c, r + i)
            if (cc, rr) in m["path"] or not (0 <= cc < COLS and 0 <= rr < ROWS):
                break
            pts.append((cc * CELL + CELL // 2, rr * CELL + CELL // 2))
        if len(pts) >= 2:
            pygame.draw.lines(deco, (40, 86, 92, 70), False, pts, 2)
            for p in (pts[0], pts[-1]):
                pygame.draw.circle(deco, (60, 120, 126, 110), p, 4, 1)
    board.blit(deco, (0, 0))
    # build pads: faint squares so open tiles are obviously buildable
    pads = pygame.Surface((w, h), pygame.SRCALPHA)
    for c in range(COLS):
        for r in range(ROWS):
            if (c, r) in m["path"] or (c, r) in m["blocked"]:
                continue
            pygame.draw.rect(pads, (120, 190, 200, 20), (c * CELL + 3, r * CELL + 3, CELL - 6, CELL - 6), 1, border_radius=5)
            pads.set_at((c * CELL + CELL // 2, r * CELL + CELL // 2), (150, 220, 230, 70))
    board.blit(pads, (0, 0))
    # lanes
    lane = pygame.Surface((w, h), pygame.SRCALPHA)
    for c, r in m["path"]:
        pygame.draw.rect(lane, (44, 54, 88), (c * CELL, r * CELL, CELL, CELL))
    # edge shading to make lanes read as inset channels
    for c, r in m["path"]:
        x, y = c * CELL, r * CELL
        for dc, dr, line in ((-1, 0, (x, y, x, y + CELL)), (1, 0, (x + CELL - 1, y, x + CELL - 1, y + CELL)),
                             (0, -1, (x, y, x + CELL, y)), (0, 1, (x, y + CELL - 1, x + CELL, y + CELL - 1))):
            if (c + dc, r + dr) not in m["path"]:
                pygame.draw.line(lane, (96, 112, 168), line[:2], line[2:], 2)
    board.blit(lane, (0, 0))
    # dashed centre line and chevrons along every lane
    for pts in m["lane_px"]:
        for (ax, ay), (bx, by) in zip(pts, pts[1:], strict=False):
            ln = math.hypot(bx - ax, by - ay)
            ux, uy = (bx - ax) / ln, (by - ay) / ln
            n = int(ln // 20)
            for i in range(n):
                p = (ax + ux * (i * 20 + 10), ay + uy * (i * 20 + 10))
                if i % 2 == 0:
                    pygame.draw.line(board, (70, 84, 130), (p[0] - ux * 5, p[1] - uy * 5), (p[0] + ux * 5, p[1] + uy * 5), 2)
                else:
                    tip = (p[0] + ux * 4, p[1] + uy * 4)
                    pygame.draw.polygon(board, (110, 130, 200), [tip, (p[0] - ux * 3 - uy * 4, p[1] - uy * 3 + ux * 4),
                                                                 (p[0] - ux * 3 + uy * 4, p[1] - uy * 3 - ux * 4)])
    # chips
    for c, r, cw, ch, label in m["obstacles"]:
        rect = pygame.Rect(c * CELL + 3, r * CELL + 3, cw * CELL - 6, ch * CELL - 6)
        draw.round_rect(board, rect, (22, 26, 40), 5, 1, (74, 84, 120))
        for i in range(0, max(rect.w, rect.h), 8):
            if rect.w >= rect.h:
                pygame.draw.line(board, (150, 150, 170), (rect.x + 6 + i, rect.y - 2), (rect.x + 6 + i, rect.y + 1), 2)
                pygame.draw.line(board, (150, 150, 170), (rect.x + 6 + i, rect.bottom - 2), (rect.x + 6 + i, rect.bottom + 1), 2)
            else:
                pygame.draw.line(board, (150, 150, 170), (rect.x - 2, rect.y + 6 + i), (rect.x + 1, rect.y + 6 + i), 2)
                pygame.draw.line(board, (150, 150, 170), (rect.right - 2, rect.y + 6 + i), (rect.right + 1, rect.y + 6 + i), 2)
        pygame.draw.circle(board, (74, 84, 120), (rect.x + 6, rect.y + 6), 2)
        from ...gfx.text import draw_vtext

        draw_vtext(board, label, rect.center, 12, (88, 100, 140), anchor="center")
    return board


def bake_thumb_board(m: dict, w: int, h: int) -> pygame.Surface:
    """Tiny map preview for the map-select cards."""
    key = ("mapthumb", m["id"], w, h)
    hit = _cache.get(key)
    if hit:
        return hit
    s = pygame.Surface((w, h))
    s.blit(draw.vgradient((w, h), (12, 26, 36), (9, 17, 30)), (0, 0))
    k = w / (COLS * CELL)
    for c, r in m["path"]:
        pygame.draw.rect(s, (70, 86, 140), (c * CELL * k, r * CELL * k, CELL * k + 1, CELL * k + 1))
    for c, r, cw, ch, _ in m["obstacles"]:
        pygame.draw.rect(s, (34, 40, 62), (c * CELL * k, r * CELL * k, cw * CELL * k, ch * CELL * k), border_radius=2)
    for pts in m["lane_px"]:
        pygame.draw.lines(s, theme.AMBER, False, [(x * k, y * k) for x, y in pts], max(1, int(2 * k * 4) // 4))
    _cache[key] = s
    return s

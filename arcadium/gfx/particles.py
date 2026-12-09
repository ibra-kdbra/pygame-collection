"""Pooled particle system.

Particles are plain lists (fast attribute access in CPython) and are drawn by
blitting cached anti-aliased discs, optionally with an additive glow. The
global density setting scales how many particles each burst spawns.
"""

from __future__ import annotations

import math
import random

import pygame

from . import draw

# effects draw from their own generator so they never shift a game's (possibly seeded) randomness
_RNG = random.Random()

# particle layout: [x, y, vx, vy, life, max_life, size, end_size, color, gravity, drag, kind, glow, spin, angle]
X, Y, VX, VY, LIFE, MAX, SIZE, END, COLOR, GRAV, DRAG, KIND, GLOW, SPIN, ANG = range(15)


# Glows are quantised (radius in 4 px steps, 8 brightness levels) so a busy scene
# reuses a few dozen cached surfaces instead of minting a new one per particle per frame.
_GLOW_LEVELS = 8


def _glow(radius: float, color, t: float) -> pygame.Surface:
    r = max(4, (int(radius) + 3) // 4 * 4)
    level = max(1, min(_GLOW_LEVELS, round(t * _GLOW_LEVELS)))
    rgb = (int(color[0]), int(color[1]), int(color[2]))
    key = ("pglow", r, rgb, level)

    def make():
        out = draw.glow_surface(r, rgb, 0.34).copy()
        k = 255 * level // _GLOW_LEVELS
        out.fill((k, k, k), special_flags=pygame.BLEND_MULT)
        return out

    return draw.cached(key, make)


class Particles:
    def __init__(self, density: float = 1.0, limit: int = 1800):
        self.items: list[list] = []
        self.density = density
        self.limit = limit

    def emit(self, x, y, count=12, color=(255, 255, 255), speed=(60, 220), angle=(0, 360), life=(0.35, 0.8),
             size=(2.0, 5.0), end_size=0.0, gravity=0.0, drag=2.0, kind="dot", glow=False, spread=0.0,
             colors=None, spin=(0, 0)):
        """Spawn particles. ``angle`` is in degrees, 0 = right, 90 = down."""
        n = max(1, int(round(count * self.density))) if count else 0
        room = self.limit - len(self.items)
        n = min(n, room)
        rnd = _RNG.uniform
        for _ in range(n):
            a = math.radians(rnd(angle[0], angle[1]))
            sp = rnd(speed[0], speed[1])
            lf = rnd(life[0], life[1])
            sz = rnd(size[0], size[1])
            c = _RNG.choice(colors) if colors else color
            px = x + (rnd(-spread, spread) if spread else 0)
            py = y + (rnd(-spread, spread) if spread else 0)
            self.items.append([px, py, math.cos(a) * sp, math.sin(a) * sp, lf, lf, sz, end_size * sz if end_size else 0.0,
                               c, gravity, drag, kind, glow, rnd(spin[0], spin[1]), rnd(0, 360)])

    def burst(self, x, y, color, count=24, power=1.0, glow=True, colors=None):
        """A good-looking default explosion."""
        self.emit(x, y, count, color, speed=(80 * power, 300 * power), life=(0.3, 0.7), size=(1.5, 4),
                  drag=3.2, glow=glow, colors=colors)
        self.emit(x, y, max(2, count // 6), color, speed=(20, 80 * power), life=(0.35, 0.8), size=(4, 7),
                  drag=4.0, glow=False, colors=colors)

    def sparks(self, x, y, color, count=14, direction=270.0, spread=60.0, power=1.0):
        self.emit(x, y, count, color, speed=(150 * power, 420 * power),
                  angle=(direction - spread, direction + spread), life=(0.15, 0.4), size=(1.5, 3), kind="spark",
                  drag=4.0, glow=True)

    def trail(self, x, y, color, size=4.0, life=0.35):
        self.emit(x, y, 1, color, speed=(0, 15), life=(life * 0.8, life), size=(size * 0.8, size), drag=0)

    def update(self, dt: float) -> None:
        if not self.items:
            return
        alive = []
        for p in self.items:
            p[LIFE] -= dt
            if p[LIFE] <= 0:
                continue
            if p[DRAG]:
                k = math.exp(-p[DRAG] * dt)
                p[VX] *= k
                p[VY] *= k
            p[VY] += p[GRAV] * dt
            p[X] += p[VX] * dt
            p[Y] += p[VY] * dt
            if p[SPIN]:
                p[ANG] += p[SPIN] * dt
            alive.append(p)
        self.items = alive

    def draw(self, surf: pygame.Surface, offset=(0, 0)) -> None:
        if not self.items:
            return
        ox, oy = offset
        blits = []
        add = []
        for p in self.items:
            t = p[LIFE] / p[MAX]
            size = p[END] + (p[SIZE] - p[END]) * t
            if size < 0.6:
                continue
            x, y = p[X] + ox, p[Y] + oy
            kind = p[KIND]
            c = p[COLOR]
            if kind == "spark":
                vx, vy = p[VX], p[VY]
                ln = math.hypot(vx, vy) or 1
                k = min(1.0, ln / 300) * 14 * t + 2
                col = (int(c[0] * t + 40 * (1 - t)), int(c[1] * t + 40 * (1 - t)), int(c[2] * t + 40 * (1 - t)))
                pygame.draw.line(surf, col, (x, y), (x - vx / ln * k, y - vy / ln * k), max(1, int(size)))
            elif kind == "square":
                s = max(1, int(size * 2))
                rect = pygame.Rect(0, 0, s, s)
                rect.center = (int(x), int(y))
                fade = (int(c[0] * (0.4 + 0.6 * t)), int(c[1] * (0.4 + 0.6 * t)), int(c[2] * (0.4 + 0.6 * t)))
                if p[SPIN]:
                    pts = draw.regular_polygon((x, y), size * 1.3, 4, math.radians(p[ANG]))
                    pygame.draw.polygon(surf, fade, pts)
                else:
                    surf.fill(fade, rect)
            elif kind == "ring":
                r = (p[SIZE] * (1 - t) + p[END] * t) if p[END] else p[SIZE] * (1.6 - t)
                pygame.draw.circle(surf, c, (x, y), max(1, r), max(1, int(3 * t)))
            else:
                disc = draw.circle_surface(size, c)
                blits.append((disc, (x - disc.get_width() / 2, y - disc.get_height() / 2)))
            if p[GLOW]:
                g = _glow(size * 3 + 3, c, t)
                add.append((g, (x - g.get_width() / 2, y - g.get_height() / 2)))
        if blits:
            surf.fblits(blits)
        for g, pos in add:
            surf.blit(g, pos, special_flags=pygame.BLEND_ADD)

    def clear(self) -> None:
        self.items.clear()

    def __len__(self) -> int:
        return len(self.items)


class FloatingText:
    """Score pop-ups ("+10", "PERFECT!") that rise and fade."""

    def __init__(self):
        self.items: list[list] = []

    def add(self, x, y, txt, color=(255, 255, 255), size=22, life=0.9, rise=60):
        self.items.append([x, y, str(txt), color, size, life, life, rise])

    def update(self, dt):
        for it in self.items:
            it[5] -= dt
            it[1] -= it[7] * dt
        self.items = [it for it in self.items if it[5] > 0]

    def draw(self, surf, offset=(0, 0)):
        from .text import vtext

        for x, y, txt, color, size, life, max_life, _ in self.items:
            t = life / max_life
            img = vtext(txt, size, color, 1.0)
            pop = 1.0 + 0.3 * max(0.0, (t - 0.82) / 0.18)
            if pop > 1.01:
                img = pygame.transform.smoothscale_by(img, pop)
            alpha = int(255 * min(1.0, t * 2.5))
            if alpha < 255:
                img = img.copy()
                img.set_alpha(alpha)
            surf.blit(img, img.get_rect(center=(x + offset[0], y + offset[1])))

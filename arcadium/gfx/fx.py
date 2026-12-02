"""Screen effects: trauma-based shake, flashes, and animated backdrops."""

from __future__ import annotations

import math
import random

import pygame

from ..config import HEIGHT, WIDTH
from . import draw, theme


class Shake:
    """Trauma-based screen shake (offset grows with trauma squared)."""

    def __init__(self, strength: float = 1.0, max_offset: float = 18.0):
        self.trauma = 0.0
        self.strength = strength
        self.max_offset = max_offset
        self.time = random.random() * 100
        self.offset = (0, 0)

    def add(self, amount: float) -> None:
        self.trauma = min(1.0, self.trauma + amount)

    def update(self, dt: float) -> None:
        self.time += dt
        self.trauma = max(0.0, self.trauma - dt * 1.6)
        k = self.trauma * self.trauma * self.max_offset * self.strength
        if k < 0.05:
            self.offset = (0, 0)
            return
        t = self.time * 38
        self.offset = (
            int(k * (math.sin(t * 1.13) * 0.6 + math.sin(t * 2.71 + 1.3) * 0.4)),
            int(k * (math.sin(t * 1.37 + 4.1) * 0.6 + math.sin(t * 3.11 + 2.2) * 0.4)),
        )


class Flash:
    """Full-screen colour flash that fades out (hits, level ups)."""

    def __init__(self):
        self.alpha = 0.0
        self.color = (255, 255, 255)
        self.decay = 4.0

    def trigger(self, color=(255, 255, 255), strength: float = 0.6, decay: float = 4.0) -> None:
        self.color = color
        self.alpha = max(self.alpha, strength * 255)
        self.decay = decay

    def update(self, dt: float) -> None:
        self.alpha = max(0.0, self.alpha - self.alpha * self.decay * dt - 30 * dt)

    def draw(self, surf: pygame.Surface) -> None:
        if self.alpha >= 2:
            s = draw.cached(("flash", surf.get_size(), self.color), lambda: _solid(surf.get_size(), self.color))
            s.set_alpha(int(self.alpha))
            surf.blit(s, (0, 0))


def _solid(size, color):
    s = pygame.Surface(size)
    s.fill(color)
    return s


class Backdrop:
    """Animated background used by menus and many games.

    A cached vertical gradient, slowly drifting additive glow blobs, an optional
    dotted grid and a vignette. Cost: a handful of blits per frame.
    """

    def __init__(self, colors=(theme.CYAN, theme.VIOLET, theme.PINK), top=theme.BG_2, bottom=theme.BG,
                 grid: bool = True, blob_strength: float = 0.22, size=(WIDTH, HEIGHT), seed: int = 3):
        self.size = size
        self.top = top
        self.bottom = bottom
        self.grid = grid
        self.colors = list(colors)
        rnd = random.Random(seed)
        self.blobs = [
            (rnd.uniform(0.1, 0.9), rnd.uniform(0.1, 0.9), rnd.uniform(0.05, 0.12), rnd.uniform(0, 6.28),
             rnd.choice((200, 260, 320)), self.colors[i % len(self.colors)])
            for i in range(max(3, len(self.colors)))
        ]
        self.strength = blob_strength
        self.time = 0.0
        self._grid_surf = None
        self._frame = None
        self._frame_tick = None

    def update(self, dt: float) -> None:
        self.time += dt

    def _base(self):
        """Gradient + dot grid baked into one opaque surface (drawn once)."""
        if self._grid_surf is None:
            w, h = self.size
            base = draw.vgradient((w, h), self.top, self.bottom).copy()
            if self.grid:
                dots = pygame.Surface((w, h), pygame.SRCALPHA)
                step = 40
                for y in range(step // 2, h, step):
                    for x in range(step // 2, w, step):
                        pygame.draw.circle(dots, (255, 255, 255, 16), (x, y), 1.2)
                base.blit(dots, (0, 0))
            self._grid_surf = base
        return self._grid_surf

    def draw(self, surf: pygame.Surface, motion: bool = True) -> None:
        # The glows drift slowly, so the composite is refreshed at 20 Hz and
        # reused in between: one opaque blit per frame instead of six layers.
        w, h = self.size
        tick = int(self.time * 20) if motion else -1
        if self._frame is None or tick != self._frame_tick:
            if self._frame is None:
                self._frame = pygame.Surface((w, h))
            frame = self._frame
            frame.blit(self._base(), (0, 0))
            t = self.time if motion else 0.0
            for bx, by, speed, phase, radius, color in self.blobs:
                x = w * (bx + 0.12 * math.sin(t * speed * 2 + phase))
                y = h * (by + 0.12 * math.cos(t * speed * 1.6 + phase * 1.3))
                draw.glow(frame, (x, y), radius, color, self.strength)
            frame.blit(draw.vignette((w, h), 150), (0, 0))
            self._frame_tick = tick
        surf.blit(self._frame, (0, 0))


class Starfield:
    """Parallax starfield for space-themed scenes."""

    def __init__(self, count=140, size=(WIDTH, HEIGHT), seed=1, direction=(0, 1)):
        rnd = random.Random(seed)
        self.size = size
        self.dir = direction
        self.stars = [[rnd.uniform(0, size[0]), rnd.uniform(0, size[1]), rnd.uniform(0.2, 1.0)] for _ in range(count)]

    def update(self, dt, speed=60.0):
        w, h = self.size
        dx, dy = self.dir
        for s in self.stars:
            s[0] = (s[0] + dx * speed * s[2] * dt) % w
            s[1] = (s[1] + dy * speed * s[2] * dt) % h

    def draw(self, surf, offset=(0, 0)):
        ox, oy = offset
        for x, y, z in self.stars:
            c = int(90 + 165 * z)
            r = 0.6 + z * 1.4
            if r < 1.2:
                surf.set_at((int(x + ox), int(y + oy)), (c, c, min(255, c + 20)))
            else:
                pygame.draw.circle(surf, (c, c, min(255, c + 20)), (x + ox, y + oy), r)

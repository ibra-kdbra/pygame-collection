"""Screen effects: trauma-based shake, flashes, and animated backdrops."""

from __future__ import annotations

import math
import random

import pygame

from ..config import HEIGHT, WIDTH
from . import draw, theme


# Set by the app while the GPU stage draws the vignette, so backgrounds skip their own.
GPU = {"vignette": False}


class Shake:
    """Trauma-based screen shake (offset grows with trauma squared)."""

    def __init__(self, strength: float = 1.0, max_offset: float = 12.0):
        self.trauma = 0.0
        self.strength = strength
        self.max_offset = max_offset
        self.time = random.Random().random() * 100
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
        # full-screen flashes are kept soft: they read as a hit without washing the frame out
        self.alpha = max(self.alpha, strength * 255 * 0.55)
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
                 grid: bool = True, blob_strength: float = 0.13, size=(WIDTH, HEIGHT), seed: int = 3):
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
                        pygame.draw.circle(dots, (255, 255, 255, 9), (x, y), 1.1)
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
            if not GPU["vignette"]:
                frame.blit(draw.vignette((w, h), 130), (0, 0))
            self._frame_tick = tick
        surf.blit(self._frame, (0, 0))


class Ambient:
    """Quiet menu background: a graphite gradient lit softly by one colour.

    The light eases towards a new colour when :meth:`set_color` is called (the
    launcher passes the selected game's colour). The frame is composed at a
    quarter of the screen size and scaled up, and only rebuilt while the colour
    is changing, so a settled background costs one blit.
    """

    def __init__(self, color=theme.ACCENT, center=(0.8, 0.08), radius: float = 0.62, strength: float = 0.16,
                 size=(WIDTH, HEIGHT), top=(21, 21, 26), bottom=theme.BG):
        self.size = size
        self.center = center
        self.radius = radius
        self.strength = strength
        self.top = top
        self.bottom = bottom
        self.color = [float(c) for c in color[:3]]
        self.target = tuple(color[:3])
        self._frame = None
        self._key = None

    def set_color(self, color) -> None:
        self.target = tuple(color[:3])

    def update(self, dt: float) -> None:
        k = 1 - math.exp(-5.0 * dt)
        self.color = [c + (t - c) * k for c, t in zip(self.color, self.target, strict=True)]

    def _build(self, color) -> pygame.Surface:
        w, h = self.size
        sw, sh = max(1, w // 4), max(1, h // 4)
        small = draw.vgradient((sw, sh), self.top, self.bottom).copy()
        r = int(self.radius * sw)
        light = draw.glow_surface(r, (255, 255, 255), self.strength).copy()
        light.fill(color, special_flags=pygame.BLEND_MULT)
        small.blit(light, (self.center[0] * sw - r, self.center[1] * sh - r), special_flags=pygame.BLEND_ADD)
        frame = pygame.transform.smoothscale(small, (w, h))
        if not GPU["vignette"]:
            frame.blit(draw.vignette((w, h), 120), (0, 0))
        return frame

    def draw(self, surf: pygame.Surface, motion: bool = True) -> None:
        if not motion:
            self.color = [float(c) for c in self.target]
        key = (*(int(c) // 3 for c in self.color), GPU["vignette"])
        if self._frame is None or key != self._key:
            self._frame = self._build(tuple(min(255, k * 3) for k in key))
            self._key = key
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

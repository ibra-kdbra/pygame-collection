"""Cached, anti-aliased drawing primitives.

Expensive shapes (rounded rectangles with smooth edges, soft shadows, glows,
gradients) are rendered once, supersampled for anti-aliasing, and cached by
their parameters. Drawing them each frame is then a single blit.
"""

from __future__ import annotations

import math
from collections import OrderedDict

import pygame

from . import theme

_CACHE: OrderedDict = OrderedDict()
_CACHE_LIMIT = 900


def cached(key, factory):
    surf = _CACHE.get(key)
    if surf is None:
        surf = factory()
        _CACHE[key] = surf
        if len(_CACHE) > _CACHE_LIMIT:
            _CACHE.popitem(last=False)
    else:
        _CACHE.move_to_end(key)
    return surf


def clear_cache() -> None:
    _CACHE.clear()


def _rgba(color, alpha=None):
    if len(color) == 4:
        return tuple(color) if alpha is None else (*color[:3], alpha)
    return (*color, 255 if alpha is None else alpha)


# --------------------------------------------------------------------------- rounded rects


def round_rect_surface(size, radius, color, border=0, border_color=None, ss=3) -> pygame.Surface:
    """Anti-aliased rounded rectangle (optionally with a border) as a surface."""
    w, h = int(size[0]), int(size[1])
    key = ("rr", w, h, radius, _rgba(color), border, _rgba(border_color) if border_color else None)

    def make():
        k = ss if w * h <= 120_000 else min(ss, 2)  # big panels: 2x is visually identical and far cheaper
        big = pygame.Surface((w * k, h * k), pygame.SRCALPHA)
        r = int(radius * k)
        if border and border_color:
            pygame.draw.rect(big, _rgba(border_color), big.get_rect(), border_radius=r)
            inner = big.get_rect().inflate(-border * 2 * k, -border * 2 * k)
            pygame.draw.rect(big, _rgba(color), inner, border_radius=max(0, r - border * k))
        else:
            pygame.draw.rect(big, _rgba(color), big.get_rect(), border_radius=r)
        out = pygame.transform.smoothscale(big, (w, h))
        # Downscaling loses a little precision (alpha 253, colours ~1% dark), so repaint the
        # interior exactly and keep only the anti-aliased rim from the supersampled version.
        inset = border + 1 if border and border_color else 1
        inner = pygame.Rect(0, 0, w, h).inflate(-2 * inset, -2 * inset)
        if inner.w > 0 and inner.h > 0:
            pygame.draw.rect(out, _rgba(color), inner, border_radius=max(0, int(radius) - inset))
        return out

    if w <= 0 or h <= 0:
        return pygame.Surface((1, 1), pygame.SRCALPHA)
    return cached(key, make)


def round_rect(surf, rect, color, radius=theme.RADIUS_M, border=0, border_color=None, alpha=None):
    rect = pygame.Rect(rect)
    if rect.w <= 0 or rect.h <= 0:
        return
    s = round_rect_surface(rect.size, radius, color, border, border_color)
    if alpha is not None and alpha < 255:
        s = s.copy()
        s.set_alpha(int(alpha))
    surf.blit(s, rect.topleft)


def outline_rect(surf, rect, color, radius=theme.RADIUS_M, width=2):
    """Rounded outline only (transparent inside)."""
    rect = pygame.Rect(rect)
    key = ("ol", rect.w, rect.h, radius, _rgba(color), width)

    def make():
        ss = 3
        big = pygame.Surface((rect.w * ss, rect.h * ss), pygame.SRCALPHA)
        pygame.draw.rect(big, _rgba(color), big.get_rect(), width=width * ss, border_radius=radius * ss)
        return pygame.transform.smoothscale(big, rect.size)

    if rect.w > 0 and rect.h > 0:
        surf.blit(cached(key, make), rect.topleft)


# --------------------------------------------------------------------------- shadows & glows


def shadow_surface(size, radius, blur=14, alpha=110, color=(0, 0, 0)) -> pygame.Surface:
    w, h = int(size[0]), int(size[1])
    key = ("sh", w, h, radius, blur, alpha, color)

    def make():
        pad = blur * 2
        full = (w + pad * 2, h + pad * 2)
        # Blurring at full size costs tens of ms for big panels. A soft shadow
        # has no fine detail, so blur a quarter-size copy and scale it back up.
        k = 4 if blur >= 8 and min(full) >= 64 else 1
        small = pygame.Surface((max(1, full[0] // k), max(1, full[1] // k)), pygame.SRCALPHA)
        pygame.draw.rect(small, (*color, alpha), (pad / k, pad / k, w / k, h / k), border_radius=max(0, radius // k))
        small = soft_blur(small, max(1, blur // (2 * k)))
        return small if k == 1 else pygame.transform.smoothscale(small, full)

    return cached(key, make)


def shadow(surf, rect, radius=theme.RADIUS_M, blur=14, offset=(0, 8), alpha=110, color=(0, 0, 0)):
    rect = pygame.Rect(rect)
    s = shadow_surface(rect.size, radius, blur, alpha, color)
    pad = blur * 2
    surf.blit(s, (rect.x - pad + offset[0], rect.y - pad + offset[1]))


def glow_surface(radius: int, color, strength: float = 1.0, falloff: float = 2.2) -> pygame.Surface:
    """Radial glow meant to be drawn with additive blending."""
    radius = max(2, int(radius))
    # 5% brightness steps: animated glows then reuse a handful of cached surfaces.
    strength = round(strength * 20) / 20
    key = ("gl", radius, tuple(color[:3]), strength, falloff)

    def make():
        size = radius * 2
        s = pygame.Surface((size, size))
        s.fill((0, 0, 0))
        steps = min(radius, 48)
        for i in range(steps, 0, -1):
            t = i / steps
            k = (1 - t) ** falloff * strength
            c = tuple(min(255, int(ch * k)) for ch in color[:3])
            pygame.draw.circle(s, c, (radius, radius), max(1, int(radius * t)))
        return pygame.transform.smoothscale(pygame.transform.smoothscale(s, (size // 2 or 1, size // 2 or 1)), (size, size))

    return cached(key, make)


GLOW_SCALE = 0.7   # one knob for how much additive light the whole app uses


def glow(surf, pos, radius, color, strength=1.0):
    g = glow_surface(radius, color, strength * GLOW_SCALE)
    surf.blit(g, (pos[0] - g.get_width() // 2, pos[1] - g.get_height() // 2), special_flags=pygame.BLEND_ADD)


# --------------------------------------------------------------------------- gradients


def vgradient(size, top, bottom) -> pygame.Surface:
    w, h = int(size[0]), int(size[1])
    key = ("vg", w, h, tuple(top), tuple(bottom))

    def make():
        strip = pygame.Surface((1, h), pygame.SRCALPHA if len(top) == 4 else 0)
        for y in range(h):
            t = y / max(1, h - 1)
            strip.set_at((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(len(top))))
        return pygame.transform.scale(strip, (w, h))

    return cached(key, make)


def hgradient(size, left, right) -> pygame.Surface:
    w, h = int(size[0]), int(size[1])
    key = ("hg", w, h, tuple(left), tuple(right))

    def make():
        strip = pygame.Surface((w, 1), pygame.SRCALPHA if len(left) == 4 else 0)
        for x in range(w):
            t = x / max(1, w - 1)
            strip.set_at((x, 0), tuple(int(left[i] + (right[i] - left[i]) * t) for i in range(len(left))))
        return pygame.transform.scale(strip, (w, h))

    return cached(key, make)


def radial_gradient(radius: int, inner, outer) -> pygame.Surface:
    key = ("rg", radius, tuple(inner), tuple(outer))

    def make():
        size = radius * 2
        alpha = len(inner) == 4
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        steps = min(radius, 64)
        for i in range(steps, 0, -1):
            t = i / steps
            c = tuple(int(outer[j] + (inner[j] - outer[j]) * (1 - t)) for j in range(len(inner)))
            if not alpha:
                c = (*c, 255)
            pygame.draw.circle(s, c, (radius, radius), max(1, int(radius * t)))
        return s

    return cached(key, make)


def gradient_round_rect(size, radius, top, bottom) -> pygame.Surface:
    w, h = int(size[0]), int(size[1])
    key = ("grr", w, h, radius, tuple(top), tuple(bottom))

    def make():
        out = pygame.Surface((w, h), pygame.SRCALPHA)
        out.blit(vgradient((w, h), top, bottom), (0, 0))
        mask = round_rect_surface((w, h), radius, (255, 255, 255, 255))
        out.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        return out

    return cached(key, make)


# --------------------------------------------------------------------------- primitives


def circle(surf, color, center, radius, width=0):
    """Anti-aliased circle (filled when width == 0)."""
    if radius < 1:
        return
    if len(color) == 4 and color[3] < 255:
        r = int(radius) + 2
        tmp = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        pygame.draw.aacircle(tmp, color, (r, r), radius, width)
        surf.blit(tmp, (center[0] - r, center[1] - r))
        return
    pygame.draw.aacircle(surf, color, center, radius, width)


def circle_surface(radius: float, color) -> pygame.Surface:
    """Cached anti-aliased disc (use for many identical blits, e.g. particles)."""
    r = max(1, round(radius * 2) / 2)
    key = ("cs", r, _rgba(color))

    def make():
        size = int(math.ceil(r * 2)) + 2
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.aacircle(s, _rgba(color), (size / 2, size / 2), r)
        return s

    return cached(key, make)


def line(surf, color, a, b, width=2):
    """Thick anti-aliased line with round caps."""
    if width <= 1:
        pygame.draw.aaline(surf, color, a, b)
        return
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    hw = width / 2
    if length < 1e-6:
        pygame.draw.aacircle(surf, color, a, hw)
        return
    nx, ny = -dy / length * hw, dx / length * hw
    pts = [(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)]
    pygame.draw.polygon(surf, color, pts)
    pygame.draw.aalines(surf, color, True, pts)
    pygame.draw.aacircle(surf, color, a, hw)
    pygame.draw.aacircle(surf, color, b, hw)


def polyline(surf, color, points, width=2, closed=False):
    pts = list(points)
    if closed:
        pts.append(pts[0])
    for i in range(len(pts) - 1):
        line(surf, color, pts[i], pts[i + 1], width)


def polygon(surf, color, points, border=0, border_color=None):
    """Filled polygon with anti-aliased edges."""
    pygame.draw.polygon(surf, color, points)
    pygame.draw.aalines(surf, border_color or color, True, points)
    if border and border_color:
        polyline(surf, border_color, points, border, closed=True)


def regular_polygon(center, radius, sides, rotation=0.0):
    cx, cy = center
    return [
        (cx + math.cos(rotation + i * math.tau / sides) * radius, cy + math.sin(rotation + i * math.tau / sides) * radius)
        for i in range(sides)
    ]


def star_points(center, outer, inner, points=5, rotation=-math.pi / 2):
    cx, cy = center
    out = []
    for i in range(points * 2):
        r = outer if i % 2 == 0 else inner
        a = rotation + i * math.pi / points
        out.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    return out


def arc(surf, color, center, radius, start, end, width=3, segments=None):
    """Thick anti-aliased arc between angles (radians, clockwise on screen)."""
    if segments is None:
        segments = max(6, int(abs(end - start) * radius / 6))
    pts = [
        (center[0] + math.cos(start + (end - start) * i / segments) * radius,
         center[1] + math.sin(start + (end - start) * i / segments) * radius)
        for i in range(segments + 1)
    ]
    polyline(surf, color, pts, width)


def dim(surf, alpha=150, color=(8, 8, 10)):
    overlay = cached(("dim", surf.get_size(), alpha, color), lambda: _dim_surface(surf.get_size(), alpha, color))
    surf.blit(overlay, (0, 0))


def _dim_surface(size, alpha, color):
    s = pygame.Surface(size, pygame.SRCALPHA)
    s.fill((*color, alpha))
    return s


def soft_blur(surf: pygame.Surface, radius: int) -> pygame.Surface:
    """Two box-blur passes: close to a gaussian and several times faster in pygame-ce."""
    r = max(1, round(radius * 0.7))
    return pygame.transform.box_blur(pygame.transform.box_blur(surf, r), r)


def blurred(surf: pygame.Surface, radius: int = 12, scale: float = 0.25) -> pygame.Surface:
    """Fast blur of a full frame: downscale, gaussian blur, upscale."""
    w, h = surf.get_size()
    small = pygame.transform.smoothscale(surf, (max(1, int(w * scale)), max(1, int(h * scale))))
    small = soft_blur(small, max(1, int(radius * scale)))
    return pygame.transform.smoothscale(small, (w, h))


def checker(size, cell, c1, c2) -> pygame.Surface:
    key = ("chk", tuple(size), cell, tuple(c1), tuple(c2))

    def make():
        s = pygame.Surface(size)
        s.fill(c1)
        for y in range(0, size[1], cell):
            for x in range((y // cell) % 2 * cell, size[0], cell * 2):
                s.fill(c2, (x, y, cell, cell))
        return s

    return cached(key, make)


def vignette(size, strength=170) -> pygame.Surface:
    key = ("vig", tuple(size), strength)

    def make():
        w, h = size
        small = pygame.Surface((64, 36), pygame.SRCALPHA)
        for y in range(36):
            for x in range(64):
                dx = (x - 31.5) / 32
                dy = (y - 17.5) / 18
                d = min(1.0, math.hypot(dx, dy) / 1.25)
                small.set_at((x, y), (0, 0, 0, int(strength * d**2.4)))
        return pygame.transform.smoothscale(small, (w, h))

    return cached(key, make)

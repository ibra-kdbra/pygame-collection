"""Hand-painted (procedural) lantern used for the HUD icon and the held lantern."""

from __future__ import annotations

import pygame

from ...gfx import draw

SS = 3


def lantern(w: int, h: int, lit: bool = True) -> pygame.Surface:
    """A small iron lantern with a glowing glass body, drawn supersampled."""

    def make():
        s = pygame.Surface((w * SS, h * SS), pygame.SRCALPHA)

        def X(v):
            return int(v * w * SS)

        def Y(v):
            return int(v * h * SS)

        iron, iron_hi = (46, 48, 62), (96, 100, 124)
        # carrying ring
        pygame.draw.ellipse(s, iron_hi, (X(0.32), Y(0.0), X(0.36), Y(0.2)), max(2, SS))
        # cap
        pygame.draw.polygon(s, iron, [(X(0.18), Y(0.26)), (X(0.82), Y(0.26)), (X(0.7), Y(0.14)), (X(0.3), Y(0.14))])
        pygame.draw.line(s, iron_hi, (X(0.3), Y(0.14)), (X(0.7), Y(0.14)), max(1, SS - 1))
        # glass body
        body = pygame.Rect(X(0.2), Y(0.26), X(0.6), Y(0.52))
        glass = pygame.Surface(body.size, pygame.SRCALPHA)
        for i in range(body.h):
            t = i / body.h
            if lit:
                c = (255, int(236 - 70 * t), int(170 - 90 * t))
            else:
                c = (70, 76, 98)
            pygame.draw.line(glass, c, (0, i), (body.w, i))
        s.blit(glass, body)
        # flame
        if lit:
            fx, fy = X(0.5), Y(0.6)
            pygame.draw.polygon(s, (255, 150, 40), [(fx, fy - Y(0.2)), (fx + X(0.12), fy), (fx, fy + Y(0.08)),
                                                    (fx - X(0.12), fy)])
            pygame.draw.polygon(s, (255, 252, 214), [(fx, fy - Y(0.12)), (fx + X(0.06), fy), (fx, fy + Y(0.05)),
                                                     (fx - X(0.06), fy)])
        # frame bars
        for fxr in (0.2, 0.5, 0.8):
            pygame.draw.line(s, iron, (X(fxr), Y(0.26)), (X(fxr), Y(0.78)), max(2, SS + 1))
        pygame.draw.rect(s, iron, (X(0.16), Y(0.78), X(0.68), Y(0.1)), border_radius=SS)
        pygame.draw.polygon(s, iron, [(X(0.22), Y(0.88)), (X(0.78), Y(0.88)), (X(0.7), Y(0.98)), (X(0.3), Y(0.98))])
        return pygame.transform.smoothscale(s, (w, h))

    return draw.cached(("lm_lantern", w, h, lit), make)

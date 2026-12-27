"""Intro: the mark and the wordmark settle in, then hand over to the launcher."""

from __future__ import annotations

import math

import pygame

from ..config import CENTER, HEIGHT
from ..core.scene import Scene
from ..core.tween import clamp, out_back, out_cubic
from ..gfx import theme
from ..gfx.fx import Ambient
from ..gfx.text import draw_text, draw_vtext, measure, vtext

WORD = "Arcadium"
SIZE = 46          # cap height of the wordmark
MARK = 76


class SplashScene(Scene):
    music = "arcadium"
    role = "intro"

    def __init__(self, app):
        super().__init__(app)
        self.backdrop = Ambient(center=(0.5, 0.36), radius=0.6, strength=0.13)
        self.done = False
        self.chimed = False
        total = measure(WORD, SIZE, 1.25)
        x = CENTER[0] - total / 2
        self.letters = []
        for i, ch in enumerate(WORD):
            # place each letter where it sits in the whole word, so kerning is kept
            left = measure(WORD[:i], SIZE, 1.25) if i else 0
            self.letters.append((ch, x + left))

    def enter(self):
        self.app.audio.play("whoosh", 0.45)

    def finish(self):
        if not self.done:
            self.done = True
            self.app.pop(self)

    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        if not self.chimed and self.time > 0.75:
            self.chimed = True
            self.app.audio.play("bell", 0.35)
        if self.time > 0.5 and self.input.any_pressed():
            self.input.consume()
            self.finish()
        elif self.time > 3.4:
            self.finish()

    def draw(self, surf):
        from .home import logo_mark

        self.backdrop.draw(surf, not self.app.settings["reduced_motion"])
        cy = CENTER[1] - 34
        # the mark
        k = clamp((self.time - 0.05) / 0.5)
        if k > 0:
            size = max(8, int(MARK * (0.82 + 0.18 * out_back(k))))
            img = pygame.transform.smoothscale(logo_mark(MARK), (size, size)) if size != MARK else logo_mark(MARK)
            img.set_alpha(int(255 * out_cubic(k)))
            surf.blit(img, img.get_rect(center=(CENTER[0], cy - 70)))
        # the wordmark, letter by letter
        base_y = cy + 22
        for i, (ch, x) in enumerate(self.letters):
            t = clamp((self.time - 0.3 - i * 0.045) / 0.45)
            if t <= 0:
                continue
            img = vtext(ch, SIZE, theme.TEXT, 1.25)
            img.set_alpha(int(255 * out_cubic(t)))
            rise = (1 - out_cubic(t)) * 16
            surf.blit(img, (round(x), round(base_y - img.get_height() / 2 + rise)))
        sub = clamp((self.time - 0.95) / 0.5)
        if sub > 0:
            draw_text(surf, "Original games, one collection", (CENTER[0], cy + 84), 17, theme.TEXT_DIM,
                      anchor="center", alpha=int(255 * sub))
        prompt = clamp((self.time - 1.6) / 0.4)
        if prompt > 0:
            a = 0.55 + 0.45 * math.sin(self.time * 3)
            draw_vtext(surf, "PRESS ANY KEY", (CENTER[0], HEIGHT - 84), 10, theme.TEXT_FAINT, anchor="center",
                       weight=1.05, alpha=int(255 * prompt * a))

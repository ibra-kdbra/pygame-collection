"""Animated intro: the logo assembles letter by letter, then hands over to the launcher."""

from __future__ import annotations

import math

from ..config import CENTER, HEIGHT
from ..core.scene import Scene
from ..core.tween import clamp, out_back, out_cubic
from ..gfx import draw, theme
from ..gfx.fx import Backdrop
from ..gfx.particles import Particles
from ..gfx.text import draw_vtext, measure, vtext

WORD = "ARCADIUM"
SIZE = 96


class SplashScene(Scene):
    music = "menu"

    def __init__(self, app):
        super().__init__(app)
        self.backdrop = Backdrop(seed=9, blob_strength=0.26)
        self.particles = Particles(app.settings["particles"])
        self.done = False
        self.landed = set()
        # letter x positions (centered word)
        total = measure(WORD, SIZE, 1.15, 2.0)
        x = CENTER[0] - total / 2
        self.letters = []
        for ch in WORD:
            w = measure(ch, SIZE, 1.15, 2.0)
            self.letters.append((ch, x + w / 2))
            x += w + SIZE / 6 * 0.45

    def enter(self):
        self.app.audio.play("whoosh", 0.7)

    def finish(self):
        if not self.done:
            self.done = True
            self.app.pop(self)

    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        self.particles.update(dt)
        for i, (_ch, x) in enumerate(self.letters):
            t = self.time - 0.15 - i * 0.07
            if t > 0.32 and i not in self.landed:
                self.landed.add(i)
                self.particles.emit(x, CENTER[1] + 40, 8, theme.VIBRANT[i % len(theme.VIBRANT)], speed=(40, 160),
                                    angle=(200, 340), life=(0.3, 0.7), size=(1.5, 3.5), glow=True)
                if i == len(self.letters) - 1:
                    self.app.audio.play("powerup", 0.6)
        if self.time > 0.5 and self.input.any_pressed():
            self.input.consume()
            self.finish()
        elif self.time > 3.6:
            self.finish()

    def draw(self, surf):
        self.backdrop.draw(surf, not self.app.settings["reduced_motion"])
        cy = CENTER[1] - 20
        all_in = clamp((self.time - 0.15 - len(WORD) * 0.07) / 0.5)
        if all_in > 0:
            draw.glow(surf, (CENTER[0], cy), int(420 * (0.8 + 0.2 * all_in)), theme.VIOLET, 0.25 * all_in)
        for i, (ch, x) in enumerate(self.letters):
            t = clamp((self.time - 0.15 - i * 0.07) / 0.45)
            if t <= 0:
                continue
            y = cy - (1 - out_back(t)) * 120
            mix = round((0.55 + 0.45 * all_in) * 5) / 5  # quantised so glyphs come from the cache
            color = theme.mix(theme.VIBRANT[i % len(theme.VIBRANT)], theme.WHITE, mix)
            img = vtext(ch, SIZE, color, 1.15, 2.0)
            img.set_alpha(int(255 * out_cubic(t)))
            surf.blit(img, img.get_rect(center=(x, y)))
        if all_in > 0:
            line_w = int(560 * out_cubic(all_in))
            bar = draw.hgradient((560, 3), (*theme.CYAN, 0), (*theme.CYAN, 255))
            surf.blit(bar, (CENTER[0] - line_w // 2, cy + 74), (280 - line_w // 2, 0, line_w, 3))
        sub = clamp((self.time - 1.0) / 0.5)
        if sub > 0:
            draw_vtext(surf, "A COLLECTION OF ORIGINAL GAMES", (CENTER[0], cy + 112), 16, theme.TEXT_DIM,
                       anchor="center", tracking=2.4, alpha=int(255 * sub))
        prompt = clamp((self.time - 1.7) / 0.4)
        if prompt > 0:
            a = 0.5 + 0.5 * math.sin(self.time * 4)
            draw_vtext(surf, "PRESS ANY KEY", (CENTER[0], HEIGHT - 90), 14, theme.TEXT, anchor="center",
                       tracking=2.2, alpha=int(255 * prompt * (0.4 + 0.6 * a)))
        self.particles.draw(surf)

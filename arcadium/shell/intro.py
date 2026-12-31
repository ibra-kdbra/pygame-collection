"""The intro and the notifications, drawn by the engine.

The intro: the Arcadium mark grows in with a glow, the wordmark rises letter by
letter, then the launcher takes over (any key skips). Notifications are the small
pills that drop in at the top of the screen, and trophies that rise from the bottom.
"""

from __future__ import annotations

import math

from ..core.tween import clamp, out_back, out_cubic
from ..engine.host import EngineScene
from . import kit
from .kit import DIM, FAINT, TEXT

WORD = "Arcadium"


class IntroScene(EngineScene):
    music = "arcadium"
    role = "intro"

    def __init__(self, app):
        super().__init__(app)
        self.done = False
        self.chimed = False

    def enter(self):
        self.app.audio.play("whoosh", 0.45)

    def finish(self):
        if not self.done:
            self.done = True
            self.app.pop(self)

    def update(self, dt):
        super().update(dt)
        if not self.chimed and self.time > 0.75:
            self.chimed = True
            self.app.audio.play("bell", 0.35)
        if self.time > 0.5 and self.input.any_pressed():
            self.input.consume()
            self.finish()
        elif self.time > 3.4:
            self.finish()

    def draw_gpu(self, gfx):
        W, H = gfx.ui_size
        t = self.time
        frame = gfx.frame(0)
        frame.post.update(bloom=0.08, threshold=0.8, vignette=0.5, tonemap="none", radius=1.3)
        frame.begin((0.004, 0.005, 0.009))
        c = gfx.canvas
        s = gfx.ui_scale
        c.begin(frame.scene_fbo, gfx.size, linear=True, scale=s)
        calm = self.app.settings["reduced_motion"]
        drift = 0.0 if calm else t
        c.glow(W * 0.5 + math.sin(drift * 0.4) * 60, H * 0.42, 620, kit.alpha(kit.ACCENT, 0.05))
        c.glow(W * 0.3 + math.cos(drift * 0.3) * 80, H * 0.78, 700, (60, 70, 160, 16))
        c.glow(W * 0.74, H * 0.22 + math.sin(drift * 0.35) * 50, 600, (140, 60, 170, 14))
        cy = H / 2 - 50
        k = clamp((t - 0.05) / 0.5)
        if k > 0:
            size = 132 * (0.82 + 0.18 * out_back(k))
            c.glow(W / 2, cy - 110, size * 1.4, kit.alpha(kit.ACCENT, 0.22 * out_cubic(k)), intensity=1.6)
        c.end()
        frame.end(gfx.screen)
        c = gfx.begin_ui()
        if k > 0:
            size = 132 * (0.82 + 0.18 * out_back(k))
            a = out_cubic(k)
            mx, my = W / 2 - size / 2, cy - 110 - size / 2
            c.shadow(mx, my, size, size, radius=size * 0.3, blur=40, color=kit.alpha(kit.ACCENT, 0.45 * a),
                     offset=(0, 12))
            c.gradient(mx, my, size, size, kit.alpha(kit.mix(kit.ACCENT, (255, 255, 255), 0.25), a),
                       kit.alpha(kit.ACCENT, a), radius=size * 0.3)
            c.text("A", W / 2, cy - 110, size * 0.6, kit.alpha(kit.INK, a), weight="bold", align="center",
                   anchor="middle")
        size = 96.0
        total = c.measure(WORD, size, "bold")
        x = W / 2 - total / 2
        base = cy + 70
        for i, ch in enumerate(WORD):
            lt = clamp((t - 0.3 - i * 0.045) / 0.45)
            left = c.measure(WORD[:i], size, "bold") if i else 0.0
            if lt > 0:
                rise = (1 - out_cubic(lt)) * 28
                c.text(ch, x + left, base + rise, size, kit.alpha(TEXT, out_cubic(lt)), weight="bold")
        sub = clamp((t - 0.95) / 0.5)
        if sub > 0:
            c.text("Original games, one collection", W / 2, base + 62, 30, kit.alpha(DIM, sub), align="center")
        prompt = clamp((t - 1.6) / 0.4)
        if prompt > 0:
            pulse = 0.55 + 0.45 * math.sin(t * 3)
            c.text("PRESS ANY KEY", W / 2, H - 120, 20, kit.alpha(FAINT, prompt * pulse), weight="semibold",
                   align="center", tracking=0.12)
        c.end()


def draw_toasts(gfx, toasts, corner: bool = False, low: float = 40.0, row=None) -> None:
    """The app's notifications (``hub.overlays.Toast``) as engine pills. ``low``: how far over the lower edge the trophy
    notices begin. ``row``: strips that they stand in side by side instead, each (from, to, how far down), for games
    whose lower edge matters."""
    if not toasts.items:
        return
    W, H = gfx.ui_size
    c = gfx.begin_ui()
    y_top, y_low = 34.0, H - low
    strips, line = [list(s) for s in row or ()], 0
    for txt, color, icon, _left, _total, a, label in toasts.items:
        h = 86.0 if label else 62.0
        tw = max(c.measure(txt, 24), c.measure(label.upper(), 16, "semibold", tracking=0.08)) if label else c.measure(txt, 23)
        w = tw + (96 if icon else 56)
        if label and row:
            spot = next((s for s in strips if s[0] + w <= s[1]), None)
            if spot is None:                         # all are full: once more from the left, below them
                line += 1
                strips = [[s[0], s[1], s[2] + line * (h + 12)] for s in row]
                spot = strips[0]
            x, y = spot[0], spot[2] - (1 - a) * 36
            spot[0] += w + 12
        elif label:
            x = 40.0 if corner else W / 2 - w / 2
            y = y_low - h + (1 - a) * 36
            y_low -= h + 12
        else:
            x = W / 2 - w / 2
            y = y_top - (1 - a) * 36
            y_top += h + 12
        c.shadow(x, y, w, h, radius=h / 2, blur=30, color=(0, 0, 0, int(120 * a)), offset=(0, 10))
        c.rect(x, y, w, h, (30, 32, 44, int(240 * a)), radius=h / 2, border=1.2,
               border_color=(255, 255, 255, int(36 * a)))
        tx = x + 30
        if icon:
            gfx.icons.draw(c, icon, tx + 14, y + h / 2, 32 if label else 28, kit.alpha(color, a))
            tx += 44
        if label:
            c.text(label.upper(), tx, y + 30, 16, kit.alpha(color, a), weight="semibold", tracking=0.08,
                   anchor="middle")
            c.text(txt, tx, y + 58, 24, kit.alpha(TEXT, a), anchor="middle")
        else:
            c.text(txt, tx, y + h / 2, 23, kit.alpha(TEXT, a), anchor="middle")
    c.end()


def draw_fps(gfx, fps: float) -> None:
    W, H = gfx.ui_size
    c = gfx.begin_ui()
    c.text(f"{fps:4.0f} FPS", 24, H - 24, 20, (178, 228, 98), weight="semibold", shadow=(0, 2, 4, (0, 0, 0, 160)))
    c.end()

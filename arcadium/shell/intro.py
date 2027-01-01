"""The intro and the notifications, drawn by the engine.

The intro: the light in the mark comes on, the name beside it, then the launcher (any key skips it). Notifications are the small
pills that drop in at the top of the screen, and trophies that rise from the bottom.
"""

from __future__ import annotations

from ..core.tween import clamp, out_cubic
from ..engine.host import EngineScene
from . import kit
from .brand import DIM, FONT, LAMP, PANEL, TEXT, draw_mark
from .lights import strength


def draw_title(gfx, t: float, got: float, calm: bool = False) -> None:
    """The mark with its light coming on, the name, and a line that says how far the launcher is: ``got``, 0 to 1."""
    W, H = gfx.ui_size
    c = gfx.begin_ui(FONT)
    c.rect(0, 0, W, H, (8, 9, 12))
    k = 1.0 if calm else out_cubic(clamp(t / 0.5))
    on = 1.0 if calm else min(1.0, strength("flame", t - 0.25))
    wide = c.measure("Arcadium", 124, "display", -2.2)
    x, y = W / 2 - (wide + 150) / 2, H / 2 - 66
    c.glow(x + 45, y + 48, 150, (*LAMP, round(46 * on)))
    draw_mark(c, x, y, 116, kit.alpha(TEXT, k), kit.mix((60, 56, 54), LAMP, on))
    c.text("Arcadium", x + 126, y + 104, 124, kit.alpha(TEXT, k), weight="display", tracking=-2.2)
    if got < 1:
        c.rect(W / 2 - 120, H / 2 + 150, 240, 4, (255, 255, 255, 40), radius=2)
        c.rect(W / 2 - 120, H / 2 + 150, max(4.0, 240 * got), 4, LAMP, radius=2)
    c.end()


class IntroScene(EngineScene):
    music = "arcadium"
    role = "intro"

    def __init__(self, app):
        super().__init__(app)
        self.done = False
        self.chimed = False
        self.got = 0.0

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
        elif self.time > 1.6 and self.got >= 1:
            self.finish()

    def draw_gpu(self, gfx):
        home = self.app.stack[0]
        self.got = home.prepare(gfx) if hasattr(home, "prepare") else 1.0       # the pictures are made ready behind it
        draw_title(gfx, self.time, self.got, self.app.settings["reduced_motion"])


def draw_toasts(gfx, toasts, corner: bool = False, low: float = 40.0, row=None) -> None:
    """The app's notifications (``hub.overlays.Toast``) as engine pills. ``low``: how far over the lower edge the trophy
    notices begin. ``row``: strips that they stand in side by side instead, each (from, to, how far down), for games
    whose lower edge matters."""
    if not toasts.items:
        return
    W, H = gfx.ui_size
    c = gfx.begin_ui(FONT)
    y_top, y_low = 34.0, H - low
    strips, line = [list(s) for s in row or ()], 0
    for txt, _color, icon, _left, _total, a, label in toasts.items:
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
        c.rect(x, y, w, h, (*PANEL, int(246 * a)), radius=h / 2, border=1.5, border_color=(255, 255, 255, int(40 * a)))
        tx = x + 30
        if icon:
            gfx.icons.draw(c, icon, tx + 14, y + h / 2, 32 if label else 28, kit.alpha(LAMP, a))
            tx += 44
        if label:
            c.text(label.capitalize(), tx, y + 30, 18, kit.alpha(DIM, a), weight="semibold",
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

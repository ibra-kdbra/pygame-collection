"""The intro and the notifications, drawn by the engine.

The intro: the mark, the name with its bulbs lit one after the other as the toys are set out, then the launcher (any key skips
it). Notifications are the small signs that drop in at the top of the screen, and trophies that rise from the bottom.
"""

from __future__ import annotations

from ..core.tween import clamp, out_back, out_cubic
from ..engine.host import EngineScene
from . import kit
from .brand import CREAM, DIM, HEAD, SUN, TEXT, draw_mark, draw_word, word_width

GROUND = (124, 24, 66)                               # the room's wall, before it is there


def draw_title(gfx, t: float, got: float, calm: bool = False) -> None:
    """The mark and the name, and a row of bulbs that says how far the room is: ``got``, 0 to 1."""
    W, H = gfx.ui_size
    c = gfx.begin_ui()
    c.rect(0, 0, W, H, GROUND)
    k = 1.0 if calm else clamp(t / 0.4)
    size = 300 * (0.7 + 0.3 * out_back(k))
    draw_mark(c, W / 2 - size * 0.39, 500 - size, size, kit.alpha(CREAM, out_cubic(k)), kit.alpha((255, 150, 30), out_cubic(k)))
    k = 1.0 if calm else clamp((t - 0.2) / 0.4)
    if k > 0:
        draw_word(c, W / 2 - word_width(120) / 2, 700 + (1 - out_cubic(k)) * 40, 120, kit.alpha(CREAM, out_cubic(k)), (255, 122, 20), lit=0.0 if calm else t)
    n = 24
    for i in range(n):
        on = got * n > i
        x = W / 2 + (i - (n - 1) / 2) * 30
        if on:
            c.glow(x, 820, 26, (255, 190, 90, 90))
        c.circle(x, 820, 8, (255, 214, 130) if on else (84, 14, 46))
    c.text("Setting out the toys", W / 2, 884, 26, (*CREAM, 235), weight="semibold", align="center")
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
        elif self.time > 2.0 and self.got >= 1:
            self.finish()

    def draw_gpu(self, gfx):
        home = self.app.stack[0]
        self.got = home.prepare(gfx) if hasattr(home, "prepare") else 1.0       # the room is set out behind it
        draw_title(gfx, self.time, self.got, self.app.settings["reduced_motion"])


def draw_toasts(gfx, toasts, corner: bool = False, low: float = 40.0) -> None:
    """The app's notifications (``hub.overlays.Toast``) as engine pills. ``low``: how far over the lower edge the trophy
    notices begin."""
    if not toasts.items:
        return
    W, H = gfx.ui_size
    c = gfx.begin_ui()
    y_top, y_low = 34.0, H - low
    for txt, color, icon, _left, _total, a, label in toasts.items:
        h = 86.0 if label else 62.0
        tw = max(c.measure(txt, 23), c.measure(label, 16, "semibold", tracking=0.08) if label else 0.0)
        w = tw + (96 if icon else 56)
        if label:
            x = 40.0 if corner else W / 2 - w / 2
            y = y_low - h + (1 - a) * 36
            y_low -= h + 12
        else:
            x = W / 2 - w / 2
            y = y_top - (1 - a) * 36
            y_top += h + 12
        c.shadow(x, y, w, h, radius=h / 2, blur=30, color=(0, 0, 0, int(120 * a)), offset=(0, 10))
        c.rect(x, y, w, h, kit.alpha(CREAM, a), radius=h / 2, border=4, border_color=kit.alpha(SUN, a))
        tx = x + 30
        if icon:
            gfx.icons.draw(c, icon, tx + 14, y + h / 2, 32 if label else 28, kit.alpha(HEAD, a))
            tx += 44
        if label:
            c.text(label.capitalize(), tx, y + 30, 18, kit.alpha(HEAD, a), weight="semibold",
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

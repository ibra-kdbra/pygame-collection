"""Sheets: engine overlays (menus, dialogs, results) over whatever is on screen: enamel boards let down on two rods.

In the launcher the room stays alive behind the board. Over a game the picture beneath is blurred and dimmed: while the
board comes down the game keeps drawing and is blurred live; once it hangs still the blurred picture is kept and nothing
underneath is drawn any more, so an open menu costs almost nothing. Resizing the window refreshes the blurred picture.
"""

from __future__ import annotations

from ..core.tween import clamp, out_back, out_cubic
from ..engine.host import EngineScene
from . import kit
from .brand import CREAM, EMBER, HEAD, SUN

SHADE = (6, 7, 11, 95)
FRAME = 16.0                                         # how wide a board's frame is


class Sheet(EngineScene):
    overlay = True
    role = ""               # "pause", "results", "help", "confirm", "settings", "daily", "profile"
    radius = 34.0
    beside = False          # in the launcher: on the right, so the arch stays in view

    def __init__(self, app):
        super().__init__(app)
        self.blur = app.current_game is not None
        self.appear = 0.0
        self.closing = False
        self._after_close = None
        self._snap = None           # the screen copied before blurring
        self._back = None           # the blurred picture, kept once the sheet is open
        self._back_size = None
        self.form = None

    # ------------------------------------------------------------------ life cycle
    def enter(self) -> None:
        self.tweens.to(self, "appear", 1.0, 0.3, out_cubic)

    def close(self, then=None) -> None:
        if self.closing:
            return
        self.closing = True
        self._after_close = then
        self.tweens.to(self, "appear", 0.0, 0.16, out_cubic, on_done=self._finish_close)

    def _finish_close(self) -> None:
        self.app.pop(self)
        if self._after_close:
            self._after_close()

    def exit(self) -> None:
        for obj in (self._snap, self._back):
            if obj is not None:
                obj.release()
        self._snap = self._back = None

    @property
    def covers_below(self) -> bool:
        eng = self.app.engine
        return (self._back is not None and not self.closing and self.appear >= 0.999 and eng is not None
                and self._back_size == eng.window_size)

    def on_back(self) -> None:
        self.close()

    def update(self, dt: float) -> None:
        super().update(dt)
        if self.closing:
            return
        inp = self.input
        if inp.pressed("back"):
            inp.consume()
            self.on_back()
            return
        if self.form is not None:
            self.form.update(inp, dt)

    # ------------------------------------------------------------------ layout
    def panel_size(self, W: float, H: float) -> tuple[float, float]:
        return (900.0, 600.0)

    def panel_rect(self, W: float, H: float) -> tuple[float, float, float, float]:
        pw, ph = self.panel_size(W, H)
        k = clamp(self.appear)
        x = W - pw - 56 if self.beside and not self.blur and W - pw > 800 else (W - pw) / 2
        y = (H - ph) / 2
        if not self.app.settings["reduced_motion"]:
            y -= (1 - out_back(k)) * (y + ph + 40)       # let down from above, a little too far, and back
        return (x, y, pw, ph)

    # ------------------------------------------------------------------ drawing
    def draw_gpu(self, gfx) -> None:
        self._draw_backdrop(gfx)
        W, H = gfx.ui_size
        c = gfx.begin_ui()
        self.prepare(c)
        a = clamp(self.appear)
        x, y, w, h = self.panel_rect(W, H)
        self.draw_panel(c, x, y, w, h, a)
        self.draw_content(c, gfx, x, y, w, h, a)
        c.end()

    def prepare(self, c) -> None:
        """Measure text before the panel is sized (called every frame, before ``panel_size``)."""

    def draw_panel(self, c, x, y, w, h, a) -> None:
        f = FRAME
        for k in (0.18, 0.82):
            c.rect(x + w * k - 7, -40, 14, max(0.0, y - f + 44), kit.alpha(SUN, a))
            c.rect(x + w * k + 3, -40, 4, max(0.0, y - f + 44), kit.alpha(EMBER, 0.5 * a))
        c.shadow(x - f, y - f, w + f * 2, h + f * 2, radius=self.radius + f, blur=50, color=(20, 6, 20, int(130 * a)), offset=(0, 22))
        c.rect(x - f, y - f + 6, w + f * 2, h + f * 2, kit.alpha(EMBER, a), radius=self.radius + f)
        c.rect(x - f, y - f, w + f * 2, h + f * 2, kit.alpha(SUN, a), radius=self.radius + f)
        c.rect(x, y, w, h, kit.alpha(CREAM, a), radius=self.radius)

    def draw_content(self, c, gfx, x, y, w, h, a) -> None:
        if self.form is not None:
            self.form.draw(c, gfx.icons, x, y, a)

    def _draw_backdrop(self, gfx) -> None:
        ctx = gfx.ctx
        size = gfx.size
        a = clamp(self.appear)
        c = gfx.canvas
        if self.blur and not self.covers_below:
            if self._snap is None or self._snap.size != size:
                for obj in (self._snap, self._back):
                    if obj is not None:
                        obj.release()
                self._snap = ctx.texture(size, 4)
                self._back = ctx.texture(size, 4)
                for t in (self._snap, self._back):
                    t.filter = (ctx.LINEAR, ctx.LINEAR)
                    t.repeat_x = t.repeat_y = False
            ctx.copy_framebuffer(self._snap, gfx.screen)
            blurred = gfx.blur(self._snap, levels=4, offset=1.6, flip=True)
            src = ctx.framebuffer(color_attachments=[blurred])
            ctx.copy_framebuffer(self._back, src)
            src.release()
            self._back_size = tuple(size)
        gfx.screen.use()
        ctx.viewport = (0, 0, *size)
        c.begin(gfx.screen, size)
        if self.blur and self._back is not None:
            c.image(self._back, 0, 0, size[0], size[1], color=(255, 255, 255, int(255 * a)))
        c.rect(0, 0, size[0], size[1], (*SHADE[:3], round((SHADE[3] if self.blur else 100) * a)))
        c.end()


# ---------------------------------------------------------------------------- text helpers
def eyebrow(c, text: str, x: float, y: float, a: float, color=HEAD, align: str = "left") -> None:
    """A small heading above a title or section."""
    c.text(text, x, y, 22, kit.alpha(color, a), weight="bold", align=align, anchor="middle")


def paragraph(c, text: str, x: float, y: float, width: float, size: float, color, a: float, lines: int = 8,
              align: str = "left", leading: float = 1.45) -> float:
    """Wrapped text; returns the height used."""
    rows = kit.wrap(c, text, width, size, "regular", lines=lines)
    step = size * leading
    for i, row in enumerate(rows):
        if align == "center":
            c.text(row, x + width / 2, y + size + i * step, size, kit.alpha(color, a), align="center")
        else:
            c.text(row, x, y + size + i * step, size, kit.alpha(color, a))
    return len(rows) * step

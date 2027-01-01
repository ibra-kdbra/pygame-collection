"""The screens behind the launcher and over a game: words on the picture that is there, never a box in front of it.

In the launcher the picture stays alive under them. Over a game they stand on the game as it was when it stopped: while the words
come in it is still drawn and copied; once they stand the copy is kept and nothing underneath is drawn any more, so an open menu
costs almost nothing. Where the words are the game is out of focus, or its own words would show between them. A screen opened from another one stands on the same copy, and going back is always one step.
"""

from __future__ import annotations

from ..core.tween import clamp, out_cubic
from ..engine.host import EngineScene
from . import kit
from .brand import DIM, FONT, TEXT
from .lights import ease
from .widgets import Button, Form

SHADE = (5, 6, 10)
TOP = 92.0                                           # the line the launcher's own "Menu" stands on
WIDE = 1400.0                                        # narrower than this, what stood side by side stands one under the other


class Sheet(EngineScene):
    overlay = True
    role = ""               # "menu", "pause", "results", "help", "confirm", "settings", "daily", "profile"
    shade = (232, 90)       # how dark it is at the left edge and at the right one
    sharp = (0.34, 0.66)    # over a game: out of focus up to here, in focus from there; (1, 1) is out of focus everywhere
    way_back = "Back"       # the word in the corner; "" where the choices say it themselves

    def __init__(self, app):
        super().__init__(app)
        self.over_game = app.current_game is not None
        below = app.top if isinstance(app.top, Sheet) else None
        self.root = below.root if below else self    # the one that keeps the copy of the game
        self.dark = float(below is not None)         # how far the shade has come
        self.appear = self.near = 0.0
        self.closing = False
        self._after_close = None
        self._snap = None                            # the game as it stands, and the same out of focus
        self._soft = None
        self.back = Button(0, 0, 0, 60, self.way_back, self.on_back, "ghost", size=28, keys=("Esc", "B"))
        self.back.focusable = False                  # a key of its own does it
        self.back.visible = bool(self.way_back)
        self.form = Form(app, [])

    # ------------------------------------------------------------------ life cycle
    def enter(self) -> None:
        self.tweens.to(self, "appear", 1.0, 0.3, out_cubic)
        self.tweens.to(self, "dark", 1.0, 0.3, out_cubic)
        self.tweens.to(self, "near", 1.0, 0.3, out_cubic)

    def resume(self) -> None:
        """Back from a screen that was opened here: the words come in again, the shade was there all along."""
        self.appear = 0.0
        self.tweens.to(self, "appear", 1.0, 0.22, out_cubic)

    def close(self, then=None) -> None:
        if self.closing:
            return
        self.closing = True
        self._after_close = then
        self.tweens.to(self, "appear", 0.0, 0.14, out_cubic, on_done=self._finish_close)
        if self.root is self:
            self.tweens.to(self, "dark", 0.0, 0.14, out_cubic)
        else:
            self.tweens.to(self, "near", 0.0, 0.14, out_cubic)

    def _finish_close(self) -> None:
        self.app.pop(self)
        if self._after_close:
            self._after_close()

    def exit(self) -> None:
        for t in (self._snap, self._soft):
            if t is not None:
                t.release()
        self._snap = self._soft = None

    @property
    def covers_below(self) -> bool:
        root, eng = self.root, self.app.engine
        return (root._snap is not None and not root.closing and root.appear >= 0.999 and eng is not None
                and root._snap.size == eng.window_size)

    def on_back(self) -> None:
        self.close()

    def update(self, dt: float) -> None:
        super().update(dt)
        if self.closing:
            return
        inp = self.input
        if inp.pressed("back") or inp.clicked(3):
            inp.consume()
            self.on_back()
            return
        self.form.update(inp, dt)

    # ------------------------------------------------------------------ drawing
    def edge(self, W: float) -> float:
        """Where the words begin: the launcher's own left edge, or closer in a narrow window."""
        return 112.0 if W >= WIDE else 56.0

    def draw_gpu(self, gfx) -> None:
        on_top = self.app.top is self
        if on_top or self.over_game:
            self._draw_ground(gfx)
        if not on_top:                               # its words would show through those of the one above
            return
        W, H = gfx.ui_size
        c = gfx.begin_ui(FONT)
        a = clamp(self.appear)
        x = self.edge(W)
        if self.back.visible:
            self.back.w = 48 + self.back.width(c, self.form.device)
            self.back.x, self.back.y = W - x - self.back.w + 24, TOP - 40
        self.layout(c, W, H)
        slide = 0.0 if self.app.settings["reduced_motion"] else -26 * (1 - a)
        self.draw_words(c, gfx, W, H, slide, a)
        self.form.draw(c, gfx.icons, slide, 0.0, a)
        c.end()

    def layout(self, c, W: float, H: float) -> None:
        """Put the widgets in their places (every frame, so a window can change its shape)."""

    def draw_words(self, c, gfx, W: float, H: float, dx: float, a: float) -> None:
        """Everything that is not a widget."""

    def _draw_ground(self, gfx) -> None:
        ctx, size, root = gfx.ctx, gfx.size, self.root
        if root is self and self.over_game and not self.covers_below:
            if self._snap is None or self._snap.size != size:
                Sheet.exit(self)
                self._snap, self._soft = ctx.texture(size, 4), ctx.texture(size, 4)
                for t in (self._snap, self._soft):
                    t.filter = (ctx.LINEAR, ctx.LINEAR)
                    t.repeat_x = t.repeat_y = False
            ctx.copy_framebuffer(self._snap, gfx.screen)
            blurred = ctx.framebuffer(color_attachments=[gfx.blur(self._snap, levels=3, offset=1.4, flip=True)])
            ctx.copy_framebuffer(self._soft, blurred)
            blurred.release()
        gfx.screen.use()
        ctx.viewport = (0, 0, *size)
        c = gfx.canvas
        c.begin(gfx.screen, size)
        if root._snap is not None:
            c.image(root._snap, 0, 0, size[0], size[1], src=(0.0, 1.0, 1.0, 0.0))
            self._unfocus(c, root._soft, size, root.sharp, root.dark)
            if root is not self:                     # the first one has gone as far as it goes
                self._unfocus(c, root._soft, size, self.sharp, self.near)
        left, right = self.shade
        if size[0] < WIDE * size[1] / 1080:          # words go all the way across
            right = max(right, left - 30)
        c.gradient(0, 0, size[0], size[1], (*SHADE, round(left * self.dark)), (*SHADE, round(right * self.dark)), angle=0.0)
        c.end()

    def _unfocus(self, c, soft, size, sharp, k: float) -> None:
        """The blurred copy over the clear one, in strips that let more and more of it through."""
        w, h = size
        full, clear = sharp if w >= WIDE * h / 1080 else (1.0, 1.0)
        n = 1 if full >= 1 else 40
        edges = [0.0, *(full + (clear - full) * i / n for i in range(n + 1))] if n > 1 else [0.0, 1.0]
        for i, (u, v) in enumerate(zip(edges, edges[1:], strict=False)):
            x0, x1 = round(u * w), round(v * w)
            a = k * (1.0 if i == 0 else 1 - ease((i - 0.5) / n))
            c.image(soft, x0, 0, x1 - x0, h, color=(255, 255, 255, round(255 * a)), src=(x0 / w, 0.0, x1 / w, 1.0))


# ---------------------------------------------------------------------------- words
def title(c, text: str, x: float, y: float, room: float, a: float, size: float = 92.0) -> float:
    """A screen's name, as large as the launcher writes a game's; returns the size it got."""
    size = kit.fit_text(c, text, room, size, "display", 40)
    c.text(text, x - size * 0.05, y, size, kit.alpha(TEXT, a), weight="display", tracking=-0.018 * size)
    return size


def lines(c, rows: list[str], x: float, y: float, size: float, a: float, color=DIM, leading: float = 1.42) -> float:
    """Rows of text from the baseline ``y``; returns the baseline after the last."""
    for row in rows:
        c.text(row, x, y, size, kit.alpha(color, a))
        y += size * leading
    return y

"""Interface widgets for engine screens: buttons, switches and sliders in a focusable form.

Widgets are laid out relative to their panel's top-left corner in UI pixels, so a
panel can slide or scale while it opens and everything moves with it. A ``Form``
moves focus by geometry (the arrow keys and d-pad go where you would expect) and lets
the mouse hover, click and drag.
"""

from __future__ import annotations

from collections.abc import Callable

from . import kit
from .brand import CREAM, DIM, EMBER, FAINT, SUN, TEXT
from .kit import damp

ROW_H = 68.0
VALUE = 104.0                                        # room at the end of a line for what it is set to


def bead(c, x: float, y: float, r: float, colour, a: float) -> None:
    """A glass bead: the thing you move."""
    c.shadow(x - r, y - r, r * 2, r * 2, radius=r, blur=10, color=(60, 30, 0, int(120 * a)), offset=(3, 6))
    c.circle(x, y, r, kit.alpha(kit.mix(colour, (90, 30, 0), 0.22), a))
    c.circle(x - r * 0.06, y - r * 0.1, r * 0.88, kit.alpha(colour, a))
    c.glow(x - r * 0.3, y - r * 0.38, r * 0.55, (255, 255, 255, int(190 * a)))


class Widget:
    focusable = True

    def __init__(self, x: float, y: float, w: float, h: float):
        self.x, self.y, self.w, self.h = x, y, w, h
        self.enabled = True
        self.visible = True
        self.focus_k = 0.0
        self.hover_k = 0.0
        self.abs = (x, y, w, h)

    def center(self) -> tuple[float, float]:
        return (self.x + self.w / 2, self.y + self.h / 2)

    def contains(self, mx: float, my: float) -> bool:
        x, y, w, h = self.abs
        return x <= mx <= x + w and y <= my <= y + h

    # behaviour (overridden)
    def activate(self, form: Form) -> None:
        pass

    def adjust(self, form: Form, direction: int) -> bool:
        """Left/right while focused. Return True when the widget used it."""
        return False

    def drag(self, form: Form, mx: float, my: float) -> None:
        pass

    def draw(self, c, icons, ox: float, oy: float, a: float, show_focus: bool) -> None:
        pass

    def _row(self, c, x, y, a, show_focus) -> None:
        f = self.focus_k if show_focus else 0.0
        k = max(self.hover_k, f)
        if k > 0.01:
            c.rect(x, y + 3, self.w, self.h - 6, (*SUN, int(36 * k * a)), radius=16, border=3, border_color=(*SUN, int(255 * k * a)))


class Button(Widget):
    """A pill button. ``style`` is primary (solid), secondary (outlined), danger (red) or ghost (text only)."""

    def __init__(self, x, y, w, h, label: str, action: Callable | None, style: str = "secondary",
                 icon: str | None = None, size: float = 26):
        super().__init__(x, y, w, h)
        self.label, self.action, self.style, self.icon, self.size = label, action, style, icon, size

    def activate(self, form):
        if self.action is not None and self.enabled:
            self.action()

    LOOKS = {                                        # its face, its shaded side and its words
        "primary": (SUN, EMBER, TEXT), "secondary": ((240, 224, 192), (196, 174, 136), TEXT), "danger": ((206, 58, 44), (138, 30, 24), (255, 255, 255)),
    }

    def draw(self, c, icons, ox, oy, a, show_focus):
        x, y = ox + self.x, oy + self.y
        f = self.focus_k if show_focus else 0.0
        if not self.enabled:
            a *= 0.45
        k = max(f, self.hover_k)
        r = min(24.0, self.h * 0.32)
        if self.style == "ghost":
            ink = TEXT if k > 0.3 else DIM
        else:
            face, side, ink = self.LOOKS[self.style]
            c.rect(x, y + 7, self.w, self.h - 7, kit.alpha(side, a), radius=r)
            y -= 2 * k
            c.rect(x, y, self.w, self.h - 7, kit.alpha(kit.mix(face, (255, 255, 255), 0.16 * k), a), radius=r)
        if f > 0.01:
            kit.focus_ring(c, x, y, self.w, self.h + 2 * k, r, f * a, TEXT)
        ink = kit.alpha(ink, a)
        size = self.size
        tw = c.measure(self.label, size, "bold") if self.label else 0
        iw = size * 1.0 if self.icon else 0
        gap = size * 0.45 if (self.icon and self.label) else 0
        sx = x + self.w / 2 - (tw + iw + gap) / 2
        cy = y + (self.h - 7) / 2
        if self.icon:
            icons.draw(c, self.icon, sx + iw / 2, cy, iw, ink)
        if self.label:
            c.text(self.label, sx + iw + gap, cy, size, ink, weight="bold", anchor="middle")


class Switch(Widget):
    """An on/off row with a label, an optional note and a sliding switch."""

    def __init__(self, x, y, w, label: str, value: bool, on_change: Callable[[bool], None], note: str = "",
                 h: float = ROW_H):
        super().__init__(x, y, w, h)
        self.label, self.value, self.on_change, self.note = label, bool(value), on_change, note
        self.knob = 1.0 if value else 0.0

    def activate(self, form):
        self.value = not self.value
        self.on_change(self.value)

    def adjust(self, form, direction):
        if (direction > 0) != self.value:
            self.activate(form)
        return True

    def draw(self, c, icons, ox, oy, a, show_focus):
        x, y = ox + self.x, oy + self.y
        self._row(c, x, y, a, show_focus)
        cy = y + self.h / 2
        if self.note:
            c.text(self.label, x + 24, cy - 11, 27, kit.alpha(TEXT, a), weight="semibold", anchor="middle")
            c.text(self.note, x + 24, cy + 19, 18, kit.alpha(FAINT, a), anchor="middle")
        else:
            c.text(self.label, x + 24, cy, 27, kit.alpha(TEXT, a), weight="semibold", anchor="middle")
        sw, sh = 88.0, 42.0
        sx = x + self.w - VALUE - sw
        on = kit.mix((184, 170, 176), SUN, self.knob)
        c.rect(sx, cy - sh / 2 + 3, sw, sh, kit.alpha(kit.mix(on, (0, 0, 0), 0.35), a), radius=sh / 2)
        c.rect(sx, cy - sh / 2, sw, sh, kit.alpha(on, a), radius=sh / 2)
        bead(c, sx + sh / 2 + (sw - sh) * self.knob, cy, 17, (255, 252, 244), a)
        c.text("On" if self.value else "Off", x + self.w - VALUE + 22, cy, 24, kit.alpha(DIM, a), weight="semibold", anchor="middle")


class Slider(Widget):
    """A labelled 0..1 slider with its value shown on the right."""

    def __init__(self, x, y, w, label: str, value: float, on_change: Callable[[float], None], step: float = 0.05,
                 fmt: Callable[[float], str] | None = None, h: float = ROW_H):
        super().__init__(x, y, w, h)
        self.label, self.on_change, self.step = label, on_change, step
        self.value = max(0.0, min(1.0, float(value)))
        self.fmt = fmt or (lambda v: f"{round(v * 100)}%")
        self.dragging = False

    def _track(self) -> tuple[float, float]:
        x, _y, w, _h = self.abs
        end = x + w - VALUE - 14
        return end - 190, end

    def set(self, form, v: float) -> None:
        v = max(0.0, min(1.0, round(v / self.step) * self.step))
        if abs(v - self.value) > 1e-6:
            self.value = v
            self.on_change(v)

    def adjust(self, form, direction):
        self.set(form, self.value + self.step * direction)
        return True

    def drag(self, form, mx, my):
        t0, t1 = self._track()
        self.set(form, (mx - t0) / (t1 - t0))

    def draw(self, c, icons, ox, oy, a, show_focus):
        x, y = ox + self.x, oy + self.y
        self._row(c, x, y, a, show_focus)
        cy = y + self.h / 2
        c.text(self.label, x + 24, cy, 27, kit.alpha(TEXT, a), weight="semibold", anchor="middle")
        self.abs = (x, y, self.w, self.h)
        t0, t1 = self._track()
        c.rect(t0 - 15, cy - 14, t1 - t0 + 30, 30, kit.alpha((116, 76, 10), a), radius=15)        # a brass channel
        c.rect(t0 - 15, cy - 15, t1 - t0 + 30, 30, kit.alpha((214, 164, 62), a), radius=15)
        c.rect(t0 - 9, cy - 9, t1 - t0 + 18, 18, kit.alpha(kit.mix(CREAM, (90, 60, 20), 0.18), a), radius=9)
        kx = t0 + (t1 - t0) * self.value
        c.rect(t0 - 9, cy - 9, kx - t0 + 18, 18, kit.alpha(SUN, a), radius=9)
        if self.step >= 0.2:
            for i in range(round(1 / self.step) + 1):
                c.circle(t0 + (t1 - t0) * i * self.step, cy + 25, 3.5, kit.alpha((176, 126, 30), a))
        k = max(self.hover_k, self.focus_k if show_focus else 0.0, 1.0 if self.dragging else 0.0)
        bead(c, kx, cy, 17 + 2 * k, (255, 150, 30), a)
        c.text(self.fmt(self.value), x + self.w - VALUE + 22, cy, 24, kit.alpha(DIM, a), weight="semibold", anchor="middle")


class Form:
    """A set of widgets with one focus, driven by keyboard, gamepad and mouse."""

    def __init__(self, app, widgets: list[Widget], focus: int = 0):
        self.app = app
        self.widgets = widgets
        self.focus = focus if widgets else -1
        self._drag: Slider | None = None

    @property
    def focused(self) -> Widget | None:
        if 0 <= self.focus < len(self.widgets):
            return self.widgets[self.focus]
        return None

    def set_focus(self, widget: Widget) -> None:
        if widget in self.widgets:
            self.focus = self.widgets.index(widget)

    def _usable(self) -> list[int]:
        return [i for i, w in enumerate(self.widgets) if w.visible and w.enabled and w.focusable]

    def _move(self, dx: int, dy: int) -> bool:
        cur = self.focused
        if cur is None:
            return False
        cx, cy = cur.center()
        best, score = None, None
        for i in self._usable():
            if i == self.focus:
                continue
            wx, wy = self.widgets[i].center()
            px, py = (wx - cx) * dx, (wy - cy) * dy
            primary = px if dx else py
            secondary = abs(wy - cy) if dx else abs(wx - cx)
            if primary <= 4:
                continue
            s = primary + secondary * 2.2
            if score is None or s < score:
                best, score = i, s
        if best is not None:
            self.focus = best
            return True
        return False

    def update(self, inp, dt: float) -> None:
        mouse = inp.last_device in ("mouse", "touch")
        cur = self.focused
        if cur is not None and not (cur.visible and cur.enabled):
            usable = self._usable()
            self.focus = usable[0] if usable else -1
            cur = self.focused
        if not mouse:
            for name, (dx, dy) in (("up", (0, -1)), ("down", (0, 1)), ("left", (-1, 0)), ("right", (1, 0))):
                if inp.nav(name):
                    if dx and cur is not None and cur.adjust(self, dx):
                        continue
                    self._move(dx, dy)
            if inp.pressed("confirm") and cur is not None:
                inp.consume()
                cur.activate(self)
        mx, my = inp.mouse_pos
        hovered = None
        for w in self.widgets:
            if w.visible and w.enabled and w.contains(mx, my):
                hovered = w
        if mouse and hovered is not None and hovered is not cur:
            self.set_focus(hovered)
        if 1 in inp.mouse_pressed and isinstance(hovered, Slider):
            self._drag = hovered
            hovered.dragging = True
            hovered.drag(self, mx, my)
        if self._drag is not None:
            if not inp.mouse_down(1):
                self._drag.dragging = False
                self._drag = None
            else:
                self._drag.drag(self, mx, my)
        if inp.clicked(1) and hovered is not None and not isinstance(hovered, Slider):
            inp.consume()
            hovered.activate(self)
        for w in self.widgets:
            want_f = 1.0 if w is self.focused else 0.0
            want_h = 1.0 if (mouse and w is hovered) else 0.0
            w.focus_k = damp(w.focus_k, want_f, 18, dt)
            w.hover_k = damp(w.hover_k, want_h, 18, dt)
            if isinstance(w, Switch):
                w.knob = damp(w.knob, 1.0 if w.value else 0.0, 18, dt)

    def draw(self, c, icons, ox: float, oy: float, a: float = 1.0) -> None:
        show_focus = self.app.input.last_device not in ("mouse", "touch")
        for w in self.widgets:
            if not w.visible:
                continue
            w.abs = (ox + w.x, oy + w.y, w.w, w.h)
            w.draw(c, icons, ox, oy, a, show_focus)

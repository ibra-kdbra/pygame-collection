"""Interface widgets for engine screens: words, buttons, switches and sliders in a focusable form.

They are laid out in UI pixels of the whole window. A ``Form`` moves focus by geometry (the arrow keys and d-pad go where you would
expect) and lets the mouse hover, click and drag. One lamp burns beside the word or line that has the focus, and walks with it.
"""

from __future__ import annotations

from collections.abc import Callable

from . import kit
from .brand import DIM, INK, LAMP, TEXT, lamp
from .kit import damp

ROW_H = 66.0
VALUE = 118.0                                        # room at the end of a line for what it is set to


def knob(c, x: float, y: float, r: float, a: float) -> None:
    """The thing you move."""
    c.shadow(x - r, y - r, r * 2, r * 2, radius=r, blur=10, color=(0, 0, 0, int(110 * a)), offset=(0, 3))
    c.circle(x, y, r, (255, 255, 255, int(255 * a)))


class Widget:
    focusable = True
    lit = False                                      # whether the lamp stands beside it while it has the focus

    def __init__(self, x: float, y: float, w: float, h: float):
        self.x, self.y, self.w, self.h = x, y, w, h
        self.enabled = True
        self.visible = True
        self.focus_k = 0.0
        self.hover_k = 0.0
        self.abs = (x, y, w, h)
        self.device = "keyboard"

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

    def _ink(self, k: float, a: float) -> tuple:
        """Words are quiet until they are meant."""
        return kit.alpha(kit.mix((206, 208, 217), (255, 255, 255), k), a)


class Button(Widget):
    """A pill button. ``style`` is primary (solid), secondary (outlined), danger (red) or ghost (text only).

    ``keys``: what does the same on a keyboard and on a gamepad; the one in use is written beside the label.
    """

    def __init__(self, x, y, w, h, label: str, action: Callable | None, style: str = "secondary", size: float = 28,
                 keys: tuple = ("", "")):
        super().__init__(x, y, w, h)
        self.label, self.action, self.style, self.size, self.keys = label, action, style, size, keys

    def cap(self, device: str) -> str:
        return self.keys[1] if device == "gamepad" else "" if device == "touch" else self.keys[0]

    def width(self, c, device: str) -> float:
        """How much room its words take."""
        cap = self.cap(device)
        return c.measure(self.label, self.size, "semibold") + (18 + c.measure(cap, 24, "medium") if cap else 0)

    def activate(self, form):
        if self.action is not None and self.enabled:
            self.action()

    LOOKS = {                                        # its face, its face when meant, and its words
        "primary": ((255, 255, 255), (255, 255, 255), INK), "secondary": ((255, 255, 255, 26), (255, 255, 255, 58), TEXT),
        "danger": ((214, 62, 52, 235), (236, 82, 70), (255, 255, 255)), "ghost": ((255, 255, 255, 0), (255, 255, 255, 26), TEXT),
    }

    def draw(self, c, icons, ox, oy, a, show_focus):
        x, y = ox + self.x, oy + self.y
        f = self.focus_k if show_focus and self.focusable else 0.0
        if not self.enabled:
            a *= 0.45
        k = max(f, self.hover_k)
        r = self.h / 2
        face, meant, ink = self.LOOKS[self.style]
        both = [(*v, 255)[:4] for v in (face, meant)]
        grow = 3 * k if self.style == "primary" else 0.0
        c.rect(x - grow, y - grow, self.w + 2 * grow, self.h + 2 * grow, kit.alpha(kit.mix(both[0], both[1], k), a), radius=r + grow)
        if f > 0.01:
            kit.focus_ring(c, x - grow, y - grow, self.w + 2 * grow, self.h + 2 * grow, r + grow, f * a, (255, 255, 255))
        cap = self.cap(self.device)
        sx, cy = x + (self.w - self.width(c, self.device)) / 2, y + self.h / 2
        c.text(self.label, sx, cy, self.size, kit.alpha(ink, a), weight="semibold", anchor="middle")
        if cap:
            c.text(cap, sx + c.measure(self.label, self.size, "semibold") + 18, cy, 24,
                   kit.alpha((92, 95, 106) if ink == INK else DIM, a), weight="medium", anchor="middle")


class Word(Widget):
    """A choice that is nothing but its word, and quieter beside it what there is to say about it."""

    lit = True

    def __init__(self, label: str, action: Callable, note: str = "", size: float = 44.0, h: float = 72.0):
        super().__init__(0, 0, 0, h)
        self.label, self.action, self.note, self.size = label, action, note, size

    def activate(self, form):
        self.action()

    def draw(self, c, icons, ox, oy, a, show_focus):
        x, y = ox + self.x, oy + self.y + self.h / 2
        k = max(self.focus_k, self.hover_k)
        size = min(self.size, self.w * 0.1)
        wide = c.measure(self.label, size, "semibold")
        c.text(self.label, x, y, size, self._ink(k, a * (0.82 + 0.18 * k)), weight="semibold", anchor="middle")
        if self.note:
            room = self.w - wide - 26
            fit = kit.fit_text(c, self.note, room, 27, "regular", 22)
            c.text(kit.wrap(c, self.note, room, fit, lines=1)[0], x + wide + 26, y + size * 0.06, fit,
                   kit.alpha(DIM, a), anchor="middle")


class Switch(Widget):
    """An on/off row: a label and a sliding switch. ``about`` says what it does, where there is room for that."""

    lit = True

    def __init__(self, label: str, value: bool, on_change: Callable[[bool], None], about: str = "", h: float = ROW_H):
        super().__init__(0, 0, 0, h)
        self.label, self.value, self.on_change, self.about = label, bool(value), on_change, about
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
        cy = y + self.h / 2
        c.text(self.label, x, cy, 31, self._ink(max(self.focus_k, self.hover_k), a), weight="medium", anchor="middle")
        sw, sh = 76.0, 42.0
        sx = x + self.w - VALUE - sw
        c.rect(sx, cy - sh / 2, sw, sh, kit.alpha(kit.mix((82, 85, 98, 255), (*LAMP, 255), self.knob), a), radius=sh / 2)
        knob(c, sx + sh / 2 + (sw - sh) * self.knob, cy, 16, a)
        c.text("On" if self.value else "Off", x + self.w - VALUE + 24, cy, 28, kit.alpha(DIM, a), weight="medium", anchor="middle")


class Slider(Widget):
    """A labelled 0..1 slider with its value shown on the right. ``size`` is that of its label: a word of a menu, or a row."""

    lit = True

    def __init__(self, label: str, value: float, on_change: Callable[[float], None], step: float = 0.05,
                 fmt: Callable[[float], str] | None = None, about: str = "", size: float = 31.0, h: float = ROW_H):
        super().__init__(0, 0, 0, h)
        self.label, self.on_change, self.step, self.about, self.size = label, on_change, step, about, size
        self.value = max(0.0, min(1.0, float(value)))
        self.fmt = fmt or (lambda v: f"{round(v * 100)}%")
        self.dragging = False

    def _track(self) -> tuple[float, float]:
        x, _y, w, _h = self.abs
        end = x + w - VALUE - 14
        return end - min(300.0, w * 0.36), end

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
        cy = y + self.h / 2
        k = max(self.hover_k, self.focus_k)
        menu = self.size > 40                        # among the words of a menu it looks like one
        c.text(self.label, x, cy, self.size, self._ink(k, a * (0.82 + 0.18 * k if menu else 1.0)), weight="semibold" if menu else "medium", anchor="middle")
        self.abs = (x, y, self.w, self.h)
        t0, t1 = self._track()
        c.rect(t0, cy - 4, t1 - t0, 8, (255, 255, 255, int(52 * a)), radius=4)
        kx = t0 + (t1 - t0) * self.value
        c.rect(t0, cy - 4, max(8.0, kx - t0), 8, kit.alpha(LAMP, a), radius=4)
        if self.step >= 0.2:
            for i in range(round(1 / self.step) + 1):
                c.circle(t0 + (t1 - t0) * i * self.step, cy + 20, 2.5, (255, 255, 255, int(110 * a)))
        k = max(k, float(self.dragging))
        knob(c, kx, cy, 13 + 3 * k, a)
        c.text(self.fmt(self.value), x + self.w - VALUE + 24, cy, 28, kit.alpha(DIM, a), weight="medium", anchor="middle")


class Form:
    """A set of widgets with one focus, driven by keyboard, gamepad and mouse."""

    def __init__(self, app, widgets: list[Widget], focus: int = 0):
        self.app = app
        self.widgets = widgets
        self.focus = focus if widgets else -1
        self._drag: Slider | None = None
        self.lamp = None                             # where the lamp is: x, y and how bright

    @property
    def device(self) -> str:
        return self.app.input.last_device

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
        now = self.focused
        if now is not None and now.w:                # (it has been laid out)
            to = (now.x - 30, now.y + now.h / 2, float(now.lit))
            fast = 22 if self.lamp and not self.app.settings["reduced_motion"] else 1e4
            self.lamp = [damp(v, t, fast, dt) for v, t in zip(self.lamp or to, to, strict=True)]

    def draw(self, c, icons, ox: float, oy: float, a: float = 1.0) -> None:
        if self.lamp and self.lamp[2] > 0.02:
            lamp(c, ox + self.lamp[0], oy + self.lamp[1], 8, 1.0, a * self.lamp[2])
        show_focus = self.app.input.last_device not in ("mouse", "touch")
        for w in self.widgets:
            if not w.visible:
                continue
            w.abs = (ox + w.x, oy + w.y, w.w, w.h)
            w.device = self.device
            w.draw(c, icons, ox, oy, a, show_focus)

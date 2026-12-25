"""Widgets and the focus manager.

Every widget works with any input device:

* mouse / touch: hover highlights, click activates, sliders drag
* keyboard / gamepad: arrows move focus spatially, Enter/A activates,
  left/right adjust sliders, toggles and choices

The focus ring is only drawn while a keyboard or gamepad is in use, so mouse
users get a clean hover look and controller users always know where they are.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import pygame

from ..core.tween import clamp, damp
from ..gfx import draw, icons, theme
from ..gfx.text import draw_text, draw_vtext, measure, text_width


class Widget:
    focusable = True

    def __init__(self, rect, on_activate: Callable | None = None, tooltip: str = ""):
        self.rect = pygame.Rect(rect)
        self.on_activate = on_activate
        self.tooltip = tooltip
        self.enabled = True
        self.visible = True
        self.hover = 0.0     # animated 0..1
        self.focus = 0.0     # animated 0..1
        self.press = 0.0     # animated 0..1
        self.hovered = False
        self.focused = False
        self.alpha = 255
        self.hq = 0.0
        self.fq = 0.0

    def activate(self, ui: UI) -> None:
        if self.enabled and self.on_activate:
            self.press = 1.0
            ui.sound("ui_choose")
            self.on_activate()

    def adjust(self, ui: UI, direction: int) -> bool:
        """Left/right while focused. Return True when consumed."""
        return False

    def drag(self, ui: UI, pos) -> None:
        pass

    def update(self, dt: float, ui: UI) -> None:
        target_h = 1.0 if (self.hovered and self.enabled) else 0.0
        self.hover = damp(self.hover, target_h, 16, dt)
        self.focus = damp(self.focus, 1.0 if self.focused and ui.show_focus else 0.0, 18, dt)
        self.press = damp(self.press, 0.0, 10, dt)
        # quantised copies for drawing, so cached shapes are reused while animating
        self.hq = round(self.hover * 8) / 8
        self.fq = round(self.focus * 6) / 6

    def draw(self, surf: pygame.Surface) -> None:
        pass

    def draw_focus(self, surf: pygame.Surface, radius: int, color=None) -> None:
        """Keyboard / gamepad focus: a white ring just outside the widget."""
        if self.fq > 0.02:
            pad = int(2 + 2 * self.fq)
            r = self.rect.inflate(pad * 2, pad * 2)
            draw.outline_rect(surf, r, (*theme.FOCUS, int(235 * self.fq)), radius + pad, 2)


def _label_size(h: int) -> int:
    return max(13, min(22, int(h * 0.29)))


class Button(Widget):
    """Rounded button. Styles: primary (light, one per screen), secondary, ghost, danger."""

    def __init__(self, rect, label: str, on_activate=None, style: str = "secondary", icon: str | None = None,
                 accent=theme.ACCENT, size: int | None = None, tooltip: str = ""):
        super().__init__(rect, on_activate, tooltip)
        self.label = label
        self.style = style
        self.icon = icon
        self.accent = accent
        self.size = size or _label_size(self.rect.h)

    def draw(self, surf):
        if not self.visible:
            return
        r = self.rect
        lift = int(round(self.hq)) - int(round(self.press))
        body = r.move(0, -lift)
        radius = min(theme.RADIUS_M, r.h // 2)
        h = self.hq
        if not self.enabled:
            draw.round_rect(surf, body, theme.SURFACE_2, radius)
            fg = theme.TEXT_FAINT
        elif self.style == "primary":
            draw.shadow(surf, body, radius, blur=12, offset=(0, 4 + lift), alpha=int(70 + 40 * h))
            draw.round_rect(surf, body, theme.mix(theme.PRIMARY, theme.WHITE, h), radius)
            fg = theme.TEXT_DARK
        elif self.style == "danger":
            draw.round_rect(surf, body, theme.mix(theme.SURFACE_2, theme.shade(theme.RED, 0.55), 0.25 + 0.5 * h), radius)
            fg = theme.mix(theme.shade(theme.RED, 1.15), theme.TEXT, h)
        elif self.style == "ghost":
            if h > 0.02:
                draw.round_rect(surf, body, (*theme.SURFACE_2, int(255 * h)), radius)
            fg = theme.mix(theme.TEXT_DIM, theme.TEXT, h)
        else:
            draw.round_rect(surf, body, theme.mix(theme.SURFACE_2, theme.SURFACE_3, h), radius)
            fg = theme.TEXT
        cx, cy = body.center
        label_w = measure(self.label, self.size, 1.05) if self.label else 0
        isz = int(self.size * 1.25)
        if self.icon and self.label:
            total = isz + 9 + label_w
            icons.draw_icon(surf, self.icon, (cx - total / 2 + isz / 2, cy), isz, fg)
            draw_vtext(surf, self.label, (cx - total / 2 + isz + 9, cy), self.size, fg, anchor="midleft", weight=1.05)
        elif self.icon:
            icons.draw_icon(surf, self.icon, (cx, cy), isz, fg)
        else:
            draw_vtext(surf, self.label, (cx, cy), self.size, fg, anchor="center", weight=1.05)
        self.draw_focus(surf, radius)


class IconButton(Widget):
    """Circular icon button (settings gear, back arrow, favourite heart...)."""

    def __init__(self, center, icon: str, on_activate=None, radius: int = 22, tooltip: str = "",
                 accent=theme.ACCENT, active: bool = False, active_icon: str | None = None, active_color=None):
        super().__init__((0, 0, radius * 2, radius * 2), on_activate, tooltip)
        self.rect.center = center
        self.icon = icon
        self.radius = radius
        self.accent = accent
        self.active = active
        self.active_icon = active_icon
        self.active_color = active_color or accent

    def draw(self, surf):
        if not self.visible:
            return
        c = self.rect.center
        draw.circle(surf, theme.mix(theme.SURFACE_2, theme.SURFACE_3, self.hq), c, self.radius)
        name = self.active_icon if (self.active and self.active_icon) else self.icon
        color = self.active_color if self.active else theme.mix(theme.TEXT_DIM, theme.TEXT, self.hq)
        scale = 1.0 + 0.2 * self.press
        icons.draw_icon(surf, name, c, int(self.radius * 0.9 * scale), color)
        self.draw_focus(surf, self.radius)


def _row(surf, w: Widget) -> None:
    """Background shared by setting rows (sliders, toggles, choices)."""
    draw.round_rect(surf, w.rect, theme.mix(theme.SURFACE_2, theme.SURFACE_3, 0.6 * w.hq), theme.RADIUS_M)


class Slider(Widget):
    def __init__(self, rect, label: str, value: float, on_change: Callable[[float], None], step: float = 0.05,
                 accent=theme.ACCENT, fmt: Callable[[float], str] | None = None):
        super().__init__(rect)
        self.label = label
        self.value = clamp(value)
        self.on_change = on_change
        self.step = step
        self.accent = accent
        self.fmt = fmt or (lambda v: f"{round(v * 100)}%")
        self.dragging = False

    @property
    def track(self) -> pygame.Rect:
        r = self.rect
        start = max(r.x + int(r.w * 0.4), r.x + 18 + text_width(self.label, 16) + 20)
        end = r.right - 76
        return pygame.Rect(start, r.centery - 2, max(40, end - start), 4)

    def set(self, v: float, ui: UI) -> None:
        v = clamp(round(v / self.step) * self.step)
        if abs(v - self.value) > 1e-6:
            self.value = v
            self.on_change(v)
            ui.sound("ui_move", cooldown=0.03)

    def adjust(self, ui, direction):
        self.set(self.value + self.step * direction, ui)
        return True

    def activate(self, ui):
        pass

    def drag(self, ui, pos):
        t = self.track
        self.set((pos[0] - t.x) / t.w, ui)

    def draw(self, surf):
        r = self.rect
        _row(surf, self)
        draw_text(surf, self.label, (r.x + 18, r.centery), 16, theme.TEXT, anchor="midleft")
        t = self.track
        draw.round_rect(surf, t, theme.BORDER, 2)
        fill = t.copy()
        fill.w = max(4, int(t.w * self.value))
        draw.round_rect(surf, fill, self.accent, 2)
        kx = t.x + t.w * self.value
        knob = 8 + 2 * max(self.hq, self.fq)
        draw.circle(surf, (0, 0, 0, 70), (kx, t.centery + 1), knob + 1)
        draw.circle(surf, theme.WHITE, (kx, t.centery), knob)
        draw_text(surf, self.fmt(self.value), (r.right - 18, r.centery), 15, theme.TEXT_DIM, anchor="midright")
        self.draw_focus(surf, theme.RADIUS_M)


class Toggle(Widget):
    def __init__(self, rect, label: str, value: bool, on_change: Callable[[bool], None], accent=theme.ACCENT,
                 note: str = ""):
        super().__init__(rect)
        self.label = label
        self.value = value
        self.on_change = on_change
        self.accent = accent
        self.knob = 1.0 if value else 0.0
        self.kq = self.knob
        self.note = note

    def activate(self, ui):
        self.value = not self.value
        self.on_change(self.value)
        ui.sound("ui_switch")

    def adjust(self, ui, direction):
        want = direction > 0
        if want != self.value:
            self.activate(ui)
        return True

    def update(self, dt, ui):
        super().update(dt, ui)
        self.knob = damp(self.knob, 1.0 if self.value else 0.0, 18, dt)
        self.kq = round(self.knob * 10) / 10

    def draw(self, surf):
        r = self.rect
        _row(surf, self)
        if self.note:
            draw_text(surf, self.label, (r.x + 18, r.centery - 9), 16, theme.TEXT, anchor="midleft")
            draw_text(surf, self.note, (r.x + 18, r.centery + 11), 13, theme.TEXT_FAINT, anchor="midleft",
                      max_width=r.w - 100)
        else:
            draw_text(surf, self.label, (r.x + 18, r.centery), 16, theme.TEXT, anchor="midleft")
        sw = pygame.Rect(0, 0, 44, 24)
        sw.midright = (r.right - 18, r.centery)
        draw.round_rect(surf, sw, theme.mix(theme.BORDER, self.accent, self.kq), 12)
        kx = sw.x + 12 + (sw.w - 24) * self.knob
        draw.circle(surf, theme.WHITE, (kx, sw.centery), 9)
        self.draw_focus(surf, theme.RADIUS_M)


class Choice(Widget):
    """Option cycler: ``< Normal >``. Used for difficulty, modes, sizes."""

    def __init__(self, rect, label: str, options: list[str], index: int, on_change: Callable[[int], None],
                 accent=theme.ACCENT):
        super().__init__(rect)
        self.label = label
        self.options = options
        self.index = index
        self.on_change = on_change
        self.accent = accent
        self.nudge = 0.0

    def adjust(self, ui, direction):
        if len(self.options) > 1:
            self.index = (self.index + direction) % len(self.options)
            self.nudge = direction
            self.on_change(self.index)
            ui.sound("ui_move")
        return True

    def activate(self, ui):
        self.adjust(ui, 1)

    def click_at(self, ui, pos):
        self.adjust(ui, -1 if pos[0] < self.rect.x + self.rect.w * 0.62 else 1)

    def update(self, dt, ui):
        super().update(dt, ui)
        self.nudge = damp(self.nudge, 0.0, 14, dt)

    def draw(self, surf):
        r = self.rect
        _row(surf, self)
        if self.label:
            draw_text(surf, self.label, (r.x + 18, r.centery), 16, theme.TEXT_DIM, anchor="midleft")
            cx = r.x + r.w * 0.68
            half = r.w * 0.24
        else:
            cx = r.centerx
            half = r.w * 0.5 - 24
        arrows = theme.mix(theme.TEXT_FAINT, theme.TEXT_DIM, max(self.hq, self.fq))
        many = len(self.options) > 1
        if many:
            icons.draw_icon(surf, "chevron_left", (cx - half, r.centery), 16, arrows)
            icons.draw_icon(surf, "chevron_right", (cx + half, r.centery), 16, arrows)
        draw_vtext(surf, self.options[self.index], (cx + self.nudge * 6, r.centery), 15, theme.TEXT,
                   anchor="center", weight=1.05)
        self.draw_focus(surf, theme.RADIUS_M)


class UI:
    """Owns widgets, routes input to them and manages focus."""

    def __init__(self, app, widgets: list[Widget] | None = None):
        self.app = app
        self.widgets: list[Widget] = widgets or []
        self.focus_index = 0
        self.dragging: Widget | None = None
        self._last_hovered: Widget | None = None
        self.enabled = True
        # Screens with their own keyboard controls (editors, boards) turn this
        # off so arrow keys do not also move widget focus.
        self.keyboard = True

    @property
    def show_focus(self) -> bool:
        return self.keyboard and self.app.input.last_device in ("keyboard", "gamepad")

    def add(self, w: Widget) -> Widget:
        self.widgets.append(w)
        return w

    def sound(self, name: str, cooldown: float = 0.0) -> None:
        self.app.audio.play(name, cooldown=cooldown)

    @property
    def focused(self) -> Widget | None:
        items = self.focusables()
        if not items:
            return None
        self.focus_index %= len(items)
        return items[self.focus_index]

    def focusables(self) -> list[Widget]:
        return [w for w in self.widgets if w.focusable and w.visible and w.enabled]

    def set_focus(self, widget: Widget) -> None:
        items = self.focusables()
        if widget in items:
            self.focus_index = items.index(widget)

    def _move_focus(self, dx: int, dy: int) -> None:
        items = self.focusables()
        cur = self.focused
        if not cur or len(items) < 2:
            return
        cx, cy = cur.rect.center
        best, best_score = None, 1e18
        for w in items:
            if w is cur:
                continue
            wx, wy = w.rect.center
            vx, vy = wx - cx, wy - cy
            along = vx * dx + vy * dy
            if along <= 4:
                continue
            across = abs(vx * dy) + abs(vy * dx)
            score = along + across * 2.2
            if score < best_score:
                best, best_score = w, score
        if best:
            self.set_focus(best)
            self.sound("ui_move")

    def update(self, dt: float) -> None:
        inp = self.app.input
        if self.enabled:
            # mouse hover & click
            mx, my = inp.mouse_pos
            hovered = None
            for w in self.widgets:
                w.hovered = False
                if w.visible and w.enabled and w.rect.collidepoint(mx, my) and inp.last_device in ("mouse", "touch"):
                    hovered = w
            if hovered:
                hovered.hovered = True
                if hovered is not self._last_hovered and inp.mouse_moved:
                    self.sound("ui_move", cooldown=0.04)
                if hovered.focusable:
                    self.set_focus(hovered)
            self._last_hovered = hovered
            if inp.clicked(1) and hovered:
                if isinstance(hovered, Slider):
                    self.dragging = hovered
                    hovered.drag(self, inp.mouse_pos)
                elif isinstance(hovered, Choice):
                    hovered.click_at(self, inp.mouse_pos)
                else:
                    hovered.activate(self)
                inp.consume()
            if self.dragging:
                if inp.mouse_down(1):
                    self.dragging.drag(self, inp.mouse_pos)
                else:
                    self.dragging = None
            # keyboard / gamepad
            cur = self.focused if self.keyboard else None
            for name, (dx, dy) in (("up", (0, -1)), ("down", (0, 1)), ("left", (-1, 0)), ("right", (1, 0))):
                if self.keyboard and inp.nav(name):
                    if dx and cur and cur.adjust(self, dx):
                        continue
                    self._move_focus(dx, dy)
            if cur and inp.pressed("confirm"):
                cur.activate(self)
                inp.consume()
        focused = self.focused
        for w in self.widgets:
            w.focused = w is focused
            w.update(dt, self)

    def draw(self, surf: pygame.Surface) -> None:
        for w in self.widgets:
            if w.visible:
                w.draw(surf)


def pulse_alpha(time: float, lo: int = 120, hi: int = 255, speed: float = 1.2) -> int:
    return int(lo + (hi - lo) * (0.5 + 0.5 * math.sin(time * speed * math.tau)))

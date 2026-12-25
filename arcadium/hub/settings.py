"""Settings overlay (reachable from the launcher and from every pause menu)."""

from __future__ import annotations

import pygame

from ..config import CENTER, IS_WEB, VERSION
from ..gfx import theme
from ..gfx.text import draw_text, draw_vtext
from ..ui import UI, Button, Slider, Toggle
from .overlays import ConfirmOverlay, Overlay

W, H = 860, 650


class SettingsOverlay(Overlay):
    role = "settings"

    def __init__(self, app):
        super().__init__(app)
        s = app.settings
        a = app.audio
        rx, ry = CENTER[0] - W // 2, CENTER[1] - H // 2
        lx = rx + 40
        cw = W // 2 - 60
        rx2 = rx + W // 2 + 20
        row = 58

        def vol(key):
            def f(v):
                s[key] = v
                a.apply_volumes()
            return f

        def setter(key):
            def f(v):
                s[key] = v
            return f

        def set_particles(v):
            s["particles"] = max(0.25, v)

        def set_fullscreen(v):
            app.set_fullscreen(v)

        def set_gpu(v):
            if not app.set_gpu(v):
                self.gpu_toggle.value = False

        y = ry + 128
        widgets = [
            Slider((lx, y, cw, 50), "Master", s["master"], vol("master")),
            Slider((lx, y + row, cw, 50), "Music", s["music"], vol("music")),
            Slider((lx, y + row * 2, cw, 50), "Effects", s["sfx"], vol("sfx")),
        ]
        y2 = y + row * 3 + 46
        if not IS_WEB:
            widgets.append(Toggle((lx, y2, cw, 50), "Fullscreen", s["fullscreen"], set_fullscreen, note="F11"))
        widgets.append(Toggle((lx, y2 + (row if not IS_WEB else 0), cw, 50), "Show FPS", s["show_fps"],
                              setter("show_fps"), note="F3"))
        self.gpu_toggle = Toggle((lx, y2 + row * (2 if not IS_WEB else 1), cw, 50), "GPU effects",
                                 app.gpu is not None, set_gpu,
                                 note="Glow and colour; reloads the page" if IS_WEB else "Glow, colour and CRT")
        widgets.append(self.gpu_toggle)
        widgets += [
            Toggle((rx2, y, cw, 50), "Screen shake", s["screen_shake"], setter("screen_shake")),
            Toggle((rx2, y + row, cw, 50), "Reduced motion", s["reduced_motion"], setter("reduced_motion"),
                   note="Calmer transitions and effects"),
            Slider((rx2, y + row * 2, cw, 50), "Particles", s["particles"], set_particles, step=0.25,
                   fmt=lambda v: {0.25: "Low", 0.5: "Medium", 0.75: "High"}.get(round(v, 2), "Max")),
            Toggle((rx2, y + row * 3, cw, 50), "Retro scanlines", s["crt"], setter("crt")),
            Button((rx2, y2 + row, cw, 50), "Reset progress", self.confirm_reset, "danger", "restart"),
            Button((CENTER[0] - 120, ry + H - 76, 240, 52), "Done", self.close, "primary", "check"),
        ]
        self.ui = UI(app, widgets)
        self.ui.set_focus(widgets[0])
        self.left_x, self.right_x, self.top = lx, rx2, ry

    def confirm_reset(self):
        def do_reset():
            self.app.storage.reset()
            self.app.toasts.show("Progress reset", theme.AMBER, "check")

        self.app.push(ConfirmOverlay(self.app, "Reset all progress?",
                                     "Best scores, unlocked levels and favourites will be erased. Settings are kept.",
                                     do_reset, "Reset"))

    def update(self, dt):
        super().update(dt)
        if self.closing:
            return
        if self.input.pressed("back"):
            self.input.consume()
            self.app.audio.play("ui_close")
            self.close()
            return
        self.ui.update(dt)

    def close(self, then=None):
        self.app.storage.save()
        super().close(then)

    def draw(self, surf):
        self.draw_backdrop(surf)
        rect = self.panel_rect(W, H)
        dy = rect.y - self.top + 0
        self.draw_panel(surf, rect)
        draw_vtext(surf, "Settings", (self.left_x, rect.y + 52), 24, theme.TEXT, anchor="midleft", weight=1.2)
        draw_text(surf, f"Arcadium {VERSION}  ·  MIT License", (rect.right - 40, rect.y + 52), 13, theme.TEXT_FAINT,
                  anchor="midright")
        heads = [(self.left_x, rect.y + 104, "AUDIO"), (self.right_x, rect.y + 104, "MOTION & EFFECTS"),
                 (self.left_x, rect.y + 104 + 58 * 3 + 46, "DISPLAY"),
                 (self.right_x, rect.y + 104 + 58 * 3 + 46 + 58, "DATA")]
        for x, y, label in heads:
            draw_vtext(surf, label, (x + 2, y), 10, theme.TEXT_FAINT, weight=1.05)
        for w in self.ui.widgets:
            w.rect.y += dy
        self.ui.draw(surf)
        for w in self.ui.widgets:
            w.rect.y -= dy


def apply_display(app) -> None:
    """Re-apply persisted display settings at startup."""
    if app.settings["fullscreen"] and not IS_WEB:
        try:
            pygame.display.toggle_fullscreen()
        except pygame.error:
            app.settings["fullscreen"] = False

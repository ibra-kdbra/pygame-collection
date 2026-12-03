"""Overlays shared by all games: pause menu, results screen, how-to-play, confirm."""

from __future__ import annotations

import math

import pygame

from ..config import CENTER, HEIGHT, WIDTH
from ..core.scene import Scene
from ..core.tween import clamp, damp, out_back, out_cubic
from ..gfx import draw, icons, theme
from ..gfx.particles import Particles
from ..gfx.text import draw_paragraph, draw_text, draw_vtext, font, measure, wrap
from ..ui import UI, Button


class Overlay(Scene):
    """Blurred snapshot of the scene below plus an animated panel."""

    overlay = True
    blur = True

    def __init__(self, app):
        super().__init__(app)
        self.appear = 0.0
        self.closing = False
        self._after_close = None
        self.backdrop = None
        self._settled = None
        if self.blur:
            snap = app.screen.copy()
            self.backdrop = draw.blurred(snap, 14, 0.25)
            # Once fully shown, the blurred and dimmed frame is one opaque blit and the
            # frozen scene underneath no longer needs drawing at all.
            self._settled = self.backdrop.copy()
            self._settled.set_alpha(None)
            draw.dim(self._settled, 130)

    def enter(self):
        self.tweens.to(self, "appear", 1.0, 0.28, out_cubic)

    def close(self, then=None):
        if self.closing:
            return
        self.closing = True
        self._after_close = then
        self.tweens.to(self, "appear", 0.0, 0.16, out_cubic, on_done=self._finish_close)

    def _finish_close(self):
        self.app.pop(self)
        if self._after_close:
            self._after_close()

    @property
    def covers_below(self) -> bool:
        return self._settled is not None and not self.closing and self.appear >= 0.999

    def draw_backdrop(self, surf):
        if self.covers_below:
            surf.blit(self._settled, (0, 0))
            return
        a = int(255 * clamp(self.appear))
        if self.backdrop is not None:
            self.backdrop.set_alpha(a)
            surf.blit(self.backdrop, (0, 0))
        draw.dim(surf, int(130 * self.appear))

    def panel_rect(self, w, h) -> pygame.Rect:
        r = pygame.Rect(0, 0, w, h)
        r.center = (CENTER[0], CENTER[1] + int((1 - out_back(clamp(self.appear))) * 40))
        return r

    def draw_panel(self, surf, rect, accent=theme.CYAN):
        draw.shadow(surf, rect, theme.RADIUS_L, blur=28, offset=(0, 14), alpha=160)
        draw.round_rect(surf, rect, theme.SURFACE, theme.RADIUS_L, 1, theme.BORDER)
        bar = pygame.Rect(rect.x + 24, rect.y, rect.w - 48, 3)
        draw.round_rect(surf, bar, accent, 2)


class PauseOverlay(Overlay):
    def __init__(self, app, game):
        super().__init__(app)
        self.game = game
        info = game.info
        accent = info.color
        # Games may add up to two entries of their own, e.g. ("Level select", "grid", callback).
        extras = [tuple(a) for a in (game.pause_actions() or [])][:2]
        self.panel_h = 470 + 56 * len(extras)
        w = 300
        x = CENTER[0] - w // 2
        y = CENTER[1] - self.panel_h // 2 + 165
        buttons = [Button((x, y, w, 52), "Resume", self.resume_game, "primary", "play", accent)]
        y += 62
        rows = [("Restart", "restart", game.restart)] + extras + [
            ("How to play", "help", None), ("Settings", "settings", None), ("Quit to menu", "home", game.quit_to_menu)]
        for label, icon, fn in rows:
            if label == "How to play":
                action = self.show_help
            elif label == "Settings":
                action = self.show_settings
            else:
                action = self._closer(fn)
            buttons.append(Button((x, y, w, 48), label, action, icon=icon, accent=accent))
            y += 56
        self.ui = UI(app, buttons)

    def _closer(self, fn):
        return lambda: self.close(fn)

    def enter(self):
        super().enter()
        self.app.audio.play("open")

    def resume_game(self):
        self.close()

    def show_help(self):
        self.app.push(HelpOverlay(self.app, self.game.info, blur=False))

    def show_settings(self):
        from .settings import SettingsOverlay

        self.app.push(SettingsOverlay(self.app))

    def update(self, dt):
        super().update(dt)
        if self.closing:
            return
        if self.input.pressed("back") or self.input.pressed("pause"):
            self.input.consume()
            self.app.audio.play("back")
            self.close()
            return
        self.ui.update(dt)

    def draw(self, surf):
        self.draw_backdrop(surf)
        rect = self.panel_rect(380, self.panel_h)
        surf_alpha = clamp(self.appear)
        self.draw_panel(surf, rect, self.game.info.color)
        draw_vtext(surf, "PAUSED", (rect.centerx, rect.y + 52), 34, theme.TEXT, anchor="center", weight=1.15,
                   glow=self.game.info.color, glow_strength=0.5)
        draw_vtext(surf, self.game.info.title.upper(), (rect.centerx, rect.y + 92), 13, theme.TEXT_DIM, anchor="center")
        offset = rect.y - (CENTER[1] - self.panel_h // 2)
        for w in self.ui.widgets:
            w.rect.y += offset
        self.ui.draw(surf)
        for w in self.ui.widgets:
            w.rect.y -= offset
        if surf_alpha < 1:
            pass


class ResultsOverlay(Overlay):
    def __init__(self, app, game, score, won=False, title="Game Over", subtitle="", stats=None, new_best=False,
                 best=None, next_action=None, next_label="Next"):
        super().__init__(app)
        self.game = game
        self.info = game.info
        self.mode = getattr(game, "mode", None)
        self.score = score
        self.won = won
        self.title = title
        self.subtitle = subtitle
        self.stats = stats or []
        self.new_best = new_best
        self.best_value = best
        self.shown_score = 0.0
        self.count_t = 0.0
        self.particles = Particles(app.settings["particles"])
        self.celebrated = False
        accent = self.info.color
        w = 220
        buttons = []
        if next_action:
            buttons.append(Button((0, 0, w, 54), next_label, lambda: self.close(next_action), "primary", "forward", accent))
            buttons.append(Button((0, 0, w, 54), "Retry", lambda: self.close(game.restart), icon="restart", accent=accent))
        else:
            buttons.append(Button((0, 0, w, 54), "Play again", lambda: self.close(game.restart), "primary", "restart", accent))
        buttons.append(Button((0, 0, w if len(buttons) < 2 else 150, 54), "Menu", lambda: self.close(game.quit_to_menu),
                              icon="home", accent=accent))
        total = sum(b.rect.w for b in buttons) + 16 * (len(buttons) - 1)
        x = CENTER[0] - total // 2
        for b in buttons:
            b.rect.topleft = (x, 0)
            x += b.rect.w + 16
        self.ui = UI(app, buttons)

    def enter(self):
        super().enter()
        self.app.audio.play("win" if self.won else "lose", 0.8)

    def update(self, dt):
        super().update(dt)
        self.particles.update(dt)
        self.count_t += dt
        target = self.score if isinstance(self.score, int | float) else 0
        k = clamp((self.count_t - 0.25) / 0.9)
        self.shown_score = target * out_cubic(k)
        if k >= 1 and self.new_best and not self.celebrated:
            self.celebrated = True
            self.app.audio.play("powerup")
            for i in range(3):
                self.particles.emit(CENTER[0] + (i - 1) * 140, CENTER[1] - 70, 26, colors=theme.VIBRANT,
                                    speed=(120, 380), life=(0.6, 1.3), size=(3, 6), gravity=500, drag=1.0,
                                    kind="square", spin=(-400, 400))
        if self.closing:
            return
        if self.input.pressed("restart"):
            self.input.consume()
            self.close(self.game.restart)
            return
        if self.input.pressed("back"):
            self.input.consume()
            self.close(self.game.quit_to_menu)
            return
        self.ui.update(dt)

    def draw(self, surf):
        self.draw_backdrop(surf)
        has_stats = bool(self.stats)
        h = 440 + (64 if has_stats else 0) + (16 if self.subtitle else 0)
        rect = self.panel_rect(560, h)
        accent = theme.GREEN if self.won else self.info.color
        self.draw_panel(surf, rect, accent)
        y = rect.y + 56
        draw_vtext(surf, self.title.upper(), (rect.centerx, y), 38, theme.TEXT, anchor="center", weight=1.2,
                   glow=accent, glow_strength=0.55)
        if self.subtitle:
            y += 46
            draw_text(surf, self.subtitle, (rect.centerx, y), 16, theme.TEXT_DIM, anchor="center",
                      max_width=rect.w - 60)
            y += 40
        else:
            y += 70
        draw_vtext(surf, self.info.score_label.upper(), (rect.centerx, y), 13, theme.TEXT_DIM, anchor="center")
        y += 58
        if isinstance(self.score, int | float):
            shown = self.shown_score if isinstance(self.score, float) else int(round(self.shown_score))
            label = self.info.fmt(shown if self.count_t < 1.2 else self.score, self.mode)
        else:
            label = str(self.score)
        draw_vtext(surf, label, (rect.centerx, y), 64, theme.WHITE, anchor="center", weight=1.2, glow=accent,
                   glow_strength=0.4)
        y += 62
        if self.new_best and self.celebrated:
            badge = pygame.Rect(0, 0, 150, 30)
            badge.center = (rect.centerx, y)
            pulse = 0.5 + 0.5 * math.sin(self.time * 6)
            draw.round_rect(surf, badge, theme.mix(theme.AMBER, theme.WHITE, 0.25 * pulse), 15)
            draw_vtext(surf, "NEW BEST!", badge.center, 14, theme.TEXT_DARK, anchor="center", weight=1.1)
        elif self.best_value is not None:
            draw_vtext(surf, f"BEST  {self.info.fmt(self.best_value, self.mode)}", (rect.centerx, y), 15, theme.TEXT_DIM,
                       anchor="center")
        y += 34
        if has_stats:
            n = len(self.stats[:4])
            cell = (rect.w - 80) // max(1, n)
            for i, (lab, val) in enumerate(self.stats[:4]):
                cx = rect.x + 40 + cell * i + cell // 2
                draw_vtext(surf, str(val), (cx, y + 10), 22, theme.TEXT, anchor="center", weight=1.0)
                draw_vtext(surf, str(lab).upper(), (cx, y + 36), 11, theme.TEXT_FAINT, anchor="center")
            y += 64
        for b in self.ui.widgets:
            b.rect.y = rect.bottom - 86
        self.ui.draw(surf)
        hint = "R RETRY   ·   ESC MENU" if self.input.last_device == "keyboard" else ""
        if self.input.last_device == "gamepad":
            hint = "A SELECT   ·   B MENU"
        if hint:
            draw_vtext(surf, hint, (rect.centerx, rect.bottom - 18), 11, theme.TEXT_FAINT, anchor="center")
        self.particles.draw(surf)


class HelpOverlay(Overlay):
    """How to play. Shown automatically the first time a game is opened."""

    def __init__(self, app, info, blur=True, start_prompt=False):
        self.blur = blur
        super().__init__(app)
        self.info = info
        self.start_prompt = start_prompt
        self.ui = UI(app, [Button((0, 0, 240, 52), "Let's play" if start_prompt else "Got it", self.close, "primary",
                                  "play" if start_prompt else "check", info.color)])
        self._layout()

    def _layout(self) -> None:
        """Size the panel so the whole description fits: widen it first, then tighten the control rows."""
        self.controls = self.info.controls[:8]
        n = len(self.controls)
        lh = int(font(16).get_linesize() * 1.4 / 1.15)
        for pitch in (46, 40):
            room = HEIGHT - 40 - 116 - 14 - pitch * n - 90
            fit = max(3, room // lh)
            for width in (620, 720, 820):
                lines = len(wrap(self.info.description, 16, width - 96))
                if lines <= fit:
                    break
            if lines <= fit:
                break
        self.pitch, self.panel_w, self.desc_lines = pitch, width, min(lines, fit)
        self.panel_h = min(HEIGHT - 40, 116 + self.desc_lines * lh + 14 + pitch * n + 90)

    def update(self, dt):
        super().update(dt)
        if self.closing:
            return
        if self.input.pressed("back") or (self.start_prompt and self.time > 0.3 and self.input.pressed("action")):
            self.input.consume()
            self.close()
            return
        self.ui.update(dt)

    def draw(self, surf):
        if self.blur:
            self.draw_backdrop(surf)
        else:
            draw.dim(surf, int(150 * self.appear))
        rect = self.panel_rect(self.panel_w, self.panel_h)
        self.draw_panel(surf, rect, self.info.color)
        draw_vtext(surf, "HOW TO PLAY", (rect.centerx, rect.y + 44), 14, self.info.color, anchor="center", weight=1.0)
        draw_vtext(surf, self.info.title.upper(), (rect.centerx, rect.y + 82), 32, theme.TEXT, anchor="center",
                   weight=1.15)
        used = draw_paragraph(surf, self.info.description, (rect.x + 48, rect.y + 116, rect.w - 96, 90), 16,
                              theme.TEXT_DIM, align="center", max_lines=self.desc_lines)
        y = rect.y + 130 + used
        for key, action in self.controls:
            row = pygame.Rect(rect.x + 48, y, rect.w - 96, self.pitch - 8)
            draw.round_rect(surf, row, theme.SURFACE_2, 10)
            kw = measure(key.upper(), 13, 1.0) + 24
            chip = pygame.Rect(row.right - kw - 8, row.centery - 13, kw, 26)
            draw.round_rect(surf, chip, theme.SURFACE_3, 8, 1, theme.BORDER)
            draw_vtext(surf, key.upper(), chip.center, 13, theme.TEXT, anchor="center", weight=1.0)
            draw_text(surf, action, (row.x + 16, row.centery), 15, theme.TEXT, anchor="midleft",
                      max_width=row.w - kw - 40)
            y += self.pitch
        btn = self.ui.widgets[0]
        btn.rect.midbottom = (rect.centerx, rect.bottom - 22)
        self.ui.draw(surf)


class ConfirmOverlay(Overlay):
    def __init__(self, app, title, message, on_yes, yes_label="Confirm", danger=True):
        super().__init__(app)
        self.title = title
        self.message = message
        self.ui = UI(app, [
            Button((0, 0, 170, 50), "Cancel", self.close, accent=theme.CYAN),
            Button((0, 0, 170, 50), yes_label, lambda: self.close(on_yes), "danger" if danger else "primary"),
        ])

    def update(self, dt):
        super().update(dt)
        if self.closing:
            return
        if self.input.pressed("back"):
            self.input.consume()
            self.close()
            return
        self.ui.update(dt)

    def draw(self, surf):
        self.draw_backdrop(surf)
        rect = self.panel_rect(480, 240)
        self.draw_panel(surf, rect, theme.RED)
        icons.draw_icon(surf, "info", (rect.centerx, rect.y + 44), 30, theme.AMBER)
        draw_vtext(surf, self.title.upper(), (rect.centerx, rect.y + 88), 22, theme.TEXT, anchor="center", weight=1.1)
        draw_paragraph(surf, self.message, (rect.x + 40, rect.y + 112, rect.w - 80, 50), 15, theme.TEXT_DIM,
                       align="center")
        a, b = self.ui.widgets
        a.rect.bottomright = (rect.centerx - 8, rect.bottom - 24)
        b.rect.bottomleft = (rect.centerx + 8, rect.bottom - 24)
        self.ui.draw(surf)


class Toast:
    """Small notification pill at the top of the screen."""

    def __init__(self):
        self.items: list[list] = []

    def show(self, txt, color=theme.CYAN, icon=None, duration=2.2):
        # Repeating a message that is still on screen just keeps it up longer.
        for it in self.items:
            if it[0] == txt:
                it[3] = max(it[3], duration)
                return
        self.items.append([txt, color, icon, duration, duration, 0.0])
        del self.items[:-3]  # never more than three at once

    def update(self, dt):
        for it in self.items:
            it[3] -= dt
            it[5] = damp(it[5], 1.0 if it[3] > 0.3 else 0.0, 12, dt)
        self.items = [it for it in self.items if it[3] > 0]

    def draw(self, surf):
        y = 24
        for txt, color, icon, _left, _total, a in self.items:
            label = txt.upper()
            w = measure(label, 14, 1.0) + (64 if icon else 40)
            rect = pygame.Rect(0, 0, w, 42)
            rect.midtop = (WIDTH // 2, int(y - (1 - a) * 30))
            draw.shadow(surf, rect, 21, 14, (0, 6), int(120 * a))
            draw.round_rect(surf, rect, theme.SURFACE_2, 21, 1, color)
            x = rect.x + 20
            if icon:
                icons.draw_icon(surf, icon, (x + 10, rect.centery), 20, color)
                x += 28
            draw_vtext(surf, label, (x, rect.centery), 14, theme.TEXT, anchor="midleft", weight=1.0)
            y += 52

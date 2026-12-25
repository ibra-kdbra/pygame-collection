"""Overlays shared by all games: pause menu, results screen, how-to-play, confirm."""

from __future__ import annotations

import pygame

from ..config import CENTER, HEIGHT, WIDTH
from ..core.scene import Scene
from ..core.tween import clamp, damp, out_back, out_cubic
from ..gfx import draw, icons, theme
from ..gfx.particles import Particles
from ..gfx.text import draw_paragraph, draw_text, draw_vtext, ellipsize, fit_vtext, font, measure, text_width, wrap
from ..ui import UI, Button
from ..ui.hud import keycaps, keycaps_width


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
            snap = app.snapshot()
            self.backdrop = draw.blurred(snap, 14, 0.25)
            # Once fully shown, the blurred and dimmed frame is one opaque blit and the
            # frozen scene underneath no longer needs drawing at all.
            self._settled = self.backdrop.copy()
            self._settled.set_alpha(None)
            draw.dim(self._settled, 130)

    def enter(self):
        self.app.audio.play("ui_open")
        self.tweens.to(self, "appear", 1.0, 0.28, out_cubic)

    def close(self, then=None):
        if self.closing:
            return
        self.closing = True
        if then is None:                # a button that does something has its own sound
            self.app.audio.play("ui_close")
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

    def draw_panel(self, surf, rect, accent=None):
        draw.shadow(surf, rect, theme.RADIUS_L, blur=28, offset=(0, 14), alpha=150)
        draw.round_rect(surf, rect, theme.SURFACE, theme.RADIUS_L, 1, theme.mix(theme.SURFACE, theme.WHITE, 0.07))


class PauseOverlay(Overlay):
    role = "pause"
    WIDTH = 360
    TOP = 112        # first button, from the top of the panel

    def __init__(self, app, game):
        super().__init__(app)
        self.game = game
        # Games may add up to two entries of their own, e.g. ("Level select", "grid", callback).
        extras = [tuple(a) for a in (game.pause_actions() or [])][:2]
        rows = [("Restart", "restart", game.restart)] + extras + [
            ("How to play", "help", None), ("Settings", "settings", None), ("Quit to menu", "home", game.quit_to_menu)]
        self.panel_h = self.TOP + 50 + 14 + 54 * len(rows) + 22
        w = self.WIDTH - 56
        x = CENTER[0] - w // 2
        y = CENTER[1] - self.panel_h // 2 + self.TOP
        buttons = [Button((x, y, w, 50), "Resume", self.resume_game, "primary", "play")]
        y += 64
        for label, icon, fn in rows:
            if label == "How to play":
                action = self.show_help
            elif label == "Settings":
                action = self.show_settings
            else:
                action = self._closer(fn)
            buttons.append(Button((x, y, w, 46), label, action, icon=icon))
            y += 54
        self.ui = UI(app, buttons)

    def _closer(self, fn):
        return lambda: self.close(fn)

    def enter(self):
        super().enter()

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
            self.close()
            return
        self.ui.update(dt)

    def draw(self, surf):
        self.draw_backdrop(surf)
        rect = self.panel_rect(self.WIDTH, self.panel_h)
        self.draw_panel(surf, rect)
        draw_vtext(surf, "Paused", (rect.centerx, rect.y + 46), 24, theme.TEXT, anchor="center", weight=1.2)
        draw_text(surf, self.game.info.title, (rect.centerx, rect.y + 76), 14, theme.TEXT_FAINT, anchor="center")
        offset = rect.y - (CENTER[1] - self.panel_h // 2)
        for w in self.ui.widgets:
            w.rect.y += offset
        self.ui.draw(surf)
        for w in self.ui.widgets:
            w.rect.y -= offset


class ResultsOverlay(Overlay):
    role = "results"

    def __init__(self, app, game, score, won=False, title="Game over", subtitle="", stats=None, new_best=False,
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
        self.daily = getattr(game, "daily", None)
        self.trophies = list(app.progress.this_run)
        self.daily_best = None
        if self.daily is not None:
            entry = app.progress.day_entry(self.daily.key)
            self.daily_best = entry.get("best") if entry else None
        buttons = []
        if next_action:
            buttons.append(Button((0, 0, 188, 50), next_label, lambda: self.close(next_action), "primary", "forward"))
            buttons.append(Button((0, 0, 140, 50), "Retry", lambda: self.close(game.restart), icon="restart"))
        else:
            buttons.append(Button((0, 0, 210, 50), "Play again", lambda: self.close(game.restart), "primary", "restart"))
        buttons.append(Button((0, 0, 140 if len(buttons) > 1 else 160, 50), "Menu",
                              lambda: self.close(game.quit_to_menu), icon="home"))
        total = sum(b.rect.w for b in buttons) + 12 * (len(buttons) - 1)
        x = CENTER[0] - total // 2
        for b in buttons:
            b.rect.topleft = (x, 0)
            x += b.rect.w + 12
        self.ui = UI(app, buttons)

    def enter(self):
        super().enter()
        if not self.app.audio.just_told():              # most games have said how it ended already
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
            for i in range(2):
                self.particles.emit(CENTER[0] + (i * 2 - 1) * 120, CENTER[1] - 60, 16,
                                    colors=[theme.ACCENT, theme.AMBER, theme.TEXT], speed=(90, 300),
                                    life=(0.6, 1.2), size=(2.5, 4.5), gravity=520, drag=1.2, kind="square",
                                    spin=(-360, 360))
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
        h = 372 + (78 if has_stats else 0) + (26 if self.subtitle else 0) + (34 if self.trophies else 0)
        rect = self.panel_rect(520, h)
        self.draw_panel(surf, rect)
        y = rect.y + 40
        if self.daily is not None:
            draw_vtext(surf, f"DAILY CHALLENGE  ·  {self.info.title.upper()}", (rect.centerx, y), 10, theme.ACCENT,
                       anchor="center", weight=1.05)
        else:
            draw_vtext(surf, self.info.title.upper(), (rect.centerx, y), 10, theme.TEXT_FAINT, anchor="center",
                       weight=1.05)
        y += 36
        draw_vtext(surf, self.title, (rect.centerx, y), 28, theme.TEXT, anchor="center", weight=1.25)
        y += 32
        if self.subtitle:
            draw_text(surf, self.subtitle, (rect.centerx, y), 15, theme.TEXT_DIM, anchor="center",
                      max_width=rect.w - 64)
            y += 26
        # the score
        box = pygame.Rect(rect.x + 28, y + 6, rect.w - 56, 126)
        draw.round_rect(surf, box, theme.SURFACE_2, theme.RADIUS_M)
        draw_text(surf, getattr(self.game, "result_label", "") or self.info.score_label, (box.centerx, box.y + 24), 14, theme.TEXT_DIM, anchor="center")
        if isinstance(self.score, int | float):
            shown = self.shown_score if isinstance(self.score, float) else int(round(self.shown_score))
            label = self.info.fmt(shown if self.count_t < 1.2 else self.score, self.mode)
        else:
            label = str(self.score)
        label, size = fit_vtext(label, 40, box.w - 40, 20, 1.25)
        draw_vtext(surf, label, (box.centerx, box.y + 62), size, theme.TEXT, anchor="center", weight=1.25)
        by = box.bottom - 22
        if self.new_best and self.celebrated:
            bw = measure("NEW BEST", 10, 1.1) + 22
            badge = pygame.Rect(0, 0, bw, 22)
            badge.center = (box.centerx, by)
            draw.round_rect(surf, badge, theme.ACCENT, 11)
            draw_vtext(surf, "NEW BEST", badge.center, 10, theme.TEXT_DARK, anchor="center", weight=1.15)
        elif self.daily is not None and self.daily_best is not None:
            draw_text(surf, f"Today's best  {self.info.fmt(self.daily_best, self.mode)}", (box.centerx, by), 14,
                      theme.TEXT_FAINT, anchor="center")
        elif self.best_value is not None:
            draw_text(surf, f"Best  {self.info.fmt(self.best_value, self.mode)}", (box.centerx, by), 14,
                      theme.TEXT_FAINT, anchor="center")
        y = box.bottom + 18
        if self.trophies:
            if len(self.trophies) == 1:
                line = f"Trophy unlocked: {self.trophies[0][0]}"
            else:
                line = f"{len(self.trophies)} trophies unlocked: " + ", ".join(t for t, _ in self.trophies[:3])
            line = ellipsize(line, 14, rect.w - 100)
            w = text_width(line, 14) + 26
            x0 = rect.centerx - w // 2
            icons.draw_icon(surf, "trophy", (x0 + 8, y + 4), 16, theme.ACCENT)
            draw_text(surf, line, (x0 + 26, y + 4), 14, theme.TEXT_DIM, anchor="midleft")
            y += 34
        if has_stats:
            items = self.stats[:4]
            n = len(items)
            cell = (rect.w - 56) // max(1, n)
            for i, (lab, val) in enumerate(items):
                cx = rect.x + 28 + cell * i + cell // 2
                if i:
                    pygame.draw.line(surf, theme.LINE, (rect.x + 28 + cell * i, y + 4), (rect.x + 28 + cell * i, y + 50))
                vt, vs = fit_vtext(str(val), 18, cell - 16, 11, 1.1)
                draw_vtext(surf, vt, (cx, y + 18), vs, theme.TEXT, anchor="center", weight=1.1)
                draw_text(surf, str(lab), (cx, y + 42), 13, theme.TEXT_FAINT, anchor="center", max_width=cell - 12)
            y += 70
        for b in self.ui.widgets:
            b.rect.y = rect.bottom - 100
        self.ui.draw(surf)
        dev = self.input.last_device
        hints = [("R", "Retry"), ("Esc", "Menu")] if dev == "keyboard" else (
            [("A", "Select"), ("B", "Menu")] if dev == "gamepad" else [])
        if hints:
            keycaps(surf, hints, (rect.centerx - keycaps_width(hints) // 2, rect.bottom - 26))
        self.particles.draw(surf)


class HelpOverlay(Overlay):
    """How to play. Shown automatically the first time a game is opened."""

    role = "help"

    def __init__(self, app, info, blur=True, start_prompt=False):
        self.blur = blur
        super().__init__(app)
        self.info = info
        self.start_prompt = start_prompt
        self.ui = UI(app, [Button((0, 0, 220, 50), "Let's play" if start_prompt else "Got it", self.close, "primary",
                                  "play" if start_prompt else "check")])
        self._layout()

    def _layout(self) -> None:
        """Size the panel so the whole description fits: widen it first, then tighten the control rows."""
        self.controls = self.info.controls[:8]
        n = len(self.controls)
        lh = int(font(15).get_linesize() * 1.45 / 1.15)
        for pitch in (46, 40):
            room = HEIGHT - 40 - 116 - 14 - pitch * n - 90
            fit = max(3, room // lh)
            for width in (620, 720, 820):
                lines = len(wrap(self.info.description, 15, width - 96))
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
        self.draw_panel(surf, rect)
        draw_vtext(surf, "HOW TO PLAY", (rect.centerx, rect.y + 40), 10, theme.TEXT_FAINT, anchor="center", weight=1.05)
        title, tsize = fit_vtext(self.info.title, 26, rect.w - 96, 16, 1.25)
        draw_vtext(surf, title, (rect.centerx, rect.y + 76), tsize, theme.TEXT, anchor="center", weight=1.25)
        used = draw_paragraph(surf, self.info.description, (rect.x + 48, rect.y + 112, rect.w - 96, 90), 15,
                              theme.TEXT_DIM, line_height=1.45, align="center", max_lines=self.desc_lines)
        y = rect.y + 126 + used
        for i, (key, action) in enumerate(self.controls):
            row = pygame.Rect(rect.x + 48, y, rect.w - 96, self.pitch - 6)
            if i:
                pygame.draw.line(surf, theme.LINE, (row.x, row.y - 3), (row.right, row.y - 3))
            kt, ks = fit_vtext(key, 12, row.w // 2, 10, 1.05)
            kw = measure(kt, ks, 1.05) + 20
            chip = pygame.Rect(row.right - kw, row.centery - 13, kw, 26)
            draw.round_rect(surf, chip, theme.SURFACE_3, 7)
            draw_vtext(surf, kt, chip.center, ks, theme.TEXT, anchor="center", weight=1.05)
            draw_text(surf, action, (row.x, row.centery), 15, theme.TEXT, anchor="midleft",
                      max_width=row.w - kw - 24)
            y += self.pitch
        btn = self.ui.widgets[0]
        btn.rect.midbottom = (rect.centerx, rect.bottom - 22)
        self.ui.draw(surf)


class ConfirmOverlay(Overlay):
    role = "confirm"

    def __init__(self, app, title, message, on_yes, yes_label="Confirm", danger=True):
        super().__init__(app)
        self.title = title
        self.message = message
        self.ui = UI(app, [
            Button((0, 0, 160, 48), "Cancel", self.close),
            Button((0, 0, 160, 48), yes_label, lambda: self.close(on_yes), "danger" if danger else "primary"),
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
        rect = self.panel_rect(460, 220)
        self.draw_panel(surf, rect)
        draw_vtext(surf, self.title, (rect.centerx, rect.y + 48), 20, theme.TEXT, anchor="center", weight=1.2)
        draw_paragraph(surf, self.message, (rect.x + 40, rect.y + 76, rect.w - 80, 60), 15, theme.TEXT_DIM,
                       line_height=1.45, align="center")
        a, b = self.ui.widgets
        a.rect.bottomright = (rect.centerx - 6, rect.bottom - 24)
        b.rect.bottomleft = (rect.centerx + 6, rect.bottom - 24)
        self.ui.draw(surf)


class Toast:
    """Small notification pill at the top of the screen (two lines when it has a ``label``)."""

    def __init__(self):
        self.items: list[list] = []

    def show(self, txt, color=theme.ACCENT, icon=None, duration=2.2, label: str | None = None):
        # Repeating a message that is still on screen just keeps it up longer.
        for it in self.items:
            if it[0] == txt:
                it[3] = max(it[3], duration)
                return
        self.items.append([txt, color, icon, duration, duration, 0.0, label])
        del self.items[:-3]  # never more than three at once

    def update(self, dt):
        for it in self.items:
            it[3] -= dt
            it[5] = damp(it[5], 1.0 if it[3] > 0.3 else 0.0, 12, dt)
        self.items = [it for it in self.items if it[3] > 0]

    def draw(self, surf, corner: bool = False):
        """Short notices drop in at the top; trophies (labelled) rise from the bottom, clear of game scores.

        ``corner`` moves the trophies to the bottom-left, for screens whose buttons sit at the bottom centre.
        """
        y = 22
        y_low = HEIGHT - 22
        for txt, color, icon, _left, _total, a, label in self.items:
            h = 54 if label else 40
            w = max(text_width(txt, 14), measure(label, 9, 1.05) if label else 0) + (64 if icon else 36)
            rect = pygame.Rect(0, 0, w, h)
            if label:
                rect.midbottom = (24 + w // 2 if corner else WIDTH // 2, int(y_low + (1 - a) * 24))
                y_low -= h + 8
            else:
                rect.midtop = (WIDTH // 2, int(y - (1 - a) * 24))
                y += h + 8
            draw.shadow(surf, rect, 20, 14, (0, 6), int(110 * a))
            draw.round_rect(surf, rect, theme.SURFACE_3, h // 2)
            x = rect.x + 20
            if icon:
                icons.draw_icon(surf, icon, (x + 9, rect.centery), 20 if label else 18, color)
                x += 28
            if label:
                draw_vtext(surf, label, (x, rect.y + 17), 9, color, anchor="midleft", weight=1.1)
                draw_text(surf, txt, (x, rect.y + 35), 15, theme.TEXT, anchor="midleft")
            else:
                draw_text(surf, txt, (x, rect.centery), 14, theme.TEXT, anchor="midleft")

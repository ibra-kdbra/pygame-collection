"""The daily challenge screen: today's game, your best, your streak and the last two weeks."""

from __future__ import annotations

import datetime as _dt

import pygame

from ..core.progress import today
from ..games.base import by_id
from ..gfx import draw, icons, theme
from ..gfx.text import draw_text, draw_vtext, ellipsize, fit_vtext
from ..ui import UI, Button
from ..ui.hud import keycaps, keycaps_width
from .overlays import Overlay

W, H = 860, 548
PREVIEW = (392, 220)


def describe_day(day: _dt.date) -> str:
    return f"{day.strftime('%A')}, {day.day} {day.strftime('%B')}"


def time_to_midnight() -> str:
    now = _dt.datetime.now()
    tomorrow = _dt.datetime.combine(now.date() + _dt.timedelta(days=1), _dt.time())
    left = int((tomorrow - now).total_seconds())
    h, rem = divmod(left, 3600)
    return f"{h}h {rem // 60:02d}m" if h else f"{rem // 60}m"


class DailyOverlay(Overlay):
    role = "daily"

    def __init__(self, app):
        super().__init__(app)
        self.ch = app.progress.challenge()
        self.info = by_id(self.ch.game_id) if self.ch else None
        self.t = 0.0
        self._preview = pygame.Surface(PREVIEW)
        self._mask = draw.round_rect_surface(PREVIEW, theme.RADIUS_M, (255, 255, 255, 255))
        self._out = pygame.Surface(PREVIEW, pygame.SRCALPHA)
        played = bool(self.ch and app.progress.played_on(self.ch.day))
        self.play_btn = Button((0, 0, 236, 52), "Play again" if played else "Play challenge", self.play,
                               "primary", "play", size=16)
        self.close_btn = Button((0, 0, 132, 52), "Close", self.close, "secondary", "close")
        self.ui = UI(app, [self.play_btn, self.close_btn])
        self.ui.set_focus(self.play_btn)
        if self.info is None:
            self.play_btn.enabled = False

    def play(self):
        if self.info is None:
            return
        info, ch = self.info, self.ch

        def go():
            self.app.audio.play("ui_open")
            self.app.launch(info, ch.mode, daily=ch)

        self.close(go)

    def update(self, dt):
        super().update(dt)
        self.t += dt
        if self.closing:
            return
        if self.input.pressed("back"):
            self.input.consume()
            self.app.audio.play("ui_close")
            self.close()
            return
        self.ui.update(dt)

    # ------------------------------------------------------------------ drawing
    def _layout(self, rect: pygame.Rect):
        total = self.play_btn.rect.w + 12 + self.close_btn.rect.w
        x = rect.x + 40
        y = rect.bottom - 40 - 52
        self.play_btn.rect.topleft = (x, y)
        self.close_btn.rect.topleft = (x + self.play_btn.rect.w + 12, y)
        return total

    def draw(self, surf):
        self.draw_backdrop(surf)
        rect = self.panel_rect(W, H)
        self.draw_panel(surf, rect)
        self._layout(rect)
        x0 = rect.x + 40
        draw_vtext(surf, "DAILY CHALLENGE", (x0 + 2, rect.y + 44), 10, theme.ACCENT, weight=1.1, anchor="midleft")
        day = self.ch.day if self.ch else today()
        draw_vtext(surf, describe_day(day), (x0, rect.y + 74), 22, theme.TEXT, anchor="midleft", weight=1.2)
        draw_text(surf, f"New challenge in {time_to_midnight()}", (rect.right - 40, rect.y + 74), 13,
                  theme.TEXT_FAINT, anchor="midright")
        if self.info is None:
            draw_text(surf, "No game is in the daily rotation.", (x0, rect.y + 140), 15, theme.TEXT_DIM)
            self.ui.draw(surf)
            return
        self._draw_game(surf, pygame.Rect(x0, rect.y + 108, *PREVIEW))
        self._draw_stats(surf, pygame.Rect(x0 + PREVIEW[0] + 36, rect.y + 108, rect.right - 40 - (x0 + PREVIEW[0] + 36),
                                           300))
        self.ui.draw(surf)
        hints = [("Enter", "Play"), ("Esc", "Close")]
        if self.input.last_device in ("keyboard", "gamepad"):
            keycaps(surf, hints, (rect.right - 40 - keycaps_width(hints), rect.bottom - 40 - 26))

    def _draw_game(self, surf, box: pygame.Rect):
        info = self.info
        self._preview.fill(theme.BG_2)
        if info.thumbnail:
            try:
                info.thumbnail(self._preview, self.t)
            except Exception:   # a broken preview must not take the screen down
                self._preview.fill(theme.BG_2)
        out = self._out
        out.fill((0, 0, 0, 0))
        out.blit(self._preview, (0, 0))
        out.blit(self._mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        surf.blit(out, box.topleft)
        y = box.bottom + 30
        title, size = fit_vtext(info.title, 20, box.w, 14, 1.2)
        draw_vtext(surf, title, (box.x, y), size, theme.TEXT, anchor="midleft", weight=1.2)
        cat = theme.CATEGORIES.get(info.category, ("", theme.TEXT_DIM))
        bits = [cat[0]] + ([self.ch.mode] if self.ch.mode else [])
        draw.circle(surf, cat[1], (box.x + 4, y + 28), 4)
        draw_text(surf, "  ·  ".join(bits), (box.x + 14, y + 28), 14, theme.TEXT_DIM, anchor="midleft")
        draw_text(surf, ellipsize(info.tagline, 14, box.w), (box.x, y + 52), 14, theme.TEXT_FAINT,
                  anchor="midleft")

    def _draw_stats(self, surf, area: pygame.Rect):
        prog = self.app.progress
        info = self.info
        entry = prog.day_entry(self.ch.key)
        if entry and entry.get("game") != self.ch.game_id:
            entry = None
        # today's best
        tile = pygame.Rect(area.x, area.y, area.w, 96)
        draw.round_rect(surf, tile, theme.SURFACE_2, theme.RADIUS_M)
        draw_vtext(surf, "TODAY'S BEST", (tile.x + 20, tile.y + 24), 10, theme.TEXT_FAINT, anchor="midleft",
                   weight=1.05)
        if entry and entry.get("best") is not None:
            value = info.fmt(entry["best"], self.ch.mode)
            vt, vs = fit_vtext(value, 30, tile.w - 40, 16, 1.25)
            draw_vtext(surf, vt, (tile.x + 20, tile.y + 62), vs, theme.TEXT, anchor="midleft", weight=1.25)
            runs = entry.get("runs", 0)
            draw_text(surf, f"{runs} run{'s' if runs != 1 else ''}", (tile.right - 20, tile.y + 62), 13,
                      theme.TEXT_FAINT, anchor="midright")
        else:
            draw_text(surf, "Not played yet", (tile.x + 20, tile.y + 62), 17, theme.TEXT_DIM, anchor="midleft")
        # streaks
        current, longest = prog.streak(self.ch.day)
        half = (area.w - 12) // 2
        for i, (label, value) in enumerate((("STREAK", current), ("LONGEST", longest))):
            r = pygame.Rect(area.x + i * (half + 12), tile.bottom + 12, half, 84)
            draw.round_rect(surf, r, theme.SURFACE_2, theme.RADIUS_M)
            draw_vtext(surf, label, (r.x + 18, r.y + 24), 10, theme.TEXT_FAINT, anchor="midleft", weight=1.05)
            lit = i == 0 and current > 0
            if lit:
                icons.draw_icon(surf, "flame", (r.x + 28, r.y + 56), 22, theme.ACCENT)
            draw_vtext(surf, f"{value} day{'s' if value != 1 else ''}", (r.x + (46 if lit else 18), r.y + 56), 18,
                       theme.TEXT if value else theme.TEXT_DIM, anchor="midleft", weight=1.2)
        # the last two weeks
        y = tile.bottom + 12 + 84 + 34
        draw_vtext(surf, "LAST 14 DAYS", (area.x + 2, y), 10, theme.TEXT_FAINT, anchor="midleft", weight=1.05)
        y += 30
        step = area.w / 14
        for i in range(14):
            d = self.ch.day - _dt.timedelta(days=13 - i)
            cx = int(area.x + step * i + step / 2)
            played = prog.played_on(d)
            is_today = i == 13
            if played:
                draw.circle(surf, theme.ACCENT, (cx, y), 8)
            else:
                draw.circle(surf, theme.SURFACE_3, (cx, y), 8)
            if is_today:
                pygame.draw.circle(surf, theme.FOCUS, (cx, y), 12, 2)
            draw_text(surf, d.strftime("%a")[0], (cx, y + 24), 12, theme.TEXT_DIM if is_today else theme.TEXT_FAINT,
                      anchor="center")
        draw_text(surf, "Every player gets the same game, mode and seed today.", (area.x, y + 58), 13,
                  theme.TEXT_FAINT, anchor="midleft")

"""Profile: play statistics, recent records and the trophy cabinet."""

from __future__ import annotations

import datetime as _dt

import pygame

from ..core.progress import META_ID, meta_achievements
from ..core.tween import damp
from ..games.base import by_id, discover
from ..gfx import draw, icons, theme
from ..gfx.text import draw_text, draw_vtext, ellipsize, fit_vtext, text_width
from ..ui import hud
from ..ui.hud import keycaps, keycaps_width
from .overlays import Overlay

W, H = 1000, 640
PAD = 40
TABS = ("Overview", "Trophies")
CARD_H = 64
CARD_GAP = 10
HEAD_H = 48


def fmt_duration(seconds: float) -> str:
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    return f"{seconds // 3600}h {seconds % 3600 // 60:02d}m"


def fmt_date(ts: int) -> str:
    d = _dt.datetime.fromtimestamp(ts)
    return f"{d.day} {d.strftime('%b')}"


class ProfileOverlay(Overlay):
    role = "profile"

    def __init__(self, app, tab: int = 0):
        super().__init__(app)
        self.tab = tab
        self.tab_x = 0.0
        self.tab_w = 0.0
        self._tab_rects: list[pygame.Rect] = []
        self.scroll = 0.0
        self.scroll_target = 0.0
        self.games = discover()
        self._layout = None

    # ------------------------------------------------------------------ data
    def _stats(self):
        st = self.app.storage
        played = [g for g in self.games if st.plays(g.id) > 0]
        total_time = 0.0
        runs = 0
        rows = []
        for g in self.games:
            e = st.game(g.id)
            t = e.get("time", 0)
            t = float(t) if isinstance(t, int | float) and not isinstance(t, bool) else 0.0
            r = e.get("runs", 0)
            r = r if isinstance(r, int) and not isinstance(r, bool) else 0
            total_time += t
            runs += r
            if t > 0:
                rows.append((t, st.plays(g.id), g))
        rows.sort(key=lambda x: -x[0])
        return played, total_time, runs, rows[:5]

    def _trophy_layout(self, width: int):
        """Sections (collection first, then each game) as positioned headers and cards."""
        items = []
        y = 0
        col_w = (width - CARD_GAP) // 2
        sections = [(None, meta_achievements())] + [(g, g.achievements) for g in self.games if g.achievements]
        for info, achs in sections:
            items.append(("head", info, achs, 0, y))
            y += HEAD_H
            for i, a in enumerate(achs):
                col, row = i % 2, i // 2
                items.append(("card", info, a, col * (col_w + CARD_GAP), y + row * (CARD_H + CARD_GAP)))
            rows = (len(achs) + 1) // 2
            y += rows * (CARD_H + CARD_GAP) + 18
        return items, y, col_w

    # ------------------------------------------------------------------ input
    def update(self, dt):
        super().update(dt)
        if self.closing:
            return
        inp = self.input
        if inp.pressed("back"):
            inp.consume()
            self.app.audio.play("ui_close")
            self.close()
            return
        if inp.pressed("tab_prev") or inp.key_pressed(pygame.K_LEFT):
            self._set_tab(self.tab - 1)
        if inp.pressed("tab_next") or inp.key_pressed(pygame.K_RIGHT):
            self._set_tab(self.tab + 1)
        if inp.clicked(1):
            for i, r in enumerate(self._tab_rects):
                if r.collidepoint(inp.mouse_pos):
                    self._set_tab(i)
                    inp.consume()
        if self.tab == 1:
            step = 0
            if inp.nav("down"):
                step = 1
            elif inp.nav("up"):
                step = -1
            self.scroll_target += step * (CARD_H + CARD_GAP) - inp.wheel * 70
            self._clamp()
        self.scroll = damp(self.scroll, self.scroll_target, 14, dt)
        if self._tab_rects:
            cur = self._tab_rects[self.tab]
            self.tab_x = damp(self.tab_x, cur.x + 6, 18, dt)
            self.tab_w = damp(self.tab_w, cur.w - 12, 18, dt)

    def _set_tab(self, index: int):
        index %= len(TABS)
        if index != self.tab:
            self.tab = index
            self.scroll = self.scroll_target = 0.0
            self.app.audio.play("ui_switch")

    def _view_rect(self, rect: pygame.Rect) -> pygame.Rect:
        return pygame.Rect(rect.x + PAD, rect.y + 182, rect.w - PAD * 2, rect.h - 182 - 56)

    def _clamp(self):
        if self._layout is None:
            return
        _items, total, _cw, view_h = self._layout
        self.scroll_target = max(0.0, min(self.scroll_target, max(0.0, total - view_h)))

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        self.draw_backdrop(surf)
        rect = self.panel_rect(W, H)
        self.draw_panel(surf, rect)
        x0 = rect.x + PAD
        draw_vtext(surf, "Profile", (x0, rect.y + 52), 24, theme.TEXT, anchor="midleft", weight=1.2)
        got, total = self.app.progress.count(), self.app.progress.total()
        icons.draw_icon(surf, "trophy", (rect.right - PAD - text_width(f"{got} of {total} trophies", 14) - 16,
                                         rect.y + 52), 18, theme.ACCENT)
        draw_text(surf, f"{got} of {total} trophies", (rect.right - PAD, rect.y + 52), 14, theme.TEXT_DIM,
                  anchor="midright")
        # tabs
        self._tab_rects = []
        tx = x0
        ty = rect.y + 104
        for i, label in enumerate(TABS):
            w = text_width(label, 16, True) + 24
            r = pygame.Rect(tx - 12, ty - 18, w, 36)
            self._tab_rects.append(r)
            hover = r.collidepoint(self.input.mouse_pos) and self.input.last_device == "mouse"
            fg = theme.TEXT if i == self.tab else (theme.TEXT_DIM if hover else theme.TEXT_FAINT)
            draw_text(surf, label, (tx, ty), 16, fg, anchor="midleft", bold=True)
            tx += w + 16
        if self.tab_w <= 0:
            cur = self._tab_rects[self.tab]
            self.tab_x, self.tab_w = cur.x + 6, cur.w - 12
        line_y = ty + 24
        pygame.draw.line(surf, theme.LINE, (x0, line_y), (rect.right - PAD, line_y))
        draw.round_rect(surf, pygame.Rect(round(self.tab_x), line_y - 1, max(4, round(self.tab_w)), 3), theme.ACCENT, 1)
        if self.tab == 0:
            self._draw_overview(surf, rect)
        else:
            self._draw_trophies(surf, rect)
        hints = [("Q E", "Tabs"), ("Esc", "Close")] if self.tab == 0 else [("Q E", "Tabs"), ("Up Down", "Scroll"),
                                                                           ("Esc", "Close")]
        if self.input.last_device in ("keyboard", "gamepad"):
            keycaps(surf, hints, (rect.right - PAD - keycaps_width(hints), rect.bottom - 34))

    def _draw_overview(self, surf, rect):
        x0 = rect.x + PAD
        played, total_time, runs, top = self._stats()
        current, longest = self.app.progress.streak()
        tiles = [("TIME PLAYED", fmt_duration(total_time)), ("GAMES PLAYED", f"{len(played)} / {len(self.games)}"),
                 ("RUNS", f"{runs:,}"), ("TROPHIES", f"{self.app.progress.count()}"),
                 ("DAILY STREAK", f"{current} day{'s' if current != 1 else ''}")]
        n = len(tiles)
        w = (rect.w - PAD * 2 - 12 * (n - 1)) // n
        y = rect.y + 160
        for i, (label, value) in enumerate(tiles):
            hud.stat(surf, pygame.Rect(x0 + i * (w + 12), y, w, 78), label, value, theme.TEXT, 22, theme.SURFACE_2)
        y += 78 + 40
        col_w = (rect.w - PAD * 2 - 40) // 2
        # most played
        draw_vtext(surf, "MOST PLAYED", (x0 + 2, y), 10, theme.TEXT_FAINT, anchor="midleft", weight=1.05)
        ly = y + 26
        if not top:
            draw_text(surf, "Play a few games and they will show up here.", (x0, ly + 16), 14, theme.TEXT_DIM,
                      anchor="midleft")
        for t, plays, g in top:
            r = pygame.Rect(x0, ly, col_w, 46)
            draw.round_rect(surf, r, theme.SURFACE_2, theme.RADIUS_S)
            cat = theme.CATEGORIES.get(g.category, ("", theme.TEXT_DIM))
            draw.circle(surf, cat[1], (r.x + 18, r.centery), 4)
            draw_text(surf, ellipsize(g.title, 15, col_w - 200), (r.x + 32, r.centery), 15, theme.TEXT,
                      anchor="midleft")
            draw_text(surf, f"{plays} play{'s' if plays != 1 else ''}", (r.right - 96, r.centery), 13,
                      theme.TEXT_FAINT, anchor="midright")
            draw_text(surf, fmt_duration(t), (r.right - 16, r.centery), 14, theme.TEXT_DIM, anchor="midright")
            ly += 54
        # recent bests
        rx = x0 + col_w + 40
        draw_vtext(surf, "RECENT BESTS", (rx + 2, y), 10, theme.TEXT_FAINT, anchor="midleft", weight=1.05)
        ly = y + 26
        recent = self.app.progress.recent_bests()[:5]
        if not recent:
            draw_text(surf, "New personal bests will be listed here.", (rx, ly + 16), 14, theme.TEXT_DIM,
                      anchor="midleft")
        for gid, mode, score, ts in recent:
            g = by_id(gid)
            if g is None:
                continue
            r = pygame.Rect(rx, ly, col_w, 46)
            draw.round_rect(surf, r, theme.SURFACE_2, theme.RADIUS_S)
            name = g.title + (f"  ·  {mode}" if mode else "")
            draw_text(surf, ellipsize(name, 15, col_w - 190), (r.x + 16, r.centery), 15, theme.TEXT,
                      anchor="midleft")
            value = g.fmt(score, mode) if isinstance(score, int | float) else str(score)
            vt, vs = fit_vtext(value, 15, 110, 10, 1.15)
            draw_vtext(surf, vt, (r.right - 70, r.centery), vs, theme.TEXT, anchor="midright", weight=1.15)
            if isinstance(ts, int):
                draw_text(surf, fmt_date(ts), (r.right - 16, r.centery), 13, theme.TEXT_FAINT, anchor="midright")
            ly += 54

    def _draw_trophies(self, surf, rect):
        view = self._view_rect(rect)
        got, total = self.app.progress.count(), self.app.progress.total()
        y = rect.y + 152
        draw_text(surf, f"{got} of {total} earned", (view.x, y), 14, theme.TEXT_DIM, anchor="midleft")
        hud.bar(surf, pygame.Rect(view.x + 150, y - 3, view.w - 150, 6), got / max(1, total))
        if self._layout is None or self._layout[3] != view.h:
            items, height, col_w = self._trophy_layout(view.w)
            self._layout = (items, height, col_w, view.h)
        items, height, col_w, _vh = self._layout
        clip = surf.get_clip()
        surf.set_clip(view)
        oy = view.y - round(self.scroll)
        for kind, info, data, x, iy in items:
            top = oy + iy
            if top > view.bottom or top + (HEAD_H if kind == "head" else CARD_H) < view.y:
                continue
            gid = info.id if info is not None else META_ID
            earned = self.app.progress.earned(gid)
            if kind == "head":
                title = info.title if info is not None else "Arcadium"
                draw_vtext(surf, title, (view.x + x, top + 22), 16, theme.TEXT, anchor="midleft", weight=1.2)
                n = sum(1 for a in data if a.id in earned)
                draw_text(surf, f"{n} of {len(data)}", (view.right, top + 22), 13, theme.TEXT_FAINT,
                          anchor="midright")
            else:
                self._card(surf, pygame.Rect(view.x + x, top, col_w, CARD_H), data, earned.get(data.id))
        surf.set_clip(clip)
        # scrollbar
        if height > view.h:
            frac = view.h / height
            bh = max(30, int(view.h * frac))
            by = view.y + int((view.h - bh) * (self.scroll / max(1, height - view.h)))
            draw.round_rect(surf, pygame.Rect(view.right + 14, by, 4, bh), theme.SURFACE_3, 2)

    def _card(self, surf, r: pygame.Rect, ach, when):
        earned = when is not None
        draw.round_rect(surf, r, theme.SURFACE_2 if earned else theme.mix(theme.SURFACE, theme.SURFACE_2, 0.5),
                        theme.RADIUS_S)
        c = (r.x + 32, r.centery)
        if earned:
            draw.circle(surf, theme.ACCENT, c, 18)
            icons.draw_icon(surf, "trophy", c, 20, theme.TEXT_DARK)
        else:
            draw.circle(surf, theme.SURFACE_3, c, 18)
            icons.draw_icon(surf, "lock", c, 16, theme.TEXT_FAINT)
        hidden = ach.secret and not earned
        title = "Hidden trophy" if hidden else ach.title
        desc = "Keep playing to discover it." if hidden else ach.description
        tx = r.x + 64
        right = r.right - (70 if earned else 16)
        draw_text(surf, ellipsize(title, 15, right - tx, True), (tx, r.y + 22), 15,
                  theme.TEXT if earned else theme.TEXT_DIM, anchor="midleft", bold=True)
        draw_text(surf, ellipsize(desc, 13, right - tx), (tx, r.y + 44), 13, theme.TEXT_FAINT, anchor="midleft")
        if earned:
            draw_text(surf, fmt_date(when), (r.right - 16, r.y + 22), 12, theme.TEXT_FAINT, anchor="midright")

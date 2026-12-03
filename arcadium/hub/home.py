"""The launcher: category tabs, searchable game grid and a live detail panel.

Navigation
----------
* Arrows / WASD / d-pad / stick: move through the grid
* Enter / A / click the selected card: play
* Q / E / LB / RB: switch category      * F / Y: favourite
* M / X: change mode                     * / or Ctrl+F: search
* O / Start: settings                    * Esc: clear search / quit
"""

from __future__ import annotations

import math
from collections import OrderedDict

import pygame

from ..config import HEIGHT, IS_WEB, WIDTH
from ..core.scene import Scene
from ..core.tween import clamp, damp, out_cubic
from ..games.base import GameInfo, discover
from ..gfx import draw, icons, theme
from ..gfx.fx import Backdrop
from ..gfx.text import draw_paragraph, draw_text, draw_vtext, fit_vtext, measure, text_width
from ..ui import UI, Button, Choice, IconButton

GRID = pygame.Rect(40, 160, 760, 528)
DETAIL = pygame.Rect(828, 104, 412, 584)
COLS = 4
CARD_PAD = 40   # room around a cached card for its shadow and selection ring
CARD_W, CARD_H, GAP = 178, 168, 16
THUMB_H = 112
ROW_H = CARD_H + GAP

TABS = [("all", "All", theme.CYAN)] + [(k, v[0], v[1]) for k, v in
                                       ((c, theme.CATEGORIES[c]) for c in theme.CATEGORY_ORDER)] + [
    ("fav", "Favorites", theme.PINK)]


def render_thumbnail(info: GameInfo, size, t: float) -> pygame.Surface:
    surf = pygame.Surface(size)
    surf.fill(theme.BG_2)
    if info.thumbnail:
        try:
            info.thumbnail(surf, t)
        except Exception:
            _placeholder(surf, info)
    else:
        _placeholder(surf, info)
    return surf


def _placeholder(surf, info):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), theme.shade(info.color, 0.35), theme.BG), (0, 0))
    icons.draw_icon(surf, "joystick", (w // 2, h // 2), int(h * 0.45), theme.shade(info.color, 1.1))


def rounded(surf: pygame.Surface, radius: int, top_only: bool = False) -> pygame.Surface:
    w, h = surf.get_size()
    out = pygame.Surface((w, h), pygame.SRCALPHA)
    out.blit(surf, (0, 0))
    mask = draw.round_rect_surface((w, h + (radius if top_only else 0)), radius, (255, 255, 255, 255))
    out.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return out


def _edge_fade(width: int, bottom: bool, height: int = 18) -> pygame.Surface:
    """Dark gradient strip that suggests cards continue past a scroll edge."""
    s = pygame.Surface((width, height), pygame.SRCALPHA)
    for y in range(height):
        k = (y + 1) / height if bottom else 1 - y / height
        s.fill((*theme.BG, int(150 * k * k)), (0, y, width, 1))
    return s


def fmt_time(seconds: float) -> str:
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    return f"{seconds // 3600}h {seconds % 3600 // 60}m"


class HomeScene(Scene):
    music = "menu"

    def __init__(self, app):
        super().__init__(app)
        self.games = discover()
        self.backdrop = Backdrop(seed=4)
        self.tab = 0
        self.tab_x = 0.0
        self.tab_w = 0.0
        self.query = ""
        self.searching = False
        self.filtered: list[GameInfo] = list(self.games)
        self.sel = 0
        self.scroll = 0.0
        self.scroll_target = 0.0
        self.grid_anim = 1.0
        self.detail_anim = 1.0
        self.card_hover = [0.0] * len(self.games)
        self.hover_index = -1
        self._thumbs: dict[str, pygame.Surface] = {}
        self._cards: OrderedDict = OrderedDict()
        self._tab_rects: list[pygame.Rect] = []
        self.preview = pygame.Surface((DETAIL.w - 32, 178))
        self._preview_mask = draw.round_rect_surface(self.preview.get_size(), 14, (255, 255, 255, 255))
        self._preview_out = pygame.Surface(self.preview.get_size(), pygame.SRCALPHA)
        self.search_rect = pygame.Rect(DETAIL.x, 26, DETAIL.w - 64, 42)

        self.play_btn = Button((DETAIL.x + 20, DETAIL.bottom - 76, DETAIL.w - 104, 56), "Play", self.play, "primary",
                               "play", size=22)
        self.fav_btn = IconButton((DETAIL.right - 48, DETAIL.bottom - 48), "heart_outline", self.toggle_fav, 26,
                                  accent=theme.PINK, active_icon="heart", active_color=theme.PINK)
        self.mode_choice = Choice((DETAIL.x + 20, DETAIL.bottom - 136, DETAIL.w - 40, 48), "Mode", ["-"], 0,
                                  self.set_mode)
        self.gear = IconButton((WIDTH - 46, 47), "settings", self.open_settings, 22, tooltip="Settings")
        self.ui = UI(app, [self.play_btn, self.fav_btn, self.mode_choice, self.gear])
        self._layout_tabs()
        self._apply_filter(keep=None)
        self._sync_detail()

    # ------------------------------------------------------------------ data
    def _layout_tabs(self):
        x = GRID.x
        self._tab_rects = []
        for i, (_key, label, _color) in enumerate(TABS):
            if label == "Favorites":
                w = 52
            else:
                w = measure(label.upper(), 14, 1.0) + 32
            self._tab_rects.append(pygame.Rect(x, 108, w, 36))
            x += w + 8
            if i == 0:
                self.tab_x, self.tab_w = self._tab_rects[0].x, self._tab_rects[0].w

    def _apply_filter(self, keep: str | None = None):
        key = TABS[self.tab][0]
        store = self.app.storage
        q = self.query.strip().lower()
        items = []
        for g in self.games:
            if key == "fav" and not store.is_favorite(g.id):
                continue
            if key not in ("all", "fav") and g.category != key:
                continue
            if q and q not in g.title.lower() and q not in g.tagline.lower() and q not in g.category:
                continue
            items.append(g)
        self.filtered = items
        if keep:
            ids = [g.id for g in items]
            self.sel = ids.index(keep) if keep in ids else 0
        else:
            self.sel = 0
        self.sel = min(self.sel, max(0, len(items) - 1))
        self.grid_anim = 0.0
        self.tweens.to(self, "grid_anim", 1.0, 0.45, out_cubic)
        self._ensure_visible(instant=True)
        self._sync_detail()

    @property
    def current(self) -> GameInfo | None:
        return self.filtered[self.sel] if self.filtered else None

    def select(self, game_id: str):
        self.tab = 0
        self.query = ""
        self._apply_filter(keep=game_id)

    def _sync_detail(self):
        g = self.current
        self.detail_anim = 0.0
        self.tweens.to(self, "detail_anim", 1.0, 0.3, out_cubic)
        if g is None:
            self.play_btn.enabled = False
            self.mode_choice.visible = False
            self.fav_btn.visible = False
            return
        self.play_btn.enabled = True
        self.play_btn.accent = g.color
        self.fav_btn.visible = True
        self.fav_btn.active = self.app.storage.is_favorite(g.id)
        if g.modes:
            self.mode_choice.visible = True
            self.mode_choice.options = list(g.modes)
            self.mode_choice.accent = g.color
            saved = self.app.storage.game(g.id).get("mode")
            self.mode_choice.index = g.modes.index(saved) if saved in g.modes else g.default_mode
        else:
            self.mode_choice.visible = False

    def _card_surface(self, g: GameInfo, hq: float, selected: bool) -> pygame.Surface:
        """Whole card (shadow, body, thumbnail, labels, ring) as one surface.

        Resting cards are cached, so a full grid costs one blit per card;
        only cards mid hover-animation are composed fresh.
        """
        store = self.app.storage
        mode = store.game(g.id).get("mode") if g.modes else None
        best = store.best(g.id, mode)
        badge = g.fmt(best, mode) if best is not None else ("NEW" if store.plays(g.id) == 0 else "")
        key = (g.id, hq, selected, store.is_favorite(g.id), badge)
        resting = hq in (0.0, 1.0)
        if resting:
            hit = self._cards.get(key)
            if hit is not None:
                self._cards.move_to_end(key)
                return hit
        surf = pygame.Surface((CARD_W + CARD_PAD * 2, CARD_H + CARD_PAD * 2), pygame.SRCALPHA)
        body = pygame.Rect(CARD_PAD, CARD_PAD, CARD_W, CARD_H)
        lift = int(5 * hq)
        draw.shadow(surf, body, 16, blur=16, offset=(0, 8 + lift // 2), alpha=int(70 + 60 * hq))
        draw.round_rect(surf, body, theme.mix(theme.SURFACE, theme.SURFACE_2, hq), 16, 1,
                        theme.mix(theme.BORDER, g.color, 0.9 if selected else 0.4 * hq))
        surf.blit(self._thumb(g), body.topleft)
        ty = body.y + THUMB_H + 13
        title, tsize = fit_vtext(g.card_title.upper(), 13, CARD_W - 28, 11, 1.0)
        draw_vtext(surf, title, (body.x + 14, ty), tsize, theme.TEXT, weight=1.0)
        cat_label, cat_color = theme.CATEGORIES.get(g.category, ("", theme.TEXT_DIM))
        ry = body.bottom - 17
        draw.circle(surf, cat_color, (body.x + 18, ry), 4)
        draw_vtext(surf, cat_label.upper(), (body.x + 28, ry), 12, theme.TEXT_DIM, anchor="midleft")
        if badge == "NEW":
            chip = pygame.Rect(body.right - 52, ry - 10, 40, 20)
            draw.round_rect(surf, chip, theme.shade(g.color, 0.4), 10)
            draw_vtext(surf, "NEW", chip.center, 12, theme.shade(g.color, 1.3), anchor="center", weight=1.0)
        elif badge:
            draw_vtext(surf, badge, (body.right - 14, ry), 12, theme.TEXT_DIM, anchor="midright")
        if store.is_favorite(g.id):
            draw.circle(surf, (*theme.BG, 200), (body.right - 20, body.y + 20), 14)
            icons.draw_icon(surf, "heart", (body.right - 20, body.y + 21), 16, theme.PINK)
        if selected:
            draw.outline_rect(surf, body.inflate(8, 8), (*g.color, 255), 20, 2)
        if resting:
            self._cards[key] = surf
            while len(self._cards) > 40:
                self._cards.popitem(last=False)
        return surf

    def _thumb(self, g: GameInfo) -> pygame.Surface:
        surf = self._thumbs.get(g.id)
        if surf is None:
            surf = rounded(render_thumbnail(g, (CARD_W, THUMB_H), 1.2), 14, top_only=True)
            self._thumbs[g.id] = surf
        return surf

    # ------------------------------------------------------------------ actions
    def play(self):
        g = self.current
        if g is None:
            return
        mode = g.modes[self.mode_choice.index] if g.modes else None
        self.app.audio.play("open")
        self.app.launch(g, mode)

    def toggle_fav(self):
        g = self.current
        if g is None:
            return
        on = self.app.storage.toggle_favorite(g.id)
        self.fav_btn.active = on
        self.app.toasts.show("Added to favorites" if on else "Removed from favorites", theme.PINK,
                             "heart" if on else "heart_outline", 1.4)
        if TABS[self.tab][0] == "fav":
            self._apply_filter(keep=g.id)

    def set_mode(self, index: int):
        g = self.current
        if g and g.modes:
            self.app.storage.game(g.id)["mode"] = g.modes[index]
            self.app.storage.mark_dirty()

    def open_settings(self):
        from .settings import SettingsOverlay

        self.app.push(SettingsOverlay(self.app))

    def set_tab(self, index: int):
        index %= len(TABS)
        if index == self.tab:
            return
        keep = self.current.id if self.current else None
        self.tab = index
        self.app.audio.play("swap")
        self._apply_filter(keep=keep)

    def move(self, dx: int, dy: int):
        n = len(self.filtered)
        if not n:
            return
        old = self.sel
        if dx:
            self.sel = max(0, min(n - 1, self.sel + dx))
        if dy:
            target = self.sel + dy * COLS
            if 0 <= target < n:
                self.sel = target
            elif dy > 0 and self.sel // COLS < (n - 1) // COLS:
                self.sel = n - 1
        if self.sel != old:
            self.app.audio.play("hover", cooldown=0.03)
            self._ensure_visible()
            self._sync_detail()

    def _ensure_visible(self, instant: bool = False):
        row = self.sel // COLS
        top = row * ROW_H
        bottom = top + CARD_H
        if top < self.scroll_target:
            self.scroll_target = top
        elif bottom > self.scroll_target + GRID.h:
            self.scroll_target = bottom - GRID.h + 4
        self._clamp_scroll()
        if instant:
            self.scroll = self.scroll_target

    def _max_scroll(self) -> float:
        rows = math.ceil(len(self.filtered) / COLS)
        return max(0, rows * ROW_H - GAP - GRID.h + 4)

    def _clamp_scroll(self):
        self.scroll_target = clamp(self.scroll_target, 0, self._max_scroll())

    def card_rect(self, i: int) -> pygame.Rect:
        col, row = i % COLS, i // COLS
        return pygame.Rect(GRID.x + col * (CARD_W + GAP), GRID.y + row * ROW_H - int(self.scroll), CARD_W, CARD_H)

    # ------------------------------------------------------------------ frame
    def resume(self):
        self._thumbs.clear()  # best scores may have changed
        self._cards.clear()
        self._apply_filter(keep=self.current.id if self.current else None)

    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        inp = self.input
        if self.searching:
            self._update_search(inp)
        else:
            if inp.pressed("tab_prev"):
                self.set_tab(self.tab - 1)
            if inp.pressed("tab_next"):
                self.set_tab(self.tab + 1)
            if inp.key_pressed(pygame.K_SLASH) or (inp.key_pressed(pygame.K_f) and inp.key_held(pygame.K_LCTRL)):
                self.searching = True
                self.app.audio.play("open")
                inp.consume()
            elif inp.key_pressed(pygame.K_f) or inp.pressed("action3"):
                self.toggle_fav()
            elif inp.key_pressed(pygame.K_m) or (inp.pressed("action2") and not inp.key_pressed(pygame.K_LSHIFT)):
                if self.mode_choice.visible:
                    self.mode_choice.adjust(self.ui, 1)
            elif inp.key_pressed(pygame.K_o) or 6 in inp.pressed_pad:
                self.open_settings()
            elif inp.pressed("back"):
                inp.consume()
                if self.query:
                    self.query = ""
                    self._apply_filter()
                elif not IS_WEB:
                    self._confirm_quit()
            for name, (dx, dy) in (("left", (-1, 0)), ("right", (1, 0)), ("up", (0, -1)), ("down", (0, 1))):
                if inp.nav(name):
                    self.move(dx, dy)
            if inp.pressed("confirm"):
                inp.consume()
                self.play()
        # mouse: tabs, search box, cards, wheel
        mx, my = inp.mouse_pos
        if inp.clicked(1):
            for i, r in enumerate(self._tab_rects):
                if r.collidepoint(mx, my):
                    self.set_tab(i)
                    inp.consume()
                    break
            if self.search_rect.collidepoint(mx, my):
                self.searching = True
                inp.consume()
            elif self.searching and not DETAIL.collidepoint(mx, my) and not GRID.collidepoint(mx, my):
                self.searching = False
        if inp.wheel and GRID.collidepoint(mx, my):
            self.scroll_target -= inp.wheel * 70
            self._clamp_scroll()
        self.hover_index = -1
        if GRID.collidepoint(mx, my) and inp.last_device in ("mouse", "touch"):
            for i in range(len(self.filtered)):
                if self.card_rect(i).collidepoint(mx, my):
                    self.hover_index = i
                    break
        if inp.clicked(1) and self.hover_index >= 0:
            inp.consume()
            if self.hover_index == self.sel:
                self.play()
            else:
                self.sel = self.hover_index
                self.app.audio.play("click")
                self._sync_detail()
        self.scroll = damp(self.scroll, self.scroll_target, 14, dt)
        if len(self.card_hover) < len(self.filtered):
            self.card_hover = [0.0] * len(self.filtered)
        for i in range(len(self.filtered)):
            want = 1.0 if (i == self.sel or i == self.hover_index) else 0.0
            self.card_hover[i] = damp(self.card_hover[i], want, 16, dt)
        cur = self._tab_rects[self.tab]
        self.tab_x = damp(self.tab_x, cur.x, 18, dt)
        self.tab_w = damp(self.tab_w, cur.w, 18, dt)
        self.ui.update(dt)

    def _update_search(self, inp):
        changed = False
        if inp.text:
            for ch in inp.text:
                if ch.isprintable() and len(self.query) < 24 and ch != "/":
                    self.query += ch
                    changed = True
        if inp.key_pressed(pygame.K_BACKSPACE):
            self.query = self.query[:-1]
            changed = True
        if inp.key_pressed(pygame.K_ESCAPE):
            self.searching = False
            if self.query:
                self.query = ""
                changed = True
            inp.consume()
        for key, (dx, dy) in ((pygame.K_LEFT, (-1, 0)), (pygame.K_RIGHT, (1, 0)), (pygame.K_UP, (0, -1)),
                              (pygame.K_DOWN, (0, 1))):
            if inp.key_pressed(key):
                self.move(dx, dy)
        if inp.key_pressed(pygame.K_RETURN):
            inp.consume()
            self.play()
        if changed:
            self._apply_filter()

    def _confirm_quit(self):
        from .overlays import ConfirmOverlay

        def quit_app():
            self.app.running = False

        self.app.push(ConfirmOverlay(self.app, "Quit Arcadium?", "Your progress is saved automatically.", quit_app,
                                     "Quit"))

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        motion = not self.app.settings["reduced_motion"]
        self.backdrop.draw(surf, motion)
        self._draw_header(surf)
        self._draw_tabs(surf)
        self._draw_grid(surf)
        self._draw_detail(surf, motion)
        self._draw_footer(surf)
        self.ui.draw(surf)

    def _draw_header(self, surf):
        logo = draw_vtext(surf, "ARCADIUM", (40, 47), 30, theme.TEXT, anchor="midleft", weight=1.15, tracking=1.9,
                          glow=theme.CYAN, glow_strength=0.35)
        draw_vtext(surf, f"{len(self.games)} ORIGINAL GAMES", (logo.right + 18, 47), 12, theme.TEXT_DIM,
                   anchor="midleft", tracking=2.0)
        # search box
        r = self.search_rect
        active = self.searching
        draw.round_rect(surf, r, theme.SURFACE if not active else theme.SURFACE_2, 21, 1,
                        theme.CYAN if active else theme.BORDER)
        icons.draw_icon(surf, "search", (r.x + 24, r.centery), 18, theme.CYAN if active else theme.TEXT_DIM)
        if self.query:
            draw_text(surf, self.query, (r.x + 44, r.centery), 16, theme.TEXT, anchor="midleft")
            if active and int(self.time * 2) % 2 == 0:
                cx = r.x + 46 + text_width(self.query, 16)
                pygame.draw.line(surf, theme.CYAN, (cx, r.centery - 10), (cx, r.centery + 10), 2)
        else:
            hint = "Type to search" if active else "Search games"
            draw_text(surf, hint, (r.x + 44, r.centery), 16, theme.TEXT_FAINT, anchor="midleft")
            if not active and self.input.last_device == "keyboard":
                chip = pygame.Rect(r.right - 38, r.centery - 12, 24, 24)
                draw.round_rect(surf, chip, theme.SURFACE_3, 6)
                draw_vtext(surf, "/", chip.center, 12, theme.TEXT_DIM, anchor="center")
            elif active and int(self.time * 2) % 2 == 0:
                pygame.draw.line(surf, theme.CYAN, (r.x + 44, r.centery - 10), (r.x + 44, r.centery + 10), 2)

    def _draw_tabs(self, surf):
        sel_color = TABS[self.tab][2]
        pill = pygame.Rect(int(self.tab_x), 108, int(self.tab_w), 36)
        draw.round_rect(surf, pill, theme.shade(sel_color, 0.3), 18, 1, sel_color)
        for i, ((key, label, _color), r) in enumerate(zip(TABS, self._tab_rects, strict=False)):
            active = i == self.tab
            hover = r.collidepoint(self.input.mouse_pos) and self.input.last_device == "mouse"
            fg = theme.TEXT if active else (theme.TEXT_DIM if hover else theme.TEXT_FAINT)
            if key == "fav":
                icons.draw_icon(surf, "heart" if active else "heart_outline", r.center, 18,
                                theme.PINK if active or hover else theme.TEXT_FAINT)
            else:
                draw_vtext(surf, label.upper(), r.center, 14, fg, anchor="center", weight=1.0)
        count = len(self.filtered)
        draw_vtext(surf, f"{count} GAME{'S' if count != 1 else ''}", (GRID.right, 126), 12, theme.TEXT_FAINT,
                   anchor="midright")

    def _draw_grid(self, surf):
        clip = GRID.inflate(24, 24)
        clip.h = HEIGHT - clip.y - 26
        # Once scrolled, cut the cards along a fixed line under the tabs so
        # they never collide with them; a soft shade marks hidden content.
        scrolled_top = self.scroll > 1
        more_below = self.scroll < self._max_scroll() - 1
        if scrolled_top:
            cut = GRID.y - 6
            clip.h -= cut - clip.y
            clip.y = cut
        surf.set_clip(clip)
        if not self.filtered:
            self._draw_empty(surf)
        for i, g in enumerate(self.filtered):
            r = self.card_rect(i)
            if r.bottom < GRID.y - 30 or r.top > GRID.bottom + 30:
                continue
            appear = clamp(self.grid_anim * 1.8 - min(i, 12) * 0.06) if self.grid_anim < 1 else 1.0
            if appear <= 0:
                continue
            h = self.card_hover[i] if i < len(self.card_hover) else 0.0
            hq = round(h * 6) / 6
            selected = i == self.sel
            body = r.move(0, -int(5 * hq) + int((1 - out_cubic(appear)) * 24))
            card = self._card_surface(g, hq, selected)
            if appear < 1:
                card = card.copy()
                card.set_alpha(int(255 * appear))
            surf.blit(card, (body.x - CARD_PAD, body.y - CARD_PAD))
        surf.set_clip(None)
        if scrolled_top:
            surf.blit(draw.cached(("grid-fade", clip.w, False), lambda: _edge_fade(clip.w, False)), (clip.x, clip.y))
        if more_below:
            fade = draw.cached(("grid-fade", clip.w, True), lambda: _edge_fade(clip.w, True))
            surf.blit(fade, (clip.x, clip.bottom - fade.get_height()))
        # scrollbar
        rows = math.ceil(len(self.filtered) / COLS)
        content = rows * ROW_H - GAP
        if content > GRID.h:
            track = pygame.Rect(GRID.right + 10, GRID.y, 4, GRID.h)
            draw.round_rect(surf, track, theme.SURFACE_2, 2)
            th = max(40, int(GRID.h * GRID.h / content))
            ty = GRID.y + int((GRID.h - th) * (self.scroll / max(1, content - GRID.h)))
            draw.round_rect(surf, (track.x, ty, 4, th), theme.TEXT_FAINT, 2)

    def _draw_empty(self, surf):
        key = TABS[self.tab][0]
        cx, cy = GRID.centerx, GRID.y + 170
        if self.query:
            icons.draw_icon(surf, "search", (cx, cy), 48, theme.TEXT_FAINT)
            draw_vtext(surf, "NO MATCHES", (cx, cy + 56), 20, theme.TEXT, anchor="center")
            draw_text(surf, f"Nothing matches “{self.query}”. Press Esc to clear the search.", (cx, cy + 88), 16,
                      theme.TEXT_DIM, anchor="center")
        elif key == "fav":
            icons.draw_icon(surf, "heart_outline", (cx, cy), 48, theme.PINK)
            draw_vtext(surf, "NO FAVORITES YET", (cx, cy + 56), 20, theme.TEXT, anchor="center")
            draw_text(surf, "Press F (or the heart button) on any game to pin it here.", (cx, cy + 88), 16,
                      theme.TEXT_DIM, anchor="center")
        else:
            draw_vtext(surf, "NOTHING HERE YET", (cx, cy + 20), 20, theme.TEXT_DIM, anchor="center")

    def _draw_detail(self, surf, motion: bool):
        r = DETAIL
        draw.shadow(surf, r, theme.RADIUS_L, blur=24, offset=(0, 12), alpha=120)
        draw.round_rect(surf, r, theme.SURFACE, theme.RADIUS_L, 1, theme.BORDER)
        g = self.current
        if g is None:
            draw_vtext(surf, "SELECT A GAME", r.center, 18, theme.TEXT_FAINT, anchor="center")
            return
        # live preview
        pr = pygame.Rect(r.x + 16, r.y + 16, r.w - 32, self.preview.get_height())
        self.preview.fill(theme.BG_2)
        try:
            if g.thumbnail:
                g.thumbnail(self.preview, self.time if motion else 1.2)
            else:
                _placeholder(self.preview, g)
        except Exception:
            _placeholder(self.preview, g)
        out = self._preview_out
        out.fill((0, 0, 0, 0))
        out.blit(self.preview, (0, 0))
        out.blit(self._preview_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        k = out_cubic(clamp(self.detail_anim))
        if k < 1:
            out.set_alpha(int(120 + 135 * k))
        else:
            out.set_alpha(255)
        surf.blit(out, pr)
        draw.outline_rect(surf, pr, (*g.color, 90), 14, 1)
        # text block slides in on selection change
        dy = int((1 - k) * 10)
        alpha = int(255 * k)
        y = pr.bottom + 20 + dy
        cat_label, cat_color = theme.CATEGORIES.get(g.category, ("Game", theme.TEXT_DIM))
        chip_w = measure(cat_label.upper(), 12, 1.0) + 24
        chip = pygame.Rect(r.x + 20, y - 12, chip_w, 24)
        draw.round_rect(surf, chip, theme.shade(cat_color, 0.32), 12)
        draw_vtext(surf, cat_label.upper(), chip.center, 12, theme.shade(cat_color, 1.25), anchor="center", weight=1.0,
                   alpha=alpha)
        if g.year_style:
            draw_text(surf, g.year_style, (chip.right + 10, chip.centery), 14, theme.TEXT_FAINT, anchor="midleft",
                      alpha=alpha, max_width=r.right - chip.right - 30)
        y += 26
        title, tsize = fit_vtext(g.title.upper(), 26, r.w - 40, 18, 1.12)
        draw_vtext(surf, title, (r.x + 20, y), tsize, theme.TEXT, weight=1.12, alpha=alpha)
        y += 36
        draw_text(surf, g.tagline, (r.x + 20, y), 16, theme.shade(g.color, 1.25), alpha=alpha, max_width=r.w - 40)
        y += 30
        stats_y = (self.mode_choice.rect.y if self.mode_choice.visible else self.play_btn.rect.y) - 58
        lines_room = max(1, (stats_y - 14 - y) // 21)
        draw_paragraph(surf, g.description, (r.x + 20, y, r.w - 40, stats_y - y), 15, theme.TEXT_DIM,
                       max_lines=min(5, lines_room))
        # stats row
        store = self.app.storage
        mode = g.modes[self.mode_choice.index] if g.modes and self.mode_choice.visible else None
        best = store.best(g.id, mode)
        entry = store.game(g.id)
        stats = [("BEST", g.fmt(best, mode) if best is not None else "NO SCORE"), ("PLAYS", str(store.plays(g.id))),
                 ("TIME", fmt_time(float(entry.get("time", 0) or 0)))]
        widths = (0.44, 0.26, 0.30)
        cx = r.x + 20
        pygame.draw.line(surf, theme.SURFACE_3, (r.x + 20, stats_y - 10), (r.right - 20, stats_y - 10))
        for (lab, val), wk in zip(stats, widths, strict=False):
            draw_vtext(surf, lab, (cx, stats_y + 2), 12, theme.TEXT_FAINT)
            val_txt, vsize = fit_vtext(val, 17, int((r.w - 40) * wk) - 10)
            draw_vtext(surf, val_txt, (cx, stats_y + 24), vsize, theme.TEXT, weight=1.0)
            cx += int((r.w - 40) * wk)

    def _draw_footer(self, surf):
        dev = self.input.last_device
        if dev == "gamepad":
            hints = [("A", "Play"), ("X", "Mode"), ("Y", "Favorite"), ("LB/RB", "Category"), ("START", "Settings")]
        elif dev in ("mouse", "touch"):
            hints = [("CLICK", "Select"), ("CLICK AGAIN", "Play"), ("WHEEL", "Scroll")]
        else:
            hints = [("ARROWS", "Browse"), ("ENTER", "Play"), ("Q/E", "Category"), ("M", "Mode"), ("F", "Favorite"),
                     ("/", "Search"), ("O", "Settings")]
        x = GRID.x
        y = HEIGHT - 16
        for key, label in hints:
            kw = measure(key, 12, 1.0) + 14
            chip = pygame.Rect(x, y - 11, kw, 20)
            draw.round_rect(surf, chip, theme.SURFACE_2, 6)
            draw_vtext(surf, key, chip.center, 12, theme.TEXT_DIM, anchor="center", weight=1.0)
            x = chip.right + 8
            lab = draw_text(surf, label, (x, y), 14, theme.TEXT_FAINT, anchor="midleft")
            x = lab.right + 20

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
from ..games.base import GameInfo, by_id, discover
from ..gfx import draw, icons, theme
from ..gfx.fx import Ambient
from ..gfx.text import draw_paragraph, draw_text, draw_vtext, fit_vtext, measure, text_width
from ..ui import UI, Button, Choice, IconButton
from ..ui.hud import keycaps

GRID = pygame.Rect(40, 166, 760, 522)
DETAIL = pygame.Rect(828, 92, 412, 596)
COLS = 4
CARD_PAD = 24   # room around a cached card for its shadow and selection ring
CARD_W, CARD_H, GAP = 178, 170, 16
THUMB_H = 112
ROW_H = CARD_H + GAP
TAB_Y = 112     # centre line of the category tabs
RULE_Y = 136    # hairline under the tabs

TABS = [("all", "All", theme.ACCENT)] + [(k, v[0], v[1]) for k, v in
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
    surf.blit(draw.vgradient((w, h), theme.shade(info.color, 0.3), theme.BG_2), (0, 0))
    icons.draw_icon(surf, "joystick", (w // 2, h // 2), int(h * 0.4), theme.shade(info.color, 0.9))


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
    music = "arcadium"

    def __init__(self, app):
        super().__init__(app)
        self.games = discover()
        self.backdrop = Ambient()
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
        self.preview = pygame.Surface((DETAIL.w - 32, 196))
        self._preview_mask = draw.round_rect_surface(self.preview.get_size(), theme.RADIUS_M, (255, 255, 255, 255))
        self._preview_out = pygame.Surface(self.preview.get_size(), pygame.SRCALPHA)
        self.search_rect = pygame.Rect(DETAIL.x, 28, DETAIL.w - 112, 40)
        self.daily_rect = pygame.Rect(GRID.right - 264, 26, 264, 44)

        self.play_btn = Button((DETAIL.x + 20, DETAIL.bottom - 72, DETAIL.w - 96, 52), "Play", self.play, "primary",
                               "play", size=17)
        self.fav_btn = IconButton((DETAIL.right - 46, DETAIL.bottom - 46), "heart_outline", self.toggle_fav, 26,
                                  accent=theme.PINK, active_icon="heart", active_color=theme.PINK)
        self.mode_choice = Choice((DETAIL.x + 20, DETAIL.bottom - 128, DETAIL.w - 40, 46), "Mode", ["-"], 0,
                                  self.set_mode)
        self.gear = IconButton((WIDTH - 60, 48), "settings", self.open_settings, 20, tooltip="Settings")
        self.trophy_btn = IconButton((WIDTH - 112, 48), "trophy", self.open_profile, 20, tooltip="Profile")
        self.ui = UI(app, [self.play_btn, self.fav_btn, self.mode_choice, self.trophy_btn, self.gear])
        self.ui.keyboard = False   # arrows browse the grid; the panel has its own shortcuts
        self._layout_tabs()
        self._apply_filter(keep=None)
        self._sync_detail()

    # ------------------------------------------------------------------ data
    def _layout_tabs(self):
        x = GRID.x
        self._tab_rects = []
        for i, (_key, label, _color) in enumerate(TABS):
            w = 22 if label == "Favorites" else measure(label, 14, 1.05)
            self._tab_rects.append(pygame.Rect(x - 10, TAB_Y - 18, w + 20, 36))
            x += w + 30
            if i == 0:
                self.tab_x, self.tab_w = float(x - w - 30), float(w)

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
        self.backdrop.set_color(g.color)
        self.fav_btn.visible = True
        self.fav_btn.active = self.app.storage.is_favorite(g.id)
        if g.modes:
            self.mode_choice.visible = True
            self.mode_choice.options = list(g.modes)
            saved = self.app.storage.game(g.id).get("mode")
            self.mode_choice.index = g.modes.index(saved) if saved in g.modes else g.default_mode
        else:
            self.mode_choice.visible = False

    def _card_surface(self, g: GameInfo, hq: float, selected: bool) -> pygame.Surface:
        """Whole card (shadow, thumbnail, labels, ring) as one surface.

        Resting cards are cached, so a full grid costs one blit per card;
        only cards mid hover-animation are composed fresh.
        """
        store = self.app.storage
        mode = store.game(g.id).get("mode") if g.modes else None
        best = store.best(g.id, mode)
        fav = store.is_favorite(g.id)
        meta = g.fmt(best, mode) if best is not None else ""
        key = (g.id, hq, selected, fav, meta)
        resting = hq in (0.0, 1.0)
        if resting:
            hit = self._cards.get(key)
            if hit is not None:
                self._cards.move_to_end(key)
                return hit
        surf = pygame.Surface((CARD_W + CARD_PAD * 2, CARD_H + CARD_PAD * 2), pygame.SRCALPHA)
        thumb = pygame.Rect(CARD_PAD, CARD_PAD, CARD_W, THUMB_H)
        draw.shadow(surf, thumb, theme.RADIUS_M, blur=12, offset=(0, 5 + int(3 * hq)), alpha=int(80 + 50 * hq))
        surf.blit(self._thumb(g), thumb.topleft)
        if hq < 1:
            # resting thumbnails sit back a little; the selected one is shown at full strength
            draw.round_rect(surf, thumb, (0, 0, 0, int(56 * (1 - hq))), theme.RADIUS_M)
        if fav:
            draw.circle(surf, (*theme.BG, 215), (thumb.right - 18, thumb.y + 18), 12)
            icons.draw_icon(surf, "heart", (thumb.right - 18, thumb.y + 19), 14, theme.PINK)
        if selected:
            draw.outline_rect(surf, thumb.inflate(8, 8), (*theme.FOCUS, 255), theme.RADIUS_M + 4, 2)
        ty = thumb.bottom + 14
        title, tsize = fit_vtext(g.card_title, 13, CARD_W - 4, 11, 1.05)
        draw_vtext(surf, title, (thumb.x + 2, ty), tsize, theme.TEXT if (selected or hq > 0.5) else theme.mix(
            theme.TEXT, theme.TEXT_DIM, 0.35), weight=1.05)
        cat_label, cat_color = theme.CATEGORIES.get(g.category, ("Game", theme.TEXT_DIM))
        my = thumb.bottom + 46
        draw.circle(surf, cat_color, (thumb.x + 5, my), 3)
        draw_text(surf, cat_label, (thumb.x + 14, my), 13, theme.TEXT_FAINT, anchor="midleft")
        if meta:
            draw_text(surf, meta, (thumb.right - 2, my), 13, theme.TEXT_DIM, anchor="midright",
                      max_width=CARD_W - 80)
        if resting:
            self._cards[key] = surf
            while len(self._cards) > 48:
                self._cards.popitem(last=False)
        return surf

    def _thumb(self, g: GameInfo) -> pygame.Surface:
        surf = self._thumbs.get(g.id)
        if surf is None:
            surf = rounded(render_thumbnail(g, (CARD_W, THUMB_H), 1.2), theme.RADIUS_M)
            self._thumbs[g.id] = surf
        return surf

    # ------------------------------------------------------------------ actions
    def play(self):
        g = self.current
        if g is None:
            return
        mode = g.modes[self.mode_choice.index] if g.modes else None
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

    def open_daily(self):
        from .daily import DailyOverlay

        self.app.push(DailyOverlay(self.app))

    def open_profile(self):
        from .profile import ProfileOverlay

        self.app.push(ProfileOverlay(self.app))

    def set_tab(self, index: int):
        index %= len(TABS)
        if index == self.tab:
            return
        keep = self.current.id if self.current else None
        self.tab = index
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
                inp.consume()
            elif inp.key_pressed(pygame.K_f) or inp.pressed("action3"):
                self.toggle_fav()
            elif inp.key_pressed(pygame.K_m) or (inp.pressed("action2") and not inp.key_pressed(pygame.K_LSHIFT)):
                if self.mode_choice.visible:
                    self.mode_choice.adjust(self.ui, 1)
            elif inp.key_pressed(pygame.K_o) or 6 in inp.pressed_pad:
                self.open_settings()
            elif inp.key_pressed(pygame.K_t) or 4 in inp.pressed_pad:
                inp.consume()
                self.open_daily()
            elif inp.key_pressed(pygame.K_p):
                inp.consume()
                self.open_profile()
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
            if self.daily_rect.collidepoint(mx, my):
                inp.consume()
                self.open_daily()
            elif self.search_rect.collidepoint(mx, my):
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
                self._sync_detail()
        self.scroll = damp(self.scroll, self.scroll_target, 14, dt)
        if len(self.card_hover) < len(self.filtered):
            self.card_hover = [0.0] * len(self.filtered)
        for i in range(len(self.filtered)):
            want = 1.0 if (i == self.sel or i == self.hover_index) else 0.0
            self.card_hover[i] = damp(self.card_hover[i], want, 16, dt)
        cur = self._tab_rects[self.tab]
        self.tab_x = damp(self.tab_x, cur.x + 10, 18, dt)
        self.tab_w = damp(self.tab_w, cur.w - 20, 18, dt)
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
        mark = pygame.Rect(GRID.x, 48 - 15, 30, 30)
        surf.blit(logo_mark(30), mark)
        draw_vtext(surf, "Arcadium", (mark.right + 12, 48), 19, theme.TEXT, anchor="midleft", weight=1.2)
        self._draw_daily_pill(surf)
        # search box
        r = self.search_rect
        active = self.searching
        hover = r.collidepoint(self.input.mouse_pos) and self.input.last_device == "mouse"
        fill = theme.SURFACE_3 if active else (theme.mix(theme.SURFACE_2, theme.SURFACE_3, 0.5) if hover
                                              else theme.SURFACE_2)
        draw.round_rect(surf, r, fill, r.h // 2)
        if active:
            draw.outline_rect(surf, r, (*theme.FOCUS, 120), r.h // 2, 1)
        icons.draw_icon(surf, "search", (r.x + 22, r.centery), 16, theme.TEXT_DIM if active else theme.TEXT_FAINT)
        caret = active and int(self.time * 2) % 2 == 0
        if self.query:
            draw_text(surf, self.query, (r.x + 40, r.centery), 15, theme.TEXT, anchor="midleft")
            if caret:
                cx = r.x + 42 + text_width(self.query, 15)
                pygame.draw.line(surf, theme.ACCENT, (cx, r.centery - 9), (cx, r.centery + 9), 2)
        else:
            hint = "Type to search" if active else "Search games"
            draw_text(surf, hint, (r.x + 40, r.centery), 15, theme.TEXT_FAINT, anchor="midleft")
            if not active and self.input.last_device == "keyboard":
                chip = pygame.Rect(r.right - 34, r.centery - 11, 22, 22)
                draw.round_rect(surf, chip, theme.SURFACE_3, 6)
                draw_vtext(surf, "/", chip.center, 11, theme.TEXT_DIM, anchor="center")
            elif caret:
                pygame.draw.line(surf, theme.ACCENT, (r.x + 40, r.centery - 9), (r.x + 40, r.centery + 9), 2)

    def _draw_daily_pill(self, surf):
        """Today's challenge at a glance; click or press T to open it."""
        prog = self.app.progress
        ch = prog.challenge()
        if ch is None:
            return
        info = by_id(ch.game_id)
        if info is None:
            return
        r = self.daily_rect
        hover = r.collidepoint(self.input.mouse_pos) and self.input.last_device == "mouse"
        draw.round_rect(surf, r, theme.SURFACE_3 if hover else theme.SURFACE_2, r.h // 2)
        done = prog.played_on(ch.day)
        current, _longest = prog.streak(ch.day)
        icons.draw_icon(surf, "check" if done else "bolt", (r.x + 24, r.centery), 18,
                        theme.ACCENT if done else theme.TEXT_DIM)
        x = r.x + 44
        draw_vtext(surf, "DAILY" + ("  ·  DONE" if done else ""), (x, r.y + 15), 9,
                   theme.ACCENT if done else theme.TEXT_FAINT, anchor="midleft", weight=1.1)
        right = r.right - 18
        if current:
            # streak: a flame with the number of days
            label = f"{current}"
            draw_vtext(surf, label, (right, r.centery), 15, theme.TEXT, anchor="midright", weight=1.2)
            right -= measure(label, 15, 1.2) + 4
            icons.draw_icon(surf, "flame", (right - 9, r.centery), 17, theme.ACCENT)
            right -= 30
        name, size = fit_vtext(info.card_title, 13, right - x, 10, 1.1)
        draw_vtext(surf, name, (x, r.y + 30), size, theme.TEXT, anchor="midleft", weight=1.1)

    def _draw_tabs(self, surf):
        pygame.draw.line(surf, theme.LINE, (GRID.x, RULE_Y), (GRID.right, RULE_Y))
        bar = pygame.Rect(round(self.tab_x), RULE_Y - 1, max(4, round(self.tab_w)), 3)
        draw.round_rect(surf, bar, theme.ACCENT, 1)
        for i, ((key, label, _color), r) in enumerate(zip(TABS, self._tab_rects, strict=False)):
            active = i == self.tab
            hover = r.collidepoint(self.input.mouse_pos) and self.input.last_device == "mouse"
            fg = theme.TEXT if active else (theme.TEXT_DIM if hover else theme.TEXT_FAINT)
            if key == "fav":
                icons.draw_icon(surf, "heart" if active else "heart_outline", (r.centerx, TAB_Y), 18,
                                theme.PINK if active else fg)
            else:
                draw_vtext(surf, label, (r.centerx, TAB_Y), 14, fg, anchor="center", weight=1.05)
        count = len(self.filtered)
        draw_text(surf, f"{count} game{'s' if count != 1 else ''}", (GRID.right, TAB_Y), 14, theme.TEXT_FAINT,
                  anchor="midright")

    def _draw_grid(self, surf):
        clip = GRID.inflate(24, 24)
        clip.h = HEIGHT - clip.y - 30
        # Once scrolled, cut the cards along a fixed line under the tabs so
        # they never collide with them; a soft shade marks hidden content.
        scrolled_top = self.scroll > 1
        more_below = self.scroll < self._max_scroll() - 1
        if scrolled_top:
            cut = RULE_Y + 2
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
            body = r.move(0, -int(3 * hq) + int((1 - out_cubic(appear)) * 18))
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
            track = pygame.Rect(GRID.right + 12, GRID.y, 3, GRID.h)
            draw.round_rect(surf, track, theme.SURFACE_2, 1)
            th = max(40, int(GRID.h * GRID.h / content))
            ty = GRID.y + int((GRID.h - th) * (self.scroll / max(1, content - GRID.h)))
            draw.round_rect(surf, (track.x, ty, 3, th), theme.TEXT_FAINT, 1)

    def _draw_empty(self, surf):
        key = TABS[self.tab][0]
        cx, cy = GRID.centerx, GRID.y + 150
        if self.query:
            icons.draw_icon(surf, "search", (cx, cy), 40, theme.TEXT_FAINT)
            draw_vtext(surf, "No matches", (cx, cy + 52), 20, theme.TEXT, anchor="center", weight=1.1)
            draw_text(surf, f"Nothing matches “{self.query}”. Press Esc to clear the search.", (cx, cy + 84), 15,
                      theme.TEXT_DIM, anchor="center")
        elif key == "fav":
            icons.draw_icon(surf, "heart_outline", (cx, cy), 40, theme.TEXT_FAINT)
            draw_vtext(surf, "No favorites yet", (cx, cy + 52), 20, theme.TEXT, anchor="center", weight=1.1)
            draw_text(surf, "Press F, or the heart next to Play, to keep a game here.", (cx, cy + 84), 15,
                      theme.TEXT_DIM, anchor="center")
        else:
            draw_vtext(surf, "Nothing here yet", (cx, cy + 20), 20, theme.TEXT_DIM, anchor="center", weight=1.1)

    def _draw_detail(self, surf, motion: bool):
        r = DETAIL
        draw.shadow(surf, r, theme.RADIUS_L, blur=24, offset=(0, 10), alpha=90)
        draw.round_rect(surf, r, theme.SURFACE, theme.RADIUS_L)
        g = self.current
        if g is None:
            draw_text(surf, "Select a game", r.center, 16, theme.TEXT_FAINT, anchor="center")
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
        out.set_alpha(int(120 + 135 * k) if k < 1 else 255)
        surf.blit(out, pr)
        # text block slides in on selection change
        dy = int((1 - k) * 8)
        alpha = int(255 * k)
        x = r.x + 22
        inner = r.w - 44
        y = pr.bottom + 26 + dy
        cat_label, cat_color = theme.CATEGORIES.get(g.category, ("Game", theme.TEXT_DIM))
        draw.circle(surf, cat_color, (x + 3, y), 3)
        cat = draw_text(surf, cat_label, (x + 13, y), 13, theme.TEXT_DIM, anchor="midleft", alpha=alpha)
        if g.year_style:
            draw_text(surf, f"·  {g.year_style}", (cat.right + 8, y), 13, theme.TEXT_FAINT, anchor="midleft",
                      alpha=alpha, max_width=r.right - cat.right - 30)
        y += 20
        title, tsize = fit_vtext(g.title, 24, inner, 16, 1.2)
        draw_vtext(surf, title, (x, y), tsize, theme.TEXT, weight=1.2, alpha=alpha)
        y += 36
        draw_text(surf, g.tagline, (x, y), 16, theme.TEXT, alpha=alpha, max_width=inner)
        y += 30
        stats_y = (self.mode_choice.rect.y if self.mode_choice.visible else self.play_btn.rect.y) - 64
        lh = int(text_line(14) * 1.45)
        lines_room = max(1, (stats_y - 16 - y) // lh)
        draw_paragraph(surf, g.description, (x, y, inner, stats_y - y), 14, theme.TEXT_DIM, line_height=1.45,
                       max_lines=min(5, lines_room))
        # stats row
        store = self.app.storage
        mode = g.modes[self.mode_choice.index] if g.modes and self.mode_choice.visible else None
        best = store.best(g.id, mode)
        entry = store.game(g.id)
        stats = [("Best" if not mode else f"Best · {mode}", g.fmt(best, mode) if best is not None else "—"),
                 ("Plays", str(store.plays(g.id))), ("Played", fmt_time(float(entry.get("time", 0) or 0)))]
        widths = (0.48, 0.24, 0.28)
        cx = x
        pygame.draw.line(surf, theme.LINE, (x, stats_y - 12), (r.right - 22, stats_y - 12))
        for (lab, val), wk in zip(stats, widths, strict=False):
            col = int(inner * wk) - 10
            draw_text(surf, lab, (cx, stats_y + 4), 13, theme.TEXT_FAINT, anchor="midleft", max_width=col)
            val_txt, vsize = fit_vtext(val, 16, col)
            draw_vtext(surf, val_txt, (cx, stats_y + 22), vsize, theme.TEXT, weight=1.05)
            cx += int(inner * wk)

    def _draw_footer(self, surf):
        dev = self.input.last_device
        if dev == "gamepad":
            hints = [("A", "Play"), ("X", "Mode"), ("Y", "Favorite"), ("LB RB", "Category"), ("Start", "Settings")]
        elif dev in ("mouse", "touch"):
            hints = [("Click", "Select, click again to play"), ("Wheel", "Scroll")]
        else:
            hints = [("Arrows", "Browse"), ("Enter", "Play"), ("Q E", "Category"), ("M", "Mode"), ("F", "Favorite"),
                     ("T", "Daily"), ("P", "Profile")]
        keycaps(surf, hints, (GRID.x, HEIGHT - 20))


def text_line(size: int) -> int:
    from ..gfx.text import font

    return font(size).get_linesize()


def logo_mark(size: int) -> pygame.Surface:
    """The Arcadium mark on its tile: a stage arch that is an A, with a light inside (``shell.brand.draw_mark``, for pygame)."""
    def make():
        n = 512
        s = pygame.Surface((n, n), pygame.SRCALPHA)
        cream, h, t = (246, 246, 249), n * 0.66, n * 0.66 * 0.17
        w = h * 0.78
        x, y = (n - w) / 2, (n - h) / 2
        pygame.draw.rect(s, (20, 21, 27), s.get_rect(), border_radius=n // 4)
        pygame.draw.circle(s, cream, (n / 2, y + w / 2), w / 2, round(t), draw_top_left=True, draw_top_right=True)
        for left in (x, x + w - t):
            pygame.draw.rect(s, cream, (left, y + w / 2 - 1, t, h - w / 2 + 1))
        pygame.draw.rect(s, cream, (x, y + h * 0.68, w, t))
        pygame.draw.circle(s, (255, 190, 104), (n / 2, y + h * 0.42), h * 0.13)
        return pygame.transform.smoothscale(s, (size, size))

    return draw.cached(("logo-mark", size), make)

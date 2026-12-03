"""The campaign level-select screen: a grid of cards with minimap previews."""

from __future__ import annotations

import math

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import damp
from ...gfx import draw, icons, theme
from ...gfx.text import draw_text, draw_vtext, fit_vtext
from ...ui import hud
from ...ui.tile_editor import minimap
from .art import Background
from .tiles import MINIMAP_COLORS, MINIMAP_ENTITIES, theme_of

COLS = 5
GAP = 16
CARD_W = 216


class LevelSelect:
    def __init__(self, app, levels: list, maps: list, unlocked: int, stats: dict, on_pick, accent):
        self.app = app
        self.levels = levels
        self.unlocked = unlocked
        self.stats = stats
        self.on_pick = on_pick
        self.accent = accent
        self.sel = max(0, min(len(levels) - 1, unlocked - 1))
        self.time = 0.0
        self.hover = [0.0] * len(levels)
        self.bg = Background("meadow")
        n = len(levels)
        rows = math.ceil(n / COLS)
        self.card_h = min(250, int((500 - (rows - 1) * GAP) / rows))
        self.prev_h = self.card_h - 118
        self.previews = [minimap(m, MINIMAP_COLORS, (CARD_W - 24, self.prev_h), MINIMAP_ENTITIES) for m in maps]
        # the preview needs to sit on the level's own sky, so bake the pair once
        self.cards = []
        for lv, pv in zip(levels, self.previews, strict=True):
            top, bot = theme_of(lv["theme"])["sky"]
            img = draw.vgradient((CARD_W - 24, self.prev_h), top, bot).copy()
            img.blit(pv, (0, 0))
            self.cards.append(img)

    def rect(self, i) -> pygame.Rect:
        n = len(self.levels)
        r, c = divmod(i, COLS)
        rows = math.ceil(n / COLS)
        in_row = min(COLS, n - r * COLS)
        total = in_row * CARD_W + (in_row - 1) * GAP
        x = (WIDTH - total) // 2 + c * (CARD_W + GAP)
        y0 = 150 + (500 - rows * self.card_h - (rows - 1) * GAP) // 2
        return pygame.Rect(x, y0 + r * (self.card_h + GAP), CARD_W, self.card_h)

    def unlocked_at(self, i) -> bool:
        return i < self.unlocked

    def pick(self, i):
        if not self.unlocked_at(i):
            self.app.audio.play("error")
            self.app.toasts.show(f"Finish level {i} to unlock this one", theme.AMBER, "lock")
            return
        self.app.audio.play("open")
        self.on_pick(i)

    def update(self, dt):
        self.time += dt
        inp = self.app.input
        n = len(self.levels)
        moved = False
        if inp.nav("left"):
            self.sel = (self.sel - 1) % n
            moved = True
        if inp.nav("right"):
            self.sel = (self.sel + 1) % n
            moved = True
        if inp.nav("down"):
            self.sel = self.sel + COLS if self.sel + COLS < n else self.sel % COLS
            moved = True
        if inp.nav("up"):
            col = self.sel % COLS
            nxt = self.sel - COLS
            if nxt < 0:
                last_row = (n - 1) // COLS
                nxt = min(n - 1, last_row * COLS + col)
            self.sel = nxt
            moved = True
        if moved:
            self.app.audio.play("hover")
        mx, my = inp.mouse_pos
        pointer = inp.last_device in ("mouse", "touch")
        for i in range(n):
            r = self.rect(i)
            over = pointer and r.collidepoint(mx, my)
            if over and inp.mouse_moved and self.sel != i:
                self.sel = i
                self.app.audio.play("hover", cooldown=0.05)
            self.hover[i] = damp(self.hover[i], 1.0 if i == self.sel else 0.0, 14, dt)
            if over and inp.clicked(1):
                inp.consume()
                self.sel = i
                self.pick(i)
                return
        if inp.pressed("confirm"):
            inp.consume()
            self.pick(self.sel)

    def draw(self, surf):
        self.bg.draw(surf, self.time * 30, 0, self.time)
        draw.dim(surf, 150)
        draw_vtext(surf, "Choose a level", (WIDTH // 2, 72), 30, theme.TEXT, anchor="center", weight=1.2)
        done = sum(1 for k in range(len(self.levels)) if str(k) in self.stats)
        draw_text(surf, f"{done} of {len(self.levels)} cleared", (WIDTH // 2, 112), 16, theme.TEXT_DIM, anchor="center")
        for i, lv in enumerate(self.levels):
            self._draw_card(surf, i, lv)
        dev = self.app.input.last_device
        if dev in ("keyboard", "gamepad"):
            hints = [("Arrows", "Choose"), ("Enter", "Play"), ("Esc", "Menu")]
            hud.keycaps(surf, hints, ((WIDTH - hud.keycaps_width(hints)) // 2, HEIGHT - 36))
        else:
            draw_text(surf, "Tap a level to play", (WIDTH // 2, HEIGHT - 36), 14, theme.TEXT_FAINT, anchor="center")

    def _draw_card(self, surf, i, lv):
        r = self.rect(i)
        h = round(self.hover[i] * 6) / 6
        body = r.move(0, -int(6 * h))
        open_ = self.unlocked_at(i)
        sel = i == self.sel
        draw.shadow(surf, body, 18, blur=18, offset=(0, 8), alpha=int(70 + 60 * h))
        draw.round_rect(surf, body, theme.mix(theme.SURFACE, theme.SURFACE_2, h), theme.RADIUS_M)
        prev = pygame.Rect(body.x + 12, body.y + 12, CARD_W - 24, self.prev_h)
        surf.blit(self.cards[i], prev.topleft)
        # number badge
        badge = (body.x + 28, body.y + 30)
        draw.circle(surf, (*theme.BG, 220), badge, 15)
        draw_vtext(surf, str(i + 1), badge, 16, theme.TEXT if open_ else theme.TEXT_FAINT, anchor="center", weight=1.1)
        name, size = fit_vtext(lv["name"], 16, CARD_W - 28, min_size=12, weight=1.15)
        draw_vtext(surf, name, (body.x + 14, body.y + self.prev_h + 38), size,
                   theme.TEXT if open_ else theme.TEXT_FAINT, weight=1.15)
        st = self.stats.get(str(i))
        base_y = body.bottom - 30
        if open_ and isinstance(st, dict):
            icons.draw_icon(surf, "check", (body.x + 24, base_y), 18, theme.GREEN)
            draw_text(surf, f"Best {int(st.get('score', 0))}", (body.x + 40, base_y), 14, theme.TEXT_DIM, anchor="midleft")
            g, gt = st.get("gems", 0), st.get("gems_total", 0)
            if gt:
                draw_vtext(surf, f"{g}/{gt}", (body.right - 14, base_y), 12, theme.TEXT_DIM, anchor="midright", weight=1.1)
        elif open_:
            draw_text(surf, "Not played yet", (body.x + 14, base_y), 14, theme.TEXT_FAINT, anchor="midleft")
        else:
            draw_text(surf, "Locked", (body.x + 14, base_y), 14, theme.TEXT_FAINT, anchor="midleft")
        if not open_:
            veil = pygame.Surface(prev.size, pygame.SRCALPHA)
            veil.fill((8, 10, 22, 150))
            surf.blit(veil, prev.topleft)
            icons.draw_icon(surf, "lock", prev.center, 38, theme.TEXT_DIM)
        if sel:
            draw.outline_rect(surf, body.inflate(6, 6), theme.FOCUS, theme.RADIUS_M + 3, 2)

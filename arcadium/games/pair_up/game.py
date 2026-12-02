"""Pair Up gameplay: flip cards, remember the symbols, clear the board."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_vtext, measure
from ..base import GameScene
from . import art

LAYOUTS = {"Easy": (4, 3), "Normal": (6, 4), "Hard": (8, 5)}
PREVIEW = {"Easy": 3.0, "Normal": 2.0, "Hard": 0.0}
RATIO = {"Easy": 0.86, "Normal": 0.92, "Hard": 0.96}   # card width / height
PAR_TIME = {"Easy": 40.0, "Normal": 100.0, "Hard": 190.0}
BONUS_RATE = {"Easy": 8.0, "Normal": 7.0, "Hard": 6.0}

FIELD = pygame.Rect(80, 144, WIDTH - 160, HEIGHT - 144 - 32)
FLIP_SPEED = 3.8          # full flips per second
MISMATCH_HOLD = 0.85
GREEN = theme.GREEN


class Card:
    __slots__ = ("col", "row", "sym", "rect", "f", "target", "delay", "matched", "shake", "pop", "hover",
                 "celebrate", "glow", "gain", "partner")

    def __init__(self, col, row, sym, rect):
        self.col, self.row, self.sym, self.rect = col, row, sym, rect
        self.f = 0.0            # 0 = back, 1 = face
        self.target = 0.0
        self.delay = 0.0
        self.matched = False
        self.shake = 0.0        # seconds of mismatch shake left
        self.pop = 0.0          # 0..1 match bounce progress (1 = idle)
        self.hover = 0.0
        self.celebrate = -1.0   # seconds until the match celebration fires (-1 = none)
        self.glow = 0.0
        self.gain = 0
        self.partner: Card | None = None


def fmt_time(t: float) -> str:
    t = int(t)
    return f"{t // 60}:{t % 60:02d}"


class PairUp(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.mode = mode if mode in LAYOUTS else "Easy"
        self.cols, self.rows = LAYOUTS[self.mode]
        self.pairs = self.cols * self.rows // 2
        self.backdrop = Backdrop(colors=(theme.VIOLET, theme.CYAN, theme.PINK), blob_strength=0.2)
        self._layout()
        self._build_sprites()
        self._deal()

        self.state = "intro"          # intro | preview | play | win
        self.state_t = 0.0
        self.clock = 0.0              # play time, starts at the first flip
        self.clock_running = False
        self.moves = 0
        self.streak = 0
        self.best_streak = 0
        self.found = 0
        self.first: Card | None = None
        self.second: Card | None = None
        self.mismatch_t = 0.0
        self.cursor = [0, 0]
        self.cursor_pos = list(self.cards[0].rect.center)
        self.score = 0
        self.score_shown = 0.0
        self.bonus = 0
        self.preview_len = PREVIEW[self.mode]
        self.hud_pop = 0.0
        self.app.audio.warm("swap", "match", "error", "win", "whoosh", "coin")

    # ------------------------------------------------------------------ setup
    def _layout(self):
        gap = 14 if self.cols < 8 else 12
        ch0 = (FIELD.h - gap * (self.rows - 1)) / self.rows
        cw0 = (FIELD.w - gap * (self.cols - 1)) / self.cols
        ratio = RATIO[self.mode]
        ch = min(ch0, cw0 / ratio, 200)
        cw = ch * ratio
        self.cw, self.ch, self.gap = int(cw), int(ch), gap
        total_w = self.cw * self.cols + gap * (self.cols - 1)
        total_h = self.ch * self.rows + gap * (self.rows - 1)
        self.x0 = FIELD.centerx - total_w // 2
        self.y0 = FIELD.centery - total_h // 2
        self.board = pygame.Rect(self.x0, self.y0, total_w, total_h)
        self.radius = max(8, int(self.cw * 0.14))

    def _build_sprites(self):
        cw, ch, r = self.cw, self.ch, self.radius
        # back: gradient + inset frame + diamond motif, drawn at 3x and downscaled for smooth edges
        ss = 3
        big = pygame.Surface((cw * ss, ch * ss), pygame.SRCALPHA)
        big.blit(draw.gradient_round_rect((cw * ss, ch * ss), r * ss, (132, 112, 255), (58, 70, 190)), (0, 0))
        m = pygame.Surface(big.get_size(), pygame.SRCALPHA)
        cx, cy = cw * ss / 2, ch * ss / 2
        pygame.draw.rect(m, (255, 255, 255, 70), (6 * ss, 6 * ss, (cw - 12) * ss, (ch - 12) * ss), 2 * ss,
                         border_radius=max(2, r - 4) * ss)
        u = min(cw, ch) * ss * 0.3
        for k, a in ((1.0, 46), (0.66, 70), (0.34, 110)):
            pts = [(cx, cy - u * k), (cx + u * k * 0.85, cy), (cx, cy + u * k), (cx - u * k * 0.85, cy)]
            pygame.draw.polygon(m, (255, 255, 255, a), pts, max(2, ss * 2))
        pygame.draw.circle(m, (255, 255, 255, 150), (cx, cy), u * 0.1)
        for sx in (-1, 1):
            for sy in (-1, 1):
                pygame.draw.circle(m, (255, 255, 255, 90), (cx + sx * (cw / 2 - 16) * ss, cy + sy * (ch / 2 - 16) * ss), 2.5 * ss)
        sheen = [(0, 0), (cw * ss * 0.7, 0), (0, ch * ss * 0.5)]
        pygame.draw.polygon(m, (255, 255, 255, 22), sheen)
        big.blit(m, (0, 0))
        # keep the decoration inside the rounded corners
        clip = pygame.Surface(big.get_size(), pygame.SRCALPHA)
        pygame.draw.rect(clip, (255, 255, 255, 255), clip.get_rect(), border_radius=r * ss)
        big.blit(clip, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        edge = pygame.Surface(big.get_size(), pygame.SRCALPHA)
        pygame.draw.rect(edge, (200, 190, 255, 255), edge.get_rect(), 2 * ss, border_radius=r * ss)
        big.blit(edge, (0, 0))
        self.back = pygame.transform.smoothscale(big, (cw, ch))
        self.shadow = draw.shadow_surface((cw, ch), r, 10, 120)
        self.faces: dict[int, pygame.Surface] = {}
        self.faces_done: dict[int, pygame.Surface] = {}

    def _face(self, sym: int, matched: bool) -> pygame.Surface:
        store = self.faces_done if matched else self.faces
        surf = store.get(sym)
        if surf is not None:
            return surf
        cw, ch, r = self.cw, self.ch, self.radius
        color = art.symbol_color(sym)
        top = theme.mix(theme.SURFACE_2, color, 0.24)
        bottom = theme.mix(theme.BG_2, color, 0.09)
        surf = pygame.Surface((cw, ch), pygame.SRCALPHA)
        border = theme.mix(GREEN, (255, 255, 255), 0.1) if matched else theme.mix(color, (255, 255, 255), 0.2)
        surf.blit(draw.round_rect_surface((cw, ch), r, border), (0, 0))
        inner = pygame.Rect(3, 3, cw - 6, ch - 6)
        surf.blit(draw.gradient_round_rect(inner.size, r - 2, top, bottom), inner.topleft)
        size = int(min(cw, ch) * 0.7)
        surf.blit(draw.glow_surface(size, color, 0.34), (cw // 2 - size, ch // 2 - size), special_flags=pygame.BLEND_ADD)
        img = art.symbol(sym, size)
        surf.blit(img, img.get_rect(center=(cw // 2, ch // 2)))
        if matched:
            br = max(9, int(cw * 0.11))
            c = (cw - br - 7, br + 7)
            pygame.draw.circle(surf, GREEN, c, br)
            icons.draw_icon(surf, "check", c, int(br * 1.35), theme.TEXT_DARK, 2.6)
        store[sym] = surf
        return surf

    def _deal(self):
        syms = random.sample(range(len(art.SYMBOLS)), self.pairs) * 2
        random.shuffle(syms)
        self.cards: list[Card] = []
        for i, sym in enumerate(syms):
            col, row = i % self.cols, i // self.cols
            rect = pygame.Rect(self.x0 + col * (self.cw + self.gap), self.y0 + row * (self.ch + self.gap), self.cw, self.ch)
            card = Card(col, row, sym, rect)
            card.pop = 1.0
            self.cards.append(card)
        for s in set(syms):
            self._face(s, False)
            self._face(s, True)

    def card_at(self, col, row) -> Card:
        return self.cards[row * self.cols + col]

    # ------------------------------------------------------------------ rules
    def _set_state(self, name):
        self.state = name
        self.state_t = 0.0

    def _start_preview(self):
        self._set_state("preview")
        self.app.audio.play("whoosh", 0.35)
        for c in self.cards:
            c.target = 1.0
            c.delay = 0.04 * (c.col + c.row)

    def _end_preview(self):
        self._set_state("play")
        for c in self.cards:
            c.target = 0.0
            c.delay = 0.03 * (c.col + c.row)
        self.app.audio.play("whoosh", 0.25, pitch=0.8)

    def _flip_up(self, card: Card):
        card.target = 1.0
        card.delay = 0.0
        self.app.audio.play("swap", 0.7, pitch=random.uniform(0.95, 1.12))
        cx, cy = card.rect.center
        self.particles.emit(cx, card.rect.bottom - 4, 5, (255, 255, 255), speed=(30, 90), angle=(200, 340), life=(0.2, 0.4),
                            size=(1.5, 3), drag=3)

    def _release_mismatch(self):
        """Turn a wrong pair back over (also used when the player does not wait)."""
        if self.first and self.second and not self.first.matched:
            for c in (self.first, self.second):
                c.target = 0.0
                c.delay = 0.0
                c.shake = 0.0
        self.first = self.second = None
        self.mismatch_t = 0.0

    def pick(self, card: Card):
        if self.state != "play" or card.matched or card.target >= 1.0:
            return
        if self.second is not None:        # a wrong pair is still showing: dismiss it and carry on
            self._release_mismatch()
        if not self.clock_running:
            self.clock_running = True
        self._flip_up(card)
        if self.first is None:
            self.first = card
            return
        self.second = card
        self.moves += 1
        a, b = self.first, self.second
        if a.sym == b.sym:
            self._on_match(a, b)
        else:
            self.streak = 0
            self.mismatch_t = MISMATCH_HOLD
            for c in (a, b):
                c.shake = 0.55 + 1 / FLIP_SPEED
            self.app.audio.play("error", 0.45, pitch=1.2, cooldown=0.05)

    def _on_match(self, a: Card, b: Card):
        self.streak += 1
        self.best_streak = max(self.best_streak, self.streak)
        self.found += 1
        gain = 100 + 25 * min(self.streak - 1, 8)
        for k, c in enumerate((a, b)):
            c.matched = True
            c.celebrate = 1 / FLIP_SPEED * 0.85 + 0.05 * k
        a.gain = gain                   # shown once, between the two cards, when they light up
        a.partner, b.partner = b, a
        self.first = self.second = None
        self.score += gain
        self.hud_pop = 1.0
        if self.found == self.pairs:
            self._win()

    def _celebrate(self, c: Card):
        c.pop = 0.0
        c.glow = 1.0
        color = art.symbol_color(c.sym)
        cx, cy = c.rect.center
        self.particles.burst(cx, cy, color, 22, 0.9, colors=[color, theme.WHITE, theme.mix(color, theme.WHITE, 0.5)])
        self.particles.emit(cx, cy, 1, color, speed=(0, 0), life=(0.5, 0.5), size=(c.rect.w * 0.3, c.rect.w * 0.3),
                            end_size=1.8, kind="ring", drag=0)
        if c.gain and c.partner:
            mx = (cx + c.partner.rect.centerx) / 2
            my = (cy + c.partner.rect.centery) / 2
            self.floaters.add(mx, my - 6, f"+{c.gain}", theme.TEXT, 24, 1.0, 54)
            if self.streak >= 2:
                self.floaters.add(mx, my + 22, f"STREAK x{self.streak}", theme.AMBER, 14, 1.0, 40)
            c.gain = c.partner.gain = 0
        pitch = 1.0 + 0.07 * min(self.streak, 8)
        self.app.audio.play("match", 0.8, pitch=pitch, cooldown=0.06)

    def _win(self):
        self.clock_running = False
        self._set_state("win")
        par = PAR_TIME[self.mode]
        self.bonus = int(max(0.0, par - self.clock) * BONUS_RATE[self.mode])
        self.score += self.bonus
        total = self.score
        stats = [("Time", fmt_time(self.clock)), ("Moves", self.moves), ("Best streak", self.best_streak),
                 ("Time bonus", f"+{self.bonus}")]
        self.game_over(total, won=True, title="Board cleared", subtitle=f"{self.pairs} pairs in {self.moves} moves",
                       stats=stats, delay=2.4)

    # ------------------------------------------------------------------ input
    def _move_cursor(self, dx, dy):
        col, row = self.cursor
        for _ in range(max(self.cols, self.rows) + 1):
            col = (col + dx) % self.cols
            row = (row + dy) % self.rows
            c = self.card_at(col, row)
            if not c.matched:
                break
        else:
            return
        if [col, row] != self.cursor:
            self.cursor = [col, row]
            self.app.audio.play("hover", 0.5, cooldown=0.04)

    def _handle_input(self):
        inp = self.input
        if self.state == "intro":
            if self.preview_len > 0 and self.state_t > 0.35:
                self._start_preview()
            elif self.preview_len <= 0:
                self._set_state("play")
            return
        if self.state == "preview":
            if inp.any_pressed():
                self._end_preview()
            return
        if self.state != "play":
            return
        for name, dx, dy in (("left", -1, 0), ("right", 1, 0), ("up", 0, -1), ("down", 0, 1)):
            if inp.nav(name):
                self._move_cursor(dx, dy)
        if inp.mouse_moved:
            for c in self.cards:
                if c.rect.collidepoint(inp.mouse_pos):
                    self.cursor = [c.col, c.row]
                    break
        if inp.pressed("confirm"):
            self.pick(self.card_at(*self.cursor))
        elif inp.clicked(1):
            for c in self.cards:
                if c.rect.collidepoint(inp.mouse_pos):
                    self.cursor = [c.col, c.row]
                    self.pick(c)
                    break

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        self.state_t += dt
        self._handle_input()
        if self.state == "preview" and self.state_t > self.preview_len:
            self._end_preview()
        if self.clock_running:
            self.clock += dt
        if self.mismatch_t > 0 and self.second is not None:
            self.mismatch_t -= dt
            if self.mismatch_t <= 0:
                self._release_mismatch()
        for c in self.cards:
            if c.delay > 0:
                c.delay -= dt
            elif c.f != c.target:
                step = FLIP_SPEED * dt
                c.f = min(c.target, c.f + step) if c.target > c.f else max(c.target, c.f - step)
            if c.celebrate >= 0:
                c.celebrate -= dt
                if c.celebrate < 0:
                    self._celebrate(c)
            if c.shake > 0:
                c.shake = max(0.0, c.shake - dt)
            if c.pop < 1:
                c.pop = min(1.0, c.pop + dt / 0.55)
            c.glow = damp(c.glow, 0.0, 3.5, dt)
            hov = 1.0 if (self.cursor == [c.col, c.row] and self.state == "play" and not c.matched) else 0.0
            c.hover = damp(c.hover, hov, 16, dt)
        # keep the cursor smoothly gliding between cards
        tx, ty = self.card_at(*self.cursor).rect.center
        self.cursor_pos[0] = damp(self.cursor_pos[0], tx, 22, dt)
        self.cursor_pos[1] = damp(self.cursor_pos[1], ty, 22, dt)
        self.hud_pop = damp(self.hud_pop, 0.0, 6, dt)
        self.score_shown = damp(self.score_shown, self.score, 9, dt)
        if self.state == "win" and not self.reduced_motion and random.random() < dt * 14:
            x = random.randint(FIELD.x, FIELD.right)
            self.particles.emit(x, FIELD.y - 20, 3, theme.VIBRANT[random.randrange(10)], speed=(20, 120), angle=(60, 120),
                                life=(1.0, 1.8), size=(3, 6), gravity=260, drag=0.6, kind="square", spin=(-300, 300))

    # ------------------------------------------------------------------ drawing
    def _draw_card(self, surf, c: Card, ox=0, oy=0):
        ang = c.f * math.pi
        sx = abs(math.cos(ang))
        lift = math.sin(ang)
        base = 1.0 + 0.1 * lift + 0.05 * c.hover
        if c.pop < 1:
            base *= 1 + 0.16 * math.sin(c.pop * math.pi) * (1 - c.pop)
        elif c.matched and c.f >= 1:
            base *= 0.97
        wob = 0.0
        if 0 < c.shake <= 0.55 and not self.reduced_motion:      # shake only once the card is face up
            t = c.shake
            wob = math.sin(t * 55) * 7 * min(1.0, t / 0.4)
        dy = -8 * lift - 6 * c.hover
        if self.state == "win" and not self.reduced_motion:
            dy += -10 * max(0.0, math.sin(self.state_t * 7 - (c.col + c.row) * 0.7)) * clamp(1.5 - self.state_t / 2.2)
        if c.f > 0.5:
            img = self._face(c.sym, c.matched and c.celebrate < 0 and c.pop > 0.2)
        else:
            img = self.back
        w = max(2, int(self.cw * sx * base))
        h = int(self.ch * base)
        cx, cy = c.rect.centerx + wob + ox, c.rect.centery + dy + oy
        # soft shadow grows while the card is lifted
        sh = self.shadow
        shw, shh = (sh.get_width() * max(sx, 0.05) * base, sh.get_height() * base)
        if abs(shw - sh.get_width()) > 1 or abs(shh - sh.get_height()) > 1:
            sh = pygame.transform.scale(sh, (max(2, int(shw)), int(shh)))
        sy = 6 + 10 * lift + 3 * c.hover
        surf.blit(sh, sh.get_rect(center=(cx, c.rect.centery + sy + oy)))
        if w != self.cw or h != self.ch:
            img = pygame.transform.smoothscale(img, (w, h))
        surf.blit(img, img.get_rect(center=(cx, cy)))
        if c.shake > 0 and c.f > 0.9:
            a = min(1.0, c.shake / 0.4)
            q = int(a * 4) / 4
            if q > 0:
                draw.outline_rect(surf, pygame.Rect(0, 0, w, h).move(cx - w // 2, cy - h // 2),
                                  (*theme.RED, int(255 * q)), self.radius, 3)
        if c.glow > 0.03:
            color = art.symbol_color(c.sym)
            draw.glow(surf, (cx, cy), int(self.cw * (0.75 + 0.35 * (1 - c.glow))), color, 0.8 * c.glow)

    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        ox, oy = self.shake.offset
        pad = 16
        panel = self.board.inflate(pad * 2, pad * 2)
        draw.shadow(surf, panel.move(ox, oy), 26, 24, (0, 8), 120)
        draw.round_rect(surf, panel.move(ox, oy), (*theme.SURFACE, 170), 26, 1, (*theme.BORDER, 200))
        flipping = [c for c in self.cards if 0.02 < c.f < 0.98 or c.hover > 0.05 or c.pop < 1 or c.shake > 0]
        for c in self.cards:
            if c not in flipping:
                self._draw_card(surf, c, ox, oy)
        for c in flipping:
            self._draw_card(surf, c, ox, oy)
        self._draw_cursor(surf, ox, oy)
        self.draw_fx(surf)
        self._draw_hud(surf)

    def _draw_cursor(self, surf, ox, oy):
        if self.state != "play" or self.input.last_device not in ("keyboard", "gamepad"):
            return
        x, y = self.cursor_pos
        w, h = self.cw + 12, self.ch + 12
        pulse = 0.5 + 0.5 * math.sin(self.time * 6)
        draw.glow(surf, (x + ox, y + oy), int(max(w, h) * 0.8), theme.CYAN, 0.2 + 0.12 * pulse)
        rect = pygame.Rect(0, 0, w, h)
        rect.center = (round(x + ox), round(y + oy))
        draw.outline_rect(surf, rect, (*theme.CYAN, 255), self.radius + 5, 3)

    def _chip(self, surf, center, label, value, accent=theme.TEXT_DIM, w=150, pop=0.0):
        rect = pygame.Rect(0, 0, w, 58)
        rect.center = center
        draw.round_rect(surf, rect, (*theme.SURFACE, 215), 14, 1, (*theme.BORDER, 220))
        draw_vtext(surf, label.upper(), (rect.centerx, rect.y + 16), 12, accent, anchor="center")
        draw_vtext(surf, value, (rect.centerx, rect.y + 40), 22 + int(4 * pop), theme.TEXT, anchor="center", weight=1.05)

    def _draw_hud(self, surf):
        self._chip(surf, (170, 50), "Time", fmt_time(self.clock))
        self._chip(surf, (WIDTH - 170, 50), "Moves", str(self.moves))
        draw_vtext(surf, f"{int(round(self.score_shown)):,}", (WIDTH // 2, 46), 38 + int(5 * self.hud_pop),
                   theme.TEXT, anchor="center", weight=1.1, glow=self.info.color, glow_strength=0.55, shadow=True)
        draw_vtext(surf, "SCORE", (WIDTH // 2, 84), 12, theme.TEXT_DIM, anchor="center")
        self.draw_best(surf, (WIDTH - 32, 96), anchor="topright")
        # status pill: instructions first, then pairs found and the streak
        if self.state in ("intro", "preview"):
            txt = "MEMORISE THE CARDS" if self.preview_len > 0 else "FIND ALL THE PAIRS"
            icon = "eye"
        elif self.moves == 0 and not self.clock_running:
            txt, icon = "FIND ALL THE PAIRS", "search"
        elif self.streak >= 2:
            txt, icon = f"STREAK x{self.streak}   {self.found}/{self.pairs} PAIRS", "bolt"
        else:
            txt, icon = f"{self.found}/{self.pairs} PAIRS", "check"
        w = measure(txt, 14, 1.0) + 60
        rect = pygame.Rect(0, 0, w, 30)
        rect.center = (WIDTH // 2, 110)
        hot = self.streak >= 2
        draw.round_rect(surf, rect, (*theme.SURFACE, 220), 16, 1, theme.AMBER if hot else theme.BORDER)
        icons.draw_icon(surf, icon, (rect.x + 20, rect.centery), 16, theme.AMBER if hot else theme.TEXT_DIM)
        draw_vtext(surf, txt, (rect.x + 36, rect.centery), 14, theme.AMBER if hot else theme.TEXT, anchor="midleft", weight=1.0)
        if self.state == "preview":
            k = clamp(1 - self.state_t / max(self.preview_len, 0.01))
            bar = pygame.Rect(rect.x + 14, rect.bottom - 5, rect.w - 28, 3)
            draw.round_rect(surf, bar, (*theme.SURFACE_3, 220), 1)
            draw.round_rect(surf, (bar.x, bar.y, max(3, int(bar.w * k)), 3), theme.CYAN, 1)
            draw_vtext(surf, "ANY KEY TO SKIP", (170, 96), 11, theme.TEXT_FAINT, anchor="center")

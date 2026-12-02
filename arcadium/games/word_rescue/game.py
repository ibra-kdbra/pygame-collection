"""Word Rescue gameplay: guess the word before the balloons pop."""

from __future__ import annotations

import math
import random

import pygame

from ...config import WIDTH
from ...core.input import PAD_A, PAD_DOWN, PAD_LEFT, PAD_RIGHT, PAD_UP, PAD_Y
from ...core.tween import approach, clamp, damp, out_back
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_vtext, measure, vtext
from ..base import GameScene
from . import art, words

ACCENT = theme.ORANGE
BALLOONS = 6
PANEL = pygame.Rect(48, 112, 400, 576)
NET_Y = 504                         # local y of the net rim inside the panel
FULL_TOP = 224                      # explorer sprite top with every balloon
LAND_TOP = 322                      # ... and when resting in the net
CX = PANEL.w // 2

ROWS = ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"]
KEY_W, KEY_H, KEY_GAP = 58, 62, 8
KB_CENTER = 856
KB_Y = [404, 474, 544]
HINT_COST = 40
MAX_HINTS = 2
SLOT = [(-60, -18), (0, -42), (60, -18), (-30, 22), (30, 22), (0, -4)]   # balloon offsets around the cluster centre
DRAW_ORDER = [5, 3, 4, 0, 2, 1]


class Balloon:
    __slots__ = ("slot", "alive", "scale", "delay", "pop_t", "phase")

    def __init__(self, slot, delay):
        self.slot = slot
        self.alive = True
        self.scale = 0.0
        self.delay = delay
        self.pop_t = -1.0         # >= 0 while the balloon swells just before it bursts
        self.phase = random.uniform(0, math.tau)


class WordRescue(GameScene):
    @property
    def pausable(self):
        # P is a letter in this game: only Esc opens the pause menu
        keys = self.app.input.pressed_keys
        return not (pygame.K_p in keys and pygame.K_ESCAPE not in keys)

    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.mode = mode if mode in ("Mixed", "Animals", "Space", "Food") else "Mixed"
        self.pool = words.pool(self.mode)
        self.used: set[str] = set()
        self.backdrop = Backdrop(colors=(ACCENT, theme.PINK, theme.VIOLET), blob_strength=0.2)
        self.bg = art.scene_background(PANEL.w, PANEL.h, NET_Y)
        self.clouds = [[random.uniform(-60, PANEL.w), y, s, art.cloud(int(w), int(w * 0.34))]
                       for y, s, w in ((90, 9, 120), (200, 6, 150), (150, 12, 96))]
        self.balloon_imgs = [art.balloon(c) for c in art.BALLOON_COLORS]
        self.moods = {m: art.explorer(m) for m in ("neutral", "worried", "scared", "happy", "dizzy")}
        self.post = art.net_post()
        self._keys: dict[tuple, pygame.Surface] = {}
        self._build_layout()
        self.score = 0
        self.score_shown = 0.0
        self.words_solved = 0
        self.perfect = 0
        self.longest = 0
        self.hints_total = 0
        self.guesses = 0
        self.hud_pop = 0.0
        self.sag = 0.0
        self.sag_v = 0.0
        self.landed = False
        self.top_v = FULL_TOP
        self.cursor = [1, 4]           # row, column; row 3 is the hint button
        self.key_press = {}
        self.key_shake = {}
        self.slot_pop: list[float] = []
        self.audio.define("ws_pop", wave="noise", freq=2400, freq_end=500, duration=0.14, attack=0.001, decay=0.07,
                          sustain=0.0, release=0.05, volume=0.45, lowpass=0.55)
        self.audio.warm("pop", "pickup", "error", "win", "coin", "tick", "drop", "bounce", "ws_pop")
        self._new_word(first=True)

    # ------------------------------------------------------------------ layout
    def _build_layout(self):
        self.key_rects: dict[str, pygame.Rect] = {}
        for r, row in enumerate(ROWS):
            total = len(row) * KEY_W + (len(row) - 1) * KEY_GAP
            x = KB_CENTER - total // 2
            for ch in row:
                self.key_rects[ch] = pygame.Rect(x, KB_Y[r], KEY_W, KEY_H)
                x += KEY_W + KEY_GAP
        kb_right = KB_CENTER + (10 * KEY_W + 9 * KEY_GAP) // 2
        self.hint_rect = pygame.Rect(kb_right - 280, 316, 280, 48)
        self.mini_rect = pygame.Rect(KB_CENTER - (10 * KEY_W + 9 * KEY_GAP) // 2, 316, 280, 48)

    def _key_img(self, ch, state):
        k = (ch, state)
        img = self._keys.get(k)
        if img is None:
            img = art.key_sprite(ch, state, KEY_W, KEY_H)
            self._keys[k] = img
        return img

    # ------------------------------------------------------------------ words
    def _pick_word(self):
        longest = min(10, 6 + self.words_solved // 2)
        options = [(w, c) for w, c in self.pool if w not in self.used and len(w) <= longest]
        if not options:
            self.used.clear()
            options = [(w, c) for w, c in self.pool if len(w) <= longest]
        word, cat = random.choice(options)
        self.used.add(word)
        return word, cat

    def _new_word(self, first=False):
        self.word, self.category = self._pick_word()
        self.letters = [c.upper() for c in self.word]
        self.revealed: set[str] = set()
        self.wrong: set[str] = set()
        self.wrong_count = 0
        self.hints_used = 0
        self.slot_pop = [0.0] * len(self.letters)
        self.slot_delay = [0.0] * len(self.letters)
        self.state = "play"
        self.state_t = 0.0
        self.balloons = [Balloon(i, 0.1 + 0.09 * n) for n, i in enumerate((0, 1, 2, 3, 4, 5))]
        self.landed = False
        self.sag_v = 0.0
        self.sag = 0.0
        self.missed_show = False
        self.target_top = FULL_TOP
        if first:
            self.top_v = FULL_TOP + 40
        self.expression = "neutral"
        self.key_state: dict[str, str] = {}

    @property
    def alive(self) -> int:
        return sum(1 for b in self.balloons if b.alive)

    def _value(self) -> int:
        if self.state == "lose":
            return 0
        base = 60 + 12 * len(self.word) + 25 * self.alive - HINT_COST * self.hints_used
        return max(30, base) + 15 * min(self.words_solved, 10)

    def _unrevealed(self) -> list[str]:
        return sorted({c for c in self.letters if c not in self.revealed})

    # ------------------------------------------------------------------ actions
    def guess(self, ch: str):
        ch = ch.upper()
        if self.state != "play":
            return
        if ch in self.revealed or ch in self.wrong:
            self.key_shake[ch] = 0.3
            self.audio.play("tick", 0.4, pitch=0.7, cooldown=0.05)
            return
        self.guesses += 1
        self.key_press[ch] = 1.0
        if ch in self.letters:
            self._reveal(ch)
        else:
            self._miss(ch)

    def _slot_geometry(self):
        n = len(self.letters)
        slot_w = min(60, int((700 - 10 * (n - 1)) / n))
        total = n * slot_w + (n - 1) * 10
        x0 = KB_CENTER - total // 2
        return slot_w, x0

    def _slot_center(self, i):
        slot_w, x0 = self._slot_geometry()
        return x0 + i * (slot_w + 10) + slot_w / 2, 252

    def _reveal(self, ch, hinted=False):
        self.revealed.add(ch)
        self.key_state[ch] = "ok"
        n = 0
        for i, c in enumerate(self.letters):
            if c == ch:
                self.slot_pop[i] = 0.0
                self.slot_delay[i] = 0.07 * n
                n += 1
                x, y = self._slot_center(i)
                self.particles.burst(x, y, theme.GREEN, 10, 0.5)
        self.audio.play("pickup", 0.8, pitch=1.0 + 0.04 * min(len(self.revealed), 10))
        if not self._unrevealed():
            self._word_solved()
        elif not hinted:
            self.expression = "neutral" if self.alive > 2 else "worried"

    def _miss(self, ch):
        self.wrong.add(ch)
        self.key_state[ch] = "bad"
        self.key_shake[ch] = 0.45
        self.wrong_count += 1
        if self.wrong_count >= BALLOONS:
            self.state = "popping"        # the last balloon is bursting: no more input until the fall starts
        alive = [b for b in self.balloons if b.alive and b.pop_t < 0]
        b = random.choice(alive)
        b.pop_t = 0.0
        self.audio.play("error", 0.35, pitch=0.8)
        self.shake.add(0.12)

    def _pop(self, b: Balloon):
        """The balloon bursts: particles, ring, scraps and a drop of the whole rig."""
        b.alive = False
        x, y = self._balloon_pos(b)
        color = art.BALLOON_COLORS[b.slot]
        self.particles.burst(x + PANEL.x, y + PANEL.y, color, 22, 1.0, colors=[color, theme.WHITE, theme.shade(color, 1.4)])
        self.particles.emit(x + PANEL.x, y + PANEL.y, 1, color, speed=(0, 0), life=(0.35, 0.35), size=(14, 14), end_size=3.2,
                            kind="ring", drag=0)
        self.particles.emit(x + PANEL.x, y + PANEL.y, 7, color, speed=(60, 180), life=(0.8, 1.3), size=(3, 6), gravity=520,
                            drag=1.5, kind="square", spin=(-400, 400))
        self.audio.play("pop", 1.0, pitch=random.uniform(0.85, 1.05))
        self.audio.play("ws_pop", 0.9, pitch=random.uniform(0.9, 1.1))
        self.shake.add(0.2)
        self.hud_pop = 0.6
        left = self.alive
        if self.state != "win":
            self.target_top = FULL_TOP + (LAND_TOP - FULL_TOP) * (BALLOONS - left) / BALLOONS
            self.top_v -= 8              # a little jolt makes the pop feel like a loss of lift
            self.expression = "scared" if left <= 1 else "worried" if left <= 3 else "neutral"
        if left == 0:
            self._word_lost()

    def _word_lost(self):
        self.state = "lose"
        self.state_t = 0.0
        self.expression = "scared"
        self.audio.play("lose", 0.5, pitch=1.2)

    def _land(self):
        self.landed = True
        self.sag_v = 360.0
        self.expression = "dizzy"
        px = PANEL.x + CX
        self.particles.emit(px, PANEL.y + NET_Y - 10, 14, (230, 220, 255), speed=(40, 160), angle=(190, 350), life=(0.4, 0.8),
                            size=(2, 4), drag=3)
        self.audio.play("drop", 0.8)
        self.audio.play("bounce", 0.8, pitch=0.8)
        self.shake.add(0.3)

    def _word_solved(self):
        self.state = "win"
        self.state_t = 0.0
        self.expression = "happy"
        gain = self._value()
        self.score += gain
        self.hud_pop = 1.0
        self.words_solved += 1
        self.longest = max(self.longest, len(self.word))
        if self.wrong_count == 0:
            self.perfect += 1
        self.target_top = FULL_TOP - 34
        n = len(self.letters)
        for i in range(n):
            x, y = self._slot_center(i)
            self.particles.sparks(x, y - 10, theme.AMBER, 6, direction=270, spread=70)
        cx, cy = KB_CENTER, 252
        self.floaters.add(cx, cy + 62, f"+{gain}", theme.AMBER, 34, 1.3, 40)
        if self.words_solved >= 2:
            self.floaters.add(cx, cy + 100, f"STREAK x{self.words_solved}", theme.TEXT, 16, 1.3, 30)
        self.particles.burst(PANEL.x + CX, PANEL.y + 190, theme.AMBER, 30, 1.2, colors=theme.VIBRANT)
        self.flash.trigger(theme.AMBER, 0.12)
        self.audio.play("win", 0.8)
        self.audio.play("coin", 0.7, pitch=1.2)

    def _end_run(self):
        self.state = "over"
        self.missed_show = True
        stats = [("Words", self.words_solved), ("Longest", self.longest or "-"), ("Hints", self.hints_total),
                 ("Perfect", self.perfect)]
        self.game_over(self.score, title="Soft landing", subtitle=f"The word was {self.word.upper()}", stats=stats, delay=0.6)

    def use_hint(self):
        left = self._unrevealed()
        if self.state != "play" or self.hints_used >= MAX_HINTS or len(left) <= 1:
            self.audio.play("error", 0.3, pitch=1.3, cooldown=0.1)
            return
        letter = random.choice(left)
        self.hints_used += 1
        self.hints_total += 1
        x, y = self._slot_center(self.letters.index(letter))
        self.floaters.add(x, y + 52, f"-{HINT_COST}", theme.TEXT_DIM, 18, 0.9, 16)
        self.particles.sparks(x, y, theme.AMBER, 8, direction=270, spread=80)
        self.audio.play("powerup", 0.5, pitch=1.2)
        self.hud_pop = 0.5
        self._reveal(letter, hinted=True)

    # ------------------------------------------------------------------ geometry of the rig
    def _balloon_pos(self, b: Balloon):
        """Position of a balloon (panel-local) with the shared sway applied."""
        sway = 0.0 if self.reduced_motion else math.sin(self.time * 0.9) * 0.07
        kx, ky = self._knot()
        ox, oy = SLOT[b.slot]
        bob = 0.0 if self.reduced_motion else 3.0
        ox += math.sin(self.time * 1.5 + b.phase) * bob
        oy += math.cos(self.time * 1.2 + b.phase) * bob
        c, s = math.cos(sway), math.sin(sway)
        return kx + ox * c - (oy - 84) * s, ky + ox * s + (oy - 84) * c

    def _knot(self):
        sway = 0.0 if self.reduced_motion else math.sin(self.time * 0.7) * 7
        return CX + sway, self.top_v - 14

    # ------------------------------------------------------------------ input
    def _key_at(self, p):
        for ch, r in self.key_rects.items():
            if r.collidepoint(p):
                return ch
        return None

    def _move_cursor(self, dr, dc):
        r, c = self.cursor
        if r == 3:
            if dr < 0:
                self.cursor = [2, 3]
            return
        if dc:
            n = len(ROWS[r])
            c = (c + dc) % n
        if dr:
            nr = max(0, r + dr)
            if nr > 2:
                self.cursor = [3, 0]
                self.audio.play("hover", 0.5, cooldown=0.04)
                return
            c = min(len(ROWS[nr]) - 1, c)
            r = nr
        self.cursor = [r, c]
        self.audio.play("hover", 0.5, cooldown=0.04)

    def _handle_input(self):
        inp = self.input
        if self.state not in ("play",):
            return
        for k in range(pygame.K_a, pygame.K_z + 1):
            if inp.key_pressed(k):
                self.guess(chr(k))
        pad = inp.pressed_pad
        for key, pad_btn, dr, dc in ((pygame.K_LEFT, PAD_LEFT, 0, -1), (pygame.K_RIGHT, PAD_RIGHT, 0, 1),
                                     (pygame.K_UP, PAD_UP, -1, 0), (pygame.K_DOWN, PAD_DOWN, 1, 0)):
            if inp.key_pressed(key) or pad_btn in pad:
                self._move_cursor(dr, dc)
        if inp.key_pressed(pygame.K_TAB) or PAD_Y in pad:
            self.use_hint()
        if inp.key_pressed(pygame.K_RETURN) or inp.key_pressed(pygame.K_SPACE) or PAD_A in pad:
            r, c = self.cursor
            if r == 3:
                self.use_hint()
            else:
                self.guess(ROWS[r][c])
        if inp.clicked(1):
            ch = self._key_at(inp.mouse_pos)
            if ch:
                for r, row in enumerate(ROWS):
                    if ch in row:
                        self.cursor = [r, row.index(ch)]
                self.guess(ch)
            elif self.hint_rect.collidepoint(inp.mouse_pos):
                self.use_hint()

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        self.state_t += dt
        self._handle_input()
        for c in self.clouds:
            c[0] += c[2] * dt
            if c[0] > PANEL.w + 20:
                c[0] = -c[3].get_width()
        # balloons: spawn growth and pop swell
        for b in self.balloons:
            if not b.alive:
                continue
            if b.delay > 0:
                b.delay -= dt
            elif b.scale < 1:
                b.scale = min(1.0, b.scale + dt * 4.0)
            if b.pop_t >= 0:
                b.pop_t += dt
                if b.pop_t > 0.09:
                    self._pop(b)
        for i in range(len(self.slot_pop)):
            if self.slot_delay[i] > 0:
                self.slot_delay[i] -= dt
            elif self.slot_pop[i] < 1:
                self.slot_pop[i] = min(1.0, self.slot_pop[i] + dt / 0.35)
        for d in (self.key_press, self.key_shake):
            for k in list(d):
                d[k] = max(0.0, d[k] - dt * (4 if d is self.key_press else 1))
                if d[k] <= 0:
                    del d[k]
        # explorer height follows the balloons
        if self.state == "lose":
            if not self.landed:
                self.top_v = approach(self.top_v, LAND_TOP, (30 + 50 * min(1.0, self.state_t / 0.8)) * dt)
                if self.top_v >= LAND_TOP:
                    self._land()
            else:
                self.top_v = LAND_TOP + self.sag * 0.7
                if self.state_t > 3.2 and self.state == "lose":
                    self._end_run()
        elif self.state == "win":
            self.top_v = damp(self.top_v, self.target_top, 5, dt)
            if self.state_t > 1.5:
                self._new_word()
        else:
            self.top_v = damp(self.top_v, self.target_top, 4, dt)
        # net spring
        target = 6.0 if self.landed else 0.0
        self.sag_v += (-110 * (self.sag - target) - 5.5 * self.sag_v) * dt
        self.sag += self.sag_v * dt
        self.hud_pop = damp(self.hud_pop, 0.0, 6, dt)
        self.score_shown = damp(self.score_shown, self.score, 8, dt)
        if self.state == "win" and not self.reduced_motion and random.random() < dt * 14:
            self.particles.emit(random.randint(PANEL.x + 40, PANEL.right - 40), PANEL.y + 30, 2, theme.AMBER,
                                speed=(20, 90), angle=(60, 120), life=(1.0, 1.6), size=(3, 5), gravity=240, drag=0.6,
                                kind="square", spin=(-300, 300), colors=theme.VIBRANT)

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        ox, oy = self.shake.offset
        self._draw_scene(surf, ox, oy)
        self._draw_word(surf)
        self._draw_hint_row(surf)
        self._draw_keyboard(surf)
        self.draw_fx(surf)
        self._draw_hud(surf)

    # -- scene -----------------------------------------------------------------
    def _draw_net(self, surf, base):
        """Two posts with a sagging mesh between them."""
        bx, by = base
        left, right = 64, PANEL.w - 64
        rim_y = NET_Y - 36
        sag = max(-10.0, min(46.0, self.sag + (10 if self.landed else 0)))
        n = 11
        top = []
        low = []
        for i in range(n + 1):
            t = i / n
            s = math.sin(math.pi * t)
            x = left + (right - left) * t
            top.append((bx + x, by + rim_y + sag * 0.35 * s))
            low.append((bx + left + 26 + (right - left - 52) * t, by + rim_y + 44 + sag * s))
        mesh = (236, 232, 255)
        for a, b in zip(top, low, strict=False):
            pygame.draw.aaline(surf, mesh, a, b)
        for a, b in zip(top[:-1], low[1:], strict=False):
            pygame.draw.aaline(surf, (170, 164, 214), a, b)
        for k in (0.34, 0.67):
            pts = [(top[i][0] + (low[i][0] - top[i][0]) * k, top[i][1] + (low[i][1] - top[i][1]) * k) for i in range(n + 1)]
            pygame.draw.aalines(surf, (200, 196, 240), False, pts)
        pygame.draw.aalines(surf, theme.WHITE, False, top)
        pygame.draw.aalines(surf, (214, 210, 246), False, low)
        for x in (left, right):
            surf.blit(self.post, (bx + x - 7, by + rim_y - 8))
            pygame.draw.rect(surf, (214, 210, 246), (bx + x - 7 + 4, by + rim_y + 44, 6, NET_Y - rim_y - 30), border_radius=3)

    def _draw_scene(self, surf, ox, oy):
        px, py = PANEL.x + ox, PANEL.y + oy
        draw.shadow(surf, PANEL.move(ox, oy), 22, 26, (0, 10), 150)
        surf.blit(self.bg, (px, py))
        prev_clip = surf.get_clip()
        surf.set_clip(PANEL.move(ox, oy))      # clouds and balloons never leave the window
        for x, y, _s, img in self.clouds:
            surf.blit(img, (px + x, py + y))
        base = (px, py)
        self._draw_net(surf, base)
        kx, ky = self._knot()
        # strings first, then balloons, so balloons overlap the lines
        alive = [b for b in self.balloons if b.alive]
        for b in alive:
            bxp, byp = self._balloon_pos(b)
            sc = out_back(clamp(b.scale)) if b.pop_t < 0 else 1.0
            sc = max(0.01, sc)
            pygame.draw.aaline(surf, (240, 236, 255), (px + bxp, py + byp + 36 * sc), (px + kx, py + ky))
        if alive:
            pygame.draw.circle(surf, (255, 214, 110), (px + kx, py + ky), 4)
        for slot in DRAW_ORDER:
            b = self.balloons[slot]
            if not b.alive:
                continue
            bxp, byp = self._balloon_pos(b)
            sc = out_back(clamp(b.scale))
            if b.pop_t >= 0:
                sc *= 1 + 0.28 * min(1.0, b.pop_t / 0.09)
            img = self.balloon_imgs[b.slot]
            if abs(sc - 1) > 0.02:
                w = max(2, int(img.get_width() * sc))
                h = max(2, int(img.get_height() * sc))
                img = pygame.transform.smoothscale(img, (w, h))
            surf.blit(img, img.get_rect(center=(px + bxp, py + byp)))
            if b.pop_t >= 0:
                pygame.draw.circle(surf, theme.WHITE, (px + bxp - 14, py + byp - 18), 3)
        self._draw_explorer(surf, px, py, kx, ky, bool(alive))
        surf.set_clip(prev_clip)

    def _draw_explorer(self, surf, px, py, kx, ky, holding):
        k = art.ES
        top = self.top_v
        ex = kx - 50 * k if holding else CX - 50 * k
        sprite = self.moods[self.expression]
        sx0 = px + ex
        sy0 = py + top
        # legs: swing gently, kick when scared, stand still in the net
        scared = self.expression == "scared"
        swing = 0 if self.reduced_motion else math.sin(self.time * (5.0 if scared else 1.6)) * (0.45 if scared else 0.22)
        if self.landed:
            swing = 0.0
        for side, hx in ((-1, 44), (1, 56)):
            ang = swing * side
            hip = (sx0 + hx * k, sy0 + 108 * k)
            foot = (hip[0] + math.sin(ang) * 26 * k, hip[1] + math.cos(ang) * 26 * k)
            draw.line(surf, art.PANTS, hip, foot, 8)
            pygame.draw.ellipse(surf, art.BOOT, (foot[0] - 8 + side * 2, foot[1] - 3, 17, 10))
        surf.blit(sprite, (sx0, sy0))
        for side, hx in ((-1, 33), (1, 67)):
            sh = (sx0 + hx * k, sy0 + 74 * k)
            if holding:
                hand = (sx0 + (50 + side * 44) * k, sy0 + 40 * k)
                draw.line(surf, (236, 232, 255), hand, (px + kx, py + ky), 2)
            else:
                lift = -16 if self.expression == "dizzy" else 14
                hand = (sh[0] + side * 22 * k, sh[1] + lift * k)
            draw.line(surf, art.SHIRT, sh, hand, 9)
            pygame.draw.circle(surf, art.SKIN, hand, 6)

    # -- word ------------------------------------------------------------------
    def _draw_word(self, surf):
        # category + length pill
        label = f"{words.LABELS[self.category].upper()}  /  {len(self.letters)} LETTERS"
        w = measure(label, 14, 1.0) + 44
        pill = pygame.Rect(0, 0, w, 32)
        pill.center = (KB_CENTER, 176)
        draw.round_rect(surf, pill, (*theme.SURFACE, 225), 16, 1, theme.BORDER)
        icons.draw_icon(surf, "sparkle", (pill.x + 20, pill.centery), 15, ACCENT)
        draw_vtext(surf, label, (pill.x + 34, pill.centery), 14, theme.TEXT, anchor="midleft", weight=1.0)
        slot_w, x0 = self._slot_geometry()
        show_all = self.state in ("lose", "over")
        revealing_all = self.landed or self.state == "over"
        for i, ch in enumerate(self.letters):
            cx = x0 + i * (slot_w + 10) + slot_w / 2
            cy = 252
            known = ch in self.revealed
            bar = pygame.Rect(0, 0, slot_w, 6)
            bar.center = (cx, cy + 36)
            if known:
                draw.round_rect(surf, bar, theme.GREEN, 3)
            elif show_all and revealing_all:
                draw.round_rect(surf, bar, ACCENT, 3)
            else:
                draw.round_rect(surf, bar, theme.SURFACE_3, 3)
            if known or (show_all and revealing_all):
                color = theme.TEXT if known else ACCENT
                p = self.slot_pop[i] if known else 1.0
                if p <= 0 and self.slot_delay[i] > 0:
                    continue
                img = vtext(ch, 46, color, 1.25)
                k = out_back(clamp(p))
                if k < 0.98 or k > 1.02:
                    img = pygame.transform.smoothscale(img, (max(2, int(img.get_width() * (0.4 + 0.6 * k))),
                                                              max(2, int(img.get_height() * (0.4 + 0.6 * k)))))
                surf.blit(img, img.get_rect(center=(cx, cy)))
                if known and p < 1:
                    draw.glow(surf, (cx, cy), 46, theme.GREEN, 0.5 * (1 - p))

    def _draw_hint_row(self, surf):
        # balloon tally: filled = flying, outlined with a cross = popped
        r = self.mini_rect
        draw_vtext(surf, "BALLOONS", (r.x, r.y + 6), 11, theme.TEXT_DIM)
        for i in range(BALLOONS):
            cx, cy = r.x + 12 + i * 30, r.y + 34
            b = self.balloons[i]
            if b.alive:
                pygame.draw.circle(surf, art.BALLOON_COLORS[i], (cx, cy), 10)
                pygame.draw.circle(surf, theme.mix(art.BALLOON_COLORS[i], theme.WHITE, 0.6), (cx - 3, cy - 3), 3)
            else:
                draw.circle(surf, theme.TEXT_FAINT, (cx, cy), 10, 2)
                icons.draw_icon(surf, "close", (cx, cy), 10, theme.TEXT_FAINT, 2.4)
        # hint button
        h = self.hint_rect
        enabled = self.state == "play" and self.hints_used < MAX_HINTS and len(self._unrevealed()) > 1
        hov = h.collidepoint(self.input.mouse_pos) and self.input.last_device == "mouse" and enabled
        focus = self.cursor[0] == 3 and self.input.last_device in ("keyboard", "gamepad")
        bg = theme.mix(theme.SURFACE, theme.SURFACE_2, 1.0 if hov else 0.0)
        draw.round_rect(surf, h, (*bg, 235), 14, 1, ACCENT if (hov or focus) and enabled else theme.BORDER)
        col = theme.AMBER if enabled else theme.TEXT_FAINT
        icons.draw_icon(surf, "bulb", (h.x + 26, h.centery), 22, col)
        draw_vtext(surf, "HINT", (h.x + 50, h.centery), 15, theme.TEXT if enabled else theme.TEXT_FAINT, anchor="midleft", weight=1.0)
        left = MAX_HINTS - self.hints_used
        for i in range(MAX_HINTS):
            draw.circle(surf, theme.AMBER if i < left else theme.SURFACE_3, (h.x + 134 + i * 16, h.centery), 5)
        draw_vtext(surf, f"-{HINT_COST}", (h.x + 178, h.centery), 12, theme.TEXT_DIM, anchor="midleft")
        kw = measure("TAB", 11, 1.0) + 14
        kr = pygame.Rect(0, 0, kw, 22)
        kr.midright = (h.right - 12, h.centery)
        draw.round_rect(surf, kr, theme.SURFACE_3, 6)
        draw_vtext(surf, "TAB", kr.center, 11, theme.TEXT_DIM, anchor="center", weight=1.0)
        if focus:
            draw.outline_rect(surf, h.inflate(10, 10), (*theme.CYAN, 255), 18, 3)

    def _draw_keyboard(self, surf):
        inp = self.input
        show_cursor = inp.last_device in ("keyboard", "gamepad") and self.state == "play"
        hover = self._key_at(inp.mouse_pos) if inp.last_device in ("mouse", "touch") else None
        for ch, rect in self.key_rects.items():
            state = self.key_state.get(ch, "idle")
            img = self._key_img(ch, state)
            r = rect.copy()
            press = self.key_press.get(ch, 0.0)
            if ch == hover and state == "idle":
                r.y -= 3
            if self.key_shake.get(ch):
                r.x += int(math.sin(self.key_shake[ch] * 60) * 4 * min(1.0, self.key_shake[ch] / 0.3))
            if press > 0.01:
                s = 1 - 0.1 * press
                scaled = pygame.transform.smoothscale(img, (int(KEY_W * s), int(KEY_H * s)))
                surf.blit(scaled, scaled.get_rect(center=r.center))
            else:
                surf.blit(img, r)
            if ch == hover and state == "idle":
                draw.outline_rect(surf, r.inflate(4, 4), (*ACCENT, 230), 14, 2)
        if show_cursor and self.cursor[0] < 3:
            ch = ROWS[self.cursor[0]][self.cursor[1]]
            r = self.key_rects[ch]
            pulse = 0.5 + 0.5 * math.sin(self.time * 6)
            draw.glow(surf, r.center, 52, theme.CYAN, 0.25 + 0.15 * pulse)
            draw.outline_rect(surf, r.inflate(10, 10), (*theme.CYAN, 255), 16, 3)
        draw_vtext(surf, "TYPE A LETTER OR CLICK A KEY", (KB_CENTER, 650), 12, theme.TEXT_FAINT, anchor="center")

    # -- HUD -------------------------------------------------------------------
    def _chip(self, surf, center, label, value, w=170):
        rect = pygame.Rect(0, 0, w, 58)
        rect.center = center
        draw.round_rect(surf, rect, (*theme.SURFACE, 215), 14, 1, (*theme.BORDER, 220))
        draw_vtext(surf, label.upper(), (rect.centerx, rect.y + 16), 12, theme.TEXT_DIM, anchor="center")
        draw_vtext(surf, value, (rect.centerx, rect.y + 40), 22, theme.TEXT, anchor="center", weight=1.05)

    def _draw_hud(self, surf):
        self._chip(surf, (170, 50), "Words", str(self.words_solved))
        self._chip(surf, (WIDTH - 170, 50), "This word", f"{self._value():,}")
        draw_vtext(surf, f"{int(round(self.score_shown)):,}", (WIDTH // 2, 46), 38 + int(5 * self.hud_pop), theme.TEXT,
                   anchor="center", weight=1.1, glow=ACCENT, glow_strength=0.55, shadow=True)
        draw_vtext(surf, "SCORE", (WIDTH // 2, 84), 12, theme.TEXT_DIM, anchor="center")
        self.draw_best(surf, (WIDTH - 32, 96), anchor="topright")
        if self.guesses == 0 and self.words_solved == 0:
            txt, icon = "GUESS THE HIDDEN WORD", "help"
        elif self.words_solved >= 2:
            txt, icon = f"STREAK x{self.words_solved}", "bolt"
        else:
            txt, icon = f"WORD {self.words_solved + 1}", "star"
        w = measure(txt, 14, 1.0) + 58
        rect = pygame.Rect(0, 0, w, 30)
        rect.center = (WIDTH // 2, 108)
        hot = self.words_solved >= 2
        draw.round_rect(surf, rect, (*theme.SURFACE, 225), 15, 1, theme.AMBER if hot else theme.BORDER)
        icons.draw_icon(surf, icon, (rect.x + 20, rect.centery), 16, theme.AMBER if hot else theme.TEXT_DIM)
        draw_vtext(surf, txt, (rect.x + 36, rect.centery), 14, theme.AMBER if hot else theme.TEXT, anchor="midleft", weight=1.0)

"""Circuit Siege gameplay scene: map select, building, waves and HUD."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp, out_cubic
from ...gfx import draw, icons, theme
from ...gfx.text import draw_paragraph, draw_text, draw_vtext, measure
from ..base import GameScene
from . import art, maps, sim
from .data import (CELL, COLS, ENEMIES, MAX_WAVES, MODE_HINT, MODE_LABEL, ROWS, TOWER_ORDER, TOWERS, tower_stats)

GX, GY = 24, 84
GW, GH = COLS * CELL, ROWS * CELL
GRID = pygame.Rect(GX, GY, GW, GH)
PANEL = pygame.Rect(924, 84, 332, 600)
SHOP = [pygame.Rect(936 + i * 63, 112, 56, 70) for i in range(5)]
INFO = pygame.Rect(936, 192, 308, 290)
PREVIEW = pygame.Rect(936, 492, 308, 120)
NEXT = pygame.Rect(936, 622, 308, 62)
SPEED = pygame.Rect(1146, 16, 110, 52)
BTN_UP = pygame.Rect(INFO.x + 10, INFO.bottom - 62, 142, 54)
BTN_SELL = pygame.Rect(INFO.right - 152, INFO.bottom - 62, 142, 54)
BTN_MODE = pygame.Rect(INFO.x + 10, INFO.bottom - 116, INFO.w - 20, 44)
BTN_BUILD = pygame.Rect(INFO.x + 10, INFO.bottom - 62, INFO.w - 20, 54)
ACCENT = theme.GREEN
CARD_W, CARD_H = 340, 272


class CircuitSiege(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.endless = mode == "Endless"
        self.state = "select" if not self.endless else "play"
        self.battle: sim.Battle | None = None
        self.map_def = maps.ENDLESS_MAP
        self.board: pygame.Surface | None = None
        self.static: pygame.Surface | None = None
        self.sel_idx = max(0, min(len(maps.MAPS) - 1, int(self.data.get("last_map", 0))))
        self.card_hover = -1
        self.place_kind: str | None = None
        self.cursor = (COLS // 2, ROWS // 2)
        self.cursor_on = False
        self.sel_tower: sim.Tower | None = None
        self.speed = 1
        self.hover_id: str | None = None
        self.banner: list | None = None
        self.shake_lives = 0.0
        self.money_show = 0.0
        self.msg = ""
        self.msg_t = 0.0
        self.touch_armed = False
        self.invalid_overlay: pygame.Surface | None = None
        self.invalid_key = None
        self.towers_version = 0
        self._rep: dict = {}
        self.max_towers = 0
        self.ended = False
        self.boss_warned = False
        a = self.app.audio
        a.define("td_pulse", wave="square", freq=1500, freq_end=800, duration=0.05, volume=0.06, duty=0.25)
        a.define("td_rail", wave="saw", freq=1100, freq_end=70, duration=0.3, volume=0.2, lowpass=0.5)
        a.define("td_mortar", wave="noise", freq=260, freq_end=90, duration=0.18, volume=0.22, lowpass=0.15)
        a.define("td_boom", wave="noise", freq=150, freq_end=40, duration=0.32, volume=0.28, lowpass=0.1)
        a.define("td_arc", wave="saw", freq=2400, freq_end=500, duration=0.1, volume=0.1, vibrato=3, vibrato_rate=40)
        a.define("td_build", wave="triangle", freq=300, freq_end=760, duration=0.12, volume=0.32)
        a.define("td_field", wave="sine", freq=180, freq_end=360, duration=0.12, volume=0.1)
        a.warm("td_pulse", "td_rail", "td_boom", "td_build", "coin", "hurt")
        auto = self.data.pop("autostart", None)
        if self.endless:
            self._start(maps.ENDLESS_MAP)
        elif isinstance(auto, int) and 0 <= auto < len(maps.MAPS):
            self._start(maps.MAPS[auto])

    def restart(self) -> None:
        """Retry the board that was being played instead of returning to the board list."""
        if not self.endless and self.battle is not None:
            self.data["autostart"] = maps.MAPS.index(self.map_def)
            self.save()
        super().restart()

    # ------------------------------------------------------------------ setup
    def _start(self, map_def) -> None:
        self.map_def = map_def
        self.battle = sim.Battle(map_def, self.endless)
        self.board = art.bake_board(map_def)
        self.static = self._bake_static()
        self.state = "play"
        self.money_show = self.battle.money
        self.cursor = (COLS // 2, ROWS // 2)
        self.place_kind = None
        self.sel_tower = None
        self.banner = ["BUILD YOUR DEFENCES", "Pick a tower, then a tile. Press N when ready.", 4.0, 4.0]
        if not self.endless:
            self.data["last_map"] = maps.MAPS.index(map_def)
            self.save()

    def _bake_static(self) -> pygame.Surface:
        """Background, panel cards and HUD pill frames never change: draw them once."""
        bg = pygame.Surface((WIDTH, HEIGHT))
        bg.blit(draw.vgradient((WIDTH, HEIGHT), (14, 22, 36), theme.BG), (0, 0))
        draw.round_rect(bg, PANEL, theme.SURFACE, 16, 1, theme.BORDER)
        draw.round_rect(bg, INFO, theme.SURFACE_2, 14, 1, theme.BORDER)
        draw.round_rect(bg, PREVIEW, theme.SURFACE_2, 14, 1, theme.BORDER)
        wide = 190 if self.endless else 150
        for rect in ((24, 16, 130, 52), (166, 16, 170, 52), (348, 16, 170, 52), (530, 16, wide, 52)):
            draw.round_rect(bg, rect, theme.SURFACE, 14, 1, theme.BORDER)
        return bg

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _cell_at(pos):
        if not GRID.collidepoint(pos):
            return None
        return (pos[0] - GX) // CELL, (pos[1] - GY) // CELL

    def _say(self, text: str, color=theme.TEXT_DIM) -> None:
        self.msg, self.msg_t, self.msg_color = text, 2.2, color

    msg_color = theme.TEXT_DIM

    def _score_now(self) -> int:
        b = self.battle
        if b is None:
            return 0
        done = b.wave - (1 if b.wave_open else 0)
        if self.endless:
            return done * 1000 + b.kills
        return done * 100 + b.kills * 5 + b.lives * 50 + (1500 if b.won else 0)

    def _stars(self) -> int:
        lives = self.battle.lives
        if lives >= 18:
            return 3
        return 2 if lives >= 10 else 1

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.state == "select":
            self._update_select()
            return
        b = self.battle
        self.msg_t = max(0.0, self.msg_t - dt)
        self.shake_lives = max(0.0, self.shake_lives - dt * 3)
        self.money_show = damp(self.money_show, b.money, 14, dt)
        if self.banner:
            self.banner[2] -= dt
            if self.banner[2] <= 0:
                self.banner = None
        if self.over:
            return
        self._input(dt)
        if self.frozen:
            return
        sim_dt = dt * self.speed
        steps = max(1, math.ceil(sim_dt / (1 / 40)))
        for _ in range(steps):
            b.update(sim_dt / steps)
        self._events()
        self.max_towers = max(self.max_towers, len(b.towers))
        self.score = self._score_now()
        if (b.won or b.lost) and not self.over:
            self._finish()

    # ------------------------------------------------------------------ map select
    def _card_rect(self, i: int) -> pygame.Rect:
        col, row = i % 3, i // 3
        x0 = (WIDTH - (3 * CARD_W + 40)) // 2
        return pygame.Rect(x0 + col * (CARD_W + 20), 98 + row * (CARD_H + 14), CARD_W, CARD_H)

    def _update_select(self):
        inp = self.input
        n = len(maps.MAPS)
        if inp.nav("right"):
            self.sel_idx = (self.sel_idx + 1) % n
            self.audio.play("tick")
        if inp.nav("left"):
            self.sel_idx = (self.sel_idx - 1) % n
            self.audio.play("tick")
        if inp.nav("down"):
            self.sel_idx = (self.sel_idx + 3) % n
            self.audio.play("tick")
        if inp.nav("up"):
            self.sel_idx = (self.sel_idx - 3) % n
            self.audio.play("tick")
        if inp.mouse_moved or inp.clicked(1):
            for i in range(n):
                if self._card_rect(i).collidepoint(inp.mouse_pos):
                    if self.card_hover != i:
                        self.audio.play("hover", 0.5)
                    self.card_hover = i
                    self.sel_idx = i
                    break
            else:
                self.card_hover = -1
        go = inp.pressed("confirm")
        if inp.clicked(1) and self._card_rect(self.sel_idx).collidepoint(inp.mouse_pos):
            go = True
        if go:
            self.audio.play("click")
            self._start(maps.MAPS[self.sel_idx])

    # ------------------------------------------------------------------ input
    def _input(self, dt):
        inp, b = self.input, self.battle
        mouse_dev = inp.last_device in ("mouse", "touch")
        mp = inp.mouse_pos
        self.hover_id = self._hit_id(mp) if mouse_dev else None
        # keyboard cursor: arrow keys only, because WASD letters are taken by hotkeys (S = sell)
        moved = False
        for key, dc, dr in ((pygame.K_LEFT, -1, 0), (pygame.K_RIGHT, 1, 0), (pygame.K_UP, 0, -1), (pygame.K_DOWN, 0, 1)):
            fire = False
            if inp.key_pressed(key):
                fire = True
                self._rep[key] = 0.34
            elif inp.key_held(key) and key in self._rep:
                self._rep[key] -= dt
                if self._rep[key] <= 0:
                    self._rep[key] = 0.07
                    fire = True
            else:
                self._rep.pop(key, None)
            if fire:
                c, r = self.cursor
                self.cursor = (max(0, min(COLS - 1, c + dc)), max(0, min(ROWS - 1, r + dr)))
                moved = True
        if moved:
            self.cursor_on = True
            self.touch_armed = False
            self.sel_tower = b.towers.get(self.cursor) if not self.place_kind else None
            self.audio.play("tick", 0.35, cooldown=0.03)
        if mouse_dev and (inp.mouse_moved or inp.clicked(1)):
            cell = self._cell_at(mp)
            if cell is not None and inp.last_device == "mouse":
                self.cursor = cell
            self.cursor_on = cell is not None
        # number keys choose a tower
        for i, kind in enumerate(TOWER_ORDER):
            if inp.key_pressed(pygame.K_1 + i) or inp.key_pressed(pygame.K_KP1 + i):
                self._choose(kind)
        if inp.key_pressed(pygame.K_n):
            self._call_wave()
        if inp.key_pressed(pygame.K_f):
            self._toggle_speed()
        if inp.key_pressed(pygame.K_u):
            self._upgrade()
        if inp.key_pressed(pygame.K_s):
            self._sell()
        if inp.key_pressed(pygame.K_TAB):
            self._cycle()
        if inp.key_pressed(pygame.K_BACKSPACE) or inp.key_pressed(pygame.K_x) or inp.clicked(3):
            self._cancel()
        if inp.pressed("confirm"):
            self._confirm_cursor()
        if inp.clicked(1):
            self._click(mp)

    def _choose(self, kind: str) -> None:
        if self.place_kind == kind:
            self.place_kind = None
        else:
            self.place_kind = kind
            self.sel_tower = None
            self.touch_armed = False
            self.audio.play("toggle", 0.5)

    def _cancel(self) -> None:
        if self.place_kind or self.sel_tower:
            self.audio.play("back", 0.4)
        self.place_kind = None
        self.sel_tower = None
        self.touch_armed = False

    def _confirm_cursor(self) -> None:
        b = self.battle
        if self.place_kind:
            self._place(self.cursor)
        elif self.cursor in b.towers:
            self.sel_tower = b.towers[self.cursor]
            self._upgrade()

    def _place(self, cell) -> bool:
        b = self.battle
        kind = self.place_kind
        if kind is None:
            return False
        cost = TOWERS[kind]["cost"]
        if not b.buildable(*cell):
            self.audio.play("error", 0.5)
            self._say(b.why_not(*cell) or "Can't build there", theme.RED)
            return False
        if b.money < cost:
            self.audio.play("error", 0.5)
            self._say(f"Need {cost - b.money} more credits", theme.RED)
            return False
        t = b.place(kind, *cell)
        self.sel_tower = t
        keep = self.input.key_held(pygame.K_LSHIFT) or self.input.key_held(pygame.K_RSHIFT)
        if not keep and b.money < cost:
            self.place_kind = None
        self.touch_armed = False
        self.towers_version += 1
        return True

    def _upgrade(self) -> None:
        b, t = self.battle, self.sel_tower
        if t is None:
            return
        cost = t.upgrade_cost
        if cost is None:
            self._say("Fully upgraded", theme.AMBER)
            return
        if b.money < cost:
            self.audio.play("error", 0.5)
            self._say(f"Need {cost - b.money} more credits", theme.RED)
            return
        b.upgrade(t)

    def _sell(self) -> None:
        b, t = self.battle, self.sel_tower
        if t is None:
            return
        b.sell(t)
        self.sel_tower = None
        self.towers_version += 1

    def _cycle(self) -> None:
        t = self.sel_tower
        if t is None or t.kind == "field":
            return
        self.battle.cycle_mode(t)
        self.audio.play("toggle", 0.5)

    def _toggle_speed(self) -> None:
        self.speed = 2 if self.speed == 1 else 1
        self.audio.play("toggle", 0.6, pitch=1.2 if self.speed == 2 else 0.9)

    def _call_wave(self) -> None:
        b = self.battle
        if not b.can_call:
            return
        bonus = b.call_wave()
        if bonus:
            self.floaters.add(NEXT.centerx - 30, NEXT.y - 14, f"+{bonus} early bonus", theme.AMBER, 16, 1.2, 30)
            self.audio.play("coin", 0.7)

    # layout hit-testing ------------------------------------------------------
    def _hit_id(self, pos) -> str | None:
        for i, r in enumerate(SHOP):
            if r.collidepoint(pos):
                return f"shop{i}"
        if SPEED.collidepoint(pos):
            return "speed"
        if NEXT.collidepoint(pos):
            return "next"
        t = self.sel_tower
        if t is not None and not self.place_kind:
            if BTN_UP.collidepoint(pos):
                return "up"
            if BTN_SELL.collidepoint(pos):
                return "sell"
            if BTN_MODE.collidepoint(pos) and t.kind != "field":
                return "mode"
        elif self.place_kind and BTN_BUILD.collidepoint(pos):
            return "build"
        for i, r in enumerate(self._preview_rects()):
            if r.collidepoint(pos):
                return f"enemy{i}"
        if pygame.Rect(24, 16, 130, 52).collidepoint(pos):
            return "tip_lives"
        if pygame.Rect(166, 16, 170, 52).collidepoint(pos):
            return "tip_money"
        if GRID.collidepoint(pos):
            return "grid"
        return None

    def _click(self, pos) -> None:
        hid = self._hit_id(pos)
        b = self.battle
        if hid is None:
            return
        if hid.startswith("shop"):
            self._choose(TOWER_ORDER[int(hid[4:])])
        elif hid == "speed":
            self._toggle_speed()
        elif hid == "next":
            self._call_wave()
        elif hid == "up":
            self._upgrade()
        elif hid == "sell":
            self._sell()
        elif hid == "mode":
            self._cycle()
        elif hid == "build":
            self._place(self.cursor)
        elif hid == "grid":
            cell = self._cell_at(pos)
            if cell is None:
                return
            self.cursor = cell
            if self.place_kind:
                if self.input.last_device == "touch" and not (self.touch_armed and self.cursor == self._armed_cell):
                    self.touch_armed = True
                    self._armed_cell = cell
                    self.audio.play("tick", 0.5)
                    return
                self._place(cell)
            else:
                self.sel_tower = b.towers.get(cell)
                if self.sel_tower:
                    self.audio.play("click", 0.4)

    _armed_cell = (0, 0)

    def _preview_rects(self):
        n = self._preview_types()
        return [pygame.Rect(PREVIEW.x + 8 + i * 58, PREVIEW.y + 34, 56, 78) for i in range(len(n))]

    def _preview_types(self):
        b = self.battle
        if not b.can_call:
            return []
        return list(b.preview().items())[:5]

    # ------------------------------------------------------------------ events -> feel
    def _events(self) -> None:
        b = self.battle
        ev = b.events
        if not ev:
            return
        audio = self.audio
        for e in ev:
            k = e[0]
            if k == "fire":
                t = e[1]
                if t.kind == "pulse":
                    audio.play("td_pulse", 0.6, pitch=1 + random.uniform(-0.05, 0.1), cooldown=0.045)
                elif t.kind == "rail":
                    audio.play("td_rail", 0.9, cooldown=0.1)
                    self.particles.emit(GX + t.x, GY + t.y, 5, theme.VIOLET, speed=(60, 200), angle=(0, 360),
                                        life=(0.1, 0.25), size=(1.5, 2.5))
                elif t.kind == "mortar":
                    audio.play("td_mortar", 0.8, cooldown=0.1)
                elif t.kind == "arc":
                    audio.play("td_arc", 0.6, cooldown=0.06)
            elif k == "kill":
                en = e[1]
                col = ENEMIES[en.kind]["color"]
                n = 18 if en.kind == "boss" else (10 if en.radius > 10 else 5)
                self.particles.emit(GX + en.x, GY + en.y, n, col, speed=(50, 200), life=(0.25, 0.55), size=(2, 4.5),
                                    drag=3.0, colors=[col, theme.WHITE])
                audio.play("pop", 0.35, pitch=1.0 + random.uniform(-0.1, 0.3), cooldown=0.03)
                if en.reward >= 9:
                    self.floaters.add(GX + en.x, GY + en.y - 10, f"+{en.reward}", theme.AMBER, 14, 0.8, 34)
                if en.kind == "boss":
                    self.shake.add(0.7)
                    self.hitstop(0.12)
                    self.flash.trigger(theme.AMBER, 0.35)
                    self.particles.burst(GX + en.x, GY + en.y, theme.AMBER, 34, 1.4, glow=False)
                    audio.play("explode", 0.9)
            elif k == "leak":
                en = e[1]
                self.shake_lives = 1.0
                self.shake.add(0.5 if en.kind == "boss" else 0.22)
                self.flash.trigger(theme.RED, 0.28 if en.kind == "boss" else 0.14)
                audio.play("hurt", 0.7, cooldown=0.12)
                self.particles.emit(GX + min(GW, max(0, en.x)), GY + en.y, 8, theme.RED, speed=(60, 220), life=(0.3, 0.6))
            elif k == "splash":
                _, x, y, r = e
                self.particles.emit(GX + x, GY + y, 1, theme.ORANGE, speed=(0, 0), life=(0.3, 0.3), size=(r * 0.5, r * 0.5),
                                    end_size=1.0, kind="ring", drag=0)
                self.particles.emit(GX + x, GY + y, 8, theme.ORANGE, speed=(40, 180), life=(0.2, 0.45), size=(2, 4),
                                    drag=3.0)
                self.shake.add(0.06)
                audio.play("td_boom", 0.7, pitch=1 + random.uniform(-0.1, 0.1), cooldown=0.08)
            elif k == "build":
                t = e[1]
                self.particles.emit(GX + t.x, GY + t.y, 10, TOWERS[t.kind]["color"], speed=(60, 160), life=(0.2, 0.4),
                                    size=(1.5, 3), drag=3)
                t.pulse = 1.0
                audio.play("td_build", 0.8)
            elif k == "upgrade":
                t = e[1]
                col = TOWERS[t.kind]["color"]
                self.particles.emit(GX + t.x, GY + t.y, 14, theme.AMBER, speed=(60, 200), life=(0.3, 0.6), size=(2, 4),
                                    drag=2, colors=[theme.AMBER, col, theme.WHITE])
                audio.play("powerup", 0.5, pitch=0.8 + 0.15 * t.level)
                self.floaters.add(GX + t.x, GY + t.y - 26, f"TIER {'I' * t.level}", theme.AMBER, 14, 0.9, 30)
            elif k == "sell":
                t, v = e[1], e[2]
                self.particles.emit(GX + t.x, GY + t.y, 10, theme.AMBER, speed=(50, 140), life=(0.3, 0.5), size=(2, 3.5))
                self.floaters.add(GX + t.x, GY + t.y - 18, f"+{v}", theme.AMBER, 16, 0.9, 34)
                audio.play("coin", 0.7)
            elif k == "wave_start":
                n = e[1]
                has_boss = "boss" in self.battle.preview(n)
                title = f"WAVE {n}" + ("" if self.endless else f" / {MAX_WAVES}")
                sub = "BOSS INCOMING" if has_boss else ""
                self.banner = [title, sub, 1.8, 1.8]
                audio.play("horn" if has_boss else "whoosh", 0.7, pitch=0.6 if has_boss else 1.0)
                if has_boss:
                    self.shake.add(0.3)
            elif k == "wave_clear":
                _, n, bonus = e
                self.floaters.add(GX + GW / 2, GY + 70, f"WAVE CLEARED  +{bonus}", theme.GREEN, 22, 1.4, 20)
                audio.play("score", 0.7)
            elif k == "boss_phase":
                en = e[1]
                self.shake.add(0.6)
                self.flash.trigger(theme.RED, 0.3)
                self.banner = ["OVERSEER ENRAGED", "Faster, and calling runners", 1.6, 1.6]
                audio.play("boom", 0.7)
            elif k == "shield_break":
                en = e[1]
                self.particles.emit(GX + en.x, GY + en.y, 8, (120, 170, 255), speed=(80, 200), life=(0.2, 0.4),
                                    size=(1.5, 3), drag=3)
                audio.play("zap", 0.3, cooldown=0.08)
            elif k == "heal":
                en = e[1]
                self.particles.emit(GX + en.x, GY + en.y - 6, 2, (120, 255, 190), speed=(10, 40), angle=(250, 290),
                                    life=(0.4, 0.7), size=(2, 3), drag=1)
            elif k == "split":
                en = e[1]
                self.particles.emit(GX + en.x, GY + en.y, 8, theme.RED, speed=(60, 160), life=(0.2, 0.4), size=(2, 3.5))
        ev.clear()

    def _next_board(self) -> None:
        self.data["autostart"] = maps.MAPS.index(self.map_def) + 1
        self.save()
        GameScene.restart(self)

    def _finish(self) -> None:
        b = self.battle
        self.ended = True
        won = b.won
        self.score = self._score_now()
        if self.endless:
            done = b.wave - (1 if b.wave_open else 0)
            stats = [("Waves survived", done), ("Kills", b.kills), ("Towers built", self.max_towers),
                     ("Credits earned", b.earned)]
            self.game_over(self.score, won=False, title="Board Overrun", subtitle=f"You held out for {done} waves.",
                           stats=stats)
            return
        if won:
            stars = self._stars()
            stored = self.data.setdefault("stars", {})
            if stars > int(stored.get(self.map_def["id"], 0)):
                stored[self.map_def["id"]] = stars
                self.save()
            idx = maps.MAPS.index(self.map_def)
            nxt = None
            if idx + 1 < len(maps.MAPS):
                nxt = self._next_board
            self.audio.play("win")
            self.game_over(self.score, won=True, title="Board Secured",
                           subtitle=f"{self.map_def['name']}: {stars} of 3 stars",
                           stats=[("Lives left", f"{b.lives} / 20"), ("Kills", b.kills), ("Stars", f"{stars} / 3"),
                                  ("Credits earned", b.earned)], next_action=nxt, next_label="Next board")
        else:
            self.game_over(self.score, won=False, title="Core Breached",
                           subtitle=f"Fell on wave {b.wave} of {MAX_WAVES} at {self.map_def['name']}.",
                           stats=[("Wave", f"{b.wave} / {MAX_WAVES}"), ("Kills", b.kills),
                                  ("Towers built", self.max_towers), ("Credits earned", b.earned)])

    # ================================================================== drawing
    def draw(self, surf):
        if self.state == "select":
            self._draw_select(surf)
            return
        ox, oy = self.shake.offset
        surf.blit(self.static, (0, 0))
        self._draw_board(surf, ox, oy)
        self._draw_top(surf)
        self._draw_panel(surf)
        self._draw_banner(surf)
        self.draw_fx(surf)
        self._draw_tip(surf)

    # ------------------------------------------------------------------ select
    def _draw_select(self, surf):
        surf.blit(draw.vgradient((WIDTH, HEIGHT), (14, 24, 38), theme.BG), (0, 0))
        draw_vtext(surf, "CHOOSE A BOARD", (WIDTH // 2, 40), 28, theme.TEXT, anchor="center", weight=1.1,
                   glow=ACCENT, glow_strength=0.5)
        draw_text(surf, "Stars come from lives left: 18+ lives = 3, 10+ = 2, any win = 1.", (WIDTH // 2, 74), 15,
                  theme.TEXT_DIM, anchor="center")
        stars = self.data.get("stars", {})
        for i, m in enumerate(maps.MAPS):
            r = self._card_rect(i)
            sel = i == self.sel_idx
            lift = 4 if sel else 0
            r = r.move(0, -lift)
            draw.shadow(surf, r, 16, 18, (0, 8), 120)
            draw.round_rect(surf, r, theme.SURFACE_2 if sel else theme.SURFACE, 16, 3 if sel else 1,
                            ACCENT if sel else theme.BORDER)
            prev = art.bake_thumb_board(m, 300, 204)
            surf.blit(prev, (r.x + 20, r.y + 12))
            draw.outline_rect(surf, (r.x + 20, r.y + 12, prev.get_width(), prev.get_height()), (255, 255, 255, 40), 4, 1)
            draw_vtext(surf, m["name"].upper(), (r.x + 20, r.bottom - 42), 16, theme.TEXT, anchor="topleft", weight=1.0)
            n = int(stars.get(m["id"], 0))
            for s in range(3):
                col = theme.AMBER if s < n else theme.TEXT_FAINT
                icons.draw_icon(surf, "star", (r.right - 32 - (2 - s) * 26, r.bottom - 28), 22, col)
                if s >= n:
                    pass
            # difficulty: pips, plus the word so colour is never the only cue
            word = ("EASY", "MEDIUM", "HARD")[m["difficulty"] - 1]
            draw_vtext(surf, word, (r.x + 20, r.bottom - 22), 12, theme.TEXT_DIM, anchor="topleft")
        m = maps.MAPS[self.sel_idx]
        draw_text(surf, m["blurb"], (WIDTH // 2, 678), 16, theme.TEXT, anchor="center")
        draw_text(surf, "Arrows to choose, Enter or click to deploy", (WIDTH // 2, 702), 14, theme.TEXT_FAINT,
                  anchor="center")

    # ------------------------------------------------------------------ board
    def _draw_board(self, surf, ox, oy):
        b = self.battle
        surf.blit(self.board, (GX + ox, GY + oy))
        old_clip = surf.get_clip()
        surf.set_clip(GRID.move(ox, oy))
        # ports
        self._draw_ports(surf, ox, oy)
        t = self.time
        placing = self.place_kind is not None
        if placing:
            self._draw_invalid(surf, ox, oy)
        for tw in b.towers.values():
            pop = tw.pulse
            draw_cx, draw_cy = GX + tw.x + ox, GY + tw.y + oy
            if tw.kind == "field":
                # pulsing aura ring so the slow zone is always visible
                rr = tw.range_px
                phase = (t * 0.7 + tw.col * 0.13) % 1.0
                surf.blit(art.ring(rr, theme.GREEN, 40, 10), (draw_cx - rr - 3, draw_cy - rr - 3))
                rr2 = int(rr * (0.35 + 0.65 * phase)) // 6 * 6
                a2 = (30, 60, 90, 120)[min(3, int((1 - phase) * 4))]
                surf.blit(art.ring(rr2, theme.GREEN, a2, 0), (draw_cx - rr2 - 3, draw_cy - rr2 - 3))
            art.draw_tower(surf, tw.kind, tw.level, draw_cx, draw_cy, tw.angle, tw.recoil, pop if pop > 0.3 else 0.0)
        # range ring for selection / ghost
        self._draw_selection(surf, ox, oy)
        # enemies
        for e in b.enemies:
            if not e.alive:
                continue
            ex, ey = GX + e.x + ox, GY + e.y + oy
            if e.slow_t > 0:
                surf.blit(art.ring(e.radius + 4, theme.GREEN, 170, 22), (ex - e.radius - 7, ey - e.radius - 7))
            if e.shield > 0:
                surf.blit(art.ring(e.radius + 5, (120, 170, 255), 200, 24), (ex - e.radius - 8, ey - e.radius - 8))
            if e.healed > 0:
                draw_vtext(surf, "+", (ex + e.radius, ey - e.radius - 6), 12, (120, 255, 190), anchor="center")
            img, rect = art.enemy_sprite(e.kind, e.flash > 0, self._idx(e))
            bob = math.sin(t * 9 + e.wob) * 1.2 if e.kind in ("swarm", "shard") else 0.0
            surf.blit(img, (ex - rect.w / 2, ey - rect.h / 2 + bob))
            if e.hp < e.max_hp or e.shield < e.max_shield:
                self._bar(surf, e, ex, ey)
        # projectiles
        for s in b.shells:
            u = s.t / s.total
            x = GX + s.sx + (s.tx - s.sx) * u + ox
            y = GY + s.sy + (s.ty - s.sy) * u + oy
            arc_h = math.sin(u * math.pi) * 64
            tx, ty = GX + s.tx + ox, GY + s.ty + oy
            sr = int(s.radius * (0.4 + 0.6 * u)) // 4 * 4 + 4
            surf.blit(art.ring(sr, theme.ORANGE, 110, 0), (tx - sr - 3, ty - sr - 3))
            pygame.draw.circle(surf, (20, 20, 30), (x, y), 3)
            pygame.draw.circle(surf, theme.ORANGE, (x, y - arc_h), 4)
            pygame.draw.circle(surf, theme.WHITE, (x, y - arc_h), 2)
        for beam in b.beams:
            self._draw_beam(surf, beam, ox, oy)
        surf.set_clip(old_clip)
        # boss bar
        boss = next((e for e in b.enemies if e.kind == "boss" and e.alive), None)
        if boss:
            self._draw_boss_bar(surf, boss)
        # cursor / ghost on top of everything
        self._draw_cursor(surf, ox, oy)

    @staticmethod
    def _idx(e):
        if e.kind in ("runner", "shard"):
            return int(round(math.atan2(e.dy, e.dx) / math.tau * 16)) % 16
        return 0

    def _bar(self, surf, e, ex, ey):
        w = max(16, e.radius * 2 + 4)
        x, y = int(ex - w / 2), int(ey - e.radius - 9)
        pygame.draw.rect(surf, (10, 12, 20), (x - 1, y - 1, w + 2, 5))
        ratio = clamp(e.hp / e.max_hp)
        col = theme.GREEN if ratio > 0.55 else (theme.AMBER if ratio > 0.25 else theme.RED)
        pygame.draw.rect(surf, col, (x, y, int(w * ratio), 3))
        if e.max_shield and e.shield > 0:
            pygame.draw.rect(surf, (10, 12, 20), (x - 1, y - 5, w + 2, 4))
            pygame.draw.rect(surf, (110, 170, 255), (x, y - 4, int(w * clamp(e.shield / e.max_shield)), 2))

    def _draw_boss_bar(self, surf, boss):
        w = 360
        x = GX + (GW - w) // 2
        y = GY + 10
        draw.round_rect(surf, (x - 8, y - 6, w + 16, 34), (10, 12, 24, 220), 10)
        draw_vtext(surf, "OVERSEER", (x, y + 2), 12, theme.TEXT_DIM)
        pygame.draw.rect(surf, (40, 20, 30), (x, y + 18, w, 6), border_radius=3)
        pygame.draw.rect(surf, (255, 96, 120), (x, y + 18, int(w * clamp(boss.hp / boss.max_hp)), 6), border_radius=3)
        pygame.draw.line(surf, theme.WHITE, (x + w // 2, y + 16), (x + w // 2, y + 26), 1)

    def _draw_beam(self, surf, beam, ox, oy):
        kind, pts, life, mx, col, width = beam
        k = life / mx
        pp = [(GX + x + ox, GY + y + oy) for x, y in pts]
        if kind == "tracer":
            pygame.draw.line(surf, theme.mix(theme.BG, col, 0.4 + 0.6 * k), pp[0], pp[1], width)
        elif kind == "rail":
            w = max(1, int(width * 2.2 * k))
            pygame.draw.line(surf, theme.mix(theme.BG, col, 0.5), pp[0], pp[1], w + 4)
            pygame.draw.line(surf, theme.WHITE, pp[0], pp[1], max(1, w - 1))
        else:
            rnd = random.Random(int(life * 90))
            out = [pp[0]]
            for a, c in zip(pp, pp[1:], strict=False):
                for j in (1, 2):
                    f = j / 3
                    out.append((a[0] + (c[0] - a[0]) * f + rnd.uniform(-5, 5), a[1] + (c[1] - a[1]) * f + rnd.uniform(-5, 5)))
                out.append(c)
            pygame.draw.lines(surf, col, False, out, 3)
            pygame.draw.lines(surf, theme.WHITE, False, out, 1)

    def _draw_ports(self, surf, ox, oy):
        t = self.time
        for lane in self.map_def["lane_px"]:
            sx, sy = lane[0]
            ex, ey = lane[-1]
            sx, sy = GX + max(0, min(GW, sx)) + ox, GY + max(0, min(GH, sy)) + oy
            ex, ey = GX + max(0, min(GW, ex)) + ox, GY + max(0, min(GH, ey)) + oy
            a = 0.5 + 0.5 * math.sin(t * 3)
            rr = 16 + int(3 * a)
            surf.blit(art.ring(rr, theme.RED, 200, 0), (sx - rr - 3, sy - rr - 3))
            surf.blit(art.ring(rr, theme.GREEN, 220, 30), (ex - rr - 3, ey - rr - 3))
            pygame.draw.circle(surf, theme.GREEN, (ex, ey), 5)
        # labels once per distinct port
        seen = set()
        for lane in self.map_def["lane_px"]:
            for i, label, col in ((0, "IN", theme.RED), (-1, "CORE", theme.GREEN)):
                px, py = lane[i]
                key = (px, py, label)
                if key in seen:
                    continue
                seen.add(key)
                x = GX + max(34, min(GW - 34, px))
                y = GY + max(14, min(GH - 14, py))
                draw_vtext(surf, label, (x, y + (26 if py < 40 else -26)), 12, col, anchor="center")

    def _draw_invalid(self, surf, ox, oy):
        key = self.towers_version
        if self.invalid_overlay is None or self.invalid_key != key:
            self.invalid_key = key
            ov = pygame.Surface((GW, GH), pygame.SRCALPHA)
            b = self.battle
            hatch = pygame.Surface((CELL, CELL), pygame.SRCALPHA)
            for i in range(-CELL, CELL, 10):
                pygame.draw.line(hatch, (255, 90, 100, 60), (i, CELL), (i + CELL, 0), 2)
            for c in range(COLS):
                for r in range(ROWS):
                    if not b.buildable(c, r) and (c, r) not in self.map_def["path"]:
                        ov.fill((10, 8, 20, 120), (c * CELL, r * CELL, CELL, CELL))
                        ov.blit(hatch, (c * CELL, r * CELL))
            for c, r in self.map_def["path"]:
                ov.fill((60, 10, 20, 70), (c * CELL, r * CELL, CELL, CELL))
            self.invalid_overlay = ov
        surf.blit(self.invalid_overlay, (GX + ox, GY + oy))

    def _draw_selection(self, surf, ox, oy):
        b = self.battle
        if self.sel_tower is not None and not self.place_kind:
            t = self.sel_tower
            col = TOWERS[t.kind]["color"]
            r = t.range_px
            surf.blit(art.ring(r, col, 220, 26), (GX + t.x + ox - r - 3, GY + t.y + oy - r - 3))
        elif self.place_kind and self.cursor_on:
            c, r = self.cursor
            kind = self.place_kind
            col = TOWERS[kind]["color"]
            rng = TOWERS[kind]["levels"][0]["range"] * CELL
            ok = b.buildable(c, r)
            cx, cy = GX + c * CELL + CELL / 2 + ox, GY + r * CELL + CELL / 2 + oy
            surf.blit(art.ring(rng, col if ok else theme.RED, 220, 26), (cx - rng - 3, cy - rng - 3))
            if ok:
                art.draw_tower(surf, kind, 0, cx, cy, -math.pi / 2 + math.sin(self.time * 2) * 0.3, alpha=170)

    def _draw_cursor(self, surf, ox, oy):
        if not self.cursor_on and self.input.last_device != "keyboard":
            return
        c, r = self.cursor
        x, y = GX + c * CELL + ox, GY + r * CELL + oy
        b = self.battle
        a = 0.5 + 0.5 * math.sin(self.time * 6)
        valid = b.buildable(c, r) if self.place_kind else True
        col = theme.WHITE if valid else theme.RED
        rect = pygame.Rect(x + 1, y + 1, CELL - 2, CELL - 2)
        draw.outline_rect(surf, rect, (*col, int(150 + 100 * a)), 6, 3)
        if not valid:
            pygame.draw.line(surf, theme.RED, (x + 10, y + 10), (x + CELL - 10, y + CELL - 10), 3)
            pygame.draw.line(surf, theme.RED, (x + CELL - 10, y + 10), (x + 10, y + CELL - 10), 3)
        if self.place_kind and self.touch_armed and self.input.last_device == "touch":
            draw_vtext(surf, "TAP AGAIN", (x + CELL / 2, y - 12), 12, theme.AMBER, anchor="center")

    # ------------------------------------------------------------------ HUD
    def _pill(self, surf, rect, icon, value, label, color, shake=0.0, icon_color=None):
        rect = pygame.Rect(rect)
        if shake > 0:
            rect = rect.move(int(math.sin(self.time * 60) * 4 * shake), 0)
        icons.draw_icon(surf, icon, (rect.x + 28, rect.centery), 26, icon_color or color)
        draw_vtext(surf, label.upper(), (rect.x + 52, rect.y + 10), 12, theme.TEXT_DIM)
        draw_vtext(surf, str(value), (rect.x + 52, rect.y + 28), 20, color, weight=1.0)

    def _draw_top(self, surf):
        b = self.battle
        low = b.lives <= 5
        self._pill(surf, (24, 16, 130, 52), "heart", b.lives, "Lives", theme.RED if low else theme.TEXT,
                   self.shake_lives, theme.RED)
        self._pill(surf, (166, 16, 170, 52), "bolt", int(round(self.money_show)), "Credits", theme.AMBER)
        wave_txt = f"{b.wave}" if self.endless else f"{b.wave} / {MAX_WAVES}"
        self._pill(surf, (348, 16, 170, 52), "flag", wave_txt, "Wave", theme.TEXT)
        if self.endless:
            self._pill(surf, (530, 16, 190, 52), "trophy", f"{self.score:,}", "Score", theme.CYAN)
        else:
            self._pill(surf, (530, 16, 150, 52), "sword", b.kills, "Kills", theme.TEXT)
        draw_vtext(surf, self.map_def["name"].upper(), (940, 42), 14, theme.TEXT_DIM, anchor="midleft")
        hov = self.hover_id == "speed"
        on = self.speed == 2
        draw.round_rect(surf, SPEED, theme.mix(theme.SURFACE_2, ACCENT, 0.35) if on else
                        (theme.SURFACE_3 if hov else theme.SURFACE), 14, 2, ACCENT if on else theme.BORDER)
        draw_vtext(surf, "2X" if on else "1X", (SPEED.x + 34, SPEED.centery), 20, theme.WHITE if on else theme.TEXT,
                   anchor="center", weight=1.1)
        icons.draw_icon(surf, "forward", (SPEED.x + 76, SPEED.centery), 24, ACCENT if on else theme.TEXT_DIM)
        draw_vtext(surf, "F", (SPEED.right - 10, SPEED.bottom - 10), 12, theme.TEXT_FAINT, anchor="bottomright")

    def _draw_panel(self, surf):
        draw_vtext(surf, "BUILD", (PANEL.x + 14, PANEL.y + 12), 12, theme.TEXT_DIM)
        for i, kind in enumerate(TOWER_ORDER):
            self._shop_button(surf, i, kind)
        if self.place_kind:
            self._info_build(surf)
        elif self.sel_tower is not None:
            self._info_tower(surf)
        else:
            self._info_idle(surf)
        self._draw_preview(surf)
        self._draw_next(surf)
        # transient message
        if self.msg_t > 0:
            a = int(255 * min(1.0, self.msg_t * 2))
            draw_text(surf, self.msg, (GX + GW // 2, GY + GH - 18), 16, self.msg_color, anchor="center", shadow=True,
                      alpha=a)

    def _shop_button(self, surf, i, kind):
        r = SHOP[i]
        st = TOWERS[kind]
        sel = self.place_kind == kind
        hov = self.hover_id == f"shop{i}"
        afford = self.battle.money >= st["cost"]
        bg = theme.mix(theme.SURFACE_2, st["color"], 0.28) if sel else (theme.SURFACE_3 if hov else theme.SURFACE_2)
        draw.round_rect(surf, r.move(0, -2 if sel else 0), bg, 10, 2, st["color"] if sel else theme.BORDER)
        art.draw_tower(surf, kind, 0, r.centerx, r.y + 28 - (2 if sel else 0), -math.pi / 2 + (self.time * 2 if sel else 0))
        draw_vtext(surf, f"{st['cost']}", (r.centerx, r.bottom - 12), 13, theme.AMBER if afford else theme.RED,
                   anchor="center", weight=1.0)
        draw_vtext(surf, str(st["key"]), (r.x + 7, r.y + 8), 12, theme.TEXT_DIM)
        if not afford:
            # slash across the price, so affordability is not colour-only
            pygame.draw.line(surf, theme.RED, (r.centerx - 14, r.bottom - 8), (r.centerx + 14, r.bottom - 16), 1)

    def _stat_grid(self, surf, rows, x, y, up_rows=None):
        for i, (label, value) in enumerate(rows):
            cx = x + (i % 2) * 146
            cy = y + (i // 2) * 24
            draw_vtext(surf, label, (cx, cy), 12, theme.TEXT_DIM)
            vx = cx + 64
            draw_vtext(surf, value, (vx, cy - 2), 14, theme.TEXT, weight=1.0)
            if up_rows and up_rows[i] != value:
                w = measure(value, 14, 1.0)
                draw_vtext(surf, f">{up_rows[i]}", (vx + w + 5, cy - 2), 12, theme.GREEN, weight=1.0)

    def _info_header(self, surf, kind, level, pips=True):
        st = TOWERS[kind]
        x, y = INFO.x + 14, INFO.y + 14
        art.draw_tower(surf, kind, level, x + 20, y + 22, -math.pi / 2 + math.sin(self.time) * 0.4)
        draw_vtext(surf, st["name"].upper(), (x + 50, y + 4), 17, theme.TEXT, weight=1.05)
        draw_vtext(surf, st["role"], (x + 50, y + 30), 12, st["color"], weight=1.0)
        if pips:
            tier = ("BASE", "TIER I", "TIER II", "TIER III")[level]
            draw_vtext(surf, tier, (INFO.right - 14, y + 30), 12, theme.AMBER if level else theme.TEXT_DIM,
                       anchor="topright", weight=1.0)

    def _info_build(self, surf):
        kind = self.place_kind
        st = TOWERS[kind]
        self._info_header(surf, kind, 0, pips=False)
        draw_paragraph(surf, st["blurb"], (INFO.x + 14, INFO.y + 70, INFO.w - 28, 60), 14, theme.TEXT_DIM, 1.35,
                       max_lines=3)
        self._stat_grid(surf, tower_stats(kind, 0), INFO.x + 14, INFO.y + 142)
        cost = st["cost"]
        c, r = self.cursor
        b = self.battle
        ok = self.cursor_on and b.buildable(c, r)
        afford = b.money >= cost
        enabled = ok and afford
        hov = self.hover_id == "build"
        label = f"BUILD   {cost}"
        draw.round_rect(surf, BTN_BUILD, theme.mix(theme.SURFACE_3, st["color"], 0.5) if (enabled and hov) else
                        (theme.mix(theme.SURFACE_2, st["color"], 0.3) if enabled else theme.SURFACE), 12, 2,
                        st["color"] if enabled else theme.BORDER)
        draw_vtext(surf, label, (BTN_BUILD.centerx, BTN_BUILD.centery - 7), 17, theme.TEXT if enabled else theme.TEXT_FAINT,
                   anchor="center", weight=1.05)
        if enabled:
            hint = "Enter / click" if self.input.last_device != "touch" else "tap the tile again"
        elif not self.cursor_on:
            hint = "choose a tile"
        elif not ok:
            hint = b.why_not(c, r) or "pick a free tile"
        else:
            hint = f"need {cost - b.money} more"
        draw_text(surf, hint, (BTN_BUILD.centerx, BTN_BUILD.centery + 14), 13, theme.TEXT_DIM, anchor="center")
        draw_text(surf, "X, Backspace or right-click: cancel", (INFO.centerx, BTN_BUILD.y - 14), 13, theme.TEXT_FAINT,
                  anchor="center")

    def _info_tower(self, surf):
        t = self.sel_tower
        b = self.battle
        st = TOWERS[t.kind]
        self._info_header(surf, t.kind, t.level)
        draw_paragraph(surf, st["blurb"], (INFO.x + 14, INFO.y + 66, INFO.w - 28, 60), 14, theme.TEXT_DIM, 1.3,
                       max_lines=3)
        cur = tower_stats(t.kind, t.level)
        nxt = [v for _, v in tower_stats(t.kind, t.level + 1)] if t.level < 3 else None
        self._stat_grid(surf, cur, INFO.x + 14, INFO.y + 136, nxt)
        draw_vtext(surf, f"KILLS {t.kills}", (INFO.right - 14, INFO.y + 136 + 48), 12, theme.TEXT_DIM, anchor="topright")
        # targeting
        if t.kind != "field":
            hov = self.hover_id == "mode"
            draw.round_rect(surf, BTN_MODE, theme.SURFACE_3 if hov else theme.SURFACE, 10, 1, theme.BORDER)
            draw_vtext(surf, "TARGET", (BTN_MODE.x + 12, BTN_MODE.centery), 12, theme.TEXT_DIM, anchor="midleft")
            draw_vtext(surf, MODE_LABEL[t.mode], (BTN_MODE.x + 82, BTN_MODE.centery), 15, theme.TEXT, anchor="midleft",
                       weight=1.05)
            draw_vtext(surf, "TAB", (BTN_MODE.right - 12, BTN_MODE.centery), 12, theme.TEXT_FAINT, anchor="midright")
            icons.draw_icon(surf, "shuffle", (BTN_MODE.right - 52, BTN_MODE.centery), 16, theme.TEXT_DIM)
        else:
            draw_text(surf, "Aura: affects every enemy in range", (BTN_MODE.centerx, BTN_MODE.centery), 14,
                      theme.TEXT_DIM, anchor="center")
        # upgrade / sell
        cost = t.upgrade_cost
        can = cost is not None and b.money >= cost
        hov = self.hover_id == "up"
        draw.round_rect(surf, BTN_UP, theme.mix(theme.SURFACE_3, st["color"], 0.4) if (can and hov) else
                        (theme.mix(theme.SURFACE_2, st["color"], 0.25) if can else theme.SURFACE), 12, 2,
                        st["color"] if can else theme.BORDER)
        if cost is None:
            draw_vtext(surf, "MAX TIER", BTN_UP.center, 14, theme.AMBER, anchor="center", weight=1.0)
        else:
            draw_vtext(surf, "UPGRADE", (BTN_UP.centerx, BTN_UP.y + 18), 13, theme.TEXT if can else theme.TEXT_FAINT,
                       anchor="center", weight=1.0)
            draw_vtext(surf, f"{cost}   U", (BTN_UP.centerx, BTN_UP.y + 38), 13, theme.AMBER if can else theme.RED,
                       anchor="center", weight=1.0)
        hov = self.hover_id == "sell"
        draw.round_rect(surf, BTN_SELL, theme.SURFACE_3 if hov else theme.SURFACE, 12, 2, theme.BORDER)
        draw_vtext(surf, "SELL", (BTN_SELL.centerx, BTN_SELL.y + 18), 13, theme.TEXT, anchor="center", weight=1.0)
        draw_vtext(surf, f"+{t.sell_value}   S", (BTN_SELL.centerx, BTN_SELL.y + 38), 13, theme.AMBER, anchor="center",
                   weight=1.0)

    def _info_idle(self, surf):
        x, y = INFO.x + 16, INFO.y + 16
        draw_vtext(surf, "HOW TO BUILD", (x, y), 14, theme.TEXT, weight=1.0)
        touch = self.input.last_device == "touch"
        lines = [
            ("1-5 or tap a tower above", "choose what to build"),
            ("Arrows / mouse", "move over a tile") if not touch else ("Tap a tile", "preview its range"),
            ("Enter or click", "place it (Shift keeps building)") if not touch else ("Tap it again", "to build"),
            ("Click a tower", "upgrade, sell, retarget"),
            ("N", "call next wave early for bonus"),
            ("F", "double speed"),
        ]
        yy = y + 32
        for k, v in lines:
            draw_vtext(surf, k.upper(), (x, yy), 12, theme.AMBER, weight=1.0)
            draw_text(surf, v, (x, yy + 15), 14, theme.TEXT_DIM)
            yy += 40

    def _draw_preview(self, surf):
        b = self.battle
        if not b.can_call:
            draw_vtext(surf, "FINAL WAVE UNDERWAY", (PREVIEW.centerx, PREVIEW.centery), 14, theme.TEXT, anchor="center")
            return
        n = b.wave + 1
        draw_vtext(surf, f"NEXT: WAVE {n}", (PREVIEW.x + 14, PREVIEW.y + 12), 13, theme.TEXT, weight=1.0)
        types = self._preview_types()
        total = sum(c for _, c in types)
        draw_vtext(surf, f"{total} ENEMIES", (PREVIEW.right - 14, PREVIEW.y + 13), 12, theme.TEXT_DIM, anchor="topright")
        for (kind, count), r in zip(types, self._preview_rects(), strict=False):
            hov = self.hover_id == f"enemy{types.index((kind, count))}"
            if hov:
                draw.round_rect(surf, r, (*theme.SURFACE_3, 255), 8)
            icon = art.enemy_icon(kind, 44 if kind == "boss" else 36)
            surf.blit(icon, icon.get_rect(center=(r.centerx, r.y + 26)))
            draw_vtext(surf, f"x{count}", (r.centerx, r.y + 62), 14, theme.TEXT, anchor="center", weight=1.0)

    def _draw_next(self, surf):
        b = self.battle
        hov = self.hover_id == "next"
        can = b.can_call
        enabled = can
        label = "NEXT WAVE"
        sub = ""
        if not can:
            label = "ALL WAVES SENT"
        elif b.wave == 0:
            sub = "Start the first wave"
        elif b.countdown is not None:
            sub = f"auto in {int(math.ceil(b.countdown))}s   early bonus +{int(b.countdown * 2)}"
        else:
            sub = "wave still arriving - no bonus"
        pulse = 0.5 + 0.5 * math.sin(self.time * 4)
        col = theme.mix(theme.SURFACE_2, ACCENT, 0.35 + (0.25 * pulse if b.wave == 0 else 0))
        draw.round_rect(surf, NEXT, theme.mix(col, theme.WHITE, 0.12) if (hov and enabled) else
                        (col if enabled else theme.SURFACE), 14, 2, ACCENT if enabled else theme.BORDER)
        draw_vtext(surf, label, (NEXT.x + 20, NEXT.y + 22), 17, theme.TEXT if enabled else theme.TEXT_FAINT,
                   anchor="midleft", weight=1.1)
        if sub:
            draw_text(surf, sub, (NEXT.x + 20, NEXT.y + 46), 13, theme.TEXT_DIM, anchor="midleft", max_width=240)
        draw_vtext(surf, "N", (NEXT.right - 18, NEXT.y + 20), 13, theme.TEXT_DIM, anchor="center")
        if b.countdown is not None and enabled:
            frac = clamp(b.countdown / 16.0)
            pygame.draw.rect(surf, ACCENT, (NEXT.x + 10, NEXT.bottom - 6, int((NEXT.w - 20) * frac), 3), border_radius=2)

    def _draw_banner(self, surf):
        bn = self.banner
        if not bn:
            return
        title, sub, left, total = bn
        t = 1 - left / total
        a = clamp(min(t * 6, left * 4, 1.0))
        slide = (1 - out_cubic(clamp(t * 5))) * 30
        cx, cy = GX + GW // 2, GY + 110 - slide
        sub_hint = bool(sub)
        w = max(measure(title, 34, 1.1), measure(sub, 14, 1.0) if sub else 0) + 80
        rect = pygame.Rect(0, 0, w, 96 if sub_hint else 66)
        rect.center = (cx, cy)
        draw.round_rect(surf, rect, (10, 14, 28, int(215 * a)), 16, 2,
                        (*(theme.RED if "BOSS" in sub or "ENRAGED" in title else ACCENT), int(255 * a)))
        draw_vtext(surf, title, (cx, rect.y + (30 if sub_hint else 33)), 30, theme.TEXT, anchor="center", weight=1.1,
                   alpha=int(255 * a))
        if sub:
            col = theme.RED if "BOSS" in sub or "ENRAGED" in title else theme.TEXT_DIM
            draw_text(surf, sub, (cx, rect.y + 70), 16, col, anchor="center", alpha=int(255 * a), bold=True)

    def _draw_tip(self, surf):
        hid = self.hover_id
        if not hid or hid in ("grid",) or self.input.last_device == "touch":
            return
        title = body = ""
        anchor = self.input.mouse_pos
        if hid.startswith("shop"):
            kind = TOWER_ORDER[int(hid[4:])]
            st = TOWERS[kind]
            title, body = f"{st['name']}  -  {st['cost']} credits", st["blurb"]
        elif hid.startswith("enemy"):
            types = self._preview_types()
            i = int(hid[5:])
            if i < len(types):
                st = ENEMIES[types[i][0]]
                extra = f"HP {int(st['hp'])}" + (f", armour {st['armor']}" if st["armor"] else "") + (
                    f", shield {int(st['shield'])}" if st["shield"] else "") + f", leaks {st['leak']}"
                title, body = st["name"], f"{st['blurb']}  ({extra})"
        elif hid == "speed":
            title, body = "Game speed", "Toggle double speed (F). Towers and enemies both run faster."
        elif hid == "next":
            title, body = "Next wave (N)", "Call the next wave now. Calling during the countdown pays an early bonus."
        elif hid == "mode":
            t = self.sel_tower
            title, body = f"Target: {MODE_LABEL[t.mode]}", MODE_HINT[t.mode] + " Press Tab to change."
        elif hid == "up":
            title, body = "Upgrade (U)", "Raises damage, range or special power. Three tiers per tower."
        elif hid == "sell":
            title, body = "Sell (S)", "Refunds 70% of everything spent on this tower."
        elif hid == "tip_lives":
            title, body = "Lives", f"Each leaked enemy costs lives. You start with {sim.data.START_LIVES}."
        elif hid == "tip_money":
            title, body = "Credits", "Earned from kills, wave clears and early calls."
        if not title:
            return
        from ...gfx.text import wrap

        lines = wrap(body, 14, 260)
        w = 292
        h = 38 + len(lines) * 19
        x = min(WIDTH - w - 8, anchor[0] + 18)
        y = anchor[1] + 22
        if y + h > HEIGHT - 8:
            y = anchor[1] - h - 12
        rect = pygame.Rect(x, y, w, h)
        draw.shadow(surf, rect, 10, 10, (0, 6), 140)
        draw.round_rect(surf, rect, (14, 18, 34, 245), 10, 1, theme.BORDER)
        draw_vtext(surf, title.upper(), (rect.x + 14, rect.y + 12), 12, theme.TEXT, weight=1.0)
        yy = rect.y + 32
        for ln in lines:
            draw_text(surf, ln, (rect.x + 14, yy), 14, theme.TEXT_DIM)
            yy += 19

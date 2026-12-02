"""Key Rush gameplay: hit the lowest tile in order; every hit plays the next note of a melody."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.input import PAD_A, PAD_B, PAD_DOWN, PAD_LEFT, PAD_RIGHT, PAD_UP, PAD_X, PAD_Y
from ...core.tween import approach, clamp, damp, out_cubic
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_text, draw_vtext, fit_vtext
from ..base import GameScene
from .songs import SONGS

LANES = 4
LANE_W = 110
FW = LANES * LANE_W
FX0 = (WIDTH - FW) // 2
FIELD = pygame.Rect(FX0, 0, FW, HEIGHT)
ROW_H = 180
BASE_Y = HEIGHT - ROW_H          # y of tile 0 while the scroll offset is zero
TILE_W = LANE_W - 10
TILE_H = ROW_H - 8
ZEN_TIME = 30.0
ZEN_PENALTY = 2.0

LANE_KEYS = [
    (pygame.K_d, pygame.K_1, pygame.K_LEFT, pygame.K_KP1),
    (pygame.K_f, pygame.K_2, pygame.K_DOWN, pygame.K_KP2),
    (pygame.K_j, pygame.K_3, pygame.K_UP, pygame.K_KP3),
    (pygame.K_k, pygame.K_4, pygame.K_RIGHT, pygame.K_KP4),
]
LANE_LABELS = ["D", "F", "J", "K"]
PAD_LANES = [(PAD_LEFT, PAD_X), (PAD_DOWN, PAD_A), (PAD_UP, PAD_B), (PAD_RIGHT, PAD_Y)]
LANE_COLORS = [theme.CYAN, theme.VIOLET, theme.PINK, theme.AMBER]
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# Tuning per mode: (start speed in rows/s, speed gained per tile, cap)
SPEEDS = {"Classic": (1.9, 0.055, 7.0), "Zen": (3.0, 0.02, 5.2), "Rush": (4.6, 0.06, 9.0)}


class Tile:
    __slots__ = ("idx", "lane", "state", "age", "note")

    def __init__(self, idx, lane):
        self.idx = idx
        self.lane = lane
        self.state = 0       # 0 waiting, 1 hit, 2 missed
        self.age = 0.0       # seconds since it was resolved
        self.note = ""


def note_name(midi: int) -> str:
    return f"{NOTE_NAMES[midi % 12]}{midi // 12 - 1}"


class KeyRush(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.mode = mode or "Classic"
        self.zen = self.mode == "Zen"
        self.state = "wait"         # wait | run | dead
        self.tiles: list[Tile] = []
        self.gen_idx = -1
        self.next_idx = 0           # index of the lowest tile still waiting
        self.scroll = 0.0
        self.speed = 0.0
        self.top_speed = 0.0
        self.hits = 0
        self.mistakes = 0
        self.time_left = ZEN_TIME
        self.lane_glow = [0.0] * LANES
        self.key_flash = [0.0] * LANES
        self.bad_lane = -1
        self.bad_t = 0.0
        self.bad_y = 0.0
        self.pulse = 0.0
        self.back_tween = 0.0
        self.wait_t = 0.0
        self.dust_t = 0.0
        self.song = self._pick_song()
        self.seq = self.song["seq"]
        self.cum = 0.0                       # beats played so far, for the accompaniment
        self.backdrop = Backdrop(colors=(theme.VIOLET, theme.PINK, theme.CYAN), blob_strength=0.18, seed=12)
        self._bg = None
        self.audio.define("kr_fail", wave="saw", freq=190, freq_end=70, duration=0.32, attack=0.002, decay=0.18,
                          sustain=0.3, release=0.1, volume=0.3, lowpass=0.4)
        self.audio.define("kr_tick", wave="triangle", freq=520, freq_end=380, duration=0.06, attack=0.001,
                          decay=0.04, sustain=0.0, release=0.02, volume=0.16)
        self.audio.warm("kr_fail", "kr_tick", "error", "lose")
        for _ in range(8):
            self._gen_tile()

    # ------------------------------------------------------------------ setup
    def _pick_song(self):
        last = self.data.get("last_song", -1)
        choices = [i for i in range(len(SONGS)) if i != last] or list(range(len(SONGS)))
        idx = random.choice(choices)
        self.data["last_song"] = idx
        self.save()
        return SONGS[idx]

    def _gen_tile(self):
        self.gen_idx += 1
        lanes = list(range(LANES))
        if len(self.tiles) >= 2 and self.tiles[-1].lane == self.tiles[-2].lane:
            lanes.remove(self.tiles[-1].lane)          # never three in a row in one lane
        self.tiles.append(Tile(self.gen_idx, random.choice(lanes)))

    def tile_y(self, idx) -> float:
        return BASE_Y - idx * ROW_H + self.scroll

    def _target_speed(self) -> float:
        base, gain, cap = SPEEDS[self.mode]
        return min(cap, base + gain * self.hits)

    # ------------------------------------------------------------------ input
    def _lane_presses(self):
        inp = self.input
        found = []
        for lane, keys in enumerate(LANE_KEYS):
            if any(inp.key_pressed(k) for k in keys) or any(b in inp.pressed_pad for b in PAD_LANES[lane]):
                found.append(lane)
        if inp.clicked(1):
            mx, my = inp.mouse_pos
            if FIELD.collidepoint(mx, my):
                found.append(int((mx - FX0) // LANE_W))
        return found

    def _press(self, lane):
        self.key_flash[lane] = 1.0
        tile = self._pending()
        if tile is None or self.tile_y(tile.idx) + TILE_H < 24:
            return                       # nothing to hit yet: the next tile has not scrolled into view
        if tile.lane == lane:
            self._hit(tile)
        elif self.state == "run":
            self._wrong(lane)
        else:
            self.audio.play("kr_tick", 0.7, pitch=0.8)
            self.bad_lane, self.bad_t, self.bad_y = lane, 0.35, self.tile_y(tile.idx)

    def _pending(self):
        for t in self.tiles:
            if t.idx == self.next_idx:
                return t
        return None

    # ------------------------------------------------------------------ events
    def _play_note(self):
        midi, beats = self.seq[self.hits % len(self.seq)]
        dur = 0.25 if beats <= 0.5 else (0.4 if beats <= 1.0 else 0.6)
        self.audio.note(midi, dur, self.song["wave"])
        pos = self.cum - self.song.get("pickup", 0.0)
        if pos >= -1e-6 and abs(pos / self.song["bar"] - round(pos / self.song["bar"])) < 1e-6:
            bass = midi - (24 if midi >= 64 else 12)
            self.audio.note(max(36, bass), 0.6, "triangle", volume=0.3)
        self.cum += beats
        return midi

    def _hit(self, tile: Tile):
        first = self.state == "wait"
        if first:
            self.state = "run"
            self.speed = self._target_speed()
        tile.state = 1
        tile.age = 0.0
        midi = self._play_note()
        tile.note = note_name(midi)
        self.next_idx += 1
        self.hits += 1
        self.score = self.hits
        lane = tile.lane
        col = LANE_COLORS[lane]
        cx = FX0 + lane * LANE_W + LANE_W / 2
        cy = self.tile_y(tile.idx) + TILE_H / 2
        self.lane_glow[lane] = 1.0
        self.pulse = 1.0
        self.particles.burst(cx, cy, col, 14, 0.8, glow=False, colors=[col, theme.WHITE, theme.mix(col, theme.WHITE, 0.5)])
        self.particles.emit(cx, cy, 1, col, kind="ring", size=(54, 54), end_size=0.25, life=(0.3, 0.35),
                            speed=(0, 0), drag=0)
        self.shake.add(0.03)
        if self.hits % 25 == 0:
            self.floaters.add(WIDTH / 2, 250, f"{self.hits} TILES", theme.AMBER, 22, 1.2, 40)
            self.flash.trigger(col, 0.12)
            self.audio.play("powerup", 0.35)

    def _wrong(self, lane):
        pending = self._pending()
        y = self.tile_y(pending.idx) if pending else BASE_Y
        self.bad_lane, self.bad_t, self.bad_y = lane, 1.0, y
        self.mistakes += 1
        if self.zen:
            self.time_left = max(0.0, self.time_left - ZEN_PENALTY)
            self._penalty_fx(FX0 + lane * LANE_W + LANE_W / 2, y + TILE_H / 2)
            return
        self._fail("wrong", lane)

    def _penalty_fx(self, x, y):
        self.audio.play("kr_fail", 0.6)
        self.shake.add(0.3)
        self.flash.trigger(theme.RED, 0.15)
        self.floaters.add(x, y, f"-{int(ZEN_PENALTY)}s", theme.RED, 22, 0.9, 40)

    def _miss(self, tile: Tile):
        tile.state = 2
        tile.age = 0.0
        self.next_idx += 1
        self.mistakes += 1
        if self.zen:
            self.time_left = max(0.0, self.time_left - ZEN_PENALTY)
            self._penalty_fx(FX0 + tile.lane * LANE_W + LANE_W / 2, HEIGHT - 120)
            return
        self._fail("pass", tile.lane, tile)

    def _fail(self, kind, lane, tile=None):
        self.state = "dead"
        self.audio.play("kr_fail", 0.9)
        self.audio.play("lose", 0.4)
        self.shake.add(0.55)
        self.flash.trigger(theme.RED, 0.35)
        self.hitstop(0.07)
        if tile is not None:
            # slide the world back so the missed tile is fully visible on the bottom row
            self.back_tween = tile.idx * ROW_H - self.scroll
            self.tweens.to(self, "scroll", float(tile.idx * ROW_H), 0.35)
        else:
            pending = self._pending()
            if pending:
                pending.age = 0.0
        self._end(False)

    def _end(self, won):
        stats = [("Song", self.song["title"]), ("Top speed", f"{self.top_speed:.1f} / s")]
        if self.zen:
            stats.append(("Mistakes", self.mistakes))
        else:
            stats.append(("Time", f"{self.play_time:.0f}s"))
            laps, part = divmod(self.hits, len(self.seq))
            stats.append(("Melody", f"{100 * part // len(self.seq)}%" if not laps else f"loop {laps + 1}"))
        self.game_over(won=won, title="Time's Up" if won else None, delay=0.6 if won else 1.1, stats=stats)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.frozen:
            return
        for i in range(LANES):
            self.lane_glow[i] = damp(self.lane_glow[i], 0.0, 4, dt)
            self.key_flash[i] = damp(self.key_flash[i], 0.0, 9, dt)
        self.pulse = damp(self.pulse, 0.0, 5, dt)
        self.bad_t = max(0.0, self.bad_t - dt)
        for t in self.tiles:
            if t.state:
                t.age += dt
        if self.over:
            self.speed = damp(self.speed, 0.0, 8, dt)
            return
        self.wait_t += dt
        self.dust_t -= dt
        if self.dust_t <= 0 and not self.reduced_motion:
            # slow rising motes keep the field alive, especially while waiting for the first tap
            self.dust_t = 0.18
            lane = random.randrange(LANES)
            self.particles.emit(FX0 + lane * LANE_W + random.uniform(10, LANE_W - 10), HEIGHT - 60, 1,
                                LANE_COLORS[lane], speed=(40, 90), angle=(268, 272), life=(2.0, 3.2),
                                size=(1.6, 2.8), end_size=0.2, drag=0)
        for lane in self._lane_presses():
            self._press(lane)
            if self.over:
                return
        if self.state == "run":
            target = self._target_speed()
            self.speed = approach(self.speed, target, 1.2 * dt) if self.speed < target else target
            self.top_speed = max(self.top_speed, self.speed)
            self.scroll += self.speed * ROW_H * dt
            if self.zen:
                self.time_left -= dt
                if self.time_left <= 0:
                    self.time_left = 0.0
                    self.state = "dead"
                    self.audio.play("win", 0.7)
                    self.flash.trigger(theme.AMBER, 0.25)
                    self._end(True)
                    return
            pending = self._pending()
            if pending is not None and self.tile_y(pending.idx) >= HEIGHT:
                self._miss(pending)
        while self.tile_y(self.gen_idx) > -ROW_H * 1.3:
            self._gen_tile()
        # drop tiles that are long gone below the field
        if len(self.tiles) > 14 and self.tile_y(self.tiles[0].idx) > HEIGHT + ROW_H and self.tiles[0].state:
            self.tiles.pop(0)

    # ------------------------------------------------------------------ drawing
    def _static_bg(self):
        if self._bg is None:
            bg = pygame.Surface((WIDTH, HEIGHT))
            bg.fill(theme.BG)
            self.backdrop.draw(bg, motion=False)
            draw.shadow(bg, FIELD, 4, 36, (0, 0), 170)
            for lane in range(LANES):
                shade = (16, 19, 38) if lane % 2 == 0 else (19, 22, 44)
                pygame.draw.rect(bg, shade, (FX0 + lane * LANE_W, 0, LANE_W, HEIGHT))
            for lane in range(1, LANES):
                pygame.draw.line(bg, (34, 38, 74), (FX0 + lane * LANE_W, 0), (FX0 + lane * LANE_W, HEIGHT), 2)
            self._bg = bg
        return self._bg

    def _tile_surface(self, kind, w, h):
        if kind == "next":
            return draw.gradient_round_rect((w, h), 14, (190, 150, 255), (110, 150, 255))
        if kind == "wait":
            return draw.gradient_round_rect((w, h), 14, (116, 84, 206), (70, 100, 200))
        if kind == "miss":
            return draw.gradient_round_rect((w, h), 14, (255, 110, 120), (200, 50, 80))
        return draw.gradient_round_rect((w, h), 14, (110, 100, 170), (60, 70, 130))

    def _draw_field(self, surf, ox, oy):
        surf.set_clip(FIELD.inflate(0, 0))
        fx = FX0 + ox
        # scrolling row lines give a clear sense of speed
        off = self.scroll % ROW_H
        for k in range(-1, 5):
            y = BASE_Y + ROW_H - 4 + off - k * ROW_H + oy
            pygame.draw.line(surf, (30, 34, 66), (fx, y), (fx + FW, y), 2)
        # per-lane glow from the hit that just happened
        for lane in range(LANES):
            g = self.lane_glow[lane]
            if g > 0.05:
                col = LANE_COLORS[lane]
                draw.glow(surf, (fx + lane * LANE_W + LANE_W / 2, HEIGHT - 150 + oy), 150, col, round(g * 0.5 * 6) / 6)
        # tiles
        pending = self._pending()
        for t in self.tiles:
            y = self.tile_y(t.idx) + oy
            if y > HEIGHT + 10 or y + TILE_H < -10:
                continue
            x = fx + t.lane * LANE_W + (LANE_W - TILE_W) / 2
            rect = pygame.Rect(round(x), round(y + 4), TILE_W, TILE_H)
            if t.idx == 0 and self.state == "wait":
                rect.inflate_ip(round(6 * math.sin(self.time * 5)), round(6 * math.sin(self.time * 5)))
            if t.state == 0:
                is_next = t is pending
                kind = "next" if is_next else "wait"
                if is_next:
                    glow_k = 0.28 + 0.14 * math.sin(self.time * 8)
                    draw.glow(surf, rect.center, 130, (150, 120, 255), round(glow_k * 6) / 6)
                surf.blit(self._tile_surface(kind, rect.w, rect.h), rect.topleft)
                col = (255, 255, 255) if is_next else (190, 190, 235)
                pygame.draw.rect(surf, (*col,), (rect.x + 12, rect.y + 8, rect.w - 24, 3), border_radius=2)
                if t.idx == 0 and self.state == "wait":
                    draw_vtext(surf, "START", rect.center, 22, theme.WHITE, anchor="center", weight=1.1)
                    icons.draw_icon(surf, "down", (rect.centerx, rect.centery + 34), 30, theme.WHITE, 3)
            elif t.state == 1:
                k = clamp(t.age / 0.45)
                if k >= 1:
                    continue
                inner = rect.inflate(-int(16 * out_cubic(k)), -int(16 * out_cubic(k)))
                s = self._tile_surface("done", inner.w, inner.h).copy()
                s.set_alpha(int(210 * (1 - k)))
                surf.blit(s, inner.topleft)
                if t.note:
                    draw_vtext(surf, t.note, (inner.centerx, inner.centery - 14 * k), 16, theme.WHITE, anchor="center",
                               alpha=int(255 * (1 - k)))
            else:
                pulse = 0.5 + 0.5 * math.sin(self.time * 14)
                draw.glow(surf, rect.center, 130, theme.RED, round((0.3 + 0.3 * pulse) * 6) / 6)
                surf.blit(self._tile_surface("miss", rect.w, rect.h), rect.topleft)
                icons.draw_icon(surf, "close", rect.center, 54, theme.WHITE, 5)
        # wrong tap marker
        if self.bad_t > 0 and self.bad_lane >= 0:
            x = fx + self.bad_lane * LANE_W + (LANE_W - TILE_W) / 2
            rect = pygame.Rect(round(x), round(self.bad_y + oy + 4), TILE_W, TILE_H)
            s = draw.round_rect_surface(rect.size, 14, (255, 70, 90, 255)).copy()
            s.set_alpha(int(190 * clamp(self.bad_t / 0.6)))
            surf.blit(s, rect.topleft)
            icons.draw_icon(surf, "close", rect.center, 50, theme.WHITE, 5, alpha=int(255 * clamp(self.bad_t / 0.6)))
        # top fade so tiles emerge from the dark
        surf.blit(draw.vgradient((FW, 150), (10, 12, 22, 235), (10, 12, 22, 0)), (FX0, 0))
        # key caps along the bottom edge double as touch targets
        for lane in range(LANES):
            kf = self.key_flash[lane]
            cx = FX0 + lane * LANE_W + LANE_W // 2
            cap = pygame.Rect(0, 0, 54, 30)
            cap.center = (cx, HEIGHT - 26)
            col = LANE_COLORS[lane]
            fill = theme.mix((24, 28, 52), col, 0.2 + 0.6 * kf)
            draw.round_rect(surf, cap, (*fill, 235), 10, 2, (*theme.mix(theme.BORDER, col, 0.4 + 0.6 * kf), 255))
            draw_vtext(surf, LANE_LABELS[lane], cap.center, 13, theme.WHITE if kf > 0.3 else theme.TEXT_DIM,
                       anchor="center", weight=1.1)
        surf.set_clip(None)

    def draw(self, surf):
        ox, oy = self.shake.offset
        surf.blit(self._static_bg(), (0, 0))
        self._draw_panels(surf)
        self._draw_field(surf, ox, oy)
        pygame.draw.rect(surf, theme.BORDER, (FX0 - 3, 0, 3, HEIGHT))
        pygame.draw.rect(surf, theme.BORDER, (FX0 + FW, 0, 3, HEIGHT))
        self.particles.draw(surf, (ox, oy))
        self._draw_hud(surf)
        self.floaters.draw(surf)
        self.flash.draw(surf)
        if self.state == "wait":
            self.draw_prompt(surf, "Hit the first tile to start", y=232)

    def _draw_hud(self, surf):
        cx = WIDTH // 2
        if self.zen:
            left = max(0.0, self.time_left)
            low = left < 6 and self.state == "run"
            col = theme.RED if low and int(self.time * 4) % 2 == 0 else theme.TEXT
            draw.glow(surf, (cx, 70), 150, theme.RED if low else self.info.color, 0.2)
            draw_vtext(surf, f"{left:0.1f}", (cx, 70), 56, col, anchor="center", weight=1.1, shadow=True)
            draw_vtext(surf, f"{self.hits} TILES", (cx, 122), 14, theme.TEXT_DIM, anchor="center")
            bar = pygame.Rect(0, 0, 220, 6)
            bar.center = (cx, 146)
            draw.round_rect(surf, bar, theme.SURFACE_3, 3)
            draw.round_rect(surf, (bar.x, bar.y, max(6, int(bar.w * clamp(left / ZEN_TIME))), bar.h),
                            theme.RED if low else theme.VIOLET, 3)
        else:
            draw.glow(surf, (cx, 74), 160, self.info.color, round((0.22 + 0.2 * self.pulse) * 6) / 6)
            draw_vtext(surf, str(self.score), (cx, 74), 60, theme.TEXT, anchor="center", weight=1.1, shadow=True)
            draw_vtext(surf, "TILES", (cx, 126), 12, theme.TEXT_DIM, anchor="center")
        pill = self.song["title"].upper()
        text, size = fit_vtext(pill, 12, 220)
        rect = pygame.Rect(0, 0, 250, 28)
        rect.midtop = (cx, 164 if self.zen else 150)
        draw.round_rect(surf, rect, (*theme.SURFACE, 200), 14, 1, (*theme.BORDER, 200))
        icons.draw_icon(surf, "music", (rect.x + 18, rect.centery), 14, theme.VIOLET, 2.4)
        draw_vtext(surf, text, (rect.centerx + 8, rect.centery), size, theme.TEXT, anchor="center")

    def _draw_panels(self, surf):
        left_cx = FX0 // 2
        draw_vtext(surf, self.info.title.upper(), (left_cx, 70), 26, theme.TEXT, anchor="center", weight=1.1,
                   glow=self.info.color, glow_strength=0.6)
        draw_vtext(surf, self.info.tagline.upper()[:40], (left_cx, 108), 11, theme.TEXT_DIM, anchor="center")
        y = 170
        for key, action in self.info.controls[:6]:
            box = pygame.Rect(0, 0, FX0 - 70, 46)
            box.midtop = (left_cx, y)
            draw.round_rect(surf, box, (*theme.SURFACE, 200), 12)
            draw_text(surf, action, (box.x + 14, box.y + 5), 14, theme.TEXT_DIM)
            draw_vtext(surf, key.upper(), (box.x + 14, box.y + 32), 12, theme.TEXT, anchor="midleft")
            y += 54
        right_cx = FX0 + FW + (WIDTH - FX0 - FW) // 2
        y = 70
        rows = [("Song", self.song["title"], self.song["composer"])]
        if self.best is not None:
            rows.append(("Best", self.info.fmt(self.best), ""))
        rows.append(("Speed", f"{self.speed:.1f} / s", ""))
        if self.zen:
            rows.append(("Mistakes", str(self.mistakes), ""))
        else:
            rows.append(("Mode", self.mode, ""))
        for label, value, sub in rows:
            box = pygame.Rect(0, 0, WIDTH - FX0 - FW - 70, 96 if sub else 74)
            box.midtop = (right_cx, y)
            draw.round_rect(surf, box, (*theme.SURFACE, 200), 14)
            draw_vtext(surf, label.upper(), (box.centerx, box.y + 20), 12, theme.TEXT_DIM, anchor="center")
            text, size = fit_vtext(str(value).upper(), 24, box.w - 24, 14, 1.1)
            draw_vtext(surf, text, (box.centerx, box.y + 48), size, theme.TEXT, anchor="center", weight=1.1)
            if sub:
                draw_vtext(surf, sub.upper(), (box.centerx, box.y + 78), 10, theme.TEXT_FAINT, anchor="center")
            y += box.h + 12


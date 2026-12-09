"""Hand Duel gameplay: pick a gesture, count down, reveal together; first to five points wins."""

from __future__ import annotations

import math
import random

import pygame

from ...config import WIDTH
from ...core.tween import clamp, damp, out_back, out_cubic
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_text, draw_vtext, measure
from ...ui import hud
from ..base import GameScene
from .art import GESTURE_COLORS, LABELS, gesture_sprite
from .rules import BEATS, WHEEL, Mind, beaten_by, beats, gestures, outcome

TARGET = 5
BEAT = 0.5                 # seconds per count in the 3-2-1 countdown
CLASH_AT = 0.16            # when the hands meet and the gestures flip over
HOLD = 1.9                 # how long a result stays up
HAND_Y = 268
PLAYER_X, CPU_X = 455, 825
HAND_SIZE = 208
NUM_KEYS = (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5)
KP_KEYS = (pygame.K_KP1, pygame.K_KP2, pygame.K_KP3, pygame.K_KP4, pygame.K_KP5)
YOU_COLOR = theme.CYAN
CPU_COLOR = theme.PINK


def pop_burst(particles, x, y, color, count=14, power=1.0, colors=None):
    """Particle burst without per-particle glow textures (those are costly to build when sizes vary)."""
    particles.emit(x, y, count, color, speed=(80 * power, 300 * power), life=(0.3, 0.7), size=(2, 4.5), drag=3.0,
                   colors=colors)
    particles.emit(x, y, max(2, count // 4), color, speed=(20, 80 * power), life=(0.4, 0.8), size=(4, 7), drag=4.0,
                   colors=colors)


def qa(value: float) -> int:
    """Quantise an alpha so pulsing effects reuse a handful of cached shapes."""
    return max(0, min(255, int(value) // 16 * 16))


def qglow(surf, pos, radius, color, strength):
    """Additive glow with the strength snapped to steps (every distinct value builds a new texture)."""
    strength = round(strength * 20) / 20
    if strength > 0:
        draw.glow(surf, pos, int(radius), color, strength)


class HandDuel(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.elements = mode == "Elements"
        self.pool = gestures(mode)
        self.wheel_order = WHEEL["Elements" if self.elements else "Classic"]
        self.rng = random.Random(random.getrandbits(32))
        self.mind = Mind(self.pool, self.rng)
        self.backdrop = Backdrop(colors=(theme.PINK, theme.CYAN, theme.VIOLET), seed=2)
        self.points = {"you": 0, "cpu": 0}
        self.round = 1
        self.rounds_played = 0
        self.wins = self.losses = self.ties = 0
        self.streak = self.best_streak = 0
        self.counts = dict.fromkeys(self.pool, 0)
        self.read_hits = 0
        self.read_rounds = 0     # rounds where the CPU had a clear favourite to compare against
        self.state = "choose"            # choose | countdown | reveal | done
        self.state_t = 0.0
        self.beat_seen = -1
        self.player_pick: str | None = None
        self.cpu_pick: str | None = None
        self.result = 0                   # +1 player, -1 cpu, 0 tie (valid after the clash)
        self.clashed = False
        self.decided = False
        self.last_cpu: str | None = None
        self.cursor = 0
        self.hover_k = [0.0] * len(self.pool)
        self.score_pop = {"you": -9.0, "cpu": -9.0}
        self.shown_text = ""
        self.placed_any = False
        self.card_rects = self._build_cards()
        self._wheel_c = (1130, 475)
        self._wheel_origin = (1028, 390)
        self._wheel_surf = self._build_wheel()
        self._build_columns()
        self._card_cache: dict = {}
        # build every sprite and card bitmap now so no first-use hitch lands mid-round
        for g in self.pool:
            for flip in (False, True):
                gesture_sprite(g, HAND_SIZE, flip=flip)
        for i in range(len(self.pool)):
            for state in ("normal", "dim", "locked"):
                self._card_body(i, state)

        a = self.audio
        a.define("rd_beat", wave="triangle", freq=440, freq_end=520, duration=0.1, attack=0.002, decay=0.05,
                 sustain=0.3, volume=0.34)
        a.define("rd_go", wave="square", freq=660, freq_end=None, duration=0.22, duty=0.25, volume=0.24,
                 arp=((0.06, 1.25), (0.12, 1.5)))
        a.define("rd_pick", wave="triangle", freq=520, freq_end=840, duration=0.09, attack=0.002, decay=0.05,
                 sustain=0.3, volume=0.3)
        a.warm("rd_beat", "rd_go", "rd_pick", "score", "hurt", "tick", "win", "lose", "hit")

    # ------------------------------------------------------------------ layout
    def _build_cards(self) -> list[pygame.Rect]:
        n = len(self.pool)
        w, h, gap = (168, 196, 18) if n == 3 else (132, 196, 14)
        total = n * w + (n - 1) * gap
        x0 = (WIDTH - total) // 2
        return [pygame.Rect(x0 + i * (w + gap), 480, w, h) for i in range(n)]

    def _node_pos(self, g: str) -> tuple[float, float]:
        order = self.wheel_order
        k = order.index(g)
        ang = -math.pi / 2 + k * math.tau / len(order)
        cx, cy = self._wheel_c
        return cx + math.cos(ang) * 58, cy + math.sin(ang) * 58

    def _arrow_pts(self, a: str, b: str):
        ax, ay = self._node_pos(a)
        bx, by = self._node_pos(b)
        d = math.hypot(bx - ax, by - ay) or 1
        ux, uy = (bx - ax) / d, (by - ay) / d
        return (ax + ux * 21, ay + uy * 21), (bx - ux * 24, by - uy * 24), (ux, uy)

    def _arrow(self, surf, a: str, b: str, color, width=2, ox=0, oy=0):
        p, q, (ux, uy) = self._arrow_pts(a, b)
        p = (p[0] + ox, p[1] + oy)
        q = (q[0] + ox, q[1] + oy)
        draw.line(surf, color, p, q, width)
        h = 4 + width * 1.6
        nx, ny = -uy, ux
        pygame.draw.polygon(surf, color, [q, (q[0] - ux * h * 1.5 + nx * h, q[1] - uy * h * 1.5 + ny * h),
                                          (q[0] - ux * h * 1.5 - nx * h, q[1] - uy * h * 1.5 - ny * h)])

    def _build_wheel(self) -> pygame.Surface:
        """Rule wheel with every relationship drawn faintly; highlights are added per frame."""
        s = pygame.Surface((204, 170), pygame.SRCALPHA)
        ox, oy = -self._wheel_origin[0], -self._wheel_origin[1]
        cx, cy = self._wheel_c
        pygame.draw.circle(s, (*theme.BORDER, 90), (cx + ox, cy + oy), 58, 1)
        for g in self.pool:
            for loser in beats(g, self.pool):
                self._arrow(s, g, loser, (78, 88, 140), 1, ox, oy)
        for g in self.pool:
            x, y = self._node_pos(g)
            x, y = x + ox, y + oy
            draw.circle(s, theme.SURFACE_2, (x, y), 19)
            draw.circle(s, theme.mix(theme.BORDER, GESTURE_COLORS[g], 0.5), (x, y), 19, 1)
            img = gesture_sprite(g, 26)
            s.blit(img, img.get_rect(center=(round(x), round(y))))
        return s

    # ------------------------------------------------------------------ round flow
    def pick(self, g: str) -> None:
        if self.state != "choose":
            return
        self.player_pick = g
        self.cursor = self.pool.index(g)
        self.cpu_pick = self.mind.choose()
        self.placed_any = True
        self.state = "countdown"
        self.state_t = 0.0
        self.beat_seen = -1
        self.audio.play("rd_pick")
        r = self.card_rects[self.cursor]
        pop_burst(self.particles, r.centerx, r.y + 70, GESTURE_COLORS[g], 12, 0.6)

    def _resolve(self) -> None:
        a, b = self.player_pick, self.cpu_pick
        pool = self.pool
        # how well did the CPU read us? compare its top prediction (made before learning this move) to the move
        # a flat prediction (no history yet, or a tie) is not a read, so it never counts either way
        pred = self.mind.predict()
        top = max(pred)
        if pred.count(top) == 1:
            self.read_rounds += 1
            if pred.index(top) == pool.index(a):
                self.read_hits += 1
        self.mind.observe(a)
        self.counts[a] += 1
        self.last_cpu = b
        self.rounds_played += 1
        self.result = outcome(a, b, pool) if a != b else 0
        wx, wy = PLAYER_X, HAND_Y
        cx, cy = CPU_X, HAND_Y
        self.audio.play("hit", 0.7)
        pop_burst(self.particles, (wx + cx) / 2, HAND_Y, theme.WHITE, 10, 0.7,
                  colors=[GESTURE_COLORS[a], GESTURE_COLORS[b], theme.WHITE])
        if self.result > 0:
            self.points["you"] += 1
            self.wins += 1
            self.streak += 1
            self.best_streak = max(self.best_streak, self.streak)
            self.unlock("first_round")
            if self.streak >= 4:
                self.unlock("hot_hand")
            self.score = self.points["you"]
            self.score_pop["you"] = self.time
            verb = BEATS[a][b]
            self.shown_text = f"{LABELS[a]} {verb} {LABELS[b]}"
            self.audio.play("score", 0.8)
            self.flash.trigger(YOU_COLOR, 0.1)
            pop_burst(self.particles, cx, cy, GESTURE_COLORS[a], 12, 0.9)
            self.floaters.add(110, 190, "+1", YOU_COLOR, 28, 1.0, 40)
        elif self.result < 0:
            self.points["cpu"] += 1
            self.losses += 1
            self.streak = 0
            self.score_pop["cpu"] = self.time
            verb = BEATS[b][a]
            self.shown_text = f"{LABELS[b]} {verb} {LABELS[a]}"
            self.audio.play("hurt", 0.5)
            self.shake.add(0.15)
            self.flash.trigger(CPU_COLOR, 0.1)
            pop_burst(self.particles, wx, wy, GESTURE_COLORS[b], 12, 0.9)
            self.floaters.add(WIDTH - 110, 190, "+1", CPU_COLOR, 28, 1.0, 40)
        else:
            self.ties += 1
            self.shown_text = f"Both played {LABELS[a].lower()}"
            self.audio.play("tick", 0.8, pitch=0.7)
        if max(self.points.values()) >= TARGET:
            self.decided = True
            self._finish()

    def _finish(self) -> None:
        you, cpu = self.points["you"], self.points["cpu"]
        won = you > cpu
        if won:
            self.unlock("win_elements" if self.elements else "win_classic")
            if cpu == 0:
                self.unlock("shutout")
        rate = int(round(100 * self.wins / max(1, self.rounds_played)))
        fav = max(self.counts, key=lambda k: self.counts[k])
        stats = [("Win rate", f"{rate}%"), ("Best streak", self.best_streak), ("Rounds", self.rounds_played),
                 ("Favourite", LABELS[fav])]
        title = "You win the match" if won else "CPU takes the match"
        self.game_over(you, won=won, title=title, subtitle=f"{you} - {cpu}", stats=stats, delay=2.2)

    def _next_round(self) -> None:
        self.round += 1
        self.state = "choose"
        self.state_t = 0.0
        self.player_pick = self.cpu_pick = None
        self.clashed = False
        self.result = 0
        self.shown_text = ""

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        if self.frozen:
            return
        self.state_t += dt
        for i in range(len(self.pool)):
            target = 1.0 if (i == self.cursor and self.state == "choose" and self._cursor_visible()) else 0.0
            self.hover_k[i] = damp(self.hover_k[i], target, 16, dt)
        if self.state == "choose":
            self._input_choose()
        elif self.state == "countdown":
            beat = int(self.state_t / BEAT)
            if beat != self.beat_seen and beat <= 3:
                self.beat_seen = beat
                if beat < 3:
                    self.audio.play("rd_beat", 1.0, pitch=1.0 + 0.12 * beat)
                else:
                    self.audio.play("rd_go")
            if self.state_t >= 3 * BEAT:
                self.state = "reveal"
                self.state_t = 0.0
        elif self.state == "reveal":
            if not self.clashed and self.state_t >= CLASH_AT:
                self.clashed = True
                self._resolve()
            if self.decided:
                return
            skip = self.state_t > 0.8 and (self.input.clicked(1) or self.input.pressed("confirm"))
            if self.state_t >= HOLD or skip:
                self._next_round()

    def _cursor_visible(self) -> bool:
        return self.input.last_device in ("keyboard", "gamepad") or self.card_hover() is not None

    def card_hover(self) -> int | None:
        if self.input.last_device != "mouse":
            return None
        for i, r in enumerate(self.card_rects):
            if r.collidepoint(self.input.mouse_pos):
                return i
        return None

    def _input_choose(self) -> None:
        inp = self.input
        n = len(self.pool)
        if inp.last_device == "mouse":
            h = self.card_hover()
            if h is not None:
                if h != self.cursor:
                    self.audio.play("hover", 0.4, cooldown=0.03)
                self.cursor = h
        for name, d in (("left", -1), ("right", 1)):
            if inp.nav(name):
                self.cursor = (self.cursor + d) % n
                self.audio.play("hover", 0.5, cooldown=0.03)
        for i in range(n):
            if inp.key_pressed(NUM_KEYS[i]) or inp.key_pressed(KP_KEYS[i]):
                self.pick(self.pool[i])
                return
        if inp.clicked(1):
            for i, r in enumerate(self.card_rects):
                if r.collidepoint(inp.mouse_pos):
                    self.pick(self.pool[i])
                    return
        elif inp.pressed("confirm"):
            self.pick(self.pool[self.cursor])

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        sx, sy = self.shake.offset
        self._draw_header(surf)
        self._draw_side_cards(surf)
        self._draw_arena(surf, sx, sy)
        self._draw_cards(surf)
        self._draw_wheel(surf)
        self.draw_fx(surf)

    def _draw_header(self, surf):
        cx = WIDTH // 2
        draw_vtext(surf, f"Round {self.round}", (cx, 40), 22, theme.TEXT, anchor="center", weight=1.2)
        draw_vtext(surf, f"First to {TARGET} points", (cx, 70), 12, theme.TEXT_DIM, anchor="center")

    def _pips(self, surf, x, y, n, color):
        for i in range(TARGET):
            px = x + (i - (TARGET - 1) / 2) * 24
            if i < n:
                draw.circle(surf, color, (px, y), 8)
            else:
                draw.circle(surf, theme.SURFACE_3, (px, y), 7, 2)

    def _build_columns(self) -> None:
        """Pre-render the static parts of both side columns (stat panels and the rule wheel panel)."""
        self._col_x = {"left": 20, "right": WIDTH - 20 - 260}
        for side in ("left", "right"):
            col = pygame.Surface((260, 630), pygame.SRCALPHA)
            ox = 28            # panels are 204 wide inside a 260 wide strip
            low = pygame.Rect(ox, 260, 204, 326)
            hud.tile(col, low)
            if side == "left":
                y = low.y + 34
                for label in ("WIN RATE", "STREAK", "BEST STREAK", "W / L / D"):
                    draw_vtext(col, label, (low.x + 20, y), 10, theme.TEXT_FAINT, weight=1.05)
                    y += 76
            else:
                draw_vtext(col, "RULE WHEEL", (low.centerx, low.y + 26), 10, theme.TEXT_FAINT, anchor="center",
                           weight=1.05)
                col.blit(self._wheel_surf, (self._wheel_origin[0] - self._col_x["right"], self._wheel_origin[1] - 90))
            if side == "left":
                self._col_left = col
            else:
                self._col_right = col

    def _draw_side_cards(self, surf):
        surf.blit(self._col_left, (self._col_x["left"], 90))
        surf.blit(self._col_right, (self._col_x["right"], 90))
        for who, color, x in (("you", YOU_COLOR, 48), ("cpu", CPU_COLOR, WIDTH - 48 - 204)):
            rect = pygame.Rect(x, 110, 204, 220)
            lead = self.points[who] > self.points["cpu" if who == "you" else "you"]
            # the leader's tile is a step lighter; no outline
            hud.tile(surf, rect, color=theme.SURFACE_2 if lead else theme.SURFACE)
            name = "You" if who == "you" else "CPU"
            nw = measure(name, 16, 1.15)
            nx = rect.centerx - (nw + 20) // 2
            draw.circle(surf, color, (nx + 5, rect.y + 28), 5)
            draw_vtext(surf, name, (nx + 20, rect.y + 28), 16, theme.TEXT, anchor="midleft", weight=1.15)
            pop = 1.0 + 0.35 * max(0.0, 1 - (self.time - self.score_pop[who]) * 3.0)
            draw_vtext(surf, str(self.points[who]), (rect.centerx, rect.y + 96), 54 * pop, theme.TEXT,
                       anchor="center", weight=1.25)
            self._pips(surf, rect.centerx, rect.y + 160, self.points[who], color)
            draw_vtext(surf, f"OF {TARGET}", (rect.centerx, rect.y + 192), 10, theme.TEXT_FAINT, anchor="center",
                       weight=1.05)
        # player stats (left, below)
        rate = f"{int(round(100 * self.wins / self.rounds_played))}%" if self.rounds_played else "--"
        values = (rate, f"{self.streak}", f"{self.best_streak}", f"{self.wins} / {self.losses} / {self.ties}")
        y = 350 + 34
        for value in values:
            draw_vtext(surf, value, (68, y + 30), 22, theme.TEXT, weight=1.15)
            y += 76
        if self.streak >= 2:
            icons.draw_icon(surf, "bolt", (216, 350 + 100), 26, theme.AMBER)

    def _hand_pose(self, who: str):
        """Position, scale, tilt, gesture and alpha of one hand for the current state."""
        base_x = PLAYER_X if who == "you" else CPU_X
        sign = 1 if who == "you" else -1
        kind = "rock"
        x, y, scale, tilt, alpha = base_x, HAND_Y, 1.0, 0.0, 255
        t = self.state_t
        calm = self.reduced_motion
        if self.state == "choose":
            y += 0 if calm else math.sin(self.time * 2.2 + (0 if who == "you" else 1.3)) * 6
            tilt = 0 if calm else math.sin(self.time * 1.6) * 3 * sign
        elif self.state == "countdown":
            ph = (t % BEAT) / BEAT
            y -= 0 if calm else 46 * math.sin(math.pi * ph) ** 1.2
            tilt = 0 if calm else (-10 * sign) * math.sin(math.pi * ph)
            scale = 1.0 + (0.04 * (1 - ph) if not calm else 0)
            x += sign * 0
        else:
            pick = self.player_pick if who == "you" else self.cpu_pick
            if t < CLASH_AT:
                k = t / CLASH_AT
                x = base_x + sign * (-110 * out_cubic(k))
                scale = 0.94
            else:
                kind = pick
                k = clamp((t - CLASH_AT) / 0.45)
                x = base_x + sign * (-110 * (1 - out_back(k)))
                scale = 1.0 + 0.28 * (1 - out_back(k))
                if self.result != 0 and t > CLASH_AT + 0.3:
                    won = (self.result > 0) == (who == "you")
                    if won:
                        scale *= 1.08 + (0 if calm else 0.02 * math.sin(self.time * 6))
                    else:
                        scale *= 0.9
                        alpha = 150
                        x += 0 if calm else math.sin(self.time * 40) * 3 * max(0.0, 1 - (t - CLASH_AT - 0.3) * 2)
        return kind, x, y, scale, tilt, alpha

    def _hand_img(self, kind: str, flip: bool, tilt: float, scale: float) -> pygame.Surface:
        spr = gesture_sprite(kind, HAND_SIZE, flip=flip)
        tq = round(tilt / 2) * 2
        sq = round(scale * 40) / 40
        if tq == 0 and abs(sq - 1) < 0.01:
            return spr
        return draw.cached(("rd_hand", kind, flip, tq, sq), lambda: pygame.transform.rotozoom(spr, tq, sq))

    def _draw_hand(self, surf, who: str, sx: int, sy: int):
        kind, x, y, scale, tilt, alpha = self._hand_pose(who)
        if self.state == "reveal" and self.clashed and self.result != 0:
            won = (self.result > 0) == (who == "you")
            if won:
                qglow(surf, (x + sx, y + sy), 130, GESTURE_COLORS[kind], 0.25)
        img = self._hand_img(kind, who == "cpu", tilt, scale)
        if alpha < 255:
            img = img.copy()
            img.set_alpha(alpha)
        shadow_w = int(110 * scale) // 8 * 8
        draw.round_rect(surf, pygame.Rect(int(x + sx - shadow_w // 2), int(HAND_Y + 112 + sy), shadow_w, 10),
                        (0, 0, 0, 70), 5)
        surf.blit(img, img.get_rect(center=(round(x + sx), round(y + sy))))

    def _draw_arena(self, surf, sx, sy):
        cx = WIDTH // 2
        self._draw_hand(surf, "you", sx, sy)
        self._draw_hand(surf, "cpu", sx, sy)
        for name, nx, ncol in (("You", PLAYER_X, YOU_COLOR), ("CPU", CPU_X, CPU_COLOR)):
            half = (measure(name, 13, 1.05) + 16) // 2
            draw.circle(surf, ncol, (nx - half + 4, HAND_Y + 140), 4)
            draw_vtext(surf, name, (nx - half + 16, HAND_Y + 140), 13, theme.TEXT_DIM, anchor="midleft", weight=1.05)
        t = self.state_t
        if self.state == "countdown":
            n = int(t / BEAT)
            label = ("3", "2", "1", "Go!")[min(n, 3)]
            ph = (t - n * BEAT) / BEAT
            k = out_back(clamp(ph * 3.5))
            col = theme.AMBER if label == "Go!" else theme.TEXT
            size = (70 if label != "Go!" else 56) * (0.6 + 0.4 * k)
            draw_vtext(surf, label, (cx, HAND_Y - 10), size, col, anchor="center", weight=1.25, shadow=True,
                       alpha=int(255 * (1 - 0.5 * max(0.0, ph - 0.7) / 0.3)))
            draw_vtext(surf, "Locked in", (cx, HAND_Y + 62), 13, theme.TEXT_DIM, anchor="center", weight=1.05)
        elif self.state == "choose":
            msg = self._choose_hint()
            a = 0.65 + 0.35 * (0.5 + 0.5 * math.sin(self.time * 3.5))
            draw_text(surf, msg, (cx, 134), 15, theme.mix(theme.TEXT_DIM, theme.TEXT, a), anchor="center")
        elif self.state == "reveal" and self.clashed:
            k = out_back(clamp((t - CLASH_AT) / 0.35))
            if self.result > 0:
                txt, col = "You win the round", YOU_COLOR
            elif self.result < 0:
                txt, col = "CPU wins the round", CPU_COLOR
            else:
                txt, col = "Draw, go again", theme.TEXT_DIM
            rect = hud.banner(surf, txt, (cx, 132), size=20, alpha=int(255 * k))
            if self.result != 0:
                draw.circle(surf, col, (rect.x + 16, rect.centery), 4)
            draw_text(surf, self.shown_text, (cx, 428), 16, theme.TEXT, anchor="center",
                      alpha=int(255 * clamp((t - CLASH_AT - 0.15) / 0.2)))
            if t > 0.8 and not self.decided:
                draw_text(surf, "Space or click to continue", (cx, 454), 13, theme.TEXT_FAINT, anchor="center")

    def _choose_hint(self) -> str:
        n = len(self.pool)
        if self.input.last_device in ("mouse", "touch"):
            return "Click a gesture" if not self.placed_any else "Pick your gesture"
        return f"Press 1-{n}, or arrows and Space"

    def _card_body(self, i: int, state: str) -> pygame.Surface:
        """Cached card bitmap (with shadow margin) for the normal, dim or locked look."""
        key = (i, state)
        surf = self._card_cache.get(key)
        if surf is not None:
            return surf
        g = self.pool[i]
        r = self.card_rects[i]
        col = GESTURE_COLORS[g]
        m = 30
        surf = pygame.Surface((r.w + 2 * m, r.h + 2 * m), pygame.SRCALPHA)
        body = pygame.Rect(m, m, r.w, r.h)
        draw.round_rect(surf, body, (*(theme.SURFACE_2 if state == "locked" else theme.SURFACE),
                                     215 if state == "dim" else 245), theme.RADIUS_M)
        size = 100 if len(self.pool) == 3 else 90
        spr = gesture_sprite(g, size)
        if state == "dim":
            spr = spr.copy()
            spr.set_alpha(100)
        surf.blit(spr, spr.get_rect(center=(body.centerx, body.y + 84)))
        draw_vtext(surf, LABELS[g], (body.centerx, body.y + 152), 15 if len(self.pool) == 3 else 13,
                   theme.TEXT if state != "dim" else theme.TEXT_FAINT, anchor="center", weight=1.15)
        badge = pygame.Rect(0, 0, 26, 26)
        badge.center = (body.x + 22, body.y + 22)
        draw.round_rect(surf, badge, theme.SURFACE_3 if state != "locked" else col, 8)
        draw_vtext(surf, str(i + 1), badge.center, 13, theme.TEXT if state != "locked" else theme.TEXT_DARK,
                   anchor="center", weight=1.1)
        if state == "locked":
            draw_vtext(surf, "Locked", (body.centerx, body.bottom - 20), 12, theme.TEXT_DIM, anchor="center", weight=1.05)
        self._card_cache[key] = surf
        return surf

    def _draw_cards(self, surf):
        choose = self.state == "choose"
        for i, g in enumerate(self.pool):
            r = self.card_rects[i]
            k = self.hover_k[i]
            col = GESTURE_COLORS[g]
            locked = self.player_pick == g and not choose
            dim = (not choose) and not locked
            lift = int(10 * k) + (6 if locked else 0)
            body = r.move(0, -lift)
            surf.blit(self._card_body(i, "locked" if locked else "dim" if dim else "normal"), (body.x - 30, body.y - 30))
            glow_k = max(k, 1.0 if locked else 0.0)
            if glow_k > 0.05:
                draw.outline_rect(surf, body, (*col, qa(230 * glow_k)), 16, 2)
            if choose and self.cursor == i and self._cursor_visible():
                pulse = 0.5 if self.reduced_motion else 0.5 + 0.5 * math.sin(self.time * 6)
                draw.outline_rect(surf, body.inflate(10, 10), (*col, qa(150 + 90 * pulse)), 20, 2)

    def _focus_gesture(self) -> str | None:
        if self.state == "choose":
            return self.pool[self.cursor] if self._cursor_visible() else None
        if self.state == "reveal" and self.clashed:
            return self.player_pick
        return self.player_pick if self.state == "countdown" else None

    def _draw_wheel(self, surf):
        rect = pygame.Rect(WIDTH - 48 - 204, 350, 204, 326)
        focus = self._focus_gesture()
        if focus is not None:
            for loser in beats(focus, self.pool):
                self._arrow(surf, focus, loser, theme.GREEN, 3)
            for winner in beaten_by(focus, self.pool):
                self._arrow(surf, winner, focus, theme.RED, 3)
            x, y = self._node_pos(focus)
            draw.circle(surf, GESTURE_COLORS[focus], (x, y), 22, 2)
            qglow(surf, (x, y), 40, GESTURE_COLORS[focus], 0.4)
            wins = ", ".join(LABELS[g] for g in beats(focus, self.pool))
            loses = ", ".join(LABELS[g] for g in beaten_by(focus, self.pool))
            draw_text(surf, f"{LABELS[focus]} beats {wins}", (rect.centerx, rect.y + 236), 14, theme.GREEN,
                      anchor="center", max_width=rect.w - 24)
            draw_text(surf, f"Loses to {loses}", (rect.centerx, rect.y + 262), 14, theme.RED, anchor="center",
                      max_width=rect.w - 24)
        else:
            draw_text(surf, "Pick a gesture to see", (rect.centerx, rect.y + 242), 14, theme.TEXT_FAINT, anchor="center")
            draw_text(surf, "what it beats", (rect.centerx, rect.y + 262), 14, theme.TEXT_FAINT, anchor="center")
        if self.state == "reveal" and self.clashed and self.result != 0:
            win, lose = (self.player_pick, self.cpu_pick) if self.result > 0 else (self.cpu_pick, self.player_pick)
            col = YOU_COLOR if self.result > 0 else CPU_COLOR
            self._arrow(surf, win, lose, col, 4)
        # CPU read meter
        if self.read_rounds >= 3:
            pct = int(round(100 * self.read_hits / self.read_rounds))
            draw_text(surf, f"CPU read you {pct}%", (rect.centerx, rect.bottom - 24), 13, theme.TEXT_DIM, anchor="center")
        else:
            draw_text(surf, "CPU learns your habits", (rect.centerx, rect.bottom - 24), 13, theme.TEXT_FAINT,
                      anchor="center")

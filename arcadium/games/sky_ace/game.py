"""Sky Ace gameplay: a vertical shooter with waves, power-ups, bombs and a boss every fifth wave."""

from __future__ import annotations

import math
import random

import pygame

from ...config import WIDTH
from ...core.tween import clamp, damp, out_cubic
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_vtext, measure
from ..base import GameScene
from . import art
from .art import FH, FW
from .enemies import GROUND_SPEED, Boss, Diver, Enemy, Fighter, Gunship, Turret, Weaver

FX0 = (WIDTH - FW) // 2
FIELD = pygame.Rect(FX0, 0, FW, FH)
PLAYER_R = 6.0
BOMB_C = (FX0 + 48, FH - 48)
BOMB_R = 30
BULLET_R = {"orb": 5.5, "needle": 4.0, "big": 8.5}
MAX_EBULLETS = 340
PICKUP_NAMES = {"spread": "SPREAD SHOT", "rapid": "RAPID FIRE", "shield": "SHIELD", "bomb": "+1 BOMB",
                "heart": "REPAIRED"}
BUFF_TIME = {"spread": 12.0, "rapid": 10.0}


def glow(surf, pos, radius, color, strength):
    """Glow with strength snapped to steps so the glow cache is reused every frame."""
    draw.glow(surf, pos, radius, color, max(0.1, round(strength * 6) / 6))


def _edge_shades():
    """Soft dark edges around the field, as four thin strips (much cheaper than a full-size vignette)."""
    def make():
        dark, clear = (0, 0, 0, 150), (0, 0, 0, 0)
        return {
            "top": draw.vgradient((FW, 90), dark, clear),
            "bottom": draw.vgradient((FW, 90), clear, dark),
            "left": draw.hgradient((56, FH), dark, clear),
            "right": draw.hgradient((56, FH), clear, dark),
        }
    return art.spr("edges", make)


class SkyAce(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.hard = mode == "Hard"
        self.fsurf = pygame.Surface((FW, FH))
        self._bg = None
        self.backdrop = Backdrop(colors=(theme.BLUE, theme.CYAN, theme.VIOLET), blob_strength=0.2, seed=5)
        self.started = False
        self.px, self.py = FW / 2, FH - 96.0
        self.bank = 0.0
        self.max_hearts = 2 if self.hard else 3
        self.hearts = self.max_hearts
        self.bombs = 1
        self.shield = False
        self.spread_t = 0.0
        self.rapid_t = 0.0
        self.fire_cd = 0.0
        self.invuln = 0.0
        self.streak = 0
        self.streak_t = 0.0
        self.max_mult = 1
        self.kills = 0
        self.bosses = 0
        self.wave = 0
        self.wave_state = "idle"      # idle | gap | active
        self.gap_t = 0.6
        self.wave_t = 0.0
        self.queue: list = []
        self.wave_drops = 0
        self.banner_t = 0.0
        self.banner_text = ("", "")
        self.warn_t = 0.0
        self.enemies: list[Enemy] = []
        self.ebullets: list[list] = []     # x, y, vx, vy, kind, radius
        self.pbullets: list[list] = []     # x, y, vx, vy
        self.pickups: list[list] = []      # x, y, kind, age
        self.bomb_t = 0.0
        self.bomb_hit: set = set()
        self.ui_press = False
        self.scroll = 0.0
        self.tutorial_t = 0.0
        self.moved = False
        self.fired = False
        self.dead_t = 0.0
        self.engine_t = 0.0
        self.warn_beep = 0.0
        self.boss: Boss | None = None
        self.bspeed = 1.0 * (1.15 if self.hard else 1.0)
        self.fire_mul = 1.0 * (1.3 if self.hard else 1.0)
        rnd = random.Random(9)
        self.clouds = [[rnd.uniform(-60, FW - 40), rnd.uniform(0, FH), rnd.choice((0, 1, 2)), rnd.uniform(150, 230)]
                       for _ in range(6)]
        self.audio.define("sa_shot", wave="square", freq=1500, freq_end=520, duration=0.06, attack=0.001,
                          decay=0.04, sustain=0.0, release=0.02, volume=0.07, duty=0.3)
        self.audio.define("sa_efire", wave="triangle", freq=700, freq_end=380, duration=0.1, attack=0.002,
                          decay=0.06, sustain=0.2, release=0.03, volume=0.09)
        self.audio.define("sa_hit", wave="noise", freq=1400, freq_end=500, duration=0.05, attack=0.001, decay=0.03,
                          sustain=0.0, release=0.02, volume=0.12, lowpass=0.5)
        self.audio.define("sa_alarm", wave="square", freq=520, freq_end=330, duration=0.28, attack=0.005,
                          decay=0.1, sustain=0.6, release=0.1, volume=0.16, duty=0.5)
        self.audio.warm("sa_shot", "sa_hit", "explode", "powerup", "hurt", "boom")

    # ------------------------------------------------------------------ helpers
    @property
    def mult(self) -> int:
        return 1 + min(7, self.streak // 4)

    def shoot(self, x, y, angle, speed, kind="orb"):
        if len(self.ebullets) >= MAX_EBULLETS:
            return
        sp = speed * self.bspeed
        self.ebullets.append([x, y, math.cos(angle) * sp, math.sin(angle) * sp, kind, BULLET_R[kind]])
        self.audio.play("sa_efire", 0.5, cooldown=0.09)

    def shoot_at(self, x, y, speed, kind="orb", off=0.0):
        self.shoot(x, y, math.atan2(self.py - y, self.px - x) + off, speed, kind)

    # ------------------------------------------------------------------ waves
    def _build_wave(self, n):
        q: list = []
        hp_bonus = n // 6 + (1 if self.hard else 0)
        if n % 5 == 0:
            idx = n // 5 - 1
            q.append((2.8, lambda i=idx: Boss(self, i)))
            return q
        if n == 1:
            seq = ["weave"]
        elif n == 2:
            seq = ["weave", "dive"]
        elif n == 3:
            seq = ["vee"]
        elif n == 4:
            seq = ["turrets", "weave"]
        else:
            pool = ["weave", "dive", "vee", "turrets"] + (["gun"] if n >= 6 else [])
            random.shuffle(pool)
            seq = pool[:2 if n < 9 else 3]
            if seq == ["turrets"]:
                seq.append("weave")
        t = 0.6
        for p in seq:
            t = self._add_pattern(q, p, n, t, hp_bonus)
        q.sort(key=lambda it: it[0])
        return q

    def _add_pattern(self, q, kind, n, t, hp_bonus):
        if kind == "weave":
            cnt = min(9, 5 + n // 2)
            shoots = n >= 3
            speed = 118 + n * 3
            bx = random.choice((FW * 0.32, FW * 0.5, FW * 0.68))
            ph = random.choice((0.0, math.pi))
            cols = 2 if n >= 5 else 1
            for c in range(cols):
                for i in range(cnt):
                    q.append((t + i * 0.42 + c * 0.2, lambda bx=bx, ph=ph + c * math.pi, sp=speed, sh=shoots,
                              hp=1 + (n >= 11): Weaver(self, bx, ph, 100, sp, 2.0, hp, sh)))
            return t + cnt * 0.42 + 1.6
        if kind == "dive":
            cnt = min(7, 3 + n // 3)
            for i in range(cnt):
                x = random.uniform(70, FW - 70)
                ty = random.uniform(110, 260)
                q.append((t + i * 0.75, lambda x=x, ty=ty: Diver(self, x, ty, 2 + hp_bonus)))
            return t + cnt * 0.75 + 2.4
        if kind == "vee":
            size = 5 if n < 8 else 7
            mid = size // 2
            for i in range(size):
                off = i - mid
                q.append((t, lambda dx=off * 52, dy=(mid - abs(off)) * 30, i=i: Fighter(
                    self, dx, dy, 0.0, 2 + hp_bonus, True, 13.0, i)))
            return t + 4.5
        if kind == "turrets":
            cnt = min(5, 2 + n // 4)
            for i in range(cnt):
                x = random.uniform(60, FW - 60)
                q.append((t + i * 1.7, lambda x=x: Turret(self, x, 4 + hp_bonus)))
            return t + cnt * 1.7 + 0.5
        cnt = 2 if n >= 12 else 1
        for i in range(cnt):
            x = FW / 2 if cnt == 1 else FW * (0.3 + 0.4 * i)
            q.append((t + i * 0.8, lambda x=x: Gunship(self, x, int((14 + n) * (1.3 if self.hard else 1.0)))))
        return t + 3.0

    def _next_wave(self):
        self.wave += 1
        n = self.wave
        self.bspeed = min(1.35, 1 + 0.012 * n) * (1.15 if self.hard else 1.0)
        self.fire_mul = min(1.8, 1 + 0.035 * n) * (1.3 if self.hard else 1.0)
        self.queue = self._build_wave(n)
        self.wave_t = 0.0
        self.wave_drops = 0
        self.wave_state = "active"
        if n % 5 == 0:
            self.warn_t = 2.6
            self.banner_text = ("WARNING", "BOSS APPROACHING")
            self.banner_t = 2.6
            self.audio.play("charge", 0.6)
        else:
            self.banner_text = (f"WAVE {n}", "")
            self.banner_t = 1.8
            self.audio.play("pickup", 0.5, pitch=0.9)

    def _wave_clear(self):
        bonus = 100 * self.wave
        self.score += bonus
        self.wave_state = "gap"
        self.gap_t = 2.2
        self.floaters.add(FW / 2, 330, f"WAVE CLEAR +{bonus}", theme.LIME, 20, 1.4, 40)
        self.audio.play("win", 0.4)

    # ------------------------------------------------------------------ effects
    def _spark(self, x, y, color, count, direction, spread):
        """Spark streaks without the per-particle glow (cheaper when there are many)."""
        self.particles.emit(x, y, count, color, speed=(150, 400), angle=(direction - spread, direction + spread),
                            life=(0.15, 0.35), size=(1.5, 3), kind="spark", drag=4.0)

    def _explode(self, x, y, size=1.0, color=theme.ORANGE):
        cols = [color, theme.AMBER, theme.WHITE, theme.RED]
        n = int(14 + 22 * size)
        self.particles.burst(x, y, color, n, 0.8 + 0.4 * size, glow=False, colors=cols)
        self.particles.emit(x, y, 1, theme.AMBER, kind="ring", size=(22 + 26 * size,) * 2, end_size=0.2,
                            life=(0.35, 0.45), speed=(0, 0), drag=0)
        self.particles.emit(x, y, int(5 + 6 * size), color, speed=(60, 260 * (0.6 + 0.5 * size)), life=(0.5, 1.0),
                            size=(2, 4), gravity=260, drag=1.2, kind="square", spin=(-600, 600),
                            colors=[(110, 118, 150), (70, 76, 110), theme.ORANGE])
        self.particles.emit(x, y, 1, color, speed=(0, 0), life=(0.18, 0.24), size=(10 + 12 * size,) * 2, glow=True,
                            drag=0)

    def boss_phase_change(self, boss: Boss):
        self.audio.play("boom", 0.6)
        self.shake.add(0.5)
        self.flash.trigger(theme.WHITE, 0.3)
        self._wipe_bullets(boss.x, boss.y, 1000, score=False)
        self.floaters.add(boss.x, boss.y + 70, f"PHASE {boss.phase + 1}", theme.RED, 22, 1.2, 30)
        self._explode(boss.x, boss.y, 1.4, theme.RED)

    def _wipe_bullets(self, x, y, radius, score=True):
        keep = []
        r2 = radius * radius
        for b in self.ebullets:
            if (b[0] - x) ** 2 + (b[1] - y) ** 2 <= r2:
                self.particles.emit(b[0], b[1], 1, theme.AMBER, speed=(10, 60), life=(0.2, 0.35), size=(3, 4),
                                    glow=True)
                if score:
                    self.score += 5
            else:
                keep.append(b)
        self.ebullets = keep

    # ------------------------------------------------------------------ player
    def _hurt(self):
        if self.invuln > 0 or self.hearts <= 0:
            return
        self.streak = 0
        self.streak_t = 0.0
        if self.shield:
            self.shield = False
            self.invuln = 1.2
            self.audio.play("hit", 0.7)
            self.flash.trigger(theme.CYAN, 0.25)
            self.particles.burst(self.px, self.py, theme.CYAN, 22, 0.9, glow=False)
            self.particles.emit(self.px, self.py, 1, theme.CYAN, kind="ring", size=(60, 60), end_size=0.3,
                                life=(0.35, 0.4), speed=(0, 0), drag=0)
            self._wipe_bullets(self.px, self.py, 130, score=False)
            self.shake.add(0.3)
            return
        self.hearts -= 1
        self.shake.add(0.6 if self.hearts else 0.9)
        self.hitstop(0.08)
        self.flash.trigger(theme.RED, 0.35)
        self.spread_t = max(0.0, self.spread_t - 4)
        self.rapid_t = max(0.0, self.rapid_t - 4)
        self._explode(self.px, self.py, 0.9, theme.CYAN)
        self.audio.play("hurt", 0.8)
        if self.hearts <= 0:
            self._die()
        else:
            self.invuln = 2.0
            self._wipe_bullets(self.px, self.py, 160, score=False)

    def _die(self):
        self._explode(self.px, self.py, 1.6, theme.CYAN)
        self.audio.play("explode", 0.9)
        self.dead_t = 0.0
        self.game_over(delay=1.4, stats=[("Wave", self.wave), ("Kills", self.kills), ("Best multiplier", f"x{self.max_mult}"),
                                         ("Bosses", self.bosses)])

    def _fire(self):
        spread = self.spread_t > 0
        rapid = self.rapid_t > 0
        sp = 880.0
        kind = "hot" if (spread or rapid) else "norm"
        if spread:
            for a in (-0.36, -0.18, 0.0, 0.18, 0.36):
                self.pbullets.append([self.px + a * 28, self.py - 24, math.sin(a) * sp, -math.cos(a) * sp, kind])
        else:
            for dx in (-9, 9):
                self.pbullets.append([self.px + dx, self.py - 22, 0.0, -sp, kind])
        self.fire_cd = 0.06 if rapid else 0.1
        self.audio.play("sa_shot", 0.55, cooldown=0.06)
        self.particles.emit(self.px, self.py - 26, 1, theme.CYAN, speed=(0, 20), life=(0.08, 0.12), size=(5, 6),
                            glow=True, drag=0)
        self.fired = True

    def _bomb(self):
        if self.bombs <= 0 or self.bomb_t > 0 or self.hearts <= 0:
            return
        self.bombs -= 1
        self.bomb_t = 0.0001
        self.bomb_hit = set()
        self.invuln = max(self.invuln, 1.3)
        self.audio.play("boom", 1.0)
        self.audio.play("charge", 0.4, pitch=1.0)
        self.flash.trigger(theme.WHITE, 0.6, 3.0)
        self.shake.add(0.7)
        self.hitstop(0.06)

    def _collect(self, kind, x, y):
        col = art.PICKUPS[kind][0]
        self.score += 50
        if kind == "spread":
            self.spread_t = BUFF_TIME["spread"]
        elif kind == "rapid":
            self.rapid_t = BUFF_TIME["rapid"]
        elif kind == "shield":
            self.shield = True
        elif kind == "bomb":
            self.bombs = min(3, self.bombs + 1)
        else:
            self.hearts = min(self.max_hearts, self.hearts + 1)
        self.audio.play("powerup", 0.7)
        self.floaters.add(x, y - 26, PICKUP_NAMES[kind], col, 16, 1.1, 40)
        self.particles.burst(x, y, col, 16, 0.7, glow=False)
        self.particles.emit(x, y, 1, col, kind="ring", size=(44, 44), end_size=0.2, life=(0.3, 0.35), speed=(0, 0),
                            drag=0)

    def _drop(self, x, y, force=False):
        self.wave_drops += 1
        kinds = ["spread", "rapid", "shield", "bomb"]
        weights = [28, 28, 20, 14]
        if self.hearts < self.max_hearts:
            kinds.append("heart")
            weights.append(14)
        kind = random.choices(kinds, weights)[0]
        self.pickups.append([x, y, kind, 0.0])
        if force:
            self.particles.emit(x, y, 1, theme.WHITE, kind="ring", size=(30, 30), end_size=0.3, life=(0.3, 0.3),
                                speed=(0, 0), drag=0)

    # ------------------------------------------------------------------ enemy damage
    def _hit_enemy(self, e: Enemy, dmg: int, x: float, y: float):
        if isinstance(e, Boss):
            if e.dying > 0:
                return
            if e.invuln > 0 or not e.entered:
                self._spark(x, y, theme.WHITE, 3, 90, 60)
                self.audio.play("sa_hit", 0.3, pitch=0.8, cooldown=0.05)
                return
        e.hp -= dmg
        e.flash = 0.07
        self.score += 1
        self._spark(x, y, theme.AMBER, 3, 270, 80)
        self.audio.play("sa_hit", 0.5, cooldown=0.04)
        if e.hp <= 0 and not e.dead:
            if isinstance(e, Boss):
                self._boss_down(e)
            else:
                self._kill(e)

    def _award(self, e: Enemy):
        self.streak += 1
        self.streak_t = 2.6
        m = self.mult
        if m > self.max_mult:
            self.max_mult = m
            if m > 1:
                self.floaters.add(self.px, self.py - 60, f"x{m} STREAK", theme.AMBER, 20, 1.0, 40)
                self.audio.play("score", 0.5, pitch=1.0 + 0.04 * m)
        pts = e.score * m
        self.score += pts
        self.kills += 1
        self.floaters.add(e.x, e.y - e.r, f"+{pts}", theme.WHITE if m == 1 else theme.AMBER, 16 if not e.big else 22,
                          0.8, 46)

    def _kill(self, e: Enemy):
        e.dead = True
        self._award(e)
        size = 1.2 if e.big else (0.6 if e.kind != "turret" else 0.9)
        self._explode(e.x, e.y, size, theme.ORANGE if e.kind != "turret" else theme.AMBER)
        self.audio.play("explode", 0.5 if not e.big else 0.9, pitch=random.choice((0.85, 1.0, 1.15)), cooldown=0.04)
        self.shake.add(0.35 if e.big else 0.07)
        if e.big:
            self.hitstop(0.06)
            self.flash.trigger(theme.WHITE, 0.15)
        last = not self.queue and sum(1 for o in self.enemies if not o.dead) == 0
        if random.random() < e.drop or (last and self.wave_drops == 0):
            self._drop(e.x, e.y, force=True)

    def _boss_down(self, e: Boss):
        e.hp = 0
        e.dying = 0.001
        self.bosses += 1
        self.score += e.score * self.mult
        self.floaters.add(e.x, e.y + 60, f"+{e.score * self.mult:,}", theme.AMBER, 28, 1.8, 40)
        self._wipe_bullets(e.x, e.y, 1200, score=False)
        self.audio.play("boom", 1.0)
        self.shake.add(0.8)
        self.hitstop(0.12)
        self.flash.trigger(theme.WHITE, 0.5)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.frozen:
            return
        self.scroll = (self.scroll + GROUND_SPEED * dt) % FH
        for c in self.clouds:
            c[1] += c[3] * dt
            if c[1] > FH + 80:
                c[1] = -120
                c[0] = random.uniform(-60, FW - 40)
                c[2] = random.choice((0, 1, 2))
        self.invuln = max(0.0, self.invuln - dt)
        if self.over:
            return
        inp = self.input
        if not self.started:
            if inp.any_pressed():
                self.started = True
            self._move_player(dt)
            return
        self.tutorial_t += dt
        if inp.clicked(1) and math.hypot(inp.mouse_pos[0] - BOMB_C[0], inp.mouse_pos[1] - BOMB_C[1]) <= BOMB_R + 10:
            self.ui_press = True
            self._bomb()
        self._move_player(dt)
        if not inp.mouse_down(1) and not inp.clicked(1):
            self.ui_press = False

        # firing: keyboard hold, or mouse button / touch held (not on the bomb button)
        fire = inp.held("action") or (inp.mouse_down(1) and not self.ui_press)
        self.fire_cd -= dt
        if fire and self.fire_cd <= 0 and self.hearts > 0:
            self._fire()
        self.spread_t = max(0.0, self.spread_t - dt)
        self.rapid_t = max(0.0, self.rapid_t - dt)
        if inp.pressed("action2") or inp.clicked(3):
            self._bomb()

        self.streak_t -= dt
        if self.streak_t <= 0:
            self.streak = 0

        self._update_waves(dt)
        for e in self.enemies:
            e.update(self, dt)
        self._update_bullets(dt)
        self._update_bomb(dt)
        self._update_pickups(dt)
        self._enemy_contacts()
        done = []
        for e in self.enemies:
            if isinstance(e, Boss) and e.dying > 0:
                self._boss_dying(e, dt)
                if e.dying > 1.9:
                    done.append(e)
        for e in done:
            self._boss_finish(e)
        self.enemies = [e for e in self.enemies if not e.dead]
        self.boss = next((e for e in self.enemies if isinstance(e, Boss)), None)

    def _move_player(self, dt):
        inp = self.input
        ax, ay = inp.axis()
        old = self.px
        speed = 380.0
        pointer = inp.last_device in ("mouse", "touch")
        if ax or ay:
            self.px += ax * speed * dt
            self.py += ay * speed * dt
            self.moved = True
        elif pointer and not self.ui_press and (self.started or inp.mouse_down(1)):
            mx, my = inp.mouse_pos
            if FIELD.inflate(40, 0).collidepoint((mx, my)) and self.started:
                tx = mx - FX0
                ty = my - (80 if inp.last_device == "touch" else 24)
                k = min(1.0, dt * 13)
                step = 1300 * dt
                self.px += clamp((tx - self.px) * k, -step, step)
                self.py += clamp((ty - self.py) * k, -step, step)
                self.moved = True
        self.px = clamp(self.px, 26, FW - 26)
        self.py = clamp(self.py, 90, FH - 40)
        vx = (self.px - old) / dt if dt > 0 else 0.0
        self.bank = damp(self.bank, clamp(vx / 320, -1, 1) * 2, 12, dt)

    def _update_waves(self, dt):
        self.banner_t = max(0.0, self.banner_t - dt)
        if self.warn_t > 0:
            self.warn_t -= dt
            self.warn_beep -= dt
            if self.warn_beep <= 0:
                self.warn_beep = 0.55
                self.audio.play("sa_alarm", 0.7)
        if self.wave_state == "idle":
            self.gap_t -= dt
            if self.gap_t <= 0:
                self._next_wave()
            return
        if self.wave_state == "gap":
            self.gap_t -= dt
            if self.gap_t <= 0:
                self._next_wave()
            return
        self.wave_t += dt
        while self.queue and self.queue[0][0] <= self.wave_t:
            _t, make = self.queue.pop(0)
            e = make()
            self.enemies.append(e)
            if isinstance(e, Boss):
                self.audio.play("boom", 0.5, pitch=0.7)
                self.shake.add(0.3)
        if not self.queue and not any(not e.dead for e in self.enemies):
            self._wave_clear()

    def _update_bullets(self, dt):
        # player bullets
        keep = []
        enemies = [e for e in self.enemies if not e.dead]
        for b in self.pbullets:
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            if b[1] < -30 or b[0] < -20 or b[0] > FW + 20:
                continue
            hit = False
            for e in enemies:
                dx, dy = b[0] - e.x, b[1] - e.y
                if e.kind == "boss":
                    inside = (dx / 104) ** 2 + (dy / 66) ** 2 < 1
                else:
                    r = e.r + 4
                    inside = dx * dx + dy * dy < r * r
                if inside:
                    self._hit_enemy(e, 1, b[0], b[1])
                    hit = True
                    break
            if not hit:
                keep.append(b)
        self.pbullets = keep
        # enemy bullets vs player
        keep = []
        px, py = self.px, self.py
        alive = self.hearts > 0
        for b in self.ebullets:
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            if b[1] < -40 or b[1] > FH + 40 or b[0] < -40 or b[0] > FW + 40:
                continue
            if alive and self.invuln <= 0:
                r = b[5] + PLAYER_R
                dx, dy = b[0] - px, b[1] - py
                if dx * dx + dy * dy < r * r:
                    self._hurt()
                    continue
            keep.append(b)
        self.ebullets = keep

    def _update_bomb(self, dt):
        if self.bomb_t <= 0:
            return
        self.bomb_t += dt
        k = self.bomb_t / 0.75
        radius = 40 + 820 * out_cubic(min(1.0, k))
        self._wipe_bullets(self.px, self.py, radius)
        for e in self.enemies:
            if e.dead or id(e) in self.bomb_hit:
                continue
            if math.hypot(e.x - self.px, e.y - self.py) < radius + e.r * 0.5:
                self.bomb_hit.add(id(e))
                self._hit_enemy(e, 14 if isinstance(e, Boss) else 10, e.x, e.y)
        if k >= 1.0:
            self.bomb_t = 0.0

    def _update_pickups(self, dt):
        keep = []
        for p in self.pickups:
            p[3] += dt
            p[1] += 70 * dt
            p[0] += math.sin(p[3] * 2.4) * 28 * dt
            if math.hypot(p[0] - self.px, p[1] - self.py) < 30 and self.hearts > 0:
                self._collect(p[2], p[0], p[1])
                continue
            if p[1] < FH + 30:
                keep.append(p)
        self.pickups = keep

    def _enemy_contacts(self):
        if self.invuln > 0 or self.hearts <= 0:
            return
        for e in self.enemies:
            if e.dead or (isinstance(e, Boss) and (e.dying > 0 or not e.entered)):
                continue
            if e.ground:
                continue
            reach = e.r + PLAYER_R + (20 if e.kind == "boss" else 4)
            dx, dy = self.px - e.x, self.py - e.y
            if e.kind == "boss":
                dx *= 0.55
            if dx * dx + dy * dy < reach * reach:
                self._hurt()
                if not isinstance(e, Boss) and not e.big:
                    self._kill(e)
                return

    def _boss_dying(self, e: Boss, dt):
        if random.random() < dt * 14:
            self._explode(e.x + random.uniform(-90, 90), e.y + random.uniform(-45, 55), random.uniform(0.4, 0.9))
            self.audio.play("explode", 0.45, pitch=random.choice((0.85, 1.0)), cooldown=0.09)
            self.shake.add(0.1)

    def _boss_finish(self, e: Boss):
        e.dead = True
        self._explode(e.x, e.y, 2.4, theme.AMBER)
        self._explode(e.x, e.y, 1.8, theme.RED)
        self.shake.add(0.9)
        self.flash.trigger(theme.WHITE, 0.7, 3.0)
        self.audio.play("boom", 1.0)
        self.audio.play("win", 0.5)
        for dx in (-50, 0, 50):
            self._drop(e.x + dx, e.y)
        self.queue = []

    # ------------------------------------------------------------------ drawing
    def _static_bg(self):
        if self._bg is None:
            bg = pygame.Surface((WIDTH, FH))
            bg.fill(theme.BG)
            self.backdrop.draw(bg, motion=False)
            draw.shadow(bg, FIELD, 6, 30, (0, 0), 160)
            pygame.draw.rect(bg, theme.BORDER, (FX0 - 3, 0, 3, FH))
            pygame.draw.rect(bg, theme.BORDER, (FX0 + FW, 0, 3, FH))
            self._bg = bg
        return self._bg

    def _draw_ground(self, f):
        tile = art.ocean_tile()
        y = int(self.scroll)
        f.blit(tile, (0, y - FH))
        f.blit(tile, (0, y))

    def _draw_enemy(self, f, e: Enemy):
        name = e.kind
        if e.kind == "turret":
            base = art.enemy_sprite("turret_base")
            f.blit(base, base.get_rect(center=(round(e.x), round(e.y))))
            gun = art.enemy_sprite("turret_gun")
            q = int(round(math.degrees(math.pi / 2 - e.angle) / 10.0)) * 10
            rot = art.spr(("tgun", q), lambda: pygame.transform.rotozoom(gun, q, 1.0))
            cx = e.x + math.cos(e.angle) * 15
            cy = e.y + math.sin(e.angle) * 15
            f.blit(rot, rot.get_rect(center=(round(cx), round(cy))))
            cap = art.enemy_sprite("turret_cap")
            f.blit(cap, cap.get_rect(center=(round(e.x), round(e.y))))
            if e.flash > 0:
                draw.glow(f, (e.x, e.y), 36, theme.WHITE, 0.7)
            return
        variant = e.variant if isinstance(e, Boss) else 0
        sprite = art.enemy_sprite(name, variant)
        if e.flash > 0:
            sprite = art.flash_of(f"{name}{variant}", sprite)
        if isinstance(e, Boss) and e.invuln > 0 and int(self.time * 16) % 2 == 0:
            sprite = art.flash_of(f"{name}{variant}", art.enemy_sprite(name, variant))
        f.blit(sprite, sprite.get_rect(center=(round(e.x), round(e.y))))
        if isinstance(e, Diver) and e.warning:
            draw.glow(f, (e.x, e.y), 44, theme.RED, 0.8)
        if isinstance(e, Boss):
            glow(f, (e.x, e.y + 4), 70, theme.RED if variant == 0 else theme.VIOLET,
                 0.35 + 0.15 * math.sin(self.time * 6))
        if e.kind == "gunship":
            glow(f, (e.x, e.y + 2), 46, theme.PINK, 0.3 + 0.1 * math.sin(self.time * 5))
            self._mini_bar(f, e.x, e.y - e.r - 12, 56, e.hp / e.max_hp)
        if e.kind in ("weaver", "diver", "fighter"):
            draw.glow(f, (e.x, e.y - 14), 18, theme.AMBER, 0.35)

    @staticmethod
    def _mini_bar(f, x, y, w, k):
        pygame.draw.rect(f, (20, 24, 44), (x - w / 2 - 1, y - 3, w + 2, 6), border_radius=3)
        if k > 0:
            pygame.draw.rect(f, theme.RED, (x - w / 2, y - 2, max(2, w * k), 4), border_radius=2)

    def _draw_player(self, f):
        if self.hearts <= 0:
            return
        if self.invuln > 0 and int(self.time * 14) % 2 == 0 and self.invuln < 2.5 and not self.bomb_t:
            return
        bank = int(round(self.bank))
        jet = art.player_sprite(int(clamp(bank, -2, 2)))
        x, y = round(self.px), round(self.py)
        flick = 0.8 + 0.2 * math.sin(self.time * 60)
        ln = 20 * flick + 4
        for ex in (-4, 4):
            glow(f, (x + ex, y + 40), 22, theme.ORANGE, 0.7 * flick)
            pygame.draw.polygon(f, theme.AMBER, [(x + ex - 3, y + 34), (x + ex + 3, y + 34), (x + ex, y + 34 + ln)])
            pygame.draw.polygon(f, theme.WHITE, [(x + ex - 1.5, y + 34), (x + ex + 1.5, y + 34), (x + ex, y + 34 + ln * 0.5)])
        f.blit(jet, jet.get_rect(center=(x, y)))
        draw.circle(f, (255, 255, 255), (x, y + 2), 2.5)         # visible hitbox core
        if self.shield:
            a = 0.6 + 0.3 * math.sin(self.time * 8)
            glow(f, (x, y), 52, theme.CYAN, 0.5 * a)
            draw.circle(f, (*theme.CYAN, int(190 * a)), (x, y), 40, 2)

    def draw(self, surf):
        f = self.fsurf
        self._draw_ground(f)
        for c in self.clouds:
            sh = art.cloud_sprite(int(c[2]), True)
            f.blit(sh, (c[0] + 30, c[1] + 46))
        for e in self.enemies:
            if e.ground:
                self._draw_enemy(f, e)
        for c in self.clouds:
            cl = art.cloud_sprite(int(c[2]), False)
            f.blit(cl, (c[0], c[1]))
        for p in self.pickups:
            spr = art.pickup_sprite(p[2])
            pulse = 0.5 + 0.5 * math.sin(p[3] * 6)
            glow(f, (p[0], p[1]), 40, art.PICKUPS[p[2]][0], 0.35 + 0.25 * pulse)
            f.blit(spr, spr.get_rect(center=(round(p[0]), round(p[1]))))
        for e in self.enemies:
            if not e.ground:
                self._draw_enemy(f, e)
        self._draw_player(f)
        blits = []
        for b in self.pbullets:
            if b[2] == 0.0:
                spr = art.bullet_sprite("shot" if b[4] == "norm" else "shot_hot")
            else:
                spr = art.bullet_rotated("shot" if b[4] == "norm" else "shot_hot", -math.atan2(b[2], -b[3]))
            blits.append((spr, (b[0] - spr.get_width() / 2, b[1] - spr.get_height() / 2)))
        if blits:
            f.fblits(blits)
        blits = []
        for b in self.ebullets:
            if b[4] == "needle":
                spr = art.bullet_rotated("needle", math.pi / 2 - math.atan2(b[3], b[2]))
            else:
                spr = art.bullet_sprite(b[4])
            blits.append((spr, (b[0] - spr.get_width() / 2, b[1] - spr.get_height() / 2)))
        if blits:
            f.fblits(blits)
        if self.bomb_t > 0:
            k = min(1.0, self.bomb_t / 0.75)
            r = 40 + 820 * out_cubic(k)
            draw.circle(f, (*theme.WHITE, int(200 * (1 - k))), (self.px, self.py), r, max(2, int(10 * (1 - k))))
            draw.circle(f, (*theme.PINK, int(150 * (1 - k))), (self.px, self.py), r * 0.86, max(2, int(18 * (1 - k))))
        self.particles.draw(f)
        self.floaters.draw(f)
        # compose the screen: cached backdrop, side panels, then the shaken field
        ox, oy = self.shake.offset
        surf.blit(self._static_bg(), (0, 0))
        self.draw_side_panels(surf, FIELD, [("Wave", max(1, self.wave)), ("Streak", f"x{self.mult}"),
                                             ("Bombs", self.bombs)])
        surf.blit(f, (FX0 + ox, oy))
        edges = _edge_shades()
        surf.blit(edges["top"], (FX0, 0))
        surf.blit(edges["bottom"], (FX0, FH - 90))
        surf.blit(edges["left"], (FX0, 0))
        surf.blit(edges["right"], (FX0 + FW - 56, 0))
        self._draw_hud(surf)
        self.flash.draw(surf)
        if not self.started:
            self.draw_prompt(surf, "Press Space or click to start", y=520)

    def _draw_hud(self, surf):
        for i in range(self.max_hearts):
            h = art.heart_surface(28, i < self.hearts)
            surf.blit(h, (FX0 + 14 + i * 32, 14))
        icons.draw_icon(surf, "bomb", (FX0 + 28, 66), 22, theme.PINK if self.bombs else theme.TEXT_FAINT, 2.4)
        draw_vtext(surf, f"x{self.bombs}", (FX0 + 46, 66), 14, theme.TEXT if self.bombs else theme.TEXT_FAINT,
                   anchor="midleft")
        # active buffs (top-right of the field)
        y = FH - 44
        buffs = []
        if self.spread_t > 0:
            buffs.append(("SPREAD", theme.LIME, self.spread_t / BUFF_TIME["spread"]))
        if self.rapid_t > 0:
            buffs.append(("RAPID", theme.AMBER, self.rapid_t / BUFF_TIME["rapid"]))
        if self.shield:
            buffs.append(("SHIELD", theme.CYAN, 1.0))
        for label, col, k in buffs:
            w = 104
            rect = pygame.Rect(FX0 + FW - w - 14, y, w, 26)
            draw.round_rect(surf, rect, (*theme.SURFACE, 215), 13, 1, (*col, 200))
            draw_vtext(surf, label, (rect.x + 12, rect.centery), 11, col, anchor="midleft")
            pygame.draw.rect(surf, theme.SURFACE_3, (rect.x + 12, rect.bottom - 6, w - 24, 3), border_radius=2)
            pygame.draw.rect(surf, col, (rect.x + 12, rect.bottom - 6, max(2, int((w - 24) * k)), 3), border_radius=2)
            y -= 32
        # boss health
        if self.boss is not None and self.boss.entered:
            b = self.boss
            w = 270
            rect = pygame.Rect(0, 0, w, 12)
            rect.midtop = (FX0 + FW // 2 + 20, 22)
            draw.round_rect(surf, rect.inflate(6, 6), (*theme.SURFACE, 230), 10, 1, (*theme.BORDER, 220))
            k = clamp(b.hp / b.max_hp)
            col = theme.mix(theme.RED, theme.AMBER, 1 - k) if b.phase < 2 else theme.RED
            if k > 0:
                draw.round_rect(surf, (rect.x, rect.y, max(6, int(w * k)), rect.h), col, 6)
            for m in (0.66, 0.33):
                pygame.draw.line(surf, theme.BG, (rect.x + w * m, rect.y), (rect.x + w * m, rect.bottom), 2)
            draw_vtext(surf, b.name, (rect.centerx, rect.bottom + 16), 11, theme.TEXT_DIM, anchor="center")
        # wave banner
        if self.banner_t > 0:
            a = clamp(min(self.banner_t, 0.35) / 0.35)
            title, sub = self.banner_text
            col = theme.RED if title == "WARNING" else theme.TEXT
            if title == "WARNING" and int(self.time * 6) % 2 == 0:
                col = theme.AMBER
            draw_vtext(surf, title, (FX0 + FW // 2, 250), 40, col, anchor="center", weight=1.1,
                       glow=theme.RED if title == "WARNING" else self.info.color, glow_strength=0.7, alpha=int(255 * a))
            if sub:
                draw_vtext(surf, sub, (FX0 + FW // 2, 300), 14, theme.TEXT_DIM, anchor="center", alpha=int(255 * a))
        # bomb button (touch / mouse)
        self._draw_bomb_button(surf)
        # onboarding hint
        if self.started and self.wave <= 1 and self.tutorial_t < 12 and not (self.moved and self.fired and
                                                                         self.tutorial_t > 5):
            pointer = self.input.last_device in ("mouse", "touch")
            text = "DRAG TO MOVE · HOLD TO FIRE" if pointer else "ARROWS MOVE · HOLD SPACE TO FIRE"
            w = measure(text, 12, 1.0) + 32
            rect = pygame.Rect(0, 0, w, 32)
            rect.midbottom = (FX0 + FW // 2, FH - 18)
            draw.round_rect(surf, rect, (*theme.SURFACE, 220), 16, 1, (*theme.BORDER, 220))
            draw_vtext(surf, text, rect.center, 12, theme.TEXT, anchor="center")

    def _draw_bomb_button(self, surf):
        cx, cy = BOMB_C
        ready = self.bombs > 0
        hover = math.hypot(self.input.mouse_pos[0] - cx, self.input.mouse_pos[1] - cy) <= BOMB_R + 6
        draw.circle(surf, (*theme.SURFACE, 220), (cx, cy), BOMB_R)
        col = theme.PINK if ready else theme.TEXT_FAINT
        draw.circle(surf, col if (hover or ready) else theme.BORDER, (cx, cy), BOMB_R, 2)
        icons.draw_icon(surf, "bomb", (cx, cy - 2), 26, col, 2.6)
        draw_vtext(surf, "X", (cx, cy + BOMB_R + 12), 10, theme.TEXT_FAINT, anchor="center")


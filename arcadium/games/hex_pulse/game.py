"""Hex Pulse gameplay: fly a triangle around a hexagon and slip through shrinking walls."""

from __future__ import annotations

import math
import random

import pygame

from ...config import CENTER, HEIGHT, WIDTH
from ...core.tween import clamp, damp, lerp
from ...gfx import draw, icons, theme
from ...ui import hud
from ..base import GameScene
from .render import (C30, HEX_A, ORBIT, SECTOR, corner_vectors, draw_hexagon, draw_player, draw_walls,
                     mix)

SPAWN_R = 820.0           # walls are generated up to this distance from the centre
BEAT = 60.0 / 140.0       # seconds per pulse: the theme's own tempo (tools/audio/themes.py)
LEVEL_TIME = 10.0         # seconds per level
HIT_MARGIN = 0.075        # half width of the triangle in radians
PALETTE = [theme.PINK, theme.CYAN, theme.AMBER, theme.VIOLET, theme.GREEN, theme.ORANGE]
WORDS = ["Good", "Nice", "Great", "Awesome", "Fantastic", "Insane", "Legendary", "Unreal"]

# per mode: wall speed, steering speed (rad/s), world spin (rad/s), starting difficulty
MODES = {
    "Normal": dict(speed=290.0, omega=5.6, spin=0.30, diff=0.0),
    "Hard": dict(speed=335.0, omega=6.1, spin=0.42, diff=0.28),
    "Hyper": dict(speed=385.0, omega=6.6, spin=0.55, diff=0.5),
}


class Row:
    """One hexagonal wall: inner distance ``a``, thickness ``th`` and solid sector bits."""

    __slots__ = ("a", "th", "mask", "rated", "cleared")

    def __init__(self, a: float, th: float, mask: int):
        self.a = a
        self.th = th
        self.mask = mask
        self.rated = False     # close-call check done
        self.cleared = False


def _circ(a: int, b: int) -> int:
    d = abs(a - b) % 6
    return min(d, 6 - d)


def _ang_dist(a: float, b: float) -> float:
    return abs((a - b + math.pi) % math.tau - math.pi)


class HexPulse(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        cfg = MODES.get(mode or "Normal", MODES["Normal"])
        self.cfg = cfg
        self.omega = cfg["omega"]
        # The walls and the shaft's turns each have a chance of their own, so that nothing drawn or heard, and no
        # difference in timing, can change what comes next: a daily challenge is the same for everybody.
        self.dice = random.Random(random.random())
        self.turns = random.Random(self.dice.random())
        self.started = False
        self.dead = False
        self.hit_row = None               # the wall that ended the run
        self.t = 0.0                      # survival time == score
        self.level = 1
        self.rot = self.turns.uniform(0, math.tau)
        self.rot_vel = cfg["spin"]
        self.rot_target = cfg["spin"]
        self.flip_in = self.turns.uniform(7, 11)
        self.pa = 0.5 * SECTOR            # player angle in world space
        self.pv = 0.0
        self.beat_t = 0.0
        self.pulse = 0.0
        self.rings: list[float] = []      # expanding beat echoes (0..1)
        self.rows: list[Row] = []
        self.frontier = 700.0             # outer edge of the last generated row
        self.last_open = {self.dice.randrange(6)}
        self.queue: list[tuple[set, float]] = []   # rows waiting from the current pattern
        self.walls = 0
        self.close_calls = 0
        self.stage = 0
        self.accent = PALETTE[0]
        self.accent_vis = PALETTE[0]
        self.press_l = 0.0
        self.press_r = 0.0
        self.intro = 0.0
        self.level_banner = 0.0
        # stand-ins for the recordings (tools/audio/more_effects.py)
        self.audio.define("hex_start", wave="triangle", freq=300, freq_end=900, duration=0.22, volume=0.3)
        self.audio.define("hx_pass", wave="sine", freq=130, freq_end=44, duration=0.3, volume=0.3)
        self.audio.define("hx_near", wave="noise", freq=1400, freq_end=5200, duration=0.2, attack=0.04, volume=0.25, lowpass=0.4)
        self.audio.define("hx_level", wave="triangle", freq=349, duration=0.6, volume=0.3, arp=((0.08, 1.5), (0.16, 2.0), (0.24, 2.4)))
        self.audio.define("hx_end", wave="noise", freq=700, freq_end=60, duration=0.9, volume=0.5, lowpass=0.3)
        self.app.audio.warm("hex_start", "hx_pass", "hx_near", "hx_level", "hx_end")
        self.view = None                                    # the engine window's 3D shaft (view3d)
        self.view_size = (WIDTH, HEIGHT)                    # pointer coordinates: the classic frame or UI pixels
        host = getattr(app, "engine", None)
        if host is not None:
            from .view3d import HexView

            self.native = True
            self.toast_corner = True                        # trophy notices stay clear of the shaft
            self.view_size = host.gfx.ui_size
            self.particles.limit = 0                        # sparks and pieces fly in the 3D shaft instead
            self.view = HexView(host, self)

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

    def _fx(self, kind: str, **kw) -> None:
        """Tell the 3D view about a moment worth showing (``start``, ``level``, ``wall``, ``close``, ``end``)."""
        if self.view is not None:
            self.view.fx(kind, **kw)

    # ------------------------------------------------------------------ difficulty
    @property
    def diff(self) -> float:
        """0 (gentle) .. ~1.2 (brutal). Grows with survival time and mode."""
        return clamp(self.t / 85.0 + self.cfg["diff"], 0.0, 1.25)

    @property
    def speed(self) -> float:
        return self.cfg["speed"] * (1.0 + 0.5 * clamp(self.t / 100.0))

    def _need_time(self, prev: set, nxt: set) -> float:
        """Seconds a player needs to get from any gap of ``prev`` to a gap of ``nxt`` (worst case)."""
        worst = max(min(_circ(p, q) for q in nxt) for p in prev)
        travel = worst * SECTOR + 0.16 if worst else 0.1
        slack = lerp(1.75, 1.0, clamp(self.diff))
        return (0.13 + travel / self.omega) * slack

    # ------------------------------------------------------------------ pattern generation
    def _pattern(self) -> list[tuple[set, float]]:
        d = self.diff
        anchor = self.dice.choice(sorted(self.last_open))
        cap = 1 if d < 0.3 else 2 if d < 0.6 else 3
        kinds = ["gap", "gap", "tunnel", "double"]
        if d > 0.1:
            kinds += ["gap2", "spiral"]
        if d > 0.25:
            kinds += ["alt", "zig", "spiral"]
        if d > 0.45:
            kinds += ["flip", "half", "alt"]
        if d > 0.8:
            kinds += ["flip", "spiral", "zig"]
        kind = self.dice.choice(kinds)
        th = lerp(46.0, 34.0, clamp(d))

        def shifted(base: int, c: int) -> int:
            return (base + self.dice.randint(-c, c)) % 6

        out: list[tuple[set, float]] = []
        if kind == "tunnel":
            g = shifted(anchor, min(cap, 2))
            out.append(({g}, lerp(170, 110, clamp(d))))
        elif kind == "gap":
            g = anchor
            for _ in range(self.dice.randint(2, 3)):
                g = shifted(g, cap)
                out.append(({g}, th))
        elif kind == "gap2":
            g = shifted(anchor, cap)
            for _ in range(2):
                out.append(({g, (g + 1) % 6}, th))
                g = shifted(g, 1)
        elif kind == "double":
            g = shifted(anchor, cap)
            for _ in range(3):
                out.append(({g, (g + 3) % 6}, th))
                g = shifted(g, 1)
        elif kind == "spiral":
            step = self.dice.choice((-1, 1))
            g = shifted(anchor, 1)
            for _ in range(self.dice.randint(4, 5 + int(d * 3))):
                out.append(({g}, th))
                g = (g + step) % 6
        elif kind == "alt":
            parity = shifted(anchor, 1) % 2
            for i in range(self.dice.randint(3, 5)):
                out.append(({s for s in range(6) if s % 2 == (parity + i) % 2}, th))
        elif kind == "zig":
            g = shifted(anchor, 1)
            step = self.dice.choice((-1, 1))
            for i in range(self.dice.randint(4, 6)):
                out.append(({g if i % 2 == 0 else (g + step) % 6}, th))
        elif kind == "flip":
            g = shifted(anchor, cap)
            for i in range(self.dice.randint(2, 4)):
                out.append(({g if i % 2 == 0 else (g + 3) % 6}, th))
        else:  # half: three open sectors, then the other three
            g = shifted(anchor, cap)
            for i in range(3):
                out.append(({(g + j + 3 * (i % 2)) % 6 for j in range(3)}, th))
        return out

    def _fill_rows(self) -> None:
        """Generate rows until the frontier reaches the spawn radius."""
        while self.frontier < SPAWN_R:
            new_pattern = not self.queue
            if new_pattern:
                self.queue = self._pattern()
            opens, th = self.queue.pop(0)
            gap = self.speed * self._need_time(self.last_open, opens)
            if new_pattern:
                gap += self.speed * lerp(0.55, 0.12, clamp(self.diff))   # breather between patterns
            a = self.frontier + gap
            mask = 63 & ~sum(1 << s for s in opens)
            self.rows.append(Row(a, th, mask))
            self.frontier = a + th
            self.last_open = opens

    # ------------------------------------------------------------------ helpers
    def _steer(self) -> float:
        """-1 (counter-clockwise), 0 or 1 from keyboard, pad or pointer."""
        inp = self.input
        left = inp.held("left")
        right = inp.held("right")
        if inp.mouse_down(1):
            if inp.mouse_pos[0] < self.view_size[0] / 2:
                left = True
            else:
                right = True
        ax = inp.axis()[0]
        d = (1 if right else 0) - (1 if left else 0)
        if d == 0 and abs(ax) > 0.3:
            d = 1 if ax > 0 else -1
        return float(d)

    def _player_screen(self, ox=0, oy=0):
        a = self.rot + self.pa
        return CENTER[0] + ox + math.cos(a) * ORBIT, CENTER[1] + oy + math.sin(a) * ORBIT

    def _hits(self, row: Row) -> bool:
        """Is the triangle inside a solid part of this row?"""
        for off in (-HIT_MARGIN, 0.0, HIT_MARGIN):
            ang = (self.pa + off) % math.tau
            sector = int(ang / SECTOR) % 6
            if not (row.mask >> sector) & 1:
                continue
            phi = ang - (sector + 0.5) * SECTOR
            dist = ORBIT * math.cos(phi)
            if row.a - 5 < dist < row.a + row.th + 5:
                return True
        return False

    def _close_call(self, row: Row) -> bool:
        best = 9.0
        for s in range(6):
            if (row.mask >> s) & 1:
                best = min(best, _ang_dist(self.pa, s * SECTOR), _ang_dist(self.pa, (s + 1) * SECTOR))
        return best < 0.14

    def _near_side(self, row: Row) -> int:
        """Which way the nearest wall of a row lies from the craft: 1 clockwise, -1 the other way."""
        gaps = [(_ang_dist(self.pa, e * SECTOR), e * SECTOR) for s in range(6) if (row.mask >> s) & 1 for e in (s, s + 1)]
        edge = min(gaps)[1]
        return 1 if (edge - self.pa + math.pi) % math.tau - math.pi > 0 else -1

    def _level_up(self) -> None:
        self.level += 1
        self.stage = (self.level - 1) % len(PALETTE)
        self.accent = PALETTE[self.stage]
        self.rot_target = -self.rot_target if self.turns.random() < 0.7 else self.rot_target
        self.pulse = 1.0
        self.level_banner = 1.6
        word = WORDS[min(self.level - 2, len(WORDS) - 1)]
        self._fx("level", word=word)
        self.floaters.add(CENTER[0], 150, word, theme.WHITE, 30, 1.5, 22)
        self.flash.trigger(self.accent, 0.22)
        self.app.audio.play("hx_level", 0.8)
        self.input.rumble(0.35, 0.2, 160)

    def _die(self) -> None:
        self.dead = True
        self._fx("end")
        px, py = self._player_screen()
        self.hitstop(0.1)
        self.shake.add(0.7)
        self.shockwave(px, py, 1.3)
        self.flash.trigger(theme.RED, 0.3)
        self.particles.burst(px, py, theme.WHITE, 24, 1.2, colors=[theme.WHITE, self.accent, theme.RED])
        self.particles.emit(px, py, 8, theme.WHITE, speed=(80, 300), life=(0.4, 0.9), size=(2, 4), kind="square",
                            spin=(-500, 500), drag=2.0)
        self.app.audio.play("hx_end", 0.95)
        self.input.rumble(0.9, 0.6, 380)
        self.game_over(self.t, stats=[("Walls", self.walls), ("Close calls", self.close_calls),
                                      ("Level", self.level)],
                       title=self.view.hud.title if self.view is not None else None,
                       subtitle=self.view.hud.tip if self.view is not None else "", delay=0.9 if self.view is None else 1.8)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        # the higher the level, the more of the band plays; it thins out when the run is over
        self.app.audio.intensity = 0.0 if self.dead or not self.started else clamp(0.12 + self.level * 0.1)
        if self.dead and self.view is not None and self._results is not None and self.view.hud.end_age > 0.35:
            if self.input.pressed("restart"):               # straight into the next try
                self.restart()
                return
            if self.view.hud.end_age > 0.6 and (self.input.pressed("confirm") or self.input.clicked()):
                self._results_delay = 0.0
        self.intro = min(1.0, self.intro + dt * 2.5)
        # the world breathes even before the first input and after the crash
        self.pulse = damp(self.pulse, 0.0, 6.5, dt)
        self.level_banner = max(0.0, self.level_banner - dt)
        for i in range(len(self.rings) - 1, -1, -1):
            self.rings[i] += dt * 1.6
            if self.rings[i] >= 1.0:
                self.rings.pop(i)
        self.press_l = damp(self.press_l, 0.0, 9, dt)
        self.press_r = damp(self.press_r, 0.0, 9, dt)
        if self.frozen:
            return
        if not self.dead:
            self.beat_t += dt
            heard = self.app.audio.music_time               # keep to the beat that is heard, where there is one
            if heard is not None:
                off = (heard - self.beat_t + BEAT / 2) % BEAT - BEAT / 2
                self.beat_t += off * min(1.0, dt * 4)
            if self.beat_t >= BEAT:
                self.beat_t -= BEAT
                self.pulse = 1.0
                if len(self.rings) < 3:
                    self.rings.append(0.0)
            self.rot_vel = damp(self.rot_vel, self.rot_target, 1.2, dt)
            self.rot += self.rot_vel * dt
            self.accent_vis = tuple(int(lerp(a, b, min(1.0, dt * 4))) for a, b in zip(self.accent_vis, self.accent,
                                                                                    strict=True))
        if self.dead:
            return

        steer = self._steer()
        if not self.started:
            if steer or self.input.any_pressed():
                self.started = True
                self.app.audio.play("hex_start")
                self._fx("start")
                self.pulse = 1.0
            self.pv = damp(self.pv, 0.0, 20, dt)
            if steer:
                self.pa += steer * self.omega * 0.6 * dt
            return

        self.pv = damp(self.pv, steer * self.omega, 30, dt)
        if steer < 0:
            self.press_l = 1.0
        elif steer > 0:
            self.press_r = 1.0

        # sub-step so fast walls can never tunnel through the player
        steps = max(1, math.ceil(dt * 90))
        h = dt / steps
        for _ in range(steps):
            self._advance(h)
            if self.dead:
                return

        px, py = self._player_screen()
        self.particles.emit(px, py, 1, theme.mix(theme.WHITE, self.accent, 0.4), speed=(0, 20), life=(0.2, 0.35),
                            size=(2.5, 3.5), drag=0.0)

    def _advance(self, dt: float) -> None:
        self.t += dt
        self.score = self.t
        self._time_trophies()
        if int(self.t / LEVEL_TIME) + 1 > self.level:
            self._level_up()
        self.flip_in -= dt
        if self.flip_in <= 0:
            self.flip_in = self.turns.uniform(6, 11)
            self.rot_target = -self.rot_target
        self.pa = (self.pa + self.pv * dt) % math.tau
        v = self.speed * dt
        self.frontier -= v
        keep = []
        for row in self.rows:
            row.a -= v
            if row.a + row.th < HEX_A + 3:
                continue
            if not row.cleared and row.a + row.th < ORBIT * C30 - 9:
                row.cleared = True
                self.walls += 1
                self._fx("wall")
                self.app.audio.play("hx_pass", 0.8, cooldown=0.05)
            if row.a < ORBIT + 8 and row.a + row.th > ORBIT * C30 - 9:
                if self._hits(row):
                    self.hit_row = row
                    self._die()
                    return
                if not row.rated:
                    row.rated = True
                    if row.mask and self._close_call(row):
                        self._on_close_call(row)
            keep.append(row)
        self.rows = keep
        self._fill_rows()

    def _time_trophies(self) -> None:
        if self.t >= 15:
            self.unlock("first_beats")
        if self.cfg is MODES["Normal"] and self.t >= 60:
            self.unlock("full_minute")
        if self.cfg is MODES["Hyper"] and self.t >= 30:
            self.unlock("hyper_30")

    def _on_close_call(self, row: Row) -> None:
        self.close_calls += 1
        self._fx("close", row=row, side=self._near_side(row))
        if self.close_calls >= 8:
            self.unlock("hairline")
        px, py = self._player_screen()
        self.particles.sparks(px, py, theme.AMBER, 8, direction=0, spread=180)
        self.floaters.add(px, py - 26, "Close", theme.AMBER, 14, 0.7, 30)
        self.app.audio.play("hx_near", 0.7, pan=0.35 * math.cos(self.rot + self.pa), cooldown=0.08)
        self.input.rumble(0.0, 0.45, 70)

    # ------------------------------------------------------------------ drawing
    def draw_gpu(self, gfx) -> None:
        """The engine window: the 3D shaft and its interface (``view3d``)."""
        self.view_size = gfx.ui_size
        self.view.draw(gfx)

    def draw(self, surf):
        ox, oy = self.shake.offset
        cx, cy = CENTER[0] + ox, CENTER[1] + oy
        accent = self.accent_vis
        corners = corner_vectors(self.rot)
        pulse = self.pulse
        surf.fill(mix(theme.BG, accent, 0.045))
        far = 1000
        light = mix(theme.BG, accent, 0.12 + 0.05 * pulse)
        for i in range(0, 6, 2):
            u0, u1 = corners[i], corners[i + 1]
            pygame.draw.polygon(surf, light, [(cx, cy), (cx + u0[0] * far, cy + u0[1] * far),
                                              (cx + u1[0] * far, cy + u1[1] * far)])
        draw.glow(surf, (cx, cy), 240, self.accent, 0.10 + 0.06 * pulse)

        # beat echoes: hexagon outlines that grow and fade into the background
        for r in self.rings:
            col = mix(theme.BG, accent, 0.5 * (1 - r))
            draw_hexagon(surf, cx, cy, HEX_A * (1.15 + r * 5.5), self.rot, None, col, 2)

        edge = mix(accent, theme.WHITE, 0.55)
        draw_walls(surf, cx, cy, 1.0, corners, [(r.a, r.th, r.mask) for r in self.rows],
                   mix(accent, theme.BG, 0.2), edge)

        # central hexagon
        s = 1.0 + 0.17 * pulse
        draw_hexagon(surf, cx, cy, HEX_A * s, self.rot, theme.SURFACE, None)
        draw_hexagon(surf, cx, cy, HEX_A * s, self.rot, None, mix(accent, theme.WHITE, 0.3 + 0.4 * pulse), 4)
        draw_hexagon(surf, cx, cy, HEX_A * 0.5 * s, self.rot + math.pi / 6, mix(theme.BG, accent, 0.5), None)

        if not self.dead:
            tri = mix(theme.WHITE, theme.CYAN, 0.12)
            px, py = draw_player(surf, cx, cy, 1.0, self.rot, self.pa, tri, 1.0 + 0.1 * pulse)
            draw.glow(surf, (px, py), 24, theme.CYAN, 0.45)
        self.draw_fx(surf, (0, 0))
        self._draw_hud(surf)

    def _draw_hud(self, surf):
        # time survived, level and best sit on the standard HUD tiles
        hud.stat(surf, pygame.Rect(WIDTH // 2 - 72, 22, 144, 64), "Time", self.info.fmt(self.t), size=26)
        lvl = hud.stat(surf, pygame.Rect(32, 22, 120, 68), "Level", self.level, size=24)
        frac = (self.t % LEVEL_TIME) / LEVEL_TIME if self.started else 0.0
        hud.bar(surf, (lvl.x + 14, lvl.bottom - 11, lvl.w - 28, 4), frac, color=self.accent)
        best = self.best
        if best is not None:
            hud.stat(surf, pygame.Rect(WIDTH - 32 - 144, 22, 144, 64), "Best", self.info.fmt(best), size=22)
        if self.close_calls:
            hud.stat(surf, pygame.Rect(WIDTH - 32 - 144, 94, 144, 64), "Close calls", self.close_calls, size=22)
        # steering hints at the screen edges double as touch targets
        for side, press in ((-1, self.press_l), (1, self.press_r)):
            x = 64 if side < 0 else WIDTH - 64
            a = int(60 + 150 * press + (40 * (0.5 + 0.5 * math.sin(self.time * 4)) if not self.started else 0))
            icons.draw_icon(surf, "chevron_left" if side < 0 else "chevron_right", (x, CENTER[1]), 46,
                            mix(theme.TEXT_FAINT, theme.WHITE, press), alpha=min(255, a))
        if not self.started:
            self.draw_prompt(surf, "Press left / right or hold a side to start", HEIGHT - 70)

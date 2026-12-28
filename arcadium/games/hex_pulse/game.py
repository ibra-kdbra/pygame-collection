"""Hex Pulse gameplay: fly round a hexagon, be in the gap when each wall lands, and fall from place to place.

What comes and when is laid by ``track``; every wall lands on the beat."""

from __future__ import annotations

import math
import random

import pygame

from ...config import CENTER, HEIGHT, WIDTH
from ...core.tween import clamp, damp, lerp
from ...gfx import draw, icons, theme
from ...gfx.text import draw_vtext
from ...ui import hud
from ..base import GameScene
from . import sound
from .render import C30, HEX_A, ORBIT, SECTOR, corner_vectors, draw_hexagon, draw_player, draw_walls, mix
from .track import LENGTH, MODES, NAMES, PLACES, TOUCH, Row, Track

SPAWN_R = 820.0           # the flat window shows walls up to this distance from the centre
HIT_MARGIN = 0.075        # half width of the triangle in radians
CHILL = 0.7               # seconds the craft steers slowly after breaking thin ice
BACK = (0.45, 1.5)        # seconds after a pause: time stands still until the first, and runs as ever from the second on
SLOW = 0.55               # and how well it still steers
# each place's own light
PALETTE = [(255, 72, 146), (255, 196, 104), (128, 220, 255), (255, 122, 44), (255, 222, 160)]

# what each moment does to a gamepad: (heavy motor, light motor, ms), and how much it matters: a small one never cuts a big one short
RUMBLE = {"wall": (0.16, 0.0, 45, 0), "close": (0.0, 0.45, 70, 1), "break": (0.5, 0.3, 120, 2), "fall": (0.12, 0.2, 420, 2), "land": (0.7, 0.3, 200, 3),
          "end": (0.9, 0.6, 380, 4)}


def _ang_dist(a: float, b: float) -> float:
    return abs((a - b + math.pi) % math.tau - math.pi)


class HexPulse(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        cfg = MODES.get(mode or "Normal", MODES["Normal"])
        self.cfg = cfg
        self.omega = cfg["omega"]
        # The walls and the floor's turns each have a chance of their own, so that nothing drawn or heard, and no
        # difference in timing, can change what comes next: a daily challenge is the same for everybody.
        self.dice = random.Random(random.random())
        self.turns = random.Random(self.dice.random())
        self.reached = 0 if self.daily else max(0, min(len(PLACES) - 1, int(self.data.get("reached", 0))))
        # the place a run begins in: any that has been reached, and to begin with the one of the last run
        self.first = 0 if self.daily else max(0, min(self.reached, int(self.data.get("first", 0))))
        self.seed = self.dice.random()
        self.track = Track(random.Random(self.seed), mode or "Normal", self.first)
        self.started = False
        self.dead = False
        self.hit_row = None               # the wall that ended the run
        self.t = 0.0                      # survival time == score
        self.now = 0.0                    # and the same in steps of the beat
        self.rot = self.turns.uniform(0, math.tau)
        self.rot_vel = self.rot_target = 0.0
        self.pa = 0.5 * SECTOR            # player angle in world space
        self.pv = 0.0
        self.chill = 0.0
        self.back = BACK[1]               # seconds since the last pause
        self.idle = 0.0                   # steps gone by before the first key
        self.pulse = 0.0
        self.rings: list[float] = []      # expanding beat echoes (0..1)
        self.rows: list[Row] = []
        self.walls = 0
        self.close_calls = 0
        self.close_run = 0                # and how many of them one after another
        self.best_run = 0
        self.visits = [(self.first, 0.0)] # the way this run went, for its end: each place, and when it was reached
        self.marks: list[tuple[float, str]] = []     # and when there was a ``close`` call or ice did ``break``
        self.pressing = False             # the pointer went down on something of the interface: it does not steer
        self.touch_at = None              # the step the craft comes down on the next floor
        self.ear = random.Random(5)       # chances of what is only heard and seen
        self.far_at = 24.0                # when something far off is heard next, in steps
        self._felt = [0, 0.0]             # how much the rumble matters that is still going, and its seconds left
        self.stage = self.first
        self.accent = self.accent_vis = PALETTE[self.stage]
        self.press_l = 0.0
        self.press_r = 0.0
        self.intro = 0.0
        self._spin()
        sound.begin(self.app.audio)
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

    @property
    def toast_low(self) -> float:
        """How far up trophy notices are: in a narrow window there is no room beside the words, or beside the buttons."""
        if self.view is None or not self.view.hud.narrow:
            return 40.0
        return self.view.hud.panel()[3] + 124.0 if self.dead else 190.0

    def exit(self) -> None:
        super().exit()
        sound.end(self.app.audio)
        if self.view is not None:
            self.view.release()

    def resume(self) -> None:
        super().resume()
        if self.started:
            self.back = 0.0

    def _fx(self, kind: str, **kw) -> None:
        """Tell the 3D view about a moment worth showing (``start``, ``level``, ``wall``, ``beat``, ``far``, ``touch``, ``break``, ``close``, ``end``)."""
        if self.view is not None:
            self.view.fx(kind, **kw)

    def feel(self, kind: str) -> None:
        low, high, ms, weight = RUMBLE[kind]
        if self._felt[1] > 0.0 and weight < self._felt[0]:
            return
        self._felt = [weight, ms / 1000.0]
        self.input.rumble(low, high, ms)

    # ------------------------------------------------------------------ the track
    @property
    def level(self) -> int:
        return self.track.level

    def choose(self, way: int) -> None:
        """Before the first key: begin in another of the places reached so far."""
        self.begin_in((self.first + way) % (self.reached + 1))

    def begin_in(self, place: int) -> None:
        if self.started or place == self.first or not 0 <= place <= self.reached:
            return
        self.first = place
        self.visits = [(place, 0.0)]
        self.track = Track(random.Random(self.seed), self.mode or "Normal", self.first)
        self.stage, self.accent = self.first, PALETTE[self.first]
        self._spin()
        self._fx("place")

    def _spin(self) -> None:
        """How the floor turns in this place. The clockwork's only moves on the beat."""
        speed = {0: 0.24, 1: 0.0, 2: 0.32, 3: 0.40, 4: 0.36}[self.track.place] * (1 + 0.5 * self.cfg["diff"])
        self.rot_target = speed * self.turns.choice((-1, 1))
        self.tick_way = self.turns.choice((-1, 1))

    def _fill_rows(self) -> None:
        self.rows += self.track.fill(self.now, (SPAWN_R - ORBIT) / self.track.pace)
        for row in self.rows:
            row.move(self.now, self.track.pace)

    # ------------------------------------------------------------------ helpers
    def _pointer(self):
        """What of the interface was just clicked or tapped, if anything: such a press neither steers nor starts."""
        inp = self.input
        if not inp.mouse_down(1):
            self.pressing = False
        on = self.view.hud.at(inp.mouse_pos) if self.view is not None and inp.clicked(1) else None
        if on is not None:
            self.pressing = True
            if on == "pause":
                self.app.auto_pause()
            elif isinstance(on, int):
                self.begin_in(on)
        return on

    def _steer(self) -> float:
        """-1 (counter-clockwise), 0 or 1 from keyboard, pad or pointer."""
        inp = self.input
        left = inp.held("left")
        right = inp.held("right")
        if inp.mouse_down(1) and not self.pressing:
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
        """Is the triangle inside a solid part of this row? Thin ice it flies into breaks instead."""
        for off in (-HIT_MARGIN, 0.0, HIT_MARGIN):
            ang = (self.pa + off) % math.tau
            sector = int(ang / SECTOR) % 6
            if not (row.mask >> sector) & 1:
                continue
            phi = ang - (sector + 0.5) * SECTOR
            dist = ORBIT * math.cos(phi)
            if row.a - 5 < dist < row.a + row.th + 5:
                if not (row.thin >> sector) & 1:
                    return True
                if off == 0.0:
                    self._break(row, sector)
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

    def _break(self, row: Row, sector: int) -> None:
        row.mask &= ~(1 << sector)
        row.thin &= ~(1 << sector)
        row.broken |= 1 << sector
        self.chill = CHILL
        self.marks.append((self.t, "break"))
        self._fx("break", row=row, sector=sector)
        self.app.audio.play("hx_break", 0.9, pan=0.35 * math.cos(self.rot + self.pa))
        self.feel("break")

    def _level_up(self) -> None:
        self.track.next_place()
        self.stage = self.track.place
        self.accent = PALETTE[self.stage]
        self.visits.append((self.stage, self.t))
        self._spin()
        self.pulse = 1.0
        if self.stage > self.data.get("reached", 0) and self.daily is None:
            self.data["reached"] = self.stage
            self.save()
        if self.stage == len(PLACES) - 1:
            self.unlock("all_the_way")
        self._fx("level")
        self.floaters.add(CENTER[0], 150, NAMES[self.stage], theme.WHITE, 30, 1.5, 22)
        self.flash.trigger(self.accent, 0.22)
        self.touch_at = self.track.start + TOUCH

    def _touch(self) -> None:
        self.touch_at = None
        self.pulse = 1.0
        self._fx("touch")
        self.app.audio.play("hx_land", 0.9)
        self.feel("land")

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
        self.feel("end")
        self.game_over(self.t, stats=[("Walls", self.walls), ("Close calls", self.close_calls),
                                      ("Places", self.level)],
                       title=self.view.hud.title if self.view is not None else None,
                       subtitle=self.view.hud.tip if self.view is not None else "", delay=0.9 if self.view is None else 6.0)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self._felt[1] -= dt
        sound.place(self)
        on = self._pointer()
        if self.dead and self.view is not None and self._results is not None and self.view.hud.end_age > 0.35:
            if self.input.pressed("restart") or on == "again":      # straight into the next try
                self.restart()
                return
            if on == "results" or (self.view.hud.end_age > 0.6 and (self.input.pressed("confirm") or self.input.pressed("pause"))):
                self._results_delay = 0.0
        self.intro = min(1.0, self.intro + dt * 2.5)
        # the world breathes even before the first input and after the crash
        self.pulse = damp(self.pulse, 0.0, 6.5, dt)
        for i in range(len(self.rings) - 1, -1, -1):
            self.rings[i] += dt * 1.6
            if self.rings[i] >= 1.0:
                self.rings.pop(i)
        self.press_l = damp(self.press_l, 0.0, 9, dt)
        self.press_r = damp(self.press_r, 0.0, 9, dt)
        if self.frozen:
            return
        if self.started and self.back < BACK[1]:            # back from a pause: a moment to find the craft and the walls
            self.back += dt
            dt *= clamp((self.back - BACK[0]) / (BACK[1] - BACK[0])) ** 2
        if not self.dead:
            if not self.started:                            # the place already keeps time
                was, self.idle = self.idle, self.idle + dt / self.track.step
                if int(was / 4) != int(self.idle / 4):
                    self._beat()
            self.rot_vel = damp(self.rot_vel, self.rot_target, 1.6, dt)
            self.rot += self.rot_vel * dt
            if self.track.place == 1:                       # a sixtieth of a turn on every beat, like a hand
                at = self.now if self.started else self.idle
                self.rot += self.tick_way * math.tau / 60 * (self._hand(at) - self._hand(at - dt / self.track.step))
            self.accent_vis = tuple(int(lerp(a, b, min(1.0, dt * 4))) for a, b in zip(self.accent_vis, self.accent,
                                                                                    strict=True))
        if self.dead:
            return

        steer = self._steer()
        if not self.started:
            way = int(self.input.pressed("down")) - int(self.input.pressed("up"))      # as the pictures are listed
            if way and self.reached:
                self.choose(way)
            elif not self.pressing and (steer or self.input.any_pressed()):
                self.started = True
                if self.daily is None:
                    self.data["first"] = self.first
                self.app.audio.play("hx_start")
                self._fx("start")
                self.pulse = 1.0
            self.pv = damp(self.pv, 0.0, 20, dt)
            if steer:
                self.pa += steer * self.omega * 0.6 * dt
            return

        self._fly(dt, steer)
        if self.dead:
            return
        px, py = self._player_screen()
        self.particles.emit(px, py, 1, theme.mix(theme.WHITE, self.accent, 0.4), speed=(0, 20), life=(0.2, 0.35),
                            size=(2.5, 3.5), drag=0.0)

    def _fly(self, dt: float, steer: float) -> None:
        self.chill = max(0.0, self.chill - dt)
        self.pv = damp(self.pv, steer * self.omega * (SLOW if self.chill > 0 else 1.0), 30, dt)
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

    @staticmethod
    def _hand(step: float) -> float:
        """Beats gone by, as a hand shows them: it jumps on the beat and stands still until the next."""
        n = math.floor(step / 4)
        return n + clamp((step / 4 - n) * 5) ** 0.5

    def _beat(self) -> None:
        self.pulse = 1.0
        if len(self.rings) < 3:
            self.rings.append(0.0)
        self._fx("beat")

    def _advance(self, dt: float) -> None:
        tr = self.track
        self.t += dt
        self.score = self.t
        self._time_trophies()
        was, self.now = self.now, self.now + dt / tr.step
        self.pa = (self.pa + self.pv * dt) % math.tau
        keep = []
        for row in self.rows:
            row.move(self.now, tr.pace)
            if row.a + row.th < HEX_A + 3:
                continue
            if row.a < ORBIT + 8 and row.a + row.th > ORBIT * C30 - 9:
                if self._hits(row):
                    self.hit_row = row
                    self._die()
                    return
                if not row.rated:
                    row.rated = True
                    if row.mask and self._close_call(row):
                        self._on_close_call(row)
                    elif row.mask:
                        self.close_run = 0
            if not row.landed and self.now >= row.T:
                row.landed = True
                self._fx("wall", row=row)
                sound.wall(self, row)
                self.feel("wall")
            if not row.cleared and row.a + row.th < ORBIT * C30 - 9:
                row.cleared = True
                self.walls += 1
            keep.append(row)
        self.rows = keep
        for s in range(math.floor(was) + 1, math.floor(self.now) + 1):
            if s % 4 == 0:
                self._beat()
            sound.step(self, s)
            if s == self.touch_at:
                self._touch()
        if self.now >= tr.end:
            self._level_up()
        self._fill_rows()

    @property
    def fall(self) -> float:
        """How many steps are left until the craft falls out of this place."""
        return self.track.end - self.now

    def _time_trophies(self) -> None:
        if self.t >= 15:
            self.unlock("first_beats")
        if self.cfg is MODES["Normal"] and self.t >= 60:
            self.unlock("full_minute")
        if self.cfg is MODES["Hyper"] and self.t >= 30:
            self.unlock("hyper_30")

    def _on_close_call(self, row: Row) -> None:
        self.close_calls += 1
        self.close_run += 1
        self.best_run = max(self.best_run, self.close_run)
        self.marks.append((self.t, "close"))
        self._fx("close", row=row, side=self._near_side(row))
        if self.close_calls >= 8:
            self.unlock("hairline")
        px, py = self._player_screen()
        self.particles.sparks(px, py, theme.AMBER, 8, direction=0, spread=180)
        self.floaters.add(px, py - 26, "Close", theme.AMBER, 14, 0.7, 30)
        self.app.audio.play("hx_near", 0.7, pitch=1 + 0.07 * min(5, self.close_run - 1), pan=0.35 * math.cos(self.rot + self.pa), cooldown=0.08)
        self.feel("close")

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
        draw_walls(surf, cx, cy, 1.0, corners, [(r.a, r.th, self._shown(r)) for r in self.rows],
                   mix(accent, theme.BG, 0.2), edge)

        thin = [(r.a, r.th, r.thin) for r in self.rows if r.thin]
        if thin:
            draw_walls(surf, cx, cy, 1.0, corners, thin, mix(theme.BG, accent, 0.45), mix(accent, theme.WHITE, 0.2))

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

    def _shown(self, row: Row) -> int:
        """The closed sides where they are just now: a ring of the clockwork has yet to turn."""
        mask = row.mask & ~row.thin
        k = -row.click if row.twist(self.now) and abs(row.twist(self.now)) > SECTOR / 2 else 0
        return sum(1 << (s + k) % 6 for s in range(6) if (mask >> s) & 1)

    def _draw_hud(self, surf):
        # time survived, level and best sit on the standard HUD tiles
        hud.stat(surf, pygame.Rect(WIDTH // 2 - 72, 22, 144, 64), "Time", self.info.fmt(self.t), size=26)
        lvl = hud.stat(surf, pygame.Rect(32, 22, 120, 68), "Place", self.level, size=24)
        frac = 1.0 - self.fall / LENGTH if self.started else 0.0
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
            if self.reached:
                draw_vtext(surf, f"Up / down: begin in {NAMES[self.stage]}", (CENTER[0], HEIGHT - 28), 14, theme.TEXT_DIM, anchor="center")

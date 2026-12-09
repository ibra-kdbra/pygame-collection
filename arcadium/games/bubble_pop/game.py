"""Bubble Pop gameplay: Puzzle (15 boards) and Arcade (endless).

Puzzle progress lives in ``self.data["puzzle"]``: ``{"best": {board: points}, "sel": board}``.
In Puzzle the score is the campaign total (best points of every board); in Arcade it is the run score.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import WIDTH
from ...core.tween import clamp, damp, out_back, out_cubic
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_text, draw_vtext
from ...ui import hud
from ..base import GameScene
from . import art
from .boards import BOARDS
from .logic import BAND, BOMB, COLS, COLOR_MAX, DX, DY, R, RAINBOW, STONE, WIDTH as FW, Grid

FIELD = pygame.Rect((WIDTH - FW) // 2, 52, FW, 626)
LAUNCH = (FW / 2, 560.0)            # launcher centre, relative to the field
DANGER_ROW = 13                     # a bubble resting on this row ends the run
DANGER_Y = BAND + R + (DANGER_ROW - 1) * DY + R     # bottom edge of the last safe row
SHOT_SPEED = 1050.0
MIN_ANGLE = 0.2                     # radians away from horizontal
ACCENT = theme.PINK
NEXT_POS = (LAUNCH[0] - 104, LAUNCH[1] + 20)
PAD_LETTERS = "abcdef"


def board_name(i):
    """Board names are stored in title case; the interface shows sentence case."""
    name = BOARDS[i]["name"]
    return name[:1] + name[1:].lower()


def fmt_time(t):
    t = int(t)
    return f"{t // 60}:{t % 60:02d}"


class BubblePop(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.puzzle = mode != "Arcade"
        self.backdrop = Backdrop(colors=(theme.PINK, theme.VIOLET, theme.CYAN), blob_strength=0.2, seed=11)
        self.pdata = self.data.setdefault("puzzle", {"best": {}, "sel": 0})
        self.short_guide = bool(self.data.get("short_guide", False))
        self.aim = -math.pi / 2
        self.aim_hold = 0.0
        self.aiming = False
        self.app.audio.warm("pop", "bounce", "drop", "swap", "blip", "explode", "win", "lose", "powerup", "tick")
        self.app.audio.define("bp_thud", wave="sine", freq=240, freq_end=110, duration=0.09, volume=0.35)
        self.app.audio.define("bp_snap", wave="triangle", freq=520, freq_end=760, duration=0.06, volume=0.3)
        self.app.audio.define("bp_row", wave="noise", freq=500, freq_end=120, duration=0.25, volume=0.28)
        self.board_idx = min(int(self.pdata.get("sel", 0)), self.unlocked_boards() - 1) if self.puzzle else 0
        self.start_run()

    # ------------------------------------------------------------------ setup
    def unlocked_boards(self) -> int:
        best = self.pdata["best"]
        n = 0
        while n < len(BOARDS) and str(n) in best:
            n += 1
        return min(len(BOARDS), n + 1)

    def start_run(self):
        """(Re)build the board for the current mode; keeps the scene alive between puzzle boards."""
        self.over = False
        self._results = None
        self.grid = Grid()
        self.state = "ready"
        self.shot = None
        self.pops: list = []            # [delay, x, y, v, k]  bubbles about to pop
        self.falling: list = []         # [x, y, vx, vy, v, delay]
        self.jiggling: list = []
        self.shots = 0
        self.shot_bounced = False       # whether the shot now landing hit a wall on the way
        self.since_drop = 0
        self.chain = 0
        self.best_chain = 0
        self.popped_total = 0
        self.level = 1
        self.pts = 0                    # points scored on this board / run
        self.shown_pts = 0.0
        self.drop_off = 0.0
        self.drop_pending = 0.0
        self.recoil = 0.0
        self.reload = 0.0
        self.swap_t = 1.0
        self.warn = 0.0
        self.since_bomb = random.randint(0, 5)
        self.since_rainbow = random.randint(0, 8)
        self.clock = 0.0
        self.end_t = 0.0
        self.msg_t = 0.0
        self.board_bonus = 0
        self.tweens.clear()
        if self.puzzle:
            self._load_board(self.board_idx)
            self.drop_every = BOARDS[self.board_idx]["drop"]
            self.push_period = 0.0
        else:
            self._fill_arcade()
            self.drop_every = 8
            self.push_period = 26.0
        self.push_timer = self.push_period
        self.cur = self._pick()
        self.nxt = self._pick()
        self.score = self._campaign_score() if self.puzzle else 0

    def _load_board(self, i):
        b = BOARDS[i]
        g = self.grid
        for ri, row in enumerate(b["rows"]):
            s = row[1:] if row.startswith(" ") else row
            g.ensure(ri)
            for c, ch in enumerate(s):
                if ch == "S":
                    g.put(ri, c, STONE)
                elif ch in PAD_LETTERS:
                    g.put(ri, c, PAD_LETTERS.index(ch) + 1)
        self.par_shots = max(8, int(g.count() * 0.36))

    def _arcade_colors(self) -> int:
        return min(COLOR_MAX, 3 + (self.level + 1) // 2)

    def _fill_arcade(self):
        g = self.grid
        n = self._arcade_colors()
        for r in range(5):
            g.ensure(r)
            for c in range(g.cols_in(r)):
                left = g.get(r, c - 1)
                v = random.randint(1, n)
                if left is not None and left.v == v and random.random() < 0.6:
                    v = random.randint(1, n)
                g.put(r, c, v)

    def _campaign_score(self) -> int:
        best = self.pdata["best"]
        others = sum(int(v) for k, v in best.items() if k != str(self.board_idx))
        return others + max(int(best.get(str(self.board_idx), 0)), self.pts)

    def restart(self) -> None:
        if self.puzzle:
            self.pdata["sel"] = self.board_idx
        super().restart()

    # ------------------------------------------------------------------ bubbles to shoot
    def _pick(self) -> int:
        g = self.grid
        stones = sum(1 for _, _, b in g.cells() if b.v == STONE)
        if stones and not g.colors_present():
            return BOMB              # only stones left, and only a bomb breaks stone: never leave the board stuck
        # stones do not count toward "enough bubbles for a special", or a stone board starves of bombs
        special_ok = not (self.puzzle and self.board_idx < 2) and g.count() - stones > 6
        if special_ok:
            self.since_bomb += 1
            self.since_rainbow += 1
            if self.since_bomb >= 15 + random.randint(0, 5):
                self.since_bomb = 0
                return BOMB
            if self.since_rainbow >= 22 + random.randint(0, 6):
                self.since_rainbow = 0
                return RAINBOW
        present = g.colors_present()
        if not present:
            present = list(range(1, self._arcade_colors() + 1)) if not self.puzzle else [1]
        counts = {c: 0 for c in present}
        for _, _, b in g.cells():
            if b.v in counts:
                counts[b.v] += 1
        weights = [1.0 + math.sqrt(counts[c]) for c in present]
        return random.choices(present, weights)[0]

    # ------------------------------------------------------------------ geometry
    def to_screen(self, x, y):
        return FIELD.x + x, FIELD.y + y

    @property
    def launch_xy(self):
        return FIELD.x + LAUNCH[0], FIELD.y + LAUNCH[1]

    # ------------------------------------------------------------------ input
    def _aim_from_pointer(self, p):
        lx, ly = self.launch_xy
        dx, dy = p[0] - lx, p[1] - ly
        if dy > -12:
            return
        a = math.atan2(dy, dx)
        self.aim = clamp(a, -math.pi + MIN_ANGLE, -MIN_ANGLE)

    def _next_rect(self):
        x, y = self.to_screen(*NEXT_POS)
        return pygame.Rect(x - 30, y - 30, 60, 60)

    def _handle_input(self, dt):
        inp = self.input
        if self.state == "over":
            return
        # keyboard aim with acceleration while held
        turn = int(inp.held("right")) - int(inp.held("left"))
        if turn:
            self.aim_hold = min(1.0, self.aim_hold + dt * 1.6)
            speed = 0.9 + 1.9 * out_cubic(self.aim_hold)
            self.aim = clamp(self.aim + turn * speed * dt, -math.pi + MIN_ANGLE, -MIN_ANGLE)
        else:
            self.aim_hold = 0.0
        if inp.key_pressed(pygame.K_g):
            self.short_guide = not self.short_guide
            self.data["short_guide"] = self.short_guide
            self.save()
            self.audio.play("toggle", 0.5)
            self.floaters.add(FIELD.centerx, FIELD.y + 120, "Guide: " + ("short" if self.short_guide else "full"),
                              theme.WHITE, 18, 1.0, 20)
        if self.puzzle and self.state == "ready":
            for key, step in (("tab_prev", -1), ("tab_next", 1)):
                if inp.pressed(key):
                    self._pick_board(self.board_idx + step)
            if inp.clicked(1):
                for step, rect in ((-1, self._board_arrow(-1)), (1, self._board_arrow(1))):
                    if rect.collidepoint(inp.mouse_pos):
                        self._pick_board(self.board_idx + step)
                        inp.consume()
                        return
        # swap
        nr = self._next_rect()
        if (inp.pressed("action2") or inp.key_pressed(pygame.K_TAB) or inp.clicked(3)
                or (inp.clicked(1) and nr.collidepoint(inp.mouse_pos))):
            if inp.clicked(1):
                inp.consume()
            self._swap()
        if self.shot is not None:
            return
        fire = False
        if inp.last_device in ("mouse", "touch") and (inp.mouse_moved or inp.mouse_down(1)):
            self._aim_from_pointer(inp.mouse_pos)
        if inp.clicked(1) and not nr.collidepoint(inp.mouse_pos):
            self.aiming = True
            self._aim_from_pointer(inp.mouse_pos)
        if self.aiming and inp.mouse_up(1):
            self.aiming = False
            lx, ly = self.launch_xy
            mx, my = inp.mouse_pos
            if FIELD.x - 140 < mx < FIELD.right + 140 and my < ly + 40:
                self._aim_from_pointer(inp.mouse_pos)
                fire = True
        if inp.pressed("confirm") or inp.pressed("action"):
            fire = True
        if fire:
            self._fire()

    def _board_arrow(self, d):
        cx = FIELD.centerx + d * 150
        return pygame.Rect(cx - 22, 6, 44, 40)

    def _pick_board(self, i):
        i = max(0, min(self.unlocked_boards() - 1, i))
        if i == self.board_idx:
            self.audio.play("error", 0.25, pitch=1.3, cooldown=0.1)
            return
        self.board_idx = i
        self.pdata["sel"] = i
        self.save()
        self.audio.play("swap", 0.5)
        self.start_run()

    def _swap(self):
        if self.swap_t < 0.6 or self.reload > 0.1:
            return
        self.cur, self.nxt = self.nxt, self.cur
        self.swap_t = 0.0
        self.audio.play("swap", 0.6, pitch=1.1, cooldown=0.08)

    # ------------------------------------------------------------------ shooting
    def _fire(self):
        if self.shot is not None or self.reload > 0.05 or self.state == "over":
            return
        if self.state == "ready":
            self.state = "play"
        pts, end = self.grid.trace(LAUNCH[0], LAUNCH[1] - 8, self.aim)
        lens = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
        self.shot = {"pts": pts, "lens": lens, "total": sum(lens), "d": 0.0, "v": self.cur, "seg": 0, "spin": 0.0}
        self.recoil = 1.0
        self.shots += 1
        self.audio.play("shoot", 0.4, pitch=1.4 + 0.1 * random.random(), cooldown=0.05)
        lx, ly = self.launch_xy
        self.particles.emit(lx + math.cos(self.aim) * 50, ly + math.sin(self.aim) * 50, 6, theme.WHITE, speed=(60, 200),
                            angle=(math.degrees(self.aim) - 28, math.degrees(self.aim) + 28), life=(0.15, 0.3),
                            size=(1.5, 3), drag=4)

    def _shot_position(self):
        s = self.shot
        d = s["d"]
        for i, ln in enumerate(s["lens"]):
            if d <= ln or i == len(s["lens"]) - 1:
                k = clamp(d / ln) if ln > 1e-6 else 1.0
                a, b = s["pts"][i], s["pts"][i + 1]
                return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, i
            d -= ln
        return s["pts"][-1][0], s["pts"][-1][1], 0

    def _update_shot(self, dt):
        s = self.shot
        if s is None:
            return
        s["d"] += SHOT_SPEED * dt
        s["spin"] += dt
        x, y, seg = self._shot_position()
        if seg > s["seg"]:                      # passed a wall bounce
            s["seg"] = seg
            bx, by = s["pts"][seg]
            px, py = self.to_screen(bx, by)
            self.audio.play("bounce", 0.35, pitch=1.2 + 0.1 * seg, cooldown=0.03)
            self.particles.emit(px, py, 5, theme.WHITE, speed=(40, 140), angle=(-90, 90) if bx > FW / 2 else (90, 270),
                                life=(0.15, 0.3), size=(1.5, 3), drag=4)
            self.wall_flash = (px, py, 1.0)
        if s["d"] >= s["total"]:
            self.shot = None
            end = s["pts"][-1]
            self.shot_bounced = len(s["pts"]) > 2
            self._land(end[0], end[1], s["v"])

    # ------------------------------------------------------------------ resolving a landed bubble
    def _land(self, x, y, v):
        g = self.grid
        cell = g.landing_cell(x, y)
        if cell is None:
            return
        r, c = cell
        b = g.put(r, c, v)
        cx, cy = g.center(r, c)
        self._kick(cx, cy, 5.0, r, c)
        popped: list = []
        bomb = v == BOMB
        if bomb:
            popped = g.blast(r, c)
        else:
            if v == RAINBOW:
                col = g.best_rainbow_color(r, c) or random.choice(g.colors_present() or [1])
                b.v = col
                px, py = self.to_screen(cx, cy)
                self.particles.emit(px, py, 14, theme.WHITE, speed=(60, 220), life=(0.3, 0.6), size=(2, 4), drag=3,
                                    colors=list(art.COLORS.values()))
            cl = g.cluster(r, c)
            if len(cl) >= 3:
                popped = cl
        gained = 0
        if popped:
            self.chain += 1
            self.best_chain = max(self.best_chain, self.chain)
            self.unlock("first_pop")
            if self.shot_bounced:
                self.unlock("bank_shot")
            gained += self._pop_cells(popped, r, c, bomb)
            falls = g.unsupported()
            if falls:
                self.unlock("cut_loose")
                gained += self._drop_cells(falls)
            mult = 1.0 + 0.5 * min(self.chain - 1, 8)
            gained = int(round(gained * mult))
            self.pts += gained
            px, py = self.to_screen(cx, cy)
            txt = f"+{gained}" + (f"  x{mult:g}" if self.chain > 1 else "")
            self.floaters.add(px, py - 30, txt, theme.WHITE if self.chain < 3 else theme.AMBER, 22 + min(self.chain, 5) * 2,
                              1.1, 44)
            if self.chain >= 3:
                self.flash.trigger(theme.AMBER, 0.04 * min(self.chain, 5))
        else:
            self.chain = 0
            self.audio.play("bp_snap", 0.5, pitch=0.9 + 0.2 * random.random(), cooldown=0.02)
        self.since_drop += 1
        if self.since_drop >= self.drop_every:
            self.drop_pending = 0.5
        self._after_shot()

    def _pop_cells(self, cells, r0, c0, bomb):
        """Remove cells from the grid and schedule their pop visuals. Returns the base points."""
        g = self.grid
        x0, y0 = g.center(r0, c0)
        n = len(cells)
        order = sorted(cells, key=lambda rc: math.dist(g.center(*rc), (x0, y0)))
        for k, (r, c) in enumerate(order):
            b = g.get(r, c)
            x, y = g.center(r, c)
            self.pops.append([0.03 + k * (0.035 if not bomb else 0.015), x, y, b.v, k])
            g.remove(r, c)
        if bomb:
            px, py = self.to_screen(x0, y0)
            self.audio.play("explode", 0.7)
            self.shake.add(0.5)
            self.flash.trigger(theme.ORANGE, 0.3)
            self.hitstop(0.05)
            self.particles.emit(px, py, 1, theme.ORANGE, speed=(0, 0), life=(0.5, 0.5), size=(10, 10), end_size=14,
                                kind="ring", drag=0)
            self.particles.emit(px, py, 16, theme.ORANGE, speed=(120, 520), life=(0.3, 0.8), size=(2, 5), drag=3,
                                colors=[theme.ORANGE, theme.AMBER, theme.WHITE])
        else:
            if n > 3:
                self.shake.add(min(0.12, 0.03 * (n - 3)))
        self.popped_total += n
        return 10 * n + 10 * max(0, n - 3) if not bomb else 15 * n

    def _drop_cells(self, cells):
        g = self.grid
        base = 0.1 + 0.035 * len(self.pops)
        for k, (r, c) in enumerate(cells):
            b = g.get(r, c)
            x, y = g.center(r, c)
            self.falling.append([x, y, random.uniform(-70, 70), random.uniform(-260, -80), b.v, base + k * 0.015])
            g.remove(r, c)
        self.popped_total += len(cells)
        n = len(cells)
        return 20 * n + 10 * n * (n - 1) // 2

    def _kick(self, cx, cy, power, r, c):
        """Wobble neighbours away from an impact so the cluster feels springy."""
        for rr, cc, b in self.grid.cells():
            x, y = self.grid.center(rr, cc)
            d = math.hypot(x - cx, y - cy)
            if 0 < d < DX * 2.6:
                k = power * (1 - d / (DX * 2.6)) * 22
                b.vx += (x - cx) / d * k
                b.vy += (y - cy) / d * k
                if b not in self.jiggling:
                    self.jiggling.append(b)

    def _after_shot(self):
        self.cur, self.nxt = self.nxt, self._pick()
        self.reload = 0.22
        self.msg_t = 0.0

    # ------------------------------------------------------------------ drops, win, lose
    def _do_drop(self):
        g = self.grid
        self.since_drop = 0
        self.drop_off = -DY
        self.audio.play("bp_row", 0.6)
        self.shake.add(0.12)
        if self.puzzle:
            g.insert_top(None)
        else:
            n = self._arcade_colors()
            row = []
            for _ in range(COLS):
                if self.level >= 3 and random.random() < 0.07:
                    row.append(STONE)
                else:
                    row.append(random.randint(1, n))
            g.insert_top(row)
            self.push_timer = self.push_period
        cx = FIELD.centerx
        self.floaters.add(cx, FIELD.y + BAND + 50, "Ceiling drops" if self.puzzle else "New row", theme.RED, 18, 0.9, 18)
        if g.lowest_row() >= DANGER_ROW:
            self._lose()

    def _check_end(self):
        g = self.grid
        if self.state == "over":
            return
        if g.lowest_row() >= DANGER_ROW:
            self._lose()
            return
        if self.puzzle and g.count() == 0 and not self.pops and not self.falling and self.shot is None:
            self._win()

    def _win(self):
        self.state = "over"
        self.end_t = 0.0
        bonus = 250 + 25 * max(0, self.par_shots - self.shots)
        if self.shots < self.par_shots:
            self.unlock("under_par")
        self.board_bonus = bonus
        self.pts += bonus
        best = self.pdata["best"]
        key = str(self.board_idx)
        if self.pts > int(best.get(key, 0)):
            best[key] = self.pts
        self.pdata["sel"] = min(len(BOARDS) - 1, self.board_idx + 1)
        self.save()
        self.score = sum(int(v) for v in best.values())
        for i in range(4):
            self.particles.emit(FIELD.centerx + (i - 1.5) * 110, FIELD.y + 200, 14, theme.AMBER, speed=(120, 420),
                                life=(0.8, 1.6), size=(3, 6), gravity=450, drag=0.8, kind="square", spin=(-400, 400),
                                colors=theme.VIBRANT)
        self.audio.play("win", 0.8)
        self.flash.trigger(theme.WHITE, 0.2)
        last = self.board_idx + 1 >= len(BOARDS)
        nxt = self.board_idx + 1
        stats = [("Points", self.pts), ("Shots", self.shots), ("Best chain", self.best_chain), ("Bonus", bonus)]
        title = "All boards clear" if all(str(i) in best for i in range(len(BOARDS))) and last else "Board clear"
        self.game_over(self.score, won=True, title=title, subtitle=f"Board {self.board_idx + 1}  ·  {board_name(self.board_idx)}",
                       stats=stats, delay=1.4, next_action=None if last else (lambda: self._next_board(nxt)),
                       next_label="Next board")

    def _next_board(self, i):
        self.board_idx = i
        self.pdata["sel"] = i
        self.save()
        self.start_run()

    def _lose(self):
        if self.state == "over":
            return
        self.state = "over"
        self.end_t = 0.0
        g = self.grid
        for r, c, b in list(g.cells()):
            x, y = g.center(r, c)
            self.falling.append([x, y, random.uniform(-90, 90), random.uniform(-200, -40), b.v, 0.2 + random.random() * 0.8])
        g.rows = []
        self.shake.add(0.7)
        self.flash.trigger(theme.RED, 0.35)
        self.audio.play("lose", 0.7)
        if self.puzzle:
            stats = [("Board", f"{self.board_idx + 1}/{len(BOARDS)}"), ("Shots", self.shots), ("Best chain", self.best_chain),
                     ("Points", self.pts)]
            self.game_over(self.score, won=False, title="Overrun", subtitle=f"Board {self.board_idx + 1}  ·  {board_name(self.board_idx)}",
                           stats=stats, delay=1.5)
        else:
            stats = [("Level", self.level), ("Popped", self.popped_total), ("Best chain", self.best_chain),
                     ("Time", fmt_time(self.clock))]
            self.game_over(self.score, won=False, title="Overrun", subtitle="The bubbles reached the line", stats=stats, delay=1.5)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        if self.frozen:
            return
        self.end_t += dt
        self._handle_input(dt)
        if self.state == "play":
            self.clock += dt
        self.recoil = damp(self.recoil, 0.0, 14, dt)
        self.reload = max(0.0, self.reload - dt)
        self.swap_t = min(1.0, self.swap_t + dt * 7)
        self.drop_off = damp(self.drop_off, 0.0, 10, dt)
        if abs(self.drop_off) < 0.3:
            self.drop_off = 0.0
        if getattr(self, "wall_flash", None):
            x, y, k = self.wall_flash
            self.wall_flash = (x, y, k - dt * 5) if k > 0 else None
        self._update_shot(dt)
        self._update_pops(dt)
        self._update_falling(dt)
        self._update_jiggle(dt)
        self.shown_pts = damp(self.shown_pts, self.pts, 10, dt)
        if self.puzzle:
            self.score = self._campaign_score() if self.state != "over" else self.score
        else:
            self.score = self.pts
        if self.drop_pending > 0:
            self.drop_pending -= dt
            if self.drop_pending <= 0 and self.state == "play" and not self.pops:
                self._do_drop()
            elif self.drop_pending <= 0 and self.state == "play":
                self.drop_pending = 0.1
        if self.state == "play" and not self.puzzle:
            self.push_timer -= dt
            if self.push_timer <= 0 and self.shot is None:
                self._do_drop()
            lvl = 1 + self.popped_total // 45
            if lvl != self.level:
                self.level = lvl
                if lvl >= 5:
                    self.unlock("arcade_lv5")
                self.drop_every = max(4, 8 - (lvl - 1) // 2)
                self.push_period = max(10.0, 26.0 - 2.0 * (lvl - 1))
                self.push_timer = min(self.push_timer, self.push_period)
                self.audio.play("powerup", 0.5)
                self.floaters.add(FIELD.centerx, FIELD.y + 200, f"Level {lvl}", theme.WHITE, 26, 1.4, 30)
                self.flash.trigger(ACCENT, 0.15)
        low = self.grid.lowest_row()
        self.warn = damp(self.warn, 1.0 if low >= DANGER_ROW - 2 and self.state != "over" else 0.0, 6, dt)
        if self.state == "play":
            self._check_end()

    def _update_pops(self, dt):
        if not self.pops:
            return
        keep = []
        for p in self.pops:
            p[0] -= dt
            if p[0] > 0:
                keep.append(p)
                continue
            px, py = self.to_screen(p[1], p[2] + self.drop_off)
            v = p[3]
            col = art.COLORS.get(v, (200, 205, 230) if v == STONE else theme.ORANGE)
            self.particles.emit(px, py, 9, col, speed=(60, 260), life=(0.25, 0.6), size=(2, 5), drag=3.0,
                                colors=[col, theme.mix(col, theme.WHITE, 0.55)])
            self.particles.emit(px, py, 1, col, speed=(0, 0), life=(0.3, 0.3), size=(R * 0.6, R * 0.6), end_size=1.9,
                                kind="ring", drag=0)
            self.audio.play("pop", 0.45, pitch=1.0 + 0.045 * min(p[4], 16), cooldown=0.025)
        self.pops = keep

    def _update_falling(self, dt):
        if not self.falling:
            return
        keep = []
        floor = FIELD.bottom - FIELD.y + 60
        for f in self.falling:
            if f[5] > 0:
                f[5] -= dt
                if f[5] <= 0:
                    self.audio.play("drop", 0.25, pitch=0.9 + 0.3 * random.random(), cooldown=0.04)
                keep.append(f)
                continue
            f[3] += 1500 * dt
            f[0] += f[2] * dt
            f[1] += f[3] * dt
            if f[1] < floor:
                keep.append(f)
        self.falling = keep

    def _update_jiggle(self, dt):
        if not self.jiggling:
            return
        keep = []
        for b in self.jiggling:
            b.vx += (-520 * b.jx - 22 * b.vx) * dt
            b.vy += (-520 * b.jy - 22 * b.vy) * dt
            b.jx += b.vx * dt
            b.jy += b.vy * dt
            if abs(b.jx) + abs(b.jy) + abs(b.vx) * 0.01 + abs(b.vy) * 0.01 > 0.08:
                keep.append(b)
            else:
                b.jx = b.jy = b.vx = b.vy = 0.0
        self.jiggling = keep

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        ox, oy = self.shake.offset
        self._draw_field(surf, ox, oy)
        self.draw_fx(surf)
        self.draw_side_panels(surf, FIELD, self._side_stats())
        self._draw_header(surf)
        if self.state == "ready":
            msg = "Aim, then release or press Space to fire"
            self.draw_prompt(surf, msg, y=FIELD.y + 462)

    def _side_stats(self):
        if self.puzzle:
            return [("Board", f"{self.board_idx + 1} / {len(BOARDS)}"), ("Points", f"{int(self.shown_pts):,}"),
                    ("Chain", f"x{max(1, self.chain)}")]
        return [("Level", self.level), ("Chain", f"x{max(1, self.chain)}"), ("Time", fmt_time(self.clock))]

    def _draw_header(self, surf):
        if self.puzzle:
            draw_vtext(surf, f"Board {self.board_idx + 1}  ·  {board_name(self.board_idx)}", (FIELD.centerx, 26), 14,
                       theme.TEXT, anchor="center", weight=1.15)
            if self.state == "ready":
                for d in (-1, 1):
                    r = self._board_arrow(d)
                    ok = 0 <= self.board_idx + d < self.unlocked_boards()
                    icons.draw_icon(surf, "chevron_left" if d < 0 else "chevron_right", r.center, 22,
                                    theme.TEXT if ok else theme.TEXT_FAINT, 3.0)
        else:
            draw_vtext(surf, f"Arcade  ·  Level {self.level}", (FIELD.centerx, 26), 14, theme.TEXT, anchor="center",
                       weight=1.15)

    def _draw_field(self, surf, ox, oy):
        fr = FIELD.move(ox, oy)
        draw.shadow(surf, fr, 14, 24, (0, 10), 140)
        draw.round_rect(surf, fr, (*theme.BG_2, 232), theme.RADIUS_M)
        clip = surf.get_clip()
        surf.set_clip(fr.inflate(-2, -2))
        # danger line
        y = FIELD.y + DANGER_Y + oy
        pulse = 0.5 + 0.5 * math.sin(self.time * 6)
        a = 70 + int(130 * self.warn * pulse)
        line_col = theme.mix(theme.BG_2, theme.RED, a / 255)
        for x in range(fr.x + 8, fr.right - 8, 22):
            pygame.draw.line(surf, line_col, (x, y), (x + 11, y), 3)
        if self.warn > 0.05:
            glow = pygame.Surface((fr.w, 90), pygame.SRCALPHA)
            glow.fill((255, 60, 80, int(40 * self.warn * pulse)))
            surf.blit(glow, (fr.x, y - 90))
        # bubbles
        off = self.drop_off
        for r, c, b in self.grid.cells():
            x, y = self.grid.center(r, c)
            sp = art.sprite(b.v, R, int(self.time * 6) % 24 if b.v == RAINBOW else 0)
            surf.blit(sp, (FIELD.x + x + b.jx + ox - sp.get_width() / 2, FIELD.y + y + off + b.jy + oy - sp.get_height() / 2))
        for p in self.pops:
            x, y = self.to_screen(p[1], p[2] + off)
            k = clamp(1 - p[0] / 0.2)
            sp = art.sprite(p[3], R, 0)
            if k > 0.2 and not self.reduced_motion:
                w = int(sp.get_width() * (1 + 0.18 * k))
                sp = pygame.transform.smoothscale(sp, (w, w))
            surf.blit(sp, (x + ox - sp.get_width() / 2, y + oy - sp.get_height() / 2))
        for f in self.falling:
            x, y = self.to_screen(f[0], f[1] + off)
            sp = art.sprite(f[4], R, 0)
            surf.blit(sp, (x + ox - sp.get_width() / 2, y + oy - sp.get_height() / 2))
        surf.set_clip(clip)
        self._draw_ceiling(surf, fr, ox, oy)
        if self.state != "over" and self.shot is None:
            self._draw_guide(surf, ox, oy)
        if self.shot is not None:
            x, y, _ = self._shot_position()
            px, py = self.to_screen(x, y)
            sp = art.sprite(self.shot["v"], R, int(self.time * 8) % 24 if self.shot["v"] == RAINBOW else 0)
            draw.glow(surf, (px + ox, py + oy), int(R * 1.8), art.COLORS.get(self.shot["v"], theme.ORANGE), 0.25)
            surf.blit(sp, (px + ox - sp.get_width() / 2, py + oy - sp.get_height() / 2))
        wf = getattr(self, "wall_flash", None)
        if wf:
            draw.glow(surf, (wf[0] + ox, wf[1] + oy), 22, theme.WHITE, 0.35 * clamp(wf[2]))
        self._draw_launcher(surf, ox, oy)

    def _draw_ceiling(self, surf, fr, ox, oy):
        h = BAND + (self.grid.ceil * DY + self.drop_off if self.puzzle else 0)
        h = max(BAND, h)
        plate = pygame.Rect(fr.x + 1, fr.y + 1, fr.w - 2, int(h))
        draw.round_rect(surf, plate.inflate(0, 6).move(0, -4), (58, 66, 104), 10)
        pygame.draw.rect(surf, (58, 66, 104), plate)
        pygame.draw.line(surf, (110, 124, 176), (plate.x, plate.y + 1), (plate.right - 1, plate.y + 1), 2)
        pygame.draw.line(surf, (30, 34, 60), (plate.x, plate.bottom - 1), (plate.right - 1, plate.bottom - 1), 3)
        for x in range(plate.x + 16, plate.right - 8, 44):
            pygame.draw.circle(surf, (96, 108, 156), (x, plate.y + 8), 2)
        for r in range(1, self.grid.ceil + 1 if self.puzzle else 0):
            yy = int(fr.y + BAND + r * DY + self.drop_off - DY / 2)
            if yy < plate.bottom - 6:
                for x in range(plate.x + 40, plate.right - 8, 88):
                    pygame.draw.circle(surf, (86, 98, 146), (x, yy), 2)
        if not self.puzzle and self.state == "play":
            k = clamp(self.push_timer / self.push_period)
            bar = pygame.Rect(fr.x + 12, fr.y + 4, int((fr.w - 24) * k), 4)
            col = theme.mix(theme.RED, theme.GREEN, k)
            pygame.draw.rect(surf, col, bar, border_radius=2)

    def _guide_points(self):
        lx, ly = LAUNCH[0], LAUNCH[1] - 8
        pts, end = self.grid.trace(lx, ly, self.aim)
        if self.short_guide and len(pts) > 2:
            pts = pts[:2]
        return pts, end

    def _draw_guide(self, surf, ox, oy):
        pts, end = self._guide_points()
        col = art.COLORS.get(self.cur, theme.WHITE if self.cur != BOMB else theme.ORANGE)
        travelled = 0.0
        phase = (self.time * 40) % 22
        dot_cache = {}
        pos = phase
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            ln = math.dist(a, b)
            while pos < travelled + ln:
                t = (pos - travelled) / ln if ln else 0
                x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                fade = clamp(1.0 - pos / 1500)
                al = int(40 + 180 * fade)
                dot = dot_cache.get(al)
                if dot is None:
                    dot = dot_cache[al] = draw.circle_surface(3.2, (*col, al))
                px, py = self.to_screen(x, y)
                if pos > 30:
                    surf.blit(dot, (px + ox - dot.get_width() / 2, py + oy - dot.get_height() / 2))
                pos += 22
            travelled += ln
        if not self.short_guide or len(pts) <= 2:
            cell = self.grid.landing_cell(*end)
            if cell is not None:
                cx, cy = self.grid.center(*cell)
                px, py = self.to_screen(cx, cy + self.drop_off)
                draw.circle(surf, (*col, 130), (px + ox, py + oy), R - 2, 2)

    def _draw_launcher(self, surf, ox, oy):
        lx, ly = self.launch_xy
        lx, ly = lx + ox, ly + oy
        # base
        base = pygame.Rect(0, 0, 150, 56)
        base.center = (lx, ly + 36)
        draw.round_rect(surf, base, (46, 52, 90), 28, 2, (92, 104, 156))
        # barrel: rotated rectangle
        dx, dy = math.cos(self.aim), math.sin(self.aim)
        nx, ny = -dy, dx
        back = 4 + 10 * self.recoil
        length = 54 - 8 * self.recoil
        w = 15
        p0 = (lx + dx * back, ly + dy * back)
        p1 = (lx + dx * (back + length), ly + dy * (back + length))
        pts = [(p0[0] + nx * w, p0[1] + ny * w), (p1[0] + nx * (w - 3), p1[1] + ny * (w - 3)),
               (p1[0] - nx * (w - 3), p1[1] - ny * (w - 3)), (p0[0] - nx * w, p0[1] - ny * w)]
        draw.polygon(surf, (74, 84, 132), pts, 2, (120, 134, 190))
        tip = [(p1[0] + nx * (w - 3), p1[1] + ny * (w - 3)), (p1[0] - nx * (w - 3), p1[1] - ny * (w - 3)),
               (p1[0] - nx * (w - 3) - dx * 9, p1[1] - ny * (w - 3) - dy * 9), (p1[0] + nx * (w - 3) - dx * 9, p1[1] + ny * (w - 3) - dy * 9)]
        draw.polygon(surf, ACCENT, tip)
        draw.circle(surf, (60, 68, 110), (lx, ly), 30)
        draw.circle(surf, (120, 134, 190), (lx, ly), 30, 2)
        # loaded bubble
        if self.shot is None:
            k = out_back(clamp(1 - self.reload / 0.22)) if self.reload > 0 else 1.0
            sp = art.sprite(self.cur, R, int(self.time * 8) % 24 if self.cur == RAINBOW else 0)
            if k < 0.98:
                w2 = max(4, int(sp.get_width() * k))
                sp = pygame.transform.smoothscale(sp, (w2, w2))
            if self.swap_t < 1.0:
                s = out_cubic(self.swap_t)
                bx, by = lx + (NEXT_POS[0] - LAUNCH[0]) * (1 - s), ly + (NEXT_POS[1] - LAUNCH[1]) * (1 - s)
            else:
                bx, by = lx, ly
            surf.blit(sp, (bx - sp.get_width() / 2, by - sp.get_height() / 2))
        # next bubble
        nx_, ny_ = self.to_screen(*NEXT_POS)
        nx_, ny_ = nx_ + ox, ny_ + oy
        hov = self._next_rect().collidepoint(self.input.mouse_pos) and self.input.last_device == "mouse"
        draw.circle(surf, (*theme.SURFACE_2, 230), (nx_, ny_), 27)
        if hov:
            draw.circle(surf, ACCENT, (nx_, ny_), 27, 2)
        spn = art.sprite(self.nxt, 16, int(self.time * 8) % 24 if self.nxt == RAINBOW else 0)
        if self.swap_t < 1.0:
            w3 = int(spn.get_width() * (1.0 + 0.3 * math.sin(self.swap_t * math.pi)))
            spn = pygame.transform.smoothscale(spn, (w3, w3))
        surf.blit(spn, (nx_ - spn.get_width() / 2, ny_ - spn.get_height() / 2))
        draw_vtext(surf, "NEXT", (nx_, ny_ - 40), 11, theme.TEXT_DIM, anchor="center", weight=1.05)
        icons.draw_icon(surf, "shuffle", (nx_, ny_ + 42), 18, ACCENT if hov else theme.TEXT_DIM)
        # shots until the ceiling drops
        px0 = lx + 96
        draw_vtext(surf, "DROP IN", (px0 + 36, ly - 20), 11, theme.TEXT_DIM, anchor="center", weight=1.05)
        n = self.drop_every
        cols = min(n, 6)
        for i in range(n):
            cx = px0 + (i % cols) * 14 + 4
            cy = ly + 2 + (i // cols) * 14
            used = i < self.since_drop
            lit = theme.RED if self.since_drop >= n - 2 else theme.AMBER
            draw.circle(surf, theme.TEXT_FAINT if used else lit, (cx, cy), 4 if used else 5, 2 if used else 0)
        draw_vtext(surf, str(max(0, n - self.since_drop)), (px0 + 36, ly + 38), 14, theme.TEXT, anchor="center", weight=1.1)
        # one quiet hint row while waiting for the first shot; How to play lists every control
        if self.state == "ready":
            hy = FIELD.bottom + 18 + oy
            if self.input.last_device in ("keyboard", "gamepad"):
                hints = [("Space", "Fire"), ("Shift", "Swap"), ("G", "Guide")]
                hud.keycaps(surf, hints, (lx - hud.keycaps_width(hints) // 2, hy))
            else:
                draw_text(surf, "Drag to aim, release to fire, tap next to swap", (lx, hy), 13, theme.TEXT_FAINT,
                          anchor="center")

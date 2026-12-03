"""Pulse Runner scene: level select, the beat-locked run loop, practice checkpoints and all drawing."""

from __future__ import annotations

import bisect
import math
import time

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp
from ...gfx import draw, icons, theme
from ...gfx.text import draw_text, draw_vtext, measure
from ..base import GameScene
from . import art, levels, music
from .sim import BOT, PX, RUN_H, SPAN, TOP, Run

LAG = 0.03                      # output latency of the mixer, subtracted from the clock
SUBSTEP = 1 / 240
ROW = pygame.Rect(120, 150, 1040, 88)
SLIDE_BTN = pygame.Rect(WIDTH - 214, BOT + 38, 190, 98)
CP_BTN = pygame.Rect(24, BOT + 38, 190, 98)
DIFF_WORD = {1: "Easy", 2: "Medium", 3: "Tricky", 4: "Hard", 5: "Extreme"}


def _rect_for(i: int) -> pygame.Rect:
    return pygame.Rect(ROW.x, ROW.y + i * 100, ROW.w, ROW.h)


class PulseRunner(GameScene):
    _autostart: str | None = None

    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.music = None
        self.practice = mode == "Practice"
        d = self.data
        d.setdefault("best", {})
        d.setdefault("attempts", {})
        d.setdefault("done", {})
        d.setdefault("last", "1")
        self.state = "select"
        self.sel = max(0, min(len(levels.LEVELS) - 1, int(d["last"]) - 1 if str(d["last"]).isdigit() else 0))
        self.level = None
        self.tr = None
        self.run: Run | None = None
        self.pal = levels.LEVELS[0].palette
        self.cps: list[float] = []
        self.snd = None
        self.ch = None
        self.pcm: bytes | None = None
        self.use_wall = False
        self.paused = False
        self.pause_at = 0.0
        self.wall0 = 0.0
        self.t_base = 0.0
        self.clock = 0.0
        self.attempt = 0
        self.dead_t = 0.0
        self.banner = 0.0
        self.perfects = 0
        self.cue_i = 0
        self.cue_done: set = set()
        self.pops: list = []
        self.press_pend = None
        self.slide_timer = 0.0
        self.shown_hint = 0.0
        self.vis_ang = 0.0
        self.trail_t = 0.0
        self.pulse = 0.0
        self.beat = 0.0
        self.last_hover = -1
        self.total_run_time = 0.0
        self.hz_x0: list = []
        self.run_time = 0.0
        self._submitted = 0
        a = self.audio
        a.define("pr_jump", wave="square", freq=420, freq_end=900, duration=0.09, volume=0.16, lowpass=0.5)
        a.define("pr_land", wave="noise", freq=500, freq_end=200, duration=0.05, volume=0.12, lowpass=0.2)
        a.define("pr_pad", wave="sine", freq=260, freq_end=1100, duration=0.22, volume=0.3)
        a.define("pr_flip", wave="saw", freq=900, freq_end=180, duration=0.28, volume=0.22, lowpass=0.35)
        a.define("pr_die", wave="saw", freq=330, freq_end=40, duration=0.45, volume=0.4, noise_mix=0.45, lowpass=0.3)
        a.define("pr_perfect", wave="sine", freq=1568, freq_end=None, duration=0.1, volume=0.2)
        a.define("pr_cp", wave="triangle", freq=660, freq_end=990, duration=0.14, volume=0.3)
        auto = PulseRunner._autostart
        PulseRunner._autostart = None
        if auto and levels.by_id(auto):
            self.start_level(auto)

    # ------------------------------------------------------------------ lifecycle
    def exit(self) -> None:
        self._stop_music(0)
        self._submit_points()

    def resume(self) -> None:
        if self.paused:
            self.wall0 += time.perf_counter() - self.pause_at
            self.paused = False
            if self.ch is not None:
                try:
                    self.ch.unpause()
                    self.ch.set_volume(self.audio.music_volume)
                except pygame.error:
                    pass

    def on_pause_request(self) -> bool:
        self._pause_clock()
        return False

    def _pause_clock(self) -> None:
        if self.state != "run" or self.paused:
            return
        self.paused = True
        self.pause_at = time.perf_counter()
        if self.ch is not None:
            try:
                self.ch.pause()
            except pygame.error:
                pass

    def restart(self) -> None:
        if self.level is not None:
            PulseRunner._autostart = self.level.id
        super().restart()

    def _launch_level(self, lid: str) -> None:
        PulseRunner._autostart = lid
        self.app.launch(self.info, self.mode, replace=True)

    def pause_actions(self) -> list:
        if self.state == "select":
            return []
        return [("Level select", "list", self._to_select)]

    def _to_select(self) -> None:
        self._stop_music(0)
        self._submit_points()
        self.state = "select"
        self.run = None

    # ------------------------------------------------------------------ points and records
    def _points(self) -> int:
        d = self.data
        total = sum(float(v) for v in d["best"].values()) * 10
        total += 100 * sum(1 for v in d["done"].values() if v)
        return int(total)

    def _submit_points(self) -> None:
        pts = self._points()
        if not self.practice and pts > self._submitted and pts > 0 and not self.over:
            self._submitted = pts
            self.app.storage.submit(self.info.id, pts, self.mode, self.info.higher_is_better)

    # ------------------------------------------------------------------ starting a level
    def start_level(self, lid: str) -> None:
        lv = levels.by_id(lid)
        if lv is None:
            return
        self.level = lv
        self.tr = levels.build(lv)
        self.pal = lv.palette
        self.data["last"] = lid
        self.hz_x0 = [h.x0 for h in self.tr.hazards]
        self.cps = []
        self.attempt = 0
        self.perfects = 0
        self.run_time = 0.0
        au = self.audio
        self.pcm = None
        if au.enabled and music.available():
            try:
                self.pcm = music.render(lv, self.tr, au.rate, au.channels)
            except Exception:
                self.pcm = None
        self.use_wall = self.pcm is not None and not self.app.headless
        self.shown_hint = 4.5 if (not self.data["attempts"].get(lid)) else 0.0
        art.backdrop(self.pal, int(lid))
        self._begin_attempt(0.0)

    def _begin_attempt(self, start_t: float) -> None:
        tr = self.tr
        self.run = Run(tr, start_t)
        self.state = "run"
        self.attempt += 1
        if not self.practice:
            att = self.data["attempts"]
            att[self.level.id] = int(att.get(self.level.id, 0)) + 1
            self.save()
        self.particles.clear()
        self.pops.clear()
        self.dead_t = 0.0
        self.t_base = start_t
        self.clock = start_t
        self.cue_i = bisect.bisect_left([c[0] for c in tr.cues], start_t - 0.05)
        self.cue_done = set()
        self.banner = 2.6 if start_t == 0.0 and self.attempt == 1 else 0.0
        self.vis_ang = 0.0
        self.slide_timer = 0.0
        self.press_pend = None
        self.paused = False
        self._start_music(start_t)

    def _start_music(self, start_t: float) -> None:
        self._stop_music(0)
        if self.pcm is None:
            self.wall0 = time.perf_counter()
            return
        au = self.audio
        try:
            data = music.slice_from(self.pcm, start_t, au.rate, au.channels) if start_t > 0 else self.pcm
            snd = pygame.mixer.Sound(buffer=data)
            ch = pygame.mixer.find_channel(True)
            ch.set_volume(au.music_volume)
            ch.play(snd)
            self.snd, self.ch = snd, ch
        except (pygame.error, AttributeError, ValueError):
            self.snd = self.ch = None
        self.wall0 = time.perf_counter()

    def _stop_music(self, fade_ms: int) -> None:
        if self.ch is not None:
            try:
                if fade_ms:
                    self.ch.fadeout(fade_ms)
                else:
                    self.ch.stop()
            except pygame.error:
                pass
        self.ch = None
        self.snd = None

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.pulse = max(0.0, self.pulse - dt * 4.0)
        for p in self.pops:
            p[1] -= 40 * dt
            p[4] -= dt
        self.pops = [p for p in self.pops if p[4] > 0]
        if self.state == "select":
            self._update_select()
            return
        if self.shown_hint > 0:
            self.shown_hint -= dt
        if self.banner > 0:
            self.banner -= dt
        if self.state == "run":
            self._update_run(dt)
        elif self.state == "dead":
            self._update_dead(dt)
        elif self.state == "won":
            self.vis_ang = damp(self.vis_ang, round(self.vis_ang / 90) * 90, 14, dt)

    # ------------------------------------------------------------------ select screen
    def _update_select(self) -> None:
        inp = self.input
        n = len(levels.LEVELS)
        if inp.nav("up"):
            self.sel = (self.sel - 1) % n
            self.audio.play("tick", 0.5)
        if inp.nav("down"):
            self.sel = (self.sel + 1) % n
            self.audio.play("tick", 0.5)
        if inp.last_device in ("mouse", "touch"):
            for i in range(n):
                if _rect_for(i).collidepoint(inp.mouse_pos) and i != self.last_hover:
                    self.last_hover = i
                    if inp.last_device == "mouse":
                        self.sel = i
        if inp.clicked(1):
            for i in range(n):
                if _rect_for(i).collidepoint(inp.mouse_pos):
                    self.sel = i
                    self.audio.play("click", 0.6)
                    self.start_level(levels.LEVELS[i].id)
                    return
        if inp.pressed("confirm") or inp.pressed("action"):
            self.audio.play("click", 0.6)
            self.start_level(levels.LEVELS[self.sel].id)

    # ------------------------------------------------------------------ run loop
    def _inputs(self, dt: float):
        inp = self.input
        mp = inp.mouse_pos
        pointer_dev = inp.last_device in ("mouse", "touch")
        in_slide = pointer_dev and SLIDE_BTN.collidepoint(mp)
        in_cp = pointer_dev and self.practice and CP_BTN.collidepoint(mp)
        pressed = inp.pressed("action") or inp.pressed("up") or inp.key_pressed(pygame.K_SPACE)
        held = inp.held("action") or inp.held("up") or inp.key_held(pygame.K_SPACE)
        slide = inp.held("down")
        if inp.clicked(1):
            if in_cp:
                self._place_checkpoint(manual=True)
            elif not in_slide:
                if inp.last_device == "touch":
                    self.press_pend = [0.0, mp[1]]      # wait a moment to tell a tap from a swipe down
                else:
                    pressed = True
        if inp.mouse_down(1):
            if in_slide:
                slide = True
            elif not in_cp:
                held = True
            if self.press_pend is not None:
                self.press_pend[0] += dt
                if mp[1] - self.press_pend[1] > 38:
                    self.slide_timer = 0.55
                    self.press_pend = None
                elif self.press_pend[0] >= 0.03:
                    pressed = True
                    self.press_pend = None
        else:
            if self.press_pend is not None:
                pressed = True
                self.press_pend = None
        if inp.mouse_down(3):
            slide = True
        if self.slide_timer > 0:
            self.slide_timer -= dt
            slide = True
        if self.practice:
            if inp.key_pressed(pygame.K_c):
                self._place_checkpoint(manual=True)
            if (inp.key_pressed(pygame.K_x) or inp.key_pressed(pygame.K_BACKSPACE)) and self.cps:
                self.cps.pop()
                self.audio.play("back", 0.5)
        return pressed, held, slide

    def _music_time(self, dt: float) -> float:
        if self.use_wall:
            return self.t_base + (time.perf_counter() - self.wall0) - LAG
        self.clock += dt
        return self.clock

    def _update_run(self, dt: float) -> None:
        run, tr = self.run, self.tr
        pressed, held, slide = self._inputs(dt)
        if self.input.key_pressed(pygame.K_r):
            self._respawn()
            return
        target = self._music_time(dt)
        if target - run.t > 0.3:                       # a long hitch: skip ahead instead of replaying it
            if self.use_wall:
                self.wall0 += target - run.t - 0.3
            target = run.t + 0.3
        if pressed:
            self._judge("jump", run.t)
        if slide and not self._slide_was:
            self._judge("slide", run.t)
        self._slide_was = slide
        first = True
        while run.t < target - 1e-9 and run.alive and not run.won:
            h = min(SUBSTEP, target - run.t)
            run.step(h, held, slide, pressed and first)
            first = False
            if run.events:
                self._handle_events(run)
        self.run_time += dt
        beat = run.t / tr.beat_s
        if int(beat) != int(self.beat):
            self.pulse = 1.0
            if int(beat) % 4 == 0:
                self.pulse = 1.6
        self.beat = beat
        self._trail(dt)
        if self.practice and run.alive:
            self._auto_checkpoint()
        # angle of the cube: a quarter turn per jump, settling to the nearest face on landing
        if run.grounded:
            self.vis_ang = damp(self.vis_ang, round(self.vis_ang / 90) * 90, 22, dt)
        else:
            self.vis_ang += (90.0 / tr.air) * dt * (1 if run.lane > 0 else -1) * -1

    _slide_was = False

    def _respawn(self) -> None:
        start = self.cps[-1] if (self.practice and self.cps) else 0.0
        self._begin_attempt(start)

    def _update_dead(self, dt: float) -> None:
        self.dead_t += dt
        pressed, _held, _slide = self._inputs(dt)
        if (self.dead_t > 0.16 and pressed) or self.dead_t > 0.62:
            self._respawn()

    def _judge(self, kind: str, t: float) -> None:
        cues = self.tr.cues
        i = self.cue_i
        while i < len(cues) and cues[i][0] < t - 0.2:
            i += 1
        self.cue_i = i
        j = i
        best = None
        while j < len(cues) and cues[j][0] < t + 0.2:
            if cues[j][1] == kind and j not in self.cue_done and (
                    best is None or abs(cues[j][0] - t) < abs(cues[best][0] - t)):
                best = j
            j += 1
        if best is None:
            return
        if abs(cues[best][0] - t) > 0.05:
            return
        self.cue_done.add(best)
        self.perfects += 1
        self.pops.append([PX + 20, self._player_y() - 46, "PERFECT", theme.WHITE, 0.6])
        self.audio.play("pr_perfect", 0.5)
        self.particles.emit(PX, self._player_y(), 1, self.pal["acc"], speed=(0, 0), life=(0.3, 0.3), size=(30, 30),
                            end_size=0.15, kind="ring", drag=0)

    def _handle_events(self, run: Run) -> None:
        au = self.audio
        for e in run.events:
            if e == "jump":
                au.play("pr_jump", 0.5, pitch=0.95 + (self.beat % 4) * 0.04)
                self.particles.emit(PX, self._player_y() + 20 * run.lane, 5, theme.WHITE, speed=(40, 140),
                                    angle=(70, 110) if run.lane > 0 else (250, 290), life=(0.15, 0.3), size=(1.5, 3),
                                    drag=3, kind="square")
            elif e == "land":
                au.play("pr_land", 0.5, cooldown=0.05)
                self.particles.emit(PX, self._player_y() + 20 * run.lane, 6, self.pal["acc"], speed=(40, 160),
                                    angle=(160, 200), life=(0.2, 0.4), size=(1.5, 3.2), drag=3, kind="square")
                self.shake.add(0.03)
            elif e == "pad":
                au.play("pr_pad", 0.7)
                self.particles.emit(PX, self._player_y() + 20 * run.lane, 12, self.pal["acc2"], speed=(60, 240),
                                    angle=(60, 120) if run.lane > 0 else (240, 300), life=(0.25, 0.5), size=(2, 4),
                                    drag=2, kind="square")
                self.flash.trigger(self.pal["acc2"], 0.08)
            elif e == "flip":
                au.play("pr_flip", 0.7)
                self.flash.trigger(self.pal["acc2"], 0.22)
                self.shake.add(0.2)
                self.particles.emit(PX, (TOP + BOT) / 2, 1, self.pal["acc2"], speed=(0, 0), life=(0.35, 0.35),
                                    size=(70, 70), end_size=0.1, kind="ring", drag=0)
            elif e == "die":
                self._on_death(run)
            elif e == "win":
                self._on_win()
        run.events.clear()

    def _player_y(self) -> float:
        top, bottom = self.run.screen_rect()
        return (top + bottom) / 2

    def _on_death(self, run: Run) -> None:
        self.state = "dead"
        self.dead_t = 0.0
        self._stop_music(40)
        au = self.audio
        au.play("pr_die", 0.8)
        y = self._player_y()
        acc = self.pal["acc"]
        for _ in range(3):
            self.particles.emit(PX, y, 9, acc, speed=(120, 520), life=(0.3, 0.8), size=(3, 7), drag=1.6, kind="square",
                                spin=(-300, 300))
        self.particles.emit(PX, y, 8, theme.WHITE, speed=(80, 300), life=(0.3, 0.6), size=(2, 4), drag=2, kind="square")
        self.particles.emit(PX, y, 1, acc, speed=(0, 0), life=(0.45, 0.45), size=(96, 96), end_size=0.08, kind="ring", drag=0)
        self.shake.add(0.7)
        self.flash.trigger((255, 255, 255), 0.25)
        pct = clamp(run.x / self.tr.end_x)
        if not self.practice:
            lid = self.level.id
            best = self.data["best"]
            val = round(min(99.0, pct * 100), 1)
            if val > float(best.get(lid, 0)):
                best[lid] = val
                self.save()
            self.score = self._points()
        self.last_pct = pct

    last_pct = 0.0

    def _on_win(self) -> None:
        self.state = "won"
        au = self.audio
        au.play("win", 0.7)
        self.flash.trigger(self.pal["acc"], 0.45)
        y = self._player_y()
        for _ in range(4):
            self.particles.emit(PX, y, 12, self.pal["acc"], speed=(100, 420), life=(0.5, 1.0), size=(3, 6), drag=1.4,
                                kind="square")
        self.particles.emit(PX, y, 14, self.pal["acc2"], speed=(100, 420), life=(0.5, 1.0), size=(3, 6), drag=1.4,
                            kind="square")
        lid = self.level.id
        mins = int(self.run_time // 60)
        secs = int(self.run_time % 60)
        stats = [("Attempts", self.attempt if self.practice else int(self.data["attempts"].get(lid, 1))),
                 ("Perfect hits", self.perfects), ("Time", f"{mins}:{secs:02d}"), ("Level", self.level.name)]
        nxt = levels.by_id(str(int(lid) + 1))
        if self.practice:
            self.game_over(0, won=True, title="Practice Complete", subtitle=f"{self.level.name} cleared with checkpoints.",
                           stats=stats, delay=1.4, submit=False,
                           next_action=(lambda: self._launch_level(nxt.id)) if nxt else None, next_label="Next Level")
            return
        self.data["best"][lid] = 100.0
        self.data["done"][lid] = True
        self.save()
        self._submitted = self._points()
        self.score = self._points()
        self.game_over(self.score, won=True, title="Level Clear", subtitle=f"{self.level.name} cleared on beat.",
                       stats=stats, delay=1.4, next_action=(lambda: self._launch_level(nxt.id)) if nxt else None,
                       next_label="Next Level")

    # ------------------------------------------------------------------ practice checkpoints
    def _place_checkpoint(self, manual: bool) -> None:
        run = self.run
        if run is None or not run.alive or self.state != "run":
            return
        if self.cps and abs(self.cps[-1] - run.t) < 0.3:
            return
        if manual and not run.grounded:
            return
        self.cps.append(run.t)
        self.audio.play("pr_cp", 0.6)
        self.particles.emit(PX, self._player_y(), 8, theme.WHITE, speed=(40, 160), life=(0.3, 0.5), size=(2, 3.5),
                            drag=2, kind="square")

    def _auto_checkpoint(self) -> None:
        run, tr = self.run, self.tr
        if not run.grounded or run.sliding:
            return
        x = run.x
        last = self.cps[-1] * tr.speed if self.cps else 0.0
        if x - last < 14 * tr.bpx or x > tr.end_x - 5 * tr.bpx:
            return
        near = 2.4 * tr.bpx
        i = bisect.bisect_left(self.hz_x0, x - 120)
        for z in tr.hazards[i:i + 6]:
            if z.x1 > x - 1.2 * tr.bpx and z.x0 < x + near:
                return
        for g in tr.gaps + tr.pads:
            if g.x1 > x - 1.2 * tr.bpx and g.x0 < x + near:
                return
        for px, _ in tr.portals:
            if x - 2.5 * tr.bpx < px < x + near:
                return
        self._place_checkpoint(manual=False)

    # ------------------------------------------------------------------ particles trail
    def _trail(self, dt: float) -> None:
        run = self.run
        if not run.alive:
            return
        self.trail_t -= dt
        if self.trail_t <= 0:
            self.trail_t = 0.035
            y = self._player_y()
            self.particles.emit(PX - 18, y + (6 if run.grounded else 0) * run.lane, 1, self.pal["acc"],
                                speed=(self.tr.speed * 0.85, self.tr.speed * 1.0), angle=(178, 182), life=(0.22, 0.4),
                                size=(2, 4.5), drag=0.3, kind="square")

    # ================================================================== drawing
    def draw(self, surf):
        if self.state == "run" and self.app.top is not self:
            self._pause_clock()
        if self.state == "select":
            self._draw_select(surf)
            return
        ox, oy = self.shake.offset
        cur = self.run.x
        self._draw_backdrop(surf, cur, ox, oy)
        self._draw_world(surf, cur, ox, oy)
        self._draw_player(surf, ox, oy)
        self.particles.draw(surf, (ox, oy))
        for x, y, text, color, life in self.pops:
            draw_vtext(surf, text, (x, y), 15, color, anchor="center", alpha=int(255 * clamp(life * 3)), shadow=True)
        self._draw_hud(surf)
        self.flash.draw(surf)

    # ------------------------------------------------------------------ backdrop
    def _draw_backdrop(self, surf, cur, ox, oy):
        pal = self.pal
        sky, far, mid = art.backdrop(pal, int(self.level.id))
        surf.blit(sky, (ox, oy))
        pulse = min(1.0, self.pulse)
        # sun with a beat-driven halo
        r = 150
        sun = art.sun(pal, r)
        surf.blit(sun, (WIDTH * 0.7 - r + ox, 300 - r + oy))
        halo = int((r * (1.45 + 0.25 * pulse)) // 12 * 12)
        draw.glow(surf, (WIDTH * 0.7 + ox, 300 + oy), halo, pal["sun"], 0.25 + 0.3 * pulse)
        # parallax layers
        for layer, k, dy in ((far, 0.08, 40), (mid, 0.22, 14)):
            off = int(cur * k) % WIDTH
            y = BOT - layer.get_height() + dy + oy
            surf.blit(layer, (-off + ox, y))
            surf.blit(layer, (WIDTH - off + ox, y))
        # whole-scene beat tint
        a = pal["acc"]
        k = 0.05 * pulse
        if k > 0.004:
            surf.fill((int(a[0] * k), int(a[1] * k), int(a[2] * k)), (0, TOP, WIDTH, int(SPAN)), pygame.BLEND_ADD)

    # ------------------------------------------------------------------ world
    def _draw_world(self, surf, cur, ox, oy):
        run, tr, pal = self.run, self.tr, self.pal
        left = cur - PX - 160
        right = cur + (WIDTH - PX) + 160

        def sx(wx):
            return PX + wx - cur + ox

        # slabs with holes where gaps are
        for lane, y0, y1, top_edge in ((1, BOT, HEIGHT, True), (-1, 0, TOP, False)):
            holes = [(g.x0, g.x1) for g in tr.gaps if g.lane == lane and g.x1 > left and g.x0 < right]
            panel = art.panel(pal["ground"], WIDTH, y1 - y0, top_edge)
            xs = 0
            segs = []
            for h0, h1 in holes:
                a, b = int(sx(h0)), int(sx(h1))
                segs.append((xs, a))
                xs = b
            segs.append((xs, WIDTH))
            for a, b in segs:
                a, b = max(0, a), min(WIDTH, b)
                if b > a:
                    surf.blit(panel, (a + ox * 0, y0 + oy), (a, 0, b - a, y1 - y0))
            edge_y = (BOT if lane > 0 else TOP) + oy
            for a, b in segs:
                a, b = max(0, a), min(WIDTH, b)
                if b > a:
                    pygame.draw.line(surf, pal["acc"], (a, edge_y), (b, edge_y), 4)
                    pygame.draw.line(surf, _lite(pal["acc"], 0.55), (a, edge_y + lane), (b, edge_y + lane), 1)
            for h0, h1 in holes:
                a, b = int(sx(h0)), int(sx(h1))
                for x in (a, b):
                    pygame.draw.line(surf, pal["acc2"], (x, edge_y), (x, edge_y + 40 * lane), 3)
                void = pygame.Rect(a, y0 + oy, b - a, y1 - y0)
                tint = pygame.Surface((max(1, void.w), 36), pygame.SRCALPHA)
                tint.fill((*pal["acc2"], 40))
                surf.blit(tint, (void.x, edge_y if lane > 0 else edge_y - 36))
        # grid lines and beat ticks on the slabs
        spacing = 80
        off = int(cur) % spacing
        gc = _mix(pal["ground"], pal["acc"], 0.16)
        for i in range(WIDTH // spacing + 2):
            x = i * spacing - off + ox
            pygame.draw.line(surf, gc, (x, BOT + 6 + oy), (x - 24, HEIGHT), 1)
            pygame.draw.line(surf, gc, (x, 0), (x - 24, TOP - 6 + oy), 1)
        self._draw_eq(surf)
        # beat ticks on the lane surface: longer on the downbeat so the rhythm is visible
        b0 = int((cur - PX) / tr.bpx) - 1
        nb = int(WIDTH / tr.bpx) + 3
        edge = BOT if run.lane > 0 else TOP
        for b in range(max(0, b0), b0 + nb):
            x = PX + b * tr.bpx - cur + ox
            if -10 < x < WIDTH + 10:
                big = b % 4 == 0
                ln = 16 if big else 8
                col = pal["acc"] if big else _mix(pal["ground"], pal["acc"], 0.55)
                pygame.draw.line(surf, col, (x, edge + 6 * run.lane), (x, edge + (6 + ln) * run.lane), 3 if big else 2)
        # end line
        ex = sx(tr.end_x)
        if ex < WIDTH + 40:
            for i in range(0, int(SPAN), 24):
                pygame.draw.rect(surf, theme.WHITE if (i // 24) % 2 else pal["acc"], (ex, TOP + i + oy, 14, 12))
        # checkpoints
        if self.practice:
            fl = art.flag(pal["acc2"])
            for t in self.cps:
                x = sx(t * tr.speed)
                if -30 < x < WIDTH + 30:
                    surf.blit(fl, (x - 4, BOT - 36 + oy))
        # hazards
        i = bisect.bisect_left(self.hz_x0, left - 160)
        hz = tr.hazards
        while i < len(hz) and hz[i].x0 < right:
            z = hz[i]
            i += 1
            x = sx(z.x0)
            if z.kind == "spike":
                img = art.spike(pal["acc"], z.lane < 0)
                y = (BOT - img.get_height()) if z.lane > 0 else TOP
                surf.blit(img, (x, y + oy))
            elif z.kind == "wall":
                img = art.wall(pal["acc2"], int(z.x1 - z.x0), z.lane < 0)
                y = (BOT - img.get_height()) if z.lane > 0 else TOP
                surf.blit(img, (x, y + oy))
            else:
                img = art.gate(pal["acc2"], int(z.x1 - z.x0), z.lane < 0)
                y = TOP if z.lane > 0 else BOT - img.get_height()
                surf.blit(img, (x, y + oy))
        for p in tr.pads:
            if p.x1 > left and p.x0 < right:
                img = art.pad(pal["acc2"], int(p.x1 - p.x0), p.lane < 0)
                y = BOT - img.get_height() if p.lane > 0 else TOP
                bob = abs(math.sin(self.time * 8)) * 2
                surf.blit(img, (sx(p.x0), y + oy + (-bob if p.lane > 0 else bob)))
        for px, _lane in tr.portals:
            if left < px < right:
                img = art.portal(pal["acc2"])
                x = sx(px) - img.get_width() / 2
                surf.blit(img, (x, TOP + oy))
                for k in range(3):
                    u = ((self.time * 1.4 + k / 3) % 1.0)
                    yy = TOP + 30 + u * (SPAN - 60)
                    pygame.draw.polygon(surf, theme.WHITE, [(sx(px) - 9, yy), (sx(px), yy + 10 * (1 if _lane < 0 else -1)),
                                                            (sx(px) + 9, yy)], 2)

    def _draw_eq(self, surf):
        """Equaliser bars in the floor slab, driven by the beat envelope."""
        pal = self.pal
        t = self.time
        pulse = min(1.0, self.pulse)
        col = _mix(pal["ground"], pal["acc"], 0.32)
        n = 40
        bw = WIDTH // n
        for i in range(n):
            h = 10 + 26 * (0.5 + 0.5 * math.sin(i * 0.9 + t * 3.1)) * (0.45 + 0.55 * pulse) + 8 * math.sin(i * 0.35 + t)
            pygame.draw.rect(surf, col, (i * bw + 4, HEIGHT - h, bw - 8, h))

    # ------------------------------------------------------------------ player
    def _draw_player(self, surf, ox, oy):
        run, pal = self.run, self.pal
        if not run.alive:
            return
        top, bottom = run.screen_rect()
        cube = art.cube(pal["acc"])
        if run.sliding:
            body = pygame.transform.smoothscale(cube, (68, 36))
            rect = body.get_rect(midbottom=(PX + ox, bottom + oy + 6)) if run.lane > 0 else body.get_rect(
                midtop=(PX + ox, top + oy - 6))
            surf.blit(body, rect)
            return
        ang = self.vis_ang
        img = pygame.transform.rotozoom(cube, ang, 1.0)
        if run.lane < 0:
            img = pygame.transform.flip(img, False, True)
        cy = bottom - RUN_H / 2 if run.lane > 0 else top + RUN_H / 2
        surf.blit(img, img.get_rect(center=(PX + ox, cy + oy)))

    # ------------------------------------------------------------------ HUD
    def _draw_hud(self, surf):
        run, tr, pal = self.run, self.tr, self.pal
        pct = clamp(run.x / tr.end_x)
        # progress bar
        bar = pygame.Rect(150, 26, WIDTH - 300, 12)
        draw.round_rect(surf, bar, (0, 0, 0, 120), 6)
        if pct > 0:
            fill = pygame.Rect(bar.x, bar.y, max(8, int(bar.w * pct)), bar.h)
            draw.round_rect(surf, fill, pal["acc"], 6)
        if self.practice:
            for t in self.cps:
                x = bar.x + bar.w * clamp(t * tr.speed / tr.end_x)
                pygame.draw.rect(surf, theme.WHITE, (x - 1, bar.y - 5, 3, bar.h + 10))
        draw_vtext(surf, f"{int(pct * 100)}%", (bar.right + 16, bar.centery), 20, theme.TEXT, anchor="midleft", weight=1.1)
        label = "PRACTICE" if self.practice else f"ATTEMPT {int(self.data['attempts'].get(self.level.id, self.attempt))}"
        draw_vtext(surf, label, (24, bar.centery), 15, theme.TEXT, anchor="midleft", weight=1.0)
        # four beat lamps
        cur = int(self.beat) % 4
        for i in range(4):
            on = i == cur
            r = pygame.Rect(0, 0, 18 if on else 12, 18 if on else 12)
            r.center = (WIDTH // 2 - 45 + i * 30, 76)
            pygame.draw.rect(surf, pal["acc"] if on else _mix(pal["ground"], pal["acc"], 0.4), r, border_radius=4)
        best = self.data["best"].get(self.level.id, 0)
        txt = f"{self.level.name.upper()}   {int(tr.bpm)} BPM"
        draw_vtext(surf, txt, (24, 76), 14, theme.TEXT_DIM, anchor="midleft", weight=1.0)
        if not self.practice:
            draw_vtext(surf, f"BEST {int(best)}%", (WIDTH - 24, 76), 14, theme.TEXT_DIM, anchor="midright", weight=1.0)
        else:
            draw_vtext(surf, "C: CHECKPOINT   X: REMOVE", (WIDTH - 24, 76), 14, theme.TEXT_DIM, anchor="midright", weight=1.0)
        # title card and first-run hint
        if self.banner > 0:
            a = int(255 * clamp(min(self.banner * 2.5, (2.6 - self.banner) * 4)))
            draw_vtext(surf, self.level.name.upper(), (WIDTH // 2, 250), 54, theme.WHITE, anchor="center", weight=1.2,
                       glow=pal["acc"], glow_strength=0.6, alpha=a)
            draw_vtext(surf, f"{int(tr.bpm)} BPM", (WIDTH // 2, 300), 18, theme.TEXT_DIM, anchor="center", alpha=a)
        if self.shown_hint > 0 and self.state == "run":
            a = int(255 * clamp(self.shown_hint))
            touch = self.input.last_device in ("touch", "mouse")
            msg = "TAP / CLICK TO JUMP  -  HOLD FOR HEIGHT" if touch else "SPACE / UP TO JUMP  -  HOLD FOR HEIGHT  -  DOWN TO SLIDE"
            w = measure(msg, 16, 1.0) + 48
            rect = pygame.Rect(0, 0, w, 46)
            rect.center = (WIDTH // 2, 380)
            draw.round_rect(surf, rect, (8, 10, 22, int(200 * a / 255)), 23, 1, (*theme.BORDER, a))
            draw_vtext(surf, msg, rect.center, 16, theme.TEXT, anchor="center", weight=1.0, alpha=a)
        # pointer controls
        if self.input.last_device in ("mouse", "touch"):
            self._draw_buttons(surf)
        if self.state == "dead":
            a = int(255 * clamp(self.dead_t * 4))
            draw_vtext(surf, f"{int(clamp(run.x / tr.end_x) * 100)}%", (WIDTH // 2, 300), 56, theme.WHITE, anchor="center",
                       weight=1.2, alpha=a, glow=pal["acc"], glow_strength=0.5)
            draw_vtext(surf, "JUMP TO RETRY", (WIDTH // 2, 352), 16, theme.TEXT_DIM, anchor="center", alpha=a)

    def _draw_buttons(self, surf):
        pal = self.pal
        held = self.input.mouse_down(1) and SLIDE_BTN.collidepoint(self.input.mouse_pos)
        draw.round_rect(surf, SLIDE_BTN, (255, 255, 255, 60 if held else 28), 18, 2, (*pal["acc2"], 220))
        icons.draw_icon(surf, "down", (SLIDE_BTN.centerx, SLIDE_BTN.y + 34), 30, theme.WHITE)
        draw_vtext(surf, "SLIDE", (SLIDE_BTN.centerx, SLIDE_BTN.bottom - 24), 15, theme.TEXT, anchor="center", weight=1.0)
        if self.practice:
            draw.round_rect(surf, CP_BTN, (255, 255, 255, 28), 18, 2, (*pal["acc"], 220))
            icons.draw_icon(surf, "flag", (CP_BTN.centerx, CP_BTN.y + 34), 30, theme.WHITE)
            draw_vtext(surf, "CHECKPOINT", (CP_BTN.centerx, CP_BTN.bottom - 24), 15, theme.TEXT, anchor="center", weight=1.0)

    # ------------------------------------------------------------------ select screen drawing
    def _draw_select(self, surf):
        lv0 = levels.LEVELS[self.sel]
        pal = lv0.palette
        sky = draw.vgradient((WIDTH, HEIGHT), pal["top"], pal["bot"])
        surf.blit(sky, (0, 0))
        t = self.time
        bpm_phase = (t * lv0.bpm / 60.0) % 1.0
        pulse = math.exp(-bpm_phase * 4.0)
        draw.glow(surf, (WIDTH * 0.84, 120), int(170 + 20 * pulse) // 10 * 10, pal["sun"], 0.3 + 0.25 * pulse)
        draw_vtext(surf, "PULSE RUNNER", (ROW.x, 62), 40, theme.WHITE, anchor="midleft", weight=1.2, glow=pal["acc"],
                   glow_strength=0.5)
        sub = ("PRACTICE - AUTOMATIC CHECKPOINTS, NO RECORDS" if self.practice
               else "RUN TO THE BEAT - YOUR BEST PERCENT IS SAVED")
        draw_vtext(surf, sub, (ROW.x, 104), 14, theme.TEXT_DIM, anchor="midleft", weight=1.0)
        for i, lv in enumerate(levels.LEVELS):
            self._draw_row(surf, i, lv, i == self.sel)
        hint = ("UP / DOWN CHOOSE   ENTER PLAY   C ADDS A CHECKPOINT IN A RUN" if self.practice
                else "UP / DOWN CHOOSE   ENTER OR CLICK TO PLAY")
        draw_vtext(surf, hint, (WIDTH // 2, HEIGHT - 28), 13, theme.TEXT_FAINT, anchor="center")

    def _draw_row(self, surf, i, lv, sel):
        r = _rect_for(i)
        pal = lv.palette
        t = self.time
        phase = (t * lv.bpm / 60.0) % 1.0
        pulse = math.exp(-phase * 4.0) if sel else 0.0
        fill = (14, 18, 36, 230) if not sel else (24, 30, 58, 245)
        draw.round_rect(surf, r.inflate(int(6 * pulse), int(6 * pulse)), fill, 18, 3 if sel else 1,
                        pal["acc"] if sel else (*theme.BORDER, 200))
        # number badge
        cx, cy = r.x + 48, r.centery
        pygame.draw.circle(surf, pal["acc"], (cx, cy), 28, 0 if sel else 3)
        draw_vtext(surf, lv.id, (cx, cy), 28, theme.TEXT_DARK if sel else theme.TEXT, anchor="center", weight=1.2)
        draw_vtext(surf, lv.name.upper(), (r.x + 100, r.y + 28), 24, theme.WHITE, anchor="midleft", weight=1.1)
        draw_text(surf, lv.blurb, (r.x + 100, r.y + 60), 15, theme.TEXT_DIM, max_width=520)
        # tempo and difficulty
        draw_vtext(surf, f"{int(lv.bpm)} BPM", (r.x + 610, r.y + 28), 16, theme.TEXT, anchor="midleft", weight=1.0)
        for k in range(5):
            pr = pygame.Rect(r.x + 610 + k * 17, r.y + 52, 12, 12)
            pygame.draw.rect(surf, pal["acc"] if k < lv.diff else (60, 66, 96), pr, border_radius=3)
        draw_vtext(surf, DIFF_WORD[lv.diff].upper(), (r.x + 610 + 5 * 17 + 8, r.y + 58), 12, theme.TEXT_DIM, anchor="midleft")
        # best and attempts
        best = float(self.data["best"].get(lv.id, 0))
        done = bool(self.data["done"].get(lv.id))
        bar = pygame.Rect(r.right - 230, r.y + 30, 180, 12)
        draw.round_rect(surf, bar, (0, 0, 0, 120), 6)
        if best > 0:
            draw.round_rect(surf, pygame.Rect(bar.x, bar.y, max(8, int(bar.w * best / 100)), bar.h), pal["acc"], 6)
        draw_vtext(surf, f"{int(best)}%", (bar.right + 12, bar.centery), 15, theme.TEXT, anchor="midleft", weight=1.0)
        att = int(self.data["attempts"].get(lv.id, 0))
        draw_text(surf, f"{att} attempts" if att != 1 else "1 attempt", (bar.x, r.y + 62), 14, theme.TEXT_DIM)
        if done:
            icons.draw_icon(surf, "check", (r.right - 30, r.y + 24), 24, theme.GREEN)
        # mini equaliser on the selected row
        if sel:
            for k in range(8):
                h = 6 + 18 * (0.5 + 0.5 * math.sin(k * 1.3 + t * lv.bpm / 60.0 * math.pi)) * (0.4 + 0.6 * pulse)
                pygame.draw.rect(surf, pal["acc2"], (r.right - 112 + k * 11, r.bottom - 14 - h, 7, h))


def _mix(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def _lite(c, k):
    return _mix(c, (255, 255, 255), k)


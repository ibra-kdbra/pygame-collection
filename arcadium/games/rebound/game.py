"""Rebound: a rubber-ball platformer with a campaign and a level editor."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tilemap import SOLID, LevelError, TileMap
from ...core.tween import clamp
from ...gfx import draw, icons, theme
from ...gfx.text import draw_text, draw_vtext, fit_vtext, text_width
from ...ui import hud
from ...ui.tile_editor import PaletteItem, SlotPicker, TileEditor
from ..base import GameScene
from . import art
from .controls import TouchControls, hint_for
from .levels import LEVELS
from .screens import LevelSelect
from .tiles import (ENTITY_CHARS, ENTITY_TYPES, KINDS, LEGEND, MINIMAP_COLORS, MINIMAP_ENTITIES, T_GRASS, T_LEDGE, T_SPIKE,
                    T_STONE, T_WATER, THEME_ORDER, TILE, TILE_IDS, make_drawer, theme_of)
from .world import STEP, World

LIVES = 3
RED = theme.RED
GOLD = theme.AMBER
CYAN = theme.CYAN


def build_campaign_map(rows) -> TileMap:
    return TileMap.from_ascii(rows, LEGEND, ENTITY_CHARS, tile=TILE, kinds=KINDS)


def load_level(data):
    """Turn stored JSON into a map, or None when it is not a valid level."""
    if not data:
        return None
    try:
        return TileMap.from_dict(data, tile=TILE, kinds=KINDS, allowed_tiles=set(TILE_IDS),
                                 allowed_entities=set(ENTITY_TYPES))
    except LevelError:
        return None


def check_level(m: TileMap):
    """Editor validation: returns a message, or None when the level can be played."""
    starts, exits = m.find("start"), m.find("exit")
    if len(starts) != 1:
        return "Place exactly one start point"
    if len(exits) != 1:
        return "Place exactly one exit gate"
    for e in starts + exits:
        if m.kind_at(e["c"], e["r"]) == SOLID:
            return "The start and exit need open space"
    return None


def load_playable(data):
    m = load_level(data)
    return m if m is not None and check_level(m) is None else None


def new_template() -> TileMap:
    """A fresh 40 x 18 map with a floor, a start and an exit."""
    m = TileMap(40, 18, TILE, KINDS)
    for c in range(40):
        m.set(c, 15, T_GRASS)
        m.set(c, 16, T_GRASS)
        m.set(c, 17, T_STONE)
    m.place_entity("start", 3, 14, unique=True)
    m.place_entity("exit", 36, 14, unique=True)
    return m


def fmt_time(t: float) -> str:
    m, s = divmod(max(0.0, t), 60)
    return f"{int(m)}:{s:04.1f}"


class Rebound(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.screen = "select"
        self.touch = TouchControls()
        self.bgs: dict = {}
        self.world: World | None = None
        self.tm: TileMap | None = None
        self.level_ctx: dict | None = None
        self.kind = "campaign"
        self.select = None
        self.picker = None
        self.editor = None
        self.slot = None
        self.banner = None
        self.ball_art = art.ball_sprite()
        self._setup_audio()
        self._reset_play_state()
        if mode == "Create":
            self.open_slots(True)
        elif mode == "My Levels":
            self.open_slots(False)
        else:
            self.open_select()

    # ------------------------------------------------------------------ setup
    def _setup_audio(self):
        a = self.audio
        a.define("rb_ring", wave="bell", freq=1318, duration=0.5, attack=0.002, decay=0.4, sustain=0.0, release=0.1,
                 volume=0.4, arp=((0.08, 1.5),))
        a.define("rb_spring", wave="triangle", freq=170, freq_end=820, duration=0.28, attack=0.004, decay=0.1,
                 sustain=0.4, release=0.1, volume=0.42, vibrato=0.4, vibrato_rate=16)
        a.define("rb_flag", wave="square", freq=660, duration=0.32, attack=0.003, decay=0.08, sustain=0.5, release=0.1,
                 volume=0.2, duty=0.25, arp=((0.08, 1.26), (0.16, 1.5)))
        a.define("rb_gate", wave="saw", freq=240, freq_end=960, duration=0.5, attack=0.01, decay=0.2, sustain=0.4,
                 release=0.2, volume=0.22, vibrato=0.3, vibrato_rate=10, arp=((0.2, 1.5), (0.32, 2.0)))
        a.define("rb_pop", wave="sine", freq=700, freq_end=1500, duration=0.08, attack=0.001, decay=0.05, sustain=0.2,
                 release=0.03, volume=0.3)
        a.warm("jump", "land", "bounce", "rb_ring", "rb_spring", "coin")

    def _reset_play_state(self):
        self.state = "play"
        self.state_t = 0.0
        self.acc = 0.0
        self.started = False
        self.intro_t = 0.0
        self.lives = LIVES
        self.deaths = 0
        self.elapsed = 0.0
        self.sq = 0.0
        self.sqv = 0.0
        self.sqh = 0.0
        self.sqhv = 0.0
        self.trail: list = []
        self.trail_t = 0.0
        self.lead = 0.0
        self.ylead = 0.0
        self.cam_x = self.cam_y = 0.0
        self.ring_pulse = 0.0
        self.gem_pulse = 0.0
        self.gem_chain = 0.0
        self.gem_streak = 0
        self.water_runs: list = []
        self.finish_pos = (0.0, 0.0)
        self.win_t = 0.0
        self.dust = (200, 180, 150)
        self.test_banner_cd = 0.0

    # ------------------------------------------------------------------ screens: campaign select
    def open_select(self):
        self.screen = "select"
        self.world = None
        maps = [build_campaign_map(lv["rows"]) for lv in LEVELS]
        stats = self.data.get("stats")
        self.select = LevelSelect(self.app, LEVELS, maps, self.unlocked(), stats if isinstance(stats, dict) else {},
                                  self.start_campaign, self.info.color)

    def unlocked(self) -> int:
        v = self.data.get("unlocked")
        if isinstance(v, int) and not isinstance(v, bool):
            return max(1, min(len(LEVELS), v))
        return 1

    def start_campaign(self, index: int):
        lv = LEVELS[index]
        self.begin_level(kind="campaign", tm=build_campaign_map(lv["rows"]), theme_name=lv["theme"], name=lv["name"],
                         number=index + 1, hint=lv["hint"], par=lv["par"], index=index)

    # ------------------------------------------------------------------ screens: slots and editor
    def _store(self) -> dict:
        store = self.data.get("levels")
        if not isinstance(store, dict):
            store = self.data["levels"] = {}
        return store

    def open_slots(self, create: bool):
        self.editor = None
        self.screen = "slots"
        self.creating = create
        self.picker = SlotPicker(
            self.app, self._store(), load_level if create else load_playable, self.on_slot,
            title="Create" if create else "My levels",
            subtitle="Pick a slot to build a level" if create else "Play the levels you made",
            action="Edit" if create else "Play", accent=self.info.color, colors=MINIMAP_COLORS,
            entity_colors=MINIMAP_ENTITIES, allow_empty=create, share_id=self.info.id, share_title=self.info.title)

    def on_slot(self, slot: str, tm):
        self.slot = slot
        if self.creating:
            self.open_editor(slot, tm if tm is not None else new_template())
        else:
            self.begin_level(kind="custom", tm=tm, theme_name=self.slot_theme(slot), name=f"Slot {slot[-1]}",
                             number=None, hint="Your own level. Good luck!", par=0, slot=slot)

    @staticmethod
    def slot_theme(slot: str) -> str:
        try:
            return THEME_ORDER[(int(slot[-1]) - 1) % len(THEME_ORDER)]
        except ValueError:
            return "meadow"

    def open_editor(self, slot: str, tm: TileMap):
        self.screen = "editor"
        theme_name = self.slot_theme(slot)
        self.edit_theme = theme_name
        tm.set_drawer(make_drawer(theme_name, False))
        palette = [
            PaletteItem("Grass block", tile=T_GRASS), PaletteItem("Stone block", tile=T_STONE),
            PaletteItem("One-way ledge", tile=T_LEDGE), PaletteItem("Spikes", tile=T_SPIKE),
            PaletteItem("Water", tile=T_WATER),
            PaletteItem("Start", entity="start", unique=True), PaletteItem("Exit gate", entity="exit", unique=True),
            PaletteItem("Ring", entity="ring"), PaletteItem("Gem", entity="gem"),
            PaletteItem("Checkpoint", entity="checkpoint"), PaletteItem("Spring", entity="spring"),
            PaletteItem("Rolling mine", entity="mine"), PaletteItem("Vertical mine", entity="mine_v"),
        ]
        self.editor = TileEditor(self.app, tm, palette, title=f"Slot {slot[-1]}", accent=self.info.color,
                                 on_test=self.start_test, on_change=self.autosave, draw_entity=self.draw_icon,
                                 validate=check_level, background=self.editor_bg)

    def autosave(self, m: TileMap):
        if self.slot:
            self._store()[self.slot] = m.to_dict()
            self.save()

    @staticmethod
    def draw_icon(surf, kind, rect):
        surf.blit(art.entity_icon(kind, max(8, rect.w)), rect.topleft)

    def editor_bg(self, target, rect, cam):
        top, bot = theme_of(self.edit_theme)["sky"]
        target.blit(draw.vgradient(rect.size, top, bot), rect.topleft)

    def start_test(self, m: TileMap):
        copy = load_level(m.to_dict())
        if copy is None:
            self.app.toasts.show("This level could not be tested", theme.AMBER, "info")
            return
        self.begin_level(kind="test", tm=copy, theme_name=self.edit_theme, name="Your level", number=None,
                         hint="Testing your level. Esc returns to the editor.", par=0)

    def return_to_editor(self, text: str, color=theme.GREEN):
        self.screen = "editor"
        self.world = None
        self.over = False
        self._results = None
        self.particles.clear()
        self.banner = (text, color, 3.2)

    def back_to_slots(self):
        if self.editor:
            self.editor.flush()
        self.open_slots(self.creating)

    # ------------------------------------------------------------------ level lifecycle
    def begin_level(self, kind, tm, theme_name, name, number, hint, par, index=None, slot=None):
        self.level_ctx = dict(kind=kind, tm=tm, theme_name=theme_name, name=name, number=number, hint=hint, par=par,
                              index=index, slot=slot)
        self.kind = kind
        self.screen = "play"
        self.over = False
        self._results = None
        self.particles.clear()
        self.floaters.items.clear()
        self.flash.alpha = 0.0
        self.shake.trauma = 0.0
        self._reset_play_state()
        self.tm = tm
        self.theme_name = theme_name
        self.pal = theme_of(theme_name)
        d = self.pal["dirt"]
        self.dust = theme.mix(d, (255, 255, 255), 0.45)
        tm.set_drawer(make_drawer(theme_name, True))
        self.world = World(tm)
        self.level_name, self.level_number, self.level_hint, self.par, self.index = name, number, hint, par, index
        self.bg = self.bgs.get(theme_name) or self.bgs.setdefault(theme_name, art.Background(theme_name))
        self._build_water()
        self.total_rings = len(self.world.rings)
        self.total_gems = len(self.world.gems)
        b = self.world.ball
        self.cam_x, self.cam_y = self._cam_goal(b.cx, b.cy, 0.0, 0.0)
        self._prewarm()
        self.score = 0

    def _prewarm(self):
        """Render every map chunk now so scrolling never hitches."""
        self.tm.prewarm()

    def pause_actions(self):
        if self.screen != "play" or not self.level_ctx:
            return []
        if self.level_ctx["kind"] == "campaign":
            return [("Level select", "grid", self.open_select)]
        if self.level_ctx["kind"] == "custom":
            return [("My levels", "grid", lambda: self.open_slots(False))]
        return []

    def restart(self):
        if self.screen == "play" and self.level_ctx:
            self.begin_level(**self.level_ctx)
            return
        super().restart()

    def _build_water(self):
        tm = self.tm
        cells = {}
        for r in range(tm.rows):
            depth = 0
            for c in range(tm.cols):
                if tm.grid[r][c] == T_WATER:
                    surface = r == 0 or tm.grid[r - 1][c] != T_WATER
                    d = 0
                    rr = r - 1
                    while rr >= 0 and tm.grid[rr][c] == T_WATER and d < 4:
                        d += 1
                        rr -= 1
                    cells[(c, r)] = (surface, d)
                    depth += 1
        runs = []
        for r in range(tm.rows):
            c = 0
            while c < tm.cols:
                info = cells.get((c, r))
                if info is None:
                    c += 1
                    continue
                c0 = c
                while cells.get((c + 1, r)) == info:
                    c += 1
                runs.append((c0, c, r, info[0], info[1]))
                c += 1
        self.water_runs = runs

    # ------------------------------------------------------------------ hooks
    def handle(self, event):
        self.touch.handle(event)

    def on_pause_request(self) -> bool:
        if self.screen == "play" and self.kind == "test":
            self.return_to_editor("Test stopped", theme.AMBER)
            return True
        return False

    # ------------------------------------------------------------------ update
    def update(self, dt):
        super().update(dt)
        if self.banner:
            text, color, left = self.banner
            left -= dt
            self.banner = (text, color, left) if left > 0 else None
        inp = self.input
        if self.screen == "select":
            self.select.update(dt)
        elif self.screen == "slots":
            self.picker.update(dt)
        elif self.screen == "editor":
            self.editor.update(dt)
            if inp.pressed("back") or self._chip_clicked():
                self.back_to_slots()
        elif self.screen == "play":
            if self.frozen:
                return
            if self.kind != "test" and inp.pressed("back") and not self.over:
                if self.kind == "campaign":
                    self.open_select()
                else:
                    self.open_slots(False)
                return
            self.update_play(dt)

    def _chip_clicked(self) -> bool:
        inp = self.input
        return inp.clicked(1) and CHIP.collidepoint(inp.mouse_pos)

    def ball_screen(self):
        b = self.world.ball
        return b.cx - self.cam_x, b.cy - self.cam_y

    def update_play(self, dt):
        w = self.world
        inp = self.input
        self.intro_t += dt
        if self.touch.update(inp, dt, self.ball_screen()) and not self.over:
            self.app.auto_pause()
            return
        ctl = w.ctl
        playing = self.state == "play" and not self.over
        if playing:
            kx = inp.axis()[0]
            move = kx if abs(kx) > 0.05 else self.touch.move
            jump_held = inp.held("up") or inp.held("action") or self.touch.jump_held
            jump_edge = inp.pressed("up") or inp.pressed("action") or self.touch.jump_edge
            if not self.started and (abs(move) > 0.05 or jump_edge):
                self.started = True
            ctl.move, ctl.jump_held, ctl.down = move, jump_held, inp.held("down")
            if jump_edge:
                ctl.jump_edge = True
            self.elapsed += dt if self.started else 0.0
        else:
            ctl.move, ctl.jump_held, ctl.down, ctl.jump_edge = 0.0, False, False, False
        self.acc = min(self.acc + dt, 0.1)
        while self.acc >= STEP:
            w.step(ctl, STEP)
            self.acc -= STEP
        self.process_events(w.drain())
        self.update_state(dt)
        self.update_visuals(dt)

    def update_state(self, dt):
        w = self.world
        if self.state == "dying":
            self.state_t += dt
            if self.state_t > 0.8:
                if self.lives <= 0:
                    self.out_of_lives()
                else:
                    w.respawn()
                    self.state, self.state_t = "reform", 0.0
                    b = w.ball
                    self.reform_burst(b.cx, b.cy)
                    self.audio.play("rb_pop", 0.6, pitch=0.8)
                    self.trail.clear()
        elif self.state == "reform":
            self.state_t += dt
            if self.state_t > 0.55:
                self.state = "play"
        elif self.state == "win":
            self.win_t += dt
            if self.win_t > 1.0 and not self.over:
                self.complete_level()

    # ------------------------------------------------------------------ events
    def px(self, n: int) -> int:
        return max(1, n // 2) if self.reduced_motion else n

    def process_events(self, events):
        for ev in events:
            kind = ev[0]
            fn = getattr(self, "ev_" + kind, None)
            if fn:
                fn(*ev[1:])

    def puff(self, x, y, n, power=1.0):
        self.particles.emit(x, y, self.px(n), color=self.dust, speed=(30 * power, 120 * power), angle=(190, 350),
                            life=(0.25, 0.5), size=(2.0, 4.5), end_size=0.2, gravity=120, drag=3.0, spread=6)

    def ev_jump(self, x, y, boosted):
        self.sq, self.sqv = -0.24, 0.0
        self.audio.play("jump", 0.45, pitch=1.18 if boosted else 1.0, cooldown=0.05)
        self.puff(x, y, 7 if boosted else 4)
        if boosted:
            self.particles.emit(x, y, self.px(8), color=GOLD, speed=(60, 200), angle=(200, 340), life=(0.2, 0.4),
                                size=(1.5, 3), kind="spark", glow=True)

    def ev_land(self, x, y, impact):
        self.sq, self.sqv = min(0.42, impact / 1900), 0.0
        self.audio.play("land", min(1.0, 0.25 + impact / 1100), pitch=0.9 + min(0.3, impact / 3000), cooldown=0.06)
        self.puff(x, y, int(3 + impact / 140), min(1.8, impact / 600))
        if impact > 760:
            self.shake.add(0.1)

    def ev_bounce(self, x, y, impact):
        self.audio.play("bounce", min(0.8, impact / 1000), pitch=0.8 + impact / 3000, cooldown=0.06)

    def ev_wall(self, x, y, speed):
        self.sqh, self.sqhv = min(0.3, speed / 1500), 0.0
        self.audio.play("tick", 0.5, pitch=0.6, cooldown=0.05)

    def ev_bonk(self, x, y, speed):
        self.sq, self.sqv = 0.18, 0.0
        self.audio.play("hit", 0.25, pitch=1.4, cooldown=0.1)
        self.puff(x, y, 4)

    def ev_splash(self, x, y, speed, entering):
        self.audio.play("splash", min(0.8, 0.25 + speed / 900), pitch=1.1 if entering else 1.3, cooldown=0.1)
        water = self.pal["water"]
        n = int(6 + min(speed, 800) / 60)
        self.particles.emit(x, y, self.px(n), colors=[theme.shade(water, 1.6), (255, 255, 255)], speed=(60, 240),
                            angle=(235, 305), life=(0.3, 0.6), size=(1.5, 3.5), gravity=700, drag=1.2)

    def ev_swim(self, x, y):
        self.audio.play("rb_pop", 0.5, pitch=1.0, cooldown=0.08)
        self.particles.emit(x, y + 10, self.px(5), color=(220, 245, 255), speed=(20, 80), angle=(240, 300),
                            life=(0.4, 0.8), size=(1.5, 3), gravity=-60, drag=1.0)

    def ev_leap(self, x, y):
        self.sq, self.sqv = -0.26, 0.0
        self.audio.play("whoosh", 0.35, pitch=1.2, cooldown=0.1)
        self.ev_splash(x, y, 500, False)

    def ev_ring(self, rg, count):
        self.ring_pulse = 1.0
        self.audio.play("rb_ring", 0.9, pitch=1.0 + 0.06 * min(count - 1, 10))
        self.particles.emit(rg.x, rg.y, 1, color=GOLD, kind="ring", size=(15, 15), life=(0.5, 0.5), speed=(0, 0), drag=0,
                            glow=True)
        self.particles.emit(rg.x, rg.y, self.px(10), colors=[GOLD, (255, 240, 170), theme.WHITE], speed=(80, 260),
                            life=(0.35, 0.8), size=(2, 4), drag=3, glow=True)
        self.particles.sparks(rg.x, rg.y, GOLD, self.px(5), direction=270, spread=180)
        left = self.total_rings - count
        self.floaters.add(rg.x, rg.y - 24, f"{count}/{self.total_rings}" if left else "All rings", GOLD, 18, 0.9, 40)

    def ev_gate_open(self):
        w = self.world
        if self.kind == "campaign":
            self.unlock("gate_open")
        self.audio.play("rb_gate", 0.9)
        self.flash.trigger((120, 255, 200), 0.22)
        if w.exit:
            ex, ey = w.exit
            self.particles.emit(ex, ey, self.px(16), colors=[theme.GREEN, theme.WHITE, theme.TEAL], speed=(80, 300),
                                life=(0.4, 0.9), size=(2, 5), drag=2.5, glow=True)
            self.floaters.add(ex, ey - 56, "Gate open", theme.GREEN, 20, 1.4, 30)

    def ev_gem(self, g):
        self.gem_pulse = 1.0
        self.gem_streak = self.gem_streak + 1 if self.gem_chain > 0 else 0
        self.gem_chain = 1.6
        self.score = self.world.gems_got * 10
        self.audio.play("coin", 0.55, pitch=1.0 + 0.07 * min(self.gem_streak, 8), cooldown=0.02)
        col = art.GEM_COLORS[g.hue % 3]
        self.particles.emit(g.x, g.y, self.px(7), colors=[col, theme.WHITE], speed=(60, 200), life=(0.3, 0.6),
                            size=(2, 4), drag=3, glow=True)
        self.floaters.add(g.x, g.y - 18, "+10", col, 16, 0.7, 36)

    def ev_checkpoint(self, cp):
        self.audio.play("rb_flag", 0.7)
        self.floaters.add(cp.x, cp.y - 56, "Checkpoint", theme.PINK, 16, 1.2, 30)
        self.particles.emit(cp.x + 8, cp.y - 34, self.px(10), colors=[theme.PINK, GOLD, theme.WHITE], speed=(60, 220),
                            angle=(200, 340), life=(0.4, 0.8), size=(2, 4), gravity=200, drag=2, glow=True)

    def ev_spring(self, sp):
        self.sq, self.sqv = -0.34, 0.0
        self.audio.play("rb_spring", 0.9)
        self.puff(sp.x, sp.y, 8, 1.4)
        self.particles.emit(sp.x, sp.y - 6, self.px(10), color=(255, 190, 90), speed=(80, 260), angle=(240, 300),
                            life=(0.2, 0.45), size=(1.5, 3), kind="spark", glow=True)

    def ev_locked(self):
        w = self.world
        self.audio.play("error", 0.5)
        left = w.rings_left
        self.floaters.add(w.exit[0], w.exit[1] - 56, f"{left} RING{'S' if left != 1 else ''} LEFT", GOLD, 18, 1.3, 30)

    def ev_exit(self):
        w = self.world
        self.state, self.win_t = "win", 0.0
        self.finish_pos = (w.ball.cx, w.ball.cy)
        self.audio.play("powerup", 0.8)
        self.flash.trigger((200, 255, 230), 0.25)
        ex, ey = w.exit
        self.particles.emit(ex, ey, self.px(26), colors=theme.VIBRANT, speed=(120, 420), angle=(200, 340), life=(0.8, 1.6),
                            size=(3, 6), gravity=520, drag=1.0, kind="square", spin=(-500, 500))

    def ev_die(self, cause, x, y):
        self.state, self.state_t = "dying", 0.0
        self.lives -= 1
        self.deaths += 1
        self.hitstop(0.08)
        self.shake.add(0.75)
        self.flash.trigger((255, 80, 90), 0.22)
        self.audio.play("hurt", 0.6)
        self.audio.play("explode", 0.35, pitch=1.2)
        red = art.BALL_RED
        self.particles.emit(x, y, self.px(22), colors=[red, (255, 150, 140), theme.WHITE], speed=(100, 420),
                            life=(0.4, 0.9), size=(2, 5), drag=2.2, glow=True)
        self.particles.emit(x, y, self.px(8), color=red, speed=(80, 300), life=(0.6, 1.2), size=(3, 5), gravity=700,
                            drag=0.8, kind="square", spin=(-600, 600))
        self.particles.emit(x, y, 1, color=red, kind="ring", size=(18, 18), life=(0.45, 0.45), speed=(0, 0), drag=0)
        self.trail.clear()

    def reform_burst(self, x, y):
        n = self.px(12)
        for k in range(n):
            a = k * math.tau / n + random.uniform(-0.2, 0.2)
            sx, sy = x + math.cos(a) * 64, y + math.sin(a) * 64
            self.particles.emit(sx, sy, 1, color=(255, 150, 140), angle=(math.degrees(a) + 180,) * 2, speed=(115, 115),
                                life=(0.55, 0.55), size=(2, 4), drag=0, glow=True)

    # ------------------------------------------------------------------ ending a level
    def out_of_lives(self):
        if self.kind == "test":
            self.return_to_editor("Out of lives. Adjust the level and try again", theme.AMBER)
            return
        self.game_over(self.world.gems_got * 10, won=False, title="Out of lives", subtitle=self.level_name,
                       stats=self.stats_rows(), submit=False)

    def stats_rows(self, bonus=None):
        rows = [("Time", fmt_time(self.elapsed)), ("Gems", f"{self.world.gems_got}/{self.total_gems}"),
                ("Deaths", str(self.deaths))]
        if bonus is not None:
            rows.append(("Time bonus", str(bonus)))
        return rows

    def complete_level(self):
        w = self.world
        # levels built in the editor only earn the one trophy for building; the rest are campaign-only
        if self.kind in ("test", "custom"):
            self.unlock("home_grown")
        if self.kind == "test":
            self.return_to_editor(f"Level cleared in {fmt_time(self.elapsed)}", theme.GREEN)
            return
        bonus = int(max(0.0, self.par - self.elapsed) * 3) if self.par else 0
        score = w.gems_got * 10 + bonus
        self.score = score
        campaign = self.kind == "campaign"
        next_action = next_label = None
        subtitle = self.level_name
        if campaign:
            self.record_campaign(score)
            if self.total_gems and w.gems_got >= self.total_gems:
                self.unlock("every_gem")
            if self.deaths == 0 and self.index >= 3:
                self.unlock("no_deaths")
            if self.index + 1 >= len(LEVELS):
                self.unlock("campaign_done")
            if self.index + 1 < len(LEVELS):
                nxt = self.index + 1
                next_action, next_label = (lambda: self.start_campaign(nxt)), "Next level"
            else:
                subtitle = "Campaign complete!"
        else:
            next_action, next_label = (lambda: self.open_slots(False)), "My levels"
        self.game_over(score, won=True, title="Level cleared", subtitle=subtitle, stats=self.stats_rows(bonus),
                       next_action=next_action, next_label=next_label or "Next", submit=campaign)

    def record_campaign(self, score):
        i = self.index
        self.data["unlocked"] = max(self.unlocked(), min(len(LEVELS), i + 2))
        stats = self.data.get("stats")
        if not isinstance(stats, dict):
            stats = self.data["stats"] = {}
        old = stats.get(str(i))
        if not isinstance(old, dict) or score >= old.get("score", 0):
            stats[str(i)] = dict(score=score, time=round(self.elapsed, 2), gems=self.world.gems_got,
                                 gems_total=self.total_gems)
        self.save()

    # ------------------------------------------------------------------ visuals
    def update_visuals(self, dt):
        w = self.world
        b = w.ball
        for _ in range(2):
            h = dt / 2
            target = -min(0.18, abs(b.vy) / 4800) if (not b.on_ground and self.state == "play") else 0.0
            self.sqv += (520 * (target - self.sq) - 24 * self.sqv) * h
            self.sq += self.sqv * h
            self.sqhv += (520 * (0 - self.sqh) - 24 * self.sqhv) * h
            self.sqh += self.sqhv * h
        self.ring_pulse = max(0.0, self.ring_pulse - dt * 3)
        self.gem_pulse = max(0.0, self.gem_pulse - dt * 3)
        self.gem_chain = max(0.0, self.gem_chain - dt)
        if self.state == "play" and not self.reduced_motion:
            self.trail_t += dt
            speed = math.hypot(b.vx, b.vy)
            if self.trail_t > 0.016 and speed > 180:
                self.trail_t = 0.0
                self.trail.append([b.cx, b.cy, 0.0, min(1.0, (speed - 180) / 500)])
            if len(self.trail) > 12:
                del self.trail[0]
        for t in self.trail:
            t[2] += dt
        self.trail = [t for t in self.trail if t[2] < 0.22]
        if self.state in ("play", "reform"):
            self._camera(dt)
        elif self.state == "win":
            self._camera(dt, slow=True)

    def _cam_goal(self, bx, by, lead, ylead):
        tm = self.tm
        gx = bx - WIDTH / 2 + lead
        gy = by - HEIGHT * 0.56 + ylead
        if tm.width > WIDTH:
            gx = min(max(0.0, gx), tm.width - WIDTH)
        else:
            gx = (tm.width - WIDTH) / 2
        if tm.height > HEIGHT:
            gy = min(max(0.0, gy), tm.height - HEIGHT)
        else:
            gy = (tm.height - HEIGHT) / 2
        return gx, gy

    def _camera(self, dt, slow=False):
        b = self.world.ball
        want = b.facing * min(1.0, abs(b.vx) / 240) * 120 if abs(b.vx) > 40 else 0.0
        self.lead += (want - self.lead) * (1 - math.exp(-2.6 * dt))
        want_y = max(-30.0, min(110.0, b.vy * 0.09))
        self.ylead += (want_y - self.ylead) * (1 - math.exp(-2.5 * dt))
        gx, gy = self._cam_goal(b.cx, b.cy, self.lead, self.ylead)
        rx = 2.2 if slow else 6.0
        # vertical movement is damped, but speeds up when the ball nears the edge of the view
        far = abs(gy - self.cam_y)
        ry = (1.2 if slow else 3.0) + max(0.0, far - 90) / 28
        self.cam_x += (gx - self.cam_x) * (1 - math.exp(-rx * dt))
        self.cam_y += (gy - self.cam_y) * (1 - math.exp(-ry * dt))

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        if self.screen == "select":
            self.select.draw(surf)
        elif self.screen == "slots":
            self.draw_menu_bg(surf)
            self.picker.draw(surf)
        elif self.screen == "editor":
            surf.fill(theme.BG)
            self.editor.draw(surf)
            self.draw_editor_extras(surf)
        else:
            self.draw_play(surf)

    def draw_menu_bg(self, surf):
        bg = self.bgs.get("night") or self.bgs.setdefault("night", art.Background("night"))
        bg.draw(surf, self.time * 20, 0, self.time)
        draw.dim(surf, 170)

    def draw_editor_extras(self, surf):
        hud.tile(surf, CHIP)
        icons.draw_icon(surf, "chevron_left", (CHIP.x + 18, CHIP.centery), 16, theme.TEXT_DIM)
        draw_vtext(surf, "Slots", (CHIP.x + 34, CHIP.centery), 12, theme.TEXT, anchor="midleft", weight=1.1)
        if self.banner:
            text, color, left = self.banner
            a = clamp(min(left, 0.4) / 0.4)
            w = draw_text(surf, text, (-999, -999), 17).w + 56
            rect = pygame.Rect(0, 0, w, 40)
            rect.center = (WIDTH // 2 - 60, 46)
            hud.tile(surf, rect, alpha=int(228 * a))
            icons.draw_icon(surf, "info", (rect.x + 24, rect.centery), 18, color, alpha=int(255 * a))
            draw_text(surf, text, (rect.x + 42, rect.centery), 17, theme.TEXT, anchor="midleft", alpha=int(255 * a))

    def draw_play(self, surf):
        tm = self.tm
        t = self.time
        self.bg.draw(surf, self.cam_x, self.cam_y, t)
        sx, sy = self.shake.offset
        ox, oy = -round(self.cam_x) + sx, -round(self.cam_y) + sy
        tm.draw(surf, (ox, oy))
        view = pygame.Rect(-ox - 60, -oy - 80, WIDTH + 120, HEIGHT + 160)
        self.draw_entities(surf, ox, oy, view, t)
        self.draw_ball(surf, ox, oy)
        self.draw_water(surf, ox, oy, view, t)
        self.draw_fx(surf, (ox, oy))
        self.draw_hud(surf)
        self.touch.draw(surf, self.input)
        self.draw_overlay_text(surf)

    # -- entities
    def draw_entities(self, surf, ox, oy, view, t):
        w = self.world
        blits = []
        for cp in w.checkpoints:
            if view.collidepoint(cp.x, cp.y):
                art.draw_flag(surf, cp.x + ox, cp.y + oy - 1, cp.t if cp.lit else 0.0, t)
        for sp in w.springs:
            if view.collidepoint(sp.x, sp.y):
                step = 3 if sp.t > 0.2 else 2 if sp.t > 0.12 else 1 if sp.t > 0.05 else 0
                blits.append((art.spring_sprite(step), (sp.rect.x + ox, sp.rect.y + oy)))
        if w.exit and view.collidepoint(w.exit):
            ex, ey = w.exit
            art.draw_gate(surf, ex + ox, w.exit_rect.bottom + oy, w.gate_t if w.gate_open else 0.0, t)
        for g in w.gems:
            if not g.got and view.collidepoint(g.x, g.y):
                spr = art.gem_sprite(g.hue)
                bob = math.sin(t * 2.4 + g.phase * 6.28) * 3
                blits.append((spr, (g.x - 14 + ox, g.y - 14 + oy + bob)))
        surf.fblits(blits)
        for g in w.gems:
            if not g.got and view.collidepoint(g.x, g.y):
                glint = (t * 0.7 + g.phase) % 1.0
                if glint < 0.12:
                    k = math.sin(glint / 0.12 * math.pi)
                    x, y = g.x + ox - 5, g.y + oy - 7
                    pygame.draw.line(surf, (255, 255, 255), (x - 5 * k, y), (x + 5 * k, y), 2)
                    pygame.draw.line(surf, (255, 255, 255), (x, y - 5 * k), (x, y + 5 * k), 2)
        for rg in w.rings:
            if not rg.got and view.collidepoint(rg.x, rg.y):
                i = int(((t * 0.9 + rg.phase) % 1.0) * 12)
                bob = math.sin(t * 2.0 + rg.phase * 6.28) * 2.5
                draw.glow(surf, (rg.x + ox, rg.y + oy + bob), 24, GOLD, 0.22)
                surf.blit(art.ring_frame(i), (rg.x - 20 + ox, rg.y - 20 + oy + bob))
        for m in w.mines:
            if not view.collidepoint(m.x, m.y):
                continue
            if m.moving:
                self._draw_rail(surf, m, ox, oy)
            i = int((m.rot / (math.pi / 4)) % 1.0 * 12)
            draw.glow(surf, (m.x + ox, m.y + oy), 20, (255, 70, 80), 0.16 + 0.08 * math.sin(t * 6 + m.x))
            surf.blit(art.mine_frame(i), (m.x - 20 + ox, m.y - 20 + oy))

    _DOT = None

    def _draw_rail(self, surf, m, ox, oy):
        dot = Rebound._DOT
        if dot is None:
            dot = Rebound._DOT = draw.circle_surface(2.0, (255, 255, 255, 70))
        a, b = (m.lo, m.hi)
        pts = []
        pos = a
        while pos <= b:
            pts.append((dot, ((m.x if m.vertical else pos) + ox - 3, (pos if m.vertical else m.y) + oy - 3)))
            pos += 14
        surf.fblits(pts)

    def draw_water(self, surf, ox, oy, view, t):
        if not self.water_runs:
            return
        water = self.pal["water"]
        for c0, c1, r, surface, depth in self.water_runs:
            x, y, wd = c0 * TILE, r * TILE, (c1 - c0 + 1) * TILE
            if x > view.right or x + wd < view.x or y > view.bottom or y + TILE < view.y:
                continue
            n = c1 - c0 + 1
            key = ("water", self.theme_name, n, surface, depth)
            strip = art.memo(key, lambda n=n, surface=surface, depth=depth: _water_strip(n, surface, depth, water))
            surf.blit(strip, (x + ox, y + oy))
            if surface:
                pts = [(x + ox + k, y + oy + 2 + math.sin(t * 2.4 + (x + k) * 0.05) * 1.8) for k in range(0, wd + 1, 8)]
                pygame.draw.lines(surf, theme.shade(water, 1.9), False, pts, 3)
                pts2 = [(px, py + 4 + math.sin(t * 1.7 + px * 0.07) * 1.2) for px, py in pts]
                pygame.draw.lines(surf, theme.shade(water, 1.45), False, pts2, 1)

    # -- ball
    def draw_ball(self, surf, ox, oy):
        w = self.world
        b = w.ball
        cx, cy = b.cx + ox, b.cy + oy
        if self.state == "dying":
            return
        # trail: faint copies fading out behind the ball
        for tx, ty, age, k in self.trail:
            a = (1 - age / 0.22) * 0.5 * k
            if a > 0.05:
                col = (*art.BALL_RED, int(255 * a) // 32 * 32 + 16)
                disc = draw.circle_surface(9 * (1 - age / 0.4), col)
                surf.blit(disc, (tx + ox - disc.get_width() / 2, ty + oy - disc.get_height() / 2))
        sx = 1 + self.sq * 0.75 - self.sqh
        sy = 1 - self.sq + self.sqh * 0.5
        wd, ht = max(8, round(art.BALL_PX * sx)), max(8, round(art.BALL_PX * sy))
        scale = 1.0
        alpha = 255
        if self.state == "reform":
            k = clamp(self.state_t / 0.45)
            scale = 1 - (1 - k) ** 3
            alpha = int(120 + 135 * k)
        elif self.state == "win":
            k = clamp(self.win_t / 0.7)
            fx, fy = self.finish_pos
            ex, ey = self.world.exit
            cx = (fx + (ex - fx) * k * k) + ox
            cy = (fy + (ey - fy) * k * k) + oy
            scale = 1 - 0.85 * k
        elif w.invuln > 0:
            alpha = 120 if int(self.time * 14) % 2 else 255
        if scale < 0.05:
            return
        # ground shadow
        ground = w.ground_below(b.cx, b.body.bottom - 2)
        if ground is not None and self.state == "play":
            dist = ground - b.body.bottom
            sw = int(30 * (1 - min(1.0, dist / 300) * 0.55)) // 4 * 4 + 4
            sh = art.shadow_sprite(sw)
            surf.blit(sh, (cx - sw / 2, ground + oy - sh.get_height() / 2 - 1))
        img = self.ball_art.render(b.angle, round(wd * scale), round(ht * scale))
        if alpha < 255:
            img.set_alpha(alpha)
        # keep the bottom planted on the ground while squashing
        yoff = (art.BALL_PX - ht * scale) / 2 if b.on_ground and scale == 1.0 else 0
        surf.blit(img, img.get_rect(center=(round(cx), round(cy + yoff - 1))))
        if self.state == "reform":
            k = clamp(self.state_t / 0.55)
            draw.glow(surf, (cx, cy), int(22 + 22 * (1 - k)), (255, 120, 120), 0.4 * (1 - k))

    # -- HUD
    def draw_hud(self, surf):
        w = self.world
        # left: level and lives
        label = f"LEVEL {self.level_number}" if self.level_number else ("TEST RUN" if self.kind == "test" else "CUSTOM")
        panel = pygame.Rect(24, 20, 232, 78)
        hud.tile(surf, panel)
        draw_vtext(surf, label, (panel.x + 16, panel.y + 14), 10, theme.TEXT_FAINT, weight=1.05)
        title, tsize = fit_vtext(self.level_name, 15, panel.w - 32, min_size=11, weight=1.15)
        draw_vtext(surf, title, (panel.x + 16, panel.y + 32), tsize, theme.TEXT, weight=1.15)
        for i in range(LIVES):
            icons.draw_icon(surf, "heart" if i < self.lives else "heart_outline", (panel.x + 26 + i * 26, panel.y + 62), 20,
                            theme.RED if i < self.lives else theme.TEXT_FAINT)
        # centre: rings
        if self.total_rings:
            n = self.total_rings
            slot = 30
            shown = min(n, 10)
            width = shown * slot + 24 if n <= 10 else 130
            pr = pygame.Rect(0, 20, width, 44)
            pr.centerx = WIDTH // 2
            hud.tile(surf, pr)
            got = n - w.rings_left
            if n <= 10:
                for i in range(n):
                    x = pr.x + 12 + slot * i + slot // 2
                    spr = _ring_icon(i < got)
                    pop = 1.0 + (0.4 * self.ring_pulse if i == got - 1 else 0.0)
                    if pop > 1.01:
                        spr = pygame.transform.smoothscale_by(spr, pop)
                    surf.blit(spr, spr.get_rect(center=(x, pr.centery)))
            else:
                surf.blit(_ring_icon(True), (pr.x + 14, pr.centery - 13))
                draw_vtext(surf, f"{got}/{n}", (pr.x + 54, pr.centery), 16, theme.TEXT, anchor="midleft", weight=1.15)
        # right: gems and time
        right = WIDTH - 24 - (52 if self.input.last_device in ("mouse", "touch") else 0)
        panel2 = pygame.Rect(0, 20, 236, 44)
        panel2.right = right
        hud.tile(surf, panel2)
        gx = panel2.x + 18
        gem = art.gem_sprite(0)
        k = 1 + 0.3 * self.gem_pulse
        gi = pygame.transform.smoothscale_by(gem, k) if k > 1.02 else gem
        surf.blit(gi, gi.get_rect(center=(gx + 8, panel2.centery)))
        txt = f"{w.gems_got}/{self.total_gems}" if self.total_gems else "0"
        draw_vtext(surf, txt, (gx + 28, panel2.centery), 16, theme.TEXT, anchor="midleft", weight=1.15)
        icons.draw_icon(surf, "timer", (panel2.x + 134, panel2.centery), 16, theme.TEXT_DIM)
        draw_vtext(surf, fmt_time(self.elapsed), (panel2.x + 150, panel2.centery), 16, theme.TEXT, anchor="midleft",
                   weight=1.15)

    def draw_overlay_text(self, surf):
        if self.state in ("dying", "reform", "win") or self.over:
            return
        # level card, fades after a moment
        t = self.intro_t
        if t < 2.6:
            a = clamp(t / 0.3) * clamp((2.6 - t) / 0.5)
            sub = f"Level {self.level_number}" if self.level_number else ""
            hud.banner(surf, self.level_name, (WIDTH // 2, 200), 26, sub=sub, alpha=int(255 * a))
        if not self.started and t > 0.5:
            if self.level_hint:
                self._draw_hint(surf, 18, 1.0)
            self.draw_prompt(surf, hint_for(self.input.last_device), 440)
        elif self.level_hint and t < 9 and self.started:
            a = clamp((9 - t) / 1.0)
            if t < 5:
                a = 1.0
            self._draw_hint(surf, 17, a)

    def _draw_hint(self, surf, size, a):
        # A dark tile keeps the hint readable over bright skies.
        w = min(900, text_width(self.level_hint, size)) + 40
        pill = pygame.Rect(0, 0, w, size + 20)
        pill.center = (WIDTH // 2, 392)
        hud.tile(surf, pill, alpha=int(200 * a))
        draw_text(surf, self.level_hint, pill.center, size, theme.TEXT, anchor="center", max_width=900,
                  alpha=int(255 * a))


CHIP = pygame.Rect(392, 36, 108, 30)


def _ring_icon(lit: bool):
    def make():
        spr = pygame.transform.smoothscale(art.ring_frame(0), (26, 26))
        if not lit:
            spr = spr.copy()
            spr.fill((70, 74, 100, 255), special_flags=pygame.BLEND_RGBA_MULT)
            spr.set_alpha(150)
        return spr

    return art.memo(("ring-icon", lit), make)


def _water_strip(n, surface, depth, water):
    s = pygame.Surface((n * TILE, TILE), pygame.SRCALPHA)
    a = 96 + depth * 16
    s.fill((*water, a))
    if surface:
        s.fill((*theme.shade(water, 1.5), 90), (0, 2, n * TILE, 6))
    else:
        for k in range(0, n * TILE, 20):
            s.fill((*theme.shade(water, 1.5), 22), (k, 0, 2, TILE))
    return s


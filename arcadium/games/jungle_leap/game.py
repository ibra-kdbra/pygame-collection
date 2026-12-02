"""Jungle Leap: scene, level select, level editor integration, HUD and touch controls."""

from __future__ import annotations

import pygame

from ...config import HEIGHT, WIDTH
from ...core.input import Input
from ...core.tilemap import LevelError, TileMap
from ...core.tween import damp
from ...gfx import draw, icons, theme
from ...gfx.text import draw_paragraph, draw_text, draw_vtext, fit_vtext
from ...ui.tile_editor import PaletteItem, SlotPicker, TileEditor, minimap
from ..base import GameScene
from . import art
from .defs import (
    ALL_TILES,
    EARTH,
    ENTITIES,
    FERN,
    KINDS,
    MAX_SIZE,
    MIN_SIZE,
    PILLAR,
    PLANK,
    POOL,
    STONE,
    THEME_NAMES,
    THEMES,
    THORN,
    TILE,
    VINE,
)
from .levels import LEVELS, LevelDef, build_map
from .world import Ctl, World

ACCENT = theme.LIME
MINIMAP_COLORS = {EARTH: (140, 104, 70), STONE: (130, 126, 160), PLANK: (210, 160, 96), THORN: (240, 90, 110),
                  VINE: (96, 200, 100), POOL: (80, 160, 240), PILLAR: (110, 106, 140)}
MINIMAP_ENTITIES = {"start": (255, 255, 255), "goal": (255, 210, 80), "fruit": (255, 168, 60), "gem": (120, 240, 255),
                    "heart": (255, 90, 120), "checkpoint": (255, 230, 150), "beetle": (255, 90, 70),
                    "frog": (110, 230, 110), "mover_h": (230, 190, 120), "mover_v": (230, 190, 120),
                    "crumble": (200, 160, 120)}
GEM_BONUS = 150
STATS_HINT = "Hold Jump for height  ·  Down + Jump drops through planks"


def load_map(data) -> TileMap | None:
    """Validate saved data into a map; anything unexpected means "no level"."""
    try:
        m = TileMap.from_dict(data, tile=TILE, kinds=KINDS, allowed_tiles=ALL_TILES, allowed_entities=ENTITIES)
    except (LevelError, TypeError, ValueError, KeyError):
        return None
    if m.cols < 8 or m.rows < 6:
        return None
    if m.meta.get("theme") not in THEMES:
        m.meta["theme"] = "canopy"
    return m


def blank_level() -> TileMap:
    """Starter map for an empty slot: flat ground, a start and a goal."""
    m = TileMap(64, 22, TILE, KINDS)
    for c in range(m.cols):
        for r in (18, 19, 20, 21):
            m.set(c, r, EARTH)
    m.meta["theme"] = "canopy"
    m.place_entity("start", 4, 17, unique=True)
    m.place_entity("goal", m.cols - 5, 17, unique=True)
    for c in (8, 9, 10):
        m.place_entity("fruit", c, 17)
    return m


def problem(m: TileMap) -> str | None:
    """Why a map cannot be played, or None."""
    if len(m.find("start")) != 1:
        return "Place exactly one start point"
    if len(m.find("goal")) != 1:
        return "Place exactly one idol portal"
    return None


def copy_for_play(m: TileMap) -> TileMap:
    """Independent copy so a play-test never changes the map being edited."""
    c = load_map(m.to_dict())
    if c is None:  # cannot happen for a validated map; keep the game safe anyway
        raise LevelError("bad level")
    c.set_drawer(art.make_drawer())
    return c


def fmt_time(t: float) -> str:
    m, s = divmod(max(0.0, t), 60)
    return f"{int(m)}:{s:04.1f}"


# ---------------------------------------------------------------------------- editor


class JungleEditor(TileEditor):
    """Tile editor with a two-page palette (tiles, objects) and a theme switch.

    The stock palette only shows twelve entries, so the items are split in pages;
    the stock widget draws whichever page is active.
    """

    def __init__(self, app, tilemap, pages, **kw):
        self.pages = pages
        self.page = 0
        super().__init__(app, tilemap, pages[0][1], **kw)
        self._tab_rects: list[pygame.Rect] = []
        self._theme_rect = pygame.Rect(0, 0, 0, 0)

    # -- palette pages
    def _purge(self):
        for key in [k for k in draw._CACHE if isinstance(k, tuple) and k and k[0] in ("ed-pal", "ed-ghost")]:
            del draw._CACHE[key]

    def set_page(self, page: int, sel: int = 0):
        self.page = page % len(self.pages)
        self.palette = self.pages[self.page][1]
        self.sel = sel if sel >= 0 else len(self.palette) - 1
        if self.tool in ("erase", "pan"):
            self.tool = "paint"
        self._purge()
        self.app.audio.play("toggle")

    def select(self, index: int):
        n = len(self.palette)
        if index >= n:
            self.set_page(self.page + 1, 0)
        elif index < 0:
            self.set_page(self.page - 1, -1)
        else:
            super().select(index)

    def toggle_theme(self):
        m = self.map
        m.meta["theme"] = "ruins" if m.meta.get("theme") != "ruins" else "canopy"
        m.invalidate()
        self._purge()
        self._canvas = None
        self._scaled = None
        self._changed()
        self.app.audio.play("swap")

    def update(self, dt):
        super().update(dt)
        inp = self.app.input
        if inp.key_pressed(pygame.K_n):
            self.toggle_theme()
        if inp.clicked(1) and inp.last_device in ("mouse", "touch"):
            pos = inp.mouse_pos
            for i, r in enumerate(self._tab_rects):
                if r.collidepoint(pos):
                    if i != self.page:
                        self.set_page(i, 0)
                    inp.consume()
                    return
            if self._theme_rect.collidepoint(pos):
                self.toggle_theme()
                inp.consume()

    def draw(self, surf):
        super().draw(surf)
        # page tabs and the theme switch live in the free middle of the header
        x = 300
        self._tab_rects = []
        for i, (label, _items) in enumerate(self.pages):
            r = pygame.Rect(x, 20, 92, 32)
            self._tab_rects.append(r)
            on = i == self.page
            draw.round_rect(surf, r, theme.SURFACE_3 if on else theme.SURFACE_2, 16, 2 if on else 1,
                            self.accent if on else theme.BORDER)
            draw_vtext(surf, label, r.center, 12, theme.TEXT if on else theme.TEXT_DIM, anchor="center", weight=1.0)
            x += 100
        th = self.map.meta.get("theme", "canopy")
        r = pygame.Rect(x + 8, 20, 150, 32)
        self._theme_rect = r
        draw.round_rect(surf, r, theme.SURFACE_2, 16, 1, theme.BORDER)
        icons.draw_icon(surf, "sparkle", (r.x + 18, r.centery), 16, art.pal(th)["ui"])
        draw_vtext(surf, THEME_NAMES[th].upper(), (r.x + 34, r.centery), 12, theme.TEXT, anchor="midleft", weight=1.0)
        draw_text(surf, "N", (r.right - 12, r.centery), 13, theme.TEXT_FAINT, anchor="center")


# ---------------------------------------------------------------------------- touch / mouse buttons


class TouchPad:
    """On-screen left, right and jump buttons (plus contextual climb and drop) for pointer play.

    Real touch screens deliver several fingers at once. A single mouse cannot hold a
    direction and press jump together, so for the mouse a quick click on an arrow
    latches that direction until the same arrow is clicked again; holding an arrow
    for a moment behaves like a plain held button.
    """

    LEFT = (112, 636, 52)
    RIGHT = (244, 636, 52)
    JUMP = (1164, 632, 60)
    UP = (1046, 566, 36)
    DOWN = (1046, 668, 34)

    def __init__(self):
        self.fingers: dict = {}
        self.sticky = 0
        self.hold_dir = 0
        self.hold_t = 0.0
        self.alpha = 0.0
        self.held = {"left": False, "right": False, "jump": False, "up": False, "down": False}
        self.prev_jump = False
        self.jump_pressed = False
        self.up_pressed = False
        self.prev_up = False
        self.show_up = False
        self.show_down = False

    def handle(self, event):
        t = event.type
        if t in (pygame.FINGERDOWN, pygame.FINGERMOTION):
            self.fingers[event.finger_id] = Input.finger_pos(event)
        elif t == pygame.FINGERUP:
            self.fingers.pop(event.finger_id, None)

    @staticmethod
    def _hit(btn, p, pad=14):
        return (p[0] - btn[0]) ** 2 + (p[1] - btn[1]) ** 2 <= (btn[2] + pad) ** 2

    def update(self, inp, dt, ctx_up, ctx_down, active):
        self.show_up, self.show_down = ctx_up, ctx_down
        want = active and inp.last_device in ("touch", "mouse")
        self.alpha = damp(self.alpha, 1.0 if want else 0.0, 10, dt)
        pts = list(self.fingers.values())
        if inp.mouse_down(1):
            pts.append(inp.mouse_pos)
        held = {"left": False, "right": False, "jump": False, "up": False, "down": False}
        if want:
            for p in pts:
                if self._hit(self.LEFT, p):
                    held["left"] = True
                if self._hit(self.RIGHT, p):
                    held["right"] = True
                if self._hit(self.JUMP, p, 22):
                    held["jump"] = True
                if ctx_up and self._hit(self.UP, p):
                    held["up"] = True
                if ctx_down and self._hit(self.DOWN, p):
                    held["down"] = True
        # mouse-only latching
        if want and inp.last_device == "mouse" and not self.fingers:
            if inp.clicked(1):
                for name, d in (("left", -1), ("right", 1)):
                    if held[name]:
                        self.sticky = 0 if self.sticky == d else d
                        self.hold_dir, self.hold_t = d, 0.0
            if self.hold_dir:
                self.hold_t += dt
                name = "left" if self.hold_dir < 0 else "right"
                if inp.mouse_up(1) or not held[name]:
                    if self.hold_t > 0.28 and self.sticky == self.hold_dir:
                        self.sticky = 0
                    self.hold_dir = 0
        else:
            self.sticky = 0
            self.hold_dir = 0
        self.held = held
        self.jump_pressed = held["jump"] and not self.prev_jump
        self.prev_jump = held["jump"]
        self.up_pressed = held["up"] and not self.prev_up
        self.prev_up = held["up"]

    @property
    def move(self) -> float:
        h = self.held
        m = (1 if h["right"] else 0) - (1 if h["left"] else 0)
        return m if m else float(self.sticky)

    def draw(self, surf):
        if self.alpha < 0.02:
            return
        a = self.alpha
        buttons = [("left", self.LEFT), ("right", self.RIGHT), ("jump", self.JUMP)]
        if self.show_up:
            buttons.append(("up", self.UP))
        if self.show_down:
            buttons.append(("down", self.DOWN))
        for name, (cx, cy, r) in buttons:
            on = self.held[name] or (name == "left" and self.sticky < 0) or (name == "right" and self.sticky > 0)
            disc = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
            pygame.draw.circle(disc, (12, 16, 30, int((150 if on else 84) * a)), (r + 2, r + 2), r)
            pygame.draw.circle(disc, (255, 255, 255, int((220 if on else 120) * a)), (r + 2, r + 2), r, 3)
            surf.blit(disc, (cx - r - 2, cy - r - 2))
            col = (255, 255, 255, int((255 if on else 190) * a))
            k = r * 0.42
            if name == "left":
                pts = [(cx + k * 0.6, cy - k), (cx - k * 0.7, cy), (cx + k * 0.6, cy + k)]
            elif name == "right":
                pts = [(cx - k * 0.6, cy - k), (cx + k * 0.7, cy), (cx - k * 0.6, cy + k)]
            elif name == "down":
                pts = [(cx - k, cy - k * 0.6), (cx, cy + k * 0.7), (cx + k, cy - k * 0.6)]
            else:
                pts = [(cx - k, cy + k * 0.6), (cx, cy - k * 0.7), (cx + k, cy + k * 0.6)]
            tmp = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            local = [(x - cx + r, y - cy + r) for x, y in pts]
            pygame.draw.lines(tmp, col, False, local, max(4, int(r * 0.13)))
            surf.blit(tmp, (cx - r, cy - r))
            if name == "jump":
                draw_vtext(surf, "JUMP", (cx, cy + r * 0.52), 12, (255, 255, 255), anchor="center", weight=1.0,
                           alpha=int(220 * a))


# ---------------------------------------------------------------------------- the game


class JungleLeap(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.world: World | None = None
        self.kind = None            # adventure | custom | test while playing
        self.level_def: LevelDef | None = None
        self.cur_map: TileMap | None = None
        self.cur_slot = None
        self.level_time = 0.0
        self.started = False
        self.hearts_fx = [0.0, 0.0, 0.0]
        self.banner = None          # (text, colour, seconds left) shown over the editor
        self.touch = TouchPad()
        self.editor: JungleEditor | None = None
        self.picker: SlotPicker | None = None
        self.maps: dict = {}
        self.previews: dict = {}
        self.sel = 0
        self.hover = [0.0] * len(LEVELS)
        self._menu_bg = None
        self.intro = 0.0
        self.back_rect = pygame.Rect(WIDTH - 62, 104, 38, 38)
        self.audio.define("jl_crumble", wave="noise", freq=260, freq_end=80, duration=0.28, volume=0.3, lowpass=0.12,
                          decay=0.12, sustain=0.3, release=0.1)
        self.audio.warm("jump", "land", "coin", "hurt", "bounce", "hit", "splash", "bell", "pop", "jl_crumble")
        self.store = self._store()
        if mode == "Create":
            self._open_slots(edit=True)
        elif mode == "My Levels":
            self._open_slots(edit=False)
        else:
            self.state = "select"
            self.sel = min(self._unlocked(), len(LEVELS)) - 1

    # ------------------------------------------------------------------ saved data
    def _store(self) -> dict:
        d = self.data
        if not isinstance(d.get("levels"), dict):
            d["levels"] = {}
        return d["levels"]

    def _unlocked(self) -> int:
        v = self.data.get("unlocked", 1)
        return v if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= len(LEVELS) else 1

    def _best(self, n: int):
        d = self.data.get("best")
        v = d.get(str(n)) if isinstance(d, dict) else None
        return v if isinstance(v, int) and not isinstance(v, bool) else None

    def _gem(self, n: int) -> bool:
        d = self.data.get("gems")
        return isinstance(d, dict) and bool(d.get(str(n)))

    def _remember(self, n: int, score: int, gem: bool):
        d = self.data
        d["unlocked"] = max(self._unlocked(), min(len(LEVELS), n + 1))
        for key in ("best", "gems"):
            if not isinstance(d.get(key), dict):
                d[key] = {}
        if score > (self._best(n) or 0):
            d["best"][str(n)] = int(score)
        if gem:
            d["gems"][str(n)] = 1
        self.save()

    # ------------------------------------------------------------------ slots and editor
    def _open_slots(self, edit: bool):
        self.state = "slots"
        self.world = None
        self.kind = None
        self.editor = None
        if edit:
            self.picker = SlotPicker(self.app, self.store, load_map, self._open_slot, title="Create",
                                     subtitle="Pick a slot to build a level. Everything saves automatically.",
                                     action="Edit", accent=ACCENT, colors=MINIMAP_COLORS,
                                     entity_colors=MINIMAP_ENTITIES)
        else:
            self.picker = SlotPicker(self.app, self.store, load_map, self._play_slot, title="My Levels",
                                     subtitle="Play the levels you built. Scores are not recorded.", action="Play",
                                     accent=ACCENT, colors=MINIMAP_COLORS, entity_colors=MINIMAP_ENTITIES,
                                     allow_empty=False)

    def _open_slot(self, slot: str, m: TileMap | None):
        m = m or blank_level()
        m.set_drawer(art.make_drawer())
        self.cur_slot = slot
        n = slot.replace("slot", "")
        palette = [
            PaletteItem("Earth", EARTH), PaletteItem("Stone brick", STONE),
            PaletteItem("Plank (one-way)", PLANK), PaletteItem("Thorns", THORN), PaletteItem("Vine (climb)", VINE),
            PaletteItem("Water (swim)", POOL), PaletteItem("Bush", 7), PaletteItem("Fern", FERN),
            PaletteItem("Pillar", PILLAR),
        ]
        objects = [
            PaletteItem("Start", entity="start", unique=True), PaletteItem("Idol portal (goal)", entity="goal", unique=True),
            PaletteItem("Fruit", entity="fruit"), PaletteItem("Hidden gem", entity="gem"),
            PaletteItem("Heart", entity="heart"), PaletteItem("Checkpoint", entity="checkpoint"),
            PaletteItem("Beetle", entity="beetle"), PaletteItem("Frog", entity="frog"),
            PaletteItem("Platform, sideways", entity="mover_h"), PaletteItem("Platform, up and down", entity="mover_v"),
            PaletteItem("Crumbling block", entity="crumble"),
        ]
        self.editor = JungleEditor(self.app, m, [("TILES", palette), ("OBJECTS", objects)], title=f"Slot {n}",
                                   accent=ACCENT, on_test=self._start_test, on_change=self._autosave,
                                   draw_entity=self._draw_entity, validate=problem, background=self._editor_bg,
                                   min_size=MIN_SIZE, max_size=MAX_SIZE)
        self.state = "edit"
        self.world = None

    def _autosave(self, m: TileMap):
        if self.cur_slot:
            self.store[self.cur_slot] = m.to_dict()
            self.save()

    def _editor_theme(self) -> str:
        return self.editor.map.meta.get("theme", "canopy") if self.editor else "canopy"

    def _draw_entity(self, surf, kind, rect):
        th = self._editor_theme()
        icon = art.entity_icon(th, kind)
        if rect.w != icon.get_width():
            icon = draw.cached(("jl-icon-scaled", th, kind, rect.w),
                               lambda: pygame.transform.smoothscale(icon, (rect.w, rect.h)))
        surf.blit(icon, rect.topleft)

    def _editor_bg(self, target, rect, cam):
        p = art.pal(self._editor_theme())
        target.blit(draw.vgradient(rect.size, p["sky_top"], p["sky_bot"]), rect.topleft)

    def _start_test(self, m: TileMap):
        try:
            copy = copy_for_play(m)
        except LevelError:
            self.app.toasts.show("This level could not be loaded", theme.RED, "info")
            return
        self._start(copy, "test", None)

    def _play_slot(self, slot: str, m: TileMap | None):
        if m is None:
            return
        why = problem(m)
        if why:
            self.app.toasts.show(f"{why} (fix it in Create)", theme.AMBER, "info")
            self.audio.play("error")
            return
        self.cur_slot = slot
        m.set_drawer(art.make_drawer())
        self._start(m, "custom", None)

    # ------------------------------------------------------------------ starting and finishing levels
    def _start_adventure(self, idx: int):
        d = LEVELS[idx]
        m = build_map(d)
        m.set_drawer(art.make_drawer())
        self._start(m, "adventure", d)

    def _start(self, m: TileMap, kind: str, d: LevelDef | None):
        self.over = False
        self._results = None
        self.cur_map = m
        self.kind = kind
        self.level_def = d
        self.level_time = 0.0
        self.started = False
        self.score = 0
        self.intro = 0.0
        self.hearts_fx = [0.0, 0.0, 0.0]
        self.particles.clear()
        self.floaters.items.clear()
        self.world = World(self, m, m.meta.get("theme", "canopy"))
        self.state = "play"
        self.touch.fingers.clear()
        self.touch.sticky = 0

    def restart(self):
        if self.state == "play" and self.cur_map is not None:
            if self.kind == "adventure" and self.level_def:
                self._start_adventure(self.level_def.number - 1)
            else:
                m = load_map(self.cur_map.to_dict())
                if m is None:
                    super().restart()
                    return
                m.set_drawer(art.make_drawer())
                self._start(m, self.kind, self.level_def)
            return
        super().restart()

    def _leave_level(self):
        """Back from a level to the screen it was started from."""
        if self.kind == "test":
            self.state = "edit"
            self.world = None
            self.banner = ("Test stopped. Keep building!", theme.AMBER, 2.4)
        elif self.kind == "custom":
            self._open_slots(edit=False)
        else:
            self.state = "select"
            self.world = None
        self.kind = None

    def on_pause_request(self) -> bool:
        """Esc during a play-test goes back to the editor instead of opening the pause menu."""
        if self.state == "play" and self.kind == "test":
            self._leave_level()
            return True
        return False

    # -- callbacks from the world
    def on_hit(self, hearts: int):
        if 0 <= hearts < 3:
            self.hearts_fx[hearts] = 1.0

    def on_heal(self, hearts: int):
        if 1 <= hearts <= 3:
            self.hearts_fx[hearts - 1] = 1.0

    def on_goal(self):
        w = self.world
        gx, gy = w.goal
        self.flash.trigger((200, 255, 230), 0.3)
        self.audio.play("powerup", 0.8)
        self.particles.emit(gx, gy - 60, 36, colors=theme.VIBRANT, speed=(160, 460), angle=(200, 340), life=(0.8, 1.6),
                            size=(3, 6), gravity=700, drag=0.8, kind="square", spin=(-500, 500))
        self.shake.add(0.2)

    def _complete(self):
        w = self.world
        t = self.level_time
        if self.kind == "test":
            self.state = "edit"
            self.world = None
            self.kind = None
            self.banner = (f"Level cleared in {fmt_time(t)}. Nice work!", theme.GREEN, 3.2)
            self.audio.play("win", 0.6)
            return
        d = self.level_def
        par = d.par if d else max(20, int(self.cur_map.cols * 0.6))
        bonus = int(max(0.0, par - t) * 5)
        gem = GEM_BONUS if w.gem_found else 0
        score = w.fruit * 10 + gem + bonus
        self.score = score
        stats = [("Time", fmt_time(t)), ("Fruit", f"{w.fruit}/{w.fruit_total}"),
                 ("Gem", "Found" if w.gem_found else "Missed"), ("Hits taken", w.hits)]
        if self.kind == "adventure" and d:
            self._remember(d.number, score, w.gem_found)
            last = d.number >= len(LEVELS)
            nxt = None if last else (lambda: self._start_adventure(d.number))
            self.game_over(score, won=True, title="Temple Cleared!" if last else "Level Complete", subtitle=d.name,
                           stats=stats, next_action=nxt, next_label="Next level", delay=0.5)
        else:
            self.game_over(score, won=True, title="Level Cleared", subtitle="Your own level", stats=stats,
                           next_action=lambda: self._open_slots(edit=False), next_label="My levels", delay=0.5,
                           submit=False)

    def _defeat(self):
        w = self.world
        if self.kind == "test":
            self.state = "edit"
            self.world = None
            self.kind = None
            self.banner = ("Out of hearts. Make it a little kinder?", theme.RED, 3.2)
            return
        stats = [("Time", fmt_time(self.level_time)), ("Fruit", f"{w.fruit}/{w.fruit_total}"),
                 ("Gem", "Found" if w.gem_found else "Missed"), ("Hits taken", w.hits)]
        self.game_over(w.fruit * 10, won=False, title="Out of Hearts", subtitle="The jungle won this round",
                       stats=stats, delay=0.3, submit=False)

    # ------------------------------------------------------------------ input
    def handle(self, event):
        if event.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            self.touch.handle(event)

    def _controls(self, active=True) -> Ctl:
        inp = self.input
        c = Ctl()
        ax = inp.axis()[0]
        c.move = ax if abs(ax) > 0.25 else 0.0
        c.jump_pressed = inp.pressed("action") or inp.pressed("confirm")
        c.jump_held = inp.held("action")
        c.up_pressed = inp.pressed("up") and not inp.consumed
        c.up_held = inp.held("up") or inp.axis()[1] < -0.5
        c.down_held = inp.held("down") or inp.axis()[1] > 0.5
        t = self.touch
        if t.alpha > 0.5 or t.fingers or inp.last_device in ("touch", "mouse"):
            if t.move:
                c.move = t.move
            c.jump_pressed = c.jump_pressed or t.jump_pressed
            c.jump_held = c.jump_held or t.held["jump"]
            c.up_pressed = c.up_pressed or t.up_pressed
            c.up_held = c.up_held or t.held["up"]
            c.down_held = c.down_held or t.held["down"]
        return c

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        for i in range(3):
            self.hearts_fx[i] = max(0.0, self.hearts_fx[i] - dt * 2.2)
        if self.banner:
            text, col, left = self.banner
            left -= dt
            self.banner = (text, col, left) if left > 0 else None
        st = self.state
        if st == "select":
            self._update_select(dt)
        elif st == "slots":
            self.picker.update(dt)
        elif st == "edit":
            self.editor.update(dt)
        elif st == "play":
            self._update_play(dt)

    def _update_play(self, dt):
        w = self.world
        inp = self.input
        p = w.player
        ctx_up = ctx_down = False
        if not p.dead:
            ctx_up = p.climbing or p._ladder_col() is not None
            ctx_down = p.climbing or (p.b.on_ground and p._on_oneway())
        self.touch.update(inp, dt, ctx_up, ctx_down, not self.over)
        if self.frozen or self.over:
            return
        if inp.key_pressed(pygame.K_BACKSPACE) or (inp.clicked(1) and self.back_rect.collidepoint(inp.mouse_pos)
                                                   and inp.last_device in ("mouse", "touch")):
            self._leave_level()
            inp.consume()
            return
        ctl = self._controls()
        if not self.started:
            self.intro += dt
            if ctl.any() and self.intro > 0.15:
                self.started = True
            else:
                ctl = Ctl()
        if self.started and not p.exiting and not p.dead:
            self.level_time += dt
        w.update(dt, ctl)
        w.cam.track(p, dt)
        self.score = w.fruit * 10
        if w.failed and not self.over:
            self._defeat()
        elif w.finished and not self.over:
            self._complete()

    # ------------------------------------------------------------------ level select
    def _map(self, i: int) -> TileMap:
        m = self.maps.get(i)
        if m is None:
            m = self.maps[i] = build_map(LEVELS[i])
        return m

    def _preview(self, i: int) -> pygame.Surface:
        img = self.previews.get(i)
        if img is None:
            m = self._map(i)
            colors = dict(MINIMAP_COLORS)
            img = pygame.Surface((258, 84), pygame.SRCALPHA)
            p = art.pal(LEVELS[i].theme)
            img.blit(draw.vgradient((258, 84), p["sky_top"], p["sky_bot"]), (0, 0))
            img.blit(minimap(m, colors, (258, 84), MINIMAP_ENTITIES), (0, 0))
            mask = pygame.Surface((258, 84), pygame.SRCALPHA)
            pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, 258, 84), border_radius=12)
            img.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            self.previews[i] = img
        return img

    def _card_rect(self, i: int) -> pygame.Rect:
        cols = 4
        w, h, gap = 282, 226, 24
        r, c = divmod(i, cols)
        x0 = (WIDTH - (cols * w + (cols - 1) * gap)) // 2
        return pygame.Rect(x0 + c * (w + gap), 150 + r * (h + gap), w, h)

    def _update_select(self, dt):
        inp = self.input
        n = len(LEVELS)
        if inp.nav("left"):
            self.sel = (self.sel - 1) % n
            self.audio.play("hover")
        if inp.nav("right"):
            self.sel = (self.sel + 1) % n
            self.audio.play("hover")
        if inp.nav("down"):
            self.sel = (self.sel + 4) % n if self.sel + 4 < n else self.sel % 4
            self.audio.play("hover")
        if inp.nav("up"):
            self.sel = self.sel - 4 if self.sel - 4 >= 0 else min(n - 1, self.sel + 4)
            self.audio.play("hover")
        mx, my = inp.mouse_pos
        pointer = inp.last_device in ("mouse", "touch")
        clicked = None
        for i in range(n):
            r = self._card_rect(i)
            over = pointer and r.collidepoint(mx, my)
            if over and inp.mouse_moved and self.sel != i:
                self.sel = i
                self.audio.play("hover", cooldown=0.05)
            self.hover[i] = damp(self.hover[i], 1.0 if i == self.sel else 0.0, 14, dt)
            if over and inp.clicked(1):
                clicked = i
        if clicked is not None:
            self.sel = clicked
            inp.consume()
            self._choose(clicked)
        elif inp.pressed("confirm"):
            inp.consume()
            self._choose(self.sel)

    def _choose(self, i: int):
        if i + 1 > self._unlocked():
            self.audio.play("error")
            self.app.toasts.show(f"Finish {LEVELS[i - 1].name} to unlock this level", theme.AMBER, "lock")
            return
        self.audio.play("open")
        self._start_adventure(i)

    def _draw_select(self, surf):
        if self._menu_bg is None:
            self._menu_bg = art.Background("canopy", HEIGHT, seed=7)
        self._menu_bg.draw_back(surf, self.time * 26, 0, self.time, 0)
        draw.dim(surf, 90, (6, 14, 20))
        draw_vtext(surf, "ADVENTURE", (WIDTH // 2, 70), 34, theme.TEXT, anchor="center", weight=1.15, glow=ACCENT,
                   glow_strength=0.4)
        done = sum(1 for i in range(len(LEVELS)) if self._best(i + 1) is not None)
        draw_text(surf, f"{done} of {len(LEVELS)} levels cleared", (WIDTH // 2, 112), 17, theme.TEXT_DIM, anchor="center")
        unlocked = self._unlocked()
        for i, d in enumerate(LEVELS):
            self._draw_card(surf, i, d, i + 1 <= unlocked)
        dev = self.input.last_device
        hint = ("Arrows choose  ·  Enter plays  ·  Esc menu" if dev in ("keyboard", "gamepad")
                else "Click a level to play it")
        draw_text(surf, hint, (WIDTH // 2, 676), 15, theme.TEXT_DIM, anchor="center")

    def _draw_card(self, surf, i, d, unlocked):
        r = self._card_rect(i)
        h = round(self.hover[i] * 6) / 6
        body = r.move(0, -int(6 * h))
        sel = i == self.sel
        draw.shadow(surf, body, 20, blur=18, offset=(0, 10), alpha=int(90 + 60 * h))
        draw.round_rect(surf, body, (*theme.mix(theme.SURFACE, theme.SURFACE_2, h), 238), 20, 2 if sel else 1,
                        ACCENT if sel else theme.BORDER)
        prev = pygame.Rect(body.x + 12, body.y + 12, 258, 84)
        surf.blit(self._preview(i), prev.topleft)
        if not unlocked:
            draw.round_rect(surf, prev, (6, 10, 20, 200), 12)
            icons.draw_icon(surf, "lock", prev.center, 34, theme.TEXT_DIM)
        # number badge and title
        badge = (body.x + 34, body.y + 128)
        pcol = art.pal(d.theme)["ui"]
        draw.circle(surf, theme.SURFACE_3 if unlocked else theme.SURFACE_2, badge, 18)
        draw.circle(surf, pcol if unlocked else theme.TEXT_FAINT, badge, 18, 2)
        draw_vtext(surf, str(d.number), badge, 16, theme.TEXT if unlocked else theme.TEXT_FAINT, anchor="center",
                   weight=1.1)
        title, tsize = fit_vtext(d.name.upper(), 16, body.w - 96, min_size=12, weight=1.05)
        draw_vtext(surf, title, (body.x + 62, body.y + 120), tsize, theme.TEXT if unlocked else theme.TEXT_DIM,
                   anchor="midleft", weight=1.05)
        draw_text(surf, "Sunny canopy" if d.theme == "canopy" else "Dusk ruins", (body.x + 62, body.y + 142), 14,
                  theme.TEXT_FAINT, anchor="midleft")
        # stats row
        y = body.y + 178
        best = self._best(d.number)
        if unlocked:
            draw_vtext(surf, f"BEST {best:,}" if best is not None else "NOT PLAYED", (body.x + 20, y), 14,
                       ACCENT if best is not None else theme.TEXT_FAINT, anchor="midleft", weight=1.0)
            gx = body.right - 34
            found = self._gem(d.number)
            icons.draw_icon(surf, "sparkle", (gx, y), 22, (130, 240, 255) if found else theme.TEXT_FAINT)
            draw_text(surf, "Gem" if found else "Hidden gem", (gx - 18, y), 13,
                      theme.TEXT_DIM if found else theme.TEXT_FAINT, anchor="midright")
        else:
            draw_text(surf, f"Finish level {d.number - 1} to unlock", (body.x + 20, y), 14, theme.TEXT_FAINT,
                      anchor="midleft")

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        st = self.state
        if st == "play":
            self._draw_play(surf)
            return
        if st == "select":
            self._draw_select(surf)
            return
        if self._menu_bg is None:
            self._menu_bg = art.Background("canopy", HEIGHT, seed=7)
        if st == "slots":
            self._menu_bg.draw_back(surf, self.time * 26, 0, self.time, 0)
            draw.dim(surf, 120, (6, 14, 20))
            self.picker.draw(surf)
        elif st == "edit":
            surf.fill(theme.BG)
            self.editor.draw(surf)
            self._draw_banner(surf)

    def _draw_banner(self, surf):
        if not self.banner:
            return
        text, col, left = self.banner
        a = min(1.0, left * 3)
        r = pygame.Rect(0, 0, 520, 44)
        r.center = (WIDTH // 2 - 120, 100)
        draw.round_rect(surf, r, (*theme.SURFACE_2, int(240 * a)), 22, 2, (*col, int(255 * a)))
        draw_vtext(surf, text.upper(), r.center, 14, theme.TEXT, anchor="center", weight=1.0, alpha=int(255 * a))

    def _draw_play(self, surf):
        w = self.world
        ox, oy = w.draw(surf, self.shake.offset)
        w.draw_front(surf)
        self.draw_fx(surf, (ox, oy))
        self._draw_hud(surf)
        if not self.started and not self.over:
            self._draw_intro(surf)
        self.touch.draw(surf)

    def _draw_hud(self, surf):
        w = self.world
        p = w.player
        # hearts and fruit, top left
        panel = pygame.Rect(24, 22, 196, 78)
        draw.round_rect(surf, panel, (*theme.BG, 150), 18)
        for i in range(3):
            x, y = panel.x + 34 + i * 52, panel.y + 24
            fx = self.hearts_fx[i]
            full = i < p.hearts
            size = 30 + int(12 * fx)
            if full:
                icons.draw_icon(surf, "heart", (x, y), size, (255, 84, 110))
            else:
                icons.draw_icon(surf, "heart_outline", (x, y), 28, theme.mix(theme.TEXT_FAINT, (255, 84, 110), fx))
        fr = art.fruit_sprite(w.theme, 0)
        surf.blit(fr, (panel.x + 14, panel.y + 40))
        draw_vtext(surf, f"{w.fruit}", (panel.x + 54, panel.y + 56), 20, theme.TEXT, anchor="midleft", weight=1.1)
        draw_vtext(surf, f"/ {w.fruit_total}", (panel.x + 54 + 26 + 12 * len(str(w.fruit)), panel.y + 57), 14,
                   theme.TEXT_DIM, anchor="midleft")
        if w.combo >= 3:
            draw_vtext(surf, f"x{w.combo}", (panel.right - 18, panel.y + 56), 16, (255, 214, 96), anchor="midright",
                       weight=1.1)
        # level name, top centre
        name = self.level_def.name if self.level_def else ("Test run" if self.kind == "test" else "Your level")
        label = f"{self.level_def.number}  ·  {name}".upper() if self.level_def else name.upper()
        txt, size = fit_vtext(label, 15, 360, min_size=12, weight=1.0)
        draw_vtext(surf, txt, (WIDTH // 2, 36), size, theme.TEXT, anchor="center", weight=1.0, shadow=True)
        # timer and gem, top right
        panel = pygame.Rect(WIDTH - 214, 22, 190, 56)
        draw.round_rect(surf, panel, (*theme.BG, 150), 18)
        draw_vtext(surf, fmt_time(self.level_time), (panel.right - 18, panel.centery), 22, theme.TEXT, anchor="midright",
                   weight=1.1)
        gem_col = (130, 240, 255) if w.gem_found else theme.TEXT_FAINT
        icons.draw_icon(surf, "sparkle", (panel.x + 26, panel.centery), 24, gem_col)
        if self.input.last_device in ("mouse", "touch"):
            br = self.back_rect
            draw.circle(surf, (*theme.BG, 150), br.center, 19)
            icons.draw_icon(surf, "grid", br.center, 20, theme.TEXT_DIM)

    def _draw_intro(self, surf):
        d = self.level_def
        rect = pygame.Rect(0, 0, 640, 188)
        rect.center = (WIDTH // 2, 262)
        a = min(1.0, self.intro * 4)
        draw.shadow(surf, rect, 22, blur=22, offset=(0, 10), alpha=int(110 * a))
        draw.round_rect(surf, rect, (*theme.SURFACE, int(232 * a)), 22, 1, (*theme.BORDER, int(255 * a)))
        if d:
            draw_vtext(surf, f"LEVEL {d.number}", (rect.centerx, rect.y + 34), 14, art.pal(d.theme)["ui"],
                       anchor="center", weight=1.0, alpha=int(255 * a))
            draw_vtext(surf, d.name.upper(), (rect.centerx, rect.y + 70), 30, theme.TEXT, anchor="center", weight=1.15,
                       glow=ACCENT, glow_strength=0.4, alpha=int(255 * a))
            draw_paragraph(surf, d.idea, (rect.x + 40, rect.y + 104, rect.w - 80, 70), 17, theme.TEXT_DIM,
                           line_height=1.35, align="center", max_lines=3)
        else:
            title = "TEST RUN" if self.kind == "test" else "YOUR LEVEL"
            draw_vtext(surf, title, (rect.centerx, rect.y + 60), 30, theme.TEXT, anchor="center", weight=1.15,
                       glow=ACCENT, glow_strength=0.4, alpha=int(255 * a))
            draw_paragraph(surf, "Reach the idol portal. Esc returns to the editor." if self.kind == "test"
                           else "Reach the idol portal at the end.", (rect.x + 40, rect.y + 104, rect.w - 80, 60), 17,
                           theme.TEXT_DIM, line_height=1.35, align="center", max_lines=2)
        dev = self.input.last_device
        txt = "Tap the arrows or jump to start" if dev == "touch" else (
            "Click an arrow or jump to start" if dev == "mouse" else "Move or jump to start")
        self.draw_prompt(surf, txt, 400)
        draw_text(surf, "Backspace: back  ·  Esc: pause", (WIDTH // 2, 446), 14, theme.TEXT_DIM, anchor="center")

    def draw_hint(self, surf):
        draw_text(surf, STATS_HINT, (WIDTH // 2, HEIGHT - 20), 13, theme.TEXT_FAINT, anchor="center")

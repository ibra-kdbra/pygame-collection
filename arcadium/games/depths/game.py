"""Ember Depths scene: input, camera, tweens and HUD around the turn-based ``World``.

It plays the same in both windows. The classic window draws itself below; the engine window shows the same run in 3D (``view3d``,
``hud3d``), and its scene says where its buttons are and which tile the pointer lies on.
"""

from __future__ import annotations

import datetime
import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.input import PAD_A, PAD_B, PAD_DOWN, PAD_LEFT, PAD_RIGHT, PAD_UP, PAD_X, PAD_Y
from ...core.tween import approach, clamp, damp
from ...gfx import draw, icons, theme
from ...gfx.text import draw_paragraph, draw_text, draw_vtext, measure, wrap
from ...ui import hud
from ..base import GameScene
from . import art, data, dungeon, sound
from .art import LEVELS, T
from .beats import SWALLOW, beats, flight
from .world import C_INFO, DIRS8, World

ACCENT = theme.AMBER
MOVE_KEYS = {
    pygame.K_UP: (0, -1), pygame.K_w: (0, -1), pygame.K_KP8: (0, -1),
    pygame.K_DOWN: (0, 1), pygame.K_s: (0, 1), pygame.K_KP2: (0, 1),
    pygame.K_LEFT: (-1, 0), pygame.K_a: (-1, 0), pygame.K_KP4: (-1, 0),
    pygame.K_RIGHT: (1, 0), pygame.K_d: (1, 0), pygame.K_KP6: (1, 0),
    pygame.K_q: (-1, -1), pygame.K_KP7: (-1, -1), pygame.K_e: (1, -1), pygame.K_KP9: (1, -1),
    pygame.K_z: (-1, 1), pygame.K_KP1: (-1, 1), pygame.K_c: (1, 1), pygame.K_KP3: (1, 1),
}
PAD_WAYS = {PAD_UP: (0, -1), PAD_DOWN: (0, 1), PAD_LEFT: (-1, 0), PAD_RIGHT: (1, 0)}
STICK = 0.55                # how far a gamepad's stick goes before it counts
SETTLE = 0.045              # seconds a gamepad has to make a slant out of two directions
DIGITS = [pygame.K_1 + i for i in range(8)]
SLOT = 44
MARGIN = 24
QB_X = 600
QB_Y = HEIGHT - MARGIN - SLOT
BTN_W, BTN_H = 56, 52
BUTTONS = ("wait", "get", "bag", "map")
BTN_RECTS = {n: pygame.Rect(WIDTH - MARGIN - 4 * BTN_W - 3 * 6 + i * (BTN_W + 6), HEIGHT - MARGIN - BTN_H, BTN_W, BTN_H)
             for i, n in enumerate(BUTTONS)}
MINI = pygame.Rect(WIDTH - MARGIN - dungeon.W * 3, 132, dungeon.W * 3, dungeon.H * 3)
LOG_LINES = 5
LOG_RECT = pygame.Rect(MARGIN, HEIGHT - MARGIN - LOG_LINES * 22 - 14, 560, LOG_LINES * 22 + 14)
MAP_TILE = 14
BIG_MAP = pygame.Rect((WIDTH - dungeon.W * MAP_TILE) // 2, (HEIGHT - dungeon.H * MAP_TILE) // 2, dungeon.W * MAP_TILE, dungeon.H * MAP_TILE)
INV_PANEL = pygame.Rect((WIDTH - 700) // 2, 110, 700, 470)

# how the gamepad shakes: the slow motor, the fast one, for how many milliseconds, and how much it matters
RUMBLE = {
    "bump": (0.2, 0.08, 60, 1), "hit": (0.16, 0.3, 70, 2), "crit": (0.45, 0.6, 130, 4), "hurt": (0.5, 0.3, 140, 5), "sick": (0.12, 0.0, 60, 1), "bite": (0.5, 0.0, 160, 3), "heart": (0.18, 0.0, 60, 1),
    "find": (0.0, 0.2, 50, 1), "best": (0.3, 0.45, 240, 3), "oil": (0.1, 0.24, 160, 2), "chest": (0.14, 0.3, 160, 2), "tread": (0.34, 0.0, 90, 2), "sign": (0.3, 0.12, 220, 3), "charge": (0.5, 0.2, 260, 4), "blast": (0.9, 0.7, 320, 6),
    "fire": (0.5, 0.6, 360, 5), "spell": (0.16, 0.34, 220, 3), "drain": (0.4, 0.16, 300, 4), "stairs": (0.24, 0.06, 220, 3), "boss": (0.8, 0.6, 700, 7), "dead": (0.9, 0.5, 600, 8), "won": (0.2, 0.4, 600, 8),
}
RUSH = 20.0                 # tiles a second somebody charges at
LOOK_FOR = 14.0             # seconds the engine window shows how the run went before it goes on to the results,
SKIP_AFTER = 2.0            # unless something is pressed after this much of it; R starts again without them
CLOSE = 0.1                 # this near to your best (a share of it) is close
PLACES = {"undercroft": "the Undercroft", "hollow": "the Hollow", "sunken": "the Sunken Halls", "ember": "the Ember Deep"}
HELPS = {                   # what helps against whoever has got you
    "grunt": "Gloomlings are weak alone: meet them in a passage, one by one.",
    "scuttler": "Don't chase a Scuttler: wait, and strike when it is beside you.",
    "bloat": "A Powder Keg bursts a turn after it hisses: step away from it.",
    "mimic": "From floor 3 on a chest may have teeth. Open them while you are well.",
    "caster": "A Glim Mage has to stand in your light to aim: go straight for it.",
    "brute": "A Moss Brute rears back before every blow: step away from it.",
    "wraith": "A Pale Wraith's touch goes through armour, and drinks your oil.",
    "summoner": "A Hollow Priest calls imps again and again: reach it first.",
    "imp": "Imps are worth no points, and there is no end to them: go for the priest.",
    "boss1": "When the Warden raises its axe, step away. It hits nothing.",
    "boss2": "You need not fell the Lantern Eater: the way out is open.",
    "poison": "Try a potion you don't know while you are well and alone.",
}
NEAR, HEARD = 6.0, 9.0      # tiles: from where on a sound is a good deal quieter, and how far to one side is all the way over there


class LanternDepths(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.daily_run = mode == "Daily"   # not self.daily: the launcher owns that (daily challenge)
        if self.daily_run:
            today = datetime.date.today()
            seed = int(today.strftime("%Y%m%d"))
            self.daily_label = today.strftime("%Y-%m-%d")
        else:
            seed = random.getrandbits(31)
            self.daily_label = ""
        self.w = World(seed)
        w = self.w
        self.prx, self.pry = float(w.px), float(w.py)
        self.cam = [w.px * T + T / 2 - WIDTH / 2, w.py * T + T / 2 - HEIGHT / 2]
        self.cam_snap = True
        self.lock = 0.0
        self.pad_way = (0, 0)            # where a gamepad points, and for how long it has
        self.pad_time = 0.0
        self.pad_went = False
        self.pad_hold = 0.0              # until it steps again
        self.queued: tuple | None = None
        self.hold = 0.0
        self.path: list = []
        self.path_seen: set = set()
        self.path_hp = w.hp
        self.path_goal = None
        self.pbump = (0.0, 0.0, 0.0)
        self.pops: list = []
        self.floor_sub = ""
        self.tile_flashes: list = []     # [tx, ty, life, total, colour]: a tile that lights up when it is hit
        self.notice: list | None = None  # [title, sub, left, total]: a short banner for one-off warnings
        self._tint: dict = {}
        self.bolts: list = []
        self.inv_open = False
        self.inv_sel = 0
        self.map_mode = 0      # 0 small, 1 big, 2 hidden
        self.mini = pygame.Surface((dungeon.W * 3, dungeon.H * 3), pygame.SRCALPHA)
        self.mini_done = bytearray(dungeon.W * dungeon.H)
        self.rad_show = w.light_radius()
        self.floor_banner = [f"Floor {w.depth}", 2.2, 2.2]
        self.hover_tile: tuple | None = None
        self.hover_btn: str | None = None
        self.hover_slot = -1
        self.hurt_flash = 0.0
        self.ended = False
        self.hint_turns = 0
        self.last_heartbeat = -9
        self.dead_timer = 0.0
        self.beats: list = []            # what this turn has brought and is not to be seen yet: [seconds, event, what brought it]
        self.hp_seen = w.hp              # your health before whatever is still on its way
        self.doomed: list = []           # who is dead by the rules and still standing: the blow has not landed yet
        self._news: list = []            # what there is to read after each turn that is not over yet: [seconds, all of it]
        self._known = self._now()        # and before them
        self._pulse = False              # is your heart to be heard, once the blow has landed?
        self.before = self._best_before()           # what there is to beat, and the deepest floor you had seen
        self.deepest = self._deepest()
        self.beaten = False
        self.story: list[tuple] = []     # how every turn ended: (floor, health, the most there can be of it, oil)
        self.over_t = 0.0                # seconds since the run ended
        w.events.clear()
        self._make_sounds()
        self.view = None                 # the engine window's 3D scene (view3d)
        host = getattr(app, "engine", None)
        if host is None:
            art.prewarm()
        self.refresh_mini()
        self.score = self._score_now()
        if host is not None:
            from .view3d import DepthsView

            self.native = True
            self.particles.limit = 0     # the scene has its own
            self.view = DepthsView(host, self)

    # ------------------------------------------------------------------ the engine window
    def draw_gpu(self, gfx) -> None:
        """The engine window: the dungeon, everybody in it, and the HUD (``view3d``)."""
        self.view.draw(gfx)

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

    @property
    def toast_low(self) -> float:
        """How far over the lower edge of the engine window trophy notices begin: clear of the pack, and of what is said over it."""
        return 40.0 if self.view is None else self.view.hud.notices()

    def _tell(self, kind: str, **kw) -> None:
        """Let the engine window's scene react to a moment."""
        if self.view is not None:
            self.view.event(kind, **kw)

    # ------------------------------------------------------------------ score
    def _score_now(self) -> int:
        return self.w.score

    def _best_before(self) -> int | None:
        """The best so far as this run begins: today's, in the daily challenge."""
        best = self.best if self.daily is None else (self.app.progress.day_entry(self.daily.key) or {}).get("best")
        return int(best) if isinstance(best, int | float) and best > 0 else None

    def _deepest(self) -> int:
        """The deepest floor any run of this mode has got to. 0: nobody has been down there yet."""
        saved = self.data.get("deepest")
        n = saved.get(self.mode or "Normal", 0) if isinstance(saved, dict) else 0
        return n if isinstance(n, int) else 0

    def _beat_best(self) -> None:
        """Whether that is more than ever before: said once, when you have seen what brought it."""
        if self.before and self.told[1] > self.before and not self.beaten:
            self.beaten = True
            self.hear("ed_best", 0.8, after=0.25)
            self.feel("best")
            self._tell("best")
            if self.view is None:
                self.notice = ["New best" if self.daily is None else "Today's best", f"More than {self.before:,}.", 2.4, 2.4]

    def _now(self) -> tuple:
        """What there is to read: what was said last, the score, and how many are down."""
        return [tuple(line) for line in self.w.log[-LOG_LINES:]], self._score_now(), self.w.kills

    @property
    def told(self) -> tuple:
        """The same as far as you have seen: nobody reads of a blow before it lands."""
        return self._known if self._news else self._now()

    # ------------------------------------------------------------------ geometry helpers
    def _w2s(self, tx: float, ty: float):
        return tx * T - self.cam[0], ty * T - self.cam[1]

    def _s2t(self, pos):
        if self.view is not None:
            return self.view.tile(pos)
        return int((pos[0] + self.cam[0]) // T), int((pos[1] + self.cam[1]) // T)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        w = self.w
        if self.view is not None and not self.view.loaded:       # the engine window is still building this floor
            if w.turn == 0:
                self.play_time = 0.0
            return
        self._tween(dt)
        self._beat(dt)
        self._sounds(dt)
        self.hurt_flash = max(0.0, self.hurt_flash - dt * 2.2)
        if self.floor_banner:
            self.floor_banner[1] -= dt
            if self.floor_banner[1] <= 0:
                self.floor_banner = None
        if self.over:
            self.over_t += dt
            self._look_on()
            return
        self.lock = max(0.0, self.lock - dt)
        if self.frozen:
            return
        self._input(dt)
        if w.new_explored:
            self.refresh_mini()

    def on_pause_request(self) -> bool:
        if self.inv_open:
            self.inv_open = False
            return True
        if self.map_mode == 1:
            self.map_mode = 0
            return True
        return False

    # ------------------------------------------------------------------ input
    def _held_dir(self):
        inp = self.input
        dx = dy = 0
        for k, (mx, my) in MOVE_KEYS.items():
            if inp.key_held(k):
                dx += mx
                dy += my
        return max(-1, min(1, dx)), max(-1, min(1, dy))

    def _pad(self, button: int) -> bool:
        """Whether a button of the gamepad has just been pressed."""
        return not self.input.consumed and button in self.input.pressed_pad

    def _pad_step(self, dt: float) -> tuple:
        """The way a gamepad's stick or cross has just been pushed: once, and again and again while it is held (a tap counts
        too). Two directions one shortly after the other make a slant."""
        inp = self.input
        ways = [w for b, w in PAD_WAYS.items() if b in inp.held_pad]
        way = (sum(x for x, _y in ways), sum(y for _x, y in ways))
        x, y = inp.axes[0], inp.axes[1]
        if way == (0, 0) and math.hypot(x, y) > STICK:
            turn = math.radians(45 * round(math.degrees(math.atan2(y, x)) / 45))
            way = (round(math.cos(turn)), round(math.sin(turn)))
        old, self.pad_way = self.pad_way, way
        if way == (0, 0):
            if old != (0, 0):
                return (0, 0) if self.pad_went else old                       # let go before it had settled: a tap
            taps = [w for b, w in PAD_WAYS.items() if self._pad(b)]           # or down and up again within a frame
            return (max(-1, min(1, sum(t[0] for t in taps))), max(-1, min(1, sum(t[1] for t in taps)))) if taps else (0, 0)
        if old == (0, 0):
            self.pad_time, self.pad_went = 0.0, False
        elif way != old and self.pad_went:
            less = all(a in (0, b) for a, b in zip(way, old, strict=True))    # one of two let go: no new step yet
            self.pad_time, self.pad_went, self.pad_hold = 0.0, less, 0.26
        if not self.pad_went:
            self.pad_time += dt
            if self.pad_time < SETTLE:
                return 0, 0
            self.pad_went, self.pad_hold = True, 0.26
            return way
        self.pad_hold -= dt                                                   # (counted as for a held key: neither walks faster)
        if self.pad_hold <= 0:
            self.pad_hold = 0.1
            return way
        return 0, 0

    def _input(self, dt: float) -> None:
        inp, w = self.input, self.w
        # --- hotkeys that work anywhere
        if inp.key_pressed(pygame.K_i):
            self._toggle_inv()
        elif self._pad(PAD_X) and not self.inv_open:
            self._toggle_inv()
            return
        if inp.key_pressed(pygame.K_m) or (self._pad(PAD_Y) and not self.inv_open):
            self.map_mode = (self.map_mode + 1) % 3
            self.audio.play("tick", 0.4)
        for i, key in enumerate(DIGITS):
            if inp.key_pressed(key):
                self._use_slot(i)
        if self.inv_open:
            self._inv_input()
            return
        if self.map_mode == 1 and (inp.key_pressed(pygame.K_RETURN) or self._pad(PAD_A)):
            self._to_stairs()
            return
        # --- pointer
        mp = inp.mouse_pos
        mouse_dev = inp.last_device in ("mouse", "touch")
        self.hover_btn = None
        self.hover_slot = -1
        self.hover_tile = None
        if mouse_dev:
            for name, r in self._btn_rects().items():
                if r.collidepoint(mp):
                    self.hover_btn = name
            for i in range(data.INV_SLOTS):
                if self._slot_rect(i).collidepoint(mp):
                    self.hover_slot = i
            if self.hover_btn is None and self.hover_slot < 0:
                self.hover_tile = self._s2t(mp)
        if inp.clicked(1):
            self._click(mp)
        # --- keyboard actions
        tap = [MOVE_KEYS[k] for k in MOVE_KEYS if inp.key_pressed(k)]
        d = self._held_dir()
        if tap:
            # a tap shorter than a frame still counts
            d = (max(-1, min(1, sum(t[0] for t in tap))), max(-1, min(1, sum(t[1] for t in tap))))
        if d != (0, 0):
            self.path = []
            if tap:
                self.queued = d
                self.hold = 0.26
            else:
                self.hold -= dt
                if self.hold <= 0:
                    self.queued = d
                    self.hold = 0.1
        else:
            self.hold = 0.0
        step = self._pad_step(dt)
        if step != (0, 0):
            self.path = []
            self.queued = step
        if self._pad(PAD_A):
            self.path = []
            here = w.items.get((w.px, w.py))
            self._act("pickup" if here is not None else "wait")
        if inp.key_pressed(pygame.K_SPACE) or inp.key_pressed(pygame.K_KP5) or inp.key_pressed(pygame.K_PERIOD):
            self.path = []
            self._act("wait")
        if inp.key_pressed(pygame.K_g) or inp.key_pressed(pygame.K_RETURN):
            self.path = []
            self._act("pickup")
        # --- run queued move once the previous tween has settled
        if self.queued is not None and self.lock <= 0.045:
            dx, dy = self.queued
            self.queued = None
            self._act("move", dx, dy)
        elif self.path and self.lock <= 0:
            self._walk_path()

    def _click(self, pos) -> None:
        w = self.w
        if self.view is not None and self.view.hud.on_pause(pos):
            self.app.auto_pause()
            return
        for name, r in self._btn_rects().items():
            if r.collidepoint(pos):
                self.audio.play("click", 0.5)
                if name == "wait":
                    self._act("wait")
                elif name == "get":
                    self._act("pickup")
                elif name in ("bag", "weapon", "armour"):
                    self._toggle_inv()
                else:
                    self.map_mode = (self.map_mode + 1) % 3
                return
        for i in range(data.INV_SLOTS):
            if self._slot_rect(i).collidepoint(pos):
                self._use_slot(i)
                return
        if self.map_mode == 1:                       # on the big map: there, if you have been there
            at = self._map_tile(pos)
            self.map_mode = 0
            if at is not None and w.explored[at[1] * dungeon.W + at[0]] and w.floor.walkable(*at) and at != (w.px, w.py):
                self._walk_to(*at)
            return
        tx, ty = self._s2t(pos)
        if not (0 <= tx < dungeon.W and 0 <= ty < dungeon.H):
            return
        if (tx, ty) == (w.px, w.py):
            self.path = []
            if (tx, ty) in w.items:
                self._act("pickup")
            else:
                self._act("wait")
            return
        mon = w.mon_at.get((tx, ty))
        near = max(abs(tx - w.px), abs(ty - w.py)) <= 1
        if near and mon is not None and mon.alive and (w.monster_visible(mon) or mon.disguised and (tx, ty) in w.visible):
            self.path = []
            self._act("move", tx - w.px, ty - w.py)
            return
        if not w.explored[ty * dungeon.W + tx] or not w.floor.walkable(tx, ty) and mon is None:
            self._deny(tx, ty)
            return
        self._walk_to(tx, ty)

    def _walk_to(self, tx: int, ty: int) -> None:
        """Set out for a tile you know, by the shortest way you could go. You stop as soon as somebody turns up."""
        w = self.w
        blocked = frozenset((m.x, m.y) for m in w.mons if m.alive and (w.monster_visible(m) or m.disguised) and
                            (m.x, m.y) != (tx, ty))
        if w.depth in (5, 10) and (tx, ty) != w.floor.start:
            blocked |= {w.floor.start}       # walking across the way up would retreat by accident
        path = dungeon.find_path(w.floor, (w.px, w.py), (tx, ty), blocked)
        if not path:
            self._deny(tx, ty)
            return
        self.path = path
        self.path_goal = (tx, ty)
        self.path_seen = w.hostile_visible_ids()
        self.path_hp = w.hp
        self.audio.play("tick", 0.4)

    def _to_stairs(self) -> None:
        """Set out for the stairs down, once you have found them."""
        self.map_mode = 0
        if self.w.stairs_known():
            self._walk_to(*self.w.floor.exit)
        else:
            self.audio.play("error", 0.3)
            self._say("You have not found the stairs yet.")

    def _map_tile(self, pos) -> tuple | None:
        """The tile under a point of the big map."""
        if self.view is not None:
            return self.view.hud.map_tile(pos)
        x, y = int((pos[0] - BIG_MAP.x) // MAP_TILE), int((pos[1] - BIG_MAP.y) // MAP_TILE)
        return (x, y) if BIG_MAP.collidepoint(pos) else None

    def _say(self, text: str) -> None:
        self.w.say(text, C_INFO)

    def _deny(self, tx: int, ty: int) -> None:
        """A click that cannot be followed: a sound and a small mark on the tile, no log spam."""
        self.audio.play("error", 0.25, cooldown=0.12)
        self._pop(tx, ty, "x", theme.TEXT_DIM, 16, 0.5, 10)

    def _walk_path(self) -> None:
        w = self.w
        if not self.path:
            return
        nx, ny = self.path[0]
        mon = w.mon_at.get((nx, ny))
        if mon is not None and mon.alive:
            # walked up to a creature: stop (attacking is a deliberate tap)
            self.path = []
            return
        if w.hp < self.path_hp or (w.hostile_visible_ids() - self.path_seen):
            self.path = []
            self.audio.play("error", 0.3)
            self._say("You stop: something is near.")
            return
        self.path.pop(0)
        res = self._act("move", nx - w.px, ny - w.py)
        here = w.items.get((w.px, w.py))
        if res == "moved" and not self.path and (w.px, w.py) == self.path_goal and here and here.k not in ("gold", "oil"):
            self._act("pickup")
        if w.hp < self.path_hp or (w.hostile_visible_ids() - self.path_seen):
            self.path = []
        self.path_hp = w.hp

    # ------------------------------------------------------------------ actions
    def _act(self, kind: str, dx: int = 0, dy: int = 0):
        w = self.w
        if not w.alive or w.won or self.over:
            return None
        res = None
        px, py = w.px, w.py
        if kind == "move":
            res = w.player_move(dx, dy)
            if res == "blocked":
                # a nudge toward the wall and a soft sound say "no"; the log stays free of repeated messages
                self.hear("ed_bump", 0.45, self._vary(), cooldown=0.2)
                self.feel("bump")
                self.pbump = (dx, dy, 0.18)
                self._tell("bump", way=(dx, dy))
                self.path = []
                return res
            self.lock = 0.2 if res in ("attacked", "warned") else 0.11
            if res == "warned":
                self.path = []
        elif kind == "wait":
            w.wait()
            self.lock = 0.1
        elif kind == "pickup":
            w.pickup()
            self.lock = 0.1
        self.hint_turns = w.turn
        self._events((px, py))
        self.score = self._score_now()
        return res

    def _toggle_inv(self) -> None:
        self.inv_open = not self.inv_open
        self.inv_sel = max(0, min(self.inv_sel, len(self.w.inv) - 1))
        self.path = []
        self.audio.play("open" if self.inv_open else "back", 0.5)

    def _use_slot(self, i: int) -> None:
        w = self.w
        if i >= len(w.inv):
            return
        px, py = w.px, w.py
        self.path = []
        if w.use_item(i):
            self.lock = 0.14
            self._events((px, py))
        self.inv_sel = max(0, min(self.inv_sel, len(w.inv) - 1))
        self.score = self._score_now()

    def _btn_rects(self) -> dict:
        return BTN_RECTS if self.view is None else self.view.hud.buttons()

    def _inv_rows(self):
        if self.view is not None:
            return self.view.hud.rows()
        return [pygame.Rect(INV_PANEL.x + 20, INV_PANEL.y + 96 + i * 42, 330, 38) for i in range(data.INV_SLOTS)]

    def _inv_buttons(self):
        if self.view is not None:
            return self.view.hud.pack_buttons()
        x = INV_PANEL.x + 372
        y = INV_PANEL.bottom - 70
        return {"use": pygame.Rect(x, y, 100, 48), "drop": pygame.Rect(x + 108, y, 100, 48),
                "close": pygame.Rect(x + 216, y, 96, 48)}

    def _inv_input(self) -> None:
        inp, w = self.input, self.w
        n = len(w.inv)
        if inp.key_pressed(pygame.K_BACKSPACE) or self._pad(PAD_B):
            self._toggle_inv()
            return
        if n:
            if inp.nav("down"):
                self.inv_sel = (self.inv_sel + 1) % n
                self.audio.play("tick", 0.4)
            if inp.nav("up"):
                self.inv_sel = (self.inv_sel - 1) % n
                self.audio.play("tick", 0.4)
            if inp.pressed("confirm") or inp.key_pressed(pygame.K_RETURN):
                self._use_slot(self.inv_sel)
            if inp.key_pressed(pygame.K_x) or inp.key_pressed(pygame.K_DELETE) or self._pad(PAD_X):
                self._drop(self.inv_sel)
        if inp.clicked(1):
            pos = inp.mouse_pos
            btns = self._inv_buttons()
            panel = INV_PANEL if self.view is None else self.view.hud.panel()
            for i, r in enumerate(self._inv_rows()):
                if r.collidepoint(pos) and i < n:
                    if self.inv_sel == i and inp.last_device == "touch":
                        self._use_slot(i)
                    self.inv_sel = i
                    self.audio.play("tick", 0.4)
                    return
            if btns["use"].collidepoint(pos) and n:
                self._use_slot(self.inv_sel)
            elif btns["drop"].collidepoint(pos) and n:
                self._drop(self.inv_sel)
            elif btns["close"].collidepoint(pos) or not panel.collidepoint(pos):
                self._toggle_inv()

    def _drop(self, i: int) -> None:
        w = self.w
        if w.drop_item(i):
            self.hear("ed_drop", 0.8)
            self.inv_sel = max(0, min(self.inv_sel, len(w.inv) - 1))

    # ------------------------------------------------------------------ events -> feel
    def _pop(self, tx, ty, text, color, size=18, life=0.9, rise=34):
        self.pops.append([tx * T + T / 2, ty * T + 6, str(text), color, size, life, life, rise])

    def _tile_flash(self, tx, ty, color, life=0.2):
        self.tile_flashes.append([tx, ty, life, life, color])

    def _burst(self, tx, ty, color, n=10, speed=(40, 160), life=(0.25, 0.55), size=(2, 4.5)):
        self.particles.emit(tx * T + T / 2, ty * T + T / 2, n, color, speed=speed, life=life, size=size, drag=3.0)

    def _events(self, prev) -> None:
        """What a turn has brought: trophies at once, and everything there is to see and hear at its own moment (``beats``)."""
        w = self.w
        told = beats(w.events, w.px, w.py)
        w.events.clear()
        for _at, e, _by in told:
            self._trophies(e)
            if e[0] == "descend":                    # nothing follows you down the stairs
                self.beats, self.doomed, self._news = [], [], []
            elif e[0] == "death":
                self.doomed.append(e[1])
            elif e[0] == "hit":
                e[6].flash = 0.0                     # (and nobody is lit up before it hits)
        for at, e, by in told:
            if at <= 0.0:
                self._moment(e, by, prev)
            else:
                self.beats.append([at, e, by])
        self._feet()
        if w._low_oil_warned > self._warned:
            self.hear("ed_out" if w.oil <= 0 else "ed_low", (0.4, 0.75, 0.9)[w._low_oil_warned - 1], after=0.1)
        self._warned = w._low_oil_warned
        self._pulse = True
        if w.turn > len(self.story):
            self.story.append((w.depth, max(0, w.hp), w.max_hp, w.oil))
        late = max([at for at, e, _by in told if e[0] in ("hit", "hurt", "death", "heal")] + [n[0] for n in self._news], default=0.0)
        if late > 0:
            self._news.append([late, self._now()])
        if not w.alive and not self.ended:
            self._finish(False)
        elif w.won and not self.ended:
            self._finish(True)

    def _trophies(self, e) -> None:
        k = e[0]
        if k == "death" and e[1].kind == "boss1":
            self.unlock("warden_felled")
        elif k == "descend":
            if e[1] >= 2:
                self.unlock("going_down")
            if e[1] >= 5:
                self.unlock("halfway")
        elif k == "reveal":
            self.unlock("too_good")
        elif k == "won":
            self.unlock("out_of_the_dark")

    def health(self, who=None) -> int:
        """Somebody's health as far as you have seen: what is still on its way has not hurt anybody yet. Without ``who``, yours."""
        w = self.w
        if who is not None:
            return max(0, min(who.max_hp, who.hp + sum(e[3] for _t, e, _by in self.beats if e[0] == "hit" and e[6] is who)))
        return min(w.max_hp, self.hp_seen) if self._owed() else w.hp

    def _owed(self) -> bool:
        return any(e[0] in ("hurt", "heal") for _t, e, _by in self.beats)

    def _beat(self, dt: float) -> None:
        """Let come what is due."""
        due = [b for b in self.beats if b[0] <= dt]
        self.beats = [[b[0] - dt, *b[1:]] for b in self.beats if b[0] > dt]
        for _t, e, by in sorted(due, key=lambda b: b[0]):
            self._moment(e, by)
        w = self.w
        if not self._owed():
            self.hp_seen = w.hp
            if self._pulse and w.alive and w.hp <= w.max_hp * 0.3 and self.time - self.last_heartbeat > 1.0:
                self.last_heartbeat = self.time
                self.audio.play("heartbeat", 0.4)
                self.feel("heart")
            self._pulse = False
        for n in self._news:
            n[0] -= dt
        while self._news and self._news[0][0] <= 0:
            self._known = self._news.pop(0)[1]
        if not self._news:
            self._known = self._now()
        self._beat_best()

    def _moment(self, e, by=None, prev=None) -> None:
        """One thing happens, to be seen, heard and felt. ``by`` is what brought it about: a blow, a shot, a blast."""
        w, k = self.w, e[0]
        if k == "step":
            self.hear(sound.STEPS[self.realm], 0.5, self._vary(), cooldown=0.05)
            worn = sound.WORN[w.armour["tier"]]
            if worn:
                self.hear(worn, 0.6, self._vary(), after=0.03)
            self._tell("step")
        elif k == "bump":
            who, tx, ty = e[1], e[2], e[3]
            if who == "player":
                swing, _blow, pitch = sound.BLADES[w.weapon["tier"]]
                self.pbump = (tx - w.px, ty - w.py, 0.18)
                self.hear(swing, 0.6, pitch * self._vary())
            elif who.alive:
                who.bump = 0.2
                who.bx, who.by = tx - who.x, ty - who.y
                big = who.kind in ("brute", "boss1", "boss2")
                self.hear("ed_swing_big" if big else "ed_swing", 0.75 if big else 0.4, self._vary(), at=(who.x, who.y))
            self._tell("blow", who=who, to=(tx, ty))
        elif k == "hit":
            _, x, y, dmg, how, kind, who = e
            col = theme.AMBER if how == "crit" else ((255, 150, 90) if how == "fire" else theme.WHITE)
            self._pop(x, y, f"{dmg}{'!' if how == 'crit' else ''}", col, 28 if how == "crit" else 21, 1.0, 40)
            self._tile_flash(x, y, col if how != "hit" else (255, 255, 255))
            self._burst(x, y, data.MONSTERS[kind]["color"], 8 if how == "crit" else 5)
            who.flash = 0.15
            self._tell("hit", at=(x, y), foe=kind, how=how, who=who, dealt=dmg)
            if how == "fire":
                self.hear("ed_sear", 0.7, self._vary(), at=(x, y), cooldown=0.04)
            else:
                _swing, blow, pitch = sound.BLADES[w.weapon["tier"]]
                self.hear(blow, 0.8, pitch * self._vary(), at=(x, y))
                self.hear(sound.FLESH[kind], 0.9, self._vary(), at=(x, y))
                self.feel("crit" if how == "crit" else "hit")
            if how == "crit":
                self.shake.add(0.2)
                self.hitstop(0.05)
                self.hear("ed_crit", 0.9, at=(x, y))
        elif k == "hurt":
            self._hurt(e, by)
        elif k == "death":
            m = e[1]
            if m in self.doomed:
                self.doomed.remove(m)
            boss = m.kind.startswith("boss")
            self._tell("death", who=m)
            self._burst(m.x, m.y, data.MONSTERS[m.kind]["color"], 12 if boss else 7, speed=(60, 220))
            if boss:
                self.shake.add(0.8)
                self.hitstop(0.14)
                self.flash.trigger(theme.AMBER, 0.3)
                self.hear("ed_warden_down" if m.kind == "boss1" else "ed_eater_down", 1.0)
                self.feel("boss")
            else:
                self.hear("ed_gone", 0.7, self._vary(), at=(m.x, m.y))
                self.hear(sound.VOICES[m.kind], 0.45, 0.78, at=(m.x, m.y))
        elif k == "bolt":
            _, x0, y0, x1, y1, col = e
            life = flight(x0, y0, x1, y1)
            self.bolts.append([x0, y0, x1, y1, col, life, life])
            self._tell("bolt", line=(x0, y0, x1, y1, col), life=life)
            self.hear("ed_bolt" if col[2] > 200 else "ed_spit", 0.8, self._vary(), at=(x0, y0))
        elif k == "explode":
            _, x, y = e
            self._burst(x, y, (255, 150, 70), 16, speed=(80, 280), life=(0.3, 0.7), size=(3, 6))
            self._tell("explode", at=(x, y))
            self.particles.emit(x * T + T / 2, y * T + T / 2, 1, (255, 200, 120), speed=(0, 0), life=(0.35, 0.35), size=(T * 1.6, T * 1.6), end_size=0.15, kind="ring", drag=0)
            self.shake.add(0.35)
            self.flash.trigger((255, 170, 80), 0.2)
            self.hear("ed_blast", 1.0, self._vary(), at=(x, y))
            self.feel("blast", 1.0 / (1.0 + math.dist((x, y), (w.px, w.py)) / 6.0))
        elif k == "pickup":
            _, x, y, kind, n = e
            if kind == "gold":
                self._pop(x, y, f"+{n}", theme.AMBER, 18)
            self.hear(sound.FINDS[kind], 0.7, self._vary() if kind == "gold" else 1.0)
            self.feel("oil" if kind == "oil" else "find")
            self._burst(x, y, theme.AMBER, 6, speed=(30, 100))
            self._tell("pickup", at=(x, y), what=kind)
        elif k == "descend":
            self._descended(e[1], e[2])
        elif k == "drink":
            self.hear("ed_drink", 0.8)
            self.hear(sound.DRINKS[e[1]], 0.8, after=SWALLOW)
            self._burst(w.px, w.py, (180, 220, 255), 12)
            self._tell("drink", potion=e[1])
        elif k == "heal":
            _, _x, _y, n = e
            self.hp_seen += n
            x, y = w.px, w.py
            self._pop(x, y, f"+{n}", theme.GREEN, 20)
            self.particles.emit(x * T + T / 2, y * T + T / 2, 10, theme.GREEN, speed=(20, 80), angle=(240, 300), life=(0.5, 0.9), size=(2, 4), drag=1.5)
            self._tell("heal")
        elif k == "teleport":
            self.flash.trigger((150, 130, 255), 0.3)
            self._tell("teleport", left=prev)
            self.cam_snap = True
            self.prx, self.pry = float(w.px), float(w.py)
            self.path = []
            self.hear("ed_blink", 0.9)
            self.feel("spell")
        elif k == "mapped":
            self.flash.trigger((120, 220, 180), 0.15)
            self._tell("mapped", at=(w.px, w.py))
            self.hear("ed_map", 0.8)
            self.feel("spell")
        elif k == "fire":
            _, x, y = e
            self.particles.emit(x * T + T / 2, y * T + T / 2, 1, (255, 150, 70), speed=(0, 0), life=(0.4, 0.4), size=(T * 5, T * 5), end_size=0.1, kind="ring", drag=0)
            self._burst(x, y, (255, 140, 60), 18, speed=(80, 300), life=(0.3, 0.7))
            self._tell("fire", at=(x, y))
            self.shake.add(0.25)
            self.hear("ed_fire", 0.95)
            self.feel("fire")
        elif k == "reveal":
            self._tell("reveal", at=(e[1], e[2]))
            self._pop(e[1], e[2], "Mimic!", theme.RED, 22, 1.1)
            self.shake.add(0.2)
            self.hear("ed_v_mimic", 0.95, at=(e[1], e[2]))
            self.feel("sign")
        elif k == "alert":
            m = e[1]
            self._pop(m.x, m.y - 0.4, "!", theme.AMBER, 22, 0.8, 18)
            seen = w.monster_visible(m)
            self.hear(sound.VOICES[m.kind] if seen else "ed_stir", 0.75, self._vary() if seen else 1.0, at=(m.x, m.y))
            if m.kind.startswith("boss"):
                self.feel("sign")
            self._tell("alert", who=m)
        elif k == "windup":
            m = e[1]
            self._pop(m.x, m.y - 0.4, "!!", theme.RED, 24, 0.9, 18)
            low = m.kind == "boss1" and m.wind
            self.hear("ed_horns" if low else "ed_rear", 0.95, at=(m.x, m.y))
            if m.kind in ("brute", "boss2"):
                self.hear(sound.VOICES[m.kind], 0.6, 1.12, at=(m.x, m.y))
            self.feel("sign")
        elif k == "charge":
            m = e[1]
            self.hear("ed_charge", 1.0, at=(m.x, m.y))
            self.shake.add(0.15)
            self.feel("charge")
            self._tell("charge", who=m)
        elif k == "fuse":
            self.hear("ed_hiss_on", 0.95, at=(e[1].x, e[1].y))
            self.feel("sign")
        elif k == "summon":
            self._burst(e[1], e[2], (220, 110, 200), 10)
            self._tell("summon", at=(e[1], e[2]))
            self.hear("ed_summon", 0.7, at=(e[1], e[2]), cooldown=0.1)
            caller = by[6].kind if by and by[0] == "hit" and by[6].alive else "summoner"
            self.hear(sound.VOICES[caller], 0.8, at=(e[1], e[2]), cooldown=0.5)
        elif k == "drain":
            self.flash.trigger((20, 10, 40), 0.25)
            self._tell("drain")
            self.hear("ed_drain" if by and by[0] == "bump" else "ed_swallow", 0.9)
            self.feel("drain")
        elif k == "poison":
            self.hurt_flash = max(self.hurt_flash, 0.4)
            self._tell("sicken")
        elif k == "dark":
            # the empty lantern bites: a violet cue so the player can tell it from a monster's blow
            self._pop(w.px, w.py - 0.7, "The dark", theme.VIOLET, 15, 1.0, 20)
            self.flash.trigger((40, 20, 70), 0.3)
            self._tell("dark")
        elif k == "warn":
            title = "The Warden waits below" if e[1] == 5 else "The Lantern Eater waits below"
            self.notice = [title, "Heal up first. Step on the stairs again to go down.", 4.0, 4.0]
            self.hear("ed_warn", 0.8)
            self.feel("sign")
        elif k == "boss_dead":
            self.flash.trigger(theme.AMBER, 0.35)
        elif k == "open":
            self.hear("ed_chest", 0.8, at=(e[1], e[2]))
            self.feel("chest")
            self._burst(e[1], e[2], theme.AMBER, 12)
            self._tell("open", at=(e[1], e[2]))
        elif k == "equip":
            self.hear(sound.FINDS[e[1]], 0.8)
            self.feel("find")
            self._tell("equip")
        elif k == "dead":
            self.hitstop(0.1)
            self.flash.trigger(theme.RED, 0.4)
            self.shake.add(0.8)
            self.hear("ed_dead", 1.0)
            self.feel("dead")
        elif k == "tread":                           # somebody heavy sets a foot down
            m = e[1]
            if m.alive and w.monster_visible(m):
                self._tell("tread", who=m)
                self.feel("tread", clamp(1.2 - math.dist((m.x, m.y), (w.px, w.py)) / 6.0))
        elif k == "won":
            self.flash.trigger(theme.AMBER, 0.35)
            self.hear("ed_won", 0.9)
            self.feel("won")

    def _hurt(self, e, by) -> None:
        """It reaches you: a blow, a shot, a blast, or something slower."""
        w, amt = self.w, e[3]
        self.hp_seen = max(int(w.alive), self.hp_seen - amt)
        cause = by[0] if by else ""
        x, y = w.px, w.py
        self._pop(x, y, f"-{amt}", (255, 110, 110), 26, 1.0, 40)
        self._tile_flash(x, y, theme.RED, 0.28)
        if cause == "poison":
            self.hurt_flash = max(self.hurt_flash, 0.6)
            self.hear("ed_sick", 0.7, self._vary())
            self.feel("sick")
            return
        self.hurt_flash = 1.0
        self.shake.add(0.2)
        self.flash.trigger(theme.RED, 0.07)
        if cause == "dark":
            self.hear("ed_bite", 0.9)
            self.feel("bite")
            self._tell("hurt", amount=amt, side=None)
            return
        if cause == "bolt":
            self.hear("ed_bolt_hit" if by[5][2] > 200 else "ed_spit_hit", 0.8, self._vary())
        self.hear("ed_hurt", clamp(0.5 + 0.05 * amt), self._vary(), cooldown=0.04)
        if cause == "bump" and w.armour["tier"] >= 3:
            self.hear("ed_ring", 0.6, self._vary())
        self.feel("hurt", clamp(0.45 + 0.07 * amt))
        side = {"bump": lambda: (by[1].x, by[1].y), "bolt": lambda: by[1:3], "explode": lambda: by[1:3]}.get(cause, lambda: None)()
        self._tell("hurt", amount=amt, side=side)

    def _descended(self, depth: int, up: bool) -> None:
        w = self.w
        self.floor_banner = [f"Floor {depth}", 2.2, 2.2]
        self.floor_sub = ("Back up. Rest here, then try again." if up else "")
        self.notice = None
        self.tile_flashes.clear()
        self.cam_snap = True
        self.pops.clear()
        self.bolts.clear()
        self.particles.clear()
        self.path = []
        self.prx, self.pry = float(w.px), float(w.py)
        self.mini.fill((0, 0, 0, 0))
        self.mini_done = bytearray(dungeon.W * dungeon.H)
        self.refresh_mini()
        self._been = {}
        self._tell("floor", up=up)
        if depth > 1:
            self.flash.trigger((255, 220, 150), 0.2)
            self.hear("ed_down", 0.8, 1.12 if up else 1.0)
            self.hear("ed_arrive", 0.7, after=0.55)
            self.feel("stairs")

    # ------------------------------------------------------------------ what moments sound and feel like
    @property
    def realm(self) -> str:
        """The realm the floor is in, as ``sound`` calls it."""
        d = self.w.depth
        return "undercroft" if d <= 3 else "hollow" if d <= 5 else "sunken" if d <= 8 else "ember"

    def _make_sounds(self) -> None:
        a = self.audio
        for name, recipe in sound.SHOTS.items():
            a.define(name, recipe)
        a.warm(*sound.SOON, "heartbeat")
        self._loops = sound.loops()
        first = (sound.air(self.realm), "ed_burn")
        a.prepare_loops({k: self._loops[k] for k in sorted(self._loops, key=lambda k: k not in first)})      # what is heard first, first
        self._ear = random.Random(self.w.seed + 0.25)   # what is heard has a chance of its own, never the run's
        self._air: dict[str, float] = {}                # how loud each realm is just now
        self._gutter = self._dark = self._hiss = 0.0    # how far the flame has gone to guttering, and out; and how loud a fuse is
        self._loom = {"boss1": 0.0, "boss2": 0.0}
        self._far_t, self._snore_t = self._ear.uniform(5.0, 9.0), self._ear.uniform(1.0, 2.5)
        self._soon: list = []                           # sounds on their way: [seconds, name, volume, pitch, pan]
        self._felt = [0, 0.0]                           # how much what the gamepad does now matters, and for how long still
        self._been: dict[int, tuple] = {}               # where everybody was a turn ago
        self._warned = 0
        self.hear("ed_arrive", 0.7, after=0.2)

    def feel(self, kind: str, k: float = 1.0) -> None:
        """Shake the gamepad for a moment, ``k`` as hard as it can be, unless something that matters more is still doing so."""
        low, high, ms, weight = RUMBLE[kind]
        if self._felt[1] > 0.0 and weight < self._felt[0]:
            return
        self._felt = [weight, ms / 1000.0]
        self.input.rumble(low * k, high * k, ms)

    def hear(self, name: str, volume: float, pitch: float = 1.0, at: tuple | None = None, after: float = 0.0, cooldown: float = 0.0) -> None:
        """Play a sound, now or ``after`` some seconds: from a tile of the floor (``at``), or else from where you stand."""
        pan = 0.0
        if at is not None:
            dx, away = at[0] - self.w.px, math.dist(at, (self.w.px, self.w.py))
            pan = clamp(dx / HEARD, -1.0, 1.0) * 0.8
            volume /= 1.0 + (away / NEAR) ** 2
        if after > 0.0:
            self._soon.append([after, name, volume, pitch, pan])
        else:
            self.audio.play(name, volume, pitch=pitch, pan=pan, cooldown=cooldown)

    def _vary(self) -> float:
        """No two of them sound quite alike. (Only three pitches: each is worked out once and kept.)"""
        return self._ear.choice((0.96, 1.0, 1.04))

    def _feet(self) -> None:
        """Whoever you see moving is heard moving: the nearest three of them. Nobody is ever heard whom you could not see."""
        w = self.w
        was, self._been = self._been, {m.uid: (m.x, m.y) for m in w.mons if m.alive and not m.disguised}
        went = [m for m in w.mons if m.alive and m.kind in sound.FEET and was.get(m.uid, (m.x, m.y)) != (m.x, m.y) and w.monster_visible(m)]
        for i, m in enumerate(sorted(went, key=lambda m: math.dist((m.x, m.y), (w.px, w.py)))[:3]):
            name, volume, pitch = sound.FEET[m.kind]
            self.hear(name, volume, pitch * self._vary(), at=(m.x, m.y), after=0.06 + 0.05 * i)
            if name == "ed_tread":
                self.beats.append([0.1, ("tread", m), None])

    def _sounds(self, dt: float) -> None:
        """What goes on and on: the realm, the flame or what comes instead of it, a fuse, a boss that breathes. Then something
        far off now and then, somebody asleep, and whatever was on its way."""
        a, w, loops = self.audio, self.w, self._loops
        self._felt[1] = max(0.0, self._felt[1] - dt)
        self._air.setdefault(self.realm, 0.0)
        for name, level in list(self._air.items()):
            here = name == self.realm
            level = self._air[name] = approach(level, 1.0 if here else 0.0, dt * (0.8 if here else 1.2))
            if level > 0.0:
                a.loop(sound.air(name), loops[sound.air(name)], sound.BED_LEVEL[name] * level)
            elif not here:
                del self._air[name]
        self._gutter = approach(self._gutter, 1.0 if w.oil < data.WARN_OIL else 0.0, dt * 1.5)
        self._dark = approach(self._dark, 1.0 if w.oil <= 0 or not w.alive else 0.0, dt * 0.9)
        lit = 1.0 - self._dark
        for key, k in (("ed_burn", sound.FLAME * (1.0 - self._gutter) * (0.55 + 0.45 * w.oil / data.OIL_MAX) * lit), ("ed_gutter", sound.FLAME * 1.15 * self._gutter * lit), ("ed_dark", sound.DARK * self._dark * w.alive)):
            if k > 0.0:
                a.loop(key, loops[key], k)
        seen = [m for m in w.mons if m.alive and not m.disguised and w.monster_visible(m)] if w.alive else []
        lit_fuse = min((m for m in seen if m.kind == "bloat" and m.fuse), key=lambda m: math.dist((m.x, m.y), (w.px, w.py)), default=None)
        self._hiss = approach(self._hiss, 1.0 if lit_fuse else 0.0, dt * 6)
        if self._hiss > 0.0:
            a.loop("ed_fuse", loops["ed_fuse"], sound.FUSE * self._hiss, self._side(lit_fuse))
        for kind, key in (("boss1", "ed_warden"), ("boss2", "ed_eater")):
            boss = next((m for m in seen if m.kind == kind), None)
            far = 1.0 if boss is None else 1.0 + (math.dist((boss.x, boss.y), (w.px, w.py)) / NEAR) ** 2
            self._loom[kind] = approach(self._loom[kind], 0.0 if boss is None else (1.0 if boss.awake else 0.45) / far, dt * 1.5)
            if self._loom[kind] > 0.0:
                a.loop(key, loops[key], sound.LOOM * self._loom[kind], self._side(boss))
        awake = [m for m in seen if m.awake]
        a.intensity = clamp(0.12 + 0.3 * bool(awake) + 0.05 * len(awake) + 0.5 * any(m.kind.startswith("boss") for m in awake)) if w.alive else 0.0
        self._far_t -= dt
        if self._far_t <= 0.0:
            what, least, most = sound.FAR[self.realm]
            self._far_t = self._ear.uniform(least, most)
            name, volume = self._ear.choice(what)
            if not self.over:
                a.play(name, volume, pitch=self._ear.choice((0.94, 1.0, 1.06)), pan=self._ear.uniform(-0.8, 0.8))
        self._snore_t -= dt
        if self._snore_t <= 0.0:
            self._snore_t = self._ear.uniform(2.2, 3.8)
            asleep = [m for m in seen if not m.awake and m.kind != "wraith" and math.dist((m.x, m.y), (w.px, w.py)) < 7]
            if asleep and not self.over:
                m = self._ear.choice(asleep)
                self.hear("ed_snore", 1.0 if m.kind.startswith("boss") else 0.7, {"boss1": 0.7, "boss2": 0.55, "brute": 0.8, "scuttler": 1.3, "imp": 1.3}.get(m.kind, 1.0), at=(m.x, m.y))
        for it in self._soon:
            it[0] -= dt
        for _t, name, volume, pitch, pan in [it for it in self._soon if it[0] <= 0.0]:
            a.play(name, volume, pitch=pitch, pan=pan)
        self._soon = [it for it in self._soon if it[0] > 0.0]

    def _side(self, m) -> float:
        return 0.0 if m is None else clamp((m.x - self.w.px) / HEARD, -1.0, 1.0) * 0.8

    def _finish(self, won: bool) -> None:
        w = self.w
        self.ended = True
        self.score = self._score_now()
        # the score formula, shown as its parts so the total is no mystery (there is room for four: the turns give way to a boss)
        stats = [("Depth x 1,000", f"{w.score_depth * 1000:,}"), ("Gold", f"+{w.gold:,}"), ("Kills x 50", f"+{w.kills * 50:,}")]
        if w.bosses:
            stats.insert(1, ("Bosses x 1,000", f"+{w.bosses * 1000:,}"))
        else:
            stats.append(("Turns", f"{w.turn:,}"))
        deepest = self.data.get("deepest")
        self.data["deepest"] = {**(deepest if isinstance(deepest, dict) else {}), self.mode or "Normal": max(self.deepest, w.max_depth)}
        self.save()
        title, tip = self.ending()
        self.game_over(self.score, won=won, title=title, subtitle=tip, stats=stats, delay=LOOK_FOR if self.view is not None else 1.2 if won else 1.3)

    # ------------------------------------------------------------------ the end of a run
    skip_after = SKIP_AFTER

    @property
    def killer(self) -> str:
        """Who or what it was, as ``HELPS`` calls it; "dark" for the dark."""
        by = self.w.last_hit_by
        if by == "an exploding Powder Keg":
            return "bloat"
        return next((k for k in data.MONSTERS if data.some(k) == by), "poison" if by == "poison" else "dark")

    def ending(self) -> tuple[str, str]:
        """How the run went, in a few words, and what would help the next one."""
        w, n, before = self.w, self.score, self.before
        best = "your best" if self.daily is None else "today's best"
        if w.won:
            return "Out of the dark", f"Ten floors in {w.turn:,} turns, with {w.hp} health left."
        if before is not None and n > before:
            return "Your best yet" if self.daily is None else "Today's best", self.advice()
        if before is not None and n >= before * (1.0 - CLOSE):
            return ("So close", f"{before - n:,} more to reach {best}.") if n < before else (f"Level with {best}", "One more creature would have beaten it.")
        return f"Lost in {PLACES[self.realm]}", self.advice()

    def advice(self) -> str:
        """What would have helped: the first of these that fits."""
        w, killer = self.w, self.killer
        potions = [it["id"] for it in w.inv if it["k"] == "potion"]
        scrolls = [it["id"] for it in w.inv if it["k"] == "scroll"]
        new = [p for p in potions if p not in w.known]
        if "heal" in potions and "heal" in w.known:
            return "You still had a potion of Healing."
        if killer == "dark":
            return f"One flask of oil burns for {round(data.OIL_FLASK / data.OIL_PER_TURN)} turns. Take every one that you see."
        if "teleport" in scrolls:
            return "You still had a scroll of Teleport. It takes you out of any fight."
        if "fire" in scrolls and killer in data.MONSTERS:
            return "You still had a scroll of Fire. It burns whoever you see."
        if new and "heal" not in w.known:
            return f"You never tried the {'potion' if len(new) == 1 else f'{len(new)} potions'} you carried. Many of them heal."
        return HELPS[killer]

    def _look_on(self) -> None:
        """How the run went is up for a look, in the engine window: a press goes on to the results, and R starts again without
        them."""
        if self.view is None or self._results is None:
            return
        if self.over_t > 0.6 and self.input.pressed("restart"):
            self.input.consume()
            self.restart()
        elif self.over_t > SKIP_AFTER and (self.input.any_pressed() or self.input.pressed("pause")):
            self.input.consume()
            self._results_delay = 0.0

    # ------------------------------------------------------------------ tween / camera
    def _tween(self, dt: float) -> None:
        w = self.w
        k = 1 - math.exp(-24 * dt)
        self.prx += (w.px - self.prx) * k
        self.pry += (w.py - self.pry) * k
        bx, by, bt = self.pbump
        if bt > 0:
            self.pbump = (bx, by, max(0.0, bt - dt))
        for m in w.mons:
            dx, dy = m.x - m.rx, m.y - m.ry
            far = max(abs(dx), abs(dy))
            j = min(k, RUSH * dt / far) if far > 1.2 else k      # (a charge is run, a tile after the other)
            m.rx += dx * j
            m.ry += dy * j
            if m.bump > 0:
                m.bump = max(0.0, m.bump - dt)
            if m.flash > 0:
                m.flash = max(0.0, m.flash - dt)
        tx = self.prx * T + T / 2 - WIDTH / 2
        ty = self.pry * T + T / 2 - HEIGHT / 2
        tx = clamp(tx, -80, dungeon.W * T - WIDTH + 80)
        ty = clamp(ty, -80, dungeon.H * T - HEIGHT + 80)
        if self.cam_snap:
            self.cam = [tx, ty]
            self.cam_snap = False
        else:
            self.cam[0] = damp(self.cam[0], tx, 9, dt)
            self.cam[1] = damp(self.cam[1], ty, 9, dt)
        self.rad_show = damp(self.rad_show, w.light_radius(), 4, dt)
        for p in self.pops:
            p[5] -= dt
            p[1] -= p[7] * dt
        self.pops = [p for p in self.pops if p[5] > 0]
        for f in self.tile_flashes:
            f[2] -= dt
        self.tile_flashes = [f for f in self.tile_flashes if f[2] > 0]
        if self.notice:
            self.notice[2] -= dt
            if self.notice[2] <= 0:
                self.notice = None
        for b in self.bolts:
            b[5] -= dt
        self.bolts = [b for b in self.bolts if b[5] > 0]

    # ------------------------------------------------------------------ minimap
    def refresh_mini(self) -> None:
        w = self.w
        f = w.floor
        W = dungeon.W
        self.w.new_explored = False
        for i in range(W * dungeon.H):
            if w.explored[i] and not self.mini_done[i]:
                self.mini_done[i] = 1
                x, y = i % W, i // W
                t = f.tiles[i]
                if t == dungeon.WALL:
                    col = (40, 46, 72, 255)
                elif t == dungeon.DOWN:
                    col = (255, 205, 100, 255)
                else:
                    col = (120, 130, 175, 255)
                pygame.draw.rect(self.mini, col, (x * 3, y * 3, 3, 3))

    # ================================================================== drawing
    def draw(self, surf):
        w = self.w
        ox, oy = self.shake.offset
        surf.fill((6, 7, 14))
        self._draw_world(surf, ox, oy)
        self._draw_hud(surf)
        if self.notice and self.floor_banner is None:
            title, sub, left, total = self.notice
            a = clamp(min((total - left) * 5, left * 2.5, 1.0))
            hud.banner(surf, title, (WIDTH // 2, 190), 26, sub=sub, alpha=int(255 * a))
        if self.map_mode == 1:
            self._draw_big_map(surf)
        if self.inv_open:
            self._draw_inventory(surf)
        self.flash.draw(surf)
        self._draw_hover(surf)
        if w.turn < 12 and not self.over and not self.inv_open and self.map_mode != 1 and self.floor_banner is None:
            self._draw_hint(surf)

    # ------------------------------------------------------------------ world
    def _level(self, dist: float, rad: float) -> int:
        b = 1.0 - (dist / (rad + 0.9)) ** 1.5
        if b <= 0:
            return 1
        return 1 + int(b * (LEVELS - 2.01))

    def _draw_world(self, surf, ox, oy):
        w = self.w
        f = w.floor
        t = self.time
        low = max(0.0, 1.0 - w.oil / 40.0)
        flick = (0.16 + 0.35 * low) * math.sin(t * 9) * 0.5 + (0.1 + 0.3 * low) * math.sin(t * 5.3 + 1)
        rad = max(1.2, self.rad_show + flick)
        camx, camy = self.cam[0] - ox, self.cam[1] - oy
        x0, y0 = max(0, int(camx // T)), max(0, int(camy // T))
        x1, y1 = min(dungeon.W, int((camx + WIDTH) // T) + 1), min(dungeon.H, int((camy + HEIGHT) // T) + 1)
        vis = w.visible
        expl = w.explored
        W = dungeon.W
        tiles = f.tiles
        variant = f.variant
        blit = surf.blit
        for ty in range(y0, y1):
            row = ty * W
            sy = ty * T - camy
            for tx in range(x0, x1):
                i = row + tx
                if not expl[i]:
                    continue
                d = vis.get((tx, ty))
                lvl = 0 if d is None else self._level(d, rad)
                blit(art.tile(tiles[i], variant[i], lvl), (tx * T - camx, sy))
        # items (remembered ones are dimmed)
        for (ix, iy), it in w.items.items():
            if not expl[iy * W + ix] or not (x0 <= ix < x1 and y0 <= iy < y1):
                continue
            d = vis.get((ix, iy))
            lvl = 0 if d is None else self._level(d, rad)
            look = w.look.get(it.d.get("id")) if it.k == "potion" else None
            img = art.item_surface(it.k, it.d, look, 28)
            if lvl < LEVELS:
                img = art.dim(img, lvl)
            bob = math.sin(t * 3 + ix) * 1.5 if d is not None else 0
            blit(img, (ix * T - camx + 6, iy * T - camy + 8 + bob))
        self._draw_danger(surf, camx, camy)
        # creatures
        for m in sorted([*w.mons, *self.doomed], key=lambda q: q.ry):
            if not (m.alive or m in self.doomed) or not w.monster_visible(m):
                continue
            d = vis.get((m.x, m.y))
            lvl = LEVELS - 1 if d is None else self._level(d, rad)
            state = 0
            if m.kind == "mimic":
                state = 0 if m.disguised else 1
            elif m.kind == "bloat":
                state = 1 if m.fuse else 0
            img = art.creature(m.kind, state, lvl, m.flash > 0)
            px, py = m.rx * T - camx, m.ry * T - camy
            if m.bump > 0:
                u = 1 - m.bump / 0.2
                off = math.sin(u * math.pi) * 0.4 * T
                n = math.hypot(m.bx, m.by) or 1
                px += m.bx / n * off
                py += m.by / n * off
            if not m.awake and not m.disguised:
                py += 3   # sleepers slump
            else:
                py += math.sin(t * 3 + m.uid) * 1.2
            if m.kind.startswith("boss"):
                px -= 10
                py -= 14
            if m.kind == "wraith":
                py += math.sin(t * 2 + m.uid) * 3
            blit(img, (px, py))
            if not m.awake and not m.disguised and m.kind != "mimic":
                draw_vtext(surf, "Z", (px + 30, py + 2), 12, (200, 210, 255), anchor="center")
            if m.wind or m.rear:
                draw_vtext(surf, "!", (px + T / 2, py - 8), 16, theme.RED, anchor="center")
            if self.health(m) < m.max_hp and not m.disguised:
                bw = 30 if not m.kind.startswith("boss") else 50
                bx = px + (T if not m.kind.startswith("boss") else 60) / 2 - bw / 2
                by = py - 4
                pygame.draw.rect(surf, (10, 12, 20), (bx - 1, by - 1, bw + 2, 6))
                pygame.draw.rect(surf, theme.RED, (bx, by, int(bw * clamp(self.health(m) / m.max_hp)), 4))
        # player
        if w.alive:
            px, py = self.prx * T - camx, self.pry * T - camy
            bx, by, bt = self.pbump
            if bt > 0:
                u = 1 - bt / 0.18
                off = math.sin(u * math.pi) * 0.38 * T
                n = math.hypot(bx, by) or 1
                px += bx / n * off
                py += by / n * off
            py += math.sin(t * 4) * 1.0
            blit(art.creature("player", 0, LEVELS, self.hurt_flash > 0.6), (px, py))
        for tx, ty, life, total, col in self.tile_flashes:
            self._tint_tile(surf, (tx * T - camx, ty * T - camy), col, 150 * life / total)
        # bolts
        for x0b, y0b, x1b, y1b, col, life, mx in self.bolts:
            u = 1 - life / mx
            a = (x0b * T + T / 2 - camx, y0b * T + T / 2 - camy)
            b = (x1b * T + T / 2 - camx, y1b * T + T / 2 - camy)
            head = (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
            tail = (a[0] + (b[0] - a[0]) * max(0, u - 0.4), a[1] + (b[1] - a[1]) * max(0, u - 0.4))
            pygame.draw.line(surf, col, tail, head, 5)
            pygame.draw.line(surf, theme.WHITE, tail, head, 2)
        # particles and floating numbers live in world pixels
        self.particles.draw(surf, (-camx, -camy))
        for x, y, text, color, size, life, mx, _ in self.pops:
            a = int(255 * min(1.0, life / mx * 2.2))
            draw_vtext(surf, text, (x - camx, y - camy), size, color, anchor="center", weight=1.1, alpha=a, shadow=True)
        # the lantern: a warm additive glow that follows the player
        gp = (self.prx * T + T / 2 - camx, self.pry * T + T / 2 - camy)
        r = int(rad * T * 1.15) // 16 * 16 + 16
        surf.blit(art.glow_disc(r), (gp[0] - r, gp[1] - r), special_flags=pygame.BLEND_ADD)
        # hovered tile outline
        if self.hover_tile is not None and self.input.last_device == "mouse":
            tx, ty = self.hover_tile
            if 0 <= tx < dungeon.W and 0 <= ty < dungeon.H and w.explored[ty * W + tx]:
                draw.outline_rect(surf, (tx * T - camx + 1, ty * T - camy + 1, T - 2, T - 2), (255, 255, 255, 140), 5, 2)
        # queued path markers
        for (tx, ty) in self.path:
            pygame.draw.circle(surf, (255, 214, 120), (tx * T - camx + T / 2, ty * T - camy + T / 2), 3)

    def _tint_tile(self, surf, pos, color, alpha: float) -> None:
        """A one-tile colour wash. The surfaces are cached per colour; only the alpha changes."""
        key = tuple(color[:3])
        img = self._tint.get(key)
        if img is None:
            img = self._tint[key] = pygame.Surface((T, T), pygame.SRCALPHA)
            img.fill((*key, 255))
        img.set_alpha(int(max(0, min(255, alpha))))
        surf.blit(img, pos)

    def _draw_danger(self, surf, camx, camy) -> None:
        """Mark where a wound-up blow or a charge is about to land, so it can be dodged on purpose."""
        w = self.w
        pulse = 105 + 45 * math.sin(self.time * 10)
        for m in w.mons:
            if not m.alive or not w.monster_visible(m):
                continue
            if m.kind == "boss1" and m.wind:
                x, y = m.x, m.y
                for _ in range(5):
                    x, y = x + m.wdir[0], y + m.wdir[1]
                    if not w.floor.walkable(x, y):
                        break
                    self._tint_tile(surf, (x * T - camx, y * T - camy), theme.RED, pulse)
            elif (m.rear or (m.kind == "brute" and m.wind)) and max(abs(m.x - w.px), abs(m.y - w.py)) <= 1:
                self._tint_tile(surf, (w.px * T - camx, w.py * T - camy), theme.RED, pulse)

    # ------------------------------------------------------------------ HUD
    def _bar(self, surf, rect, frac, color):
        hud.bar(surf, rect, clamp(frac), color)

    def _draw_hud(self, surf):
        w = self.w
        # status tile
        panel = pygame.Rect(MARGIN, MARGIN, 300, 100)
        hud.tile(surf, panel)
        hp = self.health()
        hp_frac = hp / w.max_hp
        icons.draw_icon(surf, "heart", (panel.x + 26, panel.y + 24), 20, theme.RED)
        low_hp = hp_frac < 0.3
        self._bar(surf, (panel.x + 46, panel.y + 19, 150, 10), hp_frac,
                  theme.RED if not low_hp or int(self.time * 4) % 2 else (255, 150, 150))
        draw_vtext(surf, f"{hp}/{w.max_hp}", (panel.right - 16, panel.y + 24), 15, theme.TEXT, anchor="midright",
                   weight=1.15)
        oil_frac = w.oil / data.OIL_MAX
        icons.draw_icon(surf, "bulb", (panel.x + 26, panel.y + 52), 20, theme.AMBER)
        ocol = theme.AMBER if oil_frac > 0.25 else (theme.RED if int(self.time * 5) % 2 else (255, 170, 120))
        self._bar(surf, (panel.x + 46, panel.y + 47, 150, 10), oil_frac, ocol)
        draw_vtext(surf, f"{int(w.oil)}", (panel.right - 16, panel.y + 52), 15,
                   theme.TEXT if oil_frac > 0.25 else theme.RED, anchor="midright", weight=1.15)
        lo, hi = w.atk_range
        draw_text(surf, f"Attack {lo}-{hi}", (panel.x + 16, panel.y + 80), 14, theme.TEXT_DIM, anchor="midleft")
        draw_text(surf, f"Defence {w.defence}", (panel.x + 112, panel.y + 80), 14, theme.TEXT_DIM, anchor="midleft")
        # status effects, shown as text so they do not rely on colour alone
        sx = panel.x + 204
        for label, n, col in (("Poison", w.poison, theme.GREEN), ("Dim", w.murk, theme.VIOLET),
                              ("Sight", w.clarity, theme.CYAN)):
            if n > 0:
                txt = f"{label} {n}"
                draw_text(surf, txt, (sx, panel.y + 80), 13, col, anchor="midleft")
                sx += measure(txt, 13, 0.9) + 8
        # depth / gold tile
        right = pygame.Rect(WIDTH - MARGIN - 240, MARGIN, 240, 92)
        hud.tile(surf, right)
        draw_vtext(surf, f"Floor {w.depth} / {data.MAX_DEPTH}", (right.x + 16, right.y + 24), 18, theme.TEXT,
                   anchor="midleft", weight=1.2)
        draw_text(surf, f"Score {self.told[1]:,}", (right.x + 16, right.y + 52), 14, theme.TEXT, anchor="midleft")
        draw_text(surf, f"Gold {w.gold}", (right.x + 16, right.y + 74), 14, theme.TEXT_DIM, anchor="midleft")
        draw_text(surf, f"Kills {self.told[2]}", (right.x + 108, right.y + 74), 14, theme.TEXT_DIM, anchor="midleft")
        if self.daily_run:
            draw_vtext(surf, "DAILY", (right.right - 16, right.y + 24), 10, theme.TEXT_FAINT, anchor="midright",
                       weight=1.05)
        self._draw_lantern_warning(surf, panel)
        self._draw_boss_bar(surf)
        # minimap
        if self.map_mode == 0:
            r = MINI
            hud.tile(surf, r.inflate(12, 12), 215)
            surf.blit(self.mini, r.topleft)
            # flasks seen earlier stay marked, so the way to oil is easy to find in the dark
            for (ix, iy), it in w.items.items():
                if it.k == "oil" and w.explored[iy * dungeon.W + ix]:
                    pygame.draw.rect(surf, theme.AMBER, (r.x + ix * 3, r.y + iy * 3, 3, 3))
            if int(self.time * 2.5) % 2 == 0:
                pygame.draw.rect(surf, theme.WHITE, (r.x + w.px * 3 - 1, r.y + w.py * 3 - 1, 5, 5))
            for m in w.mons:
                if m.alive and (m.x, m.y) in w.visible and not m.disguised:
                    pygame.draw.rect(surf, theme.RED, (r.x + m.x * 3, r.y + m.y * 3, 3, 3))
        # log
        hud.tile(surf, LOG_RECT, 190)
        # newest message at the bottom; long ones wrap onto a second line instead of being cut off
        rows = []
        for age, (text, col, times) in enumerate(reversed(self.told[0])):
            if times > 1:
                text = f"{text}  x{times}"
            for ln in reversed(wrap(text, 15, LOG_RECT.w - 28)):
                rows.append((ln, col, age))
            if len(rows) >= LOG_LINES:
                break
        for i, (ln, col, age) in enumerate(reversed(rows[:LOG_LINES])):
            draw_text(surf, ln, (LOG_RECT.x + 14, LOG_RECT.y + 8 + i * 22 + 10), 15, col, anchor="midleft",
                      alpha=max(110, 255 - age * 45))
        # quickbar: hover is shown by a lighter fill, not an outline
        for i in range(data.INV_SLOTS):
            r = self._slot_rect(i)
            hov = self.hover_slot == i
            hud.tile(surf, r, 235, theme.SURFACE_3 if hov else theme.SURFACE)
            if i < len(w.inv):
                it = w.inv[i]
                look = w.look.get(it.get("id")) if it["k"] == "potion" else None
                img = art.item_surface(it["k"], it, look, 28)
                surf.blit(img, img.get_rect(center=r.center))
                if it is w.weapon or it is w.armour:
                    draw_vtext(surf, "E", (r.right - 8, r.y + 8), 10, theme.GREEN, anchor="center", weight=1.05)
            draw_vtext(surf, str(i + 1), (r.x + 8, r.y + 8), 10, theme.TEXT_FAINT, anchor="center", weight=1.05)
        # action buttons
        for name, r in BTN_RECTS.items():
            hov = self.hover_btn == name
            hud.tile(surf, r, 235, theme.SURFACE_3 if hov else theme.SURFACE)
            icon = {"wait": "timer", "get": "down", "bag": "list", "map": "grid"}[name]
            icons.draw_icon(surf, icon, (r.centerx, r.y + 18), 20, theme.TEXT if hov else theme.TEXT_DIM)
            draw_vtext(surf, name.upper(), (r.centerx, r.bottom - 12), 10, theme.TEXT_FAINT, anchor="center",
                       weight=1.05)
        # floor banner
        if self.floor_banner:
            text, left, total = self.floor_banner
            t = 1 - left / total
            a = clamp(min(t * 5, left * 2.5, 1.0))
            sub = self.floor_sub or ("The lantern flickers. Find the stairs." if w.depth == 1 else (
                "A boss sleeps near the exit. The way back up is behind you." if w.depth in (5, 10) else ""))
            hud.banner(surf, text, (WIDTH // 2, 190), 30, sub=sub, alpha=int(255 * a))

    def _draw_lantern_warning(self, surf, panel) -> None:
        """Count down the light before it goes out, and the dark's sting after, so neither is a surprise."""
        w = self.w
        if w.oil > data.WARN_OIL:
            return
        strip = pygame.Rect(panel.x, panel.bottom + 8, panel.w, 36)
        hud.tile(surf, strip)
        blink = int(self.time * 3) % 2 == 0
        icons.draw_icon(surf, "bulb", (strip.x + 26, strip.centery), 18, theme.RED if blink else theme.AMBER)
        if w.oil > 0:
            msg = f"Lantern dies in {w.light_turns} turns"
        else:
            msg = f"The dark: -1 health in {w.dark_in} turns"
        draw_text(surf, msg, (strip.x + 46, strip.centery), 14, theme.TEXT, anchor="midleft", max_width=strip.w - 56)

    def _draw_boss_bar(self, surf) -> None:
        w = self.w
        boss = next((m for m in w.mons if m.alive and m.kind.startswith("boss") and m.awake and w.monster_visible(m)),
                    None)
        if boss is None:
            return
        rect = pygame.Rect(0, 0, 380, 50)
        rect.midtop = (WIDTH // 2, MARGIN)
        hud.tile(surf, rect)
        draw_vtext(surf, data.MONSTERS[boss.kind]["name"], (rect.x + 16, rect.y + 17), 13, theme.TEXT, anchor="midleft",
                   weight=1.2)
        draw_vtext(surf, f"{boss.hp} / {boss.max_hp}", (rect.right - 16, rect.y + 17), 13, theme.TEXT_DIM,
                   anchor="midright", weight=1.1)
        self._bar(surf, (rect.x + 16, rect.y + 31, rect.w - 32, 10), boss.hp / boss.max_hp, theme.RED)

    def _slot_rect(self, i: int) -> pygame.Rect:
        if self.view is not None:
            return self.view.hud.slot(i)
        return pygame.Rect(QB_X + i * (SLOT + 5), QB_Y, SLOT, SLOT)

    def _draw_hint(self, surf):
        """One quiet row of key hints while the run has not started; touch players tap, so no row."""
        if self.input.last_device == "touch" or self.w.turn > 0:
            return
        hints = [("Arrows", "Move"), ("Space", "Wait"), ("G", "Pick up"), ("I", "Pack"), ("M", "Map")]
        kw = hud.keycaps_width(hints)
        rect = pygame.Rect(0, 0, kw + 40, 40)
        rect.center = (WIDTH // 2, 150)
        hud.tile(surf, rect)
        hud.keycaps(surf, hints, (rect.x + 20, rect.centery))

    def _draw_hover(self, surf):
        """Tooltip for the quick slot, button or creature under the pointer."""
        inp, w = self.input, self.w
        if inp.last_device != "mouse" or self.inv_open:
            return
        title = body = ""
        if self.hover_slot >= 0 and self.hover_slot < len(w.inv):
            it = w.inv[self.hover_slot]
            title, body = w.item_name(it), w.item_info(it)
        elif self.hover_btn:
            title, body = {"wait": ("Wait (Space)", "Pass a turn. The lantern still burns."),
                           "get": ("Pick up (G)", "Take the item you stand on."),
                           "bag": ("Pack (I)", "Open your inventory."),
                           "map": ("Map (M)", "Cycle the minimap: small, large, hidden.")}[self.hover_btn]
        elif self.hover_tile is not None:
            tx, ty = self.hover_tile
            m = w.mon_at.get((tx, ty))
            if m is not None and m.alive and (w.monster_visible(m) or (m.disguised and (tx, ty) in w.visible)):
                title = m.name
                if not m.disguised:
                    title += f"   {m.hp}/{m.max_hp}"
                    body = data.MONSTERS[m.kind]["blurb"]
                else:
                    body = "A treasure chest. Probably."
            elif (tx, ty) in w.items and w.explored[ty * dungeon.W + tx]:
                it = w.items[(tx, ty)]
                title = w._floor_item_name(it).capitalize()
        if not title:
            return
        wrapped = wrap(body, 14, 250) if body else []
        wd = max(measure(title, 14, 1.15) + 28, 200 if body else 0)
        wd = min(300, wd)
        h = 36 + len(wrapped) * 19
        pos = inp.mouse_pos
        x = min(WIDTH - wd - 8, pos[0] + 18)
        y = pos[1] - h - 12 if pos[1] > HEIGHT - 160 else pos[1] + 22
        rect = pygame.Rect(x, y, wd, h)
        draw.shadow(surf, rect, theme.RADIUS_M, 12, (0, 4), 110)
        hud.tile(surf, rect, 248, theme.SURFACE_2)
        draw_vtext(surf, title, (rect.x + 14, rect.y + 13), 14, theme.TEXT, weight=1.15)
        yy = rect.y + 34
        for ln in wrapped:
            draw_text(surf, ln, (rect.x + 14, yy), 14, theme.TEXT_DIM)
            yy += 19

    # ------------------------------------------------------------------ big map
    def _draw_big_map(self, surf):
        w = self.w
        scale, size = MAP_TILE, BIG_MAP.size
        draw.dim(surf, 190)
        rect = BIG_MAP.inflate(24, 24)
        draw.round_rect(surf, rect, (*theme.SURFACE, 245), theme.RADIUS_L)
        big = pygame.transform.scale(self.mini, size)
        surf.blit(big, (rect.x + 12, rect.y + 12))
        ex, ey = w.floor.exit
        if w.stairs_known():
            draw_vtext(surf, "Stairs", (rect.x + 12 + ex * scale + scale // 2, rect.y + 12 + ey * scale - 10), 13,
                       theme.TEXT, anchor="center", weight=1.15)
        for (ix, iy), it in w.items.items():
            if it.k == "oil" and w.explored[iy * dungeon.W + ix]:
                pygame.draw.circle(surf, theme.AMBER, (rect.x + 12 + ix * scale + scale // 2,
                                                       rect.y + 12 + iy * scale + scale // 2), 4)
        if int(self.time * 3) % 2 == 0:
            pygame.draw.circle(surf, theme.WHITE, (rect.x + 12 + w.px * scale + scale // 2, rect.y + 12 + w.py * scale + scale // 2), 5)
        for m in w.mons:
            if m.alive and w.monster_visible(m) and not m.disguised:
                pygame.draw.circle(surf, theme.RED, (rect.x + 12 + m.x * scale + scale // 2, rect.y + 12 + m.y * scale + scale // 2), 4)
        keys = [("Click", "Walk there"), *([("Enter", "Down the stairs")] if w.stairs_known() else []), ("M", "Close")]
        long = hud.keycaps_width(keys)
        draw_vtext(surf, "Map", (WIDTH // 2 - long // 2 - 24, rect.y - 24), 16, theme.TEXT, anchor="center", weight=1.2)
        hud.keycaps(surf, keys, (WIDTH // 2 - long // 2 + 10, rect.y - 24))

    # ------------------------------------------------------------------ inventory
    def _draw_inventory(self, surf):
        w = self.w
        draw.dim(surf, 170)
        p = INV_PANEL
        draw.shadow(surf, p, theme.RADIUS_L, 24, (0, 12), 160)
        draw.round_rect(surf, p, theme.SURFACE, theme.RADIUS_L)
        draw_vtext(surf, "Pack", (p.x + 24, p.y + 24), 20, theme.TEXT, weight=1.2)
        draw_vtext(surf, f"{len(w.inv)} / {data.INV_SLOTS}", (p.x + 100, p.y + 31), 13, theme.TEXT_DIM, weight=1.1)
        wn, wlo, whi = data.WEAPONS[w.weapon["tier"]]
        an, ad = data.ARMOURS[w.armour["tier"]]
        draw_text(surf, f"Wielding {wn} ({wlo + w.might}-{whi + w.might})", (p.x + 24, p.y + 54), 15, theme.TEXT_DIM)
        draw_text(surf, f"Wearing {an} (+{ad})", (p.x + 24, p.y + 74), 15, theme.TEXT_DIM)
        for i, r in enumerate(self._inv_rows()):
            sel = i == self.inv_sel and i < len(w.inv)
            draw.round_rect(surf, r, theme.SURFACE_3 if sel else theme.SURFACE_2, 10)
            if sel:
                # a short accent bar marks the selected row without an outline
                draw.round_rect(surf, (r.x + 6, r.y + 10, 3, r.h - 20), theme.ACCENT, 1)
            draw_vtext(surf, str(i + 1), (r.x + 16, r.centery), 12, theme.TEXT_FAINT, anchor="midleft", weight=1.05)
            if i < len(w.inv):
                it = w.inv[i]
                look = w.look.get(it.get("id")) if it["k"] == "potion" else None
                img = art.item_surface(it["k"], it, look, 28)
                surf.blit(img, img.get_rect(center=(r.x + 48, r.centery)))
                draw_text(surf, w.item_name(it), (r.x + 72, r.centery), 15, theme.TEXT, anchor="midleft", max_width=r.w - 84)
            else:
                draw_text(surf, "empty", (r.x + 48, r.centery), 14, theme.TEXT_FAINT, anchor="midleft")
        # detail pane
        dp = pygame.Rect(p.x + 372, p.y + 24, p.w - 396, p.h - 110)
        draw.round_rect(surf, dp, theme.SURFACE_2, theme.RADIUS_M)
        if w.inv:
            it = w.inv[max(0, min(self.inv_sel, len(w.inv) - 1))]
            look = w.look.get(it.get("id")) if it["k"] == "potion" else None
            img = art.item_surface(it["k"], it, look, 56)
            surf.blit(img, img.get_rect(center=(dp.centerx, dp.y + 52)))
            name = w.item_name(it)
            draw_text(surf, name, (dp.centerx, dp.y + 100), 17, theme.TEXT, anchor="center", bold=True, max_width=dp.w - 20)
            draw_paragraph(surf, w.item_info(it), (dp.x + 16, dp.y + 126, dp.w - 32, 120), 15, theme.TEXT_DIM, 1.35,
                           align="center")
            if it["k"] == "potion" and it["id"] not in w.known:
                ci, shape = w.look[it["id"]]
                draw_text(surf, f"{data.COLOURS[ci][0]} / {shape}", (dp.centerx, dp.bottom - 30), 14, theme.TEXT_FAINT,
                          anchor="center")
        else:
            draw_text(surf, "Your pack is empty.", dp.center, 16, theme.TEXT_DIM, anchor="center")
        btns = self._inv_buttons()
        mp = self.input.mouse_pos
        use_label = "Use"
        if w.inv:
            k = w.inv[max(0, min(self.inv_sel, len(w.inv) - 1))]["k"]
            use_label = "Equip" if k in ("weapon", "armour") else ("Drink" if k == "potion" else "Read")
        for name, r in btns.items():
            hov = r.collidepoint(mp) and self.input.last_device == "mouse"
            label = {"use": use_label, "drop": "Drop", "close": "Close"}[name]
            enabled = name == "close" or bool(w.inv)
            if name == "use" and enabled:
                # the primary action is a light button with dark text
                draw.round_rect(surf, r, theme.mix(theme.PRIMARY, theme.WHITE, 0.4) if hov else theme.PRIMARY,
                                theme.RADIUS_M)
                col = theme.TEXT_DARK
            else:
                draw.round_rect(surf, r, theme.SURFACE_3 if hov and enabled else theme.SURFACE_2, theme.RADIUS_M)
                col = theme.TEXT if enabled else theme.TEXT_FAINT
            draw_vtext(surf, label, r.center, 14, col, anchor="center", weight=1.15)


__all__ = ["LanternDepths", "DIRS8"]

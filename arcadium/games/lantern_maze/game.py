"""Lantern Maze gameplay: explore ever larger mazes by lantern light.

The rules live here and are the same in both windows. The classic window draws itself below; the engine window's scene
(``view3d``) reads the same state and is told of moments through ``_tell``.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.input import PAD_DOWN, PAD_LB, PAD_LEFT, PAD_RB, PAD_RIGHT, PAD_UP, PAD_Y, STICK_DEADZONE, Input
from ...core.tween import approach, clamp, damp
from ...gfx import draw, icons, theme
from ...gfx.text import draw_text, draw_vtext
from ...ui import hud
from ..base import GameScene
from .art import lantern
from . import sound
from .maze import Level, place_key
from .render import Caster

VW, VH = 320, 180            # internal view size (scaled 4x to the screen)
SPEED = 3.0                  # units per second
STRAFE = 2.4
TURN = 3.0                   # radians per second on keys, sticks and the screen edges
MOUSE_TURN = 0.0045          # radians per pixel of drag
SPIN_RATE = math.pi / 0.2    # the quick 180 takes a fifth of a second
EDGE_SHARE = 0.22            # width of the screen-edge turning bands for mouse and touch, of the picture's
EDGE = WIDTH * EDGE_SHARE
HUM_RANGE = 20.0             # how far away the portal can be heard
GLOW_RANGE = 11.0            # how close before the portal's glow shows at the screen edge
SWAP_AT = 1.15               # seconds after stepping into the portal: its light covers everything and the floors change
CLEAR_FOR = 1.6              # and until you are walking again
DARK = 1.45                  # seconds after the flame goes until all is dark
LOOK_BACK = 6.0              # how long the engine window then shows the last floor's map
SKIP_AFTER = 0.9             # and how long before a press goes on to the results
RADIUS = 0.22                # player collision radius
MAX_FUEL = 100.0
DEEP_TROPHY_FLOOR = 10       # Explorer
HARD_TROPHY_FLOOR = 6        # Hardcore, where there is no map
WARM = (255, 190, 96)
CRYSTAL_COLORS = ((70, 214, 255), (255, 196, 70))
MAP_BOX = pygame.Rect(WIDTH - 32 - 210, 184, 210, 210)
MAP_BTN = pygame.Rect(WIDTH - 32 - 150, 142, 150, 32)
TURN_BTN = pygame.Rect(24, 140, 150, 32)

CHAIN_FOR = 4.0              # seconds from one crystal to the next for a chain
LOW_OIL = 18                 # a heartbeat below this much oil
LOW_FOR = 12.0               # or below this many seconds of light, deep down where the oil burns faster
STEP_M = 3                   # metres a cell is long
CLOSE_BY, WITHIN_REACH = 8, 6                           # cells: how near the portal, or a crystal, was when it went dark
STRIDE = 2.7                 # how fast a stride goes by, in radians for each cell walked: a foot lands every pi

# how the gamepad shakes: the slow motor, the fast one, for how many milliseconds
RUMBLE = {
    "bump": (0.28, 0.1, 70), "turn": (0.0, 0.14, 90), "crystal": (0.0, 0.34, 80), "cluster": (0.28, 0.5, 150), "portal": (0.55, 0.4, 420),
    "arrive": (0.42, 0.0, 120), "heart": (0.2, 0.0, 60), "out": (0.5, 0.25, 520),
}


def lerp_edge(k: float) -> float:
    """Edge-band turn strength: gentle at the inner edge of the band, full speed at the screen edge."""
    return 0.45 + 0.55 * clamp(k)


def drain_rate(floor: int, hard: bool) -> float:
    """Oil burned per second. It creeps up for eight floors, then twice as fast: how deep you get is how well you explore,
    and no lantern burns for ever."""
    return min(3.2, 1.05 + 0.03 * min(floor, 8) + 0.06 * max(0, floor - 8)) * (1.2 if hard else 1.0)


def crystal_fuel(big: bool, hard: bool) -> float:
    return (24 if big else 10) * (0.9 if hard else 1.0)


def portal_fuel(hard: bool) -> float:
    return 25 * (0.9 if hard else 1.0)


class LanternMaze(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.hard = mode == "Hardcore"
        self.view = None                    # the engine window's 3D scene (view3d)
        self.view_size = (WIDTH, HEIGHT)    # pointer coordinates: the classic frame or UI pixels
        # each floor is built from its own number, so a daily challenge brings everybody the same mazes however they
        # walked the ones before, and the next one can be built ahead of time
        self.seed = random.getrandbits(48)
        host = getattr(app, "engine", None)
        self.caster = Caster(VW, VH) if host is None else None
        self._make_sounds()
        self.floor = 0
        self.fuel = MAX_FUEL
        self.started = False
        self.state = "play"          # play | cleared | dying
        self.state_t = 0.0
        self.crystals_got = 0
        self.best_chain = 0
        self.walked = 0.0
        self.show_map = not self.hard
        self.flare = 0.0             # brief extra light when a crystal is picked up
        self.turn_v = self.fwd_v = self.str_v = 0.0
        self.spin = 0.0              # radians left in a quick 180
        self.hum_t = 0.0
        self.hint = self.hint_key = ""
        self.hint_t = 0.0
        self.hints_done: set[str] = set()
        self.exit_bearing = 0.0
        self.exit_close = 0.0        # 0 far .. 1 on top of the portal (drives the hum and the edge glow)
        self.walk_phase = 0.0
        self.combo_t = 0.0
        self.combo = 0
        self.reveal_t = 0.0
        self.awake = 0.0             # seconds since the first floor showed: the lantern is lit then
        self.against = 9.0           # and since a wall was last in the way
        self.warned = False          # the flame has been heard to run low
        self.heart_t = 0.0
        self.shimmer_t = 0.0
        self.banner_t = 0.0
        self.banner_text = ""
        self.banner_sub = ""
        self.clear_info = ("", "")
        self._ptr_active = False
        self.ptr_zone = None
        self.fingers: dict = {}      # finger -> [x, y, whether it steers, how far it was dragged since the last frame]
        self._taps: list = []        # where fingers came down since the last frame
        self._saw_finger = False
        self._on_button = False      # this frame's press was on a button: it is not a step
        self.deepest = self._deepest()
        self._swap_done = True
        self.dim = 0.0               # how dark it is after the lantern has gone out
        self._tmp = None
        self.tex_gem = pygame.transform.smoothscale(self.caster.crystal_src[0], (18, 24)) if self.caster else None
        self.motes: list[list[float]] = []
        self.level: Level
        self._new_floor()
        self.banner_t = 0.0
        if host is not None:
            from .view3d import MazeView

            self.native = True
            self.toast_corner = True        # trophy notices bottom-left, clear of the oil, the score and the map
            self.view_size = host.gfx.ui_size
            self.view = MazeView(host, self)
            self.particles.limit = 0        # sparks and dust are in the 3D scene instead

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

    def draw_gpu(self, gfx) -> None:
        """The engine window: the halls, the lantern and the HUD (``view3d``)."""
        self.view_size = gfx.ui_size
        self.view.draw(gfx)

    def _tell(self, kind: str, **kw) -> bool:
        """Let the engine window's scene react to a moment; False in the classic window, which shows its own."""
        if self.view is None:
            return False
        self.view.event(kind, **kw)
        return True

    def _deepest(self) -> int:
        """The deepest floor of the runs before this one, in this mode; 0 before the first."""
        kept = self.data.get("deepest")
        floor = kept.get(self.mode or "Explorer") if isinstance(kept, dict) else None
        return floor if isinstance(floor, int) and floor > 0 else 0

    def _keep_deepest(self) -> None:
        if self.floor > self.deepest:
            if not isinstance(self.data.get("deepest"), dict):
                self.data["deepest"] = {}
            self.data["deepest"][self.mode or "Explorer"] = self.floor
            self.save()

    # ------------------------------------------------------------------ what moments sound and feel like
    def _make_sounds(self) -> None:
        a = self.audio
        for name, recipe in sound.SHOTS.items():
            a.define(name, recipe)
        a.warm(*sound.SOON, "heartbeat")
        self._loops = sound.loops()
        first = (sound.air("crypt"), "lm_burn")
        a.prepare_loops({k: self._loops[k] for k in sorted(self._loops, key=lambda k: k not in first)})      # what is heard first, first
        self._ear = random.Random(self.seed + 0.25)     # what is heard has a chance of its own, never the mazes'
        self._air: dict[str, float] = {}                # how loud each place is just now
        self._gutter = 0.0                              # how far the flame has gone from burning to sputtering
        self._far_t = self._ear.uniform(5.0, 9.0)
        self._soon: list = []                           # sounds on their way: [seconds, name, volume, pitch, pan]

    def feel(self, kind: str) -> None:
        """Shake the gamepad for a moment."""
        self.input.rumble(*RUMBLE[kind])

    def hear(self, name: str, volume: float, pitch: float = 1.0, at: tuple | None = None, pan: float = 0.0, after: float = 0.0) -> None:
        """Play a sound, now or ``after`` some seconds: from a spot in the maze (``at``), or else from ``pan``."""
        if at is not None:
            dx, dy = at[0] - self.px, at[1] - self.py
            away = math.hypot(dx, dy)
            pan = math.sin(math.atan2(dy, dx) - self.ang) * 0.8 * clamp(away)
            volume /= 1.0 + (away / 3.0) ** 2
        if after > 0.0:
            self._soon.append([after, name, volume, pitch, pan])
        else:
            self.audio.play(name, volume, pitch=pitch, pan=pan)

    def _ground(self) -> str:
        """The sound of a foot where the explorer stands."""
        place = place_key(self.floor, self.level.dim)
        if place == "cisterns" and self.view is not None and self.view.dry(self.px, self.py):
            return "lm_step_wet"
        return sound.STEPS[place]

    def _sounds(self, dt: float) -> None:
        """What goes on and on: the place, the flame in your hand, the portal when it is near. Then something far off
        now and then, and whatever was on its way."""
        a, loops = self.audio, self._loops
        place = place_key(self.floor, self.level.dim)
        self._air.setdefault(place, 0.0)
        for name, level in list(self._air.items()):
            here = name == place
            level = self._air[name] = approach(level, 1.0 if here else 0.0, dt * (0.8 if here else 1.2))
            if level > 0.0:
                a.loop(sound.air(name), loops[sound.air(name)], sound.BED_LEVEL[name] * level)
            elif not here:
                del self._air[name]
        # the flame: next to you, on the side it is held
        burning = clamp(1.0 - self.state_t / 1.25) if self.state == "dying" else clamp(self.awake / 1.0)
        self._gutter = approach(self._gutter, 1.0 if self.fuel < self.low_at + 4 else 0.0, dt * 1.5)
        for key, k in (("lm_burn", (1.0 - self._gutter) * (0.5 + 0.5 * self.fuel / MAX_FUEL)), ("lm_gutter", self._gutter * 1.15)):
            if k * burning > 0.0:
                a.loop(key, loops[key], sound.FLAME * k * burning, 0.22)
        a.intensity = clamp(1.0 - (self.fuel - self.low_at) / 12.0) if self.state == "play" else self._gutter     # the tune loses its nerve
        # the portal: the top of its chord only when it is ahead
        near = clamp(1.0 - (1.0 - self.exit_close) * HUM_RANGE / sound.RING_RANGE) if self.started and self.state == "play" else 0.0
        if near > 0.0:
            pan = math.sin(self.exit_bearing) * 0.8
            a.loop("lm_ring", loops["lm_ring"], sound.RING * near ** 1.6, pan)
            ahead = clamp(math.cos(self.exit_bearing))
            if ahead > 0.0:
                a.loop("lm_gleam", loops["lm_gleam"], sound.GLEAM * near ** 1.6 * ahead ** 2, pan)
        self._far_t -= dt
        if self._far_t <= 0.0:
            what, least, most = sound.FAR[place]
            self._far_t = self._ear.uniform(least, most)
            name, volume = self._ear.choice(what)
            if self.state == "play":
                a.play(name, volume, pitch=self._ear.uniform(0.94, 1.06), pan=self._ear.uniform(-0.8, 0.8))
        for it in self._soon:
            it[0] -= dt
        for _t, name, volume, pitch, pan in [it for it in self._soon if it[0] <= 0.0]:
            a.play(name, volume, pitch=pitch, pan=pan)
        self._soon = [it for it in self._soon if it[0] > 0.0]

    # ------------------------------------------------------------------ floors
    def level_for(self, floor: int) -> Level:
        """A floor of this run: the same one every time it is asked for."""
        return Level(floor, random.Random(self.seed + floor))

    def _new_floor(self) -> None:
        self.floor += 1
        self.level = lv = self.level_for(self.floor)
        self.px, self.py = lv.start_pos()
        self.ang = lv.start_angle()
        self.explored = bytearray(lv.gw * lv.gh)
        self.crystals = [list(c) for c in lv.crystals]
        self.cell = max(3, min(9, 200 // max(lv.gw, lv.gh)))
        self.mm = pygame.Surface((lv.gw * self.cell, lv.gh * self.cell), pygame.SRCALPHA)
        self.turn_v = self.fwd_v = self.str_v = 0.0
        self.motes = []
        for _ in range(28):
            self._respawn_mote(self._new_mote())
        self._reveal()
        if self.floor >= (HARD_TROPHY_FLOOR if self.hard else DEEP_TROPHY_FLOOR):
            self.unlock("hardcore_dive" if self.hard else "deep_delver")
        self.banner_text = f"Floor {self.floor}"
        self.banner_sub = "Find the portal" if self.floor <= 2 else ("Low light, extra crystals" if lv.dim else "")
        self.hint_t = 0.0
        self.banner_t = 2.2
        self._tell("floor")

    def _new_mote(self):
        m = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        self.motes.append(m)
        return m

    def _respawn_mote(self, m) -> None:
        lv = self.level
        for _ in range(8):
            a, r = random.uniform(0, math.tau), random.uniform(0.4, 6.0)
            x, y = self.px + math.cos(a) * r, self.py + math.sin(a) * r
            if 0 < x < lv.gw and 0 < y < lv.gh and lv.grid[int(y) * lv.gw + int(x)] == 0:
                m[0], m[1], m[2] = x, y, random.uniform(0.1, 0.8)
                m[3], m[4], m[5] = random.uniform(-0.12, 0.12), random.uniform(-0.12, 0.12), random.uniform(-0.05, 0.08)
                return
        m[0], m[1], m[2] = self.px, self.py, 0.5

    # ------------------------------------------------------------------ helpers
    @property
    def drain(self) -> float:
        return drain_rate(self.floor, self.hard)

    @property
    def low_at(self) -> float:
        """The oil below which the lantern is running low: down here that comes sooner, so there is still time to act."""
        return max(LOW_OIL, LOW_FOR * self.drain)

    def light_radius(self) -> float:
        f = clamp(self.fuel / MAX_FUEL)
        r = 2.3 + 5.4 * f ** 0.65 + self.flare * 1.6
        if self.fuel < self.low_at + 4 or self.state == "dying":
            # a failing flame stutters
            r *= 1 + 0.1 * math.sin(self.time * 31) * (1 - f) + 0.06 * math.sin(self.time * 17.3)
        else:
            r *= 1 + 0.025 * math.sin(self.time * 9.1) + 0.015 * math.sin(self.time * 23.7)
        if self.state == "dying":
            r *= max(0.12, 1 - self.state_t / 1.4)
        if self.level.dim:
            r *= 0.8
        return max(0.8, r)

    def _blocked(self, x: float, y: float) -> bool:
        lv = self.level
        g, gw = lv.grid, lv.gw
        r = RADIUS
        return bool(g[int(y - r) * gw + int(x - r)] or g[int(y - r) * gw + int(x + r)]
                    or g[int(y + r) * gw + int(x - r)] or g[int(y + r) * gw + int(x + r)])

    def _move(self, dx: float, dy: float) -> float:
        """Wall-sliding move: each axis is resolved separately. Returns the distance actually moved."""
        ox, oy = self.px, self.py
        if dx and not self._blocked(self.px + dx, self.py):
            self.px += dx
        if dy and not self._blocked(self.px, self.py + dy):
            self.py += dy
        return math.hypot(self.px - ox, self.py - oy)

    def _reveal(self) -> None:
        """Mark cells the lantern can see as explored (for the minimap)."""
        lv = self.level
        gw = lv.gw
        grid, expl = lv.grid, self.explored
        reach = min(self.light_radius(), 8.5)
        steps = int(reach / 0.35)
        cs = self.cell
        for i in range(36):
            a = i * math.tau / 36
            dx, dy = math.cos(a) * 0.35, math.sin(a) * 0.35
            x, y = self.px, self.py
            for _ in range(steps):
                x += dx
                y += dy
                cx, cy = int(x), int(y)
                idx = cy * gw + cx
                if not expl[idx]:
                    expl[idx] = 1
                    wall = grid[idx]
                    col = (92, 100, 146) if wall else (34, 42, 72)
                    self.mm.fill(col, (cx * cs, cy * cs, cs, cs))
                if grid[idx]:
                    break

    # ------------------------------------------------------------------ input
    def _read_input(self):
        """Return (turn, move, strafe, look): analog -1..1 values plus a direct look angle from dragging."""
        inp = self.input
        kh = inp.key_held
        # WASD walks and strafes, arrows (and Q / E) turn, like most first-person games
        move = float((kh(pygame.K_w) or kh(pygame.K_UP)) - (kh(pygame.K_s) or kh(pygame.K_DOWN)))
        strafe = float(kh(pygame.K_d) - kh(pygame.K_a))
        turn = float(kh(pygame.K_RIGHT) - kh(pygame.K_LEFT) + kh(pygame.K_e) - kh(pygame.K_q))
        # gamepad: left stick walks and strafes, right stick or bumpers turn, d-pad walks and turns
        lx, ly = inp.axes[0], inp.axes[1]
        if abs(lx) > STICK_DEADZONE or abs(ly) > STICK_DEADZONE:
            strafe += lx
            move -= ly
        held = inp.held_pad
        move += (PAD_UP in held) - (PAD_DOWN in held)
        turn += (PAD_RIGHT in held) - (PAD_LEFT in held) + (PAD_RB in held) - (PAD_LB in held) + inp.right_axis()[0]
        look = 0.0
        self.ptr_zone, self._on_button = None, False
        taps, self._taps = self._taps, []
        for at in taps:
            self._on_button = self._button(at) or self._on_button
        if self._saw_finger and inp.last_device == "touch":
            for f in self.fingers.values():
                if f[2]:
                    t, m, dragged = self._steer(f[0], f[1], f[3])
                    turn, move, look = turn + t, move + m, look + dragged
                f[3] = 0.0
            self._ptr_active = False         # the system's copy of the first finger, as a mouse
        else:
            # fresh presses only, so the click that launched the game never walks the player
            fresh = inp.clicked(1)
            if fresh:
                self._on_button = self._button(inp.mouse_pos)
                self._ptr_active = not self._on_button
            if not inp.mouse_down(1):
                self._ptr_active = False
            drag = 0.0 if fresh else inp.mouse_rel[0]
            if self._ptr_active:
                t, m, look = self._steer(*inp.mouse_pos, drag)
                turn, move = turn + t, move + m
            elif inp.mouse_down(3):
                look = self._dragged(drag)   # right button: look around without walking
        if inp.key_pressed(pygame.K_TAB) or inp.key_pressed(pygame.K_m) or (PAD_Y in inp.pressed_pad and not inp.consumed):
            self._toggle_map()
        if self.started and (inp.pressed("action") or inp.pressed("action2")) and not self.spin:
            self._turn_round()               # Space / X / Shift / pad A or X
        length = math.hypot(move, strafe)
        if length > 1:
            move, strafe = move / length, strafe / length
        return clamp(turn, -1, 1), clamp(move, -1, 1), clamp(strafe, -1, 1), look

    def _button(self, at) -> bool:
        """A press at ``at``: does it land on a button? Then that is done."""
        hud3 = self.view.hud if self.view is not None else None
        if hud3 is not None and hud3.on_pause(at):
            self.app.auto_pause()
            return True
        turn_btn, map_btn = (TURN_BTN, MAP_BTN) if hud3 is None else (hud3.turn_rect(), hud3.map_rect())
        if self.state == "play" and turn_btn.collidepoint(at) and self.input.last_device in ("mouse", "touch"):
            if self.started:
                self._turn_round()
            return True
        if not self.hard and map_btn.collidepoint(at):
            self._toggle_map()
            return True
        return False

    def _dragged(self, pixels: float) -> float:
        """The angle a sideways drag turns you by."""
        return clamp(pixels * HEIGHT / self.view_size[1], -120, 120) * MOUSE_TURN

    def _steer(self, x: float, y: float, drag: float) -> tuple[float, float, float]:
        """What a held pointer asks for: (turn, move, look). The sides of the picture turn, its middle walks and is
        dragged sideways to steer, and the bottom of it backs away."""
        wide, tall = self.view_size
        edge = wide * EDGE_SHARE
        if x < edge:
            self.ptr_zone = "left"
            return -lerp_edge((edge - x) / edge), 0.0, 0.0
        if x > wide - edge:
            self.ptr_zone = "right"
            return lerp_edge((x - (wide - edge)) / edge), 0.0, 0.0
        if y > tall * 0.8:
            self.ptr_zone = "back"
            return 0.0, -0.7, 0.0
        self.ptr_zone = "mid"
        return 0.0, 1.0, self._dragged(drag)

    def handle(self, e):
        """Every finger counts: one thumb can walk while the other turns, or finds a button."""
        if e.type in (pygame.FINGERDOWN, pygame.FINGERMOTION):
            w, h = self.view_size
            x, y = Input.finger_pos(e) if self.view is None else (e.x * w, e.y * h)
            if e.type == pygame.FINGERDOWN:
                self._saw_finger = True
                self._taps.append((x, y))
                self.fingers[e.finger_id] = [x, y, not self._over_button((x, y)), 0.0]
            elif e.finger_id in self.fingers:
                f = self.fingers[e.finger_id]
                f[3] += x - f[0]
                f[0], f[1] = x, y
        elif e.type == pygame.FINGERUP:
            self.fingers.pop(e.finger_id, None)
        elif e.type == pygame.WINDOWFOCUSLOST:
            self.fingers.clear()

    def _over_button(self, at) -> bool:
        if self.view is None:
            return TURN_BTN.collidepoint(at) or (not self.hard and MAP_BTN.collidepoint(at))
        hud3 = self.view.hud
        return hud3.on_pause(at) or hud3.turn_rect().collidepoint(at) or (not self.hard and hud3.map_rect().collidepoint(at))

    def resume(self):
        self.fingers.clear()                 # lifted while something else was in front
        self._taps.clear()

    def _turn_round(self) -> None:
        """The quick 180."""
        self.spin = math.pi
        if self.state == "play":
            self.hear("lm_swish", 0.8, self._ear.uniform(0.94, 1.06))
            self.feel("turn")

    def _toggle_map(self) -> None:
        if self.hard:
            return
        self.show_map = not self.show_map
        self.hear("lm_paper", 0.75, 1.0 if self.show_map else 0.88)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.view is not None and not self.view.loaded:
            return                          # the first floor is still being built: no oil burns until it shows
        if not self.awake:
            self.hear("lm_light", 0.8, pan=0.2)
        self.awake += dt
        self._sounds(dt)
        if self.frozen or self.over:
            return
        turn, move, strafe, look = self._read_input()
        active_input = bool(turn or move or strafe)
        if not self.started and (active_input or (self.input.tap() and not self._on_button)):
            self.started = True
        self.flare = max(0.0, self.flare - dt * 1.2)
        self.combo_t = max(0.0, self.combo_t - dt)
        if self.combo_t <= 0:
            self.combo = 0
        self.banner_t = max(0.0, self.banner_t - dt)

        if self.state == "cleared":
            self._update_cleared(dt)
            return
        if self.state == "dying":
            self.state_t += dt
            self.dim = clamp((self.state_t - 0.8) / 0.6)
            if self.view is not None:
                self._look_back(dt)
            elif self.state_t > 1.5:
                self._finish()
            self._animate_motes(dt)
            return

        # --- steering with a little inertia so motion feels weighty
        self.turn_v = damp(self.turn_v, turn * TURN, 22, dt)
        self.fwd_v = damp(self.fwd_v, move * (SPEED if move > 0 else SPEED * 0.65), 11, dt)
        self.str_v = damp(self.str_v, strafe * STRAFE, 11, dt)
        if self.started:
            self.ang += self.turn_v * dt + look
            if self.spin:
                step = math.copysign(min(abs(self.spin), SPIN_RATE * dt), self.spin)
                self.ang += step
                self.spin -= step
            c, s = math.cos(self.ang), math.sin(self.ang)
            mvx = (c * self.fwd_v - s * self.str_v) * dt
            mvy = (s * self.fwd_v + c * self.str_v) * dt
            want = math.hypot(mvx, mvy)
            got = self._move(mvx, mvy)
            self.walked += got
            self.against += dt
            if want > 0.02 and got < want * 0.35:
                if self.against > 0.4:      # walked into it, and not just leaning on it still
                    self._bump(clamp(math.hypot(self.fwd_v, self.str_v) / SPEED))
                self.against = 0.0
                self.fwd_v *= 0.6
            foot = int(self.walk_phase / math.pi)
            self.walk_phase += got * STRIDE
            if int(self.walk_phase / math.pi) != foot:
                self._footfall(foot % 2, clamp(got / max(1e-6, dt) / SPEED))

        # --- the flame burns down
        if self.started:
            self.fuel = max(0.0, self.fuel - self.drain * dt)
        if self.fuel <= 0 and self.state == "play":
            self.state = "dying"
            self.state_t = 0.0
            self.hear("lm_out", 0.95, pan=0.15)
            self.hear("lm_dark", 0.9, after=1.1)
            self.feel("out")
            self._tell("out")
            self.flash.trigger((255, 120, 60), 0.25)
        elif self.fuel < self.low_at and self.started:
            if not self.warned:
                self.warned = True
                self.hear("lm_low", 0.8, pan=0.2)
                self._tell("low")
            self.heart_t -= dt
            if self.heart_t <= 0:
                self.heart_t = 0.55 + self.fuel / self.low_at * 0.6
                self.audio.play("heartbeat", 0.9 - 0.45 * self.fuel / self.low_at)
                self.feel("heart")
        elif self.fuel > self.low_at + 4:
            self.warned = False

        # --- pickups and the exit
        for c in self.crystals:
            if abs(c[0] - self.px) < 0.6 and abs(c[1] - self.py) < 0.6 and math.hypot(c[0] - self.px, c[1] - self.py) < 0.55:
                self._collect(c)
                break
        ex, ey = self.level.exit_pos()
        if math.hypot(ex - self.px, ey - self.py) < 0.6:
            self._clear_floor()

        # --- exploration and ambience
        self.reveal_t -= dt
        if self.reveal_t <= 0:
            self.reveal_t = 0.1
            self._reveal()
        self._shimmer(dt)
        self._exit_cue(dt)
        self._update_hints(dt)
        self._animate_motes(dt)

    def _exit_cue(self, dt) -> None:
        """A hum that gets louder, higher and quicker as the portal gets close, panned towards it."""
        ex, ey = self.level.exit_pos()
        d = math.hypot(ex - self.px, ey - self.py)
        self.exit_bearing = (math.atan2(ey - self.py, ex - self.px) - self.ang + math.pi) % math.tau - math.pi
        self.exit_close = clamp(1 - d / HUM_RANGE)
        if not self.started or self.exit_close <= 0:
            return
        self.hum_t -= dt
        if self.hum_t <= 0:
            k = self.exit_close
            self.hum_t = 1.8 - 1.3 * k
            self.audio.play("lm_hum", 0.18 + 0.7 * k, pitch=sound.called(k), pan=math.sin(self.exit_bearing) * 0.9)
            self._tell("hum")

    def _update_hints(self, dt) -> None:
        """Short teaching lines on the first floors, each shown once."""
        self.hint_t = max(0.0, self.hint_t - dt)
        if self.hint_t > 0 or not self.started or self.banner_t > 0:
            return
        if self.floor == 1:
            order = (("crystal", "Walk into crystals to refuel your lantern"),
                     ("hum", "Listen for the portal's hum: it rises as you get close"))
        elif self.floor == 2 and not self.hard:
            opens = {"touch": "Tap Map to open or close it.", "gamepad": "Y opens and closes the map."}
            order = (("map", opens.get(self.input.last_device, "Tab opens the map.") + " It shows only what you have seen"),)
        else:
            return
        for key, text in order:
            if key in self.hints_done:
                continue
            if key == "hum" and "crystal" not in self.hints_done:
                return
            self.hints_done.add(key)
            self.hint, self.hint_key, self.hint_t = text, key, 6.0
            return

    def _animate_motes(self, dt) -> None:
        if self.view is not None:
            return                          # the 3D scene has its own dust
        R = self.light_radius()
        gw, gh = self.level.gw, self.level.gh
        for m in self.motes:
            m[0] += m[3] * dt
            m[1] += m[4] * dt
            m[2] += m[5] * dt
            x, y = m[0], m[1]
            if (m[2] < 0.05 or m[2] > 0.95 or not (0 < x < gw and 0 < y < gh)
                    or self.level.grid[int(y) * gw + int(x)] or math.hypot(x - self.px, y - self.py) > R + 1.5):
                self._respawn_mote(m)

    def _footfall(self, side: int, speed: float) -> None:
        """A foot comes down: the right one and the left one in turn."""
        ear = self._ear
        self.hear(self._ground(), 0.42 + 0.34 * speed, ear.uniform(0.92, 1.08) * (0.97 + 0.06 * side), pan=0.16 - 0.32 * side)
        self._tell("step", side=side, speed=speed)

    def _bump(self, speed: float) -> None:
        """A shoulder meets a wall."""
        self.hear("lm_bump", 0.45 + 0.4 * speed, self._ear.uniform(0.92, 1.08))
        self.feel("bump")
        self._tell("bump", speed=speed)

    def _shimmer(self, dt) -> None:
        """A faint ringing hints that a crystal is near, and which way."""
        self.shimmer_t -= dt
        if self.shimmer_t <= 0:
            for c in self.crystals:
                d = math.hypot(c[0] - self.px, c[1] - self.py)
                if d < self.light_radius() * 1.3:
                    a = math.atan2(c[1] - self.py, c[0] - self.px) - self.ang
                    self.audio.play("lm_shimmer", 0.9 * (1 - d / 12), pitch=1.0 if c[2] == 0 else 0.75, pan=math.sin(a) * 0.8)
                    self.shimmer_t = 1.6
                    break
            else:
                self.shimmer_t = 0.4

    def _collect(self, c) -> None:
        self.crystals.remove(c)
        big = c[2] == 1
        self.crystals_got += 1
        gain_fuel = crystal_fuel(big, self.hard)
        self.fuel = min(MAX_FUEL, self.fuel + gain_fuel)
        self.combo = self.combo + 1 if self.combo_t > 0 else 1
        self.combo_t = CHAIN_FOR
        self.best_chain = max(self.best_chain, self.combo)
        self.unlock("first_crystal")
        self.hints_done.add("crystal")
        if self.hint_key == "crystal":
            self.hint_t = 0.0           # lesson learned: stop telling
        if self.combo >= 3:
            self.unlock("crystal_chain")
        pts = 30 if big else 10
        self.score += pts
        self.flare = 1.0
        shown = self._tell("crystal", at=tuple(c), points=pts, oil=gain_fuel)
        col = CRYSTAL_COLORS[c[2]]
        pos = (WIDTH // 2, HEIGHT // 2 + 40)
        self.particles.burst(pos[0], pos[1], col, 18 if big else 12, 1.0, colors=[col, theme.WHITE, WARM])
        self.particles.sparks(pos[0], pos[1], WARM, 6, direction=270, spread=80)
        if not shown:
            self.floaters.add(pos[0], pos[1] - 40, f"+{pts}", theme.WHITE, 26, 1.0, 60)
            self.floaters.add(pos[0], pos[1] - 12, f"Lantern +{int(gain_fuel)}", col, 14, 1.0, 40)
        self.hear("lm_cluster" if big else "lm_crystal", 0.9, sound.chained(self.combo))
        self.hear("lm_fill", 0.8, 0.88 if big else 1.0, pan=0.2, after=0.05 if self.reduced_motion or not shown else sound.FLIGHT)
        self.feel("cluster" if big else "crystal")
        self.flash.trigger(col, 0.12)

    def _clear_floor(self) -> None:
        self.state = "cleared"
        self.state_t = 0.0
        bonus = 100 + 25 * (self.floor - 1)
        self.score += bonus
        if self.fuel < 6:   # checked before the portal refuels the lantern
            self.unlock("close_call")
        refuel = portal_fuel(self.hard)
        self.fuel = min(MAX_FUEL, self.fuel + refuel)
        self.clear_info = (f"Floor {self.floor} cleared", f"+{bonus} bonus  ·  Lantern +{int(refuel)}")
        self.hear("lm_through", 0.95)
        self.feel("portal")
        self.flash.trigger((150, 210, 255), 0.35)
        self.shake.add(0.15)
        self.hitstop(0.05)
        cx, cy = WIDTH // 2, HEIGHT // 2
        self.particles.burst(cx, cy, (150, 210, 255), 28, 1.2, colors=[(150, 210, 255), theme.WHITE, theme.VIOLET])
        self._swap_done = False
        self._tell("portal", points=bonus, oil=refuel)

    def _update_cleared(self, dt) -> None:
        self.state_t += dt
        if self.view is not None and not self._swap_done and self.state_t > SWAP_AT and not self.view.ready_for(self.floor + 1):
            self.state_t = SWAP_AT          # the next floor is still being built: stay in the light a moment longer
            return
        if not self._swap_done:
            # drawn into the portal, facing it
            ex, ey = self.level.exit_pos()
            k = 1 - math.exp(-dt * 5)
            self.px += (ex - self.px) * k
            self.py += (ey - self.py) * k
            target = math.atan2(ey - self.py, ex - self.px)
            diff = (target - self.ang + math.pi) % math.tau - math.pi
            self.ang += diff * k
        if self.state_t > SWAP_AT and not self._swap_done:
            self._swap_done = True
            self._new_floor()
            self.banner_t = 2.4
            self.hear("lm_arrive", 0.85)
            self.feel("arrive")
        if self.state_t > CLEAR_FOR:
            self.state = "play"
            self.combo_t = 0

    def _look_back(self, dt) -> None:
        """In the engine window the map of the last floor comes out once it is dark. A press goes on to the results as
        soon as there has been time to read it."""
        t = self.state_t - DARK
        if 0.0 <= t < dt:
            self.hear("lm_paper", 0.7, 0.8)
        if t > LOOK_BACK or (t > SKIP_AFTER and self.input.any_pressed()):
            self.input.consume()
            self._finish(0.0)

    def onward(self) -> list:
        """The cells from where the explorer stands to the portal, both of them among these."""
        lv, at = self.level, (int(self.px), int(self.py))
        far = lv._bfs(lv.exit)
        way = [at]
        while at != lv.exit:
            at = min(lv.neighbors(*at), key=far.__getitem__)
            way.append(at)
        return way

    def ending(self) -> tuple[str, str]:
        """How the run ended, in a few words, and what there still was to reach."""
        far = self.level._bfs((int(self.px), int(self.py)))
        portal = far[self.level.exit]
        crystals = sorted(far[(int(c[0]), int(c[1]))] for c in self.crystals)
        light = round(crystal_fuel(False, self.hard) / self.drain)
        if portal <= CLOSE_BY:
            return "So close", f"The portal was {max(1, portal) * STEP_M} m away."
        if crystals and crystals[0] <= WITHIN_REACH:
            return "One crystal short", f"The nearest was {max(1, crystals[0]) * STEP_M} m away: {light} more seconds."
        if len(crystals) > len(self.level.crystals) / 2:
            return "Out of oil", f"{len(crystals)} crystals were left here, each worth {light} seconds of light."
        return "Lantern out", f"The portal was {portal * STEP_M} m away. Its hum rises as you get closer."

    def _finish(self, delay: float = 0.9) -> None:
        title, tip = self.ending()
        self._keep_deepest()
        self.game_over(
            self.score, title=title, subtitle=tip, delay=delay,
            stats=[("Floor reached", self.floor), ("Crystals", self.crystals_got), ("Longest chain", self.best_chain),
                   ("Distance", f"{int(self.walked * STEP_M)} m")],
        )

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        ox, oy = self.shake.offset
        view = self._render_view()
        if ox or oy:
            if self._tmp is None or self._tmp.get_size() != surf.get_size():
                self._tmp = pygame.Surface(surf.get_size())
            pygame.transform.scale(view, surf.get_size(), self._tmp)
            surf.fill((0, 0, 0))
            surf.blit(self._tmp, (ox, oy))
        else:
            pygame.transform.scale(view, surf.get_size(), surf)
            if surf.get_flags() & pygame.SRCALPHA:      # scaling copies the view's empty alpha byte
                surf.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MAX)
        self._draw_portal_glow(surf)
        self._draw_lantern(surf)
        self._draw_hud(surf)
        self.draw_fx(surf)
        self._draw_overlays(surf)

    def _render_view(self):
        R = self.light_radius()
        sprites = [(c[2], c[0], c[1], 0.0, 0.1 + 0.05 * math.sin(self.time * 2.4 + c[0] * 3)) for c in self.crystals]
        ex, ey = self.level.exit_pos()
        sprites.append((2, ex, ey, 0.7, 0.0))
        bob = math.sin(self.walk_phase) * 1.8 * clamp(abs(self.fwd_v) / SPEED + abs(self.str_v) / STRAFE * 0.5)
        sway = 0.0
        if not self.started:
            sway = math.sin(self.time * 0.6) * 0.18
            bob = math.sin(self.time * 1.4) * 0.8
        if self.reduced_motion:
            bob = sway = 0.0
        jit = self.shake.offset[0] * 0.0008
        return self.caster.render(self.level.grid, self.level.gw, self.px, self.py, self.ang + sway + jit, R, bob,
                                  sprites, self.motes, self.time)

    def _draw_portal_glow(self, surf) -> None:
        """A faint blue wash at the screen edge on the portal's side once it is near (Explorer only)."""
        if self.hard or self.state != "play" or not self.started:
            return
        d = (1 - self.exit_close) * HUM_RANGE
        k = clamp(1 - d / GLOW_RANGE)
        if k <= 0:
            return
        b = self.exit_bearing
        ahead = math.cos(b) > 0
        # ahead of you the wash sits where the portal is; behind you it hugs the nearer side
        x = WIDTH / 2 + (math.sin(b) * 0.5 * WIDTH if ahead else math.copysign(0.5 * WIDTH, math.sin(b)))
        x = clamp(x, 0, WIDTH)
        strip = draw.cached(("lm_portal_wash", HEIGHT), lambda: _wash(HEIGHT))
        strip.set_alpha(int(235 * k * (0.85 + 0.15 * math.sin(self.time * 3))))
        surf.blit(strip, (int(x) - strip.get_width() // 2, 0))

    def _draw_lantern(self, surf) -> None:
        """The lantern held low at the bottom right of the view."""
        if self.state == "dying" and self.state_t > 1.0:
            lit = (int(self.state_t * 14) % 2 == 0) and self.state_t < 1.2
        else:
            lit = True
        flick = 0.85 + 0.15 * math.sin(self.time * 11) + 0.06 * math.sin(self.time * 27)
        f = clamp(self.fuel / MAX_FUEL)
        dim = 0.35 + 0.65 * f ** 0.5
        if self.state == "dying":
            dim *= max(0.0, 1 - self.state_t / 1.3)
        swing = math.sin(self.walk_phase) * 7 * clamp(abs(self.fwd_v) / SPEED)
        bobv = abs(math.cos(self.walk_phase)) * 6 * clamp(abs(self.fwd_v) / SPEED)
        x = WIDTH - 150 + swing + math.sin(self.time * 1.3) * 3
        y = HEIGHT - 70 + bobv + math.sin(self.time * 1.9) * 2
        if lit:
            draw.glow(surf, (x, y - 40), int(190 * (0.5 + 0.5 * dim)), WARM, 0.42 * flick * dim)
            draw.glow(surf, (x, y - 40), int(70 * (0.5 + 0.5 * dim)), (255, 230, 170), 0.6 * flick * dim)
        img = lantern(96, 138, lit)
        surf.blit(img, img.get_rect(midbottom=(x, y + 70)))

    def _draw_hud(self, surf) -> None:
        low = self.fuel < self.low_at + 4
        pulse = 0.5 + 0.5 * math.sin(self.time * 8)
        # lantern gauge on a tile so it reads against any wall colour
        tile = hud.tile(surf, (24, 24, 292, 66))
        surf.blit(lantern(30, 44), (tile.x + 14, tile.y + 11))
        if low:
            draw_vtext(surf, "Low fuel", (tile.x + 60, tile.y + 20), 11, theme.RED, anchor="midleft", weight=1.15,
                       alpha=int(150 + 105 * pulse))
        else:
            draw_vtext(surf, "LANTERN", (tile.x + 60, tile.y + 20), 10, theme.TEXT_FAINT, anchor="midleft",
                       weight=1.05)
        f = clamp(self.fuel / MAX_FUEL)
        col = theme.mix(theme.RED, theme.AMBER, clamp(f * 1.6)) if not low else theme.mix(theme.RED, theme.WHITE, pulse * 0.3)
        hud.bar(surf, (tile.x + 60, tile.y + 36, 148, 10), f, col)
        draw_vtext(surf, f"{int(self.fuel)}%", (tile.right - 16, tile.y + 41), 14, theme.RED if low else theme.TEXT,
                   anchor="midright", weight=1.15)
        # crystal counter
        gem = hud.tile(surf, (24, 96, 96, 36))
        surf.blit(self.tex_gem, (gem.x + 16, gem.y + 6))
        draw_vtext(surf, f"x {self.crystals_got}", (gem.x + 44, gem.centery), 15, theme.TEXT, anchor="midleft",
                   weight=1.15)
        # centre score
        hud.stat(surf, (WIDTH // 2 - 90, 24, 180, 70), "Score", self.info.fmt(self.score, self.mode), size=30)
        if self.combo >= 2:
            chain = hud.tile(surf, (WIDTH // 2 - 60, 100, 120, 32))
            draw_vtext(surf, f"Chain x{self.combo}", chain.center, 14, theme.AMBER, anchor="center", weight=1.15)
        # floor + best
        hud.stat(surf, (WIDTH - 32 - 150, 24, 150, 70), "Floor", self.floor, size=30)
        if self.best is not None:
            bt = hud.tile(surf, (WIDTH - 32 - 150, 100, 150, 34))
            self.draw_best(surf, (bt.centerx, bt.centery), "center")
        if self.input.last_device in ("mouse", "touch") and self.state == "play":
            r = hud.tile(surf, TURN_BTN)
            icons.draw_icon(surf, "undo", (r.x + 22, r.centery), 18, theme.TEXT_DIM)
            draw_vtext(surf, "Turn around", (r.x + 40, r.centery), 12, theme.TEXT, anchor="midleft", weight=1.1)
        if not self.hard:
            self._draw_minimap(surf)
        else:
            draw_vtext(surf, "Hardcore", (WIDTH - 32, 150), 13, theme.RED, anchor="topright", weight=1.15)

    def _draw_minimap(self, surf) -> None:
        r = hud.tile(surf, MAP_BTN, color=theme.SURFACE_3 if self.show_map else theme.SURFACE)
        draw_vtext(surf, "Map", (r.x + 16, r.centery), 13, theme.TEXT if self.show_map else theme.TEXT_DIM,
                   anchor="midleft", weight=1.15)
        hud.keycaps(surf, [("Tab", "")], (r.right - 16 - hud.keycaps_width([("Tab", "")]), r.centery))
        if not self.show_map:
            return
        lv = self.level
        box = MAP_BOX
        draw.round_rect(surf, box, (*theme.BG, 190), theme.RADIUS_M)
        cs = self.cell
        mw, mh = lv.gw * cs, lv.gh * cs
        ox, oy = box.centerx - mw // 2, box.centery - mh // 2
        surf.blit(self.mm, (ox, oy))
        gw = lv.gw
        for c in self.crystals:
            if self.explored[int(c[1]) * gw + int(c[0])]:
                col = CRYSTAL_COLORS[c[2]]
                pygame.draw.circle(surf, col, (ox + int(c[0] * cs), oy + int(c[1] * cs)), max(2, cs // 2 + 1 + c[2]))
        ex, ey = lv.exit_pos()
        if self.explored[int(ey) * gw + int(ex)]:
            p = 0.5 + 0.5 * math.sin(self.time * 5)
            pygame.draw.circle(surf, (150, 210, 255), (ox + int(ex * cs), oy + int(ey * cs)), int(cs * (0.7 + 0.4 * p)) + 1, 2)
        # player arrow
        pxs, pys = ox + self.px * cs, oy + self.py * cs
        a = self.ang
        r = max(4, cs * 0.9)
        pts = [(pxs + math.cos(a) * r, pys + math.sin(a) * r),
               (pxs + math.cos(a + 2.5) * r * 0.8, pys + math.sin(a + 2.5) * r * 0.8),
               (pxs + math.cos(a - 2.5) * r * 0.8, pys + math.sin(a - 2.5) * r * 0.8)]
        pygame.draw.polygon(surf, theme.AMBER, pts)

    def _draw_overlays(self, surf) -> None:
        if self.state == "dying" and self.dim > 0:
            veil = draw.cached(("lm_black", surf.get_size()), lambda: pygame.Surface(surf.get_size()))
            veil.set_alpha(int(255 * self.dim))
            surf.blit(veil, (0, 0))
        if self.state == "cleared":
            t = self.state_t
            a = clamp(t / 1.1) if t < SWAP_AT else clamp(1 - (t - SWAP_AT) / (CLEAR_FOR - SWAP_AT))
            veil = draw.cached(("lm_white", surf.get_size()), lambda: _solid(surf.get_size(), (225, 240, 255)))
            veil.set_alpha(int(255 * a * a))
            surf.blit(veil, (0, 0))
            if t > 0.25:
                al = int(255 * clamp((t - 0.25) / 0.3) * (clamp((1.5 - t) / 0.3)))
                hud.banner(surf, self.clear_info[0], (WIDTH // 2, HEIGHT // 2), 30, sub=self.clear_info[1], alpha=al)
        elif self.banner_t > 0 and self.state == "play":
            t = self.banner_t
            a = int(255 * clamp(min(t / 0.6, (2.2 - t) / 0.3 + 0.2 if t > 1.9 else 1.0)))
            hud.banner(surf, self.banner_text, (WIDTH // 2, 190), 28, sub=self.banner_sub, alpha=a)
        if self.hint_t > 0 and self.state == "play":
            a = int(255 * clamp(min(self.hint_t / 0.4, (6.0 - self.hint_t) / 0.3)))
            hud.banner(surf, self.hint, (WIDTH // 2, HEIGHT - 140), 16, alpha=a)
        self._draw_touch_hints(surf)
        if not self.started:
            dev = self.input.last_device
            if dev in ("mouse", "touch"):
                self.draw_prompt(surf, "Hold the screen to walk, drag to steer", y=HEIGHT - 70)
            else:
                self.draw_prompt(surf, "Press a movement key to start", y=HEIGHT - 70)
                hints = [("W S", "Walk"), ("A D", "Strafe"), ("Left Right", "Turn")]
                hud.keycaps(surf, hints, (WIDTH // 2 - hud.keycaps_width(hints) // 2, HEIGHT - 120))

    def _draw_touch_hints(self, surf) -> None:
        if self.input.last_device not in ("mouse", "touch") or self.state != "play":
            return
        edge = int(EDGE)
        zones = (("left", "left", 0, edge), ("mid", "up", edge, WIDTH - 2 * edge), ("right", "right", WIDTH - edge, edge))
        for name, icon, x, w in zones:
            on = self.ptr_zone == name
            a = 110 if on else (46 if self.started else 80)
            r = pygame.Rect(x + 16, HEIGHT - 300, w - 32, 96)      # clear of the lantern and the start prompt
            draw.round_rect(surf, r, (255, 255, 255, 22 if on else 10), 18)
            icons.draw_icon(surf, icon, r.center, 34, theme.TEXT, alpha=a + 60)
            label = {"left": "Turn", "mid": "Walk, drag to steer", "right": "Turn"}[name]
            draw_text(surf, label, (r.centerx, r.bottom - 22), 13, theme.TEXT_DIM, anchor="center", alpha=a + 60)


def _solid(size, color):
    s = pygame.Surface(size)
    s.fill(color)
    return s


def _wash(h):
    """A soft vertical band of portal blue, brightest down the middle."""
    w = 220
    band = pygame.Surface((w, h), pygame.SRCALPHA)
    for x in range(w):
        k = (1 - abs(x - w / 2) / (w / 2)) ** 2
        band.fill((110, 170, 255, int(190 * k)), (x, 0, 1, h))
    return band

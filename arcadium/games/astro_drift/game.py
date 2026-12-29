"""Astro Drift gameplay: inertia ship, splitting rocks, saucers, waves.

The rules live here and are the same in both windows. The classic window draws itself below; the engine window's scene
(``view3d``) reads the same state and is told of moments through ``_tell``.

What comes at you is drawn from dice of its own (``dice``), never from the common chance that effects and sounds use: whoever
plays the same day meets the same rocks and saucers, however they fly.
"""

from __future__ import annotations

import math
import random
from typing import NamedTuple

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import approach, clamp
from ...gfx import draw, icons, theme
from ...gfx.text import draw_text, draw_vtext
from ...ui import hud
from ..base import GameScene
from . import shapes as sh
from . import sound

SHIP_R = 12.0
TURN_KEYS = 4.6          # rad/s with keys / stick
TURN_POINTER = 8.5       # rad/s chasing the pointer
THRUST = 340.0
MAX_SPEED = 540.0
DRAG = 0.22              # per second, light so the ship feels like it glides
BRAKE = 2.6
FIRE_CD = 11 / 60        # seconds from one shot to the next, however many pictures a second there are
STEP = 1 / 50            # and a longer one than this is worked out in parts, or shots would jump over small rocks
MAX_BULLETS = 7
BULLET_SPEED = 800.0
BULLET_LIFE = 0.95
EXTRA_LIFE_EVERY = 10000
CHEAP = 5                # so many ships come that often, and every one after that takes twice the points
MULT_MOST = 10.0         # (Zen) the highest multiplier there is,
MULT_ROCK = 0.05         # what every rock adds to it,
MULT_WAVE = 0.3          # and every wave
ZEN_SECONDS = 180.0
JUMP_COOLDOWN = 3.0
JUMP_TIME = 0.55
SAFE = 2.8               # seconds nothing can touch a ship that has just arrived, or a run that has just begun
ROOM = 70.0              # pixels round the place a jump leads to that stay free
AHEAD = 1.0              # for so many seconds, if there is such a place
GAP = 2.4                # seconds between two waves
APART = 260.0            # pixels: no rock of a new wave starts closer to your ship than this
SHIP_COLOR = (230, 245, 255)
FLAME = (255, 170, 80)
ENEMY = (255, 100, 140)
BTN_FIRE = pygame.Rect(1110, 530, 130, 130)
BTN_JUMP = pygame.Rect(980, 590, 96, 96)
ROCK_SCORE = [20, 50, 100]
CHILD_SPEED = [(40, 85), (75, 135), (110, 185)]
CLOSE = 26.0             # pixels between your hull and a rock's when it is a close shave
RISING = 1.45            # seconds before a wave begins that it is heard on its way up
LOOK_FOR = 9.0          # seconds the engine window shows how a run went before it goes on to the results,
SKIP_AFTER = 1.6        # unless something is pressed after this much of it; R starts again without them
NEARLY = 0.1             # this near to your best (a share of it) is close
PLACE_NAMES = {"rings": "the Rings", "thaw": "the Thaw", "forge": "the Forge", "reef": "the Reef", "home": "home"}
ROCKS = ("large", "middle", "small")
KINDS = {"large": ("Large rocks", "They are slow: go round them."), "middle": ("Medium rocks", "Keep a way out open behind you."),
         "small": ("Small rocks", "They are the fastest: break one large rock at a time."), "big": ("Large saucers", "They fire anywhere: stay well away."),
         "little": ("Small saucers", "They aim at you: never fly straight for long."), "jump": ("Failed jumps", "Keep them for when nothing else helps.")}       # what ships are lost to
RUMBLE = {               # what each moment does to a gamepad: (low, high, ms), and how much it matters: a small thing never cuts a big one short
    "beat": (0.12, 0.0, 60, 0), "fly": (0.24, 0.08, 600, 0), "kick": (0.14, 0.0, 90, 1), "wait": (0.0, 0.25, 50, 1), "step": (0.0, 0.22, 60, 1), "small": (0.0, 0.2, 45, 1),
    "near": (0.22, 0.05, 130, 1), "go": (0.1, 0.25, 110, 1), "middle": (0.14, 0.24, 70, 2), "large": (0.38, 0.26, 130, 3), "gift": (0.12, 0.4, 170, 3), "clear": (0.18, 0.32, 260, 3),
    "best": (0.3, 0.5, 240, 4), "jump": (0.25, 0.6, 300, 4), "arrive": (0.5, 0.45, 190, 4), "wreck": (0.55, 0.5, 260, 5), "back": (0.25, 0.45, 220, 5), "lost": (1.0, 0.85, 640, 7)}


def gift_at(n: int) -> int:
    """The score that brings the ``n``-th extra ship."""
    return EXTRA_LIFE_EVERY * (n + max(0, n - CHEAP))


def character(wave: int) -> str:
    """What a wave is like. Each of the three in a place is different: rocks from everywhere, a stream of them that all go the same
    way (the second time round the places, half of them come the other way), and rubble, which is broken already."""
    return ("rubble", "field", "stream" if wave < 13 else "cross")[wave % 3]


CHARACTERS = {"field": "", "stream": "a stream", "cross": "two streams", "rubble": "rubble"}         # what that is called on the radio


def count(n: int, what: str) -> str:
    return f"{n:,} {what if n == 1 else what + 's'}"


class Loss(NamedTuple):
    """A ship that was lost."""

    at: float                       # seconds into the run
    wave: int
    by: str                         # what took it (one of ``KINDS``)
    edge: bool                      # whether that came round the edge
    mult: float                     # (Zen) the multiplier it had, and what was left of that
    left: float


class Rock:
    __slots__ = ("x", "y", "vx", "vy", "size", "r", "ang", "spin", "pts", "flash")

    def __init__(self, x, y, vx, vy, size, rnd):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.size = size
        self.r = sh.ROCK_RADIUS[size]
        self.ang = rnd.uniform(0, math.tau)
        self.spin = rnd.uniform(-1.1, 1.1) * (1.6 - size * 0.4)
        self.pts = sh.rock_shape(rnd)
        self.flash = 0.0

    @property
    def dice(self) -> random.Random:
        """What happens to this rock: the same whenever and by whomever it is hit."""
        return random.Random(repr(self.pts))


class Saucer:
    __slots__ = ("x", "y", "vx", "vy", "big", "r", "turn_t", "shot_t", "t", "dice")

    def __init__(self, big, from_left, y, dice=random):
        self.big = big
        self.dice = dice
        self.r = 24.0 if big else 15.0
        self.x = -30.0 if from_left else WIDTH + 30.0
        self.y = y
        self.vx = (1 if from_left else -1) * (150.0 if big else 200.0)
        self.vy = 0.0
        self.turn_t = dice.uniform(0.6, 1.4)
        self.shot_t = dice.uniform(0.7, 1.3)
        self.t = 0.0


class AstroDrift(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.zen = mode == "Zen"
        self.view = None                   # the engine window's 3D scene (view3d)
        self.dice = random.Random(random.random())             # what the run has in store
        self.luck = random.Random(self.dice.random())          # where hyperspace leads
        self.saucer_dice = random.Random(self.dice.random())
        self.coming: list[Rock] = []       # the rocks of the next wave, where they will start
        self.coming_wave = 0               # and which wave that is
        self.lives = 3
        self.gifts = 0                     # extra ships the score has brought
        self.next_life = gift_at(1)
        self.wave = 0
        self.wave_state = "intro"       # intro | active | gap
        self.wave_t = 0.0
        self.banner_t = 0.0
        self.started = False
        self.rocks: list[Rock] = []
        self.saucers: list[Saucer] = []
        self.bullets: list[list] = []      # x, y, vx, vy, life
        self.ebullets: list[list] = []
        self.shards: list[list] = []       # x, y, vx, vy, ang, spin, half-length, life, max life, colour
        self.stars: list[list] = []
        # ship
        self.sx, self.sy = WIDTH / 2, HEIGHT / 2
        self.svx = self.svy = 0.0
        self.sang = -math.pi / 2
        self.alive = True
        self.invuln = 0.0
        self.respawn_t = 0.0
        self.fire_cd = 0.0
        self.thrusting = self.braking = False
        self.jump_t = 0.0
        self.jump_cd = 0.0
        self.beat_t = 1.0
        self.beat_i = 0
        self.saucer_t = 14.0
        # score bits
        self.mult = 1.0
        self.best_mult = 1.0
        self.zen_left = ZEN_SECONDS
        self.kills = 0
        self.saucer_kills = 0
        self.shots = 0
        self.hits = 0
        self.wave_deaths = 0
        # what the run was like, for its end
        self.before = self._best_before()  # what there is to beat
        self.beaten = False
        self.flown = 0.0                   # seconds since the first move
        self.losses: list[Loss] = []
        self.downed = dict.fromkeys((*ROCKS, "big", "little"), 0)              # how many of each kind went to pieces
        self.wrecks: list[tuple] = []      # saucers shot down: (in which wave, "big" or "little")
        self.flawless: list[int] = []      # waves without a lost ship
        self.jumps = 0
        self.climb: list[tuple] = [(0.0, 1.0)]     # (Zen) how the multiplier went: (seconds, what it was from then on)
        self.over_t = 0.0                  # seconds since the run ended
        self.pause_req = False
        self.tutorial_t = 0.0
        self.pointer_prev = False
        self.by_mouse = False              # (engine window) whether the pointer steers, or keys and sticks
        self.fingers: dict = {}            # where fingers are in the engine window, which has no bars at its sides
        self.jump_buf = 0.0
        self._bg = None
        self._make_sounds()
        self._spawn_wave(1)
        host = getattr(app, "engine", None)
        if host is None:
            self.stars = [[random.uniform(0, WIDTH), random.uniform(0, HEIGHT), random.choice((0.25, 0.5, 1.0))]
                          for _ in range(150)]
        else:
            from .view3d import DriftView

            self.native = True
            self.view = DriftView(host, self)
            self.particles.limit = 0       # what flies about is in the 3D scene instead

    def _best_before(self) -> int | None:
        """The best so far as this run begins: today's, in the daily challenge."""
        best = self.best if self.daily is None else (self.app.progress.day_entry(self.daily.key) or {}).get("best")
        return int(best) if isinstance(best, int | float) and best > 0 else None

    # ------------------------------------------------------------------ the engine window
    def draw_gpu(self, gfx) -> None:
        """The engine window: the sky, everything in it, and the HUD (``view3d``)."""
        self.view.draw(gfx)

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

    def handle(self, e) -> None:
        if self.view is not None and e.type in (pygame.FINGERDOWN, pygame.FINGERMOTION):
            w, h = self.view.ui_size
            self.fingers[e.finger_id] = (e.x * w, e.y * h)

    @property
    def toast_low(self) -> float:
        """How far over the lower edge of the engine window trophy notices begin: under the field, as far as there is room."""
        return 40.0 if self.view is None else self.view.hud.sill or self.view.hud.notices()

    def _tell(self, kind: str, **kw) -> bool:
        """Let the engine window's scene react to a moment; False in the classic window, which shows its own."""
        if self.view is None:
            return False
        self.view.event(kind, **kw)
        return True

    # ------------------------------------------------------------------ what is heard, and felt
    def _make_sounds(self) -> None:
        a = self.audio
        for name, recipe in sound.SHOTS.items():
            a.define(name, recipe)
        here = "home" if self.zen else sound.PLACES[0]
        a.warm(*sound.SOON, sound.CRUSTS[here])
        self._loops = sound.loops()
        first = sound.air(here)
        a.prepare_loops({k: self._loops[k] for k in sorted(self._loops, key=lambda k: k != first)})     # what is heard first, first
        self._ear = random.Random(random.random())      # what is heard has a chance of its own
        self._air: dict[str, float] = {}                # how loud the radio plays each place just now
        self._level = {"ad_burn": 0.0, "ad_jets": 0.0, "ad_big": 0.0, "ad_small": 0.0}       # and how loud what goes on and on is
        self._side = dict.fromkeys(self._level, 0.0)    # and where
        self._heading = self.sang                       # where the ship pointed when it was last listened to
        self._far_t = self._ear.uniform(6.0, 10.0)
        self._last_far = ""
        self._soon: list = []                           # sounds on their way: [seconds, name, volume, pitch, pan]
        self._row = [0, 9.0]                            # hearts that rang one after another: [how many, seconds since the last]
        self._felt = [0, 0.0]                           # how much the rumble matters that is still going, and its seconds left
        self._close: dict = {}                          # rocks next to the ship: id -> [rock, pixels between them, whether it came nearer]

    def place(self) -> str:
        """The place the game is in, or on its way to."""
        return sound.place(self.coming_wave if self.wave_state == "gap" else self.wave, self.zen)

    def feel(self, kind: str, k: float = 1.0) -> None:
        """Shake the gamepad for a moment, ``k`` as hard as it can be, unless something that matters more is still doing so."""
        low, high, ms, weight = RUMBLE[kind]
        if self._felt[1] > 0.0 and weight < self._felt[0]:
            return
        self._felt = [weight, ms / 1000.0]
        self.input.rumble(low * k, high * k, ms)

    def hear(self, name: str, volume: float, pitch: float = 1.0, at: float | None = None, after: float = 0.0, cooldown: float = 0.0) -> None:
        """Play a sound, now or ``after`` some seconds, from where ``at`` (an x on the field) is in the picture."""
        pan = 0.0 if at is None else self._pan(at)
        if after > 0.0:
            self._soon.append([after, name, volume, pitch, pan])
        else:
            self.audio.play(name, volume, pitch=pitch, pan=pan, cooldown=cooldown)

    @staticmethod
    def _pan(x: float) -> float:
        return clamp((x - WIDTH / 2) / (WIDTH / 2), -1.0, 1.0) * 0.7

    def _vary(self) -> float:
        """No two of them sound quite alike. (Only three pitches: each is worked out once and kept.)"""
        return self._ear.choice((0.96, 1.0, 1.04))

    def _hums(self, dt: float) -> dict:
        """How loud what goes on and on ought to be, and from where: the engine, the gas that turns the ship, and saucers."""
        flying = self.alive and self.jump_t <= 0 and self.started and not self.over
        turned = abs((self.sang - self._heading + math.pi) % math.tau - math.pi)
        self._heading = self.sang
        turning = min(1.0, turned / max(dt, 1e-3) / TURN_KEYS) if turned < 2.0 * TURN_POINTER * max(dt, 1 / 60) else 0.0
        me = self._pan(self.sx)
        out = {"ad_burn": (0.36 * (flying and self.thrusting), me), "ad_jets": (0.10 * max(turning, 0.8 * self.braking) * flying, me)}
        for name, big, loud in (("ad_big", True, 0.26), ("ad_small", False, 0.24)):
            best = (0.0, 0.0)
            for s in self.saucers:
                if s.big == big and self.started and not self.over:
                    inside = clamp((min(s.x, WIDTH - s.x) + 60.0) / 90.0)
                    near = clamp(1.0 - math.hypot(s.x - self.sx, wrap_d(s.y, self.sy, HEIGHT)) / 700.0)
                    best = max(best, (loud * inside * (0.6 + 0.4 * near), self._pan(s.x)))
            out[name] = best
        return out

    def _sounds(self, dt: float) -> None:
        """What goes on and on: the radio, the engine, saucers. Then something far off now and then, and whatever was on its way."""
        a, here = self.audio, self.place() if self.view is None else self.view.here
        self._air.setdefault(here, 0.0)
        for name in list(self._air):
            level = self._air[name] = approach(self._air[name], 1.0 if name == here else 0.0, dt * (0.7 if name == here else 1.2))
            if level > 0.0:
                a.loop(sound.air(name), self._loops[sound.air(name)], sound.BED_LEVEL[name] * level)
            elif name != here:
                del self._air[name]
        for name, (want, pan) in self._hums(dt).items():
            level = self._level[name] = self._level[name] + (want - self._level[name]) * min(1.0, dt * (18.0 if want > self._level[name] else 9.0))
            if want > 0.0:
                self._side[name] = pan
            if level > 0.004:
                a.loop(name, self._loops[name], level, self._side[name])
        self._far_t -= dt
        if self.wave_state == "gap" and self.place() != sound.place(self.wave, self.zen):
            self._far_t = max(self._far_t, 4.0)         # (not on the way from one place to another)
        if self._far_t <= 0.0 and not self.over:
            what, least, most = sound.FAR[here]
            self._far_t = self._ear.uniform(least, most)
            name, volume = self._ear.choice([w for w in what if w[0] != self._last_far])          # (never the same one twice in a row)
            self._last_far = name
            pan = self._ear.uniform(*sound.WHERE.get(name, (-0.85, 0.85)))
            pan = math.copysign(max(0.25, abs(pan)), pan)                   # (where the one who makes it is to be seen, and never in the middle)
            self._tell("heard", what=name, pan=pan)
            a.play(name, volume, pitch=self._ear.uniform(0.95, 1.05), pan=pan)
        self._row[1] += dt
        self._felt[1] -= dt
        for it in self._soon:
            it[0] -= dt
        for _t, name, volume, pitch, pan in [it for it in self._soon if it[0] <= 0.0]:
            a.play(name, volume, pitch=pitch, pan=pan)
        self._soon = [it for it in self._soon if it[0] > 0.0]

    def _shaves(self) -> None:
        """A rock that only just missed you is heard, at the moment it is nearest."""
        if not self.alive or self.over or self.jump_t > 0 or self.invuln > 0 or not self.started:
            self._close = {}
            return
        close = {}
        for r in self.rocks:
            gap = math.hypot(wrap_d(self.sx, r.x, WIDTH), wrap_d(self.sy, r.y, HEIGHT)) - r.r - SHIP_R
            if gap > 3.0 * CLOSE:
                continue
            was = self._close.get(id(r))
            came = was is not None and (gap < was[1] or was[2])
            if came and gap > was[1] and was[1] < CLOSE:
                fast = clamp(math.hypot(r.vx - self.svx, r.vy - self.svy) / 260.0, 0.35, 1.0)
                self.hear("ad_near", (0.9, 0.7, 0.5)[r.size] * fast, (0.8, 1.0, 1.3)[r.size], r.x, cooldown=0.12)
                self.feel("near", (1.0, 0.75, 0.5)[r.size] * fast)
                self._tell("near", rock=r)
                came = False                            # (once each time it comes)
            close[id(r)] = [r, gap, came]
        self._close = close

    def fly(self) -> None:
        """Off to another place. (In the engine window the picture says when: it waits until the next world is there.)"""
        self.hear("ad_fly", 0.8)
        self.feel("fly")

    # ------------------------------------------------------------------ input
    def _buttons_visible(self):
        return self.input.last_device in ("mouse", "touch")

    def _controls(self):
        """Merge keyboard, stick, mouse and touch into one control state."""
        inp = self.input
        ax, ay = inp.axis()
        c = {"rot": ax if abs(ax) > 0.2 else 0.0, "thrust": ay < -0.3, "brake": ay > 0.6,
             "fire": inp.held("action"), "jump": inp.pressed("action2"), "aim": None, "any": False}
        if self.view is not None:
            return self._pointers(c)
        if inp.last_device not in ("mouse", "touch"):
            return c
        if inp.touches:
            steer = None
            fire_btn = False
            for pos in inp.touches.values():
                if BTN_FIRE.collidepoint(pos):
                    fire_btn = True
                elif not BTN_JUMP.collidepoint(pos) and steer is None:
                    steer = pos
            if inp.touch_started_in(BTN_JUMP) is not None:
                c["jump"] = True
            c["fire"] = c["fire"] or fire_btn
            if steer is not None:
                c["aim"] = steer
                c["thrust"] = True
                c["fire"] = True
            c["any"] = True
        else:
            mp = inp.mouse_pos
            on_btn = BTN_FIRE.collidepoint(mp) or BTN_JUMP.collidepoint(mp)
            c["aim"] = mp if (inp.mouse_moved or inp.mouse_down(1) or self.pointer_prev) else None
            self.pointer_prev = c["aim"] is not None
            if inp.mouse_down(1) and not on_btn:
                c["thrust"] = True
                c["fire"] = True
            if inp.mouse_down(3):
                c["fire"] = True
            if inp.mouse_down(1) and BTN_FIRE.collidepoint(mp):
                c["fire"] = True
            if inp.clicked(1) and BTN_JUMP.collidepoint(mp):
                c["jump"] = True
            c["any"] = bool(inp.mouse_pressed)
        return c

    def _pointers(self, c):
        """The engine window's mouse and fingers, added to what keys and sticks say. Once the mouse has moved, the ship turns to
        it until a key or a stick turns the ship: firing or jumping with a key changes nothing about that."""
        inp, hud = self.input, self.view.hud
        self.fingers = {f: at for f, at in self.fingers.items() if f in inp.touches}
        if inp.touches:
            steer = None
            for f, at in {**inp.touches, **self.fingers}.items():
                on = hud.button_at(at)
                c["fire"] = c["fire"] or on == "fire"
                c["jump"] = c["jump"] or (on == "jump" and f in inp.touches_started)
                self.pause_req = self.pause_req or (on == "pause" and f in inp.touches_started)
                steer = at if on is None and steer is None else steer
            if steer is not None:
                c["aim"], c["thrust"], c["fire"] = self.view.aim(steer), True, True
            c["any"], self.by_mouse = True, False
            return c
        if c["rot"] or inp.last_device == "gamepad":
            self.by_mouse = False
        elif inp.last_device == "mouse" and (inp.mouse_moved or inp.mouse_pressed):
            self.by_mouse = True
        if self.by_mouse:
            c["aim"] = self.view.aim(inp.mouse_pos)
            c["thrust"] = c["thrust"] or inp.mouse_down(1)
            c["fire"] = c["fire"] or inp.mouse_down(1) or inp.mouse_down(3)
            c["jump"] = c["jump"] or inp.clicked(2)
            c["any"] = bool(inp.mouse_pressed)
        return c

    # ------------------------------------------------------------------ waves
    @property
    def speed_factor(self):
        return pace(self.wave)

    @property
    def jump_risk(self) -> float:
        """How likely a jump is to go wrong, 0 to 1."""
        return 0.08 if self.zen else min(0.32, 0.12 + 0.012 * self.wave)

    @staticmethod
    def _edge_point(dice) -> tuple:
        """Somewhere along the field's edge, 40 pixels outside it, which is 40 pixels inside the opposite one."""
        side = dice.randrange(4)
        if side < 2:
            return dice.uniform(0, WIDTH), HEIGHT - 40.0 if side == 0 else 40.0
        return WIDTH - 40.0 if side == 2 else 40.0, dice.uniform(0, HEIGHT)

    def too_near(self, x, y) -> bool:
        """Whether a rock must not start there, because of your ship. (The sky has no edge: the near side counts.)"""
        return math.hypot(wrap_d(self.sx, x, WIDTH), wrap_d(self.sy, y, HEIGHT)) <= APART

    def _free(self, x, y, r, but=None) -> bool:
        """Whether a rock ``r`` in radius would touch none of the coming ones there (``but`` itself)."""
        return not any(_near(x, y, o.x, o.y, r + o.r) for o in self.coming if o is not but)

    def _plan_wave(self, n) -> None:
        """Settle which rocks wave ``n`` has, where they start and how they fly, before anybody meets them."""
        dice = random.Random(self.dice.random())
        self.coming_wave, self.coming = n, []
        kind, way = character(n), dice.uniform(0, math.tau)
        large, middle = min(10, 3 + n), min(3, (n - 4) // 2) if n >= 6 else 0
        if kind == "rubble":                       # (two halves for a whole one)
            whole = (large + 2) // 3
            large, middle = whole, middle + 2 * (large - whole)
        for size, count in ((0, large), (1, middle)):
            for i in range(count):
                x, y = self._edge_point(dice)
                for _ in range(200):               # no two in the same place
                    if self._free(x, y, sh.ROCK_RADIUS[size]):
                        break
                    x, y = self._edge_point(dice)
                a, sp = dice.uniform(0, math.tau), dice.uniform(*CHILD_SPEED[size]) * pace(n)
                if kind in ("stream", "cross"):
                    a = way + (a - math.pi) * 0.06 + (math.pi if kind == "cross" and i % 2 else 0.0)
                    sp = (sp + CHILD_SPEED[size][1] * pace(n)) * 0.6
                self.coming.append(Rock(x, y, math.cos(a) * sp, math.sin(a) * sp, size, dice))

    def _spawn_wave(self, n):
        if self.coming_wave != n:
            self._plan_wave(n)
        for r in self.coming:                      # one that would start next to your ship starts somewhere else
            dice = r.dice
            for tries in range(400):
                if not self.too_near(r.x, r.y) and self._free(r.x, r.y, r.r, r):
                    break
                if tries < 200:
                    r.x, r.y = self._edge_point(dice)
                else:                              # (the edge is full: then anywhere, but never in another rock)
                    r.x, r.y = dice.uniform(0, WIDTH), dice.uniform(0, HEIGHT)
        self.rocks += self.coming
        self.coming = []
        self.wave = n
        self.wave_state = "active"
        self.wave_deaths = 0
        self.saucer_dice = random.Random(self.dice.random())
        self.saucer_t = max(5.0, self.saucer_dice.uniform(10, 17) - n)
        self.banner_t = 2.2
        self._tell("wave")
        if n > 1:
            self.hear("ad_wave", 0.6)

    # ------------------------------------------------------------------ main loop
    def update(self, dt):
        super().update(dt)
        if self.view is not None and not self.view.loaded:
            self.play_time = 0.0
            return                                 # the rocks are still being made: nothing moves until they show
        if self.over:
            self.over_t += dt
            if self._look_on():
                return
        self._sounds(dt)
        self._update_stars(dt)
        self._update_shards(dt)
        c = self._controls()
        if self.pause_req:
            self.pause_req = False
            self.app.auto_pause()
            return
        # buffer the jump press so a hitstop freeze cannot swallow it
        self.jump_buf = max(0.0, self.jump_buf - dt)
        if c["jump"]:
            self.jump_buf = 0.2
            if self.jump_cd > 0.2 and self.jump_t <= 0 and self.alive and self.started and not self.over:
                self._tell("wait")
                self.hear("ad_wait", 0.7, cooldown=0.1)
                self.feel("wait")
        if self.frozen:
            return
        c["jump"] = self.jump_buf > 0
        if not self.started and (c["rot"] or c["thrust"] or c["fire"] or c["jump"] or c["any"]
                                 or self.input.any_pressed()):
            self.started = True
            self.jump_buf, c["jump"] = 0.0, False  # the key that starts the run must not risk a jump as well,
            self.invuln = SAFE                     # and rocks have drifted about since the field was laid out
            self._tell("go")
            self.hear("ad_wave", 0.6)
            self.feel("go")
        self.banner_t = max(0.0, self.banner_t - dt)
        self.tutorial_t += dt if self.started else 0.0
        parts = max(1, math.ceil(dt / STEP - 1e-6))
        for i in range(parts):
            if i and self.frozen:
                break
            self._play(dt / parts, c)

    def _play(self, dt, c) -> None:
        """One small step of the game."""
        self.flown += dt if self.started and not self.over else 0.0
        if self.jump_cd > 0.0:
            self.jump_cd = max(0.0, self.jump_cd - dt)
            if self.jump_cd == 0.0 and self.alive and not self.over:
                self._tell("ready")
                self.hear("ad_ready", 0.7)
        self.invuln = max(0.0, self.invuln - dt)
        if self.zen and self.started and not self.over:
            self.zen_left -= dt
            if self.zen_left <= 0:
                self._finish_zen()
        if self.over:
            if self.alive:
                self._drift(dt)
        elif self.alive:
            self._update_ship(dt, c)
        else:
            self._update_respawn(dt)
        self._update_rocks(dt)
        self._update_bullets(dt)
        if not self.zen:
            self._update_saucers(dt)
        self._collisions()
        self._shaves()
        self._update_wave(dt)
        self._beat(dt)

    def _update_stars(self, dt):
        for s in self.stars:
            s[0] = (s[0] - self.svx * 0.03 * s[2] * dt + 4 * s[2] * dt) % WIDTH
            s[1] = (s[1] - self.svy * 0.03 * s[2] * dt) % HEIGHT

    def _update_shards(self, dt):
        for s in self.shards:
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[4] += s[5] * dt
            s[7] -= dt
        self.shards = [s for s in self.shards if s[7] > 0]

    # ------------------------------------------------------------------ ship
    def _update_ship(self, dt, c):
        if self.jump_t > 0:
            self.jump_t -= dt
            if self.jump_t <= 0:
                self._arrive()
            return
        # steering
        if c["aim"] is not None:
            tx, ty = c["aim"]
            if math.hypot(tx - self.sx, ty - self.sy) > 26:
                want = math.atan2(ty - self.sy, tx - self.sx)
                diff = (want - self.sang + math.pi) % math.tau - math.pi
                step = TURN_POINTER * dt
                self.sang += clamp(diff, -step, step)
        if c["rot"]:
            self.sang += c["rot"] * TURN_KEYS * dt
        # thrust and drag
        was, self.thrusting = self.thrusting, bool(c["thrust"]) and self.started
        self.braking = bool(c["brake"]) and self.started
        if self.thrusting and not was:
            self.hear("ad_kick", 0.6, at=self.sx, cooldown=0.25)
            self.feel("kick")
        if self.thrusting:
            self.svx += math.cos(self.sang) * THRUST * dt
            self.svy += math.sin(self.sang) * THRUST * dt
            bx = self.sx - math.cos(self.sang) * 14
            by = self.sy - math.sin(self.sang) * 14
            self.particles.emit(bx, by, 1, FLAME, speed=(60, 150), angle=(math.degrees(self.sang) + 160,
                                math.degrees(self.sang) + 200), life=(0.2, 0.45), size=(1.6, 3.2), drag=2.0,
                                colors=[FLAME, (255, 220, 140), (255, 120, 60)])
        k = BRAKE if c["brake"] else DRAG
        damp_k = math.exp(-k * dt)
        self.svx *= damp_k
        self.svy *= damp_k
        sp = math.hypot(self.svx, self.svy)
        if sp > MAX_SPEED:
            self.svx *= MAX_SPEED / sp
            self.svy *= MAX_SPEED / sp
        self.sx = (self.sx + self.svx * dt) % WIDTH
        self.sy = (self.sy + self.svy * dt) % HEIGHT
        # fire
        self.fire_cd = max(self.fire_cd - dt, -dt)
        if c["fire"] and self.fire_cd <= 0 and len(self.bullets) < MAX_BULLETS and self.started:
            self._fire()
        if c["jump"] and self.jump_cd <= 0 and self.started:
            self._jump()

    def _drift(self, dt):
        """Three quiet minutes are over: the engine is off, and the ship glides on."""
        self.thrusting = self.braking = False
        self.sx = (self.sx + self.svx * dt) % WIDTH
        self.sy = (self.sy + self.svy * dt) % HEIGHT

    def _fire(self):
        self.fire_cd += FIRE_CD
        ca, sa = math.cos(self.sang), math.sin(self.sang)
        self.bullets.append([self.sx + ca * 20, self.sy + sa * 20, ca * BULLET_SPEED + self.svx * 0.4,
                             sa * BULLET_SPEED + self.svy * 0.4, BULLET_LIFE])
        self.shots += 1
        self._tell("fire")
        self.hear("ad_fire", 0.75, self._vary(), self.sx, cooldown=0.05)
        # tiny recoil keeps the ship feeling heavy
        self.svx -= ca * 6
        self.svy -= sa * 6

    def _jump(self):
        self.jump_buf = 0.0
        self.jumps += 1
        self.jump_t = JUMP_TIME
        self.jump_cd = JUMP_COOLDOWN
        self._tell("jump", x=self.sx, y=self.sy)
        self.hear("ad_jump", 0.8, at=self.sx)
        self.feel("jump")
        self.particles.emit(self.sx, self.sy, 12, theme.CYAN, speed=(60, 260), life=(0.25, 0.5), size=(1.5, 3), drag=3)
        self.particles.emit(self.sx, self.sy, 1, theme.CYAN, kind="ring", size=(50, 50), end_size=0.2, life=(0.35, 0.35),
                            speed=(0, 0), drag=0)
        self.svx = self.svy = 0.0

    def _room(self, x, y) -> float:
        """How far everything that hurts stays away from a ship that waits there for a moment."""
        room = 999.0
        for ox, oy, vx, vy, r in [*((k.x, k.y, k.vx, k.vy, k.r) for k in self.rocks), *((k.x, k.y, k.vx, k.vy, k.r) for k in self.saucers),
                                  *((b[0], b[1], b[2], b[3], 3.0) for b in self.ebullets)]:
            dx, dy, fast = wrap_d(x, ox, WIDTH), wrap_d(y, oy, HEIGHT), max(1.0, vx * vx + vy * vy)
            for px in (dx, dx - math.copysign(WIDTH, dx)):                    # (what flies away may soon be back from the other side)
                for py in (dy, dy - math.copysign(HEIGHT, dy)):
                    t = clamp(-(px * vx + py * vy) / fast, 0.0, AHEAD)
                    room = min(room, math.hypot(px + vx * t, py + vy * t) - r - SHIP_R)
        return room

    def _landing(self, dice) -> tuple:
        """Where a jump leads: anywhere there is room, so that the risk the dial shows is all there is to it."""
        best, most = None, -1e9
        for _ in range(60):
            at = dice.uniform(80, WIDTH - 80), dice.uniform(80, HEIGHT - 80)
            room = self._room(*at)
            if room >= ROOM:
                return at
            if room > most:
                best, most = at, room
        return best

    def _arrive(self):
        dice = random.Random(self.luck.random())       # (the same for everybody's third jump of the day, wherever the rocks are)
        fails = dice.random() < self.jump_risk
        self.sang = dice.uniform(0, math.tau)
        self.sx, self.sy = self._landing(dice)
        self.invuln = 0.35
        self._tell("arrive", x=self.sx, y=self.sy)
        self.particles.emit(self.sx, self.sy, 1, theme.CYAN, kind="ring", size=(70, 70), end_size=0.2, life=(0.4, 0.4),
                            speed=(0, 0), drag=0)
        self.particles.emit(self.sx, self.sy, 10, theme.CYAN, speed=(50, 200), life=(0.25, 0.5), size=(1.5, 3), drag=3)
        self.hear("ad_arrive", 0.8, at=self.sx)
        self.feel("arrive")
        if fails:
            if not self._tell("failed", x=self.sx, y=self.sy):
                self.floaters.add(self.sx, self.sy - 30, "Jump failed", theme.RED, 18, 1.0, 30)
            self._kill_ship("jump")

    def _update_respawn(self, dt):
        self.respawn_t -= dt
        if self.respawn_t > 0:
            return
        clear = all(math.hypot(wrap_d(r.x, WIDTH / 2, WIDTH), wrap_d(r.y, HEIGHT / 2, HEIGHT)) > r.r + 130
                    for r in self.rocks)
        clear = clear and all(math.hypot(s.x - WIDTH / 2, s.y - HEIGHT / 2) > 160 for s in self.saucers)
        if clear or self.respawn_t < -3.0:
            self.alive = True
            self.sx, self.sy = WIDTH / 2, HEIGHT / 2
            self.svx = self.svy = 0.0
            self.sang = -math.pi / 2
            self.invuln = SAFE
            self.jump_t = 0.0
            self._tell("back", x=self.sx, y=self.sy)
            self.particles.emit(self.sx, self.sy, 1, theme.WHITE, kind="ring", size=(90, 90), end_size=0.2,
                                life=(0.5, 0.5), speed=(0, 0), drag=0)
            self.hear("ad_back", 0.8)
            self.feel("back")

    def _kill_ship(self, by: str = "large", edge: bool = False):
        if not self.alive:
            return
        self.alive = self.thrusting = self.braking = False
        x, y = self.sx, self.sy
        self._tell("lost", x=x, y=y)
        self.shake.add(0.8)
        self.shockwave(x, y, 1.3)
        self.hitstop(0.09)
        self.flash.trigger(theme.RED, 0.3)
        self.hear("ad_lost", 1.0, at=x)
        self.feel("lost")
        pts = sh.xform(sh.SHIP_PTS, x, y, self.sang)
        for i in range(4):
            a, b = pts[i], pts[(i + 1) % 4]
            self._shard((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, math.hypot(a[0] - b[0], a[1] - b[1]) / 2,
                        math.atan2(b[1] - a[1], b[0] - a[0]), SHIP_COLOR, 1.9, 130)
        for _ in range(5):
            self._shard(x, y, random.uniform(3, 7), random.uniform(0, math.tau), random.choice((FLAME, SHIP_COLOR)),
                        1.0, 230)
        self.particles.emit(x, y, 20, theme.WHITE, speed=(60, 380), life=(0.3, 0.9), size=(1.5, 3.2), drag=2.5,
                            colors=[SHIP_COLOR, FLAME, theme.CYAN])
        self.particles.emit(x, y, 1, theme.WHITE, kind="ring", size=(120, 120), end_size=0.2, life=(0.5, 0.5),
                            speed=(0, 0), drag=0)
        self.respawn_t = 1.7
        self.wave_deaths += 1
        self.jump_t = 0.0
        old = self.mult
        if self.zen:
            self.mult = max(1.0, round(self.mult * 10) / 20)          # (in steps of what a rock adds)
            self._climbed()
        self.losses.append(Loss(self.flown, self.wave, by, edge, old, self.mult))
        if self.zen:
            if old > 1.0 and not self._tell("halved", old=old, x=x, y=y):
                self.floaters.add(x, y - 40, f"Multiplier x{old:.1f} > x{self.mult:.1f}", theme.AMBER, 16, 1.4, 30)
        else:
            self.lives -= 1
            if self.lives <= 0:
                self._finish_classic()

    def _shard(self, x, y, half, ang, color, life, speed):
        """A line of what broke, for the classic window. (The engine window's pieces are in ``effects3d``.)"""
        if self.view is not None:
            return
        v = random.uniform(0.4, 1.0) * speed
        a = random.uniform(0, math.tau)
        self.shards.append([x, y, math.cos(a) * v + self.svx * 0.3, math.sin(a) * v + self.svy * 0.3, ang,
                            random.uniform(-6, 6), half, life * random.uniform(0.7, 1.2), life, color])

    # ------------------------------------------------------------------ the end of a run
    @property
    def accuracy(self) -> int:
        """How many of a hundred shots hit something."""
        return int(100 * self.hits / self.shots) if self.shots else 0

    @property
    def clock(self) -> str:
        return f"{int(self.flown) // 60}:{int(self.flown) % 60:02d}"

    def _finish_classic(self):
        title, tip = self.ending()
        self.game_over(title=title, subtitle=tip, delay=self._look_for(1.6),
                       stats=[("Wave", self.wave), ("Rocks destroyed", self.kills), ("Saucers", self.saucer_kills), ("Accuracy", f"{self.accuracy}%")])

    def _finish_zen(self):
        title, tip = self.ending()
        self.game_over(won=True, title=title, subtitle=tip, delay=self._look_for(1.0),
                       stats=[("Wave", self.wave), ("Rocks destroyed", self.kills), ("Best multiplier", f"x{self.best_mult:.1f}"), ("Accuracy", f"{self.accuracy}%")])

    def ending(self) -> tuple[str, str]:
        """How the run went, in a few words, and what would help the next one."""
        n, before = self.score, self.before
        best = "today's best" if self.daily else "your best"
        if before is not None and n > before:
            title = ("The finest sunrise yet" if self.zen else "Farther than ever") if self.daily is None else "Today's finest flight"
            return title, f"{n - before:,} above {best} so far."
        if before is not None and n >= before * (1.0 - NEARLY):
            return ("So close", f"{before - n:,} more to reach {best}.") if n < before else (f"Level with {best}", "One more rock would have beaten it.")
        return "The sun is up" if self.zen else f"Adrift at {PLACE_NAMES[sound.place(self.wave)]}", self._advice()

    def _advice(self) -> str:
        """The first of these that fits."""
        lost = len(self.losses)
        if self.zen and not lost:
            return "Three quiet minutes, and not a ship lost."
        if not self.kills:
            return "You can turn and fire without moving: start with that."
        by = [k.by for k in self.losses]
        worst = max(KINDS, key=by.count)
        if by.count(worst) >= 2 and by.count(worst) * 2 > lost:
            name, helps = KINDS[worst]
            return f"{name} took {by.count(worst)} of your {lost} ships. {helps}"
        if not self.zen and 0 < self.next_life - self.score <= 1000:
            return f"{self.next_life - self.score:,} points short of another ship."
        if self.shots >= 60 and self.accuracy < 35:
            return f"{self.hits} of {self.shots} shots hit. Only {MAX_BULLETS} fly at a time: make them count."
        if self.zen:
            dear = max(self.losses, key=lambda k: k.mult - k.left)
            if dear.mult - dear.left >= 0.5:
                return f"A lost ship took your multiplier from x{dear.mult:.1f} to x{dear.left:.1f}."
            return "Every rock counts for a little more than the one before."
        if not self.jumps and self.wave >= 3:
            return "You never jumped. Most of the time that takes you out of a tight place."
        if lost and self.losses[-1].edge:
            return "The last one came round the edge. The sky has none."
        if self.wave >= 3 and not self.flawless:
            return "A wave without a lost ship is worth up to 2,000 points more."
        return "Break one large rock at a time: what comes out of it is faster."

    def _look_for(self, classic: float) -> float:
        """Seconds until the results."""
        return classic if self.view is None else LOOK_FOR

    def _look_on(self) -> bool:
        """How the run went is up for a look, in the engine window: a press goes on to the results, and R starts again without
        them. True when this scene is done."""
        if self.view is None or self._results is None:
            return False
        if self.over_t > 0.5 and self.input.pressed("restart"):
            self.input.consume()
            self.restart()
            return True
        if self.over_t > SKIP_AFTER and (self.input.any_pressed() or self.input.pressed("pause")):
            self._results_delay = 0.0
        return False

    # ------------------------------------------------------------------ score
    def _add_score(self, pts, x, y, color=theme.WHITE):
        if self.over:                              # shots still fly for a moment after the end, but the score is already settled
            return
        gain = int(pts * (self.mult if self.zen else 1))
        self.score += gain
        if not self._tell("points", points=gain, x=x, y=y, colour=color):
            self.floaters.add(x, y - 10, f"+{gain}", color, 14 if pts < 100 else 18, 0.8, 34)
        if self.zen:
            self._count_more(MULT_ROCK)
        self._gift()
        self._outdone()

    def _gift(self) -> None:
        """Another ship for every so many points, whatever they were for."""
        if not self.zen and self.score >= self.next_life:
            self.gifts += 1
            self.next_life = gift_at(self.gifts + 1)
            self.lives += 1
            if not self._tell("ship"):
                self.floaters.add(WIDTH / 2, 150, "Extra ship", theme.LIME, 24, 1.6, 30)
            self.hear("ad_gift", 0.8)
            self.feel("gift")
            self.flash.trigger(theme.LIME, 0.15)

    def _outdone(self) -> None:
        """Whether that was more than ever before: said once."""
        if self.before and self.score > self.before and not self.beaten:
            self.beaten = True
            self.hear("ad_best", 0.8, after=0.2)
            self.feel("best")
            if not self._tell("best"):
                self.floaters.add(WIDTH / 2, 190, "New best" if self.daily is None else "Today's best", theme.AMBER, 22, 1.6, 24)

    def _climbed(self) -> None:
        """The multiplier is another one now."""
        if self.mult != self.climb[-1][1]:
            self.climb.append((self.flown, self.mult))

    @property
    def toward(self) -> float:
        """How far the score has come from the last extra ship to the next one: 0 to 1."""
        last = gift_at(self.gifts)
        return clamp((self.score - last) / (self.next_life - last))

    def _count_more(self, by: float) -> None:
        """(Zen) Everything counts for a little more from now on."""
        old, self.mult = self.mult, min(MULT_MOST, round(self.mult + by, 2))
        self.best_mult = max(self.best_mult, self.mult)
        self._climbed()
        if self.mult >= MULT_MOST:
            self.unlock("full_multiplier")
        if int(self.mult) > int(old):
            self.hear("ad_step", 0.7, sound.STEPS[int(self.mult) - 2])
            self.feel("step")

    # ------------------------------------------------------------------ rocks / bullets / saucers
    def _update_rocks(self, dt):
        for r in self.rocks:
            r.x = (r.x + r.vx * dt) % WIDTH
            r.y = (r.y + r.vy * dt) % HEIGHT
            r.ang += r.spin * dt
            if r.flash > 0:
                r.flash = max(0.0, r.flash - dt * 6)

    def _update_bullets(self, dt):
        for lst in (self.bullets, self.ebullets):
            for b in lst:
                b[0] = (b[0] + b[2] * dt) % WIDTH
                b[1] = (b[1] + b[3] * dt) % HEIGHT
                b[4] -= dt
        self.bullets = [b for b in self.bullets if b[4] > 0]
        self.ebullets = [b for b in self.ebullets if b[4] > 0]

    def _update_saucers(self, dt):
        if self.wave_state == "active" and self.started and self.wave >= 2:
            self.saucer_t -= dt
            limit = 2 if self.wave >= 8 else 1
            if self.saucer_t <= 0 and len(self.saucers) < limit:
                p_small = clamp((self.wave - 3) * 0.12, 0.0, 0.7)
                if self.score > 40000:
                    p_small = 1.0
                dice = random.Random(self.saucer_dice.random())
                big = dice.random() >= p_small
                self.saucers.append(Saucer(big, dice.random() < 0.5, dice.uniform(100, HEIGHT - 100), dice))
                self.saucer_t = max(6.0, dice.uniform(14, 22) - self.wave)
                self._tell("saucer", saucer=self.saucers[-1])
                self.hear("ad_come", 0.7, 1.0 if big else 1.33, self.saucers[-1].x)
        keep = []
        for s in self.saucers:
            s.t += dt
            s.x += s.vx * dt
            s.y = (s.y + s.vy * dt) % HEIGHT
            s.turn_t -= dt
            if s.turn_t <= 0:
                s.turn_t = s.dice.uniform(0.8, 1.8)
                s.vy = s.dice.choice((-1, 0, 1)) * (110 if s.big else 150)
            s.shot_t -= dt
            # (from outside the field its shot would come out of nowhere on the far side)
            if s.shot_t <= 0 and self.alive and 0 <= s.x <= WIDTH:
                s.shot_t = s.dice.uniform(1.2, 1.8) if s.big else s.dice.uniform(0.8, 1.2)
                self._saucer_shoot(s)
            if -60 < s.x < WIDTH + 60:
                keep.append(s)
            else:
                self._tell("gone", saucer=s)
        self.saucers = keep

    def _saucer_shoot(self, s: Saucer):
        dx = sh.wrapped_delta(s.x, self.sx, WIDTH)
        dy = sh.wrapped_delta(s.y, self.sy, HEIGHT)
        ang = math.atan2(dy, dx)
        if s.big:
            # the big saucer mostly sprays near the ship, sometimes not even close
            ang += s.dice.uniform(-0.9, 0.9) if s.dice.random() < 0.65 else s.dice.uniform(-math.pi, math.pi)
            sp = 300.0
        else:
            ang += s.dice.uniform(-1, 1) * max(0.06, 0.34 - 0.025 * self.wave)
            sp = 380.0
        self.ebullets.append([s.x, s.y, math.cos(ang) * sp, math.sin(ang) * sp, 2.0, s.big])
        self._tell("shot_at", saucer=s, way=ang)
        self.hear("ad_efire" if s.big else "ad_dart", 0.65, self._vary(), s.x, cooldown=0.1)

    # ------------------------------------------------------------------ collisions
    def _collisions(self):
        # player bullets vs rocks and saucers
        for b in self.bullets[:]:
            hit = None
            for r in self.rocks:
                if _near(b[0], b[1], r.x, r.y, r.r * 0.92):
                    hit = r
                    break
            if hit is not None:
                self.bullets.remove(b)
                self.hits += 1
                self._break_rock(hit, b[2], b[3], True)
                continue
            for s in self.saucers:
                if _beside(b[0], b[1], s.x, s.y, s.r + 3):
                    self.bullets.remove(b)
                    self.hits += 1
                    if not s.big:
                        self.unlock("small_target")
                    self._kill_saucer(s)
                    break
        # saucer bullets can split rocks, but that is not worth any score
        for b in self.ebullets[:]:
            for r in self.rocks:
                if _near(b[0], b[1], r.x, r.y, r.r * 0.9):
                    if b in self.ebullets:
                        self.ebullets.remove(b)
                    self._break_rock(r, b[2], b[3], False)
                    break
        if not self.alive or self.over or self.jump_t > 0:
            return
        if self.invuln > 0 or not self.started:
            return
        for r in self.rocks:
            if _near(self.sx, self.sy, r.x, r.y, r.r * 0.85 + SHIP_R * 0.8):
                self._break_rock(r, self.svx, self.svy, False)
                self._kill_ship(ROCKS[r.size], abs(self.sx - r.x) > WIDTH / 2 or abs(self.sy - r.y) > HEIGHT / 2)
                return
        for s in self.saucers:
            if _beside(self.sx, self.sy, s.x, s.y, s.r + SHIP_R * 0.8):
                self._kill_saucer(s)
                self._kill_ship("big" if s.big else "little")
                return
        for b in self.ebullets:
            if _near(self.sx, self.sy, b[0], b[1], SHIP_R * 0.8 + 3):
                self.ebullets.remove(b)
                self._kill_ship("big" if b[-1] else "little", abs(self.sx - b[0]) > WIDTH / 2 or abs(self.sy - b[1]) > HEIGHT / 2)
                return

    def _break_rock(self, rk: Rock, bvx, bvy, scored):
        if rk not in self.rocks:
            return
        self.rocks.remove(rk)
        size = rk.size
        self.kills += 1
        self.downed[ROCKS[size]] += 1
        self._tell("split", rock=rk, way=math.atan2(bvy, bvx) if (bvx or bvy) else None)
        if scored:
            self.unlock("first_crack")
            self._add_score(ROCK_SCORE[size], rk.x, rk.y, sh.ROCK_COLORS[size])
        n = (9, 6, 4)[size]
        for _ in range(n):
            self._shard(rk.x, rk.y, rk.r * random.uniform(0.2, 0.5), random.uniform(0, math.tau), sh.ROCK_COLORS[size],
                        0.9, 90 + 40 * (2 - size))
        self.particles.emit(rk.x, rk.y, (10, 6, 4)[size], sh.ROCK_COLORS[size], speed=(40, 220), life=(0.25, 0.7),
                            size=(1.5, 3), drag=2.5)
        self.particles.emit(rk.x, rk.y, 1, sh.ROCK_COLORS[size], kind="ring", size=(rk.r * 2.4,) * 2, end_size=0.2,
                            life=(0.28, 0.28), speed=(0, 0), drag=0)
        near = 1.0 if scored else 0.6                   # (saucers shoot rocks as well)
        self.hear(sound.CRUSTS[self.place()], (0.9, 0.7, 0.5)[size] * near, sound.SIZE[size] * self._vary(), rk.x, cooldown=0.03)
        if size == 2:                                   # the last of it: its heart is free
            self._row = [self._row[0] + 1 if self._row[1] < 1.6 else 0, 0.0]
            self.hear("ad_heart", 0.6 * near, sound.climb(self._row[0]), rk.x, cooldown=0.03)
        if scored:
            self.feel(("large", "middle", "small")[size])
        self.shake.add((0.1, 0.0, 0.0)[size])
        if size == 0:
            self.hitstop(0.02)
        if size < 2:
            dice = rk.dice
            base = math.atan2(bvy, bvx) if (bvx or bvy) else dice.uniform(0, math.tau)
            for k in (-1, 1):
                a = base + k * dice.uniform(0.5, 1.3) + dice.uniform(-0.2, 0.2)
                sp = dice.uniform(*CHILD_SPEED[size + 1]) * self.speed_factor
                self.rocks.append(Rock(rk.x, rk.y, math.cos(a) * sp + rk.vx * 0.3, math.sin(a) * sp + rk.vy * 0.3,
                                       size + 1, dice))
            self._tell("pieces", rocks=self.rocks[-2:])

    def _kill_saucer(self, s: Saucer):
        if s not in self.saucers:
            return
        self.saucers.remove(s)
        self.saucer_kills += 1
        self.downed["big" if s.big else "little"] += 1
        self.wrecks.append((self.wave, "big" if s.big else "little"))
        pts = 200 if s.big else 1000
        self._tell("wreck", saucer=s)
        self._add_score(pts, s.x, s.y, ENEMY)
        self.shake.add(0.2)
        self.hitstop(0.05)
        self.hear("ad_wreck", 0.9, 1.0 if s.big else 1.2, s.x)
        self.feel("wreck")
        self.particles.emit(s.x, s.y, 16, ENEMY, speed=(60, 320), life=(0.3, 0.8), size=(1.5, 3.2), drag=2.5)
        self.particles.emit(s.x, s.y, 1, ENEMY, kind="ring", size=(100, 100), end_size=0.2, life=(0.4, 0.4),
                            speed=(0, 0), drag=0)
        for _ in range(8):
            self._shard(s.x, s.y, random.uniform(4, 10), random.uniform(0, math.tau), ENEMY, 1.1, 180)

    # ------------------------------------------------------------------ waves
    def _update_wave(self, dt):
        if self.wave_state == "active":
            if not self.rocks and not self.saucers and self.started and not self.over:
                self.wave_state = "gap"
                self.wave_t = GAP
                self._plan_wave(self.wave + 1)
                bonus = 0
                if self.wave_deaths == 0:
                    self.flawless.append(self.wave)
                if self.wave_deaths == 0 and not self.zen:
                    bonus = 250 * min(self.wave, 8)
                    self.score += bonus
                    self._gift()
                    self._outdone()
                    if self.wave >= 6:
                        self.unlock("clean_sweep")
                if not self._tell("clear", bonus=bonus):
                    self.floaters.add(WIDTH / 2, HEIGHT / 2 - 80, f"Flawless +{bonus}" if bonus else "Wave clear",
                                      theme.LIME if bonus else theme.CYAN, 22, 1.8, 20)
                if self.zen:
                    self._count_more(MULT_WAVE)
                self.hear("ad_flawless" if bonus else "ad_clear", 0.75, after=0.2)
                self.feel("clear")
                if self.view is None and self.place() != sound.place(self.wave, self.zen):
                    self.fly()
                self.ebullets.clear()
        elif self.wave_state == "gap":
            before, self.wave_t = self.wave_t, self.wave_t - dt
            if self.wave_t <= RISING < before:
                self.hear("ad_rise", 0.7)
            if self.wave_t <= 0:
                self._spawn_wave(self.wave + 1)

    def _beat(self, dt):
        """Two-note heartbeat that quickens as the field empties (classic mode only)."""
        if self.zen or not self.started or not self.alive or self.over or self.wave_state != "active":
            return
        self.beat_t -= dt
        if self.beat_t <= 0:
            weight = sum((3, 2, 1)[r.size] for r in self.rocks)
            self.beat_t = clamp(0.35 + weight * 0.022, 0.35, 1.0)
            self.beat_i ^= 1
            self._tell("beat")
            self.hear("ad_beat1" if self.beat_i else "ad_beat2", 0.55)
            if self.beat_t < 0.5:                       # hardly anything left: now you can feel it as well
                self.feel("beat")

    # ------------------------------------------------------------------ drawing
    def _background(self):
        if self._bg is None:
            s = pygame.Surface((WIDTH, HEIGHT))
            s.blit(draw.vgradient((WIDTH, HEIGHT), (10, 12, 30), sh.BG), (0, 0))
            for x, y, rad, col, st in ((260, 180, 520, (60, 40, 140), 0.24), (1050, 560, 560, (20, 70, 120), 0.22),
                                       (700, 120, 380, (110, 30, 90), 0.12)):
                draw.glow(s, (x, y), rad, col, st)
            s.blit(draw.vignette((WIDTH, HEIGHT), 170), (0, 0))
            self._bg = s
        return self._bg

    def draw(self, surf):
        surf.blit(self._background(), (0, 0))
        ox, oy = self.shake.offset
        for x, y, z in self.stars:
            c = int(70 + 150 * z)
            if z > 0.9:
                surf.fill((c, c, min(255, c + 30)), (x + ox * 0.3, y + oy * 0.3, 2, 2))
            else:
                surf.set_at((int(x), int(y)), (c, c, min(255, c + 20)))
        for r in self.rocks:
            self._draw_rock(surf, r, ox, oy)
        for s in self.saucers:
            self._draw_saucer(surf, s, ox, oy)
        for x, y, *_ in self.bullets:
            for gx, gy in sh.ghosts(x, y, 6):
                draw.glow(surf, (gx + ox, gy + oy), 10, theme.CYAN, 0.6)
                pygame.draw.circle(surf, theme.WHITE, (gx + ox, gy + oy), 2.5)
        for x, y, *_ in self.ebullets:
            for gx, gy in sh.ghosts(x, y, 6):
                draw.glow(surf, (gx + ox, gy + oy), 10, ENEMY, 0.6)
                pygame.draw.circle(surf, (255, 220, 230), (gx + ox, gy + oy), 2.5)
        if self.alive and self.jump_t <= 0:
            self._draw_ship(surf, ox, oy)
        for x, y, _vx, _vy, ang, _spin, half, life, mx, col in self.shards:
            k = clamp(life / mx)
            c = theme.mix(sh.BG, col, 0.25 + 0.75 * k)
            dx, dy = math.cos(ang) * half, math.sin(ang) * half
            sh.neon_line(surf, c, (x - dx + ox, y - dy + oy), (x + dx + ox, y + dy + oy), 2, halo=k > 0.35)
        self.draw_fx(surf, (ox, oy))
        self._draw_hud(surf)

    def _draw_rock(self, surf, r: Rock, ox, oy):
        col = sh.ROCK_COLORS[r.size]
        if r.flash > 0:
            col = theme.WHITE
        for gx, gy in sh.ghosts(r.x, r.y, r.r):
            pts = sh.xform(r.pts, gx + ox, gy + oy, r.ang, r.r)
            sh.neon_poly(surf, col, pts, 2 if r.size else 3)

    def _draw_saucer(self, surf, s: Saucer, ox, oy):
        col = ENEMY if not s.big else (255, 150, 90)
        k = 1.0 if s.big else 0.62
        for gx, gy in sh.ghosts(s.x, s.y, 30):
            if gx != s.x:
                continue                           # saucers come and go at the sides: they don't come round there
            x, y = gx + ox, gy + oy
            draw.glow(surf, (x, y), int(40 * k) + 8, col, 0.25)
            body = [(x + px * k, y + py * k) for px, py in sh.SAUCER_BODY]
            top = [(x + px * k, y + py * k) for px, py in sh.SAUCER_TOP]
            sh.neon_poly(surf, col, body, 2)
            sh.neon_poly(surf, col, top, 2, closed=False)
            pygame.draw.line(surf, col, (x - 24 * k, y + 3 * k), (x + 24 * k, y + 3 * k), 2)
            # running lights blink in sequence: a motion cue that is not colour-only
            lit = int(s.t * 8) % 3
            for i, lx in enumerate((-12, 0, 12)):
                c = theme.WHITE if i == lit else theme.mix(sh.BG, col, 0.5)
                pygame.draw.circle(surf, c, (x + lx * k, y + 7 * k), max(1.5, 2 * k))

    def _draw_ship(self, surf, ox, oy):
        blink = self.invuln > 0 and int(self.time * 12) % 2 == 0
        for gx, gy in sh.ghosts(self.sx, self.sy, 22):
            x, y = gx + ox, gy + oy
            pts = sh.xform(sh.SHIP_PTS, x, y, self.sang)
            draw.glow(surf, (x, y), 24, theme.CYAN, 0.15)
            sh.neon_poly(surf, SHIP_COLOR if not blink else theme.CYAN, pts, 2)
            if self.thrusting:
                fl = 9 + 6 * random.random()
                flame = sh.xform([(-8, 0), (-8 - fl, 0)], x, y, self.sang)
                sh.neon_line(surf, FLAME, flame[0], flame[1], 3)
                side = sh.xform([(-8, 4), (-8 - fl * 0.6, 0)], x, y, self.sang)
                pygame.draw.line(surf, (255, 220, 140), side[0], side[1], 1)
            if self.invuln > 0:
                a = clamp(self.invuln / 1.0)
                pygame.draw.circle(surf, theme.mix(sh.BG, theme.CYAN, 0.35 + 0.4 * a), (x, y), 24 + 2 * math.sin(self.time * 9), 2)

    def _draw_hud(self, surf):
        right = WIDTH - 32
        # lives (or the Zen label) top left
        if not self.zen:
            n = max(1, self.lives)
            tile = hud.tile(surf, (32, 28, 24 + n * 34, 48))
            for i in range(max(0, self.lives)):
                pts = sh.xform(sh.SHIP_PTS, tile.x + 28 + i * 34, tile.centery, -math.pi / 2, 0.62)
                sh.neon_poly(surf, SHIP_COLOR, pts, 2, halo=False)
        else:
            tile = hud.tile(surf, (32, 28, 232, 56))
            draw_vtext(surf, "Zen", (tile.x + 16, tile.y + 18), 14, theme.TEXT, anchor="midleft", weight=1.2)
            draw_text(surf, "No saucers, unlimited ships", (tile.x + 16, tile.y + 38), 13, theme.TEXT_DIM,
                      anchor="midleft")
        # score and best, top centre
        hud.stat(surf, (WIDTH // 2 - 90, 28, 180, 72), "Score", self.info.fmt(self.score, self.mode), size=30)
        if self.best is not None:
            bt = hud.tile(surf, (WIDTH // 2 - 75, 106, 150, 30))
            self.draw_best(surf, bt.center, anchor="center")
        # wave (and Zen timer and multiplier) top right
        hud.stat(surf, (right - 130, 28, 130, 70), "Wave", self.wave, size=26)
        if self.zen:
            left = max(0, int(self.zen_left))
            hud.stat(surf, (right - 130, 106, 130, 70), "Time", f"{left // 60}:{left % 60:02d}", size=26)
            hud.stat(surf, (right - 130, 184, 130, 70), "Multiplier", f"x{self.mult:.1f}",
                     theme.AMBER if self.mult > 1 else theme.TEXT, size=26)
        # hyperspace meter
        ready = self.jump_cd <= 0
        jt = hud.tile(surf, (32, HEIGHT - 76, 130, 48))
        draw_vtext(surf, "JUMP", (jt.x + 16, jt.y + 16), 10, theme.TEXT_DIM if ready else theme.TEXT_FAINT,
                   anchor="midleft", weight=1.05)
        hud.bar(surf, (jt.x + 16, jt.y + 30, 98, 6), 1.0 - clamp(self.jump_cd / JUMP_COOLDOWN),
                theme.CYAN if ready else theme.TEXT_FAINT)
        pointer = self._buttons_visible()
        if pointer:
            self._draw_buttons(surf)
        # banner and prompts
        if self.banner_t > 0 and self.started:
            a = clamp(self.banner_t / 0.5)
            what = CHARACTERS[character(self.wave)]
            hud.banner(surf, f"Wave {self.wave}" + (f": {what}" if what else ""), (WIDTH / 2, HEIGHT / 2 - 90), 28, alpha=int(255 * a))
        if not self.started:
            self.draw_prompt(surf, "Tap to start" if self.input.last_device == "touch"
                             else ("Click to start" if pointer else "Press any key to start"), y=HEIGHT - 150)
            # one quiet hint row while waiting; How to play has the full list
            if pointer:
                draw_text(surf, "Move the pointer to aim, hold to thrust and fire", (WIDTH / 2, HEIGHT - 108), 13,
                          theme.TEXT_FAINT, anchor="center")
            else:
                hints = [("Left Right", "Turn"), ("Up", "Thrust"), ("Space", "Fire"), ("K", "Jump")]
                hud.keycaps(surf, hints, (WIDTH // 2 - hud.keycaps_width(hints) // 2, HEIGHT - 108))

    def _draw_buttons(self, surf):
        mp = self.input.mouse_pos
        held = set()
        for pos in self.input.touches.values():
            held.add(BTN_FIRE.collidepoint(pos) and "fire" or BTN_JUMP.collidepoint(pos) and "jump" or "")
        for rect, icon, label, key in ((BTN_FIRE, "bolt", "Fire", "fire"), (BTN_JUMP, "sparkle", "Jump", "jump")):
            c = rect.center
            rad = rect.w // 2 - 6
            down = key in held or (self.input.mouse_down(1) and rect.collidepoint(mp))
            hover = rect.collidepoint(mp)
            draw.circle(surf, (*theme.SURFACE, 215 if not down else 245), c, rad)
            col = theme.CYAN if key == "jump" else theme.PINK
            if hover or down:
                draw.circle(surf, col, c, rad, 3 if down else 2)
            icons.draw_icon(surf, icon, c, int(rad * 0.9), col, 2.4)
            draw_text(surf, label, (c[0], c[1] + rad + 14), 13, theme.TEXT_DIM, anchor="center")
            if key == "jump" and self.jump_cd > 0:
                draw.arc(surf, theme.TEXT_FAINT, c, rad + 5, -math.pi / 2,
                         -math.pi / 2 + math.tau * (1 - clamp(self.jump_cd / JUMP_COOLDOWN)), 3)


def wrap_d(a, b, size):
    return sh.wrapped_delta(a, b, size)


def pace(wave) -> float:
    """How fast the rocks of a wave are."""
    return min(2.0, 0.8 + 0.07 * wave)


def _beside(x, y, sx, sy, r) -> bool:
    """Whether something is within ``r`` of a saucer, which comes round the edge at the top and bottom, but not at the sides."""
    return (x - sx) ** 2 + wrap_d(y, sy, HEIGHT) ** 2 <= r * r


def _near(x1, y1, x2, y2, r):
    dx = abs(x1 - x2)
    dy = abs(y1 - y2)
    if dx > WIDTH / 2:
        dx = WIDTH - dx
    if dy > HEIGHT / 2:
        dy = HEIGHT - dy
    return dx * dx + dy * dy <= r * r


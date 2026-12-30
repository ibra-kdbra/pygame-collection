"""Paddle Duel gameplay: two paddles, a ball that gets faster and curves, and three opponents or a friend.

The rules live here and are the same in both windows. The classic window draws itself below; the engine window's scene
(``view3d``) reads the same state and is told of moments through ``_tell``.

Serves and the opponent's mistakes come from dice of their own (``dice``), never from the common chance that effects and sounds
use: a match does not depend on what is drawn.
"""

from __future__ import annotations

import math
import random
from collections import deque
from typing import NamedTuple

import pygame

from ...config import HEIGHT, WIDTH
from ...core.input import PAD_DOWN, PAD_UP
from ...core.tween import approach, clamp, damp, out_back
from ...gfx import draw, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_vtext
from ...ui import hud
from ..base import GameScene
from . import WIN, as_score, result, sound
from .cpu import HASTE, Cpu

FIELD = pygame.Rect(80, 120, 1120, 540)
PADDLE_W = 16
PADDLE_H = 112
PADDLE_INSET = 44            # distance of paddle centre from the field edge
BALL_R = 10
BALL_START = 470.0
BALL_EASY = 400.0            # and in Easy, where a rally ought to get going
BALL_MAX = 1180.0            # a rally's normal top speed, reached after about 14 hits
BALL_HARD_MAX = 1500.0       # long rallies keep speeding up, slowly, so they cannot go on for ever
SPEEDUP = 1.07               # per paddle hit
SPEEDUP_LATE = 1.025         # per hit once past BALL_MAX
DRIVE = 0.5                  # how much faster a ball flies off the very end of a paddle: a steep one has further to go, and would be late
MAX_ANGLE = math.radians(58)
PLAYER_SPEED = 780.0
POINTER_SPEED = 1500.0
PADDLE_ACCEL = 6500.0
WIN_SCORE = WIN
SERVE_TIME = 2.4             # the very first serve of a match
SERVE_QUICK = 1.2            # later serves: the match is on, no need to wait
GOAL_PAUSE = 0.8
CURVE = 3.4e-4               # path curvature per px for a full-speed paddle swipe (about 170 px over the court)
SPIN_DECAY = 0.25            # per second
PRESSURE_FROM = 6            # hits into a rally before the paddles start to shrink
PRESSURE_SPAN = 12           # hits over which they shrink to their smallest
PADDLE_MIN = 0.45            # smallest paddle, as a fraction of PADDLE_H
LEVELS = {"Vs CPU Easy": 0, "Vs CPU": 1, "Vs CPU Hard": 2}
COLORS = (theme.CYAN, theme.PINK)
TIP = 0.86                   # how far from its middle (0-1) a paddle has met the ball with its very end
END_FROM = 0.70              # and from where on it is sent off at an angle worth talking about
SWIPE = 0.45                 # how much spin can be heard
LONG = 12                    # hits that make a rally one to talk about: even the cat does
WORTH = 6                    # hits a rally needs at least to be announced as the longest yet
NEAR = 30.0                  # pixels a paddle may have missed the ball by for everybody to hear how close that was
SLOW = 0.20                  # how fast time goes by while the ball that decides the match rolls its last few centimetres,
CATCH_UP = 0.7               # and the seconds it takes to go by as usual again
THUD = 0.70                  # from how close to its usual top speed on (0-1) a hit is felt in the table
LOOK_FOR = 11.0              # seconds the engine window shows how a match went before it goes on to the results,
SKIP_AFTER = 2.8             # unless something is pressed after this much of it; R starts again without them
RIVALS = {"Vs CPU Easy": "the Bellboy", "Vs CPU": "the Croupier", "Vs CPU Hard": "the Maestro"}      # who sits across in the engine window
TONIGHT = [0, 0]             # matches two people have won against each other since the game was opened
RUMBLE = {                   # what each moment does to a gamepad: (low, high, ms), and how much it matters: a small thing never cuts a big one short
    "ratchet": (0.0, 0.16, 40, 1), "launch": (0.10, 0.22, 80, 1), "hit": (0.34, 0.30, 70, 2), "tip": (0.12, 0.48, 70, 2), "last": (0.22, 0.10, 420, 3),
    "best": (0.20, 0.55, 200, 3), "slow": (0.30, 0.0, 420, 4), "point": (0.18, 0.45, 220, 4), "against": (0.55, 0.18, 260, 4), "won": (0.60, 0.70, 520, 6), "lost": (0.90, 0.30, 620, 6)}


class Point(NamedTuple):
    """One point of a match, as the end of it tells them."""

    side: int                # whose it was
    hits: int                # how long its rally was,
    how: str                 # and what won it: "serve" (nobody touched the ball), "curve", "end" (off the end of a paddle) or "" (plain)
    speed: float
    off: float               # how far from the ball whoever lost it was, past the end of their paddle


class Ball:
    __slots__ = ("x", "y", "vx", "vy", "spin", "angle", "drive")

    def __init__(self):
        self.x = float(FIELD.centerx)
        self.y = float(FIELD.centery)
        self.vx = self.vy = 0.0
        self.spin = 0.0
        self.angle = 0.0
        self.drive = 1.0        # how much faster it flies than its rally is, because it was sent off at an angle

    @property
    def speed(self):
        return math.hypot(self.vx, self.vy)


class PaddleDuel(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.two_players = mode == "2 Players"
        self.view = None              # the engine window's 3D scene (view3d)
        self.dice = random.Random(random.random())
        self.cpu = None if self.two_players else Cpu(LEVELS.get(mode, 1), self.dice)
        self.ph = float(PADDLE_H)     # current paddle height: shrinks in long rallies
        self.serve_len = SERVE_TIME
        self.points_played = 0
        self.names = ("P1", "P2") if self.two_players else ("You", "CPU")
        self.ball = Ball()
        self.scores = [0, 0]
        self.paddle_y = [float(FIELD.centery)] * 2
        self.paddle_vy = [0.0, 0.0]
        self.target_y: list[float | None] = [None, None]
        self.hit_flash = [0.0, 0.0]
        self.pad_squash = [0.0, 0.0]
        self.fingers: dict[int, tuple[float, float]] = {}      # where they are on the court
        self.finger_side: dict[int, int] = {}                  # and whose paddle each one holds, for as long as it is down
        self.mouse_side: int | None = None
        self.state = "idle"           # idle | serve | play | goal | done
        self.serve_t = SERVE_TIME
        self.serve_dir = self.dice.choice((-1, 1))
        self.goal_t = 0.0
        self.rally = 0
        self.best_rally = 0
        self.top_speed = 0.0
        self.trail: deque = deque(maxlen=22)
        self.trail_acc = 0.0
        self.last_count = 99
        self.passed = False           # the ball is behind a paddle, and nobody can reach it any more
        self.pace = 1.0               # how fast time goes by: as usual, but for the ball that decides the match
        self.score_pop = [0.0, 0.0]
        self.rally_pop = 0.0
        self.banner: list | None = None
        self.winner: int | None = None
        # ---- how the match goes, for whoever asks at the end
        self.points: list[Point] = []
        self.struck: tuple | None = None      # the last hit: (whose, how far from the middle of the paddle, spin)
        self.curved = self.ended = self.returns = 0      # how many balls you have made curve, or sent off with an end of your paddle, and how many you hit
        self.over_t = 0.0             # seconds since the last point
        self.pause_req = False        # somebody has touched the pause button,
        self.resting: set = set()     # with this finger, which moves no paddle until it is lifted
        # ---- and what there is to beat
        best = self.best
        self.before = int(best) if isinstance(best, int | float) and not self.two_players else None          # the best result here so far (``as_score``),
        self.longest = self._kept("rallies", mode)            # the longest rally,
        self.stand = self._book()     # and how the matches went
        self.outdone = self.beaten = False      # whether this match has beaten the rally, and the result
        told = self.data.get("told")
        self.told_before = [t for t in told if isinstance(t, str)][-2:] if isinstance(told, list) else []    # what was said after the last two,
        self.told = ""                                                                                       # and after this one
        self.backdrop = Backdrop(colors=(theme.CYAN, theme.VIOLET, theme.PINK), grid=False, blob_strength=0.16)
        self._field = None
        self._make_sounds()
        host = getattr(app, "engine", None)
        if host is None:
            self._field = self._make_field()
        else:
            from .view3d import DuelView

            self.native = True
            self.view = DuelView(host, self)
            self.particles.limit = 0      # what flies about is in the 3D scene instead

    # ------------------------------------------------------------------ what is remembered from match to match
    def _kept(self, what: str, key: str) -> int:
        """A count from the save file, which may hold anything."""
        got = self.data.get(what)
        n = got.get(key, 0) if isinstance(got, dict) else 0
        return n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else 0

    def _keep(self, what: str, key: str, n: int) -> None:
        got = self.data.get(what)
        self.data[what] = {**(got if isinstance(got, dict) else {}), key: n}
        self.save()

    def _book(self) -> dict:
        """How your matches against this opponent went: won, lost, and won in a row until now."""
        return {k: self._kept(k, self.mode) for k in ("won", "lost", "row")}

    def _write_down(self, won: bool) -> None:
        """One match more, against the same opponent or the same person."""
        if self.two_players:
            TONIGHT[self.winner] += 1
            return
        k = "won" if won else "lost"
        self._keep(k, self.mode, self.stand[k] + 1)
        self._keep("row", self.mode, self.stand["row"] + 1 if won else 0)
        self.stand = self._book()

    # ------------------------------------------------------------------ the engine window
    @property
    def toast_low(self) -> float:
        """How far over the lower edge of the engine window trophy notices begin: clear of whatever is being told there."""
        return 40.0 if self.view is None or not hasattr(self.view, "hud") else self.view.hud.notices()

    def draw_gpu(self, gfx) -> None:
        """The engine window: the table in its room, and the HUD (``view3d``)."""
        self.view.draw(gfx)

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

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
        a.warm(*sound.SOON)
        self.room = sound.room(self.mode)
        self._loops = sound.loops()
        first = sound.air(self.room)
        a.prepare_loops({k: self._loops[k] for k in (first, "pd_roll", "pd_race", "pd_rod", "pd_works")})
        self._ear = random.Random(random.random())      # what is heard has a chance of its own
        self._level = {first: 0.0, "pd_roll": 0.0, "pd_race": 0.0, "pd_rod": 0.0, "pd_works": 0.0}       # how loud what goes on and on is just now,
        self._side = dict.fromkeys(self._level, 0.0)    # and where
        self._far_t = self._ear.uniform(6.0, 10.0)
        self._last_far = ""
        self._soon: list = []                           # sounds on their way: [seconds, name, volume, pitch, pan]
        self._felt = [[0, 0.0], [0, 0.0]]               # for either player's gamepad: how much the rumble matters that is still going, and its seconds left
        self._heat = 0.2                                # how much of the band plays

    @property
    def two_pads(self) -> bool:
        """Two players with a gamepad each. A single one is the first player's, unless the other one has come off during the match."""
        return self.two_players and self.input.seated(1) is not None

    def feel(self, kind: str, k: float = 1.0, side: int | None = None) -> None:
        """Shake the gamepad of ``side``, or everybody's, for a moment, ``k`` as hard as it can be, unless something that matters more
        is still doing so."""
        low, high, ms, weight = RUMBLE[kind]
        both = self.two_pads
        for s in (0, 1) if side is None else (side,):
            felt = self._felt[s]
            if (s == 1 and not both) or (felt[1] > 0.0 and weight < felt[0]):
                continue
            felt[:] = weight, ms / 1000.0
            self.input.rumble(low * k, high * k, ms, *((s,) if both else ()))

    def hear(self, name: str, volume: float, pitch: float = 1.0, pan: float = 0.0, after: float = 0.0, cooldown: float = 0.0) -> None:
        """Play a sound, now or ``after`` some seconds."""
        if after > 0.0:
            self._soon.append([after, name, volume, pitch, pan])
        else:
            self.audio.play(name, volume, pitch=pitch, pan=pan, cooldown=cooldown)

    @staticmethod
    def _pan(x: float) -> float:
        """From where something at ``x`` on the court is heard (-1: left, 1: right)."""
        return clamp((x - FIELD.centerx) / (FIELD.w / 2), -1.0, 1.0) * 0.7

    def _vary(self) -> float:
        """No two of them sound quite alike. (Only three pitches: each is worked out once and kept.)"""
        return self._ear.choice((0.96, 1.0, 1.04))

    def _hums(self) -> dict:
        """How loud what goes on and on ought to be, and from where: the room, the ball as it rolls, a rod in its collar, and the
        works of whoever sits across."""
        b = self.ball
        out = {sound.air(self.room): (sound.BED_LEVEL[self.room] * (1.0 - 0.45 * self.pressure() * (self.state == "play")), 0.0)}      # (in a long rally the room holds its breath)
        fast = clamp((b.speed - 420.0) / 620.0) * math.pi / 2
        loud = (0.07 + 0.12 * min(1.0, b.speed / BALL_MAX)) if self.state == "play" else 0.0
        out["pd_roll"] = loud * math.cos(fast), self._pan(b.x)
        out["pd_race"] = loud * math.sin(fast), self._pan(b.x)
        pushed = [min(1.0, abs(v) / 900.0) for v in self.paddle_vy]
        side = 1 if self.two_players and pushed[1] > pushed[0] else 0
        out["pd_rod"] = 0.13 * pushed[side], self._pan(self.paddle_x(side))
        busy = 0.0 if self.cpu is None or self.state == "done" else 0.012 + 0.11 * min(1.0, abs(self.paddle_vy[1]) / self.cpu.max_speed)
        out["pd_works"] = busy, 0.75
        return out

    def _sounds(self, dt: float) -> None:
        """What goes on and on, something far off now and then, and whatever was on its way."""
        a = self.audio
        for name, (want, pan) in self._hums().items():
            if name == sound.air(self.room):
                level = self._level[name] = approach(self._level[name], want, dt * 0.14)
            else:
                level = self._level[name] = self._level[name] + (want - self._level[name]) * min(1.0, dt * (22.0 if want > self._level[name] else 11.0))
                if want <= 0.0:                         # (it dies away where it was)
                    pan = self._side[name]
            self._side[name] = pan
            if level > 0.004:
                a.loop(name, self._loops[name], level, pan)
        playing = self.state == "play"
        heat = 0.35 + 0.65 * min(1.0, self.rally / 14.0) if playing else 0.2 if self.state == "idle" else 0.35
        self._heat += (heat - self._heat) * min(1.0, dt * 1.5)
        a.intensity = self._heat                        # the longer the rally, the more of the band plays
        self._far_t -= dt
        if playing and self.rally >= PRESSURE_FROM:
            self._far_t = max(self._far_t, 2.5)         # (nobody interrupts a long rally)
        if self._far_t <= 0.0 and self.state != "done":
            what, least, most = sound.FAR[self.room]
            self._far_t = self._ear.uniform(least, most)
            name, volume = self._ear.choice([w for w in what if w[0] != self._last_far])          # (never the same one twice in a row)
            self._last_far = name
            pan = sound.CAT[self.room] if name == "pd_purr" else sound.WHERE.get(name)
            if pan is None:
                pan = self._ear.choice((-1.0, 1.0)) * self._ear.uniform(0.3, 0.8)
            self._tell("heard", what=name, pan=pan)
            self.hear(name, volume, 1.0 if name in sound.TUNED else self._ear.choice((0.97, 1.0, 1.03)), pan, after=sound.LEAD.get(name, 0.0))
        for felt in self._felt:
            felt[1] -= dt
        for it in self._soon:
            it[0] -= dt
        for _t, name, volume, pitch, pan in [it for it in self._soon if it[0] <= 0.0]:
            a.play(name, volume, pitch=pitch, pan=pan)
        self._soon = [it for it in self._soon if it[0] > 0.0]

    # ------------------------------------------------------------------ prerender
    def _make_field(self) -> pygame.Surface:
        pad = 16
        f = FIELD
        s = pygame.Surface((f.w + pad * 2, f.h + pad * 2), pygame.SRCALPHA)
        inner = pygame.Rect(pad, pad, f.w, f.h)
        draw.round_rect(s, inner, (9, 12, 28, 238), 16, 2, (*theme.BORDER, 230))
        for side in (0, 1):
            strip = draw.hgradient((140, f.h - 8), (*COLORS[side], 34), (*COLORS[side], 0)) if side == 0 else \
                draw.hgradient((140, f.h - 8), (*COLORS[side], 0), (*COLORS[side], 34))
            s.blit(strip, (inner.x + 4 if side == 0 else inner.right - 144, inner.y + 4))
        dots = pygame.Surface(inner.size, pygame.SRCALPHA)
        for y in range(20, f.h, 40):
            for x in range(20, f.w, 40):
                pygame.draw.circle(dots, (140, 150, 230, 18), (x, y), 1.4)
        s.blit(dots, inner.topleft)
        cx = inner.centerx
        for y in range(inner.y + 10, inner.bottom - 14, 28):
            pygame.draw.rect(s, (120, 132, 200, 70), (cx - 2, y, 4, 14), border_radius=2)
        pygame.draw.circle(s, (120, 132, 200, 40), (cx, inner.centery), 74, 3)
        return s

    # ------------------------------------------------------------------ geometry
    def paddle_x(self, side: int) -> float:
        return FIELD.x + PADDLE_INSET if side == 0 else FIELD.right - PADDLE_INSET

    def _limits(self):
        half = self.ph / 2
        return FIELD.y + half + 4, FIELD.bottom - half - 4

    # ------------------------------------------------------------------ input
    def handle(self, event):
        t = event.type
        if t in (getattr(pygame, "FINGERDOWN", -1), getattr(pygame, "FINGERMOTION", -1)):
            if self.view is None:
                at = self.input.finger_pos(event)
            else:                         # (the engine window has no bars at its sides, and its court is seen at an angle)
                w, h = self.view.ui_size
                at = event.x * w, event.y * h
                if t == pygame.FINGERDOWN:
                    self.resting.discard(event.finger_id)
                    if self.view.hud.pause_under(at):
                        self.pause_req = True
                        self.resting.add(event.finger_id)
                if event.finger_id in self.resting:
                    return
                at = self.view.aim(at)
            self.fingers[event.finger_id] = at
            if t == pygame.FINGERDOWN or event.finger_id not in self.finger_side:
                self.finger_side[event.finger_id] = self._side_of(at)
        elif t == getattr(pygame, "FINGERUP", -1):
            self.fingers.pop(event.finger_id, None)
            self.finger_side.pop(event.finger_id, None)
            self.resting.discard(event.finger_id)

    def _side_of(self, at) -> int:
        """Whose half of the court that is. With one player, it is always yours."""
        return 1 if self.two_players and at[0] >= FIELD.centerx else 0

    def _pointer_targets(self):
        """Set paddle targets from mouse/touch. Returns True if anything is held down: a mouse that merely passes moves your
        paddle, but doesn't begin a match. Whoever has hold of a paddle keeps it, even with a finger over the middle line."""
        inp = self.input
        self.fingers = {f: at for f, at in self.fingers.items() if f in inp.touches}      # (one may have been lifted during a pause)
        for f, at in self.fingers.items():
            self.target_y[self.finger_side[f]] = at[1]
        if self.fingers:                  # the mouse only follows the first of them
            return True
        down = inp.mouse_down(1) or inp.clicked(1)
        hover = (not self.two_players) and inp.last_device == "mouse" and inp.mouse_moved
        if down or hover:
            at = inp.mouse_pos if self.view is None else self.view.aim(inp.mouse_pos)
            if self.mouse_side is None or inp.clicked(1):
                self.mouse_side = self._side_of(at)
            self.target_y[self.mouse_side] = at[1]
        if not down:
            self.mouse_side = None
        return down

    @staticmethod
    def _pad_way(axes, held) -> float:
        """Up (-1) or down (1) on a gamepad: its stick, or else the cross."""
        return axes[1] if abs(axes[1]) > 0.3 else float(PAD_DOWN in held) - float(PAD_UP in held)

    def _keyboard_axes(self):
        inp = self.input
        k = inp.key_held
        up_w = k(pygame.K_w)
        dn_s = k(pygame.K_s)
        up_a = k(pygame.K_UP)
        dn_a = k(pygame.K_DOWN)
        if self.two_pads:
            pad, other = (0.0 if p is None else self._pad_way(p.axes, p.held) for p in (inp.seated(0), inp.seated(1)))
        else:
            pad, other = self._pad_way(inp.axes, inp.held_pad), 0.0
        if self.two_players:
            a0 = (1.0 if dn_s else 0.0) - (1.0 if up_w else 0.0)
            a1 = (1.0 if dn_a else 0.0) - (1.0 if up_a else 0.0)
            return clamp(a0 + pad, -1.0, 1.0), clamp(a1 + other, -1.0, 1.0)
        a0 = (1.0 if (dn_s or dn_a) else 0.0) - (1.0 if (up_w or up_a) else 0.0)
        return clamp(a0 + pad, -1.0, 1.0), 0.0       # (keys and a stick together are no faster than either)

    # ------------------------------------------------------------------ rules
    def _launch(self):
        b = self.ball
        ang = self.dice.uniform(-0.38, 0.38)
        speed = BALL_EASY if self.cpu and self.cpu.level == 0 else BALL_START
        b.vx = math.cos(ang) * speed * self.serve_dir
        b.vy = math.sin(ang) * speed
        b.drive = 1.0
        b.spin = 0.0
        self.passed = False
        self.rally = 0
        self.struck = None
        self.trail.clear()
        self.state = "play"
        self._tell("launch", side=0 if self.serve_dir < 0 else 1)
        self.hear("pd_launch", 0.65)
        self.feel("launch")
        if self.cpu and self.serve_dir == 1:
            self.cpu.reroll(self.paddle_y[0], FIELD.centery)

    def pressure(self) -> float:
        """0..1: how far this rally has gone past the point where the paddles start to shrink."""
        return clamp((self.rally - PRESSURE_FROM) / PRESSURE_SPAN, 0.0, 1.0)

    def _reset_ball(self):
        b = self.ball
        b.x, b.y = float(FIELD.centerx), float(FIELD.centery)
        b.vx = b.vy = 0.0
        self.trail.clear()

    def _paddle_hit(self, side: int):
        b = self.ball
        py = self.paddle_y[side]
        r = clamp((b.y - py) / (self.ph / 2 + BALL_R), -1.0, 1.0)
        angle = r * MAX_ANGLE
        was = max(b.speed / b.drive, BALL_EASY)
        pace = was * SPEEDUP
        if pace > BALL_MAX:
            pace = min(BALL_HARD_MAX, max(was, BALL_MAX) * SPEEDUP_LATE)
        speed = min(BALL_HARD_MAX, pace * (1.0 + DRIVE * r * r))
        b.drive = speed / pace
        direction = 1 if side == 0 else -1
        b.vx = math.cos(angle) * speed * direction
        b.vy = math.sin(angle) * speed
        # a paddle swiped up or down puts real spin on the ball: it curves that way in flight
        b.spin = clamp(self.paddle_vy[side] / PLAYER_SPEED, -1.0, 1.0)
        b.x = self.paddle_x(side) + direction * (PADDLE_W / 2 + BALL_R + 0.5)
        self.rally += 1
        self.struck = side, r, b.spin
        if side == 0 or self.two_players:
            self.returns += 1
            self.curved += abs(b.spin) > SWIPE
            self.ended += abs(r) > END_FROM
        self.best_rally = max(self.best_rally, self.rally)
        self.top_speed = max(self.top_speed, speed)
        self.rally_pop = 1.0
        if self.cpu and self.rally >= 20:
            self.unlock("long_rally")
        self.hit_flash[side] = 1.0
        self.pad_squash[side] = 1.0
        k = min(1.0, speed / BALL_MAX)
        col = COLORS[side]
        px = self.paddle_x(side) + direction * PADDLE_W / 2
        if not self._tell("hit", x=px, y=b.y, side=side, hard=k, off=r, spin=b.spin):
            self.particles.sparks(px, b.y, col, 10, 0 if side == 0 else 180, 55, 0.6 + k)
            self.particles.emit(px, b.y, 1, col, kind="ring", size=(16, 16), end_size=2.6, life=(0.25, 0.25), speed=(0, 0))
        self.shake.add(0.08 * k)
        self._heard_hit(side, k, r)
        if self.cpu and side == 0:
            self.cpu.reroll(self.paddle_y[0], FIELD.centery, self.rally)
        if self.longest and self.rally > self.longest and self.rally >= WORTH and not self.outdone:
            self.outdone = True           # nobody has played a longer one at this table: said once
            self.hear("pd_best", 0.7, after=0.12)
            self.feel("best")
            if not self._tell("best"):
                self.floaters.add(FIELD.centerx, FIELD.y + 40, "Longest rally yet", theme.AMBER, 20, 1.5, 20)

    def _heard_hit(self, side: int, hard: float, off: float) -> None:
        """Glass on leather. The ball rings one step higher with every hit of a rally, and once that has gone on for too long, both
        paddles get shorter by a notch."""
        at, spin = self._pan(self.paddle_x(side)), abs(self.ball.spin)
        self.hear("pd_paddle", 0.55 + 0.45 * hard, round(0.9 + 0.2 * hard, 1) * self._vary(), at)
        self.hear("pd_ring", 0.30 + 0.35 * hard, sound.climb(self.rally), at)
        if hard > THUD:
            self.hear("pd_thud", 0.35 + 0.5 * (hard - THUD) / (1.0 - THUD), self._vary(), at * 0.5)
        if abs(off) > TIP:
            self.hear("pd_tip", 0.7, self._vary(), at)
        if spin > SWIPE:
            self.hear("pd_swipe", 0.6 * spin, self._vary(), at)
        if PRESSURE_FROM < self.rally <= PRESSURE_FROM + PRESSURE_SPAN:
            self.hear("pd_ratchet", 0.6, 1.0 + 0.04 * (self.rally - PRESSURE_FROM), 0.0, after=0.10)
        self.feel("tip" if abs(off) > TIP else "hit", 0.45 + 0.55 * hard, side)
        if self.pressure() > 0.0 and self.rally <= PRESSURE_FROM + PRESSURE_SPAN:
            self.feel("ratchet", side=1 - side)         # (whoever has hit the ball feels that already)

    def _behind_it(self, side: int) -> None:
        """The ball has got past the middle of a paddle: from here on it is lost, whatever anybody does. If that decides the match,
        time goes by slowly until it is over the edge."""
        self.passed = True
        b = self.ball
        off = abs(b.y - self.paddle_y[side]) - self.ph / 2 - BALL_R * 0.8
        if off < NEAR:                                  # (by a hair)
            self._tell("near", x=self.paddle_x(side), y=b.y, side=side)
            self.hear("pd_near", 0.65, self._vary(), self._pan(b.x))
        if self.scores[1 - side] == WIN_SCORE - 1:
            self._tell("decided", side=1 - side)
            if not self.reduced_motion:
                self.pace = SLOW
                self.hear("pd_slow", 0.8, pan=self._pan(b.x) * 0.5)
                self.feel("slow")

    def _goal(self, scorer: int):
        self.scores[scorer] += 1
        self.score_pop[scorer] = 1.0
        if self.cpu and scorer == 0:   # versus the CPU only: two players could be one person
            self.unlock("first_point")
        self.state = "goal"
        self.goal_t = 0.0
        self.points_played += 1
        b = self.ball
        self.points.append(self._told(scorer))
        if self.rally > max(self.longest, self._kept("rallies", self.mode)):
            self._keep("rallies", self.mode, self.rally)          # (at once: it stays the longest even if nobody plays this match to its end)
        x = FIELD.right if scorer == 0 else FIELD.x
        col = COLORS[scorer]
        if not self._tell("goal", x=b.x, y=b.y, vx=b.vx, vy=b.vy, scorer=scorer):
            self.particles.burst(x, clamp(b.y, FIELD.y, FIELD.bottom), col, 20, 1.1)
            self.particles.sparks(x, b.y, theme.WHITE, 10, 180 if scorer == 0 else 0, 70, 1.2)
            self.flash.trigger(col, 0.22)
        over = self.scores[scorer] >= WIN_SCORE
        self.shake.add(0.45 if over else 0.3)
        self.hitstop(0.10 if over else 0.06)
        self._heard_goal(scorer, b.speed)
        who = self.names[scorer]
        who = who.lower() if who == "You" else who
        self.banner = [f"Point to {who}", col, 0.0]
        self.serve_dir = 1 if scorer == 0 else -1    # the conceding side gets the next ball... to defend
        b.vx = b.vy = 0.0
        if self.scores[scorer] >= WIN_SCORE:
            self._finish(scorer)

    def _heard_goal(self, scorer: int, speed: float) -> None:
        """Over the edge it goes, and everybody has something to say about it."""
        over, there = self.scores[scorer] >= WIN_SCORE, sound.CAT[self.room]
        self.hear("pd_edge", 0.9, round(0.85 + 0.3 * min(1.0, speed / BALL_MAX), 1), 0.75 if scorer == 0 else -0.75)
        if self.ph < 0.93 * PADDLE_H:
            self.hear("pd_spring", 0.6, after=0.06)
        if self.cpu:                                    # he is pleased with himself, or something in him gives
            if scorer == 1:
                self.hear(sound.GLAD[self.room], 0.65, pan=0.75, after=0.75 if over else 0.45)
            elif not over:
                self.hear("pd_sigh", 0.6, self._vary(), 0.75, after=0.35)
        if self.rally >= LONG:
            self._tell("cat", after=0.75)
            self.hear("pd_meow", 0.6, self._vary(), there, after=0.75)
        elif over:
            self.hear("pd_mrr", 0.55, pan=there, after=1.0)
        if over:
            return
        yours = scorer == 0 or self.two_players
        self.hear("pd_point" if yours else "pd_against", 0.85, pan=self._pan(self.paddle_x(scorer)) * 0.5, after=0.10)
        self.feel("point", side=scorer)
        self.feel("against", side=1 - scorer)
        if self.scores[scorer] == WIN_SCORE - 1:        # one more, and it is over
            self._tell("last", side=scorer)
            self.hear("pd_last", 0.6, after=0.55)

    def _told(self, scorer: int) -> Point:
        """The point that has just been made, for the end of the match."""
        b = self.ball
        off = max(0.0, abs(b.y - self.paddle_y[1 - scorer]) - self.ph / 2 - BALL_R * 0.8)
        if self.struck is None:
            return Point(scorer, 0, "serve", b.speed, off)
        _side, r, spin = self.struck
        return Point(scorer, self.rally, "curve" if abs(spin) > SWIPE else "end" if abs(r) > END_FROM else "", b.speed, off)

    # ------------------------------------------------------------------ the end of a match
    def _finish(self, winner: int):
        self.winner = winner
        self.state = "done"
        self._tell("won", winner=winner)
        self.feel("won", side=winner)
        self.feel("lost", side=1 - winner)
        self.hear("pd_won" if winner == 0 or self.two_players else "pd_lost", 0.9, after=0.25)
        if self.cpu and winner == 0:
            self.hear("pd_rundown", 0.75, pan=0.75, after=0.30)
            self.unlock("beat_cpu")
            if self.cpu.level == 2:
                self.unlock("hard_win")
            if self.cpu.level >= 1 and self.scores[1] == 0:
                self.unlock("clean_sheet")
        self._write_down(winner == 0)
        self.beaten = self.before is not None and self.final > self.before
        title, tip = self.ending()
        if self.cpu and self.told:
            self.data["told"] = [*self.told_before[-1:], self.told]
            self.save()
        stats = [("Longest rally", self.best_rally), ("Top speed", int(self.top_speed / 10)), ("Time", self.clock),
                 ("Tonight", f"{TONIGHT[0]}–{TONIGHT[1]}") if self.two_players else ("Matches won", f"{self.stand['won']} of {self.stand['won'] + self.stand['lost']}")]
        self.game_over(score=self.final, won=winner == 0 or self.two_players, title=title, subtitle=tip, stats=stats, submit=not self.two_players,
                       delay=1.4 if self.view is None else LOOK_FOR)

    @property
    def final(self) -> int:
        """How it stands, as ``as_score`` has it: seen by you, or by whoever leads when two people play."""
        a, b = self.scores
        return as_score(max(a, b), min(a, b)) if self.two_players else as_score(a, b)

    @property
    def clock(self) -> str:
        return f"{int(self.play_time) // 60}:{int(self.play_time) % 60:02d}"

    @property
    def rival(self) -> str:
        """What the one across is called in a sentence. (In the classic window it is only a paddle.)"""
        return "the CPU" if self.view is None else RIVALS.get(self.mode, "the CPU")

    def _behind(self, side: int) -> tuple[int, int]:
        """The worst it ever stood for ``side`` in this match: (their points, the other one's)."""
        at, worst = [0, 0], (0, 0)
        for p in self.points:
            at[p.side] += 1
            if at[side] - at[1 - side] < worst[0] - worst[1]:
                worst = at[side], at[1 - side]
        return worst

    def ending(self) -> tuple[str, str]:
        """How the match went, in a few words, and what would help in the next one."""
        side = self.winner or 0
        low, high = self._behind(side)
        back = high - low >= 3 and f"Back from {low}–{high}"
        if self.two_players:
            return back or f"Player {side + 1} wins", self._tonight()
        n, before, theirs, who = self.final, self.before, self.scores[1], self.rival
        Who = who[0].upper() + who[1:]
        if side == 0:
            title = "Seven to nothing" if theirs == 0 else back or ("Your finest win yet" if self.beaten and before > WIN else "By a single point" if theirs == WIN_SCORE - 1 else "The match is yours")
            return title, self._next(before, theirs)
        down, up = self._behind(1)
        if self.beaten:
            return "Closer than ever", f"{result(before)} was your best until now. " + self._advice(Who)
        title = "One point short" if n == WIN_SCORE - 1 else "It slipped away" if up - down >= 3 else f"{Who} wins"
        return title, (f"You led {up}–{down}. " if up - down >= 3 else "") + self._advice(Who)

    def _tonight(self) -> str:
        a, b = TONIGHT
        if a + b == 1:
            return "The first match tonight. Who wants to play again?"
        return f"Tonight it stands {a} all." if a == b else f"Tonight it stands {max(a, b)}–{min(a, b)} for Player {1 if a > b else 2}."

    def _say(self, fits: list) -> str:
        """Of all the (name, words) that fit, best first, one that wasn't said after either of the last two matches. (Three of them always fit.)"""
        self.told, words = next((f for f in fits if f[0] not in self.told_before), fits[0])
        return words

    def _next(self, before: int | None, theirs: int) -> str:
        """What is left after a match you won."""
        level, fits = self.cpu.level, []
        better = ("There is somebody better in the Salon: try Vs CPU.", "There is somebody better upstairs: try Vs CPU Hard.", "Nobody in this house plays better than that.")[level]
        if theirs == 0:
            fits.append(("better", better))
        if self.stand["won"] == 1 and (before is None or before < WIN):
            fits.append(("first", f"Your first win against {self.rival}."))
        if self.stand["row"] >= 3:
            fits.append(("row", f"That makes {self.stand['row']} wins in a row."))
        if self.beaten and before > WIN:
            fits.append(("best", f"It was {result(before)} until now."))
        curves = sum(p.how == "curve" for p in self.points if p.side == 0)
        if curves >= 3:
            fits.append(("curves", f"{curves} of your points curved past the paddle."))
        ends = sum(p.how == "end" for p in self.points if p.side == 0)
        if ends >= 3:
            fits.append(("ends", f"{ends} of your points came off the end of the paddle."))
        if self.returns >= 12 and not self.curved:
            fits.append(("swipe", "Move your paddle as you hit, and the ball curves."))
        if 0 < theirs <= 2 and level < 2:
            fits.append(("better", better))
        won, all_told = self.stand["won"], self.stand["won"] + self.stand["lost"]           # (these three are always true)
        fits += [("fewer", f"{WIN}–{theirs}: the fewer points you leave, the better it counts." if theirs else "It doesn't get better than 7–0."),
                 ("stand", f"That makes {won} of {all_told} matches against {self.rival}."),
                 ("rally", f"Your longest rally here went to {max(self.longest, self.best_rally)} hits.")]
        return self._say(fits)

    def _advice(self, who: str) -> str:
        """After a match you lost: what would help."""
        lost, fits = [p for p in self.points if p.side == 1], []
        served = sum(p.how == "serve" for p in lost)
        if served >= 3:
            fits.append(("serve", f"{served} balls went past before you touched them: wait in the middle."))
        if self.returns >= 12 and not self.curved:
            fits.append(("swipe", f"Move your paddle as you hit: the ball curves, and {self.rival} doesn't expect that."))
        if self.returns >= 12 and self.ended * 8 < self.returns:
            fits.append(("ends", "The ends of your paddle send the ball off at an angle: use them."))
        if sum(p.hits > PRESSURE_FROM for p in lost) >= 4:
            fits.append(("shrink", "From the seventh hit on both paddles shrink: go for the point before that."))
        if sum(p.off > 120 for p in lost) * 2 >= len(lost):
            fits.append(("middle", "Go back to the middle after every hit: most balls were far out of reach."))
        near = sum(p.off < 30 for p in lost)
        if near >= 3:
            fits.append(("hair", f"{near} balls missed your paddle by a hair. That is practice."))
        fits += [("rival", (f"{who} is slow to see where a shot is going: curve it, or send it off a rail.", f"{who} is sure of a straight ball: let it curve, or send it off a rail.",
                            f"A straight ball hardly ever gets past {self.rival}: let it curve, or send it off a rail.")[self.cpu.level]),                # (always true)
                 ("tire", f"Running tires {self.rival}: send the ball to one side, and then to the other."),
                 ("where", "High on your paddle the ball goes up, low on it down: aim where nobody is.")]
        return self._say(fits)

    def _look_on(self) -> bool:
        """How the match went is up for a look, in the engine window: a press goes on to the results, and R starts the next one
        without them. True when this scene is done."""
        if self.view is None or self._results is None:
            return False
        if self.over_t > 0.8 and self.input.pressed("restart"):
            self.input.consume()
            self.restart()
            return True
        if self.over_t > SKIP_AFTER and (self.input.any_pressed() or self.input.pressed("pause")):
            self._results_delay = 0.0
        return False

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.view is not None and not self.view.loaded:
            self.play_time = 0.0          # the room is still being made: nothing begins before you can see it
            return
        if self.pause_req:
            self.pause_req = False
            if not self.over:
                self.app.auto_pause()
                return
        if self.state == "idle":
            self.play_time = 0.0          # (nobody has begun)
        if self.over:
            self.over_t += dt
            if self._look_on():
                return
        self.backdrop.update(dt)
        for i in (0, 1):
            self.hit_flash[i] = max(0.0, self.hit_flash[i] - dt * 6)
            self.pad_squash[i] = max(0.0, self.pad_squash[i] - dt * 7)
            self.score_pop[i] = max(0.0, self.score_pop[i] - dt * 2.5)
        self.rally_pop = max(0.0, self.rally_pop - dt * 3)
        if self.banner:
            self.banner[2] += dt
            if self.banner[2] > 1.3:
                self.banner = None
        self._sounds(dt)
        if self.over and self.state != "done":
            return
        if self.frozen:
            return
        if self.reduced_motion:                     # (it may have been switched on just now)
            self.pace = 1.0
        elif self.state != "play":
            self.pace = approach(self.pace, 1.0, dt * (1.0 - SLOW) / CATCH_UP)
        dt *= self.pace
        pointer = self._pointer_targets()
        axes = self._keyboard_axes()
        if self.state == "idle":
            started = (self.input.any_pressed() or pointer or abs(axes[0]) + abs(axes[1]) > 0)
            self.ball.angle += dt * 2
            if started:
                self.state = "serve"
                self.serve_len = SERVE_TIME
                self.serve_t = SERVE_TIME
                self.last_count = 99
                self._tell("begin")
                if self.cpu:
                    self.hear("pd_wind", 0.6, pan=0.75)
        self._move_paddles(dt, axes)
        b = self.ball
        if self.state == "serve":
            self._reset_ball()
            self.serve_t -= dt
            n = max(0, math.ceil(self.serve_t / (self.serve_len / 3)))
            if n != self.last_count and n > 0:
                self.last_count = n
                self.hear("pd_count", 0.6, sound.COUNT.get(n, 1.0))
                self._tell("count", n=n)
            if self.serve_t <= 0:
                self._launch()
        elif self.state == "play":
            self._step_ball(dt)
        elif self.state == "goal":
            self.goal_t += dt
            if self.goal_t > GOAL_PAUSE and not self.over:
                self.state = "serve"
                self.serve_len = SERVE_QUICK
                self.serve_t = SERVE_QUICK
                self.last_count = 99
                self._reset_ball()
                self._tell("serve")
                self.hear("pd_throw", 0.6, pan=0.35 * self.serve_dir)
                self.hear("pd_land", 0.6, after=sound.BACK)
        # ball trail sampling at a fixed rate so the length does not depend on frame rate
        if self.state == "play":
            self.trail_acc += dt
            while self.trail_acc >= 0.012:
                self.trail_acc -= 0.012
                self.trail.append((b.x, b.y))
        elif self.trail:
            self.trail.popleft()
        b.angle += b.spin * 9 * dt
        # long rallies shrink both paddles; a new rally starts at full size
        want = PADDLE_H * (1 - (1 - PADDLE_MIN) * (self.pressure() if self.state == "play" else 0.0))
        self.ph = damp(self.ph, want, 10, dt)

    @staticmethod
    def _reach(way: float, dt: float) -> float:
        """How fast a paddle goes to a pointer ``way`` pixels off: as fast as it can, but never so fast that it couldn't stop there."""
        far, slip = abs(way), PADDLE_ACCEL * dt / 2
        return math.copysign(min(POINTER_SPEED, far / max(dt, 0.02), math.sqrt(slip * slip + 2 * PADDLE_ACCEL * far) - slip), way)

    def _move_paddles(self, dt, axes):
        lo, hi = self._limits()
        for side in (0, 1):
            vy = self.paddle_vy[side]
            axis = axes[side]
            if side == 1 and self.cpu:
                if self.state in ("play",):
                    b = self.ball
                    want = self.cpu.update(dt, b, self.paddle_x(1), self.paddle_y[1], self.ph / 2, FIELD.y + BALL_R,
                                           FIELD.bottom - BALL_R, FIELD.centery, b.vx > 0)
                else:
                    want = clamp((FIELD.centery - self.paddle_y[1]) / 0.1, -300, 300)
                vy = damp(vy, want, HASTE, dt)
            else:
                tgt = self.target_y[side]
                if abs(axis) > 0.05:
                    self.target_y[side] = None
                    want = axis * PLAYER_SPEED
                elif tgt is not None:
                    want = self._reach(clamp(tgt, lo, hi) - self.paddle_y[side], dt)
                else:
                    want = 0.0
                step = PADDLE_ACCEL * dt
                vy = vy + clamp(want - vy, -step, step)
            y = self.paddle_y[side] + vy * dt
            if y < lo or y > hi:
                y = clamp(y, lo, hi)
                vy = 0.0
            self.paddle_y[side] = y
            self.paddle_vy[side] = vy

    def _step_ball(self, dt):
        b = self.ball
        n = max(1, int(math.ceil(b.speed * dt / 7.0)))
        h = dt / n
        for _ in range(n):
            if b.spin:
                self._curve(h)
            b.x += b.vx * h
            b.y += b.vy * h
            # walls
            if b.y < FIELD.y + BALL_R and b.vy < 0:
                b.y = FIELD.y + BALL_R
                b.vy = -b.vy
                self._wall_hit(FIELD.y)
            elif b.y > FIELD.bottom - BALL_R and b.vy > 0:
                b.y = FIELD.bottom - BALL_R
                b.vy = -b.vy
                self._wall_hit(FIELD.bottom)
            # paddles
            for side in (0, 1):
                if (side == 0 and b.vx >= 0) or (side == 1 and b.vx <= 0):
                    continue
                px = self.paddle_x(side)
                touching = abs(b.x - px) <= PADDLE_W / 2 + BALL_R and abs(b.y - self.paddle_y[side]) <= self.ph / 2 + BALL_R * 0.8
                # a ball already behind the paddle centre is lost: it cannot be rescued
                in_front = b.x > px - 2 if side == 0 else b.x < px + 2
                if touching and in_front:
                    self._paddle_hit(side)
                    break
            if not self.passed:
                side = 0 if b.vx < 0 else 1
                if (self.paddle_x(0) - b.x if side == 0 else b.x - self.paddle_x(1)) >= 2:
                    self._behind_it(side)
            # goals
            if b.x < FIELD.x - BALL_R * 2:
                self._goal(1)
                return
            if b.x > FIELD.right + BALL_R * 2:
                self._goal(0)
                return

    def _curve(self, h: float) -> None:
        """Bend the ball's path by its spin: the turn is proportional to distance travelled, not time."""
        b = self.ball
        speed = b.speed
        turn = b.spin * CURVE * speed * h * (1 if b.vx > 0 else -1)
        c, s = math.cos(turn), math.sin(turn)
        vx, vy = b.vx * c - b.vy * s, b.vx * s + b.vy * c
        if abs(vy) < 0.95 * speed:      # never let a curve turn the ball into a vertical shot
            b.vx, b.vy = vx, vy
        b.spin *= 1 - SPIN_DECAY * h

    def _wall_hit(self, y):
        b = self.ball
        if not self._tell("wall", x=b.x, y=y):
            self.particles.sparks(b.x, y, theme.TEXT, 6, 90 if y == FIELD.y else 270, 50, 0.5)
        self.hear("pd_wall", 0.45 + 0.4 * min(1.0, b.speed / BALL_MAX), round(0.9 + 0.3 * (b.speed / BALL_MAX), 1), self._pan(b.x), cooldown=0.03)

    # ------------------------------------------------------------------ drawing
    def _draw_paddle(self, surf, side, ox, oy):
        col = COLORS[side]
        sq = self.pad_squash[side]
        w = int(PADDLE_W * (1 + 0.5 * sq))
        h = max(8, int(round(self.ph)))
        rect = pygame.Rect(0, 0, w, h)
        rect.center = (round(self.paddle_x(side) + ox), round(self.paddle_y[side] + oy))
        draw.glow(surf, rect.center, 72, col, 0.2 + 0.3 * self.hit_flash[side])
        base = theme.mix(col, theme.WHITE, 0.55 * self.hit_flash[side])
        surf.blit(draw.gradient_round_rect((w, h), w // 2, theme.mix(base, theme.WHITE, 0.35), theme.shade(base, 0.72)),
                  rect.topleft)
        # slim highlight along the playing face
        face = pygame.Rect(0, 0, max(2, w // 4), h - 20)
        face.centery = rect.centery
        face.x = rect.x + 3
        draw.round_rect(surf, face, (255, 255, 255, 90), face.w // 2)

    def _draw_ball(self, surf, ox, oy):
        b = self.ball
        k = clamp((b.speed - BALL_START) / (BALL_MAX - BALL_START))
        col = theme.mix(theme.WHITE, theme.ORANGE, k * 0.8) if self.state != "idle" else theme.WHITE
        # trail: older samples shrink and fade toward the field colour
        n = len(self.trail)
        for i, (x, y) in enumerate(self.trail):
            f = (i + 1) / (n + 1)
            q = round(f * 6) / 6
            disc = draw.circle_surface(BALL_R * (0.35 + 0.65 * q), theme.mix((18, 22, 48), col, q * 0.8))
            surf.blit(disc, (x + ox - disc.get_width() / 2, y + oy - disc.get_height() / 2))
        x, y = b.x + ox, b.y + oy
        if self.state == "idle":
            y += math.sin(self.time * 3) * 6
        draw.glow(surf, (x, y), 36 + int(16 * k), theme.mix(theme.AMBER, theme.ORANGE, k), 0.4 + 0.2 * k)
        draw.circle(surf, col, (x, y), BALL_R)
        # rotating notch shows the spin
        nx, ny = math.cos(b.angle), math.sin(b.angle)
        pygame.draw.circle(surf, (40, 44, 80), (x + nx * BALL_R * 0.5, y + ny * BALL_R * 0.5), 2.6)

    def _draw_hud(self, surf):
        f = FIELD
        for side in (0, 1):
            col = COLORS[side]
            right = side == 1
            ax = f.right if right else f.x
            anchor = "midright" if right else "midleft"
            name = self.names[side]
            draw_vtext(surf, name, (ax, 66), 20, theme.TEXT, anchor=anchor, weight=1.2)
            # point pips
            for i in range(WIN_SCORE):
                px = ax + (-1 if right else 1) * (8 + i * 22)
                filled = i < self.scores[side]
                c = (px, 100)
                if filled:
                    draw.circle(surf, col, c, 6)
                else:
                    draw.circle(surf, theme.SURFACE_3, c, 6, 2)
            sc = self.scores[side]
            size = int(56 + 14 * self.score_pop[side])
            x = WIDTH / 2 + (96 if right else -96)
            draw_vtext(surf, str(sc), (x, 66), size, theme.TEXT, anchor="center", weight=1.2)
        draw_vtext(surf, "-", (WIDTH / 2, 66), 24, theme.TEXT_FAINT, anchor="center")
        draw_vtext(surf, f"First to {WIN_SCORE}", (WIDTH / 2, 24), 13, theme.TEXT_DIM, anchor="center", weight=1.1)
        self.draw_best(surf, (WIDTH - 28, 20), "topright")
        # match point hint
        for side in (0, 1):
            if self.scores[side] == WIN_SCORE - 1 and self.state in ("serve", "play", "goal") and not self.over:
                a = 0.6 + 0.4 * math.sin(self.time * 6)
                x = WIDTH / 2 + (96 if side else -96)
                draw_vtext(surf, "Match point", (x, 112), 12, theme.TEXT, anchor="center", weight=1.15, alpha=int(255 * a))
        if self.rally >= 3 and self.state == "play":
            size = int(14 + 6 * self.rally_pop)
            draw_vtext(surf, f"Rally {self.rally}", (WIDTH / 2, FIELD.bottom - 22), size, theme.TEXT_DIM, anchor="center",
                       weight=1.1, alpha=200)
            if self.rally >= PRESSURE_FROM:
                draw_vtext(surf, "Paddles shrinking", (WIDTH / 2 + 84, FIELD.bottom - 22), 11, theme.TEXT_FAINT,
                           anchor="midleft", weight=1.05)

    def _draw_serve(self, surf, ox, oy):
        t = self.serve_t
        third = self.serve_len / 3
        n = max(1, math.ceil(t / third))
        phase = 1 - ((t / third) % 1.0 or 1.0)
        if t <= 0:
            return
        size = int(70 * (1.25 - 0.25 * out_back(clamp(phase * 2))))
        a = int(255 * clamp(1.2 - phase * 0.4))
        cx, cy = FIELD.centerx + ox, FIELD.centery - 110 + oy
        draw_vtext(surf, str(n), (cx, cy), size, theme.TEXT, anchor="center", weight=1.2, alpha=a)
        # arrow showing who receives the ball
        d = self.serve_dir
        bx, by = FIELD.centerx + ox, FIELD.centery + oy
        for i in range(3):
            x = bx + d * (26 + i * 16)
            pts = [(x + d * 8, by), (x - d * 4, by - 9), (x - d * 4, by + 9)]
            col = theme.mix(theme.BG, COLORS[0 if d < 0 else 1], 0.4 + 0.3 * (0.5 + 0.5 * math.sin(self.time * 8 - i)))
            draw.polygon(surf, col, pts)

    def draw(self, surf):
        ox, oy = self.shake.offset
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        surf.blit(self._field, (FIELD.x - 16 + ox, FIELD.y - 16 + oy))
        clip = surf.get_clip()
        surf.set_clip(FIELD.move(ox, oy).inflate(-4, -4))
        self._draw_ball(surf, ox, oy)
        for side in (0, 1):
            self._draw_paddle(surf, side, ox, oy)
        surf.set_clip(clip)
        if self.state == "serve":
            self._draw_serve(surf, ox, oy)
        if self.banner:
            text, _col, age = self.banner
            a = clamp(1 - (age - 0.9) / 0.4) * clamp(age / 0.12)
            hud.banner(surf, text, (FIELD.centerx, FIELD.centery - 90), 26, alpha=int(255 * a))
        self.draw_fx(surf, (ox, oy))
        self._draw_hud(surf)
        if self.state == "idle":
            self.draw_prompt(surf, "Press a key or drag to start", HEIGHT - 32)
            # quiet hints in the court's lower corners while waiting to start (clear of the centre line)
            y = FIELD.bottom - 26
            if self.two_players:
                hud.keycaps(surf, [("W S", "Move")], (FIELD.x + 22, y))
                right = [("Up Down", "Move")]
                hud.keycaps(surf, right, (FIELD.right - 22 - hud.keycaps_width(right), y))
            else:
                hud.keycaps(surf, [("W S / Up Down", "Move")], (FIELD.x + 22, y))

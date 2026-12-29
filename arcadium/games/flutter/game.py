"""Flutter gameplay: a lantern moth, lit pillars, drifting sparks and a day/night cycle.

Score is gates x 10, plus small bonuses: sparks (double at night) and close calls.
Later gates bob up and down, gusts of wind push the moth, and at night the stone
fades away from the lantern, leaving only the lit lips to read the gap by.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp, lerp
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_text, text_width
from ...ui import hud
from ..base import GameScene
from . import art, sound

FW, FH = 460, 720                       # the portrait play field
FX = (WIDTH - FW) // 2
FIELD = pygame.Rect(FX, 0, FW, FH)
GROUND_Y = 650
MOTH_X = 150
MOTH_R = 12
GRAVITY = 1650.0
FLAP_V = -470.0
MAX_FALL = 780.0
PW = art.PW
CAP_W, CAP_H = art.CAP_W, art.CAP_H
DAY_LENGTH = 100.0                      # seconds for a full dawn -> night cycle

# sky keyframes (top, bottom) at phase 0, .25, .5, .75: dawn, day, dusk, night
SKY = [((58, 56, 120), (255, 160, 130)), ((34, 86, 168), (130, 206, 232)),
       ((52, 36, 104), (255, 118, 112)), ((6, 8, 26), (26, 34, 82))]
FAR = [(120, 88, 150), (66, 138, 170), (130, 70, 120), (16, 24, 58)]
NEAR = [(86, 62, 118), (38, 110, 120), (84, 42, 92), (10, 16, 40)]
GROUND = [(46, 40, 76), (24, 72, 86), (50, 28, 70), (6, 10, 26)]
CLOUD_ALPHA = [200, 235, 190, 45]
GATE_POINTS = 10
NEAR_POINTS = 5
LIP_WARM = (255, 176, 90)
LIP_COOL = (120, 200, 255)              # moving gates glow cool so they read as different
# tuning per mode: gap (start, fast-rate, floor), speed (start, fast-rate, cap), how much wider the first gate is and for how
# many gates that lasts, first gate with bobbing / wind
TUNING = {
    "Normal": dict(gap0=244.0, gap_fast=2.2, gap_slow=0.7, gap_min=128.0, sp0=150.0, sp_fast=2.4, sp_slow=1.0,
                   sp_max=285.0, welcome=(120.0, 12), bob_from=14, wind_from=22, wind_a=260.0, wind_every=(6.0, 9.0)),
    "Hard": dict(gap0=232.0, gap_fast=2.6, gap_slow=0.6, gap_min=122.0, sp0=165.0, sp_fast=3.0, sp_slow=1.2,
                 sp_max=310.0, welcome=(40.0, 8), bob_from=8, wind_from=12, wind_a=340.0, wind_every=(4.5, 7.0)),
}
LAID = 570.0                            # a gate is as wide and as fast to reach as when the one this far before it was passed
BEHIND = -900.0                         # how far a gate has gone before the engine window forgets it: a wide screen shows it for long
BEYOND = 2250.0                          # and how far ahead it lays them; the classic window lays them just past the field's edge
EASE = 75.0                             # of a gap's height this much is left over for not flying perfectly, after a deep drop
BACK = (0.35, 1.2)                      # seconds after a pause: time stands still until the first, and runs as ever from the second on
# how a moment feels in the hands: low and high motor (0..1), milliseconds, and which of two at once is felt
RUMBLE = {"spark": (0.0, 0.10, 25, 0), "gust": (0.10, 0.16, 90, 1), "close": (0.0, 0.45, 80, 2), "hit": (0.85, 0.5, 260, 4), "splash": (0.45, 0.15, 220, 3)}
PHASE_NAMES = [(0.44, "Dusk"), (0.7, "Night"), (0.94, "Dawn")]


def _ease(f):
    return f * f * (3 - 2 * f)


def _blend(table, phase):
    """Interpolate a four-keyframe colour table around the cycle."""
    k = (phase % 1.0) * 4
    i = int(k) % 4
    f = _ease(k - int(k))
    a, b = table[i], table[(i + 1) % 4]
    return tuple(int(a[j] + (b[j] - a[j]) * f) for j in range(3))


class Gate:
    __slots__ = ("x", "gy", "gh", "passed", "margin", "base", "amp", "omega", "phase")

    def __init__(self, x, gy, gh, amp=0.0, omega=0.0, phase=0.0):
        self.x = x
        self.gy = gy
        self.base = gy
        self.gh = gh
        self.amp = amp          # how far a bobbing gate swings; 0 for a still one
        self.omega = omega
        self.phase = phase
        self.passed = False
        self.margin = 999.0     # closest approach so far, for the near-miss bonus

    def rects(self):
        top = self.gy - self.gh / 2
        bot = self.gy + self.gh / 2
        return (pygame.Rect(self.x - PW / 2, -40, PW, top + 40 - CAP_H),
                pygame.Rect(self.x - CAP_W / 2, top - CAP_H, CAP_W, CAP_H),
                pygame.Rect(self.x - PW / 2, bot + CAP_H, PW, GROUND_Y - bot),
                pygame.Rect(self.x - CAP_W / 2, bot, CAP_W, CAP_H))


def _circle_rect_gap(cx, cy, r, rect):
    dx = max(rect.left - cx, 0, cx - rect.right)
    dy = max(rect.top - cy, 0, cy - rect.bottom)
    return math.hypot(dx, dy) - r


class Flutter(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.started = False
        self.dead = False
        self.my = FH * 0.46
        self.vy = 0.0
        self.angle = 0.0
        self.wing = 0.0               # animation clock
        self.flap_pop = 0.0
        self.gates: list[Gate] = []
        self.sparks: list[list] = []  # [x, y, phase]
        self.scroll = 0.0
        self.speed = 40.0
        self.next_x = FW + 140.0
        self.last_gy = FH * 0.42
        self.gate_count = 0
        self.spawned = 0
        self.spark_count = 0
        self.graze_count = 0
        self.chain = 0
        self.best_chain = 0
        self.bonus = 0
        self.tune = TUNING["Hard" if mode == "Hard" else "Normal"]
        # Gates and gusts each have a chance of their own, so that nothing drawn or heard, and no wing beat, can change what
        # comes next: a daily challenge is the same for everybody, in both windows.
        self.dice = random.Random(random.random())
        self.gusts = random.Random(self.dice.random())
        self.wind_clock = self.gusts.uniform(*self.tune["wind_every"])   # counts down to the next gust
        self.wind_state = "calm"      # calm -> warn -> gust
        self.wind_dir = 1
        self.wind_level = 0.0         # 0..1 strength right now
        # The day goes on where the last flight ended, or most would never see the night. The daily is the same for everybody.
        at = self.data.get("day") if self.daily is None else None
        self.phase = at % 1.0 if isinstance(at, int | float) and math.isfinite(at) else 0.06
        self.last_phase_name = None
        self.fall_spin = 0.0
        self.trail_t = 0.0
        self.clock = 0.0              # seconds flown: moving gates go by it, so waiting at the start or in a pause changes none
        self.back = BACK[1]           # seconds since the last pause
        self.path: list[tuple] = []   # the way this run went, for its end: (gates behind, height, time of day), and
        self.stones: list[tuple] = [] # each gate as it was passed: (its middle, its height, a close call?)
        self.hit: Gate | None = None  # the gate that ended it
        self.cause = ""               # what ended it: ``water``, or the ``top`` or ``bottom`` of a gate
        far = {} if self.daily is not None else self.data.get("far", {})
        self.far = far.get(self.mode or "Normal", 0) if isinstance(far, dict) else 0      # the furthest gate ever passed
        self.landed = False           # the fall is over: it lies on the ground, or on the water
        self.ahead, self.edge = FW + 260.0, -CAP_W * 1.0
        self.ear = random.Random(3)   # small differences between one wing beat and the next: never part of the game's own chance
        self._felt = [0, 0.0]         # weight of the last rumble, and how long it goes on
        sound.begin(self.app.audio)
        self.view = None              # the engine window's colonnade (view3d)
        host = getattr(app, "engine", None)
        if host is not None:
            from .view3d import FlutterView

            self.native = True
            self.toast_corner = True                        # trophy notices stay clear of the way ahead
            self.particles.limit = 0                        # scales and drops fly in the colonnade instead
            self.ahead, self.edge = BEYOND, BEHIND
            self._spawn_gates()                             # you see where you are going before you start
            self.view = FlutterView(host, self)
            return
        rnd = random.Random(8)
        self.stars = [(rnd.uniform(0, FW), rnd.uniform(0, GROUND_Y - 120), rnd.random(), rnd.uniform(1.5, 4.0))
                      for _ in range(70)]
        self.clouds = [(rnd.uniform(0, FW + 260), rnd.uniform(60, 330), rnd.randrange(3), rnd.uniform(0.25, 0.7))
                       for _ in range(6)]
        self.flies = [(rnd.uniform(0, FW), rnd.uniform(300, 620), rnd.uniform(0, 6.28), rnd.uniform(0.5, 1.4))
                      for _ in range(12)]
        self.sky = pygame.Surface((FW, FH))
        self._strip = pygame.Surface((1, 72))
        self._sky_tick = -1
        self._tint_key = None
        self._layers: dict[str, pygame.Surface] = {}
        self.outer = self._make_outer()
        self._refresh_sky()
        self._refresh_tints()

    @property
    def toast_low(self) -> float:
        """How far up trophy notices are: beside the buttons there is no room for them in a narrow window."""
        if self.view is None or not self.dead or not self.view.hud.narrow:
            return 40.0
        return self.view.hud.panel()[3] + 124.0

    def resume(self) -> None:
        super().resume()
        if self.started:
            self.back = 0.0

    def exit(self) -> None:
        super().exit()
        sound.end(self.app.audio)
        if self.view is not None:
            self.view.release()

    def _fx(self, kind: str, **kw) -> None:
        """Tell the 3D view about a moment worth showing (``flap``, ``gate``, ``spark``, ``hour``, ``hit``, ``splash``)."""
        if self.view is not None:
            self.view.fx(kind, **kw)

    def feel(self, kind: str) -> None:
        low, high, ms, weight = RUMBLE[kind]
        if self._felt[1] > 0.0 and weight < self._felt[0]:
            return
        self._felt = [weight, ms / 1000.0]
        self.input.rumble(low, high, ms)

    # ------------------------------------------------------------------ difficulty
    @property
    def gap(self) -> float:
        """Gap height: shrinks fast for 30 gates, then keeps tightening slowly down to a floor."""
        return self._gap_after(self.gate_count)

    def _gap_after(self, n: int) -> float:
        t, fast, (more, until) = self.tune, min(n, 30), self.tune["welcome"]
        return max(t["gap_min"], t["gap0"] - t["gap_fast"] * fast - t["gap_slow"] * max(0, n - 30)) + more * max(0.0, 1.0 - n / until)

    def _speed_after(self, n: int) -> float:
        t = self.tune
        return min(t["sp_max"], t["sp0"] + t["sp_fast"] * min(n, 33) + t["sp_slow"] * max(0, n - 33))

    def _deepest(self, spacing: float, gh: float, amp: float, n: int) -> float:
        """How much lower than the last a gate may be: even who beat the wings on the way out of that one falls far enough."""
        t = (spacing - CAP_W - 2 * MOTH_R) / self._speed_after(n)
        return max(40.0, FLAP_V * t + GRAVITY / 2 * t * t + max(0.0, gh - EASE) - amp)

    @property
    def target_speed(self) -> float:
        return self._speed_after(self.gate_count)

    # ------------------------------------------------------------------ world generation
    def _spawn_gates(self):
        roll = self.dice
        while self.next_x < self.ahead:
            # how many gates will be behind the moth when this one comes into the old field, however far ahead it is laid
            done = max(0, self.spawned - sum(g.x >= self.next_x - LAID for g in self.gates))
            spacing = 262.0 + min(40.0, done)
            gh = self._gap_after(done)
            amp = omega = phase = 0.0
            n = self.spawned
            if n >= self.tune["bob_from"] and roll.random() < clamp(0.3 + (n - self.tune["bob_from"]) * 0.02, 0, 0.7):
                amp = roll.uniform(20.0, 30.0) + min(14.0, (n - self.tune["bob_from"]) * 0.5)
                gh += 14.0      # a bobbing gate gets a little extra room
                omega = math.tau / roll.uniform(2.6, 3.6)
                phase = roll.uniform(0, math.tau)
            margin = gh / 2 + CAP_H + 44 + amp
            lo, hi = margin, GROUND_Y - margin
            reach = lerp(110.0, 210.0, clamp(done / 30.0))
            if self.spawned == 0:
                gy = FH * 0.45
            else:
                gy = clamp(self.last_gy + roll.uniform(-reach, reach), lo, hi)
            if abs(gy - self.last_gy) < 40 and done > 0:
                gy = clamp(gy + roll.choice((-1, 1)) * 70, lo, hi)
            gy = min(gy, self.last_gy + self._deepest(spacing, gh, amp, done))
            self.gates.append(Gate(self.next_x, gy, gh, amp, omega, phase))
            # a short ribbon of sparks on the way to the gate
            if self.spawned == 0 or roll.random() < 0.8:
                n = 3 if roll.random() < 0.6 else 2
                for i in range(n):
                    u = (i + 1) / (n + 1)
                    sx = self.next_x - spacing * (1 - u)
                    sy = self.last_gy + (gy - self.last_gy) * _ease(u) - math.sin(u * math.pi) * 26
                    self.sparks.append([sx, sy, roll.uniform(0, 6.28), False])
            self.last_gy = gy
            self.next_x += spacing
            self.spawned += 1

    # ------------------------------------------------------------------ actions
    def _flap(self):
        self.vy = FLAP_V
        self.flap_pop = 1.0
        self._fx("flap")
        sound.flap(self)
        x, y = FX + MOTH_X - 14, self.my + 8
        self.particles.emit(x, y, 5, (255, 214, 140), speed=(30, 120), angle=(95, 175), life=(0.3, 0.6),
                            size=(1.8, 3.4), drag=2.5)

    def _remember(self) -> None:
        """Remembers the furthest gate, for the mark that hangs there from now on, and the time of day."""
        if self.daily is None and self.gate_count > self.far:
            far = self.data.get("far")
            self.data["far"] = {**(far if isinstance(far, dict) else {}), self.mode or "Normal": self.gate_count}
        if self.daily is None:
            self.data["day"] = round(self.phase % 1.0, 4)
            self.save()

    def _die(self, cause: str = "water"):
        ground = cause == "water"
        self.dead, self.cause = True, cause
        self._remember()
        self._fx("hit", ground=ground)
        self.hitstop(0.08)
        self.shake.add(0.5)
        self.flash.trigger(theme.RED if not ground else theme.WHITE, 0.3)
        x, y = FX + MOTH_X, self.my
        self.particles.burst(x, y, (255, 200, 120), 22, 1.1, colors=[(255, 200, 120), theme.WHITE, theme.ORANGE])
        self.particles.emit(x, y, 10, (255, 240, 220), speed=(40, 200), life=(0.6, 1.2), size=(3, 6),
                            gravity=500, drag=1.2, kind="square", spin=(-400, 400))
        self.app.audio.play("mo_hit", 1.0)
        self.feel("hit")
        if not ground:
            self.vy = -240.0
        self.fall_spin = random.choice((-1, 1)) * 420
        self.game_over(stats=[("Gates", self.gate_count), ("Sparks", self.spark_count),
                              ("Close calls", self.graze_count), ("Bonus points", self.bonus)],
                       title=self.view.hud.title if self.view is not None else None,
                       subtitle=self.view.hud.tip if self.view is not None else "",
                       delay=0.9 if self.view is None else 9.0)       # time to see it fall, and the way it went

    # ------------------------------------------------------------------ frame
    def _after(self, on) -> bool:
        """The end in the engine window: what flew the moth flies again, and Enter or its button opens the results."""
        if self.view is None or self._results is None or self.view.hud.end_age < 0.5:
            return False
        inp = self.input
        enter = inp.key_pressed(pygame.K_RETURN) or inp.key_pressed(pygame.K_KP_ENTER)
        if enter or on == "results" or inp.pressed("pause"):
            self._results_delay = 0.0
        elif on == "again" or inp.pressed("restart") or inp.tap() or inp.touches_started:
            self.restart()
            return True
        return False

    def update(self, dt):
        super().update(dt)
        # what of the interface was just clicked or tapped, if anything: such a press does not beat the wings
        on = self.view.hud.at(self.input.mouse_pos) if self.view is not None and self.input.clicked(1) else None
        if on == "pause":
            self.app.auto_pause()
            return
        if self.dead and self._after(on):
            return
        if self.started or self.view is None:               # the day waits for you, however long you look at the start
            self.phase += dt / DAY_LENGTH
        self.wing += dt * (16 if (self.flap_pop > 0.4 or not self.started) else 9)
        self.flap_pop = damp(self.flap_pop, 0.0, 7, dt)
        self._announce_time()
        self._felt[1] -= dt
        sound.place(self, max((1.0 - abs(g.x - MOTH_X) / 170.0 for g in self.gates), default=0.0) if self.started else 0.0)
        if self.frozen:
            return
        if self.started and self.back < BACK[1]:            # back from a pause: a moment to find the moth and the next gate
            self.back += dt
            dt *= clamp((self.back - BACK[0]) / (BACK[1] - BACK[0])) ** 2
        goal = 0.0 if self.dead else (self.target_speed if self.started else 40.0)
        self.speed = damp(self.speed, goal, 2.5 if not self.dead else 4.0, dt)
        if self.view is None:
            self.scroll += self.speed * dt

        if self.dead:
            self.vy = min(MAX_FALL, self.vy + GRAVITY * dt)
            if self.my + MOTH_R < GROUND_Y:
                self.my += self.vy * dt
                self.angle += self.fall_spin * dt
            else:
                self.my = GROUND_Y - MOTH_R
                if not self.landed:
                    self.landed = True
                    self._fx("splash")
                    self.fall_spin = 0.0
                    self.app.audio.play("mo_splash", 1.0, pan=-0.1)
                    self.feel("splash")
                    self.particles.emit(FX + MOTH_X, GROUND_Y - 4, 8, (255, 220, 170), speed=(30, 120),
                                        angle=(200, 340), life=(0.3, 0.6), size=(2, 4), drag=2.0)
            return

        tapped = self.input.tap() or bool(self.input.touches_started)      # each thumb counts, also while the other is down
        if not self.started:
            self.my = FH * 0.46 + math.sin(self.time * 3.2) * 9
            self.angle = math.sin(self.time * 3.2 + 1) * 4
            if tapped:
                self.started = True
                self._flap()
            self._ambient(dt)
            return
        if tapped:
            self._flap()
        self._update_wind(dt)
        self.vy = min(MAX_FALL, self.vy + (GRAVITY + self.wind_dir * self.tune["wind_a"] * self.wind_level) * dt)
        self.my += self.vy * dt
        if self.my < MOTH_R:               # the ceiling is soft
            self.my = MOTH_R
            self.vy = max(self.vy, 0.0)
        self.angle = damp(self.angle, clamp(-self.vy * 0.06, -50, 30), 14, dt)

        self.clock += dt
        dx = self.speed * dt
        if self.view is not None:                           # columns and water are one place: they start and stop together
            self.scroll += dx
        for g in self.gates:
            g.x -= dx
            if g.amp:
                g.gy = g.base + g.amp * math.sin(g.phase + self.clock * g.omega)
        for s in self.sparks:
            s[0] -= dx
        self.next_x -= dx
        self._spawn_gates()
        self._collide()
        if not self.dead:
            to = next((g.x - MOTH_X for g in self.gates if not g.passed), 0.0)
            self.path.append((self.gate_count + clamp(1.0 - to / 300.0), self.my, self.phase))
        self._ambient(dt)
        self.score = self.gate_count * GATE_POINTS + self.bonus

    def _update_wind(self, dt):
        """Gusts arrive after a one-second warning, so a push is never a surprise."""
        if self.gate_count >= self.tune["wind_from"]:
            self.wind_clock -= dt
            if self.wind_clock <= 0:
                if self.wind_state == "calm":
                    self.wind_state, self.wind_clock = "warn", 1.0
                    self.wind_dir = self.gusts.choice((-1, 1))
                    self.app.audio.play("mo_reeds", 0.8, pan=0.3)
                elif self.wind_state == "warn":
                    self.wind_state, self.wind_clock = "gust", self.gusts.uniform(1.4, 2.0)
                    self.app.audio.play("mo_lift" if self.wind_dir < 0 else "mo_press", 0.9)
                else:
                    self.wind_state, self.wind_clock = "calm", self.gusts.uniform(*self.tune["wind_every"])
        self.wind_level = damp(self.wind_level, 1.0 if self.wind_state == "gust" else 0.0, 6, dt)
        if self.wind_state == "gust" and self._felt[1] <= 0.0:
            self.feel("gust")

    def _ambient(self, dt):
        self.trail_t -= dt
        if self.trail_t <= 0 and not self.dead:
            self.trail_t = 0.05
            self.particles.emit(FX + MOTH_X - 6, self.my + 18, 1, (255, 190, 110), speed=(0, 20), life=(0.35, 0.6),
                                size=(2, 3.4), drag=0.5, spread=3)
        if self.gates and self.gates[0].x < self.edge:
            self.gates.pop(0)
        self.sparks = [s for s in self.sparks if s[0] > min(-30.0, self.edge)]

    def _announce_time(self):
        p = self.phase % 1.0
        name = None
        for at, label in PHASE_NAMES:
            if p >= at:
                name = label
        if name != self.last_phase_name:
            if self.last_phase_name is not None and name:
                self._fx("hour", name=name)
                self.floaters.add(FX + FW / 2, 190, name, theme.TEXT, 22, 1.8, 14)
                self.app.audio.play("mo_hour", 0.7)
            self.last_phase_name = name

    def _collide(self):
        r = MOTH_R
        mx, my = MOTH_X, self.my
        if my + r >= GROUND_Y:
            self.my = GROUND_Y - r
            self._die()
            return
        for g in self.gates:
            if abs(g.x - mx) < CAP_W / 2 + r + 24:
                gap = min(_circle_rect_gap(mx, my, r, rc) for rc in g.rects())
                if gap <= 0:
                    self.hit = g
                    self._die("top" if my < g.gy else "bottom")
                    return
                g.margin = min(g.margin, gap)
            if not g.passed and g.x < mx:
                g.passed = True
                self.gate_count += 1
                self._passed_gate(g)
        for s in self.sparks[:]:
            if math.hypot(s[0] - mx, s[1] - my) < 26:
                self.sparks.remove(s)
                self._collect_spark(s)
        # sparks that slip past break the chain
        for s in self.sparks:
            if s[0] < mx - 40 and not s[3]:
                s[3] = True
                self.chain = 0

    def _passed_gate(self, g: Gate):
        x, y = FX + MOTH_X, self.my
        self.floaters.add(x + 40, y - 50, f"+{GATE_POINTS}", theme.WHITE, 20, 0.8, 50)
        close = 0 < g.margin < 11
        sound.gate(self, bool(g.amp), close)
        self.stones.append((g.gy, g.gh, close))
        self._fx("gate", gate=g, close=close)
        self.unlock("first_gate")
        if self.gate_count >= 25:
            self.unlock("gate_runner")
        if self.night > 0.5:
            self.unlock("night_flier")
        if close:
            self.graze_count += 1
            self.bonus += NEAR_POINTS
            if self.graze_count >= 3:
                self.unlock("close_shave")
            self.floaters.add(x + 56, y - 78, f"Close! +{NEAR_POINTS}", theme.AMBER, 15, 0.9, 40)
            self.particles.sparks(x + 8, y, theme.AMBER, 10, direction=0, spread=180)
            self.feel("close")
            self.flash.trigger(theme.AMBER, 0.08)

    def _collect_spark(self, s):
        self.spark_count += 1
        value = 2 if self.night > 0.5 else 1     # lanterns are worth more in the dark
        self.bonus += value
        self.chain += 1
        self.best_chain = max(self.best_chain, self.chain)
        if self.chain >= 10:
            self.unlock("spark_trail")
        self._fx("spark", spot=(s[0], s[1]), value=value)
        x, y = FX + s[0], s[1]
        self.particles.burst(x, y, (255, 230, 150), 8, 0.6, colors=[(255, 230, 150), theme.WHITE, theme.CYAN])
        self.floaters.add(x, y - 24, f"+{value}", (255, 236, 170), 16, 0.7, 50)
        sound.spark(self)
        self.feel("spark")

    # ------------------------------------------------------------------ cached backdrops
    @staticmethod
    def _make_outer():
        """Everything outside the field: backdrop, field shadow, and border are baked once."""
        bg = pygame.Surface((WIDTH, HEIGHT))
        Backdrop(colors=(theme.AMBER, theme.VIOLET, theme.BLUE), seed=14, blob_strength=0.18).draw(bg, motion=False)
        draw.shadow(bg, FIELD.inflate(-6, 0), 4, 30, (0, 0), 190)
        return bg

    def _refresh_sky(self):
        tick = int(self.phase * 400)
        if tick == self._sky_tick:
            return
        self._sky_tick = tick
        top = _blend([c[0] for c in SKY], self.phase)
        bot = _blend([c[1] for c in SKY], self.phase)
        strip = self._strip
        n = strip.get_height()
        for y in range(n):
            t = (y / (n - 1)) ** 1.5
            strip.set_at((0, y), tuple(int(top[j] + (bot[j] - top[j]) * t) for j in range(3)))
        pygame.transform.smoothscale(strip, (FW, FH), self.sky)

    def _refresh_tints(self):
        key = int(self.phase * 160)
        if key == self._tint_key:
            return
        self._tint_key = key
        for name, table in (("far", FAR), ("near", NEAR), ("ground", GROUND)):
            col = _blend(table, self.phase)
            s = art.hill_mask(name, FW).copy()
            s.fill((*col, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self._layers[name] = s

    # ------------------------------------------------------------------ drawing
    @property
    def night(self) -> float:
        d = abs(((self.phase - 0.75 + 0.5) % 1.0) - 0.5)
        return clamp(1.0 - d / 0.17)

    def draw_gpu(self, gfx) -> None:
        """The engine window: the drowned colonnade and its interface (``view3d``)."""
        self.view.draw(gfx)

    def draw(self, surf):
        ox, oy = self.shake.offset
        self._refresh_sky()
        self._refresh_tints()
        surf.blit(self.outer, (0, 0))
        surf.set_clip(FIELD)
        night = self.night
        surf.blit(self.sky, (FX, 0))
        self._draw_sky_objects(surf, night)
        self._draw_hills(surf, "far", GROUND_Y - 228, 0.08, ox, oy)
        self._draw_hills(surf, "near", GROUND_Y - 160, 0.22, ox, oy)
        self._draw_gates(surf, ox, oy)
        self._draw_sparks(surf, ox, oy)
        self._draw_hills(surf, "ground", GROUND_Y - 30, 1.0, ox, oy)
        if night > 0.1:
            self._draw_fireflies(surf, night, ox, oy)
        self._draw_moth(surf, ox, oy)
        self.particles.draw(surf, (ox, oy))
        self.floaters.draw(surf, (ox, oy))
        surf.set_clip(None)
        pygame.draw.rect(surf, theme.LINE, FIELD.inflate(2, 0), 1)
        self.flash.draw(surf)
        self._draw_hud(surf)

    def _draw_sky_objects(self, surf, night):
        t = self.time
        if night > 0.04:
            for x, y, ph, sp in self.stars:
                a = night * (0.55 + 0.45 * math.sin(t * sp + ph * 6.28))
                c = int(255 * a)
                if c > 20:
                    surf.fill((c, c, min(255, c + 30)), (FX + int(x), int(y), 2 if ph > 0.8 else 1, 2 if ph > 0.8 else 1))
        # sun by day, moon by night, riding one arc across the sky
        p = self.phase % 1.0
        u = (p % 0.5) / 0.5
        bx = FX + FW * (0.14 + 0.72 * u)
        by = GROUND_Y - 120 - math.sin(u * math.pi) * 400
        if p < 0.5:
            horizon = clamp(1.0 - abs(u - 0.5) * 2.0)
            col = theme.mix((255, 120, 70), (255, 236, 170), clamp(horizon * 2.0))
            draw.glow(surf, (bx, by), 84, col, 0.3)
            draw.circle(surf, col, (bx, by), 26)
            draw.circle(surf, theme.mix(col, theme.WHITE, 0.45), (bx, by), 15)
        else:
            draw.glow(surf, (bx, by), 80, (170, 190, 255), 0.25)
            draw.circle(surf, (232, 236, 255), (bx, by), 22)
            draw.circle(surf, (200, 206, 238), (bx - 7, by - 4), 5)
            draw.circle(surf, (200, 206, 238), (bx + 6, by + 7), 3.5)
        alpha = int(lerp(CLOUD_ALPHA[int(p * 4) % 4], CLOUD_ALPHA[(int(p * 4) + 1) % 4], _ease((p * 4) % 1.0)))
        for x, y, kind, f in self.clouds:
            sprite = art.cloud(kind)
            cx = (x - self.scroll * 0.05 * f - t * 6 * f) % (FW + 260) - 130
            sprite.set_alpha(alpha)
            surf.blit(sprite, (FX + cx, y))

    def _draw_hills(self, surf, name, y, factor, ox, oy):
        layer = self._layers[name]
        off = int(self.scroll * factor) % FW
        surf.blit(layer, (FX - off + ox, y + oy))
        surf.blit(layer, (FX - off + FW + ox, y + oy))
        if name == "ground":
            floor = layer.get_height() + y
            if floor < FH:
                surf.fill(_blend(GROUND, self.phase), (FX, floor + oy, FW, FH - floor + 4))

    def _draw_gates(self, surf, ox, oy):
        body = art.pillar_body()
        cap_up = art.pillar_cap(False)
        cap_dn = art.pillar_cap(True)
        night = self.night
        for g in self.gates:
            if g.x < -CAP_W or g.x > FW + CAP_W:
                continue
            top = g.gy - g.gh / 2
            bot = g.gy + g.gh / 2
            x = FX + g.x + ox
            # at night the stone fades with distance from the lantern; the lit lips stay bright,
            # so the gap itself is always readable
            fade = night * 0.85 * clamp((g.x - MOTH_X - 90) / 220.0)
            body.set_alpha(int(255 * (1.0 - fade)))
            hb = int(top - CAP_H)
            if hb > 0:
                surf.blit(body, (x - PW / 2, oy), (0, body.get_height() - hb, PW, hb))
            surf.blit(cap_dn, (x - CAP_W / 2, top - CAP_H + oy))
            surf.blit(body, (x - PW / 2, bot + CAP_H + oy), (0, 0, PW, GROUND_Y - bot - CAP_H + 10))
            surf.blit(cap_up, (x - CAP_W / 2, bot + oy))
            # warm light spills from the lit lips into the gap; bobbing gates glow cool
            glow = 0.18 + 0.06 * math.sin(self.time * 3 + g.x * 0.02) + 0.14 * fade
            lip = LIP_COOL if g.amp else LIP_WARM
            draw.glow(surf, (x, top - 2 + oy), 52, lip, glow)
            draw.glow(surf, (x, bot + 2 + oy), 52, lip, glow)
            if g.amp:
                self._draw_bob_marks(surf, x, top - CAP_H + oy, bot + CAP_H + oy)
        body.set_alpha(255)

    @staticmethod
    def _draw_bob_marks(surf, x, top_edge, bot_edge):
        """Small up/down arrows on the stone mark a gate that bobs (shape, not just colour)."""
        for y, up in ((top_edge - 20, True), (bot_edge + 20, False)):
            d = -1 if up else 1
            pts = [(x, y - 7 * d), (x - 7, y + 3 * d), (x + 7, y + 3 * d)]
            pygame.draw.polygon(surf, LIP_COOL, pts)

    def _draw_sparks(self, surf, ox, oy):
        sprite = art.spark_sprite(8)
        for sx, sy, ph, _ in self.sparks:
            x, y = FX + sx + ox, sy + oy + math.sin(self.time * 3 + ph) * 4
            draw.glow(surf, (x, y), 22, (255, 220, 120), 0.4 + 0.15 * math.sin(self.time * 5 + ph))
            surf.blit(sprite, sprite.get_rect(center=(round(x), round(y))))

    def _draw_fireflies(self, surf, night, ox, oy):
        t = self.time
        for x, y, ph, sp in self.flies:
            fx = FX + (x + math.sin(t * 0.6 * sp + ph) * 30 - self.scroll * 0.3) % FW + ox
            fy = y + math.sin(t * 0.9 * sp + ph * 2) * 22 + oy
            if (math.sin(t * 2.0 * sp + ph) > -0.2):
                draw.glow(surf, (fx, fy), 16, (200, 255, 150), 0.55 * night)

    def _draw_moth(self, surf, ox, oy):
        x, y = FX + MOTH_X + ox, self.my + oy
        draw.glow(surf, (x, y + 6), 52, (255, 170, 80), 0.3 + 0.08 * math.sin(self.time * 6) + 0.15 * self.flap_pop)
        frame = art.moth_frame(int(self.wing) % art.FRAMES)
        scale = 1.3 + 0.1 * self.flap_pop
        img = pygame.transform.rotozoom(frame, self.angle, scale)
        surf.blit(img, img.get_rect(center=(round(x), round(y))))

    def _draw_hud(self, surf):
        self.draw_side_panels(surf, FIELD, [("Gates", self.gate_count), ("Bonus", f"+{self.bonus}")])
        self.draw_score(surf, center=(FX + FW // 2, 78), size=56)
        self._draw_wind(surf)
        if not self.started:
            self.draw_prompt(surf, "Tap, click or press Space", 560)
            draw_text(surf, "Each gate scores 10. Sparks and close calls add a bonus.", (FX + FW // 2, 596), 13,
                      theme.TEXT_DIM, anchor="center")

    def _draw_wind(self, surf):
        """Streaks and a label while the wind blows; a fainter version during the warning second."""
        if self.wind_state == "calm" or self.dead:
            return
        gusting = self.wind_state == "gust"
        up = self.wind_dir < 0
        label = ("Updraft" if up else "Downdraft") + ("" if gusting else " soon")
        w = text_width(label, 14) + 56
        tile = hud.tile(surf, pygame.Rect(FX + FW // 2 - w // 2, 124, w, 30))
        icons.draw_icon(surf, "up" if up else "down", (tile.x + 22, tile.centery), 14, theme.TEXT)
        draw_text(surf, label, (tile.x + 38, tile.centery), 14, theme.TEXT if gusting else theme.TEXT_DIM,
                  anchor="midleft")
        if self.reduced_motion:
            return
        a = 1.0 if gusting else 0.45
        col = theme.mix(theme.BG, (210, 226, 255), a * 0.5)
        for k in range(9):
            sx = FX + 30 + (k * 53) % (FW - 60)
            span = 120 + (k % 3) * 40
            y = (k * 131 + self.time * (-420 if up else 420)) % (FH + span) - span
            pygame.draw.line(surf, col, (sx, y), (sx, y + span * 0.5), 1)

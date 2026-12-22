"""Dune Runner gameplay: an endless desert dash with a day/night cycle and secret codes.

Rules of the road: spires and cacti are jumped, high drones (blue) are ducked, low
skimmers (amber) are jumped. After about a minute and a half the run adds a second
kind of pressure: drone pairs, tight cactus pairs and sinkholes that need a full
held jump, on top of a speed that keeps creeping up.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp, in_out_sine, lerp
from ...gfx import draw, icons, theme
from ...gfx.text import draw_text, draw_vtext, measure, text_width
from ...ui import hud
from ..base import GameScene
from . import art

GROUND_Y = 560
FOX_X = 250
GRAVITY = 2700.0
JUMP_V = -880.0
ZONE_Y = 430                   # mouse / touch: below this line means "duck", above means "jump"
DAY_LENGTH = 110.0

JUMP_BUFFER = 0.12             # a press this soon before landing still jumps
COYOTE = 0.08                  # grace time to jump after running off into a sinkhole
HINT_RUNS = 3                  # how many runs show the "what to do" captions

KMH = 0.036                    # km/h per px/s: the remake's world is 100 px to the metre, so 1140 px/s is 41 km/h
STAND_W, STAND_H = 44, 68
DUCK_W, DUCK_H = 54, 32        # longer in front only: ducking never catches what is already behind the fox

# sky keyframes (top, bottom) at phase 0, .25, .5, .75 = dawn, day, dusk, night
SKY = [((70, 60, 130), (255, 170, 140)), ((40, 96, 176), (255, 214, 150)),
       ((56, 40, 112), (255, 120, 90)), ((6, 8, 28), (36, 30, 74))]
FAR = [(150, 110, 150), (206, 150, 120), (120, 70, 120), (24, 26, 62)]
MID = [(120, 80, 130), (186, 120, 92), (88, 48, 100), (16, 18, 44)]
SAND = [(214, 156, 124), (236, 188, 120), (176, 104, 104), (44, 46, 92)]

CODES = {"IMMORTAL": "immortal", "NIGHTFALL": "nightfall", "AUTOPILOT": "autopilot", "TURBO": "turbo"}
CHEAT_INFO = {
    "immortal": ("Immortal", theme.CYAN, "heart", "No more crashes"),
    "nightfall": ("Nightfall", theme.VIOLET, "sparkle", "Day and night swap"),
    "autopilot": ("Autopilot", theme.GREEN, "play", "The fox runs itself"),
    "turbo": ("Turbo", theme.AMBER, "bolt", "Extra speed"),
}


def _ease(f):
    return f * f * (3 - 2 * f)


def _blend(table, phase):
    k = (phase % 1.0) * 4
    i = int(k) % 4
    f = _ease(k - int(k))
    a, b = table[i], table[(i + 1) % 4]
    return tuple(int(a[j] + (b[j] - a[j]) * f) for j in range(3))


TIMES = ("Dawn", "Midday", "Dusk", "Night")      # the sky's keyframes, in order (phase 0, .25, .5, .75)
END_TITLES = {"pit": "Swallowed", "drone_mid": "Zapped", "drone_low": "Zapped"}   # else "Wiped out"


def time_name(phase: float) -> str:
    """The time of day nearest the sky's phase: Dawn, Midday, Dusk or Night."""
    return TIMES[int((phase % 1.0) * 4 + 0.5) % 4]


HINTS = {
    "drone_mid": "Duck under blue drones (hold Down)",
    "drone_low": "Jump over amber skimmers",
    "pit": "Hold jump to leap the sinkhole",
}


# What a ground obstacle hits with: boxes (left, right, bottom, top) in pixels from its left edge and up from the
# sand, for each point of rock and for the cactus's trunk and arms. They sit inside both the classic sprite and the
# 3D model, so the air between and beside the points never counts.
SHAPES = {
    "spire_s": ((11, 31, 0, 28), (15, 26, 28, 50)),
    "spire_t": ((14, 34, 0, 52), (17, 30, 52, 83)),
    "spire_2": ((16, 36, 0, 24), (21, 31, 24, 44), (54, 76, 0, 40), (61, 74, 40, 59)),
    "spire_3": ((16, 36, 0, 24), (21, 31, 24, 40), (53, 77, 0, 36), (60, 72, 36, 51),
                (94, 114, 0, 24), (100, 111, 24, 40)),
    "cactus_s": ((10, 26, 0, 61),),
    "cactus_a": ((24, 40, 0, 81), (10, 24, 42, 66), (40, 54, 38, 58)),
}


class Obstacle:
    """A ground obstacle (spire / cactus), a sinkhole, or a flying drone. ``phase`` is where a drone's bob starts."""

    __slots__ = ("kind", "x", "y", "w", "h", "hit", "passed", "phase", "whooshed")

    def __init__(self, kind: str, x: float, width: float = 0.0, phase: float = 0.0):
        self.kind = kind
        self.x = x
        self.passed = False
        self.whooshed = False
        self.phase = phase
        if kind == "pit":
            self.w, self.h = int(width) // 16 * 16, 84
            self.y = GROUND_Y - 2
            self.hit = (0, 0, self.w, 0)
        elif kind.startswith("drone"):
            self.w, self.h = art.DRONE_W, art.DRONE_H
            self.y = GROUND_Y - (96 if kind == "drone_mid" else 56)
            self.hit = (16, 26, 62, 22)                  # offset x, offset y, width, height inside the sprite
        else:
            spec = art.OBSTACLES[kind]
            self.w, self.h = spec["w"] + 8, spec["h"] + 8
            self.y = GROUND_Y - spec["h"] - 4
            il, ir, it = spec["inset"]
            w, h = spec["w"], spec["h"]
            self.hit = (4 + w * il, 4 + h * it, w * (1 - il - ir), h * (1 - it))

    @property
    def flyer(self) -> bool:
        return self.kind.startswith("drone")

    def rect(self) -> pygame.Rect:
        """The box around everything it hits with."""
        bob = math.sin(self.phase) * 4 if self.flyer else 0
        ox, oy, w, h = self.hit
        return pygame.Rect(int(self.x + ox), int(self.y + oy + bob), int(w), int(h))

    def rects(self) -> list[pygame.Rect]:
        """The boxes it hits with: a drone's hull, or each part of a rock or a cactus (``SHAPES``)."""
        if self.kind not in SHAPES:
            return [self.rect()]
        x = int(self.x)
        return [pygame.Rect(x + a, GROUND_Y - top, b - a, top - low) for a, b, low, top in SHAPES[self.kind]]

    def hits(self, box: pygame.Rect) -> bool:
        return box.collidelist(self.rects()) >= 0


class DuneRunner(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.started = False
        self.dead = False
        self.t = 0.0
        self.dist = 0.0
        self.speed = 150.0             # the trot of the start screen, so a run starts the same however long it waits
        self.fy = GROUND_Y
        self.vy = 0.0
        self.on_ground = True
        self.ducking = False
        self.jump_age = 0.0
        self.run_clock = 0.0
        self.dust_t = 0.0
        self.obstacles: list[Obstacle] = []
        self.cooldown = 0.0
        self.plan: list[tuple[str, float | None]] = []   # upcoming obstacles: (kind, edge gap in seconds or None)
        self.last_flyer = False
        # The course has its own random numbers, seeded again for each obstacle: a daily challenge is the same for
        # everyone, whatever they do and however fast their machine draws.
        self.course_seed = random.getrandbits(48)
        self.course = random.Random(self.course_seed)
        self.course_t, self.course_v = 0.0, self.speed  # when and how fast the next obstacle is due (``_advance``)
        self.course_over = 0.0
        self.spawned = 0
        self.jump_buf = 0.0           # time left on a buffered jump press
        self.pit_t = 0.0              # time spent over a sinkhole while still on the ground
        self.pit_death = False
        self.hint_msg = ""
        self.hint_kind = ""            # what the hint is about (the engine window shows its key)
        self.crash_kind = ""           # what ended the run
        self.hint_left = 0.0
        self.hinted: set[str] = set()
        self.dodged = 0
        self.jumps = 0
        self.top_speed = 0.0
        self.milestone = 0
        self.phase = 0.1
        self.phase_offset = 0.0
        self.cheats = {k: False for k in CHEAT_INFO}
        self.cheated = False
        self.code_buf = ""
        self.code_t = -99.0
        self.press_zone = None
        self.press_start = (0, 0, 0.0)
        self.swipe_t = 0.0
        self.shooting: list[list] = []
        self.shoot_cd = 4.0
        self.hint_t = 0.0
        self.shield = 0.0
        rnd = random.Random(12)
        self.stars = [(rnd.uniform(0, WIDTH), rnd.uniform(0, GROUND_Y - 150), rnd.random(), rnd.uniform(1.5, 4.0))
                      for _ in range(110)]
        self.clouds = [(rnd.uniform(0, WIDTH + 400), rnd.uniform(70, 300), rnd.randrange(3), rnd.uniform(0.3, 1.0))
                       for _ in range(6)]
        self.sky = pygame.Surface((WIDTH, GROUND_Y + 8))
        self._strip = pygame.Surface((1, 72))
        self._sky_tick = None
        self._tint_tick = None
        self._layers: dict[str, pygame.Surface] = {}
        self.dust_col = (226, 176, 120)
        self._refresh_sky()
        self._refresh_tints()
        self.app.audio.warm("jump", "land", "hit", "coin", "powerup")
        from . import sound

        for name, spec in sound.SHOTS.items():
            self.app.audio.define(name, **spec)
        self.app.audio.warm(*sound.SHOTS, "whoosh")
        self._loops = sound.loops()                 # wind, the desert's air, crickets and rotors, always playing
        for key, make in self._loops.items():
            self.app.audio.warm_loop(key, make)
        self.step_beat = 0                           # footfalls heard so far (two to a stride)
        self.was_ducking = False
        self.view = None                    # the engine window's 3D desert (view3d)
        self.view_size = (WIDTH, HEIGHT)    # pointer coordinates: the classic frame or UI pixels
        host = getattr(app, "engine", None)
        if host is not None:
            from .view3d import DuneView

            self.native = True
            self.toast_corner = True        # trophy notices bottom-left, clear of the distance and the card
            self.view_size = host.gfx.ui_size
            self.view = DuneView(host, self)
            # dust and bursts happen in the 3D world instead (the 2D particles never draw the game's numbers)
            self.particles.limit = 0

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

    def draw_gpu(self, gfx) -> None:
        """The engine window: the 3D desert and its HUD (``view3d``)."""
        self.view_size = gfx.ui_size
        self.view.draw(gfx)

    # ------------------------------------------------------------------ difficulty
    @property
    def target_speed(self) -> float:
        return self._pace(self.t)

    def _pace(self, t: float) -> float:
        """The speed the run settles towards ``t`` seconds in."""
        # a fast early climb that levels off, then a slow creep so the pace never fully stops rising. It starts at
        # a real run: the slower the fox, the longer it is over a rock, so a crawl makes the jumps harder, not easier
        v = 420.0 + 560.0 * (1.0 - math.exp(-t / 75.0)) + min(160.0, max(0.0, t - 120.0) * 0.8)
        return v * (1.35 if self.cheats["turbo"] else 1.0)

    def _late(self) -> float:
        """0..1 over the minute and a half after the first minute: how hard the second axis leans."""
        return clamp((self.course_t - 60.0) / 180.0)

    def _advance(self, dist: float) -> None:
        """Move the course's own clock on to where the next obstacle is due, ``dist`` px on. It runs in fixed small
        steps, so the course never depends on how fast this machine draws; the run keeps within a frame of it."""
        dt = 1 / 120
        left = dist - self.course_over
        while left > 0:
            self.course_v = damp(self.course_v, self._pace(self.course_t), 1.2, dt)
            self.course_t += dt
            left -= self.course_v * dt
        self.course_over = -left

    def _pick_kind(self) -> str:
        t = self.course_t
        kinds = ["spire_s", "cactus_s"]
        if t > 12:                                # tall ones once there is some speed to clear them with
            kinds += ["spire_t", "cactus_a"]
        if t > 20:
            kinds += ["spire_2", "spire_t", "cactus_a"]
        if t > 32:
            kinds += ["spire_3", "spire_2"]
        rnd = self.course
        if t > 100 and rnd.random() < 0.12 + 0.1 * self._late():
            return "pit"
        if t > 16 and not self.last_flyer and rnd.random() < min(0.36, 0.14 + (t - 16) * 0.006):
            return rnd.choice(("drone_mid", "drone_low"))
        return rnd.choice(kinds)

    def _refill_plan(self):
        """Queue the next obstacle, or, deeper into a run, a short pattern that asks for a quick follow-up."""
        t = self.course_t
        if t > 60 and self.course.random() < clamp((t - 60) / 120.0) * 0.6:
            # double hops: land between the two and jump again (the jump buffer is what makes these fair)
            hop = 0.62 - 0.1 * self._late()
            options = [[("cactus_a", None), ("cactus_a", hop)], [("spire_t", None), ("spire_s", hop)]]
            if t > 90:
                options += [[("drone_mid", None), ("drone_low", 0.5)], [("drone_low", None), ("drone_mid", 0.8)]]
            if t > 130:
                options += [[("pit", None), ("spire_s", 0.55)],
                            [("cactus_s", None), ("spire_s", 0.62), ("cactus_s", 0.62)]]
            self.plan.extend(self.course.choice(options))
            return
        self.plan.append((self._pick_kind(), None))

    def _delay_dist(self, prev: Obstacle, nxt: str, edge_s: float) -> float:
        """Spawn distance that makes ``nxt`` reach the fox ``edge_s`` seconds after ``prev`` has passed."""
        v = max(self.course_v, 300.0)
        run = WIDTH + 60 - FOX_X
        va = v + (150.0 if prev.flyer else 0.0)
        vb = v + (150.0 if nxt.startswith("drone") else 0.0)
        tau = edge_s + prev.w / va - run / vb + run / va
        return max(prev.w + 30.0, tau * v)

    def _spawn(self):
        self.spawned += 1
        self.course.seed(self.course_seed + self.spawned)
        if abs(self.course_t - self.t) > 0.5:      # the run's clock was moved, or Turbo changed the pace
            self.course_t, self.course_v, self.course_over = self.t, self.speed, 0.0
        if not self.plan:
            self._refill_plan()
        kind, _ = self.plan.pop(0)
        v = max(self.course_v, 300.0)
        width = 0.0
        if kind == "pit":
            # wide enough to matter; a held jump flies about 0.65 s of travel, so the sweet spot narrows late
            late = self._late()
            width = max(180.0, v * self.course.uniform(0.36 + 0.08 * late, 0.46 + 0.12 * late))
        late_by = min(0.0, self.cooldown)          # it was due part of a frame ago: the pace keeps to the course
        prev = Obstacle(kind, WIDTH + 60 + late_by, width, self.course.uniform(0, 6.28))
        self.obstacles.append(prev)
        self.last_flyer = prev.flyer
        if not self.plan:
            self._refill_plan()
        nxt, edge = self.plan[0]
        if edge is not None:
            gap = self._delay_dist(prev, nxt, edge)
            self.cooldown = late_by + gap
            self._advance(gap)
            return
        late = self._late()
        ease = lerp(1.35, 1.0, clamp(self.course_t / 60.0))
        gap = v * self.course.uniform(1.0 - 0.3 * late, 1.5 - 0.5 * late) * ease + 60
        if nxt.startswith("drone"):
            # drones fly faster than the ground scrolls, so leave extra room before them
            gap += (WIDTH + 60 - FOX_X) * 150.0 / (v + 150.0)
        # never closer than half a second between one obstacle and the next
        gap = max(gap, self._delay_dist(prev, nxt, 0.5))
        self.cooldown = late_by + gap
        self._advance(gap)

    # ------------------------------------------------------------------ secret codes
    def handle(self, e):
        if e.type != pygame.KEYDOWN or self.over or not (pygame.K_a <= e.key <= pygame.K_z):
            return
        ch = chr(e.key).upper()
        if self.time - self.code_t > 2.2:
            self.code_buf = ""
        self.code_t = self.time
        self.code_buf = (self.code_buf + ch)[-12:]
        # P is also the pause key: swallow it while it is part of a code being typed
        if ch == "P" and any(self.code_buf.endswith(w[:n]) for w in CODES for n in range(2, len(w))
                             if w[n - 1] == "P"):
            self.input.pressed_keys.discard(pygame.K_p)
        for word, name in CODES.items():
            if self.code_buf.endswith(word):
                self.code_buf = ""
                self._toggle_cheat(name)
                break

    def _toggle_cheat(self, name: str):
        on = not self.cheats[name]
        self.cheats[name] = on
        label, color, _, blurb = CHEAT_INFO[name]
        if name == "nightfall":
            self.phase_offset_target = getattr(self, "phase_offset_target", 0.0) + 0.5
            self.tweens.to(self, "phase_offset", self.phase_offset_target, 1.6, in_out_sine)
        self.unlock("secret_word")
        if on and name in ("immortal", "autopilot"):
            self.cheated = True
        state = "" if name == "nightfall" else (" on" if on else " off")
        if self.view is None:                         # the engine window's HUD shows a banner instead
            self.floaters.add(WIDTH / 2, 170, f"{label}{state}", color, 26, 1.9, 24)
            self.floaters.add(WIDTH / 2, 206, blurb if on or name == "nightfall" else "Back to normal",
                              theme.TEXT_DIM, 14, 1.9, 24)
        self._fx("code", name=name, on=on)
        self.flash.trigger(color, 0.25)
        self.app.audio.play("powerup" if on else "toggle", 0.7)
        if name == "immortal":
            self.shield = 1.0 if on else 0.0

    # ------------------------------------------------------------------ input
    def _read_input(self):
        """Returns (jump_pressed, jump_held, duck_held) from keyboard, pointer and the autopilot."""
        inp = self.input
        jump = inp.pressed("up") or inp.pressed("action") or inp.pressed("confirm")
        held = inp.held("up") or inp.held("action") or inp.held("confirm")
        duck = inp.held("down")
        mx, my = inp.mouse_pos
        my *= HEIGHT / self.view_size[1]                # the engine window reports UI pixels: back to the frame
        if inp.clicked(1):
            self.press_zone = "duck" if my >= ZONE_Y else "jump"
            self.press_start = (mx, my, self.time)
            if self.press_zone == "jump":
                jump = True
        if self.press_zone and not inp.mouse_down(1):
            self.press_zone = None
        if self.press_zone == "jump":
            held = True
            sx, sy, st = self.press_start
            if my - sy > 56 and self.time - st < 0.35:      # swipe down: duck / slam
                self.swipe_t = 0.45
                self.press_zone = None
        elif self.press_zone == "duck":
            duck = True
        if self.swipe_t > 0:
            duck = True
        if self.cheats["autopilot"]:
            return self._autopilot(jump, held, duck)
        return jump, held, duck

    def _autopilot(self, jump, held, duck):
        v = max(self.speed, 200.0)
        ahead = [o for o in self.obstacles if o.x + o.w >= FOX_X - 40]
        ahead.sort(key=lambda o: o.x)
        if not ahead:
            return jump, held or not self.on_ground, duck
        o = ahead[0]
        vr = v + (150.0 if o.flyer else 0.0)
        if o.kind == "drone_mid":
            if o.x - (FOX_X + 30) < vr * 0.26:
                duck = True
        elif o.kind == "pit":
            # take off in the middle of the safe window (a held jump flies about 0.65 s)
            if self.on_ground and 0 < o.x - FOX_X <= v * max(0.0, (0.65 - o.w / v) / 2):
                jump = True
        else:
            # jump for the middle of a tight group, so one jump clears the lot
            end = o.x + o.w
            for n in ahead[1:]:
                if n.flyer != o.flyer or n.kind in ("pit", "drone_mid") or n.x - end > v * 0.2:
                    break
                end = n.x + n.w
            centre = (o.x + end) / 2 - FOX_X
            if self.on_ground and 0 < centre <= vr * 0.33:
                jump = True
        return jump, held or not self.on_ground, duck

    # ------------------------------------------------------------------ actions
    def _fx(self, kind: str, **kw) -> None:
        """Tell the 3D view about a moment worth showing (jump, land, duck, clear, milestone, crash)."""
        if self.view is not None:
            self.view.fx(kind, **kw)

    def _sounds(self) -> None:
        """The continuous sounds: wind crossfaded by speed, the desert's air by day and crickets by night, and the
        rotor of the nearest drone of each kind, louder and panned as it passes."""
        from . import sound

        a = self.app.audio
        sp = clamp((self.speed - 150.0) / 990.0)
        level = (0.06 + 0.34 * sp) if self.started else 0.04
        for i, w in sound.wind_mix(sp):
            key = f"dr_wind{i}"
            a.loop(key, self._loops[key], level * w)
        night = self.night
        a.loop("dr_breeze", self._loops["dr_breeze"], 0.16 * (1.0 - 0.7 * night))
        a.loop("dr_crickets", self._loops["dr_crickets"], 0.22 * night)
        for key, kind in (("dr_rotor", "drone_mid"), ("dr_skimmer", "drone_low")):
            xs = [(o.x + o.hit[0] + o.hit[2] / 2 - FOX_X) / 100.0 for o in self.obstacles if o.kind == kind]
            if xs:
                x = min(xs, key=abs)
                a.loop(key, self._loops[key], 0.32 * clamp(1.0 - abs(x) / 12.0), clamp(x / 7.0, -1.0, 1.0))

    def _footfalls(self) -> None:
        """Soft thuds in the sand, two to a stride (a quick patter when ducking), alternating in pitch."""
        beat = int(self.run_clock / (2.0 if self.ducking else 3.0))
        if beat == self.step_beat:
            return
        self.step_beat = beat
        if not (self.on_ground and self.started and not self.dead):
            return
        sp = clamp((self.speed - 150.0) / 990.0)
        if self.ducking:
            self.app.audio.play("dr_step", 0.1, pitch=1.15 if beat % 2 else 1.08)
        else:
            self.app.audio.play("dr_step", 0.16 + 0.14 * sp, pitch=1.0 if beat % 2 else 0.92)

    def _jump(self):
        self.input.rumble(0.0, 0.18, 50)
        self._fx("jump")
        self.on_ground = False
        self.vy = JUMP_V
        self.jump_age = 0.0
        self.ducking = False
        self.jumps += 1
        self.app.audio.play("jump", 0.4, pitch=random.uniform(0.95, 1.05))
        self.particles.emit(FOX_X - 10, GROUND_Y, 7, self.dust_col, speed=(30, 140), angle=(180, 330), life=(0.3, 0.6),
                            size=(3, 6), drag=2.5)

    def _pit_below(self) -> Obstacle | None:
        """The sinkhole under the fox, if any (its last few pixels at either side still hold)."""
        return next((o for o in self.obstacles if o.kind == "pit" and o.x + 4 < FOX_X < o.x + o.w - 4), None)

    def _land(self, missed: bool = False):
        """Touch down: on the sand, or (``missed``) where a sinkhole has taken it, with nothing to land on."""
        impact = clamp(self.vy / 1400.0)                 # how hard: a full jump lands at about 900 px/s
        self.on_ground = True
        self.fy = GROUND_Y
        self.vy = 0.0
        if missed:
            return
        self.app.audio.play("dr_thump", 0.2 + 0.4 * impact)
        self.input.rumble(0.15 + 0.45 * impact, 0.15, 80)
        self._fx("land", impact=impact)
        self.app.audio.play("land", 0.3, cooldown=0.05)
        self.particles.emit(FOX_X, GROUND_Y, 8, self.dust_col, speed=(40, 160), angle=(190, 350), life=(0.3, 0.6),
                            size=(3, 6), drag=2.5)

    def _crash(self, o: Obstacle):
        self.dead = True
        self.crash_kind = o.kind
        self.pit_death = o.kind == "pit"
        if self.pit_death:
            self.app.audio.play("dr_sand", 0.6)
            self.input.rumble(0.5, 0.3, 600)
        else:
            self.input.rumble(0.8, 1.0, 320)
        self._fx("crash", what=o.kind)
        self.hitstop(0.1)
        self.shake.add(0.6)
        self.flash.trigger(theme.RED, 0.3)
        x, y = FOX_X, self.fy - 30
        self.particles.burst(x, y, theme.ORANGE, 24, 1.1, colors=[theme.ORANGE, theme.WHITE, theme.AMBER, theme.CYAN])
        self.particles.emit(x, y, 6, self.dust_col, speed=(60, 240), life=(0.5, 1.0), size=(4, 8), drag=2.0,
                            gravity=300)
        self.app.audio.play("hit", 0.9)
        self.app.audio.play("hurt", 0.5)
        mins, secs = divmod(int(self.t), 60)
        stats = [("Time", f"{mins}:{secs:02d}"), ("Reached", f"{time_name(self.sky_phase)}, day {self.day}"),
                 ("Top speed", f"{self.top_speed * KMH:.0f} km/h"), ("Dodged", self.dodged), ("Jumps", self.jumps)]
        cause = {"pit": "You fell into a sinkhole. Hold jump to clear them.",
                 "drone_low": "Skimmers can't be ducked: jump them.",
                 "drone_mid": "Blue drones fly high: duck under them."}.get(o.kind, "")
        title = END_TITLES.get(o.kind, "Wiped out")
        delay = 0.9 if self.view is None else 1.8         # the engine window lets the tumble play out first
        if self.cheated:
            self.game_over(self.score, title=title, subtitle="Cheats were used, so this run is not saved", stats=stats,
                           submit=False, delay=delay)
        else:
            self.game_over(self.score, title=title, subtitle=cause, stats=stats, delay=delay)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.phase += dt / DAY_LENGTH
        self.hint_t += dt
        self.shield = damp(self.shield, 1.0 if self.cheats["immortal"] else 0.0, 8, dt)
        self._shooting_stars(dt)
        self._sounds()                                    # held through the crash's freeze-frame, not cut
        if self.frozen:
            return
        goal = 0.0 if self.dead else (self.target_speed if self.started else 150.0)
        self.speed = damp(self.speed, goal, 1.2 if not self.dead else 5.0, dt)
        self.dist += self.speed * dt
        self.top_speed = max(self.top_speed, self.speed)
        self.swipe_t = max(0.0, self.swipe_t - dt)
        if self.dead:
            self._slide(dt)
            return

        jump, held, duck = self._read_input()
        if jump:
            self.jump_buf = JUMP_BUFFER
        if not self.started:
            if jump or self.input.any_pressed():
                self.started = True
                self.cooldown = max(self.speed, 300.0) * 1.9
                self._advance(self.cooldown)
        else:
            self.t += dt
            self.score = int(self.dist / 34)
            # trophies are for honest runs only: immortal and autopilot switch them off
            if not self.cheated:
                if self.score >= 3000:
                    self.unlock("distance_3000")
                # the natural sky reaches night at phase 0.7, whatever Nightfall did to the view
                if self.t >= 0.6 * DAY_LENGTH:
                    self.unlock("night_run")
            self.cooldown -= self.speed * dt
            if self.cooldown <= 0:
                self._spawn()
        self._milestones()

        # fox physics
        if self.on_ground:
            if self.jump_buf > 0:
                self._jump()
                self.jump_buf = 0.0
            self.ducking = duck and self.on_ground
            if self.ducking and not self.was_ducking and self.started:
                self.app.audio.play("dr_slide", 0.5)
                self.input.rumble(0.1, 0.0, 60)
                self._fx("duck")
            self.was_ducking = self.ducking
        else:
            self.jump_age += dt
            g = GRAVITY
            if self.vy < 0 and not held and self.jump_age > 0.11:
                g *= 2.2                                  # releasing early shortens the hop
            if duck:
                g *= 2.6                                  # slam back down
            self.vy += g * dt
            self.fy += self.vy * dt
            if self.fy >= GROUND_Y:
                missed = self._pit_below() is not None and not self.cheats["immortal"]
                self._land(missed)
                self.ducking = duck
                if missed:                          # down over a sinkhole: no edge to push off, so no grace
                    self.pit_t = COYOTE
                elif self.jump_buf > 0:             # pressed just before touching down: jump straight away
                    self._jump()
                    self.jump_buf = 0.0
        self.jump_buf = max(0.0, self.jump_buf - dt)
        self.hint_left = max(0.0, self.hint_left - dt)
        self.run_clock += dt * (6.0 + self.speed * 0.016)
        self._footfalls()
        if self.on_ground and self.started:
            self.dust_t -= dt
            if self.dust_t <= 0:
                self.dust_t = 0.11 if not self.ducking else 0.05
                self.particles.emit(FOX_X - 24, GROUND_Y, 1, self.dust_col, speed=(20, 70), angle=(190, 250),
                                    life=(0.25, 0.5), size=(2, 4.5), drag=2.0)

        self._obstacles(dt)

    def _slide(self, dt):
        """After a crash the world coasts to a stop and the fox slumps."""
        for o in self.obstacles:
            o.x -= self.speed * dt
        if self.pit_death:
            self.fy = min(GROUND_Y + 46, self.fy + 320 * dt)

    def _shooting_stars(self, dt):
        if self.night > 0.6:
            self.shoot_cd -= dt
            if self.shoot_cd <= 0:
                self.shoot_cd = random.uniform(5, 10)
                x, y = random.uniform(200, WIDTH - 100), random.uniform(40, 220)
                self.shooting.append([x, y, -random.uniform(380, 520), random.uniform(160, 240), 0.7])
        for s in self.shooting:
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[4] -= dt
        self.shooting = [s for s in self.shooting if s[4] > 0]

    def _milestones(self):
        step = self.score // 100
        if step > self.milestone and self.started:
            self.milestone = step
            if self.view is None:                         # the engine window's distance pops instead
                self.floaters.add(FOX_X + 20, self.fy - 110, f"{step * 100}", theme.WHITE, 24, 1.0, 40)
            self.flash.trigger(theme.ORANGE, 0.1)
            self.app.audio.play("coin", 0.5, pitch=1.2)
            self.input.rumble(0.0, 0.2, 60)
            self._fx("milestone", step=step)

    def _fox_rect(self) -> pygame.Rect:
        if self.ducking and self.on_ground:
            return pygame.Rect(FOX_X - STAND_W // 2, int(self.fy) - DUCK_H, DUCK_W, DUCK_H)
        return pygame.Rect(FOX_X - STAND_W // 2, int(self.fy) - STAND_H, STAND_W, STAND_H)

    def _obstacles(self, dt):
        fox = self._fox_rect()
        keep = []
        over_pit = False
        for o in self.obstacles:
            o.x -= (self.speed + (150.0 if o.flyer else 0.0)) * dt
            o.phase += dt * 5
            if o.flyer and not o.whooshed and o.x < FOX_X + 420:
                o.whooshed = True
                self.app.audio.play("whoosh", 0.25, pitch=1.4)
            if o.x + o.w < -30:
                continue
            self._teach(o)
            if not o.passed and o.x + o.w < FOX_X - 30:
                o.passed = True
                self.dodged += 1
                if not self.on_ground and not o.flyer:          # cleared in the air: it rushes by underneath
                    k = round(clamp((self.speed - 300.0) / 840.0) * 4) / 4     # in steps: each pitch made once
                    self.app.audio.play("whoosh", 0.16 + 0.14 * k, pitch=1.1 + 0.2 * k)
                    self._fx("clear", what=o.kind)
                if not self.cheated:
                    self.unlock("first_dodge")
            if (o.kind == "drone_mid" and self.ducking and self.on_ground and not self.cheated
                    and abs(o.x + o.w / 2 - FOX_X) < 30 and not o.hits(fox)):
                self.unlock("drone_duck")
            if o.kind == "pit":
                if self.on_ground and o.x + 4 < FOX_X < o.x + o.w - 4:
                    over_pit = True
            elif self.started and o.hits(fox):
                if self.cheats["immortal"]:
                    if random.random() < 0.3:
                        self.particles.sparks(FOX_X, self.fy - 30, theme.CYAN, 4, direction=0, spread=180)
                else:
                    self._crash(o)
                    return
            keep.append(o)
        self.obstacles = keep
        # a sinkhole only swallows a fox that stays on the ground over it; coyote time lets a late jump count
        self.pit_t = self.pit_t + dt if (over_pit and self.started) else 0.0
        if self.pit_t > COYOTE and not self.cheats["immortal"]:
            self._crash(self._pit_below())

    def _teach(self, o: Obstacle):
        """The first time each drone or sinkhole shows up, say what to do (for the first few runs only)."""
        if o.kind not in HINTS or o.kind in self.hinted or self.cheated or o.x > WIDTH - 120:
            return
        self.hinted.add(o.kind)
        seen = self.data.setdefault("hints", {})
        if seen.get(o.kind, 0) < HINT_RUNS:
            seen[o.kind] = seen.get(o.kind, 0) + 1
            self.save()
            self.hint_msg, self.hint_left, self.hint_kind = HINTS[o.kind], 3.2, o.kind

    # ------------------------------------------------------------------ cached backdrops
    @property
    def day(self) -> int:
        """Which day of the sky it is: the first, until the next dawn (which begins at 0.875 of a day, where
        ``time_name`` turns to Dawn)."""
        return int(self.sky_phase + 0.125) + 1

    @property
    def sky_phase(self) -> float:
        return self.phase + self.phase_offset

    @property
    def night(self) -> float:
        d = abs(((self.sky_phase - 0.75 + 0.5) % 1.0) - 0.5)
        return clamp(1.0 - d / 0.17)

    def _refresh_sky(self):
        tick = int(self.sky_phase * 300)
        if tick == self._sky_tick:
            return
        self._sky_tick = tick
        top = _blend([c[0] for c in SKY], self.sky_phase)
        bot = _blend([c[1] for c in SKY], self.sky_phase)
        n = self._strip.get_height()
        for y in range(n):
            t = (y / (n - 1)) ** 1.6
            self._strip.set_at((0, y), tuple(int(top[j] + (bot[j] - top[j]) * t) for j in range(3)))
        pygame.transform.smoothscale(self._strip, self.sky.get_size(), self.sky)

    def _refresh_tints(self):
        tick = int(self.sky_phase * 120)
        if tick == self._tint_tick:
            return
        self._tint_tick = tick
        p = self.sky_phase
        for name, table in (("far", FAR), ("mid", MID)):
            s = art.dune_mask(name, WIDTH).copy()
            s.fill((*_blend(table, p), 255), special_flags=pygame.BLEND_RGBA_MULT)
            self._layers[name] = s
        sand = _blend(SAND, p)
        g = art.ground_texture(WIDTH, HEIGHT - GROUND_Y + 4).copy()
        g.fill(sand, special_flags=pygame.BLEND_RGB_MULT)
        self._layers["ground"] = g
        self.dust_col = theme.mix(sand, theme.WHITE, 0.15)

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        ox, oy = self.shake.offset
        self._refresh_sky()
        self._refresh_tints()
        surf.blit(self.sky, (0, 0))
        self._draw_sky_objects(surf)
        self._draw_layer(surf, "far", GROUND_Y - 214, 0.04, ox, oy)
        self._draw_layer(surf, "mid", GROUND_Y - 118, 0.14, ox, oy)
        self._draw_ground(surf, ox, oy)
        for o in self.obstacles:
            self._draw_obstacle(surf, o, ox, oy)
        self._draw_fox(surf, ox, oy)
        self._draw_speed_lines(surf)
        self.draw_fx(surf, (ox, oy))
        self._draw_hud(surf)

    def _draw_sky_objects(self, surf):
        t = self.time
        night = self.night
        if night > 0.04:
            for x, y, ph, sp in self.stars:
                c = int(255 * night * (0.55 + 0.45 * math.sin(t * sp + ph * 6.28)))
                if c > 20:
                    big = 2 if ph > 0.85 else 1
                    surf.fill((c, c, min(255, c + 30)), (int(x), int(y), big, big))
        for sx, sy, vx, vy, life in self.shooting:
            k = clamp(life / 0.7)
            c = int(255 * k)
            pygame.draw.line(surf, (c, c, c), (sx, sy), (sx - vx * 0.09, sy - vy * 0.09), 2)
        p = self.sky_phase % 1.0
        u = (p % 0.5) / 0.5
        bx = WIDTH * (0.1 + 0.8 * u)
        by = GROUND_Y - 90 - math.sin(u * math.pi) * 380
        if p < 0.5:
            low = clamp(1.0 - math.sin(u * math.pi) * 1.8)
            col = theme.mix((255, 236, 170), (255, 120, 70), low)
            draw.glow(surf, (bx, by), 170, col, 0.4)
            draw.circle(surf, col, (bx, by), 42)
            draw.circle(surf, theme.mix(col, theme.WHITE, 0.5), (bx, by), 24)
        else:
            draw.glow(surf, (bx, by), 130, (170, 190, 255), 0.3)
            draw.circle(surf, (232, 236, 255), (bx, by), 32)
            for dx, dy, r in ((-10, -6, 7), (9, 10, 5), (11, -11, 3.5)):
                draw.circle(surf, (200, 206, 238), (bx + dx, by + dy), r)
        k = p * 4
        a = int(lerp((210, 255, 200, 40)[int(k) % 4], (210, 255, 200, 40)[(int(k) + 1) % 4], _ease(k % 1.0)))
        for x, y, kind, f in self.clouds:
            sprite = art.cloud_streak(kind)
            cx = (x - self.dist * 0.03 * f - t * 8 * f) % (WIDTH + 400) - 200
            sprite.set_alpha(a)
            surf.blit(sprite, (cx, y))

    def _draw_layer(self, surf, name, y, factor, ox, oy):
        layer = self._layers[name]
        off = int(self.dist * factor) % WIDTH
        surf.blit(layer, (-off + ox, y + oy))
        surf.blit(layer, (WIDTH - off + ox, y + oy))

    def _draw_ground(self, surf, ox, oy):
        layer = self._layers["ground"]
        off = int(self.dist) % WIDTH
        surf.blit(layer, (-off + ox, GROUND_Y - 4 + oy))
        surf.blit(layer, (WIDTH - off + ox, GROUND_Y - 4 + oy))

    def _draw_speed_lines(self, surf):
        if self.speed < 560 or self.dead:
            return
        k = clamp((self.speed - 560) / 500)
        col = theme.mix(_blend(SAND, self.sky_phase), theme.WHITE, 0.35)
        for i in range(5):
            x = (WIDTH - ((self.dist * 1.6 + i * 331) % (WIDTH + 200))) + 60
            y = GROUND_Y + 14 + (i * 37) % 120
            pygame.draw.line(surf, col, (x, y), (x + 40 + 70 * k, y), 2)

    def _draw_obstacle(self, surf, o, ox, oy):
        x, y = o.x + ox, o.y + oy
        if o.kind == "pit":
            surf.blit(art.pit(o.w), (x, y))
            return
        if o.flyer:
            low = o.kind == "drone_low"
            bob = math.sin(o.phase) * 4
            y += bob
            # shadow on the sand: a low skimmer's is darker and sits right under it
            sh = art.shadow(60 if not low else 84)
            surf.blit(sh, sh.get_rect(center=(x + o.w / 2, GROUND_Y + (8 if low else 14))))
            eye = (255, 190, 70) if low else (255, 60, 80)
            draw.glow(surf, (x + 22, y + 37), 26, eye, 0.45 + 0.15 * math.sin(o.phase * 2))
            surf.blit(art.drone(low), (x, y))
            blade = 54 * (0.25 + 0.75 * abs(math.sin(self.time * 38 + o.phase)))
            pygame.draw.ellipse(surf, (214, 224, 255), (x + 48 - blade / 2, y + 10, blade, 5))
            pygame.draw.line(surf, (120, 132, 200), (x + 48, y + 12), (x + 48, y + 24), 2)
            self._draw_verb_mark(surf, x + o.w / 2, y - 14, up=low, color=theme.AMBER if low else theme.CYAN)
            return
        w = o.w - 8
        sh = art.shadow(int(w * 1.3))
        surf.blit(sh, sh.get_rect(center=(x + o.w / 2, GROUND_Y + 2)))
        surf.blit(art.obstacle(o.kind), (x, y))

    @staticmethod
    def _draw_verb_mark(surf, cx, cy, up, color):
        """Two chevrons over a drone: pointing up means jump it, pointing down means duck under it."""
        d = -1 if up else 1
        for k in (0, 11):
            yy = cy + k * d
            pygame.draw.lines(surf, color, False, [(cx - 10, yy - 5 * d), (cx, yy + 4 * d), (cx + 10, yy - 5 * d)], 3)

    def _draw_fox(self, surf, ox, oy):
        ducking = self.ducking and self.on_ground
        x, feet = FOX_X + ox, self.fy + oy
        idx = int(self.run_clock) % art.RUN_FRAMES
        centre_y = feet + art.OUT_H / 2 - art.FOX_FEET * art.FOX_SCALE   # canvas centre with paws on the ground
        if not self.on_ground:
            frame = pygame.transform.rotozoom(art.fox_frame("jump"), clamp(-self.vy * 0.012, -14, 12), 1.0)
            centre_y += 10                                # tucked legs: lower the body towards the hitbox
        else:
            frame = art.fox_frame("duck" if ducking else "run", idx)
        sh = art.shadow(int(70 * clamp(1.0 - (GROUND_Y - self.fy) / 260.0, 0.45, 1.0)))
        surf.blit(sh, sh.get_rect(center=(x, GROUND_Y + 3 + oy)))
        night = self.night
        if night > 0.1:
            draw.glow(surf, (x - 16, feet - 32), 50, (60, 226, 214), 0.25 * night)
        surf.blit(frame, frame.get_rect(center=(round(x), round(centre_y))))
        if self.shield > 0.02:
            r = 58 + 3 * math.sin(self.time * 6)
            c = (x, feet - 32)
            draw.glow(surf, c, int(r * 1.3), theme.CYAN, 0.3 * self.shield)
            draw.circle(surf, (*theme.CYAN, int(150 * self.shield)), c, r, 2)

    def _draw_hud(self, surf):
        self.draw_score(surf, center=(WIDTH // 2, 54), size=46, label="distance")
        self.draw_best(surf, (WIDTH - 32, 32), "topright")
        # speed gauge, top left
        frac = clamp((self.speed - 150) / 900)
        box = pygame.Rect(32, 28, 150, 56)
        hud.tile(surf, box)
        draw_vtext(surf, "SPEED", (box.x + 16, box.y + 18), 10, theme.TEXT_FAINT, anchor="midleft", weight=1.05)
        draw_vtext(surf, f"{self.speed * KMH:.0f}", (box.right - 16, box.y + 18), 14, theme.TEXT, anchor="midright",
                   weight=1.15)
        hud.bar(surf, (box.x + 16, box.y + 38, box.w - 32, 6), frac, color=theme.mix(theme.AMBER, theme.RED, frac))
        # active codes
        chips = [(CHEAT_INFO[k][0], CHEAT_INFO[k][1], CHEAT_INFO[k][2]) for k, on in self.cheats.items()
                 if on and k != "nightfall"]
        if self.cheats["nightfall"]:
            chips.append((CHEAT_INFO["nightfall"][0], CHEAT_INFO["nightfall"][1], CHEAT_INFO["nightfall"][2]))
        x = 32
        for label, color, icon in chips:
            w = measure(label, 12, 1.1) + 46
            r = pygame.Rect(x, 94, w, 28)
            hud.tile(surf, r)
            icons.draw_icon(surf, icon, (r.x + 16, r.centery), 14, color)
            draw_vtext(surf, label, (r.x + 30, r.centery), 12, theme.TEXT, anchor="midleft", weight=1.1)
            x += w + 8
        if self.cheated and not self.dead:
            draw_vtext(surf, "Score won't be saved", (32, 138), 12, theme.AMBER, weight=1.05)
        if self.hint_left > 0 and not self.dead:
            w = text_width(self.hint_msg, 15) + 40
            tile = hud.tile(surf, pygame.Rect(WIDTH // 2 - w // 2, 112, w, 34), alpha=int(228 * clamp(self.hint_left)))
            draw_text(surf, self.hint_msg, tile.center, 15, theme.TEXT, anchor="center",
                      alpha=int(255 * clamp(self.hint_left)))
        # pointer split line, shown only while it matters; the wording lives in the hint row below
        show_zones = self.input.last_device in ("mouse", "touch") and self.hint_t < (60 if not self.started else 10)
        if show_zones:
            for x in range(0, WIDTH, 28):
                pygame.draw.line(surf, theme.TEXT_FAINT, (x, ZONE_Y), (x + 12, ZONE_Y), 1)
        if not self.started:
            self.draw_prompt(surf, "Press Space or tap to run", HEIGHT - 80)
            if self.input.last_device in ("mouse", "touch"):
                hints = [("Tap above", "Jump"), ("Hold below", "Duck")]
            else:
                hints = [("Space", "Jump"), ("Down", "Duck")]
            kw = hud.keycaps_width(hints)
            # the sand is bright, so the hint row sits on a tile to stay readable
            hud.tile(surf, (WIDTH // 2 - kw // 2 - 16, HEIGHT - 52, kw + 32, 32))
            hud.keycaps(surf, hints, ((WIDTH - kw) // 2, HEIGHT - 36))

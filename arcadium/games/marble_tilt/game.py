"""Marble Garden: tilt a floating garden to roll the marble home before the clock runs out.

The rules live here and in ``physics`` and are the same in both windows. The classic window draws itself below; the
engine window's scene (``view3d``) reads the same state and is told of moments through ``_tell``.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import approach, clamp, out_back, out_cubic
from ...gfx import draw, icons, theme
from ...gfx import three as T
from ...gfx.text import draw_text, draw_vtext, fit_vtext
from ...ui import hud
from ..base import GameScene
from . import sound
from .levels import COURSES, WORLDS
from .physics import FALL_PENALTY, GEM_BONUS, R, Marble, centre, ground, touching, way_home
from .view import CHEVRON_PHASES, PALETTES, CourseView, bumper_mesh, gem_mesh, mix

FOV = 38.0
PITCH = -1.0                       # looking down at about 57 degrees
TILT_MAX = math.radians(10.0)
CENTER = (WIDTH // 2, 408)
NCOURSES = len(COURSES)
DRAG_SCALE = 110.0                 # pixels of drag for full tilt
STICK = (1146, 582)                # on-screen stick (touch)
STICK_R = 70
INTRO = 0.95
NEXT_AFTER = 1.5                   # Time Attack: seconds between a course and the next
WIN_FOR, LOSE_FOR = 1.15, 1.0      # seconds from the end of a course to its results
STARS_AT = (0.75, 1.2, 1.65)       # the engine window awards the stars one by one first, and says why a course was lost:
WIN_PANEL, LOSE_PANEL = 4.4, 3.6   # that takes this long,
SKIP_AFTER = 1.0                   # unless a button is pressed after this much of it
BODY = (226, 56, 84)
BODY_DARK = (128, 28, 58)
BODY_LIGHT = (255, 120, 132)
SPOT = (255, 236, 206)
_SPOTS = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
_I3 = T.IDENTITY
# what each moment does to a gamepad: the heavy motor, the light one, milliseconds
RUMBLE = {
    "land": (0.42, 0.12, 90), "wall": (0.3, 0.45, 70), "hedge": (0.34, 0.08, 90), "rim": (0.0, 0.14, 30), "splash": (0.12, 0.2, 110), "bump": (0.5, 0.4, 120),
    "plate": (0.18, 0.6, 170), "gem": (0.0, 0.34, 70), "flag": (0.18, 0.36, 170), "fall": (0.6, 0.2, 360), "beat": (0.24, 0.0, 60), "home": (0.5, 0.5, 460),
    "over": (0.5, 0.25, 500), "locked": (0.0, 0.26, 90),
}
SWING = 3.4                        # how fast the garden has to lean (full leans a second) for its leaves to be heard


def fmt_time(sec):
    sec = max(0.0, sec)
    m, s = divmod(sec, 60.0)
    return f"{int(m)}:{s:04.1f}" if m >= 1 else f"{s:.1f}"


def seconds(sec) -> str:
    """A time with its unit: "38.4 s", or "1:05.2"."""
    return fmt_time(sec) + (" s" if sec < 60 else "")


def in_time(time_left: float, star: float) -> bool:
    """Whether there is still a second star to be had, going by what the clock shows."""
    return round(time_left, 1) >= star


def stars_for(time_left, star, got, total):
    if not in_time(time_left, star):
        return 1
    return 3 if got >= total else 2


def goals(c) -> tuple[str, str, str]:
    """What each of a course's stars is for."""
    n = len(c.gems)
    return "Reach the cup", f"{c.star:g} s left", f"All {n} gems" if n != 1 else "The gem"


def count(n: float, what: str) -> str:
    return f"{n:g} {what}" + ("" if n == 1 else "s")


def features(c) -> str:
    """What is on a course's lawns, in words."""
    there = [name for name, what in (("holes", c.holes), ("bumpers", c.bumper_defs), ("streams", c.ramps), ("speed pads", c.pads), ("checkpoints", c.flags)) if what]
    line = ", ".join(there) or "open lawn and hedges"
    return line[0].upper() + line[1:]


def rodrigues(axis, th):
    ax, ay, az = axis
    c, s = math.cos(th), math.sin(th)
    t = 1 - c
    return (t * ax * ax + c, t * ax * ay - s * az, t * ax * az + s * ay,
            t * ax * ay + s * az, t * ay * ay + c, t * ay * az - s * ax,
            t * ax * az - s * ay, t * ay * az + s * ax, t * az * az + c)


def orthonormal(m):
    """Re-orthogonalise a rotation matrix so repeated small rolls never drift."""
    r0 = T.normalize(m[0:3])
    r2 = T.normalize(T.cross(r0, m[3:6]))
    r1 = T.cross(r2, r0)
    return (*r0, *r1, *r2)


class Button:
    def __init__(self, key, icon, rect, label=""):
        self.key = key
        self.icon = icon
        self.rect = pygame.Rect(rect)
        self.label = label
        self.press = 0.0


class MarbleGarden(GameScene):
    _resume: tuple | None = None       # (app id, course index): lets Retry skip the course select
    _owner = None                      # the scene that set it; a replaced scene must not clear its successor's value

    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.ta = mode == "Time Attack"
        self.screen = "select"
        self.view = None                    # the engine window's 3D scene (view3d)
        self.view_size = (WIDTH, HEIGHT)    # pointer coordinates: the classic frame or UI pixels
        host = getattr(app, "engine", None)
        self.r3d = T.Renderer(light=(0.4, -1.0, 0.5), ambient=0.5, diffuse=0.64)
        self.cam = T.Camera((0, 10, -10), fov=FOV)
        self.gem = gem_mesh()
        self.bumper = bumper_mesh()
        self._views: dict[int, CourseView] = {}
        rnd = random.Random(5)
        self.specks = [(rnd.random() * WIDTH, rnd.random() * HEIGHT, rnd.uniform(5, 18), rnd.choice((1, 2, 2)))
                       for _ in range(30)]
        self.M = _I3
        self.org = (0.0, 0.0, 0.0)
        self.sel = 0
        self.sel_t = 0.0
        self.menu_t = 0.0
        self.toast = ""
        self.toast_t = 0.0
        self.buttons = [Button("restart", "restart", (1232 - 22, 32, 44, 44), "R"),
                        Button("levels", "grid", (1180 - 22, 32, 44, 44), "L")]
        self.drag = None            # [origin, scale]
        self.want = (0.0, 0.0)
        self.orient = _I3
        self.preview = None
        self.preview_idx = -1
        self.ta_idx = 0
        self.ta_ms = 0
        self.ta_gems = 0
        self.ta_falls = 0
        self.ta_total_gems = 0
        self.done: dict | None = None       # how the course that was just finished went
        self.data.setdefault("courses", {})
        self._convert_times()
        if host is not None:
            from .view3d import GardenView

            self.native = True
            self.view_size = host.gfx.ui_size
            self.view = GardenView(host, self)
            self.particles.limit = 0        # sparks, leaves and petals are in the 3D scene instead
        self.sel = min(NCOURSES - 1, int(self.data.get("last", 0)))
        if self.sel > 0 and not self._unlocked(self.sel):
            self.sel = max(i for i in range(NCOURSES) if self._unlocked(i))
        self._make_sounds()
        res = MarbleGarden._resume
        if self.ta:
            self.load_course(0)
        elif res and res[0] == id(self.app) and 0 <= res[1] < NCOURSES:
            self.load_course(res[1])
        else:
            self._enter_select()

    # ------------------------------------------------------------------ the engine window
    def draw_gpu(self, gfx) -> None:
        """The engine window: the garden and the HUD, or the course select (``view3d``)."""
        self.view_size = gfx.ui_size
        self.view.draw(gfx)

    def _tell(self, kind: str, **kw) -> bool:
        """Let the engine window's scene react to a moment; False in the classic window, which shows its own."""
        if self.view is None:
            return False
        self.view.event(kind, **kw)
        return True

    # ------------------------------------------------------------------ setup helpers
    def _make_sounds(self) -> None:
        a = self.audio
        for name, recipe in sound.SHOTS.items():
            a.define(name, recipe)
        a.warm(*sound.SOON)
        self._loops = sound.loops()
        first = (sound.air(self.garden()), "mt_roll_lawn", "mt_hum")
        a.prepare_loops({k: self._loops[k] for k in sorted(self._loops, key=lambda k: k not in first)})      # what is heard first, first
        self._ear = random.Random(random.random())      # what is heard has a chance of its own
        self._air: dict[str, float] = {}                # how loud each garden is just now
        self._under: dict[str, float] = {}              # how much of the marble is on each kind of ground
        self._far_t = self._ear.uniform(5.0, 9.0)
        self._soon: list = []                           # sounds on their way: [seconds, name, volume, pitch, pan]
        self._up = None                                 # the course that has come up through the clouds
        self._quiet()

    def _quiet(self) -> None:
        """A new start: nothing has moved yet."""
        self._on = "stone"                              # what the marble was on
        self._leant = (0.0, 0.0)
        self._leaf = 2.0                                # how far it rolls until the next dry leaf
        self._rails: list = []                          # which way each toadstool was going

    def garden(self) -> str:
        """The garden that is up: the course's, or the one looked at in the course select."""
        return WORLDS[COURSES[self.sel if self.screen == "select" else self.idx].world].lower()

    # ------------------------------------------------------------------ what moments sound and feel like
    def feel(self, kind: str, k: float = 1.0) -> None:
        """Shake the gamepad for a moment, ``k`` as hard as it can be."""
        low, high, ms = RUMBLE[kind]
        self.input.rumble(low * k, high * k, ms)

    def hear(self, name: str, volume: float, pitch: float = 1.0, x: float | None = None, after: float = 0.0, cooldown: float = 0.0) -> None:
        """Play a sound, now or ``after`` some seconds, from where ``x`` (cells from the left) is on the board."""
        pan = 0.0 if x is None else self._pan(x)
        if after > 0.0:
            self._soon.append([after, name, volume, pitch, pan])
        else:
            self.audio.play(name, volume, pitch=pitch, pan=pan, cooldown=cooldown)

    def _pan(self, x: float) -> float:
        return clamp(x / self.course.w * 2.0 - 1.0, -1.0, 1.0) * 0.5

    def _sounds(self, dt: float) -> None:
        """What goes on and on: the garden, the marble, a stream. Then something far off now and then, and whatever was
        on its way."""
        a = self.audio
        place = self.garden()
        self._air.setdefault(place, 0.0)
        for name, level in list(self._air.items()):
            here = name == place
            level = self._air[name] = approach(level, 1.0 if here else 0.0, dt * (0.8 if here else 1.2))
            if level > 0.0:
                a.loop(sound.air(name), self._loops[sound.air(name)], sound.BED_LEVEL[name] * level)
            elif not here:
                del self._air[name]
        if self.screen == "play" and (self.view is None or self.view.loaded):
            self._marble_sounds(dt, place)
        self._far_t -= dt
        if self._far_t <= 0.0:
            what, least, most = sound.FAR[place]
            self._far_t = self._ear.uniform(least, most)
            name, volume = self._ear.choice(what)
            a.play(name, volume, pitch=self._ear.uniform(0.95, 1.05), pan=self._ear.uniform(-0.8, 0.8))
            self._tell("heard", what=name)
        for it in self._soon:
            it[0] -= dt
        for _t, name, volume, pitch, pan in [it for it in self._soon if it[0] <= 0.0]:
            a.play(name, volume, pitch=pitch, pan=pan)
        self._soon = [it for it in self._soon if it[0] > 0.0]

    def _marble_sounds(self, dt: float, place: str) -> None:
        """The marble on whatever it rolls over, the stream it is near, and the garden as it is swung about."""
        a, c, mb = self.audio, self.course, self.marble
        rolls = mb.state == "play" and self.drop_y <= 0
        speed = math.hypot(mb.vx, mb.vz) if rolls else 0.0
        k, pan = sound.pace(speed), self._pan(mb.x)
        on = ground(c, mb.x, mb.z)
        if rolls and on != self._on:
            if on == "water":
                self.hear("mt_splash", clamp(0.25 + speed / 8.0), x=mb.x, cooldown=0.25)
                self.feel("splash")
            elif on == "stone" and speed > 0.8 and (math.floor(mb.x), math.floor(mb.z)) not in c.pads:
                self.hear("mt_rim", clamp(0.2 + speed / 8.0), x=mb.x, cooldown=0.1)
                self.feel("rim")
        self._on = on
        kind = "frost" if on == "lawn" and place == "aurora" else on
        self._under.setdefault(kind, 0.0)
        for name, level in list(self._under.items()):
            level = self._under[name] = approach(level, 1.0 if name == kind else 0.0, dt * 12.0)
            if level * k > 0.0:
                a.loop(sound.roll(name), self._loops[sound.roll(name)], sound.ROLL_LEVEL[name] * level * k, pan)
            if level <= 0.0:
                del self._under[name]
        if speed > 2.0:
            a.loop("mt_hum", self._loops["mt_hum"], sound.HUM * clamp((speed - 2.0) / 6.0), pan)
        if place == "orchard" and on == "lawn":
            self._leaf -= speed * dt
            if self._leaf <= 0.0:                       # over one of the leaves that have come down
                self._leaf = self._ear.uniform(0.9, 3.2)
                self.hear("mt_litter", clamp(0.3 + speed / 7.0), self._ear.uniform(0.85, 1.2), x=mb.x)
        if c.ramps:
            x, z = min((centre(q) for q in c.ramps), key=lambda q: math.dist(q, (mb.x, mb.z)))
            near = clamp(1.0 - math.dist((x, z), (mb.x, mb.z)) / sound.STREAM_RANGE)
            a.loop("mt_stream", self._loops["mt_stream"], sound.STREAM * (0.25 + 0.75 * near ** 1.5), self._pan(x))
        # the garden goes over to the other side
        lean = tuple(mb.tilt)
        fast = math.dist(lean, self._leant) / dt if dt > 0 else 0.0
        if fast > SWING:
            self.hear("mt_swish", clamp(fast / 9.0, 0.3, 1.0), self._ear.uniform(0.9, 1.12), cooldown=0.4)
        if math.hypot(*lean) > 0.86 >= math.hypot(*self._leant):
            self.hear("mt_creak", 0.7, self._ear.uniform(0.88, 1.14), cooldown=2.4)
        self._leant = lean
        # each walking toadstool, as it gets to the end of its rail
        ways = [math.cos(mb.t * math.tau / b.period + b.phase) > 0.0 if b.axis else None for b in mb.bumpers]
        if len(self._rails) == len(ways) and self.phase in ("ready", "run"):
            for b, was, now in zip(mb.bumpers, self._rails, ways, strict=True):
                if was != now:
                    self.hear("mt_rail", 1.0 / (1.0 + (math.dist((b.x, b.z), (mb.x, mb.z)) / 5.0) ** 2), 1.0 if now else 0.92, x=b.x)
        self._rails = ways

    def _hit(self, power: float) -> None:
        """The marble ran into something that isn't a toadstool."""
        mb, k = self.marble, clamp(power / 8.0, 0.16, 1.0)
        there = touching(self.course, mb.x, mb.z)
        if there is None:
            self.hear("mt_slap", k, x=mb.x, cooldown=0.12)
            self.feel("splash", 0.5 + 0.5 * k)
        else:
            what = "hedge" if there[2] else "wall"
            self.hear("mt_brush" if there[2] else "mt_tock", k, x=mb.x, cooldown=0.06)
            self.feel(what, k)

    def _board(self, i) -> CourseView | None:
        """The classic window's picture of a course (the engine window makes its own)."""
        if self.view is not None:
            return None
        v = self._views.get(i)
        if v is None:
            v = self._views[i] = CourseView(COURSES[i], i)
        return v

    # ------------------------------------------------------------------ progress
    def _prog(self):
        return self.data.setdefault("courses", {})

    def _entry(self, i):
        e = self._prog().get(str(i))
        return e if isinstance(e, dict) else {}

    def _convert_times(self) -> None:
        """Best times from when a gem gave back 1.5 s are written as they would be now, so that they can be beaten."""
        if self.data.get("gem") == GEM_BONUS:
            return
        self.data["gem"], more = GEM_BONUS, 1.5 - GEM_BONUS
        for i, c in enumerate(COURSES):
            if self._best_time(i) is not None:
                self._entry(i)["time"] = round(self._best_time(i) + more * len(c.gems), 2)
        total = self.app.storage.best(self.info.id, "Time Attack")
        if total is not None:
            self.app.storage.game(self.info.id)["best:Time Attack"] = total + int(more * 1000) * sum(len(c.gems) for c in COURSES)
        self.save()

    def _stars(self, i):
        return int(self._entry(i).get("stars", 0))

    def _best_time(self, i):
        t = self._entry(i).get("time")
        return float(t) if t is not None else None

    def _unlocked(self, i):
        return i == 0 or self._stars(i - 1) > 0

    def _total_stars(self):
        return sum(self._stars(i) for i in range(NCOURSES))

    # ------------------------------------------------------------------ screens
    def _enter_select(self):
        self.screen = "select"
        if self.view is not None:
            self.view.browse()
            stars, locks = self.view.menu.enter()
            for n, after in enumerate(stars[:9]):
                self.hear("mt_star", 0.5, sound.SCALE[n], after=after)
            for after in locks[:1]:
                self.hear("mt_flag", 0.55, after=after)
        self.menu_t = 0.0
        self._up = None
        MarbleGarden._resume = None
        self.particles.clear()

    def pause_actions(self):
        if self.screen == "play" and not self.ta:
            return [("Course select", "grid", self._to_select)]
        return []

    def on_pause_request(self) -> bool:
        """Esc in the course select leaves the game: there is nothing to pause."""
        if self.screen == "select":
            self.quit_to_menu()
            return True
        return False

    def _to_select(self):
        self.over = False
        self._results = None
        self.sel, self.sel_t = self.idx, 0.0
        self._enter_select()

    def exit(self):
        if MarbleGarden._owner is self:
            MarbleGarden._resume = None
            MarbleGarden._owner = None
        super().exit()
        if self.view is not None:
            self.view.release()

    def load_course(self, i):
        self.screen = "play"
        self.over = False
        self._results = None
        self.idx = i
        self.course = COURSES[i]
        self.board = self._board(i)
        self.marble = Marble(self.course)
        self.limit = float(self.course.time_limit)
        self.star = float(self.course.star)
        self.time_left = self.limit
        self.total_gems = len(self.course.gems)
        self.falls = 0
        self.run_time = 0.0
        self.phase = "intro"
        self.phase_t = 0.0
        self.rise = 0.0
        self.drop_y = 2.6
        self.drop_v = 0.0
        self.drag = None
        self.want = (0.0, 0.0)
        self.orient = _I3
        self.started = False
        self.dust_t = 0.0
        self.tick_sec = -1
        self.low_pulse = 0.0
        self.gem_pulse = 0.0
        self.bump_cd = 0.0
        self.win_t = 0.0
        self.banner = None
        self.done = None
        self.in_time = True                 # the second star is still to be had
        self.toast = ""
        self.toast_t = 0.0
        if self.board is not None:
            self.dist = self._fit_dist(self.board, 1150, 470)
        if not self.ta:
            self.data["last"] = i
            MarbleGarden._resume = (id(self.app), i)
            MarbleGarden._owner = self
            self.save()
        self.particles.clear()
        if self.reduced_motion:
            self.phase_t = INTRO
            self.rise = 1.0
            self.drop_y = 0.0
        self._quiet()
        if self.view is not None:
            self.view.enter(i)

    # ------------------------------------------------------------------ camera
    @staticmethod
    def _fit_dist(view, max_w, max_h):
        focal = (HEIGHT / 2) / math.tan(math.radians(FOV) / 2)
        ppu = min(max_w / (view.W + 0.9), max_h / ((view.H + 0.9) * 0.84), 82.0)
        return focal / ppu

    def _place_camera(self, center, dist):
        fwd = T.forward(0.0, PITCH)
        self.cam.yaw = 0.0
        self.cam.pitch = PITCH
        self.cam.pos = (-fwd[0] * dist, -fwd[1] * dist, -fwd[2] * dist)
        r = self.r3d
        r.center = center
        r.far = dist + 60
        r.begin(self.cam)

    def _wpos(self, lx, ly, lz):
        x, y, z = T.mat_apply(self.M, (lx, ly, lz))
        return (x + self.org[0], y + self.org[1], z + self.org[2])

    def _screen_of(self, lx, ly, lz):
        """Where a point of the board is in the classic window (None in the engine window: its effects are 3D)."""
        if self.view is not None:
            return None
        p = self.r3d.project(self._wpos(lx, ly, lz))
        return (p[0], p[1]) if p else None

    # ------------------------------------------------------------------ update
    def update(self, dt):
        super().update(dt)
        if self.frozen:
            return
        self.sel_t += dt
        self._sounds(dt)
        if self.screen == "select":
            self._update_select(dt)
        elif self.view is not None and not self.view.loaded:
            return                          # the garden is still being made: the clock waits until it shows
        else:
            self._update_play(min(dt, 0.05))

    # -- select screen
    def _update_select(self, dt):
        inp = self.input
        self.menu_t += dt
        self.toast_t = max(0.0, self.toast_t - dt)
        cols = 4
        moved = False
        for act, dx, dy in (("left", -1, 0), ("right", 1, 0), ("up", 0, -1), ("down", 0, 1)):
            if inp.nav(act):
                i = self.sel + dx + dy * cols
                if 0 <= i < NCOURSES and (dy or self.sel // cols == i // cols):
                    self.sel = i
                    moved = True
        if moved:
            self.audio.play("tick", 0.6)
            self.sel_t = 0.0
        touch = self.view is not None and inp.last_device == "touch"
        if inp.mouse_moved and not touch:
            i = self._card_at(inp.mouse_pos)
            if i is not None and i != self.sel:
                self.sel = i
                self.sel_t = 0.0
                self.audio.play("hover", 0.5, cooldown=0.04)
        if inp.pressed("back") or (inp.clicked(1) and self.view is not None and self.view.menu.back_rect().collidepoint(inp.mouse_pos)):
            self.audio.play("click", 0.5)
            self.quit_to_menu()
            return
        if inp.clicked(1):
            i = self._card_at(inp.mouse_pos)
            if i is None and self.view is not None and self.view.menu.play_rect().collidepoint(inp.mouse_pos):
                i = self.sel
            elif touch and i is not None and i != self.sel:     # a finger can't hover: the first tap only shows the course
                self.sel, self.sel_t = i, 0.0
                self.audio.play("tick", 0.6)
                i = None
            if i is not None:
                self.sel = i
                self._start_selected()
                return
        if inp.pressed("confirm") or inp.pressed("action"):
            self._start_selected()
        self._sync_preview(dt)

    def _sync_preview(self, dt):
        if self.preview_idx != self.sel:
            self.preview_idx = self.sel
            self.preview = Marble(COURSES[self.sel])
        self.preview.step(dt, (0.0, 0.0))

    def _card_rect(self, i):
        if self.view is not None:
            return self.view.menu.press_rect(i)
        row, col = divmod(i, 4)
        return pygame.Rect(56 + col * 158, 176 + row * 136, 148, 124)

    def _card_at(self, pos):
        for i in range(NCOURSES):
            if self._card_rect(i).collidepoint(pos):
                return i
        return None

    def _start_selected(self):
        if not self._unlocked(self.sel):
            self.hear("mt_gate", 0.8)
            self.feel("locked")
            self.shake.add(0.06)
            self._tell("locked", course=self.sel)
            self._say(f"Clear {COURSES[self.sel - 1].name} first")
            return
        self.audio.play("click", 0.8)
        self.load_course(self.sel)

    def _say(self, text, secs=1.8):
        self.toast = text
        self.toast_t = secs

    # -- play screen
    def _update_play(self, dt):
        self.toast_t = max(0.0, self.toast_t - dt)
        for b in self.buttons:
            b.press = max(0.0, b.press - dt * 6)
        self.low_pulse = max(0.0, self.low_pulse - dt)
        self.gem_pulse = max(0.0, self.gem_pulse - dt * 2.5)
        self.phase_t += dt
        mb = self.marble
        want = self._read_input()
        ph = self.phase
        if ph == "intro":
            if self._up != self.idx:                    # it has come up through the clouds, and not only been put level
                self._up = self.idx
                self.hear("mt_rise", 0.8)
            self.rise = out_cubic(clamp(self.phase_t / 0.7))
            if not self.reduced_motion:
                if self.phase_t > 0.45:
                    self._update_drop(dt)
                else:
                    self.drop_y = 2.6
            mb.step(dt, (0.0, 0.0))
            if self.phase_t >= INTRO:
                self.phase = "ready"
                self.phase_t = 0.0
        elif ph in ("ready", "run"):
            if ph == "ready" and math.hypot(*want) > 0.12:
                self.phase = ph = "run"
                self.phase_t = 0.0
            self._update_drop(dt)
            self._handle(mb.step(dt, want))
            if ph == "run":
                self.time_left -= dt
                self.run_time += dt
                self._timer_tick()
                self._star_watch()
                if self.time_left <= 0 and self.phase == "run":
                    self.time_left = 0.0
                    self._begin_lose()
        elif ph == "fall":
            mb.step(dt, (0.0, 0.0))
            if mb.fall_t > 0.7:
                self._respawn()
        elif ph == "win":
            mb.step(dt, (0.0, 0.0))
            was, self.win_t = self.win_t, self.win_t + dt
            if self.view is not None and not self.ta:
                self._award(was, self.win_t)
            if self._shown_long_enough(self.win_t, WIN_FOR, WIN_PANEL):
                self._finish_course()
        elif ph == "lose":
            mb.step(dt, (0.0, 0.0))
            if self._shown_long_enough(self.phase_t, LOSE_FOR, LOSE_PANEL):
                self._finish_lose()
        elif ph == "next" and self.phase_t > NEXT_AFTER:
            if self.view is None or self.view.ready_for(self.ta_idx):
                self.load_course(self.ta_idx)
            else:
                self.phase_t = NEXT_AFTER   # it is still being made: the clouds stay a moment longer
        self._roll_visual(dt)
        self._dust(dt)

    def _update_drop(self, dt):
        if self.drop_y > 0 or self.drop_v:
            self.drop_v -= 22.0 * dt
            self.drop_y += self.drop_v * dt
            if self.drop_y <= 0:
                self.drop_y = 0.0
                if self.drop_v < -2.0:
                    k = clamp(-self.drop_v / 10.0)
                    self.hear("mt_land", 0.15 + 0.75 * k, 1.0 + 0.12 * (1.0 - k), x=self.marble.x)
                    self.feel("land", k)
                    self._tell("land", k=k)
                if self.drop_v < -3.0:
                    self.drop_v = -self.drop_v * 0.32
                else:
                    self.drop_v = 0.0

    def _roll_visual(self, dt):
        mb = self.marble
        sp = math.hypot(mb.vx, mb.vz)
        if sp > 1e-3 and mb.state == "play":
            axis = (-mb.vz / sp, 0.0, -mb.vx / sp)
            self.orient = orthonormal(T.mat_mul(rodrigues(axis, sp * dt / R), self.orient))

    def _dust(self, dt):
        mb = self.marble
        sp = math.hypot(mb.vx, mb.vz)
        self.dust_t -= dt
        if mb.state != "play" or sp < 3.8 or self.dust_t > 0 or self.drop_y > 0:
            return
        self.dust_t = 0.07
        if self.view is not None:
            return                          # the 3D scene has its own
        lx, lz = self.board.local(mb.x, mb.z)
        p = self._screen_of(lx, 0.02, lz)
        if p:
            light = mix(self.board.pal["floor"][0], (255, 255, 255), 0.55)
            self.particles.burst(p[0], p[1], light, 2, 0.22, glow=False)

    def _timer_tick(self):
        t = self.time_left
        if t < 10:
            s = int(math.ceil(t))
            if s != self.tick_sec and s > 0:
                self.tick_sec = s
                self.low_pulse = 0.3
                self.hear("mt_tick", 0.6 + 0.04 * (10 - s), 1.0 if s % 2 else 0.84)
                if s <= 5:
                    self.feel("beat", 1.0 - 0.12 * s)

    def _star_watch(self):
        """The second star goes when the clock runs past its mark, and a gem can bring it back."""
        now = in_time(self.time_left, self.star)
        if now != self.in_time:
            self.in_time = now
            if not self.ta:
                self.hear("mt_star" if now else "mt_dim", 0.5 if now else 0.7)
                self._tell("star", on=now)

    def ta_total(self) -> float:
        """Time Attack: the seconds so far, as the clock counts them. A gem takes one off and a fall adds four."""
        return max(0.0, self.ta_ms / 1000.0 + (0.0 if self.phase == "next" else self.limit - self.time_left))

    # -- the end of a course
    def _award(self, was, now):
        """A bell for each star as it lights up."""
        for i, at in enumerate(STARS_AT[:self.done["stars"]]):
            if was < at <= now:
                self.hear("mt_star", 0.75, sound.SCALE[2 * i])
                self.feel("gem", 1.0 + 0.5 * i)

    def _shown_long_enough(self, t, plain, panel) -> bool:
        """Whether the results may follow what ended the course: at once in the classic window, after the panel (or a
        press) in the engine window. R starts the course over without them."""
        if self.over:
            return False
        if self.view is None or (self.ta and self.phase == "win"):
            return t > plain
        if t > 0.35 and self.input.pressed("restart"):
            (self._finish_course if self.phase == "win" else self._finish_lose)()
            self.input.consume()
            self.restart() if self.ta else self._next(self.idx)
            return False
        return t > panel or (t > SKIP_AFTER and self.input.any_pressed())

    # -- input
    def _read_input(self):
        inp = self.input
        if self.over or self.phase in ("win", "lose", "next"):
            self.drag = None
            self.want = (0.0, 0.0)
            return self.want
        if inp.pressed("restart"):
            self._restart_course()
            return (0.0, 0.0)
        if (inp.key_pressed(pygame.K_l) or inp.key_pressed(pygame.K_BACKSPACE) or (inp.pressed("action3") and inp.last_device == "gamepad")) and not self.ta:
            self._to_select()
            return (0.0, 0.0)
        ax, ay = inp.axis()
        pos = inp.mouse_pos
        if inp.clicked(1) and self.view is not None and self.view.hud.on_pause(pos):
            self.drag = None
            self.app.auto_pause()
            return (0.0, 0.0)
        if inp.clicked(1):
            hit = next((b for b in self._active_buttons() if self._button_rect(b).collidepoint(pos)), None)
            if hit is not None:
                self._press_button(hit)
                self.drag = None
                return (0.0, 0.0)
            if self.view is not None:
                self.drag = [pos, DRAG_SCALE * self.view_size[1] / HEIGHT]
            elif inp.last_device == "touch" and math.hypot(pos[0] - STICK[0], pos[1] - STICK[1]) < STICK_R * 1.5:
                self.drag = [STICK, STICK_R]
            else:
                self.drag = [pos, DRAG_SCALE]
        px = py = 0.0
        if self.drag and inp.mouse_down(1):
            (ox, oy), scale = self.drag
            px, py = (pos[0] - ox) / scale, (pos[1] - oy) / scale
            n = math.hypot(px, py)
            if n > 1:
                px, py = px / n, py / n
            elif n < 0.1:
                px = py = 0.0
        else:
            self.drag = None
        x, y = ax + px, ay + py
        n = math.hypot(x, y)
        if n > 1:
            x, y = x / n, y / n
        self.want = (x, y)
        return self.want

    def _active_buttons(self):
        return [b for b in self.buttons if b.key != "levels" or not self.ta]

    def _button_rect(self, b):
        return b.rect if self.view is None else self.view.hud.button_rect(b.key)

    def _press_button(self, b):
        b.press = 1.0
        self.audio.play("click", 0.5)
        if b.key == "restart":
            self._restart_course()
        elif b.key == "levels":
            self._to_select()

    def _restart_course(self):
        if self.over or (self.ta and self.time_left <= 0):      # a fall took the last seconds: that is the end of the run
            return
        if self.ta:
            self.ta_ms += int((self.run_time + self.falls * FALL_PENALTY) * 1000)       # what a fall cost is not given back
        self.hear("mt_back", 0.9)
        self.load_course(self.idx if not self.ta else self.ta_idx)

    # -- events
    def _handle(self, events):
        mb = self.marble
        bumped = any(ev[0] == "bump" for ev in events)
        for ev in events:
            kind = ev[0]
            if kind == "gem":
                self.time_left += GEM_BONUS
                self.gem_pulse = 1.0
                self.hear("mt_gem", 0.85, sound.nth(mb.collected), x=mb.x)
                if not mb.gems:
                    self.hear("mt_all", 0.8, after=0.32)
                self.feel("gem")
                self._tell("gem", cell=ev[1])
                sp = self._over_cell(ev[1], 0.45)
                if sp:
                    self.particles.burst(sp[0], sp[1], (90, 226, 246), 9, 0.7, glow=False,
                                         colors=[(90, 226, 246), (255, 255, 255), (150, 240, 255)])
                    self.floaters.add(sp[0], sp[1] - 14, f"+{GEM_BONUS:g}s", (130, 236, 255), 22, 0.9, 50)
            elif kind == "flag":
                self.hear("mt_flag", 0.85, x=mb.x)
                self.feel("flag")
                self._tell("flag", cell=ev[1])
                sp = self._over_cell(ev[1], 0.6)
                if sp:
                    self.particles.burst(sp[0], sp[1], (110, 236, 150), 10, 0.8, glow=False)
                    self.floaters.add(sp[0], sp[1] - 18, "Checkpoint", (150, 244, 180), 18, 1.2, 40)
            elif kind == "fall":
                self.phase = "fall"
                self.phase_t = 0.0
                self.falls += 1
                self.time_left -= FALL_PENALTY
                self.hear("mt_fall", 0.9, x=mb.x)
                self.feel("fall")
                self.shake.add(0.12)
                if not self._tell("fall", cell=ev[1]):
                    self.floaters.add(WIDTH // 2 + 120, 58, f"-{FALL_PENALTY:g}s", (255, 110, 120), 28, 1.1, 36)
                self.low_pulse = 0.5
            elif kind == "exit":
                self._begin_win()
            elif kind == "pad":
                self.hear("mt_plate", 0.85, x=mb.x)
                self.feel("plate")
                self._tell("pad", cell=ev[1])
                sp = self._over_cell(ev[1], 0.05)
                if sp:
                    self.particles.sparks(sp[0], sp[1], (255, 196, 90), 8, 270.0, 90.0, 0.6)
            elif kind == "bump":
                n = min(range(len(mb.bumpers)), key=lambda k: math.dist((mb.bumpers[k].x, mb.bumpers[k].z), ev[1]))
                self.hear("mt_boing", 0.85, sound.SCALE[n % 5], x=ev[1][0], cooldown=0.05)       # each has a note of its own
                self.feel("bump")
                self.shake.add(0.06)
                self._tell("bump", at=ev[1])
            elif kind == "hit":
                power = ev[1]
                if not bumped:
                    self._hit(power)
                self._tell("hit", power=power)
                if power > 3.5 and self.view is None:
                    lx, lz = self.board.local(mb.x, mb.z)
                    sp = self._screen_of(lx, R, lz)
                    if sp:
                        self.particles.burst(sp[0], sp[1] + 8, (230, 240, 210), 5, 0.35, glow=False)

    def _over_cell(self, cell, y):
        """A point above the middle of a cell, in the classic window (None in the engine window)."""
        if self.view is not None:
            return None
        x, z = self.board.cell_centre(cell)
        return self._screen_of(x, y, z)

    def _respawn(self):
        mb = self.marble
        if self.time_left <= 0:
            self.time_left = 0.0
            self._begin_lose()
            return
        mb.respawn(mb.checkpoint)
        self.orient = _I3
        self.drop_y = 1.8
        self.drop_v = 0.0
        self.phase = "run"
        self.phase_t = 0.0
        self._on = "stone"
        self.hear("mt_back", 0.8, x=mb.x)
        self._tell("respawn")

    def _begin_win(self):
        self.phase = "win"
        self.phase_t = 0.0
        self.win_t = 0.0
        self.unlock("first_exit")
        if self.total_gems and self.marble.collected >= self.total_gems:
            self.unlock("gem_hunter")
        self._record()
        self.hear("mt_cup", 0.9, x=self.marble.x)
        self.hear("mt_home", 0.8, after=0.34)
        self.feel("home")
        self._tell("exit")
        sp = self._over_cell(self.course.exit, 0.3)
        if sp:
            self.particles.burst(sp[0], sp[1], (255, 214, 100), 22, 1.0, glow=False,
                                 colors=[(255, 214, 100), (255, 255, 255), self.board.pal["accent"]])
        self.flash.trigger((255, 232, 170), 0.16)

    def _begin_lose(self):
        self.phase = "lose"
        self.phase_t = 0.0
        self._tell("lose")
        self.hear("mt_over", 0.85)
        self.feel("over")

    # -- results
    def _record(self):
        """The marble is home: what it was worth is saved there and then, whatever happens next."""
        i, got = self.idx, self.marble.collected
        used = max(0.5, self.limit - self.time_left)
        stars = stars_for(self.time_left, self.star, got, self.total_gems)
        before = self._best_time(i)
        self.done = dict(used=used, stars=stars, got=got, before=before, new_best=before is None or used < before, score=int(max(0.0, self.time_left) * 10) + got * 100)
        if self.ta:
            return
        self._prog()[str(i)] = dict(stars=max(self._stars(i), stars), time=round(used if before is None else min(used, before), 2),
                                    score=max(int(self._entry(i).get("score", 0)), self.done["score"]))
        self.save()

    def ending(self) -> tuple[str, str]:
        """How the course ended, in a few words, and what would make the next try better."""
        return self._lost() if self.done is None else self._won()

    def _won(self) -> tuple[str, str]:
        d, n = self.done, self.total_gems - self.marble.collected
        if d["stars"] == 3:
            title = "Every star" if self.falls else "Flawless"
            if d["before"] is None:
                return title, "Nothing left to win here but a faster time."
            by = abs(d["used"] - d["before"])
            if by < 0.05:
                return title, "Exactly as fast as your best."
            return title, f"{by:.1f} s {'faster than ever before.' if d['new_best'] else 'behind your best.'}"
        if d["stars"] == 2:
            return "Nice roll", f"{count(n, 'more gem')} for the third star."
        short = self.star - self.time_left
        title = "Just in time" if self.time_left < 5 else "Home at last"
        if self.falls and self.falls * FALL_PENALTY >= short:
            return title, f"Without the {'fall' if self.falls == 1 else 'falls'}, that was {'two' if n else 'three'} stars."
        return title, f"{max(0.1, short):.1f} s faster keeps the second star."

    def _lost(self) -> tuple[str, str]:
        mb, n = self.marble, self.total_gems - self.marble.collected
        way = way_home(self.course, mb.x, mb.z)
        if mb.state == "falling":
            return "Time's up", f"That fall took the last {FALL_PENALTY:g} seconds."
        if way >= 0.85:
            return "So close", "The cup was just ahead."
        if self.falls * FALL_PENALTY >= max(8.0, 0.15 * self.limit):
            return "Time's up", f"{count(self.falls, 'fall')} took {self.falls * FALL_PENALTY:g} seconds. Lean less near the edges."
        if n * GEM_BONUS >= 3:
            return "Time's up", f"The {n} gems left behind were worth {n * GEM_BONUS:g} seconds."
        return "Time's up", f"You were {round(way * 100)}% of the way to the cup."

    def _finish_course(self):
        i, d = self.idx, self.done
        if self.ta:
            self._ta_done(d["used"], d["got"])
            return
        total = self._total_stars()
        self.score = total
        if d["stars"] == 3 and self.falls == 0:
            self.unlock("steady_hands")
        if all(self._stars(n) > 0 for n in range(NCOURSES)):
            self.unlock("all_courses")
        nxt = i + 1 if i + 1 < NCOURSES else None
        title, tip = self.ending()
        self.result_label = "Stars in all"
        self.game_over(total, won=True, title=title if nxt is not None else f"{title}: all courses clear", subtitle=tip,
                       stats=[(self.course.name, count(d["stars"], "star")), ("New best time" if d["new_best"] and d["before"] is not None else "Time", seconds(d["used"])),
                              ("Gems", f"{d['got']}/{self.total_gems}"), ("Falls", self.falls)],
                       next_action=(lambda: self._next(nxt)) if nxt is not None else self._to_select,
                       next_label="Next course" if nxt is not None else "Courses", delay=0.4 if self.view is None else 0.15)

    def _finish_lose(self):
        title, tip = self.ending()
        got, delay = self.marble.collected, 0.3 if self.view is None else 0.15
        if self.ta:
            self.result_label = "Courses cleared"
            self.game_over(f"{self.ta_idx}/{NCOURSES}", won=False, title=title, submit=False, subtitle=f"{self.course.name}: {tip[0].lower() + tip[1:]}",
                           stats=[("Out on course", self.ta_idx + 1), ("Gems", self.ta_gems + got), ("Falls", self.ta_falls + self.falls),
                                  ("Time", seconds(self.ta_total()))], delay=delay)
            return
        self.result_label = "Stars in all"
        self.game_over(self._total_stars(), won=False, title=title, submit=False, subtitle=tip,
                       stats=[(self.course.name, f"{round(way_home(self.course, self.marble.x, self.marble.z) * 100)}% of the way"), ("Gems", f"{got}/{self.total_gems}"),
                              ("Falls", self.falls), ("Limit", seconds(self.limit))], delay=delay)

    def _next(self, i):
        self.over = False
        self._results = None
        self.load_course(i)

    def _ta_done(self, used, got):
        self.ta_ms += int(used * 1000)
        self.ta_gems += got
        self.ta_falls += self.falls
        self.ta_total_gems += self.total_gems
        self.ta_idx += 1
        if self.ta_idx >= NCOURSES:
            total_ms = max(12000, self.ta_ms)
            score = total_ms
            self.score = score
            self.unlock("time_attack")
            self.result_label = "Total time"
            self.game_over(score, won=True, title="Time attack clear",
                           subtitle="All twelve courses in a row",
                           stats=[("Courses", f"{NCOURSES}/{NCOURSES}"),
                                  ("Gems", f"{self.ta_gems}/{self.ta_total_gems}"), ("Falls", self.ta_falls)],
                           delay=0.4)
            return
        self.phase = "next"
        self.phase_t = 0.0
        self.banner = (self.course.name, used)
        self.hear("mt_clouds", 0.8, after=0.5)

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        if self.screen == "select":
            self._draw_select(surf)
        else:
            self._draw_play(surf)

    def _draw_bg(self, surf, pal):
        top, bot = pal["sky"]

        def make():
            img = pygame.Surface((WIDTH, HEIGHT))
            img.blit(draw.vgradient((WIDTH, HEIGHT), top, bot), (0, 0))
            draw.glow(img, (WIDTH * 0.5, HEIGHT * 0.66), 560, pal["glow"], 0.26)
            return img

        surf.blit(draw.cached(("mt-bg", pal["name"]), make), (0, 0))
        t = self.time
        for x, y0, sp, sz in self.specks:
            y = (y0 - t * sp * (0 if self.reduced_motion else 1)) % HEIGHT
            a = 0.35 + 0.25 * math.sin(t * 0.8 + x)
            surf.fill(mix(top, (255, 255, 255), a * 0.5), (x, y, sz, sz))

    # -- scene
    def _draw_scene(self, surf, view, mb, tilt, *, center, dist, rise=1.0, offset=(0, 0), drop=0.0):
        r = self.r3d
        self._place_camera(center, dist)
        t = self.time
        bob = 0.0 if self.reduced_motion else math.sin(t * 1.3) * 0.05
        lift = -4.0 * (1.0 - rise) ** 2 if rise < 1.0 else 0.0
        self.M = T.rotation(0.0, TILT_MAX * tilt[1], -TILT_MAX * tilt[0])
        self.org = (0.0, bob + lift, 0.0)
        M, org = self.M, self.org
        wp = self._wpos
        r.add(view.base, pos=org, rot=M, layer=-1)
        if view.pits:
            r.add(view.pits, pos=org, rot=M, layer=-0.5)
        r.add(view.floor, pos=org, rot=M, layer=0)
        r.add(view.decals, pos=org, rot=M, layer=0.25)
        cm = view.chevrons(int(t * 6) % CHEVRON_PHASES) if (view.course.ramps or view.course.pads) else None
        if cm:
            r.add(cm, pos=org, rot=M, layer=0.3)
        if view.walls:
            r.add(view.walls, pos=org, rot=M, layer=1)
        # exit glow and flag
        ex, ez = view.cell_centre(view.course.exit)
        pulse = 0.5 + 0.5 * math.sin(t * 3.0)
        self._exit_glow(r, wp(ex, 0.04, ez), pulse)
        r.add(view.exit_flag, pos=wp(ex, 0, ez), rot=T.mat_mul(M, T.rot_y(math.sin(t * 1.4) * 0.3)), layer=1,
              solid=True)
        for f in view.course.flags:
            fx, fz = view.cell_centre(f)
            mesh = view.flags_on if f in mb.flags_seen else view.flags_off
            r.add(mesh, pos=wp(fx, 0, fz), rot=M, layer=1, solid=True)
        # gems
        for k, g in enumerate(sorted(mb.gems)):
            gx, gz = view.cell_centre(g)
            y = 0.5 + 0.06 * math.sin(t * 2.4 + k)
            r.add(self.gem, pos=wp(gx, y, gz), rot=T.mat_mul(M, T.rot_y(t * 1.8 + k)), size=1.35, layer=1, solid=True)
            self._blob(r, wp(gx, 0.012, gz), 0.17, 46)
        # bumpers and the tracks they slide along
        for b in mb.bumpers:
            bx, bz = view.local(b.x, b.z)
            if b.axis:
                ax_ = (b.amp, 0.0) if b.axis == "x" else (0.0, -b.amp)
                lx0, lz0 = view.local(b.bx, b.bz)
                r.add_line(wp(lx0 - ax_[0], 0.02, lz0 - ax_[1]), wp(lx0 + ax_[0], 0.02, lz0 + ax_[1]),
                           mix(view.pal["floor"][0], (255, 255, 255), 0.35), 3, layer=0.28, fog=False)
            r.add(self.bumper, pos=wp(bx, 0, bz), rot=M, size=1.0 + 0.22 * b.hit, layer=1, solid=True)
            self._blob(r, wp(bx, 0.012, bz), 0.46, 60)
        self._add_marble(r, view, mb, drop)
        r.flush(surf, offset=offset)

    def _exit_glow(self, r, pos, pulse):
        def fn(surf, x, y, ppu, _depth):
            rad = int(ppu * (0.85 + 0.25 * pulse))
            draw.glow(surf, (x, y), rad, (255, 210, 110), 0.24 + 0.12 * pulse)

        r.add_sprite(pos, fn, layer=0.35)

    def _blob(self, r, pos, rad, alpha):
        """Soft contact shadow: two stacked ellipses, drawn between floor and objects."""
        pts = []
        for a in range(10):
            ang = a * math.tau / 10
            p = r.project((pos[0] + math.cos(ang) * rad, pos[1], pos[2] + math.sin(ang) * rad))
            if p is None:
                return
            pts.append((p[0], p[1]))
        ref = r.project(pos)
        if ref is None:
            return
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0, y0 = int(min(xs)) - 3, int(min(ys)) - 3
        w, h = int(max(xs)) - x0 + 4, int(max(ys)) - y0 + 4
        if w < 2 or h < 2 or w > 400 or h > 400:
            return
        cx, cy = ref[0], ref[1]

        def fn(surf, x, y, _ppu, _depth, pts=pts, x0=x0, y0=y0, w=w, h=h, alpha=alpha, cx=cx, cy=cy):
            tmp = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.polygon(tmp, (6, 14, 28, alpha // 2),
                                [(cx + (px - cx) * 1.25 - x0, cy + (py - cy) * 1.25 - y0) for px, py in pts])
            pygame.draw.polygon(tmp, (6, 14, 28, alpha // 2), [(px - x0, py - y0) for px, py in pts])
            surf.blit(tmp, (x0 + (x - cx), y0 + (y - cy)))

        r.add_sprite(pos, fn, layer=0.4)

    def _add_marble(self, r, view, mb, drop):
        lx, lz = view.local(mb.x, mb.z)
        y = R + drop
        scale = 1.0
        layer = 1
        dark = 0.0
        if mb.state == "falling":
            k = clamp(mb.fall_t / 0.65)
            scale = 1.0 - 0.8 * k
            y = R - 0.5 * k
            layer = -0.4
            dark = 0.75 * k
        elif mb.state == "won":
            k = clamp(mb.exit_t / 0.8)
            scale = 1.0 - 0.9 * k * k
            y = R - 0.25 * k
        if mb.state == "play":
            self._blob(r, self._wpos(lx, 0.012, lz), R * 1.15, int(64 / (1.0 + drop * 1.2)))
        pos = self._wpos(lx, y, lz)
        # body-frame spots mapped to view space; each is drawn with the foreshortening of its facing
        spots = []
        m = T.mat_mul(self.M, self.orient)
        view_m = self.r3d._view
        for p in _SPOTS:
            v = T.mat_apply(view_m, T.mat_apply(m, p))
            if v[2] < -0.12:
                spots.append((v[0], -v[1], -v[2]))
        body, rim, lite = BODY, BODY_DARK, BODY_LIGHT
        if dark:
            body, rim, lite = mix(body, (16, 10, 30), dark), mix(rim, (16, 10, 30), dark), mix(lite, (16, 10, 30), dark)

        def fn(surf, x, yy, ppu, _depth):
            rad = max(3.0, R * scale * ppu)
            cx, cy = x, yy
            aa = pygame.draw.aacircle
            aa(surf, rim, (cx, cy), rad)
            aa(surf, body, (cx - rad * 0.05, cy - rad * 0.07), rad * 0.93)
            aa(surf, lite, (cx - rad * 0.2, cy - rad * 0.25), rad * 0.58)
            for sx, sy, f in spots:
                if f > 0.12:
                    sr = rad * 0.26 * (0.4 + 0.6 * f)
                    c = mix(rim, SPOT, 0.5 + 0.5 * f) if not dark else mix(SPOT, (16, 10, 30), dark)
                    aa(surf, c, (cx + sx * rad * 0.92, cy + sy * rad * 0.92), sr)
            if not dark:
                aa(surf, (255, 200, 206), (cx - rad * 0.34, cy - rad * 0.4), rad * 0.26)
                aa(surf, (255, 255, 255), (cx - rad * 0.38, cy - rad * 0.44), rad * 0.14)

        r.add_sprite(pos, fn, layer=layer)

    # -- play screen
    def _tilt_for_draw(self):
        return self.marble.tilt

    def _draw_play(self, surf):
        ox, oy = self.shake.offset
        view = self.board
        pal = view.pal
        self._draw_bg(surf, pal)
        mb = self.marble
        self._draw_scene(surf, view, mb, mb.tilt, center=CENTER, dist=self.dist, rise=self.rise, offset=(ox, oy),
                         drop=self.drop_y)
        self.draw_fx(surf)
        self._draw_hud(surf)
        self._draw_stick(surf)

    def _draw_stick(self, surf):
        inp = self.input
        show = inp.last_device == "touch" or self.drag is not None
        if not show or self.over:
            return
        if self.drag:
            (cx, cy), scale = self.drag
            rad = int(min(scale, 90))
        else:
            (cx, cy), rad = STICK, STICK_R
        tmp = pygame.Surface((rad * 2 + 8, rad * 2 + 8), pygame.SRCALPHA)
        c = rad + 4
        pygame.draw.circle(tmp, (255, 255, 255, 26), (c, c), rad)
        pygame.draw.circle(tmp, (255, 255, 255, 90), (c, c), rad, 2)
        kx, ky = self.want[0] * rad * 0.8, self.want[1] * rad * 0.8
        pygame.draw.circle(tmp, (255, 255, 255, 120), (c + kx, c + ky), max(10, rad // 3))
        surf.blit(tmp, (cx - c, cy - c))

    def _draw_hud(self, surf):
        view = self.board
        pal = view.pal
        # course name, top left
        left = pygame.Rect(24, 20, 232, 94 if self.ta else 72)
        hud.tile(surf, left)
        label = f"COURSE {self.idx + 1} / {NCOURSES}" if self.ta else f"COURSE {self.idx + 1}"
        draw_vtext(surf, label, (left.x + 16, left.y + 14), 10, theme.TEXT_FAINT, weight=1.05)
        draw_text(surf, pal["name"], (left.right - 16, left.y + 19), 13, theme.TEXT_FAINT, anchor="midright")
        name, nsize = fit_vtext(self.course.name, 20, left.w - 32, min_size=12, weight=1.2)
        draw_vtext(surf, name, (left.x + 16, left.y + 38), nsize, theme.TEXT, weight=1.2)
        if self.ta:
            tot = self.ta_total()
            draw_text(surf, f"Total {fmt_time(tot)}", (left.x + 16, left.y + 74), 13, theme.TEXT_DIM, anchor="midleft")
        # timer, time bar and gems share one tile, top centre
        t = max(0.0, self.time_left)
        low = t < 10 and self.phase in ("run", "ready", "fall")
        pulse = self.low_pulse * 3.0
        col = theme.TEXT
        if low:
            col = mix(theme.TEXT, theme.RED, 0.6 + 0.4 * clamp(pulse))
        if self.gem_pulse > 0:
            col = mix(col, (130, 236, 255), self.gem_pulse)
        box = pygame.Rect(0, 20, 220, 112)
        box.centerx = WIDTH // 2
        hud.tile(surf, box)
        size = 38 + (4 if (low and self.low_pulse > 0.15) else 0)
        draw_vtext(surf, f"{t:.1f}", (WIDTH // 2, box.y + 36), size, col, anchor="center", weight=1.2)
        frac = clamp(t / self.limit)
        bar = pygame.Rect(0, 0, 176, 6)
        bar.center = (WIDTH // 2, box.y + 70)
        bc = theme.RED if t <= 10 else theme.GREEN if self.ta or in_time(t, self.star) else theme.AMBER
        hud.bar(surf, bar, frac, color=bc)
        if not self.ta:                     # where the second star is lost
            mark = bar.x + int(bar.w * self.star / self.limit)
            pygame.draw.line(surf, theme.TEXT, (mark, bar.y - 3), (mark, bar.bottom + 2), 2)
        # gems
        n = self.total_gems
        got = self.marble.collected
        x0 = WIDTH // 2 - (n - 1) * 11
        for i in range(n):
            self._draw_gem_icon(surf, (x0 + i * 22, box.y + 92), 8, i < got)
        # best time and stars, right
        if self.ta:
            best = self.info.fmt(self.best, self.mode) if self.best is not None else None
        else:
            bt = self._best_time(self.idx)
            best = fmt_time(bt) if bt is not None else None
        rows = (1 if best is not None else 0) + (0 if self.ta else 1)
        if rows:
            right = pygame.Rect(0, 90, 132, 8 + rows * 28)
            right.right = WIDTH - 24
            hud.tile(surf, right)
            y = right.y + 18
            if best is not None:
                draw_text(surf, f"Best {best}", (right.centerx, y), 14, theme.TEXT_DIM, anchor="center")
                y += 28
            if not self.ta:
                stars = self._stars(self.idx)
                for i in range(3):
                    icons.draw_icon(surf, "star", (right.centerx - 26 + i * 26, y), 18,
                                    theme.AMBER if i < stars else theme.TEXT_FAINT)
        for b in self._active_buttons():
            self._draw_button(surf, b)
        self._draw_prompts(surf)

    @staticmethod
    def _draw_gem_icon(surf, c, s, filled):
        pts = [(c[0], c[1] - s), (c[0] + s * 0.75, c[1]), (c[0], c[1] + s), (c[0] - s * 0.75, c[1])]
        if filled:
            pygame.draw.polygon(surf, (90, 226, 246), pts)
            pygame.draw.polygon(surf, (230, 252, 255), pts, 1)
        else:
            pygame.draw.polygon(surf, (24, 36, 56), pts)
            pygame.draw.polygon(surf, (110, 140, 170), pts, 2)

    def _draw_prompts(self, surf):
        ph = self.phase
        if self.toast_t > 0:
            self._pill(surf, self.toast, HEIGHT - 150, clamp(self.toast_t / 0.4))
        if ph == "ready":
            if self.input.last_device == "touch":
                msg = "Drag to tilt the garden"
            elif self.input.last_device == "gamepad":
                msg = "Tilt with the left stick"
            else:
                msg = "Tilt with arrows / WASD, or drag the mouse"
            a = 0.75 + 0.25 * math.sin(self.time * 4)
            self._pill(surf, msg, HEIGHT - 44, a)
            tip = self._tip()
            if tip:
                self._pill(surf, tip, HEIGHT - 92, 1.0)
        elif ph == "lose":
            self._banner(surf, "Time's up", theme.RED)
        elif ph == "win":
            self._banner(surf, "Nice roll")
        elif ph == "next" and self.banner:
            name, used = self.banner
            self._banner(surf, f"{name} clear", sub=f"{fmt_time(used)}s  \u00b7  Total {fmt_time(self.ta_ms / 1000.0)}")

    def _tip(self):
        if self.ta:
            return ""
        return {0: "Roll the marble into the golden hole.",
                2: "Holes send you back to the last checkpoint and cost 4 seconds.",
                3: "Bumpers bounce you away; gems add time.",
                4: "Streams push one way. You cannot roll back up.",
                5: "Speed pads kick the marble forward.",
                7: "Flags are checkpoints: you restart there after a fall."}.get(self.idx, "")

    def _pill(self, surf, text, y, k=1.0, color=theme.TEXT):
        a = int(255 * k)
        w = 40 + draw_text(pygame.Surface((1, 1)), text, (0, 0), 16).w
        rect = pygame.Rect(0, 0, w, 40)
        rect.center = (WIDTH // 2, y)
        hud.tile(surf, rect, alpha=int(228 * k))
        draw_text(surf, text, rect.center, 16, color, anchor="center", alpha=a)

    def _banner(self, surf, text, color=theme.TEXT, sub=""):
        k = out_back(clamp(self.phase_t / 0.35)) if self.phase != "win" else out_back(clamp(self.win_t / 0.35))
        hud.banner(surf, text, (WIDTH // 2, HEIGHT // 2 - 8), 30, sub=sub, color=color, alpha=int(255 * clamp(k)))

    def _draw_button(self, surf, b):
        inp = self.input
        hover = b.rect.collidepoint(inp.mouse_pos) and inp.last_device == "mouse"
        keyboard = inp.last_device == "keyboard"
        k = clamp(b.press)
        rect = b.rect.inflate(int(-6 * k), int(-6 * k))
        a = 235 if hover or not keyboard else 170
        draw.round_rect(surf, rect, (*(theme.SURFACE_3 if hover else theme.SURFACE_2), a), theme.RADIUS_M)
        icons.draw_icon(surf, b.icon, rect.center, min(rect.w, rect.h) - 24, theme.TEXT if hover else theme.TEXT_DIM)

    # -- select screen
    def _draw_select(self, surf):
        i = self.sel
        c = COURSES[i]
        view = self._board(i)
        pal = view.pal
        self._draw_bg(surf, pal)
        mb = self.preview or Marble(c)
        tilt = (math.sin(self.time * 0.9) * 0.6, math.cos(self.time * 0.7) * 0.5)
        if self.reduced_motion:
            tilt = (0.0, 0.0)
        dist = self._fit_dist(view, 540, 290)
        self._draw_scene(surf, view, mb, tilt, center=(960, 392), dist=dist, rise=clamp(self.sel_t / 0.5))
        draw_vtext(surf, "Marble Garden", (56, 44), 30, theme.TEXT, weight=1.2)
        draw_text(surf, "Choose a course", (58, 84), 15, theme.TEXT_DIM)
        total = self._total_stars()
        icons.draw_icon(surf, "star", (66, 140), 24, theme.AMBER)
        draw_vtext(surf, f"{total} / {NCOURSES * 3}", (88, 140), 20, theme.TEXT, anchor="midleft", weight=1.15)
        for n in range(NCOURSES):
            self._draw_card(surf, n)
        draw_vtext(surf, f"COURSE {i + 1}", (700, 50), 10, theme.TEXT_FAINT, weight=1.05)
        draw_vtext(surf, c.name, (700, 72), 28, theme.TEXT, weight=1.2)
        bt = self._best_time(i)
        info = f"Limit {int(c.time_limit)}s   Gems {len(c.gems)}" + (f"   Best {fmt_time(bt)}s" if bt is not None else "")
        draw_text(surf, info, (700, 116), 15, theme.TEXT_DIM)
        draw_text(surf, features(c), (700, 142), 14, theme.TEXT_DIM)
        if not self._unlocked(i):
            icons.draw_icon(surf, "lock", (960, 392), 56, theme.TEXT_FAINT)
        else:
            hints = [("Enter", "Play")]
            hud.keycaps(surf, hints, (960 - hud.keycaps_width(hints) // 2, HEIGHT - 52))
        if self.toast_t > 0:
            draw_text(surf, self.toast, (960, HEIGHT - 100), 15, theme.AMBER, anchor="center")
        self.draw_fx(surf)

    def _draw_card(self, surf, n):
        rect = self._card_rect(n)
        sel = n == self.sel
        unlocked = self._unlocked(n)
        stars = self._stars(n)
        c = COURSES[n]
        pal = PALETTES[c.world % len(PALETTES)]
        bg = theme.SURFACE_3 if sel else theme.SURFACE
        draw.round_rect(surf, rect, (*bg, 235 if unlocked else 150), theme.RADIUS_M)
        if sel:
            draw.outline_rect(surf, rect.inflate(4, 4), theme.FOCUS, theme.RADIUS_M + 2, 2)
        mini = pygame.Rect(rect.x + 10, rect.y + 10, rect.w - 20, 58)
        self._minimap(surf, c, pal, mini, unlocked)
        col = theme.TEXT if unlocked else theme.TEXT_FAINT
        draw_vtext(surf, f"{n + 1}", (rect.x + 14, rect.y + 78), 16, col, weight=1.15)
        nx = 36 if n < 9 else 46
        draw_text(surf, c.name, (rect.x + nx, rect.y + 76), 13, col, max_width=rect.w - nx - 8)
        if unlocked:
            for k in range(3):
                icons.draw_icon(surf, "star", (rect.x + 24 + k * 20, rect.bottom - 16), 15,
                                theme.AMBER if k < stars else theme.TEXT_FAINT)
            bt = self._best_time(n)
            if bt is not None:
                draw_text(surf, fmt_time(bt) + "s", (rect.right - 12, rect.bottom - 16), 12, theme.TEXT_DIM,
                          anchor="midright")
        else:
            icons.draw_icon(surf, "lock", (rect.x + 24, rect.bottom - 16), 16, theme.TEXT_FAINT)

    @staticmethod
    def _minimap(surf, c, pal, rect, unlocked):
        s = min(rect.w / c.w, rect.h / c.h)
        ox = rect.centerx - c.w * s / 2
        oy = rect.centery - c.h * s / 2
        fl = pal["floor"][0]
        hedge = pal["hedge"][1]
        if not unlocked:
            fl, hedge = (60, 66, 96), (44, 50, 78)
        pygame.draw.rect(surf, mix(fl, (0, 0, 0), 0.15), (ox, oy, c.w * s, c.h * s))
        for (x, z) in c.walls:
            pygame.draw.rect(surf, hedge, (ox + x * s, oy + z * s, math.ceil(s), math.ceil(s)))
        for (x, z) in c.holes:
            pygame.draw.rect(surf, (12, 9, 22), (ox + x * s, oy + z * s, math.ceil(s), math.ceil(s)))
        if unlocked:
            ex, ez = c.exit
            pygame.draw.circle(surf, (255, 214, 100), (ox + (ex + 0.5) * s, oy + (ez + 0.5) * s), max(2, s * 0.45))
            sx, sz = c.start
            pygame.draw.circle(surf, (226, 56, 84), (ox + (sx + 0.5) * s, oy + (sz + 0.5) * s), max(2, s * 0.4))
            for (x, z) in c.gems:
                pygame.draw.circle(surf, (90, 226, 246), (ox + (x + 0.5) * s, oy + (z + 0.5) * s), max(1, s * 0.22))


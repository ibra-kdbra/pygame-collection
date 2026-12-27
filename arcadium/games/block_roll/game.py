"""Tumble Block gameplay: level select, rolling, bridges, teleporter cubes, hints and results.

The rules live in ``rules``, and what happens between them here; both are the same in both windows. The classic window draws
itself below; the engine window's scene (``view3d``) reads the same state and is told of moments through ``_tell``.
"""

from __future__ import annotations

import functools
import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.input import PAD_A, PAD_B, PAD_LB, PAD_RB, PAD_X, PAD_Y
from ...core.tween import approach, clamp, damp, lerp, out_back, out_cubic
from ...gfx import draw, icons, theme
from ...gfx import three as T
from ...gfx.text import draw_text, draw_vtext, fit_vtext
from ...ui import hud
from ..base import GameScene
from . import levels, rules, sound
from .levels import LEVELS, PARS
from .rules import DIRS, DOWN, LEFT, LIE_X, RIGHT, STAND, UP, cells, solve, step, ways_home
from .view import BLOCK_BAND, BLOCK_BODY, BLOCK_CAP, CUBE_COL, GROUP, PALETTES, Grid, LevelView, body_mesh

FOV = 32.0
PITCH = -0.84
YAW_OFF = 0.46            # constant swing off the grid axes so two sides of every block show
ROLL_TIME = 0.25
WAITING = 3                 # so many rolls can wait for the one before them, and each makes it go half as fast again
SWAP = 4                    # what can wait besides the four directions: steering the other cube
HALF = 0.47               # half the block width (tiles are 1.0, so there is a little air around it)
CENTER_Y = 340            # screen row the camera looks at (leaves room for the bottom controls)
NLEVELS = len(LEVELS)
DONE = 0.55                         # the engine window's panel over the finished level is its results: one can go on from here,
CLICKS = 1.1                        # a click or a tap counts only when there is something to hit,
STARS_AT = (1.25, 1.65, 2.05)       # and these are the moments the stars are awarded
KEYS = {                            # what does what, for those who have keys or buttons
    "keyboard": {"swap": "Tab", "undo": "U", "hint": "H", "restart": "R", "levels": "L", "rot_l": "Q", "rot_r": "E", "next": "Enter", "again": "R"},
    "gamepad": {"swap": "A", "undo": "B", "hint": "X", "restart": "View", "levels": "Y", "rot_l": "LB", "rot_r": "RB", "next": "A", "again": "View"}}
RUMBLE = {                          # what each moment does to a gamepad: (low, high, ms)
    "drop": (0.8, 0.4, 170), "stand": (0.55, 0.32, 100), "lie": (0.42, 0.36, 120), "cube": (0.22, 0.28, 70), "creak": (0.0, 0.26, 110),
    "blocked": (0.3, 0.5, 70), "undo": (0.0, 0.18, 45), "plate": (0.18, 0.5, 90), "bridge": (0.45, 0.15, 160), "crack": (0.5, 0.9, 230),
    "fall": (0.3, 0.1, 180), "splash": (0.95, 0.4, 320), "split": (0.3, 0.6, 200), "join": (0.5, 0.6, 180), "home": (0.55, 0.5, 600),
    "star": (0.12, 0.4, 90), "locked": (0.3, 0.35, 90)}

_FWD = ((0, 1), (1, 0), (0, -1), (-1, 0))        # grid direction that is "up the screen" per camera step
_RGT = ((1, 0), (0, -1), (-1, 0), (0, 1))


def rodrigues(axis, th):
    x, y, z = axis
    c, s = math.cos(th), math.sin(th)
    t = 1 - c
    return (t * x * x + c, t * x * y - s * z, t * x * z + s * y,
            t * x * y + s * z, t * y * y + c, t * y * z - s * x,
            t * x * z - s * y, t * y * z + s * x, t * z * z + c)


R_ID = T.IDENTITY
R_LIE_X = rodrigues((0, 0, -1), math.pi / 2)      # long axis (local y) -> world x
R_LIE_Z = rodrigues((1, 0, 0), math.pi / 2)       # long axis -> world z


def ease_tip(t):
    """Slow start, fast finish: the block hangs on its edge, then drops onto the next face."""
    return t * t * (1.6 - 0.6 * t)


def hull2(points):
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def clip_poly(poly, x0, z0, x1, z1):
    """Clip a convex polygon of (x, z) points to an axis-aligned rectangle."""
    for axis, value, keep_ge in ((0, x0, True), (0, x1, False), (1, z0, True), (1, z1, False)):
        if not poly:
            break
        out = []
        n = len(poly)
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            ain = a[axis] >= value if keep_ge else a[axis] <= value
            bin_ = b[axis] >= value if keep_ge else b[axis] <= value
            if ain:
                out.append(a)
            if ain != bin_:
                t = (value - a[axis]) / (b[axis] - a[axis])
                out.append((value, a[1] + (b[1] - a[1]) * t) if axis == 0 else (a[0] + (b[0] - a[0]) * t, value))
        poly = out
    return poly


def two_stars(par: int) -> int:
    """The most moves that still give two stars; the fewest there are give three."""
    return par + max(2, par // 2)


def stars_for(moves, par):
    return 3 if moves <= par else 2 if moves <= two_stars(par) else 1


def count(n: int, what: str) -> str:
    return f"{n} {what}{'' if n == 1 else 's'}"


def goals(i: int) -> tuple[str, str, str]:
    """What each star of a level is for."""
    return "Get home", count(two_stars(PARS[i]), "move"), f"{count(PARS[i], 'move')}, no hint"


@functools.lru_cache(maxsize=NLEVELS)
def moves_home(i: int) -> dict:
    """The fewest moves home from every state of a level."""
    return ways_home(LEVELS[i])


def lasting(seconds: float) -> str:
    s = int(seconds)
    return f"{s} s" if s < 60 else f"{s // 60}:{s % 60:02d}"


# what a tip explains, on the level where it is new
TIPS = {rules.FRAGILE: "Cracked floors break under the upright block: roll across them lying down.",
        rules.SOFT: "Round plates move the bridge of their colour. Anything that touches them will do.",
        rules.HARD: "Square plates need the whole block, standing upright.",
        rules.TELE: "The splitter parts the block into two cubes."}
FIRST = {kind: next(i for i, lv in enumerate(LEVELS) if any(k == kind for k, _g in lv.tiles.values())) for kind in TIPS}


def features(lv) -> str:
    """What is on a level's floors, in words."""
    kinds = {k for k, _g in lv.tiles.values()}
    names = ((rules.FRAGILE, "breaking floors"), (rules.SOFT, "round plates"), (rules.HARD, "square plates"), (rules.BRIDGE, "bridges"),
             (rules.TELE, "a splitter"))
    line = ", ".join(name for k, name in names if k in kinds) or "solid ground"
    return line[0].upper() + line[1:]


class Body:
    """One drawn solid (the block or a cube): centre, orientation matrix and a few animation knobs."""

    __slots__ = ("mesh", "c", "R", "L", "scale", "off_y", "vis", "tint", "spin")

    def __init__(self, mesh, length):
        self.mesh = mesh
        self.L = length
        self.c = (0.0, 0.0, 0.0)
        self.R = R_ID
        self.scale = 1.0
        self.off_y = 0.0
        self.vis = True
        self.tint = None
        self.spin = None


class Button:
    def __init__(self, key, icon, rect, label=""):
        self.key = key
        self.icon = icon
        self.rect = pygame.Rect(rect)
        self.label = label
        self.press = 0.0


class TumbleBlock(GameScene):
    _resume: tuple | None = None       # (scene id, level index): lets Retry skip the level select
    _owner = None                      # the scene that set it; a replaced scene must not clear its successor's value

    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.screen = "select"
        self.view = None                    # the engine window's 3D scene (view3d)
        self.view_size = (WIDTH, HEIGHT)    # pointer coordinates: the classic frame or UI pixels
        host = getattr(app, "engine", None)
        self.r3d = T.Renderer(light=(-0.45, -1.0, 0.5), ambient=0.5, diffuse=0.62, fog=(theme.BG, 40, 120))
        self.cam = T.Camera((0, 10, -10), fov=FOV)
        self._boards: dict[int, LevelView] = {}
        self.block_mesh = body_mesh(2.0, BLOCK_BODY, BLOCK_CAP, BLOCK_BAND)
        self.cube_meshes = [body_mesh(1.0, CUBE_COL[i], theme.mix(CUBE_COL[i], (255, 255, 255), 0.45),
                                      theme.mix(CUBE_COL[i], (0, 0, 0), 0.25)) for i in range(2)]
        self.block = Body(self.block_mesh, 2.0)
        self.cubes = [Body(self.cube_meshes[0], 1.0), Body(self.cube_meshes[1], 1.0)]
        self.arrow_mesh = self._make_arrow()
        self.switch_meshes: dict = {}
        rnd = random.Random(11)
        self.specks = [(rnd.random() * WIDTH, rnd.random() * HEIGHT, rnd.uniform(6, 22), rnd.choice((1, 2, 2)))
                       for _ in range(34)]
        self.cam_k = 0
        self.cam_yaw = YAW_OFF
        self.cam_target = (0.0, 0.0)
        self.cam_pos = (0.0, 0.0)
        self.cam_dist = 20.0
        self.sel = 0
        self.sel_t = 0.0
        self.toast = ""
        self.toast_t = 0.0
        self.buttons: list[Button] = []
        self._make_buttons()
        self.drag = None
        self.menu_t = 0.0
        self.level_time = 0.0
        self.undo_pop = 0.0
        self.cube_pop = [0.0, 0.0]
        self.merge_t = 0.0
        self._make_sounds()
        self._carry_over()
        if host is not None:
            from .view3d import TempleView

            self.native = True
            self.view_size = host.gfx.ui_size
            self.view = TempleView(host, self)
            self.particles.limit = 0        # dust, sparks and water are in the 3D scene instead
        self.sel = min(NLEVELS - 1, int(self.data.get("last", 0)))
        if self.sel > 0 and not self._unlocked(self.sel):
            self.sel = max(i for i in range(NLEVELS) if self._unlocked(i))
        res = TumbleBlock._resume
        if res and res[0] == id(self.app) and 0 <= res[1] < NLEVELS:
            self.load_level(res[1])
        else:
            self._enter_select()

    def _carry_over(self) -> None:
        """Saves from before the levels were put in order: what was won goes along with its level, once."""
        d = self.data
        won = d.get("levels")
        if not isinstance(won, dict):
            won = d["levels"] = {}
        if d.get("order") == levels.ORDER:
            return
        if won:
            d["open"] = levels.open_before(won)
            d["levels"] = levels.carried_over(won)
            d["last"] = levels.MOVED.get(d.get("last"), 0)
            d["seen"] = [self._stars(i) for i in range(NLEVELS)]        # none of these are news
        d["order"] = levels.ORDER
        self.save()

    # ------------------------------------------------------------------ the engine window
    def draw_gpu(self, gfx) -> None:
        """The engine window: the level and the HUD, or the level select (``view3d``)."""
        self.view_size = gfx.ui_size
        self.view.draw(gfx)

    def _tell(self, kind: str, **kw) -> bool:
        """Let the engine window's scene react to a moment; False in the classic window, which shows its own."""
        if self.view is None:
            return False
        self.view.event(kind, **kw)
        return True

    # ------------------------------------------------------------------ what it sounds and feels like
    def _make_sounds(self) -> None:
        a = self.audio
        for name, recipe in sound.SHOTS.items():
            a.define(name, recipe)
        a.warm(*sound.SOON)
        self._loops = sound.loops()
        a.prepare_loops(self._loops)
        self._ear = random.Random(random.random())      # what is heard has a chance of its own
        self._air: dict[str, float] = {}                # how loud each lake is just now
        self._far_t = self._ear.uniform(5.0, 9.0)
        self._soon: list = []                           # sounds on their way: [seconds, name, volume, pitch, pan]

    def place(self) -> str:
        """The lake that is up: the level's, or the one of the level looked at in the level select."""
        return sound.PLACES[LEVELS[self.sel if self.screen == "select" else self.idx].world]

    def feel(self, kind: str, k: float = 1.0) -> None:
        """Shake the gamepad for a moment, ``k`` as hard as it can be."""
        low, high, ms = RUMBLE[kind]
        self.input.rumble(low * k, high * k, ms)

    def jolt(self, k: float) -> None:
        """Shake the picture: only the classic window's, as in the engine's the floors give instead."""
        if self.view is None:
            self.shake.add(k)

    def hear(self, name: str, volume: float, pitch: float = 1.0, at=None, after: float = 0.0, cooldown: float = 0.0) -> None:
        """Play a sound, now or ``after`` some seconds, from where the floor ``at`` is in the picture."""
        pan = 0.0 if at is None else self._pan(at)
        if after > 0.0:
            self._soon.append([after, name, volume, pitch, pan])
        else:
            self.audio.play(name, volume, pitch=pitch, pan=pan, cooldown=cooldown)

    def _pan(self, cell) -> float:
        """How far to the left (-1) or the right (1) a floor is heard."""
        x, _, z = self.grid.center(cell)
        yaw = self.cam_yaw
        return clamp(((x - self.cam_pos[0]) * math.cos(yaw) - (z - self.cam_pos[1]) * math.sin(yaw)) / 9.0, -0.5, 0.5)

    def _touch(self, where: list, lies: str, power: float) -> None:
        """The block or a cube has come down on the floors ``where``, with ``lies`` (``sound.NOTE``) up: its weight, what it
        landed on, and the amber."""
        cube = lies in ("blue", "pink")
        k, at, tone = power * (0.62 if cube else 1.0), where[0], self._ear.uniform(0.96, 1.05)
        self.hear("tb_thud", 0.6 * k, tone * (1.35 if cube else 1.06 if lies == "stand" else 0.92), at)
        self.hear(sound.GROUND[self.place()], min(1.0, 0.8 * k), tone * (1.25 if cube else 1.0), at)
        self.hear("tb_ring", 0.3 * power, sound.NOTE[lies], at)

    def _sounds(self, dt: float) -> None:
        """What goes on and on: the air over the lake. Then something far off now and then, and whatever was on its way."""
        a, here = self.audio, self.place()
        self._air.setdefault(here, 0.0)
        for name in list(self._air):
            level = self._air[name] = approach(self._air[name], 1.0 if name == here else 0.0, dt * (0.8 if name == here else 1.2))
            if level > 0.0:
                a.loop(sound.air(name), self._loops[sound.air(name)], sound.BED_LEVEL[name] * level)
            elif name != here:
                del self._air[name]
        self._far_t -= dt
        if self._far_t <= 0.0 and not self.over:
            what, least, most = sound.FAR[here]
            self._far_t = self._ear.uniform(least, most)
            name, volume = self._ear.choice(what)
            pan = self._ear.uniform(-0.8, 0.8)
            self._tell("heard", what=name, pan=pan)
            a.play(name, volume, pitch=self._ear.uniform(0.95, 1.05), pan=pan)
        for it in self._soon:
            it[0] -= dt
        for _t, name, volume, pitch, pan in [it for it in self._soon if it[0] <= 0.0]:
            a.play(name, volume, pitch=pitch, pan=pan)
        self._soon = [it for it in self._soon if it[0] > 0.0]

    # ------------------------------------------------------------------ setup helpers
    def _make_arrow(self):
        """Flat hint arrow pointing along +z."""
        b = T.Mesh([(-0.16, 0, -0.3), (0.16, 0, -0.3), (0.16, 0, 0.12), (-0.16, 0, 0.12),
                    (-0.38, 0, 0.12), (0.38, 0, 0.12), (0, 0, 0.5)],
                   [(3, 2, 1, 0), (6, 5, 4)], [(255, 236, 140), (255, 236, 140)], orient=None, emissive=[True, True])
        return b

    def _make_buttons(self):
        s = 52
        cx, cy = 1166, 604
        self.buttons = [
            Button("up", "up", (cx - s // 2, cy - 54 - s // 2, s, s)),
            Button("down", "down", (cx - s // 2, cy + 54 - s // 2, s, s)),
            Button("left", "left", (cx - 54 - s // 2, cy - s // 2, s, s)),
            Button("right", "right", (cx + 54 - s // 2, cy - s // 2, s, s)),
            Button("rot_l", "undo", (64 - s // 2, 650 - s // 2, s, s), "Q"),
            Button("rot_r", "redo", (128 - s // 2, 650 - s // 2, s, s), "E"),
            Button("levels", "grid", (1232 - 22, 32, 44, 44), ""),
            Button("hint", "bulb", (1180 - 22, 32, 44, 44), "H"),
            Button("undo", "undo", (1128 - 22, 32, 44, 44), "U"),
            Button("restart", "restart", (1076 - 22, 32, 44, 44), "R"),
            Button("swap", "shuffle", (cx - 54 - 54 - s // 2 - 6, cy - s // 2, s, s), "Tab"),
        ]

    def _board(self, i) -> LevelView | None:
        """The classic window's picture of a level (the engine window makes its own)."""
        if self.view is not None:
            return None
        v = self._boards.get(i)
        if v is None:
            v = self._boards[i] = LevelView(LEVELS[i], LEVELS[i].lake)
            v.bridge_cells = self._bridge_info(v)
        return v

    @staticmethod
    def _bridge_info(view):
        """Per bridge tile: (cell, depth from solid ground, direction it extends along) for slide animations."""
        lv = view.level
        out: dict[int, list] = {}
        for g in lv.groups:
            members = {c for c, (k, gg) in lv.tiles.items() if k == rules.BRIDGE and gg == g}
            info = {}
            frontier = []
            for c in members:
                for dx, dz in DIRS:
                    nb = (c[0] - dx, c[1] - dz)
                    t = lv.tiles.get(nb)
                    if t is not None and not (t[0] == rules.BRIDGE and t[1] == g):
                        info[c] = (0, (dx, dz))
                        frontier.append(c)
                        break
            while frontier:
                nxt = []
                for c in frontier:
                    for dx, dz in DIRS:
                        nb = (c[0] + dx, c[1] + dz)
                        if nb in members and nb not in info:
                            info[nb] = (info[c][0] + 1, (dx, dz))
                            nxt.append(nb)
                frontier = nxt
            for c in members:
                info.setdefault(c, (0, (0, 1)))
            out[g] = [(c, d, v) for c, (d, v) in info.items()]
            out[g].sort(key=lambda it: it[1])
        return out

    # ------------------------------------------------------------------ progress data
    def _prog(self):
        return self.data.setdefault("levels", {})

    def _stars(self, i):
        e = self._prog().get(str(i))
        return int(e.get("stars", 0)) if isinstance(e, dict) else 0

    def _best_moves(self, i):
        e = self._prog().get(str(i))
        return int(e["moves"]) if isinstance(e, dict) and "moves" in e else None

    def _unlocked(self, i):
        before = self.data.get("open")                  # what was open before the levels were put in order stays open
        return i == 0 or self._stars(i - 1) > 0 or self._stars(i) > 0 or (isinstance(before, list) and i in before)

    def _total_stars(self):
        return sum(self._stars(i) for i in range(NLEVELS))

    # ------------------------------------------------------------------ screens
    def _enter_select(self):
        self.screen = "select"
        if self.view is not None:
            self.view.browse()
            stars, locks = self.view.menu.enter()
            for n, after in enumerate(stars[:8]):
                self.hear("tb_ring", 0.45, sound.SCALE[n], after=after)
            for after in locks[:1]:
                self.hear("tb_lock", 0.7, after=after)
        self.menu_t = 0.0
        TumbleBlock._resume = None
        self.particles.clear()

    def pause_actions(self):
        return [("Level select", "grid", self._to_select)] if self.screen == "play" else []

    def on_pause_request(self) -> bool:
        """Esc in the level select leaves the game: there is nothing to pause."""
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
        if TumbleBlock._owner is self:
            TumbleBlock._resume = None
            TumbleBlock._owner = None
        super().exit()
        if self.view is not None:
            self.view.release()

    def load_level(self, i):
        self.screen = "play"
        self.over = False
        self._results = None
        self.idx = i
        self.level = LEVELS[i]
        self.grid = Grid(self.level)
        self.board = self._board(i)
        self.par = PARS[i]
        self.data["last"] = i
        TumbleBlock._resume = (id(self.app), i)
        TumbleBlock._owner = self
        self.cam_k = 0
        self.cam_yaw = YAW_OFF
        self.cam_dist = max(15.0, self.grid.radius * 3.4)
        self.cam_pos = (self.grid.cx, self.grid.cz)
        self.level_time = 0.0
        self.tumbles = 0                    # falls since the level was opened (``falls``: since it was started)
        self.done: dict | None = None       # how the level was cleared, from the moment the block is home
        self.pick = 0                       # which of the ways on is chosen on the panel after that
        self.first_move = False
        self.hint = None
        self.hint_t = 0.0
        self.toast = ""
        self.particles.clear()
        self._restart_state(intro=True)
        self.save()
        if self.view is not None:
            self.view.enter(i)

    def _restart_state(self, intro=False):
        self._tell("start", intro=intro)
        self._soon.clear()
        lv = self.level
        self.state = lv.initial()
        self.active = 0
        self.moves = 0
        self.undos = self.hints = self.falls = 0
        self.undo: list = []
        self.queue: list = []               # rolls (and SWAP) that wait for the one before them
        self.holding: list = []             # the directions held down since they were pressed, the last one last: it may go on rolling, but not over an edge
        self.anim = None
        self.fall = None
        self.hops: list = []
        self.broken = None
        self.shards: list = []
        self.pulses: list = []
        self.merge_t = 0.0
        self.win_t = 0.0
        self.prog = {g: (1.0 if lv.start_mask >> g & 1 else 0.0) for g in lv.groups}
        self.flash_cells: dict = {}
        self.phase = "intro" if intro else "drop"
        self.plat_rise = 0.0 if intro else 1.0
        self._drop([self.block, *self.cubes])

    def _drop(self, bodies: list) -> None:
        """The block, or a cube, comes down from above to where it is now."""
        self.phase_t = 0.0
        self._dropped = False
        self.hint = None
        self._sync_bodies()
        self.dropping = [b for b in bodies if b.vis]
        for b in self.dropping:
            b.off_y = 9.0

    def landing(self) -> list:
        """The floors that what comes down from above comes down on."""
        there = list(cells(self.state))
        return there if self.state[0] == 0 else [there[self.cubes.index(b)] for b in self.dropping]

    def _step_back(self) -> None:
        """After a fall: one step back, as undo would have done, and down it comes again."""
        fell = self.fall["body"]
        self._tell("back")
        self.state, self.active, moves = self.undo.pop()
        self._count(moves)
        self.queue.clear()
        self.holding.clear()
        self.fall = self.broken = None
        self.pulses.clear()
        self.prog = {g: (1.0 if self.state[-1] >> g & 1 else 0.0) for g in self.level.groups}
        self.phase = "drop"
        self._drop([fell])

    # ------------------------------------------------------------------ poses
    def _pose(self, state, which=0):
        """Canonical (centre, matrix) of the block (merged) or of cube ``which``."""
        v = self.grid
        if state[0] == 0:
            _, x, z, o, _m = state
            if o == STAND:
                px, _, pz = v.center((x, z))
                return (px, 1.0, pz), R_ID
            if o == LIE_X:
                a, _, pz = v.center((x, z))
                return (a + 0.5, HALF, pz), R_LIE_X
            px, _, a = v.center((x, z))
            return (px, HALF, a + 0.5), R_LIE_Z
        cx, _, cz = v.center((state[1 + 2 * which], state[2 + 2 * which]))
        return (cx, HALF, cz), R_ID

    def _sync_bodies(self):
        st = self.state
        if st[0] == 0:
            self.block.c, self.block.R = self._pose(st)
            self.block.vis = True
            for c in self.cubes:
                c.vis = False
        else:
            self.block.vis = False
            for i, c in enumerate(self.cubes):
                c.c, c.R = self._pose(st, i)
                c.vis = True
        for b in (self.block, *self.cubes):
            b.scale = 1.0
            b.off_y = 0.0
            b.tint = None
            b.spin = None

    def _active_body(self):
        return self.block if self.state[0] == 0 else self.cubes[self.active]

    # ------------------------------------------------------------------ input -> grid direction
    def _grid_dir(self, screen_dir):
        k = self.cam_k % 4
        f, r = _FWD[k], _RGT[k]
        vec = {UP: f, DOWN: (-f[0], -f[1]), LEFT: (-r[0], -r[1]), RIGHT: r}[screen_dir]
        return DIRS.index(vec)

    def _screen_dir_of(self, d):
        """Inverse of _grid_dir: which arrow does grid direction ``d`` correspond to right now."""
        for s in (UP, DOWN, LEFT, RIGHT):
            if self._grid_dir(s) == d:
                return s
        return UP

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
            return                          # the lake is still being made: the game waits until it shows
        else:
            self._update_play(dt)

    # -- select screen
    def _update_select(self, dt):
        inp = self.input
        self.menu_t += dt
        self.toast_t = max(0.0, self.toast_t - dt)
        cols = 6
        moved = False
        for act, dx, dy in (("left", -1, 0), ("right", 1, 0), ("up", 0, -1), ("down", 0, 1)):
            if inp.nav(act):
                i = self.sel + dx + dy * cols
                if 0 <= i < NLEVELS and (dy or self.sel // cols == i // cols):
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
            elif touch and i is not None and i != self.sel:     # a finger can't hover: the first tap only shows the level
                self.sel, self.sel_t = i, 0.0
                self.audio.play("tick", 0.6)
                i = None
            if i is not None:
                self.sel = i
                self._start_selected()
                return
        if inp.pressed("confirm") or inp.pressed("action"):
            self._start_selected()

    def _card_rect(self, i):
        if self.view is not None:
            return self.view.menu.press_rect(i)
        row, col = divmod(i, 6)
        return pygame.Rect(56 + col * 104, 196 + row * 118 + 28, 94, 80)

    def _card_at(self, pos):
        for i in range(NLEVELS):
            if self._card_rect(i).collidepoint(pos):
                return i
        return None

    def _start_selected(self):
        if not self._unlocked(self.sel):
            self.audio.play("error", 0.5)
            self.feel("locked")
            self.shake.add(0.06)
            self._tell("locked", level=self.sel)
            self._say(f"Clear {LEVELS[self.sel - 1].name} first")
            return
        self.audio.play("click", 0.8)
        self.load_level(self.sel)

    def _say(self, text, secs=1.8):
        self.toast = text
        self.toast_t = secs

    # -- play screen
    def _update_play(self, dt):
        self.toast_t = max(0.0, self.toast_t - dt)
        for b in self.buttons:
            b.press = max(0.0, b.press - dt * 6)
        if not self.over:
            self.level_time += dt
        self.phase_t += dt
        self._read_input(dt)
        self._update_bridges(dt)
        self._update_phase(dt)
        self._update_fx(dt)
        self._update_camera(dt)

    def _pad(self, button: int) -> bool:
        """Whether a button of the gamepad has just been pressed."""
        return not self.input.consumed and button in self.input.pressed_pad

    def key(self, what: str) -> str:
        """The key or the gamepad's button for something; empty for a mouse or a finger."""
        return KEYS.get(self.input.last_device, {}).get(what, "")

    def how_to_swap(self) -> str:
        device = self.input.last_device
        return {"touch": "Tap a cube to steer it", "mouse": "Click a cube to steer it"}.get(device) or f"{self.key('swap')} steers the other cube"

    def _read_input(self, dt):
        inp = self.input
        if self.over or self.phase == "win":
            self.drag = None
            return
        self.holding = [act for act in self.holding if inp.held(act)]
        for act, s in (("up", UP), ("down", DOWN), ("left", LEFT), ("right", RIGHT)):
            if inp.pressed(act):
                self.holding = [a for a in self.holding if a != act] + [act]
                self._queue_dir(self._grid_dir(s))
            elif inp.nav(act) and self.holding[-1:] == [act] and not self.queue and self._holds(self._grid_dir(s)):
                self._queue_dir(self._grid_dir(s))
        if inp.key_pressed(pygame.K_q) or self._pad(PAD_LB):
            self._rotate(-1)
        if inp.key_pressed(pygame.K_e) or self._pad(PAD_RB):
            self._rotate(1)
        if inp.key_pressed(pygame.K_TAB) or inp.key_pressed(pygame.K_SPACE) or self._pad(PAD_A):
            self._swap_cube()
        if inp.key_pressed(pygame.K_u) or inp.key_pressed(pygame.K_z) or self._pad(PAD_B):
            self._undo()
        if inp.pressed("restart"):
            self._restart()
        if inp.key_pressed(pygame.K_h) or self._pad(PAD_X):
            self._show_hint()
        if inp.key_pressed(pygame.K_l) or inp.key_pressed(pygame.K_BACKSPACE) or self._pad(PAD_Y):
            self._to_select()
            return
        self._read_pointer()

    def _read_pointer(self):
        inp = self.input
        pos = inp.mouse_pos
        if inp.clicked(1) and self.view is not None and self.view.hud.on_pause(pos):
            self.drag = None
            self.app.auto_pause()
            return
        if inp.clicked(1):
            hit = next((b for b in self.buttons if self._button_on(b) and self._button_rect(b).collidepoint(pos)), None)
            if hit is not None:
                self._press_button(hit)
                self.drag = None
            else:
                self.drag = [pos, pos, 0.0]
        if self.drag and inp.mouse_down(1) and self.drag[2] == 0.0:
            (ox, oy), _p, _t = self.drag
            dx, dy = pos[0] - ox, pos[1] - oy
            if math.hypot(dx, dy) >= 40 * self.view_size[1] / HEIGHT:
                # one roll per swipe: the stroke is spent once it fires
                s = (RIGHT if dx > 0 else LEFT) if abs(dx) > abs(dy) else (DOWN if dy > 0 else UP)
                self._queue_dir(self._grid_dir(s))
                self.drag[2] = 1.0
        if self.drag and inp.mouse_up(1):
            if self.drag[2] == 0.0:
                self._tap_world(pos)
            self.drag = None

    def _button_on(self, b):
        if b.key == "swap":
            return self.state[0] == 1
        return self.view is None or self.view.hud.has(b.key)

    def _button_rect(self, b):
        return b.rect if self.view is None else self.view.hud.button_rect(b.key)

    def _press_button(self, b):
        b.press = 1.0
        self.audio.play("click", 0.5)
        k = b.key
        if k in ("up", "down", "left", "right"):
            self._queue_dir(self._grid_dir({"up": UP, "down": DOWN, "left": LEFT, "right": RIGHT}[k]))
        elif k == "rot_l":
            self._rotate(-1)
        elif k == "rot_r":
            self._rotate(1)
        elif k == "undo":
            self._undo()
        elif k == "restart":
            self._restart()
        elif k == "hint":
            self._show_hint()
        elif k == "swap":
            self._swap_cube()
        elif k == "levels":
            self._to_select()

    def _tap_world(self, pos):
        """A tap on a cube selects it."""
        if self.state[0] != 1:
            return
        best, hit = 46.0 * self.view_size[1] / HEIGHT, None
        for i, c in enumerate(self.cubes):
            p = self.r3d.project((c.c[0], c.c[1], c.c[2])) if self.view is None else self.view.over(c)
            if p and math.hypot(p[0] - pos[0], p[1] - pos[1]) < best:
                best, hit = math.hypot(p[0] - pos[0], p[1] - pos[1]), i
        if hit is not None and hit != (self.active + self.queue.count(SWAP)) % 2:
            self._swap_cube()

    def _waiting(self) -> int:
        """How many rolls wait for the one before them."""
        return len(self.queue) - self.queue.count(SWAP)

    def _queue_dir(self, d):
        if self._waiting() < WAITING:
            self.queue.append(d)
        self.first_move = True

    def _holds(self, d) -> bool:
        """Whether a key that is held down rolls on: never into the lake, only a new press does that."""
        if self.phase not in ("idle", "roll"):
            return False
        there = self.anim["res"] if self.phase == "roll" else None
        if there is not None and (there.fell or there.won or there.split or there.merged):
            return False
        r = step(self.level, there.state if there is not None else self.state, d, self.active)
        return r is not None and not r.fell

    def _next_roll(self) -> None:
        """Whatever waits, one after another."""
        while self.queue and self.phase == "idle":
            d = self.queue.pop(0)
            if d == SWAP:
                self._swap_cube(now=True)
            elif not self._start_roll(d):
                self.queue.clear()                      # it bumped into the other cube: what was to follow would go wrong

    def _rotate(self, k):
        self.cam_k += k
        self.audio.play("whoosh", 0.25, pitch=1.2, cooldown=0.1)

    def _set_active(self, i):
        self.active = i
        self.hint = None
        self.hear("tb_pick", 0.7, sound.NOTE[("blue", "pink")[i]], cells(self.state)[i])
        self.cube_pop = [0.0, 0.0]
        self.cube_pop[i] = 1.0

    def _swap_cube(self, now: bool = False):
        if self.queue and not now:                      # the other cube's turn comes after the rolls that wait
            if self.queue[-1] == SWAP:
                self.queue.pop()                        # and back again
            else:
                self.queue.append(SWAP)
        elif self.state[0] == 1:
            self._set_active(1 - self.active)

    # ------------------------------------------------------------------ actions
    def _restart(self):
        if self.phase in ("intro", "win"):
            return
        self.audio.play("whoosh", 0.4)
        self._restart_state(intro=False)

    def _undo(self):
        self.queue.clear()                              # first of all, whatever has not happened yet
        if self.phase != "idle" or not self.undo:
            if self.phase == "idle":
                self._say("Nothing to undo")
            return
        was = self.state
        st, act, moves = self.undo.pop()
        self.state = st
        self.active = act
        self._count(moves)
        self.undos += 1
        self.hint = None
        self._sync_bodies()
        self._tell("undo", before=was)
        self.undo_pop = 1.0
        self.hear("tb_undo", 0.7, at=cells(st)[0])
        self.feel("undo")
        for b in self._bodies():
            sp = self._screen_of((b.c[0], b.c[1] * 0.5, b.c[2]))
            if sp:
                self.particles.emit(sp[0], sp[1], 8, (230, 240, 255), speed=(40, 150), life=(0.2, 0.45), size=(2, 4),
                                    drag=3.0)

    def worth(self, moves: int) -> int:
        """The stars for getting home with so many moves. The third is for who finds the shortest way without a hint."""
        return min(stars_for(moves, self.par), 2 if self.hints else 3)

    def hint_costs(self) -> bool:
        """Whether a hint takes the third star: the first one does, also after too many moves, for those can be taken back."""
        return not self.hints and self._stars(self.idx) < 3

    def _count(self, moves: int, hints: int = 0) -> None:
        """So many moves have been made, and hints asked for. A star goes with the first move too many for it, and comes back when that
        is undone; the one that a hint costs comes back when the level is started again."""
        was = self.worth(self.moves)
        self.moves = moves
        self.hints += hints
        now = self.worth(moves)
        if now != was:
            self.hear("tb_ring", 0.5, 1.5 if now > was else 0.75, after=0.12)
            self._tell("star", stars=now)

    def _bodies(self):
        return [self.block] if self.state[0] == 0 else self.cubes

    def _show_hint(self):
        if self.phase != "idle":
            return
        path = solve(self.level, self.state)
        if not path:
            self._say("No way forward from here: undo or restart")
            self.hint = None
            return
        cube, d = path[0]
        self.hint = (cube, d)
        price = " The third star is gone until you start again." if self.hint_costs() else ""
        self._count(self.moves, hints=1)
        self.hint_t = 0.0
        self.hear("tb_hint", 0.7, at=cells(self.state)[cube or 0])
        if cube is not None and cube != self.active:
            key = self.key("swap")
            self._say(f"Hint: the other cube goes first{f' ({key})' if key else ''}.{price}", 4.0 if price else 2.4)
        else:
            self._say(f"Hint: {count(len(path), 'move')} to go.{price}", 4.0 if price else 2.4)

    def _start_roll(self, d):
        st = self.state
        which = self.active if st[0] == 1 else 0
        res = step(self.level, st, d, which)
        if res is None:
            self.hear("tb_bump", 0.7, self._ear.uniform(0.95, 1.06), cells(st)[which], cooldown=0.1)
            self.feel("blocked")
            self.jolt(0.08)
            self._tell("blocked", d=d, which=which)
            return False
        self.undo.append((st, self.active, self.moves))
        self._count(self.moves + 1)
        self.hint = None
        body = self._active_body()
        if st[0] == 0:
            nx, nz, no = rules._roll_block(st[1], st[2], st[3], d)
            raw = (0, nx, nz, no, st[-1])
        else:
            dx, dz = DIRS[d]
            a = (st[1] + dx, st[2] + dz) if which == 0 else (st[1], st[2])
            b = (st[3], st[4]) if which == 0 else (st[3] + dx, st[4] + dz)
            raw = (1, a[0], a[1], b[0], b[1], st[-1])
        c0, R0 = body.c, body.R
        c1, R1 = self._pose(raw, which)
        fp = cells(st) if st[0] == 0 else (cells(st)[which],)
        xs = [self.grid.center(c)[0] for c in fp]
        zs = [self.grid.center(c)[2] for c in fp]
        dx, dz = DIRS[d]
        px = (max(xs) + 0.5) if dx > 0 else (min(xs) - 0.5) if dx < 0 else c0[0]
        pz = (max(zs) + 0.5) if dz > 0 else (min(zs) - 0.5) if dz < 0 else c0[2]
        self.anim = dict(body=body, t=0.0, d=d, c0=c0, R0=R0, c1=c1, R1=R1, pivot=(px, 0.0, pz), axis=(dz, 0.0, -dx),
                         res=res, raw=raw, which=which)
        self._tell("roll", d=d, which=which)
        self.phase = "roll"
        self.phase_t = 0.0
        self.hear("tb_tick", 0.4, self._ear.uniform(0.92, 1.1) * (1.0 if st[0] == 0 else 1.3), fp[0], cooldown=0.03)
        return True

    # ------------------------------------------------------------------ phases
    def _update_phase(self, dt):
        ph = self.phase
        if ph == "intro":
            if self.plat_rise == 0.0 and (self.view is None or self.view.rises()):       # not before: the lake may still be loading
                self.audio.play("tb_rising", 0.8)
            self.plat_rise = clamp(max(1e-6, self.phase_t) / 0.75)
            self._update_drop(dt, 0.3)
            if self.phase_t > 1.0:
                self.phase = "idle"
        elif ph == "drop":
            self._update_drop(dt, 0.0)
            if self.phase_t > 0.6:
                self.phase = "idle"
        elif ph == "roll":
            self._update_roll(dt)
        elif ph == "fall":
            self._update_fall(dt)
        elif ph == "hop":
            self._update_hops(dt)
        elif ph == "win":
            self._update_win(dt)
        self._next_roll()

    def _update_drop(self, dt, delay):
        """Bodies fall in from above and land with a thud."""
        t = self.phase_t - delay
        there = self.landing()
        for b in self.dropping:
            if t <= 0:
                b.off_y = 9.0
                continue
            g = 70.0
            y = 9.0 - 0.5 * g * t * t
            if y <= 0:
                b.off_y = 0.0
                if not self._dropped:
                    self._dropped = True
                    self._impact(there, 0.6)
                    self._touch(there, "stand", 1.4)
                    self.feel("drop")
            else:
                b.off_y = y

    def _update_roll(self, dt):
        a = self.anim
        a["t"] += dt / ROLL_TIME * (1.0 + 0.5 * min(WAITING, self._waiting()))
        t = clamp(a["t"])
        e = ease_tip(t)
        th = e * math.pi / 2
        Rt = rodrigues(a["axis"], th)
        px, py, pz = a["pivot"]
        c0 = a["c0"]
        rel = (c0[0] - px, c0[1] - py, c0[2] - pz)
        rot = T.mat_apply(Rt, rel)
        # correct the small difference between a pivot rotation and the exact tile pose so the block never pops
        end_rot = T.mat_apply(rodrigues(a["axis"], math.pi / 2), rel)
        c1 = a["c1"]
        corr = (c1[0] - (px + end_rot[0]), c1[1] - (py + end_rot[1]), c1[2] - (pz + end_rot[2]))
        body = a["body"]
        body.c = (px + rot[0] + corr[0] * e, py + rot[1] + corr[1] * e, pz + rot[2] + corr[2] * e)
        body.R = T.mat_mul(Rt, a["R0"])
        if t >= 1.0:
            body.c, body.R = c1, a["R1"]
            self.anim = None
            self._tell("landed", roll=a, whole=body is self.block)
            self._land(a)

    def _land(self, a):
        res = a["res"]
        body = a["body"]
        self.state = res.state
        if res.fell:
            self._begin_fall(a)
            return
        self.phase = "idle"
        self.phase_t = 0.0
        raw_cells = list(cells(a["raw"])) if a["raw"][0] == 0 else [cells(a["raw"])[a["which"]]]
        self._impact(raw_cells, 0.5)
        lies = ("blue", "pink")[a["which"]] if a["raw"][0] == 1 else "stand" if a["raw"][3] == STAND else "lie"
        self._touch(raw_cells, lies, 1.0)
        self.feel(lies if a["raw"][0] == 0 else "cube")
        self.jolt(0.05)
        thin = [c for c in raw_cells if self.level.tiles[c][0] == rules.FRAGILE]
        if thin:                                        # it holds, as long as nothing stands on it
            self.hear("tb_creak", 0.8, self._ear.uniform(0.92, 1.08), thin[0], after=0.05)
            self.feel("creak")
            self._tell("creak", cells=thin)
        self._pop(body)
        if res.toggled:
            self._toggled(res.toggled, raw_cells)
        if res.split:
            self._begin_split(body, res, cells(a["raw"])[0])
        elif res.merged:
            self._merge(res, a["raw"])
        elif res.won:
            self._begin_win()

    def _pop(self, body):
        self.undo_pop = 0.6

    def _impact(self, cell_list, power):
        """Dust puffs at the contact cells."""
        self._tell("impact", cells=cell_list, power=power)
        for c in cell_list:
            x, _, z = self.grid.center(c)
            sp = self._screen_of((x, 0.05, z))
            if not sp:
                continue
            n = 5 if self.reduced_motion else 9
            col = theme.mix(self.board.pal["top"][0], (255, 255, 255), 0.5)
            self.particles.emit(sp[0], sp[1], n, col, speed=(30, 120), angle=(180, 360), life=(0.25, 0.55),
                                size=(2, 4.5), gravity=-60, drag=3.5, spread=18)

    def _screen_of(self, p):
        """Where a point of the level is in the classic window (None in the engine window: its effects are 3D)."""
        if self.view is not None:
            return None
        q = self.r3d.project(p)
        return None if q is None else (q[0], q[1])

    # -- switches and bridges
    def _toggled(self, groups, cell_list):
        mask = self.state[-1]
        self._tell("toggled", groups=groups, cells=cell_list)
        for g in groups:
            up, there = mask >> g & 1, self._bridge_at(g)
            plate = next((c for c in cell_list if self.level.tiles[c][1] == g and self.level.tiles[c][0] in (rules.SOFT, rules.HARD)), cell_list[0])
            self.hear("tb_press", 0.75, sound.PLATE[g], plate)
            ice = self.place() == "frost"
            self.hear("tb_slide", 0.7 if ice else 0.5, 1.0 if up else 0.86, there, after=0.06)
            if not ice:                                 # where there is water for its pillars to come out of
                self.hear("tb_pour" if up else "tb_gulp", 0.8, at=there, after=0.1)
            self.pulses.append([g, 0.0])
        self.feel("plate")
        for (cell, (k, g)) in ((c, self.level.tiles[c]) for c in cell_list):
            if k in (rules.SOFT, rules.HARD) and g in groups:
                x, _, z = self.grid.center(cell)
                sp = self._screen_of((x, 0.1, z))
                if sp:
                    col = GROUP[g]
                    self.particles.emit(sp[0], sp[1], 7, col, speed=(60, 190), angle=(200, 340), life=(0.3, 0.6),
                                        size=(2, 4), gravity=240, drag=2.5, kind="square")
                    self.floaters.add(sp[0], sp[1] - 40, "Bridge " + ("open" if mask >> g & 1 else "closed"), col, 15, 1.0, 26)
        self.hint = None

    def _bridge_at(self, g):
        """The floor in the middle of the bridges of group ``g``."""
        spans = [c for c, (k, gg) in self.level.tiles.items() if k == rules.BRIDGE and gg == g]
        mid = [sum(c[i] for c in spans) / max(1, len(spans)) for i in (0, 1)]
        return min(spans, key=lambda c: math.dist(c, mid), default=self.level.start)

    def _update_bridges(self, dt):
        mask = self.state[-1] if self.state else 0
        for g in self.prog:
            target = 1.0 if mask >> g & 1 else 0.0
            p = self.prog[g]
            if p != target:
                self.prog[g] = clamp(p + (dt / 0.8 if target > p else -dt / 0.8))
                if self.prog[g] >= 1.0:                 # it is up, and stays
                    self.hear("tb_lock", 0.7, self._ear.uniform(0.95, 1.05), self._bridge_at(g), cooldown=0.05)
                    self.feel("bridge")
                    self._tell("bridged", group=g)
        self.pulses = [[g, t + dt] for g, t in self.pulses if t + dt < 0.8]

    # -- falling
    def _begin_fall(self, a):
        res = a["res"]
        body = a["body"]
        d = a["d"]
        dx, dz = DIRS[d]
        fwd = (math.sin(self.cam_yaw), math.cos(self.cam_yaw))
        away = dx * fwd[0] + dz * fwd[1]
        self.fall = dict(t=0.0, body=body, d=d, why=res.why, vy=0.0, away=away, axis=a["axis"], v=(dx * 1.6, dz * 1.6), wet=False)
        self.phase = "fall"
        self.phase_t = 0.0
        self.jolt(0.12)
        if res.why == "fragile":
            self.broken = (self.state[1], self.state[2])
            self._tell("fall", roll=a)
            self.hear("tb_crack", 0.95, at=self.broken)
            self.hear("tb_crumbs", 0.8, at=self.broken, after=0.55)
            self.feel("crack")
            x, _, z = self.grid.center(self.broken)
            for _ in range(7):
                self.shards.append([x + random.uniform(-0.3, 0.3), 0.0, z + random.uniform(-0.3, 0.3),
                                    random.uniform(-1.2, 1.2), random.uniform(1.0, 3.0), random.uniform(-1.2, 1.2),
                                    random.uniform(0, 6), random.uniform(-6, 6), 0.0])
            sp = self._screen_of((x, 0.2, z))
            if sp:
                self.particles.emit(sp[0], sp[1], 9, self.board.pal["frag"], speed=(60, 220), angle=(200, 340),
                                    life=(0.3, 0.7), size=(2, 5), gravity=420, drag=1.5, kind="square")
        else:
            self._tell("fall", roll=a)
            self.hear("tb_fall", 0.6, at=cells(a["raw"])[a["which"] if a["raw"][0] == 1 else 0])
            self.feel("fall")

    def _update_fall(self, dt):
        f = self.fall
        f["t"] += dt
        body = f["body"]
        f["vy"] += 24.0 * dt
        x, y, z = body.c
        straight = f["why"] == "fragile"
        vx, vz = f["v"]
        if not straight:
            body.c = (x + vx * dt, y - f["vy"] * dt, z + vz * dt)
            body.R = T.mat_mul(rodrigues(f["axis"], 3.2 * dt), body.R)
        else:
            body.c = (x, y - f["vy"] * dt * 0.8, z)
            body.R = T.mat_mul(rodrigues((0, 1, 0), 0.8 * dt), body.R)
        k = clamp(1.0 - (f["t"] - 0.35) / 0.5)
        body.tint = (int(255 * k), int(255 * k), int(255 * k))
        if not f["wet"] and self.view is not None and self.view.sunk():        # (there is no lake under the classic window's floors)
            f["wet"] = True
            whole = self.state[0] == 0
            self.hear("tb_ice" if self.place() == "frost" else "tb_splash", 0.95 if whole else 0.7, 1.0 if whole else 1.2, cells(self.state)[0 if whole else self.active])
            self.feel("splash", 1.0 if whole else 0.6)
            self._tell("splash", size=1.0 if whole else 0.7)
        if f["t"] > 0.95:
            self.falls += 1
            self.tumbles += 1
            self._step_back()
            if f["why"] == "fragile":
                self._say("Cracked floors only hold the block lying down", 3.0)
            else:
                self._say("Over the edge! One step back", 1.8)
            self.audio.play("whoosh", 0.35)

    # -- split / merge
    def _begin_split(self, body, res, cell):
        v = self.grid
        mid = body.c
        self._tell("split", cell=cell)
        self.holding.clear()                                # a key still held was meant for the whole block
        body.vis = False
        self.hops = []
        self.hear("tb_split", 0.85, at=cell)
        self.feel("split")
        self.flash.trigger(theme.mix(self._pal()["tele"], (255, 255, 255), 0.4), 0.18)
        sp = self._screen_of((mid[0], 0.6, mid[2]))
        if sp:
            self.particles.emit(sp[0], sp[1], 14, self.board.pal["tele"], speed=(80, 260), life=(0.3, 0.7), size=(2, 5),
                                drag=2.5)
        for i, c in enumerate(self.cubes):
            cell = (res.state[1 + 2 * i], res.state[2 + 2 * i])
            tx, _, tz = v.center(cell)
            c.vis = True
            c.off_y = 0.0
            c.c = (mid[0], 0.6, mid[2])
            c.R = R_ID
            c.scale = 0.6
            self.hops.append(dict(i=i, t=-0.08 * i, a=(mid[0], 0.6, mid[2]), b=(tx, HALF, tz)))
        self.phase = "hop"
        self.phase_t = 0.0
        self.active = 0

    def _update_hops(self, dt):
        done = True
        for h in self.hops:
            h["t"] += dt / 0.5
            t = clamp(h["t"])
            if t < 1.0:
                done = False
            e = out_cubic(t)
            c = self.cubes[h["i"]]
            ax, ay, az = h["a"]
            bx, by, bz = h["b"]
            c.c = (lerp(ax, bx, e), lerp(ay, by, t) + 2.0 * 4 * t * (1 - t), lerp(az, bz, e))
            c.scale = lerp(0.6, 1.0, out_back(t))
            if t >= 1.0 and not h.get("landed"):
                h["landed"] = True
                c.c = (bx, by, bz)
                c.scale = 1.0
                there = [(int(round(bx - 0.5 - self.grid.ox)), int(round(bz - 0.5 - self.grid.oz)))]
                self._impact(there, 0.4)
                self._touch(there, ("blue", "pink")[h["i"]], 1.1)
                self.feel("cube")
        if done:
            self.hops = []
            self.phase = "idle"
            self.phase_t = 0.0
            self.jolt(0.04)
            self._say(f"Two cubes! {self.how_to_swap()}; side by side they join again", 4.0)

    def _merge(self, res, raw):
        """``raw``: the two cubes where they touch, before they are one block again."""
        self._sync_bodies()
        self.holding.clear()                                # a key still held was meant for one cube
        self._tell("merge", state=res.state, before=raw)
        self.block.scale = 1.0
        self.merge_t = 1.0
        self.toast_t = 0.0                                  # what was said about two cubes is no use any more
        self.hear("tb_join", 0.8, at=cells(res.state)[0])
        self.feel("join")
        for c in cells(res.state):
            x, _, z = self.grid.center(c)
            sp = self._screen_of((x, 0.6, z))
            if sp:
                self.particles.emit(sp[0], sp[1], 6, (255, 255, 255), speed=(50, 170), life=(0.25, 0.5), size=(2, 4),
                                    drag=3.0)
        self.flash.trigger((255, 255, 255), 0.08)
        self.active = 0

    # -- the end of a level
    def _begin_win(self):
        self.phase = "win"
        self.phase_t = 0.0
        self.win_t = 0.0
        self._record()
        self.hear("tb_home", 0.8, at=self.level.goal)
        self.feel("home")
        self._tell("win")
        gx, _, gz = self.grid.center(self.level.goal)
        sp = self._screen_of((gx, 0.2, gz))
        if sp:
            self.particles.burst(sp[0], sp[1], (255, 214, 100), 20, 1.0, glow=False,
                                 colors=[(255, 214, 100), (255, 255, 255), self.board.pal["accent"]])
        self.flash.trigger((255, 230, 160), 0.18)

    def _record(self):
        """The block is home: what it was worth is saved there and then, whatever happens next."""
        i, left = self.idx, moves_home(self.idx)
        way = [left.get(st, 0) for st, _active, _moves in self.undo] + [0]          # how far it was from home, move by move
        had, before, stars = self._stars(i), self._best_moves(i), self.worth(self.moves)
        self.done = dict(stars=stars, had=had, moves=self.moves, before=before, new_best=before is None or self.moves < before,
                         closer=[b < a for a, b in zip(way, way[1:], strict=False)])
        self._prog()[str(i)] = dict(moves=self.moves if before is None else min(self.moves, before), stars=max(stars, had))
        self.save()

    def ending(self) -> tuple[str, str]:
        """How the level went, in a few words, and what would make the next try better."""
        d = self.done
        if d["stars"] == 3:
            title = "Every star" if self.undos or self.falls else "Flawless"
            if d["before"] is None or d["before"] == d["moves"]:
                return title, "There is no shorter way."
            return title, f"{count(d['before'] - d['moves'], 'move')} fewer than ever before. There is no shorter way."
        if d["moves"] <= self.par:
            return "Well rolled", f"The shortest way, with {count(self.hints, 'hint')}. The third star is for finding it without."
        left = f"You left the shortest way at move {d['closer'].index(False) + 1}."
        if d["stars"] == 1:
            return "Home at last", f"{count(d['moves'] - two_stars(self.par), 'move')} fewer for the second star. {left}"
        return "Well rolled", f"{count(d['moves'] - self.par, 'move')} fewer{' and no hint' if self.hints else ''} for the third star. {left}"

    def _update_win(self, dt):
        was = self.win_t
        self.win_t += dt
        t = self.win_t
        b = self.block
        gx, _, gz = self.grid.center(self.level.goal)
        k = clamp(t / 0.7)
        e = k * k
        b.c = (gx, 1.0 * (1 - e) * 1.0 + 0.0, gz)
        b.scale = max(0.001, 1.0 - e)
        if self.view is None:
            if t > 1.15 and not self.over:
                self._finish_level(0.5)
            return
        if t > DONE and not self.over:
            self._finish_level(math.inf)            # the panel over the level says it all, and asks where to go
        for i, at in enumerate(STARS_AT[:self.done["stars"]]):
            if was < at <= t:
                self.hear("tb_ring", 0.8, sound.SCALE[2 * i])
                self.feel("star", 1.0 + 0.4 * i)
        if self.over:
            self._choose()

    @property
    def toast_corner(self) -> bool:
        """Trophies are told in the corner while that panel is up."""
        return self.over

    def choices(self) -> tuple:
        """Where one can go from a finished level, in the engine window; the first is what most will want."""
        return ("next", "again", "levels") if self.idx + 1 < NLEVELS else ("levels", "again")

    def _choose(self):
        inp, ways = self.input, self.choices()
        rects = [self.view.hud.choice_rect(k) for k in ways]
        if self.win_t > STARS_AT[0]:                # (whoever is still rolling hasn't seen them yet)
            turn = inp.nav("right") - inp.nav("left")
            if turn and 0 <= self.pick + turn < len(ways):
                self.pick += turn
                self.audio.play("tick", 0.6)
        over = next((k for k, r in enumerate(rects) if r.collidepoint(inp.mouse_pos)), None)
        if inp.mouse_moved and inp.last_device == "mouse" and over is not None and over != self.pick:
            self.pick = over
            self.audio.play("hover", 0.5, cooldown=0.04)
        go = None
        if inp.pressed("restart"):
            go = "again"
        elif inp.pressed("back") or inp.key_pressed(pygame.K_l) or self._pad(PAD_Y):
            go = "levels"
        elif inp.pressed("confirm"):
            go = ways[self.pick]
        elif inp.clicked(1) and over is not None and self.win_t > CLICKS:
            go = ways[over]
        if go is None:
            return
        self.audio.play("click", 0.8)
        if go == "levels":
            self._to_select()
        else:
            self._next(self.idx + (go == "next"))

    def _finish_level(self, delay: float):
        """The run is over and counted; the shared results follow after ``delay``."""
        i, d = self.idx, self.done
        total = self._total_stars()
        self.score = total
        self.unlock("first_clear")
        if d["stars"] == 3 and self.undos == 0 and self.falls == 0:
            self.unlock("par_clear")
        cleared = sum(1 for n in range(NLEVELS) if self._stars(n) > 0)
        if cleared >= 12:
            self.unlock("halfway")
        if cleared >= NLEVELS:
            self.unlock("all_clear")
        if total >= 60:
            self.unlock("star_collector")
        nxt = i + 1 if i + 1 < NLEVELS else None
        title, tip = self.ending()
        self.result_label = "Stars in all"
        self.game_over(total, won=True, title=title if nxt is not None else f"{title}: all levels clear", subtitle=tip,
                       stats=[(self.level.name, count(d["stars"], "star")), ("New best" if d["new_best"] and d["before"] is not None else "Moves", d["moves"]),
                              ("Fewest there are", self.par), ("Time", lasting(self.level_time))],
                       next_action=(lambda: self._next(nxt)) if nxt is not None else self._to_select,
                       next_label="Next level" if nxt is not None else "Levels", delay=delay)

    def _next(self, i):
        self.over = False
        self._results = None
        self.load_level(i)

    # -- misc animation
    def _update_fx(self, dt):
        self.merge_t = max(0.0, self.merge_t - dt * 4)
        self.undo_pop = damp(self.undo_pop, 0.0, 9, dt)
        self.cube_pop = [damp(v, 0.0, 8, dt) for v in self.cube_pop]
        self.hint_t += dt
        for s in self.shards:
            s[4] -= 14.0 * dt
            s[0] += s[3] * dt
            s[1] += s[4] * dt
            s[2] += s[5] * dt
            s[6] += s[7] * dt
            s[8] += dt
        self.shards = [s for s in self.shards if s[8] < 1.2]

    def _update_camera(self, dt):
        target_yaw = self.cam_k * math.pi / 2 + YAW_OFF
        self.cam_yaw = damp(self.cam_yaw, target_yaw, 7.0, dt)
        v = self.grid
        b = self._active_body() if self.state[0] == 1 else self.block
        fx, fz = b.c[0], b.c[2]
        # follow the action a little, but keep the whole platform in view
        tx = v.cx + (fx - v.cx) * 0.16
        tz = v.cz + (fz - v.cz) * 0.16
        self.cam_pos = (damp(self.cam_pos[0], tx, 3.0, dt), damp(self.cam_pos[1], tz, 3.0, dt))
        self._place_camera(self.cam_yaw, self.cam_pos, self.cam_dist)

    def _place_camera(self, yaw, pos, dist, ty=0.35):
        if self.view is not None:
            return                          # the 3D scene has its own
        fwd = T.forward(yaw, PITCH)
        tgt = (pos[0], ty, pos[1])
        self.cam.yaw = yaw
        self.cam.pitch = PITCH
        self.cam.pos = (tgt[0] - fwd[0] * dist, tgt[1] - fwd[1] * dist, tgt[2] - fwd[2] * dist)
        r = self.r3d
        r.fog = (self._fog_color(), dist + 14, dist + 60)
        r.far = dist + 60
        r.begin(self.cam)

    def _fog_color(self):
        pal = self._pal()
        return pal["sky"][1]

    def _pal(self):
        if self.screen == "select":
            return PALETTES[LEVELS[self.sel].world % len(PALETTES)]
        return PALETTES[self.level.world % len(PALETTES)]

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
            draw.glow(img, (WIDTH * 0.5, HEIGHT * 0.62), 520, pal["glow"], 0.22)
            return img

        surf.blit(draw.cached(("tb-bg", pal["name"]), make), (0, 0))
        t = self.time
        for x, y0, sp, sz in self.specks:
            y = (y0 - t * sp * (0 if self.reduced_motion else 1)) % HEIGHT
            a = 0.35 + 0.25 * math.sin(t * 0.8 + x)
            col = theme.mix(top, (255, 255, 255), a * 0.5)
            surf.fill(col, (x, y, sz, sz))

    def _add_platform(self, r, view, prog, rise=1.0, broken=None):
        full = 0
        moving = []
        for g, p in prog.items():
            if p >= 0.999:
                full |= 1 << g
            elif p > 0.001:
                moving.append(g)
        under, top, dec = view.static(full, broken)
        e = out_back(clamp(rise), 1.2)
        pos = (0.0, -(1 - e) * 5.0, 0.0)
        r.add(under, pos=pos, layer=-1)
        r.add(top, pos=pos, layer=0)
        r.add(dec, pos=pos, layer=0.25)
        n_by_g = {}
        for g in moving:
            cellsg = view.bridge_cells[g]
            depth_max = max(d for _c, d, _v in cellsg) + 1
            n_by_g[g] = depth_max
            u_under, u_top, u_dec = view.unit_tile(g)
            for cell, depth, (dx, dz) in cellsg:
                q = clamp(prog[g] * depth_max - depth)
                if q <= 0.001:
                    continue
                s = out_cubic(q)
                cx, _, cz = view.center(cell)
                px, pz = cx - dx * 0.5 * (1 - s), cz - dz * 0.5 * (1 - s)
                size = (s if dx else 1.0, 1.0, s if dz else 1.0)
                lift = (1 - s) * 0.0
                r.add(u_under, pos=(px, lift + pos[1], pz), size=size, layer=-1)
                r.add(u_top, pos=(px, lift + pos[1], pz), size=size, layer=0)
                if q >= 0.999:
                    r.add(u_dec, pos=(px, pos[1], pz), size=size, layer=0.25)

    def _switch_mesh(self, kind, g, lit):
        key = (kind, g, lit)
        m = self.switch_meshes.get(key)
        if m is None:
            from .view import Builder, _ngon, _rect
            b = Builder()
            col = GROUP[g]
            ring = theme.mix(col, (255, 255, 255), 0.15)
            if kind == rules.SOFT:
                b.quad(_ngon(0, 0, 0.32, 0.01, 14), (30, 30, 50))
                b.quad(_ngon(0, 0, 0.28, 0.014, 14), ring)
                b.quad(_ngon(0, 0, 0.18, 0.018, 14), (255, 255, 255) if lit else theme.mix(col, (30, 30, 50), 0.55))
            else:
                b.quad(_rect(0, 0, 0.34, 0.34, 0.01), (30, 30, 50))
                b.quad(_rect(0, 0, 0.3, 0.3, 0.014), ring)
                b.quad(_rect(0, 0, 0.2, 0.2, 0.018), (255, 255, 255) if lit else theme.mix(col, (30, 30, 50), 0.55))
                b.quad(_rect(0, 0, 0.07, 0.07, 0.022), ring)
            m = self.switch_meshes[key] = b.mesh()
        return m

    def _add_switches(self, r, view, mask, rise=1.0):
        e = out_back(clamp(rise), 1.2)
        for cell, (k, g) in view.level.tiles.items():
            if k in (rules.SOFT, rules.HARD):
                cx, _, cz = view.center(cell)
                lit = bool(mask >> g & 1)
                r.add(self._switch_mesh(k, g, lit), pos=(cx, -(1 - e) * 5.0, cz), layer=0.3)

    def _footprint_shadow(self, r, view, body, alpha_k=1.0):
        """Contact shadow: the body's footprint, cut to the tiles underneath, drawn between floor and body."""
        if not body.vis or alpha_k <= 0:
            return
        hx, hy, hz = HALF, body.L / 2, HALF
        pts = []
        R = body.R
        cx, cy, cz = body.c
        low = 99.0
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    x, y, z = T.mat_apply(R, (sx * hx, sy * hy, sz * hz))
                    pts.append((cx + x, cz + z))
                    low = min(low, cy + y + body.off_y)
        low = max(0.0, low)
        if low > 3.0:
            return
        hull = hull2(pts)
        if len(hull) < 3:
            return
        mx = sum(p[0] for p in hull) / len(hull)
        mz = sum(p[1] for p in hull) / len(hull)
        hull = [(mx + (p[0] - mx) * 1.1, mz + (p[1] - mz) * 1.1) for p in hull]
        alpha = int(88 * alpha_k * (1 - low / 3.0))
        polys = []
        lv = view.level
        mask_full = self.state[-1]
        xs = [p[0] for p in hull]
        zs = [p[1] for p in hull]
        gx0, gx1 = int(math.floor(min(xs) - view.ox)), int(math.floor(max(xs) - view.ox))
        gz0, gz1 = int(math.floor(min(zs) - view.oz)), int(math.floor(max(zs) - view.oz))
        for gx in range(gx0, gx1 + 1):
            for gz in range(gz0, gz1 + 1):
                if not lv.has_floor((gx, gz), mask_full) or (self.broken == (gx, gz)):
                    continue
                x0, z0 = gx + view.ox, gz + view.oz
                poly = clip_poly(hull, x0, z0, x0 + 1, z0 + 1)
                if len(poly) >= 3:
                    scr = []
                    for px, pz in poly:
                        q = r.project((px, 0.012, pz))
                        if q is None:
                            scr = []
                            break
                        scr.append((q[0], q[1]))
                    if scr:
                        polys.append(scr)
        if not polys:
            return
        allp = [p for poly in polys for p in poly]
        x0 = int(min(p[0] for p in allp)) - 1
        y0 = int(min(p[1] for p in allp)) - 1
        w = int(max(p[0] for p in allp)) - x0 + 2
        h = int(max(p[1] for p in allp)) - y0 + 2
        if w <= 1 or h <= 1 or w > 900 or h > 900:
            return
        ref = r.project((cx, 0.0, cz))
        if ref is None:
            return

        def fn(surf, x, y, ppu, depth, polys=polys, x0=x0, y0=y0, w=w, h=h, alpha=alpha, ref=ref):
            tmp = pygame.Surface((w, h), pygame.SRCALPHA)
            for poly in polys:
                pygame.draw.polygon(tmp, (4, 10, 24, alpha), [(px - x0, py - y0) for px, py in poly])
            surf.blit(tmp, (x0 + (x - ref[0]), y0 + (y - ref[1])))

        r.add_sprite((cx, 0.0, cz), fn, layer=0.5)

    def _add_body(self, r, b, plat_off=0.0, pulse=0.0):
        if not b.vis:
            return
        pos = (b.c[0], b.c[1] + b.off_y, b.c[2])
        scale = b.scale * (1.0 + 0.08 * pulse)
        r.add(b.mesh, pos=pos, rot=b.R, size=scale, layer=1, solid=True, tint=b.tint)

    def _draw_play(self, surf):
        ox, oy = self.shake.offset
        view = self.board
        r = self.r3d
        pal = view.pal
        self._draw_bg(surf, pal)
        r.center = (WIDTH / 2, CENTER_Y)
        self._place_camera(self.cam_yaw, self.cam_pos, self.cam_dist)
        rise = self.plat_rise
        self._add_platform(r, view, self.prog, rise, self.broken)
        self._add_switches(r, view, self.state[-1], rise)
        # distant floating rocks
        for mesh, (px, py, pz), s, ph, spin in view.deco:
            r.add(mesh, pos=(px, py + math.sin(self.time * 0.5 + ph) * 0.3, pz), rot=(self.time * spin + ph, 0, 0),
                  size=s, layer=-3)
        bodies = self._bodies() if self.phase != "win" else [self.block]
        for b in bodies:
            if self.phase == "fall" and b is self.fall["body"]:
                continue
            self._footprint_shadow(r, view, b)
        pulse = self.undo_pop
        for _i, b in enumerate(bodies):
            if self.phase == "fall" and b is self.fall["body"]:
                continue
            self._add_body(r, b, pulse=pulse + (self.merge_t if b is self.block else 0.0))
        if self.phase == "fall":
            f = self.fall
            b = f["body"]
            layer = -2 if (f["away"] > 0.25 and b.c[1] < 0.2 and f["why"] != "fragile") else 1
            if f["why"] == "fragile":
                layer = 1
            pos = (b.c[0], b.c[1] + b.off_y, b.c[2])
            r.add(b.mesh, pos=pos, rot=b.R, size=b.scale, layer=layer, solid=True, tint=b.tint)
        for s in self.shards:
            k = clamp(1 - s[8] / 1.2)
            r.add(self._shard_mesh(), pos=(s[0], s[1], s[2]), rot=(s[6], s[6] * 0.7, 0), size=0.3 * (0.4 + k),
                  color=view.pal["frag"], layer=1, solid=True)
        self._add_markers(r, view)
        r.flush(surf, offset=(ox, oy))
        self.draw_fx(surf)
        self._draw_hud(surf)

    def _shard_mesh(self):
        m = getattr(self, "_shard", None)
        if m is None:
            m = self._shard = T.box(1, 0.5, 1, (200, 200, 200))
        return m

    def _add_markers(self, r, view):
        """Active-cube arrow, goal glow, teleporter shimmer and the hint arrow."""
        t = self.time
        gx, _, gz = view.center(view.level.goal)
        k = 0.5 + 0.5 * math.sin(t * 3.0)
        r.add_sprite((gx, 0.1, gz), lambda s, x, y, ppu, d, k=k: draw.glow(s, (x, y), int(ppu * (0.9 + 0.2 * k)),
                                                                           (255, 214, 100), 0.26 + 0.14 * k), layer=0.6)
        for cell, (kind, _g) in view.level.tiles.items():
            if kind == rules.TELE:
                tx, _, tz = view.center(cell)
                r.add_sprite((tx, 0.1, tz), lambda s, x, y, ppu, d, k=k, c=view.pal["tele"]: draw.glow(
                    s, (x, y), int(ppu * (0.9 + 0.2 * k)), c, 0.24 + 0.14 * k), layer=0.6)
        if self.state[0] == 0 and view.level.cube_spawn:
            for i, cell in enumerate(view.level.cube_spawn):
                sx, _, sz = view.center(cell)
                r.add_sprite((sx, 0.05, sz), lambda s, x, y, ppu, d, i=i: draw_vtext(
                    s, "AB"[i], (x, y), max(10, int(ppu * 0.42)), CUBE_COL[i], anchor="center", weight=1.0), layer=0.55)
        if self.state[0] == 1 and self.phase in ("idle", "roll", "hop"):
            for i, c in enumerate(self.cubes):
                if not c.vis:
                    continue
                act = i == self.active
                bob = 0.12 * math.sin(t * 5.0) if act else 0.0
                r.add_sprite((c.c[0], c.c[1] + 0.9 + bob, c.c[2]),
                             lambda s, x, y, ppu, d, i=i, act=act: self._draw_cube_tag(s, x, y, ppu, i, act), layer=2)
        if self.hint is not None and self.phase == "idle" and not self.over:
            cube, d = self.hint
            dx, dz = DIRS[d]
            fp = cells(self.state) if cube is None else (cells(self.state)[cube],)
            cxs = [view.center(c) for c in fp]
            far = max(((p[0] * dx + p[2] * dz), p) for p in cxs)[1]
            bounce = 0.25 * (0.5 + 0.5 * math.sin(self.hint_t * 6.0))
            pos = (far[0] + dx * (1.05 + bounce), 0.05, far[2] + dz * (1.05 + bounce))
            r.add(self.arrow_mesh, pos=pos, rot=(math.atan2(dx, dz), 0, 0), size=1.1, layer=1, emissive=True)

    def _draw_cube_tag(self, surf, x, y, ppu, i, active):
        col = CUBE_COL[i]
        size = max(8, int(ppu * (0.38 if active else 0.26)))
        a = 255 if active else 150
        pts = [(x - size, y - size * 0.9), (x + size, y - size * 0.9), (x, y)]
        pygame.draw.polygon(surf, (*col,)[:3], pts)
        pygame.draw.polygon(surf, (255, 255, 255) if active else (60, 70, 90), pts, 2)
        draw_vtext(surf, "AB"[i], (x, y - size * 2.0), max(11, int(size * 1.1)), (255, 255, 255), anchor="center",
                   weight=1.0, alpha=a)

    # ------------------------------------------------------------------ HUD
    def tip(self) -> str:
        """What is new on this level, in a line; empty where nothing is."""
        if self.idx == 0:
            return "Roll with the arrows or a swipe. Get the block upright into the glowing shaft."
        if self.idx == FIRST[rules.TELE] + 1:
            return "Two cubes that touch side by side join into the block again."
        words = next((TIPS[kind] for kind, i in FIRST.items() if i == self.idx), "")
        return f"{words} {self.how_to_swap()}." if self.idx == FIRST[rules.TELE] else words

    def _draw_hud(self, surf):
        pal = self.board.pal
        # level name, top left
        left = pygame.Rect(24, 20, 232, 72)
        hud.tile(surf, left)
        draw_vtext(surf, f"LEVEL {self.idx + 1}", (left.x + 16, left.y + 14), 10, theme.TEXT_FAINT, weight=1.05)
        draw_text(surf, pal["name"], (left.right - 16, left.y + 19), 13, theme.TEXT_FAINT, anchor="midright")
        name, nsize = fit_vtext(self.level.name, 20, left.w - 32, min_size=12, weight=1.2)
        draw_vtext(surf, name, (left.x + 16, left.y + 38), nsize, theme.TEXT, weight=1.2)
        # moves, stars and par, top centre
        box = pygame.Rect(0, 20, 168, 126)
        box.centerx = WIDTH // 2
        hud.tile(surf, box)
        draw_vtext(surf, "MOVES", (box.centerx, box.y + 18), 10, theme.TEXT_FAINT, anchor="center", weight=1.05)
        draw_vtext(surf, str(self.moves), (box.centerx, box.y + 46), 30, theme.TEXT, anchor="center", weight=1.2)
        cur = self.worth(self.moves)
        for i in range(3):
            col = theme.AMBER if i < cur else theme.TEXT_FAINT
            icons.draw_icon(surf, "star", (WIDTH // 2 - 30 + i * 30, box.y + 80), 18, col)
        draw_text(surf, f"Par {self.par}", (box.centerx, box.y + 106), 13, theme.TEXT_DIM, anchor="center")
        best = self._best_moves(self.idx)
        if best is not None:
            draw_text(surf, f"Best {best}", (WIDTH - 32, 100), 14, theme.TEXT_DIM, anchor="topright")
        for b in self.buttons:
            if self._button_on(b):
                self._draw_button(surf, b)
        # contextual hints
        if self.toast_t > 0:
            a = int(255 * clamp(self.toast_t / 0.4))
            w = 40 + draw_text(pygame.Surface((1, 1)), self.toast, (0, 0), 16).w
            rect = pygame.Rect(0, 0, w, 40)
            rect.center = (WIDTH // 2, HEIGHT - 150)
            hud.tile(surf, rect, alpha=int(228 * a / 255))
            draw_text(surf, self.toast, rect.center, 16, theme.TEXT, anchor="center", alpha=a)
        elif not self.first_move and self.phase == "idle" and self.tip():
            msg = self.tip()
            w = 40 + draw_text(pygame.Surface((1, 1)), msg, (0, 0), 16).w
            rect = pygame.Rect(0, 0, w, 40)
            rect.center = (WIDTH // 2, HEIGHT - 112)
            hud.tile(surf, rect)
            draw_text(surf, msg, rect.center, 16, theme.TEXT, anchor="center")
        if self.input.last_device == "keyboard":
            hints = [("U", "Undo"), ("R", "Restart"), ("H", "Hint")]
            hud.keycaps(surf, hints, ((WIDTH - hud.keycaps_width(hints)) // 2, HEIGHT - 32))

    def _draw_button(self, surf, b):
        hover = b.rect.collidepoint(self.input.mouse_pos) and self.input.last_device == "mouse"
        keyboard = self.input.last_device == "keyboard"
        k = clamp(b.press)
        rect = b.rect.inflate(int(-6 * k), int(-6 * k))
        a = 235 if hover or not keyboard else 170
        col = theme.SURFACE_3 if hover else theme.SURFACE_2
        draw.round_rect(surf, rect, (*col, a), theme.RADIUS_M)
        icon = b.icon
        if b.key == "rot_l":
            icon = "undo"
        icons.draw_icon(surf, icon, rect.center, min(rect.w, rect.h) - 24, theme.TEXT if hover else theme.TEXT_DIM)

    # -- select screen drawing
    def _draw_select(self, surf):
        pal = self._pal()
        self._draw_bg(surf, pal)
        i = self.sel
        view = self._board(i)
        r = self.r3d
        r.center = (930, 330)
        yaw = YAW_OFF + self.menu_t * 0.35
        dist = max(15.0, view.radius * 5.6)
        self._place_camera(yaw, (view.cx, view.cz), dist)
        prog = {g: 1.0 for g in view.level.groups}
        self._add_platform(r, view, prog, clamp(self.sel_t / 0.5))
        self._add_switches(r, view, -1, clamp(self.sel_t / 0.5))
        sx, sz = view.level.start
        px, _, pz = view.center((sx, sz))
        bob = math.sin(self.time * 2.0) * 0.06
        r.add(self.block_mesh, pos=(px, 1.0 + bob, pz), layer=1, solid=True)
        r.flush(surf)
        r.center = (WIDTH / 2, CENTER_Y)
        # left panel
        draw_vtext(surf, "Tumble Block", (56, 44), 30, theme.TEXT, weight=1.2)
        draw_text(surf, "Choose a level", (58, 84), 15, theme.TEXT_DIM)
        total = self._total_stars()
        icons.draw_icon(surf, "star", (66, 140), 24, theme.AMBER)
        draw_vtext(surf, f"{total} / {NLEVELS * 3}", (88, 140), 20, theme.TEXT, anchor="midleft", weight=1.15)
        for row in range(4):
            wp = PALETTES[row]
            draw_vtext(surf, wp["name"].upper(), (58, 196 + row * 118 + 2), 10, theme.TEXT_DIM, weight=1.05)
        for n in range(NLEVELS):
            self._draw_card(surf, n)
        # details of the highlighted level
        lv = LEVELS[i]
        draw_vtext(surf, f"LEVEL {i + 1}", (700, 60), 10, theme.TEXT_FAINT, weight=1.05)
        draw_vtext(surf, lv.name, (700, 82), 28, theme.TEXT, weight=1.2)
        bm = self._best_moves(i)
        info = f"Par {PARS[i]}" + (f"   Best {bm}" if bm is not None else "")
        draw_text(surf, info, (700, 126), 15, theme.TEXT_DIM)
        draw_text(surf, features(lv), (700, 160), 14, theme.TEXT_DIM)
        if not self._unlocked(i):
            icons.draw_icon(surf, "lock", (930, 330), 56, theme.TEXT_FAINT)
        else:
            hints = [("Enter", "Play")]
            hud.keycaps(surf, hints, (930 - hud.keycaps_width(hints) // 2, HEIGHT - 52))
        if self.toast_t > 0:
            draw_text(surf, self.toast, (930, HEIGHT - 100), 15, theme.AMBER, anchor="center")
        self.draw_fx(surf)

    def _draw_card(self, surf, n):
        rect = self._card_rect(n)
        sel = n == self.sel
        unlocked = self._unlocked(n)
        stars = self._stars(n)
        bg = theme.SURFACE_3 if sel else theme.SURFACE
        draw.round_rect(surf, rect, (*bg, 235 if unlocked else 150), theme.RADIUS_M)
        if sel:
            draw.outline_rect(surf, rect.inflate(4, 4), theme.FOCUS, theme.RADIUS_M + 2, 2)
        col = theme.TEXT if unlocked else theme.TEXT_FAINT
        draw_vtext(surf, str(n + 1), (rect.centerx, rect.y + 30), 24, col, anchor="center", weight=1.15)
        if unlocked:
            for k in range(3):
                icons.draw_icon(surf, "star", (rect.centerx - 22 + k * 22, rect.bottom - 22), 16,
                                theme.AMBER if k < stars else theme.TEXT_FAINT)
        else:
            icons.draw_icon(surf, "lock", (rect.centerx, rect.bottom - 24), 18, theme.TEXT_FAINT)

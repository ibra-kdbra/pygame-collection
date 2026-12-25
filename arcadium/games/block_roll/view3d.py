"""Tumble Block drawn by the engine: the temples in their lakes, the block, what happens to them, and the level select.

The view only reads the game's state; the rules stay in ``rules.py`` and ``game.py`` and are the same in both windows. Moments
it should react to (a plate, a fall, the way home) arrive through ``event``. The block stands and rolls exactly where the game
has it. Two things the view works out for itself, as they change nothing: which way round the block has come to lie, since its
two ends have different colours here, and how it tips off an edge once it has fallen.

Nothing is made while you play. ``Kit`` belongs to the window: it paints the four places and lays out the lakes on a
background thread, the ones wanted soonest first, and sends them to the GPU a few milliseconds at a time.
"""

from __future__ import annotations

import math
import time

import numpy as np

from ...engine import math3d as m3
from ...engine.ahead import Ahead
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import Camera, Renderer3D
from . import art3d, motion3d, rules
from . import temple3d as tp
from .effects3d import Bits, Effects
from .hud3d import Hud, ease
from .levels import LEVELS
from .menu3d import Menu

KEEP = 5                        # lakes kept, between 4 and 5 MB each
RISE = 0.5                      # seconds a pillar takes to come up out of a new lake
WAVE = 0.24                     # and how much later the farthest one starts than the nearest
DEEP = 5.0                      # from how far below
MEND = 0.3                      # seconds bridges and floors take to go back when a level starts again
PULSE = 0.9                     # seconds a bridge is lit after its plate was pressed
SWING = 0.3                     # how far the level select turns to either side
FLIP = np.diag((1.0, 1.0, -1.0))                     # the classic window's z runs up the screen, the engine's down it
WHOLE = np.eye(3)


class Site:
    """One level, ready to be drawn."""

    def __init__(self, place: art3d.Kit, i: int):
        self.place, self.index, self.level = place, i, LEVELS[i]
        self.board = art3d.Board(self.level, i)
        self.lake = art3d.Lake(place, self.level, i)
        art3d.framing(self.level)                       # (it remembers)
        b = self.board
        start = tp.place(self.level, self.level.start)
        far = np.hypot(b.places[:, 0] - start[0], b.places[:, 2] - start[2])
        self.late = WAVE * far / max(far.max(), 1e-6)    # the floors come up one after another, from the start on

    def release(self) -> None:
        self.lake.release()


class Kit:
    """What every game shares for as long as the window is open, made ahead of time."""

    def __init__(self, host):
        self.ctx = host.ctx
        self.ahead = Ahead(threaded=not host.headless)
        self.r = r = Renderer3D(host.ctx, (1280, 720), shadow_size=2048, cascades=2)
        r.ssao_radius, r.ssao_strength = 0.5, 1.35
        r.shadow_softness = 1.3
        self._envs: dict = {}
        self._sent: set = set()                         # levels whose every piece is on the GPU
        self._recent: list = []                         # levels asked for, the latest first

    # ------------------------------------------------------------------ things, by name
    def shared(self) -> art3d.Shared:
        return self.ahead.get("shared", lambda: art3d.Shared(self.ctx))

    def bits(self) -> Bits:
        return self.ahead.get("bits", lambda: Bits(self.shared()))

    def place(self, key: str) -> art3d.Kit:
        return self.ahead.get(("place", key), lambda: art3d.Kit(self.shared(), key))

    def site(self, i: int) -> Site:
        return self.ahead.get(("level", i), lambda: Site(self.place(place_of(i)), i))

    def ask(self, i: int, first: bool = False) -> None:
        """Have a level's lake laid out, and its place painted if it isn't yet. ``first``: before everything else."""
        key = place_of(i)
        jobs = [("shared", lambda: art3d.Shared(self.ctx)), ("bits", lambda: Bits(self.shared())),
                (("place", key), lambda: art3d.Kit(self.shared(), key)), (("level", i), lambda: Site(self.place(key), i))]
        for name, make in reversed(jobs) if first else jobs:        # the last to push in is the first to be made
            self.ahead.ask(name, make, first)
        self._recent = [i, *(n for n in self._recent if n != i)]
        for old in self._recent[KEEP:]:
            if self.ahead.cancel(("level", old)):                   # nobody wants it any more
                self._recent.remove(old)
            elif self.ahead.ready(("level", old)):                  # (never wait for one that is still being made)
                self.forget(old)

    def forget(self, i: int) -> None:
        site = self.ahead.drop(("level", i))
        if site is not None:
            site.release()
        self._sent.discard(i)
        self._recent = [n for n in self._recent if n != i]

    def env(self, key: str):
        if key not in self._envs:
            self._envs[key] = art3d.environment(self.ctx, art3d.LOOKS[key])
        return self._envs[key]

    # ------------------------------------------------------------------ to the GPU, a little at a time
    def sent(self, i: int) -> bool:
        return i in self._sent

    def warm(self, i: int, seconds: float = 0.003, sky: bool = True) -> bool:
        """Send a level's pieces to the GPU, about ``seconds``' worth at a time; True once all of them are there.
        ``sky``: whether now is a good moment to work out a new place's light, which can't be cut into slices."""
        if i in self._sent:
            return True
        key = place_of(i)
        if not all(self.ahead.ready(n) for n in ("shared", "bits", ("place", key), ("level", i))):
            return False
        whole = not self.ahead.threaded                         # all at once: tests and screenshots go by frames, not by seconds
        end = math.inf if whole else time.perf_counter() + seconds
        site = self.site(i)                                     # (made here and now when nothing is threaded)
        for thing in [*self.shared().made, *self.bits().made, *site.place.made, *site.lake.made]:
            if not thing.uploaded:
                thing.upload()
                if time.perf_counter() > end:
                    return False
        if key not in self._envs:
            if not sky:
                return False
            self.env(key)
            if not whole:
                return False
        self._sent.add(i)
        return True

    def release(self) -> None:
        for i in list(self._recent):
            self.forget(i)
        self.ahead.release()
        self.r.release()
        for env in self._envs.values():
            env.release()


def place_of(i: int) -> str:
    """The place a level stands in."""
    return art3d.PLACES[LEVELS[i].world]


# ---------------------------------------------------------------------------- how the block lies
def turned(axis, angle: float) -> np.ndarray:
    """A turn in the classic window's coordinates."""
    return np.asarray(m3.rotate_axis(-np.asarray(axis, float), angle), np.float64)[:3, :3]      # (its z runs the other way, so its turns do too)


def classic(R) -> np.ndarray:
    """One of the classic window's nine-number matrices, as a matrix of the engine's world."""
    return FLIP @ np.asarray(R, np.float64).reshape(3, 3) @ FLIP


def kept(roll: dict, was: np.ndarray) -> np.ndarray:
    """After a roll the game sets the block down as if it had just been put there. The turn that has to go with that so
    that its two ends stay where they came to lie; ``was``: the same before the roll."""
    axis = np.asarray(roll["axis"], float) * (1, 1, -1)
    end = turned(axis, math.pi / 2) @ classic(roll["R0"]) @ was
    return np.round(classic(roll["R1"]).T @ end)


def joined(state) -> np.ndarray:
    """The turn that puts each half of a block that was just joined where its cube was: ``state`` is the one before."""
    _s, ax, az, bx, bz, _mask = state
    blue_first = (ax, az) < (bx, bz)
    return WHOLE if blue_first else np.diag((1.0, -1.0, -1.0))


class Tip:
    """How something that has no floor under a part of it goes down: over the edge it lies on, then free, and never through the
    posts round the gap: it only turns over where the gap is wide enough."""

    def __init__(self, level, state, which: int | None, m, way, why: str):
        """``m``: where it is when it falls; ``way``: how it was going (x, z in the engine's world)."""
        self.m, self.why = np.asarray(m, np.float64), why
        cells = rules.cells(state) if which is None else (rules.cells(state)[which],)
        open_ = [c for c in cells if not level.has_floor(c, state[-1])]
        held = [c for c in cells if c not in open_]
        self.half = np.array((tp.HALF, 1.0 if which is None else tp.HALF, tp.HALF))
        self.way = np.array((way[0], 0.0, way[1]), float)
        self.tips = bool(held) and bool(open_) and why != "fragile"
        if self.tips:                                    # half of it lies on a floor: it tips over that floor's edge
            self.way = np.subtract(tp.place(level, open_[0]), tp.place(level, held[0]))
        self.axis = np.cross((0.0, 1.0, 0.0), self.way)
        first = min((np.array(tp.place(level, c)) for c in open_ or cells), key=lambda p: float(p @ self.way))
        self.edge = first - 0.5 * self.way               # where the gap begins
        # how wide the gap is, the way it falls (0 when it is as wide as it needs to be)
        step = (int(round(self.way[0])), -int(round(self.way[2])))
        lanes = {(c[0] * abs(step[1]), c[1] * abs(step[0])) for c in open_}
        far = max((c[0] * step[0] + c[1] * step[1] for c in open_), default=0)
        near = min((c[0] * step[0] + c[1] * step[1] for c in open_), default=0)
        wide = far - near + 1
        while wide < 4 and not any(level.has_floor((lane[0] + (near + wide) * step[0], lane[1] + (near + wide) * step[1]), state[-1]) for lane in lanes):
            wide += 1
        self.wide = float(wide)
        round_ = np.abs(self.axis @ self.m[:3, :3]) < 0.5    # the two of its sides that turn over
        self.turns = why != "fragile" and self.wide >= 2.0 * math.hypot(*self.half[round_]) - 0.01
        push = 2.2 if self.tips and abs(self.way @ np.array((way[0], 0.0, way[1]))) > 0.5 else 0.6      # it came rolling this way, or it lies along the edge
        self.push, self.slip = push, (math.sqrt(push * push + 18.0 * math.pi) - push) / 18.0            # the seconds until it hangs straight down

    def at(self, t: float) -> np.ndarray:
        if self.why == "fragile":                        # straight down, through the floor
            return m3.translate(0, -9.6 * t * t, 0) @ self.m
        mid = self.m[:3, 3]
        if self.tips:
            if t < self.slip:
                return m3.translate(*self.edge) @ m3.rotate_axis(self.axis, self.push * t + 9.0 * t * t) @ m3.translate(*-self.edge) @ self.m
            t -= self.slip
            speed = self.push + 18.0 * self.slip         # it goes on turning as fast as it was
            angle, down = math.pi / 2 + (0.6 * speed * t if self.turns else 0.0), tp.HALF * speed * t + 11.0 * t * t
            mid = self.edge + tp.HALF * self.way
        else:
            angle, down = 3.2 * t if self.turns else 0.0, 12.0 * t * t
        m = m3.rotate_axis(self.axis, angle) @ m3.translate(*-self.m[:3, 3]) @ self.m
        reach = float(np.abs(self.way @ m[:3, :3]) @ self.half)
        along = float((mid - self.edge) @ self.way)
        on = max(along + (1.2 * t if self.turns else 0.0), reach)
        if self.wide < 4.0:
            on = max(min(on, self.wide - reach), min(reach, self.wide / 2))
        m[:3, 3] = mid + (on - along) * self.way - (0.0, down, 0.0)
        return m


# ---------------------------------------------------------------------------- the view
class TempleView:
    """Draws one game, from the level select to the last results."""

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("block_roll.kit", lambda _ctx: Kit(host))
        self.r = self.kit.r
        self.ui_size = host.gfx.ui_size
        self.fx3d = Effects(29, game.app.settings["particles"])
        self.hud, self.menu = Hud(self, host), Menu(self, host)
        self.show_hud = True
        self.last, self.dt = None, 1 / 60
        self.loaded = True                              # False while a level is still being made: the game waits
        self.shown: int | None = None                   # the level that stands there
        self.risen = 9.0                                # seconds since it came
        self.near = 0.0                                 # the camera: 0 as in the level select, 1 as in play
        self.turned = 0.0                               # how far the level select has turned it
        self.stood = None                               # where the camera last stood in play: what it looked at, and its turn
        self.rise = np.zeros(3)                         # how far up each group of bridges is
        self.lost: dict = {}                            # floor -> how far it still is from its place after a fall
        self.pulses: dict = {}                          # group -> seconds since its plate was pressed
        self.cam = None
        self.gives: list = []                           # floors settling: [cells, seconds since, depth, which body or -1]
        self.plates: dict = {}                          # plate -> its spring
        self.arrived = np.zeros(3)                      # how far up each group of bridges was, a frame ago
        self._fresh()

    def _fresh(self) -> None:
        """The block as it was set down, before anyone rolled it."""
        self.lie = [WHOLE, WHOLE, WHOLE]                # how the block and the two cubes have come to lie
        self.past: list = []                            # and how they lay before each move
        self.tip: Tip | None = None
        self.wet = False                                # whether what fell has reached the water

    @property
    def calm(self) -> bool:
        return self.game.reduced_motion

    # ------------------------------------------------------------------ levels, ready before they are needed
    def enter(self, i: int) -> None:
        """A level is being opened: the game waits for it if it isn't ready."""
        self.kit.ask(i, first=True)
        self.loaded = self.kit.warm(i, 0.0)
        self.hud.waited = 0.0

    def browse(self) -> None:
        """The level select is up."""
        self.kit.ask(self.game.sel, first=True)

    def live(self, i: int) -> bool:
        """Whether the level select can show the level itself (and not a picture of it)."""
        return self.kit.sent(i) or self.kit.warm(i, 0.006)

    def _ahead(self) -> None:
        """The level after this one, while this one is played."""
        if not self.kit.ahead.threaded:
            return                                      # tests and screenshots make things when they are needed
        n = self.game.idx + 1
        if n < len(LEVELS):
            self.kit.ask(n)
            self.kit.warm(n, 0.0015, sky=self.game.phase == "idle")

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g, fx = self.game, self.fx3d
        look = art3d.LOOKS[place_of(g.idx)] if g.screen == "play" else None
        if kind == "start":
            self._mend()
            self._fresh()
        elif kind == "roll":
            self.past.append(list(self.lie))
        elif kind == "landed":
            which = 0 if kw["whole"] else 1 + kw["roll"]["which"]
            self.lie[which] = kept(kw["roll"], self.lie[which])
        elif kind == "undo":
            if self.past:
                self.lie = self.past.pop()
            for b in () if self.calm else g._bodies():
                fx.back((b.c[0], 0.3, -b.c[2]))
        elif kind == "impact":
            if not self.calm:
                fx.thud([self.spot(c, 0.0) for c in kw["cells"]], look.floor[0], kw["power"])
                self._give(kw["cells"], kw["power"])
        elif kind == "toggled":
            for cell in kw["cells"]:
                k, group = g.level.tiles[cell]
                if k in (rules.SOFT, rules.HARD) and group in kw["groups"] and not self.calm:
                    fx.press(self.spot(cell, 0.06), art3d.GROUPS[group])
            for group in kw["groups"]:
                self.pulses[group] = 0.0
        elif kind == "fall":
            a, res = kw["roll"], kw["roll"]["res"]
            whole = res.state[0] == 0
            body = a["body"]
            dx, dz = rules.DIRS[a["d"]]
            self.tip = Tip(g.level, res.state, None if whole else a["which"], self.matrix(body, 0 if whole else 1 + a["which"]), (dx, -dz), res.why)
            self.wet = False
            if res.why == "fragile":
                cell, site = g.broken, self.kit.site(g.idx)
                turn = next(t for c, _k, _g, t in site.board.special if c == cell)
                n = art3d.brittle_kind(cell)
                fx.crack(site.board.at(cell, 0.0, turn), n, len(self.kit.shared().shards[n]), look.clay, dust=not self.calm)
        elif kind == "heard":
            if not self.calm and kw["what"] in ("tb_fish", "tb_bubble"):
                fx.stir(g.level)
        elif kind == "split":
            if not self.calm:
                fx.split(self.spot(kw["cell"], 0.6))
            self.lie[1:] = [WHOLE, WHOLE]
        elif kind == "merge":
            if not self.calm:
                fx.join([self.spot(c, 0.5) for c in rules.cells(kw["state"])])
            self.lie[0] = joined(kw["before"])
        elif kind == "win":
            if not self.calm:
                fx.home(self.spot(g.level.goal, 0.1))
        elif kind == "locked":
            self.menu.refuse(kw["level"])
        self.hud.event(kind, **kw)

    def _give(self, cells, power: float) -> None:
        """Something has come down on ``cells``: they give under it, and settle."""
        g = self.game
        upright = g.state[0] == 0 and len(cells) == 1
        depth = motion3d.DROPPED if power >= 0.6 else motion3d.STOOD if upright else motion3d.LAID
        which = -1
        for i, b in enumerate((g.block,) if g.state[0] == 0 else g.cubes):
            mine = rules.cells(g.state) if g.state[0] == 0 else (rules.cells(g.state)[i],)
            if b.vis and set(cells) <= set(mine):
                which = 0 if g.state[0] == 0 else 1 + i
        self.gives.append([tuple(cells), 0.0, depth, which])

    def _settle_floors(self, dt: float, want) -> None:
        """Floors and plates coming to rest, and bridges that have just arrived."""
        g = self.game
        for k in range(3):
            if want[k] >= 1.0 > self.arrived[k] and not self.calm:
                cells = tuple(c for c, (kind, group) in g.level.tiles.items() if kind == rules.BRIDGE and group == k)
                self.gives.append([cells, 0.0, motion3d.BRIDGED, -1])
        self.arrived = np.array(want)
        self.gives = [[c, age + dt, depth, which] for c, age, depth, which in self.gives if age + dt < motion3d.SETTLE and not self.calm]

    def _mend(self) -> None:
        """A level starts again: what broke or gave way comes back up from where it is."""
        g = self.game
        if g.screen == "play" and self.tip is not None and self.shown == g.idx:
            self.lost = {c: d for c, d in self._loose().items() if d > 0}
        else:
            self.lost = {}

    @staticmethod
    def haze(i: int) -> tuple:
        """The colour of the distance round level ``i``."""
        look = art3d.LOOKS[place_of(i)]
        return look.sky["horizon"] if look.key in ("meadow", "dusk") else look.fog[0]

    def spot(self, cell, y: float) -> tuple:
        """The middle of a floor of the level that is played."""
        return tp.place(self.game.level, cell, y)

    def screen(self, x: float, y: float, z: float) -> tuple | None:
        """Where a point of the engine's world is in the picture, in UI pixels."""
        if self.cam is None:
            return None
        w, h = self.ui_size
        q = self.cam.projection(w / h) @ self.cam.view() @ np.array((x, y, z, 1.0))
        return ((q[0] / q[3] * 0.5 + 0.5) * w, (0.5 - q[1] / q[3] * 0.5) * h)

    def over(self, body, up: float = 0.0) -> tuple | None:
        """Where the block or a cube of the game is in the picture (``up`` metres above its middle)."""
        return self.screen(body.c[0], body.c[1] + body.off_y + up, -body.c[2])

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last is None else max(0.0, min(0.1, g.time - self.last))
        self.last, self.dt = g.time, dt
        if g.screen == "select":
            self.menu.draw(gfx, dt)
            return
        if not self.loaded:
            self.loaded = self.kit.warm(g.idx, 0.012)
            if not self.loaded:
                self.hud.loading(gfx, dt)
                return
        self._play(gfx, dt)
        self.hud.draw(gfx, dt)
        self._ahead()

    def release(self) -> None:
        """The game is over and gone (the lakes stay for the next one)."""
        self.fx3d.clear()

    # ------------------------------------------------------------------ the camera
    def camera(self, i: int, near: float) -> Camera:
        """Between where the level select watches from (0) and where you play (1)."""
        level, (w, h) = LEVELS[i], self.ui_size
        mid, far1, up1 = art3d.framing(level)
        k, quarter = ease(near), math.pi / 2
        if self.game.screen == "play":
            x, z = self.game.cam_pos
            self.stood = np.array((x, 0.35, -z)), self.game.cam_yaw
        target1, yaw1 = self.stood or (np.array((mid[0], 0.35, mid[2])), art3d.YAW)
        if k >= 1.0:
            return art3d.aimed(target1, far1, yaw1, up=up1)
        mid0, far0, slid = art3d.staged(level, self.menu.stage(), round(w / h, 3), SWING)
        yaw0 = art3d.YAW + self.turned
        yaw0 += round((yaw1 - yaw0) / (4 * quarter)) * 4 * quarter                      # the short way round
        mixed = [a + (b - a) * k for a, b in ((np.array(mid0), target1), (far0, far1), (yaw0, yaw1), (slid[1], up1), (slid[0], 0.0))]
        return art3d.aimed(mixed[0], mixed[1], mixed[2], up=mixed[3], aside=mixed[4])

    # ------------------------------------------------------------------ the level
    def _stand(self, i: int, near: float) -> Site:
        """The level that is up. A new one rises out of its lake, seen from where it is wanted."""
        if self.shown != i:
            self.shown, self.risen, self.near = i, 9.0 if self.calm else 0.0, near
            self.rise = np.array([float(LEVELS[i].start_mask >> k & 1) for k in range(3)])
            self.lost, self.pulses, self.turned, self.stood = {}, {}, 0.0, None
            self.fx3d.clear()
            self.gives, self.plates = [], {}
            self.arrived = np.array([float(LEVELS[i].start_mask >> k & 1) for k in range(3)])
            self.fx3d.frozen = bool(art3d.LOOKS[place_of(i)].water.get("frozen"))
        return self.kit.site(i)

    def matrix(self, body, lie: int) -> np.ndarray:
        """Where the block (``lie`` 0) or a cube (1, 2) of the game is, as a matrix in the engine's world."""
        m = np.eye(4)
        m[:3, :3] = classic(body.R) @ self.lie[lie] * body.scale
        m[:3, 3] = body.c[0], body.c[1] + body.off_y, -body.c[2]
        return m

    def bodies(self) -> list:
        """What stands, rolls or falls now: (which cube, or None for the whole block, its matrix)."""
        g = self.game
        if g.phase == "win":                            # home: down the shaft, until the light has closed over it
            x, _y, z = self.spot(g.level.goal, 0.0)
            k = min(1.0, g.win_t / 0.7)
            down = 3.6 * k * k
            m = self.matrix(g.block, 0)
            m[:3, :3] *= (1.0 - 0.4 * min(1.0, max(0.0, down - 1.0) / 1.2)) / max(g.block.scale, 1e-6)      # and smaller, so that it stays inside its post
            m[:3, 3] = x, 1.0 - down, z
            return [(None, m)] if k < 1.0 else []
        out = []
        for b in g._bodies():
            if b.vis and b.off_y < 9.0:                  # (it hangs up there until its floor has come up)
                which = None if b is g.block else g.cubes.index(b)
                falls = g.phase == "fall" and self.tip is not None and b is g.fall["body"]
                out.append((which, self.tip.at(g.fall["t"]) if falls else self.matrix(b, 0 if which is None else 1 + which)))
        return out

    def _loose(self) -> dict:
        """Floors that give way under a fall: floor -> how far down it is by now, on top of where it would be."""
        g = self.game
        if g.fall is None or self.tip is None:
            return {}
        t, out = g.fall["t"], {}
        if self.tip.why == "fragile":
            out[g.broken] = 14.0 * t * t                # its post goes before the block does
        else:
            mask = g.state[-1]
            near = 2 if self.tip.turns else 0
            for c in g.level.tiles:                      # a bridge that is closed, or has just closed under it, makes way
                if not g.level.has_floor(c, mask) and any(max(abs(c[0] - d[0]), abs(c[1] - d[1])) <= near for d in rules.cells(g.state)):
                    out[c] = 14.0 * max(0.0, t - 0.2) ** 2
        return {c: min(d, DEEP) for c, d in out.items()}

    def lows(self, site: Site, loose: dict) -> np.ndarray:
        """How far every floor is below its place."""
        low = site.board.lows(self.rise)
        for c, d in {**self.lost, **loose}.items():
            low[site.board.where[c]] += d
        if self.risen < RISE + WAVE:
            low += DEEP * (1.0 - _settle((self.risen - site.late) / RISE))
        return low

    def _play(self, gfx, dt: float) -> None:
        g = self.game
        site = self._stand(g.idx, 1.0)
        self.near = 1.0 if self.calm else min(1.0, self.near + dt / 0.7)
        want = np.array([g.prog.get(k, 0.0) for k in range(3)])
        self.rise = want if self.calm else self.rise + np.clip(want - self.rise, -dt / MEND, dt / MEND)
        self.lost = {c: d - dt * DEEP / MEND for c, d in self.lost.items() if d > dt * DEEP / MEND and not self.calm}
        self.pulses = {k: t + dt for k, t in self.pulses.items() if t + dt < PULSE}
        bodies, loose = self.bodies(), self._loose()
        if g.phase == "fall" and not self.wet:
            m = next((m for i, m in bodies if (i is None) == (g.fall["body"] is g.block) and (i is None or g.cubes[i] is g.fall["body"])), None)
            if m is not None and m[1, 3] < tp.WATER + 0.45:
                self.wet = True
                self.fx3d.splash(float(m[0, 3]), float(m[2, 3]), 1.0 if g.state[0] == 0 else 0.7)
                g.splashed()
        if not self.calm:
            self.fx3d.live(dt, place_of(g.idx), g.level)
        self.fx3d.update(dt)
        self._settle_floors(dt, want)
        cam = self.camera(g.idx, self.near)
        down = g.phase in ("idle", "win") or (g.phase in ("intro", "drop") and g._dropped)
        pressed = rules.cells(g.state) if down else ()
        sunk = {}
        for cell, (kind, _group) in g.level.tiles.items():
            if kind in (rules.SOFT, rules.HARD):
                to = motion3d.PLATE if cell in pressed else 0.0
                spring = self.plates.setdefault(cell, motion3d.Spring(to))
                if self.calm:
                    spring.at = to
                sunk[cell] = spring.at if self.calm else spring.update(to, dt)
        low = self.lows(site, loose)
        for cells, age, depth, which in self.gives:
            d = motion3d.give(age, depth)
            for c in cells:
                low[site.board.where[c]] += d
            if which >= 0 and g.anim is None and g.phase != "win":           # what stands there goes down with its floor
                for i, m in bodies:
                    if (0 if i is None else 1 + i) == which:
                        m[1, 3] -= d
        show = dict(low=low, sunk=sunk, gone=(g.broken,) if g.broken else (),
                    home=min(1.0, g.win_t / 1.1) if g.phase == "win" else 0.0)
        self.scene(gfx, site, cam, bodies, dt, on=g.active, flare=g.undo_pop * 0.9 + g.merge_t * 1.6, **show)

    def preview(self, gfx, i: int, dt: float) -> None:
        """The level select's level, as it starts: nobody plays it, it only turns a little."""
        site = self._stand(i, 0.0)
        self.near = 0.0 if self.calm else max(0.0, self.near - dt / 0.7)
        self.turned = 0.0 if self.calm else SWING * math.sin(max(0.0, self.risen - 1.0) * 0.35)
        start = np.array([float(LEVELS[i].start_mask >> k & 1) for k in range(3)])
        self.rise = self.rise + np.clip(start - self.rise, -dt / MEND, dt / MEND)
        self.lost, self.pulses = {}, {}
        self.fx3d.update(dt)
        up = 0.0 if self.calm else max(0.0, 1.0 - self.risen / 0.7) ** 2 * 9.0          # the block comes down when its floor is up
        block = m3.translate(0, up, 0) @ art3d.pose(LEVELS[i], LEVELS[i].initial())
        self.scene(gfx, site, self.camera(i, self.near), [(None, block)], dt, low=self.lows(site, {}))

    def scene(self, gfx, site: Site, cam: Camera, bodies: list, dt: float, on: int = 0, flare: float = 0.0, **show) -> None:
        """One picture of a level: the lake, the floors, the block and everything in the air."""
        t = 0.0 if self.calm else self.game.time
        self.risen += dt
        self.cam = cam
        self.shoot(gfx, site, cam, bodies, t, on, flare, show)

    def shoot(self, gfx, site: Site, cam: Camera, bodies: list, t: float, on: int, flare: float, show: dict) -> None:
        """Take the picture."""
        r, kit, g = self.r, self.kit, self.game
        place, look = site.place, site.place.look
        env = kit.env(look.key)
        frame = gfx.frame(4)
        frame.post = {**DEFAULT_POST, **art3d.POST, **look.post}            # the frame is everybody's: start from its own look
        far = math.dist(cam.position, cam.target)
        r.shadow_near, r.shadow_distance = max(1.0, far - 9.0), far + 16.0
        r.wind = (0.0, 0.0) if self.calm else (0.5, 0.2)
        block = self.block
        mid = bodies[0][1][:3, 3] if bodies else tp.place(site.level, site.level.goal)
        lamps = site.board.lights(look) + site.lake.lights(mid)
        for _which, m in bodies:
            if m[1, 3] > tp.WATER:
                lamps += block.light(look, m[:3, 3])
        r.begin(cam, env, lights=lamps + self.fx3d.lights(), fog=art3d.fog(look), time=t)
        block.eye = cam.position
        site.lake.draw(r, t)
        lit = None
        if self.pulses:
            lit = np.ones(len(site.board.order))
            for group, age in self.pulses.items():
                lit[site.board.group == group] = 1.0 + 1.5 * (1.0 - age / PULSE) ** 2
        site.board.draw(r, place, t=t, lit=lit, **show)
        for cell in show.get("gone", ()):                                  # what is left of a broken floor's post
            down = float(show["low"][site.board.where[cell]])
            if down < DEEP:
                r.draw(kit.shared().brittle[art3d.brittle_kind(cell)]["stone"], place.stone, site.board.at(cell, -down))
        for which, m in bodies:
            if which is None:
                block.draw(r, m, t, flare)
            else:
                block.draw_cube(r, which, m, t, on=which == on, flare=flare if which == on else 0.0)
        if g.screen == "play" and g.hint is not None and g.phase == "idle" and not g.over:
            self._sign(r, g.hint, t)
        self.fx3d.draw(r, place, kit.bits(), cam)
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)

    @property
    def block(self) -> art3d.Block:
        if getattr(self, "_block", None) is None:
            self._block = art3d.Block(self.kit.shared())
        return self._block

    def _sign(self, r, hint, t: float) -> None:
        """The arrow of a hint, on the floor before the block or the cube it is about."""
        g, bits = self.game, self.kit.bits()
        cube, d = hint
        dx, dz = rules.DIRS[d][0], -rules.DIRS[d][1]
        mine = rules.cells(g.state) if cube is None else (rules.cells(g.state)[cube],)
        x, _y, z = max((self.spot(c, 0.0) for c in mine), key=lambda p: p[0] * dx + p[2] * dz)
        go = 1.05 + (0.0 if self.calm else 0.12 * (0.5 + 0.5 * math.sin(g.hint_t * 6.0)))
        m = m3.translate(x + dx * go, 0.05, z + dz * go) @ m3.rotate_y(math.atan2(-dx, -dz)) @ m3.scale(1.05, 1.0, 1.05)
        r.draw(bits.arrow[0], bits.sign, m)
        r.draw(bits.arrow[1], bits.rim, m)


def _settle(t) -> np.ndarray:
    """0 to 1 for a pillar on its way up: fast, and a little too far before it settles."""
    k = np.clip(t, 0.0, 1.0) - 1.0
    return 1.0 + 1.7 * k ** 3 + 0.7 * k ** 2

"""Word Rescue drawn by the engine: the pop-up book, the explorer and the typewriter, driven by the game.

The view only reads the game's state; the rules stay in ``game.py`` and are the same in both windows. Moments it should
react to (a letter found, a balloon gone, the next word) arrive through ``event``.

Between two words the page turns: the layers fold flat, a leaf swings over with the next place on it, and the new
layers stand up. The explorer flies out of the picture first and comes back down when the page is open. None of this
holds the game up: the next word can be typed at once.

Nothing is made while you wait. ``Kit`` belongs to the window: it cuts the pages and prints the paper on a background
thread, and a page that isn't ready yet only makes the leaf wait.
"""

from __future__ import annotations

import math
import time

import numpy as np

from ...core.tween import out_back
from ...engine import math3d as m3
from ...engine.ahead import Ahead
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import Renderer3D
from ...shell.kit import damp
from . import art3d, cast3d, desk3d
from .art import BALLOON_COLORS
from .effects3d import GOLD, LEAF, Effects
from .hud3d import Hud
from .places3d import PLACES, build

GROW = 1.15                     # the explorer and balloons are drawn a little larger than modelled
TOP, DROP = 0.36, 0.9           # the top of the hat with every balloon, and how far below that the net holds it
FULL, LAND = 224.0, 322.0       # the same two heights in the classic window's panel
SKY = 6.2                       # how far up out of the picture it flies between words
LEAVE, ENTER = 0.6, 0.8         # seconds it takes to go, and to come back
FOLD, LEAF_TIME, RISE = 0.22, 0.42, 0.55        # the page: folding flat, the leaf going over, the next one standing up
FLIP = 0.3                      # seconds a tile takes to turn round
CARDS = 6                       # sheets of paper kept, the oldest thrown away first
PAUSE = 0.05                    # between one missed letter turning round and the next


class Kit:
    """What every game shares for as long as the window is open, made ahead of time."""

    def __init__(self, host):
        self.ctx = host.ctx
        self.ahead = Ahead(threaded=not host.headless)
        self.r = r = Renderer3D(host.ctx, (1280, 720), shadow_size=2048, cascades=1)
        r.shadow_near, r.shadow_distance = 10.8, 18.5              # from the front of the desk to the lamp
        r.shadow_softness, r.ssao_radius = 1.6, 0.35
        self._env = None
        self._sent: set = set()
        self._cards: list = []

    # ------------------------------------------------------------------ things, by name
    def _make(self, name):
        if isinstance(name, tuple) and name[0] == "page":
            return lambda: self.get("book").load(build(name[1])) or name[1]
        if isinstance(name, tuple):
            return lambda: self.get("desk").sheet_for(*name[1:])
        return {"desk": lambda: desk3d.Desk(self.ctx), "book": lambda: art3d.Book(self.ctx), "explorer": lambda: cast3d.Explorer(self.ctx),
                "balloons": lambda: cast3d.Balloons(self.ctx), "net": lambda: cast3d.Net(self.ctx), "bits": lambda: cast3d.Bits(self.ctx)}[name]

    SET = ("book", "explorer", "balloons", "net", "bits", "desk")

    def get(self, name):
        return self.ahead.get(name, self._make(name))

    def ask(self, *places) -> None:
        """Have the desk made, then these places, in this order."""
        first, *rest = places
        for name in (*self.SET[:1], ("page", first), *self.SET[1:], *(("page", p) for p in rest)):
            self.ahead.ask(name, self._make(name))

    def ask_card(self, title: str, letters: int) -> None:
        """Print a sheet of paper; the oldest goes when there are too many."""
        name = ("card", title, letters)
        if name in self._cards:
            self._cards.remove(name)
        self._cards.append(name)
        self.ahead.ask(name, self._make(name))
        while len(self._cards) > CARDS and self.ahead.ready(self._cards[0]):
            old = self.ahead.drop(self._cards.pop(0))
            if old is not None:
                old.base_color_tex.release()

    def card(self, title: str, letters: int):
        """The sheet, or None while it is still being printed."""
        name = ("card", title, letters)
        return self.get(name) if self.ahead.ready(name) else None

    @property
    def env(self):
        if self._env is None:
            self._env = art3d.room(self.ctx)
        return self._env

    # ------------------------------------------------------------------ to the GPU, a little at a time
    def warm(self, place: str, seconds: float = 0.004) -> bool:
        """Send the desk and a place to the GPU, about ``seconds``' worth at a time; True once all of it is there."""
        if place in self._sent:
            return True
        if not all(self.ahead.ready(n) for n in (*self.SET, ("page", place))):
            return False
        whole = not self.ahead.threaded                 # all at once: tests and screenshots go by frames, not by seconds
        self.get(("page", place))
        end = math.inf if whole else time.perf_counter() + seconds
        desk, net, bits = self.get("desk"), self.get("net"), self.get("bits")
        things = (self.get("book").parts(place) + desk.owned + self.get("explorer").pieces + self.get("balloons").pieces
                  + net.pieces + [net.stripes] + bits.pieces + bits.pictures)
        for thing in things:
            if not thing.uploaded:
                thing.upload()
                if time.perf_counter() > end:
                    return False
        if self._env is None:
            self.env                                    # noqa: B018 - paints the room and works out its light
            if not whole:
                return False
        self._sent.add(place)
        return True

    def ready(self, place: str) -> bool:
        return place in self._sent

    def release(self) -> None:
        for name in self._cards:
            sheet = self.ahead.drop(name)
            if sheet is not None:
                sheet.base_color_tex.release()
        self.ahead.release()
        self.r.release()


class _Tile:
    """A wooden tile on the carriage: which letter it carries and how far round it is."""

    __slots__ = ("ch", "x", "k", "size", "next", "missed", "wait", "going")

    def __init__(self, ch: str, x: float, size: float = 1.0):
        self.ch, self.x, self.size = ch, x, size
        self.k = 0.0                    # 0 shows its back, 1 its letter
        self.next = None                # the letter it takes for the next word, once it shows its back again
        self.missed = False             # turned because the word was lost
        self.wait = 0.0
        self.going = False              # the next word is shorter: it goes


class RescueView:
    """Draws one game, from the book opening to the last frame."""

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("word_rescue.kit", lambda _ctx: Kit(host))
        self.r = self.kit.r
        self.ui_size = host.gfx.ui_size
        self.hud = Hud(self, host)
        self.show_hud = True
        self.fx3d = Effects(41, game.app.settings["particles"])
        self.last, self.dt = None, 1 / 60
        self.page = game.category                       # the place the book is open at
        self.before = None                              # the one whose leaf is on its way over
        self.phase = "rise"                             # "fold", "leaf", "rise", or None when the page stands open
        self.up, self.leaf = 0.0, 0.0
        self.again = False                              # another word came while the leaf was in the air
        self.away = 1.0                                 # how far out of the picture the explorer is
        self.tiles: list[_Tile] = []
        self.net_sag = 0.16
        self.sit = 0.0
        self.tilt, self.tilt_v = 0.0, 0.0               # the rig swinging after a balloon goes
        self.hint_press = 0.0
        self.sheet = None
        self.rig = m3.identity()
        self.light = dict(lamp=PLACES[self.page].lamp, power=PLACES[self.page].power)
        self._deal()
        others = [n for n in PLACES if n != self.page] if game.mode == "Mixed" else []
        self.kit.ask(self.page, *others)
        self.loaded = self.kit.warm(self.page, seconds=0.0)
        if self.calm:
            self.phase, self.up, self.away = None, 1.0, 0.0

    @property
    def calm(self) -> bool:
        return self.game.reduced_motion

    # ------------------------------------------------------------------ the classic window's pixels and the screen
    @property
    def scale(self) -> float:
        """UI pixels to one of the classic window's: the whole layout always fits."""
        return min(self.ui_size[0] / 1280.0, self.ui_size[1] / 720.0)

    def pick(self, pos) -> tuple[float, float]:
        """A pointer position (UI pixels) in the classic window's pixels, which the keys' areas are in."""
        k = self.scale
        return 640.0 + (pos[0] - self.ui_size[0] / 2) / k, 360.0 + (pos[1] - self.ui_size[1] / 2) / k

    def pick_ui(self, px: float, py: float) -> tuple[float, float]:
        """A pixel of the classic window, in UI pixels."""
        k = self.scale
        return self.ui_size[0] / 2 + (px - 640.0) * k, self.ui_size[1] / 2 + (py - 360.0) * k

    def project(self, x: float, y: float, z: float = 0.0) -> tuple[float, float]:
        """Where a point of the world shows, in UI pixels."""
        return self.pick_ui(*art3d.project(x, y, z))

    def tile_top(self, i: int | None = None) -> tuple[float, float, float]:
        """Just above letter ``i``'s tile (or the middle of the word)."""
        _w, h, xs = desk3d.tile_layout(len(self.game.letters))
        x = desk3d.X0 if i is None else xs[i]
        return x, desk3d.TILE_AT[0] + h, desk3d.TILE_AT[1] + 0.1

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g, fx = self.game, self.fx3d
        if kind == "word":
            self._deal()
            self._turn_page()
        elif kind == "right":
            for i, c in enumerate(g.letters):
                if c == kw["letter"]:
                    x, y, z = self.tile_top(i)
                    fx.sparkle((x, y - 0.4, z + 0.1), 8, LEAF if not kw["hinted"] else GOLD, 1.3, 0.16)
        elif kind == "pop":
            at = self.balloon_at(kw["slot"])
            fx.burst(at, BALLOON_COLORS[kw["slot"]])
            self.tilt_v += -1.1 if at[0] > art3d.BOOK[0] else 1.1
        elif kind == "land":
            x, floor = art3d.BOOK
            fx.puff((x, floor + 0.3, 0.1), 7, 0.24, 0.26, 1.3)
        elif kind == "solved":
            x = self.tile_top()
            for i in range(len(g.letters)):
                tx, ty, tz = self.tile_top(i)
                fx.sparkle((tx, ty, tz), 5, GOLD, 1.8, 0.1, 0.8)
            fx.confetti((art3d.BOOK[0], 0.9, 0.5), 46, 3.6, 0.35)
            fx.confetti((x[0], x[1] + 0.1, x[2]), 30, 3.0, 0.5, 2.0)
            fx.flash((art3d.BOOK[0], 1.0, 1.6), GOLD, 12.0, 6.0, 0.5)
        elif kind == "hint":
            self.hint_press = 1.0
            x, y, z = self.tile_top(kw["index"])
            fx.sparkle((x, y - 0.3, z + 0.1), 14, GOLD, 1.7, 0.2, 0.8)
        self.hud.event(kind, **kw)

    def _deal(self) -> None:
        """Tiles for the game's word: those on the carriage turn their backs and shuffle along to make room."""
        g = self.game
        _w, _h, xs = desk3d.tile_layout(len(g.letters))
        stay = [t for t in self.tiles if not t.going]
        for t, ch in zip(stay, g.letters, strict=False):
            t.next = ch
        for ch, x in list(zip(g.letters, xs, strict=True))[len(stay):]:
            self.tiles.append(_Tile(ch, x, 0.0 if stay else 1.0))
        for t in stay[len(g.letters):]:
            t.going = True
        self.kit.ask_card(g.category, len(g.letters))

    def _turn_page(self) -> None:
        if self.phase in (None, "rise"):
            self.phase = "fold"
        elif self.phase == "leaf":
            self.again = True

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last is None else max(0.0, min(0.1, g.time - self.last))
        self.last, self.dt = g.time, dt
        if not self.loaded:
            self.loaded = self.kit.warm(self.page, seconds=0.012)
            if not self.loaded:
                self.hud.loading(gfx, dt)
                return
        self._pages(dt)
        self._motion(dt)
        self._tiles(dt)
        self.fx3d.update(dt)
        self._scene(gfx, dt)
        if self.show_hud:
            self.hud.draw(gfx, dt)

    def _pages(self, dt: float) -> None:
        """The page folding, turning and standing up."""
        want = self.game.category
        if self.calm:                                   # no leaf: the next place is simply there
            if want != self.page and self.kit.warm(want):
                self.page = want
            self.phase, self.up, self.before = None, 1.0, None
            return
        if self.phase == "fold":
            self.up = max(0.0, self.up - dt / FOLD)
            # a page still being cut (or on its way to the GPU) makes the leaf wait, never the game
            if self.kit.warm(want) and self.up <= 0.0 and self.away > 0.85:
                self.before, self.page, self.leaf, self.phase = self.page, want, 0.0, "leaf"
        elif self.phase == "leaf":
            self.leaf += dt / LEAF_TIME
            if self.leaf >= 1.0:
                self.before, self.phase = None, "rise"
                if self.again:
                    self.phase, self.again = "fold", False
        elif self.phase == "rise":
            self.up = min(1.0, self.up + dt / RISE)
            if self.up >= 1.0:
                self.phase = None
        if self.phase is None and self.game.state == "play" and self.away <= 0.0:
            self._send_ahead()

    def _send_ahead(self) -> None:
        """Send the rest of the book to the GPU while the picture is still, when a longer frame doesn't show."""
        kit = self.kit
        if kit.ahead.threaded:
            waiting = next((n for n in PLACES if kit.ahead.ready(("page", n)) and not kit.ready(n)), None)
            if waiting is not None:
                kit.warm(waiting, 0.002)

    def _leaving(self) -> bool:
        """Whether the explorer is on its way out: saved, picked up out of the net, or making room for the page."""
        g = self.game
        if self.phase == "fold" or (self.phase == "leaf" and self.leaf < 0.6):
            return True
        return (g.state == "win" and g.state_t > 0.75) or (g.state == "lose" and g.landed and g.lives > 0 and g.state_t > 2.0)

    def _motion(self, dt: float) -> None:
        g = self.game
        if self.calm:
            self.away = 0.0
        elif self._leaving():
            self.away = min(1.0, self.away + dt / LEAVE)
        else:
            self.away = max(0.0, self.away - dt / ENTER)
        seated = g.landed and self.away <= 0.0 and g.state_t > 0.3
        self.sit += ((1.0 if seated else 0.0) - self.sit) * min(1.0, dt * (9 if seated else 14))
        steps = max(1, int(dt * 240))
        for _ in range(steps):
            self.tilt_v += (-60.0 * self.tilt - 5.0 * self.tilt_v) * dt / steps
            self.tilt += self.tilt_v * dt / steps
        self.hint_press = max(0.0, self.hint_press - dt * 4)

    @property
    def hat(self) -> float:
        """The height of the hat's top."""
        return TOP - DROP * (self.game.top_v - FULL) / (LAND - FULL) + SKY * self.away ** 2

    def balloon_at(self, slot: int) -> np.ndarray:
        """Where a balloon is in the world."""
        spot = cast3d.Balloons.spot(slot, self.game.time, slot * 1.7, self.calm)
        return (self.rig @ m3.translate(0, cast3d.TALL + cast3d.KNOT_UP, 0) @ np.array([*spot, 1.0]))[:3]

    def _tiles(self, dt: float) -> None:
        g = self.game
        _w, _h, xs = desk3d.tile_layout(len(g.letters))
        lost = (g.state == "lose" and g.landed) or g.state == "over"
        i = missing = 0
        for t in list(self.tiles):
            if t.going:
                t.k = max(0.0, t.k - dt / FLIP)
                t.size -= dt / 0.25 if t.k <= 0.5 else 0.0
                if t.size <= 0.0:
                    self.tiles.remove(t)
                continue
            if i >= len(xs):
                break
            t.x += (xs[i] - t.x) * min(1.0, dt * 11)
            t.size = min(1.0, t.size + dt / 0.25)
            if t.next is not None:                      # back to its back first, then it is a new letter
                t.k = max(0.0, t.k - dt / FLIP)
                if t.k <= 0.0:
                    t.ch, t.next, t.missed, t.wait = t.next, None, False, 0.0
            else:
                known = t.ch in g.revealed and g.slot_delay[i] <= 0
                if lost and t.ch not in g.revealed:
                    t.missed = True
                    t.wait += dt
                    known = t.wait > PAUSE * missing
                    missing += 1
                t.k = max(0.0, min(1.0, t.k + (dt if known else -dt) / FLIP))
            i += 1

    def release(self) -> None:
        """The game is over and gone (the desk and the book stay for the next one)."""
        self.fx3d.clear()
        self.tiles.clear()

    # ------------------------------------------------------------------ the scene
    def _put(self, pieces, at) -> None:
        for part, mat, m, tint in pieces:
            self.r.draw(part, mat, at @ m, **({} if tint is None else {"tint": tint}))

    def _scene(self, gfx, dt: float) -> None:
        g, r, kit = self.game, self.r, self.kit
        book, desk = kit.get("book"), kit.get("desk")
        place = PLACES[self.page]
        lights = desk.lights() + self.fx3d.lights()
        glow = max(0.0, (self.up - 0.5) * 2)            # lamps and fires on the page come up as it opens
        for li in book.lights(self.page):
            li.intensity *= glow
            if glow > 0:
                lights.append(li)
        self._light(place, dt)
        frame = gfx.frame(4)
        frame.post = {**DEFAULT_POST, "bloom": 0.1, "threshold": 1.0, "vignette": 0.3, "contrast": 1.03, **place.post}
        cam = art3d.camera(gfx.size[0] / max(1, gfx.size[1]))
        ox, oy = g.shake.offset
        cam.position = (cam.position[0] - ox / 100, cam.position[1] + oy / 100, cam.position[2])
        cam.target = (cam.target[0] - ox / 100, cam.target[1] + oy / 100, cam.target[2])
        r.begin(cam, kit.env, lights=lights, fog=None, time=g.time)
        desk.draw_room(r)
        turning = (self.before, _ease(self.leaf)) if self.phase == "leaf" else None
        book.draw(r, self.page, self.up, turning)
        self._rig(desk)
        self._machine(desk)
        self.fx3d.draw(r, kit.get("bits"))
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)

    def _light(self, place, dt: float) -> None:
        """The desk lamp eases from one page's colour and strength to the next's."""
        k = 1.0 if self.calm else min(1.0, dt * 4)
        now = self.light
        now["power"] += (place.power - now["power"]) * k
        now["lamp"] = tuple(a + (b - a) * k for a, b in zip(now["lamp"], place.lamp, strict=True))
        art3d.light(self.kit.env, _Lamp(tuple(now["lamp"]), now["power"]))

    def _rig(self, desk) -> None:
        """The explorer under the balloons, and the net."""
        g, kit = self.game, self.kit
        x, floor = art3d.BOOK
        t, still = g.time, self.calm
        alive = [b for b in g.balloons if b.alive]
        falling = g.state == "lose" and not g.landed
        sway = 0.0 if still or g.landed else 0.035 * math.sin(t * 0.9)
        lean = self.tilt * 0.35 + (0.05 * math.sin(t * 3.1) if g.landed and not still else 0.0)
        soles = self.hat + (0.0 if still or g.landed else 0.03 * math.sin(t * 1.4)) - cast3d.TALL * GROW
        body = soles - cast3d.SEAT * GROW * self.sit
        self.rig = m3.translate(x + 0.03 + sway, body, 0) @ m3.scale(GROW)
        scared = g.expression == "scared"
        up_again = g.state == "lose" and self.away > 0.0            # picked up out of the net
        explorer = kit.get("explorer")
        self._put(explorer.pose(g.expression if not up_again else "happy", t, swing=0.0 if g.landed or still else 0.16 * math.cos(t * 1.4),
                                kick=1.0 if scared and not still and not g.landed else 0.0, lean=lean, holding=bool(alive),
                                arms=1.0 if falling or up_again else -0.3, still=still, sit=self.sit), self.rig)
        if alive:
            sizes = [(b.slot, max(0.0, out_back(min(1.0, b.scale))) * (1.0 + (0.28 * min(1.0, b.pop_t / 0.09) if b.pop_t >= 0 else 0.0)))
                     for b in alive]
            self._put(kit.get("balloons").pose(sizes, t, sway + self.tilt * 0.25, still),
                      self.rig @ m3.translate(0, cast3d.TALL + cast3d.KNOT_UP, 0))
        # the net gives under the boots, and folds away with the page
        rim = floor + cast3d.NET_RIM
        press = rim - soles + 0.01 if g.landed and self.away < 0.05 else 0.0
        self.net_sag = press if press > self.net_sag else damp(self.net_sag, max(0.16, press), 14, self.dt)
        stand = min(1.0, self.up * 1.6) if self.phase != "leaf" else 0.0
        if stand > 0.02:
            self._put(kit.get("net").pose(min(0.49, self.net_sag)), m3.translate(x, floor, 0) @ m3.scale(1.0, stand, 1.0))

    def _machine(self, desk) -> None:
        """The typewriter, its keys and the word on its carriage."""
        g, r = self.game, self.r
        flipped = not self.tiles or self.tiles[0].next is None
        if self.sheet is None or flipped:               # the paper changes with the tiles
            self.sheet = self.kit.card(g.category, len(g.letters)) or self.sheet
        desk.draw_machine(r, g.category, len(g.letters), self.sheet)
        shake = {ch: math.sin(s * 60) * 0.04 * min(1.0, s / 0.3) for ch, s in g.key_shake.items()}
        beat = 1.0 if self.calm else 0.8 + 0.4 * math.sin(g.time * 6)
        desk.draw_keys(r, g.key_state, g.key_press, g.hints_left, self.hint_press, live=g.can_hint(), shake=shake, over=g.hovered(),
                       focus=g.focused(), glow=beat)
        w, h, _xs = desk3d.tile_layout(len(g.letters))
        for t in self.tiles:
            desk.draw_tile(r, t.ch, t.x, w, h, _ease(t.k), t.missed, max(0.01, t.size))


class _Lamp:
    """The desk lamp part-way between two pages (what ``art3d.light`` reads of a place)."""

    __slots__ = ("lamp", "power")

    def __init__(self, lamp, power):
        self.lamp, self.power = lamp, power


def _ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


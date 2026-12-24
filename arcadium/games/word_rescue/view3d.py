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

from ...core.tween import Wobble, clamp, out_back
from ...engine import math3d as m3
from ...engine.ahead import Ahead
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import Renderer3D
from ...shell.kit import damp
from . import art3d, cast3d, desk3d
from .art import BALLOON_COLORS
from .effects3d import GOLD, LEAF, WHITE, Effects
from .hud3d import Hud
from .life3d import Life, flicker, stir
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
FEED = 0.55                     # seconds for a new sheet of paper: the old one whisked away, the next rolled in
HAT_FALL = 9.0                  # how fast a hat comes down
BOOK_PX = 268                   # where the book is heard: its middle in the classic window's pixels
RED, PINK = (255, 84, 72), (255, 120, 150)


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

    __slots__ = ("ch", "x", "k", "size", "next", "missed", "wait", "going", "gleam")

    def __init__(self, ch: str, x: float, size: float = 1.0):
        self.ch, self.x, self.size = ch, x, size
        self.k = 0.0                    # 0 shows its back, 1 its letter
        self.next = None                # the letter it takes for the next word, once it shows its back again
        self.missed = False             # turned because the word was lost
        self.wait = 0.0
        self.going = False              # the next word is shorter: it goes
        self.gleam = None               # the colour it glints as its letter comes round


class RescueView:
    """Draws one game, from the book opening to the last frame."""

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("word_rescue.kit", lambda _ctx: Kit(host))
        self.r = self.kit.r
        self.ui_size = host.gfx.ui_size
        self.hud = Hud(self, host)
        self.show_hud = True
        self.shot = None                                # another camera for a picture (tools/word_rescue_shots.py)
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
        self.hint_press = 0.0
        self.relit, self.lamps = 0.0, game.hints            # a hint's lamp coming back on, and how many were on
        self.sheet, self.old_sheet = None, None         # the paper in the machine, and the one on its way out
        self.feed, self.fresh = 1.0, True               # how far the new one is in; another is due
        # things on springs
        self.tilt = Wobble(60.0, 5.0)                   # the rig swinging after a balloon goes
        self.bob = Wobble(130.0, 8.0)                   # the explorer jerked up or down
        self.nudge = Wobble(85.0, 5.0, np.zeros((6, 3)))        # each balloon knocked from its place
        self.carriage = Wobble(170.0, 14.0)             # the carriage stepping along, or running back
        self.knock = Wobble(260.0, 15.0, np.zeros(3))   # the camera
        self.jolt = self.rattle = 0.0                   # the page quivering, the tiles rattling (1 just after a knock)
        self.close = 0.0                                # how near the camera has come: only while no key is live
        # the explorer's own small life
        self.mind = np.random.default_rng(47)
        self.smile = self.wince = self.blink = self.wave = 0.0
        self.blink_in, self.idle_in, self.sweat_in = 2.0, 3.0, 0.5
        self.gaze, self.look, self.watch = (0.0, 0.0), np.zeros(2), 0.0
        self.hat_up, self.hat_v, self.hat_off = 0.0, 0.0, False
        self.strings: list = []                         # [slot, age] of balloons that have just burst
        self.life = Life(self.fx3d)
        self.opened = False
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
        """Something has happened in the game (see ``WordRescue._tell``)."""
        react = getattr(self, "_on_" + kind, None)
        if react is not None:
            react(**kw)
        self.hud.event(kind, **kw)

    def _on_word(self) -> None:
        self._deal()
        self._turn_page()
        self.fresh = True
        self.hat_up, self.hat_v, self.hat_off = 0.0, 0.0, False
        self._shove(carriage=4.6)

    def _on_right(self, letter: str, hinted: bool) -> None:
        colour = GOLD if hinted else LEAF
        start = self.key_at("hint" if hinted else letter)
        for i, c in enumerate(self.game.letters):
            if c == letter:
                x, y, z = self.tile_top(i)
                self.fx3d.dart(start, (x, y - 0.45, z + 0.12), colour, 0.24 if hinted else 0.15, 0.06 if hinted else 0.045, 0.35 if hinted else 0.12)
                if i < len(self.tiles):
                    self.tiles[i].gleam = colour
                self._watch(x, y)
        self.smile = 0.75
        self._shove(bob=0.85, carriage=-0.7)

    def _on_wrong(self, letter: str, slot: int) -> None:
        """The letter flies off and bursts a balloon."""
        x, y, z = self.key_at(letter)
        at = self.balloon_at(slot)
        self.fx3d.dart((x, y, z), at, RED, 0.095, 0.07)
        self.fx3d.puff((x, y + 0.05, z), 3, 0.09, 0.22, 0.35)
        self._watch(at[0], at[1])
        self.smile, self.rattle = 0.0, 1.0

    def _on_pop(self, slot: int) -> None:
        at = self.balloon_at(slot)
        self.fx3d.burst(at, BALLOON_COLORS[slot])
        side = -1.0 if at[0] > art3d.BOOK[0] else 1.0
        self.strings.append([slot, 0.0])
        self.wince = 0.34
        self._shove(tilt=1.1 * side, bob=-1.9, knock=(0.35 * side, 0.45, 0.0), jolt=0.45)
        if not self.calm:                               # the others are blown aside
            spots = np.array(cast3d.SPOTS)
            away = spots - spots[slot]
            d = np.linalg.norm(away, axis=1, keepdims=True)
            self.nudge.kick(away / np.maximum(d, 0.3) * 1.5 / np.maximum(d, 0.6))

    def _on_lost(self) -> None:
        self.wince = 0.0

    def _on_land(self) -> None:
        x, floor = art3d.BOOK
        self.fx3d.puff((x, floor + 0.3, 0.1), 7, 0.24, 0.26, 1.3)
        self.bob.still()
        self._shove(knock=(0.0, -1.5, 0.0), jolt=1.0)
        if not self.calm:                               # the net throws the hat up, and it comes down a moment later
            self.hat_v, self.hat_off = 2.5, True

    def _on_solved(self, gain: int, parts: list, won_back: bool) -> None:
        g, fx = self.game, self.fx3d
        x, y, z = self.tile_top()
        heart = (art3d.BOOK[0], 0.9, 0.5)
        fx.confetti(heart, 46, 3.6, 0.35)
        fx.confetti((x, y + 0.1, z), 30, 3.0, 0.5, 2.0)
        fx.flash((art3d.BOOK[0], 1.0, 1.6), GOLD, 12.0, 6.0, 0.5)
        if g.wrong_count == 0:                          # not one wrong letter: rings of light round the whole rig
            fx.ring((art3d.BOOK[0], 1.0, 0.45), GOLD, 1.9, 1.3, 0.6)
            fx.ring((art3d.BOOK[0], 1.0, 0.45), WHITE, 1.35, 1.0, 0.42)
            fx.sparkle(heart, 22, GOLD, 3.4, 0.5, 1.0)
        if won_back:                                    # a life flies up to the others
            u, v = self.hud.heart_at(g.lives - 1)
            k = self.scale
            to = art3d.unproject(640.0 + (u - self.ui_size[0] / 2) / k, 360.0 + (v - self.ui_size[1] / 2) / k, 1.0)
            fx.dart(heart, (*to, 1.0), PINK, 0.55, 0.09, 0.5)
        self._shove(bob=1.6)

    def _on_hint(self, letter: str, index: int, cost: int) -> None:
        self.hint_press = 1.0
        x, y, z = self.key_at("hint")
        self.fx3d.sparkle((x, y + 0.1, z), 10, GOLD, 1.3, 0.12, 0.6)
        self.fx3d.flash((x, y + 0.6, z + 0.3), GOLD, 5.0, 2.6, 0.35)

    def _on_refused(self, why: str) -> None:
        """No hint to be had: the key only gives a little."""
        self.hint_press = 0.4

    def _shove(self, tilt: float = 0.0, bob: float = 0.0, carriage: float = 0.0, knock=None, jolt: float = 0.0) -> None:
        """Set things swinging; with reduced motion they stay where they are."""
        if self.calm:
            return
        self.tilt.kick(tilt)
        self.bob.kick(bob)
        self.carriage.kick(carriage)
        if knock is not None:
            self.knock.kick(np.array(knock))
        self.jolt = max(self.jolt, jolt)

    def key_at(self, ch: str) -> tuple[float, float, float]:
        """Where a key is in the world: a letter, or "hint"."""
        return (desk3d.X0 - 0.62, desk3d.BAR_AT[0] + 0.05, desk3d.BAR_AT[1]) if ch == "hint" else desk3d.key_spots()[ch]

    def _watch(self, x: float, y: float) -> None:
        """The explorer turns to look at something for a moment."""
        self.gaze = self._toward(x, y)
        self.watch = 0.7

    def _toward(self, x: float, y: float) -> tuple[float, float]:
        """How far the head turns to look at a point of the picture: round, and up."""
        x0, head = art3d.BOOK[0], self.hat - 0.45
        return clamp(0.06 * (x - x0) - 0.02, -0.4, 0.36), clamp(0.3 * (y - head) / (1.0 + 0.35 * abs(x - x0)), -0.34, 0.42)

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
            if not self.calm:
                self.game.hear("wr_fold", BOOK_PX, 0.7)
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
        self._mood(dt)
        self._tiles(dt)
        if not self.calm:
            self.life.update(self.page, dt)
        self.fx3d.update(dt)
        self._scene(gfx, dt)
        if self.show_hud:
            self.hud.draw(gfx, dt)

    def _pages(self, dt: float) -> None:
        """The page folding, turning and standing up."""
        g = self.game
        want = g.category
        if not self.opened:
            self.opened = True
            g.hear("wr_rise", BOOK_PX, 0.7)
        if self.calm:                                   # no leaf: the next place is simply there
            if want != self.page and self.kit.warm(want):
                self.page = want
                g.hear("wr_leaf", BOOK_PX, 0.4)
            self.phase, self.up, self.before = None, 1.0, None
            return
        if self.phase == "fold":
            self.up = max(0.0, self.up - dt / FOLD)
            # a page still being cut (or on its way to the GPU) makes the leaf wait, never the game
            if self.kit.warm(want) and self.up <= 0.0 and self.away > 0.85:
                self.before, self.page, self.leaf, self.phase = self.page, want, 0.0, "leaf"
                g.hear("wr_leaf", BOOK_PX, 0.8)
        elif self.phase == "leaf":
            self.leaf += dt / LEAF_TIME
            if self.leaf >= 1.0:
                self.before, self.phase = None, "rise"
                self._leaf_down()
                if self.again:
                    self.phase, self.again = "fold", False
                else:
                    g.hear("wr_rise", BOOK_PX, 0.75, after=0.06)
        elif self.phase == "rise":
            self.up = min(1.0, self.up + dt / RISE)
            if self.up >= 1.0:
                self.phase = None
        if self.phase is None and self.game.state == "play" and self.away <= 0.0:
            self._send_ahead()

    def _leaf_down(self) -> None:
        """The leaf slaps against the back page: dust from its edges, and the book shakes."""
        x, floor = art3d.BOOK
        for u in (-1.0, -0.35, 0.35, 1.0):
            self.fx3d.puff((x + 1.7 * u, floor + 4.6 - 0.4 * abs(u), art3d.BACK + 0.25), 1, 0.2, 0.2, 0.7)
            self.fx3d.puff((x + 1.7 * u, floor + 0.1, art3d.BACK + 0.4), 1, 0.2, 0.24, 0.9)
        self._shove(knock=(0.0, 0.0, 0.5))
        self.game.feel("page")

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
            if self.away <= 0.0:
                g.hear("wr_lift", BOOK_PX, 0.55)
            self.away = min(1.0, self.away + dt / LEAVE)
        elif self.away > 0.0:
            self.away = max(0.0, self.away - dt / ENTER)
            if self.away <= 0.0:                        # the ropes take the weight
                self._shove(bob=-0.8, tilt=0.35)
        seated = g.landed and self.away <= 0.0 and g.state_t > 0.3
        self.sit += ((1.0 if seated else 0.0) - self.sit) * min(1.0, dt * (9 if seated else 14))
        for thing in (self.tilt, self.bob, self.nudge, self.carriage, self.knock):
            thing.update(dt)
        self.jolt = max(0.0, self.jolt - dt * 1.9)
        self.rattle = max(0.0, self.rattle - dt * 4)
        self.hint_press = max(0.0, self.hint_press - dt * 4)
        self.relit = max(0.0, self.relit - dt * 2.2)
        if g.state == "play" and g.state_t > 0.5 and g.hints != self.lamps:
            if g.hints > self.lamps and not self.calm:
                self.relit = 1.0
            self.lamps = g.hints
        self.feed = min(1.0, self.feed + dt / FEED)
        # the camera comes a little nearer to a rescue or a fall, and is back before the next word can be typed
        near = 0.0 if self.calm else 1.0 if g.state == "win" and g.state_t < 0.95 else 1.4 if g.state == "lose" and g.landed and g.state_t < 2.1 else 0.0
        self.close = damp(self.close, near, 3.5 if near else 7.0, dt)
        for it in self.strings:
            it[1] += dt
        self.strings = [it for it in self.strings if it[1] < 0.55]
        self._hat(dt)

    def _hat(self, dt: float) -> None:
        """The hat stays behind when the explorer drops, is thrown up by the net, and comes down where it belongs."""
        g = self.game
        if self.calm:
            return
        if g.state == "lose" and not g.landed:
            self.hat_up = damp(self.hat_up, 0.17, 9, dt)
        elif self.hat_off:
            self.hat_v -= HAT_FALL * dt
            self.hat_up += self.hat_v * dt
            if self.hat_up <= 0.0:
                self.hat_up, self.hat_v, self.hat_off = 0.0, 0.0, False
                x, _floor = art3d.BOOK
                self.fx3d.puff((x, self.hat - 0.3, 0.3), 3, 0.09, 0.2, 0.6)
                g.hear("wr_pat", BOOK_PX, 0.8)
                g.feel("hat")

    def _mood(self, dt: float) -> None:
        """What the explorer does with its face: it blinks, looks at whatever happens, smiles at a letter found."""
        g, mind = self.game, self.mind
        self.smile, self.wince, self.watch = max(0.0, self.smile - dt), max(0.0, self.wince - dt), max(0.0, self.watch - dt)
        self.blink = max(0.0, self.blink - dt)
        if self.calm:
            self.look[:] = 0.0
            return
        self.blink_in -= dt
        if self.blink_in <= 0.0:                        # now and then twice in a row
            self.blink, self.blink_in = 0.13, 0.26 if mind.random() < 0.2 else mind.uniform(1.8, 4.6)
        self.idle_in -= dt
        if self.watch <= 0.0:
            over = g.hovered()
            if g.state == "win" or self.away > 0.0:
                self.gaze = (-0.25, 0.12)               # at you
            elif over is not None:
                self.gaze = self._toward(*self.key_at(over)[:2])
            elif self.idle_in <= 0.0:                   # at the word, mostly; at you, the balloons, the drop
                self.gaze = ((0.05, 0.0), (0.05, 0.0), (0.2, -0.04), (-0.42, 0.0), (0.0, 0.36), (0.1, -0.32))[int(mind.integers(6))]
                self.idle_in = mind.uniform(1.6, 4.5)
        self.look += (np.array(self.gaze) - self.look) * min(1.0, dt * 9)
        wave = g.state == "win" and g.state_t > 0.3
        self.wave = max(0.0, min(1.0, self.wave + (dt if wave else -dt) / 0.18))
        if g.state == "play" and g.alive == 1 and self.away <= 0.0:
            self.sweat_in -= dt
            if self.sweat_in <= 0.0:
                self.sweat_in = mind.uniform(0.7, 1.3)
                self.fx3d.drops((art3d.BOOK[0], self.hat - 0.36, 0.3), 0.3)

    @property
    def hat(self) -> float:
        """The height of the hat's top (when it is on). Each balloon that goes costs less height than the last one, whose
        going drops the explorer into the net."""
        u = (self.game.top_v - FULL) / (LAND - FULL)
        if 0.0 < u < 1.0:
            u = 0.7 * u + 0.3 * u ** 6
        return TOP - DROP * u + SKY * self.away ** 2 + self.bob.value

    def balloon_at(self, slot: int) -> np.ndarray:
        """Where a balloon is in the world."""
        spot = np.array(cast3d.Balloons.spot(slot, self.game.time, slot * 1.7, self.calm)) + self.nudge.value[slot]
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
                was, t.k = t.k, max(0.0, min(1.0, t.k + (dt if known else -dt) / FLIP))
                if was < 0.5 <= t.k and t.gleam is not None:
                    x, y, z = self.tile_top(i)
                    self.fx3d.sparkle((x, y - 0.4, z + 0.1), 14 if t.gleam is GOLD else 9, t.gleam, 1.4, 0.16, 0.7)
                    t.gleam = None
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
        alight = [1.0] * 3 if self.calm else flicker(self.page, g.time)
        book.shine(self.page, alight[0])
        for li, k in zip(book.lights(self.page), alight, strict=False):
            li.intensity *= glow * k
            if glow > 0:
                lights.append(li)
        self._light(place, dt)
        frame = gfx.frame(4)
        frame.post = {**DEFAULT_POST, "bloom": 0.1, "threshold": 1.0, "vignette": 0.3, "contrast": 1.03, **place.post}
        cam = art3d.camera(gfx.size[0] / max(1, gfx.size[1]), 1.0 + 0.028 * self.close, (art3d.BOOK[0], 0.2))
        ox, oy = g.shake.offset
        dx, dy, dz = (float(v) for v in self.knock.value)
        dx, dy = dx - ox / 100, dy + oy / 100
        cam.position = (cam.position[0] + dx, cam.position[1] + dy, cam.position[2] + dz)
        cam.target = (cam.target[0] + dx, cam.target[1] + dy, cam.target[2] + dz)
        if self.shot is not None:
            cam = self.shot
        r.begin(cam, kit.env, lights=lights, fog=None, time=g.time)
        desk.draw_room(r)
        turning = (self.before, _ease(self.leaf)) if self.phase == "leaf" else None
        jolt = self.jolt ** 2
        book.draw(r, self.page, self.up, turning, None if self.calm else lambda layer: stir(self.page, layer, g.time, jolt))
        self._rig(desk)
        self._machine(desk)
        if not self.calm:
            here = 0.0 if self.phase == "leaf" else clamp(self.up * 2.0 - 1.0)
            self.life.draw(r, kit.get("bits"), self.page, g.time, here, jolt)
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
        tilt = self.tilt.value
        lean = tilt * 0.35 + (0.05 * math.sin(t * 3.1) if g.landed and not still else 0.0)
        soles = self.hat + (0.0 if still or g.landed else 0.03 * math.sin(t * 1.4)) - cast3d.TALL * GROW
        body = soles - cast3d.SEAT * GROW * self.sit
        shiver = 0.007 * math.sin(t * 41.0) if g.state == "play" and len(alive) == 1 and not still else 0.0
        self.rig = m3.translate(x + 0.03 + sway + shiver, body, 0) @ m3.scale(GROW)
        scared = g.expression == "scared"
        up_again = g.state == "lose" and self.away > 0.0            # picked up out of the net
        mood = "happy" if up_again or (self.smile > 0.0 and g.state == "play" and not scared) else g.expression
        # a twirl for a word solved; squashed where the net stops it
        turn = 0.0 if still or g.state != "win" else math.tau * _ease(g.state_t / 0.7)
        flat = 0.13 * clamp((g.sag - 6.0) / 30.0, -0.6, 1.0) if g.landed and self.away <= 0.0 and not still else 0.0
        explorer = kit.get("explorer")
        self._put(explorer.pose(mood, t, face=0.32 + turn, swing=0.0 if g.landed or still else 0.16 * math.cos(t * 1.4) + 0.5 * tilt,
                                kick=1.0 if scared and not still and not g.landed else 0.0, lean=lean, holding=bool(alive),
                                arms=1.0 if falling or up_again else -0.3, still=still, sit=self.sit, look=self.look,
                                shut=self.wince > 0.0 or self.blink > 0.0, hat=(self.hat_up, 0.9 * self.hat_up if self.hat_off else 0.0),
                                wave=_ease(self.wave), tuck=0.0 if still else min(1.0, self.wince * 4.0)),
                  self.rig @ m3.scale(1.0 + 0.5 * flat, 1.0 - flat, 1.0 + 0.5 * flat))
        knot = m3.translate(0, cast3d.TALL + cast3d.KNOT_UP, 0)
        if alive:
            sizes = [(b.slot, max(0.0, out_back(min(1.0, b.scale))) * (1.0 + (0.28 * min(1.0, b.pop_t / 0.09) if b.pop_t >= 0 else 0.0)))
                     for b in alive]
            self._put(kit.get("balloons").pose(sizes, t, sway + tilt * 0.25, still, self.nudge.value), self.rig @ knot)
        for slot, age in self.strings:
            self._put(kit.get("balloons").loose(slot, age), self.rig @ knot)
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
        slide = self.carriage.value
        if self.sheet is None or (self.fresh and (not self.tiles or self.tiles[0].next is None)):       # with the tiles turned
            sheet = self.kit.card(g.category, len(g.letters))
            if sheet is not None:
                self.old_sheet, self.sheet, self.fresh = self.sheet, sheet, False
                self.feed = 1.0 if self.calm or self.old_sheet is None else 0.0
        papers = [(self.sheet, 0.0)] if self.sheet is not None else None
        if self.feed < 1.0:                             # the old sheet is whisked up and away, the new one rolls in
            out, into = self.feed / 0.42, 1.0 - max(0.0, self.feed - 0.3) / 0.7
            papers = ([(self.old_sheet, 3.6 * out * out)] if out < 1.0 else []) + ([(self.sheet, -1.95 * into ** 2)] if into < 1.0 else [])
        desk.draw_machine(r, g.category, len(g.letters), slide=slide, papers=papers,
                          bars=() if self.calm else [(ch, _strike(1.0 - k) * (0.5 if g.key_state.get(ch) == "bad" else 1.0)) for ch, k in g.key_press.items()])
        shake = {ch: math.sin(s * 60) * 0.04 * min(1.0, s / 0.3) for ch, s in g.key_shake.items()}
        beat = 1.0 if self.calm else 0.8 + 0.4 * math.sin(g.time * 6)
        desk.draw_keys(r, g.key_state, g.key_press, g.hints_left, self.hint_press, live=g.can_hint(), back=self.relit, shake=shake, over=g.hovered(),
                       focus=g.focused(), glow=beat)
        w, h, _xs = desk3d.tile_layout(len(g.letters))
        for i, t in enumerate(self.tiles):
            lift = lean = 0.0
            if not self.calm:
                lift = 0.02 * self.rattle * abs(math.sin(g.time * 55.0 + 2.1 * i))
                hop = (g.state_t - 0.3 - 0.055 * i) / 0.36 if g.state == "win" else 0.0          # a solved word jumps, letter by letter
                if 0.0 < hop < 1.0:
                    lift, lean = 0.24 * math.sin(math.pi * hop), 0.1 * math.sin(math.tau * hop)
            k = _ease(t.k) if t.next is not None or self.calm or t.k >= 1.0 else _settle(t.k)
            desk.draw_tile(r, t.ch, t.x + slide, w, h, k, t.missed, max(0.01, t.size), lift=lift, lean=lean)


class _Lamp:
    """The desk lamp part-way between two pages (what ``art3d.light`` reads of a place)."""

    __slots__ = ("lamp", "power")

    def __init__(self, lamp, power):
        self.lamp, self.power = lamp, power


def _ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def _settle(k: float) -> float:
    """A tile coming round: it swings a little past its letter and back."""
    k = max(0.0, min(1.0, k))
    return _ease(k) + 0.55 * k * k * k * (1.0 - k) * 2.0


def _strike(k: float) -> float:
    """A type bar over the time its key is down: up fast, against the paper, and back."""
    return k / 0.28 if k < 0.28 else max(0.0, 1.0 - (k - 0.36) / 0.5) if k > 0.36 else 1.0

"""Blockfall drawn by the engine: the House of Hours, with the rules' field as a window full of cut stones.

The view only reads the game's state; the rules stay in ``game.py`` and are the same in both windows. Moments it should react to (a
piece turns, drops or lies, a row is full) arrive through ``event``. A cell of the rules is a setting in the window, and the window
never moves in the picture.

Between the places that the rules know, a piece in hand is seen to slide, to turn and to sink (``Hand``). A full row burns, throws
its light into the hall and is used up. Every thirty lines of Marathon that light brings another hour with it: it runs over the
window while there is no piece in hand, and then over the walls and the floor, while you play on.

What has weight shows it: a piece that is dropped gives a blow, which runs on through the stones that lie there (``effects3d``), and
the hall behind the window feels it. ``life3d`` is what goes on in the hall by itself.

Nothing big is made while you play. ``Kit`` belongs to the window: a background thread builds a hall in about two seconds, the first
one while the game waits for it, the next one long before its first line.
"""

from __future__ import annotations

import math
import time

import numpy as np

from ...engine import math3d as m3
from ...engine.ahead import Ahead
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import PointLight, Renderer3D
from . import art3d, halls3d, life3d, stones3d, vista3d, window3d
from . import logic as L
from .effects3d import TIERS, Bits, Change, Effects, ease
from .life3d import Life
from .game import CLEAR_TIME, ULTRA_TIME, C
from .hud3d import Hud

KEPT = 3                        # halls that stay: this one, the next one, and the first, for whoever starts again
IN_HAND, LYING = 0.022, 0.0     # how far out of the window's plane a piece is held, and where it lies
ABOVE = 0.10                    # and how far while it is still over the window: in front of its frame
FOLLOW = 45.0                   # how fast a piece is seen to follow the rules, per second
TURN = 24.0                     # and how fast it is seen to turn
SET = 0.22                      # seconds until gold has become lead
PALE = 0.03                     # how much light is left in a stone that has gone out
KICK = 1.35                                     # how fast the hardest drop pushes the hall down behind the window, in metres a second
SHUDDER = 7.0                                   # degrees that a piece tries to turn when it can't
DIM = 0.34                                      # how much of the lamps' light is gone when the window is full
ROW_OUT = 0.035                 # seconds between one row going out and the next, when a run is over
WAITING = tuple(4.55 - i * 0.70 - 0.05 * (i > 0) for i in range(5))      # how high the next five wait beside the window
HELD_SIZE, NEXT_SIZE = 0.185, 0.163


# ---------------------------------------------------------------------------- what is on the graphics card
class Place:
    """A hall, with everything that is made for it alone. Made on any thread."""

    def __init__(self, ctx, key: str):
        look = art3d.LOOKS[key]
        art3d.surroundings(key)                      # (what polished things show of it: painted here, and kept for ``environment``)
        self.hall, self.glass = halls3d.Hall(ctx, key, life3d.furnish), window3d.Glass(ctx, look)
        self.stones, self.light = stones3d.Stones(ctx, look), window3d.Light(ctx, look)
        self.kept = [*self.stones.shapes, self.stones.glow_tex, self.glass.field, self.glass.side, self.glass.dial, *self.glass.pictures,
                     *self.hall.shapes, *self.hall.kit.pictures]

    def release(self) -> None:
        for thing in (self.hall, self.glass, self.stones, self.light):
            thing.release()


class Kit:
    """What every game shares for as long as the window is open."""

    def __init__(self, host):
        self.ctx = ctx = host.ctx
        self.maker = Ahead(threaded=not host.headless)
        self.r = r = Renderer3D(ctx, (1280, 720), shadow_size=2048, cascades=1)
        r.ssao_radius, r.ssao_strength, r.shadow_softness = 0.22, 1.2, 1.2
        r.shadow_near, r.shadow_distance = 3.0, 13.6
        self.bits, self.change = Bits(ctx), Change(ctx)
        self.halls: list[str] = []                   # those asked for, the last ones first
        self._air: dict = {}                         # a hall's light and what is outside its window: small, and kept for good
        self._sent: set = set()                      # what is on the graphics card already

    # ------------------------------------------------------------------ halls, by name
    def want(self, *keys: str) -> None:
        """These halls will be needed, in this order. Of the others, those that have not been used for longest are given up."""
        self.halls = [*keys, *(k for k in self.halls if k not in keys)]
        keep = max(KEPT, len(keys))
        self.halls = self.halls[:keep] + [old for old in self.halls[keep:] if not self._give_up(old)]
        for key in keys:
            self.maker.ask(key, lambda key=key: Place(self.ctx, key))

    def _give_up(self, key: str, wait: bool = False) -> bool:
        """Let go of a hall. One that is being made at this moment can't be stopped: False, and it stays until the next time."""
        m = self.maker
        if not wait and m.has(key) and not m.ready(key) and not m.cancel(key):
            return False
        made = m.drop(key)
        if made is not None:
            made.release()
        self._sent.discard(key)
        return True

    def place(self, key: str) -> Place:
        return self.maker.get(key)

    def air(self, key: str) -> tuple:
        """(the light in a hall, what its window looks out on)."""
        if key not in self._air:
            self._air[key] = art3d.environment(self.ctx, key), vista3d.Vista(self.ctx, key)
        return self._air[key]

    # ------------------------------------------------------------------ to the graphics card, a little at a time
    def get_ready(self, key: str, seconds: float) -> bool:
        """True once everything in this hall is on the graphics card; until then, send about ``seconds``' worth of it."""
        if key in self._sent:
            return True
        if not self.maker.ready(key):
            return False
        threaded = self.maker.threaded
        end = time.perf_counter() + seconds if threaded else math.inf              # (all at once for tests and screenshots, which go by frames)
        for piece in [*self.place(key).kept, *self.bits.kept]:
            while not piece.uploaded:
                if threaded and hasattr(piece, "upload_part"):
                    piece.upload_part()
                else:
                    piece.upload()
                if time.perf_counter() > end:
                    return False
        self.air(key)
        self._sent.add(key)
        return True

    def get_air(self, keys) -> bool:
        """The light and the outlook of every hall a run goes through can't be cut into slices: one a frame, before it begins."""
        for key in keys:
            if key not in self._air:
                self.air(key)
                return False
        return True

    def release(self) -> None:
        for key in self.halls:                       # (what is still waiting its turn is never made)
            self.maker.cancel(key)
        for key in self.halls:
            self._give_up(key, wait=True)
        for thing in (self.maker, self.r, self.bits, self.change, *(t for pair in self._air.values() for t in pair)):
            thing.release()


# ---------------------------------------------------------------------------- what is seen between the rules' own places
class Hand:
    """The piece in hand, as it is seen: on its way between the places that the rules know."""

    def __init__(self):
        self.piece = None
        self.col = self.row = 0.0                    # where its box begins, in cells
        self.turn = 0.0                              # degrees that it still has to go, against the clock
        self.push = 0.0                              # cells that a wall has pushed it to the side as it turned
        self.age = 0.0                               # seconds since it came
        self._row = 0

    def turned(self, way: int, dx: int, dy: int) -> None:
        """It was turned (1: clockwise), and a wall or the floor pushed it by so many cells."""
        self.turn += 90.0 * way
        self.push -= dx

    def refused(self, way: int) -> None:
        """It should have turned, and there is no room."""
        self.turn += SHUDDER * way

    def step(self, g, dt: float, calm: bool = False) -> bool:
        """On by ``dt`` seconds, after the rules. True when there is a new piece."""
        p = g.piece
        new = p is not self.piece and p is not None
        if p is None:
            self.piece = None
            return False
        if new:
            self.piece, self.turn, self.push, self.age, self.row, self._row = p, 0.0, 0.0, 0.0, float(p.y), p.y
        self.age += dt
        if calm:
            self.turn = self.push = 0.0
        self.turn *= math.exp(-TURN * dt)
        self.push *= math.exp(-FOLLOW * dt)
        self.col = p.x + g.px_off / C + self.push
        lies = g._grounded()
        goal = p.y + (0.0 if lies else min(1.0, g.fall_acc / g.fall_time()))
        if goal >= self.row or lies or p.y < self._row:                    # (it never climbs back only because it falls more slowly now)
            self.row += (goal - self.row) * (1.0 - math.exp(-FOLLOW * dt))
        self.row = max(self.row, goal - 1.0)
        self._row = p.y
        return new

    def cells(self) -> tuple:
        """([(x, y, z) of every stone], how all of them are turned about the piece's middle or None)."""
        p = self.piece
        shape = L.ROTATIONS[p.kind][p.rot]
        above = L.HIDDEN - (self.row + min(cy for _, cy in shape))          # how many rows of it are still over the window
        z = IN_HAND + (ABOVE - IN_HAND) * ease(above)
        at = [(*art3d.at_cell(self.col + cx, self.row + cy), z) for cx, cy in shape]
        if abs(self.turn) < 0.5:
            return at, None
        half = L.BOX[p.kind] / 2 - 0.5
        x, y = art3d.at_cell(self.col + half, self.row + (0.5 if p.kind == "O" else half))
        return at, (m3.translate(x, y, 0) @ m3.rotate_z(math.radians(self.turn)) @ m3.translate(-x, -y, 0)).astype(np.float32)


class Sight:
    """What the picture knows beside the rules."""

    def __init__(self, amount: float = 1.0, seed: int = 4):
        self.hand = Hand()
        self.fx = Effects(seed, amount)
        self.life = Life(amount=amount)
        self.queue = 0.0                             # how far the next pieces still have to move up (1-0)
        self.dip, self._fast = 0.0, 0.0              # how far a blow has pushed the hall down behind the window, and how fast it moves
        self.dark = 0.0                              # how full the window is (0-1): the lamps know it
        self._fell = 1.0
        self._gone: list = []
        self.leaving = False                         # the light and the blow that have just come are another hour's: this hall isn't to have any of it

    def event(self, kind: str, **kw) -> None:
        fx, life = self.fx, self.life
        if kind == "turn":
            self.hand.turned(kw["way"], kw["dx"], kw["dy"])
        elif kind == "stuck":
            self.hand.refused(kw["way"])
        elif kind == "drop":
            fx.drop(kw["stone"], kw["cells"], kw["rows"])
            fx.strike(kw["stone"], kw["cells"], kw["rows"])
            self.blow(0.25 + min(1.0, kw["rows"] / 16.0))
        elif kind == "twist":
            fx.twist(kw["cells"])
        elif kind == "clear":
            n = len(kw["rows"])
            self._gone = list(kw["rows"])
            fx.burst(kw["rows"])
            fx.pulse = max(fx.pulse, (0.10, 0.20, 0.45, 1.0)[n - 1])
            if n > 2:
                life.shine((0.6, 1.0)[n - 3])
                self.blow(0.8 * (n - 2))
        elif kind in ("start", "level"):
            fx.run(1.0)
        elif kind == "empty":
            fx.run(1.0)
            fx.pulse = 1.0
            life.shine(1.0)
        elif kind == "won":
            fx.run(1.0)
            fx.rise(1.6)
            fx.pulse = 1.6
            life.shine(1.0)
        elif kind == "dead":
            self.blow(2.0)
        elif kind == "heard":
            life.heard(kw["what"], kw["pan"])
        elif kind == "next":
            self.queue = 1.0

    def blow(self, power: float) -> None:
        """Something heavy has hit the window."""
        self._fast -= KICK * power
        self.life.shake(power)

    def step(self, g, dt: float, calm: bool = False, hall: str | None = None) -> None:
        self.hand.step(g, dt, calm)
        self.queue = 0.0 if calm else max(0.0, self.queue - dt / 0.16)
        fx = self.fx
        fx.update(dt, g.combo if g.started and not g.over else -1)
        if hall is not None:
            self.life.enter(hall)
        self.life.update(dt, calm)
        if self._fell < 1.0 <= g.row_anim and self._gone and any(g.row_shift):
            fx.settle(self._gone)                    # what was left has come down
            self.blow(0.3 * len(self._gone))
            self._gone = []
        self._fell = g.row_anim
        self.dark += (g.danger() - self.dark) * min(1.0, dt * 1.6)
        n = max(1, math.ceil(dt * 480))              # (a stiff spring: in small steps, so that it is as hard at any frame rate)
        for _ in range(n):
            self._fast += (-620.0 * self.dip - 26.0 * self._fast) * dt / n
            self.dip += self._fast * dt / n
        if calm:
            fx.still()
            self.dip = self._fast = 0.0

    @property
    def pulse(self) -> float:
        """How much more light there is in the hall just now, because a lot of it came through the window."""
        return 0.0 if self.leaving else self.fx.pulse

    @property
    def power(self) -> float:
        """How bright the hall's lamps are, against what they usually are."""
        return (1.0 - DIM * ease(self.dark)) * (1.0 + 0.45 * self.pulse)


# ---------------------------------------------------------------------------- the picture
def burning(g) -> tuple:
    """(how bright a full row is just now, how much of its stones is left), both 0-1."""
    k = min(1.0, g.clear_t / CLEAR_TIME)
    return math.sin(k * math.pi) ** 0.6, 1.0 - ease((k - 0.45) / 0.55)


def gone_out(g) -> int:
    """How many rows are dark, from below, when a run is over because the window is full."""
    return int(g.dead_t / ROW_OUT) if g.state == "dead" else 0


def waiting(g, queue: float = 0.0) -> list:
    """The piece that is held and the next five: (kind, x, y, size, can it be used). ``queue``: how far they still have to move up."""
    out = []
    if g.hold_kind:
        out.append((g.hold_kind, -art3d.LANCET, WAITING[0], HELD_SIZE * (1 + 0.25 * g.hold_pop), g.can_hold))
    k = ease(queue)
    for i, kind in enumerate(g.bag.peek(5)):
        size, y = HELD_SIZE if i == 0 else NEXT_SIZE, WAITING[i]
        if k > 0.0:
            y += k * (WAITING[i + 1] - y if i < 4 else -0.35)
            size += k * ((NEXT_SIZE if i < 4 else NEXT_SIZE * 0.4) - size)
        out.append((kind, art3d.LANCET, y, size, True))
    return out


def gold_to_lead(gold, k: float) -> tuple:
    """A setting's metal: gold in hand (0), lead once it lies (1)."""
    k = ease(k)
    return (*(a + (b - a) * k for a, b in zip(gold[:3], stones3d.LEAD[:3], strict=True)), 1.0)


def compose(r, place: Place, air: tuple, bits: Bits, g, sight: Sight, cam, aspect: float, clock: float) -> None:
    """One moment of a game, as the renderer is to draw it."""
    env, outside = air
    hall, stones, look = place.hall, place.stones, place.hall.look
    left = max(0.0, g.time_left / ULTRA_TIME) if g.ultra else 1.0
    outside.time, outside.share = clock + 3.0, 1.0 - left
    dark = L.ROWS - gone_out(g)                                                 # from this row on, stones are out
    full, rest = burning(g) if g.state == "clear" else (0.0, 1.0)
    burns = set(g.clear_rows) if g.state == "clear" else set()
    fresh = {(c, y): age for c, y, age in g.lock_flash}
    fall = 0.0 if g.row_anim >= 1.0 else 1.0 - g.row_anim * g.row_anim
    fx, life = sight.fx, sight.life
    waves = bool(fx.waves)
    lying, setting, hot, out, shown = {}, {}, {}, {}, {}
    for y in range(L.HIDDEN, L.ROWS):
        for c, v in enumerate(g.grid[y]):
            if not v:
                continue
            kind = L.KINDS[v - 1]
            x, high = art3d.at_cell(c, y - g.row_shift[y] * fall)
            if y >= dark:
                out.setdefault(kind, []).append((x, high, LYING))
                continue
            more, seat = (), (art3d.CELL,)
            if waves:
                tint, sag = fx.lift(c, y)
                high, more = high - sag, (*seat, tint)
            shown[c, y - L.HIDDEN] = kind
            if y in burns:
                hot.setdefault(kind, []).append((x, high, LYING))
            elif (c, y) in fresh:
                setting.setdefault((kind, fresh[c, y]), []).append((x, high, IN_HAND * (1.0 - ease(fresh[c, y] / SET)), *more))
            else:
                lying.setdefault(kind, []).append((x, high, LYING, *more))
    p = g.piece
    if p is not None:
        shown.update({(c, y - L.HIDDEN): p.kind for c, y in p.cells() if y >= L.HIDDEN})
    place.light.show(shown, {y - L.HIDDEN: 3.0 * full for y in burns})

    lamps = hall.lights(aspect, sight.power) + life.lamps()
    if shown:                                        # what the stones throw onto the steps and the floor before them
        c = stones3d.average(list(shown.values()))
        lamps.append(PointLight((0.0, 0.35, 1.7), tuple(255 * float(v) ** (1 / 2.2) for v in c / max(c.max(), 1e-3)), 0.03 * min(len(shown), 90) * look.bright, 5.0, soft=0.8, haze=0.0, seen=True))
    tier = TIERS[len(burns) - 1] if burns else 1.0
    lamps += [fx.lamp(y, full * min(1.0, tier)) for y in sorted(burns)]

    r.reflection_plane = 0.0
    r.dust, r.beams = look.haze, look.beams
    r.begin(cam, env, lights=lamps, time=clock)
    r.backdrop, r.stain = outside, place.light.stain
    tick = 0.0
    if g.ultra and g.started and 0.0 < g.time_left < 10.0:                      # the last seconds: the sand glows with every one of them
        tick = math.exp(-6.0 * (math.ceil(g.time_left) - g.time_left))
    outside.light = 1.0 + 0.35 * sight.pulse
    hall.draw(r, left, life.places(hall.rest), sight.power, tick, 0.012 * life.time % 1.0)
    life.draw(r, bits, sight.power)
    place.glass.draw(r)
    stones.draw(r, lying)
    for (kind, age), at in setting.items():
        stones.draw(r, {kind: at}, gold_to_lead(stones.gold, age / SET))
        if age < SET:                                # its settings close, with a last flash of its light
            stones.draw_ghost(r, kind, [(p[0], p[1], p[2] + 0.012) for p in at], 1.5 * (1.0 - age / SET) ** 2)
    if hot:
        stones.draw_burning(r, hot, 1.1 * full * tier, rest)
    if out:
        stones.draw(r, out, shade=PALE)
    if p is not None and g.state == "play" and sight.hand.piece is p:
        at, turn = sight.hand.cells()
        # the longer it lies, the more its gold goes dull: once it is lead, it can't be moved any more
        metal = gold_to_lead(stones.gold, 0.8 * (g.lock_t / L.lock_delay(g.level)) ** 2 if g._grounded() else 0.0)
        stones.draw(r, {p.kind: at}, metal, turn=turn)
        stones.draw_pins(r, at, metal, turn=turn)
        if g.ghost_y > p.y:
            stones.draw_ghost(r, p.kind, [(*art3d.at_cell(c, y), -0.02) for c, y in p.cells(y=g.ghost_y) if y >= L.HIDDEN])
    for kind, x, y, size, ready in waiting(g, sight.queue):
        shape = L.ROTATIONS[kind][0]
        mx, my = (min(c[i] for c in shape) + max(c[i] for c in shape) for i in (0, 1))
        at = [(x + (cx - mx / 2) * size, y - (cy - my / 2) * size, 0.0, size) for cx, cy in shape]
        metal = stones.gold if ready else stones3d.LEAD
        stones.draw(r, {kind: at}, metal)
        stones.draw_pins(r, [q[:3] for q in at], metal, size)
    for y in burns:
        fx.flare(r, bits, y, full * tier)
    fx.draw(r, bits)


class FallView:
    """Draws one game, from the first piece to the last."""

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("blockfall.kit", lambda _ctx: Kit(host))
        self.r = self.kit.r
        self.ui_size = host.gfx.ui_size
        self.here = self.where()                        # the hall in the picture
        self.route = ("eclipse",) if game.ultra else art3d.HALLS
        self.kit.change.t = None
        self.kit.want(self.here, *self._after())
        self.last, self.dt, self.clock = None, 1 / 60, 0.0
        self.cam = art3d.camera(self.aspect)
        self.sight = Sight(game.app.settings["particles"])
        self.show_hud = True
        self.hud = Hud(self)
        self.loaded = self._ready(0.0)                  # False while the hall is still being built: the game waits

    # ------------------------------------------------------------------ where things are
    @property
    def calm(self) -> bool:
        return self.game.reduced_motion

    @property
    def aspect(self) -> float:
        return self.ui_size[0] / self.ui_size[1]

    @property
    def look(self) -> art3d.Look:
        return art3d.LOOKS[self.here]

    def where(self) -> str:
        """The hall the game is in."""
        return art3d.hall_of(self.game.mode, self.game.lines)

    def _after(self) -> tuple:
        """The hall that comes next, and the one that everything begins with."""
        i = self.route.index(self.here)
        return tuple(k for k in dict.fromkeys((*self.route[i + 1:i + 2], self.route[0])) if k != self.here)

    def screen(self, x: float, y: float) -> tuple:
        """Where in the interface (UI pixels) a point on the window's plane is seen."""
        u, v = art3d.on_screen(self.cam, self.aspect, x, y)
        return u * self.ui_size[0], v * self.ui_size[1]

    def reach(self) -> tuple[float, float]:
        """How wide a column is on the screen, and where the middle of the window is, in UI pixels."""
        x = self.screen(0.0, 0.0)[0]
        return self.screen(art3d.CELL, 0.0)[0] - x, x

    def room(self) -> tuple:
        """What the picture shows of the window's plane: its lower left corner, and how wide and high it is, in metres."""
        x0, y0 = self.screen(0.0, 0.0)
        per = self.screen(1.0, 0.0)[0] - x0
        w, h = self.ui_size
        return -x0 / per, (y0 - h) / per, w / per, h / per

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        self.sight.event(kind, **kw)
        self.hud.event(kind, **kw)

    # ------------------------------------------------------------------ frame
    def _ready(self, seconds: float) -> bool:
        kit = self.kit
        if kit.maker.threaded:                          # (without a thread everything is made when it is needed)
            aired = kit.get_air(self.route)
            return kit.get_ready(self.here, seconds) and aired
        return kit.get_ready(self.here, seconds)

    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last is None else max(0.0, min(0.1, g.time - self.last))
        self.last, self.dt = g.time, dt
        if not self.loaded:
            self.loaded = self._ready(0.012)
            if not self.loaded:
                self.cam = art3d.camera(self.aspect)
                self.hud.loading(gfx, dt)
                return
        self.clock += 0.0 if self.calm else dt
        self.sight.step(g, dt, self.calm, self.here)
        self.sight.leaving = self.where() != self.here  # (what is on the screen now is what the next hour runs over)
        self.kit.change.step(dt)
        self.cam = art3d.camera(self.aspect, self.sway())
        self.shoot(gfx)
        self.travel(gfx)
        if self.show_hud:
            self.hud.draw(gfx, dt)

    def release(self) -> None:
        """The game is over and gone (the halls stay for the next one)."""
        self.sight.fx.clear()
        self.kit.change.t = None

    def sway(self) -> tuple:
        """The camera is never quite still. The window is, whatever the camera does."""
        if self.calm:
            return 0.0, 0.0
        t, (sx, sy) = self.clock, self.game.shake.offset
        return 0.10 * math.sin(t * 0.21) + sx * 0.012, 0.04 * math.sin(t * 0.17) + sy * 0.012 + (0.0 if self.sight.leaving else self.sight.dip)

    def travel(self, gfx) -> None:
        """Into the next hall, in the frame after the one that is on the screen now; and the hall after that, made in good time."""
        kit, key = self.kit, self.where()
        if key != self.here:
            kit.want(key, self.route[0])
            if kit.get_ready(key, 0.006):
                rows = self.game.clear_rows or [L.ROWS - 1]
                kit.change.begin(gfx.screen, gfx.size, art3d.at_cell(0, sum(rows) / len(rows))[1])
                self.here = key
                self.sight.fx.clear() if self.calm else None
                kit.want(key, *self._after())
                self.hud.event("hall")
        elif kit.maker.threaded and not kit.change.on:
            for after in self._after():
                if not kit.get_ready(after, 0.002):
                    break

    def shoot(self, gfx) -> None:
        kit, g, r = self.kit, self.game, self.r
        frame = gfx.frame(4)
        frame.post = {**DEFAULT_POST, **art3d.POST, **self.look.post}              # the frame is everybody's: start from its own look
        compose(r, kit.place(self.here), kit.air(self.here), kit.bits, g, self.sight, self.cam, self.aspect, self.clock)
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)
        if kit.change.on:
            kit.change.draw(gfx.screen, gfx.size, self.room(), [c * 0.55 for c in art3d.lin(self.look.sun[1])], self.calm)

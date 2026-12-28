"""Ember Depths drawn by the engine: the floor you are on, whoever is there with you, and the one lantern that shows it.

The view only reads the game's state; the rules stay in ``world.py``, ``dungeon.py`` and ``data.py`` and are the same in both
windows. Moments it should react to (a blow, a spell, the stairs) arrive through ``event``. ``tile`` is the way back from the
pointer to the game: the tile it lies on.

Nothing is drawn that the run does not know of. A floor shows what has been explored (``halls3d``), the light ends where the
rules say it does, and somebody who has gone out of it is not drawn where they went. Whom you only feel, by a potion of
Clarity, is an outline of light in the dark and never looks like someone you see.

Nothing big is made while you play. ``Kit`` belongs to the window. A background thread builds the next floor while you are on
this one; should you be faster than that, the stairs stay dark until it is done, and the game waits.
"""

from __future__ import annotations

import math
import time

import numpy as np

from ...core.tween import damp
from ...engine import math3d as m3
from ...engine import mesh
from ...engine.ahead import Ahead
from ...engine.frame import DEFAULT_POST, Frame
from ...engine.material import Material
from ...engine.renderer3d import Camera, PointLight, Renderer3D
from . import art3d, cast3d, data, dungeon, halls3d, props3d
from .beats import BLOW
from .effects3d import GLASS, STEEL, Bits, Effects, shot, swoosh
from .hud3d import Hud, ease
from .life3d import Beasts, Life
from .motion3d import Eye, Give, Lantern
from .stone3d import TILE
from .world import World

SWING = 16.0                    # how quickly somebody turns round
OPEN = 0.8                      # seconds the lantern takes to light a floor you have just come to
FADE = 0.42                     # and the old one to go
FALL = 0.9                      # and you to fall
PIXELS = 40.0                   # of the classic window's shake in a tile
REMEMBERED = 0.22               # how bright a thing is that you have seen, and do not see now
PICTURE = 192                   # pixels of a thing's picture in the pack
TALL = {"boss1": 2.3, "boss2": 2.1, "brute": 1.7, "summoner": 1.85, "caster": 1.75, "wraith": 1.75}      # where a sign over somebody goes: metres
WINDS = ("brute", "boss1", "boss2")
STANDS = {"boss1": 0.3, "boss2": 0.2, "brute": 0.5, "wraith": 0.6, "scuttler": 1.3, "imp": 1.4}      # how far a blow drives somebody, of what is usual
CALLS = {"summoner": "imp", "boss1": "grunt", "boss2": "wraith"}        # and whom they call
LANDS = 0.055                   # seconds until the foot is down that you have set out with


def things() -> list:
    """Everything that may lie about: (kind, details, what a potion looks like)."""
    out = [("chest", {}, None), ("gold", {}, None), ("oil", {}, None)]
    out += [("potion", {}, (0, shape)) for shape in data.SHAPES] + [("scroll", {"id": s}, None) for s in data.SCROLLS]
    return out + [(k, {"tier": t}, None) for k in ("weapon", "armour") for t in range(len(data.WEAPONS))]


class Kit:
    """What every run shares for as long as the window is open, made ahead of time."""

    def __init__(self, host):
        self.ctx = ctx = host.ctx
        self.ahead = Ahead(threaded=not host.headless)
        self.stones = halls3d.Kit(ctx)
        self.cast = cast3d.Cast(self.stones)
        self.r = r = Renderer3D(ctx, (1280, 720), shadow_size=16, cascades=0)
        r.lamp_shadow_size = 1024
        r.ssao_radius, r.ssao_strength = 0.5, 1.25
        self.env = art3d.dark(ctx)
        self.sight = halls3d.Sight(ctx)
        self.bits = Bits(ctx)
        self.beasts = Beasts(ctx)
        edge = mesh.merge([mesh.box(TILE * 0.94, 0.02, 0.045).transformed(m3.rotate_y(k * math.pi / 2) @ m3.translate(0, 0, TILE * 0.45)) for k in range(4)])
        self.mark, self.pane = mesh.Mesh(ctx, edge), mesh.Mesh(ctx, mesh.box(TILE * 0.88, 0.012, TILE * 0.88))
        self.glow = Material("mark", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), alpha_mode="add", casts_shadow=False)
        self.plan = ctx.texture((dungeon.W, dungeon.H), 4)                  # the map, a dot to a tile
        self.plan.filter = (ctx.NEAREST, ctx.NEAREST)
        self.plans = ctx.texture((dungeon.W * 5, dungeon.H * 2), 4)         # and those of all ten floors, for when a run is over
        self.plans.filter = (ctx.LINEAR, ctx.LINEAR)
        self._small = (Renderer3D(ctx, (PICTURE, PICTURE), shadow_size=16, cascades=0, ssao=False), Frame(ctx, (PICTURE, PICTURE)))       # for pictures of things
        self._pictures: dict = {}
        self._sent: set = set()                                             # what is on the GPU to the last piece
        self._old: list = []                                                # floors nobody needs any more
        self.ahead.ask("cast", self._make_cast)

    # ------------------------------------------------------------------ things, by name
    def _make_cast(self) -> list:
        """Everybody, and everything that can be found. Returns the meshes and surfaces to send."""
        made = [d for kind in cast3d.KINDS for d in self.cast[kind].pieces]
        skins = {s: None for kind in cast3d.KINDS for s, *_rest in self.cast[kind].pose(0.0)}
        for k, d, look in things():
            name, make, _tints = props3d.loot(k, d, look)
            for surface, part in self.stones.thing(name, make):
                made.append(part)
                skins[surface] = None
        made += [self.stones.piece("shaft"), *self.beasts.pieces]
        return made + [t for s in (*skins, "felt", "beam") for t in _pictures_of(self.stones.surface(s))]

    def _maker(self, seed: int, depth: int):
        def make():
            w = World.peek(seed, depth)
            return halls3d.Halls(self.stones, w.floor, art3d.realm_for(depth), w.items)
        return make

    def ask(self, seed: int, depth: int, first: bool = False) -> None:
        """This floor will be needed soon."""
        self._old = [k for k in self._old if k != (seed, depth)]
        self._clear()
        if 1 <= depth <= data.MAX_DEPTH:
            self.ahead.ask((seed, depth), self._maker(seed, depth), first)

    def floor(self, seed: int, depth: int, seconds: float) -> halls3d.Halls | None:
        """A floor, if it is built and all that it is made of is on the GPU; None as long as it isn't. Sends about ``seconds``'
        worth of it on its way."""
        key = (seed, depth)
        self.ask(seed, depth, first=True)
        if not (self.ahead.ready("cast") and self.ahead.ready(key)):
            return None
        halls = self.ahead.get(key, self._maker(seed, depth))
        return halls if self._send("cast", lambda: self.ahead.get("cast", self._make_cast), seconds) and self._send(key, lambda: _made_of(halls), seconds) else None

    def go_on(self, seed: int, depth: int) -> None:
        """While you play: send the floor below, once it is built."""
        if self.ahead.threaded and depth < data.MAX_DEPTH and (seed, depth + 1) not in self._sent and self.ahead.ready((seed, depth + 1)):
            self.floor(seed, depth + 1, 0.0015)

    def _send(self, key, things, seconds: float) -> bool:
        if key in self._sent:
            return True
        end = time.perf_counter() + seconds if self.ahead.threaded else math.inf        # (all at once for tests and screenshots, which go by frames)
        for thing in things():
            if not thing.uploaded:
                thing.upload()
                if time.perf_counter() > end:
                    return False
        self._sent.add(key)
        return True

    def forget(self, seed: int) -> None:
        """A run is over: its floors will not be needed again (what they are made of stays)."""
        for depth in range(1, data.MAX_DEPTH + 1):
            self._sent.discard((seed, depth))
            if not self.ahead.cancel((seed, depth)):
                self._old.append((seed, depth))
        self._clear()

    def _clear(self) -> None:
        """Let go of old floors. One that is being built just now has to wait for that."""
        for key in [k for k in self._old if self.ahead.ready(k)]:
            self.ahead.drop(key)
        self._old = [k for k in self._old if self.ahead.has(k)]

    # ------------------------------------------------------------------ pictures for the pack
    def picture(self, it: dict, look, may_make: bool = True):
        """A small picture of a thing, taken of the thing itself the first time it is asked for (None if it may not be just now)."""
        name, make, tints = props3d.loot(it["k"], it, look)
        key = (name, tuple(sorted(tints.items())))
        if key not in self._pictures:
            if not may_make:
                return None
            self._pictures[key] = self._take([(s, p, m3.identity(), tints.get(s)) for s, p in self.stones.thing(name, make)])
        return self._pictures[key]

    def portrait(self, kind: str, may_make: bool = True):
        """And one of somebody, turned a little to one side ("player" is you)."""
        if kind not in self._pictures:
            if not may_make:
                return None
            someone = self.cast[kind]
            pose = {"sleep": 0.0, "wind": 0.35} if kind == "mimic" else {"sleep": 0.0}
            self._pictures[kind] = self._take([(s, p, m3.rotate_y(0.45) @ own, tint) for s, p, own, tint in someone.pose(0.4, **pose)], close=True)
        return self._pictures[kind]

    def _take(self, parts, close: bool = False):
        """``parts``: (surface, mesh, where it goes, tint). ``close``: with no room left round them."""
        ctx, size = self.ctx, (PICTURE, PICTURE)
        r, frame = self._small
        ends = np.array([[(m @ np.array([p.bounds[i][0], p.bounds[j][1], p.bounds[k][2], 1.0]))[:3] for i in (0, 1) for j in (0, 1) for k in (0, 1)] for _s, p, m, _tint in parts]).reshape(-1, 3)
        lo, hi = ends.min(axis=0), ends.max(axis=0)
        mid, far = (lo + hi) / 2, float(np.linalg.norm((hi - lo) * (1, 0.9, 1))) / 2
        cam = Camera(position=(mid[0], mid[1] + far * 3.6, mid[2] + far * 4.6), target=tuple(mid), fov=21.0, near=0.05, far=50.0)
        self.env.intensity = 0.8                                            # (every frame sets it to what its realm wants)
        frame.post = {**DEFAULT_POST, **art3d.POST, "vignette": 0.0, "bloom": 0.0, "exposure": 1.5}
        r.begin(cam, self.env, lights=[PointLight((mid[0] - 1.2, mid[1] + 2.4, mid[2] + 1.6), art3d.FLAME, 60.0, 20.0, soft=1.0, haze=0.0)])
        for s, p, m, tint in parts:
            r.draw(p, self.stones.surface(s), m, tint=tint or (1, 1, 1, 1))
        texture = ctx.texture(size, 4)
        texture.filter = (ctx.LINEAR, ctx.LINEAR)
        target = ctx.framebuffer([texture])
        frame.begin()
        r.render(frame)
        frame.end(target)
        img = np.frombuffer(target.read(components=4), np.uint8).reshape(*size, 4)[::-1].copy()          # (from the top down, like any other picture)
        img[..., 3] = np.clip(img[..., :3].max(axis=2).astype(np.int32) * 12 - 30, 0, 255)          # what is black is not there
        target.release()
        if close:                                                           # cut out the square they are in
            rows, cols = np.nonzero(img[..., 3].max(axis=1) > 40)[0], np.nonzero(img[..., 3].max(axis=0) > 40)[0]
            if len(rows) and len(cols):
                n = min(PICTURE, max(int(rows[-1] - rows[0]), int(cols[-1] - cols[0])) + 7)
                top, left = (int(np.clip((e[0] + e[-1] + 1 - n) // 2, 0, PICTURE - n)) for e in (rows, cols))
                texture.release()
                img = np.ascontiguousarray(img[top:top + n, left:left + n])
                texture = ctx.texture((n, n), 4)
                texture.filter = (ctx.LINEAR, ctx.LINEAR)
        texture.write(img.tobytes())
        return texture

    def release(self) -> None:
        self.ahead.release()
        for thing in (*self._pictures.values(), *self._small, self.plan, self.plans, self.mark, self.pane, self.bits, self.beasts, self.sight, self.env, self.r, self.cast, self.stones):
            thing.release()


def _pictures_of(surface: Material) -> list:
    """The pictures a surface wears that may still have to be sent."""
    return [t for t in (surface.base_color_tex, surface.normal_tex, surface.metal_rough_tex, surface.emissive_tex) if hasattr(t, "uploaded")]


def _made_of(halls) -> list:
    """The meshes and pictures of a floor."""
    out = {id(t): t for part, mat, *_rest in halls.batches for t in (part, *_pictures_of(mat))}
    out |= {id(part): part for part, *_rest in halls.stops}
    return list(out.values())


class Shown:
    """How somebody is shown, which follows what the rules say about them."""

    __slots__ = ("yaw", "there", "felt", "x", "y", "up", "give")

    def __init__(self, yaw: float, x: float, y: float, up: float):
        self.yaw, self.x, self.y, self.up = yaw, x, y, up
        self.give = Give()                              # how they are knocked about
        self.there = self.felt = 0.0                    # how much of them is to be seen, and how much only felt


class DepthsView:
    """Draws one run, from the first floor to the way out."""

    def __init__(self, host, game):
        self.game, self.host = game, host
        self.kit = host.shared("depths.kit", lambda _ctx: Kit(host))
        self.r = self.kit.r
        self.ui_size = host.gfx.ui_size
        self.fx = Effects(37, game.app.settings["particles"])
        self.seed = game.w.seed
        self.depth = 0                                  # the floor in the picture: none yet
        self.halls: halls3d.Halls | None = None
        self.last, self.dt, self.clock = None, 1 / 60, 0.0
        self.folk: dict[int, Shown] = {}
        self.stood = (game.w.px, game.w.py)
        self.facing = self.want = 0.5
        self.at = [game.prx, game.pry]                  # where the camera looks
        self.wide = art3d.width(game.rad_show)
        self.open = 0.0                                 # how far the lantern has come on since you got here
        self.end = 0.0                                  # seconds since the run was over
        self.flame = art3d.at(game.w.px, game.w.py, art3d.HEIGHT)          # where the lantern's flame is, in metres
        self.tails: list = []                           # what the shots on their way look like, and a blade's
        self.lamp, self.give, self.eye = Lantern(), Give(), Eye()
        self.striking = False                           # whether you strike at somebody, and have not just walked into a wall
        self.pace = np.zeros(2)                         # how fast you go, in tiles a second
        self.been = (game.prx, game.pry)
        self.life = Life(41, game.app.settings["particles"])
        self.hud = Hud(self, host)
        self.show_hud = True
        self.kit.ask(self.seed, 1, first=True)
        self.arrive(0.0)

    # ------------------------------------------------------------------ what the game asks
    @property
    def calm(self) -> bool:
        return self.game.reduced_motion

    @property
    def aspect(self) -> float:
        return self.ui_size[0] / self.ui_size[1]

    @property
    def loaded(self) -> bool:
        """False while the floor you are on is still being made: the game waits for it."""
        return self.halls is not None and self.depth == self.game.w.depth

    @property
    def cam(self) -> Camera:
        if self.calm:
            return art3d.camera(*self.at, self.aspect, self.wide)
        (ox, oy), (ex, ey) = self.game.shake.offset, self.eye.off
        return art3d.camera(self.at[0] + ex - ox / PIXELS, self.at[1] + ey - oy / PIXELS, self.aspect, self.wide * self.eye.width(ease(self.open)))

    def tile(self, pos) -> tuple:
        """The tile under a point of the window (UI pixels)."""
        w, h = self.ui_size
        x, y = art3d.aim(self.cam, self.aspect, pos[0] / w, pos[1] / h)
        return round(x), round(y)

    def screen(self, x: float, y: float, up: float = 0.0) -> tuple:
        """And where in the window a place on the floor is seen, ``up`` metres over it."""
        u, v = art3d.on_screen(self.cam, self.aspect, x, y, up)
        return u * self.ui_size[0], v * self.ui_size[1]

    def height(self, m) -> float:
        """How high over the floor a sign for a creature goes."""
        shown = self.folk.get(m.uid)
        return TALL.get(m.kind, 1.35) + (shown.up if shown else 0.0)

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g, fx = self.game, self.fx
        w = g.w
        if kind == "floor":                             # the old one goes as the new one comes: not for the very first
            if self.halls is not None:
                self.host.begin_fade(0.18 if self.calm else FADE)
            fx.clear()
            self.life.clear()
        elif kind == "hit":
            m = kw["at"]
            fx.hit(*m, kw["foe"], kw["how"], math.atan2(m[1] - w.py, m[0] - w.px) if m != (w.px, w.py) else 0.0)
            self._drive(kw["who"], m[0] - w.px, m[1] - w.py, 1.5 if kw["how"] == "crit" else 1.0)
            if kw["how"] != "fire":                     # you feel it in your arm
                self.push(w.px - m[0], w.py - m[1], 1.6)
                self.eye.hit(m[0] - w.px, m[1] - w.py, 4.2 if kw["how"] == "crit" else 1.8)
            if kw["how"] == "crit":
                self.eye.punch.kick(0.8)
        elif kind == "death":
            fx.death(kw["who"])
            if kw["who"].kind.startswith("boss"):
                self.eye.punch.kick(2.2)
        elif kind == "bolt":
            x0, y0, x1, y1, colour = kw["line"]
            fx.light(x0, y0, colour, 26.0, 2.6, 0.16)
            fx.then(kw["life"], lambda: fx.struck(x1, y1, colour))
        elif kind == "step":
            fx.then(LANDS, lambda x=w.px, y=w.py: self.land(x, y))
        elif kind == "bump":
            self.push(*kw["way"], 5.0)
            self.striking = False
            self.lamp.jolt(1.6 * kw["way"][0], 1.6 * kw["way"][1])
        elif kind == "blow":
            who = kw["who"]
            if who == "player":
                self.striking = True
            elif who.kind in WINDS:
                fx.then(BLOW, lambda x=kw["to"][0], y=kw["to"][1]: self.slam(x, y))
        elif kind == "tread":
            m = kw["who"]
            fx.tread(m.x, m.y, self.realm.key)
            self.eye.hit(0.0, 1.0, 1.5 / (1.0 + math.dist((m.x, m.y), (w.px, w.py)) / 4.0))
        elif kind == "charge":
            m = kw["who"]
            fx.trail(m.rx, m.ry, m.x, m.y, 0.05 * max(abs(m.x - m.rx), abs(m.y - m.ry)), self.realm.key)
        elif kind == "teleport":
            fx.blink(*kw["left"])
            fx.blink(w.px, w.py)
            self.at, self.open = [float(w.px), float(w.py)], 0.0
            self.still()
        elif kind == "drink":
            fx.drink(w.px, w.py, data.COLOURS[w.look[kw["potion"]][0]][1])
        elif kind == "drain":
            taker = min((m for m in w.mons if m.alive and m.kind in ("wraith", "boss2") and w.monster_visible(m)), key=lambda m: math.dist((m.x, m.y), (w.px, w.py)), default=None)
            if taker is not None:
                fx.stream(self.flame, art3d.at(taker.x, taker.y, 1.0), art3d.FLAME, 40)
        elif kind == "hurt":
            fx.hurt(w.px, w.py)
            if kw["side"] is not None:                  # it comes from somewhere, and drives you the other way
                dx, dy = w.px - kw["side"][0], w.py - kw["side"][1]
                hard = min(1.6, 0.6 + 0.08 * kw["amount"])
                self.push(dx, dy, 4.5 * hard)
                self.eye.hit(dx, dy, 4.0 * hard)
                far = math.hypot(dx, dy) or 1.0
                self.lamp.jolt(-2.4 * hard * dx / far, -2.4 * hard * dy / far)
            self.give.press(1.6)
        elif kind in ("heal", "dark", "sicken"):
            getattr(fx, kind)(w.px, w.py)
        elif kind in ("explode", "open", "reveal", "summon", "mapped", "fire"):
            getattr(fx, kind)(*kw["at"])
            if kind in ("explode", "fire"):             # whoever stands near is thrown from it
                x, y = kw["at"]
                for m in w.mons:
                    if m.alive and 0 < math.dist((m.x, m.y), (x, y)) < 3.0:
                        self._drive(m, m.x - x, m.y - y, 1.3)
                self.eye.punch.kick(-1.3)
        elif kind == "pickup":
            fx.pickup(*kw["at"], kw["what"])
        self.hud.event(kind, **kw)

    def push(self, dx: float, dy: float, k: float) -> None:
        """You are moved a little that way, and are back at once."""
        self.give.push(dx, dy, k)

    def _drive(self, m, dx: float, dy: float, k: float) -> None:
        """And so is somebody else, who also goes down a bit under it."""
        s = self.folk.get(m.uid)
        if s is not None:
            k *= STANDS.get(m.kind, 1.0)
            s.give.push(dx, dy, 7.0 * k)
            s.give.press(2.6 * k)

    def land(self, x: int, y: int) -> None:
        """Your foot comes down on a tile."""
        w = self.game.w
        if (w.px, w.py) == (x, y) and w.alive:
            self.fx.step(x, y, self.realm.key)
            self.give.press(0.9 + 0.2 * (w.armour["tier"] >= 4))

    def slam(self, x: int, y: int) -> None:
        self.fx.slam(x, y, self.realm.key)
        self.eye.hit(0.0, 1.0, 3.4)

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last is None else max(0.0, min(0.1, g.time - self.last))
        self.last, self.dt = g.time, dt
        if not self.loaded:
            self.arrive(0.012)
            if not self.loaded:
                self.hud.loading(gfx, dt)
                return
        self.follow(dt)
        self.shoot(gfx)
        if self.show_hud:
            self.hud.draw(gfx, dt)
        self.kit.go_on(self.seed, self.depth)

    def release(self) -> None:
        """The run is over and gone (what floors are made of stays for the next one)."""
        self.fx.clear()
        self.kit.forget(self.seed)

    def arrive(self, seconds: float) -> None:
        """Take the floor the game is on, if it is ready: at first you see nothing, then the lantern lights it."""
        g, w = self.game, self.game.w
        halls = self.kit.floor(self.seed, w.depth, seconds)
        if halls is None:
            return
        self.halls, self.depth = halls, w.depth
        self.realm = halls.realm
        self.folk, self.stood, self.open = {}, (w.px, w.py), 0.0
        self.at, self.wide = [float(w.px), float(w.py)], art3d.width(g.rad_show)
        self.want = self.facing = self._inward()
        self.still()
        self.halls.follow(w.explored)
        self.kit.sight.forget()
        self.kit.ask(self.seed, w.depth + 1)

    def still(self) -> None:
        """Nothing swings, and nobody has been pushed."""
        self.lamp.still()
        self.give.still()
        self.eye.still()
        self.pace[:] = 0.0
        self.been = (self.game.prx, self.game.pry)

    def _inward(self) -> float:
        """The way you look when you have just arrived: into the room, a little towards you."""
        w = self.game.w
        ways = [(sum(w.floor.walkable(w.px + dx * k, w.py + dy * k) for k in range(1, 5)) + 0.5 * (dy > 0), dx, dy) for dx, dy in ((0, 1), (1, 0), (-1, 0), (0, -1))]
        _n, dx, dy = max(ways)
        return math.atan2(dx, dy)

    # ------------------------------------------------------------------ keeping up with the game
    def follow(self, dt: float) -> None:
        g, w = self.game, self.game.w
        self.clock += dt
        self.fx.update(dt)
        self.open = min(1.0, self.open + dt / OPEN)
        if (not w.alive and g.health() <= 0) or w.won:  # (the blow that does it has to land first)
            self.end += dt
        # you turn to where you go or strike
        bx, by, bt = g.pbump
        step = (w.px - self.stood[0], w.py - self.stood[1])
        if step != (0, 0) and max(map(abs, step)) <= 1:
            self.want = math.atan2(*step)
        elif bt > 0.1 and (bx or by):
            self.want = math.atan2(bx, by)
        self.stood = (w.px, w.py)
        self.facing = _turn(self.facing, self.want, 1 - math.exp(-SWING * dt))
        for k, to in enumerate((g.prx, g.pry)):
            self.at[k] = damp(self.at[k], to, 8.0, dt)
        self.wide = damp(self.wide, art3d.width(g.rad_show), 3.0, dt)
        for m in (*w.mons, *g.doomed):
            if m.alive or m.uid in self.folk:
                self._meet(m, dt)
        self.move(dt)
        self.halls.follow(w.explored, dt)
        self.kit.sight.follow(w, self.reach(), dt)

    def move(self, dt: float) -> None:
        """What only has to do with weight (``motion3d``), and whoever comes by (``life3d``). With reduced motion: neither."""
        g, w = self.game, self.game.w
        if self.calm:
            self.still()
            for s in self.folk.values():
                s.give.still()
            self.life.clear()
            return
        if dt > 0.0:
            went = ((g.prx - self.been[0]) / dt, (g.pry - self.been[1]) / dt)
            self.been = (g.prx, g.pry)
            if max(map(abs, went)) < 60.0:
                self.pace += (np.array(went) - self.pace) * (1.0 - math.exp(-6.0 * dt))
        boss = next((m for m in w.mons if m.alive and m.awake and m.kind.startswith("boss") and (m.x, m.y) in w.visible), None) if w.alive else None
        self.eye.update(dt, self.pace, None if boss is None else (boss.rx - g.prx, boss.ry - g.pry), g.input.last_device in ("mouse", "touch"))
        self.give.update(dt)
        for s in self.folk.values():
            s.give.update(dt)
        if self.lamp.creak and w.alive:
            g.hear("ed_creak", 0.25 + 0.35 * self.lamp.creak, 0.92 + 0.12 * self.lamp.creak)
        if g.over:
            return
        for who, spot, noise in self.life.update(dt, self.realm.key, w, self.flame, min(1.0, float(np.hypot(*self.pace)) / 6.0)):
            if who in ("drop", "grit", "sparks", "flare"):
                getattr(self.fx, who)(*spot)
            if noise:
                g.hear(noise, {"ed_drip": 0.3, "ed_wings": 0.5}.get(noise, 0.6), float(self.life.rng.uniform(0.94, 1.06)), at=spot, cooldown=0.1)

    def reach(self) -> float:
        """How many tiles the lantern lights just now."""
        g, k = self.game, ease(self.open)
        far = 1.0 + (g.rad_show - 1.0) * k
        return far if g.w.alive else max(1.0, far * (1.0 - 0.65 * ease(self.end / 1.4)))

    def _meet(self, m, dt: float) -> None:
        """Whom you see comes out of the dark and goes back into it; nobody is followed there."""
        w = self.game.w
        if m.disguised:                                                     # a chest you have seen stays there, and so must this
            lit = bool(w.explored[m.y * dungeon.W + m.x])
        else:
            lit = (m.x, m.y) in w.visible and w.monster_visible(m)
        s = self.folk.get(m.uid)
        if s is None:
            s = self.folk[m.uid] = Shown(self._way(m), m.rx, m.ry, self._lift(m))
        felt = not lit and m.alive and w.monster_visible(m)
        s.there = min(1.0, s.there + dt * 7) if lit else max(0.0, s.there - dt * 7)
        s.felt = min(1.0, s.felt + dt * 4) if felt else max(0.0, s.felt - dt * 6)
        if lit or felt:
            s.x, s.y = m.rx, m.ry
            if m.alive:
                s.yaw = _turn(s.yaw, self._way(m), 1 - math.exp(-SWING * dt))
            s.up = damp(s.up, self._lift(m), 9.0, dt)

    def _way(self, m) -> float:
        """Where somebody looks: where they are going, or at you once they know of you."""
        w = self.game.w
        if m.disguised:
            return 0.0
        if m.kind == "boss1" and m.wind:
            return math.atan2(*m.wdir)
        dx, dy = m.x - m.rx, m.y - m.ry
        if max(abs(dx), abs(dy)) > 0.15:
            return math.atan2(dx, dy)
        return math.atan2(w.px - m.x, w.py - m.y) if m.awake else (m.uid * 2.4) % 1.6 - 0.8

    def _lift(self, m) -> float:
        """A Pale Wraith goes through walls, and comes out at the top of them down to its waist."""
        return max(0.0, self.halls.top(m.x, m.y) - 0.45) if self.halls is not None and m.kind == "wraith" else 0.0

    # ------------------------------------------------------------------ the picture
    def shoot(self, gfx) -> None:
        g, w, r, kit, t = self.game, self.game.w, self.r, self.kit, self.clock
        frame = gfx.frame(4)
        frame.post = {**DEFAULT_POST}                                       # the frame is everybody's: start from its own look
        for it in (*w.inv, w.weapon, w.armour):                                                    # a thing new in the pack has its picture taken: one in a frame
            look = w.look.get(it.get("id"))
            if kit.picture(it, look, may_make=False) is None:
                kit.picture(it, look)
                break
        else:                                                               # and so has whoever is about on this floor, or may be called to it
            who = {m.kind for m in w.mons} | (set(w.kills_by) | {k for k in data.MONSTERS if data.some(k) in w.hurt_by} | {"bloat"} if g.over else set())
            new = next((k for k in ("player", *sorted(who | {CALLS[k] for k in who if k in CALLS})) if kit.portrait(k, may_make=False) is None), None)
            if new:
                kit.portrait(new)
        cam, sight = self.cam, kit.sight
        sight.glows, self.tails = [], []
        lights = self._people(t)
        lights += self._things(t)
        low = max(0.0, 1.0 - w.oil / 40.0)
        flick = 1.0 if self.calm else 1.0 + (0.03 + 0.09 * low) * math.sin(t * 9) + (0.02 + 0.10 * low) * math.sin(t * 15.7 + 1)
        gone = 1.0 - 0.75 * ease(self.end / 1.4) if not w.alive else 1.0
        lights = art3d.lantern(self.flame, self.reach(), flick * (0.15 + 0.85 * ease(self.open)) * gone) + lights + self.fx.lamps()
        art3d.set_realm(kit.env, r, frame, self.realm)
        if w.won:
            frame.post["exposure"] *= 1.0 + 1.6 * ease(self.end / 1.4)
        sight.paint(self.realm, now=ease(self.open) * gone)
        r.ground = sight
        r.begin(cam, kit.env, lights=lights, time=0.0 if self.calm else t)
        self.halls.draw(r, w.explored, self.at, art3d.in_view(cam, self.aspect, *self.at))
        kit.cast.draw(r)
        for part, mat, mats, tints in self.life.pose(kit.beasts, (self.flame[0], self.flame[2])):
            r.draw_instanced(part, mat, mats, tints)
        self._marks(r)
        self.fx.draw(r, kit.bits, cam)
        for part, mat, line, tail in self.tails:
            r.draw_instanced(part, mat, line, tail)
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)

    @staticmethod
    def _gait(x, y, rx, ry) -> float:
        left = max(abs(x - rx), abs(y - ry))
        return 0.0 if left < 0.03 else max(0.01, 1.0 - min(1.0, left))

    def _hero(self, t: float) -> None:
        g, w, cast = self.game, self.game.w, self.kit.cast
        hero, big = cast["player"], cast3d.SCALE["player"]
        x, y, up = g.prx, g.pry, 0.0
        bt = g.pbump[2]
        gait = self._gait(w.px, w.py, x, y)
        yaw = cast3d.facing(self.facing)
        if w.won:                                                           # up the steps, into the day
            k = ease(self.end / 1.1)
            y, up, yaw = y + 0.35 - 0.75 * k, 0.95 * k, cast3d.facing(math.pi) * k + yaw * (1 - k)
            gait = (self.end * 2.4) % 1.0
        strike, tier = 1 - bt / 0.18 if bt > 0 and self.striking else 0.0, w.weapon["tier"]
        parts = hero.pose(t, gait=gait, strike=strike, weapon=tier, armour=w.armour["tier"], oil=0.05 if self.end and not w.alive else w.oil / data.OIL_MAX, swing=None if self.calm else self.lamp.hang(yaw))
        px, _up, pz = art3d.at(x, y)
        px, pz = px + self.give.x, pz + self.give.z
        m = m3.translate(px, up, pz)
        if not w.alive:                                                     # over sideways, to where there is room, and the lantern with you
            k = min(1.0, self.end / FALL) ** 2
            side = -1 if not w.floor.walkable(w.px + 1, w.py) and w.floor.walkable(w.px - 1, w.py) else 1
            m = m @ m3.translate(-0.45 * side * k, 0.26 * k, 0) @ m3.rotate_z(-1.5 * side * k)
        m = m @ m3.rotate_y(yaw)
        out, tall = self.give.shape()
        m = m @ m3.scale(big * out, big * tall, big * out)
        self.lamp.update(0.0 if self.calm else self.dt, (m @ np.array([*hero.tip, 1.0]))[:3])
        points, fresh = hero.sweep(strike, tier) if strike and not self.calm else (None, None)
        if points is not None:                                              # the way the blade has just come hangs in the air
            whole = np.concatenate([points, np.ones((*points.shape[:2], 1))], axis=2) @ np.asarray(m, np.float64).T
            self.tails.append((self.kit.bits.box, self.kit.glow, *swoosh(whole[..., :3], fresh, GLASS if tier == 4 else STEEL, 2.6 if tier == 4 else 1.5)))
        red = (1.0, 1.0, 1.0) if g.hurt_flash < 0.6 else (2.6, 0.7, 0.7)
        cast.add([(s, p, m @ own, _times(tint, red, 1.0)) for s, p, own, tint in parts])
        fx, fy, fz = (float(v) for v in (m @ np.array([*hero.flame, 1.0]))[:3])
        self.flame = (fx, max(0.35, fy), fz)

    def _people(self, t: float) -> list:
        """You, and everybody you see or feel. Returns the lights they carry."""
        w, cast, lights, doomed = self.game.w, self.kit.cast, [], self.game.doomed
        self._hero(t)
        for m in (*w.mons, *doomed):
            s = self.folk.get(m.uid)
            if s is None or not (m.alive or m in doomed) or (s.there < 0.01 and s.felt < 0.01):
                continue
            asleep = m.disguised if m.kind == "mimic" else not m.awake
            pose = {"gait": self._gait(m.x, m.y, m.rx, m.ry), "strike": 1 - m.bump / 0.2 if m.bump > 0 else 0.0, "sleep": float(asleep)}
            if m.kind in WINDS:
                pose["wind"] = float(m.rear or (m.kind == "brute" and m.wind))
            if m.kind in ("caster", "summoner") and m.awake:                # the light in its hands grows until it is let go
                pose["wind"] = max(0.0, 1 - m.cd / 4) ** 2
            if m.kind in ("bloat", "boss1"):
                pose["fuse"] = float(m.fuse if m.kind == "bloat" else m.wind)
            yaw, big = cast3d.facing(s.yaw), cast3d.SCALE.get(m.kind, 1.18)
            x, _up, z = art3d.at(s.x, s.y)
            x, z, (out, tall) = x + s.give.x, z + s.give.z, s.give.shape()
            stand = m3.translate(x, s.up, z) @ m3.rotate_y(yaw) @ m3.scale(big * out, big * tall, big * out)
            parts = [(a, p, stand @ own, tint) for a, p, own, tint in cast[m.kind].pose(t + m.uid * 1.7, **pose)]
            if s.felt > 0.01:                                               # an outline of light in its own colour, and nothing else
                self._feel(parts, m.kind, s.felt)
            if s.there < 0.01:
                continue
            white = (2.4,) * 3 if m.flash > 0 else (REMEMBERED,) * 3 if m.disguised and (m.x, m.y) not in w.visible else (1.0,) * 3
            cast.add([(a, p, own, _times(tint, white, s.there)) for a, p, own, tint in parts])
            if not asleep:
                lights += self._carried(m, x, s.up, z, yaw, pose, s.there, t)
                if m.kind == "bloat" and m.fuse and not self.calm and self.fx.rng.random() < self.dt * 30:
                    self.fx.burst(s.x, s.y, (255, 190, 90), 2, (0.4, 1.6), up=1.35, life=(0.15, 0.35))
        for m, age, life in self.fx.fallen:
            self._gone(m, age, age / life, t)
        return lights

    def _feel(self, parts, kind: str, k: float) -> None:
        colour = art3d.lin(tuple((c + d) / 2 for c, d in zip(data.MONSTERS[kind]["color"], (190, 170, 255), strict=True)))
        beat = k * (0.8 + 0.2 * math.sin(self.clock * 3.0))
        self.kit.cast.add([("felt", p, own, (*(float(c) * beat for c in colour), 1.0)) for _s, p, own, _tint in parts])

    @staticmethod
    def _carried(m, x, up, z, yaw, pose, k: float, t: float) -> list:
        """The light somebody brings along."""
        s, c = math.sin(yaw), math.cos(yaw)
        if m.kind == "caster":
            return [PointLight((x + s * 0.5, up + 0.9, z + c * 0.5), (140, 156, 255), k * (2.0 + 7.0 * pose["wind"]), 3.4, soft=0.8, haze=0.03)]
        if m.kind == "summoner":
            return [PointLight((x, up + 1.7, z), (255, 110, 220), k * (2.0 + 6.0 * pose["wind"]), 3.4, soft=0.8, haze=0.03)]
        if m.kind == "bloat" and m.fuse:
            return [PointLight((x, up + 1.2, z), (255, 120, 50), k * (13.0 + 4 * math.sin(t * 21)), 3.6, soft=0.7, haze=0.05)]
        if m.kind == "boss1":
            return [PointLight((x + s * 0.6, up + 1.5, z + c * 0.6), (255, 110, 50), k * (5.0 + 6.0 * (m.wind or m.rear)), 3.6, soft=0.8, haze=0.03)]
        if m.kind == "boss2":
            return [PointLight((x + s * 1.25, up + 0.9, z + c * 1.25), (255, 124, 40), k * 26.0, 5.0, soft=1.0, haze=0.06)]
        return []

    def _gone(self, m, age: float, k: float, t: float) -> None:
        """Somebody dies: thrown back, down, and gone."""
        s = self.folk.get(m.uid)
        if s is None or s.there < 0.3:
            return
        big = cast3d.SCALE.get(m.kind, 1.18)
        x, _up, z = art3d.at(s.x, s.y)
        parts = self.kit.cast[m.kind].pose(t + m.uid * 1.7, sleep=0.0)
        down = min(1.0, k * 1.6)
        mat = m3.translate(x + 1.6 * s.give.x, s.up, z + 1.6 * s.give.z) @ m3.rotate_y(cast3d.facing(s.yaw)) @ m3.translate(0, 0, -0.25 * down) @ m3.rotate_x(-0.9 * down * down) @ m3.scale(big * (1 + 0.1 * down), big * (1 - 0.55 * down), big * (1 + 0.1 * down))
        hot = max(0.0, 1.0 - age / 0.16)
        self.kit.cast.add([(a, p, mat @ own, _times(tint, (1 + 2.0 * hot,) * 3, 1.0 - max(0.0, k - 0.35) / 0.65)) for a, p, own, tint in parts])

    def _things(self, t: float) -> list:
        """What lies about, the ways in and out, and shots on their way. Returns their lights."""
        g, w, kit = self.game, self.game.w, self.kit
        lights, glows, know = [], kit.sight.glows, w.explored
        for (x, y), item in w.items.items():
            if not know[y * dungeon.W + x]:
                continue
            look = w.look.get(item.d.get("id"))
            name, make, tints = props3d.loot(item.k, item.d, look)
            seen = (x, y) in w.visible
            k = 1.0 if seen else REMEMBERED
            still = item.k == "chest" or self.calm
            px, _up, pz = art3d.at(x, y)
            lift = 0.0 if item.k in ("chest", "gold") or not seen or self.calm else 0.05 + 0.03 * math.sin(t * 2.2 + x * 1.3 + y)
            m = m3.translate(px, lift, pz) @ m3.rotate_y(0.0 if still else math.sin(t * 0.8 + x) * 0.25) @ m3.scale(1.1 if item.k == "chest" else 1.25)
            kit.cast.add([(s, p, m, _times(tints.get(s), (k, k, k), 1.0)) for s, p in kit.stones.thing(name, make)])
            glow, power = {"oil": ((255, 150, 50), 0.9), "potion": (data.COLOURS[look[0]][1] if item.k == "potion" else None, 0.6), "gold": ((255, 200, 90), 0.4), "chest": ((255, 200, 120), 0.35)}.get(item.k, ((255, 230, 190), 0.35))
            glows.append((x, y, art3d.lin(glow, power * k), 1.15))
        for m in w.mons:                                                    # and what only looks like a chest shines like one
            if m.alive and m.disguised and know[m.y * dungeon.W + m.x]:
                glows.append((m.x, m.y, art3d.lin((255, 200, 120), 0.35 * (1.0 if (m.x, m.y) in w.visible else REMEMBERED)), 1.15))
        for kind, x, y in self.halls.stairs:
            if know[y * dungeon.W + x] and kind != "landing":
                lights.append(art3d.way_light(x, y, kind, 1.0 + 3.0 * ease(self.end) * w.won))
                if kind == "down":
                    glows.append((x, y, art3d.lin((255, 120, 40), 0.7), 1.7))
        for x0, y0, x1, y1, colour, life, full in g.bolts:
            light, balls, tints = shot(x0, y0, x1, y1, colour, min(1.0, max(0.02, 1 - life / full)))
            lights.append(light)
            self.tails.append((kit.bits.ball, kit.bits.hot, balls, tints))
        return lights

    # ------------------------------------------------------------------ marks on the floor
    def danger(self) -> list:
        """The tiles a blow, a charge or a blast that you can see coming will hit."""
        w, tiles = self.game.w, set()
        for m in w.mons:
            if not m.alive or not w.monster_visible(m):
                continue
            if m.kind == "boss1" and m.wind:
                x, y = m.x, m.y
                for _ in range(5):
                    x, y = x + m.wdir[0], y + m.wdir[1]
                    if not w.floor.walkable(x, y):
                        break
                    tiles.add((x, y))
            elif m.kind == "bloat" and m.fuse:
                tiles |= {(m.x + a, m.y + b) for a in (-1, 0, 1) for b in (-1, 0, 1) if w.floor.walkable(m.x + a, m.y + b)}
            elif (m.rear or (m.kind == "brute" and m.wind)) and max(abs(m.x - w.px), abs(m.y - w.py)) <= 1:
                tiles.add((w.px, w.py))
        return sorted((x, y) for x, y in tiles if w.explored[y * dungeon.W + x])

    def _marks(self, r) -> None:
        g, w, kit = self.game, self.game.w, self.kit
        beat = 1.0 if self.calm else 0.75 + 0.25 * math.sin(self.clock * 10)
        over = [] if g.over else self.danger()
        for x, y in over:
            m = m3.translate(*art3d.at(x, y, 0.035))
            r.draw(kit.mark, kit.glow, m, tint=(*art3d.lin((255, 58, 34), 2.6 * beat), 1.0))
            r.draw(kit.pane, kit.glow, m, tint=(*art3d.lin((255, 40, 24), 0.26 * beat), 1.0))
        spot = g.hover_tile
        if spot and g.input.last_device == "mouse" and not g.over and 0 <= spot[0] < dungeon.W and 0 <= spot[1] < dungeon.H and w.explored[spot[1] * dungeon.W + spot[0]] and w.floor.walkable(*spot):
            r.draw(kit.mark, kit.glow, m3.translate(*art3d.at(*spot, 0.03)), tint=(0.30, 0.28, 0.24, 1.0))
        for x, y in g.path:
            r.draw(kit.pane, kit.glow, m3.translate(*art3d.at(x, y, 0.03)) @ m3.scale(0.13, 1, 0.13), tint=(*art3d.lin((255, 206, 120), 1.2), 1.0))
        for tx, ty, life, full, colour in g.tile_flashes:                   # a tile that somebody was just hit on
            r.draw(kit.pane, kit.glow, m3.translate(*art3d.at(tx, ty, 0.04)), tint=(*art3d.lin(colour, 0.35 * life / full), 1.0))
        for kind, x, y in self.halls.stairs:
            if kind == "out" and w.explored[y * dungeon.W + x]:
                r.draw(kit.stones.piece("shaft"), kit.stones.surface("beam"), m3.translate(*art3d.at(x, y)), tint=(*art3d.lin(art3d.DAWN, 0.055 * (1.0 + 2.0 * ease(self.end) * w.won)), 1.0))


def _turn(a: float, b: float, k: float) -> float:
    """From one way to another, the short way round."""
    return a + ((b - a + math.pi) % math.tau - math.pi) * k


def _times(tint, light, there: float) -> tuple:
    a, b, c, d = tint or (1.0, 1.0, 1.0, 1.0)
    return a * light[0], b * light[1], c * light[2], d * there

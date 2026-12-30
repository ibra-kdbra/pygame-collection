"""Paddle Duel drawn by the engine: the table in whichever room its mode is played, the ball with its light, and who sits there.

The view only reads the game's state; the rules stay in ``game.py`` and are the same in both windows. Moments it should react to
(a hit, a rail, a point, the next serve) arrive through ``event``. The ball and both paddles are drawn exactly where the game has
them: 400 of its pixels are a metre, and ``aim`` is the way back, from the pointer to the place on the court under it.

``Kit`` belongs to the window. It makes a room when somebody wants to play there, table and room on a background thread each, and
sends it to the graphics card bit by bit; no time runs in the game until it is there. The two rooms used last are kept, so a
rematch or a change of opponent begins at once.
"""

from __future__ import annotations

import math
import time
from dataclasses import replace

import numpy as np

from ...core.tween import approach, clamp
from ...engine.ahead import Ahead
from ...engine.blaze import Blaze
from ...engine.frame import DEFAULT_POST, Wave
from ...engine.renderer3d import Renderer3D
from . import art3d, cast3d, life3d, rooms3d, table3d
from . import game as rules
from .effects3d import Bits, Effects
from .hud3d import Hud
from .motion3d import Motion, chase

TENSE_FROM, TENSE_FOR = 5, 14                        # from which hit on a rally takes the light from the room, and how many more it takes
DIM, SHADE = 0.45, 0.30                              # how much darker its lamps are by then, and how much more the picture's corners are
KEPT = 2                                             # how many rooms stay made
WAVE = 0.55                                          # seconds a ring in the picture runs
SNAP = (560, 640)                                    # how large the photograph is that is taken at the end of a match, in pixels


class Kit:
    """What every match shares for as long as the window is open, made ahead of time."""

    def __init__(self, host):
        self.ctx = ctx = host.ctx
        self.joiner, self.builder = (Ahead(threaded=not host.headless) for _ in range(2))          # one makes tables, the other the rooms round them
        self.r = r = Renderer3D(ctx, (1280, 720), shadow_size=2048, cascades=1)
        r.depth_first = True
        r.ssao_radius, r.ssao_strength, r.shadow_softness = 0.14, 1.1, 1.3
        self.blaze = Blaze(ctx, None)                # (halos and trails: nothing burns here)
        self.bits = Bits(ctx)
        self.rooms: list[str] = []                   # those asked for, the last one first
        self._envs: dict = {}
        self._sent: set = set()                      # what is on the GPU already

    # ------------------------------------------------------------------ rooms, by name
    def _table(self, key: str) -> tuple:
        look = art3d.LOOKS[key]
        return table3d.Table(self.ctx, look), cast3d.Cast(self.ctx, look)

    def _room(self, key: str) -> rooms3d.Room:
        art3d.surroundings(key)                      # (what polished things show of it: painted here, and kept for ``environment``)
        return rooms3d.Room(self.ctx, art3d.LOOKS[key], key)

    def want(self, key: str) -> None:
        """Somebody is about to play in this room. The one that has not been used for longest is given up."""
        self.rooms = [key, *(k for k in self.rooms if k != key)]
        self.rooms = self.rooms[:KEPT] + [old for old in self.rooms[KEPT:] if not self._give_up(old)]
        self.joiner.ask(key, lambda: self._table(key), first=True)
        self.builder.ask(key, lambda: self._room(key), first=True)

    def _give_up(self, key: str, wait: bool = False) -> bool:
        """Let go of a room. One that is being made at this moment can't be stopped: False, and it stays until the next time."""
        makers = (self.joiner, self.builder)
        if not wait and any(maker.has(key) and not maker.ready(key) and not maker.cancel(key) for maker in makers):
            return False
        for maker in makers:
            made = maker.drop(key)
            for thing in made if isinstance(made, tuple) else (made,):
                if thing is not None:
                    thing.release()
        env = self._envs.pop(key, None)
        if env is not None:
            env.release()
        self._sent.discard(key)
        return True

    def table(self, key: str) -> table3d.Table:
        return self.joiner.get(key)[0]

    def cast(self, key: str) -> cast3d.Cast:
        return self.joiner.get(key)[1]

    def room(self, key: str) -> rooms3d.Room:
        return self.builder.get(key)

    def env(self, key: str):
        """The light in a room."""
        if key not in self._envs:
            self._envs[key] = art3d.environment(self.ctx, key)
        return self._envs[key]

    # ------------------------------------------------------------------ to the GPU, a little at a time
    def get_ready(self, key: str, seconds: float) -> bool:
        """True once everything in this room is on the GPU; until then, send about ``seconds``' worth of it."""
        if key in self._sent:
            return True
        if not (self.joiner.ready(key) and self.builder.ready(key)):
            return False
        threaded = self.joiner.threaded
        end = time.perf_counter() + seconds if threaded else math.inf              # (all at once for tests and screenshots, which go by frames)
        for piece in [*self.table(key).kept, *self.cast(key).kept, *self.room(key).kept, *self.bits.made]:
            while not piece.uploaded:
                if threaded and hasattr(piece, "upload_part"):
                    piece.upload_part()
                else:
                    piece.upload()
                if time.perf_counter() > end:
                    return False
        if key not in self._envs:                    # the light can't be cut into slices: it has a frame to itself
            self.env(key)
            if threaded:
                return False
        self._sent.add(key)
        return True

    def release(self) -> None:
        for key in self.rooms:                       # (what is still waiting its turn is never made)
            for maker in (self.joiner, self.builder):
                maker.cancel(key)
        for key in self.rooms:
            self._give_up(key, wait=True)
        for thing in (self.joiner, self.builder, self.r, self.blaze, self.bits):
            thing.release()


class Sight:
    """What the picture knows beside the rules: how the ball has rolled, where it is when it is off the court, what flies about, how
    everybody moves, and what goes on in the room."""

    def __init__(self, amount: float = 1.0, seed: int = 4):
        self.roll = table3d.Roll()
        self.fx = Effects(seed, amount)
        self.motion, self.life = Motion(), life3d.Life()
        self.still = False                           # reduced motion: nothing moves but the match
        self.last: tuple | None = None               # where the ball was in the last frame
        self.point = -1                              # who needs only one more to win
        self.flare = 0.0                             # how much of the last hit still burns in the ball
        self.tense = 0.0                             # how far everybody has stopped looking at anything but the ball
        self.decided = False                         # and it is the one that decides the match
        self.cheer = 0.0                             # somebody has won: the lamps come up
        self.waves: list = []                        # rings that bend the picture: [where on the table, seconds, how strong]

    # ------------------------------------------------------------------ moments, as the game tells them
    def event(self, kind: str, **kw) -> None:
        fx, motion = self.fx, self.motion
        if kind == "hit":
            kw = {**kw, "tense": self.tense}
            self.flare = 0.45 + 0.55 * kw["hard"]
        if kind in ("hit", "wall", "goal", "serve", "launch", "count", "near", "best"):
            getattr(fx, kind)(**kw)
        if kind == "hit":
            motion.hit(kw["side"], kw["hard"], kw.get("off", 0.0))
        elif kind == "goal":
            motion.goal(kw["x"], kw["scorer"])
            self.waves = [[art3d.on_table(kw["x"], kw["y"]), 0.0, 1.0]]
        elif kind == "serve":
            motion.gaze.back()
        elif kind == "begin":
            motion.man.begin()
        elif kind == "decided":
            self.decided = True
        elif kind == "near":
            motion.cat.near()
        elif kind == "last":
            self.point = kw["side"]
        elif kind == "won":
            motion.won(kw["winner"])
            self.decided, self.cheer = False, 1.0
            if not self.still:
                fx.won(kw["winner"])
        elif kind == "cat":
            motion.cat.says(kw["after"])
        elif kind == "heard":
            self.life.heard(kw["what"], kw["pan"])
            if kw["what"] == "pd_purr":
                motion.cat.purrs(life3d.LASTS["pd_purr"])

    @property
    def flight(self):
        return self.fx.flight

    def step(self, g, dt: float, still: bool = False) -> None:
        """On by ``dt`` seconds, after the rules. ``still``: with reduced motion."""
        self.still = still
        place = art3d.room_of(g.mode)
        self.motion.man.who = art3d.LOOKS[place].who
        self._light(g, dt)
        slow = dt * g.pace                           # (whatever flies goes as slowly as the ball does)
        self.fx.update(slow)
        self._ball(g, slow)
        at, hot, _light, _power = self.ball(g)
        if g.state == "play":
            self.fx.glow(at, hot, dt)
        self.life.update(place, dt, still)
        self.motion.update(g, at, self.life.visitor, dt, still)

    def _light(self, g, dt: float) -> None:
        """How much of it is left for the room, and what else goes on with it."""
        self.flare *= math.exp(-dt * 9.0)
        long = clamp((g.rally - TENSE_FROM) / TENSE_FOR) if g.state == "play" else 0.0
        self.tense = approach(self.tense, 1.0 if self.decided else long, dt * (7.0 if self.decided else 0.6 if long > self.tense else 1.3))
        self.cheer = approach(self.cheer, 0.0, dt / 4.0)
        for w in self.waves:
            w[1] += dt * g.pace
        self.waves = [w for w in self.waves if w[1] < WAVE]
        if g.state == "idle" and not self.still:
            self.fx.breathe(dt)

    @property
    def lamps(self) -> float:
        """How bright the room's lamps are: they go down in a long rally, and come up for whoever has won."""
        return (1.0 - DIM * self.tense) * (1.0 + 0.5 * math.sin(math.pi * self.cheer) ** 2)

    def _ball(self, g, dt: float) -> None:
        b = g.ball
        if g.state == "play" and self.flight.back is not None:
            self.flight.clear()
        now = art3d.on_table(b.x, b.y)
        if self.flight.at is not None:
            self.roll.step(*self.flight.step(0.0 if g.frozen else dt), 0.0 if self.flight.back is None else dt * 14.0)
            if self.flight.landed:
                self.flight.landed = False
                self.fx.land()
            self.last = None
            return
        if g.state == "play" and self.last is not None and not g.frozen:
            self.roll.step(now[0] - self.last[0], now[1] - self.last[1], b.spin * 9 * dt)
        elif g.state in ("idle", "serve"):           # it lies in the middle and turns slowly, so that you see what it is
            self.roll.step(0.0, 0.0, dt * 1.6)
        self.last = now if g.state == "play" else None

    def ball(self, g) -> tuple:
        """Where the ball is, how hot it burns, the colour of its light, and how strong that is."""
        b = g.ball
        live = g.state == "play"
        hot = art3d.heat(b.speed, rules.BALL_START, rules.BALL_MAX, rules.BALL_HARD_MAX) if live else 0.0
        x, z = art3d.on_table(b.x, b.y)
        at = (x, art3d.BALL, z) if self.flight.at is None else tuple(self.flight.at)
        return at, hot, art3d.ball_light(hot), 0.85 + 0.35 * hot + 0.40 * self.flare if live else 0.80 if self.flight.at is None else 0.60


def compose(r, place, blaze, bits, g, sight: Sight, cam, clock: float) -> None:
    """A match as it stands, in its room: everything the renderer has to draw. ``place``: its light, table, room and cast."""
    env, table, room, cast = place
    look, motion, life, still = table.look, sight.motion, sight.life, sight.still
    far = math.dist(cam.position, cam.target)
    r.shadow_near, r.shadow_distance = max(0.2, far - 3.2), far + 3.4
    r.reflection_plane, r.floor_plane = 0.0, art3d.FLOOR
    r.dust, r.beams = look.haze, look.beams
    r.pulses = [] if still else sight.fx.pulses()
    r.wind = (0.0, 0.0) if still else life3d.WIND
    at, hot, light, power = sight.ball(g)
    pads = [art3d.on_table(0.0, y)[1] for y in g.paddle_y]
    r.begin(cam, env, [*table.ball_lamps(at, light, power), *_dimmed(life3d.lamps(room, life, still), sight.lamps), *cast.lights, *sight.fx.lamps()], time=clock)
    table.draw(r)
    room.draw(r)
    life3d.draw(r, room, life, bits, still)
    for side in (0, 1):
        table.draw_paddle(r, side, pads[side], g.ph / art3d.PX, g.hit_flash[side], g.pad_squash[side], *motion.pads[side].pose)
    table.draw_ball(r, at, sight.roll.turn, light, power)
    table.draw_score(r, g.scores, g.score_pop, lambda side, i: _lamp(sight, side, i))
    if g.state == "serve":
        table.draw_serve(r, 0 if g.serve_dir < 0 else 1, clock)
    cast.draw(r, table, pads, at, room.seat_of_the_cat, clock, motion.act, motion.doze)
    sight.fx.draw(r, bits, cam.position)
    blaze.clear(clock)
    wide = 0.13 + 0.05 * hot + 0.02 * sight.flare
    blaze.halo(at, wide, tuple(c * 0.55 * power for c in light), behind=-wide)      # (before the ball, so that the table doesn't cut it in two)
    if len(g.trail) > 2:
        way = np.array([*g.trail, (g.ball.x, g.ball.y)] if g.state == "play" else g.trail)
        points = np.stack([(way[:, 0] - art3d.MIDDLE[0]) / art3d.PX, np.full(len(way), art3d.BALL), (way[:, 1] - art3d.MIDDLE[1]) / art3d.PX], axis=1)
        k = np.linspace(0, 1, len(points))
        glow = np.float32(light)[None]
        blaze.trail(points, 0.020 + 0.085 * k, glow * (k ** 2.6 * (0.28 + 0.5 * hot))[:, None], cam.position)                # soft and wide,
        blaze.trail(points, 0.005 + 0.030 * k, (0.6 * glow + 0.4) * (k ** 1.8 * (1.0 + 1.9 * hot))[:, None], cam.position)   # and hot in the middle
    if sight.flare > 0.04 and not still:             # a hit draws the light out to either side, as a lens does
        blaze.trail(*_streak(at, 0.16 + 0.42 * sight.flare, 0.010, np.float32(light) * 2.2 * sight.flare), cam.position)
    r.draw_extra(blaze)


def _streak(at, long: float, wide: float, light) -> tuple:
    """A line of light through a point, ``long`` metres to the left and to the right: points, widths and light of a trail."""
    k = np.linspace(-1.0, 1.0, 17)
    fade = (1.0 - np.abs(k)) ** 2
    return np.stack([at[0] + long * k, np.full(17, at[1]), np.full(17, at[2])], axis=1), wide * (0.35 + 0.65 * fade), light[None] * fade[:, None]


def _dimmed(lamps: list, k: float) -> list:
    return lamps if abs(k - 1.0) < 1e-3 else [replace(lamp, intensity=lamp.intensity * k) for lamp in lamps]


def _lamp(sight: Sight, side: int, i: int) -> float:
    """How bright a point's lamp is. When somebody needs only one more, theirs breathe; and when they have won, they run."""
    cheer = sight.motion.cheer
    if cheer is not None:
        return chase(i, cheer, sight.still) if side == sight.motion.winner else 0.45
    if side == sight.point and not sight.still:
        return 1.35 + 0.65 * math.sin(sight.life.time * 5.0 - 0.5 * i)
    return 1.0


class DuelView:
    """Draws one match, from the first move to the results."""

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("paddle_duel.kit", lambda _ctx: Kit(host))
        self.r = self.kit.r
        self.ui_size = host.gfx.ui_size
        self.key = art3d.room_of(game.mode)
        self.look = art3d.LOOKS[self.key]
        self.kit.want(self.key)
        self.sight = Sight(game.app.settings["particles"])
        self.last = None
        self.hud = Hud(self, host)
        self.show_hud = True
        self.ground = False                          # whether there is a lens yet
        self.photo = None                            # how whoever sits across took it: a picture for the panel at the end
        self.sight.still = self.calm
        self.loaded = self.kit.get_ready(self.key, 0.0)             # False while the room is still being made: the game waits

    @property
    def calm(self) -> bool:
        return self.game.reduced_motion

    @property
    def aspect(self) -> float:
        return self.ui_size[0] / self.ui_size[1]

    # ------------------------------------------------------------------ the camera
    def camera(self, shake=(0.0, 0.0)):
        """Over the table, and leaning a little to where something has just happened. Without somebody across from you the table
        stands in the middle of the picture."""
        (across, up), close = ((0.0, 0.0), 1.0) if self.calm else self.sight.motion.gaze.view
        return art3d.camera(self.aspect, (shake[0] + across, shake[1] + up), close, aside=art3d.ASIDE if self.look.who else 0.0)

    def aim(self, pos) -> tuple:
        """The place on the court, in the game's pixels, that is under a point of the window (UI pixels). A shake of the picture
        changes nothing about it: your paddle must not shake with it."""
        w, h = self.ui_size
        return art3d.aim(self.camera(), self.aspect, pos[0] / w, pos[1] / h)

    def screen(self, x: float, y: float, up: float = art3d.BALL) -> tuple:
        """And back: where in the window a place on the court is seen."""
        u, v = art3d.on_screen(self.camera(), self.aspect, *art3d.on_table(x, y)[:1], up, art3d.on_table(x, y)[1])
        return u * self.ui_size[0], v * self.ui_size[1]

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        self.sight.event(kind, **kw)
        self.hud.event(kind, **kw)

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g = self.game
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last is None else max(0.0, min(0.1, g.time - self.last))
        self.last = g.time
        if not self.loaded:
            self.loaded = self.kit.get_ready(self.key, 0.012)
            if not self.loaded:
                self.hud.loading(gfx, dt)
                return
        self.sight.life.edge = life3d.edge(self.aspect)
        self.sight.step(g, dt, self.calm)
        if self.photo is None and self.hud.wants_photo:
            self.photograph(gfx)
        self.shoot(gfx)
        if self.show_hud:
            self.hud.draw(gfx, dt)

    def release(self) -> None:
        """The match is over and gone (its room stays for the next one)."""
        self.sight.fx.clear()
        if self.photo is not None:
            self.photo.release()
            self.photo = None

    def shoot(self, gfx) -> None:
        g = self.game
        sway = (0.0, 0.0) if self.calm else tuple(v / art3d.PX for v in g.shake.offset)
        self._render(gfx.frame(4), self.camera(sway), gfx.screen)

    def _render(self, frame, cam, target) -> None:
        kit, g, key = self.kit, self.game, self.key
        frame.post = {**DEFAULT_POST, **art3d.POST, **self.look.post}               # the frame is everybody's: start from its own look
        frame.post["vignette"] += SHADE * self.sight.tense
        if not self.calm:
            frame.post["waves"] = self._waves(cam)
        compose(kit.r, (kit.env(key), kit.table(key), kit.room(key), kit.cast(key)), kit.blaze, kit.bits, g, self.sight, cam, 0.0 if self.calm else g.time)
        frame.begin()
        kit.r.render(frame)
        frame.end(target)

    def _waves(self, cam) -> list:
        """A lost ball bends the picture for a moment, round where it went. (The very first frame has a ring nobody sees, so that
        the lens is there by the time it is wanted.)"""
        out = [] if self.ground else [Wave((0.5, 0.5), 9.0, 0.01, 0.0)]
        self.ground = True
        for (x, z), age, strong in self.sight.waves:
            u, v = art3d.on_screen(cam, self.aspect, x, art3d.BALL, z)
            k = age / WAVE
            out.append(Wave((u, 1.0 - v), 0.02 + 0.75 * (1 - (1 - k) ** 1.8), 0.05 + 0.07 * k, 0.016 * strong * (1 - k) ** 2))
        return out

    def photograph(self, gfx) -> None:
        """The hotel keeps a picture of every match: of whoever sits across, just as he takes it, or of the cat. (It is made in the
        frame every other picture is made in, which is as large as the window again right after.)"""
        ctx = self.kit.ctx
        self.photo = photo = ctx.texture(SNAP, 4)
        paper = ctx.framebuffer([photo])
        frame = gfx.frame(4)
        frame.resize(SNAP)
        frame.out_size = SNAP
        if self.look.who:
            z = art3d.on_table(0.0, self.game.paddle_y[1])[1]
            cam = art3d.portrait(z, self.game.winner == 0)
        else:
            cam = art3d.portrait_of_the_cat(self.kit.room(self.key).seat_of_the_cat)
        self._render(frame, cam, paper)
        gfx.screen.use()                             # (what is drawn into can't be let go of)
        paper.release()
        photo.build_mipmaps()
        photo.filter = (ctx.LINEAR_MIPMAP_LINEAR, ctx.LINEAR)
        photo.repeat_x = photo.repeat_y = False

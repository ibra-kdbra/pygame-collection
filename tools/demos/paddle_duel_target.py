"""Paddle Duel remake: the target picture and the other scenes for the Direction phase (docs/remakes/paddle-duel.md).

    python tools/demos/paddle_duel_target.py

The game itself, by its own rules, seen in the new way: a table of lacquer and brass in a grand hotel, a ball of glass with a light
in it, and a clockwork gentleman across from you. Everything is the engine and everything is made in code: no downloaded assets.

Keys: W S (or up and down) move your paddle, or the mouse: it goes where you point. 1 to 4 change the room, and with it who you play
(4 is for two: W S against up and down), H lets your paddle play by itself, R starts again, F1 hides the HUD. ``--look`` picks a
scene: hero (default, the target picture), garden, midnight, terrace, serve, long (a rally that has gone on too long) or goal.
``--look bellboy``, ``croupier``, ``maestro``, ``cat``, ``ball`` or ``tower`` shows one of them from close by, and ``cast`` all of them
side by side, with the paddles as they shrink and the ball as it heats up.
"""

from __future__ import annotations

import math
import random
from types import SimpleNamespace

import numpy as np
import pygame
from common import Demo, run

from arcadium.engine import Frame, fx3d, mesh
from arcadium.engine import math3d as m3
from arcadium.engine.blaze import Blaze
from arcadium.engine.material import Material
from arcadium.engine.renderer3d import Camera, PointLight, Renderer3D
from arcadium.games.base import by_id
from arcadium.games.paddle_duel import art3d, cast3d, rooms3d, table3d
from arcadium.games.paddle_duel import cpu as brains
from arcadium.games.paddle_duel import game as rules

# each scene: the mode (which says the room), the points, how long the rally is, where the ball starts, which way it goes (degrees), how fast and
# with how much spin, where the paddles are, and how many frames are played before the picture is taken
SCENES = {
    "hero": dict(mode="Vs CPU", scores=(4, 3), rally=9, ball=(262, 560, -31, 940, -1.0), paddles=(545, 330), frames=26, seed=3),
    "garden": dict(mode="Vs CPU Easy", scores=(2, 1), rally=3, ball=(905, 210, 158, 640, 0.7), paddles=(430, 230), frames=24, seed=5),
    "midnight": dict(mode="Vs CPU Hard", scores=(5, 6), rally=12, ball=(1085, 330, 197, 1130, 0.9), paddles=(400, 330), frames=22, seed=7),
    "terrace": dict(mode="2 Players", scores=(3, 3), rally=5, ball=(330, 300, 36, 760, 0.8), paddles=(280, 520), frames=25, seed=9),
    "serve": dict(mode="Vs CPU", scores=(1, 2), rally=0, ball=None, serve=0.62, to=-1, paddles=(420, 390), frames=10, seed=2),
    "long": dict(mode="Vs CPU Hard", scores=(6, 6), rally=31, ball=(205, 300, 22, 1490, 0.6), paddles=(315, 470), frames=20, seed=4),
    "goal": dict(mode="Vs CPU Easy", scores=(3, 2), rally=6, ball=(1060, 470, 14, 900, 0.0), paddles=(400, 330), frames=16, seed=6),
}
# from close by: (the room, where the camera is, what it looks at, how wide)
CLOSE = {
    "bellboy": ("garden", (0.86, 0.58, 0.70), (1.72, 0.22, -0.02), 26), "croupier": ("hero", (0.86, 0.58, 0.70), (1.72, 0.22, -0.02), 26),
    "maestro": ("midnight", (0.86, 0.60, 0.74), (1.72, 0.25, -0.02), 28), "cat": ("hero", (-0.60, 0.52, -0.30), (-1.06, -0.24, -1.46), 24),
    "ball": ("hero", None, None, 15), "tower": ("hero", (0.30, 0.52, 0.10), (0.02, 0.09, -0.82), 26),
}
ROOMS = ("Vs CPU Easy", "Vs CPU", "Vs CPU Hard", "2 Players")
YOU = "You"


class Hands:
    """What the game asks about the keyboard, the pointer and the pad."""

    def __init__(self):
        self.down, self.axes, self.mouse_pos, self.mouse_moved, self.last_device, self.fly = (), (0.0, 0.0), (0.0, 0.0), False, "keyboard", None

    def key_held(self, *keys) -> bool:
        if self.fly is not None:
            return (pygame.K_w in keys and self.fly < 0) or (pygame.K_s in keys and self.fly > 0)
        return any(self.down[k] for k in keys) if self.down else False

    def mouse_down(self, _b=1) -> bool:
        return False

    def clicked(self, _b=1) -> bool:
        return False

    def any_pressed(self) -> bool:
        return self.fly is not None or bool(self.down and any(self.down[k] for k in (pygame.K_w, pygame.K_s, pygame.K_UP, pygame.K_DOWN, pygame.K_SPACE)))


class Quiet:
    """Stands in for what a match needs of the app and this scene does not: sound, trophies, saves."""

    def __getattr__(self, _name):
        return lambda *a, **k: None


class Settings(dict):
    """The game's settings as they come."""

    shake = 1.0

    def __missing__(self, key):
        return {"particles": 1.0, "reduced_motion": False}.get(key, 1.0)


class Moved:
    """The renderer, for something that was built to stand elsewhere."""

    def __init__(self, r, m):
        self.r, self.m = r, m

    def draw(self, part, material, m=None, tint=(1.0, 1.0, 1.0, 1.0)) -> None:
        self.r.draw(part, material, self.m if m is None else self.m @ m, tint)


class Bits:
    """The game's own particles, in 3D: sparks of brass and light off the leather, the rails and the goals."""

    def __init__(self, ctx):
        self.rng = np.random.default_rng(4)
        self.pool = fx3d.Pool(400, gravity=4.5, drag=1.6)
        self.flashes: list = []
        self.box = mesh.Mesh(ctx, mesh.box())
        self.hot = Material("spark", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False)

    def sparks(self, x, y, color, n=10, direction=0.0, spread=50.0, power=1.0, **_kw) -> None:
        rng = self.rng
        n = int(n * 2.2)
        wx, wz = art3d.on_table(x, y)
        a, v = np.radians(direction + rng.uniform(-spread, spread, n)), rng.uniform(0.3, 2.0, n) * (0.6 + 0.7 * power)
        light = np.float32(art3d.lin(color)) * 0.5 + np.float32(art3d.lin((255, 206, 140))) * 0.5
        rgb = np.concatenate([light[None] * rng.uniform(1.6, 5.0, (n, 1)), np.ones((n, 1))], axis=1)
        self.pool.spawn(np.tile((wx, art3d.BALL, wz), (n, 1)), np.stack([np.cos(a) * v, rng.uniform(0.1, 1.1, n), np.sin(a) * v], axis=1),
                        rng.uniform(0.15, 0.5, n), rng.uniform(0.0016, 0.0034, n), rgb, floor=0.001)

    def burst(self, x, y, color, n=20, power=1.0, **_kw) -> None:
        self.sparks(x, y, color, n, 0, 180, power)
        self.flashes.append([*art3d.on_table(x, y), 0.0, 0.45, color])

    def emit(self, x, y, n, color, kind="dot", **_kw) -> None:
        if kind == "ring":
            self.flashes.append([*art3d.on_table(x, y), 0.0, 0.22, color])

    def update(self, dt) -> None:
        self.pool.update(dt)
        for f in self.flashes:
            f[2] += dt
        self.flashes = [f for f in self.flashes if f[2] < f[3]]

    def clear(self) -> None:
        self.pool.clear()
        self.flashes = []

    def lamps(self) -> list:
        return [PointLight((x, 0.10, z), color, 1.3 * (1 - t / life) ** 2, 1.6, soft=0.06, haze=0.0) for x, z, t, life, color in self.flashes[-4:]]

    def draw(self, r) -> None:
        p = self.pool
        i = p.alive
        if len(i):
            tint = p.color[i].copy()
            tint[:, :3] *= ((p.life[i] / p.max[i]) ** 0.8)[:, None]
            r.draw_instanced(self.box, self.hot, fx3d.streak_matrices(p.pos[i], p.vel[i], 0.006 + np.linalg.norm(p.vel[i], axis=1) * 0.022, p.scale[i], (0, 0, 0)).astype(np.float32), tint)


class Target(Demo):
    title = "Paddle Duel · target scenes"
    help_lines = ("W S move · or the mouse · H plays by itself", "1-4 room · R again · F1 HUD")

    def setup(self):
        look = (getattr(self.args, "look", None) or "hero").lower()
        self.close = CLOSE.get(look)
        self.line_up = look == "cast"
        self.frame = Frame(self.ctx, self.size)
        self.r = r = Renderer3D(self.ctx, self.size, shadow_size=2048, cascades=1)
        r.ssao_radius, r.ssao_strength, r.shadow_softness = 0.14, 1.1, 1.3
        self.kept: dict = {}
        self.blaze = Blaze(self.ctx, None)
        self.hands = Hands()
        self.hud = self.close is None and not self.line_up
        self.auto = False
        if self.line_up:
            self._stage()
        self._open(self.close[0] if self.close else look)

    # ---------------------------------------------------------------- a match
    def _enter(self, mode: str) -> None:
        """The room a mode is played in, and a new match there."""
        self.place = place = art3d.room_of(mode)
        self.look = look = art3d.LOOKS[place]
        if place not in self.kept:
            self.kept[place] = art3d.environment(self.ctx, place), table3d.Table(self.ctx, look), rooms3d.Room(self.ctx, look, place), cast3d.Cast(self.ctx, look)
        self.env, self.table, self.room, self.cast = self.kept[place]
        self.bits = Bits(self.ctx)
        self.roll = table3d.Roll()
        self.frame.post.update(**{**art3d.POST, **look.post})
        app = SimpleNamespace(settings=Settings(), audio=Quiet(), input=self.hands, storage=SimpleNamespace(game_data=lambda _i: {}, best=lambda *_a: 7, mark_dirty=lambda: None, submit=lambda *_a: False),
                              progress=Quiet(), engine=None, gpu=None, starting_daily=None, current_game=None)
        self.game = g = rules.PaddleDuel(app, by_id("paddle_duel"), mode)
        g.particles = self.bits
        self.clock = 0.0

    def _open(self, key: str) -> None:
        """A scene as it was composed, played on for a moment so that everything is under way."""
        s = SCENES.get(key, SCENES["hero"])
        random.seed(s["seed"])
        self._enter(s["mode"])
        g = self.game
        g.scores, g.rally, g.best_rally = list(s["scores"]), s["rally"], max(8, s["rally"])
        g.paddle_y = [float(y) for y in s["paddles"]]
        g.ph = rules.PADDLE_H * (1 - (1 - rules.PADDLE_MIN) * g.pressure())
        if s["ball"] is None:
            g.state, g.serve_len, g.serve_t, g.serve_dir = "serve", rules.SERVE_QUICK, s["serve"] + s["frames"] / 60, s["to"]
        else:
            x, y, way, speed, spin = s["ball"]
            g.state = "play"
            b = g.ball
            b.x, b.y, b.spin = float(x), float(y), spin
            b.vx, b.vy = math.cos(math.radians(way)) * speed, math.sin(math.radians(way)) * speed
        for _ in range(s["frames"]):
            self._step(1 / 60, self._hand())

    def _hand(self) -> float:
        """Your paddle, playing by itself: it goes to where the ball will come, and never quite to its middle."""
        g = self.game
        b = g.ball
        goal = rules.FIELD.centery + (b.y - rules.FIELD.centery) * 0.3
        if g.state == "play" and b.vx < 0:
            goal = brains.predict_y(b.x, b.y, b.vx, b.vy, g.paddle_x(0), rules.FIELD.y + rules.BALL_R, rules.FIELD.bottom - rules.BALL_R) + 0.4 * g.ph * math.sin(g.rally * 2.3) * 0.8
        off = goal - g.paddle_y[0]
        return 0.0 if abs(off) < 9 else math.copysign(1.0, off)

    def _step(self, dt: float, fly=None) -> None:
        g = self.game
        x, y = g.ball.x, g.ball.y
        self.hands.fly = fly
        g.update(dt)
        self.bits.update(dt)
        if g.state == "play":
            self.roll.step((g.ball.x - x) / art3d.PX, (g.ball.y - y) / art3d.PX, g.ball.spin * 9 * dt)
        self.clock += dt

    def event(self, e):
        if e.type == pygame.MOUSEMOTION:
            self.hands.last_device = "mouse"
        if e.type != pygame.KEYDOWN:
            return
        if e.key != pygame.K_F1:
            self.hands.last_device = "keyboard"
        if e.key == pygame.K_h:
            self.auto = not self.auto
        elif e.key == pygame.K_r:
            self._enter(self.game.mode)
        elif pygame.K_1 <= e.key <= pygame.K_4:
            self._enter(ROOMS[e.key - pygame.K_1])
        elif e.key == pygame.K_F1:
            self.hud = not self.hud

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        if self.args.headless or self.close or self.line_up:
            return
        h = self.hands
        w, high = self.size
        h.down = pygame.key.get_pressed()
        at = art3d.aim(self._camera(), w / high, self.mouse[0] / w, self.mouse[1] / high)
        h.mouse_moved, h.mouse_pos = at != h.mouse_pos, at
        self._step(dt, self._hand() if self.auto else None)
        if self.game.over:
            self._enter(self.game.mode)

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', 0)} draws · {s.get('instances', 0)} pieces"]

    # ---------------------------------------------------------------- everyone, side by side
    def _stage(self) -> None:
        for mode in ROOMS[:3]:
            self._enter(mode)
        self.crew = [self.kept[art3d.room_of(m)] for m in ROOMS[:3]]
        self.roll = table3d.Roll()
        self.bar = mesh.Mesh(self.ctx, mesh.rounded_box(3.6, 0.10, 0.86, 0.012, 2).transformed(m3.translate(0, -0.05, 0.68)))
        self.trim = mesh.Mesh(self.ctx, mesh.merge([mesh.box(3.61, 0.006, 0.006).transformed(m3.translate(0, y, 1.111)) for y in (-0.028, -0.050, -0.072)]))
        x = np.linspace(-2.6, 2.6, 261)
        fold = -1.0 + 0.055 * np.sin(x * 19) + 0.02 * np.sin(x * 47 + 1)
        pts = np.stack([np.repeat(x, 2), np.tile((-1.6, 1.8), len(x)), np.repeat(fold, 2)], axis=1)
        k = np.arange(len(x) - 1) * 2
        self.curtain = mesh.Mesh(self.ctx, mesh.MeshData(pts, None, None, np.stack([k, k + 2, k + 1, k + 1, k + 2, k + 3], axis=1).reshape(-1)))
        self.black = Material("bar", base_color=(14, 12, 16), roughness=0.14, planar_reflection=0.5)
        self.velvet = Material("velvet", base_color=(20, 96, 112), roughness=0.9, double_sided=True)

    def _draw_stage(self) -> None:
        r = self.r
        w, h = self.size
        r.shadow_near, r.shadow_distance = 1.5, 5.5
        r.reflection_plane, r.dust = 0.0, 0.0
        r.begin(Camera(position=(0.0, 0.92, 3.7), target=(0.0, 0.10, 0.2), fov=27, near=0.1, far=60.0), self.crew[1][0], time=1.0)
        r.draw(self.bar, self.black)
        r.draw(self.trim, self.crew[1][1].brass)
        r.draw(self.curtain, self.velvet)
        lamps = [PointLight((x, 1.2, 1.7), (255, 226, 190), 4.2, 4.0, soft=0.4, shadows=i == 1) for i, x in enumerate((-1.3, 0.0, 1.3))]
        lamps += [PointLight((x, 1.15, -0.35), (190, 226, 240), 2.6, 3.2, soft=0.3) for x in (-1.2, 0.0, 1.2)]
        eye = (0.0, 0.1, 3.0)
        for i, (_env, table, _room, cast) in enumerate(self.crew):
            x = -0.60 + i * 0.66
            m = m3.translate(x, 0.0, 0.0) @ m3.rotate_y(math.pi / 2 - (i - 1) * 0.13) @ m3.translate(-cast3d.SEAT, 0, 0)
            there = np.linalg.inv(m.astype(np.float64)) @ (*eye, 1.0)
            reach = (0.10, 0.10, 0.10)[i]
            table.draw_paddle(Moved(r, m), 1, reach, (0.28, 0.21, 0.126)[i], 0.0, 0.0)
            for part, material, at, tint in cast.gentleman.pose(table.knob_at(1, reach), there[:3], 1.0 + i):
                r.draw(part, material, m @ at, tint)
        for part, material, at, tint in self.crew[0][3].cat.pose((-1.09, -art3d.FLOOR, 0.68, 26), (0.2, 0.2, 2.6), 0.6):
            r.draw(part, material, at, tint)
        table = self.crew[1][1]
        for i, hot in enumerate((0.0, 0.5, 1.0, 1.5)):
            at, light = (0.93 + i * 0.09, art3d.BALL, 0.80), art3d.ball_light(hot)
            table.draw_ball(r, at, self.roll.turn, light, 0.8)
            lamps.append(PointLight((at[0], 0.05, at[2] + 0.02), tuple(255 * (c / max(light)) ** (1 / 2.2) for c in light), 0.12, 0.7, soft=0.03, haze=0.0))
        r.lights = lamps
        r._lamps = lamps[1:2]
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)

    # ---------------------------------------------------------------- the scene
    def _camera(self):
        w, h = self.size
        if self.close:
            _scene, at, to, fov = self.close
            if at is None:
                x, z = art3d.on_table(self.game.ball.x, self.game.ball.y)
                at, to = (x + 0.10, 0.34, z + 0.62), (x - 0.03, 0.012, z)
            return Camera(position=at, target=to, fov=fov, near=0.05, far=400.0)
        shake = self.game.shake.offset if not self.args.headless else (0.0, 0.0)
        return art3d.camera(w / h, (shake[0] / art3d.PX, shake[1] / art3d.PX), aside=art3d.ASIDE if self.look.who else 0.0)

    def draw(self):
        if self.line_up:
            self._draw_stage()
            return
        g, r, table = self.game, self.r, self.table
        cam = self._camera()
        far = math.dist(cam.position, cam.target)
        r.shadow_near, r.shadow_distance = max(0.2, far - 3.2), far + 3.4
        r.reflection_plane, r.dust = 0.0, self.look.haze
        b = g.ball
        x, z = art3d.on_table(b.x, b.y)
        hot = art3d.heat(b.speed, rules.BALL_START, rules.BALL_MAX, rules.BALL_HARD_MAX) if g.state == "play" else 0.0
        light = art3d.ball_light(hot)
        lost = max(0.0, abs(x) - art3d.HALF[0])                      # over the edge: it lies in the trough
        at = (x + math.copysign(min(lost, 0.02) * 1.6, x), art3d.BALL - (0.075 if lost > 0 else 0.0), z)
        power = 0.55 if g.state in ("serve", "goal", "done") else 0.85 + 0.35 * hot
        pads = [art3d.on_table(0, y)[1] for y in g.paddle_y]
        r.begin(cam, self.env, time=self.clock)
        table.draw(r)
        self.room.draw(r, self.clock)
        for side in (0, 1):
            table.draw_paddle(r, side, pads[side], g.ph / art3d.PX, g.hit_flash[side], g.pad_squash[side])
        table.draw_ball(r, at, self.roll.turn, light, power)
        table.draw_score(r, g.scores, g.score_pop)
        if g.state == "serve":
            table.draw_serve(r, 0 if g.serve_dir < 0 else 1, self.clock)
        self.cast.draw(r, table, pads, at, self.room.seat_of_the_cat, self.clock)
        self.bits.draw(r)
        blaze = self.blaze
        blaze.clear(self.clock)
        wide = 0.13 + 0.05 * hot
        blaze.halo(at, wide, tuple(c * 0.55 * power for c in light), behind=-wide)          # (before the ball, so that the table doesn't cut it in two)
        if g.state == "play" and len(g.trail) > 2:
            way = np.array([*g.trail, (b.x, b.y)])
            points = np.stack([(way[:, 0] - art3d.MIDDLE[0]) / art3d.PX, np.full(len(way), art3d.BALL), (way[:, 1] - art3d.MIDDLE[1]) / art3d.PX], axis=1)
            k = np.linspace(0, 1, len(points))
            blaze.trail(points, 0.012 + 0.052 * k, np.float32(light)[None] * (k ** 2.2 * (0.9 + 1.3 * hot))[:, None], cam.position)
        r.draw_extra(blaze)
        r.lights = [*table.ball_lamps(at, light, power), *self.room.lights, *self.cast.lights, *self.bits.lamps()][:64]
        r._lamps = [lt for lt in r.lights if getattr(lt, "shadows", False)][:4]
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud:
            self._hud(cam)

    # ---------------------------------------------------------------- the interface, sketched
    def _hud(self, cam):
        from arcadium.engine.canvas import Canvas
        from arcadium.shell import kit

        if not hasattr(self, "_c"):
            self._c = Canvas(self.ctx)
        c, g = self._c, self.game
        w, h = self.size
        u = min(h / 1080, w / 740)
        W, H = w / u, h / u
        c.begin(self.window.screen, self.size, scale=u)
        gold = (*self.look.metal, 210)

        def plate(x, y, wide, high):
            """Black lacquer with a line of the room's metal round it."""
            c.rect(x, y, wide, high, (8, 8, 12, 176), radius=5)
            c.rect(x + 4, y + 4, wide - 8, high - 8, (0, 0, 0, 0), radius=3, border=1.5, border_color=gold)

        half = min(W / 2, 960) - 40
        who = cast3d.WHO[self.look.who].name if self.look.who else "Player 2"
        for side, (x, align, name) in enumerate(((W / 2 - half, "left", YOU if self.look.who else "Player 1"), (W / 2 + half, "right", who))):
            s = 1 if side == 0 else -1
            tone = art3d.GLOW[side]
            plate(x if side == 0 else x - 300, 34, 300, 104)
            c.text(str(g.scores[side]), x + s * 22, 113, 72, tone, weight="bold", align=align)
            c.text(name, x + s * 84, 76, 22, kit.TEXT, weight="semibold", align=align)
            for i in range(rules.WIN_SCORE):                 # a mark for every point of the seven
                c.rect(x + s * (92 + i * 24) - 6, 95, 12, 12, tone if i < g.scores[side] else (255, 255, 255, 60), radius=2, rotation=math.pi / 4)
        mid = art3d.on_screen(cam, w / h, 0.0, 0.0, art3d.HALF[1])[0] * W              # (the table's own middle: it stands a little to the left)
        if g.state == "play" and g.rally >= 3:
            plate(mid - 110, H - 74, 220, 56)
            c.text(f"Rally {g.rally}", mid, H - 42, 24, kit.TEXT, weight="bold", align="center")
            k = max(0.03, 1.0 - g.pressure())
            c.rect(mid - 80, H - 34, 160, 4, (255, 255, 255, 50), radius=2)
            c.rect(mid - 80 * k, H - 34, 160 * k, 4, kit.TEXT, radius=2)
        elif g.state == "serve":
            n = max(1, math.ceil(g.serve_t / (g.serve_len / 3)))
            x, y = art3d.on_screen(cam, w / h, 0.0, 0.0, 0.0)
            c.text(str(n), x * W, y * H - 74, 92, kit.TEXT, weight="bold", align="center")
        elif g.banner:
            x, y = art3d.on_screen(cam, w / h, 0.0, 0.0, 0.0)
            wide = c.measure(g.banner[0], 44, weight="bold") + 90
            plate(x * W - wide / 2, y * H - 46, wide, 92)
            c.text(g.banner[0], x * W, y * H + 15, 44, kit.TEXT, weight="bold", align="center")
        c.end()


if __name__ == "__main__":
    run(Target)

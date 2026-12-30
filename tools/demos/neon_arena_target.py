"""Neon Arena remake: the target picture and the other scenes for the Direction phase (docs/remakes/neon-arena.md).

    python tools/demos/neon_arena_target.py

The game itself, by its own rules, seen in the new way: a net of wires over a yard of old neon signs. Everything is the engine
and everything is made in code: no downloaded assets.

Keys: W A S D move, the mouse aims and its left button fires (or the arrow keys do both), Space or the right button sets off a
smart bomb, 1 to 4 change the quarter, N goes on to the next level, H lets the ship fly itself, R starts again, F1 hides the HUD.
``--look`` picks a scene: hero (default, the target picture), motel, diner, lanes, lucky, bomb (a smart bomb's wave under way) or
wells (three gravity wells at once). ``--look cast`` lines up everything that moves, from close by.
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
from arcadium.engine.groundlight import GroundLight
from arcadium.engine.material import Material
from arcadium.engine.renderer3d import Camera, Renderer3D
from arcadium.engine.wires import WireNet
from arcadium.games.base import by_id
from arcadium.games.neon_arena import art3d, cast3d, net3d, yard3d
from arcadium.games.neon_arena import game as rules

# each scene: the level (which says the quarter, and how many letters are lit), what is on the field (kind, x, y in the game's pixels), where the ship is,
# and how many frames have been played since
SCENES = {
    "hero": dict(level=4, score=68250, ship=(560, 440), aim=0.35, frames=46, seed=11, foes=[
        ("h", 905, 300), ("c", 300, 250), ("c", 380, 210), ("c", 250, 330), ("c", 430, 300), ("c", 720, 560), ("c", 800, 600), ("c", 1010, 540),
        ("w", 180, 520), ("w", 620, 180), ("w", 1130, 420), ("w", 500, 610), ("s", 760, 470), ("s", 1110, 200), ("s", 330, 590),
        ("n", 1020, 620), ("n", 160, 160)], calls=[("c", 700, 150), ("w", 1160, 610)]),
    "motel": dict(level=2, score=9150, ship=(640, 400), aim=2.6, frames=40, seed=3, foes=[
        ("c", 300, 250), ("c", 330, 500), ("c", 240, 420), ("c", 900, 260), ("c", 980, 330), ("w", 800, 560), ("w", 480, 180), ("w", 1080, 560)],
        calls=[("c", 1120, 180), ("c", 160, 600)]),
    "diner": dict(level=8, score=96400, ship=(700, 480), aim=-2.2, frames=40, seed=5, foes=[
        ("s", 420, 260), ("s", 900, 300), ("s", 520, 560), ("w", 200, 200), ("w", 300, 430), ("w", 1080, 480), ("w", 960, 600), ("c", 640, 200),
        ("c", 560, 260), ("c", 1120, 220), ("n", 240, 610)], calls=[("s", 1150, 620), ("c", 760, 140)]),
    "lanes": dict(level=15, score=512300, ship=(480, 380), aim=0.1, frames=44, seed=7, foes=[
        ("n", 900, 200), ("n", 1000, 520), ("n", 640, 620), ("c", 740, 330), ("c", 800, 400), ("c", 760, 460), ("c", 860, 350), ("c", 200, 200),
        ("w", 1140, 330), ("w", 340, 580), ("w", 620, 170), ("s", 260, 480), ("h", 1080, 260)], calls=[("n", 160, 640), ("w", 520, 150)]),
    "lucky": dict(level=19, score=894700, ship=(820, 420), aim=3.0, frames=44, seed=9, foes=[
        ("h", 380, 380), ("s", 600, 240), ("s", 620, 560), ("s", 1080, 260), ("c", 200, 180), ("c", 260, 620), ("c", 700, 160), ("c", 1120, 460), ("c", 1010, 620),
        ("c", 940, 160), ("w", 180, 440), ("w", 1160, 600), ("w", 480, 620), ("w", 520, 160), ("n", 1100, 380)], calls=[("h", 1130, 160), ("c", 800, 640)]),
    "bomb": dict(level=13, score=371950, ship=(640, 390), aim=-0.6, frames=26, bomb=9, seed=13, foes=[
        ("c", 420, 240), ("c", 380, 420), ("c", 460, 520), ("c", 860, 260), ("c", 900, 480), ("c", 820, 560), ("w", 240, 200), ("w", 1060, 200), ("w", 1080, 600),
        ("w", 200, 600), ("s", 640, 200), ("s", 640, 610), ("s", 1140, 400), ("n", 160, 400), ("c", 1180, 180), ("c", 110, 150)]),
    "wells": dict(level=20, score=1204350, ship=(640, 470), aim=-1.0, frames=70, seed=17, foes=[
        ("h", 330, 300), ("h", 930, 260), ("h", 900, 580), ("w", 160, 180), ("w", 520, 200), ("w", 1140, 420), ("c", 640, 180), ("c", 480, 600), ("c", 1100, 160),
        ("s", 200, 540)]),
}
# everything that moves, for "--look cast": (what, name, where along the row behind or before)
CAST = [("ship", "Your ship", -5.2, -1.15), ("c", "Chaser", -2.6, -1.15), ("w", "Wanderer", -0.2, -1.15), ("s", "Splitter", 2.2, -1.15), ("m", "Its three minis", 4.7, -1.15),
        ("gem", "Gems", -5.2, 1.5), ("bolt", "Shots", -3.0, 1.5), ("n", "Snake: hit the head", 0.0, 1.5), ("h", "Gravity well", 4.4, 1.5)]
GLASS = dict(size=(0.7, 1.3), life=(0.35, 0.8))


class Hands:
    """The keyboard and the mouse as the game asks for them, with the pointer where it lies on the net."""

    def __init__(self):
        self.axes, self.touches, self.touches_started = [0.0] * 6, {}, {}
        self.mouse_pos, self.mouse_moved, self.last_device = (0.0, 0.0), False, "keyboard"
        self.down, self.bomb, self.fly = None, False, None
        self.consumed, self.pressed_pad = False, frozenset()                   # there is no gamepad here

    def rumble(self, *_how) -> None:
        """And so there is nothing to shake."""

    def consume(self) -> None:
        """What is pressed at the end of a run is for whoever plays one to its end."""

    def key_held(self, key) -> bool:
        return self.fly is None and self.down is not None and bool(self.down[key])

    def right_axis(self):
        return (0.0, 0.0) if self.fly is None else self.fly

    def mouse_down(self, button) -> bool:
        return self.fly is None and self.down is not None and bool(pygame.mouse.get_pressed()[button - 1])

    def clicked(self, _button) -> bool:
        return False

    def any_pressed(self) -> bool:
        return self.bomb

    def pressed(self, name) -> bool:
        return name == "action" and self.bomb


class Quiet:
    """Stands in for what a run needs of the app and this scene does not: sound, trophies, saves."""

    def __getattr__(self, _name):
        return lambda *a, **k: None


class Sparks:
    """The game's own particles, in 3D: sparks as streaks of light, and splinters of glass from what breaks."""

    def __init__(self, ctx):
        self.rng = np.random.default_rng(5)
        self.sparks, self.glass, self.rings = fx3d.Pool(1400, drag=2.4), fx3d.Pool(260, gravity=5.0, drag=0.8), []
        self.box = mesh.Mesh(ctx, mesh.box())
        self.hoop, self.front = mesh.Mesh(ctx, fx3d.hoop(64, 0.26)), mesh.Mesh(ctx, fx3d.hoop(128, 0.10))
        self.hot = Material("spark", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False)
        self.puff = mesh.Mesh(ctx, mesh.plane(1.0, 1.0, uv_scale=1.0))
        soft = fx3d.soft_disc(ctx)
        self.gas = Material("puff", base_color=(0, 0, 0), base_color_tex=soft, roughness=1.0, alpha_mode="add", emissive=(255, 255, 255), double_sided=True, casts_shadow=False, fog=0.0)
        self.clouds = fx3d.Pool(160, drag=3.0)
        self.wave = Material("wave", base_color=(0, 0, 0), base_color_tex=soft, roughness=1.0, alpha_mode="add", emissive=(255, 255, 255), double_sided=True, casts_shadow=False, fog=0.0)

    def emit(self, x, y, n, color, speed=(60, 200), life=(0.3, 0.6), size=(1.5, 3.0), kind="dot", colors=None, **_kw) -> None:
        rng = self.rng
        wx, wz = net3d.place(x, y)
        if kind == "ring":
            self.rings.append([wx, wz, 0.0, life[1], size[0] / net3d.METRE / 2, cast3d.lin(color, 5.0)])
            return
        n = int(n * 1.6)
        a, up = rng.uniform(0, math.tau, n), rng.uniform(-0.25, 0.7, n)
        v = rng.uniform(*speed, n) / net3d.METRE * 1.35
        vel = np.stack([np.cos(a) * v, up * v * 0.6, np.sin(a) * v], axis=1)
        pick = [cast3d.lin(c) for c in (colors or [color])]
        rgb = np.array([(*(pick[i] * k), 1.0) for i, k in zip(rng.integers(0, len(pick), n), rng.uniform(3.5, 8.0, n), strict=True)])
        self.sparks.spawn(np.tile((wx, cast3d.RIDE, wz), (n, 1)), vel, rng.uniform(*life, n), rng.uniform(0.02, 0.036, n), rgb)
        if n > 12:                                   # something broke: its gas goes up in a cloud, and its glass flies
            k = 7
            a, v = rng.uniform(0, math.tau, k), rng.uniform(0.0, 3.2, k)
            self.clouds.spawn(np.tile((wx, cast3d.RIDE + 0.1, wz), (k, 1)), np.stack([np.cos(a) * v, rng.uniform(0, 0.6, k), np.sin(a) * v], axis=1), rng.uniform(0.35, 0.8, k),
                              rng.uniform(1.0, 1.8, k), (*(pick[0] * 0.42), 1.0), grow=2.4)
            k = min(16, n // 2)
            a, v = rng.uniform(0, math.tau, k), rng.uniform(1.0, 5.0, k)
            self.glass.spawn(np.tile((wx, cast3d.RIDE, wz), (k, 1)), np.stack([np.cos(a) * v, rng.uniform(0.5, 3.0, k), np.sin(a) * v], axis=1),
                             rng.uniform(0.5, 1.1, k), rng.uniform(0.8, 1.7, k), (*(0.25 + pick[0] * 1.6), 1.0), floor=yard3d.FLOOR + 0.03)

    def update(self, dt) -> None:
        self.sparks.update(dt)
        self.glass.update(dt)
        self.clouds.update(dt)
        for r in self.rings:
            r[2] += dt
        self.rings = [r for r in self.rings if r[2] < r[3]]

    def clear(self) -> None:
        pass

    def draw(self, r, ground) -> None:
        p = self.sparks
        i = np.nonzero(p.life > 0)[0]
        if len(i):
            k = (p.life[i] / p.max[i])
            tint = p.color[i].copy()
            tint[:, :3] *= (k ** 0.7)[:, None]
            fast = np.linalg.norm(p.vel[i], axis=1)
            r.draw_instanced(self.box, self.hot, fx3d.streak_matrices(p.pos[i], p.vel[i], 0.05 + fast * 0.045, p.scale[i], (0, 0, 0)), tint)
            ground.add(p.pos[i][::3], tint[::3, :3] * 0.35, 2.0)
        p = self.glass
        i = np.nonzero(p.life > 0)[0]
        if len(i):
            m = fx3d.tumble(p.pos[i], np.stack([p.life[i] * 9 + i, p.life[i] * 7 + i * 2, i * 1.3], axis=1))
            m[:, :3, :3] *= p.scale[i][:, None, None]
            r.draw_instanced(self.shard, self.splinter, m.astype(np.float32), p.color[i])
        p = self.clouds
        i = np.nonzero(p.life > 0)[0]
        if len(i):
            m = np.zeros((len(i), 4, 4), np.float32)
            m[:, 0, 0] = m[:, 2, 2] = p.scale[i]
            m[:, 1, 1] = m[:, 3, 3] = 1.0
            m[:, :3, 3] = p.pos[i]
            tint = p.color[i].copy()
            tint[:, :3] *= (p.life[i] / p.max[i])[:, None] ** 2
            r.draw_instanced(self.puff, self.gas, m, tint)
            ground.add(p.pos[i], tint[:, :3] * 9.0, 4.0)
        for x, z, age, life, size, light in self.rings:
            k = age / life
            r.draw(self.hoop, self.wave, m3.translate(x, cast3d.RIDE - 0.1, z) @ m3.rotate_x(-math.pi / 2) @ m3.scale(0.2 + size * k ** 0.5), tint=(*(light * (1 - k) ** 2), 1.0))


    def blast(self, r, ground, x, y, t: float) -> None:
        """The smart bomb's front, ``t`` (0-1) of its way: exactly as far out as the rules have it."""
        wx, wz = net3d.place(x, y)
        far = rules.BOMB_RADIUS * rules.out_cubic(t) / net3d.METRE
        lie = m3.translate(wx, cast3d.RIDE, wz) @ m3.rotate_x(-math.pi / 2)
        for size, light in ((1.06, cast3d.lin((226, 242, 255), 8.0)), (0.90, cast3d.lin((60, 190, 255), 4.0))):
            r.draw(self.front, self.wave, lie @ m3.scale(far * size), tint=(*(light * (1 - t)), 1.0))
        a = np.arange(40) * math.tau / 40
        ground.add(np.stack([wx + np.cos(a) * far, np.full(40, cast3d.RIDE), wz + np.sin(a) * far], axis=1), cast3d.lin((150, 210, 255), 9.0 * (1 - t)), 4.0)


class Floaters:
    """Points, where they were made. (They are drawn with the interface.)"""

    def __init__(self):
        self.live: list[list] = []

    def add(self, x, y, text, color, size=20, life=0.8, rise=40) -> None:
        self.live.append([x, y, text, color, size, 0.0, life, rise])

    def update(self, dt) -> None:
        for f in self.live:
            f[5] += dt
        self.live = [f for f in self.live if f[5] < f[6]]


class Target(Demo):
    title = "Neon Arena · target scenes"
    help_lines = ("WASD move · mouse aims and fires · Space bomb · H flies itself", "1-4 quarter · N next level · R again · F1 HUD")

    def setup(self):
        ctx = self.ctx
        self.args.headless = bool(self.args.headless)
        look = (getattr(self.args, "look", None) or "hero").lower()
        self.line_up = look == "cast"
        self.frame = Frame(ctx, self.size)
        self.r = r = Renderer3D(ctx, self.size, shadow_size=2048, cascades=2)
        r.ssao_radius, r.ssao_strength, r.shadow_softness = 0.4, 1.2, 1.6
        r.reflection_plane = yard3d.FLOOR
        self.ground = r.ground = GroundLight(ctx, (-26, -18, 52, 32), (512, 320), floor=yard3d.FLOOR)
        self.cast = cast3d.Cast(ctx)
        self.sparks = Sparks(ctx)
        self.sparks.shard, self.sparks.splinter = self.cast.shard, self.cast.splinter
        self.wires = WireNet(ctx, int(net3d.D * net3d.FINE) + 1, int(net3d.W * net3d.FINE) + 1, every=net3d.FINE, strong=5, width=(0.022, 0.032))
        self.yards, self.envs = {}, {}
        self.hands = Hands()
        self.hud = True
        self._open("hero" if self.line_up else look)

    # ---------------------------------------------------------------- a run
    def _run(self):
        """The game's own class, with this scene's picture, net and hands."""
        app = SimpleNamespace(settings=Settings(), audio=Quiet(), input=self.hands, storage=SimpleNamespace(game_data=lambda _i: {}, best=lambda *_a: 402300, mark_dirty=lambda: None,
                              submit=lambda *_a: False), progress=Quiet(), engine=None, gpu=None, starting_daily=None, current_game=None)
        game = rules.NeonArena(app, by_id("neon_arena"), None)
        game.grid, game.particles, game.floaters = net3d.Net(), self.sparks, Floaters()
        return game

    def _place(self, key: str) -> None:
        self.place, self.look = key, art3d.LOOKS[key]
        if key not in self.yards:
            self.yards[key], self.envs[key] = yard3d.Yard(self.ctx, self.look), art3d.environment(self.ctx, self.look)
        self.yard, self.env = self.yards[key], self.envs[key]
        self.frame.post.update(**{**art3d.POST, **self.look.post})
        self.wires.cold, self.wires.hot = art3d.net_colours(self.look)

    def _open(self, key: str) -> None:
        """A scene as it was composed, played on for a moment so that everything is under way."""
        s = self.scene = SCENES[key]
        random.seed(s["seed"])
        key, lit = art3d.quarter(s["level"])
        self._place(key)
        self.game = g = self._run()
        g.started, g.queue, g.play_t = True, [], (s["level"] - 1) * 45.0 + 20
        g.score, g.geom_count, g.best_mult = s["score"], 74, 8
        g.gifts = 90                        # (no more smart bombs or ships)
        g.px, g.py = s["ship"]
        g.aim, g.dir_t, g.invuln = s["aim"], 99.0, 0.0
        for kind, x, y in s["foes"]:
            e = rules.Enemy(kind, x, y)
            g._init_enemy(e)
            e.born = 1.0
            g.enemies.append(e)
        for kind, x, y in s.get("calls", ()):
            full = rules.SPAWN_TIME[kind]
            g.spawns.append([x, y, kind, full * 0.2 + s["frames"] / 60, full + s["frames"] / 60, 0.0])
        self.lit = [1.0 if i < lit else 0.0 for i in range(5)]
        self.clock = 0.0
        self.hands.fly = (math.cos(s["aim"]), math.sin(s["aim"]))
        for i in range(s["frames"]):
            g.invuln = 1.0 if i < s["frames"] - 1 else 0.0
            if s.get("bomb") is not None and i == s["frames"] - s["bomb"]:
                g._bomb()
            a = s["aim"] + 0.5 * math.sin(i / 11)
            self._step(1 / 60, (math.cos(a), math.sin(a)))
        self.hands.fly = None if not self.args.headless else self.hands.fly
        g.dir_t = 1.5

    def _step(self, dt: float, fly=None) -> None:
        g, h = self.game, self.hands
        if fly is not None:
            h.fly = fly
            h.axes[0], h.axes[1] = 0.6 * math.cos(self.clock * 1.7), 0.6 * math.sin(self.clock * 2.3)
        g.update(dt)
        if g.over:
            g._results = None
        h.bomb = False
        self.clock += dt

    def _pilot(self) -> tuple:
        """Points the ship at whatever is nearest."""
        g = self.game
        foes = [e for e in g.enemies if not e.dead]
        if not foes:
            return (1.0, 0.0)
        e = min(foes, key=lambda e: math.hypot(e.x - g.px, e.y - g.py))
        d = math.hypot(e.x - g.px, e.y - g.py) or 1.0
        away = -1.0 if d < 170 else 0.35
        self.hands.axes[0] = away * (e.x - g.px) / d + 0.5 * (640 - g.px) / 600
        self.hands.axes[1] = away * (e.y - g.py) / d + 0.5 * (390 - g.py) / 300
        return ((e.x - g.px) / d, (e.y - g.py) / d)

    def event(self, e):
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 3:
            self.hands.bomb = True
        if e.type != pygame.KEYDOWN:
            return
        if e.key == pygame.K_SPACE:
            self.hands.bomb = True
        elif e.key == pygame.K_h:
            self.auto = not getattr(self, "auto", False)
            self.hands.fly = None
            self.hands.axes[0] = self.hands.axes[1] = 0.0
        elif e.key == pygame.K_n:
            self.game.play_t += 45.0
        elif e.key == pygame.K_r:
            self._open("hero")
        elif pygame.K_1 <= e.key <= pygame.K_4:
            self._place(art3d.QUARTERS[e.key - pygame.K_1])
        elif e.key == pygame.K_F1:
            self.hud = not self.hud

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        if self.args.headless or self.line_up:
            return
        g, h = self.game, self.hands
        w, high = self.size
        h.down = pygame.key.get_pressed()
        at = art3d.aim(art3d.camera(w / high), w / high, self.mouse[0] / w, self.mouse[1] / high)
        h.mouse_moved, h.mouse_pos = at != h.mouse_pos, at
        g.kb_used = g.mouse_seen = True
        level = int(g.level)
        self._step(dt, self._pilot() if getattr(self, "auto", False) else None)
        if g.lives <= 0 and g.dead_t <= 0:
            self._open("hero")
        if int(g.level) != level:                    # another letter lights up, and after five another quarter
            key, _n = art3d.quarter(g.level)
            self._place(key)
        _key, n = art3d.quarter(g.level)
        self.lit = [k + ((1.0 if i < n else 0.0) - k) * min(1.0, dt * 3) for i, k in enumerate(self.lit)]

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', 0)} draws · {s.get('instances', 0)} pieces · {self.ground.count} lights on the floor"]

    # ---------------------------------------------------------------- the scene
    def draw(self):
        if self.line_up:
            return self._draw_line_up()
        w, h = self.size
        g = self.game
        shake = g.shake.offset if not self.args.headless else (0.0, 0.0)
        cam = art3d.camera(w / h, (shake[0] / 40, shake[1] / 40))
        self.cast.pose(g, self.clock)
        self._render(cam, g.border_pulse)
        if self.hud:
            self._hud(cam)

    def _render(self, cam, pulse=0.0):
        r, ground = self.r, self.ground
        net = self.game.grid
        self.wires.set(net.points, net.heat)
        r.shadow_near, r.shadow_distance = math.dist(cam.position, cam.target) - 14.0, math.dist(cam.position, cam.target) + 16.0
        r.begin(cam, self.env, lights=self.yard.lamps(self.lit), fog=art3d.fog(self.look), time=self.clock)
        ground.begin()
        self.yard.shine(ground, self.lit, pulse)
        self.yard.draw(r, self.lit, pulse)
        self.cast.draw(r, ground)
        self.sparks.draw(r, ground)
        g = self.game
        if g.bomb_t >= 0:
            self.sparks.blast(r, ground, g.px, g.py, g.bomb_t / rules.BOMB_TIME)
        r.draw_extra(self.wires)
        ground.render()
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)

    # ---------------------------------------------------------------- the interface, sketched
    def _canvas(self):
        from arcadium.engine.canvas import Canvas
        from arcadium.shell import kit

        if not hasattr(self, "_c"):
            self._c = Canvas(self.ctx)
            self.icons = kit.Icons(self.ctx)
        return self._c, kit

    def _hud(self, cam):
        c, kit = self._canvas()
        g = self.game
        w, h = self.size
        u = h / 1080
        W = w / u
        lime, gold = (190, 255, 104), (255, 210, 104)
        c.begin(self.window.screen, self.size, scale=u)
        half = min(W / 2, 960) - 40
        left, right = W / 2 - half, W / 2 + half
        # left: the score and what it is multiplied by, with the way to the next step
        c.text("SCORE", left, 46, 15, kit.DIM, weight="semibold", tracking=0.14)
        c.text(f"{g.score:,}", left, 104, 62, kit.TEXT, weight="bold")
        x = left
        c.text(f"\u00d7{g.mult}", x, 156, 40, lime, weight="bold", intensity=1.2)
        x += c.measure(f"\u00d7{g.mult}", 40, "bold") + 16
        for i in range(rules.GEOMS_PER_MULT):        # a gem for each one of the ten it takes
            on = i < g.geom_count % rules.GEOMS_PER_MULT
            c.rect(x + 1, 136, 12, 12, lime if on else (255, 255, 255, 44), radius=2, rotation=math.pi / 4)
            x += 20
        # right: which level it is, and what is left
        c.text(self.look.name.upper(), right, 46, 15, kit.DIM, weight="semibold", tracking=0.14, align="right")
        c.text(f"Level {int(g.level)}", right, 92, 40, kit.TEXT, weight="bold", align="right")
        x = right
        for i in range(max(0, g.lives - 1)):
            self._ship_icon(c, x - 13 - i * 34, 142, kit.TEXT)
        x -= max(0, g.lives - 1) * 34 + 14
        for i in range(g.bombs):
            self.icons.draw(c, "bomb", x - 14 - i * 34, 142, 28, gold)
        # points, where they were made: two that would cover each other are one above the other
        taken = []
        for f in reversed(g.floaters.live):
            k = f[5] / f[6]
            sx, sy = art3d.on_screen(cam, w / h, f[0], f[1] - f[7] * k)
            size = max(20, f[4] * 1.3)
            sx, sy, wide = sx * W, sy * 1080, c.measure(f[2], size, "bold") / 2
            for _ in range(8):
                hit = next((t for t in taken if abs(t[0] - sx) < t[2] + wide and abs(t[1] - sy) < (t[3] + size) * 0.5), None)
                if hit is None:
                    break
                sy = hit[1] - (hit[3] + size) * 0.5
            taken.append((sx, sy, wide, size))
            light = kit.mix(f[3][:3], (255, 255, 255), 0.5)
            c.text(f[2], sx, sy, size, (*light[:3], int(255 * (1 - k ** 3))), weight="bold", align="center")
        c.end()

    def _ship_icon(self, c, x, y, color):
        pts = [(x + py * 0.95, y - px * 0.95) for px, py in ((15, 0), (-10, 10), (-5, 0), (-10, -10))]
        for a, b in zip(pts, pts[1:] + pts[:1], strict=True):
            c.line(*a, *b, 2.6, color)

    # ---------------------------------------------------------------- everything that moves, side by side
    def _draw_line_up(self):
        w, h = self.size
        cast, t = self.cast, 1.32
        cast.begin()
        cam = Camera(position=(0, 15.0, 9.2), target=(0, 0.0, 0.25), up=(0, 1, 0), fov=25.0, near=1.0, far=120.0)
        net = self.game.grid = net3d.Net()
        for _ in range(40):
            for what, _n, x, z in CAST:
                px, py = net3d.back(x, z)
                if what == "h":
                    net.well(px, py, -20.0, 130.0)
            net.update(1 / 60)
        for what, _n, x, z in CAST:
            px, py = net3d.back(x, z)
            if what == "ship":
                cast._pose_ship(SimpleNamespace(px=px, py=py, aim=-0.45, pvx=0.0, pvy=0.0, shield=0.0, moving=True), t)
            elif what == "gem":
                cast._pose_gems([[px + i * 30 - 30, py + (i % 2) * 22, 0, 0, 5.0, i * 1.1] for i in range(3)], t)
            elif what == "bolt":
                cast._pose_shots([[px + i * 26, py - i * 12 + s * 8, 1000, -430, 1.0] for i in (-1, 1) for s in (-1, 1)])
            elif what == "m":
                for i in range(3):
                    e = rules.Enemy("s", px + math.cos(i * 2.1) * 24, py + math.sin(i * 2.1) * 22)
                    e.mini, e.r, e.hp, e.born, e.ang = True, 10.0, 1, 1.0, 0.4 + i
                    cast._pose_s(e, t)
            else:
                e = rules.Enemy(what, px, py)
                e.born, e.b, e.ang, e.a = 1.0, 14.0, {"c": -0.5, "w": 0.3, "s": 0.25, "n": -0.2, "h": 0.0}[what], 0.0
                if what == "n":
                    e.segs = [[px - 14 * (i + 1), py + 10 * math.sin(i * 0.7)] for i in range(8)]
                    e.x += 4
                if what == "h":
                    e.hp = 10
                getattr(cast, "_pose_" + what)(e, t)
        self.sparks.sparks.life[:] = self.sparks.glass.life[:] = self.sparks.clouds.life[:] = 0
        self.sparks.rings = []
        self._render(cam)
        c, kit = self._canvas()
        u = h / 1080
        c.begin(self.window.screen, self.size, scale=u)
        vp = cam.projection(w / h) @ cam.view()
        for _what, name, x, z in CAST:
            q = vp @ [x, 0.0, z + 1.0, 1.0]
            sx, sy = (q[0] / q[3] * 0.5 + 0.5) * w / u, (0.5 - q[1] / q[3] * 0.5) * 1080
            tw = c.measure(name, 21, "semibold") + 28
            c.rect(sx - tw / 2, sy, tw, 38, (12, 14, 24, 220), radius=19)
            c.text(name, sx, sy + 19, 21, kit.TEXT, weight="semibold", align="center", anchor="middle")
        c.end()


class Settings(dict):
    """The game's settings as they come."""

    shake = 1.0

    def __missing__(self, key):
        return {"particles": 1.0, "reduced_motion": False}.get(key, 1.0)


if __name__ == "__main__":
    run(Target)

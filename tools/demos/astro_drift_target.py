"""Astro Drift remake: the target picture and the other scenes for the Direction phase (docs/remakes/astro-drift.md).

    python tools/demos/astro_drift_target.py

The game itself, by its own rules, seen in the new way: real rocks in one hard sun, over a world of its own colour. Everything is
the engine and everything is made in code: no downloaded assets.

Keys: A D (or left and right) turn, W (or up) thrusts, S (or down) brakes, Space fires, X jumps; or the mouse: the ship turns to the
pointer, the left button thrusts and fires, the right one only fires. 1 to 5 change the place, N goes on to the next wave, H lets
the ship fly itself, R starts again, F1 hides the HUD. ``--look`` picks a scene: hero (default, the target picture), thaw, forge,
reef, home (Zen, a minute in), dawn (Zen, just begun), edge (what is about to come round) or crowd (a late wave). ``--look cast``
lines up everything that moves, from close by.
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
from arcadium.engine.environment import _float_texture
from arcadium.engine.material import Material
from arcadium.engine.renderer3d import Camera, PointLight, Renderer3D
from arcadium.games.astro_drift import art3d, cast3d, field3d, rocks3d, shapes, sky3d
from arcadium.games.astro_drift import game as rules
from arcadium.games.base import by_id

# each scene: the wave (which says the place), the rocks (size, x, y, direction in degrees, speed), where the ship is and how it flies, the saucers (large?, x, y),
# which rocks are shot and how many frames before the picture is taken, and how many frames are played first
SCENES = {
    "hero": dict(wave=2, score=4260, ship=(560, 420, -0.42, 150), seed=11, frames=44, saucers=[(True, 1010, 170)], rocks=[
        (0, 190, 200, 20, 40), (0, 402, 610, 200, 50), (0, 860, 356, 100, 30), (0, 1190, 520, 160, 46), (1, 610, 150, 330, 90), (1, 300, 400, 80, 80), (1, 1080, 330, 200, 80),
        (2, 720, 560, 40, 150), (2, 460, 250, 120, 140), (2, 960, 610, 250, 140), (0, 700, 716, 350, 40)], hits=[(2, 9)], shots=3),
    "thaw": dict(wave=5, score=17850, ship=(720, 430, 2.6, 120), seed=5, frames=40, saucers=[(False, 280, 200)], rocks=[
        (0, 400, 300, 40, 46), (0, 1010, 250, 160, 40), (0, 880, 620, 250, 50), (0, 170, 560, 10, 40), (1, 560, 170, 80, 90), (1, 1130, 470, 220, 90), (1, 520, 560, 300, 80),
        (2, 300, 420, 200, 150), (2, 760, 210, 90, 140), (2, 1190, 640, 180, 150), (0, 1262, 130, 200, 40)], hits=[(0, 7)], shots=3),
    "forge": dict(wave=8, score=41200, ship=(480, 470, -0.8, 200), seed=7, frames=42, saucers=[(True, 1040, 560)], rocks=[
        (0, 250, 220, 30, 50), (0, 690, 230, 140, 50), (0, 960, 330, 210, 40), (1, 380, 640, 300, 90), (1, 820, 520, 120, 100), (1, 1180, 200, 60, 80), (1, 160, 440, 20, 90),
        (2, 560, 330, 200, 150), (2, 640, 620, 330, 160), (2, 1100, 420, 170, 160), (0, 1210, 690, 200, 40), (2, 420, 130, 40, 150)], hits=[(1, 8)], shots=3),
    "reef": dict(wave=11, score=76350, ship=(700, 330, 2.9, 170), seed=9, frames=42, saucers=[(False, 1060, 500)], rocks=[
        (0, 300, 330, 40, 50), (0, 520, 590, 280, 50), (0, 960, 180, 170, 50), (0, 1180, 380, 190, 40), (1, 190, 560, 30, 90), (1, 560, 170, 100, 90), (1, 860, 620, 220, 100),
        (2, 420, 210, 60, 160), (2, 760, 500, 320, 170), (2, 1090, 660, 200, 160), (2, 130, 160, 10, 150), (1, 700, 4, 90, 80)], hits=[(0, 8)], shots=3),
    "home": dict(wave=4, zen=100.0, score=8640, ship=(610, 400, -0.35, 130), seed=13, frames=42, saucers=[], rocks=[
        (0, 230, 250, 20, 40), (0, 880, 300, 150, 40), (0, 460, 610, 300, 40), (1, 1100, 560, 200, 80), (1, 360, 430, 60, 80), (1, 700, 160, 100, 80), (2, 560, 270, 40, 140),
        (2, 980, 480, 210, 140), (2, 800, 610, 330, 140), (0, 1240, 150, 180, 40)], hits=[(1, 8)], shots=3),
    "dawn": dict(wave=1, zen=178.0, score=0, ship=(640, 380, -1.4, 0), seed=3, frames=30, saucers=[], rocks=[
        (0, 230, 210, 20, 40), (0, 980, 220, 150, 40), (0, 400, 600, 300, 40), (0, 1100, 590, 200, 40)], hits=[], shots=0),
    "edge": dict(wave=3, score=9900, ship=(1110, 300, 0.1, 260), seed=15, frames=36, saucers=[], rocks=[
        (0, 1272, 170, 0, 60), (0, 640, 8, 270, 60), (1, 20, 420, 180, 90), (0, 300, 700, 90, 50), (1, 1240, 610, 20, 90), (2, 900, 700, 80, 150), (0, 500, 360, 200, 40),
        (1, 860, 420, 100, 80), (2, 10, 250, 170, 150)], hits=[], shots=2),
    "crowd": dict(wave=16, score=128400, ship=(640, 400, 1.2, 60), seed=21, frames=40, saucers=[(True, 220, 160), (False, 1080, 600)], rocks=[
        (i % 3, 90 + (i * 397) % 1120, 60 + (i * 263) % 620, i * 77 % 360, (50, 110, 180)[i % 3]) for i in range(26)
        if math.hypot(90 + (i * 397) % 1120 - 640, 60 + (i * 263) % 620 - 400) > 140], hits=[(0, 9), (4, 15)], shots=3),
}
CAST = [("ship", "Your tug", -5.4, -2.1, 0.8), ("big", "Large saucer: 200", -2.6, -2.1, 0.8), ("small", "Small saucer: 1,000", 0.3, -2.1, 0.8), ("dart", "You fire", 2.9, -2.1, 0.8),
        ("ball", "They fire", 5.2, -2.1, 0.8), (0, "Large: 20", -4.1, 1.15, 1.5), (1, "Medium: 50", 1.05, 1.15, 1.5), (2, "Small: 100", 5.0, 1.15, 1.5)]


class Hands:
    """The keyboard and the mouse as the game asks for them, with the pointer where it lies on the field."""

    def __init__(self):
        self.touches, self.touches_started, self.mouse_pos, self.mouse_moved, self.mouse_pressed = {}, {}, (0.0, 0.0), False, ()
        self.last_device, self.down, self.jump, self.fly = "keyboard", None, False, None

    def _key(self, *keys) -> bool:
        return self.down is not None and any(self.down[k] for k in keys)

    def axis(self):
        if self.fly is not None:
            return self.fly[:2]
        x = self._key(pygame.K_d, pygame.K_RIGHT) - self._key(pygame.K_a, pygame.K_LEFT)
        return float(x), float(self._key(pygame.K_s, pygame.K_DOWN) - self._key(pygame.K_w, pygame.K_UP))

    def held(self, _name) -> bool:
        return self.fly[2] if self.fly is not None else self._key(pygame.K_SPACE)

    def pressed(self, name) -> bool:
        return name == "action2" and self.jump

    def mouse_down(self, button) -> bool:
        return self.fly is None and self.down is not None and bool(pygame.mouse.get_pressed()[button - 1])

    def clicked(self, _button) -> bool:
        return False

    def any_pressed(self) -> bool:
        return self.jump

    def rumble(self, *_a) -> None:
        """There is no gamepad here."""


class Quiet:
    """Stands in for what a run needs of the app and this scene does not: sound, trophies, saves."""

    def __getattr__(self, _name):
        return lambda *a, **k: None


class Settings(dict):
    """The game's settings as they come."""

    shake = 1.0

    def __missing__(self, key):
        return {"particles": 1.0, "reduced_motion": False}.get(key, 1.0)


class Bits:
    """The game's own particles, in 3D: what flies when a rock splits is crust, and splinters of what it had inside."""

    def __init__(self, ctx, cast, look):
        self.rng = np.random.default_rng(4)
        self.crust, self.heart = fx3d.Pool(320, drag=0.7), fx3d.Pool(320, drag=0.7)
        self.sparks, self.dust = fx3d.Pool(500, drag=2.2), fx3d.Pool(120, drag=2.4)
        self.flashes: list = []
        self.cast, self.look = cast, look
        points, tri = mesh.icosphere(1)
        rough = points * (0.72 + 0.5 * self.rng.random((len(points), 1))) * (1.0, 0.72, 0.86)
        flat = rough[tri]
        n = np.cross(flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0])
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        self.chip = mesh.Mesh(ctx, mesh.MeshData(flat.reshape(-1, 3), np.repeat(n, 3, axis=0), flat.reshape(-1, 3)[:, [0, 2]]))
        self.shard = mesh.Mesh(ctx, mesh.MeshData(*_splinter()))
        self.box = mesh.Mesh(ctx, mesh.box())
        self.hot = Material("spark", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False, fog=0.0)
        self.card, self.ring = mesh.Mesh(ctx, sky3d._card()), mesh.Mesh(ctx, fx3d.hoop(96, 0.10).transformed(m3.rotate_x(-math.pi / 2)))
        self.soft = Material("dust", base_color=look.stops[2][1], base_color_tex=fx3d.soft_disc(ctx), roughness=1.0, alpha_mode="blend", double_sided=True, casts_shadow=False, fog=0.0)

    def emit(self, x, y, n, color, speed=(60, 200), life=(0.3, 0.6), size=(1.5, 3.0), kind="dot", colors=None, **_kw) -> None:
        rng = self.rng
        wx, wz = field3d.place(x, y)
        M = field3d.METRE
        if kind == "ring":
            if color in shapes.ROCK_COLORS:
                self._split(wx, wz, shapes.ROCK_COLORS.index(color))
            else:
                self.flashes.append([wx, wz, 0.0, max(life), size[0] / M / 2, art3d.lin(color, 1.0)])
            return
        if color in shapes.ROCK_COLORS or color == rules.FLAME:
            return
        n *= 2
        a, v = rng.uniform(0, math.tau, n), rng.uniform(*speed, n) / M * 1.3
        pick = [art3d.lin(c) for c in (colors or [color])]
        rgb = np.array([(*(pick[i] * k), 1.0) for i, k in zip(rng.integers(0, len(pick), n), rng.uniform(3.0, 7.0, n), strict=True)])
        self.sparks.spawn(np.tile((wx, 0.0, wz), (n, 1)), np.stack([np.cos(a) * v, rng.uniform(-0.3, 0.8, n) * v, np.sin(a) * v], axis=1), rng.uniform(*life, n), rng.uniform(0.02, 0.034, n), rgb)

    def _split(self, x, z, size) -> None:
        rng = self.rng
        r = shapes.ROCK_RADIUS[size] / field3d.METRE
        for pool, n, scale in ((self.crust, (26, 12, 5)[size], (0.035, 0.105)), (self.heart, (14, 20, 16)[size], (0.05, 0.12))):
            a, k = rng.uniform(0, math.tau, n), rng.uniform(0.2, 0.9, n) * r
            v = rng.uniform(0.8, 5.0, n) * (0.7 + 0.5 * size)
            pool.spawn(np.stack([x + np.cos(a) * k, rng.uniform(-0.5, 0.6, n) * r, z + np.sin(a) * k], axis=1), np.stack([np.cos(a) * v, rng.uniform(-1.0, 1.8, n), np.sin(a) * v], axis=1),
                       rng.uniform(0.5, 1.3, n), rng.uniform(*scale, n) * (1.0, 0.8, 0.62)[size], (1, 1, 1, 1))
        n = (9, 5, 2)[size]
        a, v = rng.uniform(0, math.tau, n), rng.uniform(0.3, 1.7, n)
        self.dust.spawn(np.stack([x + np.cos(a) * r * 0.4, np.full(n, 0.1), z + np.sin(a) * r * 0.4], axis=1), np.stack([np.cos(a) * v, rng.uniform(0, 0.5, n), np.sin(a) * v], axis=1),
                        rng.uniform(0.5, 1.0, n), rng.uniform(0.9, 1.5, n) * r, (1, 1, 1, 0.5), grow=1.6)
        self.flashes.append([x, z, 0.0, 0.30, r * 1.7, art3d.lin(self.look.heart[0][1], 1.0)])

    def update(self, dt) -> None:
        for p in (self.crust, self.heart, self.sparks, self.dust):
            p.update(dt)
        for f in self.flashes:
            f[2] += dt
        self.flashes = [f for f in self.flashes if f[2] < f[3]]

    def clear(self) -> None:
        for p in (self.crust, self.heart, self.sparks, self.dust):
            p.clear()
        self.flashes = []

    def lamps(self) -> list:
        return [PointLight((x, 0.5, z), tuple(255 * float(v) ** (1 / 2.2) for v in c), 16.0 * (1 - t / life) ** 2, 5.0, 0.5) for x, z, t, life, _s, c in self.flashes[-8:]]

    def draw(self, r) -> None:
        for p, shape, mat in ((self.crust, self.chip, self.cast.rocks.crust), (self.heart, self.shard, self.cast.rocks.heart)):
            i = p.alive
            if len(i):
                age = p.max[i] - p.life[i]
                m = fx3d.tumble(p.pos[i], np.stack([age * 7 + i, age * 5 + i * 2, i * 1.3], axis=1))
                m[:, :3, :3] *= (p.scale[i] * np.minimum(1.0, p.life[i] / 0.3))[:, None, None]
                r.draw_instanced(shape, mat, m.astype(np.float32), p.color[i])
        p = self.sparks
        i = p.alive
        if len(i):
            k = p.life[i] / p.max[i]
            tint = p.color[i].copy()
            tint[:, :3] *= (k ** 0.8)[:, None]
            r.draw_instanced(self.box, self.hot, fx3d.streak_matrices(p.pos[i], p.vel[i], 0.05 + np.linalg.norm(p.vel[i], axis=1) * 0.05, p.scale[i], (0, 0, 0)).astype(np.float32), tint)
        p = self.dust
        i = p.alive
        if len(i):
            tint = p.color[i].copy()
            tint[:, 3] *= (p.life[i] / p.max[i]) ** 1.3
            r.draw_instanced(self.card, self.soft, sky3d._cards(p.pos[i], p.scale[i]), tint)
        for x, z, t, life, size, light in self.flashes:
            k = t / life
            r.draw(self.ring, self.cast.mats["glow"], m3.translate(x, 0.05, z) @ m3.scale(size * (0.35 + 0.75 * k ** 0.5)), (*(light * 1.6 * (1 - k) ** 2), 1.0))
            if k < 0.4:
                r.draw(self.cast.card, self.cast.mats["glow"], m3.translate(x, 0.4, z) @ m3.scale(size * 3.2), (*(light * 2.2 * (1 - k / 0.4) ** 2), 1.0))


def _splinter() -> tuple:
    """One crystal, broken off: a longish double point."""
    p, n, uv = rocks3d._crystal(np.zeros(3), np.array((1.0, 0.0, 0.0)), 1.5, 0.34, 0.2)
    q, m, tv = rocks3d._crystal(np.zeros(3), np.array((-1.0, 0.0, 0.0)), 0.7, 0.34, 0.2)
    p, n, uv = np.concatenate([p, q]), np.concatenate([n, m]), np.concatenate([uv, tv])
    return p, n, uv, np.arange(len(p), dtype=np.uint32)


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
    title = "Astro Drift · target scenes"
    help_lines = ("A D turn · W thrust · Space fire · X jump · or the mouse · H flies itself", "1-5 place · N next wave · R again · F1 HUD")

    def setup(self):
        look = (getattr(self.args, "look", None) or "hero").lower()
        self.line_up = look == "cast"
        self.frame = Frame(self.ctx, self.size)
        self.r = r = Renderer3D(self.ctx, self.size, shadow_size=2048, cascades=1)
        r.ssao_radius, r.ssao_strength, r.shadow_softness = 0.35, 1.0, 1.2
        self.kept: dict = {}
        self.edge, self.belt, self.heavens = sky3d.Edge(self.ctx), sky3d.Belt(self.ctx), sky3d.Heavens(self.ctx)
        self.hands = Hands()
        self.hud = True
        self._open("hero" if self.line_up else look)

    # ---------------------------------------------------------------- a run
    def _run(self, zen: bool):
        """The game's own class, with this scene's picture and hands."""
        app = SimpleNamespace(settings=Settings(), audio=Quiet(), input=self.hands, storage=SimpleNamespace(game_data=lambda _i: {}, best=lambda *_a: 38460, mark_dirty=lambda: None,
                              submit=lambda *_a: False), progress=Quiet(), engine=None, gpu=None, starting_daily=None, current_game=None)
        return rules.AstroDrift(app, by_id("astro_drift"), "Zen" if zen else "Classic")

    def _place(self, key: str, day: float | None = None) -> None:
        self.place, self.look, self.day = key, art3d.LOOKS[key], day
        which = (key, None if day is None else round(day, 2))
        if which not in self.kept:
            self.kept[which] = art3d.environment(self.ctx, self.look, day), cast3d.Cast(self.ctx, self.look)
        self.env, self.cast = self.kept[which]
        self.belt.wear(self.cast.rocks)
        self.bits = Bits(self.ctx, self.cast, self.look)
        self.frame.post.update(**{**art3d.POST, **self.look.post})
        if hasattr(self, "game"):
            self.game.particles = self.bits

    def _open(self, key: str) -> None:
        """A scene as it was composed, played on for a moment so that everything is under way."""
        s = SCENES[key]
        random.seed(s["seed"])
        zen = s.get("zen")
        self._place(art3d.place_of(s["wave"], zen is not None), None if zen is None else 1 - zen / rules.ZEN_SECONDS)
        self.game = g = self._run(zen is not None)
        g.particles, g.floaters = self.bits, Floaters()
        g.wave, g.score, g.next_life, g.banner_t, g.saucer_t = s["wave"], s["score"], (s["score"] // 10000 + 1) * 10000, 0.0, 9.0
        if zen is not None:
            g.zen_left, g.mult = zen, 2.4 if s["score"] else 1.0
        dice = random.Random(s["seed"])
        g.rocks = [rules.Rock(x, y, math.cos(math.radians(a)) * v, math.sin(math.radians(a)) * v, size, dice) for size, x, y, a, v in s["rocks"]]
        x, y, aim, speed = s["ship"]
        for big, sx, sy in s["saucers"]:
            c = rules.Saucer(big, True, sy)
            c.x, c.shot_t = sx - c.vx * s["frames"] / 60, s["frames"] / 60 - 0.45
            c.turn_t = 9.0
            g.saucers.append(c)
        g.started, g.invuln = True, 0.0
        targets = [(g.rocks[i], s["frames"] - before) for i, before in s["hits"]]
        g.sx, g.sy, g.sang = x - math.cos(aim) * speed * s["frames"] / 60, y - math.sin(aim) * speed * s["frames"] / 60, aim
        self.clock = 0.0
        for i in range(s["frames"]):
            g.sang, g.svx, g.svy = aim, math.cos(aim) * speed, math.sin(aim) * speed
            g.invuln = 1.0 if i < s["frames"] - 1 else 0.0
            left = s["frames"] - i
            if left <= 26 and s["shots"] and (left - 3) % 8 == 0 and left > 2:
                g.fire_cd = 0.0
                self._step(1 / 60, (0.0, -1.0 if speed else 0.0, True))
            else:
                g.fire_cd = 1.0
                self._step(1 / 60, (0.0, -1.0 if speed else 0.0, False))
            for rock, when in targets:
                if i == when and rock in g.rocks:
                    g._break_rock(rock, math.cos(aim), math.sin(aim), True)
        self.hands.fly = self.hands.fly if self.args.headless else None

    def _step(self, dt: float, fly=None) -> None:
        self.hands.fly = fly
        self.game.update(dt)
        self.cast.flight.update(self.game, dt)       # (its engine burns, and it leans into its turns)
        self.bits.update(dt)
        self.hands.jump = False
        self.clock += dt

    def _pilot(self) -> tuple:
        """Turns the ship to whatever is nearest, keeps its distance, and fires."""
        g = self.game
        foes = [*g.saucers, *g.rocks]
        if not foes or not g.alive:
            return 0.0, 0.0, False
        def way(o):
            return shapes.wrapped_delta(g.sx, o.x, 1280), shapes.wrapped_delta(g.sy, o.y, 720)
        o = min(foes, key=lambda o: math.hypot(*way(o)) - o.r)
        dx, dy = way(o)
        far = math.hypot(dx, dy)
        lead = far / 800
        turn = (math.atan2(dy + (o.vy - g.svy * 0.4) * lead, dx + (o.vx - g.svx * 0.4) * lead) - g.sang + math.pi) % math.tau - math.pi
        return (math.copysign(1.0, turn) if abs(turn) > 0.05 else 0.0), (-1.0 if far > 330 and abs(turn) < 0.3 else 1.0 if far < 200 else 0.0), abs(turn) < 0.16

    def event(self, e):
        if e.type == pygame.MOUSEMOTION:
            self.hands.last_device = "mouse"
        if e.type != pygame.KEYDOWN:
            return
        g = self.game
        if e.key != pygame.K_F1:
            self.hands.last_device = "keyboard"
        if e.key == pygame.K_x:
            self.hands.jump = True
        elif e.key == pygame.K_h:
            self.auto = not getattr(self, "auto", False)
        elif e.key == pygame.K_n:
            g._spawn_wave(g.wave + 1)
            self._place(art3d.place_of(g.wave, g.zen), self.day)
        elif e.key == pygame.K_r:
            self._open("hero")
        elif pygame.K_1 <= e.key <= pygame.K_5:
            key = (*art3d.PLACES, "home")[e.key - pygame.K_1]
            self._place(key, 0.45 if key == "home" else None)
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
        wave = g.wave
        self._step(dt, self._pilot() if getattr(self, "auto", False) else None)
        if g.over:
            self._open("hero")
        elif g.wave != wave and art3d.place_of(g.wave, g.zen) != art3d.place_of(wave, g.zen):
            self._place(art3d.place_of(g.wave, g.zen))

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', 0)} draws · {s.get('instances', 0)} pieces"]

    # ---------------------------------------------------------------- the scene
    def draw(self):
        if self.line_up:
            return self._draw_line_up()
        w, h = self.size
        g = self.game
        shake = g.shake.offset if not self.args.headless else (0.0, 0.0)
        cam = art3d.camera(w / h, (shake[0] / 40, shake[1] / 40))
        view = art3d.window(cam, w / h)
        r = self.r
        far = math.dist(cam.position, cam.target)
        r.shadow_near, r.shadow_distance = far - 12.0, far + 12.0
        self.cast.lights = []
        heavens = self.heavens
        heavens.make(self.place, h)
        heavens.blaze.clear(self.clock)
        r.begin(cam, self.env, time=self.clock)
        self.frame.post["glare"] = heavens.show(r, self.place, cam, w / h, self.clock)
        self.belt.draw(r, w / h, self.clock, heavens.sky(self.place).place.gas.slope)
        self.edge.draw(r, self.look, self.cast.everything(g))
        self.cast.draw(r, g, view, self.clock, heavens.blaze)
        self.bits.draw(r)
        r.draw_extra(heavens.blaze)
        r.lights = (self.cast.lights + self.bits.lamps())[:64]
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud:
            self._hud(cam)

    # ---------------------------------------------------------------- the interface, sketched
    def _canvas(self):
        from arcadium.engine.canvas import Canvas
        from arcadium.shell import kit

        if not hasattr(self, "_c"):
            self._c = Canvas(self.ctx)
        return self._c, kit

    def _hud(self, cam):
        c, kit = self._canvas()
        g = self.game
        w, h = self.size
        u = h / 1080
        W = w / u
        c.begin(self.window.screen, self.size, scale=u)
        half = min(W / 2, 960) - 40
        left, right = W / 2 - half, W / 2 + half
        accent = self.look.lane
        c.text("SCORE", left, 46, 15, kit.DIM, weight="semibold", tracking=0.14)
        c.text(f"{g.score:,}", left, 102, 58, kit.TEXT, weight="bold")
        if g.zen:
            c.text(f"\u00d7{g.mult:.1f}", left, 150, 34, accent, weight="bold")
        else:
            for i in range(max(0, g.lives - 1)):
                self._ship_icon(c, left + 13 + i * 36, 142, kit.TEXT)
        c.text(self.look.name.upper(), right, 46, 15, kit.DIM, weight="semibold", tracking=0.14, align="right")
        if g.zen:
            c.text(f"{int(g.zen_left) // 60}:{int(g.zen_left) % 60:02d}", right, 92, 40, kit.TEXT, weight="bold", align="right")
        else:
            c.text(f"Wave {g.wave}", right, 92, 40, kit.TEXT, weight="bold", align="right")
        for i in range(0 if g.zen else 3):           # which of the place's three waves this is
            on = i <= (g.wave - 1) % art3d.STAY
            c.rect(right - 13 - (2 - i) * 22, 122, 13, 13, accent if on else (255, 255, 255, 46), radius=6.5)
        taken = []
        for f in reversed(g.floaters.live):
            k = f[5] / f[6]
            sx, sy = art3d.on_screen(cam, w / h, f[0], f[1] - 26 - f[7] * k)      # (clear of what it is about)
            size = max(22, f[4] * 1.5)
            sx, sy, wide = sx * W, sy * 1080, c.measure(f[2], size, "bold") / 2
            for _ in range(8):                       # (two that would cover each other are one above the other)
                hit = next((t for t in taken if abs(t[0] - sx) < t[2] + wide and abs(t[1] - sy) < (t[3] + size) * 0.5), None)
                if hit is None:
                    break
                sy = hit[1] - (hit[3] + size) * 0.5
            taken.append((sx, sy, wide, size))
            c.text(f[2], sx, sy, size, (255, 250, 238, int(255 * (1 - k ** 3))), weight="bold", align="center")
        c.end()

    def _ship_icon(self, c, x, y, color):
        pts = [(x + py * 0.95, y - px * 0.95) for px, py in ((15, 0), (-10, 10), (-5, 0), (-10, -10))]
        for a, b in zip(pts, pts[1:] + pts[:1], strict=True):
            c.line(*a, *b, 2.6, color)

    # ---------------------------------------------------------------- everything that moves, side by side
    def _draw_line_up(self):
        w, h = self.size
        cam = Camera(position=(0, 19.4, 8.6), target=(0, 0.0, 0.25), up=(0, 1, 0), fov=22.0, near=4.0, far=60.0)
        rnd = random.Random(4)
        rocks, saucers, ship = [], [], None
        for what, _n, x, z, _low in CAST:
            px, py = field3d.back(x, z)
            if what == "ship":
                ship = (px, py)
            elif what in ("big", "small"):
                s = rules.Saucer(what == "big", True, py)
                s.x, s.vy, s.t = px, 60.0, 1.0
                saucers.append(s)
            elif isinstance(what, int):
                n = (2, 3, 3)[what]
                for i in range(n):
                    k = rules.Rock(px + (i - (n - 1) / 2) * (112, 64, 40)[what], py - 8, 0, 0, what, rnd)
                    k.ang = i * 1.9 + what
                    rocks.append(k)
        at = {what: field3d.back(x, z) for what, _n, x, z, _low in CAST}
        darts = [[at["dart"][0] + i * 30, at["dart"][1] - i * 12, 800, -320, 1.0] for i in (-1, 1)]
        balls = [[at["ball"][0] + i * 30, at["ball"][1] - i * 8, 300, -80, 1.0] for i in (-1, 1)]
        g = SimpleNamespace(rocks=rocks, saucers=saucers, bullets=darts, ebullets=balls, alive=True, sx=ship[0], sy=ship[1], sang=-0.35, invuln=0.0, thrusting=True)
        r = self.r
        r.shadow_near, r.shadow_distance = 12.0, 30.0
        if not hasattr(self, "wall"):                # a dusky wall behind them, to be seen against
            y = np.linspace(-1, 1, 64, dtype=np.float32)[:, None, None]
            wall = np.ones((64, 128, 4), np.float32)
            wall[..., :3] = np.float32((0.030, 0.036, 0.060)) * (0.75 - 0.35 * y)
            self.wall = _float_texture(self.ctx, (128, 64), wall)
            self.wall.build_mipmaps()
            self.env.background = self.wall
        blaze = self.heavens.blaze
        blaze.clear(0.3)
        r.begin(cam, self.env, time=0.3)
        self.cast.flight.flame = 1.0
        self.cast.draw(r, g, (0, 0, 1280, 720), 0.3, blaze)
        r.draw_extra(blaze)
        r.lights = self.cast.lights
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        c, kit = self._canvas()
        u = h / 1080
        c.begin(self.window.screen, self.size, scale=u)
        vp = cam.projection(w / h) @ cam.view()
        for _what, name, x, z, low in CAST:
            q = vp @ [x, 0.0, z + low, 1.0]
            sx, sy = (q[0] / q[3] * 0.5 + 0.5) * w / u, (0.5 - q[1] / q[3] * 0.5) * 1080
            tw = c.measure(name, 21, "semibold") + 28
            c.rect(sx - tw / 2, sy, tw, 38, (22, 24, 34, 230), radius=19)
            c.text(name, sx, sy + 19, 21, kit.TEXT, weight="semibold", align="center", anchor="middle")
        c.end()


if __name__ == "__main__":
    run(Target)

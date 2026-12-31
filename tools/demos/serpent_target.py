"""Serpent remake: the target picture and the other scenes for the Direction phase (docs/remakes/serpent.md).

    python tools/demos/serpent_target.py

The game itself, by its own rules: a serpent that nobody has ever seen comes out in a botanical garden's glasshouse, after the last visitor
has gone. Everything is the engine and everything is made in code: no downloaded assets.

Keys: the arrows steer. 1 to 3 change the house (and the mode: Classic, Wrap, Maze), H lets the serpent find its own way, R starts again, F1
hides the interface. ``--look`` picks a scene: palm (default, the target picture), lily, night, shift (new pots come up out of the floor), long
(an old serpent), close and closenight (from nearby), swim (under the rope), fruit (everything that it eats) or coats (all three serpents).
"""

from __future__ import annotations

import math
import random
from collections import deque
from types import SimpleNamespace

import pygame
from blockfall_target import Hands, Quiet, Settings
from common import Demo, run

from arcadium.engine import Frame
from arcadium.engine.groundlight import GroundLight
from arcadium.engine.renderer3d import Camera, Renderer3D
from arcadium.games.base import by_id
from arcadium.games.serpent import art3d, effects3d, fruit3d, hud3d, view3d
from arcadium.games.serpent import game as rules
from arcadium.games.serpent.layouts import COLS, LAYOUTS, ROWS

MODES = {"palm": "Classic", "lily": "Wrap", "night": "Maze"}


def way(start, *legs) -> list:
    """Cells from the head on: (how many, which way) for each leg of it."""
    out = [start]
    for n, (dx, dy) in legs:
        out += [(out[-1][0] + dx * i, out[-1][1] + dy * i) for i in range(1, n + 1)]
    return out


L, R, U, D = (-1, 0), (1, 0), (0, -1), (0, 1)
# each scene: the house, how the serpent lies from its head on, what lies about, and the numbers
SCENES = {
    "palm": dict(house="palm", body=way((18, 6), (4, L), (4, D), (6, L), (6, U), (5, L), (4, D), (2, R)), items=(("apple", (22, 6)), ("gold", (17, 13))), score=1240, eaten=24, streak=4, kinds=0),
    "lily": dict(house="lily", body=way((3, 8), (4, L), (3, L), (3, D), (9, L), (3, U), (4, L)), items=(("apple", (8, 8)), ("slow", (20, 3))), score=860, eaten=17, streak=2, kinds=3),
    "night": dict(house="night", body=way((16, 8), (5, L), (3, D), (5, L), (4, U), (3, L)), items=(("apple", (20, 8)), ("gold", (23, 12))), score=1530, eaten=26, streak=3, kinds=1, stage=1),
    "shift": dict(house="night", body=way((14, 9), (6, L), (2, U), (6, R), (2, U), (3, R)), items=(("apple", (19, 11)),), score=640, eaten=15, streak=1, kinds=3, stage=1, rising=0.45),
    "long": dict(house="palm", body=way((15, 9), (3, L), (5, U), (7, R), (11, D), (13, L), (12, U), (3, L), (13, D), (4, R)), items=(("apple", (15, 13)), ("slow", (24, 4))), score=6480, eaten=71, streak=5, kinds=2),
}
SCENES["swim"], SCENES["close"], SCENES["closenight"] = SCENES["lily"], SCENES["palm"], SCENES["night"]


class Target(Demo):
    title = "Serpent · target scenes"
    help_lines = ("arrows steer", "1-3 house · H finds its own way · R again · F1 interface")

    def setup(self):
        look = (getattr(self.args, "look", None) or "palm").lower()
        self.frame = Frame(self.ctx, self.size)
        self.r = r = Renderer3D(self.ctx, self.size, shadow_size=2048, cascades=1)
        r.ssao_radius, r.ssao_strength, r.shadow_softness = 0.12, 1.2, 1.2
        self.ground, self.bits = GroundLight(self.ctx, view3d.AREA, (512, 384)), effects3d.Bits(self.ctx)
        self.ground.wrap = 0.6
        self.kept: dict = {}
        self.hands, self.look = Hands(), look
        self.hud, self.auto, self.clock = look not in ("close", "closenight", "swim", "fruit", "coats"), False, 4.0
        self._open(SCENES[look] if look in SCENES else SCENES["palm"])

    # ---------------------------------------------------------------- a run
    def _house(self, house: str) -> None:
        if house not in self.kept:
            self.kept[house] = view3d.Place(self.ctx, house), art3d.environment(self.ctx, house)
        self.key, self.style = house, art3d.LOOKS[house]
        self.place, self.env = self.kept[house]

    def _enter(self, house: str) -> None:
        self._house(house)
        app = SimpleNamespace(settings=Settings(), audio=Quiet(), input=self.hands, storage=SimpleNamespace(game_data=lambda _i: {}, best=lambda *_a: 0, mark_dirty=lambda: None, submit=lambda *_a: False),
                              progress=Quiet(), engine=None, gpu=None, starting_daily=None, current_game=None)
        self.game = g = rules.Serpent(app, by_id("serpent"), MODES[house])
        self.sight, self.words = view3d.Sight(house, seed=5), None

        def tell(kind, **kw):
            self.sight.event(kind, **kw)
            if self.words is not None:
                self.words.event(kind, **kw)
        g._tell = tell

    def _open(self, s: dict) -> None:
        random.seed(5)
        self._enter(s["house"])
        g = self.game
        g.body = [(x % COLS, y % ROWS) for x, y in s["body"]]
        g.dir = (s["body"][0][0] - s["body"][1][0], s["body"][0][1] - s["body"][1][1])
        g.h_old, g.t_old = g.body[1], g.body[-1]
        g.started, g.acc = True, 0.42 * g.interval()
        g.head_angle = math.atan2(g.dir[1], g.dir[0])
        g.items = [rules.Item(k, c, {"gold": rules.GOLD_TTL, "slow": rules.SLOW_TTL}.get(k)) for k, c in s["items"]]
        for it in g.items:
            it.age = 2.6
        g.score, g.eaten, g.streak, g.streak_t, g.speed_level = s["score"], s["eaten"], s["streak"], 2.7, 1 + s["eaten"] // 4
        self.sight.kinds = {id(it): fruit3d.KINDS[s["kinds"]] for it in g.items if it.kind == rules.APPLE}
        g.steps, g.goes = 20 + s["eaten"], False
        self.sight.eaten = [g.steps - 5]
        g.tongue_t = -0.25                               # (its tongue is out)
        if "stage" in s:
            g.obstacles = LAYOUTS[s["stage"]] - set(g.body) - {it.pos for it in g.items}
        if "rising" in s:
            g.incoming, g.incoming_t = LAYOUTS[s["stage"] + 1] - set(g.body) - {it.pos for it in g.items}, rules.WARN_TIME * (1 - s["rising"])

    def _find(self) -> None:
        """The serpent finds its own way: the shortest one to a fruit, or else wherever there is room."""
        g = self.game
        if g.queue or not g.items:
            return
        wall = set(g.body[:-1]) | set(g.obstacles) | set(g.incoming or ())
        head, goals = g.body[0], {it.pos for it in g.items}

        def beside(c):
            for d in (g.dir, (g.dir[1], g.dir[0]), (-g.dir[1], -g.dir[0]), (-g.dir[0], -g.dir[1])):
                x, y = c[0] + d[0], c[1] + d[1]
                if g.wrap:
                    x, y = x % COLS, y % ROWS
                if 0 <= x < COLS and 0 <= y < ROWS and (x, y) not in wall:
                    yield d, (x, y)
        seen, todo = {head: None}, deque([head])
        while todo:
            c = todo.popleft()
            if c in goals:
                while seen[c] and seen[c][1] != head:
                    c = seen[c][1]
                if seen[c] and seen[c][0] != g.dir:
                    g._queue_dir(seen[c][0])
                return
            for d, n in beside(c):
                if n not in seen:
                    seen[n] = d, c
                    todo.append(n)
        free = [d for d, _c in beside(head)]
        if free and g.dir not in free:
            g._queue_dir(free[0])

    def event(self, e):
        if e.type == pygame.KEYUP:
            self.hands.down.discard(e.key)
        if e.type != pygame.KEYDOWN:
            return
        self.hands.now.add(e.key)
        self.hands.down.add(e.key)
        if e.key == pygame.K_h:
            self.auto = not self.auto
        elif e.key == pygame.K_r:
            self._enter(self.key)
        elif pygame.K_1 <= e.key <= pygame.K_3:
            self._enter(art3d.HOUSES[e.key - pygame.K_1])
        elif e.key == pygame.K_F1:
            self.hud = not self.hud

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        if self.args.headless:
            return
        g = self.game
        if self.auto and g.started:
            self._find()
        g.update(dt)
        self.sight.step(g, dt)
        self.hands.now.clear()
        self.clock += dt * (1.0 - 0.55 * self.sight.slow)
        if g.over and self.sight.dead > 2.0:
            self._enter(self.key)

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', 0)} draws · {s.get('instances', 0)} pieces"]

    # ---------------------------------------------------------------- the picture
    def _camera(self):
        w, h = self.size
        r = self.r
        r.shadow_near, r.shadow_distance = 5.0, 30.0
        if self.look in SCENES and self.look not in ("close", "closenight", "swim"):
            return art3d.camera(w / h, (0.10 * math.sin(self.clock * 0.21), 0.05 * math.sin(self.clock * 0.17)) if not self.args.headless else (0.0, 0.0))
        r.shadow_near, r.shadow_distance = 0.4, 12.0
        if self.look == "swim":
            return Camera(position=(-1.55, 0.92, 1.45), target=(-2.95, 0.0, -0.10), fov=40, near=0.05, far=60.0)
        if self.look == "closenight":
            return Camera(position=(1.75, 0.72, 1.05), target=(0.55, 0.05, -0.25), fov=40, near=0.05, far=60.0)
        if self.look == "close":
            return Camera(position=(2.35, 0.62, 0.42), target=(1.12, 0.06, -0.62), fov=38, near=0.05, far=60.0)
        if self.look == "fruit":
            return Camera(position=(0.0, 1.02, 1.02), target=(0.0, 0.055, 0.0), fov=2 * math.degrees(math.atan(0.88 / (w / h) / 1.40)), near=0.05, far=60.0)
        return Camera(position=(0.0, 2.05, 1.60), target=(0.0, 0.0, 0.02), fov=2 * math.degrees(math.atan(1.30 / (w / h) / 2.55)), near=0.05, far=60.0)

    def draw(self):
        r, cam = self.r, self._camera()
        self.frame.post.update(**view3d.post(self.style, self.sight.slow))
        if self.look in ("fruit", "coats"):
            r.reflection_plane, r.beams, r.wind, r.back_light, r.ground = 0.0, self.style.beams, (0.0, 0.0), None, None
            r.begin(cam, self.env, time=self.clock)
            self.place.house.draw(r, self.clock)
            self._line_up_fruit() if self.look == "fruit" else self._line_up_coats()
        else:
            view3d.compose(r, self.place, self.env, self.ground, self.bits, self.game, self.sight, cam, self.clock)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud:
            self._hud(cam)

    def _line_up_fruit(self) -> None:
        for i, kind in enumerate((*fruit3d.KINDS, "gold", "slow")):
            self.place.fruit.draw(self.r, kind, (i - 2.5) * 0.27, 0.0, 0.5 if kind == "gold" else 0.0)

    def _line_up_coats(self) -> None:
        for i, house in enumerate(art3d.HOUSES):
            if house not in self.kept:
                self._house(house)
            snake = self.kept[house][0].serpent
            y = 6.3 + i * 2.1
            snake.pose([(16.9 - k, y) for k in range(9)], 0.0, 7.8, 8 + i, math.pi / 2, out=0.9)
            snake.draw(self.r)
        self._house("palm")

    # ---------------------------------------------------------------- the interface
    def _hud(self, cam) -> None:
        """The game's own, in an interface 1080 pixels tall, as in its window."""
        from arcadium.engine.canvas import Canvas

        w, h = self.size
        ui = SimpleNamespace(game=self.game, look=self.style, calm=False, ui_size=(1080 * w / h, 1080.0))
        ui.screen = lambda col, row, high=0.0: tuple(a * b for a, b in zip(art3d.on_screen(cam, w / h, *(lambda x, z: (x, high, z))(*art3d.at_cell(col, row))), ui.ui_size, strict=True))
        if self.words is None:
            self._c = getattr(self, "_c", None) or Canvas(self.ctx)
            self.words = hud3d.Hud(ui)
        self.words.view = ui

        def begin():
            self._c.begin(self.window.screen, self.size, scale=h / 1080)
            return self._c

        self.words.draw(SimpleNamespace(begin_ui=begin, icons=None), 0.0 if self.args.headless else 1 / 60)


if __name__ == "__main__":
    run(Target)

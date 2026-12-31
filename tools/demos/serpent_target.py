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
from arcadium.engine.renderer3d import Camera, PointLight, Renderer3D
from arcadium.games.base import by_id
from arcadium.games.serpent import art3d, fruit3d, houses3d, serpent3d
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
        self.ground = GroundLight(self.ctx, (-8, -6, 16, 12), (512, 384))
        self.ground.wrap = 0.6
        self.kept: dict = {}
        self.hands, self.look = Hands(), look
        self.hud, self.auto, self.clock = look not in ("close", "closenight", "swim", "fruit", "coats"), False, 4.0
        self._open(SCENES[look] if look in SCENES else SCENES["palm"])

    # ---------------------------------------------------------------- a run
    def _house(self, house: str) -> None:
        if house not in self.kept:
            built = houses3d.House(self.ctx, house)
            self.kept[house] = built, serpent3d.Serpent(self.ctx, art3d.LOOKS[house].coat), fruit3d.Fruit(self.ctx, built.green), art3d.environment(self.ctx, house)
        self.key, self.style = house, art3d.LOOKS[house]
        self.house, self.snake, self.fruit, self.env = self.kept[house]
        self.frame.post.update(**{**art3d.POST, **self.style.post})

    def _enter(self, house: str) -> None:
        self._house(house)
        app = SimpleNamespace(settings=Settings(), audio=Quiet(), input=self.hands, storage=SimpleNamespace(game_data=lambda _i: {}, best=lambda *_a: 0, mark_dirty=lambda: None, submit=lambda *_a: False),
                              progress=Quiet(), engine=None, gpu=None, starting_daily=None, current_game=None)
        self.game = g = rules.Serpent(app, by_id("serpent"), MODES[house])
        self.steps, step = 0, g._step
        self.left, self.goes = deque(maxlen=3), False    # the cells that its tail has left, and whether it is leaving one

        def count():
            tail = g.body[-1]
            step()
            if not g.dying:
                self.steps += 1
                self.goes = g.body[-1] != tail
                if self.goes:
                    self.left.appendleft(tail)
        g._step = count
        self.kinds: dict = {}                            # which fruit lies where: the rules only know that it is one
        self.eaten_at: list = []                         # how many steps ago something was swallowed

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
        self.kinds = {id(it): fruit3d.KINDS[s["kinds"]] for it in g.items if it.kind == rules.APPLE}
        self.steps = 20 + s["eaten"]
        self.eaten_at = [self.steps - 5]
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
        g, was = self.game, self.game.eaten
        if self.auto and g.started:
            self._find()
        g.update(dt)
        if g.eaten != was:
            self.eaten_at.append(self.steps)
        self.hands.now.clear()
        self.clock += dt
        if g.over:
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

    def _gather(self, draw) -> list:
        """What shines: (x, y, z, colour, how strong) each."""
        g, out, r = self.game, [], self.r
        for it in g.items:
            x, z = art3d.at_cell(*it.pos)
            kind = self.kinds.setdefault(id(it), random.choice(self.style.fruit)) if it.kind == rules.APPLE else it.kind
            draw.append((kind, x, z, 0.0 if it.kind == rules.SLOW else self.clock * 0.7 if it.kind == rules.GOLD else 0.4))
            out.append((x, 0.16, z, fruit3d.LIGHT[kind], 0.16 if it.kind == rules.APPLE else 0.24))
        if self.house.pots is not None:
            for spot in self.house.pots.draw(r, g.obstacles) + self.house.lamps:
                out.append((*spot, 0.13))
            if g.incoming:
                k = 1.0 - max(0.0, g.incoming_t) / rules.WARN_TIME
                out += [(*spot[:1], 0.12, *spot[2:], 0.19) for spot in self.house.pots.draw(r, g.incoming - g.obstacles, k)]
        return out

    def draw(self):
        r, g, cam = self.r, self.game, self._camera()
        wet = self.key == "lily"
        r.reflection_plane, r.beams, r.wind = houses3d.LEVEL if wet else 0.0, self.style.beams, (0.6 * math.sin(self.clock * 0.7), 0.4 * math.cos(self.clock * 0.5))
        r.back_light = ((0.5, 0.45, -0.75), art3d.lin((120, 150, 255), 0.7)) if self.key == "night" else None
        night = self.key == "night"
        lamps = [PointLight(p, (90, 255, 240), 0.55, 1.3, soft=0.25, seen=True) for p in self.house.under]
        if night and self.look not in ("fruit", "coats"):
            for it in g.items:
                x, z = art3d.at_cell(*it.pos)
                lamps.append(PointLight((x, 0.42, z + 0.16), fruit3d.LIGHT.get(self.kinds.get(id(it), ""), fruit3d.LIGHT.get(it.kind, (255, 160, 90))), 0.5, 0.9, soft=0.1, seen=True))
        r.begin(cam, self.env, lights=lamps, time=self.clock)
        self.house.draw(r, self.clock)
        if self.look == "fruit":
            self._line_up_fruit()
        elif self.look == "coats":
            self._line_up_coats()
        else:
            fruit: list = []
            glow = self._gather(fruit)
            for kind, x, z, turn in fruit:
                self.fruit.draw(r, kind, x, z, turn, 1.10, -0.02 if wet else 0.0)
            k = min(1.0, g.acc / g.interval()) if g.started and not g.dying else 0.0
            cells, begin, end = serpent3d.lying(g.body, self.left, k, self.goes)
            lumps = [(self.steps + k - n, 0.34) for n in self.eaten_at if self.steps - n < len(g.body)]
            self.snake.pose(cells, begin, end, self.steps, math.pi / 2 - g.head_angle, lumps, 0.9 if self.args.headless else max(0.0, math.sin(self.clock * 2.4)) ** 6, dive=art3d.dive if wet else None)
            self.snake.draw(r)
            self.ground.begin()
            if night:
                for x, y, z, colour, much in glow:
                    self.ground.add([(x, y, z)], art3d.lin(colour, much), 1.5)
            self.ground.render()
        r.ground = self.ground if night else None
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud:
            self._hud(cam)

    def _line_up_fruit(self) -> None:
        for i, kind in enumerate((*fruit3d.KINDS, "gold", "slow")):
            self.fruit.draw(self.r, kind, (i - 2.5) * 0.27, 0.0, 0.5 if kind == "gold" else 0.0)

    def _line_up_coats(self) -> None:
        for i, house in enumerate(art3d.HOUSES):
            if house not in self.kept:
                self._house(house)
            snake = self.kept[house][1]
            y = 6.3 + i * 2.1
            snake.pose([(16.9 - k, y) for k in range(9)], 0.0, 7.8, 8 + i, math.pi / 2, out=0.9)
            snake.draw(self.r)
        self._house("palm")

    # ---------------------------------------------------------------- the interface
    def _hud(self, cam) -> None:
        """Labels of black enamel, as they stand beside the plants in a botanical garden."""
        from arcadium.engine.canvas import Canvas

        c = self._c = getattr(self, "_c", None) or Canvas(self.ctx)
        w, h = self.size
        k = min(h / 1080, w / 1080)
        wide = w / k
        g = self.game
        c.begin(self.window.screen, self.size, scale=k)
        cream, dim, gold = (250, 244, 224), (190, 194, 172), (255, 206, 92)

        def label(x, y, wide_, high):
            c.shadow(x, y, wide_, high, radius=9, blur=18, color=(0, 0, 0, 130), offset=(0, 6))
            c.rect(x, y, wide_, high, (15, 24, 20, 236), radius=9)
            c.rect(x + 5, y + 5, wide_ - 10, high - 10, (0, 0, 0, 0), radius=5, border=1.4, border_color=(*cream, 150))
            for sx in (x + 14, x + wide_ - 14):
                c.circle(sx, y + high / 2, 3.2, (196, 188, 160))
        # where we are
        label(28, 24, 292, 78)
        c.text(self.style.name, 58, 58, 26, cream, weight="bold")
        c.text(f"{g.mode_name} \u00b7 {self.style.hour}", 58, 84, 17, dim)
        # the score, and what the next bite is worth
        mid = wide / 2
        text = f"{g.score:,}"
        sw = max(190, c.measure(text, 48, "bold") + 80)
        label(mid - sw / 2, 20, sw, 86)
        c.text(text, mid, 79, 48, cream, weight="bold", align="center")
        if g.streak > 1:
            bw = 170
            c.rect(mid - bw / 2, 114, bw, 30, (15, 24, 20, 226), radius=15)
            c.text(f"\u00d7{g.streak}", mid - bw / 2 + 16, 135.5, 19, gold, weight="bold")
            c.rect(mid - bw / 2 + 52, 126, bw - 70, 6, (255, 255, 255, 46), radius=3)
            c.rect(mid - bw / 2 + 52, 126, max(6.0, (bw - 70) * g.streak_t / rules.STREAK_WINDOW), 6, gold, radius=3)
        # how long it is, and how fast
        label(wide - 28 - 292, 24, 292, 78)
        for x, name, value in ((wide - 28 - 262, "Length", len(g.body)), (wide - 28 - 172, "Fruit", g.eaten), (wide - 28 - 92, "Speed", g.speed_level)):
            c.text(name, x, 50, 16, dim)
            c.text(str(value), x, 84, 28, cream, weight="bold")
        # what doesn't lie there for long says so
        for it in g.items:
            if it.ttl:
                x, z = art3d.at_cell(*it.pos)
                px, py = art3d.on_screen(cam, w / h, x, 0.09, z - 0.01)
                side = art3d.on_screen(cam, w / h, x + art3d.CELL, 0.09, z - 0.01)[0] - px
                px, py, r, colour = px * wide, py * h / k, 0.74 * side * wide, gold if it.kind == rules.GOLD else (110, 232, 255)
                c.ring(px, py, r, 3.0, (*colour, 60))
                c.arc(px, py, r, 3.6, -math.pi / 2, -math.pi / 2 + math.tau * max(0.0, 1 - it.age / it.ttl), colour)
        if g.incoming:
            c.rect(mid - 130, h / k - 74, 260, 46, (15, 24, 20, 226), radius=23)
            c.text(f"New pots in {max(0.0, g.incoming_t):.1f}", mid, h / k - 44, 22, cream, weight="semibold", align="center")
        c.end()


if __name__ == "__main__":
    run(Target)

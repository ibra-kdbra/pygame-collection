"""Bubble Pop remake: the target picture and the other scenes for the Direction phase (docs/remakes/bubble-pop.md).

    python tools/demos/bubble_pop_target.py

The game itself, by its own rules, in the hot room of an old bathhouse: soap bubbles with flowers in them hang under a marble lintel, and a
brass pipe blows the next one. Everything is the engine and everything is made in code.

Keys: point and click to blow a bubble, or turn the pipe with the arrows and press Space; X swaps it for the next. 1 to 3 change the hour, H
lets the game play by itself and takes it back, R starts again, and F1 hides the HUD. ``--look`` picks a scene: morning (default, the target
picture), evening, night, burst (a cluster that goes), close (the film from near) or hall (nobody is playing).
"""

from __future__ import annotations

import math
import random
from types import SimpleNamespace

import numpy as np
import pygame
from common import Demo, run

from arcadium.engine import Frame
from arcadium.engine.canvas import Canvas
from arcadium.engine.renderer3d import Camera, Renderer3D
from arcadium.games.base import by_id
from arcadium.games.bubble_pop import art3d
from arcadium.games.bubble_pop import game as rules
from arcadium.games.bubble_pop import logic as L

# each scene: the hour, the mode, the board, and where the pipe points
SCENES = {"morning": ("morning", "Arcade", 0, -1.18), "evening": ("evening", "Puzzle", 6, -1.9), "night": ("night", "Arcade", 0, -2.0), "burst": ("morning", "Arcade", 0, -1.40),
          "close": ("morning", "Arcade", 0, -1.3), "hall": ("morning", "Arcade", 0, -1.5)}


class Quiet:
    """Stands in for what a run needs of the app and this scene does not: sound, trophies, saves."""

    def __getattr__(self, _name):
        return lambda *a, **k: None


class Settings(dict):
    shake = 1.0

    def __missing__(self, key):
        return {"particles": 0.0, "reduced_motion": False}.get(key, 1.0)


class Target(Demo):
    title = "Bubble Pop · the bathhouse"
    help_lines = ("Click to blow a bubble, or arrows and Space · X: swap · 1 to 3: the hour", "H: play by itself · R: again · F1: HUD")

    def setup(self):
        self.frame, self.canvas = Frame(self.ctx, self.size), Canvas(self.ctx)
        self.r = r = Renderer3D(self.ctx, self.size, shadow_size=4096, cascades=1)
        r.shadow_distance, r.ssao_radius = 10.5, 0.06
        self.place = art3d.Bathhouse(self.ctx)
        self.skies: dict = {}
        self.hud, self.auto, self.wait, self.turn = True, True, 0.0, 0
        self.open(getattr(self.args, "look", None) or "morning")

    def open(self, name: str) -> None:
        self.scene = name
        hour, mode, board, aim = SCENES[name]
        random.seed(11)
        app = SimpleNamespace(settings=Settings(), audio=Quiet(), input=SimpleNamespace(mouse_pos=(0, 0), last_device="mouse"), progress=Quiet(), engine=None, gpu=None, starting_daily=None, current_game=None,
                              storage=SimpleNamespace(game_data=lambda _i: {}, best=lambda *_a: 0, mark_dirty=lambda: None, submit=lambda *_a: False))
        self.g = g = rules.BubblePop(app, by_id("bubble_pop"), mode)
        g._handle_input = lambda _dt: None             # the scene has its own hands
        g.game_over = lambda *a, **k: self.open(self.scene)
        if mode == "Puzzle":
            g.board_idx = board
            g.start_run()
        self.show(hour)
        g.aim = aim
        if name in ("morning", "burst", "close", "night"):
            self._arrange(name)

    def _arrange(self, name: str) -> None:
        """A board in the middle of a game: all six colours, a few rows deep, with gaps."""
        g, rng = self.g, random.Random(8 if name != "night" else 21)
        g.grid = L.Grid()
        for row in range(7):
            g.grid.ensure(row)
            for c in range(g.grid.cols_in(row)):
                if row > 4 and rng.random() < (0.5 if row == 5 else 0.72):
                    continue
                near = [g.grid.get(rr, cc) for rr, cc in g.grid.neighbors(row, c)]
                near = [b.v for b in near if b is not None and b.v <= 6]
                g.grid.put(row, c, rng.choice(near) if near and rng.random() < 0.52 else rng.randint(1, 6))
        g.grid.put(2, 3, L.STONE)
        g.grid.put(4, 8, L.BOMB)
        for r, c in g.grid.unsupported():
            g.grid.remove(r, c)
        g.cur, g.nxt, g.pts, g.shown_pts, g.level, g.chain = 2, 5, 4280, 4280, 3, 2
        self.going: list = []
        if name == "burst":
            cells = [(rc, g.grid.get(*rc).v) for rc in ((4, 3), (4, 4), (5, 3), (3, 4), (5, 4), (4, 5), (3, 5), (5, 5)) if g.grid.get(*rc)]
            for i, ((r, c), _v) in enumerate(cells):
                self.going.append((2, *g.grid.center(r, c), 0.12 + 0.09 * i))
                g.grid.remove(r, c)
            for i, (r, c) in enumerate(g.grid.unsupported()):
                x, y = g.grid.center(r, c)
                g.falling.append([x, y + 30 + 26 * (i % 4), 0, 0, g.grid.get(r, c).v, 9.0])
                g.grid.remove(r, c)

    def show(self, key: str) -> None:
        self.hour = art3d.HOURS[key]
        if key not in self.skies:
            self.skies[key] = art3d.environment(self.ctx, self.hour)

    def event(self, e):
        g = self.g
        if e.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            x, y = self._under(e.pos)
            dx, dy = x - rules.LAUNCH[0], y - rules.LAUNCH[1]
            if dy < -12:
                g.aim, self.auto = max(-math.pi + rules.MIN_ANGLE, min(-rules.MIN_ANGLE, math.atan2(dy, dx))), False
                if e.type == pygame.MOUSEBUTTONDOWN:
                    g._fire()
        if e.type != pygame.KEYDOWN:
            return
        if e.key in (pygame.K_1, pygame.K_2, pygame.K_3):
            self.show(list(art3d.HOURS)[e.key - pygame.K_1])
        elif e.key in (pygame.K_LEFT, pygame.K_RIGHT):
            g.aim, self.auto = max(-math.pi + rules.MIN_ANGLE, min(-rules.MIN_ANGLE, g.aim + (0.05 if e.key == pygame.K_RIGHT else -0.05))), False
        elif e.key == pygame.K_SPACE:
            g._fire()
        elif e.key == pygame.K_x:
            g._swap()
        elif e.key == pygame.K_h:
            self.auto = not self.auto
        elif e.key == pygame.K_r:
            self.open(self.scene)
        elif e.key == pygame.K_F1:
            self.hud = not self.hud

    def _cam(self) -> Camera:
        t, s = self.time, self.scene
        if s == "close":
            return Camera(position=(-0.16, 1.16, 0.95), target=(-0.06, 1.30, 0.0), fov=28.0, near=0.05, far=60.0)
        if s == "hall":
            return Camera(position=(-0.35, 0.85, 3.3), target=(0.45, 1.05, -3.0), fov=46.0, near=0.1, far=60.0)
        return art3d.camera(self.size[0] / self.size[1], (0.018 * math.sin(t * 0.33), 0.010 * math.sin(t * 0.26)))

    def _under(self, pos) -> tuple[float, float]:
        """The place of the rules' field that is seen under a pixel."""
        cam = self._cam()
        inv = np.linalg.inv(cam.projection(self.size[0] / self.size[1]) @ cam.view())
        a, b = (inv @ np.array((2 * pos[0] / self.size[0] - 1, 1 - 2 * pos[1] / self.size[1], z, 1.0)) for z in (-1.0, 1.0))
        a, b = a / a[3], b / b[3]
        p = a + (b - a) * (-a[2] / (b[2] - a[2]))
        return (p[0] + art3d.HALF) / art3d.S, (art3d.TOP - p[1]) / art3d.S

    def update(self, dt):
        g, dt = self.g, min(dt, 1 / 30)
        if self.args.headless:
            return
        g.update(dt)
        if self.g is g and self.auto and g.shot is None and g.state != "over":
            self.wait += dt
            if self.wait > 0.8:
                self.wait = 0.0
                g.aim = self._best()
                g._fire()

    def _best(self) -> float:
        """Where a bubble like the one in the pipe takes the most with it."""
        g, best = self.g, (-1, -math.pi / 2)
        for i in range(61):
            a = -math.pi + 0.25 + i * (math.pi - 0.5) / 60
            _pts, end = g.grid.trace(rules.LAUNCH[0], rules.LAUNCH[1] - 8, a)
            cell = g.grid.landing_cell(*end)
            if cell is None:
                continue
            b = g.grid.put(*cell, g.cur if g.cur <= 6 else 1)
            n = len(g.grid.cluster(*cell)) + random.random() * 0.5 - cell[0] * 0.05
            g.grid.remove(*cell)
            del b
            best = max(best, (n, a))
        return best[1]

    def pieces(self) -> list:
        g, out = self.g, []
        for r, c, b in g.grid.cells():
            x, y = art3d.at(*g.grid.center(r, c))
            out.append((b.v, x + b.jx * art3d.S, y - (b.jy + g.drop_off) * art3d.S, 0.0, 1.0, r * 1.37 + c * 0.73, 0.0))
        for wait, x, y, v, k in g.pops:
            out.append((v, *art3d.at(x, y), 0.0, 1.0, k * 0.9, max(0.0, min(0.9, 1 - wait / 0.12))))
        for i, (v, x, y, gone) in enumerate(getattr(self, "going", [])):
            out.append((v, *art3d.at(x, y), 0.0, 1.0, i * 0.9, gone))
        for f in g.falling:
            out.append((f[4], *art3d.at(f[0], f[1]), 0.05, 1.0, f[0] * 0.1, 0.0))
        if g.shot is not None:
            x, y, _ = g._shot_position()
            out.append((g.shot["v"], *art3d.at(x, y), 0.0, 1.0, 0.3, 0.0))
        elif self.scene != "hall":
            k = 1 - g.reload / 0.22
            a = g.aim
            out.append((g.cur, art3d.LAUNCH[0] + 0.160 * math.cos(a), art3d.LAUNCH[1] - 0.160 * math.sin(a), 0.0, max(0.05, k), 0.3, 0.0))
        out.append((g.nxt, *art3d.NEXT, 0.0, 0.72, 2.1, 0.0))
        if g.shot is None and self.scene not in ("close", "hall"):                 # and the way the next one would go: a row of small ones
            pts, end = g.grid.trace(rules.LAUNCH[0], rules.LAUNCH[1] - 8, g.aim)
            left = 96.0 - (self.time * 40) % 26
            for a, b in zip(pts, pts[1:], strict=False):
                ln = math.dist(a, b)
                while left < ln:
                    x, y = a[0] + (b[0] - a[0]) * left / ln, a[1] + (b[1] - a[1]) * left / ln
                    out.append((L.RAINBOW, *art3d.at(x, y), 0.0, 0.13, left, 0.0))
                    left += 26
                left -= ln
            cell = g.grid.landing_cell(*end)
            if cell is not None:
                out.append((L.RAINBOW, *art3d.at(*g.grid.center(*cell)), 0.0, 0.96, 1.3, 0.0))
        if self.scene == "hall":
            out = [p for p in out if p[2] > 1.2]
        return out

    def draw(self):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
            self.r.resize(self.size)
        g, hour, cam, r = self.g, self.hour, self._cam(), self.r
        self.place.set_up(r, hour)
        r.begin(cam, self.skies[hour.key], self.place.lights(hour, self.time), art3d.fog(hour), self.time)
        self.place.scene(r, hour, self.time, g.aim, g.recoil, g.grid.ceil * L.DY * art3d.S)
        self.place.bubbles(r, self.pieces(), self.time + 3, hour)
        self.frame.post.update(art3d.POST, exposure=hour.exposure, focus=art3d.focus(cam) if self.scene != "close" else None)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud and self.scene not in ("close", "hall"):
            self._hud()

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', '?')} draws · {s.get('instances', 0):,} things"]

    def _hud(self) -> None:
        w, h = self.size
        k = min(h / 1080, w / 760)
        c, g, white = self.canvas, self.g, (255, 252, 246)
        c.begin(self.window.screen, (w, h), scale=k)
        soft = dict(shadow=(0, 2, 12, (10, 12, 16, 190)))
        c.text(f"{int(g.shown_pts):,}", 56, 92, 60, white, weight="bold", **soft)
        c.text(f"Level {g.level}" if not g.puzzle else rules.board_name(g.board_idx), 58, 132, 26, (*white, 220), weight="semibold", **soft)
        n = max(0, g.drop_every - g.since_drop)
        c.text(str(n), w / k - 56, 92, 60, white, weight="bold", align="right", **soft)
        c.text("until it comes down", w / k - 56, 132, 26, (*white, 220), weight="semibold", align="right", **soft)
        c.end()


if __name__ == "__main__":
    run(Target)

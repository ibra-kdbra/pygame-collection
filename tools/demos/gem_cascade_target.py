"""Gem Cascade remake: the target picture and the other scenes for the Direction phase (docs/remakes/gem-cascade.md).

    python tools/demos/gem_cascade_target.py

The game itself, by its own rules, on a salsabil: the leaning fountain wall of a courtyard. Water runs down it and carries the gems,
which are cut stones that light really passes through. Everything is the engine and everything is made in code.

Keys: drag a gem, or click one and then its neighbour. 1 to 3 change the hour, H lets the game play itself and takes it back, S puts
stones with powers on the wall, R starts again, and F1 hides the HUD. ``--look`` picks a scene: afternoon (default, the target
picture), morning, night, powers (a wall with every kind of stone) or stones (a close look).
"""

from __future__ import annotations

import math
import random
from types import SimpleNamespace

import numpy as np
import pygame
from common import Demo, run

from arcadium.engine import Frame, fx3d
from arcadium.engine.canvas import Canvas
from arcadium.engine.renderer3d import Camera, Renderer3D
from arcadium.games.base import by_id
from arcadium.games.gem_cascade import art3d
from arcadium.games.gem_cascade import board as B
from arcadium.games.gem_cascade import game as rules

# each scene: the hour, the mode, the seed, how many swaps have been made
SCENES = {"afternoon": ("afternoon", "Timed", 4, 9), "morning": ("morning", "Moves", 11, 6), "night": ("night", "Zen", 7, 12),
          "powers": ("afternoon", "Timed", 21, 0), "stones": ("afternoon", "Timed", 4, 2)}


class Quiet:
    """Stands in for what a run needs of the app and this scene does not: sound, trophies, saves."""

    def __getattr__(self, _name):
        return lambda *a, **k: None


class Settings(dict):
    shake = 1.0

    def __missing__(self, key):
        return {"particles": 0.0, "reduced_motion": False}.get(key, 1.0)


class Target(Demo):
    title = "Gem Cascade · the salsabil"
    help_lines = ("Drag a gem to swap it · 1 to 3: the hour · H: play by itself", "S: stones with powers · R: again · F1: HUD")

    def setup(self):
        self.frame, self.canvas = Frame(self.ctx, self.size), Canvas(self.ctx)
        self.r = r = Renderer3D(self.ctx, self.size, shadow_size=2048, cascades=2)
        r.reflection_plane, r.reflection_scale = 0.0, 0.5
        r.shadow_distance, r.ssao_radius = 12.0, 0.10
        self.fountain = art3d.Fountain(self.ctx)
        self.skies: dict = {}
        self.hud, self.auto = True, True
        self.drops = fx3d.Pool(1500, gravity=3.2, drag=0.5)
        self.rng = np.random.default_rng(2)
        self.open(getattr(self.args, "look", None) or "afternoon")

    def open(self, name: str) -> None:
        self.scene = name
        hour, mode, seed, swaps = SCENES[name]
        random.seed(seed)
        app = SimpleNamespace(settings=Settings(), audio=Quiet(), input=SimpleNamespace(mouse_pos=(0, 0), last_device="mouse"), progress=Quiet(), engine=None, gpu=None, starting_daily=None, current_game=None,
                              storage=SimpleNamespace(game_data=lambda _i: {}, best=lambda *_a: 0, mark_dirty=lambda: None, submit=lambda *_a: False))
        self.g = g = rules.GemCascade(app, by_id("gem_cascade"), mode)
        g._board_input = lambda: None               # the scene has its own hands
        g._finish = lambda _title: self.open(self.scene)
        self.show(hour)
        self.drag, self.wait, self.jets, self.fired = None, 0.0, [], set()
        if name == "powers":
            self.powers()
        if self.args.headless:
            for _ in range(60 * 60):
                self.auto = swaps > 0 or name not in ("powers", "stones")
                self.step(1 / 60)
                swaps -= g.phase == "swap" and g.pt == 0.0
                if swaps <= 0 and g.phase == ("idle" if name in ("powers", "stones") else "clear") and (g.phase == "idle" or 0.10 < g.pt < 0.13 and len(g.plan.cells) > 5):
                    break
            self.auto = True

    def powers(self) -> None:
        g = self.g
        for (r, c), k in zip(((1, 1), (1, 6), (3, 3), (4, 5), (6, 2), (6, 6), (2, 4)), (B.LINE_H, B.BOMB, B.PRISM, B.LINE_V, B.BOMB, B.LINE_H, B.LINE_V), strict=True):
            p = g.grid[r][c]
            p.special = k
            if k == B.PRISM:
                p.kind = B.PRISM_KIND

    def show(self, key: str) -> None:
        self.hour = art3d.HOURS[key]
        if key not in self.skies:
            self.skies[key] = art3d.environment(self.ctx, self.hour)

    def event(self, e):
        g = self.g
        if e.type == pygame.MOUSEBUTTONDOWN:
            self.drag = self._cell(e.pos)
            picked = g.selected
            g.selected = self.drag
            if picked and self.drag and B.adjacent(picked, self.drag):
                g._try_swap(picked, self.drag)
                g.selected = self.drag = None
            self.auto = False
        elif e.type == pygame.MOUSEMOTION and self.drag:
            over = self._cell(e.pos)
            if over and B.adjacent(self.drag, over):
                g._try_swap(self.drag, over)
                g.selected = self.drag = None
        elif e.type == pygame.MOUSEBUTTONUP:
            self.drag = None
        if e.type != pygame.KEYDOWN:
            return
        if e.key in (pygame.K_1, pygame.K_2, pygame.K_3):
            self.show(list(art3d.HOURS)[e.key - pygame.K_1])
        elif e.key == pygame.K_h:
            self.auto = not self.auto
        elif e.key == pygame.K_s:
            self.powers()
        elif e.key == pygame.K_r:
            self.open(self.scene)
        elif e.key == pygame.K_F1:
            self.hud = not self.hud

    def _cam(self) -> Camera:
        t = self.time
        if self.scene == "stones":
            return Camera(position=tuple(art3d.wall(0.10, 0.72, 1.55)), target=tuple(art3d.wall(-0.12, 1.02, 0.0)), fov=27.0, near=0.1, far=60.0)
        return art3d.camera(self.size[0] / self.size[1], (0.03 * math.sin(t * 0.35), 0.018 * math.sin(t * 0.27)))

    def _cell(self, pos):
        """Which cell of the wall is under the pointer."""
        cam = self._cam()
        w, h = self.size
        inv = np.linalg.inv(cam.projection(w / h) @ cam.view())
        a, b = (inv @ np.array((2 * pos[0] / w - 1, 1 - 2 * pos[1] / h, z, 1.0)) for z in (-1.0, 1.0))
        into = np.linalg.inv(art3d.WALL)
        a, b = into @ (a / a[3]), into @ (b / b[3])
        p = a + (b - a) * ((0.05 - a[2]) / (b[2] - a[2]))
        c, r = math.floor((p[0] + art3d.HALF) / art3d.CELL), math.floor(B.N - p[1] / art3d.CELL)
        return (r, c) if B.in_board(r, c) else None

    def _splash(self, col: float, row: float, colour, n: int, speed: float) -> None:
        x, y = art3d.cell(col, row)
        at = art3d.wall(x, y, 0.09)
        v = self.rng.normal(0, 1, (n, 3)) * (speed, speed, speed * 0.5) + (0, speed * 0.7, speed * 0.6)
        c = np.append(np.asarray(colour, float) * 2.2 + 0.25, 1.0)
        self.drops.spawn(at + self.rng.normal(0, 0.03, (n, 3)), v, self.rng.uniform(0.35, 0.9, n), self.rng.uniform(0.004, 0.011, n), c)

    def step(self, dt: float) -> None:
        g = self.g
        g.update(dt)
        if self.g is not g:
            return
        for row in g.grid:
            for p in row:
                if p is not None and p.pop >= 0 and id(p) not in self.fired:
                    self.fired.add(id(p))
                    self._splash(p.x, p.y, art3d.COLOURS[p.kind] if p.kind >= 0 else art3d.DIAMOND, 16, 0.42)
        if g.phase == "idle":
            self.fired.clear()
            if self.auto and not g.selected:
                self.wait += dt
                if self.wait > 0.55 and g.moves_cache:
                    best = max(g.moves_cache, key=lambda m: self._worth(m))
                    g._try_swap(*best)
                    self.wait = 0.0
        self.drops.update(dt)

    def _worth(self, move) -> float:
        grid = self.g.grid
        B._swap(grid, *move)
        plan = B.plan_matches(grid, move)
        B._swap(grid, *move)
        return len(plan.cells) + 3 * len(plan.spawns) + 0.01 * move[0][0]

    def update(self, dt):
        self.step(min(dt, 1 / 30))

    def _pieces(self) -> list:
        g, t, out = self.g, self.time, []
        ease = rules.out_back
        for row in g.grid:
            for p in row:
                if p is None or p.y < -0.95:
                    continue
                sx = sy = 1.0
                away = shine = turn = 0.0
                if p.y < 0:                          # out of the spout
                    sx = sy = 1 + 0.55 * p.y
                    away = -0.05 * p.y
                if p.born < 1:
                    sx = sy = max(0.05, ease(p.born))
                    shine = 1.2 * (1 - p.born)
                m = p.mv
                if m is not None and m[6] == "ease":
                    k = min(1.0, m[4] / m[5])
                    away = 0.10 * math.sin(k * math.pi) * (1 if m[2] + m[3] > m[0] + m[1] else 0.15)
                if p.pop >= 0:
                    k = min(1.0, p.pop / rules.POP_TIME)
                    sx = sy = (1 + 0.14 * k / 0.3) if k < 0.3 else 1.14 * max(0.02, 1 - (k - 0.3) / 0.7) ** 0.7
                    shine, away = 0.9 * math.sin(min(1.0, k * 1.6) * math.pi / 2), 0.05 * k
                elif p.land >= 0:
                    turn = 0.05 * math.exp(-7 * p.land) * math.sin(26 * p.land)
                if g.selected == (round(p.y), round(p.x)):
                    away, turn, shine = 0.045 + 0.008 * math.sin(t * 5), 0.06 * math.sin(t * 3.1), 0.25
                if p.special:
                    shine += 0.22 + 0.10 * math.sin(t * 3 + p.x)
                if p.kind < 0:
                    shine, turn = shine - 0.22, t * 0.35
                out.append((p.kind, p.special, p.x, p.y, sx, sy, away, shine, turn))
        return out

    def draw(self):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
            self.r.resize(self.size)
        g, r, hour, t, f = self.g, self.r, self.hour, self.time, self.fountain
        r.begin(self._cam(), self.skies[hour.key], lights=f.lights(hour, t), fog=art3d.fog(hour), time=t)
        base = rules.goal(g.level - 1) if g.level > 1 else 0
        left = g.time_left / rules.TIMED_START if g.mode == "Timed" else g.moves_left / rules.MOVES_START if g.mode == "Moves" else 0.0
        f.scene(r, hour, t, min(1.0, (g.shown - base) / (rules.goal(g.level) - base)), min(1.0, left))
        f.jewels(r, hour, self._pieces(), t)
        for b in g.beams:
            f.jet(r, b["h"], b["i"], min(1.0, b["t"] / 0.4))
        idx = self.drops.alive
        if len(idx):
            m = np.tile(np.eye(4, dtype=np.float32), (len(idx), 1, 1))
            size = self.drops.scale[idx] * (0.4 + 0.6 * self.drops.fade(idx))
            m[:, 0, 0], m[:, 1, 1], m[:, 2, 2] = size, size * 1.25, size
            m[:, :3, 3] = self.drops.pos[idx]
            r.draw_instanced(f.bead, f.mat["drop"], m, self.drops.color[idx])
        self.frame.post.update(bloom=0.07, exposure=hour.exposure, vignette=0.30, contrast=1.03)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud and self.scene != "stones":
            self._hud()

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', '?')} draws · {s.get('instances', 0):,} things"]

    def _hud(self) -> None:
        w, h = self.size
        k = min(h / 1080, w / 760)
        c, g = self.canvas, self.g
        c.begin(self.window.screen, (w, h), scale=k)
        wide, high, white = w / k, h / k, (255, 250, 240)
        soft = dict(shadow=(0, 2, 12, (0, 0, 0, 200)))
        roomy = wide / high > 1.45
        x, y = (56, 92) if roomy else (40, 84)
        c.gradient(0, 0, wide, 190 if roomy else 150, (10, 8, 8, 150), (10, 8, 8, 0))
        c.text(f"{int(g.shown):,}", x, y, 64, white, weight="bold", **soft)
        c.text(f"Level {g.level} · next at {rules.goal(g.level):,}", x + 2, y + 42, 24, (*white, 225), weight="semibold", **soft)
        if g.mode != "Zen":
            big, small = (rules.fmt_time(g.time_left), "Time left") if g.mode == "Timed" else (str(g.moves_left), "Swaps left")
            c.text(big, wide - x, y, 64, white, weight="bold", align="right", **soft)
            c.text(small, wide - x, y + 42, 24, (*white, 225), weight="semibold", align="right", **soft)
        cam = self._cam()
        see = cam.projection(w / h) @ cam.view()
        for px, py, text, _color, size, life, most, sub, _sc in g.pops:
            col, row = (px - rules.BX) / rules.CELL - 0.5, (py - rules.BY) / rules.CELL - 0.5
            q = see @ np.append(art3d.wall(*art3d.cell(col, row), 0.2), 1.0)
            sx, sy = (q[0] / q[3] * 0.5 + 0.5) * wide, (0.5 - q[1] / q[3] * 0.5) * high
            a = int(255 * min(1.0, life / most * 3))
            c.text(text, sx, sy, size * 1.9, (*white, a), weight="bold", align="center", shadow=(0, 2, 10, (0, 0, 0, a)))
            if sub:
                c.text(f"Cascade {sub}", sx, sy + 40, 26, (255, 214, 140, a), weight="semibold", align="center", shadow=(0, 2, 10, (0, 0, 0, a)))
        c.end()


if __name__ == "__main__":
    run(Target)

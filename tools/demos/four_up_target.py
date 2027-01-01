"""Four Up remake: the target picture and the other scenes for the Direction phase (docs/remakes/four-up.md).

    python tools/demos/four_up_target.py

The game itself, by its own rules, on a potter's bench: glazed discs are dropped into a frame of charred ash, and the sun that comes
through its holes lies on the table. Everything is the engine and everything is made in code.

Keys: point at a column and click to drop, or use the arrows and Space. 1 to 3 change the hour, H lets the game play both sides and
takes it back, R starts again, and F1 hides the HUD. ``--look`` picks a scene: morning (default, the target picture), night, evening,
won (four in a row), empty (the light on the table) or discs (a close look).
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
from arcadium.games.four_up import art3d
from arcadium.games.four_up import game as rules
from arcadium.games.four_up import logic as L

# each scene: the hour, the mode, the columns played, the rounds won before it
SCENES = {"morning": ("morning", "Vs CPU", [3, 3, 2, 4, 3, 1, 3, 3, 1, 6, 0, 3, 4, 4, 5, 4, 2], (1, 1)), "night": ("night", "Vs CPU Hard", [3, 3, 3, 2, 2, 4, 1, 4, 4, 2, 5, 3, 2], (0, 2)),
          "evening": ("evening", "2 Players", [3, 2, 3, 3, 4, 2, 2, 4, 5, 1], (2, 1)), "won": ("morning", "Vs CPU", [3, 3, 2, 4, 3, 1, 3, 3, 1, 6, 0, 3, 4, 4, 5, 4, 2, 2, 2], (1, 0)),
          "empty": ("morning", "Vs CPU", [], (0, 0)), "discs": ("morning", "Vs CPU", [3, 3, 2, 4, 2, 2, 4, 4, 3, 1], (0, 0))}


class Quiet:
    """Stands in for what a run needs of the app and this scene does not: sound, trophies, saves."""

    def __getattr__(self, _name):
        return lambda *a, **k: None


class Settings(dict):
    shake = 1.0

    def __missing__(self, key):
        return {"particles": 0.0, "reduced_motion": False}.get(key, 1.0)


class Target(Demo):
    title = "Four Up · the potter's bench"
    help_lines = ("Click a column, or arrows and Space · 1 to 3: the hour", "H: play by itself · R: again · F1: HUD")

    def setup(self):
        self.frame, self.canvas = Frame(self.ctx, self.size), Canvas(self.ctx)
        self.r = r = Renderer3D(self.ctx, self.size, shadow_size=4096, cascades=1)
        r.shadow_distance, r.ssao_radius = 4.6, 0.05
        self.place = art3d.Workshop(self.ctx)
        self.skies: dict = {}
        self.hud, self.auto, self.wait = True, True, 0.0
        self.open(getattr(self.args, "look", None) or "morning")

    def open(self, name: str) -> None:
        self.scene = name
        hour, mode, moves, wins = SCENES[name]
        random.seed(5)
        app = SimpleNamespace(settings=Settings(), audio=Quiet(), input=SimpleNamespace(mouse_pos=(0, 0), last_device="mouse", pressed=lambda *_a: False, clicked=lambda *_a: False), progress=Quiet(),
                              engine=None, gpu=None, starting_daily=None, current_game=None, storage=SimpleNamespace(game_data=lambda _i: {}, best=lambda *_a: 0, mark_dirty=lambda: None, submit=lambda *_a: False))
        self.g = g = rules.FourUp(app, by_id("four_up"), mode)
        g._handle_input = lambda: None                 # the scene has its own hands
        g._finish = lambda: self.open(self.scene)
        g.wins, g.round = list(wins), sum(wins) + 1
        self.show(hour)
        g._begin_turn()
        for c in moves:
            if not g._drop(c):
                raise ValueError(f"column {c} is full")
            for _ in range(400):
                g._update_discs(1 / 120)
            g._after_drop()
        g.line_t = 1.0
        if name == "discs":
            g.state = "drop"
        elif g.state == "turn":
            g.sel = 5 if g.board.can_play(5) else 2
        g.pv_x = rules.col_x(g.sel)

    def show(self, key: str) -> None:
        self.hour = art3d.HOURS[key]
        if key not in self.skies:
            self.skies[key] = art3d.environment(self.ctx, self.hour)

    def event(self, e):
        g = self.g
        mine = g.state == "turn" and g.human_turn
        if e.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            c = self._column(e.pos)
            if c is not None and mine:
                g.sel, self.auto = c, False
                if e.type == pygame.MOUSEBUTTONDOWN:
                    g._drop(c)
        if e.type != pygame.KEYDOWN:
            return
        if e.key in (pygame.K_1, pygame.K_2, pygame.K_3):
            self.show(list(art3d.HOURS)[e.key - pygame.K_1])
        elif e.key in (pygame.K_LEFT, pygame.K_RIGHT) and mine:
            g._move_sel(1 if e.key == pygame.K_RIGHT else -1)
            self.auto = False
        elif e.key == pygame.K_SPACE and mine:
            g._drop(g.sel)
        elif e.key == pygame.K_h:
            self.auto = not self.auto
        elif e.key == pygame.K_r:
            self.open(self.scene)
        elif e.key == pygame.K_F1:
            self.hud = not self.hud

    def _cam(self) -> Camera:
        t, s = self.time, self.scene
        if s == "discs":
            return Camera(position=(0.20, 0.52, 0.78), target=(0.0, 0.335, 0.0), fov=26.0, near=0.05, far=40.0)
        if s == "empty":
            return Camera(position=(-0.95, 0.92, 1.45), target=(0.02, 0.27, 0.10), fov=30.0, near=0.05, far=40.0)
        return art3d.camera(self.size[0] / self.size[1], (0.02 * math.sin(t * 0.33), 0.012 * math.sin(t * 0.26)))

    def _see(self) -> np.ndarray:
        cam = self._cam()
        return cam.projection(self.size[0] / self.size[1]) @ cam.view()

    def _at(self, p) -> tuple[float, float]:
        """Where a place is in the picture, 0 to 1 across and down."""
        q = self._see() @ np.append(p, 1.0)
        return q[0] / q[3] * 0.5 + 0.5, 0.5 - q[1] / q[3] * 0.5

    def _column(self, pos):
        ends = [self._at((art3d.spot(c - 0.5, 0)[0], 0.5, 0))[0] * self.size[0] for c in (0, L.W)]
        c = math.floor((pos[0] - ends[0]) / (ends[1] - ends[0]) * L.W)
        return c if 0 <= c < L.W else None

    def update(self, dt):
        g, dt = self.g, min(dt, 1 / 30)
        if self.args.headless:
            g.pv_t += dt
            return
        g.update(dt)
        if self.g is g and self.auto and g.state == "turn" and g.human_turn:
            self.wait += dt
            if self.wait > 0.9:
                self.wait = 0.0
                s = L.Search(g.board, 4, {}, g.rng)
                while not s.done:
                    s.step(50)
                g._drop(L.pick_move(s, g.rng, 0.15, 0.05))

    def pieces(self) -> list:
        g, out = self.g, []
        for i, d in enumerate(g.discs):
            row = L.H - 0.5 - (d.y - rules.BY) / rules.CELL
            x, y = art3d.spot(d.c, row + 0.55 * max(0.0, min(1.0, (row - 5.5) / 0.5)))
            out.append((d.p, x, y, 0.0, 0.06 * math.sin(i * 7.3)))
        if g.state == "turn":
            x = (g.pv_x - rules.BX) / rules.CELL - 0.5
            at = art3d.spot(x, 6.58 + 0.03 * math.sin(g.pv_t * 2.6))
            out.append((g.board.to_move, at[0], at[1], 0.0, 0.0))
        return out

    def draw(self):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
            self.r.resize(self.size)
        g, hour, cam = self.g, self.hour, self._cam()
        self.r.begin(cam, self.skies[hour.key], self.place.lights(hour, self.time), art3d.fog(hour), self.time)
        self.place.scene(self.r, hour, self.time, g.wins)
        pieces = self.pieces()
        used = [sum(1 for q in pieces if q[0] == p) for p in (0, 1)]
        self.place.discs(self.r, pieces, [21 - n for n in used])
        self.frame.post.update(art3d.POST, exposure=hour.exposure, focus=art3d.focus(cam))
        self.frame.begin()
        self.r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud and self.scene not in ("discs", "empty"):
            self._hud()

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', '?')} draws · {s.get('instances', 0):,} things"]

    def _hud(self) -> None:
        w, h = self.size
        k = min(h / 1080, w / 760)
        c, g = self.canvas, self.g
        c.begin(self.window.screen, (w, h), scale=k)
        wide, white = w / k, (255, 252, 246)
        soft = dict(shadow=(0, 2, 12, (20, 14, 10, 170)))
        x, y = 56, 84
        for p, at, align in ((0, x, "left"), (1, wide - x, "right")):
            on = g.state == "turn" and g.board.to_move == p
            c.text(g.names[p], at, y, 46, (*white, 255 if on else 165), weight="bold", align=align, **soft)
            n = g.wins[p]
            c.text(f"{n} round{'s' if n != 1 else ''}", at, y + 38, 24, (*white, 225 if on else 150), weight="semibold", align=align, **soft)
        c.end()


if __name__ == "__main__":
    run(Target)

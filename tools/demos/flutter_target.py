"""Flutter remake: the target picture and the other scenes for the Direction phase (docs/remakes/flutter.md).

    python tools/demos/flutter_target.py

The game itself, by its own rules, in the drowned colonnade: a silk moth that carries its own light flies through columns
that have lost their middles. Everything is the engine and everything is made in code.

Keys: Space, Up or a click beats the wings. 1 to 4 change the hour, H lets the moth fly itself and takes it back, N opens
gates that move, R starts again, and F1 hides the HUD. ``--look`` picks a scene: moving (default, the target picture: a night with
gates that move), night, dawn, day, dusk or moth (a close look at it).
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
from arcadium.engine.environment import sun_direction
from arcadium.engine.renderer3d import Camera, PointLight, Renderer3D
from arcadium.games.base import by_id
from arcadium.games.flutter import art3d
from arcadium.games.flutter import game as rules

FAR = 2250                                          # pixels: gates are set up this far ahead, beyond the edge of a wide screen
# each scene: the hour, how many gates are behind you, the seed
SCENES = {"night": ("night", 9, 4), "dawn": ("dawn", 3, 11), "day": ("day", 6, 5), "dusk": ("dusk", 12, 8), "moving": ("night", 24, 3), "moth": ("night", 9, 4)}


class Quiet:
    """Stands in for what a run needs of the app and this scene does not: sound, trophies, saves."""

    def __getattr__(self, _name):
        return lambda *a, **k: None


class Settings(dict):
    shake = 1.0

    def __missing__(self, key):
        return {"particles": 1.0, "reduced_motion": False}.get(key, 1.0)


class Target(Demo):
    title = "Flutter · the drowned colonnade"
    help_lines = ("Space or click: beat the wings · 1 to 4: the hour · H: fly by itself", "N: gates that move · R: again · F1: HUD")

    def setup(self):
        self.frame, self.canvas = Frame(self.ctx, self.size), Canvas(self.ctx)
        self.r = r = Renderer3D(self.ctx, self.size, shadow_size=2048, cascades=2)
        r.reflection_plane, r.reflection_scale = 0.0, 0.6
        r.shadow_distance, r.shadow_near, r.ssao_radius, r.wind = 46.0, 8.0, 0.35, (0.5, 0.2)
        self.garden = art3d.Garden(self.ctx)
        self.skies: dict = {}
        self.hud, self.auto, self.tap = True, True, False
        self.dust = fx3d.Pool(500, gravity=0.35, drag=0.9)
        self.rng = np.random.default_rng(2)
        rules.FW = FAR - 260                        # the rules put gates just past the edge of the old, narrow field
        self.open(getattr(self.args, "look", None) or "moving")

    def open(self, name: str) -> None:
        self.scene = name
        hour, gates, seed = SCENES[name]
        random.seed(seed)
        app = SimpleNamespace(settings=Settings(), audio=Quiet(), input=SimpleNamespace(tap=self._tapped), progress=Quiet(), engine=None, gpu=None, starting_daily=None, current_game=None,
                              storage=SimpleNamespace(game_data=lambda _i: {}, best=lambda *_a: 640, mark_dirty=lambda: None, submit=lambda *_a: False))
        self.g = g = rules.Flutter(app, by_id("flutter"), "Normal")
        g.gate_count = g.spawned = gates
        g.next_x, g.bonus, g.started, g.speed = 420.0, gates * 3, True, 200.0
        g.wind_clock = 1e9
        self.show(hour)
        self.wait, self.gone = 0.0, []
        if self.args.headless:
            for _ in range(int(60 * 4.2)):
                self.step(1 / 60)

    def show(self, key: str) -> None:
        self.hour = art3d.HOURS[key]
        if key not in self.skies:
            self.skies[key] = list(art3d.environment(self.ctx, self.hour))[-1]
        self.garden.dress(self.hour)

    def _tapped(self) -> bool:
        tap, self.tap = self.tap, False
        return tap or (self.auto and self._pilot())

    def _pilot(self) -> bool:
        """Beats the wings once the moth sinks below where the next gate wants it."""
        g = self.g
        ahead = next((k for k in g.gates if k.x > rules.MOTH_X - 60), None)
        return g.my + g.vy * 0.05 > (ahead.gy + min(46.0, ahead.gh * 0.2) if ahead else 320.0)

    def event(self, e):
        if e.type == pygame.MOUSEBUTTONDOWN:
            self.tap = True
        if e.type != pygame.KEYDOWN:
            return
        if e.key in (pygame.K_SPACE, pygame.K_UP):
            self.tap = True
        elif pygame.K_1 <= e.key <= pygame.K_4:
            self.show(list(art3d.HOURS)[e.key - pygame.K_1])
        elif e.key == pygame.K_h:
            self.auto = not self.auto
        elif e.key == pygame.K_n:
            self.open("moving")
        elif e.key == pygame.K_r:
            self.open(self.scene)
        elif e.key == pygame.K_F1:
            self.hud = not self.hud

    def step(self, dt: float) -> None:
        g = self.g
        g.phase = self.hour.phase                   # the hour stands still while you look at it
        first, scroll = g.gates[0] if g.gates else None, g.scroll
        g.update(dt)
        for k in self.gone:
            k.x -= g.scroll - scroll
        self.gone = [k for k in self.gone if k.x > -900]
        if first is not None and (not g.gates or g.gates[0] is not first):       # the rules forget it, but a wide screen still shows it
            self.gone.append(first)
        if g.dead:
            self.wait += dt
            if self.wait > 1.6:
                self.open(self.scene)
                return
        if self.rng.random() < dt * 34:             # scales come off its wings and hang in the light
            x, y, z = art3d.at(rules.MOTH_X, g.my)
            n = 1 + int(3 * g.flap_pop)
            c = np.append(np.array(art3d.lin((255, 190, 104), 3.2)), 1.0)
            self.dust.spawn(np.array((x - 0.22, y, z)) + self.rng.normal(0, 0.07, (n, 3)), (-g.speed * art3d.PX * 0.55, -0.05, 0.0) + self.rng.normal(0, 0.16, (n, 3)), self.rng.uniform(0.7, 2.0, n), self.rng.uniform(0.012, 0.028, n), c)
        self.dust.update(dt)

    def update(self, dt):
        self.step(min(dt, 1 / 30))

    def draw(self):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
            self.r.resize(self.size)
        g, r, hour, t = self.g, self.r, self.hour, self.time
        aspect = self.size[0] / self.size[1]
        x, y, _z = moth = art3d.at(rules.MOTH_X, g.my)
        if self.scene == "moth":
            cam = Camera(position=(x + 0.5, y + 0.35, 3.0), target=(x + 0.10, y + 0.03, 0), fov=27.0, near=0.1, far=900.0)
        else:
            cam = art3d.camera(aspect, (0.05 * math.sin(t * 0.4), 0.03 * math.sin(t * 0.31)))
        flicker = 1 + 0.05 * math.sin(t * 9) + 0.25 * g.flap_pop
        lights = [PointLight((x - 0.15, y + 0.02, 0.6), (255, 176, 96), 2.6 * hour.lamps * flicker, 5.5, soft=0.9, seen=True)]
        shown = [(k, *(art3d.at(k.x, k.gy + s * k.gh / 2)[:2] for s in (-1, 1))) for k in self.gone + g.gates if k.x < min(FAR, 300 + 610 * aspect)]
        for k, top, low in shown:
            c = art3d.COOL if k.amp else art3d.WARM
            for (gx, gy), way in ((top, -1), (low, 1)):
                lights.append(PointLight((gx, gy + 0.30 * way, 0.45), c, 1.5 * hour.lamps, 3.6, soft=0.4, seen=True))
        r.begin(cam, self.skies[hour.key], lights=lights, fog=art3d.fog(hour), time=t)
        r.back_light = (sun_direction(math.radians(28), math.radians(118)), art3d.lin(hour.stone, hour.fill * hour.level * 1.6))
        self.garden.scenery(r, hour, g.scroll * art3d.PX, t)
        for k, top, low in shown:
            self.garden.gate(top[0], top[1], low[1], bool(k.amp), int(k.base) % 3, 2.2 * (0.55 + 0.45 * hour.lamps))
        for sx, sy, ph, _missed in g.sparks:
            self.garden.spark(art3d.at(sx, sy + 4 * math.sin(g.time * 3 + ph)), t + ph, min(1.0, max(0.0, (sx + 20) / 90)))
        self.garden.draw_all(r)
        beat = math.cos(g.wing * 0.9) if g.flap_pop < 0.02 else math.cos((1 - g.flap_pop) * math.pi * 2)
        if self.scene == "moth":
            beat = 0.7
        self.garden.fly(r, moth, math.radians(g.angle) * 0.8, beat * (0.25 + 0.75 * min(1.0, g.flap_pop * 2)) + 0.55 * (1 - min(1.0, g.flap_pop * 2)))
        idx = self.dust.alive
        if len(idx):
            m = fx3d.card_matrices(self.dust.pos[idx], self.dust.scale[idx], np.array((1.0, 0, 0)), np.array((0, 1.0, 0)), np.array((0, 0, 1.0)), 0.0)
            c = self.dust.color[idx].copy()
            c[:, :3] *= self.dust.fade(idx)[:, None]
            r.draw_instanced(self.garden.card, self.garden.mat["halo"], m.astype(np.float32), c)
        self.frame.post.update(bloom=0.075, exposure=hour.exposure, vignette=0.28, contrast=1.03)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud and self.scene != "moth":
            self._hud()

    def stats(self):
        s = self.r.stats
        return [f"{s.get('draws', '?')} draws · {s.get('triangles', 0):,} triangles"]

    def _hud(self) -> None:
        w, h = self.size
        k = h / 1080
        c, g = self.canvas, self.g
        c.begin(self.window.screen, (w, h), scale=k)
        wide, white = w / k, (255, 252, 244)
        soft = dict(shadow=(0, 2, 10, (0, 0, 0, 190)))
        c.gradient(0, 0, wide, 120, (8, 10, 18, 150), (8, 10, 18, 0))
        row = 66                                    # all of it lies on the beam: nothing covers the way ahead
        _x, _y, long, _h = c.text(str(g.score), 48, row, 58, white, weight="bold", **soft)
        c.text(f"Gate {g.gate_count}", 48 + long + 20, row, 24, (*white, 220), weight="semibold", **soft)
        night = self.hour.key == "night"            # the day as an arc, with the hour on it
        x, rad = wide - 48 - 34, 34
        for i in range(25):
            a = math.pi * (1 - i / 24)
            c.circle(x + math.cos(a) * rad, row - math.sin(a) * rad, 1.4, (*white, 130))
        a = math.pi * (1 - (g.phase % 0.5) / 0.5)
        c.glow(x + math.cos(a) * rad, row - math.sin(a) * rad, 20, (200, 216, 255, 120) if night else (255, 200, 120, 130))
        c.circle(x + math.cos(a) * rad, row - math.sin(a) * rad, 7, (236, 242, 255) if night else (255, 224, 164))
        c.text(self.hour.name + (" \u00b7 sparks count double" if night and wide > 1000 else ""), x - rad - 20, row, 24, (*white, 235), weight="semibold", align="right", **soft)
        c.end()


if __name__ == "__main__":
    run(Target)

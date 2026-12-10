"""Engine 2D demo: a torch-lit room with normal-mapped stone, soft shadows and GPU particles.

    python tools/demos/lit_room.py

Move the mouse to carry a lantern. Space: burst of sparks at the mouse.
L: lantern on/off. V: side or top-down lighting. S: shadows on/off.
"""

from __future__ import annotations

import math

import pygame
from common import Demo, run

from arcadium.engine import Frame, procedural, textures
from arcadium.engine.canvas import Canvas
from arcadium.engine.lights2d import Light, Lighting2D
from arcadium.engine.particles import Particles

WALLS = [(0, 0, 1920, 90), (0, 990, 1920, 90), (0, 0, 90, 1080), (1830, 0, 90, 1080),
         (640, 90, 70, 360), (640, 630, 70, 360), (1180, 300, 70, 480), (1250, 300, 300, 70)]
PILLARS = [(380, 330, 46), (380, 760, 46), (960, 540, 52), (1500, 700, 40)]
CRATES = [(860, 220, 70, 0.3), (1640, 860, 60, -0.2), (300, 540, 54, 0.7)]
TORCHES = [(470, 180), (470, 900), (840, 760), (1400, 470)]
SPOT = (1700, 140)


class LitRoom(Demo):
    title = "Arcadium engine · lit 2D room"
    help_lines = ("Mouse: lantern · Space: sparks · L lantern · V view · S shadows",)

    def setup(self):
        ctx = self.ctx
        floor_c, floor_h = procedural.stone_tiles(512, 512, tiles=2, seed=4)
        brick_c, brick_h = procedural.bricks(512, 512, rows=8, cols=4, base=(132, 112, 100), seed=2)
        self.floor = textures.from_array(ctx, floor_c, repeat=True)
        self.floor_n = textures.from_array(ctx, textures.normal_map_from_height(floor_h, 6.0), srgb=False,
                                           repeat=True)
        self.brick = textures.from_array(ctx, brick_c, repeat=True)
        self.brick_n = textures.from_array(ctx, textures.normal_map_from_height(brick_h, 5.0), srgb=False,
                                           repeat=True)
        self.canvas = Canvas(ctx)
        self.frame = Frame(ctx, self.size, msaa=0)
        self.frame.post.update(bloom=0.08, vignette=0.35, exposure=1.15)
        self.light = Lighting2D(ctx, self.size)
        self.light.view = "top"
        self.ps = Particles(ctx, 65536)
        self.lantern = True
        self.shadows = True
        self._layout()
        for _ in range(90):                     # let the fires get going
            self._fire(1 / 60)
            self._step_particles(1 / 60)

    def _layout(self):
        w, h = self.size
        self.s = min(w / 1920, h / 1080)
        self.ox, self.oy = (w - 1920 * self.s) / 2, (h - 1080 * self.s) / 2

    def P(self, x, y):
        return (self.ox + x * self.s, self.oy + y * self.s)

    def event(self, e):
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_l:
                self.lantern = not self.lantern
            elif e.key == pygame.K_v:
                self.light.view = "side" if self.light.view == "top" else "top"
            elif e.key == pygame.K_s:
                self.shadows = not self.shadows
            elif e.key == pygame.K_SPACE:
                s = self.s
                self.ps.emit(400, self.mouse, speed=(150 * s, 700 * s), life=(0.4, 1.4), size=(1.5 * s, 3.0 * s),
                             color=(255, 210, 140), color_end=(255, 80, 30), intensity=16, intensity_end=3,
                             shape="spark", stretch=0.012, drag=1.2)

    def stats(self):
        return [f"view {self.light.view} · shadows {'on' if self.shadows else 'off'} · "
                f"lantern {'on' if self.lantern else 'off'} · {len(self._lights())} lights"]

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
            self.light.resize(self.size)
            self._layout()
        self._fire(dt)
        self._step_particles(dt)

    def _step_particles(self, dt):
        s = self.s
        self.ps.update(dt, gravity=(0, 600 * s), wind=(10 * s, 0), turbulence=900 * s, turbulence_scale=0.012 / s)

    def _fire(self, dt):
        s = self.s
        for x, y in TORCHES:
            p = self.P(x, y)
            self.ps.emit(int(260 * dt) + 1, p, area=6 * s, disc=True, angle=-math.pi / 2, spread=0.6,
                         speed=(30 * s, 90 * s), life=(0.35, 0.8), size=(7 * s, 13 * s), grow=0.2,
                         color=(255, 170, 70), color_end=(255, 60, 20), intensity=9, intensity_end=2, alpha=0.9,
                         alpha_end=0, shape="glow", gravity=-0.25, drag=1.5)
            if self.time % 0.1 < dt:
                self.ps.emit(3, (p[0], p[1] - 8 * s), area=5 * s, disc=True, angle=-math.pi / 2, spread=1.2,
                             speed=(80 * s, 220 * s), life=(0.6, 1.4), size=(1.5 * s, 2.5 * s), grow=0.5,
                             color=(255, 200, 120), color_end=(255, 90, 30), intensity=14, intensity_end=4,
                             shape="spark", stretch=0.012, gravity=-0.15, drag=0.8)
                self.ps.emit(2, (p[0], p[1] - 26 * s), area=8 * s, disc=True, angle=-math.pi / 2, spread=0.5,
                             speed=(25 * s, 60 * s), life=(1.2, 2.4), size=(10 * s, 16 * s), grow=3.0,
                             color=(70, 66, 64), color_end=(40, 40, 44), alpha=0.35, alpha_end=0.0,
                             shape="smoke", additive=0.0, gravity=-0.08, drag=0.6)

    def _lights(self):
        s, t = self.s, self.time
        out = []
        for i, (x, y) in enumerate(TORCHES):
            flick = 1.0 + 0.08 * math.sin(t * 13 + i * 2) + 0.05 * math.sin(t * 29 + i)
            out.append(Light(*self.P(x, y), 560 * s, (255, 150, 70), 3.6 * flick, height=150 * s, sharpness=5,
                             shadows=self.shadows))
        sweep = math.radians(128) + 0.25 * math.sin(t * 0.4)
        out.append(Light(*self.P(*SPOT), 900 * s, (120, 170, 255), 3.2, height=220 * s, sharpness=8,
                         cone=(sweep, math.radians(22), math.radians(9)), shadows=self.shadows))
        if self.lantern:
            out.append(Light(*self.mouse, 420 * s, (225, 235, 255), 2.4, height=120 * s, sharpness=10,
                             shadows=self.shadows))
        return out

    def draw(self):
        c, s = self.canvas, self.s
        lt = self.light
        with lt.albedo(c), c.transform((self.ox, self.oy), s):
            c.image(self.floor, 0, 0, 1920, 1080, src=(0, 0, 1920 / 384, 1080 / 384))
            for x, y, w, h in WALLS:
                c.image(self.brick, x, y, w, h, src=(x / 256, y / 256, (x + w) / 256, (y + h) / 256),
                        color=(235, 228, 220))
            for x, y, r in PILLARS:
                c.circle(x, y, r, (126, 122, 118), border=6, border_color=(92, 88, 86))
            for x, y, size, rot in CRATES:
                c.rect(x - size / 2, y - size / 2, size, size, (150, 104, 62), radius=4, border=6,
                       border_color=(104, 70, 40), rotation=rot)
        with lt.normals(c), c.transform((self.ox, self.oy), s):
            c.image(self.floor_n, 0, 0, 1920, 1080, src=(0, 0, 1920 / 384, 1080 / 384), normal_map=True)
            for x, y, w, h in WALLS:
                c.image(self.brick_n, x, y, w, h, src=(x / 256, y / 256, (x + w) / 256, (y + h) / 256),
                        normal_map=True)
            for x, y, r in PILLARS:
                c.circle(x, y, r, (128, 128, 255))
            for x, y, size, rot in CRATES:
                c.rect(x - size / 2, y - size / 2, size, size, (128, 128, 255), rotation=rot)
        with lt.occluders(c), c.transform((self.ox, self.oy), s):
            for x, y, w, h in WALLS:
                c.rect(x, y, w, h, (255, 255, 255))
            for x, y, r in PILLARS:
                c.circle(x, y, r, (255, 255, 255))
            for x, y, size, rot in CRATES:
                c.rect(x - size / 2, y - size / 2, size, size, (255, 255, 255), rotation=rot)
        frame = self.frame
        frame.begin((0.0, 0.0, 0.0))
        lt.render(frame.scene_fbo, self._lights(), ambient=(80, 92, 130), ambient_intensity=2.2)
        c.begin(frame.scene_fbo, self.size, linear=True)
        for x, y in TORCHES:
            px, py = self.P(x, y)
            c.circle(px, py, 9 * s, (90, 60, 40), border=3 * s, border_color=(50, 34, 24))
            c.glow(px, py, 60 * s, (255, 140, 60, 70), intensity=2.0)
        sx, sy = self.P(*SPOT)
        c.glow(sx, sy, 18 * s, (160, 200, 255, 200), intensity=6.0)
        if self.lantern:
            c.glow(*self.mouse, 14 * s, (230, 240, 255, 220), intensity=5.0)
        c.end()
        self.ps.draw(frame.scene_fbo, self.size)
        frame.end(self.window.screen)


if __name__ == "__main__":
    run(LitRoom)

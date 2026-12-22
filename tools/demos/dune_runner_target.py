"""Dune Runner remake: the target scene for the Direction phase (docs/remakes/dune-runner.md).

    python tools/demos/dune_runner_target.py

The fox leaps a cactus at dusk while a drone comes in at head height, the sun
setting ahead of it behind the dunes. Everything is the engine and everything
is made in code: no downloaded assets.

Keys: Space jump, Down duck, Left/Right change speed, H hides the HUD.
``--look`` picks a time of day: dusk (default), dawn, day or night; ``--look cast`` lines up the fox's
poses and every obstacle at its size in the game, with a sinkhole, under the midday sun.
"""

from __future__ import annotations

import math

import numpy as np
import pygame
from common import Demo, run

from arcadium.engine import Frame, mesh
from arcadium.engine import math3d as m3
from arcadium.engine.renderer3d import Camera, Fog, PointLight, Renderer3D
from arcadium.games.dune_runner.art3d import (DRONE_HEIGHTS, DUNE_PERIOD, LOOKS, PIT_MARGIN, Art, environment,
                                              pit_data, strip_data)

LOOK = {k.key: k for k in LOOKS}
VIEW_W = 12.8                    # metres of run across the screen, as in the classic window (1280 px)
FOX_AT = 0.2                     # the fox's place across the screen, from the left (250 of 1280 px)


def camera(aspect: float, fox_x: float = 0.0) -> Camera:
    """A side view that keeps 12.8 m of run in frame, the fox a fifth of the way in, the sand low on screen."""
    dist = 11.6
    half_w = VIEW_W / 2
    fov_y = math.degrees(2 * math.atan(half_w / dist / aspect))
    cx = fox_x + VIEW_W * (0.5 - FOX_AT)
    # level, 1.95 m up: the sand line sits about 78 % of the way down, as in the classic window
    return Camera(position=(cx, 1.95, dist), target=(cx, 1.95, 0.0), fov=fov_y, near=0.3, far=3000.0)


class Target(Demo):
    title = "Dune Runner · target scene"
    help_lines = ("Space jump · Down duck · Left/Right speed · H hide HUD",)

    def setup(self):
        ctx = self.ctx
        key = getattr(getattr(self, "args", None), "look", None) or "dusk"
        self.cast = key == "cast"
        self.look = LOOK["day" if self.cast else key]
        look = self.look
        self.frame = Frame(ctx, self.size)
        self.frame.post.update(bloom=0.08, threshold=1.0, vignette=0.3, contrast=1.04)
        self.frame.post.update(look.post)
        self.r = Renderer3D(ctx, self.size, shadow_size=2048, cascades=2)
        self.r.shadow_distance = 30.0
        self.env = environment(ctx, look)
        self.art = Art(ctx)
        self.art.tint(look, look, 0.0)
        self.dist = 37.0
        self.speed = 8.0
        self.y = 0.95                       # the fox mid-jump, high over the cactus
        self.vy = 0.6
        self.t = 0.0
        self.hud = True
        self.ducking = False
        # a sinkhole ahead, fixed in the world (the strip is built in world metres and drawn at -dist)
        self.hole_x, self.hole_w = 45.4, 1.92
        cut = (self.hole_x - self.hole_w / 2 - PIT_MARGIN, self.hole_x + self.hole_w / 2 + PIT_MARGIN)
        self.world_strip = mesh.Mesh(ctx, strip_data(0.0, 6000.0, [cut]))
        self.hole = {k: mesh.Mesh(ctx, v) for k, v in pit_data(self.hole_w, u0=self.hole_x).items()}
        if self.cast:                        # the lineup's ground, with a sinkhole cut into it
            self.pit_x, self.pit_w = 12.65, 1.92
            cut = (self.pit_x - self.pit_w / 2 - PIT_MARGIN, self.pit_x + self.pit_w / 2 + PIT_MARGIN)
            self.cast_strip = mesh.Mesh(ctx, strip_data(-30, 50, [cut]))
            self.pit = {k: mesh.Mesh(ctx, v) for k, v in pit_data(self.pit_w, u0=self.pit_x).items()}

    def event(self, e):
        if e.type in (pygame.KEYDOWN, pygame.KEYUP) and e.key == pygame.K_DOWN:
            self.ducking = e.type == pygame.KEYDOWN
        if e.type == pygame.KEYDOWN:
            if e.key in (pygame.K_SPACE, pygame.K_UP) and self.y <= 0:
                self.vy = 8.8
            elif e.key == pygame.K_RIGHT:
                self.speed = min(11.4, self.speed + 1)
            elif e.key == pygame.K_LEFT:
                self.speed = max(3.6, self.speed - 1)
            elif e.key == pygame.K_h:
                self.hud = not self.hud

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        if self.args.headless:
            return                           # the picture is the moment set up above
        self.dist += self.speed * dt
        self.t += dt * (0.9 + self.speed * 0.16)
        if self.y > 0 or self.vy > 0:
            self.vy -= 27.0 * dt
            self.y = max(0.0, self.y + self.vy * dt)
            if self.y == 0.0:
                self.vy = 0.0

    def stats(self):
        return [f"{self.speed * 3.6:.0f} km/h · {self.r.stats.get('drawn', 0)} draws"]

    # ---------------------------------------------------------------- drawing
    def draw(self):
        if self.cast:
            return self._draw_cast()
        r, art, look = self.r, self.art, self.look
        w, h = self.size
        cam = camera(w / h)
        lights = []
        if look.night:
            lights.append(PointLight((0.1, self.y + 0.5, 0.25), (60, 230, 220), 0.2, 1.2))   # the scarf, softly
        drone_x = 6.4
        lights.append(PointLight((drone_x - 0.36, DRONE_HEIGHTS["drone_mid"], 0.1), (255, 70, 90), 0.3, 1.0))
        r.begin(cam, self.env, lights=lights,
                fog=Fog(density=look.density, height_falloff=0.08, color=look.fog, sun_scatter=0.7, max_opacity=0.92),
                time=self.time)
        off = self.dist % DUNE_PERIOD
        for k in (-1, 0, 1):
            r.draw(art.terrain, art.sand, m3.translate(k * DUNE_PERIOD - off, 0, 0))
        r.draw(self.world_strip, art.strip_mat, m3.translate(-self.dist, 0, 0))
        at = m3.translate(self.hole_x - self.dist, 0, 0)
        r.draw(self.hole["collar"], art.strip_mat, at)
        r.draw(self.hole["walls"], art.pit_wall, at)
        r.draw(self.hole["floor"], art.pit_floor, at)
        if look.night:                       # the moon, high over the dunes ahead
            r.draw(art.moon, art.moon_mat, m3.translate(cam.position[0] + 367, 270, -1500) @ m3.scale(34))
        for i, mesa in enumerate(art.mesas):
            r.draw(mesa, art.mesa, m3.translate(-260 + i * 140 - (self.dist * 0.02) % 140, -4, -380 - 90 * (i % 2)))
        # the run: a spire just passed, the cactus under the fox, a drone coming in, a sinkhole beyond it
        r.draw(art.obstacles["spire_s"], art.rock, m3.translate(-2.4, 0, 0))
        r.draw(art.obstacles["cactus_a"], art.cactus, m3.translate(0.35, 0, 0))
        r.draw(art.flower, art.flower_mat, m3.translate(0.35, 0.85, 0))
        self._drone(r, drone_x, "drone_mid")
        # pebbles along the verge, for scale
        rng = np.random.default_rng(4)
        for _ in range(26):
            px = rng.uniform(-8, 20) - (self.dist % 28.0)
            pz = rng.uniform(-3.5, 3.5)
            if abs(pz) < 0.6 or abs(px - (self.hole_x - self.dist)) < self.hole_w / 2 + 0.6:
                continue
            r.draw(art.rock_pebble, art.rock, m3.translate(px, 0, pz) @ m3.rotate_y(rng.uniform(0, 6))
                   @ m3.scale(rng.uniform(0.6, 1.6)))
        # the fox
        kind = "jump" if self.y > 0.01 else ("duck" if self.ducking else "run")
        glow = 1.0 if look.night else look.scarf_glow
        for mesh_, mat, m in art.fox.pose(kind, self.t, self.vy, self.speed / 11.4, glow):
            r.draw(mesh_, mat, m3.translate(0, self.y, 0) @ m)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud:
            self._hud()

    # the lineup, left to right: (label, x)
    CAST = (("Run", 0.0), ("Jump", 1.0), ("Duck", 2.0), ("Spire", 3.15), ("Tall spire", 3.85), ("Twin", 4.85),
            ("Ridge", 6.25), ("Cactus", 7.55), ("Saguaro", 8.3), ("Drone · duck", 9.55), ("Skimmer · jump", 10.75),
            ("Sinkhole · hold jump", 12.65))

    def _cast_camera(self, aspect):
        cx, width, dist = 6.55, 15.2, 12.0
        fov_y = math.degrees(2 * math.atan(width / 2 / dist / aspect))
        return Camera(position=(cx, 2.0, dist), target=(cx, 1.45, 0.0), fov=fov_y, near=0.3, far=3000.0)

    def _draw_cast(self):
        r, art, look = self.r, self.art, self.look
        w, h = self.size
        cam = self._cast_camera(w / h)
        r.begin(cam, self.env, fog=Fog(density=look.density, height_falloff=0.08, color=look.fog, sun_scatter=0.7,
                                       max_opacity=0.92), time=self.time)
        r.draw(art.terrain, art.sand, m3.translate(8, 0, 0))
        r.draw(art.terrain, art.sand, m3.translate(8 - DUNE_PERIOD, 0, 0))
        r.draw(self.cast_strip, art.strip_mat, np.eye(4, dtype=np.float32))
        for i, mesa in enumerate(art.mesas):
            r.draw(mesa, art.mesa, m3.translate(-260 + i * 140, -4, -380 - 90 * (i % 2)))
        x = dict(self.CAST)
        for kind, t, y, vy in (("run", 0.15, 0.0, 0.0), ("jump", 0.0, 0.45, 2.0), ("duck", 0.3, 0.0, 0.0)):
            ox = x[kind.title()]
            for mesh_, mat, m in art.fox.pose(kind, t, vy, 0.8):
                r.draw(mesh_, mat, m3.translate(ox, y, 0) @ m)
        for kind, label in (("spire_s", "Spire"), ("spire_t", "Tall spire"), ("spire_2", "Twin"),
                            ("spire_3", "Ridge"), ("cactus_s", "Cactus"), ("cactus_a", "Saguaro")):
            mat = art.cactus if kind.startswith("cactus") else art.rock
            r.draw(art.obstacles[kind], mat, m3.translate(x[label], 0, 0))
        r.draw(art.flower, art.flower_mat, m3.translate(x["Saguaro"], 0.85, 0))
        r.draw(art.flower, art.flower_mat, m3.translate(x["Cactus"], 0.65, 0))
        self._drone(r, x["Drone · duck"], "drone_mid")
        self._drone(r, x["Skimmer · jump"], "drone_low")
        at = m3.translate(self.pit_x, 0, 0)
        r.draw(self.pit["collar"], art.strip_mat, at)
        r.draw(self.pit["walls"], art.pit_wall, at)
        r.draw(self.pit["floor"], art.pit_floor, at)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        self._cast_labels(cam)

    def _cast_labels(self, cam):
        from arcadium.engine.canvas import Canvas
        from arcadium.shell import kit

        if not hasattr(self, "_canvas"):
            self._canvas = Canvas(self.ctx)
        c = self._canvas
        w, h = self.size
        k = h / 1080
        c.begin(self.window.screen, self.size, scale=k)
        mvp = cam.projection(w / h) @ cam.view()
        for i, (label, x) in enumerate(self.CAST):
            p = mvp @ np.array([x, -0.12, 0.0, 1.0])
            sx, sy = (p[0] / p[3] * 0.5 + 0.5) * w / k, (0.5 - p[1] / p[3] * 0.5) * h / k + (34 if i % 2 else 0)
            tw = c.measure(label, 22, "semibold") + 28
            c.rect(sx - tw / 2, sy + 8, tw, 38, (16, 12, 20, 190), radius=19)
            c.text(label, sx, sy + 27, 22, kit.TEXT, weight="semibold", align="center", anchor="middle")
        c.end()

    def _drone(self, r, x, kind):
        at = m3.translate(x, DRONE_HEIGHTS[kind], 0)
        for mesh_, mat, m, tint in self.art.drone(kind, self.time):
            r.draw(mesh_, mat, at @ m, tint=tint)

    def _hud(self):
        from arcadium.engine.canvas import Canvas
        from arcadium.shell import kit

        if not hasattr(self, "_canvas"):
            self._canvas = Canvas(self.ctx)
        c = self._canvas
        w, h = self.size
        k = h / 1080
        W = w / k
        c.begin(self.window.screen, self.size, scale=k)
        amber, teal = (255, 176, 92), (60, 226, 214)
        # top left: speed, and the time of day as a sun travelling its arc towards night
        kit.glass(c, 48, 40, 400, 150)
        c.text(f"{self.speed * 3.6:.0f}", 76, 104, 54, kit.TEXT, weight="bold")
        c.text("KM/H", 76 + c.measure(f"{self.speed * 3.6:.0f}", 54, "bold") + 12, 104, 18, kit.DIM,
               weight="semibold", tracking=0.12)
        c.rect(250, 82, 150, 8, (255, 255, 255, 40), radius=4)
        c.rect(250, 82, 150 * self.speed / 11.4, 8, amber, radius=4)
        c.text(self.look.name.upper(), 76, 146, 17, amber, weight="semibold", tracking=0.12)
        c.text("NIGHT IN 0:24", 420, 146, 15, kit.DIM, weight="semibold", align="right", tracking=0.08)
        cx0, cx1, base = 80.0, 416.0, 176.0
        for i in range(41):
            u = i / 40
            c.circle(cx0 + (cx1 - cx0) * u, base - math.sin(u * math.pi) * 14, 1.5, (255, 255, 255, 70))
        u = 0.82
        c.circle(cx0 + (cx1 - cx0) * u, base - math.sin(u * math.pi) * 14, 7, amber)
        # top centre: distance and best; top right: the active code
        c.text("DISTANCE", W / 2, 66, 19, kit.DIM, weight="semibold", align="center", tracking=0.14)
        c.text("1,284", W / 2, 144, 80, kit.TEXT, weight="bold", align="center", shadow=(0, 6, 18, (0, 0, 0, 140)))
        c.text("Best  2,960", W / 2, 182, 19, kit.DIM, align="center")
        right = W - 48
        pill = c.measure("TURBO", 20, "bold") + 44
        c.rect(right - pill, 48, pill, 40, (*teal, 230), radius=20)
        c.text("TURBO", right - pill / 2, 68, 20, (10, 30, 34), weight="bold", align="center", anchor="middle")
        c.end()


if __name__ == "__main__":
    run(Target)

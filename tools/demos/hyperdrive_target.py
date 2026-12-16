"""Hyperdrive remake: the target scene for the Direction phase (docs/remakes/hyperdrive.md).

    python tools/demos/hyperdrive_target.py

The ship banks low over a glowing grid towards a gap in a wall of light, past
outlined blocks, with a trail of orbs leading the way. Everything is the engine
and everything is made in code: no downloaded assets.

Keys: Left/Right steer, Up/Down change speed, H hides the HUD.
``--look`` picks a sector: dusk (default), emerald, solar, ice or abyss.
"""

from __future__ import annotations

import math

import numpy as np
import pygame
from common import Demo, run

from arcadium.engine import Frame
from arcadium.engine import math3d as m3
from arcadium.engine.environment import Environment
from arcadium.engine.renderer3d import Camera, Fog, PointLight, Renderer3D
from arcadium.games.hyperdrive.art3d import SECTORS, Art, lin

LOOKS = {s.key: s for s in SECTORS}
WALL = 9.8


class Target(Demo):
    title = "Hyperdrive · target scene"
    help_lines = ("Left/Right steer · Up/Down speed · H hide HUD",)

    def setup(self):
        ctx = self.ctx
        self.sector = LOOKS[getattr(getattr(self, "args", None), "look", None) or "dusk"]
        s = self.sector
        self.frame = Frame(ctx, self.size)
        self.frame.post.update(bloom=0.1, threshold=1.0, vignette=0.36, contrast=1.05)
        self.frame.post.update(s.post)
        self.r = Renderer3D(ctx, self.size, shadow_size=1024, cascades=0)
        self.r.reflection_plane = 0.0 if s.mirror > 0 else None
        self.env = Environment.night(ctx, zenith=s.zenith, horizon=s.horizon, glow=s.glow, ground=s.floor,
                                     moon_intensity=0.15, moon_elevation=math.radians(55), stars=s.stars,
                                     size=(1024, 512), samples=48)
        self.art = Art(ctx)
        self.mats = self.art.sector(s)
        self.dist = 0.0
        self.speed = 42.0
        self.x = -0.9
        self.vx = 0.0
        self.steer = 0.0
        self.hud = True
        self.rng = np.random.default_rng(7)
        self._layout()

    def _layout(self):
        """Where everything stands: the hazards ahead and the sector's own scenery."""
        rng = self.rng
        obs = self.obstacles = []
        obs += [("cube", 3.4, -13.0, 1.7), ("pyramid", -5.2, -19.0, 2.2), ("pillar", 5.8, -27.0, 5.0)]
        gap_c, gap_w = -1.6, 5.0
        for x1, x2 in ((-WALL, gap_c - gap_w / 2), (gap_c + gap_w / 2, WALL)):
            obs.append(("bar", (x1 + x2) / 2, -40.0, 2.0, (x2 - x1)))
        for k, (z, c) in enumerate(((-72.0, 3.0), (-96.0, -3.3))):
            for x1, x2 in ((-WALL, c - 2.2), (c + 2.2, WALL)):
                obs.append(("bar", (x1 + x2) / 2, z, 1.7, (x2 - x1)))
            del k
        for _ in range(14):
            obs.append((str(rng.choice(["cube", "pyramid", "pillar"])), rng.uniform(-6, 6), rng.uniform(-260, -150),
                        2.0))
        self.gap = (gap_c, gap_w)
        self.orbs = [(-0.9 + (gap_c + 0.9) * k * k * (3 - 2 * k), -6.0 - 30.0 * k) for k in (0.15, 0.4, 0.65, 0.9)]
        sc = self.sector.scenery
        self.props = []
        if sc == "monoliths":
            for _ in range(46):
                side = rng.choice((-1, 1))
                h = rng.uniform(25, 120)
                self.props.append((side * rng.uniform(30, 260), rng.uniform(-1100, -60), rng.uniform(5, 14), h))
        elif sc == "crystals":
            for _ in range(70):
                side = rng.choice((-1, 1))
                self.props.append((side * rng.uniform(18, 220), rng.uniform(-900, -20), rng.uniform(2, 9),
                                   rng.uniform(4, 34)))
        elif sc == "rings":
            for i in range(7):
                self.props.append((rng.uniform(-260, 260), -260 - i * 140, rng.uniform(30, 90), rng.uniform(20, 120)))
        elif sc == "corona":
            for _ in range(5):
                self.props.append((rng.uniform(-500, 500), -700 - rng.uniform(0, 200), rng.uniform(60, 160),
                                   rng.uniform(-0.6, 0.6)))

    def event(self, e):
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_UP:
                self.speed = min(80.0, self.speed + 6)
            elif e.key == pygame.K_DOWN:
                self.speed = max(10.0, self.speed - 6)
            elif e.key == pygame.K_h:
                self.hud = not self.hud

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        keys = pygame.key.get_pressed()
        want = (keys[pygame.K_RIGHT] - keys[pygame.K_LEFT]) * 13.0
        self.vx += (want - self.vx) * min(1.0, dt * 10)
        self.x = max(-6.2, min(6.2, self.x + self.vx * dt))
        self.steer += ((self.vx / 13.0 if want else -0.35) - self.steer) * min(1.0, dt * 8)
        self.dist = (self.dist + self.speed * dt) % 40.0

    def stats(self):
        return [f"{self.speed * 3.6:.0f} km/h · {self.r.stats.get('drawn', 0)} draws"]

    # ---------------------------------------------------------------- drawing
    def draw(self):
        r, art, mats, s = self.r, self.art, self.mats, self.sector
        z0 = -self.dist                                     # the world streams past; the ship stays near z = 0
        ship = m3.translate(self.x, 0.85, 0.0) @ m3.rotate_z(-self.steer * 0.45) @ m3.rotate_x(0.04)
        eye = (self.x * 0.55, 2.25, 6.0)
        cam = Camera(position=eye, target=(self.x * 0.8, 1.0, -14.0), up=(math.sin(-self.steer * 0.04), 1, 0),
                     fov=58 + 8 * min(1.0, self.speed / 80), near=0.2, far=2200.0)
        lights = [PointLight((self.x, 0.4, 1.3), s.accent, 6.0, 7.0),
                  PointLight((self.x, 3.0, 2.6), (255, 255, 255), 30.0, 9.0)]        # a key light on the ship
        for ox, oz in self.orbs:
            lights.append(PointLight((ox, 0.9, oz + z0), s.orb, 3.0, 6.0))
        gc, gw = self.gap
        for gx in (gc - gw / 2, gc + gw / 2):
            lights.append(PointLight((gx, 2.4, -40.0 + z0), s.obs[0], 14.0, 12.0))
        r.begin(cam, self.env, lights=lights,
                fog=Fog(density=s.density, height_falloff=0.02, color=s.fog, sun_scatter=0.3, max_opacity=0.97),
                time=self.time)
        # the floor follows the ship, snapped to its grid so the lines stay put in the world
        r.draw(art.floor, mats["floor"], m3.translate(0, 0, -480 + (z0 % 4.0)))
        self._scenery(r, z0)
        self._hazards(r, z0)
        self._ship(r, ship)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud:
            self._hud()

    def _hazards(self, r, z0):
        art, mats, s = self.art, self.mats, self.sector
        groups: dict = {}
        for item in self.obstacles:
            kind, x, z = item[0], item[1], item[2] + z0
            if kind == "bar":
                h, w = item[3], item[4]
                m = m3.translate(x, h / 2, z) @ m3.scale(w, h, 1.6)
                groups.setdefault(("cube", 1), []).append(m)
            elif kind == "cube":
                groups.setdefault(("cube", 0), []).append(m3.translate(x, 0.85, z) @ m3.scale(1.7))
            elif kind == "pyramid":
                groups.setdefault(("pyramid", 1), []).append(m3.translate(x, 0.0, z) @ m3.scale(1.9, 2.3, 1.9))
            else:
                groups.setdefault(("cube", 2), []).append(m3.translate(x, 2.5, z) @ m3.scale(1.3, 5.0, 1.3))
        for (mesh_name, ci), mats_ in groups.items():
            mesh_ = art.cube if mesh_name == "cube" else art.pyramid
            r.draw_instanced(mesh_, mats["block"], mats_, [lin(s.obs[ci], 1.0)] * len(mats_))
        # pylons of light mark the gap
        gc, gw = self.gap
        for gx in (gc - gw / 2, gc + gw / 2):
            r.draw(art.cube, art.glow, m3.translate(gx, 1.6, -40.0 + z0) @ m3.scale(0.18, 3.2, 1.7),
                   tint=lin(s.obs[0], 1.0))
        orbs = [m3.translate(ox, 0.9, oz + z0) @ m3.scale(0.9) for ox, oz in self.orbs]
        r.draw_instanced(art.orb, art.glow, orbs, [lin(s.orb, 1.4)] * len(orbs))

    def _ship(self, r, m):
        art, s = self.art, self.sector
        ship = art.ship
        r.draw(ship.hull, art.hull_mat, m)
        r.draw(ship.canopy, art.canopy_mat, m)
        r.draw(ship.wings, art.wing_mat, m)
        r.draw(art.cube, art.glow, m @ ship.spine, tint=lin(s.accent, 1.2))
        for e in ship.engines:
            r.draw(art.cylinder, art.glow, m @ e, tint=lin(s.accent, 1.6))
        for t in ship.tips:
            r.draw(art.cube, art.glow, m @ t, tint=lin(s.accent, 1.2))
        # the exhaust: a fading line of light behind each engine
        trail = []
        tints = []
        for sx in (-0.3, 0.3):
            for k in range(2):
                trail.append(m @ m3.translate(sx, 0.05, 1.32 + k * 0.22) @ m3.scale(0.11 - k * 0.04, 0.07, 0.22))
                tints.append(lin(s.accent, 1.1 * (1 - k / 2)))
        r.draw_instanced(art.cube, art.glow, trail, tints)

    def _scenery(self, r, z0):
        art, mats, s = self.art, self.mats, self.sector
        sc = s.scenery
        if "sun" in mats:
            size = 420 if sc == "ridges" else 760
            y = 110 if sc == "ridges" else 150
            r.draw(art.card, mats["sun"], m3.translate(0, y, -1500) @ m3.scale(size, size, 1))
        if sc == "ridges":
            r.draw(art.ridges[0], mats["ridge"], m3.translate(120, 0, -700))
            r.draw(art.ridges[1], mats["ridge"], m3.translate(-200, 0, -980) @ m3.scale(1.4, 1.6, 1.0))
        elif sc == "monoliths":
            ms = [m3.translate(x, h / 2 - 2, z + z0 * 0.0) @ m3.scale(w, h, w) for x, z, w, h in self.props]
            r.draw_instanced(art.cube, mats["monolith"], ms)
        elif sc == "crystals":
            ms = [m3.translate(x, -0.5, z) @ m3.rotate_y(x * 0.3) @ m3.scale(w, h, w) for x, z, w, h in self.props]
            r.draw_instanced(art.crystal, mats["crystal"], ms)
            for i, mat in enumerate(mats["aurora"]):
                r.draw(art.card, mat, m3.translate(-150 + i * 380, 190 + i * 30, -1300 - i * 120)
                       @ m3.rotate_y(0.25 - i * 0.5) @ m3.scale(900, 260, 1))
        elif sc == "rings":
            ms = [m3.translate(x, y + 40, z) @ m3.rotate_x(math.pi / 2 + 0.3 * math.sin(i)) @ m3.rotate_z(0.4 * i)
                  @ m3.scale(rad) for i, (x, z, rad, y) in enumerate(self.props)]
            r.draw_instanced(art.torus, mats["ring"], ms)
        elif sc == "corona":
            ms = [m3.translate(x, -20, z) @ m3.rotate_y(tilt) @ m3.scale(rad) for x, z, rad, tilt in self.props]
            r.draw_instanced(art.torus, mats["flare"], ms)

    def _hud(self):
        from arcadium.engine.canvas import Canvas
        from arcadium.shell import kit

        if not hasattr(self, "_canvas"):
            self._canvas = Canvas(self.ctx)
        c = self._canvas
        s = self.sector
        w, h = self.size
        k = h / 1080
        W = w / k
        c.begin(self.window.screen, self.size, scale=k)
        # sector card with the time left in this sector
        kit.glass(c, 48, 40, 420, 112)
        c.text("SECTOR 2", 76, 80, 19, s.grid, weight="semibold", tracking=0.12)
        c.text("CORRIDORS", 448 - 28, 80, 16, kit.DIM, weight="semibold", align="right", tracking=0.08)
        c.text(s.name, 76, 118, 30, kit.TEXT, weight="bold")
        c.rect(76, 132, 364, 6, (255, 255, 255, 40), radius=3)
        c.rect(76, 132, 364 * 0.58, 6, s.grid, radius=3)
        # score
        c.text("SCORE", W / 2, 66, 19, kit.DIM, weight="semibold", align="center", tracking=0.14)
        c.text("48,320", W / 2, 144, 80, kit.TEXT, weight="bold", align="center", shadow=(0, 6, 18, (0, 0, 0, 140)))
        # near-miss chain and orbs
        right = W - 48
        c.text("NEAR MISSES", right, 66, 19, kit.DIM, weight="semibold", align="right", tracking=0.14)
        c.text("27", right, 118, 46, kit.TEXT, weight="bold", align="right")
        pill = c.measure("×4 KNIFE EDGE", 22, "bold") + 44
        c.rect(right - pill, 138, pill, 44, (*s.obs[1], 230), radius=22)
        c.text("×4 KNIFE EDGE", right - pill / 2, 160, 22, (20, 8, 20), weight="bold", align="center", anchor="middle")
        # speed and boost
        cx, cy = W - 210, 900
        c.text(f"{self.speed * 3.6:.0f}", cx, cy + 18, 76, kit.TEXT, weight="bold", align="center")
        c.text("KM/H", cx, cy + 58, 20, kit.DIM, weight="semibold", align="center", tracking=0.12)
        c.rect(cx - 120, cy + 84, 240, 8, (255, 255, 255, 40), radius=4)
        c.rect(cx - 120, cy + 84, 240 * 0.7, 8, s.orb, radius=4)
        c.text("BOOST", cx, cy + 118, 18, kit.DIM, weight="semibold", align="center", tracking=0.12)
        c.end()


if __name__ == "__main__":
    run(Target)

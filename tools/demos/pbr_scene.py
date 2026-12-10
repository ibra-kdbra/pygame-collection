"""Engine 3D demo: physically based materials, sky lighting, cascaded shadows, ambient occlusion and fog.

    python tools/demos/pbr_scene.py

Drag with the mouse to orbit, wheel to zoom (the camera drifts on its own until you touch it).
1-4: noon, afternoon, golden hour, sunset. O: ambient occlusion. H: shadows. G: fog.
"""

from __future__ import annotations

import math

import pygame
from common import Demo, run

from arcadium.engine import Frame, mesh, procedural, textures
from arcadium.engine import math3d as m3
from arcadium.engine.environment import Environment
from arcadium.engine.material import Material
from arcadium.engine.renderer3d import Camera, Fog, PointLight, Renderer3D

TIMES = {pygame.K_1: ("noon", 55.0), pygame.K_2: ("afternoon", 28.0), pygame.K_3: ("golden hour", 10.0),
         pygame.K_4: ("sunset", 3.0)}


class PbrScene(Demo):
    title = "Arcadium engine · PBR scene"
    help_lines = ("Drag: orbit · wheel: zoom · 1-4 time of day · O occlusion · H shadows · G fog",)

    def setup(self):
        ctx = self.ctx
        self.frame = Frame(ctx, self.size)
        self.frame.post.update(bloom=0.05, vignette=0.3)
        self.r = Renderer3D(ctx, self.size, shadow_size=2048, cascades=3)
        self.time_name, elev = "afternoon", 28.0
        self.env = self._sky(elev)
        tile_c, tile_h = procedural.stone_tiles(512, 512, tiles=2, base=(150, 146, 140), seed=4)
        self.ground_mat = Material(
            "ground", base_color_tex=textures.from_array(ctx, tile_c, repeat=True),
            normal_tex=textures.from_array(ctx, textures.normal_map_from_height(tile_h, 4.0), srgb=False,
                                           repeat=True), roughness=0.85, uv_scale=(0.25, 0.25))
        brick_c, brick_h = procedural.bricks(512, 512, rows=8, cols=4, base=(150, 96, 76), seed=2)
        self.brick_mat = Material(
            "brick", base_color_tex=textures.from_array(ctx, brick_c, repeat=True),
            normal_tex=textures.from_array(ctx, textures.normal_map_from_height(brick_h, 5.0), srgb=False,
                                           repeat=True), roughness=0.9)
        self.meshes = {
            "ground": mesh.Mesh(ctx, mesh.plane(600, 600)),
            "ball": mesh.Mesh(ctx, mesh.sphere(0.6, 64, 32)),
            "cube": mesh.Mesh(ctx, mesh.box(1.6, 1.6, 1.6)),
            "wall": mesh.Mesh(ctx, mesh.box(6.0, 2.4, 0.5, uv_scale=0.5)),
            "ring": mesh.Mesh(ctx, mesh.torus(0.9, 0.12, 96, 24)),
            "pillar": mesh.Mesh(ctx, mesh.cylinder(0.35, 3.0, 48)),
        }
        self.plastic = [Material(f"plastic{i}", base_color=(200, 40, 40), roughness=0.05 + i * 0.22)
                        for i in range(5)]
        self.gold = [Material(f"gold{i}", base_color=(255, 200, 110), roughness=0.05 + i * 0.22, metallic=1.0)
                     for i in range(5)]
        self.concrete = Material("concrete", base_color=(170, 168, 160), roughness=0.7)
        self.neon = Material("neon", base_color=(10, 10, 12), emissive=(0, 110, 255), emissive_strength=3.0,
                             roughness=0.3)
        self.marble = Material("marble", base_color=(225, 222, 214), roughness=0.25)
        self.yaw, self.pitch, self.dist = 0.0, 0.3, 7.8
        self.dragging = False
        self.auto = True
        self.fog = True

    def _sky(self, elevation):
        return Environment.sky(self.ctx, elevation=math.radians(elevation), azimuth=math.radians(-35),
                               size=(1024, 512), samples=64)

    def event(self, e):
        if e.type == pygame.KEYDOWN:
            if e.key in TIMES:
                self.time_name, elev = TIMES[e.key]
                self.env.release()
                self.env = self._sky(elev)
            elif e.key == pygame.K_o:
                self.r.ssao = not self.r.ssao
            elif e.key == pygame.K_h:
                self.r.cascades = 0 if self.r.cascades else 3
            elif e.key == pygame.K_g:
                self.fog = not self.fog
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            self.dragging, self.auto = True, False
        elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
            self.dragging = False
        elif e.type == pygame.MOUSEMOTION and self.dragging:
            self.yaw -= e.rel[0] * 0.006
            self.pitch = max(0.05, min(1.3, self.pitch + e.rel[1] * 0.004))
        elif e.type == pygame.MOUSEWHEEL:
            self.dist = max(3.0, min(30.0, self.dist * (0.9 if e.y > 0 else 1.1)))
            self.auto = False

    def stats(self):
        st = self.r.stats
        return [f"{self.time_name} · shadows {'on' if self.r.cascades else 'off'} · occlusion "
                f"{'on' if self.r.ssao else 'off'} · fog {'on' if self.fog else 'off'} · "
                f"{st.get('drawn', 0)} draws, {st.get('shadow_drawn', 0)} shadow draws"]

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        if self.auto:
            self.yaw = 0.35 * math.sin(self.time * 0.15)

    def draw(self):
        r, me = self.r, self.meshes
        target = (0.0, 0.9, -0.8)
        eye = (target[0] + math.sin(self.yaw) * math.cos(self.pitch) * self.dist,
               target[1] + math.sin(self.pitch) * self.dist,
               target[2] + math.cos(self.yaw) * math.cos(self.pitch) * self.dist)
        cam = Camera(position=eye, target=target, fov=50, near=0.1, far=400)
        r.begin(cam, self.env, lights=[PointLight((2.6, 1.0, 1.4), (255, 120, 60), 6.0, 6.0)],
                fog=Fog(density=0.012, height_falloff=0.15) if self.fog else None, time=self.time)
        r.draw(me["ground"], self.ground_mat)
        for i in range(5):
            r.draw(me["ball"], self.plastic[i], m3.translate(-3.2 + i * 1.6, 0.6, 0.0))
            r.draw(me["ball"], self.gold[i], m3.translate(-3.2 + i * 1.6, 0.6, -2.0))
        r.draw(me["cube"], self.concrete, m3.translate(-4.6, 0.8, 1.6) @ m3.rotate_y(0.5))
        r.draw(me["wall"], self.brick_mat, m3.translate(1.0, 1.2, -4.5))
        r.draw(me["ring"], self.neon, m3.translate(4.2, 1.2, 0.8) @ m3.rotate_x(math.pi / 2)
               @ m3.rotate_z(self.time * 0.6))
        r.draw_instanced(me["pillar"], self.marble, [m3.translate(-6 + 3 * k, 1.5, -9.0) for k in range(5)])
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)


if __name__ == "__main__":
    run(PbrScene)

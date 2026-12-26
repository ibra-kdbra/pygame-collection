"""Hex Pulse, second direction: the five places a run falls through (docs/remakes/hex-pulse.md).

    python tools/demos/hex_pulse_target.py --look foundry

The rings close in over the same six-sided floor everywhere; what they are made of, what stands round the floor and
where the light comes from is another place each time. Everything is the engine and made in code.

``--look`` picks a place: lacquer (default), clockwork, ice, foundry or above. Keys: 1 to 5 change the place.
"""

from __future__ import annotations

import math

import numpy as np
import pygame
from common import Demo, run

from arcadium.engine import Frame, mesh
from arcadium.engine import math3d as m3
from arcadium.engine.material import Material
from arcadium.engine.renderer3d import Camera, PointLight, Renderer3D
from arcadium.games.hex_pulse.places import FLOOR, SIXTH, Place, band, craft
from arcadium.games.hex_pulse.track import PLACES

LOOKS = PLACES
ORBIT = 2.05


class Target(Demo):
    title = "Hex Pulse · the places"
    help_lines = ("1 to 5 change the place",)
    # what is on the floor: (distance, thickness, open sides)
    WALLS = ((1.95, 0.75, (4,)), (4.3, 0.75, (3, 4)), (6.7, 0.75, (0, 2, 3)), (9.0, 0.75, (2, 5)))

    def setup(self):
        self.frame = Frame(self.ctx, self.size)
        self.r = None
        self.places: dict = {}
        self.box = mesh.Mesh(self.ctx, mesh.box())
        self.gem = mesh.Mesh(self.ctx, mesh.merge([mesh.cylinder(0.34, 0.5, 6)]))
        self.orb = mesh.Mesh(self.ctx, mesh.sphere(0.5, 32, 16))
        self.hull = mesh.Mesh(self.ctx, craft())
        self.white = Material("craft", base_color=(246, 247, 250), roughness=0.22, emissive=(255, 255, 255), emissive_strength=0.18)
        self.engine = Material("engine", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=5.0)
        self.live: list = []
        self.turn, self.angle, self.walls = 0.16, 4.5 * SIXTH + 0.05, self.WALLS
        self.dead = False
        self.pulse = 0.0
        self.go(getattr(self.args, "look", None) or "lacquer")

    def go(self, name):
        if name not in self.places:
            self.places[name] = Place(self.ctx, name)
        self.p = p = self.places[name]
        if self.r is not None:
            self.r.release()
        self.r = Renderer3D(self.ctx, self.size, shadow_size=2048, cascades=p.shadow)
        self.r.reflection_plane = p.mirror
        self.r.shadow_distance = 60.0
        self.r.ssao_radius = 0.6

    def event(self, e):
        if e.type == pygame.KEYDOWN and pygame.K_1 <= e.key <= pygame.K_5:
            self.go(LOOKS[e.key - pygame.K_1])

    def draw(self):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        for m in self.live:
            m.release()
        self.live = []
        p, r = self.p, self.r
        self.frame.post.update({"bloom": 0.06, "contrast": 1.0, "exposure": 1.0, "vignette": 0.3, **p.post})
        t = self.time
        sway = (0.5 * math.sin(t * 0.31), 0.0, 0.35 * math.cos(t * 0.23))
        eye = tuple(np.add((0.0, 15.2, 9.6), sway))
        cam = Camera(position=eye, target=(0.0, 0.0, 0.75), fov=50.0, near=0.5, far=400.0)
        colour, power = p.glow
        at = (math.cos(self.angle + self.turn) * ORBIT, 0.32, math.sin(self.angle + self.turn) * ORBIT)
        lights = [PointLight((0, 1.6, 0), colour, power * (1 + 0.6 * self.pulse), 12.0, soft=0.8, seen=True), *p.lights]
        lights.append(PointLight((at[0], 1.1, at[2]), (235, 242, 255), 2.6, 3.5, soft=0.4, seen=True))
        for a, th, gaps in self.walls:                            # what a wall gives off falls on the floor before it
            if p.name in ("lacquer", "foundry", "ice"):
                for s in range(6):
                    if s not in gaps and a < 9.5 and len(lights) < 40:
                        q = (s + 0.5) * SIXTH + self.turn
                        lights.append(PointLight((math.cos(q) * (a + th / 2), 0.35, math.sin(q) * (a + th / 2)), colour, power * 0.16, 4.2, soft=0.7, seen=True))
        r.begin(cam, p.env, lights=lights, fog=p.fog, time=t)
        turn = m3.rotate_y(-self.turn)
        for m, k in p.still:
            r.draw(m, p.mat[k], turn)
        for m, k, ms, ts in p.many:
            r.draw_instanced(m, p.mat[k], turn[None] @ ms, ts)
        for m, k, at_, speed, phase in p.wheels:
            r.draw(m, p.mat[k], turn @ m3.translate(*at_) @ m3.rotate_y(phase + t * speed))
        self._walls()
        beat = 1 + 0.12 * self.pulse
        r.draw(self.orb if p.name == "above" else self.gem, p.mat["core"], turn @ m3.rotate_y(SIXTH / 2) @ m3.translate(0, 0.28, 0) @ m3.scale(beat))
        if not self.dead:
            q = self.angle + self.turn
            m = m3.translate(*at) @ m3.rotate_y(-q) @ m3.scale(1.7)
            r.draw(self.hull, self.white, m)
            r.draw(self.box, self.engine, m @ m3.translate(-0.17, 0.03, 0) @ m3.scale(0.07, 0.05, 0.2), tint=(*(_lin(c) for c in colour), 1.0))
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)

    def _walls(self):
        p = self.p
        prof, kinds = p.wall
        parts: dict = {}
        for i, (a, th, gaps) in enumerate(self.walls):
            sides = [s for s in range(6) if s not in gaps]
            if a > FLOOR - 0.15 or a < 0.7:
                continue
            rise = min(1.0, (FLOOR - 0.1 - a) / 0.9)              # it comes up out of the floor's rim
            shape = [(a + x * th, y * rise) for x, y in prof]
            rough = (p.rough[0], p.rough[1] + i) if p.rough else None
            for k, d in band(shape, kinds, sides, self.turn, p.cut, rough, caps=kinds[0]).items():
                parts.setdefault(k, []).append(d)
        for k, d in parts.items():
            m = mesh.Mesh(self.ctx, mesh.merge(d))
            self.live.append(m)
            self.r.draw(m, p.mat[k])


def _lin(c: float) -> float:
    return (c / 255.0) ** 2.2


if __name__ == "__main__":
    run(Target)

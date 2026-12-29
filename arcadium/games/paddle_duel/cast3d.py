"""Who sits at the table: three clockwork gentlemen in the hotel's service, and the hotel's cat.

They are built like the table is, of brass and enamel, and they run on a rail behind their end of it: a hand never lets go of
the rod its paddle is moved by. A key turns in their backs, and their eyes follow the ball. So do the cat's.

The easy table is kept by the bellboy, the salon's by the croupier, and the one at midnight by the maestro, who has never lost
his hat.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ...engine import figure, mesh, textures
from ...engine import math3d as m3
from ...engine.material import Material
from ...engine.painting import rgba
from ...engine.renderer3d import PointLight
from . import art3d, surfaces3d
from .art3d import FLOOR

F32 = np.float32
SEAT = 1.80                                          # how far from the table's middle one of them sits
HIPS, CHEST, NECK = -0.24, 0.20, 0.33                # heights, from the table's top
UPPER, LOWER = 0.215, 0.215                          # an arm, to the elbow and on to the hand
LEAN = 0.62                                          # how far his body goes along with his paddle


@dataclass(frozen=True)
class Who:
    name: str
    coat: tuple
    trim: tuple                                      # buttons, cuffs and what holds him together
    shirt: tuple
    face: tuple
    metal: float                                     # how much of his face is metal: brass, or enamel and porcelain
    eyes: tuple
    hat: str
    hat_colour: tuple
    band: tuple
    sleeves: tuple | None = None                     # what is on his arms, if it is not the coat


WHO = {
    "bellboy": Who("The Bellboy", (176, 32, 38), (244, 204, 112), (240, 232, 214), (255, 214, 142), 0.55, (255, 214, 130), "pillbox", (176, 32, 38), (244, 204, 112)),
    "croupier": Who("The Croupier", (74, 18, 34), (236, 188, 100), (240, 234, 220), (244, 226, 196), 0.0, (255, 196, 110), "visor", (30, 150, 92), (24, 20, 20), (238, 232, 220)),
    "maestro": Who("The Maestro", (44, 48, 92), (222, 228, 242), (244, 244, 250), (240, 238, 234), 0.0, (120, 190, 255), "topper", (26, 27, 44), (176, 36, 62)),
}


class Gentleman(figure.Figure):
    """One of them, sitting at the right-hand end and looking along the table. ``pose`` gives his pieces."""

    def __init__(self, ctx, key: str):
        super().__init__(ctx)
        self.who = w = WHO[key]
        self.coat = Material("coat", base_color=w.coat, roughness=0.34 if key != "maestro" else 0.5, rim=w.eyes, rim_strength=0.10, rim_power=3.0)
        self.sleeve = self.coat if w.sleeves is None else Material("sleeves", base_color=w.sleeves, roughness=0.6)
        self.trim = Material("trim", base_color=w.trim, metallic=1.0, roughness=0.24)
        self.shirt = Material("shirt", base_color=w.shirt, roughness=0.5)
        self.face = Material("face", base_color=w.face, metallic=w.metal, roughness=0.30 if w.metal else 0.16)
        self.dark = Material("dark", base_color=(20, 17, 18), roughness=0.35)
        self.eye = Material("eye", base_color=(10, 10, 10), roughness=0.2, emissive=w.eyes, emissive_strength=3.6, casts_shadow=False)
        self.hat = Material("hat", base_color=w.hat_colour, roughness=0.42)
        self.band = Material("band", base_color=w.band, roughness=0.4, metallic=1.0 if w.hat == "pillbox" else 0.0)
        self.glove = Material("glove", base_color=(246, 242, 234), roughness=0.55)
        self.lens = Material("visor", base_color=w.hat_colour, alpha=0.62, alpha_mode="blend", roughness=0.05, double_sided=True)
        self._body(key)
        self._head(key)
        self._arms()

    # ---------------------------------------------------------------- how he is built (facing -x, his right hand towards the player's side)
    def _body(self, key: str) -> None:
        coat = [(HIPS, 0.105, 0.135), (HIPS + 0.05, 0.112, 0.145), (HIPS + 0.16, 0.118, 0.150), (CHEST - 0.12, 0.132, 0.176), (CHEST - 0.02, 0.136, 0.196), (CHEST + 0.045, 0.118, 0.190), (CHEST + 0.085, 0.080, 0.135), (CHEST + 0.105, 0.045, 0.060)]
        self.torso = self.tube(coat, 36)
        # a shirt front and lapels lie on the chest, buttons run down it
        low, high = HIPS + 0.13, CHEST + 0.066
        front, out = [], []
        for y in sorted({low, high, *(c[0] for c in coat if low < c[0] < high), *np.linspace(low, high, 9).tolist()}):
            deep, broad = (float(np.interp(y, [c[0] for c in coat], [c[k] for c in coat])) for k in (1, 2))
            half = 0.012 + 0.052 * math.sin(math.pi * min(1.0, 0.12 + 0.62 * (y - low) / (high - low)))
            row = np.linspace(-half, half, 7)
            front.append([(-deep * math.sqrt(max(0.0, 1 - (z / broad) ** 2)) - 0.0035, y, z) for z in row])
            out.append([(-math.sqrt(max(0.0, 1 - (z / broad) ** 2)) / deep, 0.0, z / broad ** 2) for z in row])
        rows, out = np.array(front), np.array(out).reshape(-1, 3)
        out /= np.linalg.norm(out, axis=1, keepdims=True)
        idx = [(i * 7 + j, i * 7 + j + 1, i * 7 + j + 8, i * 7 + j, i * 7 + j + 8, i * 7 + j + 7) for i in range(len(front) - 1) for j in range(6)]
        self.bib = self.mk(mesh.MeshData(rows.reshape(-1, 3), out, None, np.array(idx).reshape(-1)))
        studs = [mesh.sphere(0.0085, 12, 8).transformed(m3.translate(-float(np.interp(y, [c[0] for c in coat], [c[1] for c in coat])) - 0.004, y, z))
                 for y in ((0.02, -0.05, -0.12) if key != "bellboy" else (0.10, 0.04, -0.02, -0.08, -0.14)) for z in ((0.0,) if key != "bellboy" else (-0.055, 0.055))]
        studs += [mesh.torus(0.128, 0.007, 40, 8).transformed(m3.translate(0, HIPS + 0.02, 0) @ m3.scale(0.88, 1, 1.12)), mesh.torus(0.047, 0.008, 28, 8).transformed(m3.translate(0, CHEST + 0.106, 0) @ m3.scale(1, 1, 1.15))]
        for s in (-1, 1):                                                              # epaulettes, or just his shoulder joints
            studs.append(mesh.tube([(0, 0.046, 0.046), (0.010, 0.050, 0.050), (0.018, 0.036, 0.036), (0.022, 0.0, 0.0)], 22).transformed(m3.translate(0, CHEST + 0.052, s * 0.176) @ m3.rotate_x(s * 0.42)))
        self.studs = self.mk(mesh.merge(studs))
        bow = []
        for s in (-1, 1):                                                              # two wings, wider the further out
            ends = [[(-0.006, -h, z), (-0.006, h, z), (0.006, h, z), (0.006, -h, z)] for z, h in ((s * 0.006, 0.009), (s * 0.045, 0.024))]
            bow.append(mesh.loft(ends if s < 0 else ends[::-1]))
        self.bow = self.mk(mesh.merge([*(b.transformed(m3.translate(-0.066, CHEST + 0.092, 0)) for b in bow), mesh.sphere(0.011, 12, 8).transformed(m3.translate(-0.068, CHEST + 0.092, 0))]))
        # what he runs on: a column in steps, a carriage, and the rail behind the table
        self.stand = self.tube([(FLOOR + 0.05, 0.12, 0.12), (FLOOR + 0.10, 0.12, 0.12), (FLOOR + 0.11, 0.085, 0.085), (FLOOR + 0.20, 0.085, 0.085), (FLOOR + 0.21, 0.055, 0.055), (HIPS - 0.03, 0.050, 0.050), (HIPS - 0.02, 0.105, 0.125), (HIPS + 0.004, 0.108, 0.138)], 30)
        self.rail = self.mk(mesh.merge([mesh.box(0.012, 0.006, 0.94).transformed(m3.translate(x, FLOOR + 0.020, 0)) for x in (-0.09, 0.09)]))
        # the key in his back
        bow_ = [mesh.torus(0.036, 0.0085, 26, 8).transformed(m3.translate(0.085, s * 0.040, 0) @ m3.rotate_x(math.pi / 2)) for s in (-1, 1)]
        self.key = self.mk(mesh.merge([mesh.sweep([(0, 0, 0), (0.085, 0, 0)], 0.0085, 10), *bow_]))

    def _head(self, key: str) -> None:
        """Round the middle of his head, looking along -x."""
        brass = [mesh.tube([(-0.082, 0.030, 0.030), (-0.070, 0.052, 0.050), (-0.045, 0.070, 0.066), (-0.010, 0.080, 0.075), (0.030, 0.080, 0.076), (0.060, 0.066, 0.064), (0.080, 0.040, 0.040), (0.088, 0.006, 0.006)], 32)]
        brass.append(mesh.sphere(0.0125, 14, 10).transformed(m3.translate(-0.084, -0.008, 0) @ m3.scale(1.0, 1.5, 0.8)))
        brass += [mesh.tube([(0, 0.019, 0.019), (0.008, 0.021, 0.021), (0.012, 0.012, 0.012)], 16).transformed(m3.translate(-0.002, 0.004, s * 0.073) @ m3.rotate_x(s * math.pi / 2)) for s in (-1, 1)]
        self.skull = self.mk(mesh.merge(brass))
        rims = [mesh.torus(0.0155, 0.0036, 24, 8).transformed(m3.translate(-0.0735, 0.017, s * 0.028) @ m3.rotate_y(-s * 0.36) @ m3.rotate_z(math.pi / 2)) for s in (-1, 1)]
        self.rims = self.mk(mesh.merge(rims))
        self.eyes = self.mk(mesh.merge([mesh.sphere(0.0122, 14, 10).transformed(m3.translate(-0.0725, 0.017, s * 0.028) @ m3.scale(0.5, 1, 1)) for s in (-1, 1)]))
        # a moustache, and brows
        tash = []
        for s in (-1, 1):
            pts = [(-0.083, -0.030, s * 0.002), (-0.083, -0.033, s * 0.016), (-0.074, -0.034, s * 0.031), (-0.063, -0.026, s * 0.044), (-0.056, -0.012, s * 0.051)]
            size = (0.0055, 0.0085, 0.0070, 0.0042, 0.0012) if key != "maestro" else (0.0035, 0.0045, 0.0036, 0.0028, 0.0010)
            if key == "bellboy":
                break
            tash.append(mesh.sweep(pts, size, 8))
        for s in (-1, 1):
            lift = {"bellboy": (0.044, 0.046), "croupier": (0.040, 0.043), "maestro": (0.038, 0.050)}[key]
            tash.append(mesh.sweep([(-0.079, lift[0], s * 0.014), (-0.074, lift[1], s * 0.030), (-0.064, lift[0], s * 0.044)], (0.0022, 0.0034, 0.0016), 8))
        if key == "bellboy":                                                           # he smiles instead
            tash.append(mesh.sweep([(-0.070, -0.032, -0.030), (-0.078, -0.041, -0.014), (-0.080, -0.043, 0.0), (-0.078, -0.041, 0.014), (-0.070, -0.032, 0.030)], 0.0026, 8))
        self.tash = self.mk(mesh.merge(tash))
        self.brim = None
        if self.who.hat == "pillbox":
            self.cap = self.tube([(0.058, 0.068, 0.066), (0.060, 0.072, 0.070), (0.108, 0.076, 0.074), (0.114, 0.072, 0.070), (0.116, 0.0, 0.0)], 32)
            self.ribbon = self.mk(mesh.merge([mesh.torus(0.0735, 0.0045, 36, 8).transformed(m3.translate(0, 0.066, 0)), mesh.torus(0.0755, 0.0035, 36, 8).transformed(m3.translate(0, 0.106, 0)), mesh.sphere(0.011, 12, 8).transformed(m3.translate(0, 0.121, 0)),
                                              mesh.sweep([(0.02, 0.066, 0.072), (-0.030, -0.030, 0.070), (-0.050, -0.074, 0.030), (-0.054, -0.082, 0.0), (-0.050, -0.074, -0.030), (-0.030, -0.030, -0.070), (0.02, 0.066, -0.072)], 0.0022, 6)]))
        elif self.who.hat == "visor":
            self.cap = self.mk(mesh.merge([mesh.tube([(0.030, 0.0830, 0.0785), (0.032, 0.0850, 0.0805), (0.058, 0.0800, 0.0765), (0.060, 0.070, 0.066)], 32, caps=False)]))
            self.ribbon = self.mk(mesh.torus(0.0815, 0.0035, 36, 8).transformed(m3.translate(0, 0.045, 0) @ m3.scale(1.04, 1, 1)))
            pts, idx = [], []
            for i, a in enumerate(np.linspace(-1.25, 1.25, 25)):
                c, s = math.cos(a), math.sin(a)
                pts += [(-0.083 * c, 0.036, 0.079 * s), (-(0.083 + 0.080 * c ** 0.6) * c, 0.018 + 0.014 * (1 - c), (0.079 + 0.030 * c) * s)]
                if i:
                    b = 2 * i
                    idx += [b - 2, b - 1, b + 1, b - 2, b + 1, b]
            self.brim = self.mk(mesh.MeshData(pts, None, None, idx))
        else:
            self.cap = self.tube([(0.050, 0.118, 0.110), (0.053, 0.121, 0.113), (0.058, 0.118, 0.110), (0.060, 0.076, 0.073), (0.110, 0.071, 0.069), (0.176, 0.078, 0.076), (0.182, 0.075, 0.073), (0.184, 0.0, 0.0)], 40)
            self.ribbon = self.tube([(0.061, 0.0772, 0.0742), (0.086, 0.0748, 0.0722)], 36, caps=False)

    def _arms(self) -> None:
        self.upper = self.tube([(0.0, 0.030, 0.030), (0.03, 0.043, 0.043), (0.12, 0.036, 0.036), (UPPER, 0.031, 0.031)], 18)
        self.lower = self.tube([(0.0, 0.031, 0.031), (0.05, 0.034, 0.034), (LOWER - 0.055, 0.026, 0.026), (LOWER - 0.045, 0.026, 0.026)], 18)
        self.cuff = self.tube([(LOWER - 0.052, 0.031, 0.031), (LOWER - 0.020, 0.033, 0.033), (LOWER - 0.018, 0.022, 0.022)], 18)
        self.garter = self.tube([(0.128, 0.034, 0.034), (0.130, 0.0385, 0.0385), (0.142, 0.0375, 0.0375), (0.144, 0.032, 0.032)], 20)
        self.elbow = self.ball(0.034, 18, 12)
        hand = [mesh.sphere(0.030, 18, 12).transformed(m3.scale(1.0, 0.72, 1.1))]
        for i, z in enumerate((-0.022, -0.0075, 0.0075, 0.022)):                         # fingers round the grip, a thumb along it
            hand.append(mesh.sweep([(0.0, 0.016, z), (-0.024, 0.021 - 0.002 * abs(i - 1.5), z), (-0.038, 0.004, z), (-0.030, -0.017, z)], (0.0085, 0.0086, 0.0082, 0.0072), 10))
        hand.append(mesh.sweep([(0.004, 0.0, 0.026), (-0.018, 0.010, 0.036), (-0.038, 0.012, 0.030)], (0.0095, 0.0088, 0.0074), 10))
        self.hand = self.mk(mesh.merge(hand))

    # ---------------------------------------------------------------- how he sits
    def pose(self, knob, ball, time: float = 0.0, still: float = 0.0) -> list:
        """His pieces: (mesh, material, matrix, tint). ``knob``: what his hand holds. ``ball``: what he looks at. ``still``: how far
        his key has run down (0-1)."""
        out = []
        body_z = float(knob[2]) * LEAN
        breathe = 0.004 * math.sin(time * 1.7)
        lean = float(knob[2] - body_z)
        m = m3.translate(SEAT, breathe, body_z) @ m3.rotate_x(lean * 0.30) @ m3.rotate_y(lean * 0.55)
        plain = (1.0, 1.0, 1.0, 1.0)
        out.append((self.rail, self.trim, m3.translate(SEAT, 0, 0), (0.55, 0.55, 0.55, 1.0)))
        out.append((self.stand, self.trim, m3.translate(SEAT, 0, body_z), (0.8, 0.8, 0.8, 1.0)))
        for part, material in ((self.torso, self.coat), (self.bib, self.shirt), (self.studs, self.trim), (self.bow, self.dark if self.who.hat != "topper" else self.shirt)):
            out.append((part, material, m, plain))
        turning = time * 2.4 * (1 - still)
        out.append((self.key, self.trim, m @ m3.translate(0.118, CHEST - 0.07, 0) @ m3.rotate_x(turning), plain))
        # his head turns to the ball, and nods down to it
        neck = (m @ np.array((0, NECK + 0.055, 0, 1.0)))[:3]
        to = np.asarray(ball, float) - neck
        yaw = math.atan2(to[2], -to[0])
        yaw = max(-1.0, min(1.0, yaw))
        nod = max(-0.2, min(0.62, math.atan2(-to[1], math.hypot(to[0], to[2]))))
        h = m3.translate(*neck) @ m3.rotate_y(yaw) @ m3.rotate_z(nod * 0.85)
        out.append((self.skull, self.face, h, plain))
        out.append((self.rims, self.trim, h, plain))
        out.append((self.eyes, self.eye, h, plain))
        out.append((self.tash, self.dark, h, plain))
        out.append((self.cap, self.hat, h, plain))
        out.append((self.ribbon, self.band, h, plain))
        if self.brim is not None:
            out.append((self.brim, self.lens, h, plain))
        # one hand on the rod, the other on the edge of the table
        near = 1 if knob[2] >= body_z else -1
        rest = np.array((art3d.HALF[0] + art3d.END + 0.045, 0.040, body_z - near * 0.235))
        for s, goal in ((near, np.asarray(knob, float) + (0.012, 0.020, 0.0)), (-near, rest)):
            shoulder = (m @ np.array((0.0, CHEST + 0.036, s * 0.188, 1.0)))[:3]
            elbow = figure.limb(shoulder, goal, UPPER, LOWER, (0.55, -0.35, s * 0.9))
            hold = shoulder + (goal - shoulder) * min(1.0, (UPPER + LOWER - 1e-3) / max(np.linalg.norm(goal - shoulder), 1e-6))
            out.append((self.upper, self.sleeve, figure.between(shoulder, elbow), plain))
            if self.sleeve is not self.coat:
                out.append((self.garter, self.trim, figure.between(shoulder, elbow), plain))
            fore = figure.between(elbow, hold)
            out.append((self.lower, self.sleeve, fore, plain))
            out.append((self.cuff, self.trim if self.who.hat == "pillbox" else self.shirt, fore, plain))
            out.append((self.elbow, self.sleeve, m3.translate(*elbow), plain))
            out.append((self.hand, self.glove, m3.translate(*hold) @ m3.rotate_y(0.35 * (hold[2] - shoulder[2])), plain))
        return out


class Cat(figure.Figure):
    """The hotel's cat, lying with its paws under it. It has seen a great many matches."""

    def __init__(self, ctx):
        super().__init__(ctx)
        self.textures: list = []
        fur = None
        if ctx is not None:
            fur = textures.Later(ctx, rgba(surfaces3d.tabby()), repeat=True, bleed=False)
            self.textures.append(fur)
        self.fur = Material("fur", base_color_tex=fur, base_color=(255, 255, 255) if ctx is not None else (244, 170, 92), roughness=0.9, uv_scale=(1.0, 1.0), rim=(255, 210, 160), rim_strength=0.16, rim_power=2.2)
        self.pale = Material("white fur", base_color=(250, 238, 220), roughness=0.9)
        self.pink = Material("nose", base_color=(226, 128, 120), roughness=0.6)
        self.eye = Material("cat's eyes", base_color=(30, 40, 16), roughness=0.08, emissive=(176, 226, 70), emissive_strength=0.9)
        self.slit = Material("pupils", base_color=(6, 6, 6), roughness=0.1)
        # a loaf of a body, its nose end along +z
        rings = []
        for z, r, up, y in ((-0.185, 0.010, 0.010, 0.060), (-0.180, 0.052, 0.048, 0.064), (-0.145, 0.088, 0.082, 0.082), (-0.08, 0.104, 0.098, 0.092), (0.0, 0.098, 0.092, 0.092), (0.07, 0.086, 0.088, 0.094), (0.115, 0.066, 0.076, 0.096), (0.140, 0.036, 0.046, 0.098), (0.146, 0.006, 0.006, 0.098)):
            rings.append([(r * math.cos(a), max(0.0, y + up * math.sin(a)), z) for a in np.linspace(0, math.tau, 26, endpoint=False)])
        body = mesh.loft(rings)
        body.uvs = np.stack([np.asarray(body.positions)[:, 2] * 1.6, np.asarray(body.positions)[:, 0] * 1.6], axis=1).astype(F32)
        self.body = self.mk(body)
        paws = [mesh.tube([(0.0, 0.026, 0.022), (0.030, 0.024, 0.020), (0.052, 0.025, 0.020), (0.066, 0.018, 0.015), (0.071, 0.004, 0.004)], 16).transformed(m3.translate(s * 0.034, 0.020, 0.092) @ m3.rotate_x(math.pi / 2)) for s in (-1, 1)]
        self.paws = self.mk(mesh.merge(paws))
        self.tail = self.mk(self._tail())
        head = [mesh.sphere(0.058, 26, 18).transformed(m3.scale(1.06, 0.92, 0.96)), *(mesh.sphere(0.024, 16, 10).transformed(m3.translate(s * 0.032, -0.012, 0.030)) for s in (-1, 1))]
        for s in (-1, 1):
            head.append(mesh.loft([[(x * k, 0.0 + y, z * k) for x, z in ((-0.022, 0.006), (0.0, 0.012), (0.022, 0.006), (0.014, -0.008), (-0.014, -0.008))] for y, k in ((0.0, 1.0), (0.030, 0.55), (0.050, 0.05))]).transformed(m3.translate(s * 0.036, 0.036, -0.002) @ m3.rotate_z(-s * 0.30)))
        skull = mesh.merge(head)
        skull.uvs = np.stack([np.asarray(skull.positions)[:, 0] * 2.0 + 0.1, np.asarray(skull.positions)[:, 1] * 2.0], axis=1).astype(F32)
        self.head = self.mk(skull)
        self.muzzle = self.mk(mesh.merge([mesh.sphere(0.0185, 16, 10).transformed(m3.translate(s * 0.012, -0.018, 0.050) @ m3.scale(1, 0.78, 0.75)) for s in (-1, 1)] + [mesh.sphere(0.013, 14, 8).transformed(m3.translate(0, -0.030, 0.045))]))
        self.nose = self.mk(mesh.sphere(0.0062, 12, 8).transformed(m3.translate(0, -0.006, 0.0635) @ m3.scale(1.2, 0.8, 0.7)))
        self.eyes = self.mk(mesh.merge([mesh.sphere(0.0125, 16, 10).transformed(m3.translate(s * 0.024, 0.010, 0.0455) @ m3.rotate_y(s * 0.42) @ m3.scale(1, 1, 0.5)) for s in (-1, 1)]))
        self.pupils = self.mk(mesh.merge([mesh.sphere(0.0066, 12, 8).transformed(m3.translate(s * 0.0252, 0.010, 0.0500) @ m3.rotate_y(s * 0.42) @ m3.scale(0.62, 1.3, 0.5)) for s in (-1, 1)]))

    @staticmethod
    def _tail(sway: float = 0.0) -> mesh.MeshData:
        a = np.linspace(0, 1, 18)
        p = np.stack([0.055 + 0.075 * np.sin(a * 2.4) + sway * a ** 2, np.full(18, 0.022), -0.150 + 0.27 * a], axis=1)
        data = mesh.sweep(p, (0.019 - 0.005 * a) * np.sqrt(np.clip((1.0 - a) * 9, 0.02, 1)), 12)
        data.uvs = np.stack([np.asarray(data.positions)[:, 2] * 1.6, np.zeros(len(data.positions))], axis=1).astype(F32)
        return data

    def pose(self, seat, ball, time: float = 0.0) -> list:
        """Its pieces, lying at ``seat`` (x, height above the floor, z, degrees round) with its eyes on the ball."""
        x, y, z, turn = seat
        plain = (1.0, 1.0, 1.0, 1.0)
        m = m3.translate(x, FLOOR + y, z) @ m3.rotate_y(math.radians(turn)) @ m3.scale(1.25)
        breath = m @ m3.scale(1 + 0.012 * math.sin(time * 1.9), 1 + 0.020 * math.sin(time * 1.9), 1.0)
        out = [(self.body, self.fur, breath, plain), (self.tail, self.fur, m, plain), (self.paws, self.pale, m, plain)]
        inv = np.linalg.inv(m.astype(np.float64)) @ np.array((*ball, 1.0))
        to = inv[:3] - (0, 0.178, 0.130)
        yaw = max(-1.15, min(1.15, math.atan2(to[0], max(to[2], 1e-3))))
        nod = max(-0.35, min(0.45, math.atan2(-to[1], math.hypot(to[0], to[2]))))
        h = m @ m3.translate(0, 0.178, 0.130) @ m3.rotate_y(yaw) @ m3.rotate_x(nod)
        out += [(self.head, self.fur, h, plain), (self.muzzle, self.pale, h, plain), (self.nose, self.pink, h, plain), (self.eyes, self.eye, h, plain), (self.pupils, self.slit, h, plain)]
        return out

    def release(self) -> None:
        super().release()
        for t in self.textures:
            t.release()
        self.textures = []


class Cast:
    """Everyone in the room. ``lights``: a lamp of his own for whoever sits across, so that he is never lost in the dark."""

    def __init__(self, ctx, look: art3d.Look):
        self.gentleman = Gentleman(ctx, look.who) if look.who else None
        self.cat = Cat(ctx)
        self.lights = [PointLight((1.45, 0.95, 0.75), look.key[1], 0.9, 2.4, soft=0.3, haze=0.0)] if look.who else []

    @property
    def kept(self) -> list:
        """Everything of theirs that has to be on the graphics card before they can be seen."""
        return [*(self.gentleman.pieces if self.gentleman is not None else ()), *self.cat.pieces, *self.cat.textures]

    def draw(self, r, table, paddles, ball, seat, time: float = 0.0) -> None:
        """``paddles``: where the middle of either one is (z). ``ball``: where the ball is. ``seat``: where the cat lies."""
        if self.gentleman is not None:
            for part, material, m, tint in self.gentleman.pose(table.knob_at(1, paddles[1]), ball, time):
                r.draw(part, material, m, tint)
        if seat is not None:
            for part, material, m, tint in self.cat.pose(seat, ball, time):
                r.draw(part, material, m, tint)

    def release(self) -> None:
        for who in (self.gentleman, self.cat):
            if who is not None:
                who.release()

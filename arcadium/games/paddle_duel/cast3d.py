"""Who sits at the table: three clockwork gentlemen in the hotel's service, and the hotel's cat.

They are built like the table is, of brass and enamel, and they run on a rail behind their end of it: a hand never lets go of
the rod its paddle is moved by. A key turns in their backs, and their eyes follow the ball. So do the cat's.

The easy table is kept by the bellboy, the salon's by the croupier, and the one at midnight by the maestro, who has never lost
his hat.

How they sit just now is an ``Act``, and how the cat lies a ``Doze``. ``motion3d`` makes these up; without one they keep still.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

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


@dataclass
class Act:
    """How one of them sits just now. As it is here he keeps quite still, and only looks."""

    lag: float = 0.0                                 # metres his body is off from where his paddle would have it
    fore: float = 0.0                                # radians he leans over the table
    up: float = 0.0                                  # metres he has come up from his seat
    droop: float = 0.0                               # radians his head hangs,
    tilt: float = 0.0                                # and how far it leans to one side
    key: float | None = None                         # how far the key in his back has turned; None: as the clock says
    eyes: float = 1.0                                # how bright they are
    look: tuple | None = None                        # where he looks, if it isn't at the ball
    does: str = ""                                   # what his free hand is doing: "bell", "chips", "baton" or "hat",
    since: float = 0.0                               # for how many seconds,
    reach: float = 0.0                               # and how much of its way there it has gone (0-1)
    knock: float = 0.0                               # metres the ball has just pushed back what he holds
    grip: float | None = None                        # which hand that is: 1 the one on your side, 0 the other, in between both; None: the nearer one


@dataclass
class Doze:
    """How the cat lies just now. As it is here it only looks."""

    look: tuple | None = None                        # what at, if it isn't the ball
    lids: float = 1.0                                # how far open its eyes are
    wide: float = 0.0                                # how big its pupils have got
    tail: float = 0.0                                # radians, all of it,
    tip: float = 0.0                                 # and the end of it
    up: float = 0.0                                  # metres it holds its head higher
    jump: float = 0.0                                # metres it has just jumped
    mouth: float = 0.0                               # how far open that is
    breath: float | None = None                      # -1 to 1; None: as the clock says


DING = (0.24, 0.40)                                  # seconds into his gesture at which the bellboy strikes his button,
TAPS = (0.24, 0.36, 0.51)                            # and the maestro taps the table (as ``sound`` has it)
CHIPS = 6                                            # what the croupier lets fly out of his hand


def _strokes(t: float, times, width: float = 0.034) -> float:
    """How far down something is that comes down at these ``times`` (0-1)."""
    return max(math.exp(-((t - at) / width) ** 2) for at in times)


class Body(figure.Figure):
    """A figure with pictures of its own."""

    def __init__(self, ctx):
        super().__init__(ctx)
        self.textures: list = []

    def tex(self, picture, **kw):
        if self.ctx is None:
            return None
        self.textures.append(textures.Later(self.ctx, picture, repeat=True, **kw))
        return self.textures[-1]

    def release(self) -> None:
        super().release()
        for t in self.textures:
            t.release()
        self.textures = []


class Gentleman(Body):
    """One of them, sitting at the right-hand end and looking along the table. ``pose`` gives his pieces."""

    def __init__(self, ctx, key: str):
        super().__init__(ctx)
        self.who = w = WHO[key]
        thread = self.tex(textures.normal_map_from_height(surfaces3d.weave(), 1.6), srgb=False)
        worn = self.tex(textures.normal_map_from_height(surfaces3d.cloth(), 9.0), srgb=False)
        # wool for the bellboy, satin for the croupier's waistcoat, and the maestro's best tails
        cloth = {"bellboy": dict(roughness=0.85, sheen=(255, 150, 130), sheen_strength=0.30), "croupier": dict(roughness=0.42, sheen=(255, 150, 170), sheen_strength=0.22, coat=0.25, coat_roughness=0.35),
                 "maestro": dict(roughness=0.80, sheen=(150, 170, 255), sheen_strength=0.34)}[key]
        self.coat = Material("coat", base_color=w.coat, normal_tex=worn, uv_scale=(3.0, 2.0), rim=w.eyes, rim_strength=0.06, rim_power=3.0, **cloth)
        self.sleeve = self.coat if w.sleeves is None else Material("sleeves", base_color=w.sleeves, normal_tex=worn, uv_scale=(1.0, 1.0), roughness=0.85, sheen=(255, 240, 220), sheen_strength=0.14)
        self.trim = Material("trim", base_color=w.trim, metallic=1.0, roughness=0.24)
        self.turned = replace(self.trim, name="turned trim", roughness=0.30, brushed=0.7)
        self.shirt = Material("shirt", base_color=w.shirt, normal_tex=thread, uv_scale=(2.0, 4.0), roughness=0.7, sheen=(255, 250, 240), sheen_strength=0.10)
        self.face = Material("face", base_color=w.face, metallic=w.metal, roughness=0.36 if w.metal else 0.5, coat=0.6 if w.metal else 1.0, coat_roughness=0.10 if w.metal else 0.06)
        self.dark = Material("dark", base_color=(20, 17, 18), roughness=0.45, coat=0.5, coat_roughness=0.15)
        self.eye = Material("eye", base_color=(10, 10, 10), roughness=0.2, emissive=w.eyes, emissive_strength=3.6, casts_shadow=False)
        silk = dict(roughness=0.30, brushed=0.6, coat=0.35, coat_roughness=0.2) if w.hat == "topper" else dict(roughness=0.85, sheen=(255, 160, 140), sheen_strength=0.32) if w.hat == "pillbox" else dict(roughness=0.42)
        self.hat = Material("hat", base_color=w.hat_colour, **silk)
        self.band = Material("band", base_color=w.band, roughness=0.4, metallic=1.0 if w.hat == "pillbox" else 0.0, sheen=(255, 200, 200), sheen_strength=0.0 if w.hat == "pillbox" else 0.15)
        self.glove = Material("glove", base_color=(246, 242, 234), roughness=0.85, sheen=(255, 250, 240), sheen_strength=0.18)
        self.lens = Material("visor", base_color=w.hat_colour, alpha=0.62, alpha_mode="blend", roughness=0.05, double_sided=True)
        self._body(key)
        self._head(key)
        self._arms()

    # ---------------------------------------------------------------- how he is built (facing -x, his right hand towards the player's side)
    def _body(self, key: str) -> None:
        coat = [(HIPS, 0.105, 0.135), (HIPS + 0.05, 0.112, 0.145), (HIPS + 0.16, 0.118, 0.150), (CHEST - 0.12, 0.132, 0.176), (CHEST - 0.02, 0.136, 0.196), (CHEST + 0.045, 0.118, 0.190), (CHEST + 0.085, 0.080, 0.135), (CHEST + 0.105, 0.045, 0.060)]
        self.torso = self.tube(coat, 36)

        def on(y: float, z: float, out: float = 0.003) -> tuple:
            """The point of his chest at this height, so far from its middle."""
            deep, broad = (float(np.interp(y, [c[0] for c in coat], [c[k] for c in coat])) for k in (1, 2))
            return -deep * math.sqrt(max(0.0, 1 - (z / broad) ** 2)) - out, y, z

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
        studs += self._finery(key, on)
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

    def _finery(self, key: str, on) -> list:
        """What is sewn on his coat: braid from button to button, a watch chain, or a sash of silver and an order on it."""
        line = lambda pts, r=0.0026: mesh.sweep([on(y, z, 0.0035) for y, z in pts], r, 6)  # noqa: E731
        if key == "bellboy":
            out = []
            for y in (0.10, 0.04, -0.02, -0.08, -0.14):
                for dy in (-0.006, 0.006):
                    out.append(line([(y + dy, z) for z in np.linspace(-0.055, 0.055, 9)]))
                for side in (-1, 1):                                                     # and it ends in a loop
                    out.append(line([(y + 0.013 * math.sin(a), side * (0.070 - 0.013 * math.cos(a))) for a in np.linspace(0, math.tau, 13)], 0.0022))
            return out
        if key == "croupier":
            chain = [on(-0.055 - 0.034 * math.sin(math.pi * k), 0.012 + 0.078 * k, 0.004) for k in np.linspace(0, 1, 15)]
            links = [mesh.torus(0.0052, 0.0014, 10, 5).transformed(m3.translate(*p) @ m3.rotate_x(i * math.pi / 2) @ m3.rotate_z(0.7)) for i, p in enumerate(chain)]
            pockets = [line([(-0.050 + 0.10 * abs(z), side * (0.075 + z)) for z in np.linspace(-0.026, 0.026, 5)], 0.0020) for side in (-1, 1)]
            return links + pockets
        lapels = [line([(0.150, side * 0.058), (0.060, side * 0.074), (-0.020, side * 0.058), (-0.110, side * 0.026)], 0.0030) for side in (-1, 1)]
        star = [mesh.sweep([on(0.062 + r * math.sin(a), 0.104 + r * math.cos(a), 0.006) for r in (0.0, 0.019)], (0.0030, 0.0006), 5) for a in np.linspace(0, math.tau, 8, endpoint=False)]
        return lapels + star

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
        self.baton = self.chip = None
        if self.who.hat == "topper":                                                   # white, with a grip of cork: from his hand along -x
            self.baton = self.mk(mesh.merge([mesh.sweep([(0.03, 0, 0), (-0.05, 0, 0), (-0.27, 0, 0)], (0.0044, 0.0040, 0.0018), 8), mesh.sphere(0.0085, 12, 8).transformed(m3.translate(0.036, 0, 0) @ m3.scale(1.5, 1, 1))]))
        elif self.who.hat == "visor":
            self.chip = self.mk(mesh.merge([mesh.cylinder(0.021, 0.0055, 24), mesh.cylinder(0.0125, 0.0070, 20)]))

    # ---------------------------------------------------------------- how he sits
    def pose(self, knob, ball, time: float = 0.0, act: Act | None = None) -> list:
        """His pieces: (mesh, material, matrix, tint), and a list of matrices where there are several. ``knob``: what his hand
        holds. ``ball``: what he looks at. ``act``: how he sits."""
        act = act or Act()
        out = []
        knob = np.asarray(knob, float)
        body_z = float(knob[2]) * LEAN + act.lag
        lean = float(knob[2] - body_z)
        m = m3.translate(SEAT, 0.004 * math.sin(time * 1.7) + act.up, body_z) @ m3.rotate_z(act.fore) @ m3.rotate_x(lean * 0.30) @ m3.rotate_y(lean * 0.55)
        plain = (1.0, 1.0, 1.0, 1.0)
        out.append((self.rail, self.trim, m3.translate(SEAT, 0, 0), (0.55, 0.55, 0.55, 1.0)))
        out.append((self.stand, self.turned, m3.translate(SEAT, 0, body_z), (0.8, 0.8, 0.8, 1.0)))
        for part, material in ((self.torso, self.coat), (self.bib, self.shirt), (self.studs, self.trim), (self.bow, self.dark if self.who.hat != "topper" else self.shirt)):
            out.append((part, material, m, plain))
        out.append((self.key, self.trim, m @ m3.translate(0.118, CHEST - 0.07, 0) @ m3.rotate_x(time * 2.4 if act.key is None else act.key), plain))
        # his head turns to the ball, and nods down to it
        neck = (m @ np.array((0, NECK + 0.055, 0, 1.0)))[:3]
        to = np.asarray(ball if act.look is None else act.look, float) - neck
        yaw = max(-1.0, min(1.0, math.atan2(to[2], -to[0])))
        nod = max(-0.3, min(0.62, math.atan2(-to[1], math.hypot(to[0], to[2])))) * 0.85
        lift, bow = self._hat(act)
        h = m3.translate(*neck) @ m3.rotate_y(yaw * (1 - 0.7 * bow)) @ m3.rotate_x(act.tilt) @ m3.rotate_z(min(0.80, nod + act.droop + 0.34 * bow))
        out.append((self.skull, self.face, h, plain))
        out.append((self.rims, self.trim, h, plain))
        out.append((self.eyes, self.eye, h, (act.eyes, act.eyes, act.eyes, 1.0)))
        out.append((self.tash, self.dark, h, plain))
        rung = 1.0 + 2.2 * _strokes(act.since - 0.02, DING, 0.05) if act.does == "bell" else 1.0
        cap = h @ m3.translate(0.03 * bow, lift, 0) @ m3.rotate_z(0.35 * bow)
        out.append((self.cap, self.hat, cap, plain))
        out.append((self.ribbon, self.band, cap, (rung, rung, rung, 1.0)))
        if self.brim is not None:
            out.append((self.brim, self.lens, h, plain))
        # one hand on the rod, the other on the edge of the table, unless it has something to say
        grip = act.grip if act.grip is not None else float(knob[2] >= body_z)
        for s in (1, -1):
            holds = min(1.0, 2.0 * (grip if s > 0 else 1.0 - grip))                    # (one takes it before the other lets go)
            holds = holds * holds * (3 - 2 * holds)
            rest = np.array((art3d.HALF[0] + art3d.END + 0.045, 0.040, body_z + s * 0.235))
            free, turn = self._gesture(act, m, h, cap, rest, s) if holds < 0.5 else (rest, 0.0)
            goal = free + (knob + (0.012 + act.knock, 0.020, 0.0) - free) * holds
            shoulder = (m @ np.array((0.0, CHEST + 0.036, s * 0.188, 1.0)))[:3]
            goal = shoulder + (goal - shoulder) * min(1.0, (UPPER + LOWER - 1e-3) / max(np.linalg.norm(goal - shoulder), 1e-6))
            elbow = figure.limb(shoulder, goal, UPPER, LOWER, (0.55, -0.35, s * 0.9))
            out.append((self.upper, self.sleeve, figure.between(shoulder, elbow), plain))
            if self.sleeve is not self.coat:
                out.append((self.garter, self.trim, figure.between(shoulder, elbow), plain))
            fore = figure.between(elbow, goal)
            out.append((self.lower, self.sleeve, fore, plain))
            out.append((self.cuff, self.trim if self.who.hat == "pillbox" else self.shirt, fore, plain))
            out.append((self.elbow, self.sleeve, m3.translate(*elbow), plain))
            hand = m3.translate(*goal) @ m3.rotate_y(0.35 * (goal[2] - shoulder[2]))
            out.append((self.hand, self.glove, hand @ m3.rotate_z(turn), plain))
            if holds < 0.5:
                out += self._props(act, hand)
        return out

    def _hat(self, act: Act) -> tuple:
        """The maestro takes off his hat to nobody but himself: how high he lifts it, and how far he bows."""
        if act.does != "hat":
            return 0.0, 0.0
        k = max(0.0, min(1.0, (act.since - 0.16) / 0.26)) * act.reach
        k = k * k * (3 - 2 * k)
        return 0.105 * k, k

    def _gesture(self, act: Act, m, head, cap, rest, s: int) -> tuple:
        """Where his free hand is, on the side ``s`` of him, and how it is turned."""
        t, place, turn = act.since, None, 0.0
        if act.does == "bell":                       # on the button on his hat, twice; and if it was the match, he waves as well
            place = (head @ np.array((0.0, 0.142 + 0.050 * (1 - _strokes(t, DING)), s * 0.012, 1.0)))[:3]
            wave = max(0.0, min(1.0, (t - 0.62) / 0.2))
            up = (m @ np.array((-0.10, 0.52, s * (0.27 + 0.07 * math.sin((t - 0.62) * 13.0)), 1.0)))[:3]
            place, turn = place + (up - place) * wave, 0.9 * wave
        elif act.does == "chips":                    # out over the table's edge
            place, turn = (m @ np.array((-0.20, 0.11 - 0.03 * math.sin(min(1.0, t / 0.9) * math.pi), s * 0.25, 1.0)))[:3], 0.0
        elif act.does == "baton":                    # three taps on the edge. Again, please, from the beginning
            place, turn = (m @ np.array((-0.12, 0.10 + 0.045 * (1 - _strokes(t, TAPS)), s * 0.25, 1.0)))[:3], -0.12 * _strokes(t, TAPS)
        elif act.does == "hat":                      # by its brim
            place = (cap @ np.array((-0.045, 0.060, s * 0.104, 1.0)))[:3]
        if place is None:
            return rest, 0.0
        k = act.reach
        return rest + (place - rest) * k + (0.0, 0.05 * math.sin(math.pi * k), 0.0), turn * k

    def _props(self, act: Act, hand) -> list:
        """What is in that hand."""
        plain = (1.0, 1.0, 1.0, 1.0)
        if self.baton is not None:                   # it stands up out of his hand, and comes down when he taps
            down = _strokes(act.since, TAPS) if act.does == "baton" else 0.0
            up = -1.05 + act.reach * (0.45 + 0.62 * down) * (act.does == "baton")
            return [(self.baton, self.shirt, hand @ m3.translate(-0.026, 0.004, 0) @ m3.rotate_z(up), plain)]
        if self.chip is not None and act.does == "chips" and act.reach > 0.4:
            places, tints = [], []
            for i in range(CHIPS):                   # up out of his palm one after another, and down again on a pile
                u = max(0.0, min(1.0, (act.since - 0.20 - 0.045 * i) / 0.46))
                places.append(hand @ m3.translate(-0.012 + 0.010 * math.sin(i * 2.4) * math.sin(math.pi * u), 0.026 + 0.0062 * i + (0.17 + 0.016 * i) * 4 * u * (1 - u), 0.0) @ m3.rotate_x(u * math.tau * (1 + i % 2)))
                tints.append(((1.0, 0.24, 0.18, 1.0), (0.95, 0.92, 0.84, 1.0), (0.16, 0.62, 0.36, 1.0))[i % 3])
            return [(self.chip, self.shirt, np.stack(places), np.float32(tints))]
        return []


class Cat(Body):
    """The hotel's cat, lying with its paws under it. It has seen a great many matches."""

    def __init__(self, ctx):
        super().__init__(ctx)
        fur = self.tex(rgba(surfaces3d.tabby()), bleed=False)
        self.fur = Material("fur", base_color_tex=fur, base_color=(255, 255, 255) if ctx is not None else (244, 170, 92), roughness=0.85, uv_scale=(1.0, 1.0), rim=(255, 210, 160), rim_strength=0.10, rim_power=2.2,
                            sheen=(255, 226, 180), sheen_strength=0.10, fur=0.020, layers=14, hairs=300.0, combed=-0.75)
        self.brush = replace(self.fur, name="fur of the tail", fur=0.017, combed=0.8)
        self.down = replace(self.fur, name="fur of the head", fur=0.0095, layers=10, hairs=380.0, combed=0.0)
        self.pale = Material("white fur", base_color=(250, 238, 220), roughness=0.9, fur=0.007, layers=8, hairs=420.0)
        self.whisker = Material("whiskers", base_color=(250, 244, 232), roughness=0.5, casts_shadow=False)
        self.pink = Material("nose", base_color=(226, 128, 120), roughness=0.6)
        self.eye = Material("cat's eyes", base_color=(30, 40, 16), roughness=0.08, emissive=(176, 226, 70), emissive_strength=0.9)
        self.slit = Material("pupils", base_color=(6, 6, 6), roughness=0.1)
        self.inside = Material("cat's mouth", base_color=(150, 52, 56), roughness=0.7)
        # a loaf of a body, its nose end along +z
        rings = []
        for z, r, up, y in ((-0.185, 0.010, 0.010, 0.060), (-0.180, 0.052, 0.048, 0.064), (-0.145, 0.088, 0.082, 0.082), (-0.08, 0.104, 0.098, 0.092), (0.0, 0.098, 0.092, 0.092), (0.07, 0.086, 0.088, 0.094), (0.115, 0.066, 0.076, 0.096), (0.140, 0.036, 0.046, 0.098), (0.146, 0.006, 0.006, 0.098)):
            rings.append([(r * math.cos(a), max(0.0, y + up * math.sin(a)), z) for a in np.linspace(0, math.tau, 26, endpoint=False)])
        body = mesh.loft(rings)
        body.uvs = np.stack([np.asarray(body.positions)[:, 2] * 1.6, np.asarray(body.positions)[:, 0] * 1.6], axis=1).astype(F32)
        self.body = self.mk(body)
        paws = [mesh.tube([(0.0, 0.026, 0.022), (0.030, 0.024, 0.020), (0.052, 0.025, 0.020), (0.066, 0.018, 0.015), (0.071, 0.004, 0.004)], 16).transformed(m3.translate(s * 0.034, 0.020, 0.092) @ m3.rotate_x(math.pi / 2)) for s in (-1, 1)]
        self.paws = self.mk(mesh.merge(paws))
        self.tail, self.tip = (self.mk(self._tail(*part)) for part in ((0.0, 0.62), (0.56, 1.0)))
        head = [mesh.sphere(0.058, 26, 18).transformed(m3.scale(1.06, 0.92, 0.96)), *(mesh.sphere(0.024, 16, 10).transformed(m3.translate(s * 0.032, -0.012, 0.030)) for s in (-1, 1))]
        for s in (-1, 1):
            head.append(mesh.loft([[(x * k, 0.0 + y, z * k) for x, z in ((-0.022, 0.006), (0.0, 0.012), (0.022, 0.006), (0.014, -0.008), (-0.014, -0.008))] for y, k in ((0.0, 1.0), (0.030, 0.55), (0.050, 0.05))]).transformed(m3.translate(s * 0.036, 0.036, -0.002) @ m3.rotate_z(-s * 0.30)))
        skull = mesh.merge(head)
        skull.uvs = np.stack([np.asarray(skull.positions)[:, 0] * 2.0 + 0.1, np.asarray(skull.positions)[:, 1] * 2.0], axis=1).astype(F32)
        self.head = self.mk(skull)
        self.muzzle = self.mk(mesh.merge([mesh.sphere(0.0185, 16, 10).transformed(m3.translate(s * 0.012, -0.018, 0.050) @ m3.scale(1, 0.78, 0.75)) for s in (-1, 1)] + [mesh.sphere(0.013, 14, 8).transformed(m3.translate(0, -0.030, 0.045))]))
        self.hairs = self.mk(mesh.merge([mesh.sweep([(s * 0.018, -0.018 - 0.004 * k, 0.058), (s * 0.052, -0.012 - 0.010 * k, 0.058), (s * 0.088, -0.018 - 0.016 * k, 0.046)], (0.0007, 0.0006, 0.0002), 4) for s in (-1, 1) for k in (-1, 0, 1)]))
        self.nose = self.mk(mesh.sphere(0.0062, 12, 8).transformed(m3.translate(0, -0.006, 0.0635) @ m3.scale(1.2, 0.8, 0.7)))
        self.eyes = self.mk(mesh.merge([mesh.sphere(0.0125, 16, 10).transformed(m3.translate(s * 0.024, 0.010, 0.0455) @ m3.rotate_y(s * 0.42) @ m3.scale(1, 1, 0.5)) for s in (-1, 1)]))
        self.pupils = self.mk(mesh.merge([mesh.sphere(0.0066, 12, 8).transformed(m3.translate(s * 0.0252, 0.010, 0.0500) @ m3.rotate_y(s * 0.42) @ m3.scale(0.62, 1.3, 0.5)) for s in (-1, 1)]))

        self.mouth = self.mk(mesh.sphere(0.0095, 14, 8).transformed(m3.scale(1.0, 1.0, 0.6)))

    @staticmethod
    def _along(a) -> np.ndarray:
        """Where its tail runs, from its root (0) to its end (1)."""
        a = np.asarray(a, float)
        return np.stack([0.055 + 0.075 * np.sin(a * 2.4), np.full(a.shape, 0.022), -0.150 + 0.27 * a], axis=-1)

    @classmethod
    def _tail(cls, start: float = 0.0, end: float = 1.0) -> mesh.MeshData:
        a = np.linspace(start, end, 12)
        data = mesh.sweep(cls._along(a), (0.019 - 0.005 * a) * np.sqrt(np.clip((1.0 - a) * 9, 0.02, 1)), 12)
        data.uvs = np.stack([np.asarray(data.positions)[:, 2] * 1.6, np.zeros(len(data.positions))], axis=1).astype(F32)
        return data

    def pose(self, seat, ball, time: float = 0.0, doze: Doze | None = None) -> list:
        """Its pieces, lying at ``seat`` (x, height above the floor, z, degrees round) with its eyes on the ball."""
        d = doze or Doze()
        x, y, z, turn = seat
        plain = (1.0, 1.0, 1.0, 1.0)
        m = m3.translate(x, FLOOR + y + d.jump, z) @ m3.rotate_y(math.radians(turn)) @ m3.scale(1.25)
        breath = math.sin(time * 1.9) if d.breath is None else d.breath
        out = [(self.body, self.fur, m @ m3.scale(1 + 0.012 * breath, 1 + 0.020 * breath + 3.0 * d.jump, 1.0), plain), (self.paws, self.pale, m, plain)]
        # its tail lies round it, and swings from its root and from half-way
        root, half = self._along(0.0), self._along(0.59)
        swing = m3.translate(*root) @ m3.rotate_y(d.tail) @ m3.translate(*-root)
        out += [(self.tail, self.brush, m @ swing, plain), (self.tip, self.brush, m @ swing @ m3.translate(*half) @ m3.rotate_y(d.tip) @ m3.translate(*-half), plain)]
        inv = np.linalg.inv(m.astype(np.float64)) @ np.array((*(ball if d.look is None else d.look), 1.0))
        high = 0.178 + d.up
        to = inv[:3] - (0, high, 0.130)
        far = 1.15 if d.look is None else 1.75       # (it can turn its head a long way round, if it is worth it)
        yaw = max(-far, min(far, math.atan2(to[0], to[2] if d.look is not None else max(to[2], 1e-3))))
        nod = max(-0.35, min(0.45, math.atan2(-to[1], math.hypot(to[0], to[2])))) - 0.30 * d.mouth
        h = m @ m3.translate(0, high, 0.130) @ m3.rotate_y(yaw) @ m3.rotate_x(nod)
        out += [(self.head, self.down, h, plain), (self.muzzle, self.pale, h, plain), (self.nose, self.pink, h, plain), (self.hairs, self.whisker, h, plain)]
        lid = h @ m3.translate(0, 0.010, 0) @ m3.scale(1, d.lids, 1) @ m3.translate(0, -0.010, 0)
        out.append((self.eyes, self.eye, lid, plain))
        if d.lids > 0.3:
            out.append((self.pupils, self.slit, lid if d.wide <= 0 else self._wide(lid, d.wide), plain))
        if d.mouth > 0.02:
            out.append((self.mouth, self.inside, h @ m3.translate(0, -0.030 - 0.007 * d.mouth, 0.053) @ m3.scale(0.8, 1.35 * d.mouth, 1.0), plain))
        return out

    @staticmethod
    def _wide(m, k: float):
        """Its pupils when something is going on. (Both are one piece: they grow from between its eyes, and hardly move apart.)"""
        return m @ m3.translate(0, 0.010, 0.0018 * k) @ m3.scale(1 + 0.10 * k, 1 + 0.18 * k, 1.0) @ m3.translate(0, -0.010, 0)


class Cast:
    """Everyone in the room. ``lights``: a lamp of his own for whoever sits across, so that he is never lost in the dark."""

    def __init__(self, ctx, look: art3d.Look):
        self.gentleman = Gentleman(ctx, look.who) if look.who else None
        self.cat = Cat(ctx)
        self.lights = [PointLight((1.45, 0.95, 0.75), look.key[1], 0.9, 2.4, soft=0.3, haze=0.0)] if look.who else []

    @property
    def kept(self) -> list:
        """Everything of theirs that has to be on the graphics card before they can be seen."""
        return [thing for who in (self.gentleman, self.cat) if who is not None for thing in (*who.pieces, *who.textures)]

    def draw(self, r, table, paddles, ball, seat, time: float = 0.0, act: Act | None = None, doze: Doze | None = None) -> None:
        """``paddles``: where the middle of either one is (z). ``ball``: where the ball is. ``seat``: where the cat lies."""
        pieces = [] if self.gentleman is None else self.gentleman.pose(table.knob_at(1, paddles[1]), ball, time, act)
        if seat is not None:
            pieces += self.cat.pose(seat, ball, time, doze)
        for part, material, m, tint in pieces:
            if np.ndim(m) == 3:
                r.draw_instanced(part, material, m, tint)
            else:
                r.draw(part, material, m, tint)

    def release(self) -> None:
        for who in (self.gentleman, self.cat):
            if who is not None:
                who.release()

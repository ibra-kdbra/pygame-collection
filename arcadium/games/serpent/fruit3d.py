"""What falls down in the Glasshouse, and is eaten: four kinds of fruit that are worth the same, a golden star fruit that is worth more
and doesn't lie there for long, and a snail. Whoever has eaten the snail finds that everything has become slow.

Every kind stands on the floor at the origin and fits into one of the rules' cells. No two of them have the same outline.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.material import Material
from . import surfaces3d as sf
from .plants3d import bow, strip

F32 = np.float32
KINDS = ("mandarin", "strawberry", "plum", "dragon")
FRUIT = (*KINDS, "gold", "slow")                     # everything that is eaten, in the order of the interface's small pictures (``tools/serpent_fruit.py``)
LIGHT = {"mandarin": (255, 150, 60), "strawberry": (255, 80, 70), "plum": (190, 110, 255), "dragon": (255, 90, 160), "gold": (255, 200, 80), "slow": (90, 230, 255)}


def globe(shape, seg: int = 28, rings: int = 18, dent=None) -> mesh.MeshData:
    """A round thing: ``shape(k)`` gives how far out it is and how high, for k from 0 (its top) to 1. ``dent(turn, k)``: a factor for how far out."""
    k, u = np.mgrid[0:rings + 1, 0:seg + 1].astype(np.float64)
    k, u = k.reshape(-1) / rings, u.reshape(-1) / seg
    r, y = shape(k)
    a = u * math.tau
    if dent is not None:
        r = r * dent(a, k)
    pos = np.stack([r * np.cos(a), y, -r * np.sin(a)], axis=1)
    idx = mesh._grid_indices(rings, seg)[:, [0, 2, 1, 3, 5, 4]].reshape(-1)
    out = mesh.MeshData(pos, None, np.stack([u, k], axis=1), idx)
    n = out.normals.reshape(rings + 1, seg + 1, 3).copy()
    n[:, 0] = n[:, -1] = n[:, 0] + n[:, -1]
    n[0], n[-1] = (0, 1, 0), (0, -1, 0)
    n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-9)
    return mesh.MeshData(pos, n, out.uvs, idx)


def _ball(r: float, flat: float = 1.0, dip: float = 0.0):
    """A ball standing on the floor, ``dip`` metres deep where its stalk is."""
    def shape(k):
        t = k * math.pi
        return r * np.sin(t), r * flat * (1 + np.cos(t)) - dip * np.exp(-(k / 0.10) ** 2)
    return shape


def _leaves(turns, root, size: float, wide: float = 0.30, rise: float = 0.5, droop: float = 0.9) -> mesh.MeshData:
    return mesh.merge([strip(bow(root, t, rise, size, droop, 6), (0, 1, 0), size * wide, cols=4, fold=0.18) for t in turns])


def mandarin() -> dict:
    return {"mandarin": globe(_ball(0.098, 0.86, 0.012), dent=lambda a, k: 1 + 0.012 * np.cos(9 * a) * np.sin(k * math.pi)),
            "stalk": mesh.sweep([(0, 0.150, 0), (0.004, 0.175, 0), (0.012, 0.196, 0.004)], 0.007, 6), "leaf": _leaves((1.2, 3.9), (0.006, 0.178, 0), 0.105)}


def strawberry() -> dict:
    def shape(k):
        r = 0.094 * np.sin(np.clip(k, 0, 1) ** 0.62 * math.pi) ** 0.86
        return r, 0.182 * (1 - k ** 1.15) + 0.002 - 0.014 * np.exp(-(k / 0.12) ** 2)
    tip = m3.translate(0.0, 0.080, 0.0) @ m3.rotate_x(0.75) @ m3.translate(0.0, -0.088, 0.0)         # (it lies on its side a little, with its leaves up)
    crown = mesh.merge([_leaves([math.tau * i / 8 for i in range(8)], (0, 0.168, 0), 0.082, 0.24, 0.25, 1.1)])
    return {"strawberry": globe(shape).transformed(tip), "leaf": crown.transformed(tip), "stalk": mesh.sweep([(0, 0.168, 0), (0.0, 0.200, 0), (0.014, 0.222, 0)], 0.006, 6).transformed(tip)}


def plum() -> dict:
    def shape(k):
        t = k * math.pi
        return 0.082 * np.sin(t) ** 0.94, 0.106 * (1 + np.cos(t)) - 0.018 * np.exp(-(k / 0.10) ** 2)
    lie = m3.translate(0.0, 0.086, 0.0) @ m3.rotate_z(0.95) @ m3.rotate_y(0.8) @ m3.translate(0.0, -0.106, 0.0)
    return {"plum": globe(shape, dent=lambda a, k: 1 - 0.075 * np.exp(-((a - math.pi) / 0.16) ** 2)).transformed(lie),
            "stalk": mesh.sweep([(0, 0.192, 0), (0.006, 0.224, 0), (0.022, 0.250, 0)], 0.006, 6).transformed(lie), "leaf": _leaves((2.2,), (0.004, 0.214, 0), 0.115).transformed(lie)}


def dragon() -> dict:
    def shape(k):
        t = k * math.pi
        return 0.080 * np.sin(t) ** 0.90, 0.108 * (1 + np.cos(t))
    lie = m3.translate(0.0, 0.082, 0.0) @ m3.rotate_x(0.62) @ m3.rotate_z(0.35) @ m3.translate(0.0, -0.108, 0.0)
    flaps = []
    for i in range(24):
        k = 0.10 + 0.76 * i / 23
        a = i * 2.399
        r, y = shape(np.array([k]))
        flaps.append(strip(bow((math.sin(a) * r[0] * 0.94, y[0], math.cos(a) * r[0] * 0.94), a, 0.75 - 0.5 * k, 0.058 + 0.030 * (1 - k), -0.7, 5), (0, 1, 0), 0.024, cols=2, fold=0.2))
    return {"dragon": globe(shape).transformed(lie), "flap": mesh.merge(flaps).transformed(lie)}


def star() -> dict:
    """A star fruit standing up, so that from above one sees why it is called that."""
    n, rings = 60, []
    a = np.linspace(0, math.tau, n, endpoint=False)
    five = np.abs(np.mod(a * 5 / math.tau, 1.0) - 0.5) * 2                    # 1 at each of its edges
    out = 0.40 + 0.60 * five ** 1.35
    for k in np.linspace(0, 1, 15):
        big = 0.118 * (1 - abs(k * 2 - 1.05) ** 2.6) ** 0.55 if abs(k * 2 - 1.05) < 1 else 0.012
        rings.append(np.stack([np.cos(a) * out * big, np.full(n, 0.004 + 0.176 * k), -np.sin(a) * out * big], axis=1))
    return {"star": mesh.loft(rings), "stalk": mesh.sweep([(0, 0.176, 0), (0, 0.196, 0), (0.008, 0.212, 0)], 0.006, 6)}


def snail() -> dict:
    """On its way to the left, in no hurry."""
    t = np.linspace(0, 1, 74)
    turn, grow = t * math.tau * 2.7, t ** 1.7
    way = np.stack([np.cos(turn) * 0.058 * grow, 0.112 + np.sin(turn) * 0.058 * grow, 0.030 * (1 - grow)], axis=1)
    house = mesh.sweep(way, 0.006 + 0.040 * grow, 14)
    foot = np.array([(0.115, 0.010, 0.012), (0.070, 0.016, 0.010), (0.010, 0.024, 0.008), (-0.055, 0.028, 0.008), (-0.092, 0.044, 0.010), (-0.112, 0.078, 0.012), (-0.122, 0.086, 0.013)])
    body = mesh.sweep(foot, (0.004, 0.018, 0.029, 0.029, 0.025, 0.022, 0.010), 12)
    eyes = [mesh.sweep([(-0.108, 0.086, 0.012 + s * 0.012), (-0.120, 0.118, 0.012 + s * 0.026), (-0.130, 0.140, 0.012 + s * 0.034)], (0.0062, 0.0046, 0.0040), 6) for s in (-1, 1)]
    balls = [mesh.sphere(0.0088, 10, 8).transformed(m3.translate(-0.131, 0.143, 0.012 + s * 0.035)) for s in (-1, 1)]
    return {"shell": house.transformed(m3.rotate_y(-0.35)), "body": mesh.merge([body, *eyes]).transformed(m3.rotate_y(-0.35)), "dot": mesh.merge(balls).transformed(m3.rotate_y(-0.35))}


MAKE = {"mandarin": mandarin, "strawberry": strawberry, "plum": plum, "dragon": dragon, "gold": star, "slow": snail}


class Fruit:
    """All of them on the graphics card."""

    def __init__(self, ctx, green: Material):
        """``green``: what leaves are made of here."""
        from ...engine.textures import Later

        self.pictures = []

        def tex(picture, **kw):
            self.pictures.append(Later(ctx, picture, **{"repeat": True, "bleed": False, **kw}))
            return self.pictures[-1]

        def skin(name, s, **kw):
            return Material(name, metallic=1.0, roughness=1.0, base_color_tex=tex(s.colour), metal_rough_tex=tex(s.surface, srgb=False), normal_tex=tex(s.normal, srgb=False), **kw)

        self.skins = {
            "mandarin": skin("a mandarin", sf.mandarin(), coat=0.35, coat_roughness=0.22), "strawberry": skin("a strawberry", sf.strawberry(), coat=0.6, coat_roughness=0.14),
            "plum": skin("a plum", sf.plum()), "dragon": skin("a dragon fruit", sf.dragon(), coat=0.25, coat_roughness=0.25),
            "flap": skin("its flaps", sf.flap(), alpha_mode="mask", double_sided=True, translucency=0.5), "leaf": green, "stalk": Material("a fruit's stalk", base_color=(98, 108, 48), roughness=0.7),
            "star": skin("a star fruit", sf.star(), coat=0.8, coat_roughness=0.08, emissive=(255, 170, 30), emissive_strength=0.22),
            "shell": skin("a snail's house", sf.shell(), coat=0.7, coat_roughness=0.10, shimmer=0.35, film=0.5, emissive=(30, 150, 190), emissive_strength=0.10),
            "body": Material("a snail", base_color=(150, 176, 190), roughness=0.28, coat=0.5, coat_roughness=0.12), "dot": Material("a snail's eyes", base_color=(16, 18, 30), roughness=0.1),
        }
        self.parts = {kind: [(mesh.Mesh(ctx, data), self.skins[part]) for part, data in make().items()] for kind, make in MAKE.items()}

    def draw(self, r, kind: str, x: float, z: float, turn: float = 0.0, size: float = 1.0, high: float = 0.0) -> None:
        if kind == "gold":                           # it leans towards whoever looks at it, and spins like that
            at = m3.translate(x, high + 0.020, z - 0.035) @ m3.rotate_x(0.42) @ m3.rotate_y(turn) @ m3.scale(size)
        else:
            at = m3.translate(x, high, z) @ m3.rotate_y(turn) @ m3.scale(size)
        for shape, skin in self.parts[kind]:
            r.draw(shape, skin, at)

    @property
    def kept(self) -> list:
        return [*self.pictures, *(shape for parts in self.parts.values() for shape, _s in parts)]

    def release(self) -> None:
        for thing in self.kept:
            thing.release()

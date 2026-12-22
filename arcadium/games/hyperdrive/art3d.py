"""Hyperdrive's art for the engine: five sector worlds, the ship and the obstacles, all made in code.

Every sector is a different place over the same glowing grid: a synthwave dusk,
a green data void, the surface of a star, a crystal plain under an aurora and a
violet nebula. Obstacles are dark glass blocks outlined in light, so they read
against any sky. Units are metres; the ship flies towards -z.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ...engine import mesh, procedural, textures
from ...engine import math3d as m3
from ...engine.material import Material, srgb_to_linear


def lin(c, k: float = 1.0) -> tuple:
    return (srgb_to_linear(c[0]) * k, srgb_to_linear(c[1]) * k, srgb_to_linear(c[2]) * k, 1.0)


# ---------------------------------------------------------------------------- sectors
@dataclass(frozen=True)
class Sector:
    key: str
    name: str
    zenith: tuple
    horizon: tuple
    glow: tuple                 # light along the horizon
    stars: float
    fog: tuple
    density: float
    floor: tuple                # floor base colour
    grid: tuple                 # grid line colour
    grid_k: float               # grid line brightness
    mirror: float               # how much the floor reflects
    obs: tuple                  # three obstacle edge colours
    accent: tuple               # the ship's engines and trail
    orb: tuple
    scenery: str                # ridges, monoliths, corona, crystals or rings
    sun: tuple | None = None    # retro sun colours (top, bottom), or None
    post: dict = field(default_factory=dict)


SECTORS = (
    Sector("dusk", "Neon Dusk", (20, 8, 52), (170, 44, 130), (255, 90, 170), 0.8, (90, 26, 90), 0.0045,
           (10, 6, 22), (255, 84, 190), 2.4, 0.35, ((70, 200, 255), (255, 90, 190), (150, 110, 255)),
           (90, 220, 255), (255, 226, 120), "ridges", ((255, 214, 96), (255, 64, 150)),
           dict(exposure=1.15, saturation=1.12, tint=(1.03, 0.97, 1.04))),
    Sector("emerald", "Emerald Void", (2, 14, 18), (14, 90, 80), (40, 220, 160), 0.5, (6, 40, 36), 0.007,
           (3, 12, 14), (70, 255, 180), 2.6, 0.45, ((255, 190, 70), (40, 220, 200), (180, 240, 90)),
           (255, 196, 80), (255, 244, 170), "monoliths", None,
           dict(exposure=1.25, saturation=1.05, tint=(0.96, 1.04, 1.0))),
    Sector("solar", "Solar Flare", (38, 8, 22), (255, 120, 44), (255, 150, 60), 0.0, (120, 40, 20), 0.005,
           (40, 10, 4), (255, 170, 70), 2.2, 0.0, ((255, 84, 84), (255, 170, 60), (190, 100, 255)),
           (255, 240, 220), (120, 240, 255), "corona", ((255, 250, 210), (255, 110, 40)),
           dict(exposure=0.95, saturation=1.1, tint=(1.05, 0.98, 0.94))),
    Sector("ice", "Ice Storm", (6, 14, 44), (110, 160, 230), (140, 220, 255), 0.9, (60, 90, 140), 0.006,
           (24, 36, 60), (160, 226, 255), 2.0, 0.85, ((230, 240, 255), (110, 140, 255), (255, 110, 190)),
           (255, 120, 200), (255, 238, 130), "crystals", None,
           dict(exposure=1.1, saturation=1.0, tint=(0.97, 1.0, 1.05))),
    Sector("abyss", "Violet Abyss", (8, 2, 28), (90, 40, 200), (200, 90, 255), 1.0, (40, 16, 80), 0.0035,
           (8, 4, 22), (176, 116, 255), 3.0, 0.7, ((190, 245, 90), (255, 110, 200), (110, 200, 255)),
           (190, 245, 90), (255, 232, 120), "rings", None,
           dict(exposure=1.2, saturation=1.15, tint=(1.0, 0.96, 1.06))),
)


def sector_for(n: int) -> Sector:
    """Sector ``n`` (0-based) cycles through the five worlds."""
    return SECTORS[n % len(SECTORS)]


# ---------------------------------------------------------------------------- textures
def grid_texture(ctx, cells: int = 1, size: int = 256, line: float = 0.035, minor: float = 0.0):
    """White grid lines on black (emission); ``cells`` lines per repeat, soft-edged so they never shimmer."""
    u = (np.arange(size) + 0.5) / size * cells
    d = np.abs(u - np.round(u)) / cells * size                          # pixels to the nearest line
    w = line * size
    a = np.clip(1.0 - (d - w * 0.5) / 2.0, 0.0, 1.0)
    glow = np.exp(-(d / (w * 3.0)) ** 2) * 0.35
    v = np.maximum(a, glow)
    if minor > 0:
        u2 = (np.arange(size) + 0.5) / size * cells * 4
        d2 = np.abs(u2 - np.round(u2)) / (cells * 4) * size
        v = np.maximum(v, np.clip(1.0 - (d2 - 1.0) / 1.5, 0.0, 1.0) * minor)
    img = np.maximum(v[None, :], v[:, None])
    rgba = np.zeros((size, size, 4), np.uint8)
    rgba[..., :3] = (np.clip(img, 0, 1) * 255).astype(np.uint8)[..., None]
    rgba[..., 3] = 255
    return textures.from_array(ctx, rgba, repeat=True)


def edge_texture(ctx, size: int = 128, width: float = 0.06):
    """A glowing frame around each face: blocks drawn in outline, like the classic game's wireframe."""
    u = (np.arange(size) + 0.5) / size
    d = np.minimum(u, 1 - u)
    e = np.clip(1.0 - (d - width) / 0.02, 0, 1) + np.exp(-((d - width) / 0.05) ** 2) * 0.3
    img = np.clip(np.maximum(e[None, :], e[:, None]), 0, 1)
    rgba = np.zeros((size, size, 4), np.uint8)
    rgba[..., :3] = (img * 255).astype(np.uint8)[..., None]
    rgba[..., 3] = 255
    return textures.from_array(ctx, rgba)


def sun_texture(ctx, top, bottom, size: int = 512):
    """The retro sun: a gradient disc cut by widening bars towards its base (alpha marks the cuts)."""
    y, x = np.mgrid[0:size, 0:size]
    fx = (x + 0.5) / size * 2 - 1
    fy = (y + 0.5) / size * 2 - 1
    r = np.hypot(fx, fy)
    disc = r < 1.0
    k = (fy + 1) / 2
    col = np.array(top, np.float32)[None, None] * (1 - k[..., None]) + np.array(bottom, np.float32)[None, None] * \
        k[..., None]
    bars = np.ones_like(fy, bool)
    yy, gap = 0.12, 0.025
    while yy < 1.0:
        bars &= ~((fy > yy) & (fy < yy + gap))
        yy += gap + 0.11
        gap += 0.018
    rgba = np.zeros((size, size, 4), np.uint8)
    rgba[..., :3] = np.clip(col, 0, 255).astype(np.uint8)
    rgba[..., 3] = ((disc & bars) * 255).astype(np.uint8)
    return textures.from_array(ctx, rgba)


def plasma_texture(ctx, size: int = 256, seed: int = 4):
    """Molten star surface: bright cells with dark seams (emission)."""
    a = procedural.fbm(size, size, cells=6, octaves=4, seed=seed)
    b = procedural.fbm(size, size, cells=14, octaves=3, seed=seed + 1)
    v = np.clip((a * 0.7 + b * 0.5) - 0.25, 0, 1) ** 1.6
    rgba = np.zeros((size, size, 4), np.uint8)
    rgba[..., 0] = np.clip(255 * (0.4 + v), 0, 255)
    rgba[..., 1] = np.clip(255 * v * 0.75, 0, 255)
    rgba[..., 2] = np.clip(255 * v * 0.3, 0, 255)
    rgba[..., 3] = 255
    return textures.from_array(ctx, rgba, repeat=True)


def curtain_texture(ctx, colour, w: int = 256, h: int = 128, seed: int = 2):
    """An aurora curtain: bright at the foot, fading upwards, in rippling folds (alpha for blending)."""
    rng = np.random.default_rng(seed)
    x = np.arange(w) / w
    folds = 0.6 + 0.4 * np.sin(x * math.tau * 3 + rng.uniform(0, 6)) * np.sin(x * math.tau * 7 + rng.uniform(0, 6))
    sides = np.clip(np.minimum(x, 1 - x) / 0.22, 0, 1) ** 1.5           # the curtain thins out at either end
    y = 1 - (np.arange(h) + 0.5) / h
    a = (y[:, None] ** 2.2) * (folds * sides)[None, :]
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[..., :3] = colour
    rgba[..., 3] = (np.clip(a, 0, 1) * 255).astype(np.uint8)
    return textures.from_array(ctx, rgba, bleed=False)


# ---------------------------------------------------------------------------- meshes
def _ring(r: float, y: float, sides: int, turn: float = 0.0, sx: float = 1.0, sz: float = 1.0):
    return [(r * sx * math.cos(a + turn), y, -r * sz * math.sin(a + turn))
            for a in np.linspace(0, math.tau, sides, endpoint=False)]


def pyramid_mesh() -> mesh.MeshData:
    """A square pyramid, 1 m across and 1 m tall, standing on y=0."""
    return mesh.loft([_ring(0.7071, 0.0, 4, math.pi / 4), _ring(0.004, 1.0, 4, math.pi / 4)])


def crystal_mesh() -> mesh.MeshData:
    """A six-sided ice spire, 1 m wide and 1 m tall."""
    return mesh.loft([_ring(0.42, 0.0, 6), _ring(0.5, 0.35, 6), _ring(0.3, 0.8, 6), _ring(0.01, 1.0, 6)])


def ridge_mesh(seed: int, width: float = 1400.0, depth: float = 90.0, height: float = 60.0, n: int = 48):
    """Low-poly mountains: a strip of peaks along x, sloping back from y=0 in front to the peaks behind."""
    rng = np.random.default_rng(seed)
    xs = np.linspace(-width / 2, width / 2, n)
    peaks = height * (0.25 + 0.75 * rng.random(n) ** 1.4)
    peaks[0] = peaks[-1] = 0.0
    pos, uv, idx = [], [], []
    for i, x in enumerate(xs):
        pos += [(x, 0.0, depth / 2), (x + rng.uniform(-8, 8), peaks[i], rng.uniform(-depth / 4, depth / 4))]
        uv += [(x / 12.0, 0.0), (x / 12.0, peaks[i] / 12.0)]
    for i in range(n - 1):
        a = i * 2
        idx += [a, a + 2, a + 1, a + 1, a + 2, a + 3]
    return mesh.MeshData(np.array(pos), None, np.array(uv), np.array(idx, np.uint32))


# The ship's hull matches the game's hit box (0.58 m either side, 0.8 m front and back; the slim nose runs a
# little further). The wings reach the near-miss line, 0.9 m beyond the hull: a wing over a block is a near
# miss, the hull touching it is a crash.
HULL_HALF_W = 0.58
WING_REACH = 1.45


def ship_rings():
    """Cross-sections of the ship's hull from nose (-z) to tail (+z): a flat arrowhead."""
    rings = []
    for z, w, top, bot in ((-1.45, 0.03, 0.02, 0.0), (-1.1, 0.2, 0.11, 0.05), (-0.55, 0.4, 0.24, 0.1),
                           (0.0, 0.53, 0.33, 0.12), (0.5, 0.58, 0.28, 0.12), (0.85, 0.5, 0.2, 0.1)):
        half = [(0.0, -bot), (w * 0.7, -bot), (w, 0.0), (w * 0.6, top * 0.85), (0.0, top)]
        left = [(-x, y) for x, y in reversed(half[1:-1])]
        rings.append([(x, y, z) for x, y in half + left])
    return rings


def wing_data() -> mesh.MeshData:
    """The swept wings and the two tail fins, as one mesh."""
    box = mesh.box
    wing = box(1.0, 0.05, 1.0)
    parts = []
    span = WING_REACH - 0.35                                  # from the hull's side to the tip
    for sx in (-1, 1):
        m = m3.translate(sx * (0.35 + span / 2 * 0.86), -0.02, 0.38) @ m3.rotate_y(-sx * 0.55) \
            @ m3.scale(span, 1.0, 0.55)
        parts.append(wing.transformed(m))
        parts.append(box(0.05, 0.42, 0.45).transformed(m3.translate(sx * 0.36, 0.28, 0.62)
                                                       @ m3.rotate_z(-sx * 0.25)))
    return mesh.merge(parts)


class ShipModel:
    """The player's ship: hull, swept wings, fins, a glass canopy and two glowing engines."""

    def __init__(self, ctx):
        self.hull = mesh.Mesh(ctx, mesh.loft(ship_rings()))
        canopy = [[(x * 0.34, y * 0.6 + 0.15, z * 0.8 - 0.08) for x, y, z in ring] for ring in ship_rings()[1:5]]
        self.canopy = mesh.Mesh(ctx, mesh.loft(canopy))
        self.spine = m3.translate(0.0, 0.3, 0.4) @ m3.scale(0.05, 0.04, 0.8)            # a light down the back
        self.wings = mesh.Mesh(ctx, wing_data())
        span = WING_REACH - 0.35
        self.engines = [m3.translate(sx * 0.26, 0.05, 0.88) @ m3.rotate_x(math.pi / 2) @ m3.scale(0.14, 0.1, 0.14)
                        for sx in (-1, 1)]
        # lights along the swept wings' trailing tips, at the near-miss line
        tip_z = 0.38 + math.sin(0.55) * span / 2
        self.tips = [m3.translate(sx * (WING_REACH - 0.2), 0.02, tip_z) @ m3.rotate_y(-sx * 0.55)
                     @ m3.scale(0.4, 0.05, 0.06) for sx in (-1, 1)]


class Art:
    """Meshes and materials shared by every sector, and each sector's own (made when first needed)."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.cube = mesh.Mesh(ctx, mesh.box(1.0, 1.0, 1.0))
        self.pyramid = mesh.Mesh(ctx, pyramid_mesh())
        self.crystal = mesh.Mesh(ctx, crystal_mesh())
        self.orb = mesh.Mesh(ctx, mesh.sphere(0.5, 24, 12))
        self.cylinder = mesh.Mesh(ctx, mesh.cylinder(1.0, 1.0, 20))
        self.torus = mesh.Mesh(ctx, mesh.torus(1.0, 0.035, 96, 8))
        self.card = mesh.Mesh(ctx, mesh.MeshData([(-0.5, -0.5, 0), (0.5, -0.5, 0), (0.5, 0.5, 0), (-0.5, 0.5, 0)],
                                                 [(0, 0, 1)] * 4, [(0, 1), (1, 1), (1, 0), (0, 0)],
                                                 [0, 1, 2, 0, 2, 3]))
        self.floor = mesh.Mesh(ctx, mesh.plane(1200.0, 1200.0, 1, uv_scale=1 / 4))
        self.ridges = [mesh.Mesh(ctx, ridge_mesh(s)) for s in (3, 9)]
        self.ship = ShipModel(ctx)
        self.edges = edge_texture(ctx)
        self.grid = grid_texture(ctx, line=0.026, minor=0.12)
        self.glow = Material("glow", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=6.0)
        self.hull_mat = Material("hull", base_color=(226, 232, 248), metallic=0.35, roughness=0.3,
                                 emissive=(60, 64, 80), emissive_strength=0.6)
        self.wing_mat = Material("wing", base_color=(120, 126, 150), metallic=0.5, roughness=0.3)
        self.canopy_mat = Material("canopy", base_color=(60, 120, 160), metallic=0.9, roughness=0.05,
                                   emissive=(80, 160, 220), emissive_strength=0.35)
        self.dark = Material("dark", base_color=(18, 18, 26), metallic=0.4, roughness=0.4)
        self._sectors: dict = {}

    def sector(self, s: Sector) -> dict:
        got = self._sectors.get(s.key)
        if got is not None:
            return got
        ctx = self.ctx
        floor_tex = plasma_texture(ctx) if s.key == "solar" else self.grid
        floor = Material(f"floor_{s.key}", base_color=s.floor, roughness=0.26 if s.mirror else 0.6, metallic=0.2,
                         emissive=s.grid, emissive_strength=s.grid_k, emissive_tex=floor_tex,
                         planar_reflection=s.mirror)
        block = Material(f"block_{s.key}", base_color=(14, 14, 22), metallic=0.6, roughness=0.18,
                         emissive=(255, 255, 255), emissive_strength=3.0, emissive_tex=self.edges)
        got = dict(floor=floor, block=block)
        if s.sun is not None:
            tex = sun_texture(ctx, *s.sun)
            got["sun"] = Material(f"sun_{s.key}", base_color=(0, 0, 0), base_color_tex=tex, emissive=(255, 255, 255),
                                  emissive_strength=2.4 if s.key == "dusk" else 3.2, emissive_tex=tex,
                                  alpha_mode="mask", alpha_cutoff=0.5, fog=0.0, double_sided=True)
        if s.scenery == "ridges":
            got["ridge"] = Material("ridge", base_color=(12, 6, 26), roughness=0.8, emissive=s.grid,
                                    emissive_strength=1.6, emissive_tex=self.grid, fog=0.45)
        elif s.scenery == "monoliths":
            got["monolith"] = Material("monolith", base_color=(6, 10, 12), metallic=0.7, roughness=0.25,
                                       emissive=s.grid, emissive_strength=2.0, emissive_tex=self.edges)
        elif s.scenery == "corona":
            got["flare"] = Material("flare", base_color=(0, 0, 0), emissive=(255, 140, 50), emissive_strength=5.0,
                                    fog=0.2)
        elif s.scenery == "crystals":
            got["crystal"] = Material("crystal", base_color=(150, 200, 255), metallic=0.85, roughness=0.08,
                                      emissive=(90, 160, 255), emissive_strength=0.4)
            got["aurora"] = [Material(f"aurora{i}", base_color=(255, 255, 255), base_color_tex=curtain_texture(
                ctx, col, seed=i), emissive=(255, 255, 255), emissive_strength=1.6, emissive_tex=curtain_texture(
                ctx, col, seed=i), alpha_mode="blend", alpha=0.45, fog=0.0, double_sided=True)
                for i, col in enumerate(((80, 255, 170), (120, 200, 255)))]
        elif s.scenery == "rings":
            got["ring"] = Material("ring", base_color=(0, 0, 0), emissive=(200, 120, 255), emissive_strength=4.0,
                                   fog=0.3)
        self._sectors[s.key] = got
        return got

    def release(self) -> None:
        """Free every mesh and texture (when the window closes)."""
        meshes = [m for owner in (self, self.ship) for value in vars(owner).values()
                  for m in (value if isinstance(value, (list, tuple)) else [value]) if isinstance(m, mesh.Mesh)]
        mats = [m for look in self._sectors.values() for value in look.values()
                for m in (value if isinstance(value, list) else [value])]
        textures = [self.edges, self.grid, *(t for m in mats for t in (m.base_color_tex, m.emissive_tex) if t is not None)]
        for obj in {id(o): o for o in (*meshes, *(getattr(t, "gl", t) for t in textures))}.values():
            obj.release()
        self._sectors.clear()

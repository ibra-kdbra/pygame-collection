"""Neon Highway remake: the target scene for the Direction phase (docs/remakes/neon-highway.md).

    python tools/demos/neon_highway_target.py

A night drive into a neon downtown, drawn by the engine: a wet road that mirrors
the city, streetlights, barriers with neon trim, towers with lit windows, traffic
and the player's car with its underglow, plus the planned HUD. Everything is made
in code: no downloaded assets.

Keys: Up/Down change speed, Left/Right change lane, H hides the HUD.
``--look`` picks a stage mood: downtown (default), sunset, harbour or dawn.
"""

from __future__ import annotations

import math

import numpy as np
import pygame
from common import Demo, run

from arcadium.engine import Frame, mesh, procedural, textures
from arcadium.engine import math3d as m3
from arcadium.engine.environment import Environment
from arcadium.engine.material import Material
from arcadium.engine.renderer3d import Camera, Fog, PointLight, Renderer3D, SpotLight

LANE = 3.6
HALF = LANE * 1.5 + 1.2            # three lanes plus a shoulder each side
ROAD_LEN = 900.0
PINK, CYAN, VIOLET, AMBER = (255, 60, 170), (60, 220, 255), (150, 90, 255), (255, 170, 60)

# Stage moods: the sky, the haze, how lit the city is, and the grade.
LOOKS = {
    "downtown": dict(title=("STAGE 2", "Neon Downtown"), sky="night", fog=(52, 24, 78), density=0.011, windows=1.0,
                     lamps=420.0, post=dict(exposure=1.35, saturation=1.12, tint=(1.0, 0.97, 1.04))),
    "sunset": dict(title=("STAGE 1", "Sunset Strip"), sky="sunset", fog=(150, 70, 90), density=0.006, windows=0.45,
                   lamps=160.0, post=dict(exposure=1.0, saturation=1.15, tint=(1.04, 0.98, 0.98))),
    "harbour": dict(title=("STAGE 3", "Harbour Fog"), sky="fog", fog=(24, 60, 78), density=0.03, windows=0.8,
                    lamps=480.0, post=dict(exposure=1.45, saturation=1.0, tint=(0.95, 1.02, 1.05))),
    "dawn": dict(title=("STAGE 4", "Dawn Run"), sky="dawn", fog=(176, 150, 176), density=0.005, windows=0.2,
                 lamps=60.0, post=dict(exposure=0.95, saturation=1.08, tint=(1.0, 0.98, 1.02))),
}


# ---------------------------------------------------------------------------- the road's path
def centre(z: float) -> tuple[float, float]:
    """x and y of the road's centre line at distance -z ahead: straight, then a long right-hand bend over a rise."""
    d = max(0.0, -z - 90.0)
    x = 0.0011 * d * d
    y = 3.0 * (1 - math.cos(min(d, 400.0) / 400.0 * math.pi)) * 0.5
    return x, y


def heading(z: float) -> float:
    x0, _ = centre(z)
    x1, _ = centre(z - 1.0)
    return math.atan2(x1 - x0, 1.0)


def place(z: float, lateral: float, up: float = 0.0, extra=None) -> np.ndarray:
    """A matrix at ``lateral`` metres right of the centre line, ``-z`` metres ahead, turned with the road."""
    x, y = centre(z)
    a = heading(z)
    m = m3.translate(x + lateral * math.cos(a), y + up, z + lateral * math.sin(a)) @ m3.rotate_y(-a)
    return m if extra is None else m @ extra


def road_mesh(width: float, z0: float, z1: float, step: float = 2.0, offset: float = 0.0) -> mesh.MeshData:
    """A strip following the road between z0 and z1 (z0 > z1), ``width`` wide, centred ``offset`` to the right."""
    rows = int((z0 - z1) / step) + 1
    pos, uv, idx = [], [], []
    for j in range(rows):
        z = z0 - j * step
        x, y = centre(z)
        a = heading(z)
        for s in (-1, 1):
            lat = offset + s * width / 2
            pos.append((x + lat * math.cos(a), y, z + lat * math.sin(a)))
            uv.append(((s + 1) / 2 * width / 10.0, j * step / 10.0))
    for j in range(rows - 1):
        a = j * 2
        idx += [a, a + 1, a + 2, a + 1, a + 3, a + 2]            # counter-clockwise from above: faces up
    return mesh.MeshData(np.array(pos), None, np.array(uv), np.array(idx, np.uint32))


# ---------------------------------------------------------------------------- cars
def car_rings(params, top: bool):
    """Cross-sections of a car body (``top`` False) or its glass cabin (True)."""
    rings = []
    for z, w, hb, hs, wc, hr in params:
        if not top:
            half = [(0.0, hb), (w * 0.9, hb), (w, hb + 0.12), (w, hs), (w * 0.95, hs + 0.05), (wc, hs + 0.08),
                    (wc * 0.5, hs + 0.1), (0.0, hs + 0.1)]
        else:
            base = hs + 0.06
            half = [(0.0, base), (wc * 0.98, base), (wc, base + 0.02), (wc * 0.8, hr), (0.0, hr)]
        right = half
        left = [(-px, py) for px, py in reversed(half[1:-1])]
        ring = right + left
        rings.append([(px, py, z) for px, py in ring])
    return rings


SPORT = [  # z, half width, bottom, shoulder, cabin half width, roof
    (-2.30, 0.72, 0.22, 0.44, 0.50, 0.50), (-2.05, 0.88, 0.20, 0.56, 0.62, 0.62), (-1.45, 0.95, 0.19, 0.64, 0.70, 0.70),
    (-0.85, 0.97, 0.19, 0.68, 0.72, 0.80), (-0.25, 0.99, 0.19, 0.70, 0.70, 1.13), (0.55, 1.00, 0.19, 0.72, 0.68, 1.12),
    (1.25, 1.00, 0.19, 0.75, 0.74, 0.92), (1.85, 0.99, 0.20, 0.79, 0.84, 0.84), (2.28, 0.94, 0.22, 0.77, 0.84, 0.79),
]
SEDAN = [
    (-2.20, 0.78, 0.25, 0.58, 0.60, 0.62), (-1.90, 0.88, 0.24, 0.70, 0.70, 0.74), (-1.10, 0.90, 0.24, 0.76, 0.76, 0.82),
    (-0.55, 0.90, 0.24, 0.78, 0.78, 1.32), (0.75, 0.90, 0.24, 0.80, 0.78, 1.34), (1.35, 0.90, 0.24, 0.82, 0.80, 1.00),
    (2.20, 0.86, 0.26, 0.82, 0.80, 0.86),
]


def cabin_params(params):
    return [p for p in params if p[5] > p[3] + 0.15]


class Car:
    def __init__(self, ctx, params, paint, tail_w=1.7, glow=None):
        self.body = mesh.Mesh(ctx, mesh.loft(car_rings(params, False)))
        self.cabin = mesh.Mesh(ctx, mesh.loft(car_rings(cabin_params(params), True)))
        self.paint = Material(base_color=paint, metallic=0.6, roughness=0.22)
        self.glass = Material(base_color=(8, 10, 14), metallic=0.9, roughness=0.06)
        self.tail_z = params[-1][0]
        self.tail_y = params[-1][3] - 0.08
        self.tail_w = tail_w
        self.front_z = params[0][0]
        self.glow = glow


def draw_car(r, car: Car, lib, m):
    r.draw(car.body, car.paint, m)
    r.draw(car.cabin, car.glass, m)
    for sx in (-1, 1):
        for zz in (car.front_z + 0.75, car.tail_z - 0.7):
            r.draw(lib["wheel"], lib["tyre"], m @ m3.translate(sx * 0.86, 0.34, zz) @ m3.rotate_z(math.pi / 2))
    r.draw(lib["bar"], lib["tail"], m @ m3.translate(0, car.tail_y, car.tail_z + 0.02) @ m3.scale(car.tail_w, 1, 1))
    for sx in (-1, 1):
        r.draw(lib["lamp"], lib["head"], m @ m3.translate(sx * 0.62, car.tail_y - 0.12, car.front_z - 0.01))
    if car.glow is not None:
        r.draw(lib["skirt"], car.glow, m @ m3.translate(0, 0.12, 0))


# ---------------------------------------------------------------------------- materials
def asphalt(ctx):
    n = 512
    grain = procedural.fbm(n, n, cells=48, octaves=3, seed=11)
    wear = procedural.fbm(n, n, cells=6, octaves=4, seed=5)
    dry = np.clip((procedural.fbm(n, n, cells=2, octaves=3, seed=21) - 0.58) * 2.5, 0.0, 1.0)
    wet = 1.0 - dry
    shade = (30 + 14 * grain + 8 * wear) * (1 - 0.25 * wet)
    albedo = np.stack([shade, shade, shade * 1.04, np.full_like(shade, 255)], axis=-1).astype(np.uint8)
    rough = np.clip(0.3 + 0.2 * grain, 0, 1) * dry + (0.07 + 0.06 * grain) * wet
    mr = np.zeros((n, n, 4), np.uint8)
    mr[..., 0] = 255
    mr[..., 1] = (rough * 255).astype(np.uint8)
    mr[..., 3] = 255
    height = grain * (0.25 + 0.75 * dry)
    normal = textures.normal_map_from_height(height, 0.6)
    return Material("asphalt", base_color_tex=textures.from_array(ctx, albedo, repeat=True),
                    metal_rough_tex=textures.from_array(ctx, mr, srgb=False, repeat=True),
                    normal_tex=textures.from_array(ctx, normal, srgb=False, repeat=True),
                    roughness=1.0, planar_reflection=1.0)


def facade(ctx, seed: int, palette, wall=(18, 20, 28), glass=(34, 40, 56), busy=0.35, strength=1.4,
           metallic=0.4, rough=0.3):
    """Towers at night: rows of windows by floor, some floors lit like offices, some scattered, most dark."""
    rng = np.random.default_rng(seed)
    cells, px = 8, 32
    n = cells * px
    base = np.zeros((n, n, 4), np.uint8)
    base[..., :3] = wall
    base[..., 3] = 255
    glow = np.zeros((n, n, 4), np.uint8)
    glow[..., 3] = 255
    for j in range(cells):
        state = rng.random()
        colour = np.array(palette[rng.integers(len(palette))], np.float32)
        for i in range(cells):
            y0, x0 = j * px + 9, i * px + 5
            y1, x1 = y0 + px - 15, x0 + px - 10
            base[y0:y1, x0:x1, :3] = glass
            lit = state < busy * 0.35 or (state < busy and rng.random() < 0.35)
            if lit:
                glow[y0:y1, x0:x1, :3] = (colour * rng.uniform(0.6, 1.0)).astype(np.uint8)
    return Material(f"facade{seed}", base_color_tex=textures.from_array(ctx, base, repeat=True),
                    emissive_tex=textures.from_array(ctx, glow, repeat=True), emissive=(255, 255, 255),
                    emissive_strength=strength, metallic=metallic, roughness=rough)


def sign_texture(ctx, lines, accent):
    from arcadium.gfx.text import vtext

    surf = pygame.Surface((1024, 256))
    surf.fill((6, 8, 14))
    pygame.draw.rect(surf, accent, surf.get_rect(), 10, border_radius=24)
    y = 30
    for text, size in lines:
        img = vtext(text, size, (255, 255, 255), 1.3)
        surf.blit(img, ((1024 - img.get_width()) // 2, y))
        y += img.get_height() + 16
    rgba = np.frombuffer(pygame.image.tobytes(surf, "RGBA"), np.uint8).reshape(256, 1024, 4)
    return textures.from_array(ctx, rgba)


# ---------------------------------------------------------------------------- the scene
class Target(Demo):
    title = "Neon Highway · target scene"
    help_lines = ("Up/Down speed · Left/Right lane · H hide HUD",)

    def setup(self):
        ctx = self.ctx
        self.frame = Frame(ctx, self.size)
        self.frame.post.update(bloom=0.085, threshold=1.0, exposure=1.35, vignette=0.38, saturation=1.12,
                               contrast=1.04, tint=(1.0, 0.97, 1.04))
        r = self.r = Renderer3D(ctx, self.size, shadow_size=2048, cascades=2)
        r.reflection_plane = 0.0
        r.reflection_scale = 0.5
        r.shadow_distance = 60.0
        self.look = LOOKS[getattr(getattr(self, "args", None), "look", None) or "downtown"]
        sky = self.look["sky"]
        if sky == "night":
            self.env = Environment.night(ctx, horizon=(54, 24, 86), glow=(170, 60, 150), moon_intensity=0.3,
                                         size=(1024, 512), samples=64)
        elif sky == "fog":
            self.env = Environment.night(ctx, zenith=(8, 16, 24), horizon=(30, 60, 74), glow=(60, 150, 170),
                                         moon_intensity=0.2, stars=0.3, size=(1024, 512), samples=64)
        elif sky == "sunset":
            self.env = Environment.sky(ctx, elevation=math.radians(2.0), azimuth=-math.pi / 2, haze=2.2,
                                       sun_intensity=5.0, size=(1024, 512), samples=64)
        else:
            self.env = Environment.sky(ctx, elevation=math.radians(7.0), azimuth=-math.pi / 2 + 0.5, haze=1.4,
                                       sun_intensity=5.0, brightness=0.9, size=(1024, 512), samples=64)
        self.frame.post.update(self.look["post"])
        self.lib = self._library(ctx)
        for f in self.lib["facades"]:
            f.emissive_strength *= self.look["windows"]
        self.pos = 0.0
        self.speed = 68.0          # metres per second (about 245 km/h)
        self.lane = 0.0
        self.lane_target = 0.0
        self.hud = True

    def _library(self, ctx):
        lib = {}
        lib["road"] = mesh.Mesh(ctx, road_mesh(HALF * 2, 30.0, -ROAD_LEN))
        lib["asphalt"] = asphalt(ctx)
        lib["dash"] = mesh.Mesh(ctx, mesh.box(0.16, 0.02, 3.0))
        lib["edge"] = mesh.Mesh(ctx, mesh.box(0.18, 0.02, 4.0))
        lib["paint"] = Material(base_color=(230, 232, 240), roughness=0.35, emissive=(255, 255, 255),
                                emissive_strength=0.25)
        lib["barrier"] = mesh.Mesh(ctx, mesh.box(0.6, 1.05, 4.0, uv_scale=0.5))
        lib["concrete"] = Material(base_color=(96, 96, 104), roughness=0.75)
        lib["trim"] = mesh.Mesh(ctx, mesh.box(0.08, 0.06, 4.0))
        lib["neon_pink"] = Material(base_color=(0, 0, 0), emissive=PINK, emissive_strength=7.0)
        lib["neon_cyan"] = Material(base_color=(0, 0, 0), emissive=CYAN, emissive_strength=7.0)
        lib["pole"] = mesh.Mesh(ctx, mesh.cylinder(0.12, 9.0, 12))
        lib["arm"] = mesh.Mesh(ctx, mesh.box(3.2, 0.14, 0.14))
        lib["lamp_head"] = mesh.Mesh(ctx, mesh.box(1.0, 0.12, 0.4))
        lib["steel"] = Material(base_color=(70, 72, 80), metallic=0.8, roughness=0.4)
        lib["lamp_glow"] = Material(base_color=(0, 0, 0), emissive=(255, 214, 170), emissive_strength=14.0)
        lib["wheel"] = mesh.Mesh(ctx, mesh.cylinder(0.34, 0.26, 20))
        lib["tyre"] = Material(base_color=(16, 16, 18), roughness=0.8)
        lib["bar"] = mesh.Mesh(ctx, mesh.box(1.0, 0.07, 0.05))
        lib["tail"] = Material(base_color=(0, 0, 0), emissive=(255, 30, 60), emissive_strength=9.0)
        lib["lamp"] = mesh.Mesh(ctx, mesh.box(0.32, 0.07, 0.04))
        lib["head"] = Material(base_color=(0, 0, 0), emissive=(230, 240, 255), emissive_strength=12.0)
        lib["skirt"] = mesh.Mesh(ctx, mesh.box(1.86, 0.03, 4.2))
        lib["player"] = Car(ctx, SPORT, (196, 24, 110), glow=Material(base_color=(0, 0, 0), emissive=PINK,
                                                                     emissive_strength=5.0))
        colours = [(200, 200, 210), (30, 34, 44), (150, 20, 30), (40, 70, 140), (220, 220, 225), (60, 64, 70)]
        lib["traffic"] = [Car(ctx, SEDAN, c, tail_w=1.5) for c in colours]
        lib["trailer"] = mesh.Mesh(ctx, mesh.box(2.5, 3.2, 11.0, uv_scale=0.25))
        lib["trailer_mat"] = Material(base_color=(180, 184, 196), metallic=0.3, roughness=0.5)
        lib["marker"] = mesh.Mesh(ctx, mesh.box(0.08, 0.08, 0.08))
        lib["amber"] = Material(base_color=(0, 0, 0), emissive=AMBER, emissive_strength=8.0)
        # towers: a few sizes, so their windows keep the same scale
        lib["tower_sizes"] = ((18, 34, 18), (24, 56, 22), (16, 92, 16), (30, 26, 26), (22, 140, 22), (26, 74, 30))
        lib["towers"] = [mesh.Mesh(ctx, mesh.box(w, h, d, uv_scale=1 / 14)) for w, h, d in lib["tower_sizes"]]
        lib["facades"] = [
            facade(ctx, 3, [(255, 196, 130), (255, 220, 170)], busy=0.4),                       # offices
            facade(ctx, 8, [(140, 200, 255), (200, 220, 255)], wall=(24, 30, 44), glass=(40, 56, 84),
                   busy=0.3, metallic=0.7, rough=0.15),                                          # blue glass
            facade(ctx, 13, [(255, 120, 200), (120, 220, 255)], wall=(14, 12, 20), busy=0.25),   # neon district
            facade(ctx, 21, [(255, 210, 160)], wall=(70, 64, 60), glass=(30, 30, 36), busy=0.3, rough=0.7,
                   metallic=0.0),                                                                # concrete
        ]
        lib["far_tower"] = mesh.Mesh(ctx, mesh.box(46, 1, 46, uv_scale=1 / 14))
        lib["strip"] = mesh.Mesh(ctx, mesh.box(0.5, 1.0, 0.5))
        lib["beacon"] = mesh.Mesh(ctx, mesh.box(0.8, 0.8, 0.8))
        lib["red"] = Material(base_color=(0, 0, 0), emissive=(255, 30, 40), emissive_strength=10.0)
        lib["billboard"] = mesh.Mesh(ctx, mesh.box(12.0, 4.0, 0.3))
        lib["boards"] = [
            Material(base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=3.5,
                     emissive_tex=sign_texture(ctx, [("NEON", 96), ("DOWNTOWN", 64)], PINK)),
            Material(base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=3.5,
                     emissive_tex=sign_texture(ctx, [("ARCADIUM", 110)], CYAN)),
        ]
        lib["gantry_beam"] = mesh.Mesh(ctx, mesh.box(HALF * 2 + 3.0, 0.5, 0.5))
        lib["gantry_leg"] = mesh.Mesh(ctx, mesh.box(0.5, 7.5, 0.5))
        lib["gantry_sign"] = mesh.Mesh(ctx, mesh.box(9.0, 2.25, 0.2))
        lib["checkpoint"] = Material(base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=4.0,
                                     emissive_tex=sign_texture(ctx, [("CHECKPOINT", 92), ("1.2 KM", 64)], CYAN))
        return lib

    def event(self, e):
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_LEFT:
                self.lane_target = max(-1.0, self.lane_target - 1)
            elif e.key == pygame.K_RIGHT:
                self.lane_target = min(1.0, self.lane_target + 1)
            elif e.key == pygame.K_UP:
                self.speed = min(90.0, self.speed + 8)
            elif e.key == pygame.K_DOWN:
                self.speed = max(0.0, self.speed - 8)
            elif e.key == pygame.K_h:
                self.hud = not self.hud

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        self.pos = (self.pos + self.speed * dt) % 140.0
        self.lane += (self.lane_target - self.lane) * min(1.0, dt * 4)

    def stats(self):
        return [f"{self.speed * 3.6:.0f} km/h · {self.r.stats.get('drawn', 0)} draws"]

    # ---------------------------------------------------------------- drawing
    def draw(self):
        r, lib = self.r, self.lib
        pz = -self.pos
        lateral = self.lane * LANE
        player = place(pz, lateral, 0.0)
        px, py, pzz = player[:3, 3]
        a = heading(pz)
        fwd = np.array([math.sin(a), 0.0, -math.cos(a)])
        right = np.array([math.cos(a), 0.0, math.sin(a)])
        eye = np.array([px, py, pzz]) - fwd * 6.6 + np.array([0.0, 1.95, 0.0]) + right * 0.0
        target = np.array([px, py, pzz]) + fwd * 9.0 + np.array([0.0, 0.8, 0.0])
        cam = Camera(position=tuple(eye), target=tuple(target), fov=64, near=0.2, far=1600)
        lights = []
        # streetlights near the camera light the road
        posts = []
        for k in range(-2, 36):
            z = math.floor(pz / 32.0) * 32.0 - k * 32.0
            for side in (-1, 1):
                posts.append((z, side))
        for z, side in posts:
            if len(lights) >= 40:
                break
            if pz + 20 > z > pz - 260:
                m = place(z, side * (HALF + 1.4), 8.6)
                lights.append(PointLight(tuple(m[:3, 3] - np.array([0, 0.3, 0]) - right * side * 2.4), (255, 196, 140),
                                         self.look["lamps"], 34.0))
        lights.append(PointLight(tuple(player[:3, 3] + np.array([0, 0.35, 0])), PINK, 6.0, 5.0))
        lights.append(SpotLight(tuple(player[:3, 3] + fwd * -2.2 + np.array([0, 0.6, 0])),
                                tuple(fwd + np.array([0, -0.12, 0])), (230, 240, 255), 900.0, 70.0,
                                math.radians(24), 0.5))
        traffic = [(-1, 34.0, 0, False), (1, 52.0, 1, False), (0, 78.0, 2, True), (-1, 104.0, 3, False),
                   (1, 140.0, 4, False), (0, 190.0, 5, False), (-1, 250.0, 0, False)]
        for lane, ahead, _colour, truck in traffic:
            z = pz - ahead
            m = place(z, lane * LANE, 0.0)
            if not truck:
                lights.append(PointLight(tuple(m[:3, 3] + np.array([0, 0.7, 0]) - fwd * -2.4), (255, 40, 60),
                                         4.0, 6.0))
        r.begin(cam, self.env, lights=lights[:64],
                fog=Fog(density=self.look["density"], height_falloff=0.03, color=self.look["fog"], sun_scatter=0.6,
                        max_opacity=0.95),
                time=self.time)
        r.draw(lib["road"], lib["asphalt"])
        self._lines(r, lib, pz)
        self._roadside(r, lib, pz, posts)
        self._city(r, lib)
        draw_car(r, lib["player"], lib, player)
        for lane, ahead, ci, truck in traffic:
            z = pz - ahead
            m = place(z, lane * LANE, 0.0)
            if truck:
                r.draw(lib["trailer"], lib["trailer_mat"], m @ m3.translate(0, 2.1, 0))
                r.draw(lib["bar"], lib["tail"], m @ m3.translate(0, 1.0, 5.52) @ m3.scale(2.2, 1.4, 1))
                for k in range(5):
                    for sx in (-1, 1):
                        r.draw(lib["marker"], lib["amber"], m @ m3.translate(sx * 1.27, 0.9, -4.5 + k * 2.2))
                for sx in (-1, 1):
                    for zz in (-4.0, 3.5):
                        r.draw(lib["wheel"], lib["tyre"], m @ m3.translate(sx * 1.1, 0.5, zz) @ m3.rotate_z(math.pi / 2)
                               @ m3.scale(1.4, 1.2, 1.4))
            else:
                draw_car(r, lib["traffic"][ci], lib, m)
        # the checkpoint gantry
        gz = pz - 165.0
        for side in (-1, 1):
            r.draw(lib["gantry_leg"], lib["steel"], place(gz, side * (HALF + 1.5), 3.75))
        r.draw(lib["gantry_beam"], lib["steel"], place(gz, 0.0, 7.5))
        r.draw(lib["gantry_sign"], lib["checkpoint"], place(gz, -LANE * 0.5, 6.1))
        r.draw(lib["gantry_sign"], lib["checkpoint"], place(gz, -LANE * 0.5, 6.1, m3.rotate_y(math.pi)))
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud:
            self._hud()

    def _lines(self, r, lib, pz):
        start = math.floor(pz / 9.0) * 9.0 + 9.0
        dashes, edges = [], []
        for k in range(0, 100):
            z = start - k * 9.0
            if z < -ROAD_LEN + 10:
                break
            for lat in (-LANE / 2, LANE / 2):
                dashes.append(place(z, lat, 0.012))
        for k in range(0, 230):
            z = start - k * 4.0
            for lat in (-HALF + 0.5, HALF - 0.5):
                edges.append(place(z, lat, 0.012))
        r.draw_instanced(lib["dash"], lib["paint"], dashes)
        r.draw_instanced(lib["edge"], lib["paint"], edges)

    def _roadside(self, r, lib, pz, posts):
        start = math.floor(pz / 4.0) * 4.0 + 8.0
        barriers, pink, cyan = [], [], []
        for k in range(0, 200):
            z = start - k * 4.0
            for side in (-1, 1):
                barriers.append(place(z, side * (HALF + 0.4), 0.52))
                (pink if side < 0 else cyan).append(place(z, side * (HALF + 0.4), 1.08))
        r.draw_instanced(lib["barrier"], lib["concrete"], barriers)
        r.draw_instanced(lib["trim"], lib["neon_pink"], pink)
        r.draw_instanced(lib["trim"], lib["neon_cyan"], cyan)
        poles, arms, heads = [], [], []
        for z, side in posts:
            base = side * (HALF + 1.4)
            poles.append(place(z, base, 4.5))
            arms.append(place(z, base - side * 1.5, 8.9))
            heads.append(place(z, base - side * 2.7, 8.75))
        r.draw_instanced(lib["pole"], lib["steel"], poles)
        r.draw_instanced(lib["arm"], lib["steel"], arms)
        r.draw_instanced(lib["lamp_head"], lib["lamp_glow"], heads)

    def _city(self, r, lib):
        rng = np.random.default_rng(42)
        groups, pink, cyan, beacons = {}, [], [], []
        for k in range(44):
            z = 10.0 - k * 22.0 - rng.uniform(0, 10)
            for side in (-1, 1):
                if rng.random() < 0.3:
                    continue
                i = int(rng.integers(len(lib["towers"])))
                w, h, d = lib["tower_sizes"][i]
                lateral = side * (HALF + 30 + w / 2 + rng.uniform(0, 80))
                m = place(z, lateral, h / 2 - 1.0)
                f = int(rng.integers(len(lib["facades"])))
                groups.setdefault((i, f), []).append(m)
                if h > 60:
                    beacons.append(place(z, lateral, h - 0.6))
                if rng.random() < 0.35:                         # neon edges on the corners that face the road
                    edge = pink if rng.random() < 0.5 else cyan
                    for dz in (-d / 2, d / 2):
                        edge.append(place(z + dz, lateral - side * w / 2, h / 2 - 1.0) @ m3.scale(1, h, 1))
                if rng.random() < 0.14 and k > 1:
                    board = int(rng.integers(2))
                    groups.setdefault(("board", board), []).append(
                        place(z, lateral - side * (w / 2 + 0.3), rng.uniform(10, 20), m3.rotate_y(side * math.pi / 2)))
        # a far skyline, mostly lost in the haze
        for k in range(26):
            ang = (k / 26.0) * math.pi - math.pi / 2 + rng.uniform(-0.05, 0.05)
            dist = rng.uniform(420, 900)
            h = rng.uniform(90, 320)
            m = m3.translate(math.sin(ang) * dist + 300, h / 2, -math.cos(ang) * dist - 500) @ m3.scale(1, h, 1)
            groups.setdefault(("far", int(rng.integers(len(lib["facades"])))), []).append(m)
        for key, mats in groups.items():
            if key[0] == "board":
                r.draw_instanced(lib["billboard"], lib["boards"][key[1]], mats)
            elif key[0] == "far":
                r.draw_instanced(lib["far_tower"], lib["facades"][key[1]], mats)
            else:
                r.draw_instanced(lib["towers"][key[0]], lib["facades"][key[1]], mats)
        r.draw_instanced(lib["strip"], lib["neon_pink"], pink)
        r.draw_instanced(lib["strip"], lib["neon_cyan"], cyan)
        r.draw_instanced(lib["beacon"], lib["red"], beacons)

    def _hud(self):
        from arcadium.engine.canvas import Canvas

        if not hasattr(self, "_canvas"):
            self._canvas = Canvas(self.ctx)
        c = self._canvas
        w, h = self.size
        s = h / 1080
        W = w / s
        c.begin(self.window.screen, self.size, scale=s)
        # stage and checkpoint progress
        c.shadow(56, 48, 420, 116, radius=24, blur=30, color=(0, 0, 0, 120))
        c.rect(56, 48, 420, 116, (14, 12, 24, 170), radius=24, border=1.2, border_color=(255, 255, 255, 34))
        c.text(self.look["title"][0], 84, 92, 20, (255, 120, 200), weight="semibold", tracking=0.1)
        c.text(self.look["title"][1], 84, 128, 30, (246, 246, 250), weight="bold")
        c.rect(84, 144, 364, 6, (255, 255, 255, 40), radius=3)
        c.rect(84, 144, 364 * 0.72, 6, PINK, radius=3)
        # the clock
        c.text("TIME", W / 2, 70, 20, (200, 190, 220), weight="semibold", align="center", tracking=0.14)
        c.text("28.4", W / 2, 148, 84, (255, 255, 255), weight="bold", align="center",
               shadow=(0, 6, 18, (0, 0, 0, 140)))
        c.text("+12.0 s at the checkpoint", W / 2, 190, 22, (140, 230, 255), align="center")
        # score and chain
        c.text("14,820", W - 64, 112, 48, (255, 255, 255), weight="bold", align="right",
               shadow=(0, 4, 12, (0, 0, 0, 140)))
        c.rect(W - 64 - 176, 134, 176, 44, (255, 60, 170, 230), radius=22)
        c.text("×3 CHAIN", W - 64 - 88, 156, 22, (20, 8, 20), weight="bold", align="center", anchor="middle")
        # speed
        cx, cy, rad = W - 210, 900, 128
        for i in range(36):
            ang = math.radians(150 + i * 240 / 35)
            on = i < 29
            x0, y0 = cx + math.cos(ang) * rad, cy + math.sin(ang) * rad
            x1, y1 = cx + math.cos(ang) * (rad - 18), cy + math.sin(ang) * (rad - 18)
            col = (255, 255, 255, 46) if not on else ((255, 60, 170) if i > 24 else (140, 230, 255))
            c.line(x0, y0, x1, y1, 5, col)
        c.text(f"{self.speed * 3.6:.0f}", cx, cy + 18, 76, (255, 255, 255), weight="bold", align="center")
        c.text("KM/H", cx, cy + 58, 20, (200, 190, 220), weight="semibold", align="center", tracking=0.12)
        c.end()


if __name__ == "__main__":
    run(Target)

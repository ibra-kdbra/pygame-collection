"""Dune Runner's art for the engine: the fox, the desert, sandstone spires, cacti and drones, made in code.

The run stays a side view: the fox runs along +x on the line z = 0, the camera
looks at it from +z, and dunes and mesas rise behind it towards -z. One metre is
100 of the classic window's pixels, so the fox stands 0.68 m to the top of its
head (its hit box), jumps about 1.4 m and runs up to 11 m/s, a real fox's
sprint. Every mesh is built along +y with ``tube`` and turned into place.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ...engine import mesh, procedural, textures
from ...engine import math3d as m3
from ...engine.material import Material, srgb_to_linear
from . import art as art2d

M = 100.0                      # classic pixels per metre
STRIP_HALF = 3.75              # the flat run strip spans z = -3.75..3.75 (three sand tiles across)
SAND_TILE = 2.5                # metres of ground per sand texture


def lin(c, k: float = 1.0) -> tuple:
    return (srgb_to_linear(c[0]) * k, srgb_to_linear(c[1]) * k, srgb_to_linear(c[2]) * k, 1.0)


# ---------------------------------------------------------------------------- times of day
@dataclass(frozen=True)
class Look:
    """One of the four times of day: a painted sky, haze, ground colours and a grade. The light itself follows
    the sun and moon round the day (``light_at``), so it moves smoothly between looks."""

    key: str
    name: str
    phase: float                # where it falls in the day (0..1): the classic sky's keyframes
    night: bool
    zenith: tuple               # the painted sky, sRGB: overhead, at the horizon, and haze glowing along it
    horizon: tuple
    glow: tuple
    brightness: float
    stars: float
    fog: tuple
    density: float
    sand: tuple                 # sand colour (sRGB)
    rock: tuple                 # sandstone colour
    far: tuple                  # far buttes, through the haze
    scarf_glow: float           # the scarf's glow (it lights the fox at night)
    ember: float                # the obstacles' own faint light: rocks still warm from the day, the drones' hulls
    post: dict = field(default_factory=dict)


# the game's sky keyframes, in order: phase 0, 0.25, 0.5 and 0.75 of its 110-second day. Every sky is painted by
# the same gradient shader, so two of them cross-fade exactly into the sky between them.
LOOKS = (
    Look("dawn", "Dawn", 0.0, False, (70, 62, 140), (255, 176, 150), (255, 196, 160), 3.6, 0.15, (196, 150, 176),
         0.004, (226, 176, 150), (226, 140, 120), (170, 120, 150), 0.0, 0.35,
         dict(exposure=1.0, saturation=1.08, tint=(1.0, 0.97, 1.04))),
    Look("day", "Midday", 0.25, False, (52, 112, 204), (196, 216, 232), (255, 240, 214), 4.6, 0.0, (214, 208, 196),
         0.0035, (236, 192, 132), (232, 150, 112), (206, 170, 150), 0.0, 0.2,
         dict(exposure=0.95, saturation=1.1, tint=(1.03, 1.0, 0.97))),
    Look("dusk", "Dusk", 0.5, False, (40, 42, 118), (255, 160, 120), (255, 176, 104), 3.4, 0.0, (226, 140, 140),
         0.0035, (232, 170, 132), (224, 124, 104), (120, 70, 126), 0.15, 0.5,
         dict(exposure=1.0, saturation=1.08, tint=(1.02, 0.98, 1.0))),
    Look("night", "Night", 0.75, True, (10, 14, 44), (44, 50, 108), (70, 80, 150), 2.2, 1.4, (40, 48, 96),
         0.0035, (150, 160, 210), (244, 190, 160), (40, 44, 92), 1.0, 1.0,
         dict(exposure=1.35, saturation=1.0, tint=(0.96, 0.99, 1.06))),
)


def look_at(phase: float) -> tuple[Look, Look, float]:
    """The two looks either side of day phase ``phase`` (0..1) and how far it is from the first to the second
    (eased, as the classic sky blends)."""
    k = (phase % 1.0) * 4
    i = int(k) % 4
    f = k - int(k)
    return LOOKS[i], LOOKS[(i + 1) % 4], f * f * (3 - 2 * f)


SUN_PEAK, MOON_PEAK = 60.0, 42.0   # how high each climbs (degrees)
SUN_WARM, SUN_WHITE, MOONLIGHT = (255, 186, 136), (255, 246, 232), (190, 205, 255)


def _smooth(lo: float, hi: float, x: float) -> float:
    k = min(1.0, max(0.0, (x - lo) / (hi - lo)))
    return k * k * (3 - 2 * k)


def sun_u(phase: float) -> float:
    """How far the sun is across its arc: 0 rising just before dawn, 1 setting just after dusk (outside: down)."""
    p = phase % 1.0
    return ((p - 1.0 if p >= 0.75 else p) + 0.02) / 0.54


def moon_u(phase: float) -> float:
    """How far the moon is across its arc: 0 rising just before dusk, 1 setting just after dawn."""
    p = phase % 1.0
    return ((p + 1.0 if p < 0.25 else p) - 0.48) / 0.54


def arc(u: float, peak: float) -> tuple[float, float]:
    """Elevation and azimuth (degrees) of a body ``u`` of the way across its arc. It crosses from the left to the
    right behind the camera (azimuth 150 to 30: 90 is towards the camera), so whatever faces you is lit and
    shadows fall away across the sand."""
    return peak * math.sin(math.pi * u), 150.0 - 120.0 * u


def light_at(phase: float) -> tuple[np.ndarray, tuple, bool, float]:
    """The key light at day phase ``phase``: its direction (towards it), its linear colour times intensity,
    whether it is the moon, and its elevation. The sun warms as it sinks; the moon takes over once the sun's
    light has faded below its own, and a body near the horizon lights from a little higher than it stands, so
    shadows never stretch to infinity."""
    from ...engine.environment import sun_direction

    es, azs = arc(sun_u(phase), SUN_PEAK)
    em, azm = arc(moon_u(phase), MOON_PEAK)
    sun_i = (3.2 + 2.3 * math.sin(math.radians(max(es, 0.0)))) * _smooth(-1.0, 5.0, es)
    moon_i = 1.6 * _smooth(-1.0, 8.0, em)
    if sun_i >= moon_i * 0.9:
        warm = _smooth(4.0, 35.0, es)
        colour = tuple(srgb_to_linear(SUN_WARM[j] + (SUN_WHITE[j] - SUN_WARM[j]) * warm) * sun_i for j in range(3))
        el, az, moon = es, azs, False
    else:
        colour = tuple(srgb_to_linear(c) * moon_i * 0.9 for c in MOONLIGHT)
        el, az, moon = em, azm, True
    return sun_direction(math.radians(max(el, 4.0)), math.radians(az)), colour, moon, el


def sky_bodies(phase: float) -> list[tuple[str, float, float]]:
    """The sun and moon as they show on screen, crossing it as in the classic sky: (kind, across 0..1 from the
    left, elevation in degrees above the horizon); they rise from and sink behind the far dunes, and at their
    highest pass under the distance at the top of the screen."""
    out = []
    for kind, u in (("sun", sun_u(phase)), ("moon", moon_u(phase))):
        if -0.05 < u < 1.05:
            out.append((kind, 0.08 + 0.84 * u, -2.5 + 12.0 * math.sin(math.pi * min(1.0, max(0.0, u)))))
    return out


def environment(ctx, look: Look, size=(1024, 512), samples: int = 64):
    """The painted sky of a look and the light it gives. Its key light is the one at the look's own phase;
    a view moving through the day sets the light every frame (``light_at``)."""
    from ...engine.environment import Environment

    direction, colour, _moon, el = light_at(look.phase)
    elevation = math.asin(max(-1.0, min(1.0, float(direction[1]))))
    azimuth = math.atan2(float(direction[2]), float(direction[0]))
    peak = max(colour)
    tint = tuple(int(min(255, 255 * (c / peak) ** (1 / 2.2))) for c in colour) if peak > 0 else (255, 255, 255)
    return Environment.night(ctx, zenith=look.zenith, horizon=look.horizon, glow=look.glow,
                             ground=tuple(int(c * 0.6) for c in look.sand), moon_elevation=elevation,
                             moon_azimuth=azimuth, moon_color=tint, moon_intensity=peak, stars=look.stars,
                             brightness=look.brightness, size=size, samples=samples)


class Skies(list):
    """The four looks' skies, built once per window and kept between runs (the host releases shared things)."""

    def __init__(self, ctx, size=(1024, 512), samples: int = 48):
        super().__init__(environment(ctx, look, size=size, samples=samples) for look in LOOKS)

    def release(self) -> None:
        for env in self:
            env.release()
        self.clear()


# ---------------------------------------------------------------------------- meshes
def ring(rx: float, rz: float, y: float, sides: int, turn: float = 0.0, wobble=None):
    """A ring of ``sides`` points round the y axis at height ``y`` (``wobble``: a radius factor per point)."""
    pts = []
    for i, a in enumerate(np.linspace(0, math.tau, sides, endpoint=False)):
        k = 1.0 if wobble is None else wobble[i]
        pts.append((rx * k * math.cos(a + turn), y, -rz * k * math.sin(a + turn)))
    return pts


def tube(profile, sides: int = 8, caps: bool = True, turn: float = 0.0) -> mesh.MeshData:
    """A tube along +y through ``profile``: (y, radius across, radius in depth) from bottom to top."""
    return mesh.loft([ring(rx, rz, y, sides, turn) for y, rx, rz in profile], caps=caps)


ALONG_X = m3.rotate_z(-math.pi / 2)        # turns a tube built along +y to run along +x (its rx becomes height)
DOWN = m3.rotate_z(math.pi)                # turns a tube built along +y to hang down (a leg from its hip)


# --- the fox: proportions match the classic sprite and its hit box (0.44 m wide, 0.68 m to the top of the head)
FOX_STAND = (0.44, 0.68)
FOX_DUCK = (0.54, 0.32)               # its back lines up with the standing box's; the rest reaches ahead
FOX_SIZE = 1.15                # the model is built at 0.74 m to the ear tips and drawn this much larger: as tall
                               # as the classic sprite, which also stands proud of its hit box
HIP_B, HIP_F = (-0.15, 0.36), (0.09, 0.35)      # back and front hips (x, height) when standing, before FOX_SIZE
THIGH, SHIN = 0.17, 0.18


def _ik(hx: float, hy: float, fx: float, fy: float, l1: float, l2: float, bend: float) -> tuple[float, float]:
    """Two-joint leg from the hip (hx, hy) to the paw (fx, fy): the angles of thigh and shin from straight down
    (forward is +); ``bend`` 1 puts the knee forward, -1 back."""
    dx, dy = fx - hx, fy - hy
    d = max(1e-4, min(math.hypot(dx, dy), l1 + l2 - 1e-4))
    base = math.atan2(dx, -dy)
    k = math.acos(max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d))))
    a1 = base + bend * k
    kx, ky = hx + l1 * math.sin(a1), hy - l1 * math.cos(a1)
    return a1, math.atan2(fx - kx, -(fy - ky))


class FoxModel:
    """The fox's parts, posed every frame by ``pose``: a run cycle, a jump and a duck."""

    def __init__(self, ctx=None):
        """With ``ctx`` the parts are GPU meshes; without, plain MeshData (for measuring poses)."""
        self.ctx = ctx
        self.corners: dict = {}         # id(part) -> its bounding box's eight corners (for resting on the sand)

        def mk(data):
            lo, hi = data.positions.min(axis=0), data.positions.max(axis=0)
            part = mesh.Mesh(ctx, data) if ctx is not None else data
            self.corners[id(part)] = np.array([[x, y, z, 1.0] for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                                               for z in (lo[2], hi[2])])
            return part

        # torso along +x, a teardrop from the rump (-0.23) to the chest (0.18); rx is its height, rz its depth
        self.torso = mk(tube([(-0.23, 0.05, 0.045), (-0.2, 0.095, 0.08), (-0.1, 0.112, 0.092), (0.03, 0.122, 0.098),
                              (0.13, 0.11, 0.088), (0.18, 0.06, 0.05)], 10).transformed(ALONG_X))
        self.belly = mk(tube([(0.0, 0.035, 0.055), (0.08, 0.05, 0.07), (0.16, 0.03, 0.045)], 8).transformed(ALONG_X))
        self.neck = mk(tube([(0.0, 0.07, 0.062), (0.1, 0.062, 0.056)], 8))
        # head along +x from the back of the skull to the nose; the jaw is cream
        self.head = mk(tube([(0.0, 0.06, 0.07), (0.045, 0.085, 0.092), (0.09, 0.072, 0.078), (0.15, 0.036, 0.04),
                             (0.2, 0.013, 0.015)], 8).transformed(ALONG_X))
        self.jaw = mk(tube([(0.03, 0.035, 0.07), (0.09, 0.032, 0.055), (0.18, 0.012, 0.016)], 7).transformed(ALONG_X))
        self.ear = mk(tube([(0.0, 0.042, 0.026), (0.125, 0.004, 0.003)], 4, turn=math.pi / 4))
        self.ear_tip = mk(tube([(0.0, 0.015, 0.011), (0.04, 0.002, 0.002)], 4, turn=math.pi / 4))
        self.eye = mk(mesh.sphere(0.015, 10, 6))
        self.nose = mk(mesh.sphere(0.017, 10, 6))
        # a bushy tail along -x (built along +y, turned back), its last part cream
        self.tail = mk(tube([(0.0, 0.045, 0.042), (0.1, 0.08, 0.075), (0.22, 0.088, 0.082), (0.33, 0.065, 0.062)],
                            9))
        self.tail_tip = mk(tube([(0.0, 0.065, 0.062), (0.06, 0.05, 0.048), (0.11, 0.005, 0.005)], 9))
        self.thigh = mk(tube([(0.0, 0.052, 0.042), (0.08, 0.042, 0.036), (THIGH, 0.027, 0.025)], 8))
        self.shin = mk(tube([(0.0, 0.025, 0.023), (SHIN, 0.019, 0.018)], 7))
        self.paw = mk(mesh.sphere(0.026, 10, 6))
        self.scarf = mk(mesh.torus(0.075, 0.024, 20, 8))
        self.scarf_end = mk(mesh.box(1.0, 1.0, 1.0))
        self.fur = Material("fur", base_color=(236, 132, 58), roughness=0.82)
        self.cream = Material("cream", base_color=(252, 228, 190), roughness=0.85)
        self.dark = Material("sock", base_color=(52, 32, 34), roughness=0.7)
        self.glossy = Material("eye", base_color=(16, 10, 14), roughness=0.15, metallic=0.2)
        self.scarf_mat = Material("scarf", base_color=(36, 196, 192), roughness=0.75, emissive=(40, 230, 220),
                                  emissive_strength=0.0)
        self.parts = (self.torso, self.belly, self.neck, self.head, self.jaw, self.ear, self.ear_tip, self.eye,
                      self.nose, self.tail, self.tail_tip, self.thigh, self.shin, self.paw, self.scarf, self.scarf_end)

    def pose(self, kind: str = "run", t: float = 0.0, vy: float = 0.0, speed: float = 0.5, glow: float = 0.0):
        """The parts of the fox at run phase ``t`` (one stride per unit), as (mesh, material, matrix).

        ``kind`` is run, jump or duck; ``vy`` is the vertical speed in m/s (up is +), which tilts the body in
        the air; ``speed`` (0..1) sets how hard the scarf flutters; ``glow`` lights the scarf (at night).
        The fox's origin is the middle of its hit box on the sand; it faces +x.
        """
        phase = t * math.tau
        duck, jump = kind == "duck", kind == "jump"
        out = []
        self.scarf_mat.emissive_strength = 0.9 * glow
        drop = 0.21 if duck else 0.0                         # ducking: the body flat against the sand
        bob = 0.0 if jump else (0.006 if duck else 0.016) * math.sin(phase * 2 + 0.4)
        pitch = math.radians(max(-14.0, min(12.0, vy * 1.2))) if jump else 0.0
        body = m3.translate(0.03 if duck else 0.0, bob - drop, 0) @ m3.rotate_z(pitch)
        flat = m3.scale(1.08, 0.8, 1.0) if duck else np.eye(4, dtype=np.float32)
        # legs first: far side (z < 0), then near
        for hip, off_near, off_far, front in ((HIP_B, 0.0, math.pi * 0.5, False),
                                              (HIP_F, math.pi, math.pi * 1.5, True)):
            for z, off in ((-0.055, off_far), (0.055, off_near)):
                hx, hy = hip
                if jump:                                     # tucked: forepaws reaching, hind legs folded
                    a1, a2 = (0.95, 0.1) if front else (-0.55, 0.45)
                elif duck:                                   # short quick steps, paws kept on the sand
                    foot = hx + 0.07 * math.sin(phase + off)
                    lift = 0.045 + 0.03 * max(0.0, math.cos(phase + off))
                    a1, a2 = _ik(hx, hy - drop + bob, foot, lift, THIGH, SHIN, -1.0 if front else 1.0)
                else:
                    a1 = 0.85 * math.sin(phase + off)
                    a2 = a1 - 1.0 * max(0.0, math.cos(phase + off))
                hip_m = body @ m3.translate(hx, hy, z) if not duck else m3.translate(hx + 0.03, hy - drop + bob, z)
                out.append((self.thigh, self.fur, hip_m @ m3.rotate_z(a1) @ DOWN))
                knee = hip_m @ m3.rotate_z(a1) @ m3.translate(0, -THIGH, 0) @ m3.rotate_z(a2 - a1)
                out.append((self.shin, self.dark, knee @ DOWN))
                out.append((self.paw, self.dark, knee @ m3.translate(0.008, -SHIN, 0) @ m3.scale(1.25, 0.7, 1.0)))
        out.append((self.torso, self.fur, body @ m3.translate(0, 0.42, 0) @ flat))
        out.append((self.belly, self.cream, body @ m3.translate(0, 0.36 + (0.015 if duck else 0.0), 0) @ flat))
        # tail: streaming back, swishing with the stride; up in a jump, low when ducking
        wag = 0.0 if duck else math.sin(phase + 1.0) * 0.12
        lean = 0.12 + wag + (-0.3 if jump else 0.0) + (0.3 if duck else 0.0)
        tail = body @ m3.translate(-0.2, 0.45 - (0.02 if duck else 0.0), 0) @ m3.rotate_z(math.pi / 2 + lean)
        out.append((self.tail, self.fur, tail))
        out.append((self.tail_tip, self.cream, tail @ m3.translate(0, 0.3, 0)))
        # neck, head, ears and face
        if duck:
            neck = body @ m3.translate(0.13, 0.44, 0) @ m3.rotate_z(-1.25)
            head = body @ m3.translate(0.2, 0.46, 0) @ m3.rotate_z(-0.02)
            ear_lean = 1.2
        else:
            neck = body @ m3.translate(0.12, 0.47, 0) @ m3.rotate_z(-0.7)
            head = body @ m3.translate(0.16, 0.55, 0) @ m3.rotate_z(-0.12 + 0.04 * math.sin(phase * 2))
            ear_lean = 0.3 + (0.25 if jump else 0.0)
        out.append((self.neck, self.fur, neck))
        out.append((self.head, self.fur, head))
        out.append((self.jaw, self.cream, head @ m3.translate(0, -0.035, 0)))
        for z in (-0.05, 0.05):
            ear = head @ m3.translate(0.03, 0.065, z) @ m3.rotate_z(ear_lean) @ m3.rotate_x(math.copysign(0.2, z))
            out.append((self.ear, self.fur, ear))
            out.append((self.ear_tip, self.dark, ear @ m3.translate(0, 0.085, 0)))
            out.append((self.eye, self.glossy, head @ m3.translate(0.1, 0.035, z * 1.15)))
        out.append((self.nose, self.glossy, head @ m3.translate(0.2, 0.0, 0)))
        # the scarf: a band round the neck, and two ends streaming back in the wind
        out.append((self.scarf, self.scarf_mat, neck @ m3.translate(0, 0.03, 0) @ m3.scale(1.0, 1.6, 1.0)))
        wind = 0.3 + 0.7 * speed
        for z, lag in ((-0.035, 0.0), (0.035, 1.3)):
            # from the top of the knot, streaming back over the shoulders, higher and livelier the faster it runs
            m = neck @ m3.translate(-0.03, 0.07, z) @ m3.rotate_z(0.7 if not duck else 1.25)
            rise = 0.1 + 0.3 * wind
            for k in range(4):
                flap = 0.3 * wind * math.sin(phase * 2.6 + k * 1.0 + lag) * (0.5 + 0.2 * k)
                seg = m @ m3.rotate_z(math.pi - rise + flap)
                out.append((self.scarf_end, self.scarf_mat, seg @ m3.translate(0.035, 0, 0)
                            @ m3.scale(0.072, 0.038 - 0.004 * k, 0.01)))
                m = seg @ m3.translate(0.07, 0, 0) @ m3.rotate_z(-(math.pi - rise + flap))
                rise *= 0.6                                  # each piece a little flatter than the last
        size = m3.scale(FOX_SIZE)
        return [(mesh_, mat, size @ m) for mesh_, mat, m in out]

    def lowest(self, parts) -> float:
        """The lowest point of a posed fox (``parts`` as ``pose`` gives them, with any matrix in front)."""
        low = 1e9
        for part, _mat, m in parts:
            low = min(low, float((np.asarray(m) @ self.corners[id(part)].T)[1].min()))
        return low

    def release(self) -> None:
        if self.ctx is not None:
            for p in self.parts:
                p.release()


# --- obstacles, at the classic sizes (OBSTACLES in art.py, in pixels)
def spire_data(w: float, h: float, seed: int, n: int = 1) -> mesh.MeshData:
    """Sandstone spires: ``n`` weathered points side by side, together ``w`` wide and up to ``h`` tall (metres).

    Faceted and jagged like the classic sprites: a lean, ledges where softer layers wore away, and rubble at the
    foot, all inside the width."""
    rng = np.random.default_rng(seed)
    parts = []
    sides = 6
    for k in range(n):
        sw = w / n * (1.0 if n == 1 else rng.uniform(0.92, 1.1))
        sh = h * (1.0 if (n == 1 or k == n // 2) else rng.uniform(0.62, 0.84))
        cx = -w / 2 + w / n * (k + 0.5)
        r = sw / 2
        lean = rng.uniform(-0.06, 0.06)
        turn = rng.uniform(0, math.tau)
        ledges = sorted(rng.uniform(0.2, 0.7, 2))
        rings = []
        for f in (0.0, 0.08, ledges[0] - 0.02, ledges[0], ledges[1] - 0.02, ledges[1], 0.82, 0.93, 1.0):
            taper = (1.0 - f) ** 0.85
            notch = 0.84 if f in ledges else 1.0                       # the ledge: a step in
            rr = max(0.004, r * taper * notch)
            wob = 1.0 + rng.uniform(-0.2, 0.2, sides) * (1.0 - 0.5 * f)
            pts = ring(rr, rr * 0.85, f * sh, sides, turn + f * 0.6, wobble=wob)
            rings.append([(min(max(px + lean * f * sh + cx, -w / 2), w / 2), py, pz) for px, py, pz in pts])
        parts.append(mesh.loft(rings))
        for _ in range(2):                                             # rubble at the foot
            br = rng.uniform(0.18, 0.28) * r
            bx = min(max(cx + rng.uniform(-0.6, 0.6) * r, -w / 2 + br), w / 2 - br)
            boulder = mesh.loft([ring(br, br, 0.0, 5, rng.uniform(0, 6)), ring(br * 0.75, br * 0.75, br * 0.8, 5),
                                 ring(br * 0.15, br * 0.15, br * 1.1, 5)])
            parts.append(boulder.transformed(m3.translate(bx, 0, rng.choice((-1, 1)) * r * 0.75)))
    return mesh.merge(parts)


def cactus_data(h: float, arms: bool) -> mesh.MeshData:
    """A ribbed saguaro ``h`` tall, with two arms when ``arms``: trunk 0.13 or 0.15 m across."""
    ribs = 7
    star = np.array([1.0 if i % 2 == 0 else 0.84 for i in range(ribs * 2)])
    r = 0.075 if arms else 0.065

    def limb(length, rad):
        prof = [(0.0, rad), (length - rad * 0.9, rad), (length - rad * 0.35, rad * 0.75), (length, rad * 0.15)]
        return mesh.loft([ring(rr, rr, y, ribs * 2, wobble=star) for y, rr in prof])

    parts = [limb(h, r)]
    if arms:
        for side, at, up in ((-1, 0.46, 0.22), (1, 0.62, 0.2)):
            y = h * (1 - at)                                      # the classic arms, measured from the top
            reach = 0.17
            horiz = limb(reach, 0.045).transformed(m3.translate(side * r * 0.5, y, 0) @ m3.rotate_z(-side * math.pi / 2))
            elbow = limb(h * up + 0.05, 0.045).transformed(m3.translate(side * (r * 0.5 + reach - 0.03), y - 0.02, 0))
            parts += [horiz, elbow]
    return mesh.merge(parts)


def drone_data(low: bool) -> dict:
    """A hover drone facing -x (towards the fox), its middle at the origin: ``hull`` (light on top, dark beneath:
    see ``two_tone_texture``), ``fin``, ``mast``, ``teeth`` (the skimmer's, under its belly), the eye (``socket``,
    a glowing ``iris`` and a ``pupil``), a ``rotor`` blade and the thruster's ``glow``."""
    hull = tube([(-0.31, 0.02, 0.03), (-0.26, 0.085, 0.11), (-0.1, 0.11, 0.15), (0.12, 0.1, 0.14), (0.26, 0.06, 0.08),
                 (0.31, 0.02, 0.03)], 12).transformed(ALONG_X)
    fin = mesh.loft([[(0.18, 0.04, 0.012), (0.18, 0.04, -0.012), (0.3, 0.04, -0.012), (0.3, 0.04, 0.012)],
                     [(0.3, 0.2, 0.006), (0.3, 0.2, -0.006), (0.36, 0.2, -0.006), (0.36, 0.2, 0.006)]])
    mast = mesh.cylinder(0.016, 0.1, 8).transformed(m3.translate(0.0, 0.14, 0))
    out = dict(hull=hull, fin=fin, mast=mast, rotor=mesh.box(1.0, 1.0, 1.0), socket=mesh.sphere(0.062, 16, 10),
               iris=mesh.sphere(1.0, 16, 10), glow=mesh.cylinder(0.04, 0.05, 12, True))
    if low:
        teeth = [tube([(0.0, 0.032, 0.03), (0.085, 0.002, 0.002)], 4, turn=math.pi / 4).transformed(
            m3.translate(x, -0.07, 0) @ DOWN) for x in (-0.15, -0.04, 0.07, 0.18)]
        out["teeth"] = mesh.merge(teeth)
    return out


DRONE_HEIGHTS = {"drone_mid": 0.59, "drone_low": 0.19}     # the middle of each one's hit box above the sand


# --- the desert
DUNE_PERIOD = 100.0             # metres before the dunes repeat: a whole number of sand tiles, so seams match


def dune_heights(x: np.ndarray, z: np.ndarray, seed: int = 3) -> np.ndarray:
    """The desert's height: the run strip (|z| <= STRIP_HALF) flat, low swells in front of it towards the camera, and dunes
    behind it that grow with distance. Everything repeats every DUNE_PERIOD along x."""
    k = math.tau / DUNE_PERIOD
    rng = np.random.default_rng(seed)
    crest = np.zeros(np.broadcast(x, z).shape)
    for i, amp in enumerate((1.0, 0.5, 0.25, 0.12)):
        f = (i + 1) * int(rng.integers(1, 3))
        ph = rng.uniform(0, math.tau)
        bend = rng.uniform(0.05, 0.12)
        crest += amp * (0.5 + 0.5 * np.sin(k * f * x + ph + bend * z)) ** 1.8
    behind = np.clip((-z - STRIP_HALF) / 10.0, 0.0, 1.0) ** 1.6 * (0.9 + np.clip((-z - 10.0) / 12.0, 0.0, 1.0) * 2.2
                                                            + np.clip((-z - 40.0) / 40.0, 0.0, 1.0) * 1.2)
    front = np.clip((z - STRIP_HALF) / 8.0, 0.0, 1.0) ** 2 * 0.35
    return crest * (behind + front)


def heightfield(xs, zs, fn, uv_scale: float = 0.25, v0: float = 0.0) -> mesh.MeshData:
    """A grid over the points ``xs`` x ``zs`` (both increasing) lifted by ``fn(x, z)``, facing up; its UVs are
    ``(x, z + v0) * uv_scale``."""
    xs, zs = np.asarray(xs, float), np.asarray(zs, float)
    nx, nz = len(xs), len(zs)
    gx, gz = np.meshgrid(xs, zs)
    gy = fn(gx, gz)
    pos = np.stack([gx, gy, gz], axis=-1).reshape(-1, 3)
    uv = np.stack([gx * uv_scale, (gz + v0) * uv_scale], axis=-1).reshape(-1, 2)
    idx = []
    for j in range(nz - 1):
        for i in range(nx - 1):
            a = j * nx + i
            idx += [a, a + nx, a + 1, a + 1, a + nx, a + nx + 1]
    # smooth normals from the height gradient
    dy_dx = np.gradient(gy, xs, axis=1)
    dy_dz = np.gradient(gy, zs, axis=0)
    nrm = np.stack([-dy_dx, np.ones_like(gy), -dy_dz], axis=-1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    return mesh.MeshData(pos, nrm.reshape(-1, 3), uv, np.array(idx, np.uint32))


def mesa_data(w: float, h: float, seed: int) -> mesh.MeshData:
    """A flat-topped butte for the horizon."""
    rng = np.random.default_rng(seed)
    sides = 9
    rings = []
    for y, r in ((0.0, 1.0), (0.35, 0.82), (0.55, 0.62), (0.9, 0.55), (1.0, 0.5)):
        wob = 1.0 + rng.uniform(-0.15, 0.15, sides)
        rings.append(ring(w / 2 * r, w / 3 * r, h * y, sides, wobble=wob))
    return mesh.loft(rings)


# ---------------------------------------------------------------------------- textures
def sand_arrays(size: int = 512, seed: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """Sand as arrays: grain shade (0..1) and a tangent-space normal of wind ripples running across the path.

    The tile is 2.5 m of ground; it repeats seamlessly both ways."""
    n = procedural.fbm(size, size, cells=8, octaves=5, seed=seed)
    grain = np.random.default_rng(seed).random((size, size))
    y, x = np.mgrid[0:size, 0:size] / size
    warp = procedural.fbm(size, size, cells=4, octaves=3, seed=seed + 1)
    height = 0.5 + 0.5 * np.sin(math.tau * (x * 14 + warp * 1.6 + y))      # whole cycles: seamless
    calm = procedural.fbm(size, size, cells=3, octaves=2, seed=seed + 2)       # ripples come and go
    height = height ** 1.5 * (0.35 + 0.65 * calm) + 0.06 * grain
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 3.0
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 3.0
    nrm = np.stack([-dx, -dy, np.ones_like(dx)], axis=-1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    shade = np.clip(0.88 + 0.1 * n + 0.05 * grain - 0.04 * height, 0, 1)
    return shade, nrm


def _rgba(gray: np.ndarray) -> np.ndarray:
    img = np.zeros((*gray.shape, 4), np.uint8)
    img[..., :3] = (np.clip(gray, 0, 1) * 255).astype(np.uint8)[..., None]
    img[..., 3] = 255
    return img


def _normal_rgba(nrm: np.ndarray) -> np.ndarray:
    img = np.zeros((*nrm.shape[:2], 4), np.uint8)
    img[..., :3] = ((nrm * 0.5 + 0.5) * 255).astype(np.uint8)
    img[..., 3] = 255
    return img


def sand_textures(ctx, size: int = 512, seed: int = 5):
    """The dunes' sand: albedo and ripple normal map, one 2.5 m tile."""
    shade, nrm = sand_arrays(size, seed)
    return (textures.from_array(ctx, _rgba(shade), repeat=True),
            textures.from_array(ctx, _normal_rgba(nrm), srgb=False, repeat=True))


def strip_textures(ctx, size: int = 512, seed: int = 5):
    """The run strip: three sand tiles across (v), the trail packed down the middle, its edges fading unevenly."""
    shade, nrm = sand_arrays(size, seed)
    shade = np.tile(shade, (3, 1))
    nrm = np.tile(nrm, (3, 1, 1))
    h = shade.shape[0]
    z = ((np.arange(h) / h)[:, None] - 0.5) * 2 * STRIP_HALF       # metres across the strip
    edge = np.tile(procedural.fbm(size, size, cells=6, octaves=4, seed=seed + 7), (3, 1))
    trail = np.clip((0.95 - np.abs(z) + (edge - 0.5) * 0.4) / 0.45, 0.0, 1.0) ** 1.4
    shade = shade * (1.0 - 0.17 * trail)
    flat = trail[..., None] * 0.6                                  # running feet flatten the ripples
    nrm = nrm * (1.0 - flat) + np.array([0.0, 0.0, 1.0]) * flat
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    return (textures.from_array(ctx, _rgba(shade), repeat=True),
            textures.from_array(ctx, _normal_rgba(nrm), srgb=False, repeat=True))


def strip_data(x0: float, x1: float, holes=(), u0: float = 0.0) -> mesh.MeshData:
    """The flat run strip from x0 to x1 (z = -STRIP_HALF..STRIP_HALF), leaving out the ``holes`` ((a, b) along x).

    UVs follow the ground, so pieces line up: ``u0`` is the world x at local 0 (only its remainder matters)."""
    cuts = sorted((max(a, x0), min(b, x1)) for a, b in holes if b > x0 and a < x1)
    spans, at = [], x0
    for a, b in cuts:
        if a > at:
            spans.append((at, a))
        at = max(at, b)
    if at < x1:
        spans.append((at, x1))
    off = u0 % SAND_TILE
    pos, uv, idx = [], [], []

    def band(a, b, rows):
        k = len(pos)
        for z, y in rows:
            for x in (a, b):
                pos.append((x, y, z))
                uv.append(((x + off) / SAND_TILE, (z + STRIP_HALF) / (2 * STRIP_HALF)))
        for r in range(len(rows) - 1):
            q = k + 2 * r
            idx.extend([q, q + 2, q + 1, q + 1, q + 2, q + 3])

    for a, b in spans:
        band(a, b, ((-STRIP_HALF, 0.0), (STRIP_HALF, 0.0)))
    # skirts that catch any sight line slipping through the seams with the dunes, unbroken past the holes: the
    # far one runs on under the dunes, the near one back under the strip, each shelving less steeply than the
    # camera looks down, so a crack always shows sand
    band(x0, x1, ((-STRIP_HALF - 0.3, -0.006), (-STRIP_HALF, 0.0)))
    band(x0, x1, ((STRIP_HALF - 0.3, -0.012), (STRIP_HALF, 0.0)))
    pos = np.array(pos, np.float32).reshape(-1, 3)
    return mesh.MeshData(pos, np.tile(np.array([0, 1, 0], np.float32), (len(pos), 1)),
                         np.array(uv, np.float32).reshape(-1, 2), np.array(idx, np.uint32))


PIT_DEPTH = 0.84                # the classic sinkhole's depth, by which it has faded to black
PIT_MARGIN = 0.3                # sand collar beyond the opening, so the strip's cut is never seen


def pit_rim(width: float, seed: int = 0, n: int = 40) -> np.ndarray:
    """The sinkhole's opening: a ragged oval ``width`` across (x), its points counter-clockwise from above."""
    rng = np.random.default_rng(seed)
    rx = width / 2
    rz = min(STRIP_HALF - 0.45, 1.6 + width * 0.3)        # across most of the strip: its far wall faces you
    a = np.linspace(0, math.tau, n, endpoint=False)
    wob = 1.0 + 0.06 * np.sin(a * 3 + rng.uniform(0, 6)) + rng.uniform(-0.04, 0.04, n)
    x = np.clip(rx * np.cos(a) * wob, -rx, rx)                   # never wider than the hit box
    z = -rz * np.sin(a) * wob
    return np.stack([x, np.zeros(n), z], axis=1)


def pit_data(width: float, u0: float = 0.0, seed: int = 0) -> dict:
    """A sinkhole across the run, centred on x = 0: ``collar`` (strip sand round the opening, filling the strip's
    cut of width + 2 * PIT_MARGIN), ``walls`` (sloping sand into a dark throat; v is 0 at the lip, 1 at the
    bottom) and ``floor``."""
    rim = pit_rim(width, seed)
    n = len(rim)
    hw = width / 2 + PIT_MARGIN + 0.03                   # 3 cm under the strip's cut edges, 1 mm lower
    # the collar: from each rim point straight out to the rectangle round it
    ang = np.arctan2(-rim[:, 2], rim[:, 0])
    c, sn = np.cos(ang), -np.sin(ang)
    t = np.minimum(hw / np.maximum(np.abs(c), 1e-6), STRIP_HALF / np.maximum(np.abs(sn), 1e-6))
    ox, oz = c * t, sn * t
    for cx, cz in ((hw, STRIP_HALF), (-hw, STRIP_HALF), (-hw, -STRIP_HALF), (hw, -STRIP_HALF)):
        i = int(np.argmin(((ang - math.atan2(-cz, cx) + math.pi) % math.tau - math.pi) ** 2))  # nearest ray
        ox[i], oz[i] = cx, cz                                     # takes the corner, so the outline has it
    outer = np.stack([ox, np.where(np.abs(ox) > width / 2 + PIT_MARGIN, -0.001, 0.0), oz], axis=1)
    pos = np.concatenate([rim, outer]).astype(np.float32)
    off = u0 % SAND_TILE
    uv = np.stack([(pos[:, 0] + off) / SAND_TILE, (pos[:, 2] + STRIP_HALF) / (2 * STRIP_HALF)], axis=1)
    idx = []
    for i in range(n):
        j = (i + 1) % n
        idx += [i, n + i, j, j, n + i, n + j]
    collar = mesh.MeshData(pos, np.tile(np.array([0, 1, 0], np.float32), (2 * n, 1)), uv.astype(np.float32),
                           np.array(idx, np.uint32))
    # the walls: rings heading down (so the faces look inwards), sloping in, then straight down into the dark
    rings = [rim * np.array([k, 0, k]) + np.array([0, y, 0])
             for y, k in ((0.0, 1.0), (-0.12, 0.9), (-0.35, 0.8), (-0.6, 0.74), (-PIT_DEPTH, 0.7), (-1.6, 0.68))]
    walls = mesh.loft(rings, caps=False, u_repeat=6.0)
    floor = mesh.loft([rings[-1], rings[-1] * np.array([0.01, 1, 0.01])], caps=False)
    return dict(collar=collar, walls=walls, floor=floor)


def pit_wall_texture(ctx, size: int = 256, seed: int = 17):
    """Sinkhole walls: sand streaked down the slope near the lip (v = 0), fading to black in the throat."""
    v, _u = np.mgrid[0:size, 0:size] / size
    streak = procedural.fbm(size, size, cells=16, octaves=3, seed=seed)
    depth = np.clip(v * 1.25, 0, 1)
    shade = (0.9 - 0.15 * streak) * (1.0 - depth) ** 1.6
    return textures.from_array(ctx, _rgba(shade), repeat=True)


def two_tone_texture(ctx, size: int = 128):
    """For the drones' hulls (lofted along x, u running round them, 0.5 on top): light above, a pale seam
    along the side, dark beneath; as the classic sprites."""
    u = np.arange(size) / size
    up = np.cos((u - 0.5) * math.tau)                     # 1 on top, -1 underneath
    shade = np.where(up > -0.1, 0.85 + 0.15 * up, 0.32)
    shade = np.where(np.abs(up + 0.1) < 0.06, 1.15, shade)          # the seam
    return textures.from_array(ctx, _rgba(np.tile(shade, (size, 1)) / 1.15), repeat=True)


def halo_texture(ctx, size: int = 128):
    """A soft round glow: opaque white at the middle fading to clear (alpha only; the material colours it)."""
    y, x = np.mgrid[0:size, 0:size]
    r = np.hypot(x - size / 2 + 0.5, y - size / 2 + 0.5) / (size / 2)
    img = np.full((size, size, 4), 255, np.uint8)
    img[..., 3] = (np.clip(1.0 - r, 0.0, 1.0) ** 2.2 * 255).astype(np.uint8)
    return textures.from_array(ctx, img, bleed=False)


def moon_texture(ctx, size: int = 128, seed: int = 21):
    """The moon's face: pale, with soft darker seas."""
    seas = procedural.fbm(size * 2, size, cells=4, octaves=4, seed=seed)
    tone = 0.78 + 0.22 * np.clip((seas - 0.35) * 2.2, 0.0, 1.0)
    img = np.zeros((size, size * 2, 4), np.uint8)
    img[..., :3] = (tone * 255).astype(np.uint8)[..., None]
    img[..., 3] = 255
    return textures.from_array(ctx, img, repeat=True)


def strata_textures(ctx, size: int = 256, seed: int = 9):
    """Sandstone: bands of layered rock, lighter and darker, with a matching normal map."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:size, 0:size] / size
    n = procedural.fbm(size, size, cells=6, octaves=4, seed=seed)
    bands = 0.5 + 0.5 * np.sin(math.tau * (y * 9 + n * 0.8)) * np.sin(math.tau * (y * 3.7 + 0.3))
    grain = rng.random((size, size))
    shade = 0.72 + 0.22 * bands + 0.06 * grain
    albedo = np.zeros((size, size, 4), np.uint8)
    albedo[..., :3] = (np.clip(shade, 0, 1) * 255).astype(np.uint8)[..., None]
    albedo[..., 3] = 255
    h = bands + 0.15 * grain
    dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 2.5
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 1.0
    nrm = np.stack([-dx, -dy, np.ones_like(dx)], axis=-1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    nmap = np.zeros((size, size, 4), np.uint8)
    nmap[..., :3] = ((nrm * 0.5 + 0.5) * 255).astype(np.uint8)
    nmap[..., 3] = 255
    return (textures.from_array(ctx, albedo, repeat=True),
            textures.from_array(ctx, nmap, srgb=False, repeat=True))


# ---------------------------------------------------------------------------- everything together
# kind -> (width, height) in metres: the classic sprites' sizes, so the 3D models match them
OBSTACLE_SIZES = {k: (v["w"] / M, v["h"] / M) for k, v in art2d.OBSTACLES.items()}
SPIRES = {"spire_s": (1, 1), "spire_t": (2, 1), "spire_2": (3, 2), "spire_3": (4, 3)}     # kind -> (seed, points)


def obstacle_data(kind: str) -> mesh.MeshData:
    """The 3D model of a classic obstacle, at its sprite's size."""
    w, h = OBSTACLE_SIZES[kind]
    if kind in SPIRES:
        seed, n = SPIRES[kind]
        return spire_data(w, h, seed, n)
    return cactus_data(h, kind == "cactus_a")


class Art:
    """Meshes, textures and materials for the desert, made once per window."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.fox = FoxModel(ctx)
        mk = lambda data: mesh.Mesh(ctx, data)          # noqa: E731
        self.obstacles = {kind: mk(obstacle_data(kind)) for kind in OBSTACLE_SIZES}
        self.drones = {low: {k: mk(v) for k, v in drone_data(low).items()} for low in (False, True)}
        self.flower = mk(mesh.sphere(0.03, 10, 6))
        # the desert, one period wide (drawn side by side as the run scrolls), denser near the path; and mesas
        xs = np.linspace(-DUNE_PERIOD / 2, DUNE_PERIOD / 2, 129)
        back = np.concatenate([np.linspace(-120, -30, 16), np.linspace(-29, -STRIP_HALF, 26)])
        # UVs line up with the strip's (its texture starts at z = -STRIP_HALF), so the seams don't show
        self.terrain = mk(mesh.merge([heightfield(xs, back, dune_heights, 1 / SAND_TILE, STRIP_HALF),
                                      heightfield(xs, np.linspace(STRIP_HALF, 16, 12), dune_heights, 1 / SAND_TILE,
                                                  STRIP_HALF)]))
        self.mesas = [mk(mesa_data(w, h, s)) for w, h, s in ((80, 40, 1), (130, 28, 2), (60, 54, 3), (100, 34, 4),
                                                                   (50, 62, 5))]
        # the run strip, a period long (pits cut their own pieces of it when they come)
        self.strip = mk(strip_data(-DUNE_PERIOD / 2, DUNE_PERIOD / 2))
        self.rock_pebble = mk(spire_data(0.3, 0.12, 11))
        sand_alb, sand_nrm = sand_textures(ctx)
        rock_alb, rock_nrm = strata_textures(ctx)
        strip_alb, strip_nrm = strip_textures(ctx)
        pit_tex = pit_wall_texture(ctx)
        self._textures = (sand_alb, sand_nrm, rock_alb, rock_nrm, strip_alb, strip_nrm, pit_tex)
        self.strip_mat = Material("run_strip", base_color=(236, 192, 132), base_color_tex=strip_alb,
                                  normal_tex=strip_nrm, normal_scale=0.22, roughness=0.92)
        self.pit_wall = Material("sinkhole", base_color=(214, 150, 110), base_color_tex=pit_tex, roughness=0.95)
        self.pit_floor = Material("sinkhole_floor", base_color=(6, 4, 6), roughness=1.0)
        self.sand = Material("sand", base_color=(236, 192, 132), base_color_tex=sand_alb, normal_tex=sand_nrm,
                             normal_scale=0.22, roughness=0.92)
        self.rock = Material("sandstone", base_color=(232, 150, 112), base_color_tex=rock_alb, normal_tex=rock_nrm,
                             normal_scale=1.0, roughness=0.85, uv_scale=(1.0, 0.55),
                             emissive=(255, 150, 96), emissive_strength=0.0)            # see ``tint``
        self.pebble = Material("pebble", base_color=(200, 140, 100), base_color_tex=rock_alb, normal_tex=rock_nrm,
                               roughness=0.9)                  # scenery: the sand's own colour, never like a hazard
        self.mesa = Material("mesa", base_color=(206, 120, 100), base_color_tex=rock_alb, normal_tex=rock_nrm,
                             roughness=0.9, uv_scale=(0.15, 0.15))
        self.cactus = Material("cactus", base_color=(56, 150, 104), roughness=0.6)
        self.flower_mat = Material("flower", base_color=(255, 132, 190), roughness=0.5, emissive=(255, 120, 180),
                                   emissive_strength=0.3)
        hull_tex = two_tone_texture(ctx)
        self._textures += (hull_tex,)
        self.drone_mats = {     # hull, trim (fin, mast and teeth), eye colour
            False: (Material("drone", base_color=(124, 142, 224), base_color_tex=hull_tex, metallic=0.3,
                             roughness=0.34, emissive=(70, 120, 255), emissive_strength=0.0),
                    Material("drone_trim", base_color=(64, 74, 150), metallic=0.4, roughness=0.4), (255, 82, 98)),
            True: (Material("skimmer", base_color=(236, 168, 96), base_color_tex=hull_tex, metallic=0.3,
                            roughness=0.36, emissive=(255, 176, 70), emissive_strength=0.0),
                   Material("skimmer_trim", base_color=(92, 40, 40), metallic=0.3, roughness=0.5), (255, 190, 70)),
        }
        self.socket = Material("eye_socket", base_color=(14, 10, 22), roughness=0.2, metallic=0.3)
        self.pupil = Material("pupil", base_color=(8, 6, 14), roughness=0.1)
        self.glow = Material("glow", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=5.0)
        # effects: a unit cube for grains, chips and streaks, and soft cards of dust (the halo, lit like sand)
        self.cube = mk(mesh.box(1.0, 1.0, 1.0))
        self.grain_mat = Material("grain", base_color=(255, 255, 255), roughness=0.95)
        # (see-through effects stay under alpha 0.5, so they cast no shadows; their tints' alpha makes up for it)
        self.streak_mat = Material("wind", base_color=(255, 255, 255), alpha=0.45, roughness=1.0, alpha_mode="blend",
                                   double_sided=True)
        # the moon: a far, unfogged disc (shaded only by its own glow and a few darker seas); the sun, the same
        # sphere glowing hot; and a soft halo card that faces the camera behind either
        self.moon = mk(mesh.sphere(1.0, 32, 16))
        self.moon_mat = Material("moon", base_color=(0, 0, 0), emissive=(225, 232, 255), emissive_strength=2.2,
                                 emissive_tex=moon_texture(ctx), fog=0.0)
        self.sun_mat = Material("sun", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=1.0,
                                fog=0.0)
        self.halo = mk(mesh.plane(2.0, 2.0, 1, uv_scale=0.5).transformed(m3.rotate_x(math.pi / 2)))
        halo_tex = halo_texture(ctx)
        self._textures += (halo_tex,)
        self.halo_mat = Material("halo", base_color=(0, 0, 0, 1.0), base_color_tex=halo_tex, emissive=(255, 255, 255),
                                 emissive_strength=1.0, alpha_mode="blend", fog=0.0, double_sided=True)
        self.dust_mat = Material("dust", base_color=(255, 255, 255), alpha=0.45, base_color_tex=halo_tex,
                                 roughness=1.0, alpha_mode="blend", double_sided=True)
        self.rotor_mat = Material("rotor", base_color=(210, 220, 255), roughness=0.4, alpha=0.55, alpha_mode="blend")

    def drone(self, kind: str, t: float, hover: bool = True) -> list:
        """A drone's parts at time ``t``, as (mesh, material, matrix, tint) about its middle; its rotor spins
        and its eye glows (its colour carries the drone's meaning: red, duck; amber, jump). ``hover`` bobs
        and rocks it; the game moves its drones itself, so its view passes False."""
        low = kind == "drone_low"
        parts = self.drones[low]
        hull, trim, eye = self.drone_mats[low]
        m = (m3.translate(0, 0.03 * math.sin(t * 5), 0) @ m3.rotate_z(0.05 * math.sin(t * 3.1)) if hover
             else m3.identity())
        out = [(parts["hull"], hull, m, None), (parts["fin"], trim, m, None), (parts["mast"], trim, m, None)]
        if low:
            out.append((parts["teeth"], trim, m, None))
        # the eye: a lens bulging from the nose, so it shows from the side as well as head on
        face = m @ m3.translate(-0.27, 0.005, 0.0)
        out.append((parts["socket"], self.socket, face, None))
        out.append((parts["iris"], self.glow, face @ m3.translate(-0.025, 0, 0) @ m3.scale(0.05), lin(eye, 1.8)))
        out.append((parts["iris"], self.pupil, face @ m3.translate(-0.06, 0, 0) @ m3.scale(0.026), None))
        out.append((parts["glow"], self.glow, m @ m3.translate(0.32, 0.0, 0) @ m3.rotate_z(math.pi / 2),
                    lin((255, 170, 80) if low else (120, 200, 255), 1.2)))
        for k in range(2):
            out.append((parts["rotor"], self.rotor_mat, m @ m3.translate(0, 0.21, 0)
                        @ m3.rotate_y(t * 40 + k * math.pi / 2) @ m3.scale(0.5, 0.008, 0.035), None))
        return out

    def tint(self, look_a: Look, look_b: Look, f: float) -> None:
        """Colour the sand, rock and mesas for a moment between two looks."""
        def mix(a, b):
            return tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))

        self.sand.base_color = self.strip_mat.base_color = self.pit_wall.base_color = mix(look_a.sand, look_b.sand)
        self.rock.base_color = mix(look_a.rock, look_b.rock)
        self.pebble.base_color = tuple(int(c * 0.86) for c in self.sand.base_color[:3])
        ember = look_a.ember + (look_b.ember - look_a.ember) * f
        self.rock.emissive_strength = 0.05 * ember
        for low, (hull, _trim, _eye) in self.drone_mats.items():
            hull.emissive_strength = (0.45 if low else 0.35) * ember
        self.mesa.base_color = mix(look_a.far, look_b.far)

    def release(self) -> None:
        self.fox.release()
        for m in (*self.obstacles.values(), self.flower, self.terrain, self.strip, *self.mesas, self.rock_pebble,
                  self.moon, self.halo, self.cube):
            m.release()
        for d in self.drones.values():
            for m in d.values():
                m.release()
        for t in self._textures:
            getattr(t, "gl", t).release()

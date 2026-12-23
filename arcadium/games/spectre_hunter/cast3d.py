"""Spectre Hunter's figures for the engine: the hunter, the four spectres and the two bosses, modelled and posed in
code.

A figure's ``pose`` returns its pieces as (mesh, material, matrix, tint) about the middle of its feet (or, for the
ones that fly, the middle of its hit box), in metres, ready for ``Renderer3D.draw``. Without a GL context the pieces
are plain ``MeshData``, so tests can measure a pose.

The hunter faces along the run but is turned a little towards you; the lantern blaster always points exactly where
the shot goes, and both hands follow it.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.material import Material
from .art3d import M, lay, lin
from .props3d import heart_data, mote_data, thrown

# hit boxes in metres (width, height), from actors.py
HUNTER_BOX = (22 / M, 40 / M)
BOXES = {"wisp": (30 / M, 30 / M), "shade": (28 / M, 56 / M), "poltergeist": (36 / M, 52 / M), "bat": (26 / M, 22 / M),
         "boss": (76 / M, 140 / M)}
HUNTER_H = 1.85                # to the top of the hat, about the height of the classic sprite
MUZZLE = 0.85                  # from the shoulder to the blaster's mouth: 34 px in the classic game


def limb(a, b, l1: float, l2: float, pole) -> np.ndarray:
    """The elbow (or knee) of a two-bone limb from ``a`` reaching for ``b``, bending towards ``pole``."""
    ax, ay, az = float(a[0]), float(a[1]), float(a[2])
    x, y, z = float(b[0]) - ax, float(b[1]) - ay, float(b[2]) - az
    d = math.sqrt(x * x + y * y + z * z)
    k = max(d, 1e-6)
    x, y, z = x / k, y / k, z / k
    d = min(d, l1 + l2 - 1e-4)
    along = (l1 * l1 - l2 * l2 + d * d) / (2 * max(d, 1e-6))
    px, py, pz = float(pole[0]), float(pole[1]), float(pole[2])
    k = px * x + py * y + pz * z
    px, py, pz = px - x * k, py - y * k, pz - z * k
    n = math.sqrt(px * px + py * py + pz * pz)
    px, py, pz = (px / n, py / n, pz / n) if n > 1e-6 else (0.0, 0.0, 1.0)
    out = math.sqrt(max(0.0, l1 * l1 - along * along))
    return np.array([ax + x * along + px * out, ay + y * along + py * out, az + z * along + pz * out])


def between(a, b, length: float | None = None) -> np.ndarray:
    """The matrix that lays a piece built from y = 0 to y = ``length`` between two points (as it is, or stretched
    to reach when ``length`` is given)."""
    x, y, z = float(b[0]) - float(a[0]), float(b[1]) - float(a[1]), float(b[2]) - float(a[2])
    n = max(math.sqrt(x * x + y * y + z * z), 1e-6)
    m = lay(a, (x / n, y / n, z / n))
    if length is not None:
        m[:, 1] *= n / length
    return m


def drape(top, hem, height: float, arc=(0.0, math.tau), folds: int = 9, depth: float = 0.08, rows: int = 10,
          sides: int = 48, flare: float = 1.6, wave: float = 0.0) -> mesh.MeshData:
    """Hanging cloth from radii ``top`` (x, z) at y = 0 down to ``hem`` at y = -``height``, pleated more the lower
    it falls. ``arc`` leaves it open (a coat's front); ``wave`` lifts the hem in scallops. UV v runs 0 (top) to 1."""
    pos, uv, idx = [], [], []
    closed = arc[1] - arc[0] >= math.tau - 1e-6
    for j in range(rows + 1):
        v = j / rows
        k = v ** flare
        for i in range(sides + 1):
            u = i / sides
            a = arc[0] + (arc[1] - arc[0]) * u
            fold = 1.0 + depth * k * math.cos(a * folds)
            rx = (top[0] + (hem[0] - top[0]) * k) * fold
            rz = (top[1] + (hem[1] - top[1]) * k) * fold
            y = -height * v + wave * k * math.cos(a * folds)
            pos.append((rx * math.cos(a), y, -rz * math.sin(a)))
            uv.append((u, 0.004 + 0.988 * v))              # off the very edge, where the hem texture wraps
    n = sides + 1
    for j in range(rows):
        for i in range(sides):
            a, b, c, d = j * n + i, j * n + i + 1, (j + 1) * n + i, (j + 1) * n + i + 1
            idx += [a, c, b, b, c, d]
    data = mesh.MeshData(pos, None, uv, idx)
    if closed:                                              # the seam's two columns share a normal
        nrm = data.normals.reshape(rows + 1, n, 3)
        s = nrm[:, 0] + nrm[:, -1]
        s /= np.maximum(np.linalg.norm(s, axis=1, keepdims=True), 1e-9)
        nrm[:, 0] = nrm[:, -1] = s
        data = mesh.MeshData(data.positions, nrm.reshape(-1, 3), data.uvs, data.indices)
    return data


class Figure:
    """Shared bookkeeping: pieces are GPU meshes with a context, plain data without."""

    def __init__(self, ctx=None):
        self.ctx = ctx
        self.pieces: list = []

    def mk(self, data):
        part = mesh.Mesh(self.ctx, data) if self.ctx is not None else data
        self.pieces.append(part)
        return part

    def tube(self, profile, sides: int = 10, turn: float = 0.0, caps: bool = True):
        return self.mk(mesh.tube(profile, sides, caps, turn))

    def ball(self, r: float = 1.0, seg: int = 16, rings: int = 10):
        return self.mk(mesh.sphere(r, seg, rings))

    def release(self) -> None:
        if self.ctx is not None:
            for p in self.pieces:
                p.release()
        self.pieces = []


# ---------------------------------------------------------------------------- the hunter
THIGH, SHIN = 0.37, 0.37
UPPER, FORE = 0.26, 0.25
HIP = 0.79                     # height of the hips when standing
SHOULDER = (0.0, 1.19, 0.17)   # in the body's own frame: ahead, up, to the side nearest you


class Hunter(Figure):
    """The hunter: a wide-brimmed hat, a long blue coat, an amber scarf and the lantern blaster."""

    def __init__(self, ctx=None, surf=None):
        super().__init__(ctx)
        cloth = surf.pair("cloth") if surf is not None else (None, None)
        kw = dict(base_color_tex=cloth[0], normal_tex=cloth[1], uv_scale=(2.0, 2.0))
        moonlit = dict(rim=(160, 190, 255), rim_strength=0.7, rim_power=2.6)
        self.coat = Material("coat", base_color=(58, 104, 160), roughness=0.8, double_sided=True, **kw, **moonlit)
        self.coat_dark = Material("coat_lining", base_color=(34, 60, 100), roughness=0.85, double_sided=True, **moonlit)
        self.trouser = Material("trouser", base_color=(48, 52, 80), roughness=0.85, **moonlit)
        self.leather = Material("leather", base_color=(96, 62, 48), roughness=0.5, **moonlit)
        self.felt = Material("felt", base_color=(40, 46, 78), roughness=0.8, double_sided=True, **moonlit)
        self.skin = Material("skin", base_color=(236, 196, 164), roughness=0.6)
        self.hair = Material("hair", base_color=(74, 46, 40), roughness=0.7)
        self.eye = Material("eye", base_color=(20, 16, 26), roughness=0.15)
        self.scarf = Material("scarf", base_color=(255, 156, 60), roughness=0.75, double_sided=True,
                              emissive=(255, 140, 50), emissive_strength=0.22)
        self.brass = Material("blaster_brass", base_color=(226, 170, 82), metallic=0.8, roughness=0.32)
        self.walnut = Material("walnut", base_color=(104, 64, 44), roughness=0.5)
        self.glow = Material("lantern_glow", base_color=(40, 26, 12), emissive=(255, 255, 255), emissive_strength=1.0,
                             roughness=0.2)

        self.torso = self.tube([(0.0, 0.135, 0.17), (0.1, 0.13, 0.165), (0.24, 0.15, 0.2), (0.38, 0.14, 0.215),
                                (0.45, 0.1, 0.16), (0.49, 0.06, 0.07)], 14)
        self.skirt = self.mk(drape((0.14, 0.18), (0.25, 0.3), 0.5, (0.62, math.tau - 0.62), 7, 0.07, 7, 30, 1.2))
        self.belt = self.tube([(-0.03, 0.146, 0.182), (0.03, 0.146, 0.182)], 16)
        self.buckle = self.mk(mesh.box(0.02, 0.07, 0.08))
        self.cape = self.mk(drape((0.09, 0.11), (0.205, 0.285), 0.27, (0.5, math.tau - 0.5), 6, 0.05, 5, 28, 0.8))
        self.collar = self.tube([(0.0, 0.085, 0.1), (0.1, 0.125, 0.14)], 14, caps=False)
        self.head = self.ball(1.0, 18, 12)
        self.nose = self.ball(0.026, 8, 6)
        self.eyeball = self.ball(0.024, 8, 6)
        self.locks = self.tube([(0.0, 0.1, 0.12), (0.1, 0.148, 0.15), (0.18, 0.135, 0.145)], 12)
        rim = [(0.0, 0.13, 0.13), (-0.004, 0.24, 0.24), (0.012, 0.32, 0.31), (0.026, 0.33, 0.32), (0.012, 0.24, 0.24),
               (0.02, 0.13, 0.13)]
        self.brim = self.mk(mesh.loft([[(x * (1.0 + 0.04 * abs(z / 0.33)), y + 0.05 * (z / 0.33) ** 2 - 0.02 * (x / 0.33) ** 2
                                         if rx > 0.2 else y, z) for x, y, z in mesh.ring(rx, rz, y, 28)]
                                       for y, rx, rz in rim], caps=False))
        self.crown = self.tube([(0.0, 0.142, 0.142), (0.06, 0.136, 0.138), (0.2, 0.112, 0.124), (0.255, 0.094, 0.11),
                                (0.235, 0.05, 0.03)], 16)
        self.band = self.tube([(0.012, 0.147, 0.147), (0.06, 0.141, 0.143)], 16, caps=False)
        self.knot = self.mk(mesh.torus(0.1, 0.045, 22, 8))
        self.ribbon = self.tube([(-0.01, 0.008, 0.03), (0.02, 0.013, 0.05), (0.13, 0.013, 0.055), (0.16, 0.008, 0.045)], 8)
        self.thigh = self.tube([(0.0, 0.085, 0.085), (THIGH * 0.5, 0.075, 0.075), (THIGH, 0.056, 0.056)], 10)
        self.shin = self.tube([(0.0, 0.056, 0.056), (SHIN * 0.35, 0.06, 0.06), (SHIN, 0.044, 0.044)], 10)
        self.boot = self.mk(mesh.merge([
            mesh.tube([(0.0, 0.05, 0.05), (0.06, 0.062, 0.058), (0.27, 0.075, 0.075), (0.31, 0.083, 0.083)], 10),
            mesh.tube([(-0.09, 0.02, 0.035), (-0.05, 0.05, 0.05), (0.08, 0.048, 0.056), (0.17, 0.028, 0.045),
                       (0.2, 0.012, 0.02)], 10).transformed(m3.translate(0.0, 0.02, 0) @ m3.rotate_z(-math.pi / 2))]))
        self.upper = self.tube([(-0.02, 0.05, 0.05), (0.02, 0.075, 0.075), (UPPER, 0.056, 0.056)], 10)
        self.fore = self.tube([(0.0, 0.056, 0.056), (FORE * 0.6, 0.058, 0.058), (FORE - 0.01, 0.072, 0.072)], 10)
        self.hand = self.ball(0.052, 10, 8)
        # the lantern blaster, along +x from its butt; its glass chamber is a lantern
        ax = m3.rotate_z(-math.pi / 2)
        self.stock = self.mk(mesh.merge([
            mesh.tube([(-0.2, 0.05, 0.022), (-0.18, 0.06, 0.028), (0.0, 0.035, 0.028), (0.06, 0.035, 0.03)], 8
                      ).transformed(m3.translate(0, -0.03, 0) @ ax),
            mesh.box(0.05, 0.14, 0.04).transformed(m3.translate(0.03, -0.1, 0) @ m3.rotate_z(-0.25))]))
        self.barrel = self.mk(mesh.merge([
            mesh.tube([(0.02, 0.045, 0.045), (0.05, 0.06, 0.06), (0.09, 0.06, 0.06), (0.1, 0.03, 0.03)], 12
                      ).transformed(ax),
            mesh.tube([(0.27, 0.03, 0.03), (0.29, 0.06, 0.06), (0.33, 0.055, 0.055), (0.35, 0.036, 0.036),
                       (0.46, 0.036, 0.036), (0.5, 0.05, 0.05), (0.56, 0.085, 0.085), (0.57, 0.072, 0.072)], 12
                      ).transformed(ax),
            *[mesh.tube([(0.09, 0.008, 0.008), (0.3, 0.008, 0.008)], 5).transformed(
                m3.translate(0, 0.066 * math.cos(a), 0.066 * math.sin(a)) @ ax) for a in np.linspace(0, math.tau, 6)[:-1]],
            mesh.torus(0.035, 0.009, 14, 5).transformed(m3.translate(0.18, 0.1, 0) @ m3.rotate_x(math.pi / 2))]))
        self.chamber = self.mk(mesh.tube([(0.095, 0.045, 0.045), (0.14, 0.056, 0.056), (0.24, 0.056, 0.056),
                                          (0.28, 0.045, 0.045)], 12).transformed(ax))
        self.mouth = self.mk(mesh.tube([(0.553, 0.06, 0.06), (0.565, 0.055, 0.055)], 12).transformed(ax))
        # a small lamp on the belt that shows how much light has been gathered
        self.flask = self.tube([(0.0, 0.03, 0.03), (0.02, 0.045, 0.045), (0.11, 0.045, 0.045), (0.13, 0.03, 0.03)], 8)
        self.flask_cap = self.mk(mesh.merge([mesh.tube([(-0.02, 0.05, 0.05), (0.02, 0.05, 0.05)], 8),
                                             mesh.tube([(0.115, 0.052, 0.052), (0.15, 0.03, 0.03), (0.18, 0.012, 0.012)], 8)]))

    @staticmethod
    def feet(kind: str, t: float, vy: float):
        """Where the two feet are (ahead of the hips, above the ground) and which way they point: near, far."""
        def stride(u):
            u %= 1.0
            if u < 0.36:                                        # on the ground, sweeping back under the body
                return 0.4 - 0.86 * u / 0.36, 0.0, 0.0
            k = (u - 0.36) / 0.64
            x = -0.46 + 0.86 * (k * k * (3 - 2 * k))
            return x, 0.4 * math.sin(k * math.pi) ** 0.9 * (1.0 - 0.25 * k), -1.15 * (1 - k) ** 1.4 + 0.25 * math.sin(k * math.pi)

        if kind == "run":
            return stride(t), stride(t + 0.5)
        if kind == "up":
            return (0.24, 0.36, -0.2), (-0.2, 0.02, -0.9)
        if kind == "fall":
            return (0.26, 0.2, 0.15), (-0.24, 0.12, -0.5)
        if kind == "apex":
            return (0.24, 0.3, 0.0), (-0.16, 0.12, -0.75)
        if kind == "hurt":
            return (0.34, 0.16, 0.5), (0.1, 0.06, 0.3)
        if kind == "dead":
            return (0.12, 0.02, 0.3), (-0.02, 0.0, 0.1)
        return (0.1, 0.0, 0.0), (-0.09, 0.0, 0.0)

    def pose(self, kind: str = "idle", t: float = 0.0, *, facing: int = 1, aim: float | None = None, speed: float = 0.0,
             vy: float = 0.0, charge: float = 0.0, oil: float = 0.3, kick: float = 0.0, climb: float = 0.0,
             fallen: float = 1.0, raised: float = 1.0) -> list:
        """The hunter's pieces, standing on the origin.

        ``kind`` is a classic pose (idle, run, up, apex, fall, climb, hurt or dead) and ``t`` its clock (one stride
        a unit when running, seconds otherwise). ``aim`` is where the blaster points (radians, up is +, in the
        world; None carries it low), ``charge`` and ``oil`` (0..1) light the blaster and the belt lamp, ``kick`` is
        the recoil, ``climb`` the hands' place on a ladder, ``fallen`` (0..1) how far a dead one has gone over and
        ``raised`` (0..1) how far the blaster has come up from the carry to ``aim``.
        """
        out = []
        face = 1.0 if facing >= 0 else -1.0
        phase = t * math.tau
        climbing = kind == "climb"
        lean, drop, bob = 0.0, 0.0, 0.0
        if kind == "run":
            lean, bob, drop = -0.24, 0.05 * abs(math.sin(phase + 0.35)), 0.1
        elif kind == "idle":
            bob, drop = 0.008 * math.sin(t * 2.2), 0.012
        elif kind in ("up", "apex", "fall"):
            lean, drop = {"up": -0.12, "apex": -0.05, "fall": 0.08}[kind], 0.02
        elif kind == "hurt":
            lean, drop = 0.42, 0.08
        elif kind == "climb":
            drop = 0.05
        # the whole figure turns a little towards you; on a ladder it faces the wall
        yaw = -0.5 if face > 0 else math.pi + 0.5
        if climbing:
            yaw = math.pi / 2
        root = m3.rotate_y(yaw)
        if kind == "dead":                                       # flat on the back, hat over the eyes
            root = m3.translate(-face * 0.5 * fallen, 0.17 * fallen, 0.1) @ m3.rotate_z(face * 1.42 * fallen) @ root
        hips = root @ m3.translate(0, HIP - drop + bob, 0)
        body = hips @ m3.rotate_z(lean)

        def put(m, p):
            return (m @ np.array([*p, 1.0]))[:3]

        def turn(m, v):
            return m[:3, :3] @ np.asarray(v, float)

        # --- legs
        near, far = self.feet(kind, t, vy)
        for z, (fx, fy, pitch) in ((0.085, near), (-0.085, far)):
            if climbing:
                k = climb * math.pi + (math.pi if z < 0 else 0.0)
                fx, fy, pitch = 0.2, 0.2 + 0.16 * math.sin(k), 0.0
            hip = put(hips, (0.0, -0.02, z))
            ankle = put(root, (fx, fy + 0.07, z * 1.05))
            knee = limb(hip, ankle, THIGH, SHIN, turn(root, (1.0, 0.1, 0.12 * np.sign(z))))
            reach = ankle - knee
            ankle = knee + reach / max(np.linalg.norm(reach), 1e-6) * SHIN
            out.append((self.thigh, self.trouser, between(hip, knee), None))
            out.append((self.shin, self.trouser, between(knee, ankle), None))
            # the boot follows the shin, its sole tipping with the step
            up = knee - ankle
            up /= max(np.linalg.norm(up), 1e-6)
            ahead = turn(root, (1.0, 0.0, 0.0))
            ahead = ahead - up * float(ahead @ up)
            ahead /= max(np.linalg.norm(ahead), 1e-6)
            foot = np.eye(4, dtype=np.float32)
            foot[:3, 0], foot[:3, 1], foot[:3, 2], foot[:3, 3] = ahead, up, np.cross(ahead, up), ankle
            level = math.atan2(ahead[1], math.hypot(ahead[0], ahead[2]))
            out.append((self.boot, self.leather, foot @ m3.rotate_z(pitch - level * (0.8 if fy < 0.05 else 0.2))
                        @ m3.translate(0, -0.055, 0), None))
        # --- coat
        out.append((self.torso, self.coat, body, None))
        out.append((self.belt, self.leather, body, None))
        out.append((self.buckle, self.brass, body @ m3.translate(0.148, 0, 0), None))
        blow = {"run": 0.2 + 0.26 * speed, "up": -0.12, "apex": 0.1, "fall": 0.45, "hurt": -0.3}.get(kind, 0.0)
        flap = 0.06 * math.sin(phase * 2 + 0.6) if kind == "run" else 0.02 * math.sin(t * 2.0)
        out.append((self.skirt, self.coat, body @ m3.rotate_z(-blow - lean * 0.6 + flap)
                    @ m3.scale(1.0 + 0.25 * abs(blow), 1.0 - 0.3 * max(0.0, blow - 0.3), 1.0 + 0.3 * abs(blow)), None))
        out.append((self.cape, self.coat_dark, body @ m3.translate(0, 0.465, 0) @ m3.rotate_z(-blow * 0.5 - flap), None))
        out.append((self.collar, self.coat, body @ m3.translate(0, 0.42, 0) @ m3.rotate_z(-0.06), None))
        # --- head and hat
        nod = {"run": 0.16, "up": 0.2, "fall": -0.2, "hurt": 0.2, "dead": -0.3}.get(kind, 0.0) - lean * 0.5
        look = 0.0
        if aim is not None and not climbing and kind != "dead":
            look = raised * max(-0.45, min(0.45, math.asin(max(-1.0, min(1.0, math.sin(aim)))) * 0.5))
        head = body @ m3.translate(0.015, 0.63, 0) @ m3.rotate_z(nod * 0.5 + look)
        out.append((self.head, self.skin, head @ m3.scale(0.13, 0.155, 0.128), None))
        out.append((self.locks, self.hair, head @ m3.translate(-0.022, -0.1, 0), None))
        out.append((self.nose, self.skin, head @ m3.translate(0.13, -0.01, 0), None))
        for z in (-0.052, 0.052):
            out.append((self.eyeball, self.eye, head @ m3.translate(0.112, 0.03, z) @ m3.scale(0.7, 1.25, 0.8), None))
        hat = head @ m3.translate(-0.01, 0.075, 0) @ m3.rotate_z(0.1 if kind != "dead" else 0.5)
        out.append((self.brim, self.felt, hat, None))
        out.append((self.crown, self.felt, hat, None))
        out.append((self.band, self.scarf, hat, None))
        # --- scarf: a thick loop, its lower half over the chin, and two ends in the wind
        neck = body @ m3.translate(0.012, 0.5, 0)
        out.append((self.knot, self.scarf, neck @ m3.rotate_z(-0.12) @ m3.scale(1.1, 1.35, 1.2), None))
        wind = max(speed, 0.0) if kind == "run" else 0.35 if kind in ("up", "apex", "fall") else 0.08
        rise = {"up": -0.9, "apex": 0.1, "fall": 1.0}.get(kind, 0.0)
        for z, lag, length in ((0.06, 0.0, 6), (-0.05, 1.7, 5)):
            p = put(neck, (-0.1, 0.02, z))
            for k in range(length):
                sway = math.sin((phase * 1.2 if kind == "run" else t * 3.0) - k * 0.95 + lag)
                a = -1.45 + 1.5 * min(1.0, wind * 1.15) + rise * 0.7 + sway * (0.1 + 0.3 * wind) * (0.4 + 0.18 * k)
                d = np.array([-face * math.cos(a), math.sin(a), 0.1 * z / 0.06 * math.sin(k + lag)])
                if climbing:
                    d = np.array([0.12 * math.sin(t * 2 + k), -1.0, 0.16])
                q = p + d / np.linalg.norm(d) * 0.125
                out.append((self.ribbon, self.scarf, between(p, q), None))
                p = q
        # --- arms and the blaster
        s_near, s_far = put(body, (0.0, 0.385, 0.2)), put(body, (0.0, 0.385, -0.2))
        warm = (255, 176 + int(60 * charge), 84 + int(150 * charge))
        light = lin(warm, 2.6 + 7.0 * charge)
        if climbing:
            for s, sgn in ((s_near, 1.0), (s_far, -1.0)):
                k = climb * math.pi + (0.0 if sgn > 0 else math.pi)
                hand = put(root, (0.36, 1.42 + 0.16 * math.sin(k), 0.2 * sgn))
                self._arm(out, s, hand, turn(root, (-0.2, -1.0, 0.5 * sgn)))
            gun = body @ m3.translate(-0.17, 0.2, 0.0) @ m3.rotate_y(math.pi / 2) @ m3.rotate_z(-0.8) @ m3.translate(-0.2, 0, 0)
        elif kind == "dead":
            for s, sgn in ((s_near, 1.0), (s_far, -1.0)):
                self._arm(out, s, put(body, (0.1, 0.12, 0.42 * sgn)), turn(root, (-1.0, 0, 0)))
            gun = m3.translate(face * 0.55, 0.09, 0.5) @ m3.rotate_y(0.5 if face > 0 else 2.6)
        else:
            swing = 0.05 * math.sin(phase * 2) if kind == "run" else 0.0
            carry = -0.52 + swing if face > 0 else math.pi + 0.52 - swing
            a = carry if aim is None else carry + raised * ((aim - carry + math.pi) % math.tau - math.pi)
            d = np.array([math.cos(a), math.sin(a), 0.0])
            up = np.array([-d[1], d[0], 0.0]) * (1.0 if d[0] >= 0 else -1.0)
            if kind == "hurt":
                d, up = np.array([face * 0.5, 0.86, 0.0]), np.array([-face * 0.86, 0.5, 0.0])
            # its line passes through the point the game shoots from: the shoulder, a little towards you
            middle = (s_near + s_far) / 2 + np.array([0.0, 0.0, 0.24])
            grip = middle + d * (MUZZLE - 0.57 - 0.07 * kick) - np.array([0, 0.045, 0])
            gun = np.eye(4, dtype=np.float32)
            gun[:3, 0], gun[:3, 1], gun[:3, 2], gun[:3, 3] = d, up, np.cross(d, up), grip
            down = turn(root, (-0.35, -1.0, 0.0))
            self._arm(out, s_near, put(gun, (0.03, -0.11, 0.02)), down + np.array([0, 0, 0.5]))
            self._arm(out, s_far, put(gun, (0.33, -0.06, 0.0)), down)
        out.append((self.stock, self.walnut, gun, None))
        out.append((self.barrel, self.brass, gun, None))
        out.append((self.chamber, self.glow, gun, light))
        out.append((self.mouth, self.glow, gun, lin(warm, 0.8 + 9.0 * charge)))
        self.gun = gun
        # --- the belt lamp
        lamp = body @ m3.translate(-0.1, -0.17, 0.19) @ m3.rotate_z(-lean + flap * 2)
        out.append((self.flask, self.glow, lamp, lin((255, 170, 80), 0.25 + 3.4 * oil)))
        out.append((self.flask_cap, self.brass, lamp, None))
        return out

    def _arm(self, out: list, shoulder, hand, pole) -> None:
        elbow = limb(shoulder, hand, UPPER, FORE, pole)
        v = hand - elbow
        hand = elbow + v / max(np.linalg.norm(v), 1e-6) * FORE
        out.append((self.upper, self.coat, between(shoulder, elbow), None))
        out.append((self.fore, self.coat, between(elbow, hand), None))
        out.append((self.hand, self.leather, m3.translate(*hand), None))

    def muzzle(self) -> np.ndarray:
        """Where the blaster's mouth was in the last pose."""
        return (self.gun @ np.array([0.57, 0, 0, 1.0]))[:3]


# ---------------------------------------------------------------------------- the spectres
class Wisp(Figure):
    """A flame with a face: a bright heart in a blue body, its tail streaming behind."""

    FRAMES = 12

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.outer = [self.mk(self._flame(k / self.FRAMES, 0.375, 1.0)) for k in range(self.FRAMES)]
        self.inner = [self.mk(self._flame(k / self.FRAMES + 0.12, 0.27, 0.72)) for k in range(self.FRAMES)]
        self.eye = self.ball(1.0, 10, 8)
        self.heart = Material("wisp_heart", base_color=(10, 40, 70), emissive=(92, 200, 255), emissive_strength=1.25,
                              rim=(230, 250, 255), rim_strength=0.6, rim_power=1.4, casts_shadow=False)
        self.flame = Material("wisp_flame", base_color=(10, 50, 120), emissive=(36, 130, 255), emissive_strength=0.6,
                              alpha=0.4, alpha_mode="blend", rim=(110, 214, 255), rim_strength=2.0, rim_power=1.7,
                              roughness=1.0, casts_shadow=False, single_layer=True)
        self.dark = Material("wisp_face", base_color=(8, 18, 40), roughness=0.4)

    @staticmethod
    def _flame(phase: float, r: float, tall: float) -> mesh.MeshData:
        """One frame of the flame: round below, drawn up and back (-x) into a licking tail, lobed as it rises."""
        rings = []
        for j in range(25):
            u = j / 24
            if u < 0.5:                                             # the round part, a sphere's lower three quarters
                a = u / 0.5 * 2.05
                y, w = -r * math.cos(a), r * math.sin(a)
            else:
                k = (u - 0.5) / 0.5
                y, w = -r * math.cos(2.05) + 0.62 * tall * k, r * math.sin(2.05) * (1 - k) ** 1.15
            k = max(0.0, (y + 0.1) / 0.8)
            wave = 0.13 * math.sin((phase - 0.75 * k) * math.tau) * k
            lobes = 0.22 * min(1.0, k * 1.6)
            rings.append([((w * (1 + lobes * math.sin(3 * a + phase * math.tau))) * math.cos(a) - 0.5 * k ** 1.5 + wave, y,
                           w * (1 + lobes * math.sin(3 * a + phase * math.tau)) * math.sin(a))
                          for a in np.linspace(0, math.tau, 25)[:-1]])
        return mesh.loft(rings)

    def pose(self, t: float = 0.0, face: int = 1, flash: float = 0.0) -> list:
        turn = m3.rotate_y(-0.75 if face > 0 else math.pi + 0.75)
        k = int(t * 1.5 * self.FRAMES) % self.FRAMES
        lie = m3.rotate_y(-0.25 if face > 0 else math.pi + 0.25)
        out = [(self.inner[k], self.heart, lie, (1 + 2 * flash,) * 3 + (1.0,)), (self.outer[k], self.flame, lie, None)]
        for z in (-0.34, 0.34):
            out.append((self.eye, self.dark, turn @ m3.rotate_y(z) @ m3.translate(0.355, 0.03, 0)
                        @ m3.scale(0.03, 0.082, 0.05), None))
        out.append((self.eye, self.dark, turn @ m3.translate(0.35, -0.13, 0) @ m3.scale(0.03, 0.05, 0.045), None))
        return out


class Shade(Figure):
    """A hooded shroud with burning eyes. Its eyes and its lean say what it is about to do."""

    EYES = {"walk": (255, 116, 60), "wind": (255, 226, 70), "charge": (255, 40, 30), "stun": (110, 110, 150)}

    def __init__(self, ctx=None, surf=None):
        super().__init__(ctx)
        self.robe = self.mk(drape((0.2, 0.27), (0.4, 0.42), 1.22, (0, math.tau), 8, 0.12, 14, 112, 1.2))
        self.mantle = self.mk(drape((0.12, 0.13), (0.3, 0.36), 0.42, (0, math.tau), 7, 0.06, 6, 36, 0.8))
        self.hood = self.mk(mesh.loft([[(x + o, y, z) for x, y, z in mesh.ring(rx, rz, y, 16)] for y, rx, rz, o in (
            (0.0, 0.17, 0.18, 0.0), (0.12, 0.24, 0.23, 0.02), (0.26, 0.24, 0.22, 0.03), (0.38, 0.15, 0.14, -0.03),
            (0.46, 0.03, 0.03, -0.12))]))
        self.void = self.ball(1.0, 16, 10)
        self.lip = self.mk(mesh.torus(0.15, 0.032, 26, 8).transformed(m3.rotate_z(math.pi / 2)))
        self.sleeve = self.tube([(0.0, 0.08, 0.08), (0.3, 0.1, 0.09), (0.44, 0.15, 0.1)], 10)
        self.claw = self.mk(mesh.merge([
            mesh.tube([(0, 0.022, 0.022), (0.11, 0.018, 0.018), (0.24, 0.002, 0.002)], 5).transformed(
                m3.rotate_z(a) @ m3.rotate_x(b)) for a, b in ((-0.42, 0.1), (-0.14, -0.1), (0.14, 0.12), (0.45, 0.0))]))
        hem = surf.card("hem") if surf is not None else None
        rim = dict(rim=(164, 112, 255), rim_strength=2.0, rim_power=2.0, casts_shadow=False)
        self.shroud = Material("shroud", base_color=(40, 30, 58), base_color_tex=hem, alpha_mode="blend", roughness=0.9, single_layer=True,
                               **rim)
        self.cowl = Material("cowl", base_color=(34, 26, 50), roughness=0.9, **rim)
        self.black = Material("void", base_color=(2, 1, 5), roughness=1.0)
        self.bone = Material("claw", base_color=(206, 200, 196), roughness=0.5)
        self.eye = Material("shade_eye", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=1.0)

    def pose(self, kind: str = "walk", t: float = 0.0, face: int = 1, flash: float = 0.0) -> list:
        lean = {"walk": -0.08, "wind": 0.24, "charge": -0.62, "stun": -0.3}[kind]
        lift = 0.03 * math.sin(t * 4) + {"wind": -0.05, "stun": -0.16}.get(kind, 0.0)
        shiver = 0.02 * math.sin(t * 70) if kind == "wind" else 0.0
        root = m3.rotate_y(-0.62 if face > 0 else math.pi + 0.62)
        body = m3.translate(shiver, 0.14 + lift, 0) @ m3.rotate_z(face * lean) @ root
        out = [(self.robe, self.shroud, body @ m3.translate(0, 1.06, 0)
                @ m3.rotate_z(-0.16 * (kind == "charge")), None),
               (self.mantle, self.cowl, body @ m3.translate(0, 1.16, 0), None),
               (self.hood, self.cowl, body @ m3.translate(0.03, 1.08, 0) @ m3.rotate_z(-0.16 - 0.3 * (kind == "stun")), None)]
        head = body @ m3.translate(0.1, 1.25, 0) @ m3.rotate_z(-0.3 * (kind == "stun"))
        out.append((self.void, self.black, head @ m3.translate(0.145, 0.01, 0) @ m3.scale(0.06, 0.18, 0.15), None))
        out.append((self.lip, self.cowl, head @ m3.translate(0.15, 0.015, 0) @ m3.rotate_z(0.1) @ m3.scale(1.0, 1.22, 1.0),
                    None))
        k = {"walk": 5.0, "wind": 9.0 + 4 * math.sin(t * 30), "charge": 9.0, "stun": 0.6}[kind]
        for z in (-0.062, 0.062):
            out.append((self.void, self.eye, head @ m3.translate(0.205, 0.025, z) @ m3.rotate_x(z * 5) @
                        m3.scale(0.02, 0.034, 0.05), lin(self.EYES[kind], k + 6 * flash)))
        for z in (0.24, -0.24):
            s = (body @ np.array([0.02, 1.0, z, 1]))[:3]
            reach = {"walk": (0.34, 0.66 + 0.04 * math.sin(t * 4 + z * 9), z * 1.25), "wind": (-0.1, 1.46, z * 1.9),
                     "charge": (0.6, 0.84, z * 1.1), "stun": (0.2, 0.52, z)}[kind]
            h = (body @ np.array([*reach, 1]))[:3]
            m = between(s, h)
            out.append((self.sleeve, self.cowl, m, None))
            out.append((self.claw, self.bone, m @ m3.translate(0, 0.42, 0), None))
        return out


class Poltergeist(Figure):
    """A lavender sheet with a mouth, and always something in its hands to throw."""

    def __init__(self, ctx=None, surf=None):
        super().__init__(ctx)
        self.dome = self.tube([(0.0, 0.33, 0.31), (0.16, 0.335, 0.31), (0.32, 0.29, 0.27), (0.43, 0.18, 0.17), (0.48, 0.03, 0.03)], 22)
        self.sheet = self.mk(drape((0.33, 0.31), (0.47, 0.42), 0.82, (0, math.tau), 7, 0.13, 12, 105, 1.1, 0.05))
        self.arm = self.tube([(0.0, 0.1, 0.1), (0.2, 0.075, 0.075), (0.36, 0.09, 0.09), (0.43, 0.05, 0.05)], 10)
        self.dot = self.ball(1.0, 14, 9)
        rim = dict(rim=(226, 196, 255), rim_strength=1.5, rim_power=1.8, roughness=0.9, emissive=(150, 110, 235),
                   casts_shadow=False)
        self.veil = Material("sheet", base_color=(186, 160, 240), alpha=0.8, alpha_mode="blend", emissive_strength=0.26,
                             single_layer=True,                             **rim)
        self.skin = Material("sheet_head", base_color=(196, 172, 244), emissive_strength=0.3, **rim)
        self.dark = Material("sheet_face", base_color=(34, 16, 60), roughness=0.5)
        self.hold = {}
        for k in range(3):
            self.hold[k] = {name: self.mk(d) for name, d in thrown(k).meshes().items()}
        self.things = {"cloth": Material("book", base_color=(170, 44, 56), roughness=0.6),
                       "wax": Material("pages", base_color=(244, 228, 194), roughness=0.8),
                       "bottle": Material("bottle", base_color=(60, 190, 140), roughness=0.12, emissive=(40, 160, 110),
                                          emissive_strength=0.3),
                       "brass": Material("candlestick", base_color=(226, 176, 90), metallic=0.8, roughness=0.3)}

    def item(self, kind: int, matrix) -> list:
        """A thrown thing at ``matrix``: 0 a book, 1 a bottle, 2 a candlestick."""
        return [(part, self.things[name], matrix, None) for name, part in self.hold[kind % 3].items()]

    def pose(self, kind: str = "float", t: float = 0.0, face: int = 1, flash: float = 0.0, thing: int = 0) -> list:
        root = m3.translate(0, 0.05 * math.sin(t * 3), 0) @ m3.rotate_z(face * (0.12 if kind == "wind" else -0.16 if
                                                                               kind == "throw" else 0.05 * math.sin(t * 2)))
        turn = root @ m3.rotate_y(-0.75 if face > 0 else math.pi + 0.75)
        out = [(self.dome, self.skin, turn @ m3.translate(0, 0.2, 0), (1 + flash,) * 3 + (1.0,)),
               (self.sheet, self.veil, turn @ m3.translate(0, 0.205, 0) @ m3.rotate_y(0.3 * math.sin(t * 1.6)), None)]
        gape = {"float": 0.045, "wind": 0.075, "throw": 0.12}[kind]
        for z in (-0.36, 0.36):
            out.append((self.dot, self.dark, turn @ m3.rotate_y(z) @ m3.translate(0.318, 0.42, 0)
                        @ m3.rotate_z(0.3) @ m3.scale(0.025, 0.095, 0.055), None))
        out.append((self.dot, self.dark, turn @ m3.translate(0.33, 0.2, 0) @ m3.scale(0.03, gape, 0.07), None))
        up = kind in ("wind", "throw")
        for z in (0.3, -0.3):
            s = (turn @ np.array([0.02, 0.16, z, 1]))[:3]
            if up:
                h = np.array([face * (0.12 if kind == "wind" else 0.62), 0.76 if kind == "wind" else 0.3, z * 1.1])
            else:
                h = (turn @ np.array([0.26, 0.02 + 0.06 * math.sin(t * 3 + z * 8), z * 1.9, 1]))[:3]
            out.append((self.arm, self.skin, between(s, h), None))
        if kind == "wind":
            out += self.item(thing, m3.translate(face * 0.15, 1.0 + 0.03 * math.sin(t * 12), 0) @ m3.rotate_z(t * 4))
        return out


class Bat(Figure):
    """A round, big-eared bat with leathery wings."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.body = self.ball(1.0, 16, 10)
        self.ear = self.tube([(0.0, 0.055, 0.02), (0.08, 0.045, 0.018), (0.17, 0.004, 0.004)], 6)
        self.foot = self.mk(mesh.merge([mesh.tube([(0, 0.022, 0.022), (0.09, 0.013, 0.013)], 5).transformed(
            between((0.0, -0.14, 0.0), (0.012, -0.23, 0.02), 0.09))] + [
            mesh.tube([(0, 0.013, 0.013), (0.045, 0.003, 0.003)], 5).transformed(
                between((0.012, -0.225, 0.02), (0.012 + dx, -0.262, 0.035), 0.045)) for dx in (-0.026, 0.0, 0.026)]))
        # each wing in two webs, built out along +x from its joint, with the finger bones that stretch it
        inner = [(0, 0.06, 0), (0.34, 0.12, 0), (0.33, -0.22, 0), (0.18, -0.13, 0), (0.0, -0.16, 0)]
        outer = [(0, 0.0, 0), (0.44, -0.1, 0), (0.32, -0.26, 0), (0.18, -0.24, 0), (0.09, -0.36, 0), (-0.01, -0.34, 0)]
        self.webs = []
        for pts, bones in ((inner, ((0, 1), (1, 2), (0, 3))), (outer, ((0, 1), (0, 2), (0, 4)))):
            p = np.array(pts, float)
            idx = [k for i in range(1, len(p) - 1) for k in (0, i + 1, i)]
            web = mesh.MeshData(p, np.tile(np.float32((0, 0, 1)), (len(p), 1)), p[:, :2], idx)
            rods = [mesh.tube([(0, 0.016, 0.016), (1, 0.008, 0.008)], 5).transformed(between(p[a], p[b], 1.0)) for a, b in bones]
            self.webs.append((self.mk(web), self.mk(mesh.merge(rods))))
        rim = dict(rim=(255, 120, 190), rim_strength=1.7, rim_power=1.7)
        self.fur = Material("bat_fur", base_color=(168, 96, 176), roughness=0.9, **rim)
        self.web = Material("bat_wing", base_color=(226, 96, 168), roughness=0.7, double_sided=True,
                            emissive=(230, 60, 140), emissive_strength=0.42)
        self.eye = Material("bat_eye", base_color=(0, 0, 0), emissive=(255, 90, 80), emissive_strength=7.0)
        self.fang = Material("fang", base_color=(250, 244, 230), roughness=0.4)

    def pose(self, t: float = 0.0, face: int = 1, beat: float = 11.0, flash: float = 0.0, dive: float = 0.0) -> list:
        # turned far enough towards us, and big enough, to fill its hit box at every point of the wing beat
        root = m3.rotate_z(-face * 0.5 * dive) @ m3.rotate_y(-0.78 * face) @ m3.scale(1.12)
        flap = math.sin(t * beat)
        out = [(self.body, self.fur, root @ m3.scale(0.17, 0.18, 0.17), (1 + 2 * flash,) * 3 + (1.0,))]
        for s in (-1, 1):
            out.append((self.ear, self.fur, root @ m3.translate(s * 0.075, 0.13, 0.02) @ m3.rotate_z(-s * 0.32), None))
            out.append((self.body, self.eye, root @ m3.translate(s * 0.06, 0.05, 0.155) @ m3.scale(0.032, 0.036, 0.02), None))
            out.append((self.foot, self.fur, root @ m3.translate(s * 0.06, 0.0, 0.0) @ m3.rotate_x(0.5 * dive), None))
            out.append((self.ear, self.fang, root @ m3.translate(s * 0.03, -0.03, 0.162) @ m3.rotate_z(math.pi) @ m3.scale(0.32),
                        None))
            joint = root @ m3.translate(s * 0.12, 0.05, -0.02) @ m3.scale(s, 1, 1) @ m3.rotate_z(0.7 * flap + 0.12)
            tip = joint @ m3.translate(0.34, 0.12, 0) @ m3.rotate_z(0.75 * math.sin(t * beat - 0.9) + 0.1)
            for m, (web, bones) in ((joint, self.webs[0]), (tip, self.webs[1])):
                out.append((web, self.web, m, None))
                out.append((bones, self.fur, m, None))
        return out


# ---------------------------------------------------------------------------- the bosses
class Boss(Figure):
    """The two rulers of the night, 5.4 m tall and floating: a porcelain face over a great robe that ends in smoke.

    The Mourning Duchess wears a widow's horned headdress set with burning candles; the Pale Regent a crown of ice
    that hangs in the air, a white mantle and a sceptre with the moon on it.
    """

    SPEC = {"duchess": dict(robe=(120, 34, 104), dark=(58, 20, 62), rim=(255, 120, 214), eye=(255, 90, 200)),
            "regent": dict(robe=(44, 66, 150), dark=(26, 36, 88), rim=(140, 200, 255), eye=(120, 206, 255))}

    def __init__(self, ctx=None, kind: str = "duchess", surf=None):
        super().__init__(ctx)
        self.kind = kind
        spec = self.SPEC[kind]
        hem = surf.card("hem") if surf is not None else None
        rim = dict(rim=spec["rim"], rim_strength=1.2, rim_power=2.4, roughness=0.75, casts_shadow=False)
        self.silk = Material("silk", base_color=spec["robe"], base_color_tex=hem, alpha_mode="blend", single_layer=True, **rim)
        self.velvet = Material("velvet", base_color=spec["robe"], double_sided=True, **rim)
        self.dark = Material("boss_dark", base_color=spec["dark"], double_sided=True, **rim)
        self.porcelain = Material("porcelain", base_color=(240, 232, 244), roughness=0.22, rim=spec["rim"], rim_strength=0.6,
                                  rim_power=2.4, emissive=(200, 190, 220), emissive_strength=0.12)
        self.void = Material("boss_void", base_color=(10, 4, 16), roughness=0.6)
        self.eye = Material("boss_eye", base_color=(0, 0, 0), emissive=spec["eye"], emissive_strength=9.0)
        self.gold = Material("boss_gold", base_color=(234, 190, 104), metallic=0.85, roughness=0.28)
        self.white = Material("mantle", base_color=(226, 230, 246), roughness=0.9, double_sided=True, **{
            "rim": spec["rim"], "rim_strength": 0.7, "casts_shadow": False})
        self.veil = Material("veil", base_color=spec["dark"], base_color_tex=hem, alpha=0.55, alpha_mode="blend", single_layer=True,
                             double_sided=True, rim=spec["rim"], rim_strength=0.8, rim_power=1.8, casts_shadow=False)
        self.flame = Material("boss_flame", base_color=(0, 0, 0), emissive=spec["eye"], emissive_strength=9.0)
        self.ice = Material("ice", base_color=(150, 196, 240), roughness=0.08, emissive=(120, 190, 255), emissive_strength=0.7,
                            rim=(200, 236, 255), rim_strength=1.6, rim_power=1.6)
        wide = kind == "duchess"
        self.robe = self.mk(drape((0.36, 0.42), (1.5, 1.4) if wide else (1.12, 1.05), 3.3, (0, math.tau), 11, 0.1, 22, 198,
                                  0.8 if wide else 1.1))
        self.over = self.mk(drape((0.4, 0.47), (1.12, 1.1) if wide else (0.9, 0.86), 1.7, (0.45, math.tau - 0.45), 9, 0.1, 14, 128,
                                  0.75, 0.1))
        self.bodice = self.tube([(0.0, 0.34, 0.4), (0.35, 0.3, 0.36), (0.75, 0.38, 0.5), (1.0, 0.34, 0.52), (1.14, 0.15, 0.2),
                                 (1.36, 0.1, 0.1)], 18)
        self.sash = self.tube([(-0.06, 0.375, 0.435), (0.06, 0.36, 0.42)], 20)
        self.ball_ = self.ball(1.0, 24, 16)
        self.mask = self.mk(self._mask())
        self.puff = self.tube([(0.0, 0.12, 0.12), (0.12, 0.27, 0.27), (0.34, 0.27, 0.27), (0.46, 0.13, 0.13)], 14)
        self.sleeve = self.tube([(0.0, 0.12, 0.12), (0.45, 0.13, 0.12), (0.8, 0.26, 0.16), (0.98, 0.36, 0.19)], 14)
        self.forearm = self.tube([(0.0, 0.055, 0.055), (0.62, 0.035, 0.035)], 8)
        fingers = [mesh.tube([(0, 0.034, 0.034), (0.2, 0.024, 0.024), (0.42, 0.004, 0.004)], 6).transformed(
            m3.rotate_z(a) @ m3.rotate_x(b)) for a, b in ((-0.62, 0.1), (-0.3, -0.12), (0.0, 0.08), (0.3, -0.1), (0.75, 0.2))]
        self.fingers = self.mk(mesh.merge([*fingers, mesh.sphere(0.075, 10, 8)]))
        if wide:
            # a stiff lace ruff, and a heart-shaped headdress with a horn either side
            self.ruff = self.mk(drape((0.16, 0.16), (0.66, 0.62), 0.16, (0, math.tau), 18, 0.12, 5, 108, 0.7, 0.06))
            horns = []
            for s in (-1, 1):
                rings = []
                for k in range(9):
                    u = k / 8
                    r = 0.27 * (1 - u) ** 0.8 + 0.015
                    rings.append([(x * 0.8, y, z + s * (0.12 + 0.62 * u ** 1.25)) for x, y, z in
                                  mesh.ring(r, r, 0.12 + 0.95 * u, 12)])
                horns.append(mesh.loft(rings))
            self.crown = self.mk(mesh.merge(horns))
            self.net = self.mk(mesh.torus(0.36, 0.05, 30, 8).transformed(m3.scale(0.95, 1.0, 1.0)))
            self.hair = self.mk(drape((0.3, 0.42), (0.75, 0.9), 2.5, (1.35, math.tau - 1.35), 9, 0.1, 10, 40, 0.8))
            self.wax = self.tube([(0, 0.035, 0.035), (0.2, 0.03, 0.03)], 8)
            self.fire = self.tube([(0, 0.01, 0.01), (0.05, 0.035, 0.035), (0.17, 0.003, 0.003)], 7)
        else:
            self.ruff = self.mk(drape((0.2, 0.24), (0.66, 0.92), 1.25, (0.5, math.tau - 0.5), 10, 0.1, 12, 72, 0.42, 0.05))
            self.beard = self.tube([(0.0, 0.2, 0.22), (0.16, 0.18, 0.2), (0.5, 0.12, 0.13), (0.9, 0.05, 0.05),
                                    (1.15, 0.004, 0.004)], 12)
            self.pads = self.tube([(0.0, 0.26, 0.26), (0.1, 0.3, 0.3), (0.2, 0.2, 0.2), (0.26, 0.02, 0.02)], 12)
            self.crown = self.tube([(-0.1, 0.02, 0.02), (0.04, 0.06, 0.05), (0.5, 0.045, 0.04), (0.74, 0.003, 0.003)], 6)
            self.net = self.mk(mesh.torus(0.33, 0.03, 30, 6))
            self.hair = self.mk(drape((0.3, 0.32), (0.4, 0.46), 0.95, (1.3, math.tau - 1.3), 8, 0.1, 7, 40, 0.8))
            self.staff = self.tube([(-1.5, 0.03, 0.03), (1.2, 0.035, 0.035), (1.24, 0.08, 0.08), (1.3, 0.03, 0.03)], 8)
            self.moon = self.mk(self._crescent())

    @staticmethod
    def _mask() -> mesh.MeshData:
        """A smooth oval face facing +x, its brow, cheeks and chin pressed into a sphere."""
        s = mesh.sphere(1.0, 40, 28)
        p = s.positions.copy()
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        front = np.clip(x, 0, 1)
        narrow = 1.0 - 0.3 * np.clip(-y, 0, 1) ** 1.5
        socket = sum(np.exp(-((y - 0.14) ** 2 / 0.035 + (z - c) ** 2 / 0.03)) for c in (-0.36, 0.36))
        nose = np.exp(-(z ** 2 / 0.012)) * np.clip(0.3 - np.abs(y + 0.08), 0, 1) * 0.42
        x = x * (1.0 - 0.16 * socket * front) + nose * front
        return mesh.MeshData(np.stack([x * 0.3, y * 0.4, z * 0.3 * narrow], 1), None, s.uvs, s.indices)

    @staticmethod
    def _crescent() -> mesh.MeshData:
        rings = []
        for k in range(17):
            a = math.radians(-140 + 280 * k / 16) + math.pi / 2
            r = 0.02 + 0.1 * math.sin(math.pi * k / 16)
            c = np.array([math.cos(a), math.sin(a), 0]) * 0.36
            rings.append([tuple(c + np.array([math.cos(a) * r * math.cos(b), math.sin(a) * r * math.cos(b), 0.6 * r * math.sin(b)]))
                          for b in np.linspace(0, math.tau, 9)[:-1]])
        return mesh.loft(rings)

    def pose(self, kind: str = "idle", t: float = 0.0, face: int = 1, wind: float = 0.0, flash: float = 0.0,
             lean: float = 1.0) -> list:
        """About the middle of its hit box (1.9 x 3.5 m). ``kind`` is idle, cast (arms out, ``wind`` 0..1 as a spell
        gathers) or dash: ``lean`` 0..1 over until it flies flat out, face first, its robe drawn in behind it."""
        out = []
        lean = lean if kind == "dash" else 0.0
        tilt = {"idle": 0.03 * math.sin(t * 1.1), "cast": 0.06 * wind, "dash": -1.38 * lean}[kind]
        lift = 0.07 * math.sin(t * 1.7) * (1 - lean)
        root = m3.translate(-1.15 * face * lean, lift, 0) @ m3.rotate_z(face * tilt) @ m3.rotate_y(
            -0.95 + 0.6 * lean if face > 0 else math.pi + 0.95 - 0.6 * lean)
        drawn = m3.scale(1 - 0.5 * lean, 1 + 0.12 * lean, 1 - 0.3 * lean)
        hot = (1 + 1.5 * flash,) * 3 + (1.0,)
        waist = root @ m3.translate(0, 0.62, 0)
        sway = m3.rotate_z(0.04 * math.sin(t * 1.4)) @ m3.rotate_y(0.12 * math.sin(t * 0.9))
        out.append((self.robe, self.silk, waist @ sway @ drawn, hot))
        out.append((self.over, self.dark, waist @ m3.translate(0, 0.02, 0) @ sway @ drawn, None))
        out.append((self.bodice, self.velvet, waist, hot))
        out.append((self.sash, self.gold, waist, None))
        neck = waist @ m3.translate(0, 1.2, 0)
        head = neck @ m3.translate(0.06, 0.52, 0) @ m3.rotate_z(-0.06 + 0.05 * math.sin(t * 1.3) + 0.85 * lean)
        out.append((self.mask, self.porcelain, head, hot))
        for z in (-0.108, 0.108):
            out.append((self.ball_, self.void, head @ m3.translate(0.225, 0.05, z) @ m3.rotate_y(-z * 2.4) @ m3.rotate_x(-z * 2.2)
                        @ m3.scale(0.03, 0.068, 0.066), None))
            out.append((self.ball_, self.eye, head @ m3.translate(0.25, 0.045, z * 0.98) @ m3.scale(0.014, 0.026, 0.024), None))
        gape = 0.028 + 0.07 * wind + (0.06 if kind == "dash" else 0.0)
        out.append((self.ball_, self.void, head @ m3.translate(0.243, -0.2, 0) @ m3.scale(0.03, gape, 0.045), None))
        if self.kind == "duchess":
            out.append((self.ruff, self.white, neck @ m3.translate(0, 0.17, 0) @ m3.rotate_z(-0.1), None))
            top = head @ m3.translate(-0.06, 0.14, 0)
            out.append((self.net, self.gold, top @ m3.rotate_z(0.32), None))
            out.append((self.crown, self.dark, top @ m3.rotate_z(0.12), None))
            out.append((self.hair, self.veil, top @ m3.translate(-0.05, 0.3, 0) @ m3.rotate_z(-0.1 + 0.05 * math.sin(t * 1.2)), None))
            for z in (-0.74, -0.46, -0.2, 0.2, 0.46, 0.74):
                y = 0.36 + 0.92 * (abs(z) / 0.74) ** 0.8 * 0.78 + 0.02
                at = top @ m3.rotate_z(0.12) @ m3.translate(0.03, y, z)
                out.append((self.wax, self.porcelain, at, None))
                out.append((self.fire, self.flame, at @ m3.translate(0, 0.2, 0)
                            @ m3.scale(1.0, 1.0 + 0.2 * math.sin(t * 13 + z * 20), 1.0), None))
        else:
            out.append((self.ruff, self.white, neck @ m3.translate(0, 0.1, 0), None))
            out.append((self.beard, self.white, head @ m3.translate(0.1, -0.24, 0) @ m3.rotate_z(math.pi + 0.12
                        + 0.05 * math.sin(t * 1.5)), None))
            for s in (-1, 1):
                out.append((self.pads, self.gold, waist @ m3.translate(0, 0.96, 0.6 * s) @ m3.rotate_x(0.5 * s), None))
            out.append((self.hair, self.white, head @ m3.translate(-0.02, 0.22, 0) @ m3.rotate_z(-0.06), None))
            top = head @ m3.translate(-0.02, 0.36 + 0.03 * math.sin(t * 1.9), 0) @ m3.rotate_z(0.1)
            out.append((self.net, self.gold, top, None))
            for k in range(8):
                a = k * math.tau / 8 + t * 0.25
                h = 0.85 + 0.45 * (k % 2)
                out.append((self.crown, self.ice, top @ m3.rotate_y(a) @ m3.translate(0.33, 0.08, 0) @ m3.rotate_z(-0.16)
                            @ m3.scale(1.0, h, 1.0), None))
        # arms: long, thin, ending in too much hand
        held = 1 if face > 0 else -1
        for s in (1, -1):
            sh = (waist @ np.array([0.0, 0.98, 0.46 * s, 1]))[:3]
            if kind == "dash":
                reach = (0.95, 0.75, 0.55 * s)
            else:
                spread = 1.0 + 0.45 * wind
                reach = (0.45 + 0.2 * wind, 0.35 + 1.15 * wind + 0.06 * math.sin(t * 1.6 + s), 1.12 * spread * s)
                if self.kind == "regent" and s == held:                   # the sceptre, held well clear of the face
                    reach = (0.5, 0.55 + 0.35 * wind, 1.5 * s)
            hand = (waist @ np.array([*reach, 1]))[:3]
            elbow = limb(sh, hand, 0.85, 0.95, (0.0, -1.0, 0.25 * s))
            out.append((self.puff, self.velvet, between(sh, elbow), None))
            out.append((self.sleeve, self.dark if self.kind == "duchess" else self.velvet, between(sh, elbow), None))
            out.append((self.forearm, self.porcelain, between(elbow, hand), None))
            grip = between(elbow, hand) @ m3.translate(0, 0.6, 0)
            out.append((self.fingers, self.porcelain, grip, None))
            if self.kind == "regent" and s == held:
                pole = m3.translate(*hand) @ m3.rotate_z(0.08 + 0.16 * wind + face * 1.45 * lean) @ m3.translate(0, 0.6 * lean, 0)
                out.append((self.staff, self.gold, pole, None))
                out.append((self.moon, self.ice, pole @ m3.translate(0, 1.66, 0), None))
        return out


# ---------------------------------------------------------------------------- everything together
def _hoop(sides: int = 48, thin: float = 0.24) -> mesh.MeshData:
    """A flat ring of radius 1 facing the camera, across the streak texture: bright along its middle, soft both ways."""
    a = np.linspace(0.0, math.tau, sides + 1)
    edge = np.stack([np.cos(a), np.sin(a), np.zeros(sides + 1)], axis=1)
    k = np.arange(sides)
    idx = np.stack([2 * k, 2 * k + 1, 2 * k + 2, 2 * k + 2, 2 * k + 1, 2 * k + 3], axis=1).reshape(-1)
    points = np.stack([edge * (1.0 - thin), edge], axis=1).reshape(-1, 3)
    return mesh.MeshData(points, np.tile(np.float32((0, 0, 1)), (len(points), 1)),
                         np.tile(np.float32(((0.0, 0.5), (1.0, 0.5))), (sides + 1, 1)), idx)


class Cast:
    """Every figure, plus the light they throw: bolts, beams and orbs."""

    def __init__(self, ctx=None, surf=None):
        self.hunter = Hunter(ctx, surf)
        self.wisp = Wisp(ctx)
        self.shade = Shade(ctx, surf)
        self.poltergeist = Poltergeist(ctx, surf)
        self.bat = Bat(ctx)
        self.bosses = {k: Boss(ctx, k, surf) for k in Boss.SPEC}
        self.light = Figure(ctx)
        self.card = self.light.mk(mesh.plane(2.0, 2.0, 1, uv_scale=0.5).transformed(m3.rotate_x(math.pi / 2)))
        self.ball = self.light.ball(1.0, 16, 10)
        self.bar = self.light.tube([(0.0, 1.0, 1.0), (1.0, 1.0, 1.0)], 14)
        self.spark = self.light.mk(mote_data())
        self.heart_ = self.light.mk(heart_data())
        self.ruby = Material("heart", base_color=(226, 40, 66), roughness=0.12, emissive=(255, 40, 70), emissive_strength=0.5,
                             rim=(255, 170, 170), rim_strength=0.9, rim_power=2.0)
        self.hot = Material("bolt", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=1.0)
        self.shell = Material("orb", base_color=(90, 10, 70), emissive=(255, 70, 200), emissive_strength=0.8, alpha=0.4,
                              alpha_mode="blend", rim=(255, 150, 236), rim_strength=2.6, rim_power=1.6, casts_shadow=False)
        soft = dict(base_color=(0, 0, 0), emissive=(255, 255, 255), alpha_mode="add", roughness=1.0, double_sided=True,
                    fog=0.0)
        self.soft = Material("glow", base_color_tex=surf.card("halo") if surf is not None else None, **soft)
        self.streak = Material("beam", base_color_tex=surf.card("streak") if surf is not None else None, **soft)
        self.pour = Material("pour", **{**soft, "double_sided": False})
        # what the effects are made of (effects3d): smoke, solid bits, and a flat hoop of light
        self.haze = Material("haze", base_color=(255, 255, 255), base_color_tex=surf.card("puff") if surf is not None else None,
                             alpha_mode="blend", roughness=1.0, double_sided=True, emissive=(255, 255, 255),
                             emissive_strength=0.2, casts_shadow=False)
        self.chip = Material("chip", base_color=(255, 255, 255), roughness=0.7, casts_shadow=False)
        self.band = Material("band", base_color_tex=surf.card("streak") if surf is not None else None, **soft)
        self.hoop = self.light.mk(_hoop())
        self.block = self.light.mk(mesh.box(1.0, 1.0, 1.0))
        self.sign = self.light.mk(mesh.merge([mesh.tube([(0.17, 0.025, 0.025), (0.52, 0.08, 0.08)], 8),
                                              mesh.sphere(0.062, 10, 6).transformed(m3.translate(0, 0.06, 0))]))

    def halo(self, x: float, y: float, r: float, colour, k: float = 0.5, z: float = -0.3) -> list:
        """The glow a spectre or a light throws round itself."""
        return [(self.card, self.soft, m3.translate(x, y, z) @ m3.scale(r, r, 1), lin(colour, k))]

    def mote(self, x: float, y: float, t: float = 0.0) -> list:
        """A mote of light, turning and bobbing."""
        at = m3.translate(x, y + 0.05 * math.sin(t * 3 + x), 0)
        return [(self.spark, self.hot, at @ m3.rotate_y(t * 2.4 + x), lin((255, 206, 110), 3.2)),
                (self.card, self.soft, at @ m3.scale(0.42, 0.42, 1), lin((255, 170, 70), 0.42))]

    def heart(self, x: float, y: float, t: float = 0.0) -> list:
        """A heart to heal by, beating."""
        beat = 1.0 + 0.09 * max(0.0, math.sin(t * 5)) ** 3
        at = m3.translate(x, y + 0.04 * math.sin(t * 2), 0)
        return [(self.heart_, self.ruby, at @ m3.rotate_y(0.5 * math.sin(t * 1.4)) @ m3.scale(beat), None),
                (self.card, self.soft, at @ m3.scale(0.75, 0.75, 1), lin((255, 60, 90), 0.35))]

    def bolt(self, x: float, y: float, angle: float, z: float = 0.24) -> list:
        """A lantern bolt in flight: a white-hot dart in an amber sheath."""
        at = m3.translate(x, y, z) @ m3.rotate_z(angle)
        return [(self.ball, self.hot, at @ m3.scale(0.2, 0.06, 0.06), lin((255, 240, 200), 9.0)),
                (self.card, self.soft, at @ m3.translate(-0.16, 0, 0) @ m3.scale(0.75, 0.3, 1), lin((255, 170, 70), 3.0)),
                (self.card, self.soft, at @ m3.scale(1.1, 1.1, 1), lin((255, 170, 80), 0.5))]

    def beam(self, a, b, k: float = 1.0) -> list:
        """The charged beam from ``a`` to ``b``, fading as ``k`` falls to 0."""
        lie = between(a, b, 1.0)
        w = 0.16 + 0.34 * k
        return [(self.bar, self.hot, lie @ m3.scale(0.015 + 0.045 * k, 1, 0.015 + 0.045 * k), lin((240, 246, 255), 9.0 * k + 0.5)),
                (self.card, self.streak, lie @ m3.translate(0, 0.5, 0) @ m3.scale(w, 0.5, 1), lin((120, 196, 255), 2.2 * k))]

    def orb(self, x: float, y: float, r: float = 9 / M, z: float = 0.0) -> list:
        """A boss's orb, at the size that hurts."""
        at = m3.translate(x, y, z)
        return [(self.ball, self.hot, at @ m3.scale(r * 0.6), lin((255, 236, 255), 8.0)),
                (self.ball, self.shell, at @ m3.scale(r), None),
                (self.card, self.soft, at @ m3.scale(r * 3.4, r * 3.4, 1), lin((255, 90, 220), 1.2))]

    # ---- warnings, each showing where the danger will be
    def alarm(self, x: float, y: float, k: float) -> list:
        """The mark over a shade about to charge, ``k`` (0..1) as bright."""
        return [(self.sign, self.hot, m3.translate(x, y, 0.3), lin((255, 205, 80), 1.5 + 5.0 * k)),
                (self.card, self.soft, m3.translate(x, y + 0.25, 0.2) @ m3.scale(0.6), lin((255, 170, 60), 0.5 * k))]

    def lane(self, x: float, y: float, reach: float, k: float) -> list:
        """Dashes along the ground from ``x`` as far as a charge will go (``reach`` metres, + to the right), running
        out as ``k`` goes from 0 to 1."""
        n = 8
        out = []
        for i in range(n):
            lit = max(0.0, min(1.0, k * n * 1.4 - i))
            if lit > 0:
                at = m3.translate(x + reach * (i + 0.6) / n, y + 0.14, 0.3)              # clear of the grass
                out.append((self.block, self.hot, at @ m3.scale(abs(reach) / n * 0.55, 0.055, 0.055), lin((255, 88, 52), 7.0 * lit)))
        return out

    def sweep(self, x0: float, x1: float, y: float, way: int, t: float, k: float) -> list:
        """The stretch of floor a boss is about to cross, with arrows running the way it will go."""
        out = [(self.block, self.pour, m3.translate((x0 + x1) / 2, y + 0.02, 0.0) @ m3.scale(x1 - x0, 0.02, 1.5),
                lin((255, 90, 70), 1.2 * k))]
        n = max(2, round((x1 - x0) / 3))
        for i in range(n):
            u = ((i + t * 1.6 * way) / n) % 1.0
            x = x0 + (x1 - x0) * u
            edge = min(1.0, 8.0 * min(u, 1.0 - u))
            for s in (-1, 1):
                at = m3.translate(x - way * 0.2, y + 0.34 + s * 0.2, 0.3) @ m3.rotate_z(-way * s * 0.8)
                out.append((self.block, self.hot, at @ m3.scale(0.6, 0.075, 0.075), lin((255, 120, 70), 6.0 * k * edge)))
        return out

    def omen(self, x: float, y0: float, y1: float, half: float, k: float) -> list:
        """Where a pillar of light will fall: a thread from above, and its footprint filling as ``k`` goes to 1."""
        disc = max(0.08, half * k)
        return [(self.bar, self.hot, m3.translate(x, y0, 0) @ m3.scale(0.018, y1 - y0, 0.018), lin((255, 210, 120), 1.6 + 2.0 * k)),
                (self.bar, self.hot, m3.translate(x, y0 + 0.01, 0) @ m3.scale(disc, 0.03, disc), lin((255, 180, 90), 3.0)),
                (self.bar, self.pour, m3.translate(x, y0 + 0.01, 0) @ m3.scale(half, 0.04, half), lin((255, 170, 80), 0.6))]

    def pillar(self, x: float, y0: float, y1: float, half: float, k: float) -> list:
        """The pillar itself, as wide as it hurts for as long as it hurts (``k`` = 1), then thinning to nothing."""
        h = y1 - y0
        wide = half * min(1.0, k * 1.4)
        return [(self.bar, self.pour, m3.translate(x, y0, 0) @ m3.scale(wide, h, wide), lin((255, 190, 96), 0.85 * k)),
                (self.bar, self.hot, m3.translate(x, y0, 0) @ m3.scale(wide * 0.36, h, wide * 0.36), lin((255, 236, 190), 2.6 * k)),
                (self.card, self.streak, m3.translate(x, y0 + h / 2, 0.6) @ m3.scale(wide * 1.5, h / 2, 1), lin((255, 180, 90), 0.35 * k)),
                (self.card, self.soft, m3.translate(x, y0 + 0.2, 0.7) @ m3.scale(1.5 * k), lin((255, 190, 100), 0.45 * k))]

    def meshes(self) -> list:
        """Every mesh, to send up ahead of time."""
        figures = (self.hunter, self.wisp, self.shade, self.poltergeist, self.bat, *self.bosses.values(), self.light)
        return [part for f in figures for part in f.pieces]

    def release(self) -> None:
        for f in (self.hunter, self.wisp, self.shade, self.poltergeist, self.bat, *self.bosses.values(), self.light):
            f.release()

"""Who else is in the gardens: butterflies that sit on the hedges until the marble comes, birds that cross underneath,
and whatever is in the air (blossom, leaves, snow, and by night the paper lanterns that rise from the town).

Nothing here is in the way or means anything. Butterflies are pale or dull, since every bright colour on the lawn says
something; the petals and leaves that come down are those that lie about already; and nothing shines but the paper
lanterns, which stay outside the garden. ``Beasts`` holds the pieces, ``Life`` says who is about and where. It has its
own random numbers, keeps away with reduced motion, and thins out with the Particles setting.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.tween import approach
from ...engine import math3d as m3
from ...engine import mesh
from ...engine.figure import Figure
from ...engine.fx3d import Pool, card_matrices, tumble
from ...engine.material import Material, srgb_to_linear
from . import ground3d as gd

# how many butterflies (or moths) a garden has, and their colours
WINGS = {"meadow": (4, ((255, 252, 240), (214, 208, 255))), "dusk": (3, ((250, 240, 226), (206, 178, 240))), "orchard": (3, ((250, 236, 214), (140, 96, 80))),
         "lantern": (3, ((206, 210, 226), (176, 170, 190))), "aurora": (0, ())}
# what is in the air: colours, how many a second, how large, from how high, how fast it falls and how far the wind carries it
AIR = {"meadow": (((255, 255, 252),), 0.5, 0.035, (0.4, 1.6), 0.02, 0.7), "dusk": (((182, 122, 244), (222, 178, 255)), 1.0, 0.055, (0.5, 1.4), 0.12, 0.9),
       "orchard": (((206, 104, 40), (178, 60, 36), (226, 168, 66)), 1.6, 0.115, (2.4, 4.0), 0.5, 0.6), "lantern": ((), 0.0, 0.0, (0, 0), 0.0, 0.0),
       "aurora": (((236, 242, 255),), 9.0, 0.036, (2.0, 4.0), 0.42, 0.35)}
# who crosses underneath, by what is heard: colour, wings (span in metres and beats a second), speed and how many
FLOCKS = {"mt_swift": ((44, 48, 66), 0.9, 7.0, 13.0, (4, 7)), "mt_gull": ((250, 244, 240), 1.5, 2.4, 6.5, (3, 5)), "mt_geese": ((226, 216, 204), 1.9, 3.0, 7.0, (6, 9))}
UNDER = 44.0                    # how far from the camera they fly: over the clouds, under the garden
SPAN = 17.0                     # how far before the middle of the picture they start, and how far after it they are gone
SHY = 1.15                      # how near the marble may come to a butterfly


def lin(c, k: float = 1.0) -> tuple:
    return tuple(srgb_to_linear(v) * k for v in c[:3])


def sheet(points, triangles) -> mesh.MeshData:
    """A thin flat thing (a wing) from its corners."""
    p = np.asarray(points, np.float32)
    tri = np.asarray(triangles).reshape(-1)
    return mesh.MeshData(p[tri], None, p[tri][:, [0, 2]] * 4.0, np.arange(len(tri)))


def lobe(turn: float, length: float, wide: float, lift: float, steps: int = 9) -> tuple:
    """A butterfly's wing (the right one): a rounded lobe ``turn`` radians from straight across, broadest near its end.
    Its pale middle, and the dark band round it."""
    t = np.linspace(0.0, 1.0, steps)
    w = wide * np.sin(np.pi * t ** 1.7) ** 0.75
    rim = np.concatenate([np.stack([length * t, -w], 1), np.stack([length * t, w], 1)[-2:0:-1]])
    middle = np.array([length * 0.52, 0.0])
    c, s = math.cos(turn), math.sin(turn)
    at = lambda p: [(0.03 + x * c + z * s, lift, -x * s + z * c) for x, z in p]  # noqa: E731
    inner, n = middle + (rim - middle) * (0.8, 0.72), len(rim)
    inner[0] = rim[0]
    k = np.arange(n)
    j = (k + 1) % n
    pale = sheet(at([middle, *inner]), np.stack([np.zeros(n, int), k + 1, j + 1], 1))
    band = sheet(at([*inner, *rim]), np.concatenate([np.stack([k, k + n, j + n], 1), np.stack([k, j + n, j], 1)]))
    return pale, band


class Beasts(Figure):
    """The pieces. Everyone looks along -z, with the right wing along +x. A butterfly is 1 across, and so is a bird."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.wing = Material("wing", roughness=0.8, double_sided=True, translucency=0.35)
        self.body = Material("body", base_color=(70, 60, 58), roughness=0.9)
        self.down = Material("feathers", roughness=0.85, double_sided=True, casts_shadow=False)
        self.leaf = Material("adrift", roughness=0.8, double_sided=True, translucency=0.4)
        (fore, edge), (hind, hem) = lobe(0.62, 0.62, 0.17, 0.0), lobe(-0.72, 0.44, 0.15, -0.006)
        wing = mesh.merge([fore.shaded(1.0), edge.shaded(0.16), hind.shaded(0.9), hem.shaded(0.16)])
        self.wings = [self.mk(wing), self.mk(wing.transformed(m3.scale(-1, 1, 1)))]
        self.trunk = self.mk(mesh.tube([(-0.26, 0.012, 0.012), (-0.12, 0.045, 0.045), (0.06, 0.05, 0.05), (0.24, 0.015, 0.015)], 6).transformed(m3.rotate_x(math.pi / 2)))
        # a bird from above: a body with a tail, and swept wings that beat from the shoulder
        self.bird = self.mk(sheet([(0, 0, -0.3), (0.05, 0, -0.18), (0.055, 0, 0.05), (0.02, 0, 0.2), (0.06, 0, 0.32), (-0.06, 0, 0.32), (-0.02, 0, 0.2), (-0.055, 0, 0.05), (-0.05, 0, -0.18)],
                                  [(0, 1, 8), (1, 2, 8), (2, 7, 8), (2, 3, 7), (3, 6, 7), (3, 4, 5), (3, 5, 6)]))
        plume = [(0.03, 0, -0.14), (0.24, 0, -0.17), (0.5, 0, 0.02), (0.24, 0, -0.03), (0.03, 0, 0.06)]
        self.plumes = [self.mk(sheet([(x * s, y, z) for x, y, z in plume], [(0, 1, 4), (1, 3, 4), (1, 2, 3)])) for s in (1, -1)]
        # a small thing adrift: a petal, a leaf, a flake
        self.scrap = self.mk(sheet([(0, 0.0, -0.5), (0.24, 0.07, -0.16), (0.2, 0.08, 0.2), (0, 0.0, 0.46), (-0.2, 0.08, 0.2), (-0.24, 0.07, -0.16)], [(0, 1, 5), (1, 2, 5), (2, 4, 5), (2, 3, 4)]))


def perches(plot) -> np.ndarray:
    """Where a butterfly may sit: on the hedges, on the wall round the board and on the clipped balls at its corners."""
    c, plan = plot.course, plot.plan
    w, h = plan.W / 2 + gd.KERB / 2, plan.H / 2 + gd.KERB / 2
    out = [(plan.at(q)[0], gd.HEDGE_H + 0.05, plan.at(q)[1]) for q in sorted(c.walls)]
    for k in np.linspace(-0.9, 0.9, 7):
        out += [(k * w, gd.KERB_H + 0.03, -h), (-w, gd.KERB_H + 0.03, k * h), (w, gd.KERB_H + 0.03, k * h)]
    return np.array([*out, (-w - 0.03, gd.KERB_H + 0.68, -h - 0.03), (w + 0.03, gd.KERB_H + 0.68, -h - 0.03)])


class Life:
    """Who is about, in one garden after another."""

    ROOM = 160

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density                              # the player's Particles setting
        self.rng = np.random.default_rng(seed)
        self.air = Pool(self.ROOM, drag=0.0)
        self.turn = self.rng.uniform(0, math.tau, (self.ROOM, 3))
        self.spin = self.rng.uniform(-1.8, 1.8, (self.ROOM, 3))
        self.lights = self.rng.uniform(0.0, 1.0, (16, 4))   # paper lanterns over the lake: across, up, how far off, how it sways
        self.t = 0.0
        self.clear(None)

    def clear(self, plot) -> None:
        """Another garden: nobody has come along."""
        self.air.clear()
        self.flock: list = []                               # [how far along, how far out, beat, kind, which side (-1, 1), up or down (1, -1)]
        self.owed = 0.0
        self.plot = plot
        self.folk: list = []
        if plot is None:
            return
        self.key = plot.look.key
        self.perches = perches(plot)
        n, colours = WINGS[self.key]
        for i in range(n):
            at = self.perches[int(self.rng.integers(len(self.perches)))].copy()
            self.folk.append({"at": at, "goal": at, "rest": float(self.rng.uniform(1.0, 6.0)), "yaw": float(self.rng.uniform(0, math.tau)), "flap": float(self.rng.uniform(0, 6)),
                              "tint": (*lin(colours[i % len(colours)]), 1.0), "scared": 0.0, "size": float(self.rng.uniform(0.4, 0.5))})
        if AIR[self.key][1] and self.density:               # the air was never empty
            for _ in range(int(6 * AIR[self.key][1] * self.density)):
                self._adrift(float(self.rng.uniform(0.0, 1.0)))

    # ------------------------------------------------------------------ who comes
    def passing(self, what: str) -> None:
        """Birds were heard: here they are."""
        if what not in FLOCKS or self.flock or self.plot is None:
            return
        rng = self.rng
        n = int(rng.integers(*FLOCKS[what][4]))
        side = 1.0 if rng.random() < 0.5 else -1.0
        up = 1.0 if rng.random() < 0.5 else -1.0
        for i in range(n):
            row = (i + 1) // 2
            across = (row if i % 2 else -row) * 1.5 + float(rng.uniform(-0.3, 0.3)) if what == "mt_geese" else float(rng.uniform(-1.8, 2.6))
            back = row * 1.4 if what == "mt_geese" else float(rng.uniform(0, 7.0))
            self.flock.append([-back, across, float(rng.uniform(0, math.tau)), what, side, up])

    def _adrift(self, late: float = 0.0) -> None:
        """One more petal, leaf or flake; ``late``: how much of its way it has already come."""
        colours, _many, size, (low, high), falls, wind = AIR[self.key]
        rng, plan = self.rng, self.plot.plan
        w, h = plan.W / 2 + 1.0, plan.H / 2 + 1.0
        y = float(rng.uniform(low, high))
        life = float(rng.uniform(4.5, 7.5)) if falls < 0.1 else y / falls + 1.2
        at = (float(rng.uniform(-w, w)) - wind * 2.0 * (1.0 - late), y - falls * life * late, float(rng.uniform(-h, h)))
        colour = colours[int(rng.integers(len(colours)))]
        self.air.spawn(at, (wind * float(rng.uniform(0.7, 1.3)), -falls, float(rng.uniform(-0.14, 0.14))), life * (1.0 - 0.9 * late), size * float(rng.uniform(0.75, 1.25)), (*lin(colour), 1.0), 0.05)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, marble=None, calm: bool = False) -> None:
        """``marble``: where it rolls (x, z in the garden's own frame), if it does."""
        if calm or self.plot is None:
            self.air.clear()
            self.flock = []
            return
        self.t += dt
        for b in self.folk:
            self._flutter(b, dt, marble)
        for it in self.flock:
            it[0] += FLOCKS[it[3]][3] * dt
        self.flock = [it for it in self.flock if it[0] < 2.0 * SPAN]
        self.owed += AIR[self.key][1] * self.density * dt
        while self.owed >= 1.0:
            self.owed -= 1.0
            self._adrift()
        flying = self.air.pos[:, 1] > 0.055
        self.air.vel[flying, 0] += np.sin(self.t * 1.7 + self.turn[flying, 0]) * 0.5 * dt
        self.air.vel[~flying] = 0.0                          # what has landed lies there
        self.air.update(dt)
        self.turn[flying] += self.spin[flying] * dt
        self.lights[:, 1] = (self.lights[:, 1] + dt * 0.018 * (0.7 + 0.6 * self.lights[:, 3])) % 1.0

    def _flutter(self, b: dict, dt: float, marble) -> None:
        """A butterfly: it sits, opening and closing its wings, until it has had enough or the marble comes by."""
        rng = self.rng
        near = marble is not None and math.hypot(b["at"][0] - marble[0], b["at"][2] - marble[1]) < SHY
        if near and b["scared"] <= 0.0:
            b["scared"], b["rest"] = 1.4, 0.0
            b["goal"] = max((self.perches[int(k)] for k in rng.integers(len(self.perches), size=5)), key=lambda p: math.hypot(p[0] - marble[0], p[2] - marble[1])).copy()
        b["scared"] = max(0.0, b["scared"] - dt)
        if b["rest"] > 0.0:
            b["rest"] -= dt
            b["flap"] += dt * 1.6
            if b["rest"] <= 0.0:
                b["goal"] = self.perches[int(rng.integers(len(self.perches)))].copy()
            return
        way = b["goal"] - b["at"]
        far = float(np.linalg.norm(way))
        fast = 2.4 if b["scared"] > 0 else 1.1
        b["flap"] += dt * (34.0 if b["scared"] > 0 else 22.0)
        if far < 0.06:
            b["at"], b["rest"] = b["goal"].copy(), float(rng.uniform(4.0, 11.0))
            return
        k = min(1.0, far / 0.8)                              # the nearer, the less it dithers
        side = math.sin(self.t * 3.1 + b["size"] * 90.0) * 0.9 * k
        dx, dz = way[0] / far, way[2] / far
        step = np.array([dx - dz * side, way[1] / far + (1.1 * k * (1.0 if b["at"][1] < 0.75 + 0.5 * k else -0.25)) + 0.5 * k * math.sin(b["flap"] * 0.5), dz + dx * side])
        b["at"] = b["at"] + step * min(fast * dt, far)
        turn = (math.atan2(-step[0], -step[2]) - b["yaw"] + math.pi) % math.tau - math.pi
        b["yaw"] += approach(0.0, turn, 7.0 * dt)

    # ------------------------------------------------------------------ drawing
    def draw(self, r, beasts: Beasts, card, spark, camera, board) -> None:
        """``card`` and ``spark``: the effects' speck of light, for the lanterns far away."""
        board = np.asarray(board, np.float64)
        for b in self.folk:
            sitting = b["rest"] > 0.0
            open_ = 0.62 - 0.5 * math.sin(b["flap"]) if sitting else 0.25 + 0.95 * math.sin(b["flap"])
            m = board @ m3.translate(*b["at"]) @ m3.rotate_y(b["yaw"]) @ m3.rotate_x(0.0 if sitting else 0.25) @ m3.scale(b["size"])
            r.draw(beasts.trunk, beasts.body, m)
            for wing, s in zip(beasts.wings, (1, -1), strict=True):
                r.draw(wing, beasts.wing, m @ m3.rotate_z(s * open_), tint=b["tint"])
        idx = self.air.alive
        if len(idx):
            k = np.clip(self.air.fade(idx) * 5.0, 0, 1) * np.clip((1.0 - self.air.fade(idx)) * 8.0, 0, 1) * self.air.scale[idx]
            at = tumble(self.air.pos[idx], self.turn[idx])
            at[:, :3, :3] *= k[:, None, None]
            r.draw_instanced(beasts.scrap, beasts.leaf, board @ at, self.air.color[idx])
        if self.flock:
            self._birds(r, beasts, camera)
        if self.plot is not None and self.plot.look.lanterns:
            self._lanterns(r, card, spark, camera)

    @staticmethod
    def _sky(camera, far: float) -> tuple:
        """A sheet of air ``far`` from the camera, square to it: its middle, its axes and half its height."""
        turn = np.asarray(camera.view(), np.float64)[:3, :3]
        eye = np.asarray(camera.position, np.float64)
        return eye - turn[2] * far, turn[0], turn[1], turn[2], math.tan(math.radians(camera.fov / 2)) * far

    def _birds(self, r, beasts, camera) -> None:
        mid, right, up, back, high = self._sky(camera, UNDER)
        for along, across, beat, kind, side, rises in self.flock:           # along the side of the garden, where it doesn't hide them
            colour, span, beats, _fast, _n = FLOCKS[kind]
            way = (up - right * side * 0.4) * rises
            way /= np.linalg.norm(way)
            wide = np.cross(way, back)
            p = mid + way * (along - SPAN) + right * side * (1.38 * high + across)
            m = np.identity(4)
            m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = wide, back, -way, p
            m = m @ m3.scale(span)
            tint = (*lin(colour), 1.0)
            r.draw(beasts.bird, beasts.down, m, tint=tint)
            a = self.t * beats * math.tau + beat
            glide = 0.3 if math.sin(self.t * 0.9 + beat) > 0.2 else 1.0        # they rest their wings between
            for wing, s in zip(beasts.plumes, (1, -1), strict=True):
                r.draw(wing, beasts.down, m @ m3.rotate_z(s * (0.12 + 0.62 * glide * math.sin(a))), tint=tint)

    def _lanterns(self, r, card, spark, camera) -> None:
        """Paper lanterns, let go over the lake: they come up from the town on both sides of the garden, sway, and go
        out before they are near."""
        far = 64.0 - 14.0 * self.lights[:, 1]
        turn = np.asarray(camera.view(), np.float64)[:3, :3]
        eye = np.asarray(camera.position, np.float64)
        high = np.tan(math.radians(camera.fov / 2)) * far
        side = np.where(np.arange(len(far)) % 2, 1.0, -1.0)
        x = side * (1.86 - 0.62 * self.lights[:, 0] ** 1.5) * high + 0.5 * np.sin(self.t * 0.3 + self.lights[:, 3] * 9.0)
        y = (self.lights[:, 1] * 1.5 - 0.95 + 0.5 * (self.lights[:, 2] - 0.5)) * high
        at = eye - turn[2] * far[:, None] + turn[0] * x[:, None] + turn[1] * y[:, None]
        k = np.clip(self.lights[:, 1] * 6.0, 0, 1) * np.clip((1.0 - self.lights[:, 1]) * 4.0, 0, 1)
        flick = 0.9 + 0.1 * np.sin(self.t * 6.0 + self.lights[:, 3] * 30.0)
        size = 0.4 + 0.24 * self.lights[:, 2]
        tints = np.ones((len(at), 4), np.float32)
        tints[:, :3] = np.array(lin((255, 150, 74), 2.2)) * (k * flick)[:, None]
        r.draw_instanced(card, spark, card_matrices(at, size, turn[0], turn[1], turn[2], np.zeros(3)), tints)

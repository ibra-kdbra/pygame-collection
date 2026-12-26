"""The small living world of each game that is in 3D: its own models, playing a short round of it over and over.

It stands on a disc of radius 1."""

from __future__ import annotations

import math
from functools import cache

import numpy as np

from ..engine import math3d as m3
from ..engine import mesh
from ..engine.bake import Baked
from ..engine.material import Material
from ..engine.renderer3d import PointLight
from ..engine.textures import Later
from .brand import _card, lettering


@cache
def _brick(w: float, h: float, d: float, r: float) -> mesh.MeshData:
    """A box with every edge and corner round."""
    half = np.array([w, h, d]) / 2
    r = min(r, *half)
    side = np.array([(s, q) for s, some in ((-1, (-1, -0.6, -0.25, 0)), (1, (0, 0.25, 0.6, 1))) for q in some], np.float64)
    n, pos, nor, idx = len(side), [], [], []
    for axis in range(3):
        a, b = (axis + 1) % 3, (axis + 2) % 3
        for s in (-1, 1):
            out, inner = np.zeros((n, n, 3)), np.zeros((n, n, 3))
            out[..., a], out[..., b], out[..., axis] = side[:, None, 1], side[None, :, 1], s
            inner[..., a], inner[..., b], inner[..., axis] = side[:, None, 0], side[None, :, 0], s
            out /= np.linalg.norm(out, axis=2, keepdims=True)
            at = len(pos) * n * n
            pos.append((inner * (half - r) + out * r).reshape(-1, 3))
            nor.append(out.reshape(-1, 3))
            i, j = np.mgrid[0:n - 1, 0:n - 1]
            q = np.stack([i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1], -1).reshape(-1, 4) + at
            idx.append((q[:, [0, 1, 2, 0, 2, 3]] if s > 0 else q[:, [0, 2, 1, 0, 3, 2]]).reshape(-1))
    pos, nor = np.concatenate(pos).astype(np.float32), np.concatenate(nor).astype(np.float32)
    return mesh.MeshData(pos, nor, np.zeros((len(pos), 2), np.float32), np.concatenate(idx).astype(np.uint32))


def ground(rise: float = 0.07, seed: int = 0):
    """A low mound that fills the disc."""
    rng = np.random.default_rng(seed)
    n = 48
    a = np.linspace(0, math.tau, n, endpoint=False)
    rings = []
    for k in (1.0, 0.97, 0.75, 0.5, 0.25, 0.02):
        wave = rise * (1 - k) + 0.035 * (k < 0.97) * np.sin(a * 3 + rng.uniform(0, 6)) * k
        rings.append(np.stack([k * np.cos(a), wave if k < 1 else np.full(n, -0.05), -k * np.sin(a)], axis=1))
    return mesh.loft(rings, caps=False)


class World:
    id, line, state = "", "", ""
    heavy = False                                    # it takes seconds to make: the others go first
    start = 0.6                                      # the moment of its round that it is shown at while it stands still
    floor, rough = (120, 150, 80), 0.95
    lamp = None                                      # (place, colour, brightness) of its own light

    def __init__(self, ctx):
        self.ctx = ctx
        self.mound = mesh.Mesh(ctx, ground())
        self.soil = Material("mound", base_color=self.floor, roughness=self.rough)
        self.build(ctx)
        self.still = Baked(ctx, lambda r: self.live(r, m3.identity(), self.start))
        pictures = {id(t): t for _mesh, m, _tint in self.still.rows for t in (m.base_color_tex, m.normal_tex, m.emissive_tex) if isinstance(t, Later)}
        self.waiting = list(pictures.values())
        self.top = float(max(part.bounds[1][1] for part, _m, _tint in self.still.rows))          # how tall it stands

    def ready(self) -> bool:
        """Sends one of its pictures to the GPU, and says whether they are all there: asked once a frame, it costs no frame much."""
        if self.waiting:
            self.waiting.pop().upload()
        return not self.waiting

    def draw(self, r, m, t: float) -> None:
        """At ``t`` = 0 it stands still, in a few draws; it lives while it is the one in front of you."""
        if t <= 0:
            self.still.put(r, m)
        else:
            self.live(r, m, self.start + t)

    def live(self, r, m, t: float) -> None:
        r.draw(self.mound, self.soil, m)
        self.scene(r, m, t)

    @staticmethod
    def edge(x: float, z: float) -> float:
        """How big something is that passes through: it grows out of the ground at the glass and sinks back into it."""
        return max(0.0, min(1.0, (0.93 - math.hypot(x, z)) * 5))

    @staticmethod
    def put(r, pieces, m) -> None:
        for part, mat, q, *tint in pieces:
            r.draw(part, mat, m @ q, *(k for k in tint if k is not None))


class Tumble(World):
    heavy = True
    id, line, state = "block_roll", "Roll the amber block home across the lake", "Level 12 of 24"
    floor, rough = (58, 126, 128), 0.12
    lamp = ((-0.3, 0.9, 0.3), (255, 180, 80), 1.2)
    start = 1.25
    BEAT = 0.62                                      # seconds from one roll to the next

    def build(self, ctx):
        from ..games.block_roll import art3d, levels, rules, temple3d

        self.art, self.rules = art3d, rules
        self.shared = art3d.Shared(ctx)
        for k in range(len(self.shared.pillars)):    # cut short: the lake here is only as deep as the disc
            self.shared.pillars[k] = self._short(ctx, temple3d.pillar(k))
        self.shared.goal = {part: self._short(ctx, data) for part, data in temple3d.goal().items()}
        for k in range(3):
            self.shared.things["ivy", k] = self._short(ctx, art3d._THINGS["ivy"](k), 0.42)
        self.kit = art3d.Kit(self.shared, "meadow")
        self.level = levels.LEVELS[0]
        self.board = art3d.Board(self.level, 3)
        self.block = art3d.Block(self.shared)
        lo, hi = self.board.places.min(0), self.board.places.max(0)
        self.mid, self.size = (lo + hi) / 2, 2.3 / math.hypot(*(hi - lo)[[0, 2]] + 1)
        self.moves, state = [], self.level.initial()
        for _cube, d in rules.solve(self.level):
            after = rules.step(self.level, state, d).state
            self.moves.append((state, after, d))
            state = after
        self.end = state
        self.start = (len(self.moves) + 0.97) * self.BEAT          # on the shelf it stands at the goal

    @staticmethod
    def _short(ctx, data, deep: float = 0.7):
        data.positions[:, 1] = np.maximum(data.positions[:, 1], -deep)
        return mesh.Mesh(ctx, data)

    def scene(self, r, m, t):
        q = _Moved(r, m @ m3.translate(0, 0.42, 0) @ m3.rotate_x(0.3) @ m3.rotate_y(0.35) @ m3.scale(self.size) @ m3.translate(-self.mid[0], 0, -self.mid[2]))
        n, k = divmod((t / self.BEAT) % (len(self.moves) + 2.2), 1.0)
        n = int(n) - 1
        if n < 0:                                    # it drops in from above
            at = m3.translate(0, 3.2 * (1 - min(1.0, k / 0.7)) ** 2, 0) @ self.art.pose(self.level, self.moves[0][0])
        elif n < len(self.moves):
            before, after, d = self.moves[n]
            at = self.art.rolling(self.level, before, after, d, min(1.0, k / 0.55) ** 1.7)
        else:                                        # home: it sinks into the goal
            at = m3.translate(0, -1.6 * max(0.0, (n - len(self.moves) + k) - 0.35) ** 2, 0) @ self.art.pose(self.level, self.end)
        self.board.draw(q, self.kit, (1, 1, 1), t)
        if n <= len(self.moves):
            self.block.draw(q, at, t)


class Marble(World):
    start = 1.6
    heavy = True
    id, line, state = "marble_tilt", "Tilt the lawn and let the marble find its way", "3 stars on 7 lawns"
    floor = (92, 128, 58)

    def build(self, ctx):
        from ..games.marble_tilt import art3d, levels

        self.kit = art3d.Kit(ctx, art3d.LOOKS[art3d.WORLDS[0]])
        self.plot = art3d.Plot(self.kit, levels.COURSES[0], 0)
        self.size = 1.72 / math.hypot(self.plot.plan.W, self.plot.plan.H)
        from ..games.marble_tilt import physics

        way, cell = physics.way_left(self.plot.course), self.plot.course.start
        self.path = [cell]
        while way[cell]:
            cell = min(((cell[0] + dx, cell[1] + dz) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))), key=lambda c: way.get(c, 9999))
            self.path.append(cell)

    def scene(self, r, m, t):
        # along the way home, cutting its corners, the lawn tilted the way it runs
        def spot(u):
            some = [self.plot.plan.at(self.path[max(0, min(len(self.path) - 1, round(u) + i))]) for i in range(-2, 3)]
            f = u - round(u)
            w = [max(0.0, 1.5 - abs(i - f)) for i in range(-2, 3)]
            return sum(p[0] * k for p, k in zip(some, w, strict=True)) / sum(w), sum(p[1] * k for p, k in zip(some, w, strict=True)) / sum(w)

        u = min(len(self.path) - 1.0, (t * 3.2) % (len(self.path) + 3))
        (x, z), (ax, az), (bx, bz) = spot(u), spot(u - 1.5), spot(u + 1.5)
        board = m @ m3.translate(0, 0.72, 0) @ m3.rotate_x(0.75) @ m3.rotate_y(0.3) @ m3.rotate_x(0.045 * (bz - az)) @ m3.rotate_z(-0.045 * (bx - ax)) @ m3.scale(self.size)
        self.plot.draw(r, board, t, marble=(m3.translate(x, 0.75, z), m3.scale(2.5) @ m3.rotate_z(-x / 0.75) @ m3.rotate_x(z / 0.75)))


class Skyline(World):
    heavy = True
    id, line, state = "skyline_stack", "Set each floor down true and build it high", "Best 48 floors"
    floor = (150, 156, 160)
    start = 6.9

    def build(self, ctx):
        from ..games.skyline_stack import art3d

        self.kit = art3d.Kit(ctx)
        sizes = [((0, 0), (3.0, 3.0)), ((0.1, 0), (2.8, 3.0)), ((0.1, 0.15), (2.8, 2.7)), ((0.25, 0.15), (2.5, 2.7)), ((0.25, 0.05), (2.5, 2.4)), ((0.1, 0.05), (2.1, 2.4))]
        self.floors = [art3d.Block(self.kit, c, s, i) for i, (c, s) in enumerate(sizes)]
        for a, b in zip(self.floors, self.floors[1:], strict=False):
            a.grow((b.centre, b.size))

    def scene(self, r, m, t):
        q = _Moved(r, m @ m3.rotate_y(0.6) @ m3.translate(0, 0.03, 0) @ m3.scale(0.31))
        n, k = divmod((t / 1.5) % (len(self.floors) + 1), 1.0)
        n = int(n) + 1
        for b in self.floors[:n]:
            b.draw(q)
        if n < len(self.floors):                     # the next one is carried in, and set down
            top, colour = self.floors[n], (90, 220, 255)
            slide, lift = 1.9 * (1 - min(1.0, k / 0.7)) ** 1.5, 0.45 * (1 - max(0.0, (k - 0.72) / 0.28) ** 2)
            size = max(0.01, min(1.0, k * 6))
            here = m3.translate(slide, 0, 0) @ top.matrix(top.floor * 0.62 + lift) @ m3.scale(size)
            top.draw(q, here)
            if size > 0.9:
                self.kit.draw_lifters(q, (top.centre[0] + slide, top.centre[1]), top.size, top.floor * 0.62 + lift, t, colour)


class Dune(World):
    id, line, state = "dune_runner", "A small fox, a long desert, no reason to stop", "Best 4,120 m"
    floor = (236, 192, 128)
    start = 1.18

    def build(self, ctx):
        from ..games.dune_runner import art3d

        self.fox = art3d.FoxModel(ctx)
        self.parts = [mesh.Mesh(ctx, art3d.obstacle_data(k)) for k in ("spire_2", "cactus_a", "spire_t")]
        self.looks = [Material("sandstone", base_color=(206, 112, 74), roughness=0.85), Material("cactus", base_color=(56, 150, 104), roughness=0.6)]

    def scene(self, r, m, t):
        q = m @ m3.rotate_y(-0.22)
        gap, pace, high = 1.25, 0.95, 0.0
        for i in range(3):                           # the desert comes past, and the fox jumps what is in its way
            n = math.floor(t * pace / gap) + i
            x = n * gap - t * pace - 0.2
            grown = self.edge(x, 0.2)
            if grown:
                r.draw(self.parts[n % 3], self.looks[n % 3 == 1], q @ m3.translate(x, 0.03, 0.2) @ m3.scale(0.62 * grown))
            high = max(high, 0.62 * (1 - ((x + 0.02) / 0.52) ** 2))
        for i in range(5):                           # and farther off, slower
            x = 0.9 - (t * 0.3 + i * 0.41) % 1.8
            r.draw(self.parts[(i * 2) % 3], self.looks[(i * 2) % 3 == 1], q @ m3.translate(x, 0.0, -0.55) @ m3.rotate_y(i) @ m3.scale((0.8 + 0.12 * i) * self.edge(x, 0.55)))
        kind, tilt = ("jump", 6.0 * math.cos(t)) if high > 0.02 else ("run", 0.0)
        self.put(r, self.fox.pose(kind, t * 1.9, vy=tilt, speed=0.9), q @ m3.translate(0, 0.05 + max(0.0, high), 0.2) @ m3.scale(0.92))


class Hyper(World):
    id, line, state = "hyperdrive", "Thread the ship through five sectors of light", "Sector 3 reached"
    floor, rough = (26, 22, 58), 0.15
    lamp = ((0.0, 0.4, 0.0), (120, 110, 255), 1.6)

    def build(self, ctx):
        from ..games.hyperdrive import art3d

        self.art = art3d.Art(ctx)
        self.crystal = Material("crystal", base_color=(120, 90, 230), roughness=0.08, metallic=0.4, emissive=(120, 70, 255), emissive_strength=0.8)
        self.jet = Material("jet", base_color=(0, 0, 0), emissive=(90, 210, 255), emissive_strength=7.0)
        self.ring = Material("ring", base_color=(0, 0, 0), emissive=(255, 90, 190), emissive_strength=3.0)

    def scene(self, r, m, t):
        a, s = self.art, self.art.ship
        q = m @ m3.rotate_y(0.65)                    # it flies away from us and to the left
        weave = 0.16 * math.sin(t * 1.3)
        for i in range(9):
            z = (t * 1.1 + i * 0.37) % 1.9 - 0.95
            lane = ((i * 5) % 9) / 9 * 1.5 - 0.75
            if abs(lane - weave) < 0.26:
                lane += 0.42 if lane > weave else -0.42
            h = 0.3 + 0.07 * (i % 4)
            r.draw(a.crystal, self.crystal, q @ m3.translate(lane, h * 0.4, z) @ m3.rotate_y(i) @ m3.scale(0.17, h, 0.17) @ m3.scale(self.edge(lane, z)))
        z = (t * 0.55) % 1.9 - 0.95                  # a gate comes past
        r.draw(a.torus, self.ring, q @ m3.translate(0.16 * math.sin((t - (z - 0.1) / 0.55) * 1.3), 0.66, z) @ m3.rotate_x(math.pi / 2) @ m3.scale(0.5 * self.edge(0.35, z)))
        ship = q @ m3.translate(weave, 0.66 + 0.03 * math.sin(t * 1.6), 0.1) @ m3.rotate_z(-0.42 * math.cos(t * 1.3)) @ m3.scale(0.5)
        r.draw(s.hull, a.hull_mat, ship)
        r.draw(s.canopy, a.canopy_mat, ship)
        r.draw(s.wings, a.wing_mat, ship)
        for e in s.engines:
            r.draw(a.cylinder, self.jet, ship @ e)
        for e in s.tips:
            r.draw(a.cube, self.jet, ship @ e)


class Neon(World):
    id, line, state = "neon_highway", "Night traffic, wet road, foot down", "Best 12,480"
    floor, rough = (34, 36, 48), 0.22
    lamp = ((0.0, 0.3, 0.2), (255, 70, 170), 1.6)

    def build(self, ctx):
        from ..games.neon_highway import world3d

        self.lib = world3d.Library(ctx)
        self.leaf = Material("palm", base_color=(52, 128, 88), roughness=0.7, double_sided=True)
        self.paint = Material("lane", base_color=(0, 0, 0), emissive=(120, 230, 255), emissive_strength=2.4)
        self.taxi = Material("traffic", base_color=(240, 190, 60), metallic=0.4, roughness=0.3)

    def scene(self, r, m, t):
        lib = self.lib
        q = m @ m3.translate(0, 0.16, 0) @ m3.rotate_x(0.2) @ m3.rotate_y(0.7) @ m3.translate(0, 0.05, 0)          # the road runs away to the left
        for i in range(14):
            z = (t * 1.5 + i * 0.27) % 1.89 - 0.945
            side = (-0.36, 0.36)[i % 2]
            r.draw(lib.cube, self.paint, q @ m3.translate(side, 0.03, z) @ m3.scale(0.022, 0.012, 0.15 * self.edge(side, z)))
        for i in range(4):
            z = (t * 1.5 + i * 0.47) % 1.88 - 0.94
            x = (-0.66, 0.66)[i % 2]
            r.draw(lib.palm, self.leaf, q @ m3.translate(x, 0, z * 0.7) @ m3.rotate_y(i) @ m3.scale(0.12 * self.edge(x, z * 0.7)))
        z = 0.9 - (t * 0.45 + 1.1) % 1.9             # one car it comes up to and passes
        z = -z
        mine = 0.26 * math.tanh(3 * math.sin(t * 0.45 / 1.9 * math.tau + 0.9))
        self._car(r, lib.sedan, self.taxi, q @ m3.translate(-math.copysign(0.24, 1.0) if mine > 0 else 0.24, 0.02, z) @ m3.scale(0.26 * self.edge(0.24, z)))
        car = q @ m3.translate(mine, 0.02, 0.12) @ m3.rotate_y(-0.25 * math.cos(t * 0.45 / 1.9 * math.tau + 0.9)) @ m3.scale(0.42)
        self._car(r, lib.sport, lib.player_paint, car)
        r.draw(lib.skirt, lib.underglow, car @ m3.translate(0, 0.1, 0))

    def _car(self, r, car, paint, m):
        lib = self.lib
        r.draw(car.body, paint, m)
        r.draw(car.cabin, lib.glass, m)
        for w in car.wheels:
            r.draw(lib.wheel, lib.tyre, m @ w)
        r.draw(lib.bar, lib.tail, m @ car.tail)
        for h in car.heads:
            r.draw(lib.lamp, lib.head, m @ h)


class Lantern(World):
    id, line, state = "lantern_maze", "Find the way out before the oil runs dry", "Depth 6"
    floor = (92, 88, 96)
    lamp = ((0.0, 0.95, 0.45), (255, 160, 70), 3.0)
    PLAN = ("#########", "#...#...#", "#.#.#.#.#", "#.#...#.#", "#.#####.#", "#.......#", "#########")
    WAY = [(7, 5), (4, 5), (1, 5), (1, 3), (1, 1), (3, 1), (3, 3), (5, 3), (5, 1), (7, 1)]

    def build(self, ctx):
        from ..games.lantern_maze import cast3d

        self.lantern, self.crystals = cast3d.Lantern(ctx), cast3d.Crystals(ctx)
        self.stone = mesh.Mesh(ctx, mesh.box(1, 1, 1))
        self.wall = Material("wall", base_color=(128, 122, 130), roughness=0.9)

    def scene(self, r, m, t):
        q = m @ m3.translate(0, 0.62, 0) @ m3.rotate_x(0.72) @ m3.scale(0.88)          # the maze, from above, and the lantern on its way through
        r.draw(self.stone, self.wall, q @ m3.translate(0, -0.05, 0) @ m3.scale(1.9, 0.1, 1.5))
        for j, row in enumerate(self.PLAN):
            for i, cell in enumerate(row):
                if cell == "#":
                    r.draw(self.stone, self.wall, q @ m3.translate((i - 4) * 0.21, 0.13, (j - 3) * 0.21) @ m3.scale(0.212, 0.26, 0.212))
        u = (t * 1.6) % (len(self.WAY) + 1.5)
        k = min(len(self.WAY) - 1.001, u)
        n = int(k)
        (x0, z0), (x1, z1) = self.WAY[n], self.WAY[n + 1]
        x, z = ((x0 + (x1 - x0) * (k - n)) - 4) * 0.21, ((z0 + (z1 - z0) * (k - n)) - 3) * 0.21
        self.put(r, self.crystals.pose(1, t), q @ m3.translate(0.63, 0.3, -0.42) @ m3.scale(0.62))
        self.put(r, self.lantern.pose(0.8, t, sway=0.06 * math.sin(t), hand=False), q @ m3.translate(x, 0.86, z) @ m3.rotate_x(-0.72) @ m3.scale(1.9))


class Spectre(World):
    id, line, state = "spectre_hunter", "One hunter, one lamp, a manor full of ghosts", "Night 4 of 10"
    floor = (62, 74, 78)
    lamp = ((-0.4, 0.7, 0.3), (120, 230, 255), 1.8)

    def build(self, ctx):
        from ..games.spectre_hunter import cast3d

        self.hunter, self.ghost, self.wisp = cast3d.Hunter(ctx), cast3d.Poltergeist(ctx), cast3d.Wisp(ctx)

    def scene(self, r, m, t):
        k = (t / 3.2) % 1.0                          # it comes closer, and is driven off
        near = k / 0.7 if k < 0.7 else 1 - (k - 0.7) / 0.3
        self.put(r, self.hunter.pose("idle", t, facing=-1, aim=2.85, charge=min(1.0, k / 0.7), kick=max(0.0, 1 - abs(k - 0.72) * 14)), m @ m3.translate(0.38, 0.06, 0.15) @ m3.scale(0.72))
        self.put(r, self.ghost.pose("float", t, face=1, flash=3.0 * max(0.0, 1 - abs(k - 0.76) * 12)), m @ m3.translate(-0.62 + 0.34 * near, 0.6, 0.1) @ m3.scale(0.52))
        self.put(r, self.wisp.pose(t, face=1), m @ m3.translate(-0.1, 0.95, -0.4) @ m3.scale(0.28))


class Word(World):
    id, line, state = "word_rescue", "Guess the word before the last balloon goes", "Streak of 9"
    floor = (150, 164, 96)

    def build(self, ctx):
        from ..games.word_rescue import cast3d

        self.explorer, self.balloons = cast3d.Explorer(ctx), cast3d.Balloons(ctx)
        # the word so far, on bricks
        self.brick = mesh.Mesh(ctx, _brick(0.4, 0.4, 0.2, 0.06))
        self.face = mesh.Mesh(ctx, _card(0.34, 0.34))
        self.paint = [Material("brick", base_color=c, roughness=0.4) for c in ((248, 132, 34), (250, 246, 236), (30, 184, 176), (244, 92, 150))]
        self.letters = [Material("letter", roughness=0.6, alpha_mode="blend", casts_shadow=False, base_color_tex=Later(ctx, lettering(0.34, 0.34, [(c, 0.34, "bold", 0.17, 0.055, (38, 26, 46), 0.5)]))) for c in "PL?Y"]

    def scene(self, r, m, t):
        for i in range(4):
            b = m @ m3.translate((i - 1.5) * 0.44, 0.22, 0.62) @ m3.rotate_y((1.5 - i) * 0.1)
            r.draw(self.brick, self.paint[i], b)
            r.draw(self.face, self.letters[i], b @ m3.translate(0, 0, 0.105))
        q = m @ m3.translate(0, 0.5 + 0.03 * math.sin(t * 1.2), -0.1) @ m3.scale(0.44)
        self.put(r, self.explorer.pose("neutral", t, swing=0.1 * math.sin(t)), q)
        left = 6 - int((t / 1.4) % 7)                # one after another they go, and it starts again
        self.put(r, self.balloons.pose(range(max(1, left)), t), q @ m3.translate(0, 1.95, 0) @ m3.scale(0.85))


class _Moved:
    """A renderer that puts everything it is asked to draw inside another place."""

    def __init__(self, r, m):
        self.r, self.m = r, np.asarray(m, np.float32)

    def draw(self, part, mat, matrix=None, tint=(1.0, 1.0, 1.0, 1.0)):
        self.r.draw(part, mat, self.m if matrix is None else self.m @ matrix, tint)

    def draw_instanced(self, part, mat, matrices, tints=None):
        self.r.draw_instanced(part, mat, self.m @ np.asarray(matrices, np.float32), tints)


WORLDS = (Tumble, Marble, Skyline, Dune, Hyper, Neon, Lantern, Spectre, Word)


def light(world: World, m, k: float = 1.0) -> list:
    """The world's own lamp, where it has one."""
    if world.lamp is None:
        return []
    place, colour, power = world.lamp
    p = (np.asarray(m) @ np.array([*place, 1.0]))[:3]
    return [PointLight(tuple(float(v) for v in p), colour, power * k, 1.8, soft=0.5)]

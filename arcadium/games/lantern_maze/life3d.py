"""What else lives in the maze: a moth that comes to the lantern, a mouse that would rather not meet you, bats in the
deep, and leaves coming down in the roots.

None of them shines, none is in the way and none of them means anything: every light down here still belongs to the
lantern, a crystal or the portal. ``Beasts`` holds the pieces, ``Life`` says who is about and where they are. It has
its own random numbers, keeps away with reduced motion, and thins the leaves out with the Particles setting.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.tween import approach, clamp
from ...engine import math3d as m3
from ...engine import mesh
from ...engine.figure import Figure
from ...engine.fx3d import Pool, tumble
from ...engine.material import Material, srgb_to_linear
from .stone3d import CELL, CROWN, HALF

SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
LEAVES = ((136, 148, 62), (196, 146, 52), (178, 98, 42), (204, 122, 44))
# who comes by, and the least and most seconds between visits
VISITS = {"crypt": (("moth", "grit"), 6.0, 13.0), "cellars": (("mouse", "mouse", "grit"), 6.0, 13.0), "roots": (("moth",), 6.0, 14.0),
          "cisterns": ((), 9.0, 9.0), "deep": (("bats", "grit"), 7.0, 15.0)}


def sheet(points, triangles):
    """A thin flat thing (a wing, a leaf) from its corners."""
    p = np.asarray(points, np.float32)
    tri = np.asarray(triangles).reshape(-1)
    return mesh.MeshData(p[tri], None, p[tri][:, [0, 2]] * 4.0, np.arange(len(tri)))


class Beasts(Figure):
    """The pieces. Every one looks along -z, with its right wing along +x."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        wing = lambda name, c, rough=0.9: Material(name, base_color=c, roughness=rough, double_sided=True)  # noqa: E731
        self.dusty, self.down = wing("moth_wing", (190, 160, 122)), Material("moth", base_color=(132, 102, 74), roughness=1.0)
        self.skin, self.pelt = wing("bat_wing", (112, 82, 76), 0.7), Material("bat", base_color=(96, 74, 64), roughness=0.95)
        self.fur, self.pink = Material("mouse", base_color=(140, 118, 98), roughness=0.95), Material("tail", base_color=(196, 146, 130), roughness=0.7)
        self.leaf = wing("fallen", (255, 255, 255), 0.75)
        self.leaf.casts_shadow = False
        # the moth: 5 cm across
        self.moth = self.mk(mesh.tube([(-0.011, 0.0008, 0.0008), (-0.006, 0.0036, 0.0036), (0.002, 0.0034, 0.0034), (0.008, 0.0028, 0.0028), (0.0115, 0.0006, 0.0006)], 8).transformed(m3.rotate_x(-math.pi / 2)))
        fore, hind = [(0.001, 0, -0.006), (0.021, 0.001, -0.017), (0.027, 0.0, -0.010), (0.022, -0.001, 0.001), (0.001, 0, 0.004)], [(0.001, -0.0004, 0.0), (0.021, -0.0008, 0.0), (0.018, -0.0004, 0.012), (0.009, -0.0004, 0.016), (0.001, 0, 0.008)]
        eye = [(0.013, 0.0012, -0.007), (0.017, 0.0012, -0.010), (0.021, 0.0012, -0.007), (0.017, 0.0010, -0.004)]
        side = lambda pts, s, tri, k: sheet([(x * s, y, z) for x, y, z in pts], tri).shaded(k)  # noqa: E731
        fans = [(0, 1, 2), (0, 2, 3), (0, 3, 4)]
        self.moth_wings = [self.mk(mesh.merge([side(fore, s, fans, 0.62), side(hind, s, fans, 1.0), side(eye, s, fans[:2], 0.2)])) for s in (1, -1)]
        # the bat: 34 cm across, each wing in two parts
        ears = [mesh.tube([(0.0, 0.007, 0.003), (0.02, 0.0005, 0.0005)], 5).transformed(m3.translate(s * 0.009, 0.013, -0.042) @ m3.rotate_z(-s * 0.3)) for s in (1, -1)]
        self.bat = self.mk(mesh.merge([mesh.sphere(1.0, 12, 8).transformed(m3.scale(0.02, 0.018, 0.042)), mesh.sphere(0.0165, 10, 8).transformed(m3.translate(0, 0.004, -0.044)), *ears]))
        inner = [(0.012, 0, -0.03), (0.075, 0.004, -0.052), (0.09, 0, 0.03), (0.05, -0.004, 0.022), (0.012, 0, 0.045)]
        outer = [(0.0, 0, -0.052), (0.045, 0, -0.05), (0.092, 0, 0.012), (0.055, -0.003, 0.006), (0.015, 0, 0.03)]
        fan = [(0, 1, 2), (0, 2, 3), (0, 3, 4)]
        self.bat_wings = [(self.mk(sheet([(x * s, y, z) for x, y, z in inner], fan)), self.mk(sheet([(x * s, y, z) for x, y, z in outer], fan))) for s in (1, -1)]
        # the mouse: 12 cm, and as much again of tail
        body = mesh.tube([(-0.06, 0.004, 0.004), (-0.05, 0.02, 0.02), (-0.02, 0.031, 0.031), (0.015, 0.026, 0.025), (0.038, 0.018, 0.018), (0.056, 0.011, 0.011), (0.068, 0.003, 0.003)], 12).transformed(m3.rotate_x(-math.pi / 2))
        ear = [mesh.sphere(0.0125, 8, 6).transformed(m3.translate(s * 0.014, 0.019, -0.03) @ m3.scale(1, 1, 0.3)) for s in (1, -1)]
        self.mouse = self.mk(mesh.merge([body.transformed(m3.translate(0, 0.03, 0)), *(e.transformed(m3.translate(0, 0.03, 0)) for e in ear)]))
        a = np.linspace(0, 1, 9)
        self.tail = self.mk(mesh.sweep(np.stack([0.012 * np.sin(a * 5), 0.03 - 0.02 * a, 0.055 + 0.13 * a], axis=1), np.linspace(0.0045, 0.0012, 9), 6))
        self.blade = self.mk(sheet([(0, 0.0, -0.034), (0.014, 0.004, -0.012), (0.012, 0.005, 0.012), (0, 0.0, 0.03), (-0.012, 0.005, 0.012), (-0.014, 0.004, -0.012)], [(0, 1, 5), (1, 2, 5), (2, 4, 5), (2, 3, 4)]))


def facing(at, way, bank: float = 0.0) -> np.ndarray:
    """A matrix that stands something at ``at``, looking along ``way``."""
    x, y, z = float(way[0]), float(way[1]), float(way[2])
    flat = math.hypot(x, z)
    return m3.translate(float(at[0]), float(at[1]), float(at[2])) @ m3.rotate_y(math.atan2(-x, -z)) @ m3.rotate_x(math.atan2(y, max(flat, 1e-6))) @ m3.rotate_z(bank)


def way_ahead(level, x: float, y: float, ang: float) -> tuple:
    """The open cells straight ahead, nearest first, and which way that is; none when you look at a corner."""
    dx, dy = max(SIDES, key=lambda d: d[0] * math.cos(ang) + d[1] * math.sin(ang))
    if dx * math.cos(ang) + dy * math.sin(ang) < 0.86:
        return [], (dx, dy)
    cx, cy, cells = int(x), int(y), []
    while level.open(cx + dx, cy + dy) and len(cells) < 12:
        cx, cy = cx + dx, cy + dy
        cells.append((cx, cy))
    return cells, (dx, dy)


class Life:
    """Who is about, on one floor after another."""

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density
        self.rng = np.random.default_rng(seed)
        self.leaves = Pool(40, gravity=0.35, drag=0.9)
        self.turns = self.rng.uniform(-2.2, 2.2, (40, 3))
        self.next = float(self.rng.uniform(4.0, 7.0))
        self.t = 0.0
        self.clear()

    def clear(self) -> None:
        """A new floor: nobody has followed you."""
        self.leaves.clear()
        self.fresh = True                                   # leaves have been coming down before you got here
        self.moth: list | None = None                       # [seconds left, how near the lamp (0 to 1), where it is]
        self.mouse: dict | None = None
        self.bats: list = []                                # [from, way, seconds to go before it starts, across, height, beat]
        self.next = max(self.next, 3.0)

    # ------------------------------------------------------------------ visits
    def visit(self, who: str, level, x: float, y: float, ang: float):
        """Have somebody come by. Returns where (in cells) and what is heard, or None when there is no room for it here."""
        rng = self.rng
        cells, (dx, dy) = way_ahead(level, x, y, ang)
        if who == "moth":
            if self.moth is None:
                self.moth = [float(rng.uniform(9.0, 16.0)), 0.0, None]
            return x, y, None
        if who == "bats":
            if len(cells) < 4 or self.bats:
                return None
            far = min(len(cells), 6)
            start = np.array([(x if dx == 0 else cells[far - 1][0] + 0.5) * CELL, 0.0, (y if dy == 0 else cells[far - 1][1] + 0.5) * CELL])
            start[0 if dx == 0 else 2] = ((cells[0][0] if dx == 0 else cells[0][1]) + 0.5) * CELL
            for i in range(int(rng.integers(5, 8))):
                self.bats.append({"from": start, "way": (-dx, -dy), "go": -(far + 2.0) * CELL, "wait": 0.09 * i + float(rng.uniform(0, 0.1)), "across": float(rng.uniform(-0.85, 0.85)),
                                  "up": float(rng.uniform(2.0, 2.5)), "beat": float(rng.uniform(8.5, 11.0)), "seed": float(rng.uniform(0, 9)), "gone": 0.0})
            return cells[1][0] + 0.5, cells[1][1] + 0.5, "lm_wings"
        if who == "mouse":
            for side in ((1, -1) if rng.random() < 0.5 else (-1, 1)):
                sx, sy = -dy * side, dx * side
                run = []
                for c in cells:
                    if level.open(c[0] + sx, c[1] + sy):
                        break
                    run.append(c)
                if len(run) < 2 or self.mouse is not None:
                    continue
                run = run[:6]
                off = HALF - 0.44                               # clear of what the posts and columns stand on
                at = lambda c, k: np.array([(c[0] + 0.5) * CELL + sx * off + dx * k, 0.0, (c[1] + 0.5) * CELL + sy * off + dy * k])  # noqa: E731, B023
                path = [at(run[0], -0.3), at(run[-1], HALF - 0.25)]
                end = run[-1]
                if level.open(end[0] + dx + sx, end[1] + dy + sy) and level.open(end[0] + dx, end[1] + dy):      # round the corner it goes
                    path[1] = at(run[-1], HALF + 0.35)
                    path.append(path[1] + np.array([sx, 0.0, sy]) * 2.4)
                self.mouse = {"path": path, "leg": 0, "gone": 0.0, "at": path[0].copy(), "speed": 0.0, "wait": 0.35, "sniffs": 1, "way": np.array([dx, 0.0, dy], float)}
                return run[0][0] + 0.5, run[0][1] + 0.5, "lm_scurry"
        return None

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, place: str, level, x: float, y: float, ang: float, flame, pace: float) -> list:
        """Everybody moves on by ``dt``. ``flame`` is where the lantern burns and ``pace`` how fast you walk (0 to 1).
        Returns what has just come by, as (who, x, y, sound)."""
        rng, news = self.rng, []
        self.t += dt
        who, least, most = VISITS[place]
        self.next -= dt
        if self.next <= 0.0 and who:
            name = who[int(rng.integers(len(who)))]
            if name == "grit":                              # stone dust is an effect: only the spot is chosen here
                cells, _way = way_ahead(level, x, y, ang)
                got = (cells[int(rng.integers(0, min(3, len(cells))))], "lm_grit") if cells else None
                got = None if got is None else (got[0][0] + float(rng.uniform(0.3, 0.7)), got[0][1] + float(rng.uniform(0.3, 0.7)), "lm_grit")
            else:
                got = self.visit(name, level, x, y, ang)
            self.next = float(rng.uniform(least, most)) if got else 0.8
            if got:
                news.append((name, *got))
        self._moth(dt, np.asarray(flame, np.float64), pace)
        self._mouse(dt, x, y)
        for b in self.bats:
            b["wait"] -= dt
            if b["wait"] <= 0.0:
                b["gone"] += dt * 8.4
        self.bats = [b for b in self.bats if b["gone"] < -b["go"]]
        self._leaves(dt, place, level, x, y, ang)
        return news

    def _moth(self, dt: float, flame, pace: float) -> None:
        m = self.moth
        if m is None:
            return
        m[0] -= dt
        coming = m[0] > 0.0 and pace < 0.6                  # it can't keep up with somebody running
        m[1] = approach(m[1], 1.0 if coming else 0.0, dt * (0.6 if coming else 1.1))
        t, k = self.t, m[1]
        r = 0.15 + 0.07 * math.sin(t * 1.7) + 0.05 * math.sin(t * 4.3) + 1.7 * (1.0 - k) ** 1.5
        a = t * 3.1 + 0.9 * math.sin(t * 1.3)
        want = flame + np.array([math.cos(a) * r, 0.03 + 0.09 * math.sin(t * 2.3) + 0.04 * math.sin(t * 6.1) + 0.5 * (1.0 - k), math.sin(a) * r])
        m[2] = want if m[2] is None else m[2] + (want - m[2]) * min(1.0, dt * 14.0)
        if m[0] <= 0.0 and k <= 0.0:
            self.moth = None

    def _mouse(self, dt: float, x: float, y: float) -> None:
        m = self.mouse
        if m is None:
            return
        near = math.hypot(m["at"][0] - x * CELL, m["at"][2] - y * CELL)
        m["wait"] -= dt
        if m["wait"] > 0.0 and near > 3.0:
            m["speed"] = approach(m["speed"], 0.0, dt * 30.0)
        else:
            m["speed"] = approach(m["speed"], 3.4 if near > 3.4 else 10.5, dt * 40.0)
        if m["leg"] + 1 < len(m["path"]):
            goal = m["path"][m["leg"] + 1]
            d = goal - m["at"]
            left = float(np.linalg.norm(d))
            go = m["speed"] * dt
            if left <= go or left < 1e-6:
                m["at"], m["leg"] = goal.copy(), m["leg"] + 1
            else:
                m["at"] = m["at"] + d / left * go
                m["way"] = m["way"] + (d / left - m["way"]) * min(1.0, dt * 16.0)
                if m["sniffs"] and left < 2.6 and near > 4.0 and m["wait"] <= 0.0:       # it stops to listen
                    m["sniffs"], m["wait"] = 0, 0.6
        else:
            m["gone"] += dt * 7.0                           # in at a hole
            if m["gone"] >= 1.0:
                self.mouse = None

    def _leaves(self, dt: float, place: str, level, x: float, y: float, ang: float) -> None:
        self.leaves.update(dt)
        if place != "roots" or self.density <= 0.0:
            return
        want, rng = max(1, round(14 * self.density)), self.rng
        for _ in range(want if self.fresh else int(len(self.leaves.alive) < want and rng.random() < dt * 2.4)):
            far, aside = float(rng.uniform(1.6, 7.0)), float(rng.uniform(-1.3, 1.3))
            px, pz = x * CELL + math.cos(ang) * far - math.sin(ang) * aside, y * CELL + math.sin(ang) * far + math.cos(ang) * aside
            if level.open(int(px / CELL), int(pz / CELL)):
                c = LEAVES[int(rng.integers(len(LEAVES)))]
                high = float(rng.uniform(0.1, 0.8)) if self.fresh else 1.0
                self.leaves.spawn((px, (CROWN - 0.7) * high, pz), (float(rng.normal(0, 0.12)), -0.25, float(rng.normal(0, 0.12))), 9.0, float(rng.uniform(1.6, 2.5)),
                                  (*(srgb_to_linear(v) for v in c), 1.0), 0.05)
        if self.fresh:
            self.fresh = False
            self.leaves.life[self.leaves.alive] -= 1.0      # they are in the air already

    # ------------------------------------------------------------------ for the renderer
    def pose(self, beasts: Beasts) -> list:
        """The moth and the mouse, as (mesh, material, matrix, tint)."""
        out, t = [], self.t
        fade = lambda k: None if k >= 1.0 else (1.0, 1.0, 1.0, clamp(k))  # noqa: E731
        if self.moth is not None and self.moth[2] is not None and self.moth[1] > 0.02:
            k = clamp(self.moth[1] / 0.35)
            a = t * 3.1 + 0.9 * math.sin(t * 1.3) + math.pi / 2
            m = facing(self.moth[2], (math.cos(a), 0.25 * math.sin(t * 5.0), math.sin(a)), 0.4 * math.sin(t * 7.0)) @ m3.scale(1.3)
            flap = 0.25 + 1.0 * math.sin(t * 68.0)
            out.append((beasts.moth, beasts.down, m, fade(k)))
            out += [(w, beasts.dusty, m @ m3.rotate_z(s * flap), fade(k)) for w, s in zip(beasts.moth_wings, (1, -1), strict=True)]
        if self.mouse is not None:
            m, k = self.mouse, fade(1.0 - self.mouse["gone"])
            run = clamp(m["speed"] / 3.0)
            hop = abs(math.sin(t * 31.0)) * 0.012 * run
            nose = 0.0 if run > 0.5 else 0.22 + 0.06 * math.sin(t * 26.0)                    # up, and sniffing
            at = facing(m["at"] + np.array([0.0, hop, 0.0]), m["way"]) @ m3.scale(1.5)
            out.append((beasts.mouse, beasts.fur, at @ m3.translate(0, 0, 0.05) @ m3.rotate_x(nose + 0.1 * run * math.sin(t * 31.0)) @ m3.translate(0, 0, -0.05), k))
            out.append((beasts.tail, beasts.pink, at @ m3.rotate_y(0.35 * math.sin(t * 13.0) * (0.3 + run)), k))
        return out

    def flock(self, beasts: Beasts) -> list:
        """The bats, as (mesh, material, matrices, tints): five draws, however many there are."""
        up_now = [b for b in self.bats if b["wait"] <= 0.0]
        if not up_now:
            return []
        t, rows, k = self.t, [[], [], [], [], []], []
        for b in up_now:
            u, (wx, wz), s = b["gone"], b["way"], b["seed"]
            side = b["across"] + 0.22 * math.sin(u * 0.9 + s)
            up = b["up"] + 0.12 * math.sin(u * 1.4 + s * 2) - 0.2 * math.exp(-((u + b["go"] + 2.0 * CELL) / 2.5) ** 2)       # they dip as they pass
            beat = math.sin(t * b["beat"] * math.tau + s)
            late = math.sin(t * b["beat"] * math.tau + s - 0.9)
            at = b["from"] + np.array([wx * u - wz * side, up - 0.027 * beat, wz * u + wx * side])
            lean = 0.2 * math.cos(u * 0.9 + s)
            m = facing(at, (wx - wz * lean, 0.0, wz + wx * lean), -1.2 * lean) @ m3.scale(1.35)
            rows[0].append(m)
            for i, sign in ((1, 1), (3, -1)):
                arm = m @ m3.rotate_z(sign * (0.1 + 0.75 * beat))
                hand = m3.rotate_z(sign * (0.55 * late - 0.25))
                hand[0, 3], hand[1, 3] = sign * 0.082, 0.002
                rows[i].append(arm)
                rows[i + 1].append(arm @ hand)
            k.append(clamp(min(u / 1.2, (-b["go"] - u) / 1.0)))
        tints = np.ones((len(k), 4), np.float32)
        tints[:, 3] = k
        (r_in, r_out), (l_in, l_out) = beasts.bat_wings
        return [(part, mat, np.array(m), tints) for part, mat, m in zip((beasts.bat, r_in, r_out, l_in, l_out), (beasts.pelt, *(beasts.skin,) * 4), rows, strict=True)]

    def drift(self) -> tuple:
        """The falling leaves: matrices and colours, to be drawn in one go."""
        idx = self.leaves.alive
        if not len(idx):
            return None, None
        age = self.leaves.max[idx] - self.leaves.life[idx]
        lying = np.clip((self.leaves.pos[idx, 1] - 0.05) / 0.12, 0.0, 1.0)[:, None]                    # one that is down lies flat
        turn = np.stack([age * 2.1, age * 0.6, age * 1.7], axis=1) * self.turns[idx]
        turn[:, [0, 2]] *= lying
        mats = tumble(self.leaves.pos[idx] + np.stack([0.12 * np.sin(age * 2.2 + idx), 0 * age, 0.12 * np.cos(age * 1.9 + idx)], axis=1) * lying, turn)
        mats[:, :3, :3] *= self.leaves.scale[idx][:, None, None]
        tints = self.leaves.color[idx].copy()
        tints[:, 3] = np.clip(np.minimum(age / 0.4, self.leaves.life[idx] / 0.8), 0, 1)
        return mats, tints

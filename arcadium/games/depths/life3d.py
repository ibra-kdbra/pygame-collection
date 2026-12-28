"""What else lives in the Depths: a moth that has found your lantern, a rat on business of its own, bats, pale fish in the water,
drops that fall out of the dark, and sparks that come up through the cracks.

None of them is in the way and none of them means anything. They come only where you see the floor just now, so they give nothing
away that the rules keep from you; whoever of them is heard is seen; and except for the sparks nothing of it shines. ``Beasts``
holds the pieces, ``Life`` says who is about and where. It has its own chance, stays away with reduced motion, and thins out what
drifts and drips by the Particles setting.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.tween import approach, clamp
from ...engine import math3d as m3
from ...engine import mesh
from ...engine.figure import Figure
from ...engine.material import Material
from . import art3d, dungeon
from .stone3d import TILE

W, H = dungeon.W, dungeon.H
# who comes by, and the least and most seconds between
VISITS = {"undercroft": (("moth", "rat", "grit"), 6.0, 13.0), "hollow": (("bats", "rat", "grit"), 6.0, 13.0),
          "sunken": (("drop", "drop", "drop", "fish"), 1.6, 4.5), "ember": (("sparks", "sparks", "flare"), 1.4, 4.0)}
NOISE = {"rat": "ed_scurry", "bats": "ed_wings", "fish": "ed_fish", "drop": "ed_drip", "flare": "ed_flare"}
FALLS = 2.6                     # metres a drop falls from
DROP = math.sqrt(2 * FALLS / 9.81)
UNDER = -0.006                  # how high the water is that a fish keeps to: the stones that stay dry are over it
SKY = 2.7                       # how high bats fly: over everybody's heads and over the lantern


def _sheet(points, triangles) -> mesh.MeshData:
    """A thin flat thing (a wing, a fin) from its corners."""
    p, tri = np.asarray(points, np.float32), np.asarray(triangles).reshape(-1)
    return mesh.MeshData(p[tri], None, p[tri][:, [0, 2]] * 4.0, np.arange(len(tri)))


class Beasts(Figure):
    """The pieces. They all look along +z, and are a little larger than life: you see them from a long way up."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        made = lambda name, c, rough=0.9, **more: Material(name, base_color=c, roughness=rough, rim=c, rim_power=1.6, **{"rim_strength": 0.3, **more})  # noqa: E731
        self.dusty, self.down = made("moth_wing", (236, 212, 172), double_sided=True, translucency=0.9), made("moth", (160, 128, 96))
        self.skin, self.pelt = made("bat_wing", (150, 100, 92), 0.7, double_sided=True, translucency=0.5), made("bat", (138, 104, 92))
        self.fur, self.pink = made("rat", (184, 158, 138)), made("rat_tail", (226, 164, 148), 0.7)
        self.scales, self.pale = made("fish", (206, 228, 218), 0.25, casts_shadow=False), made("fin", (170, 196, 190), 0.4, double_sided=True, casts_shadow=False)
        self.drop_skin = made("drop", (210, 230, 236), 0.05, casts_shadow=False)
        fan = [(0, 1, 2), (0, 2, 3), (0, 3, 4)]
        # the moth: 11 cm across
        self.moth = self.mk(mesh.tube([(-0.022, 0.001, 0.001), (-0.01, 0.007, 0.007), (0.006, 0.007, 0.007), (0.022, 0.001, 0.001)], 8).transformed(m3.rotate_x(math.pi / 2)))
        wing = [(0.002, 0, 0.012), (0.044, 0.002, 0.032), (0.056, 0, 0.018), (0.040, -0.002, -0.030), (0.002, 0, -0.012)]
        self.moth_wings = [self.mk(_sheet([(x * s, y, z) for x, y, z in wing], fan)) for s in (1, -1)]
        # the bat: 60 cm across, each wing in two parts
        ears = [mesh.tube([(0.0, 0.013, 0.006), (0.04, 0.001, 0.001)], 5).transformed(m3.translate(s * 0.017, 0.022, 0.075) @ m3.rotate_z(-s * 0.3)) for s in (1, -1)]
        self.bat = self.mk(mesh.merge([mesh.sphere(1.0, 12, 8).transformed(m3.scale(0.035, 0.032, 0.075)), mesh.sphere(0.030, 10, 8).transformed(m3.translate(0, 0.006, 0.078)), *ears]))
        inner, outer = [(0.02, 0, 0.052), (0.132, 0.006, 0.092), (0.158, 0, -0.052), (0.088, -0.006, -0.040), (0.02, 0, -0.08)], [(0.0, 0, 0.092), (0.08, 0, 0.088), (0.162, 0, -0.022), (0.096, -0.004, -0.010), (0.026, 0, -0.052)]
        self.bat_wings = [(self.mk(_sheet([(x * s, y, z) for x, y, z in inner], fan)), self.mk(_sheet([(x * s, y, z) for x, y, z in outer], fan))) for s in (1, -1)]
        # the rat: 26 cm, and as much again of tail
        body = mesh.tube([(-0.13, 0.008, 0.008), (-0.11, 0.045, 0.045), (-0.05, 0.068, 0.066), (0.03, 0.056, 0.054), (0.08, 0.040, 0.040), (0.125, 0.022, 0.022), (0.15, 0.006, 0.006)], 12).transformed(m3.rotate_x(math.pi / 2))
        ear = [mesh.sphere(0.024, 8, 6).transformed(m3.translate(s * 0.034, 0.042, 0.065) @ m3.scale(1, 1, 0.35)) for s in (1, -1)]
        self.rat = self.mk(mesh.merge([p.transformed(m3.translate(0, 0.065, 0)) for p in (body, *ear)]))
        a = np.linspace(0, 1, 9)
        self.tail = self.mk(mesh.sweep(np.stack([0.03 * np.sin(a * 5), 0.06 - 0.045 * a, -0.12 - 0.26 * a], axis=1), np.linspace(0.011, 0.003, 9), 6))
        # the fish: 45 cm, and blind
        self.fish = self.mk(mesh.tube([(-0.20, 0.012, 0.006), (-0.10, 0.040, 0.020), (0.02, 0.058, 0.026), (0.12, 0.046, 0.022), (0.20, 0.010, 0.006)], 14).transformed(m3.rotate_x(math.pi / 2)))
        self.fins = self.mk(mesh.merge([_sheet([(0, 0, 0.0), (0.07, 0, -0.11), (0.0, 0, -0.07), (-0.07, 0, -0.11)], [(0, 1, 2), (0, 2, 3)]).transformed(m3.translate(0, 0, -0.18)),
                                        *(_sheet([(s * 0.05, 0, 0.06), (s * 0.13, 0, -0.03), (s * 0.05, 0, 0.0)], [(0, 1, 2)]) for s in (1, -1))]))
        self.bead = self.mk(mesh.sphere(1.0, 8, 6))



def looking(at, dx: float, dz: float, bank: float = 0.0) -> np.ndarray:
    """A matrix that puts something at ``at``, looking along (dx, dz)."""
    m = m3.translate(float(at[0]), float(at[1]), float(at[2])) @ m3.rotate_y(math.atan2(dx, dz))
    return m @ m3.rotate_z(bank) if bank else m


class Life:
    """Who is about, on one floor after another."""

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density
        self.rng = np.random.default_rng(seed)
        self.t, self.next = 0.0, float(self.rng.uniform(3.0, 6.0))
        self.clear()

    def clear(self) -> None:
        """A new floor: nobody has come after you."""
        self.moth: list | None = None                       # [seconds left, how near the lamp (0 to 1), where it is]
        self.rat: dict | None = None
        self.fish: dict | None = None
        self.bats: list = []
        self.drops: list = []                               # [x, z, seconds on its way]
        self.next = max(self.next, 2.0)

    @property
    def about(self) -> bool:
        return bool(self.moth or self.rat or self.fish or self.bats or self.drops)

    # ------------------------------------------------------------------ where there is room for them
    @staticmethod
    def _free(w, x: int, y: int) -> bool:
        """A tile you see the floor of, with nobody and nothing on it."""
        return (x, y) in w.visible and w.floor.walkable(x, y) and (x, y) not in w.items and (x, y) not in w.mon_at and (x, y) not in (w.floor.start, w.floor.exit)

    def _pick(self, w, least: float = 1.5, most: float = 7.0):
        """One such tile, not too near you."""
        spots = sorted(p for p in w.visible if least <= math.dist(p, (w.px, w.py)) <= most and self._free(w, *p))
        return spots[int(self.rng.integers(len(spots)))] if spots else None

    def _run(self, w, foot: bool) -> list:
        """A row of such tiles, three or more, where the light is good; ``foot``: along the foot of a wall that faces you."""
        rows = []
        for y in range(max(1, w.py - 5), min(H - 1, w.py + 5)):
            row: list = []
            for x in range(max(0, w.px - 6), min(W, w.px + 7) + 1):
                ok = x < W and self._free(w, x, y) and (abs(x - w.px) > 1 or abs(y - w.py) > 1) and not (foot and w.floor.walkable(x, y - 1))
                if ok:
                    row.append((x, y))
                    continue
                if len(row) >= 3:
                    rows.append(row[:6])
                row = []
        return rows[int(self.rng.integers(len(rows)))] if rows else []

    # ------------------------------------------------------------------ visits
    def visit(self, who: str, w):
        """Have somebody come by. Returns the tile, or None when there is no room for it here."""
        rng = self.rng
        if who == "moth":
            self.moth = self.moth or [float(rng.uniform(8.0, 15.0)), 0.0, None]
            return w.px, w.py
        if who == "bats":
            a, gone = float(rng.uniform(0, math.tau)), 9.0 * TILE
            x, _up, z = art3d.at(w.px, w.py)
            for i in range(int(rng.integers(4, 8))):
                self.bats.append({"mid": (x, z), "way": (math.cos(a), math.sin(a)), "gone": -gone - 0.7 * i - float(rng.uniform(0, 0.6)), "to": gone, "across": float(rng.uniform(-2.6, 2.6)),
                                  "up": SKY + float(rng.uniform(0.0, 0.5)), "beat": float(rng.uniform(7.0, 9.5)), "seed": float(rng.uniform(0, 9))})
            return w.px, w.py
        if who in ("rat", "fish"):
            row = self._run(w, who == "rat")
            if not row or getattr(self, who):
                return None
            row = row[::-1] if rng.random() < 0.5 else row
            aside = -0.36 if who == "rat" else float(rng.uniform(-0.2, 0.2))              # close along the wall
            (x0, _u, z0), (x1, _v, _w) = art3d.at(row[0][0], row[0][1] + aside), art3d.at(row[-1][0], row[-1][1] + aside)
            setattr(self, who, {"from": np.array([x0, z0]), "way": math.copysign(1.0, x1 - x0), "far": abs(x1 - x0), "gone": 0.0, "speed": 0.0, "stop": float(rng.uniform(0.35, 0.6)) if who == "rat" else None, "wait": 0.0})
            return row[len(row) // 2]
        spot = self._pick(w, 2.0 if who == "flare" else 1.2)
        if spot is not None and who == "drop":
            x, _up, z = art3d.at(spot[0] + float(rng.uniform(-0.35, 0.35)), spot[1] + float(rng.uniform(-0.35, 0.35)))
            self.drops.append([x, z, 0.0])
        return spot

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, realm: str, w, flame, pace: float) -> list:
        """Everybody moves on by ``dt``. ``flame`` is where the lantern burns and ``pace`` how fast you walk (0 to 1). Returns what
        there is to be seen and heard, as (who, tile, sound or None); a drop says so when it lands."""
        rng, news = self.rng, []
        self.t += dt
        who, least, most = VISITS[realm]
        self.next -= dt
        if self.next <= 0.0:
            name = who[int(rng.integers(len(who)))]
            loose = name in ("grit", "drop", "sparks", "flare")
            at = None if loose and rng.random() >= self.density else self.visit(name, w)
            self.next = float(rng.uniform(least, most)) if at or (loose and self.density < 1.0) else 0.7
            if at and name != "drop":
                news.append((name, at, NOISE.get(name)))
        self._moth(dt, np.asarray(flame, np.float64), pace)
        self._runs(dt, w)
        for b in self.bats:
            b["gone"] += dt * 7.6
        self.bats = [b for b in self.bats if b["gone"] < b["to"]]
        for d in self.drops:
            d[2] += dt
        news += [("drop", (x / TILE - 0.5, z / TILE - 0.5), "ed_drip") for x, z, t in self.drops if t >= DROP]
        self.drops = [d for d in self.drops if d[2] < DROP]
        return news

    def _moth(self, dt: float, flame, pace: float) -> None:
        m = self.moth
        if m is None:
            return
        m[0] -= dt
        coming = m[0] > 0.0 and pace < 0.6                  # it cannot keep up with somebody walking on and on
        m[1] = approach(m[1], 1.0 if coming else 0.0, dt * (0.6 if coming else 1.0))
        t, k = self.t, m[1]
        r = 0.26 + 0.12 * math.sin(t * 1.7) + 0.08 * math.sin(t * 4.3) + 1.9 * (1.0 - k) ** 1.5
        a = t * 3.1 + 0.9 * math.sin(t * 1.3)
        want = flame + np.array([math.cos(a) * r, 0.12 + 0.13 * math.sin(t * 2.3) + 0.5 * (1.0 - k), math.sin(a) * r])
        m[2] = want if m[2] is None else m[2] + (want - m[2]) * min(1.0, dt * 14.0)
        if m[0] <= 0.0 and k <= 0.0:
            self.moth = None

    def _runs(self, dt: float, w) -> None:
        """The rat runs, stops once to listen, and runs on; the fish glides. Whoever has their way blocked is gone at once."""
        for name in ("rat", "fish"):
            r = getattr(self, name)
            if r is None:
                continue
            x, z = r["from"][0] + r["way"] * r["gone"], r["from"][1]
            near = math.dist((x, z), (art3d.at(w.px, w.py)[0], art3d.at(w.px, w.py)[2]))
            if r["stop"] is not None and r["gone"] > r["stop"] * r["far"]:
                r["stop"], r["wait"] = None, 0.7 if near > 2.6 else 0.0
            r["wait"] = max(0.0, r["wait"] - dt) if near > 2.0 else 0.0
            top = 0.0 if r["wait"] > 0.0 else {"rat": 4.4 if near > 2.6 else 7.5, "fish": 1.5 if near > 2.0 else 4.0}[name]
            r["speed"] = approach(r["speed"], top, dt * (34.0 if name == "rat" else 5.0))
            r["gone"] += r["speed"] * dt
            tile = (int(x // TILE), int(z // TILE))
            if r["gone"] >= r["far"] or tile not in w.visible or tile in w.mon_at:
                setattr(self, name, None)

    # ------------------------------------------------------------------ for the renderer
    def pose(self, b: Beasts, eye) -> list:
        """Everybody, as (mesh, material, matrices, tints). ``eye``: where you stand, in metres: bats are seen near you alone."""
        out: list = []
        put = lambda part, mat, m, k=1.0: out.append((part, mat, np.asarray(m, np.float32)[None], np.float32([[1, 1, 1, clamp(k)]])))  # noqa: E731
        t = self.t
        if self.moth is not None and self.moth[2] is not None and self.moth[1] > 0.02:
            k = clamp(self.moth[1] / 0.35)
            a = t * 3.1 + 0.9 * math.sin(t * 1.3)
            m = looking(self.moth[2], -math.sin(a), math.cos(a), 0.4 * math.sin(t * 7.0)) @ m3.scale(2.1)
            put(b.moth, b.down, m, k)
            for part, s in zip(b.moth_wings, (1, -1), strict=True):
                put(part, b.dusty, m @ m3.rotate_z(s * (0.25 + 1.0 * math.sin(t * 68.0))), k)
        for name in ("rat", "fish"):
            r = getattr(self, name)
            if r is None:
                continue
            k = clamp(min(r["gone"] / 0.35, (r["far"] - r["gone"]) / 0.35))
            x, z, run = r["from"][0] + r["way"] * r["gone"], r["from"][1], clamp(r["speed"] / 3.0)
            if name == "rat":
                at = looking((x, abs(math.sin(t * 29.0)) * 0.04 * run, z), r["way"], 0.0) @ m3.scale(1.6)
                nose = 0.0 if run > 0.5 else -0.25 - 0.07 * math.sin(t * 24.0)                       # up, and sniffing
                put(b.rat, b.fur, at @ m3.rotate_x(nose + 0.1 * run * math.sin(t * 29.0)), k)
                put(b.tail, b.pink, at @ m3.rotate_y(0.3 * math.sin(t * 13.0) * (0.3 + run)), k)
            else:
                at = looking((x, UNDER, z + 0.10 * math.sin(r["gone"] * 2.2)), r["way"], 0.0) @ m3.rotate_y(0.22 * math.cos(r["gone"] * 2.2 + 0.6) + 0.10 * math.sin(t * 9.0))
                put(b.fish, b.scales, at @ m3.scale(1.3, 0.3, 1.3), k)                                # (no thicker than the water over the stones)
                put(b.fins, b.pale, at @ m3.rotate_y(0.35 * math.sin(t * 9.0 - 0.9)) @ m3.scale(1.3), k)
        if self.drops:
            m = np.array([m3.translate(x, FALLS - 0.5 * 9.81 * s * s, z) @ m3.scale(0.022, 0.05 + 0.05 * s, 0.022) for x, z, s in self.drops], np.float32)
            out.append((b.bead, b.drop_skin, m, np.ones((len(m), 4), np.float32)))
        return out + self._flock(b, eye)

    def _flock(self, b: Beasts, eye) -> list:
        """The bats: five draws, however many there are."""
        rows, seen, t = [[], [], [], [], []], [], self.t
        for bat in self.bats:
            u, (dx, dz), s = bat["gone"], bat["way"], bat["seed"]
            side = bat["across"] + 0.5 * math.sin(u * 0.6 + s)
            at = np.array([bat["mid"][0] + dx * u - dz * side, bat["up"] + 0.18 * math.sin(u * 1.1 + s * 2), bat["mid"][1] + dz * u + dx * side])
            k = clamp((7.0 - math.dist((at[0], at[2]), eye)) / 2.5)                                    # out of the dark and back into it
            if k <= 0.0:
                continue
            beat, late = math.sin(t * bat["beat"] * math.tau + s), math.sin(t * bat["beat"] * math.tau + s - 0.9)
            lean = 0.3 * math.cos(u * 0.6 + s)
            m = looking(at, dx - dz * lean, dz + dx * lean, -1.0 * lean) @ m3.scale(1.2)
            rows[0].append(m)
            for i, sign in ((1, 1), (3, -1)):
                arm = m @ m3.rotate_z(sign * (0.1 + 0.75 * beat))
                hand = m3.rotate_z(sign * (0.55 * late - 0.25))
                hand[0, 3], hand[1, 3] = sign * 0.145, 0.003
                rows[i].append(arm)
                rows[i + 1].append(arm @ hand)
            seen.append(k)
        if not seen:
            return []
        tints = np.ones((len(seen), 4), np.float32)
        tints[:, 3] = seen
        (r_in, r_out), (l_in, l_out) = b.bat_wings
        return [(part, mat, np.array(m, np.float32), tints) for part, mat, m in zip((b.bat, r_in, r_out, l_in, l_out), (b.pelt, *(b.skin,) * 4), rows, strict=True)]

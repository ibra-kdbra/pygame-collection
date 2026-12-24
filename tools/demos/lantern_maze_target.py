"""Lantern Maze remake: the target scenes for the Direction phase (docs/remakes/lantern-maze.md).

    python tools/demos/lantern_maze_target.py

One of the game's own floors, built in stone: an explorer stands at the last corner before the portal with a brass
lantern in one hand. Everything is the engine and everything is made in code: no downloaded assets.

Keys: W A S D walk, the arrow keys or the mouse turn, Page Up/Page Down pour oil in and out, 1 to 5 change the place,
N opens another floor of it, Tab hides the HUD.
``--look`` picks a place: crypt (default), cellars, roots, cisterns or deep. ``--look cast`` lines up the lantern at
four levels of oil, the two crystals and the portal.
"""

from __future__ import annotations

import math
import random

import numpy as np
import pygame
from common import Demo, run

from arcadium.engine import Frame, textures
from arcadium.engine import math3d as m3
from arcadium.engine.renderer3d import Camera, PointLight, Renderer3D
from arcadium.games.lantern_maze import art3d, cast3d
from arcadium.games.lantern_maze import stone3d as st
from arcadium.games.lantern_maze.game import drain_rate
from arcadium.games.lantern_maze.maze import Level

# each place: a floor of the game (its number, its size in cells and the seed it is made from), where the explorer stands,
# which way they look (degrees), the oil left, and what the interface shows
SCENES = {
    "crypt": dict(floor=9, cells=10, seed=61, at=(9.74, 10.2), turn=-119.0, fuel=78, score=4380, got=11),
    "cellars": dict(floor=2, cells=6, seed=2, at=(9.5, 7.72), turn=193.0, fuel=64, score=460, got=3),
    "roots": dict(floor=3, cells=7, seed=6, at=(13.28, 4.5), turn=-77.0, fuel=71, score=980, got=5),
    "cisterns": dict(floor=8, cells=9, seed=2, at=(7.0, 17.64), turn=188.0, fuel=52, score=3620, got=18),
    "deep": dict(floor=16, cells=13, seed=4, at=(17.72, 11.5), turn=-103.0, fuel=83, score=9240, got=31),
}
RADIUS, SPEED, TURN = 0.22, 3.0, 2.6            # as in the game: maze units, units and radians a second


def reach(fuel: float, dim: bool) -> float:
    """How far the lantern shines, in metres: the game's own measure."""
    return (2.3 + 5.4 * (fuel / 100) ** 0.65) * (0.8 if dim else 1.0) * art3d.CELL


class Floor(Level):
    """A floor as they were when these scenes were composed: the Playtest phase has since made them smaller, with fewer
    crystals spread more evenly."""

    def _place_crystals(self, rng) -> list:
        want = int((3 + self.cw * self.ch // 9) * (1.3 if self.dim else 1.0))
        taken = {self.start, self.exit}
        spots = [c for c in self.dead_ends() if c not in taken]
        rng.shuffle(spots)
        picked = spots[: int(want * 0.7)]
        taken.update(picked)
        rest = [c for c in self.dist if c not in taken and c[0] % 2 and c[1] % 2 and self.dist[c] > 4]
        rng.shuffle(rest)
        picked += rest[: want - len(picked)]
        out = sorted(([x + 0.5, y + 0.5, 0] for x, y in picked), key=lambda c: self.dist[(int(c[0]), int(c[1]))])
        out[-1 - rng.randrange(min(3, len(out)))][2] = 1
        return out


class Target(Demo):
    title = "Lantern Maze · target scenes"
    help_lines = ("WASD walk · arrows/mouse turn · PgUp/PgDn oil · 1-5 place · N new floor",)

    def setup(self):
        ctx = self.ctx
        look = (getattr(getattr(self, "args", None), "look", None) or "crypt").lower()
        self.line_up = look == "cast"
        self.frame = Frame(ctx, self.size)
        self.r = r = Renderer3D(ctx, self.size, shadow_size=16, cascades=0)
        r.ssao_radius = 0.3
        self.env = art3d.dark(ctx)
        self.kit = art3d.Kit(ctx)
        self.lantern, self.crystal, self.portal = cast3d.Lantern(ctx), cast3d.Crystals(ctx), cast3d.Portal(ctx, self.kit.picture("slate"))
        self.hud = True
        self.back = self.pace = self.walk = 0.0
        self._open("crypt" if self.line_up else look)

    def _open(self, key: str, seed: int | None = None) -> None:
        s = self.scene = SCENES[key]
        self.key = key
        self.level = lv = Floor(s["floor"], random.Random(s["seed"] if seed is None else seed), s["cells"])
        self.place = art3d.PLACES[key]
        self.halls = art3d.Halls(self.kit, lv, self.place)
        fixed = seed is None and s["at"]
        self.x, self.y = s["at"] if fixed else lv.start_pos()
        self.ang = math.radians(s["turn"]) if fixed else lv.start_angle()
        self.fuel = float(s["fuel"])
        self.crystals = [list(c) for c in lv.crystals]
        art3d.set_place(self.env, self.r, self.frame, self.place)
        # the map: what has been seen on the shortest way here
        self.seen = np.zeros(lv.gw * lv.gh + 1, bool)
        here = (int(self.x), int(self.y))
        back = lv._bfs(here)
        c = lv.start
        while True:
            self._mark(*c)
            if c == here:
                break
            c = min(lv.neighbors(*c), key=back.__getitem__)

    def _mark(self, cx: int, cy: int) -> None:
        near = self.halls._from(cx, cy, reach=7.0)
        self.seen |= near

    # ---------------------------------------------------------------- walking about
    def event(self, e):
        if self.line_up:
            return
        if e.type == pygame.MOUSEMOTION and pygame.mouse.get_pressed()[0]:
            self.ang += e.rel[0] * 0.0045
        if e.type != pygame.KEYDOWN:
            return
        if e.key == pygame.K_TAB:
            self.hud = not self.hud
        elif e.key == pygame.K_n:
            self._open(self.key, random.randrange(1 << 20))
        elif pygame.K_1 <= e.key <= pygame.K_5:
            self._open(list(SCENES)[e.key - pygame.K_1])

    def _free(self, x: float, y: float) -> bool:
        return all(self.level.open(int(x + a), int(y + b)) for a in (-RADIUS, RADIUS) for b in (-RADIUS, RADIUS))

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        if self.line_up or self.args.headless:
            return
        k = pygame.key.get_pressed()
        self.ang += (k[pygame.K_RIGHT] - k[pygame.K_LEFT]) * TURN * dt
        self.fuel = min(100.0, max(2.0, self.fuel + (k[pygame.K_PAGEUP] - k[pygame.K_PAGEDOWN]) * 30 * dt))
        go, side = (k[pygame.K_w] or k[pygame.K_UP]) - (k[pygame.K_s] or k[pygame.K_DOWN]), k[pygame.K_d] - k[pygame.K_a]
        c, s = math.cos(self.ang), math.sin(self.ang)
        dx, dy = (c * go - s * side * 0.8) * SPEED * dt, (s * go + c * side * 0.8) * SPEED * dt
        if self._free(self.x + dx, self.y):
            self.x += dx
        if self._free(self.x, self.y + dy):
            self.y += dy
        self.pace += ((1.0 if go or side else 0.0) - self.pace) * min(1.0, dt * 7)
        self.walk += dt * 9.0 * self.pace
        self._mark(int(self.x), int(self.y))
        self.crystals = [q for q in self.crystals if math.hypot(q[0] - self.x, q[1] - self.y) > 0.55]
        ex, ey = self.level.exit_pos()
        if math.hypot(ex - self.x, ey - self.y) < 0.6:
            self._open(self.key, random.randrange(1 << 20))

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', 0)} draws · {s.get('instances', 0)} pieces · {getattr(self, 'tris', 0):,} triangles"]

    # ---------------------------------------------------------------- the scene
    def _put(self, pieces, at) -> None:
        for part, mat, m, tint in pieces:
            self.r.draw(part, mat, at @ m, **({} if tint is None else {"tint": tint}))

    def draw(self):
        if self.line_up:
            return self._draw_line_up()
        r = self.r
        t = 2.0 if self.args.headless else self.time
        w, h = self.size
        x, y, ang = self.x, self.y, self.ang
        bob = 0.028 * math.sin(self.walk) * self.pace
        # a wall close by: the lantern is drawn in
        want = art3d.drawn_in(self.level, x, y, ang)
        self.back = want if self.args.headless else self.back + (want - self.back) * 0.25
        held, flame = art3d.carry(x, y, ang, bob, back=self.back)
        flick = 1 + 0.02 * math.sin(t * 9.1) + 0.012 * math.sin(t * 23.7)
        ex, ey = self.level.exit_pos()
        lights = art3d.lamp(self.place, flame, reach(self.fuel, self.level.dim), flick) + [art3d.portal_light(ex, ey)]
        near = self.halls.see(x, y)
        shown = [c for c in self.crystals if near[int(c[1]) * self.level.gw + int(c[0])]]
        lights += [art3d.crystal_light(*c) for c in shown]
        r.begin(art3d.camera(x, y, ang, bob), self.env, lights=lights, fog=None, time=t)
        self.tris = self.halls.draw(r, x, y, ang, spread=math.atan(math.tan(math.radians(art3d.FOV / 2)) * w / h))
        for cx, cy, kind in shown:
            self._put(self.crystal.pose(kind, t, cx + cy), m3.translate(cx * art3d.CELL, 1.05, cy * art3d.CELL))
        self._put(self.portal.pose(t), m3.translate(ex * art3d.CELL, 0, ey * art3d.CELL))
        self._put(self.lantern.pose(self.fuel / 100, t, swing=0.05 * math.sin(self.walk) * self.pace, sway=0.035 * math.sin(self.walk * 0.5) * self.pace), held)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud:
            self._hud()

    # ---------------------------------------------------------------- the line-up
    def _draw_line_up(self):
        r = self.r
        w, h = self.size
        t = 2.0
        cy = 1.22
        dist = 8.4
        width = 8.6
        cam = Camera(position=(0, cy + 0.35, dist), target=(0, cy, 0), fov=math.degrees(2 * math.atan(width / 2 / dist / (w / h))), near=0.1, far=60.0)
        names = []
        k = 2.6                                                     # the lanterns, larger than life beside the portal
        lights = [PointLight((2.75, cast3d.CORE_Y, 0.0), cast3d.PORTAL, 22.0, 12.0, soft=1.5, shadows=True, size=0.06, haze=0.12),
                  PointLight((-1.5, 3.4, 5.2), (255, 226, 190), 26.0, 16.0, soft=3.0, haze=0.0)]
        kit, crypt = self.kit, art3d.PLACES["crypt"]
        stone = kit.surface("stone", crypt, casts=False)
        r.begin(cam, self.env, lights=lights, fog=None, time=t)
        for i in range(-2, 3):
            for up in (0.0, st.CROWN - 0.34):
                r.draw(kit.piece("ashlar", i + 2 + int(up)), stone, m3.translate(i * 3.0, up, -1.5 - 0.05 * up))
            for z in (0, 3):
                r.draw(kit.piece("flags", i + z), stone, m3.translate(i * 3.0, 0, z))
        for i, fuel in enumerate((1.0, 0.6, 0.25, 0.03)):
            x = -3.7 + 0.8 * i
            at = m3.translate(x, 1.86, 0.3) @ m3.scale(k)
            self._put(self.lantern.pose(fuel, t + i, hand=False), at)
            fx, fy, fz = cast3d.FLAME_AT
            lights.append(PointLight((x, 1.86 + fy * k, 0.3), crypt.lamp, 0.4 + 5.0 * fuel, 3.4, soft=0.8, haze=0.12))
            names.append((("Full", "60%", "25%", "Nearly out")[i], x, 0.3, 0.5))
        for i, (label, size) in enumerate((("Small crystal", 1.15), ("Large crystal", 1.15))):
            x = -0.26 + 0.98 * i
            self._put(self.crystal.pose(i, t, 0.4), m3.translate(x, 1.12, 0.3) @ m3.scale(size))
            lights.append(PointLight((x, 1.12, 0.3), (cast3d.CYAN, cast3d.AMBER)[i], 3.0, 3.0, soft=0.6, haze=0.16))
            names.append((label, x, 0.3, 0.5))
        self._put(self.portal.pose(t), m3.translate(2.75, 0, 0))
        names.append(("Portal", 2.66, 0.0, -0.36))
        r.lights = lights
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        c, kit2 = self._canvas()
        u = h / 1080
        c.begin(self.window.screen, self.size, scale=u)
        vp = cam.projection(w / h) @ cam.view()
        for name, x, z, y in names:
            q = vp @ [x, y, z, 1.0]
            sx, sy = (q[0] / q[3] * 0.5 + 0.5) * w / u, min(1010.0, (0.5 - q[1] / q[3] * 0.5) * 1080)
            tw = c.measure(name, 22, "semibold") + 30
            c.rect(sx - tw / 2, sy, tw, 40, (12, 12, 18, 220), radius=20)
            c.text(name, sx, sy + 20, 22, kit2.TEXT, weight="semibold", align="center", anchor="middle")
        c.end()

    # ---------------------------------------------------------------- the interface, sketched
    def _canvas(self):
        from arcadium.engine.canvas import Canvas
        from arcadium.shell import kit

        if not hasattr(self, "_c"):
            self._c = Canvas(self.ctx)
            self.icons = kit.Icons(self.ctx)
            self.paper = textures.from_array(self.ctx, parchment(), srgb=True, name="parchment")
        return self._c, kit

    def _hud(self):
        c, kit = self._canvas()
        sc = self.scene
        w, h = self.size
        k = h / 1080
        W = w / k
        amber, red = (255, 196, 112), (255, 92, 92)
        c.begin(self.window.screen, self.size, scale=k)
        c.gradient(0, 0, W, 190, (6, 5, 8, 200), (6, 5, 8, 0))
        half = min(W / 2, 960) - 70
        left, right, cx = W / 2 - half, W / 2 + half, W / 2

        def stat(label, value, x, align, colour=kit.TEXT, size=38):
            c.text(label, x, 40, 15, kit.DIM, weight="semibold", align=align, tracking=0.12)
            c.text(value, x, 82, size, colour, weight="bold", align=align)

        # left: the oil, as a share and as the seconds it will last; the crystals of this floor
        f = self.fuel / 100
        low = self.fuel < 22
        stat("OIL", f"{round(self.fuel)}%", left, "left", red if low else amber)
        c.rect(left + 104, 60, 210, 14, (255, 255, 255, 34), radius=7)
        c.rect(left + 104, 60, max(14, 210 * f), 14, red if low else amber, radius=7, intensity=1.1)
        c.text(f"{int(self.fuel / drain_rate(sc['floor'], False))} s of light", left + 104, 98, 17, kit.DIM, weight="semibold")
        stat("CRYSTALS", str(sc["got"]), left + 366, "left")
        # middle: the score; right: the floor and its place
        c.text("SCORE", cx, 34, 15, kit.DIM, weight="semibold", align="center", tracking=0.14)
        c.text(f"{sc['score']:,}", cx, 88, 52, kit.TEXT, weight="bold", align="center", shadow=(0, 5, 16, (0, 0, 0, 150)))
        c.text(f"FLOOR {sc['floor']}", right, 40, 15, kit.DIM, weight="semibold", align="right", tracking=0.12)
        c.text(self.place.name, right, 82, 38, kit.TEXT, weight="bold", align="right")
        self._map(c, right - 270, 122, 270)
        c.end()

    def _map(self, c, x, y, size) -> None:
        """The explorer's own map: brown ink on parchment, only as far as they have seen."""
        lv = self.level
        c.shadow(x, y, size, size, radius=6, blur=26, color=(0, 0, 0, 170))
        c.image(self.paper, x, y, size, size, radius=5)
        cell = (size - 44) / max(lv.gw, lv.gh)
        ox, oy = x + (size - cell * lv.gw) / 2, y + (size - cell * lv.gh) / 2
        ink = (62, 38, 22)
        seen, gw = self.seen, lv.gw
        rnd = random.Random(7)
        jog = {(i, j): (rnd.uniform(-0.09, 0.09) * cell, rnd.uniform(-0.09, 0.09) * cell) for i in range(gw + 1) for j in range(lv.gh + 1)}
        at = lambda i, j: (ox + i * cell + jog[i, j][0], oy + j * cell + jog[i, j][1])  # noqa: E731
        for j in range(lv.gh):
            for i in range(gw):
                if not (lv.open(i, j) and seen[j * gw + i]):
                    continue
                c.rect(ox + i * cell, oy + j * cell, cell + 0.4, cell + 0.4, (120, 84, 44, 46))
                for (dx, dy), (a, b) in zip(art3d.SIDES, (((1, 0), (1, 1)), ((0, 0), (0, 1)), ((0, 1), (1, 1)), ((0, 0), (1, 0))), strict=True):
                    if not lv.open(i + dx, j + dy):
                        p, q = at(i + a[0], j + a[1]), at(i + b[0], j + b[1])
                        c.line(*p, *q, max(1.6, cell * 0.17), ink)
        for qx, qy, kind in self.crystals:
            if seen[int(qy) * gw + int(qx)]:
                c.rect(ox + qx * cell - cell * 0.3, oy + qy * cell - cell * 0.3, cell * 0.6, cell * 0.6, ((0, 118, 150), (190, 104, 0))[kind], rotation=math.pi / 4)
        ex, ey = lv.exit_pos()
        if seen[int(ey) * gw + int(ex)]:
            c.ring(ox + ex * cell, oy + ey * cell, cell * 0.72, max(1.8, cell * 0.17), (26, 74, 190))
            c.circle(ox + ex * cell, oy + ey * cell, cell * 0.22, (26, 74, 190))
        px, py = ox + self.x * cell, oy + self.y * cell
        r = max(8.0, cell * 0.8)
        tip = (px + math.cos(self.ang) * r, py + math.sin(self.ang) * r)
        for s in (-1, 1):
            a = self.ang + s * 2.5
            c.line(*tip, px + math.cos(a) * r * 0.8, py + math.sin(a) * r * 0.8, 3.6, (186, 34, 18))
        c.line(px - math.cos(self.ang) * r * 0.25, py - math.sin(self.ang) * r * 0.25, *tip, 3.6, (186, 34, 18))


def parchment(size: int = 256) -> np.ndarray:
    """Old paper: mottled, and burnt a little along the edges."""
    from arcadium.engine import procedural

    a, b = procedural.fbm(size, size, 4, 5, 0.55, 2), procedural.fbm(size, size, 40, 3, 0.6, 3)
    y, x = np.mgrid[0:size, 0:size] / (size - 1)
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    k = np.clip(0.45 + 0.6 * a + 0.18 * (b - 0.5) - 0.55 * np.exp(-edge * 17) * (0.6 + 0.8 * a), 0, 1)
    out = np.full((size, size, 4), 255, np.uint8)
    out[..., :3] = procedural.colorize(k, [(0.0, (92, 58, 30)), (0.4, (176, 134, 84)), (0.75, (214, 180, 128)), (1.0, (232, 206, 160))])[..., :3]
    return out


if __name__ == "__main__":
    run(Target)

"""Skyline Stack remake: the target picture and the other scenes for the Direction phase (docs/remakes/skyline-stack.md).

    python tools/demos/skyline_stack_target.py

The tower as a real building that grows out of a city at dusk, played with the game's own rules. Everything is the engine
and everything is made in code: no downloaded assets.

Keys: Space, Enter or a click drops the floor; 1 to 5 jump to a height, V shows the whole tower, R starts again from the
street, Tab hides the HUD.
``--look`` picks a scene: hero (default, the target picture), street, rooftops, clouds, high, space or tower (all of it at
once). ``--look cast`` lines up what the tower is made of.
"""

from __future__ import annotations

import math
import random

import numpy as np
import pygame
from common import Demo, run

from arcadium.engine import Frame
from arcadium.engine import math3d as m3
from arcadium.engine.renderer3d import Camera, Renderer3D
from arcadium.games.skyline_stack import art3d, floor_color, rules, world3d
from arcadium.games.skyline_stack import tower3d as t3

# each scene: how tall the tower is, how it was built (a seed), where the floor in the air is (from the middle, in units),
# the perfect landings in a row, and the piece just cut off (seconds since)
SCENES = {
    "hero": dict(floors=5, seed=11, off=-1.45, chain=0, cut=0.36),
    "street": dict(floors=3, seed=3, off=1.3, chain=2),
    "rooftops": dict(floors=13, seed=5, off=-1.25, chain=2),
    "clouds": dict(floors=24, seed=9, off=1.1, chain=0, cut=0.3),
    "high": dict(floors=36, seed=4, off=-1.4, chain=4, ripple=0.42),
    "space": dict(floors=62, seed=7, off=1.2, chain=1),
    "tower": dict(floors=44, seed=4, off=0.0, chain=0),
}
GRAVITY = 95.0


class Target(Demo):
    title = "Skyline Stack · target scenes"
    help_lines = ("Space/click drop · 1-5 height · V whole tower · R again",)

    def setup(self):
        ctx = self.ctx
        look = (getattr(getattr(self, "args", None), "look", None) or "hero").lower()
        self.line_up = look == "cast"
        self.frame = Frame(ctx, self.size)
        self.r = r = Renderer3D(ctx, self.size, shadow_size=2048, cascades=3)
        r.ssao_radius, r.ssao_strength = 0.4, 1.3
        r.shadow_softness = 1.2
        self.kit = art3d.Kit(ctx)
        self.world = None if self.line_up else world3d.World(self.kit)
        self.envs: dict = {}
        self.floors: list = []
        self.air = None
        self.hud = True
        self.rng = random.Random(1)
        self._open("rooftops" if self.line_up else look)

    # ---------------------------------------------------------------- building a tower
    def _open(self, key: str) -> None:
        s = SCENES[key]
        self.key, self.whole = key, key == "tower"
        for f in self.floors:
            f.release()
        self.floors, self.pieces, self.ripples = [], [], []
        self.chain = self.best = 0
        self.rng.seed(s["seed"])
        self._land((0.0, 0.0), (rules.START_SIZE, rules.START_SIZE))
        for n in range(s["floors"]):
            # somebody who plays well: mostly perfect, and a cut now and then
            off = 0.0 if self.rng.random() < 0.72 else self.rng.choice((-1, 1)) * self.rng.uniform(0.15, 0.5)
            self._carry(self.rng.choice((-1, 1)))
            if n == s["floors"] - 1 and "cut" in s:
                off = 0.75
            self._let_go(self.floors[-1].centre[self.air["axis"]] + off, quick=True)
        if not s.get("cut"):
            self.pieces.clear()
        for p in self.pieces[:-1]:
            self.pieces.remove(p)
        for p in self.pieces:
            self._fall(p, s["cut"])
        self.chain = s["chain"]
        self.ripples = [[s["ripple"], self.floors[-1]]] if "ripple" in s else []
        self._carry(1)
        self.air["spawn"] = 1.0
        self.air["phase"] = math.asin(max(-1.0, min(1.0, s["off"] / rules.AMP)))
        self.over = False
        self.look = None
        self._light()
        self.view = np.array([self.floors[-1].centre[0], self.floors[-1].centre[1], self._top()])

    def _top(self) -> float:
        return len(self.floors) * rules.SLAB_H

    def _light(self) -> None:
        look = art3d.LOOKS["rooftops"] if self.whole else art3d.place_at(len(self.floors) - 1)
        if self.look is look:
            return
        self.look = look
        if look.key not in self.envs:
            self.envs[look.key] = art3d.environment(self.ctx, look)
        self.env = self.envs[look.key]
        self.kit.set_light(look.rooms)
        self.frame.post.update(**{**art3d.POST, "exposure": 1.0, "saturation": 1.0, "contrast": 1.0, "tint": (1.0, 1.0, 1.0), **look.post})

    def _land(self, centre, size, offset=(0.0, 0.0), cuts=()) -> None:
        if self.floors:
            self.floors[-1].grow((centre, size))
        f = art3d.Block(self.kit, centre, size, len(self.floors), offset, cuts)
        f.age = 9.0
        self.floors.append(f)

    def _carry(self, way: int) -> None:
        top = self.floors[-1]
        n = len(self.floors) - 1
        block = art3d.Block(self.kit, top.centre, top.size, n + 1)
        self.air = dict(axis=rules.axis_of(n), phase=-math.pi / 2 * way, way=way, spawn=0.0, block=block)

    def _let_go(self, at: float | None = None, quick: bool = False) -> None:
        a, top = self.air, self.floors[-1]
        axis = a["axis"]
        if at is None:
            at = rules.swing(top.centre[axis], a["phase"])
        d = rules.drop(top.centre, top.size, axis, at, self.chain)
        a["block"].release()
        off = lambda c: tuple(c[k] - (at if k == axis else top.centre[k]) for k in (0, 1))  # noqa: E731
        if d.piece_at is not None:
            size, centre = list(top.size), list(top.centre)
            size[axis], centre[axis] = d.piece, d.piece_at
            cuts = () if d.kind == "miss" else ((axis, -d.side),)
            piece = art3d.Block(self.kit, centre, size, len(self.floors), off(centre), cuts)
            y = len(self.floors) * rules.SLAB_H + (0.0 if quick else rules.HOVER)
            self.pieces.append(dict(block=piece, p=np.array([centre[0], y + rules.SLAB_H / 2, centre[1]]), v=np.array([0.0, 0.0, 0.0]), turn=0.0, axis=axis, side=d.side, age=0.0))
            self.pieces[-1]["v"][2 * axis] = d.side * 1.35
        if d.kind == "miss":
            self.over = not quick
            self.chain = 0
            return
        self.chain = self.chain + 1 if d.kind == "perfect" else 0
        self._land(d.centre, d.size, off(d.centre), ((axis, d.side),) if d.kind == "cut" else ())
        if not quick:
            self.floors[-1].age = 0.0
            if d.kind == "perfect":
                self.ripples.append([0.0, self.floors[-1]])

    def _fall(self, p: dict, dt: float) -> None:
        p["age"] += dt
        p["p"] += p["v"] * dt - np.array((0, 0.5 * GRAVITY * 0.2 * dt * dt, 0))
        p["v"][1] -= GRAVITY * 0.2 * dt
        p["turn"] += 2.4 * dt

    # ---------------------------------------------------------------- playing
    def event(self, e):
        if self.line_up:
            return
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 or e.type == pygame.KEYDOWN and e.key in (pygame.K_SPACE, pygame.K_RETURN):
            if self.over or self.whole:
                self._open("street")
            elif self.air["spawn"] >= 0.5:
                self._let_go()
                if not self.over:
                    self._carry(self.rng.choice((-1, 1)))
        if e.type != pygame.KEYDOWN:
            return
        if e.key == pygame.K_TAB:
            self.hud = not self.hud
        elif e.key == pygame.K_r:
            self._open("street")
        elif e.key == pygame.K_v:
            self.whole = not self.whole
        elif pygame.K_1 <= e.key <= pygame.K_5:
            self._open(art3d.PLACES[e.key - pygame.K_1])

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        if self.line_up or self.args.headless:
            return
        a = self.air
        if not self.over:
            a["phase"] += rules.omega(len(self.floors) - 1) * dt * a["way"]
            a["spawn"] = min(1.0, a["spawn"] + dt / 0.38)
        for f in self.floors[-3:]:
            f.age += dt
        for p in self.pieces:
            self._fall(p, dt)
        for p in [p for p in self.pieces if p["age"] > 1.6]:
            p["block"].release()
            self.pieces.remove(p)
        for q in self.ripples:
            q[0] += dt / 0.8
        self.ripples = [q for q in self.ripples if q[0] < 1]
        k = 1 - math.exp(-3 * dt)
        top = self.floors[-1]
        self.view += (np.array([*top.centre, self._top()]) - self.view) * k
        self._light()

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', 0)} draws · {s.get('instances', 0)} pieces"]

    # ---------------------------------------------------------------- the scene
    def draw(self):
        if self.line_up:
            return self._draw_line_up()
        r, kit = self.r, self.kit
        t = 4.0 if self.args.headless else self.time
        n = len(self.floors) - 1
        if self.whole:
            cam = art3d.tower_view(n + 1, art3d.YAW + (0.0 if self.args.headless else 0.05 * t))
        else:
            sway = 0.0 if self.args.headless else 0.05 * math.sin(t * 0.35)
            cam = art3d.camera(self.view[2], self.view[:2], sway)
        far = math.dist(cam.position, cam.target)
        r.shadow_near, r.shadow_distance = max(1.0, far * 0.5), far + (90.0 if self.whole else 60.0)
        climb = world3d.HOME if self.whole else float(n)
        now = world3d.air(climb)
        r.begin(cam, self.env, lights=world3d.lights(now), fog=world3d.fog(now, cam), time=t)
        self.world.draw(r, climb, cam, t, self.size[0] / self.size[1], whole=self.whole)
        lo = 0 if self.whole else max(0, n - 13)
        for f in self.floors[lo:]:
            q = math.exp(-9 * f.age) * math.cos(24 * f.age) * 0.2 if f.age < 0.7 else 0.0
            f.draw(r, None if not q else f.matrix(squash=q), flash=max(0.0, 1 - f.age * 3))
        if lo:                                                         # what is under the picture still throws and catches light
            f = self.floors[lo]
            f.draw(r, f.matrix(f.floor * rules.SLAB_H - rules.SLAB_H))
        if not self.over and not self.whole:
            a, top = self.air, self.floors[-1]
            at = list(top.centre)
            at[a["axis"]] = rules.swing(at[a["axis"]], a["phase"])
            y = self._top() + rules.HOVER + (1 - a["spawn"]) ** 2 * 3.0
            b = a["block"]
            x, _y, z = t3.place(at)
            b.draw(r, m3.translate(x, y, z))
            kit.draw_lifters(r, at, b.size, y, t, floor_color(b.floor))
            kit.draw_shade(r, (top.centre, top.size), at, b.size, self._top())
        for p in self.pieces:
            x, y, z = t3.place((p["p"][0], p["p"][2]), p["p"][1])
            spin = m3.rotate_z(-p["side"] * p["turn"]) if p["axis"] == 0 else m3.rotate_x(-p["side"] * p["turn"])
            p["block"].draw(r, m3.translate(x, y, z) @ spin @ m3.translate(0, -rules.SLAB_H / 2, 0))
        for age, f in self.ripples:
            kit.draw_ripple(r, f.centre, f.size, (f.floor + 1) * rules.SLAB_H - 0.02, age)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud:
            self._hud()

    # ---------------------------------------------------------------- the interface, sketched
    def _canvas(self):
        from arcadium.engine.canvas import Canvas
        from arcadium.shell import kit

        if not hasattr(self, "_c"):
            self._c = Canvas(self.ctx)
            self.icons = kit.Icons(self.ctx)
        return self._c, kit

    def _hud(self):
        c, kit = self._canvas()
        w, h = self.size
        u = h / 1080
        W, cx = w / u, w / u / 2
        n = len(self.floors) - 1
        gold, glass = (255, 212, 110), (14, 14, 30, 150)
        c.begin(self.window.screen, self.size, scale=u)
        dusk = (40, 24, 84, 120) if self.look.key == "clouds" else (6, 6, 24, 150)     # a soft shade, so that it reads over lit windows and white cloud
        c.shadow(cx - 110, 30, 220, 130, radius=60, blur=100, color=dusk, offset=(0, 0))
        c.shadow(max(cx - 900, 40) - 60, 340, 240, 400, radius=60, blur=110, color=dusk, offset=(0, 0))
        # the floors, in the middle: the one number that matters
        c.text(str(n), cx + 3, 128, 112, (0, 0, 0, 110), weight="bold", align="center")
        c.text(str(n), cx, 124, 112, kit.TEXT, weight="bold", align="center")
        c.text("FLOORS", cx, 158, 18, (226, 226, 240), weight="semibold", align="center", tracking=0.2)
        if self.chain and not self.whole:                             # perfect landings in a row: after the third the floors grow again
            text = f"{self.chain} perfect in a row" if self.chain > 1 else "Perfect"
            tw = c.measure(text, 22, "semibold") + 116
            c.rect(cx - tw / 2, 178, tw, 44, glass, radius=22, border=1.5, border_color=(*gold, 90))
            for k in range(3):
                x = cx - tw / 2 + 24 + k * 20
                c.rect(x - 6, 194, 12, 12, gold if k < self.chain else (255, 255, 255, 50), radius=2.5, rotation=math.pi / 4, intensity=1.2 if k < self.chain else 1.0)
            c.text(text, cx - tw / 2 + 88, 200, 22, gold, weight="semibold", anchor="middle")
        # the climb, at the left: the five heights and where the tower is
        x, top, tall = max(cx - 900, 40), 330, 420
        marks = [(k.name, k.floor) for k in art3d.LOOKS.values()]
        last = 60
        at = lambda f: top + tall * (1 - min(1.0, f / last))  # noqa: E731
        c.rect(x, top, 6, tall, (255, 255, 255, 40), radius=3)
        for k in range(28):
            f0, f1 = k / 28 * last, (k + 1) / 28 * last
            if f0 < n:
                c.rect(x, at(min(f1, n)), 6, at(f0) - at(min(f1, n)) + 1, floor_color(int(f0)), radius=0)
        for name, f in marks:
            here = art3d.place_at(n).name == name
            c.circle(x + 3, at(f), 7 if here else 5, kit.TEXT if n >= f else (150, 150, 170))
            c.text(name, x + 24, at(f), 19 if here else 16, kit.TEXT if here else (206, 206, 224, 170), weight="bold" if here else "medium", anchor="middle")
        c.circle(x + 3, at(min(n, last)), 10, floor_color(n), intensity=1.3)
        c.ring(x + 3, at(min(n, last)), 13, 2.5, kit.TEXT)
        c.end()
        del W

    def _draw_line_up(self):
        """What the tower is made of side by side, from nearer than the game ever goes."""
        r, kit = self.r, self.kit
        w, h = self.size
        t = 2.0
        if not hasattr(self, "bench"):
            B = art3d.Block
            full = B(kit, (-4.45, 0.0), (2.3, 2.3), 0)
            low, up = B(kit, (-1.0, 0.0), (2.6, 2.6), 5), B(kit, (-1.25, 0.18), (2.1, 2.24), 6, (-0.25, 0.18), ((0, 1), (1, -1)))
            low.grow((up.centre, up.size))
            piece = B(kit, (1.75, 0.0), (0.7, 2.6), 12, (0.9, 0.0), ((0, -1),))
            self.bench = (full, low, up, piece, B(kit, (4.35, 0.0), (2.6, 2.6), 20))
        cam = Camera(position=(0.0, 7.4, 12.4), target=(0.0, 0.3, 0.3), fov=30, near=0.5, far=300.0)
        r.shadow_near, r.shadow_distance = 6.0, 30.0
        r.begin(cam, self.env, lights=[], fog=None, time=t)
        turn = m3.rotate_y(-math.pi / 4)
        full, low, up, piece, carried = self.bench
        place = lambda b, y=0.0: m3.translate(b.centre[0] if b is not up else low.centre[0], y, 0.0) @ turn @ (m3.translate(up.centre[0] - low.centre[0], 0, -(up.centre[1] - low.centre[1])) if b is up else m3.identity())  # noqa: E731
        full.draw(r, place(full))
        low.draw(r, place(low))
        up.draw(r, place(up, rules.SLAB_H))
        shift = place(low) @ np.linalg.inv(low.matrix(0.0)) @ m3.translate(0, -low.floor * rules.SLAB_H, 0)
        for k, mats in enumerate(low.bushes):
            if mats is not None:
                r.draw_instanced(kit.shrubs[k], kit.leaf, shift @ mats)
        piece.draw(r, m3.translate(1.75, 0.36, 0.0) @ m3.rotate_y(0.75) @ m3.rotate_z(-0.42))
        carried.draw(r, place(carried, 0.75))
        mats = [m3.translate(4.35, 0.75, 0.0) @ turn @ m3.translate(x, y, z) @ m3.rotate_y(a) for x, y, z, a in t3.lifters(*carried.size)]
        for part, mat in (("body", kit.body), ("trim", kit.trim)):
            r.draw_instanced(kit.lifter[part], mat, mats)
        r.draw_instanced(kit.lifter["lamp"], kit.lamp, mats, np.tile(np.float32([(*art3d.lin(floor_color(20)), 1.0)]), (4, 1)))
        r.draw_instanced(kit.fan, kit.blur, mats)
        if not hasattr(self, "_floor"):
            from arcadium.engine import mesh
            from arcadium.engine.material import Material
            self._floor = (mesh.Mesh(self.ctx, mesh.plane(80, 80)), Material("table", base_color=(70, 66, 92), roughness=0.55))
        r.draw(self._floor[0], self._floor[1], m3.translate(0, -0.002, 0))
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        c, k = self._canvas()
        u = h / 1080
        c.begin(self.window.screen, self.size, scale=u)
        vp = cam.projection(w / h) @ cam.view()
        for name, x in (("A floor", -4.45), ("Cut twice, with a garden", -1.05), ("What was cut off", 1.75), ("Carried in", 4.35)):
            q = vp @ [x, 0.0, 2.75, 1.0]
            sx, sy = (q[0] / q[3] * 0.5 + 0.5) * w / u, (0.5 - q[1] / q[3] * 0.5) * 1080
            tw = c.measure(name, 22, "semibold") + 36
            c.rect(sx - tw / 2, sy, tw, 42, (14, 14, 30, 210), radius=21)
            c.text(name, sx, sy + 21, 22, k.TEXT, weight="semibold", align="center", anchor="middle")
        c.end()


if __name__ == "__main__":
    run(Target)

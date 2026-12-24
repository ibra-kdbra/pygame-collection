"""Marble Garden remake: the target picture and the other scenes for the Direction phase (docs/remakes/marble-garden.md).

    python tools/demos/marble_garden_target.py

One of the game's own courses as a garden hanging above the clouds, played with the game's own physics. Everything is
the engine and everything is made in code: no downloaded assets.

Keys: the arrow keys or W A S D tilt, so does dragging with the mouse; N and B open the next and the last course,
1 to 5 change the garden, R starts again, Tab hides the HUD.
``--look`` picks a scene: hero (default, the target picture), meadow, dusk, orchard, lantern or aurora, or any course
in any garden ("orchard:7"). ``--look cast`` lines up the things that stand on the lawns.
"""

from __future__ import annotations

import math

import numpy as np
import pygame
from common import Demo, run

from arcadium.engine import Frame
from arcadium.engine import math3d as m3
from arcadium.engine.renderer3d import Camera, PointLight, Renderer3D
from arcadium.games.marble_tilt import art3d, cast3d, levels, physics

# each scene: the course and the moment of it that is shown (where the marble is, the tilt, gems taken, the clock)
SCENES = {
    "hero": dict(garden="meadow", course=1, at=(7.35, 5.1), tilt=(0.45, 0.4), got=1, clock=27.4),
    "meadow": dict(course=2, at=(6.4, 5.3), tilt=(0.5, 0.35), got=1, clock=41.2),
    "dusk": dict(course=4, at=(9.2, 4.45), tilt=(-0.5, 0.25), got=2, clock=33.6),
    "orchard": dict(course=6, at=(8.1, 5.35), tilt=(0.55, 0.4), got=2, clock=38.4),
    "lantern": dict(course=10, at=(7.6, 8.5), tilt=(0.6, -0.1), got=1, clock=47.3),
    "aurora": dict(course=11, at=(10.35, 5.4), tilt=(0.4, 0.5), got=3, clock=52.8),
}


class Target(Demo):
    title = "Marble Garden · target scenes"
    help_lines = ("arrows/WASD/drag tilt · N/B course · 1-5 garden · R again",)

    def setup(self):
        ctx = self.ctx
        look = (getattr(getattr(self, "args", None), "look", None) or "hero").lower()
        self.line_up = look == "cast"
        self.frame = Frame(ctx, self.size)
        self.r = r = Renderer3D(ctx, self.size, shadow_size=2048, cascades=2)
        r.ssao_radius, r.ssao_strength = 0.35, 1.2
        r.shadow_softness = 1.4
        self.kits, self.envs, self.cast = {}, {}, None
        self.hud, self.drag = True, None
        self.plot = None
        key, _, course = look.partition(":")                        # "meadow:1" opens another course in a garden
        self._open("meadow" if self.line_up else key, int(course) if course else None)

    def _open(self, key: str, course: int | None = None) -> None:
        s = self.scene = SCENES[key]
        self.key = key
        self.look = look = art3d.LOOKS[s.get("garden", key)]
        self.number = s["course"] if course is None else course % len(levels.COURSES)
        self.course = c = levels.COURSES[self.number]
        if look.key not in self.kits:
            self.kits[look.key] = kit = art3d.Kit(self.ctx, look, self.cast)
            self.cast = kit.cast
            self.envs[look.key] = art3d.environment(self.ctx, look)
        if self.plot is not None:
            self.plot.release()
        self.plot = art3d.Plot(self.kits[look.key], c, seed=self.number)
        self.env = self.envs[look.key]
        self.frame.post.update(**{**art3d.POST, "exposure": 1.0, "saturation": 1.0, "contrast": 1.0, "tint": (1.0, 1.0, 1.0), **look.post})
        self.ball = physics.Marble(c)
        self.turn = m3.identity()
        self.lit = {f: 0.0 for f in c.flags}
        self.left = float(c.time_limit)
        if course is None:                                          # the composed moment
            self.ball.x, self.ball.z = s["at"]
            self.ball.tilt = list(s["tilt"])
            self.left = s["clock"]
            near = sorted(c.gems, key=lambda g: math.dist(physics.centre(g), physics.centre(c.start)))
            self.ball.gems -= set(near[: s["got"]])
            self.ball.collected = s["got"]
            for f in c.flags:
                if f[0] < s["at"][0]:
                    self.ball.flags_seen.add(f)
                    self.lit[f] = 1.0
            self.ball.t = 1.3
            for b in self.ball.bumpers:
                b.update(self.ball.t)
            self.turn = m3.rotate_y(0.7) @ m3.rotate_x(0.5)

    # ---------------------------------------------------------------- playing
    def event(self, e):
        if self.line_up:
            return
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            self.drag = e.pos
        elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
            self.drag = None
        if e.type != pygame.KEYDOWN:
            return
        if e.key == pygame.K_TAB:
            self.hud = not self.hud
        elif e.key in (pygame.K_n, pygame.K_b):
            n = (self.number + (1 if e.key == pygame.K_n else -1)) % len(levels.COURSES)
            self._open(art3d.WORLDS[levels.COURSES[n].world], n)
        elif e.key == pygame.K_r:
            self._open(self.key, self.number)
        elif pygame.K_1 <= e.key <= pygame.K_5:
            self._open(art3d.WORLDS[e.key - pygame.K_1])

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        if self.line_up or self.args.headless:
            return
        k = pygame.key.get_pressed()
        want = [(k[pygame.K_RIGHT] or k[pygame.K_d]) - (k[pygame.K_LEFT] or k[pygame.K_a]), (k[pygame.K_DOWN] or k[pygame.K_s]) - (k[pygame.K_UP] or k[pygame.K_w])]
        if self.drag:
            reach = self.size[1] * 0.16
            want = [max(-1.0, min(1.0, (m - d) / reach)) for m, d in zip(self.mouse, self.drag, strict=True)]
        b = self.ball
        x, z = b.x, b.z
        for kind, _what in b.step(dt, want):
            if kind == "exit":
                b.state = "won"
        self.left = max(0.0, self.left - dt)
        dx, dz = b.x - x, b.z - z
        far = math.hypot(dx, dz)
        if far > 1e-6 and b.state == "play":
            self.turn = _roll(dx / far, dz / far, far / physics.R) @ self.turn
        for f in b.flags_seen:
            self.lit[f] = min(1.0, self.lit[f] + dt * 2.5)
        if b.state == "falling" and b.fall_t > 0.9:
            b.respawn(b.checkpoint)
        elif b.state == "won" and b.exit_t > 1.2:
            self._open(self.key, self.number)

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', 0)} draws · {s.get('instances', 0)} pieces"]

    # ---------------------------------------------------------------- the scene
    def draw(self):
        if self.line_up:
            return self._draw_line_up()
        r, b = self.r, self.ball
        t = 2.0 if self.args.headless else self.time
        w, h = self.size
        cam = art3d.camera(self.course, w / h)
        board = art3d.lean(b.tilt[0] * art3d.TILT, b.tilt[1] * art3d.TILT)
        drop = 5.0 * b.fall_t ** 2 * 1.4 if b.state == "falling" else (min(0.42, 6 * b.exit_t ** 2) if b.state == "won" else 0.0)
        far = float(np.linalg.norm(np.asarray(cam.position)))
        r.shadow_near, r.shadow_distance = far - 12.0, far + 13.0
        r.begin(cam, self.env, lights=self.plot.lights(board, t), fog=None, time=t)
        self.kits[self.look.key].draw_sky(r, cam, t)
        self.plot.draw(r, board, t, gems=b.gems, lit=self.lit, sun=self.env.sun,
                       marble=(art3d.marble_at(self.plot.plan, b.x, b.z, drop), self.turn), bumpers=[(q.x, q.z, q.hit, (0, 0)) for q in b.bumpers])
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
        W = w / u
        course, b = self.course, self.ball
        gold, cyan = (255, 210, 104), (98, 228, 248)
        c.begin(self.window.screen, self.size, scale=u)
        half = min(W / 2, 960) - 44
        left, right, cx = W / 2 - half, W / 2 + half, W / 2
        glass = (12, 18, 22, 172)

        def plate(x, y, pw, ph):
            c.shadow(x, y, pw, ph, radius=ph / 2.6, blur=26, color=(0, 0, 0, 90))
            c.rect(x, y, pw, ph, glass, radius=ph / 2.6, border=1.5, border_color=(255, 255, 255, 34))

        # left: which course
        name = course.name
        nw = max(c.measure(name, 34, "bold"), 170) + 56
        plate(left, 30, nw, 92)
        c.text(f"COURSE {self.number + 1}", left + 28, 58, 15, kit.DIM, weight="semibold", tracking=0.12)
        c.text(name, left + 28, 100, 34, kit.TEXT, weight="bold")
        # middle: the time, over how much of it is left and where the second star is lost
        frac = self.left / course.time_limit
        pw = 320
        plate(cx - pw / 2, 26, pw, 104)
        colour = gold if frac >= 0.35 else (255, 112, 92)
        whole, part = f"{self.left:.1f}".split(".")
        a, d = c.measure(whole, 58, "bold"), c.measure("." + part, 36, "bold")
        c.text(whole, cx - (a + d) / 2, 90, 58, kit.TEXT, weight="bold")
        c.text("." + part, cx - (a + d) / 2 + a, 90, 36, kit.DIM, weight="bold")
        bw = pw - 64
        c.rect(cx - bw / 2, 106, bw, 8, (255, 255, 255, 40), radius=4)
        c.rect(cx - bw / 2, 106, max(8, bw * frac), 8, colour, radius=4, intensity=1.1)
        self.icons.draw(c, "star", cx - bw / 2 + bw * 0.35, 110, 20, kit.TEXT)
        # right: the gems of this course
        n = len(course.gems)
        got = n - len(b.gems)
        step = 34
        gw = max(150, n * step + 40)
        plate(right - gw, 30, gw, 92)
        c.text(f"{got} OF {n} GEMS", right - gw / 2, 58, 15, kit.DIM, weight="semibold", align="center", tracking=0.12)
        for i in range(n):
            x, y = right - gw / 2 + (i - (n - 1) / 2) * step, 90
            c.rect(x - 10, y - 10, 20, 20, cyan if i < got else (255, 255, 255, 46), radius=4, rotation=math.pi / 4, intensity=1.15 if i < got else 1.0)
            if i < got:
                c.rect(x - 4, y - 7, 6, 6, (232, 254, 255), radius=1.5, rotation=math.pi / 4)
        # below, left: a round level that shows the lean of the garden
        r, lx, ly = 48, left + 34, 1080 - 72
        c.shadow(lx - r, ly - r, 2 * r, 2 * r, radius=r, blur=24, color=(0, 0, 0, 110))
        c.circle(lx, ly, r, glass)
        c.ring(lx, ly, r, 5, (222, 176, 96))
        c.ring(lx, ly, r * 0.36, 1.6, (255, 255, 255, 84))
        for k in range(4):
            a = k * math.pi / 2
            c.line(lx + math.cos(a) * r * 0.62, ly + math.sin(a) * r * 0.62, lx + math.cos(a) * r * 0.82, ly + math.sin(a) * r * 0.82, 2, (255, 255, 255, 84))
        dx, dy = b.tilt[0] * r * 0.62, b.tilt[1] * r * 0.62
        c.circle(lx + dx, ly + dy, 10, (226, 36, 66))
        c.circle(lx + dx - 3.4, ly + dy - 3.4, 3, (255, 214, 214))
        c.end()

    def _draw_line_up(self):
        """The things of the lawns side by side, from nearer than the game ever goes."""
        r, kit = self.r, self.kits["meadow"]
        w, h = self.size
        t = 2.0
        if not hasattr(self, "bench"):
            self.bench = art3d.Bench(kit)
        cam = Camera(position=(0.0, 6.3, 6.6), target=(0.0, 0.34, 0.1), fov=28.5, near=0.1, far=200.0)
        r.shadow_near, r.shadow_distance = 3.0, 16.0
        r.begin(cam, self.env, lights=[PointLight((2.96, 0.4, 0.3), cast3d.CUP, 1.2, 2.4, soft=0.4)], fog=None, time=t)
        kit.draw_sky(r, cam, t, wide=1.7)
        self.bench.draw(r, t, self.env.sun)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        c, kit = self._canvas()
        u = h / 1080
        c.begin(self.window.screen, self.size, scale=u)
        vp = cam.projection(w / h) @ cam.view()
        for name, x in art3d.Bench.PLACES:
            q = vp @ [x, 0.0, art3d.Bench.Z + 0.72, 1.0]
            sx, sy = (q[0] / q[3] * 0.5 + 0.5) * w / u, (0.5 - q[1] / q[3] * 0.5) * 1080
            tw = c.measure(name, 22, "semibold") + 30
            c.rect(sx - tw / 2, sy, tw, 40, (12, 18, 22, 210), radius=20)
            c.text(name, sx, sy + 20, 22, kit.TEXT, weight="semibold", align="center", anchor="middle")
        c.end()


def _roll(dx: float, dz: float, angle: float) -> np.ndarray:
    """The turn of a ball that rolls towards (dx, dz)."""
    a = math.atan2(-dz, dx)
    return m3.rotate_y(a) @ m3.rotate_z(-angle) @ m3.rotate_y(-a)


if __name__ == "__main__":
    run(Target)

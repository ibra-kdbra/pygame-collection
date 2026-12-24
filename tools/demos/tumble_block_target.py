"""Tumble Block remake: the target picture and the other scenes for the Direction phase (docs/remakes/tumble-block.md).

    python tools/demos/tumble_block_target.py

One of the game's own levels as a temple of pillars standing in a lake, played with the game's own rules. Everything is the
engine and everything is made in code: no downloaded assets.

Keys: the arrow keys or W A S D roll the block, Q and E turn the view, Tab picks the other cube, U takes a move back, R starts
again, N and B open the next and the last level, 1 to 4 change the place, F1 hides the HUD.
``--look`` picks a scene: hero (default, the target picture), meadow, dusk, frost, neon, bridge (one that waits to come up) or
twins (the block split in two); or any level in any place ("frost:7"), turned by so many quarters too ("frost:7:2").
``--look cast`` lines up the block, its two cubes and the floors that do something.
"""

from __future__ import annotations

import math

import pygame
from common import Demo, run

from arcadium.engine import Frame
from arcadium.engine import math3d as m3
from arcadium.engine.renderer3d import Camera, Renderer3D
from arcadium.games.block_roll import art3d, levels, rules

ROLL = 0.25                                          # seconds a roll takes, as in the game
SLIDE = 0.8                                          # and a bridge to come up
# everything that stands on the floors, for "--look cast": the row behind, and the row before it
CAST = rules.Level("Cast", """
S.#.#.p.f.G
...........
...........
.a.B.1.3.T.
""")
NAMES = {(0, 3): "The block", (2, 3): "Blue cube", (4, 3): "Pink cube", (6, 3): "Where a cube lands", (8, 3): "Breaking floor", (10, 3): "Goal",
         (1, 0): "Round plate", (3, 0): "Square plate", (5, 0): "Bridge", (7, 0): "Bridge, waiting", (9, 0): "Splitter"}
# each scene: a level, how many moves of its shortest solution have been made, how much of the next one, and the view's quarter
SCENES = {
    "hero": dict(place="meadow", level=5, moves=9, part=0.42),
    "meadow": dict(place="meadow", level=3, moves=4, part=0.0),
    "dusk": dict(place="dusk", level=9, moves=6, part=0.0),
    "frost": dict(place="frost", level=13, moves=8, part=0.0),
    "neon": dict(place="neon", level=19, moves=9, part=0.0),
    "bridge": dict(place="dusk", level=7, moves=1, part=0.4),
    "twins": dict(place="neon", level=22, moves=13, part=0.0),
}


def ease(t: float) -> float:
    """How the classic window tips the block: slowly over the edge, then down."""
    return t * t * (1.6 - 0.6 * t)


class Target(Demo):
    title = "Tumble Block · target scenes"
    help_lines = ("arrows/WASD roll · Q/E turn · Tab cube · U undo · R again", "N/B level · 1-4 place · F1 HUD")

    def setup(self):
        ctx = self.ctx
        look = (getattr(getattr(self, "args", None), "look", None) or "hero").lower()
        self.line_up = look == "cast"
        self.frame = Frame(ctx, self.size)
        self.r = r = Renderer3D(ctx, self.size, shadow_size=2048, cascades=2)
        r.ssao_radius, r.ssao_strength = 0.5, 1.35
        r.shadow_softness = 1.3
        self.shared = art3d.Shared(ctx)
        self.kits, self.envs, self.lakes = {}, {}, {}
        self.block = art3d.Block(self.shared)
        self.hud = True
        key, level, turn = (look.split(":") + ["", ""])[:3]
        self._open("meadow" if self.line_up else key, int(level) if level else None)
        self.turn = self.want = float(turn or self.turn)

    def _open(self, key: str, level: int | None = None) -> None:
        """A scene as it was composed, or a level of the game from its start in any of the four places."""
        s = SCENES[key]
        self.place = s["place"]
        self.number = s["level"] if level is None else level % len(levels.LEVELS)
        self.level = lv = levels.LEVELS[self.number]
        self.look = art3d.LOOKS[self.place]
        if self.line_up:
            self.level = lv = CAST
        if self.place not in self.kits:
            self.kits[self.place] = art3d.Kit(self.shared, self.place)
            self.envs[self.place] = art3d.environment(self.ctx, self.look)
        self.kit = self.kits[self.place]
        self.board = art3d.Board(lv, self.number)
        if hasattr(self, "lake"):
            self.lake.release()
        self.lake = art3d.Lake(self.kit, lv, self.number)
        self.env = self.envs[self.place]
        self.frame.post.update(**{**art3d.POST, "exposure": 1.0, "saturation": 1.0, "contrast": 1.0, "tint": (1.0, 1.0, 1.0), **self.look.post})
        self.state, self.past, self.cube = lv.initial(), [], 0
        self.roll, self.fall = None, None
        self.turn = self.want = float(s.get("turn", 0))
        if level is None and not self.line_up:
            path = rules.solve(lv)
            for cube, d in path[: s["moves"]]:
                self.past.append(self.state)
                self.cube = cube or 0
                self.state = rules.step(lv, self.state, d, self.cube).state
            if s["part"]:
                cube, d = path[s["moves"]]
                self._move(d, cube or 0)
                self.roll["k"] = s["part"]
        self.rise = [float(self._mask() >> g & 1) for g in range(3)]
        self.eye = self._middle()

    def _mask(self) -> int:
        return self.state[-1]

    # ---------------------------------------------------------------- playing
    def event(self, e):
        if self.line_up or e.type != pygame.KEYDOWN:
            return
        ways = {pygame.K_UP: 0, pygame.K_w: 0, pygame.K_LEFT: 1, pygame.K_a: 1, pygame.K_DOWN: 2, pygame.K_s: 2, pygame.K_RIGHT: 3, pygame.K_d: 3}
        if e.key in ways and self.roll is None and self.fall is None:
            away = [(0, 1), (-1, 0), (0, -1), (1, 0)][(ways[e.key] - round(self.want)) % 4]          # as the view stands now
            self._move(rules.DIRS.index(away), self.cube)
        elif e.key in (pygame.K_q, pygame.K_e):
            self.want += 1 if e.key == pygame.K_e else -1
        elif e.key == pygame.K_TAB and self.state[0] == 1:
            self.cube = 1 - self.cube
        elif e.key in (pygame.K_u, pygame.K_z) and self.past and self.roll is None:
            self.state, self.fall = self.past.pop(), None
        elif e.key == pygame.K_r:
            self._open(self.place, self.number)
        elif e.key in (pygame.K_n, pygame.K_b):
            n = (self.number + (1 if e.key == pygame.K_n else -1)) % len(levels.LEVELS)
            self._open(art3d.PLACES[levels.LEVELS[n].world], n)
        elif pygame.K_1 <= e.key <= pygame.K_4:
            self._open(art3d.PLACES[e.key - pygame.K_1], self.number)
        elif e.key == pygame.K_F1:
            self.hud = not self.hud

    def _move(self, d: int, cube: int) -> None:
        got = rules.step(self.level, self.state, d, cube)
        if got is None:
            return
        # where the block is before a plate, the teleporter or the other cube change what it is
        if self.state[0] == 0:
            _b, x, z, o, mask = self.state
            raw = (0, *rules._roll_block(x, z, o, d), mask)
        else:
            raw = list(self.state)
            raw[1 + 2 * cube] += rules.DIRS[d][0]
            raw[2 + 2 * cube] += rules.DIRS[d][1]
        self.roll = dict(d=d, cube=cube, k=0.0, got=got, raw=tuple(raw), before=self.state)

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        if self.line_up or self.args.headless:
            return
        self.turn += (self.want - self.turn) * min(1.0, 7 * dt)
        for g in range(3):
            up = float(self._mask() >> g & 1)
            self.rise[g] += max(-dt / SLIDE, min(dt / SLIDE, up - self.rise[g]))
        if self.roll is not None:
            self.roll["k"] = min(1.0, self.roll["k"] + dt / ROLL)
            if self.roll["k"] >= 1.0:
                self._land()
        elif self.fall is not None:
            self.fall += dt
            if self.fall > 1.1:
                self.state, self.fall = (self.past.pop() if self.past else self.level.initial()), None
        mid = self._middle()
        self.eye = tuple(a + (b - a) * min(1.0, 3 * dt) for a, b in zip(self.eye, mid, strict=True))

    def _land(self):
        got, self.roll = self.roll["got"], None
        self.past.append(self.state)
        self.state = got.state
        if got.fell:
            self.fall = 0.0
        elif got.won:
            self._open(art3d.PLACES[levels.LEVELS[(self.number + 1) % 24].world], (self.number + 1) % 24)

    def _bodies(self) -> list:
        """What stands on the floors now: (which cube, or None for the whole block, its matrix)."""
        if self.roll is not None:
            q = self.roll
            at = art3d.rolling(self.level, q["before"], q["raw"], q["d"], ease(q["k"]), q["cube"])
            if self.state[0] == 0:
                return [(None, at)]
            return [(q["cube"], at), (1 - q["cube"], art3d.pose(self.level, self.state, 1 - q["cube"]))]
        down = m3.translate(0, -9.0 * self.fall ** 2, 0) if self.fall is not None else m3.identity()
        if self.state[0] == 0:
            return [(None, down @ art3d.pose(self.level, self.state))]
        return [(i, art3d.pose(self.level, self.state, i)) for i in (0, 1)]

    def _middle(self) -> tuple:
        got = self._bodies()
        m = next((m for i, m in got if i == self.cube), got[0][1])
        return tuple(float(v) for v in m[:3, 3])

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', 0)} draws · {s.get('instances', 0)} pieces"]

    # ---------------------------------------------------------------- the scene
    def draw(self):
        if self.line_up:
            return self._draw_line_up()
        r, look = self.r, self.look
        t = 2.0 if self.args.headless else self.time
        cam = art3d.camera(self.level, self.turn, self.eye)
        far = math.dist(cam.position, cam.target)
        r.shadow_near, r.shadow_distance = max(1.0, far - 9.0), far + 16.0
        bodies = self._bodies()
        mid = self._middle()
        lamps = self.board.lights(look) + self.lake.lights(mid)
        for _i, m in bodies:
            lamps += self.block.light(look, m[:3, 3])
        r.wind = (0.5, 0.2)
        r.begin(cam, self.env, lights=lamps, fog=art3d.fog(look), time=t)
        self.block.eye = cam.position
        self.lake.draw(r, t)
        on = {c for c in rules.cells(self.state)} if self.roll is None else set()
        self.board.draw(r, self.kit, self.rise, t, pressed=on)
        for i, m in bodies:
            if i is None:
                self.block.draw(r, m, t)
            else:
                self.block.draw_cube(r, i, m, t, on=i == self.cube)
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
        lv, gold = self.level, (255, 210, 104)
        c.begin(self.window.screen, self.size, scale=u)
        half = min(W / 2, 960) - 44
        left, right, cx = W / 2 - half, W / 2 + half, W / 2
        glass = (12, 18, 24, 176)

        def plate(x, y, pw, ph):
            c.shadow(x, y, pw, ph, radius=ph / 2.6, blur=26, color=(0, 0, 0, 90))
            c.rect(x, y, pw, ph, glass, radius=ph / 2.6, border=1.5, border_color=(255, 255, 255, 34))

        # left: which level, and the place it is in
        world = art3d.LOOKS[art3d.PLACES[lv.world]].name.upper()
        nw = max(c.measure(lv.name, 34, "bold"), 190) + 56
        plate(left, 30, nw, 92)
        c.text(f"{world} \u00b7 LEVEL {self.number + 1}", left + 28, 58, 15, kit.DIM, weight="semibold", tracking=0.12)
        c.text(lv.name, left + 28, 100, 34, kit.TEXT, weight="bold")
        # middle: the moves made, on the way to the stars they cost
        moves = len(self.past) + (self.roll is not None)
        best = levels.PARS[self.number]
        two = best + max(2, best // 2)               # the last move that still gives two stars
        pw = 340
        plate(cx - pw / 2, 26, pw, 108)
        n = str(moves)
        a, d = c.measure(n, 56, "bold"), c.measure("moves", 24, "semibold")
        c.text(n, cx - (a + d + 12) / 2, 86, 56, kit.TEXT, weight="bold")
        c.text("moves", cx - (a + d + 12) / 2 + a + 12, 86, 24, kit.DIM, weight="semibold")
        bw, x0, y0 = pw - 68, cx - (pw - 68) / 2, 108
        c.rect(x0, y0 - 4, bw, 8, (255, 255, 255, 40), radius=4)
        c.rect(x0, y0 - 4, max(8, bw * min(1.0, moves / (two + 1))), 8, gold, radius=4, intensity=1.1)
        for at in (best, two):
            self.icons.draw(c, "star", x0 + bw * at / (two + 1), y0, 21, gold if moves <= at else (150, 150, 160))
        # right: a hint, a move back, start again
        r = 27
        for i, icon in enumerate(("restart", "undo", "bulb")):
            x = right - r - i * (2 * r + 14)
            c.shadow(x - r, 76 - r, 2 * r, 2 * r, radius=r, blur=22, color=(0, 0, 0, 90))
            c.circle(x, 76, r, glass, border=1.5, border_color=(255, 255, 255, 40))
            self.icons.draw(c, icon, x, 76, 26, kit.TEXT)
        # below, left: how the view stands, a quarter to a mark, with the way the arrow keys go
        lx, ly, rr = left + 40, 1080 - 78, 38
        c.shadow(lx - rr, ly - rr, 2 * rr, 2 * rr, radius=rr, blur=22, color=(0, 0, 0, 110))
        c.circle(lx, ly, rr, glass, border=1.5, border_color=(255, 255, 255, 40))
        for k in range(4):
            a = k * math.pi / 2 - art3d.YAW - self.turn * math.pi / 2 - math.pi / 2
            on = k == 0
            c.line(lx + math.cos(a) * rr * 0.5, ly + math.sin(a) * rr * 0.5, lx + math.cos(a) * rr * 0.8, ly + math.sin(a) * rr * 0.8, 4 if on else 2.5, gold if on else (255, 255, 255, 110))
        keys = (("Q E", "Turn"), *((("Tab", "Other cube"),) if self.state[0] == 1 else ()))
        x = lx + rr + 14
        plate(x, ly - 28, 20 + sum(max(c.measure(k, 16, "semibold") + 18, 30) + 36 + c.measure(n, 18) for k, n in keys), 56)
        x += 20
        for key, label in keys:
            x += kit.keycap(c, x, ly - 16, key, label)
        c.end()

    def _draw_line_up(self):
        """The block, its cubes and every kind of floor, from nearer than the game goes."""
        r, look, lv = self.r, self.look, self.level
        t = 2.0
        mid = art3d.framing(lv)[0]
        cam = Camera(position=(mid[0], 8.6, mid[2] + 11.4), target=(mid[0], -0.35, mid[2] + 0.1), fov=28.0, near=1.0, far=300.0)
        r.shadow_near, r.shadow_distance = 6.0, 30.0
        spots = {n: art3d.tp.place(lv, cell) for cell, n in NAMES.items()}
        block = m3.translate(*spots["The block"]) @ m3.translate(0, 1.0, 0)
        r.begin(cam, self.env, lights=self.board.lights(look), fog=art3d.fog(look), time=t)
        self.block.eye = cam.position
        self.lake.draw(r, t)
        self.board.draw(r, self.kit, (1.0, 0.0, 0.42), t)
        self.block.draw(r, block, t)
        for i, n in enumerate(("Blue cube", "Pink cube")):
            self.block.draw_cube(r, i, m3.translate(*spots[n]) @ m3.translate(0, art3d.tp.HALF, 0), t)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        c, kit = self._canvas()
        w, h = self.size
        u = h / 1080
        c.begin(self.window.screen, self.size, scale=u)
        vp = cam.projection(w / h) @ cam.view()
        for name, (x, _y, z) in spots.items():
            q = vp @ [x, (-1.35 if "waiting" in name else 0.0) - 0.72, z + 0.5, 1.0]
            sx, sy = (q[0] / q[3] * 0.5 + 0.5) * w / u, (0.5 - q[1] / q[3] * 0.5) * 1080
            tw = c.measure(name, 21, "semibold") + 28
            c.rect(sx - tw / 2, sy, tw, 38, (12, 18, 24, 214), radius=19)
            c.text(name, sx, sy + 19, 21, kit.TEXT, weight="semibold", align="center", anchor="middle")
        c.end()


if __name__ == "__main__":
    run(Target)

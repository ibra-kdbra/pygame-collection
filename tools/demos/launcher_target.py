"""The launcher's new look: the target scene for its Direction phase.

    python tools/demos/launcher_target.py

A toy room. Every game is a toy on the shelves, with its name under it; the chosen one jumps into the arch of the mark and plays,
and the whole room takes on its colour.

Keys: the arrows or the mouse choose, letters find a game by its name, Enter plays, F2 brings the settings down.
``--look`` opens at a game (by its id), at ``settings`` or at ``logo``.
"""

from __future__ import annotations

import functools
import importlib
import math
import pkgutil
import tempfile
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pygame
from common import Demo, run

import arcadium.games
from arcadium.engine import Frame
from arcadium.engine import math3d as m3
from arcadium.engine import mesh
from arcadium.engine.canvas import Canvas
from arcadium.engine.environment import Environment
from arcadium.engine.material import Material
from arcadium.engine.renderer3d import Camera, PointLight, Renderer3D
from arcadium.shell import backdrops
from arcadium.shell import brand as hs
from arcadium.shell import stage3d as st
from arcadium.shell import toys3d as ty
from arcadium.shell import worlds3d as ws
from arcadium.shell.board3d import Board

LAMPS = [PointLight((-2.62, 2.5, 0.2), (255, 176, 92), 5.0, 4.2, soft=0.5), PointLight((-2.62, 4.4, 2.6), (255, 226, 180), 9.0, 7.0, soft=0.5)]
GONE = {"twofold", "crate_pusher", "minefield", "blockfall", "brickstorm", "serpent", "grid_defense"}       # being taken out on another branch
CAM = Camera((0.0, 2.0, 10.0), (0.0, 2.0, 0.0), fov=30, near=0.5, far=200)
SUN = (255, 158, 36)
CREAM, SOFT, INK = (255, 246, 226), (242, 226, 200), (38, 26, 46)
ROOM = """
#version 430
in vec2 v_uv0; out vec4 o;
uniform sampler2D own, wall, own_bare, wall_bare;
uniform sampler2D cloth, cloth_was;
uniform float aspect;
uniform vec3 paint; uniform vec4 taken, eye, arch;     // eye: its place, and how wide it sees; arch: middle, inner radius, spring, back
uniform float dusk, hunt;                              // how dark the room is round the arch, and the shelves round what was looked for
uniform vec4 shelves, found[37]; uniform int n_found;
uniform vec4 look;                                     // the camera's push into the arch: how far, where to; and how much of the new cloth is up
const float DEEP = 0.42;
float inside(vec2 p) {                                 // how far inside the arch's opening
    p.x -= arch.x;
    return arch.y - (p.y > arch.z ? length(p - vec2(0, arch.z)) : abs(p.x));
}
void main() {
    vec2 ndc = (v_uv0 * 2.0 - 1.0) / look.x + look.yz, v_uv = ndc * 0.5 + 0.5;
    vec3 ray = vec3(ndc.x * eye.w * aspect, ndc.y * eye.w, -1.0);
    bool gone = all(greaterThan(v_uv, taken.xy)) && all(lessThan(v_uv, taken.zw));     // the chosen toy is not on its shelf
    vec3 c = gone ? texture(own_bare, v_uv).rgb + texture(wall_bare, v_uv).rgb * paint : texture(own, v_uv).rgb + texture(wall, v_uv).rgb * paint;
    if (hunt > 0.0) {
        vec2 q = min(v_uv - shelves.xy, shelves.zw - v_uv);
        float hide = smoothstep(0.0, 0.004, min(q.x, q.y));
        for (int i = 0; i < n_found; i++) {
            vec2 e = min(v_uv - found[i].xy, found[i].zw - v_uv);
            hide *= 1.0 - smoothstep(-0.002, 0.004, min(e.x, e.y));
        }
        c *= mix(1.0, 0.13, hide * hunt);
    }
    vec2 back = eye.xy + ray.xy * (eye.z - arch.w), front = eye.xy + ray.xy * (eye.z - arch.w - DEEP);
    float in_back = inside(back), seen = min(min(in_back, inside(front)), back.y - 0.735);
    float ring = inside(front) + 0.22;                 // the arch itself stays lit
    c *= mix(1.0, 0.1, dusk * (1.0 - smoothstep(-0.25, 0.0, ring)));
    float shown = smoothstep(-0.004, 0.006, seen);
    if (shown > 0.0) {                                 // the cloth hangs at the back, darker where the arch shades it
        vec2 at = vec2((back.x - arch.x) / 3.3 + 0.5, 1.0 - (back.y - 0.7) / 3.3);
        float up = smoothstep(-0.02, 0.02, look.w * 2.3 - length(back - vec2(arch.x, 2.1)));
        vec3 k = pow(mix(texture(cloth_was, at).rgb, texture(cloth, at).rgb, up), vec3(2.2));
        k *= mix(0.45, 1.0, smoothstep(0.0, 0.5, in_back)) * mix(0.7, 1.0, smoothstep(0.72, 1.1, back.y));
        c = mix(c, k * 1.5, shown);
    }
    o = vec4(c, 1.0);
}"""
QUAD = """
#version 430
out vec2 v_uv0;
void main() { vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2)); v_uv0 = p; gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0); }"""


def shelve(games: list) -> list:
    """The games on their shelves: rows of (kind, games), a kind that is too long going on to the next."""
    kind_of = {"hyperdrive": "action", "neon_highway": "action", "skyline_stack": "arcade", "block_roll": "puzzle", "marble_tilt": "puzzle", "lantern_maze": "puzzle"}
    rows = []
    for key, label in (("action", "Action"), ("puzzle", "Puzzle"), ("arcade", "Arcade"), ("classic", "Classic")):
        some = sorted((g for g in games if kind_of.get(g.id, g.category) == key), key=lambda g: g.title)
        per = math.ceil(len(some) / math.ceil(len(some) / st.COLS))
        rows += [(label, some[i:i + per]) for i in range(0, len(some), per)]
    return rows


def all_games() -> list:
    names = [m.name for m in pkgutil.iter_modules(arcadium.games.__path__) if m.ispkg and m.name not in GONE]
    return [importlib.import_module(f"arcadium.games.{n}").INFO for n in names]


class Target(Demo):
    title = "Arcadium"

    def setup(self):
        ctx = self.ctx
        look = self.args.look or "dune_runner"
        self.logo = look == "logo"
        self.canvas = Canvas(ctx)
        self.frame = Frame(ctx, self._lines())
        self.r = r = Renderer3D(ctx, self.frame.size, shadow_size=2048, cascades=1)
        r.ssao_radius, r.ssao_strength = 0.22, 1.2
        r.shadow_distance = 16.0
        self.env = Environment.sky(ctx, elevation=math.radians(48), azimuth=math.radians(128), haze=2.4, sun_intensity=6.0, brightness=3.6, ground=(170, 160, 130), size=(512, 256), samples=48)
        self.env.intensity = 0.42
        self.frame.post.update(bloom=0.06, exposure=1.34, contrast=1.06, saturation=1.16, vignette=0.0)
        self.rows = shelve(all_games())
        self.spots = {g.id: (i, j) for i, (_k, some) in enumerate(self.rows) for j, g in enumerate(some)}
        self.count = len(self.spots)
        self.worlds = {g: functools.partial(ty.Toy, game=g) for g in ty.PLAY} | {w.id: w for w in ws.WORLDS}
        self.maker, self.painter, self.rush = (ThreadPoolExecutor(1) for _ in range(3))
        self.room = ctx.program(vertex_shader=QUAD, fragment_shader=ROOM)
        self.quad = ctx.vertex_array(self.room, [])
        self.paint = np.array(st.wall_colour(next(g for _k, some in self.rows for g in some if g.id == "dune_runner").color))
        self.stage = self.shown = None
        self.floor, self.m_floor = mesh.Mesh(ctx, ty._shape("rod")), Material("floor", base_color=(255, 176, 60), roughness=0.5)
        self.at = self.spots.get(look, self.spots["dune_runner"])
        self.since, self.open, self.lift, self.typed, self.typed_at = 9.0, 0.0, 0.0, "", 0.0
        self.sign = look == "settings"
        self.down = float(self.sign)
        self.cloths, self.cloth, self.cloth_was, self.cloth_up = {}, None, None, 1.0
        self.hunt = self.dusk = 0.0
        self.board = None
        self.ring = None

    def _lines(self) -> tuple:
        w, h = self.size
        k = min(1.0, 1440 / h)
        return round(w * k), round(h * k)

    # ---------------------------------------------------------------- what stands where
    @property
    def game(self):
        return self.rows[self.at[0]][1][self.at[1]]

    def thing(self, info, wait: bool = False):
        """The game's toy or world, or None while it is still being made."""
        made = self.worlds[info.id]
        if isinstance(made, Future):
            if info.id in ty.PLAY and made.cancel():  # still in the queue, and quick to make: now, not after the others
                made = self.worlds[info.id] = ty.Toy(self.ctx, info.id)
            else:
                made = self.worlds[info.id] = made.result() if wait or made.done() else made
        if isinstance(made, Future):
            return None
        if not isinstance(made, ws.World):
            made = self.worlds[info.id] = made(self.ctx)
        return made if wait or made.ready() else None

    def _hang(self) -> None:
        """The chosen game's cloth, painted on the other thread; the last one stays up until it is there."""
        g = self.game.id
        if not self.cloths:                          # all of them ahead of time, this one first
            self.cloths = {k: self.painter.submit(backdrops.cloth, k) for k in sorted(self.spots, key=lambda k: k != g)}
        got = self.cloths[g]
        if isinstance(got, Future):
            if got.cancel():                         # not begun: ahead of the others
                got = self.cloths[g] = self.rush.submit(backdrops.cloth, g)
            if not (got.done() or self.cloth is None):
                return
            t = self.ctx.texture((backdrops.SIZE,) * 2, 3, got.result().tobytes(), alignment=1)
            t.build_mipmaps()
            t.filter = (self.ctx.LINEAR_MIPMAP_LINEAR, self.ctx.LINEAR)
            got = self.cloths[g] = t
        if got is not self.cloth:
            self.cloth_was, self.cloth, self.cloth_up = self.cloth or got, got, 0.0

    def _paint_stage(self) -> list:
        """Draw what never moves four times: with the wall white and black, and with and without the toys."""
        f, r = self.frame, self.r
        shots = []
        r.sky = False
        for toys in (True, False):
            for white in (1.0, 0.0):
                room = st.Room(self.ctx, white)
                f.begin()
                r.begin(CAM, self.env, lights=LAMPS)
                room.draw(r)
                for i, (_kind, some) in enumerate(self.rows if toys else ()):
                    for j, info in enumerate(some):
                        self.thing(info, wait=True).draw(r, st.small(i, j, self.thing(info, wait=True).top), 0.0)
                r.render(f)
                self.ctx.copy_framebuffer(f.resolved_fbo, f.scene_fbo)
                shots.append(np.frombuffer(f.color.read(), np.float16).reshape(f.size[1], f.size[0], 4)[..., :3].astype(np.float32))
        out = []
        for white, black in (shots[:2], shots[2:]):
            out += [np.clip(black, 0, 60).astype(np.float16), np.clip(white - black, 0, 60).astype(np.float16)]
        return out

    def _open_stage(self) -> None:
        here = Path(tempfile.gettempdir()) / "arcadium-launcher-target"
        here.mkdir(exist_ok=True)
        saved = here / "room-{}x{}.npy".format(*self.frame.size)
        if saved.exists() and not self.args.fresh:
            pictures = np.load(saved)
            for g in sorted(self.worlds, key=lambda g: (g != self.game.id, getattr(self.worlds[g], "heavy", False))):       # made meanwhile, on another thread
                if not isinstance(self.worlds[g], ws.World):
                    self.worlds[g] = self.maker.submit(self.worlds[g], self.ctx)
        else:
            pictures = np.stack(self._paint_stage())
            np.save(saved, pictures)
        self.stage = []
        for img in pictures:
            t = self.ctx.texture((img.shape[1], img.shape[0]), 3, img.tobytes(), dtype="f2", alignment=1)
            t.filter = (self.ctx.LINEAR, self.ctx.LINEAR)
            t.repeat_x = t.repeat_y = False
            self.stage.append(t)

    def _lay(self) -> None:
        """The room, in the colour it has now, without the toy that is on the stage."""
        p, h = self.room, 1080.0
        w = h * self.size[0] / self.size[1]
        for i, name in enumerate(("own", "wall", "own_bare", "wall_bare")):
            self.stage[i].use(i)
            p[name].value = i
        self._hang()
        for i, name in ((4, "cloth"), (5, "cloth_was")):
            getattr(self, name).use(i)
            p[name].value = i
        tall = math.tan(math.radians(self.fov / 2))
        p["eye"].value, p["aspect"].value = (*CAM.position, tall), self.size[0] / self.size[1]
        p["arch"].value = (st.ARCH[0], st.ARCH[1] - st.ARCH[2], st.SPRING, st.BACK)
        p["look"].value = (self.zoom, *self.aim, self.cloth_up)
        def seen(x, y, bw, bh):
            return x / w, 1 - (y + bh) / h, (x + bw) / w, 1 - y / h

        hit = self._found() if self.typed else []
        self.hunt += (float(bool(self.typed)) - self.hunt) * 0.25
        rects = [seen(bx, by, bw, bh + 36) for bx, by, bw, bh in map(self._box, hit)]
        p["found"].write(np.array(rects + [(0, 0, 0, 0)] * (37 - len(rects)), np.float32).tobytes())
        p["n_found"].value, p["hunt"].value, p["dusk"].value = len(rects), self.hunt if self.hunt > 0.02 else 0.0, self.dusk
        (x0, y0), (x1, y1) = self._spot((st.LEFT - 0.42, st.LOW + 5 * st.STEP - 0.05, 0.5)), self._spot((st.LEFT + 7 * st.PITCH + 0.42, st.LOW - 0.22, 0.5))
        p["shelves"].value = seen(x0, y0, x1 - x0, y1 - y0)
        x, y, bw, bh = self._box(self.at)
        p["paint"].value = tuple(float(v) for v in self.paint)
        p["taken"].value = seen(x, y, bw, bh) if self.shown and not self.typed else (0, 0, 0, 0)
        self.ctx.disable(self.ctx.DEPTH_TEST | self.ctx.BLEND | self.ctx.CULL_FACE)
        self.quad.render(vertices=3)

    # ---------------------------------------------------------------- choosing
    def _found(self) -> list:
        """Where the games are whose name, or a word of it, starts with what was typed."""
        if self.time - self.typed_at > 1.6:
            self.typed = ""
        return [(i, j) for i, (_k, some) in enumerate(self.rows) for j, g in enumerate(some)
                if g.title.lower().startswith(self.typed) or any(v.startswith(self.typed) for v in g.title.lower().split())]

    def _choose(self, at) -> None:
        if at != self.at:
            self.at, self.since, self.open, self.shown = at, 0.0, 0.0, None

    def event(self, e):
        i, j = self.at
        if e.type == pygame.KEYDOWN:
            ways = {pygame.K_LEFT: (0, -1), pygame.K_RIGHT: (0, 1), pygame.K_UP: (-1, 0), pygame.K_DOWN: (1, 0)}
            if e.key == pygame.K_F2:
                self.sign = not self.sign
            elif self.sign:
                return
            elif e.key in ways:
                di, dj = ways[e.key]
                i = (i + di) % len(self.rows)
                n = len(self.rows[i][1])
                self._choose((i, (j + dj) % n if dj else min(j, n - 1)))
            elif e.key == pygame.K_RETURN:
                self.open = 1.0 - self.open
            elif e.unicode.isalpha():
                self.typed = (self.typed if self.time - self.typed_at < 1.6 else "") + e.unicode.lower()
                self.typed_at = self.time
                for at in self._found()[:1]:
                    self._choose(at)
        elif e.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN) and not self.sign:
            x, y = e.pos
            for at in self.spots.values():
                bx, by, bw, bh = self._box(at)
                s = self.size[1] / 1080
                if bx * s <= x < (bx + bw) * s and by * s <= y < (by + bh) * s:
                    self._choose(at)

    def update(self, dt):
        self.fov = math.degrees(2 * math.atan(math.tan(math.radians(15)) * max(1.0, 16 / 9 / (self.size[0] / self.size[1]))))      # a squarer screen sees as far to the sides
        CAM.fov, CAM.shift = self.fov, (0.0, 0.0)
        w, h = self.size
        q = CAM.projection(w / h) @ CAM.view() @ np.array([st.ARCH[0], 2.05, -0.5, 1.0])
        e = ty.ease(self.lift / 0.5)                       # Play: the camera goes in through the arch
        self.zoom = 1 + 0.55 * e
        self.dusk = e
        self.aim = tuple(float(q[i] / q[3] * (1 - (1 - e) / self.zoom)) for i in (0, 1))
        if self.frame.size != self._lines():
            self.frame.resize(self._lines())
            self.stage = None
        self.since += dt
        self.down += (float(self.sign) - self.down) * min(1.0, 9 * dt)
        self.lift = min(1.0, max(0.0, self.lift + (dt if self.open else -4 * dt) / 1.5))
        self.cloth_up = min(1.0, self.cloth_up + dt / 0.45)
        self.paint += (np.array(st.wall_colour(self.game.color)) - self.paint) * min(1.0, 9 * dt)
        x, y, room, _size, wide = self._name(self.at)
        wide = max(min(room, wide + 22), wide + 8)
        want = np.array((x - wide / 2, y - 21, wide, 29), float)
        self.ring = want if self.ring is None else self.ring + (want - self.ring) * min(1.0, 20 * dt)

    def _spot(self, p) -> tuple:
        """Where a place in the scene is on the interface's 1080 lines."""
        w, h = self.size
        q = CAM.projection(w / h) @ CAM.view() @ np.array([*p, 1.0])
        return (q[0] / q[3] + 1) / 2 * 1080 * w / h, (1 - q[1] / q[3]) / 2 * 1080

    def _box(self, at) -> tuple:
        x, y, z = st.place(*at)
        half = st.PITCH / 2
        (x0, y0), (x1, y1) = self._spot((x - half, y + 0.56, z)), self._spot((x + half, y + 0.004, z + 0.27))
        return x0, y0, x1 - x0, y1 - y0

    def _name(self, at) -> tuple:
        """Where its name goes on the shelf's edge: the middle, the line, how wide the place is, the letters' size and how wide they come."""
        x, y, z = st.place(*at)
        (x0, y0), (x1, _y) = self._spot((x - st.PITCH / 2, y - 0.105, z + 0.355)), self._spot((x + st.PITCH / 2, y - 0.105, z + 0.355))
        title = self.rows[at[0]][1][at[1]].title
        full = self.canvas.measure(title, 16, "bold")
        size = min(16.0, 16.0 * (x1 - x0 + 12) / full)
        return (x0 + x1) / 2, y0, x1 - x0, size, full * size / 16

    # ---------------------------------------------------------------- a frame
    def draw(self):
        if self.logo:
            return self._logo()
        if self.stage is None:
            self._open_stage()
        t, r, f = self.time, self.r, self.frame
        made = self.thing(self.game)
        if made is not None and self.shown is not made:
            self.since = 0.0                         # it jumps from its shelf
        self.shown = made
        f.begin()
        self._lay()
        CAM.fov = math.degrees(2 * math.atan(math.tan(math.radians(self.fov / 2)) / self.zoom))
        CAM.shift = tuple(self.zoom * v for v in self.aim)
        r.sky, r.wind = False, (0.3, 0.2)
        lamps = LAMPS + (ws.light(made, st.hero(), 2.0) if made else [])
        r.begin(CAM, self.env, lights=lamps, time=t)
        if self.down < 0.98 and made is not None:
            r.draw(self.floor, self.m_floor, m3.translate(st.HERO[0], 0.76, st.HERO[2]) @ m3.scale(2.68, 0.02, 2.68))
            q = m3.translate(0, 0.55 * ty.hop(self.lift / 0.3), 0) @ st.flight(*self.at, self.since / 0.42)
            made.draw(r, q @ m3.translate(0, 0.045, 0), max(1e-3, self.since))
        if self.down > 0.002:
            if self.board is None:
                self.board = Board(self.ctx)
            self.board.draw(r, m3.translate(0, 2.0 + 3.6 * (1 - self.down), 4.0) @ m3.scale(1.12))
        r.render(f)
        CAM.fov, CAM.shift = self.fov, (0.0, 0.0)
        f.end(self.window.screen)
        self._words(t)

    def _key(self, x: float, base: float, key: str, words: str, right: bool = False) -> float:
        """A key and what it does; returns where the next one starts."""
        c = self.canvas
        kw, ww = c.measure(key, 18, "bold") + 20, c.measure(words, 21, "semibold")
        if right:
            x -= kw + 10 + ww
        c.rect(x, base - 24, kw, 33, (255, 246, 226, 34), radius=8, border=2, border_color=(255, 246, 226, 150))
        c.text(key, x + kw / 2, base - 1, 18, CREAM, weight="bold", align="center")
        c.text(words, x + kw + 10, base, 21, CREAM, weight="semibold")
        return x - 30 if right else x + kw + ww + 40

    def _go(self, c, t: float, W: float) -> None:
        """Play: the bulbs run round the arch, then the game's own colour comes up from the toy and its name stands on it."""
        for i, at in enumerate(st.bulbs()):
            x, y = self._spot(at)
            x, y = ((x / W * 2 - 1) - self.aim[0]) * self.zoom, ((1 - y / 540) - self.aim[1]) * self.zoom
            on = max(0.0, math.sin(i * 1.05 - t * 14)) * min(1.0, self.lift * 6)
            c.circle((x + 1) / 2 * W, (1 - y) * 540, 34 * on, (255, 214, 120, round(110 * on)))
        k = ty.ease((self.lift - 0.52) / 0.3)
        if k > 0:
            c.circle(W / 2, 600, (W * 0.62 + 80) * min(1.0, k * 1.06), CREAM)
            c.circle(W / 2, 600, (W * 0.62 + 80) * k, self.game.color)
        k = ty.ease((self.lift - 0.68) / 0.18)
        if k > 0:
            title = self.game.title
            size = min(150.0, 150.0 * (W - 420) / c.measure(title, 150, "bold")) * (0.8 + 0.2 * k)
            wide, tall = c.measure(title, size, "bold") + 150, size * 1.9
            x0, y0 = W / 2 - wide / 2, 540 - tall / 2
            c.rect(x0, y0, wide, tall, (*CREAM, round(255 * k)), radius=44)
            c.rect(x0 + 34, y0 + 34, wide - 68, tall - 68, (*INK, round(255 * k)), radius=22)
            c.text(title, W / 2, 540 + size * 0.35, size, (*CREAM, round(255 * k)), weight="bold", align="center")
            across, down = round((wide - 68) / 40), round((tall - 34) / 40)
            dots = [(x0 + 34 + (wide - 68) * i / across, y0 + 17) for i in range(across)] + [(x0 + wide - 17, y0 + 34 + (tall - 68) * i / down) for i in range(down)]
            dots += [(W - x, 1080 - y) for x, y in dots]
            for i, (x, y) in enumerate(dots):
                lit = 0.5 + 0.5 * math.sin(i * 1.05 - t * 14)
                c.circle(x, y, 7.5, (255, round(130 + 80 * lit), round(30 + 90 * lit), round(255 * k)))

    def _words(self, t: float) -> None:
        w, h = self.size
        c, s, g = self.canvas, h / 1080, self.game
        W = w / s
        c.begin(self.window.screen, (w, h), scale=s)
        if self.lift > 0:
            self._go(c, t, W)
        if self.down < 0.4 and self.lift < 0.08:
            hs.draw_word(c, 62, 88, 62, CREAM, (255, 122, 20), lit=t)
            hit = self._found() if self.typed else None
            if hit is None:
                x = W - 56
                for words, key in (("Quit", "Esc"), ("Settings", "F2"), ("Trophies 12 of 186", "F4"), ("Daily: Word Rescue", "F3")):
                    x = self._key(x, 66, key, words, right=True)
            else:
                said = f"{len(hit)} game{'s' * (len(hit) != 1)}" if hit else "No game by that name"
                wide = c.measure(self.typed, 40, "bold") + c.measure(said, 24, "semibold") + 90
                c.rect(W - 56 - wide, 26, wide, 66, CREAM, radius=20)
                c.text(self.typed, W - 56 - wide + 30, 73, 40, INK, weight="bold")
                c.text(said, W - 86, 69, 24, (150, 70, 0) if hit else (176, 30, 30), weight="semibold", align="right")
            rx, ry, rw, rh = self.ring
            c.rect(rx, ry, rw, rh, SUN, radius=9)
            for i, (_kind, some) in enumerate(self.rows):
                for j, info in enumerate(some):
                    x, y, _room, size, _wide = self._name((i, j))
                    c.text(info.title, x, y, size, (118, 106, 118) if hit is not None and (i, j) not in hit else INK, weight="bold", align="center")
            world = {v.id: v for v in ws.WORLDS}.get(g.id)
            info, state = (world.line, world.state) if world else (g.tagline, "Not played yet")
            c.text(g.title, 62, 966, 66, CREAM, weight="bold")
            c.text(info.rstrip("."), 64, 1008, 27, CREAM, weight="medium")
            n = sum(len(some) for _k, some in self.rows[: self.at[0]]) + self.at[1] + 1
            c.text(f"{self.rows[self.at[0]][0]}   {state}", 64, 1046, 24, (255, 208, 120), weight="semibold")
            px = W / 2 - 60
            c.rect(px, 934, 300, 92, (176, 84, 10), radius=26)
            c.rect(px, 926, 300, 90, SUN, radius=26)
            c.text("Play", px + 96, 985, 42, INK, weight="bold", align="center")
            c.rect(px + 178, 951, 92, 40, (255, 200, 110), radius=10)
            c.text("Enter", px + 224, 978, 21, INK, weight="bold", align="center")
            c.text(f"Game {n} of {self.count}", W - 56, 964, 26, CREAM, weight="bold", align="right")
            x = self._key(W - 56, 1006, "A-Z", "find by name", right=True)
            self._key(x, 1006, "Arrows", "choose", right=True)
            x = self._key(W - 56, 1050, "F1", "favourite", right=True)
            self._key(x, 1050, "?", "how to play", right=True)
        c.end()

    def _logo(self):
        """The mark at every size it is used, on both of its grounds."""
        w, h = self.size
        c = self.canvas
        c.begin(self.window.screen, (w, h), scale=h / 1080)
        c.rect(0, 0, 960, 1080, hs.CREAM)
        c.rect(960, 0, 960, 1080, hs.INK)
        for x0, ink in ((0, hs.INK), (960, hs.CREAM)):
            hs.draw_mark(c, x0 + 324, 120, 400, ink)
            hs.draw_word(c, x0 + 480 - hs.word_width(100) / 2, 740, 100, ink)
            x = x0 + 305
            for size in (128, 64, 32, 16):
                hs.draw_mark(c, x, 960 - size, size, ink)
                x += size * 0.78 + 56
        c.end()


if __name__ == "__main__":
    run(Target)

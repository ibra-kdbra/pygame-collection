"""The launcher's room on the screen: the still room as pictures, the wall in the chosen game's colour, and the chosen toy
playing in the arch.

The room is painted once for a window size, when every toy is made, and kept on disk; the next start reads it back. Toys and
backdrops are made on threads of their own, so no frame waits for them."""

from __future__ import annotations

import functools
import hashlib
import math
import os
import tempfile
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import numpy as np

from ..engine import math3d as m3
from ..engine import mesh
from ..engine.environment import Environment
from ..engine.kept import folder
from ..engine.material import Material
from ..engine.renderer3d import Camera, PointLight, Renderer3D
from . import backdrops
from . import stage3d as st
from . import toys3d as ty
from . import worlds3d as ws

LAMPS = [PointLight((-2.62, 2.5, 0.2), (255, 176, 92), 5.0, 4.2, soft=0.5), PointLight((-2.62, 4.4, 2.6), (255, 226, 180), 9.0, 7.0, soft=0.5)]
POST = {"bloom": 0.06, "threshold": 1.0, "knee": 0.5, "radius": 1.0, "exposure": 1.34, "contrast": 1.06, "saturation": 1.16, "tint": (1.0, 1.0, 1.0),
        "vignette": 0.0, "tonemap": "aces"}
MOST = 48                                            # games the search can light at once
ROOM = """
#version 430
const int MOST = 48;
in vec2 v_uv0; out vec4 o;
uniform sampler2D own, wall, own_bare, wall_bare;
uniform sampler2D cloth, cloth_was;
uniform float aspect;
uniform vec3 paint; uniform vec4 taken, eye, arch;     // eye: its place, and how wide it sees; arch: middle, inner radius, spring, back
uniform float dusk, hunt;                              // how dark the room is round the arch, and the shelves round what was looked for
uniform vec4 shelves, found[MOST]; uniform int n_found;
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
    vec3 c = gone ? mix(texture(own_bare, v_uv).rgb, texture(wall_bare, v_uv).rgb, paint) : mix(texture(own, v_uv).rgb, texture(wall, v_uv).rgb, paint);     // painted with a black wall and with a white one
    if (gone) {                                        // its empty place is lit, to be found again at a glance
        vec2 q = (v_uv - taken.xy) / (taken.zw - taken.xy) - vec2(0.5, 0.35);
        c = c * 1.5 + vec3(1.0, 0.5, 0.12) * 0.5 * exp(-5.0 * dot(q, q));
    }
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


@functools.cache
def _edition() -> str:
    """Changes whenever the code does: a room painted by other code is painted again."""
    h = hashlib.sha256()
    for path in sorted(Path(__file__).parents[1].rglob("*.py")):
        s = path.stat()
        h.update(f"{path}{s.st_size}{s.st_mtime_ns}".encode())
    return h.hexdigest()[:16]


class ToyRoom:
    """``rows`` are the shelves: lists of games."""

    def __init__(self, ctx, rows: list, at: tuple):
        self.ctx, self.rows, self.at = ctx, rows, at
        self.camera = Camera((0.0, 2.0, 10.0), (0.0, 2.0, 0.0), fov=30, near=0.5, far=200)
        self.size, self.fov = (16, 9), 30.0
        self.maker, self.painter, self.rush = (ThreadPoolExecutor(1) for _ in range(3))
        self.games = [g for some in rows for g in some]
        self.make = make = {g: functools.partial(ty.Toy, game=g) for g in ty.PLAY} | {w.id: w for w in ws.WORLDS}
        first = lambda g: (g.id != self.game.id, getattr(make[g.id], "heavy", False))  # noqa: E731
        self.worlds = {g.id: self.maker.submit(make[g.id], ctx) for g in sorted(self.games, key=first)}
        self.cloths = {g.id: self.painter.submit(backdrops.cloth, g.id) for g in sorted(self.games, key=first)}
        self.cloth = self.cloth_was = None
        self.cloth_up = 1.0
        self.r = None
        self.stage, self.stage_size, self.reading, self.settled = None, None, None, 0
        self.paint = np.array(st.wall_colour(self.game.color))
        self.shown = None                            # the toy in the arch, once it is made
        self.since = 9.0                             # seconds since the choice changed
        self.lift = self.hunt = self.dusk = 0.0
        self.zoom, self.aim = 1.0, (0.0, 0.0)

    @property
    def game(self):
        return self.rows[self.at[0]][self.at[1]]

    # ---------------------------------------------------------------- making things
    def toy(self, game: str):
        """The game's toy or world, or None while it is still being made."""
        made = self.worlds[game]
        if isinstance(made, Future):
            if game == self.game.id and game in ty.PLAY and self.stage and made.cancel():      # quick to make: now, not after the others
                made = ty.Toy(self.ctx, game)
            elif game == self.game.id and self.stage and made.cancel():      # slower, but still before the others
                self.worlds[game] = self.rush.submit(self.make[game], self.ctx)
                return None
            elif made.done():
                made = made.result()
            else:
                return None
            self.worlds[game] = made
        return made if made.ready() else None

    def _hang(self) -> None:
        """The chosen game's cloth; the last one stays up until it is there."""
        g = self.game.id
        got = self.cloths[g]
        if isinstance(got, Future):
            if got.cancel():                         # not begun: ahead of the others
                got = self.cloths[g] = self.rush.submit(backdrops.cloth, g)
            if not got.done():
                return
            t = self.ctx.texture((backdrops.SIZE,) * 2, 3, got.result().tobytes(), alignment=1)
            t.build_mipmaps()
            t.filter = (self.ctx.LINEAR_MIPMAP_LINEAR, self.ctx.LINEAR)
            got = self.cloths[g] = t
        if got is not self.cloth:
            self.cloth_was, self.cloth, self.cloth_up = self.cloth or got, got, 0.0 if self.cloth else 1.0

    def _file(self, size) -> Path:
        order = "|".join(g.id for some in self.rows for g in [*some, some[0]])
        return folder() / f"room-{size[0]}x{size[1]}-{hashlib.sha256((_edition() + order).encode()).hexdigest()[:16]}.npy"

    def prepare(self, frame) -> float:
        """Get the room ready for this frame's size, a little at a time. Returns how far it is: 1 when it can be drawn."""
        if self.r is None:
            self.r = r = Renderer3D(self.ctx, frame.size, shadow_size=2048, cascades=1)
            r.ssao_radius, r.ssao_strength, r.shadow_distance = 0.22, 1.2, 16.0
            self.env = Environment.sky(self.ctx, elevation=math.radians(48), azimuth=math.radians(128), haze=2.4, sun_intensity=6.0, brightness=3.6,
                                       ground=(170, 160, 130), size=(512, 256), samples=48)
            self.env.intensity = 0.42
            self.room = self.ctx.program(vertex_shader=QUAD, fragment_shader=ROOM)
            self.quad = self.ctx.vertex_array(self.room, [])
            self.floor, self.m_floor = mesh.Mesh(self.ctx, ty._shape("rod")), Material("floor", base_color=(255, 176, 60), roughness=0.5)
        self._hang()
        if self.stage_size == frame.size:
            return 1.0 if self.cloth else 0.95
        if self.reading is None or self.reading[0] != frame.size:       # a new size: read its room, if there is one
            path = self._file(frame.size)
            self.reading = frame.size, self.rush.submit(np.load, path) if path.exists() else None
            self.settled = 0
        self.settled += 1
        file = self.reading[1]
        if file is not None:
            if not file.done():
                return 1.0 if self.stage else 0.5
            try:
                pictures = file.result()
                if pictures.shape == (4, frame.size[1], frame.size[0], 3):
                    self._stage(frame.size, pictures)
                    return 1.0
            except (OSError, ValueError, EOFError):
                pass
            self.reading = frame.size, None          # damaged: paint it
        made = sum(self.toy(g.id) is not None for g in self.games)
        if made == len(self.games) and (self.stage is None or self.settled > 15):       # not at every step while a window is dragged
            self._paint(frame)
            return 1.0
        return 1.0 if self.stage else 0.95 * made / len(self.games)

    def _paint(self, f) -> None:
        """Draw what never moves four times: with the wall black and white, with and without the toys."""
        r = self.r
        self._see(f.size)
        r.resize(f.size)
        r.sky = False
        shots = []
        for toys in (True, False):
            for white in (0.0, 1.0):
                room = st.Room(self.ctx, white)
                f.begin()
                r.begin(self.camera, self.env, lights=LAMPS)
                room.draw(r)
                for i, some in enumerate(self.rows if toys else ()):
                    for j, info in enumerate(some):
                        made = self.worlds[info.id]
                        made.draw(r, st.small(i, j, made.top), 0.0)
                r.render(f)
                if f.msaa > 1:
                    self.ctx.copy_framebuffer(f.resolved_fbo, f.scene_fbo)
                shots.append(np.frombuffer(f.color.read(), np.float16).reshape(f.size[1], f.size[0], 4)[..., :3])
                room.still.release()
        pictures = np.clip(np.stack(shots), 0, 60)
        self._stage(f.size, pictures)
        self.rush.submit(self._keep, self._file(f.size), pictures)

    @staticmethod
    def _keep(path: Path, pictures) -> None:
        """Write the room down, and throw away all but the two used last."""
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, part = tempfile.mkstemp(dir=path.parent, suffix=".part")
            with os.fdopen(fd, "wb") as f:
                np.save(f, pictures)
            os.replace(part, path)
            for old in sorted(path.parent.glob("room-*.npy"), key=lambda p: p.stat().st_mtime)[:-2]:
                old.unlink()
        except OSError:
            pass

    def _stage(self, size, pictures) -> None:
        for t in self.stage or ():
            t.release()
        self.stage = []
        for img in pictures:
            t = self.ctx.texture(size, 3, np.ascontiguousarray(img), dtype="f2", alignment=1)
            t.filter = (self.ctx.LINEAR, self.ctx.LINEAR)
            t.repeat_x = t.repeat_y = False
            self.stage.append(t)
        self.stage_size, self.reading = size, None

    # ---------------------------------------------------------------- where things are
    def _see(self, size) -> None:
        self.size = size
        self.fov = math.degrees(2 * math.atan(math.tan(math.radians(15)) * max(1.0, 16 / 9 / (size[0] / size[1]))))      # a squarer screen sees as far to the sides
        self.camera.fov, self.camera.shift = self.fov, (0.0, 0.0)
        self._look = self.camera.projection(size[0] / size[1]) @ self.camera.view()

    def spot(self, p) -> tuple:
        """Where a place in the room is on the interface's 1080 lines."""
        q = self._look @ np.array([*p, 1.0])
        return (q[0] / q[3] + 1) / 2 * 1080 * self.size[0] / self.size[1], (1 - q[1] / q[3]) / 2 * 1080

    def box(self, at) -> tuple:
        """The place of a toy on its shelf: x, y, width and height."""
        x, y, z = st.place(*at)
        half = st.PITCH / 2
        (x0, y0), (x1, y1) = self.spot((x - half, y + 0.56, z)), self.spot((x + half, y + 0.004, z + 0.27))
        return x0, y0, x1 - x0, y1 - y0

    def edge(self, at) -> tuple:
        """The place of its name on the shelf's edge: the middle, the line and the width."""
        x, y, z = st.place(*at)
        (x0, y0), (x1, _y) = self.spot((x - st.PITCH / 2, y - 0.105, z + 0.355)), self.spot((x + st.PITCH / 2, y - 0.105, z + 0.355))
        return (x0 + x1) / 2, y0, x1 - x0

    # ---------------------------------------------------------------- a frame
    def choose(self, at: tuple, calm: bool = False) -> None:
        if at != self.at:
            self.at, self.shown, self.since = at, None, 9.0 if calm else 0.0

    def update(self, dt: float, size, lift: float, hunting: bool, calm: bool) -> None:
        """``lift`` is how far Play has come, 0 to 1; ``hunting`` darkens the shelves round what a search found."""
        self._see(size)
        self.lift = lift
        e = 0.0 if calm else ty.ease(lift / 0.5)           # Play: the camera goes in through the arch
        self.zoom, self.dusk = 1 + 0.55 * e, e
        q = self._look @ np.array([st.ARCH[0], 2.05, -0.5, 1.0])
        self.aim = tuple(float(q[i] / q[3] * (1 - (1 - e) / self.zoom)) for i in (0, 1))
        self.since += dt
        self.cloth_up = 1.0 if calm else min(1.0, self.cloth_up + dt / 0.45)
        self.paint += (np.array(st.wall_colour(self.game.color)) - self.paint) * min(1.0, 9 * dt)
        self.hunt += (float(hunting) - self.hunt) * min(1.0, 14 * dt)

    def _lay(self, found) -> None:
        """The room, in the colour it has now, without the toy that is in the arch."""
        p, h = self.room, 1080.0
        w = h * self.size[0] / self.size[1]
        for i, (name, t) in enumerate(zip(("own", "wall", "own_bare", "wall_bare", "cloth", "cloth_was"), [*self.stage, self.cloth, self.cloth_was], strict=True)):
            t.use(i)
            p[name].value = i
        p["eye"].value, p["aspect"].value = (*self.camera.position, math.tan(math.radians(self.fov / 2))), self.size[0] / self.size[1]
        p["arch"].value = (st.ARCH[0], st.ARCH[1] - st.ARCH[2], st.SPRING, st.BACK)
        p["look"].value = (self.zoom, *self.aim, self.cloth_up)

        def seen(x, y, bw, bh):
            return x / w, 1 - (y + bh) / h, (x + bw) / w, 1 - y / h

        rects = [seen(bx, by, bw, bh + 36) for bx, by, bw, bh in map(self.box, found[:MOST])]
        p["found"].write(np.array(rects + [(0, 0, 0, 0)] * (MOST - len(rects)), np.float32).tobytes())
        p["n_found"].value, p["hunt"].value, p["dusk"].value = len(rects), self.hunt if self.hunt > 0.02 else 0.0, self.dusk
        (x0, y0), (x1, y1) = self.spot((st.LEFT - 0.42, st.LOW + 5 * st.STEP - 0.05, 0.5)), self.spot((st.LEFT + 7 * st.PITCH + 0.42, st.LOW - 0.22, 0.5))
        p["shelves"].value = seen(x0, y0, x1 - x0, y1 - y0)
        p["paint"].value = tuple(float(v) for v in self.paint)
        p["taken"].value = seen(*self.box(self.at)) if self.shown and self.hunt < 0.5 else (0, 0, 0, 0)
        self.ctx.disable(self.ctx.DEPTH_TEST | self.ctx.BLEND | self.ctx.CULL_FACE)
        self.quad.render(vertices=3)

    def draw(self, frame, target, found=(), calm: bool = False, time: float = 0.0) -> bool:
        """Draw into ``target``. False while there is nothing to draw yet."""
        if self.prepare(frame) < 1:
            return False
        r, cam = self.r, self.camera
        made = self.toy(self.game.id)
        if made is not None and self.shown is not made and not calm and self.since < 9:
            self.since = 0.0                         # it jumps from its shelf
        self.shown = made
        frame.post.update(POST)
        frame.begin()
        self._lay(list(found))
        r.resize(frame.size)
        cam.fov = math.degrees(2 * math.atan(math.tan(math.radians(self.fov / 2)) / self.zoom))
        cam.shift = tuple(self.zoom * v for v in self.aim)
        r.sky, r.wind = False, (0.3, 0.2)
        r.begin(cam, self.env, lights=LAMPS + (ws.light(made, st.hero(), 2.0) if made else []), time=time)
        if made is not None:
            r.draw(self.floor, self.m_floor, m3.translate(st.HERO[0], 0.76, st.HERO[2]) @ m3.scale(2.68, 0.02, 2.68))
            q = m3.translate(0, 0.0 if calm else 0.55 * ty.hop(self.lift / 0.3), 0) @ st.flight(*self.at, self.since / 0.42)
            made.draw(r, q @ m3.translate(0, 0.045, 0), 1e-3 if calm else max(1e-3, self.since))
        r.render(frame)
        cam.fov, cam.shift = self.fov, (0.0, 0.0)
        frame.end(target)
        return True

    def release(self) -> None:
        """Stop the threads: what has not begun is not made."""
        for pool in (self.maker, self.painter, self.rush):
            pool.shutdown(wait=False, cancel_futures=True)

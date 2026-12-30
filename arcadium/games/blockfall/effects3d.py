"""What happens for a moment at the window: splinters of light from a full row, the streak of a piece that is dropped, and the light
of one hour running over a hall into the next.

Nothing here changes the game, or takes from its dice. Metres, as in the hall.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import fx3d, mesh, textures
from ...engine import math3d as m3
from ...engine.frame import FULLSCREEN_VS, VERSION
from ...engine.material import Material
from ...engine.painting import rgba
from ...engine.renderer3d import PointLight
from . import art3d
from . import logic as L

F32 = np.float32
STREAK = 0.26                                        # seconds the way of a dropped piece can be seen
WHITE = (255, 240, 214)

RUN = 0.26                                           # seconds a new hour takes to run over the window from the row that let it in,
SPREAD = 1.25                                        # and then from there over the walls and the floor
SETTLE = 1.1                                         # with little motion wanted, everything just fades


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def streak_picture(px: int = 64) -> np.ndarray:
    """Light that a stone leaves behind it: strongest where it came to rest, and along its two edges."""
    y, x = np.mgrid[0:px, 0:px].astype(F32) / (px - 1)
    side = np.abs(x * 2 - 1)
    a = y ** 1.8 * (0.32 + 0.68 * side ** 5) * np.clip((1 - side) / 0.04, 0, 1)
    return rgba(np.ones((px, px, 3), F32), a)


class Bits:
    """What all of it is made of. It belongs to the window, like everything on the graphics card."""

    def __init__(self, ctx):
        self.box = mesh.Mesh(ctx, mesh.box())
        self.card = mesh.Mesh(ctx, mesh.plane(1.0, 1.0, 1).transformed(m3.rotate_x(math.pi / 2)))
        self.streak_tex = textures.Later(ctx, streak_picture(), srgb=True, bleed=False)
        self.hot = Material("splinter", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False)
        self.streak = Material("a stone's way", base_color=(0, 0, 0), emissive=(255, 255, 255), base_color_tex=self.streak_tex, alpha_mode="add", casts_shadow=False, double_sided=True)
        self.white = Material("a row's light", base_color=(0, 0, 0), emissive=(255, 238, 204), emissive_strength=0.45, alpha_mode="add", casts_shadow=False, double_sided=True)
        self.kept = [self.box, self.card, self.streak_tex]

    def release(self) -> None:
        for thing in self.kept:
            if thing.uploaded:
                thing.release()


class Effects:
    """Everything at the window that is over again in a second. Told of moments in the rules' own columns and rows."""

    def __init__(self, seed: int = 4, amount: float = 1.0):
        self.rng = np.random.default_rng(seed)
        self.amount = amount                         # the setting for how many particles
        self.pool = fx3d.Pool(900, gravity=5.5, drag=0.9)
        self.streaks: list = []                      # [column, from row, to row, linear colour, seconds]

    # ------------------------------------------------------------------ moments
    def drop(self, kind: str, cells, rows: int) -> None:
        """A piece went down so many ``rows`` at once, and lies in ``cells`` now."""
        if rows <= 0:
            return
        light = art3d.lin(art3d.STONES[kind].light)
        for col in sorted({c for c, _ in cells}):
            top = min(r for c, r in cells if c == col)
            self.streaks.append([col, max(top - rows, L.HIDDEN), top, light, 0.0])

    def burst(self, rows: dict) -> None:
        """Rows let go of their light. ``rows``: row -> the kind in every column."""
        for row, kinds in rows.items():
            n = round((7 if len(rows) < 4 else 9) * self.amount)
            if n <= 0:
                continue
            rng = self.rng
            for col, kind in enumerate(kinds):
                x, y = art3d.at_cell(col, row)
                light = np.float32(art3d.lin(art3d.STONES[kind].light))
                way = np.stack([rng.normal(x * 0.55, 1.1, n), rng.uniform(-0.6, 2.3, n), rng.uniform(0.5, 3.4, n)], axis=1)
                tone = light[None] * rng.uniform(1.2, 4.5, (n, 1)) + rng.uniform(0.0, 0.5, (n, 1))
                self.pool.spawn(np.stack([x + rng.uniform(-0.11, 0.11, n), y + rng.uniform(-0.11, 0.11, n), np.full(n, 0.06)], axis=1), way,
                                rng.uniform(0.35, 1.0, n), rng.uniform(0.006, 0.015, n), np.concatenate([tone, np.ones((n, 1))], axis=1), floor=0.006)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        self.pool.update(dt)
        for s in self.streaks:
            s[4] += dt
        self.streaks = [s for s in self.streaks if s[4] < STREAK]

    def clear(self) -> None:
        self.pool.clear()
        self.streaks = []

    def draw(self, r, bits: Bits) -> None:
        p, i = self.pool, self.pool.alive
        if len(i):
            tint = p.color[i].copy()
            tint[:, :3] *= (p.fade(i) ** 0.7)[:, None]
            speed = np.linalg.norm(p.vel[i], axis=1)
            r.draw_instanced(bits.box, bits.hot, fx3d.streak_matrices(p.pos[i], p.vel[i], p.scale[i] * 1.6 + speed * 0.012, p.scale[i], (0, 0, 0)).astype(F32), tint)
        if self.streaks:
            ms, tints = [], []
            for col, top, low, light, age in self.streaks:
                (x, y0), (_x, y1) = art3d.at_cell(col, top - 0.5), art3d.at_cell(col, low + 0.5)
                ms.append(m3.translate(x, (y0 + y1) / 2, 0.052) @ m3.scale((art3d.CELL * 0.94, max(y0 - y1, art3d.CELL), 1.0)))
                k = 0.95 * (1.0 - age / STREAK) ** 1.5
                tints.append((*(c * k for c in light), 1.0))
            r.draw_instanced(bits.card, bits.streak, np.stack(ms), np.float32(tints))

    @staticmethod
    def flare(r, bits: Bits, row: int, k: float) -> None:
        """A full row at its brightest (1), or on its way there."""
        _x, y = art3d.at_cell(0, row)
        r.draw(bits.card, bits.white, m3.translate(0, y, 0.06) @ m3.scale((art3d.SIDE * 2, art3d.CELL * 0.96, 1.0)), (k, k, k, 1.0))

    @staticmethod
    def lamp(row: int, k: float) -> PointLight:
        """And what it does to the hall."""
        return PointLight((0.0, art3d.at_cell(0, row)[1], 0.7), WHITE, 5.0 * k, 7.0, soft=0.5, haze=0.6, seen=True)


# ---------------------------------------------------------------------------- from one hour to the next
CHANGE_FS = VERSION + """
uniform sampler2D before;            // the picture as it was in the hall before this one
uniform vec4 room;                   // where the picture's lower left corner is, and how far it goes on, in metres of the window's plane
uniform vec4 frame;                  // all that matters lies in here: left, bottom, right, top
uniform vec2 row;                    // the row whose light let the new hour in: how high it is, and half its width
uniform vec2 run;                    // how far that light has come over the window, and from there over the hall
uniform float fade;                  // how much of the old hall is left where nothing may move (below 0: it may)
uniform vec3 light;
in vec2 v_uv;
out vec4 out_color;
void main() {
    vec2 p = room.xy + room.zw * v_uv;
    vec2 off = max(max(frame.xy - p, p - frame.zw), 0.0);
    float outside = length(off), inside = length(vec2(max(abs(p.x) - row.y, 0.0), p.y - row.x));
    float ahead = outside > 0.0 ? outside - run.y : inside - run.x;           // how far in front of the light this is
    float left = smoothstep(-0.10, 0.45, ahead), glow = outside > 0.0 ? exp(-ahead * ahead * 5.0) * step(0.0, run.y) * exp(-run.y * 0.55) : 0.0;
    if (fade >= 0.0) { left = fade; glow = 0.0; }
    out_color = vec4(texture(before, v_uv).rgb * left + light * glow, left);
}
"""


class Change:
    """From one hall into the next: the old picture is still there, and the new hour's light runs over it, first over the window and
    then over everything else. The window itself stays where it is, and a piece in hand is never hidden: there is none yet."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.prog = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=CHANGE_FS)
        self.vao = ctx.vertex_array(self.prog, [])
        self.before = None
        self.t: float | None = None                  # seconds since it began, or None
        self.row = 0.0

    @property
    def on(self) -> bool:
        return self.t is not None

    def begin(self, screen, size, row: float) -> None:
        """Keep the picture that is on the ``screen`` now. ``row``: how high on the window the new hour comes in, in metres."""
        ctx = self.ctx
        if self.before is None or self.before.size != tuple(size):
            if self.before is not None:
                self.before.release()
            self.before = ctx.texture(tuple(size), 4)
            self.before.filter = (ctx.LINEAR, ctx.LINEAR)
            self.before.repeat_x = self.before.repeat_y = False
        ctx.copy_framebuffer(self.before, screen)
        self.t, self.row = 0.0, row

    def step(self, dt: float) -> None:
        if self.t is not None:
            self.t += dt
            if self.t > max(RUN + SPREAD, SETTLE):
                self.t = None

    def draw(self, screen, size, room, light, still: bool) -> None:
        """What is left of the old hall, over the new one. ``room``: the picture's lower left corner on the window's plane, and how
        wide and high it is there."""
        ctx, p = self.ctx, self.prog
        far = max(abs(room[0]), room[2] + room[0]) + 1.5
        reach = 6.2 * ease(self.t / RUN) - 0.45
        spread = -9.0 if self.t < RUN * 0.6 else (far - art3d.LANCET) * ((self.t - RUN * 0.6) / SPREAD) ** 1.3
        half = art3d.LANCET + art3d.LANCET_HALF + 0.12
        for name, value in (("room", room), ("frame", (-half, art3d.SILL - 0.10, half, art3d.TOP + 0.10)), ("row", (self.row, art3d.SIDE)), ("run", (reach, spread)),
                            ("fade", 1.0 - ease(self.t / SETTLE) if still else -1.0), ("light", tuple(float(c) for c in light))):
            p[name].value = value
        self.before.use(0)
        p["before"].value = 0
        screen.use()
        ctx.viewport = (0, 0, *size)
        ctx.disable(ctx.DEPTH_TEST | ctx.CULL_FACE)
        ctx.enable(ctx.BLEND)
        ctx.blend_func = ctx.ONE, ctx.ONE_MINUS_SRC_ALPHA
        self.vao.render(vertices=3)

    def release(self) -> None:
        for thing in (self.vao, self.prog, self.before):
            if thing is not None:
                thing.release()
        self.before = self.t = None

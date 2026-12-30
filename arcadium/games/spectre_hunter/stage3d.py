"""A stage of Spectre Hunter in 3D: its light and sky, the backdrop, the terrain from its tile map and what stands
on it. The hunter and the spectres are drawn over it by whoever owns the scene (``view3d``, ``cast3d``).

A ``Stage`` is one look: its materials, backdrop and props, used by a story stage and, for the four outdoor ones, by
Endless. A ``Ground`` is one map: a story stage's whole terrain, or an Endless course built a piece at a time as it
grows. Neither uses OpenGL until it is drawn, so both can be made ahead of time on another thread.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.material import Material
from ...engine.renderer3d import Camera, Fog, PointLight
from . import levels as L
from . import props3d as P
from .art import DECOR_BY_THEME
from .art3d import (BY_THEME, CAM_DIST, FRONT, MIRROR, VIEW_H, VIEW_W, WALL, M,
                    crumble_data, environment, fittings_data, lin, materials,
                    soften, terrain_data, tuft_data)
from .backdrops3d import BACKDROPS, CLOCK, LANDMARKS, PERIOD, clock_hands

CHUNK = 24                     # columns of terrain per mesh
PIECE = 12                     # columns an Endless course grows by at a time
MARGIN = 24                    # columns of ground carried on past both ends of a map, for wide screens
CAP = 6                        # rows of roof carried on above it, for tall ones
AHEAD = 2                      # an Endless piece waits for this many columns beyond it (its neighbours shape its edge)
GROUND = float(L.GROUND_ROWS)  # the height of the ground line above the bottom of the map
RAILED = {"manor", "roofs", "finale"}
CARD = m3.rotate_x(math.pi / 2)


def half_view(aspect: float) -> tuple[float, float]:
    """Half the width and height of the play line on screen, in metres: 32 x 18 as in the classic window, or more on
    a wider or taller screen, never less."""
    half_h = max(VIEW_H / 2, VIEW_W / 2 / aspect)
    return half_h * aspect, half_h


def camera(aspect: float, cx: float, cy: float, dist: float = CAM_DIST) -> Camera:
    """A level side view centred on (cx, cy); from nearer than the usual ``dist`` everything is larger."""
    fov = math.degrees(2 * math.atan(half_view(aspect)[1] / CAM_DIST))
    return Camera(position=(cx, cy, dist), target=(cx, cy, 0.0), fov=fov, near=1.0, far=900.0)


def eye(m, cam_x: float, cam_y: float, aspect: float, base: float = 0.0) -> tuple[float, float]:
    """Where to centre the camera to show what the classic one shows from (cam_x, cam_y) in the game's pixels. On a
    taller screen the foot of the picture stays where it was and more sky shows; ``base`` is added across."""
    return base + cam_x / M + VIEW_W / 2, m.rows - cam_y / M - VIEW_H + half_view(aspect)[1]


# ---------------------------------------------------------------------------- the ground
class Edged:
    """A tile map as the builders read it, with its first and last columns of stone carried on past both ends and its
    top row above it, so no screen shape shows where the map stops. ``cols`` counts only what has been laid."""

    def __init__(self, m, laid: int | None = None):
        laid = m.cols if laid is None else laid
        self.rows = m.rows + CAP
        self.cols = laid + 2 * MARGIN
        rows = [bytes(r[:laid]) for r in m.grid]
        stone = lambda v: bytes((v if v == L.T_STONE else 0,))                        # noqa: E731
        rows = [bytes(L.T_STONE if v == L.T_STONE else 0 for v in rows[0])] * CAP + rows
        self.grid = [stone(r[0]) * MARGIN + r + stone(r[-1]) * MARGIN for r in rows]

    def get(self, c: int, r: int) -> int:
        return self.grid[r][c] if 0 <= r < self.rows and 0 <= c < self.cols else 0


class Piece:
    """Some columns of terrain: its meshes, the grass on it and what shows in its cut face, from ``x0`` to ``x1`` in
    the world. The meshes were built in the map's own columns and stand ``dx`` metres from there."""

    def __init__(self, stage, grid: Edged, c0: int, c1: int, dx: float, seed: int):
        self.x0, self.x1, self.at = c0 + dx, c1 + dx, m3.translate(dx, 0, 0)
        parts = dict(terrain_data(grid, c0, c1, stage.look.interior))
        parts.update(fittings_data(grid, c0, c1, stage.look.theme in RAILED))
        self.meshes = {k: mesh.Mesh(stage.ctx, d) for k, d in parts.items()}
        rng = np.random.default_rng(seed)
        self.tufts = _plant(grid, c0, c1, dx, rng) if stage.look.top[0] == "turf" else None

    def release(self) -> None:
        for part in self.meshes.values():
            part.release()


def _plant(grid, c0: int, c1: int, dx: float, rng) -> np.ndarray:
    """Grass along every walkable edge."""
    rows = []
    for r in range(1, grid.rows):
        for c in range(c0, c1):
            if grid.grid[r][c] == L.T_STONE and grid.grid[r - 1][c] != L.T_STONE:
                for z, n in ((0.96, 3), (0.5, 1), (-0.8, 1), (-1.6, 1)):
                    for _ in range(n):
                        rows.append((c + dx + rng.random(), grid.rows - r - 0.02, z + rng.uniform(-0.12, 0.08),
                                     rng.uniform(-0.6, 0.6), rng.uniform(0.6, 1.25)))
    x, y, z, turn, s = np.array(rows, np.float32).reshape(-1, 5).T
    out = np.zeros((len(rows), 4, 4), np.float32)
    out[:, 0, 0], out[:, 0, 2] = np.cos(turn) * s, np.sin(turn) * s
    out[:, 2, 0], out[:, 2, 2] = -np.sin(turn) * s, np.cos(turn) * s
    out[:, 1, 1], out[:, 3, 3] = s, 1.0
    out[:, 0, 3], out[:, 1, 3], out[:, 2, 3] = x, y, z
    return out


class Ground:
    """The terrain of one map, in pieces."""

    def __init__(self, stage, m=None):
        self.stage = stage
        self.pieces: list[Piece] = []
        self.hidden: list = []                      # things in the ground's cut face: (which, x, y)
        self.built = -MARGIN                        # columns laid so far, in the world
        self._next = 5                              # the next column a cutaway may stand in
        self._found = 0
        if m is not None:
            grid = Edged(m)
            for c0 in range(0, grid.cols, CHUNK):
                self._lay(grid, c0, min(c0 + CHUNK, grid.cols), -MARGIN)

    def _lay(self, grid: Edged, c0: int, c1: int, dx: int) -> None:
        self.pieces.append(Piece(self.stage, grid, c0, c1, float(dx), c0 + dx + 7919))
        self.built = c1 + dx
        self._cutaways(grid, dx)

    def _cutaways(self, grid: Edged, dx: int) -> None:
        """Places in the ground's cut face with room for something, a dozen or so metres apart."""
        stage, solid = self.stage, _stone_columns(grid)
        rise = 2.45 if stage.look.theme == "graveyard" else 2.75
        while self._next + 3 <= self.built:
            c = self._next - dx
            if c >= 2 and solid[c - 2:c + 3].all():
                rng = np.random.default_rng(self._next + 31)
                self.hidden.append((self._found % len(stage.cuts), self._next + 0.5,
                                    GROUND - rise + rng.uniform(-0.1, 0.2)))
                self._found += 1
                self._next += int(rng.integers(7, 13))
            else:
                self._next += 1

    def grow(self, m, laid: int, shifted: int, most: int = 1) -> int:
        """Endless: build up to ``most`` more pieces of the course, if their columns have been laid. ``laid`` counts
        the map's columns in use and ``shifted`` how many have slid off its left end. Returns how many were built."""
        n = 0
        while n < most and self.built + PIECE + AHEAD <= laid + shifted:
            grid = Edged(m, laid)
            dx = shifted - MARGIN
            c0 = self.built - dx
            if shifted and c0 < MARGIN:                 # its columns have gone (nothing was drawn for a while)
                self.built = self._next = shifted
                continue
            self._lay(grid, c0, c0 + PIECE, dx)
            n += 1
        return n

    def forget(self, x: float) -> None:
        """Endless: let go of everything left of ``x``."""
        while self.pieces and self.pieces[0].x1 < x:
            self.pieces.pop(0).release()
        self.hidden = [h for h in self.hidden if h[1] > x]

    def meshes(self) -> list:
        return [part for piece in self.pieces for part in piece.meshes.values()]

    def release(self) -> None:
        for piece in self.pieces:
            piece.release()
        self.pieces = []


def _stone_columns(grid: Edged) -> np.ndarray:
    """Which columns are stone all the way from the ground line down."""
    deep = [np.frombuffer(grid.grid[r], np.uint8) == L.T_STONE for r in range(grid.rows - L.GROUND_ROWS, grid.rows)]
    return np.logical_and.reduce(deep)


# ---------------------------------------------------------------------------- the look
class Stage:
    """One look, and whichever ground it stands on. ``surf`` (Surfaces) is shared by every stage."""

    def __init__(self, ctx, surf, theme: str, *, env_size=(1024, 512), samples: int = 64):
        self.ctx = ctx
        self.look = look = BY_THEME[theme]
        self.mats = materials(surf, look)
        self._env, self._env_args = None, (env_size, samples)
        self.fog = Fog(density=look.density, height_falloff=0.03, base_height=GROUND, color=look.fog, sun_scatter=0.5,
                       max_opacity=0.94, start=CAM_DIST + 1.5)
        mk = self._mk = lambda data: mesh.Mesh(ctx, data)      # noqa: E731
        self.back = {k: mk(d) for k, d in BACKDROPS[theme]().meshes().items()}
        self.landmarks = [{k: mk(d) for k, d in b().meshes().items()} for b in LANDMARKS.get(theme, ())]     # even and odd stretches
        self.lamp = {k: mk(d) for k, d in P.lamp().meshes().items()}
        self.lantern = {k: mk(d) for k, d in P.lantern().meshes().items()}
        self.gate = {k: mk(d) for k, d in P.gate().meshes().items()}
        self.bars = {k: mk(d) for k, d in P.gate_bars().meshes().items()}
        self.seal = {k: mk(d) for k, d in P.seal().meshes().items()}
        self.portal = mk(P.portal())
        self.wall_lantern = {k: mk(d) for k, d in P.wall_lantern().meshes().items()} if theme == "vaults" else {}
        self.cuts = [{k: mk(d) for k, d in b.meshes().items()} for b in P.cutaways(theme)]
        self.mirror = GROUND if theme in MIRROR else None       # the height of its shining floor
        self.decor: dict = {}
        for name, _share in DECOR_BY_THEME[theme]:
            self.prop(name)
        self.crumble = mk(crumble_data())
        self.tuft = mk(tuft_data())
        self.card = mk(mesh.plane(1.0, 1.0, 1, uv_scale=1.0).transformed(CARD))
        self.moon = mk(mesh.sphere(1.0, 48, 32))
        self.cube = mk(mesh.box(1.0, 1.0, 1.0))
        self.mats["face"] = Material("clock_face", base_color=(60, 50, 36), emissive=(255, 214, 140),
                                     emissive_strength=1.35, roughness=0.5)
        self.lantern_lit = Material("lantern_lit", base_color=(40, 26, 12), emissive=(255, 178, 84), emissive_strength=5.0)
        self.lantern_dark = Material("lantern_dark", base_color=(40, 60, 96), roughness=0.12, emissive=(96, 140, 220),
                                     emissive_strength=0.35)
        self.portal_mat = Material("portal", base_color=(20, 24, 40), emissive=(206, 222, 255), emissive_strength=1.7,
                                   alpha=0.9, alpha_mode="blend", rim=look.accent, rim_strength=0.0)
        self.seal_mat = Material("seal", base_color=(0, 0, 0), emissive=(255, 255, 255), roughness=0.6, casts_shadow=False)
        self.ground: Ground | None = None
        self.lamps, self.lanterns, self.gate_at = [], [], None
        self.crumbles = np.zeros((0, 2), np.float32)
        self.dressing: list = []

    @property
    def env(self):
        """The painted sky and the light it gives (made on the GPU, the first time it is asked for)."""
        if self._env is None:
            self._env = environment(self.ctx, self.look, *self._env_args)
        return self._env

    def lit_up(self) -> bool:
        """Whether the sky has been made."""
        return self._env is not None

    # ---------------------------------------------------------------- the map
    def load(self, m, decor=()) -> None:
        """Stand on a whole tile map, with everything where its own entities put it; ``decor`` is [(name, x, y)] in
        the game's pixels (y: its foot). The game itself places its things every frame instead (``view3d``)."""
        if self.ground is not None:
            self.ground.release()
        self.ground = Ground(self, m)
        self.dress(m, decor)

    def dress(self, m, decor=()) -> None:
        """Put the lamps, the lanterns, the gate, the loose slabs and the ``decor`` where the map has them."""
        self.lamps, self.lanterns, self.gate_at = [], [], None
        for e in m.entities:
            x, y = e["c"] + 0.5, float(m.rows - e["r"] - 1)
            if e["type"] == "lamp":
                self.lamps.append((x, y))
            elif e["type"] == "lantern":
                self.lanterns.append((x, y))
            elif e["type"] == "exit":
                self.gate_at = (x, y)
        self.crumbles = np.array([(c + 0.5, m.rows - r - 0.5) for r in range(m.rows) for c in range(m.cols)
                                  if m.grid[r][c] == L.T_CRUMBLE], np.float32).reshape(-1, 2)
        self.dressing = [(name, x / M, m.rows - y / M) for name, x, y in decor]

    def sconces(self, cx: float, near: float) -> list:
        """The indoor stages' wall lights near ``cx``: the manor's gas globes, or an iron lantern on every other pillar."""
        if self.look.theme == "manor":
            return [(16.0 * k - 4.0 + d, GROUND + 3.57, WALL + 0.4) for k in _steps(cx, near, 16.0, -4.0) for d in (-2.55, 2.55)]
        if self.look.theme == "vaults":
            return [(12.8 * k + 6.4, GROUND + 3.9, WALL + 1.5) for k in _steps(cx, near, 12.8, 6.4)]
        return []

    # ---------------------------------------------------------------- light
    def lights(self, cx: float, t: float, lit=(), half_w: float = VIEW_W / 2) -> list:
        """The lamps near ``cx``, flickering a little; ``lit`` says which checkpoint lanterns burn."""
        out = []
        near = half_w + 12
        lamp = soften(self.look.lamp)
        for x, y in self.lamps:
            if abs(x - cx) < near:
                k = 1.0 + 0.05 * math.sin(t * 7 + x * 40)
                out.append(PointLight((x, y + P.LAMP_Y, P.PROP_Z + 0.7), lamp, 120.0 * k, 15.0))
        for i, (x, y) in enumerate(self.lanterns):
            if abs(x - cx) < near:
                on = i in lit
                out.append(PointLight((x, y + 0.95, P.PROP_Z + 1.2), (255, 214, 160) if on else (150, 180, 235),
                                      26.0 * (1 + 0.06 * math.sin(t * 8 + x)) if on else 2.5, 11.0 if on else 4.0))
        for name, x, y in self.dressing:
            if name == "oil_lamp" and abs(x - cx) < near:
                out.append(PointLight((x, y + 1.4, P.PROP_Z + 0.6), lamp, 7.0 * (1 + 0.05 * math.sin(t * 11 + x)), 7.0))
        for x, y, z in self.sconces(cx, near):
            out.append(PointLight((x, y, z + 0.9), lamp, 15.0 * (1 + 0.07 * math.sin(t * 9 + x)), 13.0))
        if self.look.theme == "manor":                                      # the chandeliers
            out += [PointLight((16.0 * k + 8.0, GROUND + 6.4, -2.6), lamp, 52.0, 17.0) for k in _steps(cx, near, 16.0, 8.0)]
        if self.gate_at and abs(self.gate_at[0] - cx) < near:
            out.append(PointLight((self.gate_at[0], self.gate_at[1] + 1.6, 0.4), (206, 222, 255), 8.0, 8.0))
        return out

    # ---------------------------------------------------------------- drawing
    def draw(self, r, cx: float, cy: float, t: float, lit=(), gate_open: bool = True, half_w: float = VIEW_W / 2) -> None:
        """Queue the stage as seen from a camera at (cx, cy)."""
        mats = self.mats
        r.reflection_plane = self.mirror
        self.sky(r, cx, cy)
        # the backdrop goes on for ever in 64 m stretches; at its far end three times the play line's width is in sight
        k0 = round(cx / PERIOD)
        side = max(1, math.ceil((half_w * 3.2 - PERIOD / 2) / PERIOD))
        for k in range(k0 - side, k0 + side + 1):
            at = m3.translate(k * PERIOD, GROUND, 0)
            for name, part in self.back.items():
                r.draw(part, mats[name], at)
            for name, part in (self.landmarks[k % 2] if self.landmarks else {}).items():
                r.draw(part, mats[name], at)
            if self.look.theme == "roofs":
                for _l, _w, hand in clock_hands(t):
                    r.draw(self.cube, mats["iron"], at @ hand)
        near = half_w + 5
        if self.ground is not None:
            for piece in self.ground.pieces:
                if piece.x1 > cx - near and piece.x0 < cx + near:
                    for name, part in piece.meshes.items():
                        r.draw(part, mats[name], piece.at)
                    if piece.tufts is not None and len(piece.tufts):
                        r.draw_instanced(self.tuft, mats["blade"], piece.tufts)
            for k, x, y in self.ground.hidden:
                if abs(x - cx) < near:
                    for name, part in self.cuts[k].items():
                        r.draw(part, mats[name], m3.translate(x, y, FRONT + 0.005))
        for x, y in self.lamps:
            if abs(x - cx) < near:
                for name, part in self.lamp.items():
                    r.draw(part, mats[name], m3.translate(x, y, P.PROP_Z))
                self.glow(r, x, y + P.LAMP_Y, P.PROP_Z + 0.3, 2.6, self.look.lamp, 0.5)
        for i, (x, y) in enumerate(self.lanterns):
            if abs(x - cx) < near:
                on = i in lit
                for name, part in self.lantern.items():
                    mat = mats[name] if name != "glass" else (self.lantern_lit if on else self.lantern_dark)
                    r.draw(part, mat, m3.translate(x, y, -0.95))
                self.glow(r, x, y + P.LANTERN_Y, -0.6, 2.0 if on else 1.1, (255, 180, 90) if on else (110, 150, 230),
                          0.55 if on else 0.18)
        for name, x, y in self.dressing:
            if abs(x - cx) < near:
                for mat, part in self.prop(name).items():
                    r.draw(part, mats[mat], m3.translate(x, y, P.PROP_Z))
                if name == "oil_lamp":
                    self.glow(r, x, y + 1.4, P.PROP_Z + 0.4, 1.5, self.look.lamp, 0.35)
        for x, y, z in self.sconces(cx, near):
            for name, part in self.wall_lantern.items():
                r.draw(part, mats[name], m3.translate(x, y, z))
            self.glow(r, x, y, z + 0.2, 1.7, self.look.lamp, 0.5)
        if self.gate_at and abs(self.gate_at[0] - cx) < near:
            x, y = self.gate_at
            at = m3.translate(x, y, -0.95)
            for name, part in self.gate.items():
                r.draw(part, mats[name], at)
            if gate_open:
                r.draw(self.portal, self.portal_mat, at)
                self.glow(r, x, y + 1.6, -0.7, 4.2, (200, 216, 255), 0.5 + 0.1 * math.sin(t * 3))
            else:
                for name, part in self.bars.items():
                    r.draw(part, mats[name], at)
        cells = self.crumbles[np.abs(self.crumbles[:, 0] - cx) < near] if len(self.crumbles) else self.crumbles
        if len(cells):
            self.slabs(r, [(x, y, 0.0, 1.0) for x, y in cells])
        self._air(r, cx, t, half_w)

    def slabs(self, r, cells) -> None:
        """Crumbling floor: (x, y, tilt, how solid 0..1) for each tile's middle."""
        at = np.array([m3.translate(x, y, 0) @ m3.rotate_z(tilt) if tilt else m3.translate(x, y, 0) for x, y, tilt, _a in cells])
        r.draw_instanced(self.crumble, self.mats["crumble"], at, [(1.0, 1.0, 1.0, a) for *_c, a in cells])

    def curtain(self, r, cells, t: float, colour, k: float = 1.0) -> list:
        """The light that seals the arena, in the boss's colour, on the tiles with their foot at each (x, y); returns
        the light it gives."""
        bars, runes = [], []
        for i, (x, y) in enumerate(cells):
            bars.append(m3.translate(x, y, 0))
            if i % 3 == 1:
                spin = m3.translate(0, 0.5, 0) @ m3.rotate_z(t * (0.9 if i % 2 else -0.9)) @ m3.translate(0, -0.5, 0)
                runes.append(m3.translate(x, y, 0) @ spin)
            self.glow(r, x, y + 0.5, 0.95, 1.15, colour, 0.34 * k)                 # overlapping: a sheet of light
        beat = [lin(colour, k * (1.5 + 0.7 * math.sin(t * 8 - y * 1.7))) for _x, y in cells]
        r.draw_instanced(self.seal["seal"], self.seal_mat, bars, beat)
        r.draw_instanced(self.seal["rune"], self.seal_mat, runes, [lin(colour, 3.2 * k)] * len(runes))
        return [PointLight((x, y + 0.5, 1.6), colour, 9.0 * k, 7.0) for i, (x, y) in enumerate(cells) if i % 4 == 1]

    def prop(self, name: str) -> dict:
        """The pieces of a kind of set dressing, by material."""
        if name not in self.decor:
            self.decor[name] = {k: self._mk(d) for k, d in P.decor(name).meshes().items()}
        return self.decor[name]

    def sky(self, r, cx: float, cy: float) -> None:
        """The moon where the look puts it on screen, far behind everything, sinking a little as you climb."""
        across, down, size = self.look.moon
        if size <= 0:
            return
        far = 700.0
        k = (far + CAM_DIST) / CAM_DIST                   # how much wider the view is out there
        x = cx + (across - 0.5) * VIEW_W * k
        y = cy + (0.5 - down) * VIEW_H * k - max(0.0, cy - 9.0) * k * 0.3
        s = size * VIEW_H * k / 2
        r.draw(self.moon, self.mats["moon"], m3.translate(x, y, -far) @ m3.rotate_y(-1.2) @ m3.scale(s))
        self.glow(r, x, y, -far - s * 1.2, s * 3.4, self.look.moonlight[0], 0.42)

    def glow(self, r, x, y, z, radius: float, colour, strength: float) -> None:
        """A soft halo of added light facing the camera."""
        r.draw(self.card, self.mats["halo"], m3.translate(x, y, z) @ m3.scale(radius * 2, radius * 2, 1.0),
               tint=lin(colour, strength))

    def _air(self, r, cx: float, t: float, half_w: float) -> None:
        """Banks of mist drifting at three depths, and the moonlight falling through the manor's windows."""
        look = self.look
        # far banks first: they are blended over one another
        for z, y, w, h, speed, a in ((-24.0, 2.6, 46.0, 9.0, 0.5, 0.9), (-11.0, 1.2, 30.0, 5.0, 0.35, 0.7),
                                     (-3.4, 0.5, 20.0, 2.6, 0.25, 0.55), (2.6, -1.6, 22.0, 3.6, -0.3, 0.8)):
            if look.interior and z < -10:
                continue
            step = w * 0.62
            shift = t * speed
            side = half_w * (1 - z / CAM_DIST) + w / 2
            rows = [m3.translate(k * step + shift, GROUND + y + 0.3 * math.sin(k * 2.1), z) @ m3.scale(w, h * (0.8 + 0.3 * (k % 2)), 1)
                    for k in _steps(cx, side, step, shift)]
            r.draw_instanced(self.card, self.mats["mist"], rows, [(1.0, 1.0, 1.0, a * look.mist)] * len(rows))
        if look.theme == "manor":
            for k in _steps(cx, half_w * 1.2 + 4, 16.0, 5.9):
                m = m3.translate(16.0 * k + 5.9, GROUND + 3.9, -4.2) @ m3.rotate_y(0.35) @ m3.rotate_z(0.36)
                r.draw(self.card, self.mats["shaft"], m @ m3.scale(3.0, 9.6, 1.0))

    # ---------------------------------------------------------------- getting ready, and tidying up
    def meshes(self) -> list:
        groups = (self.back, *self.landmarks, self.lamp, self.lantern, self.gate, self.bars, self.seal, self.wall_lantern, *self.cuts,
                  *self.decor.values())
        return [part for group in groups for part in group.values()] + [
            self.portal, self.crumble, self.tuft, self.card, self.moon, self.cube]

    def release(self) -> None:
        if self.ground is not None:
            self.ground.release()
            self.ground = None
        for part in self.meshes():
            part.release()
        if self._env is not None:
            self._env.release()
            self._env = None


def _steps(cx: float, near: float, step: float, first: float) -> range:
    """Every whole k with ``first + k * step`` within ``near`` of ``cx``."""
    return range(math.ceil((cx - near - first) / step), math.floor((cx + near - first) / step) + 1)


__all__ = ["Ground", "Stage", "camera", "eye", "half_view", "CLOCK", "GROUND", "MARGIN", "PIECE"]

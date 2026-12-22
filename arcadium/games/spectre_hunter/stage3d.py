"""A stage of Spectre Hunter in 3D: its light and sky, the backdrop, the terrain from its tile map and what stands
on it. The hunter and the spectres are drawn over it by whoever owns the scene (``cast3d``)."""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.renderer3d import Camera, Fog, PointLight
from . import levels as L
from . import props3d as P
from .art3d import (BY_THEME, CAM_DIST, FRONT, MIRROR, VIEW_H, VIEW_W, WALL, M,
                    crumble_data, environment, fittings_data, lin, materials,
                    soften, terrain_data, tuft_data)
from .backdrops3d import BACKDROPS, CLOCK, PERIOD, clock_hands

CHUNK = 24                     # columns of terrain per mesh
GROUND = float(L.GROUND_ROWS)  # the height of the ground line above the bottom of the map
RAILED = {"manor", "roofs", "finale"}
CARD = m3.rotate_x(math.pi / 2)


def camera(aspect: float, cx: float, cy: float) -> Camera:
    """A level side view centred on (cx, cy) that shows the classic window's 32 x 18 metres of the play line, or
    more on a wider or taller screen, never less."""
    half_h = max(VIEW_H / 2, VIEW_W / 2 / aspect)
    fov = math.degrees(2 * math.atan(half_h / CAM_DIST))
    return Camera(position=(cx, cy, CAM_DIST), target=(cx, cy, 0.0), fov=fov, near=1.0, far=900.0)


class Stage:
    """One look with one map loaded. ``surf`` (Surfaces) is shared by every stage."""

    def __init__(self, ctx, surf, theme: str, *, env_size=(1024, 512), samples: int = 64):
        self.ctx = ctx
        self.look = look = BY_THEME[theme]
        self.mats = materials(surf, look)
        self.env = environment(ctx, look, env_size, samples)
        self.fog = Fog(density=look.density, height_falloff=0.03, base_height=GROUND, color=look.fog, sun_scatter=0.5,
                       max_opacity=0.94, start=CAM_DIST + 1.5)
        mk = self._mk = lambda data: mesh.Mesh(ctx, data)      # noqa: E731
        self.back = {k: mk(d) for k, d in BACKDROPS[theme]().meshes().items()}
        self.lamp = {k: mk(d) for k, d in P.lamp().meshes().items()}
        self.lantern = {k: mk(d) for k, d in P.lantern().meshes().items()}
        self.gate = {k: mk(d) for k, d in P.gate().meshes().items()}
        self.bars = {k: mk(d) for k, d in P.gate_bars().meshes().items()}
        self.portal = mk(P.portal())
        self.torch = {k: mk(d) for k, d in P.torch().meshes().items()} if theme == "vaults" else {}
        self.cuts = [{k: mk(d) for k, d in b.meshes().items()} for b in P.cutaways(theme)]
        self.mirror = GROUND if theme in MIRROR else None       # the height of its shining floor
        self.decor: dict = {}
        self.crumble = mk(crumble_data())
        self.tuft = mk(tuft_data())
        self.card = mk(mesh.plane(1.0, 1.0, 1, uv_scale=1.0).transformed(CARD))
        self.moon = mk(mesh.sphere(1.0, 48, 32))
        self.cube = mk(mesh.box(1.0, 1.0, 1.0))
        from ...engine.material import Material
        lit, accent = look.lamp, look.accent
        self.mats["face"] = Material("clock_face", base_color=(60, 50, 36), emissive=(255, 214, 140),
                                     emissive_strength=1.35, roughness=0.5)
        self.lantern_lit = Material("lantern_lit", base_color=(40, 26, 12), emissive=(255, 178, 84), emissive_strength=5.0)
        self.lantern_dark = Material("lantern_dark", base_color=(40, 60, 96), roughness=0.12, emissive=(96, 140, 220),
                                     emissive_strength=0.35)
        self.portal_mat = Material("portal", base_color=(20, 24, 40), emissive=(206, 222, 255), emissive_strength=1.7,
                                   alpha=0.9, alpha_mode="blend", rim=accent, rim_strength=0.0)
        self.lit = lit
        self.chunks: list = []
        self.m = None

    # ---------------------------------------------------------------- the map
    def load(self, m, decor=()) -> None:
        """Build the terrain of a tile map; ``decor`` is [(name, x, y)] in the game's pixels (y: its foot)."""
        self._drop_chunks()
        self.m = m
        interior = self.look.interior
        for c0 in range(0, m.cols, CHUNK):
            parts = {**terrain_data(m, c0, c0 + CHUNK, interior)}
            for k, d in fittings_data(m, c0, c0 + CHUNK, self.look.theme in RAILED).items():
                parts[k] = d
            self.chunks.append({k: self._mk(d) for k, d in parts.items()})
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
        self.tufts = self._plant(m) if self.look.top[0] == "turf" else None
        self.sconces = self._sconces(m) if interior else []
        self.hidden = self._cutaways(m)

    def _plant(self, m) -> np.ndarray:
        """Grass along every walkable edge."""
        rng = np.random.default_rng(m.cols)
        rows = []
        for r in range(1, m.rows):
            for c in range(m.cols):
                if m.grid[r][c] == L.T_STONE and m.grid[r - 1][c] != L.T_STONE:
                    y = float(m.rows - r)
                    for z, n in ((0.96, 3), (0.5, 1), (-0.8, 1), (-1.6, 1)):
                        for _ in range(n):
                            s = rng.uniform(0.6, 1.25)
                            rows.append(m3.translate(c + rng.random(), y - 0.02, z + rng.uniform(-0.12, 0.08))
                                        @ m3.rotate_y(rng.uniform(-0.6, 0.6)) @ m3.scale(s, s, s))
        return np.array(rows, np.float32)

    def _sconces(self, m) -> list:
        """Where the indoor stages' wall lights burn: the manor's candles, or a torch on every other pillar."""
        if self.look.theme == "manor":
            return [(x + d, GROUND + 3.55, WALL + 0.4) for x in np.arange(12.0, m.cols, 16.0) for d in (-2.55, 2.55)]
        return [(x, GROUND + 3.9, WALL + 1.5) for x in np.arange(6.4, m.cols, 12.8)]

    def _cutaways(self, m) -> list:
        """Places in the ground's cut face with room for something: [(which, x, y)]."""
        solid = np.array([[m.grid[r][c] == L.T_STONE for c in range(m.cols)] for r in range(m.rows - L.GROUND_ROWS, m.rows)])
        rng = np.random.default_rng(m.cols + 7)
        theme, out, c = self.look.theme, [], 5
        while c < m.cols - 4:
            if solid[:, c - 2:c + 3].all():
                out.append((len(out) % len(self.cuts), c + 0.5, GROUND - (2.75 if theme != "graveyard" else 2.45) + rng.uniform(-0.1, 0.2)))
                c += int(rng.integers(7, 13))
            else:
                c += 1
        return out

    # ---------------------------------------------------------------- light
    def lights(self, cx: float, t: float, lit=()) -> list:
        """The lamps near ``cx``, flickering a little; ``lit`` says which checkpoint lanterns burn."""
        out = []
        near = VIEW_W / 2 + 9
        lamp = soften(self.look.lamp)
        for x, y in self.lamps:
            if abs(x - cx) < near:
                k = 1.0 + 0.05 * math.sin(t * 7 + x * 40)
                out.append(PointLight((x, y + P.LAMP_Y, P.PROP_Z + 0.7), lamp, 120.0 * k, 15.0))
        for i, (x, y) in enumerate(self.lanterns):
            if abs(x - cx) < near:
                on = i in lit
                out.append(PointLight((x, y + 0.95, P.PROP_Z + 1.2), (255, 214, 160) if on else (150, 180, 235),
                                      26.0 * (1 + 0.06 * math.sin(t * 8 + i)) if on else 2.5, 11.0 if on else 4.0))
        for x, y, z in self.sconces:
            if abs(x - cx) < near:
                out.append(PointLight((x, y, z + 0.9), lamp, 15.0 * (1 + 0.07 * math.sin(t * 9 + x)), 13.0))
        if self.look.theme == "manor":
            for k in range(4):                                              # the chandeliers
                x = -PERIOD / 2 + PERIOD * (2 * k + 1) / 8
                x += PERIOD * round((cx - x) / PERIOD)
                if abs(x - cx) < near:
                    out.append(PointLight((x, GROUND + 6.4, -2.6), lamp, 52.0, 17.0))
        if self.gate_at and abs(self.gate_at[0] - cx) < near:
            out.append(PointLight((self.gate_at[0], self.gate_at[1] + 1.6, 0.4), (206, 222, 255), 8.0, 8.0))
        return out

    # ---------------------------------------------------------------- drawing
    def draw(self, r, cx: float, cy: float, t: float, lit=(), gate_open: bool = True, crumbles=None) -> None:
        """Queue the stage as seen from a camera at (cx, cy)."""
        mats = self.mats
        r.reflection_plane = self.mirror
        self.sky(r, cx, cy)
        k0 = round(cx / PERIOD)
        for k in (k0 - 1, k0, k0 + 1):
            at = m3.translate(k * PERIOD, GROUND, 0)
            for name, part in self.back.items():
                r.draw(part, mats[name], at)
            if self.look.theme == "roofs":
                for _l, _w, hand in clock_hands(t):
                    r.draw(self.cube, mats["iron"], at @ hand)
        reach = VIEW_W / 2 + 6
        for i, chunk in enumerate(self.chunks):
            if (i + 1) * CHUNK > cx - reach and i * CHUNK < cx + reach:
                for name, part in chunk.items():
                    r.draw(part, mats[name])
        near = VIEW_W / 2 + 4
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
            if abs(x - cx) < near + 2:
                for mat, part in self._decor(name).items():
                    r.draw(part, mats[mat], m3.translate(x, y, P.PROP_Z))
        for x, y, z in self.sconces:
            if abs(x - cx) < near:
                for name, part in self.torch.items():
                    r.draw(part, mats[name], m3.translate(x, y, z))
                self.glow(r, x, y, z + 0.2, 1.7, self.look.lamp, 0.5)
        for k, x, y in self.hidden:
            if abs(x - cx) < near:
                for name, part in self.cuts[k].items():
                    r.draw(part, mats[name], m3.translate(x, y, FRONT + 0.005))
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
        cells = self.crumbles if crumbles is None else crumbles
        cells = cells[np.abs(cells[:, 0] - cx) < near] if len(cells) else cells
        if len(cells):
            at = np.tile(np.eye(4, dtype=np.float32), (len(cells), 1, 1))
            at[:, 0, 3], at[:, 1, 3] = cells[:, 0], cells[:, 1]
            r.draw_instanced(self.crumble, mats["crumble"], at)
        if self.tufts is not None:
            near_by = self.tufts[np.abs(self.tufts[:, 0, 3] - cx) < near]
            r.draw_instanced(self.tuft, mats["blade"], near_by)
        self._air(r, cx, t)

    def _decor(self, name: str) -> dict:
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

    def _air(self, r, cx: float, t: float) -> None:
        """Banks of mist drifting at three depths, and the moonlight falling through the manor's windows."""
        look = self.look
        rows, tints = [], []
        for z, y, w, h, speed, a in ((-24.0, 2.6, 46.0, 9.0, 0.5, 0.9), (-11.0, 1.2, 30.0, 5.0, 0.35, 0.7),
                                     (-3.4, 0.5, 20.0, 2.6, 0.25, 0.55), (2.6, -1.6, 22.0, 3.6, -0.3, 0.8)):
            if look.interior and z < -10:
                continue
            step = w * 0.62
            shift = t * speed
            k0 = math.floor((cx - shift) / step)
            for k in range(k0 - 2, k0 + 4):
                x = k * step + shift
                rows.append(m3.translate(x, GROUND + y + 0.3 * math.sin(k * 2.1), z) @ m3.scale(w, h * (0.8 + 0.3 * (k % 2)), 1))
                tints.append((1.0, 1.0, 1.0, a * look.mist))
        # far banks first: they are blended over one another
        r_rows = np.array(rows, np.float32)
        order = np.argsort(r_rows[:, 2, 3])
        for z in np.unique(r_rows[:, 2, 3]):
            pick = [i for i in order if r_rows[i, 2, 3] == z]
            r.draw_instanced(self.card, self.mats["mist"], r_rows[pick], np.array(tints, np.float32)[pick])
        if look.theme == "manor":
            for k in range(round((cx - 24) / 16), round((cx + 24) / 16) + 1):
                x = k * 16.0 - PERIOD / 2 + PERIOD / 16 + 32
                m = m3.translate(x + 1.9, GROUND + 3.9, -4.2) @ m3.rotate_y(0.35) @ m3.rotate_z(0.36)
                r.draw(self.card, self.mats["shaft"], m @ m3.scale(3.0, 9.6, 1.0))

    # ---------------------------------------------------------------- tidying up
    def _drop_chunks(self) -> None:
        for chunk in self.chunks:
            for part in chunk.values():
                part.release()
        self.chunks = []

    def release(self) -> None:
        self._drop_chunks()
        for group in (self.back, self.lamp, self.lantern, self.gate, self.bars, self.torch, *self.cuts, *self.decor.values()):
            for part in group.values():
                part.release()
        for part in (self.portal, self.crumble, self.tuft, self.card, self.moon, self.cube):
            part.release()
        self.env.release()


__all__ = ["Stage", "camera", "CLOCK", "GROUND"]

"""Hex Pulse drawn by the engine: the shaft from ``art3d``, seen from above, and the walls where the game has them.

The view only reads the game's state; the rules stay in ``game.py`` and are the same in both windows. An angle in the
game is the same angle here, and a distance from the middle is that distance along the floor of the funnel.
"""

from __future__ import annotations

import math
from collections import deque

import numpy as np

from ...engine import math3d as m3
from ...engine.frame import DEFAULT_POST
from ...engine.material import srgb_to_linear
from ...engine.renderer3d import Camera, Fog, PointLight, Renderer3D
from .art3d import BANDS, CORE, ORBIT_M, RIM, TAN30, UNIT, WALL_H, Art, height, place, point, slope
from .effects3d import Effects
from .game import LEVEL_TIME, ORBIT, PALETTE, SPAWN_R, _ang_dist
from .hud3d import Hud
from .render import C30, SECTOR

EYE = 14.5                       # the camera's height over the core, in metres
FOV = 74.0
RISE = 2.6                       # walls come up out of the floor over so many metres
TRAIL = 26
SECTORS = (np.arange(6) + 0.5) * SECTOR


def lin(c, k: float = 1.0, a: float = 1.0) -> tuple:
    return (srgb_to_linear(c[0]) * k, srgb_to_linear(c[1]) * k, srgb_to_linear(c[2]) * k, a)


def _smooth(k):
    k = np.clip(k, 0.0, 1.0)
    return k * k * (3 - 2 * k)


class HexView:
    """Draws one run."""

    def __init__(self, host, game):
        self.game = game
        self.art = host.shared("hex_pulse.art", Art)
        self.r = host.shared("hex_pulse.renderer", lambda c: Renderer3D(c, (1280, 720), shadow_size=16, cascades=0))
        self.r.ssao_radius = 0.7
        self.ui_size = host.gfx.ui_size
        self.show_hud = True
        self.fx3d = Effects(seed=7)
        self.trail: deque = deque(maxlen=TRAIL)
        self.bank = 0.0
        self.stage, self.old_stage = game.stage, game.stage   # a new level's chamber spreads over the old one's
        self.front = RIM + 1.0                                # how far it has got, in metres
        self.rows: dict = {}                                  # wall -> how brightly it answers: a close call, the end
        self.dolly = 0.0
        self.last_t = None
        self.dt = 1 / 60
        self.hud = Hud(self)

    # ------------------------------------------------------------------ moments
    def fx(self, kind: str, **kw) -> None:
        """A moment worth showing: ``start``, ``level``, ``wall``, ``close`` or ``end``."""
        g = self.game
        if kind == "level":
            self.old_stage, self.stage, self.front = self.stage, g.stage, 0.0
        elif kind == "close":
            self.rows[id(kw["row"])] = 1.0
            side = kw["side"]
            self.fx3d.close(point(g.rot + g.pa, ORBIT_M, 0.35), g.rot + g.pa, side, g.accent)
        elif kind == "end":
            self.fx3d.end(point(g.rot + g.pa, ORBIT_M, 0.35), g.accent)
        self.hud.event(kind, **kw)

    def _motion(self) -> None:
        g = self.game
        dt = 1 / 60 if self.last_t is None else max(0.0, min(0.1, g.time - self.last_t))
        self.last_t, self.dt = g.time, dt
        if self.front <= RIM:
            self.front += dt * 21.0
        self.bank += (g.pv / g.omega - self.bank) * min(1.0, dt * 14)
        self.dolly += ((1.0 if g.dead else 0.0) - self.dolly) * min(1.0, dt * 3.2)
        for k in list(self.rows):
            self.rows[k] *= math.exp(-dt * 4.0)
            if self.rows[k] < 0.02 and not g.dead:
                del self.rows[k]
        if not g.dead and not g.frozen:
            self.trail.append(g.pa)
        self.fx3d.update(dt)

    # ------------------------------------------------------------------ colours
    def colour(self, x) -> np.ndarray:
        """The light's colour (linear) ``x`` metres out: the new level's inside its front, the old one's beyond."""
        a, b = (np.array(lin(PALETTE[s])[:3]) for s in (self.stage, self.old_stage))
        k = _smooth((self.front - np.atleast_1d(np.asarray(x, np.float64))) / 0.8)[:, None]
        return b + (a - b) * k

    def tints(self, x, k, white=0.0, alpha=1.0) -> np.ndarray:
        """Tints for pieces ``x`` metres out: the colour there, bleached by ``white``, ``k`` times as bright."""
        c = self.colour(x)
        c = c + (np.array([1.0, 1.0, 1.0]) - c) * np.reshape(white, (-1, 1))
        out = np.ones((len(c), 4))
        out[:, :3] = c * np.reshape(k, (-1, 1))
        out[:, 3] = alpha
        return out

    # ------------------------------------------------------------------ the camera
    def camera(self) -> Camera:
        """Straight down the shaft, never quite still: it leans round the core, breathes with the beat and goes closer
        to where a run ended. It never turns: what turns is the shaft."""
        g = self.game
        calm = g.reduced_motion
        t = g.time
        lean = 0.0 if calm else 1.0
        d = EYE - (0.0 if calm else 0.22 * g.pulse)
        look = np.array(point(g.rot + g.pa, ORBIT_M, 0.0)) * 0.55 * self.dolly
        d -= 3.6 * self.dolly
        x = 1.45 * math.sin(t * 0.31) * lean + 0.35 * self.bank * math.sin(g.rot + g.pa) * -lean
        z = 1.05 * math.cos(t * 0.23) * lean
        ox, oy = g.shake.offset
        aspect = self.ui_size[0] / self.ui_size[1]
        half = math.tan(math.radians(FOV / 2))
        if aspect < 1.25:                                     # a tall window: as much to the sides as there is above
            half *= 1.25 / aspect
        return Camera(position=(x + look[0] + ox * 0.01, d, z + look[2] + oy * 0.01), target=(look[0] * 0.9, 0.0, look[2] * 0.9),
                      up=(0.0, 0.0, -1.0), fov=math.degrees(2 * math.atan(half)), near=0.5, far=80.0)

    # ------------------------------------------------------------------ frame
    def draw(self, gfx) -> None:
        g, art, r = self.game, self.art, self.r
        self.ui_size = gfx.ui_size
        self._motion()
        frame = gfx.frame(4)
        frame.post = {**DEFAULT_POST, "bloom": 0.075, "threshold": 1.0, "vignette": 0.42, "contrast": 1.06,
                      "exposure": 1.05 - 0.25 * self.dolly, "saturation": 1.0 - 0.45 * self.dolly}
        cam = self.camera()
        accent = PALETTE[self.stage]
        craft = point(g.rot + g.pa, ORBIT_M, 0.75)
        beat = 0.0 if g.reduced_motion else g.pulse
        lights = [PointLight((0.0, 1.9, 0.0), accent, 15.0 + 20.0 * beat, 13.0, soft=0.8)]
        if not g.dead:
            lights.append(PointLight(craft, (235, 240, 255), 1.7, 3.4, soft=0.4))
        lights += self.fx3d.lights()
        r.begin(cam, art.env, lights=lights, fog=Fog(density=0.0), time=g.time)
        r.sky = False
        turn = m3.rotate_y(-g.rot)
        self._floor(turn, beat)
        self._walls(beat)
        self._core(turn, beat)
        if not g.dead:
            self._craft()
        self.fx3d.draw(r, art, cam)
        self.view_proj = cam.projection(gfx.size[0] / max(1, gfx.size[1])) @ cam.view()
        frame.begin((0.0, 0.0, 0.0))
        r.render(frame)
        frame.end(gfx.screen)
        if self.show_hud:
            self.hud.draw(gfx, self.dt)

    def project(self, p) -> tuple[float, float]:
        """Where a place in the world is on the screen, in UI pixels."""
        v = self.view_proj @ np.array([*p, 1.0])
        w = max(v[3], 1e-6)
        return ((v[0] / w * 0.5 + 0.5) * self.ui_size[0], (0.5 - v[1] / w * 0.5) * self.ui_size[1])

    # ------------------------------------------------------------------ pieces
    def _floor(self, turn, beat: float) -> None:
        art, r = self.art, self.r
        edges = np.linspace(CORE * 0.9, RIM, BANDS + 1)
        mids = (edges[1:] + edges[:-1]) / 2
        wave = np.zeros(len(mids))
        for q in () if self.game.reduced_motion else self.game.rings:      # a beat runs up the floor as a swell of its light
            wave += (1 - q) ** 1.4 * np.exp(-((mids - CORE - 13.0 * q) / 1.1) ** 2)
        if self.front < RIM:                                               # and so does the edge of a new level's chamber
            wave += 1.6 * np.exp(-((mids - self.front) / 1.1) ** 2) * (mids < self.front)
        tint = self.tints(mids, (0.10 + 0.55 * wave) * np.clip(1.2 - mids / 18.0, 0.3, 1.0))
        for i, x in enumerate(mids[mids < 9.0 * max(1.0, self.ui_size[0] / self.ui_size[1]) + 3.0]):
            kind = self.stage if x < self.front else self.old_stage
            # the tint colours the stone as well: it is so dark that only the inlay's light shows it
            r.draw(art.floor[i], art.floors[kind], turn, tint=tuple(tint[i]))
        # a line of light down every corner of the shaft
        xs = np.linspace(CORE, RIM, 40)
        xm, ln = (xs[1:] + xs[:-1]) / 2, np.diff(xs)
        a = np.repeat(np.arange(6) * SECTOR + self.game.rot, len(xm))
        k = 1 / math.cos(math.pi / 6)
        xm, ln = np.tile(xm, 6), np.tile(ln, 6)
        r.draw_instanced(art.box, art.neon, place(a, xm * k, height(xm) + 0.012, 0.0, ln * k * 1.02, 0.03, 0.02,
                                                  lean=slope(xm) / k), self.tints(xm, (0.28 + 0.25 * beat) * np.clip(1.2 - xm / 16.0, 0.2, 1.0)))

    def wall_pieces(self) -> dict:
        """What every wall is made of just now, by kind: matrices and tints (tests read it too).

        All walls are worked out together: one entry per solid side of a wall, then each kind of piece in one go."""
        g = self.game
        far = SPAWN_R / UNIT
        rows = [r for r in g.rows if r.mask and r.a / UNIT < far - 0.2 and (r.a + r.th) / UNIT > CORE - 0.1]
        if not rows:
            return {}
        beat = 0.0 if g.reduced_motion else g.pulse
        a = np.maximum([r.a / UNIT for r in rows], CORE - 0.12)     # what is already inside the core is not seen
        th = np.array([(r.a + r.th) / UNIT for r in rows]) - a
        up = _smooth((far - a) / RISE)
        solid = np.array([[(r.mask >> s) & 1 for s in range(6)] for r in rows], bool)
        hot = np.array([self.rows.get(id(r), 0.0) for r in rows])
        near = _smooth(1.0 - (a - ORBIT_M) / 7.0)                    # the wall that matters now is the brightest
        w, s = np.nonzero(solid)                                     # the wall and the sector of every solid side
        colour = self.colour(a)
        a, th, up, hot, near = a[w], th[w], up[w], hot[w], near[w]
        colour = colour[w]
        t = SECTORS[s] + g.rot
        mid, half, h = a + th / 2, a * TAN30, WALL_H * up
        y0, k = height(a), slope(mid)
        y = y0 + k * th / 2 + h / 2 - 0.08                           # the middle of the wall; its top is ``roof`` there
        roof = y + h / 2
        zero, one = np.zeros(len(w)), np.ones(len(w))

        def tint(strength, white=0.0):
            out = np.ones((len(w), 4))
            out[:, :3] = (colour + (1.0 - colour) * np.reshape(white, (-1, 1))) * np.reshape(strength, (-1, 1))
            return out

        body = np.tile([0.9, 0.9, 1.0, 1.0], (len(w), 1))
        glow = tint(0.22 + 0.34 * near + 0.14 * beat + 1.2 * hot)
        out = {"box": (place(t, mid, y, zero, th, h, 2 * half, lean=k), body),
               "deck": (place(t, mid, roof + 0.006, zero, th, one, 2 * half, lean=k), glow),
               "light": (place(t, a - 0.55, y0 + 0.012 - 0.55 * slope(a), zero, 1.1 * one, one, 2 * half * 0.98, lean=slope(a)),
                         tint((0.20 + 0.35 * near + 0.2 * beat) * up))}
        for side in (-1, 1):
            out[f"end{side}"] = (place(t, a, y - k * th / 2, side * half, th, h, th, lean=k), body)
            out[f"deck{side}"] = (place(t, a, roof + 0.006 - k * th / 2, side * half, th, one, th, lean=k), glow)
        # lines of light: the inner edge along the top and at the foot, which is what must not be touched, the face
        # between them, and the sides of every gap
        line = tint(1.3 + 1.1 * near + 0.7 * beat + 4.0 * hot, 0.03 + 0.10 * near + 0.5 * np.minimum(1.0, hot))
        foot = line * [0.7, 0.7, 0.7, 1.0]
        face = tint(0.10 + 0.20 * near + 0.08 * beat + 0.6 * hot)
        parts = [((t, a, roof - k * th / 2, zero, 0.055 * one, 0.055 * one, 2 * half + 0.03, zero, zero), line),
                 ((t, a - 0.012, y0 + 0.05, zero, 0.03 * one, 0.05 * one, 2 * half, zero, zero), foot),
                 ((t, a, y - k * th / 2, zero, 0.02 * one, h * 0.92, 2 * half, zero, zero), face)]
        for side in (-1, 1):
            e = ~solid[w, (s + side) % 6]
            if e.any():
                parts.append((tuple(v[e] for v in (t, mid, roof, side * (half + th * TAN30 / 2), th / C30, 0.055 * one, 0.055 * one,
                                                   side * math.pi / 6 * one, k)), line[e]))
        args = [np.concatenate(v) for v in zip(*(p for p, _t in parts), strict=True)]
        out["line"] = (place(*args[:8], lean=args[8]), np.concatenate([q for _p, q in parts]))
        gap = self.way_out() if g.dead else None
        if gap is not None:                                          # after the end: the way that was open, in white
            r, wide = g.hit_row.a / UNIT, min(g.hit_row.th / UNIT, 0.7)
            q = self.dolly * (0.9 + 0.5 * math.cos(g.time * 7))
            m = place([(gap + 0.5) * SECTOR + g.rot], r + wide / 2, height(r) + 0.12, 0.0, wide, 1.0, 2 * r * TAN30 * 0.86, turn=math.pi)
            out["light"] = (np.concatenate([out["light"][0], m]), np.concatenate([out["light"][1], [(q, q, q, 1.0)]]))
        return out

    def _walls(self, beat: float) -> None:
        art, r = self.art, self.r
        kinds = {"box": (art.box, art.lacquer), "end-1": (art.ends[0], art.lacquer), "end1": (art.ends[1], art.lacquer),
                 "deck": (art.deck, art.top), "deck-1": (art.deck_ends[0], art.top), "deck1": (art.deck_ends[1], art.top),
                 "line": (art.box, art.neon), "light": (art.deck, art.light)}
        for kind, (m, t) in self.wall_pieces().items():
            r.draw_instanced(*kinds[kind], m, t)

    def _core(self, turn, beat: float) -> None:
        """The hexagon in the middle. Its rim fills with light, side by side, as the level's ten seconds go by."""
        g, art, r = self.game, self.art, self.r
        dead = 1.0 - 0.75 * self.dolly
        body = (0.9, 0.9, 1.0, 1.0)
        for m in (art.collar, art.inner, art.well):
            r.draw(m, art.lacquer, turn, tint=body)
        c = self.colour(0.0)[0]
        s = 1.0 + 0.16 * beat
        white = np.array([1.0, 1.0, 1.0])
        glow = (c + (white - c) * (0.04 + 0.12 * beat)) * dead
        gm = turn @ m3.rotate_y(math.pi / 6) @ m3.scale(s, 1.0, s)
        r.draw(art.gem, art.crystal, gm, tint=(*(glow * (0.16 + 0.25 * beat)), 1.0))
        r.draw(art.heart, art.neon, gm, tint=(*(glow * (1.1 + 1.6 * beat)), 1.0))
        th = SECTORS + g.rot
        x = CORE - 0.02
        r.draw_instanced(art.box, art.neon, place(th, x, 0.80, 0.0, 0.05, 0.05, 2 * x * TAN30 + 0.02, lean=0.0),
                         self.tints([0.0] * 6, 0.5 + 0.5 * beat))
        full = ((g.t % LEVEL_TIME) / LEVEL_TIME if g.started else 0.0) * 6
        k = np.clip(full - np.arange(6), 0.0, 1.0)
        on = k > 0.001
        x = CORE - 0.15
        side = 2 * x * TAN30
        r.draw_instanced(art.box, art.neon, place(th, x, 0.865, 0.0, 0.07, 0.02, side, lean=0.0), self.tints([0.0] * 6, 0.12))
        if on.any():
            r.draw_instanced(art.box, art.neon, place(th[on], x, 0.875, side * (k[on] - 1) / 2, 0.06, 0.02, side * k[on], lean=0.0),
                             self.tints([0.0] * int(on.sum()), 1.7 * dead, white=0.25))

    def _craft(self) -> None:
        g, art, r = self.game, self.art, self.r
        a = g.rot + g.pa
        x, y, z = point(a, ORBIT_M, 0.45)
        lean = 0.0 if g.reduced_motion else self.bank
        m = m3.translate(x, y, z) @ m3.rotate_y(-a + 0.32 * lean) @ m3.rotate_x(-0.45 * lean) @ m3.scale(1.3)
        r.draw(art.craft, art.white, m)
        n = len(self.trail)
        if n > 2:
            p = np.array([point(g.rot + q, ORBIT_M - 0.12, 0.3) for q in self.trail])
            d = np.diff(p, axis=0)
            ln = np.linalg.norm(d, axis=1)
            keep = (ln > 0.004) & (ln < 1.0)
            if keep.any():
                mid = ((p[1:] + p[:-1]) / 2)[keep]
                ang = np.arctan2(d[keep, 2], d[keep, 0])
                k = (np.arange(1, n) / n)[keep] ** 2
                q = np.zeros((len(mid), 4, 4))
                q[:, 0, 0], q[:, 2, 0] = np.cos(ang) * ln[keep] * 1.05, np.sin(ang) * ln[keep] * 1.05
                q[:, 1, 1] = 0.02
                q[:, 0, 2], q[:, 2, 2] = -np.sin(ang) * (0.05 + 0.10 * k), np.cos(ang) * (0.05 + 0.10 * k)
                q[:, :3, 3], q[:, 3, 3] = mid, 1.0
                r.draw_instanced(art.box, art.echo, q, self.tints([0.0] * len(mid), 0.9 * k, white=0.7))

    def way_out(self):
        """After the end: the wall that was hit and the gap in it nearest to the craft (its sector), or None."""
        g = self.game
        row = g.hit_row
        gaps = [] if row is None else [s for s in range(6) if not (row.mask >> s) & 1]
        return min(gaps, key=lambda s: _ang_dist(g.pa, (s + 0.5) * SECTOR)) if gaps else None

    def release(self) -> None:
        self.fx3d.clear()

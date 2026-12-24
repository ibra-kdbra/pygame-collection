"""Skyline Stack gameplay: slide, drop, slice, climb.

The rules live in ``rules`` and here, and are the same in both windows. The classic window draws itself below; the engine
window's scene (``view3d``) reads the same state and is told of moments through ``_tell``.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp, lerp, lerp_color
from ...gfx import draw, theme
from ...gfx import three as T
from ...gfx.text import draw_text, draw_vtext
from ...ui import hud
from ..base import GameScene
from . import floor_color, rules
from .rules import HOVER, SLAB_H, START_SIZE, ZEN_FLOORS

GRAVITY = 95.0         # drop gravity for the slab and the sliced pieces
PIECE_FALL = 0.55      # a sliced piece falls with this much of it ...
PIECE_LIFE = 1.5       # ... for this long
SLOW_FALL = 0.2        # in the engine window it takes its time, so that there is something to watch,
SLOW_LIFE = 3.0        # and is out of sight only later
SQUARE = 7.0           # half the width of the square a piece can land on
GOLD = (255, 224, 120)
FLOOR_PX = 56          # rough pixels per floor, only used for background parallax

# Sky colour by altitude in floors: twilight at street level, deep space above.
SKY_KEYS = [(0, (86, 110, 190)), (8, (118, 84, 170)), (18, (74, 54, 138)), (30, (34, 32, 94)),
            (46, (14, 14, 46)), (70, (6, 7, 22))]
SKY_SPAN = 13.0


def _build_ramp():
    """Pre-computed altitude -> colour table (quarter-floor steps)."""
    ramp = []
    for i in range(70 * 4 + 1):
        a = i / 4
        for k in range(len(SKY_KEYS) - 1):
            a0, c0 = SKY_KEYS[k]
            a1, c1 = SKY_KEYS[k + 1]
            if a <= a1:
                t = (a - a0) / (a1 - a0)
                ramp.append(tuple(int(c0[j] + (c1[j] - c0[j]) * t) for j in range(3)))
                break
        else:
            ramp.append(SKY_KEYS[-1][1])
    return ramp


RAMP = _build_ramp()


def sky_at(alt: float):
    return RAMP[int(clamp(alt, 0.0, 69.9) * 4)]


def _slab_mesh(bands: bool) -> T.Mesh:
    """Unit-footprint slab: sill, darker window band and a bright ledge (or a plain box for distant floors)."""
    h = SLAB_H / 2
    if bands:
        ys = [-h, -h + SLAB_H * 0.2, h - SLAB_H * 0.3, h]
        cols = [(222, 222, 222), (176, 180, 196), (255, 255, 255)]
    else:
        ys = [-h, h]
        cols = [(215, 215, 215)]
    ring = [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]
    verts = [(x, y, z) for y in ys for x, z in ring]
    faces, colors = [], []
    for b in range(len(ys) - 1):
        for i in range(4):
            j = (i + 1) % 4
            faces.append((b * 4 + i, b * 4 + j, (b + 1) * 4 + j, (b + 1) * 4 + i))
            colors.append(cols[b])
    top = (len(ys) - 1) * 4
    faces.append((top, top + 1, top + 2, top + 3))
    colors.append((255, 255, 255))
    return T.Mesh(verts, faces, colors)


def _plate_mesh() -> T.Mesh:
    """The floating plaza the tower stands on: a checkered top and dark sides."""
    size = 14.0
    tiles = T.grid_plane(size, size, 4, 4, (46, 56, 100), (38, 46, 86))
    h = 1.8
    s = size / 2
    sides = T.Mesh(
        [(-s, 0, -s), (s, 0, -s), (s, 0, s), (-s, 0, s), (-s, -h, -s), (s, -h, -s), (s, -h, s), (-s, -h, s)],
        [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
        [(26, 30, 58)] * 4,
    )
    return T.merge(tiles, sides)


class Floor:
    """One placed slab. ``c``/``s`` are (x, z) centre and size so the drop code can work per axis. ``info`` says how it came to be:
    its kind of landing, and the slab it was cut from (``at`` and ``of``: its centre and size)."""

    __slots__ = ("c", "s", "idx", "drop", "vy", "landed", "t", "flash", "info")

    def __init__(self, c, s, idx, drop=0.0, info=None):
        self.c = c
        self.s = s
        self.idx = idx
        self.drop = drop
        self.vy = 0.0
        self.landed = drop <= 0
        self.t = 9.0          # seconds since landing (drives the squash)
        self.flash = 0.0
        self.info = info or {}


class Piece:
    """A sliced-off chunk tumbling away. ``off``: how far its middle was from the middle of the slab, and ``cut``: whether it was
    sliced at all (a slab that missed falls whole)."""

    __slots__ = ("p", "s", "v", "axis", "side", "ang", "angv", "age", "idx", "off", "cut")

    def __init__(self, p, s, v, axis, side, idx, off=(0.0, 0.0), cut=True):
        self.p = list(p)
        self.s = s
        self.v = list(v)
        self.axis = axis
        self.side = side
        self.ang = 0.0
        self.angv = side * random.uniform(2.0, 3.2)
        self.age = 0.0
        self.idx = idx
        self.off = off
        self.cut = cut


class SkylineStack(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.zen = mode == "Zen"
        self.started = False
        self.floors: list[Floor] = [Floor([0.0, 0.0], [START_SIZE, START_SIZE], 0)]
        self.pieces: list[Piece] = []
        self.ripples: list[list] = []
        self.combo = 0
        self.best_combo = 0
        self.perfects = 0
        self.lock = 0.0
        self.pull = False
        self.pull_t = 0.0                   # seconds since the camera began to step back
        self.finished = False
        self.view = None                    # the engine window's 3D scene (view3d)
        self.hint_t = 0.0
        self.combo_pop = 0.0
        self.slab: dict = {}
        self.sides = random.Random(random.random())     # which side each slab comes in from: the same for all who play the same day

        # meshes are built once
        self.m_bands = _slab_mesh(True)
        self.m_plain = _slab_mesh(False)
        self.m_plate = _plate_mesh()
        self.m_plane = T.plane(1, 1, (255, 255, 255))
        self.r3d = T.Renderer(ambient=0.62, diffuse=0.5, light=(0.3, -0.85, 0.5), fog=(theme.BG, 30, 120))

        # camera state
        self.cam = T.Camera((10, 10, -10), fov=30)
        self.cam_ty = 2.2
        self.cam_cx = 0.0
        self.cam_cz = 0.0
        self.cam_dist = 19.0
        self.cam_pitch = -0.56
        self.kick = 0.0
        self.alt = 0.0
        self.fog_col = sky_at(0)

        rnd = random.Random(5)
        self.stars = [(rnd.random() * WIDTH, rnd.random() * HEIGHT, rnd.random() * 6.28, rnd.choice((1, 1, 2)))
                      for _ in range(70)]
        self.wisps = [(rnd.uniform(2, 52), rnd.uniform(0, WIDTH), rnd.randint(110, 190), rnd.random()) for _ in range(5)]

        self._spawn_slab()
        self._frame_camera(1.0)
        host = getattr(app, "engine", None)
        if host is not None:
            from .view3d import TowerView

            self.native = True
            self.view = TowerView(host, self)
            self.particles.limit = 0        # dust, splinters and sparks are in the 3D scene instead
        self.audio.define("ss_thud", wave="sine", freq=190, freq_end=62, duration=0.2, attack=0.001, decay=0.12,
                          sustain=0.0, release=0.05, volume=0.55)
        self.audio.define("ss_swish", wave="noise", freq=2200, freq_end=900, duration=0.1, attack=0.01, decay=0.06,
                          sustain=0.0, release=0.03, volume=0.13, lowpass=0.3)
        self.audio.define("ss_tumble", wave="noise", freq=500, freq_end=140, duration=0.45, attack=0.01, decay=0.3,
                          sustain=0.0, release=0.1, volume=0.2, lowpass=0.12)
        self.audio.warm("ss_thud", "ss_swish", "ss_tumble", "slice", "lose", "clear")
        if self.view is None:
            draw.glow_surface(150, GOLD, 0.8)

    # ------------------------------------------------------------------ the engine window
    def draw_gpu(self, gfx) -> None:
        """The engine window: the tower, its world and the HUD (``view3d``)."""
        self.view.draw(gfx)

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

    def _tell(self, kind: str, **kw) -> bool:
        """Let the engine window's scene react to a moment; False in the classic window, which shows its own."""
        if self.view is None:
            return False
        self.view.event(kind, **kw)
        return True

    # ------------------------------------------------------------------ helpers
    @property
    def top(self) -> Floor:
        return self.floors[-1]

    def _omega(self) -> float:
        return rules.omega(len(self.floors) - 1, self.zen)

    def _spawn_slab(self):
        top = self.top
        axis = rules.axis_of(len(self.floors) - 1)
        direction = self.sides.choice((-1, 1))
        self.slab = dict(axis=axis, phase=direction * (math.pi / 2 - 0.55), size=list(top.s), spawn=0.0,
                         pos=top.c[axis], idx=len(self.floors))
        self._place_slab()

    def _place_slab(self):
        s = self.slab
        s["pos"] = rules.swing(self.top.c[s["axis"]], s["phase"])

    def _screen(self, x, y, z):
        """Where a point is in the classic window (None in the engine window: its effects are 3D)."""
        if self.view is not None:
            return None
        p = self.r3d.project((x, y, z))
        return None if p is None else (p[0], p[1])

    # ------------------------------------------------------------------ actions
    def _drop(self):
        s = self.slab
        top = self.top
        a = s["axis"]
        idx = len(self.floors)
        drop_h = HOVER + (1.0 - clamp(s["spawn"])) ** 2 * 3.0
        d = rules.drop(top.c, top.s, a, s["pos"], self.combo, self.zen)
        at = list(top.c)
        at[a] = s["pos"]
        info = {"kind": d.kind, "grew": d.grew, "piece": d.share, "at": tuple(at), "of": tuple(s["size"]), "drop": drop_h, "side": d.side, "axis": a}
        if d.kind == "perfect":
            self.combo += 1
            self.perfects += 1
            self.best_combo = max(self.best_combo, self.combo)
            if not self.zen and self.combo >= 5:
                self.unlock("perfect_five")
        else:
            self.combo = 0
        self.combo_pop = 1.0
        self.lock = 0.2
        self.started = True
        self.audio.play("ss_swish", pitch=1.0 + 0.02 * min(len(self.floors), 20))

        if d.piece_at is not None:
            ps = list(top.s)
            ps[a] = d.piece
            pc = list(top.c)
            pc[a] = d.piece_at
            y = idx * SLAB_H + SLAB_H / 2 + drop_h
            pv = [0.0, 0.0, 0.0]
            pv[2 * a] = d.side * random.uniform(1.0, 1.7)   # a == 0 -> x velocity, a == 1 -> z velocity
            if self.view is not None:
                pv[2 * a] = d.side * max(abs(pv[2 * a]), self._clear(a, d.side, idx))
            self.pieces.append(Piece((pc[0], y, pc[1]), ps, pv, a, d.side, idx, (pc[0] - at[0], pc[1] - at[1]), d.kind != "miss"))
        self._tell("drop", drop=d, at=tuple(at), size=tuple(s["size"]), y=idx * SLAB_H + drop_h, floor=idx)

        if info["kind"] == "miss":
            if self.zen:
                if self.view is None and not any(f[2] == "Missed, try again" for f in self.floaters.items):
                    self.floaters.add(WIDTH / 2, HEIGHT * 0.26, "Missed, try again", theme.AMBER, 18, 1.2, 24)
                self.audio.play("ss_tumble", 0.8)
                self._spawn_slab()
            else:
                self._end_run()
            return

        f = Floor(d.centre, d.size, idx, drop_h, info)
        self.floors.append(f)
        self._spawn_slab()

    def _clear(self, axis: int, side: int, idx: int) -> float:
        """How fast a piece has to go sideways so that it falls past the floors under it that stand out further."""
        edge = lambda f: side * f.c[axis] + f.s[axis] / 2  # noqa: E731
        out, fast = edge(self.top), 0.0
        for f in self.floors[-14:-1]:
            fall = (idx - f.idx - 1) * SLAB_H + HOVER
            fast = max(fast, (edge(f) - out) / math.sqrt(2 * fall / (GRAVITY * SLOW_FALL)))
        return min(4.5, fast * 1.15)

    def _land(self, f: Floor):
        f.landed = True
        f.drop = 0.0
        f.t = 0.0
        info = f.info
        self.score = f.idx
        self._tell("land", floor=f, chain=self.combo)
        w, d = f.s
        y_top = (f.idx + 1) * SLAB_H
        col = floor_color(f.idx)
        pop = self._screen(f.c[0], y_top, f.c[1])
        if not self.zen:
            if f.idx >= 15:
                self.unlock("stack_15")
            if f.idx >= 35:
                self.unlock("stack_35")
        if info.get("kind") == "perfect":
            self.unlock("first_perfect")
            f.flash = 1.0
            self.ripples.append([0.0, f.c[0], f.c[1], w, d, y_top, 0.0])
            if self.combo >= 3:
                self.ripples.append([0.0, f.c[0], f.c[1], w, d, y_top, 0.12])
            scale = [0, 2, 4, 7, 9, 12, 14, 16, 19, 21]
            step = scale[min(self.combo - 1, len(scale) - 1)]
            self.audio.note(72 + step, duration=0.7, wave="bell", volume=0.42)
            self.audio.play("ss_thud", 0.45, pitch=1.25)
            self.shake.add(0.04)
            self.kick = -0.05
            if pop:
                txt = "Perfect" if self.combo < 2 else f"Perfect x{self.combo}"
                self.floaters.add(pop[0], pop[1] - 46, txt, GOLD, 20 + min(self.combo, 8) * 2, 1.0, 46)
                self.particles.emit(pop[0], pop[1], 8 + min(self.combo, 8), GOLD, speed=(120, 380),
                                    angle=(200, 340), life=(0.4, 0.9), size=(2, 4.5), gravity=420, drag=2.0,
                                    kind="spark", glow=False, spread=40)
            if info.get("grew"):
                self.audio.play("powerup", 0.45, pitch=1.2)
                if pop:
                    self.floaters.add(pop[0], pop[1] - 18, "Slab grown", theme.CYAN, 16, 1.1, 30)
        else:
            frac = info.get("piece", 0.0)
            self.audio.play("ss_thud", 0.8 + 0.4 * frac, pitch=0.95 + 0.1 * random.random())
            self.audio.play("slice", 0.35, pitch=0.9, cooldown=0.05)
            self.shake.add(0.07 + 0.2 * frac)
            self.kick = -0.1 - 0.12 * frac
            if pop:
                self.particles.emit(pop[0], pop[1] + 8, 6 + int(8 * frac), theme.mix(col, theme.WHITE, 0.4),
                                    speed=(60, 220), angle=(180, 360), life=(0.3, 0.7), size=(2, 4), gravity=380,
                                    drag=2.5, kind="square", spread=60)
        if f.idx % 10 == 0 and f.idx > 0:
            self.audio.play("clear", 0.6)
            if pop:
                self.floaters.add(WIDTH / 2, HEIGHT * 0.38, f"Floor {f.idx}", theme.WHITE, 26, 1.5, 24)
                self.particles.burst(pop[0], pop[1], col, 16, 1.0, colors=[col, GOLD, theme.WHITE])
        if self.zen and f.idx >= ZEN_FLOORS:
            self.unlock("zen_summit")
            self._finish(won=True)

    def _stats(self):
        return [("Floors", self.score), ("Perfect drops", self.perfects), ("Best chain", self.best_combo),
                ("Time", f"{int(self.play_time)}s")]

    def _end_run(self):
        self.pull = True
        self._tell("end", won=False)
        self.shake.add(0.4)
        self.hitstop(0.05)
        self.flash.trigger(theme.RED, 0.18)
        self.audio.play("lose", 0.7)
        self.audio.play("ss_tumble", 0.9)
        self.game_over(stats=self._stats(), delay=2.5)

    def _finish(self, won=True):
        if self.finished:
            return
        self.finished = True
        self.pull = True
        self._tell("end", won=True)
        self.audio.play("win", 0.8)
        self.flash.trigger(GOLD, 0.25)
        self.game_over(self.score, won=True, title="Skyline complete", subtitle="You topped out at floor 50",
                       stats=self._stats(), delay=2.6)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.view is not None and not self.view.loaded:
            self.play_time = 0.0
            return                          # the city is still being built: the first floor waits until it shows
        if self.frozen:
            return
        self.lock = max(0.0, self.lock - dt)
        self.combo_pop = damp(self.combo_pop, 0.0, 6, dt)
        if self.started:
            self.hint_t += dt
        tapped = self.input.tap()
        if not self.over:
            s = self.slab
            s["phase"] += self._omega() * dt
            s["spawn"] = min(1.0, s["spawn"] + dt / 0.38)
            self._place_slab()
            if tapped and self.lock <= 0:
                self._drop()
        self._update_floors(dt)
        self._update_pieces(dt)
        self._update_camera(dt)

    def _update_floors(self, dt):
        for f in self.floors[-4:]:
            if not f.landed:
                f.vy += GRAVITY * dt
                f.drop -= f.vy * dt
                if f.drop <= 0:
                    self._land(f)
            else:
                f.t += dt
                f.flash = max(0.0, f.flash - dt * 3.0)
        rip = self.ripples
        for r in rip:
            r[0] += dt
        self.ripples = [r for r in rip if r[0] < 0.95]

    def _update_pieces(self, dt):
        keep = []
        pull, life = (PIECE_FALL, PIECE_LIFE) if self.view is None else (SLOW_FALL, SLOW_LIFE)
        ground = self.view is None or self.view.grounded         # high up, the square is far below the foot of the tower
        for p in self.pieces:
            p.age += dt
            p.v[1] -= GRAVITY * pull * dt
            p.p[0] += p.v[0] * dt
            p.p[1] += p.v[1] * dt
            p.p[2] += p.v[2] * dt
            p.ang += p.angv * dt
            # pieces that land on the plaza stop there (with a little dust); the rest fall out of sight
            if ground and p.p[1] < 0.35 and abs(p.p[0]) < SQUARE and abs(p.p[2]) < SQUARE:
                self._piece_lands(p)
                continue
            if p.age < life:
                keep.append(p)
        self.pieces = keep

    def _piece_lands(self, p: Piece):
        if self.cam_ty > 9:
            return          # the plaza is off screen by now
        self._tell("crash", piece=p)
        sp = self._screen(p.p[0], 0.1, p.p[2])
        if sp:
            self.particles.emit(sp[0], sp[1], 8, theme.mix(floor_color(p.idx), theme.WHITE, 0.3), speed=(40, 160),
                                angle=(190, 350), life=(0.25, 0.55), size=(2, 4), gravity=300, drag=3.0, kind="square")
        self.audio.play("ss_thud", 0.25, pitch=1.4, cooldown=0.1)

    def _frame_camera(self, k):
        """Aim at the tower top (or the whole tower after the run ends); ``k`` = 1 snaps instantly."""
        top_y = len(self.floors) * SLAB_H
        if self.pull:
            ty = top_y * 0.5 + 1.2
            dist = 14.0 + top_y * 2.0
            pitch = -0.46
            cx, cz = 0.0, 0.0
        else:
            ty = top_y + 1.25
            dist = 19.0
            pitch = -0.56
            cx, cz = self.top.c[0] * 0.55, self.top.c[1] * 0.55
        self.cam_ty = lerp(self.cam_ty, ty, k)
        self.cam_dist = lerp(self.cam_dist, dist, k)
        self.cam_pitch = lerp(self.cam_pitch, pitch, k)
        self.cam_cx = lerp(self.cam_cx, cx, k)
        self.cam_cz = lerp(self.cam_cz, cz, k)

    def _update_camera(self, dt):
        rate = 1.5 if self.pull else 3.0
        self._frame_camera(1 - math.exp(-rate * dt))
        self.kick = damp(self.kick, 0.0, 7, dt)
        sway = 0.0 if self.reduced_motion else math.sin(self.time * 0.35) * 0.05
        if self.pull:
            self.pull_t += dt
        yaw = -math.pi / 4 + sway + (0.0 if self.reduced_motion else self.pull_t * 0.05)
        cam = self.cam
        cam.yaw = yaw
        cam.pitch = self.cam_pitch
        fwd = T.forward(yaw, self.cam_pitch)
        tgt = (self.cam_cx, self.cam_ty + self.kick, self.cam_cz)
        cam.pos = (tgt[0] - fwd[0] * self.cam_dist, tgt[1] - fwd[1] * self.cam_dist, tgt[2] - fwd[2] * self.cam_dist)
        self.alt = damp(self.alt, self.cam_ty / SLAB_H, 5, dt) if not self.pull else self.alt
        # keep projections valid for particle/HUD anchoring between draws
        r = self.r3d
        r.fog = (self.fog_col, self.cam_dist + 10, self.cam_dist + 110)
        r.far = self.cam_dist + 110
        r.begin(cam)

    # ------------------------------------------------------------------ drawing
    def _draw_sky(self, surf):
        alt = self.alt
        step = 20
        fill = surf.fill
        for y in range(0, HEIGHT, step):
            a = alt + (0.5 - (y + step / 2) / HEIGHT) * SKY_SPAN
            fill(sky_at(a), (0, y, WIDTH, step))
        self.fog_col = sky_at(alt - SKY_SPAN * 0.5)
        star_k = clamp((alt - 14) / 16)
        if star_k > 0.02:
            t = self.time
            for x, y0, ph, sz in self.stars:
                y = (y0 + alt * 3.0) % HEIGHT
                v = int((120 + 120 * math.sin(t * 1.7 + ph)) * star_k) if not self.reduced_motion else int(170 * star_k)
                surf.fill((v, v, min(255, v + 30)), (x, y, sz, sz))
        glow = draw.glow
        for a, x, r, ph in self.wisps:
            y = HEIGHT / 2 + (alt - a) * FLOOR_PX * 0.5
            if -r < y < HEIGHT + r:
                glow(surf, ((x + self.time * 5 * (0.5 + ph)) % (WIDTH + 200) - 100, y), r,
                     theme.mix(sky_at(a), (190, 170, 240), 0.5), 0.2)

    def _add_floor(self, r, f: Floor, bands: bool, bias_layer=2):
        col = floor_color(f.idx)
        w, d = f.s
        ys = 1.0
        ws = 1.0
        if f.landed and f.t < 0.7:
            sq = math.exp(-9 * f.t) * math.cos(24 * f.t)
            ys = 1 - 0.3 * sq
            ws = 1 + 0.07 * sq
        yc = f.idx * SLAB_H + 0.5 * SLAB_H * ys + f.drop
        mesh = self.m_bands if bands else self.m_plain
        if f.flash > 0.02:
            r.add(mesh, pos=(f.c[0], yc, f.c[1]), size=(w * ws, ys, d * ws), layer=bias_layer, depth_bias=-100.0 * f.idx,
                  color=lerp_color(col, (255, 255, 255), f.flash), emissive=f.flash > 0.5)
        else:
            r.add(mesh, pos=(f.c[0], yc, f.c[1]), size=(w * ws, ys, d * ws), layer=bias_layer, depth_bias=-100.0 * f.idx,
                  tint=col)

    def _flash_glow(self, surf, x, y, k):
        base = draw.glow_surface(150, GOLD, 0.8)
        g = base.copy()
        v = int(255 * clamp(k))
        g.fill((v, v, v), special_flags=pygame.BLEND_MULT)
        surf.blit(g, (x - 150, y - 150), special_flags=pygame.BLEND_ADD)

    def draw(self, surf):
        ox, oy = self.shake.offset
        self._draw_sky(surf)
        r = self.r3d
        r.begin(self.cam)
        top = self.top
        n = len(self.floors)
        # the plaza only matters while the camera is low; skip it (and its shadow) when it is off screen
        far_corner = r.project((-7.0, 0.0, 7.0))
        if far_corner is not None and far_corner[1] < HEIGHT + 80:
            r.add(self.m_plate, layer=0)
            r.add_shadow((0.2, 0.01, 0.1), START_SIZE * 0.8, alpha=70, segments=14)
        # tower
        lo = 0 if self.pull else max(0, int((self.cam_ty - self.cam_dist * 0.55) / SLAB_H) - 1)
        for f in self.floors[lo:]:
            self._add_floor(r, f, bands=(n - f.idx) <= 8 or self.pull and (n - f.idx) <= 14)
        # contact shadow on the tower top where the sliding slab will overlap
        if not self.over:
            s = self.slab
            a = s["axis"]
            sc = [top.c[0], top.c[1]]
            sc[a] = s["pos"]
            x0 = max(sc[0] - s["size"][0] / 2, top.c[0] - top.s[0] / 2)
            x1 = min(sc[0] + s["size"][0] / 2, top.c[0] + top.s[0] / 2)
            z0 = max(sc[1] - s["size"][1] / 2, top.c[1] - top.s[1] / 2)
            z1 = min(sc[1] + s["size"][1] / 2, top.c[1] + top.s[1] / 2)
            if x1 - x0 > 0.05 and z1 - z0 > 0.05:
                tc = floor_color(top.idx)
                r.add(self.m_plane, pos=((x0 + x1) / 2, (top.idx + 1) * SLAB_H + top.drop + 0.004, (z0 + z1) / 2),
                      size=(x1 - x0, 1, z1 - z0), tint=(tc[0] * 5 // 12, tc[1] * 5 // 12, tc[2] * 5 // 12), layer=2,
                      depth_bias=-100.0 * top.idx - 1)
            idx = s["idx"]
            y = idx * SLAB_H + SLAB_H / 2 + HOVER + (1.0 - clamp(s["spawn"])) ** 2 * 3.0
            r.add(self.m_bands, pos=(sc[0], y, sc[1]), size=(s["size"][0], 1, s["size"][1]), tint=floor_color(idx),
                  layer=3)
        # sliced pieces, split by whether they are in front of or behind the tower
        fh = (math.sin(self.cam.yaw), math.cos(self.cam.yaw))
        for p in self.pieces:
            fade = 1.0 - clamp((p.age - 0.45) / 1.0)
            k = 0.3 + 0.7 * fade
            col = floor_color(p.idx)
            tint = (int(col[0] * k), int(col[1] * k), int(col[2] * k))
            sh = 1.0 if fade > 0.3 else 0.4 + 2.0 * fade
            rot = (0.0, 0.0, -p.side * p.ang) if p.axis == 0 else (0.0, -p.side * p.ang, 0.0)
            behind = (p.p[0] - top.c[0]) * fh[0] + (p.p[2] - top.c[1]) * fh[1] > 0
            r.add(self.m_bands, pos=tuple(p.p), rot=rot, size=(p.s[0] * sh, sh, p.s[1] * sh), tint=tint,
                  layer=1 if behind else 3)
        # ripples travelling outwards from a perfect landing
        for age, cx, cz, w, d, y, delay in self.ripples:
            a = age - delay
            if a <= 0:
                continue
            k = clamp(a / 0.7)
            e = 0.2 + 2.8 * (1 - (1 - k) ** 2)
            col = lerp_color((255, 246, 200), self.fog_col, k)
            hw, hd = w / 2 + e, d / 2 + e
            pts = [(cx - hw, y + 0.02, cz - hd), (cx + hw, y + 0.02, cz - hd), (cx + hw, y + 0.02, cz + hd),
                   (cx - hw, y + 0.02, cz + hd)]
            for i in range(4):
                r.add_line(pts[i], pts[(i + 1) % 4], col, 4 - 3 * k, layer=3, fog=False)
        flash_f = max((f.flash for f in self.floors[-2:]), default=0.0)
        if flash_f > 0.05:
            tf = self.floors[-1]
            r.add_sprite((tf.c[0], (tf.idx + 1) * SLAB_H, tf.c[1]),
                         lambda s, x, y, ppu, depth, k=flash_f: self._flash_glow(s, x, y, k), layer=3)
        r.flush(surf, offset=(ox, oy))
        self.draw_fx(surf)
        self._draw_hud(surf)

    def _draw_hud(self, surf):
        self.draw_score(surf, self.score, size=56, label="floors")
        self.draw_best(surf)
        if self.combo >= 2:
            # the banner is cached per text, so only a coarse pop size is used
            size = 16 + 3 * round(self.combo_pop * 2) / 2
            hud.banner(surf, f"Perfect chain x{self.combo}", (WIDTH // 2, 138), size=int(size), color=GOLD)
        if self.zen:
            box = pygame.Rect(32, 28, 168, 64)
            hud.tile(surf, box)
            draw_vtext(surf, "Zen", (box.x + 16, box.y + 18), 13, theme.TEXT, weight=1.15, anchor="midleft")
            draw_vtext(surf, f"{self.score} / {ZEN_FLOORS}", (box.right - 16, box.y + 18), 12, theme.TEXT_DIM,
                       anchor="midright", weight=1.05)
            hud.bar(surf, (box.x + 16, box.y + 40, box.w - 32, 6), clamp(self.score / ZEN_FLOORS),
                    color=floor_color(self.score))
        else:
            box = pygame.Rect(32, 28, 112, 36)
            hud.tile(surf, box)
            draw_vtext(surf, "Classic", box.center, 13, theme.TEXT, anchor="center", weight=1.15)
        if not self.started:
            self.draw_prompt(surf, "Tap or press Space to drop the slab")
            draw_text(surf, "Line it up: whatever hangs over gets sliced off", (WIDTH // 2, HEIGHT - 66), 15,
                      theme.TEXT_DIM, anchor="center")
        elif self.score < 3 and not self.over:
            draw_text(surf, "Land dead centre for perfect chains", (WIDTH // 2, HEIGHT - 50), 15, theme.TEXT_DIM,
                      anchor="center", alpha=int(255 * clamp(1.5 - self.hint_t / 3)))

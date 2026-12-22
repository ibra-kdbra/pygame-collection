"""Hyperdrive gameplay: steer a ship down an endless neon grid and dodge, graze and collect."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp, lerp
from ...gfx import draw, theme
from ...gfx import three as T
from ...gfx.text import draw_text, draw_vtext, measure
from ...ui import hud
from ..base import GameScene
from .scenery import PALETTES, Scenery, mix_palette

LANE = 6.2             # ship x limit
WALL = 9.8             # walls reach this far so they seal the lane
SPAWN = 100.0          # obstacles appear this far ahead (the fog hides the pop-in)
MAXV = 13.0            # lateral top speed
SHIP_HX = 0.58
SHIP_HZ = 0.8
NEAR_GAP = 0.9
SECTOR_TIME = 30.0
SECTOR_NAMES = ["Launch", "Corridors", "Zig-zag walls", "Slalom", "Moving gates", "Hyperspace"]
SECTOR_WORLDS = ("Neon Dusk", "Emerald Void", "Solar Flare", "Ice Storm", "Violet Abyss")   # the worlds, in turn
SECTOR_NEW = {1: "corridor", 2: "zigzag", 3: "slalom", 4: "gate"}
HALF = {"cube": 0.9, "pyramid": 0.95, "pillar": 0.65}
WHITE = (255, 255, 255)
GLOW_LEVELS = (10, 16, 24, 36, 54, 80, 118, 170)   # few radii keep the glow-surface cache small


# --------------------------------------------------------------------------- meshes (built once)

def _glow_mesh(mesh: T.Mesh) -> T.Mesh:
    return T.Mesh(mesh.verts, mesh.faces, mesh.colors, orient=None, emissive=[True] * len(mesh.faces))


def _build_ship():
    hull_c = (226, 232, 248)
    body = T.extrude([(0, 1.55), (0.3, 0.55), (0.42, -0.55), (0.24, -0.98), (-0.24, -0.98), (-0.42, -0.55),
                      (-0.3, 0.55)], 0.3, hull_c, top=(252, 253, 255), side=(190, 198, 222))
    nose = T.pyramid(0.5, 0.32, (210, 218, 240), sides=4).transformed(pos=(0, 0.3, -0.6), size=(1, 1, 2.6))
    hull = T.merge(body, nose)
    wr = T.extrude([(0.3, 0.5), (1.5, -0.9), (1.3, -1.1), (0.3, -0.72)], 0.09, (255, 255, 255), top=(255, 255, 255),
                   side=(215, 215, 215)).transformed(pos=(0, 0.06, 0))
    wl = T.extrude([(-0.3, 0.5), (-1.5, -0.9), (-1.3, -1.1), (-0.3, -0.72)], 0.09, (255, 255, 255),
                   top=(255, 255, 255), side=(215, 215, 215)).transformed(pos=(0, 0.06, 0))
    fin_r = T.box(0.06, 0.55, 0.5, (255, 255, 255)).transformed(pos=(0.38, 0.5, -0.85), rot=(0, 0, -0.22))
    fin_l = T.box(0.06, 0.55, 0.5, (255, 255, 255)).transformed(pos=(-0.38, 0.5, -0.85), rot=(0, 0, 0.22))
    trim = T.merge(wr, wl, fin_r, fin_l)
    cockpit = T.sphere(0.3, (130, 235, 255), detail=0).transformed(pos=(0, 0.36, 0.1), size=(0.8, 0.62, 1.7))
    eng = [T.prism(0.15, 0.5, (190, 240, 255), sides=6).transformed(pos=(sx * 0.26, 0.17, -0.98), rot=(0, math.pi / 2, 0))
           for sx in (-1, 1)]
    glow = _glow_mesh(T.merge(cockpit, *eng))
    return hull, trim, glow


def _build_pillar():
    body = T.box(1, 1, 1, (150, 156, 180), top=(210, 214, 232))
    band = _glow_mesh(T.box(1.12, 0.05, 1.12, (255, 255, 255)).transformed(pos=(0, 0.44, 0)))
    return T.merge(body, band)


def _build_pylon():
    body = T.box(0.5, 3.2, 0.5, (70, 76, 104)).transformed(pos=(0, 1.6, 0))
    cap = _glow_mesh(T.box(0.8, 0.28, 0.8, (255, 255, 255)).transformed(pos=(0, 3.3, 0)))
    return T.merge(body, cap)


def draw_number(surf, text, center, size, color=theme.TEXT, weight=1.0, shadow=False):
    """Draw changing digits one glyph at a time so every glyph is rendered (and cached) only once."""
    advs = [measure(ch, size, weight) for ch in text]
    x = center[0] - sum(advs) / 2
    for ch, adv in zip(text, advs, strict=True):
        draw_vtext(surf, ch, (x + adv / 2, center[1]), size, color, anchor="center", weight=weight, shadow=shadow)
        x += adv


class Obs:
    """One hazard. ``d`` is its absolute distance along the track; z relative to the ship is ``d - dist``."""

    __slots__ = ("kind", "x", "d", "hx", "hz", "h", "ci", "grp", "done", "gate", "side")

    def __init__(self, kind, x, d, hx, hz, h, ci, grp, gate=None, side=0):
        self.kind = kind
        self.x = x
        self.d = d
        self.hx = hx
        self.hz = hz
        self.h = h
        self.ci = ci
        self.grp = grp
        self.done = False
        self.gate = gate
        self.side = side


class Hyperdrive(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.insane = mode == "Insane"
        self.started = False
        self.dead = False
        self.x = 0.0
        self.vx = 0.0
        self.bank = 0.0
        self.ctrl = "key"
        self.mouse_travel = 0.0
        self.dist = 0.0
        self.v = 13.0
        self.run_time = 0.0
        self.bonus = 0
        self.orbs_got = 0
        self.near_total = 0
        self.near_chain = 0
        self.near_timer = 0.0
        self.best_chain = 0
        self.gates_from = None            # when the first moving gate came
        self.aim_x = 0.0                  # where the mouse is steering the ship to
        self.last_near_grp = -1
        self.orb_chain = 0
        self.orb_timer = 0.0
        self.boost = 0.0
        self.boost_k = 0.0
        self.sector = 0
        self.pal_from = 0
        self.pal_to = 0
        self.pal_mix = 1.0
        self.pal = PALETTES[0]
        self.banner = 0.0
        self.force = None
        self.next_row = 0.0
        self.last_end = 0.0
        self.safe_x = 0.0
        self.grp_id = 0
        self.rows = 0
        self.obs: list[Obs] = []
        self.orbs: list[list] = []        # [x, d, spin, taken]
        self.shards: list[list] = []
        self.shock = 0.0
        self.fov = 64.0
        self.hud_score = 0
        self.hud_speed = 0
        self.hud_t = 0.0

        hull, trim, glow = _build_ship()
        self.m_hull, self.m_trim, self.m_glow = hull, trim, glow
        self.m_cube = T.box(1, 1, 1, (232, 234, 244), top=(255, 255, 255))
        self.m_pyr = T.pyramid(1, 1, (232, 234, 244))
        self.m_pillar = _build_pillar()
        self.m_pylon = _build_pylon()
        self.m_orb = _glow_mesh(T.sphere(0.5, (255, 255, 255), detail=0))
        self.m_shard = T.box(0.3, 0.12, 0.38, (235, 238, 250))
        self.r3d = T.Renderer(ambient=0.5, diffuse=0.6, light=(-0.3, -1.0, 0.6), fog=(theme.BG, 32, SPAWN + 5), near=0.3)
        self.cam = T.Camera((0, 2.7, -7.2), fov=64)
        host = getattr(app, "engine", None)
        self.scenery = Scenery() if host is None else None
        self.view = None                                    # the engine window's 3D world (view3d)
        self.view_size = (WIDTH, HEIGHT)                    # pointer coordinates: the classic frame or UI pixels
        rnd = random.Random(3)
        self.streaks = [[rnd.uniform(-17, 17), rnd.uniform(0.3, 7.5), rnd.uniform(-6, 95)] for _ in range(30)]

        self.audio.define("hd_boost", wave="saw", freq=240, freq_end=1100, duration=0.45, attack=0.02, decay=0.2,
                          sustain=0.3, release=0.15, volume=0.2, lowpass=0.5)
        self.audio.define("hd_near", wave="noise", freq=1400, freq_end=4200, duration=0.22, attack=0.03, decay=0.1,
                          sustain=0.1, release=0.1, volume=0.3, lowpass=0.3)
        self.audio.define("hd_sector", wave="square", freq=330, duration=0.7, attack=0.004, decay=0.15, sustain=0.5,
                          release=0.3, volume=0.2, duty=0.25, arp=((0.1, 1.25), (0.2, 1.5), (0.3, 2.0), (0.42, 1.5)))
        self.audio.define("hd_warp", wave="noise", freq=260, freq_end=2600, duration=1.5, attack=1.05, decay=0.15,
                          sustain=0.5, release=0.3, volume=0.3, lowpass=0.45)
        draw.glow_surface(170, WHITE, 0.9)
        self.audio.warm("hd_boost", "hd_near", "hd_sector", "hd_warp", "pickup", "explode", "boom", "whoosh", "zap",
                        "charge")
        from . import sound

        self._loops = sound.loops()                         # the drive, the air and the boost, played continuously
        for key, make in self._loops.items():
            self.audio.warm_loop(key, make)
        self.last_pass_grp = -1
        if host is not None:
            from .view3d import HyperView

            self.native = True
            self.toast_corner = True            # trophy notices bottom-left, clear of the score and near misses
            self.view_size = host.gfx.ui_size   # pointer coordinates are in UI pixels from the first frame
            self.view = HyperView(host, self)
            # sparks and bursts happen in the 3D world instead (the 2D particles never draw the game's numbers)
            self.particles.limit = 0

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

    # ------------------------------------------------------------------ difficulty
    def _cruise(self) -> float:
        t = self.run_time
        if self.insane:
            return min(78.0, 27.0 + 0.46 * t)
        return min(52.0, 17.0 + 0.3 * t)

    def _time_gap(self) -> float:
        t = self.run_time
        if self.insane:
            return max(0.42, 1.0 - 0.01 * t)
        return max(0.7, 1.7 - 0.0105 * t)

    @property
    def level(self) -> int:
        return self.sector + (2 if self.insane else 0)

    # ------------------------------------------------------------------ spawning
    def _wall(self, d, centre, gap, h, ci, gate=None):
        """A full-width wall with a gap; returns the two bars."""
        self.grp_id += 1
        out = []
        for side, (x1, x2) in enumerate(((-WALL, centre - gap / 2), (centre + gap / 2, WALL))):
            if x2 - x1 > 0.15:
                out.append(Obs("bar", (x1 + x2) / 2, d, (x2 - x1) / 2, 0.8, h, ci, self.grp_id, gate, side))
        self.obs.extend(out)
        return out

    def _pick_safe(self, gap_d):
        reach = MAXV * 0.7 * max(gap_d / max(self.v, 12.0), 0.5)
        lo = max(-LANE + 1.5, self.safe_x - reach)
        hi = min(LANE - 1.5, self.safe_x + reach)
        return random.uniform(lo, hi)

    def _pat_scatter(self, d, gap_d):
        sx = self._pick_safe(gap_d)
        n = 2 if (self.run_time < 18 and not self.insane) else random.choice((2, 3, 3, 4))
        placed: list[tuple[float, float]] = []
        self.grp_id += 1
        for _ in range(n):
            for _try in range(10):
                kind = random.choice(("cube", "pyramid", "pillar"))
                hx = HALF[kind]
                x = random.uniform(-LANE - 0.5, LANE + 0.5)
                if abs(x - sx) < 2.0 + hx:
                    continue
                if any(abs(x - px) < hx + phx + 2.4 for px, phx in placed):
                    continue
                placed.append((x, hx))
                h = {"cube": 1.7, "pyramid": 2.3, "pillar": 5.0}[kind]
                size = 1.7 if kind == "cube" else 1.9 if kind == "pyramid" else 1.3
                self.obs.append(Obs(kind, x, d + random.uniform(0, 7), hx, size / 2, h,
                                    {"cube": 0, "pyramid": 1, "pillar": 2}[kind], self.grp_id))
                break
        self.safe_x = sx
        return sx, 9.0

    def _pat_corridor(self, d, gap_d):
        sx = self._pick_safe(gap_d)
        gw = lerp(5.6, 3.8, clamp(self.run_time / 100))
        self._wall(d, sx, gw, random.choice((1.6, 2.0, 2.4)), random.choice((0, 1)))
        self.safe_x = sx
        return sx, 4.0

    def _pat_zigzag(self, d, gap_d):
        n = 3 + (self.level >= 5)
        step = max(self.v, 16.0) * 0.82
        c = clamp(self._pick_safe(gap_d), -3.3, 3.3)
        entry = c
        gw = lerp(4.6, 3.8, clamp(self.run_time / 100))
        sign = -1 if c > 0 else 1
        last = c
        for i in range(n):
            self._wall(d + i * step, c, gw, 1.7, i % 2)
            last = c
            c = sign * 3.3
            sign = -sign
        self.safe_x = last
        return entry, (n - 1) * step + 4.0

    def _pat_slalom(self, d, gap_d):
        n = 5
        step = max(self.v, 16.0) * 0.88
        free = 1 if self.safe_x >= 0 else -1
        entry = free * 3.6
        for i in range(n):
            self.grp_id += 1
            if free > 0:
                x1, x2 = -WALL, 1.3
            else:
                x1, x2 = -1.3, WALL
            self.obs.append(Obs("bar", (x1 + x2) / 2, d + i * step, (x2 - x1) / 2, 0.8, 2.0, i % 2, self.grp_id,
                                None, 0))
            self.safe_x = free * 3.6
            free = -free
        return entry, (n - 1) * step + 4.0

    def _pat_gate(self, d, gap_d):
        # gates narrow and quicken over two minutes from the first one, so they arrive at their easiest
        if self.gates_from is None:
            self.gates_from = self.run_time
        k = clamp((self.run_time - self.gates_from) / 120)
        gw = lerp(5.4, 4.6, k)
        gate = dict(amp=3.2, sp=lerp(1.7, 2.4, k), ph=random.uniform(0, math.tau), w=gw)
        self._wall(d, 0.0, gw, 2.2, 2, gate)
        self.safe_x = 0.0
        return 0.0, 4.0

    def _spawn_pattern(self):
        d = self.next_row
        gap_d = max(8.0, d - self.last_end)
        lvl = min(self.level, 5)
        if self.force:
            name, self.force = self.force, None
        else:
            pool = ["scatter", "scatter"]
            if lvl >= 1:
                pool += ["corridor", "corridor"]
            if lvl >= 2:
                pool += ["zigzag"]
            if lvl >= 3:
                pool += ["slalom"]
            if lvl >= 4:
                pool += ["gate", "gate"]
            name = random.choice(pool)
        prev_safe = self.safe_x
        entry, span = getattr(self, "_pat_" + name)(d, gap_d)
        # an orb trail along a path that is guaranteed to be flyable from the last row to this one
        if self.rows < 3 or random.random() < 0.4:
            n = 3 if random.random() < 0.7 else 4
            for i in range(1, n + 1):
                k = i / (n + 1)
                s = k * k * (3 - 2 * k)
                self.orbs.append([lerp(prev_safe, entry, s), self.last_end + (d - self.last_end) * (0.18 + 0.64 * k),
                                  random.random() * 6.28, False])
        self.rows += 1
        self.last_end = d + span
        self.next_row = self.last_end + max(self.v, 16.0) * self._time_gap()

    # ------------------------------------------------------------------ flow
    def _begin(self):
        self.started = True
        self.next_row = self.dist + 120.0
        self.last_end = self.dist + 40.0
        self.audio.play("charge", 0.5)
        self.flash.trigger(self.pal["accent"], 0.15)
        self.input.rumble(0.2, 0.3, 140)
        self._fx("launch")

    def _new_sector(self):
        self.sector += 1
        self.pal_from = self.pal_to
        self.pal_to = self.sector % len(PALETTES)
        self.pal_mix = 0.0
        self.banner = 3.2
        self.force = SECTOR_NEW.get(self.sector) if not self.insane else None
        self.audio.play("hd_sector", 0.9)
        self.audio.play("hd_warp", 0.8)                     # a swell that peaks as the worlds swap
        self.input.rumble(0.3, 0.2, 260)
        self.flash.trigger(PALETTES[self.pal_to]["accent"], 0.2)
        self._fx("sector", bonus=150)
        if self.view is None:                               # the engine window's HUD shows it beside the score
            self.floaters.add(WIDTH / 2, HEIGHT * 0.62, "+150", theme.WHITE, 22, 1.2, 30)
        self.bonus += 150
        self.score = int(self.dist * 0.5) + self.bonus      # now, not next frame: a crash this frame keeps it
        if self.insane and self.sector >= 2:
            self.unlock("insane_3")
        elif not self.insane and self.sector >= 4:
            self.unlock("sector_5")

    def _crash(self):
        self.dead = True
        px, py = self._screen(self.x, 0.8, 0.0) or (WIDTH / 2, HEIGHT * 0.7)
        self.hitstop(0.09)
        self.shake.add(0.85)
        self.shockwave(px, py, 1.5)
        self.flash.trigger(WHITE, 0.4)
        self.audio.play("explode")
        self.audio.play("boom", 0.8)
        self.input.rumble(0.8, 1.0, 320)
        self._fx("crash")
        self.particles.burst(px, py, WHITE, 26, 1.3, glow=False,
                             colors=[WHITE, self.pal["accent"], self.pal["orb"], theme.RED])
        self.particles.emit(px, py, 14, self.pal["orb"], speed=(210, 590), life=(0.15, 0.4), size=(1.5, 3),
                            kind="spark", drag=4.0)
        self.shock = 0.01
        cols = [self.pal["accent"], WHITE, (180, 190, 220), self.pal["orb"], theme.RED]
        for _ in range(20):
            ang = random.uniform(0, math.tau)
            sp = random.uniform(4, 13)
            self.shards.append([self.x, 0.8, 0.0, math.cos(ang) * sp, random.uniform(2, 9), math.sin(ang) * sp * 0.8 + 4,
                                random.uniform(0, 6), random.uniform(0, 6), random.uniform(-9, 9),
                                random.uniform(-9, 9), 0.0, random.choice(cols)])
        self.game_over(title="Wrecked", subtitle=f"In sector {self.sector + 1}, {self.sector_name()}.",
                       stats=[("Distance", f"{int(self.dist):,} m"), ("Orbs", self.orbs_got),
                              ("Near misses", self.near_total), ("Best chain", f"×{self.best_chain}"),
                              ("Sector", f"{self.sector + 1} · {self.sector_name()}")], delay=1.7)

    def sector_name(self) -> str:
        """The world the run is in (or heading into, during a change)."""
        return SECTOR_WORLDS[self.pal_to % len(SECTOR_WORLDS)]

    def _fx(self, kind: str, **kw) -> None:
        """Tell the 3D view about a moment worth showing (launch, near miss, wall, orb, sector, crash)."""
        if self.view is not None:
            self.view.fx(kind, **kw)

    def _sounds(self) -> None:
        """The continuous sounds: the drive's layers crossfaded by speed, rushing air, and the boost."""
        from . import sound

        sp = clamp((self.v - 10.0) / 70.0)
        if self.dead:
            level = 0.45 * clamp(self.v / 13.0)              # it dies away with the wreck
        elif self.started:
            level = 0.3 + 0.3 * sp + 0.1 * self.boost_k
        else:
            level = 0.22                                     # idling on the start screen
        pan = clamp(self.x / LANE, -1.0, 1.0) * 0.25
        for i, w in sound.drive_mix(sp):
            key = f"hd_drive{i}"
            self.audio.loop(key, self._loops[key], level * w, pan)
        self.audio.loop("hd_air", self._loops["hd_air"], 0.38 * sp ** 1.5 + 0.12 * self.boost_k)
        self.audio.loop("hd_surge", self._loops["hd_surge"], 0.35 * self.boost_k)

    def _pass_wall(self, o) -> None:
        """Through a wall's gap: a whoosh that is louder and higher the faster the ship goes."""
        k = round(clamp(self.v / 60.0) * 10) / 10            # in steps, so each pitch is made once and reused
        self.audio.play("whoosh", 0.25 + 0.35 * k, pitch=0.9 + 0.3 * k)
        self._fx("wall")

    def _glow(self, surf, x, y, radius, key, strength):
        """Additive glow at a quantised radius, using the palette that is currently dominant."""
        for lv in GLOW_LEVELS:
            if lv >= radius:
                break
        pal = PALETTES[self.pal_to if self.pal_mix > 0.5 else self.pal_from]
        draw.glow(surf, (x, y), lv, pal[key], strength)

    def _screen(self, x, y, z):
        """Where a point of the world (z ahead of the ship) is on the 1280 x 720 frame, for 2D effects."""
        if self.view is not None:
            return self.view.project(x, y, z)
        p = self.r3d.project((x, y, z))
        return None if p is None else (p[0], p[1])

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.frozen:
            self._sounds()                                  # held through the crash's freeze-frame, not cut
            return
        self.pal_mix = min(1.0, self.pal_mix + dt / 2.5)
        self.pal = PALETTES[self.pal_to] if self.pal_mix >= 1 else mix_palette(
            PALETTES[self.pal_from], PALETTES[self.pal_to], self.pal_mix)
        self.banner = max(0.0, self.banner - dt)
        self.near_timer = max(0.0, self.near_timer - dt)
        if self.near_timer <= 0:
            self.near_chain = 0
        self.orb_timer = max(0.0, self.orb_timer - dt)
        if self.orb_timer <= 0:
            self.orb_chain = 0
        self.boost = max(0.0, self.boost - dt)
        self.boost_k = damp(self.boost_k, 1.0 if self.boost > 0 else 0.0, 5, dt)
        if self.shock:
            self.shock += dt

        if not self.dead:
            self._steer(dt)
        # speed: demo cruise before launch, ramping cruise after, boost on top, slow-down after a crash
        if self.dead:
            self.v = damp(self.v, 0.0, 7.0, dt)
        else:
            target = (self._cruise() if self.started else 13.0) * (1 + 0.32 * self.boost_k)
            self.v = damp(self.v, target, 2.2, dt)
        step = self.v * dt
        self.dist += step
        if self.started and not self.dead:
            self.run_time += dt
            self.score = int(self.dist * 0.5) + self.bonus
            if self.run_time >= SECTOR_TIME * (self.sector + 1):
                self._new_sector()
            while self.next_row - self.dist < SPAWN:
                self._spawn_pattern()
        self._update_world(dt, step)
        self._update_shards(dt)
        self._update_camera(dt)
        self._sounds()

    def _steer(self, dt):
        inp = self.input
        ax = inp.axis()[0]
        mouse_dx = abs(inp.mouse_rel[0]) + abs(inp.mouse_rel[1])
        if ax:
            self.ctrl = "key"
        elif inp.mouse_down(1) and inp.last_device == "touch":
            self.ctrl = "touch"
        elif inp.mouse_moved and inp.last_device == "mouse" and mouse_dx > 1:
            self.ctrl = "mouse"
        target_v = 0.0
        if self.ctrl == "key":
            target_v = ax * MAXV
            rate = 11.0
        elif self.ctrl == "touch":
            side = 0.0
            if inp.mouse_down(1):
                mx = inp.mouse_pos[0]
                vw = self.view_size[0]
                dead = 40 * vw / WIDTH
                side = -1.0 if mx < vw / 2 - dead else 1.0 if mx > vw / 2 + dead else 0.0
            target_v = side * MAXV
            rate = 9.0
        else:
            tx = clamp((inp.mouse_pos[0] / self.view_size[0] - 0.5) * 2.0 * 1.15, -1.0, 1.0) * LANE
            self.aim_x = tx
            target_v = clamp((tx - self.x) * 9.0, -MAXV * 1.5, MAXV * 1.5)
            rate = 14.0
        self.vx = damp(self.vx, target_v, rate, dt)
        self.x += self.vx * dt
        if abs(self.x) > LANE:
            self.x = math.copysign(LANE, self.x)
            if self.vx * self.x > 0:
                self.vx = 0.0
        self.bank = damp(self.bank, clamp(self.vx / MAXV, -1.0, 1.0), 9, dt)
        if not self.started:
            self.mouse_travel += mouse_dx * (1 if self.time > 0.5 else 0)
            if (ax or inp.any_pressed() or inp.mouse_down(1) or self.mouse_travel > 120) and self.time > 0.3:
                self._begin()

    def _gate_update(self):
        t = self.run_time
        for o in self.obs:
            g = o.gate
            if g:
                c = g["amp"] * math.sin(g["ph"] + g["sp"] * t)
                if o.side == 0:
                    x1, x2 = -WALL, c - g["w"] / 2
                else:
                    x1, x2 = c + g["w"] / 2, WALL
                o.x = (x1 + x2) / 2
                o.hx = max(0.05, (x2 - x1) / 2)

    def _update_world(self, dt, step):
        dist = self.dist
        self._gate_update()
        for s in self.streaks:
            s[2] -= step * 1.0
            if s[2] < -9:
                s[0] = random.uniform(-17, 17)
                s[1] = random.uniform(0.3, 7.5)
                s[2] = random.uniform(80, 100)
        if self.dead or not self.started:
            self.obs = [o for o in self.obs if o.d - dist > -14]
            return
        sx = self.x
        # obstacles: collision (swept over this frame's travel) and near-miss grading
        for o in self.obs:
            z = o.d - dist
            if z > 60:
                continue
            front = z - o.hz
            dx = abs(o.x - sx)
            if front < SHIP_HZ and z + o.hz + step > -SHIP_HZ and dx < o.hx - 0.08 + SHIP_HX:
                self._crash()
                return
            if not o.done and front <= 0:
                o.done = True
                gap = dx - o.hx - SHIP_HX
                if 0 < gap < NEAR_GAP and o.grp != self.last_near_grp:
                    self.last_near_grp = o.grp
                    self._near_miss(o, 1 if o.x > sx else -1, gap)
                if o.kind == "bar" and o.grp != self.last_pass_grp:
                    self.last_pass_grp = o.grp
                    self._pass_wall(o)
        self.obs = [o for o in self.obs if o.d - dist > -14]
        # orbs
        keep = []
        for orb in self.orbs:
            z = orb[1] - dist
            orb[2] += dt * 3
            if not orb[3] and -1.3 - step < z < 1.3 and abs(orb[0] - sx) < 1.25:
                orb[3] = True
                self._collect(orb)
                continue
            if z > -12 and not orb[3]:
                keep.append(orb)
        self.orbs = keep

    def _near_miss(self, o, side, gap=None):
        close = 0.5 if gap is None else clamp(1.0 - gap / NEAR_GAP)     # 1: a hair's breadth from the block
        self.near_total += 1
        self.near_chain = self.near_chain + 1 if self.near_timer > 0 else 1
        self.near_timer = 2.5
        self.best_chain = max(self.best_chain, self.near_chain)
        self.unlock("close_shave")
        if self.near_chain >= 5:
            self.unlock("near_chain")
        gain = 20 + 10 * min(self.near_chain - 1, 6)
        self.bonus += gain
        self.score = int(self.dist * 0.5) + self.bonus
        self.audio.play("hd_near", 0.7 + 0.3 * close,
                        pitch=1.0 + 0.06 * min(self.near_chain, 8) + 0.1 * round(close * 4) / 4, pan=side * 0.5)
        self.audio.play("zap", 0.3, pitch=1.3)
        self.shake.add(0.06)
        self.input.rumble(0.0, 0.3 + 0.3 * close, 70)
        self._fx("near", side=side, close=close, colour=self.pal["obs"][o.ci % 3], gain=gain)
        p = self._screen(self.x + side * 0.9, 0.8, 0.0)
        if p:
            if self.view is None:                           # the engine window's HUD shows it beside the score
                self.floaters.add(p[0] + side * 60, p[1] - 60, f"Close +{gain}", theme.AMBER, 18, 0.9, 40)
            self.particles.emit(p[0], p[1], 8, WHITE, speed=(150, 420), angle=(270 + side * 60 - 35, 270 + side * 60 + 35),
                                life=(0.15, 0.4), size=(1.5, 3), kind="spark", drag=4.0)
        # a burst of long streaks right beside the ship sells the whoosh
        for s in self.streaks[:8]:
            s[0] = self.x + side * random.uniform(1.2, 3.0)
            s[1] = random.uniform(0.4, 2.2)
            s[2] = random.uniform(2, 16)

    def _collect(self, orb):
        self.orbs_got += 1
        self.orb_chain = self.orb_chain + 1 if self.orb_timer > 0 else 1
        self.orb_timer = 2.0
        self.unlock("first_orb")
        gain = 10
        self.bonus += gain
        self.score = int(self.dist * 0.5) + self.bonus
        self.boost = 1.3
        self.audio.play("pickup", 0.8, pitch=1.0 + 0.07 * min(self.orb_chain - 1, 7))
        if self.orb_chain == 1:                                 # a boost starts
            self.audio.play("hd_boost", 0.7)
            self.input.rumble(0.25, 0.45, 160)
        else:
            self.input.rumble(0.1, 0.25, 60)
        self._fx("orb", x=orb[0], z=orb[1] - self.dist, y=0.95 + 0.18 * math.sin(orb[2]), boost=self.orb_chain == 1,
                 gain=gain)
        p = self._screen(orb[0], 0.9, orb[1] - self.dist)
        if p:
            if self.view is None:
                self.floaters.add(p[0], p[1] - 24, f"+{gain}", self.pal["orb"], 20, 0.8, 50)
            self.particles.burst(p[0], p[1], self.pal["orb"], 9, 0.8, glow=False, colors=[self.pal["orb"], WHITE])

    def _update_shards(self, dt):
        if not self.shards:
            return
        for s in self.shards:
            s[3] *= math.exp(-0.6 * dt)
            s[5] *= math.exp(-0.6 * dt)
            s[4] -= 18 * dt
            s[0] += s[3] * dt
            s[1] += s[4] * dt
            s[2] += s[5] * dt
            if s[1] < 0.08:
                s[1] = 0.08
                s[4] = abs(s[4]) * 0.35
            s[6] += s[8] * dt
            s[7] += s[9] * dt
            s[10] += dt
        self.shards = [s for s in self.shards if s[10] < 1.8]

    def _update_camera(self, dt):
        cam = self.cam
        self.fov = damp(self.fov, 64 + 9 * clamp((self.v - 17) / 45) + 9 * self.boost_k, 4, dt)
        cam.fov = self.fov
        roll = -0.04 * self.bank
        cam.roll = 0.0 if self.reduced_motion else roll
        cx = self.x * 0.62
        cam.pos = (cx, 2.75 + (0.0 if self.dead else math.sin(self.time * 31) * 0.012 * self.boost_k), -7.2)
        cam.look_at((self.x * 0.45, 1.1, 14.0))
        r = self.r3d
        r.begin(cam)

    # ------------------------------------------------------------------ drawing
    def _draw_grid(self, r, pal):
        ground, grid, rail = pal["ground"], pal["grid"], pal["rail"]
        dim = theme.mix(ground, grid, 0.34)
        mid = theme.mix(ground, grid, 0.6)
        add = r.add_line
        for i in range(-8, 9):
            x = i * 3.0
            add((x, 0, -7), (x, 0, 100), dim, 1, layer=0)
        for sgn in (-1, 1):
            add((sgn * (LANE + 0.9), 0, -7), (sgn * (LANE + 0.9), 0, 100), rail, 3, layer=0)
        sp = 6.0
        off = self.dist % sp
        for k in range(0, 17):
            z = k * sp - off - 6
            add((-26, 0, z), (26, 0, z), mid, 2, layer=0)

    def draw(self, surf):
        ox, oy = self.shake.offset
        r = self.r3d
        pal = self.pal
        r.begin(self.cam)
        r.fog = (theme.mix(pal["ground"], pal["horizon"], 0.42), 30, SPAWN + 5)
        self.scenery.draw(surf, r, pal, self.pal_from, self.pal_to, self.pal_mix, self.x, self.time)
        self._draw_grid(r, pal)
        dist = self.dist
        tint_rail = pal["rail"]
        # side pylons give the eye something to measure speed against
        off = dist % 18.0
        for k in range(0, 6):
            z = k * 18.0 - off - 4
            for sgn in (-1, 1):
                r.add(self.m_pylon, pos=(sgn * (LANE + 2.6), 0.0, z), tint=tint_rail)
        # hazards
        obs_cols = pal["obs"]
        shadows = 0
        for o in self.obs:
            z = o.d - dist
            if z > SPAWN + 5 or z < -5:
                continue
            col = obs_cols[o.ci % 3]
            outline = theme.mix(col, WHITE, 0.55)
            if o.kind in ("bar", "cube"):
                r.add(self.m_cube, pos=(o.x, o.h / 2, z), size=(o.hx * 2, o.h, o.hz * 2), tint=col, outline=outline)
            elif o.kind == "pyramid":
                r.add(self.m_pyr, pos=(o.x, 0, z), size=(o.hx * 2, o.h, o.hz * 2), tint=col, outline=outline)
            else:
                r.add(self.m_pillar, pos=(o.x, o.h / 2, z), size=(o.hx * 2, o.h, o.hz * 2), tint=col)
            if o.kind != "bar" and shadows < 6 and z < 50:
                r.add_shadow((o.x, 0.02, z), o.hx * 1.25, alpha=70, segments=8)
                shadows += 1
        # orbs
        for orb in self.orbs:
            z = orb[1] - dist
            if z > SPAWN or z < -9:
                continue
            y = 0.95 + 0.18 * math.sin(orb[2])
            r.add(self.m_orb, pos=(orb[0], y, z), rot=(orb[2], 0.3, 0), size=0.62, tint=pal["orb"])
            r.add_sprite((orb[0], y, z), lambda s, x, y2, ppu, depth: self._glow(s, x, y2, ppu * 1.2, "orb", 0.6),
                         layer=1, depth_bias=0.2)
        # speed streaks
        sc = theme.mix(pal["accent"], WHITE, 0.55)
        length = min(7.0, 0.5 + self.v * 0.05) * (1 + 0.7 * self.boost_k)
        for sx, sy, sz in self.streaks:
            r.add_line((sx, sy, sz), (sx, sy, sz + length), sc, 1)
        # the ship
        if not self.dead:
            self._draw_ship(r, pal)
        for s in self.shards:
            fade = clamp(1.0 - (s[10] - 0.9) / 0.9)
            c = s[11]
            k = 0.25 + 0.75 * fade
            r.add(self.m_shard, pos=(s[0], s[1], s[2]), rot=(s[6], s[7], 0), size=0.4 + 0.8 * fade,
                  tint=(int(c[0] * k), int(c[1] * k), int(c[2] * k)))
        r.flush(surf, offset=(ox, oy))
        if self.shock and self.shock < 0.7:
            p = self._screen(self.x, 0.8, 0.0)
            if p:
                k = self.shock / 0.7
                base = draw.glow_surface(170, WHITE, 0.9)
                g = base.copy()
                v = int(255 * (1 - k) ** 1.5)
                g.fill((v, v, v), special_flags=pygame.BLEND_MULT)
                surf.blit(g, (p[0] + ox - 170, p[1] + oy - 170), special_flags=pygame.BLEND_ADD)
                draw.circle(surf, (255, 255, 255, int(200 * (1 - k))), (p[0] + ox, p[1] + oy), 20 + 360 * k ** 0.6,
                            max(1, int(10 * (1 - k))))
        self.draw_fx(surf)
        self._draw_hud(surf)

    def draw_gpu(self, gfx) -> None:
        """The engine window: the 3D world and its HUD (``view3d``)."""
        self.view_size = gfx.ui_size
        self.view.draw(gfx)

    def _draw_ship(self, r, pal):
        x = self.x
        y = 0.55 + 0.05 * math.sin(self.time * 3.1)
        rot = (self.bank * 0.08, -0.05 * self.bank, -self.bank * 0.48)
        r.add_shadow((x, 0.02, 0.0), 1.15, alpha=90)
        r.add(self.m_hull, pos=(x, y, 0), rot=rot)
        r.add(self.m_trim, pos=(x, y, 0), rot=rot, tint=pal["accent"], depth_bias=-0.12)
        r.add(self.m_glow, pos=(x, y, 0), rot=rot, depth_bias=-0.25)
        # engine flames: additive glows plus a stretched flame that grows with speed
        flame = 0.5 + self.v * 0.016 + 0.9 * self.boost_k
        ac = pal["accent"]
        for sgn in (-1, 1):
            ex = x + sgn * 0.26 * math.cos(rot[2])
            ey = y + 0.17 + sgn * 0.26 * math.sin(rot[2]) * -1
            r.add_line((ex, ey, -1.0), (ex, ey, -1.0 - flame), theme.mix(ac, WHITE, 0.6), 4, fog=False)
            r.add_sprite((ex, ey, -1.05), lambda s, px, py, ppu, depth, k=self.boost_k: self._glow(
                s, px, py, ppu * (0.6 + 0.5 * k), "accent", 0.65), layer=1, depth_bias=-0.4)

    def _draw_hud(self, surf):
        # the HUD stays at the screen edges so the track and the ship remain unobstructed
        pal = PALETTES[self.pal_to]
        # the score and speed change every frame, so the readouts refresh at ~15 Hz
        self.hud_t += 1 / 60
        if self.hud_t >= 0.065 or self.score < self.hud_score:
            self.hud_t = 0.0
            self.hud_score = self.score
            self.hud_speed = int(self.v * 6)
        self._tile(surf, pygame.Rect(WIDTH // 2 - 84, 28, 168, 66), "SCORE", f"{self.hud_score:,}", 28)
        self.draw_best(surf, (WIDTH - 32, 32))
        self._tile(surf, pygame.Rect(32, 28, 108, 66), "SPEED", f"{self.hud_speed}", 28)
        if self.orbs_got:
            self._tile(surf, pygame.Rect(148, 28, 92, 66), "ORBS", f"{self.orbs_got}", 28)
        if self.started:
            prog = clamp((self.run_time - SECTOR_TIME * self.sector) / SECTOR_TIME)
            draw_vtext(surf, f"Sector {self.sector + 1}  \u00b7  {pal['name']}", (WIDTH // 2, HEIGHT - 52), 13,
                       theme.TEXT_DIM, anchor="center", weight=1.1)
            hud.bar(surf, pygame.Rect(WIDTH // 2 - 150, HEIGHT - 36, 300, 5), prog, pal["accent"])
            if self.boost_k > 0.05:
                draw_vtext(surf, "Boost", (WIDTH // 2, 124), 18, pal["orb"], anchor="center", weight=1.15,
                           alpha=int(255 * clamp(self.boost_k)))
            if self.near_chain >= 2:
                draw_vtext(surf, f"Near miss x{self.near_chain}", (WIDTH // 2, 150), 14, theme.AMBER, anchor="center",
                           weight=1.15)
        if self.banner > 0:
            a = int(255 * clamp(min((3.2 - self.banner) * 4, self.banner * 1.5)))
            sub = SECTOR_NAMES[min(self.sector, len(SECTOR_NAMES) - 1)]
            hud.banner(surf, f"Sector {self.sector + 1}", (WIDTH // 2, HEIGHT * 0.3), 30, sub=sub, alpha=a)
        if not self.started:
            self.draw_prompt(surf, "Steer to launch")
            kw = hud.keycaps_width([("A D", "Steer")])
            hud.keycaps(surf, [("A D", "Steer")], ((WIDTH - kw) // 2, HEIGHT - 62))
        elif self.run_time < 8 and not self.dead:
            draw_text(surf, "Dodge the blocks. Grab glowing orbs for a boost.", (WIDTH // 2, HEIGHT - 84), 15,
                      theme.TEXT_DIM, anchor="center", alpha=int(255 * clamp(1.6 - self.run_time / 5)))

    def _tile(self, surf, rect, label, value, size):
        """A HUD tile whose changing digits are drawn glyph by glyph so each glyph is cached once."""
        hud.tile(surf, rect)
        draw_vtext(surf, label, (rect.centerx, rect.y + 18), 10, theme.TEXT_FAINT, anchor="center", weight=1.05)
        draw_number(surf, value, (rect.centerx, rect.y + rect.h * 0.62), size * 0.8, theme.TEXT, 1.15)

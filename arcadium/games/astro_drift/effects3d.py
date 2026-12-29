"""Astro Drift's 3D effects: what flies when a rock splits, when a saucer or your ship is lost, and when anybody comes or goes.

A rock breaks into chips of its crust, splinters of its heart and a little dust, all in the same sun as the rock, and what was
locked up in it goes off as a ball of light of the heart's own colour. Ships break into their own plates, out of a ball of fire.
Whatever goes off bends the picture for a moment, as heat does. Whatever leaves the field on one side goes on past the edge and is seen on the other side as well, like
everything here; so are the lamps that hits throw on the rocks around them.

Everything is in metres, with the field at height 0. Every effect uses its own random numbers, never the game's.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import fx3d, mesh
from ...engine import math3d as m3
from ...engine.frame import Wave
from ...engine.material import Material
from ...engine.renderer3d import PointLight
from . import field3d as fd
from .art3d import lin, on_screen
from .cast3d import BALL, DART, ORANGE, WHITE
from .rocks3d import _crystal
from .shapes import ROCK_RADIUS, wrapped_delta
from .sky3d import _card, _cards

F32 = np.float32
M = fd.METRE
FIRE, BRASS, GREEN, STEEL = (255, 170, 80), (255, 190, 88), (70, 255, 140), (150, 156, 172)
# what a rock of each size breaks into: chips of crust, splinters of its heart, puffs of dust
SPLIT = ((26, 14, 9), (12, 20, 5), (5, 16, 2))
RINGS, LAMPS = 24, 12                                # at most
SINK, DARK = 2.4, 6.0                                # what breaks off sinks away from the field, faster and faster, and at this many metres down it is out of the light
EMBERS = 70                                          # a second, behind the engine
FIRES, WAVES = 10, 8                                 # balls of fire, and rings that bend the picture, at most
BEHIND = 0.6                                         # metres every part of a fire keeps behind the field
TRAIL, STILL = 0.62, 0.05                            # seconds the light behind the engine takes to go out, and metres it flies from one place of it to the next


def _chip(rng) -> mesh.MeshData:
    """A lump of crust with flat sides."""
    points, tri = mesh.icosphere(1)
    flat = (points * (0.72 + 0.5 * rng.random((len(points), 1))) * (1.0, 0.72, 0.86))[tri]
    n = np.cross(flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    flat = flat.reshape(-1, 3)
    return mesh.MeshData(flat, np.repeat(n, 3, axis=0), flat[:, [0, 2]])


def _splinter() -> mesh.MeshData:
    """One crystal, broken off: a longish double point."""
    ends = [_crystal(np.zeros(3), np.array((way, 0.0, 0.0)), long, 0.34, 0.2) for way, long in ((1.0, 1.5), (-1.0, 0.7))]
    p, n, uv = (np.concatenate([e[i] for e in ends]) for i in range(3))
    return mesh.MeshData(p, n, uv, np.arange(len(p), dtype=np.uint32))


class Bits:
    """What the effects are made of, shared by every game. Making it uses no OpenGL."""

    def __init__(self, ctx):
        self.chip, self.shard = mesh.Mesh(ctx, _chip(np.random.default_rng(4))), mesh.Mesh(ctx, _splinter())
        self.box, self.card = mesh.Mesh(ctx, mesh.box()), mesh.Mesh(ctx, _card())
        self.plate = mesh.Mesh(ctx, mesh.merge(mesh.extrude([(-0.5, -0.32), (0.5, -0.18), (0.38, 0.34), (-0.3, 0.26)], 0.10, 0.02)))
        self.ring = mesh.Mesh(ctx, fx3d.hoop(96, 0.10).transformed(m3.rotate_x(-math.pi / 2)))
        self.soft = fx3d.soft_disc(ctx, later=True)
        plain = dict(base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False, fog=0.0)
        self.hot = Material("spark", **plain)
        self.glow = Material("glow", base_color_tex=self.soft, alpha_mode="add", double_sided=True, **plain)
        self.dust = Material("dust", base_color_tex=self.soft, roughness=1.0, alpha_mode="blend", double_sided=True, casts_shadow=False, fog=0.0)
        self.hull = Material("wreck", base_color=(255, 255, 255), roughness=0.42, metallic=0.1, fog=0.0)
        self.made = [self.chip, self.shard, self.box, self.card, self.plate, self.ring, self.soft]

    def release(self) -> None:
        for thing in self.made:
            thing.release()


class Effects:
    """Every 3D effect of one game. Places are in the game's pixels, ``look`` is where the game is."""

    def __init__(self, look, seed: int = 0, density: float = 1.0):
        self.look, self.density = look, density      # (density: the player's Particles setting)
        self.rng = np.random.default_rng(seed)
        self.crust, self.heart, self.plates = fx3d.Pool(420, SINK, 0.7), fx3d.Pool(420, SINK, 0.7), fx3d.Pool(90, SINK, 0.6)
        self.sparks, self.dust = fx3d.Pool(900, drag=2.2), fx3d.Pool(160, drag=2.4)
        self.embers = fx3d.Pool(260, drag=1.4)       # (as sparks, but small and slow: the engine's, and what a rock that goes by takes along)
        self.pools = (self.crust, self.heart, self.plates, self.sparks, self.embers, self.dust)
        self.rings: list[list] = []                  # x, y, age, life, how wide (m), light, whether it closes in
        self.flashes: list[list] = []                # x, y, age, life, how wide (m), light, how far it lights others up, how strongly
        self.dashes: list[list] = []                 # x, y, age, life, how long (m), light, which way, whether it draws together
        self.fires: list[list] = []                  # x, y, age, life, how wide (m), number, light where it is hot, where it is not, soot, how it drifts
        self.waves: list[list] = []                  # x, y, age, life, how far it goes (m), how hard it bends the picture
        self.track: list[list] = []                  # x, y, age, how bright: where the engine burned just now
        self.shock = 0.0                             # how badly you were hit, 1 to 0
        self.owed = 0.0                              # embers the engine has not left behind yet

    def clear(self) -> None:
        for p in self.pools:
            p.clear()
        self.rings, self.flashes, self.dashes, self.fires, self.waves, self.track = [], [], [], [], [], []

    # ------------------------------------------------------------------ what they are made from
    def _many(self, n: float) -> int:
        return max(0, round(n * self.density))

    def _burst(self, pool, x, y, n, reach, speed, life, scale, colour, up=(-1.0, 1.8), drift=(0.0, 0.0), **kw) -> None:
        """``n`` of something, from within ``reach`` metres of a place, flying off in every direction."""
        rng, n = self.rng, self._many(n)
        if n <= 0:
            return
        wx, wz = fd.place(x, y)
        a, k, v = rng.uniform(0, math.tau, n), rng.uniform(0.2, 0.9, n) * reach, rng.uniform(*speed, n)
        pool.spawn(np.stack([wx + np.cos(a) * k, rng.uniform(-0.5, 0.6, n) * reach, wz + np.sin(a) * k], axis=1),
                   np.stack([np.cos(a) * v + drift[0] / M, rng.uniform(*up, n), np.sin(a) * v + drift[1] / M], axis=1), rng.uniform(*life, n), rng.uniform(*scale, n), colour, **kw)

    def spray(self, x, y, n, colours, speed, life=(0.25, 0.7), way: float | None = None, spread: float = 0.5, drift=(0.0, 0.0), pool=None) -> None:
        """Sparks, all round or, with ``way`` (an angle of the game's), in a cone that way. Speeds are metres a second."""
        rng, n = self.rng, self._many(n)
        if n <= 0:
            return
        wx, wz = fd.place(x, y)
        a = rng.uniform(0, math.tau, n) if way is None else way + rng.normal(0, spread, n)
        v = rng.uniform(*speed, n)
        light = np.array([lin(c) for c in colours])[rng.integers(0, len(colours), n)] * rng.uniform(4.0, 11.0, (n, 1))
        (pool or self.sparks).spawn(np.tile((wx, 0.0, wz), (n, 1)), np.stack([np.cos(a) * v + drift[0] / M, rng.uniform(-0.3, 0.6, n) * v, np.sin(a) * v + drift[1] / M], axis=1),
                          rng.uniform(*life, n), rng.uniform(0.010, 0.022, n), np.concatenate([light, np.ones((n, 1))], axis=1))

    def hoop(self, x, y, wide: float, colour, life: float = 0.3, strong: float = 1.6, closing: bool = False) -> None:
        self.rings = [*self.rings[-RINGS + 1:], [x, y, 0.0, life, wide, lin(colour, strong), closing]]

    def flash(self, x, y, wide: float, colour, life: float = 0.14, reach: float = 5.0, strong: float = 16.0) -> None:
        """A burst of light, which lights up what is near it as well."""
        self.flashes = [*self.flashes[-23:], [x, y, 0.0, life, wide, lin(colour), reach, strong]]

    def burn(self, x, y, wide: float, hot, cool, life: float = 0.6, soot: float = 0.5, drift=(0.0, 0.0), strong: float = 1.0) -> None:
        """A ball of fire, ``wide`` metres across at its widest."""
        self.fires = [*self.fires[-FIRES + 1:], [x, y, 0.0, life, wide, float(self.rng.uniform(0, 40)), lin(hot, 3.6 * strong), lin(cool, 1.6 * strong), soot, drift]]

    def bend(self, x, y, far: float, hard: float, life: float = 0.5) -> None:
        """A ring that bends the picture as it runs out to ``far`` metres."""
        self.waves = [*self.waves[-WAVES + 1:], [x, y, 0.0, life, far, hard]]

    def hurt(self) -> float:
        return self.shock

    # ------------------------------------------------------------------ moments
    def split(self, rock) -> None:
        r, size = ROCK_RADIUS[rock.size] / M, rock.size
        chips, splinters, puffs = SPLIT[size]
        k, drift = 0.7 + 0.5 * size, (rock.vx, rock.vy)
        fast, small = (0.8 * k, 5.0 * k), (1.0, 0.8, 0.62)[size]
        self._burst(self.crust, rock.x, rock.y, chips, r, fast, (0.9, 2.3), (0.035 * small, 0.105 * small), (1, 1, 1, 1), drift=drift)
        self._burst(self.heart, rock.x, rock.y, splinters, r, fast, (0.9, 2.3), (0.05 * small, 0.12 * small), (1, 1, 1, 1), drift=drift)
        grey = lin(self.look.stops[2][1])
        self._burst(self.dust, rock.x, rock.y, puffs, r * 0.45, (0.3, 1.7), (0.5, 1.0), (0.9 * r, 1.5 * r), (*grey, 0.42), up=(0.0, 0.5), drift=drift, grow=1.6)
        glow = self.look.heart[0][1]
        self.hoop(rock.x, rock.y, r * 1.7, glow, 0.30)
        self.flash(rock.x, rock.y, r * 3.2, glow, 0.16, 6.0 - size, 30.0 - 8.0 * size)
        self.burn(rock.x, rock.y, r * 3.2 + 0.5, self.look.heart[0][1], glow, 0.40 + 0.10 * (2 - size), 0.10, drift, 0.8)
        self.bend(rock.x, rock.y, r * 3.0 + 0.6, 0.011 * (1.0, 0.7, 0.45)[size], 0.36)

    def _wreck(self, x, y, n, colours, speed, scale, drift) -> None:
        """Plates of a ship."""
        for c in colours:
            self._burst(self.plates, x, y, n / len(colours), 0.3, speed, (1.4, 2.8), scale, (*lin(c), 1.0), up=(-1.0, 1.5), drift=drift)

    def wreck(self, s) -> None:
        """A saucer breaks up."""
        drift = (s.vx * 0.6, s.vy * 0.6)
        if s.big:
            self._wreck(s.x, s.y, 24, (BRASS, (206, 96, 52), BRASS), (0.8, 6.0), (0.18, 0.50), drift)
            hot, gas = (GREEN, FIRE, (255, 255, 255)), GREEN
        else:
            self._wreck(s.x, s.y, 14, ((110, 118, 150), (226, 230, 240)), (1.2, 7.0), (0.14, 0.36), drift)
            hot, gas = (BALL, FIRE, (255, 255, 255)), BALL
        self.spray(s.x, s.y, 46, hot, (1.5, 11.0), (0.3, 0.9), drift=drift)
        self._burst(self.dust, s.x, s.y, 5, 0.3, (0.3, 1.4), (0.5, 1.0), (0.7, 1.2), (0.05, 0.05, 0.06, 0.5), up=(0.0, 0.5), drift=drift, grow=1.4)
        self.hoop(s.x, s.y, 1.5 if s.big else 1.2, gas, 0.42, 3.0)
        self.flash(s.x, s.y, 2.8, gas, 0.30, 9.0, 60.0)
        self.burn(s.x, s.y, 5.0 if s.big else 3.8, (255, 214, 140), (255, 92, 24), 1.0, 0.9, drift)
        self.burn(s.x + math.copysign(9.0, s.vx), s.y - 6.0, 3.2 if s.big else 2.4, (255, 255, 255), gas, 0.5, 0.1, drift)
        self.bend(s.x, s.y, 4.6 if s.big else 3.6, 0.016, 0.55)

    def lost(self, x, y, vx: float, vy: float) -> None:
        """Your ship breaks up."""
        drift = (vx * 0.5, vy * 0.5)
        self._wreck(x, y, 24, (WHITE, ORANGE, STEEL, WHITE), (0.8, 6.0), (0.18, 0.48), drift)
        self.spray(x, y, 80, (WHITE, FIRE, DART), (2.0, 14.0), (0.4, 1.1), drift=drift)
        self._burst(self.dust, x, y, 8, 0.3, (0.3, 1.8), (0.6, 1.3), (0.8, 1.4), (0.05, 0.05, 0.06, 0.55), up=(0.0, 0.5), drift=drift, grow=1.8)
        self.hoop(x, y, 2.6, FIRE, 0.55, 3.4)
        self.hoop(x, y, 4.6, DART, 0.8, 1.4)
        self.flash(x, y, 4.2, FIRE, 0.42, 14.0, 110.0)
        self.burn(x, y, 6.4, (255, 214, 140), (255, 92, 24), 1.3, 0.95, drift)
        self.burn(x + self.rng.uniform(-14, 14), y + self.rng.uniform(-14, 14), 3.8, (255, 236, 200), (255, 120, 50), 0.7, 0.4, drift)
        self.bend(x, y, 7.5, 0.030, 0.8)
        self.shock = 1.0

    def back(self, x, y, way: float = -math.pi / 2) -> None:
        """And the next one arrives."""
        self.dash(x, y, way, 7.0, together=True)
        self.hoop(x, y, 2.6, DART, 0.5, 2.6, closing=True)
        self.spray(x, y, 18, (WHITE, DART), (1.0, 5.0), (0.3, 0.6))
        self.flash(x, y, 2.2, DART, 0.25, 7.0, 16.0)
        self.bend(x, y, 3.0, -0.012, 0.45)

    def jump(self, x, y, way: float = 0.0) -> None:
        """Your ship leaves for somewhere else."""
        self.dash(x, y, way, 9.0)
        self.hoop(x, y, 1.7, DART, 0.40, 3.0, closing=True)
        self.spray(x, y, 26, (DART, WHITE), (1.5, 7.0), (0.25, 0.55))
        self.flash(x, y, 2.4, DART, 0.18, 6.0, 20.0)
        self.burn(x, y, 3.0, (226, 246, 255), DART, 0.36, 0.0)
        self.bend(x, y, 4.0, -0.022, 0.40)

    def arrive(self, x, y, way: float = 0.0) -> None:
        """And turns up there."""
        self.dash(x, y, way, 9.0, together=True)
        self.hoop(x, y, 2.2, DART, 0.45, 3.4)
        self.spray(x, y, 22, (DART, WHITE), (1.0, 6.0), (0.25, 0.55))
        self.flash(x, y, 2.8, DART, 0.24, 7.0, 26.0)
        self.burn(x, y, 3.4, (226, 246, 255), DART, 0.42, 0.0)
        self.bend(x, y, 4.6, 0.018, 0.50)

    def dash(self, x, y, way: float, long: float, together: bool = False) -> None:
        """A line of light, where something shot off along ``way``, or came to a stop (it draws ``together`` then)."""
        self.dashes = [*self.dashes[-7:], [x, y, 0.0, 0.26, long, lin(DART, 2.4), way, together]]

    def muzzle(self, x, y, way: float) -> None:
        self.spray(x, y, 3, (DART,), (2.0, 6.0), (0.06, 0.16), way, 0.35)

    def shot_at(self, s, way: float) -> None:
        """A saucer fires."""
        x, y = s.x + math.cos(way) * s.r, s.y + math.sin(way) * s.r
        self.spray(x, y, 5, (BALL,), (1.5, 5.0), (0.08, 0.2), way, 0.4)
        self.flash(x, y, 1.1, BALL, 0.12, 4.0, 9.0)

    def wake(self, x, y, way: float, vx: float, vy: float, dt: float) -> None:
        """The engine burns: embers stay behind."""
        self.owed += EMBERS * self.density * dt
        n = int(self.owed)
        self.owed -= n
        if n <= 0:
            return
        rng = self.rng
        wx, wz = fd.place(x, y)
        a, v = way + math.pi + rng.normal(0, 0.16, n), rng.uniform(2.5, 7.5, n)
        light = lin((255, 150, 60))[None] * rng.uniform(0.8, 3.2, (n, 1))
        self.embers.spawn(np.tile((wx - math.cos(way) * 0.5, 0.0, wz - math.sin(way) * 0.5), (n, 1)), np.stack([np.cos(a) * v + vx / M, rng.uniform(-1.6, 0.2, n), np.sin(a) * v + vy / M], axis=1),
                          rng.uniform(0.25, 0.9, n), rng.uniform(0.012, 0.024, n), np.concatenate([light, np.ones((n, 1))], axis=1))

    def follow(self, x, y, way: float, burning: float) -> None:
        """Where the engine is just now, and how hard it burns: its light hangs behind it for a moment."""
        x, y = x - math.cos(way) * 0.40 * M, y - math.sin(way) * 0.40 * M
        if self.track:
            last = self.track[-1]
            gone = math.hypot(x - last[0], y - last[1])
            if gone < STILL * M:
                return
            if gone > 3.0 * M:                       # it went round the edge, or jumped: that is another trail
                self.track.append([last[0], last[1], TRAIL, 0.0])
        self.track.append([x, y, 0.0, burning])

    def near(self, x, y, rock) -> None:
        """A rock went by so close that some of its dust came along."""
        dx, dy = wrapped_delta(x, rock.x, fd.WIDTH), wrapped_delta(y, rock.y, fd.HEIGHT)
        far = max(1.0, math.hypot(dx, dy))
        self.spray(x + dx / far * 13.0, y + dy / far * 13.0, 14, (self.look.rim, self.look.heart[0][1]), (0.3, 2.2), (0.3, 0.8), drift=(rock.vx * 0.7, rock.vy * 0.7), pool=self.embers)

    def ready(self, x, y) -> None:
        """You could jump again."""
        self.hoop(x, y, 0.95, DART, 0.4, 0.9, closing=True)

    def gift(self, x, y) -> None:
        """One more ship to lose."""
        for wide, life in ((1.2, 0.5), (2.2, 0.75)):
            self.hoop(x, y, wide, (150, 255, 90), life, 1.6)

    def come(self, s) -> None:
        """A saucer comes out of nowhere."""
        colour = GREEN if s.big else BALL
        x = min(max(s.x, -30.0), fd.WIDTH + 30.0) + math.copysign(12.0, s.vx)
        self.hoop(x, s.y, 1.3, colour, 0.45, 2.6)
        self.flash(x, s.y, 2.6, colour, 0.28, 7.0, 22.0)

    def gone(self, s) -> None:
        """And is off again, on the far side."""
        self.flash(s.x, s.y, 1.8, GREEN if s.big else BALL, 0.2, 5.0, 12.0)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        for p in self.pools:
            p.update(dt)
        groups = self.rings, self.flashes, self.dashes, self.fires, self.waves
        for group in (*groups, self.track):
            for f in group:
                f[2] += dt
        self.rings, self.flashes, self.dashes, self.fires, self.waves = ([f for f in group if f[2] < f[3]] for group in groups)
        self.track = [t for t in self.track if t[2] < TRAIL]
        for f in self.fires:
            f[0], f[1] = f[0] + f[9][0] * dt, f[1] + f[9][1] * dt
        self.shock = max(0.0, self.shock - dt / 0.7)

    @staticmethod
    def _seen(pos, reach, view) -> tuple:
        """Where the sky shows pieces at ``pos`` (metres): (which one, places, light) for each."""
        x, y = fd.back(pos[:, 0], pos[:, 2])
        x, y = np.mod(x, fd.WIDTH), np.mod(y, fd.HEIGHT)
        which, px, py, light = fd.copies(x, y, reach * M, view)
        out = pos[which].copy()
        out[:, 0], out[:, 2] = fd.place(px, py)
        return which, out, light

    def _around(self, things, view) -> list:
        """The same for rings and flashes: (thing, x, z, light) of each."""
        if not things:
            return []
        which, px, py, light = fd.copies([t[0] % fd.WIDTH for t in things], [t[1] % fd.HEIGHT for t in things], [t[4] * M for t in things], view)
        x, z = fd.place(px, py)
        return [(things[i], float(u), float(v), float(k)) for i, u, v, k in zip(which, x, z, light, strict=True)]

    def lamps(self, view) -> list:
        """The light that flashes and fires throw on whatever is near them, across the edge as well."""
        out = []
        for (_x, _y, t, life, wide, number, _hot, cool, _s, _d), x, z, k in self._around(self.fires[-LAMPS:], view):
            if k > 0.9:
                flicker = 0.85 + 0.15 * math.sin(number + t * 50.0)
                out.append(PointLight((x, 0.8, z), tuple(255 * min(1.0, float(c)) ** (1 / 2.2) for c in cool / max(float(cool.max()), 1e-6)), 9.0 * wide * (1 - t / life) ** 2 * flicker, 2.4 * wide + 1.5, 0.6))
        for (_x, _y, t, life, _w, colour, reach, strong), x, z, k in self._around(self.flashes[-LAMPS:], view):
            if k > 0.9:
                out.append(PointLight((x, 0.6, z), tuple(255 * float(c) ** (1 / 2.2) for c in colour), strong * (1 - t / life) ** 1.5, reach, 0.5))
        return out

    def lens(self, cam, aspect: float) -> list:
        """The rings that bend the picture just now, for the engine's lens."""
        out = []
        for x, y, t, life, far, hard in self.waves:
            u, v = on_screen(cam, aspect, x, y)
            q = t / life
            high = abs(on_screen(cam, aspect, x + far * M, y)[0] - u) * aspect          # how far it goes, in pictures' heights
            out.append(Wave((u, 1.0 - v), high * (0.12 + 0.88 * q ** 0.6), high * (0.22 + 0.10 * q), hard * (1.0 - q) ** 1.6))
        return out

    def _burning(self, blaze, view, cam) -> None:
        """Balls of fire, and the light the engine has left behind."""
        eye, (right, up) = np.asarray(cam.position), cam.view()[:2, :3]
        tilt = 1.02 * (abs(right[1]) + abs(up[1]))   # (a fire is painted on a card that faces you, and the field leans: how far up through it a card's edge would come)
        for (_x, _y, t, life, wide, number, hot, cool, soot, _d), x, z, k in self._around(self.fires, view):
            if k > 0.5:                              # (behind whatever is solid: nothing that could hit you hides in a fire)
                at = np.array((x, 0.0, z))
                far = math.dist(at, eye)
                away = (at - eye) / far
                back = (BEHIND + wide / 2 * tilt) / -away[1]
                size = wide / 2 * (1.0 + back / far)
                blaze.ball(at + away * (size + back), size, t / life, number, hot * k, cool * k, 1.0, soot)
        if len(self.track) > 1:
            x, y, age, bright = np.array(self.track).T
            cuts = np.nonzero(np.hypot(np.diff(x), np.diff(y)) > 3.0 * M)[0] + 1
            for part in np.split(np.arange(len(x)), cuts):
                if len(part) < 2:
                    continue
                k = np.clip(1.0 - age[part] / TRAIL, 0.0, 1.0)
                px, pz = fd.place(x[part], y[part])
                light = lin((255, 150, 70))[None] * (k ** 3)[:, None] + lin((96, 170, 255))[None] * (k ** 1.4 * 0.55)[:, None]
                blaze.trail(np.stack([px, np.full(len(part), -0.03), pz], axis=1), 0.10 + 0.20 * k, light * (1.1 * bright[part])[:, None], cam.position)

    def draw(self, r, bits: Bits, rocks, view, blaze=None, cam=None) -> None:
        """``blaze``: what paints fire in this picture (none: there is no fire in it), seen from ``cam``."""
        if blaze is not None:
            self._burning(blaze, view, cam)
        for p, shape, mat in ((self.crust, bits.chip, rocks.crust), (self.heart, bits.shard, rocks.heart), (self.plates, bits.plate, bits.hull)):
            i = p.alive
            if not len(i):
                continue
            age = p.max[i] - p.life[i]
            m = fx3d.tumble(p.pos[i], np.stack([age * 7 + i, age * 5 + i * 2, i * 1.3], axis=1))
            m[:, :3, :3] *= (p.scale[i] * np.minimum(1.0, p.life[i] / 0.3))[:, None, None]
            which, at, light = self._seen(p.pos[i], p.scale[i], view)
            m = m[which]
            m[:, :3, 3] = at
            tint = p.color[i][which]
            tint[:, :3] *= (light * np.clip(1.0 + at[:, 1] / DARK, 0.0, 1.0) ** 1.5)[:, None]
            r.draw_instanced(shape, mat, m.astype(F32), tint)
        for p, long in ((self.sparks, 0.075), (self.embers, 0.02)):
            i = p.alive
            if not len(i):
                continue
            which, at, light = self._seen(p.pos[i], np.full(len(i), 0.4), view)
            i = i[which]
            tint = p.color[i].copy()
            tint[:, :3] *= (p.fade(i) ** 0.8 * light)[:, None]
            r.draw_instanced(bits.box, bits.hot, fx3d.streak_matrices(at, p.vel[i], long * (1.0 + np.linalg.norm(p.vel[i], axis=1)), p.scale[i], (0, 0, 0)).astype(F32), tint)
        p, i = self.dust, self.dust.alive
        if len(i):
            which, at, light = self._seen(p.pos[i], p.scale[i], view)
            i = i[which]
            tint = p.color[i].copy()
            tint[:, :3] *= light[:, None]
            tint[:, 3] *= p.fade(i) ** 1.3
            r.draw_instanced(bits.card, bits.dust, _cards(at, p.scale[i]), tint)
        for (_x, _y, t, life, wide, light, closing), x, z, k in self._around(self.rings, view):
            q = t / life
            far, bright = (wide * (1 - q) + 0.1, q ** 0.5) if closing else (wide * (0.35 + 0.75 * q ** 0.5), (1 - q) ** 2)
            r.draw(bits.ring, bits.glow, m3.translate(x, 0.05, z) @ m3.scale(far), (*(light * bright * k), 1.0))
        for (_x, _y, t, life, long, light, way, together), x, z, k in self._around(self.dashes, view):
            q = 1 - t / life
            far = long * q if together else long * (0.4 + 0.6 * (1 - q) ** 0.5)
            m = m3.translate(x, 0.05, z) @ m3.rotate_y(-way) @ m3.translate(-far / 2 if together else far / 2, 0, 0) @ m3.rotate_x(-math.pi / 2) @ m3.scale(far, 0.34 * q ** 0.5 + 0.02, 1)
            r.draw(bits.card, bits.glow, m, (*(light * q ** 1.5 * k), 1.0))
        for (_x, _y, t, life, wide, light, _r, _s), x, z, k in self._around(self.flashes, view):
            r.draw(bits.card, bits.glow, m3.translate(x, 0.4, z) @ m3.rotate_x(-math.pi / 2) @ m3.scale(wide), (*(light * 2.2 * (1 - t / life) ** 2 * k), 1.0))

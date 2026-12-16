"""Neon Highway's 3D effects: sparks, smoke, dust, spray, rain, splashes and speed streaks.

Every effect is a fixed-size pool of particles in world space, updated with
NumPy and drawn as one instanced mesh, so a burst of a hundred sparks costs one
draw call. The effects use their own random numbers, never the game's.
"""

from __future__ import annotations

import numpy as np

from ...engine import mesh, textures
from ...engine.material import Material
from .world3d import lin


def soft_disc(ctx, size: int = 64):
    """A white disc fading to clear at its edge, for smoke and spray."""
    y, x = np.mgrid[0:size, 0:size]
    r = np.hypot(x - size / 2 + 0.5, y - size / 2 + 0.5) / (size / 2)
    a = np.clip(1.0 - r, 0.0, 1.0) ** 1.6
    rgba = np.zeros((size, size, 4), np.uint8)
    rgba[..., :3] = 255
    rgba[..., 3] = (a * 255).astype(np.uint8)
    return textures.from_array(ctx, rgba, bleed=False)


class Pool:
    """Particles with position, velocity, age and colour; the oldest are replaced when it is full."""

    def __init__(self, size: int, gravity: float = 0.0, drag: float = 0.0):
        self.size = size
        self.gravity = gravity
        self.drag = drag
        self.pos = np.zeros((size, 3))
        self.vel = np.zeros((size, 3))
        self.life = np.zeros(size)
        self.max = np.ones(size)
        self.scale = np.ones(size)
        self.grow = np.zeros(size)
        self.color = np.ones((size, 4), np.float32)
        self.floor = np.full(size, -1e9)
        self.next = 0

    def spawn(self, pos, vel, life, scale, color, floor=-1e9, grow=0.0) -> None:
        pos = np.atleast_2d(np.asarray(pos, np.float64))
        n = len(pos)
        if n == 0:
            return
        idx = (self.next + np.arange(n)) % self.size
        self.next = int((self.next + n) % self.size)
        self.pos[idx] = pos
        self.vel[idx] = np.broadcast_to(vel, (n, 3))
        self.life[idx] = self.max[idx] = np.broadcast_to(life, (n,))
        self.scale[idx] = np.broadcast_to(scale, (n,))
        self.grow[idx] = np.broadcast_to(grow, (n,))
        self.color[idx] = np.broadcast_to(np.asarray(color, np.float32), (n, 4))
        self.floor[idx] = np.broadcast_to(floor, (n,))

    def update(self, dt: float) -> None:
        live = self.life > 0
        if not live.any():
            return
        self.life[live] -= dt
        v = self.vel[live]
        v[:, 1] -= self.gravity * dt
        v *= max(0.0, 1.0 - self.drag * dt)
        p = self.pos[live] + v * dt
        low = p[:, 1] < self.floor[live]                       # bounce off the road, losing most of the speed
        if low.any():
            p[low, 1] = self.floor[live][low]
            v[low, 1] = -v[low, 1] * 0.35
            v[low, 0] *= 0.6
            v[low, 2] *= 0.6
        self.pos[live] = p
        self.vel[live] = v
        self.scale[live] += self.grow[live] * dt

    @property
    def alive(self) -> np.ndarray:
        return np.nonzero(self.life > 0)[0]

    def fade(self, idx) -> np.ndarray:
        return np.clip(self.life[idx] / self.max[idx], 0.0, 1.0)

    def clear(self) -> None:
        self.life[:] = 0.0


def _streaks(pos, vel, length, width, origin) -> np.ndarray:
    """Matrices for thin boxes stretched along each velocity (sparks, rain)."""
    n = len(pos)
    d = vel / np.maximum(np.linalg.norm(vel, axis=1, keepdims=True), 1e-6)
    helper = np.where(np.abs(d[:, 1:2]) < 0.95, np.array([[0.0, 1.0, 0.0]]), np.array([[1.0, 0.0, 0.0]]))
    x = np.cross(helper, d)
    x /= np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)
    y = np.cross(d, x)
    m = np.zeros((n, 4, 4))
    m[:, :3, 0] = x * width[:, None]
    m[:, :3, 1] = y * width[:, None]
    m[:, :3, 2] = d * length[:, None]
    m[:, :3, 3] = pos - origin
    m[:, 3, 3] = 1.0
    return m


def _cards(pos, scale, cam_right, cam_up, cam_back, origin) -> np.ndarray:
    """Matrices for cards facing the camera."""
    n = len(pos)
    m = np.zeros((n, 4, 4))
    m[:, :3, 0] = cam_right[None, :] * scale[:, None]
    m[:, :3, 1] = cam_up[None, :] * scale[:, None]
    m[:, :3, 2] = cam_back[None, :]
    m[:, :3, 3] = pos - origin
    m[:, 3, 3] = 1.0
    return m


class Effects:
    """Every 3D effect of a run."""

    def __init__(self, ctx, lib, seed: int = 0):
        self.lib = lib
        self.rng = np.random.default_rng(seed)
        self.sparks = Pool(420, gravity=9.8, drag=0.6)
        self.smoke = Pool(260, gravity=-0.6, drag=2.6)
        self.drops = Pool(520)
        self.splash = Pool(160)
        disc = self._disc_tex = soft_disc(ctx)
        self.smoke_mat = Material("smoke", base_color=(255, 255, 255), base_color_tex=disc, alpha=0.45,
                                  alpha_mode="blend", roughness=1.0, double_sided=True)
        self.glow = Material("fx_glow", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=6.0)
        self.water = Material("fx_water", base_color=(0, 0, 0), emissive=(190, 210, 255), emissive_strength=1.0)
        self.disc = mesh.Mesh(ctx, mesh.cylinder(1.0, 1.0, 14))
        self.streak_d = np.zeros(0)
        self.streak_lat = np.zeros(0)
        self.streak_up = np.zeros(0)
        self.flashes: list = []                    # [position, colour, intensity, seconds left]

    # ------------------------------------------------------------------ moments
    def crash(self, at, forward, floor: float, speed: float) -> None:
        rng = self.rng
        n = 34 + int(30 * speed)
        spread = rng.normal(0, 1, (n, 3)) * np.array([3.0, 2.0, 3.0])
        vel = spread + forward * (6 + 14 * speed) + np.array([0.0, 3.5, 0.0])
        hot = np.array([lin((255, 190, 90), 2.2), lin((255, 255, 230), 2.6), lin((255, 90, 120), 1.8)])
        self.sparks.spawn(np.asarray(at) + rng.normal(0, 0.15, (n, 3)), vel, rng.uniform(0.35, 0.9, n),
                          rng.uniform(0.6, 1.0, n), hot[rng.integers(0, 3, n)], floor + 0.03)
        k = 10
        self.smoke.spawn(np.asarray(at) + rng.normal(0, 0.4, (k, 3)), rng.normal(0, 0.8, (k, 3)) + forward * 2,
                         rng.uniform(0.7, 1.3, k), rng.uniform(0.5, 0.9, k), (0.3, 0.3, 0.34, 0.85), grow=1.4)
        self.flashes.append([np.asarray(at, np.float64), (255, 170, 80), 30.0, 0.22])

    def scrape(self, at, forward, floor: float) -> None:
        """A close pass: a few sparks flicking off the side nearest the other car."""
        rng = self.rng
        n = 8
        vel = rng.normal(0, 1, (n, 3)) + np.array([0.0, 1.5, 0.0]) - forward * 4.0
        self.sparks.spawn(np.asarray(at) + rng.normal(0, 0.1, (n, 3)), vel, rng.uniform(0.2, 0.4, n),
                          rng.uniform(0.4, 0.6, n), lin((255, 200, 120), 2.0), floor + 0.03)

    def confetti(self, at, forward, width: float, floor: float) -> None:
        """Checkpoint: light rains down from the gantry."""
        rng = self.rng
        n = 90
        pos = np.asarray(at) + np.stack([rng.uniform(-width, width, n), rng.uniform(-0.3, 0.3, n),
                                         rng.uniform(-1, 1, n)], axis=1)
        vel = rng.normal(0, 1.2, (n, 3)) + forward * rng.uniform(4, 12, (n, 1))
        colours = np.array([lin((60, 220, 255), 2.2), lin((255, 60, 170), 2.2), lin((255, 255, 255), 2.0)])
        self.sparks.spawn(pos, vel, rng.uniform(0.8, 1.5, n), rng.uniform(0.7, 1.2, n),
                          colours[rng.integers(0, 3, n)], floor + 0.03)

    def puffs(self, at, count: float, colour, dt: float, spread=0.25, rise=0.6, life=(0.5, 0.9), size=(0.35, 0.6),
              grow=1.2, back=None) -> None:
        """Smoke, dust or spray from a point, ``count`` a second (fractions carry over randomly)."""
        rng = self.rng
        n = int(count * dt) + (1 if rng.random() < (count * dt) % 1 else 0)
        if n <= 0:
            return
        vel = rng.normal(0, spread, (n, 3)) + np.array([0.0, rise, 0.0])
        if back is not None:
            vel += back
        self.smoke.spawn(np.asarray(at) + rng.normal(0, 0.12, (n, 3)), vel, rng.uniform(*life, n),
                         rng.uniform(*size, n), colour, grow=grow)

    # ------------------------------------------------------------------ weather and speed
    def rain(self, centre, forward, right, floor: float, amount: float, dt: float) -> None:
        """Keep drops falling in a box around ``centre``; each one that lands may splash."""
        if amount <= 0:
            self.drops.clear()
            self.splash.update(dt)                         # splashes from a wet stage still fade out
            return
        rng = self.rng
        want = int(self.drops.size * amount)
        alive = self.drops.alive
        missing = want - len(alive)
        if missing > 0:
            n = min(missing, 120)
            pos = (np.asarray(centre) + right * rng.uniform(-16, 16, (n, 1)) + forward * rng.uniform(-1, 45, (n, 1))
                   + np.array([0.0, 1.0, 0.0]) * rng.uniform(1, 16, (n, 1)))
            self.drops.spawn(pos, np.array([0.6, -11.0, 0.0]), 3.0, 1.0, (1, 1, 1, 1), floor)
        self.drops.update(dt)
        idx = self.drops.alive
        landed = idx[self.drops.pos[idx, 1] <= floor + 0.02]
        if len(landed):
            hit = landed[rng.random(len(landed)) < 0.35]
            if len(hit):
                self.splash.spawn(self.drops.pos[hit] + np.array([0.0, 0.012, 0.0]), (0, 0, 0), 0.3, 0.03,
                                  (1, 1, 1, 1), grow=0.75)            # a ring opening to about 25 cm
            self.drops.life[landed] = 0.0
        # drops left far behind the camera are recycled ahead
        rel = self.drops.pos[idx] - np.asarray(centre)
        behind = idx[(rel @ forward) < -2]
        self.drops.life[behind] = 0.0
        self.splash.update(dt)

    def streaks(self, front: float, sp: float, rng_lat=(5.0, 14.0)) -> None:
        """Lines of light along the road ahead that appear near top speed (positions in world units)."""
        n = 46
        if len(self.streak_d) != n:
            self.streak_d = front + self.rng.uniform(2000, 18000, n)
            side = self.rng.choice((-1.0, 1.0), n)
            self.streak_lat = side * self.rng.uniform(*rng_lat, n)
            self.streak_up = self.rng.uniform(1.2, 7.0, n)
        gone = self.streak_d < front                    # gone once they pass the car, before they fill the view
        if gone.any():
            k = int(gone.sum())
            self.streak_d[gone] = front + self.rng.uniform(12000, 19000, k)
            side = self.rng.choice((-1.0, 1.0), k)
            self.streak_lat[gone] = side * self.rng.uniform(*rng_lat, k)
            self.streak_up[gone] = self.rng.uniform(1.2, 7.0, k)

    def update(self, dt: float) -> None:
        self.sparks.update(dt)
        self.smoke.update(dt)
        for f in self.flashes:
            f[3] -= dt
        self.flashes = [f for f in self.flashes if f[3] > 0]

    # ------------------------------------------------------------------ drawing
    def draw(self, r, origin, cam_right, cam_up, cam_back, rain_dir, sp: float, cam_pos=None) -> None:
        lib = self.lib
        idx = self.sparks.alive
        if len(idx):
            k = self.sparks.fade(idx)
            v = self.sparks.vel[idx]
            speed = np.linalg.norm(v, axis=1)
            length = (0.08 + np.minimum(speed, 30) * 0.03) * self.sparks.scale[idx]
            mats = _streaks(self.sparks.pos[idx], v, length, np.full(len(idx), 0.03), origin)
            tints = self.sparks.color[idx].copy()
            tints[:, :3] *= k[:, None]
            r.draw_instanced(lib.cube, self.glow, mats, tints)
        idx = self.smoke.alive
        if len(idx):
            k = self.smoke.fade(idx)
            mats = _cards(self.smoke.pos[idx], self.smoke.scale[idx], cam_right, cam_up, cam_back, origin)
            tints = self.smoke.color[idx].copy()
            tints[:, 3] *= k * k
            if cam_pos is not None:                            # fade what is about to brush the lens
                near = np.linalg.norm(self.smoke.pos[idx] - cam_pos, axis=1)
                tints[:, 3] *= np.clip((near - 3.0) / 4.0, 0.0, 1.0)
            r.draw_instanced(lib.card, self.smoke_mat, mats, tints)
        idx = self.drops.alive
        if len(idx):
            n = len(idx)
            mats = _streaks(self.drops.pos[idx], np.broadcast_to(rain_dir, (n, 3)),
                            np.full(n, 0.25 + 0.7 * sp), np.full(n, 0.01), origin)
            r.draw_instanced(lib.cube, self.water, mats)
        idx = self.splash.alive
        if len(idx):
            k = self.splash.fade(idx)
            s = self.splash.scale[idx]
            m = np.zeros((len(idx), 4, 4))
            m[:, 0, 0] = m[:, 2, 2] = s
            m[:, 1, 1] = 0.004
            m[:, :3, 3] = self.splash.pos[idx] - origin
            m[:, 3, 3] = 1.0
            tints = np.ones((len(idx), 4), np.float32)
            if cam_pos is not None:                            # splashes right under the lens would loom
                k = k * np.clip((np.linalg.norm(self.splash.pos[idx] - cam_pos, axis=1) - 3.0) / 4.0, 0.0, 1.0)
            tints[:, :3] = (0.9 * k)[:, None]
            r.draw_instanced(self.disc, self.water, m, tints)

    def lights(self, origin) -> list:
        from ...engine.renderer3d import PointLight

        return [PointLight(tuple(p - origin), c, i * (t / 0.22), 9.0) for p, c, i, t in self.flashes]

    def clear(self) -> None:
        for pool in (self.sparks, self.smoke, self.drops, self.splash):
            pool.clear()
        self.flashes.clear()

    def release(self) -> None:
        """Free the GPU objects made for this run's effects."""
        self.clear()
        self.disc.release()
        tex = self._disc_tex
        getattr(tex, "gl", tex).release()

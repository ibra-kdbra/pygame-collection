"""Particles in 3D for game effects: a fixed-size pool updated with NumPy, and matrices to draw it instanced.

A burst of a hundred sparks is one draw call. Games keep their own pools and
random numbers (never the game logic's), and draw them with ``streak_matrices``
(thin boxes along each velocity: sparks, rain) or ``card_matrices`` (cards that
face the camera: smoke, glows).
"""

from __future__ import annotations

import math

import numpy as np

from . import mesh, textures


def soft_disc(ctx, size: int = 64, later: bool = False):
    """A white disc fading to clear at its edge, for smoke and spray. ``later``: made on any thread, and sent to the GPU when it
    is first drawn."""
    y, x = np.mgrid[0:size, 0:size]
    r = np.hypot(x - size / 2 + 0.5, y - size / 2 + 0.5) / (size / 2)
    a = np.clip(1.0 - r, 0.0, 1.0) ** 1.6
    rgba = np.zeros((size, size, 4), np.uint8)
    rgba[..., :3] = 255
    rgba[..., 3] = (a * 255).astype(np.uint8)
    return (textures.Later if later else textures.from_array)(ctx, rgba, bleed=False)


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


def streak_matrices(pos, vel, length, width, origin) -> np.ndarray:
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


def card_matrices(pos, scale, cam_right, cam_up, cam_back, origin) -> np.ndarray:
    """Matrices for cards facing the camera."""
    n = len(pos)
    m = np.zeros((n, 4, 4))
    m[:, :3, 0] = cam_right[None, :] * scale[:, None]
    m[:, :3, 1] = cam_up[None, :] * scale[:, None]
    m[:, :3, 2] = cam_back[None, :]
    m[:, :3, 3] = pos - origin
    m[:, 3, 3] = 1.0
    return m


def tumble(pos, angles) -> np.ndarray:
    """Matrices turned by ``angles`` (N x 3, about x, then y, then z) and standing at ``pos``."""
    (cx, cy, cz), (sx, sy, sz) = np.cos(angles).T, np.sin(angles).T
    m = np.zeros((len(pos), 4, 4))
    m[:, 0, 0], m[:, 0, 1], m[:, 0, 2] = cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx
    m[:, 1, 0], m[:, 1, 1], m[:, 1, 2] = sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx
    m[:, 2, 0], m[:, 2, 1], m[:, 2, 2] = -sy, cy * sx, cy * cx
    m[:, :3, 3] = pos
    m[:, 3, 3] = 1.0
    return m


def hoop(sides: int = 48, thin: float = 0.24) -> mesh.MeshData:
    """A flat ring of radius 1 facing the camera, across the streak texture: bright along its middle, soft both ways."""
    a = np.linspace(0.0, math.tau, sides + 1)
    edge = np.stack([np.cos(a), np.sin(a), np.zeros(sides + 1)], axis=1)
    k = np.arange(sides)
    idx = np.stack([2 * k, 2 * k + 1, 2 * k + 2, 2 * k + 2, 2 * k + 1, 2 * k + 3], axis=1).reshape(-1)
    points = np.stack([edge * (1.0 - thin), edge], axis=1).reshape(-1, 3)
    return mesh.MeshData(points, np.tile(np.float32((0, 0, 1)), (len(points), 1)),
                         np.tile(np.float32(((0.0, 0.5), (1.0, 0.5))), (sides + 1, 1)), idx)

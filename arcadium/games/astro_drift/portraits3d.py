"""Small pictures of the tug, the saucers and each place's rocks for Astro Drift's interface: taken of the things themselves, in the
light of the place. One takes a few thousandths of a second, so they are taken one in a frame."""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine.frame import DEFAULT_POST, Frame
from ...engine.material import Material
from ...engine.renderer3d import Camera, PointLight, Renderer3D
from . import art3d

SIZE = 224                      # pixels, across and down
ROCKS = ("large", "middle", "small")
NAMES = ("tug", *ROCKS, "big", "little")
POSES = {"tug": (-math.pi / 2, 0.0), "large": (0.5, 0.35), "middle": (2.2, 0.3), "small": (0.9, 0.5), "big": (0.0, 0.32), "little": (0.0, 0.32)}       # how far round, and how far over towards you


def _grown(rgb: np.ndarray, known: np.ndarray, steps: int = 2) -> np.ndarray:
    """The colours at the edge go on outwards for so many pixels, and further out they are what they are on the whole, so that
    nothing dark comes in with them when the picture is drawn smaller."""
    rgb, known = rgb.astype(np.float32) * known[..., None], known.astype(np.float32)
    whole = rgb.sum(axis=(0, 1)) / max(1.0, float(known.sum()))
    for _ in range(steps):
        total, n = np.zeros_like(rgb), np.zeros_like(known)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                total += np.roll(rgb, (dy, dx), (0, 1))
                n += np.roll(known, (dy, dx), (0, 1))
        new = (known == 0) & (n > 0)
        rgb[new] = total[new] / n[new][:, None]
        known[new] = 1.0
    rgb[known == 0] = whole
    return rgb


class Portraits:
    def __init__(self, ctx):
        self.ctx = ctx
        self._studio: tuple | None = None               # made when the first one is taken
        self._made: dict = {}
        self.mask = Material("mask", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=4.0, fog=0.0)

    def get(self, name: str, place: str):
        """The picture, or None as long as it has not been taken."""
        return self._made.get(self._key(name, place))

    @staticmethod
    def _key(name: str, place: str) -> tuple:
        return name, place if name in ROCKS else ""     # (ships look the same everywhere, or near enough at this size)

    def take(self, name: str, place: str, cast, rocks, env) -> None:
        """``cast`` and ``rocks`` as they are dressed for the place, and its light."""
        if name in ROCKS:
            crust, heart = rocks.shapes[ROCKS.index(name)][0]
            parts = [(crust, rocks.crust), (heart, rocks.heart)]
        else:
            parts = [(mesh, cast.mats[k]) for k, mesh in {"tug": cast.tug, "big": cast.big, "little": cast.small}[name].items()]
        parts = [(mesh, mat) for mesh, mat in parts if hasattr(mesh, "bounds")]
        turn, over = POSES[name]
        pose = m3.rotate_x(over) @ m3.rotate_y(-turn)
        ends = np.array([[(pose @ np.array([p.bounds[i][0], p.bounds[j][1], p.bounds[k][2], 1.0]))[:3] for i in (0, 1) for j in (0, 1) for k in (0, 1)] for p, _mat in parts]).reshape(-1, 3)
        lo, hi = ends.min(axis=0), ends.max(axis=0)
        mid, half = (lo + hi) / 2, max(hi[0] - lo[0], hi[2] - lo[2]) / 2 * 1.04
        far = half / math.tan(math.radians(9.0))
        cam = Camera(position=(mid[0], mid[1] + far, mid[2]), target=tuple(mid), up=(0.0, 0.0, -1.0), fov=18.0, near=far * 0.4, far=far * 2.0)
        lamp = PointLight((mid[0] - 1.1 * half, mid[1] + 3.0 * half, mid[2] - 1.6 * half), (255, 244, 226), 26.0 * half * half, 12.0 * half, soft=0.4 * half)
        seen = self._shot(cam, env, [lamp], [(p, mat, pose) for p, mat in parts])
        white = self._shot(cam, env, [], [(p, self.mask, pose) for p, _mat in parts])[..., :3].max(axis=2).astype(np.float32)
        there = np.clip(white / max(1.0, float(white.max())), 0.0, 1.0) ** 2.0
        out = np.zeros((SIZE, SIZE, 4), np.uint8)
        out[..., :3] = np.clip(_grown(seen[..., :3], there > 0.97), 0, 255)
        out[..., 3] = np.round(there * 255)
        rows, cols = np.nonzero(there.max(axis=1) > 0.05)[0], np.nonzero(there.max(axis=0) > 0.05)[0]
        n = min(SIZE, max(int(rows[-1] - rows[0]), int(cols[-1] - cols[0])) + 7) if len(rows) else SIZE           # (the square it fills)
        top, left = (int(np.clip((e[0] + e[-1] + 1 - n) // 2, 0, SIZE - n)) if len(e) else 0 for e in (rows, cols))
        texture = self.ctx.texture((n, n), 4, np.ascontiguousarray(out[top:top + n, left:left + n]).tobytes())
        texture.build_mipmaps()
        texture.filter = (self.ctx.LINEAR_MIPMAP_LINEAR, self.ctx.LINEAR)
        texture.repeat_x = texture.repeat_y = False
        self._made[self._key(name, place)] = texture

    def _shot(self, cam, env, lights, parts) -> np.ndarray:
        """From the top down, like any other picture."""
        ctx = self.ctx
        if self._studio is None:
            self._studio = Renderer3D(ctx, (SIZE, SIZE), shadow_size=16, cascades=0, ssao=False), Frame(ctx, (SIZE, SIZE))
        r, frame = self._studio
        frame.post = {**DEFAULT_POST, **art3d.POST, "vignette": 0.0, "bloom": 0.0, "exposure": 1.15}
        r.begin(cam, env, lights=lights)
        for mesh, mat, pose in parts:
            r.draw(mesh, mat, pose)
        texture = ctx.texture((SIZE, SIZE), 4)
        target = ctx.framebuffer([texture])
        frame.begin()
        r.render(frame)
        frame.end(target)
        img = np.frombuffer(target.read(components=4), np.uint8).reshape(SIZE, SIZE, 4)[::-1].copy()
        target.release()
        texture.release()
        return img

    def release(self) -> None:
        for thing in (*self._made.values(), *(self._studio or ())):
            thing.release()
        self._made, self._studio = {}, None

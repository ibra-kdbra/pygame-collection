"""Light that comes through something coloured: a stained-glass window, a paper screen, leaves.

A ``Stain`` is a picture on a flat pane somewhere in the scene. The sun's light takes on its colours wherever it has come through
it, on whatever it falls and in the air on its way there (``Renderer3D.beams``), and the further it has come, the softer it gets:

    window = Stain(ctx, (400, 200), corner=(-1.0, 1.0, 0.0), right=(2.0, 0.0, 0.0), up=(0.0, 1.0, 0.0))
    window.write(colours)                                # H x W x 3, linear, the top row first: 1 lets everything through
    renderer.stain = window

Whatever holds the pane casts a shadow as ever; the pane itself must not (``Material.casts_shadow``).
"""

from __future__ import annotations

import math

import numpy as np


class Stain:
    def __init__(self, ctx, size, corner, right, up, soft: float = 0.012):
        """``size``: the picture's, in pixels. ``corner`` is the pane's lower left one seen from inside, ``right`` and ``up`` its
        edges. ``soft``: how much light spreads on its way, as a share of how far it has come (the sun's own width is 0.009)."""
        self.size = w, h = int(size[0]), int(size[1])
        self.texture = ctx.texture((w, h), 3, dtype="f2")
        self.texture.repeat_x = self.texture.repeat_y = False
        self.levels = max(1, int(math.log2(max(w, h))))
        self.texture.build_mipmaps(0, self.levels)
        self.texture.filter = (ctx.LINEAR_MIPMAP_LINEAR, ctx.LINEAR)
        corner, right, up = (np.asarray(v, np.float64) for v in (corner, right, up))
        inside = np.cross(right, up)
        inside /= np.linalg.norm(inside)
        self.plane = (*(float(v) for v in inside), -float(inside @ corner))
        across, high = right / (right @ right), up / (up @ up)
        self.across = (*(float(v) for v in across), -float(across @ corner))
        self.high = (*(float(v) for v in high), -float(high @ corner))
        self.blur = float(soft) * w / float(np.linalg.norm(right))         # texels that the light spreads over for each metre
        self.write(np.ones((h, w, 3), np.float32))

    def write(self, colours) -> None:
        """What the pane does to light now: H x W x 3, linear, the top row first."""
        c = np.asarray(colours, np.float16)
        if c.shape != (self.size[1], self.size[0], 3):
            raise ValueError(f"expected {self.size[1]} x {self.size[0]} x 3, not {c.shape}")
        self.texture.write(c[::-1].tobytes())
        self.texture.build_mipmaps(0, self.levels)

    def release(self) -> None:
        self.texture.release()

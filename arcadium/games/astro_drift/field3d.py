"""The field as a place: a stretch of sky without an edge, seen from above.

What leaves on one side comes in on the other, so the sky repeats itself in every direction. The picture shows a little more of it
than the field: past the edge is what is about to come round, darker the further off it is, so that nobody takes it for something
to steer round now. ``copies`` finds every place where a thing is to be seen.

One metre is 40 of the game's pixels. The field lies in the x-z plane at height 0, x to the right and z towards the player.
"""

from __future__ import annotations

import numpy as np

from ...config import HEIGHT, WIDTH

METRE = 40.0
W, D = WIDTH / METRE, HEIGHT / METRE                 # 32 x 18 metres
SURE = 48.0                                          # pixels past the edge up to which a thing looks as it does inside: no rock is bigger than that,
SHADE = 96.0                                         # so whatever can touch you is in full light; over this many more it goes dark,
FAR = 0.2                                            # down to this share of its light


def place(x, y) -> tuple:
    """Where a point of the field is, in metres."""
    return (x - WIDTH / 2) / METRE, (y - HEIGHT / 2) / METRE


def back(x, z) -> tuple:
    """And a place in the game's pixels."""
    return x * METRE + WIDTH / 2, z * METRE + HEIGHT / 2


def light(x, y) -> np.ndarray:
    """How bright a thing at these pixels is to be (1: as it is, down to ``FAR``)."""
    x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
    out = np.hypot(np.maximum(np.maximum(-x, x - WIDTH), 0.0), np.maximum(np.maximum(-y, y - HEIGHT), 0.0))
    k = np.clip((out - SURE) / SHADE, 0.0, 1.0)
    return 1.0 - (1.0 - FAR) * k * k * (3 - 2 * k)


def copies(x, y, r, view, sideways: bool = True) -> tuple:
    """Where things at pixels (x, y), ``r`` in radius, are to be seen in ``view`` (left, top, right, bottom, in pixels):
    (which thing, x, y, light) of each place. The thing itself comes first, then what the sky repeats of it. Saucers come and go
    at the sides instead of coming round there: for them ``sideways`` is off."""
    x, y, r = (np.atleast_1d(np.asarray(v, np.float64)) for v in (x, y, r))
    r = np.broadcast_to(r, x.shape)
    left, top, right, bottom = view
    i = np.arange(int(np.floor(left / WIDTH)) - 1, int(np.ceil(right / WIDTH)) + 1) if sideways else np.zeros(1, int)
    j = np.arange(int(np.floor(top / HEIGHT)) - 1, int(np.ceil(bottom / HEIGHT)) + 1)
    shift = np.array(sorted(((a * WIDTH, b * HEIGHT) for a in i for b in j), key=lambda s: abs(s[0]) + abs(s[1])), np.float64)
    px, py = x[None] + shift[:, :1], y[None] + shift[:, 1:]
    seen = (px + r > left) & (px - r < right) & (py + r > top) & (py - r < bottom)
    seen[0] = True                                   # (itself, wherever it is)
    which = np.nonzero(seen)
    px, py = px[which], py[which]
    return which[1], px, py, light(px, py)

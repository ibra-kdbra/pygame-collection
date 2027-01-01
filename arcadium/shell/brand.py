"""The mark and the colours of the interface."""

from __future__ import annotations

import math

from . import kit

INK = (14, 15, 19)                                                   # words on white
PANEL = (20, 21, 27)
TEXT, DIM, FAINT = (246, 246, 249), (190, 193, 204), (148, 152, 166)  # words on the dark
LAMP = (255, 190, 104)                                               # what is on: a switch, a trophy, the light in the mark
FONT = "ui-"                                                         # the interface's own family (``engine.text``)


def draw_mark(c, x: float, y: float, size: float, ink=TEXT, sun=LAMP) -> None:
    """The mark: a stage arch that is an A, with a light inside. ``x``, ``y`` is its top left corner."""
    w, t = size * 0.78, max(2.2, size * 0.17)
    r, cx = w / 2, x + w / 2
    c.arc(cx, y + r, r, t, math.pi, math.tau, ink)
    for s in (-1, 1):
        c.rect(cx + s * (r - t / 2) - t / 2, y + r, t, size - r, ink)
    c.rect(x, y + size * 0.68, w, t, ink)
    c.circle(cx, y + size * 0.42, size * 0.13, sun)


def lamp(c, x: float, y: float, r: float, on: float, a: float) -> None:
    """The light in the mark, used as a sign: what is earned, played or chosen is lit, everything else is dark."""
    if on > 0.01:
        c.glow(x, y, r * 3.4, (255, 176, 84, round(95 * on * a)), softness=r * 3.2)
    c.circle(x, y, r, kit.alpha(kit.mix((58, 61, 73), (255, 205, 132), on), a), border=max(1.5, r * 0.16),
             border_color=kit.alpha(kit.mix((112, 116, 131), (255, 236, 204), on), a))

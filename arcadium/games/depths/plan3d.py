"""Ember Depths' floors as plans: the small one in the corner, the big one, and all ten of them when a run is over.

A plan shows what you have seen and nothing else. Where you stopped short of something still dark, the floor has a paler edge:
that is where there is more to be found. A chest is marked as a chest, whatever it is.
"""

from __future__ import annotations

import numpy as np

from . import data, dungeon

W, H = dungeon.W, dungeon.H
TINTS = {"undercroft": (214, 196, 164), "hollow": (226, 142, 116), "sunken": (124, 200, 198), "ember": (255, 144, 88)}
OIL, GOODS, CHEST, FOE, YOU, WAY = (255, 178, 70), (150, 214, 255), (255, 222, 120), (255, 84, 84), (110, 176, 255), (255, 255, 255)
LEGEND = (("you", "You"), ("way", "Stairs"), ("oil", "Oil"), ("chest", "Chest"), ("goods", "Other finds"), ("foe", "Creatures"), ("more", "Not explored yet"))


def known(explored) -> np.ndarray:
    return np.frombuffer(bytes(explored), np.uint8).reshape(H, W) > 0


def edge(open_, seen) -> np.ndarray:
    """The tiles you can stand on that have something you have not seen beside them."""
    dark = ~np.pad(seen, 1, constant_values=True)
    return open_ & seen & (dark[:-2, 1:-1] | dark[2:, 1:-1] | dark[1:-1, :-2] | dark[1:-1, 2:])


def paint(floor, explored, tint, visible=(), more: bool = True) -> np.ndarray:
    """What is known of a floor, a dot to a tile (RGBA)."""
    tiles, seen = np.frombuffer(bytes(floor.tiles), np.uint8).reshape(H, W), known(explored)
    open_ = tiles != dungeon.WALL
    img = np.zeros((H, W, 4), np.uint8)
    img[seen & ~open_] = (*(int(v * 0.5) for v in tint), 84)
    img[seen & open_] = (*tint, 118)
    if more:
        img[edge(open_, seen)] = (*(int(v + (255 - v) * 0.55) for v in tint), 226)
    for x, y in visible:
        if open_[y, x]:
            img[y, x] = (255, 226, 176, 206)
    return img


def things(w, halls_stairs) -> list:
    """What is marked on the plan of the floor you are on, the most important last: (kind, x, y)."""
    seen = lambda x, y: w.explored[y * W + x]  # noqa: E731
    out = [({"oil": "oil", "chest": "chest"}.get(it.k, "goods"), x, y) for (x, y), it in w.items.items() if it.k != "gold" and seen(x, y)]
    out += [("chest", m.x, m.y) for m in w.mons if m.alive and m.disguised and seen(m.x, m.y)]
    out += [("way", x, y) for kind, x, y in halls_stairs if kind != "landing" and seen(x, y)]
    out += [("foe", m.x, m.y) for m in w.mons if m.alive and not m.disguised and w.monster_visible(m)]
    return [*out, ("you", w.px, w.py)]


def mark(c, kind: str, x: float, y: float, k: float, a: float) -> None:
    """One of them. ``k``: 1 where a tile is five points wide. No two have the same shape and colour."""
    ink = lambda rgb: (*rgb, int(255 * a))  # noqa: E731
    k = max(0.75, k)
    if kind == "way":
        c.rect(x - 4.5 * k, y - 4.5 * k, 9 * k, 9 * k, ink(WAY), radius=2 * k)
    elif kind == "chest":
        c.rect(x - 3.6 * k, y - 2.8 * k, 7.2 * k, 5.6 * k, ink(CHEST), radius=1.2 * k)
    elif kind == "goods":
        c.rect(x - 2.4 * k, y - 2.4 * k, 4.8 * k, 4.8 * k, ink(GOODS), rotation=0.785)
    elif kind == "oil":
        c.circle(x, y, 3.2 * k, ink(OIL))
    elif kind == "foe":
        c.circle(x, y, 3.8 * k, ink(FOE), border=1.0 * k, border_color=(40, 4, 4, int(255 * a)))
    elif kind == "more":
        c.rect(x - 3 * k, y - 3 * k, 6 * k, 6 * k, (240, 232, 218, int(226 * a)))
    else:
        c.circle(x, y, 5.0 * k, ink(YOU), border=1.3 * k, border_color=ink((255, 255, 255)))


def all_floors(w) -> list:
    """What is known of each of the ten floors: (floor, what you have seen of it), or None where you have not been."""
    left = {depth: (f["floor"], f["explored"]) for depth, f in w.floors.items()} | {w.depth: (w.floor, w.explored)}
    return [left.get(depth) for depth in range(1, data.MAX_DEPTH + 1)]

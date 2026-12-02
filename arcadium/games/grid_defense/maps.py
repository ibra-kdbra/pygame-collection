"""Circuit Siege maps: fixed enemy lanes on a 22x15 board.

Lanes are lists of corner points in cell coordinates. A corner outside the
board (column -1, row 15 ...) marks where enemies enter or leave. Lanes of one
map may share their tail (merging paths) or their head (a fork).
"""

from __future__ import annotations

import random

from .data import CELL, COLS, ROWS


def _cells(lane) -> set[tuple[int, int]]:
    out = set()
    for (ax, ay), (bx, by) in zip(lane, lane[1:], strict=False):
        if ax != bx and ay != by:
            raise ValueError("lane segments must be orthogonal")
        for c in range(min(ax, bx), max(ax, bx) + 1):
            for r in range(min(ay, by), max(ay, by) + 1):
                if 0 <= c < COLS and 0 <= r < ROWS:
                    out.add((c, r))
    return out


def _obstacles(seed: int, path: set, count: int):
    """Seeded chips placed only where no tower spot touching the path is lost."""
    rnd = random.Random(seed)
    near = set()
    for c, r in path:
        for dc in range(-1, 2):
            for dr in range(-1, 2):
                near.add((c + dc, r + dr))
    taken = set()
    out = []
    shapes = [(2, 1), (1, 2), (2, 2), (3, 1), (1, 1)]
    tries = 0
    while len(out) < count and tries < 400:
        tries += 1
        w, h = rnd.choice(shapes)
        c, r = rnd.randrange(0, COLS - w + 1), rnd.randrange(0, ROWS - h + 1)
        cells = {(c + i, r + j) for i in range(w) for j in range(h)}
        halo = {(x + dx, y + dy) for x, y in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        if cells & near or halo & taken:
            continue
        taken |= cells
        out.append((c, r, w, h, f"U{len(out) + 1}"))
    return out


_DEFS = [
    dict(
        id="boot", hp=0.9, name="Boot Sector", difficulty=1, money=190, seed=11, chips=5,
        blurb="One winding trace. A gentle first board for learning the ropes.",
        lanes=[[(-1, 2), (5, 2), (5, 7), (2, 7), (2, 12), (10, 12), (10, 5), (15, 5), (15, 10), (19, 10), (19, 3),
                (22, 3)]],
    ),
    dict(
        id="twinbus", hp=1.0, name="Twin Bus", difficulty=2, money=210, seed=23, chips=5,
        blurb="Two lanes merge into one. Guard the junction and the long tail.",
        lanes=[[(-1, 2), (6, 2), (6, 7), (12, 7), (17, 7), (17, 2), (22, 2)],
               [(12, 15), (12, 7), (17, 7), (17, 2), (22, 2)]],
    ),
    dict(
        id="spiral", hp=1.05, name="Spiral Trace", difficulty=2, money=200, seed=31, chips=4,
        blurb="A tight spiral toward the core. Towers in the narrow gaps cover two passes at once.",
        lanes=[[(-1, 1), (20, 1), (20, 13), (1, 13), (1, 3), (18, 3), (18, 11), (3, 11), (3, 5), (16, 5), (16, 9),
                (5, 9), (5, 7), (12, 7)]],
    ),
    dict(
        id="fork", hp=1.1, name="Fork & Join", difficulty=2, money=210, seed=47, chips=5,
        blurb="Enemies alternate between two branches that rejoin before the exit.",
        lanes=[[(-1, 7), (4, 7), (4, 2), (12, 2), (12, 7), (17, 7), (17, 12), (22, 12)],
               [(-1, 7), (4, 7), (4, 12), (12, 12), (12, 7), (17, 7), (17, 12), (22, 12)]],
    ),
    dict(
        id="parallel", hp=1.15, name="Parallel Lines", difficulty=3, money=230, seed=59, chips=4,
        blurb="Two separate lanes, two exits. Leaks on either side cost lives.",
        lanes=[[(-1, 2), (19, 2), (19, 5), (-1, 5)],
               [(22, 12), (2, 12), (2, 9), (22, 9)]],
    ),
    dict(
        id="mainframe", hp=1.3, name="Mainframe", difficulty=3, money=240, seed=71, chips=4,
        blurb="Three feeds converge on one trunk. Hard, fast and crowded.",
        lanes=[[(-1, 2), (6, 2), (6, 7), (10, 7), (16, 7), (16, 12), (20, 12), (20, 2), (22, 2)],
               [(-1, 12), (6, 12), (6, 7), (10, 7), (16, 7), (16, 12), (20, 12), (20, 2), (22, 2)],
               [(10, -1), (10, 7), (16, 7), (16, 12), (20, 12), (20, 2), (22, 2)]],
    ),
]

ENDLESS_DEF = dict(
    id="overclock", hp=1.0, name="Overclock", difficulty=3, money=260, seed=83, chips=5,
    blurb="A huge five-pass serpent. Survive as many waves as you can.",
    lanes=[[(-1, 1), (20, 1), (20, 4), (1, 4), (1, 7), (20, 7), (20, 10), (1, 10), (1, 13), (22, 13)]],
)


def _build(d: dict) -> dict:
    path = set()
    for lane in d["lanes"]:
        path |= _cells(lane)
    out = dict(d)
    out["path"] = path
    out["obstacles"] = _obstacles(d["seed"], path, d["chips"])
    blocked = set()
    for c, r, w, h, _label in out["obstacles"]:
        blocked |= {(c + i, r + j) for i in range(w) for j in range(h)}
    out["blocked"] = blocked
    # pixel polylines (grid-local) with one extra cell of lead-in/out off the board
    out["lane_px"] = [[(x * CELL + CELL // 2, y * CELL + CELL // 2) for x, y in lane] for lane in d["lanes"]]
    return out


MAPS = [_build(d) for d in _DEFS]
ENDLESS_MAP = _build(ENDLESS_DEF)
ALL_MAPS = MAPS + [ENDLESS_MAP]


def by_id(map_id: str) -> dict:
    for m in ALL_MAPS:
        if m["id"] == map_id:
            return m
    return MAPS[0]

"""Handcrafted obstacle layouts for Maze mode (28 x 18 board).

Each layout is a list of (x, y, w, h) rectangles; ``mirror`` copies the shapes
rotated by 180 degrees so every layout is fair from both sides. The centre of
the board stays free so a new run can always start there.
"""

COLS, ROWS = 28, 18

_RAW = [
    # 0: four pillars and two bars
    dict(rects=[(5, 3, 2, 2), (11, 4, 6, 1)], mirror=True),
    # 1: broken ceilings
    dict(rects=[(3, 3, 8, 1), (17, 5, 8, 1), (13, 3, 1, 4)], mirror=True),
    # 2: a ring with gates
    dict(rects=[(7, 4, 5, 1), (7, 5, 1, 3), (7, 10, 1, 3)], mirror=True),
    # 3: stairs
    dict(rects=[(2, 2, 3, 1), (5, 3, 3, 1), (8, 4, 3, 1), (11, 5, 3, 1)], mirror=True),
    # 4: rooms
    dict(rects=[(13, 0, 2, 5), (3, 6, 6, 1), (3, 7, 1, 2), (20, 4, 5, 1)], mirror=True),
]


def _build():
    out = []
    for item in _RAW:
        cells = set()
        for x, y, w, h in item["rects"]:
            for i in range(w):
                for j in range(h):
                    cells.add((x + i, y + j))
                    if item["mirror"]:
                        cells.add((COLS - 1 - (x + i), ROWS - 1 - (y + j)))
        # keep the spawn area around the board centre clear
        cells = {c for c in cells if not (9 <= c[0] <= 18 and 6 <= c[1] <= 11)}
        out.append(frozenset(cells))
    return out


LAYOUTS = _build()

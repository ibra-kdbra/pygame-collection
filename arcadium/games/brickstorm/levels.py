"""Brickstorm stages: 20 handcrafted ASCII layouts plus a generator for Endless mode.

Legend (13 columns per row)::

    .      empty
    a..h   normal brick, one hit (colour index 0-7)
    2 / 3  tough brick, two / three hits
    M      metal, indestructible
    X      explosive, blows up its neighbours

``slide`` maps a row index to a direction (+1 / -1). The whole row glides side
to side; the swing is clamped to the free space beside the row's bricks.
"""

from __future__ import annotations

import random

COLS = 13
COLOR_LETTERS = "abcdefgh"

LEVELS: list[dict] = [
    {"name": "Warm Up", "rows": [
        ".............",
        "..aaaaaaaaa..",
        "..bbbbbbbbb..",
        "..ccccccccc..",
        "..ddddddddd..",
    ]},
    {"name": "Chevron", "rows": [
        ".............",
        "a...........a",
        "ba.........ab",
        "cba.......abc",
        "dcba.....abcd",
        ".dcba...abcd.",
        "..dcba.abcd..",
        "...dcbabcd...",
    ]},
    {"name": "Plating", "rows": [
        ".............",
        "2222222222222",
        ".aaaaaaaaaaa.",
        ".bbbbbbbbbbb.",
        ".ccccccccccc.",
        "..ddddddddd..",
        "...eeeeeee...",
    ]},
    {"name": "Gatehouse", "rows": [
        ".............",
        "M....aaa....M",
        "M...bbbbb...M",
        "M..ccccccc..M",
        "M.2ddddddd2.M",
        "M..eeeeeee..M",
        "M...fffff...M",
        "M...........M",
    ]},
    {"name": "Powder Keg", "rows": [
        ".............",
        "aaaaaXaaaaaaa",
        "bbbbbbbXbbbbb",
        "cccXcccccccXc",
        "dddddddddddd.",
        ".eeXeeeeXeeee",
        "..ffffffffff.",
    ]},
    {"name": "Checkerboard", "rows": [
        ".............",
        "a.b.c.d.c.b.a",
        ".2.a.2.a.2.a.",
        "b.c.d.e.d.c.b",
        ".a.2.a.2.a.2.",
        "c.d.e.f.e.d.c",
        ".............",
    ]},
    {"name": "Diamond", "rows": [
        ".............",
        "......a......",
        ".....bbb.....",
        "....ccccc....",
        "...ddd3ddd...",
        "..eeee3eeee..",
        "...fff3fff...",
        "....ggggg....",
        ".....hhh.....",
        "......a......",
    ]},
    {"name": "Conveyor", "slide": {1: 1, 2: -1, 3: 1, 4: -1}, "rows": [
        ".............",
        "..aaaaaaaaa..",
        "..bbbbbbbbb..",
        "..ccccccccc..",
        "..ddddddddd..",
        ".............",
        "....2222222..",
    ]},
    {"name": "Tide Line", "rows": [
        ".............",
        "aa...aa...aa.",
        "bbb.bbbb.bbbb",
        "2cccccccccccc",
        ".dddd.dd.dddd",
        "..eee.ee..ee.",
        "...ff...ff...",
        ".............",
        "M.M.M.M.M.M.M",
    ]},
    {"name": "Fortress", "rows": [
        ".............",
        "M.M.M.M.M.M.M",
        "MMMMMMMMMMMMM",
        "M.2222222222M",
        "M.2aaXXaa2.2M",
        "M.2aXccXa2.2M",
        "M.2aaXXaa2.2M",
        "M.2222222222M",
        "MM...MMM...MM",
    ]},
    {"name": "Hourglass", "slide": {5: 1, 6: -1}, "rows": [
        ".............",
        ".aaaaaaaaaaa.",
        "..bbbbbbbbb..",
        "...ccccccc...",
        "....ddddd....",
        ".....e3e.....",
        ".....f3f.....",
        "....ggggg....",
        "...hhhhhhh...",
        "..aaaaaaaaa..",
    ]},
    {"name": "Staircase", "slide": {2: 1, 4: -1, 6: 1}, "rows": [
        ".............",
        "aaaa.........",
        "..bbbb.......",
        "....cccc.....",
        "......dddd...",
        "........eeee.",
        "..M.........M",
        "2222.....2222",
    ]},
    {"name": "Crosshair", "rows": [
        ".............",
        ".....aaa.....",
        ".....bbb.....",
        ".....ccc.....",
        "aMbbcXcbbMdd.",
        "ddddeXeedddd.",
        ".....fff.....",
        ".....ggg.....",
        ".....hhh.....",
    ]},
    {"name": "Honeycomb", "slide": {3: 1, 5: -1}, "rows": [
        ".............",
        "..a.b.c.d.a..",
        ".bbc.d.d.cbb.",
        "..2.e.e.e.2..",
        ".dd.f.f.f.dd.",
        "..2.g.g.g.2..",
        ".ee.h.h.h.ee.",
        "..a.b.c.b.a..",
    ]},
    {"name": "Minefield", "rows": [
        ".............",
        "aXabXbcXcdXdX",
        "bbbbbbbbbbbbb",
        "cXcdXdeXefXfe",
        "ddddddddddddd",
        ".Xe.Xf.Xg.Xh.",
        "2.2.2.2.2.2.2",
    ]},
    {"name": "Spiral", "rows": [
        ".............",
        ".aaaaaaaaaaa.",
        ".b.........b.",
        ".b.cccccc3.b.",
        ".b.d.....d.b.",
        ".b.d.eee.d.b.",
        ".b.d.....d.b.",
        ".b.3ffffff.b.",
        ".b.........b.",
        ".gggggggg.hhh",
    ]},
    {"name": "Twin Towers", "slide": {1: 1, 2: -1}, "rows": [
        ".............",
        "..aa.....bb..",
        "..aa.....bb..",
        ".M2222.2222M.",
        ".MccccMccccM.",
        ".MddddMddddM.",
        ".MeeeeMeeeeM.",
        ".MffffMffffM.",
        ".MXXXX.XXXXM.",
    ]},
    {"name": "Zipper", "slide": {1: 1, 2: -1, 3: 1, 4: -1, 5: 1, 6: -1}, "rows": [
        ".............",
        "..M.aaaaaa...",
        "...bbbbbb.M..",
        "..M.cccccc...",
        "...dddddd.M..",
        "..M.2eeee2...",
        "...2ffff2.M..",
        ".............",
    ]},
    {"name": "Crown", "rows": [
        ".............",
        "a.a...a...a.a",
        "aaa..aaa..aaa",
        "bbbbbbbbbbbbb",
        "c3ccXcc3ccXc3",
        "dddddddddddd.",
        ".MMM..M..MMM.",
        ".............",
        "..2.2.2.2.2..",
    ]},
    {"name": "Storm Core", "slide": {2: 1, 3: -1, 9: -1, 10: 1}, "rows": [
        ".............",
        "M.XXXXXXXXX.M",
        "..aaaaaaaaa..",
        "..b2222222b..",
        "..b2cccccc2..",
        "MMb2c333c2bMM",
        "..b2cccccc2..",
        "..b2222222b..",
        "..bbbbbbbbb..",
        "..XXXXXXXXX..",
        "..2.2.2.2.2..",
    ]},
]

THEMES = [
    ("Cobalt", (22, 40, 92), (12, 18, 44)),
    ("Ember", (88, 36, 40), (36, 14, 24)),
    ("Jade", (16, 76, 70), (8, 30, 40)),
    ("Violet", (62, 36, 110), (24, 14, 54)),
    ("Storm", (40, 52, 74), (14, 18, 34)),
]


def theme_for(stage: int):
    """Backdrop colours cycle every four stages."""
    return THEMES[((stage - 1) // 4) % len(THEMES)]


def parse(rows: list[str]) -> list[tuple[int, int, str, int, int]]:
    """Turn ASCII rows into ``(col, row, kind, hp, colour)`` tuples."""
    out = []
    for r, line in enumerate(rows):
        for c, ch in enumerate(line[:COLS]):
            if ch == ".":
                continue
            if ch in COLOR_LETTERS:
                out.append((c, r, "n", 1, COLOR_LETTERS.index(ch)))
            elif ch in "23":
                out.append((c, r, "t", int(ch), (c + r) % 8))
            elif ch == "M":
                out.append((c, r, "m", 99, 0))
            elif ch == "X":
                out.append((c, r, "x", 1, 0))
    return out


def get_stage(n: int, endless: bool = False, seed: int = 0) -> dict:
    """Return ``{"name", "rows", "slide"}`` for campaign stage n (1-20) or an endless stage."""
    if not endless and 1 <= n <= len(LEVELS):
        lv = LEVELS[n - 1]
        return {"name": lv["name"], "rows": lv["rows"], "slide": lv.get("slide", {})}
    return generate(n, seed)


def generate(n: int, seed: int = 0) -> dict:
    """Procedural stage: mirrored patterns whose toughness and chaos grow with n."""
    rnd = random.Random(seed * 7919 + n * 104729)
    nrows = min(11, 5 + n // 2)
    half = (COLS + 1) // 2
    style = rnd.choice(("stripes", "noise", "bands", "diamond", "stairs"))
    tough_p = min(0.45, 0.06 + n * 0.02)
    metal_p = min(0.14, 0.015 * (n - 2)) if n > 2 else 0.0
    bomb_p = min(0.12, 0.02 + n * 0.006)
    gap = rnd.choice((0.0, 0.1, 0.2))
    grid: list[list[str]] = []
    for r in range(nrows):
        row = []
        for c in range(half):
            if style == "stripes":
                on = (r % 3) != 2 or c % 2 == 0
            elif style == "noise":
                on = rnd.random() > 0.28
            elif style == "bands":
                on = (c + r // 2) % 4 != 3
            elif style == "diamond":
                on = abs(c - (half - 1)) + abs(r - nrows // 2) <= half - 1 + (nrows // 4)
            else:
                on = c >= r // 2 - 1
            if rnd.random() < gap:
                on = False
            if not on:
                row.append(".")
                continue
            roll = rnd.random()
            if roll < bomb_p:
                row.append("X")
            elif roll < bomb_p + metal_p and r > 0:
                row.append("M")
            elif roll < bomb_p + metal_p + tough_p:
                row.append("3" if rnd.random() < min(0.5, n * 0.03) else "2")
            else:
                row.append(COLOR_LETTERS[(r + (c if style == "stripes" else 0)) % 8])
        grid.append(row)
    rows = []
    for row in grid:
        full = row + row[-2::-1]
        rows.append("".join(full)[:COLS])
    if not any(ch not in ".M" for line in rows for ch in line):
        rows[0] = "aaaaaaaaaaaaa"
    slide = {}
    if n >= 4:
        for r in range(1, nrows):
            if rnd.random() < min(0.6, 0.12 + n * 0.03):
                slide[r] = rnd.choice((-1, 1))
    return {"name": f"Storm {n}", "rows": rows, "slide": slide}

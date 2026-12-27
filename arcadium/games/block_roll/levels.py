"""Tumble Block levels (ASCII). Every level is checked by a breadth-first solver; ``par`` is its optimal move count.

Each place gets harder from level to level, as measured by ``tools/tumble_block_playtest.py``.

Legend: S start, G goal, # tile, f fragile (breaks under the upright block), a b c soft switches,
A B C hard switches (upright only), 1 2 3 bridge tiles of groups 1-3, T teleporter (splits the upright block
into two cubes that appear on p and q).
"""

from .rules import Level

_RAW = [
    # (name, world, grid, par, the number its lake is made from)
    ('First Roll', 0, """
####
S##G
####
""", 2, 0),
    ('Little Bend', 0, """
G##
###
###
##S
###
###
###
###
""", 4, 1),
    ('Stepping Stones', 0, """
.##S#
#####
#####
.####
.##G#
""", 5, 2),
    ('Clover Path', 0, """
####..
###S##
.#####
.####G
..####
""", 6, 3),
    ('Lazy River', 0, """
#G######
########
###.#S#.
###.....
""", 9, 4),
    ('Hilltop Loop', 0, """
######
#G####
##.#S#
#####.
#####.
""", 11, 5),
    ('Brittle Bridge', 1, """
###S
f###
#ff#
###f
.G##
.##.
""", 7, 6),
    ('Lantern Walk', 1, """
..##11
.###1G
####11
S#####
...###
...a##
...###
""", 10, 9),
    ('Moth Crossing', 1, """
##ff###
##f##a#
G#11##.
..11##.
..11S#.
..##...
""", 10, 10),
    ('Twilight Switch', 1, """
.#11#S#
##11a##
G#11###
.######
""", 7, 7),
    ('Hollow Steps', 1, """
..f##f#
..#####
fG###..
##f....
#####f#
f##f##S
""", 12, 11),
    ('Cracked Ridge', 1, """
#####
G##f#
###f#
..#f#
..##f
..Sf#
..#f#
""", 9, 8),
    ('Aurora Span', 2, """
#G#..#a##
###..####
###.....#
###A111##
.###111#S
....####.
""", 14, 17),
    ('Thin Ice Relay', 2, """
...#f#
...###
...1G#
S##1fa
##f1##
.##f##
.#####
""", 14, 16),
    ('Snowdrift', 2, """
G1####
11####
11A###
######
####S#
###...
""", 13, 14),
    ('Glacier Gate', 2, """
####G#
#B#11#
..#11#
######
##A#2#
###S2.
#####.
""", 13, 15),
    ('Frozen Pair', 2, """
S.##11#
#.##11#
####A##
##a####
#G.....
""", 12, 13),
    ('Ice Latch', 2, """
S#####
A#####
######
..111#
..####
..##G#
""", 9, 12),
    ('Split Second', 3, """
..........####
S#####....####
###T##..#####p
..##....#q####
..........#G#.
""", 8, 18),
    ('Mirror Twins', 3, """
.....###p##
T##..#####q
#S#....####
###....####
###.....#G#
""", 12, 19),
    ('Double Take', 3, """
.##.........
###..#######
S#T..##q####
###....G####
..........##
..........#p
""", 17, 22),
    ('Pixel Drift', 3, """
......#####G#
......######p
......###....
......###....
###T..###....
##S#...q#....
####.........
.##..........
""", 16, 20),
    ('Fracture', 3, """
f#S......##p
#f#...fG####
###...##q##f
##....###f#f
#T........##
..........##
""", 19, 21),
    ('Grand Merge', 3, """
..........####
.......#####fp
###....q###ff.
##ST#..#####f.
#####..#G.....
""", 19, 23),
]

LEVELS: list[Level] = []
PARS: list[int] = []
for _name, _world, _grid, _par, _lake in _RAW:
    LEVELS.append(Level(_name, _grid, _world, lake=_lake))
    PARS.append(_par)

# Saves know levels by their number. These are the numbers from before the levels were put in order (they were counted like
# their lakes), and the clay in Fracture that now has to be crossed costs four moves more.
ORDER = 2
MOVED = {lv.lake: i for i, lv in enumerate(LEVELS)}
LONGER = {"Fracture": 4}


def carried_over(old: dict) -> dict:
    """What was won on each level ({"number": {"moves", "stars"}}) in the order before: the same, with the level it belongs to."""
    out = {}
    for was, now in MOVED.items():
        if isinstance(won := old.get(str(was)), dict):
            more = LONGER.get(LEVELS[now].name, 0)
            out[str(now)] = {**won, "moves": won["moves"] + more} if more and isinstance(won.get("moves"), int) else won
    return out


def open_before(old: dict) -> list[int]:
    """The levels that were open in the order before, by their numbers now: the first, and each one after a level that was won."""
    def won(i: int) -> bool:
        e = old.get(str(i))
        return isinstance(e, dict) and isinstance(e.get("stars"), int) and e["stars"] > 0
    return sorted(now for was, now in MOVED.items() if was == 0 or won(was - 1))

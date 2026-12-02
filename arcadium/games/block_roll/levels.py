"""Tumble Block levels (ASCII). Every level is checked by a breadth-first solver; ``par`` is its optimal move count.

Legend: S start, G goal, # tile, f fragile (breaks under the upright block), a b c soft switches,
A B C hard switches (upright only), 1 2 3 bridge tiles of groups 1-3, T teleporter (splits the upright block
into two cubes that appear on p and q).
"""

from .rules import Level

_RAW = [
    # (name, world, grid, par)
    ('First Roll', 0, """
####
S##G
####
""", 2),
    ('Little Bend', 0, """
G##
###
###
##S
###
###
###
###
""", 4),
    ('Stepping Stones', 0, """
.##S#
#####
#####
.####
.##G#
""", 5),
    ('Clover Path', 0, """
####..
###S##
.#####
.####G
..####
""", 6),
    ('Lazy River', 0, """
#G######
########
###.#S#.
###.....
""", 9),
    ('Hilltop Loop', 0, """
######
#G####
##.#S#
#####.
#####.
""", 11),
    ('Brittle Bridge', 1, """
###S
f###
#ff#
###f
.G##
.##.
""", 7),
    ('Twilight Switch', 1, """
.#11#S#
##11a##
G#11###
.######
""", 7),
    ('Cracked Ridge', 1, """
#####
G##f#
###f#
..#f#
..##f
..Sf#
..#f#
""", 9),
    ('Lantern Walk', 1, """
..##11
.###1G
####11
S#####
...###
...a##
...###
""", 10),
    ('Moth Crossing', 1, """
##ff###
##f##a#
G#11##.
..11##.
..11S#.
..##...
""", 10),
    ('Hollow Steps', 1, """
..f##f#
..#####
fG###..
##f....
#####f#
f##f##S
""", 12),
    ('Ice Latch', 2, """
S#####
A#####
######
..111#
..####
..##G#
""", 9),
    ('Frozen Pair', 2, """
S.##11#
#.##11#
####A##
##a####
#G.....
""", 12),
    ('Snowdrift', 2, """
G1####
11####
11A###
######
####S#
###...
""", 13),
    ('Glacier Gate', 2, """
####G#
#B#11#
..#11#
######
##A#2#
###S2.
#####.
""", 13),
    ('Thin Ice Relay', 2, """
...#f#
...###
...1G#
S##1fa
##f1##
.##f##
.#####
""", 14),
    ('Aurora Span', 2, """
#G#..#a##
###..####
###.....#
###A111##
.###111#S
....####.
""", 14),
    ('Split Second', 3, """
..........####
S#####....####
###T##..#####p
..##....#q####
..........#G#.
""", 8),
    ('Mirror Twins', 3, """
.....###p##
T##..#####q
#S#....####
###....####
###.....#G#
""", 12),
    ('Pixel Drift', 3, """
......#####G#
......######p
......###....
......###....
###T..###....
##S#...q#....
####.........
.##..........
""", 16),
    ('Fracture', 3, """
##S......##p
###...fG####
###...##q##f
##....###f#f
#T........##
..........##
""", 15),
    ('Double Take', 3, """
.##.........
###..#######
S#T..##q####
###....G####
..........##
..........#p
""", 17),
    ('Grand Merge', 3, """
..........####
.......#####fp
###....q###ff.
##ST#..#####f.
#####..#G.....
""", 19),
]

LEVELS: list[Level] = []
PARS: list[int] = []
for _name, _world, _grid, _par in _RAW:
    LEVELS.append(Level(_name, _grid, _world))
    PARS.append(_par)

"""Scripted waves for Waves mode.

Each event is ``(delay, kind, count, pattern, interval)``: after ``delay`` seconds
``count`` enemies of ``kind`` are announced one every ``interval`` seconds.
Kinds: c chaser, w wanderer, s splitter, n snake, h black hole.
Patterns: edge (along the walls), corners, ring (around the arena), rand.
"""

PLACES = {"motel": "The Motel", "diner": "The Diner", "lanes": "The Lanes", "lucky": "Lucky"}      # the quarters of the yard, five waves each

WAVES: list[list[tuple]] = [
    [(0, "c", 5, "edge", 0.5)],
    [(0, "c", 6, "corners", 0.3), (5, "w", 4, "rand", 0.5)],
    [(0, "w", 7, "rand", 0.4), (4, "c", 6, "edge", 0.4)],
    [(0, "s", 2, "edge", 1.2), (3, "c", 8, "ring", 0.15)],
    [(0, "n", 1, "edge", 0), (4, "c", 8, "corners", 0.25), (8, "w", 5, "rand", 0.4)],
    [(0, "h", 1, "rand", 0), (2, "c", 9, "edge", 0.4), (9, "s", 3, "edge", 1.0)],
    [(0, "w", 10, "ring", 0.2), (5, "s", 3, "rand", 0.8), (10, "c", 8, "corners", 0.3)],
    [(0, "n", 2, "edge", 3.0), (3, "c", 10, "edge", 0.35), (10, "w", 6, "rand", 0.4)],
    [(0, "h", 1, "rand", 0), (1, "s", 4, "edge", 0.9), (8, "c", 12, "ring", 0.15)],
    [(0, "n", 3, "edge", 2.5), (2, "c", 10, "corners", 0.3), (10, "h", 1, "rand", 0), (12, "w", 8, "rand", 0.3)],
    [(0, "c", 14, "edge", 0.25), (6, "s", 4, "rand", 0.8), (12, "w", 8, "ring", 0.2)],
    [(0, "n", 2, "edge", 2.0), (0, "h", 1, "rand", 0), (5, "c", 12, "corners", 0.25), (11, "s", 3, "edge", 1.0)],
    [(0, "w", 12, "ring", 0.15), (4, "h", 2, "rand", 2.0), (9, "c", 12, "edge", 0.3)],
    [(0, "s", 5, "edge", 0.7), (4, "n", 3, "edge", 2.0), (10, "c", 14, "ring", 0.12)],
    [(0, "c", 16, "corners", 0.2), (6, "h", 2, "rand", 1.5), (8, "w", 10, "rand", 0.25), (14, "s", 4, "edge", 0.8)],
    [(0, "n", 4, "edge", 2.0), (5, "c", 14, "edge", 0.25), (11, "s", 5, "rand", 0.6), (16, "w", 8, "ring", 0.2)],
    [(0, "h", 2, "rand", 1.0), (2, "w", 14, "ring", 0.12), (8, "s", 6, "edge", 0.6), (14, "c", 16, "corners", 0.2)],
    [(0, "n", 3, "edge", 1.5), (1, "s", 5, "rand", 0.7), (8, "h", 2, "rand", 2.0), (11, "c", 18, "edge", 0.2)],
    [(0, "c", 20, "ring", 0.1), (5, "n", 4, "edge", 1.8), (10, "h", 2, "rand", 1.5), (13, "s", 6, "edge", 0.5),
     (17, "w", 12, "rand", 0.2)],
    [(0, "h", 3, "rand", 1.5), (1, "n", 5, "edge", 1.6), (6, "s", 8, "rand", 0.5), (10, "c", 24, "corners", 0.12),
     (16, "w", 16, "ring", 0.1), (22, "c", 20, "edge", 0.2)],
]

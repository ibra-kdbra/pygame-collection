"""Tumble Block's sounds, made in code.

- **An air for each lake** (``BEDS``), a seamless loop: water lapping under the trees, crickets at dusk, a cold wind over the
  ice, and the low hum of the neon water. Now and then something is heard from across it (``FAR``).
- **One-shots** (``SHOTS``): a golden case coming down on stone, clay or thin ice; plates and the bridges they move; floors
  that break, the fall and the water; the splitter; the way home.

The music is in D major, so everything with a pitch is tuned to that key. Loops never click where they repeat (see
``core.loopsynth``). One-shots are recipes for ``Audio.define``: ``(rate, rng, pitch) -> (signal, loudness, room)``.
"""

from __future__ import annotations

import numpy as np

from ...core import dsp
from ...core.loopsynth import Loop
from ...core.shotsynth import Shot

D2 = 73.416
D3, D4, D5, D6 = D2 * 2, D2 * 4, D2 * 8, D2 * 16
PLACES = ("meadow", "dusk", "frost", "neon")     # in the order of the game's worlds
DOTS = (1.0, 1.25, 1.5)                          # a plate and its bridge sound D, F# or A, as they have one, two or three dots


# ---------------------------------------------------------------------------- the four lakes
def meadow(rate: int) -> np.ndarray:
    """A clear lagoon: water lapping at the pillars, leaves, and a few insects."""
    s = Loop(rate, 10.0, 81)
    s.add(s.noise(180, 900, 0.9) * s.swell(3, 0.7, 2.0) * s.swell(7, 0.4), 1.0, 71)
    s.add(s.noise(1600, 5200, 0.6) * s.swell(1, 0.7, 1.6), 0.16, 43, 0.25)
    s.add(s.noise(500, 2600, 0.5) * s.specks(26, 0.04, 0.14, 1.4), 0.5, 29, -0.3)
    s.add(s.tone(D5 * 6, 1.0, 90) * s.specks(9, 0.1, 0.3, 1.0), 0.04, 13, 0.4)
    return s.done()


def dusk(rate: int) -> np.ndarray:
    """Violet water under mist: a soft wind, and crickets on both banks."""
    s = Loop(rate, 12.0, 82)
    s.add(s.noise(90, 480, 1.0) * s.swell(1, 0.5) * s.swell(4, 0.3), 1.0, 97)
    for hz, times, level, pan in ((D6 * 4, 16, 0.07, -0.5), (D6 * 3.75, 13, 0.05, 0.55)):
        s.add(s.tone(hz) * s.swell(times, 1.0, 6.0) * s.swell(340, 1.0, 2.0) * s.swell(1, 0.8), level, 11, pan)
    return s.done()


def frost(rate: int) -> np.ndarray:
    """A frozen lake: a thin wind that whistles over it."""
    s = Loop(rate, 12.0, 83)
    s.add(s.noise(130, 800, 0.8) * s.swell(1, 0.6, 1.4) * s.swell(5, 0.3), 0.8, 83)
    for hz, times, level, pan in ((D5, 1, 0.3, 0.4), (D5 * 1.5, 2, 0.2, -0.45)):
        s.add(s.noise(hz * 0.96, hz * 1.04, 0.0) * s.swell(times, 0.97, 2.6) * s.swell(7, 0.3), level, 47, pan)
    s.add(s.noise(4500, 9000, 0.3) * s.swell(3, 0.9, 2.0), 0.05, 23)
    return s.done()


def neon(rate: int) -> np.ndarray:
    """Black water like a mirror: the hum of the lights in it, and very little else."""
    s = Loop(rate, 12.0, 84)
    for hz, times, level, pan in ((D2, 1, 0.5, 0.0), (D3 * 1.5, 2, 0.22, -0.3), (D3 * 2, 1, 0.16, 0.3)):
        s.add((s.tone(hz) + s.tone(hz + 0.25)) * s.swell(times, 0.5), level, 61, pan)
    for hz, times, level, pan in ((D6, 3, 0.022, -0.5), (D6 * 1.5, 2, 0.016, 0.5)):
        s.add((s.tone(hz) + s.tone(hz + 0.5)) * s.swell(times, 0.97, 2.8), level, 29, pan)
    s.add(s.noise(200, 1100, 0.8) * s.swell(2, 0.8, 2.0), 0.18, 53)
    return s.done()


BEDS = {"meadow": meadow, "dusk": dusk, "frost": frost, "neon": neon}
BED_LEVEL = {"meadow": 0.17, "dusk": 0.15, "frost": 0.15, "neon": 0.12}
# heard now and then: what, and how loud
FAR = {"meadow": (("tb_bird", 0.16), ("tb_fish", 0.2)), "dusk": (("tb_frog", 0.17), ("tb_temple", 0.13)),
       "frost": (("tb_icefar", 0.2), ("tb_gust", 0.18)), "neon": (("tb_chime", 0.12), ("tb_bubble", 0.17))}
FAR_EVERY = (11.0, 24.0)                         # seconds between them


def air(place: str) -> str:
    """The key of a lake's bed."""
    return f"tb_air_{place}"


def loops() -> dict:
    """Every loop, by key: what ``Audio.loop`` and ``Audio.prepare_loops`` need. One plays at a time."""
    return {air(key): make for key, make in BEDS.items()}


# ---------------------------------------------------------------------------- the case on what it stands on
def _case(s: Shot, p: float, g: float, at: float = 0.0) -> None:
    """The golden frame of the block: a short, muted ring of metal."""
    s.knock(D5 * p, at, 0.16 * g, dsp.BELL, 0.07, 0.12).knock(D6 * 1.5 * p, at, 0.07 * g, dsp.GLASS, 0.08, 0.08)


def _roll(sr, rng, p):
    """Amber in gold comes down on stone: heard all the time, so short and soft."""
    s = Shot(sr, rng, 0.2)
    s.tone(s.bend(128 * p, 62 * p, 0.08), 0.08, 0.0, 1.3, 0.001, 0.06).knock(D4 * p, 0.0, 0.55, dsp.WOOD, 0.5, 0.08).click(1700 * p, 0.0, 0.3, 0.006)
    _case(s, p, 1.0)
    return s.out, -30, 0.05


def _clay(sr, rng, p):
    """On cracked clay it sounds hollow and gritty, and you know not to stand up there."""
    s = Shot(sr, rng, 0.24)
    s.tone(s.bend(170 * p, 120 * p, 0.09), 0.09, 0.0, 0.8, 0.001, 0.07).rush(2600 * p, 1100 * p, 0.1, 0.0, 0.8, 0.9, 0.1)
    for _ in range(5):
        s.click(float(rng.uniform(1400, 3200)) * p, float(rng.uniform(0.01, 0.13)), float(rng.uniform(0.2, 0.5)), 0.006)
    _case(s, p, 0.7)
    return s.out, -30, 0.05


def _thin(sr, rng, p):
    """Thin ice: a glassy tick and a small complaint under it."""
    s = Shot(sr, rng, 0.3)
    s.tone(s.bend(112 * p, 70 * p, 0.07), 0.07, 0.0, 0.9, 0.001, 0.05).knock(D6 * p, 0.0, 0.5, dsp.GLASS, 0.12, 0.12)
    s.tone(s.bend(D5 * 1.6 * p, D5 * p, 0.18, 1.0, 0.4, 31.0), 0.18, 0.04, 0.25, 0.02, 0.14)
    for _ in range(4):
        s.click(float(rng.uniform(3000, 7000)) * p, float(rng.uniform(0.02, 0.2)), float(rng.uniform(0.15, 0.4)), 0.004)
    return s.out, -30, 0.08


def _set(sr, rng, p):
    """Set down from above: the same stone, with the whole weight behind it."""
    s = Shot(sr, rng, 0.36)
    s.tone(s.bend(112 * p, 42 * p, 0.18), 0.18, 0.0, 1.8, 0.001, 0.14).knock(D3 * p, 0.0, 0.8, dsp.WOOD, 0.8, 0.14).click(1300 * p, 0.0, 0.6, 0.01)
    s.rush(800 * p, 260 * p, 0.2, 0.0, 0.5, 0.7, 0.1)
    _case(s, p, 1.4)
    return s.out, -24, 0.14


# ---------------------------------------------------------------------------- plates and bridges
def _plate(sr, rng, p, square: bool, up: bool):
    """The plate gives, and its bridge grinds up out of the lake, or away down into it: one sound for the two."""
    s = Shot(sr, rng, 0.56)
    if square:                                                   # heavy, and bolted: two clunks
        for at, g in ((0.0, 1.0), (0.055, 0.7)):
            s.knock(D3 * p, at, 1.1 * g, dsp.WOOD, 0.8, 0.12).click(1900 * p, at, 0.6 * g, 0.008).knock(D4 * p, at, 0.3 * g, dsp.BELL, 0.1, 0.16)
    else:                                                        # round: one soft click
        s.knock(D4 * p, 0.0, 0.8, dsp.WOOD, 0.6, 0.1).click(2600 * p, 0.0, 0.5, 0.006)
    a, b = (1.0, 1.5) if up else (1.5, 1.0)
    s.knock(D5 * a * p, 0.02, 0.5, dsp.GLASS, 0.18, 0.2).knock(D5 * b * p, 0.2, 0.55, dsp.GLASS, 0.25, 0.3)
    s.rush(260 * a * p, 260 * b * p, 0.46, 0.06, 0.9, 1.4, 0.7 if up else 0.2).tone(s.bend(D2 * a * p, D2 * b * p, 0.44), 0.44, 0.07, 0.3, 0.05, None, ((1, 1.0), (2, 0.6), (3, 0.3)))
    return s.out, -24, 0.14


def _round_up(sr, rng, p):
    return _plate(sr, rng, p, False, True)


def _round_down(sr, rng, p):
    return _plate(sr, rng, p, False, False)


def _square_up(sr, rng, p):
    return _plate(sr, rng, p, True, True)


def _square_down(sr, rng, p):
    return _plate(sr, rng, p, True, False)


# ---------------------------------------------------------------------------- losing it
def _fall(sr, rng, p):
    """Over the edge: the gold scrapes on the stone, and then there is nothing under it."""
    s = Shot(sr, rng, 0.56)
    s.rush(2400 * p, 1300 * p, 0.12, 0.0, 1.0, 1.6, 0.3).knock(D3 * p, 0.0, 0.7, dsp.WOOD, 0.6, 0.1)
    s.tone(s.bend(D5 * p, D3 * p, 0.45, 0.8), 0.45, 0.08, 0.3, 0.05, None, ((1, 1.0), (2, 0.3))).rush(1500 * p, 320 * p, 0.46, 0.08, 0.8, 0.8, 0.6)
    return s.out, -22, 0.14


def _break(sr, rng, p):
    """The clay gives way."""
    s = Shot(sr, rng, 0.55)
    s.click(1100 * p, 0.0, 1.4, 0.02).tone(s.bend(190 * p, 60 * p, 0.12), 0.12, 0.0, 1.2, 0.001, 0.1)
    for _ in range(16):
        at = 0.4 * float(rng.random()) ** 1.6
        s.knock(float(rng.uniform(260, 900)) * p, at, float(rng.uniform(0.3, 0.8)) * (0.55 - at), dsp.WOOD, 0.5, 0.07)
        s.click(float(rng.uniform(1600, 4200)) * p, at, 0.5 * (0.45 - at), 0.005)
    return s.out, -21, 0.12


def _break_ice(sr, rng, p):
    """The ice gives way."""
    s = Shot(sr, rng, 0.55)
    s.click(2600 * p, 0.0, 1.4, 0.014).rush(5200 * p, 1800 * p, 0.16, 0.0, 1.0, 0.8, 0.1)
    for _ in range(18):
        at = 0.4 * float(rng.random()) ** 1.7
        s.knock(float(rng.uniform(1800, 5600)) * p, at, float(rng.uniform(0.2, 0.6)) * (0.55 - at), dsp.GLASS, 0.1, 0.1)
    return s.out, -22, 0.14


def _splash(sr, rng, p):
    """A long way down: into the lake."""
    s = Shot(sr, rng, 0.6)
    s.tone(s.bend(150 * p, 55 * p, 0.16), 0.16, 0.0, 1.3, 0.002, 0.13).rush(2800 * p, 700 * p, 0.42, 0.01, 1.3, 0.7, 0.12)
    for _ in range(9):
        hz = float(rng.uniform(500, 1400)) * p
        s.tone(s.bend(hz, hz * 1.7, 0.05), 0.05, float(rng.uniform(0.1, 0.5)), float(rng.uniform(0.1, 0.3)), 0.004, 0.035)
    return s.out, -23, 0.18


def _plunge(sr, rng, p):
    """Or through the ice and into what is under it."""
    s = Shot(sr, rng, 0.6)
    s.click(2100 * p, 0.0, 1.2, 0.016).tone(s.bend(120 * p, 48 * p, 0.18), 0.18, 0.02, 1.4, 0.002, 0.15).rush(1500 * p, 420 * p, 0.4, 0.04, 1.0, 0.7, 0.2)
    for _ in range(10):
        s.knock(float(rng.uniform(1900, 5200)) * p, float(rng.uniform(0.0, 0.32)), float(rng.uniform(0.1, 0.35)), dsp.GLASS, 0.1, 0.1)
    return s.out, -23, 0.18


# ---------------------------------------------------------------------------- two cubes, and home
def _split(sr, rng, p):
    """One becomes two: a note that parts in two directions."""
    s = Shot(sr, rng, 0.56)
    s.tone(s.bend(D5 * p, D6 * p, 0.3, 0.6), 0.3, 0.0, 0.4, 0.01, 0.25).tone(s.bend(D5 * p, D4 * p, 0.3, 0.6), 0.3, 0.0, 0.5, 0.01, 0.25)
    s.knock(D5 * p, 0.0, 0.5, dsp.GLASS, 0.3, 0.4).knock(D6 * p, 0.14, 0.35, dsp.GLASS, 0.25, 0.3).knock(D5 * 0.75 * p, 0.14, 0.4, dsp.BELL, 0.2, 0.35)
    return s.out, -24, 0.2


def _join(sr, rng, p):
    """Two become one: they come together and the case closes."""
    s = Shot(sr, rng, 0.56)
    s.tone(s.bend(D6 * p, D5 * p, 0.14, 0.7), 0.14, 0.0, 0.3, 0.02, None).tone(s.bend(D4 * p, D5 * p, 0.14, 0.7), 0.14, 0.0, 0.3, 0.02, None)
    s.knock(D4 * p, 0.13, 0.9, dsp.BELL, 0.3, 0.4).knock(D5 * 1.5 * p, 0.13, 0.4, dsp.GLASS, 0.3, 0.35).tone(s.bend(110 * p, 55 * p, 0.12), 0.12, 0.13, 0.9, 0.001, 0.1)
    return s.out, -24, 0.2


def _goal(sr, rng, p):
    """Home: the gold takes it in, and answers from further and further down."""
    s = Shot(sr, rng, 0.95)
    for k, step in enumerate((1.0, 1.5, 2.0, 2.5)):
        s.knock(D4 * step * p, 0.1 * k, 0.8 - 0.12 * k, dsp.BELL, 0.55, 0.6).knock(D5 * step * p, 0.1 * k + 0.02, 0.2, dsp.GLASS, 0.4, 0.45)
    s.rush(700 * p, 3600 * p, 0.7, 0.0, 0.25, 0.6, 0.6)
    return s.out, -22, 0.3


def _complete(sr, rng, p):
    """The level is done."""
    s = Shot(sr, rng, 1.6)
    for at, step, g in ((0.0, 1.0, 0.7), (0.11, 1.25, 0.6), (0.22, 1.5, 0.6), (0.36, 2.0, 0.9)):
        s.knock(D4 * step * p, at, g, dsp.BELL, 0.8, 1.2).knock(D5 * step * p, at + 0.015, 0.25 * g, dsp.GLASS, 0.7, 0.9)
    for step in (1.0, 1.25, 1.5):
        s.tone(D3 * step * p, 1.2, 0.34, 0.1, 0.12, None, ((1, 1.0), (2, 0.4)))
    return s.out, -21, 0.35


# ---------------------------------------------------------------------------- help
def _undo(sr, rng, p):
    """Drawn back the way it came."""
    s = Shot(sr, rng, 0.26)
    s.rush(700 * p, 2300 * p, 0.2, 0.0, 0.8, 1.6, 0.8).knock(D5 * 0.75 * p, 0.17, 0.5, dsp.WOOD, 0.4, 0.07)
    return s.out, -28, 0.08


def _hint(sr, rng, p):
    """A small light to follow."""
    s = Shot(sr, rng, 0.52)
    s.knock(D5 * 1.5 * p, 0.0, 0.7, dsp.GLASS, 0.3, 0.3).knock(D6 * p, 0.11, 0.8, dsp.GLASS, 0.35, 0.4)
    return s.out, -28, 0.2


def _no(sr, rng, p):
    """It won't go there."""
    s = Shot(sr, rng, 0.2)
    for at, g in ((0.0, 1.0), (0.075, 0.7)):
        s.knock(D3 * p, at, g, dsp.WOOD, 0.5, 0.06)
    return s.out, -30, 0.05


# ---------------------------------------------------------------------------- now and then, across the lake
def _bird(sr, rng, p):
    """A bird in the trees on the far bank."""
    s = Shot(sr, rng, 0.8)
    for at, a, b in ((0.0, 3.0, 3.75), (0.16, 3.75, 3.0), (0.42, 2.5, 3.375)):
        s.tone(s.bend(D5 * a * p, D5 * b * p, 0.11, 1.0, 0.3, 24.0), 0.11, at, 0.6, 0.02)
    return s.out, -34, 0.7


def _fish(sr, rng, p):
    """Something jumps, and is gone."""
    s = Shot(sr, rng, 0.6)
    s.tone(s.bend(420 * p, 1100 * p, 0.07), 0.07, 0.0, 0.6, 0.004, 0.05).rush(1900 * p, 700 * p, 0.3, 0.02, 0.6, 0.8, 0.1)
    s.tone(s.bend(700 * p, 1500 * p, 0.05), 0.05, 0.26, 0.25, 0.004, 0.04)
    return s.out, -33, 0.5


def _frog(sr, rng, p):
    """Somebody among the reeds, twice."""
    s = Shot(sr, rng, 0.7)
    for at in (0.0, 0.26):
        hz = D3 * 1.5 * p
        s.tone(s.bend(hz, hz * 1.12, 0.17, 1.0, 1.5, 34.0), 0.17, at, 0.6, 0.015, None, ((1, 1.0), (2, 0.8), (3, 0.6), (5, 0.3)))
    return s.dark(1500).out, -34, 0.55


def _temple(sr, rng, p):
    """A bell in a temple nobody can see."""
    s = Shot(sr, rng, 3.0)
    s.knock(D3 * p, 0.0, 1.0, dsp.BELL, 1.2, 2.6).knock(D4 * 1.5 * p, 0.0, 0.3, dsp.BELL, 0.8, 1.6)
    return s.dark(1500).out, -33, 0.9


def _icefar(sr, rng, p):
    """The lake's ice talks to itself."""
    s = Shot(sr, rng, 1.5)
    s.tone(s.bend(D6 * p, D3 * p, 0.5, 0.35), 0.5, 0.0, 0.5, 0.003, 0.4).tone(s.bend(D5 * p, D2 * p, 0.8, 0.4), 0.8, 0.3, 0.4, 0.01, 0.6)
    s.click(2400, 0.0, 0.5, 0.01)
    return s.out, -32, 0.85


def _gust(sr, rng, p):
    """A gust comes over the snow and goes on."""
    s = Shot(sr, rng, 2.8)
    s.rush(300 * p, 750 * p, 2.6, 0.0, 1.4, 0.7, 0.45).rush(D5 * p, D5 * 1.06 * p, 1.8, 0.4, 0.6, 9.0, 0.5)
    return s.out, -32, 0.4


def _chime(sr, rng, p):
    """A crystal across the water rings by itself."""
    s = Shot(sr, rng, 2.0)
    for at, step in ((0.0, 2.0), (0.22, 1.5), (0.5, 2.25)):
        s.knock(D5 * step * p, at, float(rng.uniform(0.4, 0.8)), dsp.GLASS, 1.0, 1.2)
    return s.out, -35, 0.8


def _bubble(sr, rng, p):
    """Something breathes under the black water."""
    s = Shot(sr, rng, 0.8)
    for at in (0.0, 0.14, 0.23, 0.45):
        hz = float(rng.uniform(260, 620)) * p
        s.tone(s.bend(hz, hz * 2.0, 0.09), 0.09, at, 0.5, 0.008, 0.06)
    return s.out, -34, 0.45


SHOTS = {
    "tb_roll": _roll, "tb_clay": _clay, "tb_thin": _thin, "tb_set": _set,
    "tb_round_up": _round_up, "tb_round_down": _round_down, "tb_square_up": _square_up, "tb_square_down": _square_down,
    "tb_fall": _fall, "tb_break": _break, "tb_break_ice": _break_ice, "tb_splash": _splash, "tb_plunge": _plunge,
    "tb_split": _split, "tb_join": _join, "tb_goal": _goal, "tb_complete": _complete,
    "tb_undo": _undo, "tb_hint": _hint, "tb_no": _no,
    "tb_bird": _bird, "tb_fish": _fish, "tb_frog": _frog, "tb_temple": _temple, "tb_icefar": _icefar, "tb_gust": _gust,
    "tb_chime": _chime, "tb_bubble": _bubble}
SOON = ("tb_set", "tb_roll", "tb_no", "tb_undo", "tb_fall")          # heard within moments: made before the game opens

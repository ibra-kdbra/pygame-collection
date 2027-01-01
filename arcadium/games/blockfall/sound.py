"""Blockfall's sounds, made in code.

You stand in a tall hall, in front of a window of glass and lead, and put stones into it.

- **Six halls** (``BEDS``), a seamless loop each: a library at dawn, a bath at noon, a station at dusk, a hall of ice under the
  northern lights, an observatory beyond the hours, and a lookout in the desert for the two minutes of an eclipse. Now and then
  something happens over it (``FAR``).
- **The stones** tick from setting to setting, whisper when they are turned and click when they lie. Every kind has a note of its
  own (``NOTES``): heavy ones are low, clear ones high. Whoever can't tell two colours apart can hear which one it was.
- **A piece that is dropped** takes the air with it, and from high up the whole frame feels it (``bf_thud``).
- **A full row** lets its light go: a run of notes that is longer the more rows there are, and then a breath of light. One row after
  another climbs a scale (``climb``).
- **The window** groans when it is nearly full (``bf_strain``), and the next hour is wound up like a clock (``bf_hour``).
- **The eclipse** has sand that runs (``bf_sand``), and a tick for each of its last ten seconds (``last``).

The music is in G minor, so everything with a pitch is tuned to that key. Loops never click where they repeat (see
``core.loopsynth``). One-shots are recipes for ``Audio.define``: ``(rate, rng, pitch) -> (signal, loudness, room)``. Many of
them have a recording that is played instead (``tools/audio``); these are what the recordings were levelled by.
"""

from __future__ import annotations

import math

import numpy as np

from ...core import dsp
from ...core.loopsynth import Loop
from ...core.shotsynth import Shot

TAU = math.tau
G2 = 97.999
G3, G4, G5, G6 = G2 * 2, G2 * 4, G2 * 8, G2 * 16


def step(semitones: float) -> float:
    """What a pitch is multiplied by to be so many semitones higher."""
    return 2.0 ** (semitones / 12.0)


# ---------------------------------------------------------------------------- the halls
def dawn(rate: int) -> np.ndarray:
    """The Library: a big room full of paper hears everything twice as softly. Outside the first birds, a valley away."""
    s = Loop(rate, 14.0, 501)
    s.add(s.noise(90, 380, 0.9) * s.swell(2, 0.35), 0.30, 83)
    s.add(s.noise(300, 1700, 1.0) * s.swell(3, 0.6, 1.4), 0.36, 61, 0.30)                         # (wind, on its way up from the valley)
    for hz, times, count, pan in ((3322.4, 170, 9, -0.55), (2793.8, 130, 7, 0.55), (4186.0, 210, 5, -0.7)):
        s.add(s.tone(hz, 5.0, times) * s.specks(count, 0.10, 0.30, 0.7), 0.050, 31, pan)
    s.add(s.noise(300, 1100, 0.4) * s.specks(5, 0.05, 0.14, 0.8), 0.16, 37, 0.45)                 # (old wood, that stretches)
    return s.done()


def noon(rate: int) -> np.ndarray:
    """The Bath: water that hardly moves, tiles that repeat all it says, and the sea outside."""
    s = Loop(rate, 14.0, 502)
    s.add(s.noise(160, 2200, 0.9) * s.swell(3, 0.8, 1.8), 0.55, 71, -0.2)
    s.add(s.noise(340, 1500, 0.4) * s.specks(70, 0.05, 0.22, 1.3), 0.42, 47, 0.15)                # (it laps at the rim)
    for hz, count, pan in ((G5 * step(3), 6, -0.4), (G5 * step(7), 5, 0.35), (G5 * step(12), 5, 0.1)):
        s.add(s.tone(hz, 3.0, 9) * s.specks(count, 0.05, 0.12, 0.8), 0.045, 41, pan)              # (a drop, now and then)
    s.add(s.noise(70, 240, 0.9) * s.swell(3, 0.5), 0.18, 97)
    return s.done()


def dusk(rate: int) -> np.ndarray:
    """The Station: a roof high enough for everybody's voices, a great clock, and steam that has nothing to do."""
    s = Loop(rate, 14.0, 503)
    s.add(s.noise(70, 300, 0.8) * s.swell(2, 0.3), 0.26, 101)
    talk = s.swell(11, 0.9, 1.4) * s.swell(29, 0.8) * s.swell(47, 0.5)
    s.add(s.noise(190, 560, 0.4) * talk, 0.26, 67, -0.45)
    s.add(s.noise(320, 940, 0.5) * np.roll(talk, s.n // 3), 0.20, 59, 0.5)
    s.add(s.noise(1500, 6000, 0.6) * s.swell(1, 0.9, 3.0), 0.12, 37, 0.35)
    tick, m = np.zeros(s.n), int(0.09 * rate)
    t = np.arange(m) / rate
    for i in range(14):                                                                           # (the clock: a second hand that is taken seriously)
        tick[(int(i * s.n / 14) + np.arange(m)) % s.n] += np.exp(-t / 0.014) * np.minimum(1.0, t / 0.0004) * (np.sin(TAU * 1240 * t) + 0.5 * np.sin(TAU * 2910 * t))
    s.add(tick, 0.060, 23, -0.45)
    return s.done()


def aurora(rate: int) -> np.ndarray:
    """The Ice Hall: wind that comes a long way over ice, and the ice, that answers."""
    s = Loop(rate, 14.0, 504)
    s.add(s.noise(160, 900, 0.8) * s.swell(2, 0.75, 1.5), 0.60, 73, -0.25)
    s.add(s.noise(640, 1300, 0.2) * s.swell(3, 0.96, 2.6), 0.12, 53, 0.45)
    s.add(s.noise(2800, 8800, 0.5) * s.swell(2, 0.8, 1.4) * s.specks(320, 0.01, 0.05, 1.8), 0.20, 29, 0.2)          # (snow, one grain at a time)
    for hz, times, pan in ((G4 * step(10), 2, -0.4), (G5 * step(5), 3, 0.4), (G5 * step(12), 1, 0.0)):
        s.add((s.tone(hz) + s.tone(hz + 0.4)) * s.swell(times, 0.95, 2.4), 0.022, 47, pan)
    s.add(s.noise(60, 170, 0.8) * s.swell(1, 0.5), 0.16, 109)
    return s.done()


def stars(rate: int) -> np.ndarray:
    """The Observatory: no wind out there, and no hour. Only the clockwork that keeps small worlds going, and a chord that nobody plays."""
    s = Loop(rate, 14.0, 505)
    s.add(s.noise(60, 260, 0.8) * s.swell(1, 0.35), 0.24, 113)
    for semi, times, pan in ((0, 1, -0.2), (7, 2, 0.3), (15, 3, -0.4), (22, 2, 0.4), (26, 1, 0.1)):                 # G D B flat F A
        hz = G2 * step(semi)
        s.add((s.tone(hz) + s.tone(hz + 0.29)) * s.swell(times, 0.8, 1.5), 0.085, 61, pan)
    tick, m = np.zeros(s.n), int(0.05 * rate)
    t = np.arange(m) / rate
    for i in range(56):
        tick[(int(i * s.n / 56) + np.arange(m)) % s.n] += np.exp(-t / 0.006) * np.minimum(1.0, t / 0.0004) * np.sin(TAU * (2100 if i % 4 else 1500) * t) * (0.6 if i % 2 else 1.0)
    s.add(tick, 0.022, 19, 0.5)
    s.add(s.noise(3000, 9000, 0.4) * s.specks(18, 0.2, 0.7, 1.2), 0.035, 31, -0.3)
    return s.done()


def eclipse(rate: int) -> np.ndarray:
    """The Eclipse: a warm wind that doesn't know which way to go, and crickets that take it for evening."""
    s = Loop(rate, 14.0, 506)
    s.add(s.noise(150, 800, 0.9) * s.swell(3, 0.7, 1.5), 0.60, 79, 0.2)
    s.add(s.noise(1200, 5200, 0.7) * s.swell(2, 0.85, 2.0), 0.14, 43, -0.35)                      # (sand over sand)
    for hz, trill, chirps, pan in ((4186.0, 406, 31, -0.6), (3729.3, 378, 23, 0.6)):
        s.add(s.tone(hz) * (0.5 + 0.5 * s.tone(trill / s.seconds)) * s.swell(chirps, 1.0, 3.0), 0.040, 19, pan)
    s.add(s.noise(60, 170, 0.7) * s.swell(1, 0.4), 0.18, 107)
    s.add((s.tone(G2) + s.tone(G2 + 0.36) + 0.6 * s.tone(G2 * 1.5)) * s.swell(1, 0.7, 1.4), 0.06, 67)
    return s.done()


# ---------------------------------------------------------------------------- what goes on and on
def strain(rate: int) -> np.ndarray:
    """A window that is nearly full: lead creaks, glass hums, and the wall behind it isn't sure any more."""
    s = Loop(rate, 6.0, 507)
    s.add(s.noise(60, 190, 0.6) * (0.65 + 0.35 * s.tone(2.0)), 0.40, 89)
    s.add((s.tone(G2) + s.tone(G2 + 0.7) + 0.7 * s.tone(G2 * step(1)) + 0.9 * s.tone(G3 * step(1)) + 0.7 * s.tone(G3 * step(6))) * (0.6 + 0.4 * s.tone(2.0)), 0.14, 61)
    s.add(s.noise(380, 1900, 0.5) * s.specks(16, 0.04, 0.18, 1.2), 0.75, 31, -0.2)
    s.add(s.tone(G5 * step(1), 2.0, 5) * s.swell(4, 1.0, 3.0), 0.030, 27, 0.3)
    return s.done()


def sand(rate: int) -> np.ndarray:
    """Two hourglasses as tall as a child. It is a very small sound until you notice it."""
    s = Loop(rate, 5.0, 508)
    s.add(s.noise(2600, 9500, 0.3) * (0.85 + 0.15 * s.tone(3.0)), 0.80, 17)
    s.add(s.noise(1800, 5200, 0.4) * s.specks(420, 0.002, 0.010, 1.4), 0.60, 13, 0.2)
    s.add(s.noise(240, 700, 0.8), 0.10, 37)
    return s.done()


HALLS = ("dawn", "noon", "dusk", "aurora", "stars")  # Marathon's, as ``art3d`` has them
EACH = 30                                            # lines to a hall
BEDS = {"dawn": dawn, "noon": noon, "dusk": dusk, "aurora": aurora, "stars": stars, "eclipse": eclipse}
BED_LEVEL = {"dawn": 0.17, "noon": 0.17, "dusk": 0.17, "aurora": 0.16, "stars": 0.14, "eclipse": 0.17}
# heard now and then: what, how loud, and the least and most seconds between
FAR = {"dawn": ((("bf_robin", 0.24), ("bf_globe", 0.24), ("bf_page", 0.26)), 9.0, 17.0),
       "noon": ((("bf_orange", 0.30), ("bf_gull", 0.20), ("bf_boat", 0.22)), 9.0, 17.0),
       "dusk": ((("bf_train", 0.26), ("bf_pigeon", 0.24), ("bf_steam", 0.22)), 9.0, 17.0),
       "aurora": ((("bf_sled", 0.24), ("bf_icicle", 0.26), ("bf_groan", 0.28)), 9.0, 17.0),
       "stars": ((("bf_orrery", 0.22), ("bf_comet", 0.22), ("bf_scope", 0.24)), 9.0, 17.0),
       "eclipse": ((("bf_shutter", 0.24), ("bf_hawk", 0.20), ("bf_dune", 0.24)), 9.0, 17.0)}
# from where what keeps its place is heard (-1: left, 1: right); everything else may come from either side
WHERE = {"bf_globe": -0.7, "bf_page": 0.6, "bf_scope": -0.65, "bf_shutter": 0.7}
LEAD = {"bf_robin": 0.8, "bf_orange": 0.42, "bf_icicle": 0.08}               # seconds from when it can be seen until it is heard
TUNED = ("bf_boat", "bf_groan", "bf_orrery", "bf_comet", "bf_dune")          # these play notes, so they are always in tune with the music


def hall(ultra: bool, lines: int) -> str:
    """The hall a run is in."""
    return "eclipse" if ultra else HALLS[min(max(lines, 0) // EACH, len(HALLS) - 1)]


def air(where: str) -> str:
    """The key of what is always to be heard there."""
    return f"bf_air_{where}"


def loops() -> dict:
    """Every loop, by key: what ``Audio.loop`` and ``Audio.prepare_loops`` need. No more than four play at once: a hall, the one
    that is left behind, the window and the sand."""
    return {**{air(key): make for key, make in BEDS.items()}, "bf_strain": strain, "bf_sand": sand}


# ---------------------------------------------------------------------------- notes
SCALE = (0, 3, 5, 7, 10)                             # G B flat C D F: whatever rings after whatever, it sounds right
NOTES = {"J": 0, "L": 3, "T": 5, "Z": 7, "S": 10, "O": 12, "I": 15}          # sapphire, fire opal, amethyst, ruby, peridot, topaz, aquamarine
TOP = 9                                              # how many steps one row after another climbs before it stays about its top


def note(kind: str) -> float:
    """The pitch of a kind of stone, over G4."""
    return step(NOTES[kind])


def climb(n: int) -> float:
    """The pitch of the ``n``-th combo in a row (from 1), over G4: up the scale, and then about its top."""
    k = max(0, n - 1)
    if k > TOP:
        k = TOP - (0, 1, 2, 1)[(k - TOP) % 4]
    return step(12 * (k // len(SCALE)) + SCALE[k % len(SCALE)])


def last(seconds: int) -> float:
    """The pitch of the tick when there are so many seconds left: the closer, the higher."""
    return step((12, 10, 7, 5, 3, 0, 0, 0, 0, 0)[min(max(seconds, 1), 10) - 1])


# ---------------------------------------------------------------------------- the piece in hand
def _slide(sr, rng, p):
    """From one setting to the next: glass, lead, glass."""
    s = Shot(sr, rng, 0.10)
    s.click(3400 * p, 0.0, 0.8, 0.005).knock(1900 * p, 0.0, 0.45, dsp.GLASS, 0.05, 0.07).knock(620 * p, 0.0, 0.35, dsp.WOOD, 0.35, 0.05)
    return s.out, -34.0, 0.06


def _turn(sr, rng, p):
    """Four stones go round, and each of them catches the light on its way."""
    s = Shot(sr, rng, 0.30)
    s.rush(1500 * p, 4200 * p, 0.16, 0.0, 0.8, 1.0, 0.35)
    for k, semi in enumerate((12, 15, 19)):
        s.knock(G5 * step(semi) * p, 0.018 * k, 0.32 - 0.06 * k, dsp.GLASS, 0.10, 0.16)
    s.click(2600 * p, 0.055, 0.5, 0.006).knock(840 * p, 0.055, 0.35, dsp.WOOD, 0.4, 0.06)
    return s.out, -31.0, 0.10


def _slip(sr, rng, p):
    """Round a corner that it shouldn't have fitted round."""
    s = Shot(sr, rng, 0.34)
    s.rush(700 * p, 2600 * p, 0.20, 0.0, 1.0, 1.6, 0.6).tone(s.bend(G5 * p, G5 * step(7) * p, 0.16, 0.7), 0.16, 0.04, 0.25, 0.01, 0.12)
    s.click(2200 * p, 0.17, 0.9, 0.008).knock(560 * p, 0.17, 0.7, dsp.WOOD, 0.7, 0.10)
    return s.out, -32.0, 0.12


def _stuck(sr, rng, p):
    """No. There is something in the way."""
    s = Shot(sr, rng, 0.18)
    s.knock(300 * p, 0.0, 1.0, dsp.WOOD, 0.8, 0.12).click(900 * p, 0.0, 0.6, 0.010).knock(260 * p, 0.055, 0.6, dsp.WOOD, 0.7, 0.10).click(760 * p, 0.055, 0.35, 0.010)
    return s.out, -32.0, 0.05


def _sink(sr, rng, p):
    """One row further down, because you can't wait."""
    s = Shot(sr, rng, 0.08)
    s.click(2100 * p, 0.0, 0.8, 0.005).knock(980 * p, 0.0, 0.4, dsp.WOOD, 0.3, 0.05)
    return s.out, -36.0, 0.05


def _touch(sr, rng, p):
    """It stands on something. It could still move."""
    s = Shot(sr, rng, 0.20)
    s.knock(430 * p, 0.0, 0.9, dsp.WOOD, 0.8, 0.12).click(1800 * p, 0.0, 0.5, 0.007).knock(G6 * p, 0.0, 0.10, dsp.GLASS, 0.08, 0.12)
    return s.out, -33.0, 0.08


def _set(sr, rng, p):
    """And now it couldn't: four settings close, one after the other, faster than you can count."""
    s = Shot(sr, rng, 0.30)
    for k, (at, g) in enumerate(((0.0, 1.0), (0.013, 0.7), (0.024, 0.55), (0.038, 0.75))):
        s.click((2700 + 260 * k) * p, at, g, 0.006).knock((1500 + 170 * k) * p, at, 0.22 * g, dsp.BELL, 0.05, 0.08).knock((360 - 18 * k) * p, at, 0.75 * g, dsp.WOOD, 0.9, 0.13)
    s.tone(s.bend(150 * p, 88 * p, 0.13, 1.5), 0.13, 0.0, 0.8, 0.001, 0.11)
    return s.out, -28.0, 0.10


def _note(sr, rng, p):
    """The stone's own voice. This is G, the sapphire's; the clearer a stone, the higher."""
    s = Shot(sr, rng, 1.1)
    s.knock(G4 * p, 0.0, 0.9, dsp.GLASS, 0.60, 1.0).knock(G5 * p, 0.0, 0.30, dsp.GLASS, 0.35, 0.7).tone(G4 * p, 0.6, 0.0, 0.25, 0.004, 0.35)
    return s.out, -31.0, 0.28


def _drop(sr, rng, p):
    """All the way down at once: the air first, then the stones."""
    s = Shot(sr, rng, 0.42)
    s.rush(2800 * p, 420 * p, 0.12, 0.0, 1.0, 0.8, 0.25)
    s.tone(s.bend(190 * p, 62 * p, 0.26, 1.8), 0.26, 0.022, 1.5, 0.001, 0.20, ((1, 1.0), (2, 0.35), (3, 0.12)))
    s.knock(270 * p, 0.022, 1.0, dsp.WOOD, 1.2, 0.18).click(1700 * p, 0.022, 0.9, 0.010).knock(1500 * p, 0.022, 0.16, dsp.BELL, 0.12, 0.18)
    return s.out, -24.0, 0.10


def _thud(sr, rng, p):
    """From high up. The frame takes it, and passes it on to the wall, and the wall to the floor."""
    s = Shot(sr, rng, 0.70)
    s.tone(s.bend(96 * p, 38 * p, 0.45, 1.8), 0.45, 0.0, 1.6, 0.0015, 0.34, ((1, 1.0), (2, 0.40), (3, 0.14))).knock(120 * p, 0.0, 0.8, dsp.WOOD, 1.8, 0.3)
    for k in range(7):                                                                            # (lead, that rattles)
        s.click(float(rng.uniform(1500, 3600)) * p, 0.02 + 0.030 * k + float(rng.uniform(0, 0.012)), 0.26 * 0.75 ** k, 0.005)
    return s.out, -25.0, 0.16


def _hold(sr, rng, p):
    """Put aside, on cloth, for later."""
    s = Shot(sr, rng, 0.34)
    s.rush(900 * p, 2400 * p, 0.15, 0.0, 0.7, 0.8, 0.5).knock(340 * p, 0.13, 0.9, dsp.WOOD, 0.7, 0.12).click(1300 * p, 0.13, 0.5, 0.010)
    s.knock(G5 * p, 0.13, 0.35, dsp.GLASS, 0.20, 0.2)
    return s.out, -30.0, 0.12


def _swap(sr, rng, p):
    """One goes, the other comes."""
    s = Shot(sr, rng, 0.44)
    s.rush(900 * p, 2400 * p, 0.14, 0.0, 0.7, 0.8, 0.5).rush(2400 * p, 1100 * p, 0.15, 0.09, 0.6, 0.8, 0.4)
    for at, semi in ((0.10, 0), (0.20, 7)):
        s.knock(G5 * step(semi) * p, at, 0.5, dsp.GLASS, 0.25, 0.22).click(1500 * p, at, 0.5, 0.008).knock(380 * p, at, 0.5, dsp.WOOD, 0.6, 0.10)
    return s.out, -30.0, 0.12


# ---------------------------------------------------------------------------- full rows
def _row(rows: int):
    """So many rows let their light go at once. It takes them a third of a second: the notes run up, and then the light is out."""
    runs = {1: (0, 7, 12), 2: (0, 3, 7, 12), 3: (0, 3, 7, 10, 12, 15), 4: (0, 3, 7, 10, 12, 15, 19, 24)}

    def make(sr, rng, p):
        s = Shot(sr, rng, 0.9 + 0.35 * rows)
        semis, out = runs[rows], 0.19
        for k, semi in enumerate(semis):
            at = out * (k / len(semis)) ** 0.9
            s.knock(G5 * step(semi) * p, at, 0.55 + 0.04 * k, dsp.GLASS, 0.5 + 0.12 * rows, 0.8 + 0.2 * rows)
            s.knock(G4 * step(semi) * p, at, 0.34, dsp.MARIMBA, 0.6, 0.5)
        s.rush(1200 * p, (3600 + 700 * rows) * p, 0.30 + 0.10 * rows, 0.05, 0.5 + 0.16 * rows, 0.7, 0.42)
        for semi in semis[:: 2 if rows < 4 else 1]:                                                # the light itself: a chord, very bright
            s.tone(G5 * step(semi) * p, 0.35 + 0.22 * rows, out, 0.10 + 0.02 * rows, 0.03, 0.25 + 0.12 * rows, ((1, 1.0), (2, 0.4), (3, 0.2)))
        if rows >= 3:
            s.tone(s.bend(130 * p, 49 * p, 0.4, 1.6), 0.4, out, 0.5 * (rows - 1), 0.002, 0.30, ((1, 1.0), (2, 0.3)))
        for _ in range(5 * rows):                                                                  # and splinters of it, all over the floor
            s.knock(G6 * step(SCALE[int(rng.integers(5))] + 12 * int(rng.integers(2))) * p, out + 0.04 + float(rng.random()) * 0.14 * (1 + rows), 0.09, dsp.GLASS, 0.16, 0.25)
        return s.out, -27.5 + 1.5 * rows, 0.18 + 0.03 * rows

    return make


def _combo(sr, rng, p):
    """And another one, and another one. This is the first; every next one is a step higher."""
    s = Shot(sr, rng, 0.8)
    for at, semi, g in ((0.0, 0, 0.9), (0.055, 12, 0.6)):
        s.knock(G4 * step(semi) * p, at, g, dsp.MARIMBA, 0.8, 0.5).knock(G5 * step(semi) * p, at, 0.5 * g, dsp.GLASS, 0.5, 0.7)
    return s.out, -28.0, 0.18


def _twist(sr, rng, p):
    """Turned into a place that nothing could have dropped into."""
    s = Shot(sr, rng, 0.9)
    s.rush(600 * p, 3800 * p, 0.24, 0.0, 0.9, 1.3, 0.7).tone(s.bend(G4 * p, G5 * p, 0.22, 0.6, 0.4, 14.0), 0.22, 0.0, 0.3, 0.01, None, ((1, 1.0), (2, 0.4), (3, 0.2)))
    for k, semi in enumerate((0, 5, 12)):
        s.knock(G5 * step(semi) * p, 0.19 + 0.012 * k, 0.7, dsp.GLASS, 0.55, 0.7)
    s.click(2400 * p, 0.19, 1.0, 0.010).knock(420 * p, 0.19, 0.8, dsp.WOOD, 0.9, 0.14)
    return s.out, -27.0, 0.18


def _again(sr, rng, p):
    """Two hard ones, one after the other: somebody up there is impressed."""
    s = Shot(sr, rng, 1.2)
    for k, semi in enumerate((12, 15, 19, 24)):
        s.knock(G5 * step(semi) * p, 0.05 * k, 0.5 - 0.05 * k, dsp.GLASS, 0.6, 0.9)
    s.rush(3200 * p, 7000 * p, 0.6, 0.05, 0.3, 0.7, 0.3)
    return s.out, -30.0, 0.26


def _fall(sr, rng, p):
    """What lay above comes down into the gap, a whole window's worth of it."""
    s = Shot(sr, rng, 0.42)
    s.tone(s.bend(140 * p, 58 * p, 0.24, 1.6), 0.24, 0.0, 1.3, 0.001, 0.18, ((1, 1.0), (2, 0.3)))
    for k in range(9):
        at = 0.030 * float(rng.random()) + 0.006 * k
        s.click(float(rng.uniform(1700, 3300)) * p, at, 0.45, 0.006).knock(float(rng.uniform(300, 460)) * p, at, 0.35, dsp.WOOD, 0.8, 0.12)
    return s.out, -29.0, 0.10


def _level(sr, rng, p):
    """The frame has something to say as well: a little faster from here on."""
    s = Shot(sr, rng, 1.3)
    for at, semi, g in ((0.0, 7, 0.8), (0.12, 12, 1.0)):
        s.knock(G4 * step(semi) * p, at, g, dsp.MARIMBA, 1.0, 0.7).knock(G5 * step(semi) * p, at, 0.5 * g, dsp.GLASS, 0.8, 1.0)
    s.rush(500 * p, 2600 * p, 0.45, 0.0, 0.35, 0.8, 0.6)
    return s.out, -26.0, 0.22


def _empty(sr, rng, p):
    """Not one stone left. The window hasn't been this clear for a very long time."""
    s = Shot(sr, rng, 2.6)
    for k, semi in enumerate((0, 3, 7, 10, 12, 15, 19, 22, 24)):
        s.knock(G4 * step(semi) * p, 0.065 * k, 0.75, dsp.GLASS, 1.0, 1.5).knock(G5 * step(semi) * p, 0.065 * k, 0.4, dsp.GLASS, 0.8, 1.2)
    for semi in (0, 7, 12, 15):
        s.tone(G3 * step(semi) * p, 1.7, 0.35, 0.22, 0.12, 1.2, ((1, 1.0), (2, 0.5), (3, 0.25)))
    s.rush(1800 * p, 6500 * p, 1.4, 0.2, 0.35, 0.7, 0.4)
    return s.out, -22.0, 0.32


def _hour(sr, rng, p):
    """The next hour: a clock is wound on, tooth by tooth, and then its light is there."""
    s = Shot(sr, rng, 3.0)
    at, gap = 0.0, 0.060
    for k in range(17):
        s.click((1500 + 60 * k) * p, at, 0.42 + 0.02 * k, 0.005).knock((760 + 34 * k) * p, at, 0.24, dsp.BELL, 0.04, 0.06)
        at += gap
        gap *= 0.93
    for semi in (0, 7, 14, 15, 22):                                                                # G D A B flat F
        s.tone(G3 * step(semi) * p, 2.2, 0.30, 0.28, 0.30, 1.5, ((1, 1.0), (2, 0.55), (3, 0.3), (4, 0.15)))
    s.rush(260 * p, 3400 * p, 1.5, 0.05, 0.9, 0.6, 0.45)
    for k in range(9):
        s.knock(G5 * step(SCALE[(k * 2) % 5] + 12 * (k % 2)) * p, 0.45 + 0.11 * k, 0.26, dsp.GLASS, 0.7, 1.0)
    return s.out, -23.0, 0.34


# ---------------------------------------------------------------------------- how it begins and ends
def _start(sr, rng, p):
    """Somebody has touched the window. It wakes up."""
    s = Shot(sr, rng, 1.5)
    s.rush(300 * p, 2200 * p, 0.7, 0.0, 0.7, 0.7, 0.6)
    for k, semi in enumerate((0, 7, 12, 19)):
        s.knock(G4 * step(semi) * p, 0.10 * k, 0.6, dsp.GLASS, 0.9, 1.0)
    s.click(1900 * p, 0.0, 0.7, 0.010).knock(300 * p, 0.0, 0.7, dsp.WOOD, 1.0, 0.15)
    return s.out, -26.0, 0.26


def _tick(sr, rng, p):
    """One second less."""
    s = Shot(sr, rng, 0.30)
    s.knock(G4 * p, 0.0, 0.9, dsp.MARIMBA, 0.6, 0.28).click(2300 * p, 0.0, 0.8, 0.006).knock(1500 * p, 0.0, 0.3, dsp.WOOD, 0.3, 0.06)
    return s.out, -28.0, 0.10


def _time(sr, rng, p):
    """The two minutes are over: one spark at the moon's edge, and then the sun is back."""
    s = Shot(sr, rng, 3.4)
    s.rush(300 * p, 5200 * p, 1.3, 0.0, 1.0, 0.6, 0.35)
    for k, semi in enumerate((0, 7, 12, 15, 19, 24)):
        s.knock(G4 * step(semi) * p, 0.06 * k, 0.8, dsp.GLASS, 1.1, 1.6).knock(G4 * step(semi) * p, 0.06 * k, 0.4, dsp.MARIMBA, 0.8, 0.6)
    for semi in (0, 7, 12, 15, 22):
        s.tone(G3 * step(semi) * p, 2.4, 0.30, 0.26, 0.10, 1.7, ((1, 1.0), (2, 0.5), (3, 0.28), (4, 0.14)))
    return s.out, -21.5, 0.32


def _won(sr, rng, p):
    """A hundred and fifty rows. Every hall of the house has its light again, and G minor turns to major."""
    s = Shot(sr, rng, 4.0)
    for k, semi in enumerate((0, 3, 7, 12, 15, 19, 24)):
        s.knock(G4 * step(semi) * p, 0.10 * k, 0.7, dsp.GLASS, 0.9, 1.3).knock(G4 * step(semi) * p, 0.10 * k, 0.6, dsp.MARIMBA, 0.9, 0.7)
    for semi in (0, 4, 7, 12, 16, 19):                                                             # (this is where the B is)
        s.tone(G3 * step(semi) * p, 2.6, 0.85, 0.30, 0.06, 2.0, ((1, 1.0), (2, 0.5), (3, 0.3), (4, 0.15)))
    for k in range(14):
        s.knock(G6 * step((0, 4, 7, 12)[(k * 3) % 4]) * p, 0.95 + 0.10 * k, 0.24, dsp.GLASS, 0.5, 0.8)
    s.rush(800 * p, 6000 * p, 1.6, 0.6, 0.5, 0.6, 0.35)
    return s.out, -20.5, 0.34


OUT = 0.035                                          # seconds between one row going out and the next, as ``view3d`` shows it


def _out(sr, rng, p):
    """Too much. The window lets go of its light from below, row by row."""
    s = Shot(sr, rng, 1.7)
    s.tone(s.bend(120 * p, 34 * p, 0.8, 1.5), 0.8, 0.0, 1.7, 0.002, 0.55, ((1, 1.0), (2, 0.4), (3, 0.15))).click(700 * p, 0.0, 1.0, 0.020)
    for k in range(20):
        g = 1.0 - 0.03 * k
        s.click((2600 - 80 * k) * p, OUT * k, 0.6 * g, 0.006).knock(G5 * step(-SCALE[k % 5] - 12 * (k // 5) + 12) * p, OUT * k, 0.24 * g, dsp.GLASS, 0.10, 0.14)
    s.rush(1800 * p, 120 * p, 1.0, 0.0, 0.8, 0.7, 0.10)
    return s.out, -22.0, 0.20


def _lost(sr, rng, p):
    """It is only a window. There will be another hour."""
    s = Shot(sr, rng, 2.6)
    for k, semi in enumerate((10, 7, 3, 0)):                                                       # F D B flat G
        s.knock(G4 * step(semi) * p, 0.23 * k, 0.9, dsp.MARIMBA, 1.4, 0.8).tone(G3 * step(semi) * p, 0.7, 0.23 * k, 0.28, 0.02, 0.5, ((1, 1.0), (2, 0.45), (3, 0.2)))
    for semi in (-12, -5, 3):
        s.tone(G3 * step(semi) * p, 1.4, 0.95, 0.32, 0.06, 1.1, ((1, 1.0), (2, 0.4), (3, 0.15)))
    return s.out, -23.0, 0.28


# ---------------------------------------------------------------------------- now and then: the Library
def _robin(sr, rng, p):
    """Somebody has come to see what all the light is about."""
    s = Shot(sr, rng, 2.3)
    for at, lo, hi, sec in ((0.0, 3000, 4300, 0.10), (0.15, 4400, 3500, 0.09), (0.30, 3300, 3300, 0.06), (0.38, 3900, 3900, 0.06), (0.46, 3300, 4600, 0.16),
                            (1.10, 4200, 3100, 0.12), (1.26, 3400, 4700, 0.08), (1.38, 4700, 3300, 0.24)):
        s.tone(s.bend(lo * p, hi * p, sec, 1.2, 0.5, 34.0), sec, at, 0.8, 0.012, None, ((1, 1.0), (2, 0.12)))
    return s.out, -32.0, 0.38


def _globe(sr, rng, p):
    """The globe goes round by itself, a whole day of it, and stops somewhere else."""
    s = Shot(sr, rng, 2.4)
    at, gap = 0.0, 0.055
    while at < 2.0:
        g = 1.0 - at / 2.6
        s.click(1300 * p, at, 0.5 * g, 0.006).knock(float(rng.uniform(520, 560)) * p, at, 0.30 * g, dsp.WOOD, 0.4, 0.07)
        at += gap
        gap *= 1.10
    s.rush(260 * p, 180 * p, 1.9, 0.0, 0.5, 1.0, 0.15).rush(1700 * p, 1100 * p, 0.5, 0.0, 0.25, 4.0, 0.3)
    return s.out, -32.0, 0.20


def _page(sr, rng, p):
    """A loose page. It has been waiting for a draught since last autumn."""
    s = Shot(sr, rng, 2.2)
    for at, sec, g in ((0.0, 0.32, 1.0), (0.42, 0.28, 0.6), (0.86, 0.34, 0.7), (1.40, 0.30, 0.5)):
        s.rush(2400 * p, 4200 * p, sec, at, g, 0.8, 0.4)
        for _ in range(7):
            s.click(float(rng.uniform(2600, 6000)) * p, at + sec * float(rng.random()), 0.22 * g, 0.004)
    s.rush(1500 * p, 900 * p, 0.25, 1.85, 0.6, 0.8, 0.2)
    return s.out, -34.0, 0.22


# ---------------------------------------------------------------------------- the Bath
def _orange(sr, rng, p):
    """An orange has decided to go swimming: tock, tock, and plop."""
    s = Shot(sr, rng, 2.3)
    for at, g in ((0.0, 1.0), (0.42, 0.7)):
        s.knock(230 * p, at, 1.2 * g, dsp.WOOD, 1.2, 0.18).click(800 * p, at, 0.5 * g, 0.012)
    t = 0.86
    s.tone(s.bend(300 * p, 900 * p, 0.12, 0.6), 0.12, t + 0.03, 1.2, 0.004, 0.10).rush(1400 * p, 3200 * p, 0.35, t, 0.8, 0.8, 0.15)
    for k in range(6):
        at = t + 0.16 + 0.13 * k
        s.tone(s.bend(700 * p * (1 + 0.1 * k), 1300 * p, 0.05, 0.7), 0.05, at, 0.35 * 0.75 ** k, 0.003, 0.04)
    return s.out, -28.0, 0.45


def _gull(sr, rng, p):
    """A gull past the window, on its way to somebody else's lunch."""
    s = Shot(sr, rng, 2.0)
    for at, sec, hz, g in ((0.0, 0.30, 1390, 0.7), (0.36, 0.30, 1460, 1.0), (0.72, 0.24, 1380, 0.8), (1.02, 0.24, 1330, 0.6), (1.30, 0.30, 1270, 0.4)):
        n = dsp.samples(sec, sr)
        k = np.linspace(0.0, 1.0, n)
        v = dsp.saw(hz * p * (0.74 + 0.42 * np.sin(math.pi * k ** 0.7)), n, sr)
        s.put((dsp.bandpass(v, 1700, sr, 1.8) + 0.6 * dsp.bandpass(v, 3100, sr, 2.4)) * np.sin(math.pi * k) ** 0.6, at, g)
    return s.dark(4000).out, -34.0, 0.5


def _boat(sr, rng, p):
    """A small boat with a big horn, saying good day to the lighthouse."""
    s = Shot(sr, rng, 3.0)
    for at, sec, g in ((0.0, 0.42, 0.8), (0.62, 1.4, 1.0)):
        for semi, k in ((-5, 1.0), (3, 0.7)):                                                      # D and B flat
            s.tone(s.bend(G3 * step(semi) * 0.985 * p, G3 * step(semi) * p, sec, 0.3), sec, at, 0.5 * g * k, 0.05, None, ((1, 1.0), (2, 0.7), (3, 0.5), (4, 0.3), (5, 0.18)))
    return s.dark(1100).out, -31.0, 0.55


# ---------------------------------------------------------------------------- the Station
def _train(sr, rng, p):
    """The one at twenty past eight, over the bridge, right on time."""
    s = Shot(sr, rng, 5.4)
    s.rush(120 * p, 180 * p, 5.0, 0.0, 1.9, 0.7, 0.5).rush(900 * p, 1700 * p, 4.6, 0.2, 0.24, 0.8, 0.5)
    for k in range(12):
        at = 0.25 + 0.40 * k
        g = math.sin(math.pi * (k + 1) / 13.0)
        for d in (0.0, 0.10):
            s.knock(165 * p, at + d, 0.9 * g, dsp.WOOD, 1.2, 0.14).click(800 * p, at + d, 0.35 * g, 0.016)
    for at, sec in ((0.7, 0.32), (1.12, 0.75)):                                                    # its whistle: G and B flat
        for semi in (0, 3):
            s.tone(G5 * step(semi) * p, sec, at, 0.12, 0.05, None, ((1, 1.0), (2, 0.4), (3, 0.15)))
    return s.dark(1900).out, -30.0, 0.5


def _pigeon(sr, rng, p):
    """A pigeon with no ticket."""
    s = Shot(sr, rng, 2.4)
    for k in range(9):
        s.rush(520 * p, 1300 * p, 0.075, 0.080 * k + 0.0012 * k * k, 0.9 - 0.05 * k, 0.8, 0.3).click(900 * p, 0.080 * k, 0.25, 0.012)
    for at, sec in ((1.15, 0.22), (1.42, 0.50)):                                                   # and what it thinks of us
        n = dsp.samples(sec, sr)
        k = np.linspace(0.0, 1.0, n)
        v = dsp.saw(np.full(n, 232.0 * p) * (1 + 0.12 * np.sin(math.pi * k)), n, sr) * (0.6 + 0.4 * np.sin(TAU * 24 * k * sec))
        s.put(dsp.bandpass(v, 480, sr, 2.4) * np.sin(math.pi * k) ** 0.6, at, 0.9)
    return s.out, -33.0, 0.42


def _steam(sr, rng, p):
    """Something large and tired lets go of its breath."""
    s = Shot(sr, rng, 3.0)
    s.rush(2200 * p, 3600 * p, 2.6, 0.0, 1.0, 0.6, 0.12).rush(420 * p, 260 * p, 2.0, 0.0, 0.5, 0.7, 0.10)
    s.knock(190 * p, 0.0, 0.7, dsp.WOOD, 1.4, 0.25).knock(820 * p, 0.02, 0.18, dsp.BELL, 0.4, 0.5)
    return s.dark(5200).out, -33.0, 0.45


# ---------------------------------------------------------------------------- the Ice Hall
def _sled(sr, rng, p):
    """Four dogs, one sled, and no road. Everybody is enjoying it but the driver."""
    s = Shot(sr, rng, 3.6)
    s.rush(1500 * p, 2600 * p, 3.4, 0.0, 0.7, 0.7, 0.5)
    for at, hz, g in ((0.35, 520, 0.8), (0.62, 560, 0.7), (1.20, 470, 1.0), (1.44, 490, 0.8), (2.05, 540, 0.8), (2.62, 500, 0.6)):
        n = dsp.samples(0.13, sr)
        k = np.linspace(0.0, 1.0, n)
        v = dsp.saw(hz * p * (1.25 - 0.5 * k), n, sr) + 0.5 * dsp.noise(n, rng, "pink")
        s.put((dsp.bandpass(v, 900, sr, 1.6) + 0.6 * dsp.bandpass(v, 1900, sr, 2.0)) * np.sin(math.pi * k ** 0.6) ** 1.2, at, g)
    return s.dark(3000).out, -33.0, 0.55


def _icicle(sr, rng, p):
    """It has been hanging there since the last ice age. That was long enough."""
    s = Shot(sr, rng, 1.8)
    s.click(3800 * p, 0.0, 0.9, 0.006).knock(2300 * p, 0.0, 0.3, dsp.GLASS, 0.08, 0.1)
    t = 0.78                                                                                      # (as long as it takes to fall)
    s.click(2600 * p, t, 1.4, 0.014).rush(5200 * p, 3000 * p, 0.22, t, 0.6, 0.7, 0.05)
    for _ in range(18):
        s.knock(float(rng.uniform(2200, 5600)) * p, t + 0.55 * float(rng.random()) ** 1.8, float(rng.uniform(0.15, 0.6)), dsp.GLASS, 0.12, 0.25)
    return s.out, -30.0, 0.5


def _groan(sr, rng, p):
    """The ice under all of it moves by the breadth of a hair, and says so."""
    s = Shot(sr, rng, 3.8)
    s.tone(s.bend(G3 * p, G2 * p, 1.7, 0.5, 0.5, 3.0), 1.7, 0.0, 0.9, 0.12, None, ((1, 1.0), (2, 0.5), (3, 0.35), (5, 0.12)))
    s.tone(s.bend(G4 * p, G3 * p, 0.6, 0.4), 0.6, 0.25, 0.30, 0.01, 0.4).tone(s.bend(G2 * step(7) * p, G2 * p, 1.6, 0.6, 0.4, 4.0), 1.6, 1.5, 0.7, 0.2, None, ((1, 1.0), (2, 0.4), (3, 0.2)))
    s.rush(160 * p, 90 * p, 3.2, 0.0, 1.2, 0.7, 0.3)
    return s.dark(1500).out, -29.0, 0.6


# ---------------------------------------------------------------------------- the Observatory
def _orrery(sr, rng, p):
    """All the small worlds are wound up for another year."""
    s = Shot(sr, rng, 3.4)
    for k in range(26):
        at = 0.085 * k
        s.click((2100 if k % 3 else 1500) * p, at, 0.35 + 0.25 * math.sin(math.pi * k / 26), 0.004)
    for k, semi in enumerate((0, 10, 7, 15, 12, 19)):
        s.knock(G5 * step(semi) * p, 0.20 + 0.36 * k, 0.55, dsp.GLASS, 0.8, 1.1)
    return s.out, -32.0, 0.4


def _comet(sr, rng, p):
    """A wish, if you have one to spare."""
    s = Shot(sr, rng, 2.8)
    s.rush(7000 * p, 1800 * p, 1.8, 0.0, 0.5, 0.7, 0.25)
    for k in range(16):
        s.knock(G6 * step(SCALE[(15 - k) % 5] + 12 * ((15 - k) // 5) - 12) * p, 0.075 * k, 0.50 - 0.025 * k, dsp.GLASS, 0.5, 0.8)
    return s.out, -33.0, 0.5


def _scope(sr, rng, p):
    """The telescope has seen enough over there, and looks somewhere else."""
    s = Shot(sr, rng, 2.2)
    for k in range(22):
        at = 0.066 * k + 0.008 * math.sin(k)
        s.click((1800 + 24 * k) * p, at, 0.55, 0.004).knock((880 + 12 * k) * p, at, 0.20, dsp.BELL, 0.03, 0.05)
    s.rush(420 * p, 560 * p, 1.4, 0.0, 0.35, 1.4, 0.5).knock(310 * p, 1.52, 1.0, dsp.WOOD, 1.0, 0.18).click(1500 * p, 1.52, 0.8, 0.010)
    return s.out, -32.0, 0.35


# ---------------------------------------------------------------------------- the Eclipse
def _shutter(sr, rng, p):
    """Hold still, sun. Clack."""
    s = Shot(sr, rng, 1.5)
    for k in range(7):                                                                             # (it is wound first)
        s.click((1500 + 90 * k) * p, 0.045 * k, 0.35, 0.004)
    for at, g in ((0.62, 1.0), (0.80, 0.8)):
        s.click(2500 * p, at, 1.2 * g, 0.007).knock(640 * p, at, 0.7 * g, dsp.WOOD, 0.5, 0.09).knock(1700 * p, at, 0.25 * g, dsp.BELL, 0.06, 0.09)
    s.rush(1500 * p, 500 * p, 0.6, 0.64, 0.45, 0.7, 0.05)
    return s.out, -30.0, 0.18


def _hawk(sr, rng, p):
    """It has a better seat than anybody."""
    s = Shot(sr, rng, 2.2)
    for at, sec, g in ((0.0, 0.75, 1.0), (1.05, 0.85, 0.7)):
        n = dsp.samples(sec, sr)
        k = np.linspace(0.0, 1.0, n)
        v = dsp.saw(p * (2650 - 900 * k ** 0.8) * (1 + 0.012 * np.sin(TAU * 31 * k * sec)), n, sr) + 0.8 * dsp.noise(n, rng)
        s.put((dsp.bandpass(v, 2700 - 700 * k, sr, 3.0) + 0.4 * dsp.bandpass(v, 4600, sr, 3.0)) * np.minimum(1.0, k / 0.06) * (1.0 - k) ** 0.8, at, g)
    return s.dark(5000).out, -34.0, 0.6


def _dune(sr, rng, p):
    """Dunes can sing. Hardly anybody has been there when they did."""
    s = Shot(sr, rng, 4.2)
    n = dsp.samples(4.0, sr)
    k = np.linspace(0.0, 1.0, n)
    near = np.sin(math.pi * k) ** 1.2
    v = sum(dsp.additive(np.full(n, f * p), n, sr, [(1, 1.0), (2, 0.3), (3, 0.12)]) for f in (G2, G2 + 0.8, G2 * 1.5, G2 * step(15)))
    s.put(v * near * (0.8 + 0.2 * np.sin(TAU * 6 * k * 4.0)), 0.0, 0.30)
    s.rush(1600 * p, 3800 * p, 3.8, 0.0, 0.9, 0.7, 0.45)
    return s.out, -32.0, 0.35


SHOTS = {
    "bf_slide": _slide, "bf_turn": _turn, "bf_slip": _slip, "bf_stuck": _stuck, "bf_sink": _sink, "bf_touch": _touch, "bf_set": _set, "bf_note": _note,
    "bf_drop": _drop, "bf_thud": _thud, "bf_hold": _hold, "bf_swap": _swap,
    "bf_row1": _row(1), "bf_row2": _row(2), "bf_row3": _row(3), "bf_row4": _row(4), "bf_combo": _combo, "bf_twist": _twist, "bf_again": _again, "bf_fall": _fall,
    "bf_level": _level, "bf_empty": _empty, "bf_hour": _hour, "bf_start": _start, "bf_tick": _tick, "bf_time": _time, "bf_won": _won, "bf_out": _out, "bf_lost": _lost,
    "bf_robin": _robin, "bf_globe": _globe, "bf_page": _page, "bf_orange": _orange, "bf_gull": _gull, "bf_boat": _boat,
    "bf_train": _train, "bf_pigeon": _pigeon, "bf_steam": _steam, "bf_sled": _sled, "bf_icicle": _icicle, "bf_groan": _groan,
    "bf_orrery": _orrery, "bf_comet": _comet, "bf_scope": _scope, "bf_shutter": _shutter, "bf_hawk": _hawk, "bf_dune": _dune}
# heard within moments: made before the game opens
SOON = ("bf_start", "bf_slide", "bf_turn", "bf_stuck", "bf_sink", "bf_touch", "bf_set", "bf_note", "bf_drop", "bf_thud", "bf_hold", "bf_swap", "bf_row1", "bf_fall")

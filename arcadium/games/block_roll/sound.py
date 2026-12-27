"""Tumble Block's sounds, made in code.

- **An air for each lake** (``BEDS``), a seamless loop: water lapping at the pillars and warblers in the reeds, a warm evening
  of crickets and frogs, wind over ice, and at night the crystals' own hum. Now and then something is heard over it (``FAR``).
- **The block** is three sounds at once: how heavy it is, what it lands on (``GROUND``: limestone, sandstone, snow or polished
  stone), and the amber, which rings (``NOTE``): a high note when it stands, a lower one when it lies, and one for each cube.
- **The temple**: plates, the bridges whose pillars they raise out of the water or let down again, clay that complains before it
  breaks, the gate that parts the block, and the way home.
- **The lake**, which takes whatever falls: with a splash, or through its ice.

The music is in D major, so everything with a pitch is tuned to that key. Loops never click where they repeat (see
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
D4 = 293.665
D5 = D4 * 2
A4 = 440.0


# ---------------------------------------------------------------------------- the four lakes
def meadow(rate: int) -> np.ndarray:
    """A summer morning: clear water against stone, a breeze in the reeds, and whoever lives in them."""
    s = Loop(rate, 12.0, 81)
    lap = s.swell(5, 0.75, 1.8) * s.swell(3, 0.4)
    s.add(s.noise(180, 1300, 0.9) * lap, 0.9, 61)
    s.add(s.noise(700, 3600, 0.5) * s.specks(26, 0.05, 0.2, 1.0) * lap, 0.55, 29, -0.3)              # it runs back between the stones
    s.add(s.noise(1500, 6200, 0.5) * s.swell(1, 0.8, 1.5) * s.swell(17, 0.3), 0.14, 37, 0.3)
    sing = s.swell(2, 0.97, 2.0)
    for k, (hz, beats, count) in enumerate(((3951, 80, 20), (4699, 110, 16), (3136, 60, 12))):       # a warbler
        s.add(s.tone(hz, 4.0, beats) * s.specks(count, 0.05, 0.16, 0.6) * sing, 0.065, 19, 0.55 - 0.1 * k)
    return s.done()


def dusk(rate: int) -> np.ndarray:
    """The end of a warm day: hardly a ripple, crickets on the banks, and frogs that have only begun."""
    s = Loop(rate, 12.0, 82)
    s.add(s.noise(110, 720, 1.1) * s.swell(2, 0.5) * s.swell(5, 0.3), 0.9, 79)
    s.add(s.noise(500, 2400, 0.6) * s.specks(15, 0.08, 0.26, 1.1), 0.4, 31, 0.25)
    for hz, every, at, pan, pulses in ((4310, 1.0, 0.15, -0.65, 3), (3890, 1.5, 0.6, 0.6, 4), (4640, 1.2, 0.4, 0.1, 2)):
        when = (s.t * s.seconds - at) % every
        chirp = sum(np.sin(np.clip((when - c * 0.048) / 0.032, 0, 1) * math.pi) ** 2 for c in range(pulses))
        s.add(s.tone(hz) * chirp * s.swell(1, 0.7), 0.05, 0, pan)
    for hz, count, pan in ((196.0, 9, -0.5), (247.0, 7, 0.4)):                                       # a long way off
        s.add(s.tone(hz, 1.5, 200) * (0.5 + 0.5 * s.tone(46)) * s.specks(count, 0.14, 0.3, 0.6) * s.swell(1, 0.8), 0.1, 41, pan)
    return s.done()


def frost(rate: int) -> np.ndarray:
    """Wind over a lake that has stopped. It carries snow, and whistles where the pillars stand close."""
    s = Loop(rate, 12.0, 83)
    s.add(s.noise(130, 860, 0.9) * s.swell(1, 0.55) * s.swell(3, 0.3), 0.85, 83)
    s.add(s.noise(2600, 8800, 0.3) * s.swell(1, 0.9, 1.7) * s.swell(13, 0.35), 0.11, 47, -0.2)
    for hz, times, level, pan in ((587.3, 2, 0.26, 0.35), (740.0, 1, 0.16, -0.45), (1174.7, 3, 0.07, 0.0)):
        s.add(s.noise(hz * 0.96, hz * 1.04, 0.0) * s.swell(times, 0.96, 2.5) * s.swell(7, 0.3), level, 41, pan)
    for hz, count, pan in ((2349.3, 6, -0.4), (3520.0, 5, 0.5)):                                     # an icicle
        s.add(s.tone(hz) * s.specks(count, 0.12, 0.4, 0.9), 0.035, 23, pan)
    return s.done()


def neon(rate: int) -> np.ndarray:
    """Night, and nothing moves. The crystals hum to one another across the black water."""
    s = Loop(rate, 12.0, 84)
    for hz, times, level, pan in ((73.4, 1, 0.42, 0.0), (146.8, 2, 0.34, -0.3), (220.0, 1, 0.26, 0.35), (293.7, 3, 0.14, 0.1), (370.0, 2, 0.08, -0.4)):
        s.add((s.tone(hz) + s.tone(hz + 0.25)) * s.swell(times, 0.6, 1.3), level, 59, pan)
    for hz, times, level, pan in ((1174.7, 3, 0.03, -0.5), (1480.0, 4, 0.022, 0.5), (1760.0, 2, 0.022, 0.1), (2217.5, 5, 0.012, -0.2)):
        s.add((s.tone(hz) + s.tone(hz + 0.5)) * s.swell(times, 0.97, 2.6), level, 31, pan)
    s.add(s.noise(120, 700, 1.0) * s.swell(2, 0.5), 0.22, 89)
    for hz, count, pan in ((987.8, 5, 0.5), (1318.5, 4, -0.5)):
        s.add(s.tone(hz, 1.0, 40) * s.specks(count, 0.05, 0.12, 0.8), 0.05, 53, pan)
    return s.done()


PLACES = ("meadow", "dusk", "frost", "neon")          # by the number of a level's world
BEDS = {"meadow": meadow, "dusk": dusk, "frost": frost, "neon": neon}
BED_LEVEL = {"meadow": 0.2, "dusk": 0.21, "frost": 0.2, "neon": 0.065}         # (the last is all tone, and loud for its size)
# heard now and then: what, how loud, and the least and most seconds between
FAR = {"meadow": ((("tb_fish", 0.3), ("tb_swallow", 0.14), ("tb_dragonfly", 0.17)), 7.0, 15.0),
       "dusk": ((("tb_fish", 0.28), ("tb_frog", 0.2), ("tb_bell", 0.15)), 7.0, 15.0),
       "frost": ((("tb_sing", 0.22), ("tb_groan", 0.26), ("tb_gust", 0.24)), 8.0, 16.0),
       "neon": ((("tb_drop", 0.24), ("tb_hum", 0.18), ("tb_shoal", 0.15)), 7.0, 15.0)}


def air(place: str) -> str:
    """The key of a lake's bed."""
    return f"tb_air_{place}"


def loops() -> dict:
    """Every loop, by key: what ``Audio.loop`` and ``Audio.prepare_loops`` need. Two play at once while one lake fades over
    into another, and otherwise one."""
    return {air(key): make for key, make in BEDS.items()}


# ---------------------------------------------------------------------------- the block, and what it lands on
GROUND = {"meadow": "tb_lime", "dusk": "tb_sand", "frost": "tb_snow", "neon": "tb_slick"}
PLATE = (1.0, 1.125, 0.75)                                                   # a note for each colour of plate
NOTE = {"stand": 1.0, "lie": 0.75, "blue": 1.5, "pink": 1.25}               # over D5: D, the A under it, and A and F sharp for the cubes
SCALE = (1.0, 1.125, 1.25, 1.333, 1.5, 1.667, 1.875, 2.0)                   # D major, for stars that light up one after another


def _tick(sr, rng, p):
    """Its edge takes the weight, and the rest of it lets go of the floor."""
    s = Shot(sr, rng, 0.12)
    s.knock(620 * p, 0.0, 0.8, dsp.WOOD, 0.5, 0.08).click(1500 * p, 0.0, 0.5, 0.008)
    return s.out, -24.7, 0.04


def _thud(sr, rng, p):
    """Two metres of amber and gold come down flat."""
    s = Shot(sr, rng, 0.5)
    s.tone(s.bend(150 * p, 55 * p, 0.2), 0.2, 0.0, 2.0, 0.001, 0.16).knock(147 * p, 0.0, 0.9, dsp.WOOD, 0.9, 0.2).click(900 * p, 0.0, 0.6, 0.012)
    return s.out, -19.0, 0.12


def _lime(sr, rng, p):
    """On limestone: a clean clap, and a little of it comes off."""
    s = Shot(sr, rng, 0.45)
    s.click(1700 * p, 0.0, 1.0, 0.014).knock(410 * p, 0.0, 0.7, dsp.WOOD, 0.6, 0.14)
    for _ in range(5):
        s.click(float(rng.uniform(2200, 4200)) * p, 0.03 + 0.18 * float(rng.random()), 0.22, 0.008)
    return s.out, -25, 0.14


def _sand(sr, rng, p):
    """On sandstone: softer, and it grates."""
    s = Shot(sr, rng, 0.45)
    s.rush(1500 * p, 700 * p, 0.22, 0.0, 1.2, 0.6, 0.08).knock(300 * p, 0.0, 0.5, dsp.WOOD, 0.5, 0.12)
    for _ in range(14):
        s.click(float(rng.uniform(1600, 5200)) * p, 0.24 * float(rng.random()) ** 1.5, 0.25, 0.006)
    return s.out, -25, 0.1


def _snow(sr, rng, p):
    """On a floor with a night's snow on it: it packs down with a crunch."""
    s = Shot(sr, rng, 0.45)
    for _ in range(42):
        at = 0.2 * float(rng.random()) ** 1.3
        s.click(float(rng.uniform(900, 4200)) * p, at, float(rng.uniform(0.2, 0.9)) * (1.0 - 3.6 * at), 0.012, 0.8)
    s.rush(2600 * p, 900 * p, 0.24, 0.0, 0.7, 0.6, 0.12)
    return s.out, -25, 0.06


def _slick(sr, rng, p):
    """On polished stone: hard, bright, and the lines in it answer."""
    s = Shot(sr, rng, 0.8)
    s.click(3100 * p, 0.0, 0.8, 0.008).knock(740 * p, 0.0, 0.7, dsp.BELL, 0.14, 0.2)
    s.tone(D5 * 4 * p, 0.6, 0.01, 0.09, 0.02, 0.45).tone(D5 * 3 * p, 0.6, 0.01, 0.07, 0.02, 0.4)
    return s.out, -25, 0.24


def _ring(sr, rng, p):
    """The amber rings, with the light still swinging in it."""
    s = Shot(sr, rng, 1.0)
    s.knock(D5 * p, 0.0, 1.0, dsp.GLASS, 0.5, 0.8).knock(D5 * 2 * p, 0.004, 0.35, dsp.GLASS, 0.35, 0.5).knock(D4 * p, 0.0, 0.3, dsp.BELL, 0.3, 0.5)
    return s.out, -25, 0.2


def _bump(sr, rng, p):
    """One cube against the other: gold on gold, and neither gives way."""
    s = Shot(sr, rng, 0.45)
    for at, g in ((0.0, 1.0), (0.07, 0.45)):
        s.knock(A4 * p, at, 0.7 * g, dsp.BELL, 0.2, 0.25).click(2300 * p, at, 0.7 * g, 0.006)
    s.tone(s.bend(170 * p, 90 * p, 0.09), 0.09, 0.0, 0.8, 0.001, 0.07)
    return s.out, -25, 0.12


# ---------------------------------------------------------------------------- plates and bridges
def _press(sr, rng, p):
    """A plate gives by the thickness of a coin, and something under the temple has heard it."""
    s = Shot(sr, rng, 1.1)
    s.click(1900 * p, 0.0, 0.9, 0.007).knock(D4 * p, 0.0, 0.9, dsp.BELL, 0.6, 0.9).knock(D5 * p, 0.05, 0.6, dsp.GLASS, 0.5, 0.8)
    s.click(1300 * p, 0.07, 0.5, 0.008)
    return s.out, -24, 0.2


def _slide(sr, rng, p):
    """Stone past stone."""
    s = Shot(sr, rng, 0.65)
    s.rush(500 * p, 1300 * p, 0.5, 0.0, 1.4, 0.7, 0.4)
    for k in range(9):
        s.click(float(rng.uniform(700, 1800)) * p, 0.05 * k + 0.02 * float(rng.random()), 0.3, 0.012)
    s.knock(280 * p, 0.42, 0.6, dsp.WOOD, 0.6, 0.12)
    return s.out, -24.8, 0.08


def _pour(sr, rng, p):
    """Pillars come up out of the lake, and it runs off them."""
    s = Shot(sr, rng, 1.5)
    s.rush(520 * p, 2100 * p, 1.3, 0.0, 1.1, 0.6, 0.3).rush(2600 * p, 4600 * p, 1.1, 0.1, 0.35, 0.5, 0.4)
    for _ in range(26):
        at = 0.15 + 1.2 * float(rng.random()) ** 0.8
        hz = float(rng.uniform(600, 1700)) * p
        s.tone(s.bend(hz, hz * 1.5, 0.045), 0.045, at, 0.3 * (1.5 - at), 0.003, 0.04)
    return s.out, -28, 0.24


def _gulp(sr, rng, p):
    """They go down again, and it closes over them."""
    s = Shot(sr, rng, 1.2)
    s.rush(1700 * p, 320 * p, 1.0, 0.0, 1.1, 0.6, 0.3)
    for at, hz in ((0.3, 320), (0.44, 240), (0.52, 410), (0.68, 190)):
        s.tone(s.bend(hz * p, hz * 1.7 * p, 0.12), 0.12, at, 0.7, 0.01, 0.1)
    return s.out, -28, 0.24


def _lock(sr, rng, p):
    """A bridge is up, and stays."""
    s = Shot(sr, rng, 0.7)
    s.tone(s.bend(120 * p, 62 * p, 0.16), 0.16, 0.0, 1.4, 0.001, 0.13).knock(230 * p, 0.0, 0.8, dsp.WOOD, 0.9, 0.14)
    s.knock(D4 * 1.5 * p, 0.02, 0.4, dsp.BELL, 0.3, 0.5)
    return s.out, -24, 0.18


def _rising(sr, rng, p):
    """A whole temple comes up out of its lake."""
    s = Shot(sr, rng, 1.9)
    s.rush(70 * p, 190 * p, 1.5, 0.0, 2.4, 0.7, 0.45).rush(420 * p, 1900 * p, 1.6, 0.05, 0.9, 0.6, 0.45)
    for _ in range(18):
        at = 1.4 * float(rng.random())
        hz = float(rng.uniform(500, 1500)) * p
        s.tone(s.bend(hz, hz * 1.5, 0.05), 0.05, at, 0.22, 0.003, 0.04)
    for k, step in enumerate((1.0, 1.5, 2.0)):
        s.tone(D4 * step * p, 1.1, 0.35 + 0.16 * k, 0.12, 0.25, 0.9, ((1, 1.0), (2, 0.35)))
    return s.out, -27, 0.4


# ---------------------------------------------------------------------------- what breaks, and what falls
def _creak(sr, rng, p):
    """The block lies on baked clay. It holds. It would rather not."""
    s = Shot(sr, rng, 0.6)
    at = 0.0
    for _ in range(9):
        s.click(float(rng.uniform(1100, 3400)) * p, at, float(rng.uniform(0.3, 1.0)), 0.007).knock(float(rng.uniform(700, 1300)) * p, at, 0.3, dsp.WOOD, 0.3, 0.05)
        at += float(rng.uniform(0.02, 0.09))
    return s.out, -28, 0.12


def _crack(sr, rng, p):
    """It breaks right through, all of it at once."""
    s = Shot(sr, rng, 0.8)
    s.click(2600 * p, 0.0, 1.0, 0.02).knock(520 * p, 0.0, 0.8, dsp.WOOD, 0.6, 0.12).tone(s.bend(210 * p, 90 * p, 0.12), 0.12, 0.0, 0.8, 0.001, 0.1)
    for _ in range(20):
        at = 0.5 * float(rng.random()) ** 1.7
        s.knock(float(rng.uniform(900, 3600)) * p, at, float(rng.uniform(0.15, 0.6)) * (1.0 - 1.6 * at), dsp.WOOD, 0.5, 0.06)
    return s.out, -22, 0.1


def _crumbs(sr, rng, p):
    """And its pieces find the water, one after another."""
    s = Shot(sr, rng, 0.9)
    for _ in range(9):
        at = 0.6 * float(rng.random())
        hz = float(rng.uniform(420, 1100)) * p
        s.tone(s.bend(hz, hz * 1.9, 0.07), 0.07, at, float(rng.uniform(0.3, 0.8)), 0.004, 0.06).rush(2200 * p, 1200 * p, 0.09, at, 0.5, 0.7, 0.15)
    return s.out, -28, 0.3


def _fall(sr, rng, p):
    """It goes over the edge, and there is a good deal of air first."""
    s = Shot(sr, rng, 0.9)
    s.tone(s.bend(D5 * p, D4 * 0.5 * p, 0.8, 1.3), 0.8, 0.0, 0.5, 0.02, None, ((1, 1.0), (2, 0.2))).rush(1800 * p, 260 * p, 0.8, 0.0, 0.8, 0.6, 0.35)
    return s.out, -22, 0.2


def _splash(sr, rng, p):
    """The lake takes it."""
    s = Shot(sr, rng, 1.7)
    s.tone(s.bend(190 * p, 62 * p, 0.2), 0.2, 0.0, 1.3, 0.002, 0.18).rush(1500 * p, 500 * p, 0.75, 0.0, 2.2, 0.5, 0.05).rush(4800 * p, 2100 * p, 0.6, 0.02, 0.7, 0.5, 0.12)
    for _ in range(26):
        at = 0.25 + 1.2 * float(rng.random()) ** 1.4
        hz = float(rng.uniform(500, 1900)) * p
        s.tone(s.bend(hz, hz * 1.6, 0.05), 0.05, at, 0.4 * (1.6 - at), 0.003, 0.045)
    return s.out, -21, 0.3


def _ice(sr, rng, p):
    """Or it goes through the ice, and the crack runs off under the pillars."""
    s = Shot(sr, rng, 1.8)
    s.click(1900 * p, 0.0, 1.0, 0.03).tone(s.bend(230 * p, 70 * p, 0.18), 0.18, 0.0, 1.2, 0.001, 0.15).rush(900 * p, 380 * p, 0.7, 0.05, 1.3, 0.6, 0.1)
    for _ in range(24):
        at = 0.7 * float(rng.random()) ** 1.6
        s.knock(float(rng.uniform(1500, 5200)) * p, at, float(rng.uniform(0.15, 0.5)) * (1.1 - at), dsp.GLASS, 0.12, 0.14)
    s.tone(s.bend(2600 * p, 310 * p, 0.5, 0.35), 0.5, 0.06, 0.4, 0.002, 0.4)
    return s.out, -21, 0.4


# ---------------------------------------------------------------------------- two, one, and home
def _split(sr, rng, p):
    """The gate parts it: one note goes one way, and one the other."""
    s = Shot(sr, rng, 1.6)
    s.rush(500 * p, 3800 * p, 0.5, 0.0, 0.6, 0.7, 0.6).knock(D5 * p, 0.0, 0.8, dsp.GLASS, 0.6, 0.9)
    for k, step in enumerate((1.0, 1.125, 1.25)):
        s.knock(D5 * step * p, 0.1 + 0.09 * k, 0.5, dsp.GLASS, 0.5, 0.7)
    for k, step in enumerate((1.0, 1.25, 1.5)):
        s.knock(D5 * step * p, 0.14 + 0.09 * k, 0.5, dsp.GLASS, 0.6, 0.9)
    return s.out, -23, 0.35


def _join(sr, rng, p):
    """And here they meet again."""
    s = Shot(sr, rng, 1.5)
    s.click(2400 * p, 0.0, 0.8, 0.006).knock(A4 * p, 0.0, 0.6, dsp.BELL, 0.3, 0.4)
    for at, step, g in ((0.0, 1.5, 0.5), (0.0, 1.25, 0.5), (0.13, 1.0, 1.0), (0.13, 0.5, 0.6)):
        s.knock(D5 * step * p, at, g, dsp.GLASS, 0.7, 1.1)
    return s.out, -23, 0.3


def _pick(sr, rng, p):
    """The other one wakes up."""
    s = Shot(sr, rng, 0.5)
    s.knock(D5 * p, 0.0, 0.9, dsp.GLASS, 0.3, 0.35).click(2600 * p, 0.0, 0.3, 0.004)
    return s.out, -27, 0.14


def _undo(sr, rng, p):
    """Time goes back over one move: the same blow, the wrong way round."""
    s = Shot(sr, rng, 0.34)
    n = dsp.samples(0.3, sr)
    k = np.linspace(0.0, 1.0, n) ** 3
    s.put(dsp.bandpass(dsp.noise(n, rng, "pink") * 2.5, dsp.glide(420 * p, 1500 * p, n), sr, 0.8) * k, 0.0, 0.9)
    s.put(dsp.additive(np.full(n, D5 * 0.75 * p), n, sr, [(1, 1.0), (2.3, 0.4)]) * k, 0.0, 0.35)
    s.click(1300 * p, 0.3, 0.5, 0.008)
    return s.out, -27, 0.08


def _hint(sr, rng, p):
    """Over there."""
    s = Shot(sr, rng, 0.9)
    for at, step in ((0.0, 1.5), (0.11, 2.0)):
        s.knock(D5 * step * p, at, 0.8, dsp.GLASS, 0.5, 0.7)
    return s.out, -27, 0.24


def _home(sr, rng, p):
    """Down the shaft and into the light, and the whole temple knows it."""
    s = Shot(sr, rng, 3.0)
    s.rush(900 * p, 200 * p, 0.7, 0.0, 1.1, 0.7, 0.3).tone(s.bend(D4 * p, D4 * 0.5 * p, 0.6), 0.6, 0.0, 0.3, 0.02, 0.5)
    for k, step in enumerate((0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0)):
        at = 0.32 + 0.07 * k
        s.knock(D5 * step * p, at, 0.8 - 0.05 * k, dsp.GLASS, 0.9, 1.7).knock(D4 * step * p, at + 0.01, 0.35, dsp.BELL, 0.6, 1.2)
    for step in (0.5, 0.75, 1.0, 1.25):
        s.tone(D4 * step * p, 2.2, 0.5, 0.13, 0.3, 1.8, ((1, 1.0), (2, 0.4), (3, 0.16)))
    return s.out, -20, 0.4


# ---------------------------------------------------------------------------- now and then, over the water
def _fish(sr, rng, p):
    """A fish has seen a fly."""
    s = Shot(sr, rng, 0.8)
    for at, g in ((0.0, 0.5), (0.3, 1.0)):
        s.rush(1900 * p, 800 * p, 0.16, at, 1.2 * g, 0.6, 0.1).tone(s.bend(330 * p, 760 * p, 0.08), 0.08, at + 0.02, 0.9 * g, 0.004, 0.07)
    return s.out, -29, 0.35


def _swallow(sr, rng, p):
    """Swallows, just over the water, talking all the time."""
    s = Shot(sr, rng, 1.8)
    at = 0.0
    while at < 1.5:
        hz = float(rng.uniform(3400, 5600)) * p
        sec = float(rng.uniform(0.04, 0.11))
        s.tone(s.bend(hz, hz * float(rng.uniform(0.75, 1.3)), sec, 1.0, 0.4, 30.0), sec, at, 0.5 * math.sin(math.pi * (0.15 + at / 2.2)), 0.008)
        at += sec + float(rng.uniform(0.01, 0.12))
    return s.out, -34, 0.4


def _dragonfly(sr, rng, p):
    """Four wings and somewhere to be."""
    s = Shot(sr, rng, 1.7)
    n = dsp.samples(1.6, sr)
    t = np.linspace(0.0, 1.0, n)
    f = 74.0 * p * (1.06 - 0.12 * t) * (1.0 + 0.03 * np.sin(TAU * 3.1 * t * 1.6))
    body = dsp.bandpass(dsp.saw(f, n, sr), dsp.glide(1300, 700, n), sr, 0.8) * (0.55 + 0.45 * np.abs(np.sin(TAU * 11.0 * t))) + 0.3 * dsp.bandpass(dsp.noise(n, rng), 3600, sr, 0.8)
    s.put(body * np.sin(math.pi * t) ** 2.2)
    return s.out, -34, 0.1


def _frog(sr, rng, p):
    """A frog says it again, and then goes."""
    s = Shot(sr, rng, 1.5)
    for at, g in ((0.0, 0.8), (0.42, 1.0)):
        n = dsp.samples(0.24, sr)
        t = dsp.tvec(n, sr)
        pulse = np.maximum(0.0, np.sin(TAU * 44.0 * p * t)) ** 2
        voice = dsp.bandpass(dsp.saw(np.full(n, 176.0 * p), n, sr), 620 * p, sr, 2.0) + 0.7 * dsp.bandpass(dsp.saw(np.full(n, 176.0 * p), n, sr), 1500 * p, sr, 3.0)
        s.put(voice * pulse * np.sin(np.linspace(0, math.pi, n)) ** 0.6, at, g)
    s.tone(s.bend(260 * p, 720 * p, 0.09), 0.09, 1.08, 0.7, 0.004, 0.08).rush(1700 * p, 800 * p, 0.14, 1.06, 0.8, 0.6, 0.1)
    return s.out, -31, 0.3


def _bell(sr, rng, p):
    """Another temple, on the far shore, where somebody still rings the evening in."""
    s = Shot(sr, rng, 4.4)
    s.knock(D4 * 0.5 * p, 0.0, 1.0, dsp.BELL, 1.7, 4.0).knock(D4 * 1.19 * p, 0.0, 0.3, dsp.BELL, 1.1, 2.6)
    return s.dark(1500).out, -31, 0.9


def _sing(sr, rng, p):
    """The ice sings: a crack runs through it, and the high notes get to you first."""
    s = Shot(sr, rng, 1.6)
    for at, g in ((0.0, 1.0), (0.16, 0.45), (0.55, 0.3)):
        s.tone(s.bend(3300 * p, 230 * p, 0.55, 0.3), 0.55, at, 0.8 * g, 0.001, 0.42)
    return s.out, -30, 0.75


def _groan(sr, rng, p):
    """It shifts, from one shore to the other."""
    s = Shot(sr, rng, 3.0)
    n = dsp.samples(2.6, sr)
    f = dsp.glide(98 * p, 61 * p, n) * (1.0 + 0.05 * np.sin(TAU * 1.7 * dsp.tvec(n, sr)))
    s.put(dsp.bandpass(dsp.saw(f, n, sr), dsp.glide(420 * p, 210 * p, n), sr, 1.6) * np.sin(np.linspace(0, math.pi, n)) ** 1.3)
    s.tone(s.bend(1500 * p, 160 * p, 0.6, 0.35), 0.6, 1.5, 0.35, 0.002, 0.5)
    return s.dark(1300).out, -28, 0.7


def _gust(sr, rng, p):
    """The wind picks up the snow and puts it down somewhere else."""
    s = Shot(sr, rng, 3.2)
    s.rush(280 * p, 700 * p, 3.0, 0.0, 1.6, 0.6, 0.42).rush(3000 * p, 5600 * p, 2.4, 0.3, 0.3, 0.5, 0.5)
    return s.out, -29, 0.3


def _drop(sr, rng, p):
    """One drop, and all that dark to hear it in."""
    s = Shot(sr, rng, 1.0)
    for at, g in ((0.0, 1.0), (0.19, 0.4)):
        s.tone(s.bend(900 * p, 1550 * p, 0.05), 0.05, at, g, 0.002, 0.045)
    return s.out, -31, 0.9


def _hum(sr, rng, p):
    """One crystal says something, and the next ones pass it on."""
    s = Shot(sr, rng, 3.6)
    for k, step in enumerate((1.0, 1.5, 1.25, 2.0, 1.6875)):
        s.tone(D5 * step * p, 1.9, 0.32 * k, 0.4 - 0.04 * k, 0.45, 1.5, ((1, 1.0), (2.01, 0.3), (3, 0.1)))
    return s.out, -32, 0.6


def _shoal(sr, rng, p):
    """Small lights under the water, all going the same way."""
    s = Shot(sr, rng, 2.2)
    for k in range(16):
        step = (1.0, 1.125, 1.25, 1.5, 1.6875)[int(rng.integers(5))] * (2 if rng.random() < 0.5 else 4)
        s.knock(D5 * step * p, 0.1 * k + 0.05 * float(rng.random()), 0.4 * math.sin(math.pi * (k + 1) / 17), dsp.GLASS, 0.25, 0.3)
    s.rush(700 * p, 1300 * p, 2.0, 0.0, 0.5, 0.6, 0.5)
    return s.out, -34, 0.5


SHOTS = {
    "tb_tick": _tick, "tb_thud": _thud, "tb_lime": _lime, "tb_sand": _sand, "tb_snow": _snow, "tb_slick": _slick, "tb_ring": _ring, "tb_bump": _bump,
    "tb_press": _press, "tb_slide": _slide, "tb_pour": _pour, "tb_gulp": _gulp, "tb_lock": _lock, "tb_rising": _rising,
    "tb_creak": _creak, "tb_crack": _crack, "tb_crumbs": _crumbs, "tb_fall": _fall, "tb_splash": _splash, "tb_ice": _ice,
    "tb_split": _split, "tb_join": _join, "tb_pick": _pick, "tb_undo": _undo, "tb_hint": _hint, "tb_home": _home,
    "tb_fish": _fish, "tb_swallow": _swallow, "tb_dragonfly": _dragonfly, "tb_frog": _frog, "tb_bell": _bell, "tb_sing": _sing,
    "tb_groan": _groan, "tb_gust": _gust, "tb_drop": _drop, "tb_hum": _hum, "tb_shoal": _shoal}
SOON = ("tb_tick", "tb_thud", "tb_ring", "tb_lime", "tb_sand", "tb_snow", "tb_slick")          # heard within moments: made before the game opens

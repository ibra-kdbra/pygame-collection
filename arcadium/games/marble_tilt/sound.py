"""Marble Garden's sounds, made in code.

- **An air for each garden** (``BEDS``), a seamless loop that fades over to the next as the gardens change: larks and a
  breeze in the Meadow, the sea a long way under the Dusk, dry leaves in the Orchard, crickets in the Lantern garden, and
  a thin cold wind in the Aurora. Now and then something is heard over it, far off (``FAR``).
- **The marble**: a heavy ball of glass, heard rolling (``ROLLS``) for as long as it does. Grass hushes it, frost
  crunches, stone makes it ring and water gurgles round it; the faster it goes, the more of its own hum there is.
- **One-shots** (``SHOTS``): glass against stone, hedge, toadstool, brass and water; the gems, which climb a scale; the
  way down a hole; the cup; and the garden itself, which rustles and creaks when it is swung about.

The music is in D major, so everything with a pitch is tuned to that key. Loops never click where they repeat (see
``core.loopsynth``). One-shots are recipes for ``Audio.define``: ``(rate, rng, pitch) -> (signal, loudness, room)``.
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
SCALE = (1.0, 1.125, 1.25, 1.5, 1.6875, 2.0, 2.25, 2.5, 3.0)      # D E F# A B and on up


# ---------------------------------------------------------------------------- the gardens
def meadow(rate: int) -> np.ndarray:
    """A clear morning: a breeze over grass, a lark that never comes down, a bee that does."""
    s = Loop(rate, 10.0, 41)
    s.add(s.noise(160, 1300, 1.1) * s.swell(1, 0.5) * s.swell(3, 0.25), 1.0, 67)
    s.add(s.noise(1800, 6000, 0.6) * s.swell(2, 0.8, 1.6) * s.swell(7, 0.4), 0.16, 31, 0.2)
    sing = s.swell(2, 0.95, 1.6)
    for k, (hz, beats, count) in enumerate(((3520, 90, 26), (4186, 120, 22), (3136, 70, 18))):          # the lark
        s.add(s.tone(hz, 5.0, beats) * s.specks(count, 0.06, 0.22, 0.6) * sing, 0.08, 23, -0.4 + 0.15 * k)
    buzz = sum(s.tone(hz, 2.2, 13) / (i + 1) for i, hz in enumerate((196, 392, 588, 784)))
    s.add(buzz * s.swell(1, 1.0, 5.0) * s.swell(37, 0.3), 0.05, 13, 0.6)
    return s.done()


def dusk(rate: int) -> np.ndarray:
    """The sea, far down, coming in and going out; the first crickets."""
    s = Loop(rate, 12.0, 42)
    wave = s.swell(2, 0.9, 1.5)
    s.add(s.noise(90, 700, 0.9) * wave, 1.0, 83)
    s.add(s.noise(600, 3400, 0.8) * np.roll(wave, int(0.9 * rate)) ** 2, 0.4, 59, -0.25)
    s.add(s.noise(170, 900, 1.2) * s.swell(3, 0.5), 0.35, 71, 0.2)
    for hz, every, at, pan in ((3720, 1.5, 0.2, -0.6), (4060, 2.0, 1.1, 0.55)):
        when = (s.t * s.seconds - at) % every
        chirp = sum(np.sin(np.clip((when - c * 0.05) / 0.032, 0, 1) * math.pi) ** 2 for c in range(4))
        s.add(s.tone(hz) * chirp * s.swell(1, 0.7), 0.045, 0, pan)
    return s.done()


def orchard(rate: int) -> np.ndarray:
    """Wind in leaves that are nearly ready to let go, and wasps at the fallen fruit."""
    s = Loop(rate, 9.6, 43)
    gust = s.swell(1, 0.7, 1.4) * s.swell(3, 0.35)
    s.add(s.noise(150, 1100, 1.1) * gust, 0.9, 61)
    s.add(s.noise(1600, 6400, 0.4) * gust * s.swell(23, 0.5) * s.swell(41, 0.4), 0.36, 37, -0.15)
    s.add(s.noise(2200, 7600, 0.2) * s.specks(46, 0.02, 0.07, 1.6) * gust, 0.32, 19, 0.35)
    buzz = sum(s.tone(hz, 1.6, 17) / (i + 1) for i, hz in enumerate((247, 494, 741, 988, 1235)))
    s.add(buzz * s.swell(2, 1.0, 6.0) * s.swell(53, 0.4), 0.035, 11, -0.6)
    return s.done()


def lantern(rate: int) -> np.ndarray:
    """A warm night: crickets in every hedge, paper that stirs, and the lake against its bank."""
    s = Loop(rate, 9.6, 44)
    s.add(s.noise(120, 800, 1.1) * s.swell(1, 0.4) * s.swell(4, 0.25), 0.9, 73)
    s.add(s.noise(300, 1700, 0.9) * s.swell(5, 0.9, 2.2), 0.3, 47, 0.3)
    s.add(s.noise(1500, 4200, 0.4) * s.specks(9, 0.12, 0.3, 0.8) * s.swell(67, 0.6), 0.16, 23, -0.4)       # paper
    for hz, every, at, pan, pulses in ((4240, 0.8, 0.1, -0.7, 3), (4610, 1.2, 0.5, 0.65, 4), (3890, 0.96, 0.3, 0.1, 2)):
        when = (s.t * s.seconds - at) % every
        chirp = sum(np.sin(np.clip((when - c * 0.045) / 0.03, 0, 1) * math.pi) ** 2 for c in range(pulses))
        s.add(s.tone(hz) * chirp * s.swell(2, 0.5), 0.06, 0, pan)
    return s.done()


def aurora(rate: int) -> np.ndarray:
    """A thin wind over snow, and high up something that is not quite a sound."""
    s = Loop(rate, 12.0, 45)
    s.add(s.noise(140, 900, 0.9) * s.swell(1, 0.5) * s.swell(3, 0.25), 0.8, 79)
    for hz, times, level, pan in ((587.3, 1, 0.3, 0.3), (880.0, 2, 0.2, -0.35)):                       # it whistles round the wall
        s.add(s.noise(hz * 0.95, hz * 1.05, 0.0) * s.swell(times, 0.95, 2.4) * s.swell(5, 0.3), level, 43, pan)
    for hz, times, level, pan in ((1174.7, 3, 0.05, -0.4), (1480.0, 2, 0.04, 0.4), (1760.0, 4, 0.035, -0.1), (2349.3, 3, 0.02, 0.55)):
        s.add((s.tone(hz) + s.tone(hz + 0.5)) * s.swell(times, 0.95, 2.5), level, 29, pan)                 # the lights
    s.add(s.noise(3800, 9000, 0.3) * s.swell(4, 0.9, 2.0), 0.04, 17)
    return s.done()


BEDS = {"meadow": meadow, "dusk": dusk, "orchard": orchard, "lantern": lantern, "aurora": aurora}
BED_LEVEL = {"meadow": 0.2, "dusk": 0.22, "orchard": 0.2, "lantern": 0.2, "aurora": 0.22}
# heard now and then: what, how loud, and the least and most seconds between
FAR = {"meadow": ((("mt_cuckoo", 0.16), ("mt_sheep", 0.15), ("mt_swift", 0.12)), 7.0, 16.0),
       "dusk": ((("mt_gull", 0.15), ("mt_breaker", 0.24), ("mt_buoy", 0.14)), 7.0, 16.0),
       "orchard": ((("mt_crow", 0.14), ("mt_apple", 0.24), ("mt_geese", 0.15)), 7.0, 15.0),
       "lantern": ((("mt_owl", 0.14), ("mt_frogs", 0.15), ("mt_chime", 0.13)), 6.0, 14.0),
       "aurora": ((("mt_ice", 0.22), ("mt_slip", 0.2), ("mt_lights", 0.16)), 8.0, 17.0)}


def air(garden: str) -> str:
    """The key of a garden's bed."""
    return f"mt_air_{garden}"


# ---------------------------------------------------------------------------- the marble, rolling
def roll_lawn(rate: int) -> np.ndarray:
    """A pound of glass over cut grass: mostly the grass."""
    s = Loop(rate, 4.0, 51)
    s.add(s.noise(55, 210, 0.7) * s.swell(17, 0.35) * s.swell(29, 0.25), 0.42, 9)
    s.add(s.noise(320, 2600, 0.5) * s.swell(43, 0.3) * s.swell(71, 0.3), 0.75, 21)
    s.add(s.noise(1500, 6200, 0.2) * (0.25 + s.specks(260, 0.008, 0.03, 1.0)), 1.1, 13)
    return s.done()


def roll_frost(rate: int) -> np.ndarray:
    """The same over frozen grass, which breaks."""
    s = Loop(rate, 4.0, 52)
    s.add(s.noise(60, 230, 0.7) * s.swell(17, 0.35) * s.swell(31, 0.25), 0.3, 9)
    s.add(s.noise(900, 7600, 0.2) * (0.12 + s.specks(420, 0.006, 0.022, 0.8)), 2.2, 11)
    s.add(s.noise(500, 3000, 0.6) * s.swell(53, 0.5), 0.4, 19)
    return s.done()


def roll_stone(rate: int) -> np.ndarray:
    """Over stone or brass: it rattles, and rings a little."""
    s = Loop(rate, 3.0, 53)
    grit = s.swell(61, 0.4) * s.swell(37, 0.4) * s.swell(97, 0.3)
    s.add(s.noise(120, 640, 0.8) * grit, 0.5, 7)
    for hz, level in ((1174.7, 0.5), (1760.0, 0.36), (2637.0, 0.24), (3951.0, 0.15)):
        s.add(s.noise(hz * 0.96, hz * 1.04, 0.0) * grit, level, 11)
    s.add(s.noise(1800, 6000, 0.5) * s.specks(200, 0.003, 0.01, 1.2), 0.4, 5)
    return s.done()


def roll_water(rate: int) -> np.ndarray:
    """Through a stream that would rather go round."""
    s = Loop(rate, 4.0, 54)
    s.add(s.noise(260, 2200, 0.8) * s.swell(13, 0.6) * s.swell(21, 0.5), 0.8, 31)
    s.add(s.noise(1800, 6500, 0.5) * s.swell(9, 0.7), 0.3, 23)
    for hz, count in ((420, 14), (560, 13), (740, 12), (980, 9)):
        s.add(s.tone(hz, 3.0, 40) * s.specks(count, 0.04, 0.1, 0.5), 0.26, 17, 0.3 * math.sin(hz))
    return s.done()


def hum(rate: int) -> np.ndarray:
    """What the glass itself has to say at speed."""
    s = Loop(rate, 4.0, 55)
    for hz, level in ((73.4, 0.5), (146.8, 0.55), (220.0, 0.3), (293.7, 0.16), (440.0, 0.07)):
        s.add((s.tone(hz, 0.5, 9) + 0.6 * s.noise(hz * 0.94, hz * 1.06, 0.0)) * s.swell(33, 0.45) * s.swell(7, 0.2), level, 15)
    s.add(s.noise(500, 2400, 1.0) * s.swell(33, 0.5), 0.16, 23)
    return s.done()


def stream(rate: int) -> np.ndarray:
    """The water that only runs one way."""
    s = Loop(rate, 6.0, 56)
    s.add(s.noise(300, 2400, 0.9) * s.swell(7, 0.25) * s.swell(11, 0.2), 0.8, 53)
    s.add(s.noise(1700, 6800, 0.6) * s.swell(5, 0.3), 0.26, 37)
    for hz, count, pan in ((520, 13, -0.4), (690, 12, 0.3), (880, 11, 0.5), (1175, 9, -0.2)):
        s.add(s.tone(hz, 4.0, 50) * s.specks(count, 0.04, 0.12, 0.6), 0.16, 17, pan)
    return s.done()


ROLLS = {"lawn": roll_lawn, "frost": roll_frost, "stone": roll_stone, "water": roll_water}
ROLL_LEVEL = {"lawn": 0.9, "frost": 0.95, "stone": 0.5, "water": 0.46}           # each at the marble's full speed
HUM, STREAM = 0.2, 0.2
STREAM_RANGE = 5.0                                              # cells from which a stream is heard


def loops() -> dict:
    """Every loop, by key: what ``Audio.loop`` and ``Audio.prepare_loops`` need. At most six play at once: two gardens
    fading over one another, the marble going from one kind of ground to another, its hum, and a stream."""
    return {**{air(key): make for key, make in BEDS.items()}, **{roll(key): make for key, make in ROLLS.items()}, "mt_hum": hum, "mt_stream": stream}


def roll(ground: str) -> str:
    """The key of the marble's rolling over a kind of ground."""
    return f"mt_roll_{ground}"


def pace(speed: float) -> float:
    """How loud the marble rolls at ``speed`` (cells a second): 0 standing still, 1 as fast as it ever goes."""
    return min(1.0, max(0.0, (speed - 0.12) / 7.5)) ** 0.7


def nth(gem: int) -> float:
    """The pitch of the ``gem``-th gem picked up: a note higher each time."""
    return SCALE[max(0, min(len(SCALE) - 1, gem - 1))]


# ---------------------------------------------------------------------------- the marble, stopped
def _tock(sr, rng, p):
    """Glass against the stone wall."""
    s = Shot(sr, rng, 0.42)
    s.click(3600 * p, 0.0, 0.8, 0.004).knock(1480 * p, 0.0, 0.9, dsp.GLASS, 0.16, 0.2).knock(2217 * p, 0.0, 0.45, dsp.GLASS, 0.12, 0.16)
    s.tone(s.bend(240 * p, 130 * p, 0.07), 0.07, 0.0, 0.9, 0.001, 0.055).knock(620 * p, 0.0, 0.5, dsp.WOOD, 0.6)
    return s.out, -24, 0.16


def _brush(sr, rng, p):
    """Into a hedge: it gives, and hands the marble back with a few leaves."""
    s = Shot(sr, rng, 0.5)
    s.tone(s.bend(150 * p, 72 * p, 0.12), 0.12, 0.0, 1.1, 0.003, 0.1).rush(900 * p, 420 * p, 0.12, 0.0, 1.0, 0.7, 0.12)
    s.rush(3400 * p, 2300 * p, 0.3, 0.02, 0.9, 0.6, 0.18)
    for _ in range(9):
        s.click(float(rng.uniform(2200, 6400)), float(rng.uniform(0.0, 0.3)), float(rng.uniform(0.1, 0.5)), 0.006, 0.9)
    return s.out, -25, 0.1


def _slap(sr, rng, p):
    """Against the stream, which has the last word."""
    s = Shot(sr, rng, 0.5)
    s.tone(s.bend(260 * p, 120 * p, 0.1), 0.1, 0.0, 0.8, 0.002, 0.08).rush(900 * p, 2400 * p, 0.12, 0.0, 1.1, 0.7, 0.12).rush(2600 * p, 1200 * p, 0.26, 0.08, 0.5, 0.7, 0.2)
    return s.out, -27, 0.2


def _rim(sr, rng, p):
    """Over the edge of a flagstone or a plate."""
    s = Shot(sr, rng, 0.16)
    s.click(2900 * p, 0.0, 0.7, 0.004).knock(1760 * p, 0.0, 0.5, dsp.GLASS, 0.09, 0.1).tone(s.bend(200 * p, 120 * p, 0.05), 0.05, 0.0, 0.5, 0.001, 0.04)
    s.click(3300 * p, 0.045, 0.25, 0.004)
    return s.out, -31, 0.12


def _splash(sr, rng, p):
    """In it goes."""
    s = Shot(sr, rng, 0.7)
    s.rush(500 * p, 2100 * p, 0.16, 0.0, 1.2, 0.7, 0.16).tone(s.bend(230 * p, 105 * p, 0.11), 0.11, 0.0, 0.7, 0.003, 0.09).rush(2400 * p, 1100 * p, 0.32, 0.12, 0.45, 0.7, 0.15)
    for _ in range(7):
        hz = float(rng.uniform(600, 1700)) * p
        s.tone(s.bend(hz, hz * 1.5, 0.045), 0.045, float(rng.uniform(0.08, 0.5)), float(rng.uniform(0.1, 0.3)), 0.004, 0.035)
    return s.out, -26, 0.22


def _boing(sr, rng, p):
    """A toadstool: rubber all the way down, and very pleased about it."""
    s = Shot(sr, rng, 0.6)
    n = dsp.samples(0.5, sr)
    t = dsp.tvec(n, sr)
    f = D4 * 0.75 * p * (1.0 + 0.55 * np.exp(-t / 0.035) + 0.16 * np.exp(-t / 0.18) * np.sin(TAU * 13.0 * t))
    s.put(dsp.additive(f, n, sr, [(1, 1.0), (2, 0.55), (3, 0.3), (4, 0.16), (6, 0.06)]) * dsp.perc(n, sr, 0.002, 0.46), 0.0, 1.5)
    s.tone(s.bend(180 * p, 70 * p, 0.09), 0.09, 0.0, 0.5, 0.001, 0.07).click(1500 * p, 0.0, 0.4, 0.008).knock(1480 * p, 0.0, 0.14, dsp.GLASS, 0.12, 0.12)
    return s.out, -22, 0.16


def _plate(sr, rng, p):
    """On to the brass, and off like a shot."""
    s = Shot(sr, rng, 0.7)
    for hz, g in ((392.0, 0.5), (587.3, 0.4), (931.0, 0.22)):
        s.knock(hz * p, 0.0, g, dsp.BELL, 0.16, 0.32)
    s.click(2400 * p, 0.0, 0.6, 0.006).rush(420 * p, 3000 * p, 0.4, 0.02, 1.5, 0.8, 0.3)
    s.tone(s.bend(D4 * 0.5 * p, D4 * 1.5 * p, 0.3, 0.8), 0.3, 0.02, 0.4, 0.02, 0.24, ((1, 1.0), (2, 0.4), (3, 0.2)))
    return s.out, -23, 0.16


def _litter(sr, rng, p):
    """A dry leaf, under the marble."""
    s = Shot(sr, rng, 0.2)
    for _ in range(12):
        s.click(float(rng.uniform(2400, 7200)) * p, float(rng.uniform(0.0, 0.11)), float(rng.uniform(0.2, 0.8)), 0.005, 0.9)
    s.rush(4200 * p, 2600 * p, 0.12, 0.0, 0.5, 0.6, 0.2)
    return s.out, -33, 0.06


# ---------------------------------------------------------------------------- up, down and home
def _land(sr, rng, p):
    """Dropped on to a flagstone."""
    s = Shot(sr, rng, 0.5)
    s.click(3100 * p, 0.0, 0.9, 0.005).knock(1174.7 * p, 0.0, 0.9, dsp.GLASS, 0.24, 0.3).knock(1760 * p, 0.0, 0.5, dsp.GLASS, 0.18, 0.24)
    s.tone(s.bend(190 * p, 78 * p, 0.12), 0.12, 0.0, 1.3, 0.001, 0.1).knock(410 * p, 0.0, 0.6, dsp.WOOD, 0.9)
    return s.out, -23, 0.2


def _fall(sr, rng, p):
    """Over the stone rim, and then a very long way down."""
    s = Shot(sr, rng, 2.1)
    for at, g in ((0.0, 0.9), (0.085, 0.5), (0.15, 0.3)):
        s.click(3300 * p, at, 0.6 * g, 0.004).knock((1480 + 700 * at) * p, at, 0.7 * g, dsp.GLASS, 0.12, 0.14).knock(520 * p, at, 0.4 * g, dsp.WOOD, 0.6)
    n = dsp.samples(1.7, sr)
    f = dsp.glide(1400 * p, 210 * p, n, 0.75)
    k = np.linspace(0, 1, n)
    env = np.minimum(1.0, k * 9.0) * (1.0 - k) ** 1.6
    s.put(dsp.additive(f, n, sr, [(1, 1.0), (2, 0.12)]) * env, 0.13, 0.42)
    s.put(dsp.bandpass(dsp.noise(n, rng, "pink") * 2.5, dsp.glide(1900, 240, n), sr, 0.9) * env, 0.13, 1.1)
    return s.out, -22, 0.45


def _back(sr, rng, p):
    """And here is another one."""
    s = Shot(sr, rng, 0.45)
    s.rush(500 * p, 2600 * p, 0.32, 0.0, 1.0, 0.8, 0.6)
    for k, step in enumerate((1.0, 1.5)):
        s.knock(D5 * step * p, 0.06 + 0.07 * k, 0.2, dsp.GLASS, 0.3, 0.3)
    return s.out, -30, 0.24


def _cup(sr, rng, p):
    """Into the golden cup, round it, and still."""
    s = Shot(sr, rng, 1.6)
    s.tone(s.bend(170 * p, 80 * p, 0.12), 0.12, 0.0, 0.9, 0.002, 0.1)
    at, gap, g = 0.0, 0.105, 1.0
    for k in range(9):
        s.knock((880 + 60 * (k % 3)) * p, at, 0.75 * g, dsp.BELL, 0.3, 0.5).click(3400 * p, at, 0.35 * g, 0.004).knock(1480 * p, at, 0.3 * g, dsp.GLASS, 0.12, 0.14)
        at, gap, g = at + gap, gap * 0.86, g * 0.8
    return s.out, -22, 0.3


def _home(sr, rng, p):
    """The garden is glad you made it: a bell for each note of the chord, going up."""
    s = Shot(sr, rng, 3.0)
    for k, step in enumerate((1.0, 1.25, 1.5, 2.0, 2.5, 3.0)):
        s.knock(D5 * step * p, 0.085 * k, 0.7 - 0.05 * k, dsp.GLASS, 1.2, 2.0)
    for step in (0.5, 0.75, 1.0, 1.25):
        s.tone(D4 * step * p, 2.4, 0.1, 0.3, 0.12, 2.2, ((1, 1.0), (2, 0.35), (3, 0.14)))
    return s.out, -20, 0.4


def _over(sr, rng, p):
    """The clock stops: a spring runs down, and two low bells."""
    s = Shot(sr, rng, 2.4)
    at, gap = 0.0, 0.05
    while at < 0.75:
        s.click(1900 * p, at, 0.5 * (1.0 - at), 0.005).knock(900 * p, at, 0.2 * (1.0 - at), dsp.WOOD, 0.4, 0.06)
        at, gap = at + gap, gap * 1.17
    for t, hz in ((0.25, 220.0), (0.25, 261.6), (0.75, 146.8), (0.75, 174.6)):
        s.knock(hz * p, t, 0.55, dsp.BELL, 0.8, 1.5).tone(hz * p, 1.5, t, 0.3, 0.02, 1.4, ((1, 1.0), (2, 0.3)))
    return s.out, -21, 0.4


def _tick(sr, rng, p):
    """A wooden clock."""
    s = Shot(sr, rng, 0.12)
    s.click(2600 * p, 0.0, 0.8, 0.005).knock(1150 * p, 0.0, 0.7, dsp.WOOD, 0.7, 0.08).knock(2300 * p, 0.012, 0.2, dsp.WOOD, 0.3, 0.05)
    return s.out, -28, 0.12


# ---------------------------------------------------------------------------- on the lawns
def _star(sr, rng, p):
    """A star is yours: a bell, and the light it throws."""
    s = Shot(sr, rng, 1.5)
    s.knock(D5 * p, 0.0, 0.9, dsp.BELL, 0.5, 1.2).knock(D5 * 2 * p, 0.0, 0.55, dsp.GLASS, 1.0, 1.0).click(4600, 0.0, 0.35, 0.005)
    s.rush(3000, 8200, 0.35, 0.0, 0.22, 0.5, 0.2)
    return s.out, -22, 0.34


def _dim(sr, rng, p):
    """And one goes out."""
    s = Shot(sr, rng, 0.8)
    for at, step in ((0.0, 1.5), (0.13, 1.125)):
        s.knock(D4 * step * p, at, 0.7, dsp.GLASS, 0.35, 0.6)
    s.rush(1900, 500, 0.3, 0.02, 0.2, 0.6, 0.3)
    return s.out, -28, 0.24


def _gem(sr, rng, p):
    """A gem: two notes of glass, and a breath of light."""
    s = Shot(sr, rng, 0.95)
    s.click(5200, 0.0, 0.4, 0.004).knock(D5 * p, 0.0, 0.9, dsp.GLASS, 0.6, 0.7).knock(D5 * 1.5 * p, 0.055, 0.7, dsp.GLASS, 0.7, 0.8)
    s.rush(3600, 7200, 0.24, 0.02, 0.18, 0.6, 0.3)
    return s.out, -22, 0.26


def _all(sr, rng, p):
    """That was the last of them."""
    s = Shot(sr, rng, 1.7)
    for k, step in enumerate((2.0, 2.5, 3.0, 4.0, 5.0)):
        s.knock(D4 * step * p, 0.07 * k, 0.6, dsp.GLASS, 1.0, 1.3)
    for _ in range(10):
        s.click(float(rng.uniform(3800, 7600)), float(rng.uniform(0.05, 0.7)), 0.08, 0.006)
    return s.out, -24, 0.4


def _flag(sr, rng, p):
    """The flag goes over with a snap, the buds open one after another."""
    s = Shot(sr, rng, 1.5)
    s.rush(700 * p, 2400 * p, 0.1, 0.0, 1.1, 0.7, 0.4).click(1700 * p, 0.09, 0.9, 0.012).rush(1500 * p, 900 * p, 0.12, 0.11, 0.5, 0.7, 0.2)
    for k, step in enumerate((1.5, 2.0, 2.5, 3.0)):
        s.knock(D4 * step * p, 0.1 + 0.075 * k, 0.6 - 0.05 * k, dsp.BELL, 0.5, 1.0).click(2600 + 300 * k, 0.1 + 0.075 * k, 0.2, 0.008)
    return s.out, -23, 0.3


def _rail(sr, rng, p):
    """A toadstool gets to the end of its rail."""
    s = Shot(sr, rng, 0.16)
    s.click(1700 * p, 0.0, 0.5, 0.006).knock(740 * p, 0.0, 0.7, dsp.WOOD, 0.6, 0.12).knock(1320 * p, 0.0, 0.12, dsp.BELL, 0.1, 0.1)
    return s.out, -34, 0.16


# ---------------------------------------------------------------------------- the garden in your hands
def _swish(sr, rng, p):
    """Every leaf on it goes the other way."""
    s = Shot(sr, rng, 0.75)
    s.rush(1500 * p, 3200 * p, 0.5, 0.0, 1.0, 0.5, 0.35).rush(500 * p, 260 * p, 0.55, 0.0, 0.7, 0.7, 0.35)
    for _ in range(12):
        s.click(float(rng.uniform(2200, 6000)), 0.05 + 0.5 * float(rng.beta(2, 3)), float(rng.uniform(0.06, 0.24)), 0.007, 0.8)
    return s.out, -33, 0.14


def _creak(sr, rng, p):
    """Roots and old stone take the weight on the other side."""
    s = Shot(sr, rng, 0.8)
    at, last = 0.0, 0.55
    while at < last:
        k = at / last
        s.knock(float(rng.uniform(148, 164)) * p * (1.0 + 0.3 * k), at, 0.6 * math.sin(math.pi * (0.12 + 0.8 * k)), dsp.WOOD, 0.7, 0.07)
        at += 0.042 - 0.02 * math.sin(math.pi * k) + float(rng.uniform(0, 0.006))
    return s.dark(1500).out, -33, 0.3


def _rise(sr, rng, p):
    """A garden comes up through the clouds, and hangs."""
    s = Shot(sr, rng, 1.6)
    s.rush(160 * p, 720 * p, 0.95, 0.0, 1.6, 0.7, 0.62).rush(1800 * p, 3600 * p, 0.6, 0.35, 0.4, 0.6, 0.4)
    for step in (0.5, 0.75, 1.0):
        s.tone(D4 * step * p, 1.3, 0.1, 0.16, 0.4, 1.0, ((1, 1.0), (2, 0.2)))
    return s.out, -27, 0.4


def _clouds(sr, rng, p):
    """And the clouds close over the one you leave."""
    s = Shot(sr, rng, 1.1)
    s.rush(900 * p, 240 * p, 0.95, 0.0, 1.6, 0.7, 0.4).rush(2600 * p, 1300 * p, 0.5, 0.0, 0.3, 0.6, 0.3)
    return s.out, -29, 0.35


def _gate(sr, rng, p):
    """An iron gate, locked."""
    s = Shot(sr, rng, 0.5)
    for at, g in ((0.0, 1.0), (0.09, 0.6), (0.2, 0.35)):
        s.click(1900 * p, at, 0.6 * g, 0.006).knock(460 * p, at, 0.6 * g, dsp.BELL, 0.13, 0.2).knock(690 * p, at, 0.4 * g, dsp.WOOD, 0.8)
    return s.out, -25, 0.2


# ---------------------------------------------------------------------------- far off
def _cuckoo(sr, rng, p):
    s = Shot(sr, rng, 1.9)
    for at in (0.0, 1.0):
        s.tone(s.bend(740 * p, 733 * p, 0.17), 0.17, at, 0.9, 0.02, None, ((1, 1.0), (2, 0.05))).tone(s.bend(590 * p, 583 * p, 0.28), 0.28, at + 0.29, 1.0, 0.03, None, ((1, 1.0), (2, 0.05)))
    return s.dark(1800).out, -30, 0.85


def _sheep(sr, rng, p):
    """A sheep, with nothing in particular to say."""
    s = Shot(sr, rng, 0.9)
    n = dsp.samples(0.7, sr)
    f = dsp.glide(236 * p, 208 * p, n) * (1.0 + 0.05 * np.sin(TAU * 7.5 * dsp.tvec(n, sr)))
    v = dsp.bandpass(dsp.saw(f, n, sr), 950 * p, sr, 1.3) + 0.5 * dsp.bandpass(dsp.saw(f, n, sr), 2100 * p, sr, 2.0)
    s.put(v * np.sin(np.linspace(0, math.pi, n)) ** 0.6)
    return s.dark(2200).out, -31, 0.8


def _swift(sr, rng, p):
    """Swifts go by underneath."""
    s = Shot(sr, rng, 1.1)
    for k in range(4):
        hz = float(rng.uniform(4300, 5200)) * p
        s.tone(s.bend(hz, hz * 0.84, 0.24, 1.0, 0.5, 38.0), 0.24, 0.17 * k + float(rng.uniform(0, 0.05)), 0.6, 0.05)
    return s.out, -33, 0.6


def _gull(sr, rng, p):
    s = Shot(sr, rng, 1.8)
    for at, sec, g in ((0.0, 0.42, 1.0), (0.55, 0.26, 0.7), (0.88, 0.22, 0.6), (1.16, 0.2, 0.45)):
        n = dsp.samples(sec, sr)
        k = np.linspace(0, 1, n)
        f = 1150 * p * (1.0 + 0.45 * np.sin(math.pi * k ** 0.6))
        s.put(dsp.bandpass(dsp.saw(f, n, sr), 1900 * p, sr, 1.6) * np.sin(math.pi * k) ** 0.7, at, g)
    return s.dark(3200).out, -31, 0.8


def _breaker(sr, rng, p):
    """One wave larger than the rest."""
    s = Shot(sr, rng, 3.4)
    s.rush(260 * p, 520 * p, 3.0, 0.0, 1.6, 0.6, 0.35).rush(1400 * p, 2400 * p, 2.2, 0.8, 0.6, 0.6, 0.25)
    return s.out, -29, 0.5


def _buoy(sr, rng, p):
    """A bell that the swell rings when it likes."""
    s = Shot(sr, rng, 3.2)
    for at, g in ((0.0, 1.0), (0.85, 0.6), (1.35, 0.35)):
        s.knock(D4 * 1.5 * p, at, g, dsp.BELL, 0.8, 1.8)
    return s.dark(2200).out, -31, 0.85


def _crow(sr, rng, p):
    s = Shot(sr, rng, 1.6)
    for at in (0.0, 0.44, 0.9):
        n = dsp.samples(0.27, sr)
        k = np.linspace(0, 1, n)
        rasp = 0.65 + 0.35 * np.sin(TAU * dsp.phase(np.full(n, 62.0), n, sr))
        v = dsp.bandpass(dsp.saw(dsp.glide(470 * p, 400 * p, n), n, sr) + 0.4 * dsp.noise(n, rng), 1350 * p, sr, 1.3)
        s.put(v * rasp * np.sin(math.pi * k ** 0.7) ** 0.8, at, 1.0 - 0.25 * at)
    return s.dark(2600).out, -31, 0.75


def _apple(sr, rng, p):
    """An apple decides that it is ripe."""
    s = Shot(sr, rng, 0.8)
    for at in (0.0, 0.05, 0.11):
        s.click(float(rng.uniform(2400, 5200)), at, 0.3, 0.007, 0.8)
    s.tone(s.bend(140 * p, 62 * p, 0.12), 0.12, 0.34, 1.2, 0.002, 0.1).rush(700 * p, 380 * p, 0.1, 0.34, 0.6, 0.7, 0.1).tone(s.bend(120 * p, 66 * p, 0.08), 0.08, 0.55, 0.4, 0.002, 0.07)
    return s.out, -29, 0.2


def _geese(sr, rng, p):
    """Geese, going south and discussing it."""
    s = Shot(sr, rng, 2.6)
    for _ in range(9):
        at, hz = float(rng.uniform(0, 2.2)), float(rng.uniform(420, 560)) * p
        n = dsp.samples(0.17, sr)
        s.put(dsp.bandpass(dsp.saw(dsp.glide(hz, hz * 1.22, n, 0.6), n, sr), 1150 * p, sr, 1.5) * np.sin(np.linspace(0, math.pi, n)) ** 0.7, at, float(rng.uniform(0.4, 1.0)))
    return s.dark(2000).out, -32, 0.85


def _owl(sr, rng, p):
    s = Shot(sr, rng, 2.3)
    for at, sec, g in ((0.0, 0.16, 0.6), (0.28, 0.2, 0.7), (0.72, 0.8, 1.0)):
        s.tone(s.bend(440 * p, 415 * p, sec, 1.0, 0.25 * (sec > 0.5), 7.0), sec, at, g, 0.05, None, ((1, 1.0), (2, 0.07)))
    return s.dark(1500).out, -31, 0.85


def _frogs(sr, rng, p):
    """Two frogs, on either side of the lake, who do not get on."""
    s = Shot(sr, rng, 1.7)
    for at, hz in ((0.0, 210.0), (0.32, 210.0), (0.8, 172.0), (1.14, 172.0)):
        n = dsp.samples(0.22, sr)
        beat = np.maximum(0.0, np.sin(TAU * dsp.phase(dsp.glide(38, 58, n), n, sr))) ** 2
        s.put(dsp.bandpass(dsp.saw(dsp.glide(hz * p, hz * 1.2 * p, n), n, sr), hz * 4.4 * p, sr, 2.2) * beat * np.sin(np.linspace(0, math.pi, n)) ** 0.6, at, 1.0)
    return s.out, -31, 0.5


def _chime(sr, rng, p):
    """Somebody down in the town has hung up a wind chime."""
    s = Shot(sr, rng, 2.8)
    at = 0.0
    for k in rng.permutation(5):
        s.knock(D5 * (1.0, 1.125, 1.25, 1.5, 1.6875)[k] * p, at, float(rng.uniform(0.4, 0.9)), dsp.GLASS, 1.0, 1.6)
        at += float(rng.uniform(0.09, 0.4))
    return s.dark(4200).out, -32, 0.8


def _ice(sr, rng, p):
    """The ice on a lake, thinking: it sings as it cracks."""
    s = Shot(sr, rng, 2.2)
    n = dsp.samples(0.5, sr)
    s.put(dsp.additive(dsp.glide(1900 * p, 240 * p, n, 0.35), n, sr, [(1, 1.0), (2, 0.3)]) * dsp.perc(n, sr, 0.001, 0.3))
    s.click(2400, 0.0, 0.8, 0.01).tone(s.bend(120 * p, 60 * p, 0.7), 0.7, 0.02, 0.6, 0.004, 0.6)
    return s.dark(3000).out, -29, 0.95


def _slip(sr, rng, p):
    """Snow slides off something, all at once."""
    s = Shot(sr, rng, 1.2)
    s.rush(1500 * p, 500 * p, 0.6, 0.0, 1.0, 0.6, 0.6).tone(s.bend(105 * p, 48 * p, 0.2), 0.2, 0.52, 1.1, 0.006, 0.18).rush(420 * p, 220 * p, 0.3, 0.5, 0.9, 0.7, 0.15)
    return s.out, -30, 0.3


def _lights(sr, rng, p):
    """The northern lights cross over. Nobody agrees about whether they make a sound."""
    s = Shot(sr, rng, 3.2)
    for k, step in enumerate((3.0, 4.0, 5.0, 6.0)):
        s.tone(s.bend(D4 * step * p, D4 * step * 1.004 * p, 2.4, 1.0, 0.08, 4.0), 2.4, 0.18 * k, 0.4 - 0.07 * k, 0.9, 1.6)
    s.rush(3200, 6800, 2.6, 0.0, 0.2, 0.6, 0.5)
    return s.out, -34, 0.85


SHOTS = {
    "mt_tock": _tock, "mt_brush": _brush, "mt_slap": _slap, "mt_rim": _rim, "mt_splash": _splash, "mt_boing": _boing, "mt_plate": _plate, "mt_litter": _litter,
    "mt_land": _land, "mt_fall": _fall, "mt_back": _back, "mt_cup": _cup, "mt_home": _home, "mt_over": _over, "mt_tick": _tick,
    "mt_gem": _gem, "mt_all": _all, "mt_flag": _flag, "mt_rail": _rail, "mt_star": _star, "mt_dim": _dim,
    "mt_swish": _swish, "mt_creak": _creak, "mt_rise": _rise, "mt_clouds": _clouds, "mt_gate": _gate,
    "mt_cuckoo": _cuckoo, "mt_sheep": _sheep, "mt_swift": _swift, "mt_gull": _gull, "mt_breaker": _breaker, "mt_buoy": _buoy,
    "mt_crow": _crow, "mt_apple": _apple, "mt_geese": _geese, "mt_owl": _owl, "mt_frogs": _frogs, "mt_chime": _chime,
    "mt_ice": _ice, "mt_slip": _slip, "mt_lights": _lights}
SOON = ("mt_rise", "mt_land", "mt_swish", "mt_tock", "mt_brush", "mt_rim", "mt_gem")          # heard within moments: made before the game opens

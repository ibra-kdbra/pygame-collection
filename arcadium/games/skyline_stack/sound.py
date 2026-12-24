"""Skyline Stack's sounds, made in code.

- **An air for each height** (``BEDS``), a seamless loop. They blend into one another by the same numbers as the light does
  (``rules.between``): cars on a wet street, a wind that finds the ventilators on the roofs, the inside of a cloud, the thin
  whistle above it, and at the edge of space only the tower's own hum. Now and then something is heard over it (``FAR``).
- **The slab in the air**: its four lifters hum (``fans``) and it pushes the air before it (``rush``). It is fastest over the
  middle of the tower, so that is where it is loudest: you can hear when to let go.
- **One-shots** (``SHOTS``): clamps that let go, a storey that comes down on another, glass and steel cut through, the bolts
  that find their holes when it lands dead centre and the note that climbs with every one of those, and the way down.

The music is in D major, so everything with a pitch is tuned to that key. Loops never click where they repeat (see
``core.loopsynth``). One-shots are recipes for ``Audio.define``: ``(rate, rng, pitch) -> (signal, loudness, room)``.
"""

from __future__ import annotations

import math

import numpy as np

from ...core import dsp
from ...core.loopsynth import Loop
from ...core.shotsynth import Shot
from . import rules

TAU = math.tau
D3 = 146.832
D4 = D3 * 2
D5 = D3 * 4
SCALE = (1.0, 1.125, 1.25, 1.5, 1.6875, 2.0, 2.25, 2.5, 3.0, 3.375, 4.0)      # D E F# A B and on up
CHORDS = {"rooftops": 1.0, "clouds": 4 / 3, "high": 1.5, "space": 2.0}      # what a new height's chord stands on: D, G, A and D


# ---------------------------------------------------------------------------- the five heights
def street(rate: int) -> np.ndarray:
    """A square after the rain: the city all round, tyres on wet asphalt, and gutters that still drip."""
    s = Loop(rate, 11.0, 61)
    s.add(s.noise(55, 420, 1.1) * s.swell(1, 0.3) * s.swell(3, 0.2), 1.0, 83)
    hiss = s.noise(650, 5600, 0.8)
    for at, wide, level, pan in ((0.08, 0.07, 0.6, -0.5), (0.27, 0.1, 0.42, 0.45), (0.46, 0.06, 0.66, 0.15), (0.63, 0.11, 0.4, -0.3), (0.85, 0.08, 0.54, 0.6)):
        away = (s.t - at + 0.5) % 1.0 - 0.5                              # a car comes by
        s.add(np.roll(hiss, int(at * 7 * rate)) * np.exp(-(away / wide) ** 2), level, 37, pan)
    for hz, count, pan in ((1320, 10, -0.55), (1760, 8, 0.4), (2093, 7, 0.1)):
        s.add(s.tone(hz, 1.4, 60) * s.specks(count, 0.03, 0.08, 1.1), 0.07, 13, pan)
    return s.done()


def rooftops(rate: int) -> np.ndarray:
    """Over the parapets: a steady wind, ventilators, a rope that taps its flagpole, and the city below."""
    s = Loop(rate, 9.6, 62)
    s.add(s.noise(140, 1150, 1.1) * s.swell(1, 0.5) * s.swell(4, 0.3), 0.95, 71)
    s.add(s.noise(1300, 5200, 0.7) * s.swell(2, 0.8, 1.6), 0.14, 41, 0.25)
    for hz, level, pan in ((110.0, 0.16, -0.5), (220.0, 0.1, -0.5), (146.8, 0.12, 0.55), (293.7, 0.06, 0.55)):
        s.add(s.tone(hz, 0.6, 19) * s.swell(29, 0.25) * s.swell(1, 0.4), level, 9, pan)
    s.add((s.tone(2637, 0.5, 9) + 0.6 * s.tone(4120)) * s.specks(13, 0.05, 0.12, 0.7) * s.swell(1, 0.9, 1.5), 0.045, 17, 0.35)
    s.add(s.noise(50, 260, 1.0) * s.swell(2, 0.2), 0.4, 97)
    return s.done()


def clouds(rate: int) -> np.ndarray:
    """Inside the weather: everything is soft and close, and the cables sing under their breath."""
    s = Loop(rate, 12.0, 63)
    s.add(s.noise(90, 620, 0.9) * s.swell(1, 0.55, 1.3) * s.swell(3, 0.25), 1.0, 97)
    s.add(s.noise(2200, 7600, 0.4) * s.swell(2, 0.9, 1.8), 0.1, 53, -0.2)
    for hz, times, level, pan in ((440.0, 2, 0.24, -0.35), (587.3, 1, 0.16, 0.4), (880.0, 3, 0.07, 0.1)):
        s.add(s.noise(hz * 0.97, hz * 1.03, 0.0) * s.swell(times, 0.95, 2.2) * s.swell(7, 0.3), level, 47, pan)
    return s.done()


def high(rate: int) -> np.ndarray:
    """Above the weather: a thin, cold wind that whistles round the corners and leans on them."""
    s = Loop(rate, 12.0, 64)
    s.add(s.noise(35, 170, 0.6) * s.swell(9, 0.7) * s.swell(2, 0.4), 0.55, 89)
    s.add(s.noise(160, 900, 0.8) * s.swell(1, 0.5) * s.swell(5, 0.3), 0.6, 79)
    for hz, times, level, pan in ((587.3, 2, 0.4, 0.4), (880.0, 1, 0.3, -0.45), (1174.7, 3, 0.15, 0.1)):
        s.add(s.noise(hz * 0.955, hz * 1.045, 0.0) * s.swell(times, 0.97, 2.6) * s.swell(6, 0.35), level, 43, pan)
    s.add(s.noise(4200, 9500, 0.3) * s.swell(4, 0.9, 2.0), 0.05, 23)
    return s.done()


def space(rate: int) -> np.ndarray:
    """No air to speak of. What is left is the tower: its lights, its lifts, and a radio that finds nobody."""
    s = Loop(rate, 12.0, 65)
    for hz, times, level, pan in ((73.4, 1, 0.5, 0.0), (110.0, 2, 0.3, -0.3), (146.8, 1, 0.26, 0.3), (220.0, 3, 0.1, 0.1)):
        s.add((s.tone(hz) + s.tone(hz + 0.25)) * s.swell(times, 0.45), level, 61, pan)
    for hz, times, level, pan in ((1174.7, 3, 0.03, -0.5), (1480.0, 2, 0.025, 0.5), (1760.0, 4, 0.02, 0.0), (2217.5, 3, 0.012, 0.3)):
        s.add((s.tone(hz) + s.tone(hz + 0.5)) * s.swell(times, 0.97, 2.8), level, 29, pan)
    s.add(s.noise(1500, 3400, 0.4) * s.swell(1, 0.98, 4.0) * s.swell(31, 0.4), 0.07, 5, -0.4)
    return s.done()


BEDS = {"street": street, "rooftops": rooftops, "clouds": clouds, "high": high, "space": space}
BED_LEVEL = {"street": 0.2, "rooftops": 0.2, "clouds": 0.2, "high": 0.21, "space": 0.13}
# heard now and then: what, how loud, and the least and most seconds between
FAR = {"street": ((("sk_horn", 0.15), ("sk_tram", 0.17), ("sk_siren", 0.12)), 8.0, 17.0),
       "rooftops": ((("sk_pigeons", 0.2), ("sk_clock", 0.15), ("sk_copter", 0.24)), 8.0, 16.0),
       "clouds": ((("sk_thunder", 0.3), ("sk_liner", 0.24), ("sk_swifts", 0.12)), 8.0, 16.0),
       "high": ((("sk_gust", 0.24), ("sk_steel", 0.2), ("sk_jet", 0.2)), 8.0, 16.0),
       "space": ((("sk_beep", 0.14), ("sk_radio", 0.13), ("sk_cooling", 0.17)), 8.0, 17.0)}


def air(place: str) -> str:
    """The key of a height's bed."""
    return f"sk_air_{place}"


# ---------------------------------------------------------------------------- the slab in the air
def fans(rate: int) -> np.ndarray:
    """Four small machines with a storey between them, working."""
    s = Loop(rate, 2.0, 71)
    for hz, level in ((146.8, 0.5), (293.7, 0.42), (440.0, 0.2), (587.3, 0.14), (1174.7, 0.05)):
        s.add((s.tone(hz, 0.7, 11) + 0.7 * s.tone(hz * 1.006, 0.7, 13)) * s.swell(17, 0.2), level, 11)
    s.add(s.noise(500, 3600, 0.7) * s.swell(48, 0.5) * s.swell(5, 0.2), 0.3, 19)
    return s.done()


def rush(rate: int) -> np.ndarray:
    """The air it pushes out of its way, and the lifters leaning into it."""
    s = Loop(rate, 3.0, 72)
    s.add(s.noise(180, 1500, 0.8) * s.swell(7, 0.25), 1.0, 31)
    s.add(s.noise(1500, 5200, 0.6) * s.swell(11, 0.3), 0.22, 23)
    for hz, level in ((220.0, 0.22), (440.0, 0.16), (660.0, 0.08)):
        s.add(s.tone(hz, 0.8, 17), level, 9)
    return s.done()


FANS, RUSH = 0.1, 0.2


def loops() -> dict:
    """Every loop, by key: what ``Audio.loop`` and ``Audio.prepare_loops`` need. At most four play at once: two heights
    fading over one another, the lifters, and the air."""
    return {**{air(key): make for key, make in BEDS.items()}, "sk_fans": fans, "sk_rush": rush}


def pace(phase: float, omega: float) -> float:
    """How fast the slab goes by, between 0 at either end of its swing and 1 over the middle at the highest speed there is."""
    return abs(math.cos(phase)) * min(1.0, omega / rules.omega(999))


def nth(chain: int) -> float:
    """The pitch of the ``chain``-th perfect landing in a row: a note higher each time."""
    return SCALE[max(0, min(len(SCALE) - 1, chain - 1))]


def bulk(size) -> float:
    """How high something of this size sounds: a whole floor is 1, and the smaller, the higher."""
    much = max(0.0, size[0] * size[1]) / rules.START_SIZE ** 2
    return 1.45 - 0.45 * min(1.0, much) ** 0.4


# ---------------------------------------------------------------------------- letting go, and landing
def _bring(sr, rng, p):
    """The next floor comes down out of the evening, on four fans."""
    s = Shot(sr, rng, 0.62)
    s.rush(2100 * p, 620 * p, 0.55, 0.0, 1.0, 0.8, 0.45)
    s.tone(s.bend(D4 * 1.5 * p, D4 * p, 0.5), 0.5, 0.0, 0.22, 0.16, None, ((1, 1.0), (2, 0.5), (3, 0.25)))
    return s.out, -34, 0.16


def _go(sr, rng, p):
    """Four clamps open, and four fans have nothing to carry any more."""
    s = Shot(sr, rng, 0.75)
    for at, g in ((0.0, 1.0), (0.012, 0.6)):
        s.click(2300 * p, at, 0.9 * g, 0.006).knock(910 * p, at, 0.4 * g, dsp.BELL, 0.08, 0.1)
    s.rush(3600 * p, 1500 * p, 0.09, 0.005, 0.7, 0.7, 0.15)
    s.tone(s.bend(D4 * p, D4 * 2.2 * p, 0.6, 0.7), 0.6, 0.03, 0.26, 0.04, 0.45, ((1, 1.0), (2, 0.5), (3, 0.3)))
    s.rush(900 * p, 3000 * p, 0.6, 0.03, 0.6, 0.8, 0.3)
    return s.out, -28, 0.16


def _land(sr, rng, p):
    """A storey comes down on another: concrete first, then everything on the shelves."""
    s = Shot(sr, rng, 0.85)
    s.tone(s.bend(118 * p, 40 * p, 0.26), 0.26, 0.0, 2.0, 0.001, 0.2).tone(s.bend(210 * p, 84 * p, 0.09), 0.09, 0.0, 0.9, 0.001, 0.07)
    s.knock(196 * p, 0.0, 0.8, dsp.WOOD, 0.8, 0.14).click(1500 * p, 0.0, 0.7, 0.012).rush(700 * p, 240 * p, 0.3, 0.0, 0.8, 0.7, 0.08)
    for _ in range(9):
        s.knock(float(rng.uniform(2100, 4600)) * p, 0.02 + 0.22 * float(rng.random()) ** 1.6, float(rng.uniform(0.12, 0.34)), dsp.GLASS, 0.1, 0.12)
    return s.out, -20, 0.2


def _cut(sr, rng, p):
    """Straight through: steel sings, glass goes, and nobody was in."""
    s = Shot(sr, rng, 0.95)
    s.rush(6400 * p, 1700 * p, 0.2, 0.0, 1.7, 0.8, 0.12).knock(1174.7 * p, 0.0, 0.3, dsp.BELL, 0.16, 0.3).knock(1760 * p, 0.01, 0.2, dsp.BELL, 0.12, 0.25)
    s.tone(s.bend(1500 * p, 520 * p, 0.12), 0.12, 0.0, 0.22, 0.001, 0.1, ((1, 1.0), (2.3, 0.6), (3.7, 0.4)))
    for _ in range(26):
        at = 0.02 + 0.7 * float(rng.random()) ** 1.8
        s.knock(float(rng.uniform(2300, 6400)) * p, at, float(rng.uniform(0.1, 0.4)) * (1.0 - at), dsp.GLASS, 0.12, 0.14)
        s.click(float(rng.uniform(3500, 8000)), at, 0.25 * (1.0 - at), 0.004)
    return s.out, -23, 0.2


def _bolts(sr, rng, p):
    """Dead centre: the bolts find their holes. A softer landing, and four of them go home."""
    s = Shot(sr, rng, 0.55)
    s.tone(s.bend(104 * p, 46 * p, 0.2), 0.2, 0.0, 1.5, 0.002, 0.16)
    for k in range(4):
        at = 0.016 * k + (0.03 if k > 1 else 0.0)
        s.click(2700 * p, at, 0.6, 0.005).knock((587.3 if k % 2 else 440.0) * p, at, 0.4, dsp.BELL, 0.1, 0.16)
    return s.out, -23, 0.16


def _true(sr, rng, p):
    """And the whole floor rings: a bell of glass, a note higher for each in a row."""
    s = Shot(sr, rng, 1.35)
    s.knock(D5 * p, 0.0, 1.0, dsp.GLASS, 0.9, 1.1).knock(D5 * 1.5 * p, 0.04, 0.35, dsp.GLASS, 0.8, 0.9).knock(D4 * p, 0.0, 0.4, dsp.BELL, 0.5, 0.9)
    s.rush(3200, 7400, 0.3, 0.0, 0.14, 0.6, 0.3)
    return s.out, -21, 0.3


def _grow(sr, rng, p):
    """New rooms slide out of the old ones and click into place."""
    s = Shot(sr, rng, 0.8)
    s.rush(500 * p, 2600 * p, 0.34, 0.0, 1.0, 0.7, 0.7)
    for k, step in enumerate((1.5, 2.0, 2.5)):
        s.knock(D4 * step * p, 0.1 + 0.075 * k, 0.55, dsp.BELL, 0.25, 0.45).click(2400 * p, 0.1 + 0.075 * k, 0.4, 0.006)
    return s.out, -26, 0.24


def _slack(sr, rng, p):
    """A fine row of them, over."""
    s = Shot(sr, rng, 0.8)
    for at, step in ((0.0, 1.5), (0.12, 1.25)):
        s.knock(D4 * step * p, at, 0.7, dsp.GLASS, 0.35, 0.6)
    s.rush(1700, 460, 0.3, 0.02, 0.18, 0.6, 0.3)
    return s.out, -30, 0.24


def _tumble(sr, rng, p):
    """A slice of building goes past, and past, with its rooms open."""
    s = Shot(sr, rng, 1.9)
    s.rush(950 * p, 150 * p, 1.7, 0.0, 1.5, 0.7, 0.28).tone(s.bend(150 * p, 52 * p, 0.8, 1.0, 0.6, 7.0), 0.8, 0.03, 0.35, 0.1, 0.7, ((1, 1.0), (2, 0.4), (3, 0.3)))
    for _ in range(16):
        at = 0.05 + 1.2 * float(rng.random()) ** 1.5
        s.knock(float(rng.uniform(1300, 4200)) * p * (1.0 - 0.25 * at), at, float(rng.uniform(0.05, 0.22)) * (1.3 - at), dsp.GLASS if rng.random() < 0.6 else dsp.WOOD, 0.12, 0.12)
    return s.out, -26, 0.3


def _crash(sr, rng, p):
    """It has found the square."""
    s = Shot(sr, rng, 1.7)
    s.tone(s.bend(92 * p, 34 * p, 0.42), 0.42, 0.0, 2.2, 0.002, 0.34).rush(620 * p, 170 * p, 0.7, 0.0, 1.5, 0.7, 0.07).click(1300 * p, 0.0, 1.0, 0.016)
    for _ in range(34):
        at = 1.2 * float(rng.random()) ** 2.0
        s.knock(float(rng.uniform(240, 900)) * p, at, float(rng.uniform(0.1, 0.4)) * (1.25 - at), dsp.WOOD, 0.6, 0.09)
        s.knock(float(rng.uniform(2300, 6200)) * p, at, float(rng.uniform(0.05, 0.22)) * (1.25 - at), dsp.GLASS, 0.12, 0.12)
    return s.out, -22, 0.4


# ---------------------------------------------------------------------------- how far you have come
def _ten(sr, rng, p):
    """Ten more floors: somebody up here has a bell for that."""
    s = Shot(sr, rng, 2.2)
    for k, step in enumerate((1.0, 1.5, 2.0)):
        s.knock(D4 * step * p, 0.11 * k, 0.8 - 0.12 * k, dsp.BELL, 0.9, 1.6).click(3000, 0.11 * k, 0.25, 0.006)
    return s.out, -23, 0.4


def _height(sr, rng, p):
    """A new height opens up."""
    s = Shot(sr, rng, 3.4)
    for k, step in enumerate((1.0, 1.5, 2.0, 2.25, 3.0)):
        s.tone(s.bend(D3 * step * p, D3 * step * p, 3.0, 1.0, 0.06, 4.6 + 0.3 * k), 3.0, 0.07 * k, 0.4 - 0.05 * k, 0.8, 2.1, ((1, 1.0), (2, 0.45), (3, 0.2), (4, 0.08)))
    s.rush(420 * p, 2600 * p, 2.0, 0.0, 0.45, 0.6, 0.5)
    return s.out, -25, 0.6


def _best(sr, rng, p):
    """Higher than ever: the bells turn round and climb."""
    s = Shot(sr, rng, 2.4)
    for k, step in enumerate((1.5, 2.0, 2.5, 3.0)):
        s.knock(D4 * step * p, 0.09 * k, 0.6 + 0.08 * k, dsp.BELL, 0.7, 1.5).knock(D5 * step * p, 0.09 * k + 0.012, 0.3, dsp.GLASS, 0.8, 1.0)
    s.tone(D4 * 1.5 * p, 1.5, 0.2, 0.1, 0.1, 1.2, ((1, 1.0), (2, 0.4)))
    return s.out, -23, 0.4


def _missed(sr, rng, p):
    """Not a slice of it: the whole floor."""
    s = Shot(sr, rng, 1.0)
    for at, step, g in ((0.0, 1.125, 0.7), (0.17, 0.75, 0.9)):
        s.knock(D4 * step * p, at, g, dsp.BELL, 0.3, 0.6).tone(D4 * step * p, 0.5, at, 0.2, 0.02, 0.4, ((1, 1.0), (2, 0.3)))
    return s.out, -26, 0.3


def _end(sr, rng, p):
    """The site falls silent: one deep blow, and the steel takes it."""
    s = Shot(sr, rng, 2.8)
    s.tone(s.bend(86 * p, 30 * p, 0.6), 0.6, 0.0, 2.2, 0.002, 0.5).click(900, 0.0, 0.8, 0.02)
    n = dsp.samples(1.5, sr)
    groan = dsp.glide(118 * p, 71 * p, n) * (1.0 + 0.03 * np.sin(TAU * 5.0 * dsp.tvec(n, sr)))
    s.put(dsp.bandpass(dsp.saw(groan, n, sr), 430 * p, sr, 1.4) * np.sin(np.linspace(0, math.pi, n)) ** 0.8, 0.06, 0.5)
    for step in (1.0, 1.1892, 1.5):
        s.knock(D3 * step * p, 0.3, 0.5, dsp.BELL, 0.9, 2.0)
    return s.out, -21, 0.45


def _down(sr, rng, p):
    """All the way back down, through everything there was."""
    s = Shot(sr, rng, 2.4)
    s.rush(2400 * p, 260 * p, 2.2, 0.0, 1.7, 0.7, 0.4).rush(5200 * p, 1200 * p, 1.4, 0.0, 0.3, 0.6, 0.4)
    s.tone(s.bend(D4 * p, D3 * p, 1.9), 1.9, 0.05, 0.12, 0.6, 1.4, ((1, 1.0), (2, 0.4)))
    return s.out, -28, 0.35


def _lights(sr, rng, p):
    """Light runs up it, floor by floor."""
    s = Shot(sr, rng, 1.9)
    steps = (1.0, 1.125, 1.25, 1.5, 1.6875, 2.0, 2.25, 2.5, 3.0, 3.375, 4.0)
    for k, step in enumerate(steps):
        s.knock(D4 * step * p, 0.076 * k, 0.32 + 0.03 * k, dsp.GLASS, 0.4, 0.5)
    s.knock(D5 * 2 * p, 0.86, 0.6, dsp.GLASS, 0.9, 0.9).knock(D5 * p, 0.86, 0.4, dsp.BELL, 0.5, 0.9)
    return s.out, -27, 0.4


def _top(sr, rng, p):
    """Topped out: every bell on the site."""
    s = Shot(sr, rng, 3.4)
    for k, step in enumerate((1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0)):
        s.knock(D4 * step * p, 0.09 * k, 0.75 - 0.05 * k, dsp.BELL, 0.9, 2.2).knock(D5 * step * p, 0.09 * k + 0.02, 0.3, dsp.GLASS, 1.0, 1.4)
    for step in (0.5, 1.0, 1.25, 1.5):
        s.tone(D4 * step * p, 2.8, 0.1, 0.11, 0.2, 2.5, ((1, 1.0), (2, 0.4), (3, 0.16)))
    return s.out, -20, 0.45


# ---------------------------------------------------------------------------- now and then: the street and the roofs
def _horn(sr, rng, p):
    """Somebody was slow to see that it is green."""
    s = Shot(sr, rng, 1.0)
    for at, sec in ((0.0, 0.13), (0.24, 0.34)):
        for hz in (370.0 * p, 466.2 * p):
            s.tone(hz, sec, at, 0.5, 0.012, None, ((1, 1.0), (2, 0.7), (3, 0.5), (4, 0.3), (5, 0.2)))
    return s.dark(1300).out, -31, 0.85


def _tram(sr, rng, p):
    """A tram says that it won't stop."""
    s = Shot(sr, rng, 1.7)
    for at, g in ((0.0, 1.0), (0.19, 0.8), (0.62, 0.9), (0.81, 0.7)):
        s.knock(D5 * 1.5 * p, at, g, dsp.BELL, 0.35, 0.7).knock(D5 * 1.5 * 2.42 * p, at, 0.25 * g, dsp.BELL, 0.2, 0.3)
    return s.dark(3200).out, -32, 0.8


def _siren(sr, rng, p):
    """Not for you. Several streets away, and going the other way."""
    s = Shot(sr, rng, 3.2)
    n = dsp.samples(3.0, sr)
    t = dsp.tvec(n, sr)
    f = (430.0 + 150.0 * (0.5 - 0.5 * np.cos(TAU * 0.62 * t))) * p * np.linspace(1.03, 0.96, n)
    s.put(dsp.additive(f, n, sr, [(1, 1.0), (2, 0.35), (3, 0.16)]) * np.sin(np.linspace(0, math.pi, n)) ** 1.2)
    return s.dark(900).out, -33, 0.95


def _pigeons(sr, rng, p):
    """All of them at once."""
    s = Shot(sr, rng, 1.5)
    for k in range(4):
        at, beat = 0.05 * k, float(rng.uniform(0.052, 0.066))
        for n in range(15):
            fade = math.exp(-n * 0.13)
            s.rush(1900 * p, 700 * p, 0.04, at, 0.8 * fade, 0.8, 0.25).click(1100 * p, at, 0.3 * fade, 0.006, 0.9)
            at += beat * (1.0 + 0.04 * n)
    return s.out, -29, 0.3


def _clock(sr, rng, p):
    """A church on the other side of the river, counting."""
    s = Shot(sr, rng, 4.2)
    for at in (0.0, 1.25):
        s.knock(D3 * p, at, 1.0, dsp.BELL, 1.3, 2.8).knock(D4 * 1.189 * p, at, 0.35, dsp.BELL, 0.9, 2.0)
    return s.dark(1500).out, -31, 0.95


def _copter(sr, rng, p):
    """A helicopter, on its way to somewhere else."""
    s = Shot(sr, rng, 5.2)
    n = dsp.samples(5.0, sr)
    t = dsp.tvec(n, sr)
    turns = dsp.phase(dsp.glide(12.6 * p, 11.4 * p, n), n, sr)
    chop = np.maximum(0.0, np.sin(TAU * turns)) ** 4
    body = dsp.bandpass(dsp.noise(n, rng, "pink") * 2.5, dsp.glide(190, 130, n), sr, 0.9) * (0.15 + chop) + 0.4 * dsp.additive(np.full(n, 88.0 * p), n, sr, [(1, 1.0), (2, 0.5)]) * chop
    s.put(body * np.sin(math.pi * t / 5.0) ** 1.4)
    return s.dark(1400).out, -28, 0.5


# ---------------------------------------------------------------------------- the clouds, and over them
def _thunder(sr, rng, p):
    """In a cloud a long way off. It has been going to rain again all evening."""
    s = Shot(sr, rng, 4.0)
    s.rush(150 * p, 62 * p, 3.6, 0.0, 2.2, 0.6, 0.12)
    for _ in range(9):
        at = float(rng.uniform(0.0, 2.2))
        s.rush(120 * p, 55 * p, float(rng.uniform(0.3, 0.8)), at, float(rng.uniform(0.6, 1.5)) * (1.0 - at / 3.4), 0.7, 0.2)
    return s.dark(420).out, -26, 0.7


def _liner(sr, rng, p):
    """An airliner goes by, level with you, full of people looking out."""
    s = Shot(sr, rng, 5.6)
    s.rush(520 * p, 170 * p, 5.4, 0.0, 1.8, 0.5, 0.42).rush(2100 * p, 700 * p, 4.2, 0.4, 0.22, 0.6, 0.36)
    s.tone(s.bend(247 * p, 185 * p, 4.6), 4.6, 0.3, 0.1, 1.9, 2.6, ((1, 1.0), (2, 0.4), (3, 0.3)))
    return s.dark(2200).out, -29, 0.6


def _swifts(sr, rng, p):
    """The last swifts of the evening, screaming with joy."""
    s = Shot(sr, rng, 1.3)
    for k in range(5):
        hz = float(rng.uniform(4300, 5300)) * p
        s.tone(s.bend(hz, hz * 0.84, 0.24, 1.0, 0.5, 38.0), 0.24, 0.18 * k + float(rng.uniform(0, 0.05)), 0.6, 0.05)
    return s.out, -34, 0.65


def _gust(sr, rng, p):
    """It leans on the tower, and lets go."""
    s = Shot(sr, rng, 3.2)
    s.rush(260 * p, 640 * p, 3.0, 0.0, 1.6, 0.6, 0.45).rush(840 * p, 905 * p, 2.2, 0.35, 0.8, 9.0, 0.5)
    return s.out, -28, 0.4


def _steel(sr, rng, p):
    """And the tower answers, somewhere in its bones."""
    s = Shot(sr, rng, 1.7)
    at, last = 0.0, 1.1
    while at < last:
        k = at / last
        s.knock(float(rng.uniform(104, 116)) * p * (1.0 + 0.25 * k), at, 0.6 * math.sin(math.pi * (0.1 + 0.8 * k)), dsp.WOOD, 0.8, 0.09)
        at += 0.05 - 0.022 * math.sin(math.pi * k) + float(rng.uniform(0, 0.007))
    s.knock(196 * p, 1.14, 0.35, dsp.BELL, 0.4, 0.5)
    return s.dark(1400).out, -30, 0.45


def _jet(sr, rng, p):
    """Something very fast, very high, that is already gone where you hear it."""
    s = Shot(sr, rng, 5.0)
    s.rush(330 * p, 120 * p, 4.8, 0.0, 2.0, 0.5, 0.5)
    return s.dark(900).out, -29, 0.7


# ---------------------------------------------------------------------------- the edge of space
def _beep(sr, rng, p):
    """A satellite, to whom it may concern."""
    s = Shot(sr, rng, 1.6)
    for at in (0.0, 0.16, 0.32, 0.8):
        s.tone(D5 * 3 * p, 0.07 if at < 0.8 else 0.22, at, 0.6, 0.004)
    return s.out, -35, 0.6


def _radio(sr, rng, p):
    """Somebody down there, reading out numbers."""
    s = Shot(sr, rng, 2.4)
    at = 0.12
    for _ in range(8):
        sec = float(rng.uniform(0.09, 0.2))
        n = dsp.samples(sec, sr)
        voice = dsp.saw(dsp.glide(float(rng.uniform(108, 138)) * p, float(rng.uniform(96, 122)) * p, n), n, sr)
        first, second = float(rng.uniform(420, 760)), float(rng.uniform(1100, 1900))
        s.put((dsp.bandpass(voice, first, sr, 3.0) + 0.7 * dsp.bandpass(voice, second, sr, 4.0)) * np.sin(np.linspace(0, math.pi, n)) ** 0.5, at, 1.0)
        at += sec + float(rng.uniform(0.02, 0.12))
    hiss = dsp.samples(2.2, sr)
    s.put(dsp.bandpass(dsp.noise(hiss, rng), 1900, sr, 0.8) * np.sin(np.linspace(0, math.pi, hiss)) ** 0.4, 0.0, 0.16)
    s.click(2400, 0.02, 0.5, 0.01).click(2100, 2.16, 0.5, 0.01)
    s.out = dsp.bandpass(s.out, 1300, sr, 0.8)
    return s.out, -33, 0.25


def _cooling(sr, rng, p):
    """Metal that was in the sun a moment ago."""
    s = Shot(sr, rng, 1.8)
    for _ in range(7):
        s.knock(float(rng.uniform(1100, 2300)) * p, float(rng.uniform(0.0, 1.5)), float(rng.uniform(0.2, 0.8)), dsp.BELL, 0.1, 0.12)
    return s.out, -34, 0.35


SHOTS = {
    "sk_bring": _bring, "sk_go": _go, "sk_land": _land, "sk_cut": _cut, "sk_bolts": _bolts, "sk_true": _true, "sk_grow": _grow, "sk_slack": _slack,
    "sk_tumble": _tumble, "sk_crash": _crash, "sk_ten": _ten, "sk_height": _height, "sk_missed": _missed, "sk_best": _best, "sk_end": _end, "sk_down": _down,
    "sk_lights": _lights, "sk_top": _top,
    "sk_horn": _horn, "sk_tram": _tram, "sk_siren": _siren, "sk_pigeons": _pigeons, "sk_clock": _clock, "sk_copter": _copter,
    "sk_thunder": _thunder, "sk_liner": _liner, "sk_swifts": _swifts, "sk_gust": _gust, "sk_steel": _steel, "sk_jet": _jet,
    "sk_beep": _beep, "sk_radio": _radio, "sk_cooling": _cooling}
SOON = ("sk_go", "sk_land", "sk_bolts", "sk_true", "sk_cut", "sk_tumble")          # heard within moments: made before the game opens

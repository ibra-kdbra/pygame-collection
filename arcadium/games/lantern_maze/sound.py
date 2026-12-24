"""Lantern Maze's sounds, made in code.

- **An air for each place** (``BEDS``), a seamless loop that fades over to the next as the floors change: a draught in
  the crypt, timber settling over the cellars, earth and leaves in the roots, water in the cisterns, and in the deep the
  mountain itself. Now and then something is heard over it (``FAR``): a slab shifting, a mouse, an owl a long way up.
- **The lantern**: its flame, close by, which sputters when the oil runs low.
- **The portal**: its call, a note that climbs a scale as it gets nearer, and close up the chord it hums. The top of
  that chord is only heard when it is ahead of you, so turning round is enough to find it.
- **One-shots** (``SHOTS``): footsteps for each kind of ground, crystals, the way through, the flame going out.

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


# ---------------------------------------------------------------------------- the places
def crypt(rate: int) -> np.ndarray:
    """A still room of stone, and a draught that has found a crack in it."""
    s = Loop(rate, 10.0, 81)
    s.add(s.noise(120, 900, 1.0) * s.swell(1, 0.45) * s.swell(3, 0.2), 1.0, 83)
    s.add(s.noise(45, 160, 0.8) * s.swell(2, 0.4), 0.4, 97)
    for hz, times, level in ((440.0, 2, 0.32), (587.3, 1, 0.2)):                 # it whistles, very nearly in tune
        s.add(s.noise(hz * 0.965, hz * 1.035, 0.0) * s.swell(times, 0.95, 2.5) * s.swell(7, 0.3), level, 47, 0.3 - 0.8 * (times == 1))
    s.add(s.tone(73.4, 0.3, 2) * s.swell(2, 0.6), 0.14, 29)
    return s.done()


def cellars(rate: int) -> np.ndarray:
    """A house stands on top of this: its timbers settle, and something drips."""
    s = Loop(rate, 9.0, 82)
    s.add(s.noise(110, 620, 1.0) * s.swell(1, 0.35) * s.swell(4, 0.2), 1.0, 71)
    s.add(s.noise(45, 150, 0.8) * s.swell(3, 0.4), 0.45, 89)
    s.add(s.noise(700, 2600, 0.8) * s.swell(2, 0.7), 0.12, 37)
    for hz, count, pan in ((172.0, 5, -0.5), (236.0, 4, 0.45)):                  # beams
        s.add(s.tone(hz, 3.0, 23) * s.swell(170, 1.0, 5.0) * s.specks(count, 0.2, 0.5, 0.7), 0.15, 13, pan)
    s.add(s.tone(392.0) * s.specks(4, 0.05, 0.09, 0.2), 0.2, 19, 0.6)
    return s.done()


def roots(rate: int) -> np.ndarray:
    """Earth, leaves that stir, a trickle, and crickets that came in for the night."""
    s = Loop(rate, 9.6, 83)
    s.add(s.noise(130, 1100, 1.2) * s.swell(1, 0.5) * s.swell(3, 0.25), 1.0, 61)
    s.add(s.noise(1900, 6800, 0.5) * s.swell(2, 0.9, 1.8) * s.swell(9, 0.5), 0.2, 31, -0.2)
    s.add(s.noise(500, 3200, 0.7) * sum(s.swell(k, 0.85, 2.0) for k in (17, 27, 39)) / 3, 0.14, 43, 0.5)
    for hz, every, at, pan in ((3950, 1.2, 0.3, -0.65), (4480, 1.6, 0.9, 0.6)):
        when = (s.t * s.seconds - at) % every
        chirp = sum(np.sin(np.clip((when - c * 0.055) / 0.034, 0, 1) * math.pi) ** 2 for c in range(3))
        s.add(s.tone(hz) * chirp * s.swell(1, 0.6), 0.055, 0, pan)
    return s.done()


def cisterns(rate: int) -> np.ndarray:
    """Black water lapping at stone, and drops that ring a long way off."""
    s = Loop(rate, 9.0, 84)
    s.add(s.noise(90, 620, 1.0) * s.swell(2, 0.4), 0.6, 79)
    lap = s.swell(5, 0.9, 2.2) * s.swell(2, 0.5)
    s.add(s.noise(260, 1900, 0.8) * lap, 0.75, 53)
    s.add(s.noise(900, 3600, 0.7) * np.roll(lap, int(0.3 * rate)) ** 2, 0.25, 37, -0.3)
    for hz, count, pan in ((D5 * 1.5, 3, -0.6), (D5 * 2, 2, 0.6), (D5 * 1.125, 3, 0.2), (D5 * 2.5, 2, -0.2)):
        s.add(s.tone(hz) * s.specks(count, 0.4, 0.9, 0.5), 0.12, 23, pan)
    return s.done()


def deep(rate: int) -> np.ndarray:
    """The mountain breathing in its sleep."""
    s = Loop(rate, 12.0, 85)
    breath = s.swell(2, 0.8, 1.4)
    s.add(s.noise(38, 210, 0.8) * breath, 0.8, 97)
    s.add(s.noise(170, 820, 0.9) * np.roll(breath, int(1.2 * rate)) ** 2, 0.75, 67)
    for hz, level in ((55.0, 0.3), (73.4, 0.26), (110.0, 0.2), (146.8, 0.14), (174.6, 0.09)):
        s.add((s.tone(hz) + 0.7 * s.tone(hz + 0.25)) * s.swell(int(s.rng.integers(1, 4)), 0.6), level, 59)
    for hz, times, pan in ((1396.9, 3, 0.5), (1760.0, 2, -0.5)):                 # the basalt rings, if you hold your breath
        s.add((s.tone(hz) + s.tone(hz + 0.75)) * s.swell(times, 0.98, 6.0), 0.022, 31, pan)
    return s.done()


BEDS = {"crypt": crypt, "cellars": cellars, "roots": roots, "cisterns": cisterns, "deep": deep}
BED_LEVEL = {"crypt": 0.24, "cellars": 0.24, "roots": 0.21, "cisterns": 0.3, "deep": 0.25}
# heard now and then: what, how loud, and the least and most seconds between
FAR = {"crypt": ((("lm_sigh", 0.2), ("lm_sigh", 0.2), ("lm_slab", 0.24), ("lm_toll", 0.13)), 7.0, 16.0),
       "cellars": ((("lm_beam", 0.24), ("lm_beam", 0.22), ("lm_cask", 0.2)), 6.0, 14.0),
       "roots": ((("lm_owl", 0.13), ("lm_frog", 0.15), ("lm_frog", 0.13), ("lm_rustle", 0.2)), 6.0, 15.0),
       "cisterns": ((("lm_gurgle", 0.2), ("lm_chain", 0.16), ("lm_gurgle", 0.17)), 7.0, 16.0),
       "deep": ((("lm_groan", 0.32), ("lm_pebble", 0.2), ("lm_groan", 0.26)), 8.0, 18.0)}
STEPS = {"crypt": "lm_step_stone", "cellars": "lm_step_brick", "roots": "lm_step_earth", "cisterns": "lm_step_water", "deep": "lm_step_rock"}


# ---------------------------------------------------------------------------- the lantern and the portal
def burn(rate: int) -> np.ndarray:
    """A small flame behind glass: it breathes more than it burns."""
    s = Loop(rate, 5.0, 91)
    s.add(s.noise(130, 800, 0.9) * s.swell(11, 0.4) * s.swell(4, 0.3), 1.0, 17)
    s.add(s.noise(1800, 6200, 0.4) * s.swell(7, 0.4), 0.16, 11)
    s.add(s.noise(1200, 7000, 0.2) * s.specks(16, 0.004, 0.016, 2.0), 0.35, 7)
    return s.done()


def gutter(rate: int) -> np.ndarray:
    """The same flame with next to nothing to burn: it gulps, spits and nearly goes."""
    s = Loop(rate, 4.0, 92)
    flap = np.clip(s.swell(29, 1.0) * s.swell(9, 0.7) * s.swell(5, 0.6) * 1.6, 0, 1)
    s.add(s.noise(110, 1000, 0.7) * flap, 1.0, 17)
    s.add(s.noise(900, 7500, 0.2) * s.specks(46, 0.006, 0.03, 1.3), 0.9, 9)
    s.add(s.noise(300, 1600, 0.6) * s.specks(8, 0.05, 0.12, 0.6), 0.7, 13)
    return s.done()


def ring(rate: int) -> np.ndarray:
    """The portal's chord, and the air its rings stir as they go round."""
    s = Loop(rate, 8.0, 93)
    for hz, level in ((73.4, 0.3), (110.0, 0.32), (146.8, 0.5), (220.0, 0.42), (293.7, 0.34), (370.0, 0.18), (440.0, 0.14)):
        s.add((s.tone(hz) + 0.8 * s.tone(hz + 0.4)) * s.swell(int(s.rng.integers(2, 5)), 0.4), level, 61)
    s.add(s.noise(250, 1700, 0.8) * s.swell(6, 0.85, 1.6), 0.45, 71)
    return s.done()


def gleam(rate: int) -> np.ndarray:
    """The top of that chord: light, if light could be heard."""
    s = Loop(rate, 8.0, 94)
    for hz, times, level, pan in ((587.3, 3, 0.4, 0.2), (880.0, 4, 0.4, -0.3), (1174.7, 5, 0.26, 0.4), (1480.0, 7, 0.16, -0.4), (1760.0, 3, 0.14, 0.1), (2637.0, 6, 0.07, 0.5)):
        s.add((s.tone(hz) + s.tone(hz + 0.75)) * s.swell(times, 0.8, 2.0), level, 37, pan)
    s.add(s.noise(3500, 8000, 0.4) * s.swell(5, 0.8, 2.0), 0.05, 29)
    return s.done()


FLAME, RING, GLEAM = 0.13, 0.36, 0.26                              # how loud each is at its loudest
RING_RANGE = 7.0                                                # cells from which the portal's chord is heard
FLIGHT = 0.34                                                   # seconds a crystal takes to reach the lantern


def loops() -> dict:
    """Every loop, by key: what ``Audio.loop`` and ``Audio.prepare_loops`` need. At most six play at once: two places
    fading over one another, the flame between burning and sputtering, and the portal's two."""
    return {**{air(key): make for key, make in BEDS.items()}, "lm_burn": burn, "lm_gutter": gutter, "lm_ring": ring, "lm_gleam": gleam}


def air(place: str) -> str:
    """The key of a place's bed."""
    return f"lm_air_{place}"


def called(near: float) -> float:
    """The pitch of the portal's call from ``near`` (0 as far off as it can be heard, 1 on top of it)."""
    return SCALE[max(0, min(len(SCALE) - 1, int(near * len(SCALE))))]


def chained(combo: int) -> float:
    """The pitch of a crystal picked up: a note higher for each one in the chain, up to an octave."""
    return SCALE[max(0, min(5, combo - 1))]


# ---------------------------------------------------------------------------- walking
def _step_stone(sr, rng, p):
    """A boot on a flagstone, in a room that answers."""
    s = Shot(sr, rng, 0.22)
    s.tone(s.bend(150 * p, 78 * p, 0.07), 0.07, 0.0, 0.8, 0.001, 0.05).click(1250 * p, 0.0, 0.7, 0.011).knock(410 * p, 0.001, 0.3, dsp.WOOD, 0.7)
    s.click(2300 * p, 0.045, 0.2, 0.012, 0.9).rush(1500 * p, 2600 * p, 0.07, 0.05, 0.13, 0.8, 0.3)         # the toe follows, with a little grit
    return s.out, -29, 0.34


def _step_brick(sr, rng, p):
    """Brick underfoot, dust on it, and a low roof of boards."""
    s = Shot(sr, rng, 0.2)
    s.tone(s.bend(170 * p, 92 * p, 0.06), 0.06, 0.0, 0.8, 0.001, 0.045).click(900 * p, 0.0, 0.65, 0.012).knock(560 * p, 0.0, 0.25, dsp.WOOD, 0.5)
    s.rush(2100 * p, 3400 * p, 0.09, 0.03, 0.3, 0.7, 0.35)
    return s.out, -30, 0.12


def _step_earth(sr, rng, p):
    """Soft earth, and a leaf or two."""
    s = Shot(sr, rng, 0.24)
    s.tone(s.bend(120 * p, 62 * p, 0.09), 0.09, 0.0, 1.0, 0.004, 0.07).rush(420 * p, 260 * p, 0.09, 0.0, 0.8, 0.8, 0.15)
    for _ in range(4):
        s.click(float(rng.uniform(2200, 5200)), float(rng.uniform(0.01, 0.13)), float(rng.uniform(0.08, 0.26)), 0.01, 0.8)
    return s.out, -30, 0.12


def _step_water(sr, rng, p):
    """In to the ankle and out again."""
    s = Shot(sr, rng, 0.42)
    s.rush(700 * p, 1900 * p, 0.13, 0.0, 1.0, 0.7, 0.18).tone(s.bend(210 * p, 110 * p, 0.08), 0.08, 0.0, 0.5, 0.004, 0.06)
    for _ in range(5):                                                           # what runs off the boot
        hz = float(rng.uniform(520, 1400)) * p
        s.tone(s.bend(hz, hz * 1.5, 0.04), 0.04, float(rng.uniform(0.08, 0.32)), float(rng.uniform(0.1, 0.28)), 0.004, 0.03)
    s.rush(1500 * p, 800 * p, 0.2, 0.13, 0.32, 0.8, 0.3)
    return s.out, -28, 0.42


def _step_wet(sr, rng, p):
    """A wet boot on a stepping stone."""
    s = Shot(sr, rng, 0.24)
    s.tone(s.bend(165 * p, 85 * p, 0.06), 0.06, 0.0, 0.7, 0.001, 0.05).click(1500 * p, 0.0, 0.6, 0.01).rush(1300 * p, 2700 * p, 0.09, 0.015, 0.45, 0.8, 0.3)
    return s.out, -29, 0.42


def _step_rock(sr, rng, p):
    """Basalt: hard, and hollow a long way down."""
    s = Shot(sr, rng, 0.3)
    s.tone(s.bend(118 * p, 58 * p, 0.12), 0.12, 0.0, 1.0, 0.001, 0.1).knock(262 * p, 0.0, 0.5, dsp.WOOD, 1.3).click(1700 * p, 0.0, 0.45, 0.008)
    s.click(2600 * p, 0.05, 0.12, 0.01, 0.9)
    return s.out, -28, 0.5


def _bump(sr, rng, p):
    """A shoulder against stone, and the lantern rattling on its bail."""
    s = Shot(sr, rng, 0.34)
    s.tone(s.bend(120 * p, 55 * p, 0.12), 0.12, 0.0, 1.1, 0.002, 0.1).rush(500 * p, 280 * p, 0.12, 0.0, 0.7, 0.8, 0.1)
    for k in range(3):
        s.knock((1750 + 160 * k) * p, 0.02 + 0.055 * k, 0.2 - 0.05 * k, dsp.GLASS, 0.12, 0.12)
    return s.out, -25, 0.16


def _bail(sr, rng, p):
    """The lantern swings, and its handle has something to say about it."""
    s = Shot(sr, rng, 0.2)
    n = dsp.samples(0.14, sr)
    f = dsp.glide(1320 * p, 1580 * p, n, 1.3)
    grain = 0.6 + 0.4 * np.sin(TAU * dsp.phase(dsp.glide(60, 95, n), n, sr))
    s.put(dsp.bandpass(dsp.saw(f, n, sr), 2600, sr, 1.4) * grain * np.sin(np.linspace(0, math.pi, n)) ** 0.8, 0.0, 0.5)
    s.click(2400 * p, 0.13, 0.35, 0.006)
    return s.out, -36, 0.1


def _swish(sr, rng, p):
    """Round on your heel: cloth, air, and a lantern that would rather have stayed."""
    s = Shot(sr, rng, 0.42)
    s.rush(420 * p, 1300 * p, 0.24, 0.0, 1.0, 0.8, 0.45).click(1100 * p, 0.17, 0.4, 0.014)
    s.rush(1700 * p, 2700 * p, 0.1, 0.16, 0.35, 0.8, 0.2).knock(1900 * p, 0.2, 0.12, dsp.GLASS, 0.14, 0.12).knock(2060 * p, 0.29, 0.07, dsp.GLASS, 0.14, 0.12)
    return s.out, -29, 0.16


# ---------------------------------------------------------------------------- the flame
def _light(sr, rng, p):
    """A match, and the wick takes it."""
    s = Shot(sr, rng, 1.2)
    s.rush(2600 * p, 5200 * p, 0.16, 0.0, 1.0, 0.7, 0.75).rush(5200 * p, 1800 * p, 0.34, 0.14, 0.7, 0.7, 0.08)
    s.rush(160 * p, 420 * p, 0.42, 0.42, 1.8, 0.8, 0.3).tone(s.bend(96 * p, 140 * p, 0.3), 0.3, 0.44, 0.5, 0.06, 0.24)
    s.knock(1480 * p, 0.86, 0.16, dsp.GLASS, 0.3, 0.3)                           # and the glass comes down over it
    return s.out, -26, 0.2


def _fill(sr, rng, p):
    """Light runs into the lantern and the flame jumps."""
    s = Shot(sr, rng, 0.75)
    s.rush(180 * p, 640 * p, 0.4, 0.0, 1.6, 0.8, 0.25).tone(s.bend(110 * p, 196 * p, 0.3), 0.3, 0.0, 0.5, 0.02, 0.26)
    for k in range(4):                                                           # glug, glug
        hz = (290 + 46 * k) * p
        s.tone(s.bend(hz, hz * 1.55, 0.07), 0.07, 0.05 + 0.095 * k, 0.55 - 0.08 * k, 0.008, 0.05)
    return s.out, -27, 0.16


def _low(sr, rng, p):
    """The flame gulps: there is not much left."""
    s = Shot(sr, rng, 0.7)
    for at, g in ((0.0, 1.0), (0.17, 0.7), (0.4, 0.85)):
        s.rush(420 * p, 170 * p, 0.12, at, g * 1.4, 0.8, 0.15).click(2600 * p, at + 0.03, 0.25 * g, 0.012, 0.8)
    s.tone(D4 * p, 0.5, 0.06, 0.16, 0.05, 0.4, ((1, 1.0), (2, 0.2))).tone(D4 * 1.2 * p, 0.45, 0.06, 0.12, 0.05, 0.36, ((1, 1.0),))
    return s.out, -26, 0.2


def _out(sr, rng, p):
    """It gutters, is shaken, catches once more, and is gone; the wick hisses after it."""
    s = Shot(sr, rng, 1.9)
    for at, g in ((0.0, 1.0), (0.15, 0.7), (0.36, 0.55), (1.02, 0.7)):
        s.rush(480 * p, 150 * p, 0.14, at, g * 1.5, 0.8, 0.12)
    for k in range(5):                                                           # glass and brass, shaken
        s.knock((1500 + 130 * (k % 3)) * p, 0.42 + 0.075 * k, 0.16, dsp.GLASS, 0.13, 0.12)
    s.rush(5200 * p, 2600 * p, 0.6, 1.16, 0.4, 0.6, 0.06)
    return s.out, -24, 0.2


def _dark(sr, rng, p):
    """And then there is only the dark: two low notes, falling."""
    s = Shot(sr, rng, 2.2)
    for at, sec, hz in ((0.0, 1.2, 146.8), (0.0, 1.2, 174.6), (0.5, 1.6, 110.0), (0.5, 1.6, 73.4)):
        s.tone(hz * p, sec, at, 0.5, 0.12, sec * 0.9, ((1, 1.0), (2, 0.4), (3, 0.16), (5, 0.04)))
    s.rush(300 * p, 90 * p, 1.5, 0.2, 0.7, 0.7, 0.25)
    return s.dark(1400).out, -22, 0.5


# ---------------------------------------------------------------------------- crystals
def _shimmer(sr, rng, p):
    """A crystal is near: a wet finger round the rim of a glass."""
    s = Shot(sr, rng, 0.9)
    for step, at, g in ((4.0, 0.0, 0.5), (6.0, 0.07, 0.32), (5.0, 0.16, 0.2)):
        s.tone(s.bend(D4 * step * p, D4 * step * p, 0.7, 1.0, 0.05, 6.5), 0.7, at, g, 0.09, 0.5)
    return s.out, -33, 0.4


def _crystal(sr, rng, p):
    """A small one comes away."""
    s = Shot(sr, rng, 0.9)
    s.click(4200, 0.0, 0.5, 0.005)
    for k, step in enumerate((2.0, 3.0, 4.0)):
        s.knock(D4 * step * p, 0.045 * k, 0.8 - 0.1 * k, dsp.GLASS, 0.7, 0.75)
    return s.out, -23, 0.26


def _cluster(sr, rng, p):
    """A large one: a chord of them, and the stone under it lets go."""
    s = Shot(sr, rng, 1.4)
    s.click(3300, 0.0, 0.7, 0.007).tone(s.bend(150 * p, 70 * p, 0.12), 0.12, 0.0, 0.5, 0.002, 0.1)
    for k, step in enumerate((1.0, 1.5, 2.0, 2.5, 3.0, 4.0)):
        s.knock(D4 * step * p, 0.04 * k, 0.85 - 0.07 * k, dsp.GLASS, 0.9, 1.2)
    for _ in range(5):
        s.click(float(rng.uniform(3000, 6500)), float(rng.uniform(0.05, 0.4)), 0.12, 0.006)
    return s.out, -21, 0.3


# ---------------------------------------------------------------------------- the portal
def _call(sr, rng, p):
    """The portal calls: one breath of a note, with its fifth in it."""
    s = Shot(sr, rng, 0.62)
    hz = s.bend(D4 * 0.985 * p, D4 * p, 0.55, 2.0, 0.1, 5.0)
    s.tone(hz, 0.55, 0.0, 0.9, 0.09, None, ((1, 1.0), (2, 0.3), (3, 0.16), (4, 0.05)))
    s.tone(hz * 1.002, 0.55, 0.0, 0.5, 0.13, None, ((1, 1.0), (3, 0.2)))
    return s.out, -25, 0.36


def _through(sr, rng, p):
    """Into the light: the rings swing open, the air goes with you, and the chord opens out."""
    s = Shot(sr, rng, 1.9)
    s.knock(196 * p, 0.0, 0.6, dsp.BELL, 0.7, 1.2).knock(D4 * p, 0.07, 0.4, dsp.BELL, 0.6, 1.2)            # bronze
    s.rush(260 * p, 2600 * p, 0.95, 0.0, 1.6, 0.8, 0.72)
    for k, step in enumerate((0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0)):
        s.tone(D4 * step * p, 1.5, 0.09 * k, 0.26, 0.16, 1.4, ((1, 1.0), (2, 0.3), (3, 0.12)))
    for k, step in enumerate((2.0, 2.5, 3.0, 4.0, 5.0)):
        s.knock(D4 * step * p, 0.3 + 0.075 * k, 0.28, dsp.GLASS, 0.9, 1.1)
    return s.out, -20, 0.4


def _arrive(sr, rng, p):
    """Out on the other side: the light goes back where it came from, and there is stone underfoot."""
    s = Shot(sr, rng, 0.9)
    s.rush(2100 * p, 240 * p, 0.6, 0.0, 1.0, 0.8, 0.12)
    s.tone(s.bend(110 * p, 52 * p, 0.16), 0.16, 0.3, 1.0, 0.003, 0.13).click(1000 * p, 0.3, 0.5, 0.012).click(1500 * p, 0.38, 0.25, 0.01)
    return s.out, -25, 0.34


def _paper(sr, rng, p):
    """The map, unfolded or put away."""
    s = Shot(sr, rng, 0.34)
    for at, hz0, hz1, g in ((0.0, 1700, 3600, 0.9), (0.09, 2500, 1500, 0.6), (0.17, 2000, 3900, 0.7)):
        s.rush(hz0 * p, hz1 * p, 0.1, at, g, 0.7, 0.4)
    for _ in range(9):
        s.click(float(rng.uniform(1800, 5000)), float(rng.uniform(0.0, 0.27)), float(rng.uniform(0.1, 0.4)), 0.005)
    return s.out, -30, 0.06


# ---------------------------------------------------------------------------- what else is down here
def _wings(sr, rng, p):
    """Bats, over your head and gone."""
    s = Shot(sr, rng, 1.2)
    for k in range(20):
        at = 0.05 * k + float(rng.uniform(0, 0.018))
        s.rush(700 * p, 1500 * p, 0.045, at, 0.9 * math.sin(math.pi * (k + 1) / 21), 0.8, 0.4)
    for _ in range(6):
        at, hz = float(rng.uniform(0.05, 0.8)), float(rng.uniform(5200, 6800)) * p
        s.tone(s.bend(hz, hz * 0.72, 0.035), 0.035, at, 0.14, 0.003, 0.03)
    return s.out, -29, 0.35


def _scurry(sr, rng, p):
    """A mouse, on business of its own."""
    s = Shot(sr, rng, 0.95)
    at = 0.0
    while at < 0.8:
        s.click(float(rng.uniform(2600, 4200)) * p, at, float(rng.uniform(0.25, 0.6)), 0.004)
        at += float(rng.uniform(0.028, 0.05)) + 0.14 * (rng.random() < 0.07)
    s.tone(s.bend(3300 * p, 4100 * p, 0.05), 0.05, 0.04, 0.3, 0.008, 0.04).tone(s.bend(3700 * p, 3100 * p, 0.06), 0.06, 0.13, 0.25, 0.008, 0.05)
    return s.out, -34, 0.16


def _plink(sr, rng, p):
    """A drop falls into still water."""
    s = Shot(sr, rng, 0.8)
    s.click(2600 * p, 0.0, 0.2, 0.004)
    s.tone(s.bend(D5 * 1.5 * p, D5 * 2.0 * p, 0.09, 0.7), 0.09, 0.004, 1.0, 0.002, 0.08).tone(D5 * 2 * p, 0.6, 0.05, 0.2, 0.01, 0.4)
    return s.out, -31, 0.8


def _grit(sr, rng, p):
    """Dust and small stones run down from the vault."""
    s = Shot(sr, rng, 0.9)
    s.rush(3200 * p, 1700 * p, 0.6, 0.0, 0.6, 0.6, 0.25)
    for _ in range(12):
        s.click(float(rng.uniform(1500, 4600)) * p, float(rng.uniform(0.1, 0.8)), float(rng.uniform(0.15, 0.6)), 0.005)
    return s.out, -34, 0.35


def _sigh(sr, rng, p):
    """The draught finds the crack again."""
    s = Shot(sr, rng, 2.4)
    n = dsp.samples(2.3, sr)
    f = D4 * 1.5 * p * (1.0 + 0.09 * np.sin(np.linspace(0, math.pi, n)) + 0.012 * np.sin(TAU * 3.1 * dsp.tvec(n, sr)))
    env = np.sin(np.linspace(0, math.pi, n)) ** 1.6
    s.put(dsp.bandpass(dsp.noise(n, rng), f, sr, 14.0) * env, 0.0, 3.0).put(dsp.bandpass(dsp.noise(n, rng, "pink"), f * 0.5, sr, 1.0) * env, 0.0, 0.8)
    return s.out, -29, 0.7


def _slab(sr, rng, p):
    """Somewhere, stone moves on stone."""
    s = Shot(sr, rng, 1.9)
    n = dsp.samples(1.4, sr)
    grain = np.clip(dsp.lowpass(dsp.noise(n, rng), 26.0, sr, 1) * 9.0, 0, 1)
    s.put(dsp.bandpass(dsp.noise(n, rng, "pink") * 5.0, 420 * p, sr, 0.7) * grain * np.sin(np.linspace(0, math.pi, n)) ** 0.5)
    s.tone(s.bend(110 * p, 48 * p, 0.35), 0.35, 1.32, 1.0, 0.002, 0.3).click(480 * p, 1.32, 1.0, 0.03)
    return s.out, -28, 0.8


def _toll(sr, rng, p):
    """A bell. There is no telling whose."""
    s = Shot(sr, rng, 3.0)
    return s.knock(D4 * 0.75 * p, 0.0, 1.0, dsp.BELL, 1.1, 2.9).dark(1600).out, -28, 0.9


def _beam(sr, rng, p):
    """A beam takes the weight a little differently."""
    s = Shot(sr, rng, 0.9)
    at, last = 0.0, 0.7
    while at < last:
        k = at / last
        s.knock(float(rng.uniform(190, 215)) * p * (1.0 + 0.4 * k), at, 0.6 * math.sin(math.pi * (0.1 + 0.85 * k)), dsp.WOOD, 0.8, 0.08)
        at += 0.034 - 0.018 * math.sin(math.pi * k) + float(rng.uniform(0, 0.004))
    return s.dark(1900).out, -29, 0.3


def _cask(sr, rng, p):
    """A drop falls into a barrel that is nearly empty."""
    s = Shot(sr, rng, 0.6)
    s.tone(s.bend(330 * p, 470 * p, 0.08), 0.08, 0.0, 1.0, 0.002, 0.07).tone(166 * p, 0.4, 0.02, 0.5, 0.01, 0.32, ((1, 1.0), (2, 0.3)))
    return s.out, -29, 0.4


def _owl(sr, rng, p):
    """It is night up there, then."""
    s = Shot(sr, rng, 2.1)
    for at, sec, g in ((0.0, 0.3, 0.8), (0.55, 0.14, 0.5), (0.75, 0.75, 1.0)):
        s.tone(s.bend(392 * p, 370 * p, sec, 1.0, 0.25 * (sec > 0.5), 8.0), sec, at, g, 0.05, None, ((1, 1.0), (2, 0.06)))
    return s.dark(1500).out, -30, 0.9


def _frog(sr, rng, p):
    """A frog agrees with itself."""
    s = Shot(sr, rng, 0.7)
    for at in (0.0, 0.3):
        n = dsp.samples(0.2, sr)
        beat = np.maximum(0.0, np.sin(TAU * dsp.phase(dsp.glide(34, 52, n), n, sr))) ** 2
        s.put(dsp.bandpass(dsp.saw(dsp.glide(150 * p, 190 * p, n), n, sr), 780 * p, sr, 2.2) * beat * np.sin(np.linspace(0, math.pi, n)) ** 0.6, at, 1.0)
    return s.out, -30, 0.4


def _rustle(sr, rng, p):
    """Leaves."""
    s = Shot(sr, rng, 0.9)
    for _ in range(4):
        s.rush(float(rng.uniform(2200, 3000)) * p, float(rng.uniform(3600, 5200)) * p, 0.22, float(rng.uniform(0, 0.6)), 0.7, 0.6, 0.5)
    return s.out, -33, 0.25


def _gurgle(sr, rng, p):
    """An old pipe clears its throat."""
    s = Shot(sr, rng, 1.3)
    at = 0.0
    while at < 1.1:
        hz = float(rng.uniform(180, 420)) * p
        s.tone(s.bend(hz, hz * float(rng.uniform(1.3, 1.9)), 0.07), 0.07, at, 0.8 * math.sin(math.pi * (0.06 + at / 1.2)), 0.008, 0.06, ((1, 1.0), (2, 0.25)))
        at += float(rng.uniform(0.04, 0.11))
    return s.out, -30, 0.6


def _chain(sr, rng, p):
    """A chain that hangs in the dark swings against the wall."""
    s = Shot(sr, rng, 1.2)
    for k in range(9):
        at = 0.07 * k + float(rng.uniform(0, 0.05))
        s.knock(float(rng.uniform(1100, 1900)) * p, at, 0.5 - 0.04 * k, dsp.GLASS, 0.25, 0.3).click(3000, at, 0.2, 0.005)
    return s.out, -31, 0.6


def _groan(sr, rng, p):
    """The mountain turns over."""
    s = Shot(sr, rng, 3.0)
    n = dsp.samples(2.9, sr)
    f = dsp.glide(82 * p, 55 * p, n, 1.4) * (1 + 0.02 * np.sin(TAU * 1.7 * dsp.tvec(n, sr)))
    env = np.sin(np.linspace(0, math.pi, n)) ** 1.4
    s.put(dsp.lowpass(dsp.saw(f, n, sr) + 0.6 * dsp.saw(f * 1.5, n, sr), 520, sr, 2) * env).put(dsp.lowpass(dsp.noise(n, rng, "pink") * 2.0, 240, sr, 2) * env, 0.0, 0.7)
    return s.out, -27, 0.7


def _pebble(sr, rng, p):
    """A pebble finds its way down, and it is a long way."""
    s = Shot(sr, rng, 2.0)
    at, gap, g = 0.0, 0.32, 1.0
    while at < 1.8 and g > 0.05:
        s.knock(float(rng.uniform(820, 1250)) * p, at, g, dsp.WOOD, 0.8, 0.12).click(2400, at, 0.3 * g, 0.004)
        at, gap, g = at + gap, gap * 0.8, g * 0.78
    return s.out, -30, 0.9


SHOTS = {
    "lm_step_stone": _step_stone, "lm_step_brick": _step_brick, "lm_step_earth": _step_earth, "lm_step_water": _step_water, "lm_step_wet": _step_wet,
    "lm_step_rock": _step_rock, "lm_bump": _bump, "lm_bail": _bail, "lm_swish": _swish,
    "lm_light": _light, "lm_fill": _fill, "lm_low": _low, "lm_out": _out, "lm_dark": _dark,
    "lm_shimmer": _shimmer, "lm_crystal": _crystal, "lm_cluster": _cluster,
    "lm_hum": _call, "lm_through": _through, "lm_arrive": _arrive, "lm_paper": _paper,
    "lm_wings": _wings, "lm_scurry": _scurry, "lm_plink": _plink, "lm_grit": _grit,
    "lm_sigh": _sigh, "lm_slab": _slab, "lm_toll": _toll, "lm_beam": _beam, "lm_cask": _cask, "lm_owl": _owl, "lm_frog": _frog, "lm_rustle": _rustle,
    "lm_gurgle": _gurgle, "lm_chain": _chain, "lm_groan": _groan, "lm_pebble": _pebble}
SOON = ("lm_light", "lm_step_stone", "lm_bump", "lm_bail", "lm_hum", "lm_shimmer", "lm_crystal")          # heard within moments: made before the game opens

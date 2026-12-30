"""Ember Depths' sounds, made in code.

- **An air for each realm** (``BEDS``), a seamless loop that fades over to the next as you go down: a draught in the
  Undercroft, soot and iron in the Hollow, water in the Sunken Halls, and in the Ember Deep the fire under the rock. Now and
  then something is heard over it (``FAR``).
- **The lantern**: its flame, close by, which gutters when the oil runs low; and when it is out, what comes instead.
- **Underfoot**: a step for every kind of floor (``STEPS``), and over it whatever you wear (``WORN``).
- **Everybody has a voice** (``VOICES``), and feet of their own (``FEET``). A blow is what you strike with (``BLADES``) and what
  you strike (``FLESH``).
- **Signs that something is coming**: an axe going up, a head going down, a fuse. They are the loudest things after a blow.

The music is in C minor, so everything with a pitch is tuned to that key. Loops never click where they repeat (see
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
C2 = 65.406
C3, C4, C5, C6 = C2 * 2, C2 * 4, C2 * 8, C2 * 16
EB, F, G, AB, BB = 1.1892, 1.3348, 1.4983, 1.5874, 1.7818            # over a C


# ---------------------------------------------------------------------------- the realms
def undercroft(rate: int) -> np.ndarray:
    """Pale halls that were meant to last, and a draught that has all of them to itself."""
    s = Loop(rate, 12.0, 201)
    s.add(s.noise(90, 760, 1.0) * s.swell(1, 0.5) * s.swell(3, 0.2), 1.0, 83)
    s.add(s.noise(45, 170, 0.8) * s.swell(2, 0.4), 0.45, 97)
    for hz, times, level, pan in ((C4 * G, 2, 0.22, -0.4), (C5, 1, 0.16, 0.45)):                       # it whistles round a corner
        s.add(s.noise(hz * 0.97, hz * 1.03, 0.0) * s.swell(times, 0.96, 2.6) * s.swell(7, 0.3), level, 47, pan)
    s.add(s.tone(C2, 0.3, 2) * s.swell(1, 0.6), 0.14, 29)
    return s.done()


def hollow(rate: int) -> np.ndarray:
    """Brick that has been hot for a hundred years, chains that hang very nearly still, and somebody's slow drum."""
    s = Loop(rate, 12.0, 202)
    s.add(s.noise(60, 420, 1.0) * s.swell(2, 0.5), 1.0, 71)
    s.add(s.noise(300, 1500, 0.9) * s.swell(1, 0.7) * s.swell(5, 0.3), 0.22, 53, 0.2)
    for hz, times, level in ((C2, 1, 0.24), (C2 * EB, 2, 0.13), (C2 * G, 3, 0.12)):
        s.add((s.tone(hz) + 0.7 * s.tone(hz + 0.25)) * s.swell(times, 0.6), level, 61)
    beat = np.zeros(s.n)
    for k in (0.0, 0.055, 0.5, 0.555):                                                                  # two and two
        d = (s.t - k) % 1.0 * s.seconds
        beat += np.exp(-d / 0.16) * np.minimum(1.0, d / 0.012)
    s.add(s.tone(47.0) * beat, 0.42, 89)
    for hz, count, pan in ((1244.5, 4, -0.55), (1661.2, 3, 0.5)):                                       # a link turns over
        s.add(s.tone(hz) * s.specks(count, 0.12, 0.3, 0.8), 0.05, 31, pan)
    return s.done()


def sunken(rate: int) -> np.ndarray:
    """A hand of black water over all the floors, and it is never quite still."""
    s = Loop(rate, 12.0, 203)
    s.add(s.noise(80, 560, 1.0) * s.swell(2, 0.4), 0.7, 79)
    lap = s.swell(5, 0.9, 2.2) * s.swell(2, 0.5)
    s.add(s.noise(260, 1700, 0.8) * lap, 0.6, 53)
    s.add(s.noise(900, 3400, 0.7) * np.roll(lap, int(0.3 * rate)) ** 2, 0.2, 37, -0.3)
    s.add(s.noise(700, 2800, 0.5) * sum(s.swell(k, 0.8, 2.0) for k in (19, 31, 43)) / 3, 0.12, 41, 0.55)   # one of the spouts still runs
    for hz, count, pan in ((C6, 4, -0.6), (C6 * EB, 3, 0.6), (C5 * G, 4, 0.2), (C6 * G, 2, -0.2)):
        s.add(s.tone(hz) * s.specks(count, 0.4, 0.9, 0.5), 0.10, 23, pan)
    return s.done()


def ember(rate: int) -> np.ndarray:
    """Rock with a fire under it. It ticks, as anything does that is hot on one side."""
    s = Loop(rate, 12.0, 204)
    breath = s.swell(2, 0.7, 1.4)
    s.add(s.noise(36, 190, 0.8) * breath, 1.0, 97)
    s.add(s.noise(160, 900, 1.0) * np.roll(breath, int(1.1 * rate)) * s.swell(9, 0.3), 0.4, 67)
    s.add(s.noise(1500, 6500, 0.3) * s.specks(42, 0.004, 0.02, 2.2), 0.42, 13, -0.15)
    for hz, times, level in ((C2 * 0.75, 1, 0.34), (C2, 2, 0.2), (C2 * AB, 1, 0.12)):
        s.add((s.tone(hz) + 0.7 * s.tone(hz + 0.25)) * s.swell(times, 0.6), level, 59)
    for hz, count, pan in ((622.3, 5, -0.5), (830.6, 4, 0.45), (466.2, 4, 0.05)):                       # and rings
        s.add(s.tone(hz) * s.specks(count, 0.05, 0.16, 0.7), 0.09, 19, pan)
    return s.done()


BEDS = {"undercroft": undercroft, "hollow": hollow, "sunken": sunken, "ember": ember}
BED_LEVEL = {"undercroft": 0.24, "hollow": 0.24, "sunken": 0.27, "ember": 0.27}
# heard now and then: what, how loud, and the least and most seconds between
FAR = {"undercroft": ((("ed_drip", 0.3), ("ed_slab", 0.26), ("ed_sigh", 0.24)), 7.0, 15.0),
       "hollow": ((("ed_chain", 0.26), ("ed_door", 0.24), ("ed_moan", 0.2)), 7.0, 15.0),
       "sunken": ((("ed_drip", 0.36), ("ed_gulp", 0.26), ("ed_frog", 0.2)), 6.0, 13.0),
       "ember": ((("ed_crack", 0.3), ("ed_groan", 0.32), ("ed_hiss", 0.22)), 6.0, 13.0)}
STEPS = {"undercroft": "ed_step_stone", "hollow": "ed_step_clay", "sunken": "ed_step_water", "ember": "ed_step_rock"}
WORN = (None, None, "ed_leather", "ed_mail", "ed_plate", "ed_plate")                                    # over each step, by armour


# ---------------------------------------------------------------------------- what goes on and on
def burn(rate: int) -> np.ndarray:
    """A small flame behind glass."""
    s = Loop(rate, 5.0, 211)
    s.add(s.noise(130, 800, 0.9) * s.swell(11, 0.4) * s.swell(4, 0.3), 1.0, 17)
    s.add(s.noise(1800, 6200, 0.4) * s.swell(7, 0.4), 0.16, 11)
    s.add(s.noise(1200, 7000, 0.2) * s.specks(16, 0.004, 0.016, 2.0), 0.35, 7)
    return s.done()


def gutter(rate: int) -> np.ndarray:
    """The same one with next to nothing to burn."""
    s = Loop(rate, 4.0, 212)
    flap = np.clip(s.swell(29, 1.0) * s.swell(9, 0.7) * s.swell(5, 0.6) * 1.6, 0, 1)
    s.add(s.noise(110, 1000, 0.7) * flap, 1.0, 17)
    s.add(s.noise(900, 7500, 0.2) * s.specks(46, 0.006, 0.03, 1.3), 0.9, 9)
    s.add(s.noise(300, 1600, 0.6) * s.specks(8, 0.05, 0.12, 0.6), 0.7, 13)
    return s.done()


def dark(rate: int) -> np.ndarray:
    """No flame at all. Something has come as close as it likes, and breathes in when you do."""
    s = Loop(rate, 8.0, 213)
    breath = s.swell(3, 1.0, 1.7)
    s.add(s.noise(220, 1500, 0.8) * breath, 0.7, 67)
    s.add(s.noise(1200, 4200, 0.6) * np.roll(breath, int(0.5 * rate)) ** 2, 0.2, 43)
    for hz, level in ((C2 * 0.75, 0.5), (C2 * 0.7937, 0.36), (C2 * 1.5, 0.2), (C2 * AB, 0.16)):         # a half step apart
        s.add(s.tone(hz) * s.swell(2, 0.5), level, 59)
    return s.done()


def fuse(rate: int) -> np.ndarray:
    """A cord burning down."""
    s = Loop(rate, 3.0, 214)
    s.add(s.noise(2600, 9000, 0.3) * s.swell(17, 0.4) * s.swell(5, 0.3), 1.0, 13)
    s.add(s.noise(900, 7000, 0.2) * s.specks(60, 0.003, 0.012, 1.4), 1.0, 7)
    s.add(s.noise(300, 900, 0.6) * s.swell(9, 0.5), 0.3, 19)
    return s.done()


def warden(rate: int) -> np.ndarray:
    """The fire inside a helmet, and a great deal of iron being breathed in."""
    s = Loop(rate, 6.0, 215)
    breath = s.swell(2, 0.9, 1.6)
    s.add(s.noise(70, 520, 0.9) * breath, 1.0, 61)
    s.add(s.noise(380, 1400, 0.7) * np.roll(breath, int(0.35 * rate)) ** 2, 0.5, 43)
    s.add(sum(s.tone(C2 * k, 0.6, 3) / k for k in (1, 2, 3, 4, 5)) * breath, 0.34, 53)
    for hz, count, pan in ((831.0, 5, -0.4), (1108.0, 4, 0.4)):
        s.add(s.tone(hz) * s.specks(count, 0.04, 0.12, 0.7), 0.12, 23, pan)
    return s.done()


def eater(rate: int) -> np.ndarray:
    """A furnace with teeth. What it has swallowed is still alight, and knocks about in there."""
    s = Loop(rate, 8.0, 216)
    breath = s.swell(2, 0.8, 1.3)
    s.add(s.noise(34, 240, 0.8) * breath, 1.0, 97)
    s.add(s.noise(200, 1300, 0.9) * np.roll(breath, int(0.6 * rate)) ** 2 * s.swell(23, 0.4), 0.45, 67)
    s.add((s.tone(C2 * 0.5) + 0.8 * s.tone(C2 * 0.5297) + 0.5 * s.tone(C2 * 0.75)) * s.swell(4, 0.4), 0.5, 71)
    for hz, count, pan in ((1864.0, 5, -0.5), (2217.0, 4, 0.5), (1568.0, 4, 0.0)):                      # lanterns
        s.add(s.tone(hz) * s.specks(count, 0.05, 0.14, 0.7), 0.09, 29, pan)
    return s.done()


HELD = {"ed_burn": burn, "ed_gutter": gutter, "ed_dark": dark, "ed_fuse": fuse, "ed_warden": warden, "ed_eater": eater}
FLAME, DARK, FUSE, LOOM = 0.12, 0.34, 0.26, 0.42                  # how loud each is at its loudest


def loops() -> dict:
    """Every loop, by key: what ``Audio.loop`` and ``Audio.prepare_loops`` need. At most six play at once: two realms fading over
    one another, the flame between burning and guttering (or guttering and the dark), a fuse, and one boss."""
    return {**{air(key): make for key, make in BEDS.items()}, **HELD}


def air(realm: str) -> str:
    """The key of a realm's bed."""
    return f"ed_air_{realm}"


# ---------------------------------------------------------------------------- parts
def _throat(s: Shot, hz0: float, hz1: float, sec: float, at: float = 0.0, gain: float = 1.0, mouth=(400, 900), rough: float = 0.0, rasp: float = 31.0, breath: float = 0.15, peak: float = 0.35) -> Shot:
    """A voice: a buzz that bends from one pitch to the other through a mouth that opens and closes again."""
    n = dsp.samples(sec, s.sr)
    k = np.linspace(0.0, 1.0, n)
    f = dsp.glide(hz0, hz1, n) * (1.0 + 0.012 * np.sin(TAU * 5.3 * dsp.tvec(n, s.sr)))
    wide = np.where(k < peak, k / peak, (1.0 - k) / (1.0 - peak))
    v = dsp.saw(f, n, s.sr) * (1.0 - rough + rough * np.sin(TAU * dsp.phase(dsp.glide(rasp, rasp * 0.7, n), n, s.sr)))
    v = dsp.bandpass(v, mouth[0] + (mouth[1] - mouth[0]) * wide, s.sr, 2.0) + 0.55 * dsp.bandpass(v, 2.4 * mouth[0] + 1.6 * (mouth[1] - mouth[0]) * wide, s.sr, 3.0)
    v = v + breath * dsp.bandpass(dsp.noise(n, s.rng), 1.5 * mouth[1], s.sr, 0.8) * 2.0
    return s.put(v * wide ** 0.6, at, gain * 2.0)


def _thud(s: Shot, hz: float, at: float = 0.0, gain: float = 1.0, sec: float = 0.12) -> Shot:
    return s.tone(s.bend(hz, hz * 0.45, sec), sec, at, gain, 0.001, sec * 0.8)


def _rattle(s: Shot, rng, count: int, lo: float, hi: float, a: float, b: float, gain: float, kind=dsp.GLASS, ring: float = 0.12) -> Shot:
    """Small hard things knocking together between ``a`` and ``b`` seconds."""
    for _ in range(count):
        s.knock(float(rng.uniform(lo, hi)), float(rng.uniform(a, b)), gain * float(rng.uniform(0.4, 1.0)), kind, ring, 0.14)
    return s


def _specks(s: Shot, rng, count: int, lo: float, hi: float, a: float, b: float, gain: float, sec: float = 0.006) -> Shot:
    for _ in range(count):
        s.click(float(rng.uniform(lo, hi)), float(rng.uniform(a, b)), gain * float(rng.uniform(0.3, 1.0)), sec)
    return s


def _steel(s: Shot, hz: float, at: float = 0.0, gain: float = 1.0, ring: float = 0.4, sec: float = 0.6) -> Shot:
    """A blade that rings: partials that have nothing to do with one another."""
    for k, g in ((1.0, 1.0), (1.504, 0.7), (2.237, 0.55), (3.171, 0.4), (4.43, 0.25)):
        s.tone(hz * k, sec, at, 0.3 * gain * g, 0.001, ring / k ** 0.5)
    return s


# ---------------------------------------------------------------------------- walking
def _step_stone(sr, rng, p):
    """A boot on a flagstone, in halls that answer."""
    s = Shot(sr, rng, 0.24)
    _thud(s, 160 * p, 0.0, 0.9, 0.07).click(1250 * p, 0.0, 0.7, 0.011).knock(410 * p, 0.001, 0.3, dsp.WOOD, 0.7)
    s.click(2300 * p, 0.05, 0.2, 0.012, 0.9).rush(1500 * p, 2600 * p, 0.07, 0.05, 0.13, 0.8, 0.3)
    return s.out, -28, 0.34


def _step_clay(sr, rng, p):
    """Brick, with soot on it that nobody sweeps."""
    s = Shot(sr, rng, 0.22)
    _thud(s, 178 * p, 0.0, 0.8, 0.06).click(880 * p, 0.0, 0.65, 0.012).knock(560 * p, 0.0, 0.25, dsp.WOOD, 0.5)
    s.rush(2100 * p, 3400 * p, 0.1, 0.03, 0.34, 0.7, 0.35)
    return s.out, -29, 0.24


def _step_water(sr, rng, p):
    """In up to the instep and out again."""
    s = Shot(sr, rng, 0.42)
    s.rush(700 * p, 1900 * p, 0.12, 0.0, 1.0, 0.7, 0.18)
    _thud(s, 200 * p, 0.0, 0.6, 0.08)
    for _ in range(4):
        hz = float(rng.uniform(520, 1400)) * p
        s.tone(s.bend(hz, hz * 1.5, 0.04), 0.04, float(rng.uniform(0.08, 0.3)), float(rng.uniform(0.1, 0.28)), 0.004, 0.03)
    s.rush(1500 * p, 800 * p, 0.18, 0.12, 0.3, 0.8, 0.3)
    return s.out, -28, 0.42


def _step_rock(sr, rng, p):
    """Black rock that gives a little, and cinders."""
    s = Shot(sr, rng, 0.28)
    _thud(s, 125 * p, 0.0, 1.0, 0.1).knock(262 * p, 0.0, 0.4, dsp.WOOD, 1.2)
    _specks(s, rng, 9, 1900 * p, 5200 * p, 0.0, 0.12, 0.6)
    return s.out, -28, 0.36


def _leather(sr, rng, p):
    """A coat that creaks where it bends."""
    s = Shot(sr, rng, 0.16)
    n = dsp.samples(0.11, sr)
    grain = 0.6 + 0.4 * np.sin(TAU * dsp.phase(dsp.glide(70, 120, n), n, sr))
    s.put(dsp.bandpass(dsp.saw(dsp.glide(310 * p, 420 * p, n), n, sr), 1100, sr, 1.3) * grain * np.sin(np.linspace(0, math.pi, n)), 0.02, 0.5)
    s.rush(900 * p, 1500 * p, 0.12, 0.0, 0.4, 0.7)
    return s.out, -37, 0.08


def _mail(sr, rng, p):
    """A shirt of rings, a moment after the step."""
    s = Shot(sr, rng, 0.24)
    _rattle(s, rng, 14, 2900 * p, 5600 * p, 0.02, 0.15, 0.5, dsp.BELL, 0.06)
    s.rush(3600 * p, 5200 * p, 0.13, 0.02, 0.3, 0.7)
    return s.out, -37, 0.12


def _plate(sr, rng, p):
    """Plates that were made for somebody larger."""
    s = Shot(sr, rng, 0.26)
    for hz, at, g in ((880, 0.02, 1.0), (1310, 0.05, 0.7), (1030, 0.1, 0.5)):
        s.knock(hz * p * float(rng.uniform(0.95, 1.05)), at, g, dsp.BELL, 0.08, 0.14)
    s.click(1700 * p, 0.02, 0.5, 0.01)
    return s.out, -36, 0.14


def _bump(sr, rng, p):
    """A shoulder against the wall, and the lantern swings."""
    s = Shot(sr, rng, 0.34)
    _thud(s, 125 * p, 0.0, 1.1).rush(500 * p, 280 * p, 0.12, 0.0, 0.7, 0.8, 0.1)
    for k in range(3):
        s.knock((1750 + 160 * k) * p, 0.03 + 0.055 * k, 0.2 - 0.05 * k, dsp.GLASS, 0.12, 0.12)
    return s.out, -28, 0.16


def _creak(sr, rng, p):
    """The lantern turns over on its crook."""
    s = Shot(sr, rng, 0.2)
    n = dsp.samples(0.14, sr)
    grain = 0.6 + 0.4 * np.sin(TAU * dsp.phase(dsp.glide(60, 95, n), n, sr))
    s.put(dsp.bandpass(dsp.saw(dsp.glide(1190 * p, 1400 * p, n, 1.3), n, sr), 2500, sr, 1.4) * grain * np.sin(np.linspace(0, math.pi, n)) ** 0.8, 0.0, 0.5)
    s.click(2400 * p, 0.13, 0.35, 0.006)
    return s.out, -38, 0.1


# ---------------------------------------------------------------------------- and the others' feet
def _patter(sr, rng, p):
    """Eight feet, or claws: more of them than you would like."""
    s = Shot(sr, rng, 0.26)
    at = 0.0
    while at < 0.2:
        s.click(float(rng.uniform(2300, 4200)) * p, at, float(rng.uniform(0.4, 1.0)), 0.005)
        at += float(rng.uniform(0.014, 0.034))
    return s.out, -34, 0.2


def _slap(sr, rng, p):
    """Jelly lets go of the floor, and takes hold of it again."""
    s = Shot(sr, rng, 0.26)
    s.rush(500 * p, 1500 * p, 0.09, 0.0, 0.8, 1.0, 0.7).tone(s.bend(190 * p, 330 * p, 0.08), 0.08, 0.0, 0.5, 0.01, 0.07)
    _thud(s, 210 * p, 0.12, 0.9, 0.09).rush(900 * p, 400 * p, 0.09, 0.12, 0.8, 0.9, 0.12)
    return s.out, -32, 0.18


def _stave(sr, rng, p):
    """A barrel on two short legs."""
    s = Shot(sr, rng, 0.3)
    s.knock(196 * p, 0.0, 1.0, dsp.WOOD, 1.0, 0.2).knock(233 * p, 0.12, 0.7, dsp.WOOD, 0.9, 0.16)
    s.rush(1500 * p, 2300 * p, 0.14, 0.04, 0.25, 0.7)                                                   # and what is in it
    return s.out, -32, 0.2


def _tread(sr, rng, p):
    """Something that weighs as much as the wall sets a foot down."""
    s = Shot(sr, rng, 0.7)
    _thud(s, 92 * p, 0.0, 2.0, 0.34).rush(300 * p, 120 * p, 0.2, 0.0, 1.2, 0.8, 0.06).click(620 * p, 0.0, 0.7, 0.02)
    _specks(s, rng, 7, 1400, 3600, 0.08, 0.5, 0.2)                                                      # and the dust comes down
    return s.out, -25, 0.36


def _robe(sr, rng, p):
    """Cloth over stone."""
    s = Shot(sr, rng, 0.3)
    s.rush(900 * p, 1700 * p, 0.26, 0.0, 0.8, 0.7).rush(2400 * p, 3400 * p, 0.16, 0.06, 0.3, 0.7)
    return s.out, -37, 0.2


# ---------------------------------------------------------------------------- blows
def _swing(sr, rng, p):
    """Short and quick."""
    s = Shot(sr, rng, 0.2)
    s.rush(900 * p, 3200 * p, 0.15, 0.0, 1.0, 1.1, 0.55)
    return s.out, -31, 0.08


def _swing_big(sr, rng, p):
    """Something that needs both your hands and a moment."""
    s = Shot(sr, rng, 0.3)
    s.rush(280 * p, 1300 * p, 0.24, 0.0, 1.4, 1.0, 0.5).rush(1200 * p, 2600 * p, 0.14, 0.07, 0.4, 0.9)
    return s.out, -29, 0.1


def _cut(sr, rng, p):
    """A blade goes in."""
    s = Shot(sr, rng, 0.34)
    s.click(3400 * p, 0.0, 1.2, 0.01).rush(4200 * p, 1500 * p, 0.09, 0.0, 1.0, 0.8, 0.08)
    _steel(s, 1568 * p, 0.0, 0.55, 0.22, 0.3)
    return s.out, -25, 0.16


def _chop(sr, rng, p):
    """An axe does not cut. It arrives."""
    s = Shot(sr, rng, 0.36)
    _thud(s, 190 * p, 0.0, 1.6).click(1500 * p, 0.0, 1.4, 0.014).knock(330 * p, 0.0, 0.8, dsp.WOOD, 0.8)
    _steel(s, 932 * p, 0.0, 0.4, 0.18, 0.26)
    return s.out, -24, 0.18


def _bash(sr, rng, p):
    """A mace, all of it."""
    s = Shot(sr, rng, 0.4)
    _thud(s, 140 * p, 0.0, 2.0, 0.16).click(760 * p, 0.0, 1.3, 0.02).rush(1200 * p, 260 * p, 0.12, 0.0, 1.0, 0.7, 0.06)
    _steel(s, 523 * p, 0.0, 0.5, 0.2, 0.3)
    return s.out, -23, 0.2


def _glass(sr, rng, p):
    """The Glass Blade sings whenever it is used."""
    s = Shot(sr, rng, 1.0)
    s.click(4600 * p, 0.0, 0.8, 0.006)
    for step, g in ((1.0, 0.8), (G, 0.5), (2.0 * EB, 0.4), (4.0, 0.2)):
        s.knock(C6 * step * p, 0.0, g, dsp.GLASS, 0.9, 0.9)
    return s.out, -26, 0.24


def _soft(sr, rng, p):
    """Into something wet."""
    s = Shot(sr, rng, 0.24)
    _thud(s, 230 * p, 0.0, 1.2).rush(1400 * p, 380 * p, 0.12, 0.0, 1.2, 0.8, 0.1).tone(s.bend(420 * p, 240 * p, 0.07), 0.07, 0.03, 0.4, 0.004, 0.06)
    return s.out, -27, 0.12


def _shell(sr, rng, p):
    """A shell cracks."""
    s = Shot(sr, rng, 0.24)
    s.knock(980 * p, 0.0, 1.0, dsp.WOOD, 0.4, 0.1).click(2600 * p, 0.0, 1.2, 0.008).click(3300 * p, 0.02, 0.7, 0.007)
    _specks(s, rng, 5, 2400, 5200, 0.02, 0.12, 0.5)
    return s.out, -27, 0.14


def _wood(sr, rng, p):
    """Boards, and something hollow behind them."""
    s = Shot(sr, rng, 0.34)
    s.knock(247 * p, 0.0, 1.3, dsp.WOOD, 1.1, 0.26).knock(392 * p, 0.0, 0.7, dsp.WOOD, 0.7).click(1500 * p, 0.0, 1.0, 0.012)
    _specks(s, rng, 4, 1600, 3600, 0.02, 0.12, 0.4)
    return s.out, -26, 0.16


def _mist(sr, rng, p):
    """There is nearly nothing there. It minds all the same."""
    s = Shot(sr, rng, 0.7)
    s.rush(2600 * p, 700 * p, 0.4, 0.0, 1.0, 1.4, 0.08)
    s.tone(s.bend(C5 * AB * p, C5 * EB * p, 0.5, 1.0, 0.4, 7.0), 0.5, 0.0, 0.4, 0.01, 0.4, ((1, 1.0), (2, 0.4), (3, 0.2)))
    return s.out, -29, 0.4


def _cloth(sr, rng, p):
    """Robes, and somebody thin inside them."""
    s = Shot(sr, rng, 0.24)
    _thud(s, 180 * p, 0.0, 1.0).rush(1100 * p, 500 * p, 0.14, 0.0, 1.1, 0.7, 0.1)
    return s.out, -28, 0.1


def _iron(sr, rng, p):
    """Red plate, as thick as your hand."""
    s = Shot(sr, rng, 0.9)
    _thud(s, 150 * p, 0.0, 1.0).click(2200 * p, 0.0, 1.2, 0.01)
    _steel(s, 415 * p, 0.0, 1.4, 0.6, 0.8)
    return s.out, -23, 0.32


def _maw(sr, rng, p):
    """Hide like slag, and it rings underneath."""
    s = Shot(sr, rng, 0.6)
    _thud(s, 110 * p, 0.0, 1.8, 0.2).rush(900 * p, 200 * p, 0.2, 0.0, 1.4, 0.7, 0.06)
    _rattle(s, rng, 6, 1500, 2400, 0.03, 0.3, 0.3)
    return s.out, -23, 0.3


def _crit(sr, rng, p):
    """Exactly there."""
    s = Shot(sr, rng, 0.8)
    _thud(s, 160 * p, 0.0, 1.8, 0.2).click(3000 * p, 0.0, 1.6, 0.012)
    _steel(s, 1046.5 * p, 0.0, 1.2, 0.5, 0.7)
    s.knock(C6 * G * p, 0.02, 0.4, dsp.GLASS, 0.5, 0.5)
    return s.out, -22, 0.26


def _sear(sr, rng, p):
    """Fire takes hold of somebody."""
    s = Shot(sr, rng, 0.5)
    s.rush(500 * p, 2400 * p, 0.4, 0.0, 1.6, 0.7, 0.12)
    _specks(s, rng, 12, 1800, 6000, 0.02, 0.4, 0.5)
    return s.out, -28, 0.14


def _hurt(sr, rng, p):
    """You. It knocks the breath out, and the lantern knocks against its crook."""
    s = Shot(sr, rng, 0.45)
    _thud(s, 170 * p, 0.0, 1.8, 0.14).rush(1000 * p, 320 * p, 0.14, 0.0, 1.2, 0.7, 0.08)
    _throat(s, 196 * p, 130 * p, 0.2, 0.03, 0.5, (420, 760), 0.1, breath=0.5, peak=0.2)
    _rattle(s, rng, 3, 1700, 2100, 0.06, 0.26, 0.24)
    return s.out, -23, 0.14


def _ring(sr, rng, p):
    """Your armour takes some of it."""
    s = Shot(sr, rng, 0.5)
    _steel(s, 698 * p, 0.0, 1.0, 0.3, 0.45)
    s.click(1900 * p, 0.0, 0.8, 0.01)
    return s.out, -29, 0.2


# ---------------------------------------------------------------------------- voices: what they say when they notice you
def _v_grunt(sr, rng, p):
    """A Gloomling. It has only just thought of it."""
    s = Shot(sr, rng, 0.55)
    _throat(s, 120 * p, 175 * p, 0.38, 0.0, 1.0, (260, 620), 0.5, 26)
    for k in range(3):
        s.tone(s.bend((260 + 70 * k) * p, (430 + 90 * k) * p, 0.06), 0.06, 0.05 + 0.1 * k, 0.4, 0.006, 0.05)
    return s.out, -27, 0.2


def _v_scuttler(sr, rng, p):
    """A Scuttler rubs two of its legs together."""
    s = Shot(sr, rng, 0.5)
    for k in range(16):
        s.click((2900 + 500 * math.sin(k * 0.9)) * p, 0.024 * k, 0.4 + 0.6 * math.sin(math.pi * (k + 1) / 17), 0.007, 3.0)
    s.tone(s.bend(1900 * p, 2700 * p, 0.16), 0.16, 0.3, 0.25, 0.01, 0.12, ((1, 1.0), (2, 0.4)))
    return s.out, -29, 0.18


def _v_bloat(sr, rng, p):
    """A Powder Keg pulls its hoops in."""
    s = Shot(sr, rng, 0.6)
    n = dsp.samples(0.4, sr)
    grain = np.maximum(0.0, np.sin(TAU * dsp.phase(dsp.glide(24, 60, n), n, sr))) ** 3
    s.put(dsp.bandpass(dsp.saw(dsp.glide(210 * p, 340 * p, n), n, sr), 780, sr, 1.5) * grain, 0.0, 1.4)
    s.knock(196 * p, 0.42, 0.8, dsp.WOOD, 1.0, 0.16)
    return s.out, -28, 0.2


def _v_mimic(sr, rng, p):
    """The lid of a chest goes up by itself, and there is a tongue in it."""
    s = Shot(sr, rng, 0.9)
    s.knock(220 * p, 0.0, 1.0, dsp.WOOD, 1.1, 0.24).click(1300 * p, 0.0, 1.0, 0.012)
    _throat(s, 82 * p, 150 * p, 0.62, 0.05, 1.4, (300, 1000), 0.7, 38, 0.3)
    s.click(2300 * p, 0.66, 1.3, 0.01).knock(620 * p, 0.66, 0.9, dsp.WOOD, 0.5, 0.12)                    # and it shuts, on nothing
    return s.out, -22, 0.24


def _v_caster(sr, rng, p):
    """A Glim Mage says a word, and its orb repeats it."""
    s = Shot(sr, rng, 0.9)
    _throat(s, 330 * p, 262 * p, 0.2, 0.0, 0.5, (700, 1500), 0.0, breath=0.4)
    for k, step in enumerate((1.0, EB, G)):
        s.knock(C5 * step * p, 0.12 + 0.07 * k, 0.7, dsp.GLASS, 0.6, 0.6)
    return s.out, -28, 0.3


def _v_brute(sr, rng, p):
    """A Moss Brute, from a long way down in the chest."""
    s = Shot(sr, rng, 0.9)
    _throat(s, 74 * p, 58 * p, 0.75, 0.0, 1.6, (180, 460), 0.6, 21, 0.3)
    s.rush(180 * p, 320 * p, 0.7, 0.0, 0.8, 0.8)
    return s.out, -24, 0.26


def _v_wraith(sr, rng, p):
    """A Pale Wraith breathes in."""
    s = Shot(sr, rng, 1.3)
    n = dsp.samples(1.2, sr)
    env = np.sin(np.linspace(0, math.pi, n)) ** 1.4
    f = C4 * G * p * (1.0 + 0.10 * np.sin(np.linspace(0, math.pi, n)) + 0.015 * np.sin(TAU * 5.1 * dsp.tvec(n, sr)))
    s.put(dsp.bandpass(dsp.noise(n, rng), f, sr, 12.0) * env, 0.0, 2.6).put(dsp.bandpass(dsp.noise(n, rng), f * 1.5, sr, 9.0) * env, 0.05, 1.3)
    return s.out, -28, 0.6


def _v_summoner(sr, rng, p):
    """A Hollow Caller: three notes, always the same, and something always answers."""
    s = Shot(sr, rng, 1.0)
    for k, (step, sec) in enumerate(((1.0, 0.24), (EB, 0.24), (0.944, 0.44))):
        _throat(s, C3 * step * p, C3 * step * p, sec, 0.22 * k, 0.8, (380, 700), 0.0, breath=0.2, peak=0.3)
        _throat(s, C3 * step * G * p, C3 * step * G * p, sec, 0.22 * k, 0.35, (500, 900), 0.0, breath=0.1, peak=0.3)
    return s.out, -27, 0.5


def _v_imp(sr, rng, p):
    """An Imp thinks this is all very funny."""
    s = Shot(sr, rng, 0.5)
    for k in range(4):
        hz = (620 + 70 * (k % 2)) * p * 0.94 ** k
        _throat(s, hz, hz * 0.72, 0.08, 0.09 * k, 0.8, (900, 2100), 0.0, breath=0.2, peak=0.25)
    return s.out, -29, 0.18


def _v_boss1(sr, rng, p):
    """The Warden of the Hollow: a horn, though it has none."""
    s = Shot(sr, rng, 2.0)
    for step, g in ((0.5, 1.0), (0.75, 0.6), (1.0, 0.5), (EB, 0.35)):
        hz = s.bend(C3 * step * 0.94 * p, C3 * step * p, 1.6, 2.2)
        s.tone(hz, 1.6, 0.0, 0.6 * g, 0.12, None, ((1, 1.0), (2, 0.8), (3, 0.6), (4, 0.4), (5, 0.3), (6, 0.2), (7, 0.12)))
    _throat(s, 62 * p, 48 * p, 1.5, 0.05, 1.2, (240, 640), 0.7, 27, 0.4)
    return s.out, -20, 0.5


def _v_boss2(sr, rng, p):
    """The Lantern Eater opens, and all the lanterns in it swing."""
    s = Shot(sr, rng, 2.4)
    _throat(s, 41 * p, 33 * p, 2.0, 0.0, 2.0, (140, 620), 0.6, 17, 0.5, 0.45)
    s.rush(140 * p, 900 * p, 1.9, 0.0, 1.8, 0.7, 0.5)
    s.tone(s.bend(C2 * 0.5 * p, C2 * 0.5297 * p, 1.8), 1.8, 0.1, 1.2, 0.3, None, ((1, 1.0), (2, 0.6), (3, 0.4)))
    _rattle(s, rng, 16, 1500, 2700, 0.3, 1.8, 0.3)
    return s.out, -20, 0.5


def _stir(sr, rng, p):
    """Somebody, out where there is no light."""
    s = Shot(sr, rng, 0.8)
    s.rush(260 * p, 520 * p, 0.6, 0.0, 1.0, 0.9, 0.4)
    _specks(s, rng, 4, 900, 2000, 0.2, 0.6, 0.4, 0.01)
    return s.dark(1400).out, -32, 0.6


def _snore(sr, rng, p):
    """Asleep. Leave it so."""
    s = Shot(sr, rng, 1.7)
    n = dsp.samples(0.75, sr)
    k = np.sin(np.linspace(0, math.pi, n))
    s.put(dsp.bandpass(dsp.noise(n, rng, "pink") * 2.0, 380 * p, sr, 1.4) * (0.5 + 0.5 * np.sin(TAU * 23 * dsp.tvec(n, sr))) * k, 0.0, 1.0)
    s.rush(700 * p, 420 * p, 0.7, 0.9, 0.45, 0.8, 0.3)
    return s.out, -36, 0.24


# ---------------------------------------------------------------------------- how they go
def _gone(sr, rng, p):
    """Somebody goes down, and there is dust."""
    s = Shot(sr, rng, 0.6)
    _thud(s, 140 * p, 0.05, 1.3, 0.16).rush(800 * p, 240 * p, 0.34, 0.0, 1.0, 0.8, 0.12)
    s.tone(s.bend(C4 * p, C3 * p, 0.34), 0.34, 0.0, 0.3, 0.005, 0.28, ((1, 1.0), (2, 0.4)))
    return s.out, -26, 0.26


def _warden_down(sr, rng, p):
    """Red plate comes down on brick, piece by piece, and the fire in it goes out."""
    s = Shot(sr, rng, 3.4)
    _throat(s, 74 * p, 36 * p, 1.5, 0.0, 1.6, (260, 620), 0.7, 29, 0.4, 0.2)
    for k in range(9):
        at = 0.5 + 0.17 * k + float(rng.uniform(0, 0.09))
        _steel(s, float(rng.uniform(320, 760)) * p, at, 1.0 - 0.07 * k, 0.4, 0.6)
        _thud(s, 120 * p, at, 1.2 - 0.1 * k)
    s.rush(1800 * p, 300 * p, 1.4, 1.5, 0.9, 0.6, 0.1).tone(C2 * p, 1.6, 1.3, 0.9, 0.02, 1.4, ((1, 1.0), (2, 0.5), (3, 0.25)))
    return s.out, -19, 0.5


def _eater_down(sr, rng, p):
    """It gives everything back: every flame it ever took."""
    s = Shot(sr, rng, 4.0)
    _throat(s, 52 * p, 24 * p, 1.4, 0.0, 1.8, (160, 700), 0.6, 19, 0.5, 0.2)
    _thud(s, 90 * p, 1.0, 3.0, 0.9).rush(4200 * p, 180 * p, 1.6, 1.0, 2.2, 0.5, 0.04)
    for k in range(22):                                                                                 # up the whole of C minor
        step = (1.0, EB, G, 2.0)[k % 4] * 2.0 ** (k // 8 % 3)
        s.knock(C4 * step * p, 1.1 + 0.07 * k, 0.34, dsp.GLASS, 0.8, 0.9)
    for step in (0.5, 0.75, 1.0, EB):
        s.tone(C3 * step * p, 2.4, 1.2, 0.4, 0.3, 2.2, ((1, 1.0), (2, 0.4), (3, 0.2)))
    return s.out, -18, 0.5


# ---------------------------------------------------------------------------- signs
def _rear(sr, rng, p):
    """A great weapon, or two fists, go up."""
    s = Shot(sr, rng, 0.7)
    s.rush(180 * p, 820 * p, 0.5, 0.0, 1.6, 0.9, 0.8)
    _steel(s, 554 * p, 0.42, 0.5, 0.2, 0.26)
    s.tone(s.bend(C3 * p, C3 * EB * p, 0.5), 0.5, 0.05, 0.6, 0.1, None, ((1, 1.0), (2, 0.6), (3, 0.4), (4, 0.2)))
    return s.out, -23, 0.24


def _horns(sr, rng, p):
    """A head goes down, and an iron foot scrapes the brick: once, and again."""
    s = Shot(sr, rng, 0.95)
    for at in (0.0, 0.34):
        s.rush(1500 * p, 520 * p, 0.24, at, 1.4, 0.8, 0.2)
        _specks(s, rng, 8, 2000, 5200, at, at + 0.2, 0.5)
    _throat(s, 98 * p, 70 * p, 0.8, 0.05, 1.3, (260, 720), 0.6, 33, 0.4, 0.7)
    return s.out, -21, 0.26


def _charge(sr, rng, p):
    """Five strides, each one nearer."""
    s = Shot(sr, rng, 0.6)
    for k in range(5):
        _thud(s, (100 + 6 * k) * p, 0.055 * k, 1.0 + 0.25 * k, 0.12)
    s.rush(220 * p, 900 * p, 0.42, 0.0, 1.8, 0.7, 0.75)
    return s.out, -21, 0.26


def _hiss_on(sr, rng, p):
    """A fuse takes."""
    s = Shot(sr, rng, 0.6)
    s.rush(2400 * p, 5600 * p, 0.5, 0.0, 1.4, 0.6, 0.12).click(3000 * p, 0.0, 1.0, 0.01)
    s.tone(s.bend(C5 * p, C6 * p, 0.45), 0.45, 0.05, 0.22, 0.05, None, ((1, 1.0), (2, 0.3)))
    return s.out, -23, 0.14


# ---------------------------------------------------------------------------- shots, blasts and spells
def _bolt(sr, rng, p):
    """A Glim Mage lets go of the light in its hands."""
    s = Shot(sr, rng, 0.5)
    s.tone(s.bend(C6 * G * p, C5 * p, 0.3, 0.6), 0.3, 0.0, 0.9, 0.002, 0.24, ((1, 1.0), (2, 0.4), (3, 0.3))).rush(3400 * p, 900 * p, 0.26, 0.0, 0.9, 0.8, 0.08)
    return s.out, -25, 0.24


def _bolt_hit(sr, rng, p):
    """And here it is."""
    s = Shot(sr, rng, 0.5)
    s.click(2600 * p, 0.0, 1.3, 0.012).rush(4200 * p, 700 * p, 0.2, 0.0, 1.4, 0.6, 0.06)
    for step in (1.0, EB, 2.0):
        s.knock(C5 * step * p, 0.0, 0.4, dsp.GLASS, 0.3, 0.35)
    return s.out, -25, 0.2


def _spit(sr, rng, p):
    """The Lantern Eater can spare one."""
    s = Shot(sr, rng, 0.7)
    _throat(s, 70 * p, 120 * p, 0.2, 0.0, 1.2, (300, 900), 0.4, 30, 0.5)
    s.rush(380 * p, 1700 * p, 0.5, 0.06, 2.0, 0.6, 0.2)
    return s.out, -22, 0.26


def _spit_hit(sr, rng, p):
    """A lantern breaks, and burns where it broke."""
    s = Shot(sr, rng, 0.8)
    _thud(s, 130 * p, 0.0, 1.6, 0.2).rush(2600 * p, 500 * p, 0.5, 0.0, 1.8, 0.6, 0.05)
    _rattle(s, rng, 8, 1900, 4200, 0.0, 0.25, 0.4)
    return s.out, -22, 0.24


def _blast(sr, rng, p):
    """A Powder Keg, all at once."""
    s = Shot(sr, rng, 2.0)
    _thud(s, 120 * p, 0.0, 4.0, 0.7).click(900 * p, 0.0, 2.4, 0.03).rush(5200 * p, 140 * p, 1.3, 0.0, 3.0, 0.5, 0.03)
    for _ in range(9):                                                                                  # staves
        s.knock(float(rng.uniform(260, 620)) * p, float(rng.uniform(0.15, 1.1)), 0.4, dsp.WOOD, 0.7, 0.16)
    return s.out, -17, 0.4


def _fire(sr, rng, p):
    """The scroll of Fire: a ring of it, outwards."""
    s = Shot(sr, rng, 1.8)
    s.rush(200 * p, 3400 * p, 0.5, 0.0, 2.6, 0.5, 0.35).rush(3000 * p, 240 * p, 1.2, 0.3, 2.0, 0.5, 0.1)
    _thud(s, 100 * p, 0.04, 2.4, 0.5)
    _specks(s, rng, 26, 1500, 6000, 0.2, 1.5, 0.5)
    return s.out, -18, 0.34


def _summon(sr, rng, p):
    """A hole opens in the air, a tritone wide."""
    s = Shot(sr, rng, 0.9)
    s.rush(400 * p, 1700 * p, 0.6, 0.0, 1.0, 0.9, 0.7)
    for step in (1.0, 1.4142, EB):
        s.tone(s.bend(C4 * step * 0.8 * p, C4 * step * p, 0.6), 0.6, 0.0, 0.35, 0.15, None, ((1, 1.0), (2, 0.5), (3, 0.3)))
    return s.out, -26, 0.4


def _drain(sr, rng, p):
    """The light goes out of the lantern, and into somebody else."""
    s = Shot(sr, rng, 1.0)
    s.rush(3200 * p, 260 * p, 0.8, 0.0, 1.8, 0.8, 0.6)
    s.tone(s.bend(C5 * p, C3 * p, 0.8, 0.8, 0.3, 9.0), 0.8, 0.0, 0.6, 0.03, None, ((1, 1.0), (2, 0.5), (3, 0.3)))
    return s.out, -23, 0.3


def _swallow(sr, rng, p):
    """The Lantern Eater takes a mouthful of your light."""
    s = Shot(sr, rng, 1.4)
    s.rush(2600 * p, 150 * p, 0.9, 0.0, 2.4, 0.7, 0.7)
    _throat(s, 44 * p, 70 * p, 0.7, 0.1, 1.4, (160, 700), 0.5, 20, 0.5, 0.8)
    _thud(s, 84 * p, 0.86, 2.6, 0.4)
    return s.out, -20, 0.34


# ---------------------------------------------------------------------------- the lantern
def _low(sr, rng, p):
    """The flame gulps: there is not much left."""
    s = Shot(sr, rng, 0.7)
    for at, g in ((0.0, 1.0), (0.17, 0.7), (0.4, 0.85)):
        s.rush(420 * p, 170 * p, 0.12, at, g * 1.4, 0.8, 0.15).click(2600 * p, at + 0.03, 0.25 * g, 0.012, 0.8)
    s.tone(C4 * p, 0.5, 0.06, 0.16, 0.05, 0.4, ((1, 1.0), (2, 0.2))).tone(C4 * EB * p, 0.45, 0.06, 0.12, 0.05, 0.36, ((1, 1.0),))
    return s.out, -25, 0.2


def _out(sr, rng, p):
    """And then there is none."""
    s = Shot(sr, rng, 2.2)
    for at, g in ((0.0, 1.0), (0.15, 0.7), (0.36, 0.55)):
        s.rush(480 * p, 150 * p, 0.14, at, g * 1.5, 0.8, 0.12)
    s.rush(5200 * p, 2600 * p, 0.6, 0.5, 0.4, 0.6, 0.06)
    for step, at in ((1.0, 0.7), (0.75, 0.7), (0.5297, 1.0)):
        s.tone(C3 * step * p, 1.2, at, 0.5, 0.15, 1.1, ((1, 1.0), (2, 0.4), (3, 0.16)))
    return s.out, -22, 0.4


def _bite(sr, rng, p):
    """The dark, on your beat."""
    s = Shot(sr, rng, 0.8)
    _thud(s, 70 * p, 0.0, 2.2, 0.3).rush(1700 * p, 300 * p, 0.3, 0.0, 1.0, 1.0, 0.1)
    s.tone(C3 * 0.5297 * p, 0.6, 0.0, 0.7, 0.02, 0.5, ((1, 1.0), (2, 0.6), (3, 0.4))).tone(C3 * 0.5 * p, 0.6, 0.0, 0.7, 0.02, 0.5, ((1, 1.0), (2, 0.6)))
    return s.out, -21, 0.4


def _oil(sr, rng, p):
    """A flask is emptied into the lantern, and it burns as it did."""
    s = Shot(sr, rng, 1.0)
    s.knock(1480 * p, 0.0, 0.4, dsp.GLASS, 0.2, 0.2)
    for k in range(5):
        hz = (260 + 40 * k) * p
        s.tone(s.bend(hz, hz * 1.55, 0.07), 0.07, 0.06 + 0.085 * k, 0.7 - 0.08 * k, 0.008, 0.05)
    s.rush(180 * p, 760 * p, 0.5, 0.42, 2.0, 0.8, 0.25).tone(s.bend(C3 * p, C4 * p, 0.4), 0.4, 0.42, 0.4, 0.03, 0.35)
    return s.out, -23, 0.16


# ---------------------------------------------------------------------------- finds
def _gold(sr, rng, p):
    """Old coins, a handful."""
    s = Shot(sr, rng, 0.6)
    _rattle(s, rng, 11, 2600 * p, 5200 * p, 0.0, 0.26, 0.8, dsp.BELL, 0.14)
    s.knock(C6 * p, 0.05, 0.6, dsp.GLASS, 0.4, 0.45).knock(C6 * EB * p, 0.12, 0.5, dsp.GLASS, 0.4, 0.45)
    return s.out, -26, 0.14


def _bottle(sr, rng, p):
    """A bottle with something in it goes into the pack."""
    s = Shot(sr, rng, 0.5)
    s.knock(1245 * p, 0.0, 0.9, dsp.GLASS, 0.3, 0.3).knock(1568 * p, 0.07, 0.5, dsp.GLASS, 0.3, 0.3)
    s.tone(s.bend(420 * p, 700 * p, 0.07), 0.07, 0.12, 0.4, 0.008, 0.05).rush(700 * p, 1300 * p, 0.16, 0.14, 0.5, 0.7)
    return s.out, -28, 0.1


def _scroll(sr, rng, p):
    """Old paper, rolled."""
    s = Shot(sr, rng, 0.36)
    for at, hz0, hz1, g in ((0.0, 1700, 3600, 0.9), (0.1, 2500, 1500, 0.6), (0.18, 2000, 3900, 0.7)):
        s.rush(hz0 * p, hz1 * p, 0.1, at, g, 0.7, 0.4)
    _specks(s, rng, 9, 1800, 5000, 0.0, 0.28, 0.4, 0.005)
    return s.out, -29, 0.06


def _take_steel(sr, rng, p):
    """A better one."""
    s = Shot(sr, rng, 0.9)
    s.rush(1700 * p, 4600 * p, 0.24, 0.0, 0.8, 1.0, 0.8)
    _steel(s, 1046.5 * p, 0.18, 1.0, 0.5, 0.6)
    return s.out, -25, 0.18


def _take_armour(sr, rng, p):
    """Buckles, one after another."""
    s = Shot(sr, rng, 0.8)
    s.rush(500 * p, 1200 * p, 0.3, 0.0, 1.0, 0.7)
    for k in range(3):
        s.click(2100 * p, 0.26 + 0.13 * k, 1.0, 0.008).knock((880 + 90 * k) * p, 0.26 + 0.13 * k, 0.6, dsp.BELL, 0.08, 0.14)
    return s.out, -26, 0.12


def _chest(sr, rng, p):
    """A lock that has waited a long time, and a lid."""
    s = Shot(sr, rng, 1.4)
    s.click(1500 * p, 0.0, 1.2, 0.012).knock(740 * p, 0.0, 0.7, dsp.BELL, 0.1, 0.14)
    n = dsp.samples(0.45, sr)
    grain = np.maximum(0.0, np.sin(TAU * dsp.phase(dsp.glide(18, 44, n), n, sr))) ** 3
    s.put(dsp.bandpass(dsp.saw(dsp.glide(290 * p, 470 * p, n), n, sr), 950, sr, 1.5) * grain, 0.1, 1.2)
    for k, step in enumerate((1.0, EB, G, 2.0)):
        s.knock(C5 * step * p, 0.52 + 0.07 * k, 0.5, dsp.GLASS, 0.7, 0.7)
    return s.out, -24, 0.24


def _drop(sr, rng, p):
    """You put something down."""
    s = Shot(sr, rng, 0.3)
    _thud(s, 170 * p, 0.0, 0.8, 0.08).knock(480 * p, 0.0, 0.6, dsp.WOOD, 0.6, 0.12).rush(900 * p, 500 * p, 0.12, 0.0, 0.5, 0.7, 0.1)
    return s.out, -30, 0.14


# ---------------------------------------------------------------------------- potions and scrolls
def _drink(sr, rng, p):
    """A cork, three swallows, and too late to ask."""
    s = Shot(sr, rng, 0.8)
    s.tone(s.bend(380 * p, 760 * p, 0.03), 0.03, 0.0, 0.9, 0.001, 0.025).click(1300 * p, 0.0, 0.6, 0.008)
    for k in range(3):
        s.tone(s.bend((190 + 26 * k) * p, (320 + 34 * k) * p, 0.08), 0.08, 0.14 + 0.15 * k, 1.0, 0.01, 0.07).rush(500 * p, 900 * p, 0.07, 0.14 + 0.15 * k, 0.4, 0.8)
    return s.out, -25, 0.1


def _chord(s: Shot, steps, gap: float, hz: float, at: float, gain: float, kind=dsp.GLASS, ring: float = 0.8, sec: float = 0.9) -> Shot:
    for k, step in enumerate(steps):
        s.knock(hz * step, at + gap * k, gain, kind, ring, sec)
    return s


def _heal(sr, rng, p):
    """It was the right one."""
    s = Shot(sr, rng, 1.3)
    _chord(s, (1.0, EB, G, 2.0, 2.0 * EB), 0.06, C5 * p, 0.0, 0.6)
    for step in (1.0, G):
        s.tone(C4 * step * p, 1.0, 0.05, 0.22, 0.2, 0.8, ((1, 1.0), (2, 0.3)))
    return s.out, -25, 0.3


def _might(sr, rng, p):
    """Vigour, or strength: something in your arm that was not there."""
    s = Shot(sr, rng, 1.2)
    _thud(s, 98 * p, 0.0, 1.6, 0.3)
    for k, step in enumerate((0.5, 0.75, 1.0)):
        s.tone(C4 * step * p, 0.9 - 0.1 * k, 0.1 * k, 0.5, 0.04, 0.8, ((1, 1.0), (2, 0.7), (3, 0.5), (4, 0.3), (5, 0.2)))
    return s.out, -24, 0.3


def _clarity(sr, rng, p):
    """For a while you hear all of them."""
    s = Shot(sr, rng, 1.9)
    for step, at, g in ((2.0, 0.0, 0.5), (3.0, 0.14, 0.36), (2.0 * EB, 0.3, 0.32), (4.0, 0.5, 0.2)):
        s.tone(s.bend(C5 * step * p, C5 * step * p, 1.2, 1.0, 0.05, 6.0), 1.2, at, g, 0.16, 1.0)
    return s.out, -29, 0.6


def _poison(sr, rng, p):
    """It was not."""
    s = Shot(sr, rng, 1.0)
    for k, step in enumerate((1.0, 0.944, 0.8909, 0.8409)):
        s.tone(s.bend(C4 * step * p, C4 * step * 0.93 * p, 0.3, 1.0, 0.6, 8.0), 0.3, 0.14 * k, 0.7, 0.01, 0.26, ((1, 1.0), (2, 0.6), (3, 0.5), (5, 0.2)))
    for _ in range(8):
        hz = float(rng.uniform(240, 600)) * p
        s.tone(s.bend(hz, hz * 1.6, 0.05), 0.05, float(rng.uniform(0.0, 0.8)), 0.3, 0.004, 0.04)
    return s.out, -26, 0.2


def _murk(sr, rng, p):
    """The light draws in."""
    s = Shot(sr, rng, 1.4)
    s.rush(2400 * p, 140 * p, 1.2, 0.0, 1.8, 0.8, 0.2)
    s.tone(s.bend(C4 * p, C3 * 0.944 * p, 1.1), 1.1, 0.0, 0.6, 0.05, None, ((1, 1.0), (2, 0.5), (3, 0.25)))
    return s.dark(2200).out, -24, 0.4


def _sick(sr, rng, p):
    """Still in there."""
    s = Shot(sr, rng, 0.4)
    for k in range(3):
        hz = (210 + 60 * k) * p
        s.tone(s.bend(hz, hz * 1.5, 0.07), 0.07, 0.07 * k, 0.8, 0.008, 0.06)
    return s.out, -30, 0.12


def _blink(sr, rng, p):
    """You are not there any more, and then you are here."""
    s = Shot(sr, rng, 1.2)
    s.rush(400 * p, 5200 * p, 0.34, 0.0, 1.6, 0.8, 0.9).rush(5200 * p, 300 * p, 0.6, 0.36, 1.4, 0.7, 0.05)
    s.tone(s.bend(C4 * p, C6 * p, 0.34), 0.34, 0.0, 0.35, 0.05, None, ((1, 1.0), (2, 0.3)))
    _thud(s, 130 * p, 0.36, 1.4, 0.2)
    _chord(s, (1.0, G, 2.0), 0.0, C5 * p, 0.38, 0.4)
    return s.out, -23, 0.4


def _map(sr, rng, p):
    """Lines run away from you along every wall there is."""
    s = Shot(sr, rng, 1.8)
    _chord(s, (1.0, F, G, BB, 2.0, 2.0 * F, 2.0 * G, 2.0 * BB, 4.0), 0.07, C5 * p, 0.0, 0.5, ring=0.7)
    s.rush(1300 * p, 5200 * p, 1.0, 0.0, 0.6, 0.7, 0.7)
    return s.out, -26, 0.4


# ---------------------------------------------------------------------------- ways in and out
def _down(sr, rng, p):
    """Down the steps: six of them, each a little further off than the last."""
    s = Shot(sr, rng, 1.5)
    for k in range(6):
        g = 1.0 - 0.13 * k
        _thud(s, (160 - 9 * k) * p, 0.15 * k, g, 0.07).click((1200 - 120 * k) * p, 0.15 * k, 0.6 * g, 0.011)
    s.rush(700 * p, 160 * p, 1.2, 0.1, 0.9, 0.8, 0.4)
    return s.out, -25, 0.6


def _arrive(sr, rng, p):
    """A new floor: the flame has a look at it."""
    s = Shot(sr, rng, 1.6)
    s.rush(180 * p, 620 * p, 0.7, 0.0, 1.8, 0.8, 0.3)
    for step, at in ((0.5, 0.05), (0.75, 0.12), (1.0, 0.2)):
        s.tone(C4 * step * p, 1.2, at, 0.32, 0.2, 1.0, ((1, 1.0), (2, 0.4), (3, 0.2)))
    return s.out, -27, 0.4


def _warn(sr, rng, p):
    """Something waits on the floor below. The steps know."""
    s = Shot(sr, rng, 2.4)
    for step, at in ((0.5, 0.0), (0.5297, 0.7), (0.5, 1.0)):
        s.tone(C3 * step * p, 1.4, at, 1.0, 0.1, 1.3, ((1, 1.0), (2, 0.7), (3, 0.5), (4, 0.3), (5, 0.2)))
    s.rush(90 * p, 240 * p, 2.0, 0.0, 1.4, 0.8, 0.5)
    return s.out, -22, 0.5


def _won(sr, rng, p):
    """Air. It smells of grass, and there are birds in it."""
    s = Shot(sr, rng, 3.6)
    s.rush(300 * p, 1500 * p, 3.4, 0.0, 1.6, 0.6, 0.45)
    for k, step in enumerate((0.5, 0.75, 1.0, 1.2599, 1.5, 2.0)):                                       # the only C major down here
        s.tone(C4 * step * p, 2.8, 0.1 + 0.08 * k, 0.26, 0.4, 2.4, ((1, 1.0), (2, 0.4), (3, 0.2)))
    for k in range(7):
        hz, at = float(rng.uniform(2700, 4100)), 0.9 + 0.32 * k + float(rng.uniform(0, 0.12))
        s.tone(s.bend(hz, hz * float(rng.uniform(1.1, 1.35)), 0.07), 0.07, at, 0.14, 0.01, 0.06).tone(s.bend(hz * 1.2, hz * 0.95, 0.09), 0.09, at + 0.1, 0.12, 0.01, 0.08)
    return s.out, -20, 0.3


def _best(sr, rng, p):
    """Nobody has got this far. The flame leaps, and its glass rings."""
    s = Shot(sr, rng, 2.2)
    s.rush(260 * p, 1300 * p, 0.6, 0.0, 1.0, 0.7, 0.2)
    for step, at in ((1.0, 0.04), (EB, 0.13), (G, 0.22), (2.0, 0.31), (2 * G, 0.42)):
        s.knock(C5 * step * p, at, 0.7, dsp.GLASS, 0.8, 0.9)
        s.tone(C4 * step * p, 1.1, at, 0.22, 0.06, 1.0, ((1, 1.0), (2, 0.4), (3, 0.2)))
    return s.out, -22, 0.4


def _dead(sr, rng, p):
    """You go down. The lantern goes down a moment later, and rolls."""
    s = Shot(sr, rng, 3.0)
    _thud(s, 120 * p, 0.12, 2.4, 0.3).rush(900 * p, 260 * p, 0.3, 0.1, 1.2, 0.7, 0.1)
    at, gap, g = 0.42, 0.16, 1.0
    while at < 1.5:
        s.knock(float(rng.uniform(1350, 1600)) * p, at, 0.5 * g, dsp.BELL, 0.16, 0.2).knock(float(rng.uniform(2300, 2700)) * p, at, 0.3 * g, dsp.GLASS, 0.12, 0.16)
        at, gap, g = at + gap, gap * 0.86, g * 0.8
        if gap < 0.03:
            break
    s.rush(5000 * p, 1800 * p, 0.8, 1.3, 0.5, 0.6, 0.06)
    for step, when in ((1.0, 1.1), (EB, 1.1), (0.75, 1.5), (0.5, 1.5)):
        s.tone(C3 * step * p, 1.4, when, 0.5, 0.14, 1.3, ((1, 1.0), (2, 0.4), (3, 0.16)))
    return s.out, -20, 0.4


# ---------------------------------------------------------------------------- what else is down here
def _drip(sr, rng, p):
    """A drop, somewhere, into something."""
    s = Shot(sr, rng, 0.9)
    s.click(2600 * p, 0.0, 0.2, 0.004)
    s.tone(s.bend(C5 * G * p, C6 * p, 0.09, 0.7), 0.09, 0.004, 1.0, 0.002, 0.08).tone(C6 * p, 0.6, 0.05, 0.2, 0.01, 0.4)
    return s.out, -30, 0.8


def _slab(sr, rng, p):
    """Stone moves on stone, a hall or two away."""
    s = Shot(sr, rng, 1.8)
    n = dsp.samples(1.4, sr)
    grain = 0.4 + 0.6 * np.maximum(0.0, np.sin(TAU * dsp.phase(dsp.glide(26, 13, n), n, sr)))
    s.put(dsp.bandpass(dsp.noise(n, rng, "pink") * 2.5, dsp.glide(340 * p, 220 * p, n), sr, 0.9) * grain * np.sin(np.linspace(0, math.pi, n)) ** 0.7, 0.0, 1.4)
    _thud(s, 84 * p, 1.36, 1.8, 0.3)
    return s.dark(1500).out, -29, 0.7


def _sigh(sr, rng, p):
    """The draught finds the crack again."""
    s = Shot(sr, rng, 2.4)
    n = dsp.samples(2.3, sr)
    f = C4 * G * p * (1.0 + 0.09 * np.sin(np.linspace(0, math.pi, n)) + 0.012 * np.sin(TAU * 3.1 * dsp.tvec(n, sr)))
    env = np.sin(np.linspace(0, math.pi, n)) ** 1.6
    s.put(dsp.bandpass(dsp.noise(n, rng), f, sr, 14.0) * env, 0.0, 3.0).put(dsp.bandpass(dsp.noise(n, rng, "pink"), f * 0.5, sr, 1.0) * env, 0.0, 0.8)
    return s.out, -30, 0.7


def _chain(sr, rng, p):
    """A chain swings, and nobody has touched it."""
    s = Shot(sr, rng, 1.8)
    for k in range(5):
        _rattle(s, rng, 4, 1300 * p, 2700 * p, 0.3 * k, 0.3 * k + 0.12, 0.9 - 0.14 * k, dsp.BELL, 0.1)
    return s.out, -31, 0.5


def _door(sr, rng, p):
    """A door with a great deal of iron on it is shut, below."""
    s = Shot(sr, rng, 1.8)
    n = dsp.samples(0.8, sr)
    grain = np.maximum(0.0, np.sin(TAU * dsp.phase(dsp.glide(16, 30, n), n, sr))) ** 3
    s.put(dsp.bandpass(dsp.saw(dsp.glide(170 * p, 240 * p, n), n, sr), 620, sr, 1.5) * grain * np.linspace(0.3, 1.0, n), 0.0, 0.9)
    _thud(s, 96 * p, 0.86, 2.6, 0.4)
    _steel(s, 240 * p, 0.86, 0.7, 0.7, 0.8)
    return s.dark(1700).out, -28, 0.8


def _moan(sr, rng, p):
    """There were others here."""
    s = Shot(sr, rng, 2.0)
    _throat(s, 131 * p, 98 * p, 1.7, 0.0, 1.0, (320, 560), 0.0, breath=0.6, peak=0.4)
    return s.dark(1100).out, -32, 0.9


def _gulp(sr, rng, p):
    """A drain takes what it can get."""
    s = Shot(sr, rng, 1.4)
    for _ in range(9):
        hz, at = float(rng.uniform(140, 330)) * p, float(rng.uniform(0.0, 1.1))
        s.tone(s.bend(hz, hz * 1.7, 0.1), 0.1, at, float(rng.uniform(0.4, 1.0)), 0.012, 0.08)
    s.rush(260 * p, 620 * p, 1.2, 0.0, 0.8, 0.8)
    return s.out, -30, 0.5


def _frog(sr, rng, p):
    """It likes it here."""
    s = Shot(sr, rng, 0.7)
    for at in (0.0, 0.3):
        _throat(s, 150 * p, 205 * p, 0.2, at, 1.0, (500, 1250), 0.9, 48, 0.05, 0.6)
    return s.out, -33, 0.5


def _crack(sr, rng, p):
    """The crust splits a hand further."""
    s = Shot(sr, rng, 1.2)
    s.click(1700 * p, 0.0, 2.0, 0.014).knock(180 * p, 0.0, 1.2, dsp.WOOD, 1.2, 0.3).rush(2400 * p, 700 * p, 0.3, 0.0, 0.8, 0.7, 0.06)
    _specks(s, rng, 12, 1500, 5200, 0.04, 0.9, 0.6)
    return s.out, -28, 0.5


def _groan(sr, rng, p):
    """The mountain has a dream about it."""
    s = Shot(sr, rng, 3.2)
    _throat(s, 46 * p, 34 * p, 2.9, 0.0, 1.4, (110, 260), 0.3, 11, 0.4, 0.4)
    s.rush(70 * p, 160 * p, 2.8, 0.0, 1.6, 0.8, 0.4)
    return s.dark(700).out, -27, 0.8


def _hiss(sr, rng, p):
    """A crack lets out some of what it holds."""
    s = Shot(sr, rng, 1.6)
    s.rush(3000 * p, 5200 * p, 1.4, 0.0, 1.0, 0.5, 0.15).rush(700 * p, 420 * p, 1.2, 0.0, 0.6, 0.7, 0.1)
    return s.out, -32, 0.3


def _scurry(sr, rng, p):
    """A rat, on business of its own."""
    s = Shot(sr, rng, 0.95)
    at = 0.0
    while at < 0.8:
        s.click(float(rng.uniform(2200, 3800)) * p, at, float(rng.uniform(0.25, 0.6)), 0.004)
        at += float(rng.uniform(0.028, 0.05)) + 0.14 * (rng.random() < 0.07)
    s.tone(s.bend(2700 * p, 3500 * p, 0.05), 0.05, 0.04, 0.3, 0.008, 0.04).tone(s.bend(3100 * p, 2500 * p, 0.06), 0.06, 0.13, 0.25, 0.008, 0.05)
    return s.out, -34, 0.2


def _wings(sr, rng, p):
    """Bats, over your head and gone."""
    s = Shot(sr, rng, 1.2)
    for k in range(20):
        s.rush(700 * p, 1500 * p, 0.045, 0.05 * k + float(rng.uniform(0, 0.018)), 0.9 * math.sin(math.pi * (k + 1) / 21), 0.8, 0.4)
    for _ in range(6):
        hz = float(rng.uniform(5200, 6800)) * p
        s.tone(s.bend(hz, hz * 0.72, 0.035), 0.035, float(rng.uniform(0.05, 0.8)), 0.14, 0.003, 0.03)
    return s.out, -30, 0.35


def _fish(sr, rng, p):
    """Something pale turns over in the shallows."""
    s = Shot(sr, rng, 0.6)
    s.rush(600 * p, 1700 * p, 0.12, 0.0, 1.0, 0.8, 0.2).tone(s.bend(260 * p, 480 * p, 0.09), 0.09, 0.02, 0.8, 0.006, 0.07)
    s.rush(1300 * p, 700 * p, 0.24, 0.14, 0.4, 0.8, 0.3)
    return s.out, -32, 0.4


def _flare(sr, rng, p):
    """A tongue of fire comes up between two stones, looks round, and goes."""
    s = Shot(sr, rng, 1.1)
    s.rush(220 * p, 1200 * p, 0.8, 0.0, 1.6, 0.7, 0.25)
    _specks(s, rng, 9, 1800, 6000, 0.05, 0.8, 0.4)
    return s.out, -32, 0.2


VOICES = {kind: f"ed_v_{kind}" for kind in ("grunt", "scuttler", "bloat", "mimic", "caster", "brute", "wraith", "summoner", "imp", "boss1", "boss2")}
# what somebody's feet sound like, how loud, and at what pitch
FEET = {"grunt": ("ed_slap", 0.5, 1.0), "mimic": ("ed_stave", 0.6, 0.9), "scuttler": ("ed_patter", 0.55, 1.0), "imp": ("ed_patter", 0.4, 1.3), "bloat": ("ed_stave", 0.6, 1.0),
        "caster": ("ed_robe", 0.6, 1.0), "summoner": ("ed_robe", 0.6, 0.85), "brute": ("ed_tread", 0.55, 1.2), "boss1": ("ed_tread", 0.9, 1.0), "boss2": ("ed_tread", 1.0, 0.8)}
# what a swing and what a blow sound like, by weapon
BLADES = (("ed_swing", "ed_cut", 1.12), ("ed_swing", "ed_cut", 1.0), ("ed_swing_big", "ed_chop", 1.0), ("ed_swing_big", "ed_bash", 1.0), ("ed_swing", "ed_glass", 1.0), ("ed_swing_big", "ed_cut", 0.8))
FLESH = {"grunt": "ed_soft", "imp": "ed_soft", "brute": "ed_soft", "scuttler": "ed_shell", "bloat": "ed_wood", "mimic": "ed_wood", "wraith": "ed_mist", "caster": "ed_cloth", "summoner": "ed_cloth",
         "boss1": "ed_iron", "boss2": "ed_maw"}
FINDS = {"gold": "ed_gold", "oil": "ed_oil", "potion": "ed_bottle", "scroll": "ed_scroll", "weapon": "ed_take_steel", "armour": "ed_take_armour"}
DRINKS = {"heal": "ed_heal", "vigor": "ed_might", "might": "ed_might", "clarity": "ed_clarity", "poison": "ed_poison", "murk": "ed_murk"}

SHOTS = {
    "ed_step_stone": _step_stone, "ed_step_clay": _step_clay, "ed_step_water": _step_water, "ed_step_rock": _step_rock, "ed_leather": _leather, "ed_mail": _mail, "ed_plate": _plate, "ed_bump": _bump, "ed_creak": _creak,
    "ed_patter": _patter, "ed_slap": _slap, "ed_stave": _stave, "ed_tread": _tread, "ed_robe": _robe,
    "ed_swing": _swing, "ed_swing_big": _swing_big, "ed_cut": _cut, "ed_chop": _chop, "ed_bash": _bash, "ed_glass": _glass,
    "ed_soft": _soft, "ed_shell": _shell, "ed_wood": _wood, "ed_mist": _mist, "ed_cloth": _cloth, "ed_iron": _iron, "ed_maw": _maw, "ed_crit": _crit, "ed_sear": _sear, "ed_hurt": _hurt, "ed_ring": _ring,
    "ed_v_grunt": _v_grunt, "ed_v_scuttler": _v_scuttler, "ed_v_bloat": _v_bloat, "ed_v_mimic": _v_mimic, "ed_v_caster": _v_caster, "ed_v_brute": _v_brute, "ed_v_wraith": _v_wraith, "ed_v_summoner": _v_summoner,
    "ed_v_imp": _v_imp, "ed_v_boss1": _v_boss1, "ed_v_boss2": _v_boss2, "ed_stir": _stir, "ed_snore": _snore,
    "ed_gone": _gone, "ed_warden_down": _warden_down, "ed_eater_down": _eater_down, "ed_rear": _rear, "ed_horns": _horns, "ed_charge": _charge, "ed_hiss_on": _hiss_on,
    "ed_bolt": _bolt, "ed_bolt_hit": _bolt_hit, "ed_spit": _spit, "ed_spit_hit": _spit_hit, "ed_blast": _blast, "ed_fire": _fire, "ed_summon": _summon, "ed_drain": _drain, "ed_swallow": _swallow,
    "ed_low": _low, "ed_out": _out, "ed_bite": _bite, "ed_oil": _oil,
    "ed_gold": _gold, "ed_bottle": _bottle, "ed_scroll": _scroll, "ed_take_steel": _take_steel, "ed_take_armour": _take_armour, "ed_chest": _chest, "ed_drop": _drop,
    "ed_drink": _drink, "ed_heal": _heal, "ed_might": _might, "ed_clarity": _clarity, "ed_poison": _poison, "ed_murk": _murk, "ed_sick": _sick, "ed_blink": _blink, "ed_map": _map,
    "ed_down": _down, "ed_arrive": _arrive, "ed_warn": _warn, "ed_won": _won, "ed_best": _best, "ed_dead": _dead,
    "ed_drip": _drip, "ed_slab": _slab, "ed_sigh": _sigh, "ed_chain": _chain, "ed_door": _door, "ed_moan": _moan, "ed_gulp": _gulp, "ed_frog": _frog, "ed_crack": _crack, "ed_groan": _groan, "ed_hiss": _hiss,
    "ed_scurry": _scurry, "ed_wings": _wings, "ed_fish": _fish, "ed_flare": _flare}
SOON = ("ed_step_stone", "ed_swing", "ed_cut", "ed_soft", "ed_hurt", "ed_gone", "ed_gold", "ed_bump", "ed_oil", "ed_arrive")       # heard within moments: made before the game opens

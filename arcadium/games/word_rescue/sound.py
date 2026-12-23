"""Word Rescue's sounds, made in code.

- **A bed for each place**, a seamless loop that fades over to the next as the page turns: warm wind and insects on the
  savannah, a hum among the stars, a bee at the picnic, a brook in the wood, a fire and a clock at home, small waves in
  the harbour. Now and then something is heard over it (``FAR``): an elephant, a radio beep, a cuckoo, a gull.
- **The typewriter**: each key strikes; one that is wrong lands with a dull clunk; the carriage runs back for the next
  word. A letter's tiles clack as they come round, a note higher for every letter found, and a solved word rings.
- **Paper and rubber**: the page folding flat, the leaf going over, the scenery standing up; balloons squeak and burst,
  ropes creak, the net twangs.

The music is in D major, so everything with a pitch is tuned to that key. Loops never click where they repeat (see
``core.loopsynth``). One-shots are recipes for ``core.sfx``: ``(rate, rng, pitch) -> (signal, loudness, room)``.
"""

from __future__ import annotations

import math

import numpy as np

from ...core import dsp
from ...core.loopsynth import Loop

TAU = math.tau
D5 = 587.33
LADDER = (1.0, 1.125, 1.25, 1.5, 1.6875, 2.0, 2.25, 2.5, 3.0, 3.375)     # D E F# A B and on up: a note for each letter found


# ---------------------------------------------------------------------------- the places
def savannah(rate: int) -> np.ndarray:
    """Warm wind over dry grass, and insects in it."""
    s = Loop(rate, 9.0, 61)
    s.add(s.noise(80, 900, 1.5) * s.swell(1, 0.55) * s.swell(3, 0.25), 1.0, 57)
    s.add(s.noise(1800, 5200, 0.8) * s.swell(2, 0.8) * s.swell(5, 0.3), 0.11, 29)
    for lo, hi, times, slow, level, pan in ((5000, 5500, 153, 2, 0.05, 0.5), (4150, 4350, 81, 3, 0.05, -0.55)):
        s.add(s.noise(lo, hi, 0.0) * s.swell(times, 0.95, 2.0) * s.swell(slow, 0.7), level, 0, pan)
    return s.done()


def moon(rate: int) -> np.ndarray:
    """No air at all: a hum you feel more than hear, and light that nearly rings."""
    s = Loop(rate, 10.0, 62)
    for hz, level in ((73.4, 0.7), (110.0, 0.5), (146.8, 0.4), (220.0, 0.22), (329.6, 0.1)):
        s.add((s.tone(hz) + 0.8 * s.tone(hz + 0.3)) * s.swell(int(s.rng.integers(1, 4)), 0.55), level, 89)
    for hz, times in ((1174.7, 3), (1480.0, 4), (1760.0, 5), (2217.5, 7), (2960.0, 2)):
        s.add((s.tone(hz) + s.tone(hz + 0.9)) * s.swell(times, 0.98, 5.0), 0.05, 43, 0.5 * math.sin(hz))
    s.add(s.noise(160, 900, 1.4) * s.swell(1, 0.5), 0.22, 71)
    return s.done()


def picnic(rate: int) -> np.ndarray:
    """A summer afternoon; a bee goes round the cake twice."""
    s = Loop(rate, 9.0, 63)
    s.add(s.noise(140, 1500, 1.3) * s.swell(1, 0.4) * s.swell(3, 0.25), 0.8, 53)
    s.add(s.noise(2600, 7000, 0.5) * s.swell(4, 0.75), 0.06, 31)
    near = np.maximum(0.0, np.cos(TAU * 2 * s.t + 0.6)) ** 3                    # how near the bee is, and on which side
    side = np.sin(TAU * 2 * s.t + 0.6 + 0.5 * np.sin(TAU * 3 * s.t))
    bee = sum(s.tone(196 * k, 2.4 * k, 11) / k ** 0.9 for k in range(1, 9)) * (0.75 + 0.25 * s.tone(24))
    s.out[:, 0] += bee * near * (0.5 - 0.45 * side) * 0.16
    s.out[:, 1] += bee * near * (0.5 + 0.45 * side) * 0.16
    for hz, pan in ((3520.0, 0.6), (2960.0, -0.6)):                              # sparrows in a hedge a way off
        s.add(s.tone(hz, 5.0, 45) * s.specks(9, 0.05, 0.11, 0.6), 0.07, 0, pan)
    return s.done()


def brook(rate: int) -> np.ndarray:
    """Water over stones, leaves above it."""
    s = Loop(rate, 8.0, 64)
    run = sum(s.swell(k, 0.8, 2.0) for k in (19, 29, 43, 61)) / 4
    s.add(s.noise(420, 4200, 0.75) * run, 0.8, 47)
    s.add(s.noise(60, 420, 1.0) * s.swell(3, 0.4), 0.55, 79)
    for hz in (523, 640, 780, 930, 1120, 1370):                                  # bubbles, each a note of its own
        s.add(s.tone(hz, 3.0, 37) * s.specks(16, 0.03, 0.09, 1.2), 0.17, 23, 0.6 * math.sin(hz))
    s.add(s.noise(2400, 7500, 0.4) * s.swell(1, 0.7) * s.swell(5, 0.5), 0.09, 37)
    return s.done()


def fireside(rate: int) -> np.ndarray:
    """A fire that breathes and spits, and the clock on the mantel."""
    s = Loop(rate, 8.0, 65)
    s.add(s.noise(45, 340, 1.1) * s.swell(7, 0.35) * s.swell(3, 0.3), 1.0, 67)
    s.add(s.noise(1500, 7500, 0.6) * s.swell(5, 0.5), 0.07, 31)
    s.add(s.noise(900, 9000, 0.2) * s.specks(90, 0.004, 0.02, 2.0), 0.95, 11, 0.2)
    s.add(s.noise(350, 2200, 0.6) * s.specks(9, 0.03, 0.08, 1.0), 0.8, 17, 0.25)
    beat = s.t * s.seconds % 1.0                                                 # a tick a second, tick and tock by turns
    tock = (s.t * s.seconds % 2.0) >= 1.0
    knock = np.exp(-beat * 105.0) * np.minimum(1.0, beat * 1500.0)
    s.add(knock * np.where(tock, s.tone(1174), s.tone(1480)), 0.1, 5, 0.4)
    return s.done()


def harbour(rate: int) -> np.ndarray:
    """Small waves on a quay, and a ship leaning on her ropes."""
    s = Loop(rate, 10.0, 66)
    wave = s.swell(2, 0.85, 1.6)
    s.add(s.noise(90, 1500, 1.2) * wave, 1.0, 61)
    s.add(s.noise(1100, 6500, 0.7) * np.roll(wave, int(0.55 * rate)) ** 2, 0.34, 41)       # the wash follows
    s.add(s.noise(260, 1100, 0.6) * s.swell(23, 0.95, 3.0) * s.swell(3, 0.6), 0.32, 19, -0.3)
    creak = np.maximum(0.0, s.tone(0.2)) ** 6
    s.add(sum(s.tone(147 * k, 6.0 * k, 7) / k for k in (1, 2, 3, 5)) * s.swell(190, 1.0, 6.0) * creak, 0.13, 13, -0.4)
    return s.done()


BEDS = {"Animals": savannah, "Space": moon, "Food": picnic, "Nature": brook, "Home": fireside, "Travel": harbour}
BED_LEVEL = {"Animals": 0.2, "Space": 0.17, "Food": 0.2, "Nature": 0.17, "Home": 0.24, "Travel": 0.2}
# heard now and then: what, how loud, and the least and most seconds between
FAR = {"Animals": ((("wr_trumpet", 0.13), ("wr_hoopoe", 0.2), ("wr_hoopoe", 0.2)), 9.0, 22.0),
       "Space": ((("wr_radio", 0.1), ("wr_star", 0.16), ("wr_star", 0.16)), 6.0, 15.0),
       "Food": ((("wr_clink", 0.16), ("wr_fizz", 0.13)), 8.0, 20.0),
       "Nature": ((("wr_cuckoo", 0.17), ("wr_pecker", 0.13)), 8.0, 19.0),
       "Home": ((("wr_purr", 0.2), ("wr_purr", 0.2), ("wr_chime", 0.1)), 9.0, 20.0),
       "Travel": ((("wr_gull", 0.13), ("wr_gull", 0.15), ("wr_horn", 0.12)), 7.0, 17.0)}


def heart(rate: int) -> np.ndarray:
    """A heartbeat, for the last balloon: 75 to the minute."""
    s = Loop(rate, 3.2, 70)
    u = s.t * s.seconds % 0.8
    for at, level, deep in ((0.0, 1.0, 30.0), (0.27, 0.65, 38.0)):
        v = np.maximum(0.0, u - at)
        thump = np.exp(-v * deep) * np.minimum(1.0, v * 160.0) * (u >= at)
        s.add(thump * (np.sin(TAU * 62 * v) + 0.5 * np.sin(TAU * 124 * v) + 0.22 * np.sin(TAU * 186 * v)), level, 5)
    return s.done()


def loops() -> dict:
    """Every loop, by key: what ``Audio.loop`` and ``Audio.prepare_loops`` need. At most four play at once: three places
    fading over one another when words are solved very fast, and the heart."""
    return {**{air(name): make for name, make in BEDS.items()}, "wr_heart": heart}


def air(place: str) -> str:
    """The key of a place's bed."""
    return f"wr_air_{place.lower()}"


# ---------------------------------------------------------------------------- one-shots
class _Shot:
    """A one-shot in the making: things put one over another at their own times."""

    def __init__(self, sr: int, rng, seconds: float):
        self.sr, self.rng = sr, rng
        self.out = np.zeros(dsp.samples(seconds, sr))

    def put(self, x, at: float = 0.0, gain: float = 1.0) -> _Shot:
        i = max(0, int(at * self.sr))
        j = min(len(self.out), i + len(x))
        if j > i:
            self.out[i:j] += x[: j - i] * gain
        return self

    def knock(self, hz: float, at: float = 0.0, gain: float = 1.0, kind=dsp.WOOD, ring: float = 1.0, sec: float = 0.25) -> _Shot:
        """Something struck: wood, glass, brass."""
        return self.put(dsp.mallet(hz, dsp.samples(sec, self.sr), self.sr, kind, ring, self.rng), at, gain)

    def click(self, hz: float, at: float = 0.0, gain: float = 1.0, sec: float = 0.008, q: float = 1.5) -> _Shot:
        n = dsp.samples(sec, self.sr)
        return self.put(dsp.bandpass(dsp.noise(n, self.rng) * np.exp(-np.arange(n) / (n / 5)), hz, self.sr, q) * 2.0, at, gain)

    def rush(self, hz0: float, hz1: float, sec: float, at: float = 0.0, gain: float = 1.0, q: float = 1.2, peak: float = 0.5) -> _Shot:
        """Air or paper moving: noise that swells to its ``peak`` (0..1 of the way) and dies again."""
        n = dsp.samples(sec, self.sr)
        k = np.linspace(0.0, 1.0, n)
        env = np.where(k < peak, k / max(peak, 1e-3), (1.0 - k) / max(1.0 - peak, 1e-3)) ** 1.5
        return self.put(dsp.bandpass(dsp.noise(n, self.rng, "pink") * 2.5, dsp.glide(hz0, hz1, n), self.sr, q) * env, at, gain)

    def tone(self, hz, sec: float, at: float = 0.0, gain: float = 1.0, attack: float = 0.005, fall: float | None = None,
             partials=((1, 1.0),)) -> _Shot:
        """A note at ``hz`` (a number, or an array as long as the note). It rings away over ``fall`` seconds, or is held
        and let go."""
        n = dsp.samples(sec, self.sr)
        v = dsp.additive(np.broadcast_to(hz, n) if np.ndim(hz) else np.full(n, float(hz)), n, self.sr, list(partials))
        env = dsp.perc(n, self.sr, attack, fall) if fall else dsp.adsr(n, self.sr, attack, sec * 0.3, 0.75, min(0.12, sec * 0.35))
        return self.put(v * env, at, gain)

    def bend(self, hz0: float, hz1: float, sec: float, curve: float = 1.0, waver: float = 0.0, rate: float = 6.0) -> np.ndarray:
        """A pitch sliding from one to the other, wavering by ``waver`` semitones."""
        n = dsp.samples(sec, self.sr)
        return dsp.glide(hz0, hz1, n, curve) * 2.0 ** (waver / 12.0 * np.sin(TAU * rate * dsp.tvec(n, self.sr)))

    def dark(self, hz: float, order: int = 1) -> _Shot:
        self.out = dsp.lowpass(self.out, hz, self.sr, order)
        return self


# the typewriter
def _key(sr, rng, p):
    """A key goes down, the bar flies up and the letter hits the paper."""
    s = _Shot(sr, rng, 0.2)
    s.click(1800 * p, 0.0, 0.25, 0.005)
    s.click(3100 * p, 0.024, 0.9, 0.009).knock(430 * p, 0.024, 0.55, dsp.WOOD, 0.7)
    s.tone(s.bend(170 * p, 95 * p, 0.09), 0.09, 0.024, 0.5, 0.001, 0.07)
    s.knock(2480 * p, 0.026, 0.07, dsp.GLASS, 0.12)
    s.click(1300 * p, 0.085, 0.14, 0.006)                                        # and the bar drops back
    return s.out, -23, 0.06


def _clunk(sr, rng, p):
    """A letter that isn't there: the key goes down and stays down."""
    s = _Shot(sr, rng, 0.32)
    s.knock(176 * p, 0.0, 1.0, dsp.WOOD, 1.8).tone(s.bend(118 * p, 66 * p, 0.16), 0.16, 0.0, 0.8, 0.002, 0.12)
    s.click(700 * p, 0.0, 0.7, 0.014).click(950 * p, 0.07, 0.22, 0.01).click(820 * p, 0.115, 0.12, 0.01)
    return s.dark(1900).out, -22, 0.07


def _tile(sr, rng, p):
    """A maple tile comes round and knocks against its ledge."""
    s = _Shot(sr, rng, 0.5)
    s.knock(D5 * p, 0.0, 0.9, dsp.MARIMBA, 0.42, 0.48).click(2300, 0.0, 0.4, 0.007).knock(900, 0.0, 0.22, dsp.WOOD, 0.8)
    return s.out, -23, 0.12


def _blank(sr, rng, p):
    """A tile comes round with a letter nobody found."""
    s = _Shot(sr, rng, 0.3)
    s.knock(294 * p, 0.0, 0.8, dsp.MARIMBA, 0.2, 0.28).click(1200, 0.0, 0.35, 0.009)
    return s.dark(1700).out, -26, 0.1


def _carriage(sr, rng, p):
    """The carriage runs back along its ratchet and stops, while the tiles turn their backs."""
    s = _Shot(sr, rng, 0.75)
    at = 0.0
    for k in range(17):
        s.click(1500 * p * float(rng.uniform(0.9, 1.1)), at, 0.4 + 0.02 * k, 0.006)
        at += 0.034 - 0.0011 * k
    s.rush(500, 1500, 0.46, 0.0, 0.35, 1.1, 0.8)
    s.knock(247 * p, at + 0.012, 0.9, dsp.WOOD, 1.3).click(900, at + 0.012, 0.6, 0.012)
    s.click(2100, at + 0.07, 0.15, 0.006)
    return s.out, -28, 0.08


def _lamp(sr, rng, p):
    """A hint: the bulb lights."""
    s = _Shot(sr, rng, 0.9)
    s.click(1500, 0.0, 0.5, 0.008)
    for k, hz in enumerate((D5 * 2, D5 * 2.5, D5 * 3)):
        s.knock(hz * p, 0.03 + 0.055 * k, 0.6 + 0.15 * k, dsp.GLASS, 0.6, 0.75)
    s.tone(s.bend(D5 * 4 * p, D5 * 4 * p, 0.6, 1.0, 0.06, 7), 0.6, 0.1, 0.07, 0.15, 0.4)
    return s.out, -24, 0.18


def _solved(sr, rng, p):
    """The word is whole: a run up the keys, and the typewriter's own bell."""
    s = _Shot(sr, rng, 1.7)
    for k, step in enumerate((1.0, 1.25, 1.5, 2.0, 2.5)):
        s.put(dsp.pluck(D5 * step * p, dsp.samples(0.9, sr), sr, 0.55, 0.8, rng), 0.06 * k, 0.5 + 0.06 * k)
        s.knock(D5 * step * p, 0.06 * k, 0.32, dsp.MARIMBA, 0.6, 0.7)
    for hz, g in ((D5, 0.3), (D5 * 1.25, 0.26), (D5 * 1.5, 0.26)):               # and the chord under it
        s.tone(hz * p, 1.2, 0.3, g * 0.6, 0.06, 0.9, ((1, 1.0), (2, 0.25), (3, 0.08)))
    s.knock(D5 * 4 * p, 0.32, 0.55, dsp.BELL, 0.55, 1.3)
    return s.out, -20, 0.2


def _life(sr, rng, p):
    """A life comes back."""
    s = _Shot(sr, rng, 1.0)
    for k, step in enumerate((1.5, 2.0, 3.0)):
        s.knock(D5 * step * p, 0.09 * k, 0.8, dsp.GLASS, 0.7, 0.8)
    return s.out, -25, 0.24


# paper
def _fold(sr, rng, p):
    """The scenery lies down, one card after another."""
    s = _Shot(sr, rng, 0.32)
    for k in range(4):
        at = 0.045 * k + float(rng.uniform(0, 0.012))
        s.rush(2600 * p, 1200 * p, 0.09, at, 0.6, 0.9, 0.25).click(1700 * p * float(rng.uniform(0.8, 1.2)), at + 0.05, 0.35, 0.01)
    return s.out, -28, 0.08


def _leaf(sr, rng, p):
    """The leaf goes over: air under a big sheet of card, and the slap as it lies down."""
    s = _Shot(sr, rng, 0.75)
    s.rush(420 * p, 2100 * p, 0.42, 0.0, 1.0, 0.9, 0.62)
    flutter = 0.6 + 0.4 * np.sin(TAU * dsp.phase(dsp.glide(17, 30, len(s.out)), len(s.out), sr))
    s.out *= flutter
    s.click(900 * p, 0.4, 1.1, 0.022).tone(s.bend(190 * p, 80 * p, 0.12), 0.12, 0.4, 0.55, 0.002, 0.09)
    s.rush(3000 * p, 1500 * p, 0.14, 0.4, 0.4, 0.9, 0.1)
    return s.out, -24, 0.1


def _rise(sr, rng, p):
    """The next place stands up: cards springing open from the back to the front."""
    s = _Shot(sr, rng, 0.62)
    for k in range(6):
        at = 0.066 * k + float(rng.uniform(0, 0.015))
        s.rush(1100 * p, 2900 * p, 0.12, at, 0.5, 1.0, 0.7)
        s.knock(520 * p * (1 + 0.07 * k), at + 0.09, 0.2, dsp.WOOD, 0.8).click(2100 * p * float(rng.uniform(0.8, 1.2)), at + 0.09, 0.3, 0.007)
    return s.out, -26, 0.1


# balloons, ropes and the net
def _squeak(sr, rng, p):
    """Rubber stretched as far as it goes."""
    s = _Shot(sr, rng, 0.12)
    n = dsp.samples(0.1, sr)
    f = dsp.glide(760 * p, 1500 * p, n, 1.4)
    grain = 0.55 + 0.45 * np.sin(TAU * dsp.phase(dsp.glide(90, 160, n), n, sr))
    s.put(dsp.lowpass(dsp.saw(f, n, sr), 4200, sr, 2) * grain * np.sin(np.linspace(0, math.pi, n)) ** 0.6, 0.0, 0.8)
    return s.out, -30, 0.05


def _pop(sr, rng, p):
    """A balloon bursts, close by."""
    s = _Shot(sr, rng, 0.42)
    n = dsp.samples(0.16, sr)
    s.put(dsp.lowpass(dsp.noise(n, rng), dsp.glide(9000, 700, n, 0.5), sr, 2) * dsp.perc(n, sr, 0.0005, 0.07) * 3.0)
    s.tone(s.bend(330 * p, 92 * p, 0.15, 0.6), 0.15, 0.0, 1.5, 0.0008, 0.1)
    s.click(2600 * p, 0.0, 1.6, 0.012, 0.8)
    for k in range(4):                                                           # scraps of rubber
        s.click(float(rng.uniform(1400, 3000)), 0.09 + 0.06 * k + float(rng.uniform(0, 0.03)), 0.1, 0.008)
    return s.out, -18, 0.16


def _creak(sr, rng, p):
    """Ropes taking the weight: a rope sticks and slips, faster and slower, against wood."""
    s = _Shot(sr, rng, 0.62)
    at, last = 0.0, 0.5
    while at < last:
        k = at / last
        s.knock(float(rng.uniform(380, 420)) * p * (1.0 + 0.5 * math.sin(math.pi * k)), at, 0.5 * math.sin(math.pi * (0.08 + 0.9 * k)), dsp.WOOD, 0.5, 0.06)
        at += 0.021 - 0.011 * math.sin(math.pi * k) + float(rng.uniform(0, 0.003))
    return s.dark(2600).out, -30, 0.08


def _whistle(sr, rng, p, hz0: float, hz1: float, sec: float, curve: float, loud: float):
    s = _Shot(sr, rng, sec + 0.05)
    f = s.bend(hz0 * p, hz1 * p, sec, curve, 0.35, 7.5)
    s.tone(f, sec, 0.0, 0.8, 0.05, None, ((1, 1.0), (2, 0.12), (3, 0.05)))
    n = dsp.samples(sec, sr)
    s.put(dsp.bandpass(dsp.noise(n, rng), f, sr, 5.0) * dsp.adsr(n, sr, 0.04, 0.2, 0.8, 0.1), 0.0, 0.5)           # breath
    return s.out, loud, 0.14


def _fall(sr, rng, p):
    """All the way down: a slide whistle."""
    return _whistle(sr, rng, p, D5 * 2.5, D5 * 0.7, 0.42, 1.3, -26)


def _lift(sr, rng, p):
    """And up, out of the picture."""
    return _whistle(sr, rng, p, D5 * 0.75, D5 * 3.0, 0.5, 1.3, -30)


def _net(sr, rng, p):
    """Into the net: a thump, and cords that twang as it gives."""
    s = _Shot(sr, rng, 1.0)
    s.tone(s.bend(150 * p, 58 * p, 0.2, 1.5), 0.2, 0.0, 1.3, 0.002, 0.16).rush(500, 260, 0.16, 0.0, 0.8, 0.9, 0.1)
    n = dsp.samples(0.85, sr)
    t = dsp.tvec(n, sr)
    for hz, g in ((146.8, 0.6), (220.0, 0.4), (293.7, 0.25)):                    # it stretches and gives, about five times a second
        f = hz * p * (1.0 + 0.16 * np.exp(-t * 4.0) * np.cos(TAU * 5.2 * t))
        s.put(dsp.triangle(f, n, sr) * dsp.perc(n, sr, 0.003, 0.95), 0.02, g)
    return s.dark(2800).out, -20, 0.12


def _pat(sr, rng, p):
    """A straw hat lands where it belongs."""
    s = _Shot(sr, rng, 0.2)
    s.rush(1500 * p, 700 * p, 0.12, 0.0, 0.9, 0.8, 0.08).knock(330 * p, 0.0, 0.4, dsp.WOOD, 1.2)
    return s.out, -29, 0.08


def _lost(sr, rng, p):
    """A life gone: three notes down, on something small and wooden."""
    s = _Shot(sr, rng, 1.2)
    for k, (hz, ring) in enumerate(((D5 * 0.75, 0.5), (D5 * 0.6, 0.5), (D5 * 0.5, 1.0))):
        s.knock(hz * p, 0.17 * k, 0.9, dsp.MARIMBA, ring, 0.8).tone(hz * p, 0.35 + 0.3 * (k == 2), 0.17 * k, 0.3, 0.02, 0.4, ((1, 1.0), (2, 0.2)))
    return s.out, -23, 0.2


# far off
def _trumpet(sr, rng, p):
    """An elephant, over the hill."""
    s = _Shot(sr, rng, 1.0)
    n = dsp.samples(0.9, sr)
    k = np.linspace(0, 1, n)
    f = (300 + 330 * np.sin(math.pi * np.minimum(1.0, k * 1.25)) ** 0.7) * p * (1 + 0.03 * np.sin(TAU * 27 * dsp.tvec(n, sr)))
    s.put(dsp.lowpass(dsp.saw(f, n, sr) + 0.5 * dsp.saw(f * 1.5, n, sr), 2100, sr, 2) * np.sin(math.pi * k) ** 0.5)
    return s.out, -27, 0.5


def _hoopoe(sr, rng, p):
    """Oop, oop, oop."""
    s = _Shot(sr, rng, 0.9)
    for k in range(3):
        s.tone(s.bend(610 * p, 520 * p, 0.12), 0.12, 0.21 * k, 0.8, 0.02, None, ((1, 1.0), (2, 0.08)))
    return s.out, -27, 0.4


def _radio(sr, rng, p):
    """Mission control, a long way away: a beep, a word nobody can make out, a beep."""
    s = _Shot(sr, rng, 1.1)
    s.tone(2525 * p, 0.17, 0.0, 0.5, 0.004).tone(2475 * p, 0.17, 0.85, 0.5, 0.004)
    n = dsp.samples(0.5, sr)
    t = dsp.tvec(n, sr)
    voice = dsp.bandpass(dsp.saw(np.full(n, 128.0 * p), n, sr), 900 + 500 * np.sin(TAU * 4.3 * t + float(rng.uniform(0, 6))), sr, 3.0)
    s.put(voice * (0.55 + 0.45 * np.sin(TAU * 5.1 * t)) + dsp.noise(n, rng) * 0.05, 0.27, 0.6)
    s.out = dsp.highpass(dsp.lowpass(s.out, 2900, sr, 2), 420, sr, 2)
    return s.out, -28, 0.25


def _star(sr, rng, p):
    """A star, falling."""
    s = _Shot(sr, rng, 1.6)
    for k, step in enumerate((6.0, 5.0, 4.0, 3.375, 3.0, 2.5)):
        s.knock(D5 * step * p, 0.07 * k, 0.8 - 0.1 * k, dsp.GLASS, 0.8, 1.0)
    return s.out, -28, 0.45


def _clink(sr, rng, p):
    """Two glasses."""
    s = _Shot(sr, rng, 0.9)
    s.knock(2349 * p, 0.0, 0.8, dsp.GLASS, 0.8, 0.8).knock(2637 * p, 0.012, 0.6, dsp.GLASS, 0.7, 0.8).click(5200, 0.0, 0.4, 0.005)
    return s.out, -27, 0.2


def _fizz(sr, rng, p):
    """A bottle opened, and what comes after."""
    s = _Shot(sr, rng, 1.3)
    s.tone(s.bend(420 * p, 900 * p, 0.06), 0.06, 0.0, 1.0, 0.001, 0.05).click(1600, 0.0, 0.8, 0.012)
    n = dsp.samples(1.2, sr)
    s.put(dsp.highpass(dsp.noise(n, rng), 3600, sr, 2) * dsp.perc(n, sr, 0.02, 0.8) * (0.6 + 0.4 * rng.random(n)), 0.05, 0.35)
    return s.out, -29, 0.12


def _cuckoo(sr, rng, p):
    """A cuckoo: a third down, twice."""
    s = _Shot(sr, rng, 1.9)
    for at in (0.0, 0.95):
        s.tone(740 * p, 0.17, at, 0.8, 0.02, None, ((1, 1.0), (2, 0.1))).tone(587 * p, 0.3, at + 0.27, 0.8, 0.02, None, ((1, 1.0), (2, 0.1)))
    return s.out, -28, 0.55


def _pecker(sr, rng, p):
    """A woodpecker at work."""
    s = _Shot(sr, rng, 0.8)
    for k in range(13):
        s.knock(900 * p, 0.045 * k - 0.0006 * k * k, 0.4 + 0.6 * math.sin(math.pi * (k + 1) / 14), dsp.WOOD, 0.9, 0.08)
    return s.out, -28, 0.5


def _purr(sr, rng, p):
    """The cat by the fire: in, and out."""
    s = _Shot(sr, rng, 1.9)
    for at, sec, hz, g in ((0.0, 0.8, 27.0, 0.8), (0.92, 0.9, 23.0, 1.0)):
        n = dsp.samples(sec, sr)
        beat = np.maximum(0.0, np.sin(TAU * hz * p * dsp.tvec(n, sr))) ** 3
        v = dsp.bandpass(dsp.noise(n, rng, "pink") * 2.0, 210.0, sr, 0.9) + 0.4 * dsp.bandpass(dsp.noise(n, rng), 620.0, sr, 1.2)
        s.put(v * beat * np.sin(np.linspace(0, math.pi, n)) ** 0.7, at, g)
    return s.out, -28, 0.05


def _chime(sr, rng, p):
    """The clock on the mantel strikes."""
    s = _Shot(sr, rng, 2.2)
    for k, step in enumerate((1.25, 1.0, 1.125, 0.75)):
        s.knock(D5 * step * p, 0.3 * k, 0.8, dsp.BELL, 0.45, 1.2)
    return s.out, -28, 0.3


def _gull(sr, rng, p):
    """A gull, telling the others."""
    s = _Shot(sr, rng, 1.3)
    for k, (at, sec, top) in enumerate(((0.0, 0.42, 1.0), (0.48, 0.24, 0.94), (0.75, 0.2, 0.9), (0.98, 0.18, 0.86))):
        n = dsp.samples(sec, sr)
        u = np.linspace(0, 1, n)
        f = 1050 * top * p * (0.72 + 0.42 * np.sin(math.pi * np.minimum(1.0, u * 1.5)) ** 0.8)
        v = dsp.lowpass(dsp.saw(f, n, sr) * 0.6 + dsp.sine(dsp.phase(f, n, sr)), 3400, sr, 2)
        s.put(v * np.sin(math.pi * u) ** 0.6, at, 0.9 - 0.12 * k)
    return s.out, -28, 0.45


def _horn(sr, rng, p):
    """A ship says goodbye."""
    s = _Shot(sr, rng, 1.9)
    for hz, g in ((110.0, 0.9), (146.8, 0.7)):
        s.tone(hz * p, 1.7, 0.0, g, 0.12, None, tuple((k, 1.0 / k ** 1.2) for k in range(1, 8)))
    return s.dark(900, 2).out, -26, 0.6


SHOTS = {
    "wr_key": _key, "wr_clunk": _clunk, "wr_tile": _tile, "wr_blank": _blank, "wr_carriage": _carriage, "wr_lamp": _lamp,
    "wr_solved": _solved, "wr_life": _life,
    "wr_fold": _fold, "wr_leaf": _leaf, "wr_rise": _rise,
    "wr_squeak": _squeak, "wr_pop": _pop, "wr_creak": _creak, "wr_fall": _fall, "wr_lift": _lift, "wr_net": _net, "wr_pat": _pat,
    "wr_lost": _lost,
    "wr_trumpet": _trumpet, "wr_hoopoe": _hoopoe, "wr_radio": _radio, "wr_star": _star, "wr_clink": _clink, "wr_fizz": _fizz,
    "wr_cuckoo": _cuckoo, "wr_pecker": _pecker, "wr_purr": _purr, "wr_chime": _chime, "wr_gull": _gull, "wr_horn": _horn}
SOON = ("wr_key", "wr_clunk", "wr_tile", "wr_squeak", "wr_pop")                  # heard within moments: made before the game opens


def rung(found: int) -> float:
    """The pitch of a tile's knock when ``found`` letters have been found."""
    return LADDER[max(0, min(len(LADDER) - 1, found - 1))]

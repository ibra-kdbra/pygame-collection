"""Neon Arena's sounds, made in code.

- **An air for each quarter of the yard** (``BEDS``), a seamless loop. All of them hum, for the whole yard hangs on one old
  transformer. Now and then something is heard over it (``FAR``).
- **What is after you** hums as well: ``ne_swarm`` grows with how many tubes are near the ship and how near, and ``ne_pull``
  falls and falls without ever arriving, the closer a gravity well the louder.
- **Tubes**: a starter flickers where something is coming, the gas catches, and when the glass breaks the gas gets out. Each
  gas has a pitch of its own (``KIND``), so that you hear what it was.
- **Your ship**: shots that are heard twelve times a second and must never tire anybody, gems that climb a scale, the smart
  bomb, a ship lost and the next one.
- **The current**: letters of the sign, and the switch that turns one quarter off and the next one on.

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
C2 = 65.406                                          # what the transformer hums
C4 = C2 * 4
C5 = C2 * 8
C6 = C2 * 16


# ---------------------------------------------------------------------------- what goes on and on
def _hum(s: Loop, hz: float, level: float, pan: float = 0.0) -> None:
    """A transformer: the octave over the mains is louder than the mains itself."""
    for k, g, wide in ((1, 0.35, 67), (2, 1.0, 59), (3, 0.34, 43), (4, 0.3, 37), (6, 0.12, 29), (8, 0.06, 23)):
        s.add(s.tone(hz * k) * s.swell(1 + k % 3, 0.25), level * g, wide, pan)


def _fizz(s: Loop, hz: float, power: float = 5.0) -> np.ndarray:
    """The hiss of a bad tube: noise that comes with every half wave of the current."""
    return s.noise(2600, 9500, 0.3) * np.maximum(0.0, s.tone(hz)) ** power


def motel(rate: int) -> np.ndarray:
    """It has only just stopped raining. The gutters are still at it, and the road hisses."""
    s = Loop(rate, 12.0, 101)
    _hum(s, C2, 0.30)
    s.add(s.noise(70, 480, 1.0) * s.swell(2, 0.45), 0.55, 83)
    s.add(s.noise(900, 5200, 0.6) * s.swell(1, 0.9, 2.2), 0.16, 47, -0.3)                            # a car, a street away
    for hz, count, pan in ((1244.5, 11, -0.55), (932.3, 9, 0.5), (1568.0, 7, 0.1)):                  # drips
        s.add(s.tone(hz, 2.0, 60) * s.specks(count, 0.03, 0.08, 0.7), 0.09, 31, pan)
    s.add(_fizz(s, C2 * 2) * s.specks(9, 0.1, 0.4, 0.8), 0.06, 19, 0.4)
    return s.done()


def diner(rate: int) -> np.ndarray:
    """Somebody left the extractor on. It has been turning ever since."""
    s = Loop(rate, 12.0, 102)
    _hum(s, C2 * 1.5, 0.22, 0.2)
    blades = 0.72 + 0.28 * s.tone(8.0)
    s.add(s.noise(110, 900, 0.9) * blades, 0.6, 71, -0.15)
    s.add(s.noise(700, 2600, 0.8) * blades * s.swell(3, 0.35), 0.16, 53, -0.3)
    s.add(s.noise(1800, 5200, 0.4) * s.specks(10, 0.02, 0.06, 0.8), 0.13, 29, -0.35)                 # its cover is loose
    s.add(_fizz(s, C2 * 2) * s.swell(2, 0.8, 1.6), 0.05, 23, 0.5)
    return s.done()


def lanes(rate: int) -> np.ndarray:
    """The machine that sets up the pins lies on its side out here, and somebody forgot to pull the plug."""
    s = Loop(rate, 12.0, 103)
    _hum(s, C2 * 1.1892, 0.24, -0.15)                # E flat
    s.add(s.noise(45, 300, 0.9) * s.swell(1, 0.4), 0.6, 97)
    s.add(s.noise(240, 1100, 1.0) * (0.6 + 0.4 * s.tone(3.0)) * s.swell(2, 0.7), 0.2, 61, 0.35)      # the belt that brings the balls back
    s.add(s.noise(500, 1700, 0.6) * s.specks(8, 0.04, 0.12, 0.6), 0.2, 79, 0.45)
    for hz, times, pan in ((622.3, 2, -0.4), (932.3, 3, 0.3)):
        s.add((s.tone(hz) + s.tone(hz + 0.33)) * s.swell(times, 0.97, 2.6), 0.018, 41, pan)
    return s.done()


def lucky(rate: int) -> np.ndarray:
    """Wind in loose sheet steel, and machines that can't stop hoping."""
    s = Loop(rate, 12.0, 104)
    _hum(s, C2 * 1.5, 0.2, 0.1)
    s.add(s.noise(130, 760, 0.9) * s.swell(1, 0.6) * s.swell(5, 0.3), 0.6, 89)
    s.add(s.noise(1400, 4800, 0.5) * s.swell(1, 0.92, 1.9) * s.swell(11, 0.4), 0.13, 43, -0.3)
    s.add(s.noise(588, 640, 0.0) * s.swell(2, 0.95, 2.4), 0.12, 37, 0.35)                            # the wind finds an edge
    for hz, count, pan in ((1046.5, 7, 0.55), (1244.5, 6, 0.5), (1568.0, 7, 0.6), (2093.0, 4, 0.45)):
        s.add(s.tone(hz) * s.specks(count, 0.05, 0.11, 0.7), 0.035, 53, pan)
    return s.done()


def swarm(rate: int) -> np.ndarray:
    """Tubes, a great many of them, each a little out of tune with the next."""
    s = Loop(rate, 6.0, 105)
    for hz, times, pan in ((130.8, 2, -0.5), (131.5, 3, 0.5), (155.6, 1, 0.2), (196.0, 4, -0.3), (261.6, 3, 0.35), (262.8, 5, -0.15)):
        voice = sum(s.tone(hz * k) / k ** 0.8 for k in (1, 2, 3, 4, 5, 7, 9, 12))
        s.add(voice * s.swell(times, 0.55), 0.1, 31, pan)
    s.add(_fizz(s, C2 * 2, 3.0) * s.swell(3, 0.4), 0.3, 23, -0.2)
    s.add(_fizz(s, C2 * 3, 3.0) * s.swell(2, 0.5), 0.2, 29, 0.25)
    return s.done()


def pull(rate: int) -> np.ndarray:
    """A gravity well. The note falls for as long as you listen, and is never any lower: every octave follows on the one
    before, which fades out at the bottom while another fades in at the top."""
    s = Loop(rate, 6.0, 106)
    phase, voice = 0.0, np.zeros(s.n)
    for k in range(8, -1, -1):
        hz = 16.352 * 2.0 ** (k + 1 - s.t)           # (C0 at the very bottom)
        turns = np.cumsum(hz) / rate
        octave = k + 1 - s.t
        voice += np.exp(-((octave - 3.1) / 1.35) ** 2) * np.sin(TAU * (turns - turns[0] + phase))
        phase = (phase + turns[-1] - turns[0] + hz[-1] / rate) % 1.0
    s.add(voice, 0.6, 53)
    s.add(voice * s.tone(5.0), 0.28, 97)
    s.add(s.noise(60, 420, 0.9) * (0.6 + 0.4 * s.tone(5.0)), 0.5, 71)
    s.add(s.noise(700, 2600, 0.9) * s.swell(6, 0.6), 0.12, 41)
    return s.done()


def fly(rate: int) -> np.ndarray:
    """The ship's own flame."""
    s = Loop(rate, 4.0, 107)
    s.add(s.noise(260, 2200, 0.7) * (0.8 + 0.2 * s.tone(31.0)), 0.7, 37)
    s.add(s.noise(2400, 7000, 0.5) * s.swell(5, 0.3), 0.12, 23)
    s.add(sum(s.tone(C2 * k) * g for k, g in ((2, 1.0), (3, 0.5), (4, 0.3))) * s.swell(3, 0.2), 0.12, 61)
    return s.done()


PLACES = ("motel", "diner", "lanes", "lucky")         # a quarter of the yard for every five waves, or levels
BEDS = {"motel": motel, "diner": diner, "lanes": lanes, "lucky": lucky}
BED_LEVEL = {"motel": 0.17, "diner": 0.17, "lanes": 0.17, "lucky": 0.17}
# heard now and then: what, how loud, and the least and most seconds between
FAR = {"motel": ((("ne_drip", 0.3), ("ne_buzz", 0.24), ("ne_train", 0.26)), 6.0, 13.0),
       "diner": ((("ne_steam", 0.24), ("ne_can", 0.24), ("ne_cat", 0.2)), 6.0, 13.0),
       "lanes": ((("ne_ball", 0.3), ("ne_buzz", 0.24), ("ne_drip", 0.26)), 7.0, 14.0),
       "lucky": ((("ne_coin", 0.24), ("ne_cards", 0.26), ("ne_buzz", 0.24)), 6.0, 13.0)}


def place(level: float) -> str:
    """The quarter a wave, or a level of Survival, is played in."""
    return PLACES[max(0, int(level) - 1) // 5 % len(PLACES)]


def air(where: str) -> str:
    """The key of a quarter's bed."""
    return f"ne_air_{where}"


def loops() -> dict:
    """Every loop, by key: what ``Audio.loop`` and ``Audio.prepare_loops`` need. Four play at once, and five while one
    quarter gives way to the next."""
    return {**{air(key): make for key, make in BEDS.items()}, "ne_swarm": swarm, "ne_pull": pull, "ne_fly": fly}


# ---------------------------------------------------------------------------- notes
MINOR = (1.0, 1.2, 1.33, 1.5, 1.8, 2.0, 2.4)          # C E flat F G B flat, and on: gems that come one after another climb it
LETTER = (0.75, 0.89, 1.0, 1.12, 1.5)                 # G B flat C D G: a sign lights up, letter by letter
KIND = {"c": 1.0, "w": 0.84, "s": 0.75, "m": 1.33, "n": 0.63, "h": 0.5}       # each gas has its own pitch: big things are deep


def climb(n: int) -> float:
    """The pitch of the ``n``-th gem in a row: up the scale, and then about its top."""
    return MINOR[n] if n < len(MINOR) else MINOR[(-1, -2, -3, -2)[(n - len(MINOR) + 1) % 4]]


# ---------------------------------------------------------------------------- what tubes are made of
def _shards(s: Shot, rng, count: int, at: float, spread: float, lo: float, hi: float, gain: float, late: float = 1.6) -> Shot:
    """Splinters of glass on wet asphalt."""
    for _ in range(count):
        t = float(rng.random()) ** late
        s.knock(float(rng.uniform(lo, hi)), at + spread * t, gain * float(rng.uniform(0.3, 1.0)) * (1.0 - 0.7 * t), dsp.GLASS, float(rng.uniform(0.05, 0.16)), 0.16)
    return s


def _tube(s: Shot, rng, hz: float, sec: float, at: float, gain: float, attack: float = 0.01, fall: float | None = None) -> Shot:
    """Gas that is lit: the current buzzes in it."""
    n = dsp.samples(sec, s.sr)
    t = dsp.tvec(n, s.sr)
    body = dsp.bandpass(dsp.saw(np.full(n, hz), n, s.sr), hz * 6, s.sr, 0.7) + 0.5 * dsp.saw(np.full(n, hz * 1.004), n, s.sr, 0.3) * 0.4
    fizz = dsp.bandpass(dsp.noise(n, rng), 5200, s.sr, 0.8) * np.maximum(0.0, np.sin(TAU * hz * t)) ** 4
    env = dsp.perc(n, s.sr, attack, fall) if fall else dsp.adsr(n, s.sr, attack, sec * 0.3, 0.8, sec * 0.3)
    return s.put(dsp.lowpass(body + 1.1 * fizz, 7000, s.sr, 1) * env, at, gain)


def _tick(s: Shot, hz: float, at: float, gain: float) -> Shot:
    """A relay, or a starter: two thin tongues of steel."""
    return s.click(hz, at, gain, 0.006).knock(hz * 0.55, at, gain * 0.35, dsp.WOOD, 0.25, 0.05)


# ---------------------------------------------------------------------------- shots, and what they meet
def _shot(sr, rng, p):
    """A spark jumps off the nose. All edge and no weight: it is heard twelve times a second."""
    s = Shot(sr, rng, 0.1)
    s.click(4600 * p, 0.0, 0.5, 0.005).rush(6200 * p, 2300 * p, 0.07, 0.0, 0.8, 0.9, 0.06)
    s.tone(s.bend(C6 * 1.5 * p, C5 * 1.2 * p, 0.055, 0.6), 0.055, 0.0, 0.4, 0.0008, 0.026, ((1, 1.0), (2, 0.25)))
    return s.out, -33.0, 0.02


def _tink(sr, rng, p):
    """On glass that holds."""
    s = Shot(sr, rng, 0.22)
    s.knock(C6 * 1.2 * p, 0.0, 1.0, dsp.GLASS, 0.12, 0.2).click(3800 * p, 0.0, 0.5, 0.004)
    return s.out, -29.0, 0.06


def _clink(sr, rng, p):
    """On a link of the snake: steel, and it glances off."""
    s = Shot(sr, rng, 0.2)
    s.knock(880 * p, 0.0, 0.8, dsp.BELL, 0.07, 0.16).click(2600 * p, 0.0, 0.7, 0.006).rush(3200 * p, 5200 * p, 0.1, 0.01, 0.3, 1.2, 0.2)
    return s.out, -30.0, 0.05


def _rail(sr, rng, p):
    """On the frame round the field, and the pipe rings a little."""
    s = Shot(sr, rng, 0.35)
    s.knock(C4 * 1.5 * p, 0.0, 0.7, dsp.BELL, 0.16, 0.3).click(2100 * p, 0.0, 0.6, 0.006)
    return s.out, -34.0, 0.12


def _bulb(sr, rng, p):
    """One of the bulbs round a gravity well: a small, round bang."""
    s = Shot(sr, rng, 0.3)
    s.tone(s.bend(520 * p, 190 * p, 0.06), 0.06, 0.0, 1.0, 0.0008, 0.05).click(2800 * p, 0.0, 0.8, 0.008)
    _shards(s, rng, 5, 0.01, 0.14, 2600 * p, 5600 * p, 0.35)
    return s.out, -26.0, 0.08


# ---------------------------------------------------------------------------- tubes
def _strike(sr, rng, p):
    """Something is coming: a starter tries, and tries again."""
    s = Shot(sr, rng, 0.42)
    for at, g in ((0.0, 0.7), (0.11, 0.5), (0.19, 0.9)):
        _tick(s, 3300 * p, at, g)
        _tube(s, rng, C2 * 2 * p, 0.05, at + 0.004, 0.5 * g, 0.002, 0.03)
    return s.out, -31.0, 0.06


def _catch(sr, rng, p):
    """And the gas catches."""
    s = Shot(sr, rng, 0.4)
    _tick(s, 3000 * p, 0.0, 0.8)
    _tube(s, rng, C2 * 2 * p, 0.34, 0.01, 0.8, 0.006, 0.2)
    s.tone(s.bend(C5 * p, C5 * 1.5 * p, 0.2, 0.5), 0.2, 0.01, 0.3, 0.01, 0.14)
    return s.out, -28.0, 0.08


def _yawn(sr, rng, p):
    """A gravity well is about to open: everything leans towards it first."""
    s = Shot(sr, rng, 1.7)
    s.tone(s.bend(C2 * 2 * p, C2 * p, 1.5, 0.7, 0.2, 5.0), 1.5, 0.0, 1.0, 0.5, None, ((1, 1.0), (2, 0.5), (3, 0.22)))
    s.rush(240 * p, 1500 * p, 1.5, 0.0, 1.0, 0.9, 0.85)
    return s.out, -26.0, 0.2


def _pop(sr, rng, p):
    """A tube breaks, and its gas gets out."""
    s = Shot(sr, rng, 0.42)
    s.click(3400 * p, 0.0, 1.0, 0.007).tone(s.bend(430 * p, 120 * p, 0.09), 0.09, 0.0, 1.1, 0.0008, 0.06)
    s.rush(5200 * p, 900 * p, 0.2, 0.0, 0.8, 0.6, 0.05)
    _shards(s, rng, 8, 0.012, 0.26, 2100 * p, 5400 * p, 0.45)
    return s.out, -25.0, 0.08


def _smash(sr, rng, p):
    """A big one: thick glass, and steel behind it."""
    s = Shot(sr, rng, 0.8)
    s.click(2400 * p, 0.0, 1.0, 0.012).tone(s.bend(300 * p, 62 * p, 0.2, 0.6), 0.2, 0.0, 1.8, 0.001, 0.14)
    s.knock(420 * p, 0.0, 0.5, dsp.BELL, 0.2, 0.3).rush(4200 * p, 420 * p, 0.4, 0.0, 1.0, 0.6, 0.05)
    _shards(s, rng, 16, 0.015, 0.5, 1700 * p, 5000 * p, 0.5)
    return s.out, -22.0, 0.14


def _burst(sr, rng, p):
    """A gravity well lets go of all it had."""
    s = Shot(sr, rng, 2.0)
    s.tone(s.bend(190 * p, 31 * p, 0.9, 0.45), 0.9, 0.0, 2.4, 0.001, 0.6, ((1, 1.0), (2, 0.3))).click(1500 * p, 0.0, 1.2, 0.03)
    s.rush(3600 * p, 170 * p, 1.3, 0.0, 2.0, 0.5, 0.04).rush(500 * p, 4200 * p, 0.5, 0.05, 0.4, 0.8, 0.5)
    _shards(s, rng, 34, 0.02, 1.2, 1500 * p, 5200 * p, 0.55)
    for step in (0.5, 0.75, 1.2):
        s.knock(C5 * step * p, 0.01, 0.3, dsp.GLASS, 0.9, 1.4)
    return s.out, -18.0, 0.3


def _shut(sr, rng, p):
    """Or it closes by itself, and takes the sound with it."""
    s = Shot(sr, rng, 0.9)
    n = dsp.samples(0.62, sr)
    k = np.linspace(0.0, 1.0, n) ** 2.4
    s.put(dsp.bandpass(dsp.noise(n, rng, "pink") * 2.5, dsp.glide(260 * p, 2600 * p, n), sr, 0.8) * k, 0.0, 1.0)
    s.tone(s.bend(C2 * p, C2 * 5 * p, 0.62, 2.0), 0.62, 0.0, 0.7, 0.3, None, ((1, 1.0), (2, 0.4)))
    s.click(900 * p, 0.63, 0.9, 0.012).tone(s.bend(170 * p, 60 * p, 0.12), 0.12, 0.63, 1.0, 0.001, 0.1)
    return s.out, -25.0, 0.16


def _link(sr, rng, p):
    """A link of the snake goes out after its head."""
    s = Shot(sr, rng, 0.2)
    s.tone(s.bend(700 * p, 240 * p, 0.05), 0.05, 0.0, 0.9, 0.0008, 0.035).click(3000 * p, 0.0, 0.6, 0.005)
    _shards(s, rng, 3, 0.006, 0.1, 2600 * p, 5200 * p, 0.4)
    return s.out, -31.0, 0.06


def _gulp(sr, rng, p):
    """A gravity well has eaten something."""
    s = Shot(sr, rng, 0.45)
    s.tone(s.bend(420 * p, 70 * p, 0.3, 0.7), 0.3, 0.0, 1.2, 0.008, 0.2, ((1, 1.0), (2, 0.35))).rush(1600 * p, 260 * p, 0.3, 0.0, 0.7, 0.8, 0.2)
    return s.out, -28.0, 0.1


# ---------------------------------------------------------------------------- your ship
def _gem(sr, rng, p):
    """Lime glass, and a note. The next one is higher."""
    s = Shot(sr, rng, 0.3)
    s.knock(C6 * p, 0.0, 0.9, dsp.GLASS, 0.18, 0.26).knock(C6 * 2 * p, 0.0, 0.2, dsp.GLASS, 0.1, 0.2)
    return s.out, -31.0, 0.1


def _step(sr, rng, p):
    """Ten of them: everything counts for more."""
    s = Shot(sr, rng, 0.7)
    for k, step in enumerate((1.0, 1.5, 2.0)):
        s.knock(C5 * step * p, 0.045 * k, 0.8 - 0.1 * k, dsp.GLASS, 0.4, 0.55)
    s.tone(C5 * p, 0.4, 0.05, 0.16, 0.02, 0.3, ((1, 1.0), (2, 0.4), (3, 0.2)))
    return s.out, -27.0, 0.16


def _bomb(sr, rng, p):
    """All the current of the yard, at once."""
    s = Shot(sr, rng, 2.2)
    s.tone(s.bend(150 * p, 29 * p, 1.2, 0.5), 1.2, 0.0, 3.0, 0.002, 0.8, ((1, 1.0), (2, 0.35), (3, 0.12))).click(1100 * p, 0.0, 1.4, 0.04)
    s.rush(7200 * p, 210 * p, 1.5, 0.0, 2.4, 0.5, 0.03)
    _tube(s, rng, C2 * p, 0.7, 0.0, 1.0, 0.002, 0.4)
    _shards(s, rng, 26, 0.08, 1.4, 1800 * p, 5600 * p, 0.35, 1.0)
    return s.out, -17.0, 0.35


def _empty(sr, rng, p):
    """There is no bomb left. The switch works, and that is all."""
    s = Shot(sr, rng, 0.2)
    _tick(s, 1500 * p, 0.0, 1.0)
    _tick(s, 1100 * p, 0.07, 0.7)
    return s.out, -27.0, 0.03


def _lost(sr, rng, p):
    """Your ship breaks, and its light goes with it."""
    s = Shot(sr, rng, 2.0)
    s.click(2000 * p, 0.0, 1.3, 0.02).tone(s.bend(240 * p, 40 * p, 0.6, 0.5), 0.6, 0.0, 2.0, 0.001, 0.4).rush(5200 * p, 240 * p, 0.9, 0.0, 1.6, 0.5, 0.03)
    _shards(s, rng, 30, 0.02, 1.0, 1900 * p, 6000 * p, 0.6)
    n = dsp.samples(1.3, sr)                         # the hum of a tube that nobody feeds any more
    down = dsp.glide(C4 * p, C2 * 0.6 * p, n, 0.8)
    s.put(dsp.lowpass(dsp.saw(down, n, sr), dsp.glide(2600, 160, n), sr, 1) * np.linspace(1.0, 0.0, n) ** 1.4, 0.05, 0.7)
    return s.out, -18.0, 0.25


def _back(sr, rng, p):
    """And another takes its place."""
    s = Shot(sr, rng, 1.2)
    n = dsp.samples(0.6, sr)
    up = dsp.glide(C2 * 2 * p, C4 * 2 * p, n, 1.4)
    s.put(dsp.lowpass(dsp.saw(up, n, sr), dsp.glide(300, 3800, n), sr, 1) * np.linspace(0.0, 1.0, n) ** 1.5, 0.0, 0.5)
    s.rush(500 * p, 4600 * p, 0.6, 0.0, 0.8, 0.7, 0.9)
    for step in (1.0, 1.5, 2.0):
        s.knock(C5 * step * p, 0.58, 0.6, dsp.GLASS, 0.4, 0.55)
    return s.out, -25.0, 0.2


def _gift(sr, rng, p):
    """A bomb, or a ship, for so many points."""
    s = Shot(sr, rng, 1.1)
    for k, step in enumerate((1.0, 1.2, 1.5, 2.0, 2.4)):
        s.knock(C5 * step * p, 0.07 * k, 0.8, dsp.GLASS, 0.45, 0.6)
    s.tone(C4 * p, 0.9, 0.1, 0.2, 0.05, 0.7, ((1, 1.0), (2, 0.5), (3, 0.3)))
    return s.out, -25.0, 0.2


def _best(sr, rng, p):
    """More than ever before: up the whole chord, over a tube that lights."""
    s = Shot(sr, rng, 1.8)
    for k, step in enumerate((1.0, 1.2, 1.5, 2.0, 2.4, 3.0, 4.0)):
        s.knock(C5 * step * p, 0.075 * k, 0.75 + 0.06 * k, dsp.GLASS, 0.6, 0.6)
    for step, g in ((1.0, 0.2), (1.5, 0.14), (2.4, 0.1)):
        s.tone(C4 * step * p, 1.3, 0.35, g, 0.12, 0.9, ((1, 1.0), (2, 0.5), (3, 0.3)))
    return s.out, -24.0, 0.25


# ---------------------------------------------------------------------------- the current
def _letter(sr, rng, p):
    """One more letter of the sign: a relay, and as much gas as a letter holds."""
    s = Shot(sr, rng, 1.5)
    _tick(s, 1700 * p, 0.0, 1.0)
    for at, sec, g in ((0.03, 0.05, 0.5), (0.14, 0.04, 0.4)):
        _tube(s, rng, C2 * 2, sec, at, g, 0.003, 0.04)
    _tube(s, rng, C2 * 2, 0.9, 0.24, 0.7, 0.01, 0.6)
    s.knock(C5 * p, 0.24, 0.8, dsp.GLASS, 0.7, 1.1).knock(C4 * p, 0.24, 0.5, dsp.BELL, 0.5, 0.9)
    return s.out, -25.0, 0.25


def _sign(sr, rng, p):
    """All five. For a moment the sign says again what it used to say."""
    s = Shot(sr, rng, 2.4)
    for k, step in enumerate((*LETTER, 2.0)):
        s.knock(C5 * step * p, 0.08 * k, 0.8, dsp.GLASS, 0.9, 1.5).knock(C4 * step * p, 0.08 * k, 0.4, dsp.BELL, 0.6, 1.1)
    for step in (0.5, 0.75, 1.0, 1.2, 1.5):
        s.tone(C4 * step * p, 1.7, 0.3, 0.16, 0.2, 1.4, ((1, 1.0), (2, 0.45), (3, 0.2)))
    _tube(s, rng, C2 * 2, 1.4, 0.3, 0.6, 0.1, 1.1)
    return s.out, -22.0, 0.3


def _off(sr, rng, p):
    """Somebody throws the switch, and the hum runs down."""
    s = Shot(sr, rng, 1.3)
    s.click(900 * p, 0.0, 1.2, 0.018).knock(170 * p, 0.0, 1.0, dsp.WOOD, 1.0, 0.2).tone(s.bend(130 * p, 48 * p, 0.16), 0.16, 0.0, 1.4, 0.001, 0.14)
    n = dsp.samples(0.9, sr)
    s.put(dsp.lowpass(dsp.saw(dsp.glide(C2 * 2 * p, C2 * 0.5 * p, n, 0.7), n, sr), dsp.glide(1500, 110, n), sr, 1) * np.linspace(1.0, 0.0, n) ** 1.3, 0.01, 0.7)
    return s.out, -21.0, 0.35


def _on(sr, rng, p):
    """And another one: relays from one end of the yard to the other, and it hums again."""
    s = Shot(sr, rng, 1.7)
    s.click(1000 * p, 0.0, 1.0, 0.016).knock(200 * p, 0.0, 0.8, dsp.WOOD, 0.9, 0.18)
    for k in range(5):
        _tick(s, (1500 + 160 * k) * p, 0.12 + 0.13 * k + 0.02 * float(rng.random()), 0.7)
        _tube(s, rng, C2 * 2, 0.08, 0.13 + 0.13 * k, 0.5, 0.003, 0.06)
    n = dsp.samples(1.2, sr)
    s.put(dsp.lowpass(dsp.saw(dsp.glide(C2 * 0.5 * p, C2 * 2 * p, n, 0.5), n, sr), dsp.glide(120, 1400, n), sr, 1) * np.sin(np.linspace(0, math.pi, n)) ** 0.8, 0.1, 0.55)
    return s.out, -23.0, 0.3


def _wave(sr, rng, p):
    """The next wave: two notes, and be ready."""
    s = Shot(sr, rng, 0.9)
    for at, step, g in ((0.0, 0.75, 0.7), (0.16, 1.0, 1.0)):
        s.knock(C5 * step * p, at, g, dsp.GLASS, 0.5, 0.65).tone(C4 * step * p, 0.4, at, 0.3 * g, 0.01, 0.3, ((1, 1.0), (2, 0.5), (3, 0.3)))
    return s.out, -26.0, 0.2


# ---------------------------------------------------------------------------- now and then, in the yard
def _drip(sr, rng, p):
    """The sign is still dripping."""
    s = Shot(sr, rng, 0.9)
    for at, g in ((0.0, 1.0), (0.23, 0.45), (0.37, 0.25)):
        s.tone(s.bend(780 * p, 1420 * p, 0.05), 0.05, at, g, 0.002, 0.045)
    return s.out, -30.0, 0.6


def _buzz(sr, rng, p):
    """A letter that nobody has asked for years tries once more."""
    s = Shot(sr, rng, 1.5)
    at = 0.0
    for sec in (0.05, 0.09, 0.04, 0.42, 0.06, 0.03):
        _tick(s, 2600 * p, at, 0.6)
        _tube(s, rng, C2 * 2 * p, sec + 0.02, at, 0.9, 0.003)
        at += sec + float(rng.uniform(0.05, 0.16))
    return s.out, -31.0, 0.2


def _train(sr, rng, p):
    """A late train, on the other side of the wall."""
    s = Shot(sr, rng, 5.2)
    s.rush(150 * p, 330 * p, 5.0, 0.0, 2.2, 0.6, 0.5).rush(700 * p, 1600 * p, 4.4, 0.3, 0.35, 0.6, 0.5)
    for k in range(9):                               # over the joints, two and two
        at = 0.45 + 0.48 * k
        g = math.sin(math.pi * (at + 0.2) / 5.2)
        for late in (0.0, 0.13):
            s.knock(150 * p, at + late, 0.8 * g, dsp.WOOD, 1.2, 0.2).click(700 * p, at + late, 0.5 * g, 0.02)
    return s.dark(1800).out, -29.0, 0.6


def _steam(sr, rng, p):
    """Something under the kitchen lets go of its steam."""
    s = Shot(sr, rng, 2.0)
    s.rush(2600 * p, 4800 * p, 1.8, 0.0, 1.4, 0.5, 0.14).rush(700 * p, 480 * p, 1.6, 0.0, 0.6, 0.7, 0.1).click(1200 * p, 0.0, 0.5, 0.01)
    return s.out, -31.0, 0.2


def _can(sr, rng, p):
    """The wind has found an empty can."""
    s = Shot(sr, rng, 2.1)
    at, gap = 0.0, 0.1
    while at < 1.8:
        g = (1.0 - at / 2.1) * float(rng.uniform(0.4, 1.0))
        s.knock(float(rng.uniform(1180, 1420)) * p, at, g, dsp.BELL, 0.09, 0.16).click(float(rng.uniform(2200, 3600)) * p, at, 0.5 * g, 0.006)
        at += gap * float(rng.uniform(0.7, 1.4))
        gap *= 1.09
    return s.out, -32.0, 0.2


def _cat(sr, rng, p):
    """She lives here."""
    s = Shot(sr, rng, 1.0)
    n = dsp.samples(0.62, sr)
    k = np.linspace(0.0, 1.0, n)
    f = (470.0 + 260.0 * np.sin(math.pi * np.minimum(1.0, k * 1.25)) ** 1.2 - 90.0 * k) * p * (1.0 + 0.012 * np.sin(TAU * 6.5 * dsp.tvec(n, sr)))
    v = dsp.saw(f, n, sr)
    mouth = np.sin(math.pi * np.minimum(1.0, k * 1.15)) ** 0.8                                        # it opens, and closes again
    voice = dsp.bandpass(v, 650 + 650 * mouth, sr, 2.2) + 0.7 * dsp.bandpass(v, 1700 + 900 * mouth, sr, 3.0) + 0.12 * dsp.bandpass(dsp.noise(n, rng), 3400, sr, 1.0)
    s.put(voice * np.sin(math.pi * k) ** 0.7)
    return s.out, -33.0, 0.3


def _ball(sr, rng, p):
    """A ball that nobody has thrown runs down its lane, and gets all of them."""
    s = Shot(sr, rng, 3.4)
    s.rush(130 * p, 210 * p, 2.0, 0.0, 2.6, 0.7, 0.8).rush(420 * p, 700 * p, 2.0, 0.0, 0.7, 0.8, 0.8)
    for k in range(14):
        at = 1.86 + 0.62 * float(rng.random()) ** 2.0
        s.knock(float(rng.uniform(820, 1500)) * p, at, float(rng.uniform(0.5, 1.1)) * (1.0 if k < 6 else 0.55), dsp.WOOD, 0.9, 0.14)
    s.click(1500 * p, 1.86, 1.4, 0.02)
    return s.out, -28.0, 0.5


def _coin(sr, rng, p):
    """A coin turns on its edge, faster and faster, and lies down."""
    s = Shot(sr, rng, 1.9)
    s.knock(2790 * p, 0.0, 1.0, dsp.BELL, 0.22, 0.4)
    at, gap = 0.16, 0.13
    while gap > 0.012 and at < 1.7:
        s.knock(float(rng.uniform(2600, 2900)) * p, at, 0.35 * (gap / 0.13) ** 0.5, dsp.BELL, 0.1, 0.12)
        at += gap
        gap *= 0.9
    return s.out, -33.0, 0.25


def _cards(sr, rng, p):
    """Somebody's whole hand goes over the asphalt."""
    s = Shot(sr, rng, 1.9)
    s.rush(320 * p, 1300 * p, 1.8, 0.0, 0.8, 0.6, 0.45)
    for _ in range(26):
        at = 0.1 + 1.5 * float(rng.random())
        s.rush(float(rng.uniform(1800, 3400)) * p, float(rng.uniform(2600, 5200)) * p, 0.035, at, 1.1 * math.sin(math.pi * at / 1.75), 0.8, 0.3)
    return s.out, -32.0, 0.12


SHOTS = {
    "ne_shot": _shot, "ne_tink": _tink, "ne_clink": _clink, "ne_rail": _rail, "ne_bulb": _bulb,
    "ne_strike": _strike, "ne_catch": _catch, "ne_yawn": _yawn, "ne_pop": _pop, "ne_smash": _smash, "ne_burst": _burst, "ne_shut": _shut, "ne_link": _link,
    "ne_gulp": _gulp, "ne_gem": _gem, "ne_step": _step, "ne_bomb": _bomb, "ne_empty": _empty, "ne_lost": _lost, "ne_back": _back, "ne_gift": _gift,
    "ne_best": _best,
    "ne_letter": _letter, "ne_sign": _sign, "ne_off": _off, "ne_on": _on, "ne_wave": _wave,
    "ne_drip": _drip, "ne_buzz": _buzz, "ne_train": _train, "ne_steam": _steam, "ne_can": _can, "ne_cat": _cat, "ne_ball": _ball, "ne_coin": _coin,
    "ne_cards": _cards}
SOON = ("ne_shot", "ne_pop", "ne_tink", "ne_gem", "ne_strike", "ne_catch", "ne_smash", "ne_lost", "ne_bomb")       # heard within moments: made before the game opens

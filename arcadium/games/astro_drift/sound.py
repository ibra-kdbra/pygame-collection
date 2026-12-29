"""Astro Drift's sounds, made in code.

There is nothing to hear out here. What you hear is your tug: its hull, which passes every knock on to the seat, and its old
radio, which makes something for the ear out of whatever the worlds give off.

- **What the radio picks up from each world** (``BEDS``), a seamless loop, and now and then something over it (``FAR``).
- **The tug**: ``ad_burn`` is its engine and ``ad_jets`` the gas that turns it; shots, hyperspace, a ship lost and the next one.
- **Saucers** have a voice each, so you know which of them it is before you look: ``ad_big`` rocks between two low notes and
  ``ad_small`` runs up and down a high one, like a wet finger on a glass.
- **Rocks**: each place has its own stone (``CRUSTS``), deep when it is large and high when it is small. When the last of a rock
  goes, its heart rings, and hearts that ring one after another climb a scale.
- **The field**: two notes of a heart that beats faster as it empties, the next wave on its way up, and the flight to another place.

The music is in E minor, so everything with a pitch is tuned to that key. Loops never click where they repeat (see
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
E2 = 82.407
E3, E4, E5, E6 = E2 * 2, E2 * 4, E2 * 8, E2 * 16
STAY = 3                                             # waves in each place


# ---------------------------------------------------------------------------- what the radio picks up
def _carrier(s: Loop, level: float, seed_pan: float = 0.2) -> None:
    """The radio itself: a little hiss, and the set's own two notes, hardly there."""
    s.add(s.noise(900, 4200, 0.5) * s.swell(3, 0.35), level, 37, seed_pan)
    s.add(s.tone(E3) * s.swell(1, 0.3) + 0.5 * s.tone(E3 * 1.5) * s.swell(2, 0.5), level * 0.9, 61, -seed_pan)


def rings(rate: int) -> np.ndarray:
    """A great slow chord from the giant, and its ring under it: a road of gravel without an end."""
    s = Loop(rate, 14.0, 301)
    _carrier(s, 0.09)
    for hz, times, pan in ((E2, 1, -0.1), (E2 * 1.5, 2, 0.4), (E3 * 1.2, 3, -0.45), (E3 * 1.5, 1, 0.3), (E4, 2, -0.2)):
        s.add((s.tone(hz) + s.tone(hz + 0.29) + 0.3 * s.tone(hz * 2)) * s.swell(times, 0.85, 1.6), 0.16, 53, pan)
    s.add(s.noise(700, 3600, 0.7) * s.specks(420, 0.01, 0.05, 2.2), 0.34, 43, 0.15)
    s.add(s.noise(45, 220, 1.0) * s.swell(1, 0.4), 0.4, 89)
    return s.done()


def thaw(rate: int) -> np.ndarray:
    """Northern lights: they hiss and sing, very high, over ice that is never quite still."""
    s = Loop(rate, 14.0, 302)
    _carrier(s, 0.06)
    s.add(s.noise(1500, 6500, 0.5) * s.swell(1, 0.8, 1.7) * s.swell(9, 0.4), 0.30, 47, -0.3)
    s.add(s.noise(500, 1900, 0.8) * s.swell(2, 0.8, 1.6), 0.26, 71, 0.35)
    for hz, times, pan in ((E5 * 1.5, 3, 0.5), (E6, 2, -0.5), (E6 * 1.125, 5, 0.2), (E5, 1, -0.2)):
        s.add((s.tone(hz) + s.tone(hz + 0.43)) * s.swell(times, 0.97, 2.4), 0.045, 41, pan)
    s.add(s.noise(48, 170, 0.8) * s.swell(1, 0.7, 1.8), 0.42, 97)
    return s.done()


def forge(rate: int) -> np.ndarray:
    """A world that has not cooled down yet. It mutters, and spits."""
    s = Loop(rate, 14.0, 303)
    _carrier(s, 0.06)
    s.add(s.noise(36, 190, 0.9) * s.swell(3, 0.45) * s.swell(5, 0.3), 0.9, 101)
    s.add(s.noise(170, 700, 1.0) * s.swell(2, 0.7, 1.4), 0.30, 67, -0.25)
    s.add(s.noise(900, 5200, 0.5) * s.specks(150, 0.01, 0.06, 3.0), 0.55, 29, 0.25)
    s.add((s.tone(E2 / 2, 0.8, 5) + 0.6 * s.tone(E2, 0.8, 3) + 0.3 * s.tone(E2 * 1.5)) * s.swell(1, 0.4), 0.2, 59)
    return s.done()


def reef(rate: int) -> np.ndarray:
    """A storm as wide as a world, heard through a wall, and something in it that whistles to itself."""
    s = Loop(rate, 14.0, 304)
    _carrier(s, 0.06)
    s.add(s.noise(90, 520, 0.9) * s.swell(1, 0.55) * s.swell(4, 0.35), 0.75, 83)
    s.add(s.noise(560, 760, 0.0) * s.swell(2, 0.95, 2.2), 0.13, 53, 0.4)
    s.add(s.noise(1050, 1260, 0.0) * s.swell(3, 0.96, 2.6), 0.07, 37, -0.4)
    for hz, count, pan in ((E4 * 1.5, 16, -0.5), (E5, 12, 0.5), (E5 * 1.2, 9, 0.1)):               # small things, all talking at once
        s.add(s.tone(hz, 3.0, 70) * s.specks(count, 0.05, 0.16, 0.8), 0.06, 31, pan)
    s.add((s.tone(E2) + s.tone(E2 * 1.5 + 0.2)) * s.swell(1, 0.5), 0.13, 73)
    return s.done()


def home(rate: int) -> np.ndarray:
    """Home, just before everybody gets up: a warm chord, and far too many stations at once to make out any of them."""
    s = Loop(rate, 14.0, 305)
    _carrier(s, 0.05)
    for hz, times, pan in ((E3 * 1.2, 1, -0.3), (E3 * 1.5, 2, 0.35), (E3 * 1.8, 3, -0.1), (E4 * 1.2, 2, 0.2), (E2 * 1.2, 1, 0.0)):       # G B D G
        s.add((s.tone(hz) + s.tone(hz + 0.21) + 0.25 * s.tone(hz * 2)) * s.swell(times, 0.7, 1.4), 0.15, 47, pan)
    talk = s.swell(11, 0.9, 1.5) * s.swell(29, 0.8) * s.swell(47, 0.5)
    s.add(s.noise(420, 900, 0.3) * talk, 0.11, 43, -0.45)
    s.add(s.noise(1200, 2300, 0.3) * np.roll(talk, s.n // 3), 0.07, 31, 0.45)
    s.add(s.noise(60, 260, 0.9) * s.swell(1, 0.4), 0.22, 91)
    return s.done()


# ---------------------------------------------------------------------------- what goes on and on
def burn(rate: int) -> np.ndarray:
    """Your engine, through the seat of your trousers."""
    s = Loop(rate, 4.0, 306)
    s.add(s.noise(45, 420, 0.8) * (0.82 + 0.18 * s.tone(23.0)), 1.0, 61)
    s.add(s.noise(420, 2600, 0.8) * (0.85 + 0.15 * s.tone(37.0)) * s.swell(3, 0.25), 0.42, 37)
    s.add(sum(s.tone(E2 * k) * g for k, g in ((0.5, 1.0), (1, 0.8), (1.5, 0.35), (2, 0.25))) * s.swell(5, 0.2), 0.22, 53)
    return s.done()


def jets(rate: int) -> np.ndarray:
    """Cold gas out of a small hole."""
    s = Loop(rate, 3.0, 307)
    s.add(s.noise(1900, 8200, 0.35) * (0.88 + 0.12 * s.tone(19.0)), 1.0, 23)
    s.add(s.noise(700, 1900, 0.6), 0.18, 41)
    return s.done()


def _voice(s: Loop, low: float, high: float, times: int, shape: float) -> np.ndarray:
    """A note that swings between two pitches ``times`` a loop, and is where it began when the loop is over."""
    hz = low * (high / low) ** (0.5 + 0.5 * np.tanh(shape * np.sin(TAU * times * s.t)) / math.tanh(shape))
    turns = np.cumsum(hz) / s.rate
    turns *= round(turns[-1]) / turns[-1]
    return turns


def big(rate: int) -> np.ndarray:
    """The large saucer: old brass, rocking between two low notes. It has all the time in the world."""
    s = Loop(rate, 4.0, 308)
    turns = _voice(s, E3, E3 * 1.2, 6, 2.2)
    s.add(sum(np.sin(TAU * turns * k) * g for k, g in ((1, 1.0), (2, 0.5), (3, 0.42), (5, 0.16), (7, 0.07))) * (0.7 + 0.3 * s.tone(12.0)), 0.7, 47)
    s.add(np.sin(TAU * turns * 0.5), 0.3, 67)
    s.add(s.noise(300, 1400, 0.8) * (0.5 + 0.5 * s.tone(12.0)), 0.12, 31)
    return s.done()


def small(rate: int) -> np.ndarray:
    """And the small one: thin, quick and high. This one means it."""
    s = Loop(rate, 4.0, 309)
    turns = _voice(s, E5, E5 * 1.5, 14, 0.6)
    s.add(sum(np.sin(TAU * turns * k) * g for k, g in ((1, 1.0), (2, 0.28), (3, 0.14))) * (0.75 + 0.25 * s.tone(28.0)), 0.7, 29)
    s.add(np.sin(TAU * turns * 0.5) * s.swell(14, 0.5), 0.2, 43)
    s.add(s.noise(2600, 6400, 0.5) * s.swell(28, 0.7), 0.05, 19)
    return s.done()


PLACES = ("rings", "thaw", "forge", "reef")          # three waves in each, and round again; Zen stays at home
BEDS = {"rings": rings, "thaw": thaw, "forge": forge, "reef": reef, "home": home}
BED_LEVEL = {"rings": 0.17, "thaw": 0.17, "forge": 0.17, "reef": 0.17, "home": 0.16}
CRUSTS = {"rings": "ad_stone", "thaw": "ad_ice", "forge": "ad_basalt", "reef": "ad_moss", "home": "ad_iron"}          # what its rocks sound like when they break
# heard now and then: what, how loud, and the least and most seconds between
FAR = {"rings": ((("ad_grains", 0.26), ("ad_train", 0.28), ("ad_whistler", 0.24)), 7.0, 14.0),
       "thaw": ((("ad_crack", 0.28), ("ad_geyser", 0.24), ("ad_comet", 0.24)), 7.0, 14.0),
       "forge": ((("ad_erupt", 0.3), ("ad_bolt", 0.24), ("ad_slag", 0.24)), 7.0, 14.0),
       "reef": ((("ad_song", 0.28), ("ad_storm", 0.28), ("ad_spores", 0.22)), 7.0, 14.0),
       "home": ((("ad_beep", 0.2), ("ad_rocket", 0.26), ("ad_voice", 0.2)), 8.0, 16.0)}

# from where those come that belong to the world below, which is not everywhere in the picture (-1: left, 1: right)
WHERE = {"ad_whistler": (0.25, 0.85), "ad_crack": (-0.85, 0.25), "ad_geyser": (-0.85, 0.25), "ad_erupt": (-0.8, 0.4), "ad_bolt": (-0.8, 0.4), "ad_storm": (-0.45, 0.85)}


def place(wave: float, zen: bool = False) -> str:
    """The place a wave is flown in."""
    return "home" if zen else PLACES[max(0, int(wave) - 1) // STAY % len(PLACES)]


def air(where: str) -> str:
    """The key of what the radio picks up there."""
    return f"ad_air_{where}"


def loops() -> dict:
    """Every loop, by key: what ``Audio.loop`` and ``Audio.prepare_loops`` need. No more than five play at once: a place, or two
    of them on the way from one to the other, when no saucer is about."""
    return {**{air(key): make for key, make in BEDS.items()}, "ad_burn": burn, "ad_jets": jets, "ad_big": big, "ad_small": small}


# ---------------------------------------------------------------------------- notes
MINOR = (1.0, 1.2, 1.33, 1.5, 1.8, 2.0, 2.4)          # E G A B D, and on: hearts that ring one after another climb it
STEPS = (0.75, 0.9, *MINOR)                           # and Zen's multiplier, from two notes lower: every whole number from 2 to 10
SIZE = (0.64, 1.0, 1.5)                               # rocks: large, middling, small


def climb(n: int) -> float:
    """The pitch of the ``n``-th heart in a row: up the scale, and then about its top."""
    return MINOR[n] if n < len(MINOR) else MINOR[(-1, -2, -3, -2)[(n - len(MINOR) + 1) % 4]]


# ---------------------------------------------------------------------------- the tug
def _fire(sr, rng, p):
    """A tight blue spark. All edge and no weight: it is heard six times a second."""
    s = Shot(sr, rng, 0.16)
    s.click(3600 * p, 0.0, 0.6, 0.006).rush(5200 * p, 1500 * p, 0.1, 0.0, 0.6, 0.9, 0.06)
    s.tone(s.bend(E6 * 1.2 * p, E4 * 1.5 * p, 0.11, 1.8), 0.11, 0.0, 0.7, 0.0008, 0.06, ((1, 1.0), (2, 0.35), (3, 0.12)))
    return s.out, -30.0, 0.05


def _kick(sr, rng, p):
    """The engine catches."""
    s = Shot(sr, rng, 0.4)
    s.tone(s.bend(120 * p, 52 * p, 0.16, 1.6), 0.16, 0.0, 1.4, 0.004, 0.12).rush(1800 * p, 320 * p, 0.32, 0.0, 1.0, 0.7, 0.12)
    return s.out, -31.0, 0.05


def _near(sr, rng, p):
    """A rock goes by, close enough for the hull to hear."""
    s = Shot(sr, rng, 0.6)
    s.rush(190 * p, 110 * p, 0.55, 0.0, 2.4, 0.8, 0.45).rush(900 * p, 420 * p, 0.45, 0.04, 0.6, 0.8, 0.42)
    return s.out, -27.0, 0.05


def _jump(sr, rng, p):
    """Everything goes into one point, and you with it."""
    s = Shot(sr, rng, 0.75)
    s.tone(s.bend(E3 * p, E6 * p, 0.5, 0.45, 0.35, 18.0), 0.5, 0.0, 0.9, 0.05, None, ((1, 1.0), (1.5, 0.4), (2, 0.35)))
    s.rush(260 * p, 6200 * p, 0.52, 0.0, 1.5, 0.7, 0.9).click(2600 * p, 0.5, 1.0, 0.012)
    return s.out, -23.0, 0.2


def _arrive(sr, rng, p):
    """And out of it again, somewhere."""
    s = Shot(sr, rng, 0.9)
    s.tone(s.bend(170 * p, 58 * p, 0.2, 1.7), 0.2, 0.0, 1.8, 0.001, 0.15).rush(6400 * p, 480 * p, 0.5, 0.0, 1.4, 0.6, 0.05)
    for step, g in ((1.0, 0.7), (1.5, 0.5), (2.0, 0.4)):
        s.knock(E5 * step * p, 0.01, g, dsp.GLASS, 0.5, 0.7)
    return s.out, -23.0, 0.25


def _ready(sr, rng, p):
    """The drive has got its breath back."""
    s = Shot(sr, rng, 0.45)
    s.knock(E5 * p, 0.0, 0.6, dsp.GLASS, 0.25, 0.35).knock(E5 * 1.5 * p, 0.07, 0.7, dsp.GLASS, 0.3, 0.36)
    return s.out, -34.0, 0.1


def _wait(sr, rng, p):
    """It has not. A relay says so."""
    s = Shot(sr, rng, 0.2)
    for at, hz, g in ((0.0, 1500, 1.0), (0.07, 1100, 0.7)):
        s.click(hz * p, at, g, 0.006).knock(hz * 0.4 * p, at, 0.5 * g, dsp.WOOD, 0.3, 0.06)
    return s.out, -28.0, 0.03


def _lost(sr, rng, p):
    """Your hull gives, all at once; and then there is only the radio left."""
    s = Shot(sr, rng, 2.2)
    s.click(1700 * p, 0.0, 1.4, 0.03).tone(s.bend(210 * p, 36 * p, 0.7, 1.8), 0.7, 0.0, 2.4, 0.001, 0.45).rush(4600 * p, 190 * p, 1.1, 0.0, 2.0, 0.5, 0.03)
    for _ in range(16):
        t = float(rng.random()) ** 1.7
        s.knock(float(rng.uniform(240, 1500)) * p, 0.02 + 1.1 * t, 0.7 * (1 - 0.7 * t), dsp.BELL, 0.18, 0.3)
    s.tone(s.bend(E5 * p, E3 * p, 1.2, 0.9, 0.5, 7.0), 1.2, 0.25, 0.35, 0.02, 0.9, ((1, 1.0), (2, 0.3)))
    return s.out, -18.0, 0.25


def _back(sr, rng, p):
    """The next tug drops out of the dark, with its lamps on."""
    s = Shot(sr, rng, 0.95)
    s.rush(600 * p, 4200 * p, 0.2, 0.0, 1.2, 0.7, 0.85).tone(s.bend(130 * p, 60 * p, 0.14, 1.6), 0.14, 0.16, 1.2, 0.001, 0.12)
    for step in (1.0, 1.5, 2.0):
        s.knock(E5 * step * p, 0.16, 0.6, dsp.GLASS, 0.4, 0.6)
    s.rush(2600 * p, 500 * p, 0.45, 0.17, 0.5, 0.7, 0.06)
    return s.out, -25.0, 0.2


# ---------------------------------------------------------------------------- rocks
def _body(s: Shot, rng, p, deep: float, gravel: int, lo: float, hi: float, kind, ring: float) -> Shot:
    """What every stone does: it cracks, it thumps, and what comes off patters on the hull."""
    s.click(1500 * p, 0.0, 1.2, 0.016).tone(s.bend(deep * 2.4 * p, deep * p, 0.16, 1.7), 0.16, 0.0, 2.0, 0.001, 0.12)
    for _ in range(gravel):
        t = float(rng.random()) ** 1.8
        s.knock(float(rng.uniform(lo, hi)) * p, 0.012 + 0.42 * t, float(rng.uniform(0.3, 1.0)) * (1 - 0.7 * t), kind, ring, 0.16)
    return s


def _stone(sr, rng, p):
    """The Rings: dry sandstone, and it goes to gravel."""
    s = _body(Shot(sr, rng, 0.75), rng, p, 74, 18, 420, 1500, dsp.WOOD, 0.35)
    return s.rush(1900 * p, 380 * p, 0.45, 0.0, 1.3, 0.6, 0.06).out, -23.0, 0.12


def _ice(sr, rng, p):
    """The Thaw: a clear, bright crack that runs."""
    s = _body(Shot(sr, rng, 0.8), rng, p, 96, 20, 1500, 5200, dsp.GLASS, 0.12)
    s.tone(s.bend(2900 * p, 700 * p, 0.12, 2.2), 0.12, 0.0, 0.5, 0.0008, 0.07).rush(6000 * p, 1600 * p, 0.35, 0.0, 0.8, 0.7, 0.05)
    return s.out, -23.0, 0.18


def _basalt(sr, rng, p):
    """The Forge: heavy, dull, and hot inside: it hisses."""
    s = _body(Shot(sr, rng, 1.0), rng, p, 58, 12, 260, 900, dsp.WOOD, 0.5)
    return s.rush(2600 * p, 5200 * p, 0.8, 0.03, 0.9, 0.5, 0.15).rush(900 * p, 200 * p, 0.5, 0.0, 1.4, 0.6, 0.05).out, -23.0, 0.12


def _moss(sr, rng, p):
    """The Reef: hollow, like something that used to be alive."""
    s = _body(Shot(sr, rng, 0.9), rng, p, 82, 12, 500, 1700, dsp.WOOD, 0.6)
    s.knock(E3 * 1.5 * p, 0.0, 1.0, dsp.WOOD, 2.0, 0.5).knock(E4 * 1.2 * p, 0.03, 0.5, dsp.WOOD, 1.6, 0.4).rush(1500 * p, 500 * p, 0.4, 0.0, 0.9, 0.8, 0.06)
    return s.out, -23.0, 0.25


def _iron(sr, rng, p):
    """Home: meteors, iron and nickel. They ring before they go."""
    s = _body(Shot(sr, rng, 1.0), rng, p, 88, 10, 700, 2400, dsp.BELL, 0.12)
    s.knock(E4 * p, 0.0, 0.7, dsp.BELL, 0.5, 0.8).knock(E4 * 1.5 * p, 0.0, 0.4, dsp.BELL, 0.4, 0.7).rush(2400 * p, 600 * p, 0.3, 0.0, 0.7, 0.7, 0.05)
    return s.out, -24.0, 0.18


def _heart(sr, rng, p):
    """The crystal inside, set free. The next one is higher."""
    s = Shot(sr, rng, 0.75)
    s.knock(E5 * p, 0.0, 0.9, dsp.GLASS, 0.5, 0.7).knock(E6 * p, 0.0, 0.25, dsp.GLASS, 0.3, 0.5).knock(E5 * 1.5 * p, 0.03, 0.22, dsp.GLASS, 0.35, 0.5)
    return s.out, -29.0, 0.25


# ---------------------------------------------------------------------------- saucers
def _come(sr, rng, p):
    """Somebody comes out of nowhere."""
    s = Shot(sr, rng, 0.9)
    s.tone(s.bend(E6 * p, E4 * p, 0.6, 1.6, 0.5, 9.0), 0.6, 0.0, 0.8, 0.01, 0.45, ((1, 1.0), (2, 0.4), (3, 0.2))).rush(5200 * p, 700 * p, 0.6, 0.0, 1.0, 0.7, 0.1)
    return s.out, -26.0, 0.25


def _efire(sr, rng, p):
    """The large one throws something. It is not very good at it."""
    s = Shot(sr, rng, 0.32)
    s.tone(s.bend(E4 * 1.5 * p, E3 * p, 0.24, 1.4), 0.24, 0.0, 1.0, 0.002, 0.16, ((1, 1.0), (2, 0.5), (3, 0.35), (5, 0.12))).click(900 * p, 0.0, 0.7, 0.014)
    return s.out, -27.0, 0.1


def _dart(sr, rng, p):
    """The small one aims."""
    s = Shot(sr, rng, 0.26)
    s.tone(s.bend(E6 * p, E4 * 1.2 * p, 0.17, 1.7), 0.17, 0.0, 0.9, 0.001, 0.11, ((1, 1.0), (2, 0.6), (3, 0.3), (4, 0.18))).click(2600 * p, 0.0, 0.9, 0.007)
    return s.out, -27.0, 0.08


def _wreck(sr, rng, p):
    """Rivets, plates and a dome."""
    s = Shot(sr, rng, 1.5)
    s.click(1500 * p, 0.0, 1.2, 0.025).tone(s.bend(240 * p, 48 * p, 0.4, 1.8), 0.4, 0.0, 2.2, 0.001, 0.28).rush(4200 * p, 320 * p, 0.7, 0.0, 1.6, 0.6, 0.04)
    for _ in range(18):
        t = float(rng.random()) ** 1.7
        s.knock(float(rng.uniform(500, 2100)) * p, 0.02 + 0.9 * t, 0.8 * (1 - 0.7 * t), dsp.BELL, 0.16, 0.25)
    s.tone(s.bend(E5 * p, E3 * p, 0.7, 1.2, 0.8, 11.0), 0.7, 0.04, 0.5, 0.004, 0.5, ((1, 1.0), (2, 0.4)))
    return s.out, -20.0, 0.22


# ---------------------------------------------------------------------------- the field
def _beat1(sr, rng, p):
    """A heart: this one is E ..."""
    s = Shot(sr, rng, 0.3)
    s.tone(s.bend(E2 * 1.5 * p, E2 * p, 0.05), 0.05, 0.0, 0.8, 0.001, 0.045).tone(E2 * p, 0.24, 0.01, 1.0, 0.003, 0.14, ((1, 1.0), (2, 0.3)))
    return s.out, -23.0, 0.06


def _beat2(sr, rng, p):
    """... and this one a little lower, which is what makes it uneasy."""
    return _beat1(sr, rng, p * 0.9439)


def _rise(sr, rng, p):
    """The next wave is on its way up out of the dark."""
    s = Shot(sr, rng, 1.7)
    s.rush(60 * p, 260 * p, 1.5, 0.0, 3.0, 0.7, 0.85).rush(240 * p, 1300 * p, 1.4, 0.1, 0.5, 0.8, 0.88)
    s.tone(s.bend(E2 / 2 * p, E2 * p, 1.4, 0.7), 1.4, 0.0, 0.9, 0.6, None, ((1, 1.0), (2, 0.5), (3, 0.25)))
    return s.out, -26.0, 0.2


def _wave(sr, rng, p):
    """And there it is: two notes, and be ready."""
    s = Shot(sr, rng, 1.0)
    for at, step, g in ((0.0, 0.75, 0.7), (0.16, 1.0, 1.0)):
        s.knock(E5 * step * p, at, g, dsp.GLASS, 0.5, 0.65).tone(E4 * step * p, 0.42, at, 0.3 * g, 0.01, 0.32, ((1, 1.0), (2, 0.5), (3, 0.3)))
    return s.out, -26.0, 0.2


def _clear(sr, rng, p):
    """Nothing left. You can hear yourself breathe."""
    s = Shot(sr, rng, 1.9)
    for k, step in enumerate((1.0, 1.5, 1.8, 2.4)):
        s.knock(E4 * step * p, 0.08 * k, 0.7, dsp.GLASS, 0.9, 1.2)
    for step in (0.5, 0.75, 1.2):
        s.tone(E4 * step * p, 1.4, 0.1, 0.2, 0.15, 1.1, ((1, 1.0), (2, 0.4)))
    return s.out, -25.0, 0.3


def _flawless(sr, rng, p):
    """And without a scratch: the chord turns to major, and goes on up."""
    s = Shot(sr, rng, 2.2)
    for k, step in enumerate((1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0)):
        s.knock(E4 * step * p, 0.075 * k, 0.7 + 0.03 * k, dsp.GLASS, 0.9, 1.3)
    for step in (0.5, 0.75, 1.25):
        s.tone(E4 * step * p, 1.6, 0.15, 0.2, 0.15, 1.3, ((1, 1.0), (2, 0.45), (3, 0.2)))
    return s.out, -24.0, 0.3


def _fly(sr, rng, p):
    """To another place: the stars draw out into lines, and it takes as long as it takes."""
    s = Shot(sr, rng, 2.6)
    s.rush(120 * p, 1500 * p, 1.2, 0.0, 2.2, 0.6, 0.95).rush(1500 * p, 110 * p, 1.4, 1.05, 2.2, 0.6, 0.05).rush(1800 * p, 5200 * p, 1.8, 0.2, 0.5, 0.6, 0.5)
    s.tone(s.bend(E2 * p, E3 * p, 1.05, 0.6), 1.05, 0.0, 0.8, 0.5, None, ((1, 1.0), (1.5, 0.5), (2, 0.4)))
    s.tone(s.bend(E3 * p, E2 * p, 1.3, 1.6), 1.3, 1.05, 0.8, 0.02, 1.0, ((1, 1.0), (1.5, 0.5), (2, 0.4)))
    return s.out, -23.0, 0.25


def _gift(sr, rng, p):
    """One more tug, for so many points."""
    s = Shot(sr, rng, 1.2)
    for k, step in enumerate((1.0, 1.2, 1.5, 2.0, 2.4)):
        s.knock(E5 * step * p, 0.07 * k, 0.8, dsp.GLASS, 0.45, 0.6)
    s.tone(E4 * p, 0.9, 0.1, 0.2, 0.05, 0.7, ((1, 1.0), (2, 0.5), (3, 0.3)))
    return s.out, -25.0, 0.2


def _step(sr, rng, p):
    """Everything counts for more."""
    s = Shot(sr, rng, 0.8)
    for k, step in enumerate((1.0, 1.5, 2.0)):
        s.knock(E5 * step * p, 0.045 * k, 0.8 - 0.1 * k, dsp.GLASS, 0.4, 0.6)
    return s.out, -28.0, 0.18


def _best(sr, rng, p):
    """Farther than ever: the same call as for another ship, and the radio answers it an octave up."""
    s = Shot(sr, rng, 2.4)
    for k, step in enumerate((1.0, 1.2, 1.5, 2.0, 2.4, 3.0, 4.0)):
        s.knock(E4 * step * p, 0.08 * k, 0.7 + 0.03 * k, dsp.GLASS, 0.8, 1.2)
    for step, at in ((1.0, 0.3), (1.5, 0.36), (2.0, 0.42)):
        s.tone(E4 * step * p, 1.5, at, 0.2, 0.2, 1.2, ((1, 1.0), (2, 0.45), (3, 0.2)))
    return s.out, -24.0, 0.3


# ---------------------------------------------------------------------------- now and then, from far off
def _grains(sr, rng, p):
    """A handful of the ring comes by, and some of it finds the hull."""
    s = Shot(sr, rng, 2.4)
    s.rush(1400 * p, 3000 * p, 2.2, 0.0, 0.8, 0.6, 0.5)
    for _ in range(46):
        k = float(rng.random())
        s.knock(float(rng.uniform(900, 3200)) * p, 0.1 + 2.0 * k, math.sin(math.pi * k) * float(rng.uniform(0.2, 1.0)), dsp.WOOD, 0.2, 0.08)
    return s.out, -31.0, 0.12


def _train(sr, rng, p):
    """An ore train, a long way below. It says good evening."""
    s = Shot(sr, rng, 4.6)
    s.rush(70 * p, 120 * p, 4.4, 0.0, 2.4, 0.7, 0.45)
    for at, sec, g in ((0.7, 0.5, 0.8), (1.4, 1.3, 1.0)):
        for step in (0.75, 1.0, 1.2):
            s.tone(s.bend(E3 * step * p, E3 * step * 0.985 * p, sec), sec, at, 0.5 * g, 0.06, None, ((1, 1.0), (2, 0.6), (3, 0.45), (4, 0.2), (5, 0.12)))
    return s.dark(1500).out, -29.0, 0.6


def _whistler(sr, rng, p):
    """Lightning on the giant. By the time it gets here, all its high notes have come first."""
    s = Shot(sr, rng, 2.6)
    s.click(2400 * p, 0.0, 0.8, 0.03)
    for at, g, k in ((0.05, 1.0, 1.0), (0.55, 0.45, 0.82), (0.9, 0.25, 0.7)):
        s.tone(s.bend(4200 * k * p, 420 * k * p, 1.6, 2.4), 1.6, at, 0.6 * g, 0.03, 1.4)
    return s.out, -31.0, 0.35


def _crack(sr, rng, p):
    """Somewhere down there a hundred miles of ice give way, and the crack sings as it runs."""
    s = Shot(sr, rng, 2.4)
    for at, g, k in ((0.0, 1.0, 1.0), (0.34, 0.5, 1.2), (0.52, 0.35, 0.8)):
        s.tone(s.bend(3400 * k * p, 150 * k * p, 0.5, 3.0), 0.5, at, g, 0.001, 0.22, ((1, 1.0), (2.01, 0.4))).click(2800 * p, at, 0.6 * g, 0.008)
    s.rush(110 * p, 60 * p, 1.6, 0.1, 1.8, 0.8, 0.2)
    return s.out, -28.0, 0.6


def _geyser(sr, rng, p):
    """Water, all the way up out of the sea and into the dark, where it is snow at once."""
    s = Shot(sr, rng, 3.4)
    s.rush(170 * p, 420 * p, 3.0, 0.0, 1.6, 0.6, 0.2).rush(1600 * p, 5200 * p, 3.0, 0.1, 1.0, 0.5, 0.28)
    for _ in range(12):
        s.knock(float(rng.choice((1.0, 1.2, 1.5, 1.8, 2.0))) * E6 * p, 1.0 + 2.0 * float(rng.random()), 0.16, dsp.GLASS, 0.4, 0.5)
    return s.out, -30.0, 0.35


def _comet(sr, rng, p):
    """A comet, and the wind it makes for itself."""
    s = Shot(sr, rng, 3.6)
    s.rush(900 * p, 2600 * p, 3.4, 0.0, 1.0, 0.7, 0.5)
    for step, at in ((1.0, 0.2), (1.5, 0.7), (1.8, 1.1), (2.0, 1.5), (1.5, 2.0), (1.2, 2.4)):
        s.tone(E5 * step * p, 1.1, at, 0.16, 0.25, 0.8, ((1, 1.0), (2, 0.2)))
    return s.out, -31.0, 0.4


def _erupt(sr, rng, p):
    """A mountain goes up, and a good part of the plain with it."""
    s = Shot(sr, rng, 3.4)
    s.tone(s.bend(90 * p, 30 * p, 1.2, 1.8), 1.2, 0.0, 2.4, 0.01, 0.9).rush(360 * p, 90 * p, 2.8, 0.0, 3.0, 0.6, 0.12)
    for _ in range(18):
        at = 0.25 + 2.4 * float(rng.random()) ** 1.4
        s.click(float(rng.uniform(500, 1500)) * p, at, float(rng.uniform(0.2, 0.7)) * (1 - at / 3.4), 0.03)
    return s.dark(2200).out, -27.0, 0.5


def _bolt(sr, rng, p):
    """Lightning in the ash: on the radio it is only a crackle."""
    s = Shot(sr, rng, 1.2)
    for _ in range(26):
        at = 0.9 * float(rng.random()) ** 1.8
        s.click(float(rng.uniform(1800, 5600)) * p, at, float(rng.uniform(0.3, 1.0)) * (1 - 0.7 * at), 0.012)
    s.rush(2400 * p, 700 * p, 0.6, 0.0, 0.8, 0.6, 0.05)
    return s.out, -31.0, 0.15


def _slag(sr, rng, p):
    """Lumps that were lava a minute ago. They tick as they cool."""
    s = Shot(sr, rng, 2.6)
    at, gap = 0.05, 0.05
    while at < 2.4:
        s.knock(float(rng.uniform(900, 2100)) * p, at, float(rng.uniform(0.4, 1.0)) * (1 - at / 3.2), dsp.BELL, 0.05, 0.1)
        at += gap * float(rng.uniform(0.6, 1.6))
        gap *= 1.09
    s.rush(2200 * p, 900 * p, 2.0, 0.0, 0.5, 0.6, 0.1)
    return s.out, -31.0, 0.2


def _song(sr, rng, p):
    """Something large, and in no hurry. Another one answers."""
    s = Shot(sr, rng, 4.4)
    for at, lo, hi, sec, g in ((0.0, 1.0, 1.5, 1.7, 1.0), (1.5, 1.2, 0.9, 1.2, 0.7), (2.7, 1.33, 1.8, 1.5, 0.4)):
        n = dsp.samples(sec, sr)
        k = np.linspace(0.0, 1.0, n)
        hz = E3 * p * lo * (hi / lo) ** (np.sin(math.pi * k) ** 1.3) * (1 + 0.012 * np.sin(TAU * 5.0 * k * sec))
        s.tone(hz, sec, at, g, 0.25, None, ((1, 1.0), (2, 0.5), (3, 0.22), (4, 0.08)))
    return s.dark(1900).out, -28.0, 0.7


def _storm(sr, rng, p):
    """Thunder, from a cloud as big as home."""
    s = Shot(sr, rng, 3.6)
    s.rush(420 * p, 60 * p, 3.2, 0.0, 3.2, 0.6, 0.05)
    for _ in range(7):
        at = 1.8 * float(rng.random())
        s.rush(float(rng.uniform(180, 420)) * p, 70 * p, 0.7, at, float(rng.uniform(0.6, 1.6)), 0.7, 0.1)
    s.click(1400 * p, 0.0, 0.7, 0.04)
    return s.dark(1500).out, -27.0, 0.6


def _spores(sr, rng, p):
    """The reef is seeding: a cloud of small lights, and each has a note."""
    s = Shot(sr, rng, 2.8)
    for k in range(18):
        at = 2.0 * k / 18 + 0.08 * float(rng.random())
        s.knock(E5 * float(rng.choice((0.75, 1.0, 1.2, 1.33, 1.5, 1.8, 2.0))) * p, at, 0.5 * math.sin(math.pi * (k + 1) / 20) + 0.1, dsp.GLASS, 0.4, 0.5)
    return s.out, -32.0, 0.45


def _beep(sr, rng, p):
    """An old satellite. Nobody has had the heart to switch it off."""
    s = Shot(sr, rng, 2.4)
    for k in range(6):
        s.tone(E5 * 1.5 * p, 0.16, 0.38 * k, 0.8, 0.004, None, ((1, 1.0), (3, 0.12)))
    return s.out, -34.0, 0.12


def _rocket(sr, rng, p):
    """Somebody has the early shift: a launch, a long way down."""
    s = Shot(sr, rng, 4.6)
    s.rush(80 * p, 300 * p, 4.4, 0.0, 3.0, 0.6, 0.3).rush(500 * p, 1500 * p, 4.0, 0.2, 0.6, 0.6, 0.35)
    for _ in range(60):
        at = 0.2 + 3.4 * float(rng.random())
        s.click(float(rng.uniform(300, 1100)) * p, at, float(rng.uniform(0.1, 0.5)) * math.sin(math.pi * at / 4.2), 0.02)
    return s.dark(2400).out, -29.0, 0.4


def _voice_far(sr, rng, p):
    """The station wants to know who you are. You can't make out a word."""
    s = Shot(sr, rng, 2.4)
    s.click(1800 * p, 0.0, 0.6, 0.01)
    at = 0.08
    for sec in (0.12, 0.2, 0.09, 0.16, 0.26, 0.1, 0.14, 0.3):
        n = dsp.samples(sec, sr)
        k = np.linspace(0.0, 1.0, n)
        v = dsp.saw((118 + 26 * float(rng.random()) - 18 * k) * p, n, sr)
        a, b = float(rng.uniform(380, 760)), float(rng.uniform(1100, 2100))
        s.put((dsp.bandpass(v, a, sr, 4.0) + 0.8 * dsp.bandpass(v, b, sr, 5.0)) * np.sin(math.pi * k) ** 0.6, at, 1.0)
        at += sec + float(rng.uniform(0.01, 0.09))
    s.click(1800 * p, at + 0.05, 0.6, 0.01).tone(E5 * p, 0.12, at + 0.07, 0.35, 0.004, None)
    s.out = dsp.bandpass(s.out, 1300, sr, 0.7)
    return s.out, -33.0, 0.05


SHOTS = {
    "ad_fire": _fire, "ad_kick": _kick, "ad_near": _near, "ad_jump": _jump, "ad_arrive": _arrive, "ad_ready": _ready, "ad_wait": _wait, "ad_lost": _lost, "ad_back": _back,
    "ad_stone": _stone, "ad_ice": _ice, "ad_basalt": _basalt, "ad_moss": _moss, "ad_iron": _iron, "ad_heart": _heart,
    "ad_come": _come, "ad_efire": _efire, "ad_dart": _dart, "ad_wreck": _wreck,
    "ad_beat1": _beat1, "ad_beat2": _beat2, "ad_rise": _rise, "ad_wave": _wave, "ad_clear": _clear, "ad_flawless": _flawless, "ad_fly": _fly, "ad_gift": _gift, "ad_best": _best, "ad_step": _step,
    "ad_grains": _grains, "ad_train": _train, "ad_whistler": _whistler, "ad_crack": _crack, "ad_geyser": _geyser, "ad_comet": _comet, "ad_erupt": _erupt, "ad_bolt": _bolt,
    "ad_slag": _slag, "ad_song": _song, "ad_storm": _storm, "ad_spores": _spores, "ad_beep": _beep, "ad_rocket": _rocket, "ad_voice": _voice_far}
SOON = ("ad_fire", "ad_kick", "ad_heart", "ad_beat1", "ad_beat2", "ad_lost", "ad_jump", "ad_arrive")       # heard within moments: made before the game opens (with the rocks of the place)

"""Paddle Duel's sounds, made in code.

You sit close to a table of wood, lacquer and brass, in a hotel that is never quite quiet.

- **Four rooms** (``BEDS``), a seamless loop each: a winter garden in the morning, a salon with a fire and a clock, the midnight
  room high over the city, and a terrace over the sea. Now and then something passes by over it (``FAR``), and the cat purrs.
- **The ball** is glass. On leather it knocks, on the rubber of a rail it hardly does, and the harder it is hit the clearer it
  rings: every hit of a rally rings one step higher (``climb``). It rolls (``pd_roll``, and ``pd_race`` when it is fast), and when
  somebody misses it goes over the edge and into the wooden trough.
- **A hard hit** is felt in the table (``pd_thud``), a ball that gets past a paddle by a hair takes your breath with it
  (``pd_near``), and while the one that decides the match rolls its last few centimetres the whole room breathes out (``pd_slow``).
- **The paddles** run on steel rods through brass collars (``pd_rod``), and in a long rally their ends slide in, click by click.
- **Whoever sits across** is clockwork: he whirrs when he hurries (``pd_works``), each has his own way to be pleased with himself
  (``GLAD``), and when he has lost he runs down.

The music is in G major, so everything with a pitch is tuned to that key. Loops never click where they repeat (see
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


# ---------------------------------------------------------------------------- the rooms
def _every(s: Loop, times: int, hz: float, fall: float, late: float = 0.0) -> np.ndarray:
    """Something small that ticks ``times`` a loop, always in time."""
    out, m = np.zeros(s.n), int(fall * 6 * s.rate)
    t = np.arange(m) / s.rate
    one = np.exp(-t / fall) * np.minimum(1.0, t / 0.0004) * (np.sin(TAU * hz * t) + 0.6 * np.sin(TAU * hz * 2.71 * t) + 0.3 * np.sin(TAU * hz * 4.4 * t))
    for i in range(times):
        out[(int((i + late) * s.n / times) + np.arange(m)) % s.n] += one
    return out


def garden(rate: int) -> np.ndarray:
    """Morning under glass: leaves, a fountain out on the lawn, and birds that have been up for hours."""
    s = Loop(rate, 14.0, 401)
    s.add(s.noise(700, 5200, 0.7) * s.swell(3, 0.45), 0.34, 43, 0.35)
    s.add(s.noise(2600, 8200, 0.6) * s.specks(260, 0.02, 0.09, 1.6), 0.26, 37, 0.45)
    s.add(s.noise(280, 1500, 1.0) * s.swell(2, 0.7, 1.5), 0.24, 61, -0.3)
    for hz, times, count, pan in ((3136.0, 160, 13, -0.6), (3951.1, 230, 9, 0.6), (2637.0, 120, 7, -0.15)):
        s.add(s.tone(hz, 5.0, times) * s.specks(count, 0.10, 0.34, 0.7), 0.09, 31, pan)
    s.add(s.noise(60, 220, 1.0) * s.swell(1, 0.4), 0.20, 89)
    return s.done()


def salon(rate: int) -> np.ndarray:
    """An evening by the fire: it crackles, the clock over it ticks, and next door they are still at dinner."""
    s = Loop(rate, 14.0, 402)
    s.add(s.noise(60, 420, 0.9) * s.swell(5, 0.35) * s.swell(3, 0.3), 0.50, 71)
    s.add(s.noise(700, 6400, 0.4) * s.specks(120, 0.004, 0.030, 3.0), 0.95, 23, 0.05)
    s.add(_every(s, 14, 1850.0, 0.010) + 0.75 * _every(s, 14, 1480.0, 0.011, 0.5), 0.045, 17, 0.12)
    talk = s.swell(13, 0.9, 1.5) * s.swell(31, 0.8) * s.swell(53, 0.5)
    s.add(s.noise(180, 520, 0.4) * talk, 0.13, 53, -0.55)
    s.add(s.noise(320, 900, 0.5) * np.roll(talk, s.n // 3), 0.08, 41, 0.55)
    s.add(s.noise(1800, 4600, 0.4) * s.specks(9, 0.03, 0.08, 1.0), 0.05, 29, -0.6)                # (somebody puts down a fork)
    return s.done()


def midnight(rate: int) -> np.ndarray:
    """High over the city: wind along the glass, and all those streets as one long breath."""
    s = Loop(rate, 14.0, 403)
    s.add(s.noise(38, 170, 0.8) * s.swell(1, 0.35), 0.75, 97)
    s.add(s.noise(150, 640, 1.1) * s.swell(2, 0.75, 1.6), 0.40, 67, -0.25)
    s.add(s.noise(640, 1100, 0.2) * s.swell(3, 0.96, 2.6), 0.07, 47, 0.45)
    for hz, times, pan in ((G2, 1, -0.2), (G2 * 1.5, 2, 0.3), (G3 * step(4), 3, -0.35), (G3 * step(9), 2, 0.2)):          # G D B E
        s.add((s.tone(hz) + s.tone(hz + 0.27)) * s.swell(times, 0.8, 1.5), 0.07, 59, pan)
    s.add(s.noise(300, 900, 0.6) * s.specks(8, 0.6, 1.6, 0.8), 0.12, 53, 0.35)                    # (cars, a long way down)
    return s.done()


def terrace(rate: int) -> np.ndarray:
    """The sea takes its time. Crickets in the pots, and a warm wall behind you."""
    s = Loop(rate, 14.0, 404)
    s.add(s.noise(160, 2600, 0.9) * s.swell(3, 0.85, 2.0), 0.75, 73, 0.2)
    s.add(s.noise(1500, 6000, 0.7) * np.roll(s.swell(3, 0.95, 3.0), s.n // 40), 0.20, 47, -0.25)
    s.add(s.noise(45, 170, 0.9) * s.swell(3, 0.5), 0.45, 101)
    for hz, trill, chirps, pan in ((4186.0, 420, 34, -0.6), (4698.0, 392, 27, 0.6)):
        s.add(s.tone(hz) * (0.5 + 0.5 * s.tone(trill / s.seconds)) * s.swell(chirps, 1.0, 3.0), 0.045, 19, pan)
    return s.done()


# ---------------------------------------------------------------------------- what goes on and on
def roll(rate: int) -> np.ndarray:
    """Glass, rolling over lacquer. It isn't perfectly round."""
    s = Loop(rate, 4.0, 405)
    s.add(s.noise(240, 1300, 0.8) * (0.7 + 0.3 * s.tone(7.0)), 1.0, 31)
    s.add(s.noise(60, 200, 0.6) * (0.6 + 0.4 * s.tone(7.0)), 0.55, 47)
    s.add(s.noise(1800, 4200, 0.6) * s.specks(80, 0.004, 0.02, 1.6), 0.30, 17)
    return s.done()


def race(rate: int) -> np.ndarray:
    """And fast: hardly any rumble left, and the glass begins to sing."""
    s = Loop(rate, 4.0, 406)
    s.add(s.noise(700, 4200, 0.6) * (0.8 + 0.2 * s.tone(19.0)), 1.0, 23)
    s.add((s.tone(G5) + s.tone(G5 + 1.3) + 0.5 * s.tone(G5 * 1.5) + 0.3 * s.tone(G6)) * (0.75 + 0.25 * s.tone(19.0)), 0.16, 29)
    s.add(s.noise(90, 320, 0.8), 0.35, 53)
    return s.done()


def rod(rate: int) -> np.ndarray:
    """A steel rod through a brass collar, with a drop of oil."""
    s = Loop(rate, 3.0, 407)
    s.add(s.noise(1300, 6200, 0.4) * (0.7 + 0.3 * s.tone(27.0)), 1.0, 19)
    s.add(s.noise(260, 900, 0.7), 0.40, 37)
    s.add((s.tone(2210.0) + 0.6 * s.tone(3470.0)) * s.specks(40, 0.01, 0.04, 1.4), 0.16, 13)
    return s.done()


def works(rate: int) -> np.ndarray:
    """What is inside a clockwork gentleman when he is in a hurry."""
    s = Loop(rate, 3.0, 408)
    s.add(_every(s, 54, 2350.0, 0.004) + 0.8 * _every(s, 54, 1720.0, 0.005, 0.46), 0.60, 17)
    s.add(_every(s, 9, 620.0, 0.014), 0.45, 29)
    s.add(s.noise(500, 2400, 0.7) * (0.6 + 0.4 * s.tone(18.0)), 0.28, 23)
    return s.done()


PLACES = ("garden", "salon", "midnight", "terrace")
ROOM_OF = {"Vs CPU Easy": "garden", "Vs CPU": "salon", "Vs CPU Hard": "midnight", "2 Players": "terrace"}
BEDS = {"garden": garden, "salon": salon, "midnight": midnight, "terrace": terrace}
BED_LEVEL = {"garden": 0.20, "salon": 0.21, "midnight": 0.11, "terrace": 0.19}            # (all four about as loud: the midnight room is all low notes)
# heard now and then: what, how loud, and the least and most seconds between
FAR = {"garden": ((("pd_bird", 0.26), ("pd_bee", 0.22), ("pd_sprinkler", 0.24), ("pd_purr", 0.26)), 7.0, 14.0),
       "salon": ((("pd_log", 0.34), ("pd_mouse", 0.24), ("pd_chime", 0.24), ("pd_purr", 0.26)), 7.0, 14.0),
       "midnight": ((("pd_airship", 0.26), ("pd_piano", 0.28), ("pd_train", 0.26), ("pd_purr", 0.26)), 7.0, 14.0),
       "terrace": ((("pd_gull", 0.24), ("pd_buoy", 0.24), ("pd_steamer", 0.26), ("pd_purr", 0.26)), 7.0, 14.0)}
# from where what keeps its place is heard (-1: left, 1: right); everything else may come from either side
CAT = {"garden": -0.25, "salon": -0.35, "midnight": 0.30, "terrace": -0.38}
WHERE = {"pd_log": 0.0, "pd_chime": 0.05, "pd_piano": -0.45, "pd_sprinkler": -0.25, "pd_buoy": 0.45}
LEAD = {"pd_bird": 0.7, "pd_gull": 0.75}              # seconds after somebody has come into sight that he is heard
TUNED = ("pd_chime", "pd_piano", "pd_buoy", "pd_steamer")          # these play notes, so they are always in tune with the music
BACK = 0.55                                          # seconds the ball is in the air on its way back to the middle (as ``effects3d`` throws it)
GLAD = {"garden": "pd_bell", "salon": "pd_chips", "midnight": "pd_baton"}          # how each of them is pleased with himself


def room(mode: str | None) -> str:
    """The room a mode is played in."""
    return ROOM_OF.get(mode, "salon")


def air(where: str) -> str:
    """The key of what is always to be heard there."""
    return f"pd_air_{where}"


def loops() -> dict:
    """Every loop, by key: what ``Audio.loop`` and ``Audio.prepare_loops`` need. No more than five play at once: a room, the ball
    twice when it is neither slow nor fast, a rod, and whoever sits across."""
    return {**{air(key): make for key, make in BEDS.items()}, "pd_roll": roll, "pd_race": race, "pd_rod": rod, "pd_works": works}


# ---------------------------------------------------------------------------- notes
SCALE = (0, 2, 4, 7, 9)                              # G A B D E: whatever rings after whatever, it sounds right
TOP = 11                                             # how many steps a rally climbs before it stays about its top


def climb(n: int) -> float:
    """The pitch of the ``n``-th hit of a rally (from 1), over G4: up the scale, and then about its top."""
    k = max(0, n - 1)
    if k > TOP:
        k = TOP - (0, 1, 2, 1)[(k - TOP) % 4]
    return step(12 * (k // len(SCALE)) + SCALE[k % len(SCALE)])


COUNT = {3: step(-5), 2: step(-3), 1: step(-1)}      # D, E, F sharp: and the serve is the G they are waiting for


# ---------------------------------------------------------------------------- the ball
def _paddle(sr, rng, p):
    """Glass on cream leather, with a brass collar and a table behind it."""
    s = Shot(sr, rng, 0.22)
    s.click(1300 * p, 0.0, 1.0, 0.010, 1.0).knock(330 * p, 0.0, 1.3, dsp.WOOD, 1.0, 0.16).knock(190 * p, 0.001, 0.9, dsp.WOOD, 1.2, 0.18)
    s.tone(s.bend(170 * p, 92 * p, 0.16, 1.7), 0.16, 0.0, 1.2, 0.001, 0.14).knock(2900 * p, 0.0, 0.10, dsp.GLASS, 0.08, 0.10)
    return s.out, -22.0, 0.10


def _ring(sr, rng, p):
    """The ball itself. This is G; the next hit is higher."""
    s = Shot(sr, rng, 0.9)
    s.knock(G4 * p, 0.0, 0.9, dsp.GLASS, 0.55, 0.85).knock(G5 * p, 0.0, 0.35, dsp.GLASS, 0.35, 0.6).tone(G4 * p, 0.5, 0.0, 0.3, 0.004, 0.3)
    return s.out, -28.0, 0.22


def _thud(sr, rng, p):
    """What the table makes of a hard one: more felt than heard."""
    s = Shot(sr, rng, 0.42)
    s.tone(s.bend(128 * p, 46 * p, 0.34, 1.9), 0.34, 0.0, 1.6, 0.0015, 0.26, ((1, 1.0), (2, 0.35), (3, 0.10))).knock(104 * p, 0.0, 0.8, dsp.WOOD, 1.6, 0.3)
    s.click(420 * p, 0.0, 0.5, 0.016, 1.0)
    return s.out, -23.0, 0.10


def _near(sr, rng, p):
    """Past it, by the width of a finger."""
    s = Shot(sr, rng, 0.40)
    s.rush(3400 * p, 760 * p, 0.30, 0.0, 1.3, 1.4, 0.22).rush(900 * p, 300 * p, 0.34, 0.03, 0.7, 0.9, 0.3)
    s.knock(G6 * p, 0.012, 0.10, dsp.GLASS, 0.10, 0.2)
    return s.out, -28.0, 0.14


def _slow(sr, rng, p):
    """And nobody breathes until it has gone over the edge."""
    s = Shot(sr, rng, 1.5)
    s.tone(s.bend(G3 * p, G2 / 2 * p, 1.2, 0.55), 1.2, 0.0, 1.0, 0.03, 0.75, ((1, 1.0), (2, 0.5), (3, 0.16)))
    s.rush(2600 * p, 180 * p, 1.2, 0.0, 0.9, 0.8, 0.10).tone(s.bend(G5 * p, G4 * p, 0.9, 0.7, 0.25, 5.0), 0.9, 0.0, 0.14, 0.02, 0.6)
    for at, g in ((0.30, 0.8), (0.62, 0.55)):                                                   # a heart
        s.tone(s.bend(92 * p, 48 * p, 0.16, 1.6), 0.16, at, 1.3 * g, 0.002, 0.12)
    return s.out, -24.0, 0.24


def _wall(sr, rng, p):
    """A strip of rubber. It gives, and gives it back."""
    s = Shot(sr, rng, 0.2)
    s.tone(s.bend(250 * p, 150 * p, 0.15, 1.4), 0.15, 0.0, 1.4, 0.002, 0.13).click(800 * p, 0.0, 0.5, 0.012, 1.0).knock(420 * p, 0.0, 0.35, dsp.WOOD, 0.5, 0.08)
    return s.out, -25.0, 0.08


def _tip(sr, rng, p):
    """Not leather but the brass at the very end of it. That was close."""
    s = Shot(sr, rng, 0.5)
    s.click(4200 * p, 0.0, 0.8, 0.006).knock(G6 * p, 0.0, 0.9, dsp.BELL, 0.18, 0.4).knock(G6 * 1.5 * p, 0.0, 0.4, dsp.GLASS, 0.15, 0.3)
    return s.out, -29.0, 0.15


def _swipe(sr, rng, p):
    """Leather drawn along glass: the ball has something to think about on its way."""
    s = Shot(sr, rng, 0.42)
    s.rush(900 * p, 3600 * p, 0.34, 0.0, 1.6, 0.9, 0.18).rush(420 * p, 1100 * p, 0.24, 0.0, 0.7, 0.9, 0.15)
    s.tone(s.bend(G5 * p, G5 * 1.5 * p, 0.3, 0.8, 0.5, 21.0), 0.3, 0.02, 0.16, 0.05, 0.22)
    return s.out, -29.0, 0.10


def _launch(sr, rng, p):
    """Off it goes."""
    s = Shot(sr, rng, 0.8)
    s.knock(G5 * p, 0.0, 1.0, dsp.GLASS, 0.45, 0.7).knock(G4 * p, 0.0, 0.5, dsp.MARIMBA, 0.8, 0.5).rush(500 * p, 2300 * p, 0.36, 0.0, 0.7, 0.7, 0.2)
    return s.out, -25.0, 0.18


def _count(sr, rng, p):
    """A clock that knows what it is waiting for."""
    s = Shot(sr, rng, 0.36)
    s.knock(G4 * p, 0.0, 1.0, dsp.MARIMBA, 0.6, 0.32).click(2100 * p, 0.0, 0.5, 0.006).knock(1450 * p, 0.0, 0.25, dsp.WOOD, 0.3, 0.06)
    return s.out, -28.0, 0.12


def _edge(sr, rng, p):
    """Over the brass, down into the trough, against its far side, and then it rolls until it has had enough."""
    s = Shot(sr, rng, 1.35)
    s.click(3400 * p, 0.0, 0.6, 0.006).knock(1250 * p, 0.0, 0.3, dsp.BELL, 0.1, 0.12)
    at, gain = 0.075, 1.0
    for gap in (0.13, 0.10, 0.075, 0.055, 0.04, 0.03):
        s.knock(210 * p * float(rng.uniform(0.94, 1.08)), at, 1.5 * gain, dsp.WOOD, 1.4, 0.22).click(1100 * p, at, 0.7 * gain, 0.012).knock(2600 * p, at, 0.10 * gain, dsp.GLASS, 0.08, 0.1)
        at += gap
        gain *= 0.58
    s.rush(420 * p, 240 * p, 0.95, 0.10, 0.55, 1.0, 0.1).rush(1300 * p, 700 * p, 0.7, 0.10, 0.18, 0.9, 0.1)
    return s.out, -23.0, 0.14


def _throw(sr, rng, p):
    """Somebody throws it back, in a high arc."""
    s = Shot(sr, rng, 0.62)
    s.rush(380 * p, 1500 * p, 0.55, 0.0, 1.4, 0.7, 0.35).tone(s.bend(G4 * p, G5 * p, 0.5, 0.7), 0.5, 0.02, 0.10, 0.12, None, ((1, 1.0), (2, 0.3)))
    return s.out, -31.0, 0.12


def _land(sr, rng, p):
    """And it is back in the middle: three small bounces, glass on lacquer."""
    s = Shot(sr, rng, 0.55)
    for at, g in ((0.0, 1.0), (0.13, 0.42), (0.21, 0.18)):
        s.knock(560 * p, at, g, dsp.WOOD, 1.0, 0.16).knock(G6 * p, at, 0.22 * g, dsp.GLASS, 0.14, 0.2).click(2400 * p, at, 0.4 * g, 0.006)
    return s.out, -28.0, 0.14


# ---------------------------------------------------------------------------- the paddles
def _ratchet(sr, rng, p):
    """Both ends of a paddle slide in by one notch."""
    s = Shot(sr, rng, 0.2)
    for at, hz, g in ((0.0, 1900, 0.8), (0.035, 2400, 1.0)):
        s.click(hz * 1.6 * p, at, g, 0.005).knock(hz * p, at, 0.4 * g, dsp.BELL, 0.05, 0.08)
    return s.out, -32.0, 0.08


def _spring(sr, rng, p):
    """The rally is over, and they spring out again."""
    s = Shot(sr, rng, 0.5)
    s.tone(s.bend(G4 * p, G5 * p, 0.10, 0.6), 0.10, 0.0, 0.5, 0.002, 0.08, ((1, 1.0), (3, 0.3))).rush(1800 * p, 5200 * p, 0.12, 0.0, 0.8, 0.7, 0.5)
    s.click(2600 * p, 0.10, 1.2, 0.010).knock(1700 * p, 0.10, 0.6, dsp.BELL, 0.1, 0.25).knock(400 * p, 0.10, 0.6, dsp.WOOD, 0.8, 0.12)
    return s.out, -29.0, 0.12


# ---------------------------------------------------------------------------- points
def _point(sr, rng, p):
    """Yours: a lamp comes on along the rail, and the table says so."""
    s = Shot(sr, rng, 1.2)
    for k, semi in enumerate((0, 4, 7, 12)):
        s.knock(G5 * step(semi) * p, 0.07 * k, 0.8, dsp.GLASS, 0.55, 0.8).knock(G4 * step(semi) * p, 0.07 * k, 0.6, dsp.MARIMBA, 0.7, 0.5)
    s.click(2600 * p, 0.0, 0.4, 0.008)
    return s.out, -23.0, 0.2


def _against(sr, rng, p):
    """And theirs. Two notes, not unkind."""
    s = Shot(sr, rng, 0.9)
    for at, semi, g in ((0.0, -5, 0.9), (0.15, -8, 1.0)):                                       # D, and the B under it
        s.knock(G4 * step(semi) * p, at, g, dsp.MARIMBA, 1.2, 0.6).tone(G3 * step(semi) * p, 0.4, at, 0.35 * g, 0.01, 0.3, ((1, 1.0), (2, 0.4)))
    return s.out, -24.0, 0.18


def _last(sr, rng, p):
    """One more and it is over. Everybody has noticed."""
    s = Shot(sr, rng, 1.9)
    for k in range(18):                                                                         # a roll on a small drum, growing
        s.tone(s.bend(118 * p, 84 * p, 0.14, 1.5), 0.14, 0.055 * k, 0.35 + 0.05 * k, 0.001, 0.13).click(900 * p, 0.055 * k, 0.05 + 0.012 * k, 0.012)
    s.knock(G4 * p, 1.02, 0.9, dsp.GLASS, 1.0, 0.8).knock(G4 * 1.5 * p, 1.02, 0.6, dsp.GLASS, 0.9, 0.8).tone(s.bend(130 * p, 60 * p, 0.3, 1.6), 0.3, 1.02, 1.8, 0.001, 0.22)
    return s.out, -25.0, 0.22


def _best(sr, rng, p):
    """A rally longer than any before it: the bells run up behind the ball, and don't get in its way."""
    s = Shot(sr, rng, 1.5)
    for k, semi in enumerate((0, 2, 7, 9, 14, 19)):
        s.knock(G5 * step(semi) * p, 0.055 * k, 0.45 + 0.07 * k, dsp.GLASS, 0.6, 0.7)
    for k in range(5):
        s.knock(G6 * step(SCALE[(k * 2) % 5]) * p, 0.42 + 0.075 * k, 0.22 - 0.03 * k, dsp.GLASS, 0.35, 0.6)
    return s.out, -25.0, 0.24


def _won(sr, rng, p):
    """The match: the whole staff plays, and somebody finds the bells."""
    s = Shot(sr, rng, 3.0)
    for k, semi in enumerate((0, 4, 7, 12, 7, 12, 16, 19)):
        at = 0.11 * k
        s.knock(G4 * step(semi) * p, at, 0.8, dsp.MARIMBA, 0.9, 0.7).knock(G5 * step(semi) * p, at, 0.7, dsp.GLASS, 0.7, 1.0)
    for semi in (0, 4, 7, 12):
        s.tone(G3 * step(semi) * p, 1.7, 0.88, 0.30, 0.05, 1.4, ((1, 1.0), (2, 0.5), (3, 0.3), (4, 0.15)))
    for k in range(10):
        s.knock(G6 * step(SCALE[(k * 3) % 5]) * p, 1.0 + 0.09 * k, 0.28, dsp.GLASS, 0.4, 0.6)
    return s.out, -21.0, 0.28


def _lost(sr, rng, p):
    """Down the stairs, one at a time, and the door closes softly."""
    s = Shot(sr, rng, 2.4)
    for k, semi in enumerate((4, 2, 0, -5)):
        s.knock(G4 * step(semi) * p, 0.21 * k, 0.9, dsp.MARIMBA, 1.4, 0.8).tone(G3 * step(semi) * p, 0.6, 0.21 * k, 0.3, 0.02, 0.45, ((1, 1.0), (2, 0.45), (3, 0.2)))
    for semi in (-12, -5, 0):
        s.tone(G3 * step(semi) * p, 1.3, 0.86, 0.35, 0.05, 1.0, ((1, 1.0), (2, 0.4), (3, 0.15)))
    return s.out, -22.0, 0.26


# ---------------------------------------------------------------------------- those who sit there
def _wind(sr, rng, p):
    """Somebody winds him up: the match can begin."""
    s = Shot(sr, rng, 1.0)
    for turn in range(3):
        for k in range(6):
            at = 0.30 * turn + 0.032 * k
            s.click((1700 + 120 * k + 180 * turn) * p, at, 0.6, 0.005).knock((900 + 60 * k + 90 * turn) * p, at, 0.35, dsp.BELL, 0.03, 0.05)
    return s.out, -31.0, 0.12


def _bell(sr, rng, p):
    """The bellboy: ding! He has always wanted to do that."""
    s = Shot(sr, rng, 1.4)
    for at, g in ((0.0, 1.0), (0.16, 0.8)):
        s.knock(G6 * p, at, g, dsp.GLASS, 0.9, 1.1).knock(G6 * 2.02 * p, at, 0.4 * g, dsp.GLASS, 0.6, 0.8).click(4800 * p, at, 0.6 * g, 0.005)
    return s.out, -28.0, 0.2


def _chips(sr, rng, p):
    """The croupier rakes his chips together, and lets them run through his fingers."""
    s = Shot(sr, rng, 0.8)
    at = 0.0
    for k in range(13):
        s.click(float(rng.uniform(2600, 3600)) * p, at, 0.6, 0.007).knock(float(rng.uniform(1300, 1900)) * p, at, 0.45, dsp.WOOD, 0.35, 0.06)
        at += 0.030 + 0.003 * k + (0.12 if k == 6 else 0.0)
    return s.out, -29.0, 0.12


def _baton(sr, rng, p):
    """The maestro taps his desk. Again, please, from the beginning."""
    s = Shot(sr, rng, 0.6)
    for at, g in ((0.0, 0.8), (0.12, 0.8), (0.27, 1.0)):
        s.click(2700 * p, at, g, 0.006).knock(980 * p, at, 0.8 * g, dsp.WOOD, 0.5, 0.09)
    return s.out, -29.0, 0.2


def _sigh(sr, rng, p):
    """Something inside him gives."""
    s = Shot(sr, rng, 0.75)
    n = dsp.samples(0.6, sr)
    k = np.linspace(0.0, 1.0, n)
    s.tone(G3 * p * (1.5 - 0.6 * k) * (1 + 0.07 * np.sin(TAU * 17 * k * 0.6) * (1 - k)), 0.6, 0.0, 0.7, 0.003, 0.35, ((1, 1.0), (2.76, 0.4), (5.4, 0.2)))
    for i in range(5):
        s.click((2000 - 180 * i) * p, 0.05 + 0.05 * i + 0.010 * i * i, 0.4, 0.005)
    return s.out, -31.0, 0.14


def _rundown(sr, rng, p):
    """The end of his spring: tick, tick, tick, and then nothing."""
    s = Shot(sr, rng, 1.8)
    at, gap, k = 0.0, 0.034, 0
    while at < 1.55:
        s.click((2300 - 26 * k) * p, at, 0.8 * (1 - at / 2.2), 0.005).knock((1250 - 20 * k) * p, at, 0.5 * (1 - at / 2.2), dsp.BELL, 0.04, 0.07)
        at += gap
        gap *= 1.16
        k += 1
    s.tone(s.bend(G3 * p, G2 * 0.75 * p, 1.3, 1.3), 1.3, 0.0, 0.35, 0.01, 0.9, ((1, 1.0), (2, 0.4), (3, 0.25)))
    return s.out, -29.0, 0.14


def _cat(sr, p, at: float, sec: float, lo: float, hi: float, end: float, s: Shot, gain: float = 1.0) -> None:
    """A cat's voice: a rough note that opens its mouth and closes it again."""
    n = dsp.samples(sec, sr)
    k = np.linspace(0.0, 1.0, n)
    hz = np.where(k < 0.35, lo + (hi - lo) * np.sin(k / 0.35 * math.pi / 2), hi + (end - hi) * (np.maximum(k - 0.35, 0.0) / 0.65) ** 1.3) * p
    v = dsp.saw(hz * (1 + 0.010 * np.sin(TAU * 29 * k * sec)), n, sr)
    mouth = np.sin(math.pi * np.clip(k * 1.05, 0, 1)) ** 0.8
    out = dsp.bandpass(v, 620 + 700 * mouth, sr, 2.2) + 0.7 * dsp.bandpass(v, 1650 + 900 * mouth, sr, 3.5) + 0.25 * dsp.bandpass(v, 3300, sr, 3.0)
    s.put(out * np.sin(math.pi * k) ** 0.55, at, gain)


def _meow(sr, rng, p):
    """The cat has an opinion about that rally."""
    s = Shot(sr, rng, 0.85)
    _cat(sr, p, 0.0, 0.72, 520.0, 760.0, 470.0, s)
    return s.out, -30.0, 0.2


def _mrr(sr, rng, p):
    """Woken up."""
    s = Shot(sr, rng, 0.4)
    n = dsp.samples(0.30, sr)
    k = np.linspace(0.0, 1.0, n)
    v = dsp.saw((430 + 260 * k) * p, n, sr) * (0.55 + 0.45 * np.sin(TAU * 27 * k * 0.30))
    s.put((dsp.bandpass(v, 900 + 500 * k, sr, 2.0) + 0.5 * dsp.bandpass(v, 2300, sr, 3.0)) * np.sin(math.pi * k) ** 0.7)
    return s.out, -32.0, 0.18


def _purr(sr, rng, p):
    """All is well. In, and out."""
    s = Shot(sr, rng, 4.4)
    for at, sec, hz, g in ((0.0, 1.0, 25.0, 0.8), (1.05, 1.1, 23.0, 1.0), (2.2, 1.0, 25.0, 0.85), (3.25, 1.1, 23.0, 0.9)):
        n = dsp.samples(sec, sr)
        k = np.linspace(0.0, 1.0, n)
        beat = np.clip(np.sin(TAU * hz * p * k * sec), 0.0, 1.0) ** 2.0
        s.put((dsp.bandpass(dsp.noise(n, rng, "pink") * 2.5, 190 * p, sr, 1.4) + 0.4 * dsp.bandpass(dsp.noise(n, rng, "pink") * 2.5, 640 * p, sr, 1.2)) * beat * np.sin(math.pi * k) ** 0.5, at, g)
    return s.out, -33.0, 0.05


# ---------------------------------------------------------------------------- now and then: the winter garden
def _bird(sr, rng, p):
    """Somebody small lands on a bar of the roof and has news."""
    s = Shot(sr, rng, 2.0)
    for at, lo, hi, sec in ((0.0, 2700, 3900, 0.09), (0.14, 3900, 3100, 0.11), (0.32, 3000, 4200, 0.08), (0.44, 4200, 3300, 0.14), (0.95, 2700, 3900, 0.09), (1.08, 4100, 2900, 0.20)):
        s.tone(s.bend(lo * p, hi * p, sec, 1.2), sec, at, 0.8, 0.012, None, ((1, 1.0), (2, 0.10)))
    return s.out, -32.0, 0.35


def _bee(sr, rng, p):
    """A bee, on her round. She has seen everything here and goes on."""
    s = Shot(sr, rng, 3.4)
    n = dsp.samples(3.3, sr)
    k = np.linspace(0.0, 1.0, n)
    hz = G3 * p * (1.0 + 0.10 * np.sin(TAU * 1.7 * k) + 0.04 * np.sin(TAU * 5.3 * k + 1.0))
    v = dsp.saw(hz, n, sr) + 0.5 * dsp.saw(hz * 1.007, n, sr)
    near = np.sin(math.pi * k) ** 1.4 * (0.6 + 0.4 * np.sin(TAU * 1.3 * k + 0.6))
    s.put(dsp.lowpass(dsp.highpass(v, 160, sr), 500 + 1500 * near, sr, 1) * near, 0.0, 1.0)
    return s.out, -33.0, 0.08


def _sprinkler(sr, rng, p):
    """Out on the lawn: tsk, tsk, tsk, and all the way back in one go."""
    s = Shot(sr, rng, 3.8)
    for k in range(13):
        s.rush(2600 * p, 4600 * p, 0.13, 0.19 * k, 0.8, 0.8, 0.12).click(3200 * p, 0.19 * k, 0.5, 0.008)
    s.rush(3600 * p, 2400 * p, 1.1, 2.55, 0.8, 0.7, 0.5)
    return s.dark(5200).out, -33.0, 0.2


# ---------------------------------------------------------------------------- the salon
def _log(sr, rng, p):
    """A log settles, and the fire makes the most of it."""
    s = Shot(sr, rng, 1.9)
    s.knock(170 * p, 0.0, 1.2, dsp.WOOD, 1.8, 0.3).knock(240 * p, 0.09, 0.7, dsp.WOOD, 1.4, 0.22).rush(500 * p, 1300 * p, 1.2, 0.05, 0.6, 0.7, 0.15)
    for _ in range(34):
        at = 0.05 + 1.5 * float(rng.random()) ** 1.7
        s.click(float(rng.uniform(1500, 5200)) * p, at, float(rng.uniform(0.2, 1.0)) * (1 - 0.5 * at), 0.006)
    return s.out, -28.0, 0.15


def _mouse(sr, rng, p):
    """There is a mouse in the salon. Nobody has told the cat."""
    s = Shot(sr, rng, 1.8)
    at = 0.0
    while at < 1.55:
        if not 0.62 < at < 0.95:                                                                # (it stops, and listens)
            s.click(float(rng.uniform(2600, 4800)) * p, at, float(rng.uniform(0.5, 1.0)), 0.004)
        at += float(rng.uniform(0.026, 0.05))
    for t in (0.70, 0.80):
        s.tone(s.bend(5200 * p, 6100 * p, 0.05, 1.0), 0.05, t, 0.35, 0.006, None)
    return s.out, -33.0, 0.12


def _chime(sr, rng, p):
    """The clock over the fire: a quarter past something."""
    s = Shot(sr, rng, 3.2)
    for k, semi in enumerate((4, 2, 0, -5)):                                                    # B A G D
        s.knock(G5 * step(semi) * p, 0.42 * k, 0.9, dsp.BELL, 0.7, 1.7).knock(G5 * step(semi) * p, 0.42 * k, 0.5, dsp.GLASS, 0.9, 1.5)
    return s.dark(4200).out, -31.0, 0.3


# ---------------------------------------------------------------------------- the midnight room
def _airship(sr, rng, p):
    """Four engines and a hundred people having supper, right past the windows."""
    s = Shot(sr, rng, 6.4)
    n = dsp.samples(6.2, sr)
    k = np.linspace(0.0, 1.0, n)
    near = np.sin(math.pi * k) ** 1.3
    v = sum(dsp.saw(np.full(n, f * p), n, sr) for f in (G2 * 0.5, G2 * 0.5 + 0.7, G2 * 0.75, G2 * 0.75 + 0.9))
    s.put(dsp.lowpass(v, 160 + 420 * near, sr, 2) * near * (0.8 + 0.2 * np.sin(TAU * 11 * k * 6.2)), 0.0, 1.0)
    s.rush(140 * p, 210 * p, 6.0, 0.0, 0.8, 0.7, 0.5)
    return s.out, -30.0, 0.3


def _piano(sr, rng, p):
    """The piano plays a line by itself. It does that. (B D E G, and then the E again)"""
    s = Shot(sr, rng, 3.4)
    for at, semi, g in ((0.0, 4, 0.8), (0.26, 7, 0.85), (0.52, 9, 0.9), (0.78, 12, 1.0), (1.30, 9, 0.7), (0.0, -12, 0.5), (0.78, -8, 0.45), (1.30, -5, 0.45)):
        s.tone(G4 * step(semi) * p, 1.9, at, 0.8 * g, 0.003, 0.75, ((1, 1.0), (2, 0.42), (3, 0.22), (4, 0.12), (5, 0.06), (6.02, 0.04))).click(700 * p, at, 0.12 * g, 0.012)
    return s.dark(3600).out, -30.0, 0.35


def _train(sr, rng, p):
    """The last train, between the houses far below."""
    s = Shot(sr, rng, 5.0)
    s.rush(110 * p, 170 * p, 4.8, 0.0, 2.0, 0.7, 0.5).rush(900 * p, 1500 * p, 4.4, 0.2, 0.22, 0.8, 0.5)
    for k in range(11):
        at = 0.25 + 0.42 * k
        g = math.sin(math.pi * (k + 1) / 12.0)
        for d in (0.0, 0.11):
            s.knock(150 * p, at + d, 0.9 * g, dsp.WOOD, 1.2, 0.14).click(700 * p, at + d, 0.35 * g, 0.016)
    return s.dark(1500).out, -30.0, 0.5


# ---------------------------------------------------------------------------- the terrace
def _gull(sr, rng, p):
    """A gull, on its way home and not happy about it."""
    s = Shot(sr, rng, 2.4)
    for at, sec, hz, g in ((0.0, 0.34, 1450, 1.0), (0.42, 0.26, 1380, 0.8), (0.74, 0.24, 1330, 0.65), (1.04, 0.24, 1290, 0.5), (1.34, 0.30, 1230, 0.35)):
        n = dsp.samples(sec, sr)
        k = np.linspace(0.0, 1.0, n)
        v = dsp.saw(hz * p * (0.72 + 0.45 * np.sin(math.pi * k ** 0.7)), n, sr)
        s.put((dsp.bandpass(v, 1700, sr, 1.8) + 0.6 * dsp.bandpass(v, 3100, sr, 2.4)) * np.sin(math.pi * k) ** 0.6, at, g)
    return s.dark(4200).out, -33.0, 0.45


def _buoy(sr, rng, p):
    """A bell out in the bay. The sea rings it, when it thinks of it."""
    s = Shot(sr, rng, 4.2)
    for at, g in ((0.0, 0.8), (0.75, 1.0), (2.05, 0.6)):
        s.knock(G4 * step(-5) * p, at, g, dsp.BELL, 1.2, 1.9).knock(G4 * step(-5) * 2.0 * p, at, 0.3 * g, dsp.GLASS, 0.9, 1.4)
    return s.dark(2200).out, -31.0, 0.5


def _steamer(sr, rng, p):
    """The evening boat wants it known that it is leaving."""
    s = Shot(sr, rng, 4.4)
    for at, sec, g in ((0.0, 1.0, 0.8), (1.25, 2.3, 1.0)):
        for semi, k in ((-12, 1.0), (-5, 0.8), (0, 0.45)):
            s.tone(s.bend(G3 * step(semi) * p, G3 * step(semi) * 0.99 * p, sec), sec, at, 0.55 * g * k, 0.10, None, ((1, 1.0), (2, 0.6), (3, 0.45), (4, 0.25), (5, 0.14)))
    return s.dark(900).out, -29.0, 0.6


SHOTS = {
    "pd_paddle": _paddle, "pd_ring": _ring, "pd_thud": _thud, "pd_near": _near, "pd_slow": _slow, "pd_wall": _wall, "pd_tip": _tip, "pd_swipe": _swipe, "pd_launch": _launch, "pd_count": _count, "pd_edge": _edge, "pd_throw": _throw, "pd_land": _land,
    "pd_ratchet": _ratchet, "pd_spring": _spring, "pd_point": _point, "pd_against": _against, "pd_last": _last, "pd_best": _best, "pd_won": _won, "pd_lost": _lost,
    "pd_wind": _wind, "pd_bell": _bell, "pd_chips": _chips, "pd_baton": _baton, "pd_sigh": _sigh, "pd_rundown": _rundown, "pd_meow": _meow, "pd_mrr": _mrr, "pd_purr": _purr,
    "pd_bird": _bird, "pd_bee": _bee, "pd_sprinkler": _sprinkler, "pd_log": _log, "pd_mouse": _mouse, "pd_chime": _chime,
    "pd_airship": _airship, "pd_piano": _piano, "pd_train": _train, "pd_gull": _gull, "pd_buoy": _buoy, "pd_steamer": _steamer}
SOON = ("pd_paddle", "pd_ring", "pd_wall", "pd_count", "pd_launch", "pd_edge", "pd_point", "pd_against", "pd_throw", "pd_land")      # heard within moments: made before the game opens

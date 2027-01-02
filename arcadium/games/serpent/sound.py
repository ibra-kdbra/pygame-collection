"""What Serpent sounds like: a glasshouse after closing time, and somebody in it who ought not to be there.

No song, no instruments, and nothing that runs on underneath, because a steady noise is heard as running water. The serpent's scales are heard
when it turns, and every fruit when it comes down and when it is eaten. In between it is silent, and now and then one thing of the house is
heard alone (``Place``). While everything is slow, everything sounds deeper as well. The recordings are made by
``tools/audio/more_effects.py``.
"""

from __future__ import annotations

import random
import time

from .layouts import COLS

HOUSE = {"Wrap": "lily", "Maze": "night"}            # every other mode is played in the Palm House
# the shared sounds that the results and trophies use are played on instruments
INSTEAD = {"win": "sp_best", "lose": None, "powerup": "sp_best", "bell": None}
SHOTS = ("sp_bite", "sp_gold", "sp_snail", "sp_awake", "sp_gone", "sp_faster", "sp_close", "sp_warn", "sp_pots", "sp_wall", "sp_pot", "sp_body", "sp_leaves", "sp_lost", "sp_best")
# what is heard in each house, as often as it is named
PLACE = {"palm": "bird bird bird drop drop drop iron leaf gecko wings", "lily": "fish fish plink plink plink frog frog wings drop", "night": "cricket cricket cricket owl moth drop drop frog leaf"}
GAP = (1.6, 4.6)                                     # seconds from one to the next
LEAD = {"fish": 0.28, "leaf": 0.5}                   # seconds from when it can be seen until it is heard
TWICE = ("cricket", "frog", "bird")                  # these answer themselves, every other time
SLOW = 0.84                                          # how much deeper everything is while it is slow
LAND, LEAVES, LOST = 0.27, 0.40, 0.95                # seconds until a fruit that has just come is down; and after the blow, until it turns into leaves, and until the door
LATE = 0.6                                           # how much of a step is over when a turn before something in its way is called close

RUMBLE = {                                           # the heavy motor, the light one, milliseconds, and how much it matters
    "turn": (0.0, 0.10, 20, 0), "land": (0.0, 0.14, 25, 0), "close": (0.10, 0.35, 70, 1), "faster": (0.0, 0.45, 260, 2), "bite": (0.28, 0.45, 70, 2), "slow": (0.45, 0.10, 420, 3),
    "awake": (0.10, 0.35, 160, 2), "gold": (0.40, 0.75, 190, 3), "warn": (0.22, 0.05, 700, 1), "pots": (0.65, 0.45, 170, 3), "crash": (1.0, 0.85, 340, 5)}


def house(mode: str | None) -> str:
    return HOUSE.get(mode, "palm")


def begin(audio, where: str) -> None:
    d = audio.define                                 # stand-ins for the recordings
    for k, hz in (("palm", 3200), ("lily", 1500), ("night", 2600)):
        d(f"sp_turn_{k}", wave="noise", freq=hz, freq_end=hz * 0.6, duration=0.05, volume=0.10, lowpass=0.5)
        d(f"sp_fall_{k}", wave="sine", freq=210, freq_end=95, duration=0.10, volume=0.25)
    d("sp_bite", wave="noise", freq=2600, freq_end=500, duration=0.10, volume=0.35, lowpass=0.5)
    d("sp_gold", wave="noise", freq=3600, freq_end=1200, duration=0.35, volume=0.35)
    d("sp_snail", wave="sine", freq=880, freq_end=360, duration=0.9, volume=0.3)
    d("sp_awake", wave="sine", freq=400, freq_end=900, duration=0.7, volume=0.25)
    d("sp_gone", wave="noise", freq=1800, freq_end=700, duration=0.25, volume=0.15, lowpass=0.4)
    d("sp_faster", wave="noise", freq=4200, freq_end=5200, duration=0.3, volume=0.15)
    d("sp_close", wave="noise", freq=5200, freq_end=3000, duration=0.35, attack=0.1, volume=0.15)
    d("sp_warn", wave="noise", freq=300, freq_end=180, duration=1.6, attack=0.3, volume=0.25, lowpass=0.3)
    d("sp_pots", wave="sine", freq=430, freq_end=240, duration=0.25, volume=0.4)
    for k, hz in (("wall", 150), ("pot", 190), ("body", 130)):
        d(f"sp_{k}", wave="sine", freq=hz, freq_end=hz * 0.35, duration=0.35, volume=0.6)
    d("sp_leaves", wave="noise", freq=4200, freq_end=1400, duration=1.0, volume=0.25, lowpass=0.5)
    d("sp_lost", wave="sine", freq=170, freq_end=80, duration=0.3, volume=0.35)
    d("sp_best", wave="sine", freq=190, freq_end=310, duration=0.5, volume=0.35)
    d("sp_bird", wave="sine", freq=3100, freq_end=2500, duration=0.18, volume=0.10)
    d("sp_drop", wave="sine", freq=620, freq_end=380, duration=0.05, volume=0.2)
    d("sp_iron", wave="sine", freq=1500, freq_end=1420, duration=0.10, volume=0.10)
    d("sp_leaf", wave="noise", freq=2200, freq_end=900, duration=0.4, attack=0.1, volume=0.10, lowpass=0.5)
    d("sp_gecko", wave="sine", freq=1250, freq_end=1100, duration=0.05, volume=0.12)
    d("sp_fish", wave="noise", freq=900, freq_end=2400, duration=0.3, volume=0.15, lowpass=0.5)
    d("sp_frog", wave="square", freq=430, freq_end=410, duration=0.22, volume=0.08)
    d("sp_plink", wave="sine", freq=640, freq_end=1000, duration=0.12, volume=0.18)
    d("sp_wings", wave="noise", freq=700, freq_end=500, duration=0.35, volume=0.08, lowpass=0.5)
    d("sp_cricket", wave="sine", freq=4350, freq_end=4300, duration=0.09, volume=0.05)
    d("sp_owl", wave="sine", freq=620, freq_end=560, duration=0.5, attack=0.1, volume=0.08)
    d("sp_moth", wave="noise", freq=900, freq_end=500, duration=0.3, volume=0.06, lowpass=0.5)
    audio.warm(f"sp_turn_{where}", f"sp_fall_{where}", *SHOTS, *(f"sp_{n}" for n in dict.fromkeys(PLACE[where].split())))


def side(col: float) -> float:
    """From where a column is heard (-1: left, 1: right)."""
    return max(-1.0, min(1.0, (col - (COLS - 1) / 2) / (COLS / 2))) * 0.6


def bite(streak: int) -> float:
    """How high a bite sounds: a little higher with every one in a row."""
    return 1.055 ** max(0, min(streak, 5) - 1)


class Place:
    """One thing of the house at a time, and then another one."""

    def __init__(self, where: str, rng: random.Random | None = None):
        self.rng = rng or random.Random(time.monotonic_ns())                       # dice of its own: what is heard must not change what is played
        self.names, self.last, self.again = PLACE[where].split(), "", None
        self.wait = self.rng.uniform(1.0, 2.5)

    def update(self, g, dt: float) -> None:
        self.wait -= dt
        if self.wait > 0.0:
            return
        if self.again is not None:
            name, pan = self.again
            self.again = None
        else:
            name = self.rng.choice([n for n in self.names if n != self.last])
            pan = self.rng.choice((-1.0, 1.0)) * self.rng.uniform(0.4, 0.8)
            if name in TWICE and self.rng.random() < 0.5:
                self.again = name, pan
        self.last = name
        self.wait = self.rng.uniform(1.4, 2.2) if self.again else self.rng.uniform(*GAP)
        pan = g.heard(name, pan)                                                   # (whoever is in the picture already is heard from there)
        g.hear(f"sp_{name}", self.rng.uniform(0.7, 1.0), pan=pan, after=LEAD.get(name, 0.0))

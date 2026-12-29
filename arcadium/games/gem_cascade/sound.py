"""What Gem Cascade sounds like: a stream running down a wall, heavy stones on marble, and no instruments.

The water runs stronger as a cascade grows and after a new level, and falls back when a run ends. Every hour has its own air.
The recordings are made by ``tools/audio/more_effects.py``.
"""

from __future__ import annotations

import math

import numpy as np

from . import board as B

# the air of each mode's hour (recordings that other games use too), and how loud it is
AIR = {"Timed": ("mt_air_orchard", 0.05), "Moves": ("mt_air_meadow", 0.06), "Zen": ("dr_crickets", 0.045)}
WATER = 0.17
# the shared sounds the results and trophies use are played on instruments
INSTEAD = {"win": "gc_best", "lose": None, "powerup": "gc_best", "bell": "gc_best"}
SHOTS = ("gc_lift", "gc_land", "gc_swap", "gc_bad", "gc_match", "gc_jet", "gc_bomb", "gc_prism", "gc_made", "gc_level", "gc_tick", "gc_shuffle", "gc_end")
POWER = {B.LINE_H: "gc_jet", B.LINE_V: "gc_jet", B.BOMB: "gc_bomb", B.PRISM: "gc_prism"}


def _water(rate: int) -> np.ndarray:
    """Thin water on stone and the drops that fall from it, four seconds without a seam. It lies under the recorded stream."""
    n, rng = rate * 4, np.random.default_rng(7)
    f = np.fft.rfftfreq(n, 1 / rate)
    shape = (f / 1800) ** 2 / (1 + (f / 1800) ** 2) / (1 + (f / 7500) ** 4)
    x = np.stack([np.fft.irfft(np.fft.rfft(rng.normal(size=n)) * shape, n) for _ in range(2)], axis=1)
    x *= 0.05 / np.sqrt((x ** 2).mean())
    t = np.arange(rate // 6) / rate
    for at in rng.integers(0, n, 14):
        hz, fall = rng.uniform(500, 1500), rng.uniform(0.012, 0.03)
        ring = np.sin(math.tau * np.cumsum(hz * (1.7 - 0.7 * np.exp(-t / 0.03))) / rate) * np.exp(-t / fall) * rng.uniform(0.1, 0.3)
        side = rng.uniform(0.2, 0.8)
        x[(at + np.arange(len(t))) % n] += ring[:, None] * (1 - side, side)
    return (x / np.abs(x).max() * 0.7).astype(np.float32)


def _air(rate: int) -> np.ndarray:
    n = rate * 4
    f = np.fft.rfftfreq(n, 1 / rate)
    rng = np.random.default_rng(4)
    x = np.stack([np.fft.irfft(np.fft.rfft(rng.normal(size=n)) * (f / 300) / (1 + (f / 300) ** 2) / (1 + (f / 2400) ** 4), n) for _ in range(2)], axis=1)
    return (x / np.abs(x).max() * 0.7).astype(np.float32)


def loops() -> dict:
    """The game's own loop: ``tools/audio/effects.py`` makes the recording."""
    return {"gc_water": _water}


def begin(audio, mode: str) -> None:
    d = audio.define                                       # stand-ins for the recordings
    d("gc_lift", wave="noise", freq=900, freq_end=1500, duration=0.05, volume=0.12, lowpass=0.4)
    d("gc_land", wave="sine", freq=210, freq_end=120, duration=0.08, volume=0.22)
    d("gc_swap", wave="noise", freq=500, freq_end=900, duration=0.16, volume=0.25, lowpass=0.35)
    d("gc_bad", wave="sine", freq=170, freq_end=100, duration=0.2, volume=0.35)
    d("gc_match", wave="sine", freq=190, freq_end=100, duration=0.26, volume=0.45)
    d("gc_jet", wave="noise", freq=700, freq_end=4200, duration=0.7, volume=0.35)
    d("gc_bomb", wave="sine", freq=120, freq_end=42, duration=0.7, volume=0.6)
    d("gc_prism", wave="noise", freq=900, freq_end=6000, duration=0.7, attack=0.1, volume=0.3)
    d("gc_made", wave="noise", freq=2600, freq_end=3600, duration=0.12, volume=0.25)
    d("gc_level", wave="noise", freq=300, freq_end=3200, duration=1.6, attack=0.4, volume=0.35)
    d("gc_tick", wave="sine", freq=520, freq_end=800, duration=0.1, volume=0.25)
    d("gc_shuffle", wave="noise", freq=400, freq_end=1200, duration=0.7, attack=0.2, volume=0.25)
    d("gc_end", wave="noise", freq=3000, freq_end=250, duration=1.5, volume=0.35)
    d("gc_best", wave="noise", freq=500, freq_end=3000, duration=0.8, attack=0.3, volume=0.25)
    audio.warm(*SHOTS)
    audio.prepare_loops({"gc_water": _water, AIR[mode][0]: _air})


def place(g) -> None:
    """Every frame: the water and the air of the hour."""
    a = g.app.audio
    over = g.phase == "end"
    a.loop("gc_water", _water, WATER * (0.5 if over else 1.0 + 0.9 * g.flow))
    name, loud = AIR[g.mode]
    a.loop(name, _air, loud)


def side(col: float) -> float:
    return (col - 3.5) / 3.5 * 0.5


def land(g, col: float, far: float) -> None:
    """Stones that come down together are one sound; the further they fell, the heavier."""
    g.audio.play("gc_land", 0.55 + 0.06 * min(far, 7.0), pitch=1.06 - 0.02 * min(far, 7.0), pan=side(col), cooldown=0.08)


def match(g, col: float, count: int) -> None:
    """Higher with every step of a cascade, heavier with more stones."""
    g.audio.play("gc_match", min(1.0, 0.8 + 0.05 * (count - 3)), pitch=1.075 ** min(g.cascade - 1, 7), pan=side(col))


def power(g, special: int, col: float) -> None:
    g.audio.play(POWER[special], 1.0, pan=0.0 if special in (B.LINE_H, B.PRISM) else side(col), cooldown=0.07)

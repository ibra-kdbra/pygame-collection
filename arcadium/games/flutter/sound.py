"""What Flutter sounds like: silk wings, water and the lamps, and no instruments.

Every hour has its own air over the same water. The reeds hear a gust before you do, and its wind climbs or falls the way it
will push. The lamps burn louder as they go by. The recordings are made by ``tools/audio/more_effects.py``.
"""

from __future__ import annotations

import math

import numpy as np

from . import art3d

# the air of each hour (recordings that other games use too), and how loud it is
AIR = {"dawn": ("mt_air_meadow", 0.11), "day": ("mt_air_orchard", 0.10), "dusk": ("dr_breeze", 0.10), "night": ("dr_crickets", 0.08)}
WATER, FLAME, WIND = 0.15, 0.09, 0.26
# the shared sounds the results and trophies use are played on instruments
INSTEAD = {"win": "mo_best", "lose": None, "powerup": "mo_best", "bell": "mo_best"}
SHOTS = ("mo_flap", "mo_gate", "mo_gate_blue", "mo_close", "mo_spark", "mo_spark_night", "mo_reeds", "mo_lift", "mo_press", "mo_hour", "mo_hit", "mo_splash")


def _air(rate: int, lo: float, hi: float, seed: int) -> np.ndarray:
    """Moving air without a seam: the stand-in for the recorded loops."""
    n = rate * 4
    f = np.fft.rfftfreq(n, 1 / rate)
    shape = (f / lo) / (1 + (f / lo) ** 2) / (1 + (f / hi) ** 4)
    rng = np.random.default_rng(seed)
    x = np.stack([np.fft.irfft(np.fft.rfft(rng.normal(size=n)) * shape, n) for _ in range(2)], axis=1)
    return (x / np.abs(x).max() * 0.7).astype(np.float32)


def loops() -> dict:
    """The game's own loops: ``tools/audio/effects.py`` makes the recordings."""
    return {"mo_water": lambda rate: _air(rate, 200, 1600, 1), "mo_flame": lambda rate: _air(rate, 90, 900, 2), "mo_wind": lambda rate: _air(rate, 160, 1500, 3)}


LOOPS = {**loops(), **{name: (lambda rate, i=i: _air(rate, 300 + 200 * i, 2400, 5 + i)) for i, (name, _v) in enumerate(AIR.values())}}


def begin(audio) -> None:
    audio.instead = INSTEAD
    d = audio.define                                       # stand-ins for the recordings
    d("mo_flap", wave="noise", freq=420, freq_end=1100, duration=0.12, attack=0.04, volume=0.18, lowpass=0.3)
    d("mo_gate", wave="noise", freq=500, freq_end=1500, duration=0.3, attack=0.1, volume=0.22, lowpass=0.3)
    d("mo_gate_blue", wave="noise", freq=700, freq_end=2200, duration=0.3, attack=0.1, volume=0.22, lowpass=0.4)
    d("mo_close", wave="noise", freq=1400, freq_end=5200, duration=0.2, attack=0.04, volume=0.3, lowpass=0.4)
    d("mo_spark", wave="sine", freq=620, freq_end=1050, duration=0.09, volume=0.3)
    d("mo_spark_night", wave="sine", freq=620, freq_end=1050, duration=0.09, volume=0.3)
    d("mo_reeds", wave="noise", freq=2600, freq_end=4200, duration=0.9, attack=0.6, volume=0.2)
    d("mo_lift", wave="noise", freq=300, freq_end=1800, duration=1.2, attack=0.4, volume=0.3)
    d("mo_press", wave="noise", freq=1600, freq_end=260, duration=1.2, attack=0.2, volume=0.3)
    d("mo_hour", wave="noise", freq=300, freq_end=900, duration=0.7, attack=0.3, volume=0.15)
    d("mo_hit", wave="sine", freq=130, freq_end=44, duration=0.4, volume=0.5)
    d("mo_splash", wave="noise", freq=1800, freq_end=300, duration=0.8, volume=0.4)
    d("mo_best", wave="noise", freq=500, freq_end=3000, duration=0.8, attack=0.3, volume=0.25)
    audio.warm(*SHOTS)
    audio.prepare_loops(LOOPS)


def end(audio) -> None:
    audio.instead = {}


def place(g, lamp: float) -> None:
    """Every frame: the water, the air of the hour, the wind, and the lamps. ``lamp``: 0..1, how near the closest gate is."""
    a = g.app.audio
    _hour, one, two, t = art3d.day(g.phase)
    quiet = 0.45 if g.dead else 1.0
    for key, (name, loud) in AIR.items():
        k = (1.0 - t if key == one else 0.0) + (t if key == two else 0.0)
        if one == two and key == one:
            k = 1.0
        if k > 0.01:                                           # one gives way to the other without a dip between them
            a.loop(name, LOOPS[name], loud * math.sqrt(k) * quiet)
    a.loop("mo_water", LOOPS["mo_water"], WATER * (1.25 if g.dead else 1.0))
    a.loop("mo_flame", LOOPS["mo_flame"], FLAME * quiet * (0.35 + 0.65 * lamp))
    if g.wind_level > 0.02:
        a.loop("mo_wind", LOOPS["mo_wind"], WIND * g.wind_level * quiet)


def flap(g) -> None:
    g.app.audio.play("mo_flap", 0.8, pitch=g.ear.uniform(0.95, 1.06), pan=-0.12)


def gate(g, moving: bool, close: bool) -> None:
    """One gate is one sound, however it was passed."""
    g.app.audio.play("mo_close" if close else "mo_gate_blue" if moving else "mo_gate", 0.95 if close else 0.8, pan=0.12 if close else -0.08)


def spark(g) -> None:
    """A drop of water, a little higher with every spark in a row; worth double at night, and heard twice."""
    g.app.audio.play("mo_spark_night" if g.night > 0.5 else "mo_spark", 0.9, pitch=1.04 ** min(g.chain - 1, 10), pan=0.1)

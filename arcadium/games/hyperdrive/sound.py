"""Hyperdrive's continuous sounds, made in code as seamless loops: the ship's drive, rushing air and the boost.

The drive is a synth note in six layers, each a little higher than the last; the
game crossfades the two nearest its speed, so the note climbs as the run gets
faster. Every partial falls on a whole number of cycles in the one-second loop
(see ``core.loopsynth``), so nothing clicks where the loop repeats.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.loopsynth import crossfade, finish, noise_band, spectrum

DRIVE_HZ = (55, 73, 98, 131, 175, 233)      # each layer's fundamental, from the start screen to top speed
LOOP_SECONDS = 1.0                          # one-hertz bins: every whole-number frequency loops cleanly


def drive_layer(rate: int, hz: int, seed: int = 0) -> np.ndarray:
    """One layer of the drive: a soft sawtooth with a copy 1 Hz above it (a slow shimmer between the two),
    a thin whine high above, and the hiss of the thrusters."""
    n = int(rate * LOOP_SECONDS)
    rng = np.random.default_rng(seed)
    spec = spectrum(n)
    m = 1
    while m * (hz + 1) < min(7000, len(spec) - 1):
        f = m * hz
        roll = 1.0 / (1.0 + (f / (hz * 5.0)) ** 2)              # a low-pass keeps it smooth
        for bin_, level in ((f, 1.0), (m * (hz + 1), 0.7 if m <= 8 else 0.0)):
            spec[bin_] += level * roll / m * np.exp(1j * rng.uniform(0, math.tau))
        m += 1
    whine = int(round(hz * 7.5))
    spec[whine] += 0.05 * np.exp(1j * rng.uniform(0, math.tau))
    noise_band(spec, n, rate, 500, 5000, 0.0035, rng, tilt=1.1)
    return finish(spec, n, 0.55, 13)


def air(rate: int, seed: int = 21) -> np.ndarray:
    """Air rushing past the canopy: a bright, airy hiss."""
    n = int(rate * 1.5)
    rng = np.random.default_rng(seed)
    spec = spectrum(n)
    noise_band(spec, n, rate, 500, 9000, 1.0, rng, tilt=0.55)
    return finish(spec, n, 0.5, 41)


def surge(rate: int, seed: int = 33) -> np.ndarray:
    """The boost: a shimmering open chord over a rush of high noise."""
    n = int(rate * LOOP_SECONDS)
    rng = np.random.default_rng(seed)
    spec = spectrum(n)
    for f, level in ((220, 0.8), (330, 0.7), (440, 0.55), (660, 0.4), (880, 0.25)):
        for df, k in ((0, 1.0), (1, 0.8), (-1, 0.6)):          # three voices a hertz apart beat slowly
            spec[f + df] += level * k * np.exp(1j * rng.uniform(0, math.tau))
    noise_band(spec, n, rate, 1500, 9000, 0.02, rng, tilt=0.7)
    return finish(spec, n, 0.5, 29)


def drive_mix(sp: float) -> list[tuple[int, float]]:
    """The two drive layers to play at speed ``sp`` (0..1) and their weights (equal-power crossfade)."""
    return crossfade(max(0.0, min(1.0, sp)) ** 0.85, len(DRIVE_HZ))


def loops() -> dict:
    """Every loop the game keeps playing, by key: what ``Audio.loop`` and ``Audio.warm_loop`` need."""
    out = {f"hd_drive{i}": (lambda rate, hz=hz, i=i: drive_layer(rate, hz, seed=i)) for i, hz in enumerate(DRIVE_HZ)}
    out.update(hd_air=air, hd_surge=surge)
    return out

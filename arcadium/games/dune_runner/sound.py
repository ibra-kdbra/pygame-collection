"""Dune Runner's continuous sounds, made in code as seamless loops: wind, the desert's air, crickets and rotors.

- **Wind** rushing past the running fox, in three layers from a low breath to a bright hiss; the game
  crossfades the two nearest its speed.
- **Breeze**: the desert's air by day, swelling and easing over six seconds.
- **Crickets** by night: three of them, chirping at their own pace.
- **Rotors**: the blue drone's buzz and the amber skimmer's lower, rougher growl, chopped by their blades.

Every component falls on a whole number of cycles in its loop, and every envelope repeats a whole number of
times in it (see ``core.loopsynth``), so nothing clicks where a loop repeats.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.loopsynth import crossfade, finish, noise_band, spectrum

WIND_BANDS = ((120.0, 1400.0, 1.1), (250.0, 3200.0, 0.8), (500.0, 7500.0, 0.55))   # low breath to bright hiss


def wind_layer(rate: int, i: int, seed: int = 0) -> np.ndarray:
    """One layer of the wind: a band of noise, from a low breath (0) to a bright hiss (2)."""
    lo, hi, tilt = WIND_BANDS[i]
    n = int(rate * 1.5)
    rng = np.random.default_rng(seed + i)
    spec = spectrum(n)
    noise_band(spec, n, rate, lo, hi, 1.0, rng, tilt=tilt)
    return finish(spec, n, 0.5, 37 + 11 * i)


def breeze(rate: int, seed: int = 41) -> np.ndarray:
    """The desert's air: soft low noise that swells and eases once a loop (six seconds)."""
    n = int(rate * 6.0)
    rng = np.random.default_rng(seed)
    spec = spectrum(n)
    noise_band(spec, n, rate, 90, 1800, 1.0, rng, tilt=1.3)
    x = np.fft.irfft(spec, n)
    t = np.arange(n) / n
    x *= 0.6 + 0.4 * np.sin(math.tau * t) ** 2 + 0.15 * np.sin(math.tau * 3 * t)      # a gust, and a ripple
    x *= 0.45 / max(1e-9, float(np.abs(x).max()))
    return np.stack([x, np.roll(x, 53)], axis=1).astype(np.float32)


def crickets(rate: int, seed: int = 7) -> np.ndarray:
    """Three crickets at 4.4, 3.9 and 5.1 kHz, each chirping in threes at its own pace, over a hush of night
    air. The loop is 4.2 s: every carrier and every chirp rate fits it a whole number of times."""
    seconds = 4.2
    n = int(rate * seconds)
    t = np.arange(n) / rate
    rng = np.random.default_rng(seed)
    out = np.zeros((n, 2))
    for hz, every, offset, pan in ((4400, 0.7, 0.05, -0.5), (3900, 1.05, 0.4, 0.45), (5100, 0.6, 0.27, 0.1)):
        k = round(hz * seconds) / seconds                         # whole cycles in the loop
        phase = ((t - offset) % every) / every * every            # seconds since this cricket's group began
        env = np.zeros(n)
        for c in range(3):                                         # three quick chirps, then quiet
            start = c * 0.055
            inside = (phase >= start) & (phase < start + 0.035)
            env += inside * np.sin(np.clip((phase - start) / 0.035, 0, 1) * math.pi) ** 2
        tone = np.sin(math.tau * k * t + rng.uniform(0, math.tau)) * env
        out[:, 0] += tone * (0.6 - 0.4 * pan)
        out[:, 1] += tone * (0.6 + 0.4 * pan)
    spec = spectrum(n)
    noise_band(spec, n, rate, 200, 2500, 1.0, rng, tilt=1.2)
    air = np.fft.irfft(spec, n)
    out += (air / max(1e-9, float(np.abs(air).max())) * 0.08)[:, None]
    out *= 0.5 / max(1e-9, float(np.abs(out).max()))
    return out.astype(np.float32)


def rotor(rate: int, hz: int, chop: int, rough: float, seed: int = 0) -> np.ndarray:
    """A drone's rotor: a buzzing note at ``hz`` chopped ``chop`` times a second by its blades, with
    ``rough`` noise for a skimmer's grit. One second long: every frequency is a whole number of hertz."""
    n = int(rate)
    t = np.arange(n) / rate
    rng = np.random.default_rng(seed)
    x = np.zeros(n)
    for m in range(1, 24):
        x += np.sin(math.tau * hz * m * t + rng.uniform(0, math.tau)) / m / (1 + (m / 9) ** 2)
    x *= 0.55 + 0.45 * np.sin(math.tau * chop * t) ** 2
    if rough:
        spec = spectrum(n)
        noise_band(spec, n, rate, 300, 4000, 1.0, rng, tilt=0.9)
        grit = np.fft.irfft(spec, n)
        x += grit / max(1e-9, float(np.abs(grit).max())) * rough * (0.5 + 0.5 * np.sin(math.tau * chop * t) ** 2)
    x *= 0.5 / max(1e-9, float(np.abs(x).max()))
    return np.stack([x, np.roll(x, 17)], axis=1).astype(np.float32)


def wind_mix(sp: float) -> list[tuple[int, float]]:
    """The two wind layers to play at speed ``sp`` (0..1) and their weights (equal-power crossfade)."""
    return crossfade(sp, len(WIND_BANDS))


def loops() -> dict:
    """Every loop the game keeps playing, by key: what ``Audio.loop`` and ``Audio.warm_loop`` need."""
    out = {f"dr_wind{i}": (lambda rate, i=i: wind_layer(rate, i)) for i in range(len(WIND_BANDS))}
    out.update(dr_breeze=breeze, dr_crickets=crickets,
               dr_rotor=lambda rate: rotor(rate, 96, 26, 0.0, seed=3),
               dr_skimmer=lambda rate: rotor(rate, 68, 19, 0.35, seed=5))
    return out


# one-shot sounds, defined on the game's audio (see ``Audio.define``)
SHOTS = {
    "dr_step": dict(wave="noise", freq=420, duration=0.07, attack=0.002, decay=0.05, sustain=0.0, release=0.02,
                    volume=0.22, lowpass=0.22),
    "dr_slide": dict(wave="noise", freq=300, freq_end=900, duration=0.3, attack=0.03, decay=0.12, sustain=0.3,
                     release=0.12, volume=0.22, lowpass=0.35),
    "dr_thump": dict(wave="sine", freq=110, freq_end=48, duration=0.18, attack=0.002, decay=0.1, sustain=0.2,
                     release=0.06, volume=0.4, noise_mix=0.25),
    "dr_sand": dict(wave="noise", freq=900, freq_end=180, duration=1.1, attack=0.05, decay=0.4, sustain=0.4,
                    release=0.4, volume=0.35, lowpass=0.4),
}

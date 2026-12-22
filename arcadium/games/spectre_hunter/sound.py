"""Spectre Hunter's sounds, made in code.

- **A bed for each place**, a seamless loop: wind and humming gas lamps in the streets, crickets among the graves, a
  clock in the manor's hall, gusts that whistle over the roofs, running water in the vaults, and a far choir at the
  last. Now and then something is heard over it (``FAR``): a church bell, an owl, a creaking board, a raven, a drip.
- **The blaster's hum** as it charges, in three layers that the game crossfades as the light gathers.
- **Voices**: a wisp's flutter, a poltergeist's moan and the presence of each boss, louder and to the side they are on.
- **One-shots** (``SHOTS``): footsteps for each kind of ground, how each spectre goes out, what breaks when it is hit.

Every tone falls on a whole number of cycles in its loop and every envelope repeats a whole number of times in it (see
``core.loopsynth``), so nothing clicks where a loop repeats.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.loopsynth import crossfade, noise_band, spectrum

TAU = math.tau


# ---------------------------------------------------------------------------- building blocks
class Loop:
    """A loop of ``seconds``: a clock, tones that fit it, noise that fits it, and swells that repeat with it."""

    def __init__(self, rate: int, seconds: float, seed: int):
        self.rate, self.seconds = rate, seconds
        self.n = int(rate * seconds)
        self.t = np.arange(self.n) / self.n                       # 0..1 across the loop
        self.rng = np.random.default_rng(seed)
        self.out = np.zeros((self.n, 2))

    def noise(self, lo: float, hi: float, tilt: float = 1.0) -> np.ndarray:
        spec = spectrum(self.n)
        noise_band(spec, self.n, self.rate, lo, hi, 1.0, self.rng, tilt=tilt)
        x = np.fft.irfft(spec, self.n)
        return x / max(1e-9, float(np.abs(x).max()))

    def tone(self, hz: float, vibrato: float = 0.0, beats: int = 0) -> np.ndarray:
        """A sine of about ``hz``, wavering by ``vibrato`` radians ``beats`` times a loop."""
        phase = TAU * round(hz * self.seconds) * self.t + self.rng.uniform(0, TAU)
        if vibrato:
            phase = phase + vibrato * np.sin(TAU * beats * self.t + self.rng.uniform(0, TAU))
        return np.sin(phase)

    def swell(self, times: int, depth: float = 0.5, power: float = 1.0) -> np.ndarray:
        """1 falling to 1 - ``depth`` and back, ``times`` a loop."""
        k = 0.5 + 0.5 * np.cos(TAU * times * self.t + self.rng.uniform(0, TAU))
        return 1.0 - depth * (1.0 - k ** power)

    def add(self, x, level: float, wide: int = 41, pan: float = 0.0) -> None:
        """Mix ``x`` in; the right ear hears it ``wide`` samples later, which opens it out."""
        self.out[:, 0] += x * level * min(1.0, 1.0 - pan)
        self.out[:, 1] += np.roll(x, wide) * level * min(1.0, 1.0 + pan)

    def done(self, peak: float = 0.5) -> np.ndarray:
        return (self.out * (peak / max(1e-9, float(np.abs(self.out).max())))).astype(np.float32)


# ---------------------------------------------------------------------------- the places
def town(rate: int) -> np.ndarray:
    """Night air between houses, and gas lamps humming."""
    s = Loop(rate, 7.0, 11)
    s.add(s.noise(70, 900, 1.5) * s.swell(1, 0.55) * s.swell(3, 0.2), 1.0, 61)
    s.add(s.noise(2200, 6000, 0.6) * s.swell(2, 0.5), 0.05, 23)
    for hz, level in ((100, 0.09), (200, 0.05), (300, 0.025)):
        s.add(s.tone(hz) * s.swell(5, 0.35), level, 7)
    return s.done()


def graveyard(rate: int) -> np.ndarray:
    """Damp wind in long grass, and two crickets that never quite agree."""
    s = Loop(rate, 8.4, 12)
    s.add(s.noise(110, 1500, 1.4) * s.swell(1, 0.6) * s.swell(4, 0.2), 1.0, 53)
    for hz, every, at, pan in ((3700, 1.05, 0.2, -0.6), (4300, 1.4, 0.75, 0.55)):
        phase = (s.t * s.seconds - at) % every
        env = sum(np.sin(np.clip((phase - c * 0.05) / 0.032, 0, 1) * math.pi) ** 2 for c in range(4))
        s.add(s.tone(hz) * env, 0.13, 0, pan)
    return s.done()


def manor(rate: int) -> np.ndarray:
    """A big closed room, and the clock in its hall."""
    s = Loop(rate, 8.0, 13)
    s.add(s.noise(45, 420, 1.2) * s.swell(1, 0.4), 1.0, 71)
    s.add(s.tone(58, 0.4, 2) * s.swell(2, 0.5), 0.16, 19)
    beat = s.t * s.seconds % 1.0                                  # a tick a second, tick and tock by turns
    tock = (s.t * s.seconds % 2.0) >= 1.0
    knock = np.exp(-beat * 95.0) * np.minimum(1.0, beat * 1500.0)
    s.add(knock * np.where(tock, s.tone(1180), s.tone(1520)), 0.2, 9, 0.35)
    s.add(knock * s.noise(900, 5000, 0.5), 0.14, 9, 0.35)
    return s.done()


def roofs(rate: int) -> np.ndarray:
    """High wind, whistling round the chimneys in the gusts."""
    s = Loop(rate, 9.0, 14)
    gust = s.swell(1, 0.6) * s.swell(2, 0.4)
    s.add(s.noise(120, 2400, 1.0) * gust, 1.0, 67)
    for hz, times in ((560, 2), (845, 3), (1130, 2)):              # noise so narrow that it sings
        s.add(s.noise(hz * 0.97, hz * 1.03, 0.0) * s.swell(times, 0.95, 2.0) * gust, 0.3, 31)
    return s.done()


def vaults(rate: int) -> np.ndarray:
    """Water running somewhere in the dark."""
    s = Loop(rate, 7.0, 15)
    s.add(s.noise(35, 240, 1.0) * s.swell(1, 0.3), 1.0, 83)
    trickle = sum(s.swell(k, 0.9, 3.0) for k in (23, 31, 47)) / 3
    s.add(s.noise(700, 3600, 0.8) * trickle, 0.3, 37, -0.3)
    s.add(s.tone(139, 0.8, 1) * s.swell(1, 0.7), 0.12, 29)
    return s.done()


def finale(rate: int) -> np.ndarray:
    """A choir too far off to be singing for you."""
    s = Loop(rate, 9.0, 16)
    for hz in (110.0, 164.8, 220.0, 261.6, 329.6, 440.0):
        for off in (-0.4, 0.4):                                    # two voices to a note
            v = sum(s.tone((hz + off) * k, 1.2 * k, 41 + int(5 * off)) / k ** 1.5 for k in (1, 2))
            s.add(v * s.swell(int(s.rng.integers(1, 4)), 0.6), 0.16 * (110.0 / hz) ** 0.4, 97)
    s.add(s.noise(300, 2600, 1.1) * s.swell(2, 0.6), 0.5, 59)
    return s.done()


BEDS = {"town": town, "graveyard": graveyard, "manor": manor, "roofs": roofs, "vaults": vaults, "finale": finale}
BED_LEVEL = {"town": 0.17, "graveyard": 0.2, "manor": 0.2, "roofs": 0.26, "vaults": 0.22, "finale": 0.17}
# heard now and then: name, volume, and the least and most seconds between
FAR = {"town": ("sh_bell", 0.13, 16.0, 34.0), "graveyard": ("sh_owl", 0.17, 9.0, 22.0), "manor": ("sh_creak", 0.2, 7.0, 18.0),
       "roofs": ("sh_caw", 0.14, 10.0, 24.0), "vaults": ("sh_drip", 0.2, 1.4, 5.0), "finale": ("sh_bell", 0.17, 11.0, 24.0)}


# ---------------------------------------------------------------------------- the blaster, and voices
def hum(rate: int, i: int) -> np.ndarray:
    """One layer of the blaster's hum: low as it wakes (0), bright and beating fast when it is full (2)."""
    s = Loop(rate, 1.0, 20 + i)
    hz, beat = ((128, 7), (204, 11), (344, 17))[i]
    for k in range(1, 9):
        s.add((s.tone(hz * k) + 0.6 * s.tone(hz * k + 3)) * s.swell(beat, 0.3), 1.0 / k ** (1.7 - 0.25 * i), 5 * k)
    s.add(s.noise(1800, 6000, 0.8) * s.swell(beat, 0.6), 0.1 + 0.12 * i, 13)
    return s.done()


def wisp(rate: int) -> np.ndarray:
    """A flame's flutter, with something humming in it."""
    s = Loop(rate, 3.0, 31)
    flutter = s.swell(31, 0.6) * s.swell(19, 0.5) * s.swell(4, 0.3)
    s.add(s.noise(260, 2600, 1.0) * flutter, 1.0, 27)
    s.add((s.tone(523, 5.0, 4) + 0.4 * s.tone(1046, 9.0, 4)) * s.swell(3, 0.7), 0.24, 33)
    return s.done()


def moan(rate: int) -> np.ndarray:
    """A poltergeist, sorry for itself: a voice that opens and closes twice over five seconds."""
    s = Loop(rate, 5.0, 32)
    mouth = s.swell(2, 1.0)                                        # 0 closed "oo" .. 1 open "ah"
    for k in range(1, 15):
        hz = 147.0 * k
        shut = math.exp(-((hz - 320) / 160) ** 2)
        ajar = math.exp(-((hz - 690) / 200) ** 2) + 0.5 * math.exp(-((hz - 1130) / 220) ** 2)
        s.add(s.tone(hz, 2.6 * k, 5) * (shut * (1.1 - mouth) + ajar * mouth + 0.02), 1.0, 9 + 4 * k)
    s.out *= (s.swell(2, 0.8) * s.swell(1, 0.4))[:, None]
    s.add(s.noise(500, 3000, 1.0) * s.swell(2, 0.8), 0.12, 45)
    return s.done()


def duchess(rate: int) -> np.ndarray:
    """The Mourning Duchess: a low lament, and skirts over a stone floor."""
    s = Loop(rate, 6.0, 33)
    for hz in (82.4, 123.5, 155.6, 164.8):
        s.add(sum(s.tone(hz * k, 0.9 * k, 13) / k ** 1.3 for k in (1, 2, 3)) * s.swell(2, 0.55), 0.3, 61)
    s.add(s.noise(1200, 5200, 0.7) * s.swell(3, 0.95, 2.0), 0.3, 47)
    return s.done()


def regent(rate: int) -> np.ndarray:
    """The Pale Regent: a deep note, and ice ringing over it."""
    s = Loop(rate, 6.0, 34)
    for hz in (65.4, 98.0, 130.8):
        s.add((s.tone(hz) + 0.7 * s.tone(hz + 0.5)) * s.swell(1, 0.4), 0.42, 71)
    for hz, times in ((1046.5, 3), (1318.5, 4), (1568.0, 5), (2093.0, 7), (2637.0, 2)):
        s.add((s.tone(hz) + s.tone(hz + 1.3)) * s.swell(times, 0.95, 3.0), 0.055, 37)
    s.add(s.noise(150, 900, 1.2) * s.swell(2, 0.5), 0.3, 53)
    return s.done()


HUMS = 3


def hum_mix(charge: float) -> list[tuple[int, float]]:
    """The two layers of the hum to play at ``charge`` (0..1) and their weights (equal-power crossfade)."""
    return crossfade(charge, HUMS)


def loops() -> dict:
    """Every loop, by key: what ``Audio.loop`` and ``Audio.warm_loop`` need. At most six play at once: a place's bed,
    two layers of the hum, a wisp, a poltergeist and a boss."""
    out = {f"sh_air_{name}": make for name, make in BEDS.items()}
    out.update({f"sh_hum{i}": (lambda rate, i=i: hum(rate, i)) for i in range(HUMS)})
    out.update(sh_wisp=wisp, sh_moan=moan, sh_duchess=duchess, sh_regent=regent)
    return out


# ---------------------------------------------------------------------------- one-shots (see Audio.define)
def _step(freq: float, duration: float, volume: float, lowpass: float) -> dict:
    return dict(wave="noise", freq=freq, duration=duration, attack=0.002, decay=duration * 0.7, sustain=0.0,
                release=duration * 0.3, volume=volume, lowpass=lowpass)


SHOTS = {
    # underfoot
    "sh_step_stone": _step(520, 0.055, 0.2, 0.3),
    "sh_step_grass": _step(900, 0.09, 0.15, 0.5),
    "sh_step_rug": _step(240, 0.07, 0.24, 0.12),
    "sh_step_slate": _step(1100, 0.05, 0.17, 0.42),
    "sh_rung": dict(wave="triangle", freq=210, freq_end=150, duration=0.07, attack=0.002, decay=0.05, sustain=0.0, release=0.02,
                    volume=0.22, noise_mix=0.2),
    "sh_thud": dict(wave="sine", freq=120, freq_end=52, duration=0.16, attack=0.002, decay=0.1, sustain=0.1, release=0.05,
                    volume=0.34, noise_mix=0.25),
    # the blaster
    "sh_ping": dict(wave="noise", freq=2400, freq_end=900, duration=0.09, attack=0.001, decay=0.06, sustain=0.0, release=0.03,
                    volume=0.2, lowpass=0.6),
    "sh_full": dict(wave="bell", freq=1318, duration=0.4, volume=0.22),
    # how each spectre goes out
    "sh_snuff": dict(wave="noise", freq=1800, freq_end=240, duration=0.28, attack=0.002, decay=0.16, sustain=0.1, release=0.1,
                     volume=0.3, lowpass=0.4),
    "sh_shade_out": dict(wave="saw", freq=170, freq_end=46, duration=0.6, attack=0.02, decay=0.3, sustain=0.3, release=0.25,
                         volume=0.24, vibrato=1.2, vibrato_rate=17, noise_mix=0.35),
    "sh_wail": dict(wave="triangle", freq=520, freq_end=1240, duration=0.55, attack=0.03, decay=0.25, sustain=0.4, release=0.2,
                    volume=0.2, vibrato=0.9, vibrato_rate=9),
    "sh_squeak": dict(wave="square", freq=2300, freq_end=1250, duration=0.16, attack=0.002, decay=0.1, sustain=0.2, release=0.05,
                      volume=0.1, duty=0.25, vibrato=1.5, vibrato_rate=38),
    # up to something
    "sh_growl": dict(wave="saw", freq=72, freq_end=128, duration=0.62, attack=0.08, decay=0.2, sustain=0.7, release=0.12,
                     volume=0.24, vibrato=1.6, vibrato_rate=23, noise_mix=0.3),
    "sh_flap": dict(wave="noise", freq=700, freq_end=260, duration=0.2, attack=0.01, decay=0.1, sustain=0.2, release=0.06,
                    volume=0.24, lowpass=0.3, vibrato=8.0, vibrato_rate=22),
    "sh_slam": dict(wave="noise", freq=260, freq_end=70, duration=0.26, attack=0.002, decay=0.16, sustain=0.1, release=0.08,
                    volume=0.4, lowpass=0.2),
    # what was thrown
    "sh_paper": dict(wave="noise", freq=2600, freq_end=1400, duration=0.22, attack=0.004, decay=0.12, sustain=0.2, release=0.08,
                     volume=0.2, lowpass=0.5),
    "sh_glass": dict(wave="bell", freq=2450, duration=0.35, volume=0.2, noise_mix=0.3),
    "sh_clang": dict(wave="bell", freq=620, duration=0.45, volume=0.22, noise_mix=0.12),
    # the bosses
    "sh_toll": dict(wave="bell", freq=98, duration=2.2, volume=0.5),
    "sh_pillar": dict(wave="noise", freq=420, freq_end=60, duration=0.5, attack=0.002, decay=0.26, sustain=0.2, release=0.2,
                      volume=0.4, lowpass=0.22),
    "sh_gather": dict(wave="triangle", freq=220, freq_end=660, duration=0.6, attack=0.2, decay=0.2, sustain=0.7, release=0.15,
                      volume=0.2, vibrato=0.5, vibrato_rate=12),
    # the lantern
    "sh_kindle": dict(wave="noise", freq=500, freq_end=2200, duration=0.4, attack=0.05, decay=0.2, sustain=0.2, release=0.15,
                      volume=0.24, lowpass=0.35),
    # far off (see FAR)
    "sh_bell": dict(wave="bell", freq=196, duration=2.4, volume=0.3),
    "sh_owl": dict(wave="sine", freq=370, freq_end=345, duration=0.95, attack=0.05, decay=0.3, sustain=0.7, release=0.25, volume=0.24,
                   vibrato=0.35, vibrato_rate=6),
    "sh_creak": dict(wave="saw", freq=128, freq_end=205, duration=0.5, attack=0.08, decay=0.2, sustain=0.5, release=0.15,
                     volume=0.12, vibrato=2.0, vibrato_rate=31),
    "sh_caw": dict(wave="saw", freq=760, freq_end=560, duration=0.26, attack=0.015, decay=0.1, sustain=0.6, release=0.08,
                   volume=0.13, vibrato=1.4, vibrato_rate=44, noise_mix=0.3),
    "sh_drip": dict(wave="sine", freq=900, freq_end=1500, duration=0.09, attack=0.001, decay=0.06, sustain=0.0, release=0.03,
                    volume=0.24),
}
STEPS = {"town": "sh_step_stone", "graveyard": "sh_step_grass", "manor": "sh_step_rug", "roofs": "sh_step_slate",
         "vaults": "sh_step_stone", "finale": "sh_step_stone"}
GOES = {"wisp": ("sh_snuff", 0.5), "shade": ("sh_shade_out", 0.5), "poltergeist": ("sh_wail", 0.45), "bat": ("sh_squeak", 0.45)}
BREAKS = ("sh_paper", "sh_glass", "sh_clang")                     # a book, a bottle, a candlestick

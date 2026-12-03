"""Sound definitions that games write: plain data, no NumPy needed.

:class:`Sfx` describes a sound effect in a few numbers; :mod:`arcadium.core.sfx`
turns it into audio. Keeping it here lets games (and the app) import it even on
a system without NumPy, where audio is simply switched off.
"""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Sfx:
    wave: str = "square"        # sine | square | saw | triangle | noise | pluck | bell
    freq: float = 440.0
    freq_end: float | None = None  # exponential slide target
    duration: float = 0.2
    attack: float = 0.005
    decay: float = 0.08
    sustain: float = 0.6         # level after decay
    release: float = 0.06
    volume: float = 0.5
    duty: float = 0.5
    vibrato: float = 0.0         # depth in semitones
    vibrato_rate: float = 6.0
    arp: tuple = ()              # ((time, frequency multiplier), ...)
    lowpass: float = 1.0         # 0..1 brightness (1 = no extra filtering)
    noise_mix: float = 0.0       # blend shaped noise into tonal waves
    harmonics: tuple = ()        # additive partial amplitudes for sine
    seed: int = 1


def pitched(s: Sfx, factor: float) -> Sfx:
    return replace(s, freq=s.freq * factor, freq_end=(s.freq_end * factor) if s.freq_end else None)


def midi_to_freq(m: float) -> float:
    return 440.0 * 2.0 ** ((m - 69) / 12.0)

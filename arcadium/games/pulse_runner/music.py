"""Procedural soundtrack for Pulse Runner.

Each level renders one waveform from its chart, so every drum hit lands exactly on a beat of the
track. Instruments are tiny numpy recipes (no samples): kick, snare, hats, bass, lead, pad and a
riser. The result is cached per level and sliced for practice restarts.
"""

from __future__ import annotations

import math
import random

try:
    import numpy as np
except ImportError:      # the game still plays, just without its own music
    np = None

_CACHE: dict = {}


def available() -> bool:
    return np is not None


def _midi(m: float) -> float:
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


class _Kit:
    """Instrument recipes at one sample rate, memoised by pitch and length."""

    def __init__(self, rate: int):
        self.rate = rate
        self.memo: dict = {}
        r = rate
        t = np.arange(int(0.24 * r)) / r
        sweep = 46 + 150 * np.exp(-t * 30)
        kick = np.sin(2 * math.pi * np.cumsum(sweep) / r) * np.exp(-t * 12.5)
        kick[: int(0.002 * r)] += np.linspace(0.6, 0, int(0.002 * r))
        self.kick = kick * 1.0
        rng = np.random.default_rng(7)
        n = int(0.2 * r)
        tt = np.arange(n) / r
        noise = rng.uniform(-1, 1, n)
        self.snare = (noise * np.exp(-tt * 19) * 0.75 + np.sin(2 * math.pi * 185 * tt) * np.exp(-tt * 26) * 0.55)
        hn = rng.uniform(-1, 1, int(0.25 * r))
        hn = hn - np.concatenate(([0.0], hn[:-1]))
        ht = np.arange(len(hn)) / r
        self.hat = hn[: int(0.05 * r)] * np.exp(-ht[: int(0.05 * r)] * 75)
        self.open_hat = hn * np.exp(-ht * 14) * 0.7
        riser_n = int(1.9 * r)
        rt = np.arange(riser_n) / r
        rn = rng.uniform(-1, 1, riser_n)
        self.riser = rn * (rt / rt[-1]) ** 2.2 * 0.5
        self.rng = rng

    def tone(self, kind: str, freq: float, n: int):
        key = (kind, round(freq, 2), n)
        hit = self.memo.get(key)
        if hit is not None:
            return hit
        r = self.rate
        t = np.arange(n) / r
        ph = 2 * math.pi * freq * t
        if kind == "bass":
            w = np.sin(ph) + 0.55 * np.sin(2 * ph) + 0.28 * np.sin(3 * ph) + 0.12 * np.sin(5 * ph)
            env = np.minimum(1.0, t / 0.004) * np.exp(-t * 2.6)
            tail = min(n, int(0.03 * r))
            env[-tail:] *= np.linspace(1, 0, tail)
            out = w * env * 0.5
        elif kind == "lead":
            vib = 1 + 0.004 * np.sin(2 * math.pi * 5.6 * t) * np.minimum(1.0, t / 0.2)
            p2 = 2 * math.pi * np.cumsum(freq * vib) / r
            w = np.sin(p2) + 0.33 * np.sin(3 * p2) + 0.2 * np.sin(5 * p2) + 0.14 * np.sin(7 * p2)
            env = np.minimum(1.0, t / 0.006) * (0.35 + 0.65 * np.exp(-t * 5.5))
            tail = min(n, int(0.06 * r))
            env[-tail:] *= np.linspace(1, 0, tail)
            out = w * env * 0.3
        elif kind == "arp":
            w = np.sin(ph) + 0.4 * np.sin(2 * ph)
            out = w * np.exp(-t * 14) * 0.22
        else:   # pad
            w = np.sin(ph) + 0.5 * np.sin(ph * 1.003 * 2) + 0.25 * np.sin(ph * 0.997 * 3)
            att = int(0.35 * r)
            env = np.ones(n)
            env[:att] = np.linspace(0, 1, att)
            tail = min(n, int(0.4 * r))
            env[-tail:] *= np.linspace(1, 0, tail)
            out = w * env * 0.09
        self.memo[key] = out
        return out


def render(level, tr, rate: int, channels: int):
    """Return raw 16-bit PCM bytes for the whole level, or None when numpy is missing."""
    if np is None:
        return None
    key = (level.id, rate, channels)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    kit = _Kit(rate)
    m = level.music
    beat = tr.beat_s
    step = beat / 4
    bars = tr.bars
    total = int((tr.end_beat + 6) * beat * rate)
    bus_low = np.zeros(total + rate)       # bass, pad, arp: ducked by the kick
    bus_top = np.zeros(total + rate)       # drums, lead
    duck = np.ones(total + rate)
    scale = m["scale"]
    rnd = random.Random(int(level.id) * 977)

    def deg_freq(deg: int, octave: int = 0) -> float:
        o, d = divmod(deg, len(scale))
        return _midi(m["root"] + scale[d] + 12 * (o + octave))

    def put(bus, buf, t_s: float, gain: float = 1.0):
        i = int(t_s * rate)
        if i >= len(bus):
            return
        j = min(len(bus), i + len(buf))
        bus[i:j] += buf[: j - i] * gain

    kick_decay = np.exp(-np.arange(int(0.2 * rate)) / rate * 9.0)
    prog = m["prog"]
    lead_deg = 9
    for bi in range(bars + 1):
        flavor = tr.flavors[bi] if bi < bars else "outro"
        t0 = bi * 4 * beat
        root = prog[bi % len(prog)]
        # pad: one soft chord per bar
        if flavor != "intro" or bi % 2 == 0:
            for off in (0, 2, 4):
                put(bus_low, kit.tone("pad", deg_freq(root + off, 1), int(4 * beat * rate)), t0)
        # drums
        kicks: tuple = ()
        if flavor in ("verse", "drop"):
            kicks = (0, 4, 8, 12) if m["kick"] == "four" else (0, 6, 10)
            if flavor == "drop" and tr.bpm > 130:
                kicks = kicks + (14,) if bi % 2 else kicks
        elif flavor == "intro":
            kicks = (0, 8)
        elif flavor == "outro":
            kicks = (0,) if bi == bars else ()
        for s in kicks:
            ts = t0 + s * step
            put(bus_top, kit.kick, ts, 0.9)
            i = int(ts * rate)
            if i < len(duck):
                seg = duck[i:i + len(kick_decay)]
                seg *= 1 - 0.55 * kick_decay[: len(seg)]
        if flavor in ("verse", "drop"):
            for s in (4, 12):
                put(bus_top, kit.snare, t0 + s * step, 0.55 if flavor == "verse" else 0.7)
        # hats
        if flavor in ("verse", "drop", "break", "intro"):
            if m["hat"] == "sixteenth" and flavor == "drop":
                pat = range(16)
            elif flavor == "intro":
                pat = (4, 12)
            else:
                pat = (2, 6, 10, 14)
            for s in pat:
                g = 0.3 if s % 4 else 0.22
                put(bus_top, kit.hat, t0 + s * step, g * (0.6 if flavor == "break" else 1.0))
            if flavor in ("verse", "drop"):
                put(bus_top, kit.open_hat, t0 + 14 * step, 0.2)
        # bass
        if flavor in ("verse", "drop", "outro"):
            for s in m["bass"]:
                oct_up = 1 if (s % 8 == 6 and flavor == "drop") else 0
                n = int(step * 2 * rate * 0.9)
                put(bus_low, kit.tone("bass", deg_freq(root, oct_up - 1), n), t0 + s * step, 0.8)
        # arp in the break, light sparkle in the drop
        if flavor in ("break", "intro") or (flavor == "drop" and bi % 2 == 0):
            for s in range(0, 16, 2 if flavor == "drop" else 1):
                idx = (0, 2, 4, 2)[(s // (2 if flavor == "drop" else 1)) % 4]
                d = root + idx + (7 if (s // 4) % 2 else 0)
                put(bus_low, kit.tone("arp", deg_freq(d, 2), int(step * 1.8 * rate)), t0 + s * step,
                    0.7 if flavor == "break" else 0.45)
        # lead
        if flavor == "drop" or (flavor == "verse" and bi % 4 == 3):
            s = 0
            while s < 16:
                length = rnd.choice((2, 2, 3, 4, 4, 6))
                if rnd.random() < m["lead"] * (0.7 if flavor == "verse" else 1.0):
                    if s == 0:
                        lead_deg = root + 7 + rnd.choice((0, 2, 4))
                    else:
                        lead_deg += rnd.choice((-2, -1, -1, 1, 1, 2, 0))
                    lead_deg = max(root + 4, min(root + 11, lead_deg))
                    n = int(min(length, 16 - s) * step * rate)
                    put(bus_top, kit.tone("lead", deg_freq(lead_deg, 1), n), t0 + s * step, 0.8)
                s += length
        # riser into the next section
        nxt = tr.flavors[bi + 1] if bi + 1 < bars else "outro"
        if flavor == "break" and nxt == "drop":
            put(bus_top, kit.riser, t0 + 4 * beat - 1.9, 0.5)
    mix = bus_low * duck + bus_top
    mix = mix[:total]
    fade = int(1.2 * rate)
    mix[-fade:] *= np.linspace(1, 0, fade)
    mix = np.tanh(mix * 1.25) * 0.82
    pcm = (np.clip(mix, -1, 1) * 30000).astype(np.int16)
    if channels > 1:
        pcm = np.repeat(pcm, channels)
    data = pcm.tobytes()
    _CACHE[key] = data
    return data


def slice_from(data: bytes, t: float, rate: int, channels: int) -> bytes:
    """Audio starting ``t`` seconds in, aligned to a whole frame."""
    frame = 2 * channels
    off = max(0, int(t * rate)) * frame
    return data[off:]


def clear() -> None:
    _CACHE.clear()

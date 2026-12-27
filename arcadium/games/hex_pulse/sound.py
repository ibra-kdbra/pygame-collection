"""What Hex Pulse sounds like: the places themselves, and no instruments.

A place keeps time with what is in it: knocks on lacquered wood, a clock, ice, hammers, wind in a sail. Its walls land in
its own material, on the beat; air rises before each one, so a wall can be heard coming. The recordings are made by
``tools/audio/more_effects.py``.
"""

from __future__ import annotations

import math

import numpy as np

from .render import SECTOR
from .track import BAR, PLACES

# what a place does on the sixteen steps of a bar: X its main sound, o the lighter one; the second line joins in later
BEATS = {
    "lacquer": ("....X.......X...", "......o.......oo"),
    "clockwork": ("X...X...X...X...", "..o...o...o...o."),
    "ice": ("........X.......", "...o......o..o.."),
    "foundry": ("..X...X...X...X.", "...o...o...o.ooo"),
    "above": ("X.......X.......", "....o.o.....o..o"),
}
# something far off, now and then: recordings of things that other games use too
FAR = {"lacquer": ("mt_creak", 0.45), "clockwork": ("sk_steel", 0.4), "ice": ("tb_groan", 0.55), "foundry": ("lm_chain", 0.45), "above": ("tb_gust", 0.6)}
BED = {"lacquer": 0.30, "clockwork": 0.26, "ice": 0.34, "foundry": 0.34, "above": 0.36}
# the shared sounds the results and trophies use are played on instruments
INSTEAD = {"win": "hx_best", "lose": None, "powerup": "hx_best", "bell": "hx_best"}


def _air(rate: int, lo: float, hi: float, seed: int) -> np.ndarray:
    """Moving air without a seam: the stand-in for the recorded loops."""
    n = rate * 4
    f = np.fft.rfftfreq(n, 1 / rate)
    shape = (f / lo) / (1 + (f / lo) ** 2) / (1 + (f / hi) ** 4)
    rng = np.random.default_rng(seed)
    x = np.stack([np.fft.irfft(np.fft.rfft(rng.normal(size=n)) * shape, n) for _ in range(2)], axis=1)
    return (x / np.abs(x).max() * 0.7).astype(np.float32)


def loops() -> dict:
    out = {f"hx_bed_{p}": (lambda rate, i=i: _air(rate, 90 + 60 * i, 700 + 300 * i, i)) for i, p in enumerate(PLACES)}
    out["hx_air"] = lambda rate: _air(rate, 500, 2600, 9)
    return out


def begin(audio) -> None:
    audio.instead = INSTEAD
    d = audio.define                                       # stand-ins for the recordings
    for i, p in enumerate(PLACES):
        d(f"hx_wall_{p}", wave="sine", freq=130 - 10 * i, freq_end=44, duration=0.3, volume=0.3)
        d(f"hx_beat_{p}", wave="noise", freq=900 + 300 * i, freq_end=500, duration=0.05, volume=0.15)
        d(f"hx_off_{p}", wave="noise", freq=1500 + 300 * i, freq_end=900, duration=0.04, volume=0.1)
    d("hx_near", wave="noise", freq=1400, freq_end=5200, duration=0.2, attack=0.04, volume=0.25, lowpass=0.4)
    d("hx_break", wave="noise", freq=5200, freq_end=900, duration=0.3, volume=0.35)
    d("hx_fall", wave="noise", freq=300, freq_end=5000, duration=0.7, attack=0.6, volume=0.3)
    d("hx_land", wave="sine", freq=90, freq_end=34, duration=0.9, volume=0.4)
    d("hx_start", wave="noise", freq=300, freq_end=3000, duration=0.4, attack=0.3, volume=0.25)
    d("hx_end", wave="noise", freq=700, freq_end=60, duration=0.9, volume=0.5, lowpass=0.3)
    d("hx_best", wave="noise", freq=800, freq_end=4000, duration=0.5, attack=0.2, volume=0.25)
    audio.warm("hx_start", "hx_near", "hx_break", "hx_fall", "hx_land", "hx_end", *(f"hx_{k}_{p}" for p in PLACES for k in ("wall", "beat", "off")))
    audio.prepare_loops(loops())


def end(audio) -> None:
    audio.instead = {}


def place(g) -> None:
    """Every frame: the air of the place, and the air the next wall pushes along."""
    a, tr, made = g.app.audio, g.track, loops()
    name = PLACES[tr.place]
    inside = any(r.D and r.landed and not r.cleared for r in g.rows)
    a.loop(f"hx_bed_{name}", made[f"hx_bed_{name}"], BED[name] * (0.35 if g.dead else 1.5 if inside else 1.0))
    rise, pan = 0.0, 0.0
    if g.started and not g.dead:
        ahead = [r for r in g.rows if not r.landed]
        if ahead:
            k = 1 - (ahead[0].T - g.now) / 4
            if k > 0:
                rise = 0.30 * k ** 2.6
                gap = next((s for s in range(6) if not (ahead[0].mask >> s) & 1), 0)
                pan = 0.4 * math.cos((gap + 0.5) * SECTOR + g.rot)      # it comes from where the way out is
    a.loop("hx_air", made["hx_air"], max(rise, 0.002), pan)


def wall(g, row) -> None:
    g.app.audio.play(f"hx_wall_{PLACES[g.track.place]}", 1.0)


def step(g, s: int) -> None:
    """The place's own pulse. A wall that lands on the same step is heard instead of it."""
    tr, at = g.track, s - g.track.start
    if tr.end - s == 6:
        g.app.audio.play("hx_fall", 0.8)
        g.feel("fall")
    if any(r.T == s for r in g.rows) or tr.end - s < 6:
        return
    main, more = BEATS[PLACES[tr.place]]
    q = at % BAR
    if main[q] == "X":
        g.app.audio.play(f"hx_beat_{PLACES[tr.place]}", 0.9)
    elif more[q] == "o" and at >= 2 * BAR:
        g.app.audio.play(f"hx_off_{PLACES[tr.place]}", 0.7)
    elif s >= g.far_at and at > BAR and not any(abs(r.T - s) < 3 for r in g.rows):
        g.far_at = s + g.ear.uniform(44, 84)
        name, volume = FAR[PLACES[tr.place]]
        angle = g.ear.uniform(0, math.tau)
        g.app.audio.play(name, volume, pan=0.5 * math.cos(angle))
        g._fx("far", angle=angle)

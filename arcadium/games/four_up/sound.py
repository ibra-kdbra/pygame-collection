"""What Four Up sounds like: fired clay and wood in a quiet room, and no instruments.

Nothing runs underneath, because a steady noise is heard as running water. Between the discs it is silent, and now and then one
thing of the workshop is heard alone. The recordings are made by ``tools/audio/more_effects.py``.
"""

from __future__ import annotations

import random
import time

# the shared sounds the results and trophies use are played on instruments; the trophy's own moment is chosen in ``game.py``
INSTEAD = {"win": "fu_best", "lose": None, "powerup": "fu_best", "bell": None}
SHOTS = ("fu_let", "fu_land", "fu_wood", "fu_ring", "fu_bead", "fu_slat", "fu_box", "fu_box_few", "fu_shut", "fu_full", "fu_even", "fu_won", "fu_lost", "fu_best")
# what is heard in each mode's hour, as often as it is named; and where it comes from, left to right
HOUR = {"Vs CPU": "bird bird bird pop pop pop creak tool cloth", "Vs CPU Hard": "pop pop pop pop creak creak owl", "2 Players": "pop pop pop creak tool tool cloth bird"}
FROM = {"bird": (0.35, 0.65), "pop": (-0.8, -0.6), "creak": (-0.5, 0.5), "tool": (0.5, 0.85), "cloth": (-0.7, -0.4), "owl": (0.3, 0.6)}
GAP = (1.2, 3.8)                 # seconds from one to the next


def begin(audio) -> None:
    d = audio.define                                       # stand-ins for the recordings
    d("fu_let", wave="noise", freq=2400, freq_end=1600, duration=0.03, volume=0.10, lowpass=0.5)
    d("fu_land", wave="sine", freq=1040, freq_end=900, duration=0.07, volume=0.3)
    d("fu_wood", wave="sine", freq=240, freq_end=110, duration=0.11, volume=0.45)
    d("fu_ring", wave="sine", freq=1250, freq_end=1200, duration=0.12, volume=0.25)
    d("fu_bead", wave="sine", freq=2350, freq_end=2250, duration=0.05, volume=0.25)
    d("fu_slat", wave="noise", freq=500, freq_end=1400, duration=0.22, volume=0.3, lowpass=0.4)
    d("fu_box", wave="noise", freq=900, freq_end=180, duration=0.7, volume=0.4, lowpass=0.35)
    d("fu_box_few", wave="noise", freq=900, freq_end=180, duration=0.4, volume=0.35, lowpass=0.35)
    d("fu_shut", wave="sine", freq=200, freq_end=110, duration=0.1, volume=0.35)
    d("fu_full", wave="sine", freq=700, freq_end=620, duration=0.06, volume=0.25)
    d("fu_even", wave="sine", freq=900, freq_end=820, duration=0.1, volume=0.3)
    d("fu_won", wave="sine", freq=880, freq_end=1500, duration=0.6, volume=0.3)
    d("fu_lost", wave="sine", freq=135, freq_end=66, duration=0.3, volume=0.4)
    d("fu_best", wave="sine", freq=1000, freq_end=1300, duration=0.3, volume=0.25)
    audio.warm(*SHOTS)


def side(col: float) -> float:
    return (col - 3) / 3 * 0.5


def let(g, col: int) -> None:
    g.audio.play("fu_let", 0.8, pan=side(col))


def land(g, d, hard: float) -> None:
    """On the wood of the slat, or on the disc below: a little higher with every row. ``hard``: how fast it came, 0 to 1."""
    g.audio.play("fu_wood" if d.r == 0 else "fu_land", 0.62 + 0.38 * hard, pitch=1.03 ** d.r * (1.0 if d.p == 0 else 1.08), pan=side(d.c))


class Place:
    """One thing of the workshop at a time, and then another one."""

    def __init__(self, mode: str):
        self.rng = random.Random(time.monotonic_ns())      # dice of its own: what is heard must not change what is played
        self.names, self.last, self.again = HOUR[mode].split(), "", ""
        self.wait = self.rng.uniform(1.0, 2.5)

    def update(self, g, dt: float) -> None:
        self.wait -= dt
        if self.wait > 0:
            return
        name = self.again or self.rng.choice([n for n in self.names if n != self.last])
        if g.audio.play(f"fu_{name}", self.rng.uniform(0.7, 1.0), pan=self.rng.uniform(*FROM[name])) is None:
            self.wait = 0.2                                # a disc was louder: a moment later, then
            return
        # a fire pops twice and a bird answers itself
        self.again = name if name in ("pop", "bird") and not self.again and self.rng.random() < 0.5 else ""
        self.wait, self.last = self.rng.uniform(0.12, 0.3) if self.again == "pop" else self.rng.uniform(0.7, 1.1) if self.again else self.rng.uniform(*GAP), name

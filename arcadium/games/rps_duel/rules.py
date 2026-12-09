"""Gesture rules and the adapting CPU for Hand Duel (no pygame).

Classic uses rock, paper and scissors. Elements adds two original gestures, fire and water, so that
every gesture beats exactly two others and loses to the other two (a balanced five-way cycle).
"""

from __future__ import annotations

import math
import random

CLASSIC = ("rock", "paper", "scissors")
ELEMENTS = ("rock", "paper", "scissors", "fire", "water")
# winner -> {loser: verb}; each gesture beats exactly two others in Elements
BEATS = {
    "rock": {"scissors": "crushes", "fire": "smothers"},
    "paper": {"rock": "covers", "water": "soaks up"},
    "scissors": {"paper": "cuts", "fire": "snuffs out"},
    "fire": {"paper": "burns", "water": "boils away"},
    "water": {"rock": "erodes", "scissors": "rusts"},
}
# order around the rule wheel: every gesture beats the next two clockwise (classic: the next one)
WHEEL = {
    "Classic": ("rock", "scissors", "paper"),
    "Elements": ("rock", "scissors", "fire", "paper", "water"),
}


def gestures(mode: str | None) -> tuple[str, ...]:
    return ELEMENTS if mode == "Elements" else CLASSIC


def outcome(a: str, b: str, pool: tuple[str, ...]) -> int:
    """+1 if ``a`` beats ``b``, -1 if it loses, 0 for a tie (only within ``pool``)."""
    if a == b:
        return 0
    if b in BEATS[a] and b in pool:
        return 1
    if a in BEATS[b] and a in pool:
        return -1
    raise ValueError(f"no rule between {a} and {b}")


def beaten_by(g: str, pool: tuple[str, ...]) -> list[str]:
    """Gestures in ``pool`` that beat ``g``."""
    return [h for h in pool if g in BEATS[h]]


def beats(g: str, pool: tuple[str, ...]) -> list[str]:
    return [h for h in BEATS[g] if h in pool]


class Mind:
    """Predicts the player's next gesture from frequencies and a two-move Markov chain."""

    EPS = 0.26          # how much of the prediction is replaced by pure randomness
    TEMP = 0.32         # softmax temperature when picking the counter

    def __init__(self, pool: tuple[str, ...], rng: random.Random | None = None):
        self.pool = pool
        self.n = len(pool)
        self.rng = rng or random.Random(random.getrandbits(32))
        self.history: list[int] = []
        self.freq = [0.0] * self.n
        self.order1: dict[int, list[float]] = {}
        self.order2: dict[tuple[int, int], list[float]] = {}
        # win table: payoff[c][p] for CPU move c against player move p
        self.payoff = [[outcome(c, p, pool) if c != p else 0 for p in pool] for c in pool]

    def observe(self, move: str) -> None:
        m = self.pool.index(move)
        h = self.history
        if h:
            self.order1.setdefault(h[-1], [0.0] * self.n)[m] += 1
        if len(h) >= 2:
            self.order2.setdefault((h[-2], h[-1]), [0.0] * self.n)[m] += 1
        self.freq = [f * 0.92 for f in self.freq]
        self.freq[m] += 1
        h.append(m)

    def predict(self) -> list[float]:
        n = self.n
        uniform = [1 / n] * n
        h = self.history
        if len(h) < 2:
            return uniform
        total = sum(self.freq) + 0.3 * n
        pf = [(f + 0.3) / total for f in self.freq]
        p = [0.3 * x for x in pf]
        c1 = self.order1.get(h[-1])
        if c1:
            s = sum(c1)
            w = min(1.0, s / 5) * 0.3
            p = [a + w * (c + 0.2) / (s + 0.2 * n) for a, c in zip(p, c1, strict=True)]
        else:
            w = 0.0
        c2 = self.order2.get((h[-2], h[-1]))
        if c2:
            s = sum(c2)
            w2 = min(1.0, s / 3) * 0.55
            p = [a + w2 * (c + 0.2) / (s + 0.2 * n) for a, c in zip(p, c2, strict=True)]
        norm = sum(p)
        p = [x / norm for x in p]
        return [(1 - self.EPS) * x + self.EPS / n for x in p]

    def choose(self) -> str:
        """Pick the gesture with the best expected result against the predicted distribution."""
        pred = self.predict()
        ev = [sum(pred[p] * self.payoff[c][p] for p in range(self.n)) for c in range(self.n)]
        if self.rng.random() < 0.12:                  # pure noise keeps it from feeling mechanical
            return self.pool[self.rng.randrange(self.n)]
        top = max(ev)
        w = [math.exp((e - top) / self.TEMP) for e in ev]
        r = self.rng.random() * sum(w)
        acc = 0.0
        for i, x in enumerate(w):
            acc += x
            if r <= acc:
                return self.pool[i]
        return self.pool[-1]

"""Easing curves, frame-rate independent smoothing and a tiny tween runner."""

from __future__ import annotations

import math
from collections.abc import Callable

Ease = Callable[[float], float]


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else hi if v > hi else v


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def inv_lerp(a: float, b: float, v: float) -> float:
    return 0.0 if a == b else (v - a) / (b - a)


def remap(v: float, a0: float, a1: float, b0: float, b1: float) -> float:
    return lerp(b0, b1, inv_lerp(a0, a1, v))


def lerp_color(c1, c2, t: float):
    t = clamp(t)
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(len(c1)))


def damp(current: float, target: float, rate: float, dt: float) -> float:
    """Exponential smoothing that behaves the same at any frame rate.

    ``rate`` is roughly "how many times per second we close the gap".
    """
    return target + (current - target) * math.exp(-rate * dt)


def approach(current: float, target: float, step: float) -> float:
    if current < target:
        return min(current + step, target)
    return max(current - step, target)


# --------------------------------------------------------------------------- easing


def linear(t: float) -> float:
    return t


def in_quad(t: float) -> float:
    return t * t


def out_quad(t: float) -> float:
    return 1 - (1 - t) * (1 - t)


def in_out_quad(t: float) -> float:
    return 2 * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 2 / 2


def out_cubic(t: float) -> float:
    return 1 - (1 - t) ** 3


def in_cubic(t: float) -> float:
    return t * t * t


def in_out_cubic(t: float) -> float:
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def out_quint(t: float) -> float:
    return 1 - (1 - t) ** 5


def in_out_sine(t: float) -> float:
    return -(math.cos(math.pi * t) - 1) / 2


def out_back(t: float, s: float = 1.70158) -> float:
    t -= 1
    return t * t * ((s + 1) * t + s) + 1


def out_elastic(t: float) -> float:
    if t in (0.0, 1.0):
        return t
    return 2 ** (-10 * t) * math.sin((t * 10 - 0.75) * (2 * math.pi / 3)) + 1


def out_bounce(t: float) -> float:
    n, d = 7.5625, 2.75
    if t < 1 / d:
        return n * t * t
    if t < 2 / d:
        t -= 1.5 / d
        return n * t * t + 0.75
    if t < 2.5 / d:
        t -= 2.25 / d
        return n * t * t + 0.9375
    t -= 2.625 / d
    return n * t * t + 0.984375


def pulse(time: float, speed: float = 1.0) -> float:
    """0..1..0 sine pulse, handy for blinking prompts and idle animation."""
    return 0.5 - 0.5 * math.cos(time * speed * math.tau)


# --------------------------------------------------------------------------- tweens


class Tween:
    __slots__ = ("obj", "attr", "start", "end", "duration", "ease", "elapsed", "delay", "on_done", "done")

    def __init__(self, obj, attr, end, duration, ease: Ease = out_cubic, delay=0.0, on_done=None):
        self.obj = obj
        self.attr = attr
        self.start = None
        self.end = end
        self.duration = max(duration, 1e-6)
        self.ease = ease
        self.elapsed = 0.0
        self.delay = delay
        self.on_done = on_done
        self.done = False

    def update(self, dt: float) -> None:
        if self.delay > 0:
            self.delay -= dt
            if self.delay > 0:
                return
            dt = -self.delay
        if self.start is None:
            self.start = getattr(self.obj, self.attr)
        self.elapsed += dt
        t = clamp(self.elapsed / self.duration)
        k = self.ease(t)
        s, e = self.start, self.end
        if isinstance(s, tuple):
            value = tuple(a + (b - a) * k for a, b in zip(s, e, strict=False))
        else:
            value = s + (e - s) * k
        setattr(self.obj, self.attr, value)
        if t >= 1.0:
            self.done = True
            if self.on_done:
                self.on_done()


class Tweener:
    """Owns a list of running tweens. Scenes create one and update it each frame."""

    def __init__(self):
        self.items: list[Tween] = []

    def to(self, obj, attr, end, duration, ease: Ease = out_cubic, delay=0.0, on_done=None) -> Tween:
        # A new tween on the same attribute replaces the old one.
        self.items = [tw for tw in self.items if not (tw.obj is obj and tw.attr == attr)]
        tw = Tween(obj, attr, end, duration, ease, delay, on_done)
        self.items.append(tw)
        return tw

    def update(self, dt: float) -> None:
        if not self.items:
            return
        for tw in list(self.items):
            tw.update(dt)
        self.items = [tw for tw in self.items if not tw.done]

    def clear(self) -> None:
        self.items.clear()

    def busy(self) -> bool:
        return bool(self.items)


class Timer:
    """Countdown helper: ``if timer.tick(dt): ...`` fires once each period."""

    __slots__ = ("period", "left", "repeat")

    def __init__(self, period: float, repeat: bool = True, start_full: bool = True):
        self.period = period
        self.left = period if start_full else 0.0
        self.repeat = repeat

    def tick(self, dt: float) -> bool:
        if self.left <= 0 and not self.repeat:
            return False
        self.left -= dt
        if self.left <= 0:
            if self.repeat:
                self.left += self.period
                if self.left < 0:
                    self.left = self.period
            return True
        return False

    @property
    def progress(self) -> float:
        return clamp(1 - self.left / self.period) if self.period > 0 else 1.0


class Wobble:
    """Something on a spring: it swings past its rest and settles. The value may be a number or an array."""

    __slots__ = ("value", "velocity", "stiffness", "damping")

    def __init__(self, stiffness: float, damping: float, value=0.0):
        self.value, self.velocity = value, value * 0.0
        self.stiffness, self.damping = stiffness, damping

    def kick(self, v) -> None:
        self.velocity = self.velocity + v

    def update(self, dt: float):
        steps = max(1, int(dt * 240 + 0.999))
        h = dt / steps
        for _ in range(steps):
            self.velocity = self.velocity + (-self.stiffness * self.value - self.damping * self.velocity) * h
            self.value = self.value + self.velocity * h
        return self.value

    def still(self) -> None:
        self.value, self.velocity = self.value * 0.0, self.velocity * 0.0

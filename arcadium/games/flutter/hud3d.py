"""Flutter's interface in the engine window, in UI pixels (1080 tall).

All of it lies on the beam overhead, so nothing covers the way ahead: the score and the gates on the left, the hour on the
right, the wind between them. Only the invitation to start, and a few words beside the moth, are anywhere else.
"""

from __future__ import annotations

import math

from ...shell import kit
from ...shell.brand import FONT
from .game import GATE_POINTS, NEAR_POINTS

WHITE, GOLD, COOL = (255, 252, 244), (255, 214, 130), (176, 222, 255)
MARGIN, ROW = 48.0, 66.0
WORD = 0.9                                          # seconds a word beside the moth stays


def shade(a: float = 1.0) -> tuple:
    """The shadow under words that lie on the picture, as strong as the words are."""
    return 0, 2, 10, (0, 0, 0, int(190 * a * a))


def invitation(device: str) -> tuple[str, str]:
    """How the device in use starts, and what it does from then on."""
    start = {"gamepad": "Press A to start", "touch": "Tap to start", "mouse": "Click to start"}.get(device, "Press Space to start")
    return start, "Each press beats the wings once"


class Hud:
    def __init__(self, view):
        self.view, self.game = view, view.game
        self.words: list = []                       # [text, size, colour, age, seconds, x, y]
        self.start_a, self.wind_a, self.pop = 1.0, 0.0, 0.0
        self.hour, self.hour_age = "", 9.0
        self.wind = ("", True)

    def say(self, text: str, size: float, colour, at, seconds: float = WORD) -> None:
        self.words = [w for w in self.words if w[3] < w[4]][-5:]
        self.words.append([text, size, colour, 0.0, seconds, *at])

    def event(self, kind: str, at, **kw) -> None:
        if kind == "gate":
            self.pop = 1.0
            self.say(f"Close  +{GATE_POINTS + NEAR_POINTS}" if kw["close"] else f"+{GATE_POINTS}", 34 if kw["close"] else 30, GOLD if kw["close"] else WHITE, (at[0] + 40, at[1] - 70))
        elif kind == "spark":
            self.say(f"+{kw['value']}", 24, GOLD, (at[0] + 10, at[1] - 34), 0.6)
        elif kind == "hour":
            self.hour, self.hour_age = kw["name"], 0.0

    def update(self, dt: float) -> None:
        g = self.game
        self.start_a += ((0.0 if g.started else 1.0) - self.start_a) * min(1.0, dt * 8)
        self.pop *= math.exp(-dt * 7)
        self.hour_age += dt
        blowing = g.wind_state != "calm" and not g.dead
        self.wind_a += (float(blowing) - self.wind_a) * min(1.0, dt * 9)
        if blowing:
            self.wind = ("Updraft" if g.wind_dir < 0 else "Downdraft") + ("" if g.wind_state == "gust" else " soon"), g.wind_dir < 0
        for w in self.words:
            w[3] += dt

    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g, still = self.game, self.game.reduced_motion
        c = gfx.begin_ui(FONT)
        W, H = gfx.ui_size
        narrow = W < 1000
        soft = dict(shadow=shade())
        c.gradient(0, 0, W, 130, (8, 10, 18, 165), (8, 10, 18, 0))
        size = 58 * (1 + (0.0 if still else 0.10 * self.pop))
        long = c.text(str(g.score), MARGIN, ROW, size, WHITE, weight="bold", **soft)[2]
        best = "" if g.best is None else f"Best {g.info.fmt(g.best, g.mode)}"
        c.text(f"Gate {g.gate_count}" + (f"   {best}" if best and not narrow else ""), MARGIN + long + 20, ROW, 24, (*WHITE, 220), weight="semibold", **soft)
        self._hour(c, W, narrow)
        if self.wind_a > 0.02:                      # said and drawn: an arrow, and the air itself
            text, up = self.wind
            y, a = (150.0 if narrow else ROW), int(255 * self.wind_a)
            wide = c.measure(text, 26, "semibold")
            self._arrow(c, W / 2 - wide / 2 - 16, y, up, (*COOL, a))
            c.text(text, W / 2 - wide / 2 + 10, y, 26, (*COOL, a), weight="semibold", shadow=shade(self.wind_a))
        for text, sz, colour, age, seconds, x, y in self.words:
            if age < seconds:
                k = age / seconds
                on = min(1.0, (1 - k) * 2.5)
                c.text(text, x, y - (0 if still else 46 * (1 - (1 - k) ** 3)), sz, (*colour, int(255 * on)), weight="bold", shadow=shade(on))
        if self.hour_age < 2.4 and not g.dead:
            a = min(1.0, self.hour_age * 4, (2.4 - self.hour_age) * 2)
            c.text(self.hour, W / 2, 0.24 * H, 60, (*WHITE, int(235 * a)), weight="bold", align="center", shadow=shade(a))
        if self.start_a > 0.02:
            start, then = invitation(g.input.last_device)
            a = self.start_a
            c.gradient(0, 0.62 * H, W, 0.38 * H, (6, 8, 16, 0), (6, 8, 16, int(190 * a)))
            c.text(start, W / 2, 0.845 * H, 44, (*WHITE, int(255 * a)), weight="bold", align="center", shadow=shade(a))
            c.text(then, W / 2, 0.845 * H + 48, 24, (*WHITE, int(225 * a)), weight="medium", align="center", shadow=shade(a))
        if g.flash.alpha >= 2:
            c.rect(0, 0, W, H, (*g.flash.color[:3], int(g.flash.alpha * 0.4)))
        c.end()

    @staticmethod
    def _arrow(c, x: float, y: float, up: bool, colour) -> None:
        d = -1 if up else 1
        c.line(x, y - 11 * d, x, y + 10 * d, 3.2, colour)
        for s in (-1, 1):
            c.line(x, y + 11 * d, x + 8 * s, y + 2 * d, 3.2, colour)

    def _hour(self, c, W: float, narrow: bool) -> None:
        """The day as an arc with the sun or the moon on it."""
        g, hour = self.game, self.view.hour
        night = hour.key == "night"
        x, rad = W - MARGIN - 34, 34
        for i in range(25):
            a = math.pi * (1 - i / 24)
            c.circle(x + math.cos(a) * rad, ROW - math.sin(a) * rad, 1.4, (*WHITE, 130))
        p = g.phase % 1.0                           # the sun has it from dawn to dusk, the moon for the rest
        a = math.pi * (1 - ((p + 0.125) / 0.75 if p < 0.625 else (p - 0.875) / 0.75 if p > 0.875 else (p - 0.625) / 0.25))
        x, y = x + math.cos(a) * rad, ROW - math.sin(a) * rad
        c.glow(x, y, 20, (200, 216, 255, 120) if night else (255, 200, 120, 130))
        c.circle(x, y, 7, (236, 242, 255) if night else (255, 224, 164))
        if narrow and self.view.long_score:
            return
        c.text(hour.name + ("  \u00b7  sparks count double" if g.night > 0.5 and not narrow else ""), W - MARGIN - 34 - rad - 20, ROW, 24,
               kit.alpha(WHITE, 0.92), weight="semibold", align="right", shadow=shade())

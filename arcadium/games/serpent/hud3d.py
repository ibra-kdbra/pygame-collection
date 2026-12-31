"""What is written over the picture: labels of black enamel, as they stand beside the plants in a botanical garden.

A first version, for playing: the final interface is a phase of its own. Everything is laid out in the interface's pixels (1080 of them from
top to bottom), and gets smaller together in a window that is narrow.
"""

from __future__ import annotations

import math

from ...shell import kit
from . import game as rules

CREAM, PALE, GOLD, COOL = (250, 244, 224), (190, 194, 172), (255, 206, 92), (110, 232, 255)
ENAMEL = (15, 24, 20)
WAIT = 0.25                                          # seconds before a wait is explained: usually it is over by then
RISE = 0.95                                          # and for how long points are seen


def ease(k: float) -> float:
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


class Hud:
    def __init__(self, view):
        self.view = view
        self.t = self.waited = 0.0
        self.words: list = []                        # [text, where on the floor (cells), colour, size, seconds since]
        self.fast = 9.0                              # seconds since it last got faster

    @property
    def game(self):
        return self.view.game

    @property
    def scale(self) -> float:
        W, H = self.view.ui_size
        return min(1.0, W / 1080.0, H / 1080.0)

    def notices(self) -> tuple:
        """Where trophies are told, each strip (from, to, how far down): over the floor, beside the score. They don't cover any of it."""
        W, _H = self.view.ui_size
        k = self.scale
        if W / k > 1500:
            return (340.0 * k, W / 2 - 120 * k, 20.0), (W / 2 + 120 * k, W - 340 * k, 20.0)
        return ((20.0, W - 20.0, 156.0 * k),)

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        if kind == "eat":
            it = kw["item"]
            text = f"+{kw['points']}" + (f"  \u00d7{kw['streak']}" if kw["streak"] > 1 else "")
            self.words.append([text, it.pos, GOLD if it.kind == rules.GOLD else COOL if it.kind == rules.SLOW else CREAM, 34 if it.kind == rules.GOLD else 28, 0.0])
            del self.words[:-6]
        elif kind == "faster":
            self.fast = 0.0

    # ------------------------------------------------------------------ pieces
    @staticmethod
    def label(c, x: float, y: float, w: float, h: float) -> None:
        c.shadow(x, y, w, h, radius=9, blur=18, color=(0, 0, 0, 130), offset=(0, 6))
        c.rect(x, y, w, h, (*ENAMEL, 236), radius=9)
        c.rect(x + 5, y + 5, w - 10, h - 10, (0, 0, 0, 0), radius=5, border=1.4, border_color=(*CREAM, 150))
        for sx in (x + 14, x + w - 14):
            c.circle(sx, y + h / 2, 3.2, (196, 188, 160))

    @staticmethod
    def pill(c, middle: float, y: float, text: str, share: float, colour) -> None:
        """A word with a bar that runs out."""
        tw = c.measure(text, 19, "bold")
        w = tw + 148
        x = middle - w / 2
        c.rect(x, y, w, 30, (*ENAMEL, 226), radius=15)
        c.text(text, x + 16, y + 21.5, 19, colour, weight="bold")
        c.rect(x + tw + 30, y + 12, 100, 6, (255, 255, 255, 46), radius=3)
        c.rect(x + tw + 30, y + 12, max(6.0, 100 * min(1.0, share)), 6, colour, radius=3)

    # ------------------------------------------------------------------ frame
    def draw(self, gfx, dt: float) -> None:
        self.t += dt
        self.fast += dt
        for w in self.words:
            w[4] += dt
        self.words = [w for w in self.words if w[4] < RISE]
        k = self.scale
        W, H = (v / k for v in self.view.ui_size)
        c = gfx.begin_ui()
        with c.transform((0.0, 0.0), k):
            self._floor(c, k)
            self._top(c, W)
            self._bottom(c, W, H)
        c.end()

    def _floor(self, c, k: float) -> None:
        """What belongs to a place on the floor: how long something will lie there, and what a bite was worth."""
        g, view = self.game, self.view
        for it in g.items:
            if it.ttl and it.age > 0.3:
                x, y = view.screen(*it.pos, 0.09)
                r = 0.74 * (view.screen(it.pos[0] + 1, it.pos[1], 0.09)[0] - x) / k
                colour, a = GOLD if it.kind == rules.GOLD else COOL, 1.0 if view.calm else ease((it.age - 0.3) / 0.2)
                c.ring(x / k, y / k, r, 3.0, (*colour, int(60 * a)))
                c.arc(x / k, y / k, r, 3.6, -math.pi / 2, -math.pi / 2 + math.tau * max(0.001, 1 - it.age / it.ttl), (*colour, int(255 * a)))
        for text, pos, colour, size, t in self.words:
            x, y = view.screen(*pos, 0.2)
            up = 0.0 if view.calm else 46.0 * (1.0 - (1.0 - t / RISE) ** 2)
            a = int(255 * min(1.0, (RISE - t) / 0.3))
            c.text(text, x / k, y / k - 34 - up, size, (*colour, a), weight="bold", align="center", outline=3.0, outline_color=(*ENAMEL, int(a * 0.8)))

    def _top(self, c, W: float) -> None:
        g, look = self.game, self.view.look
        self.label(c, 28, 24, 292, 78)
        c.text(look.name, 58, 58, 26, CREAM, weight="bold")
        c.text(f"{g.mode_name} \u00b7 {look.hour}", 58, 84, 17, PALE)
        text = f"{g.score:,}"
        w = max(190.0, c.measure(text, 48, "bold") + 80)
        self.label(c, W / 2 - w / 2, 20, w, 86)
        c.text(text, W / 2, 79, 48, CREAM, weight="bold", align="center")
        y = 114.0
        if g.streak > 1:
            self.pill(c, W / 2, y, f"\u00d7{g.streak}", g.streak_t / rules.STREAK_WINDOW, GOLD)
            y += 36
        if g.slow_t > 0:
            self.pill(c, W / 2, y, "Slow", g.slow_t / rules.SLOW_TIME, COOL)
        self.label(c, W - 320, 24, 292, 78)
        for x, name, value, colour in ((W - 290, "Length", len(g.body), CREAM), (W - 200, "Fruit", g.eaten, CREAM), (W - 120, "Speed", g.speed_level, GOLD if self.fast < 1.2 else CREAM)):
            c.text(name, x, 50, 16, PALE)
            c.text(str(value), x, 84, 28, colour, weight="bold")

    def _bottom(self, c, W: float, H: float) -> None:
        g = self.game
        text = ""
        if g.incoming is not None:
            text = f"New pots in {max(0.0, g.incoming_t):.1f}"
        elif not g.started and not g.over:
            text = {"touch": "Tap or swipe to start", "gamepad": "Push the stick to start"}.get(g.input.last_device, "Press an arrow key, or click on the floor")
        if text:
            w = c.measure(text, 24, "semibold") + 64
            c.shadow(W / 2 - w / 2, H - 78, w, 50, radius=25, blur=18, color=(0, 0, 0, 120), offset=(0, 6))
            c.rect(W / 2 - w / 2, H - 78, w, 50, (*ENAMEL, 236), radius=25)
            c.text(text, W / 2, H - 45, 24, CREAM, weight="semibold", align="center")

    # ------------------------------------------------------------------ before there is anything to see
    def loading(self, gfx, dt: float) -> None:
        """The first run takes a moment: somebody has to grow all those leaves."""
        self.t += dt
        self.waited += dt
        W, H = self.view.ui_size
        look, calm = self.view.look, self.view.calm
        a = 1.0 if calm else ease((self.waited - WAIT) / 0.4)
        k = min(1.0, W / 900.0)
        c = gfx.begin_ui()
        c.rect(0, 0, W, H, (7, 11, 9))
        c.text(look.name, W / 2, H * 0.44, 64 * k, kit.alpha(CREAM, a), weight="bold", align="center", anchor="middle")
        n, s = 9, 11 * k
        for i in range(n):                           # a small serpent winds along
            y = H * 0.44 + 62 * k + (0.0 if calm else 7 * k * math.sin(self.t * 5.0 - i * 0.7))
            c.circle(W / 2 + ((n - 1) / 2 - i) * s * 1.5, y, s * (1.0 if i == 0 else 0.9 - 0.07 * i), kit.alpha(look.coat.edge if i % 3 == 0 and i else look.coat.base, a))
        c.text("Opening the glasshouse", W / 2, H * 0.44 + 118 * k, 26 * k, kit.alpha(PALE, a), weight="semibold", align="center", anchor="middle")
        c.end()

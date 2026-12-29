"""Paddle Duel's interface in the engine window, in UI pixels (1080 tall).

Plates of dark lacquer with a thin line of the room's own metal round them, like the tables. The two far corners say who plays and
how it stands: the points, and a mark for every one of the seven. When one more decides the match, the plate says so. Below the
table is the rally, with a bar that is as long as both paddles still are. The court itself stays clear but for the count before a
serve and, between two points, whose point it was.

This only reads the game's state; moments it should react to arrive through ``event``.
"""

from __future__ import annotations

import math

from ...shell import kit
from . import art3d, cast3d
from .game import FIELD, PADDLE_H, PRESSURE_FROM, WIN_SCORE

PLATE = (8, 8, 12, 184)
MARGIN = 40.0
WIDE, HIGH = 300.0, 104.0       # a plate in the corner
SHOW_FROM = 3                   # the hit of a rally from which on it is counted aloud
WAIT = 0.35                     # seconds before anybody is told that it takes a moment
NEWS = 1.3                      # seconds the words over the court stay
END = 3.0                       # and those that end a match


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def names(game) -> tuple:
    """Who plays: (on the left, on the right)."""
    who = art3d.LOOKS[art3d.room_of(game.mode)].who
    return ("Player 1", "Player 2") if who is None else ("You", cast3d.WHO[who].name)


def scored(game, side: int, match: bool = False) -> str:
    """What is said about a point, or about the match."""
    name = names(game)[side]
    if match:
        return "You win the match" if name == "You" else f"{name} wins the match"
    return "Your point" if name == "You" else f"Point to {name[0].lower() + name[1:] if name.startswith('The ') else name}"


class Hud:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.t = 0.0
        self.waited = 0.0
        self.names = names(view.game)
        self.news: list | None = None                   # [words, whose they are (0 or 1), seconds, how long]
        self.ready_a = 0.0                              # how much of the words before the first move is there
        self.rally_a = 0.0                              # and of the plate below the table
        self.rally = 0

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        if kind == "goal":
            self.news = [scored(self.game, kw["scorer"]), kw["scorer"], 0.0, NEWS]
        elif kind == "won":
            self.news = [scored(self.game, kw["winner"], True), kw["winner"], 0.0, END]
        elif kind == "launch":
            self.news = None

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        if self.news is not None:
            self.news[2] += dt
            if self.news[2] > self.news[3]:
                self.news = None
        waiting, counted = g.state == "idle", g.state == "play" and g.rally >= SHOW_FROM
        self.ready_a = kit.damp(self.ready_a, float(waiting), 9, dt) if self.t > 0.1 else float(waiting)
        if counted:
            self.rally = g.rally
        self.rally_a = float(counted) if self.view.calm else kit.damp(self.rally_a, float(counted), 14 if counted else 4, dt)

    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        W, H = self.view.ui_size
        self.k = min(1.0, W / 740.0)                    # a narrow window makes it all smaller
        half = min(W / 2, 960.0) - MARGIN * self.k      # and a wide one keeps it near the middle
        tall = self.view.screen(FIELD.centerx, FIELD.bottom)[1] - self.view.screen(FIELD.centerx, FIELD.y)[1]
        self.over = max(0.6, min(1.0, tall / 440.0)) * self.k           # what stands over the court goes by how big that is seen
        c = gfx.begin_ui()
        for side in (0, 1):
            self._plate(c, W / 2 + (half if side else -half), side)
        self._rally(c, H)
        self._count(c)
        self._news(c)
        self._prompt(c, H)
        c.end()

    def _lacquer(self, c, x, y, w, h, a: float = 1.0, line=None) -> None:
        """A plate: black lacquer, and a line of metal just inside its edge."""
        k = self.k
        c.rect(x, y, w, h, kit.alpha(PLATE, a), radius=5 * k)
        c.rect(x + 4 * k, y + 4 * k, w - 8 * k, h - 8 * k, (0, 0, 0, 0), radius=3 * k, border=1.5, border_color=kit.alpha(line or (*self.view.look.metal, 210), a))

    # ------------------------------------------------------------------ how it stands
    def _plate(self, c, x: float, side: int) -> None:
        g, k, s = self.game, self.k, -1 if side else 1
        tone, align = art3d.GLOW[side], "right" if side else "left"
        points = g.scores[side]
        last = points == WIN_SCORE - 1 and not g.over
        left, top = x - (WIDE * k if side else 0.0), 34 * k
        beat = 1.0 if self.view.calm else 0.5 + 0.5 * math.sin(self.t * 5)
        self._lacquer(c, left, top, WIDE * k, HIGH * k, line=(*tone, int(120 + 135 * beat)) if last else None)
        pop = 0.0 if self.view.calm else g.score_pop[side]
        c.text(str(points), x + s * 22 * k, top + 79 * k, 72 * k * (1 + 0.22 * pop), kit.mix(tone, (255, 255, 255), 0.7 * pop), weight="bold", align=align)
        at = x + s * 84 * k
        c.text(self.names[side], at, top + 42 * k, 22 * k, kit.TEXT, weight="semibold", align=align)
        for i in range(WIN_SCORE):                      # a mark for every point of the seven
            c.rect(at + s * (8 + i * 24) * k - 6 * k, top + 61 * k, 12 * k, 12 * k, tone if i < points else (255, 255, 255, 60), radius=2 * k, rotation=math.pi / 4)
        if last:
            w = c.measure("Match point", 24 * k, "bold") + 44 * k
            self._lacquer(c, x if s > 0 else x - w, top + (HIGH + 8) * k, w, 46 * k, line=(*tone, int(120 + 135 * beat)))
            c.text("Match point", x + s * 22 * k, top + (HIGH + 31) * k, 24 * k, tone, weight="bold", align=align, anchor="middle")

    def _middle(self) -> float:
        """The table's own middle, across the window: it stands a little to the left when somebody sits at its other end."""
        return self.view.screen(*art3d.MIDDLE)[0]

    def _rally(self, c, H: float) -> None:
        """How long the rally is, and how long both paddles still are."""
        g, k, a = self.game, self.k, self.rally_a
        if a < 0.02:
            return
        x, y = self._middle(), H - 78 * k
        self._lacquer(c, x - 130 * k, y, 260 * k, 60 * k, a)
        long = g.ph / PADDLE_H
        short = self.rally > PRESSURE_FROM
        pop = 0.0 if self.view.calm else g.rally_pop
        c.text(f"Rally {self.rally}", x, y + 26 * k, 26 * k * (1 + 0.12 * pop), kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        tone = kit.mix(kit.TEXT, (255, 176, 84), min(1.0, (1.0 - long) * 3.0)) if short else kit.TEXT
        c.rect(x - 100 * k, y + 45 * k, 200 * k, 5 * k, kit.alpha((255, 255, 255, 46), a), radius=2.5 * k)
        c.rect(x - 100 * k * long, y + 45 * k, 200 * k * long, 5 * k, kit.alpha(tone, a), radius=2.5 * k)

    # ------------------------------------------------------------------ over the court
    def _count(self, c) -> None:
        """Three, two, one: over the ball it is about."""
        g = self.game
        if g.state != "serve" or g.serve_t <= 0:
            return
        third = g.serve_len / 3
        n = max(1, math.ceil(g.serve_t / third))
        age = 1.0 - (g.serve_t / third - (n - 1))
        x, y = self.view.screen(*art3d.MIDDLE)
        big = 1.0 if self.view.calm else 1.0 + 0.35 * (1 - ease(age * 3.0))
        a = ease((1.0 - age) * 5.0) if not self.view.calm else 1.0
        c.text(str(n), x, y - 108 * self.over, 92 * self.over * big, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle", shadow=(0, 2, 16, (0, 0, 0, int(200 * a))))

    def _news(self, c) -> None:
        """Whose point it was, and who has won."""
        if self.news is None or self.game.state == "play":
            return
        words, side, age, life = self.news
        a = min(1.0, age / 0.15, (life - age) / 0.35)
        if self.game.state == "serve":                  # the count comes next: both would be too much
            a = min(a, 1.0 - (self.game.serve_len - self.game.serve_t) / 0.10)
        if a <= 0.0:
            return
        k, size = self.over, 44 * self.over
        x, y = self.view.screen(*art3d.MIDDLE)
        w = c.measure(words, size, "bold") + 90 * k
        w = min(w, self.view.ui_size[0] - 20)
        x = min(max(x, w / 2 + 10), self.view.ui_size[0] - w / 2 - 10)
        y -= 0.0 if self.view.calm else 10 * (1 - ease(age / 0.2)) * k
        self._lacquer(c, x - w / 2, y - 46 * k, w, 92 * k, a)
        c.text(words, x, y, size, kit.alpha(kit.mix(art3d.GLOW[side], (255, 255, 255), 0.25), a), weight="bold", align="center", anchor="middle")

    # ------------------------------------------------------------------ before the first move
    def keys(self) -> list:
        """What moves a paddle, for whatever was used last."""
        g, dev = self.game, self.game.input.last_device
        if g.two_players:
            return {"touch": [("Left half", "Player 1"), ("Right half", "Player 2")], "mouse": [("Drag left", "Player 1"), ("Drag right", "Player 2")]}.get(
                dev, [("W  S", "Player 1"), ("↑  ↓", "Player 2")])
        return {"gamepad": [("Left stick", "Move")], "mouse": [("Pointer", "Your paddle follows it")]}.get(dev, [("W  S", "or"), ("↑  ↓", "Move your paddle")])

    def _prompt(self, c, H: float) -> None:
        a, k = self.ready_a, self.k
        if a < 0.02:
            return
        g, dev = self.game, self.game.input.last_device
        x, (_x, y) = self._middle(), self.view.screen(*art3d.MIDDLE)
        beat = 1.0 if self.view.calm else 0.88 + 0.12 * math.sin(self.t * 4)
        words = {"touch": "Touch to start", "mouse": "Click to start", "gamepad": "Press any button to start"}.get(dev, "Press any key to start")
        o = self.over
        size = 30 * o
        w = c.measure(words, size, "bold") + 80 * o
        self._lacquer(c, x - w / 2, y - 150 * o, w, 70 * o, a * beat)
        c.text(words, x, y - 115 * o, size, kit.alpha(kit.TEXT, a * beat), weight="bold", align="center", anchor="middle")
        y = H - 48 * k
        if dev == "touch" and not g.two_players:
            c.text("Your paddle follows your finger", x, y, 22 * k, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle", shadow=(0, 1, 8, (0, 0, 0, int(220 * a))))
            return
        keys, size = self.keys(), 20 * k
        width = [c.measure(key, size, "semibold") + 28 * k + 12 * k + c.measure(what, size, "medium") for key, what in keys]
        gap = (38 if g.two_players else 16) * k
        x -= (sum(width) + gap * (len(keys) - 1)) / 2
        for (key, what), w in zip(keys, width, strict=True):
            kw = c.measure(key, size, "semibold") + 28 * k
            self._lacquer(c, x, y - 21 * k, kw, 42 * k, a)
            c.text(key, x + kw / 2, y, size, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
            c.text(what, x + kw + 12 * k, y, size, kit.alpha(kit.TEXT, a), weight="medium", anchor="middle", shadow=(0, 1, 8, (0, 0, 0, int(220 * a))))
            x += w + gap

    # ------------------------------------------------------------------ before anything can be seen
    def loading(self, gfx, dt: float) -> None:
        """The first match in a room takes a moment: its table is being polished."""
        self.t += dt
        self.waited += dt
        W, H = self.view.ui_size
        look = self.view.look
        a = 1.0 if self.view.calm else ease((self.waited - WAIT) / 0.4)
        k = min(1.0, W / 900.0)
        c = gfx.begin_ui()
        c.rect(0, 0, W, H, (6, 5, 8))
        c.text(look.name, W / 2, H * 0.46, 64 * k, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        c.rect(W / 2 - 150 * k, H * 0.46 + 52 * k, 300 * k, 2, kit.alpha((*look.metal, 200), a))
        c.text("Laying the table", W / 2, H * 0.46 + 90 * k, 26 * k, kit.alpha(look.metal, a), weight="semibold", align="center", anchor="middle")
        c.end()

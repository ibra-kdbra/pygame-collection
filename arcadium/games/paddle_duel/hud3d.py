"""Paddle Duel's interface in the engine window, in UI pixels (1080 tall).

It is made of what the hotel has: cards of dark lacquer with a thin line of the room's own metal round them, like the tables, and
numbers on small drums that turn over when somebody scores. The two far corners say who plays and how it stands. When one more
decides the match, a tab comes out from under the card. Below the table is the rally, with a paddle that is as long as both of them
still are, and what the longest one at this table was. The court itself stays clear but for the count before a serve and, between
two points, whose point it was and how it was made.

Before a match a panel says how it is played, in three small moving drawings; after a few matches it only says what there is to
beat. Whoever sits across is introduced right beside himself. When a match is over the hotel's photographer has taken a picture of
him, and a panel tells how it went, point by point.

This only reads the game's state; moments it should react to arrive through ``event``. With reduced motion nothing slides, rolls or
pops: things are simply there, or not.
"""

from __future__ import annotations

import math

from ...shell import kit
from . import art3d, cast3d
from .game import BALL_HARD_MAX, BALL_MAX, BALL_START, FIELD, PADDLE_H, PRESSURE_FROM, SKIP_AFTER, TONIGHT, WIN, WIN_SCORE, result

PLATE = (8, 8, 12, 190)
SOFT = (206, 202, 196)          # words of the second rank
UNLIT = (255, 255, 255, 58)
GOLD = (255, 214, 120)
MARGIN, TOP = 40.0, 34.0
WIDE, HIGH = 316.0, 112.0       # a card in the corner
DRUM = (78.0, 84.0)             # and the drum with the points on it
ROLL = 0.45                     # seconds it takes to turn over
PAUSE_R = 29.0                  # how large the pause button is that a touch screen gets
SHOW_FROM = 3                   # the hit of a rally from which on it is counted aloud
WAIT = 0.35                     # seconds before anybody is told that it takes a moment
NEWS = 1.3                      # seconds the words over the court stay
WIDE_ENOUGH = 1264.0            # a window as wide as this has the drawings before a match beside their words
CARDS_FOR = 3                   # the drawings before the first move: for so many matches
TIPS = ("short", "middle", "swipe", "ends")     # hints for the pause after a point, each shown twice at most, ever
TIP_AT, TIP_TIME, TIP_TIMES = 0.45, 5.0, 2      # seconds after the point one comes, how long it stays at most, and in how many matches
PHOTO_AT, FROM = 1.6, 2.1       # seconds after the last point the photograph is taken, and the panel comes up
PANEL, TALL = (1240.0, 690.0), (724.0, 930.0)   # how the match went: beside each other, or below each other in a narrow window
MANNERS = {                     # how each of them plays
    "bellboy": "Slow to see where a shot is going, and easy on his guests",
    "croupier": "Sure of a straight ball, less so of one that curves",
    "maestro": "Quick, hardly ever wrong, and he curves the ball himself",
}
KNOW = ("Where it meets your paddle decides where it goes", "Move as you hit, and the ball curves that way", "Every hit is faster. Long rallies shrink both paddles")
HOW = {"serve": "Straight from the serve", "curve": "It curved past the paddle", "end": "Off the end of the paddle"}


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def pop(age: float, life: float = 0.4) -> float:
    """A bump that is over after ``life`` seconds, from 1 down to 0 (nothing before it begins)."""
    k = max(0.0, 1.0 - age / life) if age >= 0.0 else 0.0
    return k * k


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


def made(point) -> str:
    """How a point was made, if there is something to say about it."""
    if point.hits >= 10:
        return f"After {point.hits} hits"
    return HOW.get(point.how, "")


def burn(hot: float) -> tuple:
    """The colour of the ball when it is so hot, for something flat."""
    k = min(max(hot, 0.0), 1.5) * 2.0
    i = min(int(k), len(art3d.HEAT) - 2)
    return kit.mix(art3d.HEAT[i], art3d.HEAT[i + 1], k - i)[:3]


def heat_of(speed: float) -> float:
    return art3d.heat(speed, BALL_START, BALL_MAX, BALL_HARD_MAX)


def colour_of(speed: float) -> str:
    """What one would call that colour."""
    hot = heat_of(speed)
    return "amber" if hot < 0.30 else "gold" if hot < 0.72 else "white" if hot < 1.32 else "blue"


def way_of(i: int, many: int, t: float) -> float:
    """How much of the ``i``-th of ``many`` things that come one after the other is there, ``t`` seconds in."""
    return ease((t - 0.35 - i * min(0.09, 1.0 / max(1, many))) / 0.28)


class Hud:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.icons = host.gfx.icons
        g = self.game
        self.t = self.waited = self.seen = 0.0          # seconds since it was made, of waiting, and since the table was first shown
        self.names = names(g)
        self.news: list | None = None                   # [words, a line under them, whose they are (0 or 1), seconds, how long]
        self.points, self.was = list(g.scores), list(g.scores)          # what is on both drums, and what was
        self.rolled = [9.0, 9.0]                        # seconds since they turned
        self.tab = [0.0, 0.0]                           # how far "Match point" has come out from under either card
        self.ready_a = 1.0 if view.calm else 0.0        # how much of the panel before the first move is there,
        self.touch_a = 0.0                              # of the pause button,
        self.rally_a = 0.0                              # and of the plate below the table
        self.rally = 0
        self.best_age = 9.0                             # seconds since the rally became the longest ever played here
        self.cards = g._kept("shown", "matches") < CARDS_FOR
        self.tip: list | None = None                    # [words, seconds]
        self.tip_a, self.asked = 0.0, True              # (``asked``: whether this pause has had its hint, or needs none)
        self.tips_done: set = set()                     # in this match
        self.lift = 0.0                                 # how high the trophy notices are that are up just now
        self.gone = 0.0                                 # seconds since the results took over
        self._sizes()

    def _sizes(self) -> None:
        """How large everything is in this window."""
        W, H = self.view.ui_size
        self.k = min(1.0, W / 760.0)                    # a narrow window makes it all smaller
        self.half = min(W / 2, 960.0) - MARGIN * self.k                 # and a wide one keeps it near the middle

    # ------------------------------------------------------------------ where things are
    def pause_at(self) -> tuple[float, float, float]:
        """The pause button a touch screen gets: its middle and radius. It is between both cards, or below them if they are close."""
        W, _H = self.view.ui_size
        k = self.k
        if 2 * (self.half - WIDE * k) >= 2 * PAUSE_R + 28:
            return W / 2, (TOP + HIGH / 2) * k, PAUSE_R
        return W / 2, (TOP + HIGH) * k + 16 + PAUSE_R, PAUSE_R

    def pause_under(self, pos) -> bool:
        """Whether a finger is on it."""
        x, y, r = self.pause_at()
        return not self.game.over and self.view.loaded and math.dist(pos, (x, y)) <= r + 12

    def sill(self) -> float:
        """How high the plate below the table lies: at the lower edge of the window, or, if that is tall, right below the table."""
        W, H = self.view.ui_size
        look = art3d.camera(self.view.aspect, aside=art3d.ASIDE if self.view.look.who else 0.0)         # (it doesn't lean along with the camera)
        edge = art3d.on_screen(look, self.view.aspect, 0.0, -0.17, art3d.HALF[1] + art3d.RIM)[1] * H
        return min(H - 78 * self.k, edge + 46 * self.k)

    @property
    def told(self) -> int:
        """How many trophy notices are up."""
        return sum(bool(it[-1]) for it in self.game.app.toasts.items)

    def notices(self) -> float:
        """How far over the lower edge of the window they begin: over the rally, over the panel before a match, or below the one after
        it."""
        g, (_W, H) = self.game, self.view.ui_size
        if g.over and g.over_t > FROM - 0.3:
            _x, y, _w, h = self._panel()
            return max(4.0, (H - y - h - 25.0 - (max(1, self.told) * 98.0 - 12.0)) / 2)
        if g.state == "idle":
            return H - self._start_box()[1] + 44.0
        below = H - self.sill()                         # (below the plate, where there is room for them)
        return below + 14.0 * self.k if below < 170 else 24.0

    def _panel(self) -> tuple[float, float, float, float]:
        """Where the panel about a finished match is: x, y, width and height."""
        W, H = self.view.ui_size
        w, h = PANEL if PANEL[0] + 40 <= W else TALL
        w = min(w, W - 24)
        return W / 2 - w / 2, max(24.0, (H - h) / 2 - 30.0 - max(0.0, self.lift - 98.0)), w, h

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g = self.game
        if kind == "goal":
            self.news = [scored(g, kw["scorer"]), made(g.points[-1]) if g.points else "", kw["scorer"], 0.0, NEWS]
            self.asked = False
        elif kind == "won":
            self.news = [scored(g, kw["winner"], True), f"{g.scores[0]}–{g.scores[1]}", kw["winner"], 0.0, FROM]
        elif kind == "launch":
            self.news = None
        elif kind == "best":
            self.best_age = 0.0
        elif kind == "begin":
            g._keep("shown", "matches", g._kept("shown", "matches") + 1)

    @property
    def wants_photo(self) -> bool:
        """The photographer waits until everybody has understood who has won."""
        g = self.game
        return g.over and g.over_t >= PHOTO_AT and g._results is not None

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g, calm = self.game, self.view.calm
        self._sizes()
        self.t += dt
        self.seen += dt
        self.best_age += dt
        if self.news is not None:
            self.news[3] += dt
            if self.news[3] > self.news[4]:
                self.news = None
        for side in (0, 1):
            self.rolled[side] += dt
            if g.scores[side] != self.points[side]:
                self.was[side], self.points[side], self.rolled[side] = self.points[side], g.scores[side], 0.0
            out = float(g.scores[side] == WIN_SCORE - 1 and not g.over)
            self.tab[side] = out if calm else kit.damp(self.tab[side], out, 9, dt)
        slow = lambda now, want, speed: want if calm else kit.damp(now, want, speed, dt)  # noqa: E731
        counted = g.state == "play" and g.rally >= SHOW_FROM
        self.ready_a = slow(self.ready_a, float(g.state == "idle"), 9)
        self.touch_a = slow(self.touch_a, float(g.input.last_device == "touch" and not g.over), 9)
        if counted:
            self.rally = g.rally
        self.rally_a = slow(self.rally_a, float(counted), 14 if counted else 4)
        self.lift = slow(self.lift, 98.0 * self.told, 9)
        if g.over and g._results is None:
            self.gone += max(dt, 1 / 60)                # (a match that is covered by the results has no time of its own any more)
        self._teach(dt, counted)

    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g, calm = self.game, self.view.calm
        W, H = self.view.ui_size
        tall = self.view.screen(FIELD.centerx, FIELD.bottom)[1] - self.view.screen(FIELD.centerx, FIELD.y)[1]
        self.over = max(0.6, min(1.0, tall / 440.0)) * self.k           # what stands over the court goes by how big that is seen
        a = 1.0 if calm else ease(self.seen / 0.35)
        up = 0.0 if calm else -50.0 * (1.0 - ease(self.seen / 0.5))     # the cards come down to where they stay,
        if g.over:
            a *= 1.0 - ease((g.over_t - FROM + 0.3) / 0.3)              # and make room for the panel
        c = gfx.begin_ui()
        if a > 0.004:
            for side in (0, 1):
                self._card(c, W / 2 + (self.half if side else -self.half), side, TOP * self.k + up, a)
        self._pause(c)
        self._rally(c)
        self._hint(c, W)
        self._count(c)
        self._news(c)
        self._across(c, W)
        self._before(c, W, H)
        if g.over:
            self._over(c, W, H)
        c.end()

    # ------------------------------------------------------------------ what it is made of
    def _metal(self, a: float = 1.0, much: int = 210) -> tuple:
        return kit.alpha((*self.view.look.metal, much), a)

    def _lacquer(self, c, x, y, w, h, a: float = 1.0, line=None, k: float | None = None) -> None:
        """A plate: black lacquer, and a line of metal just inside its edge."""
        k = self.k if k is None else k
        c.rect(x, y, w, h, kit.alpha(PLATE, a), radius=5 * k)
        c.rect(x + 4 * k, y + 4 * k, w - 8 * k, h - 8 * k, (0, 0, 0, 0), radius=3 * k, border=1.5, border_color=kit.alpha(line, a) if line else self._metal(a))

    def _board(self, c, x, y, w, h, a: float, solid: int = 236) -> None:
        """A large one, with two lines and steps in its corners, as the hotel likes them."""
        c.shadow(x, y, w, h, radius=8, blur=40, color=(0, 0, 0, int(150 * a)), offset=(0, 10))
        c.rect(x, y, w, h, kit.alpha((9, 8, 12, solid), a), radius=8)
        c.rect(x + 7, y + 7, w - 14, h - 14, (0, 0, 0, 0), radius=5, border=2.0, border_color=self._metal(a, 220))
        for cx, sx in ((x + 7, 1), (x + w - 7, -1)):
            for cy, sy in ((y + 7, 1), (y + h - 7, -1)):
                for i, long in enumerate((26, 18, 10)):
                    off = 7.0 * (i + 1)
                    c.line(cx + sx * 2, cy + sy * off, cx + sx * long, cy + sy * off, 1.6, self._metal(a, 150 - 30 * i))
                    c.line(cx + sx * off, cy + sy * 2, cx + sx * off, cy + sy * long, 1.6, self._metal(a, 150 - 30 * i))

    def _pill(self, c, words: str, x: float, y: float, a: float, size: float = 26.0) -> None:
        """What to press, solid, on the edge of a panel."""
        beat = 1.0 if self.view.calm else 1.0 + 0.02 * math.sin(self.t * 4.2)
        w, h = (c.measure(words, size, "bold") + 56) * beat, (size + 26) * beat
        c.shadow(x - w / 2, y - h / 2, w, h, radius=6, blur=24, color=(0, 0, 0, int(130 * a)))
        c.rect(x - w / 2, y - h / 2, w, h, kit.alpha(kit.TEXT, a), radius=6)
        c.rect(x - w / 2 + 4, y - h / 2 + 4, w - 8, h - 8, (0, 0, 0, 0), radius=4, border=1.4, border_color=(40, 34, 30, int(120 * a)))
        c.text(words, x, y, size * beat, kit.alpha(kit.INK, a), weight="bold", align="center", anchor="middle")

    @staticmethod
    def _mark(c, x: float, y: float, size: float, colour) -> None:
        """A point, as the cards and the table's rail count them."""
        c.rect(x - size / 2, y - size / 2, size, size, colour, radius=size * 0.16, rotation=math.pi / 4)

    @staticmethod
    def _paddle(c, x: float, y: float, long: float, side: int, a: float, metal=(236, 196, 116), wide: float = 10.0) -> None:
        """A paddle from above: enamel, and brass at both ends."""
        c.glow(x, y, long * 0.8, (*art3d.GLOW[side], int(46 * a)))
        c.rect(x - wide / 2, y - long / 2, wide, long, kit.alpha(kit.mix(art3d.GLOW[side], (255, 255, 255), 0.12), a), radius=wide * 0.3)
        for end in (y - long / 2, y + long / 2 - 5):
            c.rect(x - wide / 2 - 0.5, end, wide + 1, 5, kit.alpha(metal, a), radius=1.5)

    @staticmethod
    def _ball(c, x: float, y: float, hot: float, a: float, r: float = 7.0) -> None:
        colour = burn(hot)
        c.glow(x, y, min(r * (3.0 + hot), 36.0), (*colour, int(120 * a)))
        c.circle(x, y, r, kit.alpha(kit.mix(colour, (255, 255, 255), 0.55 if r < 10 else 0.15), a), intensity=1.1)

    # ------------------------------------------------------------------ how it stands
    def _card(self, c, x: float, side: int, top: float, a: float) -> None:
        g, k, s, calm = self.game, self.k, -1 if side else 1, self.view.calm
        tone, align = art3d.GLOW[side], "right" if side else "left"
        points, w, h = g.scores[side], WIDE * k, HIGH * k
        left = x - w if side else x
        beat = 1.0 if calm else 0.5 + 0.5 * math.sin(self.t * 5)
        shine = (*tone, int(120 + 135 * beat))
        if self.tab[side] > 0.01:                       # it comes out from under the card
            tw, th = c.measure("Match point", 24 * k, "bold") + 44 * k, 46 * k
            ty = top + h - th + (th + 8 * k) * self.tab[side]
            self._lacquer(c, x if s > 0 else x - tw, ty, tw, th, a * self.tab[side], shine)
            c.text("Match point", x + s * 22 * k, ty + th / 2, 24 * k, kit.alpha(tone, a * self.tab[side]), weight="bold", align=align, anchor="middle")
        self._lacquer(c, left, top, w, h, a, shine if points == WIN_SCORE - 1 and not g.over else None)
        dw, dh = DRUM[0] * k, DRUM[1] * k
        dx, dy = (left + 14 * k if s > 0 else left + w - 14 * k - dw), top + (h - dh) / 2
        self._drum(c, side, dx, dy, dw, dh, a)
        at = dx + dw + 18 * k if s > 0 else dx - 18 * k
        c.text(self.names[side], at, top + 38 * k, 23 * k, kit.alpha(kit.TEXT, a), weight="semibold", align=align, anchor="middle")
        new = 0.0 if calm else pop(self.rolled[side], 0.7)
        for i in range(WIN_SCORE):                      # a mark for every point of the seven
            fresh = new if i == points - 1 else 0.0
            mx, my = at + s * (8 + i * 25) * k, top + 76 * k
            if fresh:
                c.glow(mx, my, 34 * k, (*tone, int(170 * fresh * a)))
            self._mark(c, mx, my, (12.5 + 8 * fresh) * k, kit.alpha(kit.mix(tone, (255, 255, 255), 0.6 * fresh) if i < points else UNLIT, a))

    def _drum(self, c, side: int, x: float, y: float, w: float, h: float, a: float) -> None:
        """Its points, on a drum behind a small window: the old number goes up and out, and the new one comes after it."""
        k, t = self.k, self.rolled[side]
        size, cx, cy = 76 * k, x + w / 2, y + h / 2
        c.rect(x, y, w, h, (0, 0, 0, int(150 * a)), radius=4 * k)
        if t < ROLL and not self.view.calm:
            on = 1.0 - (1.0 - t / ROLL) ** 3 * math.cos(t / ROLL * 5.0)                 # (it turns a little too far, and back)
            colour = kit.alpha(kit.mix(art3d.GLOW[side], (255, 255, 255), 0.7 * (1.0 - t / ROLL)), a)
            with c.clip(x + 2, y + 2, w - 4, h - 4):
                for n, yy in ((self.was[side], cy - on * h), (self.points[side], cy + (1.0 - on) * h)):
                    c.text(str(n), cx, yy, size, colour, weight="bold", align="center", anchor="middle")
        else:
            c.text(str(self.points[side]), cx, cy, size, kit.alpha(art3d.GLOW[side], a), weight="bold", align="center", anchor="middle")
        dark = lambda much: (6, 6, 9, int(much * a))  # noqa: E731
        c.gradient(x, y, w, h * 0.22, dark(210), dark(0))               # it is round: its upper and lower edge turn away
        c.gradient(x, y + h * 0.78, w, h * 0.22, dark(0), dark(210))
        c.rect(x, y, w, h, (0, 0, 0, 0), radius=4 * k, border=1.4, border_color=self._metal(a, 130))

    def _middle(self) -> float:
        """The table's own middle, across the window: it stands a little to the left when somebody sits at its other end."""
        return self.view.screen(*art3d.MIDDLE)[0]

    def _pause(self, c) -> None:
        a = self.touch_a
        if a < 0.01:
            return
        x, y, r = self.pause_at()
        c.circle(x, y, r, (12, 11, 16, int(190 * a)), border=2.0, border_color=self._metal(a, 170))
        self.icons.draw(c, "pause", x, y, r * 0.95, kit.alpha(kit.TEXT, a))

    def _rally(self, c) -> None:
        """How long the rally is, how long both paddles still are, and how long the longest rally at this table was."""
        g, k, a, calm = self.game, self.k, self.rally_a, self.view.calm
        if a < 0.02:
            return
        x, y, new = self._middle(), self.sill(), 0.0 if calm else pop(self.best_age, 1.2)
        best = g.longest and self.rally > g.longest
        w = (320 if g.longest else 260) * k
        self._lacquer(c, x - w / 2, y, w, 60 * k, a, (*GOLD, 255) if best else None)
        if new:
            c.glow(x, y + 30 * k, 210 * k, (*GOLD, int(110 * new * a)))
        size = 26 * k * (1 + 0.12 * (0.0 if calm else g.rally_pop))
        if g.longest:
            c.text(f"Rally {self.rally}", x - 142 * k, y + 25 * k, size, kit.alpha(kit.TEXT, a), weight="bold", anchor="middle")
            c.text("Longest yet" if best else f"Longest {g.longest}", x + 142 * k, y + 26 * k, 19 * k, kit.alpha(GOLD if best else SOFT, a), weight="semibold", align="right", anchor="middle")
        else:
            c.text(f"Rally {self.rally}", x, y + 25 * k, size, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        full, now = w - 36 * k, g.ph / PADDLE_H
        c.rect(x - full / 2, y + 43 * k, full, 7 * k, kit.alpha(UNLIT, a), radius=2 * k)
        for side in (0, 1):                             # both of them, end to end: they are always as long as each other
            c.rect(x - full / 2 * now if side == 0 else x, y + 43 * k, full / 2 * now, 7 * k, kit.alpha(art3d.GLOW[side], a))
            c.rect(x - full / 2 * now if side == 0 else x + full / 2 * now - 5 * k, y + 42 * k, 5 * k, 9 * k, kit.alpha(self.view.look.metal, a), radius=1.5 * k)

    # ------------------------------------------------------------------ hints, in the pause after a point
    def _teach(self, dt: float, counted: bool) -> None:
        g = self.game
        there = self.told > 0 or counted or g.over or g.state == "idle"                 # (notices go first, and so does the rally)
        self.tip_a = float(not there) if self.view.calm else kit.damp(self.tip_a, float(not there), 12, dt)
        if self.tip is not None:
            self.tip[1] += dt
            if self.tip[1] > TIP_TIME or counted or g.over:
                self.tip = None
            return
        if self.asked or g.over or g.state != "goal" or g.goal_t < TIP_AT:
            return
        self.asked = True
        for tip in TIPS:
            if tip in self.tips_done or not self._wants(tip):
                continue
            self.tips_done.add(tip)
            if g._kept("tips", tip) < TIP_TIMES:
                g._keep("tips", tip, g._kept("tips", tip) + 1)
                self.tip = [self._words(tip), 0.0]
            return

    def _wants(self, tip: str) -> bool:
        g = self.game
        if not g.points:
            return False
        last = g.points[-1]
        if tip == "short":
            return last.hits > PRESSURE_FROM + 2
        if tip == "middle":
            return not g.two_players and last.side == 1 and last.how != "serve" and last.off > 160
        return g.returns >= 8 and (not g.curved if tip == "swipe" else g.ended * 8 < g.returns)

    @staticmethod
    def _words(tip: str) -> str:
        return {"short": "Long rallies shrink both paddles, from the seventh hit on", "middle": "Go back to the middle after every hit",
                "swipe": "Move your paddle as you hit, and the ball curves", "ends": "The ends of a paddle send the ball off at an angle"}[tip]

    def _hint(self, c, W: float) -> None:
        if self.tip is None or self.tip_a < 0.01:
            return
        words, t = self.tip
        k, calm = self.k, self.view.calm
        size = kit.fit_text(c, words, W - 150 * k, 23 * k, "semibold", 13)
        w, h = c.measure(words, size, "semibold") + 92 * k, 54 * k
        a = min(1.0, t / 0.2 + float(calm), (TIP_TIME - t) / 0.3) * self.tip_a
        x = min(max(self._middle() - w / 2, 12.0), W - w - 12.0)
        y = self.sill() + 3 * k + (0.0 if calm else 14 * (1.0 - ease(t / 0.25)))
        self._lacquer(c, x, y, w, h, a)
        self.icons.draw(c, "bulb", x + 34 * k, y + h / 2, 26 * k, kit.alpha(GOLD, a))
        c.text(words, x + 62 * k, y + h / 2, size, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")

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
        """Whose point it was and how it was made, and who has won."""
        if self.news is None or self.game.state == "play":
            return
        words, under, side, age, life = self.news
        a = min(1.0, age / 0.15 + float(self.view.calm), (life - age) / 0.35)
        if self.game.state == "serve":                  # the count comes next: both would be too much
            a = min(a, 1.0 - (self.game.serve_len - self.game.serve_t) / 0.10)
        if a <= 0.0:
            return
        k, size = self.over, 44 * self.over
        x, y = self.view.screen(*art3d.MIDDLE)
        w = max(c.measure(words, size, "bold"), c.measure(under, 24 * k, "semibold")) + 90 * k
        w, h = min(w, self.view.ui_size[0] - 20), (128 if under else 92) * k
        x = min(max(x, w / 2 + 10), self.view.ui_size[0] - w / 2 - 10)
        y -= 0.0 if self.view.calm else 10 * (1 - ease(age / 0.2)) * k
        self._lacquer(c, x - w / 2, y - h / 2, w, h, a)
        c.text(words, x, y - (18 * k if under else 0.0), size, kit.alpha(kit.mix(art3d.GLOW[side], (255, 255, 255), 0.25), a), weight="bold", align="center", anchor="middle")
        if under:
            c.text(under, x, y + 30 * k, 24 * k, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")

    # ------------------------------------------------------------------ before the first move
    def stood(self) -> str:
        """How your matches against him went until now."""
        s = self.game.stand
        n = s["won"] + s["lost"]
        if not n:
            return "Your first match"
        return f"You have won {s['won']} of {n}" + (f", {s['row']} in a row" if s["row"] >= 2 else "")

    def _shown(self) -> float:
        """How much of what is there before the first move shows."""
        return self.ready_a * (1.0 if self.view.calm else ease((self.seen - 0.15) / 0.35))

    def across_at(self) -> tuple[float, float, float, float]:
        """Where whoever sits across is introduced: over him, below his card. (x, y, width, height)"""
        k = self.k
        return self.view.ui_size[0] / 2 + self.half - 372 * k, (TOP + HIGH + 26) * k, 372 * k, 118 * k

    def _across(self, c, W: float) -> None:
        """Who that is, how he plays, and how your matches against him went."""
        who, a, k = self.view.look.who, self._shown(), self.k
        if who is None or a < 0.01:
            return
        x, y, w, h = self.across_at()
        y += 0.0 if self.view.calm else -24 * (1.0 - a)
        cam, aspect = self.view.camera(), self.view.aspect
        z = art3d.on_table(0.0, self.game.paddle_y[1])[1]
        u, v = art3d.on_screen(cam, aspect, cast3d.SEAT + 0.02, 0.60, z * 0.55)
        hx, hy = u * W, v * self.view.ui_size[1] - 8 * k
        fx = min(max(hx, x + 40 * k), x + w - 40 * k)
        if hy > y + h + 10 * k:                         # a thread down to his hat
            c.line(fx, y + h, hx, hy, 2.4, self._metal(a))
            c.circle(hx, hy, 5 * k, self._metal(a, 255))
        self._lacquer(c, x, y, w, h, a)
        for i, line in enumerate(kit.wrap(c, MANNERS[who], w - 40 * k, 20 * k, "semibold", lines=2)):
            c.text(line, x + 20 * k, y + (30 + 26 * i) * k, 20 * k, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
        stood = self.stood()
        c.text(stood, x + 20 * k, y + 91 * k, kit.fit_text(c, stood, w - 40 * k, 19 * k, "semibold", 10), self._metal(a, 255), weight="semibold", anchor="middle")

    def keys(self) -> list:
        """What moves a paddle, for whatever was used last."""
        g, dev = self.game, self.game.input.last_device
        if g.two_pads and dev == "gamepad":
            return [("Gamepad 1", "Player 1"), ("Gamepad 2", "Player 2")]
        if g.two_players:
            return {"touch": [("Left half", "Player 1"), ("Right half", "Player 2")], "mouse": [("Drag left", "Player 1"), ("Drag right", "Player 2")],
                    "gamepad": [("Left stick", "Player 1"), ("↑  ↓", "Player 2")]}.get(dev, [("W  S", "Player 1"), ("↑  ↓", "Player 2")])
        return {"gamepad": [("Left stick", "Move your paddle")], "mouse": [("Pointer", "Your paddle follows it")], "touch": [("Finger", "Your paddle follows it")]}.get(
            dev, [("W  S", "or"), ("↑  ↓", "Move your paddle")])

    def goal(self) -> list:
        """What there is to beat."""
        g = self.game
        out = ["First to seven"]
        if g.two_players and sum(TONIGHT):
            out.append(f"Tonight {TONIGHT[0]}–{TONIGHT[1]}")
        if g.before is not None:
            out.append(f"Best {result(g.before)}" if g.before != WIN else "Won before")
        if g.longest:
            out.append(f"Longest rally {g.longest}")
        return out

    def _start_box(self) -> tuple[float, float, float, float]:
        """Where the panel before the first move is (x, y, width and height): below the ball, and as much out of the table's way as it
        can be."""
        W, H = self.view.ui_size
        small = W < WIDE_ENOUGH                              # (there the drawings stand over their words)
        w = min(1240.0 if self.cards else 760.0, W - 24.0)
        h = (212.0 if small else 148.0) + 58.0 if self.cards else 128.0
        x = min(max(self._middle() - w / 2, 12.0), W - w - 12.0)
        return x, H - 20.0 - h, w, h

    def _before(self, c, W: float, H: float) -> None:
        """What to press; in the first few matches how it is played, later what there is to beat."""
        a = self._shown()
        if a < 0.01:
            return
        x, y, w, h = self._start_box()
        y += 0.0 if self.view.calm else 30 * (1.0 - a)
        mid, small = x + w / 2, W < WIDE_ENOUGH
        self._board(c, x, y, w, h, a, 222)
        if self.cards:
            col = w / 3
            for i, (draw, words) in enumerate(zip((self._draw_angle, self._draw_curve, self._draw_short), KNOW, strict=True)):
                px = x + i * col
                if i:
                    c.rect(px, y + 40, 1.4, h - 58 - 56, self._metal(a, 70))
                draw(c, px + col / 2 - 60 if small else px + 26, y + 34, a)
                fs = 17 if small else 21
                lines = kit.wrap(c, words, col - (28 if small else 184), fs, "semibold", lines=3)
                for n, line in enumerate(lines):
                    ly = y + (172 if small else 84) + (n - (len(lines) - 1) / 2) * (fs + (4 if small else 6))
                    c.text(line, px + (col / 2 if small else 164), ly, fs, kit.alpha(kit.TEXT, a), weight="semibold", align="center" if small else "left", anchor="middle")
            c.rect(x + 30, y + h - 60, w - 60, 1.4, self._metal(a, 70))
        else:
            words = "   ·   ".join(self.goal())
            c.text(words, mid, y + 54, kit.fit_text(c, words, w - 60, 24, "semibold", 14), kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
        self._keycaps(c, mid, y + h - 33, w - 60, a)
        words = {"touch": "Touch to start", "mouse": "Click to start", "gamepad": "Press any button to start"}.get(self.game.input.last_device, "Press any key to start")
        self._pill(c, words, mid, y, a)

    def _keycaps(self, c, mid: float, y: float, room: float, a: float) -> None:
        keys = self.keys()
        for size in (20.0, 17.0, 14.0):                 # as large as there is room for
            width = [c.measure(key, size, "semibold") + 26 + 10 + c.measure(what, size, "medium") for key, what in keys]
            gap = 38.0 if self.game.two_players else 14.0
            if sum(width) + gap * (len(keys) - 1) <= room:
                break
        x = mid - (sum(width) + gap * (len(keys) - 1)) / 2
        for (key, what), w in zip(keys, width, strict=True):
            kw = c.measure(key, size, "semibold") + 26
            c.rect(x, y - 17, kw, 34, kit.alpha((36, 32, 38, 240), a), radius=4, border=1.3, border_color=self._metal(a, 150))
            c.text(key, x + kw / 2, y, size, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
            c.text(what, x + kw + 10, y, size, kit.alpha(kit.TEXT, a), weight="medium", anchor="middle")
            x += w + gap

    # ---- the drawings, each 120 by 100: three seconds, over and over
    def _beat(self, i: int, still: float, life: float = 3.0) -> float:
        """Where in its three seconds a drawing is; the three take turns."""
        return still if self.view.calm else (self.seen + life - 0.4 * i) % life

    def _dots(self, c, points, a: float, colour=(255, 255, 255)) -> None:
        for px, py in points:
            c.circle(px, py, 1.7, (*colour, int(a)))

    def _draw_angle(self, c, x: float, y: float, a: float) -> None:
        """The ball meets the paddle in the middle, at its upper end and at its lower one, and each time it goes somewhere else."""
        t = self._beat(0, 1.82)
        turn, u = int(t) % 3, t % 1.0
        px, cy = x + 16, y + 50
        for i, off in enumerate((0, -1, 1)):            # where it would go from each
            here = i == turn and u > 0.4
            self._dots(c, [(px + 13 + math.cos(off * 0.55) * s, cy + off * 17 + math.sin(off * 0.55) * s) for s in range(14, 75, 10)], (200 if here else 70) * a)
        off = (0, -1, 1)[turn]
        self._paddle(c, px, cy, 54, 0, a)
        bx, by = px + 13, cy + off * 17
        if u < 0.42:
            k = 1.0 - u / 0.42
            bx, by = bx + 92 * k, by - off * 10 * k
        else:
            s = 74 * (u - 0.42) / 0.58
            bx, by = bx + math.cos(off * 0.55) * s, by + math.sin(off * 0.55) * s
        fade = min(1.0, u / 0.10, (1.0 - u) / 0.12) if not self.view.calm else 1.0
        if not self.view.calm and 0.42 <= u < 0.60:
            c.ring(px + 9, cy + off * 17, 6 + 70 * (u - 0.42), 2, kit.alpha(art3d.GLOW[0], a * (1 - (u - 0.42) / 0.18)))
        self._ball(c, bx, by, 0.1, a * fade)

    def _draw_curve(self, c, x: float, y: float, a: float) -> None:
        """The paddle is on its way up as the ball comes, and the ball goes on that way."""
        t = self._beat(1, 2.05)
        px, cy, hit = x + 16, y + 56, 1.0
        path = lambda s: (px + 13 + 94 * s, cy + 34 * s - 76 * s * s)  # noqa: E731
        self._dots(c, [(px + 13 + 94 * s / 8, cy + 34 * s / 8) for s in range(2, 9)], 64 * a)          # (where it would have gone)
        self._dots(c, [path(s / 10) for s in range(2, 11)], (190 if t > hit else 70) * a)
        up = ease((t - hit + 0.45) / 0.8)
        y0 = cy + 22 - 40 * up
        self._paddle(c, px, y0, 50, 0, a)
        if 0.05 < up < 0.95 or self.view.calm:          # it is moving
            for i in range(3):
                c.line(px - 14 + 4 * i, y0 + 34 + 6 * i, px - 14 + 4 * i, y0 + 44 + 6 * i, 2, kit.alpha((*art3d.GLOW[0], 150), a))
        k = t / hit
        fade = min(1.0, t / 0.15, (3.0 - t) / 0.25)
        if t < hit:
            self._ball(c, px + 13 + 92 * (1 - k), cy - 6 * (1 - k), 0.2, a * fade)
        else:
            s = min(1.0, (t - hit) / 1.45)
            self._ball(c, *path(s), 0.3, a * fade * (1.0 - ease((s - 0.9) / 0.1)))

    def _draw_short(self, c, x: float, y: float, a: float) -> None:
        """To and fro it goes, quicker every time, until there is hardly a paddle left."""
        t = self._beat(2, 1.86)
        at = (0.0, 0.56, 1.05, 1.48, 1.86, 2.19, 2.48, 2.73, 3.001)
        i = next(n for n in range(len(at) - 1) if t < at[n + 1])
        k = (t - at[i]) / (at[i + 1] - at[i])
        n = 4 + i                                       # the hit it is on its way from
        long = lambda m: 60 * (1 - 0.6 * max(0, m - 6) / 6)  # noqa: E731
        now = long(n) if self.view.calm else long(n - 1) + (long(n) - long(n - 1)) * ease(k * 3)
        left, right, cy = x + 10, x + 110, y + 40
        self._paddle(c, left, cy, now, 0, a)
        self._paddle(c, right, cy, now, 1, a)
        wave = lambda m: 11 * math.sin(m * 2.4)  # noqa: E731
        go = k if i % 2 == 0 else 1 - k
        bx = left + 13 + (right - left - 26) * go
        fade = 1.0 if self.view.calm else min(1.0, t / 0.12, (3.0 - t) / 0.15)
        hot = (n - 4) / 6
        if not self.view.calm:
            for j in range(1, 5):
                b = k - 0.05 * j * (1 + 0.12 * i)
                if b > 0:
                    c.circle(left + 13 + (right - left - 26) * (b if i % 2 == 0 else 1 - b), cy + wave(n) + (wave(n + 1) - wave(n)) * b, 5.4 - j, (*burn(hot), int(90 * a * fade / j)))
        self._ball(c, bx, cy + wave(n) + (wave(n + 1) - wave(n)) * k, hot, a * fade)
        c.text(f"Hit {n}", x + 60, y + 90, 17, kit.alpha(kit.mix(SOFT, GOLD, float(n > PRESSURE_FROM)), a), weight="semibold", align="center", anchor="middle")

    # ------------------------------------------------------------------ when a match is over
    def _over(self, c, W: float, H: float) -> None:
        """How it went: the result, what there is to know about it, a photograph, and every point of the match."""
        g, calm = self.game, self.view.calm
        t = g.over_t - FROM
        a = float(t > 0) if calm else ease(t / 0.3)
        a *= ease(1.0 - self.gone / 0.12)
        if a <= 0.004:
            return
        c.rect(0, 0, W, H, (4, 3, 6, int(120 * a)))
        x, y, w, h = self._panel()
        y += 0.0 if calm else 30 * (1.0 - a)
        self._board(c, x, y, w, h, a, 248)
        now = 9.0 if calm else t
        if h < 800:
            pw, ph = 262.0, 300.0
            self._words_of(c, x + 46, y, 548.0, a, now)
            for i, fact in enumerate(self.facts()):
                self._fact(c, x + 616, y + 82 + 92 * i, fact, 288.0, a, now)
            self._photo(c, x + w - 46 - pw, y + 40, pw, ph, a, now)
            c.rect(x + 46, y + 374, w - 92, 1.4, self._metal(a, 80))
            self._match(c, x + 46, y + 396, w - 92, 250.0, a, now)
        else:
            left, room = x + 34, w - 68
            pw, ph = 214.0, 245.0
            self._photo(c, x + w - 34 - pw, y + 34, pw, ph, a, now)
            self._words_of(c, left, y - 8, room, a, now, room - pw - 24)
            for i, fact in enumerate(self.facts()):
                self._fact(c, left, y + 420 + 70 * i, fact, room, a, now)
            c.rect(left, y + 610, room, 1.4, self._metal(a, 80))
            self._match(c, left, y + 634, room, 252.0, a, now)
        if g.over_t > SKIP_AFTER:
            device = g.input.last_device
            words = {"touch": "Tap to go on", "gamepad": "Press A to go on", "mouse": "Click to go on"}.get(device, "Press a key to go on")
            again = {"touch": "", "gamepad": "View"}.get(device, "R")
            b = a * (1.0 if calm else ease((g.over_t - SKIP_AFTER) / 0.25))
            self._pill(c, words + (f", {again} to play again" if again else ""), W / 2, y + h, b, 22)

    def _words_of(self, c, x: float, y: float, room: float, a: float, t: float, short: float | None = None) -> None:
        """What it is called, how it ended, and what to think of that. ``short``: the room beside the photograph, if that is there."""
        g = self.game
        title, tip = g.ending()
        short = short or room
        over = f"{(g.mode or 'Vs CPU').upper()}   ·   {self.view.look.name.upper()}"
        c.text(over, x, y + 54, kit.fit_text(c, over, short * 0.86, 16, "semibold", 9), kit.alpha(SOFT, a), weight="semibold", tracking=0.12, anchor="middle")
        c.text(title, x, y + 112, kit.fit_text(c, title, short, 46, "bold", 24), kit.alpha(GOLD if g.beaten else kit.TEXT, a), weight="bold")
        size, base, at = 118.0, y + 226, x - 3
        for side in (0, 1):
            on = 1.0 if self.view.calm else ease((t - 0.1 - 0.12 * side) / 0.3)
            text = str(g.scores[side])
            c.text(text, at, base + 14 * (1 - on), size, kit.alpha(art3d.GLOW[side], a * on), weight="bold")
            at += c.measure(text, size, "bold") + 20
            if side == 0:
                c.rect(at, base - 46, 34, 8, kit.alpha(SOFT, a), radius=2)
                at += 54
        best, before = result(g.before) if g.before is not None else "", g.before
        if g.two_players:
            under, new = f"{len(g.points)} points in {g.clock}", False
        elif g.beaten:                                  # (the tip may have said already what it was)
            under, new = "New best" if before == WIN or best in tip else f"New best. It was {best}", True
        else:
            under, new = f"Your best here: {best}" if before is not None else "The first one to beat", False
        c.text(under, x, y + 260, 21, kit.alpha(GOLD if new else SOFT, a), weight="semibold", anchor="middle")
        self.icons.draw(c, "trophy" if g.beaten else "bulb", x + 12, y + 300, 25, kit.alpha(GOLD, a))
        for n, line in enumerate(kit.wrap(c, tip, room - 40, 20, "semibold", lines=3)):
            c.text(line, x + 40, y + 300 + 25 * n, 20, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")

    def facts(self) -> list:
        """(what is drawn beside it, the number, what that is, and a line under it)."""
        g = self.game
        n = g.best_rally
        rally = f"Longest yet, it was {g.longest}" if g.longest and n > g.longest else f"The longest here: {g.longest}" if g.longest else "One to beat"
        if g.two_players:
            curved = [sum(p.how == "curve" and p.side == side for p in g.points) for side in (0, 1)]
            last = ("curve", str(sum(curved)), "points curved", "Move as you hit" if not sum(curved) else "As many each" if curved[0] == curved[1] else f"{max(curved)} by Player {1 if curved[0] > curved[1] else 2}")
        else:
            s = g.stand
            last = ("won", f"{s['won']} of {s['won'] + s['lost']}", "matches won", f"{s['row']} in a row" if s["row"] >= 2 else "In this room")
        return [("rally", str(n), "longest rally", rally),
                ("ball", str(int(g.top_speed / 10)), "top speed", f"The ball burned {colour_of(g.top_speed)}" if g.top_speed else "Nobody hit it"), last]

    def _fact(self, c, x: float, y: float, fact: tuple, room: float, a: float, t: float) -> None:
        what, big, words, under = fact
        g, cx = self.game, x + 26
        if what == "rally":
            for side in (0, 1):
                self._paddle(c, cx + (20 if side else -20), y, 40, side, a, self.view.look.metal, 8)
            go = 0.5 if self.view.calm else 0.5 - 0.5 * math.cos(t * 5.0)
            self._ball(c, cx - 11 + 22 * go, y, 0.2, a, 5)
        elif what == "ball":
            self._ball(c, cx, y, heat_of(g.top_speed), a, 13)
        elif what == "won":
            self.icons.draw(c, "trophy", cx, y, 40, kit.alpha(GOLD if g.stand["won"] else kit.FAINT, a))
        else:
            self._glyph(c, "curve", cx, y, a, 46)
        size = kit.fit_text(c, big, room - 66 - 118, 36, "bold", 14)
        c.text(big, x + 66, y, size, kit.alpha(kit.TEXT, a), weight="bold", anchor="middle")
        at = x + 66 + max(62, c.measure(big, size, "bold") + 14)
        for i, (line, size, colour) in enumerate(((words, 20, kit.TEXT), (under, 16, SOFT))):
            c.text(line, at, y - 12 + 25 * i, kit.fit_text(c, line, x + room - at, size, "semibold", 9), kit.alpha(colour, a), weight="semibold", anchor="middle")

    def _photo(self, c, x: float, y: float, w: float, h: float, a: float, t: float) -> None:
        """The hotel's photograph, in a frame."""
        c.shadow(x, y, w, h, radius=4, blur=26, color=(0, 0, 0, int(170 * a)), offset=(0, 8))
        c.rect(x, y, w, h, kit.alpha((24, 20, 22), a), radius=4)
        photo = self.view.photo
        if photo is not None:
            c.image(photo, x + 9, y + 9, w - 18, h - 18, (255, 255, 255, int(255 * a)), src=(0.0, 1.0, 1.0, 0.0), radius=2)
        if not self.view.calm and t < 0.35:             # (it has only just come out of its bath)
            c.rect(x + 9, y + 9, w - 18, h - 18, (255, 250, 240, int(200 * a * (1 - ease(t / 0.35)))), radius=2)
        c.rect(x + 3, y + 3, w - 6, h - 6, (0, 0, 0, 0), radius=3, border=2.4, border_color=self._metal(a, 235))
        c.rect(x + 8, y + 8, w - 16, h - 16, (0, 0, 0, 0), radius=2, border=1.2, border_color=self._metal(a, 120))

    def _glyph(self, c, kind: str, x: float, y: float, a: float, size: float = 22.0) -> None:
        """How a point was made, as a small sign."""
        k, colour = size / 22.0, kit.alpha(SOFT, a)
        if kind == "curve":
            for i in range(7):
                s0, s1 = i / 7, (i + 1) / 7
                at = [(x + (-9 + 15 * s) * k, y + (5 + 5 * s - 15 * s * s) * k) for s in (s0, s1)]
                c.line(*at[0], *at[1], 2.2 * k, colour)
            c.circle(x + 7 * k, y - 6 * k, 3.4 * k, kit.alpha(kit.TEXT, a))
        elif kind == "end":
            c.rect(x - 7 * k, y - 6 * k, 4.5 * k, 16 * k, colour, radius=1.5 * k)
            c.line(x - 1 * k, y - 4 * k, x + 6 * k, y - 9 * k, 2.2 * k, colour)
            c.circle(x + 7 * k, y - 9.5 * k, 3.4 * k, kit.alpha(kit.TEXT, a))
        else:
            c.line(x - 9 * k, y, x + 4 * k, y, 2.2 * k, colour)
            c.circle(x + 7 * k, y, 3.4 * k, kit.alpha(kit.TEXT, a))

    def _match(self, c, x: float, y: float, w: float, h: float, a: float, t: float) -> None:
        """Every point of the match, one after the other: a bar up is yours, one down is theirs, and it is as long as its rally was.
        Below stands the score."""
        g = self.game
        points = g.points
        c.text("POINT BY POINT", x, y + 8, 16, kit.alpha(SOFT, a), weight="semibold", tracking=0.12, anchor="middle")
        at, least = x + w, x + c.measure("POINT BY POINT", 16, "semibold", 0.12) + 26
        for kind, words in (("serve", "From the serve"), ("end", "Off the end"), ("curve", "It curved")):       # what the signs mean that are there
            if any(p.how == kind for p in points):
                c.text(words, at, y + 8, 15, kit.alpha(SOFT, a), weight="semibold", align="right", anchor="middle")
                at -= c.measure(words, 15, "semibold") + 44
                self._glyph(c, kind, at + 26, y + 8, a, 18)
        words = "Up Player 1, down Player 2, as long as the rally was" if g.two_players else f"Up yours, down {'his' if self.view.look.who else 'theirs'}, as long as the rally was"
        beside = at - least > c.measure(words, 15, "semibold") + 20     # and what a bar does: in the same line if it has the room
        c.text(words, least if beside else x, y + (8 if beside else 32), 15, kit.alpha(SOFT, a), weight="semibold", anchor="middle")
        top, low = y + (30 if beside else 50), y + h - 26
        mid, half = (top + low) / 2, (low - top) / 2 - 4
        col = w / max(WIN_SCORE, len(points))
        wide = min(36.0, col * 0.44)
        c.rect(x, mid - 0.7, w, 1.4, self._metal(a, 110))
        most = max([8, *(p.hits for p in points)])
        longest = max(points, key=lambda p: p.hits) if points else None
        stand = [0, 0]
        for i, p in enumerate(points):
            stand[p.side] += 1
            on = 1.0 if self.view.calm else way_of(i, len(points), t)
            if on <= 0.0:
                break
            cx, up = x + (i + 0.5) * col, -1 if p.side == 0 else 1
            long = (8 + (half - 30) * p.hits / most) * on
            c.rect(cx - wide / 2, mid - 3 - long if up < 0 else mid + 3, wide, long, kit.alpha(art3d.GLOW[p.side], a), radius=4)
            end = mid + up * (long + 17)
            if p is longest and p.hits > 1:
                words = f"{p.hits} hits"
                c.text(words, cx, end, 17, kit.alpha(kit.TEXT, a * on), weight="bold", align="center", anchor="middle")
            if p.how:                                   # its sign is on the other side of the line, where nothing else is
                self._glyph(c, p.how, cx, mid - up * 20, a * on, min(22.0, col * 0.42))
            last = i == len(points) - 1
            c.text(f"{stand[0]}–{stand[1]}", cx, y + h - 6, min(16.0, col * 0.30), kit.alpha(kit.TEXT if last else SOFT, a * on), weight="bold" if last else "semibold", align="center", anchor="middle")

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
        for i in range(WIN_SCORE):                      # its lamps come on, one after another
            on = 1.0 if self.view.calm else 0.2 + 0.8 * max(0.0, math.cos(math.tau * (self.waited * 0.7 - i / WIN_SCORE))) ** 2
            self._mark(c, W / 2 + (i - 3) * 30 * k, H * 0.46 + 142 * k, 11 * k, kit.alpha(burn(0.5), a * on))
        c.end()

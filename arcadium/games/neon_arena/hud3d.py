"""Neon Arena's interface in the engine window, in UI pixels (1080 tall).

The two far corners hold everything: the score and what it is multiplied by on the left, where you are, your bombs and your
ships on the right. The sign between them says how far you are. On the field there is nothing but points, small and added
together where several things go at once: a new bomb, a new ship or a higher multiplier shows where it is counted.

For fingers there are two sticks, which come down wherever a thumb does, and a button for the smart bomb. It only reads the
game's state; moments it should react to arrive through ``event``.
"""

from __future__ import annotations

import math

from ...shell import kit
from . import art3d
from .waves import WAVES

LIME, GOLD, CYAN, PINK = (190, 255, 104), (255, 210, 104), (96, 214, 255), (255, 120, 170)
GLASS = (12, 14, 26, 168)
MARGIN = 40.0
STEPS = 10                      # gems for one step of the multiplier
MOST = 40                       # and the highest there is
STICK, KNOB = 111.0, 39.0       # how wide a stick is, and its knob
BOMB_R = 63.0                   # and the bomb's button
NEWS = 1.8                      # seconds what is new stays next to where it is counted
TOGETHER, NEAR = 0.28, 84.0     # points made this soon after others, and this close, are added to them
POINTS = 0.85                   # seconds they show
WAIT = 0.35                     # seconds the yard is looked for before anybody is told to wait
SHIP = ((15, 0), (-10, 10), (-5, 0), (-10, -10))


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def pop(age: float, life: float = 0.4) -> float:
    """A bump that is over after ``life`` seconds, from 1 down to 0."""
    k = max(0.0, 1.0 - age / life)
    return k * k


def bomb_button(ui_size) -> tuple:
    """Where the smart bomb's button is: (x, y, radius)."""
    return max(ui_size[0] - 153.0, ui_size[0] * 0.8), 651.0, BOMB_R


def rests(ui_size) -> dict:
    """Where the sticks wait for a thumb."""
    x = min(330.0, ui_size[0] * 0.25)
    return {"L": (x, 855.0), "R": (ui_size[0] - x, 855.0)}


class Points:
    """What was scored in one place at about the same time."""

    __slots__ = ("x", "y", "sum", "colour", "age")

    def __init__(self, x, y, points, colour):
        self.x, self.y, self.sum, self.colour, self.age = x, y, points, colour, 0.0


class Hud:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.icons = host.gfx.icons
        self.t = 0.0
        self.points: list[Points] = []
        self.shown = float(view.game.score)             # the score as it counts up
        self.since = {"mult": 9.0, "bomb": 9.0, "ship": 9.0, "gem": 9.0, "used": 9.0}          # seconds since each last changed
        self.news: list | None = None                   # [words, a line under them, colour, seconds, how long]
        self.ready_a, self.touch_a = 0.0, 0.0
        self.waited = 0.0

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        if kind == "points":
            self._score(kw["x"], kw["y"], kw["points"], kw["colour"])
        elif kind == "bonus":
            self.since[kw["what"]] = 0.0
        elif kind in ("mult", "gem"):
            self.since[kind] = 0.0
        elif kind == "bomb":
            self.since["used"] = 0.0
        elif kind == "clear":
            self.news = [f"Wave {kw['wave']} clear", f"+{kw['bonus']:,}", LIME, 0.0, 2.2]
        elif kind in ("go", "wave", "yard") and self.game.started:
            self._place(kind)

    def _place(self, kind: str) -> None:
        """Which wave begins, and which quarter of the yard."""
        g = self.game
        look = art3d.LOOKS[art3d.quarter(g.level)[0]]
        colour = kit.mix(look.tubes[0], (255, 255, 255), 0.35)
        if not g.waves_mode:
            self.news = [look.name, f"LEVEL {int(g.level)}", colour, 0.0, 2.4]
        elif kind != "yard":                            # (its wave has said so already)
            self.news = [f"Wave {g.wave}", look.name.upper() if g.wave % 5 == 1 else "", colour, 0.0, 2.2]

    def _score(self, x, y, points, colour) -> None:
        for p in reversed(self.points):
            if p.age < TOGETHER and math.hypot(p.x - x, p.y - y) < NEAR:
                p.sum += points
                p.age = min(p.age, 0.06)
                return
        self.points = [*self.points[-11:], Points(x, y, points, colour)]

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        for k in self.since:
            self.since[k] += dt
        for p in self.points:
            p.age += dt
        self.points = [p for p in self.points if p.age < POINTS]
        if self.news is not None:
            self.news[3] += dt
            if self.news[3] > self.news[4]:
                self.news = None
        gap = g.score - self.shown
        self.shown = float(g.score) if self.view.calm or abs(gap) < 1 else self.shown + gap * (1 - math.exp(-14 * dt))
        waiting = not g.started and not g.over
        self.ready_a = kit.damp(self.ready_a, float(waiting), 9, dt) if self.t > 0.1 else float(waiting)
        self.touch_a = kit.damp(self.touch_a, float(g.input.last_device == "touch" and not g.over), 9, dt)

    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g = self.game
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        if g.flash.alpha >= 2 and not self.view.calm:
            c.rect(0, 0, W, H, (*g.flash.color[:3], int(g.flash.alpha)))
        half = min(W / 2, 960.0) - MARGIN               # a wide screen keeps it all near the middle
        self.k = min(1.0, W / 860.0)                    # and a narrow one makes it smaller
        self._points(c)
        self._left(c, W / 2 - half)
        self._right(c, W / 2 + half)
        self._news(c, W / 2)
        if self.touch_a > 0.01:
            self._thumbs(c)
        self._prompt(c, W / 2, H)
        c.end()

    # ------------------------------------------------------------------ the corners
    def _left(self, c, x: float) -> None:
        """The score, what it is multiplied by, and the way to the next step: a gem for each of the ten it takes."""
        g, k = self.game, self.k
        c.text("SCORE", x, 46, 15, kit.DIM, weight="semibold", tracking=0.14)
        if g.best:
            c.text(f"BEST {g.info.fmt(max(g.best, g.score), g.mode)}", x + c.measure("SCORE", 15, "semibold", 0.14) + 24, 46, 15, kit.FAINT, weight="semibold", tracking=0.08)
        c.text(f"{round(self.shown):,}", x, 104, 62 * k, kit.TEXT, weight="bold")
        new = 0.0 if self.view.calm else pop(self.since["mult"], 0.5)
        size = 40 * k * (1 + 0.45 * new)
        c.text(f"×{g.mult}", x, 156, size, kit.mix(LIME, (255, 255, 255), 0.7 * new), weight="bold", intensity=1.2 + new)
        at = x + c.measure(f"×{g.mult}", size, "bold") + 16
        have = STEPS if g.mult >= MOST else g.geom_count % STEPS
        for i in range(STEPS):
            on = i < have
            s = 12.0 * k * (1.0 + (0.5 * pop(self.since["gem"], 0.2) if on and i == have - 1 and not self.view.calm else 0.0))
            c.rect(at + 7 * k - s / 2, 142 - s / 2, s, s, LIME if on else (255, 255, 255, 44), radius=2, rotation=math.pi / 4, intensity=1.15 if on else 1.0)
            at += 20 * k

    def _right(self, c, x: float) -> None:
        """Which quarter it is and how far along, the smart bombs and the ships that are left."""
        g, k = self.game, self.k
        if g.waves_mode:
            left = len(g.enemies) + len(g.spawns) + len(g.queue)
            small, big = f"{left} LEFT", f"Wave {max(1, g.wave)}"
            w = c.measure(f" of {len(WAVES)}", 24 * k, "semibold")
            c.text(f" of {len(WAVES)}", x, 92, 24 * k, kit.DIM, weight="semibold", align="right")
            c.text(big, x - w, 92, 40 * k, kit.TEXT, weight="bold", align="right")
        else:
            small, big = f"{int(g.play_t) // 60}:{int(g.play_t) % 60:02d}", f"Level {int(g.level)}"
            c.text(big, x, 92, 40 * k, kit.TEXT, weight="bold", align="right")
        c.text(f"{self.view.look.name.upper()}   {small}", x, 46, 15, kit.DIM, weight="semibold", tracking=0.14, align="right")
        # ships: those still to come, not the one you fly
        spare, step = max(0, g.lives - int(g.alive)), 34 * k
        new = 0.0 if self.view.calm else pop(self.since["ship"], 0.6)
        at = x - 13 * k
        for i in range(spare):
            last = i == spare - 1
            self._ship(c, at - i * step, 142, k * (1 + (0.6 * new if last else 0.0)), kit.mix(kit.TEXT, LIME, new if last else 0.0))
        at -= spare * step + (12 * k if spare else 0.0)
        new = 0.0 if self.view.calm else pop(self.since["bomb"], 0.6)
        for i in range(g.bombs):
            last = i == g.bombs - 1
            self.icons.draw(c, "bomb", at - i * step, 142, 28 * k * (1 + (0.6 * new if last else 0.0)), GOLD)
        # what has just been added, in words: on one line under them, clear of the field
        for what, words, colour in (("bomb", "Bonus bomb", GOLD), ("ship", "Extra ship", LIME)):
            age = self.since[what]
            if age < NEWS:
                a = min(1.0, age / 0.12, (NEWS - age) / 0.4)
                c.text(words, x, 178, 19 * k, kit.alpha(colour, a), weight="bold", align="right", anchor="middle", shadow=(0, 1, 8, (0, 0, 0, int(200 * a))))
                x -= c.measure(words, 19 * k, "bold") + 18

    @staticmethod
    def _ship(c, x, y, size, colour) -> None:
        """Your ship, nose up."""
        pts = [(x + py * 0.95 * size, y - px * 0.95 * size) for px, py in SHIP]
        for a, b in zip(pts, pts[1:] + pts[:1], strict=True):
            c.line(*a, *b, 2.6 * size, colour)

    # ------------------------------------------------------------------ on the field
    def _points(self, c) -> None:
        """Points, where they were made; two that would cover each other are one above the other."""
        taken = []
        for p in reversed(self.points):
            k = p.age / POINTS
            size = min(33.0, 17.0 + 2.6 * math.log10(max(10, p.sum)) ** 1.25)
            if not self.view.calm:
                size *= 1.0 + 0.35 * pop(p.age, 0.16)
            x, y = self.view.screen(p.x, p.y - 12 - (0 if self.view.calm else 34 * (1 - (1 - k) ** 2)))
            text = f"+{p.sum:,}"
            wide = c.measure(text, size, "bold") / 2
            for _ in range(8):
                hit = next((t for t in taken if abs(t[0] - x) < t[2] + wide and abs(t[1] - y) < (t[3] + size) * 0.5), None)
                if hit is None:
                    break
                y = hit[1] - (hit[3] + size) * 0.5
            taken.append((x, y, wide, size))
            c.text(text, x, y, size, (*kit.mix(p.colour[:3], (255, 255, 255), 0.5)[:3], int(205 * (1 - k ** 2))), weight="bold", align="center", anchor="middle",
                   shadow=(0, 1, 6, (0, 0, 0, int(130 * (1 - k ** 2)))))

    def _news(self, c, cx: float) -> None:
        """A wave, a wave done with, or another quarter of the yard: under the sign, for two seconds."""
        if self.news is None:
            return
        words, under, colour, age, life = self.news
        a = min(1.0, age / 0.2, (life - age) / 0.45)
        y = 262 - (0.0 if self.view.calm else 14 * (1 - ease(age / 0.3)))
        size = 56 * self.k
        w = max(c.measure(words, size, "bold"), 160)
        c.shadow(cx - w / 2, y - 34, w, 96 if under else 60, radius=40, blur=90, color=(4, 5, 14, int(190 * a)), offset=(0, 0))
        c.text(words, cx, y, size, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        if under:
            c.text(under, cx, y + 48 * self.k, 23 * self.k, kit.alpha(colour, a), weight="semibold", align="center", anchor="middle", tracking=0.12)

    # ------------------------------------------------------------------ before the first move
    def _pill(self, c, text: str, cx: float, y: float, a: float, size: float) -> None:
        w, h = c.measure(text, size, "semibold") + 60, size + 30
        c.rect(cx - w / 2, y - h / 2, w, h, kit.alpha(GLASS, a), radius=h / 2, border=1.2, border_color=(255, 255, 255, int(34 * a)))
        c.text(text, cx, y, size, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")

    def _prompt(self, c, cx: float, H: float) -> None:
        g, a = self.game, self.ready_a
        if a < 0.02:
            return
        dev = g.input.last_device
        beat = 1.0 if self.view.calm else 0.88 + 0.12 * math.sin(self.t * 4)
        words = {"touch": "Touch a stick to start", "gamepad": "Move a stick to start"}.get(dev, "Press a key or click to start")
        self._pill(c, words, cx, H - 200, a * beat, 27)
        if dev == "touch":
            c.text("Left stick moves, right stick aims and fires", cx, H - 138, 20 * self.k, kit.alpha(kit.TEXT, a), weight="medium", align="center", anchor="middle",
                   shadow=(0, 1, 8, (0, 0, 0, int(200 * a))))
            return
        keys = ([("Left stick", "Move"), ("Right stick", "Aim and fire"), ("A", "Smart bomb")] if dev == "gamepad"
                else [("W A S D", "Move"), ("Mouse", "Aim, hold to fire"), ("Space", "Smart bomb")])
        width = [c.measure(k, 19, "semibold") + 26 + 10 + c.measure(v, 19, "medium") for k, v in keys]
        gap = 34.0
        x = cx - (sum(width) + gap * (len(keys) - 1)) / 2
        if x < 20:                                      # no room for all that
            return
        for (key, what), w in zip(keys, width, strict=True):
            kw = c.measure(key, 19, "semibold") + 26
            c.rect(x, H - 156, kw, 36, kit.alpha((26, 29, 44, 230), a), radius=9, border=1.2, border_color=(255, 255, 255, int(60 * a)))
            c.text(key, x + kw / 2, H - 138, 19, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
            c.text(what, x + kw + 10, H - 138, 19, kit.alpha(kit.TEXT, a), weight="medium", anchor="middle", shadow=(0, 1, 8, (0, 0, 0, int(200 * a))))
            x += w + gap

    # ------------------------------------------------------------------ two thumbs
    def bomb_at(self, pos) -> bool:
        x, y, r = bomb_button(self.view.ui_size)
        return math.hypot(pos[0] - x, pos[1] - y) <= r + 14

    def _thumbs(self, c) -> None:
        g, a = self.game, self.touch_a
        for side, words, colour in (("L", "Move", CYAN), ("R", "Aim", PINK)):
            st = g.sticks[side]
            if st is None:
                x, y = rests(self.view.ui_size)[side]
                c.circle(x, y, 93, (16, 18, 32, int(70 * a)), border=1.6, border_color=(255, 255, 255, int(46 * a)))
                c.text(words, x, y, 20, kit.alpha((255, 255, 255, 130), a), weight="semibold", align="center", anchor="middle")
                continue
            (x, y), (tx, ty) = st[1], st[2]
            dx, dy = tx - x, ty - y
            far = max(1.0, math.hypot(dx, dy) / (STICK - 6))
            c.circle(x, y, STICK, (16, 18, 32, int(70 * a)), border=2.4, border_color=(*colour, int(150 * a)))
            c.circle(x + dx / far, y + dy / far, KNOB, (*colour, int(190 * a)), border=2.4, border_color=(255, 255, 255, int(220 * a)))
        x, y, r = bomb_button(self.view.ui_size)
        some = g.bombs > 0
        colour = GOLD if some else kit.FAINT
        used = 0.0 if self.view.calm else pop(self.since["used"], 0.4)
        c.circle(x, y, r, (28, 26, 30, int(150 * a)), border=2.6, border_color=kit.alpha(colour, a))
        if used > 0.01:
            c.ring(x, y, r + 50 * (1 - used), 3.0, kit.alpha(GOLD, a * used))
        self.icons.draw(c, "bomb", x, y - 6, 48, kit.alpha(colour, a))
        c.text(str(g.bombs), x, y + 36, 18, kit.alpha(kit.TEXT if some else kit.FAINT, a), weight="bold", align="center", anchor="middle")

    # ------------------------------------------------------------------ before anything can be seen
    def loading(self, gfx, dt: float) -> None:
        """The first game after the window opens waits a moment for its yard: the sign's letters come on one after another."""
        self.t += dt
        self.waited += dt
        W, H = self.view.ui_size
        a = 1.0 if self.view.calm else ease((self.waited - WAIT) / 0.4)
        look = self.view.look
        c = gfx.begin_ui()
        c.gradient(0, 0, W, H, (13, 13, 26), (24, 18, 38))
        size, step = 120.0, 104.0
        for i, ch in enumerate(look.word):
            on = 1.0 if self.view.calm else ease(min((self.waited - 0.5 - i * 0.32) / 0.18, 1.0))
            x = W / 2 + (i - (len(look.word) - 1) / 2) * step
            c.text(ch, x, H * 0.46, size, kit.alpha((70, 70, 84), a), weight="bold", align="center", anchor="middle")
            if on > 0:
                c.glow(x, H * 0.46, 110, (*look.tubes[0], int(60 * on * a)))
                c.text(ch, x, H * 0.46, size, kit.alpha(kit.mix(look.tubes[0], (255, 255, 255), 0.25), a * on), weight="bold", align="center", anchor="middle", intensity=1.5)
        c.text("Switching on the yard", W / 2, H * 0.46 + 120, 28, kit.alpha(kit.DIM, a), weight="semibold", align="center", anchor="middle")
        c.end()


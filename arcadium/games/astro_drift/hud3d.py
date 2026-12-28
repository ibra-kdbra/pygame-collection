"""Astro Drift's interface in the engine window, in UI pixels (1080 tall).

Nothing lies on a tile, so nothing on the field is ever hidden: the two far corners say how you are doing (score, ships, the jump
and how likely it is to go wrong) and where you are (the place, the wave, and three dots for how long you stay there; in Zen the
time that is left). Points stand beside what you hit.

For fingers there are two buttons; a finger anywhere else steers the ship to it. This only reads the game's state; moments it
should react to arrive through ``event``.
"""

from __future__ import annotations

import math

from ...shell import kit
from . import art3d
from .game import JUMP_COOLDOWN

LIME, RED, WARM = (190, 255, 104), (255, 104, 104), (255, 250, 238)
GLASS = (12, 14, 26, 168)
MARGIN = 40.0
FIRE_R, JUMP_R = 84.0, 62.0     # how large the buttons are
POINTS, WORDS = 0.9, 1.3        # seconds points show, and words
WAIT = 0.35                     # seconds before anybody is told that it takes a moment
SHIP = ((15, 0), (-10, 10), (-5, 0), (-10, -10))


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def pop(age: float, life: float = 0.4) -> float:
    """A bump that is over after ``life`` seconds, from 1 down to 0."""
    k = max(0.0, 1.0 - age / life)
    return k * k


def buttons(ui_size) -> dict:
    """Where the buttons for fingers are: {name: (x, y, radius)}."""
    w, h = ui_size
    return {"fire": (w - 150.0, h - 180.0, FIRE_R), "jump": (w - 340.0, h - 118.0, JUMP_R)}


class Note:
    """Points or words, where they belong on the field."""

    __slots__ = ("x", "y", "text", "colour", "size", "age", "life")

    def __init__(self, x, y, text, colour, size, life):
        self.x, self.y, self.text, self.colour, self.size, self.age, self.life = x, y, text, colour, size, 0.0, life


class Hud:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.icons = host.gfx.icons
        self.t = 0.0
        self.notes: list[Note] = []
        self.shown = float(view.game.score)             # the score as it counts up
        self.since = {"ship": 9.0, "mult": 9.0, "halved": 9.0, "lost": 9.0, "ready": 9.0}          # seconds since each last changed
        self.mult = view.game.mult
        self.charged = True
        self.news: list | None = None                   # [words, a line under them, colour, seconds, how long]
        self.ready_a, self.touch_a = 0.0, 0.0
        self.waited = 0.0

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g = self.game
        if kind == "points":
            self._note(kw["x"], kw["y"], f"+{kw['points']:,}", kw["colour"], 22.0 if kw["points"] < 100 else 28.0 if kw["points"] < 200 else 36.0, POINTS)
        elif kind == "failed":
            self._note(kw["x"], kw["y"], "Jump failed", RED, 28.0, WORDS)
        elif kind == "ship":
            self.since["ship"] = 0.0
            self.news = ["Extra ship", "", LIME, 0.0, 1.8]
        elif kind in ("halved", "lost"):
            self.since[kind] = 0.0
        elif kind == "clear":
            self.news = [f"Wave {g.wave} clear", f"FLAWLESS  +{kw['bonus']:,}" if kw["bonus"] else "", LIME, 0.0, 1.8]
        elif kind == "place":                           # (it says which wave comes next as well)
            self.news = [self.view.look.name, f"WAVE {kw['wave']}", self._accent(), 0.0, 2.6]
        elif kind == "go" and g.zen:
            self.news = [self.view.look.name, "NO SAUCERS, AND AS MANY SHIPS AS YOU NEED", self._accent(), 0.0, 3.4]
        elif kind in ("go", "wave") and g.started and (self.news is None or not self.news[1].startswith("WAVE")):
            self.news = [f"Wave {g.wave}", self.view.look.name.upper() if g.wave == 1 else "", self._accent(), 0.0, 1.9]

    def _accent(self) -> tuple:
        return kit.mix(self.view.look.lane, (255, 255, 255), 0.25)

    def _note(self, x, y, text, colour, size, life) -> None:
        self.notes = [*self.notes[-11:], Note(x, y, text, colour, size, life)]

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        for k in self.since:
            self.since[k] += dt
        for n in self.notes:
            n.age += dt
        self.notes = [n for n in self.notes if n.age < n.life]
        if self.news is not None:
            self.news[3] += dt
            if self.news[3] > self.news[4]:
                self.news = None
        if g.mult > self.mult and int(g.mult * 2) > int(self.mult * 2):
            self.since["mult"] = 0.0
        self.mult = g.mult
        if g.jump_cd <= 0 and not self.charged:
            self.since["ready"] = 0.0
        self.charged = g.jump_cd <= 0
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
        self._recharge(c)
        self._notes(c)
        self._left(c, W / 2 - half)
        self._right(c, W / 2 + half)
        self._news(c, W / 2)
        if self.touch_a > 0.01:
            self._thumbs(c)
        self._prompt(c, W / 2, H)
        c.end()

    # ------------------------------------------------------------------ the corners
    def corners(self) -> list:
        """What of the window (left, top, right, bottom) the two corners take."""
        W = self.view.ui_size[0]
        half, k = min(W / 2, 960.0) - MARGIN, min(1.0, W / 860.0)
        return [(W / 2 - half - 24, 0.0, W / 2 - half + 340 * k, 214.0), (W / 2 + half - 280 * k, 0.0, W / 2 + half + 24, 152.0)]

    @staticmethod
    def _say(c, text: str, x, y, size, colour, **kw) -> None:
        """Letters with a dark edge, for a rock may pass right under them."""
        c.text(text, x, y, size, colour, shadow=(0, 1, 7, (2, 3, 10, 210)), **kw)

    def _left(self, c, x: float) -> None:
        """How you are doing: the score, the ships that are left or Zen's multiplier, and the jump."""
        g, k = self.game, self.k
        self._say(c, "SCORE", x, 46, 15, kit.DIM, weight="semibold", tracking=0.14)
        if g.best:
            self._say(c, f"BEST {g.info.fmt(max(g.best, g.score), g.mode)}", x + c.measure("SCORE", 15, "semibold", 0.14) + 24, 46, 15, kit.FAINT, weight="semibold", tracking=0.08)
        self._say(c, f"{round(self.shown):,}", x, 102, 58 * k, kit.TEXT, weight="bold")
        accent, still = self._accent(), self.view.calm
        if g.zen:
            up, down = (0.0, 0.0) if still else (pop(self.since["mult"], 0.5), pop(self.since["halved"], 0.9))
            self._say(c, f"×{g.mult:.1f}", x, 152, 36 * k * (1 + 0.3 * up), kit.mix(kit.mix(accent, (255, 255, 255), 0.6 * up), RED, down), weight="bold")
        else:
            new = 0.0 if still else pop(self.since["ship"], 0.6)
            for i in range(max(0, g.lives - int(g.alive))):         # those still to come, not the one you fly
                last = i == g.lives - int(g.alive) - 1
                self._ship(c, x + (13 + i * 36) * k, 140, k * (1 + (0.6 * new if last else 0.0)), kit.mix(kit.TEXT, LIME, new if last else 0.0))
        self._jump(c, x, 190 * k + 8 * (1 - k), accent)

    def _jump(self, c, x: float, y: float, accent) -> None:
        """How far the jump is charged, and how often one goes wrong."""
        g, k = self.game, self.k
        full = 1.0 - max(0.0, min(1.0, g.jump_cd / JUMP_COOLDOWN))
        ready = g.jump_cd <= 0
        new = 0.0 if self.view.calm else pop(self.since["ready"], 0.5)
        self._say(c, "JUMP", x, y, 15, kit.mix(accent, (255, 255, 255), new) if ready else kit.FAINT, weight="semibold", tracking=0.14)
        at, wide = x + c.measure("JUMP", 15, "semibold", 0.14) + 14, 92 * k
        c.rect(at, y - 8, wide, 5, (255, 255, 255, 40), radius=2.5)
        if full > 0.02:
            c.rect(at, y - 8, wide * full, 5, accent if ready else kit.FAINT, radius=2.5, intensity=1.0 + 0.8 * new)
        self._say(c, f"{round(g.jump_risk * 100)}% RISK", at + wide + 14, y, 15, kit.FAINT, weight="semibold", tracking=0.08)

    @property
    def wave(self) -> int:
        """The wave the corner names: once another place is reached, the one that begins there."""
        g = self.game
        ahead = g.wave_state == "gap" and self.view.here != art3d.place_of(g.wave, g.zen)
        return max(1, g.coming_wave if ahead else g.wave)

    def _right(self, c, x: float) -> None:
        """Where you are: the place, the wave and how many more there are here, or the time that is left."""
        g, k = self.game, self.k
        name = self.view.look.name.upper()
        if g.zen:
            left = max(0, math.ceil(g.zen_left))
            self._say(c, f"{name}   WAVE {self.wave}", x, 46, 15, kit.DIM, weight="semibold", tracking=0.14, align="right")
            self._say(c, f"{left // 60}:{left % 60:02d}", x, 92, 40 * k, kit.TEXT, weight="bold", align="right")
            return
        self._say(c, name, x, 46, 15, kit.DIM, weight="semibold", tracking=0.14, align="right")
        self._say(c, f"Wave {self.wave}", x, 92, 40 * k, kit.TEXT, weight="bold", align="right")
        on = (self.wave - 1) % art3d.STAY
        for i in range(art3d.STAY):
            c.circle(x - 6.5 - (art3d.STAY - 1 - i) * 22, 128, 6.5, self._accent() if i <= on else (255, 255, 255, 46))

    @staticmethod
    def _ship(c, x, y, size, colour) -> None:
        """Your ship, nose up."""
        pts = [(x + py * 0.95 * size, y - px * 0.95 * size) for px, py in SHIP]
        for a, b in zip(pts, pts[1:] + pts[:1], strict=True):
            c.line(*a, *b, 2.6 * size, colour)

    # ------------------------------------------------------------------ on the field
    def _recharge(self, c) -> None:
        """The way back to the next jump, round the ship as well: that is where one looks."""
        g = self.game
        if g.jump_cd <= 0 or not g.alive or g.jump_t > 0 or g.over:
            return
        x, y = self.view.screen(g.sx, g.sy)
        c.arc(x, y, 46, 2.4, -math.pi / 2, -math.pi / 2 + math.tau * (1 - min(1.0, g.jump_cd / JUMP_COOLDOWN)), kit.alpha(self._accent(), 0.55))

    def _notes(self, c) -> None:
        """Points, beside what they were made with; two that would cover each other are one above the other."""
        taken = []
        W, H = self.view.ui_size
        for n in reversed(self.notes):
            k = n.age / n.life
            size = n.size * (1.0 if self.view.calm else 1.0 + 0.3 * pop(n.age, 0.16))
            x, y = self.view.screen(n.x, n.y - 24 - (0 if self.view.calm else 30 * (1 - (1 - k) ** 2)))
            wide = c.measure(n.text, size, "bold") / 2
            x, y = min(max(x, wide + 12), W - wide - 12), min(max(y, size), H - size)
            for _ in range(8):
                hit = next((t for t in taken if abs(t[0] - x) < t[2] + wide and abs(t[1] - y) < (t[3] + size) * 0.5), None)
                if hit is None:
                    break
                y = hit[1] - (hit[3] + size) * 0.5 - 1.0
            taken.append((x, y, wide, size))
            a = 1 - k ** 3
            c.text(n.text, x, y, size, (*kit.mix(n.colour[:3], WARM, 0.6)[:3], int(255 * a)), weight="bold", align="center", anchor="middle", shadow=(0, 1, 6, (0, 0, 0, int(150 * a))))

    def _news(self, c, cx: float) -> None:
        """A wave done with, the next one, or another place: above the middle, for two seconds."""
        if self.news is None:
            return
        words, under, colour, age, life = self.news
        a = min(1.0, age / 0.2, (life - age) / 0.45)
        y = 250 - (0.0 if self.view.calm else 14 * (1 - ease(age / 0.3)))
        size, small = 56 * self.k, 22 * self.k
        w = max(c.measure(words, size, "bold"), c.measure(under, small, "semibold", 0.12), 160)
        c.shadow(cx - w / 2, y - 34, w, 96 if under else 60, radius=40, blur=90, color=(4, 5, 14, int(150 * a)), offset=(0, 0))
        c.text(words, cx, y, size, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        if under:
            c.text(under, cx, y + 48 * self.k, small, kit.alpha(colour, a), weight="semibold", align="center", anchor="middle", tracking=0.12)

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
        self._pill(c, {"touch": "Touch to start", "mouse": "Click to start"}.get(dev, "Press any button to start" if dev == "gamepad" else "Press any key to start"), cx, H - 200, a * beat, 27)
        if dev == "touch":
            c.text("The ship flies to your finger and fires", cx, H - 138, 20 * self.k, kit.alpha(kit.TEXT, a), weight="medium", align="center", anchor="middle",
                   shadow=(0, 1, 8, (0, 0, 0, int(200 * a))))
            return
        keys = {"gamepad": [("Left stick", "Turn and thrust"), ("A", "Fire"), ("X", "Jump")],
                "mouse": [("Pointer", "Aim"), ("Left button", "Thrust and fire"), ("Right button", "Fire"), ("K", "Jump")]}.get(
                    dev, [("← →", "Turn"), ("↑", "Thrust"), ("Space", "Fire"), ("K", "Jump")])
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

    # ------------------------------------------------------------------ fingers
    def button_at(self, pos) -> str | None:
        """Which button is under a finger."""
        for name, (x, y, r) in buttons(self.view.ui_size).items():
            if math.hypot(pos[0] - x, pos[1] - y) <= r + 12:
                return name
        return None

    def _thumbs(self, c) -> None:
        g, a = self.game, self.touch_a
        held = {self.button_at(at) for at in g.fingers.values()}
        accent = self._accent()
        for name, (x, y, r) in buttons(self.view.ui_size).items():
            ready = name == "fire" or g.jump_cd <= 0
            colour = WARM if name == "fire" else accent if ready else kit.FAINT
            down = name in held
            c.circle(x, y, r, (16, 18, 32, int((150 if down else 90) * a)), border=3.2 if down else 2.2, border_color=kit.alpha(colour, a * (1.0 if down else 0.7)))
            self.icons.draw(c, "bolt" if name == "fire" else "sparkle", x, y - 6, r * 0.62, kit.alpha(colour, a))
            c.text(name.capitalize(), x, y + r * 0.58, 17, kit.alpha(kit.TEXT if ready else kit.FAINT, a), weight="semibold", align="center", anchor="middle")
            if not ready:
                c.arc(x, y, r + 7, 3.0, -math.pi / 2, -math.pi / 2 + math.tau * (1 - max(0.0, min(1.0, g.jump_cd / JUMP_COOLDOWN))), kit.alpha(accent, a * 0.8))

    # ------------------------------------------------------------------ before anything can be seen
    def loading(self, gfx, dt: float) -> None:
        """The first game after the window opens takes a moment: the rocks are being cut."""
        self.t += dt
        self.waited += dt
        W, H = self.view.ui_size
        a = 1.0 if self.view.calm else ease((self.waited - WAIT) / 0.4)
        c = gfx.begin_ui()
        c.rect(0, 0, W, H, (5, 5, 12))
        c.text(self.view.look.name, W / 2, H * 0.47, 64, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        c.text("On the way there", W / 2, H * 0.47 + 62, 26, kit.alpha(self._accent(), a), weight="semibold", align="center", anchor="middle")
        c.end()

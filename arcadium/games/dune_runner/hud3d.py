"""Dune Runner's HUD in the engine window, in the launcher's style and in UI pixels (1080 tall).

Top left, a card with the speed and the time of day: a sun (or moon) travelling its arc, and how long until
night (or dawn). Top centre, the distance and the best. Under the card, the secret words that are on. Over each
drone, chevrons that say what to do with it. The game's dust and floating numbers are placed by the view's
``project``, so they land on the run as in the classic window. The HUD only reads the game's state.
"""

from __future__ import annotations

import math

from ...shell import kit
from .art3d import look_at, moon_u, sun_u
from .game import CHEAT_INFO, DAY_LENGTH, KMH, ZONE_Y

MARGIN = 48.0
CARD_W, CARD_H = 400.0, 150.0
AMBER, TEAL, RED = (255, 176, 92), (60, 226, 214), (255, 80, 90)


def _rgb(c) -> tuple:
    return tuple(int(v) for v in c[:3])


def _clock(seconds: float) -> str:
    s = max(0, int(math.ceil(seconds)))
    return f"{s // 60}:{s % 60:02d}"


def chevron(c, cx: float, cy: float, size: float, up: bool, colour, width: float = 4.0) -> None:
    """An arrowhead pointing up or down."""
    d = size * 0.3 * (1 if up else -1)
    c.line(cx - size * 0.5, cy + d, cx, cy - d, width, colour)
    c.line(cx, cy - d, cx + size * 0.5, cy + d, width, colour)


def control_hints(device: str) -> tuple[list, str]:
    """The keys (or moves) to show for the device in use, and the line that invites the start."""
    if device == "gamepad":
        return [("A", "Jump"), ("Down", "Duck")], "Press A to run"
    if device in ("touch", "mouse"):
        return [("Tap above", "Jump"), ("Hold below", "Duck")], "Tap to run"
    return [("Space", "Jump"), ("Down", "Duck")], "Press Space to run"


NIGHTFALL = 0.665               # the sky's phase where the classic window calls it night (its ``night`` > 0.5)


def time_of_day(phase: float) -> tuple[str, str, float]:
    """The name of the time of day, what comes next (night, or dawn by night) and in how many seconds
    (``phase`` is the sky's)."""
    a, b, f = look_at(phase)
    name = (a if f < 0.5 else b).name
    p = phase % 1.0
    if p >= NIGHTFALL:
        return name, "DAWN", (1.0 - p) * DAY_LENGTH
    return name, "NIGHT", (NIGHTFALL - p) * DAY_LENGTH


class Hud:
    def __init__(self, view):
        self.view = view
        self.game = view.game
        self.t = 0.0
        self.start_a = 1.0

    def draw(self, gfx, dt: float) -> None:
        g, v = self.game, self.view
        self.t += dt
        self.start_a = kit.damp(self.start_a, 0.0 if g.started else 1.0, 6.0, dt)
        c = gfx.begin_ui()
        W, H = v.ui_size
        self._sky(c)
        self._effects(c)
        self._drones(c)
        self._shield(c)
        self._card(c)
        self._codes(c)
        self._score(c, W)
        self._hint(c, W)
        self._zones(c, W)
        self._start(c, W, H)
        if g.flash.alpha >= 2:
            c.rect(0, 0, W, H, (*g.flash.color, int(g.flash.alpha * 0.8)))
        c.end()

    # ------------------------------------------------------------------ in the world
    def _sky(self, c) -> None:
        """Shooting stars streak across the night sky, as in the classic window."""
        v = self.view
        for sx, sy, vx, vy, life in self.game.shooting:
            k = max(0.0, min(1.0, life / 0.7))
            a, b = v.project(sx, sy), v.project(sx - vx * 0.09, sy - vy * 0.09)
            if a and b:
                c.line(a[0], a[1], b[0], b[1], 2.4, (255, 255, 255, int(230 * k)))

    def _effects(self, c) -> None:
        """The game's dust, sparks and floating numbers, where they happen on the run."""
        from ...gfx.particles import COLOR, END, KIND, LIFE, MAX, SIZE, VX, VY, X, Y

        g, v = self.game, self.view
        scale = v.ui_size[1] / 720
        for p in g.particles.items:
            k = p[LIFE] / p[MAX]
            size = (p[END] + (p[SIZE] - p[END]) * k) * scale
            pos = v.project(p[X], p[Y])
            if size < 0.8 or pos is None:
                continue
            col = p[COLOR]
            if p[KIND] == "spark":
                ln = math.hypot(p[VX], p[VY]) or 1.0
                tail = (min(1.0, ln / 300) * 14 * k + 2) * scale
                c.line(pos[0], pos[1], pos[0] - p[VX] / ln * tail, pos[1] - p[VY] / ln * tail, max(1.5, size),
                       (*col[:3], int(255 * k)))
            else:
                c.circle(pos[0], pos[1], size, (*col[:3], int(230 * min(1.0, k * 1.6))))
        for x, y, txt, col, size, life, max_life, _ in g.floaters.items:
            k = life / max_life
            pos = v.project(x, y)
            if pos is None:
                continue
            a = int(255 * min(1.0, k * 2.5))
            c.text(txt, pos[0], pos[1], size * 1.6, (*col[:3], a), weight="bold", align="center", anchor="middle",
                   shadow=(0, 3, 10, (0, 0, 0, int(a * 0.5))))

    def _drones(self, c) -> None:
        """Two chevrons over each drone: up for the amber skimmer (jump it), down for the blue drone (duck)."""
        g, v = self.game, self.view
        if g.dead:
            return
        for o in g.obstacles:
            if not o.flyer:
                continue
            low = o.kind == "drone_low"
            bob = math.sin(o.phase) * 4
            pos = v.project(o.x + o.w / 2, o.y + bob - 20)
            if pos is None:
                continue
            colour = AMBER if low else TEAL
            for k in (0, 1):
                chevron(c, pos[0], pos[1] + (-k if low else k) * 16, 26, low, colour)

    def _shield(self, c) -> None:
        """Immortal: a ring round the fox."""
        g = self.game
        if g.shield <= 0.02:
            return
        pos = self.view.project(250, g.fy - 32)
        if pos is None:
            return
        r = (58 + 3 * math.sin(self.t * 6)) * self.view.ui_size[1] / 720
        c.glow(pos[0], pos[1], r * 1.4, (60, 226, 214, int(70 * g.shield)))
        c.circle(pos[0], pos[1], r, (0, 0, 0, 0), border=3.0, border_color=(60, 226, 214, int(190 * g.shield)))

    # ------------------------------------------------------------------ the HUD
    def _card(self, c) -> None:
        """Top left: the speed, and the time of day as a body travelling its arc towards night (or dawn)."""
        g = self.game
        x, y = MARGIN, 40.0
        kit.glass(c, x, y, CARD_W, CARD_H)
        kmh = f"{g.speed * KMH:.0f}"
        c.text(kmh, x + 28, y + 64, 54, kit.TEXT, weight="bold")
        c.text("KM/H", x + 28 + c.measure(kmh, 54, "bold") + 12, y + 64, 18, kit.DIM, weight="semibold",
               tracking=0.12)
        frac = max(0.0, min(1.0, (g.speed - 150.0) / 990.0))
        bx, bw = x + CARD_W - 178, 150.0
        c.rect(bx, y + 42, bw, 8, (255, 255, 255, 40), radius=4)
        c.rect(bx, y + 42, max(8.0, bw * frac), 8, kit.mix(AMBER, RED, frac), radius=4)
        name, nxt, left = time_of_day(g.sky_phase)
        night = g.night > 0.5
        c.text(name.upper(), x + 28, y + 106, 17, (170, 190, 255) if night else AMBER, weight="semibold",
               tracking=0.12)
        when = "NOW" if left < 0.5 else f"IN {_clock(left)}"
        c.text(f"{nxt} {when}", x + CARD_W - 28, y + 106, 15, kit.DIM, weight="semibold", align="right",
               tracking=0.08)
        x0, x1, base = x + 32, x + CARD_W - 32, y + 136
        for i in range(41):
            u = i / 40
            c.circle(x0 + (x1 - x0) * u, base - math.sin(u * math.pi) * 14, 1.5, (255, 255, 255, 70))
        su, mu = sun_u(g.sky_phase), moon_u(g.sky_phase)
        u, colour = (su, AMBER) if 0.0 <= su <= 1.0 else (mu, (220, 228, 255))
        u = max(0.0, min(1.0, u))
        c.circle(x0 + (x1 - x0) * u, base - math.sin(u * math.pi) * 14, 7, colour)

    def _codes(self, c) -> None:
        """The secret words that are on, under the card; a note when the run won't be saved."""
        g = self.game
        x, y = MARGIN, 40.0 + CARD_H + 16
        on = [k for k, active in g.cheats.items() if active and k != "nightfall"]
        if g.cheats["nightfall"]:
            on.append("nightfall")
        for k in on:
            label, colour, _icon, _blurb = CHEAT_INFO[k]
            x += kit.chip(c, x, y, label.upper(), _rgb(colour), size=17) + 10
        if g.cheated and not g.dead:
            c.text("Score won't be saved", MARGIN, y + (58 if on else 20), 19, AMBER, weight="semibold")

    def _score(self, c, W: float) -> None:
        g = self.game
        c.text("DISTANCE", W / 2, 66, 19, kit.DIM, weight="semibold", align="center", tracking=0.14)
        c.text(f"{g.score:,}", W / 2, 144, 80, kit.TEXT, weight="bold", align="center",
               shadow=(0, 6, 18, (0, 0, 0, 140)))
        if g.best:
            c.text(f"Best  {g.best:,}", W / 2, 182, 19, kit.DIM, align="center")

    def _hint(self, c, W: float) -> None:
        """What to do with a drone or sinkhole, the first few times one comes."""
        g = self.game
        if g.hint_left <= 0 or g.dead:
            return
        a = max(0.0, min(1.0, g.hint_left))
        tw = c.measure(g.hint_msg, 24, "semibold") + 56
        c.rect(W / 2 - tw / 2, 214, tw, 52, (22, 24, 33, int(200 * a)), radius=26, border=1.2,
               border_color=(255, 255, 255, int(40 * a)))
        c.text(g.hint_msg, W / 2, 240, 24, (*kit.TEXT, int(255 * a)), weight="semibold", align="center",
               anchor="middle")

    def _zones(self, c, W: float) -> None:
        """Mouse and touch: the line between jumping (tap above) and ducking (hold below), while it matters."""
        g = self.game
        if g.input.last_device not in ("mouse", "touch") or g.hint_t >= (60 if not g.started else 10):
            return
        y = ZONE_Y / 720 * self.view.ui_size[1]
        for x in range(0, int(W), 42):
            c.line(x, y, x + 18, y, 2.0, (255, 255, 255, 70))

    def _start(self, c, W: float, H: float) -> None:
        """Before the run: how to play, for the device in use."""
        g = self.game
        a = self.start_a
        if a < 0.02:
            return
        hints, prompt = control_hints(g.input.last_device)
        widths = [max(c.measure(k, 16, "semibold") + 18, 30) + 36 + c.measure(label, 18) for k, label in hints]
        total = sum(widths)
        y = H - 150
        kit.glass(c, W / 2 - total / 2 - 28, y - 28, total + 56, 64, fill=(22, 24, 33, int(178 * a)),
                  border=(255, 255, 255, int(30 * a)), shadow=0.5 * a)
        kx = W / 2 - total / 2
        if a > 0.6:
            for (k, label), kw in zip(hints, widths, strict=True):
                kit.keycap(c, kx, y - 14, k, label)
                kx += kw
        breathe = 0.72 + 0.28 * (0.5 + 0.5 * math.sin(self.t * 3.2))
        tw = c.measure(prompt, 26, "bold") + 56
        c.rect(W / 2 - tw / 2, H - 260, tw, 52, (22, 24, 33, int(200 * a)), radius=26, border=1.2,
               border_color=(255, 255, 255, int(160 * a * breathe)))
        c.text(prompt, W / 2, H - 234, 26, (*kit.TEXT, int(255 * a * breathe)), weight="bold", align="center",
               anchor="middle")

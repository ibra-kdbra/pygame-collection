"""Dune Runner's HUD in the engine window, in the launcher's style and in UI pixels (1080 tall).

Everything here moves:

- **The distance** pops at every hundred and turns gold once it passes the best.
- **The speed** eases up and down, and the bar fills.
- **The time of day:** a sun or moon travels the card's arc. As dawn, midday, dusk and night arrive, their name
  slides in below the distance, with the day's number at dawn.
- **Secret words:** turning one on or off brings a banner, and its chip slides in under the card.
- **Hints:** the first-run hints show the key to press on the device in use.
- **The run:** chevrons bob over the drones, and taps ripple where they land.
- **Start and end:** the start panel fades as the run begins, and the end title settles over the crash before
  the results.

The HUD only reads the game's state; moments it should react to arrive through ``event``. The game's dust and
floating numbers are placed by the view's ``project``, so they land on the run as in the classic window.
"""

from __future__ import annotations

import math

from ...shell import kit
from .art3d import look_at, moon_u, sun_u
from .game import CHEAT_INFO, DAY_LENGTH, END_TITLES, KMH, ZONE_Y

MARGIN = 48.0
CARD_W, CARD_H = 400.0, 150.0
AMBER, TEAL, RED, GOLD = (255, 176, 92), (60, 226, 214), (255, 80, 90), (255, 206, 92)
MOON = (190, 205, 255)
NIGHT_STARTS, DAWN_STARTS = 0.625, 0.875   # where the time of day's name turns to Night and to Dawn
BANNER_TIME = 2.8
TIME_LINES = {"Dawn": "Day {day}", "Midday": "The sun at its height", "Dusk": "The light turns gold",
              "Night": "The crickets are out"}


def _rgb(c) -> tuple:
    return tuple(int(v) for v in c[:3])


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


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
        return [("A", "Jump"), ("Down", "Duck"), ("Start", "Pause")], "Press A to run"
    if device == "touch":
        return [("Tap above", "Jump"), ("Hold below", "Duck")], "Tap to run"
    if device == "mouse":
        return [("Click above", "Jump"), ("Hold below", "Duck"), ("Esc", "Pause")], "Click to run"
    return [("Space", "Jump"), ("↓", "Duck"), ("Esc", "Pause")], "Press Space to run"


def hint_key(kind: str, device: str) -> str:
    """The key (or move) a first-run hint is about, for the device in use."""
    keys = {"drone_mid": {"gamepad": "Down", "touch": "Hold below", "mouse": "Hold below"},
            "drone_low": {"gamepad": "A", "touch": "Tap above", "mouse": "Click above"},
            "pit": {"gamepad": "Hold A", "touch": "Hold above", "mouse": "Hold above"}}
    default = {"drone_mid": "↓", "drone_low": "Space", "pit": "Hold Space"}
    return keys.get(kind, {}).get(device, default.get(kind, ""))


def time_of_day(phase: float) -> tuple[str, str, float]:
    """The name of the time of day, what comes next (night, or dawn by night) and in how many seconds
    (``phase`` is the sky's)."""
    a, b, f = look_at(phase)
    name = (a if f < 0.5 else b).name
    p = phase % 1.0
    if NIGHT_STARTS <= p < DAWN_STARTS:
        return name, "DAWN", (DAWN_STARTS - p) * DAY_LENGTH
    return name, "NIGHT", ((NIGHT_STARTS - p) % 1.0) * DAY_LENGTH


class Hud:
    def __init__(self, view):
        self.view = view
        self.game = view.game
        self.t = 0.0
        self.start_a = 1.0
        self.score_pop = kit.Spring(0.0, 300.0)
        self.speed = kit.Spring(self.game.speed, 120.0)
        self.mile_age = 9.0                    # seconds since the last hundred
        self.best_at_start = self.game.best
        self.beat_best = False
        self.best_age = 9.0
        self.banner = None                     # [title, line, colour, age, kind]: a time of day, or a secret word
        self.time_name = time_of_day(self.game.sky_phase)[0]
        self.chips: dict = {}                  # secret word -> seconds since it came on
        self.ripples: list = []                # [x, y, colour, age]: where a tap or click landed
        self.last_press = None
        self.end_age = 0.0

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        if kind == "milestone":
            self.score_pop.velocity += 3.0
            self.mile_age = 0.0
        elif kind == "code":
            label, colour, _icon, blurb = CHEAT_INFO[kw["name"]]
            on = kw.get("on", True)
            title = label if kw["name"] == "nightfall" else f"{label} {'on' if on else 'off'}"
            line = blurb if on or kw["name"] == "nightfall" else "Back to normal"
            self.banner = [title, line, _rgb(colour), 0.0, "code"]
        elif kind == "crash":
            self.end_age = 0.0

    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        self.start_a += ((0.0 if g.started else 1.0) - self.start_a) * min(1.0, dt * 6)
        self.score_pop.update(dt)
        self.speed.target = g.speed
        self.speed.update(dt)
        self.mile_age += dt
        self.best_age += dt
        self.end_age = self.end_age + dt if g.dead else 0.0
        if (not self.beat_best and g.started and not g.dead and self.best_at_start
                and g.score > self.best_at_start):
            self.beat_best = True
            self.best_age = 0.0
            self.score_pop.velocity += 4.0
        name = time_of_day(g.sky_phase)[0]
        if name != self.time_name:
            self.time_name = name
            word = self.banner is not None and self.banner[4] == "code"     # a secret word's banner holds its
            if g.started and not g.dead and not word:                        # place (Nightfall swings the sky)
                colour = MOON if name == "Night" else AMBER
                self.banner = [name, TIME_LINES[name].format(day=g.day), colour, 0.0, "time"]
        if self.banner is not None:
            self.banner[3] += dt
            if self.banner[3] > BANNER_TIME:
                self.banner = None
        for k, on in g.cheats.items():
            if on:
                self.chips[k] = self.chips.get(k, -dt) + dt
            else:
                self.chips.pop(k, None)
        press = getattr(g, "press_start", None)
        if press != self.last_press and press is not None and self.last_press is not None:
            x, y, _t = press                               # x in UI pixels; y in the game's frame
            colour = TEAL if y >= ZONE_Y else AMBER        # below the line ducks, above it jumps
            self.ripples.append([x, y * self.view.ui_size[1] / 720, colour, 0.0])
        self.last_press = press
        for r in self.ripples:
            r[3] += dt
        self.ripples = [r for r in self.ripples if r[3] < 0.5]

    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g, v = self.game, self.view
        c = gfx.begin_ui()
        W, H = v.ui_size
        self._sky(c)
        self._effects(c)
        self._drones(c)
        self._shield(c)
        self._card(c)
        self._codes(c)
        self._score(c, W)
        self._banner(c, W)
        self._hint(c, W)
        self._zones(c, W)
        self._ripples(c)
        self._start(c, W, H)
        self._end(c, W, H)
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
        """The game's 2D sparks and floating text, where they happen on the run (the engine window turns the
        2D dust off and shows its own in 3D)."""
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
        """Two chevrons over each drone, bobbing the way to go: up over the amber skimmer (jump it), down over
        the blue drone (duck)."""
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
            beat = 0.5 + 0.5 * math.sin(self.t * 7.0 + o.phase)
            shift = (-1 if low else 1) * 6 * beat
            for k in (0, 1):
                a = int(255 * (0.55 + 0.45 * (beat if k == 0 else 1 - beat)))
                chevron(c, pos[0], pos[1] + (-k if low else k) * 16 + shift, 26, low, (*colour, a))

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

    def _ripples(self, c) -> None:
        """Where a tap or click landed: amber above the line (a jump), teal below (a duck)."""
        for x, y, colour, age in self.ripples:
            k = age / 0.5
            c.circle(x, y, 18 + 50 * _ease(k), (0, 0, 0, 0), border=3.0,
                     border_color=(*colour, int(200 * (1 - k))))

    # ------------------------------------------------------------------ the HUD
    def _card(self, c) -> None:
        """Top left: the speed, and the time of day as a body travelling its arc towards night (or dawn)."""
        g = self.game
        x, y = MARGIN, 40.0
        kit.glass(c, x, y, CARD_W, CARD_H)
        speed = max(0.0, self.speed.value)
        kmh = f"{speed * KMH:.0f}"
        c.text(kmh, x + 28, y + 64, 54, kit.TEXT, weight="bold")
        c.text("KM/H", x + 28 + c.measure(kmh, 54, "bold") + 12, y + 64, 18, kit.DIM, weight="semibold",
               tracking=0.12)
        frac = max(0.0, min(1.0, (speed - 150.0) / 990.0))
        bx, bw = x + CARD_W - 178, 150.0
        c.rect(bx, y + 42, bw, 8, (255, 255, 255, 40), radius=4)
        hot = kit.mix(AMBER, RED, frac)
        if g.cheats.get("turbo"):
            hot = kit.mix(hot, (255, 255, 255), 0.35 * (0.5 + 0.5 * math.sin(self.t * 10)))
        c.rect(bx, y + 42, max(8.0, bw * frac), 8, hot, radius=4)
        name, nxt, left = time_of_day(g.sky_phase)
        night = g.night > 0.5
        c.text(name.upper(), x + 28, y + 106, 17, MOON if night else AMBER, weight="semibold", tracking=0.12)
        when = "NOW" if left < 0.5 else f"IN {_clock(left)}"
        soon = left < 5.0 and g.started and not g.dead
        a = 0.6 + 0.4 * (0.5 + 0.5 * math.sin(self.t * 8)) if soon else 1.0
        c.text(f"DAY {g.day}  ·  {nxt} {when}", x + CARD_W - 28, y + 106, 15,
               (*(kit.TEXT if soon else kit.DIM), int(255 * a)), weight="semibold", align="right", tracking=0.08)
        x0, x1, base = x + 32, x + CARD_W - 32, y + 136
        for i in range(41):
            u = i / 40
            c.circle(x0 + (x1 - x0) * u, base - math.sin(u * math.pi) * 14, 1.5, (255, 255, 255, 70))
        su, mu = sun_u(g.sky_phase), moon_u(g.sky_phase)
        u, colour = (su, AMBER) if 0.0 <= su <= 1.0 else (mu, (220, 228, 255))
        u = max(0.0, min(1.0, u))
        bx, by = x0 + (x1 - x0) * u, base - math.sin(u * math.pi) * 14
        c.glow(bx, by, 18, (*colour, 90))
        c.circle(bx, by, 7, colour)

    def _codes(self, c) -> None:
        """The secret words that are on, sliding in under the card; a note when the run won't be saved."""
        g = self.game
        x, y = MARGIN, 40.0 + CARD_H + 16
        order = [k for k in self.chips if k != "nightfall"] + (["nightfall"] if "nightfall" in self.chips else [])
        for k in order:
            label, colour, _icon, _blurb = CHEAT_INFO[k]
            age = self.chips[k]
            k_in = _ease(age / 0.3)
            w = kit.chip(c, x - 30 * (1 - k_in), y, label.upper(), _rgb(colour), size=17)
            x += (w + 10) * k_in
        if g.cheated and not g.dead:
            c.text("Score won't be saved", MARGIN, y + (58 if order else 20), 19, AMBER, weight="semibold")

    def _score(self, c, W: float) -> None:
        """Top centre: the distance, popping at every hundred and gold once past the best."""
        g = self.game
        pop = max(0.0, self.score_pop.value)
        c.text("DISTANCE", W / 2, 66, 19, kit.DIM, weight="semibold", align="center", tracking=0.14)
        col = kit.TEXT
        if self.mile_age < 0.6:
            col = kit.mix(AMBER, kit.TEXT, self.mile_age / 0.6)
        if self.beat_best:
            col = kit.mix(col, GOLD, 0.65)
        c.text(f"{g.score:,}", W / 2, 144, 80 * (1 + 0.06 * pop), col, weight="bold", align="center",
               shadow=(0, 6, 18, (0, 0, 0, 140)))
        if self.beat_best:
            k = _ease(self.best_age / 0.3)
            c.text("NEW BEST", W / 2, 182 - 8 * (1 - k), 19, (*GOLD, int(255 * k)), weight="bold", align="center",
                   tracking=0.16)
        elif self.best_at_start:
            c.text(f"Best  {self.best_at_start:,}", W / 2, 182, 19, kit.DIM, align="center")

    def _banner_alpha(self) -> float:
        if self.banner is None:
            return 0.0
        age = self.banner[3]
        a = min(1.0, age / 0.25) * min(1.0, (BANNER_TIME - age) / 0.5)
        if self.game.dead:
            a *= 1 - _ease(self.end_age / 0.25)                # it makes way for the end title
        return max(0.0, a)

    def _banner(self, c, W: float) -> None:
        """A new time of day (its name large, and a line), or a secret word turned on or off."""
        a = self._banner_alpha()
        if a <= 0.01:
            return
        title, line, colour, age, _kind = self.banner
        drop = -24 * (1 - _ease(age / 0.35))
        tw = max(c.measure(title, 52, "bold"), c.measure(line, 22, "semibold"), 260) + 110
        y = 216 + drop
        kit.glass(c, W / 2 - tw / 2, y, tw, 132, fill=(22, 24, 33, int(168 * a)), border=(255, 255, 255, int(30 * a)),
                  shadow=0.6 * a)
        c.text(title, W / 2, y + 66, 52, (*kit.TEXT, int(255 * a)), weight="bold", align="center")
        c.rect(W / 2 - 36, y + 82, 72, 4, (*colour, int(255 * a)), radius=2)
        c.text(line, W / 2, y + 114, 22, (*kit.DIM, int(255 * a)), weight="semibold", align="center")

    def _hint(self, c, W: float) -> None:
        """What to do with a drone or sinkhole the first few times one comes, with the key to press; it slides
        down out of the way of a banner."""
        g = self.game
        if g.hint_left <= 0 or g.dead:
            return
        a = max(0.0, min(1.0, g.hint_left)) * min(1.0, (3.2 - g.hint_left) / 0.2 + 0.0001)
        key = hint_key(g.hint_kind, g.input.last_device)
        text = g.hint_msg.split(" (")[0] if key else g.hint_msg     # the keycap says which key
        kw = max(c.measure(key, 18, "semibold") + 20, 34) if key else 0.0
        tw = c.measure(text, 24, "semibold") + 56 + (kw + 16 if key else 0)
        y = 214 + 150 * self._banner_alpha() - 12 * (1 - _ease((3.2 - g.hint_left) / 0.3))
        x = W / 2 - tw / 2
        c.rect(x, y, tw, 52, (22, 24, 33, int(200 * a)), radius=26, border=1.2,
               border_color=(255, 255, 255, int(40 * a)))
        if key:
            c.rect(x + 14, y + 10, kw, 32, (255, 255, 255, int(36 * a)), radius=8, border=1,
                   border_color=(255, 255, 255, int(60 * a)))
            c.text(key, x + 14 + kw / 2, y + 26, 18, (*kit.TEXT, int(255 * a)), weight="semibold", align="center",
                   anchor="middle")
            x += kw + 16
        c.text(text, x + 28, y + 26, 24, (*kit.TEXT, int(255 * a)), weight="semibold", anchor="middle")

    def _zones(self, c, W: float) -> None:
        """Mouse and touch: the line between jumping (above) and ducking (below), labelled, while it matters."""
        g = self.game
        limit = 60 if not g.started else 10
        if g.input.last_device not in ("mouse", "touch") or g.hint_t >= limit:
            return
        a = min(1.0, (limit - g.hint_t) / 2.0)
        y = ZONE_Y / 720 * self.view.ui_size[1]
        for x in range(0, int(W), 42):
            c.line(x, y, x + 18, y, 2.0, (255, 255, 255, int(70 * a)))
        verb = "TAP" if g.input.last_device == "touch" else "CLICK"
        c.text(f"{verb} ABOVE  ·  JUMP", W - MARGIN, y - 16, 17, (*AMBER, int(220 * a)), weight="semibold",
               align="right", tracking=0.1)
        c.text("HOLD BELOW  ·  DUCK", W - MARGIN, y + 34, 17, (*TEAL, int(220 * a)), weight="semibold",
               align="right", tracking=0.1)

    def _start(self, c, W: float, H: float) -> None:
        """Before the run: the time of day it starts in, what to do, and how, for the device in use."""
        g = self.game
        a = self.start_a
        if a < 0.02:
            return
        hints, prompt = control_hints(g.input.last_device)
        goal = "Jump the rocks and cacti, duck the blue drones, run into the night."
        widths = [max(c.measure(k, 16, "semibold") + 18, 30) + 36 + c.measure(label, 18) for k, label in hints]
        w, h = max(700.0, c.measure(goal, 21) + 96, sum(widths) + 96), 222.0
        x, y = W / 2 - w / 2, 250.0 - 20 * (1 - a)
        kit.glass(c, x, y, w, h, fill=(22, 24, 33, int(178 * a)), border=(255, 255, 255, int(30 * a)), shadow=0.6 * a)
        head = "DUNE RUNNER" + ("  ·  DAILY CHALLENGE" if getattr(g, "daily", None) is not None else "")
        c.text(head, W / 2, y + 46, 18, (*AMBER, int(255 * a)), weight="semibold", align="center", tracking=0.16)
        name = time_of_day(g.sky_phase)[0]
        c.text(f"{name}  ·  Day {g.day}", W / 2, y + 98, 42, (*kit.TEXT, int(255 * a)), weight="bold",
               align="center")
        c.text(goal, W / 2, y + 138, 21, (*kit.DIM, int(255 * a)), align="center")
        kx = W / 2 - sum(widths) / 2
        if a > 0.6:
            for (k, label), kw in zip(hints, widths, strict=True):
                kit.keycap(c, kx, y + 166, k, label)
                kx += kw
        breathe = 0.72 + 0.28 * (0.5 + 0.5 * math.sin(self.t * 3.2))
        tw = c.measure(prompt, 26, "bold") + 56
        py = y + h + 50
        c.rect(W / 2 - tw / 2, py - 26, tw, 52, (22, 24, 33, int(200 * a)), radius=26, border=1.2,
               border_color=(255, 255, 255, int(160 * a * breathe)))
        c.text(prompt, W / 2, py, 26, (*kit.TEXT, int(255 * a * breathe)), weight="bold", align="center",
               anchor="middle")

    def _end(self, c, W: float, H: float) -> None:
        """The crash: its title settles into place over the scene, with when and how far, before the results."""
        g = self.game
        if not g.dead:
            return
        k = _ease((self.end_age - 0.3) / 0.35)
        if k <= 0:
            return
        title = END_TITLES.get(g.crash_kind, "Wiped out")
        size = 104 * (1.25 - 0.25 * k)
        colour = (240, 196, 120) if g.pit_death else RED
        c.text(title, W / 2, H / 2 - 120, size, (*colour, int(255 * k)), weight="bold", align="center",
               shadow=(0, 8, 30, (0, 0, 0, int(170 * k))))
        sub = f"{time_of_day(g.sky_phase)[0]}  ·  Day {g.day}  ·  {g.score:,}"
        c.text(sub, W / 2, H / 2 - 66, 26, (*kit.DIM, int(255 * _ease((self.end_age - 0.5) / 0.3))),
               align="center")

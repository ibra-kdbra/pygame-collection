"""Flutter's interface in the engine window, in UI pixels (1080 tall).

While flying all of it lies on the beam overhead, so nothing covers the way ahead: the score and the gates on the left, the hour
on the right, the wind between them. Only a few words beside the moth, and the mark at the furthest gate so far, are anywhere
else. After the end a panel draws the flight itself: its line through the gates, over the skies it passed.
"""

from __future__ import annotations

import math

from ...engine.canvas import Strokes
from ...shell import kit
from ...shell.brand import FONT
from . import art3d
from .game import GATE_POINTS, GROUND_Y, NEAR_POINTS

WHITE, GOLD, COOL = (255, 252, 244), (255, 214, 130), (176, 222, 255)
MARGIN, ROW = 48.0, 66.0
STRIP = 118.0                                       # how high the flight is drawn, in the panel at the end
GAP = 34.0                                          # between two numbers there
LOW = 104.0                                         # the foot of the picture under that panel: its buttons
WORD = 0.9                                          # seconds a word beside the moth stays


def shade(a: float = 1.0) -> tuple:
    """The shadow under words that lie on the picture, as strong as the words are."""
    return 0, 2, 10, (0, 0, 0, int(190 * a * a))


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def invitation(device: str) -> tuple[str, list]:
    """How the device in use starts, and its keys."""
    if device == "gamepad":
        return "Press A to start", [("A", "Beat the wings"), ("Start", "Pause")]
    if device == "touch":
        return "Tap to start", []
    if device == "mouse":
        return "Click to start", [("Click", "Beat the wings"), ("Esc", "Pause")]
    return "Press Space to start", [("Space", "Beat the wings"), ("Esc", "Pause")]


def ending(game, best) -> tuple[str, str]:
    """What the end is called, and what would have helped."""
    score, wind = game.score, game.wind_level > 0.5
    if best is not None and score > best:
        title = "New best"
    elif best is not None and best >= 100 and best - score <= 20:
        title = "So close"
    else:
        title = "Into the water" if game.cause == "water" else "Into the stone"
    if wind and game.wind_dir < 0 and game.cause == "top":
        tip = "The updraft carried you up. Beat less often while it blows."
    elif wind and game.wind_dir > 0 and game.cause != "top":
        tip = "The downdraft pressed you down. Beat more often while it blows."
    elif game.cause == "water":
        tip = "The water ends a flight too. Beat sooner."
    elif game.hit is not None and game.hit.amp:
        tip = "A gate with arrows keeps moving. Fly to where its gap will be."
    elif game.cause == "top":
        tip = "Too high. Let yourself sink before you reach the gap."
    else:
        tip = "Too low. One more beat before the gap."
    return title, tip


class Hud:
    def __init__(self, view, icons):
        self.view, self.game, self.icons = view, view.game, icons
        self.best_at_start = self.game.best
        self.beat_best, self.end_age = False, 0.0
        self.title, self.tip = "", ""
        self.way = None, None                                   # the flight as it is drawn at the end, and where it was laid down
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
        elif kind == "hit":
            self.title, self.tip = ending(self.game, self.best_at_start)

    def update(self, dt: float) -> None:
        g = self.game
        self.start_a += ((0.0 if g.started else 1.0) - self.start_a) * min(1.0, dt * 8)
        self.pop *= math.exp(-dt * 7)
        self.hour_age += dt
        self.end_age = self.end_age + dt if g.landed else 0.0       # it may finish its fall first
        if not self.beat_best and g.score > (self.best_at_start or 0) > 0:
            self.beat_best, self.pop = True, 1.6
        blowing = g.wind_state != "calm" and not g.dead
        self.wind_a += (float(blowing) - self.wind_a) * min(1.0, dt * 9)
        if blowing:
            self.wind = ("Updraft" if g.wind_dir < 0 else "Downdraft") + ("" if g.wind_state == "gust" else " soon"), g.wind_dir < 0
        for w in self.words:
            w[3] += dt

    # ------------------------------------------------------------------ where things are
    @property
    def narrow(self) -> bool:
        return self.view.ui_size[0] < 1000

    @property
    def _pointed(self) -> bool:
        return self.game.input.last_device in ("touch", "mouse")

    def panel(self) -> tuple[float, float, float, float]:
        """The panel after the end: x, y, width and height."""
        W, H = self.view.ui_size
        w, h = min(1180.0, W - 2 * MARGIN), 512.0 if self.narrow else 364.0
        return W / 2 - w / 2, H - LOW - h, w, h

    def buttons(self) -> dict:
        """What can be clicked or tapped under that panel: x, y, width and height."""
        W, H = self.view.ui_size
        return {"again": (W / 2 - 222, H - LOW + 22, 236, 58), "results": (W / 2 + 32, H - LOW + 22, 190, 58)}

    def pause_at(self) -> tuple[float, float, float]:
        """The pause button a touch screen gets: its middle and radius."""
        return self.view.ui_size[0] - MARGIN - 32, ROW, 32.0

    def at(self, pos):
        """What of the interface is there: ``pause``, ``again``, ``results`` or None."""
        g = self.game
        if g.dead:
            if not self._pointed or self.end_age < 0.5:
                return None
            return next((k for k, (x, y, w, h) in self.buttons().items() if x <= pos[0] <= x + w and y <= pos[1] <= y + h), None)
        if g.input.last_device == "touch" and math.dist(pos, self.pause_at()[:2]) <= self.pause_at()[2] + 12:
            return "pause"
        return None

    # ------------------------------------------------------------------ frame
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g, still = self.game, self.game.reduced_motion
        c = gfx.begin_ui(FONT)
        W, H = gfx.ui_size
        narrow = self.narrow
        away = 1.0 - _ease(self.end_age / 0.35)                 # the beam makes way for the end
        c.gradient(0, 0, W, 130, (8, 10, 18, int(165 * away)), (8, 10, 18, 0))
        self._furthest(c, W)
        if away > 0.02:
            self._score(c, narrow, away * (1 - self.start_a))
            self._mode(c, narrow, away * self.start_a)
            self._hour(c, W, narrow, away)
        if g.input.last_device == "touch" and not g.dead:
            x, y, r = self.pause_at()
            c.circle(x, y, r, (0, 0, 0, 110), border=1.2, border_color=(255, 255, 255, 60))
            self.icons.draw(c, "pause", x, y, r * 0.95, kit.TEXT)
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
            start, keys = invitation(g.input.last_device)
            a = self.start_a
            c.gradient(0, 0.62 * H, W, 0.38 * H, (6, 8, 16, 0), (6, 8, 16, int(190 * a)))
            c.text(start, W / 2, 0.845 * H, 46, (*WHITE, int(255 * a)), weight="bold", align="center", shadow=shade(a))
            if keys:
                if a > 0.5:
                    self._keys(c, W / 2, 0.845 * H + 34, keys, 20)
            else:
                c.text("Each tap beats the wings once", W / 2, 0.845 * H + 48, 24, (*WHITE, int(225 * a)), weight="medium", align="center", shadow=shade(a))
        self._end(c, W, H)
        if g.flash.alpha >= 2:
            c.rect(0, 0, W, H, (*g.flash.color[:3], int(g.flash.alpha * 0.4)))
        c.end()

    @staticmethod
    def _keys(c, x: float, y: float, keys: list, size: float) -> None:
        cap = size * 0.9
        widths = [max(c.measure(k, cap, "semibold") + 18, cap * 1.7) + 36 + c.measure(label, size) for k, label in keys]
        x -= sum(widths) / 2 - 13
        for (k, label), w in zip(keys, widths, strict=True):
            kit.keycap(c, x, y, k, label, size=size, words=kit.TEXT)
            x += w

    def _score(self, c, narrow: bool, a: float) -> None:
        g = self.game
        if a < 0.02:
            return
        on = int(255 * a)
        size = 58 * (1 + (0.0 if g.reduced_motion else 0.10 * self.pop))
        long = c.text(str(g.score), MARGIN, ROW, size, (*(GOLD if self.beat_best else WHITE), on), weight="bold", shadow=shade(a))[2]
        best = "New best" if self.beat_best else "" if self.best_at_start is None else f"Best {g.info.fmt(self.best_at_start, g.mode)}"
        x = MARGIN + long + 20
        x += c.text(f"Gate {g.gate_count}", x, ROW, 24, (*WHITE, int(220 * a)), weight="semibold", shadow=shade(a))[2] + 18
        if best and not narrow:
            c.text(best, x, ROW, 24, (*(GOLD if self.beat_best else WHITE), int(220 * a)), weight="semibold", shadow=shade(a))

    def _mode(self, c, narrow: bool, a: float) -> None:
        """Before the start: what is about to be flown, and what there is to beat."""
        g = self.game
        if a < 0.02:
            return
        name = "Today's challenge" if g.daily is not None else g.mode or "Normal"
        long = c.text(name, MARGIN, ROW, 34 if narrow else 44, (*WHITE, int(255 * a)), weight="bold", shadow=shade(a))[2]
        facts = ["The same gates for everybody"] if g.daily is not None else []
        if self.best_at_start is not None:
            facts.append(f"Best {g.info.fmt(self.best_at_start, g.mode)}")
        if g.far:
            facts.append(f"Furthest gate {g.far}")
        if facts:
            at = (MARGIN, ROW + 40) if narrow else (MARGIN + long + 22, ROW)
            c.text("   ".join(facts[-1:] if narrow else facts), *at, 24, (*WHITE, int(220 * a)), weight="semibold", shadow=shade(a))

    def _furthest(self, c, W: float) -> None:
        """A small gold flag on the column that no flight has got past yet."""
        g = self.game
        if g.far < 3 or g.dead or g.gate_count >= g.far + 1:
            return
        ahead = [k for k in g.gates if not k.passed]
        n = g.far - g.gate_count                                # the gate after the last one that was ever passed
        if n >= len(ahead):
            return
        x, y = self.view.project(art3d.at(ahead[n].x, GROUND_Y - 34, 0.45))
        if x > W + 120:
            return
        words = "Your furthest"
        wide = c.measure(words, 20, "semibold") + 28
        c.rect(x - wide / 2, y - 17, wide, 34, (12, 13, 20, 190), radius=17, border=1.4, border_color=(*GOLD, 200))
        c.text(words, x, y + 7, 20, GOLD, weight="semibold", align="center")

    # ------------------------------------------------------------------ after the end
    def _end(self, c, W: float, H: float) -> None:
        g = self.game
        a = _ease((self.end_age - 0.2) / 0.35) if g.dead else 0.0
        if a <= 0:
            return
        still, on = g.reduced_motion, int(255 * a)
        x, y, w, h = self.panel()
        y += 0.0 if still else 40 * (1 - a)
        c.gradient(0, H - 600, W, 600, (0, 0, 0, 0), (0, 0, 0, int(170 * a)))
        kit.glass(c, x, y, w, h, fill=(12, 13, 20, int(222 * a)), border=(255, 255, 255, int(34 * a)), shadow=a)
        run = 1.0 if still else _ease((self.end_age - 0.55) / 1.1)      # the score counts up as the flight is drawn
        px, right = x + 40, x + w - 40
        c.text(f"{round(g.score * run)}", px, y + 104, 96, (*WHITE, on), weight="bold")
        c.text("points", px + 3, y + 134, 20, (*kit.DIM, on))
        tx = px + max(c.measure(f"{g.score}", 96, "bold"), 100) + 36
        facts = self.facts(c)
        if self.narrow:                                                 # the numbers get a row of their own
            fx, fy, limit = px, y + 234, right
        else:
            fx, fy = right - sum(f[3] for f in facts) - GAP * (len(facts) - 1), y + 74
            limit = fx - GAP
        for n, label, dot, fw in facts:
            c.text(f"{n}", fx, fy, 36, (*WHITE, on), weight="bold")
            c.text(label, fx, fy + 30, 19, (*kit.DIM, on))
            if dot:
                c.circle(fx + c.measure(f"{n}", 36, "bold") + 14, fy - 12, 4.5, (*GOLD, on))
            fx += fw + GAP
        c.text(self.title, tx, y + 74, kit.fit_text(c, self.title, limit - tx, 46, "bold", 26), (*(GOLD if self.title == "New best" else WHITE), on), weight="bold")
        for i, line in enumerate(kit.wrap(c, self.tip, limit - tx, 22, lines=3 if self.narrow else 2)):
            c.text(line, tx, y + 108 + i * 27, 22, (*WHITE, int(215 * a)))
        self._flight(c, px, y + h - 64 - STRIP, right - px, run, a)
        if self._pointed:
            for (key, r), icon in zip(self.buttons().items(), ("restart", None), strict=True):
                hover = 1.0 if self.at(g.input.mouse_pos) == key else 0.0
                kit.pill(c, self.icons, *r, "Fly again" if key == "again" else "Results", icon=icon, primary=key == "again", hover=hover)
        elif a > 0.5:
            pad = g.input.last_device == "gamepad"
            self._keys(c, W / 2, H - LOW + 30, [("A" if pad else "Space", "Fly again"), ("Start" if pad else "Enter", "Results")], 24)

    def facts(self, c) -> list[tuple]:
        """What there is to count: number, word, whether it has gold dots in the flight, width."""
        g = self.game
        out = [(g.gate_count, "Gate" if g.gate_count == 1 else "Gates", False), (g.spark_count, "Spark" if g.spark_count == 1 else "Sparks", False)]
        if g.best_chain > 2:
            out.append((g.best_chain, "In a row", False))
        out.append((g.graze_count, "Close call" if g.graze_count == 1 else "Close calls", True))
        return [(n, label, dot and n > 0, max(c.measure(f"{n}", 36, "bold") + (20 if dot else 0), c.measure(label, 19))) for n, label, dot in out]

    def _flight(self, c, x: float, y: float, w: float, run: float, a: float) -> None:
        """The flight as it was: its line through the gates over the skies it passed, a gold dot for every close call, and a flag
        at the furthest gate before this one."""
        g = self.game
        far, flown = g.far, g.path[-1][0] if g.path else 0.0
        near = 0 < far <= max(5.0, 2.5 * flown)                         # a record far away is only named: the flight fills the strip
        whole = max(flown, far + 0.5 if near else 0.0, 1.0)
        at = lambda u: x + w * u / whole  # noqa: E731
        high = lambda v: y + STRIP * max(0.0, min(1.0, v / GROUND_Y))  # noqa: E731
        c.rect(x, y, w, STRIP, (255, 255, 255, int(16 * a)), radius=8)
        if not g.path or a < 1:
            return
        if self.way[0] != (key := (x, y, w, c.scale)):                  # hundreds of lines: laid down once, then only uncovered
            self.way = key, Strokes()
            with c.record(self.way[1]):
                self._lay(c, at, high, x, y, w)
        with c.clip(x, y - 24, max(1.0, at(flown * run) - x), STRIP + 48):
            c.replay(self.way[1])
        if run > 0.98:                                                  # and here it ended
            c.circle(at(flown), high(g.path[-1][1]), 8, (*GOLD, 255), border=2.0, border_color=(20, 16, 10, 255))
        if far:
            fx = at(far) if near else x + w
            if near:
                c.rect(fx - 1.5, y - 8, 3, STRIP + 16, (*GOLD, 255), radius=1.5)
            words = f"Furthest before: gate {far}" if g.gate_count > far else f"Furthest: gate {far}"
            tw = c.measure(words, 18, "semibold")
            c.text(words, max(x + tw, min(x + w, fx + tw / 2)), y + STRIP + 32, 18, (*GOLD, 255), weight="semibold", align="right")

    def _lay(self, c, at, high, x: float, y: float, w: float) -> None:
        """Everything of the flight that does not move: the skies, the gates, the line and its gold dots."""
        g = self.game
        path = g.path[::max(1, len(g.path) // 420)] + [g.path[-1]]
        flown, k = path[-1][0], 0
        n = max(2, min(64, int((at(flown) - x) / 8)))
        for i in range(n):                                              # a stripe of sky for every little while of the day
            u0, u1 = flown * i / n, flown * (i + 1) / n
            while k < len(path) - 1 and path[k][0] < u0:
                k += 1
            hour = art3d.day(path[k][2])[0]
            c.gradient(at(u0), y, at(u1) - at(u0) + 2, STRIP, (*(int(v) for v in hour.zenith), 255), (*(int(v) for v in hour.horizon), 255))
        thick = max(1.5, min(9.0, (at(1) - x) * 0.22))
        for i, (gy, gh, _close) in enumerate([*g.stones, *([(g.hit.gy, g.hit.gh, False)] if g.hit is not None else [])]):
            gx, top, low = at(i + 1) - thick / 2, high(gy - gh / 2), high(gy + gh / 2)
            c.rect(gx, y, thick, top - y, (18, 20, 32, 200))
            c.rect(gx, low, thick, y + STRIP - low, (18, 20, 32, 200))
        for down, width, colour in ((1.5, 5.0, (0, 0, 0, 70)), (0.0, 3.0, (*WHITE, 255))):
            for (u0, v0, _), (u1, v1, _p) in zip(path, path[1:], strict=False):
                c.line(at(u0), high(v0) + down, at(u1), high(v1) + down, width, colour)
        for i, (_gy, _gh, close) in enumerate(g.stones):
            if close:
                c.circle(at(i + 1), y - 12, 4.5, (*GOLD, 255))

    @staticmethod
    def _arrow(c, x: float, y: float, up: bool, colour) -> None:
        d = -1 if up else 1
        c.line(x, y - 11 * d, x, y + 10 * d, 3.2, colour)
        for s in (-1, 1):
            c.line(x, y + 11 * d, x + 8 * s, y + 2 * d, 3.2, colour)

    def _hour(self, c, W: float, narrow: bool, a: float) -> None:
        """The day as an arc with the sun or the moon on it."""
        g, hour = self.game, self.view.hour
        night = hour.key == "night"
        end = W - MARGIN - (88 if g.input.last_device == "touch" else 0)
        x, rad = end - 34, 34
        for i in range(25):
            q = math.pi * (1 - i / 24)
            c.circle(x + math.cos(q) * rad, ROW - math.sin(q) * rad, 1.4, (*WHITE, int(130 * a)))
        p = g.phase % 1.0                           # the sun has it from dawn to dusk, the moon for the rest
        q = math.pi * (1 - ((p + 0.125) / 0.75 if p < 0.625 else (p - 0.875) / 0.75 if p > 0.875 else (p - 0.625) / 0.25))
        x, y = x + math.cos(q) * rad, ROW - math.sin(q) * rad
        c.glow(x, y, 20, (200, 216, 255, int(120 * a)) if night else (255, 200, 120, int(130 * a)))
        c.circle(x, y, 7, (236, 242, 255, int(255 * a)) if night else (255, 224, 164, int(255 * a)))
        if narrow and self.view.long_score:
            return
        c.text(hour.name + ("  \u00b7  sparks count double" if g.night > 0.5 and not narrow else ""), end - 34 - rad - 20, ROW, 24,
               kit.alpha(WHITE, 0.92 * a), weight="semibold", align="right", shadow=shade(a))

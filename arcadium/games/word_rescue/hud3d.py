"""Word Rescue's HUD in the engine window, in the launcher's style and in UI pixels (1080 tall).

Most of what the classic window draws as panels is on the desk instead: the balloons left, the letters tried, the hints
and the kind of word. The rest keeps to four places, so nothing ever covers the word or the keys:

- **The strip** along the top: lives that break and mend, words and streak, the score against your best, the level, and
  what this word is worth, with what each mistake took off it.
- **The paper**, once a word is solved: its points, added up part by part, then sent to the score.
- **The foot of the page:** how to play before the first letter, and each new level as its page turns.
- **The sky of the page**, empty once the explorer is in the net: how near a lost word was, and at the end of a run the
  words it saved.

Hints, with the key for the device in use, come up under the typewriter, the first two times each. The HUD only reads
the game's state; moments it should react to arrive through ``event``.
"""

from __future__ import annotations

import math

from ...shell import kit
from . import words

AMBER, GOLD, RED, GREEN = (255, 190, 96), (255, 226, 150), (255, 92, 112), (112, 228, 158)
MARGIN = 92.0                   # from the edge of a 16:9 picture
ROW = 82.0                      # the strip's base line
NIGHT, PLATE = (18, 11, 16), (26, 14, 20)
PAGE_X = 296.0                  # the middle of the page's back, in the classic window's pixels
TALLY_IN, TALLY_OUT, FLIGHT = 0.12, 1.0, 0.38       # when a word's points start adding up, set off, and how long they fly
TIP_TIME, TIP_TIMES, BANNER_TIME = 5.0, 2, 2.6      # a hint shows for so long, so many times in all; a new level for so long
MEND = 0.55                     # seconds a life won back takes to fly up to the others (``RescueView._on_solved``)
# hints for a new player: what to say, and the key for it on each device ("" is the keyboard)
TIPS = {
    "hint": ("A hint shows a letter, for 40 points", {"": "Tab", "gamepad": "Y", "touch": "Hint", "mouse": "Hint"}),
    "lamp": ("Save a word without a hint to get one back", {}),
    "thumbs": ("Type with both thumbs if you like", {}),
    "vowels": ("Try the vowels first: A E I O U", {}),
    "life": ("A word without a wrong letter wins back a life", {}),
}
LEVEL_LINES = {"Easy": "The words get a little less common", "Tricky": "Rarer letters, and fewer clues",
               "Expert": "The hardest words in the book"}
NUMBERS = ("No", "One", "Two", "Three", "Four", "Five", "Six")


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return 1 - (1 - k) ** 3


def control_hints(device: str) -> tuple[list, str]:
    """The keys (or moves) to show for the device in use, and the line that invites the first letter."""
    if device == "gamepad":
        return [("D-pad", "Choose"), ("A", "Guess"), ("Y", "Hint"), ("Start", "Pause")], "Choose a letter and press A"
    if device == "touch":
        return [("Tap a key", "Guess"), ("Tap Hint", "Show a letter")], "Tap a letter to start"
    if device == "mouse":
        return [("Click a key", "Guess"), ("Click Hint", "Show a letter"), ("Esc", "Pause")], "Click a letter to start"
    return [("A-Z", "Guess"), ("Tab", "Hint"), ("Esc", "Pause")], "Type a letter to start"


def tip_key(tip: str, device: str) -> str:
    """The key a hint is about, for the device in use."""
    keys = TIPS[tip][1]
    return keys.get(device, keys.get("", ""))


def new_level(solved: int) -> tuple[str, str] | None:
    """What to announce as the word after ``solved`` others comes up: a new level, and what it brings."""
    if solved <= 0 or words.level(solved) == words.level(solved - 1):
        return None
    name, balloons = words.level_label(solved), words.balloons_for(solved)
    return name, LEVEL_LINES[name] if balloons == words.balloons_for(solved - 1) else f"{NUMBERS[balloons]} balloons a word from here on"


def level_part(solved: int) -> float:
    """How far through its level a run is (0..1); the last one is always full."""
    i, starts = words.level(solved), words.level_starts()
    return 1.0 if i == len(starts) - 1 else (solved - starts[i]) / (starts[i + 1] - starts[i])


class Hud:
    def __init__(self, view, host):
        g = view.game
        self.view, self.game = view, g
        self.icons = host.shared("icons")
        self.t = 0.0
        self.notes: list = []                           # [x, y, text, colour, size, age, life, rise]
        # the strip
        self.lives = g.lives                            # as last seen
        self.broke, self.mended = {}, {}                # heart -> seconds since it was lost, or won back (from below nought)
        self.score = kit.Spring(float(g.score), 60.0)
        self.held = 0                                   # points of the last word, still on their way to the score
        self.score_pop, self.word_pop = kit.Spring(0.0, 280.0), kit.Spring(0.0, 280.0)
        self.streak, self.fallen = g.streak, None       # the streak as last seen; [the one that broke, seconds since]
        self.best_at_start = g.best
        self.beat_best, self.best_t = False, 9.0
        self.level = kit.Spring(level_part(g.words_solved) + words.level(g.words_solved), 60.0)
        self.worth, self.shown = None, kit.Spring(float(g._value()), 200.0)
        self.costs: list = []                           # [points, seconds since]: what mistakes and hints have just taken
        # panels
        self.start_a = 1.0
        self.tally = None                               # [parts, what they come to, seconds, whether they have arrived]
        self.banner = None                              # [title, line, seconds]
        self.tip = None                                 # [text, key, seconds, which]
        self.tips_done: set = set()                     # hints not needed (again) in this run
        self.ripples: list = []                         # [x, y, seconds]
        self.end_t = 0.0                                # seconds since the net caught the explorer

    # ------------------------------------------------------------------ moments
    def note(self, at, text: str, colour, size: float, life: float = 1.2, rise: float = 40.0) -> None:
        """A figure that rises from ``at`` (UI pixels) and fades."""
        self.notes = [*self.notes[-7:], [at[0], at[1], text, colour, size, 0.0, life, rise]]

    def event(self, kind: str, **kw) -> None:
        g, v = self.game, self.view
        if kind == "word":
            self.worth = None                           # another word: nothing was taken off this one
            self.costs.clear()
            self._arrive()
            self.tally = None
            news = new_level(g.words_solved)
            if news is not None and g.streak:           # not again after a word lost
                self.banner = [*news, 0.0]
        elif kind == "solved":
            self.word_pop.velocity += 5.0
            self.tally = [kw["parts"], kw["gain"], 0.0, False]
            self.held = kw["gain"]
            if kw["won_back"]:
                self.mended[g.lives - 1] = -MEND
                self.broke.pop(g.lives - 1, None)
            self.lives = g.lives
        elif kind == "lost":
            self.broke[g.lives] = 0.0
            self.mended.pop(g.lives, None)
            self.lives = g.lives
        elif kind == "hint":
            self.tips_done.add("hint")
            if self.tip is not None and self.tip[3] == "hint":
                self.tip[2] = max(self.tip[2], TIP_TIME - 0.4)
            x, y = v.project(*v.tile_top(kw["index"]))
            self.note((x, y - 24), f"-{kw['cost']}", kit.TEXT, 25, 1.0, 22)
        elif kind == "refused":
            self.tip = [kw["why"], "", TIP_TIME - 2.2, "refused"]

    def tap(self, at) -> None:
        """A finger came down at ``at`` (UI pixels): it shows round the finger, which hides the key. A mouse shows itself."""
        if self.game.input.last_device == "touch":
            self.ripples = [*self.ripples[-9:], [*at, 0.0]]

    def _arrive(self) -> None:
        """The last word's points reach the score."""
        if self.held:
            self.held = 0
            self.score_pop.velocity += 7.0
        if self.tally is not None:
            self.tally[3] = True

    def heart_at(self, i: int) -> tuple[float, float]:
        """The middle of life ``i``'s heart, in UI pixels."""
        return self._sides()[0] + 17 + i * 44, 70.0

    def _sides(self) -> tuple[float, float]:
        """Where the strip starts and ends: a narrow screen keeps everything on it, a wide one keeps it together."""
        W = self.view.ui_size[0]
        half = min(W / 2, 960) - MARGIN
        return W / 2 - half, W / 2 + half

    def pause_at(self) -> tuple[float, float, float]:
        """The pause button a touch screen gets: its middle and radius, in UI pixels."""
        return self._sides()[1] + 50, 64.0, 27.0

    def on_pause(self, at) -> bool:
        x, y, r = self.pause_at()
        return self.game.input.last_device == "touch" and math.hypot(at[0] - x, at[1] - y) <= r + 12

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g, calm = self.game, self.game.reduced_motion
        self.t += dt
        self.start_a = kit.damp(self.start_a, 0.0 if g.begun else 1.0, 7, dt)
        for n in self.notes:
            n[5] += dt
        self.notes = [n for n in self.notes if n[5] < n[6]]
        self.broke = {i: t + dt for i, t in self.broke.items() if t < 0.8}
        self.mended = {i: t + dt for i, t in self.mended.items() if t < 0.6}
        for r in self.ripples:
            r[2] += dt
        self.ripples = [r for r in self.ripples if r[2] < 0.45]
        if self.tally is not None:
            self.tally[2] += dt
            if calm or self.tally[2] >= TALLY_OUT + FLIGHT:
                self._arrive()
        self.score.target = float(g.score - self.held)
        self.score.update(dt)
        if calm:
            self.score.snap(self.score.target)
        for pop in (self.score_pop, self.word_pop):
            pop.update(dt)
        self.best_t += dt
        if self.best_at_start and g.score - self.held > self.best_at_start and not self.beat_best:
            self.beat_best, self.best_t = True, 0.0
        if g.streak < self.streak and self.streak >= 2:
            self.fallen = [self.streak, 0.0]
        self.streak = g.streak
        if self.fallen is not None:
            self.fallen[1] += dt
            if self.fallen[1] > 0.7:
                self.fallen = None
        self.level.target = words.level(g.words_solved) + level_part(g.words_solved)
        self.level.update(dt)
        self._worth(dt)
        if self.banner is not None:
            self.banner[2] += dt
            if self.banner[2] > BANNER_TIME:
                self.banner = None
        caught = (g.state == "lose" and g.landed) or g.state == "over"
        self.end_t = self.end_t + dt if caught else 0.0
        self._teach(dt)

    def _worth(self, dt: float) -> None:
        """What the word is worth, and what a wrong letter or a hint has just taken off it."""
        g = self.game
        if g.state in ("play", "popping"):
            now = g._value()
            if self.worth is not None and now < self.worth:
                lost = self.worth - now
                if self.costs and self.costs[-1][1] < 0.3:                  # the clean sheet, then the balloon: one mistake
                    self.costs[-1][0] += lost
                else:
                    self.costs = [*self.costs[-2:], [lost, 0.0]]
            if self.worth is None:
                self.shown.snap(float(now))
            self.worth = now
            self.shown.target = float(now)
        elif g.state == "win" and self.tally is not None:
            self.shown.target = float(self.tally[1])
        else:
            self.shown.target = 0.0
        self.shown.update(dt)
        if g.reduced_motion:
            self.shown.snap(self.shown.target)
        for c in self.costs:
            c[1] += dt
        self.costs = [c for c in self.costs if c[1] < 1.1]

    # ------------------------------------------------------------------ hints for a new player
    def _teach(self, dt: float) -> None:
        g = self.game
        if self.tip is not None:
            self.tip[2] += dt
            if self.tip[2] > TIP_TIME:
                self.tip = None
            elif g.state != "play" and self.tip[2] < TIP_TIME - 0.4:
                self.tip[2] = TIP_TIME - 0.4            # the word is over: it may go
            return
        if g.state != "play" or g.state_t < 0.8 or self.start_a > 0.1:
            return
        for tip in TIPS:
            if tip not in self.tips_done and self._wants(tip):
                self.tips_done.add(tip)
                seen = g.data.get("tips")
                if not isinstance(seen, dict):
                    seen = g.data["tips"] = {}
                times = seen.get(tip, 0)
                if isinstance(times, int) and times < TIP_TIMES:
                    seen[tip] = times + 1
                    g.save()
                    self.tip = [TIPS[tip][0], tip_key(tip, g.input.last_device), 0.0, tip]
                return

    def _wants(self, tip: str) -> bool:
        from .game import MAX_LIVES, VOWELS

        g = self.game
        if tip == "hint":
            return g.alive <= 2 and g.can_hint()
        if tip == "lamp":
            return not g.hints and not g.hints_used
        if tip == "thumbs":
            return g.input.last_device == "touch" and g.guesses >= 2
        if tip == "vowels":
            return g.wrong_count >= 2 and sum(1 for c in VOWELS if c not in g.wrong and c not in g.revealed) >= 3
        return g.lives < MAX_LIVES and g.wrong_count == 0

    # ------------------------------------------------------------------ drawing
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        W, _H = self.view.ui_size
        c = gfx.begin_ui()
        c.gradient(0, 0, W, 170, (12, 6, 12, 215), (12, 6, 12, 0))
        left, right = self._sides()
        self._left(c, left)
        self._middle(c, W / 2)
        self._right(c, right)
        if self.game.input.last_device == "touch":
            kit.round_button(c, self.icons, *self.pause_at(), "pause")
        self._start(c)
        self._news(c)
        self._caught(c)
        self._tally(c, W / 2)
        self._notes(c)
        self._tips(c)
        for x, y, age in self.ripples:
            k = age / 0.45
            c.circle(x, y, 26 + (0 if self.game.reduced_motion else 46 * ease(k)), (0, 0, 0, 0), border=3.0,
                     border_color=(255, 255, 255, int(170 * (1 - k))))
        c.end()

    def _notes(self, c) -> None:
        for x, y, text, colour, size, age, life, rise in self.notes:
            a = max(0.0, min(1.0, (life - age) * 2.5 / life, age / 0.08))
            still = self.game.reduced_motion
            k = 1.0 if still else 1.0 + 0.35 * max(0.0, 1.0 - age / 0.16)
            y -= 0.0 if still else rise * (1.0 - (1.0 - age / life) ** 2)
            w, h = c.measure(text, size * k, "bold") + size * 0.9, size * 1.45 * k
            c.shadow(x - w / 2, y - h / 2, w, h, radius=h / 2, blur=20, color=(0, 0, 0, int(120 * a)))
            c.rect(x - w / 2, y - h / 2, w, h, (*PLATE, int(228 * a)), radius=h / 2)
            c.text(text, x, y, size * k, kit.alpha(colour, a), weight="bold", align="center", anchor="middle")

    # -- the strip
    def _label(self, c, text: str, x: float, align: str = "left", colour=kit.DIM) -> None:
        c.text(text, x, 40, 15, colour, weight="semibold", align=align, tracking=0.12)

    def beat(self) -> float:
        """The last heart's beat, 0..1: two knocks, a second or so apart (steady under Reduced motion)."""
        if self.game.reduced_motion:
            return 0.0
        u = (self.t * 0.95) % 1.0
        return max(math.exp(-((u - 0.12) / 0.07) ** 2), 0.7 * math.exp(-((u - 0.34) / 0.08) ** 2))

    def _left(self, c, x: float) -> None:
        """Lives, the words saved, and how many in a row."""
        from .game import MAX_LIVES

        g = self.game
        self._label(c, "LIVES", x)
        for i in range(MAX_LIVES):
            (hx, hy), size, back = self.heart_at(i), 40.0, self.mended.get(i)
            if i >= g.lives or (back is not None and back < 0.0):
                self.icons.draw(c, "heart_outline", hx, hy, size, kit.FAINT)
                if i in self.broke:
                    kit.broken_heart(c, self.icons, hx, hy, size, self.broke[i] / 0.8, RED, still=g.reduced_motion)
                continue
            if back is not None and not g.reduced_motion:           # home again: it pops back in with a glow
                k = min(1.0, back / 0.6)
                size *= ease(k / 0.4) * (1 + 0.4 * (1 - k) * math.sin(min(1.0, k * 2) * math.pi))
                c.glow(hx, hy, 44, (*RED, int(150 * (1 - k))))
            elif g.lives == 1:
                size *= 1 + 0.16 * self.beat()
            if size > 1:
                self.icons.draw(c, "heart", hx, hy, size, RED)
        pop = max(0.0, min(1.0, self.word_pop.value))
        self._label(c, "WORDS", x + 190)
        c.text(str(g.words_solved), x + 190, ROW, 38 * (1 + 0.2 * pop), kit.mix(kit.TEXT, AMBER, pop), weight="bold")
        self._label(c, "STREAK", x + 310)
        if self.fallen is not None:                                 # the streak that broke drops away
            was, age = self.fallen
            k = age / 0.7
            c.text(str(was), x + 310, ROW + (0 if g.reduced_motion else 34 * k * k), 38, (*RED, int(255 * (1 - k))), weight="bold")
        fade = 1.0 if self.fallen is None else ease((self.fallen[1] - 0.35) / 0.35)
        hot = g.streak >= 2
        c.text(str(g.streak), x + 310, ROW, 38 * (1 + 0.2 * pop * bool(g.streak)), kit.alpha(AMBER if hot else kit.TEXT, fade), weight="bold")
        if hot:
            w = c.measure(str(g.streak), 38, "bold")
            lick = 0.0 if g.reduced_motion else 1.6 * math.sin(self.t * 7.0)
            self.icons.draw(c, "flame", x + 310 + w + 20, 68, 27 + lick, AMBER)

    def _middle(self, c, cx: float) -> None:
        """The score, and a line that fills on the way to your best."""
        g, best = self.game, self.best_at_start
        if self.beat_best:
            k = 1.0 if g.reduced_motion else ease(self.best_t / 0.3)
            c.text("NEW BEST", cx, 40, 15 + 6 * (1 - k), (*GOLD, int(255 * k)), weight="bold", align="center", tracking=0.16)
        else:
            self._label(c, "SCORE", cx, "center")
        pop = max(0.0, min(1.2, self.score_pop.value))
        colour = kit.mix(GOLD if self.beat_best else kit.TEXT, AMBER, min(1.0, pop))
        shown = self.score.target if abs(self.score.value - self.score.target) < 1 else self.score.value
        c.text(f"{int(shown):,}", cx, 90, 52 * (1.0 + 0.16 * pop), colour, weight="bold", align="center", shadow=(0, 5, 16, (0, 0, 0, 150)))
        if best and not self.beat_best:
            text = f"BEST {best:,}"
            w = c.measure(text, 14, "semibold", tracking=0.1)
            bar = 130.0
            x = cx - (bar + 14 + w) / 2
            c.rect(x, 104, bar, 5, (255, 255, 255, 40), radius=2.5)
            c.rect(x, 104, max(5.0, bar * max(0.0, min(1.0, shown / best))), 5, AMBER, radius=2.5)
            c.text(text, x + bar + 14, 107, 14, kit.DIM, weight="semibold", anchor="middle", tracking=0.1)

    def _right(self, c, x: float) -> None:
        """The level and how far through it you are, and what the word is worth as it stands."""
        g = self.game
        self._label(c, "THIS WORD", x, "right")
        won = g.state == "win"
        worth = round(self.shown.value)
        hurt = max((1.0 - age / 0.5 for _p, age in self.costs), default=0.0)
        colour = kit.mix(AMBER if worth else kit.FAINT, RED, max(0.0, hurt))
        c.text(f"+{worth}", x, ROW, 38 * (1 + 0.12 * max(0.0, min(1.0, self.word_pop.value)) * won), colour, weight="bold", align="right")
        for points, age in self.costs:
            k = age / 1.1
            y = 108 if g.reduced_motion else 100 + 22 * ease(k)
            c.text(f"-{points}", x, y, 21, (*RED, int(255 * min(1.0, (1 - k) * 2.5))), weight="bold", align="right", anchor="middle")
        lx, n = x - 178, len(words.LEVELS)
        self._label(c, "LEVEL", lx, "right")
        c.text(words.level_label(g.words_solved), lx, ROW, 38, kit.TEXT, weight="bold", align="right")
        step, wide = 26.0, 21.0
        for i in range(n):
            sx, fill = lx - n * step + 5 + i * step, max(0.0, min(1.0, self.level.value - i))
            c.rect(sx, 101, wide, 5, (255, 255, 255, 120 if i == words.level(g.words_solved) else 52), radius=2.5)
            if fill > 0.02:
                c.rect(sx, 101, max(5.0, wide * fill), 5, AMBER, radius=2.5)

    # -- on the paper
    def _tally(self, c, cx: float) -> None:
        """A solved word's points, added up part by part; then they fly to the score."""
        if self.tally is None:
            return
        g, v = self.game, self.view
        parts, total, age, home = self.tally
        s = v.scale / 1.5
        x, top = v.project(*v.tile_top())
        still = g.reduced_motion
        a = ease(age / 0.16) * (1.0 - ease((age - TALLY_OUT) / 0.25))
        cell = 122 * s
        w, h = max(len(parts) * cell + 44 * s, 400 * s), 132 * s
        y = top - h - 24 * s - (0 if still else 14 * s * (1 - ease(age / 0.2)))
        if a > 0.01:
            clean = any(name == "No misses" for name, _p in parts)
            kit.glass(c, x - w / 2, y, w, h, radius=22 * s, fill=(*PLATE, int(232 * a)), border=(*(GOLD if clean else AMBER), int(120 * a)), shadow=0.7 * a)
            come = 0
            for i, (name, points) in enumerate(parts):
                u = 1.0 if still else ease((age - TALLY_IN - 0.09 * i) / 0.22)
                come += round(points * u)
                px = x + (i - (len(parts) - 1) / 2) * cell
                colour = RED if points < 0 else GOLD if name == "No misses" else kit.TEXT
                c.text(f"{points:+d}", px, y + 90 * s + 10 * s * (1 - u), 25 * s, kit.alpha(colour, a * u), weight="bold", align="center")
                c.text(name, px, y + 113 * s + 10 * s * (1 - u), 16 * s, kit.alpha(kit.DIM, a * u), weight="semibold", align="center")
            c.text(f"+{come}", x, y + 54 * s, 50 * s, kit.alpha(AMBER, a), weight="bold", align="center")
        if not still and not home and age > TALLY_OUT:              # off they go, to the end of the score
            k = min(1.0, (age - TALLY_OUT) / FLIGHT)
            u = k * k * (3 - 2 * k)
            to = cx + c.measure(f"{int(self.score.target):,}", 52, "bold") / 2 + 46
            px, py = x + (to - x) * u, y + 38 * s + (72 - y - 38 * s) * u - 40 * math.sin(math.pi * u)
            fade = min(1.0, (1.0 - k) * 5)
            c.glow(px, py, 60, (*AMBER, int(110 * min(1.0, k * 5) * fade)))
            c.text(f"+{total}", px, py, 50 * s + (34 - 50 * s) * u, kit.alpha(AMBER, fade), weight="bold", align="center", anchor="middle",
                   shadow=(0, 4, 14, (0, 0, 0, int(160 * fade))))

    # -- at the foot of the page
    def _start(self, c) -> None:
        """Until the first letter: what kind of words, what to do and how, for the device in use."""
        a = self.start_a
        if a < 0.02:
            return
        g, s = self.game, self.view.scale / 1.5
        hints, prompt = control_hints(g.input.last_device)
        name = "Every kind of word" if g.mode == "Mixed" else {"Home": "Around the home"}.get(g.mode, g.mode)
        head = "WORD RESCUE" + ("  ·  DAILY CHALLENGE" if g.daily is not None else "")
        sizes = [(max(c.measure(key, 17 * s, "semibold") + 18 * s, 32 * s), c.measure(label, 19 * s)) for key, label in hints]
        row = sum(kw + lw + 10 * s for kw, lw in sizes) + 24 * s * (len(hints) - 1)
        x, y = self.view.pick_ui(PAGE_X - 14, 552)
        w, h = max(600 * s, row + 72 * s), 206 * s
        y += 0 if g.reduced_motion else 26 * s * (1 - a)
        kit.glass(c, x - w / 2, y, w, h, radius=26 * s, fill=(*PLATE, int(226 * a)), border=(255, 255, 255, int(34 * a)), shadow=0.7 * a)
        c.text(head, x, y + 42 * s, 17 * s, (*AMBER, int(255 * a)), weight="semibold", align="center", tracking=0.16)
        c.text(name, x, y + 88 * s, 42 * s, kit.alpha(kit.TEXT, a), weight="bold", align="center")
        c.text("Find the word. Each wrong letter pops a balloon.", x, y + 121 * s, 20 * s, kit.alpha(kit.DIM, a), align="center")
        kx, ky = x - row / 2, y + 162 * s
        for (key, label), (kw, lw) in zip(hints, sizes, strict=True):
            c.rect(kx, ky - 16 * s, kw, 32 * s, (255, 255, 255, int(30 * a)), radius=8 * s, border=1, border_color=(255, 255, 255, int(46 * a)))
            c.text(key, kx + kw / 2, ky, 17 * s, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
            c.text(label, kx + kw + 10 * s, ky, 19 * s, kit.alpha(kit.DIM, a), anchor="middle")
            kx += kw + lw + 34 * s
        breathe = 1.0 if g.reduced_motion else 0.8 + 0.2 * math.sin(self.t * 3.4)
        self._pill(c, prompt, "", a, breathe)

    def _news(self, c) -> None:
        """A new level, while its first page turns."""
        if self.banner is None:
            return
        g, s = self.game, self.view.scale / 1.5
        title, line, age = self.banner
        a = min(1.0, age / 0.25) * min(1.0, (BANNER_TIME - age) / 0.5)
        if a <= 0.01:
            return
        x, y = self.view.pick_ui(PAGE_X - 14, 520)
        y += 0 if g.reduced_motion else 26 * s * (1 - ease(age / 0.35))
        w, h = max(c.measure(title, 52 * s, "bold"), c.measure(line, 20 * s, "semibold"), 300 * s) + 90 * s, 152 * s
        kit.glass(c, x - w / 2, y, w, h, radius=26 * s, fill=(*PLATE, int(226 * a)), border=(*AMBER, int(110 * a)), shadow=0.7 * a)
        head = f"LEVEL {words.level(g.words_solved) + 1} OF {len(words.LEVELS)}"
        c.text(head, x, y + 38 * s, 16 * s, (*AMBER, int(255 * a)), weight="semibold", align="center", tracking=0.16)
        c.text(title, x, y + 90 * s, 52 * s, kit.alpha(kit.TEXT, a), weight="bold", align="center")
        c.text(line, x, y + 125 * s, 20 * s, kit.alpha(kit.DIM, a), weight="semibold", align="center")

    # -- in the sky of the page
    def _caught(self, c) -> None:
        """In the net: how near it was and how to do better; at the end of the run, the words it saved."""
        g, s = self.game, self.view.scale / 1.5
        k = ease((self.end_t - 0.15) / 0.3)
        if k <= 0.0 or g.state not in ("lose", "over"):
            return
        last = g.lives <= 0
        if not last:                                                # picked up again: it makes way for the next word
            k *= 1.0 - ease((g.state_t - 2.35) / 0.25)
        title, tip = g.ending()
        still = g.reduced_motion
        x, y = self.view.pick_ui(PAGE_X + 16, 112 if last else 150)
        y -= 0 if still else 24 * s * (1 - k)
        w = 560 * s
        rows = self._rows(c, w - 72 * s, s) if last else []
        h = (260 + 44 * len(rows)) * s if last else 206 * s
        kit.glass(c, x - w / 2, y, w, h, radius=26 * s, fill=(*PLATE, int(232 * k)), border=(*RED, int(110 * k)), shadow=0.8 * k)
        size = kit.fit_text(c, title, w - 60 * s, 56 * s, min_size=20) * (1.0 if still else 1.18 - 0.18 * k)
        c.text(title, x, y + 74 * s, size, (*RED, int(255 * k)), weight="bold", align="center")
        c.text(tip, x, y + 112 * s, 23 * s, kit.alpha(kit.TEXT, k), align="center")
        if not last:
            left = "One life left" if g.lives == 1 else f"{NUMBERS[g.lives]} lives left"
            c.text(left, x, y + 150 * s, 20 * s, (*AMBER, int(255 * k)), weight="semibold", align="center")
            c.text("The next word gives you its first letter.", x, y + 178 * s, 19 * s, kit.alpha(kit.DIM, k), align="center")
            return
        c.rect(x - w / 2 + 36 * s, y + 138 * s, w - 72 * s, 1.5, (255, 255, 255, int(36 * k)))
        n = g.words_solved
        head = "NO WORDS SAVED THIS TIME" if not n else f"{n} WORD{'S' * (n > 1)} SAVED"
        c.text(head, x, y + 174 * s, 16 * s, (*AMBER, int(255 * k)), weight="semibold", align="center", tracking=0.16)
        for r, row in enumerate(rows):
            u = 1.0 if still else ease((self.end_t - 0.45 - 0.12 * r) / 0.25)
            wx = x - (sum(rw for _w, _clean, rw in row) + 8 * s * (len(row) - 1)) / 2
            wy = y + (206 + 44 * r) * s + (0 if still else 10 * s * (1 - u))
            for word, clean, rw in row:                             # a star for those without a wrong letter
                colour = GOLD if clean else kit.TEXT
                c.rect(wx, wy - 17 * s, rw, 34 * s, (*colour, int(34 * k * u)), radius=17 * s)
                if clean:
                    self.icons.draw(c, "star", wx + 20 * s, wy, 16 * s, kit.alpha(colour, k * u))
                c.text(word, wx + rw - 14 * s, wy, 19 * s, kit.alpha(colour, k * u), weight="semibold", align="right", anchor="middle")
                wx += rw + 8 * s
        foot = f"{g.score:,} points" + ("  ·  New best" if self.beat_best else "")
        c.text(foot, x, y + h - 26 * s, 24 * s, kit.alpha(GOLD if self.beat_best else kit.TEXT, ease((self.end_t - 0.6) / 0.3) if not still else k),
               weight="bold", align="center")

    def _rows(self, c, wide: float, s: float, most: int = 4) -> list:
        """The words saved, latest first, in rows of (word, whether without a wrong letter, width); the rest as a number."""
        saved = [(w.capitalize(), clean) for w, clean in reversed(self.game.saved)]
        rows, row, used = [], [], 0.0
        for i, (word, clean) in enumerate(saved):
            rw = c.measure(word, 19 * s, "semibold") + (46 if clean else 28) * s
            if row and used + rw > wide - (110 * s if len(rows) == most - 1 else 0):
                if len(rows) == most - 1:
                    more = f"and {len(saved) - i} more"
                    row.append((more, False, c.measure(more, 19 * s, "semibold") + 28 * s))
                    break
                rows.append(row)
                row, used = [], 0.0
            row.append((word, clean, rw))
            used += rw + 8 * s
        return [*rows, row] if row else rows

    # -- under the typewriter
    def _tips(self, c) -> None:
        if self.tip is not None:
            text, key, age, _which = self.tip
            self._pill(c, text, key, min(1.0, age / 0.25) * max(0.0, min(1.0, (TIP_TIME - age) / 0.4)))

    def _pill(self, c, text: str, key: str, a: float, glow: float = 0.45) -> None:
        """One line under the keys, with the key it is about."""
        s = self.view.scale / 1.5
        x, y = self.view.pick_ui(835, 690)
        size = 23 * s
        kw = max(c.measure(key, 17 * s, "semibold") + 20 * s, 34 * s) if key else 0.0
        w, h = c.measure(text, size, "semibold") + 52 * s + (kw + 12 * s if key else 0.0), 48 * s
        x -= w / 2
        c.shadow(x, y - h / 2, w, h, radius=h / 2, blur=22, color=(0, 0, 0, int(120 * a)))
        c.rect(x, y - h / 2, w, h, (*PLATE, int(236 * a)), radius=h / 2, border=1.4, border_color=(*AMBER, int(230 * a * glow)))
        if key:
            c.rect(x + 12 * s, y - 16 * s, kw, 32 * s, (255, 255, 255, int(36 * a)), radius=9 * s, border=1, border_color=(255, 255, 255, int(60 * a)))
            c.text(key, x + 12 * s + kw / 2, y, 17 * s, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
            x += kw + 12 * s
        c.text(text, x + 26 * s, y, size, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")

    def loading(self, gfx, dt: float) -> None:
        """Only when the game is opened in the first moments: the desk is still being laid."""
        self.t += dt
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        c.gradient(0, 0, W, H, (40, 24, 28), NIGHT)
        c.text("WORD RESCUE", W / 2, H / 2 - 74, 22, AMBER, weight="semibold", align="center", anchor="middle", tracking=0.2)
        c.text("Opening the book", W / 2, H / 2 - 16, 64, kit.TEXT, weight="bold", align="center", anchor="middle")
        for i in range(3):
            k = 0.35 + 0.65 * max(0.0, math.sin(self.t * 5 - i * 0.8))
            c.circle(W / 2 + (i - 1) * 34, H / 2 + 74, 7, kit.alpha(AMBER, k))
        c.end()


__all__ = ["Hud", "control_hints", "level_part", "new_level", "tip_key", "TIPS"]

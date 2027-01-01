"""Engine versions of the screens every game shares: pause, results, how to play and confirm."""

from __future__ import annotations

import re

from ..core.tween import clamp, out_cubic
from . import kit
from .brand import DIM, LAMP, TEXT, lamp
from .sheet import WIDE, Sheet, lines, title
from .widgets import Button, Form, Slider, Word


ASK_AFTER = 30.0                                     # seconds of a run
AWAKE = 0.45                                         # before this the results do not listen: it was still meant for the game


def set_volume(app, key: str):
    def f(v: float) -> None:
        app.settings[key] = v
        app.audio.apply_volumes()
    return f


def hundred(v: float) -> str:
    return f"{round(v * 100)}"


def record(info, app, mode) -> str:
    """A game's mode and the best that was done in it, in a few words."""
    best = app.storage.best(info.id, mode)
    return ". ".join(filter(None, (mode, f"Best {info.fmt(best, mode)}" if best is not None else "")))


def trophy_count(app, info) -> str:
    return f"{len(app.progress.earned(info.id))} of {len(info.achievements)}" if info.achievements else ""


class PauseSheet(Sheet):
    """The game stands still and stays in view; what most people stop for, the sound, is set right here."""

    role = "pause"
    way_back = ""

    def __init__(self, app, game):
        super().__init__(app)
        self.game = game
        extras = [tuple(a) for a in (game.pause_actions() or [])][:2]
        words = [Word("Resume", self.close), Word("Restart", self.restart)]
        words += [Word(label, self._closer(fn)) for label, _icon, fn in extras]
        words.append(Word("How to play", self.show_help))
        if game.info.achievements:
            words.append(Word("Trophies", self.show_trophies, trophy_count(app, game.info)))
        words.append(Slider("Sound", app.settings["master"], set_volume(app, "master"), fmt=hundred, size=44, h=72))
        words += [Word("Settings", self.show_settings), Word("Quit to menu", self._closer(game.quit_to_menu))]
        self.form = Form(app, words)
        self.about = record(game.info, app, getattr(game, "mode", None))

    def resume(self) -> None:
        super().resume()
        for w in self.form.widgets:                  # it may have been changed in the settings
            if isinstance(w, Slider):
                w.value = self.app.settings["master"]

    def restart(self) -> None:
        """A run that has only begun is started again at once; a longer one is not thrown away by one slip."""
        again = self._closer(self.game.restart)
        if self.game.play_time < ASK_AFTER:
            again()
            return
        from ..hub.routes import confirm_screen

        self.app.push(confirm_screen(self.app, "Start this run again?", "What you have in it so far is lost.", again, "Restart"))

    def _closer(self, fn):
        return lambda: self.close(fn)

    def show_help(self):
        from ..hub.routes import help_screen

        self.app.push(help_screen(self.app, self.game.info))

    def show_trophies(self):
        from ..hub.routes import profile_screen

        self.app.push(profile_screen(self.app))

    def show_settings(self):
        from ..hub.routes import settings_screen

        self.app.push(settings_screen(self.app))

    def update(self, dt):
        if not self.closing and self.input.pressed("pause") and not self.input.pressed("back"):
            self.input.consume()
            self.close()
            return
        super().update(dt)

    def layout(self, c, W, H):
        x, n = self.edge(W), len(self.form.widgets)
        for i, w in enumerate(self.form.widgets):
            w.x, w.y, w.w = x, H - 96 - 74 * (n - i), min(680.0, W - 2 * x)

    def draw_words(self, c, gfx, W, H, dx, a):
        x = self.edge(W)
        y = self.form.widgets[0].y - 86
        title(c, self.game.info.title, x + dx, y, W - 2 * x, a)
        c.text(". ".join(filter(None, ("Paused", self.about))), x + dx, y + 54, 29, kit.alpha(LAMP, a), weight="medium")


def flow(buttons: list, x: float, y: float, room: float, gap: float = 16.0) -> float:
    """Buttons side by side, and in the next line where there is no room; returns where the last line ends."""
    at, h = x, buttons[0].h
    for b in buttons:
        if at > x and at + b.w > x + room:
            at, y = x, y + h + gap
        b.x, b.y = at, y
        at += b.w + gap
    return y + h


class ResultsSheet(Sheet):
    """How it ended, in the picture it ended in. A new best is told by the light: the number takes on the colour of the lamp."""

    role = "results"
    way_back = ""
    shade = (236, 70)

    def __init__(self, app, game, score, won=False, title="Game over", subtitle="", stats=None, new_best=False,
                 best=None, next_action=None, next_label="Next"):
        super().__init__(app)
        self.game = game
        self.info = game.info
        self.mode = getattr(game, "mode", None)
        self.score = score
        self.won = won
        self.title = title
        self.subtitle = subtitle
        self.stats = list(stats or [])[:4]
        self.new_best = new_best
        self.best_value = best
        self.shown_score = 0.0
        self.count_t = 0.0
        self.celebrated = False
        self.light = 0.0
        self.daily = getattr(game, "daily", None)
        self.trophies = list(app.progress.this_run)
        self.daily_best = None
        if self.daily is not None:
            entry = app.progress.day_entry(self.daily.key)
            self.daily_best = entry.get("best") if entry else None
        again = Button(0, 0, 0, 76, "Play again", lambda: self.close(game.restart), "secondary" if next_action else "primary", 30, ("R", ""))
        menu = Button(0, 0, 0, 76, "Menu", lambda: self.close(game.quit_to_menu), "secondary", 30, ("Esc", "B"))
        first = [Button(0, 0, 0, 76, next_label, lambda: self.close(next_action), "primary", 30)] if next_action else []
        self.form = Form(app, [*first, again, menu])
        self.lines: list[str] = []
        self.box_y = self.height = 0.0               # where the number begins, and where everything ends

    def enter(self):
        super().enter()
        if not self.app.audio.just_told():              # most games have said how it ended already
            self.app.audio.play("win" if self.won else "lose", 0.8)

    def on_back(self):
        self.close(self.game.quit_to_menu)

    def update(self, dt):
        self.count_t += dt
        target = self.score if isinstance(self.score, int | float) else 0
        k = clamp((self.count_t - 0.25) / 0.9)
        self.shown_score = target * out_cubic(k)
        if k >= 1 and self.new_best:
            if not self.celebrated:
                self.celebrated = True
                self.app.audio.play("powerup")
            self.light = kit.damp(self.light, 1.0, 1000 if self.app.settings["reduced_motion"] else 5, dt)
        if not self.closing and self.count_t >= AWAKE and self.input.pressed("restart"):
            self.input.consume()
            self.close(self.game.restart)
            return
        if self.count_t < AWAKE:                     # keys wait, the pictures go on
            self.input.consume()
        super().update(dt)

    def _said(self) -> str:
        """The number, on its way up at first."""
        if not isinstance(self.score, int | float):
            return str(self.score)
        shown = self.shown_score if isinstance(self.score, float) else int(round(self.shown_score))
        return self.info.fmt(shown if self.count_t < 1.2 and self.info.counts_up else self.score, self.mode)

    def _compared(self) -> str:
        if self.new_best:
            return "New best" if self.celebrated else ""
        if self.daily is not None and self.daily_best is not None:
            return f"Today's best {self.info.fmt(self.daily_best, self.mode)}"
        return f"Best {self.info.fmt(self.best_value, self.mode)}" if self.best_value is not None else ""

    def layout(self, c, W, H):
        x = self.edge(W)
        self.room = min(W - 2 * x, 1180.0)
        self.lines = kit.wrap(c, self.subtitle, min(self.room, 980.0), 30, lines=3)
        rows = len(self.trophies[:3])
        high = 92 + 44 * len(self.lines) + 250 + 128 * bool(self.stats) + 56 * rows + 40 + 76
        self.top = max(150.0, (H - high) * 0.62)     # a little below the middle, where the launcher has its words
        self.box_y = self.top + 24 + 44 * len(self.lines)
        for b in self.form.widgets:
            b.w = b.width(c, self.form.device) + 88
        self.height = flow(self.form.widgets, x, self.box_y + 250 + 128 * bool(self.stats) + 56 * rows + 24, self.room)

    def draw_words(self, c, gfx, W, H, dx, a):
        x = self.edge(W) + dx
        title(c, self.title, x, self.top, self.room, a, 76)
        lines(c, self.lines, x, self.top + 54, 30, a, leading=1.46)
        y = self.box_y + 166
        label = self._said()
        final = self.info.fmt(self.score, self.mode) if isinstance(self.score, int | float) else label
        size = kit.fit_text(c, final, self.room, 190, "display", 60)
        c.text(label, x - size * 0.05, y, size, kit.alpha(kit.mix(TEXT, (255, 214, 150), self.light), a), weight="display", tracking=-0.02 * size)
        name = getattr(self.game, "result_label", "") or self.info.score_label
        name = f"{name}, today's game" if self.daily is not None else name
        c.text(name, x, y + 62, 30, kit.alpha(DIM, a), weight="medium")
        told = self._compared()
        if told:
            at = x + c.measure(name, 30, "medium") + 30
            lit = self.light if self.new_best else 0.0
            if self.new_best:
                lamp(c, at + 8, y + 52, 9, lit, a)
            c.text(told, at + (30 if self.new_best else 0), y + 62, 30, kit.alpha(LAMP if self.new_best else DIM, a), weight="semibold")
        y = self.box_y + 250
        if self.stats:
            cell = min(250.0, self.room / len(self.stats))
            for i, (lab, val) in enumerate(self.stats):
                c.text(str(val), x + cell * i, y + 46, kit.fit_text(c, str(val), cell - 24, 42, "semibold", 20), kit.alpha(TEXT, a), weight="semibold")
                c.text(str(lab), x + cell * i, y + 82, kit.fit_text(c, str(lab), cell - 20, 26, "regular", 18), kit.alpha(DIM, a))
            y += 128
        for i, (name, about) in enumerate(self.trophies[:3]):
            lamp(c, x + 10, y + 20 + 56 * i, 10, clamp((self.count_t - 1.0 - 0.25 * i) / 0.3), a)
            c.text(name, x + 40, y + 20 + 56 * i, 30, kit.alpha(TEXT, a), weight="semibold", anchor="middle")
            at = x + 40 + c.measure(name, 30, "semibold") + 20
            more = f"and {len(self.trophies) - 3} more" if i == 2 and len(self.trophies) > 3 else about
            said = kit.wrap(c, more, max(40.0, x + self.room - at), 26, lines=1)
            c.text(said[0] if said else "", at, y + 21 + 56 * i, 26, kit.alpha(DIM, a), anchor="middle")


class HelpSheet(Sheet):
    """How to play: the rules a sentence at a time, and every key. Shown by itself the first time a game is opened."""

    role = "help"
    shade = (232, 200)
    sharp = (1.0, 1.0)

    def __init__(self, app, info, blur=True, start_prompt=False):
        super().__init__(app)
        self.info = info
        self.start_prompt = start_prompt
        self.controls = list(info.controls)
        self.rules = re.split(r"(?<=[.!?])\s+(?=[A-Z])", info.description.strip())
        self.button = Button(0, 0, 0, 76, "Play" if start_prompt else "Got it", self.close, "primary", 30, ("Enter", "A"))
        self.back.visible = not start_prompt
        self.form = Form(app, [self.button, self.back])

    def update(self, dt):
        if not self.closing and self.start_prompt and self.time > 0.3 and self.input.pressed("action"):
            self.input.consume()
            self.close()
            return
        super().update(dt)

    def layout(self, c, W, H):
        x = self.edge(W)
        room = W - 2 * x
        side = W >= WIDE
        self.col = (x, min(640.0, room * 0.4) if side else room)
        self.keys = (x + self.col[1] + 110, room - self.col[1] - 110) if side else (x, room)
        self.size = 30 if side else 27
        while True:                                  # as large as there is room for
            self.said = [kit.wrap(c, r, self.col[1], self.size, lines=8) for r in self.rules]
            tall = sum(len(r) * self.size * 1.4 + 20 for r in self.said)
            if self.size <= 20 or tall <= (560 if side else 400):
                break
            self.size -= 1
        self.tall = tall
        self.button.w = self.button.width(c, self.form.device) + 88
        self.button.x, self.button.y = x, H - 76 - 84

    def draw_words(self, c, gfx, W, H, dx, a):
        x, room = self.col
        side = W >= WIDE
        name = f"How to play {self.info.title}" if side else self.info.title
        title(c, name, x + dx, 230 if side else 180, W - 2 * x, a, 84)
        y = 316.0 if side else 240.0
        for row in self.said:
            y = lines(c, row, x + dx, y, self.size, a, (222, 224, 231), 1.4) + 20
        kx, kw = self.keys
        top = 290.0 if side else y + 4
        step = min(66.0, (H - 190 - top) / max(1, len(self.controls)))
        widest = min(kw * 0.46, max((c.measure(k, 25, "semibold") for k, _a in self.controls), default=0.0) + 36)
        for i, (key, action) in enumerate(self.controls):
            cy = top + step * (i + 0.5)
            size = kit.fit_text(c, key, widest - 36, 25, "semibold", 15)
            w = c.measure(key, size, "semibold") + 36
            c.rect(kx + dx, cy - 22, w, 44, (*TEXT, round(36 * a)), radius=11, border=1.2, border_color=(*TEXT, round(70 * a)))
            c.text(key, kx + dx + w / 2, cy, size, kit.alpha(TEXT, a), weight="semibold", align="center", anchor="middle")
            left = kx + widest + 32
            fit = kit.fit_text(c, action, kx + kw - left, 29, "regular", 22)
            rows = kit.wrap(c, action, kx + kw - left, fit, lines=2)
            for n, row in enumerate(rows):
                c.text(row, left + dx, cy + (n - (len(rows) - 1) / 2) * fit * 1.1, fit, kit.alpha(TEXT, a), anchor="middle")


class ConfirmSheet(Sheet):
    role = "confirm"
    way_back = ""
    shade = (236, 150)
    sharp = (1.0, 1.0)

    def __init__(self, app, title, message, on_yes, yes_label="Confirm", danger=True):
        super().__init__(app)
        self.title = title
        self.message = message
        cancel = Button(0, 0, 0, 76, "Cancel", self.close, "secondary", 30, ("Esc", "B"))
        yes = Button(0, 0, 0, 76, yes_label, lambda: self.close(on_yes), "danger" if danger else "primary", 30)
        self.form = Form(app, [cancel, yes], focus=0)

    def layout(self, c, W, H):
        x = self.edge(W)
        self.said = kit.wrap(c, self.message, min(820.0, W - 2 * x), 32, lines=4)
        for b in self.form.widgets:
            b.w = b.width(c, self.form.device) + 88
        flow(self.form.widgets, x, 560 + 46 * len(self.said), W - 2 * x)

    def draw_words(self, c, gfx, W, H, dx, a):
        x = self.edge(W)
        title(c, self.title, x + dx, 470, W - 2 * x, a, 84)
        lines(c, self.said, x + dx, 540, 32, a)

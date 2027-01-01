"""Engine versions of the launcher's menus: the menu itself, settings and today's game. Trophies and play: ``shell.record``."""

from __future__ import annotations

import datetime as _dt

from ..config import IS_WEB, VERSION
from ..games.base import by_id
from ..gfx import theme
from . import kit
from .brand import DIM, LAMP, TEXT, lamp
from .screens import flow, hundred, set_volume
from .sheet import SHADE, WIDE, Sheet, lines, title
from .widgets import ROW_H, Button, Form, Slider, Switch, Word

GRAPHICS = ("auto", "low", "medium", "high")
PARTICLE_LABELS = {0.25: "Low", 0.5: "Medium", 0.75: "High"}


def days(n: int) -> str:
    return f"{n} day{'s' * (n != 1)}"


def launcher(app):
    """The launcher at the bottom of the stack, which has the games' pictures and tiles; None when there is another one."""
    home = app.stack[0] if app.stack else None
    return home if hasattr(home, "pictures") else None


# ---------------------------------------------------------------------------- the menu
class MenuSheet(Sheet):
    """Everything that is not a game, behind one word in the corner. What is opened from here comes back here."""

    role = "menu"

    def __init__(self, app, home):
        super().__init__(app)
        self.home = home
        prog = app.progress
        ch = prog.challenge()
        info = by_id(ch.game_id) if ch else None
        self.today = info.id if info else ""
        today = "" if info is None else f"{info.title}, played" if prog.played_on(ch.day) else info.title
        words = [Word("Today's game", home.open_daily, today, 60, 96),
                 Word("Trophies", home.open_profile, f"{prog.count()} of {prog.total()}", 60, 96),
                 Word("Your play", home.open_play, "", 60, 96), Word("Settings", home.open_settings, "", 60, 96)]
        if not IS_WEB:
            words.append(Word("Quit", home.ask_quit, "", 60, 96))
        self.form = Form(app, [*words, self.back])

    def update(self, dt):
        if not self.closing and self.time > 0.1 and self.input.pressed("pause"):
            self.input.consume()
            self.close()
        super().update(dt)
        pictures = self.home.pictures
        if pictures and self.today:                  # today's game shows itself while it is meant, once its picture is here
            pictures.ask(self.today)
            meant = self.today if not self.closing and self.form.focus == 0 and self.time > 0.35 else self.home.current.id
            if pictures.want != meant and meant in pictures.ready:
                pictures.choose(meant)

    def exit(self):
        super().exit()
        self.home._light()

    def layout(self, c, W, H):
        x = self.edge(W)
        words = self.form.widgets[:-1]
        for i, w in enumerate(words):
            w.x, w.y, w.w = x, H - 130 - 100 * (len(words) - i), min(900.0, W - 2 * x)


# ---------------------------------------------------------------------------- settings
class SettingsSheet(Sheet):
    """One list, top to bottom, so left and right only ever change what is chosen. Beside it stands what that does."""

    role = "settings"
    shade = (232, 176)
    sharp = (1.0, 1.0)

    def __init__(self, app):
        super().__init__(app)
        s = app.settings

        def setter(key):
            def f(v):
                s[key] = v
            return f

        def set_particles(v):
            s["particles"] = max(0.25, v)

        def set_graphics(v):
            app.set_quality(GRAPHICS[round(v * 3)])

        picture = []
        if app.engine is not None:
            now = GRAPHICS.index(s["graphics"]) if s["graphics"] in GRAPHICS else 0
            picture.append(Slider("3D detail", now / 3, set_graphics, step=1 / 3, fmt=lambda v: GRAPHICS[round(v * 3)].capitalize(),
                                  about="How fine the 3D games are drawn. Auto picks what suits this computer. Lower it if a game stutters."))
        if not IS_WEB:
            picture.append(Switch("Full screen", s["fullscreen"], app.set_fullscreen, "The F11 key does the same at any time."))
        picture += [Switch("Frame rate", s["show_fps"], setter("show_fps"), "Shows how many pictures a second you get. The F3 key does the same."),
                    Switch("Scanlines", s["crt"], setter("crt"), "The lines of an old television, over the flat games only.")]
        self.groups = [
            ("Sound", [Slider("Everything", s["master"], set_volume(app, "master"), fmt=hundred, about="How loud Arcadium is as a whole."),
                       Slider("Music", s["music"], set_volume(app, "music"), fmt=hundred, about="The launcher's theme, and the music of the games that have any."),
                       Slider("Effects", s["sfx"], set_volume(app, "sfx"), fmt=hundred, about="Everything that happens in a game: hits, drops, wins.")]),
            ("Picture", picture),
            ("Movement", [Switch("Calm motion", s["reduced_motion"], setter("reduced_motion"),
                                 "Nothing sways, slides or flickers that does not have to. Good if moving pictures make you unwell."),
                          Switch("Screen shake", s["screen_shake"], setter("screen_shake"), "The picture jolts when something hits hard."),
                          Slider("Particles", s["particles"], set_particles, step=0.25, fmt=lambda v: PARTICLE_LABELS.get(round(v, 2), "All"),
                                 about="How many sparks, splinters and drops fly about.")]),
            ("Progress", [Word("Start all progress again", self.confirm_reset, size=31, h=ROW_H)]),
        ]
        if self.over_game:                           # not with a run going on
            self.groups.pop()
        else:
            self.groups[-1][1][0].about = "Erases best scores, trophies, days in a row, unlocked levels and favourites. You are asked first."
        self.form = Form(app, [w for _name, ws in self.groups for w in ws] + [self.back])
        self.heads: list[tuple] = []

    def confirm_reset(self):
        from ..hub.routes import confirm_screen

        def do_reset():
            self.app.storage.reset()
            self.app.toasts.show("All progress starts again", theme.AMBER, "check")

        self.app.push(confirm_screen(self.app, "Start all progress again?",
                                     "Best scores, trophies, days in a row, unlocked levels and favourites will be erased. Settings are kept.",
                                     do_reset, "Start again"))

    def close(self, then=None):
        self.app.storage.save()
        super().close(then)

    def update(self, dt):
        # F11 and F3 work while the screen is open: keep their switches in step
        for w in self.form.widgets:
            if isinstance(w, Switch) and w.label in ("Full screen", "Frame rate"):
                w.value = bool(self.app.settings["fullscreen" if w.label == "Full screen" else "show_fps"])
        super().update(dt)

    def layout(self, c, W, H):
        x = self.edge(W)
        side = W >= WIDE
        wide = min(880.0, W - 2 * x - 560) if side else W - 2 * x - 24
        left = W - x - wide if side else x + 24
        rows = sum(len(ws) for _n, ws in self.groups)
        top, foot = (150.0, H - 44) if side else (290.0, H - 20)
        step = min(ROW_H, (foot - top - 62 * len(self.groups)) / rows)
        y, self.heads = top, []
        for name, ws in self.groups:
            self.heads.append((left, y + 46, name))
            y += 62
            for w in ws:
                w.x, w.y, w.w, w.h = left, y, wide, step
                y += step

    def draw_words(self, c, gfx, W, H, dx, a):
        x = self.edge(W)
        side = W >= WIDE
        title(c, "Settings", x + dx, 582 if side else 120, 560, a)
        now = self.form.focused
        about = getattr(now, "about", "")
        lines(c, kit.wrap(c, about, 430 if side else W - 2 * x, 29, lines=5), x + dx, 642 if side else 176, 29, a)
        if side:
            c.text(f"Arcadium {VERSION}", x + dx, H - 64, 24, kit.alpha(DIM, 0.8 * a))
        for hx, hy, name in self.heads:
            c.text(name, hx + dx, hy, 25, kit.alpha(LAMP, a), weight="medium")


# ---------------------------------------------------------------------------- today's game
def describe_day(day: _dt.date) -> str:
    return f"{day.strftime('%A')}, {day.day} {day.strftime('%B')}"


def time_to_midnight() -> str:
    now = _dt.datetime.now()
    tomorrow = _dt.datetime.combine(now.date() + _dt.timedelta(days=1), _dt.time())
    left = int((tomorrow - now).total_seconds())
    h, rem = divmod(left, 3600)
    return f"{h}h {rem // 60:02d}m" if h else f"{rem // 60}m"


class DailySheet(Sheet):
    """Today's game on its own picture, and below it the days before: each one's game, lit if it was played."""

    role = "daily"
    shade = (150, 20)
    STEP, TILE = 124.0, 104.0

    def __init__(self, app):
        super().__init__(app)
        self.ch = app.progress.challenge()
        self.info = by_id(self.ch.game_id) if self.ch else None
        played = bool(self.ch and app.progress.played_on(self.ch.day))
        self.play_btn = Button(0, 0, 0, 72, "Play again" if played else "Play", self.play, "primary", 32, ("Enter", "A"))
        self.play_btn.enabled = self.info is not None
        self.form = Form(app, [self.play_btn, self.back])

    def enter(self):
        super().enter()
        self._show(self.info.id if self.info else "")

    def _show(self, game: str) -> None:
        home = launcher(self.app)
        if home and home.pictures and game:
            home.pictures.choose(game)

    def update(self, dt):
        super().update(dt)
        home = launcher(self.app)
        if home and home.pictures and self.info and not self.closing and home.pictures.want != self.info.id:
            self._show(self.info.id)                 # (opened before the launcher had its pictures)

    def exit(self):
        """The launcher is as it was left: looking at today's game does not choose it."""
        super().exit()
        home = launcher(self.app)
        if home:
            home._light()

    def play(self):
        if self.info is None:
            return
        info, ch = self.info, self.ch
        below = self.app.stack[:-1]

        def go():
            for s in below[:0:-1]:                   # the menu this was opened from goes too
                if s.overlay and s in self.app.stack:
                    self.app.pop(s)
            self.app.launch(info, ch.mode, daily=ch)

        self.close(go)

    def standing(self) -> str:
        """What the player has done today and on the days before, in a sentence."""
        prog = self.app.progress
        entry = prog.day_entry(self.ch.key)
        current, longest = prog.streak(self.ch.day)
        out = []
        if entry and entry.get("game") == self.ch.game_id and entry.get("best") is not None:
            runs = entry.get("runs", 0)
            out.append(f"Today's best {self.info.fmt(entry['best'], self.ch.mode)} in {runs} run{'s' * (runs != 1)}")
        if current:
            out.append(f"{days(current)} in a row" + (f", {longest} at most" if longest > current else ""))
        return "".join(f"{v}. " for v in out).strip()

    def layout(self, c, W, H):
        self.play_btn.w = self.play_btn.width(c, self.form.device) + 88
        self.rows: list[str] = []
        if self.info is not None:
            told = f"Everyone gets the same deal today. The next game comes in {time_to_midnight()}."
            said = [v for v in (self.standing(), (f"{self.ch.mode}. " if self.ch.mode else "") + told) if v]
            self.rows = [r for v in said for r in kit.wrap(c, v, W - 2 * self.edge(W), 28, lines=2)][:3]
        flow([self.play_btn], self.edge(W), 690 + 30 * max(0, len(self.rows) - 1), W)

    def draw_gpu(self, gfx):
        home = launcher(self.app)
        if home and home.tiles is None:
            home.prepare(gfx)
        super().draw_gpu(gfx)

    def draw_words(self, c, gfx, W, H, dx, a):
        from ..core.progress import today

        x = self.edge(W)
        day = self.ch.day if self.ch else today()
        if self.info is None:
            title(c, "No game today", x + dx, 582, W - 2 * x, a)
            return
        c.gradient(0, H - 330, W, 330, (*SHADE, 0), (*SHADE, round(215 * self.dark)))           # under the days
        c.text(f"Today's game. {describe_day(day)}", x + dx, 582 - 112 - 4, 27, kit.alpha(LAMP, a), weight="medium")
        title(c, self.info.title, x + dx, 582, W - 2 * x, a, 112)
        lines(c, self.rows, x + dx, 634, 28, a, TEXT, 1.35)
        self._days(c, launcher(self.app), W, dx, a)

    def _days(self, c, home, W, dx, a):
        x, prog = self.edge(W), self.app.progress
        n = min(14, int((W - 2 * x + self.STEP - self.TILE) // self.STEP))
        for i in range(n):
            d = self.ch.day - _dt.timedelta(days=n - 1 - i)
            ch = prog.challenge(d)
            left, z, last = x + dx + i * self.STEP, self.TILE, i == n - 1
            played = prog.played_on(d)
            tone = 255 if played or last else 95
            if home and home.tiles and ch:
                c.sprite(home.tiles, ch.game_id, left + z / 2, 902, scale=z / 288, color=(tone, tone, tone, round(255 * a)))
            if last:
                c.rect(left - 6, 902 - z / 2 - 6, z + 12, z + 12, (0, 0, 0, 0), radius=z * 0.13 + 6, border=3.5, border_color=(255, 255, 255, round(255 * a)))
            word = "Today" if last else d.strftime("%a")
            lamp(c, left + 9, 990, 7, float(played), a)
            c.text(word, left + 26, 990, 25, kit.alpha(TEXT if last or played else DIM, a), weight="medium", anchor="middle")

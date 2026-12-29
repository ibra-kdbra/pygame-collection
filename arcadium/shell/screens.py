"""Engine versions of the screens every game shares: pause, results, how to play and confirm."""

from __future__ import annotations

import math
import random

from ..core.tween import clamp, out_cubic
from ..gfx import theme
from . import kit
from .kit import DIM, FAINT, TEXT
from .sheet import Sheet, eyebrow, paragraph
from .widgets import Button, Form


class PauseSheet(Sheet):
    role = "pause"
    W = 560.0

    def __init__(self, app, game):
        super().__init__(app)
        self.game = game
        extras = [tuple(a) for a in (game.pause_actions() or [])][:2]
        rows = [("Restart", "restart", self._closer(game.restart))]
        rows += [(label, icon, self._closer(fn)) for label, icon, fn in extras]
        rows += [("How to play", "help", self.show_help), ("Settings", "settings", self.show_settings),
                 ("Quit to menu", "home", self._closer(game.quit_to_menu))]
        bw = self.W - 96
        widgets = [Button(48, 168, bw, 76, "Resume", self.close, "primary", "play", 28)]
        y = 168 + 76 + 22
        for label, icon, fn in rows:
            widgets.append(Button(48, y, bw, 64, label, fn, "secondary", icon, 24))
            y += 64 + 12
        self.height = y + 36
        self.form = Form(app, widgets)

    def _closer(self, fn):
        return lambda: self.close(fn)

    def enter(self):
        super().enter()
        self.app.audio.play("open")

    def show_help(self):
        from ..hub.routes import help_screen

        self.app.push(help_screen(self.app, self.game.info))

    def show_settings(self):
        from ..hub.routes import settings_screen

        self.app.push(settings_screen(self.app))

    def update(self, dt):
        if not self.closing and self.input.pressed("pause") and not self.input.pressed("back"):
            self.input.consume()
            self.app.audio.play("back")
            self.close()
            return
        super().update(dt)

    def panel_size(self, W, H):
        return (self.W, self.height)

    def draw_content(self, c, gfx, x, y, w, h, a):
        c.text("Paused", x + w / 2, y + 84, 46, kit.alpha(TEXT, a), weight="bold", align="center")
        c.text(self.game.info.title, x + w / 2, y + 124, 22, kit.alpha(FAINT, a), align="center")
        super().draw_content(c, gfx, x, y, w, h, a)


class ResultsSheet(Sheet):
    role = "results"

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
        self.confetti: list[list[float]] = []
        self.daily = getattr(game, "daily", None)
        self.trophies = list(app.progress.this_run)
        self.daily_best = None
        if self.daily is not None:
            entry = app.progress.day_entry(self.daily.key)
            self.daily_best = entry.get("best") if entry else None
        buttons = []
        if next_action:
            buttons.append(Button(0, 0, 260, 76, next_label, lambda: self.close(next_action), "primary", "forward", 26))
            buttons.append(Button(0, 0, 200, 76, "Retry", lambda: self.close(game.restart), "secondary", "restart",
                                  24))
        else:
            buttons.append(Button(0, 0, 300, 76, "Play again", lambda: self.close(game.restart), "primary",
                                  "restart", 26))
        buttons.append(Button(0, 0, 200, 76, "Menu", lambda: self.close(game.quit_to_menu), "secondary", "home", 24))
        self.form = Form(app, buttons)
        self.W = 860.0
        self.lines = kit.wrap(app.engine.gfx.canvas, self.subtitle, self.W - 140, 22, lines=2)
        # top to bottom: heading, title, subtitle, score box, trophies, stats, buttons, key hints
        self.box_y = 172.0 + (40 if self.lines else 0) + 30 * max(0, len(self.lines) - 1)
        content = self.box_y + 190 + 30 + (52 if self.trophies else 0) + (120 if self.stats else 0)
        self.height = content + 76 + 96
        total = sum(b.w for b in buttons) + 16 * (len(buttons) - 1)
        bx = (self.W - total) / 2
        for b in buttons:
            b.x, b.y = bx, content
            bx += b.w + 16

    def enter(self):
        super().enter()
        self.app.audio.play("win" if self.won else "lose", 0.8)

    def on_back(self):
        self.close(self.game.quit_to_menu)

    def update(self, dt):
        self.count_t += dt
        target = self.score if isinstance(self.score, int | float) else 0
        k = clamp((self.count_t - 0.25) / 0.9)
        self.shown_score = target * out_cubic(k)
        if k >= 1 and self.new_best and not self.celebrated:
            self.celebrated = True
            self.app.audio.play("powerup")
            self._burst()
        for p in self.confetti:
            p[2] *= math.exp(-1.2 * dt)
            p[3] = p[3] * math.exp(-1.2 * dt) + 900 * dt
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[4] += p[5] * dt
            p[6] -= dt
        self.confetti = [p for p in self.confetti if p[6] > 0]
        if not self.closing and self.input.pressed("restart"):
            self.input.consume()
            self.close(self.game.restart)
            return
        super().update(dt)

    def _burst(self):
        if self.app.settings["reduced_motion"]:
            return
        colors = [kit.ACCENT, theme.AMBER, TEXT, theme.PINK, theme.CYAN]
        n = int(70 * max(0.25, float(self.app.settings["particles"])))
        for side in (-1, 1):
            for _ in range(n // 2):
                ang = -math.pi / 2 + side * random.uniform(0.15, 0.9)
                sp = random.uniform(500, 1300)
                self.confetti.append([side * 220.0, -120.0, math.cos(ang) * sp, math.sin(ang) * sp,
                                      random.uniform(0, math.tau), random.uniform(-9, 9), random.uniform(1.2, 2.2),
                                      random.uniform(9, 16), float(random.randrange(len(colors)))])
        self._colors = colors

    def panel_size(self, W, H):
        return (self.W, self.height)

    def draw_content(self, c, gfx, x, y, w, h, a):
        cx = x + w / 2
        yy = y + 66
        if self.daily is not None:
            eyebrow(c, f"Daily challenge  ·  {self.info.title}", cx, yy, a, kit.ACCENT, align="center")
        else:
            eyebrow(c, self.info.title, cx, yy, a, align="center")
        yy += 66
        size = kit.fit_text(c, self.title, w - 120, 52, "bold", 30)
        c.text(self.title, cx, yy, size, kit.alpha(TEXT, a), weight="bold", align="center")
        yy += 22
        for i, line in enumerate(self.lines):
            c.text(line, cx, yy + 26 + 30 * i, 22, kit.alpha(DIM, a), align="center")
        # the score
        bx, by, bw, bh = x + 56, y + self.box_y, w - 112, 190
        c.rect(bx, by, bw, bh, (255, 255, 255, int(16 * a)), radius=24)
        c.text(getattr(self.game, "result_label", "") or self.info.score_label, cx, by + 44, 21, kit.alpha(DIM, a), align="center")
        if isinstance(self.score, int | float):
            shown = self.shown_score if isinstance(self.score, float) else int(round(self.shown_score))
            label = self.info.fmt(shown if self.count_t < 1.2 and self.info.counts_up else self.score, self.mode)
        else:
            label = str(self.score)
        ssize = kit.fit_text(c, label, bw - 60, 78, "bold", 30)
        c.text(label, cx, by + 120, ssize, kit.alpha(TEXT, a), weight="bold", align="center")
        foot = by + bh - 32
        if self.new_best and self.celebrated:
            tw = c.measure("NEW BEST", 18, "bold", tracking=0.08) + 36
            c.rect(cx - tw / 2, foot - 17, tw, 34, kit.alpha(kit.ACCENT, a), radius=17)
            c.text("NEW BEST", cx, foot, 18, kit.alpha(kit.INK, a), weight="bold", align="center", anchor="middle",
                   tracking=0.08)
        elif self.daily is not None and self.daily_best is not None:
            c.text(f"Today's best  {self.info.fmt(self.daily_best, self.mode)}", cx, foot, 21, kit.alpha(FAINT, a),
                   align="center", anchor="middle")
        elif self.best_value is not None:
            c.text(f"Best  {self.info.fmt(self.best_value, self.mode)}", cx, foot, 21, kit.alpha(FAINT, a),
                   align="center", anchor="middle")
        yy = by + bh + 30
        if self.trophies:
            if len(self.trophies) == 1:
                line = f"Trophy unlocked: {self.trophies[0][0]}"
            else:
                line = f"{len(self.trophies)} trophies unlocked: " + ", ".join(t for t, _ in self.trophies[:3])
            line = kit.wrap(c, line, w - 180, 22, lines=1)[0]
            tw = c.measure(line, 22) + 40
            gfx.icons.draw(c, "trophy", cx - tw / 2 + 12, yy + 12, 26, kit.alpha(kit.ACCENT, a))
            c.text(line, cx - tw / 2 + 40, yy + 12, 22, kit.alpha(DIM, a), anchor="middle")
            yy += 52
        if self.stats:
            n = len(self.stats)
            cell = (w - 112) / n
            for i, (lab, val) in enumerate(self.stats):
                ccx = x + 56 + cell * i + cell / 2
                if i:
                    c.rect(x + 56 + cell * i, yy + 8, 1.5, 76, (255, 255, 255, int(26 * a)))
                vs = kit.fit_text(c, str(val), cell - 24, 32, "semibold", 18)
                c.text(str(val), ccx, yy + 40, vs, kit.alpha(TEXT, a), weight="semibold", align="center")
                c.text(str(lab), ccx, yy + 76, 19, kit.alpha(FAINT, a), align="center")
            yy += 120
        super().draw_content(c, gfx, x, y, w, h, a)
        dev = self.input.last_device
        hints = [("R", "Retry"), ("Esc", "Menu")] if dev == "keyboard" else (
            [("A", "Select"), ("B", "Menu")] if dev == "gamepad" else [])
        if hints:
            total = sum(c.measure(k, 16, "semibold") + c.measure(lab, 18) + 64 for k, lab in hints)
            hx = cx - total / 2
            for k, lab in hints:
                hx += kit.keycap(c, hx, y + h - 50, k, lab, 18)
        # confetti, from the middle of the panel
        for px, py, _vx, _vy, rot, _spin, life, size, ci in self.confetti:
            col = self._colors[int(ci)]
            fade = min(1.0, life / 0.4)
            c.rect(cx + px - size / 2, y + h * 0.42 + py - size * 0.3, size, size * 0.6,
                   kit.alpha(col, a * fade), radius=2, rotation=rot)


class HelpSheet(Sheet):
    """How to play. Shown automatically the first time a game is opened."""

    role = "help"

    def __init__(self, app, info, blur=True, start_prompt=False):
        super().__init__(app)
        self.info = info
        self.start_prompt = start_prompt
        self.controls = list(info.controls[:8])
        self.W = 1000.0
        label = "Let's play" if start_prompt else "Got it"
        self.button = Button(0, 0, 280, 76, label, self.close, "primary", "play" if start_prompt else "check", 26)
        self.form = Form(app, [self.button])
        self._lines = None

    def update(self, dt):
        if not self.closing and self.start_prompt and self.time > 0.3 and self.input.pressed("action"):
            self.input.consume()
            self.close()
            return
        super().update(dt)

    def prepare(self, c):
        self._measure(c)

    def _measure(self, c):
        if self._lines is None:
            self._lines = kit.wrap(c, self.info.description, self.W - 160, 23, lines=9)
        return self._lines

    def panel_size(self, W, H):
        n = len(self._lines) if self._lines is not None else 5
        h = 196 + n * 23 * 1.45 + 36 + len(self.controls) * 66 + 150
        return (self.W, min(H - 60, h))

    def draw_content(self, c, gfx, x, y, w, h, a):
        lines = self._measure(c)
        cx = x + w / 2
        eyebrow(c, "How to play", cx, y + 62, a, align="center")
        size = kit.fit_text(c, self.info.title, w - 160, 46, "bold", 28)
        c.text(self.info.title, cx, y + 128, size, kit.alpha(TEXT, a), weight="bold", align="center")
        yy = y + 160
        step = 23 * 1.45
        for i, line in enumerate(lines):
            c.text(line, cx, yy + 23 + i * step, 23, kit.alpha(DIM, a), align="center")
        yy += len(lines) * step + 36
        for i, (key, action) in enumerate(self.controls):
            rx, rw = x + 80, w - 160
            cy = yy + 30
            if i:
                c.rect(rx, yy - 3, rw, 1.2, (255, 255, 255, int(22 * a)))
            ks = kit.fit_text(c, key, rw * 0.5, 20, "semibold", 14)
            kw = c.measure(key, ks, "semibold") + 32
            c.rect(rx + rw - kw, cy - 20, kw, 40, (255, 255, 255, int(30 * a)), radius=10, border=1,
                   border_color=(255, 255, 255, int(40 * a)))
            c.text(key, rx + rw - kw / 2, cy, ks, kit.alpha(TEXT, a), weight="semibold", align="center",
                   anchor="middle")
            line = kit.wrap(c, action, rw - kw - 32, 23, lines=1)
            c.text(line[0] if line else "", rx, cy, 23, kit.alpha(TEXT, a), anchor="middle")
            yy += 66
        self.button.x = (w - self.button.w) / 2
        self.button.y = h - 76 - 40
        super().draw_content(c, gfx, x, y, w, h, a)


class ConfirmSheet(Sheet):
    role = "confirm"

    def __init__(self, app, title, message, on_yes, yes_label="Confirm", danger=True):
        super().__init__(app)
        self.title = title
        self.message = message
        self.W, self.H = 720.0, 360.0
        cancel = Button(0, 0, 220, 72, "Cancel", self.close, "secondary", None, 24)
        yes = Button(0, 0, 220, 72, yes_label, lambda: self.close(on_yes), "danger" if danger else "primary", None,
                     24)
        cancel.x, yes.x = self.W / 2 - 220 - 8, self.W / 2 + 8
        self.buttons = (cancel, yes)
        self.form = Form(app, [cancel, yes], focus=0)
        self._lines = None

    def prepare(self, c):
        if self._lines is None:
            self._lines = len(kit.wrap(c, self.message, self.W - 128, 22, lines=3))
            self.H = 140 + self._lines * 32 + 48 + 72 + 44
            for b in self.buttons:
                b.y = self.H - 72 - 44

    def panel_size(self, W, H):
        return (self.W, self.H)

    def draw_content(self, c, gfx, x, y, w, h, a):
        cx = x + w / 2
        size = kit.fit_text(c, self.title, w - 100, 36, "bold", 24)
        c.text(self.title, cx, y + 84, size, kit.alpha(TEXT, a), weight="bold", align="center")
        paragraph(c, self.message, x + 64, y + 108, w - 128, 22, DIM, a, lines=3, align="center")
        super().draw_content(c, gfx, x, y, w, h, a)

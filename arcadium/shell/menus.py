"""Engine versions of the launcher's menus: settings, the daily challenge and the profile with trophies."""

from __future__ import annotations

import datetime as _dt

import pygame

from ..config import IS_WEB, VERSION
from ..core.progress import META_ID, meta_achievements
from ..games.base import by_id, discover
from ..gfx import theme
from . import kit
from .brand import DIM, FAINT, INK, LAMP, TEXT
from .kit import damp
from .sheet import Sheet, eyebrow
from .widgets import ROW_H, Button, Form, Line, Slider, Switch

GRAPHICS = ("auto", "low", "medium", "high")
PARTICLE_LABELS = {0.25: "Low", 0.5: "Medium", 0.75: "High"}


# ---------------------------------------------------------------------------- the menu
class MenuSheet(Sheet):
    """Everything that is not a game, behind one word in the corner."""

    role = "menu"
    W, H = 620.0, 540.0

    def __init__(self, app, home):
        super().__init__(app)
        prog = app.progress
        ch = prog.challenge()
        info = by_id(ch.game_id) if ch else None
        today = "" if info is None else f"{info.title}, played" if prog.played_on(ch.day) else info.title
        lines = [("Today's game", home.open_daily, today), ("Trophies", home.open_profile, f"{prog.count()} of {prog.total()}"),
                 ("Settings", home.open_settings, "")]
        if not IS_WEB:
            lines.append(("Quit", home.ask_quit, ""))
        self.H = 152 + 88 * len(lines) + 28
        self.form = Form(app, [Line(28, 132 + 88 * i, self.W - 56, label, self._then(act), note) for i, (label, act, note) in enumerate(lines)])

    def _then(self, act):
        return lambda: self.close(act)

    def update(self, dt):
        if not self.closing and self.time > 0.1 and self.input.pressed("pause"):
            self.input.consume()
            self.close()
        super().update(dt)

    def panel_size(self, W, H):
        return (self.W, self.H)

    def panel_rect(self, W, H):
        _x, y, w, h = super().panel_rect(W, H)
        return (W - 112 - w, y - (H - h) / 2 + 112, w, h)

    def draw_content(self, c, gfx, x, y, w, h, a):
        c.text("Menu", x + 56, y + 84, 44, kit.alpha(TEXT, a), weight="semibold")
        super().draw_content(c, gfx, x, y, w, h, a)


# ---------------------------------------------------------------------------- settings
class SettingsSheet(Sheet):
    role = "settings"
    W, H = 1400.0, 800.0

    def __init__(self, app):
        super().__init__(app)
        s, a = app.settings, app.audio
        pad, gap = 48.0, 40.0
        col = (self.W - pad * 2 - gap) / 2
        lx, rx = pad, pad + col + gap
        step = ROW_H

        def vol(key):
            def f(v):
                s[key] = v
                a.apply_volumes()
            return f

        def setter(key):
            def f(v):
                s[key] = v
            return f

        def set_particles(v):
            s["particles"] = max(0.25, v)

        def set_graphics(v):
            app.set_quality(GRAPHICS[round(v * 3)])

        top = 180.0
        hundred = lambda v: f"{round(v * 100)}"  # noqa: E731
        widgets = [
            Slider(lx, top, col, "Everything", s["master"], vol("master"), fmt=hundred),
            Slider(lx, top + step, col, "Music", s["music"], vol("music"), fmt=hundred),
            Slider(lx, top + step * 2, col, "Effects", s["sfx"], vol("sfx"), fmt=hundred),
            Switch(rx, top, col, "Screen shake", s["screen_shake"], setter("screen_shake")),
            Slider(rx, top + step, col, "Particles", s["particles"], set_particles, step=0.25,
                   fmt=lambda v: PARTICLE_LABELS.get(round(v, 2), "All")),
            Switch(rx, top + step * 2, col, "Calm motion", s["reduced_motion"], setter("reduced_motion")),
            Switch(rx, top + step * 3, col, "Scanlines", s["crt"], setter("crt"), note="Over the flat games"),
        ]
        dy = top + step * 3 + 74
        self.heads = [(lx + 24, top - 28, "Sound"), (rx + 24, top - 28, "Movement"), (lx + 24, dy - 28, "Picture")]
        if app.engine is not None:
            now = GRAPHICS.index(s["graphics"]) if s["graphics"] in GRAPHICS else 0
            widgets.append(Slider(lx, dy, col, "3D detail", now / 3, set_graphics, step=1 / 3,
                                  fmt=lambda v: GRAPHICS[round(v * 3)].capitalize()))
            dy += step
        if not IS_WEB:
            widgets.append(Switch(lx, dy, col, "Full screen", s["fullscreen"], app.set_fullscreen, note="F11"))
            dy += step
        widgets.append(Switch(lx, dy, col, "Frame rate", s["show_fps"], setter("show_fps"), note="F3"))
        widgets.append(Button(rx + 24, self.H - 196, 330, 64, "Start all progress again", self.confirm_reset, "danger", None, 22))
        self.done = Button(rx + col - 230, self.H - 112, 230, 72, "Done", self.close, "primary", None, 28)
        widgets.append(self.done)
        self.form = Form(app, widgets)

    def confirm_reset(self):
        from ..hub.routes import confirm_screen

        def do_reset():
            self.app.storage.reset()
            self.app.toasts.show("All progress starts again", theme.AMBER, "check")

        self.app.push(confirm_screen(self.app, "Start all progress again?",
                                     "Best scores, unlocked levels and favourites will be erased. Settings are kept.",
                                     do_reset, "Start again"))

    def close(self, then=None):
        self.app.storage.save()
        super().close(then)

    def update(self, dt):
        # F11 and F3 work while the panel is open: keep their switches in step
        for w in self.form.widgets:
            if isinstance(w, Switch) and w.label in ("Full screen", "Frame rate"):
                w.value = bool(self.app.settings["fullscreen" if w.label == "Full screen" else "show_fps"])
        super().update(dt)

    def panel_size(self, W, H):
        return (self.W, self.H)

    def draw_content(self, c, gfx, x, y, w, h, a):
        c.text("Settings", x + 72, y + 92, 62, kit.alpha(TEXT, a), weight="semibold")
        c.text(f"Arcadium {VERSION}", x + w - 72, y + 80, 20, kit.alpha(FAINT, a), align="right")
        for hx, hy, label in self.heads:
            eyebrow(c, label, x + hx, y + hy, a)
        super().draw_content(c, gfx, x, y, w, h, a)


# ---------------------------------------------------------------------------- daily challenge
def describe_day(day: _dt.date) -> str:
    return f"{day.strftime('%A')}, {day.day} {day.strftime('%B')}"


def time_to_midnight() -> str:
    now = _dt.datetime.now()
    tomorrow = _dt.datetime.combine(now.date() + _dt.timedelta(days=1), _dt.time())
    left = int((tomorrow - now).total_seconds())
    h, rem = divmod(left, 3600)
    return f"{h}h {rem // 60:02d}m" if h else f"{rem // 60}m"


class DailySheet(Sheet):
    """Today's game. In the launcher it stands beside the words, over that game's picture."""

    role = "daily"
    beside = True
    W, H = 1000.0, 880.0

    def __init__(self, app):
        super().__init__(app)
        self.ch = app.progress.challenge()
        self.info = by_id(self.ch.game_id) if self.ch else None
        played = bool(self.ch and app.progress.played_on(self.ch.day))
        self.play_btn = Button(56, self.H - 76 - 48, 300, 76, "Play again" if played else "Play", self.play, "primary", "play", 28)
        self.close_btn = Button(56 + 300 + 16, self.H - 76 - 48, 190, 76, "Close", self.close, "secondary", None, 24)
        self.play_btn.enabled = self.info is not None
        self.form = Form(app, [self.play_btn, self.close_btn])

    def enter(self):
        super().enter()
        home = self.app.stack[0]
        if self.info is not None and hasattr(home, "select"):
            home.select(self.info.id)

    def play(self):
        if self.info is None:
            return
        info, ch = self.info, self.ch

        def go():
            self.app.launch(info, ch.mode, daily=ch)

        self.close(go)

    def panel_size(self, W, H):
        return (self.W, self.H)

    def draw_content(self, c, gfx, x, y, w, h, a):
        from ..core.progress import today

        x0 = x + 56
        day = self.ch.day if self.ch else today()
        eyebrow(c, f"Today's game, {describe_day(day)}", x0, y + 62, a)
        c.text(f"The next one in {time_to_midnight()}", x + w - 56, y + 70, 20, kit.alpha(FAINT, a), align="right")
        if self.info is None:
            c.text("There is no game for today.", x0, y + 200, 24, kit.alpha(DIM, a))
            super().draw_content(c, gfx, x, y, w, h, a)
            return
        info = self.info
        c.text(info.title, x0, y + 142, kit.fit_text(c, info.title, w - 112, 62, "semibold", 24), kit.alpha(TEXT, a), weight="semibold")
        line = info.tagline.rstrip(".") + (f". Mode: {self.ch.mode}" if self.ch.mode else "")
        c.text(line, x0, y + 188, kit.fit_text(c, line, w - 112, 25, "regular", 16), kit.alpha(DIM, a))
        self._draw_stats(c, gfx, x0, y + 226, w - 112, a)
        super().draw_content(c, gfx, x, y, w, h, a)

    def _draw_stats(self, c, gfx, x, y, w, a):
        prog = self.app.progress
        info = self.info
        entry = prog.day_entry(self.ch.key)
        if entry and entry.get("game") != self.ch.game_id:
            entry = None
        card = (*TEXT, int(16 * a))
        c.rect(x, y, w, 136, card, radius=20)
        eyebrow(c, "Today's best", x + 28, y + 38, a)
        if entry and entry.get("best") is not None:
            value = info.fmt(entry["best"], self.ch.mode)
            vs = kit.fit_text(c, value, w - 200, 46, "semibold", 24)
            c.text(value, x + 28, y + 100, vs, kit.alpha(TEXT, a), weight="semibold")
            runs = entry.get("runs", 0)
            c.text(f"{runs} run{'s' if runs != 1 else ''}", x + w - 28, y + 96, 20, kit.alpha(FAINT, a),
                   align="right")
        else:
            c.text("Not played yet", x + 28, y + 96, 26, kit.alpha(DIM, a))
        current, longest = prog.streak(self.ch.day)
        half = (w - 16) / 2
        for i, (label, value) in enumerate((("Days in a row", current), ("Longest", longest))):
            bx = x + i * (half + 16)
            by = y + 136 + 16
            c.rect(bx, by, half, 120, card, radius=20)
            eyebrow(c, label, bx + 24, by + 36, a)
            lit = i == 0 and current > 0
            tx = bx + 24
            if lit:
                gfx.icons.draw(c, "flame", bx + 40, by + 82, 32, kit.alpha(LAMP, a))
                tx += 40
            c.text(f"{value} day{'s' if value != 1 else ''}", tx, by + 82, 28,
                   kit.alpha(TEXT if value else DIM, a), weight="semibold", anchor="middle")
        yy = y + 136 + 16 + 120 + 52
        eyebrow(c, "The last 14 days", x + 4, yy, a)
        yy += 46
        step = w / 14
        for i in range(14):
            d = self.ch.day - _dt.timedelta(days=13 - i)
            cx = x + step * i + step / 2
            played = prog.played_on(d)
            c.circle(cx, yy, 12, kit.alpha(LAMP if played else (66, 69, 82), a))
            if i == 13:
                c.ring(cx, yy, 18, 2.5, kit.alpha(TEXT, a))
            c.text(d.strftime("%a")[0], cx, yy + 40, 18, kit.alpha(DIM if i == 13 else FAINT, a), align="center",
                   anchor="middle")
        lines = kit.wrap(c, "Everyone who plays today gets the same game, dealt the same way.", w, 20, lines=2)
        for j, line in enumerate(lines):
            c.text(line, x, yy + 92 + j * 28, 20, kit.alpha(FAINT, a))


# ---------------------------------------------------------------------------- profile and trophies
def fmt_duration(seconds: float) -> str:
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    return f"{seconds // 3600}h {seconds % 3600 // 60:02d}m"


def fmt_date(ts: int) -> str:
    d = _dt.datetime.fromtimestamp(ts)
    return f"{d.day} {d.strftime('%b')}"


TABS = ("Trophies", "Your play")
CARD_H, CARD_GAP, HEAD_H = 96.0, 14.0, 70.0


class ProfileSheet(Sheet):
    role = "profile"
    W, H = 1440.0, 920.0
    PAD = 56.0

    def __init__(self, app, tab: int = 0):
        super().__init__(app)
        self.tab = tab
        self.games = discover()
        self.scroll = 0.0
        self.scroll_target = 0.0
        self.tab_x = None
        self._tab_rects: list[tuple] = []
        self._layout = None

    # ------------------------------------------------------------------ data
    def _stats(self):
        st = self.app.storage
        played = [g for g in self.games if st.plays(g.id) > 0]
        total_time, runs, rows = 0.0, 0, []
        for g in self.games:
            e = st.game(g.id)
            t = e.get("time", 0)
            t = float(t) if isinstance(t, int | float) and not isinstance(t, bool) else 0.0
            r = e.get("runs", 0)
            r = r if isinstance(r, int) and not isinstance(r, bool) else 0
            total_time += t
            runs += r
            if t > 0:
                rows.append((t, st.plays(g.id), g))
        rows.sort(key=lambda row: -row[0])
        return played, total_time, runs, rows[:5]

    def _trophy_layout(self, width: float):
        items, y = [], 0.0
        col_w = (width - CARD_GAP) / 2
        sections = [(None, meta_achievements())] + [(g, g.achievements) for g in self.games if g.achievements]
        for info, achs in sections:
            items.append(("head", info, achs, 0.0, y))
            y += HEAD_H
            for i, ach in enumerate(achs):
                col, row = i % 2, i // 2
                items.append(("card", info, ach, col * (col_w + CARD_GAP), y + row * (CARD_H + CARD_GAP)))
            y += ((len(achs) + 1) // 2) * (CARD_H + CARD_GAP) + 22
        return items, y, col_w

    def _view(self, x, y, w, h):
        return (x + self.PAD, y + 262, w - self.PAD * 2, h - 262 - 76)

    # ------------------------------------------------------------------ input
    def _set_tab(self, index: int):
        index %= len(TABS)
        if index != self.tab:
            self.tab = index
            self.scroll = self.scroll_target = 0.0

    def update(self, dt):
        super().update(dt)
        if self.closing:
            return
        inp = self.input
        if inp.pressed("tab_prev") or inp.key_pressed(pygame.K_LEFT):
            self._set_tab(self.tab - 1)
        if inp.pressed("tab_next") or inp.key_pressed(pygame.K_RIGHT):
            self._set_tab(self.tab + 1)
        if inp.clicked(1):
            mx, my = inp.mouse_pos
            for i, (tx, ty, tw, th) in enumerate(self._tab_rects):
                if tx <= mx <= tx + tw and ty <= my <= ty + th:
                    inp.consume()
                    self._set_tab(i)
        if self.tab == 0:
            step = 1 if inp.nav("down") else (-1 if inp.nav("up") else 0)
            self.scroll_target += step * (CARD_H + CARD_GAP) - inp.wheel * 90
            if self._layout is not None:
                _items, total, _cw, view_h, _vw = self._layout
                self.scroll_target = max(0.0, min(self.scroll_target, max(0.0, total - view_h)))
        self.scroll = damp(self.scroll, self.scroll_target, 14, dt)

    # ------------------------------------------------------------------ drawing
    def panel_size(self, W, H):
        return (min(self.W, W - 80), min(self.H, H - 60))

    def draw_content(self, c, gfx, x, y, w, h, a):
        x0 = x + self.PAD
        c.text(TABS[self.tab], x0, y + 96, 58, kit.alpha(TEXT, a), weight="semibold")
        # tabs: a segmented control with a sliding highlight
        self._tab_rects = []
        tx, ty, th = x0, y + 130, 56.0
        widths = [c.measure(t, 22, "semibold") + 56 for t in TABS]
        c.rect(tx, ty, sum(widths) + 8, th + 8, (*TEXT, int(16 * a)), radius=(th + 8) / 2)
        cx = tx + 4
        for tw in widths:
            self._tab_rects.append((cx, ty + 4, tw, th))
            cx += tw
        cur = self._tab_rects[self.tab]
        if self.tab_x is None:
            self.tab_x = cur[0]
        self.tab_x = damp(self.tab_x, cur[0], 18, 1 / 60)
        c.rect(self.tab_x, ty + 4, cur[2], th, kit.alpha(LAMP, a), radius=th / 2)
        for i, (rx, ry, rw, rh) in enumerate(self._tab_rects):
            c.text(TABS[i], rx + rw / 2, ry + rh / 2, 22, kit.alpha(INK if i == self.tab else DIM, a),
                   weight="semibold", align="center", anchor="middle")
        (self._trophies if self.tab == 0 else self._overview)(c, gfx, x, y, w, h, a)
        if self.input.last_device in ("keyboard", "gamepad"):
            hints = [("Q E", "Tabs"), ("Esc", "Close")] if self.tab == 1 else [
                ("Q E", "Tabs"), ("↑ ↓", "Scroll"), ("Esc", "Close")]
            hx = x + w - self.PAD - 120 * len(hints) - 40
            for key, lab in hints:
                hx += kit.keycap(c, hx, y + h - 56, key, lab, 18, TEXT, DIM)

    def _overview(self, c, gfx, x, y, w, h, a):
        x0 = x + self.PAD
        played, total_time, runs, top = self._stats()
        current, _longest = self.app.progress.streak()
        tiles = [("Time played", fmt_duration(total_time)), ("Games played", f"{len(played)} / {len(self.games)}"),
                 ("Runs", f"{runs:,}"), ("Trophies", f"{self.app.progress.count()}"),
                 ("Days in a row", f"{current} day{'s' if current != 1 else ''}")]
        n = len(tiles)
        tw = (w - self.PAD * 2 - 16 * (n - 1)) / n
        ty = y + 226
        for i, (label, value) in enumerate(tiles):
            bx = x0 + i * (tw + 16)
            c.rect(bx, ty, tw, 124, (*TEXT, int(16 * a)), radius=20)
            eyebrow(c, label, bx + 24, ty + 36, a)
            vs = kit.fit_text(c, value, tw - 48, 38, "semibold", 22)
            c.text(value, bx + 24, ty + 94, vs, kit.alpha(TEXT, a), weight="semibold")
        ly = ty + 124 + 60
        col = (w - self.PAD * 2 - 48) / 2
        eyebrow(c, "Most played", x0 + 4, ly, a)
        rows = ly + 28
        if not top:
            c.text("Play a few games and they will show up here.", x0, rows + 40, 21, kit.alpha(DIM, a))
        for t, plays, g in top:
            c.rect(x0, rows, col, 64, (*TEXT, int(14 * a)), radius=16)
            cat = theme.CATEGORIES.get(g.category, ("", DIM))
            c.circle(x0 + 26, rows + 32, 6, kit.alpha(cat[1], a))
            name = kit.wrap(c, g.title, col - 260, 23, lines=1)
            c.text(name[0] if name else "", x0 + 46, rows + 32, 23, kit.alpha(TEXT, a), anchor="middle")
            c.text(f"{plays} play{'s' if plays != 1 else ''}", x0 + col - 120, rows + 32, 19, kit.alpha(FAINT, a),
                   align="right", anchor="middle")
            c.text(fmt_duration(t), x0 + col - 24, rows + 32, 21, kit.alpha(DIM, a), align="right", anchor="middle")
            rows += 74
        rx = x0 + col + 48
        eyebrow(c, "Recent bests", rx + 4, ly, a)
        rows = ly + 28
        recent = self.app.progress.recent_bests()[:5]
        if not recent:
            c.text("New personal bests will be listed here.", rx, rows + 40, 21, kit.alpha(DIM, a))
        for gid, mode, score, ts in recent:
            g = by_id(gid)
            if g is None:
                continue
            c.rect(rx, rows, col, 64, (*TEXT, int(14 * a)), radius=16)
            name = g.title + (f"  ·  {mode}" if mode else "")
            name = kit.wrap(c, name, col - 280, 23, lines=1)
            c.text(name[0] if name else "", rx + 24, rows + 32, 23, kit.alpha(TEXT, a), anchor="middle")
            value = g.fmt(score, mode) if isinstance(score, int | float) else str(score)
            vs = kit.fit_text(c, value, 150, 23, "semibold", 15)
            c.text(value, rx + col - 100, rows + 32, vs, kit.alpha(TEXT, a), weight="semibold", align="right",
                   anchor="middle")
            if isinstance(ts, int):
                c.text(fmt_date(ts), rx + col - 24, rows + 32, 19, kit.alpha(FAINT, a), align="right",
                       anchor="middle")
            rows += 74

    def _trophies(self, c, gfx, x, y, w, h, a):
        vx, vy, vw, vh = self._view(x, y, w, h)
        got, total = self.app.progress.count(), self.app.progress.total()
        by = y + 226
        c.text(f"{got} of {total} earned", vx, by, 21, kit.alpha(DIM, a), anchor="middle")
        bx = vx + 200
        c.rect(bx, by - 4, vw - 200, 8, (*TEXT, int(30 * a)), radius=4)
        c.rect(bx, by - 4, max(8.0, (vw - 200) * got / max(1, total)), 8, kit.alpha(LAMP, a), radius=4)
        if self._layout is None or self._layout[3] != vh or abs(self._layout[4] - vw) > 0.5:
            items, height, col_w = self._trophy_layout(vw)
            self._layout = (items, height, col_w, vh, vw)
        items, height, col_w, _vh, _vw = self._layout
        oy = vy - self.scroll
        with c.clip(vx - 8, vy, vw + 16, vh):
            for kind, info, data, ix, iy in items:
                top = oy + iy
                if top > vy + vh or top + (HEAD_H if kind == "head" else CARD_H) < vy:
                    continue
                gid = info.id if info is not None else META_ID
                earned = self.app.progress.earned(gid)
                if kind == "head":
                    title = info.title if info is not None else "Arcadium"
                    c.text(title, vx + ix, top + 42, 28, kit.alpha(TEXT, a), weight="semibold")
                    n = sum(1 for ach in data if ach.id in earned)
                    c.text(f"{n} of {len(data)}", vx + vw, top + 38, 20, kit.alpha(FAINT, a), align="right")
                else:
                    self._card(c, gfx, vx + ix, top, col_w, data, earned.get(data.id), a)
        if height > vh:
            frac = vh / height
            bh = max(40.0, vh * frac)
            sy = vy + (vh - bh) * (self.scroll / max(1.0, height - vh))
            c.rect(vx + vw + 18, sy, 6, bh, (*TEXT, int(50 * a)), radius=3)

    def _card(self, c, gfx, x, y, w, ach, when, a):
        earned = when is not None
        c.rect(x, y, w, CARD_H, (*TEXT, int((18 if earned else 9) * a)), radius=18)
        cx, cy = x + 52, y + CARD_H / 2
        if earned:
            c.circle(cx, cy, 28, kit.alpha(LAMP, a))
            gfx.icons.draw(c, "trophy", cx, cy, 30, kit.alpha(INK, a))
        else:
            c.circle(cx, cy, 28, (*TEXT, int(26 * a)))
            gfx.icons.draw(c, "lock", cx, cy, 24, kit.alpha(FAINT, a))
        hidden = ach.secret and not earned
        title = "Hidden trophy" if hidden else ach.title
        desc = "Keep playing to discover it." if hidden else ach.description
        tx = x + 100
        right = x + w - (110 if earned else 24)
        t = kit.wrap(c, title, right - tx, 23, "semibold", lines=1)
        d = kit.wrap(c, desc, right - tx, 19, lines=1)
        c.text(t[0] if t else "", tx, y + 38, 23, kit.alpha(TEXT if earned else DIM, a), weight="semibold")
        c.text(d[0] if d else "", tx, y + 70, 19, kit.alpha(FAINT, a))
        if earned:
            c.text(fmt_date(when), x + w - 24, y + 36, 18, kit.alpha(FAINT, a), align="right")

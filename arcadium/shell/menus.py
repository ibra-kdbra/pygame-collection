"""Engine versions of the launcher's menus: settings, the daily challenge and the profile with trophies."""

from __future__ import annotations

import datetime as _dt
import time

import pygame

from ..config import IS_WEB, VERSION
from ..core.progress import META_ID, meta_achievements
from ..games.base import by_id, discover
from ..gfx import theme
from . import kit
from .kit import DIM, FAINT, TEXT, damp
from .sheet import Sheet, eyebrow
from .widgets import ROW_H, Button, Form, Slider, Switch

GRAPHICS = ("auto", "low", "medium", "high")
PARTICLE_LABELS = {0.25: "Low", 0.5: "Medium", 0.75: "High"}


# ---------------------------------------------------------------------------- settings
class SettingsSheet(Sheet):
    role = "settings"
    W, H = 1280.0, 890.0

    def __init__(self, app):
        super().__init__(app)
        s, a = app.settings, app.audio
        pad, gap = 56.0, 48.0
        col = (self.W - pad * 2 - gap) / 2
        lx, rx = pad, pad + col + gap
        step = ROW_H + 10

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

        top = 178.0
        self.heads = [(lx, top - 26, "Audio"), (rx, top - 26, "Motion and effects")]
        widgets = [
            Slider(lx, top, col, "Master", s["master"], vol("master")),
            Slider(lx, top + step, col, "Music", s["music"], vol("music")),
            Slider(lx, top + step * 2, col, "Effects", s["sfx"], vol("sfx")),
            Switch(rx, top, col, "Screen shake", s["screen_shake"], setter("screen_shake")),
            Switch(rx, top + step, col, "Reduced motion", s["reduced_motion"], setter("reduced_motion"),
                   note="Calmer transitions and effects"),
            Slider(rx, top + step * 2, col, "Particles", s["particles"], set_particles, step=0.25,
                   fmt=lambda v: PARTICLE_LABELS.get(round(v, 2), "Max")),
            Switch(rx, top + step * 3, col, "Retro scanlines", s["crt"], setter("crt"), note="Over classic games"),
        ]
        dy = top + step * 3 + 70
        self.heads.append((lx, dy - 26, "Display"))
        if not IS_WEB:
            widgets.append(Switch(lx, dy, col, "Fullscreen", s["fullscreen"], app.set_fullscreen, note="F11"))
            dy += step
        widgets.append(Switch(lx, dy, col, "Show FPS", s["show_fps"], setter("show_fps"), note="F3"))
        if app.engine is not None:
            now = GRAPHICS.index(s["graphics"]) if s["graphics"] in GRAPHICS else 0
            widgets.append(Slider(lx, dy + step, col, "3D graphics", now / 3, set_graphics, step=1 / 3,
                                  fmt=lambda v: GRAPHICS[round(v * 3)].capitalize()))
        ry = top + step * 4 + 70
        self.heads.append((rx, ry - 26, "Data"))
        widgets.append(Button(rx, ry, col, ROW_H, "Reset progress", self.confirm_reset, "danger", "restart", 24))
        self.done = Button((self.W - 280) / 2, self.H - 76 - 44, 280, 76, "Done", self.close, "primary", "check", 26)
        widgets.append(self.done)
        self.form = Form(app, widgets)

    def confirm_reset(self):
        from ..hub.routes import confirm_screen

        def do_reset():
            self.app.storage.reset()
            self.app.toasts.show("Progress reset", theme.AMBER, "check")

        self.app.push(confirm_screen(self.app, "Reset all progress?",
                                     "Best scores, unlocked levels and favourites will be erased. Settings are kept.",
                                     do_reset, "Reset"))

    def close(self, then=None):
        self.app.storage.save()
        super().close(then)

    def update(self, dt):
        # F11 and F3 work while the panel is open: keep their switches in step
        for w in self.form.widgets:
            if isinstance(w, Switch) and w.label in ("Fullscreen", "Show FPS"):
                w.value = bool(self.app.settings["fullscreen" if w.label == "Fullscreen" else "show_fps"])
        super().update(dt)

    def panel_size(self, W, H):
        return (self.W, self.H)

    def draw_content(self, c, gfx, x, y, w, h, a):
        c.text("Settings", x + 56, y + 92, 46, kit.alpha(TEXT, a), weight="bold")
        c.text(f"Arcadium {VERSION}  ·  MIT License", x + w - 56, y + 80, 20, kit.alpha(FAINT, a), align="right")
        eng = self.app.engine
        if eng is not None:
            gpu = str(eng.info.get("GL_RENDERER", "")).split(" (")[0][:48]
            c.text(f"Drawn by {gpu}", x + w - 56, y + 108, 18, kit.alpha(FAINT, a), align="right")
        for hx, hy, label in self.heads:
            eyebrow(c, label, x + hx + 4, y + hy, a)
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
    role = "daily"
    W, H = 1300.0, 800.0
    PREVIEW = (640, 360)

    def __init__(self, app):
        super().__init__(app)
        self.ch = app.progress.challenge()
        self.info = by_id(self.ch.game_id) if self.ch else None
        played = bool(self.ch and app.progress.played_on(self.ch.day))
        self.play_btn = Button(56, self.H - 76 - 48, 320, 76, "Play again" if played else "Play challenge", self.play,
                               "primary", "play", 26)
        self.close_btn = Button(56 + 320 + 16, self.H - 76 - 48, 190, 76, "Close", self.close, "secondary", "close",
                                24)
        self.play_btn.enabled = self.info is not None
        self.form = Form(app, [self.play_btn, self.close_btn])
        self._tex = None
        self._surf = None
        self._last = 0.0

    def play(self):
        if self.info is None:
            return
        info, ch = self.info, self.ch

        def go():
            self.app.audio.play("open")
            self.app.launch(info, ch.mode, daily=ch)

        self.close(go)

    def exit(self):
        super().exit()
        if self._tex is not None:
            self._tex.release()
            self._tex = None

    def panel_size(self, W, H):
        return (self.W, self.H)

    def _preview(self, gfx):
        if self.info is None:
            return None
        if self._tex is None:
            self._tex = gfx.ctx.texture(self.PREVIEW, 4)
            self._tex.filter = (gfx.ctx.LINEAR, gfx.ctx.LINEAR)
            self._surf = pygame.Surface(self.PREVIEW)
            self._last = -1.0
        now = time.perf_counter()
        if now - self._last >= 1 / 30:
            self._last = now
            from ..hub.home import render_thumbnail

            surf = render_thumbnail(self.info, self.PREVIEW, self.time + 1.2)
            self._tex.write(pygame.image.tobytes(surf, "RGBA"))
        return self._tex

    def draw_content(self, c, gfx, x, y, w, h, a):
        x0 = x + 56
        eyebrow(c, "Daily challenge", x0, y + 62, a, kit.ACCENT)
        from ..core.progress import today

        day = self.ch.day if self.ch else today()
        c.text(describe_day(day), x0, y + 118, 42, kit.alpha(TEXT, a), weight="bold")
        c.text(f"New challenge in {time_to_midnight()}", x + w - 56, y + 112, 21, kit.alpha(FAINT, a), align="right")
        if self.info is None:
            c.text("No game is in the daily rotation.", x0, y + 200, 24, kit.alpha(DIM, a))
            super().draw_content(c, gfx, x, y, w, h, a)
            return
        pw, ph = self.PREVIEW
        py = y + 160
        tex = self._preview(gfx)
        if tex is not None:
            c.image(tex, x0, py, pw, ph, radius=22, color=(255, 255, 255, int(255 * a)))
        info = self.info
        ty = py + ph + 50
        size = kit.fit_text(c, info.title, pw, 36, "bold", 24)
        c.text(info.title, x0, ty, size, kit.alpha(TEXT, a), weight="bold")
        cat = theme.CATEGORIES.get(info.category, ("", DIM))
        bits = [cat[0]] + ([self.ch.mode] if self.ch.mode else [])
        c.circle(x0 + 6, ty + 36, 6, kit.alpha(cat[1], a))
        c.text("  ·  ".join(bits), x0 + 22, ty + 36, 21, kit.alpha(DIM, a), anchor="middle")
        tag = kit.wrap(c, info.tagline, pw, 21, lines=1)
        c.text(tag[0] if tag else "", x0, ty + 74, 21, kit.alpha(FAINT, a), anchor="middle")
        self._draw_stats(c, gfx, x0 + pw + 48, py, w - (pw + 48) - 112, a)
        super().draw_content(c, gfx, x, y, w, h, a)
        if self.input.last_device in ("keyboard", "gamepad"):
            hx = x + w - 56 - 260
            hx += kit.keycap(c, hx, y + h - 48 - 52, "Enter", "Play", 18)
            kit.keycap(c, hx, y + h - 48 - 52, "Esc", "Close", 18)

    def _draw_stats(self, c, gfx, x, y, w, a):
        prog = self.app.progress
        info = self.info
        entry = prog.day_entry(self.ch.key)
        if entry and entry.get("game") != self.ch.game_id:
            entry = None
        card = (255, 255, 255, int(16 * a))
        c.rect(x, y, w, 136, card, radius=20)
        eyebrow(c, "Today's best", x + 28, y + 38, a)
        if entry and entry.get("best") is not None:
            value = info.fmt(entry["best"], self.ch.mode)
            vs = kit.fit_text(c, value, w - 200, 46, "bold", 24)
            c.text(value, x + 28, y + 100, vs, kit.alpha(TEXT, a), weight="bold")
            runs = entry.get("runs", 0)
            c.text(f"{runs} run{'s' if runs != 1 else ''}", x + w - 28, y + 96, 20, kit.alpha(FAINT, a),
                   align="right")
        else:
            c.text("Not played yet", x + 28, y + 96, 26, kit.alpha(DIM, a))
        current, longest = prog.streak(self.ch.day)
        half = (w - 16) / 2
        for i, (label, value) in enumerate((("Streak", current), ("Longest", longest))):
            bx = x + i * (half + 16)
            by = y + 136 + 16
            c.rect(bx, by, half, 120, card, radius=20)
            eyebrow(c, label, bx + 24, by + 36, a)
            lit = i == 0 and current > 0
            tx = bx + 24
            if lit:
                gfx.icons.draw(c, "flame", bx + 40, by + 82, 32, kit.alpha(kit.ACCENT, a))
                tx += 40
            c.text(f"{value} day{'s' if value != 1 else ''}", tx, by + 82, 28,
                   kit.alpha(TEXT if value else DIM, a), weight="semibold", anchor="middle")
        yy = y + 136 + 16 + 120 + 52
        eyebrow(c, "Last 14 days", x + 4, yy, a)
        yy += 46
        step = w / 14
        for i in range(14):
            d = self.ch.day - _dt.timedelta(days=13 - i)
            cx = x + step * i + step / 2
            played = prog.played_on(d)
            c.circle(cx, yy, 12, kit.alpha(kit.ACCENT if played else (64, 66, 80), a))
            if i == 13:
                c.ring(cx, yy, 18, 2.5, kit.alpha(TEXT, a))
            c.text(d.strftime("%a")[0], cx, yy + 40, 18, kit.alpha(DIM if i == 13 else FAINT, a), align="center",
                   anchor="middle")
        lines = kit.wrap(c, "Every player gets the same game, mode and seed today.", w, 20, lines=2)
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


TABS = ("Overview", "Trophies")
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
            self.app.audio.play("swap")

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
        if self.tab == 1:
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
        c.text("Profile", x0, y + 92, 46, kit.alpha(TEXT, a), weight="bold")
        got, total = self.app.progress.count(), self.app.progress.total()
        label = f"{got} of {total} trophies"
        lw = c.measure(label, 22, "semibold")
        gfx.icons.draw(c, "trophy", x + w - self.PAD - lw - 22, y + 84, 28, kit.alpha(kit.ACCENT, a))
        c.text(label, x + w - self.PAD, y + 84, 22, kit.alpha(DIM, a), weight="semibold", align="right",
               anchor="middle")
        # tabs: a segmented control with a sliding highlight
        self._tab_rects = []
        tx, ty, th = x0, y + 130, 56.0
        widths = [c.measure(t, 22, "semibold") + 56 for t in TABS]
        c.rect(tx, ty, sum(widths) + 8, th + 8, (255, 255, 255, int(16 * a)), radius=(th + 8) / 2)
        cx = tx + 4
        for tw in widths:
            self._tab_rects.append((cx, ty + 4, tw, th))
            cx += tw
        cur = self._tab_rects[self.tab]
        if self.tab_x is None:
            self.tab_x = cur[0]
        self.tab_x = damp(self.tab_x, cur[0], 18, 1 / 60)
        c.rect(self.tab_x, ty + 4, cur[2], th, kit.alpha((255, 255, 255), 0.14 * a), radius=th / 2)
        for i, (rx, ry, rw, rh) in enumerate(self._tab_rects):
            c.text(TABS[i], rx + rw / 2, ry + rh / 2, 22, kit.alpha(TEXT if i == self.tab else FAINT, a),
                   weight="semibold", align="center", anchor="middle")
        if self.tab == 0:
            self._overview(c, gfx, x, y, w, h, a)
        else:
            self._trophies(c, gfx, x, y, w, h, a)
        if self.input.last_device in ("keyboard", "gamepad"):
            hints = [("Q E", "Tabs"), ("Esc", "Close")] if self.tab == 0 else [
                ("Q E", "Tabs"), ("↑ ↓", "Scroll"), ("Esc", "Close")]
            hx = x + w - self.PAD - 120 * len(hints) - 40
            for key, lab in hints:
                hx += kit.keycap(c, hx, y + h - 56, key, lab, 18)

    def _overview(self, c, gfx, x, y, w, h, a):
        x0 = x + self.PAD
        played, total_time, runs, top = self._stats()
        current, _longest = self.app.progress.streak()
        tiles = [("Time played", fmt_duration(total_time)), ("Games played", f"{len(played)} / {len(self.games)}"),
                 ("Runs", f"{runs:,}"), ("Trophies", f"{self.app.progress.count()}"),
                 ("Daily streak", f"{current} day{'s' if current != 1 else ''}")]
        n = len(tiles)
        tw = (w - self.PAD * 2 - 16 * (n - 1)) / n
        ty = y + 226
        for i, (label, value) in enumerate(tiles):
            bx = x0 + i * (tw + 16)
            c.rect(bx, ty, tw, 124, (255, 255, 255, int(16 * a)), radius=20)
            eyebrow(c, label, bx + 24, ty + 36, a)
            vs = kit.fit_text(c, value, tw - 48, 38, "bold", 22)
            c.text(value, bx + 24, ty + 94, vs, kit.alpha(TEXT, a), weight="bold")
        ly = ty + 124 + 60
        col = (w - self.PAD * 2 - 48) / 2
        eyebrow(c, "Most played", x0 + 4, ly, a)
        rows = ly + 28
        if not top:
            c.text("Play a few games and they will show up here.", x0, rows + 40, 21, kit.alpha(DIM, a))
        for t, plays, g in top:
            c.rect(x0, rows, col, 64, (255, 255, 255, int(14 * a)), radius=16)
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
            c.rect(rx, rows, col, 64, (255, 255, 255, int(14 * a)), radius=16)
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
        c.rect(bx, by - 4, vw - 200, 8, (255, 255, 255, int(30 * a)), radius=4)
        c.rect(bx, by - 4, max(8.0, (vw - 200) * got / max(1, total)), 8, kit.alpha(kit.ACCENT, a), radius=4)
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
                    c.text(title, vx + ix, top + 42, 28, kit.alpha(TEXT, a), weight="bold")
                    n = sum(1 for ach in data if ach.id in earned)
                    c.text(f"{n} of {len(data)}", vx + vw, top + 38, 20, kit.alpha(FAINT, a), align="right")
                else:
                    self._card(c, gfx, vx + ix, top, col_w, data, earned.get(data.id), a)
        if height > vh:
            frac = vh / height
            bh = max(40.0, vh * frac)
            sy = vy + (vh - bh) * (self.scroll / max(1.0, height - vh))
            c.rect(vx + vw + 18, sy, 6, bh, (255, 255, 255, int(50 * a)), radius=3)

    def _card(self, c, gfx, x, y, w, ach, when, a):
        earned = when is not None
        c.rect(x, y, w, CARD_H, (255, 255, 255, int((18 if earned else 9) * a)), radius=18)
        cx, cy = x + 52, y + CARD_H / 2
        if earned:
            c.circle(cx, cy, 28, kit.alpha(kit.ACCENT, a))
            gfx.icons.draw(c, "trophy", cx, cy, 30, kit.alpha(kit.INK, a))
        else:
            c.circle(cx, cy, 28, (255, 255, 255, int(26 * a)))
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

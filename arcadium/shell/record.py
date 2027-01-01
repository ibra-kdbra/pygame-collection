"""What the player has done: every game's trophies, and how the time was spent."""

from __future__ import annotations

import datetime as _dt

from ..core.progress import META_ID, meta_achievements
from ..games.base import by_id, discover
from . import kit
from .brand import DIM, LAMP, TEXT, draw_mark, lamp
from .kit import damp
from .menus import days, launcher
from .sheet import WIDE, Sheet, lines, title
from .widgets import Form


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


class _WithTiles(Sheet):
    """A screen that shows the launcher's tiles."""

    role = "profile"

    def draw_gpu(self, gfx):
        self.home = launcher(self.app)
        if self.home and self.home.tiles is None:
            self.home.prepare(gfx)
        super().draw_gpu(gfx)

    def tile(self, c, gid: str, x: float, y: float, z: float, tone: float, a: float) -> None:
        if self.home and self.home.tiles:
            t = round(255 * tone)
            c.sprite(self.home.tiles, gid, x + z / 2, y + z / 2, scale=z / 288, color=(t, t, t, round(255 * a)))


class TrophySheet(_WithTiles):
    """A game at a time, on its own picture: what was earned burns, and the rest says how to light it.

    Opened over a game it shows that game's alone.
    """

    shade = (232, 110)
    sharp = (1.0, 1.0)
    TILE, STEP, ROW = 104.0, 124.0, 902.0

    def __init__(self, app):
        super().__init__(app)
        home = launcher(app)
        if self.over_game:
            self.games = [app.current_game.info]
        else:                                        # the launcher's own first, then the row in its order
            self.games = [None] + [g for g in (home.games if home else discover()) if g.achievements]
        now = home.current if home else None
        self.at = self.games.index(now) if now in self.games else 0
        self.form = Form(app, [self.back])
        self.scroll = None
        self.words = 1.0
        self.hits: list[tuple] = []
        self._dt = 1 / 60

    def trophies(self, g) -> list:
        return meta_achievements() if g is None else g.achievements

    def choose(self, at: int) -> None:
        at = max(0, min(len(self.games) - 1, at))
        if at != self.at:
            self.at, self.words = at, 0.0
            home = launcher(self.app)
            if home and self.games[at] is not None:
                home.select(self.games[at].id)

    def update(self, dt):
        self._dt = dt
        super().update(dt)
        if self.closing or len(self.games) == 1:
            return
        inp = self.input
        self.choose(self.at + inp.nav("right") - inp.nav("left") - (inp.wheel > 0) + (inp.wheel < 0))
        if inp.clicked(1):
            mx, my = inp.mouse_pos
            for (x, y, w, h), i in self.hits:
                if x <= mx <= x + w and y <= my <= y + h:
                    inp.consume()
                    self.choose(i)
                    break

    def draw_words(self, c, gfx, W, H, dx, a):
        x = self.edge(W)
        g = self.games[self.at]
        self.words = min(1.0, self.words + self._dt / 0.25)
        k = a * out(self.words)
        got = self.app.progress.earned(META_ID if g is None else g.id)
        todo = self.trophies(g)
        title(c, "Arcadium" if g is None else g.title, x + dx, 236, W - 2 * x, k)
        n = sum(t.id in got for t in todo)
        said = f"Every one of {len(todo)} trophies" if n == len(todo) else f"{n} of {len(todo)} trophies"
        c.text(said, x + dx, 292, 29, kit.alpha(LAMP, k), weight="medium")
        if len(self.games) > 1:
            prog = self.app.progress
            whole = f"{prog.count()} of {prog.total()} in all games"
            c.text(whole, x + dx + c.measure(said, 29, "medium") + 30, 292, 29, kit.alpha(DIM, k))
        cols = 2 if len(todo) > 5 and W >= WIDE else 1
        per = -(-len(todo) // cols)
        room = min(820.0, (W - 2 * x) / cols - 30)
        step = min(96.0, 480 / per)
        for i, t in enumerate(todo):
            self._trophy(c, t, got.get(t.id), x + dx + (i // per) * (room + 60), 340 + (i % per) * step, room, step, k)
        if len(self.games) > 1:
            self._row(c, W, dx, a)

    def _trophy(self, c, t, when, x, y, room, step, a):
        earned = when is not None
        cy = y + step / 2
        lamp(c, x + 14, cy, 13, float(earned), a)
        hidden = t.secret and not earned
        name = "Hidden trophy" if hidden else t.title
        c.text(name, x + 56, cy - step * 0.17, 31, kit.alpha(TEXT if earned else (206, 208, 217), a), weight="semibold", anchor="middle")
        if earned and isinstance(when, int) and when > 1:
            c.text(fmt_date(when), x + 56 + c.measure(name, 31, "semibold") + 18, cy - step * 0.17 + 1, 24, kit.alpha(DIM, a), anchor="middle")
        about = "Keep playing to find out." if hidden else t.description
        c.text(about, x + 56, cy + step * 0.22, kit.fit_text(c, about, room - 56, 26, "regular", 17), kit.alpha(DIM, a), anchor="middle")

    def _row(self, c, W, dx, a):
        x0, z = self.edge(W), self.TILE
        end = x0 + (len(self.games) - 1) * self.STEP + z + x0
        want = max(0.0, min((self.at - 2) * self.STEP, end - W))
        calm = self.scroll is None or self.app.settings["reduced_motion"]
        self.scroll = damp(self.scroll or 0.0, want, 1000 if calm else 14, self._dt)
        self.hits = []
        for i, g in enumerate(self.games):
            left = x0 + i * self.STEP - self.scroll + dx
            if left > W or left + z < 0:
                continue
            on = i == self.at
            top = self.ROW - z / 2
            got = self.app.progress.earned(META_ID if g is None else g.id)
            n, of = sum(t.id in got for t in self.trophies(g)), len(self.trophies(g))
            if g is None:
                c.rect(left, top, z, z, (34, 36, 46, round(255 * a)), radius=z * 0.13)
                draw_mark(c, left + z * 0.28, top + z * 0.22, z * 0.56, kit.alpha(TEXT, a), kit.alpha(LAMP, a))
            else:
                self.tile(c, g.id, left, top, z, 1.0 if on else 0.3 + 0.5 * n / of, a)
            if on:
                c.rect(left - 6, top - 6, z + 12, z + 12, (0, 0, 0, 0), radius=z * 0.13 + 6, border=3.5, border_color=(255, 255, 255, round(255 * a)))
            lamp(c, left + 9, 990, 7, float(n == of), a)
            c.text(f"{n} of {of}", left + 26, 990, 25, kit.alpha(TEXT if on else DIM, a), weight="medium", anchor="middle")
            self.hits.append(((left, top, z, z), i))


def out(v: float) -> float:
    return 1 - (1 - v) ** 3


class PlaySheet(_WithTiles):
    """Where the time went: the games in the order of it, each with a bar as long as its share."""

    shade = (232, 176)
    sharp = (1.0, 1.0)
    SHOWN = 8

    def __init__(self, app):
        super().__init__(app)
        self.form = Form(app, [self.back])
        st, self.total, self.runs, rows = app.storage, 0.0, 0, []
        everything = discover()
        for g in everything:
            e = st.game(g.id)
            t, r = (v if isinstance(v, int | float) and not isinstance(v, bool) else 0 for v in (e.get("time", 0), e.get("runs", 0)))
            self.total += t
            self.runs += int(r)
            if t > 0:
                rows.append((float(t), st.plays(g.id), g))
        self.rows = sorted(rows, key=lambda row: -row[0])
        self.played = f"{sum(st.plays(g.id) > 0 for g in everything)} of {len(everything)} games"
        self.recent = [(g, mode, score, ts) for gid, mode, score, ts in app.progress.recent_bests() if (g := by_id(gid))][:5]
        self.grow = 0.0

    def update(self, dt):
        self.grow = min(1.0, self.grow + dt / (1e-3 if self.app.settings["reduced_motion"] else 0.7))
        super().update(dt)

    def draw_words(self, c, gfx, W, H, dx, a):
        x = self.edge(W)
        side = W >= WIDE
        wide = W - 2 * x
        col = min(600.0, wide * 0.38) if side else wide
        if not self.rows:
            title(c, "Nothing played yet", x + dx, 582, wide, a)
            lines(c, ["Play a few games, and this is where the time went."], x + dx, 642, 29, a)
            return
        y = 236.0 if side else 200.0
        title(c, f"{fmt_duration(self.total)} played", x + dx, y, col, a)
        current, longest = self.app.progress.streak()
        said = [f"In {self.played}, {self.runs:,} runs."]
        if longest:
            said.append(f"Today's game {days(current)} in a row, {longest} at most." if current else f"Today's game {days(longest)} in a row at most.")
        y = lines(c, [r for s in said for r in kit.wrap(c, s, col, 29, lines=2)], x + dx, y + 58, 29, a)
        if side and self.recent:
            y = 560.0
            c.text("Newest bests", x + dx, y, 27, kit.alpha(LAMP, a), weight="medium")
            for i, (g, mode, score, ts) in enumerate(self.recent):
                cy = y + 54 + 66 * i
                value = g.fmt(score, mode) if isinstance(score, int | float) else str(score)
                name = kit.wrap(c, g.title, col * 0.62, 29, "medium", lines=1)[0]
                c.text(name, x + dx, cy, 29, kit.alpha(TEXT, a), weight="medium", anchor="middle")
                c.text(f"{mode or ''}{', ' if mode else ''}{fmt_date(ts) if isinstance(ts, int) else ''}", x + dx, cy + 29, 24, kit.alpha(DIM, a), anchor="middle")
                c.text(value, x + dx + col, cy + 8, kit.fit_text(c, value, col * 0.36, 34, "semibold", 20), kit.alpha(TEXT, a), weight="semibold", align="right", anchor="middle")
        bx, bw = (x + col + 110, wide - col - 110) if side else (x, wide)
        top = 170.0 if side else y + 10
        step = min(104.0, (H - 60 - top) / self.SHOWN)
        z = min(80.0, step - 16)
        most = self.rows[0][0]
        for i, (t, plays, g) in enumerate(self.rows[:self.SHOWN]):
            cy = top + step * (i + 0.5)
            self.tile(c, g.id, bx + dx, cy - z / 2, z, 1.0, a)
            tx = bx + z + 28
            c.text(g.title, tx + dx, cy - 15, 30, kit.alpha(TEXT, a), weight="semibold", anchor="middle")
            c.text(f"{fmt_duration(t)}, {plays} time{'s' * (plays != 1)}", bx + bw + dx, cy - 15, 26, kit.alpha(DIM, a), align="right", anchor="middle")
            full = bw - z - 28
            c.rect(tx + dx, cy + 16, full, 8, (*TEXT, round(34 * a)), radius=4)
            c.rect(tx + dx, cy + 16, max(8.0, full * t / most * out(self.grow)), 8, kit.alpha(LAMP, a), radius=4)


def profile(app, tab: int = 0) -> Sheet:
    return PlaySheet(app) if tab else TrophySheet(app)

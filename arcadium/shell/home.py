"""The new launcher, drawn by the engine at the window's full resolution.

Layout (UI pixels, 1080 tall):

* the selected game's art fills the background, blurred and shaded, and cross-fades
  as the selection moves, with slow motes of light drifting through it;
* a top bar with the Arcadium mark, today's challenge, trophies, search and settings;
* a hero area: category, title, tagline, best score and play time, Play, mode,
  favourite and help, beside a large live preview of the game;
* rows of game cards below (Jump back in, Favorites, then each category) that slide
  sideways and up and down with springs.

Keyboard, mouse and gamepad all work: arrows or the stick move, Enter or A plays,
Q/E or the bumpers jump between rows, F favourites, M changes mode, / searches,
H opens help, T today's challenge, P trophies, O settings, Esc quits.
"""

from __future__ import annotations

import math
import time

import pygame

from ..config import IS_WEB
from ..engine.host import EngineScene
from ..games.base import GameInfo, discover
from ..gfx import theme
from . import kit
from .kit import DIM, FAINT, TEXT, Spring, damp

COVER = (640, 360)
PREVIEW = (768, 432)
CARD_W, CARD_H, CARD_GAP = 304.0, 171.0, 28.0
ROW_TITLE = 48.0
ROW_PITCH = ROW_TITLE + CARD_H + 58.0


class Row:
    def __init__(self, key: str, title: str, games: list[GameInfo], color=TEXT):
        self.key, self.title, self.games, self.color = key, title, games, color
        self.col = 0
        self.scroll = Spring(0.0, 260.0)


class ShellHome(EngineScene):
    music = "arcadium"

    def __init__(self, app):
        super().__init__(app)
        self._at = (None, None, None)           # what is pointed at: button, game, and what the mouse is on
        self.games = discover()
        self.rows: list[Row] = []
        self.row = 0
        self.row_spring = Spring(0.0, 200.0)
        self.zone = "rows"                     # rows | hero | top
        self.hero_index = 0
        self.top_index = 0
        self.focus: dict[str, float] = {}
        self.hover = None
        self.hits: list[tuple[tuple, str]] = []
        self.searching = False
        self.query = ""
        self.hero_fade = Spring(1.0, 160.0)
        self.card_focus: dict[str, float] = {}
        self._gpu_ready = False
        self._covers: dict[str, object] = {}
        self._last_game = None
        self._preview_t = 0.0
        self._backdrop_mix = 1.0
        self._dt = 1 / 60
        self._build_rows()

    # ------------------------------------------------------------------ data
    def _build_rows(self, keep: str | None = None) -> None:
        keep = keep or (self.current.id if self.rows and self.current else None)
        store = self.app.storage
        rows = []
        if self.searching and self.query:
            q = self.query.lower()
            found = [g for g in self.games if q in g.title.lower() or q in g.category.lower()
                     or q in g.tagline.lower()]
            rows.append(Row("search", f"{len(found)} result{'s' if len(found) != 1 else ''} for “{self.query}”",
                            found or [], kit.ACCENT))
        else:
            played = [(store.game(g.id).get("last", 0) or 0, g) for g in self.games]
            recent = [g for last, g in sorted(played, key=lambda p: -p[0]) if last][:10]
            if recent:
                rows.append(Row("recent", "Jump back in", recent))
            favs = [g for g in self.games if store.is_favorite(g.id)]
            if favs:
                rows.append(Row("fav", "Favorites", favs, theme.PINK))
            for cat in theme.CATEGORY_ORDER:
                label, color = theme.CATEGORIES[cat]
                games = [g for g in self.games if g.category == cat]
                if games:
                    rows.append(Row(cat, label, games, color))
        old = {r.key: r for r in self.rows}
        for r in rows:
            prev = old.get(r.key)
            if prev is not None:
                r.col = min(prev.col, max(0, len(r.games) - 1))
                r.scroll = prev.scroll
        self.rows = rows
        self.row = min(self.row, max(0, len(rows) - 1))
        if keep:
            self.select(keep, rebuild=False)

    @property
    def current(self) -> GameInfo | None:
        if not self.rows:
            return None
        r = self.rows[self.row]
        return r.games[r.col] if r.games else None

    def select(self, game_id: str, rebuild: bool = True) -> None:
        """Focus a game (the first category row holding it)."""
        if rebuild and self.searching:
            self.searching, self.query = False, ""
            self._build_rows(keep=None)
        best = None
        for i, r in enumerate(self.rows):
            for j, g in enumerate(r.games):
                if g.id == game_id and (best is None or r.key in theme.CATEGORIES):
                    best = (i, j)
        if best is not None:
            self.row = best[0]
            self.rows[best[0]].col = best[1]
            self.row_spring.snap(self.row)

    def _mode(self, g: GameInfo) -> str | None:
        if not g.modes:
            return None
        saved = self.app.storage.game(g.id).get("mode")
        return saved if saved in g.modes else g.modes[g.default_mode]

    # ------------------------------------------------------------------ actions
    def play(self) -> None:
        g = self.current
        if g is None:
            return
        self.app.audio.play("ui_open")
        self.app.launch(g, self._mode(g))

    def cycle_mode(self, step: int = 1) -> None:
        g = self.current
        if g is None or not g.modes:
            return
        i = (g.modes.index(self._mode(g)) + step) % len(g.modes)
        self.app.storage.game(g.id)["mode"] = g.modes[i]
        self.app.storage.mark_dirty()
        self.app.audio.play("ui_switch")

    def toggle_fav(self) -> None:
        g = self.current
        if g is None:
            return
        on = self.app.storage.toggle_favorite(g.id)
        self.app.audio.play("ui_switch")
        self.app.toasts.show("Added to favorites" if on else "Removed from favorites", theme.PINK,
                             "heart" if on else "heart_outline", 1.4)
        self._build_rows(keep=g.id)

    def open_help(self) -> None:
        from ..hub.routes import help_screen

        if self.current is not None:
            self.app.push(help_screen(self.app, self.current))

    def open_settings(self) -> None:
        from ..hub.routes import settings_screen

        self.app.push(settings_screen(self.app))

    def open_daily(self) -> None:
        from ..hub.routes import daily_screen

        self.app.push(daily_screen(self.app))

    def open_profile(self) -> None:
        from ..hub.routes import profile_screen

        self.app.push(profile_screen(self.app))

    def start_search(self) -> None:
        self.searching = True
        self.query = ""
        self.zone = "rows"
        self.app.audio.play("ui_open")
        self._build_rows()

    def stop_search(self) -> None:
        keep = self.current.id if self.current else None
        self.searching, self.query = False, ""
        self._build_rows(keep=keep)

    def _confirm_quit(self) -> None:
        from ..hub.routes import confirm_screen

        def quit_app():
            self.app.running = False

        self.app.push(confirm_screen(self.app, "Quit Arcadium?", "Your progress is saved automatically.", quit_app,
                                     "Quit"))

    def activate(self, name: str) -> None:
        if name == "play":
            self.play()
        elif name == "mode":
            self.cycle_mode()
        elif name == "fav":
            self.toggle_fav()
        elif name == "help":
            self.open_help()
        elif name == "daily":
            self.open_daily()
        elif name == "trophies":
            self.open_profile()
        elif name == "search":
            self.stop_search() if self.searching else self.start_search()
        elif name == "settings":
            self.open_settings()
        elif name.startswith("card:"):
            _, r, c = name.split(":")
            r, c = int(r), int(c)
            if r == self.row and c == self.rows[r].col and self.zone == "rows":
                self.play()
            else:
                self.row, self.zone = r, "rows"
                self.rows[r].col = c

    # ------------------------------------------------------------------ input
    def _hero_items(self) -> list[str]:
        g = self.current
        return ["play"] + (["mode"] if g is not None and g.modes else []) + ["fav", "help"]

    TOP = ("daily", "trophies", "search", "settings")

    def resume(self) -> None:
        self._build_rows()

    def update(self, dt: float) -> None:
        super().update(dt)
        self._dt = dt
        inp = self.input
        before = self.current
        if self.searching:
            self._update_search(inp)
        else:
            self._update_keys(inp)
        self._update_mouse(inp)
        # motion
        self.row_spring.target = self.row
        self.row_spring.update(dt)
        for r in self.rows:
            r.scroll.target = max(0.0, r.col - 1.5) * (CARD_W + CARD_GAP)
            r.scroll.update(dt)
        now = self.current
        if now is not before:
            self.hero_fade.snap(0.0)
        self.hero_fade.target = 1.0
        self.hero_fade.update(dt)
        focus_now = self._focused_name()
        at = (focus_now, now and now.id, self.hover)      # the same soft tap for keys, gamepad and mouse
        if at != self._at and (self.hover or at[:2] != self._at[:2]):
            self.app.audio.play("ui_move")
        self._at = at
        for name in set(self.focus) | {focus_now, self.hover}:
            if name is None:
                continue
            want = 1.0 if name in (focus_now,) else 0.0
            self.focus[name] = damp(self.focus.get(name, 0.0), want, 16, dt)
        for i, r in enumerate(self.rows):
            for j in range(len(r.games)):
                key = f"{i}:{j}"
                want = 1.0 if (i == self.row and j == r.col and self.zone == "rows") else 0.0
                if self.hover == f"card:{i}:{j}":
                    want = max(want, 0.55)
                cur = self.card_focus.get(key, 0.0)
                if cur or want:
                    self.card_focus[key] = damp(cur, want, 14, dt)
        self._backdrop_mix = min(1.0, self._backdrop_mix + dt / 0.45)

    def _focused_name(self) -> str | None:
        if self.zone == "hero":
            items = self._hero_items()
            return items[min(self.hero_index, len(items) - 1)]
        if self.zone == "top":
            return self.TOP[self.top_index]
        return None

    def _update_keys(self, inp) -> None:
        if inp.pressed("tab_prev"):
            self._move_row(-1)
        if inp.pressed("tab_next"):
            self._move_row(1)
        if inp.key_pressed(pygame.K_SLASH) or (inp.key_pressed(pygame.K_f) and inp.key_held(pygame.K_LCTRL)):
            inp.consume()
            self.start_search()
            return
        if inp.key_pressed(pygame.K_f) or inp.pressed("action3"):
            self.toggle_fav()
        elif inp.key_pressed(pygame.K_m) or (inp.pressed("action2") and not inp.key_pressed(pygame.K_LSHIFT)):
            self.cycle_mode()
        elif inp.key_pressed(pygame.K_h):
            self.open_help()
        elif inp.key_pressed(pygame.K_o) or 6 in getattr(inp, "pressed_pad", ()):
            self.open_settings()
        elif inp.key_pressed(pygame.K_t) or 4 in getattr(inp, "pressed_pad", ()):
            inp.consume()
            self.open_daily()
        elif inp.key_pressed(pygame.K_p):
            inp.consume()
            self.open_profile()
        elif inp.pressed("back"):
            inp.consume()
            if self.zone != "rows":
                self.zone = "rows"
            elif not IS_WEB:
                self._confirm_quit()
            return
        self._navigate(inp)
        if inp.pressed("confirm"):
            inp.consume()
            name = self._focused_name()
            self.activate(name) if name else self.play()

    def _navigate(self, inp) -> None:
        if self.zone == "rows":
            r = self.rows[self.row] if self.rows else None
            if r and inp.nav("left") and r.col > 0:
                r.col -= 1
            if r and inp.nav("right") and r.col < len(r.games) - 1:
                r.col += 1
            if inp.nav("down"):
                self._move_row(1)
            if inp.nav("up"):
                if self.row == 0:
                    self.zone, self.hero_index = "hero", 0
                else:
                    self._move_row(-1)
        elif self.zone == "hero":
            items = self._hero_items()
            if inp.nav("left"):
                self.hero_index = max(0, self.hero_index - 1)
            if inp.nav("right"):
                self.hero_index = min(len(items) - 1, self.hero_index + 1)
            if inp.nav("down"):
                self.zone = "rows"
            if inp.nav("up"):
                self.zone, self.top_index = "top", 0
        elif self.zone == "top":
            if inp.nav("left"):
                self.top_index = max(0, self.top_index - 1)
            if inp.nav("right"):
                self.top_index = min(len(self.TOP) - 1, self.top_index + 1)
            if inp.nav("down"):
                self.zone = "hero"

    def _move_row(self, step: int) -> None:
        if not self.rows:
            return
        new = max(0, min(len(self.rows) - 1, self.row + step))
        if new != self.row:
            # keep roughly the same screen column when moving between rows
            old = self.rows[self.row]
            screen_col = old.col - old.scroll.target / (CARD_W + CARD_GAP)
            self.row = new
            r = self.rows[new]
            want = round(screen_col + r.scroll.target / (CARD_W + CARD_GAP))
            r.col = max(0, min(len(r.games) - 1, want))
        self.zone = "rows"

    def _update_search(self, inp) -> None:
        changed = False
        for ch in getattr(inp, "text", ""):
            if ch.isprintable() and len(self.query) < 24 and ch != "/":
                self.query += ch
                changed = True
        if inp.key_pressed(pygame.K_BACKSPACE):
            inp.consume()
            if self.query:
                self.query = self.query[:-1]
                changed = True
            else:
                self.stop_search()
                return
        if inp.key_pressed(pygame.K_ESCAPE):
            inp.consume()
            self.stop_search()
            return
        if changed:
            self.row = 0
            self._build_rows(keep=None)
            if self.rows:
                self.rows[0].col = 0
        r = self.rows[0] if self.rows else None
        if r and inp.key_pressed(pygame.K_LEFT) and r.col > 0:
            r.col -= 1
        if r and inp.key_pressed(pygame.K_RIGHT) and r.col < len(r.games) - 1:
            r.col += 1
        if inp.key_pressed(pygame.K_RETURN) and self.current is not None:
            inp.consume()
            self.play()

    def _update_mouse(self, inp) -> None:
        mx, my = inp.mouse_pos
        self.hover = None
        if inp.last_device not in ("mouse", "touch"):
            return
        for (x, y, w, h), name in reversed(self.hits):
            if x <= mx <= x + w and y <= my <= y + h:
                self.hover = name
                break
        if inp.clicked(1) and self.hover:
            inp.consume()
            self.activate(self.hover)
        wheel = getattr(inp, "wheel", 0)
        if wheel and my > 600:
            self._move_row(-1 if wheel > 0 else 1)

    # ------------------------------------------------------------------ GPU resources
    def _setup_gpu(self, gfx) -> None:
        from ..engine.particles import Particles
        from ..engine.textures import Texture

        ctx = gfx.ctx
        self.icons = gfx.icons
        self.blur = gfx.blur
        self.motes = Particles(ctx, 2048)
        self.preview = ctx.texture(PREVIEW, 4)
        self.preview.filter = (ctx.LINEAR, ctx.LINEAR)
        self.preview_surf = pygame.Surface(PREVIEW)
        self.backs = []
        for _ in range(2):                      # linear light in floats: smooth gradients, no banding
            t = ctx.texture(COVER, 4, dtype="f2")
            t.filter = (ctx.LINEAR, ctx.LINEAR)
            t.repeat_x = t.repeat_y = False
            self.backs.append((Texture(t, linear=True), ctx.framebuffer(color_attachments=[t])))
        self._back_ids = [None, None]
        self._gpu_ready = True

    def _cover(self, g: GameInfo, budget: list[int]):
        tex = self._covers.get(g.id)
        if tex is None and budget[0] > 0:
            from ..engine import textures
            from ..hub.home import render_thumbnail

            budget[0] -= 1
            surf = render_thumbnail(g, COVER, 1.2)
            tex = textures.from_surface(self.app.engine.ctx, surf, bleed=False)
            self._covers[g.id] = tex
        return tex

    def _update_backdrop(self, g: GameInfo | None, budget) -> None:
        if g is None or self._back_ids[0] == g.id:
            return
        cover = self._cover(g, budget)
        if cover is None:
            return
        ctx = self.app.engine.ctx
        # keep the old backdrop for the cross-fade
        self.backs.reverse()
        self._back_ids.reverse()
        blurred = self.blur(cover, levels=5, offset=2.0, dtype="f2")
        tex, fbo = self.backs[0]
        src = ctx.framebuffer(color_attachments=[blurred])
        ctx.copy_framebuffer(fbo, src)
        src.release()
        self._back_ids[0] = g.id
        self._backdrop_mix = 0.0 if self._back_ids[1] else 1.0

    def _update_preview(self, g: GameInfo | None) -> None:
        now = time.perf_counter()
        if g is None or now - self._preview_t < 1 / 30:
            return
        self._preview_t = now
        from ..hub.home import render_thumbnail

        surf = render_thumbnail(g, PREVIEW, self.time + 1.2)
        self.preview.write(pygame.image.tobytes(surf, "RGBA"))

    # ------------------------------------------------------------------ drawing
    def draw_gpu(self, gfx) -> None:
        if not self._gpu_ready:
            self._setup_gpu(gfx)
        g = self.current
        budget = [3]                       # covers rendered per frame, so scrolling never hitches
        self._update_backdrop(g, budget)
        self._update_preview(g)
        W, H = gfx.ui_size
        self.hits = []
        self._draw_background(gfx, g, W, H)
        c = gfx.begin_ui()
        self._draw_top(c, W)
        if g is not None:
            self._draw_hero(c, g, W)
        self._draw_rows(c, W, H, budget)
        self._draw_hints(c, W, H)
        c.end()

    def _draw_background(self, gfx, g, W, H) -> None:
        frame = gfx.frame(0)
        frame.post.update(bloom=0.12, threshold=0.9, vignette=0.4, tonemap="none", radius=1.2)
        frame.begin((0.006, 0.007, 0.012))
        c = gfx.canvas
        s = gfx.ui_scale
        c.begin(frame.scene_fbo, gfx.size, linear=True, scale=s)
        # the selected game's art, blurred, filling the screen (cover-fit), cross-faded
        bw, bh = COVER
        k = max(W / bw, H / bh) * 1.08
        dw, dh = bw * k, bh * k
        dx, dy = (W - dw) / 2, (H - dh) / 2 - 40
        mix = self._backdrop_mix * self._backdrop_mix * (3 - 2 * self._backdrop_mix)
        if self._back_ids[1] and mix < 1:
            c.image(self.backs[1][0], dx, dy, dw, dh, color=(255, 255, 255, int(150 * (1 - mix))))
        if self._back_ids[0]:
            c.image(self.backs[0][0], dx, dy, dw, dh, color=(255, 255, 255, int(150 * mix)))
        color = g.color if g is not None else kit.ACCENT
        t = self.time
        c.glow(W * 0.78 + math.sin(t * 0.21) * 90, 330 + math.cos(t * 0.17) * 50, 620, kit.alpha(color, 0.22),
               intensity=1.4)
        c.glow(W * 0.12 + math.cos(t * 0.13) * 80, 980, 700, (40, 60, 140, 60), intensity=1.0)
        # shade for legibility: left for the hero text, bottom for the rows
        c.gradient(0, 0, W * 0.62, H, (6, 7, 11, 235), (6, 7, 11, 0), angle=0.0)
        c.gradient(0, H * 0.48, W, H * 0.52, (6, 7, 11, 0), (6, 7, 11, 245))
        c.gradient(0, 0, W, 170, (6, 7, 11, 200), (6, 7, 11, 0))
        c.end()
        # drifting motes of light
        dt = self._dt
        if self.motes is not None:
            if int(self.time * 60) % 6 == 0:
                self.motes.emit(1, (W * s * 0.5, H * s * 0.6), area=(W * s * 0.5, H * s * 0.4), angle=-math.pi / 2,
                                spread=1.2, speed=(6 * s, 22 * s), life=(6.0, 11.0), size=(1.2 * s, 3.2 * s),
                                grow=1.0, color=kit.mix(color, (255, 255, 255), 0.5), alpha=0.7, alpha_end=0.0,
                                intensity=3.0, shape="glow", gravity=0.0, drag=0.2)
            self.motes.update(dt, gravity=(0.0, 0.0), turbulence=14 * s, turbulence_scale=0.004 / s)
            self.motes.draw(frame.scene_fbo, gfx.size)
        # the preview's glow, inside the HDR picture so it blooms
        px, py, pw, ph = self._preview_rect(W)
        c.begin(frame.scene_fbo, gfx.size, linear=True, scale=s)
        c.shadow(px, py, pw, ph, radius=30, blur=90, color=kit.alpha(color, 0.5), offset=(0, 24))
        c.end()
        frame.end(gfx.screen)

    def _preview_rect(self, W) -> tuple[float, float, float, float]:
        m = self._margin(W)
        pw = min(880.0, W - m - (m + self._hero_w(W) + 56))
        pw = max(pw, 420.0)
        ph = pw * 9 / 16
        return (W - m - pw, 168.0, pw, ph)

    @staticmethod
    def _margin(W) -> float:
        return 96.0 if W >= 1700 else 64.0

    def _hero_w(self, W) -> float:
        return min(820.0, W * 0.42)

    def _draw_top(self, c, W) -> None:
        m = self._margin(W)
        cy = 84.0
        # the Arcadium mark
        c.shadow(m, cy - 27, 54, 54, radius=16, blur=24, color=kit.alpha(kit.ACCENT, 0.45), offset=(0, 6))
        c.gradient(m, cy - 27, 54, 54, kit.mix(kit.ACCENT, (255, 255, 255), 0.25), kit.ACCENT, radius=16)
        c.text("A", m + 27, cy, 32, kit.INK, weight="bold", align="center", anchor="middle")
        c.text("Arcadium", m + 72, cy, 36, TEXT, weight="bold", anchor="middle")
        # right side, from the edge inwards
        x = W - m
        names = []
        r = 28.0
        for name, icon in (("settings", "settings"), ("search", "close" if self.searching else "search")):
            cx = x - r
            f = self.focus.get(name, 0.0)
            kit.round_button(c, self.icons, cx, cy, r, icon, focus=f, hover=1.0 if self.hover == name else 0.0)
            self.hits.append(((cx - r, cy - r, r * 2, r * 2), name))
            names.append(name)
            x -= r * 2 + 14
        # trophies
        prog = self.app.progress
        label = f"{prog.count()} / {prog.total()}"
        tw = c.measure(label, 22, "semibold") + 76
        x -= tw
        self._top_chip(c, x, cy, tw, "trophies", "trophy", theme.AMBER, label)
        x -= 14
        # today's challenge
        ch = prog.challenge()
        if ch is not None:
            from ..games.base import by_id

            info = by_id(ch.game_id)
            title = info.title if info else ch.game_id
            streak, _best = prog.streak()
            label = f"Daily · {title}" + (f"  ·  {streak} day streak" if streak > 1 else "")
            dw = c.measure(label, 22, "semibold") + 76
            x -= dw
            self._top_chip(c, x, cy, dw, "daily", "bolt", kit.ACCENT, label)
        if self.searching:
            sw = min(560.0, x - (m + 280) - 24)
            sx = m + 280
            kit.glass(c, sx, cy - 30, sw, 60, radius=30, fill=kit.GLASS_HI, shadow=0.4)
            self.icons.draw(c, "search", sx + 32, cy, 24, DIM)
            shown = self.query or "Search games"
            c.text(shown, sx + 58, cy, 24, TEXT if self.query else FAINT, anchor="middle")
            if self.query and int(self.time * 2) % 2 == 0:
                cw = c.measure(self.query, 24)
                c.rect(sx + 60 + cw, cy - 15, 2.5, 30, TEXT, radius=1)
        # the clock
        if not self.searching:
            clock = time.strftime("%H:%M")
            c.text(clock, x - 28, cy, 24, DIM, weight="semibold", align="right", anchor="middle")

    def _top_chip(self, c, x, cy, w, name, icon, color, label) -> None:
        f = self.focus.get(name, 0.0)
        hv = 1.0 if self.hover == name else 0.0
        h = 56.0
        c.rect(x, cy - h / 2, w, h, (255, 255, 255, int(22 + 26 * max(f, hv))), radius=h / 2, border=1.2,
               border_color=(255, 255, 255, int(34 + 140 * f)))
        self.icons.draw(c, icon, x + 32, cy, 24, color)
        c.text(label, x + 56, cy, 22, TEXT, weight="semibold", anchor="middle")
        if f > 0.01:
            kit.focus_ring(c, x, cy - h / 2, w, h, h / 2, f)
        self.hits.append(((x, cy - h / 2, w, h), name))

    def _draw_hero(self, c, g: GameInfo, W) -> None:
        m = self._margin(W)
        hw = self._hero_w(W)
        k = max(0.0, min(1.0, self.hero_fade.value))
        a = k
        slide = (1 - k) * 26
        x = m + slide
        y = 178.0
        cat_label, cat_color = theme.CATEGORIES.get(g.category, ("Game", g.color))
        cw = kit.chip(c, x, y, cat_label, cat_color, fill=(255, 255, 255, int(24 * a)))
        style = getattr(g, "year_style", "") or ""
        if style:
            c.text(style, x + cw + 16, y + 18.5, 20, kit.alpha(DIM, a), anchor="middle")
        size = kit.fit_text(c, g.title, hw, 108, "bold", 56)
        cap = size * 0.7
        ty = y + 58 + cap
        c.text(g.title, x, ty, size, kit.alpha(TEXT, a), weight="bold", tracking=-0.01 * size,
               shadow=(0, 6, 18, (0, 0, 0, int(120 * a))))
        lines = kit.wrap(c, g.tagline, hw, 30, "medium", lines=2)
        ly = ty + 56
        for line in lines:
            c.text(line, x, ly, 30, kit.alpha(DIM, a), weight="medium")
            ly += 40
        # stats
        store = self.app.storage
        mode = self._mode(g)
        best = store.best(g.id, mode)
        entry = store.game(g.id)
        earned = len(self.app.progress.earned(g.id))
        total = len(getattr(g, "achievements", []) or [])
        stats = [("Best" + (f" · {mode}" if mode else ""), g.fmt(best, mode) if best is not None else "—"),
                 ("Plays", str(store.plays(g.id))),
                 ("Time played", kit.fmt_time(float(entry.get("time", 0) or 0)))]
        if total:
            stats.append(("Trophies", f"{earned}/{total}"))
        sy = ly + 30
        sx = x
        for label, value in stats:
            c.text(label, sx, sy, 19, kit.alpha(FAINT, a), weight="semibold")
            c.text(value, sx, sy + 44, 36, kit.alpha(TEXT, a), weight="semibold")
            sx += max(c.measure(label, 19, "semibold"), c.measure(value, 36, "semibold")) + 52
        # actions
        by = sy + 92
        bx = m
        h = 78.0
        items = self._hero_items()
        for name in items:
            f = self.focus.get(name, 0.0)
            hv = 1.0 if self.hover == name else 0.0
            if name == "play":
                w = 236.0
                kit.pill(c, self.icons, bx, by, w, h, "Play", icon="play", primary=True, focus=max(f, 0.35), hover=hv,
                         size=30)
            elif name == "mode":
                many = len(g.modes) > 1
                w = max(200.0, c.measure(mode, 26, "bold") + (112 if many else 64))
                kit.pill(c, self.icons, bx, by, w, h, mode, focus=f, hover=hv, size=26)
                if many:
                    kit.chevron(c, bx + 30, by + h / 2, 16, -1, DIM)
                    kit.chevron(c, bx + w - 30, by + h / 2, 16, 1, DIM)
            else:
                w = h
                icon = ("heart" if store.is_favorite(g.id) else "heart_outline") if name == "fav" else "help"
                kit.round_button(c, self.icons, bx + w / 2, by + h / 2, h / 2, icon,
                                 active=name == "fav" and store.is_favorite(g.id), focus=f, hover=hv, color=theme.PINK)
            self.hits.append(((bx, by, w, h), name))
            bx += w + 18
        # the live preview
        px, py, pw, ph = self._preview_rect(W)
        c.rect(px - 2, py - 2, pw + 4, ph + 4, (255, 255, 255, 34), radius=32)
        c.image(self.preview, px, py, pw, ph, radius=30)
        c.gradient(px, py + ph * 0.6, pw, ph * 0.4, (0, 0, 0, 0), (0, 0, 0, 120), radius=30)

    def _draw_rows(self, c, W, H, budget) -> None:
        m = self._margin(W)
        base_y = 690.0
        with c.clip(0, 560, W, H - 560):
            for i, r in enumerate(self.rows):
                off = i - self.row_spring.value
                y = base_y + off * ROW_PITCH
                if y > H + 20 or y < base_y - ROW_PITCH:
                    continue
                a = max(0.0, min(1.0, 1.0 + off * 1.6)) if off < 0 else 1.0
                if a <= 0.01:
                    continue
                current = i == self.row
                title_color = TEXT if current else DIM
                c.text(r.title, m, y + 30, 28 if current else 26, kit.alpha(title_color, a), weight="bold")
                if r.key in theme.CATEGORIES:
                    tw = c.measure(r.title, 28 if current else 26, "bold")
                    c.text(f"{len(r.games)}", m + tw + 14, y + 30, 22, kit.alpha(FAINT, a), weight="semibold")
                if not r.games:
                    c.text("Nothing here yet", m, y + ROW_TITLE + 60, 24, kit.alpha(FAINT, a))
                    continue
                cy = y + ROW_TITLE
                for j, g in enumerate(r.games):
                    cx = m + j * (CARD_W + CARD_GAP) - r.scroll.value
                    if cx > W + 40 or cx + CARD_W < -40:
                        continue
                    self._draw_card(c, g, cx, cy, i, j, a, budget)
        # fade the lowest row into the edge of the screen
        c.gradient(0, H - 120, W, 120, (6, 7, 11, 0), (6, 7, 11, 230))

    def _draw_card(self, c, g, x, y, i, j, a, budget) -> None:
        f = self.card_focus.get(f"{i}:{j}", 0.0)
        grow = 1.0 + 0.1 * f
        w, h = CARD_W * grow, CARD_H * grow
        x -= (w - CARD_W) / 2
        y -= (h - CARD_H) / 2
        radius = 18.0
        color = g.color
        c.shadow(x, y, w, h, radius=radius, blur=26 + 30 * f, color=kit.alpha(kit.mix((0, 0, 0), color, f * 0.8),
                                                                              (0.55 + 0.25 * f) * a),
                 offset=(0, 10 + 8 * f))
        cover = self._cover(g, budget)
        if cover is None:
            c.gradient(x, y, w, h, kit.mix(color, (20, 20, 28), 0.55), (16, 16, 22), radius=radius)
        else:
            c.image(cover, x, y, w, h, radius=radius, color=(255, 255, 255, int(255 * a)))
        if f < 1:
            c.rect(x, y, w, h, (0, 0, 0, int(70 * (1 - f) * a)), radius=radius)
        c.gradient(x, y + h * 0.5, w, h * 0.5, (0, 0, 0, 0), (0, 0, 0, int(190 * a)), radius=radius)
        c.text(g.title, x + 18, y + h - 20, 23, kit.alpha(TEXT, a), weight="semibold")
        if self.app.storage.is_favorite(g.id):
            self.icons.draw(c, "heart", x + w - 26, y + 26, 22, kit.alpha(theme.PINK, a))
        if f > 0.01:
            kit.focus_ring(c, x, y, w, h, radius, f * a)
        self.hits.append(((x, y, w, h), f"card:{i}:{j}"))

    def _draw_hints(self, c, W, H) -> None:
        if self.input.last_device in ("mouse", "touch"):
            return
        m = self._margin(W)
        hints = [("Enter", "Play"), ("F", "Favorite"), ("H", "How to play"), ("/", "Search"), ("Q E", "Rows")]
        if self.current is not None and self.current.modes:
            hints.insert(2, ("M", "Mode"))
        x = m
        for key, label in hints:
            x += kit.keycap(c, x, H - 58, key, label, 18)

    def exit(self) -> None:
        self.release()

    def release(self) -> None:
        if not self._gpu_ready:
            return
        for tex in self._covers.values():
            tex.release()
        self._covers.clear()
        self.motes.release()
        self.preview.release()
        for t, f in self.backs:
            f.release()
            t.release()
        self.backs = []
        self._gpu_ready = False

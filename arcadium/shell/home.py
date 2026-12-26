"""The launcher: a toy room. Every game is a toy on the shelves with its name under it; the chosen one jumps into the arch and
plays, and the whole room takes on its colour.

Everything can be reached with the arrows or a gamepad alone: up from the shelves are the signs, down from them the row of Play.
Letters find a game by its name, so the shortcuts are on the keys that write nothing (``KEYS``). The mouse chooses with one click
and plays with another.
"""

from __future__ import annotations

import math

import pygame

from ..config import IS_WEB
from ..core.input import PAD_BACK, PAD_LB, PAD_LS, PAD_RB, PAD_RS, PAD_START, PAD_X, PAD_Y
from ..engine.host import EngineScene
from ..games.base import GameInfo, discover
from ..gfx import theme
from . import kit
from . import stage3d as st
from .brand import CREAM, SUN, draw_word
from .brand import TEXT as INK
from .kit import damp
from .room3d import ToyRoom
from .toys3d import ease

SHELF = {"hyperdrive": "action", "neon_highway": "action", "skyline_stack": "arcade", "block_roll": "puzzle", "marble_tilt": "puzzle", "lantern_maze": "puzzle"}
SIGNS, STAGE = ("daily", "trophies", "settings", "quit"), ("play", "mode", "help", "fav")
KEYS = {                                             # what: keyboard key, its cap, gamepad button, its cap
    "play": (None, "Enter", None, "A"), "quit": (None, "Esc", None, "B"),
    "help": (pygame.K_F1, "F1", PAD_RS, "RS"), "settings": (pygame.K_F2, "F2", PAD_START, "Start"),
    "trophies": (pygame.K_F4, "F4", PAD_LS, "LS"), "daily": (pygame.K_F5, "F5", PAD_BACK, "View"),
    "fav": (pygame.K_F6, "F6", PAD_X, "X"), "mode": (pygame.K_TAB, "Tab", PAD_Y, "Y"),
}
WRITTEN = (pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d)       # these move in the games; here they are letters
GOLD, FADED = (255, 208, 120), (118, 106, 118)
PLAY_TIME = 1.15                                     # seconds from Play to the game


def shelve(games: list) -> list:
    """The games on their shelves: rows of (kind, games), a kind that is too long going on to the next."""
    rows = []
    for key in ("action", "puzzle", "arcade", "classic"):
        some = sorted((g for g in games if SHELF.get(g.id, g.category) == key), key=lambda g: g.title)
        if some:
            per = math.ceil(len(some) / math.ceil(len(some) / st.COLS))
            rows += [(theme.CATEGORIES[key][0], some[i:i + per]) for i in range(0, len(some), per)]
    return rows


def round_the_edge(x, y, w, h, r, gap) -> list:
    """Places about ``gap`` apart, all the same, along a box with round corners."""
    bend, sides = r * math.pi / 2, (w - 2 * r, h - 2 * r)
    whole = 2 * sum(sides) + 4 * bend
    out = []
    for i in range(n := round(whole / gap)):
        d, cx, cy, turn = whole * i / n, x + r, y + r, 0
        for turn in range(4):                        # a side, then the corner after it
            dx, dy = round(math.cos(turn * math.pi / 2)), round(math.sin(turn * math.pi / 2))
            if d < sides[turn % 2]:
                out.append((cx + dx * d + dy * r, cy + dy * d - dx * r))
                break
            d -= sides[turn % 2]
            cx, cy = cx + dx * sides[turn % 2], cy + dy * sides[turn % 2]
            if d < bend:
                a = d / r + (turn - 1) * math.pi / 2
                out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
                break
            d -= bend
    return out


class ShellHome(EngineScene):
    music = "arcadium"
    toast_low = 160.0                                # notices stand above Play, not on it

    def __init__(self, app):
        super().__init__(app)
        self.shelves = shelve(discover())
        self.rows = [some for _kind, some in self.shelves]
        self.spots = {g.id: (i, j) for i, some in enumerate(self.rows) for j, g in enumerate(some)}
        last = max(self.spots, key=lambda g: app.storage.game(g).get("last", 0) or 0)       # where you left off, or the fox
        self.at = self.spots[last if app.storage.game(last).get("last") else "dune_runner"]
        self.zone, self.index = "shelves", 0         # shelves | signs | stage, and which sign or button
        self.query = ""
        self.lift = 0.0                              # how far Play has come, 0 to 1
        self.playing = False
        self.hover = None
        self.hits: list[tuple[tuple, str]] = []
        self.ring = None
        self.room = None
        self._dt = 1 / 60

    # ------------------------------------------------------------------ the chosen game
    @property
    def current(self) -> GameInfo:
        return self.rows[self.at[0]][self.at[1]]

    @property
    def calm(self) -> bool:
        return bool(self.app.settings["reduced_motion"])

    def select(self, game_id: str) -> None:
        self._choose(self.spots.get(game_id, self.at))

    def _choose(self, at: tuple) -> None:
        self.at = at
        if self.room:
            self.room.choose(at, self.calm)

    def found(self) -> list:
        """Where the games are whose name, or a word of it, starts with what was typed."""
        q = self.query.lower()
        return [at for g, at in self.spots.items() for name in (self.rows[at[0]][at[1]].title.lower(),) if name.startswith(q) or any(v.startswith(q) for v in name.split())]

    def mode(self, g: GameInfo) -> str | None:
        if not g.modes:
            return None
        saved = self.app.storage.game(g.id).get("mode")
        return saved if saved in g.modes else g.modes[g.default_mode]

    def record(self, g: GameInfo) -> str:
        """What the player has done in it."""
        store, mode = self.app.storage, self.mode(g)
        best, plays = store.best(g.id, mode), store.plays(g.id)
        if best is not None:
            return f"Best {g.fmt(best, mode)}"
        return f"Played {plays} time{'s' * (plays != 1)}" if plays else "Not played yet"

    def pins(self, g: GameInfo, daily: str | None) -> list:
        """The little badges at its place on the shelf."""
        out = [("heart", theme.PINK)] if self.app.storage.is_favorite(g.id) else []
        if g.id == daily:
            out.append(("flame", (255, 122, 20)))
        if g.achievements and len(self.app.progress.earned(g.id)) >= len(g.achievements):
            out.append(("trophy", (214, 142, 0)))
        return out

    # ------------------------------------------------------------------ actions
    def play(self) -> None:
        """The toy hops, the room goes dark round the arch, and the game opens. Asked again, it opens at once."""
        if self.query and not self.found():
            return
        if self.playing or self.calm:
            self._launch()
        else:
            self.playing = True
            if self.room:
                self.room.rush.submit(self.current.load_scene)          # its code is read while the curtain falls

    def _launch(self) -> None:
        self.playing, self.query = False, ""
        self.app.launch(self.current, self.mode(self.current))
        self.lift = 0.0

    def cycle_mode(self, step: int = 1) -> None:
        g = self.current
        if g.modes:
            self.app.storage.game(g.id)["mode"] = g.modes[(g.modes.index(self.mode(g)) + step) % len(g.modes)]
            self.app.storage.mark_dirty()

    def toggle_fav(self) -> None:
        self.app.storage.toggle_favorite(self.current.id)

    def open_help(self) -> None:
        from ..hub.routes import help_screen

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

    def ask_quit(self) -> None:
        from ..hub.routes import confirm_screen

        def quit_app():
            self.app.running = False

        if not IS_WEB:
            self.app.push(confirm_screen(self.app, "Quit Arcadium?", "Your progress is saved.", quit_app, "Quit"))

    def activate(self, name: str) -> None:
        if name.startswith("toy:"):
            at = tuple(int(v) for v in name.split(":")[1:])
            self.zone = "shelves"
            if at == self.at:
                self.play()
            else:
                self.query = ""
                self._choose(at)
            return
        {"play": self.play, "mode": self.cycle_mode, "fav": self.toggle_fav, "help": self.open_help, "daily": self.open_daily,
         "trophies": self.open_profile, "settings": self.open_settings, "quit": self.ask_quit}[name]()

    # ------------------------------------------------------------------ input
    def _items(self) -> tuple:
        if self.zone == "signs":
            return SIGNS
        return tuple(n for n in STAGE if n != "mode" or self.current.modes)

    def update(self, dt: float) -> None:
        super().update(dt)
        self._dt = dt
        inp = self.input
        if self.playing:
            self.lift = min(1.0, self.lift + dt / PLAY_TIME)
            if inp.pressed("back"):
                inp.consume()
                self.playing = False
            elif self.lift >= 1 or inp.pressed("confirm") or inp.clicked(1):
                inp.consume()
                self._launch()
            return
        self.lift = max(0.0, self.lift - 4 * dt)
        self._type(inp)
        self._keys(inp)
        self._mouse(inp)

    def _type(self, inp) -> None:
        before = self.query
        for ch in inp.text:
            if ch.isprintable() and len(self.query) < 18 and (ch != " " or self.query):
                self.query += ch
        if self.query and inp.key_pressed(pygame.K_BACKSPACE):
            self.query = self.query[:-1]
            inp.consume()
        if self.query != before:
            self.zone = "shelves"
            hit = self.found() if self.query else []
            if hit and self.at not in hit:
                self._choose(hit[0])

    def _keys(self, inp) -> None:
        for name, (key, _cap, pad, _button) in KEYS.items():
            if (key is not None and inp.key_pressed(key)) or (pad is not None and not inp.consumed and pad in inp.pressed_pad):
                inp.consume()
                self.activate(name)
                return
        if inp.pressed("back"):
            inp.consume()
            if self.query:
                self.query = ""
            elif self.zone != "shelves":
                self.zone = "shelves"
            else:
                self.ask_quit()
            return
        typing = self.query and pygame.K_SPACE in inp.pressed_keys
        if inp.pressed("confirm") and not typing:
            inp.consume()
            self.activate("play" if self.zone == "shelves" else self._items()[min(self.index, len(self._items()) - 1)])
            return
        for d, key, pad in ((-1, pygame.K_PAGEUP, PAD_LB), (1, pygame.K_PAGEDOWN, PAD_RB)):
            if inp.key_pressed(key) or (not inp.consumed and pad in inp.pressed_pad):
                self.zone = "shelves"
                self._shelf(max(0, min(len(self.rows) - 1, self.at[0] + d)))
        if any(k in inp.held_keys or k in inp.pressed_keys for k in WRITTEN):
            return
        for name, (di, dj) in {"left": (0, -1), "right": (0, 1), "up": (-1, 0), "down": (1, 0)}.items():
            if inp.nav(name):
                self._move(di, dj)

    def _shelf(self, i: int) -> None:
        self._choose((i, min(self.at[1], len(self.rows[i]) - 1)))

    def _move(self, di: int, dj: int) -> None:
        i, j = self.at
        if self.query:                               # among the games it found
            hit = self.found()
            if hit:
                self._choose(hit[(hit.index(self.at) + di + dj) % len(hit)] if self.at in hit else hit[0])
        elif self.zone != "shelves":
            if dj:
                self.index = max(0, min(len(self._items()) - 1, self.index + dj))
            elif di == (1 if self.zone == "signs" else -1):
                self.zone = "shelves"
        elif dj:
            self._choose((i, (j + dj) % len(self.rows[i])))
        elif 0 <= i + di < len(self.rows):
            self._shelf(i + di)
        else:
            self.zone, self.index = "signs" if di < 0 else "stage", 0

    def _mouse(self, inp) -> None:
        self.hover = None
        if inp.last_device not in ("mouse", "touch"):
            return
        mx, my = inp.mouse_pos
        for (x, y, w, h), name in reversed(self.hits):
            if x <= mx <= x + w and y <= my <= y + h:
                self.hover = name
                break
        if inp.clicked(1) and self.hover:
            inp.consume()
            self.activate(self.hover)

    # ------------------------------------------------------------------ drawing
    def prepare(self, gfx) -> float:
        """Get the room ready, a little in each frame (the intro asks too). Returns how far it is, 0 to 1."""
        if self.room is None:
            self.room = ToyRoom(gfx.ctx, self.rows, self.at)
        return self.room.prepare(gfx.frame(4))

    def draw_gpu(self, gfx) -> None:
        got = self.prepare(gfx)
        if got < 1:
            from .intro import draw_title

            draw_title(gfx, self.time, got, self.calm)
            return
        hit = self.found() if self.query else None
        self.room.update(self._dt, gfx.size, self.lift, hit is not None, self.calm)
        self.room.draw(gfx.frame(4), gfx.screen, hit or (), self.calm, self.time)
        W, _H = gfx.ui_size
        c = gfx.begin_ui()
        if self.lift > 0:
            self._curtain(c, W)
        if self.lift < 0.08:
            self.hits = []
            self._shelf_names(c, gfx.icons, hit)
            if self.app.top is self:                 # under a board the room is only a room
                draw_word(c, 62, 88, 62, CREAM, (255, 122, 20), lit=0.0 if self.calm else self.time)
                (self._signs if hit is None else self._search)(c, W, hit)
                self._stage(c, W)
        c.end()

    def _focused(self) -> str | None:
        if self.zone == "shelves" or self.input.last_device in ("mouse", "touch"):
            return None
        return self._items()[min(self.index, len(self._items()) - 1)]

    def _key(self, c, x: float, base: float, name: str | None, words: str, right: bool = False, cap: str = "", icon=None) -> float:
        """A key and what it does, which can also be clicked; returns where the next one starts."""
        dev = self.input.last_device
        cap = cap or KEYS[name][3 if dev == "gamepad" else 1]
        kw = 0 if dev == "touch" else c.measure(cap, 18, "bold") + 20
        ww = c.measure(words, 21, "semibold")
        wide = kw + (10 if kw else 0) + ww
        if right:
            x -= wide
        lit = name is not None and name in (self._focused(), self.hover)
        if name is not None:
            self.hits.append(((x - 10, base - 32, wide + 20, 49), name))
        if lit:
            c.rect(x - 12, base - 34, wide + 24, 53, SUN, radius=14)
        ink = INK if lit else CREAM
        if kw:
            c.rect(x, base - 24, kw, 33, (*ink, 34), radius=8, border=2, border_color=(*ink, 150))
            c.text(cap, x + kw / 2, base - 1, 18, ink, weight="bold", align="center")
        c.text(words, x + wide - ww, base, 21, ink, weight="semibold")
        return x - 30 if right else x + wide + 30

    def _signs(self, c, W: float, _hit) -> None:
        prog = self.app.progress
        ch = prog.challenge()
        words = {"quit": "Quit", "settings": "Settings", "trophies": f"Trophies {prog.count()} of {prog.total()}",
                 "daily": ("Today's game: done" if prog.played_on(ch.day) else "Today's game") if ch else "Today's game"}
        x = W - 56
        for name in reversed(SIGNS):
            x = self._key(c, x, 66, name, words[name], right=True)

    def _search(self, c, W: float, hit: list) -> None:
        said = f"{len(hit)} game{'s' * (len(hit) != 1)}" if hit else "No game by that name"
        wide = c.measure(self.query, 40, "bold") + c.measure(said, 24, "semibold") + 90
        c.rect(W - 56 - wide, 26, wide, 66, CREAM, radius=20)
        c.text(self.query, W - 56 - wide + 30, 73, 40, INK, weight="bold")
        c.text(said, W - 86, 69, 24, (150, 70, 0) if hit else (176, 30, 30), weight="semibold", align="right")
        self._key(c, W - 56 - wide - 30, 66, None, "Clear", right=True, cap="Esc")

    def _shelf_names(self, c, icons, hit) -> None:
        ch = self.app.progress.challenge()
        daily = ch.game_id if ch else None
        for i, some in enumerate(self.rows):
            for j, g in enumerate(some):
                at = (i, j)
                bx, by, bw, bh = self.room.box(at)
                mid, base, room = self.room.edge(at)
                full = c.measure(g.card_title, 16, "bold")
                size = min(16.0, 16.0 * (room - 5) / full)
                wide = full * size / 16
                name = f"toy:{i}:{j}"
                self.hits.append(((bx, by, bw, bh + 34), name))
                if at == self.at:
                    tag = room + 4
                    want = [mid - tag / 2, base - 21, tag, 30]
                    k = 1.0 if self.ring is None or self.calm else damp(0.0, 1.0, 20, self._dt)
                    self.ring = want if self.ring is None else [a + (b - a) * k for a, b in zip(self.ring, want, strict=True)]
                    rx, ry, rw, rh = self.ring
                    tall = min(bh + 4, i and base - 21 - self.room.edge((i - 1, j))[1] - 14 or bh)       # not over the name above
                    c.rect(rx, ry - tall, rw, rh + tall, (0, 0, 0, 0), radius=12, border=4, border_color=SUN)
                    c.rect(rx, ry, rw, rh, SUN, radius=9)
                elif self.hover == name:
                    c.rect(mid - wide / 2 - 8, base - 21, wide + 16, 30, (*SUN, 110), radius=9)
                c.text(g.card_title, mid, base, size, FADED if hit is not None and at not in hit else INK, weight="bold", align="center")
                if hit is None:
                    for n, (icon, colour) in enumerate(self.pins(g, daily)):
                        px, py = bx + bw - 13 - 29 * n, by + bh - 17
                        c.circle(px, py, 13, CREAM)
                        icons.draw(c, icon, px, py, 17, colour)

    def _stage(self, c, W: float) -> None:
        """The chosen game's words, Play and what else can be done with it."""
        g, px = self.current, W / 2 - 60
        room = px - 62 - 40
        c.text(g.title, 62, 966, kit.fit_text(c, g.title, room, 66, "bold", 30), CREAM, weight="bold")
        line = g.tagline.rstrip(".")
        c.text(line, 64, 1008, kit.fit_text(c, line, room, 27, "medium", 18), CREAM, weight="medium")
        got = len(self.app.progress.earned(g.id))
        state = "   ".join([self.shelves[self.at[0]][0], self.record(g)] + ([f"{got} of {len(g.achievements)} trophies"] if g.achievements else []))
        c.text(state, 64, 1046, kit.fit_text(c, state, room, 24, "semibold", 16), GOLD, weight="semibold")
        (ax, ay), (bx, by) = self.room.spot((st.ARCH[0] - 1.5, 4.0, 0)), self.room.spot((st.ARCH[0] + 1.5, 0.75, 0))
        self.hits += [((ax, ay, bx - ax, by - ay), "play"), ((px, 926, 300, 100), "play")]
        lit = "play" in (self._focused(), self.hover)
        up = 3 if lit else 0
        if lit:
            c.rect(px - 7, 919 - up, 314, 114, (0, 0, 0, 0), radius=33, border=4, border_color=CREAM)
        c.rect(px, 934, 300, 92, (176, 84, 10), radius=26)
        c.rect(px, 926 - up, 300, 90, (255, 176, 66) if lit else SUN, radius=26)
        if self.input.last_device == "touch":
            c.text("Play", px + 150, 985 - up, 42, INK, weight="bold", align="center")
        else:
            c.text("Play", px + 96, 985 - up, 42, INK, weight="bold", align="center")
            c.rect(px + 178, 951 - up, 92, 40, (255, 200, 110), radius=10)
            c.text(KEYS["play"][3 if self.input.last_device == "gamepad" else 1], px + 224, 978 - up, 21, INK, weight="bold", align="center")
        if g.modes:
            self._key(c, W - 56, 962, "mode", f"Mode: {self.mode(g)}", right=True)
        x = self._key(c, W - 56, 1006, "fav", "Favourite: yes" if self.app.storage.is_favorite(g.id) else "Favourite", right=True)
        self._key(c, x, 1006, "help", "How to play", right=True)
        if self.input.last_device == "gamepad":
            self._key(c, W - 56, 1050, None, "Next shelf", right=True, cap="LB RB")
        elif self.input.last_device != "touch":
            x = self._key(c, W - 56, 1050, None, "Find by name", right=True, cap="A-Z")
            self._key(c, x, 1050, None, "Choose", right=True, cap="Arrows")

    def _curtain(self, c, W: float) -> None:
        """Play: the bulbs run round the arch, then the game's own colour comes up from the toy and its name stands on it."""
        t, lift, room, g = self.time, self.lift, self.room, self.current
        for i, at in enumerate(st.bulbs()):
            x, y = room.spot(at)
            x, y = ((x / W * 2 - 1) - room.aim[0]) * room.zoom, ((1 - y / 540) - room.aim[1]) * room.zoom
            on = max(0.0, math.sin(i * 1.05 - t * 14)) * min(1.0, lift * 6)
            c.circle((x + 1) / 2 * W, (1 - y) * 540, 34 * on, (255, 214, 120, round(110 * on)))
        k = ease((lift - 0.46) / 0.3)
        if k > 0:
            c.circle(W / 2, 600, (W * 0.62 + 80) * min(1.0, k * 1.06), CREAM)
            c.circle(W / 2, 600, (W * 0.62 + 80) * k, g.color)
        k = ease((lift - 0.6) / 0.18)
        if k > 0:
            size = min(150.0, 150.0 * (W - 420) / c.measure(g.title, 150, "bold")) * (0.8 + 0.2 * k)
            wide, tall, a = c.measure(g.title, size, "bold") + 150, size * 1.9, round(255 * k)
            x0, y0 = W / 2 - wide / 2, 540 - tall / 2
            c.rect(x0, y0, wide, tall, (*CREAM, a), radius=44)
            c.rect(x0 + 34, y0 + 34, wide - 68, tall - 68, (*INK, a), radius=22)
            c.text(g.title, W / 2, 540 + size * 0.35, size, (*CREAM, a), weight="bold", align="center")
            for i, (x, y) in enumerate(round_the_edge(x0 + 17, y0 + 17, wide - 34, tall - 34, 27, 38)):
                lit = 0.5 + 0.5 * math.sin(i * 1.05 - t * 14)
                c.circle(x, y, 7.5, (255, round(130 + 80 * lit), round(30 + 90 * lit), a))

    def release(self) -> None:
        if self.room:
            self.room.release()

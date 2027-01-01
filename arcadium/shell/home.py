"""The launcher: the chosen game's picture fills the screen, and choosing a game switches on the light that belongs to it.

On top of it is little: the name, Play, one row of games and one menu. Everything can be reached with the arrows or a gamepad
alone: up from the row are Play and what stands beside it, then the menu. Letters find a game by its name, so the shortcuts are
on the keys that write nothing (``KEYS``). The mouse chooses with one click and plays with another.
"""

from __future__ import annotations

import pygame

from ..config import IS_WEB
from ..core.input import PAD_BACK, PAD_LB, PAD_LS, PAD_RB, PAD_RS, PAD_START, PAD_X, PAD_Y
from ..engine.atlas import Atlas
from ..engine.host import EngineScene
from ..games.base import GameInfo, discover
from ..gfx import theme
from . import kit
from .brand import DIM, FONT, INK, LAMP, TEXT, draw_mark
from .kit import damp
from .lights import FOLDER, LIGHTS, Pictures, ease, light_of, strength

KIND = {"hyperdrive": "action", "neon_highway": "action", "skyline_stack": "arcade", "hex_pulse": "arcade", "block_roll": "puzzle", "marble_tilt": "puzzle", "lantern_maze": "puzzle"}
FIRST = "lantern_maze"                               # what is chosen before anything was played
KEYS = {                                             # what: keyboard key, its cap, gamepad button, its cap
    "menu": (None, "Esc", PAD_START, "Start"),
    "help": (pygame.K_F1, "F1", PAD_RS, "RS"), "settings": (pygame.K_F2, "F2", None, ""),
    "trophies": (pygame.K_F4, "F4", PAD_LS, "LS"), "daily": (pygame.K_F5, "F5", PAD_BACK, "View"),
    "fav": (pygame.K_F6, "F6", PAD_X, "X"), "mode": (pygame.K_TAB, "Tab", PAD_Y, "Y"),
}
WRITTEN = (pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d)       # these move in the games; here they are letters
PLAY_TIME = 0.7                                      # seconds from Play to the game
LEFT, TILE, STEP, GAP = 112.0, 132.0, 152.0, 44.0    # the left edge; a tile, the next one, and what a new kind adds
BIG = 168.0                                          # the chosen tile
ROW = 968.0                                          # the middle of the row
SOFT = (0, 1, 7, (0, 0, 0, 150))                      # under small words, which stand on any picture


def in_a_row(games: list) -> list:
    """The games in their order: kind by kind, in each those with a light of their own first."""
    kind = lambda g: KIND.get(g.id, g.category)  # noqa: E731
    return sorted((g for g in games if kind(g) in theme.CATEGORIES), key=lambda g: (list(theme.CATEGORIES).index(kind(g)), g.id not in LIGHTS, g.title))


class ShellHome(EngineScene):
    music = "arcadium"
    toast_low = 250.0                                # notices stand above the row

    def __init__(self, app):
        super().__init__(app)
        self.games = in_a_row(discover())
        self.kinds = [KIND.get(g.id, g.category) for g in self.games]
        self.spots = {g.id: i for i, g in enumerate(self.games)}
        last = max(self.spots, key=lambda g: app.storage.game(g).get("last", 0) or 0)       # where you left off
        self.at = self.spots[last if app.storage.game(last).get("last") else FIRST]
        self.zone, self.index = "row", 0             # row | stage | menu, and which of the things beside Play
        self.query = ""
        self.lift = 0.0                              # how far Play has come, 0 to 1
        self.playing = False
        self.hover = None
        self.hits: list[tuple[tuple, str]] = []
        self.near = [float(i == self.at) for i in range(len(self.games))]                   # how chosen each tile looks
        self.scroll = None
        self.words = 0.0                             # how far the words have come in
        self.pictures = self.tiles = None
        self.open = False                            # whether the first picture was there
        self.stills: dict = {}                       # the pictures of games without a light of their own
        self._dt = 1 / 60

    # ------------------------------------------------------------------ the chosen game
    @property
    def current(self) -> GameInfo:
        return self.games[self.at]

    @property
    def calm(self) -> bool:
        return bool(self.app.settings["reduced_motion"])

    def select(self, game_id: str) -> None:
        self._choose(self.spots.get(game_id, self.at))

    def _choose(self, at: int) -> None:
        if at != self.at:
            self.at, self.words = at, 0.0
        self._light()

    def _light(self) -> None:
        """Switch on the chosen game's light, and have its neighbours ready."""
        if self.pictures:
            row = self.row()
            i = row.index(self.at) if self.at in row else 0
            self.pictures.choose(self.current.id, [self.games[n].id for n in row[max(0, i - 2):i + 3] if n != self.at])

    def found(self) -> list:
        """Which games have a name, or a word in it, that starts with what was typed."""
        q = self.query.lower()
        return [i for i, g in enumerate(self.games) if g.title.lower().startswith(q) or any(v.startswith(q) for v in g.title.lower().split())]

    def row(self) -> list:
        """The games the row shows: all, or those that were found."""
        return (self.found() if self.query else None) or list(range(len(self.games)))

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

    # ------------------------------------------------------------------ actions
    def play(self) -> None:
        """The light flares, the picture comes closer and the game opens. Asked again, it opens at once."""
        if self.query and not self.found():
            return
        if self.playing or self.calm:
            self._launch()
        else:
            self.playing = True
            if self.pictures:
                self.pictures.pool.submit(self.current.load_scene)      # its code is read meanwhile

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

    def open_play(self) -> None:
        from ..hub.routes import profile_screen

        self.app.push(profile_screen(self.app, 1))

    def ask_quit(self) -> None:
        from ..hub.routes import confirm_screen

        def quit_app():
            self.app.running = False

        if not IS_WEB:
            self.app.push(confirm_screen(self.app, "Quit Arcadium?", "Your progress is saved.", quit_app, "Quit"))

    def open_menu(self) -> None:
        from .menus import MenuSheet

        self.app.push(MenuSheet(self.app, self))

    def activate(self, name: str) -> None:
        if name.startswith("game:"):
            at = int(name[5:])
            self.zone = "row"
            if at == self.at:
                self.play()
            else:
                self._choose(at)
            return
        {"play": self.play, "mode": self.cycle_mode, "fav": self.toggle_fav, "help": self.open_help, "daily": self.open_daily,
         "trophies": self.open_profile, "settings": self.open_settings, "menu": self.open_menu}[name]()

    # ------------------------------------------------------------------ input
    def _items(self) -> tuple:
        if self.zone == "menu":
            return ("menu",)
        return tuple(n for n in ("play", "mode", "help", "fav") if n != "mode" or self.current.modes)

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
            self.zone = "row"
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
            elif self.zone != "row":
                self.zone = "row"
            else:
                self.open_menu()
            return
        typing = self.query and pygame.K_SPACE in inp.pressed_keys
        if inp.pressed("confirm") and not typing:
            inp.consume()
            self.activate("play" if self.zone == "row" else self._items()[min(self.index, len(self._items()) - 1)])
            return
        for d, key, pad in ((-1, pygame.K_PAGEUP, PAD_LB), (1, pygame.K_PAGEDOWN, PAD_RB)):
            if inp.key_pressed(key) or (not inp.consumed and pad in inp.pressed_pad):
                self._kind(d)
        if any(k in inp.held_keys or k in inp.pressed_keys for k in WRITTEN):
            return
        for name, d in (("left", -1), ("right", 1)):
            if inp.nav(name):
                if self.zone == "row":
                    self._along(d)
                else:
                    self.index = max(0, min(len(self._items()) - 1, self.index + d))
        for name, d in (("up", 1), ("down", -1)):
            if inp.nav(name) and not self.query:
                zones = ("row", "stage", "menu")
                self.zone, self.index = zones[max(0, min(2, zones.index(self.zone) + d))], 0

    def _along(self, d: int) -> None:
        row = self.row()
        self._choose(row[(row.index(self.at) + d) % len(row)] if self.at in row else row[0])

    def _kind(self, d: int) -> None:
        """On to the first game of the next kind, or back to the first of this one or the last."""
        self.zone, self.query = "row", ""
        first = [i for i, k in enumerate(self.kinds) if not i or self.kinds[i - 1] != k]
        some = [i for i in first if i > self.at] if d > 0 else [i for i in first if i < self.at][::-1]
        self._choose(some[0] if some else first[0] if d > 0 else first[-1])

    def _mouse(self, inp) -> None:
        self.hover = None
        if inp.last_device not in ("mouse", "touch"):
            return
        if inp.wheel:
            row = self.row()
            i = row.index(self.at) if self.at in row else 0
            self._choose(row[max(0, min(len(row) - 1, i - (1 if inp.wheel > 0 else -1)))])
        mx, my = inp.mouse_pos
        for (x, y, w, h), name in reversed(self.hits):
            if x <= mx <= x + w and y <= my <= y + h:
                self.hover = name
                break
        if inp.clicked(1) and self.hover:
            inp.consume()
            self.activate(self.hover)

    # ------------------------------------------------------------------ drawing
    def _still(self, game: str) -> pygame.Surface:
        """The picture of a game that has no light of its own."""
        if game not in self.stills:
            from ..hub.home import render_thumbnail

            self.stills[game] = render_thumbnail(self.games[self.spots[game]], (1280, 720), 0.6)
        return self.stills[game]

    def prepare(self, gfx) -> float:
        """Get the pictures ready, a little in each frame (the intro asks too). Returns how far it is, 0 to 1."""
        if self.open:                                # from then on a picture that is late only comes late
            return 1.0
        if self.pictures is None:
            self.pictures = Pictures(gfx.ctx, self._still)
            self.waiting, self.cut = list(self.games), Atlas(gfx.ctx)
            self._light()
        end = pygame.time.get_ticks() + 12
        while self.waiting and pygame.time.get_ticks() < end:
            self._cut(self.waiting.pop())
            if not self.waiting:
                self.cut.build()
                self.tiles = self.cut
        if self.waiting:
            return 0.95 * (1 - len(self.waiting) / len(self.games))
        self.pictures.update(0.0)
        self.open = self.current.id in self.pictures.ready
        return 1.0 if self.open else 0.95

    def _cut(self, g: GameInfo) -> None:
        """A game's square tile, with round corners."""
        from ..hub.home import rounded

        n = 288
        if g.id in LIGHTS:
            im = pygame.image.load(str(FOLDER / f"{g.id}-tile.jpg"))
        else:
            im = self._still(g.id)
            h = im.get_height()
            im = im.subsurface((round((im.get_width() - h) * light_of(g.id).at), 0, h, h))
        self.cut.add(g.id, rounded(pygame.transform.smoothscale(im.convert_alpha(), (n, n)), round(n * 0.13)))

    def draw_gpu(self, gfx) -> None:
        got = self.prepare(gfx)
        if got < 1:
            from .intro import draw_title

            draw_title(gfx, self.time, got, self.calm)
            return
        W, H = gfx.ui_size
        on_top = self.app.top is self
        mx, my = self.input.mouse_pos if on_top and self.input.last_device == "mouse" else (W / 2, H / 2)
        self.pictures.update(self._dt, (max(-1.0, min(1.0, mx / W * 2 - 1)), max(-1.0, min(1.0, 1 - my / H * 2))))
        self.words = min(1.0, self.words + self._dt / 0.32)
        self.pictures.draw(gfx.screen, gfx.size, lift=self.lift, words=1.0 - ease(self.lift * 3), calm=self.calm)
        a = 1.0 - ease(self.lift * 4)
        self.hits = []
        if a <= 0 or not on_top:                     # under a board there is only the picture
            return
        c = gfx.begin_ui(FONT)
        self._top(c, gfx.icons, W, a)
        self._stage(c, gfx.icons, W, a)
        self._row(c, gfx.icons, W, a)
        c.end()

    def _lit(self, name: str) -> tuple[bool, bool]:
        """Whether something has the focus, and whether the pointer is on it."""
        by_hand = self.input.last_device in ("mouse", "touch")
        focus = self.zone != "row" and not by_hand and self._items()[min(self.index, len(self._items()) - 1)] == name
        return focus, self.hover == name

    def _cap(self, name: str) -> str:
        dev = self.input.last_device
        return KEYS[name][3] if dev == "gamepad" else "" if dev == "touch" else KEYS[name][1]

    def _top(self, c, icons, W: float, a: float) -> None:
        burn = strength(light_of(self.current.id).kind, self.words * 0.32 + 0.4, True)
        draw_mark(c, LEFT, 62, 38, kit.alpha(TEXT, a), kit.alpha(LAMP, a * burn))
        c.text("Arcadium", LEFT + 46, 94, 32, kit.alpha(TEXT, a), weight="semibold")
        focus, over = self._lit("menu")
        wide = c.measure("Menu", 28, "medium")
        x = W - LEFT - wide
        if focus or over:
            c.rect(x - 24, 52, wide + 48, 60, kit.alpha(TEXT, a * (1.0 if focus else 0.16)), radius=30)
        c.text("Menu", x, 92, 28, kit.alpha(INK if focus else TEXT, a), weight="medium")
        self.hits.append(((x - 24, 52, wide + 48, 60), "menu"))
        x -= 64
        if self.query:
            hit = self.found()
            said = f"{len(hit)} game{'s' * (len(hit) != 1)} found" if hit else "No game by that name"
            n, q = c.measure(said, 24), c.measure(self.query, 30, "semibold")
            box = n + q + 108
            c.rect(x - box, 50, box, 64, kit.alpha((*INK, 215), a), radius=32)
            icons.draw(c, "search", x - box + 36, 82, 26, kit.alpha(DIM, a))
            c.text(self.query, x - box + 62, 93, 30, kit.alpha(TEXT, a), weight="semibold")
            c.text(said, x - 26, 91, 24, kit.alpha(DIM, a), align="right")
        elif self.input.last_device not in ("gamepad", "touch"):
            c.text("Type a name to find a game", x, 91, 24, kit.alpha(TEXT, 0.85 * a), align="right", shadow=SOFT)
            icons.draw(c, "search", x - c.measure("Type a name to find a game", 24) - 26, 82, 24, kit.alpha(DIM, a))

    def _stage(self, c, icons, W: float, a: float) -> None:
        """The chosen game's words, Play and what stands beside it."""
        g, k = self.current, 1.0 if self.calm else ease(self.words)
        up = (1 - k) * 14
        size = kit.fit_text(c, g.title, W * 0.56, 112, "display", 60)
        c.text(g.title, LEFT - size * 0.05, 582 + up, size, kit.alpha(TEXT, a * k), weight="display", tracking=-0.018 * size)
        c.text(g.tagline.rstrip("."), LEFT, 642 + up, 30, kit.alpha(TEXT, a * k), shadow=SOFT)
        got = len(self.app.progress.earned(g.id))
        done = self.record(g).replace("Not played yet", "")
        if got:
            done += f"     {got} of {len(g.achievements)} trophies"
        c.text(done, LEFT, 582 - size - 4 + up, 25, kit.alpha(LAMP, a * k), weight="medium", shadow=SOFT)
        focus, over = self._lit("play")
        grow = 4 if focus or over else 0
        cap = "" if self.input.last_device == "touch" else "A" if self.input.last_device == "gamepad" else "Enter"
        wide = 236.0 if cap else 196.0
        c.rect(LEFT - grow, 690 - grow, wide + 2 * grow, 72 + 2 * grow, kit.alpha((255, 255, 255), a), radius=36 + grow)
        if focus:
            kit.focus_ring(c, LEFT - grow, 690 - grow, wide + 2 * grow, 72 + 2 * grow, 36 + grow, a, (255, 255, 255))
        c.text("Play", LEFT + 44, 726, 32, kit.alpha(INK, a), weight="semibold", anchor="middle")
        if cap:
            c.text(cap, LEFT + wide - 32, 726, 22, kit.alpha((96, 99, 110), a), weight="medium", align="right", anchor="middle")
        self.hits.append(((LEFT, 690, wide, 72), "play"))
        x = LEFT + wide + 20
        loved = self.app.storage.is_favorite(g.id)
        for name, words, icon in (("mode", self.mode(g), None), ("help", "How to play", "help"), ("fav", "Favourite", "heart" if loved else "heart_outline")):
            if name == "mode" and not g.modes:
                continue
            focus, over = self._lit(name)
            said = f"{words}" if name == "mode" else words if focus or over else ""       # an icon says its name when it is meant
            tw = c.measure(said, 26, "medium") if said else 0.0
            w = tw + 56 if not icon else 72 + (tw + 16 if said else 0)
            c.rect(x, 690, w, 72, kit.alpha((255, 255, 255) if focus else (0, 0, 0, 110), a), radius=36, border=2,
                   border_color=kit.alpha((255, 255, 255, 150 if over else 70), a))
            ink = kit.alpha(INK if focus else TEXT, a)
            if icon:
                icons.draw(c, icon, x + 36, 726, 30, kit.alpha(LAMP, a) if name == "fav" and loved and not focus else ink)
            if said:
                c.text(said, x + (28 if not icon else 64), 726, 26, ink, weight="medium", anchor="middle")
            self.hits.append(((x, 690, w, 72), name))
            x += w + 14

    def _row(self, c, icons, W: float, a: float) -> None:
        row = self.row()
        none = bool(self.query) and not self.found()
        spot, x, starts = {}, LEFT, []
        for n, i in enumerate(row):                  # where each one is, before the row moves
            if not n or self.kinds[i] != self.kinds[row[n - 1]]:
                x += GAP if n else 0
                starts.append((x, self.kinds[i]))
            spot[i] = x
            x += STEP
        end = x - STEP + BIG + LEFT
        want = max(0.0, min(spot.get(self.at, LEFT) - LEFT - 2 * STEP, end - W))
        fast = 1000 if self.calm or self.scroll is None else 14
        self.scroll = damp(self.scroll or 0.0, want, fast, self._dt)
        for i in range(len(self.near)):
            self.near[i] = damp(self.near[i], float(i == self.at), fast, self._dt)
        # the kinds' names stay in view while their games pass
        for n, (sx, kind) in enumerate(starts):
            stop = starts[n + 1][0] if n + 1 < len(starts) else 1e9
            name = theme.CATEGORIES[kind][0]
            at = max(sx - self.scroll, min(LEFT, stop - self.scroll - c.measure(name, 22, "medium") - 30))
            if -300 < at < W:
                here = self.kinds[self.at] == kind
                c.text(name, at, 852, 22, kit.alpha(TEXT, a if here else 0.72 * a), weight="medium", shadow=SOFT)
        ch = self.app.progress.challenge()
        push = 0.0
        for i in row:
            k = self.near[i]
            z = TILE + (BIG - TILE) * k
            left = spot[i] - self.scroll + push
            push += z - TILE
            name = f"game:{i}"
            if left > W or left + z < 0:
                continue
            over = self.hover == name
            on = 0.55 + 0.45 * max(k, 0.6 * over)
            on *= 0.35 if none else 1
            shade = round(255 * on)
            g = self.games[i]
            c.sprite(self.tiles, g.id, left + z / 2, ROW, scale=z / 288, color=(shade, shade, shade, round(255 * a)))
            if k > 0.02:
                c.rect(left - 7, ROW - z / 2 - 7, z + 14, z + 14, (0, 0, 0, 0), radius=z * 0.13 + 7, border=4, border_color=(255, 255, 255, round(255 * k * a)))
            pins = self.pins(g, ch.game_id if ch else None)
            for n, (icon, colour) in enumerate(pins):
                px, py = left + z - 24 - 32 * n, ROW - z / 2 + 24
                c.circle(px, py, 14, (*INK, round(225 * a)))
                icons.draw(c, icon, px, py, 17, kit.alpha(colour, a))
            self.hits.append(((left - 8, ROW - z / 2 - 8, z + 16, z + 16), name))

    def pins(self, g: GameInfo, daily: str | None) -> list:
        """The little badges on its tile: a favourite, today's game, every trophy earned."""
        out = [("heart", LAMP)] if self.app.storage.is_favorite(g.id) else []
        if g.id == daily:
            out.append(("flame", LAMP))
        if g.achievements and len(self.app.progress.earned(g.id)) >= len(g.achievements):
            out.append(("trophy", LAMP))
        return out

    def release(self) -> None:
        if self.pictures:
            self.pictures.release()
            self.cut.release()

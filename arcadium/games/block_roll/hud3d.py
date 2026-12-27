"""Tumble Block's interface over a level in the engine window, in UI pixels (1080 tall).

Tablets of the temple's own stone, inlaid with gold and dark in the colour of the lake they hang over. On the left the level;
in the middle your moves, a small block that tips along a path of floors towards two stars; on the right what else can be done;
and below a dial with the plan of the temple, turned the way you see it. Before the first move a level says what its stars are
for and points at whatever is new. When the block is home a panel awards the stars one by one, shows which moves brought it
closer and which did not, and asks where to go.

It only reads the game's state; moments it should react to arrive through ``event``. With reduced motion nothing slides, flies
or tips: things are simply there, or not.
"""

from __future__ import annotations

import math

import pygame

from ...engine.text import font_data
from ...shell import kit
from . import art3d, rules
from .game import FIRST, NLEVELS, STARS_AT, count, goals, two_stars
from .rules import FRAGILE, HARD, SOFT, TELE

MARGIN = 44.0
GOLD, GOLD_HI, SPENT = (255, 210, 104), (255, 236, 184), (150, 150, 162)
STONE = {"meadow": (15, 34, 38), "dusk": (42, 20, 44), "frost": (12, 28, 50), "neon": (22, 15, 50)}        # the tablets, over each lake
UNLIT = (255, 255, 255, 52)
BUTTON = 30.0                                           # the round buttons' radius
DIAL = 50.0                                             # the dial's
KEY = 42.0                                              # the arrows' on the screen, and how far they stand from their middle
REACH = 78.0
NARROW = 1240.0                                         # a window with less width than this has its buttons down the side
VEIL = 0.5                                              # seconds for the haze to clear from a new level
TITLE_FOR, FLIGHT = 0.95, 0.42                          # a new level's name stands this long, then goes to its tablet
PANEL_IN = 0.85                                         # the closing panel comes once the gold has risen
PANEL = (900.0, 452.0)
TOP = ("levels", "hint", "undo", "restart")             # the buttons at the top, from the right
ARROWS = {"up": rules.UP, "down": rules.DOWN, "left": rules.LEFT, "right": rules.RIGHT}
NAMES = ("A", "B")
WAYS_ON = {"next": ("Next level", "forward", 268.0), "again": ("Again", "restart", 196.0), "levels": ("Levels", "grid", 196.0)}

# what is new on a level, said where it lies, until the level has been cleared once
CALLS = {0: (("goal", "Stand the block up in here"),), FIRST[FRAGILE]: (("clay", "Cross cracked floors lying down"),),
         FIRST[SOFT]: (("round", "Touch a round plate"), ("bridge", "and its bridge comes up")),
         FIRST[HARD]: (("square", "Square plates need the block standing up"),), FIRST[TELE]: (("gate", "Stand here to part the block in two"),)}
# and hints for when they matter, each shown twice at most, ever
TIP_TIME, TIP_GAP, TIP_TIMES = 6.0, 2.0, 2


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def pop(k: float) -> float:
    """0 to 1, a little too far on the way."""
    k = max(0.0, min(1.0, k)) - 1.0
    return 1.0 + 2.2 * k ** 3 + 1.2 * k ** 2


def wide(text: str, size: float, weight: str = "semibold", tracking: float = 0.0) -> float:
    return font_data(weight).measure(text, size, tracking)


def controls(device: str) -> tuple:
    """How to roll and look round, for what the player holds: (key, what it does)."""
    if device == "gamepad":
        return ("D-pad", "Roll"), ("LB RB", "Turn the view")
    if device == "touch":
        return (("Swipe", "or tap the arrows to roll"),)
    if device == "mouse":
        return (("Drag", "or click the arrows to roll"),)
    return ("Arrows", "Roll"), ("Q E", "Turn the view")


class Hud:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.icons = host.gfx.icons
        self.t = 0.0
        self.since = 9.0                                # seconds a new level has been there
        self.notes: list = []                           # [text, colour, size, age, life, where in the engine's world]
        self.at = 0.0                                   # how far along its path the small block is
        self.star_t = [9.0, 9.0]                        # seconds since the third and the second star went or came back
        self.stars_left = 3
        self.key_a = self.pad_a = self.touch_a = self.twin_a = self.ready_a = 0.0
        self.play_a = 1.0                               # how much there is of everything but the closing panel
        self.waited = 0.0                               # seconds a level has kept the player waiting
        self.tip: list | None = None                    # [name, words, seconds]
        self.tip_wait = TIP_GAP
        self.tips_done: set = set()                     # in this game
        self.parted = 0                                 # moves made since the block was parted
        self.steered: set = set()                       # and the cubes that have been steered since
        self.lost_star = False                          # a star has just gone

    # ------------------------------------------------------------------ where things are, for the pointer
    def _edges(self) -> tuple:
        cx = self.view.ui_size[0] / 2
        half = min(cx, 960.0) - MARGIN                  # a wide screen keeps it all near the middle
        return cx - half, cx + half

    @property
    def narrow(self) -> bool:
        return self.view.ui_size[0] < NARROW

    def _button(self, key: str) -> tuple:
        """A round button's middle and its radius."""
        (left, right), h = self._edges(), self.view.ui_size[1]
        if key in TOP or key == "pause":
            i = (*TOP, "pause").index(key)
            return (right - BUTTON, 64.0 + 78.0 * i, BUTTON) if self.narrow else (right - BUTTON - 78.0 * i, 64.0, BUTTON)
        if key in ("rot_l", "rot_r"):
            return left + BUTTON + (0.0 if key == "rot_l" else 2 * (BUTTON + DIAL + 12)), h - 34.0 - DIAL, BUTTON
        mx, my = right - REACH - KEY - 10, h - REACH - KEY - 34
        a = self._way(key)
        return mx + math.cos(a) * REACH, my + math.sin(a) * REACH, KEY

    @staticmethod
    def _way(key: str) -> float:
        """The way an arrow key rolls the block over the screen: the view is always turned a little off the floors' rows."""
        return {"up": -math.pi / 2, "down": math.pi / 2, "left": math.pi, "right": 0.0}[key] - art3d.YAW

    def button_rect(self, key: str) -> pygame.Rect:
        if key == "swap":
            x, y, w, h = self._swap_at()
            return pygame.Rect(round(x), round(y), round(w), round(h))
        x, y, r = self._button(key)
        return pygame.Rect(round(x - r), round(y - r), round(2 * r), round(2 * r))

    def has(self, key: str) -> bool:
        """Whether a button is there to be pressed: the arrows only come for a finger or the mouse."""
        return key not in ARROWS or self.pad_a > 0.5

    def on_pause(self, at) -> bool:
        """Whether a finger is on the pause button, which only a touch screen gets."""
        x, y, r = self._button("pause")
        return self.game.input.last_device == "touch" and math.dist(at, (x, y)) <= r + 8

    @property
    def _dial_end(self) -> float:
        return self._button("rot_r")[0] + BUTTON

    def _swap_at(self) -> tuple:
        """The two cubes to choose from: by the arrows for a finger or the mouse, otherwise by the dial."""
        w, h, H = 132.0, 68.0, self.view.ui_size[1]
        if self.pad_a > 0.5:
            return self._edges()[1] - REACH - KEY - 10 - REACH - KEY - 30 - w, H - 34 - h, w, h
        return self._dial_end + 24, H - 34 - DIAL - h / 2, w, h

    def _tag_w(self) -> float:
        g = self.game
        return max(wide(g.level.name, 34, "bold"), wide(self._label(), 15, tracking=0.12), 112 + wide(self._best(), 20), 200) + 56

    def _path(self) -> tuple:
        """The tablet with the moves: its left and right edge, and how far it is from floor to floor on its path."""
        left = self._edges()[0] + self._tag_w() + 16
        right = self._button("levels")[0] - BUTTON - 16 if self.narrow else self._button("pause" if self.touch_a > 0.02 else "restart")[0] - BUTTON - 16
        n = two_stars(self.game.par)
        step = min(28.0, (min(right - left, 640.0) - 184) / n)
        w = 184 + n * step
        x = max(left, min(right - w, self.view.ui_size[0] / 2 - w / 2))
        return x, x + w, step

    def _seat(self, w: float) -> tuple[float, float]:
        """Where something ``w`` wide can go at the bottom: its middle, and how far up it has to be to clear what is there."""
        W = self.view.ui_size[0]
        left, right = self._dial_end + 22, self._edges()[1]
        if self.pad_a > 0.5:
            right = (self._swap_at()[0] if self.twin_a > 0.02 else right - 2 * (REACH + KEY) - 10) - 20
        elif self.twin_a > 0.02:
            left += 160
        if w > right - left:
            return W / 2, 262.0 if self.pad_a > 0.5 else 112.0
        return max(left + w / 2, min(right - w / 2, W / 2)), 0.0

    def panel_rect(self) -> tuple:
        """The closing panel."""
        W, H = self.view.ui_size
        w, h = min(PANEL[0], W - 48), PANEL[1]
        return W / 2 - w / 2, H * 0.47 - h / 2, w, h

    def choice_rect(self, key: str) -> pygame.Rect:
        """A way on from a finished level: the pills under the panel."""
        keys = self.game.choices()
        _x, y, _w, h = self.panel_rect()
        total = sum(WAYS_ON[k][2] for k in keys) + 18 * (len(keys) - 1)
        i = keys.index(key)
        x = self.view.ui_size[0] / 2 - total / 2 + sum(WAYS_ON[k][2] + 18 for k in keys[:i])
        return pygame.Rect(round(x), round(y + h + 26), round(WAYS_ON[key][2]), 72)

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g = self.game
        if kind == "roll":
            self.parted += g.state[0] == 1
            self.steered.add(kw["which"])
        elif kind == "star":
            now = kw["stars"]
            for i, stars in enumerate((3, 2)):
                if (now >= stars) != (self.stars_left >= stars):
                    self.star_t[i] = 0.0
            self.lost_star = now < self.stars_left
            self.stars_left = now
        elif kind == "split":
            self.parted, self.steered = 0, set()
        elif kind == "start":
            self.notes, self.star_t, self.stars_left, self.lost_star = [], [9.0, 9.0], 3, False
            if kw.get("intro"):
                self.since, self.at, self.play_a = 0.0, 0.0, 1.0
                self.tip, self.tip_wait = None, TIP_GAP
        elif kind == "toggled":
            for cell in kw["cells"]:
                k, group = g.level.tiles[cell]
                if k in (rules.SOFT, rules.HARD) and group in kw["groups"]:
                    x, _y, z = self.view.spot(cell, 0.0)
                    up = g.state[-1] >> group & 1
                    self._note(f"Bridge {'up' if up else 'down'}", kit.mix(art3d.GROUPS[group], (255, 255, 255), 0.35), 27, 1.2, (x, 1.7, z))

    def _note(self, text: str, colour, size: float, life: float, where) -> None:
        self.notes = [*self.notes[-3:], [text, colour, size, 0.0, life, where]]

    def update(self, dt: float) -> None:
        g, calm = self.game, self.view.calm
        self.t += dt
        self.since += dt * (3.0 if g.first_move else 1.0)          # whoever is on the way already has read it
        self.star_t = [t + dt for t in self.star_t]
        self.at = float(g.moves) if calm else self.at + (g.moves - self.at) * (1.0 - math.exp(-14 * dt))
        if abs(self.at - g.moves) < 0.004:
            self.at = float(g.moves)
        for n in self.notes:
            n[3] += dt
        self.notes = [n for n in self.notes if n[3] < n[4]]
        device = g.input.last_device
        waits = not g.first_move and g.phase in ("idle", "intro", "drop") and not g.over
        for name, on in (("key_a", device in ("keyboard", "gamepad")), ("pad_a", device in ("mouse", "touch")), ("touch_a", device == "touch"),
                         ("twin_a", g.state[0] == 1 and g.phase != "win"), ("ready_a", waits), ("play_a", not (g.phase == "win" and g.win_t > 0.6))):
            setattr(self, name, float(on) if calm else kit.damp(getattr(self, name), float(on), 9, dt))
        self._teach(dt)

    # ------------------------------------------------------------------ hints, when they matter
    def _tips(self) -> dict:
        """What is said, in the words of what the player holds."""
        g = self.game
        hand = {"touch": "Tap", "mouse": "Click"}.get(g.input.last_device)
        if hand:
            undo, hint, turn = f"{hand} undo to take", f"{hand} the lamp to see", f"{hand} the arrows by the dial to look from another side"
        else:
            undo, hint, turn = f"{g.key('undo')} takes", f"{g.key('hint')} shows", f"{g.key('rot_l')} and {g.key('rot_r')} turn the view"
        price = ", for the third star" if g.hint_costs() else ""
        return {"undo": f"{undo} a move back, and the star returns", "swap": g.how_to_swap(), "join": "Side by side the cubes join again: only the whole block gets home",
                "hint": f"There is always a way home: {hint} the next move{price}", "turn": turn}

    def _wants(self, tip: str) -> bool:
        g = self.game
        if tip == "undo":
            return self.lost_star and bool(g.undo) and g._stars(g.idx) < 3 and g.worth(0) > self.stars_left
        if tip == "swap":
            return g.state[0] == 1 and self.parted >= 6 and len(self.steered) == 1
        if tip == "join":
            return g.state[0] == 1 and self.parted >= 16 and len(self.steered) == 2
        if tip == "hint":
            return not g.hints and (g.tumbles >= 3 or g.level_time > 90.0 or g.moves > 2 * two_stars(g.par))
        return g.idx > 0 and g.moves >= 12 and not g.cam_k

    def _seen(self, tip: str, times: int | None = None) -> int:
        """How often a hint has been shown, ever; ``times`` sets it."""
        g = self.game
        seen = g.data.get("tips")
        if not isinstance(seen, dict):
            seen = g.data["tips"] = {}
        if times is not None and seen.get(tip) != times:
            seen[tip] = times
            g.save()
        got = seen.get(tip, 0)
        return got if isinstance(got, int) else 0

    def _teach(self, dt: float) -> None:
        g = self.game
        for tip, found in (("turn", g.cam_k), ("hint", g.hints)):       # who has found it isn't told again
            if found and self._seen(tip) < TIP_TIMES:
                self._seen(tip, TIP_TIMES)
        if self.tip is not None:
            self.tip[2] += dt
            if self.tip[2] > TIP_TIME:
                self.tip, self.tip_wait = None, TIP_GAP
            elif g.phase == "win" or g.toast_t > 0:
                self.tip[2] = max(self.tip[2], TIP_TIME - 0.3)
            return
        self.tip_wait -= dt
        if g.phase != "idle" or self.tip_wait > 0 or g.toast_t > 0 or not g.first_move:
            return
        for tip, words in self._tips().items():
            if tip not in self.tips_done and self._wants(tip):
                self.tips_done.add(tip)
                times = self._seen(tip)
                if times < TIP_TIMES:
                    self._seen(tip, times + 1)
                    self.tip = [tip, words, 0.0]
                return

    # ------------------------------------------------------------------ drawing
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        v, g = self.view, self.game
        W, H = v.ui_size
        c = gfx.begin_ui()
        veil = 1.0 - ease(v.risen / VEIL)               # the haze a new level comes out of
        if veil > 0.004:
            c.rect(0, 0, W, H, (*v.haze(g.idx), int(255 * veil)))
        if v.show_hud:
            a = self.play_a
            if a > 0.01:
                self._letters(c, a)
                self._tag(c, self._edges()[0], a)
                self._moves(c, a)
                self._buttons(c, a)
                self._dial(c, a)
                self._pad(c, a)
                self._swap(c, a)
                self._calls(c, W, H, a)
                self._notes(c)
                self._before(c, H, a)
                self._told(c, H, a)
                self._title(c, W, H, a)
            if g.phase == "win":
                self._end(c, W, H)
        c.end()

    @property
    def stone(self) -> tuple:
        return STONE[art3d.PLACES[self.game.level.world]]

    @staticmethod
    def tablet(c, x: float, y: float, w: float, h: float, stone: tuple, a: float = 1.0, radius: float = 20.0, studs: bool = True, body: int = 218) -> None:
        """A slab of dark stone with a line of gold let into it, and a stud of gold at either end."""
        radius = min(radius, h / 2)
        c.shadow(x, y, w, h, radius=radius, blur=26, color=(0, 0, 0, int(104 * a)))
        c.rect(x, y, w, h, (*stone, int(body * a)), radius=radius)
        c.gradient(x, y, w, h, (255, 255, 255, int(24 * a)), (255, 255, 255, 0), radius=radius)
        c.rect(x + 5, y + 5, w - 10, h - 10, (0, 0, 0, 0), radius=max(2.0, radius - 5), border=1.4, border_color=(*GOLD, int(92 * a)))
        if studs:
            for sx in (x + 5.7, x + w - 5.7):
                c.rect(sx - 6, y + h / 2 - 6, 12, 12, (*stone, int(255 * a)), radius=1.5, rotation=math.pi / 4)
                c.rect(sx - 3.4, y + h / 2 - 3.4, 6.8, 6.8, (*GOLD, int(230 * a)), radius=1.0, rotation=math.pi / 4)

    def _slab(self, c, x: float, y: float, w: float, h: float, a: float = 1.0, **kw) -> None:
        self.tablet(c, x, y, w, h, self.stone, a, **kw)

    def star(self, c, x: float, y: float, size: float, colour, turn: float = 0.0) -> None:
        r = self.icons.atlas["star"]
        c.sprite(self.icons.atlas, "star", x, y, scale=size / max(r.w, r.h), rotation=turn, color=colour)

    def stars(self, c, x: float, y: float, n: int, size: float, step: float, dim: float = 1.0) -> None:
        for i in range(3):
            self.star(c, x + i * step, y, size, kit.alpha(GOLD, dim) if i < n else (255, 255, 255, int(56 * dim)))

    # -- which level
    def _label(self) -> str:
        g = self.game
        return f"{art3d.LOOKS[art3d.PLACES[g.level.world]].name.upper()}   ·   LEVEL {g.idx + 1}"

    def _had(self) -> tuple:
        """The level's stars and best so far. What has just been won is for the closing panel to tell."""
        g = self.game
        return (g.done["had"], g.done["before"]) if g.done else (g._stars(g.idx), g._best_moves(g.idx))

    def _best(self) -> str:
        best = self._had()[1]
        return "Not cleared yet" if best is None else f"Best {best}"

    def _flown(self) -> float:
        """A new level's name: 0 while it stands in the middle, 1 once it is on its tablet in the corner."""
        return 1.0 if self.view.calm else ease((self.since - TITLE_FOR) / FLIGHT)

    def _tag(self, c, x: float, a: float) -> None:
        """Which level, the place it is in, and your best there."""
        g = self.game
        k = self._flown()
        a *= ease((k - 0.2) / 0.6)                      # it is there by the time the name is
        self._slab(c, x, 28, self._tag_w(), 126, a)
        c.text(self._label(), x + 28, 60, 15, kit.alpha(GOLD_HI, a), weight="semibold", tracking=0.12)
        if k >= 1.0:
            c.text(g.level.name, x + 28, 100, 34, kit.alpha(kit.TEXT, a), weight="bold")
        won, best = self._had()
        self.stars(c, x + 39, 129, won, 22, 27, a)
        at = x + 116
        if best is not None:                            # the mark it has on the path
            self._mark(c, at + 4, 130, a)
            at += 18
        c.text(self._best(), at, 130, 20, kit.alpha(kit.DIM, a), weight="semibold", anchor="middle")

    @staticmethod
    def _mark(c, x: float, y: float, a: float) -> None:
        """Where your best got home."""
        c.rect(x - 4.5, y - 4.5, 9, 9, kit.alpha(kit.TEXT, a), radius=1.5, rotation=math.pi / 4)

    def _title(self, c, W: float, H: float, a: float) -> None:
        """A new level: its name comes up with it, and then goes to its tablet."""
        k, t = self._flown(), self.since
        if k >= 1.0:
            return
        g = self.game
        a, name = a * ease((t - 0.1) / 0.25), g.level.name
        w = wide(name, 34, "bold")
        size = 104 + (34 - 104) * k
        x0, y0 = W / 2 - w * 104 / 34 / 2, H * 0.5 + 14 * (1.0 - ease(t / 0.4))
        x1, y1 = self._edges()[0] + 28, 100.0
        x, y = x0 + (x1 - x0) * k, y0 + (y1 - y0) * k
        dark = (1.0 - k) * a
        big = w * size / 34
        c.shadow(x - 30, y - size * 0.86, big + 60, size, radius=size * 0.45, blur=90, color=(*(v // 2 for v in self.stone), int(190 * dark)), offset=(0, 0))
        c.text(name, x, y, size, kit.alpha(kit.TEXT, a), weight="bold", shadow=(0, 3, 16, (0, 0, 0, int(170 * dark))))
        over = a * (1.0 - ease(k * 3))
        c.text(self._label(), W / 2, y0 - 108, 24, kit.alpha(GOLD_HI, over), weight="semibold", align="center", anchor="middle", tracking=0.2, shadow=(0, 2, 12, (0, 0, 0, int(210 * over))))

    # -- the moves
    def _moves(self, c, a: float) -> None:
        """How many, and a small block tipping along a path of floors: up to the first star you get three, up to the second two."""
        g, calm = self.game, self.view.calm
        x, x1, step = self._path()
        par, two = g.par, two_stars(g.par)
        self._slab(c, x, 28, x1 - x, 108, a)
        beat = 0.0 if calm else max(0.0, 1.0 - abs(self.at - g.moves) * 1.6) if self.at != g.moves else 0.0
        c.text(str(g.moves), x + 72, 86, 52 * (1.0 + 0.08 * beat), kit.alpha(kit.TEXT, a), weight="bold", align="center")
        c.text("move" if g.moves == 1 else "moves", x + 72, 112, 18, kit.alpha(kit.DIM, a), weight="semibold", align="center")
        x0, y, s = x + 134, 92.0, step - max(2.0, step * 0.16)
        for i in range(1, two + 1):
            cx, on = x0 + i * step, max(0.0, min(1.0, self.at - i + 1.0))
            star = i in (par, two)
            if not star:
                c.rect(cx - s / 2, y - s / 4, s, s / 2, kit.alpha(UNLIT, a), radius=min(3.0, s / 5))
                if on > 0.0:
                    c.rect(cx - s / 2, y - s / 4, s, s / 2, kit.alpha(GOLD, on * a), radius=min(3.0, s / 5))
            else:
                self._prize(c, cx, y, 0 if i == par else 1, a)
                c.text(str(i), cx, y + 23, 15, kit.alpha(GOLD_HI if self.stars_left > (2 if i == par else 1) else kit.FAINT, a), weight="bold", align="center", anchor="middle")
        best = self._had()[1]
        if best is not None and best <= two:
            self._mark(c, x0 + best * step, y + (38 if best in (par, two) else 17), a * (0.4 if g.moves > best else 1.0))
        self._runner(c, x0 + min(self.at, two + 0.8) * step, y - s / 4 if step > 20 else y - 5, a)

    def _runner(self, c, x: float, y: float, a: float) -> None:
        """The small block on its path: it stands, lies down, and stands again, one floor further with every move."""
        turn = 0.0 if self.view.calm else self.at * math.pi / 2
        hw, hh = 7.0, 12.5
        up = abs(math.cos(turn)) * hh + abs(math.sin(turn)) * hw
        c.shadow(x - 9, y - 3, 18, 4, radius=2, blur=8, color=(0, 0, 0, int(150 * a)), offset=(0, 1))
        c.rect(x - hw, y - up - hh, 2 * hw, 2 * hh, kit.alpha((255, 158, 48), a), radius=3.5, rotation=turn, border=2.0, border_color=kit.alpha((196, 96, 20), a))
        ca, sa = math.cos(turn), math.sin(turn)
        for side, colour in ((-1, art3d.TWINS[0]), (1, art3d.TWINS[1])):                       # its two lights
            c.circle(x - side * -sa * 5.6 * -1, y - up + side * ca * 5.6, 2.6, kit.alpha(kit.mix(colour, (255, 255, 255), 0.35), a))

    def _prize(self, c, x: float, y: float, which: int, a: float) -> None:
        """One of the two stars on the path. When there is a move too many for it, it falls off; undo brings it back."""
        t, calm, there = self.star_t[which], self.view.calm, self.stars_left > (2 if which == 0 else 1)
        if there:
            self.star(c, x, y, 27 * (1.0 if calm else pop(t / 0.35)), kit.alpha(GOLD, a))
            return
        self.star(c, x, y, 21, kit.alpha(SPENT, 0.6 * a))
        if t < 0.8 and not calm:
            self.star(c, x + 46 * t, y - 90 * t + 620 * t * t, 27, kit.alpha(GOLD, a * ease((0.8 - t) / 0.4)), 7 * t)

    # -- what else can be done
    def _round(self, c, key: str, icon: str, press: float = 0.0, a: float = 1.0, dim: float = 1.0, lit: float = 0.0) -> None:
        """A round button of the same stone, its key on a small badge."""
        g = self.game
        x, y, r = self._button(key)
        over = float(g.input.last_device == "mouse" and self.button_rect(key).collidepoint(g.input.mouse_pos))
        r *= 1.0 - 0.1 * press + 0.05 * over
        if lit > 0.0:
            c.ring(x, y, r + 8 + 3 * lit, 3, kit.alpha(GOLD, a * (0.4 + 0.6 * lit)))
        c.shadow(x - r, y - r, 2 * r, 2 * r, radius=r, blur=20, color=(0, 0, 0, int(100 * a)))
        c.circle(x, y, r, (*kit.mix(self.stone, (120, 110, 100), 0.35 * over), int(222 * a)), border=1.6, border_color=(*GOLD, int((104 + 130 * over) * a)))
        self.icons.draw(c, icon, x, y, r * 0.94, kit.alpha(kit.TEXT, a * dim))
        self._badge(c, x + r * 0.74, y + r * 0.78, g.key(key), a * self.key_a)

    def _badge(self, c, x: float, y: float, key: str, a: float) -> None:
        if key and a > 0.02:
            w = max(27.0, wide(key, 15, "bold") + 15)
            c.rect(x - w / 2, y - 12.5, w, 25, (*kit.mix(self.stone, (255, 255, 255), 0.12), int(250 * a)), radius=7, border=1.3, border_color=(*GOLD, int(190 * a)))
            c.text(key, x, y + 0.5, 15, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")

    def _buttons(self, c, a: float) -> None:
        g = self.game
        beat = 1.0 if self.view.calm else 0.5 + 0.5 * math.sin(self.t * 5)
        for b in g.buttons:
            if b.key in TOP or b.key in ("rot_l", "rot_r"):
                told = self.tip is not None and {"undo": "undo", "hint": "hint", "turn": "rot_r"}.get(self.tip[0]) == b.key
                self._round(c, b.key, b.icon, b.press, a, 0.4 if b.key == "undo" and not g.undo else 1.0, beat if told else 0.0)
        if self.touch_a > 0.02:
            self._round(c, "pause", "pause", a=a * self.touch_a)

    def _dial(self, c, a: float) -> None:
        """The plan of the temple, turned the way you see it: the way home in gold, plates and bridges in their colours, and you."""
        g, lv = self.game, self.game.level
        r = DIAL
        x, y = self._button("rot_l")[0] + BUTTON + 12 + r, self._button("rot_l")[1]
        c.shadow(x - r, y - r, 2 * r, 2 * r, radius=r, blur=22, color=(0, 0, 0, int(110 * a)))
        c.circle(x, y, r, (*self.stone, int(226 * a)), border=1.6, border_color=(*GOLD, int(110 * a)))
        yaw = g.cam_yaw
        ca, sa = math.cos(yaw), math.sin(yaw)
        mid = [(min(q[i] for q in lv.tiles) + max(q[i] for q in lv.tiles)) / 2 for i in (0, 1)]
        far = max(math.dist(q, mid) for q in lv.tiles) + 0.6
        k = min(9.0, (r - 9) / far)

        def floor(cell, colour, much: float = 0.8) -> None:
            dx, dz = cell[0] - mid[0], cell[1] - mid[1]
            s = k * much
            c.rect(x + (dx * ca - dz * sa) * k - s / 2, y - (dx * sa + dz * ca) * k - s / 2, s, s, colour, radius=s * 0.16, rotation=-yaw)

        mask, mine = g.state[-1], rules.cells(g.state) if g.phase != "win" else ()
        for cell, (kind, group) in lv.tiles.items():
            colour = (255, 255, 255, 92)
            if kind == rules.GOAL:
                colour = GOLD
            elif kind in (rules.SOFT, rules.HARD):
                colour = art3d.GROUPS[group]
            elif kind == rules.BRIDGE:
                colour = (*art3d.GROUPS[group], 190 if mask >> group & 1 else 60)
            elif kind == rules.FRAGILE:
                colour = (232, 120, 60, 130)
            floor(cell, kit.alpha(colour, a))
        for i, cell in enumerate(mine):
            floor(cell, kit.alpha(art3d.TWINS[i] if g.state[0] == 1 else (255, 158, 48), a * (0.5 if g.state[0] == 1 and i != g.active else 1.0)), 1.05)

    # -- by hand
    def _pad(self, c, a: float) -> None:
        """Arrows for a finger or the mouse, each pointing the way it rolls the block."""
        g, a = self.game, a * self.pad_a
        if a < 0.02:
            return
        for b in g.buttons:
            if b.key not in ARROWS:
                continue
            x, y, r = self._button(b.key)
            over = float(g.input.last_device == "mouse" and self.button_rect(b.key).collidepoint(g.input.mouse_pos))
            r *= 1.0 - 0.1 * b.press
            c.shadow(x - r, y - r, 2 * r, 2 * r, radius=r, blur=22, color=(0, 0, 0, int(90 * a)))
            c.circle(x, y, r, (*kit.mix(self.stone, (120, 110, 100), 0.35 * over), int(214 * a)), border=1.6, border_color=(*GOLD, int((104 + 130 * over) * a)))
            way = self._way(b.key)
            ca, sa = math.cos(way), math.sin(way)
            tip = (x + ca * 11, y + sa * 11)
            for s in (-1, 1):
                c.line(tip[0], tip[1], x - ca * 7 - s * sa * 16, y - sa * 7 + s * ca * 16, 5, kit.alpha(kit.TEXT, a))

    def _swap(self, c, a: float) -> None:
        """The two cubes, the one you steer lit up."""
        g, a = self.game, a * self.twin_a
        if a < 0.02:
            return
        x, y, w, h = self._swap_at()
        press = next(b.press for b in g.buttons if b.key == "swap")
        self._slab(c, x, y, w, h, a, radius=h / 2, studs=False)
        for i in range(2):
            on = i == g.active
            cx, cy, r = x + w / 2 + (i - 0.5) * 58, y + h / 2, (23.0 if on else 18.0) * (1.0 - 0.08 * press)
            colour = kit.mix(art3d.TWINS[i], (255, 255, 255), 0.1)
            if on:
                c.glow(cx, cy, r * 1.3, (*art3d.TWINS[i], int(70 * a)), softness=r)
            c.circle(cx, cy, r, kit.alpha(colour, a) if on else (*self.stone, int(230 * a)), border=2.2, border_color=(255, 255, 255, int(255 * a)) if on else kit.alpha(colour, 0.7 * a))
            c.text(NAMES[i], cx, cy + 1, r * 1.1, kit.alpha(kit.INK if on else colour, a), weight="bold", align="center", anchor="middle")
        self._badge(c, x + w - 16, y + h - 2, g.key("swap"), a * self.key_a)

    def _letters(self, c, a: float) -> None:
        """A and B over the two cubes: the one you move stands out."""
        g = self.game
        if g.state[0] != 1 or g.phase in ("fall", "win") or g.over:
            return
        for i, body in enumerate(g.cubes):
            at = self.view.over(body, 0.62) if body.vis and body.off_y < 9.0 else None
            if at is None:
                continue
            on = i == g.active
            x, y = at[0], at[1] - (8 if self.view.calm or not on else 8 + 5 * math.sin(self.t * 5))
            r = 21.0 if on else 15.0
            colour = kit.mix(art3d.TWINS[i], (255, 255, 255), 0.1)
            c.shadow(x - r, y - 2 * r, 2 * r, 2 * r, radius=r, blur=14, color=(0, 0, 0, int((110 if on else 60) * a)))
            if on:
                for s in (-1, 1):                       # a point under it, down to the cube
                    c.line(x + s * r * 0.5, y - r * 0.62, x, y + r * 0.36, 7, kit.alpha(colour, a))
            c.circle(x, y - r, r, kit.alpha(colour, a) if on else (*self.stone, int(210 * a)), border=2.0, border_color=(255, 255, 255, int(255 * a)) if on else kit.alpha(colour, 0.7 * a))
            c.text(NAMES[i], x, y - r + 1, r * 1.15, kit.alpha(kit.INK if on else colour, a), weight="bold", align="center", anchor="middle")

    def _notes(self, c) -> None:
        calm = self.view.calm
        for text, colour, size, age, life, where in self.notes:
            at = self.view.screen(*where)
            if at is None:
                continue
            a = max(0.0, min(1.0, (life - age) * 3.0 / life, age / 0.07))
            size *= 1.0 + (0.0 if calm else 0.25 * max(0.0, 1.0 - age / 0.16))
            w, h = wide(text, size, "bold") + size, size * 1.4
            x, y = at[0], at[1] - (0.0 if calm else 40 * (1.0 - (1.0 - age / life) ** 2))
            c.rect(x - w / 2, y - h / 2, w, h, (*self.stone, int(196 * a)), radius=h / 2)
            c.text(text, x, y, size, kit.alpha(colour, a), weight="bold", align="center", anchor="middle")

    # ------------------------------------------------------------------ before the first move
    def _spot(self, what: str) -> tuple | None:
        """The floor a label is about, the nearest to the block if there are more: a point in the engine's world."""
        lv = self.game.level
        kind = {"goal": rules.GOAL, "clay": rules.FRAGILE, "round": rules.SOFT, "square": rules.HARD, "gate": rules.TELE, "bridge": rules.BRIDGE}[what]
        cell = min((q for q, t in lv.tiles.items() if t[0] == kind), key=lambda q: (math.dist(q, lv.start), q))
        return self.view.spot(cell, 0.0)                # (a bridge that waits below: where it comes up, as floors can hide it down there)

    def _seats(self, calls, W: float, H: float, off: float) -> list:
        """Where labels go: (what one says, the point it is about, its middle, where its line ends). They stand outwards, where the
        lake is, unless one would lie over another, over the block, over the goal or over what any of them is about."""
        lv, screen, out = self.game.level, self.view.screen, []
        spots = [screen(*self._spot(what)) for what, _words in calls]
        block = [screen(*self.view.spot(lv.start, y)) for y in (0.0, 2.0)]
        goal = screen(*self.view.spot(lv.goal, 0.0))
        if not calls or None in (*spots, *block, goal):
            return out
        (x0, y0), (_x, y1) = block
        taken = [pygame.Rect(x - 48, y - 32, 96, 64) for x, y in (*spots, goal)] + [pygame.Rect(x0 - 46, y1 - 20, 92, y0 - y1 + 40)]
        end = self._button("levels")[0] - BUTTON - 40 if self.narrow else W - 24                     # short of the buttons down the side
        for (what, words), (x, y) in zip(calls, spots, strict=True):
            half, outwards, best = (wide(words, 25) + 52) / 2, 1 if x >= W / 2 else -1, None
            for up in (1, -1) if what == "bridge" else (-1, 1):
                for side, far in ((outwards, 0.6), (-outwards, 0.6), (outwards, 1.2), (-outwards, 1.2)):
                    lx = max(half + 24, min(end - half, x + side * (half * far + 80)))
                    ly = max(176.0, min(H - 200.0, y + up * off))
                    seat = pygame.Rect(lx - half, ly - 27, 2 * half, 54)
                    over = len(seat.inflate(8, 8).collidelistall(taken))
                    if best is None or over < best[0]:
                        best = over, seat, (lx, ly), (max(lx - half + 30, min(lx + half - 30, x + side * 44)), ly - math.copysign(27, ly - y))
            _over, seat, mid, tail = best
            taken.append(seat)
            out.append((words, (x, y), mid, tail))
        return out

    def _calls(self, c, W: float, H: float, a: float) -> None:
        """What is new on this level, each with a line to where it lies."""
        g = self.game
        a *= self.ready_a * ease((self._flown() - 0.9) / 0.1) * ease((self.view.risen - 1.0) / 0.3)
        if a <= 0.02 or g._stars(g.idx):
            return
        for words, (x, y), (lx, ly), (ex, ey) in self._seats(CALLS.get(g.idx, ()), W, H, 104 if self.view.calm else 96 + 8 * a):
            c.line(x, y, ex, ey, 7, (*self.stone, int(170 * a)))
            c.line(x, y, ex, ey, 3, kit.alpha(GOLD_HI, a))
            c.circle(x, y, 8, kit.alpha(GOLD_HI, a))
            self._pill(c, words, lx, ly, a)

    def _before(self, c, H: float, a: float) -> None:
        """Until the first move: what the stars are for, how to roll, and what is new if there is nothing to point at."""
        g = self.game
        a *= self.ready_a * ease((self._flown() - 0.6) / 0.4)
        if a <= 0.02 or g.toast_t > 0:
            return
        keys, facts = controls(g.input.last_device), goals(g.idx)
        said = g.tip() if g.idx not in CALLS and not g._stars(g.idx) else ""
        low = sum(self._key_width(k, lab, 19) for k, lab in keys) - 22
        top = sum(78 + wide(what, 24) for what in facts) - 40
        w, h = max(low, top, wide(said, 22) if said else 0.0) + 76, 112.0 + (40 if said else 0)
        mid, up = self._seat(w)
        if up and self.pad_a > 0.5:                     # it would lie over the level: it is brief, and the arrows speak for themselves
            keys, h = (), h - 38
        y = H - 26 - h - up + (0 if self.view.calm else 26 * (1 - a))
        self._slab(c, mid - w / 2, y, w, h, a)
        if said:
            c.text(said, mid, y + 34, 22, kit.alpha(GOLD_HI, a), weight="semibold", align="center", anchor="middle")
            y += 40
        x, won = mid - top / 2, g._stars(g.idx)
        for i, what in enumerate(facts):
            self.star(c, x + 14, y + 37, 28, kit.alpha(GOLD, a) if i < won else (255, 255, 255, int(92 * a)))
            c.text(what, x + 38, y + 37, 24, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
            x += 78 + wide(what, 24)
        x = mid - low / 2
        for key, label in keys:
            x += self._key(c, x, y + 78, key, label, 19, a)

    @staticmethod
    def _key_width(key: str, label: str, size: float) -> float:
        return max(wide(key, size - 2) + 18, size + 12) + 10 + wide(label, size, "regular") + 22

    def _key(self, c, x: float, y: float, key: str, label: str, size: float, a: float) -> float:
        """A key and what it does, centred on ``y``; returns how wide it is."""
        kw, h = max(wide(key, size - 2) + 18, size + 12), size + 12
        c.rect(x, y - h / 2, kw, h, (255, 255, 255, int(34 * a)), radius=8, border=1.2, border_color=(255, 255, 255, int(64 * a)))
        c.text(key, x + kw / 2, y, size - 2, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
        c.text(label, x + kw + 10, y, size, kit.alpha(kit.DIM, a), anchor="middle")
        return self._key_width(key, label, size)

    def _pill(self, c, text: str, cx: float, y: float, a: float, size: float = 25.0) -> None:
        if a <= 0.01:
            return
        w, h = wide(text, size) + 56, size + 30
        self._slab(c, cx - w / 2, y - h / 2, w, h, a, radius=h / 2, studs=False)
        c.text(text, cx, y, size, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")

    def _told(self, c, H: float, a: float) -> None:
        """What the game has to say, or a hint."""
        g = self.game
        if g.toast_t > 0:
            words, k, rise = g.toast, min(1.0, g.toast_t / 0.3), 0.0
        elif self.tip is not None:
            _name, words, t = self.tip
            k, rise = min(1.0, t / 0.2, (TIP_TIME - t) / 0.3), 1.0 - ease(t / 0.25)
        else:
            return
        size = kit.fit_text(c, words, self.view.ui_size[0] - 110, 25.0, "semibold", 15.0)
        mid, up = self._seat(wide(words, size) + 56)
        self._pill(c, words, mid, H - 60 - up + (0.0 if self.view.calm else 16 * rise), a * k, size)

    # ------------------------------------------------------------------ the end of a level
    def _end(self, c, W: float, H: float) -> None:
        g, calm = self.game, self.view.calm
        t, d = g.win_t, g.done
        a = ease((t - PANEL_IN) / 0.25)
        if a <= 0.004 or d is None:
            return
        c.rect(0, 0, W, H, (*(v // 3 for v in self.stone), int(120 * a)))
        x, y, w, h = self.panel_rect()
        y += 0 if calm else 30 * (1.0 - a)
        cx = x + w / 2
        self._slab(c, x, y, w, h, a, radius=34, body=236)
        c.text(f"LEVEL {g.idx + 1}   ·   {g.level.name.upper()}", cx, y + 50, 17, kit.alpha(GOLD_HI, a), weight="semibold", align="center", tracking=0.16)
        to_come = sum(1 for i in range(d["had"], d["stars"]) if t < STARS_AT[i])
        line = f"{g._total_stars() - to_come} of {3 * NLEVELS}"
        lw = wide(line, 20)
        c.text(line, x + w - 34, y + 45, 20, kit.alpha(kit.DIM, a), weight="semibold", align="right", anchor="middle")
        self.star(c, x + w - 34 - lw - 18, y + 44, 21, kit.alpha(GOLD, a))
        title, tip = g.ending()
        if g.idx + 1 == NLEVELS:
            title += ": all levels clear"
        c.text(title, cx, y + 116, kit.fit_text(c, title, w - 80, 66, "bold", 30.0), kit.alpha(kit.TEXT, a), weight="bold", align="center")
        c.text(tip, cx, y + 158, kit.fit_text(c, tip, w - 80, 25, "semibold", 15.0), kit.alpha((214, 220, 226), a), weight="semibold", align="center")
        self._award(c, cx, y, w, t, a)
        self._way_home(c, cx, y + 380, w - 90, t, a)
        self._ways_on(c, a * ease((t - PANEL_IN - 0.15) / 0.25))

    def _award(self, c, cx: float, y: float, w: float, t: float, a: float) -> None:
        """The three stars, one after another, with what each is for."""
        d, calm = self.game.done, self.view.calm
        for i, what in enumerate(goals(self.game.idx)):
            x, sy = cx + (i - 1) * min(262.0, w * 0.31), y + 236 - (8 if i == 1 else 0)
            won, since = i < d["stars"], t - STARS_AT[i]
            self.star(c, x, sy, 112, (255, 255, 255, int(38 * a)))
            if won and since > 0:
                k = 1.0 if calm else pop(since / 0.32)
                if not calm and since < 0.6:
                    c.glow(x, sy, 66, (*GOLD, int(130 * a * (1.0 - since / 0.6))), softness=80)
                    for j in range(10):                 # it throws a few sparks
                        turn, far = j * math.tau / 10 + 0.3, 44 + 70 * (1.0 - (1.0 - since / 0.6) ** 2)
                        c.circle(x + math.cos(turn) * far, sy + math.sin(turn) * far, 4 * (1.0 - since / 0.6) + 0.5, kit.alpha(GOLD_HI, a * (1.0 - since / 0.6)))
                self.star(c, x, sy, 116 * k, kit.alpha(GOLD, a * min(1.0, since / 0.08)))
            said = f"{what} or fewer" if i == 1 else what
            c.text(said, x, y + 314, 21, kit.alpha(kit.TEXT if won else kit.DIM, a * ease((since + 0.1) / 0.2) if won else a), weight="semibold", align="center", anchor="middle")

    def _way_home(self, c, cx: float, y: float, room: float, t: float, a: float) -> None:
        """Your moves in a row: gold for those that brought the block closer to home, and grey for the others."""
        d, calm = self.game.done, self.view.calm
        n = len(d["closer"])
        words = count(d["moves"], "move")
        old = "First time" if d["before"] is None else "New best" if d["new_best"] else f"Best {d['before']}"
        ww, ow = wide(words, 30, "bold"), wide(old, 20, "bold") + 30
        step = min(24.0, (room - ww - ow - 60) / max(1, n))
        x = cx - (ww + 26 + n * step + 26 + ow) / 2
        c.text(words, x, y, 30, kit.alpha(kit.TEXT, a), weight="bold", anchor="middle")
        x += ww + 26
        s = step - max(1.0, step * 0.16)
        for i, closer in enumerate(d["closer"]):
            k = 1.0 if calm else ease((t - STARS_AT[0] + 0.25 - 0.9 * i / max(1, n)) / 0.15)
            if k > 0.004:
                c.rect(x + i * step + (step - s) / 2, y - 7 * k, s, 14 * k, kit.alpha(GOLD if closer else (150, 150, 168), a * k * (1.0 if closer else 0.6)), radius=min(3.0, s / 4))
        x += n * step + 26
        k = a * ease((t - STARS_AT[d["stars"] - 1] - 0.2) / 0.2)
        if k > 0.004 and d["new_best"]:
            size = 1.0 if calm else pop((t - STARS_AT[d["stars"] - 1] - 0.2) / 0.3)
            c.rect(x + ow / 2 * (1 - size), y - 18 * size, ow * size, 36 * size, kit.alpha(GOLD, k), radius=18 * size)
            c.text(old, x + ow / 2, y, 20 * size, kit.alpha(kit.INK, k), weight="bold", align="center", anchor="middle")
        elif k > 0.004:
            c.text(old, x + 8, y, 20, kit.alpha(kit.DIM, k), weight="semibold", anchor="middle")
        if not all(d["closer"]):
            c.text("Gold moves brought the block closer to home, grey ones did not", cx, y + 38, 17, kit.alpha(kit.FAINT, a), align="center", anchor="middle")

    def _ways_on(self, c, a: float) -> None:
        """On to the next level, this one again, or back to the others."""
        g = self.game
        if a <= 0.004:
            return
        for i, key in enumerate(g.choices()):
            label, icon, _w = WAYS_ON[key]
            x, y, w, h = self.choice_rect(key)
            here = float(i == g.pick)
            if i == 0:
                c.rect(x, y, w, h, kit.alpha((250, 246, 236), a), radius=h / 2)
                ink = kit.INK
            else:
                self._slab(c, x, y, w, h, a, radius=h / 2, studs=False)
                ink = kit.TEXT
            if here:
                c.rect(x - 6, y - 6, w + 12, h + 12, (0, 0, 0, 0), radius=h / 2 + 6, border=2.6, border_color=kit.alpha(GOLD, a))
            tw = wide(label, 25, "bold")
            self.icons.draw(c, icon, x + w / 2 - tw / 2 - 4, y + h / 2, 25, kit.alpha(ink, a))
            c.text(label, x + w / 2 + 18, y + h / 2, 25, kit.alpha(ink, a), weight="bold", align="center", anchor="middle")
            if g.input.last_device in ("keyboard", "gamepad") and (key != "next" or g.pick == 0):
                self._badge(c, x + w - 24, y + h - 3, g.key(key), a)

    # ------------------------------------------------------------------ a level still being made
    def loading(self, gfx, dt: float) -> None:
        """Only when a level is opened in the first moments: its picture, its name, and three lights taking turns."""
        g = self.game
        self.t += dt
        self.waited += dt
        a = ease((self.waited - 0.12) / 0.25)           # a wait of a few frames is no reason for words
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        c.rect(0, 0, W, H, self.view.haze(g.idx))
        self.view.menu.picture(c, g.idx, W, H, 1.0 - 0.45 * a)
        cx = W * 0.27
        c.text(self._label(), cx, H * 0.42, 22, kit.alpha(GOLD_HI, a), weight="semibold", align="center", anchor="middle", tracking=0.2)
        c.text(g.level.name, cx, H * 0.42 + 58, kit.fit_text(c, g.level.name, W * 0.46, 72), kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        for i in range(3):
            k = 0.35 + 0.65 * max(0.0, math.sin(self.t * 5 - i * 0.8))
            c.circle(cx + (i - 1) * 34, H * 0.42 + 140, 7, kit.alpha((art3d.TWINS[0], GOLD, art3d.TWINS[1])[i], k * a))
        c.end()

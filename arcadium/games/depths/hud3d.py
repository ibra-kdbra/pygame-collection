"""Ember Depths' interface over the dungeon in the engine window, in UI pixels (1080 tall).

Top left your lantern, with as much oil in it as there is and as much swing as yours has, and your health beside it. Top right
how far down you are, the score and how far it is to your best, the way so far as a small plan, and who is near. Along the
bottom the pack, what you wield and wear, what has just happened, and for the mouse and for fingers the four things to press.
Over somebody's head stands how much of them is left. What you pick up flies to where it is kept. The panels that open over all
of it (before the first step, the pack, the big plan, the end of a run) are in ``panels3d``.

It only reads the game's state, and it says where its buttons are (``slot``, ``buttons``, ``rows``, ``pack_buttons``,
``map_tile``), so that the game asks the same questions of the pointer in both windows. Everything finds its place in any shape
of window, down to one that stands upright. With reduced motion nothing flies, swings or grows: it is simply there.
"""

from __future__ import annotations

import math

import pygame

from ...engine.text import font_data
from ...shell import kit
from . import art3d, data, dungeon, plan3d
from .art import T
from .panels3d import Panels, ease, lantern

RED, AMBER, GREEN, VIOLET, CYAN = (255, 92, 92), (255, 186, 84), (126, 230, 130), (184, 156, 255), (120, 220, 255)
BAR = (255, 255, 255, 34)
BUTTON = 30.0                          # a round button's radius
SLOTS = data.INV_SLOTS
ROOM = 400                             # what has just happened stands beside the pack if it has so much room there
LINES = 3                              # of what has just happened
WORN = ("weapon", "armour")
BUTTONS = {"wait": ("Wait", "Space", "Pass a turn. The lantern still burns."), "get": ("Pick up", "G", "Take what you stand on."),
           "bag": ("Pack", "I", "See everything you carry."), "map": ("Map", "M", "Small, large or none.")}
KEYS = {"keyboard": (("Arrows", "Walk and strike"), ("Space", "Wait"), ("G", "Pick up"), ("I", "Pack"), ("M", "Map")),
        "gamepad": (("Stick", "Walk and strike"), ("A", "Pick up or wait"), ("X", "Pack"), ("Y", "Map"))}
TAPS = {"mouse": "Click where you want to go, or somebody beside you to strike", "touch": "Tap where you want to go, or somebody beside you to strike"}
SUBS = {1: "The lantern flickers. Find the stairs.", 5: "Something huge sleeps near the exit. The way back up is behind you.", 10: "Something huge sleeps near the exit. The way back up is behind you."}
HINT_TURNS = 4                         # in your first runs the keys are named until you have taken so many turns
LEAN = 0.13                            # the lantern up there leans no further than this
FLIGHT = 0.42                          # seconds a thing takes from the floor to where it is kept
NEAR = 4                               # so many of those you see are listed
MEET_TURNS, MEET_TIME = 6, 7.0         # somebody new is told of for so many turns, and so many seconds at least
TIP_TIME, TIP_GAP, TIMES = 7.0, 6.0, 2           # seconds a hint stays, seconds between two, and how often you ever get each
MEET = {                               # what helps against somebody, said the first times you see them
    "grunt": "Slow and simple. In a passage they can only come one by one.", "scuttler": "Bites and darts away. Wait, and strike when it is beside you.",
    "bloat": "Hisses, and bursts a turn later. Step away, or let it burst among others.", "mimic": "It only looked like a chest. Slow to begin with: hit it, or leave it.",
    "caster": "Its bolts go through armour, but it has to stand in your light to aim. Go straight for it.", "brute": "Rears back before every blow. Step away, and it hits nothing.",
    "wraith": "Comes through walls and drinks your oil. Strike it as soon as it is near.", "summoner": "Calls imps to its side. Reach it first and leave them for later.",
    "imp": "Weak, and worth no points. There will be more while the caller lives.", "boss1": "Step aside when it raises its axe, and out of its line when it lowers its head.",
    "boss2": "Drinks your oil and calls wraiths. The way back up is behind you, and it won't follow."}
TIPS = ("heal", "brute", "sleep", "many", "oil", "boss", "full", "try", "rest")


def _rect(x, y, w, h) -> pygame.Rect:
    return pygame.Rect(round(x), round(y), round(w), round(h))


def wide(text: str, size: float, weight: str = "semibold", tracking: float = 0.0) -> float:
    return font_data(weight).measure(text, size, tracking)


def pop(t: float, life: float) -> float:
    """1 as something happens, and gone after ``life`` seconds."""
    return max(0.0, 1.0 - t / life) ** 2 if t >= 0.0 else 0.0


class Hud(Panels):
    def __init__(self, view, host):
        self.view, self.game, self.host = view, view.game, host
        self.icons = host.gfx.icons
        self.t = 0.0
        self.waited = 0.0                                  # seconds a floor has kept the player waiting
        self.hp, self.oil = 1.0, 1.0                       # how full the bars are drawn
        self.quiet = 0.0                                   # seconds since something was last said
        self.said = None
        self.point_a = 0.0                                 # how much there is of the buttons for the mouse and for fingers
        self.pack_a = self.map_a = 0.0
        self.trail = self.hp                               # the pale piece of the bar: what has just been lost
        self.held = 0.0                                    # seconds until that goes as well
        self.score = float(self.game.told[1])
        self.since = {"gold": 9.0, "oil": 9.0, "best": 9.0, "hurt": 9.0}       # seconds since something came in
        self.flights: list = []                            # what is on its way: [picture or colour, from, where to, seconds]
        self.mine = {id(it): 9.0 for it in self._kept()}   # everything you have, and how long you have had it
        self.near_a: dict = {}                             # how much there is to be seen of everybody listed as near
        self.meet = None                                   # who is new: [kind, seconds, the turn it began]
        self.tip_now = None                                # the hint on show: [which, its words, seconds]
        self.tip_wait, self.told_of = 3.0, set()
        self.start_a = 1.0                                 # the panel before the first step
        self.chips_low = 0.0                               # how low whatever ails you reaches
        self.cards = self._times(self._saved("shown"), self.mode) < 3
        self.new = {k for k in data.MONSTERS if self._times(self._saved("met"), k) < TIMES}
        self._panels()

    # ------------------------------------------------------------------ what is remembered from one run to the next
    def _saved(self, what: str) -> dict:
        got = self.game.data.get(what)
        return got if isinstance(got, dict) else {}

    @staticmethod
    def _times(saved: dict, key: str) -> int:
        n = saved.get(key, 0)
        return n if isinstance(n, int) else 0

    def _count(self, what: str, key: str) -> None:
        saved = self._saved(what)
        self.game.data[what] = {**saved, key: self._times(saved, key) + 1}
        self.game.save()

    @property
    def mode(self) -> str:
        return "Daily" if self.game.daily is not None else self.game.mode or "Normal"

    def _kept(self) -> list:
        w = self.game.w
        return [*w.inv, w.weapon, w.armour]

    # ------------------------------------------------------------------ where things are, for the pointer
    @property
    def size(self) -> tuple:
        return self.view.ui_size

    @property
    def upright(self) -> bool:
        return self.size[0] < 1000

    def _edges(self) -> tuple:
        W = self.size[0]
        half = min(W / 2, 960.0) - (24.0 if self.upright else 44.0)          # a very wide screen keeps it all near the middle
        return W / 2 - half, W / 2 + half

    def _slots(self) -> tuple:
        """The first slot's corner, how wide each is, and the gap between them. Eight for the pack, and two for what you use."""
        (left, right), (W, H) = self._edges(), self.size
        gap = 6.0 if self.upright else 10.0
        size = min(74.0, (right - left - (SLOTS + 2) * gap - gap) / (SLOTS + 2))
        return W / 2 - ((SLOTS + 2) * (size + gap) + gap) / 2 + gap / 2, H - (24.0 if self.upright else 44.0) - size, size, gap

    def slot(self, i: int) -> pygame.Rect:
        x, y, size, gap = self._slots()
        return _rect(x + (i + 2) * (size + gap) + gap, y, size, size)

    def worn(self, what: str) -> pygame.Rect:
        """And where what you wield and wear is: before the pack."""
        x, y, size, gap = self._slots()
        return _rect(x + WORN.index(what) * (size + gap), y, size, size)

    @property
    def _stacked(self) -> bool:
        """Whether the buttons have no room beside the pack, and stand over it."""
        return self._edges()[1] - 4 * 2 * BUTTON - 3 * 16 < self.slot(SLOTS - 1).right + 20

    def buttons(self) -> dict:
        """What can be pressed while the game goes on. The plan itself is a button as well, and so is what you use."""
        right, H = self._edges()[1], self.size[1]
        y = self._slots()[1] - 62 if self._stacked else H - 88
        out = {name: _rect(right - BUTTON - (3 - i) * (2 * BUTTON + 16) - BUTTON, y - BUTTON, 2 * BUTTON, 2 * BUTTON) for i, name in enumerate(BUTTONS)}
        if self.game.map_mode == 0:
            out["plan"] = _rect(*self._plan_at()[:2], *self._plan_at()[2:])
        return out | {what: self.worn(what) for what in WORN}

    def _plan_at(self) -> tuple:
        s = 3.0 if self.upright else 5.0
        return self._edges()[1] - dungeon.W * s, 190.0, dungeon.W * s, dungeon.H * s

    def _pause(self) -> tuple:
        """The pause button a touch screen gets: its middle and radius."""
        return self._edges()[1] - BUTTON, 64.0, BUTTON

    def on_pause(self, at) -> bool:
        x, y, r = self._pause()
        return self.game.input.last_device == "touch" and math.dist(at, (x, y)) <= r + 8

    def panel(self) -> pygame.Rect:
        """The open pack."""
        W, H = self.size
        w, h = (W - 32, 980) if self.upright else (1040, 700)
        return _rect((W - w) / 2, (H - h) / 2, w, h)

    def rows(self) -> list:
        p = self.panel()
        high = 52 if self.upright else 60
        return [_rect(p.x + 28, p.y + 138 + i * (high + 6), p.w - 56 if self.upright else 470, high) for i in range(SLOTS)]

    def _detail(self) -> pygame.Rect:
        p, last = self.panel(), self.rows()[-1]
        if self.upright:
            return _rect(p.x + 28, last.bottom + 16, p.w - 56, p.bottom - 100 - last.bottom - 16)
        return _rect(p.x + 526, p.y + 28, p.w - 554, p.h - 138)

    def pack_buttons(self) -> dict:
        d, p = self._detail(), self.panel()
        w = (d.w - 2 * 12) / 3
        return {name: _rect(d.x + i * (w + 12), p.bottom - 88, w, 60) for i, name in enumerate(("use", "drop", "close"))}

    def notices(self) -> float:
        """How far over the lower edge there is room for the app's own notices."""
        return self.size[1] - self._over() + 14

    @property
    def _beside(self) -> bool:
        """Whether there is room beside the pack for what has just happened."""
        return self._slots()[0] - self._edges()[0] - 36 >= ROOM

    def _over(self) -> float:
        """How low a line may stand over the pack, the buttons and what was last said."""
        y = self._slots()[1] - 34
        if self._stacked and self.point_a > 0.01 or not self._beside:
            y -= 200 if self.upright else 118
        return y

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        if kind == "floor":
            self.near_a.clear()
            self.flights.clear()
        elif kind == "best":
            self.since["best"] = 0.0
        elif kind == "hurt":
            self.since["hurt"] = 0.0
        elif kind == "pickup" and kw["what"] in ("gold", "oil"):
            self._fly(AMBER if kw["what"] == "gold" else plan3d.OIL, kw["at"], kw["what"])

    def _fly(self, what, at, to) -> None:
        """Something sets out for where it is kept."""
        x, y = self.view.screen(*at, 0.5)
        self.flights.append([what, (x, y), to, 0.0])
        if self.view.calm:
            self._landed(self.flights.pop())

    def _landed(self, flight) -> None:
        if flight[2] in self.since:
            self.since[flight[2]] = 0.0

    def _aim(self, to) -> tuple | None:
        """Where that is: the score, the lantern, or the slot a thing is in."""
        if to == "gold":
            return self._place_x() - 40, 134.0
        if to == "oil":
            return self._edges()[0] + 36, 100.0
        w = self.game.w
        for what, it in (("weapon", w.weapon), ("armour", w.armour)):
            if id(it) == to:
                return self.worn(what).center
        return next((self.slot(i).center for i, it in enumerate(w.inv[:SLOTS]) if id(it) == to), None)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g, w, calm = self.game, self.game.w, self.view.calm
        self.t += dt
        self.waited = 0.0
        quick = 1.0 if calm else 1 - math.exp(-14 * dt)
        full = max(0.0, g.health() / w.max_hp)
        if full < self.hp - 0.004 and self.trail <= self.hp + 0.004:
            self.held = 0.45
        self.hp += (full - self.hp) * quick
        self.held = max(0.0, self.held - dt)
        self.trail = self.hp if calm else max(self.hp, self.trail - (0.0 if self.held else dt * 0.7))
        self.oil += (w.oil / data.OIL_MAX - self.oil) * quick
        gap = g.told[1] - self.score
        self.score = float(g.told[1]) if calm or abs(gap) < 1 else self.score + gap * (1 - math.exp(-9 * dt))
        for k in self.since:
            self.since[k] += dt
        if g.over and g._results is None:
            self.gone += max(dt, 1 / 60)                # (a game that is covered by the results has no time of its own any more)
        log = g.told[0]
        said = (w.turn, log[-1][0], log[-1][2]) if log else None
        self.quiet = self.quiet + dt if said == self.said else 0.0
        self.said = said
        for name, on in (("point_a", g.input.last_device in ("mouse", "touch") and not g.over), ("pack_a", g.inv_open), ("map_a", g.map_mode == 1), ("start_a", self.starting)):
            setattr(self, name, float(on) if calm else max(0.0, min(1.0, getattr(self, name) + (dt if on else -dt) * 7)))
        # what you have that you did not have a moment ago comes from where you stand
        had, self.mine = self.mine, {}
        for it in self._kept():
            self.mine[id(it)] = had.get(id(it), -dt) + dt
            if id(it) not in had:
                self._fly(it, (w.px, w.py), id(it))
        for f in self.flights:
            f[3] += dt
            if f[3] >= FLIGHT:
                self._landed(f)
        self.flights = [f for f in self.flights if f[3] < FLIGHT]
        self._introduce(dt)
        self._teach(dt)
        self._seen(dt)

    @property
    def starting(self) -> bool:
        """Before the first step of a run."""
        g = self.game
        return g.w.turn == 0 and g.w.depth == 1 and not g.path and not g.over

    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g = self.game
        c = gfx.begin_ui()
        if g.hurt_flash > 0 and not g.over:
            self._edge(c, (255, 30, 24), 64 * min(1.0, g.hurt_flash) ** 1.5)
        a = 1.0 - self.over_a()                                               # all of it makes room when a run is over
        if a > 0.004:
            self._heads(c)
            self._pops(c)
            self._vitals(c, a)
            self._place(c, a)
            self._near(c, a)
            self._boss(c, a)
            a *= 1.0 - ease(self.map_a)                                       # (the big plan needs the room)
            self._pack_row(c, a)
            self._log(c, a)
            self._press(c)
        if not g.over:
            if not (g.inv_open or g.map_mode == 1):
                self._words(c)
                self._tip(c)
                self._before(c)
            self._flying(c)
            if self.map_a > 0.01:
                self._big_map(c, ease(self.map_a))
            if self.pack_a > 0.01:
                self._pack(c, ease(self.pack_a))
        else:
            self._run_over(c)
        c.end()

    # ------------------------------------------------------------------ who is new, and hints when they matter
    def _introduce(self, dt: float) -> None:
        g, w = self.game, self.game.w
        if self.meet is not None:
            self.meet[1] += dt
            here = any(m.alive and m.kind == self.meet[0] and w.monster_visible(m) for m in w.mons)
            if self.meet[1] > MEET_TIME and w.turn > self.meet[2] + MEET_TURNS or not here and self.meet[1] > 1.5 or g.over:
                self.meet = None
        elif self.new and not g.over and self.start_a <= 0.0:
            m = next((m for m in w.mons if m.alive and m.kind in self.new and not m.disguised and (m.x, m.y) in w.visible), None)
            if m is not None:
                self.new.discard(m.kind)
                self._count("met", m.kind)
                self.meet = [m.kind, 0.0, w.turn]

    def _teach(self, dt: float) -> None:
        g = self.game
        if self.tip_now is not None:
            self.tip_now[2] += dt
            if self.tip_now[2] > TIP_TIME or g.over:
                self.tip_now, self.tip_wait = None, TIP_GAP
            return
        self.tip_wait -= dt
        if self.tip_wait > 0 or self.meet is not None or g.over or g.inv_open or g.map_mode == 1 or self.start_a > 0.0 or self._under():
            return
        saved = self._saved("tips")
        for which in TIPS:
            if which in self.told_of or not self._wants(which):
                continue
            self.told_of.add(which)
            if self._times(saved, which) < TIMES:
                self._count("tips", which)
                self.tip_now = [which, self._advice(which), 0.0]
                return

    def _wants(self, which: str) -> bool:
        w, health = self.game.w, self.game.health()
        foes = [m for m in w.mons if m.alive and not m.disguised and (m.x, m.y) in w.visible]
        awake = [m for m in foes if m.awake]
        beside = sum(max(abs(m.x - w.px), abs(m.y - w.py)) == 1 for m in awake)
        if which == "heal":
            return health <= 0.4 * w.max_hp and "heal" in w.known and self._has("heal") is not None
        if which == "brute":
            return any(m.kind == "brute" and m.wind for m in awake)
        if which == "sleep":
            return any(not m.awake for m in foes) and not awake
        if which == "many":
            return beside >= 3
        if which == "oil":
            return w.oil <= 0.3 * data.OIL_MAX and self._flask() is not None
        if which == "boss":
            return any(m.kind.startswith("boss") for m in awake) and health <= 0.5 * w.max_hp
        if which == "full":
            return len(w.inv) >= SLOTS and not awake
        if which == "try":
            return not foes and health >= 0.8 * w.max_hp and any(it["k"] == "potion" and it["id"] not in w.known for it in w.inv)
        return not foes and health <= 0.5 * w.max_hp and w.oil > 0.5 * data.OIL_MAX

    def _has(self, potion: str) -> int | None:
        return next((i for i, it in enumerate(self.game.w.inv) if it["k"] == "potion" and it["id"] == potion), None)

    def _flask(self) -> tuple | None:
        """The nearest oil you know of."""
        w = self.game.w
        return min((p for p, it in w.items.items() if it.k == "oil" and w.explored[p[1] * dungeon.W + p[0]]), key=lambda p: math.dist(p, (w.px, w.py)), default=None)

    def _advice(self, which: str) -> str:
        w, device = self.game.w, self.game.input.last_device
        if which == "heal":
            i = self._has("heal") + 1
            return "Drink your potion of Healing: " + {"touch": f"tap slot {i}", "mouse": f"click slot {i}", "gamepad": "X opens the pack"}.get(device, f"press {i}")
        if which == "oil":
            x, y = self._flask()
            dx, dy = x - w.px, y - w.py
            way = "".join(name for name, on in (("north", dy < -abs(dx) / 2), ("south", dy > abs(dx) / 2), ("west", dx < -abs(dy) / 2), ("east", dx > abs(dy) / 2)) if on)
            return f"The oil runs low. You have passed a flask: it is {way} of here, on the map" if (dx, dy) != (0, 0) else "The oil runs low"
        return {"brute": "Its fists are up: step away now, and they hit nothing", "sleep": "It is asleep. Your first blow does 2 more, or you can go round it",
                "many": "Back into a passage: there only one of them can reach you", "boss": "You can go back up and rest. It won't follow, but it heals a little as well",
                "full": "Your pack is full. Drink, read or drop something to have room for more", "try": "You are well and alone: a good time to find out what an unknown potion does",
                "rest": "While the lantern burns, every 7 turns give you back 1 health"}[which]

    def _seen(self, dt: float) -> None:
        """Whom you see comes on to the list, and leaves it again."""
        g, w = self.game, self.game.w
        now = {m.uid for m in w.mons if m.alive and not m.disguised and not m.kind.startswith("boss") and w.monster_visible(m)} if not g.over else set()
        for uid in now | set(self.near_a):
            to = float(uid in now)
            a = to if self.view.calm else max(0.0, min(1.0, self.near_a.get(uid, 0.0) + (dt if to else -dt) * 6))
            if a > 0.0 or to:
                self.near_a[uid] = a
            else:
                self.near_a.pop(uid, None)

    def loading(self, gfx, dt: float) -> None:
        """A floor that isn't ready yet: the flame, and nothing to be seen by it."""
        self.waited += dt
        W, H = self.size
        a = 1.0 if self.view.calm else ease((self.waited - 0.15) / 0.4)
        beat = 1.0 if self.view.calm else 1.0 + 0.06 * math.sin(self.waited * 9) + 0.04 * math.sin(self.waited * 15.7)
        depth = self.game.w.depth
        c = gfx.begin_ui()
        c.rect(0, 0, W, H, (3, 3, 5))
        c.glow(W / 2, H * 0.44, 210 * beat, (255, 150, 70, int(44 * a)))
        self.icons.draw(c, "flame", W / 2, H * 0.44, 84 * (0.96 + 0.04 * beat), kit.alpha(AMBER, a))
        c.text(art3d.realm_for(depth).name, W / 2, H * 0.44 + 110, 36, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        c.text(f"Down to floor {depth}", W / 2, H * 0.44 + 158, 24, kit.alpha(kit.DIM, a), weight="semibold", align="center", anchor="middle")
        c.end()

    def _edge(self, c, colour, a: float) -> None:
        W, H = self.size
        on, off, k = (*colour, int(a)), (*colour, 0), 0.14 * min(W, H)
        c.gradient(0, 0, W, k, on, off)
        c.gradient(0, H - k, W, k, off, on)
        c.gradient(0, 0, k, H, on, off, angle=0.0)
        c.gradient(W - k, 0, k, H, off, on, angle=0.0)

    # ------------------------------------------------------------------ top left: body and light
    def _lean(self) -> float:
        """How your lantern hangs up there: it goes the way yours goes, but never so far that it lies on the words beside it."""
        far = LEAN * (0.7 if self.upright else 1.0)
        return 0.0 if self.view.calm else -far * math.tanh(float(self.view.lamp.swing[0]) * 0.5 / far)

    def _vitals(self, c, a: float) -> None:
        """The lantern, and beside it your health, how long the light lasts, and whatever has got into you."""
        g, w, calm = self.game, self.game.w, self.view.calm
        health, small = g.health(), self.upright
        left, long = self._edges()[0], 112.0 if small else 236.0
        dim = kit.alpha(kit.DIM, a)
        low = w.oil <= data.WARN_OIL
        k = 0.9 if small else 1.12
        new = 0.0 if calm else pop(self.since["oil"], 0.5)
        lantern(c, self.icons, left + 28 * k, 28, k, self.oil, self._lean(), a, 0.0 if calm else self.t, low and not calm, new)
        x = left + (62 if small else 82)
        dying = health <= 0.3 * w.max_hp
        beat = 1.0 if calm or not dying else 0.75 + 0.25 * math.sin(self.t * 8)
        hit = 0.0 if calm else pop(self.since["hurt"], 0.35)
        y = 60.0
        self.icons.draw(c, "heart", x + 13, y, 30 * (1.0 + 0.3 * hit), kit.alpha(RED, a))
        bx = x + 38
        c.rect(bx, y - 8, long, 16, kit.alpha(BAR, a), radius=8)
        if self.trail > self.hp + 0.002:
            c.rect(bx, y - 8, max(16.0, long * min(1.0, self.trail)), 16, kit.alpha((255, 214, 196, 210), a), radius=8)
        if self.hp > 0.001:
            c.rect(bx, y - 8, max(16.0, long * min(1.0, self.hp)), 16, kit.alpha(kit.mix((150, 34, 34), RED, beat), a), radius=8, intensity=1.15 + 0.6 * hit)
        text = f"{max(0, health)}"
        x += 38 + long + 12
        c.text(text, x, y + 10, 30, kit.alpha(kit.mix(kit.TEXT, RED, 1.0 if dying else hit), a), weight="bold")
        c.text(f"/ {w.max_hp}", x + 6 + c.measure(text, 30, "bold"), y + 10, 20, dim, weight="semibold")
        x, y = bx - 38, 104.0
        if low:                                                               # neither the light's end nor the dark's sting is a surprise
            text = f"The lantern dies in {w.light_turns} turns" if w.oil > 0 else f"The dark bites in {w.dark_in} turns"
            kit.chip(c, x, y - 18, text, kit.alpha(RED if int(self.t * 3) % 2 and not calm else AMBER, a), fill=kit.alpha((74, 16, 10, 200), a))
        else:
            text = f"{w.light_turns}"
            c.text(text, x, y + 9, 26, kit.alpha(kit.mix(kit.TEXT, AMBER, new), a), weight="bold")
            c.text("turns of light", x + 8 + c.measure(text, 26, "bold"), y + 9, 19, dim, weight="semibold")
        at, end, y = x, self._chips_end(c), 134.0
        for name, n, colour in (("Poison", w.poison, GREEN), ("Murk", w.murk, VIOLET), ("Clarity", w.clarity, CYAN)):
            if n > 0:
                if at > x and at + c.measure(f"{name} {n}", 19, "semibold") + 48 > end:
                    at, y = x, y + 44                                         # (the next goes under it, not into the plan)
                at += kit.chip(c, at, y, f"{name} {n}", kit.alpha(colour, a), fill=kit.alpha((14, 14, 22, 170), a)) + 8
        self.chips_low = y + 36 if at > x else 0.0

    def _chips_end(self, c) -> float:
        """How far to the right whatever ails you may reach: up to the plan, and to what is said over it."""
        words = self._to_beat()
        said = self._place_x() - (c.measure(words, 17, "semibold") + 30 if words else 0.0)
        return min(self._plan_at()[0], said if self.upright else self.size[0]) - 12

    # ------------------------------------------------------------------ top right: where you are
    def _place_x(self) -> float:
        return self._edges()[1] - (2 * BUTTON + 18 if self.game.input.last_device == "touch" else 0)

    def _to_beat(self) -> str:
        """How the run stands against the best one."""
        g = self.game
        whose = ("New", "your") if g.daily is None else ("Today's", "today's")
        return f"{whose[0]} best" if g.beaten else f"{max(0, g.before - g.told[1]):,} to {whose[1]} best" if g.before else ""

    def _place(self, c, a: float) -> None:
        """The realm, the floor and how many there are, the score and what there is to beat; and under it all the plan."""
        g, w, calm = self.game, self.game.w, self.view.calm
        x = self._place_x()
        ink, dim = kit.alpha(kit.TEXT, a), kit.alpha(kit.DIM, a)
        c.text(art3d.realm_for(w.depth).name.upper(), x, 44, 16, dim, weight="semibold", tracking=0.14, align="right")
        c.text(f"Floor {w.depth}", x, 86, 40, ink, weight="bold", align="right")
        step, deep = 15.0, max(w.max_depth, w.depth)
        for i in range(data.MAX_DEPTH):                                       # ten steps down; something waits on two of them
            nx, there = x - (data.MAX_DEPTH - i) * step + 4, i + 1 == w.depth
            tall = 13.0 if i + 1 in (5, 10) else 7.0
            c.rect(nx, 102 - tall / 2, step - 4, tall, kit.alpha(kit.TEXT if there else AMBER if i < deep else (255, 255, 255, 52), a), radius=3, intensity=1.2 if there else 1.0)
        got, best = 0.0 if calm else pop(self.since["gold"], 0.4), 0.0 if calm else pop(self.since["best"], 1.2)
        score = f"{round(self.score):,}"
        c.text(score, x, 141, 26 * (1.0 + 0.16 * got + 0.2 * best), kit.alpha(kit.mix(AMBER, (255, 246, 214), max(got, best)), a), weight="bold", align="right", intensity=1.0 + 0.5 * best)
        if g.daily_run:
            c.text("DAILY", x - c.measure(score, 26, "bold") * 1.2 - 16, 141, 15, dim, weight="semibold", tracking=0.12, align="right")
        if g.beaten:
            word = self._to_beat()
            c.text(word, x, 168, 18, kit.alpha(AMBER, a), weight="bold", align="right")
            self.icons.draw(c, "trophy", x - c.measure(word, 18, "bold") - 15, 162, 18 * (1.0 + 0.6 * best), kit.alpha(AMBER, a))
        elif g.before:
            c.text(self._to_beat(), x, 168, 17, dim, weight="semibold", align="right")
        if g.input.last_device == "touch" and not g.over:
            px, py, r = self._pause()
            kit.round_button(c, self.icons, px, py, r, "pause")
        if g.map_mode == 0:
            px, py, pw, ph = self._plan_at()
            c.rect(px - 8, py - 8, pw + 16, ph + 16, (6, 7, 11, int(96 * a)), radius=14)
            self._plan(c, px, py, pw / dungeon.W, a)

    def _near_at(self) -> tuple:
        """The first line about whoever is near: its corner, and how wide and high each is. Under the plan, or, in a window
        that stands upright, one beside the other to the left of it, where they do not lie over the floor."""
        x, y, w, h = self._plan_at()
        if self.upright:
            left = self._edges()[0]
            return left, max(226.0, self.chips_low + 8), (x - 14 - left) / NEAR, 62.0
        return x, y + h + 22 if self.game.map_mode != 2 else y, w, 58.0

    def _near(self, c, a: float) -> None:
        """Whom you see: their picture, name and health, and what they are about to do. A chest is a chest until it bites."""
        g, w = self.game, self.game.w
        a *= 1.0 - ease(max(self.map_a, self.pack_a))
        if self.size[0] < 1700:                                               # (what is said in the middle of the window goes first)
            a *= 1.0 - self._saying()
        folk = [m for m in w.mons if m.uid in self.near_a]
        if a <= 0.004 or not folk:
            return
        x, y, wide_, high = self._near_at()
        if self._boss_low and self._boss_now() is not None:
            y = max(y, 418.0)
        folk.sort(key=lambda m: (not (m.wind or m.rear or m.kind == "bloat" and m.fuse), not m.awake, max(abs(m.x - w.px), abs(m.y - w.py)), m.uid))
        for i, m in enumerate(folk[:NEAR]):
            b, r, top = a * ease(self.near_a[m.uid]), high - 8, y + i * high
            if self.upright:
                self._near_small(c, m, x + i * wide_, y, wide_ - 8, high, b)
                continue
            c.rect(x - 8, top, wide_ + 16, r, (6, 7, 11, int(112 * b)), radius=13)
            self._face(c, m.kind, x - 4, top + 3, r - 6, b)
            tx, room, size = x + r + 2, wide_ - r - 4, 18.0
            state = "Asleep" if not m.awake else "About to burst" if m.kind == "bloat" and m.fuse else "About to strike" if m.wind or m.rear else ""
            name = data.the(m.kind)
            both = bool(state) and c.measure(name, size, "semibold") + 14 + c.measure(state, size - 3, "semibold") <= room
            danger = bool(state) and m.awake
            if not state or both:
                c.text(name, tx, top + r * 0.34, kit.fit_text(c, name, room, size, "semibold", 11), kit.alpha(kit.TEXT, b), weight="semibold", anchor="middle")
            if state:
                c.text(state, tx + room if both else tx, top + r * 0.34, size - 3 if both else size - 1, kit.alpha(RED if danger else kit.DIM, b), weight="semibold", align="right" if both else "left", anchor="middle")
            n = f"{g.health(m)}"
            long = room - 34
            c.rect(tx, top + r * 0.70 - 3, long, 6, kit.alpha(BAR, b), radius=3)
            c.rect(tx, top + r * 0.70 - 3, max(6.0, long * g.health(m) / m.max_hp), 6, kit.alpha(RED, b), radius=3)
            c.text(n, tx + room, top + r * 0.70, 15, kit.alpha(kit.DIM, b), weight="bold", align="right", anchor="middle")
        if len(folk) > NEAR and not self.upright:
            c.text(f"and {len(folk) - NEAR} more", x + wide_, y + NEAR * high + 12, 15, kit.alpha(kit.DIM, a), weight="semibold", align="right", anchor="middle")

    def _near_small(self, c, m, x, y, w, h, a: float) -> None:
        """The same with no room for words: the picture, the health, and a mark on whoever sleeps or is about to strike."""
        c.rect(x, y, w, h, (6, 7, 11, int(112 * a)), radius=12)
        self._face(c, m.kind, x + 3, y + 3, h - 18, a)
        danger = m.wind or m.rear or m.kind == "bloat" and m.fuse
        mid = x + (h - 14 + w) / 2
        c.text(f"{self.game.health(m)}", mid, y + (h - 14) * 0.72 if danger or not m.awake else y + (h - 14) / 2 + 1, 17, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        if danger or not m.awake:
            c.text("!" if danger else "zz", mid, y + (h - 14) * 0.3, 19 if danger else 14, kit.alpha(RED if danger else kit.DIM, a), weight="bold", align="center", anchor="middle")
        c.rect(x + 8, y + h - 12, w - 16, 5, kit.alpha(BAR, a), radius=2.5)
        c.rect(x + 8, y + h - 12, max(5.0, (w - 16) * self.game.health(m) / m.max_hp), 5, kit.alpha(RED, a), radius=2.5)

    def _face(self, c, kind: str, x, y, size, a: float) -> None:
        """Somebody's picture ("player": yours)."""
        picture = self.view.kit.portrait(kind, may_make=False)
        if picture is not None:
            c.image(picture, x, y, size, size, color=(255, 255, 255, int(255 * a)))
        elif kind in data.MONSTERS:
            c.circle(x + size / 2, y + size / 2, size * 0.3, (*data.MONSTERS[kind]["color"], int(255 * a)))

    @property
    def _boss_low(self) -> bool:
        """Whether there is no room for a boss's bar between what stands in the two upper corners."""
        return self.size[0] <= 1240

    def _boss_now(self):
        w, g = self.game.w, self.game
        return next((m for m in (*w.mons, *g.doomed) if m.kind.startswith("boss") and m.awake and (m.alive or m in g.doomed) and w.monster_visible(m)), None)

    def _boss(self, c, a: float) -> None:
        boss = self._boss_now()
        a *= 1.0 - ease(max(self.map_a, self.pack_a))
        if self._boss_low:
            a *= 1.0 - self._saying()
        if boss is None or a <= 0.0:
            return
        (left, right), W = self._edges(), self.size[0]
        room = min(460.0, right - left if self._boss_low else right - left - 2 * 480)
        y, x = 372.0 if self._boss_low else 62.0, W / 2 - room / 2
        self._face(c, boss.kind, x - 4, y - 44, 76, a)
        name = data.MONSTERS[boss.kind]["name"]
        c.text(name, x + 80, y, kit.fit_text(c, name, room - 80, 27, "bold", 16), kit.alpha(kit.TEXT, a), weight="bold", shadow=(0, 2, 6, (0, 0, 0, int(170 * a))))
        c.rect(x + 80, y + 14, room - 80, 11, (255, 255, 255, int(40 * a)), radius=5.5)
        c.rect(x + 80, y + 14, max(11.0, (room - 80) * self.game.health(boss) / boss.max_hp), 11, kit.alpha(RED, a), radius=5.5, intensity=1.2)

    # ------------------------------------------------------------------ over their heads
    def _heads(self, c) -> None:
        g, w, view = self.game, self.game.w, self.view
        W, H = self.size
        for m in (*w.mons, *g.doomed):
            if not (m.alive or m in g.doomed) or m.disguised or not w.monster_visible(m):
                continue
            x, y = view.screen(m.rx, m.ry, view.height(m))
            if not (-40 < x < W + 40 and -40 < y < H + 40):
                continue
            if not m.awake:
                up = 0.0 if view.calm else 3 * math.sin(self.t * 2 + m.uid)
                c.text("z", x + 6, y + 2 + up, 26, (200, 212, 255, 210), weight="bold")
                c.text("z", x + 22, y - 14 + up, 18, (200, 212, 255, 150), weight="bold")
                continue
            if g.health(m) < m.max_hp and not m.kind.startswith("boss"):
                c.rect(x - 27, y - 4, 54, 7, (0, 0, 0, 150), radius=3.5)
                c.rect(x - 26, y - 3, max(5.0, 52 * g.health(m) / m.max_hp), 5, RED, radius=2.5)
            if (m.wind or m.rear or (m.kind == "bloat" and m.fuse)) and not g.over:
                c.text("!", x, y - 12, 38, (*RED, 255), weight="bold", align="center", shadow=(0, 2, 5, (0, 0, 0, 200)), intensity=1.3)

    def _pops(self, c) -> None:
        """Numbers that rise from whoever they are about. One that would lie on another goes over it."""
        g, W = self.game, self.size[0]
        put: list = []
        for px, py, text, colour, size, left, life, rise in reversed(g.pops):
            risen = rise * (life - left)
            x, y = self.view.screen(px / T - 0.5, (py - 6 + risen) / T, 1.5 + risen / 45.0)
            size *= 1.45
            half = wide(text, size, "bold") / 2
            x = min(max(x, half + 8), W - half - 8)
            for _ in range(6):
                other = next((o for o in put if abs(o[0] - x) < o[2] + half and abs(o[1] - y) < (o[3] + size) * 0.42), None)
                if other is None:
                    break
                y = other[1] - (other[3] + size) * 0.43
            put.append((x, y, half, size))
            c.text(text, x, y, size, (*colour[:3], int(255 * min(1.0, left / life * 2.2))), weight="bold", align="center", shadow=(0, 2, 5, (0, 0, 0, 170)))

    # ------------------------------------------------------------------ along the bottom
    def _pack_row(self, c, a: float) -> None:
        """What you wield and wear, and the eight things you carry. A potion you don't know has a question mark."""
        g, w = self.game, self.game.w
        mouse = g.input.last_device == "mouse"
        lo, hi = w.atk_range
        for what, it, text in (("weapon", w.weapon, f"{lo}\u2013{hi}"), ("armour", w.armour, f"+{w.defence}")):
            r = self.worn(what)
            hover = g.hover_btn == what and mouse
            c.rect(*r, kit.alpha((66, 50, 30, 220) if hover else (34, 25, 15, 190), a), radius=r.w * 0.22, border=1.5, border_color=(255, 206, 138, int((150 if hover else 84) * a)))
            self._held(c, it, r, a)
            size = 13.0 if self.upright else 17.0
            tag = c.measure(text, size, "bold") + 10
            c.rect(r.right - tag - 3, r.bottom - size - 7, tag, size + 4, (8, 8, 12, int(200 * a)), radius=6)
            c.text(text, r.right - 3 - tag / 2, r.bottom - size / 2 - 5, size, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        for i in range(SLOTS):
            r = self.slot(i)
            hover = g.hover_slot == i and i < len(w.inv) and mouse
            c.rect(*r, kit.alpha((40, 42, 54, 200) if hover else (6, 7, 11, 150), a), radius=r.w * 0.22, border=1.5, border_color=(255, 255, 255, int((90 if hover else 26) * a)))
            if i < len(w.inv):
                it = w.inv[i]
                self._held(c, it, r, a)
                if it is w.weapon or it is w.armour:
                    c.circle(r.right - r.w * 0.18, r.y + r.w * 0.18, 4.5, kit.alpha(AMBER, a))
                elif it["k"] == "potion" and it["id"] not in w.known:
                    c.text("?", r.right - r.w * 0.2, r.y + r.w * 0.25, r.w * 0.27, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
            c.text(str(i + 1), r.x + r.w * 0.12, r.y + r.w * 0.27, 15, (255, 255, 255, int(170 * a)), weight="semibold")

    def _held(self, c, it: dict, r: pygame.Rect, a: float) -> None:
        """A thing in its slot. One that has just come is not there before it has, and then for a moment larger."""
        t = self.mine.get(id(it), 9.0) - FLIGHT
        if t < 0.0 and not self.view.calm:
            return
        size = r.w * (0.78 + (0.0 if self.view.calm else 0.34 * pop(t, 0.3)))
        self._thing(c, it, r.centerx - size / 2, r.centery + r.w * 0.03 - size / 2, size, a)

    def _thing(self, c, it: dict, x, y, size, a: float = 1.0) -> None:
        picture = self.view.kit.picture(it, self.game.w.look.get(it.get("id")), may_make=False)
        if picture is not None:
            c.image(picture, x, y, size, size, radius=size * 0.12, color=(255, 255, 255, int(255 * a)))

    def _flying(self, c) -> None:
        """What you have just picked up, on its way over your head to where it is kept."""
        for what, (x, y), to, t in self.flights:
            end = self._aim(to)
            if end is None:
                continue
            k = ease(t / FLIGHT)
            px, py = x + (end[0] - x) * k, y + (end[1] - y) * k - 90 * math.sin(k * math.pi)
            if isinstance(what, dict):
                size = 84 - 24 * k
                self._thing(c, what, px - size / 2, py - size / 2, size)
            else:
                for i in range(4):                                            # a few drops, one after another
                    j = ease(max(0.0, t - 0.04 * i) / FLIGHT)
                    qx, qy = x + (end[0] - x) * j, y + (end[1] - y) * j - 90 * math.sin(j * math.pi)
                    c.glow(qx, qy, 15 - 2 * i, (*what, 130))
                    c.circle(qx, qy, 6.5 - i, what, intensity=1.4)

    def _log(self, c, a: float) -> None:
        """The newest of it stands lowest, and it all steps back when nothing more is said."""
        left, right = self._edges()
        x, y, _size, _gap = self._slots()
        a *= 1.0 - ease(self.pack_a)                                          # (the open pack has its keys there)
        room = x - left - 36
        base = self.size[1] - 58.0
        if not self._beside:                                                  # no room beside the pack: over it
            a *= 1.0 - self.start_a
            room, base = min(right - left, 640.0), y - 28
            if self._stacked and self.point_a > 0.01:
                room, base = (room, base - 84) if self.upright else (min(room, right - left - 340), base)
        rows = []
        for age, (text, colour, times) in enumerate(reversed(self.game.told[0][-LINES:])):
            for line in reversed(kit.wrap(c, text + (f"  \u00d7{times}" if times > 1 else ""), room, 22, "semibold", 2)):
                rows.append((line, colour, age))
        old = a * (1.0 - 0.45 * ease((self.quiet - 5.0) / 2.0))
        for i, (line, colour, age) in enumerate(rows[:LINES + 1]):
            c.text(line, left, base - i * 31, 22, (*kit.mix(colour, (255, 255, 255), 0.35)[:3], int((255, 180, 105)[age] * old)), weight="semibold", shadow=(0, 2, 5, (0, 0, 0, int(150 * a))))

    def _press(self, c) -> None:
        a = self.point_a
        if a <= 0.01:
            return
        for name, r in self.buttons().items():
            if name not in BUTTONS:
                continue
            hover = self.game.hover_btn == name and self.game.input.last_device == "mouse"
            c.circle(r.centerx, r.centery, r.w / 2, (255, 255, 255, int((58 if hover else 26) * a)), border=1.4, border_color=(255, 255, 255, int((150 if hover else 56) * a)))
            self._glyph(c, name, r.centerx, r.centery, kit.alpha(kit.TEXT, a))
            c.text(BUTTONS[name][0], r.centerx, r.bottom + 16, 15, kit.alpha(kit.DIM, a), weight="semibold", align="center", anchor="middle")

    def _glyph(self, c, name: str, x, y, ink) -> None:
        if name == "wait":
            self.icons.draw(c, "timer", x, y, 30, ink)
        elif name == "get":                                                   # down into the hand
            c.line(x, y - 13, x, y + 3, 3, ink)
            c.line(x - 7, y - 3, x, y + 4, 3, ink)
            c.line(x + 7, y - 3, x, y + 4, 3, ink)
            c.line(x - 12, y + 12, x + 12, y + 12, 3, ink)
        elif name == "bag":
            c.rect(x - 11, y - 7, 22, 20, (0, 0, 0, 0), radius=6, border=3, border_color=ink)
            c.arc(x, y - 7, 7, 3, math.pi, math.tau, ink)
            c.line(x - 5, y + 3, x + 5, y + 3, 3, ink)
        else:                                                                 # a sheet folded twice
            for k, (a, b) in enumerate(((-12, -4), (-4, 4), (4, 12))):
                lift = 3 if k % 2 else -3
                c.line(x + a, y - 9 - lift / 2, x + b, y - 9 + lift / 2, 2.6, ink)
                c.line(x + a, y + 9 - lift / 2, x + b, y + 9 + lift / 2, 2.6, ink)
            for k, px in enumerate((-12, -4, 4, 12)):
                d = 1.5 if k in (0, 2) else -1.5
                c.line(x + px, y - 9 + d, x + px, y + 9 + d, 2.6, ink)

    # ------------------------------------------------------------------ words in the middle
    def _saying(self) -> float:
        """How much there is to be seen of a floor's name or of a notice."""
        g = self.game
        if not g.floor_banner and not g.notice:
            return 0.0
        left, total = (g.floor_banner or g.notice)[-2:]
        return 1.0 if self.view.calm else ease(min((total - left) * 5, left * 2.5, 1.0))

    def _words(self, c) -> None:
        g, w, W, H = self.game, self.game.w, *self.size
        room, a = min(W - 48, 1100.0), self._saying()
        y = H * (0.36 if self.upright else 0.31)                              # (under the bars, and whatever ails you)
        if g.floor_banner:
            text = g.floor_banner[0]
            c.text(art3d.realm_for(w.depth).name.upper(), W / 2, y - 62, 20, kit.alpha(kit.TEXT, a * 0.85), weight="semibold", tracking=0.2, align="center", shadow=(0, 2, 8, (0, 0, 0, int(180 * a))))
            c.text(text, W / 2, y, 72, kit.alpha(kit.TEXT, a), weight="bold", align="center", shadow=(0, 4, 14, (0, 0, 0, int(200 * a))))
            self._lines(c, g.floor_sub or SUBS.get(w.depth, ""), y + 40, room, a)
        elif g.notice:
            title, sub = g.notice[:2]
            size = kit.fit_text(c, title, room, 52)
            c.text(title, W / 2, y, size, kit.alpha(kit.TEXT, a), weight="bold", align="center", shadow=(0, 4, 14, (0, 0, 0, int(200 * a))))
            self._lines(c, sub, y + 40, room, a)
        self._hint(c)

    def _lines(self, c, text: str, y, room, a: float) -> None:
        for i, line in enumerate(kit.wrap(c, text, room, 24, "semibold", 3)):
            c.text(line, self.size[0] / 2, y + i * 32, 24, kit.alpha(kit.TEXT, a * 0.9), weight="semibold", align="center", shadow=(0, 2, 8, (0, 0, 0, int(190 * a))))

    def _under(self):
        """What you stand on that you may pick up."""
        w = self.game.w
        it = w.items.get((w.px, w.py))
        return it if it is not None and it.k not in ("gold", "oil", "chest") else None

    def _hint(self, c) -> None:
        """One thing at a time, over the pack: what lies under your feet and how to take it; who is new here; what would help
        just now; and in your first runs, for the first few turns, how to do anything at all."""
        g, w = self.game, self.game.w
        if self.start_a > 0.01:
            return
        device = g.input.last_device
        under = self._under()
        if under is not None:
            name = w._floor_item_name(under)
            how = {"mouse": f"Click yourself to pick up: {name}", "touch": f"Tap yourself to pick up: {name}"}.get(device)
            self._row(c, () if how else (("A" if device == "gamepad" else "G", f"Pick up: {name}"),), how)
        elif self.meet is not None:
            self._card(c, self.meet[0], 1.0 if self.view.calm else ease(self.meet[1] / 0.25))
        elif self.tip_now is not None:
            _which, words, t = self.tip_now
            self._row(c, (), words, "bulb", 1.0 if self.view.calm else ease(min(t / 0.25, (TIP_TIME - t) / 0.4)))
        elif self.cards and w.turn < HINT_TURNS and w.depth == 1:
            self._row(c, KEYS.get(device, KEYS["keyboard"]) if device not in TAPS else (), TAPS.get(device))

    def _card(self, c, kind: str, a: float) -> None:
        """Somebody you have not met before (or only once): who it is, and what helps."""
        W, y = self.size[0], self._over()
        room = min(W - 48, 760.0)
        size = 84.0 if self.upright else 104.0
        lines = kit.wrap(c, MEET[kind], room - size - 60, 21, "semibold", 3)
        name = data.MONSTERS[kind]["name"]
        w = max([c.measure(name, 27, "bold")] + [c.measure(line, 21, "semibold") for line in lines]) + size + 60
        h = max(size + 12, 58 + 28 * len(lines) + 14)
        x, y = W / 2 - w / 2, y - h + 16 * (1 - a)
        kit.glass(c, x, y, w, h, radius=24, fill=kit.alpha((10, 11, 16, 214), a), border=kit.alpha(kit.LINE, a), shadow=0.4 * a)
        self._face(c, kind, x + 14, y + h / 2 - size / 2, size, a)
        tx, top = x + size + 32, y + h / 2 - (36 + 28 * len(lines)) / 2
        c.text(name, tx, top + 15, 27, kit.alpha(AMBER, a), weight="bold", anchor="middle")
        for i, line in enumerate(lines):
            c.text(line, tx, top + 50 + 28 * i, 21, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")

    def _row(self, c, keys, text: str | None = None, icon: str | None = None, a: float = 1.0) -> None:
        """Keys and what they do (or just words), on glass over the pack, in as many rows as they need."""
        W, y = self.size[0], self._over()
        room, size = W - 72, 20
        if text:
            pad = 40 if icon else 0
            lines = kit.wrap(c, text, min(room, 900.0) - pad, 22, "semibold", 3)
            w = max(c.measure(line, 22, "semibold") for line in lines) + 48 + pad
            h = 30 * len(lines) + 20
            kit.glass(c, W / 2 - w / 2, y - h, w, h, radius=22, fill=(10, 11, 16, int(200 * a)), border=kit.alpha(kit.LINE, a), shadow=0.0)
            if icon:
                self.icons.draw(c, icon, W / 2 - w / 2 + 36, y - h / 2, 26, kit.alpha(AMBER, a))
            for i, line in enumerate(lines):
                c.text(line, W / 2 + pad / 2, y - h + 25 + 30 * i, 22, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
            return
        rows, x = [[]], 0.0
        for key, label in keys:
            long = max(c.measure(key, size - 2, "semibold") + 18, size + 12) + 36 + c.measure(label, size)
            if rows[-1] and x + long > room:
                rows.append([])
                x = 0.0
            rows[-1].append((key, label, long))
            x += long
        w, h = max(sum(k[2] for k in row) for row in rows) + 22, 46 * len(rows) + 12
        kit.glass(c, W / 2 - w / 2, y - h, w, h, radius=22, fill=(10, 11, 16, 190), shadow=0.0)
        for i, row in enumerate(rows):
            at = W / 2 - (sum(k[2] for k in row) - 26) / 2
            for key, label, _long in row:
                at += kit.keycap(c, at, y - h + 12 + 46 * i, key, label, size)

    # ------------------------------------------------------------------ what the pointer lies on
    def tip(self) -> tuple:
        """What to say about it: a title and, for some, a few words more."""
        g, w = self.game, self.game.w
        if g.input.last_device != "mouse":
            return "", ""
        if 0 <= g.hover_slot < len(w.inv):
            it = w.inv[g.hover_slot]
            return w.item_name(it), w.item_info(it)
        if g.hover_btn in WORN:
            it = w.weapon if g.hover_btn == "weapon" else w.armour
            return w.item_name(it), "What you wield." if g.hover_btn == "weapon" else "What you wear: every blow does so much less. Bolts and blasts go through it."
        if g.hover_btn:
            name, key, about = BUTTONS["map" if g.hover_btn == "plan" else g.hover_btn]
            return f"{name}  ({key})", about
        if g.hover_tile is None:
            return "", ""
        x, y = g.hover_tile
        if not (0 <= x < dungeon.W and 0 <= y < dungeon.H):
            return "", ""
        m, it = w.mon_at.get((x, y)), w.items.get((x, y))
        if m is not None and m.alive and not m.disguised and w.monster_visible(m):
            return f"{m.name}   {m.hp} / {m.max_hp}", data.MONSTERS[m.kind]["blurb"]
        if not w.explored[y * dungeon.W + x]:
            return "", ""
        if it is not None and it.k == "chest" or m is not None and m.alive and m.disguised:       # (nothing gives away which it is)
            return "Chest", "A treasure chest. Probably."
        if it is not None:
            name = w._floor_item_name(it)
            return name[0].upper() + name[1:], ""
        if (x, y) == w.floor.exit:
            return ("The way out", "Daylight.") if w.depth == data.MAX_DEPTH else ("Stairs", f"Down to floor {w.depth + 1}.")
        return "", ""

    def _tip(self, c) -> None:
        title, body = self.tip()
        if not title:
            return
        W, H = self.size
        lines = kit.wrap(c, body, 340, 19, lines=4) if body else []
        w = max([c.measure(title, 22, "bold")] + [c.measure(line, 19) for line in lines]) + 40
        h = 46 + 26 * len(lines) + (6 if lines else 0)
        mx, my = self.game.input.mouse_pos
        x = min(W - w - 12, mx + 26)
        y = my - h - 16 if my > H - 240 else my + 30
        kit.glass(c, x, y, w, h, radius=16, fill=(16, 17, 24, 236), shadow=0.5)
        c.text(title, x + 20, y + 23, 22, kit.TEXT, weight="bold", anchor="middle")
        for i, line in enumerate(lines):
            c.text(line, x + 20, y + 56 + 26 * i, 19, kit.DIM, anchor="middle")

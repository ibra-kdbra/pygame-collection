"""Lantern Maze's HUD in the engine window, in UI pixels (1080 tall): the oil and the seconds of light it gives, the
score, the floor and its map, the panel before the first step, and the look back when the lantern has gone out.

What is won is counted where it lands: points fly to the score, and oil fills the gauge when it reaches the lantern. The
HUD only reads the game's state; moments it should react to arrive through ``event``.
"""

from __future__ import annotations

import math

import pygame

from ...core.tween import clamp
from ...engine import textures
from ...shell import kit
from . import sound
from .chart3d import PAINT, PORTAL_INK, ROUTE, UNROLL, WALK, Map, ease, parchment
from .game import CHAIN_FOR, CLEAR_FOR, DARK, EDGE_SHARE, GLOW_RANGE, HUM_RANGE, SKIP_AFTER, SWAP_AT

AMBER, RED, CYAN, GOLD, BLUE = (255, 196, 112), (255, 92, 92), (112, 224, 255), (255, 214, 92), (150, 200, 255)
GAIN = (CYAN, AMBER)                                    # what a small and a large crystal bring
MARGIN = 70.0                                           # from the edge of a 16:9 picture
MAP = 280.0                                             # the map's side
MAP_Y = 122.0
BAR, BAR_W = 124.0, 220.0                               # from "100%" to the oil's bar, and how long that is
PANEL_Y = 212.0
NIGHT = (9, 8, 13)
PLATE = (12, 11, 17)
REST, FLY = 0.42, 0.42                                  # seconds points stay where they were won, and take to the score
TIP_TIME, TIP_GAP, TIP_TIMES = 6.0, 2.5, 2              # seconds a hint shows, and the least between two; how often in all

TIPS = {                                                # what is worth telling a new player, first things first: (text, key for the device)
    "low": ("Low on oil: a crystal or the portal fills your lantern", {}),
    "turn": ("Dead end: turn right round", {"keyboard": "Space", "gamepad": "A", "mouse": "Turn around", "touch": "Turn around"}),
    "crystal": ("Walk into the crystals: they are oil for your lantern", {}),
    "glow": ("Blue light at the edge: the portal is on that side", {}),
    "hum": ("That hum is the portal: the higher it climbs, the closer you are", {}),
    "map": ("Your map draws itself as you explore. This puts it away", {"keyboard": "Tab", "gamepad": "Y", "mouse": "Tab", "touch": "Tap it"}),
    "deep": ("Down here you see less far, but there are more crystals", {}),
}
BY_HEART = {                                            # the flame, a crystal, the portal: all there is to know, by Hardcore or not
    False: ("Your light burns oil", "Crystals are oil", "The portal leads deeper"),
    True: ("Oil burns 20% faster", "Crystals give 10% less", "Find the portal by ear"),
}


def veil(t: float) -> float:
    """How much of the portal's light covers the picture, ``t`` seconds after stepping in: all of it while the floors
    change."""
    return ease((t - 0.3) / 0.45) if t < SWAP_AT else 1.0 - ease((t - SWAP_AT) / (CLEAR_FOR - SWAP_AT))


def control_hints(device: str, hard: bool = False) -> tuple[list, str]:
    """The keys (or moves) to show for the device in use, and the line that invites the start."""
    if device == "gamepad":
        keys, prompt = [("Left stick", "Walk"), ("Right stick", "Turn"), ("A", "Turn around"), ("Y", "Map"), ("Start", "Pause")], "Push the left stick to start"
    elif device == "touch":
        keys, prompt = [("Hold", "Walk"), ("Drag", "Steer"), ("Hold a side", "Turn"), ("Tap the map", "Put it away")], "Hold the screen to start walking"
    elif device == "mouse":
        keys, prompt = [("Hold", "Walk"), ("Drag", "Steer"), ("Hold a side", "Turn"), ("Tab", "Map"), ("Esc", "Pause")], "Hold the button to start walking"
    else:
        keys, prompt = [("W A S D", "Walk"), ("Left  Right", "Turn"), ("Space", "Turn around"), ("Tab", "Map"), ("Esc", "Pause")], "Press a movement key to start"
    return [k for k in keys if not hard or "map" not in f"{k[0]} {k[1]}".lower()], prompt


def tip_key(tip: str, device: str) -> str:
    """The key a hint is about, for the device in use."""
    return TIPS[tip][1].get(device, "")


class Note:
    """Something won, on its way to where it is counted: points to the score, oil to the lantern."""

    __slots__ = ("text", "label", "colour", "at", "home", "points", "oil", "hold", "age", "landed")

    def __init__(self, text: str, colour, at, home: str, points: int = 0, oil: float = 0.0, hold: float = REST, label: str = ""):
        self.text, self.colour, self.at, self.home, self.label = text, colour, at, home, label
        self.points, self.oil, self.hold = points, oil, hold
        self.age, self.landed = 0.0, False


class Hud:
    def __init__(self, view, host):
        self.view = view
        g = self.game = view.game
        self.icons = host.shared("icons")
        paper = host.shared("lantern_maze.paper", lambda ctx: textures.from_array(ctx, parchment(), srgb=True, name="parchment"))
        self.map, self.last = Map(paper), Map(paper)    # the one in the corner, and the one that is unrolled at the end
        self.t = 0.0
        self.score = float(g.score)                     # what is shown, on its way to what is so
        self.oil, self.was = float(g.fuel), float(g.fuel)
        self.pop, self.fill, self.found = kit.Spring(0.0, 260.0), kit.Spring(0.0, 300.0), kit.Spring(0.0, 260.0)
        self.map_a = 1.0 if g.show_map else 0.0
        self.start_a = 1.0
        self.pointer_a = self.touch_a = self.low_a = self.chain_a = 0.0
        self.chain = 0                                  # the last chain worth showing, while it fades
        self.gain = [CYAN, 0.0, 9.0, 0.0, False]        # the last oil: its colour, how much, seconds since, the gauge before, and whether that filled it
        self.pours: list = []                           # oil on its way: [how much, seconds, colour]
        self.notes: list = []
        self.cleared = None                             # what a floor brought: (title, line)
        self.glow_a = 0.0
        self.best_at_start = g.best or 0
        self.beat_best, self.best_t = False, 0.0
        self.route = [(g.px, g.py)]                     # the way walked on this floor
        self.onward: list | None = None
        self.words = ("", "")
        self.tip = None                                 # [text, key, seconds, name]
        self.tips_done: set = set()
        self.tip_wait = 1.0

    # ------------------------------------------------------------------ where things are, for the pointer
    def _edges(self) -> tuple:
        cx = self.view.ui_size[0] / 2
        half = min(cx, 960.0) - MARGIN                  # a wide screen keeps it all near the middle
        return cx - half, cx + half

    def map_rect(self) -> pygame.Rect:
        """The map, or the button that brings it back."""
        right = self._edges()[1]
        if self.game.show_map:
            return pygame.Rect(round(right - MAP), round(MAP_Y), round(MAP), round(MAP) + 46)
        return pygame.Rect(round(right - 150), round(MAP_Y), 150, 50)

    def turn_rect(self) -> pygame.Rect:
        return pygame.Rect(round(self._edges()[0]), 134, 240, 60)

    def pause_at(self) -> tuple[float, float, float]:
        """The pause button a touch screen gets: its middle and radius."""
        return self._edges()[1] - 29.0, 62.0, 29.0

    def on_pause(self, at) -> bool:
        x, y, r = self.pause_at()
        return self.game.input.last_device == "touch" and math.hypot(at[0] - x, at[1] - y) <= r + 8

    def _home(self, name: str) -> tuple:
        """Where something won is counted."""
        if name == "score":
            return self.view.ui_size[0] / 2, 70.0
        return self._edges()[0] + BAR + BAR_W * clamp(self.oil / 100.0), 67.0

    # ------------------------------------------------------------------ moments
    @property
    def held(self) -> int:
        """Points won but still on their way to the score."""
        return sum(n.points for n in self.notes if not n.landed)

    def jump(self) -> None:
        """Show what is so, at once."""
        g = self.game
        self.score, self.oil, self.was = float(g.score), float(g.fuel), float(g.fuel)
        self.pours, self.notes = [], []

    def event(self, kind: str, **kw) -> None:
        g, calm = self.game, self.view.calm
        W, H = self.view.ui_size
        if kind == "crystal":
            big = kw["at"][2]
            self.pours.append([self._new_oil(), 0.0 if calm else sound.FLIGHT, GAIN[big]])
            self._note(Note(f"+{kw['points']}", GAIN[big], (W / 2, H * 0.6), "score", points=kw["points"]))
            self.found.velocity += 6.0
        elif kind == "portal":
            # counted once the next floor shows: until then the portal's light covers the score and the gauge
            self.cleared = (f"Floor {g.floor} cleared", "" if g.crystals else "Every crystal found")
            y = H * 0.44 + (138 if self.cleared[1] else 92)
            self._note(Note(f"+{kw['points']}", kit.TEXT, (W / 2 - 128, y), "score", points=kw["points"], hold=math.inf, label="Points"))
            self._note(Note(f"+{int(kw['oil'])}%", AMBER, (W / 2 + 128, y), "oil", oil=self._new_oil(), hold=math.inf, label="Oil"))
        elif kind == "floor":
            self.route = [(g.px, g.py)]
            if calm:
                self.notes = [n for n in self.notes if n.hold < math.inf]
            for n in self.notes:
                if n.hold == math.inf:
                    n.hold = n.age + (0.0 if n.home == "score" else 0.1)
        elif kind == "low":
            self.fill.velocity += 7.0
        elif kind == "out":
            self.words = g.ending()
            told = g.daily is None or g.explored[int(g.level.exit[1]) * g.level.gw + int(g.level.exit[0])]
            self.onward = g.onward() if told else []    # everybody walks the same mazes today: that is not given away

    def _new_oil(self) -> float:
        """The oil that has just come in: what there was room for."""
        got = max(0.0, self.game.fuel - self.was)
        self.was = self.game.fuel
        return got

    def _note(self, n: Note) -> None:
        if self.view.calm:                              # nothing flies: it counts at once
            self._land(n)
        self.notes = [*self.notes[-5:], n]

    def _land(self, n: Note) -> None:
        n.landed = True
        if n.points:
            self.pop.velocity += 7.0
        if n.oil:
            self._pour(n.oil, n.colour)

    def _pour(self, oil: float, colour) -> None:
        """It reaches the lantern, and the gauge goes up."""
        self.gain = [colour, oil, 0.0, self.oil, self.game.fuel > 99.0]
        self.fill.velocity += 7.0

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g, calm = self.game, self.view.calm
        self.t += dt
        for spring in (self.pop, self.fill, self.found):
            spring.update(dt)
        self.map_a = kit.damp(self.map_a, 1.0 if g.show_map else 0.0, 14, dt)
        self.start_a = kit.damp(self.start_a, 0.0 if g.started else 1.0, 7, dt)
        self.pointer_a = kit.damp(self.pointer_a, 1.0 if self._pointer() else 0.0, 8, dt)
        self.touch_a = kit.damp(self.touch_a, 1.0 if g.input.last_device == "touch" else 0.0, 10, dt)
        self.low_a = kit.damp(self.low_a, 1.0 if g.fuel < g.low_at + 4 else 0.0, 8, dt)
        if g.combo >= 2:
            self.chain = g.combo
        self.chain_a = kit.damp(self.chain_a, 1.0 if g.combo >= 2 else 0.0, 12, dt)
        self.gain[2] += dt
        for p in self.pours:
            p[1] -= dt
        for oil, _left, colour in [p for p in self.pours if p[1] <= 0.0]:
            self._pour(oil, colour)
        self.pours = [p for p in self.pours if p[1] > 0.0]
        for n in self.notes:
            n.age += dt
            if not n.landed and n.age >= n.hold + FLY:
                self._land(n)
        self.notes = [n for n in self.notes if n.age < (n.hold + 0.7 if calm else n.hold + FLY + 0.12) or n.hold == math.inf]
        # what is counted: straight down as the oil burns, and up as more is poured in
        self.was = g.fuel
        oil = max(0.0, g.fuel - sum(p[0] for p in self.pours) - sum(n.oil for n in self.notes if not n.landed))
        self.oil = oil if calm or oil <= self.oil or oil - self.oil < 0.05 else kit.damp(self.oil, oil, 9, dt)
        target = float(g.score - self.held)
        self.score = target if calm or abs(target - self.score) < 0.5 else kit.damp(self.score, target, 11, dt)
        if self.best_at_start and self.score > self.best_at_start and not self.beat_best:
            self.beat_best, self.best_t = True, 0.0
        self.best_t += dt
        step = 0.45 if g.state == "play" else 0.0       # the very last one, however short
        if g.state in ("play", "dying") and math.dist((g.px, g.py), self.route[-1]) > step:
            self.route.append((g.px, g.py))
        self._teach(dt)

    def _pointer(self) -> bool:
        return self.game.input.last_device in ("mouse", "touch") and self.game.state == "play"

    @property
    def end_t(self) -> float:
        """Seconds the look back has been showing; below 0 before the lantern has gone out."""
        return self.game.state_t - DARK if self.game.state == "dying" else -1.0

    # ------------------------------------------------------------------ hints for a new player
    def _teach(self, dt: float) -> None:
        g = self.game
        if self.tip is not None:
            self.tip[2] += dt
            if self.tip[2] > TIP_TIME:
                self.tip, self.tip_wait = None, TIP_GAP
            elif self.tip[2] < TIP_TIME - 0.4 and (g.state != "play" or (self.tip[2] > 1.2 and self._learned(self.tip[3]))):
                self.tip[2] = TIP_TIME - 0.4            # done already: it may go
            return
        self.tip_wait -= dt
        if g.state != "play" or not g.started or g.banner_t > 0 or self.start_a > 0.1 or self.tip_wait > 0:
            return
        for tip in TIPS:
            if tip not in self.tips_done and self._wants(tip):
                self.tips_done.add(tip)
                seen = g.data.get("tips")
                if not isinstance(seen, dict):
                    seen = g.data["tips"] = {}
                times = seen.get(tip, 0)
                if isinstance(times, int) and times < TIP_TIMES:
                    seen[tip] = times + 1
                    g.save()
                    self.tip = [TIPS[tip][0], tip_key(tip, g.input.last_device), 0.0, tip]
                return

    def _wants(self, tip: str) -> bool:
        g, lv = self.game, self.game.level
        if tip == "low":
            return g.fuel < g.low_at
        if tip == "turn":                               # face to face with the end of a hall
            me = (int(g.px), int(g.py))
            c, s = round(math.cos(g.ang)), round(math.sin(g.ang))
            return me != lv.start and abs(c) + abs(s) == 1 and not lv.open(me[0] + c, me[1] + s) and sum(1 for _ in lv.neighbors(*me)) == 1
        if tip == "crystal":
            return g.floor == 1 and not g.crystals_got
        if tip == "glow":
            return self.glow_a > 0.3
        if tip == "hum":
            return g.crystals_got > 0 and g.exit_close > 0.25
        if tip == "map":
            return not g.hard and g.show_map and g.walked > 14
        return lv.dim

    def _learned(self, tip: str) -> bool:
        g = self.game
        return {"low": g.fuel > g.low_at + 8, "turn": bool(g.spin), "crystal": g.crystals_got > 0, "map": not g.show_map}.get(tip, False)

    # ------------------------------------------------------------------ drawing
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g, v = self.game, self.view
        W, H = v.ui_size
        c = gfx.begin_ui()
        cover = veil(g.state_t) if g.state == "cleared" else 0.0
        self._glow(c, W, H, dt)
        if g.state == "dying" and g.dim > 0:
            c.rect(0, 0, W, H, (0, 0, 0, int(255 * g.dim)))
        if cover > 0:                                   # the portal's light closing over you: blue, never a white flash
            c.rect(0, 0, W, H, (34, 74, 176, int(255 * cover)))
            c.glow(W / 2, H / 2, H * 0.95, (150, 200, 255, int(170 * cover)), softness=H * 0.95)
        if v.show_hud:
            shown = 1.0 if g.state != "cleared" else clamp(1.0 - g.state_t / 0.35) if g.state_t < SWAP_AT else 1.0 - cover
            shown *= 1.0 - g.dim
            if shown > 0.0:                             # the strip makes way for the portal's light, and is back with the floor
                self._strip(c, W, shown, dt)
            self._banners(c, W, H)
            if self.pointer_a > 0.02:
                self._zones(c, W, H)
            if self.start_a > 0.02:
                self._first(c, W, H)
            self._notes(c)
            self._told(c, W, H)
            if self.end_t > 0.0:
                self._look_back(c, W, H)
        c.end()

    def _glow(self, c, W: float, H: float, dt: float) -> None:
        """Explorer only: a blue breath at the side the portal is on, once it is near and out of sight."""
        g = self.game
        k = 0.0
        if not g.hard and g.state == "play" and g.started:
            k = max(0.0, 1.0 - (1.0 - g.exit_close) * HUM_RANGE / GLOW_RANGE)
            if k > 0.0 and self.view.portal_in_sight():
                k = 0.0                                 # its own light says it better
        self.glow_a = kit.damp(self.glow_a, k, 5, dt)
        if self.glow_a < 0.01:
            return
        b = g.exit_bearing
        # ahead, it is where the portal is; behind you, it keeps to the nearer side
        x = W / 2 + 0.5 * W * (math.sin(b) if math.cos(b) > 0 else math.copysign(1.0, math.sin(b)))
        beat = 1.0 if self.view.calm else 0.85 + 0.15 * math.sin(g.time * 3)
        tint = (96, 158, 255, int(120 * self.glow_a * beat))
        wide = 190.0
        c.gradient(x - wide, 0, wide, H, (*tint[:3], 0), tint, angle=0.0)
        c.gradient(x, 0, wide, H, tint, (*tint[:3], 0), angle=0.0)

    # -- the strip along the top
    def _strip(self, c, W: float, a: float, dt: float) -> None:
        c.gradient(0, 0, W, 190, (6, 5, 8, int(200 * a)), (6, 5, 8, 0))
        left, right = self._edges()
        self._oil(c, left, a)
        self._crystals(c, left + BAR + BAR_W + 56, a)
        self._score(c, W / 2, a)
        self._floor(c, right, a, dt)

    def _label(self, c, text: str, x: float, a: float, align: str = "left", colour=kit.DIM, y: float = 40.0) -> None:
        c.text(text, x, y, 15, kit.alpha(colour, a), weight="semibold", align=align, tracking=0.12)

    def _oil(self, c, x: float, a: float) -> None:
        """The oil as a share, and as the seconds of light it will give."""
        g, calm = self.game, self.view.calm
        beat = 0.5 + 0.5 * math.sin(g.time * 8) if not calm else 0.0
        colour = kit.mix(AMBER, kit.mix(RED, (255, 214, 206), 0.5 * beat), self.low_a)
        got, oil, age, before, full = self.gain
        fresh = max(0.0, 1.0 - age / 1.3)
        jolt = max(0.0, min(1.0, self.fill.value))
        self._label(c, "LOW ON OIL" if self.low_a > 0.5 else "OIL", x, a, colour=kit.mix(kit.DIM, RED, self.low_a))
        c.text(f"{math.ceil(self.oil - 1e-6)}%", x, 82, 38 * (1 + 0.1 * jolt), kit.alpha(colour, a), weight="bold")
        bx, by, bh = x + BAR, 58.0, 18.0
        c.rect(bx - 3, by - 3, BAR_W + 6, bh + 6, (6, 5, 8, int(120 * a)), radius=bh / 2 + 3, border=1.4, border_color=kit.alpha(kit.mix((255, 255, 255), colour, 0.6), (0.3 + 0.5 * jolt) * a))
        f = clamp(self.oil / 100.0)
        if f > 0.0:
            w = max(bh, BAR_W * f)
            c.gradient(bx, by, w, bh, kit.alpha(kit.mix(colour, (120, 58, 14), 0.55), a), kit.alpha(colour, a), angle=0.0, radius=bh / 2)
            start = BAR_W * clamp(before / 100.0)
            if fresh > 0.0 and w > start + 2:           # what has just come in, in the colour it came in
                lo = max(0.0, start - bh / 2)
                c.rect(bx + lo, by, w - lo, bh, kit.alpha(got, a * ease(fresh * 1.6)), radius=bh / 2, intensity=1.15)
            c.rect(bx + 7, by + 3.5, max(0.0, w - 14), 3, (255, 255, 255, int(70 * a)), radius=1.5)
        mark = bx + BAR_W * g.low_at / 100.0            # below this the flame gutters
        c.rect(mark - 1, by - 3, 2, bh + 6, (255, 255, 255, int((60 + 110 * self.low_a) * a)))
        self._label(c, f"{math.ceil(self.oil / g.drain - 1e-6)} s of light", bx, a, y=102, colour=kit.mix(kit.TEXT, colour, self.low_a))
        if fresh > 0.0 and oil > 0.0:
            up = 0.0 if calm else 8.0 * ease(age / 0.3)
            text = "Full" if full else f"+{max(1, round(oil))}%"
            c.text(text, bx + BAR_W, 110 - up, 21, kit.alpha(got, a * min(1.0, fresh * 2.5)), weight="bold", align="right")

    def _crystals(self, c, x: float, a: float) -> None:
        """This floor's crystals: found, and how many there are."""
        g = self.game
        whole = len(g.level.crystals)
        found = whole - len(g.crystals)
        every = found == whole
        pop = max(0.0, min(1.2, self.found.value))
        self._label(c, "ALL FOUND" if every else "CRYSTALS", x, a, colour=GOLD if every else kit.DIM)
        s = 15.0 * (1 + 0.3 * pop)
        c.rect(x + 13 - s / 2, 68 - s / 2, s, s, kit.alpha(GOLD if every else CYAN, a), rotation=math.pi / 4, radius=2)
        w = c.text(str(found), x + 36, 82, 38, kit.alpha(GOLD if every else kit.TEXT, a), weight="bold")[2]
        c.text(f"/ {whole}", x + 36 + w + 9, 82, 22, kit.alpha(kit.DIM, a), weight="semibold")

    def _score(self, c, cx: float, a: float) -> None:
        """The score, a line that fills on the way to your best, and a run of crystals with the time it has left."""
        g, best = self.game, self.best_at_start
        if self.beat_best:
            k = 1.0 if self.view.calm else ease(self.best_t / 0.3)
            c.text("NEW BEST", cx, 40, 15 + 6 * (1 - k), kit.alpha(GOLD, k * a), weight="bold", align="center", tracking=0.16)
        else:
            self._label(c, "SCORE", cx, a, "center")
        pop = max(0.0, min(1.2, self.pop.value))
        colour = kit.mix(GOLD if self.beat_best else kit.TEXT, AMBER, min(1.0, pop))
        c.text(f"{round(self.score):,}", cx, 90, 52 * (1.0 + 0.14 * pop), kit.alpha(colour, a), weight="bold", align="center", shadow=(0, 5, 16, (0, 0, 0, int(150 * a))))
        if best and not self.beat_best:
            text, bar = f"BEST {best:,}", 130.0
            x = cx - (bar + 14 + c.measure(text, 14, "semibold", tracking=0.1)) / 2
            c.rect(x, 104, bar, 5, (255, 255, 255, int(40 * a)), radius=2.5)
            c.rect(x, 104, max(5.0, bar * clamp(self.score / best)), 5, kit.alpha(AMBER, a), radius=2.5)
            c.text(text, x + bar + 14, 107, 14, kit.alpha(kit.DIM, a), weight="semibold", anchor="middle", tracking=0.1)
        k = self.chain_a * a
        if k > 0.02:
            y = 124.0
            text = f"Chain x{self.chain}"
            w = c.measure(text, 23, "bold") + 48
            c.rect(cx - w / 2, y, w, 42, (*PLATE, int(190 * k)), radius=21, border=1.2, border_color=kit.alpha(AMBER, 0.45 * k))
            c.text(text, cx, y + 18, 23, kit.alpha(AMBER, k), weight="bold", align="center", anchor="middle")
            left = clamp(g.combo_t / CHAIN_FOR) if g.combo >= 2 else 0.0
            c.rect(cx - (w - 40) / 2, y + 33, max(0.0, (w - 40) * left), 3, kit.alpha(AMBER, k), radius=1.5)

    def _floor(self, c, right: float, a: float, dt: float) -> None:
        """The floor, its place and its map."""
        g = self.game
        x = right - 74 * self.touch_a                   # beside the pause button, on a touch screen
        text = "   ·   ".join([f"FLOOR {g.floor}", *(["HARDCORE"] if g.hard else []), *(["DAILY"] if g.daily is not None else [])])
        self._label(c, text, x, a, "right", RED if g.hard else kit.DIM)
        c.text(self.view.place.name, x, 82, 38, kit.alpha(kit.TEXT, a), weight="bold", align="right")
        if self.touch_a > 0.02 and g.state == "play":
            px, py, r = self.pause_at()
            c.circle(px, py, r, (*PLATE, int(170 * self.touch_a * a)), border=1.4, border_color=(255, 255, 255, int(70 * self.touch_a * a)))
            self.icons.draw(c, "pause", px, py, r, kit.alpha(kit.TEXT, self.touch_a * a))
        if not g.hard:
            self._map(c, right, a, dt)

    def _map(self, c, right: float, a: float, dt: float) -> None:
        g, calm = self.game, self.view.calm
        key = {"touch": "Tap", "gamepad": "Y"}.get(g.input.last_device, "Tab")
        here = self.map_a * a
        if here > 0.02:                                 # it comes and goes from above, under the floor's name
            lift = (1.0 - here) * -(MAP + 40)
            with c.clip(right - MAP - 40, MAP_Y - 14, MAP + 80, MAP + 110), c.transform((0.0, lift)):
                self.map.draw(c, right - MAP, MAP_Y, MAP, g.level, g.explored, g.crystals, (g.px, g.py), g.ang, 0.0 if calm else g.time, None if calm else dt)
                self._key(c, right, MAP_Y + MAP + 10, key, "Hide map", 0.8)
        if self.map_a < 0.5:
            self._key(c, right, MAP_Y + 8, key, "Map", (1.0 - 2 * self.map_a) * a)

    def _key(self, c, right: float, y: float, key: str, label: str, a: float) -> None:
        """A small key and what it does, up against the right edge."""
        w = c.measure(label, 17, "semibold")
        kw = c.measure(key, 15, "semibold") + 16
        x = right - w - kw - 28
        c.rect(x, y, right - x, 34, (*PLATE, int(190 * a)), radius=9)                   # its own plate: pale stone may be behind it
        c.text(label, right - 12, y + 17, 17, kit.alpha(kit.TEXT, 0.85 * a), weight="semibold", align="right", anchor="middle")
        c.rect(x + 4, y + 4, kw, 26, (255, 255, 255, int(30 * a)), radius=6, border=1, border_color=(255, 255, 255, int(50 * a)))
        c.text(key, x + 4 + kw / 2, y + 17, 15, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")

    # -- in the middle
    def _notes(self, c) -> None:
        """What has been won: it shows where it was won, and then flies to where it is counted."""
        calm = self.view.calm
        for n in self.notes:
            x, y = n.at
            size, a = 54.0 if n.label else 40.0, min(1.0, n.age / 0.08)
            parked = n.hold == math.inf or (bool(n.label) and n.age < n.hold)
            if parked:
                a = clamp((self.game.state_t - (0.62 if n.home == "score" else 0.76)) / 0.18)
                if self.game.state != "cleared":
                    a = 0.0
            if not calm:
                size *= 1.0 + 0.3 * max(0.0, 1.0 - n.age / 0.16) if not parked else 1.0 + 0.35 * (1.0 - a)
            k = 0.0
            if n.age >= n.hold and not calm:
                k = ((n.age - n.hold) / FLY) ** 1.6
                if k >= 1.0:
                    continue                            # it is counted
                hx, hy = self._home(n.home)
                x, y = x + (hx - x) * k, y + (hy - y) * k - 60 * math.sin(math.pi * k)
                size *= 1.0 - 0.45 * k
            elif not parked and calm:
                a *= clamp((n.hold + 0.7 - n.age) / 0.25)
            if a <= 0.0:
                continue
            w, h = c.measure(n.text, size, "bold") + size, size * 1.35
            c.rect(x - w / 2, y - h / 2, w, h, (*PLATE, int(176 * a)), radius=h / 2)    # pale stone may be behind it
            c.text(n.text, x, y, size, kit.alpha(n.colour, a), weight="bold", align="center", anchor="middle")
            if n.label:
                c.text(n.label, x, y + 60, 23, kit.alpha((226, 236, 255), a * (1.0 - clamp(k * 4))), weight="semibold", align="center", anchor="middle")

    def _plate(self, c, x: float, y: float, w: float, h: float, a: float) -> None:
        c.shadow(x - w / 2, y, w, h, radius=min(24, h / 2), blur=30, color=(0, 0, 0, int(110 * a)))
        c.rect(x - w / 2, y, w, h, (*PLATE, int(205 * a)), radius=min(24, h / 2))

    def _banners(self, c, W: float, H: float) -> None:
        g, calm = self.game, self.view.calm
        cx = W / 2
        if g.state == "cleared" and self.cleared is not None:
            t = g.state_t
            a = max(0.0, min(1.0, (t - 0.5) / 0.2, (1.5 - t) / 0.3))      # once the light is behind it
            if a > 0:
                title, line = self.cleared
                y = H * 0.44 - 26 + (0 if calm else 18 * (1 - ease((t - 0.5) / 0.3)))
                c.text(title, cx, y, 92, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle", shadow=(0, 4, 18, (0, 0, 30, int(150 * a))))
                if line:
                    c.text(line, cx, y + 76, 30, kit.alpha(GOLD, a), weight="semibold", align="center", anchor="middle")
        elif g.banner_t > 0 and g.state == "play":
            t = g.banner_t
            a = max(0.0, min(1.0, t / 0.5, (2.0 - t) / 0.2 + 0.2))
            open_k = 1.0 if calm else ease((2.0 - t) / 0.4 + 0.2)
            head, name = f"FLOOR {g.floor}", self.view.place.name
            w = max(c.measure(name, 58, "bold"), c.measure(g.banner_sub, 24, "semibold") if g.banner_sub else 0.0, 300.0) + 110
            y = 190.0
            self._plate(c, cx, y, w, 176 if g.banner_sub else 138, a)
            hw = c.measure(head, 18, "semibold", tracking=0.18)
            c.text(head, cx, y + 38, 18, kit.alpha(AMBER, a), weight="semibold", align="center", anchor="middle", tracking=0.18)
            for s in (-1, 1):                           # the line opens to both sides
                x0 = cx + s * (hw / 2 + 18)
                c.line(x0, y + 38, x0 + s * ((w - hw) / 2 - 62) * open_k, y + 38, 2, kit.alpha(AMBER, 0.6 * a))
            c.text(name, cx, y + 88, 58, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
            if g.banner_sub:
                c.text(g.banner_sub, cx, y + 142, 24, kit.alpha(kit.DIM, a), weight="semibold", align="center", anchor="middle")

    def _told(self, c, W: float, H: float) -> None:
        """A hint for a new player, with the key it is about."""
        if self.tip is None:
            return
        text, key, age, _name = self.tip
        a = max(0.0, min(1.0, age / 0.25, (TIP_TIME - age) / 0.4)) * (1.0 - self.game.dim)
        if a <= 0.0:
            return
        kw = max(c.measure(key, 19, "semibold") + 22, 36) + 16 if key else 0.0
        w = c.measure(text, 25, "semibold") + kw + 64
        x, y = W / 2 - w / 2, H - 236 + (0 if self.view.calm else 14 * (1 - ease(age / 0.3)))
        c.shadow(x, y, w, 58, radius=29, blur=30, color=(0, 0, 0, int(110 * a)))
        c.rect(x, y, w, 58, (*PLATE, int(215 * a)), radius=29, border=1.3, border_color=kit.alpha(AMBER, 0.45 * a))
        if key:
            c.rect(x + 18, y + 11, kw - 16, 36, (255, 255, 255, int(36 * a)), radius=9, border=1, border_color=(255, 255, 255, int(60 * a)))
            c.text(key, x + 18 + (kw - 16) / 2, y + 29, 19, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
        c.text(text, x + 32 + kw, y + 29, 25, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")

    def _zones(self, c, W: float, H: float) -> None:
        """For mouse and touch: what each part of the screen does, and a button to turn round."""
        g, a = self.game, self.pointer_a
        band = W * EDGE_SHARE
        if g.started:
            r = self.turn_rect()
            c.rect(r.x, r.y, r.w, r.h, (*PLATE, int(170 * a)), radius=r.h / 2, border=1.2, border_color=(255, 255, 255, int(48 * a)))
            self.icons.draw(c, "undo", r.x + 36, r.centery, 25, kit.alpha(kit.TEXT, a))
            c.text("Turn around", r.x + 62, r.centery, 22, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
        for name, x, way in (("left", band / 2, -1), ("right", W - band / 2, 1)):
            on = g.ptr_zone == name
            k = a * (1.0 if on else 0.8 if not g.started else 0.34)
            y = H * 0.56 + (H * 0.4 - 160) * self.start_a      # below the panel until the first step
            c.circle(x, y, 46, (*PLATE, int(150 * k)), border=1.5, border_color=(255, 255, 255, int((190 if on else 60) * k)))
            kit.chevron(c, x, y, 18, way, kit.alpha(kit.TEXT, k), 4.0)
            if self.start_a > 0.02:
                self._plate(c, x, y + 58, 80, 34, a * self.start_a)
                c.text("Turn", x, y + 75, 19, kit.alpha(kit.TEXT, a * self.start_a), weight="semibold", align="center", anchor="middle")

    # -- before the first step
    def _first(self, c, W: float, H: float) -> None:
        """What this is about, how to do it with the device in use, and how to begin. It keeps to the left: the first
        crystal is straight ahead, and the lantern is in your right hand."""
        g, a = self.game, self.start_a
        hints, prompt = control_hints(g.input.last_device, g.hard)
        w = 600.0
        x, y = self._edges()[0] - 12 - (0 if self.view.calm else 40 * (1 - a)), PANEL_Y
        more = 34.0 if g.deepest else 0.0
        h = 440.0 + more + 46 * math.ceil(len(hints) / 2)
        kit.glass(c, x, y, w, h, radius=30, fill=(*PLATE, int(226 * a)), border=kit.alpha(RED if g.hard else AMBER, 0.3 * a), shadow=0.8 * a)
        x, w = x + 42, w - 84
        head = "   ·   ".join(["HARDCORE" if g.hard else "LANTERN MAZE", *(["DAILY CHALLENGE"] if g.daily is not None else [])])
        c.text(head, x, y + 48, 18, kit.alpha(RED if g.hard else AMBER, a), weight="semibold", anchor="middle", tracking=0.18)
        title = "How deep without a map?" if g.hard else "How deep can you go?"
        c.text(title, x, y + 98, kit.fit_text(c, title, w, 52), kit.alpha(kit.TEXT, a), weight="bold", anchor="middle")
        if g.deepest:
            c.text(f"Your deepest so far: floor {g.deepest}", x, y + 144, 22, kit.alpha(kit.DIM, a), weight="semibold", anchor="middle")
        for i, (big, small) in enumerate(zip(BY_HEART[g.hard], ("When it runs dry, the run is over", "Walk into them to fill up", "Its hum climbs as you near it"), strict=True)):
            ix, fy = x + 27, y + 184 + more + 76 * i
            c.circle(ix, fy, 27, (255, 255, 255, int(22 * a)))
            if i == 0:
                lick = 0.0 if self.view.calm else 1.6 * math.sin(self.t * 7.0)
                self.icons.draw(c, "flame", ix, fy, 33 + lick, kit.alpha(AMBER, a))
            elif i == 1:
                q = 20.0
                c.rect(ix - q / 2, fy - q / 2, q, q, kit.alpha(CYAN, a), rotation=math.pi / 4, radius=2.5)
            else:
                ring = 0.0 if self.view.calm else (self.t * 0.8) % 1.0
                c.ring(ix, fy, 13, 3.4, kit.alpha(BLUE, a))
                if ring > 0.0:
                    c.ring(ix, fy, 13 + 13 * ring, 2.0, kit.alpha(BLUE, a * 0.8 * (1 - ring)))
                c.circle(ix, fy, 4, kit.alpha(BLUE, a))
            c.text(big, ix + 46, fy - 13, 25, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
            c.text(small, ix + 46, fy + 17, 20, kit.alpha(kit.DIM, a), anchor="middle")
        ky = y + 390 + more
        c.rect(x, ky, w, 1.5, (255, 255, 255, int(30 * a)))
        for i, (key, label) in enumerate(hints):
            kx, cy = x + (w / 2 + 12) * (i % 2), ky + 42 + 46 * (i // 2)
            kw = max(c.measure(key, 17, "semibold") + 20, 34)
            c.rect(kx, cy - 17, kw, 34, (255, 255, 255, int(30 * a)), radius=8, border=1, border_color=(255, 255, 255, int(46 * a)))
            c.text(key, kx + kw / 2, cy, 17, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
            c.text(label, kx + kw + 12, cy, 20, kit.alpha(kit.DIM, a), anchor="middle")
        self._prompt(c, prompt, W / 2, H - 118, a)

    def _prompt(self, c, text: str, cx: float, y: float, a: float) -> None:
        beat = 1.0 if self.view.calm else 0.8 + 0.2 * math.sin(self.t * 3.2)
        w = c.measure(text, 27, "semibold") + 72
        self._plate(c, cx, y, w, 60, a)
        c.text(text, cx, y + 30, 27, kit.alpha(kit.TEXT, a * beat), weight="semibold", align="center", anchor="middle")

    # -- when the lantern has gone out
    def _look_back(self, c, W: float, H: float) -> None:
        """The map of the last floor, with the way you came and the way there still was to go, and how the run went."""
        g, calm = self.game, self.view.calm
        t = self.end_t
        side, wide = 720.0, 540.0
        x, y = W / 2 - (side + 76 + wide) / 2, H / 2 - side / 2 - 40
        fade = ease(t / 0.4)
        c.glow(x + side / 2, y + side / 2, 620, (120, 84, 50, int(60 * fade)), softness=620)
        self.last.look_back(c, x, y, side, g.level, g.explored, g.crystals, self.route, self.onward or [], 99.0 if calm else t)
        tx = x + side + 76
        k = ease((t - 0.2) / 0.35)
        if k > 0.0:
            slide = 0.0 if calm else 24 * (1 - k)
            deeper = 0 < g.deepest < g.floor
            c.text("YOUR DEEPEST FLOOR YET" if deeper else f"FLOOR {g.floor}   ·   {self.view.place.name.upper()}", tx + slide, y + 46, 18, kit.alpha(GOLD if deeper else AMBER, k),
                   weight="semibold", anchor="middle", tracking=0.16)
            title, tip = self.words
            c.text(title, tx + slide, y + 110, kit.fit_text(c, title, wide, 72), kit.alpha(kit.TEXT, k), weight="bold", anchor="middle")
            for i, line in enumerate(kit.wrap(c, tip, wide, 25, lines=3)):
                c.text(line, tx + slide, y + 176 + 35 * i, 25, kit.alpha(kit.DIM, k), anchor="middle")
        k = ease((t - 0.45) / 0.35)
        if k > 0.0:
            c.rect(tx, y + 292, wide * k, 1.5, (255, 255, 255, int(40 * k)))
            # counted out while the way is walked again
            told = 1.0 if calm else ease((t - 0.5) / 0.8)
            for i, (label, value) in enumerate((("SCORE", f"{round(g.score * told):,}"), ("FLOOR", str(max(1, round(g.floor * told)))), ("CRYSTALS", str(round(g.crystals_got * told))))):
                sx = tx + (0, 250, 380)[i]
                gold = i == 0 and self.beat_best
                self._label(c, "NEW BEST" if gold else label, sx, k, colour=GOLD if gold else kit.DIM, y=y + 344)
                c.text(value, sx, y + 396, 48, kit.alpha(GOLD if gold else kit.TEXT, k), weight="bold")
        # what the lines on the map are, each as it is drawn
        rows = [("way", "The way you came", UNROLL)]
        if self.onward:
            rows.append(("on", "The way on to the portal", UNROLL + WALK))
        if g.crystals and any(g.explored[int(q[1]) * g.level.gw + int(q[0])] for q in g.crystals):
            rows.append(("gem", "Crystals you had seen", UNROLL))
        ry = y + 470
        for what, label, at in rows:
            k = 1.0 if calm else ease((t - at) / 0.3)
            if k <= 0.0:
                continue
            c.rect(tx, ry - 17, 54, 34, (222, 192, 144, int(255 * k)), radius=7)
            if what == "way":
                for i in range(3):
                    c.line(tx + 9 + 14 * i, ry, tx + 17 + 14 * i, ry, 3.6, kit.alpha(ROUTE, k))
            elif what == "on":
                for i in range(4):
                    c.circle(tx + 10 + 11.5 * i, ry, 3.2, kit.alpha(PORTAL_INK, k))
            else:
                c.rect(tx + 21, ry - 6, 12, 12, kit.alpha(PAINT[0], k), rotation=math.pi / 4)
            c.text(label, tx + 72, ry, 21, kit.alpha(kit.TEXT, 0.85 * k), anchor="middle")
            ry += 48
        if t > SKIP_AFTER:
            text = {"touch": "Tap to go on", "mouse": "Click to go on"}.get(g.input.last_device, "Press any button to go on" if g.input.last_device == "gamepad" else "Press any key to go on")
            self._prompt(c, text, W / 2, min(H - 96, y + side + 46), ease((t - SKIP_AFTER) / 0.3))

    def loading(self, gfx, dt: float) -> None:
        """Only when the game is opened in the first moments: the stones of the first floor are still being cut."""
        self.t += dt
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        c.gradient(0, 0, W, H, (24, 18, 18), NIGHT)
        k = 1.0 if self.view.calm else 1.0 + 0.05 * math.sin(self.t * 9.1) + 0.03 * math.sin(self.t * 23.7)
        c.glow(W / 2, H / 2 - 10, 420 * k, (255, 170, 84, 46), softness=420 * k)
        c.text("LANTERN MAZE", W / 2, H / 2 - 74, 22, AMBER, weight="semibold", align="center", anchor="middle", tracking=0.2)
        c.text("Lighting the lantern", W / 2, H / 2 - 16, 64, kit.TEXT, weight="bold", align="center", anchor="middle")
        for i in range(3):
            q = 0.35 + 0.65 * max(0.0, math.sin(self.t * 5 - i * 0.8))
            c.circle(W / 2 + (i - 1) * 34, H / 2 + 74, 7, kit.alpha(AMBER, q))
        c.end()

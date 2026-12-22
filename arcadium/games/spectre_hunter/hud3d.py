"""Spectre Hunter's HUD in the engine window, in the launcher's style and in UI pixels (1080 tall).

Everything here moves:

- **Hearts** break in two when lost and pop back when won; with one left it beats, and the edges of the screen glow.
- **The lantern** fills as motes fly into it (or into their count), and drains gold while you are radiant.
- **The score** counts up; under it the hunter's marker walks the line of checkpoint lanterns, which catch light.
- **Endless** pops at every hundred metres and turns gold past the best.
- **Bosses** get their name on a banner, and a bar that fills as they rise and drains with the damage trailing behind.
- **Hints** show the key for the device in use, the first two times something new comes up.
- **Start and end:** a panel with the stage and the controls; a title for what put the lantern out; and at the gate
  the stage's score added up before the results.

It only reads the game's state. Moments it reacts to arrive through ``event``, from the view; the game's floating
words are placed by the view's ``project``. Where the on-screen buttons are is worked out by ``buttons``, which the
game uses for the pointer too. The stage select is in ``menu3d``.
"""

from __future__ import annotations

import math

from ...shell import kit
from .menu3d import clock, ease, key_row

MARGIN = 48.0
AMBER, GOLD, RED, GREEN = (255, 184, 92), (255, 230, 150), (255, 92, 112), (120, 222, 140)
ICE = (190, 236, 255)
PLATE = (22, 24, 33)
BANNER_TIME, TIP_TIME, FLIGHT = 3.0, 5.0, 0.5
FLYERS = 14                    # motes on their way to the count at once; any more are simply counted
HEART_X, HEART_Y, HEART_STEP = MARGIN + 42.0, 82.0, 52.0
OIL_X, OIL_Y, OIL_W = MARGIN + 122.0, 125.0, 180.0
# on-screen buttons: name -> (centre x from the left edge, or from the right one if negative, y, radius, icon)
BUTTONS = {
    "left": (138, 942, 81, "left"),
    "right": (333, 942, 81, "right"),
    "up": (510, 879, 51, "up"),
    "down": (510, 1002, 51, "down"),
    "jump": (-360, 960, 81, "up"),
    "fire": (-147, 870, 99, "bolt"),
}
LABELS = {"jump": "Jump", "fire": "Fire"}
# hints for a new player: what to say, and the key for it on each device ("" is the keyboard)
TIPS = {
    "shoot": ("Shoot the spectres", {"": "Space", "gamepad": "A", "touch": "Fire", "mouse": "Click"}),
    "climb": ("Climb the ladder", {"": "Up", "gamepad": "Up", "touch": "↑", "mouse": "↑"}),
    "light": ("Touch the lantern: you come back to it if you fall", {}),
    "beam": ("Hold to charge a beam that goes through spectres",
             {"": "Space", "gamepad": "A", "touch": "Fire", "mouse": "Click"}),
    "oil": ("Motes fill your lantern. Full, it makes you radiant", {}),
    "shade": ("Jump over a shade as it charges", {"": "Up", "gamepad": "X", "touch": "Jump", "mouse": "Jump"}),
    "slab": ("Cracked slabs fall away. Keep moving", {}),
}
TIP_TIMES = 2                  # a hint shows this many times in all


def buttons(ui_size) -> dict:
    """Where the on-screen buttons are: name -> (x, y, radius, icon)."""
    return {name: (x if x > 0 else ui_size[0] + x, y, r, icon) for name, (x, y, r, icon) in BUTTONS.items()}


def control_hints(device: str) -> tuple[list, str]:
    """The keys (or moves) to show for the device in use, and the line that invites the start."""
    if device == "gamepad":
        return [("Stick", "Run"), ("X", "Jump"), ("A", "Fire"), ("Hold A", "Beam"), ("Start", "Pause")], "Press any button to start"
    if device == "touch":
        return [("Tap Fire", "Shoot"), ("Hold Fire", "Beam")], "Tap anywhere to start"
    if device == "mouse":
        return [("A D", "Run"), ("W", "Jump"), ("Click", "Fire there"), ("Hold", "Beam"), ("Esc", "Pause")], "Click to start"
    return [("← →", "Run"), ("↑", "Jump"), ("Space", "Fire"), ("Hold Space", "Beam"), ("Esc", "Pause")], "Press any key to start"


def tip_key(tip: str, device: str) -> str:
    """The key a hint is about, for the device in use."""
    keys = TIPS[tip][1]
    return keys.get(device, keys.get("", ""))


def arrow(c, x: float, y: float, size: float, way: str, colour, width: float = 5.0) -> None:
    """An arrowhead pointing left, right, up or down."""
    d = size * 0.28
    if way in ("left", "right"):
        kit.chevron(c, x, y, size, 1 if way == "right" else -1, colour, width)
    else:
        s = d if way == "up" else -d
        c.line(x - size * 0.5, y + s, x, y - s, width, colour)
        c.line(x, y - s, x + size * 0.5, y + s, width, colour)


def arc(c, x: float, y: float, r: float, k: float, width: float, colour) -> None:
    """The first ``k`` (0..1) of a circle, clockwise from the top."""
    n = max(1, round(28 * k))
    pts = [(x + r * math.sin(math.tau * k * j / n), y - r * math.cos(math.tau * k * j / n)) for j in range(n + 1)]
    for a, b in zip(pts, pts[1:], strict=False):
        c.line(*a, *b, width, colour)


class Hud:
    def __init__(self, view, host):
        self.view = view
        self.game = view.game
        self.icons = host.gfx.icons
        self.t = 0.0
        self.fresh()

    def fresh(self) -> None:
        """A new stage or run: nothing left from the last one."""
        g = self.game
        self.hp = None                           # hearts as last seen (None: not yet)
        self.broke, self.mended = {}, {}         # heart -> seconds since it was lost, or won
        self.hurt_t = 9.0
        self.oil = kit.Spring(0.0, 90.0)
        self.score = kit.Spring(0.0, 60.0)
        self.score_pop, self.mote_pop = kit.Spring(0.0, 300.0), kit.Spring(0.0, 300.0)
        self.flying: list = []                   # motes on their way to the count: [x, y, how long, how far it bows]
        self.lit: dict = {}                      # a lantern's place on the line -> seconds since it was lit
        self.near_climb = 0.0
        self.boss_t, self.boss_out = 0.0, 0.0    # seconds since it rose, and since it fell
        self.boss_hp, self.boss_lag = kit.Spring(1.0, 260.0), 1.0
        self.boss_hit = 9.0
        self.banner = None                       # [title, line, colour, how long]
        self.start_a = 1.0
        self.mile, self.mile_t = 0, 9.0          # Endless: hundreds of metres run, and seconds since the last
        self.best_at_start = g.best if g.endless else None
        self.beat_best, self.best_t = False, 9.0
        self.tip = None                          # [which, how long]
        self.tips_done: set = set()              # hints not needed (again) in this run
        self.ripples: list = []                  # [x, y, colour, how long]
        self.pressing = False
        self.down_t = self.end_t = 0.0           # seconds since the fall, and since the end of the run
        self.tally, self.beaten = [], False

    def release(self) -> None:
        """Nothing of its own: the icons belong to the window."""

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, x: float, y: float, **kw) -> None:
        """Something happened at (x, y) in the game's pixels (see SpectreHunter.fx)."""
        g = self.game
        if kind == "mote":
            if len(self.flying) < FLYERS and not g.reduced_motion:
                sx, sy = self.view.project(x, y)
                self.flying.append([sx, sy, 0.0, 60.0 * (1 if len(self.flying) % 2 else -1)])
        elif kind == "hurt" or kind == "fallen":
            self.hurt_t = 0.0
        elif kind in ("ready", "beam"):
            self.tips_done.add("beam")
        elif kind == "radiant":
            self.tips_done.add("oil")
        elif kind == "hit" and kw["who"].kind == "boss":
            self.boss_hit = 0.0
        elif kind == "seal":
            col = g.boss.spec["col"]
            self.banner = [g.boss.spec["name"], "The gate stays shut until it is gone", col, 0.0]
        elif kind == "finale":
            self.banner = ["The gate opens", "Walk into its light", ICE, 0.0]
        elif kind == "won":
            self.tally, self.beaten = list(kw.get("tally", ())), bool(kw.get("beaten"))

    def update(self, dt: float) -> None:
        g, p = self.game, self.game.player
        self.t += dt
        self.start_a += ((0.0 if g.started else 1.0) - self.start_a) * min(1.0, dt * 7)
        self._hearts_changed(dt)
        self.hurt_t += dt
        self.oil.target = min(1.0, g.oil / 100)
        self.oil.update(dt)
        if g.score > self.score.target + 20 and self.score.target > 0:
            self.score_pop.velocity += 2.2
        self.score.target = float(g.score)
        self.score.update(dt)
        self.score_pop.update(dt)
        self.mote_pop.update(dt)
        for m in self.flying:
            m[2] += dt
        landed = [m for m in self.flying if m[2] >= FLIGHT]
        if landed:
            self.flying = [m for m in self.flying if m[2] < FLIGHT]
            self.mote_pop.velocity += 2.4
        for i, ln in enumerate(g.lanterns):
            if ln["lit"] and not g.endless:
                self.lit[i] = self.lit.get(i, -dt) + dt
        near = float(g._near_ladder())
        self.near_climb += (near - self.near_climb) * min(1.0, dt * 9)
        self._boss_changed(dt)
        if self.banner is not None:
            self.banner[3] += dt
            if self.banner[3] > BANNER_TIME:
                self.banner = None
        self.mile_t += dt
        self.best_t += dt
        if g.endless and not g.over:
            mile = int(g.distance) // 100
            if mile > self.mile:
                self.mile, self.mile_t = mile, 0.0
                self.score_pop.velocity += 3.0
            if self.best_at_start and g.score > self.best_at_start and not self.beat_best:
                self.beat_best, self.best_t = True, 0.0
                self.score_pop.velocity += 4.0
        self.down_t = self.down_t + dt if p.dead else 0.0
        self.end_t = self.end_t + dt if g.over else 0.0
        self._teach(dt)
        pressing = g.area_fire or bool(g.btn_held)
        if pressing and not self.pressing:
            if g.area_fire:
                self.ripples.append([*g.area_pos, AMBER, 0.0])
            for name in g.btn_held:
                x, y, _r, _i = buttons(self.view.ui_size)[name]
                self.ripples.append([x, y, kit.TEXT, 0.0])
        self.pressing = pressing
        for r in self.ripples:
            r[3] += dt
        self.ripples = [r for r in self.ripples if r[3] < 0.45]

    def _hearts_changed(self, dt: float) -> None:
        hp = max(0, self.game.player.hp)
        if self.hp is not None:
            for i in range(hp, self.hp):
                self.broke[i] = 0.0
                self.mended.pop(i, None)
            for i in range(self.hp, hp):
                self.mended[i] = 0.0
                self.broke.pop(i, None)
        self.hp = hp
        self.broke = {i: t + dt for i, t in self.broke.items() if t < 0.8}
        self.mended = {i: t + dt for i, t in self.mended.items() if t < 0.6}

    def _boss_changed(self, dt: float) -> None:
        b = self.game.boss
        if b is None or not b.engaged:                       # not met yet, or the hunter fell and it waits again
            self.boss_t = self.boss_out = 0.0
            self.boss_hp.snap(1.0)
            self.boss_lag = 1.0
            return
        self.boss_t += dt
        self.boss_hit += dt
        k = max(0.0, min(1.0, b.hp / b.max_hp))
        self.boss_hp.target = k
        self.boss_hp.update(dt)
        if self.boss_hit > 0.35:                             # the damage trails behind, then catches up
            self.boss_lag += (k - self.boss_lag) * min(1.0, dt * 5)
        self.boss_lag = max(self.boss_lag, k)
        if b.dead or b.dying:
            self.boss_out += dt

    # ------------------------------------------------------------------ hints for a new player
    def _teach(self, dt: float) -> None:
        g = self.game
        if self.tip is not None:
            self.tip[1] += dt
            if self.tip[1] > TIP_TIME or g.over or g.player.dead:
                self.tip = None
            elif self.tip[0] in self.tips_done and self.tip[1] < TIP_TIME - 0.4:
                self.tip[1] = TIP_TIME - 0.4                 # done: it may go
            return
        if not g.started or g.over or g.player.dead or self.banner is not None:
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
                    self.tips_done.discard(tip)              # until it is done, or its time is up
                    self.tip = [tip, 0.0]
                    self.tips_done |= {tip} if tip not in ("beam", "shoot", "climb") else set()
                return

    def _wants(self, tip: str) -> bool:
        g, p = self.game, self.game.player
        near = lambda e, d: abs(e.cx - p.cx) < d                                                # noqa: E731
        if tip == "shoot":
            return not p.shots and any(near(e, 560) for e in g.enemies if e.kind != "boss")
        if tip == "climb":
            return g._near_ladder() and not p.on_ladder
        if tip == "light":
            return any(not ln["lit"] and 0 < ln["x"] - p.cx < 420 for ln in g.lanterns)
        if tip == "beam":
            return g.kills >= 3
        if tip == "oil":
            return g.oil >= 30
        if tip == "shade":
            return any(e.kind == "shade" and e.state == "wind" and near(e, 460) for e in g.enemies)
        return bool(g.crumble)

    # ------------------------------------------------------------------ playing
    def draw(self, gfx, dt: float) -> None:
        g = self.game
        self.update(dt)
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        self._wall(c, H)
        self._words(c)
        self._edges(c, W, H)
        if g.fade > 0.01:
            c.rect(0, 0, W, H, (4, 5, 12, int(255 * min(1.0, g.fade))))
        self._lives(c)
        self._score(c, W)
        self._right(c, W)
        self._boss(c, W, H)
        if g.show_buttons:
            self._buttons(c)
        self._motes(c, W)
        for x, y, colour, age in self.ripples:
            k = age / 0.45
            c.circle(x, y, 16 + 54 * ease(k), (0, 0, 0, 0), border=3.0, border_color=(*colour[:3], int(170 * (1 - k))))
        self._banner(c, W)
        self._tip(c, W)
        self._start(c, W, H)
        self._down(c, W, H)
        self._won(c, W)
        if g.flash.alpha >= 2:
            c.rect(0, 0, W, H, (*g.flash.color, int(g.flash.alpha * 0.8)))
        c.end()

    def _wall(self, c, H: float) -> None:
        """Endless only goes forward: on a screen wider than the classic one, the night closes in up to the edge you
        can't go back past."""
        g = self.game
        if not g.endless:
            return
        x = self.view.project(g.cam.x, 0)[0]
        if x > 2:
            c.gradient(0, 0, x, H, (4, 5, 12, 255), (4, 5, 12, 0), angle=0.0)

    def _words(self, c) -> None:
        """The game's floating words, where they happen."""
        g, v = self.game, self.view
        W = v.ui_size[0]
        for x, y, txt, col, size, life, max_life, _ in g.floaters.items:
            a = int(255 * min(1.0, life / max_life * 2.5))
            x, y = v.project(x, y)
            half = c.measure(txt, size * 1.6, "bold") / 2 + 16
            c.text(txt, min(max(x, half), W - half), max(y, 40), size * 1.6, (*col[:3], a), weight="bold", align="center",
                   anchor="middle", shadow=(0, 3, 10, (0, 0, 0, int(a * 0.6))))

    def beat(self) -> float:
        """The last heart's beat, 0..1: two knocks a second or so (steady under Reduced motion)."""
        if self.game.reduced_motion:
            return 0.5
        u = (self.t * 1.25) % 1.0
        return max(math.exp(-((u - 0.12) / 0.07) ** 2), 0.7 * math.exp(-((u - 0.34) / 0.08) ** 2))

    def _edges(self, c, W: float, H: float) -> None:
        """Red closes in from the edges when you are hurt, and with one heart left for as long as it lasts."""
        g, p = self.game, self.game.player
        k = max(0.0, 1.0 - self.hurt_t / 0.6)
        if p.hp == 1 and not p.dead and not g.over:
            k = max(k, 0.28 + 0.3 * self.beat())
        if k <= 0.01:
            return
        a, d = (*RED, int(120 * k)), 190.0
        none = (*RED, 0)
        c.gradient(0, 0, W, d, a, none)
        c.gradient(0, H - d, W, d, none, a)
        c.gradient(0, 0, d, H, a, none, angle=0.0)
        c.gradient(W - d, 0, d, H, none, a, angle=0.0)

    def _lives(self, c) -> None:
        """Top left: five hearts, and the lantern's oil (or how long you stay radiant)."""
        from .game import MAX_HP, RADIANT_TIME

        g, p = self.game, self.game.player
        x, y = MARGIN, 40.0
        radiant = g.radiant > 0
        kit.glass(c, x, y, 330, 122, border=(*GOLD, 150) if radiant else kit.LINE)
        for i in range(MAX_HP):
            hx, size = HEART_X + i * HEART_STEP, 34.0
            if i >= p.hp:
                self.icons.draw(c, "heart_outline", hx, HEART_Y, size, kit.FAINT)
                if i in self.broke:
                    self._broken(c, hx, HEART_Y, size, min(1.0, self.broke[i] / 0.8))
                continue
            if i in self.mended:                                     # pops back in with a glow
                k = min(1.0, self.mended[i] / 0.6)
                size *= ease(k / 0.4) * (1 + 0.35 * max(0.0, 1 - k) * math.sin(min(1.0, k * 2) * math.pi))
                c.glow(hx, HEART_Y, 44, (*RED, int(150 * (1 - k))))
            elif p.hp == 1:
                size *= 1 + 0.18 * self.beat()
            if size > 1:
                self.icons.draw(c, "heart", hx, HEART_Y, size, RED)
        k = g.radiant / RADIANT_TIME if radiant else max(0.0, self.oil.value)
        colour = GOLD if radiant else AMBER
        c.text("RADIANT" if radiant else "LANTERN", x + 28, y + 90, 15, GOLD if radiant else kit.DIM, weight="semibold",
               tracking=0.12)
        c.rect(OIL_X, OIL_Y - 5, OIL_W, 10, (255, 255, 255, 36), radius=5)
        if k > 0.01:
            full = 0.0 if radiant or k < 0.8 else 0.5 + 0.5 * math.sin(self.t * 9)      # nearly there: it shimmers
            c.glow(OIL_X + OIL_W * k, OIL_Y, 20 + 8 * full, (*colour, int(80 + 80 * full)))
            c.rect(OIL_X, OIL_Y - 5, max(10.0, OIL_W * k), 10, kit.mix(colour, (255, 255, 255), 0.35 * full), radius=5)

    def _broken(self, c, x: float, y: float, size: float, k: float) -> None:
        """A heart lost: it flares white, then falls away in two halves."""
        a = int(255 * (1 - k) ** 1.2)
        colour = kit.mix((255, 255, 255), RED, min(1.0, k / 0.25))
        if self.game.reduced_motion:
            self.icons.draw(c, "heart", x, y, size, (*colour, a))
            return
        part, drop = 3 + 16 * k, 46 * k * k - 10 * k
        for way in (-1, 1):
            cx = x + way * part
            with c.clip(cx - size if way < 0 else cx, y + drop - size, size, size * 2):
                self.icons.draw(c, "heart", cx, y + drop, size, (*colour, a))
        c.glow(x, y, 50, (*RED, int(150 * max(0.0, 1 - k * 2.5))))

    def _motes(self, c, W: float) -> None:
        """Motes flying to where they count: the tally in Story, the lantern in Endless."""
        g = self.game
        tx, ty = (OIL_X + OIL_W * max(0.0, self.oil.value), OIL_Y) if g.endless else (W - MARGIN - 296, 102.0)
        for x, y, age, bow in self.flying:
            k = min(1.0, age / FLIGHT)
            u = k * k * (3 - 2 * k)
            px, py = x + (tx - x) * u, y + (ty - y) * u
            px += bow * math.sin(math.pi * u)
            a = min(1.0, k * 6)
            c.glow(px, py, 24, (*AMBER, int(150 * a)))
            c.circle(px, py, 6 - 2 * u, (*GOLD, int(255 * a)))

    def _score(self, c, W: float) -> None:
        """Top centre: the score, over how far there is to go with the checkpoint lanterns on the way."""
        g = self.game
        c.text(g.info.score_label.upper(), W / 2, 62, 17, kit.DIM, weight="semibold", align="center", tracking=0.14)
        colour = kit.TEXT
        if self.mile_t < 0.7:
            colour = kit.mix(AMBER, kit.TEXT, self.mile_t / 0.7)
        if self.beat_best or (g.over and self.beaten):
            colour = kit.mix(colour, GOLD, 0.7)
        shown = g.score if g.reduced_motion or abs(self.score.value - g.score) < 1 else int(self.score.value)
        c.text(g.info.fmt(shown, g.mode), W / 2, 122, 62 * (1 + 0.06 * max(0.0, self.score_pop.value)), colour,
               weight="bold", align="center", shadow=(0, 6, 18, (0, 0, 0, 150)))
        if g.endless:
            if self.beat_best:
                k = ease(self.best_t / 0.3)
                c.text("NEW BEST", W / 2, 158 - 8 * (1 - k), 18, (*GOLD, int(255 * k)), weight="bold", align="center",
                       tracking=0.16)
            return
        if g.exit_pos:
            self._line(c, W)

    def _line(self, c, W: float) -> None:
        """The stage as a line from the start to the gate: where you are, and the lanterns to light."""
        g = self.game
        shut = g.arena_sealed and not g.boss_done
        a = max(0.0, 1.0 - self.boss_t / 0.4) if shut else min(1.0, self.boss_out / 0.4) if g.boss_done else 1.0
        if a <= 0.01:
            return
        start, end = g.start_x, max(g.exit_pos[0], g.start_x + 1)
        along = lambda px: min(1.0, max(0.0, (px - start) / (end - start)))            # noqa: E731
        x0, tw, u, y = W / 2 - 190, 380.0, along(g.player.cx), 151.0
        c.rect(x0, y - 3, tw, 6, (255, 255, 255, int(46 * a)), radius=3)
        c.rect(x0, y - 3, max(6.0, tw * u), 6, kit.alpha(kit.TEXT, a), radius=3)
        for i, ln in enumerate(g.lanterns):
            x, age = x0 + tw * along(ln["x"]), self.lit.get(i)
            if age is None:
                c.circle(x, y, 6, (120, 128, 156, int(255 * a)))
                continue
            k = min(1.0, age / 0.6)
            c.glow(x, y, 15 + 14 * (1 - k), (*AMBER, int((90 + 60 * (1 - k)) * a)))
            c.circle(x, y, 6 + 3 * math.sin(k * math.pi), (*AMBER, int(255 * a)))
            if k < 1:
                c.circle(x, y, 8 + 34 * ease(k), (0, 0, 0, 0), border=2.5, border_color=(*AMBER, int(200 * (1 - k) * a)))
        gate = ICE if g.exit_open else g.boss.spec["col"] if g.boss else ICE
        c.rect(x0 + tw + 14, y - 8, 16, 16, (*gate, int((235 if g.exit_open else 150) * a)), radius=3, rotation=math.pi / 4)
        c.circle(x0 + tw * u, y, 8, kit.alpha(kit.TEXT, a), border=3, border_color=(20, 22, 34, int(255 * a)))

    def _right(self, c, W: float) -> None:
        """Top right: motes and the clock in Story; in Endless how far you have run, and the best score."""
        g = self.game
        if g.endless:
            best = g.best
            pairs = [("DISTANCE", f"{int(g.distance)} m"), ("BEST", g.info.fmt(best, g.mode) if best else "-")]
        else:
            pairs = [("MOTES", f"{max(0, g.motes_got - len(self.flying))}"), ("TIME", clock(g.stage_time))]
        kit.glass(c, W - MARGIN - 330, 40, 330, 92)
        for i, ((label, value), x) in enumerate(zip(pairs, (W - MARGIN - 302, W - MARGIN - 136), strict=True)):
            c.text(label, x, 74, 15, kit.DIM, weight="semibold", tracking=0.12)
            pop, colour = 0.0, kit.TEXT
            if i == 0 and not g.endless:
                pop = max(0.0, self.mote_pop.value)
            elif i == 0 and self.mile_t < 0.7:
                pop, colour = 1.0 - self.mile_t / 0.7, kit.mix(AMBER, kit.TEXT, self.mile_t / 0.7)
            c.text(value, x, 114, kit.fit_text(c, value, 142, 34) * (1 + 0.14 * min(1.4, pop)), colour, weight="bold")

    def _boss(self, c, W: float, H: float) -> None:
        """Bottom centre: whose arena this is and how much of it is left, marked where the fight changes. The bar fills
        as it rises; what a hit takes stays white a moment."""
        b = self.game.boss
        if b is None or not b.engaged or self.boss_out > 1.4:
            return
        a = ease(self.boss_t / 0.5) * min(1.0, (1.4 - self.boss_out) / 0.5)
        if a <= 0.01:
            return
        bw = min(760.0, W - 1100) if self.game.show_buttons else 760.0       # between the on-screen buttons
        bw = max(420.0, bw)
        x0, y0 = W / 2 - bw / 2, H - 114.0 + 60 * (1 - a)
        if self.boss_hit < 0.18 and not self.game.reduced_motion:
            x0 += 5 * math.sin(self.boss_hit * 90) * (1 - self.boss_hit / 0.18)
        col = b.spec["col"]
        kit.glass(c, x0 - 28, y0 - 24, bw + 56, 100, fill=(*PLATE, int(190 * a)), border=(*col, int(90 * a)), shadow=0.6 * a)
        c.text(b.spec["name"].upper(), x0 + bw / 2, y0 + 12, 22, kit.alpha(kit.TEXT, a), weight="bold", align="center",
               tracking=0.12)
        fill = ease((self.boss_t - 0.3) / 0.8)
        k, lag = max(0.0, self.boss_hp.value) * fill, self.boss_lag * fill
        c.rect(x0, y0 + 34, bw, 14, (255, 255, 255, int(34 * a)), radius=7)
        if lag > k + 0.002:
            c.rect(x0, y0 + 34, max(14.0, bw * lag), 14, (255, 244, 236, int(210 * a)), radius=7)
        if k > 0.002:
            c.rect(x0, y0 + 34, max(14.0, bw * k), 14, kit.alpha(kit.TEXT if b.flash > 0 else col, a), radius=7)
        for j in (0.33, 0.66):
            c.rect(x0 + bw * j - 2, y0 + 32, 4, 18, (20, 20, 30, int(255 * a)), radius=2)

    def _buttons(self, c) -> None:
        """The on-screen controls: the climbing ones come up beside a ladder, and Fire shows the beam charging."""
        g, p = self.game, self.game.player
        for name, (x, y, r, icon) in buttons(self.view.ui_size).items():
            held = name in g.btn_held
            a = 0.45 + 0.55 * self.near_climb if name in ("up", "down") else 1.0
            r2 = r * (0.95 if held else 1.0)
            c.circle(x, y, r2, (28, 31, 44, int((200 if held else 120) * a)), border=1.6,
                     border_color=(255, 255, 255, int((170 if held else 60) * a)))
            colour = kit.alpha(kit.TEXT, a)
            lift = r * 0.14 if name in LABELS else 0.0
            if icon == "bolt":
                self.icons.draw(c, "bolt", x, y - lift, r * 0.85, colour)
            else:
                arrow(c, x, y - lift, r * 0.62, icon, colour)
            if name in LABELS:
                c.text(LABELS[name], x, y + r * 0.56, 19, kit.alpha(kit.DIM, a), weight="semibold", align="center",
                       anchor="middle")
            if name == "fire" and p.charge > 0.02:
                ready = p.charge >= 1.0
                arc(c, x, y, r + 8, min(1.0, p.charge), 6.0, ICE if ready else AMBER)
                if ready:
                    c.glow(x, y, r + 34, (*ICE, 60))

    # ------------------------------------------------------------------ banners and hints
    def _banner_alpha(self) -> float:
        if self.banner is None:
            return 0.0
        age = self.banner[3]
        a = min(1.0, age / 0.25) * min(1.0, (BANNER_TIME - age) / 0.5)
        if self.game.over or self.game.player.dead:                          # it makes way for the end's title
            a *= 1 - ease(max(self.end_t, self.down_t) / 0.25)
        return max(0.0, a)

    def _banner(self, c, W: float) -> None:
        """A boss rising, or the gate opening once it is gone."""
        a = self._banner_alpha()
        if a <= 0.01:
            return
        title, line, colour, age = self.banner
        tw = max(c.measure(title, 58, "bold"), c.measure(line, 22, "semibold"), 300) + 120
        y = 214 - (0 if self.game.reduced_motion else 26 * (1 - ease(age / 0.35)))
        kit.glass(c, W / 2 - tw / 2, y, tw, 150, fill=(*PLATE, int(190 * a)), border=(*colour, int(90 * a)), shadow=0.6 * a)
        c.text(title, W / 2, y + 70, 58, kit.alpha(kit.TEXT, a), weight="bold", align="center")
        k = ease((age - 0.15) / 0.5)
        c.rect(W / 2 - 60 * k, y + 95, 120 * k, 4, (*colour, int(255 * a)), radius=2)
        c.text(line, W / 2, y + 129, 22, kit.alpha(kit.DIM, a), weight="semibold", align="center")

    def _tip(self, c, W: float) -> None:
        """A hint, with the key for it on the device in use; it slides down out of a banner's way."""
        if self.tip is None:
            return
        tip, age = self.tip
        a = min(1.0, age / 0.25) * max(0.0, min(1.0, (TIP_TIME - age) / 0.4))
        text, key = TIPS[tip][0], tip_key(tip, self.game.input.last_device)
        kw = max(c.measure(key, 18, "semibold") + 20, 34) if key else 0.0
        tw = c.measure(text, 23, "semibold") + 56 + (kw + 14 if key else 0)
        x, y = W / 2 - tw / 2, 196 + 170 * self._banner_alpha() - 12 * (1 - ease(age / 0.3))
        c.rect(x, y, tw, 52, (*PLATE, int(215 * a)), radius=26, border=1.2, border_color=(*AMBER, int(110 * a)))
        if key:
            c.rect(x + 14, y + 10, kw, 32, (255, 255, 255, int(36 * a)), radius=8, border=1, border_color=(255, 255, 255, int(60 * a)))
            c.text(key, x + 14 + kw / 2, y + 26, 18, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
            x += kw + 14
        c.text(text, x + 28, y + 26, 23, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")

    # ------------------------------------------------------------------ before and after
    def _start(self, c, W: float, H: float) -> None:
        """Before the first move: the stage, what is there, and the controls for the device in use."""
        g, a = self.game, self.start_a
        if a < 0.02 or g.over:
            return
        hints, prompt = control_hints(g.input.last_device)
        daily = "  ·  DAILY CHALLENGE" if getattr(g, "daily", None) is not None else ""
        if g.endless:
            head, name, line = "ENDLESS" + daily, "Into the night", "Run right as far as you can. There is no way back."
        else:
            head, name, line = f"STAGE {g.stage_idx + 1}" + daily, g.spec["name"], g.spec["blurb"]
        w = max(760.0, c.measure(name, 66, "bold") + 120, c.measure(line, 23) + 120)
        x, y = W / 2 - w / 2, 246.0 - (0 if g.reduced_motion else 24 * (1 - a))
        kit.glass(c, x, y, w, 196 + (62 if hints else 0), fill=(*PLATE, int(178 * a)), border=(255, 255, 255, int(30 * a)), shadow=0.6 * a)
        c.text(head, W / 2, y + 48, 19, (*AMBER, int(255 * a)), weight="semibold", align="center", tracking=0.18)
        c.text(name, W / 2, y + 114, 66, kit.alpha(kit.TEXT, a), weight="bold", align="center")
        c.text(line, W / 2, y + 160, 23, kit.alpha(kit.DIM, a), align="center")
        if a > 0.6:
            key_row(c, hints, W / 2, y + 194)
        breathe = 1.0 if g.reduced_motion else 0.72 + 0.28 * math.sin(self.t * 3.4)
        tw = c.measure(prompt, 28, "bold") + 72
        py = H - 170.0
        c.rect(W / 2 - tw / 2, py - 32, tw, 64, (14, 16, 26, int(205 * a)), radius=32, border=1.4,
               border_color=(255, 255, 255, int(150 * a * breathe)))
        c.text(prompt, W / 2, py, 28, kit.alpha(kit.TEXT, a * breathe), weight="bold", align="center", anchor="middle")

    def _down(self, c, W: float, H: float) -> None:
        """The lantern is out: what did it, how to do better, and what comes next."""
        g = self.game
        k = ease((self.down_t - 0.25) / 0.35)
        if k <= 0 or not g.player.dead:
            return
        title, tip = g.ending()
        y = 330.0
        dark, clear = (4, 5, 12, int(150 * k)), (4, 5, 12, 0)
        c.gradient(0, y - 190, W, 170, clear, dark)
        c.rect(0, y - 20, W, 90, dark)
        c.gradient(0, y + 70, W, 150, dark, clear)
        size = kit.fit_text(c, title, W - 200, 100) * (1.0 if g.reduced_motion else 1.22 - 0.22 * k)
        c.text(title, W / 2, y, size, (*RED, int(255 * k)), weight="bold", align="center", shadow=(0, 8, 30, (0, 0, 0, int(180 * k))))
        k = ease((self.down_t - 0.45) / 0.3)
        c.text(tip, W / 2, y + 54, 26, kit.alpha(kit.TEXT, k), align="center", shadow=(0, 3, 12, (0, 0, 0, int(170 * k))))
        if g.endless:
            line = f"{int(g.distance)} m  ·  {g.motes_got} motes" + ("  ·  New best" if self.beat_best else "")
        else:
            line = "Back to the last lantern" if any(ln["lit"] for ln in g.lanterns) else "Back to the start"
        c.text(line, W / 2, y + 104, 24, (*(GOLD if self.beat_best else AMBER), int(255 * k)), weight="semibold", align="center",
               shadow=(0, 3, 12, (0, 0, 0, int(170 * k))))

    def _won(self, c, W: float) -> None:
        """Through the gate: the stage's score, added up line by line."""
        g = self.game
        if not self.tally or not g.over or g.player.dead:
            return
        k = ease((self.end_t - 0.35) / 0.4)
        if k <= 0:
            return
        n = len(self.tally)
        cell = max(136.0, *(c.measure(name, 20) + 40 for name, _p in self.tally))
        w, y = max(720.0, n * cell + 80), 214.0 - (0 if g.reduced_motion else 30 * (1 - k))
        kit.glass(c, W / 2 - w / 2, y, w, 278, fill=(*PLATE, int(200 * k)), border=(*AMBER, int(80 * k)), shadow=0.7 * k)
        c.text(g.spec["name"].upper(), W / 2, y + 48, 18, (*AMBER, int(255 * k)), weight="semibold", align="center", tracking=0.18)
        title = g.win_title()
        c.text(title, W / 2, y + 112, 62, kit.alpha(kit.TEXT, k), weight="bold", align="center")
        x0, total = W / 2 - n * cell / 2, 0
        for i, (name, points) in enumerate(self.tally):
            u = 1.0 if g.reduced_motion else ease((self.end_t - 0.8 - 0.22 * i) / 0.3)
            total += round(points * u)
            cx = x0 + cell * (i + 0.5)
            c.text(f"+{round(points * u):,}", cx, y + 164 + 14 * (1 - u), 30, kit.alpha(kit.TEXT, k * u), weight="bold", align="center")
            c.text(name, cx, y + 192 + 14 * (1 - u), 20, kit.alpha(kit.DIM, k * u), align="center")
        c.rect(W / 2 - w / 2 + 40, y + 212, w - 80, 1.5, (255, 255, 255, int(40 * k)))
        line, colour = f"{total:,} points", kit.TEXT
        if self.beaten and self.end_t > 0.8 + 0.22 * n:
            line, colour = line + "  ·  Your best yet", GOLD
        c.text(line, W / 2, y + 251, 28, kit.alpha(colour, k), weight="bold", align="center")


__all__ = ["Hud", "arrow", "buttons", "control_hints", "tip_key", "BUTTONS", "TIPS"]

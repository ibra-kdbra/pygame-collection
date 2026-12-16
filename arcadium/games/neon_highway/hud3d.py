"""Neon Highway's HUD in the engine window, in the launcher's style and in UI pixels (1080 tall).

Everything here moves: bars fill smoothly, the clock pops when time arrives and
shakes when it is taken, the chain pill bounces as it grows and drains as it
runs out, banners slide in, and notes stack beside the score. The HUD only
reads the game's state; moments it should react to arrive through ``event``
and ``note``.
"""

from __future__ import annotations

import math

import numpy as np

from ...gfx.particles import COLOR, END, KIND, LIFE, MAX, SIZE, VX, VY, X, Y
from ...shell import kit
from .render import PLAYER_Z
from .world3d import AMBER, CYAN, PINK, look_for

RED = (255, 80, 90)
MARGIN = 48.0
CARD_W = 420.0


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


class Hud:
    def __init__(self, view):
        self.view = view
        self.game = view.game
        self.t = 0.0
        self.bar = 0.0                          # the checkpoint bar's fill, following the car
        self.flash_seg = (-1, 0.0)              # (segment, seconds since it filled)
        self.clock_pop = kit.Spring(0.0, 300.0)
        self.clock_tint = (kit.TEXT, 0.0)       # (colour, seconds left)
        self.shake = 0.0
        self.chips: list = []                   # [text, colour, age]: time arriving at (or leaving) the clock
        self.notes: list = []                   # [text, colour, age]: the feed beside the score
        self.chain_pop = kit.Spring(0.0, 380.0)
        self.combo = 0
        self.points = 0.0
        self.broken: dict = {}                  # heart index -> seconds since it broke
        self.speed = 0.0
        self.banner_key = None
        self.banner_age = 0.0
        self.hint_a = 0.0
        self.hint = None
        self.start_a = 1.0
        self.end_age = 0.0
        self.tick = None
        self._maps: dict = {}

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g = self.game
        if kind == "checkpoint":
            bonus = kw.get("bonus", 0.0)
            if bonus:
                self.chips.append([f"+{bonus:.0f} s", CYAN, 0.0])
                self.clock_tint = (CYAN, 0.6)
                self.clock_pop.velocity += 3.5
            self.flash_seg = (g.gate_i - 1, 0.0)
        elif kind == "crash":
            cost = kw.get("cost", 0.0)
            if cost:
                self.chips.append([f"−{cost:.0f} s", RED, 0.0])
                self.clock_tint = (RED, 0.6)
                self.shake = 0.45
            if g.endless:
                self.broken[g.hits - 1] = 0.0
        elif kind == "pass" and kw.get("close"):
            self.chain_pop.velocity += 4.0
        elif kind == "stage":
            self.bar = 0.0

    def note(self, kind: str, text: str, color) -> None:
        """A short message for the feed beside the score (close passes, auto-throttle)."""
        if kind == "crash":
            return                              # the clock (or a heart) already shows it
        self.notes.append([text, color, 0.0])
        self.notes = self.notes[-3:]

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        self.clock_pop.update(dt)
        self.chain_pop.update(dt)
        self.shake = max(0.0, self.shake - dt)
        col, left = self.clock_tint
        self.clock_tint = (col, max(0.0, left - dt))
        for item in self.chips + self.notes:
            item[2] += dt
        self.chips = [c for c in self.chips if c[2] < 1.2]
        self.notes = [n for n in self.notes if n[2] < 1.8]
        for k in list(self.broken):
            self.broken[k] += dt
        self.flash_seg = (self.flash_seg[0], self.flash_seg[1] + dt)
        self.points += (g.points - self.points) * min(1.0, dt * 10)
        if abs(g.points - self.points) < 0.5:
            self.points = g.points
        self.speed += (g.speed / 12000.0 - self.speed) * min(1.0, dt * 12)
        if g.pass_combo > self.combo:
            self.chain_pop.velocity += 3.0
        self.combo = g.pass_combo
        key = g.banner[:2] if g.banner else None
        if key != self.banner_key:
            self.banner_key, self.banner_age = key, 0.0
        else:
            self.banner_age += dt
        hint = g.bend_hint()
        if hint is not None:
            self.hint = hint
        self.hint_a += ((1.0 if hint is not None else 0.0) - self.hint_a) * min(1.0, dt * 10)
        self.start_a += ((0.0 if g.started else 1.0) - self.start_a) * min(1.0, dt * 8)
        self.end_age = self.end_age + dt if g.state != "drive" else 0.0
        if not g.endless and g.started and g.state == "drive" and g.time_left < 10:
            n = math.ceil(g.time_left)
            if self.tick is not None and n != self.tick:
                self.clock_pop.velocity += 2.2
            self.tick = n
        else:
            self.tick = None

    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g = self.game
        c = gfx.begin_ui()
        W, H = gfx.ui_size
        pulse = 0.5 + 0.5 * math.sin(self.t * 10)
        self._effects(c)
        self._stage_card(c)
        self._track_map(c)
        self._clock(c, gfx, W, pulse)
        self._right(c, W)
        self._speed(c, W, H)
        self._banners(c, W, H, pulse)
        self._start(c, g, W, H)
        self._end(c, W, H)
        self._pointer(c, gfx, W, H)
        if g.flash.alpha >= 2:
            c.rect(0, 0, W, H, (*g.flash.color, int(g.flash.alpha * 0.8)))
        c.end()

    # ------------------------------------------------------------------ pieces
    def _effects(self, c) -> None:
        """Whatever 2D effects the game still makes (none, normally: they live in the 3D world)."""
        g, to_ui = self.game, self.view.to_ui
        for p in g.particles.items:
            k = p[LIFE] / p[MAX]
            size = (p[END] + (p[SIZE] - p[END]) * k) * 1.5
            if size < 0.8:
                continue
            x, y = to_ui(p[X], p[Y])
            col = p[COLOR]
            if p[KIND] == "spark":
                ln = math.hypot(p[VX], p[VY]) or 1.0
                tail = (min(1.0, ln / 300) * 14 * k + 2) * 1.5
                c.line(x, y, x - p[VX] / ln * tail, y - p[VY] / ln * tail, max(1.5, size), (*col[:3], int(255 * k)))
            else:
                c.circle(x, y, size, (*col[:3], int(255 * min(1.0, k * 1.6))))
        for x, y, txt, col, size, life, max_life, _ in g.floaters.items:
            k = life / max_life
            ux, uy = to_ui(x, y)
            a = int(255 * min(1.0, k * 2.5))
            c.text(txt, ux, uy, size * 1.6, (*col[:3], a), weight="bold", align="center", anchor="middle",
                   shadow=(0, 3, 10, (0, 0, 0, int(a * 0.5))))

    def _stage_card(self, c) -> None:
        """Stage number and name, and a bar per section that fills as the car nears each checkpoint."""
        g = self.game
        gates, lens = g.track.gates, g.track.section_len
        n = len(gates)
        x, y, w, h = MARGIN, 40.0, CARD_W, 124.0
        kit.glass(c, x, y, w, h)
        c.text(f"STAGE {g.stage}", x + 28, y + 40, 19, PINK, weight="semibold", tracking=0.12)
        c.text(f"CHECKPOINT {min(g.gate_i + 1, n)} / {n}", x + w - 28, y + 40, 16, kit.DIM, weight="semibold",
               align="right", tracking=0.08)
        c.text(look_for(g.stage).name, x + 28, y + 80, 30, kit.TEXT, weight="bold")
        prev_g = gates[g.gate_i - 1] if 0 < g.gate_i <= n else 0
        nxt_g = gates[min(g.gate_i, n - 1)] if g.gate_i < n else g.track.n
        f = max(0.0, min(1.0, ((g.pos + PLAYER_Z) / 200 - prev_g) / max(1, nxt_g - prev_g)))
        self.bar += (f - self.bar) * 0.25 if f >= self.bar else f - self.bar
        gap, bx, bw = 8.0, x + 28, w - 56
        total = float(sum(lens)) or 1.0
        for i, ln in enumerate(lens):
            sw = (bw - gap * (n - 1)) * ln / total
            c.rect(bx, y + 98, sw, 8, (255, 255, 255, 34), radius=4)
            fill = 1.0 if i < g.gate_i else (self.bar if i == g.gate_i else 0.0)
            if fill > 0.01:
                col = PINK
                seg, age = self.flash_seg
                if i == seg and age < 0.7:                        # the section just completed flashes white
                    col = kit.mix(kit.TEXT, PINK, age / 0.7)
                c.rect(bx, y + 98, sw * fill, 8, col, radius=4)
            bx += sw + gap

    def _map_points(self):
        """The stage's outline fitted into the map panel (made once per stage)."""
        st = self.view.stage
        got = self._maps.get(id(st))
        if got is None:
            path = st.path
            step = max(1, path.n // 64)                   # 64 strokes draw the shape well enough
            pts = path.pos[: path.n + 1: step][:, [0, 2]]
            lo, hi = pts.min(axis=0), pts.max(axis=0)
            got = (pts, lo, hi, step)
            self._maps = {id(st): got}
        return got

    def _track_map(self, c) -> None:
        """The whole stage drawn small: the road so far in pink, checkpoints, and the car."""
        g = self.game
        st = self.view.stage
        pts, lo, hi, step = self._map_points()
        x, y, w, h = MARGIN, 180.0, 240.0, 160.0
        kit.glass(c, x, y, w, h, radius=18)
        pad = 18.0
        span = np.maximum(hi - lo, 1e-6)
        k = min((w - pad * 2) / span[0], (h - pad * 2) / span[1])
        ox = x + (w - span[0] * k) / 2
        oy = y + (h - span[1] * k) / 2
        sx = ox + (pts[:, 0] - lo[0]) * k
        sy = oy + (pts[:, 1] - lo[1]) * k
        front = (g.pos + PLAYER_Z) / 200
        here = int(max(0.0, min(st.path.n, front)) // step)
        for i in range(len(sx) - 1):
            done = i < here
            c.line(sx[i], sy[i], sx[i + 1], sy[i + 1], 4.0 if done else 3.0,
                   PINK if done else (255, 255, 255, 46))
        gates = g.track.gates
        for j, gate in enumerate(gates):
            i = min(len(sx) - 1, gate // step)
            final = j == len(gates) - 1
            col = AMBER if final else CYAN
            passed = j < g.gate_i
            c.circle(sx[i], sy[i], 5.5, col if passed else (*col, 90), border=1.5, border_color=col)
        i = min(len(sx) - 1, here)
        glow = 0.6 + 0.4 * math.sin(self.t * 6)
        c.glow(sx[i], sy[i], 16, (*PINK, int(160 * glow)))
        c.circle(sx[i], sy[i], 5.0, kit.TEXT)

    def _clock(self, c, gfx, W: float, pulse: float) -> None:
        g = self.game
        pop = self.clock_pop.value
        col, left = self.clock_tint
        if g.endless:
            c.text("SCORE", W / 2, 66, 19, kit.DIM, weight="semibold", align="center", tracking=0.14)
            c.text(f"{int(self.points):,}", W / 2, 140, 72 * (1 + 0.6 * self.chain_pop.value * 0.1), kit.TEXT,
                   weight="bold", align="center", shadow=(0, 6, 18, (0, 0, 0, 140)))
            for i in range(3):
                hx = W / 2 - 44 + i * 44
                alive = i >= g.hits
                age = self.broken.get(i)
                if age is not None and age < 0.5:                 # a heart bursts as it is lost
                    s = 30 * (1 + age * 1.6)
                    gfx.icons.draw(c, "heart", hx, 180, s, (*PINK, int(255 * (1 - age / 0.5))))
                gfx.icons.draw(c, "heart" if alive else "heart_outline", hx, 180, 30, PINK if alive else kit.FAINT)
            return
        low = g.time_left < 10 and g.started and g.state == "drive"
        base = kit.mix(kit.TEXT, RED, pulse) if low else kit.TEXT
        if left > 0:
            base = kit.mix(base, col, left / 0.6)
        value = f"{g.time_left:.1f}" if g.time_left < 10 else f"{int(math.ceil(g.time_left))}"
        dx = math.sin(self.t * 70) * 10 * (self.shake / 0.45) if self.shake > 0 else 0.0
        c.text("TIME", W / 2, 66, 19, kit.DIM, weight="semibold", align="center", tracking=0.14)
        c.text(value, W / 2 + dx, 146, 84 * (1 + 0.12 * pop), base, weight="bold", align="center",
               shadow=(0, 6, 18, (0, 0, 0, 140)))
        for i, (text, ccol, age) in enumerate(self.chips):
            a = min(1.0, age / 0.15) * (1 - _ease((age - 0.7) / 0.5))
            yy = 200 + 46 * (len(self.chips) - 1 - i) - 30 * _ease(age / 1.2)      # the newest nearest the clock
            tw = c.measure(text, 24, "bold") + 36
            c.rect(W / 2 - tw / 2, yy - 20, tw, 40, (*ccol, int(60 * a)), radius=20, border=1.2,
                   border_color=(*ccol, int(200 * a)))
            c.text(text, W / 2, yy, 24, (*ccol, int(255 * a)), weight="bold", align="center", anchor="middle")

    def _right(self, c, W: float) -> None:
        """Distance and best, the chain pill (draining as its time runs out) and the notes feed."""
        g = self.game
        right = W - MARGIN
        c.text("DISTANCE", right, 66, 19, kit.DIM, weight="semibold", align="right", tracking=0.14)
        c.text(f"{g.km:.1f} km", right, 118, 46, kit.TEXT, weight="bold", align="right",
               shadow=(0, 4, 12, (0, 0, 0, 140)))
        best = g.best
        if best is not None:
            c.text(f"Best  {g.info.fmt(best, g.mode)}", right, 150, 18, kit.DIM, align="right")
        y = 170.0
        combo = g.pass_combo
        if combo >= (1 if g.endless else 2) and g.state == "drive":
            label = f"×{combo} CHAIN"
            if g.endless:
                label += f"   score ×{1.0 + 0.25 * min(combo, 8):.2f}"
            s = 1.0 + 0.18 * max(0.0, self.chain_pop.value)
            tw = c.measure(label, 22 * s, "bold")
            pw, ph = tw + 44 * s, 44 * s
            px = right - pw
            c.rect(px, y, pw, ph, (*PINK, 230), radius=ph / 2)
            left = max(0.0, min(1.0, g.combo_t / 3.5))
            c.rect(px + ph / 2, y + ph - 7, (pw - ph) * left, 3, (255, 255, 255, 190), radius=1.5)
            c.text(label, px + pw / 2, y + ph / 2 - 2, 22 * s, (20, 8, 20), weight="bold", align="center",
                   anchor="middle")
            y += ph + 14
        for text, col, age in reversed(self.notes):
            a = min(1.0, age / 0.15) * (1 - _ease((age - 1.3) / 0.5))
            slide = 40 * (1 - _ease(age / 0.25))
            tw = c.measure(text, 20, "semibold") + 32
            c.rect(right - tw + slide, y, tw, 36, (22, 24, 33, int(190 * a)), radius=18)
            c.text(text, right - 16 + slide, y + 18, 20, (*col[:3], int(255 * a)), weight="semibold", align="right",
                   anchor="middle")
            y += 44

    def _speed(self, c, W: float, H: float) -> None:
        g = self.game
        sp = max(0.0, self.speed)
        cx, cy, rad = W - MARGIN - 162, H - 170, 124
        lit = sp * 36
        flare = 0.5 + 0.5 * math.sin(self.t * 12) if sp > 0.95 else 0.0
        for i in range(36):
            ang = math.radians(150 + i * 240 / 35)
            x0, y0 = cx + math.cos(ang) * rad, cy + math.sin(ang) * rad
            x1, y1 = cx + math.cos(ang) * (rad - 18), cy + math.sin(ang) * (rad - 18)
            on = max(0.0, min(1.0, lit - i))
            hot = i > 28
            col = (255, 60, 170) if hot else (140, 230, 255)
            if on <= 0:
                c.line(x0, y0, x1, y1, 5, (255, 255, 255, 46))
            else:
                k = on * (1.0 + (0.6 * flare if hot else 0.0))
                c.line(x0, y0, x1, y1, 5, (*col, int(min(255, 70 + 185 * k))))
        if g.bend and g.state == "drive":
            ang = math.radians(150 + g.bend[1] * 240)
            c.line(cx + math.cos(ang) * (rad + 8), cy + math.sin(ang) * (rad + 8), cx + math.cos(ang) * (rad - 26),
                   cy + math.sin(ang) * (rad - 26), 5, AMBER)
        c.text(f"{int(round(sp * 310))}", cx, cy + 18, 72, kit.TEXT, weight="bold", align="center")
        c.text("KM/H", cx, cy + 56, 19, kit.DIM, weight="semibold", align="center", tracking=0.12)
        if g.auto:
            kit.chip(c, cx - 52, cy + 84, "AUTO", CYAN, size=17)

    def _banners(self, c, W: float, H: float, pulse: float) -> None:
        g = self.game
        if g.banner:
            title, sub, col, left_t = g.banner
            a = min(1.0, self.banner_age / 0.25) * max(0.0, min(1.0, left_t / 0.4))
            drop = -30 * (1 - _ease(self.banner_age / 0.35))
            stage = title.startswith("Stage ") and title[6:].isdigit()
            if stage:                                              # a new stage: its name, large
                tw = max(c.measure(str(sub), 60, "bold"), 260) + 120
                kit.glass(c, W / 2 - tw / 2, 240 + drop, tw, 150, fill=(22, 24, 33, int(168 * a)),
                          border=(255, 255, 255, int(30 * a)), shadow=0.6 * a)
                c.text(title.upper(), W / 2, 288 + drop, 20, (*PINK, int(255 * a)), weight="semibold", align="center",
                       tracking=0.16)
                c.text(str(sub), W / 2, 352 + drop, 60, (*kit.TEXT, int(255 * a)), weight="bold", align="center")
                c.rect(W / 2 - 40, 370 + drop, 80, 4, (*PINK, int(255 * a)), radius=2)
            else:
                tw = max(c.measure(title, 54, "bold"), c.measure(str(sub), 24, "semibold")) + 96
                kit.glass(c, W / 2 - tw / 2, 252 + drop, tw, 124, fill=(22, 24, 33, int(168 * a)),
                          border=(255, 255, 255, int(30 * a)), shadow=0.6 * a)
                c.text(title, W / 2, 314 + drop, 54, (*kit.TEXT, int(255 * a)), weight="bold", align="center")
                c.text(str(sub), W / 2, 352 + drop, 24, (*col[:3], int(255 * a)), weight="semibold", align="center")
        if self.hint is not None and self.hint_a > 0.02:
            d, text, too_fast, _teach = self.hint
            a = self.hint_a
            col = AMBER if too_fast else kit.DIM
            tw = c.measure(text, 24, "bold") + 120
            y = (408 if not g.banner else 452) - 12 * (1 - a)
            kit.glass(c, W / 2 - tw / 2, y, tw, 56, radius=28, fill=(22, 24, 33, int(168 * a)),
                      border=(255, 255, 255, int(30 * a)), shadow=0.6 * a)
            c.text(text, W / 2 - d * 22, y + 28, 24, (*(kit.TEXT if too_fast else kit.DIM), int(255 * a)),
                   weight="bold", align="center", anchor="middle")
            ca = (150 + 105 * pulse if too_fast else 170) * a
            gx = W / 2 + d * (tw / 2 - 40)
            for k in range(3):
                kit.chevron(c, gx + (k - 1) * 13, y + 28, 22, d, (*col[:3], int(ca)), 3.6)
            if too_fast:                                           # and an arrow at the screen's edge
                ex = W - 110 if d > 0 else 110
                for k in range(3):
                    kit.chevron(c, ex + d * (k - 1) * 26, H / 2, 64, d,
                                (*AMBER, int((120 + 100 * pulse) * (0.5 + k * 0.25) * a)), 7.0)
        if g.offroad:
            self.pill(c, "Off road", W / 2, H - 170, AMBER, 0.66 + 0.34 * pulse)

    def _start(self, c, g, W: float, H: float) -> None:
        """Before the first press: where you are, what to do and how."""
        a = self.start_a
        if a < 0.02:
            return
        pointer = g.input.last_device in ("mouse", "touch")
        w, h = 680.0, 214.0
        x, y = W / 2 - w / 2, 300.0 - 20 * (1 - a)
        kit.glass(c, x, y, w, h, fill=(22, 24, 33, int(178 * a)), border=(255, 255, 255, int(30 * a)), shadow=0.6 * a)
        mode = "ENDLESS" if g.endless else "ARCADE"
        if g.daily is not None:
            mode += "  ·  DAILY CHALLENGE"
        c.text(mode, W / 2, y + 46, 18, (*PINK, int(255 * a)), weight="semibold", align="center", tracking=0.16)
        c.text(f"Stage {g.stage}  ·  {look_for(g.stage).name}", W / 2, y + 96, 40, (*kit.TEXT, int(255 * a)),
               weight="bold", align="center")
        goal = ("Three crashes end the run. Close passes multiply your score." if g.endless
                else "Reach each checkpoint before the clock runs out.")
        c.text(goal, W / 2, y + 134, 21, (*kit.DIM, int(255 * a)), align="center")
        hints = [("Mouse", "Steer"), ("Top of screen", "Brake")] if pointer else \
            [("← →", "Steer"), ("↓", "Brake"), ("C", "Auto-throttle")]
        widths = [max(c.measure(k, 16, "semibold") + 18, 30) + 36 + c.measure(label, 18) for k, label in hints]
        kx = W / 2 - sum(widths) / 2
        if a > 0.6:
            for (k, label), kw in zip(hints, widths, strict=True):
                kit.keycap(c, kx, y + 160, k, label)
                kx += kw
        breathe = 0.72 + 0.28 * (0.5 + 0.5 * math.sin(self.t * 3.2))
        self.pill(c, "Hold to drive" if pointer else "Hold Up or W to drive", W / 2, y + h + 50, kit.TEXT,
                  breathe * a, 26)

    def _end(self, c, W: float, H: float) -> None:
        g = self.game
        if g.state not in ("timeup", "crashed"):
            return
        age = self.end_age
        k = _ease(age / 0.35)
        text = "Time up" if g.state == "timeup" else "Wrecked"
        sub = "The clock beat you." if g.state == "timeup" else "Three crashes ended the run."
        size = 104 * (1.25 - 0.25 * k)
        c.text(text, W / 2, H / 2 - 30, size, (*RED, int(255 * k)), weight="bold", align="center",
               shadow=(0, 8, 30, (0, 0, 0, int(170 * k))))
        c.text(sub, W / 2, H / 2 + 24, 26, (*kit.DIM, int(255 * _ease((age - 0.2) / 0.3))), align="center")

    def _pointer(self, c, gfx, W: float, H: float) -> None:
        g = self.game
        if g.input.last_device not in ("mouse", "touch") or g.state != "drive" or not g.started:
            return
        if g.ptr_mode == "brake":
            self.pill(c, "Braking", W / 2, H * 0.24 + 40, kit.TEXT, 0.9, 20)
        if g._ptr_active:
            x = max(40.0, min(W - 40.0, g.ptr_x))
            c.line(x, H - 225, x, H - 30, 3, (255, 255, 255, 120))
            gfx.icons.draw(c, "back", W / 2 - 330, H - 105, 32, (*kit.TEXT, 130))
            gfx.icons.draw(c, "forward", W / 2 + 330, H - 105, 32, (*kit.TEXT, 130))

    @staticmethod
    def pill(c, text, x, y, color, a=1.0, size=24) -> None:
        tw = c.measure(text, size, "bold") + 56
        c.rect(x - tw / 2, y - 26, tw, 52, (22, 24, 33, int(200 * a)), radius=26, border=1.2,
               border_color=(*color[:3], int(160 * a)))
        c.text(text, x, y, size, (*color[:3], int(255 * a)), weight="bold", align="center", anchor="middle")

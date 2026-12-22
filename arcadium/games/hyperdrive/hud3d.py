"""Hyperdrive's HUD in the engine window, in the launcher's style and in UI pixels (1080 tall).

Everything here moves: the score counts up as points arrive in chips beneath it,
the near-miss count pops, the chain pill bounces as it grows and drains as it
runs out, the sector bar fills and flashes when the sector is done, banners slide
in, and the start panel fades as the run launches. The HUD only reads the game's
state; moments it should react to arrive through ``event`` and ``note``.
"""

from __future__ import annotations

import math

from ...shell import kit
from .art3d import sector_for

MARGIN = 48.0
CARD_W = 420.0
RED = (255, 80, 90)
GOLD = (255, 206, 92)
KNIFE_EDGE = 5                          # the chain that earns the trophy of that name


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def _rgb(c) -> tuple:
    return tuple(int(v) for v in c[:3])


def chain_label(n: int) -> str:
    return f"×{n} KNIFE EDGE" if n >= KNIFE_EDGE else f"×{n} NEAR MISS"


def control_hints(device: str) -> tuple[list, str]:
    """The keys (or moves) to show for the device in use, and the line that invites the launch."""
    if device == "gamepad":
        return [("Left stick", "Steer"), ("Start", "Pause")], "Steer to launch"
    if device == "touch":
        return [("Hold left or right", "Steer")], "Touch to launch"
    if device == "mouse":
        return [("Mouse", "Steer"), ("Esc", "Pause")], "Move the mouse to launch"
    return [("← →", "Steer"), ("A D", "Steer"), ("Esc", "Pause")], "Steer to launch"


class Hud:
    def __init__(self, view):
        self.view = view
        self.game = view.game
        self.t = 0.0
        self.bonus = 0.0                        # bonus points as shown: they count up as they arrive
        self.score_pop = kit.Spring(0.0, 300.0)
        self.near_pop = kit.Spring(0.0, 360.0)
        self.chain_pop = kit.Spring(0.0, 380.0)
        self.chips: list = []                   # [text, colour, age]: points arriving at the score
        self.notes: list = []                   # [text, colour, age]: the feed under the chain
        self.bar = 0.0                          # the sector bar's fill
        self.bar_flash = 9.0                    # seconds since a sector's bar filled
        self.banner_age = 9.0
        self.speed = 0.0
        self.start_a = 1.0
        self.end_age = 0.0
        self.best_at_start = self.game.best
        self.beat_best = False

    @property
    def score(self) -> int:
        """The score as shown: distance exactly, bonuses counting up as they arrive."""
        return self.game.score - round(self.game.bonus - self.bonus)

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g = self.game
        if kind == "near":
            self.chips.append([f"+{kw.get('gain', 0)}", _rgb(kw.get("colour", GOLD)), 0.0])
            self.near_pop.velocity += 4.0
            self.score_pop.velocity += 1.5
            if g.near_chain >= 2:
                self.chain_pop.velocity += 4.0
            if g.near_chain == KNIFE_EDGE:
                self.note("Knife edge", GOLD)
        elif kind == "orb":
            self.chips.append([f"+{kw.get('gain', 0)}", _rgb(g.pal["orb"]), 0.0])
            self.score_pop.velocity += 1.0
            if kw.get("boost"):
                self.note("Boost", _rgb(g.pal["orb"]))
        elif kind == "sector":
            self.chips.append([f"+{kw.get('bonus', 0)}", kit.TEXT, 0.0])
            self.score_pop.velocity += 3.0
            self.bar_flash = 0.0
            self.banner_age = 0.0
        elif kind == "crash":
            self.end_age = 0.0
        self.chips = self.chips[-3:]

    def note(self, text: str, color) -> None:
        """A short message for the feed under the near misses."""
        self.notes.append([text, _rgb(color), 0.0])
        self.notes = self.notes[-3:]

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        from .game import SECTOR_TIME

        g = self.game
        self.t += dt
        for spring in (self.score_pop, self.near_pop, self.chain_pop):
            spring.update(dt)
        for item in self.chips + self.notes:
            item[2] += dt
        self.chips = [c for c in self.chips if c[2] < 1.1]
        self.notes = [n for n in self.notes if n[2] < 1.8]
        self.bonus += (g.bonus - self.bonus) * min(1.0, dt * 10)
        if abs(g.bonus - self.bonus) < 0.5:
            self.bonus = float(g.bonus)
        self.bar_flash += dt
        self.banner_age += dt
        prog = max(0.0, min(1.0, (g.run_time - SECTOR_TIME * g.sector) / SECTOR_TIME)) if g.started else 0.0
        if self.bar_flash < 0.6:
            self.bar = 1.0                      # the finished sector's bar stays full while it flashes
        elif prog < self.bar - 0.5:
            self.bar = prog                     # then starts again for the new one
        else:
            self.bar += (prog - self.bar) * min(1.0, dt * 6)
        self.speed += (g.v - self.speed) * min(1.0, dt * 8)
        self.start_a += ((0.0 if g.started else 1.0) - self.start_a) * min(1.0, dt * 6)
        self.end_age = self.end_age + dt if g.dead else 0.0
        if (not self.beat_best and g.started and not g.dead and self.best_at_start is not None
                and g.score > self.best_at_start > 0):
            self.beat_best = True
            self.note("New best", GOLD)

    def draw(self, gfx, dt: float, jump: float) -> None:
        self.update(dt)
        g, v = self.game, self.view
        c = gfx.begin_ui()
        W, H = v.ui_size
        if jump > 0.01:                                     # the jump to the next world, under the HUD
            glow = sector_for(g.pal_to).glow
            col = tuple(int(255 + (glow[i] - 255) * 0.3) for i in range(3))
            c.rect(0, 0, W, H, (*col, int(215 * jump ** 1.5)))
        v._effects(c)
        pal = g.pal
        self._card(c, pal)
        self._score(c, W)
        self._right(c, W, pal)
        self._speed(c, W, H, pal)
        self._banner(c, W, pal)
        self._start(c, W, H)
        self._end(c, W, H)
        self._pointer(c, gfx, W, H)
        if g.started and g.run_time < 8 and not g.dead:
            a = max(0.0, min(1.0, 1.6 - g.run_time / 5))
            c.text("Scrape past blocks for near misses. Orbs give a boost.", W / 2, H - 110, 24,
                   (*kit.DIM, int(255 * a)), align="center")
        if g.flash.alpha >= 2:
            c.rect(0, 0, W, H, (*g.flash.color, int(g.flash.alpha * 0.8)))
        c.end()

    # ------------------------------------------------------------------ pieces
    def _card(self, c, pal) -> None:
        """Top left: the sector, its world and pattern, and a bar that fills over its thirty seconds."""
        from .game import SECTOR_NAMES, SECTOR_TIME

        g = self.game
        x, y = MARGIN, 40.0
        accent = _rgb(pal["grid"])
        kit.glass(c, x, y, CARD_W, 112)
        c.text(f"SECTOR {g.sector + 1}", x + 28, y + 40, 19, accent, weight="semibold", tracking=0.12)
        left = SECTOR_TIME * (g.sector + 1) - g.run_time
        if g.started and not g.dead and left <= 5.0:          # the last seconds: where the run goes next
            pulse = 0.6 + 0.4 * (0.5 + 0.5 * math.sin(self.t * 8))
            c.text(f"NEXT  ·  {sector_for(g.sector + 1).name.upper()}", x + CARD_W - 28, y + 40, 16,
                   (*kit.TEXT, int(255 * pulse)), weight="semibold", align="right", tracking=0.08)
        else:
            pattern = SECTOR_NAMES[min(g.sector, len(SECTOR_NAMES) - 1)]
            c.text(pattern.upper(), x + CARD_W - 28, y + 40, 16, kit.DIM, weight="semibold", align="right",
                   tracking=0.08)
        k = _ease(self.banner_age / 0.45)                      # a new world's name slides in
        c.text(sector_for(g.pal_to).name, x + 28 + 24 * (1 - k), y + 78, 30, (*kit.TEXT, int(255 * (0.3 + 0.7 * k))),
               weight="bold")
        c.rect(x + 28, y + 92, CARD_W - 56, 6, (255, 255, 255, 40), radius=3)
        if self.bar > 0.01:
            col = accent
            if self.bar_flash < 0.6:
                col = kit.mix((255, 255, 255), accent, self.bar_flash / 0.6)
            c.rect(x + 28, y + 92, (CARD_W - 56) * self.bar, 6, col, radius=3)

    def _score(self, c, W: float) -> None:
        g = self.game
        pop = max(0.0, self.score_pop.value)
        c.text("SCORE", W / 2, 66, 19, kit.DIM, weight="semibold", align="center", tracking=0.14)
        col = kit.mix(kit.TEXT, GOLD, 0.65) if self.beat_best else kit.TEXT
        c.text(f"{self.score:,}", W / 2, 144, 80 * (1 + 0.06 * pop), col, weight="bold", align="center",
               shadow=(0, 6, 18, (0, 0, 0, 140)))
        best = self.best_at_start
        if self.beat_best:
            c.text("New best", W / 2, 182, 19, GOLD, weight="semibold", align="center")
        elif best is not None:
            c.text(f"Best  {g.info.fmt(best, g.mode)}", W / 2, 182, 19, kit.DIM, align="center")
        # points slide in beside the score, the newest nearest it, and fade as they land (clear of the banner)
        x = W / 2 + c.measure(f"{self.score:,}", 80, "bold") / 2 + 22
        for text, col, age in reversed(self.chips):
            a = min(1.0, age / 0.12) * (1 - _ease((age - 0.65) / 0.45))
            tw = c.measure(text, 24, "bold") + 32
            slide = 40 * (1 - _ease(age / 0.3))
            yy = 122 - 10 * _ease(age / 1.1)
            c.rect(x + slide, yy - 19, tw, 38, (*col, int(50 * a)), radius=19, border=1.2,
                   border_color=(*col, int(200 * a)))
            c.text(text, x + slide + tw / 2, yy, 24, (*col, int(255 * a)), weight="bold", align="center",
                   anchor="middle")
            x += tw + 10 + slide                            # the others make way while the newest slides in

    def _right(self, c, W: float, pal) -> None:
        """Top right: near misses, the chain pill (draining as its time runs out), the notes and the orbs."""
        g = self.game
        right = W - MARGIN
        c.text("NEAR MISSES", right, 66, 19, kit.DIM, weight="semibold", align="right", tracking=0.14)
        pop = max(0.0, self.near_pop.value)
        c.text(f"{g.near_total}", right, 118, 46 * (1 + 0.12 * pop), kit.TEXT, weight="bold", align="right",
               shadow=(0, 4, 12, (0, 0, 0, 140)))
        y = 138.0
        if g.near_chain >= 2 and not g.dead:
            label = chain_label(g.near_chain)
            knife = g.near_chain >= KNIFE_EDGE
            s = 1.0 + 0.18 * max(0.0, self.chain_pop.value)
            tw = c.measure(label, 22 * s, "bold")
            pw, ph = tw + 44 * s, 44 * s
            px = right - pw
            col = GOLD if knife else _rgb(pal["obs"][1])
            c.rect(px, y, pw, ph, (*col, 235), radius=ph / 2)
            left = max(0.0, min(1.0, g.near_timer / 2.5))
            c.rect(px + ph / 2, y + ph - 7, (pw - ph) * left, 3, (255, 255, 255, 190), radius=1.5)
            c.text(label, px + pw / 2, y + ph / 2 - 2, 22 * s, (20, 8, 20), weight="bold", align="center",
                   anchor="middle")
            y += ph + 12
        for text, col, age in reversed(self.notes):
            a = min(1.0, age / 0.15) * (1 - _ease((age - 1.3) / 0.5))
            slide = 40 * (1 - _ease(age / 0.25))
            tw = c.measure(text, 20, "semibold") + 32
            c.rect(right - tw + slide, y, tw, 36, (22, 24, 33, int(190 * a)), radius=18)
            c.text(text, right - 16 + slide, y + 18, 20, (*col, int(255 * a)), weight="semibold", align="right",
                   anchor="middle")
            y += 44
        if g.orbs_got:
            text = f"{g.orbs_got} {'orb' if g.orbs_got == 1 else 'orbs'}"
            c.circle(right - c.measure(text, 19) - 16, y + 22, 6, _rgb(pal["orb"]))
            c.text(text, right, y + 28, 19, kit.DIM, align="right")

    def _speed(self, c, W: float, H: float, pal) -> None:
        """Bottom right: an arc that fills with speed (the top of it is the boost's), the speed and the boost
        meter, which drains as the boost runs out."""
        g = self.game
        top = (78.0 if g.insane else 52.0) * 1.32
        frac = max(0.0, min(1.0, self.speed / top))
        cx, cy, rad = W - MARGIN - 162, H - 170, 124
        n = 32
        lit = frac * n
        accent, orb = _rgb(pal["accent"]), _rgb(pal["orb"])
        cruise = n / 1.32                                     # segments past this are only reached under boost
        flare = (0.5 + 0.5 * math.sin(self.t * 12)) * g.boost_k
        for i in range(n):
            ang = math.radians(150 + i * 240 / (n - 1))
            x0, y0 = cx + math.cos(ang) * rad, cy + math.sin(ang) * rad
            x1, y1 = cx + math.cos(ang) * (rad - 18), cy + math.sin(ang) * (rad - 18)
            on = max(0.0, min(1.0, lit - i))
            hot = i >= cruise
            if on <= 0:
                c.line(x0, y0, x1, y1, 5, (255, 255, 255, 46 if not hot else 30))
            else:
                k = on * (1.0 + (0.6 * flare if hot else 0.0))
                c.line(x0, y0, x1, y1, 5, (*(orb if hot else accent), int(min(255, 70 + 185 * k))))
        c.text(f"{int(round(self.speed * 3.6))}", cx, cy + 18, 72, kit.TEXT, weight="bold", align="center")
        c.text("KM/H", cx, cy + 56, 19, kit.DIM, weight="semibold", align="center", tracking=0.12)
        left = max(0.0, min(1.0, g.boost / 1.3))
        c.rect(cx - 70, cy + 82, 140, 6, (255, 255, 255, 40), radius=3)
        if left > 0.01:
            c.rect(cx - 70, cy + 82, 140 * left, 6, orb, radius=3)
        on = g.boost_k > 0.05
        c.text("BOOST", cx, cy + 112, 17, orb if on else kit.FAINT, weight="semibold", align="center", tracking=0.14)

    def _banner(self, c, W: float, pal) -> None:
        """A new sector: its number, its world's name, large, and the pattern it brings."""
        from .game import SECTOR_NAMES, SECTOR_NEW

        g = self.game
        if g.banner <= 0:
            return
        a = min(1.0, self.banner_age / 0.25) * max(0.0, min(1.0, g.banner / 0.4))
        if g.dead:
            a *= 1 - _ease(self.end_age / 0.25)               # it makes way for "Wrecked"
            if a <= 0.01:
                return
        drop = -30 * (1 - _ease(self.banner_age / 0.35))
        accent = _rgb(pal["grid"])
        name = sector_for(g.pal_to).name
        new = SECTOR_NEW.get(g.sector) if not g.insane else None
        sub = f"New: {SECTOR_NAMES[g.sector].lower()}" if new else SECTOR_NAMES[min(g.sector, len(SECTOR_NAMES) - 1)]
        tw = max(c.measure(name, 60, "bold"), c.measure(sub, 22, "semibold"), 280) + 120
        y = 236 + drop
        kit.glass(c, W / 2 - tw / 2, y, tw, 172, fill=(22, 24, 33, int(168 * a)), border=(255, 255, 255, int(30 * a)),
                  shadow=0.6 * a)
        c.text(f"SECTOR {g.sector + 1}", W / 2, y + 46, 20, (*accent, int(255 * a)), weight="semibold",
               align="center", tracking=0.16)
        c.text(name, W / 2, y + 110, 60, (*kit.TEXT, int(255 * a)), weight="bold", align="center")
        c.rect(W / 2 - 40, y + 126, 80, 4, (*accent, int(255 * a)), radius=2)
        c.text(sub, W / 2, y + 156, 22, (*kit.DIM, int(255 * a)), weight="semibold", align="center")

    def _start(self, c, W: float, H: float) -> None:
        """Before the launch: the mode, where the run starts, what to do and how, for the device in use."""
        g = self.game
        a = self.start_a
        if a < 0.02:
            return
        hints, prompt = control_hints(g.input.last_device)
        w, h = 680.0, 214.0
        x, y = W / 2 - w / 2, 250.0 - 20 * (1 - a)
        kit.glass(c, x, y, w, h, fill=(22, 24, 33, int(178 * a)), border=(255, 255, 255, int(30 * a)), shadow=0.6 * a)
        mode = (g.mode or "Normal").upper()
        if g.daily is not None:
            mode += "  ·  DAILY CHALLENGE"
        accent = _rgb(g.pal["grid"])
        c.text(mode, W / 2, y + 46, 18, (*accent, int(255 * a)), weight="semibold", align="center", tracking=0.16)
        c.text(f"Sector 1  ·  {sector_for(0).name}", W / 2, y + 96, 40, (*kit.TEXT, int(255 * a)), weight="bold",
               align="center")
        goal = ("Faster from the start, and every pattern at once." if g.insane
                else "Dodge everything. A new world every thirty seconds.")
        c.text(goal, W / 2, y + 134, 21, (*kit.DIM, int(255 * a)), align="center")
        widths = [max(c.measure(k, 16, "semibold") + 18, 30) + 36 + c.measure(label, 18) for k, label in hints]
        kx = W / 2 - sum(widths) / 2
        if a > 0.6:
            for (k, label), kw in zip(hints, widths, strict=True):
                kit.keycap(c, kx, y + 160, k, label)
                kx += kw
        breathe = 0.72 + 0.28 * (0.5 + 0.5 * math.sin(self.t * 3.2))
        self.pill(c, prompt, W / 2, y + h + 50, kit.TEXT, breathe * a, 26)

    def _end(self, c, W: float, H: float) -> None:
        """The crash: "Wrecked" settles into place over the wreck, with how far the run got, before the results."""
        g = self.game
        if not g.dead:
            return
        age = self.end_age
        k = _ease((age - 0.25) / 0.35)
        if k <= 0:
            return
        size = 104 * (1.25 - 0.25 * k)
        c.text("Wrecked", W / 2, H / 2 - 60, size, (*RED, int(255 * k)), weight="bold", align="center",
               shadow=(0, 8, 30, (0, 0, 0, int(170 * k))))
        sub = f"Sector {g.sector + 1}  ·  {sector_for(g.pal_to).name}  ·  {int(g.dist):,} m"
        c.text(sub, W / 2, H / 2 - 6, 26, (*kit.DIM, int(255 * _ease((age - 0.45) / 0.3))), align="center")

    def _pointer(self, c, gfx, W: float, H: float) -> None:
        """Touch: arrows on the side being held."""
        g = self.game
        if g.ctrl != "touch" or not g.input.mouse_down(1) or g.dead:
            return
        mx = g.input.mouse_pos[0]
        side = -1 if mx < W / 2 else 1
        for k in range(3):
            kit.chevron(c, W / 2 + side * (W * 0.36 + k * 26), H / 2 + 120, 48, side,
                        (*kit.TEXT, int(90 + 50 * k)), 6.0)

    @staticmethod
    def pill(c, text, x, y, color, a=1.0, size=24) -> None:
        tw = c.measure(text, size, "bold") + 56
        c.rect(x - tw / 2, y - 26, tw, 52, (22, 24, 33, int(200 * a)), radius=26, border=1.2,
               border_color=(*color[:3], int(160 * a)))
        c.text(text, x, y, size, (*color[:3], int(255 * a)), weight="bold", align="center", anchor="middle")

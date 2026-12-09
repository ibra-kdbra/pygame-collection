"""Flip Lane gameplay.

Two orbs (cyan A, pink B) are joined by a tether and always occupy opposite
lanes. Each tap rotates the pair half a turn, swapping lanes. A coloured square
is collected only by the orb of the same colour; a striped bar only hurts the
orb of the same colour. Every column on the rails is generated around a
"required side" so a safe answer always exists. A missed square cracks one of a
few tether links; a bar that meets its own colour snaps the tether at once.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, damp
from ...gfx import draw, theme
from ...gfx.text import draw_text, text_width
from ...ui import hud
from ..base import GameScene

CY = HEIGHT // 2
LANE_R = 120
LANE_Y = (CY - LANE_R, CY + LANE_R)
OX = 340                     # x of the orb pair
BULGE = 52                   # sideways swing while rotating
ORB_R = 18
SQ = 38                      # square size
BAR_H = 40
SPAWN_X = WIDTH + 90
COLORS = (theme.CYAN, theme.PINK)
LINKS = {"Easy": 3, "Hard": 2}
HINTS = (   # first-run captions pinned to the first three columns
    "Squares: only the orb of the same colour collects them",
    "Tap to swap lanes so each orb meets its own colour",
    "Striped bars hurt only the orb of the same colour",
)
COLOR_NAMES = ("cyan", "pink")
PITCHES = (1.0, 1.122, 1.26, 1.498, 1.682, 2.0)   # pentatonic steps for the combo


class Item:
    __slots__ = ("kind", "col", "lane", "x", "w", "done", "cid")

    def __init__(self, kind, col, lane, x, w, cid=0):
        self.kind = kind     # "sq" or "bar"
        self.col = col       # which orb it concerns: 0 cyan, 1 pink
        self.lane = lane     # 0 top, 1 bottom
        self.x = x
        self.w = w
        self.done = False
        self.cid = cid       # column number, so one wrong swap costs one link, not one per square


def _sprite(kind, col, w, h):
    """Cached item sprite. Squares are solid; bars are striped. A dot or ring glyph repeats the colour."""
    key = ("fl_item", kind, col, w, h)

    def make():
        pad = 4
        s = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
        c = COLORS[col]
        rect = pygame.Rect(pad, pad, w, h)
        if kind == "sq":
            pygame.draw.rect(s, theme.shade(c, 0.55), rect, border_radius=8)
            pygame.draw.rect(s, c, rect.inflate(-6, -6), border_radius=6)
            pygame.draw.rect(s, theme.mix(c, theme.WHITE, 0.55), (rect.x + 8, rect.y + 7, w - 16, 4), border_radius=2)
        else:
            pygame.draw.rect(s, theme.mix(theme.BG, c, 0.22), rect, border_radius=9)
            s.set_clip(rect.inflate(-4, -4))
            for x in range(-h, w + h, 18):
                pygame.draw.line(s, theme.mix(theme.BG, c, 0.65), (rect.x + x, rect.bottom), (rect.x + x + h, rect.y), 7)
            s.set_clip(None)
            pygame.draw.rect(s, c, rect, 3, border_radius=9)
        cx, cy = rect.center
        if kind == "bar":
            pygame.draw.circle(s, theme.BG, (cx, cy), 13)
        if col == 0:
            pygame.draw.circle(s, theme.WHITE, (cx, cy), 6)
        else:
            pygame.draw.circle(s, theme.WHITE, (cx, cy), 8, 3)
        return s

    return draw.cached(key, make)


def _circle_rect_dist(cx, cy, rx, ry, rw, rh):
    nx = max(rx, min(cx, rx + rw))
    ny = max(ry, min(cy, ry + rh))
    return math.hypot(cx - nx, cy - ny)


class FlipLane(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.hard = mode == "Hard"
        self.started = False
        self.angle = 0.0
        self.target_angle = 0.0
        self.flips = 0
        self.plan = 0                  # side the last spawned column expects
        self.items: list[Item] = []
        self.cols = 0
        self.edge_x = float(SPAWN_X)   # right edge of the newest column
        self.gap_t = 0.5               # seconds of clear rail wanted after it
        self.chain_left = 0            # columns still to come in a quick chain
        self.max_links = LINKS["Hard" if self.hard else "Easy"]
        self.links = self.max_links
        self.missed_cols = set()
        self.crack = 0.0
        self.taught = bool(self.data.get("taught"))
        self.hint_cols = set()
        self.run_t = 0.0
        self.v = 260.0
        self.scroll = 0.0
        self.combo = 0
        self.best_combo = 0
        self.squares = 0
        self.gates = 0
        self.orb_pulse = [0.0, 0.0]
        self.tether_flash = 0.0
        self.trail_cd = 0.0
        self.dead = False
        self.orbs = [(OX, LANE_Y[0]), (OX, LANE_Y[1])]
        self.bg = draw.vgradient((WIDTH, HEIGHT), theme.mix(theme.BG, theme.VIOLET, 0.07), theme.BG)
        self._prewarm()
        self.app.audio.warm("swap", "coin", "boom", "zap")
        self.app.audio.define("fl_miss", wave="triangle", freq=300, freq_end=150, duration=0.12, volume=0.18)

    def _prewarm(self):
        """Build every bar sprite and its glow now, so no new width causes a hitch mid-run."""
        dummy = pygame.Surface((1, 1))
        for col in (0, 1):
            _sprite("sq", col, SQ, SQ)
            draw.glow(dummy, (0, 0), int(SQ * 0.55) + 12, COLORS[col], 0.3)
            for w in range(60, 210, 10):
                _sprite("bar", col, w, BAR_H)
                draw.glow(dummy, (0, 0), int(w * 0.55) + 12, COLORS[col], 0.22)

    # ------------------------------------------------------------------ helpers
    @property
    def mult(self):
        return 1 + min(4, self.combo // 5)

    def _difficulty(self):
        """0..1 over the first 100 s: pattern mix and base speed."""
        return clamp(self.run_t / 100.0)

    def _late(self):
        """0..1 over the next 120 s: keeps speed and spacing tightening after the base ramp."""
        return clamp((self.run_t - 100.0) / 120.0)

    def _speed(self):
        d, late = self._difficulty(), self._late()
        return (340 + 380 * d + 190 * late) if self.hard else (280 + 300 * d + 150 * late)

    def _chain_gap(self):
        """Clear rail between the columns of a chain; under half a second once the run is deep."""
        k = clamp((self.run_t - 20.0) / 230.0)
        return (0.60 - 0.34 * k) if self.hard else (0.75 - 0.45 * k)

    def _lane_of(self, col, side):
        return side if col == 0 else 1 - side

    def _orb_positions(self):
        out = []
        for i in (0, 1):
            a = -math.pi / 2 + self.angle + i * math.pi
            out.append((OX + math.cos(a) * BULGE, CY + math.sin(a) * LANE_R))
        self.orbs = out

    # ------------------------------------------------------------------ spawning
    def _spawn_column(self):
        d, late = self._difficulty(), self._late()
        idx = self.cols
        self.cols += 1
        chained = self.chain_left > 0
        # first columns teach: free pickup, pickup that needs a swap, then a gate that needs a swap
        if idx == 0:
            kind, side = "harvest", self.plan
        elif idx == 1:
            kind, side = "harvest", 1 - self.plan
        elif idx == 2:
            kind, side = "gate", 1 - self.plan
        elif chained:
            # a chain always asks for a swap, one quick swap after another
            self.chain_left -= 1
            side = 1 - self.plan
            kind = random.choice(("gate", "gate", "double", "harvest"))
        else:
            flip_p = 0.6 if self.hard else 0.5
            side = 1 - self.plan if random.random() < flip_p else self.plan
            p_double = (0.08 + 0.3 * d) if self.hard else (0.04 + 0.18 * d)
            p_harvest = 0.5 - 0.2 * d
            roll = random.random()
            kind = "double" if roll < p_double else ("harvest" if roll < p_double + p_harvest else "gate")
            start = 20.0 if self.hard else 35.0
            if self.run_t > start and random.random() < clamp((self.run_t - start) / 80.0) * 0.35 + 0.3 * late:
                self.chain_left = 1 if self.run_t < 70 or random.random() < 0.5 else (2 if late < 0.5 else 3)
        self.plan = side
        left = SPAWN_X
        if not self.taught and idx < len(HINTS):
            self.hint_cols.add(idx)
        if kind == "harvest":
            n = 1 if idx < 3 else (random.choice((1, 1, 2)) if chained else random.choice((1, 2, 2, 3)))
            for col in (0, 1):
                lane = self._lane_of(col, side)
                for k in range(n):
                    self.items.append(Item("sq", col, lane, left + SQ / 2 + k * 70, SQ, idx))
            length = (n - 1) * 70 + SQ
        else:
            # bars get shorter as the run goes on, so columns come thicker and faster
            shrink = clamp(self.run_t / 70.0)
            # widths come in steps of 10 so the bar sprites can be cached ahead of time
            bw = random.randint(110 - int(45 * shrink), 170 - int(60 * shrink)) // 10 * 10 + (30 if self.hard else 0)
            length = bw
            hazards = (random.choice((0, 1)),) if kind == "gate" else (0, 1)
            for col in hazards:
                # the bar sits in the lane where the *other* orb rides, so the right answer is safe
                lane = 1 - self._lane_of(col, side)
                self.items.append(Item("bar", col, lane, left + bw / 2, bw, idx))
            if kind == "gate":
                col = hazards[0]
                self.items.append(Item("sq", col, self._lane_of(col, side), left + bw / 2, SQ, idx))
        if self.chain_left > 0:
            gap_t = self._chain_gap()
        else:
            gap_t = (1.55 - 0.85 * d - 0.25 * late) if self.hard else (2.0 - 1.0 * d - 0.35 * late)
            if kind == "double":
                gap_t += 0.2
        self.edge_x = left + length
        self.gap_t = gap_t

    # ------------------------------------------------------------------ events
    def _flip(self):
        self.flips += 1
        self.target_angle += math.pi
        self.tether_flash = 1.0
        self.audio.play("swap", 0.55, pitch=1.0 if self.flips % 2 else 1.18)
        self.particles.emit(OX, CY, 1, theme.WHITE, speed=(0, 0), life=(0.35, 0.35), size=(26, 26), kind="ring")
        self.particles.emit(OX, CY, 8, theme.WHITE, speed=(80, 220), life=(0.2, 0.4), size=(1.5, 3), drag=4, glow=True)

    def _score_trophies(self):
        if self.hard and self.score >= 150:
            self.unlock("hard_150")

    def _collect(self, it):
        it.done = True
        self.squares += 1
        self.combo += 1
        self.best_combo = max(self.best_combo, self.combo)
        gain = self.mult
        self.score += gain
        self.unlock("first_pickup")
        if self.mult >= 5:
            self.unlock("full_multiplier")
        self._score_trophies()
        x, y = it.x, LANE_Y[it.lane]
        c = COLORS[it.col]
        self.particles.burst(x, y, c, 10, 0.8, colors=[c, theme.WHITE])
        self.floaters.add(x + 10, y - 34, f"+{gain}", theme.WHITE if gain == 1 else theme.AMBER, 20 + gain * 2)
        step = PITCHES[min(len(PITCHES) - 1, (self.combo - 1) % 6)]
        self.audio.play("coin", 0.7, pitch=step)
        self.orb_pulse[it.col] = 1.0
        self.shake.add(0.02)
        if self.combo and self.combo % 5 == 0:
            self.floaters.add(OX + 120, CY, f"Combo x{self.mult}", theme.AMBER, 24, 1.1, 40)
            self.flash.trigger(c, 0.1)
            self.audio.play("powerup", 0.5)
        if self.combo % 20 == 0 and self.links < self.max_links:
            # a long clean streak earns a cracked link back
            self.links += 1
            self.floaters.add(OX + 120, CY + 36, "Link mended", theme.TEXT, 18, 1.2, 36)
            self.audio.play("pickup", 0.6, pitch=1.3)

    def _miss(self, it):
        it.done = True
        self.combo = 0
        self.audio.play("fl_miss", 0.8)
        self.particles.emit(OX - 30, LANE_Y[it.lane], 6, theme.TEXT_FAINT, speed=(30, 90), life=(0.3, 0.5),
                            size=(2, 3), drag=3)
        if it.cid in self.missed_cols:
            return
        # one wrong swap spoils the whole column, so it costs one link
        self.missed_cols.add(it.cid)
        self.links -= 1
        self.crack = 1.0
        self.shake.add(0.25)
        self.flash.trigger(theme.RED, 0.14)
        self.floaters.add(OX + 160, CY, "Missed: link lost", theme.AMBER, 18, 1.0, 36)
        if self.links <= 0:
            self._end("The tether snapped after too many missed squares.")

    def _clear_gate(self, it):
        it.done = True
        self.gates += 1
        self.score += 1
        if not self.taught and it.cid >= 2:
            # the player has now seen the whole rule; stop captioning later runs
            self.taught = True
            self.data["taught"] = True
            self.save()
        if self.gates >= 10:
            self.unlock("gate_runner")
        self._score_trophies()
        y = LANE_Y[it.lane]
        self.floaters.add(OX + 10, y + (44 if it.lane == 1 else -44), "Clean +1", COLORS[it.col], 14, 0.7, 30)
        self.particles.sparks(OX, y, COLORS[it.col], 8, direction=0, spread=40)
        self.audio.play("zap", 0.35, cooldown=0.05)

    def _die(self, i, it):
        name = COLOR_NAMES[i]
        self._end(f"A {name} bar caught the {name} orb.", i)

    def _end(self, subtitle, i=0):
        self.dead = True
        pos = self.orbs[i]
        self.hitstop(0.09)
        self.shake.add(0.6)
        self.flash.trigger(theme.RED, 0.3)
        for k in (0, 1):
            self.particles.burst(self.orbs[k][0], self.orbs[k][1], COLORS[k], 16 if k == i else 8, 1.2,
                                 colors=[COLORS[k], theme.WHITE])
        self.particles.sparks(pos[0], pos[1], theme.WHITE, 10, direction=180, spread=80)
        self.audio.play("boom")
        self.audio.play("hurt", 0.5)
        self.game_over(subtitle=subtitle, stats=[("Squares", self.squares), ("Best combo", self.best_combo),
                                                 ("Gates cleared", self.gates), ("Time", f"{int(self.run_t)}s")])

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.frozen:
            return
        self.angle = damp(self.angle, self.target_angle, 20, dt)
        self._orb_positions()
        for i in (0, 1):
            self.orb_pulse[i] = damp(self.orb_pulse[i], 0.0, 7, dt)
        self.tether_flash = damp(self.tether_flash, 0.0, 5, dt)
        self.crack = damp(self.crack, 0.0, 3, dt)
        if self.dead:
            return
        tapped = self.input.tap() or self.input.pressed("down")
        if not self.started:
            self.scroll += 70 * dt
            if tapped:
                self.started = True
                self.edge_x = float(SPAWN_X)
                self.gap_t = 0.5
                self.audio.play("pickup", 0.5)
            return
        if tapped:
            self._flip()
        self.run_t += dt
        self.v = self._speed()
        move = self.v * dt
        self.scroll += move
        self.edge_x -= move
        # spawn once the newest column has left the wanted stretch of clear rail
        if self.edge_x + self.v * self.gap_t <= SPAWN_X:
            self._spawn_column()
        self.trail_cd -= dt
        if self.trail_cd <= 0:
            self.trail_cd = 0.045
            for i in (0, 1):
                self.particles.emit(self.orbs[i][0], self.orbs[i][1], 1, COLORS[i], speed=(10, 30), angle=(150, 210),
                                    life=(0.2, 0.3), size=(3, 4.5), drag=1)
        alive = []
        for it in self.items:
            it.x -= move
            if not it.done:
                self._interact(it)
                if self.dead:
                    return
            if it.x + it.w / 2 > -60 and not (it.done and it.kind == "sq"):
                alive.append(it)
        self.items = alive

    def _interact(self, it):
        """Test one item against the orb of its own colour."""
        ox, oy = self.orbs[it.col]
        y = LANE_Y[it.lane]
        if it.kind == "sq":
            r = _circle_rect_dist(ox, oy, it.x - SQ / 2, y - SQ / 2, SQ, SQ)
            if r < ORB_R + 3:
                self._collect(it)
            elif it.x + SQ / 2 < OX - ORB_R - 8:
                self._miss(it)
        else:
            r = _circle_rect_dist(ox, oy, it.x - it.w / 2, y - BAR_H / 2, it.w, BAR_H)
            if r < ORB_R - 3:
                self._die(it.col, it)
            elif it.x + it.w / 2 < OX - ORB_R - 10:
                self._clear_gate(it)

    # ------------------------------------------------------------------ drawing
    def _draw_rails(self, surf, sx, sy):
        for y in LANE_Y:
            pygame.draw.line(surf, theme.SURFACE_3, (0, y + sy), (WIDTH, y + sy), 3)
            pygame.draw.line(surf, theme.TEXT_FAINT, (0, y + sy), (WIDTH, y + sy), 1)
        off = self.scroll % 90
        for y in LANE_Y:
            for k in range(-1, WIDTH // 90 + 2):
                x = k * 90 - off + sx
                pygame.draw.line(surf, theme.BORDER, (x, y - 7 + sy), (x, y + 7 + sy), 2)
        if not self.reduced_motion and self.started:
            streak = self.scroll * 1.8
            for k in range(10):
                x = (k * 211 - streak * (0.6 + (k % 3) * 0.25)) % (WIDTH + 100) - 50
                y = 40 + (k * 137) % (HEIGHT - 80)
                if y < 120 or abs(y - LANE_Y[0]) < 40 or abs(y - LANE_Y[1]) < 40:
                    continue
                pygame.draw.line(surf, theme.SURFACE_2, (x, y), (x + 30 + self.v * 0.05, y), 2)

    def _draw_item(self, surf, it, sx, sy):
        y = LANE_Y[it.lane] + sy
        x = it.x + sx
        h = SQ if it.kind == "sq" else BAR_H
        spr = _sprite(it.kind, it.col, it.w, h)
        c = COLORS[it.col]
        bob = math.sin(self.time * 5 + it.x * 0.02) * 2 if it.kind == "sq" else 0
        draw.glow(surf, (x, y), int(it.w * 0.55) + 12, c, 0.22 if it.kind == "bar" else 0.3)
        surf.blit(spr, (x - spr.get_width() / 2, y - spr.get_height() / 2 + bob))

    def _draw_pair(self, surf, sx, sy):
        a, b = self.orbs
        ax, ay, bx, by = a[0] + sx, a[1] + sy, b[0] + sx, b[1] + sy
        # tether: coloured gradient that jitters a little, brighter right after a swap
        amp = 1.5 + 4.0 * self.tether_flash + 5.0 * self.crack
        n = 10
        prev = (ax, ay)
        nxt = (bx - ax, by - ay)
        ln = math.hypot(*nxt) or 1
        px, py = -nxt[1] / ln, nxt[0] / ln
        for i in range(1, n + 1):
            k = i / n
            w = math.sin(self.time * 40 + i * 1.7) * amp * math.sin(k * math.pi)
            p = (ax + nxt[0] * k + px * w, ay + nxt[1] * k + py * w)
            col = theme.mix(COLORS[0], COLORS[1], (i - 0.5) / n)
            pygame.draw.line(surf, theme.mix(theme.BG, col, 0.5), prev, p, 7)
            core = theme.mix(col, theme.WHITE, 0.55 + 0.4 * self.tether_flash)
            # lost links redden the tether so the damage stays visible
            core = theme.mix(core, theme.RED, min(0.7, 0.2 * (self.max_links - self.links) + 0.5 * self.crack))
            pygame.draw.line(surf, core, prev, p, 3)
            prev = p
        # a bead runs along the tether to show it is alive
        bead = (self.time * 1.3) % 1
        draw.glow(surf, (ax + nxt[0] * bead, ay + nxt[1] * bead), 14, theme.WHITE, 0.4)
        draw.circle(surf, theme.SURFACE_2, (OX + sx, CY + sy), 9)
        draw.circle(surf, theme.TEXT_DIM, (OX + sx, CY + sy), 9, 2)
        for i, (x, y) in enumerate(((ax, ay), (bx, by))):
            if self.dead:
                break
            r = ORB_R * (1 + 0.3 * self.orb_pulse[i])
            draw.glow(surf, (x, y), 34, COLORS[i], 0.45 + 0.2 * self.orb_pulse[i])
            draw.circle(surf, COLORS[i], (x, y), r)
            if i == 0:
                draw.circle(surf, theme.WHITE, (x, y), 6)
            else:
                draw.circle(surf, theme.WHITE, (x, y), 8, 3)

    def draw(self, surf):
        sx, sy = self.shake.offset
        surf.blit(self.bg, (0, 0))
        draw.glow(surf, (OX, CY), 220, theme.VIOLET, 0.06)
        self._draw_rails(surf, sx, sy)
        for it in self.items:
            if it.x - it.w / 2 < WIDTH + 40:
                self._draw_item(surf, it, sx, sy)
        self._draw_pair(surf, sx, sy)
        self._draw_hints(surf)
        self.draw_fx(surf)
        self._draw_hud(surf)

    def _draw_hints(self, surf):
        """First-run captions that ride along with the first three columns."""
        if not self.hint_cols:
            return
        seen = {}
        for it in self.items:
            if it.cid in self.hint_cols and not it.done:
                seen.setdefault(it.cid, []).append(it.x)
        for cid, xs in sorted(seen.items())[:1]:   # one caption at a time, so they never collide
            msg = HINTS[cid]
            w = text_width(msg, 14) + 32
            # pinned between the lanes, never over the orbs or off screen
            cx = min(max(sum(xs) / len(xs), OX + 90 + w / 2), WIDTH - 32 - w / 2)
            tile = hud.tile(surf, pygame.Rect(0, 0, w, 32).move(round(cx - w / 2), CY - 16))
            draw_text(surf, msg, tile.center, 14, theme.TEXT, anchor="center")

    def _draw_hud(self, surf):
        self.draw_score(surf, size=48)
        self.draw_best(surf, (WIDTH - 32, 32))
        # links: filled pips are intact, hollow ones are cracked
        lt = hud.stat(surf, pygame.Rect(32, 22, 112, 72), "Links")
        for i in range(self.max_links):
            cx = lt.centerx + (i - (self.max_links - 1) / 2) * 26
            if i < self.links:
                draw.circle(surf, theme.TEXT if self.links > 1 else theme.AMBER, (cx, lt.y + 48), 7)
            else:
                draw.circle(surf, theme.TEXT_FAINT, (cx, lt.y + 48), 7, 2)
        if self.combo >= 2:
            col = theme.AMBER if self.mult > 1 else theme.TEXT
            tile = hud.stat(surf, pygame.Rect(156, 22, 112, 72), f"Combo {self.combo}", f"x{self.mult}", col, size=26)
            # progress to the next multiplier sits under the tile so it never covers the value
            nxt = self.combo % 5
            for i in range(5):
                draw.circle(surf, col if i < nxt else theme.SURFACE_3, (tile.centerx + (i - 2) * 18, tile.bottom + 14), 4)
        if not self.started:
            # one quiet hint while waiting; the how-to-play panel has the rest
            a = 0.55 + 0.35 * math.sin(self.time * 4)
            draw_text(surf, "Tap to swap lanes", (OX + 82, CY + 4), 14, theme.mix(theme.BG, theme.TEXT_DIM, a),
                      anchor="midleft")
            self.draw_prompt(surf, "Tap or press Space to start")

"""Four Up gameplay: a best-of-five match of drop-four, against a friend or the CPU."""

from __future__ import annotations

import math
import random
from typing import NamedTuple

import pygame

from ...config import WIDTH
from ...core.tween import clamp, damp, out_cubic
from ...gfx import draw, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_text, draw_vtext, measure
from ...ui import hud
from ..base import GameScene
from . import art, sound
from . import logic as L

CELL = 76
RADIUS = 31
BX = (WIDTH - L.W * CELL) // 2
BY = 200
PAD = 14
PLATE = pygame.Rect(BX - PAD, BY - PAD, L.W * CELL + PAD * 2, L.H * CELL + PAD * 2)
PICK = pygame.Rect(BX, 92, L.W * CELL, PLATE.bottom - 92)
PREVIEW_Y = BY - 40

GRAVITY = 5200.0
BOUNCE = 0.30
ROUNDS = 5
TO_WIN = 3
# how the hands feel it: the low and the high motor, for how many milliseconds
RUMBLE = {"land": (0.22, 0.30, 55), "ring": (0.0, 0.35, 45), "box": (0.50, 0.30, 420), "full": (0.25, 0.0, 70), "won": (0.35, 0.45, 260), "lost": (0.55, 0.10, 260)}
IN_BOX = 0.43                   # seconds from pulling the slat until the first disc is in the box
RINGS, BEAD, END = 0.22, 0.95, 1.25         # seconds after a round is won: the first brass ring is laid, the bead drops, the match is over
REBOUND = 0.12                  # in the engine window: fired clay settles once, it doesn't bounce
SHOWN = 14.0                    # how long the match is told at the end before the results come by themselves
CLEAR_TIME, CLEAR_CALM = 1.2, 0.75          # how long the discs take to fall into the box there; and with reduced motion

THINKS = 0.24                   # of every second the CPU has its turn, as much is spent on thinking, however many frames there are in it
# depth: how many discs the CPU looks ahead, which makes it as strong on a slow computer as on a fast one
# blunder / miss: how often it slips (``logic.pick_move``); careless: how much oftener for every round it is ahead, and less for every one it is
# behind; think: (min, max) seconds of "thinking" on screen
MODES = {
    "Vs CPU": dict(depth=3, blunder=0.30, miss=0.20, careless=0.15, think=(0.55, 1.0)),
    "Vs CPU Hard": dict(depth=7, blunder=0.0, miss=0.0, careless=0.0, think=(0.9, 2.4)),
    "2 Players": None,
}


def col_x(c: float) -> float:
    return BX + (c + 0.5) * CELL


def row_y(r: float) -> float:
    """Screen y of a cell centre; row 0 is the bottom row."""
    return BY + (L.H - 1 - r + 0.5) * CELL


class Told(NamedTuple):
    """A round that is over, as the end of the match tells it."""

    winner: int | None
    first: int
    columns: list                   # every drop, in order
    lines: list                     # every four of the winner
    cells: list
    discs: int                      # how many the winner used; all of them in a draw


class Disc:
    __slots__ = ("p", "c", "r", "x", "y", "ty", "vy", "bounces", "landed", "settled", "squash")

    def __init__(self, p, c, r, y0):
        self.p, self.c, self.r = p, c, r
        self.x = col_x(c)
        self.y = y0
        self.ty = row_y(r)
        self.vy = 0.0
        self.bounces = 0
        self.landed = False
        self.settled = False
        self.squash = 0.0


class FourUp(GameScene):
    instead = sound.INSTEAD

    def __init__(self, app, info, mode=None):
        mode = mode if mode in MODES else "Vs CPU"
        super().__init__(app, info, mode)
        self.cfg = MODES[mode]
        self.two_player = self.cfg is None
        self.names = ["Player 1", "Player 2"] if self.two_player else ["You", "CPU"]
        self.backdrop = Backdrop(colors=(theme.BLUE, theme.PINK, theme.AMBER), blob_strength=0.2, seed=13)
        self.rng = random.Random(random.getrandbits(32))
        self.tt: dict = {}
        self.taste = 0
        self.plate = art.build_plate(L.W, L.H, CELL, RADIUS, PAD)
        for p in (0, 1):
            art.disc_sprite(p, RADIUS)
            art.disc_sprite(p, 16)
            art.ghost_sprite(p, RADIUS, 90)

        self.round = 0
        self.wins = [0, 0]
        self.results: list = []         # winner of each finished round: 0, 1 or None for a draw
        self.told_rounds: list[Told] = []
        self.total_discs = 0
        self.fastest = None
        self.told = False               # whether the end of the match has been heard
        self.state = "serve"            # serve | turn | drop | round_end | match_end
        self.state_t = 0.0
        self.board = L.Board(0)
        self.discs: list[Disc] = []
        self.sel = 3
        self.pv_x = col_x(3)
        self.pv_t = 0.0
        self.pressing = False
        self.early = None               # what was pressed before the turn began: "press", or the number of a column
        self.search = None
        self.cpu_move = None
        self.think_t = 0.0
        self.think_min = 0.0
        self.think_look = 0.0
        self.line: list = []
        self.line_t = 0.0
        self.banner = ("", theme.TEXT)
        self.land_wait = -1.0
        self.later: list = []           # what is still to be heard and felt: [seconds from now, what to call]
        self.mine = [3, 3]              # the column each player dropped into last
        self.started = False
        self.view = None                # the engine window's workshop (view3d)
        self._new_round()

        sound.begin(self.audio)
        self.place = sound.Place(mode)

        host = getattr(app, "engine", None)
        if host is not None:
            from .view3d import BenchView

            self.native = True
            self.toast_corner = True                        # trophy notices stay clear of the frame
            self.particles.limit = 0                        # no sparks in a workshop
            self.view = BenchView(host, self)

    # ------------------------------------------------------------------ the engine window
    @property
    def toast_low(self) -> float:
        """How far up trophy notices are: in an upright window above what is said at the foot, and at the end clear of the panel."""
        if self.view is None:
            return 40.0
        return self.view.hud.above if self.state == "match_end" else 190.0 if self.view.narrow else 40.0

    def draw_gpu(self, gfx) -> None:
        """The engine window: the potter's bench (``view3d``)."""
        self.view.draw(gfx)

    # ------------------------------------------------------------------ helpers
    @property
    def human_turn(self) -> bool:
        return self.two_player or self.board.to_move == 0

    def _name(self, p: int) -> str:
        return self.names[p]

    # ------------------------------------------------------------------ rounds
    def _new_round(self):
        self.round += 1
        self.board = L.Board((self.round - 1) % 2)
        self.discs = []
        self.line = []
        self.search = self.cpu_move = None
        self.tt, self.taste = {}, self.rng.getrandbits(32) | 1           # every round the CPU likes other things a little better
        self.state = "serve"
        self.state_t = 0.0
        self.sel = 3
        self.banner = (f"Round {self.round}", theme.TEXT)
        if self.round > 1:
            self.later = [[0.1, lambda: self.audio.play("fu_shut", 1.0, pan=0.45)]]

    def _begin_turn(self):
        self.state = "turn"
        self.state_t = 0.0
        early, self.early = self.early, None
        self.pressing = early == "press"
        self.search = self.cpu_move = None
        if self.human_turn:
            at = self._col_at(self.input.mouse_pos) if self.input.last_device == "mouse" else None
            self.sel = self.mine[self.board.to_move] if at is None else at       # not where the other one has just been
            if not self.board.can_play(self.sel):
                self.sel = next((c for c in L.CENTER_ORDER if self.board.can_play(c)), 3)
            if isinstance(early, int):
                self.sel = early
                self._try_drop(early)
        else:
            cfg = self.cfg
            self.search = L.Search(self.board, cfg["depth"], self.tt, self.rng, self.taste)
            self.think_t = 0.0
            self.think_min = self.rng.uniform(*cfg["think"])
            if self.search.forced:
                self.think_min *= 0.7
            self.think_look = 0.0

    def _drop(self, c: int) -> bool:
        b = self.board
        if self.state != "turn" or not b.can_play(c):
            return False
        player = b.to_move
        row = b.play(c)
        self.total_discs += 1
        self.started = True
        self.discs.append(Disc(player, c, row, PREVIEW_Y))
        self.state = "drop"
        self.state_t = 0.0
        self.land_wait = -1.0
        self.early = None
        self.search = self.cpu_move = None
        if self.two_player or player == 0:
            self.mine[player] = c
        sound.let(self, c)
        return True

    def _on_land(self, d: Disc, speed: float):
        d.landed = True
        d.squash = 1.0
        hard = clamp(speed / 2200)
        sound.land(self, d, hard)
        self.feel("land", 0.5 + 0.5 * hard)
        color = art.COLORS[d.p]
        self.particles.emit(d.x, d.ty + RADIUS * 0.9, 7, theme.mix(color, theme.WHITE, 0.5), speed=(40, 150),
                            angle=(200, 340), life=(0.2, 0.45), size=(1.5, 3.2), gravity=380, drag=2.5)
        self.shake.add(0.05 + 0.1 * clamp(speed / 2200))
        if self.land_wait < 0:
            self.land_wait = 0.3

    def _after_drop(self):
        b = self.board
        if b.won():
            self._end_round(b.last_player)
        elif b.full:
            self._end_round(None)
        else:
            self._begin_turn()

    def _end_round(self, winner):
        b = self.board
        # discs the winner used: the first player places the extra disc on odd totals
        discs = b.moves if winner is None else (b.moves + 1) // 2 if b.first == winner else b.moves // 2
        self.results.append(winner)
        self.told_rounds.append(Told(winner, b.first, [d.c for d in self.discs], b.winning_lines() if winner is not None else [], b.cells, discs))
        self.state = "round_end"
        self.state_t = 0.0
        if winner is None:
            self.banner = ("Draw", theme.TEXT_DIM)
            self.audio.play("fu_even", 0.9)
        else:
            self.wins[winner] += 1
            self.line = self.board.winning_line()
            self.line_t = 0.0
            col = art.COLORS[winner]
            if self.two_player:
                self.banner = (f"{self._name(winner)} wins the round", col)
            else:
                self.banner = ("You win the round" if winner == 0 else "CPU wins the round", col)
            self._tell(winner)
            self.flash.trigger(col, 0.1)
            self.shake.add(0.2)
            for c, r in self.line:
                self.particles.burst(col_x(c), row_y(r), col, 7, 0.8, colors=[col, theme.WHITE])
            if (winner == 0 or self.two_player) and (self.fastest is None or discs < self.fastest):
                self.fastest = discs
            if winner == 0 and not self.two_player:   # two players could be one person on both sides
                new = self.unlock("first_round")
                if discs <= 6:
                    new = self.unlock("quick_four") or new
                if new and not self._match_over():
                    self.later.append([1.5, lambda: self.audio.play("fu_best", 0.8)])
        self.score = self.wins[0]

    def _tell(self, winner: int) -> None:
        """A round that was won: a brass ring is heard for each of the four, then the bead that is put on the rail."""
        ring = lambda c, r, i: (self.audio.play("fu_ring", 1.0, pitch=1.03 ** r * 1.06 ** i, pan=sound.side(c)), self.feel("ring"))  # noqa: E731
        self.later = [[RINGS + 0.11 * i, lambda c=c, r=r, i=i: ring(c, r, i)] for i, (c, r) in enumerate(self.line)]
        self.later.append([BEAD, lambda: self.audio.play("fu_bead", 1.0, pan=-0.45 if winner == 0 else 0.45)])
        if self._match_over():
            self.later.append([END, self._tell_match])

    def _tell_match(self) -> None:
        self.told = True
        won = self.two_player or self.wins[0] > self.wins[1]
        self.audio.play("fu_won" if won else "fu_lost", 1.0)
        self.feel("won" if won else "lost")

    def feel(self, kind: str, k: float = 1.0) -> None:
        low, high, ms = RUMBLE[kind]
        self.input.rumble(low * k, high * k, ms)

    def _hear_later(self, dt: float) -> None:
        for what in self.later:
            what[0] -= dt
        due = [what for what in self.later if what[0] <= 0]
        self.later = [what for what in self.later if what[0] > 0]
        for _t, call in due:
            call()

    def _empty(self) -> None:
        """The slat is pulled and the discs fall into the box."""
        self.state, self.state_t = "clear", 0.0
        self.audio.play("fu_slat", 1.0, pan=0.45)

        def fall() -> None:
            self.audio.play("fu_box" if len(self.discs) > 11 else "fu_box_few", 1.0)
            self.feel("box")
            self.shake.add(0.16)

        self.later = [[IN_BOX, fall]]

    def _match_over(self) -> bool:
        if max(self.wins) >= TO_WIN:
            return True
        return len(self.results) >= ROUNDS and self.wins[0] != self.wins[1]

    def _advance(self):
        if self._match_over():
            self._finish()
        else:
            self._new_round()

    def _finish(self):
        self.state = "match_end"
        if not self.told:                       # somebody was in a hurry
            self._tell_match()
        self.later = []
        won = self.wins[0] > self.wins[1]
        stats = [("Match", f"{self.wins[0]} - {self.wins[1]}"), ("Discs dropped", self.total_discs)]
        if self.fastest:
            stats.append(("Quickest win", f"{self.fastest} discs"))
        title, said, delay = "Match won!" if won else "Match lost", f"{self.mode}: {self.wins[0]} - {self.wins[1]}", 0.4
        if self.view is not None:               # the panel over the table tells the match first
            (title, said), delay = self.view.hud.finish(), SHOWN
        if self.two_player:
            winner = 0 if won else 1
            self.game_over(self.wins[0], won=True, title=f"{self._name(winner)} wins the match",
                           subtitle=f"Final score {self.wins[0]} - {self.wins[1]}", stats=stats, submit=False,
                           delay=delay)
        else:
            if won:
                self.unlock("beat_cpu")
                if self.wins[1] == 0:
                    self.unlock("sweep")
                if self.mode == "Vs CPU Hard":
                    self.unlock("hard_match")
            self.game_over(self.wins[0], won=won, title=title, subtitle=said, stats=stats, delay=delay)

    def _after(self) -> None:
        """The end in the engine window: play again, or go on to the results, which come by themselves after a while."""
        if self._results is None or self.view.hud.end_age < 0.9:      # (whoever was in a hurry has let go by then)
            return
        inp = self.input
        on = self.view.hud.at(inp.mouse_pos) if inp.clicked(1) else None
        if on == "results" or inp.key_pressed(pygame.K_RETURN) or inp.key_pressed(pygame.K_KP_ENTER) or inp.pressed("pause"):
            self._results_delay = 0.0
        elif on == "again" or inp.pressed("restart") or inp.pressed("confirm"):
            self.restart()

    # ------------------------------------------------------------------ input
    def _col_at(self, pos):
        if self.view is not None:
            return self.view.column_at(pos)
        if not PICK.collidepoint(pos):
            return None
        return int(clamp((pos[0] - BX) // CELL, 0, L.W - 1))

    def _move_sel(self, d: int):
        c = self.sel
        while 0 <= c + d < L.W:
            c += d
            if self.board.can_play(c):
                self.sel = c
                return

    def _try_drop(self, c: int):
        if not self._drop(c):
            self.audio.play("fu_full", 0.9, pan=sound.side(c), cooldown=0.1)
            self.feel("full")

    def _handle_input(self):
        inp = self.input
        if inp.nav("left"):
            self._move_sel(-1)
        if inp.nav("right"):
            self._move_sel(1)
        if inp.pressed("confirm") or inp.pressed("down"):
            self._try_drop(self.sel)
            return
        for i in range(L.W):
            if inp.key_pressed(pygame.K_1 + i):
                self.sel = i
                self._try_drop(i)
                return
        hover = self._col_at(inp.mouse_pos)
        if inp.mouse_moved and hover is not None and inp.last_device == "mouse":
            self.sel = hover
        if inp.clicked(1) and hover is not None:
            self.pressing = True
        if self.pressing:
            if hover is not None:
                self.sel = hover
            if inp.mouse_up(1) or not inp.mouse_down(1):
                self.pressing = False
                if hover is not None:
                    self._try_drop(hover)

    # ------------------------------------------------------------------ frame
    def _update_discs(self, dt: float):
        for d in self.discs:
            if d.squash > 0:
                d.squash = max(0.0, d.squash - dt / 0.22)
            if d.settled:
                continue
            d.vy += GRAVITY * dt
            d.y += d.vy * dt
            if d.y >= d.ty:
                speed = d.vy
                d.y = d.ty
                if not d.landed:
                    self._on_land(d, speed)
                d.bounces += 1
                rebound = BOUNCE if self.view is None else 0.0 if self.reduced_motion else REBOUND
                d.vy = -speed * rebound
                if abs(d.vy) < 140:
                    d.vy = 0.0
                    d.settled = True

    def update(self, dt):
        super().update(dt)
        if self.view is not None and not self.view.loaded:
            self.play_time = 0.0          # the workshop is still being made: nothing begins before you can see it
            return
        self.backdrop.update(dt)
        self.state_t += dt
        self.pv_t += dt
        self.line_t += dt
        self._hear_later(dt)
        if not self.over:
            self.place.update(self, dt)
        self._update_discs(dt)
        self.pv_x = damp(self.pv_x, col_x(self.sel), 20, dt)
        if self.over:
            if self.view is not None:
                self._after()
            return
        if self._pause_button():
            return
        if self.state == "serve":
            if self.state_t > 0.9:
                self._begin_turn()
        elif self.state == "turn":
            self._turn_update(dt)
        elif self.state == "drop":
            self._early()
            if self.land_wait >= 0:
                self.land_wait -= dt
                if self.land_wait < 0:
                    self.land_wait = -2.0
                    self._after_drop()
        elif self.state == "round_end":
            if (self.state_t > 0.9 and self._skip()) or self.state_t > 3.6:
                if self.view is None or self._match_over():       # (the board of the last round stays up behind the results)
                    self._advance()
                else:
                    self._empty()
        elif self.state == "clear" and (self._skip() or self.state_t > (CLEAR_CALM if self.reduced_motion else CLEAR_TIME)):
            self._advance()

    def _slips(self) -> tuple[float, float]:
        """How often the CPU takes a worse column, and overlooks a four: a little careless when it leads, and careful when it doesn't."""
        cfg = self.cfg
        if not cfg["careless"]:
            return cfg["blunder"], cfg["miss"]
        more = cfg["careless"] * (self.wins[1] - self.wins[0])
        return clamp(cfg["blunder"] + more, 0.05, 0.8), clamp(cfg["miss"] + more, 0.03, 0.8)

    def _pause_button(self) -> bool:
        if self.view is not None and self.input.clicked(1) and self.view.hud.at(self.input.mouse_pos) == "pause":
            self.app.auto_pause()
            return True
        return False

    def _early(self) -> None:
        """A press that comes while the other side's disc still falls counts: it is yours to drop when the turn begins."""
        inp = self.input
        if not self.human_turn or (self.two_player and not (self.discs[-1].landed and self.state_t > 0.45)):      # (the second click of a double one is not the next player's)
            return
        if inp.clicked(1) and self._col_at(inp.mouse_pos) is not None:
            self.early = "press"
        for i in range(L.W):
            if inp.key_pressed(pygame.K_1 + i):
                self.early = i

    def _skip(self) -> bool:
        return self.input.pressed("confirm") or self.input.clicked(1)

    def _turn_update(self, dt: float):
        if self.human_turn:
            self._handle_input()
            return
        if self.cpu_move is not None:
            # the preview disc glides over the chosen column, then drops
            if abs(self.pv_x - col_x(self.cpu_move)) < 4 or self.state_t > self.think_t + 0.6:
                self._drop(self.cpu_move)
            return
        s = self.search
        self.think_t += dt
        if not s.done:
            s.step(THINKS * 1000 * min(dt, 0.05))
        # the preview disc drifts toward the move being considered, like a person hovering over options
        self.think_look -= dt
        if self.think_look <= 0 and s.best is not None and self.think_t > 0.2:
            self.sel = s.best
            self.think_look = 0.35
        if (s.done or self.think_t >= self.cfg["think"][1]) and self.think_t >= self.think_min:
            move = L.pick_move(s, self.rng, *self._slips())
            if not self.board.can_play(move):
                move = self.board.legal()[0]
            self.sel = self.cpu_move = move
            self.think_t = self.state_t

    # ------------------------------------------------------------------ drawing
    def _disc_draw(self, surf, d: Disc, ox: int, oy: int):
        sprite = art.disc_sprite(d.p, RADIUS)
        sy = 1.0
        k = d.squash * clamp(1 - (d.ty - d.y) / 24)         # squash only while touching the floor
        if k > 0.02 and not self.reduced_motion:
            sx, sy = 1 + 0.12 * k, 1 - 0.12 * k
            sprite = pygame.transform.smoothscale(sprite, (int(sprite.get_width() * sx), int(sprite.get_height() * sy)))
        dy = (1 - sy) * RADIUS * 0.9
        surf.blit(sprite, sprite.get_rect(center=(round(d.x + ox), round(d.y + dy + oy))))

    def _draw_preview(self, surf, ox, oy):
        b = self.board
        if self.state != "turn" or self.over:
            return
        player = b.to_move
        col = art.COLORS[player]
        bob = 0 if self.reduced_motion else 3 * math.sin(self.pv_t * 4)
        x, y = self.pv_x + ox, PREVIEW_Y + bob + oy
        if self.human_turn and b.can_play(self.sel):
            # a ghost disc shows exactly where the disc will land
            gx, gy = col_x(self.sel) + ox, row_y(b.height(self.sel)) + oy
            ghost = art.ghost_sprite(player, RADIUS, 90)
            surf.blit(ghost, ghost.get_rect(center=(round(gx), round(gy))))
        sprite = art.disc_sprite(player, RADIUS)
        draw.glow(surf, (x, y), 42, col, 0.3)
        surf.blit(sprite, sprite.get_rect(center=(round(x), round(y))))
        if not self.human_turn and self.cpu_move is None:
            # orbiting dots around the preview disc show the CPU is working
            for i in range(3):
                a = self.pv_t * 5 - i * 0.55
                draw.circle(surf, theme.mix(col, theme.WHITE, 0.55), (x + math.cos(a) * 40, y + math.sin(a) * 40), 4 - i)

    def _draw_column_band(self, surf, ox, oy):
        if self.state != "turn" or not self.human_turn or self.over:
            return
        col = art.COLORS[self.board.to_move]
        band = draw.cached(("fu_band", col), lambda: _band(col))
        surf.blit(band, (round(col_x(self.sel)) - band.get_width() // 2 + ox, BY - PAD + oy),
                  special_flags=pygame.BLEND_ADD)

    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        ox, oy = self.shake.offset
        ox, oy = int(ox), int(oy)
        self.draw_side_panels(surf, PLATE, self._side_stats())
        draw.shadow(surf, PLATE.move(ox, oy), 26, 24, (0, 10), 140)
        draw.round_rect(surf, PLATE.inflate(-8, -8).move(ox, oy), (9, 12, 30), 22)
        # discs fall in from above the plate and are only clipped at its bottom edge
        clip = surf.get_clip()
        surf.set_clip(pygame.Rect(0, 0, WIDTH, PLATE.bottom - PAD + 4 + oy))
        for d in self.discs:
            self._disc_draw(surf, d, ox, oy)
        surf.set_clip(clip)
        surf.blit(self.plate, (PLATE.x + ox, PLATE.y + oy))
        self._draw_column_band(surf, ox, oy)
        self._draw_win(surf, ox, oy)
        self._draw_preview(surf, ox, oy)
        self.draw_fx(surf)
        self._draw_hud(surf)

    def _draw_win(self, surf, ox, oy):
        if not self.line or self.state not in ("round_end", "match_end"):
            return
        col = art.COLORS[self.board.last_player]
        pulse = round(0.5 + 0.5 * math.sin(self.line_t * 7), 1)
        for c, r in self.line:
            x, y = col_x(c) + ox, row_y(r) + oy
            draw.glow(surf, (x, y), 44, col, 0.3 + 0.15 * pulse)
            draw.circle(surf, theme.WHITE, (x, y), RADIUS + 4 + pulse * 2, 3)
        lines = self.board.winning_lines()
        if lines:
            # one bright stroke runs through the first winning four
            cells = lines[0]
            k = out_cubic(clamp((self.line_t - 0.15) / 0.5))
            a = (col_x(cells[0][0]) + ox, row_y(cells[0][1]) + oy)
            e = (col_x(cells[-1][0]) + ox, row_y(cells[-1][1]) + oy)
            tip = (a[0] + (e[0] - a[0]) * k, a[1] + (e[1] - a[1]) * k)
            draw.line(surf, theme.WHITE, a, tip, 6)

    def _side_stats(self):
        return [("Round", f"{min(self.round, 99)}"), ("Discs", self.board.moves)]

    def _player_card(self, surf, p: int, rect: pygame.Rect):
        active = self.state == "turn" and self.board.to_move == p
        col = art.COLORS[p]
        # the active player's tile is simply a step lighter; no outline or halo
        hud.tile(surf, rect, color=theme.SURFACE_2 if active else theme.SURFACE)
        icon = art.disc_sprite(p, 16)
        surf.blit(icon, icon.get_rect(center=(rect.x + 34, rect.centery)))
        draw_vtext(surf, self._name(p), (rect.x + 66, rect.y + 20), 15, theme.TEXT, anchor="midleft", weight=1.15)
        for i in range(TO_WIN):
            cx, cy = rect.x + 72 + i * 22, rect.y + 43
            if i < self.wins[p]:
                draw.circle(surf, col, (cx, cy), 7)
            else:
                draw.circle(surf, theme.SURFACE_3, (cx, cy), 7, 2)

    def _draw_hud(self, surf):
        self._player_card(surf, 0, pygame.Rect(PLATE.x, 26, 200, 62))
        self._player_card(surf, 1, pygame.Rect(PLATE.right - 200, 26, 200, 62))
        mid = PLATE.centerx
        shown = f"Round {self.round} of {ROUNDS}" if self.round <= ROUNDS else "Decider round"
        draw_vtext(surf, shown, (mid, 46), 12, theme.TEXT_DIM, anchor="center", weight=1.05)
        draw_vtext(surf, f"First to {TO_WIN}", (mid, 68), 12, theme.TEXT_FAINT, anchor="center")
        text, color = self._status()
        big = self.state in ("round_end", "match_end", "serve")
        if text and big:
            hud.banner(surf, text, (mid, 118), size=20)
        elif text:
            # turn indicator: a small dot in the player's colour next to plain text
            w = measure(text, 16, 1.05)
            x0 = mid - (w + 22) // 2
            draw.circle(surf, color, (x0 + 5, 112), 5)
            draw_vtext(surf, text, (x0 + 22, 112), 16, theme.TEXT, anchor="midleft", weight=1.05)
        if self.state == "round_end" and self.state_t > 0.9:
            a = 0.55 + 0.45 * math.sin(self.time * 4)
            lab = "Space or click for results" if self._match_over() else "Space or click to continue"
            draw_text(surf, lab, (mid, PLATE.bottom + 24), 14, theme.TEXT_DIM, anchor="center", alpha=int(255 * a))
        elif not self.started and self.state in ("turn", "serve") and self.human_turn:
            hints = [("Arrows", "Choose"), ("Space", "Drop")]
            hud.keycaps(surf, hints, (mid - hud.keycaps_width(hints) // 2, PLATE.bottom + 24))

    def _status(self):
        if self.state in ("round_end", "clear", "match_end", "serve"):
            return self.banner
        p = self.board.to_move
        col = art.COLORS[p]
        if self.state == "drop":
            return "", col
        if self.human_turn:
            return (f"{self._name(p)}'s turn" if self.two_player else "Your turn"), col
        return "CPU thinking" + "." * (1 + int(self.time * 3) % 3), col


def _band(color) -> pygame.Surface:
    w, h = CELL, L.H * CELL + PAD * 2
    s = pygame.Surface((w, h))
    for x in range(w):
        k = 1 - abs(x - w / 2) / (w / 2)
        pygame.draw.line(s, tuple(int(ch * 0.16 * k) for ch in color), (x, 0), (x, h))
    return s

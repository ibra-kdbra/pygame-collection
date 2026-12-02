"""Patience gameplay: classic Klondike with draw-1 or draw-3.

Scoring (shown in the help text): waste to tableau +5, to foundation +10, tableau to foundation +10,
foundation back to tableau -15, turning a tableau card face up +5, recycling the waste -100 (Draw 1) or
-20 (Draw 3). Finishing adds a time bonus of 1500 minus 3 per second (never below zero).
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import damp
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_vtext, measure
from ..base import GameScene
from . import art
from .art import CARD_H as CH
from .art import CARD_W as CW
from .rules import (
    DealFinder,
    State,
    apply,
    auto_plan,
    best_target,
    has_progress,
    hint_moves,
    legal_moves,
    points_for,
    rank,
    suit,
)

ACCENT = theme.AMBER
COLX = [206 + i * 128 for i in range(7)]
TOP_Y = 96
TAB_Y = 270
BOTTOM = 708
FAN = 24
DOWN_GAP = 14
UP_GAP = 32
MIN_UP = 16
SUIT_NAMES = ["Spades", "Hearts", "Diamonds", "Clubs"]
RANK_NAMES = ["Ace", "2", "3", "4", "5", "6", "7", "8", "9", "10", "Jack", "Queen", "King"]
FELT = pygame.Rect(172, 80, 936, 640)


def fmt_time(t):
    t = int(t)
    return f"{t // 60}:{t % 60:02d}"


def card_name(c):
    return f"{RANK_NAMES[rank(c)]} of {SUIT_NAMES[suit(c)]}"


class Button:
    def __init__(self, rect, label, key, icon):
        self.rect = pygame.Rect(rect)
        self.label, self.key, self.icon = label, key, icon
        self.hover = 0.0
        self.press = 0.0
        self.enabled = True

    def draw(self, surf, active=False):
        r = self.rect
        bg = theme.mix(theme.SURFACE, theme.SURFACE_2, self.hover)
        if self.press > 0.5:
            bg = theme.mix(bg, ACCENT, 0.25)
        draw.round_rect(surf, r, (*bg, 235 if self.enabled else 130), 12, 1, ACCENT if (active or self.hover > 0.5) else theme.BORDER)
        tint = ACCENT if active else (theme.TEXT_DIM if self.enabled else theme.TEXT_FAINT)
        icons.draw_icon(surf, self.icon, (r.x + 22, r.centery), 18, tint)
        draw_vtext(surf, self.label, (r.x + 38, r.centery), 11, theme.TEXT if self.enabled else theme.TEXT_FAINT,
                   anchor="midleft", weight=1.0)
        kw = measure(self.key, 11, 1.0) + 12
        kr = pygame.Rect(0, 0, kw, 20)
        kr.midright = (r.right - 8, r.centery)
        draw.round_rect(surf, kr, theme.SURFACE_3, 6)
        draw_vtext(surf, self.key, kr.center, 11, theme.TEXT_DIM, anchor="center", weight=1.0)


class Bouncer:
    """A card in the win cascade."""

    __slots__ = ("card", "x", "y", "vx", "vy", "wait", "last")

    def __init__(self, card, x, y, wait):
        self.card = card
        self.x, self.y = x, y
        self.vx = random.choice((-1, 1)) * random.uniform(150, 420)
        self.vy = random.uniform(-620, -180)
        self.wait = wait
        self.last = (x, y)


class Patience(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.draw_n = 3 if mode == "Draw 3" else 1
        self.winnable = bool(self.data.get("winnable", True))
        self.backdrop = Backdrop(colors=(theme.AMBER, theme.TEAL, theme.VIOLET), blob_strength=0.15, seed=21)
        self.px = [COLX[0]] * 52
        self.py = [TOP_Y] * 52
        self.shown = [False] * 52
        self.flip = [-1.0] * 52
        self.delay = [0.0] * 52
        self.stamp = [0] * 52
        self.stamp_n = 0
        self.tgt: dict[int, tuple[float, int]] = {}
        self.faceup: dict[int, bool] = {}
        self.piles: dict = {}
        self.gaps = [UP_GAP] * 7
        self.ys: list[list[float]] = [[] for _ in range(7)]
        self.st = State.deal(list(range(52)), self.draw_n)
        self.history: list = []
        self.order: list[int] = list(range(52))
        self.phase = "shuffle"
        self.finder: DealFinder | None = None
        self.ready: list[int] | None = None
        self.ready_winnable = self.winnable
        self.ready_verified = False
        self.verified = False
        self.bg_finder: DealFinder | None = None
        self.moves = self.undos = 0
        self.clock = 0.0
        self.started = False
        self.drag = None
        self.held = None
        self.cursor = [1, 0, 0]          # row (0 top, 1 tableau), column, depth in the run
        self.hint = None
        self.hint_i = 0
        self.hint_t = 0.0
        self.auto: list | None = None
        self.auto_t = 0.0
        self.bouncers: list[Bouncer] = []
        self.trail: pygame.Surface | None = None
        self.win_t = 0.0
        self.deadlock = False
        self.confirm_new = 0.0
        self.shuffle_t = 0.0
        self.shake_cards: dict[int, float] = {}
        self.msg = ""
        self.msg_t = 0.0
        self.btns = {
            "undo": Button((24, 300, 148, 42), "UNDO", "U", "undo"),
            "hint": Button((24, 350, 148, 42), "HINT", "H", "bulb"),
            "new": Button((24, 400, 148, 42), "NEW", "N", "shuffle"),
            "win": Button((24, 450, 148, 42), "WINNABLE", "W", "check"),
        }
        self.app.audio.warm("swap", "drop", "pickup", "tick", "error", "win", "whoosh", "blip")
        self.app.audio.define("pt_flip", wave="noise", freq=2600, freq_end=900, duration=0.05, volume=0.16)
        self.app.audio.define("pt_deal", wave="triangle", freq=760, freq_end=520, duration=0.04, volume=0.18)
        self.begin_deal()

    # ------------------------------------------------------------------ dealing
    def begin_deal(self, order=None):
        self.phase = "shuffle"
        self.shuffle_t = 0.0
        self.hint = None
        self.auto = None
        self.bouncers = []
        self.trail = None
        self.drag = self.held = None
        self.deadlock = False
        if order is None and self.ready is not None and self.ready_winnable == self.winnable:
            order, self.ready = self.ready, None
            self.verified = self.ready_verified
        if order is not None:
            self.finder = None
            self._start(order)
        else:
            self.finder = DealFinder(self.draw_n, self.winnable, total_budget=1.6)

    def _start(self, order):
        self.order = list(order)
        self.st = State.deal(order, self.draw_n)
        self.history = []
        self.moves = self.undos = 0
        self.score = 0
        self.clock = 0.0
        self.started = False
        self.phase = "play"
        self.win_t = 0.0
        self.cursor = [1, 0, 0]
        # cards start stacked on the stock and fly out one at a time
        k = 0
        for r in range(7):
            for p in range(r, 7):
                c = self.st.tab[p][r]
                self.delay[c] = 0.12 + k * 0.032
                k += 1
        for c in range(52):
            self.px[c], self.py[c] = COLX[0], TOP_Y
            self.shown[c] = False
            self.flip[c] = -1.0
            if c in self.st.stock:
                self.delay[c] = 0.0
        self._layout()
        self.app.audio.play("whoosh", 0.4, pitch=1.2)
        self.floaters.add(WIDTH // 2, TAB_Y - 30, "DRAW 3" if self.draw_n == 3 else "DRAW 1", theme.TEXT_DIM, 14, 1.2, 16)

    def _next_deal_in_background(self, budget):
        if self.ready is not None and self.ready_winnable == self.winnable:
            return
        if self.bg_finder is None or self.bg_finder.winnable != self.winnable:
            self.bg_finder = DealFinder(self.draw_n, self.winnable, total_budget=6.0)
        if self.bg_finder.step(budget):
            self.ready = self.bg_finder.deal
            self.ready_verified = self.bg_finder.verified
            self.ready_winnable = self.winnable
            self.bg_finder = None

    # ------------------------------------------------------------------ layout
    def _layout(self):
        st = self.st
        tgt, up = {}, {}
        for c in st.stock:
            tgt[c] = (COLX[0], TOP_Y)
            up[c] = False
        n = len(st.waste)
        fan = min(self.draw_n, n)
        for k, c in enumerate(st.waste):
            depth = n - 1 - k
            off = (fan - 1 - depth) * FAN if depth < fan else 0
            tgt[c] = (COLX[1] + off, TOP_Y)
            up[c] = True
        for s in range(4):
            for r in range(st.found[s]):
                c = s * 13 + r
                tgt[c] = (COLX[3 + s], TOP_Y)
                up[c] = True
        avail = BOTTOM - TAB_Y - CH
        for i, p in enumerate(st.tab):
            nd = st.down[i]
            nu = len(p) - nd
            gap = UP_GAP
            if nu > 1:
                need = nd * DOWN_GAP + (nu - 1) * UP_GAP
                if need > avail:
                    gap = max(MIN_UP, (avail - nd * DOWN_GAP) / (nu - 1))
            self.gaps[i] = gap
            y = TAB_Y
            ys = []
            for k, c in enumerate(p):
                tgt[c] = (COLX[i], y)
                up[c] = k >= nd
                ys.append(y)
                y += DOWN_GAP if k < nd else gap
            self.ys[i] = ys
        self.tgt, self.faceup = tgt, up
        self.hint = None             # any layout change makes a shown hint stale

    def _fly(self, cards):
        for c in cards:
            self.stamp_n += 1
            self.stamp[c] = self.stamp_n

    # ------------------------------------------------------------------ rectangles
    def _slot_rect(self, pile):
        kind, i = pile
        if kind == "s":
            return pygame.Rect(COLX[0], TOP_Y, CW, CH)
        if kind == "w":
            return pygame.Rect(COLX[1], TOP_Y, CW + FAN * (self.draw_n - 1), CH)
        if kind == "f":
            return pygame.Rect(COLX[3 + i], TOP_Y, CW, CH)
        # tableau: the rect where the next card would land
        ys = self.ys[i]
        if not ys:
            return pygame.Rect(COLX[i], TAB_Y, CW, CH)
        last = ys[-1]
        return pygame.Rect(COLX[i], last, CW, CH)

    def _run_rect(self, i, k):
        """Rect covering the cards of tableau pile i from index k to the end."""
        ys = self.ys[i]
        return pygame.Rect(COLX[i], ys[k], CW, ys[-1] + CH - ys[k])

    def _source_at(self, p):
        """(source, cards) under the pointer, or (None, None). source: ("w",), ("f", s) or ("t", i, k)."""
        st = self.st
        # waste top
        if st.waste:
            c = st.waste[-1]
            x, y = self.tgt[c]
            if pygame.Rect(x, y, CW, CH).collidepoint(p):
                return ("w",), [c]
        for s in range(4):
            if st.found[s] and pygame.Rect(COLX[3 + s], TOP_Y, CW, CH).collidepoint(p):
                return ("f", s), [s * 13 + st.found[s] - 1]
        for i, pile in enumerate(st.tab):
            ys = self.ys[i]
            for k in range(len(pile) - 1, st.down[i] - 1, -1):
                h = CH if k == len(pile) - 1 else self.gaps[i]
                if pygame.Rect(COLX[i], ys[k], CW, h).collidepoint(p):
                    return ("t", i, k), pile[k:]
        return None, None

    # ------------------------------------------------------------------ moves
    def _cards_of(self, move):
        st = self.st
        kind = move[0]
        if kind == "w2f" or kind == "w2t":
            return [st.waste[-1]]
        if kind == "t2f":
            return [st.tab[move[1]][-1]]
        if kind == "t2t":
            return st.tab[move[1]][move[2]:]
        if kind == "f2t":
            return [move[1] * 13 + st.found[move[1]] - 1]
        return []

    def do_move(self, move):
        st = self.st
        cards = self._cards_of(move)
        gain = points_for(st, move, None)
        revealed = False
        if move[0] in ("t2f", "t2t"):
            i = move[1]
            k = len(st.tab[i]) - len(cards)
            revealed = k > 0 and st.down[i] == k
        self.history.append((st.snapshot(), self.score, self.moves))
        self.st = apply(st, move)
        self.moves += 1
        self.started = True
        self.score = max(0, self.score + gain)
        self._layout()
        self._fly(cards)
        self._effects(move, cards, gain, revealed)
        self.hint = None
        self.deadlock = False
        if self.st.won:
            self._win()
        else:
            self._maybe_auto()
            if self.auto is None and not has_progress(self.st):
                self.deadlock = True
                self.app.audio.play("lose", 0.25, pitch=1.4)

    def _effects(self, move, cards, gain, revealed):
        audio = self.app.audio
        kind = move[0]
        if kind in ("draw", "recycle"):
            return
        if kind in ("w2f", "t2f"):
            c = cards[0]
            x, y = COLX[3 + suit(c)] + CW / 2, TOP_Y + CH / 2
            audio.play("pickup", 0.55, pitch=0.85 + 0.05 * rank(c), cooldown=0.03)
            self.particles.emit(x, y, 10, theme.AMBER, speed=(60, 220), life=(0.3, 0.7), size=(2, 4), drag=3,
                                kind="square", spin=(-300, 300), colors=[theme.AMBER, theme.WHITE, theme.CYAN])
            if gain:
                self.floaters.add(x, y - 40, f"+{gain}", theme.AMBER, 18, 0.8, 34)
        else:
            audio.play("drop", 0.4, pitch=0.9 + 0.2 * random.random(), cooldown=0.03)
            if gain > 0:
                x, y = self.tgt[cards[0]]
                self.floaters.add(x + CW / 2, y + 20, f"+{gain}", theme.TEXT, 16, 0.7, 28)
        if revealed:
            audio.play("pt_flip", 0.8, pitch=1.0, cooldown=0.02)

    def draw_from_stock(self):
        st = self.st
        if self.phase != "play":
            return
        if st.stock:
            move = ("draw",)
            n = min(self.draw_n, len(st.stock))
            cards = st.stock[-n:][::-1]
            self.history.append((st.snapshot(), self.score, self.moves))
            self.st = apply(st, move)
            self.moves += 1
            self.started = True
            self._layout()
            self._fly(cards)
            self.app.audio.play("pt_flip", 0.9, pitch=1.0 + 0.1 * random.random())
            self.app.audio.play("swap", 0.25, pitch=1.5, cooldown=0.05)
        elif st.waste:
            penalty = 100 if self.draw_n == 1 else 20
            self.history.append((st.snapshot(), self.score, self.moves))
            self.st = apply(st, ("recycle",))
            self.moves += 1
            self.started = True
            self.score = max(0, self.score - penalty)
            self._layout()
            self._fly(list(self.st.stock))
            self.app.audio.play("whoosh", 0.35, pitch=0.8)
            self.floaters.add(COLX[0] + CW / 2, TOP_Y + CH + 18, f"-{penalty}", theme.RED, 16, 0.8, 22)
        else:
            self.app.audio.play("error", 0.2, pitch=1.4, cooldown=0.2)
            return
        self.hint = None
        self.deadlock = False
        if not has_progress(self.st):
            self.deadlock = True

    def undo(self):
        if not self.history or self.phase != "play" or self.auto is not None:
            self.app.audio.play("error", 0.2, pitch=1.4, cooldown=0.15)
            return
        snap, score, moves = self.history.pop()
        old = dict(self.tgt)
        self.st = State.restore(snap, self.draw_n)
        self.score, self.moves = score, moves
        self.undos += 1
        self._layout()
        moved = [c for c in range(52) if old.get(c) != self.tgt.get(c)]
        self._fly(moved)
        self.hint = None
        self.deadlock = False
        self.drag = self.held = None
        self.app.audio.play("swap", 0.5, pitch=0.8, cooldown=0.03)

    # ------------------------------------------------------------------ auto-complete and win
    def _maybe_auto(self):
        if self.auto is not None or not self.st.all_face_up or self.st.won:
            return
        plan = auto_plan(self.st)
        if plan:
            self.auto = plan
            self.auto_t = 0.35
            self.app.audio.play("powerup", 0.5)
            self.floaters.add(WIDTH // 2, TAB_Y - 30, "AUTO-COMPLETE", theme.AMBER, 22, 1.4, 20)

    def _win(self):
        self.phase = "won"
        self.auto = None
        bonus = max(0, int(1500 - 3 * self.clock))
        self.score += bonus
        self.win_t = 0.0
        # kings first, so the cascade reads like a fountain
        order = sorted(range(52), key=lambda c: (-rank(c), suit(c)))
        for n, c in enumerate(order):
            self.bouncers.append(Bouncer(c, COLX[3 + suit(c)], TOP_Y, 0.4 + n * 0.1))
        self.trail = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.app.audio.play("win", 0.8)
        self.flash.trigger(theme.AMBER, 0.2)
        stats = [("Time", fmt_time(self.clock)), ("Moves", self.moves), ("Undos", self.undos), ("Time bonus", bonus)]
        mode = "Draw 3" if self.draw_n == 3 else "Draw 1"
        self.game_over(self.score, won=True, title="Deal cleared", subtitle=f"{mode}  ·  all 52 cards home", stats=stats,
                       delay=4.2)

    # ------------------------------------------------------------------ hints
    def show_hint(self):
        if self.phase != "play" or self.auto is not None:
            return
        moves = hint_moves(self.st)
        if moves:
            self.hint_i = (self.hint_i + 1) % len(moves) if self.hint else 0
            move = moves[self.hint_i % len(moves)]
        elif self.st.stock or self.st.waste:
            move = ("draw",) if self.st.stock else ("recycle",)
        else:
            self.msg, self.msg_t = "NO MOVES LEFT", 2.0
            self.app.audio.play("error", 0.3)
            return
        self.hint = move
        self.hint_t = 4.0
        self.app.audio.play("blip", 0.5, pitch=1.2)

    def hint_text(self, move):
        st = self.st
        kind = move[0]
        if kind == "draw":
            return "DRAW FROM THE STOCK"
        if kind == "recycle":
            return "TURN THE WASTE OVER"
        cards = self._cards_of(move)
        name = card_name(cards[0])
        if kind in ("w2f", "t2f"):
            return f"{name} GOES UP TO THE FOUNDATION"
        if kind == "f2t":
            return f"{name} CAN COME BACK DOWN"
        dest = st.tab[move[3]] if kind == "t2t" else st.tab[move[1]]
        where = f"ONTO {card_name(dest[-1])}" if dest else "INTO THE EMPTY COLUMN"
        return f"{name} {where}"

    def _hint_rects(self):
        move = self.hint
        st = self.st
        kind = move[0]
        if kind == "draw" or kind == "recycle":
            return [self._slot_rect(("s", 0))], None
        if kind in ("w2f", "w2t"):
            c = st.waste[-1]
            x, y = self.tgt[c]
            src = [pygame.Rect(x, y, CW, CH)]
        elif kind == "t2f":
            i = move[1]
            src = [self._run_rect(i, len(st.tab[i]) - 1)]
        elif kind == "t2t":
            src = [self._run_rect(move[1], move[2])]
        else:
            src = [self._slot_rect(("f", move[1]))]
        if kind in ("w2f", "t2f"):
            c = self._cards_of(move)[0]
            dst = self._slot_rect(("f", suit(c)))
        elif kind == "t2t":
            dst = self._slot_rect(("t", move[3]))
        elif kind == "w2t":
            dst = self._slot_rect(("t", move[1]))
        else:
            dst = self._slot_rect(("t", move[2]))
        return src, dst

    # ------------------------------------------------------------------ input
    def _press_button(self, name):
        self.app.audio.play("click", 0.5)
        if name == "undo":
            self.undo()
        elif name == "hint":
            self.show_hint()
        elif name == "new":
            self._new_deal_request()
        elif name == "win":
            self.winnable = not self.winnable
            self.data["winnable"] = self.winnable
            self.save()
            self.ready = None
            self.bg_finder = None
            self.msg, self.msg_t = ("NEXT DEALS ARE CHECKED WINNABLE" if self.winnable else "NEXT DEALS ARE RANDOM"), 2.2

    def _new_deal_request(self):
        if not self.started or self.phase != "play" or self.confirm_new > 0:
            self.confirm_new = 0.0
            self.begin_deal()
            return
        self.confirm_new = 2.5
        self.msg, self.msg_t = "PRESS NEW DEAL AGAIN TO CONFIRM", 2.5

    def _mouse(self, dt):
        inp = self.input
        for b in self.btns.values():
            inside = b.rect.collidepoint(inp.mouse_pos)
            b.hover = damp(b.hover, 1.0 if inside and inp.last_device == "mouse" else 0.0, 16, dt)
            b.press = damp(b.press, 0.0, 12, dt)
        self.btns["undo"].enabled = bool(self.history) and self.auto is None
        self.btns["win"].icon = "check" if self.winnable else "close"
        if self.phase != "play" or self.auto is not None:
            return
        pos = inp.mouse_pos
        if inp.clicked(1):
            for name, b in self.btns.items():
                if b.rect.collidepoint(pos):
                    b.press = 1.0
                    self._press_button(name)
                    return
            self.held = None
            if self._slot_rect(("s", 0)).collidepoint(pos):
                self.draw_from_stock()
                return
            src, cards = self._source_at(pos)
            if src is not None:
                x, y = self.tgt[cards[0]]
                self.drag = {"src": src, "cards": cards, "grab": (pos[0] - x, pos[1] - y), "press": pos, "moved": False}
                self.app.audio.play("tick", 0.25, pitch=1.3)
        if self.drag is not None:
            d = self.drag
            if not d["moved"] and math.dist(pos, d["press"]) > 8 and inp.mouse_down(1):
                d["moved"] = True
                self._fly(d["cards"])
            if inp.mouse_up(1) or not inp.mouse_down(1):
                self._release(d, pos)
                self.drag = None

    def _release(self, d, pos):
        src, cards = d["src"], d["cards"]
        if not d["moved"]:
            move = best_target(self.st, src)
            if move is not None:
                self.do_move(move)
            else:
                self._reject(cards)
            return
        move = self._drop_move(d, pos)
        if move is not None:
            self.do_move(move)
        else:
            self._reject(cards, quiet=True)
            self._fly(cards)

    def _reject(self, cards, quiet=False):
        for c in cards:
            self.shake_cards[c] = 0.3
        if not quiet:
            self.app.audio.play("error", 0.3, pitch=1.1, cooldown=0.1)
        else:
            self.app.audio.play("back", 0.25, cooldown=0.1)

    def _drop_move(self, d, pos):
        """The legal move whose destination overlaps the dragged cards the most."""
        src, cards = d["src"], d["cards"]
        gx, gy = d["grab"]
        gap = self.gaps[src[1]] if src[0] == "t" else UP_GAP
        rect = pygame.Rect(pos[0] - gx, pos[1] - gy, CW, CH + gap * (len(cards) - 1))
        best, best_area = None, 1400
        for m in legal_moves(self.st, with_foundation_back=True):
            if not self._same_source(m, src, cards):
                continue
            dest = self._dest_pile(m, cards)
            area = self._overlap(rect, self._slot_rect(dest))
            if area > best_area:
                best, best_area = m, area
        return best

    def _same_source(self, m, src, cards):
        kind = m[0]
        if src[0] == "w":
            return kind in ("w2f", "w2t")
        if src[0] == "f":
            return kind == "f2t" and m[1] == src[1]
        return kind in ("t2f", "t2t") and m[1] == src[1] and (kind == "t2f" or m[2] == src[2])

    @staticmethod
    def _dest_pile(m, cards):
        kind = m[0]
        if kind in ("w2f", "t2f"):
            return ("f", suit(cards[0]))
        if kind == "t2t":
            return ("t", m[3])
        if kind == "w2t":
            return ("t", m[1])
        return ("t", m[2])

    @staticmethod
    def _overlap(a, b):
        r = a.clip(b)
        return r.w * r.h

    # ------------------------------------------------------------------ keyboard
    def _cursor_pile(self):
        row, col = self.cursor[0], self.cursor[1]
        if row == 1:
            return ("t", col)
        return {0: ("s", 0), 1: ("w", 0)}.get(col, ("f", col - 3))

    def _run_len(self, col):
        return len(self.st.tab[col]) - self.st.down[col]

    def _keyboard(self, dt):
        inp = self.input
        if self.phase != "play" or self.auto is not None:
            return
        row, col, depth = self.cursor
        moved = False
        if inp.nav("left"):
            col = (col - 1) % 7
            if row == 0 and col == 2:
                col = 1
            moved = True
        elif inp.nav("right"):
            col = (col + 1) % 7
            if row == 0 and col == 2:
                col = 3
            moved = True
        elif inp.nav("up"):
            if row == 1 and depth < self._run_len(col) - 1:
                depth += 1
            elif row == 1:
                row, depth = 0, 0
                if col == 2:
                    col = 1
            moved = True
        elif inp.nav("down"):
            if row == 1 and depth > 0:
                depth -= 1
            elif row == 0:
                row, depth = 1, 0
            moved = True
        if moved:
            if row == 1 and (depth > max(0, self._run_len(col) - 1) or col != self.cursor[1]):
                depth = 0
            self.cursor = [row, col, depth]
            self.app.audio.play("tick", 0.3, pitch=1.4, cooldown=0.03)
        if inp.key_pressed(pygame.K_SPACE):
            self.draw_from_stock()
            return
        if inp.pressed("restart"):
            self.begin_deal(self.order)
            return
        if inp.key_pressed(pygame.K_h):
            self.show_hint()
        if inp.key_pressed(pygame.K_u) or inp.key_pressed(pygame.K_z) or inp.key_pressed(pygame.K_BACKSPACE):
            if self.held is not None:
                self.held = None
                self.app.audio.play("back", 0.3)
            else:
                self.undo()
        if inp.key_pressed(pygame.K_n):
            self._new_deal_request()
        if inp.key_pressed(pygame.K_w):
            self._press_button("win")
        if inp.pressed("action2") or inp.key_pressed(pygame.K_x):
            self._kb_auto()
        if inp.pressed("confirm") and not inp.key_pressed(pygame.K_SPACE):
            self._kb_enter()

    def _cursor_source(self):
        row, col, depth = self.cursor
        st = self.st
        if row == 1:
            n = len(st.tab[col])
            if n - st.down[col] <= 0:
                return None, None
            k = n - 1 - min(depth, n - st.down[col] - 1)
            return ("t", col, k), st.tab[col][k:]
        if col == 1 and st.waste:
            return ("w",), [st.waste[-1]]
        if col >= 3 and st.found[col - 3]:
            s = col - 3
            return ("f", s), [s * 13 + st.found[s] - 1]
        return None, None

    def _kb_auto(self):
        src, cards = self._cursor_source()
        if src is None:
            self.app.audio.play("error", 0.25, pitch=1.3, cooldown=0.1)
            return
        move = best_target(self.st, src)
        if move is None:
            self._reject(cards)
        else:
            self.do_move(move)

    def _kb_enter(self):
        row, col, depth = self.cursor
        if self.held is None:
            if row == 0 and col == 0:
                self.draw_from_stock()
                return
            src, cards = self._cursor_source()
            if src is None:
                self.app.audio.play("error", 0.25, pitch=1.3, cooldown=0.1)
                return
            self.held = {"src": src, "cards": cards}
            self._fly(cards)
            self.app.audio.play("tick", 0.4, pitch=1.2)
            return
        held = self.held
        src, cards = held["src"], held["cards"]
        dest = self._cursor_pile()
        same = (src[0] == "t" and dest == ("t", src[1])) or (src[0] == "w" and dest == ("w", 0)) or \
               (src[0] == "f" and dest == ("f", src[1]))
        if same:
            self.held = None
            self.app.audio.play("back", 0.3)
            return
        for m in legal_moves(self.st, with_foundation_back=True):
            if self._same_source(m, src, cards) and self._dest_pile(m, cards) == dest:
                self.held = None
                self.do_move(m)
                return
        self._reject(cards)

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        self.msg_t = max(0.0, self.msg_t - dt)
        self.confirm_new = max(0.0, self.confirm_new - dt)
        if self.hint is not None:
            self.hint_t -= dt
            if self.hint_t <= 0:
                self.hint = None
        if self.phase == "shuffle":
            self.shuffle_t += dt
            if self.finder is not None and self.finder.step(0.008) and self.shuffle_t > 0.45:
                order = self.finder.deal
                self.verified = self.finder.verified
                self.finder = None
                self._start(order)
        elif self.phase == "play":
            if self.started and self.auto is None:
                self.clock += dt
            self._mouse(dt)
            self._keyboard(dt)
            self._update_auto(dt)
            if all(d <= 0 for d in self.delay):
                self._next_deal_in_background(0.001)
        self._update_cards(dt)
        self._update_bouncers(dt)
        for c in list(self.shake_cards):
            self.shake_cards[c] -= dt
            if self.shake_cards[c] <= 0:
                del self.shake_cards[c]

    def _update_auto(self, dt):
        if self.auto is None:
            return
        self.auto_t -= dt
        if self.auto_t <= 0 and self.auto:
            move = self.auto.pop(0)
            self.auto_t = 0.11
            self.do_move(move)
        if self.phase == "play" and self.auto is not None and not self.auto:
            self.auto = None

    def _update_cards(self, dt):
        mx, my = self.input.mouse_pos
        dragging = self.drag if (self.drag and self.drag["moved"]) else None
        dragged = {}
        if dragging:
            gx, gy = dragging["grab"]
            gap = self.gaps[dragging["src"][1]] if dragging["src"][0] == "t" else UP_GAP
            for k, c in enumerate(dragging["cards"]):
                dragged[c] = (mx - gx, my - gy + k * gap)
        held = {}
        if self.held:
            row, col, _ = self.cursor
            dest = self._cursor_pile()
            r = self._slot_rect(dest)
            for k, c in enumerate(self.held["cards"]):
                # lift the held run over the cursor pile; sit below the last card of a non-empty column
                below = CH * 0.18 if dest[0] == "t" and self.ys[dest[1]] else 0
                held[c] = (r.x + 8, r.y + 10 + k * UP_GAP + below)
        for c in range(52):
            if self.delay[c] > 0:
                self.delay[c] -= dt
                if self.delay[c] <= 0:
                    self.app.audio.play("pt_deal", 0.5, pitch=0.9 + 0.3 * random.random(), cooldown=0.03)
                    self._fly([c])
                continue
            tx, ty = dragged.get(c) or held.get(c) or self.tgt.get(c, (COLX[0], TOP_Y))
            rate = 30 if c in dragged else 17
            self.px[c] = damp(self.px[c], tx, rate, dt)
            self.py[c] = damp(self.py[c], ty, rate, dt)
            if abs(self.px[c] - tx) < 0.4 and abs(self.py[c] - ty) < 0.4:
                self.px[c], self.py[c] = tx, ty
            want = self.faceup.get(c, False)
            if self.flip[c] >= 0:
                self.flip[c] += dt / 0.22
                if self.flip[c] >= 0.5 and self.shown[c] != want:
                    self.shown[c] = want
                if self.flip[c] >= 1.0:
                    self.flip[c] = -1.0
            elif self.shown[c] != want:
                self.flip[c] = 0.0

    def _update_bouncers(self, dt):
        if self.phase != "won":
            return
        self.win_t += dt
        keep = []
        floor = HEIGHT - CH - 4
        for b in self.bouncers:
            if b.wait > 0:
                b.wait -= dt
                keep.append(b)
                continue
            b.vy += 1900 * dt
            b.x += b.vx * dt
            b.y += b.vy * dt
            if b.y > floor:
                b.y = floor
                b.vy = -b.vy * 0.74
                if abs(b.vy) < 90:
                    b.vy = -random.uniform(300, 520)
                self.app.audio.play("bounce", 0.12, pitch=0.8 + 0.4 * random.random(), cooldown=0.05)
            if -CW < b.x < WIDTH + CW:
                keep.append(b)
        self.bouncers = keep

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        ox, oy = self.shake.offset
        self._draw_table(surf, ox, oy)
        if self.phase == "shuffle":
            self._draw_shuffle(surf)
        elif self.phase == "won":
            self._draw_cascade(surf)
        else:
            self._draw_cards(surf, ox, oy)
            self._draw_overlays(surf, ox, oy)
        self.draw_fx(surf)
        self._draw_hud(surf)

    def _draw_table(self, surf, ox, oy):
        fr = FELT.move(ox, oy)
        draw.shadow(surf, fr, 26, 28, (0, 12), 140)
        draw.round_rect(surf, fr, (22, 66, 58), 26, 2, (46, 110, 96))
        surf.blit(draw.cached(("pt_felt", fr.size), lambda: _felt(fr.size)), fr.topleft)
        # empty slots
        surf.blit(art.slot(symbol="recycle" if (not self.st.stock and self.phase == "play") else None),
                  (COLX[0] + ox, TOP_Y + oy))
        surf.blit(art.slot(), (COLX[1] + ox, TOP_Y + oy))
        for s in range(4):
            surf.blit(art.slot(symbol=s), (COLX[3 + s] + ox, TOP_Y + oy))
        for i in range(7):
            surf.blit(art.slot(symbol="K"), (COLX[i] + ox, TAB_Y + oy))

    def _draw_shuffle(self, surf):
        t = self.shuffle_t
        back = art.card_back()
        cx, cy = COLX[3] + CW // 2, TAB_Y + 70
        for k in range(6):
            a = math.sin(t * 7 + k * 1.3) * 26
            x = cx - CW // 2 + a * (1 if k % 2 else -1) * min(1.0, t * 3)
            surf.blit(back, (x, cy - CH // 2 + k * 3))
        n = int(t * 4) % 4
        draw_vtext(surf, "SHUFFLING" + "." * n, (cx, cy + CH // 2 + 40), 16, theme.TEXT, anchor="center", weight=1.0)
        label = "CHECKING THE DEAL CAN BE WON" if self.winnable else "DEALING"
        draw_vtext(surf, label, (cx, cy + CH // 2 + 66), 11, theme.TEXT_DIM, anchor="center")

    def _blit_card(self, surf, c, x, y, lift=0.0):
        f = self.flip[c]
        if f >= 0:
            k = abs(math.cos(f * math.pi))
            img = art.card_face(c) if self.shown[c] else art.card_back()
            w = max(2, int(CW * k))
            if w < CW:
                img = pygame.transform.smoothscale(img, (w, CH))
            surf.blit(img, (x + (CW - w) / 2, y - lift))
            return
        img = art.card_face(c) if self.shown[c] else art.card_back()
        if c in self.shake_cards:
            x += math.sin(self.shake_cards[c] * 70) * 5
        surf.blit(img, (x, y - lift))

    def _in_flight(self, c):
        return (abs(self.px[c] - self.tgt[c][0]) > 1.5 or abs(self.py[c] - self.tgt[c][1]) > 1.5 or self.flip[c] >= 0
                or (self.drag is not None and self.drag["moved"] and c in self.drag["cards"])
                or (self.held is not None and c in self.held["cards"]))

    def _draw_cards(self, surf, ox, oy):
        st = self.st
        flying = []
        back = art.card_back()
        # the stock stack: cards still waiting to be dealt count as part of it
        waiting = sum(1 for c in range(52) if self.delay[c] > 0) + len(st.stock)
        if waiting:
            for k in range(min(3, 1 + waiting // 12)):
                surf.blit(back, (COLX[0] + ox - k * 0.0, TOP_Y + oy - k * 2))
        base = []
        for c in range(52):
            if self.delay[c] > 0:
                continue
            if self._in_flight(c):
                flying.append(c)
            else:
                base.append(c)
        # base cards in pile order so overlaps stack correctly
        order = []
        for k, c in enumerate(st.stock):
            if k == len(st.stock) - 1:
                order.append(c)
        n = len(st.waste)
        order += st.waste[max(0, n - self.draw_n - 1):]
        for s in range(4):
            for r in range(max(0, st.found[s] - 2), st.found[s]):
                order.append(s * 13 + r)
        for pile in st.tab:
            order += pile
        inflight = set(flying)
        for c in order:
            if c in inflight or self.delay[c] > 0:
                continue
            if c in st.stock:
                continue                      # the stack above already shows it
            self._blit_card(surf, c, self.px[c] + ox, self.py[c] + oy)
        flying.sort(key=lambda c: self.stamp[c])
        dragged = set(self.drag["cards"]) if self.drag and self.drag["moved"] else set()
        dragged |= set(self.held["cards"]) if self.held else set()
        top = [c for c in flying if c not in dragged]
        top += [c for c in flying if c in dragged]
        for c in top:
            lift = 0.0
            if c in dragged:
                lift = 6.0
                r = pygame.Rect(self.px[c] + ox, self.py[c] + oy, CW, CH)
                draw.shadow(surf, r, 9, 12, (0, 10), 110)
            self._blit_card(surf, c, self.px[c] + ox, self.py[c] + oy, lift)

    def _draw_overlays(self, surf, ox, oy):
        pulse = 0.5 + 0.5 * math.sin(self.time * 6)
        if self.hint is not None:
            src, dst = self._hint_rects()
            for r in src:
                draw.outline_rect(surf, r.inflate(8, 8).move(ox, oy), (*theme.CYAN, int(160 + 90 * pulse)), 12, 3)
            if dst is not None:
                draw.outline_rect(surf, dst.inflate(8, 8).move(ox, oy), (*theme.GREEN, int(150 + 90 * pulse)), 12, 3)
            text = self.hint_text(self.hint)
            w = measure(text, 13, 1.0) + 40
            pill = pygame.Rect(0, 0, w, 32)
            pill.center = (WIDTH // 2, TAB_Y - 16)
            draw.round_rect(surf, pill, (*theme.SURFACE, 235), 16, 1, theme.CYAN)
            icons.draw_icon(surf, "bulb", (pill.x + 18, pill.centery), 16, theme.CYAN)
            draw_vtext(surf, text, (pill.x + 32, pill.centery), 13, theme.TEXT, anchor="midleft", weight=1.0)
        # keyboard cursor
        if self.input.last_device in ("keyboard", "gamepad") and self.auto is None:
            r = self._cursor_rect()
            a = int(170 + 85 * pulse)
            draw.outline_rect(surf, r.inflate(10, 10).move(ox, oy), (*ACCENT, a), 14, 3)
            icons.draw_icon(surf, "chevron_down", (r.centerx + ox, r.y - 12 + oy - 2 * pulse), 18, ACCENT, 3.0)
            if self.held is not None:
                legal = self._held_legal()
                col = theme.GREEN if legal else theme.RED
                draw.outline_rect(surf, r.inflate(16, 16).move(ox, oy), (*col, 200), 16, 2)
        if self.msg_t > 0 and self.msg:
            w = measure(self.msg, 13, 1.0) + 40
            pill = pygame.Rect(0, 0, w, 32)
            pill.center = (WIDTH // 2, TAB_Y - 16)
            draw.round_rect(surf, pill, (*theme.SURFACE, 235), 16, 1, ACCENT)
            draw_vtext(surf, self.msg, pill.center, 13, theme.TEXT, anchor="center", weight=1.0)
        if self.deadlock and self.auto is None:
            pill = pygame.Rect(0, 0, 520, 40)
            pill.center = (WIDTH // 2, TAB_Y - 16)
            draw.round_rect(surf, pill, (*theme.SURFACE, 240), 20, 1, theme.RED)
            draw_vtext(surf, "NO MOVES LEFT  ·  UNDO OR DEAL AGAIN", pill.center, 13, theme.TEXT, anchor="center", weight=1.0)

    def _held_legal(self):
        if self.held is None:
            return False
        src, cards = self.held["src"], self.held["cards"]
        dest = self._cursor_pile()
        for m in legal_moves(self.st, with_foundation_back=True):
            if self._same_source(m, src, cards) and self._dest_pile(m, cards) == dest:
                return True
        return False

    def _cursor_rect(self):
        row, col, depth = self.cursor
        if row == 1:
            pile = self.st.tab[col]
            if not pile:
                return self._slot_rect(("t", col))
            run = self._run_len(col)
            k = len(pile) - 1 - min(depth, max(0, run - 1))
            return self._run_rect(col, k)
        return self._slot_rect({0: ("s", 0), 1: ("w", 0)}.get(col, ("f", max(0, col - 3))))

    def _draw_cascade(self, surf):
        trail = self.trail
        for b in self.bouncers:
            if b.wait > 0:
                continue
            if math.dist(b.last, (b.x, b.y)) > 24:
                trail.blit(art.card_face(b.card), (b.x, b.y))
                b.last = (b.x, b.y)
        surf.blit(trail, (0, 0))
        for b in self.bouncers:
            if b.wait <= 0:
                surf.blit(art.card_face(b.card), (b.x, b.y))
        # cards that have not launched yet stay on their foundations
        for b in self.bouncers:
            if b.wait > 0:
                surf.blit(art.card_face(b.card), (COLX[3 + suit(b.card)], TOP_Y))

    # ------------------------------------------------------------------ HUD
    def _chip(self, surf, rect, label, value):
        draw.round_rect(surf, rect, (*theme.SURFACE, 215), 12, 1, (*theme.BORDER, 220))
        draw_vtext(surf, label.upper(), (rect.centerx, rect.y + 15), 11, theme.TEXT_DIM, anchor="center")
        draw_vtext(surf, str(value), (rect.centerx, rect.y + 36), 20, theme.TEXT, anchor="center", weight=1.05)

    def _draw_hud(self, surf):
        mode = "DRAW 3" if self.draw_n == 3 else "DRAW 1"
        draw_vtext(surf, f"PATIENCE  ·  {mode}", (28, 28), 16, theme.TEXT, weight=1.05, glow=ACCENT, glow_strength=0.3)
        note = "DEAL CHECKED: IT CAN BE WON" if self.verified else "RANDOM DEAL"
        draw_vtext(surf, note, (28, 54), 11, theme.TEXT_FAINT)
        self.draw_score(surf, self.score, center=(WIDTH // 2, 40), size=32, label=None)
        draw_vtext(surf, "SCORE", (WIDTH // 2 + 92, 40), 11, theme.TEXT_DIM, anchor="midleft")
        if self.best is not None:
            draw_vtext(surf, f"BEST {self.best:,}", (WIDTH - 28, 28), 13, theme.TEXT_DIM, anchor="topright")
        # left buttons and hints
        for name, b in self.btns.items():
            b.draw(surf, active=(name == "hint" and self.hint is not None) or (name == "win" and self.winnable))
        # right stats
        x = 1126
        stats = [("Time", fmt_time(self.clock)), ("Moves", self.moves), ("Undos", self.undos)]
        for i, (label, value) in enumerate(stats):
            self._chip(surf, pygame.Rect(x, 110 + i * 70, 128, 58), label, value)
        placed = sum(self.st.found)
        box = pygame.Rect(x, 330, 128, 70)
        draw.round_rect(surf, box, (*theme.SURFACE, 215), 12, 1, (*theme.BORDER, 220))
        draw_vtext(surf, "HOME", (box.centerx, box.y + 15), 11, theme.TEXT_DIM, anchor="center")
        draw_vtext(surf, f"{placed} / 52", (box.centerx, box.y + 36), 18, theme.TEXT, anchor="center", weight=1.05)
        bar = pygame.Rect(box.x + 14, box.y + 54, box.w - 28, 7)
        draw.round_rect(surf, bar, theme.SURFACE_3, 3)
        if placed:
            draw.round_rect(surf, (bar.x, bar.y, max(7, int(bar.w * placed / 52)), 7), ACCENT, 3)
        info = pygame.Rect(x, 418, 128, 70)
        draw.round_rect(surf, info, (*theme.SURFACE, 215), 12, 1, (*theme.BORDER, 220))
        draw_vtext(surf, "STOCK", (info.centerx - 30, info.y + 15), 11, theme.TEXT_DIM, anchor="center")
        draw_vtext(surf, "WASTE", (info.centerx + 30, info.y + 15), 11, theme.TEXT_DIM, anchor="center")
        draw_vtext(surf, str(len(self.st.stock)), (info.centerx - 30, info.y + 42), 20, theme.TEXT, anchor="center", weight=1.05)
        draw_vtext(surf, str(len(self.st.waste)), (info.centerx + 30, info.y + 42), 20, theme.TEXT, anchor="center", weight=1.05)
        keys = ("ARROWS MOVE  ·  ENTER PICK/DROP  ·  SPACE DRAW  ·  X AUTO-MOVE"
                if self.input.last_device in ("keyboard", "gamepad") else
                "DRAG CARDS  ·  CLICK A CARD TO SEND IT HOME OR TO THE BEST SPOT")
        if self.phase != "won":
            draw_vtext(surf, keys, (WIDTH // 2, 710), 11, theme.TEXT_FAINT, anchor="center")


def _felt(size):
    """Soft vignette and fine weave over the table so it does not read as a flat panel."""
    w, h = size
    s = pygame.Surface(size, pygame.SRCALPHA)
    v = draw.vignette(size, 120)
    s.blit(v, (0, 0))
    for y in range(6, h, 8):
        pygame.draw.line(s, (255, 255, 255, 5), (10, y), (w - 10, y))
    mask = draw.round_rect_surface(size, 26, (255, 255, 255, 255))
    s.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return s


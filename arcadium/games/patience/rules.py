"""Pure rules and a small solver for Patience (Klondike-style solitaire).

Cards are ints 0..51: ``suit = card // 13`` (0 spades, 1 hearts, 2 diamonds, 3 clubs) and
``rank = card % 13`` (0 ace .. 12 king). Spades and clubs are black.

Moves are tuples:
    ("draw",)  ("recycle",)  ("w2f",)  ("w2t", j)  ("t2f", i)  ("t2t", i, k, j)  ("f2t", s, j)
where ``k`` is the index inside tableau pile ``i`` of the first card moved.
"""

from __future__ import annotations

import random
import time

SUITS = "SHDC"
RANKS = "A23456789TJQK"


def suit(c):
    return c // 13


def rank(c):
    return c % 13


def red(c):
    return suit(c) in (1, 2)


class State:
    """A full game position. Tableau piles list cards bottom to top; ``down[i]`` of them are face down."""

    __slots__ = ("tab", "down", "found", "stock", "waste", "draw")

    def __init__(self, tab, down, found, stock, waste, draw):
        self.tab, self.down, self.found, self.stock, self.waste, self.draw = tab, down, found, stock, waste, draw

    @staticmethod
    def deal(order, draw=1):
        tab, i = [], 0
        for p in range(7):
            tab.append(list(order[i:i + p + 1]))
            i += p + 1
        return State(tab, [p for p in range(7)], [0, 0, 0, 0], list(order[i:])[::-1], [], draw)

    def copy(self):
        return State([p[:] for p in self.tab], self.down[:], self.found[:], self.stock[:], self.waste[:], self.draw)

    def snapshot(self):
        return (tuple(tuple(p) for p in self.tab), tuple(self.down), tuple(self.found), tuple(self.stock),
                tuple(self.waste))

    @staticmethod
    def restore(snap, draw):
        tab, down, found, stock, waste = snap
        return State([list(p) for p in tab], list(down), list(found), list(stock), list(waste), draw)

    def key(self):
        return (tuple(tuple(p) for p in self.tab), tuple(self.down), tuple(self.found), tuple(self.stock),
                tuple(self.waste))

    @property
    def won(self):
        return sum(self.found) == 52

    @property
    def all_face_up(self):
        return not any(self.down) and not self.stock


# ---------------------------------------------------------------------------- legality


def fits_tableau(card, dest):
    """Can ``card`` land on tableau pile ``dest`` (a list of cards, possibly empty)?"""
    if not dest:
        return rank(card) == 12
    top = dest[-1]
    return red(top) != red(card) and rank(top) == rank(card) + 1


def fits_foundation(state, card):
    return state.found[suit(card)] == rank(card)


def top_found(state, s):
    return s * 13 + state.found[s] - 1 if state.found[s] else None


def apply(state, move):
    """Return a new state with ``move`` applied (the move must be legal)."""
    s = state.copy()
    kind = move[0]
    if kind == "draw":
        for _ in range(min(s.draw, len(s.stock))):
            s.waste.append(s.stock.pop())
    elif kind == "recycle":
        s.stock = s.waste[::-1]
        s.waste = []
    elif kind == "w2f":
        c = s.waste.pop()
        s.found[suit(c)] += 1
    elif kind == "w2t":
        s.tab[move[1]].append(s.waste.pop())
    elif kind == "t2f":
        i = move[1]
        c = s.tab[i].pop()
        s.found[suit(c)] += 1
        _flip(s, i)
    elif kind == "t2t":
        _, i, k, j = move
        run = s.tab[i][k:]
        del s.tab[i][k:]
        s.tab[j].extend(run)
        _flip(s, i)
    elif kind == "f2t":
        _, st, j = move
        s.tab[j].append(st * 13 + s.found[st] - 1)
        s.found[st] -= 1
    return s


def _flip(s, i):
    if s.tab[i] and s.down[i] >= len(s.tab[i]):
        s.down[i] = len(s.tab[i]) - 1


def reveals(state, move):
    """True if the move turns a face-down card over."""
    if move[0] == "t2f":
        i = move[1]
        return len(state.tab[i]) >= 2 and state.down[i] == len(state.tab[i]) - 1
    if move[0] == "t2t":
        return move[2] > 0 and state.down[move[1]] == move[2]
    return False


def legal_moves(state, with_foundation_back=False):
    """Every legal move, roughly ordered from most to least useful."""
    out = []
    tab = state.tab
    # to the foundations
    if state.waste and fits_foundation(state, state.waste[-1]):
        out.append(("w2f",))
    for i, p in enumerate(tab):
        if p and len(p) > state.down[i] and fits_foundation(state, p[-1]):
            out.append(("t2f", i))
    # tableau to tableau
    for i, p in enumerate(tab):
        for k in range(state.down[i], len(p)):
            card = p[k]
            for j, d in enumerate(tab):
                if j == i or not fits_tableau(card, d):
                    continue
                if not d and k == 0:
                    continue                      # a king already at the bottom gains nothing
                out.append(("t2t", i, k, j))
    if state.waste:
        c = state.waste[-1]
        for j, d in enumerate(tab):
            if fits_tableau(c, d):
                out.append(("w2t", j))
    if with_foundation_back:
        for s in range(4):
            c = top_found(state, s)
            if c is not None:
                for j, d in enumerate(tab):
                    if fits_tableau(c, d):
                        out.append(("f2t", s, j))
    if state.stock:
        out.append(("draw",))
    if state.waste and not state.stock:
        out.append(("recycle",))
    return out


def points_for(state, move, after):
    """Score change for a move: the classic scheme, documented in the game's help text."""
    kind = move[0]
    pts = 0
    if kind == "w2t":
        pts = 5
    elif kind in ("w2f", "t2f"):
        pts = 10
    elif kind == "f2t":
        pts = -15
    if reveals(state, move):
        pts += 5
    return pts


# ---------------------------------------------------------------------------- hints and auto-play


def best_target(state, source):
    """Pick the best destination for a click. ``source`` is ("w",), ("t", i, k) or ("f", s).

    Returns a move tuple or None.
    """
    moves = legal_moves(state, with_foundation_back=True)
    cands = []
    for m in moves:
        if source[0] == "w":
            ok = m[0] in ("w2f", "w2t")
        elif source[0] == "t":
            ok = m[0] in ("t2f", "t2t") and m[1] == source[1] and (m[0] == "t2f" or m[2] == source[2])
        else:
            ok = m[0] == "f2t" and m[1] == source[1]
        if ok:
            cands.append(m)
    if not cands:
        return None
    return max(cands, key=lambda m: _rank_move(state, m))


def _rank_move(state, m):
    kind = m[0]
    if kind in ("draw", "recycle"):
        return 0
    if kind in ("w2f", "t2f"):
        return 100
    score = 10
    if reveals(state, m):
        score += 40
    if kind == "t2t":
        dest = state.tab[m[3]]
        if not dest:
            score -= 5
        else:
            score += 5
        if m[2] > state.down[m[1]]:
            score -= 3            # leaves a face-up card behind, rarely better
    if kind == "f2t":
        score -= 60
    return score


def hint_moves(state):
    """Useful moves for the hint button, best first. Draws are suggested only when nothing else helps."""
    moves = [m for m in legal_moves(state) if m[0] not in ("draw", "recycle")]
    moves = [m for m in moves if not _pointless(state, m)]
    moves.sort(key=lambda m: -_rank_move(state, m))
    return moves


def _pointless(state, m):
    """A move that only splits an existing run without revealing anything or freeing a column."""
    if m[0] != "t2t" or reveals(state, m):
        return False
    _, i, k, _ = m
    p = state.tab[i]
    return k > state.down[i] and fits_tableau(p[k], [p[k - 1]])


def has_progress(state):
    """Is there any move besides cycling the stock that changes the position usefully?

    Also looks through the stock: drawing every card to see whether one of them can be played.
    """
    if any(not _pointless(state, m) for m in legal_moves(state) if m[0] not in ("draw", "recycle")):
        return True
    ring = state.stock[::-1] + state.waste
    for c in ring:
        if fits_foundation(state, c):
            return True
        if any(fits_tableau(c, d) for d in state.tab):
            return True
    return False


def auto_plan(state):
    """Moves that finish the game by sending cards to the foundations, or None if that does not work."""
    s = state
    plan = []
    for _ in range(80):
        if s.won:
            return plan
        nxt = None
        for m in legal_moves(s):
            if m[0] in ("w2f", "t2f"):
                nxt = m
                break
        if nxt is None:
            return None
        plan.append(nxt)
        s = apply(s, nxt)
    return plan if s.won else None


# ---------------------------------------------------------------------------- solver


def _safe_found(state, card):
    """Foundation moves that can never hurt: low cards, or when both opposite-colour cards one rank lower are home."""
    r = rank(card)
    if r <= 1:
        return True
    opp = (0, 3) if red(card) else (1, 2)
    return all(state.found[s] >= r for s in opp)


class Search:
    """Depth-first search for a win, advanced in small slices (``run(budget)``)."""

    def __init__(self, state, node_limit=60000):
        self.node_limit = node_limit
        self.nodes = 0
        self.seen = set()
        self.won = False
        self.failed = False
        s = self._settle(state)
        self.stack = [(s, iter(self._moves(s)))]
        self.seen.add(s.key())

    @staticmethod
    def _settle(s):
        """Apply the obviously-good foundation moves for free."""
        while True:
            for m in legal_moves(s):
                if m[0] == "w2f" and _safe_found(s, s.waste[-1]):
                    s = apply(s, m)
                    break
                if m[0] == "t2f" and _safe_found(s, s.tab[m[1]][-1]):
                    s = apply(s, m)
                    break
            else:
                return s

    @staticmethod
    def _moves(s):
        ms = legal_moves(s)
        ms.sort(key=lambda m: -_rank_move(s, m) - (30 if m[0] == "w2t" else 0))
        return ms

    def run(self, budget=0.004):
        if self.won or self.failed:
            return True
        end = time.perf_counter() + budget
        stack = self.stack
        while stack:
            if time.perf_counter() > end:
                return False
            if self.nodes > self.node_limit:
                self.failed = True
                return True
            state, it = stack[-1]
            if state.won:
                self.won = True
                return True
            nxt = None
            for m in it:
                child = self._settle(apply(state, m))
                k = child.key()
                if k in self.seen:
                    continue
                self.seen.add(k)
                nxt = child
                break
            if nxt is None:
                stack.pop()
                continue
            self.nodes += 1
            stack.append((nxt, iter(self._moves(nxt))))
        self.failed = True
        return True


def shuffled(rng=random):
    order = list(range(52))
    rng.shuffle(order)
    return order


class DealFinder:
    """Finds deals the solver can win. Call ``step(budget)`` each frame until ``deal`` is set."""

    def __init__(self, draw, winnable=True, total_budget=3.0, rng=None):
        self.draw = draw
        self.winnable = winnable
        self.rng = rng or random
        self.deal = None
        self.attempts = 0
        self.spent = 0.0
        self.total_budget = total_budget
        self.search = None
        self.order = None
        self.verified = False

    def step(self, budget=0.004):
        if self.deal is not None:
            return True
        t0 = time.perf_counter()
        if not self.winnable:
            self.deal = shuffled(self.rng)
            return True
        if self.search is None:
            self.order = shuffled(self.rng)
            self.search = Search(State.deal(self.order, self.draw), node_limit=1400 if self.draw == 1 else 1800)
            self.attempts += 1
        done = self.search.run(budget)
        self.spent += time.perf_counter() - t0
        if done and self.search.won:
            self.deal = self.order
            self.verified = True
        elif done:
            self.search = None
        if self.deal is None and self.spent > self.total_budget:
            self.deal = shuffled(self.rng)
        return self.deal is not None

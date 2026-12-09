"""The strong CPU for Dots & Boxes (no pygame).

The easy CPU in ``rules.py`` never declines boxes and ignores who will be forced to open the
first chain. This one does three things: it plays safe lines that favour the parity of the
final chains (sampled playouts scored by a chain-endgame table), it keeps control by
declining the last two boxes of a chain when that pays, and once few lines are left it
solves the position exactly.
"""

from __future__ import annotations

import random
from functools import lru_cache

from .rules import Board, Geo, _greedy_capture_count

EXACT_LIMIT = 23          # free lines at or below which the whole position is searched
EXACT_NODES = 25000       # total search per move before falling back to the heuristics
SLICE_NODES = 1000        # search per frame when planning in slices (a few ms)
SLICE_WORK = 1200         # playout work per frame when planning in slices (playouts x free lines)


class _Abort(Exception):
    pass


def _free_edges_of(g: Geo, drawn, b: int) -> list[int]:
    return [e for e in g.edges_of[b] if not drawn[e]]


def _other_box(g: Geo, e: int, b: int) -> int:
    for x in g.boxes_of[e]:
        if x != b:
            return x
    return -1


def _components(g: Geo, sides, drawn, skip=()) -> tuple[list[int], list[int]]:
    """Chains and loops made of boxes with exactly two free sides: ``(chain_lengths, loop_lengths)``."""
    seen = set(skip)
    chains: list[int] = []
    loops: list[int] = []
    for start in range(g.nb):
        if start in seen or sides[start] != 2:
            continue
        stack = [start]
        seen.add(start)
        size = 0
        open_end = False
        while stack:
            b = stack.pop()
            size += 1
            for e in _free_edges_of(g, drawn, b):
                o = _other_box(g, e, b)
                if o < 0 or sides[o] != 2 or o in skip:
                    open_end = True
                elif o not in seen:
                    seen.add(o)
                    stack.append(o)
        (chains if open_end else loops).append(size)
    return chains, loops


@lru_cache(maxsize=20000)
def _opener_value(chains: tuple, loops: tuple) -> int:
    """Net boxes for the player forced to open a component, both sides playing the chain endgame well.

    The controller either takes everything or declines the last two boxes of a chain (four of a
    loop) to keep control. Opening a two-chain in the middle denies the decline.
    """
    if not chains and not loops:
        return 0
    best = -99
    for i, k in enumerate(chains):
        if i and chains[i - 1] == k:
            continue
        rest = _opener_value(chains[:i] + chains[i + 1:], loops)
        v = -k - rest
        if k >= 3:
            v = min(v, 4 - k + rest)
        best = max(best, v)
    for i, k in enumerate(loops):
        if i and loops[i - 1] == k:
            continue
        rest = _opener_value(chains, loops[:i] + loops[i + 1:])
        best = max(best, min(-k - rest, 8 - k + rest))
    return best


def _endgame_estimate(g: Geo, sides, drawn, skip=()) -> int:
    chains, loops = _components(g, sides, drawn, skip)
    return _opener_value(tuple(sorted(chains)), tuple(sorted(loops)))


class _Solver:
    """Exact negamax over the drawn-lines bitmask, with the usual capture pruning."""

    def __init__(self, board: Board, limit: int, memo: dict[int, int] | None = None):
        self.g = board.g
        self.sides = board.sides[:]
        self.drawn = board.drawn[:]
        self.mask = sum(1 << e for e, d in enumerate(self.drawn) if d)
        self.left = self.g.nb - board.score[1] - board.score[2]
        # values depend only on the drawn lines, so a memo can be shared across searches of one game
        self.memo: dict[int, int] = {} if memo is None else memo
        self.nodes = 0
        self.limit = limit

    def candidates(self) -> list[int]:
        g, sides, drawn = self.g, self.sides, self.drawn
        out: list[int] = []
        pending = False
        for b in range(g.nb):
            if sides[b] != 3:
                continue
            pending = True
            e = next(x for x in g.edges_of[b] if not drawn[x])
            o = _other_box(g, e, b)
            if o < 0 or sides[o] != 2:
                return [e]            # a plain capture is never worse than waiting
            f = next(x for x in g.edges_of[o] if not drawn[x] and x != e)
            out.append(e)
            out.append(f)             # the double-deal: leave both boxes for the rival
        if pending:
            return list(dict.fromkeys(out))
        free = [e for e in range(g.ne) if not drawn[e]]
        free.sort(key=lambda e: max(sides[b] for b in g.boxes_of[e]))
        return free

    def _play(self, e: int) -> int:
        self.drawn[e] = True
        self.mask |= 1 << e
        gain = 0
        for b in self.g.boxes_of[e]:
            self.sides[b] += 1
            if self.sides[b] == 4:
                gain += 1
        self.left -= gain
        return gain

    def _undo(self, e: int, gain: int) -> None:
        self.left += gain
        for b in self.g.boxes_of[e]:
            self.sides[b] -= 1
        self.drawn[e] = False
        self.mask &= ~(1 << e)

    def value(self) -> int:
        """Net boxes for the player to move from here on."""
        if self.left == 0:
            return 0
        v = self.memo.get(self.mask)
        if v is not None:
            return v
        self.nodes += 1
        if self.nodes > self.limit:
            raise _Abort
        key = self.mask
        best = -99
        for e in self.candidates():
            gain = self._play(e)
            try:
                v = gain + self.value() if gain else -self.value()
            finally:
                self._undo(e, gain)
            best = max(best, v)
            if best >= self.left:
                break
        self.memo[key] = best
        return best

    def best_moves(self) -> list[int]:
        """Every move that reaches the optimal value (raises _Abort when over budget)."""
        scored = []
        for e in self.candidates():
            gain = self._play(e)
            try:
                v = gain + self.value() if gain else -self.value()
            finally:
                self._undo(e, gain)
            scored.append((v, e))
        top = max(v for v, _ in scored)
        return [e for v, e in scored if v == top]


def _safe(g: Geo, sides, e: int) -> bool:
    return all(sides[b] <= 1 for b in g.boxes_of[e])


def _playout_value(g: Geo, sides, drawn, rng, us_to_move: bool) -> int:
    """Play random safe lines until none are left; score the chain endgame from our side."""
    sides = sides[:]
    drawn = drawn[:]
    pool = [e for e in range(g.ne) if not drawn[e] and _safe(g, sides, e)]
    while pool:
        i = rng.randrange(len(pool))
        e = pool[i]
        pool[i] = pool[-1]
        pool.pop()
        if not _safe(g, sides, e):
            continue
        drawn[e] = True
        for b in g.boxes_of[e]:
            sides[b] += 1
        us_to_move = not us_to_move
    v = _endgame_estimate(g, sides, drawn)
    return v if us_to_move else -v


def is_double_deal(board: Board, e: int) -> bool:
    """True if drawing ``e`` now declines boxes: a capture was on offer but ``e`` does not take one."""
    g, sides = board.g, board.sides
    if any(sides[b] == 3 for b in g.boxes_of[e]):
        return False
    return any(sides[b] == 3 for b in range(g.nb))


def capture_pending(board: Board) -> bool:
    return any(s == 3 for s in board.sides)


def smart_move(board: Board, rng: random.Random | None = None, playouts: int | None = None) -> int:
    """The strong CPU: solve the endgame, otherwise fight for chain parity."""
    rng = rng or random
    free = board.free_edges()
    if len(free) <= EXACT_LIMIT:
        try:
            return rng.choice(_Solver(board, EXACT_NODES).best_moves())
        except _Abort:
            pass
    return _heuristic_move(board, rng, free, playouts)


class Planner:
    """Plans one smart move a slice at a time, so a deep endgame search never stalls a frame.

    Call ``step()`` once per frame until it returns a line. Completed parts of an interrupted
    search stay in the memo, so each slice carries on where the last one stopped. Pass the
    same ``memo`` for every move of one game.
    """

    def __init__(self, board: Board, rng: random.Random, memo: dict[int, int] | None = None):
        self.board, self.rng = board, rng
        self.memo = {} if memo is None else memo
        self.free = board.free_edges()
        self.spent = 0
        self.search = None

    def step(self, nodes: int = SLICE_NODES) -> int | None:
        if self.search is None:
            if len(self.free) <= EXACT_LIMIT and self.spent < EXACT_NODES:
                solver = _Solver(self.board, min(nodes, EXACT_NODES - self.spent), self.memo)
                try:
                    return self.rng.choice(solver.best_moves())
                except _Abort:
                    self.spent += solver.nodes
                    if self.spent < EXACT_NODES:
                        return None
            self.search = _heuristic_search(self.board, self.rng, self.free, None)
        try:
            next(self.search)
        except StopIteration as done:
            return done.value
        return None


def _finish(search):
    """Run a planning generator to the end and return its line."""
    try:
        while True:
            next(search)
    except StopIteration as done:
        return done.value


def _heuristic_move(board: Board, rng, free: list[int], playouts: int | None) -> int:
    return _finish(_heuristic_search(board, rng, free, playouts))


def _heuristic_search(board: Board, rng, free: list[int], playouts: int | None):
    """Generator: yields between batches of playouts, returns the chosen line."""
    g, sides = board.g, board.sides
    captures = [e for e in free if any(sides[b] == 3 for b in g.boxes_of[e])]
    if captures:
        return _heuristic_capture(board, rng, captures)
    safe = [e for e in free if _safe(g, sides, e)]
    if safe:
        return (yield from _parity_search(board, rng, safe, playouts))
    return _cheapest_opening(board, rng, free)


def _heuristic_capture(board: Board, rng, captures: list[int]) -> int:
    """Take boxes; decline the last two of a chain (or four of a loop) when keeping control pays."""
    g, sides, drawn = board.g, board.sides, board.drawn
    for b in range(g.nb):
        if sides[b] != 3:
            continue
        e = next(x for x in g.edges_of[b] if not drawn[x])
        o = _other_box(g, e, b)
        if o < 0 or sides[o] != 2:
            continue
        f = next(x for x in g.edges_of[o] if not drawn[x] and x != e)
        c = _other_box(g, f, o)
        skip = {b, o}
        need = -2
        if c >= 0 and sides[c] == 2:
            # the chain goes on, unless this is the end of a loop whose far end is capturable too
            far = [x for x in g.edges_of[c] if not drawn[x] and x != f]
            d = _other_box(g, far[0], c) if far else -1
            if d < 0 or sides[d] != 3:
                continue
            skip |= {c, d}
            need = -4
        elif c >= 0 and sides[c] == 3:
            continue
        # everything else on the board is what keeping control would win
        if _endgame_estimate(g, sides, drawn, skip) < need:
            return f

    def gain(e: int) -> int:
        return sum(1 for b in g.boxes_of[e] if sides[b] == 3)

    top = max(gain(e) for e in captures)
    return rng.choice([e for e in captures if gain(e) == top])


def _parity_move(board: Board, rng, safe: list[int], playouts: int | None) -> int:
    return _finish(_parity_search(board, rng, safe, playouts))


def _parity_search(board: Board, rng, safe: list[int], playouts: int | None):
    """Generator: yields after about SLICE_WORK of playout work, returns the chosen safe line."""
    g, sides, drawn = board.g, board.sides, board.drawn
    if len(safe) == 1:
        return safe[0]
    if playouts is None:
        playouts = 260 if g.n >= 5 else 200
    per = max(2, playouts // len(safe))
    scored = []
    batch = 0
    cost = drawn.count(False)       # a playout fills every free line
    for e in safe:
        s2 = sides[:]
        d2 = drawn[:]
        d2[e] = True
        for b in g.boxes_of[e]:
            s2[b] += 1
        total = 0
        for _ in range(per):
            total += _playout_value(g, s2, d2, rng, False)
            batch += cost
            if batch >= SLICE_WORK:
                batch = 0
                yield
        scored.append((total / per, e))
    top = max(v for v, _ in scored)
    # near-ties are broken at random so the game does not replay itself
    return rng.choice([e for v, e in scored if v >= top - 0.35])


def _cheapest_opening(board: Board, rng, free: list[int]) -> int:
    """No safe line is left: give away as little as possible, denying double-deals where we can."""
    g, sides, drawn = board.g, board.sides, board.drawn
    costs = {}
    for e in free:
        cost = _greedy_capture_count(g, drawn, sides, board.owner, e)
        # opening a short chain in the middle cannot be declined, so prefer it on ties
        decline = False
        for b in g.boxes_of[e]:
            if sides[b] == 2:
                m = next((x for x in g.edges_of[b] if not drawn[x] and x != e), -1)
                o = _other_box(g, m, b) if m >= 0 else -1
                if o >= 0 and sides[o] == 2:
                    decline = True
        costs[e] = cost + (0.5 if decline else 0.0)
    low = min(costs.values())
    return rng.choice([e for e, c in costs.items() if c == low])

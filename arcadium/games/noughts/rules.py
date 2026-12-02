"""Pure rules and CPU players for Noughts & Crosses (classic 3x3 and the 9x9 "ultimate" variant).

Nothing here touches pygame, so everything can be unit-tested headless.
Marks: 1 = X, 2 = O.  Small boards are 9-bit masks, bit ``i`` = cell ``i`` (row-major).
"""

from __future__ import annotations

import random
import time

LINES = ((0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6))
LINE_MASKS = tuple(sum(1 << i for i in line) for line in LINES)
FULL = 0x1FF
POP = [bin(m).count("1") for m in range(512)]
WIN = [any(m & lm == lm for lm in LINE_MASKS) for m in range(512)]
# centre > corners > edges: used for move ordering and as a mild positional bias
CELL_WEIGHT = (2, 1, 2, 1, 3, 1, 2, 1, 2)
INF = 10 ** 6
WIN_SCORE = 100_000


def winning_line(mask: int):
    """The first line completed by ``mask`` (tuple of three cells) or None."""
    for line, lm in zip(LINES, LINE_MASKS, strict=True):
        if mask & lm == lm:
            return line
    return None


# --------------------------------------------------------------------------- classic


def _nm_factory():
    memo: dict[tuple[int, int], int] = {}

    def negamax(mine: int, theirs: int) -> int:
        """Value for the side to move; quicker wins and slower losses score better."""
        key = (mine, theirs)
        hit = memo.get(key)
        if hit is not None:
            return hit
        empties = 9 - POP[mine | theirs]
        if WIN[theirs]:
            val = -(10 + empties)
        elif empties == 0:
            val = 0
        else:
            val = -INF
            free = FULL & ~(mine | theirs)
            for c in range(9):
                bit = 1 << c
                if free & bit:
                    val = max(val, -negamax(theirs, mine | bit))
        memo[key] = val
        return val

    return negamax


_classic_value = _nm_factory()


def classic_move_values(mine: int, theirs: int) -> dict[int, int]:
    """Exact minimax value of every legal move for the side owning ``mine``."""
    free = FULL & ~(mine | theirs)
    return {c: -_classic_value(theirs, mine | (1 << c)) for c in range(9) if free & (1 << c)}


def classic_cpu_move(mine: int, theirs: int, rng: random.Random | None = None, slip: float = 0.2) -> int:
    """Perfect play, except that with probability ``slip`` it picks from the second-best tier.

    A move that wins on the spot is never skipped, so the CPU always looks sane.
    """
    rng = rng or random
    values = classic_move_values(mine, theirs)
    best = max(values.values())
    if best >= 10:
        top = [c for c, v in values.items() if v == best]
        return rng.choice(top)
    tiers = sorted(set(values.values()), reverse=True)
    if len(tiers) > 1 and rng.random() < slip:
        second = tiers[1]
        return rng.choice([c for c, v in values.items() if v == second])
    return rng.choice([c for c, v in values.items() if v == best])


# --------------------------------------------------------------------------- ultimate

_local_cache: dict[int, int] = {}
_can_win_cache: dict[int, bool] = {}


def _local_score(mine: int, theirs: int) -> int:
    """Open-line potential on one small board from ``mine``'s point of view."""
    key = mine << 9 | theirs
    hit = _local_cache.get(key)
    if hit is None:
        hit = 0
        for lm in LINE_MASKS:
            a, b = POP[mine & lm], POP[theirs & lm]
            if b == 0 and a:
                hit += 1 if a == 1 else 4
            elif a == 0 and b:
                hit -= 1 if b == 1 else 4
        _local_cache[key] = hit
    return hit


def _can_win(mine: int, theirs: int) -> bool:
    key = mine << 9 | theirs
    hit = _can_win_cache.get(key)
    if hit is None:
        hit = any(not (mine | theirs) & (1 << c) and WIN[mine | (1 << c)] for c in range(9))
        _can_win_cache[key] = hit
    return hit


class UBoard:
    """Ultimate board: nine small boards; your cell picks the opponent's next board."""

    __slots__ = ("x", "o", "status", "mx", "mo", "md", "next", "to_move", "winner")

    def __init__(self, to_move: int = 1):
        self.x = [0] * 9
        self.o = [0] * 9
        self.status = [0] * 9          # 0 open, 1 X, 2 O, 3 full/drawn
        self.mx = self.mo = self.md = 0  # bit masks of small boards owned / drawn
        self.next = -1                 # forced small board or -1 for free choice
        self.to_move = to_move
        self.winner = 0                # 0 running, 1 X, 2 O, 3 draw

    def copy(self) -> UBoard:
        c = UBoard.__new__(UBoard)
        c.x, c.o, c.status = self.x[:], self.o[:], self.status[:]
        c.mx, c.mo, c.md = self.mx, self.mo, self.md
        c.next, c.to_move, c.winner = self.next, self.to_move, self.winner
        return c

    def legal(self) -> list[int]:
        """Moves as ``board * 9 + cell``."""
        boards = (self.next,) if self.next >= 0 else [b for b in range(9) if self.status[b] == 0]
        out = []
        for b in boards:
            used = self.x[b] | self.o[b]
            out.extend(b * 9 + c for c in range(9) if not used & (1 << c))
        return out

    def play(self, mv: int):
        """Apply a move and return a token for :meth:`undo`."""
        b, c = divmod(mv, 9)
        me = self.to_move
        token = (mv, self.status[b], self.next, self.winner, self.mx, self.mo, self.md)
        bit = 1 << c
        if me == 1:
            self.x[b] |= bit
            mask = self.x[b]
        else:
            self.o[b] |= bit
            mask = self.o[b]
        if WIN[mask]:
            self.status[b] = me
            if me == 1:
                self.mx |= 1 << b
            else:
                self.mo |= 1 << b
        elif (self.x[b] | self.o[b]) == FULL:
            self.status[b] = 3
            self.md |= 1 << b
        if self.status[b] == me and WIN[self.mx if me == 1 else self.mo]:
            self.winner = me
        elif (self.mx | self.mo | self.md) == FULL:
            self.winner = 3
        self.next = c if self.status[c] == 0 else -1
        self.to_move = 3 - me
        return token

    def undo(self, token) -> None:
        mv, old_status, old_next, old_winner, self.mx, self.mo, self.md = token
        b, c = divmod(mv, 9)
        self.to_move = 3 - self.to_move
        if self.to_move == 1:
            self.x[b] &= ~(1 << c)
        else:
            self.o[b] &= ~(1 << c)
        self.status[b] = old_status
        self.next = old_next
        self.winner = old_winner

    def local_win_line(self, b: int):
        """Winning line inside small board ``b`` (for drawing) or None."""
        return winning_line(self.x[b] if self.status[b] == 1 else self.o[b]) if self.status[b] in (1, 2) else None

    def macro_win_line(self):
        if self.winner == 1:
            return winning_line(self.mx)
        if self.winner == 2:
            return winning_line(self.mo)
        return None


def evaluate(bd: UBoard) -> int:
    """Static score for the side to move (positive = good for them)."""
    x, o, status = bd.x, bd.o, bd.status
    score = 0
    for b in range(9):
        st = status[b]
        w = CELL_WEIGHT[b]
        if st == 1:
            score += 12 + 3 * w
        elif st == 2:
            score -= 12 + 3 * w
        elif st == 0:
            score += _local_score(x[b], o[b]) * (w + 2) // 2
    mx, mo, md = bd.mx, bd.mo, bd.md
    for lm in LINE_MASKS:
        if not (mo | md) & lm:
            n = POP[mx & lm]
            if n:
                score += 6 if n == 1 else 30
        if not (mx | md) & lm:
            n = POP[mo & lm]
            if n:
                score -= 6 if n == 1 else 30
    me = bd.to_move
    nb = bd.next
    if nb < 0:
        bonus = 5
    elif _can_win(x[nb] if me == 1 else o[nb], o[nb] if me == 1 else x[nb]):
        bonus = 9
    else:
        bonus = 0
    return (score if me == 1 else -score) + bonus


def _order(bd: UBoard, moves: list[int]) -> list[int]:
    """Cheap move ordering: local wins, then blocks, then central cells."""
    me = bd.to_move
    mine, theirs = (bd.x, bd.o) if me == 1 else (bd.o, bd.x)

    def key(mv: int) -> int:
        b, c = divmod(mv, 9)
        bit = 1 << c
        k = CELL_WEIGHT[c]
        if WIN[mine[b] | bit]:
            k += 40
        elif WIN[theirs[b] | bit]:
            k += 20
        if bd.status[c] != 0:
            k -= 6  # a closed target board hands the opponent a free choice
        return -k

    return sorted(moves, key=key)


def negamax(bd: UBoard, depth: int, alpha: int, beta: int) -> int:
    if bd.winner:
        return 0 if bd.winner == 3 else -(WIN_SCORE + depth)
    if depth <= 0:
        return evaluate(bd)
    best = -INF
    for mv in _order(bd, bd.legal()):
        tok = bd.play(mv)
        val = -negamax(bd, depth - 1, -beta, -alpha)
        bd.undo(tok)
        if val > best:
            best = val
            if val > alpha:
                alpha = val
                if alpha >= beta:
                    break
    return best


class UltimateSearch:
    """Iterative-deepening alpha-beta that can be advanced a few milliseconds per frame.

    The top two plies are searched by a generator that yields between replies, so
    ``step(budget)`` never blocks for longer than one depth-(d-2) subtree.
    """

    MARGIN = 14

    def __init__(self, board: UBoard, rng: random.Random | None = None, max_depth: int = 4,
                 slip: float = 0.12):
        self.bd = board.copy()
        self.rng = rng or random
        self.max_depth = max_depth
        self.slip = slip
        self.root = _order(self.bd, self.bd.legal())
        self.values: dict[int, int] = {}
        self.depth_done = 0
        self.finished = not self.root
        self._gen = self._run()

    # ------------------------------------------------------------------ driving
    def step(self, budget: float = 0.003) -> None:
        if self.finished:
            return
        stop = time.perf_counter() + budget
        try:
            while True:
                next(self._gen)
                if time.perf_counter() >= stop:
                    return
        except StopIteration:
            self.finished = True

    def _run(self):
        bd = self.bd
        if len(self.root) == 1:
            self.values = {self.root[0]: 0}
            self.depth_done = self.max_depth
            return
        for depth in range(1, self.max_depth + 1):
            values: dict[int, int] = {}
            best = -INF
            for m1 in self.root:
                tok1 = bd.play(m1)
                if bd.winner:
                    v = 0 if bd.winner == 3 else WIN_SCORE + depth
                elif depth == 1:
                    v = -evaluate(bd)
                else:
                    floor = best - self.MARGIN if best > -INF else -INF
                    child_beta = -floor if floor > -INF else INF
                    child_alpha = -INF
                    child_best = -INF
                    for m2 in _order(bd, bd.legal()):
                        tok2 = bd.play(m2)
                        s = -negamax(bd, depth - 2, -child_beta, -child_alpha)
                        bd.undo(tok2)
                        if s > child_best:
                            child_best = s
                            if s > child_alpha:
                                child_alpha = s
                        yield
                        if child_alpha >= child_beta:
                            break
                    v = -child_best
                bd.undo(tok1)
                if v > best - self.MARGIN or best == -INF:
                    values[m1] = v
                if v > best:
                    best = v
                yield
            self.values = values
            self.depth_done = depth
            # search the previous best first next time round: better cutoffs
            self.root.sort(key=lambda m: -values.get(m, -INF))

    # ------------------------------------------------------------------ result
    def choose(self) -> int:
        """Best move found so far; occasionally a near-best alternative so play is not robotic."""
        if not self.values:
            return self.rng.choice(self.bd.legal())
        best = max(self.values.values())
        near = [m for m, v in self.values.items() if v >= best - self.MARGIN]
        top = [m for m, v in self.values.items() if v == best]
        if len(near) > 1 and self.rng.random() < self.slip:
            return self.rng.choice(near)
        return self.rng.choice(top)


def opening_move(bd: UBoard, rng: random.Random | None = None) -> int:
    """Book move for an empty board (the full search would be pointless)."""
    rng = rng or random
    b = rng.choice((4, 4, 0, 2, 6, 8))
    return b * 9 + rng.choice((4, 4, 0, 2, 6, 8))

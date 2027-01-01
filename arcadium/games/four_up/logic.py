"""Four Up rules and the CPU player: pure logic, no pygame.

The board uses the compact bitboard layout where every column owns seven bits
(six cells plus a sentinel), which makes "can this player win here?" a handful
of shifts. The CPU is an iterative-deepening negamax with alpha-beta pruning, a
transposition table, centre-first move ordering and a threat based evaluation.

The search is *resumable*: ``Search.step(ms)`` works for a few milliseconds and
returns, so the game can think across many frames without ever freezing one.
Because finished sub-searches are kept in the table, an interrupted iteration
simply continues from cached results on the next call.
"""

from __future__ import annotations

import random
from time import perf_counter

W, H = 7, 6
H1 = H + 1
CELLS = W * H
BOTTOM = sum(1 << (c * H1) for c in range(W))
BOARD_MASK = BOTTOM * ((1 << H) - 1)
CENTER_ORDER = (3, 2, 4, 1, 5, 0, 6)
WIN = 10_000

_COL = [((1 << H) - 1) << (c * H1) for c in range(W)]
# row 0 is the bottom row; "odd rows" below means rows 1, 3, 5 when counted from one
ODD_ROWS = sum(1 << (c * H1 + r) for c in range(W) for r in (0, 2, 4))
EVEN_ROWS = sum(1 << (c * H1 + r) for c in range(W) for r in (1, 3, 5))
_CENTER_WEIGHTS = ((_COL[3], 3), (_COL[2] | _COL[4], 2), (_COL[1] | _COL[5], 1))


def top_cell(c: int) -> int:
    return (1 << (H - 1)) << (c * H1)


def bottom_cell(c: int) -> int:
    return 1 << (c * H1)


def has_four(p: int) -> bool:
    """True if the stones in bitboard ``p`` contain four in a row."""
    m = p & (p >> H1)
    if m & (m >> (2 * H1)):
        return True
    m = p & (p >> H)
    if m & (m >> (2 * H)):
        return True
    m = p & (p >> (H + 2))
    if m & (m >> (2 * (H + 2))):
        return True
    m = p & (p >> 1)
    return bool(m & (m >> 2))


def winning_cells(p: int, mask: int) -> int:
    """Empty cells where playing would complete four for the owner of ``p`` (playable or not)."""
    r = (p << 1) & (p << 2) & (p << 3)
    for s in (H1, H, H + 2):
        q = (p << s) & (p << 2 * s)
        r |= q & (p << 3 * s)
        r |= q & (p >> s)
        q = (p >> s) & (p >> 2 * s)
        r |= q & (p << s)
        r |= q & (p >> 3 * s)
    return r & (BOARD_MASK ^ mask)


def playable(mask: int) -> int:
    return (mask + BOTTOM) & BOARD_MASK


def non_losing(pos: int, mask: int, possible: int) -> int:
    """Playable cells that do not hand the opponent an immediate win (0 if every move loses)."""
    opp_win = winning_cells(pos ^ mask, mask)
    forced = possible & opp_win
    if forced:
        if forced & (forced - 1):
            return 0                    # two threats at once: nothing can stop both
        possible = forced
    return possible & ~(opp_win >> 1)


def evaluate(pos: int, mask: int, moves: int) -> int:
    """Static score for the player to move: threat cells (with row parity) plus centre control."""
    opp = pos ^ mask
    mine_t = winning_cells(pos, mask)
    opp_t = winning_cells(opp, mask)
    # the player who moved first wants threats on odd rows, the other on even rows
    mine_good, opp_good = (ODD_ROWS, EVEN_ROWS) if moves % 2 == 0 else (EVEN_ROWS, ODD_ROWS)
    s = (6 * (mine_t & mine_good).bit_count() + 2 * (mine_t & ~mine_good).bit_count()
         - 6 * (opp_t & opp_good).bit_count() - 2 * (opp_t & ~opp_good).bit_count())
    for m, w in _CENTER_WEIGHTS:
        s += w * ((pos & m).bit_count() - (opp & m).bit_count())
    return s


# --------------------------------------------------------------------------- board


class Board:
    """A game in progress. Players are 0 and 1; ``first`` is the one who moves first."""

    def __init__(self, first: int = 0):
        self.pos = 0                # stones of the player about to move
        self.mask = 0               # all stones
        self.moves = 0
        self.first = first
        self.cells = [[None] * H for _ in range(W)]     # cells[col][row], row 0 at the bottom
        self.last: tuple | None = None
        self.last_player: int | None = None

    @property
    def to_move(self) -> int:
        return (self.first + self.moves) % 2

    def can_play(self, c: int) -> bool:
        return 0 <= c < W and (self.mask & top_cell(c)) == 0

    def height(self, c: int) -> int:
        return sum(1 for v in self.cells[c] if v is not None)

    def legal(self) -> list[int]:
        return [c for c in CENTER_ORDER if self.can_play(c)]

    def play(self, c: int) -> int:
        """Drop a disc for the player to move; returns the row it lands on."""
        row = self.height(c)
        player = self.to_move
        self.cells[c][row] = player
        self.pos ^= self.mask
        self.mask |= self.mask + bottom_cell(c)
        self.moves += 1
        self.last = (c, row)
        self.last_player = player
        return row

    def won(self) -> bool:
        """Did the player who just moved complete four?"""
        return self.moves > 0 and has_four(self.pos ^ self.mask)

    @property
    def full(self) -> bool:
        return self.moves >= CELLS

    def winning_lines(self) -> list[list[tuple[int, int]]]:
        """Every four of the last mover, each as four (col, row) cells in order."""
        player = self.last_player
        if player is None:
            return []
        return [list(line) for line in _LINES if all(self.cells[c][r] == player for c, r in line)]

    def winning_line(self) -> list[tuple[int, int]]:
        """Every cell that belongs to a four of the last mover (for the glow)."""
        cells: list[tuple[int, int]] = []
        for line in self.winning_lines():
            for cell in line:
                if cell not in cells:
                    cells.append(cell)
        return cells


def _build_lines():
    lines = []
    for c in range(W):
        for r in range(H):
            for dc, dr in ((1, 0), (0, 1), (1, 1), (1, -1)):
                end_c, end_r = c + 3 * dc, r + 3 * dr
                if 0 <= end_c < W and 0 <= end_r < H:
                    lines.append(tuple((c + k * dc, r + k * dr) for k in range(4)))
    return lines


_LINES = _build_lines()


def turning(first: int, columns: list[int]) -> tuple[str, tuple[int, int] | None]:
    """Why a round was lost, seen from the loser's last turn: ``columns`` are all its drops, the last one the winner's.

    ``win``: a four of their own was there to take; ``block``: one disc would have stopped it; ``opened``: their last disc is what
    the winning one came to lie on; ``double``: nothing would have helped any more. With the first two comes the hole it was."""
    b = Board(first)
    for c in columns[:-2]:
        b.play(c)
    free, mine = playable(b.mask), columns[-2]

    def hole(cells: int) -> tuple[int, int]:
        return divmod((cells & -cells).bit_length() - 1, H1)
    if own := winning_cells(b.pos, b.mask) & free:
        return "win", hole(own)
    theirs = winning_cells(b.pos ^ b.mask, b.mask) & free
    if not non_losing(b.pos, b.mask, free):
        return "double", None
    return ("block", hole(theirs)) if theirs and hole(theirs)[0] != mine else ("opened", None)


# --------------------------------------------------------------------------- CPU search


class _Timeout(Exception):
    pass


class Search:
    """Resumable iterative-deepening negamax. Call ``step(ms)`` until it returns True."""

    def __init__(self, board: Board, max_depth: int, tt: dict | None = None, rng: random.Random | None = None,
                 ponder: bool = False):
        self.pos, self.mask, self.moves = board.pos, board.mask, board.moves
        self.max_depth = max_depth
        self.tt = tt if tt is not None else {}
        self.rng = rng or random.Random(random.getrandbits(32))
        self.nodes = 0
        self.depth = 1
        self.reached = 0
        self.score = 0
        self.done = False
        self.best: int | None = None
        self.forced: str | None = None      # "win" or "block" when no search was needed
        self._tick = 0
        self._deadline = 0.0
        possible = playable(self.mask)
        if ponder:
            # warming the table while the human thinks: no shortcuts, just search every sensible reply
            safe = non_losing(self.pos, self.mask, possible)
            self.safe_cols = [c for c in CENTER_ORDER if safe & _COL[c]] or [c for c in CENTER_ORDER if possible & _COL[c]]
            self.best = self.safe_cols[0]
            self.block_col = None
            return
        win = winning_cells(self.pos, self.mask) & possible
        if win:
            self.best = self._col_of(win)
            self.forced, self.done, self.score = "win", True, WIN
            return
        safe = non_losing(self.pos, self.mask, possible)
        self.safe_cols = [c for c in CENTER_ORDER if safe & _COL[c]]
        opp_win = winning_cells(self.pos ^ self.mask, self.mask) & possible
        if opp_win:
            self.block_col = self._col_of(opp_win)
        else:
            self.block_col = None
        if not self.safe_cols:
            # lost whatever happens: block the first threat if possible, otherwise play the most central cell
            legal = [c for c in CENTER_ORDER if possible & _COL[c]]
            self.best = self.block_col if self.block_col is not None else legal[0]
            self.done, self.score = True, -WIN
        elif len(self.safe_cols) == 1:
            self.best = self.safe_cols[0]
            self.forced = "block" if self.block_col is not None else None
            self.done, self.score = True, 0
        elif self.moves == 0:
            self.best, self.done = 3, True
        else:
            self.best = self.safe_cols[0]

    @staticmethod
    def _col_of(bits: int) -> int:
        for c in CENTER_ORDER:
            if bits & _COL[c]:
                return c
        return 3

    # -- public --------------------------------------------------------------
    def step(self, ms: float) -> bool:
        if self.done:
            return True
        self._deadline = perf_counter() + ms / 1000.0
        self._tick = 0
        try:
            while self.depth <= self.max_depth:
                best, score = self._root(self.depth)
                self.best, self.score, self.reached = best, score, self.depth
                if abs(score) >= WIN - 60:      # a forced win or loss was found: deeper search adds nothing
                    self.done = True
                    return True
                self.depth += 1
                if len(self.tt) > 500_000:
                    self.tt.clear()
            self.done = True
        except _Timeout:
            pass
        return self.done

    # -- internals -----------------------------------------------------------
    def _root(self, depth: int):
        cols = list(self.safe_cols)
        if self.best in cols:                   # keep the previous best first: better pruning, stable choice
            cols.remove(self.best)
            cols.insert(0, self.best)
        alpha, best = -WIN * 2, cols[0]
        for c in cols:
            npos = self.pos ^ self.mask
            nmask = self.mask | (self.mask + bottom_cell(c))
            score = -self._nm(npos, nmask, depth - 1, -WIN * 2, -alpha, 1, self.moves + 1)
            if score > alpha:
                alpha, best = score, c
        return best, alpha

    def _nm(self, pos: int, mask: int, depth: int, alpha: int, beta: int, ply: int, moves: int) -> int:
        self.nodes += 1
        self._tick += 1
        if not self._tick & 127 and perf_counter() > self._deadline:
            raise _Timeout
        possible = (mask + BOTTOM) & BOARD_MASK
        if winning_cells(pos, mask) & possible:
            return WIN - (ply + 1)
        if moves >= CELLS - 1:
            return 0
        safe = non_losing(pos, mask, possible)
        if not safe:
            return -(WIN - (ply + 2))
        if moves >= CELLS - 2:
            return 0
        if depth <= 0:
            return evaluate(pos, mask, moves)
        key = pos + mask
        hit = self.tt.get(key)
        tt_move = -1
        if hit is not None:
            hd, flag, val, tt_move = hit
            if val > WIN - 1000:
                val -= ply
            elif val < -WIN + 1000:
                val += ply
            if hd >= depth:
                if flag == 0:
                    return val
                if flag == 1:
                    alpha = max(alpha, val)
                else:
                    beta = min(beta, val)
                if alpha >= beta:
                    return val
        orig_alpha = alpha
        best_val, best_move = -WIN * 2, -1
        order = CENTER_ORDER if tt_move < 0 else (tt_move,) + tuple(c for c in CENTER_ORDER if c != tt_move)
        for c in order:
            bit = safe & _COL[c]
            if not bit:
                continue
            val = -self._nm(pos ^ mask, mask | (mask + bottom_cell(c)), depth - 1, -beta, -alpha, ply + 1, moves + 1)
            if val > best_val:
                best_val, best_move = val, c
                if val > alpha:
                    alpha = val
                    if alpha >= beta:
                        break
        store = best_val
        if store > WIN - 1000:
            store += ply
        elif store < -WIN + 1000:
            store -= ply
        flag = 2 if best_val <= orig_alpha else (1 if best_val >= beta else 0)
        self.tt[key] = (depth, flag, store, best_move)
        return best_val


def pick_move(search: Search, rng: random.Random, blunder: float = 0.0, miss_block: float = 0.0) -> int:
    """Final choice once the search is finished. Weaker levels deliberately slip now and then.

    A slip never throws away an immediate win and never plays a move that loses on the spot
    unless every move does; ``miss_block`` is the chance an easy CPU overlooks a threat to block.
    """
    if search.forced == "win":
        return search.best
    safe = getattr(search, "safe_cols", [])
    if search.forced == "block" and miss_block and rng.random() < miss_block:
        others = [c for c in CENTER_ORDER if c != search.best and search_can_play(search, c)]
        if others:
            return rng.choice(others)
    if search.forced is None and blunder and len(safe) > 1 and rng.random() < blunder:
        others = [c for c in safe if c != search.best]
        if others:
            return rng.choice(others)
    return search.best


def search_can_play(search: Search, c: int) -> bool:
    return bool(playable(search.mask) & _COL[c])

"""Gem Cascade rules: pure logic with no pygame, so it can be tested on its own.

A board is ``grid[row][col]`` holding gem objects (anything with ``kind`` and
``special`` attributes) or ``None`` for an empty cell. Row 0 is the top.
"""

from __future__ import annotations

import random

N = 8
KINDS = 6

# special gem types
PLAIN, LINE_H, LINE_V, BOMB, PRISM = range(5)
PRISM_KIND = -1                 # a prism has no colour, so it never matches by itself

BOMB_REACH = 2                  # a bomb clears every cell within this manhattan distance


class Gem:
    """Minimal gem. The game subclasses it to add animation state."""

    __slots__ = ("kind", "special")

    def __init__(self, kind: int, special: int = PLAIN):
        self.kind = kind
        self.special = special


class Group:
    """One connected set of matched gems of a single colour."""

    __slots__ = ("cells", "kind", "longest", "horiz", "vert", "pivot")

    def __init__(self, cells, kind, longest, horiz, vert, pivot):
        self.cells = cells          # set of (r, c)
        self.kind = kind
        self.longest = longest      # longest straight run inside the group
        self.horiz = horiz          # list of horizontal runs (each a list of cells)
        self.vert = vert
        self.pivot = pivot          # cell where horizontal and vertical runs cross (or None)


class ClearPlan:
    """Everything one resolution step removes, and what it leaves behind."""

    __slots__ = ("cells", "depth", "spawns", "groups", "activations", "prism_from", "bonus")

    def __init__(self):
        self.cells: set = set()          # cells to remove
        self.depth: dict = {}            # cell -> chain generation (0 = direct match)
        self.spawns: dict = {}           # cell -> (kind, special) created in place of a removed gem
        self.groups: list = []           # matched groups (for scoring)
        self.activations: list = []      # (cell, special, depth) of special gems that fired
        self.prism_from = None           # (r, c) when a prism was swapped in
        self.bonus = 0                   # extra points for specials fired / created

    @property
    def empty(self) -> bool:
        return not self.cells


def in_board(r: int, c: int) -> bool:
    return 0 <= r < N and 0 <= c < N


# --------------------------------------------------------------------------- matching


def _runs(grid):
    """All straight runs of 3+ same-colour gems, as (kind, cells, horizontal)."""
    out = []
    for r in range(N):
        c = 0
        while c < N:
            g = grid[r][c]
            if g is None or g.kind < 0:
                c += 1
                continue
            e = c
            while e + 1 < N and grid[r][e + 1] is not None and grid[r][e + 1].kind == g.kind:
                e += 1
            if e - c >= 2:
                out.append((g.kind, [(r, k) for k in range(c, e + 1)], True))
            c = e + 1
    for c in range(N):
        r = 0
        while r < N:
            g = grid[r][c]
            if g is None or g.kind < 0:
                r += 1
                continue
            e = r
            while e + 1 < N and grid[e + 1][c] is not None and grid[e + 1][c].kind == g.kind:
                e += 1
            if e - r >= 2:
                out.append((g.kind, [(k, c) for k in range(r, e + 1)], False))
            r = e + 1
    return out


def find_matches(grid) -> list[Group]:
    """Merge overlapping runs of one colour into groups (an L or T is a single group)."""
    runs = _runs(grid)
    parent = list(range(len(runs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner: dict = {}
    for i, (_kind, cells, _h) in enumerate(runs):
        for cell in cells:
            if cell in owner:
                parent[find(i)] = find(owner[cell])
            else:
                owner[cell] = i
    buckets: dict = {}
    for i in range(len(runs)):
        buckets.setdefault(find(i), []).append(runs[i])
    groups = []
    for members in buckets.values():
        cells = set()
        horiz, vert = [], []
        for _kind, rc, is_h in members:
            cells.update(rc)
            (horiz if is_h else vert).append(rc)
        pivot = None
        if horiz and vert:
            hs = {c for run in horiz for c in run}
            for run in vert:
                for cell in run:
                    if cell in hs:
                        pivot = cell
                        break
                if pivot:
                    break
        longest = max(len(rc) for _k, rc, _h in members)
        groups.append(Group(cells, members[0][0], longest, horiz, vert, pivot))
    groups.sort(key=lambda g: min(g.cells))
    return groups


def has_match_at(grid, r: int, c: int) -> bool:
    """Cheap check used while testing swaps: does the gem at (r, c) sit in a run of 3+?"""
    g = grid[r][c]
    if g is None or g.kind < 0:
        return False
    k = g.kind
    n = 1
    cc = c - 1
    while cc >= 0 and grid[r][cc] is not None and grid[r][cc].kind == k:
        n += 1
        cc -= 1
    cc = c + 1
    while cc < N and grid[r][cc] is not None and grid[r][cc].kind == k:
        n += 1
        cc += 1
    if n >= 3:
        return True
    n = 1
    rr = r - 1
    while rr >= 0 and grid[rr][c] is not None and grid[rr][c].kind == k:
        n += 1
        rr -= 1
    rr = r + 1
    while rr < N and grid[rr][c] is not None and grid[rr][c].kind == k:
        n += 1
        rr += 1
    return n >= 3


def any_match(grid) -> bool:
    return any(has_match_at(grid, r, c) for r in range(N) for c in range(N))


# --------------------------------------------------------------------------- swaps


def adjacent(a, b) -> bool:
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1


def _swap(grid, a, b):
    grid[a[0]][a[1]], grid[b[0]][b[1]] = grid[b[0]][b[1]], grid[a[0]][a[1]]


def swap_is_valid(grid, a, b) -> bool:
    """Would swapping a and b do something? (a match, or a special gem combination)"""
    ga, gb = grid[a[0]][a[1]], grid[b[0]][b[1]]
    if ga is None or gb is None or not adjacent(a, b):
        return False
    if ga.special == PRISM or gb.special == PRISM:
        return True
    if ga.special and gb.special:
        return True
    _swap(grid, a, b)
    ok = has_match_at(grid, a[0], a[1]) or has_match_at(grid, b[0], b[1])
    _swap(grid, a, b)
    return ok


def find_moves(grid) -> list:
    moves = []
    for r in range(N):
        for c in range(N):
            for dr, dc in ((0, 1), (1, 0)):
                r2, c2 = r + dr, c + dc
                if in_board(r2, c2) and swap_is_valid(grid, (r, c), (r2, c2)):
                    moves.append(((r, c), (r2, c2)))
    return moves


# --------------------------------------------------------------------------- clearing


def _special_area(grid, cell, special):
    r, c = cell
    if special == LINE_H:
        return [(r, k) for k in range(N)]
    if special == LINE_V:
        return [(k, c) for k in range(N)]
    if special == BOMB:
        return [(r + dr, c + dc) for dr in range(-BOMB_REACH, BOMB_REACH + 1)
                for dc in range(-BOMB_REACH, BOMB_REACH + 1)
                if abs(dr) + abs(dc) <= BOMB_REACH and in_board(r + dr, c + dc)]
    if special == PRISM:
        # caught in a blast, a prism wipes whichever colour is most common
        counts = [0] * KINDS
        for row in grid:
            for g in row:
                if g is not None and g.kind >= 0:
                    counts[g.kind] += 1
        kind = max(range(KINDS), key=lambda k: counts[k])
        return [(rr, cc) for rr in range(N) for cc in range(N)
                if grid[rr][cc] is not None and grid[rr][cc].kind == kind]
    return []


def _expand(grid, plan: ClearPlan, seeds):
    """Chain reaction: any special gem in the cleared set fires and clears more."""
    frontier = []
    for cell in seeds:
        plan.cells.add(cell)
        plan.depth.setdefault(cell, 0)
        frontier.append(cell)
    fired = set()
    depth = 0
    while frontier:
        nxt = []
        for cell in frontier:
            g = grid[cell[0]][cell[1]]
            if g is None or g.special == PLAIN or cell in fired:
                continue
            fired.add(cell)
            plan.activations.append((cell, g.special, plan.depth[cell]))
            plan.bonus += 40 if g.special != PRISM else 120
            for cc in _special_area(grid, cell, g.special):
                if grid[cc[0]][cc[1]] is None:
                    continue
                if cc not in plan.cells:
                    plan.cells.add(cc)
                    plan.depth[cc] = plan.depth[cell] + 1
                    nxt.append(cc)
        frontier = nxt
        depth += 1
        if depth > 80:
            break


def plan_matches(grid, prefer=()) -> ClearPlan:
    """Resolve the normal matches currently on the board.

    ``prefer`` lists the cells the player just moved: a special gem is born
    there when it is part of the match, which feels like the player made it.
    """
    plan = ClearPlan()
    groups = find_matches(grid)
    if not groups:
        return plan
    plan.groups = groups
    seeds = set()
    for g in groups:
        seeds |= g.cells
    _expand(grid, plan, sorted(seeds))
    for g in groups:
        spawn = _spawn_for(grid, g, prefer)
        if spawn is None:
            continue
        cell, kind, special = spawn
        if cell in plan.spawns:
            continue
        plan.spawns[cell] = (kind, special)
        plan.bonus += 20 if special != PRISM else 60
    return plan


def _spawn_for(grid, g: Group, prefer):
    """Pick the special gem (if any) a match leaves behind, and where it appears."""
    if g.longest >= 5:
        special = PRISM
        kind = PRISM_KIND
        run = max((r for r in g.horiz + g.vert), key=len)
        anchor = run[len(run) // 2]
        cands = [c for c in run]
    elif g.pivot is not None:
        special = BOMB
        kind = g.kind
        anchor = g.pivot
        cands = [g.pivot]
    elif g.longest == 4:
        run = max((r for r in g.horiz + g.vert), key=len)
        horizontal = run in g.horiz
        special = LINE_V if horizontal else LINE_H   # the blast runs across the match
        kind = g.kind
        anchor = run[1]
        cands = list(run)
    else:
        return None
    for p in prefer:
        if p in cands and grid[p[0]][p[1]] is not None and grid[p[0]][p[1]].special == PLAIN:
            return p, kind, special
    if grid[anchor[0]][anchor[1]].special == PLAIN:
        return anchor, kind, special
    for c in cands:
        if grid[c[0]][c[1]].special == PLAIN:
            return c, kind, special
    return None


def plan_swap_special(grid, a, b) -> ClearPlan:
    """Resolve swapping a prism or two special gems (called after the swap is applied to the grid)."""
    plan = ClearPlan()
    ga, gb = grid[a[0]][a[1]], grid[b[0]][b[1]]
    if ga.special == PRISM or gb.special == PRISM:
        prism_cell, other_cell = (a, b) if ga.special == PRISM else (b, a)
        other = grid[other_cell[0]][other_cell[1]]
        plan.prism_from = prism_cell
        if other.special == PRISM:
            seeds = [(r, c) for r in range(N) for c in range(N) if grid[r][c] is not None]
        else:
            seeds = [(r, c) for r in range(N) for c in range(N)
                     if grid[r][c] is not None and grid[r][c].kind == other.kind]
            seeds += [prism_cell]
        plan.bonus += 80
        # the prism itself must not re-trigger its "most common colour" blast
        _expand_without(grid, plan, seeds, prism_cell)
        return plan
    # two special gems traded: both fire where they landed
    _expand(grid, plan, [a, b])
    return plan


def _expand_without(grid, plan: ClearPlan, seeds, skip_cell):
    """Like ``_expand`` but the swapped-in prism cell is cleared without firing again."""
    for cell in seeds:
        plan.cells.add(cell)
        plan.depth.setdefault(cell, 0)
    fired = {skip_cell}
    frontier = [c for c in seeds if c != skip_cell]
    depth = 0
    while frontier and depth < 80:
        nxt = []
        for cell in frontier:
            g = grid[cell[0]][cell[1]]
            if g is None or g.special == PLAIN or cell in fired:
                continue
            fired.add(cell)
            plan.activations.append((cell, g.special, plan.depth[cell]))
            plan.bonus += 40 if g.special != PRISM else 120
            for cc in _special_area(grid, cell, g.special):
                if grid[cc[0]][cc[1]] is not None and cc not in plan.cells:
                    plan.cells.add(cc)
                    plan.depth[cc] = plan.depth[cell] + 1
                    nxt.append(cc)
        frontier = nxt
        depth += 1


# --------------------------------------------------------------------------- gravity & refill


def apply_clear(grid, plan: ClearPlan, factory=Gem):
    """Remove cleared gems and drop in the specials the plan creates."""
    for r, c in plan.cells:
        grid[r][c] = None
    for (r, c), (kind, special) in plan.spawns.items():
        grid[r][c] = factory(kind, special)


def collapse(grid, rng, factory=Gem):
    """Let gems fall and refill from the top.

    ``rng`` is one set of dice, or a list with one for each column: then a column
    gets the same gems in the same order whatever happens in the others.
    Returns a list of ``(gem, from_row, to_row, col)``; refills start above the
    board (negative rows) so they can be animated falling in.
    """
    dice = rng if isinstance(rng, list) else [rng] * N
    moves = []
    for c in range(N):
        write = N - 1
        for r in range(N - 1, -1, -1):
            g = grid[r][c]
            if g is None:
                continue
            if r != write:
                grid[write][c] = g
                grid[r][c] = None
                moves.append((g, r, write, c))
            write -= 1
        missing = write + 1
        for k in range(missing):
            row = missing - 1 - k          # fill from the lowest empty cell upwards
            g = factory(dice[c].randrange(KINDS), PLAIN)
            grid[row][c] = g
            moves.append((g, -1 - k, row, c))
    return moves


# --------------------------------------------------------------------------- setup helpers


def random_board(rng: random.Random, factory=Gem):
    """A fresh board with no matches and at least one valid move."""
    while True:
        grid = [[None] * N for _ in range(N)]
        for r in range(N):
            for c in range(N):
                banned = set()
                if c >= 2 and grid[r][c - 1].kind == grid[r][c - 2].kind:
                    banned.add(grid[r][c - 1].kind)
                if r >= 2 and grid[r - 1][c].kind == grid[r - 2][c].kind:
                    banned.add(grid[r - 1][c].kind)
                choices = [k for k in range(KINDS) if k not in banned]
                grid[r][c] = factory(rng.choice(choices), PLAIN)
        if find_moves(grid):
            return grid


def reshuffle(grid, rng: random.Random):
    """Permute the gems in place until there are no matches and at least one move.

    Returns a list of ``(gem, (old_r, old_c), (new_r, new_c))`` for animating.
    """
    cells = [(r, c) for r in range(N) for c in range(N) if grid[r][c] is not None]
    gems = [grid[r][c] for r, c in cells]
    for _ in range(400):
        order = gems[:]
        rng.shuffle(order)
        for (r, c), g in zip(cells, order, strict=True):
            grid[r][c] = g
        if not any_match(grid) and find_moves(grid):
            break
    else:
        # extremely unlikely: repaint plain gems until the layout works
        while True:
            for r, c in cells:
                grid[r][c].kind = rng.randrange(KINDS) if grid[r][c].special != PRISM else PRISM_KIND
            if not any_match(grid) and find_moves(grid):
                break
    old = {id(g): cell for cell, g in zip(cells, gems, strict=True)}
    return [(grid[r][c], old[id(grid[r][c])], (r, c)) for r, c in cells]

"""What a run of Serpent has to say about itself once it is over: how it ended, whether there was a way out, and one true thing to try next time.

Only the rules are looked at here, never the picture.
"""

from __future__ import annotations

from .layouts import COLS, ROWS

ENOUGH = 30                                          # a place with so many free cells is room enough for anybody
FRESH = 1.6                                          # so many seconds long new pots are to blame for a run that ends in one of them
NEW = 10                                             # who has eaten less than this has just begun
WORDS = {"wall": "You hit the edge", "pot": "You hit a pot", "body": "You bit your own tail"}
SIDES = {(-1, 0): "left", (1, 0): "right", (0, -1): "up", (0, 1): "down"}


def many(n: int, what: str) -> str:
    return f"{n:,} {what}{'' if n == 1 else 's'}"


def clock(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m}:{s:02d}"


def beside(g, c, d) -> tuple[int, int] | None:
    """The cell next to another one, or None if that is beyond the edge."""
    x, y = c[0] + d[0], c[1] + d[1]
    if g.wrap:
        return x % COLS, y % ROWS
    return (x, y) if 0 <= x < COLS and 0 <= y < ROWS else None


def room(g, start) -> int:
    """How many free cells can be reached from here, no more than it takes to be enough. Beside the tip of its tail there is always a way on,
    because that keeps moving away."""
    full = set(g.body) | set(g.obstacles)
    tail, need = g.body[-1], min(ENOUGH, len(g.body) + 2)
    seen, todo = {start}, [start]
    while todo and len(seen) < need:
        here = todo.pop()
        for d in SIDES:
            c = beside(g, here, d)
            if c == tail and len(g.body) > 3:
                return need
            if c is not None and c not in seen and c not in full:
                seen.add(c)
                todo.append(c)
    return need if len(seen) >= need else len(seen)


def ways(g) -> list[tuple]:
    """Which ways were still open when it ran into something, those with the most room first: (where to, how many cells). Turning back isn't one."""
    head, neck = g.body[0], g.body[1] if len(g.body) > 1 else None
    out = []
    for d in SIDES:
        c = beside(g, head, d)
        if c is None or c == neck or c in g.obstacles or c in g.body[:-1]:
            continue
        out.append((d, room(g, c)))
    return sorted(out, key=lambda w: -w[1])


def heading(g) -> str:
    """How the run is headed."""
    return "New best" if g.beaten else WORDS[g.hit[1]]


def advice(g) -> tuple[str, tuple | None]:
    """One true thing to take from the run: in words, and the way that it points at on the plan of how it ended."""
    need = min(ENOUGH, len(g.body) + 2)
    open_ = [d for d, cells in ways(g) if cells >= need]
    if not open_:
        return "There was no way out any more. Keep one open next to your tail.", None
    if g.hit[1] == "pot" and g.run_time - g.set_at < FRESH:
        return "New pots show two seconds before they are in the way. Be elsewhere by then.", None
    turn = f"Turning {SIDES[open_[0]]} was still possible.", open_[0]
    if g.eaten < NEW:
        return turn
    if g.wasted:
        return f"{many(g.wasted, 'golden fruit')} faded. {'It was' if g.wasted == 1 else 'Each was'} worth five to nine others.", None
    if g.best_streak < 5:
        return "Eat before the ring round the next fruit closes, and your points grow up to five times.", None
    return turn

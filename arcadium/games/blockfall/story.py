"""How a run went, in words: what it is called when it is over, and one thing that would help in the next one.

This knows the rules and the game's counters, and nothing about pictures: both windows say the same.
"""

from __future__ import annotations

from typing import NamedTuple

from . import logic as L

GOAL = 150                      # lines to the end of Marathon
EACH = 30                       # and to every hour of it
HOURS = ("dawn", "noon", "dusk", "the northern lights", "the stars")
FULL = ("Full at dawn", "Full at noon", "Full at dusk", "Full under the northern lights", "Full among the stars")
KEYS = {                        # what one presses to (drop, put aside, turn the other way)
    "keyboard": ("Space", "C", "Z"), "gamepad": ("A", "X", "Y"),
    "mouse": ("A flick down", "The right button", "The wheel"), "touch": ("A flick down", "A flick up", "A tap on the left side")}
SAFE = 12                       # rows: from here on nobody wants to be told anything


class Clear(NamedTuple):
    """Rows that let their light go."""

    at: float                   # seconds into the run
    rows: int                   # how many at once
    spin: bool                  # by an amethyst that was turned into its place
    hour: int                   # and in which hour of the day


def clock(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m}:{s:02d}"


def many(n: int, one: str, more: str | None = None) -> str:
    return f"{n} {one if n == 1 else more or one + 's'}"


def hour_of(lines: int) -> int:
    """The hour of the day that Marathon has come to after so many lines (0-4)."""
    return min(max(lines, 0) // EACH, len(HOURS) - 1)


def heights(grid) -> list[int]:
    """How many rows high each column stands."""
    return [next((L.ROWS - y for y in range(L.ROWS) if grid[y][c]), 0) for c in range(L.COLS)]


def gaps(grid) -> int:
    """How many places are empty that have a stone somewhere above them."""
    return sum(not grid[y][c] for c, tall in enumerate(heights(grid)) for y in range(L.ROWS - tall, L.ROWS))


def tower(grid) -> int:
    """By how many rows the highest column stands over what the others come to on the average."""
    tall = sorted(heights(grid))
    return round(tall[-1] - sum(tall[:-1]) / (L.COLS - 1))


def in_fours(clears) -> int:
    """How many of a hundred lines went four at a time."""
    lines = sum(c.rows for c in clears)
    return round(100 * sum(c.rows for c in clears if c.rows == 4) / lines) if lines else 0


def pace(pieces: int, seconds: float) -> int:
    """Pieces a minute."""
    return round(60 * pieces / seconds) if seconds >= 1.0 else 0


# ---------------------------------------------------------------------------- while it lasts
def hints(g) -> list:
    """What would help just now, the most useful first: (its name, in words)."""
    if max(heights(g.grid)) > SAFE:
        return []
    device = g.input.last_device
    drop, hold, back = KEYS.get(device, KEYS["keyboard"])
    out = []
    if device in ("mouse", "touch") and not g.led and g.pieces >= 4:
        out.append(("hand", "Take hold of a piece anywhere: drag it to its place, tap to turn it, flick it down to drop it."))
    if not g.drops and g.pieces >= 6:
        out.append(("drop", f"{drop} drops a piece at once, and counts two points for every row."))
    if not g.holds and g.pieces >= 14:
        out.append(("hold", f"{hold} puts a piece aside until it fits."))
    if not g.quads and len(g.clears) >= 5:
        out.append(("four", "Keep one column open for the long piece: four rows at once are worth eight times one."))
    if not g.backs and g.pieces >= 40:
        out.append(("back", f"{back} turns a piece the other way."))
    if g.quads and not g.twists and g.level >= 4:
        out.append(("twist", "Turn an amethyst into a gap just before it settles: two rows that way count more than four."))
    return out


# ---------------------------------------------------------------------------- when it is over
def title(g) -> str:
    """What the run is called."""
    better = g.beaten and g.before is not None
    if g.ultra:
        return "Full before the sun was back" if g.time_left > 0 else "Your best two minutes" if better else "The sun is back"
    if g.lines >= GOAL:
        return "Faster than ever" if g.fast and g.run_time < g.fast else "Your brightest run yet" if better else "From dawn to the stars"
    if better:
        return "Your best run yet"
    if 0 < g.far < g.lines:
        return "Further than ever"
    return "Full before sunrise" if g.lines < 10 else "So close to the end" if g.lines >= GOAL - 10 else FULL[hour_of(g.lines)]


def tip(g) -> str:
    """And what is left to say. It never says again what it said after either of the last two runs."""
    fits = _won(g) if g.lines >= GOAL and not g.ultra else _time_up(g) if g.ultra and g.time_left <= 0 else _full(g)
    g.told, words = next((f for f in fits if f[0] not in g.told_before), fits[0])
    return words


def _tools(g) -> list:
    """What somebody has never tried."""
    drop, hold, back = KEYS.get(g.input.last_device, KEYS["keyboard"])
    out = []
    if not g.holds and g.pieces >= 25:
        out.append(("hold", f"{hold} puts a piece aside until it fits. You never did that."))
    if not g.quads and g.lines >= 12:
        out.append(("four", "Four rows at once are worth eight times one: keep a column open for the long piece."))
    if g.drops * 3 < g.pieces and g.pieces >= 25:
        out.append(("drop", f"{drop} drops a piece at once, and that counts two points for every row."))
    if not g.backs and g.pieces >= 40:
        out.append(("back", f"{back} turns a piece the other way: once that way is as good as three times this way."))
    return out


def _full(g) -> list:
    """The window was full: why, and how far it would have been."""
    fits, buried, high = [], gaps(g.grid), tower(g.grid)
    if high >= 6:
        fits.append(("tower", f"One column stood {high} rows over the others. Fill the low places first."))
    if buried >= 8:
        fits.append(("gaps", f"{buried} gaps lay buried under your stones. Keep the top level, and every kind fits somewhere."))
    fits += _tools(g)
    if g.level >= 10:
        fits.append(("ahead", "At this speed, decide where a piece goes while it still waits in the window on the right."))
    if g.ultra:                                             # (from here on at least three are always true)
        fits.append(("safe", f"There were {clock(g.time_left)} left. A window that is half empty has time for everything."))
    else:
        n = hour_of(g.lines) + 1
        left = min(n * EACH, GOAL) - g.lines
        fits.append(("far", f"{many(left, 'more line')}, and you would have seen " + ("all of it." if n == len(HOURS) else f"{HOURS[n]}.")))
    fits += [("next", "Five pieces wait on the right: look at the second one as well before you let go of the first."),
             ("low", "It gets faster every ten lines. Whoever stays low has time to think.")]
    return fits


def _time_up(g) -> list:
    fits = _tools(g)
    if g.quads >= 2:
        fits.append(("again", "Four rows after four rows count half as much again, if nothing smaller comes between."))
    n = pace(g.pieces, g.run_time)
    fits += [("pace", f"That was {n} pieces a minute. Every one that you drop at once makes room for another."),
             ("twist", "An amethyst that you turn into a gap counts more than four rows, if it fills two."),
             ("row", "One full row after the other counts more every time, even if it is only one.")]
    return fits


def _won(g) -> list:
    fits = []
    if g.fast and g.run_time < g.fast:
        fits.append(("fast", f"The time to beat was {clock(g.fast)}. Now it is {clock(g.run_time)}."))
    share = in_fours(g.clears)
    if share >= 40:
        fits.append(("fours", f"{share} of a hundred lines went four at a time. That is where the points are."))
    fits += [("time", f"{clock(min(g.run_time, g.fast or g.run_time))} is the time to beat." if g.run_time >= 1 else "Now try it against the clock."),
             ("ultra", "Now something short: Ultra has two minutes, and an eclipse."),
             ("all", "Every hour of the day has its light again.")]
    return fits

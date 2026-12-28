"""When each thing of a turn is seen and heard.

The rules settle a turn all at once. For the eye and the ear it has an order: your blow swings and lands, then whoever is left
answers, one shortly after the other; a shot leaves, crosses the room and hurts when it gets there. ``beats`` puts what a turn
has brought (``World.events``) into that order. It reads and never changes: the rules are a whole turn ahead of the picture, and
nothing waits for it.
"""

from __future__ import annotations

import math

BLOW = 0.08              # seconds from a blow's beginning until it lands
ANSWER = 0.05            # and from then until the first of them answers
APART = 0.055            # between one of them and the next
LAST = 0.30              # but nobody begins later than this
SURPRISE = 0.16          # a chest that has just turned out to have teeth shows them first
SWALLOW = 0.45           # from the cork until a potion does its work
SPREAD = 0.045           # the ring of a scroll of Fire takes this long over a tile
OWN = ("alert", "windup", "fuse", "bolt", "charge", "reveal")            # what somebody does of their own accord


def flight(x0: float, y0: float, x1: float, y1: float) -> float:
    """Seconds a shot is on its way."""
    return 0.07 + 0.026 * math.hypot(x1 - x0, y1 - y0)


def beats(events, px: int, py: int) -> list:
    """(seconds from now, event, what brought it about) for everything a turn has brought, in the order the rules told it."""
    out: list = []
    at = 0.0                                                             # when what is told now takes place
    free = 0.02                                                          # and when the next of them may begin
    by = None
    burns = any(e[0] == "fire" for e in events)

    def begin() -> float:
        nonlocal free
        now, free = min(free, LAST), free + APART
        return now

    for i, e in enumerate(events):
        k = e[0]
        last = events[i - 1][0] if i else ""
        then = events[i + 1][0] if i + 1 < len(events) else ""
        when = at
        if k == "bump":
            if e[1] == "player":
                when, at, by = 0.0, BLOW, e
                free = max(free, BLOW + ANSWER)
            else:
                when = at + SURPRISE if last == "reveal" else at + 0.05 * _run(e[1]) if last == "charge" else begin()
                at, by = when + BLOW, e
        elif k in OWN:
            when = at = 0.0 if not i else begin()
            by = e
            if k == "bolt":
                at = when + flight(*e[1:5])
        elif k == "hit":
            if burns and e[4] == "fire" and last != "explode" and (by is None or by[0] != "explode"):
                when = 0.04 + SPREAD * math.dist(e[1:3], (px, py))       # as far as the ring has come
                at = when
                free = max(free, when + ANSWER)
            elif by is not None and by[0] == "explode":
                when = at + 0.05
        elif k == "death":
            if last != "hit":                                            # a keg goes off by itself
                when = at = begin()
            else:
                when = out[-1][0]
        elif k == "explode":
            when = at = out[-1][0] if out else 0.0
            by = e
        elif k == "summon":
            if last not in ("hit", "summon"):
                at = begin()
            when = at + 0.05 * (last == "summon")
            at = when
        elif k == "drain" and last != "hurt":
            when = at = begin()
            by = e
        elif k == "hurt" and then in ("dark", "poison"):
            when = at = max(at, 0.04)
            by = (then,)
        elif k == "heal":
            when = SWALLOW
        out.append((when, e, by))
    return out


def _run(m) -> int:
    """How many tiles somebody has just come."""
    return max(0, round(max(abs(m.x - m.rx), abs(m.y - m.ry))) - 1)

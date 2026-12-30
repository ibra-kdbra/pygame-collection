"""How Python passes from thread to thread while something is made beside the game."""

from __future__ import annotations

import contextlib
import sys
import threading

TURN = 0.0005                   # seconds the two threads take turns at while something is being made

_turns = threading.Lock()
_makers = 0                     # threads making something now, and how long a turn was before the first of them
_usual = 0.005


@contextlib.contextmanager
def short_turns():
    """While this lasts, Python passes from thread to thread ten times as often as usual. A frame that is being drawn has to
    ask for its turn dozens of times, and at the usual 5 ms a wait it would stutter whenever something is made beside it."""
    global _makers, _usual
    with _turns:
        if not _makers:
            _usual = sys.getswitchinterval()
            sys.setswitchinterval(TURN)
        _makers += 1
    try:
        yield
    finally:
        with _turns:
            _makers -= 1
            if not _makers:
                sys.setswitchinterval(_usual)

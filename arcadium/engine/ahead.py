"""Things made ahead of time, one after another, on a background thread.

A game asks for what it will need soon (the next stage while the results show, every stage's textures while the
menu is up) and takes it when it needs it. Nothing made here may use OpenGL: meshes and ``textures.Later`` upload
themselves when first drawn. A thing asked for by name is made once, whoever wants it.
"""

from __future__ import annotations

import contextlib
import sys
import threading

WAITING, MAKING, DONE = "waiting", "making", "done"
TURN = 0.0002                   # seconds the two threads take turns at while something is being made

_turns = threading.Lock()
_makers = 0                     # threads making something now, and how long a turn was before the first of them
_usual = 0.005


@contextlib.contextmanager
def _short_turns():
    """While this lasts, Python passes from thread to thread far more often than usual. A frame that is being drawn has to ask for its
    turn dozens of times, and at the usual 5 ms a wait it would stutter whenever something is made beside it.

    ``TURN`` has to be shorter than most array operations take. Each of those lets go of Python's lock for a moment and takes it back
    before anybody else is awake, and a thread that is woken like that begins to wait anew. Only one that has waited for a whole turn in
    peace is given the next. At 0.5 ms single frames waited for up to 64 ms while a hall was built, at 0.2 ms for no more than 25."""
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


class _Item:
    __slots__ = ("make", "state", "value", "error", "event")

    def __init__(self, make):
        self.make = make
        self.state = WAITING
        self.value = self.error = None
        self.event = threading.Event()


class Ahead:
    """``ask`` for things by name, ``get`` them later: straight away if they are done, else as soon as they are.

    With ``threaded=False`` nothing happens until ``get``, which then makes the thing itself: the same results in the
    same order every time, for tests and screenshots.
    """

    def __init__(self, threaded: bool = True):
        self.threaded = threaded
        self._items: dict = {}
        self._queue: list = []
        self._lock = threading.Lock()
        self._worker = None

    def ask(self, name, make, first: bool = False) -> None:
        """Queue ``make()`` under ``name``, unless it has been asked for already. ``first``: before everything else that
        is still waiting, even if it was asked for long ago."""
        with self._lock:
            if name in self._items:
                if first and self._items[name].state == WAITING and name in self._queue:
                    self._queue.remove(name)
                    self._queue.insert(0, name)
                return
            self._items[name] = _Item(make)
            self._queue.insert(0 if first else len(self._queue), name)
            if self.threaded and self._worker is None:
                self._worker = threading.Thread(target=self._work, name="arcadium-ahead", daemon=True)
                self._worker.start()

    def idle(self) -> bool:
        """Whether nothing is waiting and nothing is being made."""
        with self._lock:
            return self._worker is None and not self._queue

    def has(self, name) -> bool:
        """Whether it has been asked for, made or not, and not been let go of."""
        return name in self._items

    def ready(self, name) -> bool:
        """Whether ``get(name)`` would return without a wait (always, when nothing is threaded)."""
        if not self.threaded:
            return True
        item = self._items.get(name)
        return item is not None and item.state == DONE

    def get(self, name, make=None):
        """The thing called ``name``: made here and now if its turn hasn't come, waited for if it is being made."""
        with self._lock:
            item = self._items.get(name)
            if item is None:
                if make is None:
                    raise KeyError(name)
                item = self._items[name] = _Item(make)
            mine = item.state == WAITING
            if mine:
                item.state = MAKING
        if mine:
            self._make(item)
        else:
            item.event.wait()
        if item.error is not None:
            raise item.error
        return item.value

    def cancel(self, name) -> bool:
        """Forget a thing whose turn hasn't come yet; False if it is made, being made or was never asked for."""
        with self._lock:
            item = self._items.get(name)
            if item is None or item.state != WAITING:
                return False
            del self._items[name]
            if name in self._queue:
                self._queue.remove(name)
            return True

    def drop(self, name):
        """Forget a thing and return it (None if it was never made), so the owner can release it."""
        with self._lock:
            item = self._items.pop(name, None)
        if item is None or item.state == WAITING:
            return None
        item.event.wait()
        return item.value

    def release(self) -> None:
        """Stop after the thing being made, and release everything that was."""
        with self._lock:
            self._queue.clear()
            names = list(self._items)
        for name in names:
            thing = self.drop(name)
            if hasattr(thing, "release"):
                thing.release()

    @staticmethod
    def _make(item) -> None:
        try:
            item.value = item.make()
        except Exception as e:  # noqa: BLE001 - handed to whoever asks for it
            item.error = e
        item.make = None
        item.state = DONE
        item.event.set()

    def _work(self) -> None:
        with _short_turns():
            self._make_all()

    def _make_all(self) -> None:
        while True:
            with self._lock:
                item = None
                while self._queue and item is None:
                    item = self._items.get(self._queue.pop(0))
                    if item is not None and item.state != WAITING:
                        item = None
                if item is None:
                    self._worker = None
                    return
                item.state = MAKING
            self._make(item)

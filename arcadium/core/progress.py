"""Trophies and the daily challenge: the layer above single runs.

Games award their own trophies with ``GameScene.unlock(id)``; this module
stores them, announces them, and awards the collection-wide ones (play ten
games, keep a daily streak, ...). The daily challenge picks one game, one mode
and one seed per calendar day from the games that opt in (``GameInfo.daily``),
walking through every eligible game before any repeats.
"""

from __future__ import annotations

import datetime as _dt
import random
import time
import zlib
from dataclasses import dataclass

META_ID = "arcadium"          # storage key for collection-wide trophies
DAYS_KEPT = 60                # daily history entries kept in the save
RECENT_KEPT = 12              # recent personal bests kept for the profile


def _meta_achievements():
    from ..games.base import Achievement

    return [
        Achievement("first_run", "First steps", "Finish a run in any game."),
        Achievement("explorer", "Explorer", "Play 10 different games."),
        Achievement("grand_tour", "Grand tour", "Play every game in the collection."),
        Achievement("daily_first", "Daily habit", "Finish a daily challenge."),
        Achievement("streak_3", "On a roll", "Play the daily challenge three days in a row."),
        Achievement("streak_7", "Seven days", "Play the daily challenge seven days in a row."),
        Achievement("bests_10", "Moving up", "Set 10 personal bests."),
        Achievement("trophies_25", "Collector", "Earn 25 trophies."),
        Achievement("trophies_100", "Trophy case", "Earn 100 trophies."),
    ]


META_ACHIEVEMENTS = None


def meta_achievements() -> list:
    global META_ACHIEVEMENTS
    if META_ACHIEVEMENTS is None:
        META_ACHIEVEMENTS = _meta_achievements()
    return META_ACHIEVEMENTS


# --------------------------------------------------------------------------- daily challenge
@dataclass(frozen=True)
class DailyChallenge:
    day: _dt.date
    game_id: str
    mode: str | None
    seed: int

    @property
    def key(self) -> str:
        return self.day.isoformat()


def daily_pool(games) -> list:
    """Games in the daily rotation, in a stable order."""
    return sorted((g for g in games if g.daily), key=lambda g: g.id)


def _cycle_order(cycle: int, n: int) -> list[int]:
    order = list(range(n))
    random.Random(zlib.crc32(f"arcadium-cycle-{cycle}".encode())).shuffle(order)
    return order


def challenge_for(day: _dt.date, games) -> DailyChallenge | None:
    """The challenge for ``day``: every eligible game once per cycle, no back-to-back repeats."""
    pool = daily_pool(games)
    if not pool:
        return None
    n = len(pool)
    cycle, pos = divmod(day.toordinal(), n)
    order = _cycle_order(cycle, n)
    if n > 1 and order[0] == _cycle_order(cycle - 1, n)[-1]:
        order[0], order[1] = order[1], order[0]  # the last game of one cycle never opens the next
    info = pool[order[pos]]
    seed = zlib.crc32(f"arcadium-daily-{day.isoformat()}".encode())
    return DailyChallenge(day, info.id, info.daily_mode, seed)


def today() -> _dt.date:
    return _dt.date.today()


# --------------------------------------------------------------------------- progress
class Progress:
    def __init__(self, app):
        self.app = app
        self._warned: set = set()
        self.this_run: list = []      # (title, description) of trophies earned since the last launch

    @property
    def storage(self):
        return self.app.storage

    # ------------------------------------------------------------------ trophies
    def has(self, game_id: str, ach_id: str) -> bool:
        return ach_id in self.storage.trophies(game_id)

    def earned(self, game_id: str) -> dict:
        return self.storage.trophies(game_id)

    def count(self) -> int:
        """Trophies held for what is in the collection now; a removed game's stay in the save but do not count."""
        from ..games.base import discover

        books = self.storage.data["trophies"]
        return sum(len(books.get(gid, ())) for gid in (META_ID, *(g.id for g in discover())))

    def total(self) -> int:
        from ..games.base import discover

        return len(meta_achievements()) + sum(len(g.achievements) for g in discover())

    def unlock(self, info, ach_id: str) -> bool:
        """Award ``ach_id`` from ``info`` (a GameInfo, or None for collection-wide trophies)."""
        game_id = info.id if info is not None else META_ID
        if self.has(game_id, ach_id):
            return False
        ach = info.achievement(ach_id) if info is not None else next(
            (a for a in meta_achievements() if a.id == ach_id), None)
        if ach is None:
            if (game_id, ach_id) not in self._warned:   # never crash a game over a typo; tests catch these
                self._warned.add((game_id, ach_id))
                print(f"[arcadium] unknown trophy '{ach_id}' in {game_id}")
            return False
        self.storage.trophies(game_id)[ach_id] = int(time.time())
        self.storage.mark_dirty()
        self.this_run.append((ach.title, ach.description))
        self.app.toasts.show(ach.title, (255, 122, 84), "trophy", 3.4, label="TROPHY UNLOCKED")
        self.app.audio.play("bell", 0.45)
        if info is not None or ach_id not in ("trophies_25", "trophies_100"):
            n = self.count()
            if n >= 25:
                self.unlock(None, "trophies_25")
            if n >= 100:
                self.unlock(None, "trophies_100")
        return True

    # ------------------------------------------------------------------ runs and sessions
    def game_launched(self) -> None:
        self.this_run = []

    def run_finished(self, scene, score, new_best: bool, submitted: bool = True) -> None:
        self.unlock(None, "first_run")
        meta = self.storage.meta
        if new_best:
            meta["bests"] = int(meta.get("bests", 0) or 0) + 1
            recent = meta.get("recent") if isinstance(meta.get("recent"), list) else []
            recent.insert(0, [scene.info.id, scene.mode, score, int(time.time())])
            meta["recent"] = recent[:RECENT_KEPT]
            self.storage.mark_dirty()
            if meta["bests"] >= 10:
                self.unlock(None, "bests_10")
        if scene.daily is not None and submitted:
            self.record_daily(scene.daily, score, scene.info)

    def session_ended(self) -> None:
        from ..games.base import discover

        games = discover()
        played = sum(1 for g in games if self.storage.plays(g.id) > 0)
        if played >= 10:
            self.unlock(None, "explorer")
        if games and played >= len(games):
            self.unlock(None, "grand_tour")

    def recent_bests(self) -> list:
        recent = self.storage.meta.get("recent")
        out = []
        if isinstance(recent, list):
            for item in recent:
                if isinstance(item, list) and len(item) == 4 and isinstance(item[0], str):
                    out.append(item)
        return out

    # ------------------------------------------------------------------ daily
    def challenge(self, day: _dt.date | None = None) -> DailyChallenge | None:
        from ..games.base import discover

        return challenge_for(day or today(), discover())

    def day_entry(self, key: str) -> dict | None:
        return self.storage.daily["days"].get(key)

    def record_daily(self, ch: DailyChallenge, score, info) -> bool:
        """Store a finished daily run. Returns True when it beats today's best."""
        if not isinstance(score, int | float) or isinstance(score, bool):
            return False
        daily = self.storage.daily
        days = daily["days"]
        entry = days.get(ch.key)
        if not isinstance(entry, dict) or entry.get("game") != ch.game_id:
            entry = days[ch.key] = {"game": ch.game_id, "mode": ch.mode, "best": None, "runs": 0}
        old = entry["best"]
        higher = info.ranks_higher(ch.mode)
        better = old is None or (score > old if higher else score < old)
        if better:
            entry["best"] = score
        entry["runs"] = int(entry.get("runs", 0)) + 1
        for key in sorted(days)[:-DAYS_KEPT]:
            del days[key]
        current, _ = self.streak(ch.day)
        daily["longest"] = max(int(daily.get("longest", 0)), current)
        self.storage.mark_dirty()
        self.unlock(None, "daily_first")
        if current >= 3:
            self.unlock(None, "streak_3")
        if current >= 7:
            self.unlock(None, "streak_7")
        return better

    def played_on(self, day: _dt.date) -> bool:
        entry = self.storage.daily["days"].get(day.isoformat())
        return isinstance(entry, dict) and entry.get("runs", 0) > 0

    def streak(self, day: _dt.date | None = None) -> tuple[int, int]:
        """(current streak, longest streak). Today still counts as open until it is over."""
        day = day or today()
        start = day if self.played_on(day) else day - _dt.timedelta(days=1)
        current = 0
        while self.played_on(start - _dt.timedelta(days=current)):
            current += 1
        longest = max(int(self.storage.daily.get("longest", 0)), current)
        return current, longest

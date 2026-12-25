"""Persistent save data: settings, best scores, play stats and per-game data.

Everything is JSON. On desktop it lives in the user's data directory; in the
browser it lives in ``localStorage``. Loaded data is treated as untrusted:
size-limited, type-checked, and anything unexpected falls back to defaults.
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path

from ..config import IS_WEB

SAVE_VERSION = 1
MAX_BYTES = 2_000_000  # refuse to parse absurdly large blobs
WEB_KEY = "arcadium.save.v1"


def _default_dir() -> Path:
    override = os.environ.get("ARCADIUM_SAVE_DIR")
    if override:
        return Path(override)
    home = Path.home()
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share"))
    return base / "arcadium"


def _clean(value, depth: int = 0):
    """Return a JSON-safe copy of ``value`` or ``None`` if it is not acceptable."""
    if depth > 8:
        return None
    if value is None or isinstance(value, bool | str):
        return value if not isinstance(value, str) else value[:4000]
    if isinstance(value, int):
        return max(-(10**15), min(10**15, value))
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, list):
        return [c for c in (_clean(v, depth + 1) for v in value[:5000]) if c is not None]
    if isinstance(value, dict):
        out = {}
        for k, v in list(value.items())[:5000]:
            if isinstance(k, str) and len(k) <= 128:
                c = _clean(v, depth + 1)
                if c is not None:
                    out[k] = c
        return out
    return None


def _clean_trophies(value) -> dict:
    out: dict = {}
    if isinstance(value, dict):
        for gid, book in value.items():
            if isinstance(book, dict):
                out[gid] = {k: v for k, v in book.items() if isinstance(v, int) and not isinstance(v, bool)}
    return out


def _clean_daily(value) -> dict:
    days: dict = {}
    longest = 0
    if isinstance(value, dict):
        raw = value.get("days")
        if isinstance(raw, dict):
            for key, day in raw.items():
                if len(key) == 10 and key[4] == "-" and key[7] == "-" and isinstance(day, dict) \
                        and isinstance(day.get("game"), str):
                    best = day.get("best")
                    runs = day.get("runs")
                    days[key] = {
                        "game": day["game"],
                        "mode": day.get("mode") if isinstance(day.get("mode"), str) else None,
                        "best": best if isinstance(best, int | float) and not isinstance(best, bool) else None,
                        "runs": runs if isinstance(runs, int) and not isinstance(runs, bool) and runs > 0 else 0,
                    }
        n = value.get("longest")
        longest = n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else 0
    return {"days": days, "longest": longest}


class Storage:
    def __init__(self, path: Path | None = None, memory: bool = False):
        self.memory = memory
        self.path = path or (_default_dir() / "save.json")
        self.data: dict = {}
        self.dirty = False
        self._since_save = 0.0
        self.load()

    # ------------------------------------------------------------------ io
    def _read_raw(self) -> str | None:
        if self.memory:
            return None
        if IS_WEB:
            try:
                import platform as web  # pygbag exposes the browser window here

                return web.window.localStorage.getItem(WEB_KEY)
            except Exception:
                return None
        try:
            if self.path.is_file() and self.path.stat().st_size <= MAX_BYTES:
                return self.path.read_text(encoding="utf-8")
        except OSError:
            return None
        return None

    def _write_raw(self, text: str) -> None:
        if self.memory:
            return
        if IS_WEB:
            try:
                import platform as web

                web.window.localStorage.setItem(WEB_KEY, text)
            except Exception:  # noqa: S110 - storage may be disabled in private mode
                pass
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, self.path)  # atomic: a crash never leaves half a file
        except OSError:
            pass

    def load(self) -> None:
        raw = self._read_raw()
        data = None
        if raw and len(raw) <= MAX_BYTES:
            try:
                data = _clean(json.loads(raw))
            except (ValueError, RecursionError):
                data = None
        if not isinstance(data, dict):
            data = {}
        data["version"] = SAVE_VERSION
        for key in ("settings", "games", "meta"):
            if not isinstance(data.get(key), dict):
                data[key] = {}
        if not isinstance(data.get("favorites"), list):
            data["favorites"] = []
        data["favorites"] = [f for f in data["favorites"] if isinstance(f, str)]
        data["trophies"] = _clean_trophies(data.get("trophies"))
        data["daily"] = _clean_daily(data.get("daily"))
        self.data = data

    def save(self) -> None:
        self._write_raw(json.dumps(self.data, separators=(",", ":")))
        self.dirty = False
        self._since_save = 0.0

    def mark_dirty(self) -> None:
        self.dirty = True

    def update(self, dt: float) -> None:
        """Debounced autosave: at most one write every two seconds."""
        if self.dirty:
            self._since_save += dt
            if self._since_save >= 2.0:
                self.save()

    def flush(self) -> None:
        if self.dirty:
            self.save()

    def reset(self) -> None:
        settings = self.data.get("settings", {})
        self.data = {"version": SAVE_VERSION, "settings": settings, "games": {}, "meta": {}, "favorites": [],
                     "trophies": {}, "daily": {"days": {}}}
        self.save()

    # ------------------------------------------------------------------ sections
    @property
    def settings(self) -> dict:
        return self.data["settings"]

    @property
    def meta(self) -> dict:
        return self.data["meta"]

    def trophies(self, game_id: str) -> dict:
        """``{achievement_id: unix_time}`` for one game (or ``"arcadium"`` for collection-wide trophies)."""
        book = self.data["trophies"]
        entry = book.get(game_id)
        if not isinstance(entry, dict):
            entry = book[game_id] = {}
        return entry

    @property
    def daily(self) -> dict:
        """``{"days": {"YYYY-MM-DD": {"game", "mode", "best", "runs"}}, "longest": n}``."""
        return self.data["daily"]

    def game(self, game_id: str) -> dict:
        games = self.data["games"]
        entry = games.get(game_id)
        if not isinstance(entry, dict):
            entry = games[game_id] = {}
        return entry

    def game_data(self, game_id: str) -> dict:
        """Free-form JSON dict a game may use for unlocks, options, etc."""
        entry = self.game(game_id)
        if not isinstance(entry.get("data"), dict):
            entry["data"] = {}
        return entry["data"]

    # ------------------------------------------------------------------ scores
    @staticmethod
    def _best_key(mode: str | None) -> str:
        return f"best:{mode}" if mode else "best"

    def best(self, game_id: str, mode: str | None = None):
        value = self.game(game_id).get(self._best_key(mode))
        return value if isinstance(value, int | float) and not isinstance(value, bool) else None

    def submit(self, game_id: str, score, mode: str | None = None, higher_is_better: bool = True) -> bool:
        """Record a finished run. Returns True when it is a new personal best."""
        if not isinstance(score, int | float) or isinstance(score, bool) or not math.isfinite(score):
            return False
        entry = self.game(game_id)
        key = self._best_key(mode)
        old = self.best(game_id, mode)
        better = old is None or (score > old if higher_is_better else score < old)
        if better:
            entry[key] = score
        entry["runs"] = int(entry.get("runs", 0) or 0) + 1
        entry["last"] = int(time.time())
        self.mark_dirty()
        return better and (old is not None or (score > 0 if higher_is_better else True))

    def rename_mode(self, game_id: str, old: str | None, new: str | None) -> None:
        """Move a best score saved under a mode's old name, unless the new name already has one."""
        games = self.data["games"]
        entry = games.get(game_id)
        if not isinstance(entry, dict):
            return
        old_key, new_key = self._best_key(old), self._best_key(new)
        if old_key not in entry or old_key == new_key:
            return
        value = entry.pop(old_key)
        if self.best(game_id, new) is None and isinstance(value, int | float) and not isinstance(value, bool):
            entry[new_key] = value
        self.mark_dirty()

    def record_play(self, game_id: str, seconds: float) -> None:
        entry = self.game(game_id)
        entry["plays"] = int(entry.get("plays", 0) or 0) + 1
        entry["time"] = round(float(entry.get("time", 0) or 0) + max(0.0, seconds), 1)
        entry["last"] = int(time.time())
        self.mark_dirty()

    def plays(self, game_id: str) -> int:
        v = self.game(game_id).get("plays", 0)
        return v if isinstance(v, int) else 0

    # ------------------------------------------------------------------ favorites
    def is_favorite(self, game_id: str) -> bool:
        return game_id in self.data["favorites"]

    def toggle_favorite(self, game_id: str) -> bool:
        favs = self.data["favorites"]
        if game_id in favs:
            favs.remove(game_id)
            result = False
        else:
            favs.append(game_id)
            result = True
        self.mark_dirty()
        return result


class Settings:
    """Typed, clamped view over ``storage.settings``."""

    DEFAULTS = {
        "master": 0.8,
        "music": 0.6,
        "sfx": 0.8,
        "fullscreen": False,
        "show_fps": False,
        "screen_shake": True,
        "reduced_motion": False,
        "particles": 1.0,  # 0.25 .. 1.0 density
        "crt": False,
        "graphics": "auto",  # 3D quality in the engine window: auto, low, medium or high
        "gpu": False,      # GPU effects (OpenGL / WebGL shaders)
    }

    def __init__(self, storage: Storage):
        self.storage = storage
        s = storage.settings
        for key, default in self.DEFAULTS.items():
            value = s.get(key, default)
            if isinstance(default, bool):
                value = value if isinstance(value, bool) else default
            elif isinstance(default, float):
                value = float(value) if isinstance(value, int | float) and not isinstance(value, bool) else default
                value = max(0.0, min(1.0, value))
            elif not isinstance(value, str):
                value = default
            s[key] = value

    def __getitem__(self, key: str):
        return self.storage.settings.get(key, self.DEFAULTS[key])

    def __setitem__(self, key: str, value) -> None:
        self.storage.settings[key] = value
        self.storage.mark_dirty()

    @property
    def shake(self) -> float:
        if not self["screen_shake"] or self["reduced_motion"]:
            return 0.0
        return 1.0

"""The finished audio that ships with the game: recorded songs in layers, and recorded sound effects.

Everything is made by ``tools/audio`` and lives in ``arcadium/assets/audio``. A song is a set of stems of the same
length which repeat without a seam. They are mixed here, a third of a second at a time, so they can never drift apart,
and each is turned up or down by the scene's *intensity* (0..1, see ``Audio.intensity``): Neon Highway brings its lead
in at speed, Lantern Maze loses its tune when the oil runs low.
"""

from __future__ import annotations

import io
import threading
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import pygame

ROOT = Path(__file__).resolve().parent.parent / "assets" / "audio"
CHUNK = 0.35                 # seconds mixed at a time
OVERLAP = 512                # samples each piece of a long file runs into the next (see tools/audio/kit.py, write_looped)
KEEP = 2                     # decoded songs kept in memory
ALWAYS = ((0.0, 1.0),)

# song -> {stem: how loud it is at each intensity, as (intensity, gain) points}
SONGS: dict[str, dict] = {
    "arcadium": {"all": ALWAYS},
    "neon_highway": {"road": ALWAYS, "drive": ((0.18, 0.0), (0.45, 1.0)), "flat_out": ((0.62, 0.0), (0.82, 1.0))},
    "lantern_maze": {"steps": ALWAYS, "tune": ((0.3, 1.0), (0.75, 0.0)), "dread": ((0.1, 0.0), (0.7, 1.0))},
}
# every other game's theme is named after the game; its second layer comes in when the scene sets ``Audio.intensity``
SONGS.update({p.name: {"base": ALWAYS, "lift": ((0.0, 0.35), (0.4, 1.0))} for p in sorted((ROOT / "music").glob("*")) if p.name not in SONGS})
# the composed song to play if the files are missing: "arcade" unless it says otherwise here
INSTEAD = {"arcadium": "menu", "hyperdrive": "space",
           **dict.fromkeys(("neon_highway", "blockfall", "dune_runner", "rush_hour", "serpent"), "retro"),
           **dict.fromkeys(("astro_drift", "brickstorm", "grid_defense", "hex_pulse", "neon_arena", "sky_ace", "spectre_hunter"), "action"),
           **dict.fromkeys(("lantern_maze", "block_roll", "bubble_pop", "crate_pusher", "depths", "dots_boxes", "flutter", "four_up",
                            "gem_cascade", "grove_quest", "marble_tilt", "minefield", "noughts", "pair_up", "patience",
                            "rps_duel", "skyline_stack", "tile_slide", "twofold", "word_rescue"), "calm")}

_decoded: dict[tuple, list] = {}


def stem_path(song: str, stem: str) -> Path:
    return ROOT / "music" / song / f"{stem}.ogg"


def has_song(song: str | None) -> bool:
    return song in SONGS and all(stem_path(song, s).is_file() for s in SONGS[song])


@lru_cache(maxsize=1)
def effects() -> dict[str, list[Path]]:
    """Every recorded effect: its name and its takes."""
    out: dict[str, list[Path]] = {}
    for p in sorted((ROOT / "sfx").glob("*.ogg")):
        out.setdefault(p.name.split(".")[0], []).append(p)
    return out


def gain(points, x: float) -> float:
    return float(np.interp(x, [p[0] for p in points], [p[1] for p in points]))


def read(path: Path) -> np.ndarray:
    """A long recording as int16 stereo. pygame locks the mixer for as long as it decodes a file, a quarter of a second
    for a song, so it is done piece by piece: every piece starts with an Ogg page marked as the first of a stream."""
    data = path.read_bytes()
    starts, i = [], data.find(b"OggS")
    while i >= 0:
        if data[i + 5] & 2:
            starts.append(i)
        i = data.find(b"OggS", i + 4)
    pieces = []
    for a, b in zip(starts, [*starts[1:], len(data)], strict=True):
        x = pygame.sndarray.array(pygame.mixer.Sound(file=io.BytesIO(data[a:b])))
        pieces.append((x if x.ndim == 2 else np.stack([x, x], axis=1))[:, :2])
        time.sleep(0.002)                                                    # let the game at the mixer
    k = round(OVERLAP * pygame.mixer.get_init()[0] / 44100)
    ramp = np.linspace(0, 1, k)[:, None]
    tails = [x[-k:] for x in pieces]
    out = [x[:-k].copy() for x in pieces]
    for i, x in enumerate(out):
        x[:k] = tails[i - 1] * (1 - ramp) + x[:k] * ramp
    return np.concatenate(out)


def loop(key: str, make, rate: int) -> np.ndarray:
    """The recorded loop called ``key``, or the one ``make`` synthesizes if there is none."""
    path = ROOT / "loops" / f"{key}.ogg"
    if not path.is_file():
        return make(rate)
    x = read(path)
    return x if x.dtype.kind == "f" else x.astype(np.float32) / 32768


def _decode(song: str, key: tuple, box: list) -> None:
    try:
        stems = [read(stem_path(song, stem)) for stem in SONGS[song]]
        n = min(len(a) for a in stems)
        box[0] = [a[:n] for a in stems]
        _decoded[key] = box[0]
        for old in list(_decoded)[:-KEEP]:
            _decoded.pop(old, None)
    except Exception:  # an unreadable file only silences the music
        box[0] = False


def stream(song: str, rate: int, intensity):
    """The song from its first bar, over and over, as float stereo chunks. Yields ``False`` while the files are being
    read. ``intensity()`` is asked before each chunk, and the stems glide to their new level across it."""
    key = (song, rate)
    box = [_decoded.get(key)]
    if box[0] is None:
        threading.Thread(target=_decode, args=(song, key, box), name="arcadium-song", daemon=True).start()
        while box[0] is None:
            yield False
    stems = box[0]
    while not stems:
        yield False
    curves = list(SONGS[song].values())
    scale = 1.0 if stems[0].dtype.kind == "f" else 1 / 32768
    n, size, at = len(stems[0]), int(CHUNK * rate), 0
    level = [gain(c, intensity()) for c in curves]
    ramp = np.linspace(0, 1, size, dtype=np.float32)[:, None]
    while True:
        want = [gain(c, intensity()) for c in curves]
        idx = np.arange(at, at + size) % n
        out = np.zeros((size, 2), np.float32)
        for x, a, b in zip(stems, level, want, strict=True):
            if a > 0.0 or b > 0.0:
                out += x[idx] * ((a + (b - a) * ramp) * scale)
        level, at = want, (at + size) % n
        yield out

"""Render Arcadium's sounds for review: spectrogram sheets, level metrics and optional WAV files.

    python tools/audio_report.py OUT_DIR                 # shared sound library
    python tools/audio_report.py OUT_DIR --games         # plus every sound the games define
    python tools/audio_report.py OUT_DIR --music         # plus 20 s of every music track
    python tools/audio_report.py OUT_DIR --wav           # also write .wav files

Each tile shows a spectrogram (log frequency, 40 Hz to 16 kHz) above the
waveform envelope, with the name, length and loudness. ``metrics.csv`` lists
loudness, peak, spectral centroid and the share of energy above 6 kHz.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import wave
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pygame  # noqa: E402

from arcadium.core import dsp, sfx  # noqa: E402

SR = 44100
TILE_W, TILE_H = 300, 150


def spectrogram(x: np.ndarray, sr: int, width: int, height: int) -> np.ndarray:
    """Log-frequency magnitude image (height x width) in dB, -90..0."""
    m = x.mean(axis=1) if x.ndim == 2 else x
    win = 1024
    hop = max(64, (len(m) - win) // max(1, width - 1)) if len(m) > win else 64
    if len(m) < win:
        m = np.pad(m, (0, win - len(m)))
    frames = 1 + (len(m) - win) // hop
    idx = np.arange(win)[None, :] + hop * np.arange(frames)[:, None]
    spec = np.abs(np.fft.rfft(m[idx] * np.hanning(win), axis=1)) + 1e-9
    freqs = np.fft.rfftfreq(win, 1 / sr)
    rows = np.geomspace(40, 16000, height)[::-1]
    bins = np.clip(np.searchsorted(freqs, rows), 0, len(freqs) - 1)
    img = 20 * np.log10(spec[:, bins].T / (spec.max() + 1e-9))
    cols = np.linspace(0, frames - 1, width).astype(int)
    return np.clip(img[:, cols], -75, 0)


def tile(name: str, x: np.ndarray, sr: int, font) -> pygame.Surface:
    surf = pygame.Surface((TILE_W, TILE_H))
    surf.fill((14, 14, 18))
    spec = spectrogram(x, sr, TILE_W - 8, 90)
    k = (spec + 75) / 75
    rgb = np.stack([np.clip(k * 1.6 - 0.2, 0, 1) * 255, np.clip(k * 1.3 - 0.35, 0, 1) * 255,
                    np.clip(k * 0.9 + 0.1 - k ** 3, 0, 1) * 200], axis=2).astype(np.uint8)
    img = pygame.surfarray.make_surface(np.transpose(rgb, (1, 0, 2)))
    surf.blit(img, (4, 22))
    m = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    cols = np.array_split(m, TILE_W - 8)
    for i, c in enumerate(cols):
        h = int(min(1.0, float(c.max()) if len(c) else 0.0) * 34)
        pygame.draw.line(surf, (120, 200, 160), (4 + i, 132 - h // 2), (4 + i, 132 + h // 2))
    label = f"{name}  {len(x) / sr:.2f}s  {dsp.loudness(x, sr):.1f} dB"
    surf.blit(font.render(label, True, (235, 235, 240)), (6, 3))
    return surf


def metrics(x: np.ndarray, sr: int) -> dict:
    m = x.mean(axis=1) if x.ndim == 2 else x
    spec = np.abs(np.fft.rfft(m)) ** 2
    fr = np.fft.rfftfreq(len(m), 1 / sr)
    total = spec.sum() + 1e-12
    return dict(seconds=round(len(m) / sr, 3), loudness=round(dsp.loudness(x, sr), 1),
                peak=round(float(np.abs(x).max()), 3), centroid=int((spec * fr).sum() / total),
                above_6k=round(float(spec[fr > 6000].sum() / total * 100), 2))


def write_wav(path: Path, x: np.ndarray, sr: int) -> None:
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def game_specs() -> dict:
    """Sounds the games define, collected by starting each game headless."""
    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.base import discover

    app = App(headless=True, storage=Storage(memory=True))
    found = {}
    for info in discover():
        try:
            app.launch(info, info.modes[0] if info.modes else None)
            app.step(2)
        except Exception as exc:  # report and continue
            print(f"  {info.id}: {exc!r}")
        for name, spec in app.audio._custom.items():
            if not name.startswith("note:"):
                found[f"{info.id}/{name}"] = spec
        app.audio._custom.clear()
        app.back_to_hub()
        app.step(1)
    return found


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out")
    ap.add_argument("--games", action="store_true", help="include sounds defined by the games")
    ap.add_argument("--music", action="store_true", help="include the music tracks")
    ap.add_argument("--wav", action="store_true", help="also write WAV files")
    args = ap.parse_args(argv)
    if args.out.startswith("-"):
        ap.error("output folder must not start with '-'")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    pygame.init()
    font = pygame.font.Font(None, 18)
    items: list[tuple[str, np.ndarray]] = []
    for name, fn in sfx.RECIPES.items():
        items.append((name, sfx.render(fn, SR, 1.0, 0, name)))
    if args.games:
        for name, spec in game_specs().items():
            items.append((name, sfx.render(spec, SR, 1.0, 0, name)))
    if args.music:
        from arcadium.core import music

        for name in music.SONGS:
            items.append((f"music/{name}", music.preview(name, SR, seconds=20.0)))
    rows = []
    for name, x in items:
        rows.append((name, metrics(x, SR)))
        if args.wav:
            write_wav(out / (name.replace("/", "__") + ".wav"), x, SR)
    per_sheet = 24
    cols = 4
    for s in range(0, len(items), per_sheet):
        chunk = items[s:s + per_sheet]
        sheet = pygame.Surface((cols * (TILE_W + 6) + 6, math.ceil(len(chunk) / cols) * (TILE_H + 6) + 6))
        sheet.fill((30, 30, 36))
        for i, (name, x) in enumerate(chunk):
            r, c = divmod(i, cols)
            sheet.blit(tile(name, x, SR, font), (6 + c * (TILE_W + 6), 6 + r * (TILE_H + 6)))
        pygame.image.save(sheet, str(out / f"sheet_{s // per_sheet + 1:02d}.png"))
    with open(out / "metrics.csv", "w", encoding="utf-8") as f:
        f.write("name,seconds,loudness,peak,centroid,above_6k\n")
        for name, m in rows:
            f.write(f"{name},{m['seconds']},{m['loudness']},{m['peak']},{m['centroid']},{m['above_6k']}\n")
    print(f"{len(items)} sounds -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

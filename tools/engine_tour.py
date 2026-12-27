"""Play every game for a few seconds in the real window and report what happened.

    python tools/engine_tour.py                      # all games, 8 s each, engine window
    python tools/engine_tour.py --seconds 15 hyperdrive neon_highway
    python tools/engine_tour.py --classic            # the same tour in the classic window

For each game it launches the game from the launcher, presses keys and clicks at
random (enough to start most games and move around), measures the frame rate,
saves a screenshot and goes back to the launcher. A crash is caught, recorded
with its traceback, and the tour moves on.

Writes ``OUT/report.md`` (default OUT: ./tour-<date>-<time>) with one row per game,
plus a screenshot per game and the launcher. Uses a fresh save folder inside OUT,
so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import os
import random
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

KEYS = ("K_SPACE", "K_RETURN", "K_LEFT", "K_RIGHT", "K_UP", "K_DOWN", "K_a", "K_d", "K_w", "K_s", "K_z", "K_x")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("games", nargs="*", help="game ids (default: all)")
    p.add_argument("--seconds", type=float, default=8.0, help="seconds per game")
    p.add_argument("--out", default=None, help="folder for the report and screenshots")
    p.add_argument("--classic", action="store_true", help="tour the classic window instead of the engine")
    p.add_argument("--audio", action="store_true", help="play sound during the tour")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine; for checking the tool)")
    args = p.parse_args(argv)

    out = Path(args.out or time.strftime("tour-%Y%m%d-%H%M%S")).resolve()
    out.mkdir(parents=True, exist_ok=True)
    os.environ["ARCADIUM_SAVE_DIR"] = str(out / "save")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

    import numpy as np
    import pygame

    from arcadium.app import App
    from arcadium.config import MAX_DT
    from arcadium.games.base import by_id, discover
    from arcadium.hub.routes import role

    rng = random.Random(args.seed)
    if args.headless:
        os.environ["SDL_AUDIODRIVER"] = "dummy"
        app = App(headless=True, audio=False, strict=True, engine=not args.classic)
    else:
        app = App(audio=args.audio, strict=True, engine=False if args.classic else None)
    mode_name = "engine" if app.engine is not None else "classic"
    if args.headless and app.engine is not None:
        app.engine.set_quality("high")      # a window keeps the player's own setting, since its frame rate is measured
    if app.engine is not None:
        from arcadium.shell.home import ShellHome

        home = ShellHome(app)
        info_line = f"{app.engine.info.get('GL_RENDERER')} · {app.engine.info.get('GL_VERSION')}"
    else:
        from arcadium.hub.home import HomeScene

        home = HomeScene(app)
        info_line = "classic window"
    app.push(home, fade=False)
    print(f"Tour in the {mode_name} window: {info_line}")

    def window_size():
        return app.engine.window_size if app.engine is not None else app.screen.get_size()

    def shot(name: str) -> str:
        path = out / f"{name}.png"
        if app.engine is not None:
            img = app.engine.read()
            surf = pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (img.shape[1], img.shape[0]), "RGB")
        else:
            surf = app.screen
        pygame.image.save(surf, str(path))
        return path.name

    def run_for(seconds: float, poke: bool) -> tuple[float, float]:
        """Run the app in real time; returns (average fps, worst frame ms)."""
        clock = pygame.time.Clock()
        end = time.perf_counter() + seconds
        frames, worst, next_poke = 0, 0.0, 0.0
        start = time.perf_counter()
        while time.perf_counter() < end and app.running:
            raw = clock.tick(240) / 1000.0
            t = time.perf_counter() - start
            if poke and t >= next_poke:
                next_poke = t + rng.uniform(0.15, 0.45)
                k = getattr(pygame, rng.choice(KEYS))
                pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
                pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))
                if rng.random() < 0.3:
                    w, h = window_size()
                    pos = (rng.uniform(0.2, 0.8) * w, rng.uniform(0.2, 0.8) * h)
                    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(3, 3), buttons=(0, 0, 0)))
                    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
                    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1))
            f0 = time.perf_counter()
            app.frame(min(raw, MAX_DT) if raw > 0 else 1 / 60)
            worst = max(worst, (time.perf_counter() - f0) * 1000)
            frames += 1
        span = max(time.perf_counter() - start, 1e-6)
        return frames / span, worst

    rows = []
    fps, worst = run_for(3.0, poke=False)
    rows.append(("(launcher)", "ok", fps, worst, shot("00_launcher"), ""))
    print(f"  launcher          {fps:6.1f} fps  worst {worst:6.1f} ms")
    games = [by_id(g) for g in args.games] if args.games else discover()
    for i, info in enumerate(games, 1):
        if info is None:
            continue
        status, note, fps, worst, picture = "ok", "", 0.0, 0.0, ""
        try:
            mode = info.modes[info.default_mode] if info.modes else None
            app.launch(info, mode)
            while role(app.top) == "help":
                app.pop()
            fps, worst = run_for(args.seconds, poke=True)
            picture = shot(f"{i:02d}_{info.id}")
            if app.current_game is None:
                status, note = "left early", "the game closed or returned to the launcher by itself"
        except Exception:  # noqa: BLE001 - record the crash and carry on with the next game
            status = "CRASH"
            note = traceback.format_exc().strip().splitlines()[-1]
            (out / f"{i:02d}_{info.id}_traceback.txt").write_text(traceback.format_exc(), encoding="utf-8")
        try:
            app.back_to_hub()
            run_for(0.5, poke=False)
        except Exception:  # noqa: BLE001 - a broken launcher ends the tour
            status = "CRASH"
            note += " | launcher failed afterwards: " + traceback.format_exc().strip().splitlines()[-1]
            rows.append((info.id, status, fps, worst, picture, note))
            break
        rows.append((info.id, status, fps, worst, picture, note))
        print(f"  {info.id:18} {fps:6.1f} fps  worst {worst:6.1f} ms  {status} {note}")

    w, h = window_size()
    lines = [f"# Tour report ({mode_name} window)", "",
             f"- Date: {time.strftime('%Y-%m-%d %H:%M')}",
             f"- Renderer: {info_line}",
             f"- Window: {w}x{h}",
             f"- Python {sys.version.split()[0]}, pygame-ce {pygame.version.ver}, {sys.platform}",
             f"- {args.seconds:g} s per game with random keys and clicks", "",
             "| Game | Status | Avg FPS | Worst frame (ms) | Screenshot | Note |", "|---|---|---|---|---|---|"]
    for gid, status, fps, worst, picture, note in rows:
        lines.append(f"| {gid} | {status} | {fps:.0f} | {worst:.0f} | {picture} | {note} |")
    crashes = sum(1 for r in rows if r[1] == "CRASH")
    slow = [r[0] for r in rows if r[2] and r[2] < 55]
    lines += ["", f"Crashes: {crashes}. Below 55 FPS: {', '.join(slow) if slow else 'none'}."]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    app.storage.flush()
    print(f"\nReport: {out / 'report.md'}")
    app.release_scenes()
    pygame.quit()
    return 1 if crashes else 0


if __name__ == "__main__":
    raise SystemExit(main())

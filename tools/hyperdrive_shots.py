"""Fly Hyperdrive through its five sectors in the engine window and save a screenshot of each, plus a sheet.

    python tools/hyperdrive_shots.py                      # 1920x1080, into ./hyperdrive-shots
    python tools/hyperdrive_shots.py --size 2560x1440 --seconds 6 --out shots
    python tools/hyperdrive_shots.py --headless           # offscreen (for checking the tool)

The game is the real one: a small autopilot steers for the gaps and the orbs, so
the frames show the game as it plays. The last shot is a crash. Uses a fresh save
folder inside OUT, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def pilot(g) -> int:
    """Which way to steer (-1, 0 or 1): towards the clearest line through the hazards ahead, by the orbs."""
    import numpy as np

    from arcadium.games.hyperdrive.game import LANE, SHIP_HX

    xs = np.linspace(-LANE, LANE, 63)
    cost = np.abs(xs - g.x) * 0.02
    reach = max(25.0, g.v * 1.1)
    for o in g.obs:
        ahead = o.d - g.dist
        if -1.5 < ahead < reach:
            near = 1.0 / (1.0 + max(ahead, 0.0) / 10.0)         # the next row matters most
            cost += (np.abs(xs - o.x) < o.hx + SHIP_HX + 0.35) * 10.0 * near
    for x, d, _spin, taken in g.orbs:
        ahead = d - g.dist
        if not taken and 0 < ahead < reach:
            cost -= (np.abs(xs - x) < 1.0) * 0.5 / (1.0 + ahead / 10.0)
    target = float(xs[int(np.argmin(cost))])
    gap = target - g.x - g.vx / 11.0                            # where the ship would stop if it let go now
    return 1 if gap > 0.2 else -1 if gap < -0.2 else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--seconds", type=float, default=4.0, help="seconds of flying in each sector before its shot")
    p.add_argument("--out", default="hyperdrive-shots", help="folder for the screenshots")
    p.add_argument("--mode", default="Normal", choices=("Normal", "Insane"))
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    args = p.parse_args(argv)
    size = tuple(int(v) for v in args.size.lower().split("x"))
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    os.environ["ARCADIUM_SAVE_DIR"] = str(out / "save")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"

    import pygame

    from arcadium.app import App
    from arcadium.games.base import by_id
    from arcadium.games.hyperdrive.art3d import sector_for
    from arcadium.games.hyperdrive.game import SECTOR_TIME, Obs

    app = App(headless=args.headless, audio=False, engine=True, window_size=size)
    if app.engine is None:
        print("The engine window needs OpenGL 4.3.")
        return 1
    app.storage.game("hyperdrive")["seen_help"] = True
    app.launch(by_id("hyperdrive"), args.mode)
    app.step(2)
    g = app.current_game
    held: set = set()

    def hold(keys) -> None:
        for k in held - keys:
            pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))
        for k in keys - held:
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
        held.clear()
        held.update(keys)

    def fly(frames: int) -> float:
        t0 = time.perf_counter()
        for _ in range(frames):
            if not g.dead:
                steer = pilot(g)
                hold({pygame.K_RIGHT} if steer > 0 else {pygame.K_LEFT} if steer < 0 else set())
            app.step(1)
        return frames / (time.perf_counter() - t0)

    def save(name: str):
        img = app.engine.read()
        surf = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
        path = out / f"{name}.png"
        pygame.image.save(surf, str(path))
        return surf, path

    app.step(30)
    save("start")
    hold({pygame.K_RIGHT})                                  # steering launches the run
    app.step(3)
    shots = []
    for n in range(5):
        if n:                                               # skip to just before the next sector
            g.run_time = SECTOR_TIME * n - 0.5
        fps = fly(int(args.seconds * 60))
        look = sector_for(g.view.shown())
        surf, path = save(f"sector{n + 1}-{look.key}")
        shots.append(surf)
        print(f"sector {n + 1} ({look.name}): {fps:.0f} fps, {'crashed' if g.dead else 'flying'}, saved {path}")
        if g.dead:
            return 1
    hold(set())
    # a block straight ahead: the crash, a third of a second in
    g.obs.append(Obs("cube", g.x, g.dist + g.v * 0.1 + 1.5, 0.9, 0.85, 1.7, 0, -1))
    app.step(24)
    surf, path = save("crash")
    shots.append(surf)
    print(f"crash: saved {path}")
    w, h = shots[0].get_size()
    sheet = pygame.Surface((w, h // 2 * 3))                 # two columns, three rows, each shot at half size
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w // 2, h // 2)), ((i % 2) * w // 2, (i // 2) * h // 2))
    pygame.image.save(sheet, str(out / "sectors.png"))
    print(f"sheet: {out / 'sectors.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

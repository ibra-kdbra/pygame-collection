"""Fly Hex Pulse in the engine and save its moments, with a sheet of them all.

    python tools/hex_pulse_shots.py                          # 1920x1080, into ./hex-pulse-shots
    python tools/hex_pulse_shots.py --size 3840x2160 --out shots

The game is the real one: before the first key, the five places, the fall between two, and an end with the way that was open. Nothing is
hit until then. Uses a save kept in memory, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080")
    p.add_argument("--out", default="hex-pulse-shots")
    args = p.parse_args(argv)
    os.environ["SDL_AUDIODRIVER"] = "dummy"

    import numpy as np
    import pygame

    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.base import by_id
    from arcadium.games.hex_pulse.track import PLACES

    size = tuple(int(v) for v in args.size.split("x"))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    st = Storage(memory=True)
    st.game("hex_pulse")["seen_help"] = True
    st.game_data("hex_pulse")["reached"] = len(PLACES) - 1
    app = App(headless=True, audio=False, engine=True, storage=st, window_size=size)
    if app.engine is None:
        print("The engine needs OpenGL 4.3.")
        return 1
    app.engine.set_quality("high")
    app.input.last_device = "keyboard"
    random.seed(8)
    app.launch(by_id("hex_pulse"), "Normal")
    g = app.current_game
    kept = []

    def keep(name: str) -> None:
        a = np.ascontiguousarray(app.engine.read())
        im = pygame.image.frombytes(a.tobytes(), (a.shape[1], a.shape[0]), "RGB")
        pygame.image.save(im, str(out / f"{name}.png"))
        kept.append(im)

    app.step(60)
    keep("start")
    for i, name in enumerate(PLACES):
        if i:
            app.launch(by_id("hex_pulse"), "Normal", replace=True)
            while app.current_game in (g, None):
                app.step(1)
            g = app.current_game
            for _ in range(i):
                g.choose(1)
        g._hits = lambda row: False
        g.started = True
        app.step(300)
        keep(name)
    while g.fall > 1.5:
        app.step(1)
    keep("fall")
    del g._hits
    while not g.dead:
        app.step(1)
    app.step(75)
    keep("end")

    w, h = 960, round(960 * size[1] / size[0])
    sheet = pygame.Surface((w * 2, h * 4))
    for i, im in enumerate(kept):
        sheet.blit(pygame.transform.smoothscale(im, (w, h)), (i % 2 * w, i // 2 * h))
    pygame.image.save(sheet, str(out / "sheet.jpg"))
    print(f"{len(kept)} pictures and sheet.jpg in {out}")
    app.running = False
    return 0


if __name__ == "__main__":
    sys.exit(main())

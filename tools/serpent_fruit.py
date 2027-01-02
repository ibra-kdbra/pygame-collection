"""Take the small pictures of Serpent's fruit that its interface shows: ``python tools/serpent_fruit.py`` writes
``arcadium/assets/serpent/fruit.png``, all six beside each other, 128 pixels each.

They are the game's own fruit, drawn by the game's own renderer on nothing at all: whatever has a depth afterwards is fruit.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import numpy as np  # noqa: E402

SIDE, FINE = 128, 6                                  # pixels in the end, and how much finer they are drawn
POSE = {"mandarin": (0.5, 1.05), "strawberry": (3.0, 1.05), "plum": (0.9, 0.95), "dragon": (0.3, 0.95), "gold": (0.0, 1.0), "slow": (0.0, 0.92)}            # turned by, and how big


def main() -> int:
    import pygame

    from arcadium.app import App
    from arcadium.engine.frame import DEFAULT_POST, Frame
    from arcadium.engine.renderer3d import Camera, PointLight, Renderer3D
    from arcadium.games.serpent import art3d, fruit3d
    from arcadium.games.serpent.houses3d import House

    app = App(headless=True, audio=False, engine=True, window_size=(1280, 720))
    if app.engine is None:
        print("This needs OpenGL 4.3.")
        return 1
    host = app.engine
    n = SIDE * FINE
    house = House(host.ctx, "palm")
    fruit = fruit3d.Fruit(host.ctx, house.green)
    env = art3d.environment(host.ctx, "palm")
    r = Renderer3D(host.ctx, (n, n), shadow_size=2048, cascades=1)
    r.sky, r.shadow_near, r.shadow_distance = False, 0.5, 6.0
    frame, target = Frame(host.ctx, (n, n), 0), host.ctx.simple_framebuffer((n, n), 4)
    frame.post = {**DEFAULT_POST, **art3d.POST, "bloom": 0.0, "vignette": 0.0, "exposure": 1.1}
    cam = Camera(position=(0.0, 1.20, 1.15), target=(0.0, 0.095, 0.0), fov=10.5, near=0.2, far=10.0)
    out = pygame.Surface((SIDE * len(fruit3d.FRUIT), SIDE), pygame.SRCALPHA)
    for i, kind in enumerate(fruit3d.FRUIT):
        turn, size = POSE[kind]
        r.begin(cam, env, lights=[PointLight((0.5, 0.05, 0.6), (200, 215, 255), 1.6, 2.0), PointLight((-0.3, 0.9, 0.5), (255, 240, 220), 0.8, 2.0)], time=0.0)
        fruit.draw(r, kind, 0.0, 0.0, turn, size)
        frame.begin()
        r.render(frame)
        frame.end(target)
        rgb = np.frombuffer(target.read(components=3), np.uint8).reshape(n, n, 3)[::-1].astype(np.float64)
        there = (np.frombuffer(frame.depth.read(), np.float32).reshape(n, n)[::-1] < 1.0).astype(np.float64)

        def small(v):
            return v.reshape(SIDE, FINE, SIDE, FINE, -1).mean(axis=(1, 3))

        a = small(there)
        rgba = np.dstack([small(rgb * there[..., None]) / np.maximum(a, 1e-3), a * 255])          # (only what is there counts for its colour)
        out.blit(pygame.image.frombuffer((np.clip(rgba, 0, 255) + 0.5).astype(np.uint8).tobytes(), (SIDE, SIDE), "RGBA"), (i * SIDE, 0), special_flags=pygame.BLEND_RGBA_MAX)
    path = ROOT / "arcadium" / "assets" / "serpent" / "fruit.png"
    path.parent.mkdir(exist_ok=True)
    pygame.image.save(out, str(path))
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

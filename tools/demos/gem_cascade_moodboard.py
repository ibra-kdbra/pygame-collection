"""Compose the Gem Cascade mood board from engine renders (docs/remakes/gem-cascade.md).

    python tools/demos/gem_cascade_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by gem_cascade_target.py, one per ``--look``: afternoon.png (the target picture), morning.png,
night.png, powers.png and stones.png at 1920x1080, wide.png (2560x720), tall.png (720x1280), and today.png, a screenshot of the
game as it is now. The board is drawn by the engine.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import numpy as np  # noqa: E402
import pygame  # noqa: E402

W, H = 2400, 4230
TEXT, DIM, FAINT = (250, 246, 240), (216, 206, 196), (170, 158, 150)
WARM, COOL = (255, 196, 110), (110, 214, 226)
HOURS = [("morning", "Morning · Moves", "Thirty swaps, in clear light", [(226, 204, 172), (214, 226, 236), (70, 128, 205), (236, 228, 214), (56, 60, 70)]),
         ("afternoon", "Afternoon · Timed", "Ninety seconds of low sun", [(255, 214, 162), (222, 172, 118), (98, 88, 92), (246, 196, 108), (10, 110, 130)]),
         ("night", "Night · Zen", "Lamps, and stones that hold their own light", [(255, 172, 92), (62, 56, 70), (9, 16, 42), (150, 200, 255), (120, 70, 40)])]
PILLARS = ["Water carries them", "Light goes through", "Black stone, white marble", "Same rules, same scores"]
CHANGES = ["A fountain wall where today a flat grid of drawings hangs on black",
           "Cut stones: light goes in, bounces about inside and comes out in colours",
           "The time and the level are water in two glass columns beside the wall",
           "Six cuts with six outlines: told apart without their colours",
           "Powers wear gold: an arrowed bar for a row or column, a star for a burst",
           "The same board, moves, points, levels, trophies and saves"]
DETAILS = [("stones", (0.38, 0.50, 0.24), "Cut stones", "Every facet is really there, and the light finds its own way out"),
           ("stones", (0.05, 0.13, 0.30), "Water and basalt", "Threads of water run between the seats, with gold at every corner"),
           ("powers", (0.35, 0.05, 0.32), "Powers in gold", "A bar, a star, and a prism that splits light into all its colours"),
           ("afternoon", (0.27, 0.665, 0.30), "The pool", "The water falls, foams and mirrors the lowest rows")]


def wrap(c, text: str, width: float, size: int) -> list[str]:
    rows, row = [], ""
    for word in text.split():
        trial = (row + " " + word).strip()
        if row and c.measure(trial, size) > width:
            rows.append(row)
            trial = word
        row = trial
    return [*rows, row]


def main() -> int:
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    from arcadium.engine import Window, textures
    from arcadium.engine.canvas import Canvas

    pygame.init()
    flat = pygame.surfarray.array3d(pygame.image.load(src / "powers.png")).astype(np.float32) @ np.array((0.30, 0.59, 0.11), np.float32)
    pygame.image.save(pygame.surfarray.make_surface(np.repeat(flat[..., None], 3, 2).astype(np.uint8)), src / "grey.png")
    win = Window((W, H), headless=True)
    c = Canvas(win.ctx)
    tex = {p.stem: textures.load(win.ctx, p, mipmaps=True) for p in src.glob("*.png")}
    c.begin(win.screen, (W, H))
    c.gradient(0, 0, W, H, (44, 34, 30), (12, 9, 9))

    def head(text, x, y):
        c.text(text, x, y, 20, FAINT, weight="semibold", tracking=0.12)

    c.text("GEM CASCADE", 80, 120, 30, WARM, weight="bold", tracking=0.18)
    c.text("The salsabil", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same rules, points, trophies and saves.", 80, 250, 28, DIM)
    x = W - 80 - sum(c.measure(p, 22, "semibold") + 44 for p in PILLARS) - 36
    for p in PILLARS:
        w = c.measure(p, 22, "semibold") + 44
        c.rect(x, 150, w, 54, (255, 255, 255, 22), radius=27, border=1.2, border_color=(255, 255, 255, 40))
        c.text(p, x + 22, 177, 22, TEXT, weight="semibold", anchor="middle")
        x += w + 12
    y, wide = 300.0, W - 160.0
    c.image(tex["afternoon"], 80, y, wide, wide * 9 / 16, radius=24)
    y += wide * 9 / 16 + 44
    c.text("Target frame: two powers going off in Timed, played by the game's own rules and rendered by the engine", 80, y, 22, DIM)
    y += 76
    head("THREE MODES, THREE HOURS", 80, y)
    tw = (wide - 60) / 3
    th = tw * 9 / 16
    for i, (key, name, line, pal) in enumerate(HOURS):
        bx, by = 80 + i * (tw + 30), y + 24
        c.image(tex[key], bx, by, tw, th, radius=16)
        c.text(name, bx, by + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, by + th + 66, 19, FAINT)
        for j, col in enumerate(pal):
            c.rect(bx + j * 62, by + th + 84, 54, 26, col, radius=8)
    y += 24 + th + 170
    head("WHAT IT IS MADE OF", 80, y)
    mw = (wide - 90) / 4
    for i, (key, (px, py, pw), name, line) in enumerate(DETAILS):
        bx = 80 + i * (mw + 30)
        c.image(tex[key], bx, y + 24, mw, mw * 0.62, src=(px, py, px + pw, py + pw * 0.62 * 16 / 9), radius=14)
        c.text(name, bx, y + mw * 0.62 + 62, 24, TEXT, weight="bold")
        for k, part in enumerate(wrap(c, line, mw, 19)):
            c.text(part, bx, y + mw * 0.62 + 94 + k * 26, 19, FAINT)
    y += mw * 0.62 + 200
    high = 470.0
    head("ANY WINDOW: 32:9, AND A PHONE HELD UPRIGHT", 80, y)
    c.image(tex["wide"], 80, y + 24, high * 32 / 9, high, radius=16)
    c.image(tex["tall"], 80 + high * 32 / 9 + 30, y + 24, high * 9 / 16, high, radius=16)
    y += high + 90
    head("ALL SIX, WITH AND WITHOUT THEIR COLOURS", 80, y)
    c.image(tex["powers"], 80, y + 24, wide / 2 - 15, 330, src=(0.297, 0.085, 0.704, 0.314), radius=14)
    c.image(tex["grey"], 80 + wide / 2 + 15, y + 24, wide / 2 - 15, 330, src=(0.297, 0.085, 0.704, 0.314), radius=14)
    y += 330 + 90
    head("TODAY", 80, y)
    c.image(tex["today"], 80, y + 24, 560, 315, radius=14)
    head("WHAT CHANGES", 700, y)
    for k, line in enumerate(CHANGES):
        c.circle(708, y + 56 + k * 52, 6, COOL if k % 2 else WARM)
        c.text(line, 730, y + 64 + k * 52, 24, DIM)
    c.end()
    img = np.frombuffer(win.read(), np.uint8).reshape(H, W, 3)
    pygame.image.save(pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (W, H), "RGB"), str(out))
    print(f"saved {out}, the last line at {y + 340:.0f} of {H}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

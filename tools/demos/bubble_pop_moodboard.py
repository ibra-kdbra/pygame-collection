"""Compose the Bubble Pop mood board from engine renders (docs/remakes/bubble-pop.md).

    python tools/demos/bubble_pop_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by bubble_pop_target.py, one per ``--look``: morning.png (the target picture), evening.png, night.png,
burst.png and close.png at 1920x1080, wide.png (2560x720), tall.png (720x1280), and today.png, a screenshot of the game as it
is now. The board is drawn by the engine.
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
HOURS = [("morning", "Morning · Arcade", "The sun comes through the dome's glass", [(255, 232, 200), (92, 214, 196), (214, 190, 162), (74, 84, 88), (232, 178, 92)]),
         ("evening", "Evening · Puzzle", "Low, red light, and the lamps are lit", [(255, 160, 84), (222, 168, 136), (226, 128, 88), (236, 92, 84), (92, 58, 46)]),
         ("night", "Night · Arcade, from level 5", "Two lamps, and the moon in the steam", [(255, 176, 96), (104, 124, 190), (24, 32, 62), (10, 48, 78), (232, 178, 92)])]
PILLARS = ["Soap, not glass", "Every colour carries something", "Light you can see", "Same rules, same boards"]
CHANGES = ["The hot room of an old bathhouse where today coloured balls hang in a dark box",
           "Real soap film: it mirrors the windows, its colours flow, and it tears when it bursts",
           "A rose, a cornflower, lemon, laurel, lavender or orange blossom in every bubble",
           "Sunbeams in the steam, in the colours of the glass in the dome",
           "A marble lintel that comes down, a brass pipe that blows the next one",
           "The same rules, 15 boards, Arcade, bombs, wild ones, stones, trophies and saves"]
DETAILS = [("close", (0.20, 0.42, 0.42), "Soap film", "The windows in it, upright and upside down, and a flower behind it"),
           ("burst", (0.36, 0.20, 0.24), "A bubble goes", "The film tears from where it was hit and draws back"),
           ("morning", (0.365, 0.62, 0.26), "The pipe", "It turns on a ball joint; the next bubble waits in its dish"),
           ("morning", (0.66, 0.02, 0.32), "The dome", "Round eyes of coloured glass, and what they do to the steam")]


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
    flat = pygame.surfarray.array3d(pygame.image.load(src / "close.png")).astype(np.float32) @ np.array((0.30, 0.59, 0.11), np.float32)
    pygame.image.save(pygame.surfarray.make_surface(np.repeat(flat[..., None], 3, 2).astype(np.uint8)), src / "grey.png")
    win = Window((W, H), headless=True)
    c = Canvas(win.ctx)
    tex = {p.stem: textures.load(win.ctx, p, mipmaps=True) for p in src.glob("*.png")}
    c.begin(win.screen, (W, H))
    c.gradient(0, 0, W, H, (44, 34, 30), (12, 9, 9))

    def head(text, x, y):
        c.text(text, x, y, 20, FAINT, weight="semibold", tracking=0.12)

    c.text("BUBBLE POP", 80, 120, 30, WARM, weight="bold", tracking=0.18)
    c.text("The bathhouse", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same rules, boards, trophies and saves.", 80, 250, 28, DIM)
    x = W - 80 - sum(c.measure(p, 22, "semibold") + 44 for p in PILLARS) - 36
    for p in PILLARS:
        w = c.measure(p, 22, "semibold") + 44
        c.rect(x, 150, w, 54, (255, 255, 255, 22), radius=27, border=1.2, border_color=(255, 255, 255, 40))
        c.text(p, x + 22, 177, 22, TEXT, weight="semibold", anchor="middle")
        x += w + 12
    y, wide = 300.0, W - 160.0
    c.image(tex["morning"], 80, y, wide, wide * 9 / 16, radius=24)
    y += wide * 9 / 16 + 44
    c.text("Target frame: a rose is about to go up, played by the game's own rules and rendered by the engine", 80, y, 22, DIM)
    y += 76
    head("THREE HOURS OF ONE ROOM", 80, y)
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
    head("WITH AND WITHOUT THEIR COLOURS", 80, y)
    c.image(tex["close"], 80, y + 24, wide / 2 - 15, 330, src=(0.0, 0.46, 1.0, 0.99), radius=14)
    c.image(tex["grey"], 80 + wide / 2 + 15, y + 24, wide / 2 - 15, 330, src=(0.0, 0.46, 1.0, 0.99), radius=14)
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

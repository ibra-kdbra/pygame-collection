"""Compose the Four Up mood board from engine renders (docs/remakes/four-up.md).

    python tools/demos/four_up_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by four_up_target.py, one per ``--look``: morning.png (the target picture), night.png, evening.png,
won.png, empty.png and discs.png at 1920x1080, wide.png (2560x720), tall.png (720x1280), and today.png, a screenshot of the game as it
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
HOURS = [("morning", "Morning · Vs CPU", "Clear sun from behind the frame", [(244, 232, 214), (236, 198, 150), (62, 57, 54), (206, 30, 30), (172, 214, 190)]),
         ("night", "Firing night · Vs CPU Hard", "One lamp, and the glow of the kiln", [(255, 214, 164), (255, 128, 48), (52, 70, 118), (150, 142, 132), (62, 57, 54)]),
         ("evening", "Evening · 2 Players", "The day's work done, time for a game", [(255, 200, 138), (240, 218, 196), (210, 160, 108), (124, 158, 138), (206, 148, 112)])]
PILLARS = ["Things you could pick up", "The sun keeps the board", "Two glazes, two signs", "Same rules, same CPU"]
CHANGES = ["A frame on a potter's bench where today a flat plate hangs on dark blue",
           "Discs of fired clay, dipped in glaze, thick enough to see their edge",
           "Light through every empty hole: each disc you drop puts one circle out",
           "Oxblood and celadon instead of pink and yellow, and still a cross and a ring",
           "The discs you have left stand beside the frame, and so do the rounds you won",
           "The same board, rules, CPU players, best of five, trophies and saves"]
DETAILS = [("discs", (0.27, 0.10, 0.46), "Two glazes", "It runs off the edges, pools in the sign, and lets the clay show"),
           ("morning", (0.345, 0.625, 0.33), "The board in light", "Every empty hole puts a circle of sun on the table"),
           ("morning", (0.655, 0.53, 0.25), "What is left", "Three piles of seven, and a bead for each round won"),
           ("night", (0.05, 0.02, 0.29), "The workshop", "Out of focus, and nothing in it can be mistaken for a disc")]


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
    flat = pygame.surfarray.array3d(pygame.image.load(src / "won.png")).astype(np.float32) @ np.array((0.30, 0.59, 0.11), np.float32)
    pygame.image.save(pygame.surfarray.make_surface(np.repeat(flat[..., None], 3, 2).astype(np.uint8)), src / "grey.png")
    win = Window((W, H), headless=True)
    c = Canvas(win.ctx)
    tex = {p.stem: textures.load(win.ctx, p, mipmaps=True) for p in src.glob("*.png")}
    c.begin(win.screen, (W, H))
    c.gradient(0, 0, W, H, (44, 34, 30), (12, 9, 9))

    def head(text, x, y):
        c.text(text, x, y, 20, FAINT, weight="semibold", tracking=0.12)

    c.text("FOUR UP", 80, 120, 30, WARM, weight="bold", tracking=0.18)
    c.text("The potter's bench", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same rules, CPU players, trophies and saves.", 80, 250, 28, DIM)
    x = W - 80 - sum(c.measure(p, 22, "semibold") + 44 for p in PILLARS) - 36
    for p in PILLARS:
        w = c.measure(p, 22, "semibold") + 44
        c.rect(x, 150, w, 54, (255, 255, 255, 22), radius=27, border=1.2, border_color=(255, 255, 255, 40))
        c.text(p, x + 22, 177, 22, TEXT, weight="semibold", anchor="middle")
        x += w + 12
    y, wide = 300.0, W - 160.0
    c.image(tex["morning"], 80, y, wide, wide * 9 / 16, radius=24)
    y += wide * 9 / 16 + 44
    c.text("Target frame: the CPU is about to drop, played by the game's own rules and rendered by the engine", 80, y, 22, DIM)
    y += 76
    head("THREE MODES, THREE HOURS OF ONE WORKSHOP", 80, y)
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
    head("BOTH PLAYERS, WITH AND WITHOUT THEIR COLOURS", 80, y)
    c.image(tex["won"], 80, y + 24, wide / 2 - 15, 330, src=(0.33, 0.42, 0.67, 0.604), radius=14)
    c.image(tex["grey"], 80 + wide / 2 + 15, y + 24, wide / 2 - 15, 330, src=(0.33, 0.42, 0.67, 0.604), radius=14)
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

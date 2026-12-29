"""Compose the Flutter mood board from engine renders (docs/remakes/flutter.md).

    python tools/demos/flutter_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by flutter_target.py, one per ``--look``: moving.png (the target picture), dawn.png, day.png,
dusk.png, night.png and moth.png at 1920x1080, wide.png (2560x720), tall.png (720x1280), and today.png, a screenshot of the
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

W, H = 2400, 4690
TEXT, DIM, FAINT = (246, 246, 252), (200, 204, 222), (150, 156, 182)
WARM, COOL = (255, 178, 84), (110, 204, 255)
HOURS = [("dawn", "Dawn", "Mist on the water, rose and grey", [(240, 204, 196), (255, 212, 186), (150, 138, 150), (232, 176, 92), (84, 128, 200)]),
         ("day", "Midday", "White marble, teal water, the hills in haze", [(240, 234, 222), (190, 222, 240), (38, 104, 186), (42, 110, 116), (96, 122, 66)]),
         ("dusk", "Dusk", "Plum and copper, with the sun behind the arches", [(255, 186, 140), (255, 132, 70), (186, 132, 150), (96, 88, 150), (40, 62, 138)]),
         ("night", "Night", "The moon's road on the water, and your own light", [(158, 190, 255), (44, 74, 122), (6, 12, 36), (255, 168, 78), (96, 196, 255)])]
PILLARS = ["You carry the light", "Stone, bronze, silk", "One day, four hours", "Same rules, same scores"]
CHANGES = ["Real 3D that fills your screen, where today a narrow strip runs down the middle",
           "Columns that lost their middles: a gate is a thing that could stand there, not a pipe",
           "The moth's light falls on the stone it passes, and the lamps are seen again in the water",
           "Gates that move glow blue and carry chevrons: told by shape as well as by colour",
           "The score lies on the beam overhead. Nothing covers the way you fly",
           "The same gaps, speeds, wings, wind, points, trophies and saves"]
DETAILS = [("moth", (0.13, 0.0, 0.62), "Silk and scales", "Wings painted scale by scale, a coat of fur, feathered antennae, and a lantern for a body"),
           ("moving", (0.36, 0.58, 0.34), "Marble and bronze", "Fluted drums, a stone cushion, a bronze ring and a lamp of alabaster"),
           ("day", (0.40, 0.50, 0.34), "The arcade", "Every stone of it is cut and laid on its own; ivy has moved in"),
           ("night", (0.58, 0.66, 0.42), "Still water", "It mirrors the whole scene: lilies, reeds and the moon")]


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
    win = Window((W, H), headless=True)
    c = Canvas(win.ctx)
    tex = {p.stem: textures.load(win.ctx, p, mipmaps=True) for p in src.glob("*.png")}
    c.begin(win.screen, (W, H))
    c.gradient(0, 0, W, H, (14, 24, 48), (6, 8, 16))

    def head(text, x, y):
        c.text(text, x, y, 20, FAINT, weight="semibold", tracking=0.12)

    c.text("FLUTTER", 80, 120, 30, WARM, weight="bold", tracking=0.18)
    c.text("The drowned colonnade", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same rules, gates, scores and saves.", 80, 250, 28, DIM)
    x = W - 80 - sum(c.measure(p, 22, "semibold") + 44 for p in PILLARS) - 36
    for p in PILLARS:
        w = c.measure(p, 22, "semibold") + 44
        c.rect(x, 150, w, 54, (255, 255, 255, 22), radius=27, border=1.2, border_color=(255, 255, 255, 40))
        c.text(p, x + 22, 177, 22, TEXT, weight="semibold", anchor="middle")
        x += w + 12
    y, wide = 300.0, W - 160.0
    c.image(tex["moving"], 80, y, wide, wide * 9 / 16, radius=24)
    y += wide * 9 / 16 + 44
    c.text("Target frame: a night with gates that move, played by the game's own rules and rendered by the engine", 80, y, 22, DIM)
    y += 76
    head("ONE DAY, FOUR HOURS", 80, y)
    tw = (wide - 30) / 2
    th = tw * 9 / 16
    for i, (key, name, line, pal) in enumerate(HOURS):
        bx, by = 80 + (i % 2) * (tw + 30), y + 24 + (i // 2) * (th + 100)
        c.image(tex[key], bx, by, tw, th, radius=16)
        c.text(name, bx, by + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, by + th + 66, 19, FAINT)
        for j, col in enumerate(pal):
            c.rect(bx + tw - (len(pal) - j) * 62, by + th + 22, 54, 34, col, radius=8)
    y += 24 + 2 * (th + 100) + 50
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

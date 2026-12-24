"""Compose the Marble Garden mood board from engine renders (docs/remakes/marble-garden.md).

    python tools/demos/marble_garden_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by marble_garden_target.py at 1920x1080: hero.png (the target picture), meadow.png,
dusk.png, orchard.png, lantern.png, aurora.png and cast.png (one per ``--look``), checkpoint.png (``--look orchard:7``)
and today.png, a screenshot of the current game. The board is drawn by the engine.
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

W, H = 2400, 5340
TEXT, DIM, FAINT = (246, 250, 246), (190, 204, 196), (138, 154, 146)
GREEN, GOLD = (138, 214, 104), (255, 208, 110)

LOOKS = [
    ("meadow", "Courses 1 to 3: the Meadow", "A clear morning over fields and a river",
     [(104, 168, 52), (40, 92, 44), (222, 214, 196), (98, 228, 248), (226, 36, 66)]),
    ("dusk", "Courses 4 to 6: Dusk", "Lavender lawns and pink stone above a sea at sunset",
     [(166, 120, 158), (56, 52, 74), (226, 158, 146), (255, 158, 118), (84, 80, 150)]),
    ("orchard", "Courses 7 and 8: the Orchard", "Berried hedges and fallen leaves over autumn woods",
     [(182, 164, 58), (86, 88, 40), (204, 40, 34), (226, 124, 40), (210, 190, 156)]),
    ("lantern", "Courses 9 to 11: Lantern Night", "Paper lanterns on dark hedges, a moonlit lake below",
     [(28, 72, 78), (24, 44, 44), (255, 206, 130), (34, 48, 116), (186, 176, 214)]),
    ("aurora", "Course 12: Aurora", "Frost and snow, with the northern lights on the peaks",
     [(128, 176, 200), (236, 244, 255), (70, 200, 160), (128, 98, 190), (26, 40, 84)]),
]
PILLARS = ["A real board in your hands", "Holes you can see through", "Every colour has a meaning", "Same courses, living gardens"]
CHANGES = [
    "Real 3D at your screen's full resolution: grass you can count, clipped leaves, carved stone",
    "The marble is glass: it bends the lawn behind it, and its painted heart shows how it rolls",
    "Holes are real holes, cut through turf and earth, with clouds and country far below",
    "Five gardens instead of one board in five colours, each with its own lawn, light and land",
    "The same twelve courses, physics, clock, gems, stars, saves and controls",
]
# (image, pixels in a 1920x1080 render: x, y, width, title, line)
MATERIALS = [
    ("cast", (60, 480, 420), "Glass", "Clear outside, painted inside. Light passing through it lands red on the grass"),
    ("hero", (1030, 400, 520), "Clipped hedges", "Every leaf is there, dark at the foot and lit along the top, so walls read at a glance"),
    ("meadow", (900, 350, 480), "Holes", "A stone lip, dark earth, then nothing but sky. No hole can be mistaken for a shadow"),
    ("dusk", (560, 660, 520), "Water", "Foam and sunken brass arrows both run the way the stream will push you"),
]


def wrap(c, text: str, width: float, size: int) -> list[str]:
    rows, row = [], ""
    for word in text.split():
        trial = (row + " " + word).strip()
        if c.measure(trial, size) > width and row:
            rows.append(row)
            row = word
        else:
            row = trial
    rows.append(row)
    return rows


def main() -> int:
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    from arcadium.engine import Window, textures
    from arcadium.engine.canvas import Canvas

    pygame.init()
    win = Window((W, H), headless=True)
    ctx = win.ctx
    c = Canvas(ctx)
    tex = {p.stem: textures.load(ctx, p, mipmaps=True) for p in src.glob("*.png")}
    screen = win.screen
    screen.use()
    screen.clear(0.03, 0.03, 0.06, 1.0)
    c.begin(screen, (W, H))
    c.gradient(0, 0, W, H, (20, 40, 34), (8, 12, 20))
    c.glow(W * 0.3, 200, 900, (*GREEN, 18))
    c.glow(W * 0.85, H, 900, (*GOLD, 14))
    # header
    c.text("MARBLE GARDEN", 80, 120, 30, GREEN, weight="bold", tracking=0.18)
    c.text("Remake direction", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same courses, physics, saves and trophies.", 80, 250, 28, DIM)
    x = W - 80 - sum(c.measure(p, 22, "semibold") + 44 for p in PILLARS) - 12 * (len(PILLARS) - 1)
    for p in PILLARS:
        w = c.measure(p, 22, "semibold") + 44
        c.rect(x, 150, w, 54, (255, 255, 255, 22), radius=27, border=1.2, border_color=(255, 255, 255, 40))
        c.text(p, x + 22, 177, 22, TEXT, weight="semibold", anchor="middle")
        x += w + 12
    # hero: the target frame
    hx, hy, hw = 80.0, 300.0, 1440.0
    hh = hw * 9 / 16
    c.shadow(hx, hy, hw, hh, radius=24, blur=50, color=(0, 0, 0, 160), offset=(0, 20))
    c.image(tex["hero"], hx, hy, hw, hh, radius=24)
    label = "Target frame \u00b7 Hedge Bend, rendered by the engine"
    c.rect(hx + 118, hy + hh - 70, c.measure(label, 22, "semibold") + 40, 48, (14, 12, 26, 210), radius=24)
    c.text(label, hx + 138, hy + hh - 46, 22, TEXT, weight="semibold", anchor="middle")
    # the five places and their palettes, beside the hero
    sx = hx + hw + 50
    c.text("FIVE GARDENS ABOVE THE CLOUDS", sx, hy + 10, 20, FAINT, weight="semibold", tracking=0.12)
    row = (hh - 40) / len(LOOKS)
    for i, (_key, name, line, pal) in enumerate(LOOKS):
        y = hy + 32 + i * row
        c.text(name, sx, y + 32, 28, TEXT, weight="bold")
        c.text(line, sx, y + 62, 21, FAINT)
        sw = (W - 80 - sx) / len(pal)
        for j, col in enumerate(pal):
            c.rect(sx + j * sw, y + 78, sw - 8, 30, col, radius=8)
    # the other four gardens, rendered
    ty = hy + hh + 70
    tw = (W - 160 - 30) / 2
    th = tw * 9 / 16
    for i, (key, name, line, _pal) in enumerate(LOOKS[1:]):
        bx, by = hx + (i % 2) * (tw + 30), ty + (i // 2) * (th + 110)
        c.image(tex[key], bx, by, tw, th, radius=16)
        c.text(name, bx, by + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, by + th + 66, 19, FAINT)
    # the cast, side by side on a strip of lawn
    cy = ty + 2 * (th + 110) + 30
    c.text("EVERYTHING THAT STANDS ON THE LAWNS", hx, cy, 20, FAINT, weight="semibold", tracking=0.12)
    cw = W - 160
    ch = cw * 820 / 1920
    c.image(tex["cast"], hx, cy + 24, cw, ch, src=(0.0, 130 / 1080, 1.0, 950 / 1080), radius=16)
    # the holes: the Meadow's Pond Hop beside the Orchard's Checkpoint Run
    gy = cy + 24 + ch + 70
    c.text("OPEN SKY UNDER THE BOARD: POND HOP AND CHECKPOINT RUN", hx, gy, 20, FAINT, weight="semibold", tracking=0.12)
    for i, key in enumerate(("meadow", "checkpoint")):
        c.image(tex[key], hx + i * (tw + 30), gy + 24, tw, th, radius=16)
    # materials, as crops
    my = gy + 24 + th + 70
    c.text("MATERIALS AND LIGHT", hx, my, 20, FAINT, weight="semibold", tracking=0.12)
    my += 24
    mw = (W - 160 - 3 * 30) / 4
    for i, (key, (px, py, pw), title, line) in enumerate(MATERIALS):
        bx = hx + i * (mw + 30)
        uv = (px / 1920, py / 1080, (px + pw) / 1920, (py + pw / 2) / 1080)
        c.image(tex[key], bx, my, mw, mw * 0.5, src=uv, radius=14)
        c.text(title, bx, my + mw * 0.5 + 36, 24, TEXT, weight="bold")
        for k, part in enumerate(wrap(c, line, mw, 19)[:3]):
            c.text(part, bx, my + mw * 0.5 + 66 + k * 26, 19, FAINT)
    # today, for comparison, and what changes
    ty = my + mw * 0.5 + 170
    tw = 560.0
    th = tw * 9 / 16
    if "today" in tex:
        c.text("TODAY", hx, ty, 20, FAINT, weight="semibold", tracking=0.12)
        c.image(tex["today"], hx, ty + 24, tw, th, radius=14)
        c.text("A flat drawing at 1280x720", hx, ty + th + 60, 20, FAINT)
    lx = hx + tw + 60
    c.text("WHAT CHANGES", lx, ty, 20, FAINT, weight="semibold", tracking=0.12)
    for k, line in enumerate(CHANGES):
        yy = ty + 64 + k * 52
        c.circle(lx + 8, yy - 8, 6, GREEN if k % 2 == 0 else GOLD)
        c.text(line, lx + 30, yy, 24, DIM)
    c.end()
    w, h = win.size
    img = np.frombuffer(win.read(), np.uint8).reshape(h, w, 3)
    pygame.image.save(pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (w, h), "RGB"), str(out))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

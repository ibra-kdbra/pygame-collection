"""Compose the Tumble Block mood board from engine renders (docs/remakes/tumble-block.md).

    python tools/demos/tumble_block_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by tumble_block_target.py at 1920x1080: hero.png (the target picture), meadow.png,
dusk.png, frost.png, neon.png, bridge.png, twins.png and cast.png (one per ``--look``) and today.png, a screenshot of the
current game. The board is drawn by the engine.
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

W, H = 2400, 5480
TEXT, DIM, FAINT = (246, 246, 252), (194, 194, 216), (142, 142, 170)
PINK, GOLD = (255, 134, 196), (255, 200, 104)

LOOKS = [
    ("meadow", "Meadow", "Levels 1 to 6: a clear lagoon on a summer morning, water lilies, ivy on old stone",
     [(240, 232, 206), (150, 176, 128), (92, 200, 206), (10, 138, 150), (84, 150, 56)]),
    ("dusk", "Dusk", "Levels 7 to 12: lamps in glass floats adrift in the evening mist, and moths round them",
     [(255, 190, 112), (238, 146, 84), (206, 158, 206), (134, 98, 156), (58, 30, 92)]),
    ("frost", "Frost", "Levels 13 to 18: snow and icicles over a frozen lake, the northern lights in the ice",
     [(236, 244, 254), (166, 196, 232), (70, 220, 190), (28, 110, 200), (14, 34, 88)]),
    ("neon", "Neon", "Levels 19 to 24: polished stone and lines of light, twice: once more in black water",
     [(64, 214, 255), (255, 118, 196), (150, 84, 255), (72, 60, 190), (22, 8, 60)]),
]
PILLARS = ["Stone you could walk on", "Falling is a long way down", "Every floor says what it does", "Same 24 puzzles"]
CHANGES = [
    "Real 3D at your screen's full resolution: carved stone, enamel, gold and amber, water you can see into",
    "Every floor is the top of a pillar, so an edge is an edge and a gap has a depth",
    "A bridge that is down can be seen waiting, with light where it will come up: today it is invisible",
    "The block shows the two cubes it can split into, and each cube the place it belongs to",
    "The camera steps back a little where the nearest floor was cut off, in ten levels",
    "The same levels, moves, stars, hints, trophies and saves",
]
# (image, pixels in a 1920x1080 render: x, y, width, title, line)
MATERIALS = [
    ("hero", (830, 212, 400), "Gold and amber", "A case with two lights in it: the blue cube and the pink one, before you ever split it"),
    ("hero", (110, 130, 460), "Water you see into", "The sun draws nets of light on the sand, and every lily pad throws its shadow there"),
    ("frost", (1310, 300, 460), "Snow and old ice", "Cracks that run for metres, crystals, and drifts along the edges the wind reaches"),
    ("twins", (900, 590, 560), "A black mirror", "Neon's threads of light run down the pillars and on into their own reflection"),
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
    c.gradient(0, 0, W, H, (48, 26, 70), (10, 8, 22))
    c.glow(W * 0.3, 200, 900, (*PINK, 18))
    c.glow(W * 0.85, H, 900, (*GOLD, 14))
    # header
    c.text("TUMBLE BLOCK", 80, 120, 30, PINK, weight="bold", tracking=0.18)
    c.text("Remake direction", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same levels, rules, stars and saves.", 80, 250, 28, DIM)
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
    label = "Target frame \u00b7 level 6, the tenth move of eleven, rendered by the engine"
    c.rect(hx + hw - c.measure(label, 22, "semibold") - 66, hy + hh - 70, c.measure(label, 22, "semibold") + 40, 48, (14, 12, 26, 210), radius=24)
    c.text(label, hx + hw - c.measure(label, 22, "semibold") - 46, hy + hh - 46, 22, TEXT, weight="semibold", anchor="middle")
    # the four places and their palettes, beside the hero
    sx = hx + hw + 50
    c.text("FOUR WORLDS, FOUR LAKES", sx, hy + 10, 20, FAINT, weight="semibold", tracking=0.12)
    row = (hh - 40) / len(LOOKS)
    for i, (_key, name, line, pal) in enumerate(LOOKS):
        y = hy + 32 + i * row
        c.text(name, sx, y + 32, 28, TEXT, weight="bold")
        c.text(line, sx, y + 62, 19, FAINT)
        sw = (W - 80 - sx) / len(pal)
        for j, col in enumerate(pal):
            c.rect(sx + j * sw, y + 78, sw - 8, 30, col, radius=8)
    # the four places, rendered
    ty = hy + hh + 70
    tw = (W - 160 - 30) / 2
    th = tw * 9 / 16
    for i, (key, name, line, _pal) in enumerate(LOOKS):
        bx, by = hx + (i % 2) * (tw + 30), ty + (i // 2) * (th + 110)
        c.image(tex[key], bx, by, tw, th, radius=16)
        c.text(name, bx, by + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, by + th + 66, 19, FAINT)
    # everything on the floors, side by side
    cy = ty + 2 * (th + 110) + 30
    c.text("THE BLOCK, AND WHAT IT CAN STAND ON", hx, cy, 20, FAINT, weight="semibold", tracking=0.12)
    cw = W - 160
    ch = cw * 980 / 1920
    c.image(tex["cast"], hx, cy + 24, cw, ch, src=(0.0, 60 / 1080, 1.0, 1040 / 1080), radius=16)
    # two moments
    gy = cy + 24 + ch + 70
    for i, (key, head) in enumerate((("bridge", "A BRIDGE WAITS BELOW, IN THE COLOUR OF ITS PLATE"), ("twins", "SPLIT IN TWO: BLUE LANDED ON A, PINK ON B"))):
        c.text(head, hx + i * (tw + 30), gy, 20, FAINT, weight="semibold", tracking=0.12)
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
        c.text("Flat colours at 1280x720", hx, ty + th + 60, 20, FAINT)
    lx = hx + tw + 60
    c.text("WHAT CHANGES", lx, ty, 20, FAINT, weight="semibold", tracking=0.12)
    for k, line in enumerate(CHANGES):
        yy = ty + 64 + k * 52
        c.circle(lx + 8, yy - 8, 6, PINK if k % 2 == 0 else GOLD)
        c.text(line, lx + 30, yy, 24, DIM)
    c.end()
    w, h = win.size
    img = np.frombuffer(win.read(), np.uint8).reshape(h, w, 3)
    pygame.image.save(pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (w, h), "RGB"), str(out))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

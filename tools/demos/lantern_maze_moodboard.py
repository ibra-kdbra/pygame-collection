"""Compose the Lantern Maze mood board from engine renders (docs/remakes/lantern-maze.md).

    python tools/demos/lantern_maze_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by lantern_maze_target.py at 1920x1080: crypt.png (the target frame), cellars.png,
roots.png, cisterns.png, deep.png and cast.png (one per ``--look``), plus today.png, a screenshot of the current game.
The board is drawn by the engine.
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

W, H = 2400, 4660
TEXT, DIM, FAINT = (248, 244, 238), (204, 194, 182), (152, 142, 134)
AMBER, BLUE = (255, 190, 100), (118, 178, 255)

LOOKS = [
    ("crypt", "Floors 1, 5, 9: the Crypt", "Pale ribbed vaults, urns, and niches in the walls",
     [(196, 176, 150), (150, 128, 104), (92, 112, 48), (58, 46, 40), (118, 178, 255)]),
    ("cellars", "Floors 2, 6, 10: the Cellars", "Brick under oak beams, with barrels, sacks and crates",
     [(176, 96, 60), (128, 66, 40), (170, 116, 66), (84, 50, 30), (255, 196, 110)]),
    ("roots", "Floors 3, 7, 11: the Roots", "Vaults the wood above has broken into",
     [(84, 122, 40), (46, 74, 28), (132, 92, 54), (172, 166, 142), (206, 128, 58)]),
    ("cisterns", "Floors 4, 8, 12: the Cisterns", "Dark stone over still water that mirrors every light",
     [(128, 122, 102), (74, 70, 60), (34, 60, 58), (62, 104, 170), (146, 112, 92)]),
    ("deep", "The dark floors: the Deep", "Basalt columns, and a flame that reaches less far",
     [(96, 90, 98), (52, 48, 58), (28, 26, 36), (36, 78, 124), (222, 214, 198)]),
]
PILLARS = ["Your lantern lights it all", "Oil you can see burning", "Every light has a meaning", "Same maze, real stone"]
CHANGES = [
    "Real 3D at your screen's full resolution: carved stone, brick, oak and water",
    "Your lantern is in your hand: its oil, flame and reach show how long you have",
    "Shadows from every arch and pillar turn as you walk; the portal's light spills round corners",
    "Five kinds of floor instead of one, each with its own walls, vaults and things left behind",
    "The same mazes, oil, crystals, scoring, Hardcore rules and daily challenges",
]
# (image, pixels in a 1920x1080 render: x, y, width, title, line)
MATERIALS = [
    ("crypt", (520, 280, 560), "Stone", "Hewn blocks with real joints, worn edges and moss, never a flat picture of a wall"),
    ("cellars", (420, 560, 640), "Oak and brick", "Sawn beams, uneven bricks and iron hoops, all built rather than painted"),
    ("cisterns", (620, 700, 640), "Water", "Still and dark: it mirrors the portal, the crystals and the arches"),
    ("crypt", (1180, 690, 700), "The lantern", "Brass, glass and a flame that shrinks with the oil, held out in a gloved hand"),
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
    c.gradient(0, 0, W, H, (40, 28, 20), (10, 9, 14))
    c.glow(W * 0.3, 200, 900, (*AMBER, 20))
    c.glow(W * 0.85, H, 900, (*BLUE, 14))
    # header
    c.text("LANTERN MAZE", 80, 120, 30, AMBER, weight="bold", tracking=0.18)
    c.text("Remake direction", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same mazes, rules, saves and trophies.", 80, 250, 28, DIM)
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
    c.image(tex["crypt"], hx, hy, hw, hh, radius=24)
    label = "Target frame \u00b7 The Crypt, rendered by the engine"
    c.rect(hx + 24, hy + hh - 70, c.measure(label, 22, "semibold") + 40, 48, (14, 12, 26, 210), radius=24)
    c.text(label, hx + 44, hy + hh - 46, 22, TEXT, weight="semibold", anchor="middle")
    # the five places and their palettes, beside the hero
    sx = hx + hw + 50
    c.text("FIVE PLACES UNDER THE GROUND", sx, hy + 10, 20, FAINT, weight="semibold", tracking=0.12)
    row = (hh - 40) / len(LOOKS)
    for i, (_key, name, line, pal) in enumerate(LOOKS):
        y = hy + 32 + i * row
        c.text(name, sx, y + 32, 28, TEXT, weight="bold")
        c.text(line, sx, y + 62, 21, FAINT)
        sw = (W - 80 - sx) / len(pal)
        for j, col in enumerate(pal):
            c.rect(sx + j * sw, y + 78, sw - 8, 30, col, radius=8)
    # the other four places, rendered
    ty = hy + hh + 70
    tw = (W - 160 - 30) / 2
    th = tw * 9 / 16
    for i, (key, name, line, _pal) in enumerate(LOOKS[1:]):
        bx, by = hx + (i % 2) * (tw + 30), ty + (i // 2) * (th + 110)
        c.image(tex[key], bx, by, tw, th, radius=16)
        c.text(name, bx, by + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, by + th + 66, 19, FAINT)
    # the cast: the lantern as its oil runs down, the two crystals and the portal
    cy = ty + 2 * (th + 110) + 30
    c.text("THE LANTERN AS ITS OIL RUNS DOWN, THE TWO CRYSTALS AND THE PORTAL", hx, cy, 20, FAINT, weight="semibold", tracking=0.12)
    cw = W - 160
    ch = cw * 830 / 1920
    c.image(tex["cast"], hx, cy + 24, cw, ch, src=(0.0, 210 / 1080, 1.0, 1040 / 1080), radius=16)
    # materials, as crops
    my = cy + 24 + ch + 70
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
        c.text("Flat strips of colour at 1280x720", hx, ty + th + 60, 20, FAINT)
    lx = hx + tw + 60
    c.text("WHAT CHANGES", lx, ty, 20, FAINT, weight="semibold", tracking=0.12)
    for k, line in enumerate(CHANGES):
        yy = ty + 64 + k * 52
        c.circle(lx + 8, yy - 8, 6, AMBER if k % 2 == 0 else BLUE)
        c.text(line, lx + 30, yy, 24, DIM)
    c.end()
    w, h = win.size
    img = np.frombuffer(win.read(), np.uint8).reshape(h, w, 3)
    pygame.image.save(pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (w, h), "RGB"), str(out))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Compose the Skyline Stack mood board from engine renders (docs/remakes/skyline-stack.md).

    python tools/demos/skyline_stack_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by skyline_stack_target.py at 1920x1080: hero.png (the target picture), street.png,
rooftops.png, clouds.png, high.png, space.png, tower.png and cast.png (one per ``--look``) and today.png, a screenshot of
the current game. The board is drawn by the engine.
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

W, H = 2400, 5210
TEXT, DIM, FAINT = (246, 246, 252), (194, 194, 216), (142, 142, 170)
CYAN, GOLD = (112, 200, 255), (255, 208, 110)

LOOKS = [
    ("street", "Street", "From the first floor: a wet square, lamps, cars, people with umbrellas",
     [(92, 76, 150), (42, 38, 66), (255, 178, 104), (108, 62, 50), (72, 116, 230)]),
    ("rooftops", "Rooftops", "From floor 8: pools, water tanks and gardens slip away below",
     [(158, 128, 124), (72, 84, 146), (56, 196, 214), (158, 98, 74), (226, 104, 214)]),
    ("clouds", "Clouds", "From floor 18: banks of cloud catch the last sun and close over the city",
     [(255, 212, 174), (202, 158, 146), (112, 84, 160), (52, 34, 92), (255, 142, 92)]),
    ("high", "High air", "From floor 30: moonlight on a sea of cloud, and nothing else",
     [(142, 160, 224), (84, 100, 170), (30, 38, 92), (12, 16, 48), (74, 178, 138)]),
    ("space", "Edge of space", "From floor 46: the edge of the Earth, its towns lit, under the stars",
     [(4, 6, 18), (8, 22, 76), (96, 168, 255), (255, 190, 104), (232, 108, 104)]),
]
PILLARS = ["A building, not blocks", "A climb you can see", "Every cut tells you how much", "Same rules, same timing"]
CHANGES = [
    "Real 3D at your screen's full resolution: glass, enamel, wet stone, and a room behind every window",
    "What you miss is cut clean through the rooms, and you watch them fall past the floors below",
    "What you leave open becomes a terrace, and bushes grow on it: the tower keeps your history",
    "A city that falls away, clouds that close over it, and in the end the edge of the Earth",
    "The same rules, speed, camera angle, modes, dailies, saves and trophies",
]
# (image, pixels in a 1920x1080 render: x, y, width, title, line)
MATERIALS = [
    ("hero", (692, 772, 380), "Lit rooms", "Sofas, lamps, plants, blinds. Sixty-four different rooms, and somebody is always out"),
    ("cast", (1010, 362, 440), "A clean cut", "The cut goes through the rooms where it falls: open walls on the tower and on the piece"),
    ("hero", (270, 520, 460), "Wet streets", "Lamps and headlights shine back from the road, and the square mirrors the tower"),
    ("rooftops", (210, 590, 440), "Roofs worth a look", "The player looks down all the time, so every roof is a small place of its own"),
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
    c.gradient(0, 0, W, H, (34, 28, 66), (8, 9, 20))
    c.glow(W * 0.3, 200, 900, (*CYAN, 18))
    c.glow(W * 0.85, H, 900, (*GOLD, 14))
    # header
    c.text("SKYLINE STACK", 80, 120, 30, CYAN, weight="bold", tracking=0.18)
    c.text("Remake direction", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same rules, timing, saves and trophies.", 80, 250, 28, DIM)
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
    label = "Target frame \u00b7 five floors up, rendered by the engine"
    c.rect(hx + 118, hy + hh - 70, c.measure(label, 22, "semibold") + 40, 48, (14, 12, 26, 210), radius=24)
    c.text(label, hx + 138, hy + hh - 46, 22, TEXT, weight="semibold", anchor="middle")
    # the five places and their palettes, beside the hero
    sx = hx + hw + 50
    c.text("FIVE HEIGHTS, ONE EVENING", sx, hy + 10, 20, FAINT, weight="semibold", tracking=0.12)
    row = (hh - 40) / len(LOOKS)
    for i, (_key, name, line, pal) in enumerate(LOOKS):
        y = hy + 32 + i * row
        c.text(name, sx, y + 32, 28, TEXT, weight="bold")
        c.text(line, sx, y + 62, 21, FAINT)
        sw = (W - 80 - sx) / len(pal)
        for j, col in enumerate(pal):
            c.rect(sx + j * sw, y + 78, sw - 8, 30, col, radius=8)
    # the other four heights, rendered
    ty = hy + hh + 70
    tw = (W - 160 - 30) / 2
    th = tw * 9 / 16
    for i, (key, name, line, _pal) in enumerate(LOOKS[1:]):
        bx, by = hx + (i % 2) * (tw + 30), ty + (i // 2) * (th + 110)
        c.image(tex[key], bx, by, tw, th, radius=16)
        c.text(name, bx, by + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, by + th + 66, 19, FAINT)
    # what the tower is made of, side by side
    cy = ty + 2 * (th + 110) + 30
    c.text("WHAT THE TOWER IS MADE OF", hx, cy, 20, FAINT, weight="semibold", tracking=0.12)
    cw = W - 160
    ch = cw * 720 / 1920
    c.image(tex["cast"], hx, cy + 24, cw, ch, src=(0.0, 180 / 1080, 1.0, 900 / 1080), radius=16)
    # the first floors beside the view that ends a run
    gy = cy + 24 + ch + 70
    c.text("THE FIRST FLOORS, AND THE WHOLE TOWER WHEN A RUN IS OVER", hx, gy, 20, FAINT, weight="semibold", tracking=0.12)
    for i, key in enumerate(("street", "tower")):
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
        c.circle(lx + 8, yy - 8, 6, CYAN if k % 2 == 0 else GOLD)
        c.text(line, lx + 30, yy, 24, DIM)
    c.end()
    w, h = win.size
    img = np.frombuffer(win.read(), np.uint8).reshape(h, w, 3)
    pygame.image.save(pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (w, h), "RGB"), str(out))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

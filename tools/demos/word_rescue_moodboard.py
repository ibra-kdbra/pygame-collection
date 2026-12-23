"""Compose the Word Rescue mood board from engine renders (docs/remakes/word-rescue.md).

    python tools/demos/word_rescue_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by word_rescue_target.py at 1920x1080: animals.png (the target frame), space.png,
food.png, nature.png, home.png, travel.png and cast.png (one per ``--look``), plus today.png, a screenshot of the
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

W, H = 2400, 3960
TEXT, DIM, FAINT = (246, 244, 252), (194, 188, 214), (142, 136, 170)
AMBER, TEAL = (255, 190, 100), (84, 200, 184)

LOOKS = [
    ("animals", "Animals: the savannah", "A giraffe, elephants and an acacia against a low sun",
     [(66, 124, 134), (246, 214, 150), (214, 108, 58), (238, 178, 82), (62, 104, 52)]),
    ("space", "Space: the moon", "A rocket, a lander and the Earth above lilac craters",
     [(30, 18, 74), (108, 52, 142), (178, 156, 214), (222, 44, 52), (240, 240, 246)]),
    ("food", "Food: the picnic", "Cake, ice cream and strawberries on a checked cloth",
     [(126, 200, 218), (246, 226, 210), (232, 74, 66), (246, 142, 170), (232, 168, 84)]),
    ("nature", "Nature: the mountain wood", "Pines, a waterfall and a fox among toadstools",
     [(150, 200, 214), (112, 134, 156), (34, 96, 70), (108, 168, 74), (228, 92, 52)]),
    ("home", "Home: the fireside", "Night outside, a fire in the grate, a sleeping cat",
     [(44, 66, 104), (24, 22, 72), (176, 54, 48), (36, 132, 118), (255, 176, 84)]),
    ("travel", "Travel: the harbour", "A tall ship, a lighthouse and a suitcase on the quay",
     [(58, 140, 186), (236, 226, 204), (30, 108, 160), (222, 64, 56), (190, 138, 88)]),
]
PILLARS = ["A page for every word", "Toys you could touch", "The keyboard is the desk", "Same puzzle, real world"]
CHANGES = [
    "Real 3D at your screen's full resolution, lit by one warm desk lamp",
    "The word's subject opens a pop-up page of its own, six in all",
    "Letters are wooden tiles that turn round on the typewriter's carriage",
    "Keys press, sink and light up; right and wrong differ in shape as well as colour",
    "The same words, rules, scoring, hints and daily challenges",
]
# (image, pixels in a 1920x1080 render: x, y, width, title, line)
MATERIALS = [
    ("nature", (10, 745, 600), "Cut card", "Layers of printed card with white edges, each throwing a small shadow on the next"),
    ("space", (205, 110, 460), "Balloons", "Tight, glossy rubber that mirrors the lamp and the window; each one is a guess"),
    ("travel", (800, 230, 520), "Tiles", "Maple faces, walnut backs with a gilt star, a green bar once a letter is found"),
    ("home", (790, 540, 620), "Keys", "Ivory in chrome rings; a tick for right, a red strike on a sunken key for wrong"),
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
    c.gradient(0, 0, W, H, (44, 24, 30), (14, 9, 14))
    c.glow(W * 0.3, 200, 900, (*AMBER, 20))
    c.glow(W * 0.85, H, 900, (*TEAL, 14))
    # header
    c.text("WORD RESCUE", 80, 120, 30, AMBER, weight="bold", tracking=0.18)
    c.text("Remake direction", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same words, rules, saves and trophies.", 80, 250, 28, DIM)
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
    c.image(tex["animals"], hx, hy, hw, hh, radius=24)
    label = "Target frame \u00b7 Animals, rendered by the engine"
    c.rect(hx + 24, hy + hh - 70, c.measure(label, 22, "semibold") + 40, 48, (14, 12, 26, 210), radius=24)
    c.text(label, hx + 44, hy + hh - 46, 22, TEXT, weight="semibold", anchor="middle")
    # the six pages and their palettes, beside the hero
    sx = hx + hw + 50
    c.text("SIX SUBJECTS, SIX PAGES", sx, hy + 10, 20, FAINT, weight="semibold", tracking=0.12)
    row = (hh - 24) / len(LOOKS)
    for i, (_key, name, line, pal) in enumerate(LOOKS):
        y = hy + 32 + i * row
        c.text(name, sx, y + 32, 28, TEXT, weight="bold")
        c.text(line, sx, y + 62, 21, FAINT)
        sw = (W - 80 - sx) / len(pal)
        for j, col in enumerate(pal):
            c.rect(sx + j * sw, y + 78, sw - 8, 30, col, radius=8)
    # the other five pages, rendered, and the typewriter up close
    ty = hy + hh + 70
    tw = (W - 160 - 2 * 30) / 3
    th = tw * 9 / 16
    cards = [(k, n, ln) for k, n, ln, _p in LOOKS[1:]]
    cards.append(("nature", "The typewriter", "Every letter of the alphabet is a key; the wide amber one gives a hint"))
    for i, (key, name, line) in enumerate(cards):
        bx, by = hx + (i % 3) * (tw + 30), ty + (i // 3) * (th + 110)
        close = (700 / 1920, 394 / 1080, 1.0, 1.0) if i == 5 else (0.0, 0.0, 1.0, 1.0)
        c.image(tex[key], bx, by, tw, th, src=close, radius=16)
        c.text(name, bx, by + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, by + th + 66, 19, FAINT)
    # the cast: the explorer's moods, the balloons, and each state of a tile and a key
    cy = ty + 2 * (th + 110) + 30
    c.text("THE EXPLORER'S MOODS, THE BALLOONS, TILES AND KEYS", hx, cy, 20, FAINT, weight="semibold", tracking=0.12)
    cw = W - 160
    ch = cw * 640 / 1920
    c.image(tex["cast"], hx, cy + 24, cw, ch, src=(0.0, 268 / 1080, 1.0, 908 / 1080), radius=16)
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
        c.text("Flat layers at 1280x720", hx, ty + th + 60, 20, FAINT)
    lx = hx + tw + 60
    c.text("WHAT CHANGES", lx, ty, 20, FAINT, weight="semibold", tracking=0.12)
    for k, line in enumerate(CHANGES):
        yy = ty + 64 + k * 52
        c.circle(lx + 8, yy - 8, 6, AMBER if k % 2 == 0 else TEAL)
        c.text(line, lx + 30, yy, 24, DIM)
    c.end()
    w, h = win.size
    img = np.frombuffer(win.read(), np.uint8).reshape(h, w, 3)
    pygame.image.save(pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (w, h), "RGB"), str(out))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

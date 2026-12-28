"""Compose the Astro Drift mood board from engine renders (docs/remakes/astro-drift.md).

    python tools/demos/astro_drift_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by astro_drift_target.py, one per ``--look``: hero.png (the target picture), thaw.png, forge.png,
reef.png, home.png, dawn.png, edge.png and cast.png at 1920x1080 or 3840x2160, wide.png (the hero scene at 2560x720), and today.png, a
screenshot of the current game. The board is drawn by the engine.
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

W, H = 2400, 6050
TEXT, DIM, FAINT = (246, 246, 252), (194, 194, 216), (142, 142, 170)
WARM, COLD = (255, 178, 84), (110, 214, 255)

LOOKS = [
    ("hero", "The Rings", "Waves 1 to 3: sandstone with amber in it, over a giant and its rings",
     [(232, 218, 198), (138, 118, 100), (255, 138, 8), (178, 104, 58), (46, 26, 64)]),
    ("thaw", "The Thaw", "Waves 4 to 6: ice and turquoise, over a frozen sea full of cracks",
     [(246, 252, 255), (134, 170, 186), (0, 206, 196), (74, 122, 146), (14, 40, 74)]),
    ("forge", "The Forge", "Waves 7 to 9: basalt with fire in it, over a moon that is coming apart",
     [(204, 190, 180), (112, 102, 102), (255, 62, 0), (190, 26, 2), (62, 50, 50)]),
    ("reef", "The Reef", "Waves 10 to 12: violet crystals over an emerald storm, and round again",
     [(212, 196, 214), (116, 98, 134), (190, 52, 255), (22, 108, 96), (86, 26, 118)]),
    ("home", "Home", "Zen: iron and sapphire, over the world everyone comes from",
     [(236, 228, 220), (150, 140, 136), (30, 130, 255), (16, 74, 142), (84, 110, 58)]),
]
PILLARS = ["One sun, hard light", "The sky has no edge", "Every rock has a heart", "Same rules, same scores"]
CHANGES = [
    "Real 3D at your screen's full resolution: rock, ice, brass and paint in one hard sun",
    "A world of its own turns below every place, and every third wave takes you to the next one",
    "What is about to come round the edge is seen before it does, and lamps light up beside it",
    "Large rocks are all crust, small ones all crystal: size is told by colour as well, as it always was",
    "No tiles in the corners: today rocks drift under the score and out of sight",
    "The same rocks, saucers, speeds, sizes, scores, trophies and saves",
]
# (image, share of the picture: x, y, width, title, line)
MATERIALS = [
    ("cast", (0.225, 0.485, 0.170), "Crust and heart", "Cut by old collisions, pitted, dull all over; and where it broke, crystals"),
    ("cast", (0.078, 0.193, 0.125), "Your tug", "Cream and orange like a racing car, with chequers across its tail"),
    ("cast", (0.236, 0.163, 0.185), "Their saucers", "Riveted brass with a green dome. The small one is black and chrome, and aims better"),
    ("hero", (0.520, 0.180, 0.340), "Worlds", "Painted with numbers on the ball itself: no seams, no poles, and its ring throws a shadow"),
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
    c.gradient(0, 0, W, H, (26, 20, 48), (6, 8, 18))
    c.glow(W * 0.3, 200, 900, (*WARM, 14))
    c.glow(W * 0.85, H, 900, (*COLD, 12))
    # header
    c.text("ASTRO DRIFT", 80, 120, 30, WARM, weight="bold", tracking=0.18)
    c.text("Remake direction", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same rules, waves, scores and saves.", 80, 250, 28, DIM)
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
    label = "Target frame \u00b7 wave 2 over The Rings, rendered by the engine"
    c.rect(hx + hw - c.measure(label, 22, "semibold") - 66, hy + hh - 70, c.measure(label, 22, "semibold") + 40, 48, (14, 12, 26, 210), radius=24)
    c.text(label, hx + hw - c.measure(label, 22, "semibold") - 46, hy + hh - 46, 22, TEXT, weight="semibold", anchor="middle")
    # the places and their palettes, beside the hero
    sx = hx + hw + 50
    c.text("FIVE PLACES, FIVE WORLDS", sx, hy + 10, 20, FAINT, weight="semibold", tracking=0.12)
    row = (hh - 40) / len(LOOKS)
    for i, (_key, name, line, pal) in enumerate(LOOKS):
        y = hy + 32 + i * row
        c.text(name, sx, y + 32, 28, TEXT, weight="bold")
        c.text(line, sx, y + 60, 19, FAINT)
        sw = (W - 80 - sx) / len(pal)
        for j, col in enumerate(pal):
            c.rect(sx + j * sw, y + 76, sw - 8, 28, col, radius=8)
    # the other four, rendered
    ty = hy + hh + 70
    tw = (W - 160 - 30) / 2
    th = tw * 9 / 16
    for i, (key, name, line, _pal) in enumerate(LOOKS[1:]):
        bx, by = hx + (i % 2) * (tw + 30), ty + (i // 2) * (th + 110)
        c.image(tex[key], bx, by, tw, th, radius=16)
        c.text(name, bx, by + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, by + th + 66, 19, FAINT)
    # everything on the field, side by side
    cy = ty + 2 * (th + 110) + 30
    c.text("EVERYTHING THAT FLIES, AND WHAT IT IS WORTH", hx, cy, 20, FAINT, weight="semibold", tracking=0.12)
    cw = W - 160
    ch = cw * 1080 / 1920 * 0.74
    c.image(tex["cast"], hx, cy + 24, cw, ch, src=(0.0, 0.16, 1.0, 0.90), radius=16)
    # two moments
    gy = cy + 24 + ch + 70
    for i, (key, head) in enumerate((("edge", "WHAT COMES ROUND THE EDGE IS SEEN BEFORE IT DOES"), ("dawn", "ZEN BEGINS AT DAWN, AND ITS THREE MINUTES ARE ONE SUNRISE"))):
        c.text(head, hx + i * (tw + 30), gy, 20, FAINT, weight="semibold", tracking=0.12)
        c.image(tex[key], hx + i * (tw + 30), gy + 24, tw, th, radius=16)
    # an endless sky fills any window
    wy = gy + 24 + th + 70
    c.text("AN ENDLESS SKY FILLS ANY WINDOW: 32:9, WITH THE FIELD IN THE MIDDLE AND ITS REPEATS IN HALF-LIGHT", hx, wy, 20, FAINT, weight="semibold", tracking=0.12)
    wh = cw * 720 / 2560
    c.image(tex["wide"], hx, wy + 24, cw, wh, radius=16)
    # materials, as crops
    my = wy + 24 + wh + 70
    c.text("ROCK, PAINT, BRASS AND CLOUD", hx, my, 20, FAINT, weight="semibold", tracking=0.12)
    my += 24
    mw = (W - 160 - 3 * 30) / 4
    for i, (key, (px, py, pw), title, line) in enumerate(MATERIALS):
        bx = hx + i * (mw + 30)
        uv = (px, py, px + pw, py + pw / 2 * 16 / 9)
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
        c.text("Outlines on black at 1280x720", hx, ty + th + 60, 20, FAINT)
    lx = hx + tw + 60
    c.text("WHAT CHANGES", lx, ty, 20, FAINT, weight="semibold", tracking=0.12)
    for k, line in enumerate(CHANGES):
        yy = ty + 64 + k * 52
        c.circle(lx + 8, yy - 8, 6, WARM if k % 2 == 0 else COLD)
        c.text(line, lx + 30, yy, 24, DIM)
    c.end()
    w, h = win.size
    img = np.frombuffer(win.read(), np.uint8).reshape(h, w, 3)
    pygame.image.save(pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (w, h), "RGB"), str(out))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

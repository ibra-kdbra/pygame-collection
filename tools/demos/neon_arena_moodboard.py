"""Compose the Neon Arena mood board from engine renders (docs/remakes/neon-arena.md).

    python tools/demos/neon_arena_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by neon_arena_target.py at 1920x1080: hero.png (the target picture), motel.png,
diner.png, lanes.png, lucky.png, bomb.png, wells.png and cast.png (one per ``--look``) and today.png, a screenshot of the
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
PINK, MINT = (255, 108, 168), (96, 226, 236)

LOOKS = [
    ("motel", "The Motel", "Waves 1 to 5: a sunset nobody has repainted, palms, and a red sign that buzzes",
     [(255, 74, 88), (70, 130, 255), (226, 148, 60), (92, 70, 112), (10, 8, 58)]),
    ("diner", "The Diner", "Waves 6 to 10: a coffee cup as wide as a bus, and warm light on teal",
     [(255, 190, 70), (50, 214, 206), (206, 186, 150), (168, 58, 48), (8, 24, 40)]),
    ("lanes", "The Lanes", "Waves 11 to 15: a bowling ball on its way into the pins, under a violet sky",
     [(80, 230, 255), (138, 100, 255), (196, 190, 176), (196, 116, 60), (22, 10, 70)]),
    ("lucky", "Lucky", "Waves 16 to 20: a horseshoe, a clover and two dice, red all round",
     [(132, 255, 96), (255, 92, 72), (190, 142, 52), (170, 52, 50), (38, 6, 10)]),
]
PILLARS = ["Everything that moves is neon", "The net feels every blow", "Nothing hides an enemy", "Same rules, same scores"]
CHANGES = [
    "Real 3D at your screen's full resolution: bent glass tubes with gas in them, steel, wet asphalt, rusty letters",
    "Whatever glows lights the ground below it: a hundred lamps at once, every shot and gem among them",
    "The net is wire hung in a steel frame. A gravity well pulls a funnel in it; today its lines cross in a tangle",
    "A gravity well wears a ring of 14 bulbs, and every hit puts one out: today a thin arc gets shorter",
    "Points are small and stack beside each other: today they cover the fight, and one another",
    "The same enemies, waves, speeds, sizes, scores, trophies and saves",
]
# (image, pixels in a 1920x1080 render: x, y, width, title, line)
MATERIALS = [
    ("cast", (1130, 250, 400), "Gas in glass", "A bright thread in a tinted tube, bent from one piece, on a frame of black steel"),
    ("hero", (1130, 370, 420), "A net of wire", "Drawn down into every well, thrown up by every blast, and tied to the frame all round"),
    ("diner", (560, 60, 460), "The sign", "One letter catches for every wave you clear: all five, and you move to the next yard"),
    ("lucky", (560, 520, 460), "Paint and puddles", "An old sign's face, painted on the ground, chipped and wet, lit by whatever flies over it"),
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
    c.gradient(0, 0, W, H, (30, 18, 66), (8, 8, 20))
    c.glow(W * 0.3, 200, 900, (*PINK, 18))
    c.glow(W * 0.85, H, 900, (*MINT, 14))
    # header
    c.text("NEON ARENA", 80, 120, 30, PINK, weight="bold", tracking=0.18)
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
    label = "Target frame \u00b7 level 4, two snakes and a gravity well, rendered by the engine"
    c.rect(hx + hw - c.measure(label, 22, "semibold") - 66, hy + hh - 70, c.measure(label, 22, "semibold") + 40, 48, (14, 12, 26, 210), radius=24)
    c.text(label, hx + hw - c.measure(label, 22, "semibold") - 46, hy + hh - 46, 22, TEXT, weight="semibold", anchor="middle")
    # the four places and their palettes, beside the hero
    sx = hx + hw + 50
    c.text("FOUR YARDS, FOUR SIGNS", sx, hy + 10, 20, FAINT, weight="semibold", tracking=0.12)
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
    # everything on the field, side by side
    cy = ty + 2 * (th + 110) + 30
    c.text("YOUR SHIP, AND WHAT IS AFTER IT", hx, cy, 20, FAINT, weight="semibold", tracking=0.12)
    cw = W - 160
    ch = cw * 980 / 1920
    c.image(tex["cast"], hx, cy + 24, cw, ch, src=(0.0, 60 / 1080, 1.0, 1040 / 1080), radius=16)
    # two moments
    gy = cy + 24 + ch + 70
    for i, (key, head) in enumerate((("bomb", "A SMART BOMB'S FRONT, EXACTLY WHERE IT HITS"), ("wells", "THREE WELLS, THREE FUNNELS IN ONE NET"))):
        c.text(head, hx + i * (tw + 30), gy, 20, FAINT, weight="semibold", tracking=0.12)
        c.image(tex[key], hx + i * (tw + 30), gy + 24, tw, th, radius=16)
    # materials, as crops
    my = gy + 24 + th + 70
    c.text("GLASS, WIRE AND WATER", hx, my, 20, FAINT, weight="semibold", tracking=0.12)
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
        c.text("Flat lines at 1280x720", hx, ty + th + 60, 20, FAINT)
    lx = hx + tw + 60
    c.text("WHAT CHANGES", lx, ty, 20, FAINT, weight="semibold", tracking=0.12)
    for k, line in enumerate(CHANGES):
        yy = ty + 64 + k * 52
        c.circle(lx + 8, yy - 8, 6, PINK if k % 2 == 0 else MINT)
        c.text(line, lx + 30, yy, 24, DIM)
    c.end()
    w, h = win.size
    img = np.frombuffer(win.read(), np.uint8).reshape(h, w, 3)
    pygame.image.save(pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (w, h), "RGB"), str(out))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

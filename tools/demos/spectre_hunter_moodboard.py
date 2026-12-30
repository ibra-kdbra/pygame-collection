"""Compose the Spectre Hunter mood board from engine renders (docs/remakes/spectre-hunter.md).

    python tools/demos/spectre_hunter_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by spectre_hunter_target.py at 1920x1080: town.png (the target frame), graveyard.png,
manor.png, roofs.png, vaults.png, finale.png, cast.png and bosses.png (one per ``--look``), plus today.png, a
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

W, H = 2400, 3620
TEXT, DIM, FAINT = (246, 244, 252), (194, 188, 214), (142, 136, 170)
AMBER, GHOST = (255, 184, 96), (120, 200, 255)

LOOKS = [
    ("town", "Lamplit streets", "Lit windows and wet cobbles under a violet sky",
     [(34, 24, 92), (150, 128, 150), (92, 96, 150), (255, 200, 120), (86, 50, 46)]),
    ("graveyard", "Whispering graves", "Headstones, pines and the manor on its hill in green mist",
     [(4, 60, 58), (24, 92, 80), (120, 140, 134), (190, 200, 196), (60, 50, 40)]),
    ("manor", "Hollow manor", "Gaslight, damask and tall windows on red carpet",
     [(58, 20, 20), (150, 40, 50), (44, 82, 74), (206, 172, 150), (255, 190, 110)]),
    ("roofs", "Clockwork roofs", "Slate and chimneys around a great lit clock",
     [(8, 30, 90), (30, 64, 130), (90, 120, 160), (226, 206, 160), (60, 150, 160)]),
    ("vaults", "The deep vaults", "Teal lanterns, crystals and skulls on wet flags",
     [(4, 14, 18), (24, 60, 70), (96, 150, 160), (90, 210, 230), (206, 200, 180)]),
    ("finale", "Moonlit reckoning", "The Regent's castle below a silver moon",
     [(56, 24, 120), (110, 70, 170), (176, 160, 210), (236, 236, 250), (255, 110, 210)]),
]
PILLARS = ["Light is your weapon", "Every threat reads", "Six places, one night", "Same hunt, real world"]
CHANGES = [
    "Real 3D at your screen's full resolution, lit by the lamps you run past",
    "A hunter posed in code: hands on the lantern blaster, scarf in the wind",
    "Spectres you can see through, with an edge of light that shows their shape",
    "Moonlight with real shadows, and wet floors that mirror the lamps",
    "The same rules, hit boxes, timing and stages, with their broken ladders mended",
]
# (image, pixels in a 1920x1080 render: x, y, width, title, line)
MATERIALS = [
    ("town", (610, 680, 420), "The hunter", "Blue wool, an amber scarf, brass and walnut; the blaster's lamp glows with its charge"),
    ("town", (1200, 560, 620), "Lamplight", "Warm light pools on wet cobbles, timber and dressed stone"),
    ("manor", (340, 440, 640), "The manor", "Damask, gilt frames, gas globes and a floor polished like glass"),
    ("vaults", (1080, 520, 640), "The vaults", "Bone, crystal and dripping masonry in cold lamplight"),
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
    c.gradient(0, 0, W, H, (24, 18, 46), (8, 8, 16))
    c.glow(W * 0.3, 200, 900, (*AMBER, 20))
    c.glow(W * 0.85, H, 900, (*GHOST, 14))
    # header
    c.text("SPECTRE HUNTER", 80, 120, 30, AMBER, weight="bold", tracking=0.18)
    c.text("Remake direction", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same hunt, rules, saves and trophies.", 80, 250, 28, DIM)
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
    c.image(tex["town"], hx, hy, hw, hh, radius=24)
    label = "Target frame \u00b7 Lamplit streets, rendered by the engine"
    c.rect(hx + 24, hy + hh - 70, c.measure(label, 22, "semibold") + 40, 48, (14, 12, 26, 210), radius=24)
    c.text(label, hx + 44, hy + hh - 46, 22, TEXT, weight="semibold", anchor="middle")
    # the six stages and their palettes, beside the hero
    sx = hx + hw + 50
    c.text("SIX STAGES, ONE NIGHT", sx, hy + 10, 20, FAINT, weight="semibold", tracking=0.12)
    row = (hh - 24) / len(LOOKS)
    for i, (_key, name, line, pal) in enumerate(LOOKS):
        y = hy + 32 + i * row
        c.text(name, sx, y + 32, 28, TEXT, weight="bold")
        c.text(line, sx, y + 62, 21, FAINT)
        sw = (W - 80 - sx) / len(pal)
        for j, col in enumerate(pal):
            c.rect(sx + j * sw, y + 78, sw - 8, 30, col, radius=8)
    # the other five stages and the bosses, rendered
    ty = hy + hh + 70
    tw = (W - 160 - 2 * 30) / 3
    th = tw * 9 / 16
    cards = [(k, n, ln) for k, n, ln, _p in LOOKS[1:]]
    cards.append(("bosses", "Two bosses", "The Mourning Duchess in the manor, the Pale Regent at the end"))
    for i, (key, name, line) in enumerate(cards):
        bx, by = hx + (i % 3) * (tw + 30), ty + (i // 3) * (th + 110)
        c.image(tex[key], bx, by, tw, th, radius=16)
        c.text(name, bx, by + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, by + th + 66, 19, FAINT)
    # the cast: poses and spectres at their sizes in the game
    cy = ty + 2 * (th + 110) + 30
    c.text("THE CAST, AT THEIR SIZES IN THE GAME", hx, cy, 20, FAINT, weight="semibold", tracking=0.12)
    cw = W - 160
    ch = cw * 330 / 1920
    c.image(tex["cast"], hx, cy + 24, cw, ch, src=(0.0, 435 / 1080, 1.0, 765 / 1080), radius=16)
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
        c.circle(lx + 8, yy - 8, 6, AMBER if k % 2 == 0 else GHOST)
        c.text(line, lx + 30, yy, 24, DIM)
    c.end()
    w, h = win.size
    img = np.frombuffer(win.read(), np.uint8).reshape(h, w, 3)
    pygame.image.save(pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (w, h), "RGB"), str(out))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

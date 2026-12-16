"""Compose the Hyperdrive mood board from engine renders (docs/remakes/hyperdrive.md).

    python tools/demos/hyperdrive_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by hyperdrive_target.py: target.png (1920x1080, Neon Dusk), emerald.png,
solar.png, ice.png and abyss.png (any 16:9 size), plus today.png, a screenshot of the current game.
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

W, H = 2400, 2480
TEXT, DIM, FAINT = (246, 246, 250), (186, 182, 204), (128, 124, 148)
PINK, CYAN = (255, 84, 190), (90, 220, 255)

SECTORS = [
    ("target", "Neon Dusk", "A striped sun over grid mountains",
     [(20, 8, 52), (170, 44, 130), (255, 84, 190), (90, 220, 255), (255, 214, 96)]),
    ("emerald", "Emerald Void", "Dark monoliths outlined in green",
     [(2, 14, 18), (14, 90, 80), (70, 255, 180), (255, 190, 70), (40, 220, 200)]),
    ("solar", "Solar Flare", "Skimming a star's molten surface",
     [(38, 8, 22), (255, 120, 44), (255, 170, 70), (255, 84, 84), (120, 240, 255)]),
    ("ice", "Ice Storm", "Crystal spires under an aurora",
     [(6, 14, 44), (110, 160, 230), (160, 226, 255), (80, 255, 170), (255, 110, 190)]),
    ("abyss", "Violet Abyss", "Rings of light in a violet nebula",
     [(8, 2, 28), (90, 40, 200), (176, 116, 255), (190, 245, 90), (255, 110, 200)]),
]
PILLARS = ["Speed and flow", "Hazards you can read", "Reward the edge", "Every sector a new world"]
CHANGES = [
    "Real 3D at your screen's full resolution, instead of the software renderer",
    "A glowing grid floor that mirrors the ship, orbs and hazards",
    "Five sectors that are different places, not just different colours",
    "Obstacles drawn as dark glass outlined in light, readable in any sector",
    "A new ship, engine glow and lights; a HUD in the launcher's style",
]
MATERIALS = [
    ((0.0, 0.5, 0.3, 0.767), "Grid floor", "Glossy black with glowing lines; mirrors what flies over it"),
    ((0.50, 0.40, 0.66, 0.54), "Hazards", "Dark glass blocks, pyramids and walls, outlined in the sector's colours"),
    ((0.30, 0.52, 0.64, 0.84), "The ship", "Swept wings, a lit spine, twin engines that light the floor"),
    ((0.38, 0.25, 0.64, 0.48), "Horizon", "A retro sun and grid mountains, untouched by the fog"),
]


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
    screen.clear(0.03, 0.025, 0.05, 1.0)
    c.begin(screen, (W, H))
    c.gradient(0, 0, W, H, (18, 8, 30), (6, 5, 12))
    c.glow(W * 0.3, 200, 900, (*PINK, 26))
    c.glow(W * 0.85, H, 900, (*CYAN, 18))
    # header
    c.text("HYPERDRIVE", 80, 120, 30, PINK, weight="bold", tracking=0.18)
    c.text("Remake direction", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same rules, modes, saves and trophies.", 80, 250, 28, DIM)
    x = 1180.0
    for p in PILLARS:
        w = c.measure(p, 24, "semibold") + 48
        c.rect(x, 150, w, 54, (255, 255, 255, 22), radius=27, border=1.2, border_color=(255, 255, 255, 40))
        c.text(p, x + 24, 177, 24, TEXT, weight="semibold", anchor="middle")
        x += w + 14
    # hero: the target frame
    hx, hy, hw = 80.0, 300.0, 1440.0
    hh = hw * 9 / 16
    c.shadow(hx, hy, hw, hh, radius=24, blur=50, color=(0, 0, 0, 160), offset=(0, 20))
    c.image(tex["target"], hx, hy, hw, hh, radius=24)
    c.rect(hx + 24, hy + hh - 70, 500, 48, (10, 8, 18, 200), radius=24)
    c.text("Target frame · Neon Dusk, rendered by the engine", hx + 44, hy + hh - 46, 22, TEXT, weight="semibold",
           anchor="middle")
    # the five sectors and their palettes, beside the hero
    sx = hx + hw + 50
    c.text("FIVE SECTORS, ONE EVERY 30 SECONDS", sx, hy + 10, 20, FAINT, weight="semibold", tracking=0.12)
    row = (hh - 40) / 5
    for i, (_key, name, line, pal) in enumerate(SECTORS):
        y = hy + 40 + i * row
        c.text(f"{i + 1}  {name}", sx, y + 34, 30, TEXT, weight="bold")
        c.text(line, sx, y + 68, 21, FAINT)
        n = len(pal)
        sw = (W - 80 - sx) / n
        for j, col in enumerate(pal):
            c.rect(sx + j * sw, y + 86, sw - 8, 34, col, radius=8)
    # the other four sectors, rendered
    ty = hy + hh + 70
    tw = (W - 160 - 3 * 30) / 4
    th = tw * 9 / 16
    for i, (key, name, line, _pal) in enumerate(SECTORS[1:]):
        bx = hx + i * (tw + 30)
        c.image(tex[key], bx, ty, tw, th, radius=16)
        c.text(name, bx, ty + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, ty + th + 66, 19, FAINT)
    # materials, as crops of the target frame
    my = ty + th + 130
    c.text("MATERIALS", hx, my, 20, FAINT, weight="semibold", tracking=0.12)
    my += 24
    mw = (W - 160 - 3 * 30) / 4
    for i, (uv, title, line) in enumerate(MATERIALS):
        bx = hx + i * (mw + 30)
        c.image(tex["target"], bx, my, mw, mw * 0.5, src=uv, radius=14)
        c.text(title, bx, my + mw * 0.5 + 36, 24, TEXT, weight="bold")
        words, rowtxt, rows = line.split(), "", []
        for wd in words:
            trial = (rowtxt + " " + wd).strip()
            if c.measure(trial, 19) > mw:
                rows.append(rowtxt)
                rowtxt = wd
            else:
                rowtxt = trial
        rows.append(rowtxt)
        for k, r in enumerate(rows[:3]):
            c.text(r, bx, my + mw * 0.5 + 66 + k * 26, 19, FAINT)
    # today, for comparison, and what changes
    ty = my + mw * 0.5 + 170
    tw = 560.0
    th = tw * 9 / 16
    if "today" in tex:
        c.text("TODAY", hx, ty, 20, FAINT, weight="semibold", tracking=0.12)
        c.image(tex["today"], hx, ty + 24, tw, th, radius=14)
        c.text("Software 3D at 1280x720", hx, ty + th + 60, 20, FAINT)
    lx = hx + tw + 60
    c.text("WHAT CHANGES", lx, ty, 20, FAINT, weight="semibold", tracking=0.12)
    for k, line in enumerate(CHANGES):
        yy = ty + 64 + k * 52
        c.circle(lx + 8, yy - 8, 6, PINK if k % 2 == 0 else CYAN)
        c.text(line, lx + 30, yy, 24, DIM)
    c.end()
    w, h = win.size
    img = np.frombuffer(win.read(), np.uint8).reshape(h, w, 3)
    pygame.image.save(pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (w, h), "RGB"), str(out))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

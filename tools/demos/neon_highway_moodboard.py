"""Compose the Neon Highway mood board from engine renders (docs/remakes/neon-highway.md).

    python tools/demos/neon_highway_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by neon_highway_target.py: target.png (1920x1080,
the downtown look), sunset.png, harbour.png and dawn.png (any 16:9 size), plus
today.png, a screenshot of the current game. The board is drawn by the engine.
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

W, H = 2400, 2140
TEXT, DIM, FAINT = (246, 246, 250), (186, 182, 204), (128, 124, 148)
PINK, CYAN = (255, 60, 170), (60, 220, 255)

STAGES = [
    ("sunset", "Stage 1 · Sunset Strip", "Golden haze, the sun on the road ahead",
     [(255, 150, 90), (232, 80, 110), (120, 40, 90), (40, 20, 40), (255, 60, 170)]),
    ("target", "Stage 2 · Neon Downtown", "Rain-soaked night, a city that glows",
     [(60, 220, 255), (255, 60, 170), (255, 196, 140), (52, 24, 78), (10, 10, 20)]),
    ("harbour", "Stage 3 · Harbour Fog", "Low visibility, lights loom out of the haze",
     [(24, 60, 78), (60, 150, 170), (255, 196, 140), (200, 40, 60), (8, 16, 24)]),
    ("dawn", "Stage 4 · Dawn Run", "Pale morning, streetlights going out",
     [(176, 150, 176), (240, 200, 200), (120, 110, 140), (60, 220, 255), (255, 60, 170)]),
]
PILLARS = ["Speed you can feel", "A city that glows", "Readable racing", "Arcade, not simulation"]
CHANGES = [
    "Real 3D world at your screen's full resolution, instead of scaled sprites",
    "Per-pixel light from streetlights, neon, tail lights and headlights",
    "Wet roads that mirror the city; fog and haze that give the city depth",
    "Four stage moods with their own sky, haze and grade",
    "A new HUD in the launcher's style: clock, stage progress, speed, chain",
]
MATERIALS = [
    ((0.40, 0.76, 0.56, 0.92), "Wet asphalt", "Mirror-wet with drier patches; neon and tail lights streak across it"),
    ((0.12, 0.42, 0.30, 0.70), "Neon trim", "Pink on the left barrier, cyan on the right: the lane is always framed"),
    ((0.70, 0.15, 0.92, 0.45), "Night towers", "Glass, concrete and neon blocks; whole office floors lit"),
    ((0.40, 0.55, 0.60, 0.78), "The car", "Lofted body, glossy paint, light-bar tail, pink underglow"),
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
    c.gradient(0, 0, W, H, (16, 10, 28), (6, 5, 12))
    c.glow(W * 0.3, 200, 900, (255, 60, 170, 26))
    c.glow(W * 0.85, H, 900, (60, 220, 255, 18))
    # header
    c.text("NEON HIGHWAY", 80, 120, 30, PINK, weight="bold", tracking=0.18)
    c.text("Remake direction", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same rules, modes, saves and trophies.", 80, 250, 28, DIM)
    x = 1240.0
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
    c.rect(hx + 24, hy + hh - 70, 520, 48, (10, 8, 18, 200), radius=24)
    c.text("Target frame · Neon Downtown, rendered by the engine", hx + 44, hy + hh - 46, 22, TEXT,
           weight="semibold", anchor="middle")
    # stage moods on the right
    sx, sw = hx + hw + 40, W - (hx + hw + 40) - 80
    sh = sw * 9 / 16
    y = hy
    for key, title, line, _pal in STAGES:
        if key == "target":
            continue
        c.image(tex[key], sx, y, sw, sh, radius=18)
        c.text(title, sx, y + sh + 34, 24, TEXT, weight="bold")
        c.text(line, sx, y + sh + 64, 20, FAINT)
        y += sh + 96
    # palettes
    py = hy + hh + 70
    c.text("STAGE PALETTES", hx, py, 20, FAINT, weight="semibold", tracking=0.12)
    py += 24
    cw = (hw - 3 * 30) / 4
    for i, (_key, title, _line, pal) in enumerate(STAGES):
        bx = hx + i * (cw + 30)
        n = len(pal)
        for j, col in enumerate(pal):
            c.rect(bx + j * (cw / n), py, cw / n - 6, 70, col, radius=10)
        c.text(title.split(" · ")[1], bx, py + 104, 22, DIM, weight="semibold")
    # materials, as crops of the target frame
    my = py + 150
    c.text("MATERIALS", hx, my, 20, FAINT, weight="semibold", tracking=0.12)
    my += 24
    mw = (hw - 3 * 30) / 4
    for i, (uv, title, line) in enumerate(MATERIALS):
        bx = hx + i * (mw + 30)
        c.image(tex["target"], bx, my, mw, mw * 0.5, src=uv, radius=14)
        c.text(title, bx, my + mw * 0.5 + 36, 24, TEXT, weight="bold")
        words = line.split()
        row, rows = "", []
        for wd in words:
            trial = (row + " " + wd).strip()
            if c.measure(trial, 19) > mw:
                rows.append(row)
                row = wd
            else:
                row = trial
        rows.append(row)
        for k, r in enumerate(rows[:3]):
            c.text(r, bx, my + mw * 0.5 + 66 + k * 26, 19, FAINT)
    # today, for comparison, and what changes
    ty = my + mw * 0.5 + 170
    tw = 560.0
    th = tw * 9 / 16
    if "today" in tex:
        c.text("TODAY", hx, ty, 20, FAINT, weight="semibold", tracking=0.12)
        c.image(tex["today"], hx, ty + 24, tw, th, radius=14)
        c.text("Pseudo-3D sprites at 1280x720", hx, ty + th + 60, 20, FAINT)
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

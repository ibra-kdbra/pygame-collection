"""Compose the Dune Runner mood board from engine renders (docs/remakes/dune-runner.md).

    python tools/demos/dune_runner_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by dune_runner_target.py at 1920x1080: dusk.png (the target frame), dawn.png,
day.png, night.png and cast.png (``--look cast``), plus today.png, a screenshot of the current game. The board
is drawn by the engine.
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

W, H = 2400, 3060
TEXT, DIM, FAINT = (250, 244, 238), (206, 186, 176), (150, 128, 124)
AMBER, TEAL = (255, 176, 92), (60, 226, 214)

TIMES = [
    ("dawn", "Dawn", "A violet sky warming to peach; soft, low light",
     [(70, 62, 140), (170, 120, 150), (255, 176, 150), (226, 176, 150), (226, 140, 120)]),
    ("day", "Midday", "Pale gold sand under a high sun, crisp short shadows",
     [(96, 140, 170), (206, 170, 150), (236, 192, 132), (232, 150, 112), (56, 150, 104)]),
    ("dusk", "Dusk", "Rose and amber; the sun low and the shadows long",
     [(40, 42, 118), (126, 64, 118), (255, 160, 120), (232, 170, 132), (224, 124, 104)]),
    ("night", "Night", "Silver dunes under the moon and stars; the scarf glows",
     [(10, 14, 44), (44, 50, 108), (150, 160, 210), (190, 205, 255), (60, 230, 220)]),
]
PILLARS = ["A fox with personality", "Read every hazard", "A day you can feel", "Same run, real world"]
CHANGES = [
    "Real 3D at your screen's full resolution: perspective dunes, buttes and sky",
    "A low-poly fox animated in code, its scarf streaming faster as you speed up",
    "A sun and moon that move through the day, with real shadows",
    "Sinkholes you see into, spires of layered rock, drones with glowing eyes",
    "The same 2D rules, hit boxes and timing: only the picture changes",
]
# (image, uv rectangle, title, line)
MATERIALS = [
    ("cast", (0.03, 0.478, 0.26, 0.683), "The fox", "Low-poly fur, cream chest and tail tip, dark socks, a teal scarf"),
    ("cast", (0.25, 0.44, 0.52, 0.68), "Sandstone", "Weathered spires in layered rock, faceted, with rubble at the foot"),
    ("cast", (0.62, 0.49, 0.84, 0.685), "Drones", "Blue drones fly at head height; amber skimmers bare their teeth"),
    ("dusk", (0.745, 0.66, 0.995, 0.882), "Sinkholes", "A dark throat in the trail, its far wall lit, so you see it coming"),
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
    screen.clear(0.05, 0.03, 0.04, 1.0)
    c.begin(screen, (W, H))
    c.gradient(0, 0, W, H, (34, 16, 26), (10, 7, 12))
    c.glow(W * 0.3, 200, 900, (*AMBER, 24))
    c.glow(W * 0.85, H, 900, (*TEAL, 14))
    # header
    c.text("DUNE RUNNER", 80, 120, 30, AMBER, weight="bold", tracking=0.18)
    c.text("Remake direction", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same run, rules, saves and trophies.", 80, 250, 28, DIM)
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
    c.image(tex["dusk"], hx, hy, hw, hh, radius=24)
    c.rect(hx + 24, hy + hh - 70, 470, 48, (18, 10, 16, 200), radius=24)
    c.text("Target frame · Dusk, rendered by the engine", hx + 44, hy + hh - 46, 22, TEXT, weight="semibold",
           anchor="middle")
    # the four times of day and their palettes, beside the hero
    sx = hx + hw + 50
    c.text("ONE DAY EVERY 110 SECONDS", sx, hy + 10, 20, FAINT, weight="semibold", tracking=0.12)
    row = (hh - 40) / 4
    for i, (_key, name, line, pal) in enumerate(TIMES):
        y = hy + 40 + i * row
        c.text(name, sx, y + 40, 32, TEXT, weight="bold")
        for k, part in enumerate(wrap(c, line, W - 80 - sx, 21)[:2]):
            c.text(part, sx, y + 74 + k * 26, 21, FAINT)
        n = len(pal)
        sw = (W - 80 - sx) / n
        for j, col in enumerate(pal):
            c.rect(sx + j * sw, y + 112 + (26 if len(wrap(c, line, W - 80 - sx, 21)) > 1 else 0), sw - 8, 34, col,
                   radius=8)
    # the other three times, rendered
    ty = hy + hh + 70
    tw = (W - 160 - 2 * 30) / 3
    th = tw * 9 / 16
    for i, (key, name, line, _pal) in enumerate(t for t in TIMES if t[0] != "dusk"):
        bx = hx + i * (tw + 30)
        c.image(tex[key], bx, ty, tw, th, radius=16)
        c.text(name, bx, ty + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, ty + th + 66, 19, FAINT)
    # the cast: every obstacle at its size in the game
    cy = ty + th + 130
    c.text("THE CAST, AT THEIR SIZES IN THE GAME", hx, cy, 20, FAINT, weight="semibold", tracking=0.12)
    cw = W - 160
    ch = cw * 0.152
    c.image(tex["cast"], hx, cy + 24, cw, ch, src=(0.0, 0.5, 1.0, 0.5 + 0.152 * 1920 / 1080), radius=16)
    # materials, as crops
    my = cy + 24 + ch + 70
    c.text("MATERIALS", hx, my, 20, FAINT, weight="semibold", tracking=0.12)
    my += 24
    mw = (W - 160 - 3 * 30) / 4
    for i, (key, uv, title, line) in enumerate(MATERIALS):
        bx = hx + i * (mw + 30)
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

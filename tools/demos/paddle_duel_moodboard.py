"""Compose the Paddle Duel mood board from engine renders (docs/remakes/paddle-duel.md).

    python tools/demos/paddle_duel_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by paddle_duel_target.py, one per ``--look``: hero.png (the target picture), garden.png,
midnight.png, terrace.png, serve.png, long.png, goal.png, cast.png, ball.png and cat.png at 1920x1080 or 3840x2160, wide.png (the
hero scene at 2560x720), and today.png, a screenshot of the current game. The board is drawn by the engine.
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

W, H = 2400, 5890
TEXT, DIM, FAINT = (248, 244, 236), (208, 196, 184), (164, 148, 138)
GOLD, TEAL = (236, 184, 98), (70, 236, 232)

LOOKS = [
    ("hero", "The Salon", "Vs CPU, against the croupier: walnut, a fire, and a gramophone in the corner",
     [(116, 64, 30), (150, 42, 34), (34, 74, 52), (18, 66, 112), (236, 184, 98)]),
    ("garden", "The Winter Garden", "Vs CPU Easy, against the bellboy: morning sun, palms and scales of green lacquer",
     [(16, 92, 66), (190, 138, 82), (226, 220, 204), (206, 104, 74), (236, 196, 116)]),
    ("midnight", "The Midnight Room", "Vs CPU Hard, against the maestro: midnight-blue lacquer and chrome over the whole city",
     [(13, 15, 30), (34, 44, 128), (110, 124, 170), (255, 190, 118), (214, 222, 238)]),
    ("terrace", "The Terrace", "2 Players, nobody but the two of you: the last of the sun on the bay",
     [(92, 52, 26), (206, 176, 138), (44, 24, 60), (40, 70, 118), (255, 158, 88)]),
]
PILLARS = ["A table you want to touch", "The ball is the lamp", "Somebody sits across", "Same rules, same scores"]
CHANGES = [
    "Real 3D at your screen's full resolution: lacquer, brass, veneer and glass in a room of their own",
    "Every mode gets its own table: four rooms in one hotel, and one opponent with a face in each",
    "The ball lights the table: amber when it is slow, gold, white, and blue at the very end",
    "A long rally shortens the paddles by sliding their ends into a brass collar, so you see why",
    "The score stands on the table, in a tower of brass, with a lamp for each of the seven points",
    "The same paddles, speeds, spin, opponents, scores, trophies and saves",
]
# (image, share of the picture: x, y, width, title, line)
MATERIALS = [
    ("hero", (0.405, 0.455, 0.150), "Lacquer and walnut", "Burl under a finger of clear lacquer, a sunburst of brass let into it, and the ball's light on both"),
    ("ball", (0.378, 0.262, 0.420), "The ball", "Blown glass with a filament in it and a hoop of brass, so that you can see it roll and spin"),
    ("garden", (0.055, 0.712, 0.160), "Your paddle", "Teal enamel and cream leather in a brass collar, on a rod that runs through the rail"),
    ("cat", (0.215, 0.340, 0.460), "The hotel's cat", "In every room, on the best chair. It follows the ball with its head, and it has seen worse"),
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
    c.gradient(0, 0, W, H, (40, 24, 18), (10, 9, 16))
    c.glow(W * 0.3, 200, 900, (*GOLD, 14))
    c.glow(W * 0.85, H, 900, (*TEAL, 8))
    # header
    c.text("PADDLE DUEL", 80, 120, 30, GOLD, weight="bold", tracking=0.18)
    c.text("Remake direction", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same rules, opponents and saves.", 80, 250, 28, DIM)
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
    label = "Target frame \u00b7 the ninth hit of a rally in the Salon, rendered by the engine"
    wide = c.measure(label, 22, "semibold")
    c.text(label, hx + hw - wide, hy + hh + 36, 22, DIM, weight="semibold")
    # the rooms and their palettes, beside the hero
    sx = hx + hw + 50
    c.text("FOUR ROOMS, FOUR TABLES", sx, hy + 10, 20, FAINT, weight="semibold", tracking=0.12)
    row = (hh - 40) / len(LOOKS)
    for i, (_key, name, line, pal) in enumerate(LOOKS):
        y = hy + 32 + i * row
        c.text(name, sx, y + 32, 28, TEXT, weight="bold")
        for k, part in enumerate(wrap(c, line, W - 80 - sx, 20)[:2]):
            c.text(part, sx, y + 62 + k * 27, 20, FAINT)
        sw = (W - 80 - sx) / len(pal)
        for j, col in enumerate(pal):
            c.rect(sx + j * sw, y + 106, sw - 8, 32, col, radius=8)
    # the other three, and what a point looks like
    ty = hy + hh + 90
    tw = (W - 160 - 30) / 2
    th = tw * 9 / 16
    cells = [(k, n, t) for k, n, t, _p in LOOKS[1:]] + [("long", "A rally that has gone on too long", "31 hits: the paddles have slid shut, and the ball has turned blue")]
    for i, (key, name, line) in enumerate(cells):
        bx, by = hx + (i % 2) * (tw + 30), ty + (i // 2) * (th + 110)
        c.image(tex[key], bx, by, tw, th, radius=16)
        c.text(name, bx, by + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, by + th + 66, 19, FAINT)
    # who sits across
    cy = ty + 2 * (th + 110) + 30
    c.text("WHO SITS ACROSS: THE BELLBOY, THE CROUPIER AND THE MAESTRO. THE PADDLE AS IT SHRINKS, AND THE BALL AS IT HEATS UP", hx, cy, 20, FAINT, weight="semibold", tracking=0.12)
    cw = W - 160
    ch = cw * 1080 / 1920 * 0.60
    c.image(tex["cast"], hx, cy + 24, cw, ch, src=(0.0, 0.18, 1.0, 0.78), radius=16)
    # two moments
    gy = cy + 24 + ch + 70
    for i, (key, head) in enumerate((("serve", "ARROWS IN THE LACQUER SAY WHO THE NEXT BALL GOES TO"), ("goal", "A POINT: THE BALL DROPS INTO THE TROUGH, AND A LAMP LIGHTS UP"))):
        c.text(head, hx + i * (tw + 30), gy, 20, FAINT, weight="semibold", tracking=0.12)
        c.image(tex[key], hx + i * (tw + 30), gy + 24, tw, th, radius=16)
    # any window
    wy = gy + 24 + th + 70
    c.text("A WIDER SCREEN SEES MORE OF THE ROOM: 32:9", hx, wy, 20, FAINT, weight="semibold", tracking=0.12)
    wh = cw * 720 / 2560
    c.image(tex["wide"], hx, wy + 24, cw, wh, radius=16)
    # materials, as crops
    my = wy + 24 + wh + 70
    c.text("LACQUER, GLASS, ENAMEL AND FUR", hx, my, 20, FAINT, weight="semibold", tracking=0.12)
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
        c.text("Flat shapes on a dark field at 1280x720", hx, ty + th + 60, 20, FAINT)
    lx = hx + tw + 60
    c.text("WHAT CHANGES", lx, ty, 20, FAINT, weight="semibold", tracking=0.12)
    for k, line in enumerate(CHANGES):
        yy = ty + 64 + k * 52
        c.circle(lx + 8, yy - 8, 6, GOLD if k % 2 == 0 else TEAL)
        c.text(line, lx + 30, yy, 24, DIM)
    print(f"the board ends at {max(ty + th + 60, ty + 64 + 5 * 52) + 60:.0f} of {H}")
    c.end()
    w, h = win.size
    img = np.frombuffer(win.read(), np.uint8).reshape(h, w, 3)
    pygame.image.save(pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (w, h), "RGB"), str(out))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

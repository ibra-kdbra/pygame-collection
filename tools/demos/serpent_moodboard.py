"""Compose the Serpent mood board from engine renders (docs/remakes/serpent.md).

    python tools/demos/serpent_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by serpent_target.py, one per ``--look``: hero.png (palm, the target picture), lily.png, night.png,
shift.png, long.png, fruit.png, coats.png, close.png, closenight.png and swim.png at 1920x1080 or more, wide.png (palm at 2560x720),
tall.png and tallnight.png (lily and night at 1080x1920), and today.png, a screenshot of the current game. The board is drawn by the engine.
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

W, H = 2400, 4790
TEXT, DIM, FAINT = (246, 246, 234), (200, 208, 192), (150, 164, 146)
GOLD, TEAL = (250, 204, 84), (90, 236, 210)

LOOKS = [
    ("hero", "The Palm House", "Classic \u00b7 late afternoon, and the shadow of the roof on cement tiles", [(216, 205, 180), (184, 186, 162), (22, 158, 84), (250, 204, 84), (232, 74, 74)]),
    ("lily", "The Lily House", "Wrap \u00b7 dusk, and lamps under the water of the basin", [(96, 206, 200), (28, 84, 120), (255, 104, 52), (110, 166, 62), (130, 128, 255)]),
    ("night", "The Night House", "Maze \u00b7 moonlight on slate, and plants that shine", [(88, 98, 132), (112, 92, 196), (70, 236, 220), (190, 110, 255), (226, 178, 96)]),
]
PILLARS = ["A serpent that is alive", "A house for every mode", "Clear at a glance", "Same rules, same scores"]
CHANGES = [
    "Real 3D at your screen's full resolution: scales that shimmer, leaves that light comes through",
    "Three houses, one for each mode, each with a light and a serpent of its own",
    "The body winds as it goes, gets thicker where it has just swallowed something, and has a tail",
    "In Wrap it dives under a rope of floats and comes up again on the other side",
    "In Maze the walls are pots of shining plants, and new ones come up out of the floor",
    "The same steps, speeds, points, streaks, trophies and saves",
]
# (image, share of the picture: x, y, width, title, line)
MATERIALS = [
    ("close", (0.12, 0.24, 0.56), "Scales", "Every scale has one colour, and the diamonds on its back are made of whole ones"),
    ("swim", (0.40, 0.30, 0.52), "Under the rope", "Whatever goes out on one side is on its way in on the other"),
    ("closenight", (0.30, 0.18, 0.52), "Pots that shine", "A pot is a wall. Its light falls on the floor around it"),
    ("hero", (0.0, 0.0, 0.34), "What grows there", "Painted, cut out and folded with numbers, like everything here"),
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
    c.gradient(0, 0, W, H, (20, 38, 30), (7, 12, 14))
    c.glow(W * 0.3, 200, 900, (*GOLD, 14))
    c.glow(W * 0.85, H, 900, (*TEAL, 8))

    def head(text, x, y):
        c.text(text, x, y, 20, FAINT, weight="semibold", tracking=0.12)

    # header
    c.text("SERPENT", 80, 120, 30, GOLD, weight="bold", tracking=0.18)
    c.text("Remake direction", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same rules, scores and saves.", 80, 250, 28, DIM)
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
    label = "Target frame \u00b7 the serpent on its way to a mandarin in the Palm House, rendered by the engine"
    c.text(label, hx + hw - c.measure(label, 22, "semibold"), hy + hh + 36, 22, DIM, weight="semibold")
    # the halls and their palettes, beside the hero
    sx = hx + hw + 50
    head("THREE HOUSES, THREE LIGHTS", sx, hy + 10)
    row = (hh - 24) / len(LOOKS)
    for i, (_key, name, line, pal) in enumerate(LOOKS):
        y = hy + 40 + i * row
        c.text(name, sx, y + 34, 34, TEXT, weight="bold")
        for k, part in enumerate(wrap(c, line, W - 80 - sx, 20)[:2]):
            c.text(part, sx, y + 72 + k * 28, 20, FAINT)
        sw = (W - 80 - sx) / len(pal)
        for j, col in enumerate(pal):
            c.rect(sx + j * sw, y + 140, sw - 10, 54, col, radius=9)
    # the other two, how the floor changes, and an old serpent
    ty = hy + hh + 90
    tw = (W - 160 - 30) / 2
    th = tw * 9 / 16
    cells = [("lily", "The Lily House", "Wrap: there is no edge. The serpent goes under the rope and comes up on the other side"),
             ("night", "The Night House", "Maze: pots of shining plants stand in the way"),
             ("shift", "New pots come up", "Every five fruits the maze changes. Two seconds before, one sees where"),
             ("long", "An old serpent", "Seventy cells long, and still one sees at once where there is room")]
    for i, (key, name, line) in enumerate(cells):
        bx, by = hx + (i % 2) * (tw + 30), ty + (i // 2) * (th + 110)
        c.image(tex[key], bx, by, tw, th, radius=16)
        c.text(name, bx, by + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, by + th + 66, 19, FAINT)
    # who lives there, and what it eats
    cy = ty + 2 * (th + 110) + 30
    cw = W - 160
    head("A SERPENT FOR EVERY HOUSE", hx, cy)
    head("FOUR FRUITS, A STAR FRUIT THAT IS SOON GONE, AND A SNAIL THAT SLOWS EVERYTHING DOWN", hx + tw + 30, cy)
    c.image(tex["coats"], hx, cy + 24, tw, tw * 0.44, src=(0.0, 0.115, 1.0, 0.897), radius=16)
    c.image(tex["fruit"], hx + tw + 30, cy + 24, tw, tw * 0.44, src=(0.0, 0.14, 1.0, 0.92), radius=16)
    # any window: tall ones, a wide one
    gy = cy + 24 + tw * 0.44 + 70
    tall_h = 940.0
    tall_w = tall_h * 1080 / 1920
    wide_w = cw - 2 * tall_w - 60
    wide_h = wide_w * 720 / 2560
    head("AN UPRIGHT SCREEN SEES MORE OF WHAT GROWS THERE", hx, gy)
    for i, key in enumerate(("tall", "tallnight")):
        c.image(tex[key], hx + i * (tall_w + 30), gy + 24, tall_w, tall_h, radius=16)
    wx = hx + 2 * (tall_w + 30)
    head("AND SO DOES A WIDE ONE: 32:9", wx, gy)
    c.image(tex["wide"], wx, gy + 24, wide_w, wide_h, radius=16)
    # materials, as crops, under the wide one
    my = gy + 24 + wide_h + 40
    mw = (wide_w - 24) / 2
    for i, (key, (px, py, pw), title, line) in enumerate(MATERIALS):
        bx, by = wx + (i % 2) * (mw + 24), my + (i // 2) * 322
        uv = (px, py, px + pw, py + pw * 0.36 * 16 / 9)
        c.image(tex[key], bx, by, mw, mw * 0.36, src=uv, radius=14)
        c.text(title, bx, by + mw * 0.36 + 32, 22, TEXT, weight="bold")
        for k, part in enumerate(wrap(c, line, mw, 17)[:2]):
            c.text(part, bx, by + mw * 0.36 + 58 + k * 23, 17, FAINT)
    # today, for comparison, and what changes
    ty = gy + 24 + tall_h + 90
    tw = 560.0
    th = tw * 9 / 16
    if "today" in tex:
        head("TODAY", hx, ty)
        c.image(tex["today"], hx, ty + 24, tw, th, radius=14)
        c.text("The same moment on today's flat board", hx, ty + th + 60, 20, FAINT)
    lx = hx + tw + 60
    head("WHAT CHANGES", lx, ty)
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

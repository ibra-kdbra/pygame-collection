"""Compose the Ember Depths mood board from engine renders (docs/remakes/ember-depths.md).

    python tools/demos/ember_depths_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by ember_depths_target.py at 1920x1080: hero.png (the target picture), hollow.png,
warden.png, sunken.png, ember.png, eater.png, dark.png, dawn.png, cast.png and loot.png (one per ``--look``) and today.png, the
current game's picture of the room in hero.png. The board is drawn by the engine.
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

W, H = 2400, 6130
TEXT, DIM, FAINT = (250, 247, 242), (208, 200, 194), (156, 148, 146)
AMBER, TEAL = (255, 178, 74), (96, 190, 206)

REALMS = [
    ("hero", "The Undercroft", "Floors 1 to 3: pale stone, urns, empty bottles and cobwebs",
     [(255, 200, 142), (206, 188, 160), (138, 124, 100), (104, 226, 150), (190, 36, 38)]),
    ("hollow", "The Hollow", "Floors 4 and 5: the Warden's soot-black brick, iron, and old red cloth",
     [(255, 160, 96), (178, 96, 62), (96, 44, 30), (190, 36, 38), (168, 162, 168)]),
    ("sunken", "The Sunken Halls", "Floors 6 to 8: green stone under black water that gives every light back",
     [(214, 206, 158), (134, 162, 172), (44, 108, 122), (98, 156, 98), (8, 22, 40)]),
    ("ember", "The Ember Deep", "Floors 9 and 10: black rock, split, with the fire still under it",
     [(255, 84, 28), (146, 134, 144), (94, 72, 70), (52, 38, 78), (12, 8, 20)]),
]
PILLARS = ["One lantern is all the light", "You see what you know", "Danger shows before it strikes", "Same rules, same scores"]
MOMENTS = [
    ("warden", "THE WARDEN LOWERS ITS HORNS, AND THE FLOOR SHOWS WHERE IT WILL RUN"),
    ("eater", "THE LANTERN EATER, IN FRONT OF THE WAY OUT"),
    ("dark", "SEVEN DROPS OF OIL LEFT: THE LIGHT DRAWS IN, AND THE PICTURE WITH IT"),
    ("dawn", "THE STAIRS OUT, AND THE FIRST DAYLIGHT IN TEN FLOORS"),
]
CHANGES = [
    "Real 3D at your screen's full resolution: hewn stone, wet floors, cloth, glass and old iron",
    "The lantern is a real lamp. Pillars and monsters throw long shadows that turn as you walk",
    "What you have walked past stays in a cold, dim light. What you have not seen is black",
    "Walls that would hide a floor sink into the ground, so nothing is ever behind one",
    "You see the axe, the spider and the chest with teeth: today they are small signs on tiles",
    "The same floors, monsters, turns, finds, scores, trophies and saves",
]
# (image, pixels in a 1920x1080 render: x, y, width, title, line)
MATERIALS = [
    ("hero", (900, 400, 340), "Stone with edges", "Every slab is cut and laid on its own, worn round and chipped, and nothing repeats"),
    ("sunken", (1080, 260, 340), "Water", "A hand deep and black. It mirrors the caller's staff, and a few dry stones stand out of it"),
    ("ember", (600, 620, 340), "Fire below", "The cracks glow by themselves, and go on glowing in the rooms you have left behind"),
    ("warden", (1160, 400, 340), "Iron and red cloth", "The Warden's plate is the best there is to find, and you can wear it yourself"),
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
    screen.clear(0.03, 0.03, 0.04, 1.0)
    c.begin(screen, (W, H))
    c.gradient(0, 0, W, H, (44, 28, 22), (12, 10, 18))
    c.glow(W * 0.3, 200, 900, (*AMBER, 18))
    c.glow(W * 0.85, H, 900, (*TEAL, 12))
    # header
    c.text("EMBER DEPTHS", 80, 120, 30, AMBER, weight="bold", tracking=0.18)
    c.text("Remake direction", 80, 196, 64, TEXT, weight="bold")
    c.text("Real 3D on the Arcadium engine. Same rules, floors, scores and saves.", 80, 250, 28, DIM)
    x = W - 80 - sum(c.measure(p, 22, "semibold") + 44 for p in PILLARS) - 12 * (len(PILLARS) - 1)
    for p in PILLARS:
        w = c.measure(p, 22, "semibold") + 44
        c.rect(x, 150, w, 54, (255, 255, 255, 22), radius=27, border=1.2, border_color=(255, 255, 255, 40))
        c.text(p, x + 22, 177, 22, TEXT, weight="semibold", anchor="middle")
        x += w + 12
    # the target frame
    hx, hy, hw = 80.0, 300.0, 1440.0
    hh = hw * 9 / 16
    c.shadow(hx, hy, hw, hh, radius=24, blur=50, color=(0, 0, 0, 160), offset=(0, 20))
    c.image(tex["hero"], hx, hy, hw, hh, radius=24)
    # the four realms and their palettes, beside it
    sx = hx + hw + 50
    c.text("FOUR REALMS, TEN FLOORS", sx, hy + 10, 20, FAINT, weight="semibold", tracking=0.12)
    row = (hh - 40) / len(REALMS)
    for i, (_key, name, line, pal) in enumerate(REALMS):
        y = hy + 32 + i * row
        c.text(name, sx, y + 32, 28, TEXT, weight="bold")
        for k, part in enumerate(wrap(c, line, W - 80 - sx, 19)[:2]):
            c.text(part, sx, y + 62 + k * 24, 19, FAINT)
        sw = (W - 80 - sx) / len(pal)
        for j, col in enumerate(pal):
            c.rect(sx + j * sw, y + 104, sw - 8, 30, col, radius=8)
    c.text("Target frame: floor 2, rendered by the engine while the real game runs in it", hx, hy + hh + 40, 22, DIM, weight="semibold")
    # the same room, today
    ty = hy + hh + 90
    tw = (W - 160 - 30) / 2
    th = tw * 9 / 16
    for i, (key, head, line) in enumerate((("today", "TODAY", "The same room, the same turn, as the game draws it now"),
                                           ("hollow", "THE HOLLOW", "A Moss Brute with its fists up. The tile it is going to hit glows red"),
                                           ("sunken", "THE SUNKEN HALLS", "A Hollow Caller and the imps it has called"),
                                           ("ember", "THE EMBER DEEP", "A Powder Keg about to go off, and how far that will reach"))):
        bx, by = hx + (i % 2) * (tw + 30), ty + (i // 2) * (th + 120)
        c.text(head, bx, by, 20, AMBER if key == "today" else FAINT, weight="semibold", tracking=0.12)
        c.image(tex[key], bx, by + 24, tw, th, radius=16)
        c.text(line, bx, by + th + 58, 20, FAINT)
    # who is down there, and what
    cy = ty + 2 * (th + 120) + 20
    cw = W - 160
    c.text("YOU, AND WHO LIVES DOWN THERE", hx, cy, 20, FAINT, weight="semibold", tracking=0.12)
    top, low = 150, 950
    ch = cw * (low - top) / 1920
    c.image(tex["cast"], hx, cy + 24, cw, ch, src=(0.0, top / 1080, 1.0, low / 1080), radius=16)
    ly = cy + 24 + ch + 70
    c.text("WHAT YOU FIND: EACH POTION HAS A SHAPE AS WELL AS A COLOUR", hx, ly, 20, FAINT, weight="semibold", tracking=0.12)
    top, low = 220, 880
    lh = cw * 0.62 * (low - top) / 1400
    c.image(tex["loot"], hx, ly + 24, cw * 0.62, lh, src=(260 / 1920, top / 1080, 1660 / 1920, low / 1080), radius=16)
    # materials, as crops beside it
    mx, mw = hx + cw * 0.62 + 40, cw * 0.38 - 40
    mh = (lh - 3 * 24) / 4
    for i, (key, (px, py, pw), title, line) in enumerate(MATERIALS):
        by = ly + 24 + i * (mh + 24)
        iw = mh * 1.6
        uv = (px / 1920, py / 1080, (px + pw) / 1920, (py + pw / 1.6) / 1080)
        c.image(tex[key], mx, by, iw, mh, src=uv, radius=14)
        c.text(title, mx + iw + 24, by + 34, 24, TEXT, weight="bold")
        for k, part in enumerate(wrap(c, line, mw - iw - 24, 19)[:5]):
            c.text(part, mx + iw + 24, by + 66 + k * 26, 19, FAINT)
    # four moments
    gy = ly + 24 + lh + 70
    for i, (key, head) in enumerate(MOMENTS):
        bx, by = hx + (i % 2) * (tw + 30), gy + (i // 2) * (th + 80)
        c.text(head, bx, by, 18, FAINT, weight="semibold", tracking=0.08)
        c.image(tex[key], bx, by + 24, tw, th, radius=16)
    # what changes
    ty = gy + 2 * (th + 80) + 20
    c.text("WHAT CHANGES", hx, ty, 20, FAINT, weight="semibold", tracking=0.12)
    for k, line in enumerate(CHANGES):
        bx, yy = hx + (k % 2) * (tw + 30), ty + 50 + (k // 2) * 48
        c.circle(bx + 8, yy - 8, 6, AMBER if k % 2 == 0 else TEAL)
        c.text(line, bx + 30, yy, 23, DIM)
    c.end()
    w, h = win.size
    img = np.frombuffer(win.read(), np.uint8).reshape(h, w, 3)
    pygame.image.save(pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (w, h), "RGB"), str(out))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

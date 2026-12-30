"""Compose the Blockfall mood board from engine renders (docs/remakes/blockfall.md).

    python tools/demos/blockfall_moodboard.py IMAGES_DIR OUT.png

IMAGES_DIR holds the renders made by blockfall_target.py, one per ``--look``: hero.png (dawn, the target picture), noon.png, dusk.png,
aurora.png, stars.png, eclipse.png, clear.png, stones.png, close.png and dial.png at 1920x1080 or 3840x2160, wide.png (aurora at
2560x720), tall.png (dusk at 1080x1920), and today.png, a screenshot of the current game. The board is drawn by the engine.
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

W, H = 2400, 5660
TEXT, DIM, FAINT = (248, 244, 236), (206, 202, 214), (160, 156, 176)
GOLD, TEAL = (236, 190, 110), (96, 226, 255)

LOOKS = [
    ("hero", "The Library", "Lines 1 to 30 \u00b7 dawn over the mountains, walnut, oak and books", [(203, 173, 138), (255, 196, 142), (150, 120, 176), (96, 54, 32), (226, 178, 104)]),
    ("noon", "The Bath", "31 to 60 \u00b7 noon by the sea: white plaster, glazed tiles and orange trees", [(226, 221, 208), (22, 92, 168), (20, 140, 150), (206, 96, 44), (232, 186, 96)]),
    ("dusk", "The Station", "61 to 90 \u00b7 the last sun over a harbour, brick and iron", [(111, 60, 44), (255, 128, 60), (120, 52, 110), (30, 58, 44), (214, 160, 92)]),
    ("aurora", "The Ice Hall", "91 to 120 \u00b7 northern lights, blue ice, crystals and storm lamps", [(112, 158, 190), (124, 240, 204), (22, 40, 92), (150, 214, 255), (196, 216, 232)]),
    ("stars", "The Observatory", "121 to 150 \u00b7 beyond the hours: dark marble with veins of gold", [(19, 19, 31), (92, 80, 168), (196, 120, 160), (30, 120, 150), (238, 196, 118)]),
    ("eclipse", "The Eclipse", "Ultra \u00b7 two minutes of a total eclipse, and two hourglasses", [(112, 68, 54), (238, 128, 72), (52, 40, 104), (18, 16, 36), (244, 190, 96)]),
]
PILLARS = ["A window you fill with light", "The hour goes with your lines", "Clear at a glance", "Same rules, same scores"]
CHANGES = [
    "Real 3D at your screen's full resolution: cut stones that the engine follows light through",
    "Five halls in one Marathon, one for every thirty lines, and a sixth for Ultra",
    "The stack throws its own colours onto the floor, the walls and into the air",
    "Every kind of stone has a cut of its own, so colour is never the only sign",
    "Where a piece would land you see its empty settings, and it is held in gold until it lies",
    "The same pieces, turns, speeds, scores, trophies and saves",
]
# (image, share of the picture: x, y, width, title, line)
MATERIALS = [
    ("close", (0.30, 0.30, 0.42), "Cut stones", "Light goes in at the back, from facet to facet, and comes out in the stone's colour"),
    ("hero", (0.56, 0.70, 0.27), "Their light on the floor", "Every stone colours the light of its own cell, and it falls where the sun would throw it"),
    ("noon", (0.0, 0.70, 0.26), "Plaster and glazed tiles", "Painted with numbers, like everything here, and each leans a little its own way"),
    ("dial", (0.395, 0.095, 0.21), "The clock", "Over every window, in the stones' own colours: its hands show the hour of the hall"),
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
    c.gradient(0, 0, W, H, (34, 26, 44), (9, 9, 18))
    c.glow(W * 0.3, 200, 900, (*GOLD, 14))
    c.glow(W * 0.85, H, 900, (*TEAL, 8))

    def head(text, x, y):
        c.text(text, x, y, 20, FAINT, weight="semibold", tracking=0.12)

    # header
    c.text("BLOCKFALL", 80, 120, 30, GOLD, weight="bold", tracking=0.18)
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
    label = "Target frame \u00b7 a long one on its way to four rows at once, in the Library, rendered by the engine"
    c.text(label, hx + hw - c.measure(label, 22, "semibold"), hy + hh + 36, 22, DIM, weight="semibold")
    # the halls and their palettes, beside the hero
    sx = hx + hw + 50
    head("SIX HALLS, SIX HOURS", sx, hy + 10)
    row = (hh - 24) / len(LOOKS)
    for i, (_key, name, line, pal) in enumerate(LOOKS):
        y = hy + 26 + i * row
        c.text(name, sx, y + 28, 26, TEXT, weight="bold")
        for k, part in enumerate(wrap(c, line, W - 80 - sx, 18)[:1]):
            c.text(part, sx, y + 56 + k * 24, 18, FAINT)
        sw = (W - 80 - sx) / len(pal)
        for j, col in enumerate(pal):
            c.rect(sx + j * sw, y + 74, sw - 8, 26, col, radius=7)
    # the other five, and what a full row looks like
    ty = hy + hh + 90
    tw = (W - 160 - 30) / 2
    th = tw * 9 / 16
    cells = [(k, n, t) for k, n, t, _p in LOOKS[1:]] + [("clear", "Four rows let their light go", "A full row holds more than it can bear: it lights the whole hall, and is empty again")]
    for i, (key, name, line) in enumerate(cells):
        bx, by = hx + (i % 2) * (tw + 30), ty + (i // 2) * (th + 110)
        c.image(tex[key], bx, by, tw, th, radius=16)
        c.text(name, bx, by + th + 36, 24, TEXT, weight="bold")
        c.text(line, bx, by + th + 66, 19, FAINT)
    # the stones
    cy = ty + 3 * (th + 110) + 30
    head("SEVEN STONES, SEVEN CUTS: AQUAMARINE, TOPAZ, AMETHYST, PERIDOT, RUBY, SAPPHIRE AND FIRE OPAL. BELOW THEM, THE SETTINGS THAT WAIT FOR THEM", hx, cy)
    cw = W - 160
    ch = cw * 9 / 16 * 0.46
    c.image(tex["stones"], hx, cy + 24, cw, ch, src=(0.0, 0.27, 1.0, 0.73), radius=16)
    # any window: a tall one, a wide one
    gy = cy + 24 + ch + 70
    tall_h = 1000.0
    tall_w = tall_h * 1080 / 1920
    wide_w = cw - tall_w - 30
    wide_h = wide_w * 720 / 2560
    head("AN UPRIGHT SCREEN SEES ALL OF THE CLOCK", hx, gy)
    c.image(tex["tall"], hx, gy + 24, tall_w, tall_h, radius=16)
    wx = hx + tall_w + 30
    head("A WIDE ONE SEES MORE OF THE HALL: 32:9", wx, gy)
    c.image(tex["wide"], wx, gy + 24, wide_w, wide_h, radius=16)
    # materials, as crops, under the wide one
    my = gy + 24 + wide_h + 50
    mw = (wide_w - 3 * 24) / 4
    for i, (key, (px, py, pw), title, line) in enumerate(MATERIALS):
        bx = wx + i * (mw + 24)
        uv = (px, py, px + pw, min(py + pw * 0.62 * 16 / 9, 1.0))
        tall = mw * (uv[3] - uv[1]) / pw * 9 / 16
        c.image(tex[key], bx, my, mw, tall, src=uv, radius=14)
        c.text(title, bx, my + mw * 0.62 + 34, 23, TEXT, weight="bold")
        for k, part in enumerate(wrap(c, line, mw, 18)[:4]):
            c.text(part, bx, my + mw * 0.62 + 62 + k * 25, 18, FAINT)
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

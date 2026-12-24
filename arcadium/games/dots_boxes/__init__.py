"""Dots & Boxes: connect the dots, close boxes, and keep the turn while you score."""

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

P1 = theme.CYAN
P2 = theme.AMBER
DOT = (206, 212, 240)
_STEP = 0.5
_PERIOD = 10.0
_SCRIPT = None


def _script():
    """A scripted 3x3 game (CPU vs CPU with a fixed seed), built once on first use."""
    global _SCRIPT
    if _SCRIPT is None:
        import random

        from .rules import Board, cpu_move

        rng = random.Random(21)
        board = Board(3)
        turn = 1
        seq = []
        while not board.done:
            e = cpu_move(board, rng)
            done = board.play(e, turn)
            seq.append((e, turn, tuple(done)))
            if not done:
                turn = 3 - turn
        _SCRIPT = seq
    return _SCRIPT


def thumbnail(surf, t):
    from .rules import geo

    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (24, 20, 48), theme.BG), (0, 0))
    g = geo(3)
    side = min(w, h) * 0.76
    cell = side / 3
    ox, oy = (w - side) / 2, (h - side) / 2
    draw.glow(surf, (w / 2, h / 2), int(min(w, h) * 0.8), theme.VIOLET, 0.15)
    seq = _script()
    lt = t % _PERIOD
    shown = int(lt / _STEP)
    fade = 1.0 if lt < _PERIOD - 0.8 else max(0.0, (_PERIOD - lt) / 0.8)
    lw = max(1, int(min(w, h) / 26))
    dr = max(1.5, min(w, h) / 34)

    def pt(c, r):
        return ox + c * cell, oy + r * cell

    # faint guides
    for e in range(g.ne):
        (c1, r1), (c2, r2) = g.ends[e]
        draw.line(surf, (46, 52, 88), pt(c1, r1), pt(c2, r2), 1)
    for n_i, (e, who, boxes) in enumerate(seq[:shown + 1]):
        p = min(1.0, (lt - n_i * _STEP) / 0.18) if n_i == shown else 1.0
        if p <= 0:
            continue
        col = tuple(int(c * fade + 20 * (1 - fade)) for c in (P1 if who == 1 else P2))
        (c1, r1), (c2, r2) = g.ends[e]
        a, b = pt(c1, r1), pt(c2, r2)
        draw.line(surf, col, a, (a[0] + (b[0] - a[0]) * p, a[1] + (b[1] - a[1]) * p), lw)
        if p >= 1.0 or n_i < shown:
            for bx in boxes:
                br, bc = divmod(bx, 3)
                x, y = pt(bc, br)
                inset = cell * 0.14
                fill = theme.mix(theme.BG, P1 if who == 1 else P2, 0.35 * fade)
                draw.round_rect(surf, (x + inset, y + inset, cell - 2 * inset, cell - 2 * inset), fill, 4)
    for c in range(4):
        for r in range(4):
            x, y = pt(c, r)
            draw.circle(surf, DOT, (x, y), dr)
    # the cursor pip on the next line
    if shown + 1 < len(seq) and fade > 0.99:
        e = seq[shown + 1][0]
        (c1, r1), (c2, r2) = g.ends[e]
        a, b = pt(c1, r1), pt(c2, r2)
        draw.glow(surf, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), int(cell * 0.45), theme.WHITE, 0.25)


INFO = GameInfo(
    id="dots_boxes",
    title="Dots & Boxes",
    tagline="Close boxes, keep the turn, outscore your rival.",
    description="Take turns drawing a line between two neighbouring dots. Close the fourth side of a box to claim it "
                "and move again, but never draw a box's third side. Run your rival out of safe lines so they must "
                "open a chain, and learn to decline the last two boxes to keep control. The Easy CPU just grabs boxes; "
                "the Smart CPU fights for chain parity and solves the endgame. Play on 4x4 or 6x6, or share the screen.",
    category="classic",
    entry="game:DotsBoxes",
    controls=[("Click / Tap", "Draw the nearest line"), ("Arrows / WASD", "Move between lines"),
              ("Tab", "Next free line"), ("Space / Enter", "Draw the line"), ("Esc / P", "Pause")],
    color=theme.VIOLET,
    thumbnail=thumbnail,
    modes=["Small vs Easy CPU", "Small vs Smart CPU", "Large vs Easy CPU", "Large vs Smart CPU", "2 Players"],
    old_modes={"Small vs CPU": "Small vs Easy CPU", "Large vs CPU": "Large vs Easy CPU"},
    score_label="Boxes",
    music="dots_boxes",
    order=20,
    replaces="Dots & Boxes",
    year_style="Pen-and-paper classic",
    achievements=[
        Achievement("first_box", "First claim", "Close your first box against the CPU."),
        Achievement("beat_cpu", "Out-penned", "Beat the CPU on either grid size."),
        Achievement("long_run", "Chain gang", "Claim 5 boxes in one turn against the CPU."),
        Achievement("big_board", "Wide open", "Beat the CPU on the large 6x6 grid."),
        Achievement("landslide", "Landslide", "Beat the CPU by 8 or more boxes."),
    ],
)

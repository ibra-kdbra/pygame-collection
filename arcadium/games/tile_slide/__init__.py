"""Tile Slide: restore a procedurally painted picture by sliding tiles into the gap."""

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

# One loop of the blank walking around a 2x2 block. After three laps the picture is whole again.
_PATH = [(2, 2), (1, 2), (1, 1), (2, 1)]
_STEP = 0.5
_LAPS = 3
_HOLD = 1.6


def _picture(w, h):
    """Tiny sunset used as the thumbnail artwork (cached per size)."""
    def make():
        s = pygame.Surface((w, h))
        hor = int(h * 0.62)
        for y in range(hor):
            t = y / max(1, hor - 1)
            pygame.draw.line(s, (int(30 + 225 * t ** 1.4), int(20 + 150 * t ** 1.8), int(70 + 40 * t)), (0, y), (w, y))
        for y in range(hor, h):
            t = (y - hor) / max(1, h - hor)
            pygame.draw.line(s, (int(230 - 190 * t), int(120 - 90 * t), int(110 - 30 * t)), (0, y), (w, y))
        sx, sy = w * 0.58, hor
        draw.glow(s, (sx, sy), int(h * 0.5), (255, 140, 70), 0.8)
        pygame.draw.circle(s, (255, 236, 176), (sx, sy - h * 0.02), h * 0.1)
        pygame.draw.polygon(s, (74, 40, 110), [(0, hor), (w * 0.18, h * 0.38), (w * 0.34, hor - h * 0.1), (w * 0.5, hor)])
        pygame.draw.polygon(s, (52, 30, 90), [(w * 0.5, hor), (w * 0.74, h * 0.34), (w, hor - h * 0.06), (w, hor)])
        for k in range(5):
            pygame.draw.line(s, (255, 214, 150), (sx - w * (0.12 - k * 0.02), hor + h * (0.08 + k * 0.07)),
                             (sx + w * (0.12 - k * 0.02), hor + h * (0.08 + k * 0.07)), 2)
        pygame.draw.polygon(s, (18, 12, 40), [(0, h), (0, h * 0.86), (w * 0.14, h * 0.9), (w * 0.3, h)])
        pygame.draw.polygon(s, (18, 12, 40), [(w, h), (w, h * 0.84), (w * 0.84, h * 0.9), (w * 0.7, h)])
        return s
    return draw.cached(("ts_thumb", w, h), make)


def _state(step):
    """Tile order and blank cell after ``step`` moves of the looping walk."""
    grid = list(range(9))
    blank = 8
    for k in range(step):
        nx, ny = _PATH[(k + 1) % 4]
        target = ny * 3 + nx
        grid[blank], grid[target] = grid[target], grid[blank]
        blank = target
    return grid, blank


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (14, 40, 58), theme.BG), (0, 0))
    side = min(w * 0.7, h * 0.86)
    gap = max(1, int(side * 0.018))
    cell = int((side - gap * 2) / 3)
    side = cell * 3 + gap * 2
    x0, y0 = (w - side) // 2, (h - side) // 2
    pic = _picture(side, side)
    run = len(_PATH) * _LAPS * _STEP
    t = t % (run + _HOLD)
    solved = t >= run
    step_f = min(t, run - 1e-6) / _STEP
    step = int(step_f)
    frac = step_f - step
    grid, blank = _state(step)
    if solved:
        grid, blank = list(range(9)), 8
    nxt = _PATH[(step + 1) % 4]
    nxt_cell = nxt[1] * 3 + nxt[0]
    e = frac * frac * (3 - 2 * frac)
    pygame.draw.rect(surf, (8, 14, 28), (x0 - 4, y0 - 4, side + 8, side + 8), border_radius=max(3, cell // 6))
    for pos, tid in enumerate(grid):
        if tid == 8 and not solved:
            continue
        cx, cy = pos % 3, pos // 3
        px, py = cx * (cell + gap), cy * (cell + gap)
        if not solved and pos == nxt_cell:
            bx, by = blank % 3, blank // 3
            px += (bx - cx) * (cell + gap) * e
            py += (by - cy) * (cell + gap) * e
        src = pygame.Rect((tid % 3) * (cell + gap), (tid // 3) * (cell + gap), cell, cell)
        surf.blit(pic, (x0 + px, y0 + py), src)
        if cell > 20:
            pygame.draw.rect(surf, (255, 255, 255), (x0 + px, y0 + py, cell, cell), 1, border_radius=2)
    if solved:
        k = min(1.0, (t - run) / 0.4)
        draw.glow(surf, (w / 2, h / 2), int(side * 0.9), theme.AMBER, 0.5 * k)
        surf.blit(pic, (x0, y0))
        sweep = ((t - run) / (_HOLD * 0.8)) % 1.5
        sx = x0 + (sweep - 0.25) * side * 1.3
        prev = surf.get_clip()
        surf.set_clip((x0, y0, side, side))
        for i in range(5):
            pygame.draw.line(surf, (255, 255, 255), (sx + i * 2 + side * 0.1, y0), (sx + i * 2 - side * 0.1, y0 + side), 1)
        surf.set_clip(prev)


INFO = GameInfo(
    id="tile_slide",
    title="Tile Slide",
    tagline="Slide the tiles to restore the picture.",
    description="A hand-painted picture is shuffled into a sliding puzzle. Click any tile in the gap's row or column "
                "to push the whole line, or use the arrow keys. Peek at the finished artwork when you are lost, "
                "switch on tile numbers if you like, and beat the par moves and par time for a high score.",
    category="puzzle",
    daily='4x4',
    entry="game:TileSlide",
    controls=[("Click / Tap", "Slide a tile (and its line)"), ("Arrows / WASD", "Move a tile into the gap"),
              ("H / Space (hold)", "Peek at the picture"), ("N", "Toggle tile numbers"), ("T", "Change picture"),
              ("Esc / P", "Pause")],
    color=theme.TEAL,
    thumbnail=thumbnail,
    modes=["3x3", "4x4", "5x5"],
    music="tile_slide",
    order=20,
    replaces="Picture Sliding Puzzle",
    year_style="Sliding puzzle",
    achievements=[
        Achievement("restored", "Back together", "Restore any picture."),
        Achievement("quick_3x3", "Nimble fingers", "Solve a 3x3 puzzle in under 30 seconds."),
        Achievement("par_moves", "Efficient shuffler", "Solve a 4x4 or 5x5 puzzle within par moves."),
        Achievement("no_peek", "Trust your eyes", "Solve a 4x4 or 5x5 puzzle without peeking."),
        Achievement("big_picture", "Big picture", "Solve a 5x5 puzzle."),
    ],
)

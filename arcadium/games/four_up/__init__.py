"""Four Up: drop discs, line up four, win the best of five."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo
from . import art
from . import logic as L

# a scripted match that ends in a diagonal four for the first player (found with the CPU search)
_SCRIPT = [3, 3, 2, 4, 3, 1, 3, 3, 1, 6, 0, 3, 4, 4, 5, 4, 2, 2, 2]
_STEP = 0.3
_START = 0.3
_HOLD = 2.4
_RELEASE = 0.9
_info = None


def _prepare():
    """Replay the script once: the owner of every disc, its row, and the winning four."""
    global _info
    if _info is None:
        b = L.Board(0)
        discs = []
        for c in _SCRIPT:
            p = b.to_move
            r = b.play(c)
            discs.append((p, c, r))
        lines = b.winning_lines()
        _info = (discs, lines[0] if lines else [])
    return _info


def _disc_y(tau, y0, ty, g, vmin):
    """Fall with a couple of damped bounces."""
    if tau <= 0:
        return y0
    tf = math.sqrt(2 * (ty - y0) / g)
    if tau < tf:
        return y0 + 0.5 * g * tau * tau
    tau -= tf
    v = g * tf * 0.3
    while v > vmin:
        dur = 2 * v / g
        if tau < dur:
            return ty - (v * tau - 0.5 * g * tau * tau)
        tau -= dur
        v *= 0.3
    return ty


def thumbnail(surf, t):
    discs, win = _prepare()
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (22, 34, 82), theme.BG), (0, 0))
    cell = max(4, int(min(h * 0.9 / 7.4, w * 0.62 / L.W)))
    radius = max(2, int(cell * 0.41))
    pad = max(2, int(cell * 0.18))
    zone = int(cell * 0.9)
    bw, bh = L.W * cell + pad * 2, L.H * cell + pad * 2
    px = (w - bw) // 2
    py = (h - (bh + zone)) // 2 + zone
    plate = draw.cached(("fu_thumb_plate", cell, pad, radius), lambda: art.build_plate(L.W, L.H, cell, radius, pad))
    scale = cell / 76.0
    g = 5200.0 * scale
    vmin = 140.0 * scale

    total = _START + len(discs) * _STEP + 1.2 + _HOLD + _RELEASE
    t %= total
    t_end = _START + len(discs) * _STEP
    t_hold = t_end + 1.2 + _HOLD
    # whose turn it is, for the tokens at the sides
    n_dropped = min(len(discs), max(0, int((t - _START) / _STEP) + 1)) if t >= _START else 0
    turn = n_dropped % 2

    if w / h > 1.7:
        for side, p in ((0, 0), (1, 1)):
            tx = px // 2 if side == 0 else w - px // 2
            tr = max(4, min(int(cell * 1.0), px // 2 - 4))
            active = (turn == p) and t < t_end
            if active:
                draw.glow(surf, (tx, h // 2), tr * 2, art.COLORS[p], 0.5)
            spr = art.disc_sprite(p, tr)
            surf.blit(spr, spr.get_rect(center=(tx, h // 2)))

    def cx(c):
        return px + pad + (c + 0.5) * cell

    def cy(r):
        return py + pad + (L.H - r - 0.5) * cell

    pygame.draw.rect(surf, (9, 12, 30), (px + 2, py + 2, bw - 4, bh - 4), border_radius=max(2, int(cell * 0.3)))
    for i, (p, c, r) in enumerate(discs):
        t0 = _START + i * _STEP
        if t < t0:
            break
        y0 = py - zone * 0.7
        ty = cy(r)
        y = _disc_y(t - t0, y0, ty, g, vmin)
        if t > t_hold:                                      # the board is released: every disc drops out
            rel = (t - t_hold) - 0.04 * c - 0.01 * i
            if rel > 0:
                y = ty + 0.5 * g * rel * rel
        if y > h + radius * 2:
            continue
        spr = art.disc_sprite(p, radius)
        surf.blit(spr, spr.get_rect(center=(round(cx(c)), round(y))))
    surf.blit(plate, (px, py))

    if t_end + 0.7 < t < t_hold:
        k = min(1.0, (t - t_end - 0.7) / 0.5)
        pulse = 0.5 + 0.5 * math.sin(t * 8)
        col = art.COLORS[discs[-1][0]]
        for c, r in win:
            if cell >= 12:
                draw.glow(surf, (cx(c), cy(r)), int(cell * 0.95), col, 0.35 + 0.25 * k * pulse)
            draw.circle(surf, theme.WHITE, (cx(c), cy(r)), radius + max(1, cell * 0.06), max(1, int(cell * 0.07)))
        a, e = win[0], win[-1]
        tip = (cx(a[0]) + (cx(e[0]) - cx(a[0])) * k, cy(a[1]) + (cy(e[1]) - cy(a[1])) * k)
        draw.line(surf, theme.WHITE, (cx(a[0]), cy(a[1])), tip, max(2, int(cell * 0.09)))


INFO = GameInfo(
    id="four_up",
    title="Four Up",
    tagline="Drop discs, line up four, win the match.",
    description="Take turns dropping discs into a seven-column grid. The first to line up four in a row, column "
                "or diagonal wins the round, and the first to take three rounds wins the match. The oxblood red discs "
                "carry a cross and the pale green ones a ring, so you never have to rely on colour. Play a friend on the "
                "same screen, or face the CPU: the standard CPU makes human mistakes, more of them "
                "when it leads, while the hard CPU looks seven discs ahead and punishes every slip.",
    category="classic",
    entry="game:FourUp",
    controls=[("Mouse / Touch", "Hover or press a column, release to drop"), ("Left / Right", "Choose a column"),
              ("Enter / Space", "Drop the disc"), ("1 - 7", "Drop straight into a column"),
              ("Esc / P", "Pause")],
    color=theme.BLUE,
    thumbnail=thumbnail,
    modes=["Vs CPU", "Vs CPU Hard", "2 Players"],
    score_label="Rounds won",
    higher_is_better=True,
    music=None,                               # the workshop is heard instead (sound.py)
    order=45,
    replaces=None,
    year_style="Drop-four classic",
    achievements=[
        Achievement("first_round", "Four in a line", "Win a round against the CPU."),
        Achievement("beat_cpu", "Match winner", "Win a match against the CPU."),
        Achievement("quick_four", "Quick four", "Win a round with 6 discs or fewer against the CPU."),
        Achievement("sweep", "Clean sweep", "Win a match 3-0 against the CPU."),
        Achievement("hard_match", "Outthought it", "Win a match in Vs CPU Hard."),
    ],
)

"""Procedural playing cards: crisp suits, ranks, a face-card crest and an original card back."""

from __future__ import annotations

import math

import pygame

from ...gfx import draw, theme
from ...gfx.text import vtext
from .rules import RANKS, rank, suit

CARD_W, CARD_H = 100, 140
RED = (214, 52, 72)
BLACK = (34, 38, 62)
PAPER = (247, 245, 238)
PAPER_SHADE = (226, 222, 212)
BACK_A = (68, 56, 168)
BACK_B = (42, 34, 112)

# pip positions on a card, in unit coordinates inside the pip area
PIPS = {
    0: [(.5, .5)],
    1: [(.5, .1), (.5, .9)],
    2: [(.5, .1), (.5, .5), (.5, .9)],
    3: [(.15, .1), (.85, .1), (.15, .9), (.85, .9)],
    4: [(.15, .1), (.85, .1), (.5, .5), (.15, .9), (.85, .9)],
    5: [(.15, .1), (.85, .1), (.15, .5), (.85, .5), (.15, .9), (.85, .9)],
    6: [(.15, .1), (.85, .1), (.15, .5), (.85, .5), (.15, .9), (.85, .9), (.5, .3)],
    7: [(.15, .1), (.85, .1), (.15, .5), (.85, .5), (.15, .9), (.85, .9), (.5, .3), (.5, .7)],
    8: [(.15, .1), (.85, .1), (.15, .37), (.85, .37), (.15, .63), (.85, .63), (.15, .9), (.85, .9), (.5, .5)],
    9: [(.15, .1), (.85, .1), (.15, .37), (.85, .37), (.15, .63), (.85, .63), (.15, .9), (.85, .9), (.5, .24), (.5, .76)],
}


def suit_color(s):
    return RED if s in (1, 2) else BLACK


def suit_surface(s, size, color=None):
    """A crisp suit symbol drawn 4x larger and scaled down (cached)."""
    color = color or suit_color(s)
    size = max(4, int(size))

    def make():
        k = 4
        n = size * k
        img = pygame.Surface((n, n), pygame.SRCALPHA)
        c = (*color, 255)
        if s == 1:       # heart
            r = n * 0.255
            pygame.draw.circle(img, c, (n * 0.3, n * 0.34), r)
            pygame.draw.circle(img, c, (n * 0.7, n * 0.34), r)
            pygame.draw.polygon(img, c, [(n * 0.07, n * 0.44), (n * 0.93, n * 0.44), (n * 0.5, n * 0.93)])
        elif s == 2:     # diamond
            pygame.draw.polygon(img, c, [(n * 0.5, n * 0.04), (n * 0.88, n * 0.5), (n * 0.5, n * 0.96), (n * 0.12, n * 0.5)])
        elif s == 0:     # spade
            r = n * 0.25
            pygame.draw.circle(img, c, (n * 0.29, n * 0.6), r)
            pygame.draw.circle(img, c, (n * 0.71, n * 0.6), r)
            pygame.draw.polygon(img, c, [(n * 0.06, n * 0.54), (n * 0.94, n * 0.54), (n * 0.5, n * 0.04)])
            pygame.draw.polygon(img, c, [(n * 0.5, n * 0.5), (n * 0.62, n * 0.96), (n * 0.38, n * 0.96)])
        else:            # club
            r = n * 0.215
            pygame.draw.circle(img, c, (n * 0.5, n * 0.25), r)
            pygame.draw.circle(img, c, (n * 0.25, n * 0.58), r)
            pygame.draw.circle(img, c, (n * 0.75, n * 0.58), r)
            pygame.draw.polygon(img, c, [(n * 0.5, n * 0.45), (n * 0.62, n * 0.96), (n * 0.38, n * 0.96)])
            pygame.draw.circle(img, c, (n * 0.5, n * 0.5), n * 0.14)
        return pygame.transform.smoothscale(img, (size, size))

    return draw.cached(("pt_suit", s, size, tuple(color)), make)


def _solid(img):
    """Make the interior fully opaque; the smoothed rounded rect leaves alpha at 253, which lets the table ghost through."""
    w, h = img.get_size()
    img.fill((0, 0, 0, 255), (4, 4, w - 8, h - 8), special_flags=pygame.BLEND_RGBA_MAX)
    return img


def _flip(img):
    return pygame.transform.rotate(img, 180)


def card_face(card, w=CARD_W, h=CARD_H):
    """The face of ``card`` at ``w`` x ``h`` pixels, cached."""
    def make():
        s = suit(card)
        r = rank(card)
        col = suit_color(s)
        img = pygame.Surface((w, h), pygame.SRCALPHA)
        img.blit(draw.round_rect_surface((w, h), 9, PAPER, 2, (176, 172, 190)), (0, 0))
        _solid(img)
        # corner index: rank over suit, mirrored bottom right
        label = "10" if r == 9 else RANKS[r]
        rk = vtext(label, h * 0.125, col, 1.15, 0.6)
        rk = rk.subsurface(rk.get_bounding_rect()).copy()      # crop the font's empty margin
        sm = suit_surface(s, h * 0.115)
        cw = max(rk.get_width(), sm.get_width())
        corner = pygame.Surface((cw, rk.get_height() + sm.get_height() + 3), pygame.SRCALPHA)
        corner.blit(rk, ((cw - rk.get_width()) // 2, 0))
        corner.blit(sm, ((cw - sm.get_width()) // 2, rk.get_height() + 3))
        cx0 = w * 0.07 + (w * 0.12 - cw) / 2
        img.blit(corner, (cx0, h * 0.045))
        img.blit(_flip(corner), (w - corner.get_width() - cx0, h - corner.get_height() - h * 0.045))
        area = pygame.Rect(w * 0.27, h * 0.15, w * 0.46, h * 0.7)
        if r == 0:
            img.blit(suit_surface(s, h * 0.42), suit_surface(s, h * 0.42).get_rect(center=area.center))
        elif r >= 10:
            _crest(img, area, s, r, col)
        else:
            ps = suit_surface(s, h * (0.17 if r < 8 else 0.145))
            pf = _flip(ps)
            for px, py in PIPS[r]:
                x = area.x + px * area.w
                y = area.y + py * area.h
                src = pf if py > 0.5 else ps
                img.blit(src, src.get_rect(center=(x, y)))
        return img

    return draw.cached(("pt_face", card, w, h), make)


def _crest(img, area, s, r, col):
    """Court cards get a framed crest: a tinted panel with a big letter and the suit above and below."""
    w, h = img.get_size()
    panel = pygame.Rect(0, 0, w * 0.58, h * 0.72)
    panel.center = (w / 2, h / 2)
    draw.round_rect(img, panel, theme.mix(PAPER, col, 0.1), 8, 2, theme.mix(PAPER, col, 0.6))
    inner = panel.inflate(-10, -10)
    pygame.draw.rect(img, theme.mix(PAPER, col, 0.3), inner, 1, border_radius=5)
    letter = "JQK"[r - 10]
    t = vtext(letter, h * 0.26, col, 1.3, 0.5)
    t = t.subsurface(t.get_bounding_rect()).copy()
    img.blit(t, t.get_rect(center=(w / 2, h / 2)))
    ss = suit_surface(s, h * 0.14)
    img.blit(ss, ss.get_rect(center=(w / 2, inner.top + h * 0.1)))
    img.blit(_flip(ss), ss.get_rect(center=(w / 2, inner.bottom - h * 0.1)))


def card_back(w=CARD_W, h=CARD_H):
    """An original back: violet lattice with a starburst medallion."""
    def make():
        img = pygame.Surface((w, h), pygame.SRCALPHA)
        img.blit(draw.round_rect_surface((w, h), 9, PAPER, 2, (176, 172, 190)), (0, 0))
        _solid(img)
        inner = pygame.Rect(6, 6, w - 12, h - 12)
        body = pygame.Surface(inner.size, pygame.SRCALPHA)
        body.blit(draw.round_rect_surface(inner.size, 6, BACK_B), (0, 0))
        step = 14
        lat = pygame.Surface(inner.size, pygame.SRCALPHA)
        for k in range(-inner.h // step, inner.w // step + inner.h // step + 2):
            x = k * step
            pygame.draw.line(lat, (*BACK_A, 255), (x, 0), (x + inner.h, inner.h), 2)
            pygame.draw.line(lat, (*BACK_A, 255), (x + inner.h, 0), (x, inner.h), 2)
        mask = draw.round_rect_surface(inner.size, 6, (255, 255, 255, 255))
        lat.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        body.blit(lat, (0, 0))
        cx, cy = inner.w / 2, inner.h / 2
        pts = draw.star_points((cx, cy), inner.w * 0.34, inner.w * 0.17, 8, -math.pi / 8)
        pygame.draw.polygon(body, (250, 202, 90), pts)
        pygame.draw.circle(body, BACK_B, (cx, cy), inner.w * 0.14)
        pygame.draw.circle(body, (250, 202, 90), (cx, cy), inner.w * 0.075)
        pygame.draw.rect(body, (250, 202, 90), body.get_rect(), 2, border_radius=6)
        img.blit(body, inner.topleft)
        return img

    return draw.cached(("pt_back", w, h), make)


def slot(w=CARD_W, h=CARD_H, symbol=None, alpha=70):
    """Empty pile marker: a dashed-looking outline with an optional faint symbol."""
    def make():
        img = pygame.Surface((w, h), pygame.SRCALPHA)
        img.blit(draw.round_rect_surface((w, h), 9, (255, 255, 255, 14), 2, (255, 255, 255, alpha)), (0, 0))
        if symbol is not None:
            if isinstance(symbol, int):
                sm = suit_surface(symbol, h * 0.34, (255, 255, 255))
                sm = sm.copy()
                sm.set_alpha(60)
                img.blit(sm, sm.get_rect(center=(w / 2, h / 2)))
            elif symbol == "K":
                t = vtext("K", h * 0.2, (255, 255, 255, 70), 1.2, 0.5)
                img.blit(t, t.get_rect(center=(w / 2, h / 2)))
            elif symbol == "recycle":
                pygame.draw.arc(img, (255, 255, 255, 110), (w * 0.3, h * 0.36, w * 0.4, w * 0.4), 0.6, 5.7, 4)
                pygame.draw.polygon(img, (255, 255, 255, 110), [(w * 0.62, h * 0.31), (w * 0.74, h * 0.4), (w * 0.58, h * 0.44)])
        return img

    return draw.cached(("pt_slot", w, h, symbol, alpha), make)

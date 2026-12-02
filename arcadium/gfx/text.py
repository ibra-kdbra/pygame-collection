"""Typography.

Two faces are used across the app:

* **Display face** - an original geometric typeface defined right here as
  stroke paths (cap height 6 units). Corners are filleted automatically, so a
  glyph is just a list of polylines. It is rendered supersampled and cached,
  and is used for titles, buttons, labels and numbers.
* **Body face** - the platform UI font (falls back to the font that ships with
  pygame), used for paragraphs and small print.
"""

from __future__ import annotations

import math
from collections import OrderedDict
from functools import lru_cache

import pygame

from ..config import IS_WEB
from . import theme

# --------------------------------------------------------------------------- display face

S = 0  # marker: keep this corner sharp

GLYPHS: dict[str, tuple[float, list]] = {
    "A": (4, [[(0, 6), (0, 0), (4, 0), (4, 6)], [(0, 3.3), (4, 3.3)]]),
    "B": (4, [[(0, 3), (3.4, 3), (3.4, 0), (0, 0, S), (0, 6, S), (4, 6), (4, 3), (3.4, 3)]]),
    "C": (4, [[(4, 0), (0, 0), (0, 6), (4, 6)]]),
    "D": (4, [[(0, 0, S), (3, 0), (4, 1.2), (4, 4.8), (3, 6), (0, 6, S), (0, 0, S)]]),
    "E": (4, [[(4, 0), (0, 0, S), (0, 6, S), (4, 6)], [(0, 3), (3.2, 3)]]),
    "F": (4, [[(4, 0), (0, 0, S), (0, 6)], [(0, 3), (3.2, 3)]]),
    "G": (4, [[(4, 0), (0, 0), (0, 6), (4, 6), (4, 3), (2.2, 3)]]),
    "H": (4, [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]]),
    "I": (0, [[(0, 0), (0, 6)]]),
    "J": (4, [[(4, 0), (4, 6), (0, 6), (0, 4.2)]]),
    "K": (4, [[(0, 0), (0, 6)], [(4, 0), (0.3, 3.3)], [(1.8, 2.1), (4, 6)]]),
    "L": (3.8, [[(0, 0), (0, 6, S), (3.8, 6)]]),
    "M": (5, [[(0, 6), (0, 0), (5, 0), (5, 6)], [(2.5, 0), (2.5, 4.4)]]),
    "N": (4, [[(0, 6), (0, 0, S), (4, 6, S), (4, 0)]]),
    "O": (4.6, [[(0, 0), (4.6, 0), (4.6, 6), (0, 6), (0, 0)]]),
    "P": (4, [[(0, 6), (0, 0, S), (4, 0), (4, 3.4), (0, 3.4)]]),
    "Q": (4.6, [[(0, 0), (4.6, 0), (4.6, 6), (0, 6), (0, 0)], [(3.1, 4.5), (4.9, 6.4)]]),
    "R": (4, [[(0, 6), (0, 0, S), (4, 0), (4, 3.4), (0, 3.4)], [(2.3, 3.4), (4, 6)]]),
    # A diagonal spine keeps S clearly apart from 5 (flat bar, square corners).
    "S": (4, [[(4, 0.7), (3.3, 0), (0.7, 0), (0, 0.7), (0, 2.2), (4, 3.8), (4, 5.3), (3.3, 6), (0.7, 6), (0, 5.3)]]),
    "T": (4, [[(0, 0), (4, 0)], [(2, 0), (2, 6)]]),
    "U": (4, [[(0, 0), (0, 6), (4, 6), (4, 0)]]),
    "V": (4, [[(0, 0), (2, 6, S), (4, 0)]]),
    "W": (5, [[(0, 0), (0, 6), (5, 6), (5, 0)], [(2.5, 6), (2.5, 1.6)]]),
    "X": (4, [[(0, 0), (4, 6)], [(4, 0), (0, 6)]]),
    "Y": (4, [[(0, 0), (2, 3, S), (4, 0)], [(2, 3), (2, 6)]]),
    "Z": (4, [[(0, 0), (4, 0, S), (0, 6, S), (4, 6)]]),
    "0": (4, [[(0, 0), (4, 0), (4, 6), (0, 6), (0, 0)]]),  # narrower than O
    "1": (4, [[(0.7, 1.2), (2.5, 0, S), (2.5, 6)]]),  # full advance: digits are tabular
    "2": (4, [[(0, 0), (4, 0), (4, 3), (0, 3), (0, 6, S), (4, 6)]]),
    "3": (4, [[(0, 0), (4, 0), (4, 6), (0, 6)], [(1.2, 3), (4, 3)]]),
    "4": (4, [[(0, 0), (0, 3.8, S), (4, 3.8)], [(3, 1.6), (3, 6)]]),
    "5": (4, [[(4, 0), (0, 0, S), (0, 3, S), (4, 3), (4, 6), (0, 6)]]),
    "6": (4, [[(4, 0), (0, 0), (0, 6), (4, 6), (4, 3), (0, 3)]]),
    "7": (4, [[(0, 0), (4, 0, S), (1.6, 6)]]),
    "8": (4, [[(0, 0), (4, 0), (4, 6), (0, 6), (0, 0)], [(0, 3), (4, 3)]]),
    "9": (4, [[(4, 3), (0, 3), (0, 0), (4, 0), (4, 6), (0, 6)]]),
    " ": (2.0, []),
    ".": (0, [[(0, 6)]]),
    ",": (0.6, [[(0.6, 5.5), (0.6, 6), (0, 7)]]),
    ":": (0, [[(0, 1.8)], [(0, 6)]]),
    ";": (0.6, [[(0.6, 1.8)], [(0.6, 5.5), (0.6, 6), (0, 7)]]),
    "!": (0, [[(0, 0), (0, 4)], [(0, 6)]]),
    "?": (4, [[(0, 0), (4, 0), (4, 3), (2, 3), (2, 4.2)], [(2, 6)]]),
    "-": (3, [[(0, 3.2), (3, 3.2)]]),
    "+": (4, [[(0, 3), (4, 3)], [(2, 1), (2, 5)]]),
    "=": (3.6, [[(0, 2.2), (3.6, 2.2)], [(0, 4.2), (3.6, 4.2)]]),
    "/": (3, [[(0, 6.2), (3, -0.2)]]),
    "\\": (3, [[(0, -0.2), (3, 6.2)]]),
    "'": (0, [[(0, 0), (0, 1.7)]]),
    '"': (1.3, [[(0, 0), (0, 1.7)], [(1.3, 0), (1.3, 1.7)]]),
    "(": (1.6, [[(1.6, -0.4), (0, 0.8), (0, 5.2), (1.6, 6.4)]]),
    ")": (1.6, [[(0, -0.4), (1.6, 0.8), (1.6, 5.2), (0, 6.4)]]),
    "[": (1.4, [[(1.4, -0.4), (0, -0.4, S), (0, 6.4, S), (1.4, 6.4)]]),
    "]": (1.4, [[(0, -0.4), (1.4, -0.4, S), (1.4, 6.4, S), (0, 6.4)]]),
    "<": (3, [[(3, 0.8), (0, 3, S), (3, 5.2)]]),
    ">": (3, [[(0, 0.8), (3, 3, S), (0, 5.2)]]),
    "^": (3, [[(0, 2), (1.5, 0, S), (3, 2)]]),
    "_": (4, [[(0, 6.8), (4, 6.8)]]),
    "|": (0, [[(0, -0.5), (0, 6.5)]]),
    "%": (4, [[(0, 6.2), (4, -0.2)], [(0, 0), (1.3, 0), (1.3, 1.5), (0, 1.5), (0, 0)],
              [(2.7, 4.5), (4, 4.5), (4, 6), (2.7, 6), (2.7, 4.5)]]),
    "#": (4.4, [[(1.4, 0.4), (1.4, 5.6)], [(3, 0.4), (3, 5.6)], [(0, 2.1), (4.4, 2.1)], [(0, 3.9), (4.4, 3.9)]]),
    "*": (3, [[(1.5, 1.2), (1.5, 4.8)], [(0, 2.1), (3, 3.9)], [(0, 3.9), (3, 2.1)]]),
    "&": (4.4, [[(4.4, 6), (0.6, 1.6), (0.6, 0), (2.6, 0), (2.6, 1.6), (0, 4.1), (0, 6), (3, 6), (4.4, 4.2)]]),
    "$": (4, [[(4, 0.8), (0, 0.8), (0, 3), (4, 3), (4, 5.2), (0, 5.2)], [(2, -0.3), (2, 6.3)]]),
    "~": (4, [[(0, 3.6), (1, 2.6), (3, 3.6), (4, 2.6)]]),
    "x": (3, [[(0, 1.6), (3, 4.6)], [(3, 1.6), (0, 4.6)]]),  # multiplication sign
    "@": (5, [[(3.4, 4), (3.4, 2), (1.6, 2), (1.6, 4), (5, 4), (5, 0), (0, 0), (0, 6), (4.6, 6)]]),
}
GLYPHS["×"] = GLYPHS["x"]
GLYPHS["·"] = (0, [[(0, 3)]])
GLYPHS["—"] = (5, [[(0, 3.2), (5, 3.2)]])
GLYPHS["–"] = GLYPHS["-"]
GLYPHS["…"] = (3.4, [[(0, 6)], [(1.7, 6)], [(3.4, 6)]])

TOP, BOTTOM = -0.8, 7.4
FILLET = 1.05


def _fillet(points, closed: bool):
    pts = [(p[0], p[1], len(p) == 3) for p in points]
    if closed:
        pts = pts[:-1]
    n = len(pts)
    out = []
    for i in range(n):
        x, y, sharp = pts[i]
        interior = closed or 0 < i < n - 1
        if not interior or sharp:
            out.append((x, y))
            continue
        px, py, _ = pts[i - 1]
        nx, ny, _ = pts[(i + 1) % n]
        ax, ay = px - x, py - y
        bx, by = nx - x, ny - y
        la, lb = math.hypot(ax, ay), math.hypot(bx, by)
        if la < 1e-6 or lb < 1e-6:
            out.append((x, y))
            continue
        cos = (ax * bx + ay * by) / (la * lb)
        if cos < -0.985:  # almost straight
            out.append((x, y))
            continue
        d = min(FILLET, la / 2, lb / 2)
        p1 = (x + ax / la * d, y + ay / la * d)
        p2 = (x + bx / lb * d, y + by / lb * d)
        for k in range(7):
            t = k / 6
            u = 1 - t
            out.append((u * u * p1[0] + 2 * u * t * x + t * t * p2[0], u * u * p1[1] + 2 * u * t * y + t * t * p2[1]))
    if closed:
        out.append(out[0])
    return out


_PATHS: dict[str, tuple[float, list]] = {}


def _glyph(ch: str):
    g = _PATHS.get(ch)
    if g is None:
        width, strokes = GLYPHS.get(ch, GLYPHS.get(ch.upper(), GLYPHS[" "]))
        paths = []
        for stroke in strokes:
            closed = len(stroke) > 2 and stroke[0][:2] == stroke[-1][:2]
            paths.append(_fillet(stroke, closed) if len(stroke) > 2 else [(p[0], p[1]) for p in stroke])
        g = (width, paths)
        _PATHS[ch] = g
    return g


def _layout(text: str, weight: float, tracking: float):
    x = weight / 2
    items = []
    for ch in text:
        width, paths = _glyph(ch if ch in GLYPHS else ch.upper())
        items.append((x, paths))
        x += width + tracking
    total = x - tracking + weight / 2 if text else 0
    return total, items


def measure(text: str, size: float, weight: float = 0.9, tracking: float = 1.55) -> int:
    total, _ = _layout(text, weight, tracking)
    return int(math.ceil(total * size / 6)) + 2


@lru_cache(maxsize=1024)
def fit_vtext(text: str, size: float, max_width: int, min_size: float = 12, weight: float = 0.9,
              tracking: float = 1.55) -> tuple[str, float]:
    """Shrink (down to ``min_size``) then truncate with an ellipsis so text fits."""
    while size > min_size and measure(text, size, weight, tracking) > max_width:
        size -= 1
    if measure(text, size, weight, tracking) <= max_width:
        return text, size
    while text and measure(text + "…", size, weight, tracking) > max_width:
        text = text[:-1]
    return text.rstrip() + "…", size


_VCACHE: OrderedDict = OrderedDict()


def vtext(text: str, size: float, color=theme.TEXT, weight: float = 0.9, tracking: float = 1.55) -> pygame.Surface:
    """Render ``text`` in the display face. ``size`` is the cap height in pixels."""
    key = (text, round(size, 1), tuple(color), weight, tracking)
    surf = _VCACHE.get(key)
    if surf is not None:
        _VCACHE.move_to_end(key)
        return surf
    base_key = (text, round(size, 1), None, weight, tracking)
    base = _VCACHE.get(base_key)
    if base is None:
        base = _render_white(text, size, weight, tracking)
        _VCACHE[base_key] = base
    surf = base.copy()
    surf.fill((*color[:3], 255), special_flags=pygame.BLEND_RGBA_MULT)
    if len(color) == 4:
        surf.set_alpha(color[3])
    _VCACHE[key] = surf
    while len(_VCACHE) > 700:
        _VCACHE.popitem(last=False)
    return surf


def _render_white(text: str, size: float, weight: float, tracking: float) -> pygame.Surface:
    scale = size / 6
    ss = 4 if size < 18 else 3
    total, items = _layout(text, weight, tracking)
    w = max(1, int(math.ceil(total * scale)) + 2)
    h = max(1, int(math.ceil((BOTTOM - TOP) * scale)) + 2)
    big = pygame.Surface((w * ss, h * ss), pygame.SRCALPHA)
    k = scale * ss
    oy = -TOP * k + ss
    sw = max(1.0, weight * k)
    r = sw / 2
    white = (255, 255, 255, 255)
    for x0, paths in items:
        ox = x0 * k + ss
        for path in paths:
            pts = [(ox + px * k, oy + py * k) for px, py in path]
            if len(pts) == 1 or all(p == pts[0] for p in pts):
                pygame.draw.circle(big, white, pts[0], r * 1.15)
                continue
            for i in range(len(pts) - 1):
                (ax, ay), (bx, by) = pts[i], pts[i + 1]
                dx, dy = bx - ax, by - ay
                ln = math.hypot(dx, dy)
                if ln < 1e-6:
                    continue
                nx, ny = -dy / ln * r, dx / ln * r
                pygame.draw.polygon(big, white, [(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)])
            for p in pts:
                pygame.draw.circle(big, white, p, r)
    return pygame.transform.smoothscale(big, (w, h))


def vtext_glow(text: str, size: float, color, weight: float = 0.9, tracking: float = 1.55, blur: int | None = None):
    """Blurred halo to draw (additively) behind display text."""
    blur = blur or max(2, int(size * 0.28))
    key = ("glow", text, round(size, 1), tuple(color[:3]), weight, tracking, blur)
    surf = _VCACHE.get(key)
    if surf is None:
        src = vtext(text, size, color, weight, tracking)
        pad = blur * 2
        s = pygame.Surface((src.get_width() + pad * 2, src.get_height() + pad * 2), pygame.SRCALPHA)
        s.blit(src, (pad, pad))
        # Blur at half size with two box passes: same soft halo, a fraction of the cost.
        k = 2 if blur >= 6 else 1
        w, h = s.get_size()
        small = pygame.transform.smoothscale(s, (max(1, w // k), max(1, h // k))) if k > 1 else s
        r = max(1, round(blur / k * 0.7))
        small = pygame.transform.box_blur(pygame.transform.box_blur(small, r), r)
        s = pygame.transform.smoothscale(small, (w, h)) if k > 1 else small
        surf = pygame.Surface(s.get_size())
        surf.fill((0, 0, 0))
        surf.blit(s, (0, 0))
        _VCACHE[key] = surf
    return surf


def draw_vtext(surf, text, pos, size=24, color=theme.TEXT, anchor="topleft", weight=0.9, tracking=1.55,
               glow=None, glow_strength=1.0, shadow=False, alpha=None) -> pygame.Rect:
    img = vtext(str(text), size, color, weight, tracking)
    rect = img.get_rect(**{anchor: (round(pos[0]), round(pos[1]))})
    # the surface has a margin above the cap height for accents; align on caps
    cap_offset = int(-TOP * size / 6) + 1
    rect.y -= cap_offset if anchor.startswith("top") else 0
    if anchor in ("center", "midleft", "midright"):
        rect.y += int((rect.h / 2) - (cap_offset + size / 2))
    elif anchor.startswith("bottom"):
        rect.y += int(rect.h - cap_offset - size)
    if glow:
        g = vtext_glow(str(text), size, glow, weight, tracking)
        gx = rect.x - (g.get_width() - rect.w) // 2
        gy = rect.y - (g.get_height() - rect.h) // 2
        if glow_strength < 1:
            g = g.copy()
            g.fill((int(255 * glow_strength),) * 3, special_flags=pygame.BLEND_MULT)
        surf.blit(g, (gx, gy), special_flags=pygame.BLEND_ADD)
    if shadow:
        sh = vtext(str(text), size, (0, 0, 0, 120), weight, tracking)
        surf.blit(sh, (rect.x, rect.y + max(2, int(size * 0.08))))
    if alpha is not None and alpha < 255:
        img = img.copy()
        img.set_alpha(int(alpha))
    surf.blit(img, rect)
    return pygame.Rect(rect.x, rect.y + cap_offset, rect.w, int(size))


# --------------------------------------------------------------------------- body face

_FONT_FILES: dict[bool, str | None] = {}
_FONTS: dict[tuple, pygame.font.Font] = {}
_TCACHE: OrderedDict = OrderedDict()

_PREFERRED = ["segoeui", "helveticaneue", "sfprotext", "inter", "notosans", "opensans", "ubuntu",
              "dejavusans", "liberationsans", "arial"]


def _font_file(bold: bool) -> str | None:
    if bold in _FONT_FILES:
        return _FONT_FILES[bold]
    path = None
    if not IS_WEB:
        try:
            for name in _PREFERRED:
                path = pygame.font.match_font(name, bold=bold)
                if path:
                    break
        except Exception:
            path = None
    _FONT_FILES[bold] = path
    return path


def font(size: int, bold: bool = False) -> pygame.font.Font:
    key = (size, bold)
    f = _FONTS.get(key)
    if f is None:
        path = _font_file(bold)
        try:
            f = pygame.font.Font(path, size) if path else pygame.font.Font(None, int(size * 1.3))
        except Exception:
            f = pygame.font.Font(None, int(size * 1.3))
        if bold and not path:
            f.set_bold(False)
        _FONTS[key] = f
    return f


def text(txt: str, size: int = 18, color=theme.TEXT, bold: bool = False) -> pygame.Surface:
    key = (txt, size, tuple(color), bold)
    surf = _TCACHE.get(key)
    if surf is None:
        surf = font(size, bold).render(txt, True, color[:3])
        if len(color) == 4:
            surf.set_alpha(color[3])
        _TCACHE[key] = surf
        if len(_TCACHE) > 900:
            _TCACHE.popitem(last=False)
    else:
        _TCACHE.move_to_end(key)
    return surf


def text_width(txt: str, size: int = 18, bold: bool = False) -> int:
    return font(size, bold).size(txt)[0]


@lru_cache(maxsize=1024)
def ellipsize(txt: str, size: int, max_width: int, bold: bool = False) -> str:
    if text_width(txt, size, bold) <= max_width:
        return txt
    while txt and text_width(txt + "…", size, bold) > max_width:
        txt = txt[:-1]
    return txt.rstrip() + "…"


def draw_text(surf, txt, pos, size=18, color=theme.TEXT, anchor="topleft", bold=False, alpha=None,
              max_width=None, shadow=False) -> pygame.Rect:
    txt = str(txt)
    if max_width:
        txt = ellipsize(txt, size, max_width, bold)
    img = text(txt, size, color, bold)
    rect = img.get_rect(**{anchor: (round(pos[0]), round(pos[1]))})
    if shadow:
        surf.blit(text(txt, size, (0, 0, 0, 110), bold), (rect.x, rect.y + 2))
    if alpha is not None and alpha < 255:
        img = img.copy()
        img.set_alpha(int(alpha))
    surf.blit(img, rect)
    return rect


def wrap(txt: str, size: int, width: int, bold: bool = False) -> list[str]:
    return list(_wrap_cached(str(txt), size, width, bold))


@lru_cache(maxsize=512)
def _wrap_cached(txt: str, size: int, width: int, bold: bool) -> tuple[str, ...]:
    lines: list[str] = []
    f = font(size, bold)
    for para in str(txt).split("\n"):
        words = para.split(" ")
        line = ""
        for word in words:
            trial = f"{line} {word}".strip()
            if f.size(trial)[0] <= width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return tuple(lines)


def draw_paragraph(surf, txt, rect, size=17, color=theme.TEXT_DIM, line_height=1.4, align="left",
                   bold=False, max_lines=None) -> int:
    """Wrapped text inside ``rect``. Returns the height used."""
    rect = pygame.Rect(rect)
    lines = wrap(txt, size, rect.w, bold)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = ellipsize(lines[-1] + "…", size, rect.w, bold)
    lh = int(font(size, bold).get_linesize() * line_height / 1.15)
    y = rect.y
    for ln in lines:
        img = text(ln, size, color, bold)
        if align == "center":
            x = rect.centerx - img.get_width() // 2
        elif align == "right":
            x = rect.right - img.get_width()
        else:
            x = rect.x
        surf.blit(img, (x, y))
        y += lh
    return y - rect.y

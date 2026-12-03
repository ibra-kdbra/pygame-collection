"""Typography.

All text uses Arcadium Sans, the app's own typeface (:mod:`.typeface`), in
four weights. Two entry points:

* :func:`draw_vtext` - display text: titles, buttons, labels, numbers. ``size``
  is the cap height in pixels; all-caps strings get a little extra letter
  spacing automatically, as small caps labels need it.
* :func:`draw_text` / :func:`draw_paragraph` - running text, where ``size`` is
  the font size in pixels.
"""

from __future__ import annotations

import io
from collections import OrderedDict
from functools import lru_cache

import pygame

from . import theme, typeface

CAP = typeface.CAP / typeface.UPM          # cap height as a fraction of the em

# --------------------------------------------------------------------------- faces

_FONTS: dict[tuple, pygame.font.Font] = {}
_STREAMS: list = []                         # keep in-memory font files alive


def face(weight: str, px: int) -> pygame.font.Font:
    """Arcadium Sans at ``px`` pixels per em."""
    key = (weight, px)
    f = _FONTS.get(key)
    if f is None:
        path = typeface.font_path(weight)
        if path is not None:
            f = pygame.font.Font(str(path), px)
        else:
            stream = io.BytesIO(typeface.load(weight))
            _STREAMS.append(stream)
            f = pygame.font.Font(stream, px)
        _FONTS[key] = f
    return f


def weight_name(weight: float) -> str:
    """Map the numeric weights used across the app onto the four cuts."""
    if weight < 0.85:
        return "regular"
    if weight < 1.02:
        return "medium"
    if weight < 1.13:
        return "semibold"
    return "bold"


# --------------------------------------------------------------------------- display text

def _caps(text: str) -> bool:
    return any(c.isalpha() for c in text) and text == text.upper()


def _setup(text: str, size: float, weight: float, tracking: float):
    px = max(6, round(size / CAP))
    extra = (tracking - 1.55) * size / 6 * 0.75
    if _caps(text):
        extra += px * (0.085 if size < 13 else 0.06)
    return face(weight_name(weight), px), px, extra


def _advances(f: pygame.font.Font, px: int, text: str, extra: float) -> list[float]:
    """Pen position of every character (plus the end), with kerning and tracking."""
    metrics = f.metrics(text)
    pos, x = [], 0.0
    scale = px / typeface.UPM
    for i, ch in enumerate(text):
        pos.append(x)
        m = metrics[i]
        x += (m[4] if m else px * 0.5) + extra
        if i + 1 < len(text):
            x += typeface.KERN.get((ch, text[i + 1]), 0) * scale
    pos.append(x - extra if text else 0.0)
    return pos


def measure(text: str, size: float, weight: float = 0.9, tracking: float = 1.55) -> int:
    """Width in pixels of ``text`` drawn with :func:`draw_vtext`."""
    text = str(text)
    f, px, extra = _setup(text, size, weight, tracking)
    if abs(extra) < 0.25:
        return f.size(text)[0]
    return int(_advances(f, px, text, extra)[-1] + 0.999)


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


def _render_white(text: str, size: float, weight: float, tracking: float) -> pygame.Surface:
    f, px, extra = _setup(text, size, weight, tracking)
    white = (255, 255, 255)
    if abs(extra) < 0.25 or len(text) < 2:
        return f.render(text, True, white)
    pos = _advances(f, px, text, extra)
    surf = pygame.Surface((max(1, int(pos[-1] + 0.999) + 2), f.get_height()), pygame.SRCALPHA)
    for ch, x in zip(text, pos, strict=False):
        if ch != " ":
            surf.blit(f.render(ch, True, white), (round(x), 0), special_flags=pygame.BLEND_RGBA_MAX)
    return surf


def vtext(text: str, size: float, color=theme.TEXT, weight: float = 0.9, tracking: float = 1.55) -> pygame.Surface:
    """Render ``text`` as display text. ``size`` is the cap height in pixels."""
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
    while len(_VCACHE) > 900:
        _VCACHE.popitem(last=False)
    return surf


def cap_offset(size: float, weight: float = 0.9) -> int:
    """Distance from the top of a :func:`vtext` surface to the cap line."""
    px = max(6, round(size / CAP))
    f = face(weight_name(weight), px)
    return f.get_ascent() - round(px * CAP)


def draw_vtext(surf, text, pos, size=24, color=theme.TEXT, anchor="topleft", weight=0.9, tracking=1.55,
               glow=None, glow_strength=1.0, shadow=False, alpha=None) -> pygame.Rect:
    """Draw display text aligned on its cap height; returns the cap-height rect.

    ``glow`` and ``glow_strength`` are accepted for older call sites and ignored:
    text is drawn flat.
    """
    text = str(text)
    img = vtext(text, size, color, weight, tracking)
    rect = img.get_rect(**{anchor: (round(pos[0]), round(pos[1]))})
    top = cap_offset(size, weight)
    cap = round(size)
    if anchor.startswith("top"):
        rect.y -= top
    elif anchor in ("center", "midleft", "midright"):
        rect.y += rect.h // 2 - (top + cap // 2)
    elif anchor.startswith("bottom"):
        rect.y += rect.h - (top + cap)
    if shadow:
        sh = vtext(text, size, (0, 0, 0, 90), weight, tracking)
        surf.blit(sh, (rect.x, rect.y + max(1, round(size * 0.07))))
    if alpha is not None and alpha < 255:
        img = img.copy()
        img.set_alpha(int(alpha))
    surf.blit(img, rect)
    return pygame.Rect(rect.x, rect.y + top, rect.w, cap)


# --------------------------------------------------------------------------- running text

_TCACHE: OrderedDict = OrderedDict()


def font(size: int, bold: bool = False) -> pygame.font.Font:
    """Running-text font: ``size`` pixels per em, semibold when ``bold``."""
    return face("semibold" if bold else "regular", max(6, int(size)))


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

"""The shell's interface kit: design tokens, motion and drawing helpers on the engine canvas.

Everything is laid out in UI pixels (1080 tall, see ``engine.host``) and drawn
with signed-distance shapes, so edges stay crisp at any resolution. Motion uses
critically damped springs: quick, smooth and never overshooting.
"""

from __future__ import annotations

import math

from ..gfx import theme

TEXT = (246, 246, 250)
DIM = (178, 182, 198)
FAINT = (124, 128, 146)
INK = (14, 15, 20)                 # text on light buttons
GLASS = (22, 24, 33, 168)
GLASS_HI = (36, 38, 50, 210)
LINE = (255, 255, 255, 30)
ACCENT = theme.ACCENT
RADIUS = 22


def damp(current: float, target: float, speed: float, dt: float) -> float:
    """Move towards ``target`` by a frame-rate independent fraction."""
    return target + (current - target) * math.exp(-speed * dt)


class Spring:
    """A value that follows its target with a critically damped spring."""

    __slots__ = ("value", "target", "velocity", "stiffness")

    def __init__(self, value: float = 0.0, stiffness: float = 220.0):
        self.value = self.target = float(value)
        self.velocity = 0.0
        self.stiffness = stiffness

    def snap(self, value: float) -> None:
        self.value = self.target = float(value)
        self.velocity = 0.0

    def update(self, dt: float) -> float:
        k = self.stiffness
        c = 2.0 * math.sqrt(k)
        steps = max(1, int(dt / (1 / 240)) + 1)
        h = dt / steps
        for _ in range(steps):
            a = k * (self.target - self.value) - c * self.velocity
            self.velocity += a * h
            self.value += self.velocity * h
        return self.value


def mix(a, b, t: float) -> tuple:
    return tuple(x + (y - x) * t for x, y in zip(a, b, strict=False))


def alpha(color, a: float) -> tuple:
    base = color[3] if len(color) > 3 else 255
    return (color[0], color[1], color[2], max(0, min(255, int(base * a))))


# ---------------------------------------------------------------------------- icons
class Icons:
    """Arcadium's line icons rendered once at high resolution into an atlas, drawn in any colour."""

    NAMES = ("back", "bolt", "bomb", "brush", "bulb", "check", "close", "copy", "cube", "dice", "eraser", "eye", "fill",
             "flag", "flame", "forward", "fullscreen", "gamepad", "grid", "heart", "heart_outline", "help", "home",
             "info", "joystick", "keyboard", "list", "lock", "minus", "mouse", "move", "music", "mute", "paste",
             "pause", "play", "plus", "power", "puzzle", "redo", "restart", "search", "settings", "shuffle", "sparkle",
             "star", "sword", "timer", "touch", "trash", "trophy", "undo", "user", "volume", "zoom_in")
    SIZE = 96

    def __init__(self, ctx):
        from ..engine.atlas import Atlas
        from ..gfx import icons

        self.atlas = Atlas(ctx)
        for name in self.NAMES:
            surf = icons.icon(name, self.SIZE, (255, 255, 255), weight=2.2)
            self.atlas.add(name, surf)
        self.atlas.build()

    def draw(self, canvas, name: str, cx: float, cy: float, size: float, color=TEXT) -> None:
        if name not in self.atlas:
            return
        r = self.atlas[name]
        canvas.sprite(self.atlas, name, cx, cy, scale=size / max(r.w, r.h), color=color)

    def release(self) -> None:
        self.atlas.release()


# ---------------------------------------------------------------------------- pieces
def glass(c, x, y, w, h, radius=RADIUS, fill=GLASS, border=LINE, shadow=0.6) -> None:
    """A translucent panel with a hairline edge and a soft shadow."""
    if shadow > 0:
        c.shadow(x, y, w, h, radius=radius, blur=34, color=(0, 0, 0, int(110 * shadow)), offset=(0, 14))
    c.rect(x, y, w, h, fill, radius=radius, border=1.2, border_color=border)


def focus_ring(c, x, y, w, h, radius, k: float, color=TEXT) -> None:
    """The focus outline: grows out from the edge as ``k`` goes 0 to 1."""
    if k <= 0.01:
        return
    pad = 3 + 4 * k
    c.rect(x - pad, y - pad, w + pad * 2, h + pad * 2, (0, 0, 0, 0), radius=radius + pad, border=3.0,
           border_color=alpha(color, k))


def chip(c, x, y, text, color, size=19, dot=True, fill=(255, 255, 255, 22)) -> float:
    """A small rounded label; returns its width."""
    tw = c.measure(text, size, "semibold")
    h = size + 18
    w = tw + 32 + (16 if dot else 0)
    c.rect(x, y, w, h, fill, radius=h / 2)
    tx = x + 16
    if dot:
        c.circle(tx + 5, y + h / 2, 5, color)
        tx += 18
    c.text(text, tx, y + h / 2, size, TEXT, weight="semibold", anchor="middle")
    return w


def pill(c, icons, x, y, w, h, label, *, icon=None, primary=False, focus=0.0, hover=0.0, size=26,
         color=None) -> None:
    """A rounded button. Primary buttons are solid white with dark text and glow when focused."""
    lift = 0.04 * max(focus, hover)
    cx, cy = x + w / 2, y + h / 2
    w2, h2 = w * (1 + lift), h * (1 + lift)
    x, y = cx - w2 / 2, cy - h2 / 2
    if primary:
        fill = color or TEXT
        c.shadow(x, y, w2, h2, radius=h2 / 2, blur=28 + 20 * focus, color=alpha(fill, 0.18 + 0.3 * focus),
                 offset=(0, 10))
        c.gradient(x, y, w2, h2, mix(fill, (255, 255, 255), 0.25), fill, radius=h2 / 2)
        ink = INK
    else:
        c.rect(x, y, w2, h2, (255, 255, 255, int(26 + 30 * max(focus, hover))), radius=h2 / 2, border=1.2,
               border_color=(255, 255, 255, int(40 + 140 * focus)))
        ink = TEXT
    tw = c.measure(label, size, "bold") if label else 0
    iw = size * 1.05 if icon else 0
    gap = size * 0.45 if (icon and label) else 0
    sx = cx - (tw + iw + gap) / 2
    if icon:
        icons.draw(c, icon, sx + iw / 2, cy, iw, ink)
    if label:
        c.text(label, sx + iw + gap, cy, size, ink, weight="bold", anchor="middle")
    if focus > 0.01 and not primary:
        focus_ring(c, x, y, w2, h2, h2 / 2, focus)


def broken_heart(c, icons, x, y, size, k: float, color, still: bool = False) -> None:
    """A life lost, ``k`` going 0 to 1: the heart flares white, then falls away in two halves (or just fades)."""
    k = max(0.0, min(1.0, k))
    ink = (*mix((255, 255, 255), color, min(1.0, k / 0.25)), int(255 * (1 - k) ** 1.2))
    if still:
        icons.draw(c, "heart", x, y, size, ink)
        return
    part, drop = 3 + 16 * k, 46 * k * k - 10 * k
    for way in (-1, 1):
        cx = x + way * part
        with c.clip(cx - size if way < 0 else cx, y + drop - size, size, size * 2):
            icons.draw(c, "heart", cx, y + drop, size, ink)
    c.glow(x, y, 50, (*color[:3], int(150 * max(0.0, 1 - k * 2.5))))


def chevron(c, cx, cy, size, direction: int, color=TEXT, width=3.2) -> None:
    """A small arrowhead pointing left (-1) or right (+1)."""
    d = size * 0.3 * direction
    c.line(cx - d, cy - size * 0.5, cx + d, cy, width, color)
    c.line(cx + d, cy, cx - d, cy + size * 0.5, width, color)


def round_button(c, icons, cx, cy, r, icon, *, active=False, focus=0.0, hover=0.0, color=TEXT) -> None:
    k = max(focus, hover)
    c.circle(cx, cy, r * (1 + 0.05 * k), (255, 255, 255, int(24 + 34 * k)), border=1.2,
             border_color=(255, 255, 255, int(40 + 140 * focus)))
    icons.draw(c, icon, cx, cy, r * 0.95, color if active else TEXT)
    if focus > 0.01:
        focus_ring(c, cx - r, cy - r, r * 2, r * 2, r, focus)


def keycap(c, x, y, key: str, label: str, size=18, ink=(255, 255, 255), words=DIM) -> float:
    """A key hint (``[Enter] Play``), light on dark unless ``ink`` and ``words`` say otherwise; returns its width."""
    kw = max(c.measure(key, size - 2, "semibold") + 18, size + 12)
    h = size + 14
    c.rect(x, y, kw, h, (*ink[:3], 30), radius=8, border=1, border_color=(*ink[:3], 40))
    c.text(key, x + kw / 2, y + h / 2, size - 2, TEXT if ink == (255, 255, 255) else ink, weight="semibold", align="center", anchor="middle")
    c.text(label, x + kw + 10, y + h / 2, size, words, anchor="middle")
    return kw + 10 + c.measure(label, size) + 26


def fit_text(c, text: str, max_w: float, size: float, weight="bold", min_size=24.0) -> float:
    """The largest size up to ``size`` at which ``text`` fits ``max_w``."""
    w = c.measure(text, size, weight)
    if w <= max_w:
        return size
    return max(min_size, size * max_w / max(w, 1e-3))


def wrap(c, text: str, max_w: float, size: float, weight="regular", lines=3) -> list[str]:
    words = str(text).split()
    out, cur = [], ""
    for word in words:
        trial = f"{cur} {word}".strip()
        if c.measure(trial, size, weight) <= max_w or not cur:
            cur = trial
        else:
            out.append(cur)
            cur = word
            if len(out) == lines:
                break
    if cur and len(out) < lines:
        out.append(cur)
    if len(out) == lines and " ".join(out) != " ".join(words):
        last = out[-1]
        while last and c.measure(last + "…", size, weight) > max_w:
            last = last[:-1]
        out[-1] = last.rstrip() + "…"
    return out


def fmt_time(seconds: float) -> str:
    s = int(seconds)
    if s < 60:
        return f"{s}s"
    if s < 3600:
        return f"{s // 60}m"
    return f"{s // 3600}h {s % 3600 // 60}m"

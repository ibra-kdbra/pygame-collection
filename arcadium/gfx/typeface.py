"""Arcadium Sans: the app's own typeface, generated in code.

Every glyph is a centre-line skeleton made of lines, elliptical arcs and Bézier
curves on a 1000-unit em. Stroking the skeleton with round ends at a given
width gives the outline; the outlines of all glyphs are packed into a small
TrueType font in memory, which pygame renders like any installed font
(FreeType anti-aliasing, fast). One family in four weights.

Vertical metrics are kept per weight: the skeleton moves inwards by half the
stroke, so caps, x-height and baseline stay put and heavier weights simply get
smaller counters.
"""

from __future__ import annotations

import math
import struct
from functools import lru_cache
from pathlib import Path

UPM = 1000
CAP = 700
XH = 510
ASC = 740
DESC = -210
OVER = 10            # round shapes overshoot the flat lines a little
LINE_ASC = 900       # line box used by the renderer
LINE_DESC = -270

WEIGHTS = {"regular": 78, "medium": 96, "semibold": 114, "bold": 134}  # stroke width (units)
WEIGHT_CLASS = {"regular": 400, "medium": 500, "semibold": 600, "bold": 700}


class _M:
    """Skeleton coordinates for one weight (y up, baseline 0)."""

    def __init__(self, w: float):
        self.w = w
        r = self.r = w / 2
        self.b = r
        self.x = XH - r
        self.c = CAP - r
        self.a = ASC - r
        self.d = DESC + r
        self.xm = (self.b + self.x) / 2
        self.cm = (self.b + self.c) / 2
        self.o = OVER
        self.dot = r * 1.22                # dots are a touch heavier than strokes
        self.dy = self.dot                 # centre height of a baseline dot


# --------------------------------------------------------------------------- skeleton helpers

def arc(cx, cy, rx, ry, a0, a1):
    """Points along an elliptical arc from angle ``a0`` to ``a1`` (degrees, counter-clockwise)."""
    n = max(2, int(abs(a1 - a0) / 3.0) + 1)
    out = []
    for i in range(n):
        a = math.radians(a0 + (a1 - a0) * i / (n - 1))
        out.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return out


def bez(p0, p1, p2, p3, n=30):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t * t * t * p3[0],
                    u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t * t * t * p3[1]))
    return out


class Stroke:
    def __init__(self, pts, closed=False):
        self.pts = pts
        self.closed = closed


def path(*parts, closed=False) -> Stroke:
    """One stroke from point lists and single points, joined in order."""
    pts = []
    for p in parts:
        seq = [p] if isinstance(p, tuple) else p
        for q in seq:
            if not pts or math.hypot(q[0] - pts[-1][0], q[1] - pts[-1][1]) > 0.5:
                pts.append((float(q[0]), float(q[1])))
    return Stroke(pts, closed)


def ring(cx, cy, rx, ry) -> Stroke:
    pts = arc(cx, cy, rx, ry, 0, 360)[:-1]
    return Stroke(pts, True)


def dot(x, y) -> Stroke:
    return Stroke([(float(x), float(y))])


def line(*pts) -> Stroke:
    return path(*pts)


# --------------------------------------------------------------------------- glyphs
# Each glyph: (skeleton width, left bearing, right bearing, builder(m, W) -> strokes).

GLYPHS: dict = {}


def glyph(chars: str, width: float, lsb: float = 62, rsb: float = 62):
    def deco(fn):
        for ch in chars:
            GLYPHS[ch] = (width, lsb, rsb, fn)
        return fn
    return deco


ROUND = 46
DIAG = 22


# ---- lowercase

@glyph("o", 420, ROUND, ROUND)
def _o(m, W):
    return [ring(W / 2, m.xm, W / 2, (m.x - m.b) / 2 + m.o)]


@glyph("c", 380, ROUND, 30)
def _c(m, W):
    ry = (m.x - m.b) / 2 + m.o
    return [path(arc(W / 2 + 10, m.xm, W / 2 + 10, ry, 48, 312))]


@glyph("e", 410, ROUND, 36)
def _e(m, W):
    ry = (m.x - m.b) / 2 + m.o
    cy = m.xm
    return [path((0, cy), (W, cy), arc(W / 2, cy, W / 2, ry, 0, 318))]


def _bowl(m, x0, x1, top=None):
    top = m.x if top is None else top
    return ring((x0 + x1) / 2, (m.b + top) / 2, (x1 - x0) / 2, (top - m.b) / 2 + m.o)


@glyph("a", 400, ROUND, 66)
def _a(m, W):
    return [_bowl(m, 0, W), line((W, m.x + m.o * 0.5), (W, m.b))]


@glyph("d", 400, ROUND, 66)
def _d(m, W):
    return [_bowl(m, 0, W), line((W, m.a), (W, m.b))]


@glyph("b", 400, 66, ROUND)
def _b(m, W):
    return [_bowl(m, 0, W), line((0, m.a), (0, m.b))]


@glyph("p", 400, 66, ROUND)
def _p(m, W):
    return [_bowl(m, 0, W), line((0, m.x + m.o * 0.5), (0, m.d))]


@glyph("q", 400, ROUND, 66)
def _q(m, W):
    return [_bowl(m, 0, W), line((W, m.x + m.o * 0.5), (W, m.d))]


@glyph("g", 400, ROUND, 66)
def _g(m, W):
    hy = 150
    return [_bowl(m, 0, W), path((W, m.x + m.o * 0.5), (W, m.d + hy), arc(W / 2, m.d + hy, W / 2, hy, 0, -148))]


def _arch(m, x0, x1, top):
    rx = (x1 - x0) / 2
    ry = min(rx * 0.95, (top - m.b) * 0.5)
    return path(arc(x0 + rx, top - ry, rx, ry + m.o * 0.4, 180, 0), (x1, m.b))


@glyph("n", 370, 66, 64)
def _n(m, W):
    return [line((0, m.x), (0, m.b)), _arch(m, 0, W, m.x)]


@glyph("h", 370, 66, 64)
def _h(m, W):
    return [line((0, m.a), (0, m.b)), _arch(m, 0, W, m.x)]


@glyph("m", 600, 66, 64)
def _mm(m, W):
    h = W / 2
    return [line((0, m.x), (0, m.b)), _arch(m, 0, h, m.x), _arch(m, h, W, m.x)]


@glyph("u", 370, 64, 66)
def _u(m, W):
    rx = W / 2
    ry = min(rx * 0.95, (m.x - m.b) * 0.5)
    return [path((0, m.x), (0, m.b + ry), arc(rx, m.b + ry, rx, ry + m.o * 0.4, 180, 360)), line((W, m.x), (W, m.b))]


@glyph("r", 220, 66, 18)
def _r(m, W):
    rr = 165
    return [line((0, m.x), (0, m.b)), path(arc(rr, m.x - rr, rr, rr + m.o * 0.4, 180, 76))]


@glyph("i", 0, 66, 66)
def _i(m, W):
    return [line((0, m.x), (0, m.b)), dot(0, m.x + 150 + m.r)]


@glyph("j", 120, 0, 66)
def _j(m, W):
    hy = 130
    return [path((W, m.x), (W, m.d + hy), arc(W - 120, m.d + hy, 120, hy, 0, -150)), dot(W, m.x + 150 + m.r)]


@glyph("l", 70, 66, 30)
def _l(m, W):
    rr = 70
    return [path((0, m.a), (0, m.b + rr), arc(rr, m.b + rr, rr, rr, 180, 270), (W + 20, m.b))]


@glyph("f", 250, 24, 4)
def _f(m, W):
    s, fr = 90, 125
    return [path((s, m.b), (s, m.a - fr), arc(s + fr, m.a - fr, fr, fr, 180, 52)), line((0, m.x), (W - 30, m.x))]


@glyph("t", 250, 24, 26)
def _t(m, W):
    s, tr = 90, 110
    return [path((s, m.c - 20), (s, m.b + tr), arc(s + tr, m.b + tr, tr, tr, 180, 270), (W, m.b)),
            line((0, m.x), (W - 10, m.x))]


@glyph("k", 350, 66, DIAG)
def _k(m, W):
    jy = m.b + (m.x - m.b) * 0.36
    mx, my = W * 0.38, jy + (m.x - jy) * 0.38
    return [line((0, m.a), (0, m.b)), line((W, m.x), (0, jy)), line((mx, my), (W + 6, m.b))]


@glyph("v", 400, DIAG, DIAG)
def _v(m, W):
    return [line((0, m.x), (W / 2, m.b - 4), (W, m.x))]


@glyph("w", 620, DIAG, DIAG)
def _w(m, W):
    return [line((0, m.x), (W * 0.25, m.b - 4), (W * 0.5, m.x), (W * 0.75, m.b - 4), (W, m.x))]


@glyph("x", 380, DIAG, DIAG)
def _x(m, W):
    return [line((0, m.x), (W, m.b)), line((W, m.x), (0, m.b))]


@glyph("y", 410, DIAG, DIAG)
def _y(m, W):
    end = (W * 0.18, m.d)
    t = (m.x - m.b) / (m.x - end[1])
    meet = (W + (end[0] - W) * t, m.b)
    return [line((W, m.x), end), line((0, m.x), meet)]


@glyph("z", 360, 40, 40)
def _z(m, W):
    return [line((0, m.x), (W, m.x), (0, m.b), (W, m.b))]


def _s_shape(m, W, top, bottom):
    h = top - bottom
    r1, r2 = h * 0.245, h * 0.265
    ya, yb = top - r1, bottom + r2
    k = (ya - yb) * 0.55
    return [path(arc(W / 2, ya, W / 2, r1 + m.o, 28, 180), bez((0, ya), (0, ya - k), (W, yb + k), (W, yb)),
              arc(W / 2, yb, W / 2, r2 + m.o, 0, -152))]


@glyph("s", 330, 44, 44)
def _s(m, W):
    return _s_shape(m, W, m.x, m.b)


# ---- uppercase

@glyph("A", 540, DIAG, DIAG)
def _A(m, W):
    bar = m.b + (m.c - m.b) * 0.3
    k = (bar - m.b) / (m.c - m.b) * W / 2
    return [line((0, m.b), (W / 2, m.c + 6), (W, m.b)), line((k, bar), (W - k, bar))]


@glyph("B", 420, 74, 52)
def _B(m, W):
    mid = m.b + (m.c - m.b) * 0.54
    rt = (m.c - mid) / 2
    rb = (mid - m.b) / 2
    wt = W - 36
    return [line((0, m.c), (0, m.b)),
            path((0, m.c), (wt - rt, m.c), arc(wt - rt, m.c - rt, rt, rt, 90, -90), (0, mid)),
            path((0, mid), (W - rb, mid), arc(W - rb, m.b + rb, rb, rb, 90, -90), (0, m.b))]


@glyph("C", 560, ROUND, 34)
def _C(m, W):
    return [path(arc(W / 2 + 12, m.cm, W / 2 + 12, (m.c - m.b) / 2 + m.o, 45, 315))]


@glyph("D", 520, 74, ROUND)
def _D(m, W):
    ry = (m.c - m.b) / 2
    k = W * 0.36
    return [line((0, m.c), (0, m.b)), path((0, m.c), (k, m.c), arc(k, m.cm, W - k, ry + m.o * 0.4, 90, -90), (0, m.b))]


@glyph("E", 400, 74, 50)
def _E(m, W):
    return [line((W, m.c), (0, m.c), (0, m.b), (W, m.b)), line((0, m.cm), (W * 0.86, m.cm))]


@glyph("F", 390, 74, 40)
def _F(m, W):
    return [line((W, m.c), (0, m.c), (0, m.b)), line((0, m.cm - 10), (W * 0.86, m.cm - 10))]


@glyph("G", 580, ROUND, 62)
def _G(m, W):
    ry = (m.c - m.b) / 2 + m.o
    return [path(arc(W / 2, m.cm, W / 2, ry, 42, 360), (W * 0.55, m.cm))]


@glyph("H", 470, 74, 74)
def _H(m, W):
    return [line((0, m.c), (0, m.b)), line((W, m.c), (W, m.b)), line((0, m.cm), (W, m.cm))]


@glyph("I", 0, 74, 74)
def _I(m, W):
    return [line((0, m.c), (0, m.b))]


@glyph("J", 330, 30, 74)
def _J(m, W):
    jr = W / 2
    return [path((W, m.c), (W, m.b + jr), arc(W - jr, m.b + jr, jr, jr + m.o * 0.4, 0, -168))]


@glyph("K", 450, 74, DIAG)
def _K(m, W):
    jy = m.b + (m.c - m.b) * 0.38
    mx, my = W * 0.4, jy + (m.c - jy) * 0.4
    return [line((0, m.c), (0, m.b)), line((W, m.c), (0, jy)), line((mx, my), (W + 8, m.b))]


@glyph("L", 370, 74, 36)
def _L(m, W):
    return [line((0, m.c), (0, m.b), (W, m.b))]


@glyph("M", 600, 70, 70)
def _Mm(m, W):
    v = m.b + (m.c - m.b) * 0.26
    return [line((0, m.b), (0, m.c + 4), (W / 2, v), (W, m.c + 4), (W, m.b))]


@glyph("N", 480, 74, 74)
def _N(m, W):
    return [line((0, m.b), (0, m.c + 4), (W, m.b - 4), (W, m.c))]


@glyph("O", 610, ROUND, ROUND)
def _O(m, W):
    return [ring(W / 2, m.cm, W / 2, (m.c - m.b) / 2 + m.o)]


@glyph("Q", 610, ROUND, ROUND)
def _Q(m, W):
    return [ring(W / 2, m.cm, W / 2, (m.c - m.b) / 2 + m.o), line((W * 0.64, m.b + (m.c - m.b) * 0.24), (W + 10, m.b - 50))]


def _p_bowl(m, W):
    pr = (m.c - m.b) * 0.27
    return pr, path((0, m.c), (W - pr, m.c), arc(W - pr, m.c - pr, pr, pr, 90, -90), (0, m.c - 2 * pr))


@glyph("P", 420, 74, 40)
def _P(m, W):
    _pr, bowl = _p_bowl(m, W)
    return [line((0, m.c), (0, m.b)), bowl]


@glyph("R", 440, 74, DIAG)
def _R(m, W):
    pr, bowl = _p_bowl(m, W - 20)
    y = m.c - 2 * pr
    return [line((0, m.c), (0, m.b)), bowl, line((W * 0.5, y), (W + 6, m.b))]


@glyph("S", 420, 46, 46)
def _S(m, W):
    return _s_shape(m, W, m.c, m.b)


@glyph("T", 460, 30, 30)
def _T(m, W):
    return [line((0, m.c), (W, m.c)), line((W / 2, m.c), (W / 2, m.b))]


@glyph("U", 470, 72, 72)
def _U(m, W):
    rx = W / 2
    return [path((0, m.c), (0, m.b + rx * 0.95), arc(rx, m.b + rx * 0.95, rx, rx * 0.95 + m.o * 0.4, 180, 360), (W, m.c))]


@glyph("V", 540, DIAG, DIAG)
def _V(m, W):
    return [line((0, m.c), (W / 2, m.b - 6), (W, m.c))]


@glyph("W", 800, DIAG, DIAG)
def _W(m, W):
    return [line((0, m.c), (W * 0.23, m.b - 6), (W * 0.5, m.c - 30), (W * 0.77, m.b - 6), (W, m.c))]


@glyph("X", 500, DIAG, DIAG)
def _X(m, W):
    return [line((0, m.c), (W, m.b)), line((W, m.c), (0, m.b))]


@glyph("Y", 500, DIAG, DIAG)
def _Y(m, W):
    j = m.b + (m.c - m.b) * 0.44
    return [line((0, m.c), (W / 2, j), (W, m.c)), line((W / 2, j), (W / 2, m.b))]


@glyph("Z", 450, 40, 40)
def _Z(m, W):
    return [line((0, m.c), (W, m.c), (0, m.b), (W, m.b))]


# ---- figures (tabular: all share one advance)

FIG = 420


@glyph("0", FIG, 50, 50)
def _0(m, W):
    return [ring(W / 2, m.cm, W / 2, (m.c - m.b) / 2 + m.o)]


@glyph("1", FIG, 50, 50)
def _1(m, W):
    x = W * 0.56
    return [line((W * 0.22, m.c - 140), (x, m.c + 4), (x, m.b))]


@glyph("2", FIG, 50, 50)
def _2(m, W):
    tr = (m.c - m.b) * 0.28
    cy = m.c - tr
    return [path(arc(W / 2, cy, W / 2, tr + m.o, 158, 0), bez((W, cy), (W, cy - 170), (W * 0.2, m.b + 170), (0, m.b))),
            line((0, m.b), (W + 10, m.b))]


@glyph("3", FIG, 50, 50)
def _3(m, W):
    h = m.c - m.b
    t3, b3 = h * 0.235, h * 0.265
    mid = m.c - 2 * t3
    return [path(arc(W / 2 - 8, m.c - t3, W / 2 - 18, t3 + m.o, 152, -90), (W * 0.36, mid)),
            path((W * 0.36, mid), arc(W / 2, m.b + b3, W / 2, b3 + m.o, 90, -152))]


@glyph("4", FIG, 50, 50)
def _4(m, W):
    bar = m.b + (m.c - m.b) * 0.3
    x = W * 0.74
    return [line((x, m.c + 4), (0, bar), (W + 10, bar)), line((x, m.c), (x, m.b))]


@glyph("5", FIG, 50, 50)
def _5(m, W):
    br = (m.c - m.b) * 0.31
    cy = m.b + br
    a0 = 140
    sx = W / 2 + W / 2 * math.cos(math.radians(a0))
    sy = cy + (br + m.o) * math.sin(math.radians(a0))
    return [path((W * 0.92, m.c), (sx + 12, m.c), (sx, sy + 4)), path(arc(W / 2, cy, W / 2, br + m.o, a0, -150))]


@glyph("6", FIG, 50, 50)
def _6(m, W):
    br = (m.c - m.b) * 0.31
    cy = m.b + br
    return [ring(W / 2, cy, W / 2, br + m.o), path(bez((W * 0.8, m.c + 4), (W * 0.25, m.c - 30), (0, cy + 260), (0, cy)))]


@glyph("7", FIG, 50, 50)
def _7(m, W):
    return [line((0, m.c), (W, m.c), (W * 0.32, m.b))]


@glyph("8", FIG, 50, 50)
def _8(m, W):
    h = m.c - m.b
    t8, b8 = h * 0.235, h * 0.265
    return [ring(W / 2, m.c - t8, W * 0.43, t8 + m.o * 0.5), ring(W / 2, m.b + b8, W / 2, b8 + m.o * 0.5)]


@glyph("9", FIG, 50, 50)
def _9(m, W):
    br = (m.c - m.b) * 0.31
    cy = m.c - br
    return [ring(W / 2, cy, W / 2, br + m.o), path(bez((W, cy), (W, cy - 260), (W * 0.75, m.b + 30), (W * 0.2, m.b - 4)))]


# ---- punctuation and symbols

@glyph(" ", 150, 30, 30)
def _space(m, W):
    return []


@glyph(".", 0, 60, 60)
def _dot(m, W):
    return [dot(0, m.dy)]


@glyph(",", 40, 50, 50)
def _comma(m, W):
    return [dot(W, m.dy), line((W, m.dy), (0, m.dy - 170))]


@glyph(":", 0, 60, 60)
def _colon(m, W):
    return [dot(0, m.dy), dot(0, XH - m.dy)]


@glyph(";", 40, 50, 50)
def _semi(m, W):
    return [dot(W, m.dy), line((W, m.dy), (0, m.dy - 170)), dot(W, XH - m.dy)]


@glyph("!", 0, 70, 70)
def _excl(m, W):
    return [line((0, m.c), (0, m.b + (m.c - m.b) * 0.32)), dot(0, m.dy)]


@glyph("?", 340, 40, 40)
def _quest(m, W):
    qr = (m.c - m.b) * 0.27
    cy = m.c - qr
    return [path(arc(W / 2, cy, W / 2, qr + m.o, 160, -60), bez(arc(W / 2, cy, W / 2, qr + m.o, -60, -60)[0],
                                                              (W * 0.45, cy - qr * 1.25), (W * 0.42, cy - qr * 1.4),
                                                              (W * 0.42, m.b + (m.c - m.b) * 0.3))),
            dot(W * 0.42, m.dy)]


@glyph("-", 240, 40, 40)
def _hyph(m, W):
    return [line((0, m.xm + 10), (W, m.xm + 10))]


@glyph("–", 420, 30, 30)
def _ndash(m, W):
    return [line((0, m.xm + 10), (W, m.xm + 10))]


@glyph("—", 760, 30, 30)
def _mdash(m, W):
    return [line((0, m.xm + 10), (W, m.xm + 10))]


@glyph("+", 400, 50, 50)
def _plus(m, W):
    cy = m.xm + 20
    return [line((0, cy), (W, cy)), line((W / 2, cy - W / 2), (W / 2, cy + W / 2))]


@glyph("=", 380, 50, 50)
def _eq(m, W):
    cy = m.xm + 20
    return [line((0, cy + 90), (W, cy + 90)), line((0, cy - 90), (W, cy - 90))]


@glyph("×", 330, 60, 60)
def _times(m, W):
    cy = m.xm + 20
    return [line((0, cy - W / 2), (W, cy + W / 2)), line((0, cy + W / 2), (W, cy - W / 2))]


@glyph("/", 320, 10, 10)
def _slash(m, W):
    return [line((0, m.b - 70), (W, m.c + 70))]


@glyph("\\", 320, 10, 10)
def _bslash(m, W):
    return [line((0, m.c + 70), (W, m.b - 70))]


@glyph("'", 0, 60, 60)
def _apos(m, W):
    return [line((0, m.c), (0, m.c - 180))]


@glyph('"', 150, 60, 60)
def _quot(m, W):
    return [line((0, m.c), (0, m.c - 180)), line((W, m.c), (W, m.c - 180))]


@glyph("“", 150, 50, 50)
def _ldq(m, W):
    top = m.c - 140
    return [dot(0, top), line((0, top), (40, m.c + 20)), dot(W, top), line((W, top), (W + 40, m.c + 20))]


@glyph("”", 150, 50, 50)
def _rdq(m, W):
    top = m.c - 40
    return [dot(40, top), line((40, top), (0, top - 160)), dot(W + 40, top), line((W + 40, top), (W, top - 160))]


@glyph("`", 100, 40, 40)
def _grave(m, W):
    return [line((0, m.c + 20), (W, m.c - 120))]


def _paren(m, W, flip):
    top, bot = m.c + 90, DESC + 60 + m.r
    span = top - bot
    pts = bez((W, top), (0, top - span * 0.33), (0, bot + span * 0.33), (W, bot))
    if flip:
        pts = [(W - x, y) for x, y in pts]
    return [path(pts)]


@glyph("(", 150, 60, 30)
def _lpar(m, W):
    return _paren(m, W, False)


@glyph(")", 150, 30, 60)
def _rpar(m, W):
    return _paren(m, W, True)


@glyph("[", 150, 70, 30)
def _lbr(m, W):
    return [line((W, m.c + 90), (0, m.c + 90), (0, DESC + 60 + m.r), (W, DESC + 60 + m.r))]


@glyph("]", 150, 30, 70)
def _rbr(m, W):
    return [line((0, m.c + 90), (W, m.c + 90), (W, DESC + 60 + m.r), (0, DESC + 60 + m.r))]


@glyph("{", 190, 60, 30)
def _lcb(m, W):
    top, bot = m.c + 90, DESC + 60 + m.r
    mid = (top + bot) / 2
    return [path(bez((W, top), (W * 0.35, top), (W * 0.45, mid + 40), (0, mid))),
            path(bez((0, mid), (W * 0.45, mid - 40), (W * 0.35, bot), (W, bot)))]


@glyph("}", 190, 30, 60)
def _rcb(m, W):
    return [Stroke([(W - x, y) for x, y in s.pts]) for s in _lcb(m, W)]


@glyph("<", 330, 50, 50)
def _lt(m, W):
    cy = m.xm + 20
    return [line((W, cy + 190), (0, cy), (W, cy - 190))]


@glyph(">", 330, 50, 50)
def _gt(m, W):
    cy = m.xm + 20
    return [line((0, cy + 190), (W, cy), (0, cy - 190))]


@glyph("^", 340, 40, 40)
def _caret(m, W):
    return [line((0, m.c - 260), (W / 2, m.c), (W, m.c - 260))]


@glyph("_", 460, 0, 0)
def _under(m, W):
    return [line((0, -110), (W, -110))]


@glyph("|", 0, 80, 80)
def _bar(m, W):
    return [line((0, m.c + 110), (0, DESC + m.r))]


@glyph("%", 560, 40, 40)
def _pct(m, W):
    rr = 105
    return [ring(rr, m.c - rr - 10, rr, rr + 6), ring(W - rr, m.b + rr + 10, rr, rr + 6), line((W - 60, m.c), (60, m.b))]


@glyph("#", 480, 40, 40)
def _hash(m, W):
    y1, y2 = m.b + (m.c - m.b) * 0.33, m.b + (m.c - m.b) * 0.67
    return [line((W * 0.36, m.c), (W * 0.24, m.b)), line((W * 0.76, m.c), (W * 0.64, m.b)),
            line((0, y2), (W, y2)), line((0, y1), (W, y1))]


@glyph("*", 340, 40, 40)
def _star(m, W):
    cy = m.c - 170
    out = []
    for k in range(3):
        a = math.radians(90 + k * 60)
        dx, dy = math.cos(a) * 170, math.sin(a) * 170
        out.append(line((W / 2 - dx, cy - dy), (W / 2 + dx, cy + dy)))
    return out


@glyph("&", 540, 40, 24)
def _amp(m, W):
    tx, ty, trx, tr_y = W * 0.38, m.c - 118, 104, 118 + m.o * 0.5
    bx, by, brx, bry = W * 0.36, m.b + 160, W * 0.36, 160 + m.o
    lo = (tx + trx * math.cos(math.radians(-45)), ty + tr_y * math.sin(math.radians(-45)))
    return [path((W + 4, m.b), arc(tx, ty, trx, tr_y, 225, -45),
              bez(lo, (lo[0] - 100, lo[1] - 100), (bx - brx, by + 120), (bx - brx, by)),
              arc(bx, by, brx, bry, 180, 350), (W - 4, m.cm - 50))]


@glyph("$", 400, 44, 44)
def _dollar(m, W):
    return _s_shape(m, W, m.c - 40, m.b + 40) + [line((W / 2, m.c + 60), (W / 2, m.b - 60))]


@glyph("~", 380, 40, 40)
def _tilde(m, W):
    cy = m.xm + 20
    return [path(bez((0, cy - 30), (W * 0.25, cy + 110), (W * 0.75, cy - 110), (W, cy + 30)))]


@glyph("@", 700, 40, 40)
def _at(m, W):
    cx, cy = W / 2, m.cm - 40
    rx, ry = W / 2, 335
    ir = 138
    sx = cx - 18 + ir
    a = math.radians(-12)
    p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
    return [ring(cx - 18, cy, ir, ir + 6),
            path((sx, cy + ir), (sx, cy - 50), bez((sx, cy - 50), (sx, cy - 170), (p[0], p[1] - 150), p),
              arc(cx, cy, rx, ry, -12, 296))]


@glyph("·", 0, 60, 60)
def _mid(m, W):
    return [dot(0, m.xm + 20)]


@glyph("…", 440, 60, 60)
def _ell(m, W):
    return [dot(0, m.dy), dot(W / 2, m.dy), dot(W, m.dy)]


@glyph("°", 200, 40, 40)
def _deg(m, W):
    return [ring(W / 2, m.c - 100, W / 2, 100)]


@glyph("←", 600, 40, 40)
def _larr(m, W):
    cy = m.xm + 20
    return [line((W, cy), (0, cy)), line((210, cy + 200), (0, cy), (210, cy - 200))]


@glyph("→", 600, 40, 40)
def _rarr(m, W):
    cy = m.xm + 20
    return [line((0, cy), (W, cy)), line((W - 210, cy + 200), (W, cy), (W - 210, cy - 200))]


@glyph("↑", 420, 40, 40)
def _uarr(m, W):
    return [line((W / 2, m.b), (W / 2, m.c)), line((0, m.c - 210), (W / 2, m.c), (W, m.c - 210))]


@glyph("↓", 420, 40, 40)
def _darr(m, W):
    return [line((W / 2, m.c), (W / 2, m.b)), line((0, m.b + 210), (W / 2, m.b), (W, m.b + 210))]


# Pairs that need to sit closer (units at 1000/em); applied by the renderer.
KERN = {
    ("A", "V"): -60, ("A", "W"): -40, ("A", "T"): -60, ("A", "Y"): -60, ("A", "v"): -30, ("A", "y"): -30,
    ("V", "A"): -60, ("W", "A"): -40, ("T", "A"): -60, ("Y", "A"): -60,
    ("L", "T"): -80, ("L", "V"): -70, ("L", "W"): -50, ("L", "Y"): -80, ("L", "y"): -40,
    ("F", "A"): -40, ("P", "A"): -50, ("F", "."): -80, ("P", "."): -80, ("F", ","): -80, ("P", ","): -80,
    ("T", "."): -80, ("T", ","): -80, ("V", "."): -60, ("V", ","): -60, ("Y", "."): -70, ("Y", ","): -70,
    ("W", "."): -40, ("r", "."): -50, ("r", ","): -50, ("y", "."): -40, ("v", "."): -40, ("w", "."): -30,
    ("T", "o"): -70, ("T", "e"): -70, ("T", "a"): -70, ("T", "r"): -50, ("T", "u"): -50, ("T", "y"): -50,
    ("T", "c"): -70, ("T", "s"): -60, ("Y", "o"): -60, ("Y", "e"): -60, ("Y", "a"): -60, ("V", "o"): -40,
    ("V", "e"): -40, ("V", "a"): -40, ("W", "o"): -25, ("W", "e"): -25, ("W", "a"): -25, ("P", "a"): -20,
    ("P", "o"): -20, ("L", "'"): -80, ("f", "f"): -10, ("r", "a"): -10, ("K", "O"): -20, ("X", "O"): -20,
    ("O", "V"): -15, ("O", "Y"): -20, ("O", "T"): -20, ("O", "A"): -20, ("A", "O"): -20, ("A", "C"): -20,
    ("A", "G"): -20, ("A", "Q"): -20, ("A", "U"): -15, ("1", "1"): 0,
}


# --------------------------------------------------------------------------- outlines

def _split_corners(pts, limit=38.0):
    """Split an open polyline where it turns sharply, so each piece stays smooth."""
    pieces, cur = [], [pts[0]]
    for i in range(1, len(pts) - 1):
        cur.append(pts[i])
        ax, ay = pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]
        bx, by = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
        la, lb = math.hypot(ax, ay), math.hypot(bx, by)
        if la < 1e-9 or lb < 1e-9:
            continue
        turn = math.degrees(math.acos(max(-1.0, min(1.0, (ax * bx + ay * by) / (la * lb)))))
        if turn > limit:
            pieces.append(cur)
            cur = [pts[i]]
    cur.append(pts[-1])
    pieces.append(cur)
    return pieces


def _normals(pts, closed):
    n = len(pts)
    out = []
    for i in range(n):
        if closed:
            p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        else:
            p0 = pts[i - 1] if i > 0 else pts[i]
            p1 = pts[i]
            p2 = pts[i + 1] if i < n - 1 else pts[i]
        segs = []
        for a, b in ((p0, p1), (p1, p2)):
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy)
            if ln > 1e-9:
                segs.append((-dy / ln, dx / ln))
        if not segs:
            out.append((0.0, 1.0))
            continue
        nx = sum(s[0] for s in segs) / len(segs)
        ny = sum(s[1] for s in segs) / len(segs)
        ln = math.hypot(nx, ny) or 1.0
        nx, ny = nx / ln, ny / ln
        if len(segs) == 2:  # keep the offset parallel at gentle bends (miter, capped)
            c = max(0.5, segs[0][0] * nx + segs[0][1] * ny)
            nx, ny = nx / c, ny / c
        out.append((nx, ny))
    return out


def _cap(cx, cy, r, a0, a1, n=14):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


def _area(poly):
    s = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i - 1]
        x1, y1 = poly[i]
        s += x0 * y1 - x1 * y0
    return s / 2


def _clockwise(poly, want=True):
    a = _area(poly)
    if (a > 0) == want:  # counter-clockwise has positive area with y up
        poly = poly[::-1]
    return poly


def _too_tight(pts, r):
    for i in range(1, len(pts) - 1):
        ax, ay = pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]
        bx, by = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
        la, lb = math.hypot(ax, ay), math.hypot(bx, by)
        if la < 1e-9 or lb < 1e-9:
            continue
        turn = math.acos(max(-1.0, min(1.0, (ax * bx + ay * by) / (la * lb))))
        if turn > 1e-3 and min(la, lb) / turn < r * 1.05:
            return True
    return False


def _capsule(p, q, r):
    dx, dy = q[0] - p[0], q[1] - p[1]
    a = math.degrees(math.atan2(dy, dx))
    return _clockwise(_cap(q[0], q[1], r, a + 90, a - 90) + _cap(p[0], p[1], r, a - 90, a - 270))


def _open_outline(pts, r):
    if len(pts) == 1:
        return [_clockwise(_cap(pts[0][0], pts[0][1], r, 0, 360, 28)[:-1])]
    if _too_tight(pts, r):
        return [_capsule(pts[i], pts[i + 1], r) for i in range(len(pts) - 1)]
    nrm = _normals(pts, False)
    left = [(p[0] + n[0] * r, p[1] + n[1] * r) for p, n in zip(pts, nrm, strict=True)]
    right = [(p[0] - n[0] * r, p[1] - n[1] * r) for p, n in zip(pts, nrm, strict=True)]
    t1 = math.degrees(math.atan2(pts[-1][1] - pts[-2][1], pts[-1][0] - pts[-2][0]))
    t0 = math.degrees(math.atan2(pts[1][1] - pts[0][1], pts[1][0] - pts[0][0]))
    end = _cap(pts[-1][0], pts[-1][1], r, t1 + 90, t1 - 90)[1:-1]
    start = _cap(pts[0][0], pts[0][1], r, t0 - 90, t0 - 270)[1:-1]
    return [_clockwise(left + end + right[::-1] + start)]


def stroke_outline(stroke: Stroke, r: float, dot: float) -> list:
    pts = stroke.pts
    if len(pts) == 1:
        return _open_outline(pts, dot)
    if stroke.closed:
        nrm = _normals(pts, True)
        a = [(p[0] + n[0] * r, p[1] + n[1] * r) for p, n in zip(pts, nrm, strict=True)]
        b = [(p[0] - n[0] * r, p[1] - n[1] * r) for p, n in zip(pts, nrm, strict=True)]
        outer, inner = (a, b) if abs(_area(a)) > abs(_area(b)) else (b, a)
        return [_clockwise(outer, True), _clockwise(inner, False)]
    out = []
    for piece in _split_corners(pts):
        out.extend(_open_outline(piece, r))
    return out


def skeleton(ch: str, weight: str = "bold") -> tuple[float, list]:
    """(advance, strokes) of one character: the centre lines its outline is drawn round, for lettering that is bent from
    something (neon tubes, rope, wire). A stroke has ``pts`` (y up, the baseline at 0) and ``closed``."""
    w = WEIGHTS[weight]
    m = _M(w)
    width, lsb, rsb, fn = GLYPHS[ch]
    dx = lsb + m.r
    return lsb + width + w + rsb, [Stroke([(x + dx, y) for x, y in s.pts], s.closed) for s in fn(m, width)]


@lru_cache(maxsize=8)
def glyph_outlines(weight: str) -> dict:
    """{char: (advance, [contours])} for one weight, contours as integer point lists."""
    w = WEIGHTS[weight]
    m = _M(w)
    out = {}
    for ch, (width, lsb, rsb, fn) in GLYPHS.items():
        dx = lsb + m.r
        contours = []
        for s in fn(m, width):
            for poly in stroke_outline(s, m.r, m.dot):
                pts = []
                for x, y in poly:
                    q = (round(x + dx), round(y))
                    if not pts or q != pts[-1]:
                        pts.append(q)
                if len(pts) > 1 and pts[0] == pts[-1]:
                    pts.pop()
                if len(pts) >= 3:
                    contours.append(pts)
        advance = round(lsb + width + w + rsb)
        out[ch] = (advance, contours)
    return out


# --------------------------------------------------------------------------- TrueType

def _checksum(data: bytes) -> int:
    data += b"\0" * (-len(data) % 4)
    return sum(struct.unpack(f">{len(data) // 4}I", data)) & 0xFFFFFFFF


def _glyf_entry(contours) -> tuple[bytes, tuple]:
    if not contours:
        return b"", (0, 0, 0, 0)
    xs = [p[0] for c in contours for p in c]
    ys = [p[1] for c in contours for p in c]
    bbox = (min(xs), min(ys), max(xs), max(ys))
    ends, n = [], 0
    for c in contours:
        n += len(c)
        ends.append(n - 1)
    head = struct.pack(">hhhhh", len(contours), *bbox) + struct.pack(f">{len(ends)}H", *ends) + struct.pack(">H", 0)
    flags = bytearray()
    xb, yb = bytearray(), bytearray()
    px = py = 0
    first = True
    for c in contours:
        for x, y in c:
            dx, dy = x - px, y - py
            px, py = x, y
            f = 0x01
            if first:
                f |= 0x40  # OVERLAP_SIMPLE: contours overlap; render them as a union
                first = False
            if dx == 0:
                f |= 0x10
            elif -255 <= dx <= 255:
                f |= 0x02 | (0x10 if dx > 0 else 0)
                xb.append(abs(dx))
            else:
                xb += struct.pack(">h", dx)
            if dy == 0:
                f |= 0x20
            elif -255 <= dy <= 255:
                f |= 0x04 | (0x20 if dy > 0 else 0)
                yb.append(abs(dy))
            else:
                yb += struct.pack(">h", dy)
            flags.append(f)
    return head + bytes(flags) + bytes(xb) + bytes(yb), bbox


def _name_table(family: str, style: str) -> bytes:
    names = {1: family, 2: style, 3: f"{family.replace(' ', '')}-{style};1.0", 4: f"{family} {style}",
             5: "Version 1.0", 6: f"{family.replace(' ', '')}-{style}"}
    records, strings = [], b""
    for nid, s in sorted(names.items()):
        data = s.encode("utf-16-be")
        records.append(struct.pack(">HHHHHH", 3, 1, 0x409, nid, len(data), len(strings)))
        strings += data
    header = struct.pack(">HHH", 0, len(records), 6 + 12 * len(records))
    return header + b"".join(records) + strings


def _cmap_table(codes: list[tuple[int, int]]) -> bytes:
    """Format 4 subtable mapping code points to glyph ids (``codes`` sorted)."""
    segs = []
    for cp, gid in codes:
        if segs and cp == segs[-1][1] + 1 and gid == segs[-1][2] + (cp - segs[-1][0]):
            segs[-1][1] = cp
        else:
            segs.append([cp, cp, gid])
    segs.append([0xFFFF, 0xFFFF, 1])
    n = len(segs)
    sr = 2 * (1 << int(math.log2(n)))
    ends = struct.pack(f">{n}H", *[s[1] for s in segs])
    starts = struct.pack(f">{n}H", *[s[0] for s in segs])
    deltas = struct.pack(f">{n}H", *[((s[2] - s[0]) & 0xFFFF) if s[0] != 0xFFFF else 1 for s in segs])
    offsets = struct.pack(f">{n}H", *([0] * n))
    body = ends + b"\0\0" + starts + deltas + offsets
    sub = struct.pack(">HHHHHHH", 4, 14 + len(body), 0, 2 * n, sr, int(math.log2(sr // 2)), 2 * n - sr) + body
    return struct.pack(">HHHHI", 0, 1, 3, 1, 12) + sub


def _kern_table(gids: dict) -> bytes:
    pairs = sorted((gids[a], gids[b], v) for (a, b), v in KERN.items() if v and a in gids and b in gids)
    n = len(pairs)
    es = int(math.log2(n)) if n else 0
    sr = 6 * (1 << es) if n else 0
    body = b"".join(struct.pack(">HHh", a, b, v) for a, b, v in pairs)
    sub = struct.pack(">HHHHHHH", 0, 14 + len(body), 0x0001, n, sr, es, 6 * n - sr) + body
    return struct.pack(">HH", 0, 1) + sub


@lru_cache(maxsize=8)
def font_bytes(weight: str = "regular") -> bytes:
    """The TrueType file for ``weight`` (regular, medium, semibold or bold)."""
    outlines = glyph_outlines(weight)
    chars = sorted(outlines, key=ord)
    order = [None] + chars  # glyph 0 is .notdef (empty)
    glyf, loca, hmtx = b"", [0], b""
    bxs, max_pts, max_ctr = [], 0, 0
    adv_max, min_lsb, min_rsb, max_ext = 0, 0, 0, 0
    for ch in order:
        adv, contours = (500, []) if ch is None else outlines[ch]
        data, bbox = _glyf_entry(contours)
        data += b"\0" * (-len(data) % 4)
        glyf += data
        loca.append(len(glyf))
        lsb = bbox[0] if contours else 0
        hmtx += struct.pack(">Hh", adv, lsb)
        if contours:
            bxs.append(bbox)
            max_pts = max(max_pts, sum(len(c) for c in contours))
            max_ctr = max(max_ctr, len(contours))
            min_lsb = min(min_lsb, bbox[0])
            min_rsb = min(min_rsb, adv - bbox[2])
            max_ext = max(max_ext, bbox[2])
        adv_max = max(adv_max, adv)
    num = len(order)
    xmin = min(b[0] for b in bxs)
    ymin = min(b[1] for b in bxs)
    xmax = max(b[2] for b in bxs)
    ymax = max(b[3] for b in bxs)
    style = weight.capitalize()
    family = "Arcadium Sans" if weight == "regular" else f"Arcadium Sans {style}"
    tables = {
        "head": struct.pack(">IIIIHHqqhhhhHHhhh", 0x00010000, 0x00010000, 0, 0x5F0F3CF5, 0x000B, UPM, 0, 0,
                            xmin, ymin, xmax, ymax, 1 if weight == "bold" else 0, 8, 2, 1, 0),
        "hhea": struct.pack(">IhhhHhhhhhh4hhH", 0x00010000, LINE_ASC, LINE_DESC, 0, adv_max, min_lsb, min_rsb,
                            max_ext, 1, 0, 0, 0, 0, 0, 0, 0, num),
        "maxp": struct.pack(">IHHHHHHHHHHHHHH", 0x00010000, num, max_pts, max_ctr, 0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0),
        "OS/2": struct.pack(">HhHHHhhhhhhhhhhhh10sIIII4sHHHhhhHHIIhhHHH", 4, 520, WEIGHT_CLASS[weight], 5, 0,
                            650, 600, 0, 75, 650, 600, 0, 350, 50, 300, 0, 0, b"\0" * 10, 1, 0, 0, 0, b"ARCD",
                            0x20 if weight == "bold" else 0x40, 32, 0xFFFF, LINE_ASC, LINE_DESC, 0,
                            LINE_ASC, -LINE_DESC, 1, 0, XH, CAP, 0, 32, 2),
        "hmtx": hmtx,
        "cmap": _cmap_table([(ord(ch), i + 1) for i, ch in enumerate(chars) if ord(ch) < 0xFFFF]),
        "loca": struct.pack(f">{len(loca)}I", *loca),
        "glyf": glyf,
        "name": _name_table(family, "Regular"),
        "post": struct.pack(">IIhhIIIII", 0x00030000, 0, -100, 50, 0, 0, 0, 0, 0),
        "kern": _kern_table({ch: i + 1 for i, ch in enumerate(chars)}),
    }
    tags = sorted(tables)
    n = len(tags)
    es = int(math.log2(n))
    sr = 16 * (1 << es)
    header = struct.pack(">IHHHH", 0x00010000, n, sr, es, n * 16 - sr)
    offset = 12 + 16 * n
    directory, body = b"", b""
    for tag in tags:
        data = tables[tag]
        directory += struct.pack(">4sIII", tag.encode("ascii"), _checksum(data), offset + len(body), len(data))
        body += data + b"\0" * (-len(data) % 4)
    font = header + directory + body
    adjust = (0xB1B0AFBA - _checksum(font)) & 0xFFFFFFFF
    pos = 12 + 16 * n + body.index(tables["head"]) + 8
    return font[:pos] + struct.pack(">I", adjust) + font[pos + 4:]


FILES = {w: f"ArcadiumSans-{w.capitalize()}.ttf" for w in WEIGHTS}


def font_path(weight: str) -> Path | None:
    """The .ttf written at build time for ``weight`` (the web build ships them), if there is one."""
    p = Path(__file__).with_name("fonts") / FILES[weight]
    return p if p.is_file() else None


def load(weight: str = "regular") -> bytes:
    """The font file for ``weight``: the built file when present, else generated now."""
    p = font_path(weight)
    if p is not None:
        try:
            return p.read_bytes()
        except OSError:
            pass
    return font_bytes(weight)


def write_files(folder) -> list:
    """Write every weight as a .ttf into ``folder`` (used by the web build)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for w, name in FILES.items():
        (folder / name).write_bytes(font_bytes(w))
        out.append(folder / name)
    return out

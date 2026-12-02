"""Raycaster, procedural textures and billboard sprites for Lantern Maze.

Everything is generated at load time with pygame primitives, so there are no
asset files and no numpy dependency: walls are drawn as one scaled texture
column per ray, shaded by picking one of several pre-darkened texture copies.
"""

from __future__ import annotations

import math
import random

import pygame

TEX = 64                  # texture size in texels
LEVELS = 24               # brightness steps for distance shading
FOG = (6, 8, 17)          # colour everything fades into
LUT_RES = 8               # distance lookup entries per world unit


# --------------------------------------------------------------------------- textures


def _wrap_rect(s, color, x, y, w, h):
    """Fill a rect that wraps around the horizontal edges so textures tile."""
    s.fill(color, (x, y, w, h))
    if x < 0:
        s.fill(color, (x + TEX, y, w, h))
    elif x + w > TEX:
        s.fill(color, (x - TEX, y, w, h))


def _scale(c, k):
    return (max(0, min(255, int(c[0] * k))), max(0, min(255, int(c[1] * k))), max(0, min(255, int(c[2] * k))))


def _speckle(s, rng, count, strength):
    """Random light and dark pixels give a gritty surface."""
    layer = pygame.Surface((TEX, TEX), pygame.SRCALPHA)
    for _ in range(count):
        x, y = rng.randrange(TEX), rng.randrange(TEX)
        a = rng.randint(10, strength)
        layer.set_at((x, y), (255, 255, 255, a) if rng.random() < 0.45 else (0, 0, 0, a + 10))
    s.blit(layer, (0, 0))


def _stone(rng):
    s = pygame.Surface((TEX, TEX))
    s.fill((26, 28, 40))
    y = 0
    base = (112, 116, 134)
    while y < TEX:
        rh = min(rng.choice((14, 16, 18, 20)), TEX - y)
        if TEX - y - rh < 10:
            rh = TEX - y
        x = -rng.randrange(0, 18)
        while x < TEX:
            bw = rng.randint(18, 30)
            col = _scale(base, rng.uniform(0.8, 1.12))
            col = (col[0], col[1], min(255, col[2] + rng.randint(-6, 8)))
            _wrap_rect(s, col, x + 1, y + 1, bw - 1, rh - 1)
            # bevel: light from the top-left sells the depth of each block
            _wrap_rect(s, _scale(col, 1.22), x + 1, y + 1, bw - 1, 1)
            _wrap_rect(s, _scale(col, 1.12), x + 1, y + 1, 1, rh - 1)
            _wrap_rect(s, _scale(col, 0.72), x + 1, y + rh - 1, bw - 1, 1)
            x += bw
        y += rh
    for _ in range(3):
        x, y = rng.randrange(8, 56), rng.randrange(4, 50)
        pts = [(x, y)]
        for _k in range(rng.randint(3, 5)):
            x += rng.randint(-4, 4)
            y += rng.randint(2, 6)
            pts.append((x, y))
        pygame.draw.lines(s, (30, 32, 44), False, pts, 1)
    _speckle(s, rng, 520, 60)
    return s


def _brick(rng):
    s = pygame.Surface((TEX, TEX))
    s.fill((74, 62, 62))
    palette = [(150, 72, 56), (132, 62, 52), (164, 88, 64), (120, 58, 52), (140, 78, 60)]
    for row in range(8):
        off = 0 if row % 2 == 0 else -8
        for i in range(5):
            x = off + i * 16
            col = _scale(rng.choice(palette), rng.uniform(0.88, 1.1))
            _wrap_rect(s, col, x + 1, row * 8 + 1, 15, 7)
            _wrap_rect(s, _scale(col, 1.2), x + 1, row * 8 + 1, 15, 1)
            _wrap_rect(s, _scale(col, 0.7), x + 1, row * 8 + 7, 15, 1)
    # soot darkens the top, like torches burned here for centuries
    soot = pygame.Surface((TEX, 18), pygame.SRCALPHA)
    for yy in range(18):
        soot.fill((0, 0, 0, int(80 * (1 - yy / 18))), (0, yy, TEX, 1))
    s.blit(soot, (0, 0))
    _speckle(s, rng, 380, 55)
    return s


def _moss(rng):
    s = _stone(rng)
    s.fill((70, 86, 80), special_flags=pygame.BLEND_RGB_MULT)
    s.fill((10, 22, 8), special_flags=pygame.BLEND_RGB_ADD)
    layer = pygame.Surface((TEX, TEX), pygame.SRCALPHA)
    for _ in range(70):
        # moss clings to the top and bottom edges of the wall
        y = rng.choice((rng.randrange(0, 22), rng.randrange(44, 64), rng.randrange(64)))
        x = rng.randrange(TEX)
        r = rng.randint(2, 6)
        col = (rng.randint(50, 90), rng.randint(120, 170), rng.randint(46, 70), rng.randint(70, 140))
        pygame.draw.circle(layer, col, (x, y), r)
        pygame.draw.circle(layer, col, (x - TEX, y), r)
        pygame.draw.circle(layer, col, (x + TEX, y), r)
    for _ in range(6):
        x = rng.randrange(TEX)
        y = rng.randrange(0, 20)
        pygame.draw.line(layer, (70, 140, 60, 120), (x, y), (x, y + rng.randint(8, 24)), 1)
    s.blit(layer, (0, 0))
    _speckle(s, rng, 200, 50)
    return s


class Textures:
    """Wall textures pre-darkened at LEVELS brightness steps, plus 1-pixel column views."""

    def __init__(self, seed: int = 5):
        rng = random.Random(seed)
        bases = [_stone(rng), _brick(rng), _moss(rng)]
        self.surf: list[list[pygame.Surface]] = []
        self.cols: list[list[list[pygame.Surface]]] = []
        cold, warm = (0.72, 0.82, 1.0), (1.0, 0.92, 0.78)
        for tex in bases:
            surfs, colsets = [], []
            for lv in range(LEVELS):
                b = lv / (LEVELS - 1)
                tint = tuple((cold[i] + (warm[i] - cold[i]) * b) * b for i in range(3))
                s = tex.convert()
                s.fill(tuple(int(255 * t) for t in tint), special_flags=pygame.BLEND_RGB_MULT)
                fog = tuple(int(c * (1 - b)) for c in FOG)
                s.fill(fog, special_flags=pygame.BLEND_RGB_ADD)
                surfs.append(s)
                colsets.append([s.subsurface((x, 0, 1, TEX)) for x in range(TEX)])
            self.surf.append(surfs)
            self.cols.append(colsets)


# --------------------------------------------------------------------------- sprites


class _Painter:
    """Supersampled canvas so hand-drawn sprites come out smooth."""

    def __init__(self, w, h, ss=3):
        self.w, self.h, self.ss = w, h, ss
        self.surf = pygame.Surface((w * ss, h * ss), pygame.SRCALPHA)

    def poly(self, col, pts):
        pygame.draw.polygon(self.surf, col, [(x * self.ss, y * self.ss) for x, y in pts])

    def line(self, col, a, b, w):
        pygame.draw.line(self.surf, col, (a[0] * self.ss, a[1] * self.ss), (b[0] * self.ss, b[1] * self.ss),
                         max(1, round(w * self.ss)))

    def circle(self, col, c, r, width=0):
        pygame.draw.circle(self.surf, col, (c[0] * self.ss, c[1] * self.ss), r * self.ss, width * self.ss)

    def arc(self, col, rect, a0, a1, width):
        r = tuple(v * self.ss for v in rect)
        pygame.draw.arc(self.surf, col, r, a0, a1, max(1, round(width * self.ss)))

    def done(self):
        return pygame.transform.smoothscale(self.surf, (self.w, self.h))


def make_crystal(color, big=False):
    w, h = 48, 64
    p = _Painter(w, h)
    c = color
    light = tuple(min(255, int(v * 0.45 + 140)) for v in c)
    mid = c
    dark = tuple(int(v * 0.55) for v in c)
    deep = tuple(int(v * 0.32) for v in c)
    top, ul, ur, ll, lr, bot = (24, 2), (8, 20), (40, 20), (12, 46), (36, 46), (24, 62)
    mt, mb = (24, 22), (24, 42)
    p.poly(deep, [top, ul, ll, bot, lr, ur])
    p.poly(light, [top, ul, mt, (24, 10)])
    p.poly(mid, [top, mt, ur])
    p.poly(dark, [ul, mt, mb, ll])
    p.poly(mid, [mt, ur, lr, mb])
    p.poly(light, [mt, (30, 28), (30, 40), mb, (18, 34)])
    p.poly(deep, [ll, mb, bot])
    p.poly(dark, [mb, lr, bot])
    p.line((255, 255, 255, 230), (16, 22), (16, 34), 1.6)
    p.line((255, 255, 255, 180), (26, 8), (31, 15), 1.4)
    if big:
        p.line((255, 255, 255, 120), (24, 2), (24, 62), 0.8)
    for pts in ([top, ul, ll, bot, lr, ur, top],):
        for a, b in zip(pts, pts[1:], strict=False):
            p.line((*light, 255), a, b, 1.2)
    return p.done()


def make_glow(color, size=64):
    s = pygame.Surface((size, size))
    s.fill((0, 0, 0))
    r = size // 2
    for i in range(r, 0, -1):
        t = i / r
        k = (1 - t) ** 2.2
        pygame.draw.circle(s, tuple(int(ch * k) for ch in color), (r, r), i)
    return s


def make_portal_frames(n=10):
    """A glowing archway with a swirling core; frames rotate the swirl."""
    w, h = 72, 96
    frames = []
    for i in range(n):
        p = _Painter(w, h, 2)
        cx, cy = w / 2, h / 2 + 2
        rx, ry = 28, 42
        # soft inner light
        for k in range(10, 0, -1):
            t = k / 10
            col = (int(20 + 90 * (1 - t)), int(40 + 150 * (1 - t)), int(90 + 150 * (1 - t)), 255)
            pygame.draw.ellipse(p.surf, col, ((cx - rx * t) * 2, (cy - ry * t) * 2, rx * t * 4, ry * t * 4))
        ph = i / n * math.tau
        # swirl arms
        for arm in range(3):
            a0 = ph + arm * math.tau / 3
            pts = []
            for k in range(14):
                tt = k / 13
                ang = a0 + tt * 3.2
                rad = 0.15 + 0.8 * tt
                pts.append((cx + math.cos(ang) * rx * rad, cy + math.sin(ang) * ry * rad))
            for a, b in zip(pts, pts[1:], strict=False):
                p.line((220, 250, 255, 220), a, b, 2.2)
        # frame: outer arch ring with a pulsing rim
        pulse = 0.5 + 0.5 * math.sin(ph)
        rim = (int(120 + 100 * pulse), int(200 + 40 * pulse), 255, 255)
        p.arc(rim, (cx - rx - 3, cy - ry - 3, rx * 2 + 6, ry * 2 + 6), 0, math.tau, 3.2)
        p.arc((60, 90, 200, 255), (cx - rx - 6, cy - ry - 6, rx * 2 + 12, ry * 2 + 12), 0, math.tau, 2)
        img = p.done()
        frames.append(img)
    return frames


# --------------------------------------------------------------------------- caster


class Caster:
    """Renders the first-person view into an internal low-resolution surface."""

    def __init__(self, w=320, h=180, fov=1.2):
        self.w, self.h = w, h
        self.tan = math.tan(fov / 2)
        self.camx = [(2 * x + 1) / w - 1 for x in range(w)]
        self.hs = h * 1.0                       # wall pixel height at distance 1
        self.zbuf = [1e9] * w
        self.tex = Textures()
        self.pad = 10
        self.view = pygame.Surface((w, h))
        self._bg: dict[int, pygame.Surface] = {}
        self._bg_buf = pygame.Surface((w, h + self.pad * 2))
        self._vig = self._make_vignette()
        self.crystal_src = [make_crystal((70, 214, 255)), make_crystal((255, 196, 70), True)]
        self.crystal_glow = [make_glow((30, 110, 150)), make_glow((150, 100, 20))]
        self.portal = make_portal_frames()
        self.portal_glow = make_glow((70, 110, 190))
        self.lut_x: list[int] = []
        self.lut_y: list[int] = []
        self.maxd = 8.0

    def _make_vignette(self):
        w, h = self.w, self.h
        small = pygame.Surface((w // 4, h // 4))
        cx, cy = small.get_width() / 2, small.get_height() / 2
        small.fill((97, 97, 97))
        steps = 24
        for i in range(steps, 0, -1):
            t = i / steps
            k = int(255 * (1 - 0.62 * max(0.0, (t - 0.5) * 2) ** 1.4))
            pygame.draw.ellipse(small, (k, k, k), (cx - cx * t * 1.5, cy - cy * t * 1.5, cx * t * 3, cy * t * 3))
        return pygame.transform.smoothscale(small, (w, h)).convert()

    # -- lighting tables ---------------------------------------------------
    def set_light(self, radius: float) -> None:
        """Distance -> brightness level tables for this frame (walls on x and y faces)."""
        self.maxd = radius
        n = int(radius * LUT_RES) + 2
        top = LEVELS - 1
        lx, ly = [], []
        for i in range(n):
            k = 1 - i / LUT_RES / radius
            b = k ** 1.7 if k > 0 else 0.0
            lx.append(int(b * top + 0.5))
            ly.append(int(b * 0.74 * top + 0.5))
        self.lut_x, self.lut_y = lx, ly

    def _background(self, radius: float) -> pygame.Surface:
        """Floor and ceiling gradient that darkens with distance; cached per light radius step."""
        key = int(radius * 6)
        strip = self._bg.get(key)
        if strip is None:
            H = self.h + self.pad * 2
            hz = H / 2
            strip = pygame.Surface((1, H))
            floor_c, ceil_c = (58, 52, 64), (36, 40, 62)
            for y in range(H):
                dy = abs(y + 0.5 - hz)
                d = self.hs * 0.5 / dy if dy > 0.5 else 99
                k = max(0.0, 1 - d / (key / 6)) ** 1.3
                base = floor_c if y > hz else ceil_c
                warm = (1.0, 0.92, 0.8)
                col = tuple(int(base[i] * k * (0.8 + 0.2 * warm[i]) + FOG[i] * (1 - k)) for i in range(3))
                strip.set_at((0, y), col)
            if len(self._bg) > 60:
                self._bg.clear()
            self._bg[key] = strip
        return strip

    # -- projection helper -------------------------------------------------
    def project(self, px, py, ang, x, y, v):
        """World point (x, y, height v in 0..1) -> internal view coords, or None if behind the camera."""
        dirx, diry = math.cos(ang), math.sin(ang)
        planex, planey = -diry * self.tan, dirx * self.tan
        dx, dy = x - px, y - py
        det = 1.0 / (planex * diry - dirx * planey)
        tx = det * (diry * dx - dirx * dy)
        ty = det * (-planey * dx + planex * dy)
        if ty < 0.1:
            return None
        sx = self.w / 2 * (1 + tx / ty / self.tan)
        return sx, self.h / 2 + self.hs * (0.5 - v) / ty, ty

    # -- frame -------------------------------------------------------------
    def render(self, grid, gw, px, py, ang, radius, bob, sprites, motes, time):
        """Draw the full view. ``sprites`` is a list of (kind, x, y, bright_min, lift) tuples."""
        view = self.view
        w, h = self.w, self.h
        hz = h // 2 + int(bob)
        strip = self._background(radius)
        bg_h = h + self.pad * 2
        pygame.transform.scale(strip, (w, bg_h), self._bg_buf)
        view.blit(self._bg_buf, (0, hz - bg_h // 2))
        self.set_light(radius)
        lutx, luty = self.lut_x, self.lut_y
        nlut = len(lutx)
        dirx, diry = math.cos(ang), math.sin(ang)
        planex, planey = -diry * self.tan, dirx * self.tan
        imx, imy = int(px), int(py)
        fx, fy = px - imx, py - imy
        maxd = radius
        hs = self.hs
        cols = self.tex.cols
        surfs = self.tex.surf
        zbuf = self.zbuf
        blits = []
        add = blits.append
        scale = pygame.transform.scale
        camx = self.camx
        for x in range(w):
            c = camx[x]
            rdx = dirx + planex * c
            rdy = diry + planey * c
            mx, my = imx, imy
            if rdx == 0.0:
                rdx = 1e-9
            if rdy == 0.0:
                rdy = 1e-9
            ddx = abs(1.0 / rdx)
            ddy = abs(1.0 / rdy)
            if rdx < 0:
                stepx = -1
                sdx = fx * ddx
            else:
                stepx = 1
                sdx = (1.0 - fx) * ddx
            if rdy < 0:
                stepy = -1
                sdy = fy * ddy
            else:
                stepy = 1
                sdy = (1.0 - fy) * ddy
            hit = 0
            while True:
                if sdx < sdy:
                    d = sdx
                    sdx += ddx
                    mx += stepx
                    side = 0
                else:
                    d = sdy
                    sdy += ddy
                    my += stepy
                    side = 1
                if d > maxd:
                    break
                hit = grid[my * gw + mx]
                if hit:
                    break
            if not hit:
                zbuf[x] = 1e9
                continue
            zbuf[x] = d
            idx = int(d * LUT_RES)
            if idx >= nlut:
                continue
            lv = luty[idx] if side else lutx[idx]
            if lv <= 0:
                continue
            if side == 0:
                wx = py + d * rdy
                if rdx > 0:
                    wx = 1.0 - (wx - math.floor(wx))
                else:
                    wx -= math.floor(wx)
            else:
                wx = px + d * rdx
                if rdy < 0:
                    wx = 1.0 - (wx - math.floor(wx))
                else:
                    wx -= math.floor(wx)
            tx = int(wx * TEX)
            lh = int(hs / d)
            top = hz - (lh >> 1)
            bot = top + lh
            if lh <= 1400:
                # blit clips the overflow for us, so very close walls stay perfectly aligned
                add((scale(cols[hit - 1][lv][tx], (1, lh)), (x, top)))
            else:
                y0 = 0 if top < 0 else top
                y1 = h if bot > h else bot
                t0 = (y0 - top) * TEX // lh
                t1 = ((y1 - top) * TEX + lh - 1) // lh
                if t1 <= t0:
                    t1 = t0 + 1
                if t1 > TEX:
                    t1 = TEX
                sub = surfs[hit - 1][lv].subsurface((tx, t0, 1, t1 - t0))
                add((scale(sub, (1, y1 - y0)), (x, y0)))
        view.blits(blits, False)
        self._draw_sprites(view, px, py, ang, radius, hz, sprites, time)
        self._draw_motes(view, px, py, ang, radius, hz, motes)
        view.blit(self._vig, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        return view

    # -- sprites -----------------------------------------------------------
    def _draw_sprites(self, view, px, py, ang, radius, hz, sprites, time):
        if not sprites:
            return
        dirx, diry = math.cos(ang), math.sin(ang)
        planex, planey = -diry * self.tan, dirx * self.tan
        det = 1.0 / (planex * diry - dirx * planey)
        w, h = self.w, self.h
        items = []
        for spr in sprites:
            kind, x, y, bmin, lift = spr
            dx, dy = x - px, y - py
            ty = det * (-planey * dx + planex * dy)
            if ty < 0.12:
                continue
            tx = det * (diry * dx - dirx * dy)
            items.append((ty, tx, kind, bmin, lift))
        items.sort(reverse=True)
        zbuf = self.zbuf
        for ty, tx, kind, bmin, lift in items:
            sx = int(w / 2 * (1 + tx / ty / self.tan))
            if kind == 2:
                vh, aspect = 0.86, 0.75
                src = self.portal[int(time * 12) % len(self.portal)]
                glow, gsrc = 2.1, self.portal_glow
            else:
                vh, aspect = 0.36, 0.75
                src = self.crystal_src[kind]
                glow, gsrc = 2.6, self.crystal_glow[kind]
            ph = max(2, int(self.hs * vh / ty))
            pw = max(2, int(ph * aspect))
            # sprite bottom sits on `lift` above the floor
            bottom = hz + self.hs * (0.5 - lift) / ty
            top = int(bottom - ph)
            left = sx - pw // 2
            gw_ = int(pw * glow)
            gh_ = int(ph * glow * 0.9)
            gl = sx - gw_ // 2
            gt = int(top + ph / 2 - gh_ / 2)
            # visibility runs against the wall depth buffer
            x0, x1 = max(0, gl), min(w, gl + gw_)
            if x1 <= x0:
                continue
            runs = []
            start = None
            for xx in range(x0, x1):
                if zbuf[xx] > ty:
                    if start is None:
                        start = xx
                elif start is not None:
                    runs.append((start, xx))
                    start = None
            if start is not None:
                runs.append((start, x1))
            if not runs:
                continue
            fade = 1.0 - ty / (radius * 1.9)
            bright = max(bmin, fade) if fade > 0 or bmin > 0 else 0.0
            if bright <= 0.02:
                continue
            img = pygame.transform.scale(src, (pw, ph))
            m = int(255 * min(1.0, bright))
            if m < 250:
                img.fill((m, m, m), special_flags=pygame.BLEND_RGB_MULT)
            g = pygame.transform.scale(gsrc, (gw_, gh_))
            gm = int(255 * min(1.0, bright) * (0.8 + 0.2 * math.sin(time * 5 + sx)))
            g.fill((gm, gm, gm), special_flags=pygame.BLEND_RGB_MULT)
            for r0, r1 in runs:
                view.set_clip((r0, 0, r1 - r0, h))
                view.blit(g, (gl, gt), special_flags=pygame.BLEND_RGB_ADD)
                if kind == 2:
                    view.blit(img, (left, top), special_flags=pygame.BLEND_RGB_ADD)
                else:
                    view.blit(img, (left, top))
            view.set_clip(None)

    def _draw_motes(self, view, px, py, ang, radius, hz, motes):
        """Dust specks floating in the lantern light, depth-tested against walls."""
        dirx, diry = math.cos(ang), math.sin(ang)
        planex, planey = -diry * self.tan, dirx * self.tan
        det = 1.0 / (planex * diry - dirx * planey)
        zbuf = self.zbuf
        w, h = self.w, self.h
        for m in motes:
            dx, dy, mv = m[0] - px, m[1] - py, m[2]
            ty = det * (-planey * dx + planex * dy)
            if ty < 0.15 or ty > radius:
                continue
            tx = det * (diry * dx - dirx * dy)
            sx = int(w / 2 * (1 + tx / ty / self.tan))
            if sx < 0 or sx >= w or zbuf[sx] < ty:
                continue
            sy = int(hz + self.hs * (0.5 - mv) / ty)
            if sy < 0 or sy >= h:
                continue
            k = int(150 * (1 - ty / radius))
            size = 2 if ty < 1.6 else 1
            view.fill((k, int(k * 0.9), int(k * 0.7)), (sx, sy, size, size), special_flags=pygame.BLEND_RGB_ADD)

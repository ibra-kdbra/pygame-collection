"""Procedural art for Dune Runner: the fox, rock spires, cacti, drones and scenery.

All sprites are drawn at 3x and smooth-scaled once, then served from the cache.
"""

from __future__ import annotations

import math
import random

import pygame

from ...gfx import draw

SS = 3
FOX_W, FOX_H = 112, 92          # canvas of a fox frame; paws touch y = 88
FOX_FEET = 88
FOX_SCALE = 1.25                # frames are rendered slightly larger than the canvas
OUT_W, OUT_H = int(FOX_W * FOX_SCALE), int(FOX_H * FOX_SCALE)
RUN_FRAMES = 6

ORANGE = (236, 142, 62)
ORANGE_DARK = (196, 104, 48)
CREAM = (252, 226, 180)
SOCK = (74, 42, 40)
TEAL = (40, 205, 200)
OUTLINE = (44, 22, 40)


def _poly(s, color, pts, outline=None, width=2):
    pts = [(x * SS, y * SS) for x, y in pts]
    pygame.draw.polygon(s, color, pts)
    if outline:
        pygame.draw.polygon(s, outline, pts, max(1, int(width * SS)))


def _leg(s, hip, a1, a2, color, sock=SOCK, w=6.0):
    kx, ky = hip[0] + math.sin(a1) * 12, hip[1] + math.cos(a1) * 12
    fx, fy = kx + math.sin(a2) * 12, ky + math.cos(a2) * 12
    pygame.draw.line(s, color, (hip[0] * SS, hip[1] * SS), (kx * SS, ky * SS), int(w * SS))
    pygame.draw.circle(s, color, (kx * SS, ky * SS), w * SS / 2)
    pygame.draw.line(s, sock, (kx * SS, ky * SS), (fx * SS, fy * SS), int((w - 0.6) * SS))
    pygame.draw.circle(s, sock, (fx * SS, fy * SS), (w + 0.6) * SS / 2)


def _fox_frame(pose: str, i: int) -> pygame.Surface:
    s = pygame.Surface((FOX_W * SS, FOX_H * SS), pygame.SRCALPHA)
    phase = i / RUN_FRAMES * math.tau
    duck = pose == "duck"
    jump = pose == "jump"
    bob = 0.0 if jump else 1.6 * math.sin(phase * 2 + 0.4)
    wag = math.sin(phase + 1.0) * 3.0

    # hips and body centre depend on the pose
    if duck:
        hip_b, hip_f, cy = (38, 77), (68, 77), 71 + bob * 0.4
        legs = [(0.55 * math.sin(phase), 0.0), (0.55 * math.sin(phase + math.pi), 0.0)]
    elif jump:
        hip_b, hip_f, cy = (40, 64), (66, 64), 54
    else:
        hip_b, hip_f, cy = (40, 64), (66, 64), 56 + bob
    # far legs first (slightly darker)
    far = (ORANGE_DARK[0] - 30, ORANGE_DARK[1] - 24, ORANGE_DARK[2] - 14)
    if jump:
        _leg(s, hip_b, -0.9, -1.7, far)
        _leg(s, hip_f, 1.2, 0.3, far)
    elif duck:
        _leg(s, (hip_b[0] + 3, hip_b[1]), legs[1][0], legs[1][0] * 0.6, far, w=5.5)
        _leg(s, (hip_f[0] + 3, hip_f[1]), legs[0][0], legs[0][0] * 0.6, far, w=5.5)
    else:
        for hip, off in ((hip_b, math.pi * 0.5), (hip_f, math.pi * 1.5)):
            a1 = 0.85 * math.sin(phase + off)
            lift = max(0.0, math.cos(phase + off))
            _leg(s, (hip[0] + 3, hip[1] + bob), a1, a1 - 1.0 * lift, far)

    # tail: a bushy leaf shape trailing behind, with a cream tip
    if duck:
        base, end = (30, cy + 1), (4, cy - 4 + wag * 0.4)
    elif jump:
        base, end = (31, cy - 3), (6, cy - 20)
    else:
        base, end = (31, cy - 3), (6, cy - 13 + wag)
    ang = math.atan2(end[1] - base[1], end[0] - base[0])
    length = math.hypot(end[0] - base[0], end[1] - base[1])
    tail = []
    for k in range(24):
        t = k / 24 * math.tau
        lx = length / 2 * (1 + math.cos(t))
        ly = 7.5 * math.sin(t) * (1 + 0.35 * math.cos(t - 0.6))
        tail.append((base[0] + lx * math.cos(ang) - ly * math.sin(ang), base[1] + lx * math.sin(ang) + ly * math.cos(ang)))
    _poly(s, ORANGE, tail, OUTLINE, 1.2)
    tip = (base[0] + math.cos(ang) * (length - 5), base[1] + math.sin(ang) * (length - 5))
    pygame.draw.circle(s, CREAM, (tip[0] * SS, tip[1] * SS), 6.5 * SS)
    pygame.draw.circle(s, OUTLINE, (tip[0] * SS, tip[1] * SS), 6.5 * SS, int(1.2 * SS))

    # body
    body = pygame.Rect((28 - (3 if duck else 0)) * SS, (cy - (9 if duck else 12)) * SS,
                       (48 + (6 if duck else 0)) * SS, (18 if duck else 24) * SS)
    pygame.draw.ellipse(s, ORANGE, body)
    belly = pygame.Rect(body.x + 7 * SS, body.centery, body.w - 14 * SS, body.h // 2 - SS)
    pygame.draw.ellipse(s, CREAM, belly)
    pygame.draw.ellipse(s, OUTLINE, body, int(1.4 * SS))

    # near legs
    if jump:
        _leg(s, (hip_b[0] + 3, hip_b[1]), -0.7, -1.5, ORANGE_DARK)
        _leg(s, (hip_f[0] + 3, hip_f[1]), 1.0, 0.1, ORANGE_DARK)
    elif duck:
        _leg(s, hip_b, legs[0][0], legs[0][0] * 0.6, ORANGE_DARK, w=5.5)
        _leg(s, hip_f, legs[1][0], legs[1][0] * 0.6, ORANGE_DARK, w=5.5)
    else:
        for hip, off in ((hip_b, 0.0), (hip_f, math.pi)):
            a1 = 0.85 * math.sin(phase + off)
            lift = max(0.0, math.cos(phase + off))
            _leg(s, (hip[0], hip[1] + bob), a1, a1 - 1.0 * lift, ORANGE_DARK)

    # head position first, so the scarf can wrap the neck
    if duck:
        hx, hy = 88, cy - 2
    else:
        hx, hy = 84, cy - 12
    fl = 3 * math.sin(phase + 0.5) if not jump else -2
    collar = [(hx - 12, hy + 7), (hx + 5, hy + 11), (hx + 3, hy + 19), (hx - 14, hy + 15)]
    flow = [(hx - 10, hy + 9), (hx - 28, hy + 8 + fl), (hx - 44, hy + 3 + fl * 1.6), (hx - 30, hy + 16 + fl * 0.6),
            (hx - 12, hy + 17)]
    _poly(s, TEAL, flow, (16, 98, 110), 1.0)
    _poly(s, (60, 226, 214), collar, (16, 98, 110), 1.0)
    pygame.draw.circle(s, ORANGE, (hx * SS, hy * SS), 12 * SS)
    snout = [(hx + 6, hy - 4), (hx + 24, hy + 4), (hx + 8, hy + 10)]
    _poly(s, ORANGE, snout)
    cheek = [(hx - 2, hy + 6), (hx + 10, hy + 10), (hx + 2, hy + 14)]
    _poly(s, CREAM, cheek)
    pygame.draw.circle(s, OUTLINE, (hx * SS, hy * SS), 12 * SS, int(1.4 * SS))
    pygame.draw.circle(s, SOCK, ((hx + 24) * SS, (hy + 4) * SS), 2.8 * SS)
    # ears (laid back when ducking or jumping)
    back = 7 if jump else 0
    for ex, tipx in ((hx - 8, hx - 10 - back), (hx + 2, hx + 6 - back * 1.3)):
        if duck:                                  # ears flat against the head
            ear = [(ex, hy - 9), (ex - 18, hy - 15), (ex + 10, hy - 8)]
            _poly(s, ORANGE, ear, OUTLINE, 1.2)
            _poly(s, SOCK, [(ex - 18, hy - 15), (ex - 11, hy - 14), (ex - 13, hy - 10)])
            continue
        ear = [(ex, hy - 8), (tipx, hy - 28), (ex + 12, hy - 8)]
        _poly(s, ORANGE, ear, OUTLINE, 1.2)
        inner = [(ex + 3, hy - 9), (tipx + 1, hy - 23), (ex + 9, hy - 9)]
        _poly(s, (255, 178, 160), inner)
        tip = [(tipx - 1, hy - 28), (tipx + 4, hy - 20), (tipx + 5, hy - 27)]
        _poly(s, SOCK, tip)
    # eye
    ex, ey = hx + 7, hy - 3
    pygame.draw.circle(s, (28, 18, 38), (ex * SS, ey * SS), 2.7 * SS)
    pygame.draw.circle(s, (255, 255, 255), ((ex + 0.9) * SS, (ey - 1) * SS), 0.9 * SS)
    return pygame.transform.smoothscale(s, (OUT_W, OUT_H))


def fox_frame(pose: str, i: int = 0) -> pygame.Surface:
    n = RUN_FRAMES if pose != "jump" else 1
    i %= n
    return draw.cached(("dr_fox", pose, i), lambda: _fox_frame(pose, i))


def fox_scaled(pose: str, i: int, height: int) -> pygame.Surface:
    """Fox frame scaled so the canvas is ``height`` px tall (thumbnail use)."""
    height = max(6, int(height))
    return draw.cached(("dr_fox_s", pose, i % RUN_FRAMES, height),
                       lambda: pygame.transform.smoothscale(fox_frame(pose, i), (max(4, int(OUT_W * height / OUT_H)), height)))


# --------------------------------------------------------------------------- obstacles


def _spire_sprite(w: int, h: int, n: int, seed: int) -> pygame.Surface:
    rnd = random.Random(seed)
    s = pygame.Surface(((w + 8) * SS, (h + 8) * SS), pygame.SRCALPHA)
    spires = []
    if n == 1:
        spires.append((w / 2, 0, w, h))
    else:
        for k in range(n):
            sw = w / n * rnd.uniform(0.95, 1.25)
            sh = h * (1.0 if k == n // 2 else rnd.uniform(0.62, 0.84))
            spires.append((w / n * (k + 0.5), h - sh, sw, sh))
    rock_l, rock_r, rock_o = (238, 138, 112), (170, 76, 90), (60, 26, 50)
    for cx, top, sw, sh in sorted(spires, key=lambda t: t[3]):
        x0, x1 = cx - sw / 2 + 4, cx + sw / 2 + 4
        ap = (cx + 4 + rnd.uniform(-sw * 0.08, sw * 0.08), top + 4)
        bottom = h + 4
        jag = rnd.uniform(0.2, 0.4)
        left = [(x0, bottom), (x0 + sw * 0.06, top + sh * 0.62), (x0 + sw * (0.2 + jag * 0.2), top + sh * 0.4), ap,
                (ap[0], bottom)]
        right = [ap, (x1 - sw * 0.18, top + sh * 0.42), (x1 - sw * 0.04, top + sh * 0.7), (x1, bottom), (ap[0], bottom)]
        _poly(s, rock_l, left)
        _poly(s, rock_r, right)
        _poly(s, rock_o, left + right[1:3], None)
        _poly(s, rock_l, left)
        _poly(s, rock_r, right)
        # sharp ridge highlight and outline
        pygame.draw.line(s, (255, 214, 190), (ap[0] * SS, ap[1] * SS), ((x0 + sw * 0.1) * SS, (top + sh * 0.7) * SS),
                         2 * SS)
        outline = left[:4] + right[1:4]
        pygame.draw.lines(s, rock_o, False, [(x * SS, y * SS) for x, y in outline], int(2 * SS))
    return pygame.transform.smoothscale(s, (w + 8, h + 8))


def _cactus_sprite(w: int, h: int, arms: int) -> pygame.Surface:
    s = pygame.Surface(((w + 8) * SS, (h + 8) * SS), pygame.SRCALPHA)
    light, dark, out = (66, 188, 140), (34, 124, 100), (12, 54, 56)
    cx = (w + 8) / 2
    tw = 15 if arms else 13

    def limb(x0, y0, x1, y1, th):
        r = pygame.Rect(min(x0, x1) * SS, min(y0, y1) * SS, (abs(x1 - x0) + th) * SS, (abs(y1 - y0) + th) * SS)
        return r

    trunk = pygame.Rect((cx - tw / 2) * SS, 4 * SS, tw * SS, h * SS)
    shapes = [trunk]
    if arms:
        # two elbows: an upper arm each side at different heights
        for side, ay in ((-1, h * 0.46), (1, h * 0.3)):
            horiz = pygame.Rect((cx + (side * (w / 2 - 6)) - 6) * SS if side > 0 else 4 * SS, (ay + 4) * SS,
                                (w / 2 - 6 + 4) * SS, 9 * SS)
            if side < 0:
                horiz.right = int((cx - tw / 2 + 4) * SS)
            else:
                horiz.left = int((cx + tw / 2 - 4) * SS)
            up = pygame.Rect(horiz.x if side < 0 else horiz.right - 9 * SS, (ay - h * 0.2) * SS, 9 * SS,
                             (h * 0.2 + 9 + 4) * SS)
            shapes += [horiz, up]
    for r in shapes:
        pygame.draw.rect(s, out, r.inflate(3 * SS, 3 * SS), border_radius=7 * SS)
    for r in shapes:
        pygame.draw.rect(s, dark, r, border_radius=6 * SS)
        pygame.draw.rect(s, light, (r.x, r.y, max(2, r.w * 2 // 3), r.h), border_radius=6 * SS)
    for r in shapes[:1]:
        for k in (-0.22, 0.12):
            x = r.centerx + k * r.w
            pygame.draw.line(s, dark, (x, r.y + 7 * SS), (x, r.bottom - 5 * SS), SS)
    pygame.draw.circle(s, (255, 132, 190), (cx * SS, 5 * SS), 4 * SS)
    pygame.draw.circle(s, (255, 226, 240), (cx * SS, 5 * SS), 1.8 * SS)
    return pygame.transform.smoothscale(s, (w + 8, h + 8))


# kind -> (sprite factory, hitbox inset left/right/top as fractions)
OBSTACLES = {
    "spire_s": dict(w=34, h=58, make=lambda: _spire_sprite(34, 58, 1, 1), inset=(0.22, 0.22, 0.14)),
    "spire_t": dict(w=40, h=92, make=lambda: _spire_sprite(40, 92, 1, 2), inset=(0.24, 0.24, 0.10)),
    "spire_2": dict(w=84, h=70, make=lambda: _spire_sprite(84, 70, 2, 3), inset=(0.14, 0.14, 0.16)),
    "spire_3": dict(w=122, h=64, make=lambda: _spire_sprite(122, 64, 3, 4), inset=(0.1, 0.1, 0.2)),
    "cactus_s": dict(w=28, h=64, make=lambda: _cactus_sprite(28, 64, 0), inset=(0.14, 0.14, 0.04)),
    "cactus_a": dict(w=56, h=84, make=lambda: _cactus_sprite(56, 84, 2), inset=(0.1, 0.1, 0.04)),
}


def obstacle(kind: str) -> pygame.Surface:
    return draw.cached(("dr_obs", kind), OBSTACLES[kind]["make"])


# --------------------------------------------------------------------------- drone


def drone(low: bool = False) -> pygame.Surface:
    """A hover drone facing left (towards the player). Rotors are drawn live.

    The high drone (blue, red eye) is ducked; the low skimmer (amber, toothed belly) is jumped.
    """
    def make():
        w, h = 96, 60
        s = pygame.Surface((w * SS, h * SS), pygame.SRCALPHA)
        body = pygame.Rect(14 * SS, 24 * SS, 68 * SS, 26 * SS)
        top, bot = ((214, 150, 90), (112, 62, 56)) if low else ((112, 128, 196), (44, 52, 108))
        pygame.draw.ellipse(s, (26, 30, 62) if not low else (48, 24, 28), body.inflate(4 * SS, 4 * SS))
        s.blit(pygame.transform.smoothscale(draw.gradient_round_rect((68, 26), 13, top, bot), body.size), body)
        pygame.draw.line(s, (255, 226, 190) if low else (200, 214, 255), (30 * SS, 27 * SS), (70 * SS, 27 * SS), 2 * SS)
        pygame.draw.rect(s, (18, 22, 50), (40 * SS, 38 * SS, 26 * SS, 4 * SS), border_radius=2 * SS)
        pygame.draw.line(s, (60, 70, 130), (48 * SS, 24 * SS), (48 * SS, 14 * SS), 3 * SS)
        eye = (255, 190, 70) if low else (255, 82, 98)
        pygame.draw.circle(s, eye, (22 * SS, 37 * SS), 8 * SS)
        pygame.draw.circle(s, (16, 10, 24), (22 * SS, 37 * SS), 5.5 * SS)
        pygame.draw.circle(s, (255, 235, 170) if low else (255, 150, 160), (22 * SS, 37 * SS), 3 * SS)
        pygame.draw.circle(s, (255, 255, 255), (20.6 * SS, 35.5 * SS), 1.2 * SS)
        # tail fin and thruster
        pygame.draw.polygon(s, (70, 82, 150) if not low else (150, 90, 70),
                            [(78 * SS, 30 * SS), (92 * SS, 22 * SS), (88 * SS, 42 * SS)])
        if low:
            # sharp teeth under the belly: this one skims the sand, so you hop it
            for x in (28, 40, 52, 64):
                pygame.draw.polygon(s, (60, 30, 34), [((x - 5) * SS, 48 * SS), ((x + 5) * SS, 48 * SS),
                                                      (x * SS, 58 * SS)])
        else:
            pygame.draw.polygon(s, (255, 178, 90), [(40 * SS, 52 * SS), (56 * SS, 52 * SS), (48 * SS, 62 * SS)])
        return pygame.transform.smoothscale(s, (w, h))

    return draw.cached(("dr_drone_low" if low else "dr_drone",), make)


def pit(width: int) -> pygame.Surface:
    """A dark sinkhole in the sand: a lit lip, then a trench fading to black."""
    width = max(32, int(width) // 16 * 16)
    depth = 84

    def make():
        s = pygame.Surface((width, depth), pygame.SRCALPHA)
        slope = min(width * 0.2, 34)
        for y in range(depth):
            k = y / (depth - 1)
            e = min(1.0, k * 1.8) ** 0.8                     # shaded sand at the rim, dark lower down
            c = (int(176 - 154 * e), int(112 - 100 * e), int(96 - 70 * e))
            inset = int(slope * k)
            pygame.draw.line(s, (*c, 255), (inset, y), (width - 1 - inset, y))
            if inset:                                        # sloping sand walls, the far one sunlit
                pygame.draw.line(s, (214, 150, 110, 255), (0, y), (inset, y))
                pygame.draw.line(s, (150, 92, 82, 255), (width - 1 - inset, y), (width - 1, y))
        pygame.draw.line(s, (255, 214, 170, 200), (0, 2), (width - 1, 2), 3)         # sunlit far lip
        pygame.draw.line(s, (255, 240, 220, 150), (6, 0), (width - 7, 0), 2)
        for x in range(10, width - 10, 22):                                          # crumbling edge
            pygame.draw.line(s, (20, 10, 24, 255), (x, 3), (x + 6, 12), 2)
        return s

    return draw.cached(("dr_pit", width), make)


DRONE_W, DRONE_H = 96, 60


# --------------------------------------------------------------------------- scenery


def dune_mask(kind: str, width: int) -> pygame.Surface:
    """Tileable white silhouette (tinted at runtime)."""
    def make():
        rnd = random.Random({"far": 4, "mid": 8}[kind])
        h = {"far": 210, "mid": 120}[kind]
        ss = 2
        s = pygame.Surface((width * ss, h * ss), pygame.SRCALPHA)
        base, amp = {"far": (0.62, 0.26), "mid": (0.5, 0.3)}[kind]
        ks = [(1, rnd.uniform(0, 6.28), 0.6), (2, rnd.uniform(0, 6.28), 0.32), (3, rnd.uniform(0, 6.28), 0.2)]
        pts = [(0, h * ss)]
        for x in range(0, width + 1, 8):
            v = sum(a * math.sin(k * math.tau * x / width + p) for k, p, a in ks)
            pts.append((x * ss, h * (base - amp * v) * ss))
        pts.append((width * ss, h * ss))
        pygame.draw.polygon(s, (255, 255, 255, 255), pts)
        if kind == "far":              # flat-topped buttes on the horizon
            for bx, bw, bh in ((0.12, 90, 70), (0.37, 60, 100), (0.41, 40, 60), (0.72, 120, 80), (0.9, 54, 66)):
                x = int(width * bx)
                pygame.draw.rect(s, (255, 255, 255, 255), (x * ss, (h - bh - 40) * ss, bw * ss, (bh + 44) * ss))
                pygame.draw.polygon(s, (255, 255, 255, 255), [(x * ss, (h - bh - 40) * ss), ((x + 8) * ss, (h - bh - 52) * ss),
                                                              ((x + bw - 8) * ss, (h - bh - 52) * ss),
                                                              ((x + bw) * ss, (h - bh - 40) * ss)])
        return pygame.transform.smoothscale(s, (width, h))

    return draw.cached(("dr_dune", kind, width), make)


def ground_texture(width: int, height: int) -> pygame.Surface:
    """Opaque grey-scale sand strip with pebbles and ripples; multiplied by a colour at runtime."""
    def make():
        rnd = random.Random(21)
        s = pygame.Surface((width, height))
        s.blit(draw.vgradient((width, height), (255, 255, 255), (168, 168, 176)), (0, 0))
        pygame.draw.line(s, (255, 255, 255), (0, 0), (width, 0), 3)
        for _ in range(26):                      # soft ripples
            x, y = rnd.randrange(width), rnd.randrange(14, height - 10)
            ln = rnd.randint(40, 130)
            for dx in range(ln):
                yy = y + int(2 * math.sin(dx / 14.0))
                s.set_at(((x + dx) % width, yy), (214, 214, 220))
        for _ in range(60):                      # pebbles
            x, y = rnd.randrange(width), rnd.randrange(10, height - 6)
            r = rnd.randint(1, 3)
            pygame.draw.ellipse(s, (120, 120, 132), (x, y, r * 2 + 2, r + 1))
            pygame.draw.line(s, (255, 255, 255), (x + 1, y), (x + r * 2, y), 1)
        # fade the right edge back into the left so the strip tiles
        return s

    return draw.cached(("dr_ground", width, height), make)


def cloud_streak(kind: int) -> pygame.Surface:
    def make():
        w, h = 180 + kind * 50, 22
        s = pygame.Surface((w * 2, h * 2), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (255, 255, 255, 46), (0, 12, w * 2, 22))
        pygame.draw.ellipse(s, (255, 255, 255, 54), (w // 4, 4, w * 3 // 2, 20))
        pygame.draw.ellipse(s, (255, 255, 255, 60), (w // 2, 0, w, 14))
        return pygame.transform.smoothscale(s, (w, h))

    return draw.cached(("dr_cloud", kind), make)


def shadow(width: int) -> pygame.Surface:
    """Soft contact shadow under things standing or hovering over the sand."""
    width = max(8, int(width) // 4 * 4)

    def make():
        s = pygame.Surface((width, max(4, width // 5)), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (30, 14, 40, 90), s.get_rect())
        return s

    return draw.cached(("dr_shadow", width), make)

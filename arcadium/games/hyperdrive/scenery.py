"""Hyperdrive backdrop: sector palettes, gradient sky, retro sun, mountain ridges and the tilted horizon."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...gfx import draw, theme

# name, sky top, sky horizon, ground, grid, rail, sun (top, bottom), obstacle colours, ship accent, orb
PALETTES = [
    dict(name="Neon dusk", top=(20, 8, 52), horizon=(170, 44, 130), ground=(12, 7, 30), grid=(255, 84, 190),
         rail=(90, 210, 255), sun=((255, 214, 96), (255, 64, 150)), obs=((70, 200, 255), (255, 90, 190), (150, 110, 255)),
         accent=(90, 220, 255), orb=(255, 226, 120)),
    dict(name="Emerald void", top=(3, 20, 32), horizon=(22, 160, 136), ground=(3, 13, 20), grid=(70, 255, 180),
         rail=(60, 170, 255), sun=((205, 255, 150), (40, 210, 170)), obs=((255, 190, 70), (40, 220, 200), (180, 240, 90)),
         accent=(255, 196, 80), orb=(255, 244, 170)),
    dict(name="Solar flare", top=(38, 8, 22), horizon=(255, 120, 44), ground=(24, 8, 14), grid=(255, 170, 70),
         rail=(255, 76, 76), sun=((255, 244, 170), (255, 90, 44)), obs=((255, 84, 84), (255, 170, 60), (190, 100, 255)),
         accent=(255, 240, 220), orb=(120, 240, 255)),
    dict(name="Ice storm", top=(8, 18, 54), horizon=(120, 176, 255), ground=(7, 11, 34), grid=(160, 226, 255),
         rail=(130, 150, 255), sun=((236, 248, 255), (110, 170, 255)), obs=((230, 240, 255), (110, 140, 255),
                                                                            (255, 110, 190)),
         accent=(255, 120, 200), orb=(255, 238, 130)),
    dict(name="Violet abyss", top=(12, 4, 38), horizon=(120, 54, 230), ground=(8, 4, 26), grid=(176, 116, 255),
         rail=(255, 92, 206), sun=((255, 126, 236), (120, 64, 255)), obs=((190, 245, 90), (255, 110, 200),
                                                                         (110, 200, 255)),
         accent=(190, 245, 90), orb=(255, 232, 120)),
]
COLOR_KEYS = ("top", "horizon", "ground", "grid", "rail", "accent", "orb")


def mix_palette(a: dict, b: dict, t: float) -> dict:
    """Blend two palettes; cheap enough to run every frame during a sector change."""
    out = dict(b)
    for k in COLOR_KEYS:
        out[k] = theme.mix(a[k], b[k], t)
    out["obs"] = tuple(theme.mix(a["obs"][i], b["obs"][i], t) for i in range(3))
    out["name"] = b["name"] if t > 0.5 else a["name"]
    return out


class Scenery:
    def __init__(self):
        self._suns: dict[int, pygame.Surface] = {}
        rnd = random.Random(11)
        self.stars = [(rnd.random() * WIDTH, rnd.random(), rnd.random() * 6.28) for _ in range(60)]
        self.ridges = [self._ridge(rnd, 26, 70), self._ridge(rnd, 38, 38)]
        for i in range(len(PALETTES)):
            self._sun(i)

    # -- pre-rendered pieces ---------------------------------------------------
    @staticmethod
    def _ridge(rnd, n, amp):
        """Periodic jagged heights across one screen width: (x, height)."""
        hs = [rnd.random() ** 1.3 for _ in range(n)]
        hs[-1] = hs[0]
        return [(i * WIDTH / (n - 1), h * amp) for i, h in enumerate(hs)]

    def _sun(self, idx: int) -> pygame.Surface:
        s = self._suns.get(idx)
        if s is None:
            pal = PALETTES[idx]
            r, halo = 92, 170
            size = halo * 2
            s = pygame.Surface((size, size), pygame.SRCALPHA)
            for i in range(12, 0, -1):          # soft halo as stacked translucent discs
                k = i / 12
                pygame.draw.circle(s, (*pal["sun"][1], int(5 + 34 * (1 - k) ** 2)), (halo, halo), int(r + (halo - r) * k))
            disc = pygame.Surface((2 * r, 2 * r), pygame.SRCALPHA)
            disc.blit(draw.vgradient((2 * r, 2 * r), pal["sun"][0], pal["sun"][1]), (0, 0))
            mask = pygame.Surface((2 * r, 2 * r), pygame.SRCALPHA)
            pygame.draw.circle(mask, (255, 255, 255, 255), (r, r), r)
            disc.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            # horizontal slits in the lower half give the classic striped sun
            y = r + 6
            gap = 3
            while y < 2 * r:
                disc.fill((0, 0, 0, 0), (0, y, 2 * r, gap))
                y += gap + 9
                gap += 1
            s.blit(disc, (halo - r, halo - r))
            self._suns[idx] = s
        return s

    # -- per-frame drawing --------------------------------------------------------
    def horizon(self, r3d):
        """Screen-space line (y at x=0, slope) of the true horizon, including camera roll."""
        cam = r3d.camera
        fx, fz = math.sin(cam.yaw), math.cos(cam.yaw)
        rx, rz = fz, -fx
        px, py, pz = cam.pos
        k = 4000.0
        a = r3d.project((px + (fx + rx) * k, py, pz + (fz + rz) * k))
        b = r3d.project((px + (fx - rx) * k, py, pz + (fz - rz) * k))
        if a is None or b is None or abs(a[0] - b[0]) < 1:
            hy = r3d.horizon_y()
            return hy, 0.0
        slope = (a[1] - b[1]) / (a[0] - b[0])
        return b[1] - slope * b[0], slope

    def draw(self, surf, r3d, pal, idx_from, idx_to, mix, shipx, t):
        y0, slope = self.horizon(r3d)
        hy_c = int(y0 + slope * WIDTH / 2)
        hy_top = max(0, min(HEIGHT, int(max(y0, y0 + slope * WIDTH)) + 2))
        # sky gradient in bands, brighter towards the horizon
        top, hor = pal["top"], pal["horizon"]
        bands = 60
        span = max(1, hy_top)
        step = span / bands
        for i in range(bands):
            k = ((i + 0.5) / bands) ** 1.9
            c = (int(top[0] + (hor[0] - top[0]) * k), int(top[1] + (hor[1] - top[1]) * k),
                 int(top[2] + (hor[2] - top[2]) * k))
            surf.fill(c, (0, int(i * step), WIDTH, int(step) + 2))
        # stars fade in near the top of the sky
        for x, ky, ph in self.stars:
            y = ky * hy_c * 0.75
            v = int((90 + 90 * math.sin(t * 2 + ph)) * (1 - ky * 0.9))
            if v > 12:
                surf.fill((v, v, min(255, v + 40)), (x, y, 2, 2))
        # sun, cross-fading between the old and new sector's palette
        sx = WIDTH / 2 - shipx * 5
        sy = hy_c - 30
        for idx, alpha in ((idx_from, 255 * (1 - mix)), (idx_to, 255 * mix)):
            if alpha < 4:
                continue
            sun = self._sun(idx)
            sun.set_alpha(int(alpha))
            surf.blit(sun, (sx - sun.get_width() / 2, sy - sun.get_height() / 2))
        # ridges sit on the horizon and slide slightly against the ship's lateral motion
        ground = pal["ground"]
        far = theme.mix(ground, pal["horizon"], 0.3)
        near = theme.mix(ground, pal["horizon"], 0.1)
        for ridge, col, par in ((self.ridges[0], far, 4.0), (self.ridges[1], near, 9.0)):
            off = (-shipx * par) % WIDTH
            for shift in (off - WIDTH, off):
                pts = [(x + shift, y0 + slope * (x + shift) + 2 - h) for x, h in ridge]
                pts += [(pts[-1][0], y0 + slope * pts[-1][0] + 6), (pts[0][0], y0 + slope * pts[0][0] + 6)]
                pygame.draw.polygon(surf, col, pts)
        # ground: a few parallel tilted bands fade from the horizon glow into the dark floor
        glow = theme.mix(ground, pal["horizon"], 0.42)
        offs = (0, 5, 12, 22, 36, 56, 84, 124)
        for i, o in enumerate(offs):
            k = i / (len(offs) - 1)
            c = theme.mix(glow, ground, k ** 0.7)
            yl, yr = y0 + o - slope * 80, y0 + slope * (WIDTH + 80) + o
            pygame.draw.polygon(surf, c, [(-80, yl), (WIDTH + 80, yr), (WIDTH + 80, HEIGHT + 4), (-80, HEIGHT + 4)])
        return y0, slope

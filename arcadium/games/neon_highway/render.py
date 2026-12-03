"""Segment-projection road renderer for Neon Highway.

The road is a list of short segments. Each frame the visible ones are
projected from the camera (near to far, tracking the highest point already
covered so hills hide what is behind them), then painted far to near with
their roadside sprites. Distant segments are merged in groups to save calls.
"""

from __future__ import annotations

import math
import random

import pygame

from . import art
from .track import LANES, RUMBLE, ROAD, SEG

W, H = 640, 360
HALF_W = W / 2
HORIZON = 150
CAM_H = 1000.0
FOV_DEPTH = 0.84                  # 1 / tan(fov / 2)
PLAYER_Z = CAM_H * FOV_DEPTH      # distance of the car in front of the camera
HY = H * 0.5 * 1.04               # vertical pixels per projected unit
DRAW = 190                        # segments rendered ahead
STRIDE_STEPS = ((60, 1), (120, 2), (DRAW, 4))
CAR_W = 560.0                     # car width in world units
LOG_STEP = math.log(1.1)

# world width (units) and design aspect of each roadside sprite
PROP_W = {"palm": 1000, "post": 440, "sign": 1300, "sign2": 1300, "chev_l": 760, "chev_r": 760, "pylon": 260,
          "gate": ROAD * 2.5}


def _fog_table(pal):
    """Colours for every group index with distance haze applied, built once per palette."""
    haze_g = tuple(int(c * 0.55) for c in pal.haze)
    haze_r = tuple(int(c * 0.8) for c in pal.haze)
    rows = []
    groups = len(range(0, 60)) + 30 + 18
    for g in range(groups + 2):
        t = min(1.0, (g / groups) ** 1.35) * 0.92
        mixc = art._mix
        _shade = art._shade
        rows.append((
            mixc(pal.ground[0], haze_g, t), mixc(pal.ground[1], haze_g, t),
            mixc(pal.rumble[0], haze_r, t), mixc(pal.rumble[1], haze_r, t),
            mixc(pal.road[0], haze_r, t), mixc(pal.road[1], haze_r, t),
            mixc(pal.lane, haze_r, t),
            mixc(pal.accent[0], haze_r, t),
            mixc(_shade(pal.accent[0], 0.42), haze_g, t),
        ))
    return rows


class Renderer:
    def __init__(self):
        self.view = pygame.Surface((W, H))
        self.pal = None
        self.sky = None
        self.fog = []
        self.src: dict = {}
        self.cache: dict = {}
        self.player_imgs: dict = {}
        self.car_src: dict = {}
        self._vig = self._make_vignette()
        self._pool = None
        self._prepared = None
        self.rng = random.Random(7)
        self._build_cars()

    # ------------------------------------------------------------------ assets
    def _make_vignette(self):
        small = pygame.Surface((W // 8, H // 8))
        small.fill((120, 120, 120))
        cx, cy = small.get_width() / 2, small.get_height() / 2
        for i in range(20, 0, -1):
            t = i / 20
            k = int(255 - 135 * max(0.0, (t - 0.35) / 0.65) ** 1.3)
            pygame.draw.ellipse(small, (k, k, k), (cx - cx * t * 1.5, cy - cy * t * 1.5, cx * t * 3, cy * t * 3))
        return pygame.transform.smoothscale(small, (W, H))

    def _build_cars(self) -> None:
        for i, (body, trim) in enumerate(art.CAR_COLORS):
            self.car_src[i] = art.car_sprite(body, trim)
        self.car_src[art.TRUCK] = art.truck_sprite()
        pw = int(W * 0.29)
        for lean in (-1, 0, 1):
            for brake in (False, True):
                img = art.car_sprite(art.PLAYER_BODY[0], art.PLAYER_BODY[1], lean, brake, player=True)
                self.player_imgs[(lean, brake)] = pygame.transform.smoothscale(
                    img, (pw, int(img.get_height() * pw / img.get_width())))
        glow = pygame.Surface((300, 70))
        for i in range(14, 0, -1):
            t = i / 14
            k = int(110 * (1 - t) ** 1.6)
            pygame.draw.ellipse(glow, (k, int(k * 0.55), k), (150 - 150 * t, 35 - 35 * t, 300 * t, 70 * t))
        self._pool = glow

    def prepare(self, pal):
        """Generator that builds a palette's assets one piece per step (so a stage change never hitches).

        Call ``next`` once per frame until it is exhausted, then :meth:`commit`.
        """
        out = {"pal": pal, "sky": art.build_sky(pal, W, H, HORIZON, self.rng), "fog": _fog_table(pal)}
        yield
        a, b = pal.accent
        src = {}
        makers = (
            ("palm", lambda: art.palm(a, b)), ("post", lambda: art.post(a, b)),
            ("sign", lambda: art.sign(a, b, 0)), ("sign2", lambda: art.sign(b, a, 1)),
            ("chev_r", lambda: art.chevron(a, b, True)), ("chev_l", lambda: art.chevron(a, b, False)),
            ("pylon", art.pylon), ("gate", lambda: art.gate(a, b, "Checkpoint")),
            ("gate_end", lambda: art.gate(b, a, "Finish", True)),
        )
        for key, make in makers:
            src[key] = make()
            yield
        out["src"] = src
        self._prepared = out

    def commit(self) -> None:
        out = self._prepared
        self.pal, self.sky, self.fog, self.src = out["pal"], out["sky"], out["fog"], out["src"]
        self.cache.clear()
        self._prepared = None

    def set_palette(self, pal) -> None:
        """Build and apply a palette immediately (used at start-up)."""
        for _ in self.prepare(pal):
            pass
        self.commit()

    def _sprite(self, key, width):
        """Cached copy of a sprite scaled to ``width`` pixels (geometric size buckets keep the cache small)."""
        b = int(math.log(max(2, width)) / LOG_STEP)
        full = (key, b)
        img = self.cache.get(full)
        if img is None:
            w = max(2, int(math.exp(b * LOG_STEP)))
            src = self.src.get(key) or self.car_src[key]
            h = max(1, int(src.get_height() * w / src.get_width()))
            img = pygame.transform.smoothscale(src, (w, h)) if w < 360 else pygame.transform.scale(src, (w, h))
            self.cache[full] = img
        return img

    # ------------------------------------------------------------------ frame
    def render(self, track, pos, px, scroll, cars, player, final_gate):
        """Draw one frame. ``cars`` are (z, x, kind) tuples, ``player`` is (lean, braking, bounce, blink)."""
        view = self.view
        n_total = track.n
        curve, ys = track.curve, track.y
        props = track.props
        fog = self.fog
        bg, sun, mount, city = self.sky
        view.blit(bg, (0, 0))
        so = scroll
        for layer, fac, y in ((sun, 0.05, HORIZON - sun.get_height() + 30), (mount, 0.3, HORIZON - mount.get_height() + 4),
                              (city, 0.65, HORIZON - city.get_height() + 4)):
            off = int(so * fac) % W
            view.blit(layer, (-off, y))
            view.blit(layer, (W - off, y))
        base = int(pos // SEG)
        base_pct = (pos - base * SEG) / SEG
        # camera follows the car's elevation
        front = pos + PLAYER_Z
        fi = int(front // SEG)
        fp = (front - fi * SEG) / SEG
        y_a, y_b = ys[fi % n_total], ys[(fi + 1) % n_total]
        cam_y = CAM_H + y_a + (y_b - y_a) * fp
        cam_x = px * ROAD

        # ---- project visible groups near -> far
        vis = []
        x = 0.0
        dx = -base_pct * curve[base % n_total]
        maxy = H
        nseg = 0
        gi = 0
        limit_i = 0
        step_table = STRIDE_STEPS
        stride = 1
        horizon = HORIZON
        while nseg < DRAW:
            while nseg >= step_table[limit_i][0]:
                limit_i += 1
            stride = step_table[limit_i][1]
            idx0 = base + nseg
            x1 = x
            for k in range(stride):
                x += dx
                dx += curve[(idx0 + k) % n_total]
            nseg += stride
            cz1 = idx0 * SEG - pos
            cz2 = cz1 + stride * SEG
            if cz1 <= FOV_DEPTH:
                gi += 1
                continue
            s1 = FOV_DEPTH / cz1
            s2 = FOV_DEPTH / cz2
            ya = ys[idx0 % n_total]
            yb = ys[(idx0 + stride) % n_total]
            sy1 = horizon + s1 * (cam_y - ya) * HY
            sy2 = horizon + s2 * (cam_y - yb) * HY
            if sy2 >= maxy or sy2 >= sy1:
                gi += 1
                continue
            sx1 = HALF_W + s1 * (x1 - cam_x) * HALF_W
            sx2 = HALF_W + s2 * (x - cam_x) * HALF_W
            w1 = s1 * ROAD * HALF_W
            w2 = s2 * ROAD * HALF_W
            vis.append((gi, idx0, stride, sx1, sy1, w1, sx2, sy2, w2, s1, s2, maxy, nseg - stride))
            maxy = sy1
            gi += 1

        # ---- group lookup for cars: segment offset from the base -> index in `vis`
        by_group: dict[int, list] = {}
        for z, cxp, kind in cars:
            rel = ((z / SEG) - base) % n_total
            if rel >= DRAW or rel < 1:
                continue
            r = int(rel)
            key = r if r < 60 else (60 + (r - 60) // 2 * 2 if r < 120 else 120 + (r - 120) // 4 * 4)
            by_group.setdefault(key, []).append((rel, cxp, kind))

        fill = view.fill
        poly = pygame.draw.polygon
        # base ground colour out to the horizon
        fill(fog[min(len(fog) - 1, gi)][0] if fog else (0, 0, 0), (0, horizon - 1, W, H - horizon + 1))
        draw_lane = LANES > 1
        for g, idx0, stride, sx1, sy1, w1, sx2, sy2, w2, s1, s2, clip, noff in reversed(vis):
            f = fog[g]
            band = (idx0 // RUMBLE) & 1
            iy1, iy2 = int(sy1), int(sy2)
            fill(f[band], (0, iy2, W, iy1 - iy2 + 1))
            if band == 0 and noff < 100:
                fill(f[8], (0, iy2, W, 1))      # grid line across the ground
            a1, a2 = int(sx1), int(sx2)
            iw1, iw2 = int(w1), int(w2)
            if iw1 < 2 and iw2 < 2:
                continue
            # rumble strips, then asphalt on top
            rw1, rw2 = iw1 * 1.14, iw2 * 1.14
            poly(view, f[2 + band], ((a1 - rw1, iy1), (a1 + rw1, iy1), (a2 + rw2, iy2), (a2 - rw2, iy2)))
            poly(view, f[4 + band], ((a1 - iw1, iy1), (a1 + iw1, iy1), (a2 + iw2, iy2), (a2 - iw2, iy2)))
            if band == 0 and draw_lane and iw1 > 5:
                lw1, lw2 = iw1 * 0.022, iw2 * 0.022
                for lane in (-1, 1):
                    o1, o2 = iw1 * lane / LANES, iw2 * lane / LANES
                    poly(view, f[6], ((a1 + o1 - lw1, iy1), (a1 + o1 + lw1, iy1), (a2 + o2 + lw2, iy2),
                                      (a2 + o2 - lw2, iy2)))
            if noff < 90 and iw1 > 8:
                # glowing edge lines on the near road
                ew1, ew2 = iw1 * 0.025, iw2 * 0.025
                for side in (-1, 1):
                    poly(view, f[7], ((a1 + side * iw1 - ew1, iy1), (a1 + side * iw1 + ew1, iy1),
                                      (a2 + side * iw2 + ew2, iy2), (a2 + side * iw2 - ew2, iy2)))
            # roadside sprites on the segments of this group, nearest last
            for k in range(stride - 1, -1, -1):
                seg_i = (idx0 + k) % n_total
                lst = props.get(seg_i)
                if lst:
                    if k:
                        fr = k / stride
                        s, cxs, gy = s1 + (s2 - s1) * fr, a1 + (a2 - a1) * fr, iy1 + (iy2 - iy1) * fr
                    else:
                        s, cxs, gy = s1, a1, iy1
                    for key, off, _solid in lst:
                        k2 = key
                        if key == "sign" and seg_i & 1:
                            k2 = "sign2"
                        elif key == "gate" and seg_i == final_gate:
                            k2 = "gate_end"
                        self._draw_prop(view, k2, cxs + s * off * ROAD * HALF_W, gy, s, clip)
            cl = by_group.get(noff)
            if cl:
                for rel, cxp, kind in sorted(cl, reverse=True):
                    # interpolate screen position inside the group from its segment fraction
                    u = (rel - noff) / stride
                    s = s1 + (s2 - s1) * u
                    cxs = a1 + (a2 - a1) * u + s * cxp * ROAD * HALF_W
                    gy = iy1 + (iy2 - iy1) * u
                    self._draw_car(view, kind, cxs, gy, s, clip)

        # ---- the player's car
        lean, braking, bounce, blink = player
        img = self.player_imgs[(lean, braking)]
        s_p = FOV_DEPTH / PLAYER_Z
        gy = horizon + s_p * CAM_H * HY + bounce
        if blink < 0.5:
            view.blit(self._pool, (W // 2 - 150, int(gy) - 42), special_flags=pygame.BLEND_RGB_ADD)
            view.blit(img, (W // 2 - img.get_width() // 2, int(gy) - img.get_height() + 6))
        view.blit(self._vig, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        return view

    # ------------------------------------------------------------------ sprites
    def _draw_prop(self, view, key, cx, gy, scale, clip):
        wpx = int(scale * PROP_W[key.replace("_end", "")] * HALF_W)
        if wpx < 3 or wpx > 1100:
            return
        img = self._sprite(key, wpx)
        iw, ih = img.get_size()
        x = int(cx - iw / 2)
        y = int(gy - ih)
        if x > W or x + iw < 0:
            return
        cut = int(gy) - int(clip)
        if cut > 0 and key != "gate":
            if cut >= ih:
                return
            view.blit(img, (x, y), (0, 0, iw, ih - cut))
        else:
            view.blit(img, (x, y))

    def _draw_car(self, view, kind, cx, gy, scale, clip):
        wpx = int(scale * CAR_W * HALF_W)
        if wpx < 3:
            return
        img = self._sprite(kind, wpx)
        iw, ih = img.get_size()
        x = int(cx - iw / 2)
        y = int(gy - ih + ih * 0.1)
        if x > W or x + iw < 0:
            return
        cut = int(gy) - int(clip)
        if cut > 0:
            if cut >= ih:
                return
            view.blit(img, (x, y), (0, 0, iw, ih - cut))
        else:
            view.blit(img, (x, y))

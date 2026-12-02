"""Heads-up display, minimap, dialog, shop and title menu drawing for Grove Quest."""

from __future__ import annotations

import math

import pygame

from ...config import HEIGHT, WIDTH
from ...gfx import draw, icons, theme
from ...gfx.text import draw_paragraph, draw_text, draw_vtext
from . import art
from . import world as W

ACCENT = (110, 224, 150)
PANEL = (16, 20, 34)
USABLE = ("sling", "bombs", "cloak")
SLOT = 56
SLOT_RECTS = [pygame.Rect(822 + i * 64, 12, SLOT, SLOT) for i in range(4)]
MAP_RECT = pygame.Rect(1128, 8, 128, 66)

SHOP_ROWS = [
    ("bombs5", "Bomb seeds x5", "Boom in a pouch. Needs the bomb pouch.", 15),
    ("refill", "Healing sap", "Restores every heart.", 12),
    ("heartc", "Heart container", "One more heart, forever.", 90),
]
SHOP_RECT = pygame.Rect(290, 150, 700, 400)


def shop_row_rect(i):
    return pygame.Rect(SHOP_RECT.x + 24, SHOP_RECT.y + 74 + i * 86, SHOP_RECT.w - 48, 76)


TITLE_BTNS = [pygame.Rect(440, 400, 400, 62), pygame.Rect(440, 478, 400, 62)]


def _panel(surf, rect, alpha=235, border=ACCENT):
    draw.shadow(surf, rect, 18, 24, (0, 10), 120)
    draw.round_rect(surf, rect, (*PANEL, alpha), 18, 2, (*border, 200))


# --------------------------------------------------------------------------- HUD bar
_BAR = {}


def _bar():
    s = _BAR.get("bar")
    if s is None:
        s = pygame.Surface((WIDTH, W.HUD_H))
        s.blit(draw.vgradient((WIDTH, W.HUD_H), (26, 32, 46), (12, 14, 24)), (0, 0))
        pygame.draw.line(s, (*ACCENT, 255), (0, W.HUD_H - 2), (WIDTH, W.HUD_H - 2), 2)
        pygame.draw.line(s, (40, 60, 70), (0, W.HUD_H - 4), (WIDTH, W.HUD_H - 4), 1)
        _BAR["bar"] = s
    return s


def draw_hud(g, surf):
    surf.blit(_bar(), (0, 0))
    p = g.player
    # hearts
    n = p.maxhp // 2
    low = p.hp <= 2 and g.state == "play"
    for i in range(n):
        kind = "full" if p.hp >= 2 * i + 2 else ("half" if p.hp == 2 * i + 1 else "empty")
        x = 20 + i * 30
        y = 12
        if g.heart_pulse > 0 and kind != "empty":
            k = 1 + 0.25 * g.heart_pulse * math.sin(g.time * 30 + i)
            sprite = pygame.transform.smoothscale(art.heart_sprite(kind), (int(26 * k), int(26 * k)))
            surf.blit(sprite, (x + 13 - sprite.get_width() / 2, y + 13 - sprite.get_height() / 2))
        else:
            if low and kind != "empty":
                draw.glow(surf, (x + 13, y + 13), 26, (255, 60, 80), 0.5 + 0.4 * math.sin(g.time * 8))
            surf.blit(art.heart_sprite(kind), (x, y))
    # counters
    x = 20
    y = 56
    for name, val, color in (("seed", g.seeds, (170, 240, 130)), ("bombs", g.bombs, (255, 200, 120)),
                             ("key", g.keys, (250, 200, 80))):
        if name == "bombs" and "bombs" not in g.items:
            continue
        if name == "key" and not (g.has_ring or g.keys or g.bosskey):
            continue
        surf.blit(art.item_icon(name, 22), (x, y - 11))
        draw_vtext(surf, str(val), (x + 28, y), 14, color, anchor="midleft", weight=1.0)
        x += 28 + 16 + 14 * max(1, len(str(val))) + 12
    if g.bosskey:
        surf.blit(art.item_icon("bosskey", 22), (x, y - 11))
    # centre: boss bar or place and goal
    cx = 560
    boss = g.boss_active()
    if boss is not None:
        w = 360
        rect = pygame.Rect(cx - w // 2, 40, w, 14)
        draw_vtext(surf, "BLIGHTROOT", (cx, 22), 13, (255, 200, 220), anchor="center", glow=(255, 90, 150), glow_strength=0.4)
        draw.round_rect(surf, rect, (40, 20, 40), 7, 1, (110, 70, 120))
        k = max(0.0, boss.hp / boss.max_hp)
        if k > 0:
            fill = pygame.Rect(rect.x + 2, rect.y + 2, int((w - 4) * k), 10)
            draw.round_rect(surf, fill, (236, 74, 120) if boss.phase < 2 else (255, 120, 70), 5)
        for t in (1 / 3, 2 / 3):
            pygame.draw.line(surf, (255, 230, 240), (rect.x + w * t, rect.y + 1), (rect.x + w * t, rect.bottom - 2), 1)
    else:
        rd = g.room.rd
        draw_vtext(surf, W.REGION_NAMES[rd.region].upper(), (cx, 18), 11, (150, 170, 190), anchor="center")
        draw_vtext(surf, rd.name.upper(), (cx, 38), 17, theme.TEXT, anchor="center", weight=1.0, shadow=True)
        draw_text(surf, g.objective(), (cx, 62), 15, (170, 224, 190), anchor="center", max_width=420)
    # item slots
    inv = g.selected_item()
    for i, rect in enumerate(SLOT_RECTS):
        if i < 3:
            name = USABLE[i]
            have = name in g.items
            sel = have and name == inv
            col = ACCENT if sel else (70, 82, 104)
            draw.round_rect(surf, rect, (30, 38, 54) if have else (20, 24, 36), 12, 2, col if have else (46, 54, 72))
            if sel:
                draw.glow(surf, rect.center, 44, ACCENT, 0.35)
            if have:
                surf.blit(art.item_icon(name, 40), (rect.x + 8, rect.y + 6))
                if name == "bombs":
                    draw_vtext(surf, f"x{g.bombs}", (rect.right - 5, rect.bottom - 5), 11, theme.TEXT, anchor="bottomright",
                               weight=1.0, shadow=True)
            else:
                draw_vtext(surf, "?", rect.center, 16, (60, 70, 92), anchor="center")
            if sel:
                draw_vtext(surf, "K", (rect.x + 6, rect.bottom - 4), 10, ACCENT, anchor="bottomleft", weight=1.0, shadow=True)
        else:
            draw.round_rect(surf, rect, (28, 34, 48) if g.has_ring else (20, 24, 36), 12, 2, (236, 190, 80) if g.has_ring else (46, 54, 72))
            if g.has_ring:
                surf.blit(art.item_icon("keyring", 40), (rect.x + 8, rect.y + 6))
            else:
                draw_vtext(surf, "?", rect.center, 16, (60, 70, 92), anchor="center")
    draw_vtext(surf, "Q  E", (SLOT_RECTS[0].x - 10, 40), 10, (110, 124, 150), anchor="midright")
    draw_minimap(g, surf, MAP_RECT, small=True)


# --------------------------------------------------------------------------- minimap
def _region_dims(region):
    return (4, 4) if region == "over" else (3, 3)


def known_rooms(g, region):
    out = {}
    for rd in W.ROOMS.values():
        if rd.region != region:
            continue
        if rd.id in g.visited:
            out[rd.pos] = (rd, True)
    for rd in W.ROOMS.values():
        if rd.region == region and rd.id in g.visited:
            for s in rd.exits:
                n = W.neighbour(rd.id, s)
                if n and W.ROOMS[n].pos not in out:
                    out[W.ROOMS[n].pos] = (W.ROOMS[n], False)
    return out


def draw_minimap(g, surf, rect, small=False, region=None, big=False):
    region = region or g.room.rd.region
    cols, rows = _region_dims(region)
    gap = 2 if small else 6
    cw = (rect.w - gap * (cols - 1)) / cols
    ch = (rect.h - gap * (rows - 1)) / rows
    known = known_rooms(g, region)
    if small:
        draw.round_rect(surf, rect.inflate(8, 6), (14, 18, 28), 8, 1, (60, 80, 96))
    cur = g.room.rd
    for (gx, gy), (rd, seen) in known.items():
        r = pygame.Rect(int(rect.x + gx * (cw + gap)), int(rect.y + gy * (ch + gap)), int(cw), int(ch))
        if seen:
            col = (82, 150, 100) if rd.region == "over" else (110, 90, 150)
            if g.restored:
                col = (110, 190, 110) if rd.region == "over" else (140, 160, 130)
            pygame.draw.rect(surf, col, r, border_radius=3)
        else:
            pygame.draw.rect(surf, (36, 44, 58), r, 1, border_radius=3)
            if big:
                draw_vtext(surf, "?", r.center, 10, (70, 84, 104), anchor="center")
            continue
        if big:
            draw_text(surf, rd.name, (r.centerx, r.y + 6), 12, (240, 255, 240), anchor="midtop", max_width=r.w - 8, shadow=True)
            _room_icons(g, surf, rd, r)
        if rd.id == cur.id:
            pulse = 0.5 + 0.5 * math.sin(g.time * 6)
            pygame.draw.rect(surf, (255, 255, 255), r, 2, border_radius=3)
            pygame.draw.circle(surf, (255, 240, 150), r.center if not big else (r.centerx, r.bottom - 10), 3 + int(2 * pulse))
        # open exits as small stubs
        if big:
            for s in rd.exits:
                dx, dy = W.DIRS[s]
                if W.neighbour(rd.id, s):
                    pygame.draw.rect(surf, (200, 230, 200), pygame.Rect(r.centerx + dx * (r.w // 2 + 2) - 2, r.centery + dy * (r.h // 2 + 2) - 2, 4, 4))


def _room_icons(g, surf, rd, r):
    x = r.x + 8
    y = r.bottom - 10
    n_open = sum(1 for i in range(len(rd.chests)) if f"c:{rd.id}:{i}" in g.flags)
    if rd.chests and n_open < len(rd.chests):
        pygame.draw.rect(surf, (236, 190, 80), (x, y - 5, 10, 8), border_radius=2)
        pygame.draw.rect(surf, (120, 70, 40), (x, y - 1, 10, 2))
        x += 14
    if any(ch == "M" for row in rd.rows for ch in row):
        pygame.draw.circle(surf, (255, 214, 90), (x + 4, y), 4)
        x += 12
    if rd.warps:
        pygame.draw.polygon(surf, (255, 255, 255), [(x, y - 4), (x + 8, y - 4), (x + 4, y + 3)])
        x += 12
    if rd.id == W.BOSS_ROOM:
        pygame.draw.circle(surf, (255, 90, 120), (x + 4, y), 5)
        draw_vtext(surf, "X", (x + 4, y), 6, (255, 255, 255), anchor="center")


def draw_map_overlay(g, surf):
    draw.dim(surf, 170)
    rect = pygame.Rect(120, 100, 1040, 520)
    _panel(surf, rect)
    draw_vtext(surf, "MAP", (rect.x + 32, rect.y + 28), 18, theme.TEXT, weight=1.1, glow=ACCENT, glow_strength=0.3)
    dun_seen = any(r.region == "dun" for r in (W.ROOMS[i] for i in g.visited if i in W.ROOMS))
    ow = pygame.Rect(rect.x + 40, rect.y + 90, 560 if dun_seen else 960, 380 if dun_seen else 380)
    if not dun_seen:
        ow = pygame.Rect(rect.x + 100, rect.y + 90, 840, 380)
    draw_vtext(surf, W.REGION_NAMES["over"].upper(), (ow.x, ow.y - 22), 11, (150, 180, 160))
    draw_minimap(g, surf, ow, region="over", big=True)
    if dun_seen:
        dn = pygame.Rect(rect.x + 640, rect.y + 90, 360, 240)
        draw_vtext(surf, W.REGION_NAMES["dun"].upper(), (dn.x, dn.y - 22), 11, (180, 160, 210))
        draw_minimap(g, surf, dn, region="dun", big=True)
    draw_text(surf, "Chest = unopened   Coin = shop   Arrow = stairs   Tab / M to close", (rect.centerx, rect.bottom - 26), 15,
              theme.TEXT_DIM, anchor="center")


# --------------------------------------------------------------------------- banner and dialogs
def draw_banner(g, surf):
    title, sub, t, dur = g.banner_data
    if t >= dur:
        return
    a = min(1.0, t / 0.35, (dur - t) / 0.5)
    y = 150 + (1 - min(1.0, t / 0.35)) * -20
    w = 520
    rect = pygame.Rect(0, 0, w, 84 if sub else 64)
    rect.center = (WIDTH // 2, y + 30)
    draw.round_rect(surf, rect, (*PANEL, int(215 * a)), 16, 1, (*ACCENT, int(190 * a)))
    draw_vtext(surf, title.upper(), (rect.centerx, rect.y + (30 if sub else 32)), 22, theme.TEXT, anchor="center", weight=1.1,
               glow=ACCENT, glow_strength=0.35, alpha=int(255 * a))
    if sub:
        draw_text(surf, sub, (rect.centerx, rect.y + 62), 15, (176, 220, 190), anchor="center", alpha=int(255 * a))


def dialog_rect():
    return pygame.Rect(96, 510, 1088, 170)


def draw_dialog(g, surf):
    d = g.dialog
    rect = dialog_rect()
    a = min(1.0, d["t"] * 6)
    off = int((1 - a) * 24)
    r = rect.move(0, off)
    _panel(surf, r, int(240 * a))
    if d.get("title"):
        draw_vtext(surf, d["title"].upper(), (r.x + 32, r.y + 22), 13, ACCENT, weight=1.0)
    txt = d["pages"][d["i"]]
    draw_paragraph(surf, txt, (r.x + 32, r.y + 52, r.w - 64, 90), 23, theme.TEXT, line_height=1.35)
    more = d["i"] < len(d["pages"]) - 1
    pulse = 0.5 + 0.5 * math.sin(g.time * 6)
    hint = "NEXT" if more else "CLOSE"
    draw_vtext(surf, hint, (r.right - 32, r.bottom - 22), 12, (200, 230, 210), anchor="bottomright", alpha=int(140 + 100 * pulse))
    if len(d["pages"]) > 1:
        draw_vtext(surf, f"{d['i'] + 1}/{len(d['pages'])}", (r.x + 32, r.bottom - 22), 11, theme.TEXT_FAINT, anchor="bottomleft")


def draw_shop(g, surf):
    draw.dim(surf, 150)
    _panel(surf, SHOP_RECT)
    surf.blit(art.merchant_sprite(), (SHOP_RECT.x + 24, SHOP_RECT.y - 70))
    draw_vtext(surf, "PEDDLER MOSS", (SHOP_RECT.x + 160, SHOP_RECT.y + 28), 18, theme.TEXT, weight=1.1)
    surf.blit(art.item_icon("seed", 26), (SHOP_RECT.right - 130, SHOP_RECT.y + 14))
    draw_vtext(surf, str(g.seeds), (SHOP_RECT.right - 96, SHOP_RECT.y + 28), 18, (170, 240, 130), anchor="midleft", weight=1.1)
    for i, (key, name, desc, price) in enumerate(SHOP_ROWS):
        r = shop_row_rect(i)
        ok, why = g.shop_available(key)
        sel = i == g.shop_sel
        draw.round_rect(surf, r, (34, 44, 62) if sel else (22, 28, 42), 14, 2, ACCENT if sel else (50, 62, 84))
        icon = {"bombs5": "bombs", "refill": "heart", "heartc": "heart"}[key]
        surf.blit(art.item_icon(icon, 44), (r.x + 14, r.y + 16))
        col = theme.TEXT if ok else (110, 120, 140)
        draw_vtext(surf, name.upper(), (r.x + 76, r.y + 24), 15, col, weight=1.0)
        draw_text(surf, why or desc, (r.x + 76, r.y + 44), 15, (170, 184, 204) if ok else (200, 120, 120))
        surf.blit(art.item_icon("seed", 24), (r.right - 104, r.centery - 12))
        draw_vtext(surf, str(price), (r.right - 72, r.centery), 16, (170, 240, 130) if g.seeds >= price else (240, 120, 120),
                   anchor="midleft", weight=1.1)
    draw_text(surf, "W / S choose  -  Space buy  -  Esc leave", (SHOP_RECT.centerx, SHOP_RECT.bottom - 22), 15, theme.TEXT_DIM,
              anchor="center")


# --------------------------------------------------------------------------- title menu
def draw_title(g, surf):
    draw.dim(surf, 150)
    cx = WIDTH // 2
    t = g.time
    glow = 0.35 + 0.15 * math.sin(t * 2)
    draw_vtext(surf, "GROVE QUEST", (cx, 190), 72, (236, 255, 226), anchor="center", weight=1.25, glow=ACCENT,
               glow_strength=glow + 0.3, shadow=True)
    draw_text(surf, "Heal the grove. Mend the roots. Wake the green.", (cx, 262), 20, (200, 230, 210), anchor="center", shadow=True)
    sv = g.save_summary()
    labels = [("CONTINUE", sv or "No saved adventure yet"), ("NEW GAME", "")]
    for i, r in enumerate(TITLE_BTNS):
        enabled = i == 1 or sv is not None
        sel = i == g.menu_sel
        col = (38, 52, 70) if sel and enabled else (22, 28, 42)
        draw.round_rect(surf, r, (*col, 240), 18, 2, ACCENT if (sel and enabled) else (60, 72, 94))
        if sel and enabled:
            draw.glow(surf, r.center, 180, ACCENT, 0.18)
        title, sub = labels[i]
        if i == 1 and g.confirm_new:
            title, sub = "PRESS AGAIN TO ERASE SAVE", "Starts over from the beginning"
        elif i == 1 and sv is not None:
            sub = "Replaces your saved adventure"
        draw_vtext(surf, title, (r.centerx, r.centery - (8 if sub else 0)), 18, theme.TEXT if enabled else (90, 100, 120), anchor="center",
                   weight=1.1)
        if sub:
            draw_text(surf, sub, (r.centerx, r.centery + 16), 14, (170, 190, 200) if enabled else (90, 100, 120), anchor="center")
    kb = g.input.last_device in ("keyboard", "gamepad")
    draw_text(surf, "W / S choose   -   Space start" if kb else "Tap an option to begin", (cx, HEIGHT - 70), 16, theme.TEXT_DIM, anchor="center")
    icons.draw_icon(surf, "sparkle", (cx - 4, 306), 16, (255, 230, 150))


def draw_item_get(g, surf, ox, oy):
    """The held-up item floating above the warden."""
    p = g.player
    d = g.itemget
    k = min(1.0, d["t"] / 0.4)
    name = d["item"]
    icon = "heart" if name == "heart" else {"seeds30": "seed", "seeds50": "seed"}.get(name, name)
    size = int(70 * (0.5 + 0.5 * k))
    spr = art.item_icon(icon, 40) if icon != "heart" else art.heart_sprite("full", 40)
    spr = pygame.transform.smoothscale(spr, (size, size))
    x, y = p.x + ox, p.y + oy - 96 - 14 * k
    draw.glow(surf, (x, y), 90, (255, 230, 140), 0.55 + 0.2 * math.sin(g.time * 10))
    surf.blit(spr, (x - size / 2, y - size / 2))

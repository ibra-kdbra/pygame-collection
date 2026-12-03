"""On-screen controls for mouse and touch: a floating stick on the left half plus action buttons.

Real multi-touch (FINGER events) is tracked when the platform sends it, so
the stick and a button can be used at once. Without it, the mouse acts as a
single pointer: drag for the stick, click the round buttons.
"""

from __future__ import annotations

import math

import pygame

from ...core.input import Input
from ...gfx import draw, icons
from ...gfx.text import draw_vtext
from . import art
from . import world as W

STICK_R = 74
BTN_ATTACK = (1168, 598, 54)
BTN_ITEM = (1052, 636, 40)
BTN_CYCLE = (1058, 540, 26)
BTN_MAP = (1226, 506, 24)
DEFAULT_STICK = (150, 560)


def _inside(btn, x, y):
    return math.hypot(x - btn[0], y - btn[1]) <= btn[2] + 8


class VirtualPad:
    def __init__(self):
        self.fingers: dict = {}          # id -> [x, y, new]
        self.finger_seen = False
        self.stick_id = None
        self.origin = DEFAULT_STICK
        self.pos = DEFAULT_STICK
        self.axis = (0.0, 0.0)
        self.attack = False              # pressed this frame
        self.item = False
        self.cycle = 0
        self.map = False
        self.clicks: list = []           # taps that landed on nothing, for the HUD / menus
        self.btn_down: set = set()
        self._mouse_prev = False

    # -- raw events
    def handle(self, e) -> None:
        t = e.type
        if t == getattr(pygame, "FINGERDOWN", -1):
            x, y = Input.finger_pos(e)
            self.fingers[e.finger_id] = [x, y, True]
            self.finger_seen = True
        elif t == getattr(pygame, "FINGERMOTION", -1):
            x, y = Input.finger_pos(e)
            f = self.fingers.get(e.finger_id)
            if f:
                f[0], f[1] = x, y
            else:
                self.fingers[e.finger_id] = [x, y, False]
        elif t == getattr(pygame, "FINGERUP", -1):
            self.fingers.pop(e.finger_id, None)

    def reset(self) -> None:
        self.stick_id = None
        self.axis = (0.0, 0.0)
        self.attack = self.item = self.map = False
        self.cycle = 0
        self.btn_down.clear()

    # -- per frame
    def update(self, inp) -> None:
        self.attack = self.item = self.map = False
        self.cycle = 0
        self.clicks = []
        pointers = []
        touch = self.finger_seen and inp.last_device == "touch"
        if touch:
            for fid, f in self.fingers.items():
                pointers.append((fid, f[0], f[1], f[2]))
                f[2] = False
        elif 1 in inp.mouse_held:
            pointers.append(("m", inp.mouse_pos[0], inp.mouse_pos[1], 1 in inp.mouse_pressed))
        if 3 in inp.mouse_pressed:
            self.attack = True
        if inp.wheel:
            self.cycle = -1 if inp.wheel > 0 else 1
        ids = {p[0] for p in pointers}
        if self.stick_id not in ids:
            self.stick_id = None
            self.axis = (0.0, 0.0)
        self.btn_down = set()
        for pid, x, y, new in pointers:
            if pid == self.stick_id:
                dx, dy = x - self.origin[0], y - self.origin[1]
                d = math.hypot(dx, dy)
                if d > STICK_R:
                    # drag the base along so the thumb never runs out of travel
                    k = (d - STICK_R) / d
                    self.origin = (self.origin[0] + dx * k, self.origin[1] + dy * k)
                    dx, dy, d = x - self.origin[0], y - self.origin[1], STICK_R
                self.pos = (x, y)
                self.axis = (dx / STICK_R, dy / STICK_R) if d > 10 else (0.0, 0.0)
                continue
            for name, btn in (("attack", BTN_ATTACK), ("item", BTN_ITEM), ("cycle", BTN_CYCLE), ("map", BTN_MAP)):
                if _inside(btn, x, y):
                    self.btn_down.add(name)
                    if new:
                        if name == "attack":
                            self.attack = True
                        elif name == "item":
                            self.item = True
                        elif name == "cycle":
                            self.cycle = 1
                        else:
                            self.map = True
                    break
            else:
                if new:
                    if y > W.HUD_H and x < 640 and self.stick_id is None:
                        self.stick_id = pid
                        self.origin = (x, y)
                        self.pos = (x, y)
                        self.axis = (0.0, 0.0)
                    else:
                        self.clicks.append((x, y))
                        if x >= 640 and y > W.HUD_H:
                            self.attack = True

    # -- drawing
    def draw(self, surf, g) -> None:
        a = 150
        active = self.stick_id is not None
        ox, oy = self.origin if active else DEFAULT_STICK
        px, py = self.pos if active else DEFAULT_STICK
        base = draw.circle_surface(STICK_R, (255, 255, 255, 34 if not active else 54))
        surf.blit(base, (ox - base.get_width() / 2, oy - base.get_height() / 2))
        draw.circle(surf, (255, 255, 255, 70), (ox, oy), STICK_R, 2)
        knob = draw.circle_surface(30, (255, 255, 255, 120 if active else 70))
        surf.blit(knob, (px - knob.get_width() / 2, py - knob.get_height() / 2))
        self._button(surf, BTN_ATTACK, "attack", (255, 130, 110), "Attack", a)
        self._button(surf, BTN_ITEM, "item", (255, 206, 90), "Item", a)
        self._button(surf, BTN_CYCLE, "cycle", (140, 200, 255), None, a)
        self._button(surf, BTN_MAP, "map", (170, 230, 150), None, a)
        icons.draw_icon(surf, "sword", (BTN_ATTACK[0], BTN_ATTACK[1] - 6), 30, (255, 255, 255))
        icons.draw_icon(surf, "chevron_right", (BTN_CYCLE[0], BTN_CYCLE[1]), 16, (255, 255, 255))
        icons.draw_icon(surf, "grid", (BTN_MAP[0], BTN_MAP[1]), 16, (255, 255, 255))
        it = g.selected_item()
        if it:
            ic = art.item_icon(it, 34)
            surf.blit(ic, (BTN_ITEM[0] - 17, BTN_ITEM[1] - 21))

    def _button(self, surf, btn, name, color, label, a):
        x, y, r = btn
        down = name in self.btn_down
        s = draw.circle_surface(r, (*color, 120 if down else 70))
        surf.blit(s, (x - s.get_width() / 2, y - s.get_height() / 2))
        draw.circle(surf, (*color, 200 if down else a), (x, y), r, 2)
        if label:
            draw_vtext(surf, label, (x, y + r - 12 if name == "attack" else y + r - 8), 9 if name == "item" else 10, (255, 255, 255),
                       anchor="center", weight=1.1, alpha=200)

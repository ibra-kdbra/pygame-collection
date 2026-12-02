"""Touch and mouse controls: on-screen buttons plus pointer steering.

Real touch screens give several fingers at once (``FINGER*`` events), so the
left/right/jump pads work together. A mouse is a single pointer, so it can
also steer: hold the button and the ball rolls toward the cursor, and
pointing well above the ball jumps.
"""

from __future__ import annotations

import pygame

from ...config import HEIGHT, WIDTH
from ...gfx import draw, icons

BTN_R = 46
LEFT = (92, HEIGHT - 84)
RIGHT = (214, HEIGHT - 84)
JUMP = (WIDTH - 104, HEIGHT - 92)
JUMP_R = 58
PAUSE = (WIDTH - 44, 40)
PAUSE_R = 22
STEER_DEAD = 26
STEER_JUMP = 84


class Pad:
    __slots__ = ("name", "pos", "r", "icon", "down", "glow")

    def __init__(self, name, pos, r, icon):
        self.name, self.pos, self.r, self.icon = name, pos, r, icon
        self.down = False
        self.glow = 0.0

    def hit(self, p, slack=10):
        dx, dy = p[0] - self.pos[0], p[1] - self.pos[1]
        r = self.r + slack
        return dx * dx + dy * dy <= r * r


class TouchControls:
    def __init__(self):
        self.fingers: dict = {}
        self.pads = [Pad("left", LEFT, BTN_R, "chevron_left"), Pad("right", RIGHT, BTN_R, "chevron_right"),
                     Pad("jump", JUMP, JUMP_R, "chevron_up")]
        self.pause_pad = Pad("pause", PAUSE, PAUSE_R, "pause")
        self.move = 0.0
        self.jump_held = False
        self.jump_edge = False
        self.steer_active = False
        self._prev_jump = False
        self._prev_pause = False

    def handle(self, event) -> None:
        t = event.type
        if t in (getattr(pygame, "FINGERDOWN", -1), getattr(pygame, "FINGERMOTION", -1)):
            from ...core.input import Input

            self.fingers[event.finger_id] = Input.finger_pos(event)
        elif t == getattr(pygame, "FINGERUP", -1):
            self.fingers.pop(event.finger_id, None)

    def pointers(self, inp) -> list:
        pts = list(self.fingers.values())
        if inp.last_device in ("mouse", "touch") and inp.mouse_down(1):
            pts.append(inp.mouse_pos)
        return pts

    def update(self, inp, dt: float, ball_screen=None) -> bool:
        """Read pointers. Returns True when the pause button was pressed."""
        pts = self.pointers(inp)
        active = inp.last_device in ("mouse", "touch") or bool(self.fingers)
        for pad in self.pads:
            pad.down = active and any(pad.hit(p) for p in pts)
            pad.glow += ((1.0 if pad.down else 0.0) - pad.glow) * min(1.0, dt * 16)
        move = (1.0 if self.pads[1].down else 0.0) - (1.0 if self.pads[0].down else 0.0)
        jump = self.pads[2].down
        # mouse steering: only the primary pointer, and only when it is not on a button
        self.steer_active = False
        if (active and ball_screen is not None and inp.last_device == "mouse" and inp.mouse_down(1)
                and not any(p.hit(inp.mouse_pos) for p in self.pads + [self.pause_pad])):
            self.steer_active = True
            dx = inp.mouse_pos[0] - ball_screen[0]
            dy = ball_screen[1] - inp.mouse_pos[1]
            if abs(dx) > STEER_DEAD:
                move = 1.0 if dx > 0 else -1.0
            jump = jump or dy > STEER_JUMP
        self.move = move
        self.jump_held = jump
        self.jump_edge = jump and not self._prev_jump
        self._prev_jump = jump
        pause_now = active and any(self.pause_pad.hit(p, 6) for p in pts)
        pressed = pause_now and not self._prev_pause and (inp.clicked(1) or bool(self.fingers))
        self._prev_pause = pause_now
        self.pause_pad.glow += ((1.0 if pause_now else 0.0) - self.pause_pad.glow) * min(1.0, dt * 16)
        return pressed

    def draw(self, surf, inp) -> None:
        if inp.last_device not in ("mouse", "touch"):
            return
        for pad in self.pads:
            img = _pad_sprite(pad.r, pad.icon, pad.glow)
            surf.blit(img, img.get_rect(center=pad.pos))
        p = self.pause_pad
        img = _pad_sprite(p.r, p.icon, p.glow, small=True)
        surf.blit(img, img.get_rect(center=p.pos))
        if self.steer_active:
            x, y = inp.mouse_pos
            draw.circle(surf, (255, 255, 255), (x, y), 5, 2)


_PADS: dict = {}


def _pad_sprite(r, icon, glow, small=False):
    g = round(glow * 4)
    key = (r, icon, g, small)
    img = _PADS.get(key)
    if img is None:
        size = r * 2 + 6
        img = pygame.Surface((size, size), pygame.SRCALPHA)
        a = 46 + g * 22
        pygame.draw.circle(img, (12, 14, 30, a + 40), (size / 2, size / 2), r)
        pygame.draw.circle(img, (255, 255, 255, 80 + g * 30), (size / 2, size / 2), r, 2)
        icons.draw_icon(img, icon, (size / 2, size / 2), int(r * (0.8 if small else 0.9)), (240, 244, 255))
        _PADS[key] = img
    return img


def hint_for(device: str) -> str:
    if device == "touch":
        return "Tap a button to start"
    if device == "mouse":
        return "Hold the mouse to roll toward it. Aim above the ball to jump"
    if device == "gamepad":
        return "Move the stick or press A to start"
    return "Press an arrow key or Space to start"


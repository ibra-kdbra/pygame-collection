"""Unified input: keyboard, mouse, touch and gamepad mapped to named actions.

Scenes ask questions such as ``inp.pressed("confirm")`` or ``inp.axis()`` and
never need to know which device the player is holding. ``last_device`` lets the
UI show matching button hints.
"""

from __future__ import annotations

import math

import pygame

# Standard SDL game-controller button ids (stable across Xbox / PlayStation /
# Switch pads thanks to SDL's controller database).
PAD_A, PAD_B, PAD_X, PAD_Y = 0, 1, 2, 3
PAD_BACK, PAD_GUIDE, PAD_START = 4, 5, 6
PAD_LS, PAD_RS, PAD_LB, PAD_RB = 7, 8, 9, 10
PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT = 11, 12, 13, 14

K = pygame
ACTIONS: dict[str, tuple[tuple[int, ...], tuple[int, ...]]] = {
    # action: (keyboard keys, pad buttons)
    "up": ((K.K_UP, K.K_w), (PAD_UP,)),
    "down": ((K.K_DOWN, K.K_s), (PAD_DOWN,)),
    "left": ((K.K_LEFT, K.K_a), (PAD_LEFT,)),
    "right": ((K.K_RIGHT, K.K_d), (PAD_RIGHT,)),
    "confirm": ((K.K_RETURN, K.K_KP_ENTER, K.K_SPACE), (PAD_A,)),
    "back": ((K.K_ESCAPE, K.K_BACKSPACE), (PAD_B,)),
    "pause": ((K.K_ESCAPE, K.K_p), (PAD_START,)),
    "action": ((K.K_SPACE, K.K_z, K.K_j), (PAD_A,)),
    "action2": ((K.K_x, K.K_k, K.K_LSHIFT), (PAD_X,)),
    "action3": ((K.K_c, K.K_l), (PAD_Y,)),
    "restart": ((K.K_r,), (PAD_BACK,)),
    "tab_prev": ((K.K_q, K.K_PAGEUP), (PAD_LB,)),
    "tab_next": ((K.K_e, K.K_PAGEDOWN, K.K_TAB), (PAD_RB,)),
}

STICK_DEADZONE = 0.28
NAV_DELAY = 0.38
NAV_RATE = 0.075
IN_USE = 20.0               # seconds for which a gamepad counts as being played with after it was touched,
PUT_AWAY = 300.0            # and after which it is nobody's any more


class Pad:
    """One gamepad of several. ``seat``: whose it is, counted from 0. It gets the lowest one that is free when somebody first touches
    it: one that only lies there is nobody's, and one that lost its power for a moment comes back to where it was."""

    def __init__(self) -> None:
        self.seat: int | None = None
        self.held: set[int] = set()
        self.axes = [0.0] * 6
        self.touched = -math.inf        # when a button or a stick of it was moved the last time, by ``Input.clock``

    def let_go(self) -> None:
        self.held.clear()
        self.axes = [0.0] * 6


class Input:
    def __init__(self) -> None:
        self.held_keys: set[int] = set()
        self.pressed_keys: set[int] = set()
        self.released_keys: set[int] = set()

        self.mouse_pos = (0, 0)
        self.mouse_rel = (0, 0)
        # Maps a window position onto the 1280x720 frame when SDL does not (the OpenGL window).
        self.map_pos = None
        self.mouse_held: set[int] = set()
        self.mouse_pressed: set[int] = set()
        self.mouse_released: set[int] = set()
        self.mouse_moved = False
        self.wheel = 0
        self.text = ""

        # Every finger on a touch screen, in logical canvas coordinates, keyed by finger id.
        # The mouse fields above only follow the first finger; use these for multi-touch.
        self.touches: dict[int, tuple[float, float]] = {}
        self.touches_started: dict[int, tuple[float, float]] = {}
        self.touches_ended: dict[int, tuple[float, float]] = {}

        # All gamepads together, which is all a game for one needs, and each for itself (see ``seated``), by instance id.
        self.pads: dict[int, Pad] = {}
        self.clock = 0.0
        self.held_pad: set[int] = set()
        self.pressed_pad: set[int] = set()
        self.released_pad: set[int] = set()
        self.axes = [0.0] * 6  # lx, ly, rx, ry, lt, rt
        self._stick_dirs: set[str] = set()
        self._stick_pressed: set[str] = set()

        self.last_device = "keyboard"
        self._controllers: dict[int, object] = {}
        self._joysticks: dict[int, pygame.joystick.JoystickType] = {}
        self._nav_timers: dict[str, float] = {}
        self._nav_fired: set[str] = set()
        self.consumed = False
        self._init_pads()

    # ------------------------------------------------------------------ devices
    def _init_pads(self) -> None:
        self._ctrl = None
        try:
            from pygame._sdl2 import controller as ctrl

            ctrl.init()
            self._ctrl = ctrl
        except Exception:  # noqa: S110 - controllers are optional (web, headless)
            pass
        try:
            pygame.joystick.init()
        except Exception:  # noqa: S110
            pass

    def _add_device(self, index: int) -> None:
        try:
            if self._ctrl and self._ctrl.is_controller(index):
                pad = self._ctrl.Controller(index)
                which = pad.as_joystick().get_instance_id()
                self._controllers[which] = pad
                self._pad(which)
        except Exception:  # noqa: S110
            pass

    def _pad(self, which: int) -> Pad:
        return self.pads.setdefault(which, Pad())

    def _touch(self, pad: Pad) -> None:
        pad.touched = self.clock
        if pad.seat is None:
            taken = {p.seat for p in self.pads.values()}
            pad.seat = next(n for n in range(len(taken) + 1) if n not in taken)

    def _remove_device(self, which: int) -> None:
        """It is gone, and with it whatever was held on it."""
        self._controllers.pop(which, None)
        if self.pads.pop(which, None) is not None:
            self.held_pad = set().union(*(p.held for p in self.pads.values()))
            self._merge_axes()

    def seated(self, seat: int) -> Pad | None:
        """The gamepad of the first player (0), the second (1) and so on."""
        return next((p for p in self.pads.values() if p.seat == seat), None)

    def seat_pads(self) -> None:
        """Whoever comes from the menu sits down anew: the gaps that unplugged gamepads have left are closed, and those that nobody has
        touched for minutes are nobody's. (A match that is started again leaves everybody where they are.)"""
        for p in self.pads.values():
            if self.clock - p.touched > PUT_AWAY:
                p.seat = None
        for n, p in enumerate(sorted((p for p in self.pads.values() if p.seat is not None), key=lambda p: p.seat)):
            p.seat = n

    def in_use(self, which: int) -> bool:
        """Somebody is playing with this gamepad, or was until a moment ago."""
        return which in self.pads and self.clock - self.pads[which].touched < IN_USE

    @property
    def has_gamepad(self) -> bool:
        return bool(self._controllers)

    def rumble(self, low: float, high: float, ms: int, seat: int | None = None) -> None:
        """Shake the gamepads (``low``: the heavy motor, ``high``: the light one, 0..1) for ``ms`` milliseconds, or only the one of
        ``seat`` if somebody is playing with it."""
        if seat is None and self.last_device != "gamepad":
            return
        for which, pad in list(self._controllers.items()):
            if seat is not None and not (self.in_use(which) and self.pads[which].seat == seat):
                continue
            try:
                pad.rumble(max(0.0, min(1.0, low)), max(0.0, min(1.0, high)), int(ms))
            except Exception:  # noqa: S112 - not every pad can rumble
                continue

    # ------------------------------------------------------------------ frame
    def begin_frame(self) -> None:
        self.pressed_keys.clear()
        self.released_keys.clear()
        self.mouse_pressed.clear()
        self.mouse_released.clear()
        self.pressed_pad.clear()
        self.released_pad.clear()
        self._stick_pressed.clear()
        self._nav_fired.clear()
        self.mouse_moved = False
        self.mouse_rel = (0, 0)
        self.wheel = 0
        self.text = ""
        self.touches_started.clear()
        self.touches_ended.clear()
        self.consumed = False

    def end_frame(self, dt: float) -> None:
        """Update key-repeat timers used by :meth:`nav`."""
        self.clock += dt
        for name in ("up", "down", "left", "right"):
            if self.held(name):
                if name in self._nav_timers:
                    self._nav_timers[name] -= dt
                else:
                    self._nav_timers[name] = NAV_DELAY
            else:
                self._nav_timers.pop(name, None)

    def process(self, e: pygame.event.Event) -> None:
        t = e.type
        if t == pygame.KEYDOWN:
            self.held_keys.add(e.key)
            self.pressed_keys.add(e.key)
            self.last_device = "keyboard"
        elif t == pygame.KEYUP:
            self.held_keys.discard(e.key)
            self.released_keys.add(e.key)
        elif t == pygame.TEXTINPUT:
            self.text += e.text
        elif t == pygame.MOUSEMOTION:
            self.mouse_pos = self._pos(e.pos)
            rx, ry = self.mouse_rel
            dx, dy = self._rel(e.rel)
            self.mouse_rel = (rx + dx, ry + dy)
            self.mouse_moved = True
            if not getattr(e, "touch", False) and (abs(e.rel[0]) + abs(e.rel[1]) > 1):
                self.last_device = "mouse"
        elif t == pygame.MOUSEBUTTONDOWN:
            self.mouse_pos = self._pos(e.pos)
            if e.button in (4, 5):  # legacy wheel buttons, handled by MOUSEWHEEL
                return
            self.mouse_held.add(e.button)
            self.mouse_pressed.add(e.button)
            self.last_device = "touch" if getattr(e, "touch", False) else "mouse"
        elif t == pygame.MOUSEBUTTONUP:
            self.mouse_pos = self._pos(e.pos)
            if e.button in (4, 5):
                return
            self.mouse_held.discard(e.button)
            self.mouse_released.add(e.button)
        elif t == pygame.FINGERDOWN:
            pos = self.finger_pos(e)
            self.touches[e.finger_id] = pos
            self.touches_started[e.finger_id] = pos
            self.last_device = "touch"
        elif t == pygame.FINGERMOTION:
            if e.finger_id in self.touches:
                self.touches[e.finger_id] = self.finger_pos(e)
        elif t == pygame.FINGERUP:
            pos = self.finger_pos(e)
            self.touches.pop(e.finger_id, None)
            self.touches_ended[e.finger_id] = pos
        elif t == pygame.MOUSEWHEEL:
            self.wheel += e.y
            self.last_device = "mouse"
        elif t == getattr(pygame, "CONTROLLERDEVICEADDED", -1):
            self._add_device(e.device_index)
        elif t == getattr(pygame, "CONTROLLERDEVICEREMOVED", -1):
            self._remove_device(e.instance_id)
        elif t == getattr(pygame, "CONTROLLERBUTTONDOWN", -1):
            pad = self._pad(getattr(e, "instance_id", 0))
            pad.held.add(e.button)
            self._touch(pad)
            self.held_pad.add(e.button)
            self.pressed_pad.add(e.button)
            self.last_device = "gamepad"
        elif t == getattr(pygame, "CONTROLLERBUTTONUP", -1):
            self._pad(getattr(e, "instance_id", 0)).held.discard(e.button)
            if not any(e.button in p.held for p in self.pads.values()):
                self.held_pad.discard(e.button)
            self.released_pad.add(e.button)
        elif t == getattr(pygame, "CONTROLLERAXISMOTION", -1):
            if 0 <= e.axis < 6:
                pad = self._pad(getattr(e, "instance_id", 0))
                pad.axes[e.axis] = max(-1.0, min(1.0, e.value / 32767))
                if abs(pad.axes[e.axis]) > STICK_DEADZONE:
                    self._touch(pad)
                self._merge_axes()
        elif t in (pygame.WINDOWFOCUSLOST,):
            self.release_all()

    def _merge_axes(self) -> None:
        """Of several gamepads the one whose stick is pushed the furthest counts: one that lies on the table doesn't hold it back."""
        self.axes = [max((p.axes[i] for p in self.pads.values()), key=abs, default=0.0) for i in range(6)]
        self._update_stick()

    def _update_stick(self) -> None:
        lx, ly = self.axes[0], self.axes[1]
        dirs = set()
        if lx < -0.55:
            dirs.add("left")
        elif lx > 0.55:
            dirs.add("right")
        if ly < -0.55:
            dirs.add("up")
        elif ly > 0.55:
            dirs.add("down")
        if max(abs(lx), abs(ly)) > STICK_DEADZONE:
            self.last_device = "gamepad"
        self._stick_pressed |= dirs - self._stick_dirs
        self._stick_dirs = dirs

    def release_all(self) -> None:
        self.held_keys.clear()
        self.mouse_held.clear()
        self.touches.clear()
        self.held_pad.clear()
        self._stick_dirs.clear()
        self.axes = [0.0] * 6
        for pad in self.pads.values():
            pad.let_go()

    # ------------------------------------------------------------------ helpers
    def touch_in(self, rect) -> int | None:
        """Id of a finger currently held inside ``rect``, or None."""
        for fid, (x, y) in self.touches.items():
            if rect.collidepoint(x, y):
                return fid
        return None

    def touch_started_in(self, rect) -> int | None:
        """Id of a finger that touched down inside ``rect`` this frame, or None."""
        for fid, (x, y) in self.touches_started.items():
            if rect.collidepoint(x, y):
                return fid
        return None

    def _pos(self, pos):
        if self.map_pos is None:
            return pos
        x, y = self.map_pos(pos)
        return (round(x), round(y))

    def _rel(self, rel):
        if self.map_pos is None:
            return rel
        ox, oy = self.map_pos((0, 0))
        x, y = self.map_pos(rel)
        return (round(x - ox), round(y - oy))

    @staticmethod
    def finger_pos(event) -> tuple[float, float]:
        """Map a FINGER* event (normalised window coordinates) onto the logical canvas.

        The window may be letterboxed when its aspect ratio differs from
        1280x720, so the bars are taken into account.
        """
        from ..config import HEIGHT, WIDTH

        try:
            ww, wh = pygame.display.get_window_size()
        except pygame.error:
            ww, wh = WIDTH, HEIGHT
        if ww <= 0 or wh <= 0:
            return event.x * WIDTH, event.y * HEIGHT
        k = min(ww / WIDTH, wh / HEIGHT)
        ox, oy = (ww - WIDTH * k) / 2, (wh - HEIGHT * k) / 2
        return (event.x * ww - ox) / k, (event.y * wh - oy) / k

    # ------------------------------------------------------------------ queries
    def pressed(self, action: str) -> bool:
        if self.consumed:
            return False
        keys, pads = ACTIONS[action]
        if any(k in self.pressed_keys for k in keys) or any(b in self.pressed_pad for b in pads):
            return True
        return action in self._stick_pressed

    def held(self, action: str) -> bool:
        keys, pads = ACTIONS[action]
        if any(k in self.held_keys for k in keys) or any(b in self.held_pad for b in pads):
            return True
        return action in self._stick_dirs

    def released(self, action: str) -> bool:
        keys, pads = ACTIONS[action]
        return any(k in self.released_keys for k in keys) or any(b in self.released_pad for b in pads)

    def nav(self, action: str) -> bool:
        """Like :meth:`pressed` but auto-repeats while held (menus, grids)."""
        if self.pressed(action):
            return True
        timer = self._nav_timers.get(action)
        if timer is not None and timer <= 0 and action not in self._nav_fired and not self.consumed:
            self._nav_timers[action] = NAV_RATE
            self._nav_fired.add(action)
            return True
        return False

    def key_pressed(self, key: int) -> bool:
        return not self.consumed and key in self.pressed_keys

    def key_held(self, key: int) -> bool:
        return key in self.held_keys

    def clicked(self, button: int = 1) -> bool:
        return not self.consumed and button in self.mouse_pressed

    def mouse_down(self, button: int = 1) -> bool:
        return button in self.mouse_held

    def mouse_up(self, button: int = 1) -> bool:
        return button in self.mouse_released

    def any_pressed(self) -> bool:
        """Any key, click, tap or pad button this frame (for "press to start")."""
        if self.consumed:
            return False
        ignored = {pygame.K_ESCAPE, pygame.K_F3, pygame.K_F11, pygame.K_F12, pygame.K_p}
        return bool(self.pressed_keys - ignored) or bool(self.mouse_pressed) or bool(
            self.pressed_pad - {PAD_START, PAD_B}
        )

    def tap(self) -> bool:
        """Primary one-button action: click/tap, Space, Enter, Up or pad A."""
        return self.clicked(1) or self.pressed("action") or self.pressed("confirm") or self.key_pressed(pygame.K_UP)

    def axis(self) -> tuple[float, float]:
        """Movement vector from WASD/arrows, d-pad or left stick (length <= 1)."""
        x = (self.held("right") - self.held("left")) * 1.0
        y = (self.held("down") - self.held("up")) * 1.0
        lx, ly = self.axes[0], self.axes[1]
        if abs(lx) > STICK_DEADZONE or abs(ly) > STICK_DEADZONE:
            x, y = lx, ly
        length = math.hypot(x, y)
        if length > 1:
            x, y = x / length, y / length
        return x, y

    def right_axis(self) -> tuple[float, float]:
        rx, ry = self.axes[2], self.axes[3]
        if math.hypot(rx, ry) < STICK_DEADZONE:
            return 0.0, 0.0
        return rx, ry

    def consume(self) -> None:
        """Swallow this frame's presses so lower layers do not react twice."""
        self.consumed = True

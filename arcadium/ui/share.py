"""Copy a saved level out as a share code, or paste one in.

Opened from :class:`~arcadium.ui.tile_editor.SlotPicker`. Copy mode puts the
code on the clipboard straight away and shows it; paste mode reads a code
(Ctrl+V, the Paste button, or typed), checks it as you go and saves the level
into a slot.
"""

from __future__ import annotations

from collections.abc import Callable

import pygame

from ..core import sharecode
from ..gfx import draw, icons, theme
from ..gfx.text import draw_text, draw_vtext, text_width
from ..hub.overlays import Overlay
from ..hub.routes import confirm_screen
from .hud import keycaps, keycaps_width
from .widgets import UI, Button

PANEL = (820, 452)
CODE_SIZE = 15
CODE_LINES = 5


def _ctrl_held(inp) -> bool:
    keys = (pygame.K_LCTRL, pygame.K_RCTRL, pygame.K_LMETA, pygame.K_RMETA, pygame.K_LGUI, pygame.K_RGUI)
    if any(inp.key_held(k) for k in keys):
        return True
    try:
        return bool(pygame.key.get_mods() & (pygame.KMOD_CTRL | pygame.KMOD_META))
    except pygame.error:
        return False


def _break_code(code: str, width: int) -> list[str]:
    """Split a code (no spaces) into lines that fit ``width`` pixels."""
    lines, cur = [], ""
    avg = max(1, text_width("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789", CODE_SIZE) / 62)
    step = max(8, int(width / avg) - 2)
    i = 0
    while i < len(code):
        cur = code[i:i + step]
        while len(cur) > 1 and text_width(cur, CODE_SIZE) > width:
            cur = cur[:-1]
        lines.append(cur)
        i += len(cur)
    return lines


class ShareOverlay(Overlay):
    """``mode`` is "copy" (show and copy ``code``) or "paste" (import into slot ``index``)."""

    def __init__(self, app, game_title: str, game_id: str, *, mode: str, slot_index: int,
                 code: str = "", load: Callable | None = None, replaces: bool = False,
                 on_import: Callable | None = None):
        super().__init__(app)
        self.mode = mode
        self.game_title = game_title
        self.game_id = game_id
        self.slot_index = slot_index
        self.load = load
        self.replaces = replaces
        self.on_import = on_import
        self.text = code
        self.time = 0.0
        self.level = None
        self.message = ""
        self.ok = False
        self._lines: list[str] = []
        self._lines_for = None
        if mode == "copy":
            self.copy_btn = Button((0, 0, 196, 50), "Copy again", self.copy, "secondary", "copy")
            self.done_btn = Button((0, 0, 150, 50), "Done", self.close, "primary", "check")
            self.ui = UI(app, [self.copy_btn, self.done_btn])
            self.ui.set_focus(self.done_btn)
            self.copy(sound=False)
        else:
            self.paste_btn = Button((0, 0, 136, 50), "Paste", self.paste, "secondary", "paste")
            self.cancel_btn = Button((0, 0, 124, 50), "Cancel", self.close, "secondary")
            self.import_btn = Button((0, 0, 150, 50), "Import", self.confirm_import, "primary", "check")
            self.ui = UI(app, [self.paste_btn, self.cancel_btn, self.import_btn])
            self.ui.set_focus(self.paste_btn)
            # a code already on the clipboard is almost certainly the one the player wants
            if not app.headless:
                from ..config import IS_WEB

                if not IS_WEB:
                    clip = sharecode.paste_text()
                    if sharecode.looks_like_code(clip):
                        self.set_text(clip)
            self._check()

    # ------------------------------------------------------------------ actions
    def copy(self, sound: bool = True):
        self.ok = sharecode.copy_text(self.text)
        self.message = ("Copied to the clipboard. Paste it anywhere to share the level." if self.ok
                        else "The clipboard is not available here. Copy the code from this screen.")
        if sound:
            self.app.audio.play("confirm" if self.ok else "ui_no")

    def paste(self):
        got = sharecode.paste_text()
        if got:
            self.set_text(got)
            self.app.audio.play("confirm" if self.level is not None else "ui_no")
        else:
            self.app.audio.play("ui_no")
            self.message, self.ok = "The clipboard is empty. Copy a level code first.", False

    def set_text(self, text: str):
        self.text = "".join(str(text).split())[:sharecode.MAX_CODE_CHARS + 1]
        self._check()

    def _check(self):
        self.level = None
        if not self.text:
            self.message, self.ok = "", False
            self.import_btn.enabled = False
            return
        try:
            data = sharecode.decode(self.text, self.game_id)
        except sharecode.ShareCodeError as err:
            self.message, self.ok = str(err), False
        else:
            level = self.load(data) if self.load else None
            if level is None:
                self.message, self.ok = f"That code holds a level {self.game_title} cannot use.", False
            else:
                self.level = level
                where = f"replaces slot {self.slot_index + 1}" if self.replaces else f"goes into slot {self.slot_index + 1}"
                self.message = (f"{level.cols} x {level.rows} tiles, {len(level.entities)} objects. "
                                f"It {where}.")
                self.ok = True
        self.import_btn.enabled = self.level is not None
        if self.level is not None:
            self.ui.set_focus(self.import_btn)   # a gamepad's A now imports

    def confirm_import(self):
        if self.level is None:
            self.app.audio.play("ui_no")
            return
        level, slot = self.level, self.slot_index

        def save():
            if self.on_import:
                self.on_import(slot, level)

        if self.replaces:
            self.close(lambda: self.app.push(confirm_screen(
                self.app, f"Replace slot {slot + 1}?", "The level saved there is erased for good.", save,
                "Replace", danger=True)))
        else:
            self.close(save)

    # ------------------------------------------------------------------ update
    def update(self, dt):
        super().update(dt)
        self.time += dt
        if self.closing:
            return
        inp = self.input
        if inp.key_pressed(pygame.K_ESCAPE) or (self.mode == "copy" and inp.pressed("back")):
            inp.consume()
            self.app.audio.play("ui_close")
            self.close()
            return
        if self.mode == "copy":
            if inp.key_pressed(pygame.K_c):
                inp.consume()
                self.copy()
                return
        else:
            typed = False
            if _ctrl_held(inp) and inp.key_pressed(pygame.K_v):
                self.paste()
                typed = True
            elif inp.text:
                room = sharecode.MAX_CODE_CHARS + 1 - len(self.text)
                add = "".join(ch for ch in inp.text if ch.isprintable() and not ch.isspace())[:max(0, room)]
                if add:
                    self.set_text(self.text + add)
                typed = True
            if inp.key_pressed(pygame.K_BACKSPACE):
                self.set_text(self.text[:-1])
                typed = True
            if inp.key_pressed(pygame.K_DELETE):
                self.set_text("")
                typed = True
            if inp.key_pressed(pygame.K_RETURN) or inp.key_pressed(pygame.K_KP_ENTER):
                inp.consume()
                self.confirm_import()
                return
            if typed:
                inp.consume()   # letters typed into the code must not move the button focus
        self.ui.update(dt)

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        self.draw_backdrop(surf)
        rect = self.panel_rect(*PANEL)
        self.draw_panel(surf, rect)
        x = rect.x + 44
        if self.mode == "copy":
            title = f"Share slot {self.slot_index + 1}"
            sub = f"Anyone with this code can play your level in {self.game_title}."
        else:
            title = "Import a level"
            sub = f"Paste a {self.game_title} level code. Codes are checked before anything is saved."
        draw_vtext(surf, title, (x, rect.y + 52), 22, theme.TEXT, anchor="midleft", weight=1.25)
        draw_text(surf, sub, (x, rect.y + 86), 15, theme.TEXT_DIM, anchor="midleft", max_width=rect.w - 88)

        box = pygame.Rect(x, rect.y + 116, rect.w - 88, 170)
        draw.round_rect(surf, box, theme.BG, 12)
        self._draw_code(surf, box)

        if self.message:
            col = theme.TEXT if self.ok else theme.mix(theme.RED, theme.TEXT, 0.25)
            icon = "check" if self.ok else "info"
            icons.draw_icon(surf, icon, (x + 10, box.bottom + 30), 18, theme.GREEN if self.ok else theme.RED)
            draw_text(surf, self.message, (x + 28, box.bottom + 30), 15, col, anchor="midleft",
                      max_width=box.w - 30)

        by = rect.bottom - 44 - 50
        if self.mode == "copy":
            btns = [self.copy_btn, self.done_btn]
            hints = [("C", "Copy"), ("Esc", "Close")]
        else:
            btns = [self.paste_btn, self.cancel_btn, self.import_btn]
            hints = [("Ctrl V", "Paste"), ("Enter", "Import")]
        bx = rect.right - 44
        for b in reversed(btns):
            b.rect.topright = (bx, by)
            bx -= b.rect.w + 12
        if self.app.input.last_device == "keyboard" and x + keycaps_width(hints) + 24 < bx + 12:
            keycaps(surf, hints, (x, by + 25 - 9))
        self.ui.draw(surf)

    def _draw_code(self, surf, box):
        pad = 18
        if not self.text:
            dev = self.app.input.last_device
            hint = "Press Ctrl+V to paste a level code" if dev == "keyboard" else "Use Paste to bring in a level code"
            icons.draw_icon(surf, "paste", (box.centerx, box.centery - 18), 34, theme.TEXT_FAINT)
            draw_text(surf, hint, (box.centerx, box.centery + 22), 15, theme.TEXT_FAINT, anchor="center")
            return
        if self._lines_for != self.text:
            self._lines = _break_code(self.text, box.w - pad * 2)
            self._lines_for = self.text
        lines = self._lines
        shown = lines
        if len(lines) > CODE_LINES:
            # copy shows the start of the code; paste shows the end, where typing happens
            shown = lines[:CODE_LINES] if self.mode == "copy" else lines[-CODE_LINES:]
        lh = 22
        y = box.y + (box.h - lh * len(shown)) // 2 + lh // 2
        for i, line in enumerate(shown):
            fade = len(lines) > CODE_LINES and ((self.mode == "copy" and i == len(shown) - 1)
                                                or (self.mode == "paste" and i == 0))
            draw_text(surf, line, (box.x + pad, y + i * lh), CODE_SIZE, theme.TEXT_FAINT if fade else theme.TEXT_DIM,
                      anchor="midleft")
        if self.mode == "paste" and int(self.time * 2) % 2 == 0:
            last = shown[-1]
            cx = box.x + pad + text_width(last, CODE_SIZE) + 2
            cy = y + (len(shown) - 1) * lh
            pygame.draw.rect(surf, theme.ACCENT, (cx, cy - 9, 2, 18))
        n = len(self.text)
        draw_text(surf, f"{n:,} characters", (box.right - 12, box.bottom - 14), 12, theme.TEXT_FAINT,
                  anchor="midright")

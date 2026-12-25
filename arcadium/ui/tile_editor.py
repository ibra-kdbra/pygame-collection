"""Embeddable tile level editor.

A game owns the map, the palette and the drawing of tiles; the editor gives
it painting, erasing, flood fill, panning, zoom, undo/redo, resizing and a
play-test hook. Every action works with the mouse, touch, the keyboard and a
gamepad.

    editor = TileEditor(app, tilemap, palette, title="Rebound", accent=theme.LIME,
                        on_test=self.start_test, on_change=self.autosave,
                        draw_entity=draw_entity, validate=check_level)
    editor.update(dt)     # in the game's update
    editor.draw(surf)     # in the game's draw
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import pygame

from ..core.tilemap import TileMap
from ..core.tween import clamp, damp
from ..gfx import draw, icons, theme
from ..gfx.text import draw_text, draw_vtext, fit_vtext, measure
from .hud import keycaps, keycaps_width
from .widgets import UI, Button, IconButton

VIEW = pygame.Rect(16, 72, 944, 600)
SIDE = pygame.Rect(976, 72, 288, 600)
ZOOMS = (1.0, 0.5, 0.25)
TOOLS = ("paint", "erase", "fill", "pan")
TOOL_ICONS = {"paint": "brush", "erase": "eraser", "fill": "fill", "pan": "move"}
HISTORY = 60


@dataclass
class PaletteItem:
    """One choice in the palette: a tile id or an entity type."""

    label: str
    tile: int = 0
    entity: str | None = None
    unique: bool = False
    preview: Callable | None = None   # preview(surf, rect); defaults to the map's tile drawer


class TileEditor:
    def __init__(self, app, tilemap: TileMap, palette: list[PaletteItem], *, title: str = "Level editor",
                 accent=theme.ACCENT, on_test: Callable | None = None, on_change: Callable | None = None,
                 draw_entity: Callable | None = None, validate: Callable | None = None,
                 background: Callable | None = None, min_size=(12, 8), max_size=(240, 60)):
        self.app = app
        self.map = tilemap
        self.palette = palette
        self.title = title
        self.accent = accent
        self.on_test = on_test
        self.on_change = on_change
        self.draw_entity = draw_entity
        self.validate = validate
        self.background = background
        self.min_size = min_size
        self.max_size = max_size
        self.tool = "paint"
        self.sel = 0
        self.zoom_i = 0
        self.zoom = ZOOMS[0]
        t = tilemap.tile
        self.cursor = [min(4, tilemap.cols - 1), max(0, tilemap.rows - 3)]
        self.cam = [0.0, max(0.0, tilemap.height - VIEW.h)]
        self.cam_goal = list(self.cam)
        self.hover_cell = None
        self.show_grid = True
        self.undo_stack: list = []
        self.redo_stack: list = []
        self.stroke_open = False
        self.last_cell = None
        self.panning = None
        self.change_timer = -1.0
        self.saved_flash = 0.0
        self.time = 0.0
        self.pulse = 0.0
        self._canvas = None
        self._scaled = None
        self._scaled_key = None
        self.version = 0
        self._palette_rects: list[pygame.Rect] = []
        self._palette_scroll = 0
        self.tile = t
        self._build_ui()
        self._focus_cursor(instant=True)

    # ------------------------------------------------------------------ layout
    def _build_ui(self):
        x0 = SIDE.x + 16
        y = SIDE.y + 16
        self.tool_buttons = {}
        widgets = []
        for i, tool in enumerate(TOOLS):
            b = IconButton((x0 + 26 + i * 64, y + 24), TOOL_ICONS[tool], (lambda tl=tool: self.set_tool(tl)),
                           radius=24, accent=self.accent, tooltip=tool)
            self.tool_buttons[tool] = b
            widgets.append(b)
        y2 = SIDE.bottom - 210
        self.undo_btn = IconButton((x0 + 26, y2), "undo", self.undo, radius=22, accent=self.accent)
        self.redo_btn = IconButton((x0 + 90, y2), "redo", self.redo, radius=22, accent=self.accent)
        self.zin_btn = IconButton((x0 + 154, y2), "zoom_in", lambda: self.set_zoom(self.zoom_i - 1), radius=22,
                                  accent=self.accent)
        self.zout_btn = IconButton((x0 + 218, y2), "zoom_out", lambda: self.set_zoom(self.zoom_i + 1), radius=22,
                                   accent=self.accent)
        widgets += [self.undo_btn, self.redo_btn, self.zin_btn, self.zout_btn]
        y3 = SIDE.bottom - 152
        self.size_buttons = [
            IconButton((x0 + 150, y3), "minus", lambda: self.resize(-4, 0), radius=16, accent=self.accent),
            IconButton((x0 + 196, y3), "plus", lambda: self.resize(4, 0), radius=16, accent=self.accent),
            IconButton((x0 + 150, y3 + 40), "minus", lambda: self.resize(0, -2), radius=16, accent=self.accent),
            IconButton((x0 + 196, y3 + 40), "plus", lambda: self.resize(0, 2), radius=16, accent=self.accent),
        ]
        self.clear_btn = IconButton((x0 + 240, y3 + 20), "trash", self.confirm_clear, radius=20, accent=theme.RED)
        widgets += self.size_buttons + [self.clear_btn]
        self.test_btn = Button((x0, SIDE.bottom - 64, SIDE.w - 32, 52), "Test level", self.test, "primary", "play",
                               accent=self.accent)
        widgets.append(self.test_btn)
        self.ui = UI(self.app, widgets)
        self.ui.keyboard = False
        self.palette_area = pygame.Rect(x0, y + 112, SIDE.w - 32, y2 - 36 - (y + 112))

    # ------------------------------------------------------------------ actions
    def set_tool(self, tool: str):
        if tool in TOOLS and tool != self.tool:
            self.tool = tool
            self.app.audio.play("ui_switch")

    def select(self, index: int):
        index %= len(self.palette)
        if index != self.sel:
            self.sel = index
            self.app.audio.play("tick", pitch=1.0 + 0.04 * (index % 8))
        if self.tool in ("erase", "pan"):
            self.tool = "paint"

    def set_zoom(self, index: int, anchor=None):
        index = max(0, min(len(ZOOMS) - 1, index))
        if index == self.zoom_i:
            return
        ax, ay = anchor if anchor else VIEW.center
        wx, wy = self.screen_to_world(ax, ay)
        self.zoom_i = index
        self.zoom = ZOOMS[index]
        self.cam[0] = wx - (ax - VIEW.x) / self.zoom
        self.cam[1] = wy - (ay - VIEW.y) / self.zoom
        self._clamp_cam(self.cam)
        self.cam_goal = list(self.cam)
        self._canvas = None
        self.app.audio.play("ui_choose")

    def _snapshot(self):
        m = self.map
        return (m.cols, m.rows, [bytes(r) for r in m.grid], [dict(e) for e in m.entities])

    def _restore(self, snap):
        cols, rows, grid, ents = snap
        m = self.map
        m.cols, m.rows = cols, rows
        m.grid = [bytearray(r) for r in grid]
        m.entities = [dict(e) for e in ents]
        m.invalidate()
        self.version += 1
        self.cursor[0] = min(self.cursor[0], cols - 1)
        self.cursor[1] = min(self.cursor[1], rows - 1)
        self._changed()

    def begin_stroke(self):
        if not self.stroke_open:
            self.undo_stack.append(self._snapshot())
            del self.undo_stack[:-HISTORY]
            self.redo_stack.clear()
            self.stroke_open = True
            self._stroke_changed = False

    def end_stroke(self):
        if self.stroke_open:
            self.stroke_open = False
            if not self._stroke_changed and self.undo_stack:
                self.undo_stack.pop()  # nothing happened: keep history clean
            self.last_cell = None

    def undo(self):
        self.end_stroke()
        if not self.undo_stack:
            self.app.audio.play("ui_no")
            return
        self.redo_stack.append(self._snapshot())
        self._restore(self.undo_stack.pop())
        self.app.audio.play("ui_close")

    def redo(self):
        self.end_stroke()
        if not self.redo_stack:
            self.app.audio.play("ui_no")
            return
        self.undo_stack.append(self._snapshot())
        self._restore(self.redo_stack.pop())
        self.app.audio.play("ui_choose")

    def resize(self, dc: int, dr: int):
        m = self.map
        cols = max(self.min_size[0], min(self.max_size[0], m.cols + dc))
        rows = max(self.min_size[1], min(self.max_size[1], m.rows + dr))
        if (cols, rows) == (m.cols, m.rows):
            self.app.audio.play("ui_no")
            return
        self.undo_stack.append(self._snapshot())
        self.redo_stack.clear()
        m.resize(cols, rows)
        self.cursor[0] = min(self.cursor[0], cols - 1)
        self.cursor[1] = max(0, min(self.cursor[1] + dr, rows - 1))
        if dr:
            self.cam[1] += dr * m.tile
        self._clamp_cam(self.cam)
        self.cam_goal = list(self.cam)
        self._changed()
        self.app.audio.play("pop")

    def confirm_clear(self):
        from ..hub.routes import confirm_screen

        def do_clear():
            self.undo_stack.append(self._snapshot())
            self.redo_stack.clear()
            m = self.map
            for row in m.grid:
                row[:] = bytes(len(row))
            m.entities = []
            m.invalidate()
            self._changed()

        self.app.push(confirm_screen(self.app, "Clear the level?", "Every tile and object is removed. You can undo this.",
                                     do_clear, "Clear", danger=True))

    def test(self):
        self.end_stroke()
        if self.validate:
            problem = self.validate(self.map)
            if problem:
                self.app.toasts.show(problem, theme.AMBER, "info")
                self.app.audio.play("ui_no")
                return
        self.flush()
        if self.on_test:
            self.app.audio.play("ui_open")
            self.on_test(self.map)

    def flush(self):
        """Report pending changes right away (before testing or leaving)."""
        if self.change_timer >= 0 and self.on_change:
            self.on_change(self.map)
            self.saved_flash = 1.0
        self.change_timer = -1.0

    def _changed(self):
        self.version += 1
        self.change_timer = 0.6
        if self.stroke_open:
            self._stroke_changed = True

    def apply(self, c: int, r: int, tool: str | None = None) -> bool:
        """Apply a tool to one cell. Returns True if the map changed."""
        m = self.map
        if not m.in_bounds(c, r):
            return False
        tool = tool or self.tool
        item = self.palette[self.sel]
        changed = False
        if tool == "erase":
            changed = m.remove_entity(c, r)
            changed = m.set(c, r, 0) or changed
        elif tool == "fill":
            if item.entity is None:
                changed = m.flood_fill(c, r, item.tile) > 0
        elif tool == "paint":
            if item.entity:
                e = m.entity_at(c, r)
                if not (e and e["type"] == item.entity):
                    m.set(c, r, 0)
                    changed = m.place_entity(item.entity, c, r, unique=item.unique) is not None
            else:
                if m.entity_at(c, r):
                    m.remove_entity(c, r)
                    changed = True
                changed = m.set(c, r, item.tile) or changed
        if changed:
            self._changed()
            self.pulse = 1.0
            name = {"erase": "pop", "fill": "swap"}.get(tool, "tick")
            self.app.audio.play(name, pitch=0.9 + 0.2 * ((c + r) % 5) / 4, cooldown=0.03)
        return changed

    # ------------------------------------------------------------------ coordinates
    def screen_to_world(self, sx, sy):
        return (self.cam[0] + (sx - VIEW.x) / self.zoom, self.cam[1] + (sy - VIEW.y) / self.zoom)

    def cell_at_screen(self, sx, sy):
        wx, wy = self.screen_to_world(sx, sy)
        return int(math.floor(wx / self.tile)), int(math.floor(wy / self.tile))

    def cell_screen_rect(self, c, r) -> pygame.Rect:
        z = self.zoom
        t = self.tile
        x = VIEW.x + (c * t - self.cam[0]) * z
        y = VIEW.y + (r * t - self.cam[1]) * z
        return pygame.Rect(round(x), round(y), math.ceil(t * z), math.ceil(t * z))

    def _clamp_cam(self, cam):
        vw, vh = VIEW.w / self.zoom, VIEW.h / self.zoom
        m = self.map
        margin = self.tile * 2
        if m.width + margin * 2 <= vw:
            cam[0] = (m.width - vw) / 2
        else:
            cam[0] = clamp(cam[0], -margin, m.width + margin - vw)
        if m.height + margin * 2 <= vh:
            cam[1] = (m.height - vh) / 2
        else:
            cam[1] = clamp(cam[1], -margin, m.height + margin - vh)

    def _focus_cursor(self, instant=False):
        """Scroll so the keyboard cursor stays comfortably inside the view."""
        t = self.tile
        vw, vh = VIEW.w / self.zoom, VIEW.h / self.zoom
        cx, cy = self.cursor[0] * t, self.cursor[1] * t
        pad = t * 3
        g = self.cam_goal
        if cx < g[0] + pad:
            g[0] = cx - pad
        elif cx + t > g[0] + vw - pad:
            g[0] = cx + t - vw + pad
        if cy < g[1] + pad:
            g[1] = cy - pad
        elif cy + t > g[1] + vh - pad:
            g[1] = cy + t - vh + pad
        self._clamp_cam(g)
        if instant:
            self.cam = list(g)

    # ------------------------------------------------------------------ update
    def update(self, dt: float) -> None:
        self.time += dt
        self.pulse = max(0.0, self.pulse - dt * 4)
        self.saved_flash = max(0.0, self.saved_flash - dt * 0.8)
        if self.change_timer >= 0:
            self.change_timer -= dt
            if self.change_timer < 0:
                self.change_timer = 0
                self.flush()
        inp = self.app.input
        for tool, b in self.tool_buttons.items():
            b.active = tool == self.tool
            b.active_color = theme.TEXT
        self.undo_btn.enabled = bool(self.undo_stack)
        self.redo_btn.enabled = bool(self.redo_stack)
        self.zin_btn.enabled = self.zoom_i > 0
        self.zout_btn.enabled = self.zoom_i < len(ZOOMS) - 1
        self.ui.update(dt)
        self._keyboard(inp)
        self._pointer(inp)
        for i in range(2):
            self.cam[i] = damp(self.cam[i], self.cam_goal[i], 14, dt)

    def _keyboard(self, inp):
        moved = False
        for name, (dx, dy) in (("left", (-1, 0)), ("right", (1, 0)), ("up", (0, -1)), ("down", (0, 1))):
            if inp.nav(name):
                nc = max(0, min(self.map.cols - 1, self.cursor[0] + dx))
                nr = max(0, min(self.map.rows - 1, self.cursor[1] + dy))
                if [nc, nr] != self.cursor:
                    self.cursor = [nc, nr]
                    moved = True
        if moved:
            self.hover_cell = None
            self._focus_cursor()
            self.app.audio.play("ui_move", cooldown=0.03)
        c, r = self.cursor
        K = pygame
        from ..core.input import PAD_X, PAD_Y

        ctrl = inp.key_held(K.K_LCTRL) or inp.key_held(K.K_RCTRL) or inp.key_held(K.K_LMETA)
        if ctrl:
            # Ctrl shortcuts never also count as plain keys (Z would otherwise place a tile).
            if inp.key_pressed(K.K_z):
                if inp.key_held(K.K_LSHIFT) or inp.key_held(K.K_RSHIFT):
                    self.redo()
                else:
                    self.undo()
            elif inp.key_pressed(K.K_y):
                self.redo()
            return
        place = inp.pressed("confirm")
        if place:
            self.begin_stroke()
            self.apply(c, r, self.tool if self.tool in ("fill", "erase") else "paint")
        elif moved and inp.held("confirm") and self.stroke_open:
            self.apply(c, r, "erase" if self.tool == "erase" else "paint")
        if inp.released("confirm") and not inp.mouse_down(1):
            self.end_stroke()
        erase = inp.key_pressed(K.K_x) or inp.key_pressed(K.K_DELETE) or (PAD_X in inp.pressed_pad)
        if erase:
            self.end_stroke()
            self.begin_stroke()
            self.apply(c, r, "erase")
            self.end_stroke()
        if inp.key_pressed(K.K_b):
            self.set_tool("paint")
        if inp.key_pressed(K.K_f):
            self.set_tool("fill")
        if inp.key_pressed(K.K_h):
            self.set_tool("pan")
        if inp.pressed("tab_next"):
            self.select(self.sel + 1)
        if inp.pressed("tab_prev"):
            self.select(self.sel - 1)
        for i, key in enumerate((K.K_1, K.K_2, K.K_3, K.K_4, K.K_5, K.K_6, K.K_7, K.K_8, K.K_9)):
            if i < len(self.palette) and inp.key_pressed(key):
                self.select(i)
        if inp.key_pressed(K.K_u):
            self.undo()
        if inp.key_pressed(K.K_y):
            self.redo()
        if inp.key_pressed(K.K_g):
            self.show_grid = not self.show_grid
            self.app.audio.play("ui_switch")
        if inp.key_pressed(K.K_MINUS) or inp.key_pressed(K.K_KP_MINUS):
            self.set_zoom(self.zoom_i + 1)
        if inp.key_pressed(K.K_EQUALS) or inp.key_pressed(K.K_PLUS) or inp.key_pressed(K.K_KP_PLUS):
            self.set_zoom(self.zoom_i - 1)
        if inp.key_pressed(K.K_t) or inp.key_pressed(K.K_F5) or (PAD_Y in inp.pressed_pad):
            self.test()

    def _pointer(self, inp):
        mx, my = inp.mouse_pos
        pointer = inp.last_device in ("mouse", "touch")
        in_view = VIEW.collidepoint(mx, my) and pointer
        self.hover_cell = self.cell_at_screen(mx, my) if in_view else None
        if inp.wheel and VIEW.collidepoint(mx, my):
            self.set_zoom(self.zoom_i - (1 if inp.wheel > 0 else -1), (mx, my))
        # palette clicks
        if pointer and inp.clicked(1):
            for i, rect in enumerate(self._palette_rects):
                if rect.collidepoint(mx, my):
                    self.select(i)
                    inp.consume()
                    return
        # panning: pan tool, middle button, or space+drag
        pan_button = 2 if inp.mouse_down(2) else (1 if self.tool == "pan" and inp.mouse_down(1) else 0)
        if self.panning is None and pan_button and in_view:
            self.panning = (mx, my, self.cam[0], self.cam[1], pan_button)
        if self.panning:
            x0, y0, cx0, cy0, btn = self.panning
            if inp.mouse_down(btn):
                self.cam[0] = cx0 - (mx - x0) / self.zoom
                self.cam[1] = cy0 - (my - y0) / self.zoom
                self._clamp_cam(self.cam)
                self.cam_goal = list(self.cam)
            else:
                self.panning = None
            return
        if not in_view:
            if not (inp.mouse_down(1) or inp.mouse_down(3)):
                self.end_stroke()
            return
        c, r = self.hover_cell
        erase_btn = inp.mouse_down(3)
        if inp.clicked(1) or inp.clicked(3):
            self.begin_stroke()
            if self.map.in_bounds(c, r):
                self.cursor = [c, r]
            tool = "erase" if inp.clicked(3) else self.tool
            self.apply(c, r, tool)
            self.last_cell = (c, r)
        elif ((inp.mouse_down(1) or erase_btn) and self.stroke_open and self.tool != "fill"
              and (c, r) != self.last_cell):
            tool = "erase" if erase_btn else self.tool
            # Fill in skipped cells so quick drags draw continuous lines.
            if self.last_cell:
                lc, lr = self.last_cell
                steps = max(abs(c - lc), abs(r - lr))
                for k in range(1, steps + 1):
                    self.apply(round(lc + (c - lc) * k / steps), round(lr + (r - lr) * k / steps), tool)
            else:
                self.apply(c, r, tool)
            self.last_cell = (c, r)
            if self.map.in_bounds(c, r):
                self.cursor = [c, r]
        if inp.mouse_up(1) or inp.mouse_up(3):
            self.end_stroke()

    # ------------------------------------------------------------------ drawing
    def draw(self, surf: pygame.Surface) -> None:
        self._draw_header(surf)
        self._draw_view(surf)
        self._draw_side(surf)
        self._draw_footer(surf)

    def _draw_header(self, surf):
        draw_vtext(surf, "Level editor", (VIEW.x + 4, 28), 20, theme.TEXT, anchor="midleft", weight=1.2)
        name, size = fit_vtext(self.title, 13, 360, min_size=11)
        draw_vtext(surf, name, (VIEW.x + 4, 53), size, theme.TEXT_DIM, anchor="midleft", weight=1.05)
        m = self.map
        info = f"{m.cols} x {m.rows}  ·  {len(m.entities)} objects  ·  zoom {int(self.zoom * 100)}%"
        draw_text(surf, info, (VIEW.right, 26), 15, theme.TEXT_DIM, anchor="midright")
        saved = self.change_timer < 0
        col = theme.mix(theme.TEXT_FAINT, theme.GREEN, self.saved_flash) if saved else theme.AMBER
        label = "Saved" if saved else "Saving…"
        r = draw_text(surf, label, (VIEW.right, 52), 14, col, anchor="midright")
        icons.draw_icon(surf, "check" if saved else "timer", (r.x - 12, r.centery), 14, col)

    def _draw_view(self, surf):
        draw.round_rect(surf, VIEW.inflate(8, 8), theme.SURFACE, theme.RADIUS_M)
        prev_clip = surf.get_clip()
        surf.set_clip(VIEW)
        z = self.zoom
        m = self.map
        t = self.tile
        if z != 1.0:
            # Zoomed-out views are expensive to rescale, so reuse the last
            # frame until the map or the camera changes.
            key = (self.version, z, round(self.cam[0]), round(self.cam[1]))
            if key == self._scaled_key and self._scaled is not None:
                surf.blit(self._scaled, VIEW.topleft)
                self._draw_overlays(surf)
                surf.set_clip(prev_clip)
                return
        if z == 1.0:
            target, ox, oy = surf, VIEW.x - round(self.cam[0]), VIEW.y - round(self.cam[1])
        else:
            size = (math.ceil(VIEW.w / z), math.ceil(VIEW.h / z))
            if self._canvas is None or self._canvas.get_size() != size:
                self._canvas = pygame.Surface(size)
            target, ox, oy = self._canvas, -round(self.cam[0]), -round(self.cam[1])
        bg_rect = target.get_clip() if target is not surf else VIEW
        if self.background:
            self.background(target, bg_rect, (self.cam[0], self.cam[1]))
        else:
            target.fill(theme.BG_2, bg_rect)
        # map bounds and outside shading
        bounds = pygame.Rect(ox, oy, m.width, m.height)
        outside = theme.shade(theme.BG, 0.7)
        tw, th = target.get_size() if target is not surf else (VIEW.right, VIEW.bottom)
        x0 = VIEW.x if target is surf else 0
        y0 = VIEW.y if target is surf else 0
        if bounds.x > x0:
            target.fill(outside, (x0, y0, bounds.x - x0, th - y0))
        if bounds.right < tw:
            target.fill(outside, (bounds.right, y0, tw - bounds.right, th - y0))
        if bounds.y > y0:
            target.fill(outside, (x0, y0, tw - x0, bounds.y - y0))
        if bounds.bottom < th:
            target.fill(outside, (x0, bounds.bottom, tw - x0, th - bounds.bottom))
        m.draw(target, (ox, oy))
        if self.draw_entity:
            for e in m.entities:
                rect = pygame.Rect(ox + e["c"] * t, oy + e["r"] * t, t, t)
                if rect.right >= x0 and rect.x <= tw and rect.bottom >= y0 and rect.y <= th:
                    self.draw_entity(target, e["type"], rect)
        if target is not surf:
            self._scaled = pygame.transform.smoothscale(target, VIEW.size)
            self._scaled_key = (self.version, z, round(self.cam[0]), round(self.cam[1]))
            surf.blit(self._scaled, VIEW.topleft)
        self._draw_overlays(surf)
        surf.set_clip(prev_clip)

    def _draw_overlays(self, surf):
        z = self.zoom
        m = self.map
        if self.show_grid:
            self._draw_grid(surf)
        outline = pygame.Rect(VIEW.x + (-self.cam[0]) * z, VIEW.y + (-self.cam[1]) * z, m.width * z, m.height * z)
        pygame.draw.rect(surf, theme.BORDER, outline, 2)
        self._draw_cursor(surf)

    def _draw_grid(self, surf):
        z = self.zoom
        step = self.tile * z
        if step < 6:
            return
        m = self.map
        col = theme.mix(theme.BG_2, theme.TEXT_FAINT, 0.18 if z < 1 else 0.24)
        left = VIEW.x - self.cam[0] * z
        top = VIEW.y - self.cam[1] * z
        c0 = max(0, int((VIEW.x - left) // step))
        c1 = min(m.cols, int((VIEW.right - left) // step) + 1)
        r0 = max(0, int((VIEW.y - top) // step))
        r1 = min(m.rows, int((VIEW.bottom - top) // step) + 1)
        y_a, y_b = max(VIEW.y, top), min(VIEW.bottom, top + m.rows * step)
        x_a, x_b = max(VIEW.x, left), min(VIEW.right, left + m.cols * step)
        for c in range(c0, c1 + 1):
            x = round(left + c * step)
            pygame.draw.line(surf, col, (x, y_a), (x, y_b))
        for r in range(r0, r1 + 1):
            y = round(top + r * step)
            pygame.draw.line(surf, col, (x_a, y), (x_b, y))

    def _draw_cursor(self, surf):
        keyboard = self.app.input.last_device in ("keyboard", "gamepad")
        cell = tuple(self.cursor) if keyboard or self.hover_cell is None else self.hover_cell
        if cell is None or not self.map.in_bounds(*cell):
            return
        rect = self.cell_screen_rect(*cell)
        item = self.palette[self.sel]
        if self.tool == "paint":
            ghost = draw.cached(("ed-ghost", self.sel, rect.size), lambda: self._ghost(item, rect.size))
            surf.blit(ghost, rect.topleft)
        colour = theme.RED if self.tool == "erase" else theme.FOCUS
        a = int(190 + 65 * math.sin(self.time * 5))
        grow = int(2 + 3 * self.pulse)
        draw.outline_rect(surf, rect.inflate(grow * 2, grow * 2), (*colour, a), 6, 2)
        if keyboard:
            draw_text(surf, f"{cell[0]}, {cell[1]}", (rect.centerx, rect.bottom + 14), 13, theme.TEXT_DIM,
                      anchor="center")

    def _ghost(self, item, size):
        s = pygame.Surface(size, pygame.SRCALPHA)
        self._preview(s, item, s.get_rect())
        s.set_alpha(150)
        return s

    def _preview(self, surf, item: PaletteItem, rect):
        if item.preview:
            item.preview(surf, rect)
        elif item.entity and self.draw_entity:
            self.draw_entity(surf, item.entity, rect)
        elif self.map._drawer and item.tile:
            if rect.w == self.tile:
                self.map._drawer(surf, item.tile, rect, 0, 0, _Isolated(self.map))
            else:
                tmp = pygame.Surface((self.tile, self.tile), pygame.SRCALPHA)
                self.map._drawer(tmp, item.tile, tmp.get_rect(), 0, 0, _Isolated(self.map))
                surf.blit(pygame.transform.smoothscale(tmp, rect.size), rect.topleft)

    def _draw_side(self, surf):
        draw.round_rect(surf, SIDE, theme.SURFACE, theme.RADIUS_L)
        # the active tool sits on a light disc; labels under the buttons
        tb = self.tool_buttons
        for tool, b in tb.items():
            if tool == self.tool:
                draw.circle(surf, theme.PRIMARY, b.rect.center, b.radius + 1)
        self.ui.draw(surf)
        for tool, b in tb.items():
            on = tool == self.tool
            draw_text(surf, tool.capitalize(), (b.rect.centerx, b.rect.bottom + 14), 13,
                      theme.TEXT if on else theme.TEXT_FAINT, anchor="center")
        # palette
        area = self.palette_area
        pygame.draw.line(surf, theme.LINE, (area.x, area.y - 34), (area.right, area.y - 34))
        draw_vtext(surf, "PALETTE", (area.x + 2, area.y - 14), 10, theme.TEXT_FAINT, anchor="midleft", weight=1.05)
        sel_item = self.palette[self.sel]
        draw_text(surf, sel_item.label, (area.right, area.y - 14), 15, theme.TEXT, anchor="midright",
                  max_width=area.w - 90)
        cell = 56
        gap = 8
        cols = max(1, (area.w + gap) // (cell + gap))
        self._palette_rects = []
        for i, item in enumerate(self.palette):
            rr, cc = divmod(i, cols)
            rect = pygame.Rect(area.x + cc * (cell + gap), area.y + 4 + rr * (cell + gap), cell, cell)
            if rect.bottom > area.bottom:
                break
            self._palette_rects.append(rect)
            selected = i == self.sel
            hover = rect.collidepoint(self.app.input.mouse_pos) and self.app.input.last_device in ("mouse", "touch")
            bg = theme.SURFACE_3 if selected else (theme.SURFACE_2 if not hover else theme.mix(theme.SURFACE_2,
                                                                                                theme.SURFACE_3, 0.6))
            draw.round_rect(surf, rect, bg, theme.RADIUS_M)
            if selected:
                draw.outline_rect(surf, rect.inflate(6, 6), (*theme.FOCUS, 255), theme.RADIUS_M + 3, 2)
            inner = rect.inflate(-22, -22).move(4, 4)
            img = draw.cached(("ed-pal", id(self), i, inner.size), lambda it=item, sz=inner.size: self._icon(it, sz))
            surf.blit(img, inner.topleft)
            if i < 9:
                draw_vtext(surf, str(i + 1), (rect.x + 7, rect.y + 6), 10,
                           theme.TEXT if selected else theme.TEXT_FAINT, weight=1.05)
        # size controls
        x0 = SIDE.x + 16
        y3 = self.size_buttons[0].rect.centery
        draw_text(surf, "Width", (x0, y3), 14, theme.TEXT_DIM, anchor="midleft")
        draw_vtext(surf, str(self.map.cols), (x0 + 110, y3), 15, theme.TEXT, anchor="midright", weight=1.1)
        draw_text(surf, "Height", (x0, y3 + 40), 14, theme.TEXT_DIM, anchor="midleft")
        draw_vtext(surf, str(self.map.rows), (x0 + 110, y3 + 40), 15, theme.TEXT, anchor="midright", weight=1.1)


    def _icon(self, item, size):
        s = pygame.Surface(size, pygame.SRCALPHA)
        self._preview(s, item, s.get_rect())
        return s

    def _draw_footer(self, surf):
        dev = self.app.input.last_device
        if dev in ("keyboard", "gamepad"):
            hints = [("Arrows", "Move"), ("Space", "Place"), ("X", "Erase"), ("Q E", "Palette"),
                     ("B F H", "Tools"), ("U Y", "Undo, redo"), ("T", "Test"), ("Esc", "Menu")]
        else:
            hints = [("Left drag", "Paint"), ("Right drag", "Erase"), ("Wheel", "Zoom"), ("Middle drag", "Pan"),
                     ("Esc", "Menu")]
        keycaps(surf, hints, (VIEW.x, VIEW.bottom + 26))


class _Isolated:
    """Stand-in map for palette previews: a lone tile with no neighbours."""

    def __init__(self, real: TileMap):
        self._real = real
        self.tile = real.tile
        self.kinds = real.kinds

    def get(self, c, r):
        return 0

    def kind_at(self, c, r):
        return "empty"

    def is_solid(self, c, r):
        return False

    def neighbours_mask(self, c, r, same=None):
        return 0

    def __getattr__(self, name):
        return getattr(self._real, name)


# --------------------------------------------------------------------------- level slots


def minimap(tilemap: TileMap, colors: dict, size, entity_colors: dict | None = None) -> pygame.Surface:
    """Small flat-colour picture of a map for slot cards and level select screens."""
    w, h = size
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    if tilemap is None:
        return s
    k = min(w / tilemap.cols, h / tilemap.rows)
    ox = (w - tilemap.cols * k) / 2
    oy = (h - tilemap.rows * k) / 2
    for r, row in enumerate(tilemap.grid):
        y = oy + r * k
        for c, v in enumerate(row):
            if v:
                col = colors.get(v)
                if col:
                    s.fill(col, (int(ox + c * k), int(y), max(1, math.ceil(k)), max(1, math.ceil(k))))
    if entity_colors:
        rad = max(1.5, k * 0.45)
        for e in tilemap.entities:
            col = entity_colors.get(e["type"])
            if col:
                pygame.draw.circle(s, col, (ox + (e["c"] + 0.5) * k, oy + (e["r"] + 0.5) * k), rad)
    return s


class SlotPicker:
    """Choose one of a few saved level slots (for "Create" and "My levels" modes).

    ``store`` is the game's JSON dict of saved levels (``slot1``...). ``load``
    turns stored data into a TileMap (returning None for missing or invalid
    data). ``on_pick(slot, tilemap_or_none)`` is called on confirm. With
    ``share_id`` (the game's id) saved levels can be copied out as share codes
    and codes pasted back in (see ``arcadium/core/sharecode.py``).
    """

    CARD_W, CARD_H = 352, 330

    def __init__(self, app, store: dict, load: Callable, on_pick: Callable, *, title: str, subtitle: str = "",
                 action: str = "Edit", accent=theme.ACCENT, slots: int = 3, colors: dict | None = None,
                 entity_colors: dict | None = None, allow_empty: bool = True, allow_delete: bool = True,
                 share_id: str | None = None, share_title: str = ""):
        self.app = app
        self.share_id = share_id
        self.share_title = share_title or "this game"
        self.import_rect = pygame.Rect(0, 0, 252, 46)
        self.import_rect.center = (640, 628)
        self.import_hover = 0.0
        self.store = store
        self.load = load
        self.on_pick = on_pick
        self.title = title
        self.subtitle = subtitle
        self.action = action
        self.accent = accent
        self.names = [f"slot{i + 1}" for i in range(slots)]
        self.colors = colors or {}
        self.entity_colors = entity_colors or {}
        self.allow_empty = allow_empty
        self.allow_delete = allow_delete
        self.sel = 0
        self.hover = [0.0] * slots
        self.time = 0.0
        self._maps: dict = {}
        self._previews: dict = {}
        self.refresh()

    def refresh(self):
        self._maps = {}
        self._previews = {}
        for name in self.names:
            data = self.store.get(name)
            m = self.load(data) if data else None
            self._maps[name] = m
            self._previews[name] = minimap(m, self.colors, (self.CARD_W - 32, 150), self.entity_colors) if m else None
        if not self.allow_empty:
            filled = [i for i, n in enumerate(self.names) if self._maps[n]]
            if filled and self.sel not in filled:
                self.sel = filled[0]

    def card_rect(self, i) -> pygame.Rect:
        n = len(self.names)
        gap = 24
        total = n * self.CARD_W + (n - 1) * gap
        x = (1280 - total) // 2 + i * (self.CARD_W + gap)
        return pygame.Rect(x, 196, self.CARD_W, self.CARD_H)

    def usable(self, i) -> bool:
        return self.allow_empty or self._maps[self.names[i]] is not None

    def pick(self, i):
        if not self.usable(i):
            self.app.audio.play("ui_no")
            self.app.toasts.show("That slot is empty. Build a level in Create mode first.", theme.AMBER, "info")
            return
        self.app.audio.play("ui_open")
        name = self.names[i]
        self.on_pick(name, self._maps[name])

    def delete(self, i):
        name = self.names[i]
        if not self._maps.get(name):
            return
        from ..hub.routes import confirm_screen

        def do_delete():
            self.store.pop(name, None)
            self.app.storage.mark_dirty()
            self.refresh()
            self.app.toasts.show(f"Slot {i + 1} cleared", theme.AMBER, "check")

        self.app.push(confirm_screen(self.app, f"Delete slot {i + 1}?", "This level is erased for good.", do_delete,
                                     "Delete", danger=True))

    # ------------------------------------------------------------------ share codes
    def copy_code(self, i):
        from ..core import sharecode
        from .share import ShareOverlay

        m = self._maps.get(self.names[i])
        if m is None:
            self.app.audio.play("ui_no")
            self.app.toasts.show("That slot is empty, so there is nothing to share.", theme.AMBER, "info")
            return
        self.app.audio.play("ui_open")
        code = sharecode.encode(self.share_id, m.to_dict())
        self.app.push(ShareOverlay(self.app, self.share_title, self.share_id, mode="copy", slot_index=i, code=code))

    def import_target(self) -> int:
        """The selected slot when it is free, else the first free slot, else the selected one (replaced)."""
        if self._maps.get(self.names[self.sel]) is None:
            return self.sel
        for i, name in enumerate(self.names):
            if self._maps.get(name) is None:
                return i
        return self.sel

    def import_code(self):
        from .share import ShareOverlay

        i = self.import_target()
        self.app.audio.play("ui_open")
        self.app.push(ShareOverlay(self.app, self.share_title, self.share_id, mode="paste", slot_index=i,
                                   load=self.load, replaces=self._maps.get(self.names[i]) is not None,
                                   on_import=self._save_import))

    def _save_import(self, i, level):
        self.store[self.names[i]] = level.to_dict()
        self.app.storage.mark_dirty()
        self.refresh()
        self.sel = i
        self.app.audio.play("confirm")
        self.app.toasts.show(f"Level imported into slot {i + 1}", theme.ACCENT, "check")

    def update(self, dt):
        self.time += dt
        inp = self.app.input
        n = len(self.names)
        if inp.nav("left"):
            self.sel = (self.sel - 1) % n
            self.app.audio.play("ui_move")
        if inp.nav("right"):
            self.sel = (self.sel + 1) % n
            self.app.audio.play("ui_move")
        mx, my = inp.mouse_pos
        pointer = inp.last_device in ("mouse", "touch")
        for i in range(n):
            r = self.card_rect(i)
            over = pointer and r.collidepoint(mx, my)
            if over and inp.mouse_moved and self.sel != i:
                self.sel = i
                self.app.audio.play("ui_move", cooldown=0.05)
            self.hover[i] = damp(self.hover[i], 1.0 if i == self.sel else 0.0, 14, dt)
            if over and inp.clicked(1):
                inp.consume()
                filled = self._maps[self.names[i]] is not None
                if self.allow_delete and filled and self._delete_rect(r).collidepoint(mx, my):
                    self.delete(i)
                elif self.share_id and filled and self._copy_rect(r).collidepoint(mx, my):
                    self.copy_code(i)
                else:
                    self.pick(i)
                return
        if self.share_id:
            over_import = pointer and self.import_rect.collidepoint(mx, my)
            self.import_hover = damp(self.import_hover, 1.0 if over_import else 0.0, 16, dt)
            if over_import and inp.clicked(1):
                inp.consume()
                self.import_code()
                return
        if inp.pressed("confirm"):
            inp.consume()
            self.pick(self.sel)
        elif self.allow_delete and (inp.key_pressed(pygame.K_DELETE) or inp.key_pressed(pygame.K_x)):
            self.delete(self.sel)
        elif self.share_id and inp.key_pressed(pygame.K_c):
            self.copy_code(self.sel)
        elif self.share_id and inp.key_pressed(pygame.K_v):
            self.import_code()

    def _delete_rect(self, card):
        return pygame.Rect(card.right - 52, card.y + 12, 40, 40)

    def _copy_rect(self, card):
        # sits where the bin would be when slots cannot be deleted
        return pygame.Rect(card.right - (100 if self.allow_delete else 52), card.y + 12, 40, 40)

    def draw(self, surf):
        draw_vtext(surf, self.title, (640, 92), 28, theme.TEXT, anchor="center", weight=1.25)
        if self.subtitle:
            draw_text(surf, self.subtitle, (640, 138), 17, theme.TEXT_DIM, anchor="center")
        for i, name in enumerate(self.names):
            r = self.card_rect(i)
            h = round(self.hover[i] * 6) / 6
            body = r.move(0, -int(6 * h))
            usable = self.usable(i)
            draw.shadow(surf, body, 20, blur=20, offset=(0, 10), alpha=int(80 + 60 * h))
            draw.round_rect(surf, body, theme.mix(theme.SURFACE, theme.SURFACE_2, h), theme.RADIUS_L)
            if i == self.sel:
                draw.outline_rect(surf, body.inflate(8, 8), (*theme.FOCUS, 255), theme.RADIUS_L + 4, 2)
            m = self._maps[name]
            prev = pygame.Rect(body.x + 16, body.y + 16, body.w - 32, 150)
            draw.round_rect(surf, prev, theme.BG, 12)
            if m is not None:
                surf.blit(self._previews[name], prev.topleft)
            else:
                icons.draw_icon(surf, "plus" if self.allow_empty else "lock", prev.center, 40, theme.TEXT_FAINT)
            draw_vtext(surf, f"Slot {i + 1}", (body.x + 20, body.y + 196), 18, theme.TEXT, anchor="midleft",
                       weight=1.2)
            if m is not None:
                info = f"{m.cols} x {m.rows} tiles · {len(m.entities)} objects"
            else:
                info = "Empty: start from a fresh map" if self.allow_empty else "Empty"
            draw_text(surf, info, (body.x + 20, body.y + 228), 15, theme.TEXT_DIM, anchor="midleft")
            btn = pygame.Rect(body.x + 16, body.bottom - 68, body.w - 32, 52)
            if usable:
                fill = theme.mix(theme.PRIMARY, theme.WHITE, h) if i == self.sel else theme.mix(
                    theme.SURFACE_2, theme.SURFACE_3, h)
                draw.round_rect(surf, btn, fill, theme.RADIUS_M)
                fg = theme.TEXT_DARK if i == self.sel else theme.TEXT
                label = self.action if m is not None or self.action != "Edit" else "Create"
                icon_name = "play" if self.action != "Edit" else ("brush" if m is not None else "plus")
                w = 22 + 9 + measure(label, 15, 1.05)
                icons.draw_icon(surf, icon_name, (btn.centerx - w / 2 + 11, btn.centery), 22, fg)
                draw_vtext(surf, label, (btn.centerx - w / 2 + 31, btn.centery), 15, fg, anchor="midleft",
                           weight=1.05)
            else:
                draw.round_rect(surf, btn, theme.SURFACE_2, theme.RADIUS_M)
                draw_text(surf, "Empty", btn.center, 15, theme.TEXT_FAINT, anchor="center")
            if self.allow_delete and m is not None:
                dr = self._delete_rect(body)
                draw.circle(surf, (*theme.BG, 210), dr.center, 18)
                icons.draw_icon(surf, "trash", dr.center, 20, theme.mix(theme.TEXT_DIM, theme.RED, 0.5))
            if self.share_id and m is not None:
                cr = self._copy_rect(body)
                draw.circle(surf, (*theme.BG, 210), cr.center, 18)
                icons.draw_icon(surf, "copy", cr.center, 19, theme.TEXT_DIM)
        dev = self.app.input.last_device
        if dev in ("keyboard", "gamepad"):
            hints = [("Arrows", "Choose"), ("Enter", "Open")] + ([("X", "Delete")] if self.allow_delete else [])
            if self.share_id:
                hints += [("C", "Copy code"), ("V", "Paste code")]
            hints.append(("Esc", "Menu"))
            keycaps(surf, hints, (640 - keycaps_width(hints) / 2, 572))
        else:
            parts = ["Click a slot to open it"]
            if self.share_id:
                parts.append("the copy icon shares it")
            if self.allow_delete:
                parts.append("the bin deletes it")
            draw_text(surf, "  ·  ".join(parts), (640, 572), 15, theme.TEXT_FAINT, anchor="center")
        if self.share_id:
            self._draw_import(surf)

    def _draw_import(self, surf):
        r = self.import_rect
        h = self.import_hover
        body = r.move(0, -int(round(2 * h)))
        draw.round_rect(surf, body, theme.mix(theme.SURFACE_2, theme.SURFACE_3, h), body.h // 2)
        label = "Paste a level code"
        w = 20 + 9 + measure(label, 14, 1.05)
        icons.draw_icon(surf, "paste", (body.centerx - w / 2 + 10, body.centery), 20, theme.TEXT)
        draw_vtext(surf, label, (body.centerx - w / 2 + 29, body.centery), 14, theme.TEXT, anchor="midleft",
                   weight=1.05)

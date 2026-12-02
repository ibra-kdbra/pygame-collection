"""Tile maps for platformers and top-down games.

Provides the grid itself, axis-separated collision for moving bodies (solid
tiles, one-way platforms), area queries for hazards and pickups, chunked
pre-rendering, a smooth follow camera, and a compact JSON format for levels.

Levels made in the editor are untrusted input: ``TileMap.from_dict`` checks
every field against limits and the game's own tile/entity vocabulary and
raises ``LevelError`` on anything unexpected.
"""

from __future__ import annotations

import math
import re

import pygame

# Tile ids are stored as one character each, so a row of the map is a string.
ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
MAX_TILE_ID = len(ALPHABET) - 1
_CODE = {ch: i for i, ch in enumerate(ALPHABET)}

MAX_COLS = 400
MAX_ROWS = 120
MAX_ENTITIES = 600
FORMAT_VERSION = 1

_SLOT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,23}$")
_ENTITY_RE = re.compile(r"^[a-z][a-z0-9_]{0,23}$")

EMPTY, SOLID, PLATFORM, HAZARD, LADDER, WATER, DECOR = "empty", "solid", "platform", "hazard", "ladder", "water", "decor"


class LevelError(ValueError):
    """Raised when level data is malformed or outside the allowed limits."""


def valid_slot(name) -> bool:
    """Slot names address saved levels; they are never used as file paths."""
    return isinstance(name, str) and bool(_SLOT_RE.match(name))


class Body:
    """Axis-aligned box that moves through a tile map (position is the top-left)."""

    __slots__ = ("x", "y", "w", "h", "vx", "vy", "on_ground", "hit_left", "hit_right", "hit_ceiling",
                 "drop_through")

    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = float(x), float(y), float(w), float(h)
        self.vx = self.vy = 0.0
        self.on_ground = self.hit_left = self.hit_right = self.hit_ceiling = False
        self.drop_through = False

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(int(self.x), int(self.y), int(self.w), int(self.h))

    @property
    def center(self):
        return (self.x + self.w / 2, self.y + self.h / 2)

    @property
    def bottom(self):
        return self.y + self.h


class TileMap:
    """A ``cols x rows`` grid of small integer tile ids plus entities and metadata.

    ``kinds`` maps tile ids to behaviour (``SOLID``, ``PLATFORM``, ``HAZARD``,
    ``LADDER``, ``WATER``, ``DECOR``); any id not listed is solid, 0 is empty.
    """

    def __init__(self, cols: int, rows: int, tile: int = 32, kinds: dict | None = None, solid_edges: bool = True):
        if not (1 <= cols <= MAX_COLS and 1 <= rows <= MAX_ROWS):
            raise LevelError("map size out of range")
        self.cols, self.rows, self.tile = cols, rows, tile
        self.grid = [bytearray(cols) for _ in range(rows)]
        self.kinds = {0: EMPTY}
        if kinds:
            self.kinds.update(kinds)
        self.solid_edges = solid_edges
        self.entities: list[dict] = []
        self.meta: dict = {}
        self._chunks: dict = {}
        self._chunk_area: dict = {}  # opaque part of each chunk; empty sky is never blitted
        self._dirty_chunks: set = set()
        self._drawer = None
        self._chunk_px = 512

    # ------------------------------------------------------------------ grid access
    @property
    def width(self) -> int:
        return self.cols * self.tile

    @property
    def height(self) -> int:
        return self.rows * self.tile

    def in_bounds(self, c: int, r: int) -> bool:
        return 0 <= c < self.cols and 0 <= r < self.rows

    def get(self, c: int, r: int) -> int:
        if 0 <= c < self.cols and 0 <= r < self.rows:
            return self.grid[r][c]
        return 0

    def set(self, c: int, r: int, value: int) -> bool:
        """Change one tile; returns True if anything changed."""
        if not (0 <= c < self.cols and 0 <= r < self.rows) or not (0 <= value <= MAX_TILE_ID):
            return False
        if self.grid[r][c] == value:
            return False
        self.grid[r][c] = value
        self._mark_dirty(c, r)
        return True

    def kind(self, tile_id: int) -> str:
        return self.kinds.get(tile_id, SOLID)

    def kind_at(self, c: int, r: int) -> str:
        if not (0 <= c < self.cols):
            return SOLID if self.solid_edges and 0 <= r < self.rows else EMPTY
        if not (0 <= r < self.rows):
            return EMPTY
        return self.kinds.get(self.grid[r][c], SOLID)

    def is_solid(self, c: int, r: int) -> bool:
        return self.kind_at(c, r) == SOLID

    def cell_at(self, x: float, y: float) -> tuple[int, int]:
        return int(math.floor(x / self.tile)), int(math.floor(y / self.tile))

    def cell_rect(self, c: int, r: int) -> pygame.Rect:
        t = self.tile
        return pygame.Rect(c * t, r * t, t, t)

    def neighbours_mask(self, c: int, r: int, same=None) -> int:
        """4-bit mask of matching neighbours (1 up, 2 right, 4 down, 8 left) for edge-aware drawing."""
        if same is None:
            def same(cc, rr):
                return self.kind_at(cc, rr) == SOLID
        return ((1 if same(c, r - 1) else 0) | (2 if same(c + 1, r) else 0)
                | (4 if same(c, r + 1) else 0) | (8 if same(c - 1, r) else 0))

    def resize(self, cols: int, rows: int) -> None:
        """Grow or shrink the map, keeping existing tiles anchored to the bottom-left."""
        cols = max(1, min(MAX_COLS, cols))
        rows = max(1, min(MAX_ROWS, rows))
        dr = rows - self.rows
        new = [bytearray(cols) for _ in range(rows)]
        for r in range(self.rows):
            nr = r + dr
            if 0 <= nr < rows:
                row = self.grid[r]
                n = min(cols, self.cols)
                new[nr][:n] = row[:n]
        self.entities = [dict(e, r=e["r"] + dr) for e in self.entities
                         if 0 <= e["c"] < cols and 0 <= e["r"] + dr < rows]
        self.grid, self.cols, self.rows = new, cols, rows
        self.invalidate()

    def flood_fill(self, c: int, r: int, value: int, limit: int = 20000) -> int:
        """Fill the connected area of equal tiles; returns the number of tiles changed."""
        if not self.in_bounds(c, r):
            return 0
        target = self.grid[r][c]
        if target == value:
            return 0
        stack = [(c, r)]
        changed = 0
        while stack and changed < limit:
            x, y = stack.pop()
            if not self.in_bounds(x, y) or self.grid[y][x] != target:
                continue
            self.grid[y][x] = value
            self._mark_dirty(x, y)
            changed += 1
            stack += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        return changed

    # ------------------------------------------------------------------ entities
    def entity_at(self, c: int, r: int):
        for e in self.entities:
            if e["c"] == c and e["r"] == r:
                return e
        return None

    def place_entity(self, kind: str, c: int, r: int, unique: bool = False, **extra) -> dict | None:
        if not self.in_bounds(c, r) or len(self.entities) >= MAX_ENTITIES:
            return None
        self.remove_entity(c, r)
        if unique:
            self.entities = [e for e in self.entities if e["type"] != kind]
        e = {"type": kind, "c": c, "r": r, **extra}
        self.entities.append(e)
        return e

    def remove_entity(self, c: int, r: int) -> bool:
        before = len(self.entities)
        self.entities = [e for e in self.entities if not (e["c"] == c and e["r"] == r)]
        return len(self.entities) != before

    def find(self, kind: str) -> list[dict]:
        return [e for e in self.entities if e["type"] == kind]

    def entity_pos(self, e: dict, anchor: str = "midbottom") -> tuple[float, float]:
        """World position of an entity's cell (centre bottom by default)."""
        r = self.cell_rect(e["c"], e["r"])
        return getattr(r, anchor)

    # ------------------------------------------------------------------ physics
    def move(self, b: Body, dx: float, dy: float) -> Body:
        """Move a body by (dx, dy) pixels, stopping at solid tiles.

        X and Y are resolved separately and long moves are split into steps
        shorter than half a tile, so fast bodies never tunnel through walls.
        One-way platforms only stop a body that is falling onto them from
        above and has ``drop_through`` off.
        """
        b.on_ground = b.hit_left = b.hit_right = b.hit_ceiling = False
        steps = int(max(abs(dx), abs(dy)) / (self.tile * 0.45)) + 1
        sx, sy = dx / steps, dy / steps
        for _ in range(steps):
            if sx:
                self._move_x(b, sx)
            if sy:
                self._move_y(b, sy)
        return b

    def _rows_of(self, b):
        t = self.tile
        return range(int(math.floor(b.y / t)), int(math.floor((b.y + b.h - 0.01) / t)) + 1)

    def _cols_of(self, b):
        t = self.tile
        return range(int(math.floor(b.x / t)), int(math.floor((b.x + b.w - 0.01) / t)) + 1)

    def _move_x(self, b, dx):
        b.x += dx
        t = self.tile
        if dx > 0:
            c = int(math.floor((b.x + b.w - 0.01) / t))
            if any(self.kind_at(c, r) == SOLID for r in self._rows_of(b)):
                b.x = c * t - b.w
                b.hit_right = True
        else:
            c = int(math.floor(b.x / t))
            if any(self.kind_at(c, r) == SOLID for r in self._rows_of(b)):
                b.x = (c + 1) * t
                b.hit_left = True

    def _move_y(self, b, dy):
        t = self.tile
        prev_bottom = b.y + b.h
        b.y += dy
        if dy > 0:
            r = int(math.floor((b.y + b.h - 0.01) / t))
            top = r * t
            for c in self._cols_of(b):
                k = self.kind_at(c, r)
                if k == SOLID or (k == PLATFORM and not b.drop_through and prev_bottom <= top + 0.5):
                    b.y = top - b.h
                    b.on_ground = True
                    return
        else:
            r = int(math.floor(b.y / t))
            if any(self.kind_at(c, r) == SOLID for c in self._cols_of(b)):
                b.y = (r + 1) * t
                b.hit_ceiling = True

    def grounded(self, b: Body) -> bool:
        """True when a solid tile or platform is directly under the body."""
        t = self.tile
        r = int(math.floor((b.y + b.h + 1) / t))
        top = r * t
        for c in self._cols_of(b):
            k = self.kind_at(c, r)
            if k == SOLID or (k == PLATFORM and b.y + b.h <= top + 0.5 and not b.drop_through):
                return True
        return False

    def query(self, rect, kind: str) -> list[tuple[int, int]]:
        """Cells of the given kind overlapping ``rect`` (x, y, w, h)."""
        x, y, w, h = rect
        t = self.tile
        out = []
        for r in range(int(math.floor(y / t)), int(math.floor((y + h - 0.01) / t)) + 1):
            for c in range(int(math.floor(x / t)), int(math.floor((x + w - 0.01) / t)) + 1):
                if self.in_bounds(c, r) and self.kinds.get(self.grid[r][c], SOLID) == kind:
                    out.append((c, r))
        return out

    def touches(self, rect, kind: str) -> bool:
        return bool(self.query(rect, kind))

    def line_of_sight(self, a, b, step: float | None = None) -> bool:
        """True when no solid tile lies on the segment from a to b."""
        ax, ay = a
        bx, by = b
        dist = math.hypot(bx - ax, by - ay)
        step = step or self.tile / 3
        n = max(1, int(dist / step))
        for i in range(1, n):
            k = i / n
            c, r = self.cell_at(ax + (bx - ax) * k, ay + (by - ay) * k)
            if self.kind_at(c, r) == SOLID:
                return False
        return True

    # ------------------------------------------------------------------ rendering
    def set_drawer(self, drawer, chunk_px: int = 512) -> None:
        """Register ``drawer(surface, tile_id, rect, c, r, tilemap)`` used to pre-render chunks."""
        self._drawer = drawer
        self._chunk_px = chunk_px
        self.invalidate()

    def invalidate(self) -> None:
        self._chunks.clear()
        self._chunk_area.clear()
        self._dirty_chunks.clear()

    def _mark_dirty(self, c, r):
        if self._drawer is None:
            return
        per = max(1, self._chunk_px // self.tile)
        # Neighbours may change their edge decoration too, so refresh adjacent chunks.
        for dc in (-1, 0, 1):
            for dr in (-1, 0, 1):
                self._dirty_chunks.add(((c + dc) // per, (r + dr) // per))

    def prewarm(self, rect: pygame.Rect | None = None) -> None:
        """Render the chunks under ``rect`` (world pixels; default: the whole map) now, so
        the first scroll over them does not hitch."""
        if self._drawer is None:
            return
        per_px = max(1, self._chunk_px // self.tile) * self.tile
        area = rect or pygame.Rect(0, 0, self.cols * self.tile, self.rows * self.tile)
        for cy in range(max(0, area.top // per_px), (area.bottom - 1) // per_px + 1):
            for cx in range(max(0, area.left // per_px), (area.right - 1) // per_px + 1):
                if (cx, cy) not in self._chunks or (cx, cy) in self._dirty_chunks:
                    self._render_chunk(cx, cy)
                    self._dirty_chunks.discard((cx, cy))

    def _render_chunk(self, cx, cy):
        per = max(1, self._chunk_px // self.tile)
        t = self.tile
        surf = self._chunks.get((cx, cy))
        if surf is None:
            surf = pygame.Surface((per * t, per * t), pygame.SRCALPHA)
            self._chunks[(cx, cy)] = surf
        else:
            surf.fill((0, 0, 0, 0))
        for r in range(cy * per, min(self.rows, (cy + 1) * per)):
            row = self.grid[r]
            for c in range(cx * per, min(self.cols, (cx + 1) * per)):
                v = row[c]
                if v:
                    self._drawer(surf, v, pygame.Rect((c - cx * per) * t, (r - cy * per) * t, t, t), c, r, self)
        self._chunk_area[(cx, cy)] = surf.get_bounding_rect()
        return surf

    def draw(self, surf: pygame.Surface, offset=(0, 0)) -> None:
        """Blit the visible pre-rendered chunks. ``offset`` is the camera offset (usually negative)."""
        if self._drawer is None:
            return
        ox, oy = int(offset[0]), int(offset[1])
        per = max(1, self._chunk_px // self.tile)
        size = per * self.tile
        sw, sh = surf.get_size()
        c0, c1 = max(0, (-ox) // size), min((self.cols - 1) // per, (sw - ox) // size)
        r0, r1 = max(0, (-oy) // size), min((self.rows - 1) // per, (sh - oy) // size)
        for cy in range(r0, r1 + 1):
            for cx in range(c0, c1 + 1):
                key = (cx, cy)
                chunk = self._chunks.get(key)
                if chunk is None or key in self._dirty_chunks:
                    chunk = self._render_chunk(cx, cy)
                    self._dirty_chunks.discard(key)
                area = self._chunk_area.get(key)
                if area is None:  # an empty Rect is falsy, so test for None explicitly
                    area = self._chunk_area[key] = chunk.get_bounding_rect()
                if area.w:
                    surf.blit(chunk, (cx * size + ox + area.x, cy * size + oy + area.y), area)

    # ------------------------------------------------------------------ serialisation
    def to_dict(self) -> dict:
        return {
            "version": FORMAT_VERSION,
            "cols": self.cols,
            "rows": self.rows,
            "tiles": ["".join(ALPHABET[v] for v in row) for row in self.grid],
            "entities": [dict(e) for e in self.entities],
            "meta": dict(self.meta),
        }

    @classmethod
    def from_dict(cls, data, tile: int = 32, kinds: dict | None = None, allowed_tiles=None,
                  allowed_entities=None, solid_edges: bool = True) -> TileMap:
        """Build a map from untrusted JSON data, validating everything."""
        if not isinstance(data, dict):
            raise LevelError("level must be an object")
        cols, rows = data.get("cols"), data.get("rows")
        if not (isinstance(cols, int) and isinstance(rows, int)) or isinstance(cols, bool) or isinstance(rows, bool):
            raise LevelError("bad size")
        if not (1 <= cols <= MAX_COLS and 1 <= rows <= MAX_ROWS):
            raise LevelError("size out of range")
        tiles = data.get("tiles")
        if not isinstance(tiles, list) or len(tiles) != rows:
            raise LevelError("bad tile rows")
        tm = cls(cols, rows, tile, kinds, solid_edges)
        allowed = set(allowed_tiles) if allowed_tiles is not None else None
        for r, line in enumerate(tiles):
            if not isinstance(line, str) or len(line) != cols:
                raise LevelError(f"bad row {r}")
            row = tm.grid[r]
            for c, ch in enumerate(line):
                v = _CODE.get(ch)
                if v is None or (allowed is not None and v and v not in allowed):
                    raise LevelError(f"unknown tile at {c},{r}")
                row[c] = v
        ents = data.get("entities", [])
        if not isinstance(ents, list) or len(ents) > MAX_ENTITIES:
            raise LevelError("bad entities")
        for e in ents:
            if not isinstance(e, dict):
                raise LevelError("bad entity")
            kind, c, r = e.get("type"), e.get("c"), e.get("r")
            if not isinstance(kind, str) or not _ENTITY_RE.match(kind):
                raise LevelError("bad entity type")
            if allowed_entities is not None and kind not in allowed_entities:
                raise LevelError(f"unknown entity {kind}")
            if not (isinstance(c, int) and isinstance(r, int)) or not tm.in_bounds(c, r):
                raise LevelError("entity out of bounds")
            clean = {"type": kind, "c": c, "r": r}
            v = e.get("v")
            if isinstance(v, int) and not isinstance(v, bool) and -9999 <= v <= 9999:
                clean["v"] = v
            tm.entities.append(clean)
        meta = data.get("meta", {})
        if isinstance(meta, dict):
            for k, v in list(meta.items())[:16]:
                if isinstance(k, str) and len(k) <= 24 and isinstance(v, (str, int, float, bool)):
                    tm.meta[k] = v[:64] if isinstance(v, str) else v
        return tm

    @classmethod
    def from_ascii(cls, lines, legend: dict, entities: dict | None = None, tile: int = 32,
                   kinds: dict | None = None, solid_edges: bool = True) -> TileMap:
        """Build a map from ASCII art. ``legend`` maps characters to tile ids,
        ``entities`` maps characters to entity types (the cell itself stays empty).
        Unknown characters are empty. Rows are padded to the longest line.
        """
        if isinstance(lines, str):
            lines = lines.strip("\n").split("\n")
        rows = len(lines)
        cols = max(len(ln) for ln in lines)
        tm = cls(cols, rows, tile, kinds, solid_edges)
        entities = entities or {}
        for r, line in enumerate(lines):
            for c, ch in enumerate(line):
                if ch in entities:
                    tm.entities.append({"type": entities[ch], "c": c, "r": r})
                else:
                    tm.grid[r][c] = legend.get(ch, 0)
        return tm


class Camera2D:
    """Smooth follow camera clamped to the world, with look-ahead.

    ``offset`` is what to add to world coordinates when drawing.
    """

    def __init__(self, view_size, world_size, rate: float = 7.0):
        self.vw, self.vh = view_size
        self.ww, self.wh = world_size
        self.x = 0.0
        self.y = 0.0
        self.rate = rate

    def set_world(self, world_size):
        self.ww, self.wh = world_size

    def _clamp(self, x, y):
        x = min(max(0.0, x), max(0.0, self.ww - self.vw)) if self.ww > self.vw else (self.ww - self.vw) / 2
        y = min(max(0.0, y), max(0.0, self.wh - self.vh)) if self.wh > self.vh else (self.wh - self.vh) / 2
        return x, y

    def snap(self, tx, ty):
        self.x, self.y = self._clamp(tx - self.vw / 2, ty - self.vh / 2)

    def follow(self, tx, ty, dt, lead_x: float = 0.0, lead_y: float = 0.0) -> None:
        gx, gy = self._clamp(tx - self.vw / 2 + lead_x, ty - self.vh / 2 + lead_y)
        k = 1 - math.exp(-self.rate * dt)
        self.x += (gx - self.x) * k
        self.y += (gy - self.y) * k

    @property
    def offset(self) -> tuple[int, int]:
        return (-round(self.x), -round(self.y))

    def to_world(self, sx, sy):
        return (sx + self.x, sy + self.y)

    def visible(self, rect, margin: int = 64) -> bool:
        x, y, w, h = rect
        return (x + w > self.x - margin and x < self.x + self.vw + margin
                and y + h > self.y - margin and y < self.y + self.vh + margin)

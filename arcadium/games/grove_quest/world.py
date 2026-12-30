"""World data for Grove Quest: tile vocabulary, room layouts (ASCII) and the room graph.

Every room is 20x10 tiles. Overworld rooms are framed automatically: the
18x8 interior is written by hand (in groups of six columns so it is easy to
count) and the border gets standard two-tile exits that line up with the
neighbouring room. Gaps are at columns 9-10 (north/south) and rows 4-5
(east/west).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ...core.tilemap import DECOR, HAZARD, TileMap

TILE = 64
COLS, ROWS = 20, 10
ROOM_W, ROOM_H = COLS * TILE, ROWS * TILE      # 1280 x 640
HUD_H = 80

# --- tile ids -------------------------------------------------------------
(GROUND, PATH, TREE, WATER, BUSH, ROCK, WALL, DOOR, RING_GATE, BOSS_DOOR, CHEST, CHEST_OPEN, CRACK,
 CRYSTAL, CRYSTAL_ON, PLATE, PLATE_ON, GATE, GATE_OPEN, SPIKES, STAIRS_DOWN, STAIRS_UP, TALL, BRIDGE,
 TORCH, SIGN, PILLAR, STATUE, FLOWERS, RUBBLE, DOORWAY) = range(31)

LEGEND = {
    ".": GROUND, ",": PATH, "T": TREE, "~": WATER, "b": BUSH, "o": ROCK, "#": WALL, "D": DOOR,
    "G": RING_GATE, "K": BOSS_DOOR, "C": CHEST, "x": CRACK, "s": CRYSTAL, "p": PLATE, "g": GATE,
    "^": SPIKES, ">": STAIRS_DOWN, "<": STAIRS_UP, "h": TALL, "j": BRIDGE, "w": TORCH, "?": SIGN,
    "i": PILLAR, "u": STATUE, "y": FLOWERS,
}
ENTITY_CHARS = {
    "P": "start", "S": "slime", "R": "crawler", "F": "flower", "V": "bat", "N": "knight", "B": "boss",
    "M": "merchant", "e": "seeds",
}
# Everything not listed is solid. Walkable decoration is DECOR; spikes hurt.
KINDS = {
    PATH: DECOR, PLATE: DECOR, PLATE_ON: DECOR, GATE_OPEN: DECOR, SPIKES: HAZARD, STAIRS_DOWN: DECOR,
    STAIRS_UP: DECOR, TALL: DECOR, BRIDGE: DECOR, FLOWERS: DECOR, RUBBLE: DECOR, DOORWAY: DECOR,
}
CUTTABLE = (BUSH, TALL)
WALKABLE = {GROUND, PATH, PLATE, PLATE_ON, GATE_OPEN, SPIKES, STAIRS_DOWN, STAIRS_UP, TALL, BRIDGE, FLOWERS,
            RUBBLE, DOORWAY}


@dataclass
class RoomDef:
    id: str
    name: str
    region: str                 # "over" or "dun"
    pos: tuple
    theme: str                  # "forest" or "dungeon"
    rows: list
    chests: list = field(default_factory=list)
    signs: list = field(default_factory=list)
    warps: dict = field(default_factory=dict)      # char -> (room id, col, row) landing cell
    exits: str = ""


def _frame(interior, exits, border, edits=None):
    rows = ["".join(r.split()) for r in interior]
    if len(rows) != 8 or any(len(r) != 18 for r in rows):
        raise ValueError("interior must be 8 rows of 18 columns")
    grid = [list(border * COLS)]
    grid += [list(border + r + border) for r in rows]
    grid.append(list(border * COLS))
    if "N" in exits:
        grid[0][9] = grid[0][10] = "."
    if "S" in exits:
        grid[-1][9] = grid[-1][10] = "."
    if "W" in exits:
        grid[4][0] = grid[5][0] = "."
    if "E" in exits:
        grid[4][-1] = grid[5][-1] = "."
    for (c, r), ch in (edits or {}).items():
        grid[r][c] = ch
    return ["".join(r) for r in grid]


# Overworld links: pairs of grid cells that connect (all neighbours except those not listed).
_OW_BLOCKED: set = set()


def _ow_exits(x, y):
    out = ""
    for ch, dx, dy in (("N", 0, -1), ("E", 1, 0), ("S", 0, 1), ("W", -1, 0)):
        nx, ny = x + dx, y + dy
        if 0 <= nx < 4 and 0 <= ny < 4 and ((x, y), (nx, ny)) not in _OW_BLOCKED:
            out += ch
    return out


ROOMS: dict[str, RoomDef] = {}


def _ow(x, y, name, interior, chests=(), signs=(), warps=None, edits=None):
    rid = f"ow_{x}_{y}"
    ex = _ow_exits(x, y)
    ROOMS[rid] = RoomDef(rid, name, "over", (x, y), "forest", _frame(interior, ex, "T", edits),
                         list(chests), [list(s) for s in signs], warps or {}, ex)


def _dg(n, name, pos, interior, exits, chests=(), signs=(), warps=None, edits=None):
    rid = f"dg_{n}"
    ROOMS[rid] = RoomDef(rid, name, "dun", pos, "dungeon", _frame(interior, exits, "#", edits),
                         list(chests), [list(s) for s in signs], warps or {}, exits)


# ---------------------------------------------------------------- overworld
_ow(0, 0, "Mossy Ruins", [
    "###### #..... ......",
    "#.C... x..... ..b...",
    "#..... #..... ......",
    "###### #,,,,, ,,,,,,",
    "...... ,,,,,, ,,,,,,",
    "...... ..,,.. .R....",
    "..R... ..,,.. ..b...",
    ".T.... ..,,.. ...T..",
], chests=["cloak"], signs=[])

_ow(1, 0, "Thorn Gate", [
    "...... ##>>## ......",
    "...... #....# ......",
    "...?.. ##GG## ......",
    ",,,,,, ,,,,,, ,,,,,,",
    ",,,,,, ,,,,,, ,,,,,,",
    "..T... ..,,.. ...T..",
    ".R.... ..,,.. ....R.",
    "..b... ..,,.. ..b...",
], signs=[["The Thorn Gate sleeps behind a living lock.", "Only a key ring can wake it. Find one, warden."]],
    warps={">": ("dg_1", 2, 5)})

_ow(2, 0, "Whisper Falls", [
    "..T... ..b... ~~~...",
    "...... ...... ~~~.F.",
    "..b... ...... ~~~..e",
    ",,,,,, ,,,,,, jjj,,,",
    ",,,,,, ,,,,,, jjj,,,",
    "...... ..,,.. ~~~...",
    ".b.... ..,,.. ~~~.F.",
    "..T... ..,,.. ~~~...",
], signs=[])

_ow(3, 0, "Cliffside Lookout", [
    "..T... ...... ~~....",
    "...... ...... ~~.C..",
    "..?... ...... ~~....",
    ",,,,,, ,,,,,, ~~~~~~",
    ",,,,,, ,,,,,, ......",
    "...... ..,,.. ..u...",
    ".b.... ..,,.. ......",
    "..T... ..,,.. ...T..",
], chests=["heart"], signs=[["An old lookout. A cloak lets you dash over two tiles of water.", "Press the item button to dash."]])

_ow(0, 1, "Old Orchard", [
    "..T... ..,,.. ..T...",
    "...S.. ..,,.. ....b.",
    ".T..T. ..,,.. .T..T.",
    "...... ,,,,,, ,,,,,,",
    "...... ,,,,,, ,,,,,,",
    ".T..T. ..,,.. .T..T.",
    "..... S..,,.. ....b.",
    "..T... ..,,.. ..T...",
])

_ow(1, 1, "Crossroads", [
    "..T... ..,,.. ..T...",
    ".b.... ..,,.. ....b.",
    "..F... ..,,.. ...F..",
    ",,,,,, ,,,,,, ,,,,,,",
    ",,,,,, ,,,,,, ,,,,,,",
    "...... ..,,.. ......",
    ".?.... ..,,.. ..b...",
    "..T... ..,,.. ...T..",
], signs=[["North: the Thorn Gate. East: the Lily Pond.", "South: Warden's Rest. West: the Old Orchard."]])

_ow(2, 1, "Lily Pond", [
    "..T... ..,,.. ..T...",
    "..b... ..,,.. ...b..",
    ".....~ ~~~~~~ ~.....",
    ",,,,,~ ~.C..~ ~,,,,,",
    ",,,,,~ ~....~ ~,,,,,",
    ".....~ ~~~~~~ ~.....",
    "..b... ..,,.. ...b..",
    "..T... ..,,.. ..T...",
], chests=["keyring"], signs=[])

_ow(3, 1, "Slime Meadow", [
    "hhh... ..,,.. .#####",
    "hh.... ...... .x.C.#",
    "h..hS. .h.... .#...#",
    ",,,,,, ,,,,,, .#####",
    ",,,,,, ,,,,,, ......",
    "..h.h. ..,,.. h.S..h",
    ".S..h. h.,,.h ..hh..",
    "h..... ..,,.. ..S.hh",
], chests=["seeds50"])

_ow(0, 2, "Fern Hollow", [
    "~~~~~~ ..,,.. #####.",
    "~~~~~~ ?.,,.. #.C.#.",
    "~~s~~~ ..,,.. ##g##.",
    "~~~~~~ ,,,,,, ,,,,,,",
    "~~~~~~ ,,,,,, ,,,,,,",
    "~~~~~~ ..,,.. .R....",
    "bb.... ..,,.. ...R..",
    "b..... ..,,.. ......",
], chests=["bombs"], signs=[["Crystals wake when struck. Some sit beyond the water.", "Seeds fly farther than blades."]])

_ow(1, 2, "Warden's Rest", [
    "T..b.. ..,,.. ....T.",
    "...... ..,,.. ..b...",
    "..?... ..,,.. ......",
    ",,,,,, ,,,,,, ,,,,,,",
    ",,,,,, ,P,,,, ,,,,,,",
    "...T.. ..,,.. .b....",
    ".b.... ..,,.. ...T..",
    "..T... ..,,.. ..b...",
], signs=[["Warden, the grove is sick and the roots are grey.", "Move with WASD or arrows. Strike with Space or J.",
           "Bushes hide seeds and hearts. South lies a sealed chest."]])

_ow(2, 2, "Market Glade", [
    "...... ..,,.. ..T...",
    ".y.y.. ..,,.. ...y..",
    "..?... ..,,.. .M....",
    ",,,,,, ,,,,,, ,,,,,,",
    ",,,,,, ,,,,,, ,,,,,,",
    "...... ..,,.. ......",
    ".y..y. ..,,.. .y..y.",
    "..T... ..,,.. ...T..",
], signs=[["Peddler Moss trades seeds for useful things.", "Stand close to his cart and press attack."]])

_ow(3, 2, "Bramble Maze", [
    "bbb.b. ..,,.. ######",
    "b.bb.b b.,,.b #.C..#",
    "..b..b ..,,.. ##g###",
    ",,,,,, ,,,,,, ,,,,,,",
    ",,,,,, ,,,,,, ,,,,,,",
    "bb.b.b ..,,.. b.bb.b",
    "p.bb.. b.,,.b ..bp.b",
    "bb..bb ..,,.. bb..bb",
], chests=["heart"], signs=[])

_ow(0, 3, "Sunken Roots", [
    "~~~... ..,,.. .~~~~~",
    "~~~... ..,,.. .jj.C~",
    "...... ..,,.. .~~~~~",
    ",,,,,, ,,,,,, ,,,,,,",
    ",,,,,, ,,,,,, ,,,,,,",
    "...... ..,,.. ......",
    "..~~.. ..,V.. ......",
    "..~~.. ..,,.. ...b..",
], chests=["seeds30"])

_ow(1, 3, "Sling Grotto", [
    "T..... ..,,.. ....bb",
    "..bb.. ..,,.. ...b..",
    "...... ..,,.. ..S...",
    ",,,,,, ,,,,,, ,,,,,,",
    ",,,,,, ,,,,,, ,,,,,,",
    ".bbb.. ...,.. .S.b..",
    ".bCb.. ...,.. ....T.",
    ".bbb.. ...,.. ...T..",
], chests=["sling"])

_ow(2, 3, "Bat Hollow", [
    "..o... ..,,.. ...o..",
    ".b.... ..,,.. ....b.",
    "..V... ..,,.. ...V..",
    ",,,,,, ,,,,,, ,,,,,,",
    ",,,,,, ,,,,,, ,,,,,,",
    "..o... ..,,.. ..o...",
    "...b.. ..,,.. .V.b..",
    ".o.... ...... ....o.",
])

_ow(3, 3, "Knight's Post", [
    "..T... ..,,.. ....T.",
    "...... ..,,.. ......",
    ".b.... ..,,.. ..b...",
    ",,,,,, ,,,,,, ,,,,..",
    ",,,,,, ,,,,,, ,,....",
    "...... ..,,.. ..oooo",
    "...b.. ...... ..N.C.",
    "..T... ...... ..oooo",
], chests=["heart"])

# ---------------------------------------------------------------- dungeon "Hollow Heart"
_dg(1, "Hollow Gate", (0, 2), [
    ".w.... ..w... ...w..",
    "...... ...... ......",
    "..S... ...... ..S...",
    "...... ,,,,,, ,,,,,,",
    "<..... ,,,,,, ,,,,,,",
    "...... ...... ......",
    "...... ...... ......",
    ".w.... ...... ...w..",
], "E", warps={"<": ("ow_1_0", 9, 2)})

_dg(2, "Thorn Hall", (1, 2), [
    "...... ..,,.. ......",
    ".^^... ...... ...^^.",
    "..R... ..,,.. ......",
    ",,,,,, ,,,,,, ......",
    ",,,,,, ,,,,,, ..R...",
    "..^^.. ..,,.. .^^.^.",
    "...... ..,,.. ..^C^.",
    ".w.... ..,,.. ...w..",
], "WN", chests=["key"])

_dg(3, "Moat Vault", (0, 1), [
    "...... ..,,.. ......",
    "~~~~~~ ...... ......",
    "~...~~ ...... ..N...",
    "~.C.~~ ,,,,,, ,,,,,,",
    "~...~~ ,,,,,, ,,,,,,",
    "~~~~~~ ...... ......",
    "...... ..,,.. ......",
    ".w.... ..,,.. ...w..",
], "NE", chests=["heart"])

_dg(4, "Spore Gallery", (1, 1), [
    "..F... ...... ...F..",
    ".p.... ...... ....p.",
    "..i... ...... ...i..",
    "...... ...... ......",
    "...... ...... ......",
    "...... ...... ......",
    "..i... ...... ...i..",
    "..F... ..,,.. ...F..",
], "NSW", edits={(9, 0): "D", (10, 0): "D", (0, 4): "g", (0, 5): "g"})

_dg(5, "Sealed Archive", (0, 0), [
    "i..... ..s... .#####",
    "..~~~~ ~~~~~~ .g..xC",
    "...... ...... .#####",
    "...... ...... ......",
    "...V.. ...... ......",
    "...... ...... ..V...",
    "i..... ..,,.. .....i",
    "...... ..,,.. ......",
], "S", chests=["bosskey"])

_dg(6, "Knights' Hall", (1, 0), [
    "i..... ...... .....i",
    "...... ...... ......",
    "...N.. ..ii.. ......",
    "...... ...... ,,,,,,",
    "...... ...... ,,,,,,",
    "...... ..ii.. ..N...",
    "...... ...... ......",
    "w..... ..,,.. .....w",
], "SE")

_dg(7, "Antechamber", (2, 0), [
    "w..... ...... .....w",
    ".....  . ..?... ......",
    "..^^.. ...... ..^^..",
    ",,,,,, ,,,,,, ......",
    ",,,,,, ,,,,,, ..V...",
    "..^^.. ..,,.. ..^^..",
    "...... ..,,.. ......",
    "w..... ..,,.. .....w",
], "WS", signs=[["A sleeper lies below, grey with rot.", "When it tires, its heartwood glows. Strike then."]],
    edits={(9, 9): "K", (10, 9): "K"})

_dg(8, "Heart Arena", (2, 1), [
    "w..... ..,,.. .....w",
    "...... ...... ......",
    "...... ...... ......",
    "..i... ...... ...i..",
    "...... ...... ......",
    "...... ...... ......",
    "...... ..B... ......",
    "w..... ...... .....w",
], "N")

# Dungeon links are implied by the exit letters plus matching position, listed here for the map.
REGION_NAMES = {"over": "Whispering Grove", "dun": "Hollow Heart"}

START_ROOM = "ow_1_2"
BOSS_ROOM = "dg_8"
DIRS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}


def neighbour(rid: str, side: str):
    """Room id on the given side of ``rid`` (same region) or None."""
    rd = ROOMS[rid]
    if side not in rd.exits:
        return None
    dx, dy = DIRS[side]
    target = (rd.pos[0] + dx, rd.pos[1] + dy)
    for other in ROOMS.values():
        if other.region == rd.region and other.pos == target and OPPOSITE[side] in other.exits:
            return other.id
    return None


def build_tilemap(rd: RoomDef) -> TileMap:
    """TileMap for a room. Entity cells become path when surrounded by path, else ground."""
    tm = TileMap.from_ascii(rd.rows, LEGEND, ENTITY_CHARS, tile=TILE, kinds=KINDS, solid_edges=False)
    for e in tm.entities:
        c, r = e["c"], e["r"]
        around = sum(1 for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)) if tm.get(c + dc, r + dr) == PATH)
        if around >= 2 and rd.theme == "forest":
            tm.grid[r][c] = PATH
    return tm


ITEM_NAMES = {
    "sling": "Seed Sling", "bombs": "Bomb Seeds", "cloak": "Dash Cloak", "keyring": "Key Ring",
    "key": "Small Key", "bosskey": "Heartwood Key", "heart": "Heart Container",
    "seeds30": "30 Seeds", "seeds50": "50 Seeds",
}
ITEM_HELP = {
    "sling": "Press K or X to fire seeds. Strike crystals from afar.",
    "bombs": "Press K or X to plant a bomb seed. Cracked walls crumble.",
    "cloak": "Press K or X to dash across up to two tiles of water.",
    "keyring": "It hums near sealed gates. Walk into the Thorn Gate.",
    "key": "Opens one locked door.",
    "bosskey": "Opens the great door of the Hollow Heart.",
    "heart": "Your life grows by one full heart.",
    "seeds30": "A tidy bundle of grove seeds.",
    "seeds50": "A fat bundle of grove seeds.",
}

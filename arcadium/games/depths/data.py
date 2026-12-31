"""Rules data for Ember Depths: monsters, items and potion appearances."""

from __future__ import annotations

MAX_DEPTH = 10
START_HP = 34
OIL_MAX = 120.0
OIL_START = 100.0
OIL_PER_TURN = 0.4
OIL_FLASK = 32.0
OIL_FLASKS = 4        # flasks lying on each floor (one more from floor 6)
DARK_EVERY = 5        # with the lantern out, the dark takes 1 health this often
WARN_OIL = 20.0       # the HUD starts counting down the light below this much oil
INV_SLOTS = 8

# --------------------------------------------------------------------------- monsters
# speed: actions per player turn. sight: tiles at which it notices the player.
MONSTERS = {
    "grunt": dict(name="Gloomling", hp=6, dmg=(1, 2), sight=8, color=(120, 200, 140), first=1, weight=10,
                  blurb="A plain, hungry blob. Nothing clever."),
    "scuttler": dict(name="Scuttler", hp=4, dmg=(1, 2), sight=9, color=(240, 170, 90), first=1, weight=7,
                     blurb="Fast and skittish: bites, then darts away."),
    "bloat": dict(name="Powder Keg", hp=6, dmg=(3, 5), sight=7, color=(255, 120, 80), first=2, weight=5,
                  blurb="Hisses when close and bursts a turn later, in a 3x3 area. Step away from it."),
    "mimic": dict(name="Mimic", hp=14, dmg=(2, 5), sight=2, color=(205, 150, 70), first=3, weight=2,
                  blurb="Looks exactly like a treasure chest."),
    "caster": dict(name="Glim Mage", hp=6, dmg=(2, 3), sight=8, color=(150, 160, 255), first=4, weight=4,
                   blurb="Hurls bolts from a distance and keeps its range."),
    "brute": dict(name="Moss Brute", hp=22, dmg=(4, 7), sight=7, color=(110, 160, 90), first=3, weight=5,
                  blurb="Slow and heavy. Rears back before every blow, so step aside."),
    "wraith": dict(name="Pale Wraith", hp=9, dmg=(2, 4), sight=10, color=(190, 215, 255), first=4, weight=5,
                   blurb="Drifts through walls and drinks your lamp oil."),
    "summoner": dict(name="Hollow Caller", hp=11, dmg=(1, 3), sight=9, color=(220, 110, 200), first=5, weight=4,
                     blurb="Calls imps to its side. Reach it fast."),
    "imp": dict(name="Imp", hp=3, dmg=(1, 3), sight=10, color=(255, 100, 130), first=99, weight=0,
                blurb="A summoned pest."),
    "boss1": dict(name="Warden of the Hollow", hp=58, dmg=(4, 8), sight=12, color=(230, 90, 90), first=99, weight=0,
                  blurb="Raises its axe before each blow, charges down straight lines and calls grunts when hurt."),
    "boss2": dict(name="The Lantern Eater", hp=100, dmg=(6, 10), sight=14, color=(255, 190, 80), first=99, weight=0,
                  blurb="Spits bolts, devours your oil and summons wraiths."),
}

PIERCING = ("bloat", "caster", "wraith")            # armour is no help against what these do


def the(kind: str) -> str:
    """Somebody's name as it is said after "the"."""
    return MONSTERS[kind]["name"].removeprefix("The ")


def some(kind: str) -> str:
    """And as it is said of somebody you have not met yet. There is only one of either boss."""
    return ("the " if kind.startswith("boss") else "an " if the(kind)[0] in "AEIOU" else "a ") + the(kind)


# --------------------------------------------------------------------------- items
POTIONS = {
    "heal": dict(name="Healing", info="Restores 18 health.", weight=34),
    "vigor": dict(name="Vigor", info="Raises maximum health by 5 and heals 5.", weight=10),
    "might": dict(name="Might", info="Permanently adds 1 to your attack.", weight=10),
    "clarity": dict(name="Clarity", info="Reveals every monster on the floor for 30 turns.", weight=16),
    "poison": dict(name="Poison", info="Lose 1 health a turn for 6 turns.", weight=14),
    "murk": dict(name="Murk", info="Dims your light by 3 tiles for 40 turns.", weight=14),
}
POTION_ORDER = list(POTIONS)

COLOURS = [("Red", (255, 92, 104)), ("Blue", (96, 156, 255)), ("Green", (72, 224, 146)),
           ("Yellow", (252, 214, 84)), ("Violet", (178, 124, 255)), ("Orange", (255, 152, 72))]
SHAPES = ["round", "tall", "square", "triangle", "gem", "drop"]

SCROLLS = {
    "teleport": dict(name="Teleport", info="Whisks you to a random spot on this floor."),
    "map": dict(name="Mapping", info="Reveals the whole floor, stairs included."),
    "fire": dict(name="Fire", info="Burns every visible monster within 6 tiles for 9-15."),
}

# name, min, max
WEAPONS = [("Rusty Dagger", 3, 5), ("Short Sword", 4, 7), ("Hand Axe", 5, 9), ("War Mace", 6, 11),
           ("Glass Blade", 8, 13), ("Dread Greatsword", 10, 16)]
# name, defence
ARMOURS = [("Rags", 0), ("Padded Vest", 1), ("Leather Coat", 2), ("Chain Shirt", 3), ("Plate Jerkin", 4),
           ("Warden Plate", 6)]


def weapon_name(tier: int) -> str:
    return WEAPONS[tier][0]


def appearance_name(colour_idx: int, shape: str) -> str:
    return f"{COLOURS[colour_idx][0]} {shape} potion"

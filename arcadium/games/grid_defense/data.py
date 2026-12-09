"""Static rules data for Circuit Siege: towers, enemies and wave tables."""

from __future__ import annotations

import random

from ...gfx import theme

CELL = 40
COLS = 22
ROWS = 15
MAX_WAVES = 20
START_LIVES = 20
SELL_RATIO = 0.7

MODES = ("first", "last", "strong", "close")
MODE_LABEL = {"first": "First", "last": "Last", "strong": "Strong", "close": "Close"}
MODE_HINT = {
    "first": "Hits the enemy closest to the exit.",
    "last": "Hits the enemy furthest from the exit.",
    "strong": "Hits the enemy with the most health.",
    "close": "Hits the enemy nearest to this tower.",
}

# --------------------------------------------------------------------------- towers
# Each level dict: dmg, rate (shots/s), range (cells) plus per-type extras.
TOWERS = {
    "pulse": dict(
        name="Pulse Node", color=theme.CYAN, cost=50, key=1,
        blurb="Rapid-fire bolts. Cheap and dependable, but plating soaks up weak hits.",
        role="Rapid fire", upgrades=[40, 70, 120],
        levels=[dict(dmg=7, rate=3.0, range=3.0), dict(dmg=10, rate=3.4, range=3.2),
                dict(dmg=15, rate=4.0, range=3.4), dict(dmg=22, rate=5.0, range=3.7)],
    ),
    "rail": dict(
        name="Rail Spike", color=theme.VIOLET, cost=120, key=2,
        blurb="Slow, huge armour-piercing slug with long reach. Later tiers pierce a whole line.",
        role="Long range", upgrades=[90, 150, 250],
        # reach was 6-8 cells, enough for one tower type to win most boards alone; 4.8-6.2 keeps it the
        # long-range pick without covering half the path
        levels=[dict(dmg=62, rate=0.55, range=4.8, pierce=1), dict(dmg=95, rate=0.6, range=5.2, pierce=1),
                dict(dmg=150, rate=0.7, range=5.6, pierce=2), dict(dmg=240, rate=0.8, range=6.2, pierce=3)],
    ),
    "mortar": dict(
        name="Mortar Coil", color=theme.ORANGE, cost=100, key=3,
        blurb="Lobs shells that burst in an area. Great against crowds and armour, cannot hit instantly.",
        role="Splash", upgrades=[80, 130, 210],
        levels=[dict(dmg=40, rate=0.5, range=4.5, radius=52), dict(dmg=58, rate=0.55, range=4.8, radius=58),
                dict(dmg=84, rate=0.6, range=5.1, radius=64), dict(dmg=125, rate=0.7, range=5.5, radius=74)],
    ),
    "field": dict(
        name="Stasis Field", color=theme.GREEN, cost=80, key=4,
        blurb="Never shoots. Slows every enemy in its ring so other towers get more time. Slows do not stack.",
        role="Slowing", upgrades=[60, 100, 170],
        levels=[dict(dmg=0, rate=0, range=2.4, slow=0.30), dict(dmg=4, rate=0, range=2.7, slow=0.40),
                dict(dmg=9, rate=0, range=3.0, slow=0.50), dict(dmg=15, rate=0, range=3.4, slow=0.60)],
    ),
    "arc": dict(
        name="Arc Coil", color=theme.AMBER, cost=90, key=5,
        blurb="Lightning leaps between enemies. Shreds swarms and does double damage to shields.",
        role="Chain", upgrades=[70, 120, 200],
        levels=[dict(dmg=14, rate=1.1, range=3.2, jumps=3), dict(dmg=20, rate=1.25, range=3.4, jumps=4),
                dict(dmg=28, rate=1.4, range=3.6, jumps=5), dict(dmg=40, rate=1.6, range=3.9, jumps=7)],
    ),
}
TOWER_ORDER = ["pulse", "rail", "mortar", "field", "arc"]


def tower_stats(kind: str, level: int) -> list[tuple[str, str]]:
    """Rows of (label, value) describing a tower level, for the info panel."""
    lv = TOWERS[kind]["levels"][level]
    if kind == "pulse":
        return [("DMG", f"{lv['dmg']}"), ("RATE", f"{lv['rate']:.1f}"), ("RANGE", f"{lv['range']:.1f}")]
    if kind == "rail":
        return [("DMG", f"{lv['dmg']}"), ("RATE", f"{lv['rate']:.2f}"), ("RANGE", f"{lv['range']:.1f}"),
                ("PIERCE", f"{lv['pierce']}")]
    if kind == "mortar":
        return [("DMG", f"{lv['dmg']}"), ("RATE", f"{lv['rate']:.2f}"), ("RANGE", f"{lv['range']:.1f}"),
                ("BLAST", f"{lv['radius']}")]
    if kind == "field":
        return [("SLOW", f"{int(lv['slow'] * 100)}%"), ("RANGE", f"{lv['range']:.1f}"),
                ("ZAP", f"{lv['dmg']}" if lv["dmg"] else "-")]
    return [("DMG", f"{lv['dmg']}"), ("RATE", f"{lv['rate']:.2f}"), ("RANGE", f"{lv['range']:.1f}"),
            ("CHAINS", f"{lv['jumps']}")]


# --------------------------------------------------------------------------- enemies
ENEMIES = {
    "runner": dict(name="Sprinter", color=theme.PINK, hp=38, speed=104, armor=0, shield=0, reward=5, leak=1, radius=9,
                   blurb="Fast and fragile. Slowing fields and cheap pulses handle it."),
    "armoured": dict(name="Bulwark", color=(176, 186, 218), hp=230, speed=44, armor=6, shield=0, reward=15, leak=2,
                     radius=13, blurb="Plated: weak hits barely scratch it. Use rails and mortars."),
    "shielded": dict(name="Aegis", color=(96, 156, 255), hp=105, speed=56, armor=0, shield=110, reward=12, leak=1,
                     radius=11, blurb="Wears a regenerating shield. Arc coils deal double damage to it."),
    "swarm": dict(name="Mite", color=theme.LIME, hp=16, speed=72, armor=0, shield=0, reward=2, leak=1, radius=6,
                  blurb="Tiny and numerous. Splash and chain damage clear them."),
    "healer": dict(name="Mender", color=(120, 255, 190), hp=95, speed=54, armor=0, shield=0, reward=16, leak=1,
                   radius=11, blurb="Heals nearby enemies. Kill it first."),
    "splitter": dict(name="Fission", color=theme.RED, hp=125, speed=50, armor=0, shield=0, reward=9, leak=1,
                     radius=11, blurb="Bursts into three shards when destroyed."),
    "shard": dict(name="Shard", color=theme.RED, hp=26, speed=84, armor=0, shield=0, reward=2, leak=1, radius=7,
                  blurb="A fragment of a Fission."),
    "boss": dict(name="Overseer", color=(255, 96, 120), hp=2300, speed=29, armor=5, shield=0, reward=160, leak=10,
                 radius=22, blurb="Armoured giant. Enrages and calls runners at half health."),
}
ENEMY_ORDER = ["runner", "armoured", "shielded", "swarm", "healer", "splitter", "boss"]

# (type, count, gap seconds, start delay)
CAMPAIGN_WAVES = {
    1: [("swarm", 10, 0.7, 0)],
    2: [("runner", 8, 0.9, 0)],
    3: [("swarm", 14, 0.5, 0), ("runner", 4, 1.0, 6)],
    4: [("splitter", 4, 2.0, 0)],
    5: [("armoured", 3, 3.0, 0), ("runner", 6, 0.8, 4)],
    6: [("shielded", 6, 1.6, 0)],
    7: [("swarm", 20, 0.35, 0), ("healer", 2, 2.5, 3)],
    8: [("splitter", 6, 1.5, 0), ("runner", 10, 0.6, 5)],
    9: [("armoured", 5, 2.4, 0), ("shielded", 5, 1.8, 3)],
    10: [("boss", 1, 1.0, 0), ("swarm", 12, 0.5, 6), ("healer", 2, 2.5, 8)],
    11: [("runner", 14, 0.45, 0), ("shielded", 6, 1.4, 4)],
    12: [("swarm", 30, 0.25, 0), ("healer", 3, 2.0, 4)],
    13: [("armoured", 6, 2.0, 0), ("splitter", 6, 1.4, 3), ("healer", 2, 3.0, 6)],
    14: [("shielded", 10, 1.1, 0), ("runner", 12, 0.5, 5)],
    15: [("armoured", 8, 1.8, 0), ("healer", 3, 3.0, 2), ("runner", 8, 0.6, 8)],
    16: [("splitter", 10, 1.0, 0), ("swarm", 25, 0.3, 4)],
    17: [("shielded", 8, 1.2, 0), ("armoured", 6, 2.0, 3), ("healer", 4, 2.5, 6)],
    18: [("runner", 24, 0.35, 0), ("swarm", 30, 0.28, 4), ("splitter", 6, 1.4, 8)],
    19: [("armoured", 10, 1.6, 0), ("shielded", 10, 1.2, 3), ("healer", 4, 2.5, 6)],
    20: [("boss", 1, 1.0, 0), ("armoured", 6, 2.0, 5), ("shielded", 8, 1.2, 6), ("healer", 4, 2.5, 8),
         ("swarm", 25, 0.3, 10)],
}


def wave_groups(n: int, endless: bool = False):
    """Groups of (type, count, gap, delay) for wave ``n`` (1-based)."""
    if n in CAMPAIGN_WAVES and (n <= MAX_WAVES):
        return CAMPAIGN_WAVES[n]
    # Endless: a seeded mix so every player meets the same escalation.
    rnd = random.Random(n * 7919)
    extra = n - MAX_WAVES
    pool = ["runner", "armoured", "shielded", "swarm", "healer", "splitter"]
    groups = []
    delay = 0.0
    for _ in range(3):
        kind = rnd.choice(pool)
        base = {"runner": 14, "armoured": 7, "shielded": 9, "swarm": 28, "healer": 3, "splitter": 8}[kind]
        count = int(base * (1 + extra * 0.06)) + rnd.randint(0, 3)
        gap = {"runner": 0.4, "armoured": 1.6, "shielded": 1.1, "swarm": 0.25, "healer": 2.2, "splitter": 1.0}[kind]
        groups.append((kind, count, gap, delay))
        delay += count * gap * 0.5
    if n % 10 == 0:
        groups.append(("boss", 1 + extra // 10, 1.5, 0))
    elif n % 5 == 0:
        groups.append(("armoured", 6 + extra // 2, 1.2, delay))
    return groups


def wave_summary(n: int, endless: bool = False) -> dict:
    out: dict[str, int] = {}
    for kind, count, _gap, _delay in wave_groups(n, endless):
        out[kind] = out.get(kind, 0) + count
    return out


def hp_scale(n: int, endless: bool = False) -> float:
    """Health multiplier for wave n. Endless keeps climbing so it always ends eventually."""
    k = n - 1
    mult = 1.0 + 0.10 * k + 0.0045 * k * k
    if endless and n > MAX_WAVES:
        mult += 0.12 * (n - MAX_WAVES) ** 1.4
        mult *= 1.06 ** (n - MAX_WAVES)   # compounding, so even a maxed board falls eventually
    return mult


def reward_scale(n: int) -> float:
    return 1.35 + 0.02 * (n - 1)

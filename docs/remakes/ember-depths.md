# Ember Depths remake

**Phase 1 (Direction) is ready for review.** This is the eleventh remake on the Arcadium engine. The ten before it:
[Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md), [Dune Runner](dune-runner.md),
[Spectre Hunter](spectre-hunter.md), [Word Rescue](word-rescue.md),
[Lantern Maze](lantern-maze.md), [Marble Garden](marble-garden.md),
[Skyline Stack](skyline-stack.md), [Tumble Block](tumble-block.md) and
[Neon Arena](neon-arena.md). See [ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: floor 2, in the Undercroft, rendered by the engine](media/ember-depths-target.jpg)

The target frame is rendered by the engine from code. The real game runs in it, with its own
rules, and `python tools/demos/ember_depths_target.py` lets you play it:

- W A S D or the arrows walk, and Q E Z C walk on the slant. A click walks there, or strikes.
- Space waits a turn, G picks up, and 1 to 8 use what is in the pack.
- N goes down a floor. O pours oil into the lantern and P lets some out.
- R starts the scene again, and H hides the HUD.
- `--look hollow`, `warden`, `sunken`, `ember`, `eater`, `dark` or `dawn` opens on another scene.
- `--look cast` lines up everyone in the Depths, and `--look loot` everything to be found.

The mood board below collects the four realms and their palettes, the line-ups, the materials,
and the same room in today's version for comparison
(`tools/demos/ember_depths_moodboard.py` builds it).

![Mood board](media/ember-depths-moodboard.jpg)

## The pitch

Ten floors down, one failing flame. You go down through a cellar that masons once took pride
in, through the halls of whoever moved in after them, through what the water took, and into
rock that is still on fire. You carry the only light there is. It shows you a room, and
whatever was already in it. Every turn burns a little oil, and the dark comes a little closer.

Today's Ember Depths is flat tiles with small signs on them, drawn at 1280 x 720. Its rules are
deep and fair, and they stay. The remake builds the place those rules describe.

## Pillars

| Pillar | What it means in the game |
|---|---|
| One lantern is all the light | It is a real lamp in your hand, with real shadows. It reaches as far as the rules say you can see, so the oil gauge is the picture itself. |
| You see what you know | Rooms you have left stay as a cold, dim memory. What you have not found is black: no edge, glow or shadow gives it away. Tests check that. |
| Danger shows before it strikes | Whoever is about to strike hard rears back, and the tiles it will hit burn red on the floor. |
| Same rules, same scores | Ten floors, the same creatures, finds, numbers and trophies. Only the picture moves to 3D. |

## What carries over unchanged

- **Rules:** turns, fighting, oil and what happens without it, the pack, potions and scrolls,
  both bosses.
- **Floors:** the same seed builds the same ten floors, with the same finds in them.
- **Modes:** Normal and Daily.
- **Progress:** saves, high scores and the five trophies.
- **Controls:** keyboard, mouse, gamepad and touch.

Nothing in `game.py`, `world.py`, `dungeon.py` or `data.py` changed for this phase. The target
scene plays by them.

## Scale and camera

- **Scale:** a tile is 1.5 m, and a wall as high as a tile is wide.
- **Camera:** it looks down at 57 degrees from a little to the south, through a long lens, so
  tiles stay nearly square and creatures still have a face.
- **Cut open:** a wall that would hide a floor you know sinks to knee height. One with a floor
  behind it that you have not found stays up, because sinking would give it away.
- **As much as the lantern shows:** the picture is always as tall as the light reaches. With
  little oil it draws in, from 27 tiles across to 17.
- **Pointing is exact.** A click finds the tile it points at, on every shape of screen from
  32:9 to an upright 9:16. On a square or upright screen, a lantern full to the brim reaches
  past the sides; at least six tiles each way are always in the picture.
- **Post:** filmic tone mapping, a soft bloom on the flame, and a vignette.

## The four realms

Today all ten floors look alike but for their colour. Now they lie in four realms:

| Realm | Floors | Built of | Who left what |
|---|---|---|---|
| The Undercroft | 1 to 3 | Pale stone in large, worn blocks | Urns, candle ends and cobwebs |
| The Hollow | 4 and 5 | Red-brown brick under soot, laid in a basket pattern | Iron chains, red banners and bones; the Warden's hall |
| The Sunken Halls | 6 to 8 | Green stone under a hand of black water, with a few dry slabs | Reeds, shells and spouts; moss on the walls |
| The Ember Deep | 9 and 10 | Black rock in columns, split, with fire in the cracks | Cinders and needles of glass; the Lantern Eater |

On floor 10, daylight falls through the way out, and it is the only light in the game that you
do not carry.

## What things are made of

- **Stones** are cut one by one, with worn edges, and no two look alike. A lamp held this near
  shows every joint, so they are real blocks and not a picture of them.
- **You** wear a blue hood and carry the lantern on a pole, above the walls. The weapon in your
  hand and the armour you wear are the ones in your pack: six of each, all different.
- **Creatures** can be told apart by shape alone: a green blob, a spider with too many eyes, a
  barrel with a fuse, a walking hat with a glowing wand, a mossy hulk, a sheet of mist, a
  crowned robe with a staff, a red imp. The two bosses are the largest things in the Depths.
- **A sleeper** sags, its eyes are out, and it breathes.
- **A mimic** asleep is the chest, down to the last nail, and a test compares them.
- **Finds** glow faintly, so that you see them at the edge of the light. A bottle shows its
  colour and shape and nothing more until you know what it is.
- **Water** mirrors the lantern and whoever stands in it.

## Interface sketch

The target frame shows a first HUD in the launcher's style:

- **top left:** health and oil as bars, with attack and defence below;
- **top right:** the realm, the floor, the score, and a map that grows as you explore;
- **below:** the pack, with pictures of the real things, and the last messages beside it,
  which fade when nothing happens;
- **in the room:** damage, health bars over whoever is hurt, and a "z" over sleepers;
- **above:** a boss's health while you fight it, and a warning before the lantern goes out.

It is laid out for wide screens only: on an upright one the parts lie over each other. The
Interface phase will give it its final form.

## Found in today's game

To be put right as the remake goes on:

- At the start of a run, the bar with the keys lies over the room you stand in.
- The log is a box over a corner of the dungeon, and it is empty most of the time.
- The picture always shows 32 tiles, however little the lantern lights, so with the oil nearly
  out most of it is black.
- A creature you only feel, through a potion of Clarity, looks the same as one you see.
- Finds and creatures are small signs on a tile, and four of the six weapons are the same blade
  in another colour.

## Assets

Everything is made in code:

- the stones, bricks and rock of the four realms, and the pictures on them;
- 15 kinds of things that stand or hang about;
- you, eight creatures, the imp and the two bosses, with their poses;
- 12 weapons and armours, bottles, scrolls, flasks, coins and chests.

No asset needs a licence.

## Engine work

Done for this phase:

- **Building in cut stone** (`engine/masonry.py`): blocks, slabs, joints and arches. It was
  Lantern Maze's own until now. Its 156 pieces come out exactly as before.
- **Light that reaches round things** (`GroundLight.wrap`): the picture of the light on the
  floor now also lights walls and whoever stands on it.
- **Hiding what is not known** (`GroundLight.veil`): the same picture can say where nothing
  may be seen at all, and no lamp or glow shows there.
- **Cloth on a body** (`figure.drape`), which came over from Spectre Hunter.

All of it is off unless a game asks for it, and the other remakes look as they did.

Needed in Rebuild:

- the game's own turns driving the scene in the engine window: steps, blows, spells, stairs
  and falls, each at its own pace while the rules wait for nobody;
- the next floor made on a background thread. One floor takes 50 to 70 ms here once the stones
  of its realm are made, and up to half a second before that;
- a creature you only feel has to look different from one you see. In the target it stands
  black in the dark;
- a Pale Wraith inside a wall has to rise above it;
- the picture of the light and the choice of stones cost more processor time than they need
  to.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for the first
ten remakes. The target's scenes took at most:

- 130 draws, and about 380 into the lantern's shadow maps;
- about 245,000 triangles, in the Hollow, where every brick is a block;
- about 10 ms of processor time a frame before drawing, measured with a profiler running,
  which makes it slower. It is the first thing to bring down.

The Sunken Halls also draw what the water mirrors, at half the resolution. No real GPU has run
any of it yet.

## What the Rebuild phase must deliver

- **Playable:** Normal and Daily from the first floor to the way out on the engine, with
  scores, trophies and saves, by keyboard, mouse, gamepad and touch.
- **Matches the target:** the four realms look like their mood-board frames.
- **Same game:** rules, floors and numbers are unchanged, and the tests that play the game
  still pass.
- **Keeps its secrets:** nothing you have not found can be seen, on any floor.
- **Clear at a glance:** every creature stands out from the floor in every realm, near the
  lantern and at the edge of its light.
- **No stalls:** a new floor never freezes the game.
- **Fast enough:** 60 fps in the local tests.

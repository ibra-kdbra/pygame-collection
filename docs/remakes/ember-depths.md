# Ember Depths remake

**Phase 1 (Direction) is approved, and [phase 2 (Rebuild)](#phase-2-rebuild) is ready for
review.** This is the eleventh remake on the Arcadium engine. The ten before it:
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

Needed in Rebuild (all there now, see [below](#phase-2-rebuild)):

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

## Phase 2: Rebuild

![The first floor; fights in the four realms; both bosses; the lantern nearly out; whom you only feel through Clarity; a scroll of Fire and a Powder Keg; a new floor, the pack, the map and the touch buttons; a run lost, the way out and the results, played in the engine window](media/ember-depths-rebuild.jpg)

The game now runs on the engine in the engine window, from the first floor to the way out:

- Normal and Daily, on all ten floors in the four realms from the Direction phase;
- you, the creatures, both bosses and everything to be found, exactly where the rules have them;
- blows, bolts, spells, blasts, deaths, chests, stairs and falls;
- a first version of the HUD, with the pack, the map and buttons for mouse and touch.

The classic window (`arcadium --classic`) keeps its old look. Both windows run the same game
logic, so scores, trophies and saves are shared.

### What you see

| Moment | What you see |
|---|---|
| A step | You walk from tile to tile, and turn to where you go or strike. The camera follows |
| Someone comes out of the dark | They fade in at the edge of the light, and out again when you lose them. Nobody is followed into the dark |
| Someone is about to strike hard | They rear back, and the tiles that will be hit burn red |
| A blow | Chips fly in the victim's own colour, and the number stands over its head |
| A bolt | It flies as a streak of light, and lights the floor under it |
| A Powder Keg | It hisses and swells. Then a ring of fire, sparks and smoke take everything beside it |
| Clarity | Whoever you feel but cannot see is a violet outline, unlike anyone in the light |
| A wraith in a wall | It stands out of the top of the wall, where you can see and strike it |
| A new floor | The lantern opens on it from your feet, under the floor's name |
| The oil runs low | The light draws in and flickers, and so does the picture. A label counts the turns left |
| You fall | You go over sideways with the lantern beside you, and the light closes |
| The way out | You climb the steps into the day |

- **A mimic gives nothing away.** Asleep, it has the look, the glow and the description of a
  chest, and it stays on a floor you remember just as a chest does. The classic window forgets
  it there, which tells it from the real thing.
- **What you remember** is dim and still. Finds you have seen stay visible, but creatures don't.
- **Numbers** over one head stack up and never cover each other.
- **Reduced motion:** nothing shakes, flickers, floats, slides or fades in.

### The pack, the map and the hands

- **The pack** shows a picture of each real thing. Open, it says what is known about the one you
  choose. The map grows in the corner, and opens large.
- **Mouse:** a click walks there, strikes, picks up or waits, on the tile under the pointer.
  Pointing at someone says who it is.
- **Touch:** the same with a tap, and buttons for waiting, picking up, the pack, the map and
  pause.
- **Gamepad:** the cross and the stick now walk, in eight directions. A picks up or waits, X
  opens the pack, Y the map, and B closes the pack. This works in both windows.
- **Every shape of window**, from 32:9 to an upright 9:16. On an upright one the parts have
  places of their own. In the Direction phase they lay over each other there.

### Loading

Times are from the development machine, which has no graphics card:

- **The first floor** is there about 2 seconds after the start of the first run. The flame
  burns meanwhile, and no turn passes.
- **The next floor** is made while you play, on a background thread. It was ready at most half a
  second after you arrived on the one before it. A floor takes far longer than that to cross.
- **No stalls:** the longest frame while a floor was being made took 100 ms, once, as the stones
  of the Hollow came in. Most stayed under 25 ms.
- **If a floor were late,** the game would wait for it at the stairs, with the flame burning,
  and lose nothing.

### What changed in the game logic

No rule, number or floor changed. In both windows:

- **The gamepad walks**, as above. Holding a direction walks as fast as holding a key.

In `world.py`, `World.peek` looks at a floor before you get there, for the background thread. A
test compares every floor of several runs with the one you then come to.

In `game.py`, the engine window tells the scene of moments, waits while a floor is being made,
and shows a pause button on a touch screen.

New tests, in `tests/test_ember_depths_3d.py`:

- the same hand in both windows, giving the same run turn by turn, in Normal and Daily;
- all ten floors down and out into the day, with the trophies on the way;
- floors made ahead, a floor that is late, and leaving a boss and coming back;
- keys, mouse, touch and gamepad, with slants, taps and holding;
- nothing on the stage that the run does not know of, on a floor of every realm;
- the mimic, the outlines of Clarity, and the wraith in a wall;
- the whole interface in seven shapes of window with four devices, with nothing cut off or on
  top of anything else;
- effects that end, and never touch the game's chance;
- reduced motion.

### Performance

- **Processor:** 7 to 8 ms a frame on the development machine in three of the realms, of the
  16.7 ms that 60 fps allow, and 11 ms in the Sunken Halls, where the water mirrors. The slowest
  frames there took 14 to 17 ms. The HUD takes 1 ms of it, and a turn of the rules 1 to 3.
- **Walls and light are only worked out again when something has changed**, and the tests compare
  what is kept with what would come out anew.
- **Drawing:** at most 132 draws, and about 390 into the lantern's shadow maps.
- **Not yet measured on real hardware.** The 60 fps target still has to be checked on a real
  GPU; LOCAL_TESTING.md has the steps.

### Against the list from the Direction phase

| Asked for | Where it stands |
|---|---|
| Playable, with every device | Done. A real gamepad and a real touch screen have not been tried |
| Matches the target | Done: the same scenes were compared in the game and in the target |
| Same game | Done, tested |
| Keeps its secrets | Done, tested on a floor of every realm |
| Clear at a glance | Looked at in all four realms. The Playtest phase will measure it |
| No stalls | Done here. To be confirmed on a real GPU |
| Fast enough | The processor's part is, with little to spare in the Sunken Halls. The graphics card's part has not been measured |

`python tools/ember_depths_shots.py` stages the eighteen moments the picture is made from.

### Left for later phases

- **Feel:** the sound of the four realms and of the lantern, the weight of steps and blows, a
  bolt that lands before it hurts, rumble, and how the camera moves.
- **Interface:** the final design and motion of the HUD, the start and end panels, and the
  launcher cover.
- **Playtest:** how hard the ten floors are, whether the oil lasts, and the frame cost in the
  Sunken Halls.

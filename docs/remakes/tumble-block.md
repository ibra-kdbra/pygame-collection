# Tumble Block remake

**Phases 1 (Direction) and 2 (Rebuild) are approved. Phase 3 (Feel) is ready for review.** This is the ninth remake on the Arcadium
engine and the last of the 3D games, after [Neon Highway](neon-highway.md),
[Hyperdrive](hyperdrive.md), [Dune Runner](dune-runner.md),
[Spectre Hunter](spectre-hunter.md), [Word Rescue](word-rescue.md),
[Lantern Maze](lantern-maze.md), [Marble Garden](marble-garden.md) and
[Skyline Stack](skyline-stack.md). See [ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: Hilltop Loop, rendered by the engine](media/tumble-block-target.jpg)

The target frame is rendered by the engine from code. It is one of the game's own levels,
played by the game's own rules, and `python tools/demos/tumble_block_target.py` lets you try
it:

- The arrow keys or W A S D roll the block, Q and E turn the view, and Tab picks the other
  cube when the block is split.
- U takes a move back, and R starts the level again.
- N and B open the next and the last of the 24 levels, and 1 to 4 show the level in another
  of the four places.
- F1 hides the HUD.
- `--look meadow`, `dusk`, `frost`, `neon`, `bridge` or `twins` opens on another scene, and
  `--look frost:18` on any level in any place.
- `--look cast` lines up the block, its two cubes and every floor that does something.

The mood board below collects the four places and their palettes, the line-up, the materials
and today's version for comparison (`tools/demos/tumble_block_moodboard.py` builds it).

![Mood board](media/tumble-block-moodboard.jpg)

## The pitch

Long ago somebody built paths over a lake: one pillar for every step, and at the end of each
path a shaft lined with gold. Most of the pillars have fallen. What still stands is just
enough for a block of amber in a golden case, two cubes long, that can only move by tumbling
over. You roll it to the shaft and stand it upright, and it goes home.

Today's Tumble Block is a slab of flat green tiles in front of a blue gradient, drawn at
1280 x 720. The puzzles are good and stay as they are. The remake gives them a place, and
makes every edge a real one.

## Pillars

| Pillar | What it means in the game |
|---|---|
| Stone you could walk on | Every floor is the top of a pillar that stands in the lake, with worn edges, carvings, moss, ivy or snow. Nothing floats. |
| Falling is a long way down | The water lies four and a half blocks below. A gap is somewhere to fall, and you can see where to. |
| Every floor says what it does | A plate and its bridge share a colour and a number of dots, clay that breaks looks cracked, and a bridge that is down can be seen waiting. |
| Same 24 puzzles | Every level, move, star and trophy is unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Levels:** all 24, in the same four worlds, with the same best numbers of moves.
- **Rules:** what each floor does, when the block falls, how it splits and joins.
- **Stars:** three for the best number of moves, two a little above it, one for any way home.
- **Help:** a hint shows the next best move, and moves can be taken back one by one.
- **Progress:** saves, stars and the five trophies.
- **Controls:** the keyboard, a gamepad, swipes, and turning the view by quarters.
- **Pace:** a roll takes a quarter of a second, as today.

The rules (`rules.py`) and the levels (`levels.py`) already were files of their own. The
target scene plays by them, and nothing in them changed.

## Scale and camera

- **Scale:** one floor is one metre. The block is 0.94 m wide and twice as tall, and every
  roll takes it exactly from its old floors to its new ones. Tests roll it both ways and
  compare it with the classic window: they never differ by more than 3 cm, as the new block
  tips over its own edge and the old one over the line between two floors.
- **Camera:** the classic one, at the same angle and with the same lens, turning by the same
  quarters.
- **It steps back where it has to.** In ten of the 24 levels, level 2 among them, today's
  camera cuts off part of the nearest floor, and a standing block can go behind the panels.
  The new one takes up to 13% more distance in those levels, and slides the picture by up to
  31 of 720 rows. Every floor and the block then stay clear of the panels, from every side,
  on screens from 4:3 to 21:9.
- **Nothing gets in the way.** Tests check that no tree, rock or broken pillar ever stands in
  front of a floor, in any level, from any of the four sides.
- **Post:** filmic tone mapping, a soft bloom on what glows, and a light vignette.

## The four places

Today a world is a set of colours. Each one is now a lake.

| World | Levels | The lake | Light |
|---|---|---|---|
| Meadow | 1 to 6 | A clear lagoon with sand and sunlight on its bed, water lilies, islands with grass and trees. Pale mossy limestone, ivy, a carved flower. | A summer morning |
| Dusk | 7 to 12 | Violet water under mist, with paper lanterns adrift, reeds, and moths round the lights. Sandstone with a carved moth. | The last of the sun, and the lanterns |
| Frost | 13 to 18 | A frozen lake with long cracks, snowed-in banks, firs and ice crystals. Snow on the floors' edges and icicles under them. | A blue winter night, with northern lights in the ice |
| Neon | 19 to 24 | Black water like a mirror, with glowing crystals and lilies. Polished stone with lines of light in it, and threads of light down the pillars. | Its own |

- **The lake belongs to the level.** Banks, islands and broken pillars keep clear of the path,
  and each level has a lake of its own that looks the same every time. None of it draws on
  the game's own chance.
- **The water next to the pillars is always open,** so the outline of the path is easy to read.

## What things are made of

- **The block** is a golden case with panes of amber and two lights inside it: a blue one and a
  pink one. They are the two cubes it can split into, and you can see them from the first level
  on.
- **The two cubes** are the block's own halves, closed with a lid. The one you are moving
  glows, and the other one waits dimmed.
- **Where a cube lands** when the block is split is marked with corners in its colour, and with
  an A for the blue one and a B for the pink one.
- **Plates** are enamel in a bronze ring. A round one works for whatever touches it, and a
  square one with bolts only for the block standing upright.
- **Bridges** have the same colour as their plate and the same one, two or three dots, so
  colour is never the only sign. A bridge that is down waits 2.3 m below, in a shaft of light
  in its colour.
- **Breaking floors** are cracked clay on a thin post, or thin ice in Frost. They hold the
  block lying down and break under it standing up.
- **The splitter** is a violet ring round a blue half and a pink half.
- **The goal** is a shaft lined with gold, just wide enough for the block, with light coming
  out of it.

## Interface

The target frame shows a first HUD in the launcher's style:

- **top left:** the world, the number of the level and its name;
- **top middle:** the moves, over a bar that runs towards two stars. Up to the first star you
  still get three, and up to the second one two;
- **top right:** hint, undo and restart;
- **bottom left:** a dial with the side you are looking from, and the keys that matter now.

This is a sketch. The final interface comes in phase 4.

## Found in today's game

To be put right as the remake goes on:

- The tip about fragile tiles shows on level 2, and the one about switches on level 3. The
  first fragile tile is on level 7, and the first switch on level 8.
- Three stars are praised with "par beaten". Par is the best number there is, so it can be
  reached but never beaten.
- A bridge that is down cannot be seen at all, so the first switch is a surprise.

## Assets

Everything is made in code:

- pillars, broken pillars and fallen stones, carved floors, plates, bridges, the splitter and
  the goal;
- the block, its panes and its two hearts;
- four kinds of lake, with their beds, banks, water and ice;
- trees, firs, grass, ivy, reeds, water lilies, crystals, icicles, snow, paper lanterns and
  moths;
- the pictures on all of it.

No asset needs a licence.

## Engine work

- **Done for this phase:** water that you can see into can now mirror the scene as well
  (`Material.planar_reflection` with `alpha_mode="blend"`). Before, only solid surfaces could.
- **Needed in Rebuild:**
  - the game's state driving the scene: rolling, falling, plates, bridges on their way,
    breaking floors, splitting and joining, and going home;
  - the lake of the next level made on a background thread. A place takes about two seconds
    to make here, and a level in it another 0.2 to 0.7;
  - the level select in the engine window.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for the first
eight remakes. The heaviest of the 24 levels took:

- 102 draws, in Dusk, and 164 into the sun's shadow maps;
- about 840,000 triangles, in Meadow, most of them leaves and grass.

In Dusk, Frost and Neon the water also draws what it mirrors a second time, at half the
resolution. No real GPU has run any of it yet.

## What the Rebuild phase must deliver

- **Playable:** all 24 levels and the level select end to end on the engine, with stars,
  trophies and saves.
- **Matches the target:** the four places look like their mood-board frames.
- **Same game:** rules, levels and timing are unchanged, and the tests that play the game still
  pass.
- **Clear at a glance:** floors, gaps, plates and their bridges can be told apart in every
  place, from every side.
- **No stalls:** opening a level never freezes the game.
- **Fast enough:** 60 fps in the local tests.

## Phase 2: Rebuild

![The level select, open and locked; a level rising out of its lake; a roll, a floor that breaks and a fall; round and square plates with their bridges; the view turned; a hint; the block split, steered and joined; the way home and the results, played in the engine window](media/tumble-block-rebuild.jpg)

The game now runs on the engine in the engine window, from the level select to the results:

- the four places from the Direction phase, laid out round the game's own 24 levels;
- the block, rolling, falling and splitting exactly where the rules have it;
- the level select, with a picture of every level and the chosen one live beside the cards;
- a first version of the HUD.

The classic window (`arcadium --classic`) keeps its old look. Both windows run the same game
logic, so stars, best moves, trophies and saves are shared.

### What you see

| Moment | What you see |
|---|---|
| Choosing a level | Its picture at once, then the level itself, turning slowly on its lake |
| Opening it | The view comes over from beside the cards. A level you go on to rises out of the water, floor after floor from the start on, and the block drops in |
| A roll | The block tips over its edge and lands with a little dust. Its cyan and pink ends stay where they come to lie, so you can follow which is which |
| A plate | It sinks in and flashes, and its bridge comes up out of the shaft where it waited |
| The edge | The block tips over it, turns on the way down if there is room, and goes into the water with a splash, or through the ice |
| A breaking floor | It bursts into pieces, and the block goes straight down after them. A new one comes up with the next try |
| The splitter | The block comes apart into two cubes, A in cyan and B in pink, which hop to the floors with their letters |
| Joining | They close with a flash, each half where its cube was |
| The way home | The block sinks into the golden shaft, and light comes up out of it |

- **Locked levels** stay in the dark, with a line that says what opens them.
- **Reduced motion:** levels don't rise or turn, bridges are up at once, and the view stays
  still. The block still rolls and falls, because that is the game.

### Clear at a glance

A test looks at the finished picture in all four places and from all four sides, and measures
how far each kind of floor is from the plain floor in hue, which shadows don't change.
Breaking floors, both kinds of plates, the splitter and the way home are all at least three
and a half times as far from it as its own stones are from each other. That took one change
since the mood board:

- **Frost:** the breaking floors are mint green instead of turquoise. They had the colour of
  the lake, and one that lay in the shadow of the block looked like a hole.

The hardest to tell by colour alone are the gaps in Neon, where floors and water are both
deep blue. The lit rims of the floors and the lines of light down the pillars give them away.

### Loading

- **In the level select** you never wait. The picture of a level stands in until its lake is
  laid out. Moving over the cards lays out nothing until you stop on one.
- **Opening a level** that isn't ready shows its picture and its name. On the development
  machine the first lake took about 6 seconds from the start of the game, behind the level
  select, and the first level of another place 2 to 3 seconds. The clock doesn't run
  meanwhile.
- **Going on** is ready before you are: the next level is laid out while you play this one, and
  the last five are kept.

### What changed in the game logic

No rule, level or number changed. Four small mistakes were put right, in both windows:

- **Tips** come on the first level that has something new. Some came on the wrong level.
- **Three stars** are said to be for the fewest moves. The results used to say "par beaten",
  but par is the shortest way there is, so nobody can beat it.
- **"Two cubes!"** goes away once they have joined.
- **The line under a locked level** stays the same time at every frame rate.

In `game.py`, these depend on the window:

- **Pointer:** the engine window uses its own cards, Play button, round buttons and arrows.
- **Waiting:** nothing moves while a lake is being laid out.

New tests, in `tests/test_tumble_block_3d.py`:

- the same hand in both windows, giving the same game to the last decimal;
- all 24 levels from the first to the last, in the fewest moves, each with three stars;
- the block drawn where the rules have it, never jumping, with its ends where they came to
  lie, also after joining and undoing;
- more than a thousand falls, none of which goes through a pillar that is still standing.
  Only where the block tips into a hole of its own width does it brush the rim;
- bridges, broken floors, the splash, and a level rising out of its lake;
- loading, the next level ready ahead, and old ones let go;
- the level select, the HUD and every button, from 4:3 to 32:9;
- floors, gaps and plates told apart, as above;
- effects that never touch the game's chance, and reduced motion.

### Performance

- **CPU work:** a frame takes about 5 ms on the development machine, without the drawing
  itself.
- **Drawing:** at most 104 draws, and 164 into the sun's shadow maps, both in Dusk.
- **While something loads,** the longest frames used to take up to 390 ms. The loading thread
  now passes the processor back ten times as often, and the longest took about 160 ms, behind
  the loading picture. That helps every remade game.
- **Memory:** a lake takes between 4 and 5 MB, and five are kept.
- **Not yet measured on real hardware.** The 60 fps target still has to be checked on a real
  GPU; LOCAL_TESTING.md has the steps.

### Left for later phases

- **Interface:** the final design and motion of the HUD and the level select, the start and
  end panels, and the launcher cover.
- **Playtest:** how hard the levels are, and in which order. The hint is free, which may make
  stars too easy.

## Phase 3: Feel

![Twelve moments: the block set down, a plate pressed with its bridge on the way up, the bridge arrived, crumbs of a breaking floor, a splash among the lilies, a hole in the ice, sparks and gold leaf at the goal and the leaf coming down, a fish ring in the meadow, fireflies at dusk, snow on the frozen lake and light over the neon water. Most are seen from closer](media/tumble-block-feel.jpg)

### Sound

Both windows get the new sound, made in code (`games/block_roll/sound.py`) and tuned to D
major, the key of the game's music. The game no longer uses any shared sound, and its old
recorded effects are gone.

| Moment | What you hear |
|---|---|
| A roll ends | The golden case on stone: short and soft. Standing up it is lower, a single cube higher |
| On a breaking floor | Hollow clay, or thin ice in Frost |
| Set down from above | A heavier knock |
| A plate | A click (round) or two clunks (square), and its bridge grinding up or down: one sound for both. One, two or three dots sound D, F# or A |
| Over the edge | A scrape and a drop, then the splash, or the plunge through the ice |
| A floor breaks | Clay crumbling, or ice splintering |
| The splitter, joining | A note that parts in two, and two that close into one |
| Home | Four bells going down into the shaft |
| Level done | A chord of bells, unless a new trophy rings instead |
| Undo, hint, a move that can't be made | A short draw back, two glass notes, two dull knocks |

Each moment has one sound. Buttons, turning the view, swapping cubes, the restart itself and
the level select are silent.

| Lake | All the time | Now and then, far off |
|---|---|---|
| Meadow | Water lapping, leaves, insects | A bird, a fish |
| Dusk | A soft wind, crickets | A frog, a temple bell |
| Frost | A thin whistling wind | The ice creaking, a gust |
| Neon | The hum of the lights | A crystal chiming, bubbles |

### How things come to rest

Only the picture moves. The rules and their exact positions are as before.

- **A landing** gives: the floors under the block dip a few centimetres with it and come back.
  Standing up is heavier than lying down, and being set down from above heavier still.
- **Plates** spring as they go down and come up. **Bridges** sag as they arrive, and hold.
- **Dust** from a landing is thicker and darker than before.
- **A breaking floor** now throws twice as many crumbs, twice as big, in a cloud of clay dust.
- **The goal** throws gold leaf, solid pieces that flutter down round the hole, which shows on
  pale stone in daylight where light alone did not.
- **Each lake** has some small life: fish rising in the meadow, fireflies at dusk, snow on the
  frozen lake, sparks of light off the neon water.

### Camera, reduced motion and rumble

- **The camera never shakes** in the engine window. The classic window is as it was.
- **Reduced motion** takes away the dips, springs, dust, crumbs, sparks, gold and the life on
  the lakes. The broken pieces of floor and the splash stay, as they show where things went,
  and every sound stays.
- **Gamepad rumble:** a tick for a roll, firmer standing up, a push for a plate, a knock for a
  breaking floor, the splash, the splitter, joining, a refused move and a long one for home.

### Not verified here

- **Sound:** tested for length, loops and one sound per moment, but nobody has listened to it.
- **Rumble:** not tried on a real gamepad.
- **Small things** (dust, the life on the lakes) are subtle at full-screen size, fireflies and
  snow most of all.
- **A splash on the near side** of a few levels happens below the edge of the screen; the
  camera is as it was.
- **Frame rate:** not yet measured on a real GPU.

`python tools/tumble_block_shots.py --feel` stages the moments above and saves the sheet.

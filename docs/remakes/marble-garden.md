# Marble Garden remake

**Phase 1 (Direction) is ready for review.** This is the seventh remake on the Arcadium
engine, after [Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md),
[Dune Runner](dune-runner.md), [Spectre Hunter](spectre-hunter.md),
[Word Rescue](word-rescue.md) and [Lantern Maze](lantern-maze.md). See
[ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: Hedge Bend, rendered by the engine](media/marble-garden-target.jpg)

The target frame is rendered by the engine from code. It is one of the game's own
courses under the game's own physics, and `python tools/demos/marble_garden_target.py`
lets you play it:

- The arrow keys or W, A, S, D tilt the garden, and so does dragging with the mouse.
- N and B open the next and the previous course, all twelve of them.
- 1 to 5 show one course in each garden, R starts again, and Tab hides the HUD.
- `--look meadow`, `dusk`, `orchard`, `lantern` or `aurora` opens in another garden, and
  `--look orchard:7` opens any course in any garden.
- `--look cast` lines up everything that stands on the lawns.

The mood board below collects the five gardens and their palettes, the marble and the
rest of the cast, the holes, the materials and today's version for comparison
(`tools/demos/marble_garden_moodboard.py` builds it).

![Mood board](media/marble-garden-moodboard.jpg)

## The pitch

A formal garden hangs above the clouds, and you hold it by its edges. Lean it a little
and a glass marble rolls between clipped hedges, over the mown stripes, towards a golden
cup in the corner. Lean it too far and the marble finds a hole, and through that hole
there is nothing but air, a cloud, and fields a very long way down.

Today's Marble Garden is a flat board of one colour with green blocks and black squares
on it, drawn at 1280 x 720. The remake keeps every course and every number, and makes the
board a place.

## Pillars

| Pillar | What it means in the game |
|---|---|
| A real board in your hands | The whole garden leans, plants, water, flags and all, by exactly as much as you ask. The shadows and the light in the glass move with it. |
| Holes you can see through | A hole goes right through turf and earth. What shows in it is the country far below, so nothing else can be mistaken for one. |
| Every colour has a meaning | Crimson is you, cyan is a gem, amber hurries you along, orange throws you back, gold is the way out. Pink flags turn green once reached. No plant wears these colours large enough to confuse them. |
| Same courses, living gardens | The courses, the physics, the clock and the stars are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Courses:** all twelve, cell for cell, with the same time limits.
- **Physics:** the pull, the bounce, the one-way water, the speed plates, the bumpers, how
  near a hole swallows the marble and how near the cup takes it.
- **Scoring:** gems, seconds lost to a fall, and the three stars.
- **Modes:** Courses and Time Attack.
- **Progress:** stars, best times, the five trophies and saves.
- **Controls:** keyboard, mouse, gamepad and touch.

## Scale and camera

- **Scale:** one cell of a course is one metre. The marble is as large as the physics says
  it is, 58 cm across, and so are the bumpers. Hedges stand 56 cm high, as today.
- **Camera:** straight on and from above, at the 57 degrees the game already uses, as near
  as the course fits. It never moves. The garden leans by up to 10 degrees, as it does now.
- **Nothing important is ever hidden.** Tests go through every course, leaning every way:
  the whole board stays in the picture on screens from 4:3 to 21:9, and the top of the
  marble always shows over the hedge in front of it.
- **Post:** filmic tone mapping, a soft bloom on the gems, the lanterns and the cup, and a
  light vignette.

## The five gardens

Today's five worlds change the colour of the board. Each now has its own lawn, hedges,
light and country below.

| Courses | Garden | Lawn and hedges | Light | Far below |
|---|---|---|---|---|
| 1 to 3 | Meadow | Mown stripes and daisies; dark green box | A clear morning | Fields, copses and a river |
| 4 to 6 | Dusk | Lavender grass; dark hedges in violet flower | A low sun, pink on the stone | A sea with islands |
| 7, 8 | Orchard | Gold-green grass with fallen leaves; hedges with red berries | A warm afternoon | Autumn woods |
| 9 to 11 | Lantern Night | Blue-green grass; paper lanterns on the hedges | The moon and the lanterns | A lake, and a town's lights |
| 12 | Aurora | Frost, and snow lying on the hedges | The northern lights, green and violet | Snowy peaks |

- **Every blade and leaf is there.** The lawns, the wild border outside the wall and the
  hedges are grown, not painted. A course is 170,000 to 430,000 triangles, most of them
  plants.
- **The ground agrees with the physics.** Lawns, holes, water and walls are cut from the
  course's own grid, and tests hold them to the game's rules. The marble never falls where
  there is grass, and a hole never reaches out of its own cell, except where it takes a few
  centimetres off a corner of lawn.
- **Nothing grows where you have to look.** Grass keeps off the plates, the flagstones, the
  bumpers' rails and the cup, and stays low in front of the board, behind its wall.
- **A course always looks the same.** Where each flower grows comes from the course, never
  from the game's own chance.

## What stands on the lawns

- **The marble** is clear glass round a crimson and cream swirl. The glass bends the lawn
  behind it and catches the sky, the swirl shows which way and how fast it rolls, and the
  light that passes through it lands red in its shadow.
- **A gem** is a cut aquamarine that turns in the air and flashes as its facets pass the sun.
- **A bumper** is a fat orange toadstool with white warts. The moving ones slide along brass
  rails, so you can see how far they go before they come.
- **A speed plate** is a brass tray of amber arrows, lit in turn in the direction it throws.
- **One-way water** runs over sunken brass arrows, with foam that moves the same way. The
  current can be read even when it stands still in a picture.
- **A checkpoint** is a flagstone ringed with pink buds, under a pink flag. When you reach it
  the flag turns green and the buds open white, so it never depends on colour alone.
- **The cup** is polished gold, with the tallest flag in the garden.

## Interface

The target frame shows a first HUD in the launcher's style:

- **left:** the number and the name of the course;
- **middle:** the clock, over a bar of the time left. A star marks how much must be left for
  the second star;
- **right:** the gems, one for each on the course;
- **below:** a round brass level whose ball shows how you are leaning the garden.

This is a sketch for the Interface phase, which designs the HUD, the course select, the
start and end panels and the launcher cover.

## Assets

Everything is made in code:

- the ground: turf, stone edges, earth, rock, water and its bed, and the low wall;
- the plants: grass, hedges, topiary, flowers, berries, fallen leaves and snow;
- the marble, gems, toadstools, flags, cup, plates and paper lanterns;
- the five countries below, and clouds with real thickness and light in them.

No asset needs a licence.

## Engine work

- **Done for this phase:**
  - clear solid bodies (`Material.refraction` and `thickness`). What is behind a glass ball
    is bent, magnified and turned over as in the real thing, and what is inside it shows;
  - light through thin things (`Material.translucency`), for leaves, grass and petals;
  - pictures that run over a surface (`Material.uv_shift`), for flowing water;
  - rings and bowls turned from an outline (`mesh.revolve`), moved here from Lantern Maze.
- **Needed in Rebuild:**
  - the game's state driving the scene: falls, the cup, checkpoints, kicks and bounces;
  - gardens made ahead of time on a background thread. A garden's pictures take 2 to 3
    seconds here and a course up to 1 second, which would be a visible pause;
  - course select on the engine, with pictures of the real gardens.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for the first
six remakes. Over the twelve courses, the heaviest took:

- 143 draws and 456,000 triangles for the picture (not the same course for both);
- 208 draws into the sun's shadow maps.

The glass marble needs a copy of the picture behind it, once a frame. No real GPU has run
any of it yet.

## What the Rebuild phase must deliver

- **Playable:** both modes end to end on the engine, with course select, trophies and saves.
- **Matches the target:** the five gardens look like their mood-board frames.
- **Same game:** courses, physics and numbers are unchanged, and the tests that play the
  game still pass.
- **Clear at a glance:** marble, gems, holes, water and plates can be told apart in all five
  gardens, by night as well as by day.
- **No stalls:** opening a course or going on to the next never freezes the game.
- **Fast enough:** 60 fps in the local tests.

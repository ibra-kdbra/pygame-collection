# Marble Garden remake

**Phase 3 (Feel) is ready for review** (see [below](#phase-3-feel)). Phases 1 (Direction)
and 2 (Rebuild) are approved. This is the seventh remake on the Arcadium engine, after [Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md),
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

## Phase 2: Rebuild

![The course select, open and locked; the five gardens; a gem, a fall, a toadstool, speed plates and a checkpoint; the last seconds, the cup, Time Attack and the results, played in the engine window](media/marble-garden-rebuild.jpg)

The game now runs on the engine in the engine window, from the course select to the
results:

- the five gardens from the Direction phase, planted over the game's own twelve courses;
- the marble, rolling and falling exactly where the physics has it;
- the course select, with a picture of every course and the chosen garden live beside the
  cards;
- a first version of the HUD.

The classic window (`arcadium --classic`) keeps its flat board. Both windows run the same
game logic, so stars, best times, trophies and saves are shared.

### What you see

| Moment | What you see |
|---|---|
| Choosing a course | Its picture at once, then the garden itself, swaying in the air. The country behind the cards is the one below it |
| Opening it | The garden swings over to the middle and comes to rest, and the marble drops in |
| A gem | It shrinks away in a ring of light and cyan splinters, with the seconds it is worth |
| A toadstool | It squashes the way you came, and throws you back |
| A speed plate | Its arrows flash and a gust of grass goes with you |
| A hedge or the wall | Hedges lose a few leaves, stone gives a little dust |
| A checkpoint | The flag turns green and the buds round the stone open |
| A hole | The marble drops through the board and away towards the country, and the clock shows what it cost |
| The cup | It drops in with a burst of gold |
| The next course | Clouds close, and the next garden rises out of them |

- **Locked courses** stay in the dark, with a line that says what opens them.
- **Reduced motion:** gardens don't rise, sway or swing over, and gems vanish at once. The
  garden still leans, because that is the game.

### Clear at a glance

A test looks at the finished picture in all five gardens and measures how far each thing's
colour is from the lawn beside it. The marble, gems, holes, water, plates, toadstools,
checkpoints and the cup are all at least twice as far from the lawn as its own blades are
from each other. That took two changes since the mood board:

- **Aurora:** the frost is a paler, slightly lilac white. On the blue one, the cyan gems and
  the stream nearly disappeared.
- **Dusk and Aurora:** the streams are a deeper blue. Each garden now has its own water.

The hardest to tell by colour alone is a hole over autumn woods in the Orchard. Its pale
stone rim and the earth inside it are what give it away.

### Loading

- **In the course select** you never wait. The picture of a course stands in until its
  garden is planted. Moving over the cards plants nothing until you stop on one.
- **Opening a course** that isn't ready shows its picture and its name. On the development
  machine the first garden took about 6 seconds from the start of the game, most of it
  behind the course select. Another garden took about 3 seconds, and another course in the
  same garden about half a second. The clock doesn't run meanwhile.
- **Going on** is ready before you are: the next course is planted while you play this
  one, and the last five are kept. If one were ever late in Time Attack, the clouds would
  stay closed a moment longer.

### What changed in the game logic

No rule or number changed. One gem moved, in both windows:

- **Bumper Alley can now be finished with all its gems.** One gem lay so close to a
  toadstool that the marble could never touch it, so the third star was out of reach. It
  now lies one cell further away, diagonally. A test plays all twelve courses with a careful
  pilot, who gets every gem and three stars on each.

In `game.py`, these depend on the window:

- **Pointer:** the engine window uses its own cards, Play button and round buttons.
- **Waiting:** nothing moves while a garden is being planted.

New tests, in `tests/test_marble_garden_3d.py`:

- the same hand in both windows, in both modes, giving the same run to the last decimal;
- all twelve courses with every gem, and Time Attack from the first course to the last;
- loading, the next course ready ahead, one that is late, and old ones let go;
- the course select: cards, locked courses, and nothing in each other's way from 4:3 to
  32:9;
- the marble drawn where the game has it, turning as much as it rolls;
- the marble and the gems told apart from every lawn while playing;
- effects that never touch the game's chance, and reduced motion.

`tests/test_marble_garden_look.py` measures everything else on the lawns, in the finished
picture.

### Performance

- **CPU work:** half of all frames took under 2 ms while playing and about 4 ms in the
  course select, on the development machine, without the drawing itself.
- **The longest frames** were 80 to 140 ms, once for each garden, when the light of its sky
  is worked out. That is work for the GPU, which the development machine doesn't have, so
  it should be far shorter on a real one. It never happens while the marble rolls.
- **Not yet measured on real hardware.** The 60 fps target still has to be checked on a
  real GPU; LOCAL_TESTING.md has the steps.

### Left for later phases

- **Interface:** the final design and motion of the HUD and the course select, the start
  and end panels, and the launcher cover.
- **Playtest:** the time limits. A careful pilot with every gem needs between a fifth and a
  half of the time, so stars may come too easily.

## Phase 3: Feel

![Twelve moments: the marble landing on its flagstone, the track it leaves in the grass, bumping a hedge, a toadstool squashed flat, a mast bending as the garden is swung over, a splash in the stream, butterflies on a hedge, geese crossing underneath, paper lanterns rising in the night, a track in the frost, the cup calling, and the marble home in it. Eight of them are seen from closer](media/marble-garden-feel.jpg)

### Sound

Both windows get the new sound, made in code (`games/marble_tilt/sound.py`) and tuned to
the key of the game's music.

- **Five gardens, five airs.** Each fades into the next as you change gardens:

  | Garden | All the time | Now and then, far off |
  |---|---|---|
  | Meadow | A breeze, a lark, a bee | A cuckoo, sheep, swifts |
  | Dusk | The sea far below, the first crickets | Gulls, a breaker, a buoy |
  | Orchard | Wind in dry leaves, wasps | A crow, an apple falling, geese |
  | Lantern Night | Crickets, paper stirring, a lake | An owl, frogs, a wind chime |
  | Aurora | A thin cold wind | Ice cracking, snow slipping, the lights themselves |

- **The marble** is a heavy ball of glass, and you hear what it rolls on: grass hushes it,
  frost crunches, stone makes it rattle and ring, and water gurgles round it. The faster it
  goes, the louder it hums.
- **What it hits:** a knock on the wall, a rustle in a hedge, a tick over a stone rim, a
  slap against the current, a boing off a toadstool. Each is as loud as the hit was hard.
- **Gems** ring a note higher for each one, and the last one opens up into a chord.
- **The garden** rustles when you swing it over, and creaks at the end of its lean. Walking
  toadstools click at the ends of their rails.
- **Where things are:** all of it is heard from the side it happens on.

### How the garden swings

`games/marble_tilt/motion3d.py`. The marble still feels exactly your tilt. What is added
is only for the eye, and small:

- **The garden is heavy.** It runs on a little when you stop (by less than one degree),
  gives by up to 9 cm when the marble knocks into it, and floats.
- **What stands on it follows.** Masts bend, lanterns rock and the grass leans, each a
  moment behind the garden. Gusts of wind run over the lawn.
- **Toadstools** squash flat and spring back, and lean into their walk.
- **The marble leaves a track.** Grass gets up again after a few seconds. In the frost the
  track takes 45 seconds to go, so you can see where you have been.
- **In the cup** the marble runs round, less and less, until it lies still.

### Camera and reduced motion

- **The camera never shakes.** The Rebuild shook it on every knock. Now the garden takes
  the knock and the picture around it holds still.
- **Reduced motion:** the garden leans with your hand and does nothing else. The wind,
  butterflies, birds and falling leaves are gone, and every sound stays.

### The gardens are alive

`games/marble_tilt/life3d.py`. None of this is in the way or means anything. Butterflies
are pale or brown, because every bright colour on the lawn says something.

- **Butterflies** sit on the hedges and make way for the marble. By night they are moths.
- **Birds** cross under the garden when you hear them: swifts, gulls and geese.
- **In the air:** seeds, blossom, orchard leaves and snow drift down and lie for a moment.
- **Lantern Night:** paper lanterns rise from the town below, on both sides of the garden.

### Effects in the 3D world

`games/marble_tilt/effects3d.py`.

| Moment | Effect |
|---|---|
| Landing on the flagstone | A puff of dust, and the grass round it jumps |
| Rolling fast over grass | Clippings fly up behind the marble |
| Running into a hedge | Its leaves come out, or its snow slides off |
| Into the stream | A splash, then a wake of rings and drops |
| Every gem collected | The cup glows and sends up sparks of gold until you are home |

The Particles setting thins all of these.

### Gamepad rumble

- **Hits:** a hard knock for the wall, a soft one for a hedge, a thump for a toadstool.
- **Ground:** a tick over a stone rim, a flutter in the water, a push on a speed plate.
- **Finds:** a light tick for a gem, a firmer one for a checkpoint, a long one for the cup.
- **Trouble:** a shudder when you fall, and a heartbeat with the last seconds.

### Fairness

No rule or number changed. The same made-up hands played all twelve courses in the classic
window, and four of them in the engine window. Every run went exactly as it did before this
phase, step for step.

### Performance

- **CPU work:** 0.4 to 1.1 ms more a frame than the Rebuild, depending on the course, on the
  development machine, with 2 to 16 more draws. Most of those are the butterflies.
- **Loops:** at most six play at once, which is as many as the game has channels for.

### Not verified here

- **Sound:** the development machine has no audio device. The loops are tested for seams,
  level and offset, but nobody has listened to them yet.
- **Rumble:** not tried on a real gamepad.
- **Comfort:** the swing has only been measured. Whether it feels right, or makes anyone
  unwell, needs a person.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/marble_garden_shots.py --feel` stages
the moments above and saves the sheet at the top of this section.

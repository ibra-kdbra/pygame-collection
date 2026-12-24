# Marble Garden remake

**Phase 5 (Playtest), the last one, is ready for review** (see [below](#phase-5-playtest)).
Phases 1 (Direction), 2 (Rebuild), 3 (Feel) and 4 (Interface) are approved. This is the seventh
remake on the Arcadium engine, after [Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md),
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

This was a sketch. [Phase 4](#phase-4-interface) designed the final interface.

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

- **Interface:** done, see [phase 4](#phase-4-interface).
- **Playtest:** the time limits, done, see [phase 5](#phase-5-playtest). A careful pilot with
  every gem needed between a fifth and a half of the time, so stars came too easily.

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

## Phase 4: Interface

![Eighteen moments: new stars and a new course arriving in the course select, a locked course, a course's name in the middle, what is new on the first course, the same on the third with a touch screen, a gem and its seconds on their way, a fall, the second star lost, a hint, the last seconds, every gem home, Time Attack with a gamepad, three, two and one star, time up on the way, a Time Attack course done, and the results](media/marble-garden-interface.jpg)

The instruments are brass and dark enamel, like something a gardener would own
(`games/marble_tilt/hud3d.py`).

### The stopwatch

- **The ring runs out** clockwise as the time does. The seconds stand in the middle.
- **A star on the ring** marks where the second star is lost. When the hand reaches it, the
  star drops off with a small sound. If a gem gives you enough time back, it returns.
- **A white mark** shows where your best run was home, so you can race it.
- **A gem's second** flies to the stopwatch and counts when it lands. The part it added
  lights up. With less than six seconds left it counts at once, so the clock is never late
  when it matters. (It was 1.5 seconds until [phase 5](#phase-5-playtest).)
- **A fall** shows its 4 seconds in red, on the ring and where the marble fell.
- **The last ten seconds** turn everything red, beating with the ticks.

### Course, gems and stars

- **Left:** the course and your best time. In Time Attack, the twelve courses as dots and the
  total so far. A new course's name first stands in the middle, then flies to its plate.
- **Right:** a gem lights up for each one you have. Beside them, **On track for** shows the
  stars you would get if you were home now.
- **Below:** the round level, and the buttons with the key for the device in use.

### Before you tilt

- **What the stars are for**, with this course's own numbers: reach the cup, 18 s left, all
  3 gems.
- **Labels point at what is new:** the cup and the gems on course 1, holes on 3, toadstools
  on 4, streams on 5, plates on 6, checkpoints on 8. They stay away once you have cleared
  the course.
- **The controls** for the device in use. The clock waits for your first tilt, as before.

### Hints

Five things are said when they matter, twice at most in all: the star on the stopwatch, the
gems you are about to leave behind, leaning less near holes, streams that only go one way,
and starting over once the stars are gone.

### When a course ends

The stars are awarded one by one, each a note higher, over what it was for. A star you
missed says what was needed. Then your time, beside your best.

| How it went | Title | Tip |
|---|---|---|
| Three stars, no falls | Flawless | 5.6 s faster than ever before. |
| Three stars, with falls | Every star | 0.8 s behind your best. |
| Two stars | Nice roll | 2 more gems for the third star. |
| One star | Home at last | 3.3 s faster keeps the second star. |
| One star, lost by falling | Home at last | Without the falls, that was three stars. |
| One star, under 5 seconds left | Just in time | The same tips as above. |
| Time up near the cup | So close | The cup was just ahead. |
| Time up during a fall | Time's up | That fall took the last 4 seconds. |
| Time up after many falls | Time's up | 3 falls took 12 seconds. Lean less near the edges. |
| Time up, gems left behind | Time's up | The 4 gems left behind were worth 4 seconds. |
| Any other time up | Time's up | You were 35% of the way to the cup. |

- **Time up** also shows how far you got: the way to the cup laid out straight, with the gems
  along it.
- **A press goes on** after a second, and it goes on by itself after about four. R starts the
  course over at once, without the results in between.
- **Time Attack** shows a short card between two courses: this course, the total, and how
  many are done.

### Course select

`games/marble_tilt/menu3d.py`:

- **New stars arrive** on their cards one by one when you come back, then the lock comes off
  the course they opened.
- **The chosen course** shows what each star is for and which you have, your best time, and
  its time limit. A locked one names the course to clear.
- **Ways out:** Esc, B and a button at the top left leave. Esc used to open the pause menu
  there, although the screen said it would leave.
- **On a touch screen** the first tap shows a course and the second plays it.

### Every window

Nothing overlaps from half a 16:9 screen (8:9) to 32:9. In a narrow window the course select
puts what there is to know under the cards, and the instruments move closer together.

### What changed in the game logic

No rule or number changed, and the same hands still play every course exactly as before in
both windows. In both windows:

- **A clear is saved the moment the marble is home.** It used to be saved with the results,
  so quitting right after the cup could lose it.
- **The results** have the titles and tips above. They show all your stars, then this
  course's stars, time, gems and falls. Times always carry their unit.
- **After the last course** the results lead back to the course select.
- **Losing the second star** has a sound, and so has getting it back.

Only in the engine window: the longer end of a course, the gamepad's Y for the course select,
and a pause button on touch screens. The classic window keeps its pace and its own look.

### Launcher

The launcher's card, backdrop and preview show cover art the engine rendered from the game:
the marble beside the last gem, almost home (`arcadium/assets/covers/marble_tilt.jpg`,
credited in `assets/CREDITS.md`). Without the file, the old drawing comes back.

### Reduced motion

Nothing flies, slides or bounces: a course's name is on its plate from the start, gems and
seconds count at once, and stars are simply there.

### Shared code

- **`Canvas.arc`** draws a part of a ring with round ends.
- **`Canvas.ring`** now keeps its width in proportion. It was a fixed number of screen pixels,
  so rings were too thin on a 4K screen and too thick in a small window. This shows wherever
  a game or a menu draws one.

### Performance

The new HUD costs no more than the old one: half of all frames took 7 to 10 ms on the
development machine, both before and after, without the GPU's own work.

New tests are in `tests/test_marble_garden_interface.py`, with the ring and the arc in
`tests/test_engine_2d.py`.

### Not verified here

- **Touch and gamepad:** tested with made-up taps and button presses, not with real ones.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/marble_garden_shots.py --interface`
makes the pictures above.

## Phase 5: Playtest

![How often a go wins all three stars on each course, before and after, for an average player and a beginner; Pond Hop before and after; and a finished Checkpoint Run that needed 56 seconds left for its second star](media/marble-garden-playtest.jpg)

### How it was measured

`tools/marble_garden_playtest.py` plays the game's own rules without a window, on every core,
in about a minute. The full tables are in
[marble-garden-playtest.md](marble-garden-playtest.md).

Three made-up players see the marble a moment late, press arrow keys no faster than a hand
can, and slip now and then:

| Player | Sees the marble | Presses again after | Rolls at up to | Slips |
|---|---|---|---|---|
| Expert | 0.18 s late | 0.08 s | 5 cells a second | once a minute |
| Average | 0.27 s | 0.13 s | 3.5 | 4 times |
| Beginner | 0.35 s | 0.19 s | 2.5 | 8 times |

They answered five questions:

- **Does everybody get home**, and how much is left on the clock? 40 goes for each player on
  each course.
- **What do the stars ask for?** The same goes, counted by stars.
- **Are the gems worth it?** Every gem first, against straight for the cup.
- **Are keys a handicap** against a stick or a finger?
- **How does a Time Attack go**, and where does it end?

### What it found, and what changed

Everything here changed in both windows.

1. **Stars came by themselves.** The second star needed 35 % of the time left on every course,
   and the average player had 69 to 92 %. They won all 36 stars in 12 goes, one for each
   course. Even beginners won all three stars in 68 goes of 100.
   - **Change:** every course has a time limit and a mark for the second star of its own. The
     limit leaves a beginner time to get home, and the mark is near what a clean average run
     leaves.
   - **Result:** the average player wins three stars in 84 goes of 100, and in 45 on Grand
     Finale. A beginner wins them on the first courses and has to get better for the rest.
2. **On Checkpoint Run the clock could not show a better time.** Six gems gave back nine
   seconds, all that a good run takes, so its best time stopped at the lowest one there is.
   - **Change:** a gem gives back 1 second instead of 1.5.
   - **Result:** a good run is written down as about 3 seconds, and can be beaten.
3. **Pond Hop, the third course, was the hardest one for beginners.** 30 goes of 100 got home,
   with 4.5 falls in each. The way round two of its ponds was two cells wide, straight after
   another pond.
   - **Change:** the ponds are further apart, and every way round is at least three cells wide.
   - **Result:** 70 of 100 get home, with 1.8 falls. It is a little quicker for the others too.
4. **In Time Attack, R after a fall was faster than playing on.** Starting over kept the time
   spent rolling, but forgot the 4 seconds of each fall. With no time left after a fall, it even
   saved the run.
   - **Change:** falls are added to the total, and a run that is lost stays lost.
   - **Change:** the total on the way is the one that counts in the end, with gems and falls in it.

Three things are as they should be:

- **Gems are a choice.** On five courses the average player is 3 to 5 seconds quicker going
  straight for the cup. On Checkpoint Run, Snail Shell and Hedge Maze fetching them is 2 to 3
  seconds quicker, and the second star is hard to get without them.
- **Arrow keys are enough.** With a stick or a finger beginners get home more often, 99 goes
  of 100 against 88. For the average player it makes no difference.
- **The marble never gets stuck**, and the game plays the same at 30, 60 and 144 frames a
  second.

### The new times

| Course | Limit, s | Left for the second star, s |
|---|---|---|
| 1 First Lawn | 30 | 10.5 → 18 |
| 2 Hedge Bend | 40 | 14 → 20 |
| 3 Pond Hop | 55 | 19.3 → 38 |
| 4 Bumper Alley | 50 → 35 | 17.5 → 20 |
| 5 Slope Garden | 55 | 19.3 → 37 |
| 6 Speed Lane | 55 → 60 | 19.3 → 44 |
| 7 Gem Orchard | 60 → 45 | 21 → 31 |
| 8 Checkpoint Run | 65 | 22.8 → 56 |
| 9 Pinball Lawn | 60 → 40 | 21 → 25 |
| 10 Snail Shell | 80 → 75 | 28 → 57 |
| 11 Hedge Maze | 70 → 40 | 24.5 → 26 |
| 12 Grand Finale | 90 → 60 | 31.5 → 48 |

### Difficulty

Before and after, for goes at every gem:

| | Expert | Average | Beginner |
|---|---|---|---|
| Gets home | all | all | 88 → 88 in 100 |
| Gets home on Pond Hop | all | all | 30 → 70 in 100 |
| Three stars | all → nearly all | 99 → 84 in 100 | 68 → 11 in 100 |
| Goes to win all 36 stars | 12 → 12 | 12 → 15 | 25 → only with practice |
| Finishes a Time Attack | all | all | 25 → 25 in 100 |
| Time Attack total | 1.0 → 1.4 min | 2.2 → 2.5 min | 5.7 → 6.4 min |

- **Grand Finale is harder for beginners:** 75 goes of 100 get home, where all of them did. It is
  the last course, and it had 90 seconds for a run that takes the average
  player 18.
- **Stars you have stay.** Best times and the best Time Attack total are written as they would be
  with today's gems, once, so they can still be beaten. That assumes every gem was taken; a time
  without them gets easier to beat.
- **Not modelled:** seeing a course for the first time. The made-up players know the way and never
  hesitate. How long a person looks before the first tilt doesn't count, but how the marks feel on
  a first go only people can say.

### Found in review

An independent review of the code found these, all fixed:

- after a fall the made-up players believed for a moment that they were still at the hole, and
  some fell again at once. The tables were measured again, before and after;
- the old Time Attack record had not been brought up to date with the best times;
- the report showed a time of 0 where nobody had got home;
- a damaged save with an empty best time would have kept the game from starting.

The first scene of this remake, `marble_garden_target.py`, keeps the star where it was on its clock,
so it still matches the target frame.

### Frame cost

On the development machine, Python's share of a frame:

| | A frame (one in twenty takes longer than) |
|---|---|
| Course 3, Pond Hop | 8.7 ms (10.7 ms) |
| Course 8, Checkpoint Run | 11.3 ms (13.2 ms) |
| Course 12, Grand Finale | 10.0 ms (12.5 ms) |

It is within 1 ms of what it was before this phase, measured on the same machine with the same
number of things in the picture. At 60 fps a frame has 16.7 ms. The development machine has no
GPU, so 60 fps still has to be confirmed on real hardware.

### Status against the Rebuild criteria

| Criterion | Status |
|---|---|
| Both modes playable end to end on the engine, with course select, trophies and saves | Done; covered by tests, and the rules played through by the made-up players |
| The five gardens look like their mood-board frames | Done |
| Same courses, physics and numbers | Done, with measured changes in both windows: the list above |
| Marble, gems, holes, water and plates can be told apart in all five gardens | Done; measured in the [Rebuild phase](#clear-at-a-glance) |
| Opening a course or going on to the next never freezes the game | Done on the development machine |
| 60 fps in the local tests | **Not yet confirmed:** needs a real GPU. Use LOCAL_TESTING.md, D31 to D35 |

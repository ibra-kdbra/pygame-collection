# Blockfall remake

**Phases 1 to 3, Direction, [Rebuild](#phase-2-rebuild) and [Feel](#phase-3-feel), are approved.
[Phase 4, Interface](#phase-4-interface), is ready for review:** a finger or the mouse can lead a
piece, and a run opens and ends with a page of its own. This is the fourteenth remake on the
Arcadium engine.
Before it came [Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md),
[Dune Runner](dune-runner.md), [Spectre Hunter](spectre-hunter.md),
[Word Rescue](word-rescue.md), [Lantern Maze](lantern-maze.md),
[Marble Garden](marble-garden.md), [Skyline Stack](skyline-stack.md),
[Tumble Block](tumble-block.md), [Neon Arena](neon-arena.md),
[Ember Depths](ember-depths.md), [Astro Drift](astro-drift.md) and
[Paddle Duel](paddle-duel.md). See [ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: a long piece on its way to four rows at once in the Library, rendered by the engine](media/blockfall-target.jpg)

The target frame is rendered by the engine from code. The real game runs in it, with its own
rules and its own view, and `python tools/demos/blockfall_target.py` lets you play it:

- The left and right arrows move a piece, up turns it, down makes it fall faster, Space drops it
  and C holds it.
- 1 to 6 change the hall. 6 is the one for Ultra.
- H lets the game play by itself, and takes it back.
- L lets the lowest row go, to see its light. R starts again, and F1 hides the HUD.
- `--look noon`, `dusk`, `aurora`, `stars`, `eclipse`, `clear`, `high` or `empty` opens on another
  scene.
- `--look stones` lines up all seven stones and the settings that wait for them, `--look close`
  shows the window from close by, and `--look dial` looks up at the clock above it.

The mood board below collects the six halls and their palettes, the stones, the materials and
today's version for comparison (`tools/demos/blockfall_moodboard.py` builds it).

![Mood board](media/blockfall-moodboard.jpg)

## The pitch

The House of Hours is a house in which every hall looks out on another time of the day. Each has
one tall window, and all of them have gone dark: the glass is smoked, and the settings in it are
empty. You are the one who puts the stones back.

They come down one piece at a time, cut and clear, and whatever light there is outside shines
through them and throws their colours into the hall. A row that is full holds more light than it
can bear. It lets it all go, and is empty again.

Today's Blockfall is a dark field with glossy squares in it. It plays very well: the pieces turn as
they should, the ghost is exact, and nothing about its controls gets in the way. All of that stays.
The remake gives it stones worth looking at, and a reason to fill rows that you can see.

## Pillars

| Pillar | What it means in the game |
|---|---|
| A window you fill with light | The stack is stained glass. What you have built is what lights the hall, on the floor, on the walls and in the air. |
| The hour goes with your lines | Marathon leads from dawn to the stars, thirty lines to a hall. You can see how far you have come without reading a number. |
| Clear at a glance | The window never moves, its cells stay square, and nothing lies in front of it. Every kind of piece has its own colour and its own cut. |
| Same rules, same scores | Pieces, turns, speeds, delays and points are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Rules:** the ten by twenty field, seven pieces from a bag, turns and kicks, the ghost, holding,
  and how long a piece may lie before it locks.
- **Modes:** Marathon, 150 lines with a new level every ten, and Ultra, two minutes for as many
  points as you can make.
- **Points:** singles to quads, spins, combos, back-to-back and the all clear.
- **Progress:** saves, high scores, the daily run and the trophies.
- **Controls:** keyboard, gamepad, and the buttons for mouse and touch. (The
  [interface](#a-piece-in-your-hand) added a second way to play with those two.)

Nothing in the rules (`game.py`, `logic.py`) changed for this phase. The target scene plays by them.

## Scale and camera

- **Scale:** a stone is 25 cm wide, and the window 2.5 by 5 m. It begins at the height of your
  hips.
- **Camera:** it stands in the hall and looks straight at the window. It may sway a little, and then
  the lamps, the floor and the view outside move, but the window does not: not by a twentieth of a
  pixel at 4K. Tests measure that.
- **All that matters is always in the picture,** on every shape of screen from 32:9 to an upright
  9:16: the field, what you hold, and the five pieces that come next. A wide screen sees more of
  the hall, and an upright one the whole clock above the window.
- **What it costs:** a cell is 40 pixels wide at 1080p instead of today's 45, because there is a
  hall around it. The stones make up for that by being easier to tell apart. Whether they do so
  entirely is something for the Playtest to measure.

## The six halls

Today both modes and all levels look alike. Now each has a place of its own.

| Hall | When | Outside | Inside |
|---|---|---|---|
| The Library | Lines 1 to 30 | Dawn over mountains in the mist | Walnut and oak, books to the ceiling, a globe, reading lamps and an armchair |
| The Bath | 31 to 60 | Noon, a bay and a white town with a lighthouse | White plaster, tiles like a fish's scales, a pool and orange trees |
| The Station | 61 to 90 | The last sun over a harbour and its clock tower | Brick and iron, a great clock, lamps and benches |
| The Ice Hall | 91 to 120 | Northern lights over a frozen sea | Blue ice, icicles, clear crystals, snow, and an expedition's crates and storm lamps |
| The Observatory | 121 to 150 | Beyond the hours: a world with rings, its moon and the river of stars | Dark marble with veins of gold, a telescope and orreries |
| The Eclipse | Ultra | A total eclipse over dunes and flat hills of red stone | A lookout of rammed earth: two tall hourglasses with glowing sand, an old camera on its tripod and a folding chair |

- **They are everyday places:** somewhere to read, to bathe, to wait for a train or to look at the
  sky. No candles, and nothing that belongs to a religion.
- **Ultra's two minutes are those of the eclipse.** The moon goes on its way with the clock, and the
  sand runs in the hourglasses: you can see how much time is left.
- **A clock of coloured glass** is set above every window, and its hands show the hall's own hour:
  ten past six in the Library, noon in the Bath.
- **Each hall has its own openings,** and its metal, its floor and its lamps follow from what it is.
- **The stones keep their colours in every light,** and the glass behind them is dark at noon as
  well as under the stars.

## What things are made of

- **The stones are cut, and the light goes through them.** The engine follows it from facet to
  facet until it finds its way out. So they sparkle as they turn and fall, and none of that is
  painted on.
- **Seven kinds, seven cuts,** so that colour is never the only sign:

  | Piece | Stone | Cut |
  |---|---|---|
  | I | Aquamarine | Step: long, calm facets along its sides |
  | O | Topaz | Cushion: a rounded square with a square table |
  | T | Amethyst | Princess: a sharp square, its table on its corner |
  | S | Peridot | Hexagon: a table with six sides |
  | Z | Ruby | Trillion: three sides to everything but its outline |
  | J | Sapphire | Brilliant: the only round one |
  | L | Fire opal | Rose: no table, a low dome that ends in a point |

- **Every stone sits in a setting of its hall's metal.** The piece in your hand is held in gold,
  with pins from stone to stone, so you can see that it is one piece. Once it lies, its settings
  turn as dark as lead, and the pins are gone.
- **The ghost** is a set of empty settings that glow in the stone's colour. A full place is bright
  in the middle, and an empty one only at its rim.
- **The smoked glass** shows just enough of the view outside to be a window. Thin lines of lead mark
  its cells.
- **The coloured light** is worked out, not painted: every stone colours the sunlight of its own
  cell, and it falls where the sun would throw it, softer the further it has come.
- **A full row** burns white and lights up the whole hall.

## Can you tell them apart?

Measured in all six halls, at three heights of the window:

- Every stone is at least 3.1 times as bright as the brightest cell of the glass, and every ghost
  at least 3.6 times. Tests keep both from sinking.
- **For players who can't tell red from green,** colour alone is not enough: to them peridot and
  ruby, or amethyst and sapphire, can look almost the same. That is why each stone has its own cut.
  The round sapphire is easy to know at any size. The step cut and the cushion are the two that are
  most alike, but aquamarine and topaz are far apart in colour for everyone.
- Whether the cuts are enough in the middle of a fast game is for the Playtest and for you to say.

## Interface

The target frame shows a first HUD in the narrow windows on either side of the field:

- **on the left:** the piece you hold, score, level, lines and time;
- **on the right:** the next five pieces, as real stones.

This was a sketch. [Rebuild](#phase-2-rebuild) made a first working version of it, and the final
interface is [phase 4](#phase-4-interface).

## Found in today's game

Put right in the engine window by Rebuild:

- Every level and both modes have the same dark field. A picture of line 5 and one of line 145 can
  only be told apart by their numbers.
- All seven gems are cut the same way, and green and red are the two halves of a mirror-image
  pair. Whoever can't tell these colours apart has only the shape of the falling piece to go by, and
  once it has locked, nothing.

Put right in both windows by [Feel](#nothing-you-press-is-lost):

- While full rows burn, for a third of a second, whatever you pressed was lost: a turn, a hold, and
  also the direction you want the next piece to slide in. At high levels that is when you need it.

Put right in both windows by [Interface](#a-piece-in-your-hand):

- Mouse and touch could only play with the buttons at the edge of the screen. You couldn't drag a
  piece or drop it with a flick.

For the Playtest to measure:

- how far players of different strength get in Marathon, which hall they reach, and how long that
  takes;
- how points in Ultra and Marathon compare, and who gets which trophy;
- whether all kinds are still told apart at the highest speed, also without red and green.

## Assets

Everything is made in code:

- seven stones and their settings;
- six windows with their frames, and a clock of coloured glass above each;
- six halls with books, a globe, reading lamps, orange trees, a station clock, benches, crystals,
  storm lamps, a telescope, orreries, hourglasses and a camera;
- six views, painted by the graphics card for every pixel.

No asset needs a licence.

## Engine work

Done for this phase:

- **Cut stones** (`engine/gems.py`, `Material.cut`): the renderer follows light through a solid with
  up to 72 facets. `fire` spreads its colours apart, `glow` lets it shine by itself, and
  `brilliance` says how much it shows of what is around it.
- **Stained light** (`engine/stain.py`, `Renderer3D.stain`): a picture that the sun shines through.
  Its colours land on whatever the light reaches, and in the air between.

Done in Rebuild:

- the game's own state drives the scene in the engine window: pieces slide, turn and sink, rows let
  their light go, and the rest comes down;
- the way from one hall to the next never takes your eyes off a piece;
- the next hall is built while you still play in this one;
- the eclipse and the hourglasses run by Ultra's clock;
- the pointer and every finger are read on the buttons.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for the first
thirteen remakes. The most that any moment of the game takes in one frame at 16:9:

- 59 draws, or 70 while four rows burn, and 19 into the sun's shadow map;
- about 200,000 triangles, and most of them once more for what is mirrored in the floor;
- 7 lamps at once, none of them with shadows. Very wide screens see more of the hall, and light more;
- 6 to 7 milliseconds of our own work on the development machine, before the graphics card begins.

What costs most is not the number of things but the stones: light is followed through each of
their pixels, facet by facet. A window that is full to the top covers 15% of the screen with
them. No real GPU has run any of it yet, and this is the first number to look at.

## What the Rebuild phase had to deliver

- **Playable:** both modes end to end on the engine, with scores, trophies, saves and the daily run,
  by keyboard, gamepad, mouse and touch.
- **Matches the target:** the six halls look like their mood-board frames.
- **Same game:** rules, delays and points are unchanged, and the tests that play the game still
  pass.
- **Clear at a glance:** every kind, the ghost and the piece in your hand stand out in every hall,
  also in a stack that is nearly full.
- **No stalls:** the next hall is ready before its first line.
- **Fast enough:** 60 fps in the local tests.

## Phase 2: Rebuild

![Before the first piece; the Library; a piece in the middle of a turn; one that has just been dropped; four rows burning; noon taking over from dawn; the Bath, the Station, the Ice Hall, the Observatory and the Eclipse; the last seconds of Ultra; a nearly full window; one that goes dark; the buttons for a touch screen; the results, played in the engine window](media/blockfall-rebuild.jpg)

The game now runs on the engine in the engine window, from the first piece to the results:

- both modes: Marathon through its five halls, and Ultra in the light of the eclipse;
- every piece exactly where the rules have it, or on its way there;
- a hall that changes with every thirtieth line, while you play on;
- a first version of the HUD, and buttons for mouse and touch.

The classic window (`arcadium --classic`) keeps its old look. Both windows run the same game logic,
so scores, trophies, saves and the daily run are shared.

### What you see

| Moment | What you see |
|---|---|
| A new piece | It comes in front of the frame, and goes into the window once all of it is below the edge |
| Moving and turning | A piece slides from cell to cell, goes round, and sinks evenly from row to row |
| It is about to lock | Its gold goes dull. Once it is as dark as lead, it lies |
| A hard drop | A streak of light in the stone's colour, as wide as the piece |
| A full row | It burns white, lights up the hall, throws splinters of light into it and is used up |
| The rows above | They fall into the gap |
| The next pieces | They move up, and the first one grows |
| The thirtieth line | The light of the next hour breaks out of the burning row and runs over the window, and then over the walls and the floor |
| Ultra | The moon passes over the sun and the sand runs down. In the last ten seconds the clock turns red |
| The window is full | The stones go dark, row by row from below |

- **Reduced motion:** the camera, the water, the clouds and the lights in the sky stand still. Pieces
  are where they are, without sliding or turning, and one hall fades into the next.

### Clear at a glance

- **Nothing is ever told in front of the field.** What a clear is called and what it was worth stands
  under the window, where the stones throw their light. So does the name of a hall when you come into
  it. A test checks that, in nine shapes of window from 32:9 to an upright 9:16.
- **No hall changes over a piece.** The light needs a quarter of a second for the window. That is less
  than the rows take to burn, and there is no piece in your hand until then. The walls and the floor
  follow in the next second and a quarter, to the left and right of where you look.
- **What you hold and the next five** are real stones in the narrow windows. A held piece that you
  can't take back yet sits in dark metal.

### Mouse and touch

- **Seven buttons and a pause button** appear as soon as you use a mouse or a finger, and go when you
  touch a key again.
- **They keep off the window.** On most screens they stand to its left and right, one group for each
  thumb. On an upright screen they go below it.
- **You can also touch the piece you hold** to swap it.

### Loading

- **The first run** could begin 3 seconds after it was chosen, on the development machine. Until then
  you read the hall's name, and no time runs.
- **The next hall** was ready about 2 seconds after that, in the background, long before its thirtieth
  line. If a computer is slower than you are, you simply stay in the old hall until it is done.
- **Playing again begins at once.** The hall you are in, the next one and the first one stay ready.

### What changed in the game logic

No piece, turn, speed, delay or point changed. One thing is better in both windows:

- **Two thumbs can play at once.** The buttons used to know only one finger. While you held a
  direction, you could not turn.

### Tests

`tests/test_blockfall_3d.py` plays it:

- both windows play the same run with the same keys, step by step, to the last point, in both modes;
- both modes to their ends: the last line of Marathon, the last second of Ultra, and a full window;
- a piece is never seen inside another one or below the floor, at any speed, and a turn begins where
  the piece was, also at a wall;
- the change of an hour, also when the next hall is not ready yet;
- two thumbs at once, every button with a mouse, and where the buttons are in every shape of window.

`python tools/blockfall_shots.py` stages the sixteen moments in the picture above.

### Left for later

- **Feel:** keys that were pressed while rows burned were still lost, the halls had no sounds of their
  own, and a gamepad didn't shake with the stones. [Phase 3](#phase-3-feel) did all three.
- **Interface:** the final HUD, how a run opens and ends, and dragging and flicking a piece with a
  mouse or a finger. [Phase 4](#phase-4-interface) did that.
- **Playtest:** how far players of different strength get, which hall they reach, and whether all
  kinds are told apart at the highest speed.

## Phase 3: Feel

![Twelve moments: a dropped piece whose blow runs on through the stones, an amethyst turned into a gap, four rows at once, a frame that is hot from one full row after the other, light that goes up the frame with a new level, the sun coming back at the end of Ultra; a robin on the sill, an orange in the pool, a train across the harbour, a dog sled on the ice, a comet, a hawk](media/blockfall-feel.jpg)

### Sound

You set cut stones into lead, in a big house where every hall has its own hour. Both windows get the
new sound. Its recipes are in `games/blockfall/sound.py`, tuned to G minor, the key of the game's
music. Most of them are played as recordings, put together by `tools/audio` from the recordings the
other games already use.

- **Six halls, six airs.** Whatever you hear now and then, you can also see:

  | Hall | All the time | Now and then |
  |---|---|---|
  | The Library | A quiet room at dawn, birds far below | A robin on the sill, the globe, a loose page |
  | The Bath | Water, a breeze from the sea | An orange that falls into the pool, a gull, the boat |
  | The Station | A high roof, a great clock, steam | A train on the far shore, a pigeon, steam |
  | The Ice Hall | Wind over the ice | A dog sled, an icicle that breaks, the ice groans |
  | The Observatory | Clockwork, and a chord that nobody plays | The small worlds are wound up, a comet, the telescope turns |
  | The Eclipse | A warm wind, crickets that take it for evening | The camera takes a picture, a hawk, sand on the move |

- **Every kind of stone has a note.** You hear it as the piece locks, so you know by ear what you have
  just set.
- **The further a piece is dropped,** the harder it lands. From nine rows up you hear it in the frame
  as well.
- **One, two, three and four rows** sound different, and one full row after the other climbs a scale.
- **A turn that isn't possible** says so.
- **A window that is nearly full** groans, and nobody comes by any more.
- **Ultra's last ten seconds** are counted, a little higher every time.
- **More of the band plays** the faster it gets and the fuller the window is.

### The weight of stones

`games/blockfall/effects3d.py` and `view3d.py`. The rules still decide where everything is. What is
added is only for the eye:

- **A blow runs on.** When a piece is dropped, the stones around it light up one after the other, as
  far as the blow reaches, and give by up to 3 cm, an eighth of a stone. It is over in half a second.
- **The hall feels it, the window doesn't.** The camera is pushed down for a moment, so the view
  outside jumps by a few pixels. The field never moves in the picture. A test checks that.
- **The settings close** with a last flash in the stone's colour.
- **One row burns less than four.** Splinters and light grow with the number, and four rows light up
  the whole hall. The light of three or four also runs outwards through the dust.
- **One full row after the other** makes the frame hot. It cools down as soon as a piece fills none.
- **A new level** sends light up both sides of the frame.
- **A piece that can't turn** shudders in the direction you wanted.
- **A window that is nearly full** takes a third of the lamps' light away.
- **Two minutes are over:** the sun comes back, and light goes up through every stone.

### The halls are alive

`games/blockfall/life3d.py`. Lamps on ropes swing when something heavy lands, the station's clock
keeps time, the small worlds turn, and the pool drifts. There is dust in the light of the Library,
and snow falls in the Ice Hall.

Whoever comes by is seen on the side you hear them from, and at that moment: the orange lands twice
before the splash, and the robin sits down before it sings. Pages and oranges stay where they fell.
When there are three, the oldest is tidied up.

**None of it is ever in front of the window.** It keeps to the outermost openings and to the floor. A
test compares the field with and without everybody who can come by, in all six halls.

### Nothing you press is lost

While full rows burn, there is no piece in your hand for a third of a second. What you press then is
now kept for the next piece, in both windows: directions, turns and the hold, in the order you
pressed them. If you hold a direction, the next piece slides at once.

A drop is not kept. It would be over before you had seen the piece.

### Reduced motion

The blow doesn't run, the camera stays still, nothing goes up the frame, nobody comes by and the dust
hangs where it is. All the sounds stay, and rows still throw their splinters.

### Gamepad rumble

- **Small:** a piece that locks, a turn that isn't possible, a turn that slips into a gap.
- **Middle:** a drop, harder from higher up, one to three rows, a new level, and each of Ultra's last
  five seconds.
- **Big:** four rows, another hour, an empty window, and the end of a run.

A small one never cuts a bigger one short.

### Fairness

No piece, turn, speed, delay or point changed. The same made-up hands, which press nothing while rows
burn, played two runs in each mode on the version approved last time and on this one: 21,600 steps
and 410 rows. Both gave the same window, piece and score at every step. What sounds and comes by
draws from a chance of its own.

The keys that are now kept do make the game a little kinder at high speed. How much is for the
Playtest to measure.

### Performance

- **CPU work:** a frame takes 4.1 to 5.4 ms of our own work on the development machine, up to 0.6 ms
  more than before.
- **Drawing:** at most 73 draws while rows burn, or 70 with everybody who can come by in the hall at
  once. In play it is one at a time.
- **Memory on disk:** the 67 new recordings take 2.5 MB.
- **Single long frames:** while the next hall is built in the background, one frame now and then takes
  20 to 70 ms on the development machine. The version before did that as well. It is on the list for
  the Playtest phase.

### Not verified here

- **Sound:** the development machine has no audio device. The sounds are tested for seams, level and
  clean ends, but nobody has listened to them yet.
- **Rumble:** not tried on a real gamepad.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/blockfall_shots.py --feel` stages the moments
above and saves the sheet at the top of this section. The tests are in
`tests/test_blockfall_feel.py`.

### Left for later

- **Interface:** the final HUD, how a run opens and ends, and dragging and flicking a piece with a
  mouse or a finger. [Phase 4](#phase-4-interface) did that.
- **Playtest:** how far players of different strength get, which hall they reach, whether all kinds
  are told apart at the highest speed, and the single long frames.

## Phase 4: Interface

![Twelve moments: before the first run, before a later one, and before Ultra on a touch screen; a hint; four rows at once and what they were worth; more points than ever; the plates for a combo and for back-to-back; a piece led by a finger, with the buttons gone quiet; the last ten lines; and three runs that are over: the window full at dusk, the whole day, and Ultra](media/blockfall-interface.jpg)

### A piece in your hand

Mouse and touch had only the buttons. Now you can also take hold of the piece itself, in both
windows. It doesn't matter where on the screen you touch, so your finger never covers the piece.

| What you do | What the piece does |
|---|---|
| Drag to the side | It goes with your finger, column by column |
| Pull down slowly | It comes down with it, row by row |
| Tap | It turns: to the right on the right half of the screen, to the left on the left half |
| Flick down | It drops |
| Flick up | It is put aside, or swapped for the one that is there |
| Mouse wheel, right click | They turn it either way, and hold it |

- **It doesn't do what you didn't mean.** A flick down is never quite straight, but it doesn't push the
  piece into the next column on its way. A finger that trembles moves nothing. A press that lasts
  longer than a tap, and goes nowhere, does nothing.
- **A pull is for the piece it began with.** When that one locks while you still pull, the next one
  isn't dragged down with it. A drag to the side goes on.
- **One finger leads and another can tap,** so you can turn a piece on its way.
- **The buttons stay,** for whoever likes them better. They go quiet while you lead a piece, and come
  back as soon as you touch one.
- **It is the same at every frame rate,** from 24 to 240 a second. Tests measure that.

What the hand wants is worked out in `games/blockfall/hands.py`, which knows neither the rules nor
the screen.

### While you play

- **On the left:** the piece you hold, your score, level, lines and time. Ultra has the time first,
  because nothing there matters more.
- **What a row was worth** appears under the score for a moment. Otherwise your best stands there, until
  you pass it.
- **The level** has a small pane for every line. When all ten are lit, the next level begins.
- **The lines** have a small strip in five colours, one for each hour of the day. It shows how much of
  the day is already lit.
- **Two plates** stand at the foot of the narrow windows only while they are true: how long your
  combo is, and that the next four rows count half as much again.
- **What is told under the window** is as large as it is worth: a single is small, four rows are big.
- **More points than ever** are announced once, with three notes, at the moment you pass your best.
- **The last ten lines** of a Marathon are announced too.

Nothing is ever told in front of the field. That was so before, and it still is.

### Before the first piece

The panel stands in the window itself, because the window is still empty. You can see the first
piece above it, and its shadow below.

- **In your first three runs** it shows the three things one has to know as small moving drawings: a row
  that is full lets go, four at once are worth eight times one, and a piece can be kept aside.
- **Later** it shows what there is to beat: your best score, the most lines and in which hour that was,
  and your shortest whole day.
- **Below that** is what does what, for the keyboard, the gamepad, the mouse or your fingers, whichever
  you used last.

### Hints

There are six. Each comes only when it would help just now: how to lead a piece, dropping, keeping one
aside, leaving a column open for the long piece, turning the other way, and turning an amethyst into a
gap.

- Nobody gets one in the first 18 seconds, and there are at least 24 seconds between two.
- No hint comes while the stack is higher than twelve rows.
- It goes as soon as you have done what it says.
- Each one comes in two runs at most, and never again after that.

### When it is over

The light goes out, or the sun comes back, as before. Then a panel shows how it went:

- **What the run was:** "Full at dusk", "Further than ever", "Your best run yet", "From dawn to the
  stars". There are fifteen of these.
- **One thing worth knowing,** out of what really happened: a column that stood six rows over the
  others, gaps that lay buried, how few lines were missing to the next hour, something you have never
  tried. It is never one of the last two you were told.
- **Your lines, how often you filled four at once, and your pieces a minute,** with what was new about
  them.
- **Row by row:** every row of the run is a pane in the light of its hour, as high as many went at once.
  A small amethyst marks a T-spin. In Ultra the run is in four half minutes.
- **The window as you left it,** in small.

A press goes on to the results, but only after a moment, so that the last key of the run doesn't skip
it. R begins the next run at once. If you do nothing, it goes on by itself after 12 seconds. The
classic window shows the same words with its results.

### Records

New in the save file, for each mode: how many runs you began, and the most lines. For a whole Marathon
there is the shortest time as well. A run that you break off counts as begun, but it can't be the
shortest day. What older saves hold stays as it is, and a save file with nonsense in it does no harm.

### The launcher

The launcher's picture of the game is now a view of the game itself: dusk at the Station, at the moment
when four rows catch light. `python tools/blockfall_shots.py --cover` renders it again.

### Reduced motion

Nothing swells, slides or counts up. The drawings in the first panel show their last picture, and the
panel at the end is there all at once.

### Fairness

No piece, turn, speed, delay or point changed. The same made-up hands on the keyboard, on the version
approved last time and on this one, gave the same window, piece and score at each of 12,000 steps.

The new way to play uses the same moves as the keys. A pulled piece gets one point a row, and a dropped
one gets two. How it compares with the keyboard is for the Playtest to measure.

### Performance

A frame takes 4.5 to 5.8 ms of our own work on the development machine, up to 0.4 ms more than before.
The two panels cost about as much as playing does.

### Not verified here

- **Fingers:** dragging and flicking were tested with made-up fingers only. How long a tap may be, how
  far a finger goes for a column, and how fast a flick has to be are all at the top of `hands.py`, and
  easy to change.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/blockfall_shots.py --interface` stages the moments
above and saves the sheet at the top of this section. The tests are in
`tests/test_blockfall_interface.py`: every text in eleven shapes of window, on nothing else and never in
front of the field.

### Still to come

- **Playtest:** how far players of different strength get and which hall they reach, how points in Ultra
  and Marathon compare, whether all kinds are told apart at the highest speed, how much the kept keys
  help, how fingers compare with keys, and the single long frames.

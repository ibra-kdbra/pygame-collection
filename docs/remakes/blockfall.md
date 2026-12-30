# Blockfall remake

**Phase 1, Direction, is ready for review.** This is the fourteenth remake on the Arcadium engine.
Before it came [Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md),
[Dune Runner](dune-runner.md), [Spectre Hunter](spectre-hunter.md),
[Word Rescue](word-rescue.md), [Lantern Maze](lantern-maze.md),
[Marble Garden](marble-garden.md), [Skyline Stack](skyline-stack.md),
[Tumble Block](tumble-block.md), [Neon Arena](neon-arena.md),
[Ember Depths](ember-depths.md), [Astro Drift](astro-drift.md) and
[Paddle Duel](paddle-duel.md). See [ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: a long piece on its way to four rows at once in the Library, rendered by the engine](media/blockfall-target.jpg)

The target frame is rendered by the engine from code. The real game runs in it, with its own
rules, and `python tools/demos/blockfall_target.py` lets you play it:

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
- **Controls:** keyboard, gamepad, and the buttons for mouse and touch.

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
- **Ultra's two minutes are those of the eclipse.** In Rebuild its shadow comes and goes with the
  clock, and so does the sand in the hourglasses: you can see how much time is left.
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

This is a sketch. The final interface is phase 4.

## Found in today's game

To be put right in the engine window by Rebuild:

- Every level and both modes have the same dark field. A picture of line 5 and one of line 145 can
  only be told apart by their numbers.
- All seven gems are cut the same way, and green and red are the two halves of a mirror-image
  pair. Whoever can't tell these colours apart has only the shape of the falling piece to go by, and
  once it has locked, nothing.

For the Feel phase:

- While full rows burn, for a third of a second, whatever you press is lost: a turn, a hold, and
  also the direction you want the next piece to slide in. At high levels that is when you need it.

For the Interface phase:

- Mouse and touch can only play with the buttons at the edge of the screen. You can't drag a piece
  or drop it with a flick.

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

Needed in Rebuild:

- the game's own state driving the scene in the engine window: pieces that slide and turn, rows
  that let their light go, and the rest coming down;
- a way from one hall to the next that does not take your eyes off the piece in your hand;
- the next hall built while you still play in this one;
- the eclipse and the hourglasses running by Ultra's clock;
- the pointer and the finger read on the window, for the buttons at first.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for the first
thirteen remakes. The most that any of the nine scenes of the target took in one frame at 16:9:

- 55 draws, and 19 into the sun's shadow map;
- about 200,000 triangles, and most of them once more for what is mirrored in the floor;
- 7 lamps at once, none of them with shadows. Very wide screens see more of the hall, and light more.

What costs most is not the number of things but the stones: light is followed through each of
their pixels, facet by facet. A window that is full to the top covers 15% of the screen with
them. No real GPU has run any of it yet, and this is the first number to look at.

## What the Rebuild phase must deliver

- **Playable:** both modes end to end on the engine, with scores, trophies, saves and the daily run,
  by keyboard, gamepad, mouse and touch.
- **Matches the target:** the six halls look like their mood-board frames.
- **Same game:** rules, delays and points are unchanged, and the tests that play the game still
  pass.
- **Clear at a glance:** every kind, the ghost and the piece in your hand stand out in every hall,
  also in a stack that is nearly full.
- **No stalls:** the next hall is ready before its first line.
- **Fast enough:** 60 fps in the local tests.

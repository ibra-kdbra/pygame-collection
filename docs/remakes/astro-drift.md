# Astro Drift remake

**Phase 1 (Direction) is ready for review.** This is the twelfth remake on the Arcadium engine.
Before it came [Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md),
[Dune Runner](dune-runner.md), [Spectre Hunter](spectre-hunter.md),
[Word Rescue](word-rescue.md), [Lantern Maze](lantern-maze.md),
[Marble Garden](marble-garden.md), [Skyline Stack](skyline-stack.md),
[Tumble Block](tumble-block.md), [Neon Arena](neon-arena.md) and
[Ember Depths](ember-depths.md). See [ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: wave 2 over The Rings, rendered by the engine](media/astro-drift-target.jpg)

The target frame is rendered by the engine from code. The real game runs in it, with its own
rules, and `python tools/demos/astro_drift_target.py` lets you play it:

- A and D turn, W thrusts, S brakes, Space fires and X jumps. Or use the mouse: the ship turns
  to the pointer, the left button thrusts and fires, the right one only fires.
- 1 to 5 show another of the five places, and N goes on to the next wave.
- H lets the ship fly itself, and takes it back.
- R starts the scene again, and F1 hides the HUD.
- `--look thaw`, `forge`, `reef`, `home`, `dawn`, `edge` or `crowd` opens on another scene.
- `--look cast` lines up everything that flies.

The mood board below collects the five places and their palettes, the line-up, the materials
and today's version for comparison (`tools/demos/astro_drift_moodboard.py` builds it).

![Mood board](media/astro-drift-moodboard.jpg)

## The pitch

The cover of a science fiction paperback from the seventies. You fly a small orange tug that
breaks rocks for what is inside them. The rocks are real: pitted and dull, with one side in
the sun and the other in the dark. Hit one, and it splits open on amber, turquoise or fire. Far
below, a world turns that you will never land on, and after three waves there is another one.

Today's Astro Drift is thin outlines on black, drawn at 1280 x 720. It plays well and its rules
stay as they are. The remake gives it weight, light and somewhere to be.

## Pillars

| Pillar | What it means in the game |
|---|---|
| One sun, hard light | Rocks, ships and worlds are lit by the same sun, so everything has a bright side and a dark one. That is what makes a rock round. |
| The sky has no edge | What leaves on one side comes in on the other. You see it coming before it does, and lamps along the edge light up beside it. |
| Every rock has a heart | Large rocks are nearly all crust, medium ones are broken open, small ones are crystal through and through. The smaller it is, the brighter. |
| Same rules, same scores | Sizes, speeds, waves, points and trophies are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Rules:** the three sizes of rock and how they split, both saucers, hyperspace and its risk,
  extra ships, the bonus for a wave without losing one, and Zen's multiplier.
- **Modes:** Classic, Zen and the daily challenge.
- **Sizes:** what looks as big as today also hits as it does today. Tests compare the ship, the
  saucers and all 16 rocks with the rules.
- **Progress:** saves, high scores and the four trophies.
- **Controls:** keyboard, mouse, gamepad and touch.

Nothing in the rules (`game.py`) changed for this phase. The target scene plays by them.

## Scale and camera

- **Scale:** 40 of the game's pixels are one metre, so the field is 32 m wide and 18 m deep. The
  tug is just under a metre long.
- **Camera:** it looks down from 66 m, tilted by 20 degrees, through a long lens. That is enough
  to see that rocks are round, and little enough to play by: the far edge is only 9% shorter
  than the near one.
- **The whole field is always in the picture,** on every shape of screen from 32:9 to an upright
  9:16. It never scrolls.
- **A strip of sky lies all round it.** On a 16:9 screen a rock shows up there about 60 pixels
  before it touches the edge. Whatever is too far out to reach you is darker, so nobody steers
  round something that is not there.
- **Wide and tall screens** are filled with the same endless sky instead of bars.
- **Aiming is exact.** The pointer hits the place it points at, to a twentieth of a pixel, even
  while the camera shakes.
- **The worlds** hang 600 m below the field, so a shake of the camera hardly moves them.

## The five places

Today every wave looks alike. Now there are four places in Classic, three waves in each, and
after the twelfth wave the first one comes round again. Zen has a place of its own.

| Place | Waves | Rocks | Below |
|---|---|---|---|
| The Rings | 1 to 3 | Sandstone with amber | A giant in belts of cloud, and its rings, which throw a shadow on it |
| The Thaw | 4 to 6 | Ice with turquoise | A frozen sea, cracked from side to side |
| The Forge | 7 to 9 | Basalt with fire | A black moon that is coming apart |
| The Reef | 10 to 12 | Dark stone with violet crystals | An emerald storm |
| Home | Zen | Iron with sapphire | Seas, land, weather and the lights of towns |

**Zen is one sunrise.** Its three minutes begin with the sun low and red over the planet's edge
and end with it high and white. You can tell the time by the light.

## What things are made of

- **Rocks** start as a ball of even triangles. Planes cut their sides, craters dent them, and
  noise roughens them. There are 16 of them, and each keeps its shape and its way of tumbling
  for as long as it lives.
- **Hearts** are clusters of crystals grown on the broken faces: dark at the root, bright at the
  tip. They glow a little, so a rock is never lost in the dark.
- **The tug** is cream and orange with a line of chequers across its tail, like a racing car.
  It has a blue canopy and one hot engine.
- **The saucers** are different at a glance. The large one is riveted brass with a green dome,
  and the small one is black and chrome with a red eye.
- **Your shots** are long and pale blue, theirs are round and red.
- **The worlds** are painted with numbers on the ball itself, so they have no seam and no
  pinched poles. They turn slowly.
- **Nothing outshines the rocks.** Worlds throw back only part of the sun's light. Tests put
  every rock, ship and saucer all over the field in every place, at the beginning, middle and
  end of Zen's sunrise as well, and measure that it stands out.

## Interface

The target frame shows a first HUD in the launcher's style, without the tiles of today:

- **top left:** the score, and your ships, or Zen's multiplier;
- **top right:** the place, the wave, and three dots for how long you stay there, or Zen's time;
- **on the field:** points beside what you hit, one above the other where two would cover each
  other;
- **along the edge:** the lamps that light up beside whatever is about to come through.

This is a sketch. The final interface comes in phase 4.

## Found in today's game

To be put right as the remake goes on:

- The tiles of the HUD lie over the field, and rocks pass under them unseen.
- What comes round the edge is only seen once it touches the edge.
- When a wave begins, some rocks are suddenly there, just inside the edge: they are put 40
  pixels outside it and come round at once. In Rebuild, they can rise into the field instead.
- Hyperspace fails one time in eight at first and nearly one in three later on, and nothing on
  the screen tells you.
- From wave 7 on there are always ten large rocks, and from wave 10 on always three medium ones
  with them. After that only speeds and saucers change. The playtest phase will look at whether
  that is enough.

## Assets

Everything is made in code:

- 16 rocks and five kinds of crust, with hearts in five colours;
- the tug and its paint, both saucers, shots and flames;
- five worlds, a ring, gas clouds and stars.

No asset needs a licence.

## Engine work

Done for this phase:

- **Balls of even triangles** (`mesh.icosphere`): what to start from for boulders, bubbles and
  anything else that is pushed into shape.
- **Noise in space** (`procedural.noise3`): for anything round, whose skin should have no seams.

Needed in Rebuild:

- the game's own state driving the scene in the engine window: splitting, dying, hyperspace,
  saucers coming and going, and the journey to the next place;
- the next world painted on a background thread while the last wave is still being played.
  Painting one takes 2.5 to 6 seconds here, and nothing in it needs the graphics card;
- Zen's sun moving all the time. In the target it stands still while you play;
- a way for saucers to arrive. The rules put them just outside the field, which today's window
  does not show and the new picture does;
- lamps for hits and shots that work across the edge as well.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for the first
eleven remakes. Seven scenes, each played by the target's autopilot for 40 to 45 seconds, took
at most:

- 52 draws, and 38 into the sun's shadow map;
- about 225,000 triangles;
- 10 lamps at once.

No real GPU has run any of it yet.

## What the Rebuild phase must deliver

- **Playable:** Classic, Zen and the daily challenge end to end on the engine, with scores,
  trophies and saves, by keyboard, mouse, gamepad and touch.
- **Matches the target:** the five places look like their mood-board frames.
- **Same game:** rules, sizes and waves are unchanged, and the tests that play the game still
  pass.
- **Clear at a glance:** rocks, saucers and shots can be told apart in every place, with 30
  rocks on the field.
- **No stalls:** a new place never freezes the game.
- **Fast enough:** 60 fps in the local tests.

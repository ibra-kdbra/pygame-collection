# Lantern Maze remake

**Phase 2 (Rebuild) is ready for review** (see [below](#phase-2-rebuild)). Phase 1
(Direction) is approved. This is the sixth remake on the Arcadium engine, after [Neon Highway](neon-highway.md),
[Hyperdrive](hyperdrive.md), [Dune Runner](dune-runner.md),
[Spectre Hunter](spectre-hunter.md) and [Word Rescue](word-rescue.md). See
[ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: the Crypt, rendered by the engine](media/lantern-maze-target.jpg)

The target frame is rendered by the engine from code. It is one of the game's own
floors, and `python tools/demos/lantern_maze_target.py` lets you walk through it:

- W, A, S, D walk; the arrow keys turn, and so does dragging the mouse.
- Page Up and Page Down pour oil into the lantern and out of it.
- 1 to 5 change the place, N opens another floor of it, and Tab hides the HUD.
- `--look cellars`, `roots`, `cisterns` or `deep` opens at another place.
- `--look cast` lines up the lantern at four levels of oil, the two crystals and
  the portal.

The mood board below collects the five places and their palettes, the lantern, the
crystals, the portal, the materials and today's version for comparison
(`tools/demos/lantern_maze_moodboard.py` builds it).

![Mood board](media/lantern-maze-moodboard.jpg)

## The pitch

You are under the ground with a brass lantern and not enough oil. Its light slides
along vaults and pillars and turns every arch into a moving shadow. Somewhere in the
dark a crystal glows, and round some corner a blue light falls across the floor: the
way down.

Today's Lantern Maze paints its walls in strips, on a flat grid at 1280 x 720, and
its lantern is a small drawing in the corner. The remake keeps every maze and every
number, and makes the lantern real: one flame, held in your hand, lights the whole
picture.

## Pillars

| Pillar | What it means in the game |
|---|---|
| Your lantern lights it all | One flame gives nearly all the light there is, and everything it meets throws a shadow. When the oil runs low, the world itself gets smaller. |
| Oil you can see burning | The oil stands in the lantern's glass and the flame shrinks with it, so a glance at your hand says how long you have. |
| Every light has a meaning | Warm is you, cyan is a little oil, amber is a lot, blue is the way out. Nothing else in the maze glows. |
| Same maze, real stone | The mazes, the rules, the oil and the scoring are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Mazes:** the same generator, with its loops from floor 7, pillared halls from
  floor 9 and dark floors every fourth one after 12.
- **Oil:** how fast it burns, how far it shines, and what crystals and portals give
  back.
- **Scoring:** crystals, chains and floors count as they do now.
- **Modes:** Explorer, Hardcore and the daily challenge.
- **Progress:** scores, the five trophies and saves.
- **Controls:** keyboard, mouse, gamepad and touch.

## Scale and camera

- **Scale:** one cell of the maze is 3 metres square, which is what the game's
  distance counter already says. Halls are 3 m wide, and the walls between them just
  as thick.
- **Camera:** at eye height, 1.62 m, with a 62 degree view from top to bottom.
- **The lantern** is held out low on the right, so shadows fall away from you to the
  left. Near a wall the hand draws in. A test stands an explorer in 1,250 random
  spots, facing every way: the lantern never touches a wall and never leaves the
  picture.
- **Post:** filmic tone mapping, a soft bloom on the flame, the crystals and the
  portal, and a vignette. No fog: the dark comes from the lantern's own reach.

## The five places

The first four take turns, one floor each. The dark floors, 16, 20 and so on, go down
to the fifth.

| Floors | Place | Ceiling | What was left there |
|---|---|---|---|
| 1, 5, 9 ... | The Crypt | Ribbed vaults on round columns | Urns and burnt-out candles, some in niches; rubble; cobwebs |
| 2, 6, 10 ... | The Cellars | Oak beams on oak posts | Barrels, crates, sacks, coils of rope |
| 3, 7, 11 ... | The Roots | Vaults with roots hanging through | Roots down the walls, ferns, toadstools, earth over the flagstones |
| 4, 8, 12 ... | The Cisterns | Plain vaults on heavy piers | Chains and drain pipes, over still water with stepping stones |
| 16, 20 ... | The Deep | Hanging basalt | Broken columns and dripstone |

- **Everything is built.** Walls are laid stone by stone and brick by brick, with
  joints, worn edges and stones that stand a little proud. Moss grows over them in
  real thickness.
- **Three kinds of wall stay landmarks.** Today's maze has zones of stone, brick and
  mossy stone. Each place has its own version of the three, so "left at the bricks"
  still works.
- **Nothing is in the way.** What stands in the halls stands against a wall and
  reaches out less than you keep from it, so you never walk through a barrel. A test
  measures every piece.
- **A floor always looks the same.** Which stones and which barrels go where comes
  from the maze itself, and never from the game's own chance.

## The lantern, the crystals and the portal

- **The lantern** is brass, with a glass chimney, a wire guard and a round glass
  font of oil. It swings from its handle as you walk, in a leather glove and an
  olive sleeve.
  - The oil's level, the flame's size and the light's reach all follow the game's
    own number.
- **A small crystal** is a single cyan point; **a large one** is a cluster of five
  amber points. They differ in shape as well as colour, and each lights the few
  metres round it.
- **The portal** is an armillary: three bronze rings with glowing runes, turning
  round a ball of blue light on a round stone step.
  - **Its light really travels.** It falls through arches and round corners with the
    rings' shadows turning in it, so you often see its glow on a wall before you see
    the portal.
  - **Hardcore** takes the portal's glow away today. There the light will stay
    inside the portal's own cell.
- **Water** in the Cisterns mirrors the portal, the crystals and the arches.
- **Dust in the air** gives every light a faint halo, and shadows run through it.

## Interface

The target frame shows a first HUD in the launcher's style:

- **left:** oil, as a percentage, a bar and the seconds of light it still gives, and
  the crystals found;
- **middle:** the score;
- **right:** the floor and its place, and the map.

The map is new: parchment, with the walls you have seen drawn in ink by hand. This is
a sketch for the Interface phase, which designs the HUD, the start and end panels and
the launcher cover.

## Assets

Everything is made in code:

- the building kit: four walls, three kinds of growth over them, four ceilings, six
  floors, four uprights, arches and beams, most in several versions;
- eighteen kinds of things left behind;
- the lantern, the hand and sleeve, the crystals and the portal;
- the pictures on them: stone, brick, moss, oak, earth, basalt, wool, ripples and
  parchment.

No asset needs a licence.

## Engine work

- **Done for this phase:**
  - lamps that cast shadows all round them (`PointLight.shadows`), up to four at
    once. A shadow is sharp where a thing touches what it shades and softer further
    away;
  - lamps that don't burn out what is right beside them (`PointLight.soft`);
  - light hanging in dusty air (`Renderer3D.dust`, `PointLight.haze`), with shadows
    in it;
  - plain stand-ins that cast the shadows of detailed pieces
    (`Material.shadow_only`);
  - mirrors that show a lamp's own body, with no highlight burnt over it
    (`PointLight.seen`).
- **Fixed on the way, for every 3D game:** the renderer read its depth picture in a
  mode OpenGL leaves undefined, so the soft shading in corners was worked out from
  wrong depths. It is now right. The five finished games look the same but cleaner:
  the clearest change is Word Rescue's typewriter, which loses a faint mottling.
- **Needed in Rebuild:**
  - the game's state driving the scene: oil, crystals, portals, the last flicker and
    the next floor;
  - pieces and floors made ahead of time on a background thread. A first floor takes
    up to about a second here, which would be a visible pause;
  - what the classic view tells you: the portal's wash at the edge of the screen in
    Explorer, and the spark of each crystal picked up.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for
the first five remakes. Only what can be seen from your cell is drawn.

Over 117 random views on thirteen floors, the heaviest took:

- 80 draws and about 430,000 triangles for the picture;
- 124 draws into the shadow maps of the lantern and the portal.

The Cisterns draw part of the scene a second time, for the water. No real GPU has run
any of it yet.

## What the Rebuild phase must deliver

- **Playable:** both modes end to end on the engine, with daily challenges, trophies
  and saves.
- **Matches the target:** the five places look like their mood-board frames.
- **Same balance:** the rules and numbers are unchanged. The tests that play the game
  still pass, and the light reaches as far as it does today.
- **Never lost for a silly reason:** walls, crystals and the portal can be told apart
  down to the last drops of oil, on every floor.
- **No stalls:** going down a floor never pauses the game.
- **Fast enough:** 60 fps in the local tests.

## Phase 2: Rebuild

![The five places by lantern light, a crystal's light on its way into the lantern, the portal, the way through it, Hardcore and the lantern going out, played in the engine window](media/lantern-maze-rebuild.jpg)

The game now runs on the engine in the engine window, from the first step to the
results:

- the five places from the Direction phase, built from the game's own mazes;
- the lantern, whose oil, flame and reach follow the game's own number;
- the crystals and the portal;
- a first version of the HUD, with the inked map.

The classic window (`arcadium --classic`) keeps its painted walls. Both windows run
the same game logic, so scores, trophies, saves and daily challenges are shared.

### What you see

| Moment | What you see |
|---|---|
| A crystal | It bursts into sparks and its light flies into the lantern, which flares up. Points and oil are shown in the crystal's colour |
| The portal near | Its light on the walls before you see it. In Explorer, also a blue glow at the edge of the picture on its side |
| Stepping in | The rings turn square to you and open, and you fall through into blue light |
| The next floor | The light clears on a new place, with its name |
| Oil low | The percentage turns red, the flame sinks and the walls close in |
| The oil gone | The flame gutters and it is dark |

- **Hardcore** has no map and no glow at the edge, and the portal's light stays in its
  own cell.
- **Reduced motion:** no sway, no dive through the rings, and no flying light.

### Never lost for a silly reason

Tests stand an explorer in front of a wall, a crystal and the portal with 1% of the
oil left, in Hardcore, on floors 1, 2, 3, 4 and 16, one of each place. The wall can
be made out, the crystal shines well above the stone round it, and the portal is
clearly blue.

The light still reaches as far as the rules say, which is what the classic window draws
too. A test checks it from a full lantern to the last drops.

### Loading

- **The first floor** is made on a background thread behind a short "Lighting the
  lantern" picture. That took 1.3 seconds on the development machine. No oil burns
  until it is there.
- **The next floor** is built while you walk this one. If it were ever late, you would
  stay in the portal's light a moment longer. Over 17 changes of floor played in real
  time, six of them without any wait on the floor before, that never happened.

### What changed in the game logic

No rule or number changed. One fault was mended in both windows:

- **Daily challenges now give everyone the same mazes.** Dust and sparks drew on the
  same chance as the next maze, so two players could get different floors from the
  second one on. Each floor now comes from its own number.

In `game.py`, these depend on the window:

- **Pointer:** the engine window uses its own HUD's buttons, and turning bands that
  follow the shape of the window.
- **Waiting:** nothing moves while the first floor is being built.

New tests, in `tests/test_lantern_maze_3d.py`:

- the same walk in both windows, in both modes, ending in the same place with the same
  oil and score;
- loading, floors ready ahead, and a floor that is late;
- the light's reach, and where the portal's light goes in each mode;
- telling walls, crystals and the portal apart at the last of the oil;
- the map, which shows what has been seen and no more;
- the edges, the middle and the buttons for mouse and touch;
- effects that never touch the game's chance, reduced motion, and a second game after
  the first.

### Engine work

- **`Canvas.record` and `Canvas.replay`** keep drawn strokes and draw them again for
  almost nothing. The map's ink is kept this way, and only new walls are inked.
- **Cleaner edges in every 3D game.** A piece seen almost edge-on could be shaded from
  outside itself, which showed as thin bright lines along brick and stone. It no longer
  can.
- **`look_at`** is about eight times faster, which every lamp with shadows uses six
  times a frame.

### Performance

- **CPU work:** half of all frames took under 8.5 ms on the development machine, and
  95% about 10 ms or less, on the busiest floors tried. That includes about 2 ms that
  belongs to its software renderer.
- **Changing floors:** the frame that swaps them took 26 to 73 ms, while the portal's
  light covers the whole picture. No other frame took longer than 32 ms.
- **Not yet measured on real hardware.** The development machine has no GPU, so the
  60 fps target still has to be checked on a real one; LOCAL_TESTING.md has the steps.

### Left for later phases

- **Feel:** sound for each place, footsteps on stone, wood and water, how the lantern
  swings, and rumble.
- **Interface:** the HUD's final design and motion, the start and end panels, and the
  launcher cover.
- **Playtest:** how long the oil lasts against how long the mazes are, floor by floor.

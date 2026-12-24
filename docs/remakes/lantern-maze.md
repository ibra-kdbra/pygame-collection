# Lantern Maze remake

**Phase 4 (Interface) is ready for review** (see [below](#phase-4-interface)). Phases 1
(Direction), 2 ([Rebuild](#phase-2-rebuild)) and 3 ([Feel](#phase-3-feel)) are
approved. This is the sixth remake on the Arcadium engine, after [Neon Highway](neon-highway.md),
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

## Phase 3: Feel

![Twelve moments: the lantern flung out by a quick turn, a crystal awake, one caught, a moth at the lamp, a mouse by the wall, leaves falling, rings on the water, bats, dust from the vault, the way into the portal, smoke from a lamp short of oil, and the lamp shaken. The moth, the mouse, the leaves and the dust are seen from closer](media/lantern-maze-feel.jpg)

### Sound

Both windows get the new sound, made in code (`games/lantern_maze/sound.py`) and tuned
to the key of the game's music.

- **Five places, five airs.** Each fades into the next as the floors change:

  | Place | All the time | Now and then, far off | Underfoot |
  |---|---|---|---|
  | The Crypt | A draught that nearly whistles | A sigh, a slab shifting, a bell | Stone |
  | The Cellars | Timbers settling, a slow drip | A beam, a cask | Brick |
  | The Roots | Leaves, a trickle, crickets | An owl, frogs, a rustle | Earth |
  | The Cisterns | Water lapping, drops that ring | A gurgle, a chain | Water, and wet stone on the dry slabs |
  | The Deep | The mountain breathing | A groan in the rock, pebbles | Rock |

- **Footsteps** land with each stride, left and right, and louder the faster you go. The
  Rebuild notes promised wood as well, but none of the five places has a wooden floor.
- **The lantern:** it is lit as the first floor opens, burns beside you, and its handle
  creaks when it swings hard. Below 22% of the oil the flame sputters, and at 18% it
  chokes once as a warning.
- **The portal** calls a note higher the nearer you get. Within seven cells you also hear
  the chord it hums, from its own side. The top of that chord sounds only when the portal
  is ahead of you, so you can find it by turning round.
- **Crystals** ring a note higher for each one in a chain, up to an octave, and the oil
  is heard running into the lantern a moment later.
- **Where things are:** a mouse, bats, falling dust and drops are heard from where they
  happen.

### The lantern and the walk

- **It swings.** It hangs back as you set off, goes on when you stop, and a quick turn
  throws it outwards. Its light and all the shadows swing with it. It behaves the same at
  any frame rate.
- **The oil** stays level in the tank while the lantern leans, and the flame trails
  behind it.
- **Low on oil,** the flame gulps and smokes. When it goes out, you shake the lamp, and
  the wick glows a little longer than the flame.
- **The hand** dips with each step and gives a little as a crystal lands in the lantern.

### Camera

- **Walking** lifts your eye by under 4 cm, lowest as the foot lands. That replaces the
  Rebuild's smooth sway.
- **Walls:** you stop short with a thud, once, however long you keep pushing. Sliding
  along one is quiet.
- **A new floor:** you land on it.
- **Reduced motion:** the eye, the hand and the lantern hold still. Every sound stays.

### The places are alive

None of this shines, is in the way or means anything. Every light still belongs to the
lantern, a crystal or the portal, and a test holds the game to it.

- **The Crypt:** a moth finds the lamp when you stand still, and can't keep up when you
  walk. Dust runs out of the vault.
- **The Cellars:** a mouse runs along the wall, stops to sniff, and is gone.
- **The Roots:** leaves come down, and moths.
- **The Cisterns:** drops fall from the vault, and the water answers them and your steps
  with rings.
- **The Deep:** bats come over your head, and the lantern throws their shadows on the
  rock.

### Effects in the 3D world

`games/lantern_maze/effects3d.py`, `life3d.py` and `motion3d.py`.

| Moment | Effect |
|---|---|
| Near a crystal | It brightens and turns faster as you come |
| The portal calling | It glows a little brighter with each call, and its rings go faster the nearer you are |
| Stepping into the portal | Every loose spark is drawn in with you |
| A new floor | Some of the blue light comes along and settles |
| Walking into a wall | A puff of dust from where you hit it |
| A drop meeting the water | A splash and two rings |
| The oil low, and gone | The flame spits embers, then smoke |

The Particles setting thins the dust, sparks, leaves and drops. The smoke stays, because it
warns you.

### Gamepad rumble

- **Finds:** a light tick for a crystal, a firmer one for a cluster.
- **The world:** a knock for a wall, a faint one for turning round, a long one for the
  portal and a soft one for the landing.
- **The oil:** a heartbeat when it is low, and a long shudder when the flame goes out.

### Fairness

No rule or number changed. Four runs of over three minutes each, in both modes, went
exactly as they did before this phase, step for step. Sound, rumble, motion and visitors
use their own random numbers, so a daily challenge still brings everyone the same mazes.

### Shared code

- **`core/shotsynth.py`** builds one-off sounds, and **`Wobble`** in `core/tween.py` is a
  spring for anything that is knocked. Both moved out of Word Rescue, which now uses them
  from there and sounds exactly as it did.

### Performance

- **CPU work:** 0.1 to 0.5 ms more a frame than the Rebuild, depending on the floor, on
  the development machine. That leaves out what the renderer spends on the few extra
  draws: at most five for a flock of bats, one for all the leaves.

### Not verified here

- **Sound:** the development machine has no audio device. The loops are tested for seams,
  level and offset, but nobody has listened to them yet.
- **Rumble:** not tried on a real gamepad.
- **Comfort:** the walk and the swinging light have only been measured. Whether they feel
  right, or make anyone unwell, needs a person.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/lantern_maze_shots.py --feel` stages
the moments above and saves the sheet at the top of this section.

## Phase 4: Interface

![Fifteen moments: the start panel for keyboard, gamepad and touch, a hint at a dead end, a crystal's points and oil, a chain, a floor cleared, a new floor's name, the touch controls, low oil, a new best, the map unrolling once it is dark, looking back at a whole floor, the same in a daily challenge, and the results](media/lantern-maze-interface.jpg)

### The HUD moves

`games/lantern_maze/hud3d.py`:

- **Oil:** what a crystal gives is added to the bar as its light reaches the lantern, in
  the crystal's colour, with the amount under it ("+10%", or "Full"). A mark on the bar
  shows where the warning starts. Below it, the bar and the seconds left turn red.
- **Crystals** are counted for the floor you are on: 3 of 10. The count turns gold when
  you have them all.
- **Points** start in the middle of the screen and fly to the score, which counts up to
  them.
- **A chain** shows how long you have left to reach the next crystal.
- **The score** shows how far your best is with a thin bar, and turns gold with "New
  best" as you pass it.
- **A floor cleared** shows its points and oil while you are in the blue light. They fly
  home once the next floor opens, under its name.

### The map

`games/lantern_maze/chart3d.py`:

- **New ink soaks in** as you see more of the floor, and a crystal or the portal is put
  down with a flourish the first time you see it.
- **A crystal you took** leaves an empty mark, so you can tell where you have been.
- **The sheet** has worn edges, slides away when you close it, and says which key opens it
  again.

### Hints

Seven things are explained when they matter, twice at most in all: low oil, a dead end,
the first crystal, the blue light at the edge, the hum, the map, and the first dim floor.
A hint goes as soon as you have done what it says, and shows the key for the device in
use.

### Start panel

It stands at the left, so the hall, the first crystal and the lantern stay in view. It has
three facts (your light, the crystals, the portal), how deep you have been, and the
controls for the device in use. In Hardcore the facts say how it differs, and a test holds
them to the rules. No oil burns until your first step. Pressing a button on the screen,
such as the map, no longer counts as one.

### When it goes dark

The map of the floor unrolls in the dark. Your way through it is drawn again in red, then
the way you still had to go to the portal in blue, beside how the run went.

- A press goes on to the results after about a second. It goes on by itself after six.
- **In a daily challenge** the portal stays off the map unless you had seen it, because
  everyone plays the same maze that day.

| How it ended | Title | Tip |
|---|---|---|
| The portal within 24 m | So close | The portal was 24 m away. |
| A crystal within 18 m | One crystal short | The nearest was 15 m away: 7 more seconds. |
| Over half the floor's crystals left | Out of oil | 8 crystals were left here, each worth 9 seconds of light. |
| Anything else | Lantern out | The portal was 186 m away. Its hum rises as you get closer. |

Distances are along the halls, not through the walls.

### Results

In both windows, the title and tip are the ones above. The numbers are the floor reached,
crystals, the longest chain and the distance walked. The longest chain is new, in place of
the time.

### Touch and gamepad

- **Two thumbs:** one can hold the screen to walk while the other turns at the edge. Until
  now only the first finger counted. This works in both windows.
- **A pause button** appears at the top right on a touch screen, which has no Esc key, and
  the turn arrows sit where the thumbs are.
- **Gamepad:** Y opens and closes the map. No button did before.

### Launcher

The launcher's card, backdrop and preview show cover art the engine rendered from the game:
the portal in the mossy halls of the Roots, a crystal beside it and the lantern held up
(`arcadium/assets/covers/lantern_maze.jpg`, credited in `assets/CREDITS.md`). Without the
file, the old drawing comes back.

### Reduced motion

Points and oil do not fly and the score shows at once. The panels, the map and your way
through it appear without moving.

### Fairness

The rules and numbers of a run are unchanged. The four runs of over three minutes each from
the Feel phase still go exactly as they did, step for step. The HUD never uses the game's
random numbers.

### Shared code

- **`Canvas.replay`** can draw only the first few of the kept strokes, for a line that is
  still being drawn, and kept strokes now move with the canvas. Sliding the biggest map in
  and out used to cost about 10 ms a frame and now costs under 2 ms.

### Performance

The HUD's share of a frame on the development machine, in Python:

| Moment | A frame |
|---|---|
| Walking | 0.6 to 1.4 ms, more on the deep floors with their big maps |
| A chain of crystals | 1.0 ms |
| The start panel | 1.4 ms |
| The map sliding in and out, on floor 24 | 1.8 ms |
| Looking back at the floor | 1.3 ms |

### Not verified here

- **Touch:** two fingers at once are tested with made-up touches, not on a touch screen.
- **Gamepad:** tested with made-up button presses, not with a real one.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/lantern_maze_shots.py --interface`
stages each moment above and saves the sheet at the top of this section; `--cover` renders
the cover again.

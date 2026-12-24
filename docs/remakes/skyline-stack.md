# Skyline Stack remake

**Phase 2 (Rebuild) is ready for review** (see [below](#phase-2-rebuild)). Phase 1
(Direction) is approved. This is the eighth remake on the Arcadium engine, after [Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md),
[Dune Runner](dune-runner.md), [Spectre Hunter](spectre-hunter.md),
[Word Rescue](word-rescue.md), [Lantern Maze](lantern-maze.md) and
[Marble Garden](marble-garden.md). See [ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: five floors up, rendered by the engine](media/skyline-stack-target.jpg)

The target frame is rendered by the engine from code. It is played by the game's own rules,
and `python tools/demos/skyline_stack_target.py` lets you try it:

- Space, Enter or a click drops the floor.
- 1 to 5 jump to one of the five heights.
- V steps back to show the whole tower, R starts again from the street, and Tab hides the HUD.
- `--look street`, `rooftops`, `clouds`, `high`, `space` or `tower` opens on another scene.
- `--look cast` lines up what the tower is made of.

The mood board below collects the five heights and their palettes, the parts of the tower,
the materials and today's version for comparison
(`tools/demos/skyline_stack_moodboard.py` builds it).

![Mood board](media/skyline-stack-moodboard.jpg)

## The pitch

It is evening, it has rained, and on a square in the middle of the city a tower is going up.
Four small machines carry each floor in, lights already on, and swing it to and fro. You say
when to let go. What misses is cut off, straight through the rooms, and falls past the
people who live below. You keep going until the cars are specks, then until there are only
clouds, and then until you can see that the Earth is round.

Today's Skyline Stack is a pile of striped slabs on a dark table, in front of a sky that
changes colour, drawn at 1280 x 720. The remake keeps the rules and the timing, and gives the
climb somewhere to start and somewhere to go.

## Pillars

| Pillar | What it means in the game |
|---|---|
| A building, not blocks | Every floor is glass and enamel with furnished rooms behind it. It is exactly as large as the slab the rules know, so what looks like overlap is overlap. |
| A climb you can see | The city falls away, clouds close over it, and the edge of the Earth comes up. How high you are shows without reading a number. |
| Every cut tells you how much | The piece that falls has open rooms on its cut side, and so has the tower. The ledge you leave becomes a terrace with bushes on it, so the tower shows how you built it. |
| Same rules, same timing | The speed, the swing, the tolerance and the camera angle are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Rules:** how fast a floor swings, how near the middle is perfect, how little overlap is a
  miss, and how floors grow back after three perfect landings.
- **Modes:** Classic and Zen, and the daily challenge.
- **Colours:** every floor keeps today's colour, a slow walk round the colour wheel.
- **Progress:** best scores, the five trophies and saves.
- **Controls:** one button, on a keyboard, a mouse, a gamepad or a touchscreen.

The rules used to sit inside the drawing code. They are now a small file of their own
(`rules.py`) that both windows use. Forty games with the same chance, 2,153 floors in all,
came out exactly the same before and after the move.

## Scale and camera

- **Scale:** the game's units are kept. A floor is 0.62 units tall and the first one 4 units
  wide, and the city is built to match it, windows, cars and people included.
- **Camera:** the game's own, from the same place at the same angle. Tests compare it with
  the classic window's.
- **Nothing gets in the way.** Tests check that no building and no cloud ever stands in front
  of the top floors or the floor in the air, at any height, and that the floor in the air
  stays in the picture on screens from 4:3 to 21:9.
- **When a run is over** the view steps back and turns slowly round the whole tower. No
  building hides any of it, from any side.
- **Post:** filmic tone mapping, a soft bloom on lamps and windows, and a light vignette.

## The five heights

Today the sky changes colour as you climb. Each stretch of the climb is now a place.

| From floor | Height | What lies below | Light |
|---|---|---|---|
| 1 | Street | A wet square with planters, traffic, street lamps, people with umbrellas | Dusk, and the lamps |
| 8 | Rooftops | Pools, water tanks, gardens, helipads; parks and avenues further off | The last sun, blue shade |
| 18 | Clouds | Banks of cloud, with the city in the gaps | Sunset, violet shade |
| 30 | High air | A sea of cloud | The moon |
| 46 | Edge of space | The curve of the Earth, with towns lit along its coasts | Hard sunlight, stars |

- **The city falls away faster than the tower rises.** The square stays put while you can see
  it, for the first nine floors. After that the city sinks quicker with every floor, or 60
  floors would hardly look higher than 20.
- **The way from one height to the next** is a cut in the target scene. The Rebuild phase
  blends them.
- **The city always looks the same,** and so do the clouds and the Earth. None of it draws on
  the game's own chance.

## What the tower is made of

- **A floor** has a coloured enamel band at the top with a strip of light under it, windows
  with thin bars, and a paved roof. Behind the windows are 64 different rooms with sofas,
  beds, desks, plants, blinds and curtains. Most are lit, and somebody is always out.
- **The rooms have real depth,** drawn once for the angle the game always looks from. They
  cost no more than a picture on the wall.
- **A cut** goes through the windows wherever it falls. A room that was cut in two shows one
  half on the tower and the other on the piece.
- **Terraces:** where a floor leaves a ledge, bushes grow on it. They never hang over the edge
  or into the wall behind.
- **The lifters** are four white machines with two fans each, holding the floor by its roof.
  Their lamps take the colour of the floor.
- **The shade** of the floor in the air falls straight down on the roof below, and shows
  exactly what will stay if you let go now.
- **A perfect landing** sends a square ring of gold light out from the floor.

## Interface

The target frame shows a first HUD in the launcher's style:

- **top:** the number of floors, and under it the perfect landings in a row. Three small
  diamonds fill up, and once all are lit your floors grow back;
- **left:** the climb, from the street to the edge of space, in the colours of your floors.

This is a sketch. Phase 4 designs the final interface.

## Assets

Everything is made in code:

- the tower: floors, rooms, cuts, lifters and bushes;
- the city: more than 1,000 buildings with four kinds of wall, their roofs, streets, 592 cars,
  street lamps, trees and people;
- clouds with real thickness and light in them;
- the Earth, with its seas, coasts, clouds, towns and the roads between them.

No asset needs a licence.

## Engine work

- **Done for this phase:** the helpers that paint pictures and clouds with numbers moved from
  Marble Garden into the engine (`engine/painting.py`). Marble Garden looks exactly as it did.
- **Needed in Rebuild:**
  - the game's state driving the scene: carrying in, landing, cutting, falling and the end;
  - a blend from each height to the next;
  - the pictures made on a background thread. All of them together take about 15 seconds
    here, most of it for the Earth, the streets and the square. What is far off can be made
    while you climb;
  - settled floors joined together, so that a tower of 100 floors costs no more to draw than
    one of 20.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for the first
seven remakes. The heaviest of the scenes took:

- 120 draws and about 950,000 triangles over the city, most of them cars, lamps and leaves;
- 221 draws in the clouds, which are seen through each other;
- 293 draws for the whole tower at 44 floors, and 876 into the sun's shadow maps. This is the
  one that joining the floors has to bring down.

No real GPU has run any of it yet.

## What the Rebuild phase must deliver

- **Playable:** Classic, Zen and the daily challenge end to end on the engine, with trophies
  and saves.
- **Matches the target:** the five heights look like their mood-board frames, and one leads
  into the next.
- **Same game:** rules and numbers are unchanged, and the tests that play the game still pass.
- **Clear at a glance:** the floor in the air, its shade and the edge of the roof below can be
  told apart at every height.
- **No stalls:** starting a run or reaching a new height never freezes the game.
- **Fast enough:** 60 fps in the local tests.

## Phase 2: Rebuild

![Before the first drop, a cut, rubble on the square, a perfect landing, a floor that grows back; the rooftops, the clouds, the high air and space, and the ways between them; Zen, the view coming back down, the whole tower and the results, played in the engine window](media/skyline-stack-rebuild.jpg)

The game now runs on the engine in the engine window, from the first floor to the results,
in Classic, Zen and the daily challenge:

- floors of the exact size the game says, cut where the game cuts them, straight through the
  rooms;
- the climb from the wet square to the edge of space, without a break;
- the whole tower in its city when a run is over;
- a first version of the HUD.

The classic window (`arcadium --classic`) keeps its own drawing. Both windows run the same
game logic, so best scores, trophies and saves are shared.

### What you see

| Moment | What you see |
|---|---|
| A floor in the air | Four lifters carry it in with its lights on. Its shade lies on the roof, exactly over what will stay |
| Letting go | The lifters let go and fly off, and the floor drops |
| A cut | Glass and dust along the cut, and the piece that missed tumbles past the tower with its rooms open |
| The square | Low down, pieces break up on the paving. Higher up they fall out of sight |
| Dead centre | The floor slides the last bit to the middle as it falls, and a gold ring runs outwards |
| Three in a row | The floor grows back as it lands |
| A floor below | Bushes come up on whatever part of its roof stays open |
| A new height | Its name and the floor, for two and a half seconds |
| A miss in Zen | "Missed, try again", and the next slab comes in |
| The end | The view steps back and comes down through every height it climbed, until the whole tower stands in the city |

### The climb

- **One number decides everything round the tower:** how many floors up your eye is. The
  light, the haze, the clouds and how far down the city lies all follow from it, so nothing
  can switch from one floor to the next. A test goes up in steps of a tenth of a floor and
  checks that no step is a jump.
- **Each change takes four floors.** The first clouds drift between the roofs at floor 15. The
  city shows through the gaps until the sea of cloud closes over it, between 27 and 31. From
  43 that thins out in turn, and the Earth appears behind it.
- **Coming down** when a run is over is the same climb backwards, in two seconds.
- **Clouds have no hard edges.** They fade out where they meet a wall, instead of ending
  there in a straight line.
- **Reduced motion:** the view doesn't sway or shake. At the end the picture goes dark for a
  moment, and the whole tower is there.

### Clear at a glance

- Tests look at the finished picture at all five heights. The floor in the air, its shade and
  the edge of the roof below each have to stand out from what is next to them.
- No cloud ever drifts in front of the top floors or the floor in the air. A test follows
  every cloud over the whole climb, wherever the wind takes it.

### Loading

- **The first game** after the launcher opens took about 3 seconds to begin on the
  development machine, behind a small tower that goes up while you wait. The clock doesn't
  run meanwhile. Later games begin at once.
- **New heights are ready before you are.** The clouds and the Earth are painted while the
  first floors go up, and were done 9 seconds after the start. Reaching the clouds takes 15
  floors. If they were ever late the game would go on without them, not wait.

### What changed in the game logic

No rule or number changed. In both windows:

- **The daily challenge is now the same for everybody.** Every cut used to draw from the same
  dice that decide which side the next slab comes in from. Two players of the same day got
  different slabs as soon as one of them made a cut that the other did not.
- **The end of a run** no longer jerks the view round before it begins to turn.

In the engine window only, a piece that is cut off falls more slowly, so that there is time
to see it, and clears the floors that stand out below it. That changes nothing in the game.

New tests, in `tests/test_skyline_stack_3d.py`:

- the same hand in both windows, in Classic and Zen, giving the same tower to the last
  decimal, and Zen from the first floor to the fiftieth;
- the daily challenge, in either window and however well it is played;
- every floor, and every piece that is cut off, drawn where the game has it;
- a hundred floors costing no more to draw than twenty;
- the way back down, from floor 4 to floor 70;
- the wait for the city, and a second game that finds it there;
- the HUD, from a tall narrow window to 21:9, and reduced motion.

### Performance

- **Draws while playing:** 34 to 83 at every height, and 49 at floor 100 against 64 at floor
  20, now that floors are joined.
- **The whole tower at the end:** 90 draws and 267 into the shadow maps, for 100 floors. In
  the Direction phase it was 293 and 876 for 44 floors.
- **CPU work:** getting a frame ready to draw took 1.5 to 5 ms on the development machine,
  and about 6 ms for the whole tower.
- **A drop** makes one or two new floors, which adds up to 4 ms to one frame.
- **Not yet measured on real hardware.** The 60 fps target still has to be checked on a real
  GPU; LOCAL_TESTING.md has the steps.

### Left for later phases

- **Feel:** the sound of the lifters, of glass and concrete, an air for each height, how a
  floor lands, and rumble.
- **Interface:** the final design and motion of the HUD, the start and end panels, a way to
  skip the view of the whole tower, and the launcher cover.
- **Playtest:** how fast the slabs should get, and how far from the middle still counts as
  perfect.

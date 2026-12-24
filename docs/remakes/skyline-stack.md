# Skyline Stack remake

**Phase 1 (Direction) is ready for review.** This is the eighth remake on the Arcadium
engine, after [Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md),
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

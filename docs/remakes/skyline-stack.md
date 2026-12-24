# Skyline Stack remake

**Phase 5 (Playtest), the last one, is ready for review** (see [below](#phase-5-playtest)).
Phases 1 (Direction), 2 (Rebuild), 3 (Feel) and 4 (Interface) are approved. This is the eighth remake on the Arcadium engine, after
[Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md),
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

This was a sketch. The final interface is in [phase 4](#phase-4-interface).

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

- **Feel** (done, see [below](#phase-3-feel)): the sound of the lifters, of glass and
  concrete, an air for each height, how a floor lands, and rumble.
- **Interface** (done, see [below](#phase-4-interface)): the final design and motion of the
  HUD, the start and end panels, a way to skip the view of the whole tower, and the launcher
  cover.
- **Playtest** (done, see [below](#phase-5-playtest)): how fast the slabs should get, and how
  far from the middle still counts as perfect.

## Phase 3: Feel

![Twelve moments: pigeons on the square, the pigeons gone as the first floor lands, a slab leaning at the end of its swing, the bright line of a cut, dust blown out as a floor lands with its lights out, cars waiting at the lights, a helicopter over the roofs, an airliner level with you, lightning in a cloud, a jet and its trail, a satellite, and light running up the finished tower. Six of them are seen from closer](media/skyline-stack-feel.jpg)

### Sound

Both windows get the new sound, made in code (`games/skyline_stack/sound.py`) and tuned to
the key of the game's music.

- **Five heights, five airs.** They fade into each other over the same four floors as the
  light does:

  | Height | All the time | Now and then, far off |
  |---|---|---|
  | Street | The city, tyres on wet asphalt, dripping gutters | A car horn, a tram's bell, a siren |
  | Rooftops | A steady wind, ventilators, a rope tapping its flagpole | Pigeons, a church clock, a helicopter |
  | Clouds | Soft wind, the cables humming | Thunder, an airliner, swifts |
  | High air | A thin wind whistling round the corners | A gust, the steel answering it, a jet |
  | Edge of space | The hum of the tower itself | A satellite's beep, a radio reading numbers, metal cooling |

- **The slab in the air** hums on its four lifters, and you hear it go by. It is loudest over
  the middle, which is where you want to let go, and it comes from the side it is on.
- **A landing** is concrete first, then everything on the shelves. A small floor sounds
  higher than a big one.
- **A cut** is steel and glass, louder the more is cut off. The piece tumbles past, and is
  heard once more when it reaches the ground.
- **Dead centre** sounds different: four bolts go home and the floor rings like a bell, a note
  higher for each in a row. When a row of three or more ends, you hear it run out.
- **Heights and tens:** a bell for every ten floors, and a chord for each new height.
- **The end** is one deep blow. In the engine window you also hear the way down, and the
  light running up the tower.

### How floors swing and land

`games/skyline_stack/motion3d.py`. The rules still decide where everything is. What is added
is only for the eye:

- **A slab leans** back towards the middle at each end of its swing, by two degrees at most,
  and its lifters bank a little more. Over the middle it is exactly level, so the lean never
  makes it harder to aim. A test checks that.
- **The tower gives** when a floor lands: the top sinks by up to an eighth of a floor, the
  floors below it less and less, and it settles within about a second.
- **The lights** of a new floor go out as it lands, flicker, and stay on. Those of a piece
  that was cut off die as it falls.
- **The wind** moves the bushes on the ledges, harder at each height up to the high air.
  There is none in space.

### Camera and reduced motion

- **The camera never shakes or dips.** The Rebuild did both on every landing. You aim with
  this picture, so now the tower takes the blow and the view holds still. The classic window
  keeps its shake.
- **Reduced motion:** nothing leans, gives, flickers or flies past, and the wind drops. Every
  sound stays except the way down, because with this setting there isn't one.

### The city and the sky are alive

`games/skyline_stack/life3d.py` and `city3d.py`. Whoever you hear, you also see:

- **Pigeons** walk about the square until the first floor lands. Then they are gone for good.
- **Traffic** has lights to wait for. Cars queue before the crossings, set off one after
  another, and never run into each other.
- **People** walk round their blocks under umbrellas, and stay on the pavement.
- **Going by:** a helicopter and pigeons over the roofs, swifts and an airliner in the clouds,
  a jet with its trail, a satellite in space. All of them pass behind the tower, high in the
  picture, and never in front of the slab.
- **Lightning** lights up a cloud from inside, with two soft flickers and never more, and the
  thunder follows about a second later.
- **In the air:** drizzle, fluff, mist, ice, and at the edge of space dust and now and then a
  shooting star.

### Effects in the 3D world

`games/skyline_stack/effects3d.py`.

| Moment | Effect |
|---|---|
| A cut | A bright line where the floor was cut, glass, dust, and papers from the desks |
| A landing | Dust blown out from under the floor on all sides, more for a heavier one |
| The run is over | Light runs up the tower floor by floor and ends in sparks at the top |

The Particles setting thins the glass, dust, papers and sparks, the pigeons and what drifts in
the air.

### Gamepad rumble

- **Every drop:** a tick as the lifters let go, then a thump for a landing or a short, firm
  buzz for dead centre.
- **A cut:** a sharp rattle, stronger the more is cut off, and a faint one when the piece hits
  the ground.
- **Good news:** a soft push when a floor grows back, a firm one every ten floors, a long low
  one for a new height, and the longest for the fiftieth floor in Zen.
- **Bad news:** a dull knock for a miss in Zen, and a heavy blow at the end of a run.

### Fairness

No rule or number changed. The same made-up hands played 46 runs (1,597 floors) on the version
approved last time and on this one, 40 of them in the classic window and 6 in the engine
window. Every run came out the same, floor for floor.

### Performance

- **CPU work:** about 4.2 ms a frame at the street, where it was 2.5 before, and about half a
  millisecond more than before at every other height, on the development machine. A frame has
  16.7 ms at 60 fps. The street costs the most because of its drizzle, pigeons and traffic.
- **Draws:** one or two more, and a few on top while somebody flies past.
- **Loops:** at most four play at once, of the six the game has channels for.

### Not verified here

- **Sound:** the development machine has no audio device. The loops are tested for seams,
  level and offset, but nobody has listened to them yet.
- **Rumble:** not tried on a real gamepad.
- **Comfort:** the lean, the give and the lightning have only been measured. Whether they feel
  right needs a person.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/skyline_stack_shots.py --feel` stages the
moments above and saves the sheet at the top of this section.

## Phase 4: Interface

![Eighteen moments: the first game with its three drawings, a later game with a gamepad, the daily challenge with a mouse, playing on a touch screen, a cut on the plan, a floor growing back, a broken chain, a hint, a new height near, a new height reached, a new best, a miss in Zen, the light on its way up the finished tower, four runs that ended in different ways, and the results](media/skyline-stack-interface.jpg)

The signs are the ones the building itself might have: dark glass with an edge of enamel, in
the colour of the floor you are on (`games/skyline_stack/hud3d.py`).

### While you play

- **In the middle:** your floors, rolling over like the number in a lift. Under them a light
  for each perfect landing in a row. When the chain breaks, its lights go out and fall.
- **On the left:** a lift shaft with the five heights, your floor on its way up, and a line
  where your best tower ended. The next height is counted down over its last eight floors. In
  Zen the shaft ends at floor 50.
- **On the right:** a plan of the floor you have left, turned the way you see it, in the
  outline of a full one. What a cut took slides off on the side where it was cut, with its
  share. When the floor grows back, the plan grows with it.
- **Over the roof:** Perfect, Floor grown, and in Zen Missed, try again.
- **For a moment, in large letters:** a new height, every tenth floor, and a new best the
  moment you pass your old one. That has a sound of its own and a push on the gamepad.

### Before the first drop

- **Three small moving drawings** show all there is to know: what hangs over is cut off, three
  perfect in a row make your floor grow, and a miss ends the run (in Zen it costs nothing).
  They are there for the first three games of each mode.
- **After that,** one line says what there is to beat and where the next height begins.
- **What to press** is named for the device in use: Press Space, Click, Tap or Press A.

### Hints

Five things are said when they matter, twice at most in all:

- one more perfect, and your floor grows back;
- there is no hurry, the slab swings until you let it go;
- the shade on the roof shows what will stay;
- three perfect in a row make your floor grow back;
- in Zen a floor never gets thinner than this.

### When a run is over

The tower tells how it went. It stands on the left, and as the light runs up it, marks appear
where things happened: the heights it reached, your old best, a light for every perfect
floor, the longest chain and the worst cut. If your best is only a little higher, it is drawn
in the air above the roof.

A panel beside it counts the floors with the light, then gives the run a title and a tip:

| How it went | Title | Tip |
|---|---|---|
| Higher than ever | Taller than ever | 11 floors above your best so far. |
| As high as your best | Level with your best | One more floor would have beaten it. |
| Up to 3 floors below it | So close | 2 more floors to reach your best. |
| The first slab missed | Straight past | The shade on the roof shows what will stay. |
| All 50 floors of Zen | Skyline complete | 45 perfect landings and 2 misses. (Since [phase 5](#phase-5-playtest) it is compared with your best.) |
| Any other run | Off the ground, Among the rooftops, Up in the clouds, Above the clouds or At the edge of space | The first of the tips below that fits |

1. 2 floors short of the clouds.
2. The cut at floor 19 took 34% of a full floor.
3. You let go 0.3 s too late.
4. One more perfect in a row, and your floor would have grown.
5. Perfect landings grew your floor 3 times.
6. Three perfect in a row make your floor grow back.

- **The daily challenge** measures you by today's best instead.
- **Going on:** any key, click, tap or button goes on after a second, and it goes on by itself
  after about five. R (View on a gamepad) starts again at once, without the results. Until
  now you had to wait for the results every time.

### Every window

Nothing overlaps from half a 16:9 screen (8:9) to 32:9. In a narrow window the panel is under
the tower, and the shaft names only the height you are in and the next one. Up in the clouds
and above them, the clouds now reach the sides of a 32:9 screen. They used to end a little
beyond a 21:9 one.

### What changed in the game logic

No rule or number changed. The same made-up hands played 46 runs (1,597 floors) on the version
approved last time and on this one, 40 in the classic window and 6 in the engine window. Every
run came out the same, floor for floor.

In both windows:

- **The results** have the titles and tips above, and show the height you reached (misses in
  Zen), perfect landings out of all, the best chain and the time.
- **A new best** is marked as it happens.

Only in the engine window: the longer look at the finished tower and the ways to skip it, and
a pause button on touch screens. The classic window keeps its pace and its own look.

### Launcher

The launcher's card, backdrop and preview show cover art the engine rendered from the game: a
cut piece tumbling off the tower up in the clouds, with the next floor on its way
(`arcadium/assets/covers/skyline_stack.jpg`, credited in `assets/CREDITS.md`). Without the
file, the old drawing comes back.

### Reduced motion

Nothing rolls, slides or falls: numbers change, the plan is simply smaller, the drawings stand
still at their most telling moment, and the finished tower is there with all its marks at once.

### Shared code

- **Trophy notices** can be told how far over the lower edge of the window to begin
  (`toast_low` on a scene). Here they stay clear of the hints, and in a narrow window of the
  panel at the end.

### Performance

- **While you play,** drawing the interface takes 0.8 ms of a frame on the development machine,
  where it was 0.3 before. At the start and the end it takes 1 to 1.8 ms, even for a tower of
  150 floors. A frame has 16.7 ms at 60 fps.
- **The 3D scene** costs what it did, with the same number of draws.

New tests are in `tests/test_skyline_stack_interface.py`.

### Not verified here

- **Touch and gamepad:** tested with made-up taps and button presses, not with real ones.
- **The new sound** for a best has been measured, but nobody has listened to it yet.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/skyline_stack_shots.py --interface`
makes the pictures above.

## Phase 5: Playtest

![How high towers get before and after, by how exactly a hand can time it: before, the three steadiest had no end in sight, now they end at 388, 207 and 135 floors, and from 25 milliseconds on nothing changes. First goes on a slow computer: an average player gets 45 floors instead of 41, a beginner 22 instead of 18. Below, the end of a run of 128 floors, a tip for somebody who keeps letting go late, and Zen finished with more perfect landings than ever](media/skyline-stack-playtest.jpg)

### How it was measured

`tools/skyline_stack_playtest.py` plays the game's own rules, one drop at a time, on every
core, in a quarter of a minute. It also plays 48 of its towers again in the game itself, frame
by frame, and all of them come out the same. The full tables are in
[skyline-stack-playtest.md](skyline-stack-playtest.md).

Three made-up players press when the slab looks right to them:

| Player | A press is off by about | Used to the delay of the picture | Learns from a late cut | Waits for another pass |
|---|---|---|---|---|
| Expert | 12 ms | mostly | quickly | hardly ever |
| Average | 25 ms | a little | in time | 1 time in 10 |
| Beginner | 50 ms | not at all | slowly | 1 time in 4 |

Every picture is a little old by the time it is seen: it is worked out, sent to the screen and
shown, and the press waits for the next frame. The players press as if it were not. They see on
which side their cut falls, and allow for it a little more each time.

How steady a hand can be is an assumption, so the tables also go through the whole range, from
5 to 80 milliseconds.

### What it found, and what changed

Everything here changed in both windows.

1. **A very steady hand never came to an end.** The slab stopped getting faster at floor 36,
   while floors went on growing back. In 6 goes of 10 the expert reached 400 floors, where the
   tool stops. The best score then measured patience.
   - **Change:** after floor 36 the slab goes on getting faster, slowly, up to floor 139. Above
     the edge of space floors grow back less and less, down to a fifth.
   - **Result:** the expert's run in the middle ends at 128 floors, after 1 minute 45. A hand
     that is off by only 5 ms gets to about 390 floors, and one that is off by 4 ms to about
     700. Below that a run still has no end, but we assume that no hand is that steady. For
     average players and beginners nothing changes: up to floor 36 every number is what it was.
2. **A slab fell from where nobody had seen it.** The game moved it on by one more picture
   before letting it go. On a first go, 73 of a beginner's 100 cuts were on the far side.
   - **Change:** it falls from exactly where the last picture showed it.
   - **Result:** 64 of 100. Players learn to allow for a delay, so on a fast computer it is
     worth a single floor, and only at first. On one that draws 30 pictures a second, a
     beginner's first tower has 22 floors instead of 18, and an average player's 45 instead of 41.
3. **Whoever kept letting go late was never told.** The side a cut falls on shows it, if you know
   to look.
   - **Change:** when far more cuts were late than early, or the other way round, the end of
     the run says so: "Most cuts were late: let go a little sooner."
4. **A pause was a free look.** The slab hung still behind the pause menu, and could be dropped
   the moment you came back. Pausing until it hung right made every landing perfect.
   - **Change:** after a pause the slab comes in again, from the side it came from, the very
     first one too. The daily challenge still has the same slabs for everybody.
5. **Zen had nothing to beat.** Everybody reaches floor 50 on the first go, and hardly anybody
   misses. The best was 50 for good.
   - **Change:** Zen remembers your most perfect landings. They stand beside the count as you
     play, and the end compares: "45 perfect landings, 5 more than ever."

Four things are as they should be:

- **How near the middle counts as perfect** stays. It is what tells players apart: an average
  player lands 46 of 100 perfect, a beginner 28, an expert 62. A little wider (0.18
  instead of 0.14) gives the average player 57 floors instead of 50 and hardly helps the
  beginner.
- **Losing is gradual.** About nine runs of ten end on a tower that had become thin.
  Only 1 or 2 of 100 end with one bad press on a tower that was still wide.
- **The five heights come at a good pace.** A beginner is among the rooftops and up in the
  clouds on the first go, above them after about five, and hardly ever at the edge of space. An
  average player sees all five within a minute or two.
- **Zen takes one to two minutes,** and nobody is shut out of the view from the top.

### How far players get

Floors in the run in the middle, before and after:

| | Expert | Average | Beginner |
|---|---|---|---|
| First go | 400 or more → 127 | 47 → 48 | 22 → 23 |
| After twenty goes | 400 or more → 128 | 50 → 50 | 24 → 24 |
| Seconds, after twenty goes | no end → 105 | 60 → 60 | 48 → 49 |
| First go at 30 pictures a second | 170 → 104 | 41 → 45 | 18 → 22 |

- **Best towers you have stay,** also those that would be hard to build today.
- **Not modelled:** getting tired, being distracted by the view, and how hard it is to judge
  the middle on a very thin tower. Real runs may end sooner.

### Found in review

An independent review of the code found these, all fixed:

- a second tap in a hurry, right after a pause, let the slab go beside the tower and ended the
  run. It now has to come in first, as after a drop;
- the very first slab could still be paused over the middle;
- Zen's sign went on showing the old best after it had been passed;
- in the measurements, players who were used to the old delay were taken to be used to the new
  one, and the hands of a given steadiness also had an unsteady eye. Both versions were
  measured again.

### Frame cost

Nothing changed. On the development machine Python's share of the 3D scene is 1 to 5 ms a
frame, with the same number of draws as before this phase, and the interface takes half a
millisecond while you play and up to 2 when a run is over. At 60 fps a frame has 16.7 ms. The
development machine has no GPU, so 60 fps still has to be confirmed on real hardware.

### Status against the Rebuild criteria

| Criterion | Status |
|---|---|
| Classic, Zen and the daily challenge playable end to end on the engine, with trophies and saves | Done; covered by tests, and the rules played through by the made-up players |
| The five heights look like their mood-board frames | Done |
| Same rules and numbers | Done, with measured changes in both windows: the list above |
| The floor in the air, its shade and the roof's edge can be told apart at every height | Done; measured in the [Rebuild phase](#clear-at-a-glance) |
| 60 fps in the local tests | **Not yet confirmed:** needs a real GPU. Use LOCAL_TESTING.md, D36 to D40 |

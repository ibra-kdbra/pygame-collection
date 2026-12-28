# Hex Pulse remake

| Phase | State |
|---|---|
| 1. Direction | Approved: five places, walls on the beat, no instruments at all |
| 2. Rebuild | Built |
| 3. Feel | Built |
| 4. Interface | Built |
| 5. Playtest | Measured with made-up players and changed; waiting for people |

A first version was turned down: one black shaft recoloured six times, walls at random, sounds that did not belong to the
game, and nobody had played it. This is a new design, not a repair of that one. See [ENGINE.md](../ENGINE.md) for how
every remake runs. Play it with `arcadium --game hex_pulse`.

![Before the first key, the five places, a fall and an end](media/hex-pulse-rebuild.jpg)

# Phase 1: Direction

## Pitch

You circle a glowing core in a small white craft. Rings close in on you, each with a way through, and each one lands
exactly on the beat of the place you are in. Hold out for eight bars and the core opens: you fall through it into
somewhere completely different, where the rings are made of something else and follow another rule.

## Pillars

| Pillar | What it means in the game |
|---|---|
| Five real places | Lacquer, brass, ice, iron and marble: each has its own light, floor, surroundings and material. No recolours. |
| Every place asks something new | A new rule about every seventeen seconds, said in one line, learned in one wall. |
| Walls land on the beat | A wall is laid by the step it lands on. What you hear is when to be there. |
| The place is the sound | No instruments, no song. Knocks, ticks, cracks, hammers and wind keep time. |
| Fair, always | The way through can be reached in time from anywhere the last wall let you be. A tool checks this for every wall. |

## The places

| Place | What it is | Its rule | Its walls |
|---|---|---|---|
| Lacquer Hall | A stepped hall of violet lacquer with lines of pink light | One gap at a time | Lacquer with lit edges |
| Clockwork | Brass wheels round an enamel dial; the floor moves like a hand, on the beat | Every ring turns one side, two beats before it lands | Cream enamel in brass |
| Under the Ice | A frozen lake among snow-topped pillars, in a low sun | Thin panes break, but the craft steers slowly for 0.7 s after | Ice you can see through |
| Foundry | A cast-iron plate over molten metal | Long walls: stay in the lane, and follow it when it bends | Glowing iron |
| Above the Clouds | A marble floor with rings of white and gold, hung in the sky | The way out is on the other side | White stone with a line of gold |

After the fifth place the first comes back, a little faster.

## What carries over, and what does not

- Kept: circling a core with two keys, the hexagon, the three modes, close calls, and time as the score.
- New: the walls, the places, the timing, the sound. Scores from before do not compare with the new ones.

## Sound

The player asked for a game without music. Everything here is a recording of a thing: wood, metal, stone, ice, fire and wind.

- Each place keeps a sixteen-step pulse. A lighter part joins after two bars.
- A wall lands with the weight of its material. Air rises before it, from the side its gap is on.
- The craft brushing past, ice breaking, the fall, the landing and the end each have one sound. The pulse gives way to them.
- The trophy and results sounds shared by all games are instruments, so Hex Pulse uses its own while it is open (`audio.instead`).

# Phase 2: Rebuild

## Where things are

| File | What it does |
|---|---|
| `track.py` | The rules of what comes and when. Knows nothing of pictures, sound or keys. |
| `game.py` | The run: steering, hits, close calls, falls, the choice of a place, the classic window |
| `places.py` | The five places and the walls, which are built anew every frame |
| `view3d.py` | Camera, light, craft, the falls |
| `effects3d.py`, `life3d.py` | Sparks and splinters; the air, the lights and what is far off |
| `hud3d.py`, `signs3d.py` | The interface; the small moving drawings of what each place asks |
| `sound.py` | What each place plays, and when |

## Timing

Time runs in steps, a sixteenth of a bar. Every wall has the step it lands on, and where it is until then follows from
that, so it cannot drift off the beat whatever the frame rate.

| Mode | Beats a minute | Wall speed, units a second | Steering, radians a second |
|---|---|---|---|
| Normal | 116 | 250 | 5.6 |
| Hard | 126 | 290 | 6.1 |
| Hyper | 138 | 335 | 6.6 |

Each new place adds 2 beats a minute and 4.5% speed. The first wall of a place lands after twelve steps, and none lands in
its last eight. A wall is laid only as soon as the longest way round can be flown. How much more time than that it
leaves is told under [Phase 5](#phase-5-playtest).

## Beginning in another place

Once a place has been reached, Up and Down (or a click on its picture) before the first key begin there. The daily challenge always begins in the
Lacquer Hall, and its walls are the same for everybody.

## Camera

It looks down from a little behind, so that walls have height and the floor has depth. It sees as far out as the classic
window in every window shape. At the end of a place it dives through the core and comes down over the next. After an end
it moves to the craft, and the way that was open lights up green. Reduced motion holds it still.

## Drawing

- A wall is a moulding mitred at the corners, exactly where the rules test it. All of them are one mesh per material.
- The places are made on another thread while the first is on the screen, and sent to the graphics card a piece a frame.
- Graphics card time at 3840x2160 on an RTX 2060: 3.7 to 8.4 ms a frame, the ice being the slowest. Sixty frames a second
  allow 16.7.

## What playing it found

- Leftovers of earlier frames were drawn as walls that were not there.
- Closing the game failed, because the places were never given back.
- Pilots all ended in the Foundry. The lanes were fair; the pilots did not look at the bend. They do now.

## Left for later

- Playtest: people. Bots cannot say whether it is fun, or whether the sound is good.

# Phase 3: Feel

The places looked right and stood still. Now each one answers what happens in it. No rule, speed or wall changed: a test
plays the same run with and without what is new here and gets the same walls.

![A wall landing in each place, and the craft coming down on three new floors](media/hex-pulse-feel.jpg)

## A wall lands

What it is made of flies off its top, outwards and away from the craft: pink sparks, brass sparks, powdered ice, embers,
gold. The place answers on the same beat:

| Place | When a wall lands | In its air | Far off, now and then |
|---|---|---|---|
| Lacquer Hall | Light runs outwards up the steps | A few glowing specks | Wood creaks, and one line of light fails for a moment |
| Clockwork | The lamps flare | Dust in the lamplight | Metal groans, and one wheel slips a tooth |
| Under the Ice | Powder and splinters | Falling snow | The ice groans, and a crack runs along the shore |
| Foundry | The melt glows up | Rising embers | A chain rattles |
| Above the Clouds | Gold sparks | Thin streaks of wind, and clouds drifting by | A gust carries the air along |

Far off things come every six to eleven seconds, never within three steps of a wall. They are recordings of wood, metal,
ice and wind that other games use too. Over the middle of the floor the air is almost clear.

## The craft

- It leans into a turn, swings a little past, and comes back. Its flame grows while it turns.
- After a fall it comes down from above and touches the floor four steps into the new place. The landing sound, the shake
  and a ring of sparks come at that moment. They used to come when the place changed, with the craft still in the air.
- Close calls one after another sound higher each time.

## Gamepad

A wall that lands is a soft tap, so the beat can be felt. Then, in rising order: a close call, breaking ice and the fall,
the landing, the end. A small one never cuts a bigger one short.

## Reduced motion and particles

With reduced motion the air, the lights and the wheels hold still, and the craft does not drop. The Particles setting thins
out the air and the sparks.

# Phase 4: Interface

The middle of the picture belongs to the game. Everything else keeps to the edges, and nothing solid lies over the floor
while walls are coming.

![Twelve moments: the first game, choosing a place, a gamepad, touch, the daily challenge, flying, a new place, flying by touch, a short run, a run close to the best, a new best, the results](media/hex-pulse-interface.jpg)

## Before the first key

- **The five places as pictures**, taken in the game itself, from the first at the top. The chosen one is larger and edged in
  its light. One that has not been reached is dark, and the next of them says how to get there.
- **What the place asks**, as a small moving drawing with one line of words: the gap, the ring that turns, the thin side
  that breaks, the lane, the other side. A test makes sure that the craft in the drawing keeps the rule it teaches.
- Choose with Up and Down, the stick, a click or a tap. That never starts the run. The next
  try begins in the same place.
- The daily challenge has no choice and says that its walls are the same for everybody.

## While flying

- **Left:** the time, the place, and five short lines that fill as you go through the places.
- **Right:** the best and how near it is, the close calls, and how many of them came in a row.
- **A new place** says its name and its rule at the foot of the picture, and the drawing appears beside the floor. In a
  narrow window, where there is no room beside it, the words are enough.
- **Touch** gets a pause button.

## After the end

The camera goes to the craft and lights up the way that was open, as before. Under it a panel tells the run:

- the time, counting up, with the title and what would have helped;
- **the way you went**: a strip of the places, as long as the time you spent in each. Gold dots are close calls, pale blue
  ones ice you broke, and a line marks your best;
- walls, close calls, the longest row of them, and ice broken.

R (View on a gamepad) flies again at once. Enter goes on to the results, which come by themselves after six seconds. With a
mouse or on a touch screen there are two buttons instead, because whoever still holds a side has not asked to go on.

## In the launcher

A new picture: the craft on the lacquer floor, on its way to the only gap in the ring that comes in. It switches on like neon.

## What changed in the game logic

No rule, speed or wall. Down now goes to the next place and Up to the one before, as the pictures are listed. The run
remembers when it reached each place and when there was a close call or broken ice (`visits`, `marks`), and the save
remembers where the last run began (`first`). "So close" is only said to a best of ten seconds or more.

# Phase 5: Playtest

![Where runs in Normal end, one dot a run, before and after. The first go of a beginner: 10 seconds before, 22 after. An average player: nearly all runs ended between 82 and 90 seconds, now they spread from 78 to 121](media/hex-pulse-playtest.jpg)

`tools/hex_pulse_playtest.py` flies the game's own rules, about a minute for the whole
[report](hex-pulse-playtest.md). Four made-up players look at the next wall once the last one is behind them, let go of a
key a little too soon or too late, go the wrong way now and then, and don't know on their first goes that the clockwork's
rings still turn. How quick and steady they are is an assumption; nobody real has been measured yet.

## What it found, and what changed

Everything here changed in both windows, in all modes, and in the daily challenge.

1. **A first go was over before it began.** A beginner's lasted 10 seconds in the middle, and half ended sooner.
   - **Change:** the first walls of a run leave much more time (`WELCOME`), for about twenty seconds in Normal and less in
     the harder modes.
   - **Result:** 22 seconds, and one go in eight ends within ten.
2. **There was a cliff.** Every wall came as soon as the rules allowed, so when that became too soon for somebody it was too
   soon every time. Half of an average player's runs ended between 82 and 90 seconds.
   - **Change:** some phrases press and others let you breathe (`TIGHT`, `WIDE`). From 80 seconds on there is less and less
     room to breathe, and by 170 every phrase presses (`LATE`).
   - **Result:** half of the runs end between 78 and 121 seconds, and a good one gets to 150.
3. **Coming back from a pause was a trap.** Everything went on at full speed in the same moment.
   - **Change:** time stands still for half a second and is up to speed after a second and a half, the craft with it.

## As it should be

- **No wall is impossible:** 30 endless runs of 330 seconds, worked out exactly. That holds for a perfect player who starts
  turning at once; a person needs to be quicker and quicker, and that is what ends a run.
- **No place is a trap:** an average player in Normal lasts 91 to 106 seconds wherever a run begins, so beginning further on
  neither helps nor costs the best time. The first seconds in a new place are no more dangerous than the rest.
- **A slow computer costs nothing:** at 30 pictures a second the numbers are the same.
- **Hyper stays hard:** a beginner lasts 5 seconds there. That is what it is for.
- **The very best** get to four minutes in the middle, and 7 runs in 100 pass 400 seconds. Before it was 4.

## Speed

On an RTX 2060, with the laptop quiet: in a real window of 1920x1080 a picture every 16.7 ms, 0.6% of them late by more than
half a picture. At 3840x2160, without a window, the five places take 7 to 14 ms in the middle, and the slowest one in twenty
15 ms at most.

## Still open

- Whether it is fun, and whether the sounds are good to listen to for ten minutes: only people can tell.
- A real gamepad, a real touch screen, other graphics cards.

# How to check it

- `python tools/hex_pulse_playtest.py`: made-up players of four skills from every place, and the check that every wall can be
  passed ([report](hex-pulse-playtest.md)).
- `python tools/hex_pulse_shots.py`: the pictures of phase 2, with `--feel` those of phase 3 and with `--interface` those
  of phase 4. `--places` makes the pictures of the places the game shows.
- `tests/test_hex_pulse_3d.py`.

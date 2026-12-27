# Hex Pulse remake

| Phase | State |
|---|---|
| 1. Direction | Approved: five places, walls on the beat, no instruments at all |
| 2. Rebuild | Built |
| 3. Feel | Built, waiting for review |
| 4. Interface, 5. Playtest | Not started |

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
| `effects3d.py`, `life3d.py`, `hud3d.py` | Sparks and splinters; the air, the lights and what is far off; what is written on the screen |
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
its last eight. A wall is laid only as soon as the longest way round can be flown, with 1.7 times that time to begin with.

## Beginning in another place

Once a place has been reached, Up and Down before the first key begin there. The daily challenge always begins in the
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

- Interface: the choice of a place shown as pictures, the results, a new launcher picture.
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

# How to check it

- `python tools/hex_pulse_playtest.py`: pilots of three skills from every place, and the check that every wall can be
  passed ([report](hex-pulse-playtest.md)).
- `python tools/hex_pulse_shots.py`: the pictures of phase 2, and with `--feel` those of phase 3.
- `tests/test_hex_pulse_3d.py`.

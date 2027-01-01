# Four Up remake

**Phase 3, [Feel](#phase-3-feel), is ready for review:** the bench can be heard and felt now (`main.py --game four_up`). See
[ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: the CPU is about to drop, rendered by the engine](media/four-up-target.jpg)

The target frame is rendered by the engine from code. The real game runs in it, with its own rules and its own CPU players, and
`python tools/demos/four_up_target.py` lets you play it:

- Both sides play by themselves at first. Point at a column and click, and the red discs are yours. **H** gives them back.
- The arrows and **Space** work too. **1** to **3** change the hour, **R** starts again and **F1** hides the HUD.
- `--look night`, `evening`, `won`, `empty` or `discs` opens on another scene.

![Mood board](media/four-up-moodboard.jpg)

## The pitch

A potter's workshop, and between two firings somebody wants a game. The frame is charred ash on an oak box. The discs are fired
clay, as thick as a finger, dipped in the two oldest glazes there are: oxblood and celadon. The sun stands behind the frame and
comes through its holes, so the board lies on the table a second time, in circles of light. Every disc you drop puts one out.

Today's Four Up is a flat blue plate with pink and yellow discs on a dark ground. It plays well, and its rules stay.

## Pillars

| Pillar | What it means in the game |
|---|---|
| Things you could pick up | Glaze runs off the edges and lets the clay show, and it stands dark in the sign that was pressed in. The discs you have left and the rounds you have won stand on the table, not in a panel. |
| The sun keeps the board | One circle of light for every empty hole. A test checks that a disc takes its own circle away and no other. |
| Calm behind, clear in front | The workshop is out of focus. Nothing that is seen through the holes has a colour or a shape of its own, because a pot there would look like a disc. |
| Same rules, same CPU | The board, the best of five, the three modes, the CPU players and the trophies are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Rules:** seven by six, four in a row, five rounds and first to three, and who begins.
- **Modes:** Vs CPU, Vs CPU Hard and 2 Players.
- **Progress:** saves and the five trophies.
- **Controls:** mouse, touch, keys, number keys and gamepad. The target scene has mouse and keys; the rest comes with Rebuild.

**One thing changes on purpose:** the colours. A blue frame with red and yellow discs looks like a toy that everybody knows, and this
game should look like nothing but itself. The signs stay: a cross and a ring. Celadon is also much lighter than oxblood, so the two can
be told apart without their colours.

## Three hours of one workshop

| Hour | Mode | What you notice |
|---|---|---|
| Morning | Vs CPU | Clear sun, white walls, the circles at their brightest |
| Firing night | Vs CPU Hard | One lamp over the bench, and the glow of the kiln on the left wall |
| Evening | 2 Players | Low, golden sun after the day's work |

## Clear at a glance

- **Discs and holes** are told apart in all three lights, by their colour and by how bright they are. A test measures it in all six rows.
- **Whose turn it is:** the name that is brighter, and the disc that waits over the frame.
- **The whole frame** is in the picture in every window, from 32:9 to an upright 9:16. In an upright one the piles beside it are not.

## Sound

No sound was made for this phase; see [Feel](#phase-3-feel). The plan was no instruments, as in Hex Pulse, Flutter and Gem Cascade: clay on wood, clay on clay,
the slat that is pulled and twenty discs that fall into the box, and a quiet workshop round it. Samples to choose from come with Feel.

## What is new in the engine

- **Depth of field** (`engine/frame.py`, `Focus`): what lies behind a distance goes soft, and nothing sharp is smeared into it. It
  costs 0.8 ms at 1920x1080 and 2 ms in 4K. Games that don't ask for it pay nothing and look as before.

## Speed

Measured on 1 January on an RTX 2060 laptop with other programs running:

| Window | Graphics card | Processor |
|---|---|---|
| 1920x1080 | 4.3 ms | 3.2 ms |
| 3840x2160 | 11.2 ms | 3.1 ms |

60 frames per second leave 16.7 ms.

## Phase 2: Rebuild

![The game in the engine window: two players in the evening, the second about to drop](media/four-up-rebuild.jpg)

The real game now runs on the bench, with the same rules, CPU players, scores, trophies and saves. The view is in `view3d.py`. The
classic window (no OpenGL 4.3) still draws the flat game.

- **Hours:** Vs CPU plays in the morning, Vs CPU Hard at firing night, 2 Players in the evening.
- **A drop:** the disc waits over the frame, falls with its weight and settles once. In the hole it would come to stands its sign, a
  cross or a ring.
- **Four in a row:** a brass ring is laid round each of the four, each joined to the next, and every other disc darkens. It reads
  without colour, in all three hours.
- **Round end:** the slat is pulled, the discs drop into the box and the next round starts. A click or Space skips it. With reduced
  motion they all go together and sooner, without turning.
- **Upright and square windows:** the piles and the rounds won move to the table in front of the frame.
- **Loading:** the place is made on a background thread.
- **Speed**, three runs at 1920x1080 on an RTX 2060 laptop with other programs running: ready after 3 to 7 seconds, the longest
  frame meanwhile 40 to 77 ms, and in play the card takes 4.3 to 6.1 ms a frame. One frame in a hundred took up to 25 ms in all.

Tests: `tests/test_four_up_3d.py`.

### Not done yet

- The discs go out of sight behind the foot of the frame. You don't see them lying in the box, and the piles are full again at once.
- The words on the screen are plain. The Interface phase comes later.
- The classic window and the launcher's thumbnail are still the old flat drawing, now in the new colours.
- Nobody has tried it with a real finger, a real gamepad or a real monitor: input was tested with made-up events.

## Phase 3: Feel

Five sets of samples were made for the same 35 seconds of a match. The first three were turned down, because they seemed to have a
stream in them. They had no water, but the recording of birds under them has a rush that never stops, nearly as loud as the birds. The
choice was the fifth, **morning**: nothing runs underneath, and the workshop is told by single things with silence between them. There
are no instruments and no song.

### What you hear

- **A disc** leaves the hand with a tick, and lands on wood or on another disc. It is a little higher with every row, and the two
  players' discs are a little apart.
- **Four in a row:** the four brass rings, one after the other, and then the bead that drops into its seat on the rail.
- **The end of a round:** the slat is drawn, the discs fall into the box, and the slat goes back.
- **The end of a match:** the pots on the shelves answer and the lid goes on the box. When the CPU wins there is only the lid.
- **The workshop:** a bird outside, a pop of the fire, a creak, a tool put down. At night there is an owl and more of the fire, in
  the evening more tools than birds.
- Looking along the columns is silent.

`tools/audio/more_effects.py` makes all of it from recordings that were already in the credits. `alone` takes single moments out of a
recording and leaves what runs on under them behind. `sound.py` says when each is heard.

### What you see and feel

- On your turn the disc waits where you point, or over the column you used last. It used to wait over the CPU's column.
- It hangs back a little as it is carried. With reduced motion it does not.
- The bead of a round you win drops from above, and touches the rail when you hear it.
- The slat comes out further.
- A gamepad shakes for landings, rings, a full column, the box and the end.

### Measured

The real game was played for 36 seconds in each of two hours and its sound mixed as the game asks for it. Between the sounds it is
digitally silent; the turned-down samples never fell below about -45 dB. Nobody who made it could hear it: it was judged by
measurements and by the choice of samples.

Tests: `tests/test_four_up_3d.py`.

## Assets

The picture is made in code; the sounds are made from CC0 recordings. Plaster and brick come from [Blockfall](blockfall.md). No asset needs a licence.

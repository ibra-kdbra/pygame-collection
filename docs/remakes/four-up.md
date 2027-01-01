# Four Up remake

**Phase 1, Direction, is ready for review.** The game itself still looks as it did. See [ENGINE.md](../ENGINE.md) for how every
remake runs.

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

No sound was made for this phase. The plan is no instruments, as in Hex Pulse, Flutter and Gem Cascade: clay on wood, clay on clay,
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

## Not solved yet

- After a round the discs should fall into the box when the slat is pulled. In the target scene they are simply gone.
- Four in a row is not shown yet.
- Setting up takes several seconds. Rebuild has to do that in the background.
- In an upright window the piles and the rounds won need another place.

## Assets

Everything is made in code. Plaster and brick come from [Blockfall](blockfall.md). No asset needs a licence.

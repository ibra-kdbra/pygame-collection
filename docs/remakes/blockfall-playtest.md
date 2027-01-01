# Blockfall playtest measurements

Written by `tools/blockfall_playtest.py`. The players are made up: see the file for how each of them thinks and presses. They play the game itself. Three numbers in a cell are one in ten / the middle one / nine in ten.

## Marathon

150 runs of each kind of player.

| Player | Lines | Minutes | Pieces a minute | Points | Four at once | Gaps left, of 100 pieces | Put down wrong, of 100 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| expert | 150 / 150 / 152 | 3.1 / 3.4 / 3.6 | 115 | 188,970 / 209,834 / 242,856 | 10.5 | 2.5 | 0.1 |
| average | 132 / 150 / 151 | 4.9 / 5.5 / 6.3 | 69 | 149,590 / 183,526 / 206,262 | 5.3 | 7.3 | 0.8 |
| novice | 19 / 39 / 94 | 2.0 / 3.4 / 6.8 | 40 | 4,810 / 15,228 / 67,510 | 0.0 | 21.0 | 1.9 |
| first time | 3 / 12 / 28 | 2.1 / 3.3 / 5.1 | 21 | 755 / 2,231 / 7,476 | 0.0 | 31.2 | 3.7 |

### Which hour they reach

How many runs see each hall, and the end.

| Player | Noon | Dusk | The northern lights | The stars | All 150 lines |
| --- | --- | --- | --- | --- | --- |
| expert | 100% | 100% | 100% | 100% | 95% |
| average | 100% | 100% | 99% | 95% | 73% |
| novice | 67% | 30% | 11% | 1% | 0% |
| first time | 7% | 0% | 0% | 0% | 0% |

### Where runs end

Of those that come into an hour, how many end in it.

| Player | Dawn | Noon | Dusk | The northern lights | The stars |
| --- | --- | --- | --- | --- | --- |
| expert | 0% | 0% | 0% | 0% | 5% |
| average | 0% | 0% | 1% | 4% | 23% |
| novice | 33% | 55% | 64% | 94% | 100% |
| first time | 93% | 100% | 0% | 0% | 0% |

## Ultra

*Against Marathon*: points in two minutes of Ultra, over what two minutes of a Marathon bring on average.

| Player | Lines | Pieces a minute | Points | Four at once | Full before the end | Against Marathon |
| --- | --- | --- | --- | --- | --- | --- |
| expert | 81 / 89 / 95 | 115 | 63,654 / 79,114 / 97,580 | 6.1 | 0% | 0.64 |
| average | 43 / 52 / 58 | 68 | 20,574 / 27,400 / 34,178 | 2.0 | 0% | 0.42 |
| novice | 17 / 22 / 28 | 39 | 4,212 / 6,542 / 9,204 | 0.0 | 8% | 0.77 |
| first time | 3 / 6 / 10 | 19 | 710 / 1,202 / 1,769 | 0.0 | 9% | 0.89 |

## Trophies

In how many runs of either mode each of them is won.

| Player | Row cleared | Four at once | Tight twist | Marathon master | Spotless |
| --- | --- | --- | --- | --- | --- |
| expert | 100% | 100% | 0% | 47% | 34% |
| average | 100% | 92% | 0% | 37% | 7% |
| novice | 100% | 0% | 0% | 0% | 0% |
| first time | 100% | 0% | 0% | 0% | 0% |

## How well, and how quickly

Marathon lines of the middle run, and how many runs last to the end. To the right: how many pieces a minute somebody would like to put down. Downwards: how far off they are when they judge a place (the expert above: 4, the first time: 19), and the gaps that leaves in 100 pieces.

|  | 92 a minute | 69 a minute | 53 a minute | 40 a minute | 32 a minute |
| --- | --- | --- | --- | --- | --- |
| off by 2: 4.2 gaps | 150 (92%) | 150 (92%) | 150 (80%) | 150 (60%) | 146 (36%) |
| off by 6: 5.6 gaps | 150 (84%) | 150 (72%) | 150 (88%) | 150 (56%) | 140 (28%) |
| off by 10: 7.5 gaps | 150 (76%) | 150 (60%) | 150 (60%) | 144 (28%) | 134 (0%) |
| off by 13: 15.7 gaps | 146 (48%) | 133 (16%) | 118 (0%) | 106 (0%) | 93 (0%) |
| off by 16: 19.3 gaps | 77 (4%) | 81 (0%) | 75 (0%) | 63 (0%) | 51 (0%) |
| off by 20: 24.2 gaps | 38 (0%) | 40 (0%) | 33 (0%) | 30 (0%) | 28 (0%) |

## Keys while rows burn

*Kept*: as the game is. *Lost*: as it was before phase 3, for somebody who presses all the same. *Waits*: somebody who never presses until the next piece is there.

| Player | Keys | Marathon, lines | To the end | Ultra, points | Put down wrong, of 100 |
| --- | --- | --- | --- | --- | --- |
| expert | kept | 150 / 150 / 152 | 96% | 62,282 / 80,078 / 97,580 | 0.1 |
| expert | waits | 150 / 150 / 152 | 95% | 51,484 / 67,210 / 85,598 | 0.1 |
| expert | lost | 99 / 150 / 151 | 75% | 36,510 / 46,200 / 58,914 | 2.3 |
| average | kept | 134 / 150 / 151 | 77% | 19,344 / 26,138 / 34,010 | 0.7 |
| average | waits | 139 / 150 / 150 | 71% | 17,608 / 24,682 / 32,336 | 0.7 |
| average | lost | 107 / 150 / 150 | 51% | 16,688 / 22,816 / 30,328 | 2.8 |

## How long a key is held before a piece slides

The same for everybody, or learnt from how long somebody taps.

Marathon, lines, on average:

| Player | 0.12 s | 0.16 s | 0.20 s | 0.24 s | learnt |
| --- | --- | --- | --- | --- | --- |
| expert | 150.4 | 150.1 | 148.8 | 149.6 | 150.1 |
| average | 141.3 | 144.1 | 146.0 | 145.5 | 146.0 |
| novice | 23.3 | 43.0 | 49.4 | 47.9 | 45.7 |
| first time | 7.1 | 9.7 | 13.5 | 13.7 | 13.6 |

Ultra, points, on average:

| Player | 0.12 s | 0.16 s | 0.20 s | 0.24 s | learnt |
| --- | --- | --- | --- | --- | --- |
| expert | 80,494 | 80,194 | 77,390 | 74,734 | 80,191 |
| average | 26,416 | 26,209 | 26,147 | 25,611 | 26,656 |
| novice | 4,247 | 6,130 | 6,454 | 6,418 | 6,314 |
| first time | 851 | 1,101 | 1,257 | 1,240 | 1,255 |

Put down wrong, of 100 pieces:

| Player | 0.12 s | 0.16 s | 0.20 s | 0.24 s | learnt | learnt, s |
| --- | --- | --- | --- | --- | --- | --- |
| expert | 0.2 | 0.1 | 0.1 | 0.1 | 0.1 | 0.16 / 0.16 / 0.16 |
| average | 1.9 | 0.9 | 0.8 | 0.7 | 0.8 | 0.16 / 0.16 / 0.19 |
| novice | 6.0 | 2.4 | 1.8 | 1.7 | 1.9 | 0.16 / 0.19 / 0.22 |
| first time | 11.6 | 5.8 | 3.7 | 3.5 | 3.6 | 0.19 / 0.22 / 0.22 |

## A drop that was meant for the piece before

Marathon. A piece locks by itself just before it would have been dropped, and the key hits the next one.

| Player | Such a drop is | Lines, on average | To the end | Such a key, in a run |
| --- | --- | --- | --- | --- |
| expert | taken | 149.7 | 92% | 0.06 |
| expert | not taken | 149.8 | 95% | 0.09 |
| average | taken | 144.9 | 68% | 0.33 |
| average | not taken | 145.6 | 73% | 0.48 |
| novice | taken | 47.8 | 0% | 0.21 |
| novice | not taken | 47.8 | 0% | 0.21 |
| first time | taken | 14.0 | 0% | 0.00 |
| first time | not taken | 14.0 | 0% | 0.00 |

## Keys, buttons, a finger and a mouse

The same players with each of them.

| Player | Plays with | Pieces a minute | Marathon, lines | To the end | Ultra, points | Put down wrong, of 100 |
| --- | --- | --- | --- | --- | --- | --- |
| expert | keys | 114 | 150 / 150 / 152 | 98% | 65,852 / 80,418 / 99,944 | 0.1 |
| expert | buttons | 85 | 150 / 150 / 152 | 96% | 38,896 / 45,810 / 52,812 | 0.1 |
| expert | touch | 84 | 150 / 150 / 152 | 92% | 35,439 / 42,814 / 52,366 | 0.2 |
| expert | mouse | 100 | 150 / 150 / 152 | 92% | 50,862 / 60,815 / 74,384 | 0.1 |
| average | keys | 68 | 134 / 150 / 151 | 70% | 19,366 / 25,890 / 35,932 | 0.8 |
| average | buttons | 60 | 134 / 150 / 151 | 62% | 16,154 / 21,180 / 29,502 | 0.8 |
| average | touch | 51 | 120 / 146 / 150 | 40% | 10,255 / 15,693 / 20,412 | 1.3 |
| average | mouse | 60 | 131 / 150 / 151 | 60% | 15,096 / 21,113 / 29,103 | 0.9 |
| novice | keys | 39 | 19 / 41 / 85 | 0% | 4,254 / 6,584 / 8,272 | 1.9 |
| novice | buttons | 35 | 19 / 43 / 84 | 0% | 3,964 / 5,632 / 8,356 | 1.9 |
| novice | touch | 30 | 16 / 38 / 81 | 0% | 2,578 / 3,956 / 5,344 | 2.6 |
| novice | mouse | 35 | 18 / 39 / 88 | 0% | 3,281 / 4,759 / 7,475 | 2.0 |
| first time | keys | 19 | 3 / 12 / 29 | 0% | 684 / 1,129 / 1,970 | 3.6 |
| first time | buttons | 18 | 3 / 11 / 28 | 0% | 695 / 1,041 / 1,777 | 3.8 |
| first time | touch | 20 | 4 / 11 / 22 | 0% | 950 / 1,436 / 2,346 | 4.5 |
| first time | mouse | 23 | 4 / 10 / 25 | 0% | 1,000 / 1,630 / 3,123 | 3.8 |

### Does the game understand what a hand meant?

|  | Frames a second | drag by 1 | drag by 4 | drag by 7 | tap | flick down | flick up |
| --- | --- | --- | --- | --- | --- | --- | --- |
| touch | 30 | 96.9% | 96.9% | 97.6% | 100.0% | 99.9% | 99.9% |
| touch | 60 | 97.7% | 97.5% | 97.5% | 100.0% | 100.0% | 100.0% |
| touch | 144 | 98.1% | 97.7% | 96.8% | 100.0% | 100.0% | 100.0% |
| mouse | 30 | 99.7% | 99.9% | 99.1% | 100.0% | 100.0% | 99.9% |
| mouse | 60 | 99.6% | 99.5% | 99.3% | 100.0% | 99.9% | 100.0% |
| mouse | 144 | 99.7% | 99.4% | 99.8% | 100.0% | 100.0% | 100.0% |

## A slower or a faster picture

Marathon begins at line 110 here, where every moment counts.

| Player | Frames a second | Marathon, lines | To the end | Ultra, points |
| --- | --- | --- | --- | --- |
| expert | 30 | 150 / 150 / 152 | 97% | 60,554 / 73,932 / 91,310 |
| expert | 60 | 150 / 150 / 152 | 97% | 65,852 / 80,418 / 99,944 |
| expert | 144 | 150 / 150 / 152 | 98% | 67,754 / 85,118 / 101,252 |
| average | 30 | 130 / 150 / 151 | 64% | 18,364 / 25,400 / 32,836 |
| average | 60 | 132 / 150 / 151 | 64% | 19,366 / 25,890 / 35,932 |
| average | 144 | 133 / 150 / 151 | 68% | 20,620 / 25,918 / 39,000 |
| novice | 30 | 113 / 122 / 133 | 0% | 4,174 / 6,092 / 8,222 |
| novice | 60 | 113 / 122 / 133 | 0% | 4,254 / 6,584 / 8,272 |
| novice | 144 | 113 / 122 / 133 | 0% | 4,462 / 6,618 / 9,686 |

## What they are told

Four runs of each player, one after the other. Hints in a run, and in how many of the four runs' players each came at all.

| Player | 1st run | 2nd | 3rd | 4th | *drop* | *hold* | *four* | *back* | *twist* | Too full for hints |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | 1.6 | 1.7 | 0.4 | 0.1 | 0% | 0% | 100% | 0% | 100% | 4% |
| average | 1.7 | 1.6 | 0.7 | 0.1 | 0% | 0% | 100% | 0% | 100% | 6% |
| novice | 1.9 | 1.9 | 0.3 | 0.0 | 0% | 16% | 100% | 100% | 0% | 21% |
| first time | 2.8 | 2.6 | 0.8 | 0.4 | 100% | 96% | 100% | 52% | 0% | 27% |

The title a run gets, and the tip under it, by how often:

| Player |  | Most often |
| --- | --- | --- |
| expert | Title | The sun is back 36%, From dawn to the stars 28%, Faster than ever 14%, Your best two minutes 14%, Your brightest run yet 6%, So close to the end 1% |
| expert | Tip | again 24%, time 22%, pace 13%, twist 12%, ultra 11%, fast 10% |
| average | Title | The sun is back 38%, From dawn to the stars 17%, Your best two minutes 12%, Your brightest run yet 8%, Faster than ever 8%, So close to the end 8% |
| average | Tip | time 20%, pace 16%, again 15%, twist 10%, tower 8%, gaps 8% |
| novice | Title | The sun is back 32%, Full at dawn 16%, Your best run yet 13%, Full at noon 12%, Your best two minutes 11%, Full before the sun was back 6% |
| novice | Tip | four 34%, gaps 30%, back 24%, pace 10%, tower 2% |
| first time | Title | The sun is back 33%, Full at dawn 20%, Full before sunrise 16%, Your best run yet 14%, Your best two minutes 12%, Full before the sun was back 5% |
| first time | Tip | gaps 27%, drop 26%, hold 16%, four 12%, pace 9%, back 4% |

## Can the pieces be told apart at a glance?

Photographed in every hall. *Waits*: the next piece, seen from the corner of the eye. *Falls*: in the window at the highest speed. Both are blurred as an eye would blur them, moved a little, and covered with noise. How much noise a glimpse can bear until one in ten is taken for another piece, against what eyes with all colours bear in the same hall: on average, and in the worst hall. And which two are most alike.

| Eyes with | Waits: bears | most alike | Falls: bears | most alike |
| --- | --- | --- | --- | --- |
| all colours | 100%, 100% (dawn) | J and T (noon) | 100%, 100% (dawn) | J and T (eclipse) |
| no red | 96%, 85% (stars) | J and Z (noon) | 89%, 79% (aurora) | J and Z (eclipse) |
| no green | 97%, 85% (noon) | J and T (noon) | 94%, 79% (stars) | J and T (eclipse) |
| no blue | 97%, 85% (aurora) | J and T (noon) | 96%, 83% (aurora) | J and T (eclipse) |

## Frames while the next hall is built

On this machine, without the drawing itself. Milliseconds.

|  | Frames | The middle one | 95 of 100 under | The longest five | Over 16.7 |
| --- | --- | --- | --- | --- | --- |
| A hall is being built | 519 | 8.2 | 15.4 | 21, 20, 19, 19, 18 | 10 |
| Nothing is built | 1263 | 6.5 | 9.6 | 17, 14, 13, 13, 13 | 1 |

## Against the whole program

What only shows or sounds is left out above. 24 of these runs, played again through the whole program with the events of a real keyboard: 24 came out the same, to the last point.

# Skyline Stack playtest measurements

Written by `tools/skyline_stack_playtest.py`. The players are made up: see the file for how each one sees and presses.

The game lets a slab go 0 frames after the last picture the player saw.

## Classic

200 players of each kind, 30 goes each, one after the other. Three numbers in a cell are one in ten / the middle one / nine in ten.

| Player | Go | Floors | Time, s | Perfect | Best chain | Floor grew | Cuts on the far side | 400 floors |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | first | 103 / 127 / 152 | 86 / 103 / 124 | 62% | 11.6 | 19.0 | 51% | 0% |
| expert | 21 to 30 | 99 / 128 / 152 | 82 / 105 / 123 | 62% | 12.5 | 18.7 | 50% | 0% |
| average | first | 37 / 48 / 61 | 43 / 58 / 73 | 46% | 4.6 | 3.9 | 57% | 0% |
| average | 21 to 30 | 38 / 50 / 63 | 45 / 60 / 75 | 46% | 5.0 | 4.1 | 49% | 0% |
| novice | first | 18 / 23 / 29 | 35 / 47 / 59 | 28% | 2.3 | 0.5 | 64% | 0% |
| novice | 21 to 30 | 19 / 24 / 31 | 37 / 49 / 62 | 29% | 2.4 | 0.6 | 50% | 0% |

## In which go each height and trophy comes

For the player in the middle, with the time played by then. *Not in 30*: half the players had not got there.

| Player | Rooftops (8) | Clouds (18) | High air (30) | Edge of space (46) | 15 floors | 35 floors | Five perfect in a row |
| --- | --- | --- | --- | --- | --- | --- | --- |
| expert | 1 (1.7 min) | 1 (1.7 min) | 1 (1.7 min) | 1 (1.7 min) | 1 (1.7 min) | 1 (1.7 min) | 1 (1.7 min) |
| average | 1 (1.0 min) | 1 (1.0 min) | 1 (1.0 min) | 1 (1.1 min) | 1 (1.0 min) | 1 (1.0 min) | 2 (2.0 min) |
| novice | 1 (0.8 min) | 1 (0.8 min) | 5 (4.3 min) | not in 30 | 1 (0.8 min) | 30 (24.1 min) | 19 (15.7 min) |

## What ends a run

*Thin* is less than 20% of a full floor along the way the slab slides. A tower that was *still wide* ended with one bad press.

| Player | Ended thin | Still 40% wide or more | First thin at floor | Floors after that |
| --- | --- | --- | --- | --- |
| expert | 96% | 2% | 119 | 2 / 8 / 20 |
| average | 93% | 2% | 46 | 0 / 4 / 10 |
| novice | 86% | 1% | 23 | 0 / 2 / 4 |

## How exactly a hand can time it

Somebody with a perfect eye who is used to the delay, and whose presses are off by so many milliseconds (one standard deviation). Waiting for the next frame comes on top.

| Off by, ms | Floors | Minutes | Perfect | 400 floors |
| --- | --- | --- | --- | --- |
| 5 | 287 / 388 / 400 | 4.8 | 77% | 46% |
| 8 | 174 / 207 / 239 | 2.7 | 71% | 0% |
| 12 | 111 / 135 / 158 | 1.8 | 63% | 0% |
| 16 | 76 / 94 / 115 | 1.3 | 57% | 0% |
| 20 | 55 / 69 / 88 | 0.9 | 52% | 0% |
| 25 | 41 / 52 / 64 | 0.7 | 46% | 0% |
| 30 | 34 / 42 / 53 | 0.5 | 42% | 0% |
| 40 | 25 / 31 / 38 | 0.4 | 34% | 0% |
| 50 | 20 / 25 / 31 | 0.4 | 29% | 0% |
| 60 | 17 / 22 / 26 | 0.3 | 25% | 0% |
| 80 | 12 / 16 / 20 | 0.3 | 20% | 0% |

## A slower picture

The same players in Classic on a machine that draws fewer pictures a second, give or take 6%: floors in the first go, and in the last ten.

| Player | Go | 30 a second | 45 a second | 60 a second |
| --- | --- | --- | --- | --- |
| expert | first | 78 / 104 / 128 | 86 / 118 / 142 | 103 / 130 / 155 |
| expert | 21 to 30 | 78 / 106 / 130 | 92 / 121 / 145 | 99 / 129 / 154 |
| average | first | 36 / 45 / 57 | 38 / 46 / 59 | 37 / 48 / 66 |
| average | 21 to 30 | 37 / 47 / 59 | 37 / 49 / 62 | 38 / 50 / 64 |
| novice | first | 17 / 22 / 27 | 18 / 23 / 29 | 18 / 23 / 29 |
| novice | 21 to 30 | 19 / 24 / 30 | 19 / 24 / 30 | 19 / 24 / 31 |

## Zen

50 floors, ten goes each.

| Player | Time, s | Perfect | Misses | Best chain |
| --- | --- | --- | --- | --- |
| expert | 53 / 58 / 62 | 99% | 0 / 0 / 0 | 28 / 50 / 50 |
| average | 60 / 67 / 76 | 87% | 0 / 0 / 0 | 12 / 19 / 29 |
| novice | 95 / 108 / 126 | 61% | 0 / 0 / 0 | 4 / 7 / 11 |

## Against the game itself

48 of these goes, played again in the game, frame by frame: 48 came out the same.

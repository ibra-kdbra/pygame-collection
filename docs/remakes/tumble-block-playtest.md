# Tumble Block playtest measurements

Written by `tools/tumble_block_playtest.py`. The players are made up: see the file for how each one sees and thinks. How long they take is a guess; what counts is one level against another.

After a fall the block goes back to where it stood.

## The first go at each level

200 players of each kind. Seconds and rolls are those of the player in the middle, falls and stars are averages.

| Level | Fewest rolls | expert | average | novice |
| --- | --- | --- | --- | --- |
| 1 First Roll | 2 | 3 s, 2 rolls, 0.0 falls, 3.0 stars | 4 s, 2 rolls, 0.0 falls, 3.0 stars | 5 s, 2 rolls, 0.1 falls, 3.0 stars |
| 2 Little Bend | 4 | 4 s, 4 rolls, 0.0 falls, 3.0 stars | 7 s, 4 rolls, 0.2 falls, 2.8 stars | 22 s, 10 rolls, 0.9 falls, 1.6 stars |
| 3 Stepping Stones | 5 | 5 s, 5 rolls, 0.0 falls, 3.0 stars | 8 s, 5 rolls, 0.2 falls, 2.7 stars | 26 s, 12 rolls, 0.9 falls, 1.7 stars |
| 4 Clover Path | 6 | 6 s, 6 rolls, 0.1 falls, 2.9 stars | 16 s, 9 rolls, 0.3 falls, 1.8 stars | 33 s, 14 rolls, 1.1 falls, 1.3 stars |
| 5 Lazy River | 9 | 8 s, 9 rolls, 0.2 falls, 2.9 stars | 20 s, 14 rolls, 0.7 falls, 1.8 stars | 43 s, 20 rolls, 1.7 falls, 1.2 stars |
| 6 Hilltop Loop | 11 | 10 s, 11 rolls, 0.3 falls, 2.9 stars | 30 s, 19 rolls, 0.9 falls, 1.6 stars | 74 s, 33 rolls, 2.5 falls, 1.2 stars |
| 7 Brittle Bridge | 7 | 7 s, 7 rolls, 0.1 falls, 3.0 stars | 17 s, 10 rolls, 0.5 falls, 2.0 stars | 36 s, 17 rolls, 1.4 falls, 1.3 stars |
| 8 Lantern Walk | 10 | 11 s, 10 rolls, 0.2 falls, 2.7 stars | 21 s, 14 rolls, 0.4 falls, 1.9 stars | 42 s, 20 rolls, 1.2 falls, 1.4 stars |
| 9 Moth Crossing | 10 | 11 s, 10 rolls, 0.2 falls, 2.8 stars | 23 s, 15 rolls, 0.6 falls, 1.9 stars | 51 s, 24 rolls, 1.9 falls, 1.3 stars |
| 10 Twilight Switch | 7 | 6 s, 7 rolls, 0.1 falls, 2.9 stars | 26 s, 16 rolls, 0.7 falls, 1.6 stars | 59 s, 27 rolls, 2.1 falls, 1.2 stars |
| 11 Hollow Steps | 12 | 9 s, 12 rolls, 0.2 falls, 2.9 stars | 23 s, 17 rolls, 0.7 falls, 2.0 stars | 56 s, 26 rolls, 2.1 falls, 1.4 stars |
| 12 Cracked Ridge | 9 | 9 s, 9 rolls, 0.2 falls, 2.9 stars | 27 s, 16 rolls, 0.6 falls, 1.7 stars | 58 s, 27 rolls, 2.0 falls, 1.2 stars |
| 13 Aurora Span | 14 | 8 s, 14 rolls, 0.1 falls, 3.0 stars | 17 s, 15 rolls, 0.5 falls, 2.5 stars | 41 s, 22 rolls, 1.8 falls, 1.6 stars |
| 14 Thin Ice Relay | 14 | 10 s, 14 rolls, 0.2 falls, 3.0 stars | 36 s, 25 rolls, 1.1 falls, 1.8 stars | 83 s, 39 rolls, 3.1 falls, 1.4 stars |
| 15 Snowdrift | 13 | 22 s, 18 rolls, 0.3 falls, 1.9 stars | 39 s, 22 rolls, 0.8 falls, 1.5 stars | 91 s, 41 rolls, 2.5 falls, 1.1 stars |
| 16 Glacier Gate | 13 | 19 s, 16 rolls, 0.4 falls, 2.0 stars | 47 s, 28 rolls, 1.2 falls, 1.3 stars | 111 s, 53 rolls, 3.3 falls, 1.1 stars |
| 17 Frozen Pair | 12 | 17 s, 17 rolls, 0.3 falls, 2.0 stars | 56 s, 34 rolls, 1.6 falls, 1.3 stars | 169 s, 78 rolls, 4.7 falls, 1.1 stars |
| 18 Ice Latch | 9 | 8 s, 9 rolls, 0.1 falls, 2.9 stars | 64 s, 39 rolls, 1.2 falls, 1.6 stars | 244 s, 108 rolls, 4.8 falls, 1.1 stars |
| 19 Split Second | 8 | 6 s, 8 rolls, 0.0 falls, 3.0 stars | 17 s, 11 rolls, 0.5 falls, 1.9 stars | 60 s, 28 rolls, 2.0 falls, 1.2 stars |
| 20 Mirror Twins | 12 | 11 s, 12 rolls, 0.2 falls, 2.8 stars | 26 s, 18 rolls, 0.8 falls, 1.8 stars | 70 s, 33 rolls, 2.5 falls, 1.2 stars |
| 21 Double Take | 17 | 12 s, 17 rolls, 0.3 falls, 2.9 stars | 25 s, 19 rolls, 0.9 falls, 2.4 stars | 69 s, 33 rolls, 2.9 falls, 1.5 stars |
| 22 Pixel Drift | 16 | 16 s, 17 rolls, 0.4 falls, 2.4 stars | 33 s, 22 rolls, 1.2 falls, 1.9 stars | 85 s, 40 rolls, 3.6 falls, 1.2 stars |
| 23 Fracture | 19 | 11 s, 19 rolls, 0.2 falls, 3.0 stars | 37 s, 26 rolls, 1.2 falls, 2.2 stars | 118 s, 56 rolls, 3.8 falls, 1.2 stars |
| 24 Grand Merge | 19 | 17 s, 20 rolls, 0.3 falls, 2.5 stars | 37 s, 26 rolls, 1.0 falls, 1.9 stars | 107 s, 50 rolls, 4.0 falls, 1.1 stars |
| All 24 | 258 | 4 min, 4 falls, 66 stars | 11 min, 18 falls, 47 stars | 29 min, 57 falls, 32 stars |

Goes given up after 2000 rolls: expert: 0, average: 0, novice: 0.

## Does each place get harder?

Of all pairs of levels in a place, how many have the harder one later. 100%: every level is harder than all before it. 50%: there is no order.

| Player | Meadow | Dusk | Frost | Neon |
| --- | --- | --- | --- | --- |
| expert | 100% | 53% | 53% | 87% |
| average | 100% | 93% | 100% | 87% |
| novice | 100% | 87% | 100% | 87% |
| expert, sees half as far | 100% | 67% | 73% | 80% |
| expert, sees twice as far | 100% | 53% | 53% | 87% |
| expert, judges better | 100% | 53% | 53% | 87% |
| expert, judges worse | 100% | 50% | 53% | 87% |
| expert, forgets nothing | 100% | 53% | 53% | 87% |
| expert, forgets more | 100% | 53% | 53% | 87% |
| expert, never slips | 100% | 50% | 53% | 87% |
| average, sees half as far | 100% | 83% | 87% | 93% |
| average, sees twice as far | 100% | 73% | 67% | 93% |
| average, judges better | 100% | 93% | 93% | 100% |
| average, judges worse | 100% | 93% | 100% | 93% |
| average, forgets nothing | 100% | 80% | 93% | 100% |
| average, forgets more | 100% | 87% | 100% | 87% |
| average, never slips | 100% | 87% | 93% | 87% |
| novice, sees half as far | 93% | 80% | 100% | 93% |
| novice, sees twice as far | 100% | 93% | 100% | 93% |
| novice, judges better | 93% | 80% | 93% | 80% |
| novice, judges worse | 100% | 80% | 100% | 93% |
| novice, forgets nothing | 93% | 87% | 100% | 87% |
| novice, forgets more | 100% | 80% | 100% | 87% |
| novice, never slips | 100% | 100% | 100% | 93% |

## What a fall costs

*Again*: rolls that only led back to where the block had fallen, when every fall goes back to the start.

| Player | Falls a level | Again | Rolls | Seconds | Falls, one step back | Rolls | Seconds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| expert | 0.2 | 9% | 13 | 11 | 0.2 | 12 | 11 |
| average | 0.7 | 24% | 25 | 32 | 0.7 | 19 | 29 |
| novice | 2.5 | 35% | 64 | 104 | 2.4 | 39 | 83 |

## Goes to win three stars

The same player at a level again and again, up to 12 times. *Undo* takes every way back that it can.

| Player |  | Stars of 72 after one go each | Three stars at once | within 3 goes | within 12 | Time for all of it |
| --- | --- | --- | --- | --- | --- | --- |
| expert | no undo | 64 | 75% | 93% | 100% | 8 min |
| expert | undo | 67 | 80% | 95% | 100% | 7 min |
| average | no undo | 43 | 24% | 53% | 88% | 51 min |
| average | undo | 52 | 38% | 71% | 96% | 35 min |
| novice | no undo | 31 | 9% | 21% | 49% | 257 min |
| novice | undo | 43 | 22% | 49% | 83% | 148 min |

## What the clay and the bridges do

The fewest rolls and the seconds of a first go, as the level is, and with floor in place of what makes it special.

| Level | Without the | Fewest rolls | expert | average | novice |
| --- | --- | --- | --- | --- | --- |
| 7 Brittle Bridge | clay | 7 → 6 | 7 → 6 | 17 → 16 | 36 → 36 |
| 8 Lantern Walk | bridge | 10 → 8 | 11 → 10 | 21 → 19 | 42 → 38 |
| 9 Moth Crossing | clay | 10 → 10 | 11 → 14 | 23 → 23 | 51 → 56 |
| 9 Moth Crossing | bridge | 10 → 6 | 11 → 5 | 23 → 14 | 51 → 32 |
| 10 Twilight Switch | bridge | 7 → 7 | 6 → 9 | 26 → 26 | 59 → 55 |
| 11 Hollow Steps | clay | 12 → 7 | 9 → 5 | 23 → 12 | 56 → 32 |
| 12 Cracked Ridge | clay | 9 → 6 | 9 → 5 | 27 → 15 | 58 → 36 |
| 13 Aurora Span | bridge | 14 → 8 | 8 → 6 | 17 → 13 | 41 → 32 |
| 14 Thin Ice Relay | clay | 14 → 12 | 10 → 9 | 36 → 33 | 83 → 79 |
| 14 Thin Ice Relay | bridge | 14 → 8 | 10 → 13 | 36 → 34 | 83 → 62 |
| 15 Snowdrift | bridge | 13 → 6 | 22 → 5 | 39 → 12 | 91 → 29 |
| 16 Glacier Gate | bridge | 13 → 7 | 19 → 8 | 47 → 18 | 111 → 39 |
| 17 Frozen Pair | bridge | 12 → 12 | 17 → 16 | 56 → 48 | 169 → 144 |
| 18 Ice Latch | bridge | 9 → 7 | 8 → 7 | 64 → 19 | 244 → 39 |
| 23 Fracture | clay | 19 → 15 | 11 → 10 | 37 → 32 | 118 → 109 |
| 24 Grand Merge | clay | 19 → 19 | 17 → 17 | 37 → 39 | 107 → 108 |

## A hint before every roll

In the game itself: 48 of 72 stars, with 258 hints and 258 rolls in all.

## How quick a hand the controls can follow

In the game itself: somebody who knows the shortest way types it, on all 24 levels.

| Keys a second | Home | Fell | A roll got lost |
| --- | --- | --- | --- |
| 3 | 24 | 0 | 0 |
| 4 | 24 | 0 | 0 |
| 5 | 24 | 0 | 0 |
| 6 | 24 | 0 | 0 |
| 7 | 24 | 0 | 0 |
| 8 | 24 | 0 | 0 |

The key of the first roll held down, on the first 18 levels:

| Seconds | Falls |
| --- | --- |
| 0.3 | 0 |
| 0.6 | 0 |
| 1.0 | 0 |
| 3.0 | 0 |

## Against the game itself

72 of these goes, played again in the game, roll by roll: 72 came out the same.

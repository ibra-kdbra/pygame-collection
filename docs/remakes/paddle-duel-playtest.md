# Paddle Duel playtest measurements

Written by `tools/paddle_duel_playtest.py`. The players are made up: see the file for how each one sees, thinks and moves.

Three numbers in a cell are one in ten / the middle one / nine in ten.

## Who beats whom

*At match point* is how many of the matches got to six all, and *behind* how often whoever won had been three points behind.

| Opponent | Player | Device | Matches | Won | Points | Minutes | Hits in a rally | Longest | At match point | Behind | No end |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Vs CPU Easy | expert | keys | 80 | 100% | 7.0 : 0.9 | 1:11 / 1:33 / 2:00 | 0 / 4 / 9 | 20 | 0% | 0% | 0% |
| Vs CPU Easy | expert | mouse | 80 | 100% | 7.0 : 0.4 | 1:08 / 1:29 / 1:55 | 0 / 4 / 10 | 18 | 0% | 0% | 0% |
| Vs CPU Easy | average | keys | 80 | 100% | 7.0 : 1.5 | 1:21 / 1:42 / 2:11 | 1 / 4 / 9 | 16 | 0% | 0% | 0% |
| Vs CPU Easy | average | mouse | 80 | 100% | 7.0 : 1.1 | 1:19 / 1:38 / 2:09 | 0 / 4 / 10 | 18 | 0% | 0% | 0% |
| Vs CPU Easy | novice | keys | 80 | 82% | 6.6 : 4.2 | 1:23 / 1:55 / 2:15 | 0 / 3 / 7 | 15 | 14% | 8% | 0% |
| Vs CPU Easy | novice | mouse | 80 | 74% | 6.3 : 4.5 | 1:25 / 1:53 / 2:25 | 1 / 3 / 7 | 17 | 16% | 8% | 0% |
| Vs CPU | expert | keys | 80 | 96% | 6.9 : 3.2 | 1:50 / 2:36 / 3:14 | 2 / 7 / 15 | 32 | 14% | 9% | 0% |
| Vs CPU | expert | mouse | 80 | 100% | 7.0 : 2.2 | 1:47 / 2:31 / 3:23 | 2 / 8 / 16 | 30 | 1% | 1% | 0% |
| Vs CPU | average | keys | 80 | 45% | 5.5 : 5.8 | 2:05 / 2:45 / 3:23 | 2 / 7 / 14 | 24 | 26% | 8% | 0% |
| Vs CPU | average | mouse | 80 | 54% | 5.7 : 5.3 | 2:19 / 2:59 / 3:35 | 2 / 9 / 14 | 24 | 22% | 12% | 0% |
| Vs CPU | novice | keys | 80 | 1% | 2.2 : 7.0 | 1:05 / 1:38 / 2:08 | 0 / 3 / 8 | 16 | 6% | 1% | 0% |
| Vs CPU | novice | mouse | 80 | 2% | 1.9 : 7.0 | 1:09 / 1:37 / 2:09 | 0 / 4 / 9 | 16 | 1% | 4% | 0% |
| Vs CPU Hard | expert | keys | 80 | 30% | 5.0 : 6.4 | 2:37 / 3:32 / 4:22 | 2 / 11 / 19 | 37 | 31% | 8% | 0% |
| Vs CPU Hard | expert | mouse | 80 | 76% | 6.3 : 4.5 | 2:43 / 3:34 / 4:36 | 3 / 13 / 21 | 38 | 16% | 5% | 0% |
| Vs CPU Hard | average | keys | 80 | 4% | 2.5 : 6.9 | 1:59 / 2:35 / 3:12 | 2 / 9 / 15 | 26 | 2% | 6% | 0% |
| Vs CPU Hard | average | mouse | 80 | 4% | 2.4 : 7.0 | 2:07 / 2:50 / 3:36 | 4 / 11 / 17 | 29 | 4% | 2% | 0% |
| Vs CPU Hard | novice | keys | 80 | 0% | 0.7 : 7.0 | 1:03 / 1:27 / 1:55 | 0 / 4 / 10 | 20 | 0% | 0% | 0% |
| Vs CPU Hard | novice | mouse | 80 | 0% | 0.7 : 7.0 | 1:11 / 1:31 / 1:58 | 0 / 5 / 10 | 16 | 0% | 0% | 0% |

## How points are made

*Tired* is how many of the points came after the sixth hit, when both paddles shrink.

| Opponent | Player | Device | Points | How many | From the serve | Curved | Off the end | Plain | Tired | Hits | Missed by, px | Ball's speed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Vs CPU Easy | expert | keys | yours | 560 | 11% | 26% | 19% | 44% | 20% | 0 / 4 / 9 | 0 / 30 / 137 | 60 |
| Vs CPU Easy | expert | keys | his | 70 | 7% | 1% | 21% | 70% | 36% | 1 / 5 / 11 | 0 / 0 / 140 | 60 |
| Vs CPU Easy | expert | mouse | yours | 560 | 12% | 28% | 16% | 44% | 24% | 0 / 4 / 10 | 0 / 30 / 129 | 60 |
| Vs CPU Easy | expert | mouse | his | 29 | 0% | 0% | 34% | 66% | 28% | 1 / 3 / 14 | 0 / 124 / 302 | 59 |
| Vs CPU Easy | average | keys | yours | 560 | 9% | 22% | 12% | 57% | 21% | 1 / 4 / 8 | 0 / 37 / 123 | 57 |
| Vs CPU Easy | average | keys | his | 122 | 3% | 1% | 28% | 68% | 41% | 1 / 5 / 11 | 0 / 0 / 73 | 67 |
| Vs CPU Easy | average | mouse | yours | 560 | 12% | 16% | 10% | 62% | 24% | 0 / 4 / 10 | 0 / 33 / 124 | 57 |
| Vs CPU Easy | average | mouse | his | 84 | 6% | 0% | 44% | 50% | 46% | 1 / 5 / 11 | 0 / 7 / 117 | 73 |
| Vs CPU Easy | novice | keys | yours | 531 | 11% | 26% | 14% | 49% | 12% | 0 / 2 / 7 | 0 / 32 / 124 | 55 |
| Vs CPU Easy | novice | keys | his | 335 | 13% | 0% | 26% | 62% | 13% | 0 / 3 / 7 | 0 / 0 / 106 | 56 |
| Vs CPU Easy | novice | mouse | yours | 503 | 9% | 17% | 17% | 57% | 12% | 1 / 2 / 7 | 0 / 34 / 131 | 54 |
| Vs CPU Easy | novice | mouse | his | 358 | 11% | 0% | 32% | 56% | 20% | 0 / 3 / 8 | 0 / 7 / 97 | 59 |
| Vs CPU | expert | keys | yours | 554 | 0% | 51% | 19% | 30% | 48% | 2 / 6 / 14 | 0 / 19 / 111 | 87 |
| Vs CPU | expert | keys | his | 257 | 4% | 0% | 24% | 72% | 58% | 1 / 8 / 15 | 0 / 9 / 122 | 92 |
| Vs CPU | expert | mouse | yours | 560 | 0% | 48% | 18% | 34% | 54% | 2 / 8 / 16 | 0 / 13 / 107 | 94 |
| Vs CPU | expert | mouse | his | 178 | 2% | 1% | 25% | 72% | 74% | 3 / 11 / 18 | 0 / 34 / 159 | 115 |
| Vs CPU | average | keys | yours | 441 | 0% | 43% | 14% | 43% | 50% | 1 / 7 / 14 | 0 / 15 / 99 | 84 |
| Vs CPU | average | keys | his | 460 | 3% | 0% | 25% | 71% | 60% | 2 / 8 / 14 | 0 / 6 / 110 | 92 |
| Vs CPU | average | mouse | yours | 457 | 1% | 32% | 18% | 49% | 56% | 2 / 7 / 14 | 0 / 11 / 89 | 90 |
| Vs CPU | average | mouse | his | 426 | 3% | 0% | 27% | 71% | 73% | 3 / 9 / 15 | 0 / 14 / 122 | 103 |
| Vs CPU | novice | keys | yours | 180 | 0% | 44% | 26% | 30% | 20% | 1 / 3 / 9 | 0 / 6 / 107 | 71 |
| Vs CPU | novice | keys | his | 559 | 18% | 0% | 21% | 61% | 22% | 0 / 3 / 8 | 0 / 17 / 128 | 68 |
| Vs CPU | novice | mouse | yours | 152 | 3% | 31% | 23% | 43% | 26% | 1 / 3 / 10 | 0 / 13 / 99 | 71 |
| Vs CPU | novice | mouse | his | 556 | 12% | 0% | 22% | 65% | 27% | 0 / 4 / 9 | 0 / 15 / 111 | 72 |
| Vs CPU Hard | expert | keys | yours | 400 | 0% | 67% | 12% | 21% | 72% | 3 / 11 / 19 | 0 / 4 / 81 | 117 |
| Vs CPU Hard | expert | keys | his | 509 | 3% | 25% | 14% | 58% | 71% | 2 / 10 / 19 | 0 / 12 / 112 | 107 |
| Vs CPU Hard | expert | mouse | yours | 504 | 0% | 59% | 17% | 24% | 78% | 3 / 12 / 21 | 0 / 0 / 88 | 130 |
| Vs CPU Hard | expert | mouse | his | 359 | 2% | 26% | 16% | 56% | 81% | 3 / 13 / 21 | 0 / 22 / 131 | 128 |
| Vs CPU Hard | average | keys | yours | 196 | 0% | 64% | 16% | 20% | 62% | 2 / 9 / 15 | 0 / 0 / 79 | 103 |
| Vs CPU Hard | average | keys | his | 554 | 2% | 25% | 14% | 59% | 70% | 3 / 9 / 15 | 0 / 11 / 98 | 98 |
| Vs CPU Hard | average | mouse | yours | 195 | 0% | 56% | 14% | 29% | 72% | 3 / 10 / 18 | 0 / 2 / 69 | 112 |
| Vs CPU Hard | average | mouse | his | 556 | 2% | 28% | 15% | 55% | 78% | 4 / 11 / 16 | 0 / 12 / 113 | 112 |
| Vs CPU Hard | novice | keys | yours | 55 | 0% | 62% | 13% | 25% | 35% | 1 / 3 / 11 | 0 / 0 / 52 | 77 |
| Vs CPU Hard | novice | keys | his | 560 | 16% | 20% | 12% | 52% | 29% | 0 / 4 / 10 | 0 / 17 / 118 | 70 |
| Vs CPU Hard | novice | mouse | yours | 57 | 0% | 47% | 30% | 23% | 44% | 1 / 5 / 11 | 0 / 0 / 80 | 87 |
| Vs CPU Hard | novice | mouse | his | 560 | 11% | 21% | 10% | 58% | 30% | 0 / 4 / 10 | 0 / 18 / 112 | 73 |

## What a hit is worth

How often each kind of hit wins the point there and then, and how many of a player's hits are of that kind.

| Opponent | Player | Device | Plain | of all | Off the end | of all | Curved | of all |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Vs CPU Easy | expert | keys | 34% | 54% | 36% | 21% | 43% | 25% |
| Vs CPU Easy | expert | mouse | 33% | 56% | 35% | 19% | 47% | 25% |
| Vs CPU Easy | average | keys | 30% | 70% | 41% | 11% | 41% | 19% |
| Vs CPU Easy | average | mouse | 30% | 78% | 34% | 11% | 51% | 12% |
| Vs CPU Easy | novice | keys | 29% | 64% | 33% | 16% | 49% | 20% |
| Vs CPU Easy | novice | mouse | 28% | 69% | 35% | 17% | 41% | 14% |
| Vs CPU | expert | keys | 10% | 53% | 17% | 20% | 33% | 28% |
| Vs CPU | expert | mouse | 10% | 56% | 17% | 18% | 32% | 26% |
| Vs CPU | average | keys | 8% | 67% | 15% | 12% | 27% | 21% |
| Vs CPU | average | mouse | 8% | 74% | 18% | 13% | 29% | 14% |
| Vs CPU | novice | keys | 6% | 63% | 18% | 17% | 27% | 20% |
| Vs CPU | novice | mouse | 6% | 65% | 12% | 18% | 18% | 17% |
| Vs CPU Hard | expert | keys | 3% | 52% | 5% | 19% | 19% | 29% |
| Vs CPU Hard | expert | mouse | 4% | 57% | 9% | 19% | 22% | 25% |
| Vs CPU Hard | average | keys | 2% | 68% | 8% | 12% | 18% | 20% |
| Vs CPU Hard | average | mouse | 2% | 72% | 6% | 12% | 18% | 16% |
| Vs CPU Hard | novice | keys | 2% | 62% | 3% | 17% | 11% | 21% |
| Vs CPU Hard | novice | mouse | 1% | 66% | 6% | 17% | 10% | 17% |

## Trophies

How many of the matches win each.

| Opponent | Player | Device | On the board | Seven and out | Rally on | Hard return | Clean sheet |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Vs CPU Easy | expert | keys | 100% | 100% | 1% | 0% | 0% |
| Vs CPU Easy | expert | mouse | 100% | 100% | 0% | 0% | 0% |
| Vs CPU Easy | average | keys | 100% | 100% | 0% | 0% | 0% |
| Vs CPU Easy | average | mouse | 100% | 100% | 0% | 0% | 0% |
| Vs CPU Easy | novice | keys | 100% | 82% | 0% | 0% | 0% |
| Vs CPU Easy | novice | mouse | 100% | 74% | 0% | 0% | 0% |
| Vs CPU | expert | keys | 100% | 96% | 18% | 0% | 5% |
| Vs CPU | expert | mouse | 100% | 100% | 32% | 0% | 12% |
| Vs CPU | average | keys | 100% | 45% | 8% | 0% | 1% |
| Vs CPU | average | mouse | 100% | 54% | 8% | 0% | 0% |
| Vs CPU | novice | keys | 86% | 1% | 0% | 0% | 0% |
| Vs CPU | novice | mouse | 78% | 2% | 0% | 0% | 0% |
| Vs CPU Hard | expert | keys | 99% | 30% | 64% | 30% | 0% |
| Vs CPU Hard | expert | mouse | 100% | 76% | 82% | 76% | 2% |
| Vs CPU Hard | average | keys | 91% | 4% | 9% | 4% | 0% |
| Vs CPU Hard | average | mouse | 86% | 4% | 25% | 4% | 0% |
| Vs CPU Hard | novice | keys | 49% | 0% | 1% | 0% | 0% |
| Vs CPU Hard | novice | mouse | 48% | 0% | 0% | 0% | 0% |

## From a novice (0) to an expert (1), and beyond

How many matches are won, and how long the middle one takes.

| Device | Skill | Vs CPU Easy: won | points | minutes | Vs CPU: won | points | minutes | Vs CPU Hard: won | points | minutes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| keys | 0.0 | 84% | 6.6 : 4.3 | 1:57 | 2% | 2.3 : 7.0 | 1:36 | 0% | 0.7 : 7.0 | 1:20 |
| keys | 0.25 | 91% | 6.8 : 3.4 | 1:53 | 11% | 3.5 : 6.8 | 2:01 | 0% | 1.2 : 7.0 | 1:45 |
| keys | 0.5 | 100% | 7.0 : 1.9 | 1:44 | 30% | 4.8 : 6.2 | 2:36 | 0% | 2.2 : 7.0 | 2:23 |
| keys | 0.75 | 100% | 7.0 : 1.1 | 1:32 | 73% | 6.3 : 4.7 | 2:45 | 9% | 3.2 : 6.8 | 2:50 |
| keys | 1.0 | 100% | 7.0 : 0.9 | 1:35 | 96% | 6.9 : 3.1 | 2:36 | 23% | 4.7 : 6.5 | 3:32 |
| keys | 1.25 | 100% | 7.0 : 0.6 | 1:34 | 98% | 6.9 : 1.9 | 2:16 | 79% | 6.6 : 4.1 | 3:23 |
| keys | 1.5 | 100% | 7.0 : 0.5 | 1:33 | 100% | 7.0 : 1.9 | 2:10 | 86% | 6.6 : 4.2 | 3:23 |
| mouse | 0.0 | 73% | 6.2 : 4.4 | 1:52 | 4% | 2.0 : 6.9 | 1:35 | 0% | 0.6 : 7.0 | 1:30 |
| mouse | 0.25 | 98% | 7.0 : 2.9 | 1:55 | 7% | 3.1 : 6.8 | 2:08 | 0% | 1.3 : 7.0 | 1:57 |
| mouse | 0.5 | 100% | 7.0 : 1.4 | 1:41 | 36% | 5.0 : 5.9 | 2:49 | 0% | 2.0 : 7.0 | 2:30 |
| mouse | 0.75 | 100% | 7.0 : 0.6 | 1:34 | 84% | 6.6 : 3.8 | 2:46 | 14% | 3.8 : 6.6 | 3:15 |
| mouse | 1.0 | 100% | 7.0 : 0.3 | 1:33 | 100% | 7.0 : 2.2 | 2:29 | 70% | 6.1 : 4.4 | 3:32 |
| mouse | 1.25 | 100% | 7.0 : 0.6 | 1:32 | 100% | 7.0 : 1.3 | 2:05 | 96% | 6.9 : 2.6 | 2:59 |
| mouse | 1.5 | 100% | 7.0 : 0.3 | 1:33 | 100% | 7.0 : 0.8 | 1:57 | 98% | 6.9 : 2.3 | 3:05 |

## Serves

How many of the points go to you, by whom the ball was served to. It is always served to whoever lost the last point.

| Opponent | Player | Device | Served to you | Served to him | Lost without a touch | He lost without a touch |
| --- | --- | --- | --- | --- | --- | --- |
| Vs CPU Easy | expert | keys | 86% | 90% | 4% | 12% |
| Vs CPU Easy | expert | mouse | 97% | 95% | 0% | 13% |
| Vs CPU Easy | average | keys | 81% | 83% | 2% | 10% |
| Vs CPU Easy | average | mouse | 85% | 87% | 4% | 13% |
| Vs CPU Easy | novice | keys | 63% | 60% | 12% | 12% |
| Vs CPU Easy | novice | mouse | 58% | 59% | 11% | 10% |
| Vs CPU | expert | keys | 67% | 69% | 4% | 0% |
| Vs CPU | expert | mouse | 75% | 76% | 1% | 0% |
| Vs CPU | average | keys | 51% | 46% | 3% | 0% |
| Vs CPU | average | mouse | 52% | 52% | 3% | 1% |
| Vs CPU | novice | keys | 22% | 30% | 19% | 0% |
| Vs CPU | novice | mouse | 21% | 23% | 13% | 2% |
| Vs CPU Hard | expert | keys | 46% | 42% | 3% | 0% |
| Vs CPU Hard | expert | mouse | 57% | 59% | 2% | 0% |
| Vs CPU Hard | average | keys | 25% | 29% | 2% | 0% |
| Vs CPU Hard | average | mouse | 25% | 28% | 2% | 0% |
| Vs CPU Hard | novice | keys | 9% | 7% | 17% | 0% |
| Vs CPU Hard | novice | mouse | 9% | 10% | 12% | 0% |

## Tricks

The same players, with the mouse, if they always do the same thing.

| Player | What they do | Vs CPU Easy: won | points | Vs CPU: won | points | Vs CPU Hard: won | points |
| --- | --- | --- | --- | --- | --- | --- | --- |
| average | nothing | 100% | 7.0 : 1.2 | 55% | 5.8 : 5.3 | 4% | 2.3 : 6.9 |
| average | always meets it with the middle | 100% | 7.0 : 0.6 | 68% | 6.3 : 5.2 | 0% | 2.3 : 7.0 |
| average | always aims with the ends | 80% | 6.4 : 4.1 | 9% | 3.0 : 6.8 | 0% | 0.9 : 7.0 |
| average | always curves | 100% | 7.0 : 1.6 | 73% | 6.3 : 4.6 | 7% | 3.2 : 6.8 |
| average | keeps level with the ball | 7% | 3.9 : 6.8 | 0% | 1.3 : 7.0 | 0% | 0.2 : 7.0 |
| expert | nothing | 100% | 7.0 : 0.3 | 100% | 7.0 : 2.2 | 75% | 6.3 : 4.4 |
| expert | always meets it with the middle | 100% | 7.0 : 0.0 | 100% | 7.0 : 0.2 | 100% | 7.0 : 1.7 |
| expert | always aims with the ends | 100% | 7.0 : 0.9 | 82% | 6.5 : 4.1 | 9% | 3.2 : 6.8 |
| expert | always curves | 100% | 7.0 : 0.8 | 98% | 7.0 : 2.2 | 75% | 6.3 : 4.5 |
| expert | keeps level with the ball | 36% | 5.4 : 6.2 | 2% | 1.6 : 7.0 | 0% | 0.3 : 7.0 |
| expert | never moves | 0% | 0.9 : 7.0 | 0% | 0.2 : 7.0 | 0% | 0.1 : 7.0 |

## Devices

Each player against the opponent who suits them.

| Player | Device | Matches | Won | Points | Minutes | Hits in a rally | Of your hits: curved | off the end |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| novice | keys | 80 | 82% | 6.6 : 4.2 | 1:23 / 1:55 / 2:15 | 0 / 3 / 7 | 20% | 22% |
| novice | stick | 80 | 74% | 6.3 : 4.6 | 1:22 / 1:59 / 2:28 | 0 / 3 / 7 | 5% | 21% |
| novice | mouse | 80 | 74% | 6.3 : 4.5 | 1:25 / 1:53 / 2:25 | 1 / 3 / 7 | 14% | 22% |
| average | keys | 80 | 45% | 5.5 : 5.8 | 2:05 / 2:45 / 3:23 | 2 / 7 / 14 | 21% | 17% |
| average | stick | 80 | 44% | 5.3 : 5.8 | 2:11 / 2:53 / 3:33 | 2 / 8 / 14 | 10% | 18% |
| average | mouse | 80 | 54% | 5.7 : 5.3 | 2:19 / 2:59 / 3:35 | 2 / 9 / 14 | 14% | 16% |
| expert | keys | 80 | 30% | 5.0 : 6.4 | 2:37 / 3:32 / 4:22 | 2 / 11 / 19 | 29% | 29% |
| expert | stick | 80 | 55% | 5.6 : 5.4 | 2:44 / 3:44 / 4:34 | 3 / 12 / 21 | 25% | 28% |
| expert | mouse | 80 | 76% | 6.3 : 4.5 | 2:43 / 3:34 / 4:36 | 3 / 13 / 21 | 25% | 26% |

## The angle

*Flat* is the classic window, where the court is seen from straight above. *Chair* is the engine's, where it is lower and its far side further away. The players see just as sharply in both, and the table takes up less of the screen in the second.

| Player | Seen | Matches | Won | Points | Minutes | Hits in a rally | Of your hits: curved | off the end |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| novice | flat | 80 | 100% | 7.0 : 2.1 | 1:21 / 1:54 / 2:24 | 1 / 4 / 9 | 6% | 14% |
| novice | chair | 80 | 74% | 6.3 : 4.5 | 1:25 / 1:53 / 2:25 | 1 / 3 / 7 | 14% | 22% |
| average | flat | 80 | 99% | 7.0 : 2.8 | 2:09 / 2:50 / 3:41 | 3 / 10 / 17 | 10% | 12% |
| average | chair | 80 | 54% | 5.7 : 5.3 | 2:19 / 2:59 / 3:35 | 2 / 9 / 14 | 14% | 16% |
| expert | flat | 80 | 91% | 6.8 : 3.0 | 2:28 / 3:35 / 4:36 | 4 / 14 / 24 | 25% | 27% |
| expert | chair | 80 | 76% | 6.3 : 4.5 | 2:43 / 3:34 / 4:36 | 3 / 13 / 21 | 25% | 26% |

## Slower and faster computers

The same players on a machine that draws so many pictures a second (below 60, give or take 8%).

| Player | Pictures a second | Matches | Won | Points | Minutes | Hits in a rally | Of your hits: curved | off the end |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| novice | 20 | 80 | 74% | 6.3 : 4.2 | 1:19 / 1:50 / 2:22 | 0 / 3 / 7 | 14% | 19% |
| novice | 30 | 80 | 88% | 6.8 : 3.9 | 1:21 / 1:55 / 2:29 | 1 / 3 / 7 | 18% | 22% |
| novice | 60 | 80 | 74% | 6.3 : 4.5 | 1:25 / 1:53 / 2:25 | 1 / 3 / 7 | 14% | 22% |
| novice | 144 | 80 | 82% | 6.6 : 4.0 | 1:22 / 1:52 / 2:34 | 1 / 3 / 7 | 14% | 22% |
| average | 20 | 80 | 50% | 5.7 : 5.3 | 2:05 / 3:02 / 3:42 | 2 / 8 / 14 | 15% | 15% |
| average | 30 | 80 | 72% | 6.1 : 4.9 | 2:22 / 2:53 / 3:41 | 2 / 9 / 14 | 16% | 16% |
| average | 60 | 80 | 54% | 5.7 : 5.3 | 2:19 / 2:59 / 3:35 | 2 / 9 / 14 | 14% | 16% |
| average | 144 | 80 | 55% | 5.8 : 5.2 | 2:11 / 2:57 / 3:34 | 2 / 8 / 14 | 13% | 16% |
| expert | 20 | 80 | 51% | 5.7 : 5.6 | 2:53 / 3:44 / 4:29 | 3 / 12 / 21 | 23% | 26% |
| expert | 30 | 80 | 71% | 6.4 : 4.9 | 2:58 / 3:43 / 4:48 | 2 / 12 / 21 | 27% | 27% |
| expert | 60 | 80 | 76% | 6.3 : 4.5 | 2:43 / 3:34 / 4:36 | 3 / 13 / 21 | 25% | 26% |
| expert | 144 | 80 | 60% | 6.0 : 5.0 | 2:50 / 3:43 / 4:41 | 3 / 13 / 21 | 26% | 27% |

## Two players

Both with keys. The first of a pair sits at the left.

| Pair | Matches | The first one wins | Points | Minutes | Hits in a rally | Longest | More than 20 hits | Six all |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| novice, novice | 56 | 48% | 5.4 : 5.5 | 1:05 / 1:33 / 1:56 | 0 / 2 / 6 | 11 | 0% | 20% |
| average, average | 56 | 39% | 5.3 : 5.8 | 2:13 / 2:46 / 3:19 | 2 / 7 / 14 | 20 | 0% | 29% |
| expert, expert | 56 | 45% | 5.2 : 5.8 | 2:24 / 3:15 / 3:52 | 2 / 9 / 18 | 38 | 4% | 23% |
| average, novice | 56 | 100% | 7.0 : 1.8 | 1:09 / 1:30 / 2:02 | 0 / 4 / 9 | 16 | 0% | 2% |
| expert, average | 56 | 86% | 6.6 : 3.5 | 2:01 / 2:38 / 3:27 | 2 / 8 / 14 | 22 | 1% | 12% |

## An evening at the same table

Twelve matches in a row. *New bests* is how often the best result changes after the first match, and *the same words* how often the tip at the end is the one from the match before.

| Opponent | Player | Evenings | First win in match | Win at least one | Won | New bests | Different tips | The same words |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Vs CPU Easy | novice | 24 | 1 | 100% | 9.0 | 2.0 | 8.0 | 0% |
| Vs CPU | novice | 24 | none | 8% | 0.1 | 1.5 | 5.3 | 0% |
| Vs CPU | average | 24 | 2 | 100% | 6.8 | 2.0 | 7.7 | 0% |
| Vs CPU Hard | average | 24 | none | 38% | 0.4 | 2.0 | 4.5 | 0% |
| Vs CPU Hard | expert | 24 | 2 | 96% | 3.8 | 1.5 | 6.4 | 0% |

## What is said at the end

After how many of the matches of these evenings.

| Vs CPU Easy | Matches |
| --- | --- |
| The match is yours | 48% |
| N–N: the fewer points you leave, the better it counts. | 19% |
| That makes N wins in a row. | 17% |
| The CPU wins | 16% |
| Your finest win yet | 13% |
| N balls missed your paddle by a hair. That is practice. | 12% |
| It was N–N until now. | 9% |
| Your first win against the CPU. | 8% |
| One point short | 8% |
| By a single point | 7% |
| There is somebody better in the Salon: try Vs CPU. | 7% |
| N of your points curved past the paddle. | 6% |
| The CPU is slow to see where a shot is going: curve it, or send it off a rail. | 6% |
| That makes N of N matches against the CPU. | 4% |
| N of your points came off the end of the paddle. | 2% |
| Seven to nothing | 2% |
| The ends of your paddle send the ball off at an angle: use them. | 2% |
| You led N–N. N balls missed your paddle by a hair. That is practice. | 2% |
| Back from 0–3 | 2% |
| That makes N of NN matches against the CPU. | 2% |
| Back from 3–6 | 1% |
| It slipped away | 1% |
| N balls went past before you touched them: wait in the middle. | 1% |
| Back from 2–5 | 1% |
| Move your paddle as you hit: the ball curves, and the CPU doesn't expect that. | 1% |
| Running tires the CPU: send the ball to one side, and then to the other. | 1% |
| You led N–N. The ends of your paddle send the ball off at an angle: use them. | 0% |
| Move your paddle as you hit, and the ball curves. | 0% |
| Back from 2–6 | 0% |
| That makes NN of NN matches against the CPU. | 0% |
| Back from 0–5 | 0% |
| Back from 1–4 | 0% |
| Closer than ever | 0% |
| N–N was your best until now. The CPU is slow to see where a shot is going: curve it, or send it off a rail. | 0% |

| Vs CPU | Matches |
| --- | --- |
| The CPU wins | 58% |
| N balls missed your paddle by a hair. That is practice. | 20% |
| The match is yours | 15% |
| The CPU is sure of a straight ball: let it curve, or send it off a rail. | 12% |
| From the seventh hit on both paddles shrink: go for the point before that. | 11% |
| The ends of your paddle send the ball off at an angle: use them. | 10% |
| Running tires the CPU: send the ball to one side, and then to the other. | 7% |
| N–N: the fewer points you leave, the better it counts. | 7% |
| Closer than ever | 6% |
| One point short | 6% |
| N of your points curved past the paddle. | 5% |
| Your finest win yet | 5% |
| By a single point | 5% |
| Your first win against the CPU. | 5% |
| It was N–N until now. | 4% |
| That makes N wins in a row. | 3% |
| N–N was your best until now. The CPU is sure of a straight ball: let it curve, or send it off a rail. | 3% |
| N balls went past before you touched them: wait in the middle. | 3% |
| There is somebody better upstairs: try Vs CPU Hard. | 2% |
| N–N was your best until now. N balls missed your paddle by a hair. That is practice. | 2% |
| N of your points came off the end of the paddle. | 1% |
| It slipped away | 1% |
| Back from 0–3 | 1% |
| You led N–N. From the seventh hit on both paddles shrink: go for the point before that. | 1% |
| N–N was your best until now. Running tires the CPU: send the ball to one side, and then to the other. | 1% |
| Move your paddle as you hit: the ball curves, and the CPU doesn't expect that. | 1% |
| You led N–N. The ends of your paddle send the ball off at an angle: use them. | 1% |
| That makes N of N matches against the CPU. | 1% |
| Seven to nothing | 1% |
| Back from 1–4 | 1% |
| Back from 0–4 | 1% |
| N–N was your best until now. From the seventh hit on both paddles shrink: go for the point before that. | 1% |
| High on your paddle the ball goes up, low on it down: aim where nobody is. | 1% |
| N–N was your best until now. The ends of your paddle send the ball off at an angle: use them. | 1% |
| Back from 2–5 | 1% |
| Back from 3–6 | 0% |
| That makes N of NN matches against the CPU. | 0% |
| You led N–N. The CPU is sure of a straight ball: let it curve, or send it off a rail. | 0% |
| Back from 2–6 | 0% |

| Vs CPU Hard | Matches |
| --- | --- |
| The CPU wins | 67% |
| From the seventh hit on both paddles shrink: go for the point before that. | 27% |
| N balls missed your paddle by a hair. That is practice. | 22% |
| A straight ball hardly ever gets past the CPU: let it curve, or send it off a rail. | 16% |
| The match is yours | 10% |
| Closer than ever | 8% |
| The ends of your paddle send the ball off at an angle: use them. | 7% |
| One point short | 6% |
| Your first win against the CPU. | 6% |
| N of your points curved past the paddle. | 5% |
| N–N was your best until now. N balls missed your paddle by a hair. That is practice. | 3% |
| By a single point | 3% |
| Your finest win yet | 3% |
| It was N–N until now. | 3% |
| N–N was your best until now. From the seventh hit on both paddles shrink: go for the point before that. | 2% |
| N–N: the fewer points you leave, the better it counts. | 2% |
| N–N was your best until now. A straight ball hardly ever gets past the CPU: let it curve, or send it off a rail. | 2% |
| It slipped away | 1% |
| You led N–N. N balls missed your paddle by a hair. That is practice. | 1% |
| That makes N wins in a row. | 1% |
| Running tires the CPU: send the ball to one side, and then to the other. | 1% |
| You led N–N. A straight ball hardly ever gets past the CPU: let it curve, or send it off a rail. | 1% |
| You led N–N. From the seventh hit on both paddles shrink: go for the point before that. | 1% |
| Back from 0–3 | 1% |
| N–N was your best until now. Running tires the CPU: send the ball to one side, and then to the other. | 0% |
| Back from 1–5 | 0% |
| Back from 2–5 | 0% |
| N of your points came off the end of the paddle. | 0% |
| N–N was your best until now. The ends of your paddle send the ball off at an angle: use them. | 0% |
| Go back to the middle after every hit: most balls were far out of reach. | 0% |
| Seven to nothing | 0% |
| Nobody in this house plays better than that. | 0% |
| Back from 3–6 | 0% |
| Back from 1–4 | 0% |

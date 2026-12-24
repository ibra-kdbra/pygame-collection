# Marble Garden playtest measurements

Written by `tools/marble_garden_playtest.py`. The players are made up: see the file for how each one sees and leans.

## The courses, going for every gem

40 goes for each player on each course, with arrow keys. Each cell is expert / average / novice. *Time* is what the clock counts: with 1 s off for each gem and 4 s added for each fall.

| Course | Limit | Rolling, s | Home | Time, s | Left on the clock | Two stars or more | Three stars | Falls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 First Lawn | 30 s | 6 / 9 / 15 | 100% / 100% / 100% | 3 / 6 / 12 | 89% / 80% / 60% | 100% / 100% / 55% | 100% / 100% / 55% | 0.0 / 0.0 / 0.0 |
| 2 Hedge Bend | 40 s | 13 / 18 / 28 | 100% / 100% / 92% | 9 / 14 / 24 | 77% / 64% / 39% | 100% / 98% / 20% | 100% / 98% / 18% | 0.0 / 0.0 / 0.0 |
| 3 Pond Hop | 55 s | 10 / 14 / 26 | 100% / 100% / 70% | 6 / 10 / 25 | 90% / 82% / 38% | 100% / 98% / 10% | 100% / 98% / 10% | 0.0 / 0.0 / 1.8 |
| 4 Bumper Alley | 35 s | 8 / 13 / 20 | 100% / 100% / 100% | 4 / 9 / 16 | 88% / 75% / 53% | 100% / 100% / 35% | 100% / 100% / 35% | 0.0 / 0.0 / 0.0 |
| 5 Slope Garden | 55 s | 15 / 20 / 38 | 100% / 100% / 75% | 11 / 16 / 36 | 80% / 71% / 10% | 100% / 72% / 0% | 100% / 72% / 0% | 0.0 / 0.3 / 0.8 |
| 6 Speed Lane | 60 s | 12 / 18 / 32 | 100% / 100% / 78% | 8 / 14 / 36 | 87% / 77% / 29% | 98% / 72% / 2% | 98% / 72% / 2% | 0.0 / 0.2 / 2.1 |
| 7 Gem Orchard | 45 s | 15 / 20 / 35 | 100% / 100% / 100% | 7 / 12 / 28 | 85% / 73% / 37% | 100% / 88% / 0% | 100% / 88% / 0% | 0.0 / 0.1 / 0.3 |
| 8 Checkpoint Run | 65 s | 9 / 14 / 35 | 100% / 100% / 88% | 3 / 8 / 41 | 95% / 88% / 34% | 98% / 72% / 0% | 98% / 72% / 0% | 0.1 / 0.3 / 3.7 |
| 9 Pinball Lawn | 40 s | 13 / 18 / 26 | 100% / 100% / 100% | 9 / 14 / 22 | 78% / 65% / 44% | 100% / 78% / 8% | 100% / 78% / 8% | 0.0 / 0.0 / 0.0 |
| 10 Snail Shell | 75 s | 18 / 25 / 44 | 100% / 100% / 82% | 10 / 17 / 36 | 87% / 77% / 46% | 100% / 92% / 0% | 100% / 92% / 0% | 0.0 / 0.0 / 1.1 |
| 11 Hedge Maze | 40 s | 13 / 18 / 24 | 100% / 100% / 100% | 8 / 13 / 22 | 80% / 68% / 45% | 100% / 90% / 0% | 100% / 90% / 0% | 0.0 / 0.0 / 0.0 |
| 12 Grand Finale | 60 s | 12 / 18 / 34 | 100% / 100% / 75% | 6 / 12 / 30 | 89% / 79% / 38% | 100% / 45% / 0% | 100% / 45% / 0% | 0.0 / 0.0 / 1.8 |

## What it takes to open and to finish the garden

From the shares above: goes until each course is cleared once, goes until each has all its stars, and the time in play that is.

| Player | Goes to clear all twelve | In | Goes to win all 36 stars | In |
| --- | --- | --- | --- | --- |
| expert | 12 | 3 min | 12 | 3 min |
| average | 12 | 5 min | 15 | 6 min |
| novice | 14 | 9 min | none of 40 on 6 courses | only with practice |

## Falls

A fall is put down to a toadstool or a plate if one was touched in the 1.2 s before. *At once* is within 1.5 s of coming back from the fall before.

| Course | Falls | By the player | After a toadstool | After a speed plate | At once | The holes that take most |
| --- | --- | --- | --- | --- | --- | --- |
| 3 Pond Hop | 74 | 100% | 0% | 0% | 1% | (6, 4) 26%, (9, 3) 24%, (12, 4) 14% |
| 5 Slope Garden | 43 | 100% | 0% | 0% | 0% | (13, 7) 93%, (13, 6) 7% |
| 6 Speed Lane | 93 | 52% | 0% | 48% | 0% | (11, 0) 60%, (13, 4) 29%, (11, 8) 11% |
| 7 Gem Orchard | 15 | 100% | 0% | 0% | 0% | (10, 9) 47%, (6, 6) 33%, (6, 2) 20% |
| 8 Checkpoint Run | 164 | 100% | 0% | 0% | 1% | (1, 2) 12%, (14, 4) 10%, (1, 3) 8% |
| 10 Snail Shell | 46 | 100% | 0% | 0% | 0% | (15, 9) 59%, (14, 1) 41% |
| 12 Grand Finale | 72 | 90% | 10% | 0% | 4% | (9, 4) 50%, (15, 6) 17%, (9, 3) 15% |

**Stuck:** the marble stayed within 0.8 of a cell for more than 6 s in 0 of 1440 goes.

## Are the gems worth it?

Straight for the cup against every gem first: the time on the clock, and the stars.

| Course | expert: time, s | second star | average: time, s | second star |
| --- | --- | --- | --- | --- |
| 1 First Lawn | 2 / 3 | 100% / 100% | 4 / 6 | 100% / 100% |
| 2 Hedge Bend | 8 / 9 | 100% / 100% | 9 / 14 | 100% / 98% |
| 3 Pond Hop | 7 / 6 | 100% / 100% | 10 / 10 | 100% / 98% |
| 4 Bumper Alley | 4 / 4 | 100% / 100% | 5 / 9 | 100% / 100% |
| 5 Slope Garden | 11 / 11 | 100% / 100% | 15 / 16 | 100% / 72% |
| 6 Speed Lane | 10 / 8 | 100% / 98% | 13 / 14 | 70% / 72% |
| 7 Gem Orchard | 5 / 7 | 100% / 100% | 7 / 12 | 100% / 88% |
| 8 Checkpoint Run | 7 / 3 | 95% / 98% | 11 / 8 | 10% / 72% |
| 9 Pinball Lawn | 8 / 9 | 100% / 100% | 10 / 14 | 100% / 78% |
| 10 Snail Shell | 13 / 10 | 100% / 100% | 19 / 17 | 5% / 92% |
| 11 Hedge Maze | 11 / 8 | 100% / 100% | 15 / 13 | 20% / 90% |
| 12 Grand Finale | 9 / 6 | 100% / 100% | 13 / 12 | 30% / 45% |

## Keys against a stick

The same players with a stick or a finger, which lean by degrees, going for every gem. Each cell is keys / stick.

| Course | average: home | time, s | novice: home | time, s |
| --- | --- | --- | --- | --- |
| 1 First Lawn | 100% / 100% | 6 / 6 | 100% / 100% | 12 / 11 |
| 2 Hedge Bend | 100% / 100% | 14 / 13 | 92% / 95% | 24 / 21 |
| 3 Pond Hop | 100% / 100% | 10 / 10 | 70% / 100% | 25 / 18 |
| 4 Bumper Alley | 100% / 100% | 9 / 9 | 100% / 100% | 16 / 13 |
| 5 Slope Garden | 100% / 100% | 16 / 15 | 75% / 100% | 36 / 24 |
| 6 Speed Lane | 100% / 100% | 14 / 13 | 78% / 90% | 36 / 20 |
| 7 Gem Orchard | 100% / 100% | 12 / 12 | 100% / 100% | 28 / 25 |
| 8 Checkpoint Run | 100% / 100% | 8 / 8 | 88% / 100% | 41 / 18 |
| 9 Pinball Lawn | 100% / 100% | 14 / 13 | 100% / 100% | 22 / 18 |
| 10 Snail Shell | 100% / 100% | 17 / 17 | 82% / 100% | 36 / 30 |
| 11 Hedge Maze | 100% / 100% | 13 / 13 | 100% / 100% | 22 / 23 |
| 12 Grand Finale | 100% / 100% | 12 / 12 | 75% / 100% | 30 / 22 |

## Time Attack

All twelve in a row; when the clock runs out on one, the run is over.

| Player | Way | Runs | All twelve | Courses cleared | Total | Best total | A run takes | Most go out on |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | every gem | 20 | 100% | 12 | 1.4 min | 1.4 min | 3.1 min | nowhere |
| expert | straight home | 20 | 100% | 12 | 1.6 min | 1.5 min | 2.5 min | nowhere |
| average | every gem | 20 | 100% | 12 | 2.5 min | 2.3 min | 4.2 min | nowhere |
| novice | every gem | 20 | 25% | 4 | 6.4 min | 5.5 min | 3.0 min | 3 Pond Hop 6, 5 Slope Garden 4, 2 Hedge Bend 2 |

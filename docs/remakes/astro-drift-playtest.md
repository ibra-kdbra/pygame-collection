# Astro Drift playtest measurements

Written by `tools/astro_drift_playtest.py`. The players are made up: see the file for how each one sees, thinks and steers.

Three numbers in a cell are one in ten / the middle one / nine in ten.

## Classic

| Player | Runs | Seconds | Wave | Score | Shots that hit | Ships won | Ships lost | First ship lost after, s | Waves without a lost ship | No end |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | 25 | 471 / 629 / 723 | 12 / 16 / 18 | 96.3 k / 135.0 k / 166.6 k | 46% | 8.6 | 11.6 | 90 / 213 / 312 | 60% | 0% |
| average | 50 | 251 / 369 / 497 | 7 / 9 / 11 | 28.4 k / 53.4 k / 77.2 k | 34% | 4.3 | 7.3 | 71 / 136 / 212 | 60% | 0% |
| novice | 100 | 74 / 170 / 254 | 3 / 5 / 7 | 6.1 k / 16.1 k / 28.1 k | 27% | 1.1 | 4.1 | 7 / 50 / 125 | 52% | 0% |

## Zen

| Player | Runs | Wave | Score | Shots that hit | Best multiplier | Time with the highest | Ships lost | First ship lost after, s | Waves without a lost ship |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | 25 | 7 / 7 / 7 | 171.3 k / 188.6 k / 199.7 k | 46% | 10.0 / 10.0 / 10.0 | 45% | 0.2 | 165 / 180 / 180 | 99% |
| average | 50 | 6 / 6 / 6 | 97.7 k / 127.6 k / 141.4 k | 33% | 10.0 / 10.0 / 10.0 | 24% | 0.5 | 68 / 180 / 180 | 93% |
| novice | 100 | 5 / 5 / 5 | 38.0 k / 52.3 k / 82.7 k | 26% | 5.0 / 6.5 / 10.0 | 1% | 3.4 | 9 / 64 / 125 | 56% |

## What takes ships

*Round the edge* is how many of them were hit by something that came round it.

| Player | Mode | Ships | Large rock | Medium rock | Small rock | Large saucer | Small saucer | Failed jump | Round the edge |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Classic | 291 | 0% | 1% | 7% | 1% | 43% | 49% | 0% |
| average | Classic | 364 | 0% | 5% | 24% | 5% | 38% | 29% | 1% |
| novice | Classic | 407 | 4% | 10% | 61% | 9% | 5% | 11% | 3% |
| expert | Zen | 4 | 0% | 0% | 0% | 0% | 0% | 100% | 0% |
| average | Zen | 26 | 8% | 12% | 46% | 0% | 0% | 35% | 0% |
| novice | Zen | 336 | 3% | 14% | 75% | 0% | 0% | 8% | 2% |

## Trophies

How many of the runs win each, and after how many seconds in the middle.

| Player | Mode | First crack | Small target | Clean sweep | Full multiplier |
| --- | --- | --- | --- | --- | --- |
| expert | Classic | 100% (1 s) | 100% (116 s) | 100% (166 s) | - |
| average | Classic | 100% (1 s) | 98% (146 s) | 56% (215 s) | - |
| novice | Classic | 100% (1 s) | 47% (144 s) | 1% (245 s) | - |
| expert | Zen | 100% (1 s) | - | - | 100% (94 s) |
| average | Zen | 100% (1 s) | - | - | 94% (123 s) |
| novice | Zen | 100% (1 s) | - | - | 16% (146 s) |

## Wave by wave

Only waves that were finished, except for the ships. *Hardly anything left* is the time with one or two rocks and no saucer.

| Player | Waves | How many | Seconds | Most rocks | Saucers | Points | Ships lost in one | Ships lost a minute | Hardly anything left |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | 1 | 25 | 16 / 17 / 19 | 7 | 0.0 | 2,330 | 0.00 | 0.0 | 20% |
| expert | 2 to 3 | 50 | 21 / 23 / 27 | 11 | 1.1 | 3,642 | 0.02 | 0.1 | 15% |
| expert | 4 to 6 | 75 | 28 / 33 / 39 | 16 | 2.3 | 6,159 | 0.12 | 0.2 | 9% |
| expert | 7 to 9 | 75 | 39 / 43 / 50 | 22 | 4.1 | 9,850 | 0.52 | 0.7 | 7% |
| expert | 10 to 12 | 72 | 42 / 48 / 55 | 24 | 5.9 | 12,021 | 1.08 | 1.4 | 6% |
| expert | 13 to 15 | 50 | 47 / 53 / 63 | 26 | 7.7 | 13,276 | 1.75 | 2.1 | 6% |
| expert | 16 to 18 | 17 | 51 / 59 / 62 | 25 | 8.6 | 13,980 | 1.96 | 2.6 | 5% |
| average | 1 | 50 | 20 / 24 / 28 | 8 | 0.0 | 2,330 | 0.00 | 0.0 | 18% |
| average | 2 to 3 | 100 | 25 / 31 / 37 | 12 | 1.6 | 3,686 | 0.08 | 0.2 | 10% |
| average | 4 to 6 | 147 | 35 / 42 / 52 | 18 | 2.9 | 5,907 | 0.62 | 0.9 | 9% |
| average | 7 to 9 | 99 | 46 / 56 / 63 | 24 | 5.0 | 9,216 | 1.49 | 1.8 | 7% |
| average | 10 to 12 | 11 | 55 / 66 / 75 | 26 | 7.2 | 12,149 | 2.33 | 3.3 | 8% |
| novice | 1 | 100 | 22 / 28 / 33 | 9 | 0.0 | 2,244 | 0.29 | 0.6 | 17% |
| novice | 2 to 3 | 171 | 29 / 37 / 46 | 13 | 2.0 | 3,449 | 0.68 | 1.2 | 12% |
| novice | 4 to 6 | 110 | 37 / 47 / 58 | 18 | 3.2 | 5,189 | 1.23 | 1.9 | 10% |
| novice | 7 to 9 | 6 | 51 / 57 / 76 | 24 | 5.5 | 7,292 | 1.75 | 3.2 | 9% |

What the waves are like, from wave 4 to wave 12. *Rocks* is how many a wave begins with, *one way* how much they all fly the same way (0 to 1), and *dodging* how much of the time something has to be dodged.

| Player | Wave | How many | Rocks | One way | Most rocks | Dodging | Ships lost a minute |
| --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Field | 75 | 10 | 0.30 | 19 | 3% | 0.7 |
| expert | Stream | 75 | 11 | 0.99 | 20 | 4% | 0.8 |
| expert | Rubble | 75 | 18 | 0.23 | 24 | 4% | 0.9 |
| average | Field | 120 | 10 | 0.30 | 20 | 7% | 1.3 |
| average | Stream | 102 | 10 | 0.99 | 21 | 7% | 1.6 |
| average | Rubble | 85 | 17 | 0.23 | 24 | 8% | 1.8 |
| novice | Field | 90 | 8 | 0.33 | 17 | 5% | 1.6 |
| novice | Stream | 68 | 8 | 0.99 | 18 | 7% | 2.2 |
| novice | Rubble | 34 | 16 | 0.21 | 23 | 7% | 3.1 |

## From a novice (0) to an expert (1), and beyond

Broken off after 1200 seconds.

| Skill | Classic, s | Wave | Score | No end | Zen, score | Zen, ships lost |
| --- | --- | --- | --- | --- | --- | --- |
| 0.0 | 71 / 174 / 279 | 3 / 5 / 7 | 5.7 k / 17.4 k / 31.6 k | 0% | 39.6 k / 52.4 k / 84.7 k | 1 / 4 / 5 |
| 0.2 | 110 / 218 / 340 | 4 / 6 / 8 | 12.4 k / 25.4 k / 39.9 k | 0% | 60.8 k / 73.1 k / 101.4 k | 0 / 2 / 4 |
| 0.4 | 183 / 326 / 422 | 6 / 8 / 10 | 19.0 k / 40.4 k / 61.0 k | 0% | 82.7 k / 109.1 k / 131.6 k | 0 / 1 / 2 |
| 0.6 | 333 / 400 / 453 | 9 / 10 / 11 | 46.5 k / 59.3 k / 79.4 k | 0% | 106.5 k / 136.3 k / 148.4 k | 0 / 0 / 2 |
| 0.8 | 386 / 493 / 614 | 11 / 12 / 15 | 66.6 k / 95.4 k / 126.0 k | 0% | 146.7 k / 151.8 k / 164.5 k | 0 / 0 / 0 |
| 1.0 | 537 / 687 / 749 | 14 / 17 / 18 | 110.8 k / 154.7 k / 172.2 k | 0% | 181.2 k / 188.9 k / 203.2 k | 0 / 0 / 1 |
| 1.3 | 623 / 751 / 907 | 15 / 18 / 21 | 125.0 k / 164.6 k / 203.4 k | 0% | 160.8 k / 179.3 k / 193.8 k | 0 / 0 / 0 |

## Jumps

*Panic*: when there is no way out. *Often*: as soon as something has to be dodged. *Said* is the risk the dial shows, *went wrong* how often it did, and *landed badly* how often the ship was lost within 1.35 seconds of a jump that had gone well. (For the first 0.35 of them nothing can touch it.)

| Player | Habit | Classic, s | Score | Jumps a run | Said | Went wrong | Landed badly |
| --- | --- | --- | --- | --- | --- | --- | --- |
| expert | never | 375 / 452 / 586 | 67.3 k / 93.2 k / 131.5 k | 0.0 | - | - | - |
| expert | panic | 471 / 629 / 723 | 96.3 k / 135.0 k / 166.6 k | 21.6 | 26% | 26% | 3% |
| expert | often | 342 / 430 / 498 | 60.1 k / 81.8 k / 97.7 k | 27.6 | 23% | 23% | 3% |
| average | never | 279 / 340 / 430 | 37.2 k / 48.8 k / 67.2 k | 0.0 | - | - | - |
| average | panic | 251 / 369 / 497 | 28.4 k / 53.4 k / 77.2 k | 10.4 | 21% | 20% | 2% |
| average | often | 170 / 274 / 371 | 18.8 k / 35.0 k / 54.9 k | 22.6 | 19% | 19% | 1% |
| novice | never | 81 / 161 / 264 | 6.2 k / 15.7 k / 27.2 k | 0.0 | - | - | - |
| novice | panic | 74 / 170 / 254 | 6.1 k / 16.1 k / 28.1 k | 2.5 | 17% | 18% | 0% |
| novice | often | 77 / 171 / 273 | 6.7 k / 15.0 k / 27.7 k | 15.3 | 16% | 16% | 0% |

By how many rocks there were, all players together:

| Rocks | Jumps | Said | Went wrong | Landed badly |
| --- | --- | --- | --- | --- |
| 1 to 5 | 712 | 18% | 17% | 2% |
| 6 to 10 | 1119 | 17% | 18% | 1% |
| 11 to 15 | 1148 | 19% | 20% | 1% |
| 16 to 20 | 932 | 22% | 22% | 1% |
| 21 to 30 | 708 | 23% | 23% | 3% |

## Hunting saucers

From wave 3 on, the hunter leaves the last small rock of a wave alone and waits for saucers. (With the mouse, runs are broken off after 2400 seconds.)

| Player | Steers with | Hunts | Classic, s | Wave | Score | Points a minute | Saucers shot down | Ships won | Ships lost a minute | No end |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | mouse | no | 604 / 779 / 1136 | 17 / 21 / 29 | 142.7 k / 201.3 k / 312.3 k | 15,454 | 92 | 12.3 | 1.1 | 0% |
| expert | mouse | yes | 743 / 990 / 1286 | 13 / 18 / 22 | 118.1 k / 204.1 k / 255.4 k | 11,584 | 111 | 11.7 | 0.9 | 0% |
| expert | keys | no | 537 / 687 / 749 | 14 / 17 / 18 | 110.8 k / 154.7 k / 172.2 k | 13,474 | 67 | 9.3 | 1.1 | 0% |
| expert | keys | yes | 704 / 910 / 1128 | 12 / 13 / 16 | 108.1 k / 129.6 k / 174.2 k | 9,190 | 88 | 8.9 | 0.8 | 7% |
| average | keys | no | 252 / 378 / 500 | 7 / 9 / 11 | 28.8 k / 54.1 k / 77.2 k | 8,649 | 25 | 4.3 | 1.2 | 0% |
| average | keys | yes | 341 / 543 / 757 | 6 / 8 / 10 | 28.6 k / 55.8 k / 74.7 k | 5,824 | 39 | 4.3 | 0.8 | 0% |

## A new ship

How many ships a minute are lost, by how long ago the protection ended (and how many that were). The first ship of a run does not count.

| Player | 0 to 0.1 s | 0.1 to 0.7 s | 0.7 to 2 s | 2 to 5 s | 5 to 10 s | after 10 s |
| --- | --- | --- | --- | --- | --- | --- |
| expert | 0.0 (0) | 1.5 (4) | 0.9 (5) | 2.6 (32) | 1.8 (32) | 1.8 (193) |
| average | 11.6 (6) | 3.3 (10) | 1.9 (12) | 2.2 (30) | 1.9 (38) | 1.9 (218) |
| novice | 13.9 (7) | 2.0 (6) | 2.4 (15) | 2.1 (28) | 2.2 (42) | 1.9 (209) |

## Keys or mouse

With the mouse the ship turns nearly twice as fast.

| Player | Mode | Steers with | Seconds | Wave | Score |
| --- | --- | --- | --- | --- | --- |
| expert | Classic | keys | 537 / 687 / 749 | 14 / 17 / 18 | 110.8 k / 154.7 k / 172.2 k |
| expert | Classic | mouse | 604 / 779 / 1073 | 17 / 21 / 28 | 142.7 k / 201.3 k / 292.2 k |
| average | Classic | keys | 252 / 378 / 500 | 7 / 9 / 11 | 28.8 k / 54.1 k / 77.2 k |
| average | Classic | mouse | 298 / 370 / 458 | 9 / 10 / 12 | 44.6 k / 60.3 k / 86.3 k |
| novice | Classic | keys | 71 / 174 / 279 | 3 / 5 / 7 | 5.7 k / 17.4 k / 31.6 k |
| novice | Classic | mouse | 106 / 207 / 290 | 4 / 6 / 8 | 9.5 k / 22.3 k / 34.6 k |
| expert | Zen | keys | 180 | 7 / 7 / 7 | 181.2 k / 188.9 k / 203.2 k |
| expert | Zen | mouse | 180 | 7 / 8 / 8 | 204.7 k / 222.7 k / 232.7 k |
| average | Zen | keys | 180 | 6 / 6 / 6 | 97.7 k / 123.8 k / 143.8 k |
| average | Zen | mouse | 180 | 6 / 7 / 7 | 126.1 k / 151.3 k / 172.5 k |
| novice | Zen | keys | 180 | 5 / 5 / 6 | 39.6 k / 52.4 k / 84.7 k |
| novice | Zen | mouse | 180 | 5 / 5 / 6 | 51.4 k / 70.6 k / 114.6 k |

## Slower and faster computers

The same players on a machine that draws so many pictures a second (below 60, give or take 8%).

| Player | Pictures a second | Classic, s | Score | Shots that hit |
| --- | --- | --- | --- | --- |
| average | 20 | 227 / 334 / 416 | 25.7 k / 44.0 k / 61.3 k | 33% |
| average | 30 | 259 / 355 / 423 | 30.9 k / 48.9 k / 63.1 k | 34% |
| average | 60 | 251 / 369 / 497 | 28.4 k / 53.4 k / 77.2 k | 34% |
| average | 144 | 224 / 367 / 464 | 27.7 k / 55.2 k / 75.2 k | 34% |
| novice | 20 | 80 / 165 / 247 | 6.2 k / 13.8 k / 24.8 k | 26% |
| novice | 30 | 88 / 164 / 268 | 7.4 k / 14.6 k / 26.8 k | 26% |
| novice | 60 | 74 / 170 / 254 | 6.1 k / 16.1 k / 28.1 k | 27% |
| novice | 144 | 72 / 155 / 252 | 5.4 k / 14.5 k / 27.1 k | 27% |

## Daily challenges

Twelve days with the same players. *Between days* is how far the days' averages are apart (one standard deviation), and *within a day* how far runs of the same day are.

| Player | Runs a day | Average score, worst to best day | Between days | Within a day |
| --- | --- | --- | --- | --- |
| average | 6 | 39,685 to 65,552 | 2,390 | 19,008 |
| novice | 12 | 10,419 to 22,264 | 2,162 | 8,261 |

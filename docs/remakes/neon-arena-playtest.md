# Neon Arena playtest measurements

Written by `tools/neon_arena_playtest.py`. The players are made up: see the file for how each one sees, thinks and steers.

Three numbers in a cell are one in ten / the middle one / nine in ten.

## Survival

| Player | Runs | Seconds | Level | Score | Best multiplier | Ships won | Bombs used | First ship lost after, s | No end | Nobody on the field |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | 25 | 472 / 549 / 611 | 11 / 13 / 15 | 2.2 M / 3.6 M / 4.5 M | 40 / 40 / 40 | 3.7 | 17.4 | 293 / 368 / 433 | 0% | 4% |
| average | 50 | 317 / 350 / 400 | 8 / 9 / 10 | 502 k / 892 k / 1.5 M | 21 / 30 / 40 | 3.0 | 7.5 | 126 / 203 / 286 | 0% | 4% |
| novice | 100 | 72 / 116 / 161 | 3 / 4 / 5 | 6 k / 21 k / 56 k | 2 / 5 / 8 | 0.1 | 0.3 | 6 / 36 / 106 | 0% | 4% |

## Waves

| Player | Runs | Seconds | Letters lit | Score | Best multiplier | Ships won | Bombs used | First ship lost after, s | All 20 waves | Nobody on the field |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | 25 | 381 / 385 / 387 | 20 / 20 / 20 | 1.2 M / 1.5 M / 1.6 M | 35 / 40 / 40 | 3.2 | 5.4 | 327 / 384 / 387 | 100% | 22% |
| average | 50 | 385 / 398 / 405 | 19 / 20 / 20 | 856 k / 1.2 M / 1.7 M | 28 / 36 / 40 | 3.4 | 6.6 | 110 / 236 / 350 | 84% | 21% |
| novice | 100 | 84 / 140 / 199 | 5 / 8 / 11 | 13 k / 38 k / 99 k | 3 / 5 / 9 | 0.2 | 0.3 | 27 / 46 / 112 | 0% | 24% |

## What takes ships

| Player | Mode | Ships | Diamond | Pinwheel | Splitter | Piece of a splitter | Snake | Well |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Survival | 168 | 65% | 14% | 2% | 12% | 6% | 0% |
| average | Survival | 301 | 66% | 11% | 5% | 8% | 10% | 0% |
| novice | Survival | 306 | 77% | 14% | 4% | 4% | 1% | 1% |
| expert | Waves | 8 | 38% | 0% | 12% | 50% | 0% | 0% |
| average | Waves | 172 | 69% | 4% | 3% | 16% | 7% | 1% |
| novice | Waves | 318 | 57% | 14% | 8% | 15% | 5% | 1% |

## Trophies

How many of the runs win each, and after how many seconds in the middle.

| Player | Mode | First blast | Gem magnet | Well breaker | Long stand | Wave ten |
| --- | --- | --- | --- | --- | --- | --- |
| expert | Survival | 100% (3 s) | 100% (148 s) | 100% (172 s) | 100% (300 s) | - |
| average | Survival | 100% (3 s) | 100% (96 s) | 96% (168 s) | 90% (300 s) | - |
| novice | Survival | 100% (3 s) | 13% (146 s) | 10% (148 s) | - | - |
| expert | Waves | 100% (3 s) | 100% (107 s) | 100% (63 s) | - | 100% (149 s) |
| average | Waves | 100% (3 s) | 100% (90 s) | 100% (68 s) | - | 100% (158 s) |
| novice | Waves | 100% (3 s) | 16% (137 s) | 95% (74 s) | - | 18% (171 s) |

## From a novice (0) to an expert (1), and beyond

Broken off after 1200 seconds.

| Skill | Survival, s | Score | Best multiplier | No end | Waves done | All 20 |
| --- | --- | --- | --- | --- | --- | --- |
| 0.0 | 71 / 117 / 167 | 6 k / 22 k / 63 k | 5 | 0% | 5 / 8 / 10 | 0% |
| 0.2 | 155 / 232 / 289 | 55 k / 193 k / 398 k | 15 | 0% | 8 / 16 / 20 | 17% |
| 0.4 | 279 / 335 / 369 | 391 k / 706 k / 1.1 M | 27 | 0% | 17 / 19 / 20 | 47% |
| 0.6 | 339 / 417 / 459 | 843 k / 1.7 M / 2.3 M | 39 | 0% | 20 / 20 / 20 | 100% |
| 0.8 | 409 / 463 / 508 | 1.9 M / 2.6 M / 3.0 M | 40 | 0% | 20 / 20 / 20 | 100% |
| 1.0 | 466 / 558 / 608 | 2.1 M / 3.7 M / 4.3 M | 40 | 0% | 20 / 20 / 20 | 100% |
| 1.3 | 637 / 698 / 796 | 5.1 M / 7.4 M / 8.9 M | 40 | 0% | 20 / 20 / 20 | 100% |
| 1.6 | 976 / 1200 / 1200 | 13.4 M / 20.1 M / 21.4 M | 40 | 53% | 20 / 20 / 20 | 100% |

## Smart bombs

*Panic*: when there is no way out. *Early*: as soon as it gets crowded. *Unused* is what was left when a ship was lost.

| Player | Habit | Survival, s | Score | Bombs used | Unused |
| --- | --- | --- | --- | --- | --- |
| average | never | 263 / 299 / 323 | 364 k / 500 k / 750 k | 0.0 | 4.9 |
| average | panic | 299 / 347 / 395 | 489 k / 883 k / 1.5 M | 6.9 | 3.4 |
| average | early | 291 / 377 / 426 | 463 k / 1.0 M / 1.5 M | 10.7 | 2.4 |
| novice | never | 68 / 115 / 164 | 5 k / 23 k / 64 k | 0.0 | 2.4 |
| novice | panic | 71 / 117 / 167 | 6 k / 22 k / 63 k | 0.3 | 2.4 |
| novice | early | 58 / 127 / 181 | 4 k / 25 k / 90 k | 0.6 | 2.2 |

## A new ship

How many ships a minute are lost, by how long ago the protection ended (and how many that were). The first ship of a run does not count.

| Player | 0 to 0.1 s | 0.1 to 0.7 s | 0.7 to 2 s | 2 to 5 s | 5 to 10 s | after 10 s |
| --- | --- | --- | --- | --- | --- | --- |
| expert | 8.4 (2) | 4.4 (6) | 2.5 (7) | 1.5 (9) | 1.0 (9) | 2.5 (110) |
| average | 7.2 (3) | 8.9 (21) | 4.0 (19) | 4.1 (38) | 1.8 (24) | 2.2 (146) |
| novice | 5.9 (2) | 2.0 (4) | 0.9 (4) | 2.5 (23) | 1.6 (21) | 2.0 (152) |

## Aiming with the arrow keys

Eight directions instead of all.

| Player | Aims with | Survival, s | Score |
| --- | --- | --- | --- |
| average | mouse or stick | 299 / 347 / 395 | 489 k / 883 k / 1.5 M |
| average | arrow keys | 227 / 287 / 332 | 208 k / 446 k / 855 k |
| novice | mouse or stick | 71 / 117 / 167 | 6 k / 22 k / 63 k |
| novice | arrow keys | 64 / 103 / 145 | 5 k / 17 k / 44 k |

## Slower and faster computers

The same players on a machine that draws so many pictures a second (below 60, give or take 8%).

| Player | Pictures a second | Survival, s | Score | Shots a second |
| --- | --- | --- | --- | --- |
| average | 20 | 274 / 335 / 367 | 310 k / 745 k / 1.3 M | 8.7 |
| average | 30 | 270 / 317 / 380 | 366 k / 653 k / 981 k | 8.7 |
| average | 60 | 299 / 347 / 395 | 489 k / 883 k / 1.5 M | 8.7 |
| average | 144 | 309 / 354 / 394 | 569 k / 1.0 M / 1.4 M | 8.7 |
| novice | 20 | 54 / 106 / 163 | 3 k / 16 k / 61 k | 8.6 |
| novice | 30 | 63 / 121 / 173 | 5 k / 23 k / 65 k | 8.6 |
| novice | 60 | 71 / 117 / 167 | 6 k / 22 k / 63 k | 8.6 |
| novice | 144 | 74 / 120 / 168 | 5 k / 23 k / 71 k | 8.6 |

## Daily challenges

Twelve days with the same players. *Between days* is how far the days' averages are apart (one standard deviation), and *within a day* how far runs of the same day are.

| Player | Runs a day | Average seconds, worst to best day | Between days, s | Within a day, s |
| --- | --- | --- | --- | --- |
| average | 6 | 327 to 382 | 6 | 37 |
| novice | 12 | 102 to 162 | 13 | 42 |

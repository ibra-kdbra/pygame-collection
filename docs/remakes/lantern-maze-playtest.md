# Lantern Maze playtest measurements

Written by `tools/lantern_maze_playtest.py`. The explorers are made up: see the file for what each one knows.

## What a floor holds

The middle maze of many for each floor. A cell is 3 m. Seconds are at walking pace without a stop, and nobody can walk all halls end to end: dead ends have to be walked twice. Light is for Explorer.

| Floor | Rooms | Shortest way | Walking it | All its halls, end to end | A full lantern | The portal's oil | Crystals | All of them | The nearest |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 6 x 6 | 156 m | 17 s | 24 s | 93 s | 23 s | 5 | 59 s | 6 m |
| 2 | 6 x 6 | 152 m | 17 s | 24 s | 90 s | 23 s | 4 | 49 s | 27 m |
| 3 | 7 x 7 | 201 m | 22 s | 32 s | 88 s | 22 s | 5 | 56 s | 30 m |
| 4 | 7 x 7 | 201 m | 22 s | 32 s | 85 s | 21 s | 5 | 55 s | 30 m |
| 5 | 7 x 7 | 207 m | 23 s | 32 s | 83 s | 21 s | 5 | 53 s | 30 m |
| 6 | 8 x 8 | 246 m | 27 s | 42 s | 81 s | 20 s | 7 | 68 s | 36 m |
| 7 | 8 x 8 | 243 m | 27 s | 43 s | 79 s | 20 s | 7 | 67 s | 30 m |
| 8 | 8 x 8 | 208 m | 23 s | 43 s | 78 s | 19 s | 7 | 65 s | 30 m |
| 9 | 8 x 8 | 159 m | 18 s | 44 s | 74 s | 19 s | 7 | 62 s | 24 m |
| 10 | 9 x 9 | 158 m | 18 s | 56 s | 71 s | 18 s | 9 | 74 s | 24 m |
| 11 | 9 x 9 | 142 m | 16 s | 56 s | 68 s | 17 s | 9 | 71 s | 24 m |
| 12 | 9 x 9 | 117 m | 13 s | 58 s | 65 s | 16 s | 9 | 68 s | 24 m |
| 13 | 9 x 9 | 124 m | 14 s | 58 s | 63 s | 16 s | 9 | 65 s | 24 m |
| 14 | 10 x 10 | 140 m | 16 s | 71 s | 61 s | 15 s | 12 | 81 s | 21 m |
| 15 | 10 x 10 | 136 m | 15 s | 71 s | 58 s | 15 s | 12 | 78 s | 18 m |
| 16 (dark) | 10 x 10 | 135 m | 15 s | 72 s | 56 s | 14 s | 15 | 93 s | 21 m |
| 17 | 10 x 10 | 146 m | 16 s | 71 s | 55 s | 14 s | 12 | 73 s | 24 m |
| 18 | 11 x 11 | 141 m | 16 s | 87 s | 53 s | 13 s | 15 | 87 s | 24 m |
| 19 | 11 x 11 | 135 m | 15 s | 87 s | 51 s | 13 s | 15 | 84 s | 18 m |
| 20 (dark) | 11 x 11 | 154 m | 17 s | 87 s | 50 s | 12 s | 19 | 101 s | 18 m |
| 24 (dark) | 12 x 12 | 164 m | 18 s | 103 s | 44 s | 11 s | 23 | 108 s | 18 m |
| 28 (dark) | 13 x 13 | 188 m | 21 s | 120 s | 40 s | 10 s | 28 | 118 s | 18 m |
| 32 (dark) | 14 x 14 | 212 m | 24 s | 138 s | 37 s | 9 s | 33 | 126 s | 18 m |
| 40 (dark) | 16 x 16 | 273 m | 30 s | 180 s | 31 s | 8 s | 44 | 142 s | 18 m |

## Runs

| Player | Mode | Floor reached | eight in ten | best | Minutes | Score | Over within 60 min |
| --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Explorer | 26 | 23-30 | 31 | 18.3 | 11,580 | 100% |
| expert | Hardcore | 18 | 13-22 | 23 | 11.5 | 5,995 | 100% |
| average | Explorer | 18 | 13-21 | 22 | 15.1 | 6,045 | 100% |
| average | Hardcore | 10 | 8-13 | 16 | 7.4 | 2,360 | 100% |
| novice | Explorer | 8 | 6-10 | 10 | 8.2 | 1,630 | 100% |
| novice | Hardcore | 6 | 5-6 | 7 | 4.8 | 885 | 100% |

How likely a floor is to end the run, for those who reach it:

| Player | Mode | 1-2 | 3-4 | 5-6 | 7-8 | 9-10 | 11-12 | 13-14 | 15-16 | 17-20 | 21-24 | 25-32 | 33-60 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Explorer | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 7% | 35% | - |
| expert | Hardcore | 0% | 0% | 0% | 0% | 0% | 3% | 8% | 7% | 24% | 62% | - | - |
| average | Explorer | 0% | 0% | 0% | 0% | 0% | 5% | 8% | 11% | 32% | - | - | - |
| average | Hardcore | 0% | 0% | 0% | 10% | 23% | 48% | - | - | - | - | - | - |
| novice | Explorer | 0% | 0% | 9% | 35% | 76% | - | - | - | - | - | - | - |
| novice | Hardcore | 0% | 5% | 62% | - | - | - | - | - | - | - | - | - |

Oil left on reaching the portal, in per cent (the middle one, 0 for a run that ended there):

| Player | Mode | 1-2 | 3-4 | 5-6 | 7-8 | 9-10 | 11-12 | 13-14 | 15-16 | 17-20 | 21-24 | 25-32 | 33-60 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Explorer | 91 | 89 | 86 | 86 | 87 | 89 | 85 | 90 | 79 | 57 | 19 | - |
| expert | Hardcore | 89 | 82 | 76 | 71 | 71 | 62 | 58 | 66 | 40 | 0 | - | - |
| average | Explorer | 89 | 83 | 82 | 78 | 75 | 58 | 48 | 54 | 20 | - | - | - |
| average | Hardcore | 86 | 74 | 62 | 37 | 28 | 1 | - | - | - | - | - | - |
| novice | Explorer | 83 | 72 | 50 | 21 | 0 | - | - | - | - | - | - | - |
| novice | Hardcore | 74 | 40 | 0 | - | - | - | - | - | - | - | - | - |

Seconds a floor takes:

| Player | Mode | 1-2 | 3-4 | 5-6 | 7-8 | 9-10 | 11-12 | 13-14 | 15-16 | 17-20 | 21-24 | 25-32 | 33-60 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Explorer | 25 | 34 | 38 | 39 | 39 | 31 | 35 | 32 | 41 | 50 | 50 | - |
| expert | Hardcore | 25 | 34 | 38 | 38 | 41 | 33 | 36 | 31 | 43 | 34 | - | - |
| average | Explorer | 28 | 40 | 46 | 50 | 54 | 51 | 54 | 52 | 58 | - | - | - |
| average | Hardcore | 28 | 42 | 48 | 52 | 43 | 42 | - | - | - | - | - | - |
| novice | Explorer | 40 | 58 | 69 | 72 | 68 | - | - | - | - | - | - | - |
| novice | Hardcore | 41 | 58 | 49 | - | - | - | - | - | - | - | - | - |

| Player | Mode | Portal's oil that finds no room | Crystals taken | Walked, against the shortest way | Portals reached low on oil | So close | One crystal short | Out of oil | Lantern out |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Explorer | 9 of 25 | 50% | 1.6x | 4% | 2% | 62% | 18% | 18% |
| expert | Hardcore | 4 of 22 | 55% | 1.4x | 4% | 18% | 32% | 30% | 20% |
| average | Explorer | 6 of 25 | 60% | 1.8x | 4% | 2% | 45% | 12% | 40% |
| average | Hardcore | 3 of 22 | 65% | 1.4x | 5% | 10% | 40% | 25% | 25% |
| novice | Explorer | 4 of 25 | 72% | 1.5x | 4% | 18% | 38% | 20% | 25% |
| novice | Hardcore | 1 of 22 | 74% | 1.4x | 10% | 20% | 32% | 28% | 20% |

Trophies, by share of runs that earn them:

| Player | Mode | deep_delver | hardcore_dive | crystal_chain | close_call |
| --- | --- | --- | --- | --- | --- |
| expert | Explorer | 100% | 0% | 95% | 8% |
| expert | Hardcore | 0% | 100% | 38% | 8% |
| average | Explorer | 100% | 0% | 18% | 15% |
| average | Hardcore | 0% | 100% | 2% | 5% |
| novice | Explorer | 10% | 0% | 0% | 10% |
| novice | Hardcore | 0% | 50% | 0% | 18% |

## Coming in on the last drop

How often a floor is left again when the lantern was empty at the portal, so that only the portal's own oil is in it:

| Player | Mode | Floor 2 | Floor 4 | Floor 6 | Floor 8 | Floor 10 | Floor 13 | Floor 16 | Floor 20 | Floor 24 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Explorer | 100% | 100% | 98% | 82% | 75% | 80% | 85% | 85% | 40% |
| expert | Hardcore | 100% | 82% | 30% | 38% | 30% | 57% | 48% | 22% | 2% |
| average | Explorer | 100% | 88% | 72% | 68% | 25% | 40% | 32% | 28% | 0% |
| average | Hardcore | 90% | 35% | 0% | 5% | 5% | 10% | 8% | 0% | 0% |
| novice | Explorer | 85% | 25% | 5% | 5% | 0% | 8% | 0% | 0% | 0% |
| novice | Hardcore | 52% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% |

## What the map and the hum are worth

| Player | Mode | With | Floor reached | eight in ten | best | Minutes | Score | Over within 60 min |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Explorer | both | 25 | 22-28 | 29 | 16.7 | 10,665 | 100% |
| expert | Explorer | no map | 25 | 22-28 | 29 | 16.7 | 10,665 | 100% |
| expert | Explorer | deaf to the hum | 23 | 22-27 | 28 | 17.1 | 9,295 | 100% |
| expert | Hardcore | both | 19 | 17-22 | 22 | 12.3 | 6,590 | 100% |
| expert | Hardcore | deaf to the hum | 16 | 12-18 | 19 | 11.8 | 5,100 | 100% |
| average | Explorer | both | 19 | 15-23 | 23 | 15.5 | 6,610 | 100% |
| average | Explorer | no map | 19 | 16-22 | 22 | 16.0 | 6,655 | 100% |
| average | Explorer | deaf to the hum | 18 | 15-22 | 23 | 15.8 | 6,220 | 100% |
| average | Hardcore | both | 10 | 8-13 | 13 | 7.5 | 2,270 | 100% |
| average | Hardcore | deaf to the hum | 10 | 8-13 | 14 | 7.8 | 2,290 | 100% |
| novice | Explorer | both | 8 | 6-10 | 11 | 8.0 | 1,595 | 100% |
| novice | Explorer | no map | 8 | 7-9 | 11 | 8.3 | 1,645 | 100% |
| novice | Explorer | deaf to the hum | 8 | 6-10 | 10 | 7.8 | 1,600 | 100% |
| novice | Hardcore | both | 5 | 3-6 | 8 | 4.4 | 765 | 100% |
| novice | Hardcore | deaf to the hum | 5 | 3-6 | 7 | 4.2 | 740 | 100% |

## Ways to play

| Player | Way | Floor reached | eight in ten | best | Minutes | Score | Over within 60 min | Points a minute |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | as they do | 26 | 23-29 | 32 | 18.1 | 11,285 | 100% | 608 |
| expert | straight for the portal | 22 | 19-26 | 27 | 14.2 | 8,528 | 100% | 603 |
| expert | every crystal first | 24 | 21-27 | 29 | 18.2 | 9,810 | 100% | 537 |
| average | as they do | 18 | 15-21 | 22 | 14.3 | 5,975 | 100% | 388 |
| average | straight for the portal | 12 | 10-16 | 18 | 9.8 | 2,970 | 100% | 325 |
| average | every crystal first | 18 | 13-21 | 22 | 15.0 | 5,845 | 100% | 365 |
| novice | as they do | 8 | 5-10 | 10 | 7.9 | 1,480 | 100% | 183 |
| novice | straight for the portal | 4 | 3-6 | 7 | 4.1 | 540 | 100% | 142 |
| novice | every crystal first | 7 | 6-9 | 10 | 7.9 | 1,350 | 100% | 179 |

## Daily challenges

20 days, each played 8 times by average players: the middle floor of a day is between 14 and 21, and 18 on most. Runs on one day are 2.1 floors apart as a rule, and days 1.9.

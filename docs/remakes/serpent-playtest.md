# Serpent: what made-up players measured

Made by `python tools/serpent_playtest.py --runs 300`. Three numbers beside each other are the run of the worst ten of a hundred, the one in the middle, and the one of the best ten.

## How far they get

| Player | Mode | Fruits | before | Seconds | Points | before | Length |
| --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Classic | 29 / 49 / 75 | 22 / 37 / 61 | 62 / 100 / 153 | 2,509 / 4,670 / 7,162 | 1,632 / 3,336 / 5,665 | 36 / 59 / 89 |
| expert | Wrap | 33 / 62 / 97 | 29 / 51 / 78 | 53 / 95 / 148 | 3,060 / 6,380 / 9,965 | 2,730 / 5,005 / 7,930 | 40 / 74 / 114 |
| expert | Maze | 18 / 37 / 66 | 14 / 28 / 45 | 46 / 80 / 142 | 1,375 / 3,297 / 5,968 | 865 / 2,150 / 4,095 | 23 / 45 / 79 |
| average | Classic | 17 / 32 / 49 | 10 / 24 / 36 | 44 / 72 / 109 | 1,227 / 2,700 / 4,650 | 600 / 1,884 / 3,222 | 22 / 39 / 59 |
| average | Wrap | 23 / 34 / 56 | 19 / 28 / 43 | 42 / 62 / 92 | 2,105 / 3,360 / 5,565 | 1,570 / 2,670 / 4,180 | 29 / 42 / 66 |
| average | Maze | 11 / 24 / 37 | 6 / 16 / 26 | 29 / 61 / 87 | 650 / 1,865 / 3,380 | 160 / 1,030 / 1,955 | 14 / 30 / 46 |
| novice | Classic | 6 / 17 / 27 | 2 / 10 / 21 | 20 / 47 / 72 | 301 / 1,180 / 2,249 | 30 / 610 / 1,544 | 9 / 22 / 34 |
| novice | Wrap | 10 / 20 / 31 | 8 / 18 / 27 | 23 / 43 / 61 | 730 / 1,811 / 2,855 | 605 / 1,440 / 2,550 | 13 / 26 / 38 |
| novice | Maze | 4 / 12 / 24 | 1 / 6 / 12 | 11 / 35 / 63 | 70 / 675 / 1,833 | 10 / 150 / 735 | 6 / 16 / 29 |
| first time | Classic | 2 / 8 / 15 | 1 / 5 / 11 | 8 / 25 / 47 | 30 / 386 / 1,000 | 10 / 110 / 650 | 5 / 11 / 20 |
| first time | Wrap | 7 / 11 / 19 | 7 / 11 / 18 | 19 / 31 / 48 | 329 / 753 / 1,560 | 300 / 695 / 1,405 | 10 / 15 / 24 |
| first time | Maze | 1 / 5 / 11 | 0 / 2 / 6 | 4 / 15 / 34 | 10 / 100 / 595 | 0 / 30 / 200 | 4 / 8 / 15 |

## What ends a run

Of 100 runs. *A way was open*: turning would have saved it.

| Player | Mode | Edge | before | Pot | before | Itself | before | A way was open | before |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Classic | 12% | 38% | 0% | 0% | 88% | 62% | 45% | 71% |
| expert | Wrap | 0% | 0% | 0% | 0% | 100% | 100% | 49% | 70% |
| expert | Maze | 9% | 18% | 37% | 45% | 54% | 37% | 65% | 84% |
| average | Classic | 19% | 60% | 0% | 0% | 81% | 40% | 60% | 91% |
| average | Wrap | 0% | 0% | 0% | 0% | 100% | 100% | 58% | 85% |
| average | Maze | 11% | 29% | 52% | 54% | 38% | 16% | 76% | 94% |
| novice | Classic | 35% | 69% | 0% | 0% | 65% | 31% | 72% | 96% |
| novice | Wrap | 0% | 0% | 0% | 0% | 100% | 100% | 67% | 87% |
| novice | Maze | 22% | 36% | 46% | 55% | 32% | 9% | 83% | 98% |
| first time | Classic | 59% | 79% | 0% | 0% | 41% | 21% | 88% | 98% |
| first time | Wrap | 0% | 0% | 0% | 0% | 100% | 100% | 69% | 90% |
| first time | Maze | 34% | 44% | 56% | 53% | 10% | 3% | 96% | 100% |

## How hard each speed is

Of 100 fruits that somebody reaches at this speed, at how many the run ends before the next. The last column is from the 32nd fruit on.

| Player | Mode | Speed 1 | Speed 2 | Speed 3 | Speed 4 | Speed 5 | Speed 6 | Speed 7 | Speed 8 | 32nd on |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Classic | 0.0 | 0.0 | 0.1 | 0.1 | 0.3 | 0.7 | 1.1 | 1.6 | 4.2 |
| expert | Wrap | 0.0 | 0.0 | 0.1 | 0.1 | 0.2 | 0.2 | 0.9 | 1.1 | 2.8 |
| expert | Maze | 0.0 | 0.3 | 0.7 | 1.1 | 0.9 | 2.4 | 1.4 | 3.1 | 5.7 |
| average | Classic | 0.3 | 0.3 | 0.5 | 1.0 | 1.6 | 2.0 | 4.2 | 6.6 | 8.2 |
| average | Wrap | 0.0 | 0.0 | 0.2 | 0.3 | 0.9 | 1.5 | 4.1 | 5.7 | 7.4 |
| average | Maze | 0.7 | 0.6 | 2.2 | 2.0 | 3.8 | 7.0 | 6.5 | 11.8 | 14.8 |
| novice | Classic | 0.7 | 2.7 | 4.0 | 5.8 | 8.0 | 14.4 | 18.4 | 17.0 | 16.5 |
| novice | Wrap | 0.0 | 1.0 | 2.4 | 4.8 | 6.8 | 12.8 | 11.1 | 19.2 | 23.2 |
| novice | Maze | 2.3 | 5.1 | 8.7 | 11.4 | 13.6 | 12.4 | 15.8 | - | - |
| first time | Classic | 4.6 | 10.4 | 15.6 | 21.8 | 27.3 | - | - | - | - |
| first time | Wrap | 0.0 | 3.8 | 13.3 | 16.1 | 20.5 | 32.4 | - | - | - |
| first time | Maze | 10.7 | 20.7 | 22.7 | 29.0 | - | - | - | - | - |

## Corners

Of 100 corners, how many are turned one cell too late or too early.

| Player | Mode | Too late | Too early |
| --- | --- | --- | --- |
| expert | Classic | 2.9 | 2.2 |
| expert | Wrap | 3.5 | 2.6 |
| expert | Maze | 2.5 | 2.0 |
| average | Classic | 10.7 | 3.1 |
| average | Wrap | 12.4 | 3.2 |
| average | Maze | 7.8 | 2.1 |
| novice | Classic | 20.8 | 2.3 |
| novice | Wrap | 23.2 | 2.3 |
| novice | Maze | 17.2 | 1.7 |
| first time | Classic | 31.9 | 2.3 |
| first time | Wrap | 36.2 | 2.5 |
| first time | Maze | 27.7 | 1.7 |

## Trophies

Of 100 runs in the mode that they belong to (the first three in Classic).

| Player | First bite | Golden touch | Hot streak | Long and strong | before | Maze runner | before |
| --- | --- | --- | --- | --- | --- | --- | --- |
| expert | 100% | 100% | 100% | 89% | 74% | 93% | 89% |
| average | 100% | 98% | 98% | 56% | 25% | 83% | 57% |
| novice | 100% | 91% | 89% | 7% | 1% | 36% | 6% |
| first time | 100% | 68% | 56% | 0% | 0% | 3% | 0% |

## Where the points come from

| Player | Golden fruit's share of all points | Golden fruits in a run | that faded | Snails in a run |
| --- | --- | --- | --- | --- |
| expert | 58% | 7.2 | 0.01 | 2.3 |
| average | 57% | 4.6 | 0.00 | 1.4 |
| novice | 56% | 2.2 | 0.00 | 0.5 |
| first time | 54% | 0.9 | 0.00 | 0.1 |

## A moment before something deadly

Fruits in Classic, by how many seconds it waits.

| Player | 0.00 s | 0.04 s | 0.08 s | 0.12 s |
| --- | --- | --- | --- | --- |
| expert | 23 / 38 / 64 | 29 / 45 / 71 | 29 / 48 / 73 | 30 / 49 / 77 |
| average | 10 / 24 / 38 | 17 / 30 / 49 | 18 / 33 / 51 | 20 / 34 / 58 |
| novice | 2 / 9 / 20 | 6 / 16 / 24 | 7 / 17 / 27 | 9 / 19 / 28 |
| first time | 1 / 5 / 11 | 2 / 7 / 13 | 3 / 8 / 15 | 3 / 9 / 17 |

## A turn that still counts after the corner (not in the game)

Fruits, and how many of 100 corners are turned too early then.

| Player | Mode | 0.00 s | 0.02 s | 0.03 s | 0.05 s |
| --- | --- | --- | --- | --- | --- |
| expert | Classic | 28 / 48 / 73 (2.2) | 28 / 44 / 67 (8.1) | 24 / 37 / 58 (13.0) | 17 / 29 / 48 (24.8) |
| expert | Wrap | 33 / 61 / 99 (2.5) | 33 / 62 / 86 (9.0) | 31 / 50 / 86 (15.9) | 21 / 46 / 72 (30.8) |
| average | Classic | 22 / 33 / 50 (3.1) | 16 / 31 / 54 (6.9) | 18 / 29 / 44 (10.3) | 13 / 25 / 36 (16.5) |
| average | Wrap | 25 / 35 / 54 (3.3) | 25 / 38 / 58 (8.4) | 23 / 37 / 55 (12.3) | 21 / 33 / 47 (21.7) |
| novice | Classic | 8 / 16 / 27 (1.9) | 9 / 20 / 29 (4.9) | 9 / 21 / 30 (6.4) | 7 / 18 / 27 (10.3) |
| novice | Wrap | 8 / 18 / 29 (2.5) | 12 / 23 / 33 (5.3) | 14 / 24 / 33 (7.6) | 15 / 25 / 32 (14.8) |
| first time | Classic | 3 / 7 / 14 (2.6) | 3 / 9 / 14 (4.4) | 2 / 9 / 17 (5.9) | 2 / 7 / 15 (7.2) |
| first time | Wrap | 7 / 11 / 20 (2.7) | 7 / 13 / 21 (4.4) | 7 / 13 / 20 (6.2) | 9 / 16 / 24 (10.5) |

## A wrong key

| Player | Wrong keys in 100 corners | Fruits, if it can be taken back | if not |
| --- | --- | --- | --- |
| expert | 0.2 | 29 / 48 / 73 | 27 / 46 / 73 |
| average | 0.6 | 18 / 33 / 51 | 18 / 33 / 52 |
| novice | 1.3 | 7 / 17 / 27 | 7 / 17 / 27 |
| first time | 2.7 | 3 / 8 / 15 | 3 / 8 / 15 |

## Two keys at once

Two fingers roll over two keys to turn round. Of 100 times, how often both were heard.

| Between the keys | Pictures a second | In the order they come | As it was |
| --- | --- | --- | --- |
| 20 ms | 30 | 100 | 81 |
| 20 ms | 60 | 100 | 98 |
| 20 ms | 144 | 100 | 100 |
| 35 ms | 30 | 100 | 96 |
| 35 ms | 60 | 100 | 100 |
| 35 ms | 144 | 100 | 100 |
| 50 ms | 30 | 100 | 100 |
| 50 ms | 60 | 100 | 100 |
| 50 ms | 144 | 100 | 100 |

## The snail

How many streaks broke while it was slow, for every 100 snails.

| Player | Everything is slow | Points | Only the serpent was | Points |
| --- | --- | --- | --- | --- |
| expert | 16 | 4,628 | 54 | 4,459 |
| average | 24 | 2,978 | 62 | 2,847 |
| novice | 43 | 1,174 | 79 | 1,139 |
| first time | 56 | 440 | 83 | 433 |

## Keys, fingers and the mouse

Fruits in Classic.

| By | expert | average | novice | first time |
| --- | --- | --- | --- | --- |
| keys | 29 / 49 / 75 | 22 / 34 / 55 | 8 / 17 / 27 | 3 / 7 / 14 |
| swipes | 31 / 49 / 77 | 15 / 28 / 43 | 5 / 13 / 23 | 1 / 7 / 11 |
| taps | 16 / 36 / 62 | 8 / 18 / 31 | 4 / 10 / 18 | 1 / 6 / 10 |
| mouse | 18 / 34 / 57 | 11 / 22 / 31 | 5 / 13 / 22 | 2 / 7 / 15 |
| taps, as it was | 10 / 28 / 51 | 6 / 14 / 23 | 2 / 7 / 11 | 0 / 3 / 8 |
| mouse, as it was | 18 / 32 / 55 | 6 / 16 / 30 | 2 / 8 / 13 | 0 / 3 / 9 |
| swipes of 24 pixels | 28 / 47 / 73 | 15 / 29 / 46 | 6 / 14 / 24 | 1 / 7 / 12 |
| swipes of 16 pixels | 28 / 48 / 76 | 17 / 30 / 47 | 6 / 14 / 23 | 2 / 7 / 14 |

## After a pause

Of 100 runs that were paused once, how many ended within two seconds after it.

| Player | It waits for you | It goes on at once |
| --- | --- | --- |
| expert | 2% | 4% |
| average | 2% | 12% |
| novice | 8% | 16% |
| first time | 5% | 20% |

## Pictures a second

Fruits in Classic.

| Player | 30 | 60 | 144 |
| --- | --- | --- | --- |
| expert | 25 / 41 / 64 | 29 / 48 / 73 | 29 / 57 / 77 |
| average | 17 / 29 / 47 | 18 / 33 / 51 | 19 / 31 / 56 |
| novice | 7 / 18 / 30 | 7 / 17 / 27 | 6 / 16 / 28 |
| first time | 3 / 9 / 16 | 3 / 8 / 15 | 3 / 9 / 16 |

## When the pots change places

Of 100 fruits that somebody reaches between two changes, at how many the run ends.

| Player | Rule | 0 to 4 | 5 to 9 | 10 to 14 | 15 to 19 | 20 to 24 | 25 to 29 | 30 on |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | now | 0.1 | 0.3 | 1.2 | 0.8 | 2.4 | 1.7 | 5.5 |
| expert | old pots stay | 0.1 | 0.3 | 1.0 | 1.0 | 3.0 | 3.3 | 6.0 |
| expert | old fifth set | 0.1 | 0.3 | 1.2 | 0.8 | 2.6 | 1.7 | 5.5 |
| expert | both as before | 0.1 | 0.3 | 1.0 | 1.0 | 4.0 | 3.3 | 6.6 |
| average | now | 0.5 | 1.2 | 2.0 | 3.7 | 7.3 | 8.1 | 13.7 |
| average | old pots stay | 0.5 | 1.2 | 2.4 | 3.1 | 8.4 | 7.8 | 17.1 |
| average | old fifth set | 0.5 | 1.2 | 2.0 | 3.7 | 9.7 | 7.8 | 15.0 |
| average | both as before | 0.5 | 1.2 | 2.4 | 3.1 | 10.5 | 9.9 | 11.4 |
| novice | now | 2.7 | 7.0 | 9.4 | 13.2 | 13.0 | 18.3 | - |
| novice | old pots stay | 2.7 | 7.7 | 11.4 | 15.6 | 20.1 | - | - |
| novice | old fifth set | 2.7 | 7.0 | 9.4 | 13.2 | 19.1 | - | - |
| novice | both as before | 2.7 | 7.7 | 11.4 | 15.6 | 19.1 | - | - |

## The same with a real keyboard

28 of 28 runs came out the same, to the last point, when they were played through the whole program with the events of a real keyboard.

# Flutter playtest report

Made by `python tools/flutter_playtest.py`: made-up players on the game's own rules, 80 runs behind each number.

| Mode | Player | Gates, first go | Gates after twenty goes (half of them between) | Seconds | Over within 3 gates | Flights until the first night | Still flying after 240 s |
|---|---|---|---|---|---|---|---|
| Normal | master | 61 | 120 (98–151) | 150 | 0% of first goes, 0% later | 1 | 6% |
| Normal | expert | 26 | 52 (32–72) | 74 | 0% of first goes, 0% later | 1 | 0% |
| Normal | average | 14 | 21 (16–29) | 35 | 5% of first goes, 1% later | 2 | 0% |
| Normal | beginner | 7 | 14 (11–18) | 25 | 29% of first goes, 4% later | 3 | 0% |
| Hard | master | 40 | 81 (64–100) | 96 | 0% of first goes, 0% later | 1 | 0% |
| Hard | expert | 18 | 38 (28–46) | 51 | 0% of first goes, 0% later | 2 | 0% |
| Hard | average | 7 | 17 (13–23) | 27 | 19% of first goes, 0% later | 3 | 0% |
| Hard | beginner | 3 | 10 (7–14) | 16 | 56% of first goes, 10% later | 4 | 0% |

What ends a run (after twenty goes):

| Mode | Player | Too high | Too low | Water | At a moving gate | In a gust | A gate much lower than the last | much higher |
|---|---|---|---|---|---|---|---|---|
| Normal | master | 16% | 84% | 0% | 61% | 28% | 7% | 5% |
| Normal | expert | 51% | 49% | 0% | 62% | 25% | 28% | 9% |
| Normal | average | 55% | 45% | 0% | 40% | 5% | 21% | 1% |
| Normal | beginner | 38% | 56% | 6% | 14% | 1% | 19% | 1% |
| Hard | master | 40% | 60% | 0% | 68% | 42% | 5% | 2% |
| Hard | expert | 65% | 35% | 0% | 61% | 34% | 38% | 1% |
| Hard | average | 65% | 35% | 0% | 49% | 18% | 19% | 9% |
| Hard | beginner | 38% | 60% | 2% | 18% | 5% | 16% | 4% |

Of a hundred who get to these gates, how many fall at each one:

| Mode | Player | 1–5 | 6–14 | 15–22 | 23–30 | 31–45 | 46–60 | 61–90 |
|---|---|---|---|---|---|---|---|---|
| Normal | master | 0.0 | 0.0 | 0.3 | 0.0 | 0.4 | 0.1 | 0.4 |
| Normal | expert | 0.0 | 0.3 | 0.8 | 1.6 | 2.0 | 2.0 | 5.0 |
| Normal | average | 0.5 | 1.6 | 7.2 | 6.8 | 14.0 |  |  |
| Normal | beginner | 0.8 | 6.0 | 13.5 | 16.9 |  |  |  |
| Hard | master | 0.0 | 0.1 | 0.0 | 0.2 | 0.4 | 0.9 | 2.7 |
| Hard | expert | 0.0 | 0.4 | 1.5 | 2.1 | 5.5 | 10.8 |  |
| Hard | average | 0.0 | 3.2 | 10.6 | 13.8 |  |  |  |
| Hard | beginner | 2.9 | 11.2 | 32.8 |  |  |  |  |

Gates in the middle of all runs:

| Mode | Player | Seeing as far as the old field | Seeing as far as the engine's window |
|---|---|---|---|
| Normal | master | 118 | 120 |
| Normal | expert | 52 | 52 |
| Normal | average | 23 | 21 |
| Normal | beginner | 14 | 14 |
| Hard | master | 80 | 81 |
| Hard | expert | 39 | 38 |
| Hard | average | 18 | 17 |
| Hard | beginner | 10 | 10 |

An average player at 30 pictures a second: 22 gates in Normal, 16 gates in Hard.

| Mode | Runs checked | Gates nobody could pass | Fewest heights ever left |
|---|---|---|---|
| Normal | 8 of 200 s, 1336 gates | 0 | 103, at gate 102 |
| Hard | 8 of 200 s, 1512 gates | 0 | 88, at gate 114 |

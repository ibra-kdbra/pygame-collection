# Hex Pulse playtest report

Made by `python tools/hex_pulse_playtest.py`: made-up players on the game's own rules, 60 runs behind each number.

| Mode | Player | First go, s | After twenty goes, s (half of them between) | Places | Close calls | Ice broken | Over in 10 s | Still flying after 400 s |
|---|---|---|---|---|---|---|---|---|
| Normal | master | 171 | 247 (176–320) | 17 | 0 | 0.1 | 0% of first goes, 0% later | 7% |
| Normal | expert | 120 | 173 (156–206) | 12 | 3 | 0.7 | 0% of first goes, 0% later | 0% |
| Normal | average | 68 | 91 (76–114) | 6 | 0 | 0.2 | 3% of first goes, 2% later | 0% |
| Normal | beginner | 22 | 53 (26–62) | 4 | 1 | 0.1 | 15% of first goes, 7% later | 0% |
| Hard | master | 172 | 227 (160–336) | 17 | 0 | 0.0 | 0% of first goes, 0% later | 10% |
| Hard | expert | 110 | 160 (131–203) | 12 | 2 | 0.3 | 0% of first goes, 0% later | 0% |
| Hard | average | 49 | 73 (47–90) | 5 | 0 | 0.3 | 5% of first goes, 3% later | 0% |
| Hard | beginner | 8 | 23 (10–39) | 2 | 0 | 0.3 | 63% of first goes, 25% later | 0% |
| Hyper | master | 159 | 212 (193–272) | 17 | 0 | 0.0 | 0% of first goes, 0% later | 5% |
| Hyper | expert | 84 | 152 (119–188) | 12 | 1 | 0.4 | 0% of first goes, 0% later | 0% |
| Hyper | average | 22 | 36 (20–71) | 3 | 0 | 0.4 | 23% of first goes, 8% later | 0% |
| Hyper | beginner | 5 | 9 (7–11) | 1 | 0 | 0.0 | 95% of first goes, 60% later | 0% |

What ends a run (after twenty goes): the way out was so many sides away when the wall before was past, and what went wrong.

| Mode | Player | 0 | 1 | 2 | 3 | Wrong way at first | Not there in time | Not well placed |
|---|---|---|---|---|---|---|---|---|
| Normal | master | 0% | 79% | 21% | 0% | 7% | 93% | 0% |
| Normal | expert | 2% | 75% | 22% | 2% | 13% | 87% | 0% |
| Normal | average | 0% | 90% | 5% | 5% | 35% | 63% | 2% |
| Normal | beginner | 18% | 55% | 20% | 7% | 50% | 48% | 2% |
| Hard | master | 0% | 93% | 7% | 0% | 0% | 100% | 0% |
| Hard | expert | 0% | 88% | 12% | 0% | 8% | 92% | 0% |
| Hard | average | 0% | 75% | 23% | 2% | 38% | 60% | 2% |
| Hard | beginner | 5% | 72% | 18% | 5% | 63% | 35% | 2% |
| Hyper | master | 0% | 95% | 5% | 0% | 7% | 93% | 0% |
| Hyper | expert | 2% | 82% | 15% | 2% | 12% | 88% | 0% |
| Hyper | average | 3% | 70% | 22% | 5% | 45% | 53% | 2% |
| Hyper | beginner | 3% | 80% | 15% | 2% | 20% | 77% | 3% |

Ends for every minute flown in a place, over all runs of average players and beginners:

| Mode | Player | Lacquer Hall | Clockwork | Under the Ice | Foundry | Above the Clouds | First 3 s of a place | The rest of it |
|---|---|---|---|---|---|---|---|---|
| Normal | average | 0.9 | 0.6 | 0.5 | 0.5 | 0.6 | 0.5 | 0.7 |
| Normal | beginner | 0.9 | 2.1 | 0.8 | 3.9 | 7.6 | 1.4 | 1.8 |
| Hard | average | 1.2 | 0.9 | 0.8 | 0.7 | 0.8 | 0.6 | 1.0 |
| Hard | beginner | 3.6 | 2.3 | 3.4 | 4.7 | 10.2 | 1.7 | 4.0 |
| Hyper | average | 2.1 | 1.3 | 1.2 | 1.0 | 0.9 | 0.7 | 1.5 |
| Hyper | beginner | 8.5 | 2.6 | 3.5 | 13.7 | 0.0 | 5.1 | 10.2 |

How long an average player lasts when a run begins in each place, in seconds:

| Mode | Lacquer Hall | Clockwork | Under the Ice | Foundry | Above the Clouds | From the first, at 30 pictures a second |
|---|---|---|---|---|---|---|
| Normal | 91 | 92 | 106 | 99 | 98 | 90 |
| Hard | 73 | 67 | 61 | 53 | 76 | 71 |
| Hyper | 36 | 50 | 46 | 35 | 35 | 33 |

| Mode | Runs checked | Walls nobody could pass | Least of the circle ever left to a perfect player |
|---|---|---|---|
| Normal | 10 of 330 s | 0 | 14.2%, 2 s in |
| Hard | 10 of 330 s | 0 | 14.2%, 1 s in |
| Hyper | 10 of 330 s | 0 | 14.2%, 1 s in |

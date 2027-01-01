# Four Up playtest report

Made by `python tools/four_up_playtest.py`: made-up players in the real game, 100 matches behind each row against the CPU and 60 against the hard one.

| Against | Player | Matches won | Rounds won | when they begin | when it begins | Drawn | Minutes | Discs in a round | Your turn | CPU's turn |
|---|---|---|---|---|---|---|---|---|---|---|
| Vs CPU | master | 100% | 95% | 97% | 91% | 2% | 4.9 | 22 | 71% | 9% |
| Vs CPU | expert | 100% | 81% | 82% | 79% | 7% | 6.4 | 28 | 69% | 10% |
| Vs CPU | good | 94% | 66% | 72% | 58% | 5% | 7.1 | 27 | 66% | 11% |
| Vs CPU | average | 72% | 54% | 62% | 44% | 5% | 6.3 | 25 | 59% | 14% |
| Vs CPU | beginner | 3% | 23% | 26% | 19% | 0% | 3.2 | 18 | 51% | 15% |
| Vs CPU Hard | master | 88% | 59% | 60% | 59% | 16% | 12.8 | 37 | 65% | 18% |
| Vs CPU Hard | expert | 8% | 21% | 19% | 23% | 8% | 9.0 | 36 | 62% | 20% |
| Vs CPU Hard | good | 2% | 8% | 8% | 9% | 3% | 5.5 | 29 | 58% | 21% |
| Vs CPU Hard | average | 0% | 2% | 2% | 3% | 1% | 4.0 | 22 | 51% | 24% |
| Vs CPU Hard | beginner | 0% | 0% | 0% | 0% | 0% | 2.3 | 14 | 43% | 26% |

Why rounds were lost (see `logic.turning`), how different rounds are, and trophies:

| Against | Player | Own four missed | Not stopped | Let in on top | Nothing helped | The same round twice | Four in a line | Quick four | Match winner | Clean sweep |
|---|---|---|---|---|---|---|---|---|---|---|
| Vs CPU | master | 0% | 0% | 0% | 100% | 2% | 100% | 32% | 100% | 90% |
| Vs CPU | expert | 0% | 0% | 0% | 100% | 0% | 100% | 28% | 100% | 61% |
| Vs CPU | good | 0% | 2% | 8% | 91% | 0% | 100% | 28% | 94% | 19% |
| Vs CPU | average | 0% | 6% | 9% | 86% | 0% | 100% | 23% | 72% | 3% |
| Vs CPU | beginner | 1% | 43% | 15% | 41% | 0% | 70% | 13% | 3% | 0% |
| Vs CPU Hard | master | 0% | 0% | 0% | 100% | 1% | 98% | 0% | 88% | 30% |
| Vs CPU Hard | expert | 0% | 0% | 2% | 98% | 0% | 52% | 0% | 8% | 0% |
| Vs CPU Hard | good | 0% | 1% | 3% | 96% | 0% | 22% | 0% | 2% | 0% |
| Vs CPU Hard | average | 0% | 5% | 5% | 90% | 0% | 5% | 0% | 0% | 0% |
| Vs CPU Hard | beginner | 0% | 21% | 16% | 64% | 3% | 0% | 0% | 0% | 0% |

# Codebase Audit (legacy collection)

This audit covers the repository as it stood before the Arcadium rewrite. It
explains why the old games were replaced instead of patched.

## Inventory

| Legacy folder | Toolkit | Python LOC | Notes |
|---|---|---:|---|
| Aeroblasters | pygame | 704 | Vertical shooter, mobile-first layout |
| Arc Dash | pygame | 570 | Hypercasual, tap to dash at dots |
| Bounce | pygame | 1077 | Ball platformer, `pickle` levels |
| Car Racing 2d | pygame | 577 | Built for pydroid3, broken on desktop |
| Connected | pygame | 495 | Hypercasual lane flipper |
| Dino | pygame | 480 | Endless runner with cheat codes |
| Dodgy Walls | pygame | 419 | Hypercasual wall dodger |
| Dots & Boxes | pygame | 229 | Two players only, no computer opponent |
| Flappy Bird | pygame | 312 | Trademarked name, mobile-only |
| GhostBusters | pygame | 1319 | Trademarked name, `pickle` levels |
| Hangman | pygame | 261 | Word list file |
| Hex Dash | pygame | 425 | README describes a different game |
| HyperTile Dash | pygame | 666 | Hypercasual tile hopper |
| Jungle Dash | pygame | 1015 | Platformer, `pickle` levels |
| Level Designer | pygame | 467 | Stand-alone editor, `pickle` output |
| Memory Puzzle | pygame | 414 | Fruit card matching |
| MineSweeper | tkinter | 328 | Trademark-adjacent name |
| Piano Tiles | pygame | 213 | Trademarked name, needs audio files |
| Picture Sliding Puzzle | tkinter | 321 | 15-puzzle |
| Pong | turtle | 167 | Two players only |
| Qircle Rush | pygame | 531 | Hypercasual circle runner |
| Rock Paper Scissor | tkinter | 290 | Random opponent |
| Rotate Dash | pygame | 561 | Hypercasual rotation game |
| Snake | pygame | 581 | Levels as `pickle` |
| SpriteSheet Cutter | tkinter + Pillow | 639 | Utility |
| Tetris | pygame | 271 | Trademarked name |
| Tic Tac Toe | tkinter | 232 | README copied from another game |
| Zelda-2d | pygame | 1093 | Trademarked name, tutorial-derived |

About 12,000 lines of Python and 106 MB of binary assets (1,057 PNG images,
~180 audio files, 51 font files).

## Findings

### 1. Provenance and licensing (blocking)

- The repository had **no license file**, so nothing in it was clearly
  redistributable.
- Most games match a third-party public collection (one README even links to
  it), and the action RPG follows a public video tutorial.
- Images, sounds and fonts came from many outside packs with mixed or unknown
  terms; the old `Resources/` notes only listed where they were found.
- Several titles use **trademarked names** (Tetris, Flappy Bird, Zelda,
  GhostBusters, Piano Tiles, and the Nokia "Bounce").

**Decision:** rewrite every game from scratch with original code, original
names, procedurally drawn graphics, synthesized audio and a custom title
typeface. The legacy folders are removed once their replacements ship (they
remain in git history).

### 2. Security

- `pickle.load()` is used for level files in Bounce, Jungle Dash, GhostBusters,
  Snake and the Level Designer. Unpickling a crafted file **executes arbitrary
  code**. Replaced by size-limited, schema-validated JSON.
- Level paths were built with f-strings from user-controlled numbers with no
  validation. Replaced by validated slot names inside the save directory.

### 3. Correctness and UX defects

- The README advertised an *Asteroids* game that did not exist.
- `Tic Tac Toe/README.md` was a copy of the *Connected* README.
- Car Racing, Flappy Bird and Aeroblasters were laid out for a phone held in
  portrait and broke on desktop resolutions.
- Each game used its own window size, fonts, controls, pause behaviour (most
  had none) and quit flow. There was no shared menu, settings, or score saving
  for most games.
- Fixed-size windows with no scaling, no fullscreen, no gamepad support and no
  keyboard navigation of menus.
- Frame-rate-dependent movement (speed per frame instead of per second) in most
  games, so they ran faster or slower depending on the machine.

### 4. Performance

- Images were reloaded or rescaled inside game loops in several places.
- Text was re-rendered every frame with fresh `Font` objects.
- Large unconverted PNG surfaces were blitted every frame (`convert()` missing).

## Outcome

See [`ROADMAP.md`](../ROADMAP.md) for the phased plan and
[`docs/GAMES.md`](GAMES.md) for the mapping from each legacy game to its
rewrite.

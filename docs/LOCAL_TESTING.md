# Local testing guide: the engine build on real hardware

This guide is for checking Arcadium on a real Windows or Linux desktop with a
real graphics card. Development happens on a machine with no GPU and no
display, where everything is tested offscreen with a software OpenGL renderer
(Mesa llvmpipe). What only a real computer can show:

- whether the window, fullscreen, high-DPI scaling and vsync behave;
- how the launcher and games look and feel at full speed;
- frame rates on real GPUs;
- gamepads, audio, and the driver differences between vendors.

**This pass is for running, playing and reporting, not for changing code.**
Record findings in the report format at the end; fixes are made in the main
development line so every change stays in one place. Anything committed from
this machine must be authored as `ibra-kdbra <git-repo-develop@outlook.com>`,
with no co-author or tool attribution lines in commits, comments or issues.

## 1. What is being tested

The branch `main` (same content as `arcadium`) contains:

| Area | What it is | Where |
|---|---|---|
| Engine window and frame | OpenGL 4.3 window at native resolution, HDR frame, bloom, filmic tone mapping | `arcadium/engine/window.py`, `frame.py` |
| 2D kit | GPU shapes and text, textures, sprite atlases, GPU particles, lit 2D scenes with soft shadows | `engine/canvas.py`, `text.py`, `textures.py`, `atlas.py`, `particles.py`, `lights2d.py` |
| 3D kit | PBR renderer, sky lighting, cascaded shadows, ambient occlusion, fog, glTF and HDR loading | `engine/renderer3d.py`, `environment.py`, `mesh.py`, `material.py`, `gltf.py`, `hdr.py` |
| Bridge | Runs every game inside the engine window (1280x720 picture, bicubic upscale, glow presets) | `engine/host.py`, `arcadium/app.py` |
| New launcher | A room with a moving toy for each game, and the chosen one playing in a stage arch | `arcadium/shell/home.py`, `room3d.py`, `toys3d.py` |
| Engine screens | Intro, pause, results, how to play, confirm, settings, daily challenge, profile and trophies, notifications | `arcadium/shell/screens.py`, `menus.py`, `intro.py`, `sheet.py`, `widgets.py`, `arcadium/hub/routes.py` |
| Neon Highway remake | The first game remade on the engine: a 3D road from the track generator, a city per stage, real lights, the new HUD | `arcadium/games/neon_highway/` |
| Hyperdrive remake | The second game remade on the engine: five sector worlds over a glowing grid, hazards at their exact sizes, the new ship, sound, effects and HUD | `arcadium/games/hyperdrive/` |
| Recorded audio | A theme for the launcher and for every game but Key Rush and Pulse Runner (which play their own), and 485 effects built from CC0 recordings | `arcadium/core/recorded.py`, `arcadium/assets/audio/`, `tools/audio/` |
| Graphics quality | "3D graphics" in the settings, copies out of view left out, and the NVIDIA card chosen by itself on Linux laptops | `arcadium/engine/frame.py`, `host.py`, `renderer3d.py`, `window.py` |
| Demos and tools | Windowed engine demos, an automatic tour of every game, Neon Highway and Hyperdrive screenshots and playtest bots | `tools/demos/`, `tools/engine_tour.py`, `tools/neon_highway_shots.py`, `tools/hyperdrive_shots.py`, `tools/*_playtest.py` |

The full plan is in [ENGINE.md](ENGINE.md). Reference pictures of how things
should look are in [docs/media/engine/](media/engine/):

| Picture | Shows |
|---|---|
| `launcher.jpg`, `launcher_hyperdrive.jpg` | the launcher at 1920x1080 with two different games selected |
| `launcher_4x3.jpg`, `launcher_ultrawide.jpg` | the same at 1440x1080 and 2560x1080 |
| `lit_room.jpg` | `tools/demos/lit_room.py` |
| `pbr_scene.jpg` | `tools/demos/pbr_scene.py` |
| `text_and_shapes.jpg` | GPU text and interface shapes |
| `skies.jpg` | the generated sky at noon, evening and sunset |
| `screen_*.jpg` | the engine screens: intro, pause, results, how to play, confirm, settings, daily challenge, profile and trophies |

### Known gaps (expected, not bugs)

- A few game-specific screens are still classic and appear over games as before:
  the level editors (Rebound, Jungle Leap) and their share-code dialog.
- Games still draw at 1280x720 and are upscaled. On screens that are not 16:9
  they have black bars.
- Only the remade games are drawn by the engine: all six in the 3D row, and Dune Runner,
  Spectre Hunter, Word Rescue, Neon Arena, Ember Depths, Hex Pulse, Astro Drift, Flutter, Paddle Duel, Gem Cascade, Blockfall and Serpent. The classic GPU 3D path and the classic CRT, shockwave and
  colour-split effects are not used in the engine window.
- The browser version is frozen at commit bcb1a42 and is not part of this test.

### Where bugs are most likely

| Risk | Why | Where it shows |
|---|---|---|
| The OpenGL 4.3 context fails to open | Old or generic drivers (for example Windows' basic display driver, or remote desktop) | Console prints a traceback, then the classic window opens instead |
| 3D shaders fail to compile | The 3D renderer reads per-object data from a storage buffer in the vertex shader; a few drivers do not allow that | `pbr_scene.py` fails to start; the launcher and games are not affected |
| Fullscreen toggle | F11 on an OpenGL window behaves differently per platform | Black screen, wrong size, or no change |
| High-DPI scaling (Windows at 125-200%) | The window asks for real pixels | Blurry picture, or mouse clicks landing off target |
| Mouse mapping after resizing or in fullscreen | Positions are mapped from window pixels to scene units | Hover and clicks miss in the launcher or in mouse-aimed games |
| Colours | Classic games should look exactly as before, just sharper | Washed-out, too dark or oversaturated games |
| Frame pacing | The classic 1280x720 picture is uploaded every frame | Stutter, or a frame rate below the monitor's refresh rate |
| Neon Highway frame rate | Up to about 50 lights per pixel, a mirror pass for wet roads, ambient occlusion and shadows at sunset and dawn | Frame rate below the refresh rate, most likely in Downtown and Harbour, or a hitch when a stage is prepared |
| Hyperdrive sector change | The next sector's sky is built 10 seconds before the change; the mirror floor is drawn twice | A hitch about 20 seconds into each sector, or a lower frame rate on the mirror floors (Neon Dusk, Emerald Void, Ice Storm, Violet Abyss) |

## 2. Set-up

Requirements: Python 3.10 or newer, a GPU driver with OpenGL 4.3 or newer
(any GPU from about 2013 on, with current drivers).

```bash
git clone https://github.com/ibra-kdbra/pygame-collection.git
cd pygame-collection
git checkout main
python -m venv .venv
```

Activate the environment (`.venv\Scripts\activate` on Windows,
`source .venv/bin/activate` on Linux), then:

```bash
pip install -e . pytest
```

Check the driver from Python (prints the GPU and OpenGL version):

```bash
python -c "import moderngl; c = moderngl.create_standalone_context(require=430); print(c.info['GL_RENDERER'], '|', c.info['GL_VERSION'])"
```

Use a fresh save folder so tests start from zero and your own progress is left
alone. Set `ARCADIUM_SAVE_DIR` to an empty folder. On Windows (PowerShell):

```powershell
$env:ARCADIUM_SAVE_DIR = "$PWD\test-save"
```

On Linux:

```bash
export ARCADIUM_SAVE_DIR="$PWD/test-save"
```

## 3. Commands

| What | Command |
|---|---|
| Run Arcadium (engine window, the default) | `arcadium` or `python -m arcadium` |
| Run the classic window, to compare | `arcadium --classic` |
| Open one game directly | `arcadium --game neon_highway` (ids: `arcadium --list`) |
| Print frame rate and timings every 4 s | set `ARCADIUM_STATS=1`, then run `python -m arcadium` from a terminal |
| 2D engine demo | `python tools/demos/lit_room.py` |
| 3D engine demo | `python tools/demos/pbr_scene.py` |
| Automatic tour of all games | `python tools/engine_tour.py` (see 4.4) |
| Automated tests | `python -m pytest -q -p no:cacheprovider` (about 15 minutes) |

On Windows, plain `arcadium` starts without a console, so nothing it prints can be
seen. Use `python -m arcadium` whenever a test asks for printed output.

In the app: F11 fullscreen, F12 screenshot (saved in the `screenshots` folder
inside the save folder), F3 frame-rate counter. In the demos: F3 stats overlay,
F11 fullscreen, F12 screenshot into the current folder, Esc quits.

## 4. Test plan

Give every result a test id (A1, B4, ...) so findings can be matched up.

### 4.1 Window and start-up (A)

- **A1** `python -m arcadium`, run from a terminal, prints `Engine on: <your GPU> / <OpenGL version>` there and opens a 16:9 window filling most of the screen, with the Arcadium icon.
- **A2** The intro plays, then the new launcher appears. It looks like `docs/media/engine/launcher.jpg`: sharp text, no jagged edges, no banding in the background gradients.
- **A3** Resize the window by dragging its edge. The launcher reflows smoothly; nothing stretches or goes black.
- **A4** F11 enters and leaves fullscreen. Do it in the launcher and inside a game. The picture stays correct and the mouse still lines up.
- **A5** On Windows at 125%, 150% or 200% display scaling, the picture is sharp, not blurry, and clicks land where the pointer is.
- **A6** With two monitors, move the window between them (if their scaling differs, check A5 on both).
- **A7** No tearing while cards slide (vsync is on).
- **A8** Inside a game, switching to another app pauses the game. Coming back shows the pause menu.
- **A9** Closing the window (and Esc then Quit in the launcher) exits cleanly, and progress is kept on the next start.
- **A10** `arcadium --classic` opens the classic 1280x720 window, which works as before.

### 4.2 Launcher (B)

- **B1** Choosing a game fills the screen with its picture and switches on its light: the flame in Lantern Maze catches and flickers, the sun comes out in Marble Garden, the neon in Hex Pulse stutters on. The last one goes out softly, never with a hard cut.
- **B2** Keyboard:
  - Left and Right move along the row; Page Up and Page Down go to the next kind of game;
  - Up reaches Play, mode, How to play and Favourite, and then Menu;
  - Enter plays; Esc steps back and then opens the menu.
- **B3** Mouse:
  - passing over a tile only lights it; a click chooses it, and a second click plays it; the wheel moves along the row;
  - Play, the buttons beside it and Menu respond.
- **B4** Gamepad:
  - d-pad or stick moves; A plays; B goes back; LB and RB go to the next kind;
  - Y changes mode, X favourites, right stick opens How to play, left stick the trophies, View today's game, Start the menu.
- **B5** Type `sky`. The row shows only the games found, and the first is chosen. Arrows move between them, Backspace edits, Esc clears, Enter plays.
- **B6** F6 favourites a game: a heart shows on its tile. Tab changes mode. F1 opens How to play, F2 the settings, F4 the trophies, F5 today's game.
- **B7** After playing and coming back, the launcher is at that game, and its best score and trophies are updated.
- **B8** Play: the light flares, the picture comes closer and the game opens in under a second. Enter again opens it at once; Esc calls it off.
- **B9** Hold Right: the row runs along without a hitch, and the picture settles when you let go.
- **B10** At other window shapes (very wide, or nearly square) nothing overlaps or runs off screen. Compare with `launcher_4x3.jpg` and `launcher_ultrawide.jpg`.

### 4.3a Engine screens (S)

Compare each with its `docs/media/engine/screen_*.jpg`.

- **S1** Intro: the light in the mark comes on, with the name and a thin line that fills while the pictures are made ready. Any key goes on.
- **S2** Pause (Esc or P in a game):
  - the game blurs behind the panel;
  - Resume, Restart, How to play, Settings and Quit to menu all work;
  - games that add their own entries (for example a level select) show them too;
  - Esc or P again resumes.
- **S3** Results (finish a run):
  - the score counts up;
  - a new best shows a "New best" badge with confetti;
  - trophies earned in the run are listed, along with the game's stats;
  - R plays again and Esc returns to the launcher; the buttons work with mouse and keys.
- **S4** How to play: opens automatically the first time a game is launched (with a fresh save folder). Space or Enter starts; from the launcher it opens with F1.
- **S5** Confirm dialogs (quit from the launcher, starting all progress again, level editor deletes): Cancel is focused first; Left/Right then Enter, or a click, confirms.
- **S6** Settings:
  - **Sliders:** drag them with the mouse, or adjust with Left/Right when focused. Everything, Music and Effects change the sound at once.
  - **Switches:** they flip with Enter or a click. Full screen matches F11, Frame rate matches F3, and Scanlines draws lines over classic games.
  - **3D graphics:** open it from the pause menu of a 3D game and try Low, Medium and High. The 3D picture should change at once, without a crash or a black frame, while text stays just as sharp. Auto should look like High on a graphics card of its own, and like Low on graphics built into the processor.
  - **Reset progress** asks to confirm first.
  - The panel shows the name of the GPU drawing the picture. On a laptop with two, it should name the NVIDIA one. If the classic window opens instead, start it with `__NV_PRIME_RENDER_OFFLOAD=0` (Linux) and report both console outputs.
- **S7** Daily challenge:
  - today's date, a live preview of the game, today's best, the streaks, and dots for the last 14 days;
  - Play challenge starts it, and the result counts for today.
- **S8** Profile:
  - Overview shows the stat tiles, Most played and Recent bests;
  - Trophies lists every game's trophies and scrolls smoothly with the arrows, d-pad or mouse wheel;
  - Q and E switch tabs, as does clicking a tab.
- **S9** Notifications: trophy pills rise at the bottom (bottom-left on the results screen), and short notices drop in at the top. Both are crisp at full resolution.
- **S10** All of the above at a different window size, in fullscreen, and at 125-200% display scaling: sharp text, nothing cut off, clicks land on target.

### 4.3 Games inside the engine window (C)

- **C1** Every game starts from the launcher, plays, and returns to the launcher with Esc then "Quit to menu". The tour in 4.4 covers all 38 automatically; then play these by hand for a minute each:
  - Neon Highway, Hyperdrive, Dune Runner, Spectre Hunter, Word Rescue, Lantern Maze, Marble Garden, Skyline Stack, Tumble Block, Neon Arena, Ember Depths, Astro Drift, Paddle Duel (the finished remakes);
  - Hex Pulse (compare with `docs/remakes/media/hex-pulse-interface.jpg`; choose a place by its picture with keys, mouse and gamepad; with a gamepad, a wall that lands is a soft tap; say whether the places' sounds are good to listen to for ten minutes, whether each rule was clear without help, and whether an end ever felt unfair);
  - Blockfall, Jungle Leap.
- **C2** Pictures look like the classic window but sharper: same colours, glow on bright things, no washed-out or dark look. Compare one game with `arcadium --classic`.
- **C3** Mouse-aimed and clicked games (Neon Arena, Spectre Hunter, Gem Cascade, Pair Up, Bubble Pop) hit exactly where the pointer is, in a window, in fullscreen, and after resizing.
- **C4** The pause menu, results screen, notifications and How to play appear over every game (spot-check while playing; S2 to S4 cover them in detail).
- **C5** Sound and music play, and switch between launcher and games.
  - Pulse Runner is the one to push: start a level, die, restart, and go back to the launcher, a dozen times and quickly. There should be no crash, no silence, and never two songs at once for longer than a short fade.
  - **Recorded themes:** play a few games with sound on. Say if any theme is louder than the rest, if you can hear where one starts again, or if one gets tiresome. It should get fuller with speed in Neon Highway and darker as the oil runs low in Lantern Maze; everywhere else it follows how many sounds are playing.
  - **Recorded effects:** name any that is too loud, too quiet, late, or wrong for what it goes with.
- **C6** On a screen that is not 16:9, games are letterboxed (bars), not stretched.

### 4.3b Neon Highway on the engine (N)

Launch it with `arcadium --game neon_highway`. Reference pictures:
`docs/remakes/media/neon-highway-rebuild.jpg` (the four stages) and
`neon-highway-target.jpg` (the target from the Direction phase).

- **N1** Frame rate. Turn on Show FPS (F3) and drive a full stage in Arcade.
  - Note the frame rate at the default window size, in fullscreen at 1080p, and at your screen's native resolution if it is larger.
  - Note any stutter, especially just after the last checkpoint of a stage (the next stage is prepared then) and when crossing into the next stage.
- **N2** Stages: reach stage 4 (or run `python tools/neon_highway_shots.py`, which drives all four).
  - Sunset Strip has a low sun ahead and dry asphalt, Neon Downtown is a wet night city, Harbour Fog is foggy and teal, and Dawn Run is pale morning.
  - The road continues without a gap or jump from one stage into the next.
- **N3** Wet roads (Downtown, Harbour): the city, lamps and tail lights reflect in the road. Over hills the reflections may drift; note how much.
- **N4** Crashes: drive into the back or side of a car. The crash should happen when the cars visibly touch, not before or after. Check trucks too. Near misses in the next lane must not count.
- **N5** Traffic: cars no longer drive through each other; a faster car slows behind a slower one.
- **N6** HUD (compare with the reference pictures):
  - the stage card and checkpoint bar, the clock (or score and hearts in Endless), distance, best and the chain pill;
  - the speed arc and the amber mark for the next bend;
  - "Lift off to …"/"Slow to …" hints with chevrons at the screen's edge when too fast.
  - Everything should be sharp at any window size.
- **N7** Controls: keyboard, gamepad, auto-throttle (C) and mouse or touch. For the pointer, hold to drive and move sideways to steer; holding near the top brakes.
- **N8** Pause, results, restart and quit work as in other games. Restart a few times in a row: memory use (Task Manager or `top`) should not keep growing.
- **N9** `arcadium --classic --game neon_highway` still shows the classic pseudo-3D version and plays as before.
- **N10** Sound (with speakers or headphones; it has not been heard yet):
  - the engine rises smoothly with speed, with no clicks or stepped jumps, and is softer when you lift off;
  - wind grows towards top speed;
  - tyres squeal when braking hard or taking a sharp bend fast;
  - rain sounds on Neon Downtown;
  - passes whoosh from the correct side;
  - every continuous sound stops when you pause and comes back when you resume.
- **N11** Camera and car: the camera hangs back on acceleration and closes in when braking, and kicks out a little on close passes and checkpoints. The car squats, dives and leans. Turn on Reduced motion in Settings: the kicks and shiver become milder or stop.
- **N12** Traffic shows amber indicators before changing lanes, and brake lights when it slows.
- **N13** Effects: sparks on a crash and on close passes, light raining from checkpoint gantries, tyre smoke, dust off road, spray and rain on the wet stages, and speed lines near top speed. Check that none of them blocks the view of the car, and note the frame rate in heavy rain (Neon Downtown).
- **N14** With a gamepad: rumble on crashes (strong), off road (low) and close passes (light).
- **N15** HUD (compare with `docs/remakes/media/neon-highway-interface.jpg`):
  - the start panel and its fade;
  - the section bar and the track map following the car;
  - the clock's "+N s" and "−N s" chips;
  - the chain pill bouncing and draining, and notes sliding in below it;
  - the stage banner, and the end title.
  - Check that it is sharp and nothing overlaps at your screen's size, in fullscreen, at 21:9 and at 4:3.
- **N16** Pause: "Camera: near/far" switches the chase camera, and the choice is still set after restarting the game.
- **N17** Trophy notices appear in the bottom-left corner during the race, not over the car.
- **N18** Launcher: Neon Highway's card, backdrop and preview show the new rendered cover, drifting slowly with light streaks, in both `arcadium` and `arcadium --classic`.
- **N19** Fairness: a car should never change lanes into you while you are beside it or closing in on it. Note any crash that felt unfair, with the stage and what happened.
- **N20** Difficulty: play Arcade three times and note how far you get each time. The bots reach stage 2 or 3 at "average" and 3 or 4 at "expert".

### 4.3c Hyperdrive on the engine (H)

Launch it with `arcadium --game hyperdrive`. Reference pictures:
`docs/remakes/media/hyperdrive-rebuild.jpg` (the five sectors and a crash) and
`hyperdrive-target.jpg` (the target from the Direction phase).

- **H1** Frame rate. Turn on Show FPS (F3) and fly through at least three sectors.
  - Note the frame rate at the default window size, in fullscreen at 1080p, and at your screen's native resolution if it is larger.
  - Note any stutter, especially about 20 seconds into a sector (the next sky is prepared then) and at each sector change.
- **H2** Sectors: reach sector 5 (or run `python tools/hyperdrive_shots.py`, which flies all five).
  - Neon Dusk has a striped sun and grid mountains, Emerald Void black monoliths outlined in green, Solar Flare a molten floor under a huge sun, Ice Storm crystal spires under aurora curtains, and Violet Abyss rings of light in a violet sky.
  - At each change a bright flash covers the swap; the HUD stays readable through it.
- **H3** Crashes: fly into the side and the front of blocks, pyramids, pillars and walls. The crash should happen when the hull visibly touches, not before or after. A wing passing over a block should count as a near miss ("Close +20"), not a crash.
- **H4** Moving gates (sector 5): the walls slide smoothly and the pylons of light stay on the gap's edges.
- **H5** Hazards rise out of the grid in the distance; nothing should pop in suddenly.
- **H6** HUD (compare with the reference pictures): the sector card and its bar, the score and best, near misses with the chain pill and orbs, the speed and boost meter, the sector banner, and "Steer to launch" below the ship. Everything should be sharp at any window size, at 21:9 and at 4:3.
- **H7** Controls: keyboard, gamepad, mouse (the ship follows the pointer across the whole window, also after resizing and in fullscreen) and touch (hold the left or right half).
- **H8** Pause, results, restart and quit work as in other games. Restart a few times in a row: memory use should not keep growing.
- **H9** `arcadium --classic --game hyperdrive` still shows the classic version and plays as before.
- **H10** Reduced motion (Settings): the camera no longer rolls with the ship.
- **H11** Sound (with speakers or headphones; it has not been heard yet):
  - the drive's note climbs smoothly with speed, with no clicks or stepped jumps, and idles on the start screen;
  - air grows towards top speed, and a boost adds a bright shimmer for as long as it lasts;
  - each wall's gap whooshes, and near misses are louder the closer the scrape;
  - a swell rises into each sector change;
  - every continuous sound stops when you pause and comes back when you resume.
- **H12** Camera: it trails the ship sideways a little, drops back under boost, kicks on near misses, walls and boosts, swells through each sector change and shivers near top speed. After a crash it stops and lifts while the wreck flies on. With Reduced motion the kicks are milder and the roll, shiver and warp lines are off.
- **H13** The ship flinches away from a block it scrapes past and lifts its nose under boost.
- **H14** Effects (compare with `docs/remakes/media/hyperdrive-feel.jpg`): sparks off the wing tip on near misses, the gap's pylons flaring as you pass, a burst on each orb, a ring across the grid when a boost starts, warp lines at top speed, and sparks bouncing along the grid after a crash. Check that none of them hides a hazard, and note the frame rate under boost at top speed.
- **H15** With a gamepad: rumble on crashes (strong), boosts and sector changes (medium) and near misses (light).
- **H16** HUD (compare with `docs/remakes/media/hyperdrive-interface.jpg`):
  - the start panel shows the controls for what you last touched (keys, gamepad, mouse or touch) and fades as you launch;
  - the score counts up as "+N" chips rise into it, and turns gold once you beat your best;
  - the chain pill bounces, drains and turns gold at "Knife edge" (five in a row);
  - the sector card names the next world in a sector's last five seconds, and its bar flashes full at the change;
  - the sector banner slides in after the jump, and "Wrecked" settles before the results.
  - Check that it is sharp and nothing overlaps at your screen's size, in fullscreen, at 21:9 and at 4:3.
- **H17** Steering with the mouse shows a ring on the grid where the ship is heading; holding a side on a touch screen shows arrows on that side.
- **H18** The results show the sector and world reached and the best chain, in `arcadium` and `arcadium --classic`.
- **H19** Launcher: Hyperdrive's card, backdrop and preview show the new rendered cover, drifting slowly with light streaks, in both `arcadium` and `arcadium --classic`.
- **H20** Fairness: note any crash that felt unfair (the ship did not seem to touch, or there was no way through), with the sector and the pattern. On a near miss the wing passes into the block for a moment with sparks off its face: note whether that reads as a scrape.
- **H21** Difficulty: play Normal three times and note the sector you reach each time. The bots reach sector 4 as a novice and 11 or 12 as average or expert players; Insane ends in sector 2 or 3. Note whether the first moving gates (sector 5) feel like a wall, and whether Normal gets dull after a few minutes (it stops getting harder at about two minutes).

### 4.4 Automatic tour (T)

```bash
python tools/engine_tour.py --seconds 10
```

It plays every game for 10 seconds with random keys and clicks, then writes
`tour-<date>-<time>/report.md` with:

- frame rate and worst frame time per game;
- a screenshot per game;
- the full traceback for any crash (in `*_traceback.txt`).

Run it once in the engine window, then once with `--classic` to compare.
Attach both reports.

Baseline from the development machine (software renderer, no GPU, 2.5 s per
game): all 44 games and the launcher ran with no crashes, at 13-27 FPS. That
rate is limited by the software renderer; on a real GPU every game should hold
the monitor's refresh rate. Report any game that does not.

### 4.5 Engine demos (D)

- **D1** `python tools/demos/lit_room.py`. Compare with `lit_room.jpg`. The lantern follows the mouse and its shadows move with it, soft and without flicker. Space bursts sparks. V switches side and top-down light, L the lantern, S shadows. Note the frame rate from the overlay at the default size and in fullscreen.
- **D2** `python tools/demos/pbr_scene.py`. Compare with `pbr_scene.jpg`.
  - Drag to orbit: shadows stay still and do not shimmer or crawl as the camera moves.
  - Keys 1-4 change the time of day, and the light colour and shadows follow.
  - O, H and G toggle ambient occlusion, shadows and fog.
  - Note the frame rate with everything on.
- **D3** `python tools/demos/neon_highway_target.py`: the Neon Highway target scene (wet road, neon city, traffic). Compare with `docs/remakes/media/neon-highway-target.jpg`. Check that reflections in the road stay put as you change lanes (Left/Right), and note the frame rate at 1080p and fullscreen. Also try `--look sunset`, `--look harbour` and `--look dawn`.
- **D4** `python tools/neon_highway_shots.py`: drives the four Neon Highway stages and saves a screenshot of each plus a sheet in `neon-highway-shots/`. Attach the sheet and the frame rates it prints.
- **D5** If any demo fails to start, attach the full console output.
- **D6** `python tools/neon_highway_playtest.py --runs 12 --out playtest.md`: bot drivers play Neon Highway's logic (no window; a few minutes). Attach the report. It is a cross-check of the numbers in `docs/remakes/neon-highway-playtest.md` on another machine; they should be close, not identical.
- **D7** `python tools/demos/hyperdrive_target.py`: the Hyperdrive target scene (Neon Dusk). Compare with `docs/remakes/media/hyperdrive-target.jpg`, steer with Left/Right and note the frame rate at 1080p. Also try `--look emerald`, `--look solar`, `--look ice` and `--look abyss`.
- **D8** `python tools/hyperdrive_shots.py`: flies the five Hyperdrive sectors with an autopilot and saves a screenshot of each, a crash and a sheet in `hyperdrive-shots/`. Attach the sheet and the frame rates it prints. With `--feel` it stages the Feel phase's moments instead and saves `feel.png`; with `--interface`, the HUD's moments (`interface.png`).
- **D9** `python tools/hyperdrive_playtest.py --runs 8 --out playtest.md`: bot pilots fly Hyperdrive's logic (no window; a few minutes). Attach the report. It is a cross-check of `docs/remakes/hyperdrive-playtest.md` on another machine; the numbers should be close, not identical.
- **D10** `python tools/demos/dune_runner_target.py`: the Dune Runner target scene (dusk). Compare with `docs/remakes/media/dune-runner-target.jpg`. Jump with Space, change speed with Left/Right and note the frame rate at 1080p. Also try `--look dawn`, `--look day`, `--look night` and `--look cast` (every obstacle at its size, with a sinkhole). Check that no thin lines show where the flat run strip meets the dunes, at any time of day.
- **D11** `python tools/dune_runner_shots.py`: runs Dune Runner in the engine window with its autopilot and saves the start, the four times of day, a drone ducked, a sinkhole cleared, a crash and a sheet in `dune-runner-shots/`. Attach the sheet and the frame rates it prints. Then play `arcadium --game dune_runner` for a full day (about two minutes): check that the sky and the light change smoothly, with no jumps, and that the sun and moon rise and set behind the dunes.
- **D12** Dune Runner's feel: run `python tools/dune_runner_shots.py --feel` and attach `feel.png`. Then play `arcadium --game dune_runner` with sound on, for a full day:
  - **Sound:** the wind should rise with speed, and the breeze should give way to crickets at night. A drone's buzz should grow and pan across as it passes. Footfalls should keep time with the stride. Listen for clicks where a loop repeats.
  - **Gamepad:** if you have one, check the rumble on landing, ducking and crashing.
  - **Reduced motion:** with it on, the camera should not move in on a crash.
- **D13** Dune Runner's interface: run `python tools/dune_runner_shots.py --interface` and attach `interface.png`. Then play `arcadium --game dune_runner`:
  - **Start panel:** it should show the keys for the device you last touched (keyboard, mouse, touch or gamepad).
  - **HUD:** the distance should pop at each hundred, and the time of day's banner should slide in as dusk and night arrive.
  - **End:** the end title should settle before the results, and the launcher's card should show the new cover.
  - **Touch screen:** if you have one, check that taps ripple and the zone labels are readable.
- **D14** Dune Runner's playtest: run `python tools/dune_runner_playtest.py --out dune-playtest.md` (about a minute on four cores) and attach the report. It is a cross-check of `docs/remakes/dune-runner-playtest.md`; "Impossible situations" and "Unavoidable" must be 0. Then play `arcadium --game dune_runner` past two minutes:
  - **Fair hits:** note any crash where the fox did not seem to touch anything.
  - **Night:** say if any rock, drone or sinkhole is hard to see.
  - **Difficulty:** say when the run stops getting harder, and what usually ends it.
  - **Frame rate:** note it at 1080p, by day and by night.
- **D15** `python tools/demos/spectre_hunter_target.py`: the Spectre Hunter target scene (stage 1). Compare with `docs/remakes/media/spectre-hunter-target.jpg`, walk the street with Left/Right and note the frame rate at 1080p. Also try `--look graveyard`, `manor`, `roofs`, `vaults`, `finale`, `cast` and `bosses`:
  - **See-through robes:** the shades and bosses should fade cleanly at the hem, with no dashes or flicker along their edges.
  - **Mirrored floors:** the street, the manor, the vaults and the finale should mirror their lamps without shimmering.
  - **Frame rate:** note the slowest look. The manor has the most lights.
- **D16** `python tools/spectre_hunter_shots.py`: plays the stage select, the six stages, both bosses and an Endless run in the engine window, and saves a picture of each and a sheet (`stages.png`) in `spectre-hunter-shots/`. Attach the sheet and the frame rates it prints. Then play `arcadium --game spectre_hunter`:
  - **Loading:** from the stage select, start a stage at once, and later another after a few seconds. Say how long the stage's name showed on the dark, and whether the menu stuttered before it.
  - **Aiming:** aim with the mouse in a window, in fullscreen and on a screen that isn't 16:9. Bolts should go exactly where the pointer is.
  - **Fair hits:** note any hit you took from something that did not seem to touch you, and any shot that went through a spectre.
  - **Bosses:** the dash lane, the pillars' threads and the shades' dashes should give you time to move.
  - **Endless:** run for two minutes. Note any hitch as the ground is built, and the lowest frame rate.
- **D17** Spectre Hunter's feel: run `python tools/spectre_hunter_shots.py --feel` and attach `feel.png`. Then play `arcadium --game spectre_hunter` with sound on:
  - **Sound:** each place should have its own air, and the blaster's hum should rise as it charges. Wisps, poltergeists and shades should be heard from the side they are on, louder as they near. Listen for clicks where a loop repeats, and say if anything is too loud or grates after a while.
  - **Footfalls:** they should keep time with the feet, and change between stone, grass, carpet, slate and wood.
  - **Control:** the hunter should turn, land and shoot the moment you ask. Say if anything feels late.
  - **Gamepad:** if you have one, check the rumble of a bolt, the beam, a landing, a hit and a boss's end. Say if the bolts' tick is too much when firing fast.
  - **Reduced motion:** with it on, the camera should never be knocked, and should not ease in at an ending.
  - **Frame rate:** note it during a boss fight, against the figure from D16.
- **D18** Spectre Hunter's interface: run `python tools/spectre_hunter_shots.py --interface` and attach `interface.png`. Then play `arcadium --game spectre_hunter`:
  - **Stage menu:** the chosen place should appear live behind the cards and the view should wander through it. Note any hitch as you move from card to card, and the frame rate. A locked card should shake its head.
  - **Start panel:** it should show the keys for the device you last touched (keyboard, mouse, touch or gamepad).
  - **HUD:** a lost heart should break, the last one should beat, and motes should fly to their count. Say if anything up there takes your eyes off the fight.
  - **Ends:** fall once to each kind of spectre you meet. The title and the tip should fit what happened. At the gate the points should add up before the results, and a key should skip ahead.
  - **Launcher:** the game's card should show the new cover.
  - **Touch screen:** if you have one, check the on-screen buttons, the ripples and that a tap on a card plays it.
- **D19** Spectre Hunter's playtest: run `python tools/spectre_hunter_playtest.py --out spectre-playtest.md` (about seven minutes on four cores) and attach the report. It is a cross-check of `docs/remakes/spectre-hunter-playtest.md`; "Dead ends" and "out of reach" must be 0. Then play `arcadium --game spectre_hunter`:
  - **Bosses:** say how many tries each took, and whether the dash feels fair to jump, from the floor and from a balcony.
  - **Fair hits:** note any heart lost when nothing seemed to touch the hunter, and any shot that went through a spectre.
  - **Ladders:** climb a few, jump off them with a direction held, and run past one. Say if the hunter ever does something you didn't mean.
  - **Endless:** play three runs. Say when it stops getting harder, how long a run lasts and what ends it.
  - **Frame rate:** note it at 1080p in a boss fight and in Endless.
- **D20** `python tools/demos/word_rescue_target.py`: the Word Rescue target scene (an Animals word). Compare with `docs/remakes/media/word-rescue-target.jpg`, type a few letters and click a few keys, turn the page with Left/Right, and note the frame rate at 1080p. Also try `--look cast`:
  - **Clicks:** the key under the pointer should be the one that goes down, also after resizing the window and in fullscreen.
  - **Shadows:** the balloons' and the card's shadows should be soft and steady, with no stripes on the keys or the paper.
  - **Fine lines:** the net, the ropes and the white cut edges should not flicker as the explorer sways.
  - **Page turns:** each takes a moment in this demo. The game (D21) prepares its pages ahead of time.
- **D21** `python tools/word_rescue_shots.py`: plays the six places, a page turn, a key chosen with the arrows and the results in the engine window, and saves a picture of each and a sheet (`places.png`) in `word-rescue-shots/`. Attach the sheet, and the frame rates and longest frames it prints. Then play `arcadium --game word_rescue`, a Mixed run of ten words or more:
  - **Loading:** say how long "Opening the book" showed.
  - **Page turns:** the leaf should go over without a hitch, also within the first ten seconds. Type the next word while the page is still turning: every letter should count.
  - **Clicks:** in a window, in fullscreen and on a screen that isn't 16:9, the key under the pointer should be the one that goes down.
  - **Every way in:** play a word each with the keyboard, the mouse, the arrows and Enter, and a gamepad or touch screen if you have one. The chosen key should always be easy to see.
  - **Losing a word:** the explorer should land in the net and sit there while the missed letters turn red. Say if you had time to read the word.
  - **Reduced motion:** with it on, places should change without the leaf.
- **D22** `python tools/word_rescue_shots.py --feel`: stages eight moments of the Feel phase and saves a sheet (`feel.png`). Attach it. Then play a Mixed run with sound on, headphones if you have them, until you have lost a life:
  - **Places:** each page should sound like the place it shows, and fade into the next. Say if any loop clicks, hums or gets tiresome, or if a far-off sound comes too often.
  - **Typing:** say if the keys, the clunk of a wrong letter and the tiles sound right next to the music, and if any of them is too loud when you type fast.
  - **The last balloon:** you should hear a heart. It should press you, not annoy you.
  - **Sparks:** you should see at once which balloon a wrong letter burst, and which tiles a right one turned.
  - **Camera:** it should never move under your pointer while you can type.
  - **Rumble:** with a gamepad, say if any moment is too strong or can't be felt.
  - **Reduced motion:** with it on, the explorer, the balloons and the pages should hold still. Tiles still turn, sparks still fly, and the explorer still comes down as balloons burst.
- **D23** `python tools/word_rescue_shots.py --interface`: stages fourteen moments of the interface and saves a sheet (`interface.png`). Attach it. Then play a Mixed run, and say:
  - **Start panel:** did you know what to do without help? Try it with a gamepad and with touch too: the controls named should be the ones in your hand.
  - **Points:** can you read what a word paid before the total flies off to the score?
  - **Mistakes:** do you notice the red cost, without it pulling your eyes off the word?
  - **Level banner:** it should be gone, or out of the way, by the time you want to look at the page.
  - **The end:** is the title fair to how near you were, and the tip of any use?
  - **Touch screen, if you have one:** type with both thumbs as fast as you can, in the engine window and with `--classic`. No letter should be lost, none typed twice. Try the pause button.
  - **Reduced motion:** with it on, nothing in the HUD should slide, fly or beat.
  - **Launcher:** find Word Rescue and look at its card and the backdrop.
- **D24** Word Rescue's new rules, which only made-up players have tried. Play three Mixed runs and three on one subject, without looking anything up, and say:
  - **Words saved** in each run. Made-up players save about 5 (new), 19 (average) and 37 (expert).
  - **The start:** were the first two words, with a letter given, easy enough to like the game and not so easy as to bore you?
  - **Getting harder:** when did you first lose a word? Did it feel fair, or like a jump?
  - **Hints:** did you understand that two last the whole run, and how to get one back? Did you save them up and never use them?
  - **Words:** note any you had never heard of, any in the wrong subject, and any that came back too soon.
- **D25** `python tools/demos/lantern_maze_target.py`: the Lantern Maze target scene (the Crypt). Compare with `docs/remakes/media/lantern-maze-target.jpg`, walk to a few corners, try all five places with 1 to 5, and note the frame rate at 1080p in each. The Cisterns (4) should be the slowest. Also try `--look cast`:
  - **Shadows:** arches and columns should throw steady shadows that turn as you walk, with no stripes on the stones, no light leaking through walls and no seams on the floor.
  - **Low oil:** hold Page Down until the lantern is nearly out. Can you still tell walls from openings, and find a crystal?
  - **The portal:** walk towards it from round a corner. Its blue light should reach you first.
  - **The lantern:** walk into walls and turn on the spot. It should draw in, and never go through the stone.
  - **Comfort:** say if the walking sway or the width of the view makes you feel unwell.
- **D26** Soft shading in corners, in the five finished remakes. A fault in how the engine read depths is fixed, so compare each with its target picture in `docs/remakes/media/`. Nothing should look dirtier, darker or striped, least of all where things stand on the ground.
- **D27** `python tools/lantern_maze_shots.py`: stages twelve moments of Lantern Maze in the engine window, from the first step to the results, and saves a picture of each and a sheet (`floors.png`) in `lantern-maze-shots/`. Attach the sheet, and the frame rates and longest frames it prints. Then play `arcadium --game lantern_maze`, in Explorer until you have been down at least five floors, and once in Hardcore:
  - **Loading:** say how long "Lighting the lantern" showed.
  - **Going down:** step into the portal as soon as you find it. The picture should turn blue and clear on the next floor without a hitch.
  - **Low oil:** let it run down to the last few percent on each kind of floor. Say if you ever walked into a wall you couldn't see, or missed a crystal in front of you.
  - **Hardcore:** the portal's light should not give it away from round a corner.
  - **Every way in:** walk with the keyboard, with the mouse (hold the middle to walk, the edges to turn), and with a gamepad or touch screen if you have one. "Turn around" and the map button should be hit where you see them, also after resizing the window and in fullscreen.
  - **Edges:** look along walls while turning slowly. There should be no thin bright lines and no flicker.
  - **Comfort:** say if the walking sway or the dive through the portal makes you feel unwell, and try reduced motion too.
- **D28** The feel of Lantern Maze. Compare with `docs/remakes/media/lantern-maze-feel.jpg`, or run `python tools/lantern_maze_shots.py --feel` and attach `feel.png`. Play down to floor 5, with headphones for part of it, and say:
  - **The places:** does each floor sound like the place it is? Name any sound that grates, repeats too often, or drowns out the others. No loop should click where it repeats.
  - **Footsteps:** do they land with the picture, and sound right on stone, brick, earth, water and the dry slabs in it?
  - **Finding the portal by ear:** close your eyes near it and turn round. Can you tell when it is ahead?
  - **The lantern:** walk, stop, turn quickly and use "Turn around". Does it hang and swing like a real one? Do the moving shadows help or annoy?
  - **Comfort:** walk for five minutes. Say if the steps or the swinging light make you feel unwell, and try reduced motion, which should hold the picture still and keep every sound.
  - **Company:** did a mouse, a moth or the bats ever startle you, or look like something to collect or avoid?
  - **Low oil:** did you notice the flame's warning before the percentage?
  - **Rumble:** with a gamepad, a wall, a crystal, the portal and the flame going out should each feel different. None should go on too long.
- **D29** `python tools/lantern_maze_shots.py --interface`: stages fifteen moments of the interface and saves a sheet (`interface.png`). Attach it. Then play an Explorer run and a Hardcore run, and say:
  - **Start panel:** did you know what to do without help? Try it with a gamepad and with touch too: the controls named should be the ones in your hand.
  - **Oil:** can you see at a glance how much is left, and what a crystal gave you?
  - **The map:** can you read it at its size while walking? Does Tab, or Y on a gamepad, put it away and bring it back?
  - **Hints:** did one come at the right moment, or get in the way? None should come more than twice.
  - **A floor cleared:** can you read the points and the oil before the next floor opens?
  - **When it goes dark:** is the red line the way you walked? Is six seconds too long, or too short? In a daily challenge, the portal must not be on the map unless you had seen it.
  - **Touch screen, if you have one:** walk with one thumb and turn with the other, in the engine window and with `--classic`. Try the map, "Turn around" and the pause button.
  - **Reduced motion:** with it on, nothing in the HUD should slide or fly.
  - **Launcher:** find Lantern Maze and look at its card and the backdrop.
- **D30** Lantern Maze's new oil rules, which only made-up explorers have tried. Play three Explorer runs and two Hardcore runs, and say:
  - **Floor reached** and how long each run took. Made-up explorers reach floor 8 (new), 18 (average) and 26 (expert) in Explorer, and 6, 10 and 18 in Hardcore.
  - **The first floors:** were 1 to 4 easy enough to learn on, and did they bore you?
  - **Oil:** on which floor did you first worry about it? Did you ever leave a crystal lying because the way was too long?
  - **The warning:** when the heart began to beat, was there still time to do something about it?
  - **Losing the light:** did it feel like your own doing, or like bad luck?
  - **The map and the hum:** which helped you more? Try a run with the map put away.
- **D31** `python tools/demos/marble_garden_target.py`: the Marble Garden target scene (Hedge Bend). Compare with `docs/remakes/media/marble-garden-target.jpg`, play a few courses (N and B change them), see all five gardens with 1 to 5, and note the frame rate at 1080p in each. The Lantern Night courses (4) should be the slowest. Also try `--look cast`:
  - **The marble:** roll it slowly over the stripes and past a hedge. Its glass should bend what is behind it with no flicker, streaks or black edges, and its swirl should turn the way it rolls.
  - **Holes:** in Pond Hop and Checkpoint Run, could you ever take a hole for a shadow, or a shadow for a hole? Does anything but sky, cloud and country show through one, however you lean the garden?
  - **Reading it:** can you find the marble, the gems and the way out at once in every garden, above all by lantern light and on the snow?
  - **Water and plates:** can you tell which way they will push you before you touch them?
  - **Grass and leaves:** they should stand still and look sharp, with no shimmer while the garden leans.
  - **Comfort:** say if the leaning ever makes you feel unwell.
- **D32** `python tools/marble_garden_shots.py`: stages fifteen moments of Marble Garden in the engine window, from the course select to the results, and saves a picture of each and a sheet (`gardens.png`) in `marble-garden-shots/`. Attach the sheet, and the frame rates and longest frames it prints. Then play `arcadium --game marble_tilt`, at least the first six courses in Courses and as far as you get in Time Attack:
  - **Loading:** say how long a course's name showed the first time you opened a garden, and whether you ever saw it again after that.
  - **Course select:** move over the cards quickly, then stop on one. Its picture should show at once and turn into the live garden beside the cards without a jump. Open it: the garden should swing over to the middle.
  - **Going on:** choose Next course on the results, and clear three courses in a row in Time Attack. The next one should come up through the clouds without a hitch.
  - **Bumper Alley** (course 4): collect all four gems. One of them could not be reached before.
  - **Every way in:** tilt with the keyboard, by dragging with the mouse, and with a gamepad or touch screen if you have one. The cards, Play and the two round buttons should be hit where you see them, also after resizing the window and in fullscreen.
  - **Window shapes:** try a narrow and a very wide window. No garden should be cut off, and there should be country all the way to the edges.
  - **Reduced motion:** gardens should no longer rise or swing over, and the camera should stay still. The garden still leans with your hand.
- **D33** `python tools/marble_garden_shots.py --feel`: stages twelve moments of how Marble Garden feels and saves a sheet (`feel.png`). Attach it. Then play courses 1, 4, 5, 8 and 12 with headphones, and say:
  - **The marble:** with your eyes shut, could you tell grass, stone, water and frost apart? Does it sound like heavy glass, and does it get louder with speed the way you expect?
  - **The five gardens:** which one sounds best, and does any sound annoy you after five minutes? Did you hear a loop start again?
  - **The swing:** tilt hard from one side to the other. Does the garden feel heavy, or does it wobble? It must never look as if the marble goes somewhere you didn't send it.
  - **Tracks:** does the line in the frost help, or get in the way?
  - **Company:** did a butterfly, a bird or a falling leaf ever look like something to collect or avoid?
  - **The cup:** once you had every gem, did you notice it calling?
  - **Rumble:** with a gamepad, a wall, a hedge, a toadstool, water and a gem should each feel different. None should go on too long.
  - **Comfort:** say if the swinging ever makes you feel unwell, and try reduced motion, which should leave only the lean and keep every sound.
- **D34** `python tools/marble_garden_shots.py --interface`: stages eighteen moments of the interface and saves a sheet (`interface.png`). Attach it. Then play the first five courses in Courses and a few in Time Attack, and say:
  - **The first course:** did you know what to do without help? Try it with a gamepad and with touch too: the controls named should be the ones in your hand.
  - **The stopwatch:** can you see at a glance how much time is left, and did you notice the moment the star dropped off it?
  - **On track for:** is it clear that these are the stars you would get if you were home now?
  - **Labels:** did they point at the right thing, and did any cover something you needed to see?
  - **When a course ends:** are the stars awarded too slowly, or too fast? Does R start over at once, and does any other key go on?
  - **The course select:** clear a course, go back to the cards, and watch its new stars arrive and the next lock come off. Esc should leave the game from there.
  - **Hints:** did one come at the right moment, or get in the way? None should come more than twice.
  - **Windows:** tile the window to half the screen, then make it as wide as you can. Nothing should overlap.
  - **Touch screen, if you have one:** one tap shows a course and a second plays it, and the pause button is at the top right.
  - **Reduced motion:** with it on, nothing in the HUD should fly, slide or bounce.
  - **Launcher:** find Marble Garden and look at its card and the backdrop.
  - **Rings everywhere:** on a 4K screen, the thin rings in the launcher and in other games are now a little thicker. Say if one looks wrong.
- **D35** Marble Garden's new times, which only made-up players have tried. Play all twelve courses once, then go back for the stars you missed, and say:
  - **Getting home:** on which courses did the clock run out, and how often? Made-up beginners get home in 7 to 8 goes of 10 on courses 3, 5, 6 and 12, and nearly always on the others.
  - **Stars:** how many of the 36 did you have after one go at each course, and which took the most goes? Made-up average players need about 15 goes for all of them, most of the extra ones on Grand Finale.
  - **The mark on the stopwatch:** did it feel earned, or out of reach? Name the course either way.
  - **Pond Hop:** it is new. Is it still the course where you learn to be careful?
  - **Gems:** did you ever leave one behind on purpose?
  - **Time Attack:** how far did you get, and what total? Made-up average players finish in 2.5 minutes, and experts in 1.4.
  - **Old saves:** if you had best times from before, they should be a little higher than you remember, and your stars unchanged.
- **D36** `python tools/demos/skyline_stack_target.py`: the Skyline Stack target scene. Compare with `docs/remakes/media/skyline-stack-target.jpg`, build a few floors at each height (1 to 5), look at the whole tower with V, and note the frame rate at 1080p in each. The street, the clouds and the whole tower should be the slowest. Also try `--look cast`:
  - **Timing:** can you see at once when to let go? Look at the edges of the two floors and at the shade on the roof, and say which one you go by.
  - **Cuts:** does the piece that falls look like what you missed? Do the open rooms match on both sides?
  - **The climb:** does it feel high by the rooftops, and higher again at each step? Say where it stops getting higher.
  - **Sharpness:** windows, bars and far buildings should stand still, with no shimmer or crawling while the view follows the tower.
  - **Reading it:** do the clouds, the city's windows or the towns below ever pull your eye from the floor in the air?
  - **Waiting:** the first step into each height is slow in this demo, as its pictures are made on the spot. Note how many seconds it takes.
- **D37** `python tools/skyline_stack_shots.py`: stages seventeen moments of Skyline Stack in the engine window, from the first floor to the results, and saves a picture of each and a sheet (`climb.png`) in `skyline-stack-shots/`. Attach the sheet and the frame rates it prints. Then play `arcadium --game skyline_stack`, a few runs of Classic and one of Zen up to floor 50:
  - **Loading:** say how long "Raising the city" showed before the first game, and whether you ever saw it again after that.
  - **The climb:** watch floors 4 to 9, 15 to 19, 27 to 31 and 43 to 47. Does each height turn into the next without a jump or a hitch? Say at which floor if not.
  - **Cuts:** does the piece that falls look like what you missed, and does it ever pass through the tower?
  - **The end of a run:** the view comes down through the clouds to the whole tower. Say whether it feels like one flight, and whether you wanted to skip it.
  - **Reading it:** could you always tell the floor in the air, its shade and the roof's edge apart, in the clouds too?
  - **Every way in:** Space, a click, a tap, and A on a gamepad if you have one. The line at the bottom should name what you used last.
  - **Window shapes:** try a narrow and a very wide window, and fullscreen.
  - **Reduced motion:** the view should no longer sway, shake or fly down at the end.
- **D38** `python tools/skyline_stack_shots.py --feel`: stages twelve moments of how Skyline Stack feels and saves a sheet (`feel.png`). Attach it. Then play a few runs of Classic and one of Zen up to floor 50 with headphones, and say:
  - **The slab:** can you hear it go by, and does that help you let go at the right time, or put you off?
  - **Landings:** with your eyes shut, could you tell dead centre from a clean landing and a big cut from a small one?
  - **The five heights:** which one sounds best, and does any sound annoy you after five minutes? Did you hear a loop start again?
  - **Weight:** do the floors feel heavy when they land? The view itself should hold perfectly still.
  - **The lean:** a slab leans a little at the ends of its swing. Did it ever make it harder to see where the slab was?
  - **Company:** did a helicopter, a plane, a bird or lightning ever pull your eye away just as you wanted to let go?
  - **The street:** watch the traffic over the first few floors. Say if a car drives through another, jumps, or stands on a crossing.
  - **The end:** did you notice the light running up the tower, and is it too long?
  - **Rumble:** with a gamepad, a clean landing, a cut and dead centre should each feel different. None should go on too long.
  - **Comfort:** the lightning should be soft. Say if it, or the flickering lights of a new floor, bothers you, and try reduced motion, which should stop both.
- **D39** `python tools/skyline_stack_shots.py --interface`: stages eighteen moments of the interface and saves a sheet (`interface.png`). Attach it. Then play five runs of Classic and one of Zen up to floor 50, and say:
  - **The first game:** did the three drawings tell you all you needed? Try it with a gamepad and with touch too: what to press should be named for what is in your hand.
  - **The plan at the top right:** is it clear that it is your floor from above? Did you look at it at all while you played?
  - **The shaft on the left:** did you notice how near the next height was, and where your best tower ended?
  - **Large letters:** did a new height, a tenth floor or a new best ever hide something you needed to see?
  - **When a run is over:** do the marks on the tower tell you something, and is there time to read them? Was the tip fair?
  - **Going on:** any key should go on after a second, and R should start again at once. Did you ever skip it by accident?
  - **Hints:** did one come at the right moment, or get in the way? None should come more than twice.
  - **Windows:** tile the window to half the screen, then make it as wide as you can. Nothing should overlap, and above the rooftops the clouds should reach both sides.
  - **Touch screen, if you have one:** the pause button is at the top right, and tapping it must not drop the floor.
  - **Reduced motion:** with it on, nothing in the HUD should roll, slide or bounce.
  - **The new sound:** listen for it when you pass your best. Does it fit the music?
  - **Launcher:** find Skyline Stack and look at its card and the backdrop.
- **D40** Skyline Stack's new numbers, which only made-up players have tried. Play ten runs of Classic and two of Zen, and say:
  - **How high:** write down the floors of each run. Made-up beginners get about 24, average players 50, and experts 128, in about a minute (experts 1:45).
  - **Late or early:** did your cuts fall mostly on the far side? Did the tip at the end say so, and did it help?
  - **From floor 36 on,** if you get there: does the slab getting faster feel fair? Above floor 46 floors grow back less and less. Did you notice, and did it annoy you?
  - **Letting go:** does the floor fall from exactly where you saw it? If you can, try it at 30 pictures a second too, or in a window on a slow computer.
  - **Pausing:** pause in the middle of a swing and go on. The slab should come in again, from the same side. Does that feel right, or odd?
  - **Zen:** is the most perfect landings worth playing for?
- **D41** `python tools/demos/tumble_block_target.py`: the Tumble Block target scene. Compare with `docs/remakes/media/tumble-block-target.jpg`, play a few levels (N opens the next one), look at each of the four places (1 to 4), and note the frame rate at 1080p in each. Meadow and Dusk should be the slowest. Also try `--look cast`, `--look bridge` and `--look twins`:
  - **Reading it:** can you tell at once where the floor ends, from all four sides (Q and E)? Name the level and the side if not.
  - **What floors do:** before you roll onto them, say what you expect of a round plate, a square plate, a cracked floor and the violet ring. Which one was a surprise?
  - **Bridges:** in `--look bridge`, can you see that something waits below, and which plate brings it up?
  - **Split in two:** in `--look twins`, do you know which cube you are moving?
  - **The lakes:** does anything out on the water pull your eye from the path? Lanterns, crystals and the lights in the ice are the ones to watch.
  - **Sharpness:** leaves, grass, carved lines and the threads of light in Neon should stand still while the view turns, with no shimmer or crawling.

- **D42** `python tools/tumble_block_shots.py`: stages fifteen moments of Tumble Block in the engine window, from the level select to the results, and saves a picture of each and a sheet (`places.png`) in `tumble-block-shots/`. Attach the sheet, and the frame rates it prints. Then play `arcadium --game block_roll`, at least the first eight levels and the first of each place you can reach:
  - **Loading:** say how long a level's name showed the first time you opened a place, and whether you ever saw it again after that.
  - **Level select:** move over the cards quickly, then stop on one. Its picture should show at once and turn into the live level beside the cards without a jump. Open it: the view should come over to it.
  - **Going on:** choose Next level on the results. It should rise out of its lake without a hitch.
  - **Falling:** roll off every kind of edge: outwards, into a hole, lying across it, and upright onto a cracked floor. The block should never go through a pillar that still stands.
  - **Which end is which:** follow the cyan end through a few rolls. Does the block ever seem to swap its ends?
  - **Every way in:** play with the keyboard, by swiping with the mouse, and with a gamepad or touch screen if you have one. The cards, Play, the round buttons and the arrows should be hit where you see them, also after resizing the window and in fullscreen.
  - **Window shapes:** try a narrow and a very wide window. No level should be cut off, and there should be lake or land all the way to the edges.
  - **Reduced motion:** levels should no longer rise or turn, and the view should stay still.
- **D43** `python tools/tumble_block_shots.py --feel`: stages twelve moments of how Tumble Block feels and saves a sheet (`feel.png`). Attach it. Then play the first level or two of each place you can reach with headphones, and say:
  - **The block:** does it sound and look heavy? With your eyes shut, could you tell whether it came to rest standing or lying?
  - **Repeats:** a level can take 30 rolls. Does any sound get on your nerves by then? Did you hear a loop start again?
  - **The four lakes:** which one sounds best, and which one worst?
  - **Company:** when you hear a fish, a frog, a dragonfly or the ice, can you find it? Does anybody ever pull your eye from the path, or swim through a pillar?
  - **Clay:** lie across an orange floor. Do the creak and the crumbs tell you not to stand on it?
  - **Undo:** take back ten moves quickly. The block should follow without falling behind, and it should look like the same roll backwards.
  - **Giving floors:** does a floor that gives ever look as if it were about to break?
  - **The way home:** is the wave of light and the gold dust easy to see, and is it over soon enough?
  - **Rumble:** with a gamepad, a landing, a plate, creaking clay and a fall should each feel different. None should go on too long.
  - **Reduced motion:** floors, fish, birds and snow should stay still, and every sound should still be there.
- **D44** `python tools/tumble_block_shots.py --interface`: stages twelve moments of the interface and saves a sheet (`interface.png`). Attach it. Then play at least the first eight levels, and one that you clear with too many moves on purpose, and say:
  - **The first level:** did you know what to do without reading How to play? Try it with a gamepad and with touch too: what to press should be named for what is in your hand.
  - **The way of stones:** is it clear that each stone is a move, and where the stars are lost? Did you see one fall, and come back when you took the move back?
  - **Something new:** in levels 1, 7, 8, 13 and 19, does what is pointed out tell you enough? Does it ever cover a floor you need to see?
  - **The dial at the lower left:** did you look at it at all, and did it help after a turn?
  - **When the block is home:** is the tip fair, and do the gold and grey moves tell you where you went wrong? Are the stars too slow or too quick?
  - **Going on:** press Enter as soon as the panel is there. Did you ever go on by accident, or have to wait?
  - **Level select:** go back to it after a clear. New stars should arrive on the card, then the next lock opens. Did you notice?
  - **Gamepad:** play a level from start to finish without the keyboard, with A, B, X, Y, View, LB and RB. Does any button do something you didn't expect?
  - **Touch screen, if you have one:** are the four arrows easy to hit, and do they point where the block goes? In the level select, the first tap shows a level and the second plays it.
  - **Hints:** did one come at the right moment, or get in the way? None should come more than twice.
  - **Windows:** tile the window to half the screen, then make it as wide as you can. Nothing should overlap.
  - **Reduced motion:** with it on, nothing in the HUD should fly, roll or bounce.
  - **The notes of the stars:** do they fit the music?
  - **Launcher:** find Tumble Block and look at its card and the backdrop.
- **D45** Tumble Block, after its playtest. Play one whole place that is new to you, from its first level to its last, and say:
  - **The order:** did each level feel a little harder than the one before? Name any that felt too easy or too hard where it stands, and how long the longest one took.
  - **Falls:** roll over an edge on purpose, on a cracked floor too, and with one of two cubes. The block should come down where it stood before, and nothing else should have changed.
  - **Hints:** ask for one. Is it clear that the third star is gone, and how to get it back?
  - **Quick hands:** play a level you know as quickly as you can. Did the block do exactly what you typed? Did it ever feel out of your hands?
  - **A key held down,** or the stick of a gamepad: the block should roll on and stop at the edge.
  - **Fracture (level 23):** is it clear that the red floors have to be crossed lying down?
  - **If you had played before:** open the level select once. Your stars should be with the same levels as before, under their new numbers.
- **D46** `python tools/demos/neon_arena_target.py`: the Neon Arena target scene, with the real game in it. Compare with `docs/remakes/media/neon-arena-target.jpg`, play for a few minutes with the mouse, look at each of the four yards (1 to 4), and note the frame rate at 1080p. Also try `--look cast`, `--look wells` and `--look bomb`, and press Space in the middle of a crowd:
  - **Finding your ship:** in the thick of it, did you ever lose sight of it? In which yard?
  - **Telling them apart:** could you always say what was coming at you? Did a painted advertisement, a mirror image in a puddle or a letter of the sign ever pass for an enemy?
  - **Aiming:** do the shots go exactly where the pointer is, at the far edge of the field as well as at the near one?
  - **The tilt:** does the field feel as fast at the far edge as at the near one?
  - **The net:** does it show where a gravity well pulls, or does it get in the way?
  - **The light:** is the ground too dark, too bright, or too busy? Say which yard.
  - **Sharpness:** wires and thin tubes should stay smooth while they move, with no shimmer or crawling.
- **D47** `python tools/neon_arena_shots.py`: stages eighteen moments of Neon Arena in the engine window, from the first move to the results, and saves a picture of each and a sheet (`arena.png`) in `neon-arena-shots/`. Attach the sheet, and the frame rates it prints, above all for `crowd` and `bomb`. Then play `arcadium --game neon_arena`, a few runs of Survival and one of Waves until you have seen at least two yards:
  - **Loading:** say how long the letters of the sign showed before the first game, and whether you ever saw them again after that.
  - **Another yard:** after five waves or levels the lights go out and the next yard comes on. Was there a hitch? Did you lose sight of anything in the dark?
  - **Aiming:** do the shots go exactly where the pointer is, in a window, in fullscreen, and after resizing?
  - **In a crowd:** did anything ever hide an enemy or your ship: sparks, points, the net, a bomb's rings?
  - **Points:** is it clear what you got for what? Did you notice a bonus bomb, an extra ship and a higher multiplier without looking for them?
  - **Every way in:** play with keyboard and mouse, with the arrow keys instead of the mouse, and with a gamepad or a touch screen if you have one. On a touch screen, both sticks and the bomb should work at the same time.
  - **Window shapes:** try a narrow and a very wide window. The whole field and the sign should always be in view, with ground all the way to the edges.
  - **Reduced motion:** the view should stay still, and nothing should flash white.
- **D48** `python tools/neon_arena_shots.py --feel`: stages fifteen moments of how Neon Arena feels and saves a sheet (`feel.png`). Attach it. Then play Waves until you have seen at least two yards, and a few runs of Survival, with headphones, and say:
  - **Shots:** you hear them all the time. Do they get on your nerves after ten minutes? Do they drown out anything that matters?
  - **What is coming:** with your eyes on your ship, can you hear that something is about to appear, and on which side? Can you hear that a gravity well is near?
  - **Each its own:** can you tell by ear whether a diamond, a pinwheel, a splitter or a snake has broken?
  - **The ship:** does it feel light and quick, or does the banking make it look slow to answer? Does the flame help you see where you are going?
  - **Flicker:** a tube with one hit left flickers. Did you notice, and did you ever lose sight of one?
  - **The lights:** when a smart bomb dims the yard, and when the lights go out between two yards, do you always see what is after you?
  - **Broken glass:** did you ever fly to a splinter because you took it for a gem?
  - **Company:** when you hear the cat, the ball or the train, can you find them? Does anybody ever pull your eye from the fight?
  - **The four airs:** which one sounds best, and which one worst? Did you hear a loop start again?
  - **Rumble:** with a gamepad, a splitter, a gravity well, a smart bomb and a lost ship should each feel different. Does the soft pull near a well help or annoy?
  - **Reduced motion:** nothing should flicker or rock, nobody should come by, and every sound should still be there.
- **D49** `python tools/neon_arena_shots.py --interface`: stages twelve moments of the interface and saves a sheet (`interface.png`). Attach it. Then play a few runs of Survival and one of Waves, and say:
  - **The first game:** did you know what to do without reading How to play? Try it with a gamepad and with touch too: what to press should be named for what is in your hand.
  - **The multiplier:** did you ever look at it in a fight, and did it make you go for gems? After a lost ship, did you notice what it cost?
  - **The three bars under the score:** is it clear, without being told, that they lead to a smart bomb and a ship? Did you see the new one fly over?
  - **Words on the field:** did "2 ships left", a new wave or a new best ever hide something you needed to see?
  - **A new kind of enemy:** did the small sign beside it help, or get in the way?
  - **Hints:** did one come at the right moment? None should come in more than two games.
  - **When a run is over:** is the tip fair? Do you understand the line of the multiplier and the marks under it? Is there too much on the panel?
  - **Going on:** keep firing while you lose the last ship. Did you ever go on by accident, or have to wait? Does R start the next run at once?
  - **Gamepad:** try LB and RB for a smart bomb. Did you ever set one off without meaning to?
  - **Touch screen, if you have one:** are the smart bomb and the pause button easy to hit, and never by accident?
  - **Windows:** tile the window to half the screen, then make it as wide as you can. Nothing should overlap.
  - **Reduced motion:** with it on, nothing in the HUD should fly, fall or bounce.
  - **The sound of a new best:** does it fit the music?
  - **Launcher:** find Neon Arena and look at its card and the backdrop.
- **D50** Neon Arena, after its playtest. Play Survival until your best stops going up quickly, and Waves until you have seen wave 15 or run out of patience, and say:
  - **How long a run is:** note the time, level and score of five runs of Survival. Did the last minute feel like you had lost control, or like you could have done better?
  - **Extra ships:** the first comes at 75,000 points, the next at 225,000, then 525,000. Did you notice that each takes longer, and did it seem fair? The bars under the score fill more slowly after every ship.
  - **Smart bombs:** use one early, as soon as it gets crowded, not only at the last moment. Do the three quiet seconds after it feel like a relief, or like a gap? Did you see that a new ship keeps the bombs you had saved?
  - **A new ship:** were you ever hit right after its protection ended, with no way to get out? When something sits on top of it, the ring stays until you are free, for a second at most. Was that clear?
  - **Waves:** which wave was the hardest? Name any that felt too easy or too hard for where it comes.
  - **The daily challenge:** if somebody else can play the same day, compare what came in the first two minutes. It should be the same, in the same order.
  - **A slower or faster screen:** if you can, play once at 30 and once at 120 pictures a second or more. Firing should feel the same.
- **D51** `python tools/demos/ember_depths_target.py`: the Ember Depths target scene, with the real game in it. Compare with `docs/remakes/media/ember-depths-target.jpg`, walk about for a few minutes, press N to see each of the four realms (floors 1, 4, 6 and 9), and note the frame rate at 1080p, above all on floors 6 to 8, where the water mirrors. Also try `--look warden`, `--look eater`, `--look dark` and `--look cast`:
  - **The dark:** is it black enough to feel like a dungeon, and still light enough to play? Say on which screen. Can you make out the rooms you have left?
  - **Secrets:** did you ever see an edge, a glow or a shadow of something you had not found yet?
  - **Oil:** hold P until the lantern is nearly out. Does the picture draw in smoothly, and does it make you nervous?
  - **Walls:** they sink where they would hide a floor. Did that ever confuse you about where you can walk?
  - **Telling them apart:** could you name every creature at the edge of the light? Which two did you mix up?
  - **Danger:** let a Moss Brute rear up, or the Warden lower its horns. Is it clear which tiles to leave?
  - **Pointing:** click on tiles near the edges of the picture. Do you walk to the one you clicked?
  - **Shadows:** walk past a pillar and past a creature. Do the shadows turn smoothly, without crawling or flicker?
- **D52** `python tools/ember_depths_shots.py`: stages eighteen moments of Ember Depths in the engine window, from the first floor to the results, and saves a picture of each and a sheet (`depths.png`) in `ember-depths-shots/`. Attach the sheet, and the frame rates it prints, above all for `sunken` and `fire`. Then play `arcadium --game depths` for a few runs, until you have seen floor 6 or given up, and say:
  - **Loading:** how long did the flame burn before the first floor? Did you ever have to wait at the stairs?
  - **Stairs:** was there a hitch as you came to a new floor, above all to floors 4, 6 and 9, where another realm begins?
  - **Walking:** hold a direction, tap it, and walk on the slant with two arrow keys. Did you ever go where you did not mean to?
  - **Danger:** did anything ever hit you that you could not see coming? What was it?
  - **Finds:** could you tell a potion, a scroll, a weapon and an armour apart on the floor and in the pack?
  - **Clarity:** when you find that potion, is it clear whom you see and whom you only feel?
  - **Every way in:** play a floor with the keyboard, one with the mouse alone, and one with a gamepad or a touch screen if you have one.
  - **Window shapes:** try a narrow and a very wide window. Nothing should be cut off or lie over anything else.
  - **Reduced motion:** the picture should not shake, and the lantern should not flicker.
- **D53** `python tools/ember_depths_shots.py --feel`: stages fifteen moments of how Ember Depths feels and saves a sheet (`feel.png`). Attach it. Then play a few runs with headphones, if you can as far as floor 6, and say:
  - **Blows:** do you hear a blow exactly when you see it land? Try a slow and a fast weapon, and hold a direction against somebody strong. Did the game ever feel slow to answer?
  - **Shots:** when a Glim Mage shoots, does it hurt when the bolt arrives, not before?
  - **Steps:** you hear them all the time. Do they get on your nerves after ten minutes? Can you hear which realm you are in, and what you wear?
  - **Who is it:** with your eyes closed, can you tell a Gloomling, a Scuttler, a Powder Keg and a Moss Brute apart?
  - **What is coming:** did you ever miss that a Brute reared up, a fuse burned or the Warden lowered its horns?
  - **The lantern:** does its swing look right as you set out, turn and stop? Do the swaying shadows ever make you dizzy?
  - **The camera:** with the keyboard it leans to where you go. Pleasant, or too much? With a mouse it should hold still: do you always hit the tile you point at?
  - **Company:** did you see the moth, a rat, bats and a fish? Did you ever take one of them for an enemy?
  - **The four airs:** which one sounds best, and which one worst? Did you hear a loop start again?
  - **Low oil:** does the guttering make you nervous before you look at the number? And how is the dark?
  - **Rumble:** with a gamepad, a blow you deal, one you take, a blast and a falling boss should each feel different.
  - **Reduced motion:** nothing should swing or lean, nobody should come by, and every sound should still be there.
- **D54** `python tools/ember_depths_shots.py --interface`: stages twelve moments of the interface and saves a sheet (`interface.png`). Attach it. Then play a few runs, and say:
  - **The first game:** did you know what to do without reading How to play? Try it with the mouse, a gamepad and touch too: what to press should be named for what is in your hand.
  - **The lantern in the corner:** did you know how much light was left without reading the number? Is its swing pleasant, or does it draw your eye away?
  - **Who is near:** did the list ever warn you before you saw it on the floor? In a crowd, is the right one at the top?
  - **Somebody new:** did the introduction help, or get in the way? Did any stay too long?
  - **Hints:** did one come at the right moment? None should come in more than two games.
  - **Unknown potions:** did you look at what one may be before you drank it, and did it change what you did?
  - **Weapons and armour:** is Better or Weaker always what you would say yourself?
  - **The big plan:** find the stairs, go somewhere else, press M and Enter. Do you get there? Click on a far room as well.
  - **When a run is over:** is the tip fair? Do you understand the two lines and the ten plans? Is there too much on the panel?
  - **Going on:** keep pressing while you die. Did you ever go on by accident, or have to wait? Does R start the next run at once?
  - **Windows:** make the window narrow and upright, then as wide as you can. Nothing should overlap.
  - **Reduced motion:** with it on, nothing in the interface should fly, swing or grow.
  - **The sound of a new best:** does it fit the music?
  - **Launcher:** find Ember Depths and look at its card and the backdrop.
- **D55** Ember Depths, after its playtest. Play until you have reached floor 7 or run out of patience, and say:
  - **How far you get:** note the floor and score of five runs, and what ended each. Could you have done better, or did it feel like bad luck?
  - **Glim Mages:** did a bolt ever come from somebody you could not see? None should. Once a mage stands in your light you have a turn: did you use it, and was it enough?
  - **Hollow Callers:** did you go for the caller, or fight its imps? Did you notice that imps bring no points?
  - **The bosses:** you can walk past both. Did you know? Did 1,000 points make you want to fight?
  - **Far down:** with good armour, do brutes and mimics still worry you on floors 8 to 10? Too much?
  - **The oil:** did it run out? If so, did you see it coming, and what would you do differently?
  - **The Sunken Halls** (floors 6 to 8) are the hardest to draw. Turn on Show FPS (F3) and note the lowest number there.
  - **The daily challenge:** if somebody else can play the same day, compare the first floor. It should be the same.
- **D56** `python tools/demos/astro_drift_target.py`: the Astro Drift target scene, with the real game in it. Compare with `docs/remakes/media/astro-drift-target.jpg`, play for a few minutes, press 1 to 5 to see each of the five places, and note the frame rate at 1080p. Also try `--look crowd`, `--look edge`, `--look dawn` and `--look cast`:
  - **Rocks:** do they look like stone in the sun, and round? Is the dark side ever too dark to see where the rock ends?
  - **Size:** can you tell large, medium and small apart without thinking, by colour alone as well?
  - **The edge:** when something comes round, did you see it coming? Did you ever steer round a repeat that was not there?
  - **Finding your ship:** after a jump (X), how long do you look for it? Over which world is it hardest?
  - **Their shots:** did one ever hit you that you had not seen? In which place?
  - **The worlds:** is any of them so bright or busy that it gets in the way?
  - **Shape of the window:** make it as wide as you can, then narrow and upright. Is the field always whole, and are the repeats clearly darker?
- **D57** `python tools/astro_drift_shots.py`: stages eighteen moments of Astro Drift in the engine window, from the first move to the results, and saves a picture of each and a sheet (`drift.png`) in `astro-drift-shots/`. Attach the sheet, and the frame rates it prints, above all for `crowd` and `trip`. Then play `arcadium --game astro_drift`, a few runs of Classic until you have seen at least two places, and one of Zen:
  - **Loading:** say how long it took until the first game could be played, and how long until the world came out of the dark. Was there a hitch when it did?
  - **Another place:** after wave 3 the stars draw out and the next world slides in. Did it stutter? Did you lose sight of your ship?
  - **The next wave:** did you see its rocks rise before they could touch you? Did one ever start too close?
  - **The edge:** when something breaks right at the edge, is it clear on both sides? Did a saucer ever hit you from the other side of the screen? It should not.
  - **Hyperspace:** did you see the risk in the corner before you jumped, and when you could jump again?
  - **Aiming:** does the ship turn exactly to the pointer, in a window, in fullscreen, and after resizing?
  - **Every way in:** play with the arrow keys alone, with the mouse, and with a gamepad or a touch screen if you have one. On a touch screen, steering and both buttons should work at the same time.
  - **Zen:** does the light move so slowly that you never see it move, and is it clearly different at the end?
  - **Reduced motion:** the view should stay still, and one place should fade into the next.
- **D58** `python tools/astro_drift_shots.py --feel --size 3840x2160`: stages eighteen moments of how Astro Drift feels and saves a sheet (`feel.png`). Attach it. Then play a few runs with headphones, if you can as far as wave 7, and one of Zen, and say:
  - **The tug:** does it feel like something with weight, and still answer at once? Is the lean in a turn right, or too much?
  - **The engine:** does it get on your nerves after ten minutes? Do you like how it lights and goes out?
  - **Shots:** you hear them a lot. Are they too loud, or too much alike?
  - **Rocks:** with your eyes closed, can you tell a large one from a small one, and stone from ice? Do hearts that climb a scale make you want to be quick?
  - **Saucers:** do you know which of the two is there before you see it, and from which side it comes? Did you see its lamps gather before it fired?
  - **Close shaves:** do you hear one when it is one? Did you ever hear one and not know why?
  - **Hyperspace:** do you hear when you can jump again?
  - **Company:** did you see the train, a crack in the ice, the comet, a mountain blowing up, the rays, a rocket and the station? Did you ever take one of them for a rock or a saucer?
  - **The five airs:** which one sounds best, and which one worst? Did you hear a loop start again?
  - **The camera:** it leans a little after the tug. Pleasant, or too much? With a mouse, do you always hit where you point?
  - **Rumble:** with a gamepad, a small rock, a large one, a jump and a lost ship should each feel different.
  - **Reduced motion:** nothing should lean or swing, nobody should come by, and every sound should still be there.
- **D59** `python tools/astro_drift_shots.py --interface`: stages twelve moments of the interface and saves a sheet (`interface.png`). Attach it. Then play a few runs of Classic and one of Zen, and say:
  - **The first game:** did you know what to do without reading How to play? Try it with the mouse, a gamepad and touch too: what to press should be named for what is in your hand.
  - **Over the field:** can you read your score and your ships without looking for them? From the sofa as well?
  - **The dial:** did you understand its red part without being told? Did you watch the needle, and did you believe it when a jump went wrong?
  - **The radio:** did you notice when it said something? Was it ever in the way, or too late?
  - **Words between two waves:** did they ever cover a rock? They should be gone before one gets there.
  - **A new saucer:** did the introduction help, or get in the way?
  - **Hints:** did one come at the right moment? None should come in more than two games.
  - **When a run is over:** is the tip fair? Do you understand the way you flew, and what took each ship? Is there too much on the panel?
  - **Going on:** keep firing while your last ship goes. Did you ever go on by accident, or have to wait? Does R start the next run at once?
  - **An extra ship:** clear a wave without losing one just before a round 10,000. The ship should come with the bonus.
  - **Windows:** make the window narrow and upright, then as wide as you can. Nothing should overlap, and nothing but points should lie over the field while you fight.
  - **Reduced motion:** with it on, nothing in the interface should fly, spin or spell itself out.
  - **The sound of a new best:** does it fit the music?
  - **Launcher:** find Astro Drift and look at its card and the backdrop.

- **D60** Astro Drift, after its playtest. Play five runs of Classic and three of Zen, and say:
  - **How far you get:** note the score, the wave and the length of each run, and what took your last ship. Did it feel fair?
  - **The waves:** each place has three kinds now: rocks from everywhere, then a stream that all goes one way, then rubble. Did you notice without reading it? Did you fly differently in each? From wave 14 on there are two streams that go opposite ways.
  - **Jumps:** when a jump goes well, you should come out where there is room. Were you ever hit right after one? Do you trust the dial more now?
  - **Extra ships:** the first five come every 10,000 points, later ones every 20,000. Could you tell from the bar when the next one is due?
  - **Zen:** the multiplier goes up to ×10 now, and a lost ship halves it. Did you reach it? After how long, and did you hold it?
  - **Firing:** hold the button down. The rhythm should be steady, and the same on every computer.
  - **A slow computer:** if you can, play at 4K with the graphics on High until it stutters. Shots should still hit what they touch, and the ship should turn as fast as before.
  - **Saucers:** leave the last small rock of a wave alone and wait for saucers. Is that worth it to you? It should not be.
  - **The daily challenge:** if somebody else can play the same day, compare the first three waves. They should be the same.

- **D61** Astro Drift's deeper picture. Run `python tools/astro_drift_shots.py` and attach the sheet (`drift.png`) and the frame rates it prints. Then play three runs of Classic, if you can as far as wave 10, and one of Zen, and say:
  - **Frame rate:** does it stay at 60 at your window's size, on every graphics setting? Watch the moment when many rocks break at once, and the flight to the next place. If not, say which setting does.
  - **Loading:** how long until you can play, the first time and the second? Is the world there at once?
  - **Depth:** does it look like space with something at every distance? Does the camera's swing after your ship feel good, or does it make you uneasy?
  - **The start:** the camera comes up from beside your ship. Is it out of the way before it matters?
  - **Aiming with the mouse:** the field leans further back than before. Do you still hit what you point at, at the far edge too?
  - **What can hit you:** did you ever lose a ship to something you did not see, in a fire, before the far sun, or among the rocks of the belt? Did you ever take a rock of the belt for a real one?
  - **Fire, waves and trail:** too much, too little, or right? And with Reduced motion on: nothing should bend, swing or leave a trail.
  - **The worlds at 4K,** if you have such a screen: are they sharp, and does anything flicker or crawl?

- **D62** `python tools/demos/paddle_duel_target.py`: the Paddle Duel target scene, with the real game in it. Compare with `docs/remakes/media/paddle-duel-target.jpg`, play a match in each of the four rooms (1 to 4), and note the frame rate at 1080p. Also try `--look long`, `--look serve`, `--look goal` and `--look cast`:
  - **The ball:** can you always follow it, also when it is fast and at the far rail? Does its light ever get in your way? Do its colours tell you how fast it is?
  - **The angle:** you look at the court from a chair now, not from straight above. Do you misjudge where the ball will arrive, and more often at the far side than at the near one?
  - **Your paddle:** is it large enough to aim with? With the mouse, does it go exactly where you point, in every corner?
  - **Shrinking paddles:** keep a rally going for 18 hits (H helps). Did you notice that both paddles got shorter, and why, without being told?
  - **Who sits across:** do you like them? Do they ever draw your eyes from the ball? Which of the three do you like least?
  - **The rooms:** is any of them too dark on your screen, or so bright or busy that it gets in the way?
  - **Shape of the window:** make it as wide as you can, then narrow and upright. Is the whole table always there?

- **D63** `python tools/paddle_duel_shots.py`: stages fifteen moments of Paddle Duel in the engine window, from the first move to the results, and saves a picture of each and a sheet (`duel.png`) in `paddle-duel-shots/`. Attach the sheet, and the frame rates it prints, above all for `long` and `point`. Then play `arcadium --game paddle_duel`, a match in each of the four modes:
  - **Loading:** say how long it took until the first match in each room could be played. Does a rematch begin at once?
  - **The mouse:** move it fast from one rail to the other and stop. Does the paddle stop where you point, without swinging past? Try it in a window, in fullscreen, and after resizing.
  - **Every way in:** play with the keys, with the mouse, and with a gamepad if you have one (stick and cross). If you have a touch screen, play 2 Players on it with somebody. Does each finger keep its own paddle, also when it crosses the middle?
  - **Starting:** moving the mouse should move your paddle and not begin the match.
  - **A lost point:** did you see where the ball went? Was it back in the middle well before the next serve?
  - **The far rail:** do you misjudge the ball there more often than at the near one?
  - **What is said:** did you see match point, whose point it was, and how long the rally was, without losing the ball from your eyes?
  - **Reduced motion:** the view should stay still, and so should the cat.
- **D64** `python tools/paddle_duel_shots.py --feel --size 3840x2160`: stages eighteen moments of Paddle Duel's feel and saves a picture of each and a sheet (`feel.png`) in `paddle-duel-shots/`. Attach the sheet. Then play `arcadium --game paddle_duel` with sound, ideally with headphones and a gamepad, a match in each of the four modes:
  - **The ball:** does it sound like glass on leather and wood? Does the ring that climbs with every hit help you to feel how long a rally is, or does it get on your nerves after ten matches?
  - **Rolling:** can you hear where the ball is and how fast? Is it ever louder than the hits?
  - **Hits:** does your paddle have weight? Can you hear and feel the difference between its middle and its brass end, and between a straight ball and a swipe?
  - **The rooms:** is each quiet enough under the music and still there? Say which one is too loud or too soft.
  - **Whoever sits across:** are the bellboy, the croupier and the maestro fun to beat, and annoying when they win? Does anything they do take your eyes off the ball?
  - **The cat:** does it look alive? Does it say too much?
  - **Visitors:** stay in each room until you have heard everything twice. Did you find each of them by ear? Did any of them get in the way of the match?
  - **The camera:** it leans after a lost ball and comes back before the serve. Is that comfortable over a whole match? While the ball is in play it must not move at all.
  - **Rumble:** your hits, a point, a lost point, a serve, the clicks of a long rally, both ends of a match. What is too strong, and what don't you feel? In 2 Players with one gamepad, only the first player's should shake; with two, see D66.
  - **Reduced motion:** nobody should lean, nod or come by, and the sounds should all still be there.
  - **A window wider than 16:9,** if you have the screen for it: can you see the bird, the gull and the evening boat?
  - **The classic window:** play one match with `arcadium --classic --game paddle_duel`. The sounds and the rumble should be the same.

- **D65** `python tools/paddle_duel_shots.py --interface --size 3840x2160`: stages ten moments of Paddle Duel's interface and saves a picture of each and a sheet (`interface.png`) in `paddle-duel-shots/`. Attach the sheet. Then play `arcadium --game paddle_duel` as if you had never seen it, at least four matches against one opponent and two against somebody beside you:
  - **The start:** did the three drawings tell you what you needed? Were you done reading before you wanted to play? From the fourth match on they are gone: do you miss them?
  - **While you play:** do you know how it stands without looking away from the ball? Is anything ever in the way?
  - **Reading:** which words are too small from where you sit? Try it from a sofa too, if you can.
  - **Between two points:** do you have the time to read how the last one was made?
  - **Hints:** which ones came? Did they come at the right moment, and did they help?
  - **The end of a match:** does the panel come too soon, too late, or just right after he has run down? Did you ever skip it by accident? Is what it says about the match true?
  - **The photograph:** does the picture stop for a moment while it is taken, about a second and a half after the last point? Is he well in it, in all three rooms?
  - **Your best:** win a match, then win one by more. Is the new result there as your best, on the panel, on the results and before the next match? If you have a save from before, its best says Won until you win again.
  - **The longest rally:** can you hear and feel it when you pass it?
  - **Going on:** try a key, a click, a tap, a button, Esc and R at the end.
  - **Touch:** does the pause button work, and is it ever pressed by accident?
  - **Shape of the window:** narrow and upright, and as wide as you can. Does anything overlap or leave the window?
  - **Reduced motion:** numbers should change without rolling, and panels should be there at once.
  - **Other games:** finish a run of Astro Drift, Neon Arena, Ember Depths and Skyline Stack. Behind the results, only the place should be left of the panel about the run.

- **D66** Paddle Duel, after its playtest. Play five matches against each of the three opponents, and say:
  - **How it went:** note the result and the length of each match. Which opponent is a fair one for you? Is there one between too easy and too hard?
  - **Good hits:** a ball off the end of your paddle flies faster now, and a curved one is harder for him. Do you win points with them? Do you use them more than before?
  - **Making him run:** send the ball from one side to the other for a while. Can you tell that he gets worse?
  - **The maestro** curves the ball himself now, about three times in ten, with a swing of his paddle. Do you see it coming? Is it fair?
  - **The bellboy:** serves are slower at his table. Is he a good place to begin, or dull?
  - **Playing it safe:** play one match against the maestro in which you only ever return the ball with the middle of your paddle. It should at least take long.
  - **What is said at the end:** did you ever read the same tip twice in a row? You should not. Did any of them help?
  - **Two gamepads,** if you have them, in 2 Players: whoever touches one first is Player 1. Does each move the right paddle, and shake only for its own player? Does the start name both? Pull one out in the middle of a rally: the match should wait, and go on as before once it is plugged in again.
  - **A gamepad that only lies there:** plug two in and use only one. It should be Player 1's.
  - **A slow computer:** if you can, play at 4K with the graphics on High until it stutters. He should be as good as before, and no better.
- **D67** Paddle Duel's lacquer and light. Run `python tools/paddle_duel_shots.py` and `python tools/paddle_duel_shots.py --feel`, attach both sheets and the frame rates, then play a match in each room:
  - **What things are made of:** look at the wood, the brass, the velvet, the carpet and the cat. Does anything look like plastic, or flicker as the camera sways?
  - **The varnish:** can you see the ceiling and the windows in the table? Do they ever make the ball hard to find?
  - **Light in the inlays:** it runs out from every hit. Is it too much in a fast rally, or too little to notice?
  - **A long rally:** the room gets darker from the sixth hit on. Do you notice it? Does it help?
  - **The last ball** of a match goes over the edge in slow motion. Does it feel good, also when you lose? Is it too long?
  - **By a hair:** does the sound of a near miss come when you think it should?
  - **Hard hits:** is the thud right on speakers and on headphones?
  - **Speed:** this picture costs more than the one before. Note the frame rate on High in all four rooms, at the size of your screen, and once more on Medium.
- **D68** `python tools/demos/blockfall_target.py`: the Blockfall target scene, with the real game in it. Compare with `docs/remakes/media/blockfall-target.jpg`, play a little in each of the six halls (1 to 6), and note the frame rate at 1080p. Also try `--look high`, `--look clear`, `--look close` and `--look stones`:
  - **Speed:** the stones are what costs most here. Note the frame rate with an empty window (`--look empty`) and with a full one (`--look high`), at the size of your screen.
  - **Clear at a glance:** can you always see at once where the piece in your hand is, and where it would land? In which hall is it hardest?
  - **The seven stones:** do you ever take one kind for another? If you or somebody you know can't tell red from green well, are the cuts enough?
  - **The coloured light:** do you notice that the stack lights the floor? Does it ever draw your eyes from the game?
  - **A full row** (L lets one go): is it too bright on your screen?
  - **The halls:** which one do you like least, and is any of them too dark or too busy?
  - **Shape of the window:** make it as wide as you can, then narrow and upright. Are the field, the piece you hold and the next five always there?
- **D69** `python tools/blockfall_shots.py`: stages sixteen moments of Blockfall in the engine window, from the first piece to the results, and saves a picture of each and a sheet (`blockfall.png`) in `blockfall-shots/`. Attach the sheet, and the frame rates it prints, above all for `full`, `burn` and `change`. Then play `arcadium --game blockfall`, Marathon as far as you get and Ultra once:
  - **Loading:** say how long it took until the first piece could fall. Does playing again begin at once?
  - **Does it play as before?** Compare with `arcadium --classic --game blockfall`. Do moves, turns and drops come as fast as you press, and does the piece ever seem to be somewhere else than it is?
  - **The thirtieth line:** the hall changes while you play. Did the picture stop for a moment? Did it take your eyes off the next piece?
  - **A full row:** is it too bright, or do four rows feel like too little?
  - **What is told under the window:** did you read it without losing the piece? Did you miss that it isn't in the middle any more?
  - **Every way in:** play with the keys, a gamepad if you have one, and the buttons with a mouse. If you have a touch screen, play with two thumbs: hold a direction and turn at the same time.
  - **Ultra:** did you look at the moon or the sand to see how much time was left, or only at the clock?
  - **Stacked out:** the stones go dark from below. Is it clear that the run is over?
  - **Reduced motion:** the view should stay still, and one hall should fade into the next.
- **D70** `python tools/blockfall_shots.py --feel`: stages twelve moments of Blockfall's Feel phase and saves a picture of each and a sheet (`feel.png`) in `blockfall-shots/`. Attach the sheet, and the frame rates it prints. Then play `arcadium --game blockfall` with sound, through at least two halls, and Ultra once. Nobody has listened to any of this yet:
  - **The stones:** does a dropped piece sound and look heavy, and is a long drop heavier than a short one? Is any sound tiring after ten minutes?
  - **The notes:** each kind of stone has one. Do they go with the music, or do you want them quieter?
  - **The halls:** is any of them too loud, or can't you hear it at all? Does it change too suddenly when the hour changes?
  - **Whoever comes by:** who did you see, and did any of them take your eyes off the piece? Did you hear them from the side you saw them on?
  - **The jolt after a drop:** too much, too little, or did you not notice it? Is it still fine after ten minutes?
  - **Keys while rows burn:** press a direction or a turn while a row burns. Does the next piece do it, and is that what you wanted? Did a piece ever do something you didn't expect?
  - **The hot frame:** fill a row with several pieces one after the other. Did you see it without looking for it?
  - **A nearly full window:** does it groan and get darker in time to warn you, and can you still tell the stones apart?
  - **Gamepad:** does it shake with drops and rows, and is any of it too much?
  - **Did the picture ever stop** for a moment, above all shortly before or after a new hall?
  - **Reduced motion:** nobody should come by, and nothing but the pieces and the splinters should move.
- **D71** `python tools/blockfall_shots.py --interface`: stages twelve moments of Blockfall's interface and saves a picture of each and a sheet (`interface.png`) in `blockfall-shots/`. Attach the sheet. Then play `arcadium --game blockfall` with the mouse alone, and on a touch screen if you have one, a few runs each. Made-up fingers have tried this, but no real ones:
  - **Dragging:** does the piece go where you want it, to the column? Is it ever one too far, or late?
  - **Flicking down:** does it always drop when you mean it, and never when you only pull? Did it land in the column you saw it over?
  - **Tapping:** does it turn the way you expect on both halves of the screen? Did a tap ever move the piece as well?
  - **The next piece:** after a pull or a drop, did the next one ever do something you didn't ask for?
  - **Wheel and right click:** do they turn and hold? Does one click of your wheel turn once?
  - **The buttons:** do they go quiet when you lead a piece, and come back when you want them?
  - **The panel before a run:** did you read it? Can somebody who has never played this begin with it alone? Look at it in the first run and in the fourth.
  - **Hints:** did one come at a bad moment, or tell you something you already knew?
  - **The panel at the end:** is the title right, and is the tip true? Is it over too soon, or in your way? Try R, and a key.
  - **Your best:** play until you pass it. Did you notice, and did it take your eyes off the piece?
  - **Shape of the window:** make it narrow and upright, then as wide as you can. Is every text easy to read, also on the panel at the end?
  - **The launcher:** does the new picture say what the game is, also when it is small?
  - **Reduced motion:** nothing in the panels should slide, swell or count.
- **D72** Blockfall's playtest: `python tools/blockfall_playtest.py --only building,gestures,check` (about a minute). Attach what it prints. "The longest five" under "A hall is being built" should stay under about 25 ms on a fast computer, and all the runs in "Against the whole program" should come out the same. Then play `arcadium --game blockfall`:
  - **Tapping left and right:** does one tap always move the piece by one column? Try short taps and slow ones, for a whole run. After ten taps the game has adapted to you. Does holding a key still make the piece slide as soon as you want it to?
  - **Flicking:** twenty times in a row, with the mouse and with a finger if you have a touch screen. Did every one of them drop the piece? Did a slow pull ever do so?
  - **At high speed:** did a key ever drop a piece that you didn't mean to let go? And did the game ever not take a drop that you did mean?
  - **How far do you get?** Tell us the lines and minutes of your first three runs, and of three later ones, and how often you have played such games before. The table under "How far players get" in `docs/remakes/blockfall.md` is a guess that only real players can put right.
  - **The later halls:** did you get to see them? Would you want an easier way there?
- **D73** `python tools/demos/serpent_target.py`: the Serpent target scene, with the real game in it. Compare with `docs/remakes/media/serpent-target.jpg`, play a little in each of the three houses (1 to 3), and note the frame rate at 1080p. Also try `--look long`, `--look close`, `--look swim` and `--look coats`:
  - **Speed:** in which house is the frame rate lowest? Does it drop with a long serpent (H lets it find its own way for a while)?
  - **Clear at a glance:** can you always see at once where the serpent's head is, and where the fruit is? In the Palm House, do the shadows on the floor ever get in the way?
  - **The slant:** the floor is seen from an angle now. Do you ever misjudge which row you are in, near the back or near the front?
  - **The serpent:** does it move like something alive? Does anything jump when it turns, or when it goes under the rope in the Lily House?
  - **Snakes:** some people can't stand the sight of them. If you know somebody like that: is this one too real?
  - **The houses:** which one do you like least, and is any of them too dark or too busy?
  - **Shape of the window:** make it as wide as you can, then narrow and upright. Is the whole floor always there?
- **D74** `python tools/serpent_shots.py`: stages sixteen moments of Serpent in the engine window, from the first step to the results, and saves a picture of each and a sheet (`serpent.png`) in `serpent-shots/`. Attach the sheet, and the frame rates it prints, above all for `old`, `knot` and `shift`. Then play `arcadium --game serpent`, a few runs in each mode:
  - **Loading:** say how long it took until you could begin, in each of the three houses. Does playing again begin at once?
  - **Does it play as before?** Compare with `arcadium --classic --game serpent`. Does it turn as soon as you press, and is it ever somewhere else than you think?
  - **Along a wall:** run along the edge, along pots and along yourself, and turn at the last moment. Does its head ever go into something? Does it feel as if it gets stuck?
  - **The open edge:** in Wrap, do you always know where it will come out again?
  - **New pots:** in Maze, is it clear in time where they will stand? Did one ever come up without you having seen it?
  - **The blow:** do you see at once what you ran into?
  - **Slowness:** do you notice when it begins, and above all when it ends?
  - **Every way in:** play with the keys, a gamepad if you have one, clicks and swipes with the mouse. If you have a touch screen, tap beside its head near the back and near the front, swipe, keep a finger down for several corners, and use two thumbs.
  - **Reduced motion:** nothing should sway, fall or shake.

- **D75** `python tools/demos/gem_cascade_target.py`: the Gem Cascade target scene, with the real game in it. Compare with `docs/remakes/media/gem-cascade-target.jpg`, make some swaps in each hour (1 to 3), and note the frame rate at 1080p. Also try `--look powers`, `--look stones`, `--look morning` and `--look night`:
  - **The stones:** do they look like real gems? Do you ever take one kind for another, at night above all?
  - **The wall:** can you find a move as fast as in the game today, or does the stone behind get in the way?
  - **Powers:** can you tell without being told what each one will do?
  - **Water:** does it look as if it carries the gems? Is there too little of it, or too much?
  - **The glass columns:** did you notice what they show?
  - **Shape of the window:** make it as wide as you can, then narrow and upright. Is the whole wall always there?
- **D76** `python tools/gem_cascade_shots.py`: stages eleven moments of Gem Cascade in the engine window and saves a picture of each and a sheet in `gem-cascade-shots/`. Attach the sheet. Then play `arcadium --game gem_cascade`, a run in each of the three modes:
  - **Loading:** how long until the first run could be played?
  - **Dragging:** does the stone you mean always move, also at the edges of the wall, in fullscreen and after resizing?
  - **Every way in:** play with the mouse, the keys, a gamepad and a touch screen if you have them.
  - **Finding a move:** is it as quick as in the old game? Does the hint show you the two stones at once?
  - **Night:** in Zen, do you ever take a red stone for an orange one?
  - **The end:** did you notice in time that the time or the swaps were running out?
  - **Sound:** do the stones sound heavy, and is the water pleasant after ten minutes? Which sound is too loud, too quiet, or too often?
  - **Being early:** begin a swap on a stone that lies still while others still fall. Does it happen as soon as they rest, and is it always the one you meant?
  - **Weight:** does a dragged stone stay under the pointer? With a gamepad, is the shaking right for a match, a refused swap and a bomb?
  - **Smoothness:** does it ever stutter? Say in which mode, and what was happening.
- **D77** `python tools/demos/four_up_target.py`: the Four Up target scene, with the real game in it. Compare with `docs/remakes/media/four-up-target.jpg`, play a round in each hour (1 to 3), and note the frame rate at 1080p. Also try `--look discs`:
  - **The discs:** do they look like fired clay that you could pick up? Do you like the two glazes together?
  - **The circles of light:** did you notice by yourself what they show? Do they help, or do they take your eyes off the board?
  - **Clear at a glance:** is there any hour in which you have to look twice at an empty hole?
  - **The workshop:** is it soft enough to leave you alone, and real enough to be a place?
  - **Shape of the window:** make it as wide as you can, then narrow and upright. Is the whole frame always there?
- **D79** `python tools/serpent_shots.py --feel`: stages twelve moments of how Serpent feels and saves a sheet (`feel.png`). Then play `arcadium --game serpent` with headphones, in each of the three modes:
  - **The quiet:** there is no song any more. Is the house pleasant after ten minutes, or too empty? Do you ever hear something that runs on?
  - **Too loud, too quiet, too often:** which sound? Above all a turn, which you hear most, and the bite.
  - **Eating:** does a bite feel good? Do you notice that it gets higher in a row, and the light that runs along the scales?
  - **The hiss:** does it come when it really was close, and never otherwise?
  - **Slowness:** do you hear when it begins and when it ends, without looking?
  - **Visitors:** did anybody ever take your eyes off the serpent at a bad moment? Did you ever take one for a fruit?
  - **A gamepad:** is the shaking right for a turn, a bite, new pots and the blow? Is a turn too much?
  - **The blow:** is it clear what you ran into, and are the results there at the right time?
  - **Snakes:** it opens its mouth now. Is that too much for somebody who doesn't like them?
- **D80** `python tools/serpent_shots.py --interface`: stages nine moments of what Serpent says and saves a sheet (`interface.png`). Then play `arcadium --game serpent` from a fresh save folder (`ARCADIUM_SAVE_DIR`):
  - **The start:** is it clear how to begin with each device? Press at once: is the serpent there without a jerk?
  - **The ring round the next fruit:** did you understand it without reading? Does it help, or does it make you hurry too much?
  - **The multiplier on the left:** do you ever look at it while you play? Do you miss anything that isn't told?
  - **Lessons:** do they come at the right time, and can you read them while you steer?
  - **The end:** is the plan of how it ended right? Is the advice true, and does it ever annoy you? Is the panel there soon enough, and can you begin again as fast as you want to?
  - **Golden points:** play until you beat your best. Do you notice when it happens?
  - **Touch:** is the pause button easy to hit, and never by mistake?
  - **The launcher:** choose Serpent. Does the sun come in well, and is the picture too much for somebody who doesn't like snakes?
  - **Window shapes:** make the window square, upright and very wide, before a run, while playing and at the end.
- **D81** `python tools/serpent_shots.py --playtest`: stages what the Playtest changed in Serpent and saves a sheet (`playtest.png`). Then play `arcadium --game serpent`:
  - **The edge:** steer into it on purpose, and turn at the very last moment. Does the serpent still turn when you think it should? Do you notice that it waits, and does it feel kind or like a hitch?
  - **Quick hands:** turn round in the narrowest way you can, with two fingers on two keys. Does it always do what you meant?
  - **The mouse and a finger:** click or tap beside its head at high speed. Does it turn at once? Swipe as well: does it ever take a swipe for a tap?
  - **The snail:** is it clear that the ring round the next fruit closes more slowly too?
  - **New pots:** do you see that the old ones are gone as soon as the squares light up? Is the maze still hard enough after twenty fruits?
  - **Pause** in the middle of a run, and go on. Is it clear that the serpent waits for you?
  - **A long serpent in Wrap:** with fifty fruits or more, is the picture still smooth? Note the frame rate.
  - **How far you get:** write down your fruits in ten runs in each mode, so that the made-up players can be compared with somebody real.

### 4.6 Automated tests (U)

- **U1** `python -m pytest -q -p no:cacheprovider` passes. On a real GPU the engine tests run against the real driver rather than the software renderer, so failures here are especially useful.

## 5. Reporting

Send back one report in this shape:

````markdown
# Local test report

## System
- OS and version:
- CPU / RAM:
- GPU and driver version:
- OpenGL renderer and version (from section 2):
- Monitor(s): resolution, refresh rate, scaling
- Python and pygame-ce versions:

## Results
| Test | Result (pass / fail / partial / not run) | Note |
|---|---|---|
| A1 | | |
| ... | | |

## Frame rates
| Where | Window size | FPS | Notes (stutter, worst frame) |
|---|---|---|---|
| Launcher | | | |
| lit_room demo | | | |
| pbr_scene demo | | | |
| Neon Highway (Neon Downtown) | | | |
| `python tools/graphics_bench.py --quality low`, then `medium`, then `high` (paste its output) | 1920x1080 | | |
| Hyperdrive (sectors 1 and 4) | | | |
| Heaviest game in the tour | | | |

## Issues
### ISSUE-1: short title
- Test id:
- Steps to reproduce:
- Expected:
- Actual:
- Screenshot(s) / video:
- Console output (full traceback if any):
- Always or sometimes:

## Tour reports
(attach report.md from the engine and classic tours)

## Impressions
What looks or feels wrong, dated or unpolished, even if it is not a bug.
````

Screenshots (F12 in the app, F12 in the demos, and the tour's pictures) are the
most useful evidence. Please include the console output whenever something fails.

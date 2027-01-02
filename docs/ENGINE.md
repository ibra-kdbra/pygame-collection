# Arcadium Engine: roadmap

Arcadium is moving from software-drawn pygame graphics to its own Python game
engine on modern OpenGL, aimed at desktop. The goal is a collection where every
game looks current, plays smoothly and feels polished. Each game is remade one
at a time, in phases, and reviewed before the next begins.

## Decisions

| Topic | Decision |
|---|---|
| Platforms | Windows and Linux desktops with OpenGL 4.3 or newer. macOS is not a target. |
| Web | The browser version stays online as it is (commit bcb1a42) and is no longer updated. |
| Assets | The best free assets available: public-domain (CC0) textures, HDR skies, models and sounds, credited in `assets/CREDITS.md`, plus our own procedural art. Anything that would need a paid licence is made by us. |
| Order | Engine foundation and launcher first, then Neon Highway, Hyperdrive, Dune Runner, Spectre Hunter, Word Rescue, Lantern Maze, Marble Garden, Skyline Stack and Tumble Block, then the flat games: Neon Arena, Ember Depths, Hex Pulse, Astro Drift, Flutter, Paddle Duel, Gem Cascade, Four Up, Blockfall and Serpent first. |

## Why a new engine

The current look is held back by four things:

- **Resolution.** Everything draws at 1280x720 and is scaled to the screen, so
  it looks soft on 1440p and 4K displays.
- **Flat colour.** No textures, normal maps, real lighting or reflections.
- **Software 2D.** pygame draws on the CPU, so lit sprites, soft shadows,
  scalable text and large particle counts are slow or impossible.
- **Simple 3D.** Flat-shaded polygons, and some "3D" games are faked in 2D.

## Architecture

pygame-ce stays only as the platform layer: window, input, audio and font
rasterising. All drawing moves to OpenGL 4.3 core through moderngl.

| Part | What it provides |
|---|---|
| Context | OpenGL 4.3 core window at native resolution, high-DPI aware, vsync, resizable, fullscreen. |
| Frame | HDR render targets, MSAA, filmic tone mapping, bloom from real HDR light, colour grading, vignette, anti-aliasing. |
| 2D | Instanced sprite batches over texture atlases, signed-distance shapes (rounded rects, circles, rings, lines) with exact anti-aliasing and soft shadows, normal-mapped 2D lighting, GPU particles (compute). |
| Text | Signed-distance-field fonts: crisp at every size, with outlines, shadows and glows. |
| 3D | Physically based materials (colour, normal, roughness, metal, occlusion), image-based lighting from HDR skies, cascaded shadow maps, ambient occlusion, glTF models, instancing, fog and atmosphere. |
| Assets | One loader and cache for textures, HDR skies, models and fonts; procedural texture tools. |
| UI | A GPU interface kit: glass panels, smooth motion, resolution-independent layout. |
| Bridge | Games not yet remade keep running: their pygame frame is shown inside the engine, so nothing breaks during the move. |

## How each game is remade

Each game goes through the same five phases, with a review after each:

1. **Direction**: a mood board and a target screenshot to approve.
2. **Rebuild**: the game on the engine, with new art and assets.
3. **Feel**: controls, animation, sound and juice.
4. **Interface**: HUD, menus and results in the new UI kit.
5. **Playtest**: measured play, fixes and a final review.

The game's rules, modes, saves and trophies carry over unless the review
changes them.

## Engine phases

| Phase | Content |
|---|---|
| E1 | Context and frame: window, HDR targets, tone mapping, bloom, anti-aliasing, headless rendering for tests. |
| E2 | 2D kit: shapes, sprites, text, particles, 2D lights. |
| E3 | 3D kit: meshes, materials, lights, shadows, environment, glTF. |
| E4 | Assets and the bridge for games not yet remade. |
| E5 | The new launcher and shared UI. |

Progress is recorded below as each phase lands.

## Progress

- Web build frozen at commit bcb1a42; the Pages workflow only runs by hand.
- **E1 done**: `arcadium/engine/` opens an OpenGL 4.3 core window at native resolution (or a headless context for tests) and renders into an HDR, 4x MSAA frame. The post chain adds bloom from light brighter than white (5 levels, firefly-safe), ACES tone mapping, grading, a vignette, sRGB output and dither. Tests: `tests/test_engine_gl.py`.
- **E2, part 1**: `engine/canvas.py` draws batched 2D on the GPU:
  - signed-distance shapes (rounded rects with borders, gradients, soft shadows, circles, rings, round-capped lines, glows), images, and text;
  - one instanced draw per texture;
  - colours exact on the final image, or linear light with intensity in the HDR scene;
  - `transform()` for resolution-independent layouts and `clip()` for scrolling areas.

  Text uses signed-distance atlases of Arcadium's own typeface (`engine/text.py`, built by `tools/build_sdf_fonts.py` with kerning), so it stays sharp from 12 px to full-screen titles and takes outlines and shadows.
- **E2 done**, part 2:
  - `engine/textures.py` loads images from files, pygame surfaces or arrays. Colour images are sRGB textures with mipmaps and anisotropic filtering, and transparent edges take their neighbours' colour, so scaled sprites never get dark fringes.
  - `engine/atlas.py` packs sprites and animation sheets into one texture with padded edges; `canvas.sprite()` draws them turned about any anchor and mirrored.
  - `engine/particles.py` runs particles on the GPU with compute shaders: bursts are spawned, moved (gravity, drag towards the wind, curl-noise turbulence) and drawn from one buffer, in five shapes (glow, dot, spark, shard, smoke). 1,500 particles cost about 0.4 ms a frame even on a software renderer.
  - `engine/lights2d.py` lights 2D scenes: albedo, normal and occluder layers drawn with the canvas, an ambient pass, then point and spot lights with normal mapping and soft shadows traced through a jump-flood distance field. `view="side"` lights the faces of terrain; `view="top"` lights the tops of walls while they still cast shadows.
  - `engine/procedural.py` makes tileable noise, bricks and stone tiles; `textures.normal_map_from_height()` turns heights into normal maps.

  Tests: `tests/test_engine_2d.py`.
- **E3 done** (the core 3D kit):
  - `engine/math3d.py`: matrices, quaternions, cameras and frustum culling. `engine/mesh.py`: vertex data with tangents, built-in shapes (plane, box, sphere, cylinder, torus) and GPU meshes. `engine/material.py`: the glTF metallic-roughness material.
  - `engine/environment.py`: skies for image-based lighting. A physically based atmosphere (Rayleigh and Mie scattering) colours noon, dusk and sunset by itself and gives the sun its colour; HDR photos work too, with their sun found automatically. Reflections are pre-filtered with GGX importance sampling, diffuse light is stored as spherical harmonics, and the split-sum BRDF table is built on the GPU.
  - `engine/renderer3d.py`: forward PBR (Cook-Torrance GGX) for the sun and up to 64 point and spot lights, cascaded sun shadows (texel-snapped so they never shimmer, soft PCF edges), screen-space ambient occlusion from a depth pre-pass, height fog with sun glow, the sky with its sun disc, instancing, alpha cut-outs, see-through surfaces sorted back to front, and frustum culling.
  - `engine/gltf.py` loads `.gltf` and `.glb` models (meshes, materials, textures, node hierarchies) and refuses files that reach outside their folder. `engine/hdr.py` reads and writes Radiance `.hdr` images.

  Not yet: skinned animation, shadows from point lights, screen-space reflections. Tests: `tests/test_engine_3d.py`, `tests/test_engine_assets.py`.
- **E4 done**:
  - `engine/host.py` is the bridge. The app now opens the engine window by default on desktop (`--classic` or `ARCADIUM_ENGINE=0` for the old window; it is also used when OpenGL 4.3 is missing). Engine scenes (`EngineScene.draw_gpu`) draw at full resolution; classic scenes still draw on a 1280x720 surface, which is uploaded each frame, upscaled with a sharp bicubic filter, letterboxed, and given its game's glow and vignette preset through the engine's post chain with colours kept exact. Classic overlays blend over engine scenes, so every game, menu and dialog keeps working while screens move over one at a time. Mouse positions arrive in each scene's own units, and fades, snapshots and screenshots work in both.
  - `engine/assets.py` finds and caches textures, HDR skies and glTF models in `arcadium/assets` and a user folder, and refuses names that leave them. Sources and licences go in `arcadium/assets/CREDITS.md`.
  - `engine/blur.py`: fast wide blurs (dual-filter Kawase) for backdrops and glass.
- **E5, first part: the launcher** (`arcadium/shell/`; it replaced a first version made of card rows, and a toy room):
  - The chosen game's picture fills the screen, and choosing a game switches on the light that belongs to it: a flame catches, the sun comes out, neon stutters on. On top are the name, Play, one row of games and one menu (`home.py`, `menus.py`).
  - Each picture is rendered in Blender twice, once lit only by its own light and once by everything else (`tools/launcher_art.py`), and a shader adds the two back together (`lights.py`). The games that are 3D, Hex Pulse and Flutter have such a picture so far; the others show the picture they had.
  - Pictures are read on other threads, the neighbours' before they are asked for, and only a few stay on the graphics card.
  - Everything can be reached with the arrows or a gamepad alone. Letters find a game by its name. A click chooses, a second click plays.
  - Play: the light flares, the picture comes closer and goes dark, and the game opens. Asked again it opens at once; reduced motion skips it, and lights then only fade.
  - The interface has a typeface of its own, cut from Inter (`ui-*` in `engine/data/fonts`); the games keep theirs.
  - `brand.py` holds the mark and the interface's colours; `kit.py` the icon atlas, springs and key hints.

  Tests: `tests/test_engine_host.py`, `tests/test_shell.py`, `tests/test_kept.py`.
- **Testing on real hardware**: [LOCAL_TESTING.md](LOCAL_TESTING.md) is the test plan for Windows and Linux desktops. `tools/demos/lit_room.py` and `tools/demos/pbr_scene.py` show the 2D and 3D kits in a window, and `tools/engine_tour.py` plays every game for a few seconds and writes a report with frame rates, screenshots and any crashes. Reference pictures are in `docs/media/engine/`.
- **E5, second part: every shared screen in the engine** (`arcadium/shell/`):
  - **The sheet base** (`sheet.py`): words on the picture, no boxes. In the launcher the picture stays alive behind them. Over a game they stand on the game as it stopped, out of focus only where the words are. Once open they keep a copy of it, so a paused game is no longer redrawn. A screen opened from another one goes back to it.
  - **One sign everywhere**: a small lamp, the light in the mark (`brand.lamp`). It stands beside what has the focus, and it is lit for a trophy that was earned and a day that was played.
  - **Widgets** (`widgets.py`): words, buttons, switches and sliders in a form. Focus moves by geometry, so arrows and the d-pad go where you expect, and the mouse can hover, click and drag.
  - **The screens:**
    - pause (with the sound and this game's trophies), results (they do not listen for the first half second), how to play and confirm (`screens.py`);
    - the menu, settings as one list with what each line does, and today's game with the games of the last 14 days (`menus.py`);
    - trophies, a game at a time on its own picture, and where the playing time went (`record.py`);
    - the intro, notifications and the FPS counter (`intro.py`).
  - **Routing** (`hub/routes.py`): every screen opens through one function that picks the engine version in the engine window and the classic version otherwise. Both versions carry the same `role` for code that checks what is on top.
  - **Retro scanlines** now also work over classic games in the engine window.
  - **Still classic:** the level editors and the share-code dialog, which belong to their games.

  Tests: `tests/test_shell_screens.py`. Reference pictures: `docs/media/engine/screen_*.jpg`.
- **Neon Highway, phase 1 (Direction)**: [remakes/neon-highway.md](remakes/neon-highway.md), with a target frame and a mood board rendered by the engine (`tools/demos/neon_highway_target.py`, `tools/demos/neon_highway_moodboard.py`). New engine features for it:
  - planar reflections (`Material.planar_reflection`, `Renderer3D.reflection_plane`) for wet roads and polished floors;
  - night skies (`Environment.night`), with stars drawn per pixel by the sky pass;
  - lofted meshes (`mesh.loft`) for car bodies and hulls.
- **Neon Highway, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/neon-highway.md](remakes/neon-highway.md#phase-2-rebuild)). The classic window keeps the pseudo-3D version, and both share the game logic.
  - `games/neon_highway/world3d.py` turns the track generator's segments into a 3D road. It also lays out the roadside, gantries, city and skyline per stage, and builds the cars and materials.
  - `games/neon_highway/view3d.py` draws it with the chase camera, lights, traffic and the native HUD.
  - Engine changes:
    - the mirror plane for reflections can tilt, to follow hills;
    - instance tints colour emissive light too;
    - the renderer skips repeated material changes;
    - engine scenes can share resources made by their own factory (`EngineHost.shared(name, factory)`);
    - the app takes a window size (`App(window_size=...)`);
    - fixed: in 3D scenes without sun shadows, ambient occlusion built up from frame to frame when the interface left blending on, so the picture grew brighter the longer it ran;
    - fixed: a highlight too bright for the 16-bit frame (a light right against a mirror-wet road) is dropped instead of spreading through the bloom as black or white blocks.
  - App fix: restarting a game now replaces the finished run instead of leaving it underneath.

  Tests: `tests/test_neon_highway_3d.py`. Screenshots of the four stages: `python tools/neon_highway_shots.py`.
- **Neon Highway, phase 3 (Feel)** ([remakes/neon-highway.md](remakes/neon-highway.md#phase-3-feel)):
  - a continuous engine, wind, tyres and rain;
  - camera and suspension motion;
  - traffic indicators and brake lights;
  - 3D sparks, smoke, dust, spray, rain and speed lines (`games/neon_highway/effects3d.py`);
  - gamepad rumble.

  Shared additions:
  - looping sounds (`Audio.loop`, `Audio.warm_loop`), on six channels kept for them, which fade out by themselves when a scene stops asking for them (paused or closed);
  - gamepad rumble (`Input.rumble`).
- **Neon Highway, phase 4 (Interface)** ([remakes/neon-highway.md](remakes/neon-highway.md#phase-4-interface)):
  - an animated HUD with a track map (`games/neon_highway/hud3d.py`);
  - start and end panels;
  - a near or far camera in the pause menu;
  - the stage name in the results;
  - engine-rendered cover art for the launcher (`arcadium/assets/covers/neon_highway.jpg`).

  Shared: a scene can set `toast_corner = True` to keep trophy notices in the bottom-left corner.
- **Neon Highway, phase 5 (Playtest)** ([remakes/neon-highway.md](remakes/neon-highway.md#phase-5-playtest)):
  - **Bots:** bot drivers measured both windows (`tools/neon_highway_playtest.py`).
  - **Fairness:** traffic no longer cuts into the player's lane, and the engine window's spacing and contact were tuned to play like the classic one.
  - **Review fixes:** the stage-change and resource problems found in review are fixed.
  - **Renderer:** frustum culling is vectorised.

  **Neon Highway is the first game fully remade on the engine.** Its 60 fps target still has to be confirmed on real GPUs.
- **Hyperdrive, phase 1 (Direction)**: [remakes/hyperdrive.md](remakes/hyperdrive.md).
  - A target frame and a mood board rendered by the engine (`tools/demos/hyperdrive_target.py`, `tools/demos/hyperdrive_moodboard.py`).
  - Art for five sector worlds, the ship and the hazards, made in code (`games/hyperdrive/art3d.py`).
  - New in the engine: materials can ignore the fog (`Material.fog`), for horizon props such as a sun.
- **Hyperdrive, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/hyperdrive.md](remakes/hyperdrive.md#phase-2-rebuild)). The classic window keeps the software 3D version, and both share the game logic.
  - `games/hyperdrive/view3d.py` draws the game's hazards, orbs and ship at the sizes the game tests, the five sector worlds with a jump between them, and the native HUD.
  - The ship's hull matches the hit box and its wings reach the near-miss line (`games/hyperdrive/art3d.py`).
  - No rule changed; new tests pin the speeds, patterns and scoring.

  Tests: `tests/test_hyperdrive_3d.py`. Screenshots of the five sectors: `python tools/hyperdrive_shots.py`.
- **Hyperdrive, phase 3 (Feel)** ([remakes/hyperdrive.md](remakes/hyperdrive.md#phase-3-feel)):
  - a continuous drive note, air and a boost surge (`games/hyperdrive/sound.py`), whooshes through walls, and near misses that sound closer the closer they are;
  - camera lag, kicks, a boost pull-back and a camera that stops at a crash;
  - the ship's flinch on near misses;
  - 3D sparks, boost rings, flaring gaps and warp lines (`games/hyperdrive/effects3d.py`);
  - gamepad rumble.

  Shared: seamless loops and their crossfade (`core/loopsynth.py`) and the 3D particle pool (`engine/fx3d.py`), moved out of Neon Highway, which now uses them.
- **Hyperdrive, phase 4 (Interface)** ([remakes/hyperdrive.md](remakes/hyperdrive.md#phase-4-interface)):
  - an animated HUD (`games/hyperdrive/hud3d.py`): a sector card that names the next world, a score that counts up as points rise into it, a near-miss chain that turns into "Knife edge", a speed arc with a boost meter, and sliding sector banners;
  - a start panel with the controls for the device in use, and "Wrecked" before the results;
  - points arrive at the score instead of floating across the track; a ring on the grid shows the mouse's aim;
  - results with the sector reached and the best chain;
  - engine-rendered cover art for the launcher (`arcadium/assets/covers/hyperdrive.jpg`).

  Shared: covers load and drift through `gfx/covers.py`, which Neon Highway now uses too.
- **Hyperdrive, phase 5 (Playtest)** ([remakes/hyperdrive.md](remakes/hyperdrive.md#phase-5-playtest)):
  - **Bots:** bot pilots measured both modes (`tools/hyperdrive_playtest.py`, report in `remakes/hyperdrive-playtest.md`).
  - **Fairness:** checked exactly: after every crash the tool tries every way of steering from the moment the hazard rose into sight. None of 79 crashes was unavoidable.
  - **Changes:** moving gates now start at their easiest whenever the first one comes (they used to arrive at their hardest on Normal); near-miss sparks fly off the block's face.
  - **Review fixes:** the sector bonus reaches the score at once, the drive sound holds through the crash's freeze-frame, and points slide in beside the score, clear of the banner.

  **Hyperdrive is the second game fully remade on the engine.** Its 60 fps target still has to be confirmed on real GPUs.
- **Dune Runner, phase 1 (Direction)**: [remakes/dune-runner.md](remakes/dune-runner.md).
  - A target frame, four times of day, a cast lineup and a mood board rendered by the engine (`tools/demos/dune_runner_target.py`, `tools/demos/dune_runner_moodboard.py`).
  - Art made in code (`games/dune_runner/art3d.py`): a low-poly fox posed in code, sandstone spires, cacti, drones, sinkholes cut into the run, dunes, buttes and seamless sand. Every obstacle is its classic sprite's size, and the fox fills its hit box.

  Tests: `tests/test_dune_runner_art.py`.
- **Dune Runner, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/dune-runner.md](remakes/dune-runner.md#phase-2-rebuild)). The classic window keeps its flat layers, and both share the game logic.
  - `games/dune_runner/view3d.py` reads the game's 1280 x 720 frame at 100 px to the metre: the fox in the pose the game is in, obstacles where the game tests them, and sinkholes cut into the run strip where they lie in the world.
  - The day moves through four painted skies while the sun and moon cross them and light the scene; `games/dune_runner/hud3d.py` is the HUD.
  - New in the engine: `EnvironmentBlend` (`engine/environment.py`) cross-fades two environments every frame (skies, reflections, diffuse light and stars), and its light can be moved on its own path.

  Tests: `tests/test_dune_runner_3d.py`, and the blend in `tests/test_engine_3d.py`. Screenshots of a day: `python tools/dune_runner_shots.py`.
- **Dune Runner, phase 3 (Feel)** ([remakes/dune-runner.md](remakes/dune-runner.md#phase-3-feel)):
  - sound made in code (`games/dune_runner/sound.py`): wind by speed, a desert breeze by day and crickets by night, each drone's rotor, footfalls, a slide, a landing thump and sand pouring into a sinkhole;
  - the fox blends between poses, squashes and stretches, tumbles on a crash and drops into a sinkhole; the camera rises with jumps, dips on landings and moves in on a crash;
  - 3D sand, grains, chips, sparks and wind streaks (`games/dune_runner/effects3d.py`), and gamepad rumble.

  Tests: `tests/test_dune_runner_3d.py`. Screenshots of the moments: `python tools/dune_runner_shots.py --feel`.
- **Dune Runner, phase 4 (Interface)** ([remakes/dune-runner.md](remakes/dune-runner.md#phase-4-interface)):
  - an animated HUD (`games/dune_runner/hud3d.py`):
    - the distance pops at every hundred and turns gold past the best;
    - the time of day arrives as a banner;
    - secret words get a banner and a sliding chip;
    - hints show their key for the device in use;
    - taps ripple;
  - a start panel and an end title named for what ended the run;
  - results that name it and when (the time of day and the day);
  - engine-rendered cover art for the launcher (`arcadium/assets/covers/dune_runner.jpg`).

  Tests: `tests/test_dune_runner_3d.py`. Screenshots of the moments: `python tools/dune_runner_shots.py --interface`.
- **Dune Runner, phase 5 (Playtest)** ([remakes/dune-runner.md](remakes/dune-runner.md#phase-5-playtest)):
  - **Measured:** `tools/dune_runner_playtest.py` (report in `remakes/dune-runner-playtest.md`) follows every state the fox could be in along whole runs. No impossible situation in 1,836 obstacles; none of the bots' 22 crashes was unavoidable.
  - **Changes in both windows:** daily challenges are the same for everyone, hit boxes follow each point of rock, the run opens more gently, and landing over a sinkhole falls in.
  - **Engine window:** the rocks and drones stand out from the sand at dusk and at night.

  **Dune Runner is the third game fully remade on the engine.** Its 60 fps target still has to be confirmed on real GPUs.
- **Spectre Hunter, phase 1 (Direction)**: [remakes/spectre-hunter.md](remakes/spectre-hunter.md).
  - A target frame, all six stages on their real maps, the cast, both bosses and a mood board, rendered by the engine (`tools/demos/spectre_hunter_target.py`, `tools/demos/spectre_hunter_moodboard.py`).
  - Art made in code, in `games/spectre_hunter/`: figures posed in code (`cast3d.py`), terrain built from the tile maps (`art3d.py`), six backdrops (`backdrops3d.py`), set dressing (`props3d.py`), seamless surfaces (`surfaces3d.py`) and a stage's light and sky (`stage3d.py`).
  - Three broken ladders and three beds of floating spikes in the maps are mended, in both windows.
  - New engine features for it:
    - an edge glow for see-through bodies (`Material.rim`, `rim_strength`, `rim_power`);
    - see-through bodies drawn as one surface (`Material.single_layer`);
    - added light (`alpha_mode="add"`) and materials that cast no shadow (`Material.casts_shadow`);
    - shade baked into a mesh (`MeshData.shaded`);
    - fog that starts at a distance (`Fog.start`);
    - round lofts from a list of radii (`mesh.ring`, `mesh.tube`).

  Tests: `tests/test_spectre_hunter_art.py`, and the engine features in `tests/test_engine_3d.py`.
- **Spectre Hunter, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/spectre-hunter.md](remakes/spectre-hunter.md#phase-2-rebuild)). The classic window keeps its flat layers, and both share the game logic.
  - `games/spectre_hunter/view3d.py` reads the game's tile map at 40 px to the metre: everyone and everything that hurts is drawn where the game tests it. `games/spectre_hunter/hud3d.py` is the HUD, the stage select and the touch buttons.
  - `stage3d.py` builds a stage's ground in pieces, and an Endless course twelve metres at a time.
  - New in the engine:
    - things made ahead of time on a background thread (`engine/ahead.py`), with meshes and textures (`textures.Later`) that go to the GPU when they are first drawn;
    - a tint's alpha dissolves solid things and their shadows (`Renderer3D.draw`, `draw_instanced`);
    - shadows that start at a distance (`Renderer3D.shadow_near`);
    - uniforms, textures and culling are only sent when they change;
    - faster shapes and noise, with the same results.

  Tests: `tests/test_spectre_hunter_3d.py`, and the engine features in `tests/test_engine_3d.py`. Screenshots of the stages: `python tools/spectre_hunter_shots.py`.
- **Spectre Hunter, phase 3 (Feel)** ([remakes/spectre-hunter.md](remakes/spectre-hunter.md#phase-3-feel)):
  - sound made in code (`games/spectre_hunter/sound.py`): an air for each of the six places, the blaster's hum as it charges, wisps, poltergeists and bosses heard where they are, and footfalls by surface;
  - 3D effects (`games/spectre_hunter/effects3d.py`): sparks, embers, smoke, dust, chips, torn pages, rings and flashes that light the scene, and what drifts in the air of each place;
  - banished spectres are seen out, each in its own way; the hunter turns, blends between poses, squashes and stretches;
  - the camera is knocked by beams, hits and hard landings and eases in for endings, and a gamepad rumbles.

  Tests: `tests/test_spectre_hunter_3d.py`. Screenshots of the moments: `python tools/spectre_hunter_shots.py --feel`.
- **Spectre Hunter, phase 4 (Interface)** ([remakes/spectre-hunter.md](remakes/spectre-hunter.md#phase-4-interface)):
  - a stage menu (`games/spectre_hunter/menu3d.py`): a picture of each place, the chosen one live behind the cards, its map, your best and who waits there;
  - an animated HUD (`games/spectre_hunter/hud3d.py`):
    - hearts break and mend, and the last one beats;
    - motes fly to where they count;
    - lanterns light on the line to the gate;
    - a boss is announced, and its bar trails the damage;
    - hints show their key for the device in use;
  - a start panel, an end title named for what put the lantern out with a tip against it, and the stage's points adding up at the gate;
  - engine-rendered cover art for the launcher and pictures of the places (`arcadium/assets/covers/spectre_hunter.jpg`, `arcadium/assets/places/spectre_hunter/`).

  Tests: `tests/test_spectre_hunter_3d.py`. Screenshots of the moments: `python tools/spectre_hunter_shots.py --interface`.
- **Spectre Hunter, phase 5 (Playtest)** ([remakes/spectre-hunter.md](remakes/spectre-hunter.md#phase-5-playtest)):
  - **Measured:** `tools/spectre_hunter_playtest.py` (report in `remakes/spectre-hunter-playtest.md`) finds every place that can be stood on, plays the stages, the bosses and Endless with three kinds of player, and checks hits against what is drawn and dailies against each other.
  - **Changes in both windows:** the bosses' dash can be jumped, spikes are never wider than a jump, nothing on the maps is out of reach, Endless gets harder over several minutes and pays for spectres, one fall there costs one heart, a daily has the same spectres for everyone, and ladders are held and left as they should be.

  Tests: `tests/test_spectre_hunter_play.py`.

  **Spectre Hunter is the fourth game fully remade on the engine.** Its 60 fps target still has to be confirmed on real GPUs.
- **Word Rescue, phase 1 (Direction)**: [remakes/word-rescue.md](remakes/word-rescue.md).
  - A target frame you can type in, all six places, the cast and a mood board, rendered by the engine (`tools/demos/word_rescue_target.py`, `tools/demos/word_rescue_moodboard.py`).
  - Art made in code, in `games/word_rescue/`: a cut-paper kit (`paper3d.py`), the six pages (`places3d.py`), the camera, light and book (`art3d.py`), the explorer, balloons and net (`cast3d.py`), and the typewriter, tiles and desk (`desk3d.py`).
  - New engine features for it:
    - a lens shift for cameras (`Camera.shift`), which looks down on a scene while uprights stay upright;
    - shapes cut from an outline, with thickness (`mesh.triangulate`, `mesh.extrude`), and round rods bent along a path (`mesh.sweep`);
    - text painted into a picture without a window (`FontData.paint`);
    - posable figures for every game (`engine/figure.py`, moved out of Spectre Hunter).

  Tests: `tests/test_word_rescue_art.py`.
- **Word Rescue, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/word-rescue.md](remakes/word-rescue.md#phase-2-rebuild)). The classic window keeps its flat panel, and both share the game logic.
  - `games/word_rescue/view3d.py` is the scene: the book, the leaf that turns between words, the explorer, the tiles and the typewriter. The pages are made ahead of time on a background thread, and only the leaf ever waits for one. `effects3d.py` holds the scraps, confetti and sparkles, and `hud3d.py` a first HUD.
  - The game tells the scene of moments (`WordRescue._tell`), and the scene takes the pointer back through the camera onto the keys (`RescueView.pick`).
  - New in the engine: `tumble` and `hoop` in `engine/fx3d.py`, moved out of Spectre Hunter.
  - Daily challenges deal everyone the same words in both windows. Confetti used to draw on the same chance.

  Tests: `tests/test_word_rescue_3d.py`. Screenshots of the places and the page turn: `python tools/word_rescue_shots.py`.
- **Word Rescue, phase 3 (Feel)** ([remakes/word-rescue.md](remakes/word-rescue.md#phase-3-feel)):
  - **Sound, in both windows** (`games/word_rescue/sound.py`): an air for each of the six places, the typewriter, the tiles, the paper, the balloons and the net, in the key of the music.
  - **Motion and effects in the engine window:** the explorer watches, blinks, waves and loses its hat, balloons knock each other aside, type bars strike, the paper changes, and the pages move by themselves (`life3d.py`). The camera leans in only while no letter can be typed.
  - **Gamepad rumble** for each moment.
  - New for every game: `Audio.prepare_loops` makes looping sounds on a background thread, and `Loop` in `core/loopsynth.py` builds seamless ones (moved out of Spectre Hunter).

  Tests: `tests/test_word_rescue_3d.py`, `tests/test_audio.py`. Screenshots of the moments: `python tools/word_rescue_shots.py --feel`.
- **Word Rescue, phase 4 (Interface)** ([remakes/word-rescue.md](remakes/word-rescue.md#phase-4-interface)):
  - an animated HUD (`games/word_rescue/hud3d.py`):
    - hearts break and mend, and the last one beats;
    - a word's points add up on the paper, then fly to the score;
    - a mistake shows what it took off the word;
    - a new level is announced with what it changes;
    - hints show their key for the device in use;
  - a start panel, and an end panel with how near the word was, a tip, and the words saved;
  - every finger types on a touch screen, in both windows;
  - engine-rendered cover art for the launcher (`arcadium/assets/covers/word_rescue.jpg`);
  - shared: `kit.broken_heart`, moved out of Spectre Hunter.

  Tests: `tests/test_word_rescue_3d.py`. Screenshots of the moments: `python tools/word_rescue_shots.py --interface`.
- **Word Rescue, phase 5 (Playtest)** ([remakes/word-rescue.md](remakes/word-rescue.md#phase-5-playtest)):
  - **Measured:** `tools/word_rescue_playtest.py` (report in `remakes/word-rescue-playtest.md`) plays the game with three kinds of player: how hard each word is, how a run goes, what hints are worth, how soon words come back, and dailies against each other.
  - **Changes in both windows:** two hints for the whole run, won back one by one; a first letter given for the first words and after a lost one; a run that gets harder for 60 words; a better order from easy to hard; 1,431 words, with those met lately kept for last; and a daily with the same word at the same place for everyone.
  - Shared: a scene knows while it is being made whether it is a daily challenge (`App.starting_daily`).

  Tests: `tests/test_rework_word_rescue.py`, `tests/test_word_rescue_3d.py`.

  **Word Rescue is the fifth game fully remade on the engine.** Its 60 fps target still has to be confirmed on real GPUs.
- **Lantern Maze, phase 1 (Direction)**: [remakes/lantern-maze.md](remakes/lantern-maze.md).
  - A target frame you can walk through, all five places, the lantern, crystals and portal, and a mood board, rendered by the engine (`tools/demos/lantern_maze_target.py`, `tools/demos/lantern_maze_moodboard.py`).
  - Art made in code, in `games/lantern_maze/`: the building kit and its pictures (`stone3d.py`), what stands about in the halls (`props3d.py`), the lantern, crystals and portal (`cast3d.py`), and the places, the halls built from the game's own mazes, and the light (`art3d.py`).
  - New engine features for it:
    - point lights that cast shadows all round them (`PointLight.shadows`), up to four at once. Each sees the scene through six views in one shadow atlas, and shadows go softer with distance and with the lamp's `size`;
    - `PointLight.soft` evens a lamp's light out close by, and `PointLight.seen` lets mirrors show the lamp's own body with no highlight over it;
    - light hanging in dusty air (`Renderer3D.dust`, and `PointLight.haze` for each lamp), with shadows running through it;
    - stand-ins that are never seen and only cast shadows (`Material.shadow_only`).
  - Fixed, for every 3D game: the depth picture was read with OpenGL's comparison mode left on, which is undefined and gave wrong depths here. Ambient occlusion is now worked out from the right ones.

  Tests: `tests/test_lantern_maze_art.py`, `tests/test_engine_3d.py`.
- **Lantern Maze, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/lantern-maze.md](remakes/lantern-maze.md#phase-2-rebuild)). The classic window keeps its painted walls, and both share the game logic.
  - `games/lantern_maze/view3d.py` is the scene: the floor, the lantern, the crystals, the portal and the way through it. The next floor is built on a background thread while you walk this one. `effects3d.py` holds the dust, the sparks and the light that flies into the lantern, and `hud3d.py` a first HUD with the inked map.
  - The game tells the scene of moments (`LanternMaze._tell`).
  - Each floor comes from its own number (`LanternMaze.level_for`), so daily challenges give everyone the same mazes in both windows. Dust used to draw on the same chance.
  - New in the engine:
    - `Canvas.record` and `Canvas.replay` keep drawn strokes (`Strokes`) and draw them again cheaply;
    - `math3d.look_at` is about eight times faster.
  - Fixed, for every 3D game: normals and tangents are interpolated at a point inside each piece (`centroid`). With MSAA, slivers seen edge-on used to be shaded from outside themselves, which showed as thin bright lines.

  Tests: `tests/test_lantern_maze_3d.py`, `tests/test_engine_3d.py`. Screenshots of the places and moments: `python tools/lantern_maze_shots.py`.
- **Lantern Maze, phase 3 (Feel)** ([remakes/lantern-maze.md](remakes/lantern-maze.md#phase-3-feel)):
  - **Sound, in both windows** (`games/lantern_maze/sound.py`): an air for each of the five places, footsteps for each kind of ground, the flame, and a portal you can find by ear, in the key of the music.
  - **Motion in the engine window** (`motion3d.py`): the lantern is a pendulum in your hand, and its light and shadows swing with it.
  - **The places are alive** (`life3d.py`): a moth, a mouse, bats and falling leaves; rings on the water.
  - **Gamepad rumble** for each moment.
  - New for every game: `Shot` in `core/shotsynth.py` builds one-off sounds, and `Wobble` in `core/tween.py` is a spring for anything that is knocked (both moved out of Word Rescue).

  Tests: `tests/test_lantern_maze_3d.py`. Screenshots of the moments: `python tools/lantern_maze_shots.py --feel`.
- **Lantern Maze, phase 4 (Interface)** ([remakes/lantern-maze.md](remakes/lantern-maze.md#phase-4-interface)):
  - an animated HUD (`games/lantern_maze/hud3d.py`):
    - oil and points fly to where they are counted;
    - a cleared floor's reward waits for the next one;
    - hints come when they matter, with the key for the device in use;
  - the inked map is its own file (`chart3d.py`), and unrolls when the light goes out to show the way you came and the way to the portal;
  - a start panel, titles and tips from how the run ended, and the deepest floor kept for each mode;
  - two thumbs can walk and turn at once, in both windows;
  - cover art for the launcher.
  - New in the engine: `Canvas.replay` can draw only the first strokes, and kept strokes move with the canvas.

  Tests: `tests/test_lantern_maze_3d.py`. Screenshots of the moments: `python tools/lantern_maze_shots.py --interface`.
- **Lantern Maze, phase 5 (Playtest)** ([remakes/lantern-maze.md](remakes/lantern-maze.md#phase-5-playtest)):
  - **Measured:** `tools/lantern_maze_playtest.py` (report in `remakes/lantern-maze-playtest.md`) plays the game with three kinds of explorer: how long the oil lasts on each floor, how a run goes, what the map and the hum are worth, ways to play, and dailies against each other.
  - **Changes in both windows:** oil that burns faster the deeper you go; smaller floors with about half the crystals, spread over the whole floor; and a warning that always leaves 12 seconds.

  Tests: `tests/test_rework_lantern_maze.py`, `tests/test_lantern_maze_3d.py`.

  **Lantern Maze is the sixth game fully remade on the engine.** Its 60 fps target still has to be confirmed on real GPUs.
- **Marble Garden, phase 1 (Direction)**: [remakes/marble-garden.md](remakes/marble-garden.md).
  - A target frame you can play with the game's own physics, all twelve courses in their five gardens, a line-up of everything on the lawns, and a mood board, rendered by the engine (`tools/demos/marble_garden_target.py`, `tools/demos/marble_garden_moodboard.py`).
  - Art made in code, in `games/marble_tilt/`: the ground, cut out of the game's own courses (`ground3d.py`), the pictures on it and the countries below (`surfaces3d.py`), the marble and the rest of the cast (`cast3d.py`), and the five gardens, their light and the camera (`art3d.py`).
  - New engine features for it:
    - clear solid bodies (`Material.refraction`, and `thickness` for how far light runs through them). Light is bent going in and coming out, then followed across the finished picture to whatever it meets, inside the body or behind it. Where it leaves the picture it falls back to the sky;
    - `Material.translucency` lets light through leaves, grass and petals;
    - `Material.uv_shift` runs a picture over a surface, as flowing water needs;
    - `mesh.revolve` turns an outline into a ring or a bowl (moved here from Lantern Maze).

  Tests: `tests/test_marble_garden_art.py`, `tests/test_engine_3d.py`.
- **Marble Garden, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/marble-garden.md](remakes/marble-garden.md#phase-2-rebuild)). The classic window keeps its flat board, and both share the game logic.
  - `games/marble_tilt/view3d.py` is the scene: the garden, the marble and everything that moves on it. Gardens are planted on a background thread, the next course while you play this one, and the last five are kept. `effects3d.py` holds the sparks, leaves and flashes, `hud3d.py` a first HUD, and `menu3d.py` the course select, with the chosen garden live beside the cards.
  - The game tells the scene of moments (`MarbleGarden._tell`).
  - The twelve pictures on the cards are the game's own (`python tools/marble_garden_shots.py --pictures`). Take them again after changing a garden or a course.
  - New in the engine:
    - `Ahead.ask(..., first=True)` puts something at the front of the queue, `cancel` takes back what hasn't been started, and `idle` tells whether there is anything left to do;
    - `textures.Later` cleans up the edges of a cut-out picture while it is made, so that sending it to the GPU no longer costs a frame.

  Tests: `tests/test_marble_garden_3d.py`, `tests/test_marble_garden_look.py` (everything on the lawns can be told from them), `tests/test_engine_3d.py`. Screenshots of the gardens and moments: `python tools/marble_garden_shots.py`.
- **Marble Garden, phase 3 (Feel)** ([remakes/marble-garden.md](remakes/marble-garden.md#phase-3-feel)):
  - **Sound, in both windows** (`games/marble_tilt/sound.py`): an air for each of the five gardens, and a marble that sounds of what it rolls on, in the key of the music.
  - **Motion in the engine window** (`motion3d.py`): the garden runs on and gives like something heavy, what stands on it follows on springs, and the marble leaves a track in grass and frost. None of it touches the physics.
  - **The gardens are alive** (`life3d.py`): butterflies, birds underneath, falling leaves and snow, paper lanterns.
  - **Gamepad rumble** for each moment.
  - New in the engine:
    - `Material.sway` lets plants bend from the root with `Renderer3D.wind` (gusts) and `Renderer3D.lean` (a steady push);
    - `Material.trodden` lets them lie down and darken where `Renderer3D.tread`, a small picture of the ground, says that something has been. Both cost nothing for materials that don't use them, and shadows ignore them.

  Tests: `tests/test_marble_garden_feel.py`, `tests/test_marble_garden_3d.py`, `tests/test_engine_3d.py`. Screenshots of the moments: `python tools/marble_garden_shots.py --feel`.
- **Marble Garden, phase 4 (Interface)** ([remakes/marble-garden.md](remakes/marble-garden.md#phase-4-interface)):
  - an animated HUD (`games/marble_tilt/hud3d.py`):
    - a brass stopwatch whose ring runs out, with marks for the second star and for your best time;
    - gems and seconds fly to where they are counted;
    - labels point at whatever is new on a course, until you have cleared it;
    - hints come when they matter, twice at most;
  - stars awarded one by one, and titles and tips from how the course ended;
  - new stars and courses arrive in the course select (`menu3d.py`), which now fits half a screen too;
  - a clear is saved the moment the marble is home, in both windows;
  - cover art for the launcher.
  - New in the engine: `Canvas.arc` draws a part of a ring with round ends, and `Canvas.ring` keeps its width in proportion at every window size.

  Tests: `tests/test_marble_garden_interface.py`, `tests/test_marble_garden_3d.py`, `tests/test_engine_2d.py`. Screenshots of the moments: `python tools/marble_garden_shots.py --interface`.
- **Marble Garden, phase 5 (Playtest)** ([remakes/marble-garden.md](remakes/marble-garden.md#phase-5-playtest)):
  - **Measured:** `tools/marble_garden_playtest.py` (report in `remakes/marble-garden-playtest.md`) plays the courses with three kinds of player: who gets home, what the stars ask for, what the gems are worth, keys against a stick, where the falls happen, and Time Attack.
  - **Changes in both windows:** a time limit and a mark for the second star measured for each course, gems that give back 1 second, a wider Pond Hop, and a Time Attack in which starting over no longer wipes out a fall.

  Tests: `tests/test_marble_garden_playtest.py`, `tests/test_marble_garden_3d.py`. After changing a course, run the tool again and set its two times (`levels.py`) by what it says.

  **Marble Garden is the seventh game fully remade on the engine.** Its 60 fps target still has to be confirmed on real GPUs.
- **Skyline Stack, phase 1 (Direction)**: [remakes/skyline-stack.md](remakes/skyline-stack.md).
  - A target frame you can play with the game's own rules, from the street to the edge of space, a line-up of the tower's parts, and a mood board, rendered by the engine (`tools/demos/skyline_stack_target.py`, `tools/demos/skyline_stack_moodboard.py`).
  - Art made in code, in `games/skyline_stack/`: floors of any size cut anywhere, the lifters and the gardens (`tower3d.py`), the city (`city3d.py`), the pictures on all of it, with the rooms, the clouds and the Earth (`surfaces3d.py`), and the five heights, their light and the camera (`art3d.py`).
  - The game's rules are plain numbers in a file of their own (`rules.py`). The classic window plays by it too, floor for floor as before.
  - `engine/painting.py`: noise that never repeats, soft steps and blends, and clouds with light in them, for pictures painted with numbers (moved here from Marble Garden).

  Tests: `tests/test_skyline_stack_art.py`.
- **Skyline Stack, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/skyline-stack.md](remakes/skyline-stack.md#phase-2-rebuild)). The classic window keeps its own drawing, and both share the game logic.
  - `games/skyline_stack/world3d.py` is everything round the tower as one long climb: one number, how many floors up the player's eye is, decides the light, the haze, what is there and how far the city has fallen away. Going up and coming back down are the same thing.
  - `view3d.py` is the scene: the floors, the slab in the air, what falls, and the camera. Floors that have stood for a second are joined, eight to a piece. `effects3d.py` holds the glass, dust, gold and rubble, and `hud3d.py` a first HUD.
  - The city is painted while the game waits for it, the clouds and the Earth while the first floors go up, all on a background thread.
  - The game tells the scene of moments (`SkylineStack._tell`).
  - New in the engine:
    - `Material.soft`: see-through surfaces fade out where they meet something solid, instead of being cut off there in a hard line (clouds, mist, dust);
    - the noise that the painted pictures are made of (`painting.rough`, `procedural.value_noise`) is worked out in strips, several times faster and with the same result.
- **Skyline Stack, phase 3 (Feel)** ([remakes/skyline-stack.md](remakes/skyline-stack.md#phase-3-feel)):
  - **Sound, in both windows** (`games/skyline_stack/sound.py`): an air for each of the five heights, lifters you hear go by, and landings that sound of concrete, glass or bolts, in the key of the music.
  - **Motion in the engine window** (`motion3d.py`): slabs lean at the ends of their swing and are level over the middle, the tower gives on a spring, and lights flicker as floors land. None of it touches the rules, and the camera no longer moves for a landing.
  - **The city and the sky are alive** (`life3d.py`, and `city3d.Traffic` and `Walkers`): traffic lights, people on their way round the block, pigeons, and whoever is heard flying past.
  - **One set of numbers for every height** (`rules.HEIGHTS`, `rules.between`): the light, the clouds and the sound all change over the same floors.

  Tests: `tests/test_skyline_stack_3d.py`, `tests/test_skyline_stack_feel.py`, `tests/test_skyline_stack_art.py`, `tests/test_engine_3d.py`. Screenshots of the moments: `python tools/skyline_stack_shots.py`.
- **Skyline Stack, phase 4 (Interface)** ([remakes/skyline-stack.md](remakes/skyline-stack.md#phase-4-interface)):
  - an animated HUD (`games/skyline_stack/hud3d.py`):
    - floors that roll over like the number in a lift, and a light for each perfect landing in a row;
    - a lift shaft with the five heights and your best tower;
    - a plan of the floor you have left, with what the last cut took;
    - three moving drawings before the first games, and hints when they matter, twice at most;
  - the finished tower is marked where things happened, beside a panel with a title and a tip;
  - any button goes on from there, and R starts again at once;
  - clouds that reach the sides of a 32:9 window;
  - cover art for the launcher.
  - Shared: a scene can set `toast_low` to say how far over the lower edge trophy notices begin.

  Tests: `tests/test_skyline_stack_interface.py`, `tests/test_skyline_stack_3d.py`. Screenshots of the moments: `python tools/skyline_stack_shots.py --interface`.
- **Skyline Stack, phase 5 (Playtest)** ([remakes/skyline-stack.md](remakes/skyline-stack.md#phase-5-playtest)):
  - **Measured:** `tools/skyline_stack_playtest.py` (report in `remakes/skyline-stack-playtest.md`) plays the rules with three kinds of player, and with hands of every steadiness: how high towers get, what ends a run, how soon each height and trophy comes, what a slow picture costs, and Zen. It checks itself against the game, frame by frame.
  - **Changes in both windows:** a slab that goes on getting faster after floor 36 and floors that grow back less in the thin air, so that a run has an end; a drop from where the last picture showed the slab; a slab that comes in again after a pause; a tip for whoever keeps letting go late or early; and a record of perfect landings in Zen.
  - **For games with one button to press at the right moment:** act on the press before moving things on, or everything happens one picture later than the player saw it. `Scene.resume` is the place to undo what a pause gives away.

  Tests: `tests/test_skyline_stack_playtest.py`. After changing a number in `rules.py`, run the tool again.

  **Skyline Stack is the eighth game fully remade on the engine.** Its 60 fps target still has to be confirmed on real GPUs.
- **Tumble Block, phase 1 (Direction)**: [remakes/tumble-block.md](remakes/tumble-block.md).
  - A target frame you can play with the game's own rules, any of the 24 levels in any of the four places, a line-up of the block and every floor that does something, and a mood board, rendered by the engine (`tools/demos/tumble_block_target.py`, `tools/demos/tumble_block_moodboard.py`).
  - Art made in code, in `games/block_roll/`: pillars, floors, plates, bridges, the goal and the block (`pillars3d.py`), the lakes and what grows and drifts there (`lake3d.py`), the pictures on all of it (`surfaces3d.py`), and the four places, their light and the camera (`art3d.py`).
  - New in the engine: see-through water can mirror the scene (`Material.planar_reflection` with `alpha_mode="blend"`). With a `soft` of a few metres it is clear at the shore and thickens with its depth.

  Tests: `tests/test_tumble_block_art.py`, `tests/test_engine_3d.py`.
- **Tumble Block, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/tumble-block.md](remakes/tumble-block.md#phase-2-rebuild)). The classic window keeps its old look, and both share the game logic.
  - `games/block_roll/view3d.py` is the scene: the lake, the level and the block, how it lies, and how it falls. Lakes are laid out on a background thread, the next level while you play this one, and the last five are kept. `effects3d.py` holds the dust, splashes, flashes and the small life on the lakes, `motion3d.py` how floors give and plates spring, `sound.py` every sound, `hud3d.py` a first HUD, and `menu3d.py` the level select, with the chosen level live beside the cards.
  - The game tells the scene of moments (`TumbleBlock._tell`).
  - The 24 pictures on the cards are the game's own (`python tools/tumble_block_shots.py --pictures`). Take them again after changing a place or a level.
  - New in the engine: while `Ahead` makes something on its thread, Python passes from thread to thread ten times as often. The frames drawn meanwhile no longer stutter nearly as much, in any of the remade games.

  Tests: `tests/test_tumble_block_3d.py`, `tests/test_engine_3d.py`. Screenshots of the places and moments: `python tools/tumble_block_shots.py`.
- **Tumble Block, phase 3 (Feel)** ([remakes/tumble-block.md](remakes/tumble-block.md#phase-3-feel)):
  - **Sound, in both windows** (`games/block_roll/sound.py`): an air for each of the four lakes, and a block that sounds of its weight, the floor and the amber. Most sounds have a recording, mixed from finished ones by `tools/audio/more_effects.py`.
  - **Motion in the engine window** (`motion3d.py`): floors give on springs, the block rocks on its leading edge, and an undo rolls back over the same edge. None of it touches the rules or makes the game wait.
  - **The lakes are alive** (`life3d.py`): whoever is heard is also seen. For this, `Life.look` is told where the camera is and what its frame holds, and `Life._seen` finds water in the picture that no pillar hides.
  - New in the engine: `Mesh.vao` lays out only the data a program uses, so the shadow pass no longer causes an OpenGL error.

  Tests: `tests/test_tumble_block_feel.py`, `tests/test_tumble_block_3d.py`, `tests/test_engine_3d.py`. Screenshots of the moments: `python tools/tumble_block_shots.py --feel`.
- **Tumble Block, phase 4 (Interface)** ([remakes/tumble-block.md](remakes/tumble-block.md#phase-4-interface)):
  - `hud3d.py` is the finished HUD: stone tablets with the moves as a way of stones, the level's name, a dial, what is new in a level pointed out where it is, hints, and the panel at the end. `menu3d.py` is the finished level select, where new stars and an opened lock arrive when you come back.
  - `rules.ways_home` knows the fewest moves home from every state of a level, so the end can tell which moves brought the block closer.
  - In the engine window the game's own panel stands in for the shared results: `game_over(delay=math.inf)` counts the run and its trophies, and `TumbleBlock._choose` goes on from there.
  - The launcher cover is the game's own picture (`python tools/tumble_block_shots.py --cover`).

  Tests: `tests/test_tumble_block_interface.py`, `tests/test_tumble_block_3d.py`. Screenshots of the moments: `python tools/tumble_block_shots.py --interface`.
- **Tumble Block, phase 5 (Playtest)** ([remakes/tumble-block.md](remakes/tumble-block.md#phase-5-playtest)):
  - **Measured:** `tools/tumble_block_playtest.py` (report in `remakes/tumble-block-playtest.md`) plays every level with three kinds of player who see only so far ahead: how hard each one is, whether they come in a good order, what a fall, an undo and a hint are worth, and how quick a hand the controls can follow. It checks itself against the game, roll by roll.
  - **Changes in both windows:** a new order of levels in three of the four places; one step back after a fall; a hint for the third star; rolls that wait for each other, and faster ones while they do; a held key that stops at the edge; and clay in Fracture that has to be crossed.
  - **Levels that move:** a save knows levels by their number. `levels.ORDER` says which order it was made in, and `levels.carried_over` moves what was won along, once. `Level.lake` keeps the surroundings of a level with it, wherever it comes.
  - **For puzzles:** let `inp.pressed` act every time and `inp.nav` only where a repeat is harmless, and keep more than one input waiting while something is still moving.

  Tests: `tests/test_tumble_block_playtest.py`. After changing a level, run the tool again, and take its picture again.

  **Tumble Block is the ninth game fully remade on the engine, and the last of the 3D games.** Its 60 fps target still has to be confirmed on real GPUs.

- **Neon Arena, phase 1 (Direction)**: [remakes/neon-arena.md](remakes/neon-arena.md).
  - A target frame in which the real game runs, with its own rules, in any of the four yards, a line-up of your ship and every enemy, and a mood board, rendered by the engine (`tools/demos/neon_arena_target.py`, `tools/demos/neon_arena_moodboard.py`).
  - Art made in code, in `games/neon_arena/`: enemies, ship, shots and gems as neon tubes (`cast3d.py`), the net of wire (`net3d.py`, with the same methods as the classic `WarpGrid`), the yard, its sign and the frame (`yard3d.py`), the pictures on all of it (`surfaces3d.py`), and the four yards, their light and the camera (`art3d.py`).
  - New in the engine:
    - `groundlight.GroundLight`: the light of hundreds of lamps on a flat floor, worked out as one picture in a single draw. `Renderer3D.ground` holds it and `Material.ground_light` shows it. Use it in games seen from above, where the 64 lamps of a scene are not enough. A floor that mirrors the scene as well shows the lamps in the mirror, and no highlight on top.
    - `wires.WireNet`: lines of light through a grid of knots that a game moves about.
    - `Renderer3D.draw_extra(thing)`: something that draws itself among the see-through surfaces, and in the mirror.
    - `typeface.skeleton(character)`: the centre lines of a letter, to bend it from something.

  Tests: `tests/test_neon_arena_art.py`, `tests/test_engine_3d.py`, `tests/test_typeface.py`.
- **Neon Arena, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/neon-arena.md](remakes/neon-arena.md#phase-2-rebuild)). The classic window keeps its old look, and both share the game logic.
  - `games/neon_arena/view3d.py` is the scene: the yard, the sign's letters, the way to the next yard, and the pointer's place on the net. All four yards are made on a background thread, the first one while the game waits, and sent to the GPU a few milliseconds at a time. `effects3d.py` holds the sparks, gas, splinters and rings, `hud3d.py` a first HUD with the two thumb sticks.
  - The game tells the scene of moments (`NeonArena._tell`).
  - The daily challenge decides where a group comes when it is sent (`NeonArena._send`), with dice nothing else draws from, so it is the same for everybody.
  - New in the engine: `textures.bleed_alpha` only works on the edges it fills in, about six times as fast on a large picture, with the same result. All remade games load their cut-out pictures faster.

  Tests: `tests/test_neon_arena_3d.py`, `tests/test_engine_2d.py`. Screenshots of the yards and moments: `python tools/neon_arena_shots.py`.
- **Neon Arena, phase 3 (Feel)** ([remakes/neon-arena.md](remakes/neon-arena.md#phase-3-feel)):
  - **Sound, in both windows** (`games/neon_arena/sound.py`): an air for each of the four yards, tubes that hum louder the nearer they are, and a voice for each kind of glass. `NeonArena.hear` plays a sound from where it happens in the picture, `NeonArena.feel` shakes the gamepad and never lets a small moment cut a big one short. Most sounds have a recording, mixed from finished ones by `tools/audio/more_effects.py`.
  - **Motion in the engine window** (`motion3d.py`): `Flight` is the ship's weight, `Glass` what hits do to the tubes, and `Current` the yard's wiring (letters that strike, lamps that come on one after another, lights that sag). None of it touches the rules.
  - **The yards are alive** (`life3d.py`): whoever is heard is also seen, in the strip behind the net.

  Tests: `tests/test_neon_arena_feel.py`, `tests/test_neon_arena_3d.py`. Screenshots of the moments: `python tools/neon_arena_shots.py --feel`.
- **Neon Arena, phase 4 (Interface)** ([remakes/neon-arena.md](remakes/neon-arena.md#phase-4-interface)):
  - `hud3d.py` is the finished HUD: two neon signs in the far corners with the multiplier in ten tubes, the way to the next smart bomb and ship, the level or wave, and what is left; new kinds of enemies introduced where they are; hints; and one panel at the end with how the multiplier climbed.
  - `hud3d.frame(size)` works out where the field and the old sign are in a window, so everything is placed round them. Words on the field go through `Hud._room`, which fades them as long as your ship or an enemy is under them.
  - The game remembers what the panel tells: `NeonArena.climb`, `losses`, `bombed`, `downed` and the gems. `NeonArena.ending` is the title and the tip, the same in both windows.
  - The launcher cover is the game's own picture (`python tools/neon_arena_shots.py --cover`).

  Tests: `tests/test_neon_arena_interface.py`, `tests/test_neon_arena_3d.py`. Screenshots of the moments: `python tools/neon_arena_shots.py --interface`.
- **Neon Arena, phase 5 (Playtest)** ([remakes/neon-arena.md](remakes/neon-arena.md#phase-5-playtest)):
  - **Measured:** `tools/neon_arena_playtest.py` (report in `remakes/neon-arena-playtest.md`) lets made-up players fly in the game itself: how far they get in Survival and Waves, what takes their ships, what smart bombs are worth, how a new ship fares, aiming with keys, slow and fast computers, and how far daily challenges differ.
  - **Changes in both windows:** every extra ship takes twice the points of the last (`gift_at`), so that a run has an end; saved smart bombs are kept; a bomb brings three seconds in which nobody else is sent out in Survival; a new ship's protection lasts while something is on top of it; the same rate of fire on every computer; and a daily challenge that sends the same groups to everybody.
  - **For games with fast shots:** `NeonArena.update` works long frames out in parts of 1/50 s, and carries what is left of a wait over to the next (`fire_cd`, `dir_t`). Setting a timer back to its full length instead makes everything a little slower, and by how much depends on the computer. What is drawn once a picture, like the net's dents, has to stay outside the parts.
  - **For a day that is the same for everybody:** draw from a seeded source only what does not depend on the player. Here a group is chosen by when it was due, not by when it could come.

  Tests: `tests/test_neon_arena_playtest.py`. After changing a number in `game.py` or `waves.py`, run the tool again.

  **Neon Arena is the tenth game fully remade on the engine, and the first of the flat ones.** Its 60 fps target still has to be confirmed on real GPUs.

- **Ember Depths, phase 1 (Direction)**: [remakes/ember-depths.md](remakes/ember-depths.md).
  - A target frame in which the real game runs, with its own rules, on any of the ten floors, line-ups of everyone and everything in it, and a mood board, rendered by the engine (`tools/demos/ember_depths_target.py`, `tools/demos/ember_depths_moodboard.py`).
  - Art made in code, in `games/depths/`: the stones of four realms and their pictures (`stone3d.py`), what stands and hangs about and everything to be found (`props3d.py`), you, the creatures and the bosses (`cast3d.py`), a floor of the game as a place, with its light (`halls3d.py`), and the realms, the lantern and the camera (`art3d.py`).
  - New in the engine:
    - `masonry`: building in cut stone. It was Lantern Maze's own until now, and its halls come out exactly as before.
    - `GroundLight.wrap`: how much of the light on the floor walls and figures take as well, 0 to 1.
    - `GroundLight.veil`: how much the alpha of that picture hides. At 1, nothing shows where the alpha is 0, whatever lights it. Use it in games where the player must not see what they have not found.
    - `figure.drape`: cloth on a body, which came over from Spectre Hunter.
    - The first two are 0 unless a game sets them, and they only touch materials with `ground_light`.

  Tests: `tests/test_ember_depths_art.py`, `tests/test_engine_3d.py`.
- **Ember Depths, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/ember-depths.md](remakes/ember-depths.md#phase-2-rebuild)). The classic window keeps its old look, and both share the game logic.
  - `games/depths/view3d.py` is the scene: the floor, everybody on it, the lantern, and the pointer's place on the tiles. `effects3d.py` holds the chips, sparks, smoke, rings and bolts, `hud3d.py` a first HUD with the pack and the map.
  - The next floor is made on a background thread from `World.peek`, which looks at a floor without touching the run's own dice, and sent to the GPU a few milliseconds at a time.
  - The game tells the scene of moments (`LanternDepths._tell`).
  - The choice of stones and the picture of the light are kept from frame to frame, and only worked out again when something has changed (`halls3d.Halls.draw`, `halls3d.Sight`).
  - New in the engine: `ahead.Ahead.has` says whether something has been asked for.

  Tests: `tests/test_ember_depths_3d.py`. Screenshots of the realms and moments: `python tools/ember_depths_shots.py`.
- **Ember Depths, phase 3 (Feel)** ([remakes/ember-depths.md](remakes/ember-depths.md#phase-3-feel)):
  - **When things happen, in both windows** (`games/depths/beats.py`): the rules settle a turn at once, and `beats` says when each thing of it is seen, heard and felt. `LanternDepths.health` and `LanternDepths.told` give the health, messages and score as far as you have seen; whatever draws them should ask there, not the rules.
  - **Sound, in both windows** (`sound.py`): an air for each of the four realms, the lantern's flame, steps by floor and armour, and a voice for everybody. `LanternDepths.hear` plays a sound from a tile, `LanternDepths.feel` shakes the gamepad and never lets a small moment cut a big one short. Many sounds have a recording, mixed from finished ones by `tools/audio/more_effects.py`.
  - **Weight in the engine window** (`motion3d.py`): `Lantern` is a pendulum on the hero's crook, `Give` a body that is pushed or pressed, and `Eye` what the camera does besides following you. None of it touches the rules.
  - **The realms are alive** (`life3d.py`): a moth, rats, bats, fish, drops and sparks, only where you see the floor.

  Tests: `tests/test_ember_depths_feel.py`, `tests/test_ember_depths_3d.py`. Screenshots of the moments: `python tools/ember_depths_shots.py --feel`.
- **Ember Depths, phase 4 (Interface)** ([remakes/ember-depths.md](remakes/ember-depths.md#phase-4-interface)):
  - `hud3d.py` is the finished HUD: your lantern with its oil, your health, the way down, who is near, the pack with what you wield and wear, introductions and hints. `panels3d.py` holds what opens over it: the panel before the first step, the pack, the big plan, and one panel at the end with the plans of all floors, your health and light turn by turn, and what took your health.
  - `plan3d.py` paints the plans, small, large and at the end, from what has been explored and nothing else. A chest with teeth is a chest there.
  - The pictures of creatures and finds are the 3D figures themselves, drawn once each (`view3d.Kit`).
  - The game remembers what the panel tells: `LanternDepths.story` (one entry a turn), `World.hurt_by`, `World.kills_by`. `LanternDepths.ending` is the title and the tip, the same in both windows.
  - The launcher cover is the game's own picture (`python tools/ember_depths_shots.py --cover`).

  Tests: `tests/test_ember_depths_interface.py`, `tests/test_ember_depths_3d.py`. Screenshots of the moments: `python tools/ember_depths_shots.py --interface`.
- **Ember Depths, phase 5 (Playtest)** ([remakes/ember-depths.md](remakes/ember-depths.md#phase-5-playtest)):
  - **Measured:** `tools/ember_depths_playtest.py` (report in `remakes/ember-depths-playtest.md`) lets made-up players go down by the game's own rules: how deep they get, what ends their runs, whether the oil lasts, what the bosses, the potions and different ways to play are worth, and how far daily challenges differ.
  - **Changes in both windows:** nobody aims from out of the dark (`World._act`, `World._wake`), blows that armour can stop grow as fast as armour does (`data.PIERCING` names those it cannot), imps are worth nothing, and a boss is worth as much as a floor (`World.score`).
  - **New in the renderer:**
    - `draw_instanced(..., still={})`: keep one dict for each group of copies that does not change, and what was worked out for it is used again.
    - `draw_groups`: many small groups in one call, which costs less than a call for each.
  - **For games where not seeing is the danger:** whoever harms you from afar should have to be seen first, and by a turn or a moment, not by the same one. Otherwise getting better does not help.

  Tests: `tests/test_ember_depths_playtest.py`, `tests/test_engine_3d.py`. After changing a number in `data.py` or `world.py`, run the tool again.

  **Ember Depths is the eleventh game fully remade on the engine.** Its 60 fps target still has to be confirmed on real GPUs.
- **Flutter, phase 5 (Playtest), ready for review** ([remakes/flutter.md](remakes/flutter.md)): the next flat game made again in 3D. The classic window keeps its old look, and both share the game logic.
  - `games/flutter/`: `art3d.py` (the colonnade, the moth and the hours of the day), `view3d.py` (light, wind, falls), `hud3d.py` (the interface).
  - For a sky made on the processor: work it out on a background thread down to half floats, and send it in strips, one in a frame. `Environment.from_hdr` does all of that at once and stops the game for 0.2 to 0.3 s.
  - For games that show more of the way than they used to: what is laid early must be as hard as if it had been laid late. Work it out from where a thing will be met, not from now.
- **Hex Pulse, phase 5 (Playtest), waiting for review** ([remakes/hex-pulse.md](remakes/hex-pulse.md)): a flat game made again in 3D. The classic window keeps its old look, and both share the game logic.
  - `games/hex_pulse/`: `track.py` (what comes and when), `places.py` (the five places and their walls), `view3d.py` (camera and falls), `life3d.py` (what is alive in each place), `sound.py`, `effects3d.py`, `hud3d.py` (the interface), `signs3d.py` (what each place asks, as moving drawings).
  - New in the sound: `Audio.instead` puts a game's own sounds in the place of shared ones while it is open.
  - Measured by `tools/hex_pulse_playtest.py` (report in `remakes/hex-pulse-playtest.md`). After changing a number in `track.py`, run it again.
  - For games that get faster: when everything always comes as soon as the rules allow, each player meets a wall at one and the same second. Let the pressure vary, and more and more of it press.

  Tests: `tests/test_hex_pulse_3d.py`. Screenshots: `python tools/hex_pulse_shots.py`.
- **Astro Drift, phase 1 (Direction)**: [remakes/astro-drift.md](remakes/astro-drift.md).
  - A target frame in which the real game runs, with its own rules, in five places, a line-up of everything that flies, and a mood board, rendered by the engine (`tools/demos/astro_drift_target.py`, `tools/demos/astro_drift_moodboard.py`).
  - Art made in code, in `games/astro_drift/`: the rocks and what is in them (`rocks3d.py`), the tug, the saucers and the shots (`cast3d.py`), five worlds painted with numbers (`worlds3d.py`), the sky they hang in with the lamps of the edge (`sky3d.py`), how the sky repeats (`field3d.py`), and the places and the camera (`art3d.py`).
  - New in the engine:
    - `mesh.icosphere`: a ball of even triangles without poles, as points and corners, to push into shape.
    - `procedural.noise3`: fractal noise in space, for boulders and planets, whose skin should have no seams.
  - Good to know:
    - A card laid on by adding (`alpha_mode="add"`) still picks up a sheen of the surroundings all over. Give it a base texture whose alpha is how much light there is, as `sky3d.light_only` does, and there is nothing where it is black.
    - A field that wraps round needs its edge in the picture, or things appear from nowhere. `field3d.copies` says where everything is to be seen, and how bright.

  Tests: `tests/test_astro_drift_art.py`, `tests/test_engine_3d.py`.
- **Astro Drift, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/astro-drift.md](remakes/astro-drift.md#phase-2-rebuild)). The classic window keeps its old look, and both share the game logic.
  - `games/astro_drift/view3d.py` is the scene: the five places, the way from one to the next, the next wave's rocks on their way up, and Zen's moving sun. `effects3d.py` holds crust, crystals, wreckage, rings and lamps, which show on both sides of the edge, and `hud3d.py` a first HUD with two buttons for touch.
  - Rocks and worlds are made on two background threads. The game only waits for the first rocks. A world that isn't ready comes out of the dark later, and painting stops when the window closes.
  - The game tells the scene of moments (`AstroDrift._tell`) and settles the next wave when the pause before it begins (`_plan_wave`), so that the scene can show it coming. No rock starts near the ship, measured across the edge.
  - Waves, saucers and the way a rock breaks each have dice of their own, so the daily challenge is the same for everybody.
  - New in the engine: `textures.Later.upload_part` sends a large picture to the GPU a few rows at a time, over several frames. A world is 18 MB.

  Tests: `tests/test_astro_drift_3d.py`, `tests/test_engine_3d.py`. Screenshots of the places and moments: `python tools/astro_drift_shots.py`.
- **Astro Drift, phase 3 (Feel)** ([remakes/astro-drift.md](remakes/astro-drift.md#phase-3-feel)):
  - **Sound, in both windows** (`sound.py`): an air for each of the five places, a stone for each kind of rock, and a voice for each saucer. `AstroDrift.hear` plays a sound from a place on the field, and `AstroDrift.feel` shakes the gamepad and never lets a small moment cut a big one short. Many sounds have a recording, mixed from finished ones by `tools/audio/more_effects.py`.
  - **Weight in the engine window** (`motion3d.py`): `Flight` is the tug, `Sway` the saucers, `Fresh` the pieces of a rock that has just broken, and `Gaze` the camera. None of it touches the rules.
  - **The places are alive** (`life3d.py`): what the radio picks up can be seen far below the field, on the side it is heard from. The game tells the scene with a `heard` event; `sound.WHERE` keeps each to the part of the picture where its world is.

  Tests: `tests/test_astro_drift_feel.py`. Screenshots of the moments: `python tools/astro_drift_shots.py --feel`.
- **Astro Drift, phase 4 (Interface)** ([remakes/astro-drift.md](remakes/astro-drift.md#phase-4-interface)):
  - `hud3d.py` is the finished interface. Everything is told in the strips over and under the field, where the sky only repeats itself, so nothing ever hides a rock. What does stand on the field, words between two waves and the names of new saucers, asks `Hud._under` first whether anything is there, and steps aside.
  - `portraits3d.py` takes small pictures of 3D things for an interface: with the scene's own meshes, materials and light, one in a frame, with clean edges at any size. Ask for one with `DriftView.portrait(name)`, which is None until it is there.
  - The game remembers what the end panel tells: `AstroDrift.losses`, `downed`, `wrecks`, `flawless`, `jumps` and `climb`. `AstroDrift.ending` is the title and the tip, the same in both windows.
  - **Changed in both windows:** a bonus that takes you past the next 10,000 points brings the extra ship at once (`AstroDrift._gift`).
  - **For every game:** trophy notices are as wide as their heading. A game with a panel at the end can move them out of its way with `toast_low`.
  - The launcher cover is the game's own picture (`python tools/astro_drift_shots.py --cover`).

  Tests: `tests/test_astro_drift_interface.py`, `tests/test_astro_drift_3d.py`. Screenshots of the moments: `python tools/astro_drift_shots.py --interface`.
- **Astro Drift, phase 5 (Playtest)** ([remakes/astro-drift.md](remakes/astro-drift.md#phase-5-playtest)):
  - **Measured:** `tools/astro_drift_playtest.py` (report in `remakes/astro-drift-playtest.md`) lets made-up players fly in the game itself: how far they get, what takes their ships, how the waves differ, and what jumps, hunting saucers, the mouse, a slow computer and the day of a challenge are worth.
  - **Changes in both windows:** extra ships cost twice as much after the fifth (`gift_at`), a jump that goes well comes out where there is room (`AstroDrift._landing`), each place has three kinds of wave (`character`, `AstroDrift._plan_wave`), and Zen's multiplier goes up to ×10 (`MULT_MOST`, `MULT_ROCK`).
  - **The same game on every computer:** `AstroDrift.update` works long frames out in parts of at most `STEP` seconds, and what is left of the pause between two shots carries over. Neon Arena does the same. Any game in which small, fast things hit each other should.
  - **For games that show a risk:** measure what happens after it went well, too. The dial was right about jumps that fail, and silent about those that end in front of a rock.

  Tests: `tests/test_astro_drift_playtest.py`. After changing a number in `game.py`, run the tool again.

  **Astro Drift is the thirteenth game fully remade on the engine.** Its 60 fps target still has to be confirmed on real GPUs.
- **Astro Drift, phase 6 (Deep space)** ([remakes/astro-drift.md](remakes/astro-drift.md#phase-6-deep-space)): the same game in a deeper picture. What it is made of belongs to the engine:
  - **Space** (`engine/cosmos.py`): `Cosmos.show` hangs a `Planet` (a gas giant, ice, crust over fire, or land and seas under clouds, each with air and, if it likes, a ring), a `Star`, stars and a `Gas` behind a scene. Set it as `Renderer3D.backdrop` after `begin()`, and it takes the place of the environment's own sky for that one picture. Everything is worked out for each pixel from one block of noise (`NoiseVolume`), and detail stops where a pixel could no longer show it. Only the gas is made beforehand: `Gas.bake` does as many rows at a time as there is time for. A world hides the see-through things and the fire behind it. Solid things are drawn before it, so keep them nearer than it is.
  - **Fire** (`engine/blaze.py`): a `Blaze` is told each frame of balls of fire, flames, bolts, trails and halos, and drawn with `Renderer3D.draw_extra`. A ball is looked through step by step, so it has a body, and it lights itself. Lamps for it are the game's to place.
  - **The lens** (`engine/frame.py`): three more keys in `Frame.post`. `glare` is a light in the picture (`Glare`), with shafts that whatever stands before it cuts out; `waves` bend the picture where they run (`Wave`); `fringe` parts the colours towards the edges. Without any of them the frame is put together exactly as before.
  - **A second sun** (`Renderer3D.back_light`): a light without shadows, for the edges of things. It is gone again after every picture.
  - **For games with a bright world behind them:** `Planet.sunlight` is how much of the sun's light gets to it. Measure that nothing behind the field is brighter than what is on it. And put fire behind whatever can hit the player, all of it: a ball of fire on a leaning field comes up through it at its far side, unless it is moved back by as much.
  - `games/astro_drift/worlds3d.py` says what the five worlds are made of, `sky3d.py` hangs them up, with the belt of rocks on the way down to them, and `effects3d.py` decides what burns, bends and trails.

  Tests: `tests/test_engine_cosmos.py`, and the game's own.
- **Paddle Duel, phase 1 (Direction)** ([remakes/paddle-duel.md](remakes/paddle-duel.md)): four tables in four rooms of a grand hotel, their opponents and a cat, with the real game running in the target scene (`tools/demos/paddle_duel_target.py`). New in the engine:
  - `mesh.rounded_box`: a box whose edges are round, for furniture and frames. An edge without a radius never catches the light, and that is what makes things look like toys. Flat sides stay flat, and `uv_scale` lays a texture on all of them at the same size.
  - `Blaze(ctx, None)`: halos and trails alone, without the block of noise that fire needs.
  - **For games on a polished table:** set `reflection_plane` to its top, give its material `planar_reflection`, and measure the ball against the brightest inlay at its slowest speed, not at its fastest.

  Tests: `tests/test_paddle_duel_art.py`, `tests/test_engine_3d.py`.
- **Paddle Duel, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/paddle-duel.md](remakes/paddle-duel.md#phase-2-rebuild)). The classic window keeps its old look, and both share the game logic.
  - `PointLight.above`: a lamp lights nothing below this height. A lamp over a table that casts no shadows would otherwise shine through it onto the floor.
  - **For games in a room:** when the lamp that casts the shadows moves, its shadow map can't be kept. Join what stands still into one piece for each material, and add one more with `shadow_only` that casts all the shadows (`games/paddle_duel/table3d.py`, `together`). In the Salon that took a lamp's 251 draws down to 70.
  - **For games with their own chance:** give the rules dice of their own (`random.Random`). Then sparks and sounds can't change a match, and both windows can be compared step by step.
  - `games/paddle_duel/view3d.py` makes a room on two threads while the window goes on, and keeps the last two. `compose` puts the whole picture together, for the game and for the target scene.

  Tests: `tests/test_paddle_duel_3d.py`, `tests/test_engine_3d.py`.
- **Paddle Duel, phase 3 (Feel)** ([remakes/paddle-duel.md](remakes/paddle-duel.md#phase-3-feel)):
  - **Sound, in both windows** (`sound.py`): an air for each of the four rooms, a glass ball that rings one step higher with every hit of a rally, and a way to be pleased for each opponent. `PaddleDuel.hear` plays a sound now or in a moment, and `PaddleDuel.feel` shakes the gamepad and never lets a small moment cut a big one short. Many sounds have a recording, mixed from finished ones by `tools/audio/more_effects.py`.
  - **Weight in the engine window** (`motion3d.py`): `Recoil` is a paddle on its rod, `Manner` whoever sits across, `Nap` the cat, and `Gaze` the camera. None of it touches the rules.
  - **The rooms are alive** (`life3d.py`): whatever is heard now and then can be seen on the side it is heard from. The game tells the scene with a `heard` event.
  - **For games you aim in with the pointer:** the camera keeps still while there is something to aim at, and leans only in between. `art3d.camera` limits how far, so that the table never leaves the picture in any shape of window.
  - **For sounds that play notes:** don't vary their pitch as you do with knocks and rustles, or they are out of tune with the music (`sound.TUNED`).

  Tests: `tests/test_paddle_duel_feel.py`. Screenshots of the moments: `python tools/paddle_duel_shots.py --feel`.
- **Paddle Duel, phase 4 (Interface)** ([remakes/paddle-duel.md](remakes/paddle-duel.md#phase-4-interface)):
  - **Plates round the table** (`hud3d.py`): nothing is drawn over the court while the ball is on it. `Hud.sill` is where the table ends in the window, and what stands under it is measured from there.
  - **A picture taken in the game** (`DuelView.photograph`): the scene is drawn once more, with another camera (`art3d.portrait`), into a texture the interface shows. Two things to know: bind `gfx.screen` before you release the framebuffer you drew into, and leave out what hangs right before that camera (`effects3d.CLEAR`).
  - **For results that are no amounts:** make them a number that is higher the better they are (`as_score`), and say it in words with `format_score`. `GameInfo.counts_up = False` keeps the results screen from counting up to it.
  - **For anything that fades out under the results:** a game that is covered has no time of its own any more. Give what leaves at least a frame's time (`Hud.gone`).
  - The results screens of both windows have room for two lines about a game.

  Tests: `tests/test_paddle_duel_interface.py`, `tests/test_shell_screens.py`. Screenshots of the moments: `python tools/paddle_duel_shots.py --interface`.
- **Paddle Duel, phase 5 (Playtest)** ([remakes/paddle-duel.md](remakes/paddle-duel.md#phase-5-playtest)):
  - **Measured:** `tools/paddle_duel_playtest.py` (report in `remakes/paddle-duel-playtest.md`) lets made-up players play the game itself: who beats whom and how high, how long matches and rallies are, what each kind of hit is worth, and what a device, the angle you see the table at, a trick or a slow computer changes.
  - **Changes in both windows:** the opponents' mistakes come from what they are made to do (`cpu.py`: `RAIL`, `CURVED`, `TIRE`), the best of them curves the ball himself (`SLICE`), a ball off the end of a paddle is faster for one shot (`DRIVE`), serves are slower against the first one (`BALL_EASY`), and no tip at the end is one of the last two (`PaddleDuel._say`).
  - **A gamepad for each player** (`core/input.py`): every one has a state of its own (`Pad`), and a seat that goes to whoever touches one first. `Input.seated(1)` is the second player's, and `rumble(..., seat=1)` shakes only that one. Games for one player hear them all together, as before. One that is unplugged lets go of whatever was held on it, and the app pauses if somebody was playing with it.
  - **For opponents:** if their mistakes are dice alone, every way to play is worth the same, and the dullest wins. Measure what each kind of move wins by itself, not only who wins the match.

  Tests: `tests/test_paddle_duel_playtest.py`. After changing a number in `cpu.py` or `game.py`, run the tool again.

  **Paddle Duel is the thirteenth game fully remade on the engine.** Its 60 fps target still has to be confirmed on real GPUs.
- **Paddle Duel, phase 6 (Lacquer and light)** ([remakes/paddle-duel.md](remakes/paddle-duel.md#phase-6-lacquer-and-light)): the same game in better materials, and with a stronger feel. What they are made of belongs to the engine. All of it is off by default:
  - **Varnish** (`Material.coat`, `coat_roughness`): a clear layer over everything else. What lies under it keeps its own roughness and its `normal_tex`, while the varnish mirrors the surroundings, and the scene too where there is `planar_reflection`. For lacquered wood, enamel, glazed china and patent leather.
  - **Cloth** (`sheen`, `sheen_strength`, `sheen_roughness`): the light that standing fibres catch where a surface turns away. Velvet takes about 0.8, wool 0.1.
  - **Brushed metal** (`brushed`, -1 to 1): fine lines along the picture's width or across it, with highlights drawn out the other way. The mesh needs a picture that runs with the lathe, as `mesh.lathe` and `mesh.sweep` give it.
  - **Fur** (`fur`, `layers`, `hairs`, `combed`): the mesh is drawn again and again, a little further out each time, with fewer hairs in it. For a cat, a carpet, a lawn and a clipped hedge. `hairs` are counted in the mesh's own units. Medium quality draws 6 layers of 10, Low 3 or 4. Every layer costs the whole mesh once more, so keep such meshes plain and give small things few layers.
  - **Light that runs through metal** (`Material.pulse`, `Renderer3D.pulses`): circles on the ground plane, each with a middle, a radius, a width and a light. Only what is metal in a material shows them, so inlays light up and the lacquer between them doesn't. Four at a time.
  - **Sunbeams** (`Renderer3D.beams`): the air shows the sun's light, and the shadows in it. Needs the sun's shadows. 0.01 to 0.02 is plenty.
  - **A second mirror** (`Renderer3D.floor_plane`, `Material.mirror=1`): for a floor under a polished table. It costs the scene once more, so Low does without.
  - **For slow motion:** let the rules' clock run slower (`PaddleDuel.pace`), begin only once nothing can be changed any more, and give the same clock to whatever flies in the picture. Compare the result of a match with and without it in a test.

  Tests: `tests/test_paddle_duel_rich.py`, `tests/test_engine_3d.py`.
- **Blockfall, phase 1 (Direction)** ([remakes/blockfall.md](remakes/blockfall.md)): a tall window that you set with cut stones, in six halls that look out on six hours, with the real game running in the target scene (`tools/demos/blockfall_target.py`). New in the engine:
  - **Cut stones** (`engine/gems.py`): a `Cut` is a solid given by its planes, and `CUTS` has seven of them. `Cut.mesh()` is its mesh, and `Material.cut` makes the renderer follow light through the same planes, from facet to facet, until it finds its way out. `refraction` bends it, `fire` spreads its colours, `thickness` says how deep the base colour is, `glow` lets the stone shine by itself, and `brilliance` above 1 brightens what it shows of its surroundings. At most 72 facets. In a dark place give a scene bright surroundings (`Environment`) where the light should come from: a stone can only show what is around it.
  - **Stained light** (`engine/stain.py`, `Renderer3D.stain`): a picture on a flat pane that the sun shines through. Its colours land on whatever the light reaches, softer the further it has come, and with `beams` in the air as well. Write a new picture whenever the pane changes. The pane must not cast a shadow itself (`casts_shadow=False`).
  - **For a flat board in a 3D scene:** look at it straight on and slide the lens (`Camera.shift`) by as much as the camera sways. The board stays where it is to a fraction of a pixel, its cells stay square, and everything before and behind it moves.

  Tests: `tests/test_blockfall_art.py`, `tests/test_engine_3d.py`.
- **Blockfall, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/blockfall.md](remakes/blockfall.md#phase-2-rebuild)). The classic window keeps its old look, and both share the game logic. Nothing new in the engine, but patterns worth copying:
  - **From one place into the next while the game goes on** (`games/blockfall/effects3d.py`, `Change`): keep the last picture of the old place (`ctx.copy_framebuffer`) and let the new one grow over it from a point, first over what matters and then over the rest. That costs one full-screen triangle, and only one place is ever drawn.
  - **Places made ahead** (`games/blockfall/view3d.py`, `Kit`): `want("this", "next", "first")` says what will be needed, and what has not been used for longest is given up. A place that is being made at that moment is left alone until the next time.
  - **Between the rules' own steps** (`Hand`): a game on a grid can look smooth without changing the rules. Show the piece on its way to the next row, which the rules know to be free, and start a turn from where the piece was seen last.

  Tests: `tests/test_blockfall_3d.py`.
- **Blockfall, phase 3 (Feel)** ([remakes/blockfall.md](remakes/blockfall.md#phase-3-feel)): sound, rumble, weight and halls that are alive, in both windows as far as they can show it. Nothing new in the engine, but patterns worth copying:
  - **A place that can move** (`games/blockfall/halls3d.py`, `Kit.loose`): a thing is given its shapes once and any number of places. The hall draws it where it belongs, unless `Hall.draw` is told otherwise, and what has no place of its own is a visitor that is only drawn while it is there.
  - **Seen through an opening** (`games/blockfall/life3d.py`, `through`): give a visitor's way in the opening's own measures, from one edge to the other, and push it back along the line of sight. It crosses the opening however far away it is, and never comes near anything else.
  - **A wave through a grid** (`games/blockfall/effects3d.py`, `Wave`): a function of a cell and the time since it began. Nothing is stored for the cells, and any number of waves add up.
  - **A picture that is kept has to be a calm one:** if the old place is frozen while the new one grows over it, it must not be frozen in the middle of a flash or a jolt. `Sight.leaving` keeps both for the new place.
  - **A stiff spring** needs small steps of its own, or it is softer at 30 frames a second than at 144.

  Tests: `tests/test_blockfall_feel.py`.
- **Blockfall, phase 4 (Interface)** ([remakes/blockfall.md](remakes/blockfall.md#phase-4-interface)): fingers and the mouse can lead a piece, in both windows. Nothing new in the engine, but patterns worth copying:
  - **Gestures as a part of their own** (`games/blockfall/hands.py`): it is told once a frame where the fingers are, how wide a column is and where the middle is, and answers with steps, turns, a drop or a hold. It knows neither the rules nor the screen, so tests can lead it along any path at any frame rate.
  - **Two directions, kept apart:** what a finger goes to the side while it is on its way down is an accident, and the other way round. Tell them apart by where it has been going in the last 0.09 seconds, not by where it began.
  - **Pay in advance:** the piece moves after 0.6 of a column, and the rest is owed. Whoever limits what is owed must not forget what has been paid, or a slow pull goes further than the finger.
  - **Something new in the hand** (`Hands.fresh`): a pull was meant for the piece before. Ignore it until the finger has stopped or gone elsewhere.
  - **News one after the other** (`hud3d.py`, `News`): what is worth telling waits in a list, and its size and colour come from what it is worth.
  - **A chart from what happened** (`panels3d.sections`, `chart`): one mark for each thing a player did says more than an average, and needs no axis.

  Tests: `tests/test_blockfall_interface.py`. Screenshots of the moments: `python tools/blockfall_shots.py --interface`.
- **Blockfall, phase 5 (Playtest)** ([remakes/blockfall.md](remakes/blockfall.md#phase-5-playtest)):
  - **Measured:** `tools/blockfall_playtest.py` (report in `remakes/blockfall-playtest.md`) lets made-up players play the game itself, with keys, buttons, a finger and a mouse: how far they get, what ends a run, what two minutes are worth, whether the pieces can be told apart, and how long frames take while the next hall is built.
  - **Shorter turns while something is made ahead** (`core/turns.py`, `TURN`): 0.2 ms instead of 0.5. A thread that does many small array operations lets go of Python's lock again and again, but only for an instant, and whoever waits for it begins to wait anew each time. The turn has to be shorter than those operations. That holds for every game that builds something in the background.
  - **How fast was a hand when it let go?** (`games/blockfall/hands.py`): go by what was seen. The picture in which the finger is gone says nothing about how it moved, and counting it as a stop loses flicks, the more of them the slower the computer.
  - **A delay that fits the hand** (`Blockfall._tapped`): where a tap and a hold mean different things, learn from the last taps where the line between them is, within limits that don't slow down anybody who is quick.
  - **Changes in both windows** besides these: a turn counts as a spin only where the piece lies (`_hard_drop`), and a drop isn't taken for 0.15 s after a piece has locked by itself (`LATE`).
  - **A tool that uses SDL ignores a polite request to stop,** because SDL catches it. Set `SDL_NO_SIGNAL_HANDLERS=1`, and let worker processes end when whoever started them is gone.

  Tests: `tests/test_blockfall_playtest.py`. After changing a speed, a delay or a rule in `game.py`, `hands.py` or `logic.py`, run the tool again.

  **Blockfall is the fourteenth game fully remade on the engine.** Its 60 fps target still has to be confirmed on real GPUs.
- **Serpent, phase 1 (Direction)** ([remakes/serpent.md](remakes/serpent.md)): the glasshouse of a botanical garden after the last visitor has gone, with a house and a serpent for every mode, and the real game running in the target scene (`tools/demos/serpent_target.py`). New in the engine:
  - **Shimmer** (`Material.shimmer`, `film`): how much of a surface is thin layers one over the other, and how thick they are. What they throw back changes its colour with the angle. A little goes a long way: 0.5 suits scales whose own colour should still be seen, and the more colourful the light, the less of it a coat bears.
  - **Meshes that move** (`mesh.Moving`): `rewrite(data)` gives one its new shape in every frame. It has room for more points than it needs, grows when it has to, and never shrinks. Give it its normals and tangents ready made: working them out from the triangles costs more than everything else.
  - **For a body that follows a path of cells** (`games/serpent/serpent3d.py`, `spine`): round every corner over a stretch that grows with the distance behind the head, from nothing to one cell. Then the head is exactly where the rules have it, a turn never makes anything jump, and nothing needs to know what comes next. Bends that wind to the side belong to the floor, not to the body: count the steps, or it slides.
  - **For a floor under water:** move what lies on the bottom towards the camera by the depth over the tangent of the camera's pitch (`houses3d.basin`). Then its lines are seen where the rules have them.
  - **Leaves are strips with a picture cut out** (`plants3d.strip`), with light coming through (`translucency`) and the stalk's end of the picture at the root (`sway`). A dozen kinds of plants, each once or twice as a mesh and then instanced, fill a garden with thirty draws.

  Tests: `tests/test_serpent_art.py`, `tests/test_engine_3d.py`.
- **Serpent, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/serpent.md](remakes/serpent.md#phase-2-rebuild)). The classic window keeps its old look, and both share the game logic. Nothing new in the engine, but patterns worth copying:
  - **Something that moves has to stop before what is in its way** (`games/serpent/view3d.py`, `Sight.hold`): the rules only know cells, but a head is longer than half of one. The view lets it wait right before a wall, for as long as the rules would still let it turn, and catch up afterwards.
  - **A point of the screen on a floor seen at a slant** (`games/serpent/art3d.py`, `on_floor`): take the ray through it back to the floor, and compare places on the floor, never points on the screen.
  - **Nothing in front of the floor** (`games/serpent/houses3d.py`, `aside`): follow the line from the camera through every point of a plant down to the floor, and move the plant away by as much as it covers.
  - **Dice for a daily run** (`games/serpent/game.py`, `_next_dice`): give every fruit dice of its own, made from the day's number and the fruit's. Then it doesn't matter what else was rolled meanwhile.
  - **Trophies over a game whose lower edge matters:** a scene's `toast_row` names strips, each (from, to, how far down), and the notices stand side by side in them.

  Tests: `tests/test_serpent_3d.py`.
- **Serpent, phase 3 (Feel)** ([remakes/serpent.md](remakes/serpent.md#phase-3-feel)): a quiet house instead of a song (`sound.py`), a head with jaws, and visitors. Nothing new in the engine, but patterns worth copying:
  - **Who is heard is seen, and the other way round** (`games/serpent/sound.py`, `Place`; `life3d.py`, `Life.heard`): the sound asks the picture where somebody is, and the picture lets them do something. In the classic window the same sounds come from either side.
  - **Keep visitors out of the way by looking from the camera:** what stands in front of the floor and is high covers its last rows. The test takes everybody's place on the screen back to the floor.
  - **A head in two halves** (`serpent3d.py`, `jaws`): cut a closed shape along its mouth and turn both halves about a hinge. Shut, nobody sees it, and it costs no new shape in any frame.
  - **Something that runs along a moving body** (`serpent3d.py`, `sleeve`): take the rows of points that are there already and move them out along their normals, instead of working the body out again.
  - **The shadow of something nobody sees:** a `shadow_only` shape high up has to be moved against the sun by its height, or its shadow falls somewhere else (`Guests.slant`).
  - **Cards that face the camera** are flat shapes that look along z (`fx3d.card_matrices`). `mesh.plane` looks up: turn it first, or it is never seen.

  Tests: `tests/test_serpent_feel.py`.
- **Serpent, phase 4 (Interface)** ([remakes/serpent.md](remakes/serpent.md#phase-4-interface)): words on the picture, and a panel that tells the run. Nothing new in the engine, but patterns worth copying:
  - **Say it where somebody is looking anyway** (`games/serpent/hud3d.py`, `Hud._floor`): a ring round a thing that runs out says "before it closes", whatever it is that runs out. Use it for one meaning only.
  - **Advice that is true** (`games/serpent/story.py`): look at the board as it was when the run ended, and only point at a way that can be taken. The test plays on from hundreds of endings.
  - **Measure where words are** (`tests/test_serpent_interface.py`, `Written`): note every `Canvas.text` of a frame in all window shapes, with the longest numbers there can be, and check that no two boxes meet and none is where the game is played.
  - **Trophies and words in the same place** (`Hud.notices`, `Hud.hushed`): name other places for notices where there are some, and where there are none let the words wait, with their clock.
  - **Small pictures of 3D things** (`tools/serpent_fruit.py`): draw each several times larger on nothing (`Renderer3D.sky = False`) and take whatever has a depth afterwards. `Strokes` can't keep pictures, only shapes: draw those after the replay.
  - **Blender without Blender:** `pip install bpy` in a Python of its own runs `tools/launcher_art.py` too.

  Tests: `tests/test_serpent_interface.py`.
- **Serpent, phase 5 (Playtest)** ([remakes/serpent.md](remakes/serpent.md#phase-5-playtest)):
  - **Measured:** `tools/serpent_playtest.py` (report in `remakes/serpent-playtest.md`) lets made-up players play the game itself, with keys, swipes, taps and a mouse: how far they get, what ends a run, and whether there was a way out.
  - **Wait before something deadly, and nowhere else** (`Serpent.waited`, `GRACE`): in a game of steps, a turn that comes a moment too late is saved, and the rhythm stays as it is. What was waited isn't made up for afterwards, or the next corner comes too soon. Going back after the corner instead takes good players' early key for a late one.
  - **Keys in the order they come** (`Serpent.handle`, `asked`): `input.pressed` says which keys came in this frame, but not which was first. Where two keys in a row mean something else than the other way round, take them from the events.
  - **A click counts at once, a finger after 0.05 s** (`Serpent._rest`, `_let_go`): don't wait for it to be lifted. If it becomes a swipe after all, take back what the tap did, as long as it hasn't been used.
  - **Wait after a pause** (`Serpent.resume`, `resting`): in a game that never stands still, go on only when somebody does something.
  - **One body in several places** (`serpent3d.moved`, `seen`, `runs`): work it out once, move it, and give each place only the part that can be seen there. `mesh.Moving` sends its triangles again only if they are others: hand over the very same array for the same triangles.
  - **Time every single frame,** and leave the drawing out if there is no graphics card: the average had hidden what a long serpent in the water cost.

  Tests: `tests/test_serpent_playtest.py`. After changing a speed, a time or a set of pots, run the tool again.

  **Serpent is the fifteenth game fully remade on the engine.** Its 60 fps target still has to be confirmed on real GPUs.
- **Gem Cascade, phase 1 (Direction)** ([remakes/gem-cascade.md](remakes/gem-cascade.md)): a fountain wall that carries cut stones, with the real game running in the target scene (`tools/demos/gem_cascade_target.py`). New in the engine:
  - **Cut stones** (`engine/cutstone.py`): `cut` makes a body out of flat faces, and `Gems` follows light through it from face to face. The body must be convex. `rays` is what it costs: two for each pixel are hard to tell from three, and three from sixteen.
  - `Renderer3D.draw_solid(thing)`: something solid that draws itself, and again in the mirror. It casts no shadow; give it a `shadow_only` stand-in.
  - **For games where colour matters:** look at every colour in every light. Under a warm lamp, red and orange become one.

  Tests: `tests/test_engine_cutstone.py`.
- **Gem Cascade, phase 2 (Rebuild)**: the game runs on the engine in the engine window ([remakes/gem-cascade.md](remakes/gem-cascade.md#phase-2-rebuild)). The classic window keeps its old look, and both share the game logic.
  - `Gems` can be made on another thread: its program waits for `upload`.
  - **For games you point at:** follow the pointer back through a camera without its sway and shake (`view3d.cell_under`), and test it at the edges of cells in every shape of window.
  - **For boards of many pieces:** work out all their matrices at once with numpy. Placing 64 stones one by one took a third of the processor's part of a frame.
  - **Time frames in a real window too.** Handing a 4K picture over to the screen takes several milliseconds that a run without a window never shows.

  Tests: `tests/test_gem_cascade_3d.py`.
- **Gem Cascade, phase 3 (Feel)** ([remakes/gem-cascade.md](remakes/gem-cascade.md#phase-3-feel)): water and stone instead of a song (`sound.py`), stones that follow the finger, land with weight and are shoved by a bomb, and vibration.
  - `GameScene.instead` names the shared sounds a game replaces. It is set when a run comes up, so that "play again" keeps them.
- **Gem Cascade, phase 4 (Interface)** ([remakes/gem-cascade.md](remakes/gem-cascade.md#phase-4-interface)): the mode before the first swap, gold stones explained when they are made, and a panel that tells the run swap by swap.
  - **In tests**, an app that opens a window of its own and closes it takes the OpenGL context with it: put such tests after those that share a window.
- **Gem Cascade, phase 5 (Playtest), ready for review** ([remakes/gem-cascade.md](remakes/gem-cascade.md#phase-5-playtest)): `tools/gem_cascade_playtest.py`; stones with dice of their own, and swaps that may begin while others still fall.
  - **For every daily challenge:** what only looks nice (sparks, hints) must not throw the same dice as the rules, or one hint changes everything after it.
- **Four Up, phase 1 (Direction)** ([remakes/four-up.md](remakes/four-up.md)): a frame on a potter's bench, with the real game running in the target scene (`tools/demos/four_up_target.py`). New in the engine:
  - **Depth of field** (`engine/frame.py`): `Frame.post["focus"] = Focus(sharp, soft, size, near, far)`. What lies further away than `sharp` metres goes soft. The background is gathered on its own, so that what stands in front never smears into it. Without it the frame is put together as before.
  - **For boards you can see through:** project what stands behind onto the board and test that nothing but plain wall shows in an empty place (`test_nothing_behind_the_holes_looks_like_a_disc`).
  - **For light that should tell something:** test what each thing does to it. Two boards with holes, one behind the other, let the sun in by one row and out by the next.

  Tests: `tests/test_four_up_art.py`.
- **Four Up, phase 2 (Rebuild)** ([remakes/four-up.md](remakes/four-up.md#phase-2-rebuild)): the game itself on the bench (`view3d.py`); the slat empties the frame after a round. Tests: `tests/test_four_up_3d.py`.
- **Four Up, phase 3 (Feel)** ([remakes/four-up.md](remakes/four-up.md#phase-3-feel)): `sound.py`, clay and wood in a quiet room, rumble, and a disc that waits where you point. Learned on the way: measure the quiet moments of a recording before it runs under a game. Birds in a forest had a steady rush beneath them that was heard as a stream.
- **Four Up, phase 4 (Interface)** ([remakes/four-up.md](remakes/four-up.md#phase-4-interface)): the players beside the frame (`hud3d.py`), and a match told as small boards with one true thing to learn from it (`logic.turning`). In the engine, a texture made ahead of time (`textures.Later`) can be drawn on the canvas like any other.
- **Four Up, phase 5 (Playtest), ready for review** ([remakes/four-up.md](remakes/four-up.md#phase-5-playtest)): `tools/four_up_playtest.py`. Learned on the way: limit a CPU by how far it looks, not by how long it thinks, or it plays worse on a slow computer; and try the same winning moves twice, because a CPU without dice gives the same answers.
- **Speed**. `python tools/graphics_bench.py` times a frame of every 3D game (`--size`, `--quality`, `--games`).
  - Every group of `CULL_FROM` copies or more (`Renderer3D.draw_instanced`) is looked through copy by copy: only those the camera, or a shadow cascade, can see are drawn. The picture is the same.
  - Graphics quality (`QUALITIES` in `engine/frame.py`, "3D graphics" in the settings) caps the height of the 3D picture, the samples along edges, and the shadows and reflections; Low has no shading in corners. Text and flat pictures keep the window's full resolution. A scene gets it by drawing into `gfx.frame(4)`. Take sizes in the 3D picture from the frame, not from `gfx.size`.
  - Auto picks Low for graphics built into the processor and High for a card of its own. On a Linux laptop with an NVIDIA card beside the built-in chip, the window opens on the NVIDIA card (`engine/window.py`); `__NV_PRIME_RENDER_OFFLOAD=0` keeps the built-in one.
  - GPU particles wait for each step to be finished before the next one reads it.

  Tests: `tests/test_engine_3d.py`, `tests/test_engine_host.py`, `tests/test_engine_2d.py`.
- **Sound channels**. Two rules in `core/audio.py`, after a crash that came from breaking them:
  - Queued sound is always started with `Audio.start`, never `channel.play`. Playing over a channel that still has a sound queued corrupts memory inside pygame's mixer, and the program crashes a little later, somewhere unrelated.
  - A game that plays its own soundtrack (Pulse Runner) takes its channel from `Audio.track_channel`. Two are kept for this, so it never shares one with the launcher's song.

  Tests: `tests/test_audio.py`.
- **Performance pass over the engine**, each part measured before and after on an RTX 2060:
  - Sounds are prepared on a thread of their own (`Audio._make_all`), and every take of a recording is ready before it is needed. They used to be made between frames, and a long one held the picture for up to a quarter of a second in the first seconds of a game. A game that starts again keeps the sounds it has.
  - `EngineHost.keep_games`: only the last two games opened stay on the graphics card. A game's shared resources have to be called `"<its id>.<thing>"` for this. All sixteen 3D games opened one after another used to end at 3.0 GB and now end at 0.7 GB.
  - A mirror leaves out the copies it cannot see, as the camera and the shadows did already.
  - `Renderer3D.depth_first` lays down the depths of the solid things before their colours, so nothing hidden is painted. It is a switch, because it only pays where much hides behind much: Paddle Duel (about a fifth of its graphics time) and Lantern Maze. Elsewhere it gained nothing.
  - What a material sets is worked out once in a frame, not once in every pass.
  - Tried and left out: sorting solid things from near to far, which gained nothing in any game.

  Tests: `tests/test_engine_3d.py`, `tests/test_engine_host.py`, `tests/test_audio.py`.

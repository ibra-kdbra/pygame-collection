# Spectre Hunter remake

**Phase 1 (Direction) is approved; phase 2 (Rebuild) is ready for review** (see
[Rebuild](#phase-2-rebuild) at the end). This is the fourth remake on the
Arcadium engine, after [Neon Highway](neon-highway.md),
[Hyperdrive](hyperdrive.md) and [Dune Runner](dune-runner.md). See
[ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: Lamplit streets, rendered by the engine](media/spectre-hunter-target.jpg)

The target frame is rendered by the engine from code, on the real map of stage 1.
It runs in a window with `python tools/demos/spectre_hunter_target.py`:

- Left and Right walk the street, and H hides the HUD.
- `--look graveyard`, `manor`, `roofs`, `vaults` or `finale` shows the other five
  stages, each on its own map.
- `--look cast` lines up the hunter's poses and the four spectres at their sizes
  in the game.
- `--look bosses` shows both bosses beside the hunter.

The mood board below collects the six stages and their palettes, the bosses, the
cast, the materials and today's version for comparison
(`tools/demos/spectre_hunter_moodboard.py` builds it).

![Mood board](media/spectre-hunter-moodboard.jpg)

## The pitch

One night, six places. A hunter in a long blue coat runs through a haunted town
with a lantern blaster in both hands, and light is the only thing the dead are
afraid of. Lamps pool on wet cobbles, candles gutter in the manor, torches burn
teal in the vaults, and the moon grows larger until the Pale Regent stands
beneath it.

Today's Spectre Hunter is a run-and-gun platformer drawn in flat layers. The
remake keeps the side view and the stages exactly as they play. The places become
solid: streets with depth, windows with light behind them, floors that mirror the
lamps, and spectres you can see through.

## Pillars

| Pillar | What it means in the game |
|---|---|
| Light is your weapon | Every bolt, beam, lamp and lit lantern is a real light that falls on the street, the walls and whoever stands near. The blaster's glass chamber glows brighter as a shot charges. |
| Every threat reads | Spectres have an edge of light in their own colour, so their shape shows against any wall. A shade's eyes say what comes next: orange, walking; yellow, about to charge; red, charging. |
| Six places, one night | Each stage has its own architecture, materials, light and grade, not a recoloured background. |
| Same hunt, real world | The rules, hit boxes, timing and stages are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Rules:**
  - run, jump, climb and drop through platforms;
  - tap to fire, hold to charge a piercing beam, aim with the mouse or straight
    ahead;
  - five hearts, motes, lantern oil and checkpoint lanterns;
  - crumbling floors, spikes and pits;
  - the four spectres' behaviour and the two boss fights.
- **Modes:** Story (six stages, with bosses after the third and the sixth), Endless,
  and the daily challenge.
- **Progress:** scores, best times, unlocked stages, the five trophies and saves.
- **Controls:** keyboard, mouse, gamepad and touch.

### Map faults mended

Drawing the maps in 3D showed mistakes that had been there since the original
game. They are fixed for both windows:

| Where | Fault | Now |
|---|---|---|
| Hollow manor | One rung missing from the ladder to the upper balcony | A whole ladder |
| Moonlit reckoning | Two ladders whose rungs stood in two or three different columns | Two straight ladders |
| Moonlit reckoning, twice, and one Endless section | Spikes hanging a tile above the floor | Spikes standing on the floor |

A test now checks every stage and every Endless section for both faults.

## Scale and camera

- **Scale:** one tile is one metre: 40 of the classic window's pixels.
- **The hunter:**
  - the hit box is 0.55 x 1.0 m, as today;
  - the figure is 1.75 m to the top of the hat when standing, about the height of
    today's sprite, so the hat and shoulders stand proud of the box;
  - shots leave from 0.85 m along the aim, the same point as today.
- **Camera:**
  - level, 28 m from the play line, which keeps the side view nearly flat while
    streets and rooms still show their depth;
  - it always shows at least the classic 32 x 18 m of stage, so nobody sees less
    on any screen shape;
  - it follows exactly as the classic camera does.
- **Depth:** the play line is z = 0. Ground reaches 1 m in front of it and 2.2 m
  behind; set dressing stands behind the hunter, and buildings begin after that.
- **Post:** filmic tone mapping, a soft bloom on lamps and shots, a vignette and a
  grade for each stage.

## The six stages

| Stage | Place | Light | Ground |
|---|---|---|---|
| Lamplit streets | Timbered houses with lit windows and slate roofs, a church tower behind | Violet night, a full moon, amber street lamps | Wet cobbles that mirror the lamps, on a stone embankment with barred cellar arches |
| Whispering graves | Tombs, iron railings, a mausoleum, bare trees, a ruined abbey and pines | Green moonlight and mist | Grass over earth, cut away to show roots and coffins |
| Hollow manor | Damask walls, gilt portraits, marble columns, red curtains, chandeliers | Candles, with moonlight falling through tall windows | A polished floor and a long red carpet; wine casks below |
| Clockwork roofs | Chimneys and rooftops around a great clock whose hands turn as you play | Deep blue moonlight, the clock face glowing | Slate, over attics with round windows |
| The deep vaults | Arches on heavy pillars, shelves of skulls, tombs and crystals | Teal torches | Wet flagstones; skulls in niches below |
| Moonlit reckoning | Marble ruins, broken rose windows and floating stones | A huge silver moon | Pale marble that shines |

- **The ground is the map.** The terrain is built from each stage's tiles: one
  front face for each solid tile, and nothing where there is no tile.
- **What you cannot enter stays quiet.** Solid stone fades to black away from the
  open air, so the way through is always the brightest part of the picture.
- **Pits** show their walls falling away into the dark.
- **Crumbling floors** are loose slabs with ragged undersides, clearly different
  from solid ground.
- **Moonlight** casts real shadows from everything solid; spectres cast none.

## The hunter

- **Model:** made in code from lofted parts:
  - a wide-brimmed hat with an amber band, and a long pleated blue coat with a
    short cape;
  - an amber scarf with two loose ends that stream with speed;
  - boots and gloves in brown leather;
  - the lantern blaster in brass and walnut, with a glass chamber that glows.
- **Poses:** idle, run, jump, the top of a jump, fall, climb, hurt and down.
  - The legs and arms are placed by a small joint solver, so feet stay on the
    ground and both hands stay on the blaster at any aim.
  - The blaster always points exactly where the shot will go.
- **The belt lamp** shows how much oil is left.

## The spectres

| Spectre | Look | What to read |
|---|---|---|
| Wisp | A blue flame with a face, licking backwards as it drifts | Its glow, visible from far away |
| Shade | A violet hooded robe, open at the front on darkness, with bone hands | Eye colour and stance: arms up before a charge, then flat along the ground |
| Poltergeist | A lilac bedsheet ghost | It raises an arm with a book, a bottle or a candlestick before it throws |
| Bat | A magenta body with ribbed wings | Pink wings against the sky |
| The Mourning Duchess | Mulberry silk, a ruff, a porcelain mask, and candles burning on a horned headdress | Arms thrown wide as a spell gathers |
| The Pale Regent | A blue robe under a white mantle, a long beard, a crown of ice and a crescent sceptre | The same, in cold blue |

- **You can see through them.** Robes and sheets fade out towards the hem, and an
  edge of light closes their outline.
- **Sizes:** each figure reaches every side of its hit box, so a shot that looks
  like a hit is one.

## Interface

The target frame shows a first HUD in the launcher's style:

- **top left:** five hearts and the lantern charge;
- **top centre:** the score, over a line with the stage's checkpoint lanterns,
  which light up as you reach them;
- **top right:** motes and time;
- **bottom, in a boss fight:** the boss's name and health, marked where the fight
  changes.

It is a sketch for the Interface phase, which designs the HUD, the stage menu, the
start and end panels and the launcher cover.

## Assets

Everything is made in code:

- the hunter, the spectres, the bosses and everything they throw;
- six backdrops, fourteen kinds of set dressing, lamps, lanterns, gates and what
  shows in the cut ground;
- twelve seamless surfaces (stone, cobbles, planks, slate, plaster, grass, flags,
  marble, damask, earth, bark and cloth), and the moon, mist and light shafts.

No asset needs a licence.

## Engine work

- **Done for this phase:**
  - an edge glow for materials (`Material.rim`), which also makes a see-through
    body solid towards its outline;
  - see-through bodies drawn as one surface (`Material.single_layer`), so their own
    folds and far side never show through;
  - light that only adds (`alpha_mode="add"`), for halos, shafts and beams;
  - materials that cast no shadow (`Material.casts_shadow`);
  - shade baked into a mesh (`MeshData.shaded`), for walls that fade into the dark;
  - fog that starts at a distance (`Fog.start`), so the play line stays clear;
  - `mesh.ring` and `mesh.tube`, moved out of Dune Runner's art for every game to
    use.
  - The three finished games render exactly as before: their target scenes were
    compared pixel by pixel.
- **Needed in Rebuild:**
  - the game's camera, actors and effects driving the scene;
  - the boss arena's seal, which has no model yet;
  - Endless, whose map grows as you run: terrain built a piece at a time without a
    pause;
  - the stages loaded ahead of time, so entering one never stalls.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for
the first three remakes. The heaviest view in the six maps takes 63 draws and 12
point lights (the manor), with two shadow cascades and one mirrored floor. The
engine's limit is 64 lights. No real GPU has run it yet.

## What the Rebuild phase must deliver

- **Playable:** Story and Endless end to end on the engine, with daily challenges,
  trophies and saves.
- **Matches the target:** the six stages look like their mood-board frames.
- **Fair hits:** shots, spikes, orbs and touches connect when they visibly do, and
  not otherwise.
- **Same balance:** the rules and numbers are unchanged. The tests that play every
  game still pass, and new tests pin positions and sizes.
- **No stalls:** stages load ahead, and Endless grows without a hitch.
- **Fast enough:** 60 fps in the local tests.

## Phase 2: Rebuild

![The stage select, the six stages, both bosses and an Endless run, played in the engine window](media/spectre-hunter-rebuild.jpg)

The game now runs on the engine in the engine window, from the stage select to the
last frame of a run:

- the six stages from the Direction phase, on their real maps;
- the hunter, the four spectres and both bosses, posed by what they are doing;
- every shot, beam, orb and lantern as a light that falls on what is near it;
- Endless, on ground that is built as you run;
- a first version of the HUD, the stage select and the touch buttons.

The classic window (`arcadium --classic`) keeps the flat layers. Both windows run
the same game logic, so stages, scores, best times, trophies, saves and daily
challenges are shared.

### How the game becomes a 3D scene

The game works in the pixels of its tile map, 40 to a tile.
`arcadium/games/spectre_hunter/view3d.py` reads them as metres, one tile to the
metre, with everything the rules test on the play line z = 0.

| Game value | In the 3D world |
|---|---|
| The camera's corner | The same 32 x 18 m of the stage, to a hundredth of a pixel. Wider and taller screens see more, never less |
| The hunter's pose, aim, charge and oil | The figure in that pose, the blaster on the aim line, its glass and the belt lamp as bright as they are full |
| A spectre's hit box | The figure, centred on it and filling it to within 3 px at every moment of its animation |
| A bolt or a beam | Drawn just in front of the blaster's barrel, exactly over its place on the play line |
| An orb | A ball of the size that hurts |
| A crumbling floor | Loose slabs that shake and sink before they go, then fade back in just before they hold you again |

One figure changed from the Direction pictures. The bat is an eighth bigger, turned a
little more towards you, and has feet: with its wings folded it was up to 6 px smaller
than the box that hurts, so it could hit you without touching you.

### What warns you

- **A shade about to charge** raises its arms under a mark, and dashes run along the
  ground as far as the charge will reach, stopping at a wall or a ledge.
- **A poltergeist** holds up what it will throw, in a glow of its own.
- **The Pale Regent's pillars** show first as threads from above with a footprint that
  fills. The pillar is then as wide as it hurts for as long as it hurts, and thins
  away after.
- **A boss about to dash** lights the floor it will cross, with arrows pointing the way.
- **A sealed arena** hangs a curtain of light in the boss's colour on every tile that
  blocks the way.

### Loading

- **Stages are made ahead of time**, on a background thread:
  - the open stages while the stage select is up, the one under the cursor first;
  - the next stage behind the results.
- **They go to the graphics card a little at a time**, about 4 ms a frame, so the menu
  stays smooth.
- **If you are quicker**, the stage's name shows on the dark for a moment, and nothing
  moves until the stage is there.
- **On the development machine**, all six stages were ready 4 seconds after the select
  opened, and starting one straight away took 2 seconds. The textures now paint in
  about half the time they did.
- **Endless** builds its ground twelve metres at a time, well past the edge of the
  screen, and lets go of what is behind. A piece takes about 4 ms (9 at worst), one a
  frame at most.

### What changed in the game logic

No rule or number changed. In `game.py`, these depend on the window:

- **Pointer:** aiming, the stage cards and the on-screen buttons read the engine
  window's own coordinates.
- **Waiting:** nothing moves while a stage is still being made.

One thing changed in both windows:

- **The poltergeist's throw:** it now chooses what to throw when it picks it up, not
  when it lets go. Before, it always held up a bottle, whatever it then threw.

New tests:

- **`tests/test_spectre_hunter_3d.py`:**
  - the classic frame mapped onto the play line, and aiming back through it, on four
    screen shapes;
  - everyone drawn over their hit box through their whole animation, orbs at the size that hurts, and pillars as
    wide as they hurt for as long as they hurt;
  - loose slabs and the arena's seal on the tiles they belong to;
  - the ground of a long Endless run, built a piece at a time from a sliding map,
    matching the same course built in one go;
  - a stage select and buttons that work with the mouse and touch;
  - nothing moving until the stage is ready;
  - the same seed and keys playing the same game in both windows, and the same daily
    challenge.
- **`tests/test_engine_3d.py`:** the new engine features below.

### Engine work

- **`engine/ahead.py`:** things made ahead of time on a background thread, and taken
  when they are needed.
- **Late uploads:** a `Mesh`, and a texture made with `textures.Later`, goes to the
  graphics card when it is first drawn, so both can be made on another thread.
- **Fading solid things:** a tint's alpha dissolves an opaque body, and its shadow with
  it. The hunter's blink after a hit, the slabs and the bosses' vanishing use it.
- **`Renderer3D.shadow_near`:** shadows can start at a distance, so a side view doesn't
  spend a shadow map on the empty space in front of it.
- **Less work a frame:** uniforms, textures and culling are only sent when they change.
  This helps every engine game.
- **Faster shapes and noise** in `mesh.py` and `procedural.py`, with the same results.

### Performance

- **CPU work:** the busiest moment tried, the Duchess with seven more spectres and
  sixteen shots, takes 10 to 12 ms of Python a frame on the development machine, HUD
  included. It was 14 to 16 ms before this phase's changes to the engine. A walk down
  the street takes a little less.
- **Draws:** up to about 180 things in view, drawn again into the shadow map and the
  mirrored floor.
- **Not yet measured on real hardware.** The development machine has no GPU, so the
  60 fps target still has to be checked on a real one; LOCAL_TESTING.md has the steps.
  Python takes more of each frame here than in the first three remakes, so the
  Playtest phase will look at it again.

### Left for later phases

- **Feel:**
  - 3D sparks, dust, smoke and splinters (the classic bursts for now, drawn over the
    picture);
  - spectres that burst or fade as they die;
  - sound for each place, the blaster and the spectres;
  - camera kicks and gamepad rumble.
- **Interface:** the full HUD with motion, the stage menu with pictures of the places,
  start and end panels, results and the launcher's cover.
- **Playtest:**
  - bots measuring how each stage plays;
  - Endless, which reaches full difficulty in about a minute, and kills that score
    nothing;
  - the ladders of the built maps, whose every rung counts as a ladder's top.

# Spectre Hunter remake

**Phase 1 (Direction) is ready for review.** This is the fourth remake on the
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

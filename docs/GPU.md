# GPU effects

Arcadium draws everything in software with pygame. With GPU effects on, the
finished frame is shown through OpenGL shaders instead of
`pygame.display.flip()`:

- **Bloom**: bright colour glows. Saturated colour glows more than white or
  grey, so neon shapes shine while interface text stays crisp.
- **Colour grading**: exposure, contrast, saturation and tint per game.
- **Shockwaves**: ripples through the picture at big moments, such as a ship
  exploding, a smart bomb or a boss falling.
- **Chromatic split**: screen shake briefly separates the colour channels.
- **CRT**: a curved screen with scanlines and an RGB mask. With GPU effects
  on, it replaces the plain "Retro scanlines" overlay.
- **Vignette**: drawn by the GPU, so the shared backgrounds skip their own.
- **GPU 3D**: the 3D games draw their scenes on the GPU with 4x
  multisampling (see below).

Effects ease between scenes, so moving from the launcher into a game blends
from one look to the next.

## Turning it on

| Where | How |
|---|---|
| Settings | Display → **GPU effects**. On desktop it switches at once; in the browser the page reloads. |
| Browser address | `?gpu=1` forces it on, `?gpu=0` forces it off, for that visit. |
| Desktop | `pip install -e ".[gpu]"` (adds zengl). `ARCADIUM_GPU=1` or `0` overrides the setting. |

It is off by default. If OpenGL cannot start, the app stays in software and
says why.

"Reduced motion" turns off shockwaves and the chromatic split.

`?stats=1` (or `ARCADIUM_STATS=1`) prints the frame rate and the GPU costs
every few seconds. `?game=<id>&mode=<name>` opens a game directly.

## For game authors

A game picks its look with `post_fx` in its `GameInfo`, over its category's
defaults (`CATEGORY_FX` in `arcadium/gfx/gpu.py`):

```python
post_fx={"bloom": 0.9, "spread": 1.3, "threshold": 0.5},
```

| Setting | Meaning | Default |
|---|---|---|
| `bloom` | glow strength | 0.6 |
| `threshold` | brightness where glow starts (0-1) | 0.6 |
| `white` | how much white or grey glows, compared with saturated colour | 0.2 |
| `spread` | how far the glow reaches (0.6 tight to 1.5 wide) | 1.1 |
| `vignette` | darker corners | 0.25 |
| `crt` | curve, scanlines and mask (0-1) | 0 |
| `exposure`, `contrast`, `saturation` | colour grading | 1.0 |
| `tint` | colour multiplier, `(r, g, b)` | `(1, 1, 1)` |
| `aberration` | constant chromatic split in pixels at the edge | 0 |

Scenes with bright skies or white cards need a high `threshold` (about 0.9)
and a low `white`, or the whole picture glows. Jungle Leap, Dune Runner and
Patience do this.

For big moments, call `self.shockwave(x, y, strength)` with screen
coordinates. It does nothing when GPU effects are off or motion is reduced.
Screen shake needs no extra code: the app turns it into a chromatic jolt.

## GPU 3D

With GPU effects on, the 3D games (Tumble Block, Hyperdrive, Marble Garden and
Skyline Stack) draw their scenes on the GPU, with 4x multisampling. Their code
is unchanged. `three.Renderer` records what a game queues and hands it to the
presenter at `flush`.

When a renderer flushes onto the frame:

- What is already on the frame (the sky) becomes the **under** layer.
- The frame is cleared to alpha 1/255, and everything drawn afterwards (the
  HUD and the renderer's sprite callbacks) becomes the **over** layer. pygame
  blends into it as premultiplied colour. Additive light (glows) keeps
  alpha 1/255, so one premultiplied "over" composites both.
- Meshes are drawn between the two, instanced per mesh.

The shading matches the software renderer:

- the same hemisphere ambient and directional light;
- linear fog;
- back-face culling;
- the same projection, including the shake offset.

The painter's rules that games rely on are kept:

- **Layers:** the depth buffer is cleared before each layer, so a higher layer
  always draws over a lower one.
- **Bias:** `depth_bias` becomes a small depth offset, so coplanar decals win
  over the face they sit on.
- **Shadows:** blob shadows are drawn after layer 0.
- **Lines:** they become screen-space quads, so widths over one pixel work in
  WebGL.
- **Outlines:** they are drawn as GL lines.

There are a few differences. Sprites (`add_sprite`) are drawn over the 3D
scene in depth order rather than interleaved with faces. Within a layer, the
depth buffer decides overlap per pixel rather than per face.

Only one renderer per frame goes to the GPU; a second flush in the same frame,
and any flush onto another surface (launcher thumbnails), replays the record
through the software path. The app's `snapshot()` (used for pause blurs and
fades) reads the composed frame.

Mesh buffers are cached per `Mesh` object and freed when unused for a few
seconds, so build meshes once rather than every frame.

## How it works

`arcadium/gfx/gpu.py` holds `GLPresenter`. Each frame it:

1. uploads the 1280x720 frame as raw bytes (the shader swaps the channel order);
2. builds the bloom with a dual-filter blur:
   - a bright pass at half size;
   - three downsamples to 1/16;
   - three upsamples that blend the wider glow back in;
3. composites the frame, the bloom, the shockwaves, the chromatic split, the
   grading, the CRT and the vignette;
4. scales the result into the window with letterboxing.

On desktop the window can be resized and made fullscreen. Mouse positions are
mapped back onto the 1280x720 frame.

It uses [zengl](https://github.com/szabolcsdombi/zengl): desktop OpenGL 3.3
and WebGL2 in the browser. pygbag serves zengl 2.7 for its browser Python,
so the same shaders run on both. Only the GLSL header differs.

In the browser, pygbag gives a page either a 2D canvas or a WebGL one and
cannot switch after start-up, which is why turning it on reloads the page.

## Measurements

These numbers come from a 4-core cloud container with **no graphics card**.
OpenGL and WebGL were emulated on the CPU (Mesa llvmpipe, Chromium
SwiftShader), so GPU numbers here are pessimistic.

| | Result |
|---|---|
| Cost inside Python per frame | upload 0.5-0.7 ms, shaders 0.2 ms |
| Browser launcher, software | 40 fps (Python busy 23.5 ms per frame) |
| Browser launcher, GPU | 21 fps; same with the bloom passes off |
| Desktop window, Neon Highway with bloom | 51-58 fps with OpenGL emulated on the CPU |
| GPU 3D, Python side per frame (desktop) | about the same as software (2.2-2.4 ms) |
| GPU 3D in the browser (Hyperdrive) | 15 fps with WebGL emulated on the CPU (57 fps in software) |

With emulated WebGL the multisampled 3D scene and the effect passes are the
cost; Python itself is as busy as in software. When the browser reports a
software renderer (SwiftShader, llvmpipe), the app says GPU effects may be slow.

In the browser, Python waits about 20 ms per frame for the emulated WebGL. On
real hardware that wait should mostly vanish, but this still needs confirming
on real devices with `?gpu=1&stats=1`.

The software path is mostly limited by drawing the interface and game
content: shadows, panels and backgrounds take most of each frame.

## Tests

- `tests/test_gpu.py` renders through a headless OpenGL context. It checks:
  - colours and orientation, that bloom favours colour over white, the CRT
    curve, shockwaves, the chromatic split, preset easing and letterboxing;
  - for GPU 3D: the sky and HUD layering, layers drawing on top, agreement
    with the software projection, and the fallback for a second flush.

  It skips where no headless OpenGL is available.
- `tests/test_gpu_wiring.py` checks the presets, game hooks, mouse mapping,
  setting and the software replay of recorded 3D, without OpenGL.

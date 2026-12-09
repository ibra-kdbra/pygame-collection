# GPU effects (experimental)

Arcadium draws everything in software with pygame. This page records a
feasibility test of an optional GPU stage: games keep drawing exactly as they
do now, and the finished frame is shown through OpenGL shaders instead of
`pygame.display.flip()`.

It is off by default. Nothing changes for players unless they ask for it.

## Trying it

| Where | How |
|---|---|
| Browser | Add `?gpu=1` to the page address. Add `&stats=1` to print frame rates to the browser console. |
| Desktop | `pip install -e ".[gpu]"`, then run with `ARCADIUM_GPU=1` (and `ARCADIUM_STATS=1` for frame rates). |

`?game=<id>` (and `&mode=<name>`) opens a game directly, for example
`?game=neon_highway&mode=Arcade&gpu=1`.

If OpenGL cannot start, the app prints the error and falls back to the
software path.

## How it works

`arcadium/gfx/gpu.py` holds `GLPresenter`. Each frame it:

1. uploads the 1280x720 frame surface to a texture, as raw bytes with no
   conversion (the shader swaps the channel order);
2. runs a bright pass at a quarter of the size, then a horizontal and a
   vertical blur;
3. composites the frame, the bloom, a vignette and an optional CRT curve and
   scanlines into the final image.

It uses [zengl](https://github.com/szabolcsdombi/zengl), which runs on desktop
OpenGL 3.3 and on WebGL2 in the browser. pygbag serves zengl 2.7 for its
browser Python, the same major version as on desktop, so the same shaders
run in both. Only the GLSL header differs (`330 core` against `300 es`).

In the browser, pygbag gives a page either a 2D canvas or a WebGL one, and it
cannot switch after start-up. That is why the choice is made in the URL,
before the window opens.

## Measurements

Measured on a 4-core cloud container with **no graphics card**: OpenGL and
WebGL are emulated on the CPU (Mesa llvmpipe, Chromium SwiftShader). The GPU
numbers below are therefore pessimistic; on real hardware the shader passes
cost a fraction of a millisecond.

**Cost inside Python, per frame**

| | Desktop | Browser |
|---|---|---|
| Upload the frame | 0.5-2 ms | 0.7 ms |
| Issue the shader passes | (GPU) | 0.2 ms |
| Flip | (GPU) | 0.02 ms |

**Frame rate in the browser (headless Chromium, launcher)**

| Mode | fps | Python busy per frame |
|---|---:|---:|
| Software (today) | 40 | 23.5 ms |
| GPU, bloom on | 21 | 28.5 ms |
| GPU, frame only (no bloom passes) | 22 | — |

Bloom on and off give the same frame rate, so the shaders are not the limit
here. In GPU mode Python is idle for about 20 ms of each frame, waiting for the
browser's emulated WebGL, which also competes with it for the CPU. On a
machine with a real GPU that wait should mostly disappear. This still has to
be confirmed on real devices.

**Desktop window (virtual display, OpenGL emulated on the CPU)**

Neon Highway ran at 51-58 fps with bloom, with OpenGL itself emulated.

**The bigger finding.** Even in software mode, the launcher spends about
23 ms per frame in Python in the browser. Its glows, shadows, blurs and
vignettes are drawn on the CPU. Moving those effects into shaders is where a
GPU stage would make the browser build faster, not only nicer.

## Next steps

1. Confirm frame rates on real devices (desktop and phone browsers) with
   `?gpu=1&stats=1` against `?stats=1`.
2. Tune bloom per game. White interface text glows too much at the current
   threshold, and the glow radius is small (one blur at quarter size; a mip
   chain would spread it further).
3. Move CPU effects that are drawn every frame (vignettes, glows, backdrop
   blurs) into the GPU stage when it is on.
4. Port `arcadium/gfx/three.py` to the GPU for the 3D games.

`tests/test_gpu.py` checks colours, orientation, bloom and the CRT curve with
a headless OpenGL context, and skips where none is available.

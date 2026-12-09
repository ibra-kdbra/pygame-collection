# Arcadium in the browser

The same Python code runs in the browser through
[pygbag](https://pypi.org/project/pygbag/), which ships CPython and
pygame-ce compiled to WebAssembly. No game is rewritten for the web.

## Build and run locally

```bash
pip install pygame-ce pygbag
python tools/build_web.py --serve      # http://localhost:8000
python tools/build_web.py              # build only -> web/arcadium/build/web/
```

`tools/build_web.py` copies only `main.py` and the `arcadium/` package into
`web/arcadium/`, adds the dependency header pygbag reads (numpy, used to
synthesise all sound), renders the favicon and runs pygbag. The output folder is
static: `index.html`, `arcadium.apk`, `favicon.png` and `preview.png`.
After pygbag finishes, the script restyles its loading page in Arcadium's
colours and adds link-preview tags (`preview.png` is the card image); `--serve`
skips that step and shows pygbag's default page. Host it anywhere that
serves static files over HTTP(S).

## Publishing on GitHub Pages

`.github/workflows/pages.yml` builds and checks the bundle on every push and pull
request, and deploys it on every push to `main`.
Enable it once in the repository settings: **Settings → Pages → Build and
deployment → Source: GitHub Actions**. The game is then served at
`https://<owner>.github.io/<repository>/`.

## How the code adapts

| Concern | Desktop | Browser |
|---|---|---|
| Main loop | `asyncio` loop, vsync where available | same loop; `await asyncio.sleep(0)` yields to the page every frame |
| Saves | JSON file in the user data folder (`ARCADIUM_SAVE_DIR` overrides) | JSON string in `localStorage` |
| Fullscreen | F11 / Alt+Enter / settings toggle | the browser's own fullscreen; the toggle is hidden |
| Quit | Esc on the launcher asks to quit | no quit (closing the tab is enough) |
| Audio | starts immediately | starts after the first click or key press (browser autoplay rules) |
| Sound | synthesised with numpy; music renders a bar ahead while it plays | same, numpy is fetched by pygbag; if it is missing the game runs silent |

`arcadium.config.IS_WEB` is the single switch for these differences.

## Page options

The page address takes a few options:

| Option | Effect |
|---|---|
| `?game=blockfall` | opens that game directly (`&mode=Marathon` picks a mode) |
| `?gpu=1` / `?gpu=0` | GPU effects on or off for this visit (otherwise the setting decides), see [GPU.md](GPU.md) |
| `?stats=1` | prints the frame rate to the browser console every few seconds |

## Performance

WebAssembly Python runs roughly two to three times slower than desktop
CPython, so every game targets under 5 ms per frame on desktop. The launcher
and all games share cached surfaces, so first frames after launching a game
may be slower while caches warm up.

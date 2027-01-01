"""The application: window, main loop, scene stack, transitions and global keys.

The loop is ``async`` so the exact same code runs natively and in the browser
(WebAssembly via pygbag), where every frame must yield back to the page.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import traceback

from .config import FPS, HEIGHT, IS_WEB, MAX_DT, SIZE, TITLE, WIDTH

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from .core.audio import Audio  # noqa: E402
from .core.input import Input  # noqa: E402
from .core.scene import Scene  # noqa: E402
from .core.storage import Settings, Storage  # noqa: E402
from .core.tween import clamp, in_out_cubic  # noqa: E402
from .gfx import draw, theme  # noqa: E402
from .gfx.text import draw_vtext  # noqa: E402


class App:
    def __init__(self, headless: bool = False, audio: bool = True, storage: Storage | None = None,
                 strict: bool | None = None, engine: bool | None = None, window_size: tuple | None = None):
        self.headless = headless
        self._engine_choice = engine
        self._window_size = window_size          # engine window size (default: fits the screen; 1280x720 headless)
        self.strict = headless if strict is None else strict
        if headless:
            os.environ["SDL_VIDEODRIVER"] = "dummy"
            os.environ["SDL_AUDIODRIVER"] = "dummy"
        pygame.init()
        self.storage = storage or Storage()
        from .games.base import discover

        for info in discover():
            for old, new in info.old_modes.items():
                self.storage.rename_mode(info.id, old, new)
        self.settings = Settings(self.storage)
        self.gpu = None                  # GLPresenter when GPU effects are on (experimental)
        self.engine = None               # EngineHost when the new engine draws the window
        self._gpu_stats = [time.perf_counter(), 0]
        self._busy = 0.0                 # seconds spent in frame() since the last stats line
        self.screen = self._open_window()
        self.input = Input()
        self._map_input()
        self.audio = Audio(self.settings, enabled=audio and not headless)
        self.clock = pygame.time.Clock()
        self.stack: list[Scene] = []
        self.running = True
        self.time = 0.0
        self.frame_count = 0
        self.fps = float(FPS)
        self._fade_from: pygame.Surface | None = None
        self._fade_t = 1.0
        self._fade_dur = 0.35
        self._dt = 1 / FPS
        self._game_started_at = 0.0
        self.current_game = None
        from .hub.overlays import Toast

        self.toasts = Toast()
        if self.gpu is not None and getattr(self, "_gpu_slow", False):
            self.toasts.show("GPU effects are running without a graphics card and may be slow", theme.AMBER,
                             "info", 5.0)
        from .core.progress import Progress

        self.progress = Progress(self)
        self.audio.warm("hover", "click", "back", "tick", "toggle", "open")
        self._scanlines = None

    # ------------------------------------------------------------------ window
    def _query(self) -> str:
        """The page's query string in the browser ("" elsewhere or when unreadable)."""
        if not IS_WEB:
            return ""
        try:
            import platform as web  # pygbag exposes the browser window here

            return str(web.window.location.search)
        except Exception:  # noqa: BLE001 - no usable URL
            return ""

    def _flag(self, name: str) -> bool:
        """A developer switch: ``?name=1`` in the page URL, or ARCADIUM_<NAME>=1 on desktop."""
        if self.headless:
            return False
        if IS_WEB:
            return f"{name}=1" in self._query()
        return os.environ.get(f"ARCADIUM_{name.upper()}") == "1"

    def _gpu_wanted(self) -> bool:
        """GPU effects: the setting, unless ``?gpu=0/1`` (browser) or ARCADIUM_GPU=0/1 (desktop) says otherwise."""
        if self.headless:
            return False
        forced = None
        if IS_WEB:
            q = self._query()
            forced = True if "gpu=1" in q else (False if "gpu=0" in q else None)
        elif os.environ.get("ARCADIUM_GPU") in ("0", "1"):
            forced = os.environ["ARCADIUM_GPU"] == "1"
        return bool(self.settings["gpu"]) if forced is None else forced

    def _open_gpu(self) -> bool:
        """Open the OpenGL window. False (and a software window is still needed) when it fails."""
        try:
            from .gfx.gpu import GLPresenter

            gpu = GLPresenter(SIZE, flags=0 if IS_WEB else pygame.RESIZABLE)
        except Exception:  # noqa: BLE001 - no OpenGL, no zengl, driver trouble: stay in software
            traceback.print_exc()
            return False
        self.gpu = gpu
        if self._flag("nofx"):              # measuring: frame only, no bloom passes
            gpu.bloom_passes = False
            gpu.set(bloom=0.0, vignette=0.0)
        print(f"GPU effects on: {gpu.info.get('renderer')} / {gpu.info.get('version')}")
        renderer = str(gpu.info.get("renderer", "")).lower()
        self._gpu_slow = any(k in renderer for k in ("swiftshader", "llvmpipe", "softpipe", "software"))
        return True

    def _engine_wanted(self) -> bool:
        """The new engine window: the desktop default. ``engine=False``, ``--classic`` or ARCADIUM_ENGINE=0 opt out."""
        if IS_WEB:
            return False
        if self._engine_choice is not None:
            return bool(self._engine_choice)
        if self.headless:
            return False
        return os.environ.get("ARCADIUM_ENGINE", "1") != "0"

    def _open_engine(self) -> bool:
        """Open the engine window. False when OpenGL 4.3 or moderngl is missing (the classic window is used)."""
        try:
            from .engine.host import EngineHost

            if not self.headless:
                try:
                    pygame.display.set_icon(_make_icon())
                except pygame.error:
                    pass
            self.engine = EngineHost(SIZE, headless=self.headless, title=TITLE, size=self._window_size)
        except Exception:  # noqa: BLE001 - no OpenGL 4.3, no moderngl, driver trouble: classic window
            if self.strict and self._engine_choice:
                raise
            traceback.print_exc()
            self.engine = None
            return False
        self.engine.set_quality(self.settings["graphics"])
        print(f"Engine on: {self.engine.info.get('GL_RENDERER')} / {self.engine.info.get('GL_VERSION')}")
        return True

    def _open_window(self) -> pygame.Surface:
        pygame.display.set_caption(TITLE)
        self._stats_on = self._flag("stats")
        self._fx_key = None
        if self.engine is not None or (self._engine_wanted() and self._open_engine()):
            self._map_input()
            return self.engine.surface
        if self._gpu_wanted() and self._open_gpu():
            self._map_input()
            return self.gpu.surface
        self.gpu = None
        if IS_WEB or self.headless:
            screen = pygame.display.set_mode(SIZE)
        else:
            flags = pygame.SCALED | pygame.RESIZABLE
            try:
                screen = pygame.display.set_mode(SIZE, flags, vsync=1)
            except pygame.error:
                screen = pygame.display.set_mode(SIZE, flags)
            try:
                pygame.display.set_icon(_make_icon())
            except pygame.error:
                pass
        self._map_input()
        return screen

    def _map_input(self) -> None:
        """An OpenGL window is not scaled by SDL, so mouse positions are mapped onto the frame here.

        Also tells the shared backgrounds whether the GPU draws the vignette.
        """
        from .gfx import fx, three

        fx.GPU["vignette"] = self.gpu is not None or self.engine is not None
        three.GPU = self.gpu
        inp = getattr(self, "input", None)
        if inp is not None:
            if self.engine is not None:
                inp.map_pos = self._engine_pos
            else:
                inp.map_pos = self.gpu.to_frame if self.gpu is not None else None

    def _engine_pos(self, pos):
        """Window position in the top scene's units: UI pixels for engine scenes, the 1280x720 frame otherwise."""
        top = self.top
        if top is not None and getattr(top, "native", False):
            return self.engine.to_ui(pos)
        return self.engine.to_frame(pos)

    def set_gpu(self, on: bool) -> bool:
        """Switch GPU effects. Desktop switches at once; the browser reloads the page (it cannot switch)."""
        on = bool(on)
        self.settings["gpu"] = on
        if self.engine is not None:
            return True                  # the engine always draws on the GPU
        if IS_WEB:
            self.storage.flush()
            _reload_without("gpu")
            return True
        if self.headless or (self.gpu is not None) == on:
            return True
        fullscreen = self.settings["fullscreen"]
        if on:
            if not self._open_gpu():
                self.settings["gpu"] = False
                self.screen = self._open_window()
                self.toasts.show("GPU effects need OpenGL and zengl (pip install zengl)", theme.RED, "info")
                return False
            self.screen = self.gpu.surface
            self._map_input()
        else:
            self.gpu = None
            self.screen = self._open_window()
        self._scanlines = None
        self._fx_key = None
        if fullscreen:
            self.settings["fullscreen"] = False
            self.set_fullscreen(True)
        return True

    def _update_gpu(self, dt: float) -> None:
        """Ease the effects towards the current scene's preset and feed in shakes."""
        gpu = self.gpu
        game = self.current_game if self.current_game in self.stack else None
        crt = bool(self.settings["crt"])
        key = (game.info.id if game else "hub", crt)
        if key != self._fx_key:
            from .gfx.gpu import preset_for

            preset = preset_for(game.info if game else None)
            if crt:
                preset["crt"] = max(preset.get("crt", 0.0), 0.8)
            gpu.apply(preset, instant=self._fx_key is None)
            self._fx_key = key
        calm = self.settings["reduced_motion"]
        if game is not None and not calm:
            trauma = game.shake.trauma
            if trauma > 0.05:
                gpu.jolt(trauma * trauma * 5.0)
        if calm:
            gpu.waves.clear()
            gpu.kick = 0.0
        gpu.update(dt)

    def set_quality(self, name: str) -> None:
        """How much the 3D pictures may cost: "auto", "low", "medium" or "high"."""
        self.settings["graphics"] = name
        if self.engine is not None:
            self.engine.set_quality(name)

    def set_fullscreen(self, on: bool) -> None:
        if IS_WEB or self.headless:
            return
        if bool(on) != bool(self.settings["fullscreen"]) or on != _is_fullscreen():
            try:
                pygame.display.toggle_fullscreen()
            except pygame.error:
                return
        self.settings["fullscreen"] = bool(on)

    # ------------------------------------------------------------------ scenes
    @property
    def top(self) -> Scene | None:
        return self.stack[-1] if self.stack else None

    def snapshot(self) -> pygame.Surface:
        """A copy of the last frame as players saw it before effects (with GPU 3D composed in)."""
        if self.engine is not None:
            return self.engine.snapshot()
        scene = self.gpu.read_scene() if self.gpu is not None else None
        return scene if scene is not None else self.screen.copy()

    def _begin_fade(self, duration: float = 0.35) -> None:
        if self.engine is not None and self.stack:
            self.engine.begin_fade(0.18 if self.settings["reduced_motion"] else duration)
            return
        if self.headless or not self.stack:
            return
        self._fade_from = self.snapshot()
        self._fade_t = 0.0
        self._fade_dur = 0.18 if self.settings["reduced_motion"] else duration

    def push(self, scene: Scene, fade: bool | None = None) -> Scene:
        if fade is None:
            fade = not scene.overlay
        if fade:
            self._begin_fade()
        self.stack.append(scene)
        scene.enter()
        return scene

    def pop(self, scene: Scene | None = None, fade: bool | None = None) -> None:
        if not self.stack:
            return
        target = scene or self.stack[-1]
        if target not in self.stack:
            return
        if fade is None:
            fade = not target.overlay
        if fade:
            self._begin_fade()
        idx = self.stack.index(target)
        removed = self.stack[idx:]
        self.stack = self.stack[:idx]
        for s in reversed(removed):
            s.exit()
        if self.top:
            self.top.resume()
        if not self.stack:
            self.running = False

    def replace(self, scene: Scene) -> Scene:
        self._begin_fade()
        if self.stack:
            old = self.stack.pop()
            old.exit()
        self.stack.append(scene)
        scene.enter()
        return scene

    # ------------------------------------------------------------------ games
    def launch(self, info, mode: str | None = None, replace: bool = False, daily=None) -> None:
        """Start ``info`` in ``mode``. ``daily`` (a DailyChallenge) seeds the run so it matches every player's."""
        import random

        from .hub.routes import help_screen

        running = self.current_game
        self._end_game_session()
        # drop every scene above the game (results / pause overlays) before swapping
        while self.stack and self.stack[-1].overlay:
            self.stack.pop().exit()
        if not replace:
            self.input.seat_pads()
        cls = info.load_scene()
        random.seed(daily.seed if daily is not None else None)
        self.progress.game_launched()
        self.starting_daily = daily              # a scene may ask for it while it is being made
        scene = cls(self, info, mode)
        self.starting_daily = None
        scene.daily = daily
        if replace and self.stack and running is not None and self.stack[-1] is running:
            self.replace(scene)                 # a restart: the finished run leaves the stack
        else:
            self.push(scene)
        self.current_game = scene
        self._game_started_at = self.time
        if self.engine is not None:
            self.engine.keep_games(info.id, {s.info.id for s in self.stack if hasattr(s, "info")})
        entry = self.storage.game(info.id)
        if not entry.get("seen_help") and not self.headless:
            entry["seen_help"] = True
            self.storage.mark_dirty()
            self.push(help_screen(self, info, blur=False, start_prompt=True))

    def _end_game_session(self) -> None:
        if self.current_game is not None:
            self.storage.record_play(self.current_game.info.id, self.time - self._game_started_at)
            self.current_game = None
            self.progress.session_ended()

    def back_to_hub(self) -> None:
        self._end_game_session()
        self._begin_fade()
        while len(self.stack) > 1:
            self.stack.pop().exit()
        if self.top:
            self.top.resume()
        self.storage.flush()

    # ------------------------------------------------------------------ loop
    def handle_event(self, e: pygame.event.Event) -> None:
        if e.type == pygame.QUIT:
            self.running = False
            return
        if e.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWMINIMIZED):
            self.auto_pause()
        if e.type == getattr(pygame, "CONTROLLERDEVICEREMOVED", -1) and self.input.in_use(e.instance_id):
            self.auto_pause()                       # (its battery is empty, or somebody has tripped over the cable)
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_F11 or (e.key == pygame.K_RETURN and e.mod & pygame.KMOD_ALT):
                self.set_fullscreen(not self.settings["fullscreen"])
                return
            if e.key == pygame.K_F3:
                self.settings["show_fps"] = not self.settings["show_fps"]
            if e.key == pygame.K_F12:
                self.screenshot()
        self.input.process(e)
        if self.top:
            self.top.handle(e)

    def auto_pause(self) -> None:
        from .hub.routes import pause_screen

        top = self.top
        if top is not None and top.pausable and not getattr(top, "over", False):
            self.push(pause_screen(self, top))

    def frame(self, dt: float) -> None:
        self.time += dt
        self._dt = dt
        self.frame_count += 1
        self.input.begin_frame()
        for e in pygame.event.get():
            self.handle_event(e)
        top = self.top
        if top is None:
            self.running = False
            return
        if top.pausable and not getattr(top, "over", False) and self.input.pressed("pause"):
            # A scene may claim Esc first (e.g. to leave a play-test back to its editor).
            handled = top.on_pause_request()
            self.input.consume()
            if not handled:
                self.auto_pause()
            top = self.top
        self._update_music()
        self.audio.update(dt)
        try:
            top.update(dt)
        except Exception:
            self._recover(top)
        self.toasts.update(dt)
        self.storage.update(dt)
        self.input.end_frame(dt)
        self.draw()

    def _update_music(self) -> None:
        self.audio.behind_panel = bool(self.stack) and self.stack[-1].overlay
        for s in reversed(self.stack):
            if not s.overlay:
                self.audio.play_music(s.music)
                return

    def _recover(self, scene: Scene) -> None:
        """A crashing game must not take the whole collection down."""
        if self.strict:
            raise
        traceback.print_exc()
        if scene is self.current_game or (self.current_game and self.current_game in self.stack):
            self.back_to_hub()
            self.toasts.show("That game hit an error and was closed", theme.RED, "info")
        else:
            self.pop(scene)

    def draw(self) -> None:
        surf = self.screen
        # draw from the first scene that hides everything beneath it
        start = len(self.stack) - 1
        while start > 0 and self.stack[start].overlay and not self.stack[start].covers_below:
            start -= 1
        if self.engine is not None:
            self._draw_engine(self.stack[start:])
            return
        for scene in self.stack[start:]:
            try:
                scene.draw(surf)
            except Exception:
                self._recover(scene)
                return
        if self._fade_from is not None:
            self._fade_t += self._dt
            k = clamp(self._fade_t / self._fade_dur)
            if k >= 1:
                self._fade_from = None
            else:
                self._fade_from.set_alpha(int(255 * (1 - in_out_cubic(k))))
                surf.blit(self._fade_from, (0, 0))
        if self.settings["crt"] and self.gpu is None:
            surf.blit(self._scanline_surface(), (0, 0))
        from .hub.routes import role

        self.toasts.draw(surf, corner=role(self.top) == "results")
        if self.settings["show_fps"]:
            draw_vtext(surf, f"{self.fps:4.0f} FPS", (12, HEIGHT - 12), 12, theme.LIME, anchor="bottomleft",
                       shadow=True)
        if self.gpu is not None:
            self._update_gpu(self._dt)
            self.gpu.present(surf)
        elif not self.headless:
            pygame.display.flip()
        if self._stats_on:
            self._report_stats()

    def _draw_engine(self, scenes) -> None:
        """Engine window: scenes bottom to top, classic extras on the classic layer, then present."""
        host = self.engine
        game = self.current_game if self.current_game in self.stack else None
        key = game.info.id if game else "hub"
        if key != self._fx_key:
            from .engine.host import legacy_post
            from .gfx.gpu import preset_for

            host.post = legacy_post(preset_for(game.info if game else None))
            self._fx_key = key
        from .hub.routes import role
        from .shell.intro import draw_fps, draw_toasts

        host.crt = bool(self.settings["crt"])

        def on_top(gfx):
            row = getattr(self.top, "toast_row", None)
            # trophy notices go to the corner on the results screen, and over games that ask for it
            draw_toasts(gfx, self.toasts, corner=role(self.top) == "results" or getattr(self.top, "toast_corner", False), low=getattr(self.top, "toast_low", 40.0),
                        **({"row": row} if row else {}))
            if self.settings["show_fps"]:
                draw_fps(gfx, self.fps)

        try:
            host.compose(scenes, on_top=on_top)
        except Exception:
            top = scenes[-1] if scenes else None
            if top is None:
                raise
            self._recover(top)
            return
        host.update(self._dt)
        host.present()
        if self._stats_on:
            self._report_stats()

    def _report_stats(self) -> None:
        """Print the frame rate (and GPU costs) every few seconds, for measuring builds."""
        st = self._gpu_stats
        st[1] += 1
        span = time.perf_counter() - st[0]
        if span < 4.0:
            return
        n = st[1]
        scene = type(self.top).__name__ if self.top else "-"
        line = f"[stats] {scene} fps {n / span:5.1f} | busy {self._busy / n * 1000:5.1f} ms"
        self._busy = 0.0
        timed = self.gpu or self.engine
        if timed is not None:
            tm = timed.timings
            line += (f" | upload {tm['upload'] / n * 1000:5.2f} ms | gpu {tm['gpu'] / n * 1000:5.2f} ms"
                     f" | flip {tm['flip'] / n * 1000:5.2f} ms")
            for k in tm:
                tm[k] = 0.0
        print(line)
        if IS_WEB:
            try:
                import platform as web

                web.window.console.log(line)
            except Exception:  # noqa: BLE001, S110 - the terminal copy is enough
                pass
        st[0], st[1] = time.perf_counter(), 0

    def _scanline_surface(self) -> pygame.Surface:
        if self._scanlines is None:
            s = pygame.Surface(SIZE, pygame.SRCALPHA)
            for y in range(0, HEIGHT, 3):
                pygame.draw.line(s, (0, 0, 0, 46), (0, y), (WIDTH, y))
            s.blit(draw.vignette(SIZE, 120), (0, 0))
            self._scanlines = s
        return self._scanlines

    def screenshot(self) -> None:
        if IS_WEB:
            return
        try:
            folder = self.storage.path.parent / "screenshots"
            folder.mkdir(parents=True, exist_ok=True)
            name = folder / time.strftime("arcadium-%Y%m%d-%H%M%S.png")
            if self.engine is not None:
                img = self.engine.read()
                shot = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
            else:
                shot = self.gpu.read() if self.gpu is not None else self.screen
            pygame.image.save(shot, str(name))
            self.toasts.show("Screenshot saved", theme.GREEN, "check")
        except (OSError, pygame.error):
            self.toasts.show("Could not save screenshot", theme.RED, "info")

    async def run(self) -> None:
        last = time.perf_counter()
        while self.running:
            self.clock.tick(FPS)
            now = time.perf_counter()               # (the clock's own answer is in whole milliseconds: 16 or 17, never 16.7)
            raw, last = now - last, now
            dt = min(raw, MAX_DT)
            if raw > 0:
                self.fps += (1.0 / raw - self.fps) * 0.05
            t0 = time.perf_counter()
            self.frame(dt)
            self._busy += time.perf_counter() - t0
            await asyncio.sleep(0)
        self._end_game_session()
        self.storage.flush()
        self.release_scenes()
        if not IS_WEB:
            pygame.quit()

    def release_scenes(self) -> None:
        """Before leaving: a scene with threads of its own (``release``) stops them, or Python would wait for all they have left to do."""
        for scene in self.stack:
            if hasattr(scene, "release"):
                scene.release()

    def step(self, frames: int = 1, dt: float = 1 / 60) -> None:
        """Advance the app synchronously (tests, tools)."""
        for _ in range(frames):
            if not self.running:
                return
            self.frame(dt)


def _is_fullscreen() -> bool:
    try:
        return bool(pygame.display.get_surface().get_flags() & pygame.FULLSCREEN)
    except (pygame.error, AttributeError):
        return False


def _make_icon() -> pygame.Surface:
    from .hub.home import logo_mark

    return logo_mark(128)


def _reload_without(name: str) -> None:
    """Reload the page, dropping ``name`` from its query so saved settings decide again."""
    try:
        from urllib.parse import parse_qs, urlencode

        import platform as web  # pygbag exposes the browser window here

        search = str(web.window.location.search)
        query = parse_qs(search.lstrip("?"))
        if name in query:
            query.pop(name)
            new = urlencode(query, doseq=True)
            web.window.location.search = ("?" + new) if new else ""
        else:
            web.window.location.reload()
    except Exception:  # noqa: BLE001 - the setting still applies on the next visit
        traceback.print_exc()


def _web_args() -> list[str]:
    """Options from the page URL, e.g. ``?game=orbit_dash&mode=Hard`` opens that game directly."""
    try:
        from urllib.parse import parse_qs

        import platform as web  # pygbag exposes the browser window here

        query = parse_qs(str(web.window.location.search).lstrip("?"))
    except Exception:  # noqa: BLE001 - no usable URL: start normally
        return []
    out = []
    for key in ("game", "mode"):
        value = query.get(key, [""])[0]
        if value and len(value) <= 40 and all(c.isalnum() or c in " _-" for c in value):
            out += [f"--{key}", value]
    return out


def build(argv: list[str] | None = None) -> App:
    """Create the app and its first scene from command line options."""
    import argparse

    parser = argparse.ArgumentParser(prog="arcadium", description="Arcadium game collection")
    parser.add_argument("--game", help="launch a game directly by id")
    parser.add_argument("--mode", help="game mode to launch with --game")
    parser.add_argument("--no-audio", action="store_true", help="disable sound")
    parser.add_argument("--skip-intro", action="store_true", help="skip the animated intro")
    parser.add_argument("--list", action="store_true", help="print the game ids and exit")
    parser.add_argument("--classic", action="store_true", help="use the classic 1280x720 window instead of the engine")
    args = parser.parse_args(argv if argv is not None else (_web_args() if IS_WEB else sys.argv[1:]))

    from .games.base import by_id, discover

    if args.list:
        for g in discover():
            print(f"{g.id:20} {g.category:8} {g.title}")
        raise SystemExit(0)

    app = App(audio=not args.no_audio, engine=False if args.classic else None)
    from .hub.home import HomeScene
    from .hub.settings import apply_display
    from .hub.routes import intro_screen

    apply_display(app)
    if app.engine is not None:
        from .shell.home import ShellHome

        home = ShellHome(app)
    else:
        home = HomeScene(app)
    app.push(home, fade=False)
    if args.game:
        info = by_id(args.game)
        if info is None:
            print(f"Unknown game '{args.game}'. Use --list to see ids.")
        else:
            mode = args.mode if args.mode in info.modes else (info.modes[info.default_mode] if info.modes else None)
            home.select(info.id)
            app.launch(info, mode)
    elif not args.skip_intro:
        app.push(intro_screen(app), fade=False)
    return app


async def main_async(argv: list[str] | None = None) -> None:
    app = build(argv)
    await app.run()

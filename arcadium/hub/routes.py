"""Which version of each shared screen to open: the engine's, or the classic one.

In the engine window every menu, dialog and results screen is an engine scene;
in the classic window (``--classic``, the browser build, or no OpenGL 4.3) the
classic pygame screens are used. Code that opens a screen goes through these
functions and never needs to know which window it is in. Both versions carry
the same ``role`` (``"pause"``, ``"results"``, ...) for code that checks what is
on top.
"""

from __future__ import annotations


def _engine(app) -> bool:
    return getattr(app, "engine", None) is not None


def pause_screen(app, game):
    if _engine(app):
        from ..shell.screens import PauseSheet

        return PauseSheet(app, game)
    from .overlays import PauseOverlay

    return PauseOverlay(app, game)


def results_screen(app, game, **results):
    if _engine(app):
        from ..shell.screens import ResultsSheet

        return ResultsSheet(app, game, **results)
    from .overlays import ResultsOverlay

    return ResultsOverlay(app, game, **results)


def help_screen(app, info, blur: bool = True, start_prompt: bool = False):
    if _engine(app):
        from ..shell.screens import HelpSheet

        return HelpSheet(app, info, blur=blur, start_prompt=start_prompt)
    from .overlays import HelpOverlay

    return HelpOverlay(app, info, blur=blur, start_prompt=start_prompt)


def confirm_screen(app, title, message, on_yes, yes_label="Confirm", danger=True):
    if _engine(app):
        from ..shell.screens import ConfirmSheet

        return ConfirmSheet(app, title, message, on_yes, yes_label, danger)
    from .overlays import ConfirmOverlay

    return ConfirmOverlay(app, title, message, on_yes, yes_label, danger)


def settings_screen(app):
    if _engine(app):
        from ..shell.menus import SettingsSheet

        return SettingsSheet(app)
    from .settings import SettingsOverlay

    return SettingsOverlay(app)


def daily_screen(app):
    if _engine(app):
        from ..shell.menus import DailySheet

        return DailySheet(app)
    from .daily import DailyOverlay

    return DailyOverlay(app)


def profile_screen(app, tab: int = 0):
    """``tab`` 0 is the trophies, 1 is how the time was spent."""
    if _engine(app):
        from ..shell.record import profile

        return profile(app, tab)
    from .profile import ProfileOverlay

    return ProfileOverlay(app, tab)


def intro_screen(app):
    if _engine(app):
        from ..shell.intro import IntroScene

        return IntroScene(app)
    from .splash import SplashScene

    return SplashScene(app)


def role(scene) -> str:
    """What a scene is (``"help"``, ``"pause"``, ...), whichever version it is."""
    return getattr(scene, "role", "") if scene is not None else ""

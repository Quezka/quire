"""The start-up splash: the suite's (kit `splash.Splash`) in Quire's colour. Shown by `app.main()` before the
database opens; `qt_app.run()` advances it and calls `finish()` once the window is up."""
from __future__ import annotations

from quezka_ui.splash import Splash

from .i18n import _
from .icons import APP_ICON


class SplashScreen(Splash):
    def __init__(self, version: str):
        super().__init__("Quire", _("Notes, planner and timetable."), version, APP_ICON, "#4F46E5")

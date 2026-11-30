from __future__ import annotations

import sys

from datetime import date

from quezka_ui.pages import PageStack
from PySide6.QtCore import QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox,
    QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from .. import DEVELOPER, HOMEPAGE, __version__
from ..application.services import Services
from .fit import clamp_window
from . import theme
from .bridge import ChangeRelay
from .dialogs import CoursesDialog, EventDialog, JobsDialog, ShiftDialog, TaskDialog
from .icons import APP_ICON
from .views.coursework import CourseworkView
from .views.notes import NotesView
from .views.school import SchoolView
from .views.today import TodayView
from .views.week import WeekView
from .settings import SettingsDialog
from .reminders import Reminders
from .sync_ui import SyncRunner
from .updates_ui import UpdateChecker
from .views.focus import FocusView
from .views.sleep import SleepView
from ..application.bus import Topic
from .views.medicine import MedicineView
from .views.ideas import IdeasView
from .views.health import HealthView
from .views.water import WaterView
from .views.work import WorkView
from .i18n import N_, _
from quezka_ui.fit import fit_sidebar


class Sidebar(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)

        brand_icon = QLabel()
        brand_icon.setPixmap(QIcon(str(APP_ICON)).pixmap(28, 28))
        brand = QHBoxLayout()
        brand.setContentsMargins(12, 4, 12, 0)
        brand.setSpacing(10)
        brand.addWidget(brand_icon)
        brand.addWidget(QLabel(_("Quire"), objectName="brand"))
        brand.addStretch()

        self.nav = QVBoxLayout()
        self.nav.setSpacing(2)
        self.footer = QVBoxLayout()
        self.footer.setSpacing(2)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 20, 12, 14)
        layout.setSpacing(6)
        layout.addLayout(brand)
        layout.addSpacing(18)
        layout.addLayout(self.nav)
        layout.addStretch()
        layout.addLayout(self.footer)

        fit_sidebar(self, 181)

    def nav_button(self, icon_name: str, text: str, checkable: bool = True) -> QToolButton:
        button = QToolButton(objectName="nav", text=f"  {text}", checkable=checkable)
        button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        button.setIconSize(QSize(16, 16))
        button.setCursor(Qt.PointingHandCursor)
        theme.set_icon(button, icon_name, "muted", "accent" if checkable else None)
        return button

    def add_page(self, icon_name: str, text: str, shortcut: str) -> QToolButton:
        button = self.nav_button(icon_name, text)
        button.setToolTip(f"{text}  ({shortcut})" if shortcut else text)
        self.group.addButton(button, len(self.group.buttons()))
        self.nav.addWidget(button)
        return button


class MainWindow(QMainWindow):
    PAGES = [("today", N_("Today")), ("week", N_("Week")), ("coursework", N_("Coursework")),
             ("notes", N_("Notes")), ("school", N_("School")), ("briefcase", N_("Work")),
             ("timer", N_("Focus")), ("pill", N_("Health")), ("star", N_("Ideas")),
             ("meal", N_("Meals")), ("key", N_("Passwords"))]

    def __init__(self, services: Services, tray=None):
        super().__init__()
        self.services = services
        self.tray = tray  # None when the desktop has no tray: closing then quits
        self._quitting = False
        if tray is not None:
            tray.show_requested.connect(self.bring_back)
            tray.idea_requested.connect(self.new_idea)
            tray.water_requested.connect(self.drink_glass)
            tray.quit_requested.connect(self.quit_app)
        self.setWindowTitle(_("Quire"))
        clamp_window(self, 1240, 800, 980, 620)

        relay = ChangeRelay(services.bus, self)
        self.today = TodayView(services, relay)
        self.week = WeekView(services, relay)
        self.coursework = CourseworkView(services, relay)
        self.notes = NotesView(services, relay)
        self.school = SchoolView(services, relay)
        self.work = WorkView(services, relay)
        self.focus = FocusView(services, relay)
        self.sleep = SleepView(services, relay)
        self.water = WaterView(services, relay)
        self.medicine = MedicineView(services, relay)
        self.ideas = IdeasView(services, relay)
        from .views.meals import MealsView
        from .views.passwords import PasswordsView
        self.meals = MealsView(services, relay)
        self.passwords = PasswordsView(services, relay)

        self.health = HealthView(self.sleep, self.water, self.medicine)
        self.sidebar = Sidebar()
        self.stack = PageStack()  # split screen: page scrolls, window stays narrow
        for i, (page, (icon_name, label)) in enumerate(zip(
                [self.today, self.week, self.coursework, self.notes, self.school, self.work,
                 self.focus, self.health, self.ideas, self.meals, self.passwords],
                self.PAGES)):
            self.stack.addWidget(page)
            self.sidebar.add_page(icon_name, _(label), f"Ctrl+{i + 1}" if i < 9 else "")
        self.sidebar.group.idClicked.connect(self.show_page)
        self.school.newsChanged.connect(self._school_news)
        self.focus.statusChanged.connect(self._focus_status)
        self.today.now_card.focusRequested.connect(lambda: self.show_page(self.PAGES.index(("timer", "Focus"))))
        self.today.openIdeas.connect(lambda: self.show_page(self.stack.indexOf(self.ideas)))
        self.reminders = Reminders(services.reminders, self)
        # morning / evening digest: checked every minute, each shown once a day
        self._digest_timer = QTimer(self, interval=60_000, timeout=self._digest)
        self._digest_timer.start()
        self._calendar_timer = QTimer(self, singleShot=True, interval=3000, timeout=self._publish_calendar)
        relay.changed.connect(self._agenda_changed)
        self._calendar_timer.start()  # at start: the days have moved on since last time
        # Payday: each job's pay goes into Money by itself, at start and every hour after.
        self.sync = SyncRunner(services, relay, self)
        self.updater = UpdateChecker(services, self)  # not `update`: that's QWidget's

        more = self.sidebar.nav_button("more", _("More"), checkable=False)
        more.setPopupMode(QToolButton.InstantPopup)
        more.setMenu(self._more_menu())
        self.sidebar.footer.addWidget(more)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.sidebar)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.today.openClassNote.connect(self.open_class_note)
        self.week.openClassNote.connect(self.open_class_note)
        self.school.openClassNote.connect(self.open_class_note)
        self.school.newTopicNote.connect(self.new_topic_note)
        self._shortcuts()

        settings = QSettings()
        geometry = settings.value("window/geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        self.show_page(int(settings.value("window/tab", 0)))

    # ---- navigation -------------------------------------------------------

    def _digest(self):
        try:
            d = self.services.digest.due_now()
        except Exception:  # never let the digest stop the app
            return
        if d is None:
            return
        from . import digest
        from .notify import notify
        notify(digest.title(d), "\n".join(digest.lines(d)))

    def new_idea(self):
        """Ctrl+I or the tray: straight to the Ideas box, ready to type."""
        self.bring_back()
        self.show_page(self.stack.indexOf(self.ideas))
        self.ideas.focus_entry()

    def drink_glass(self):
        """Tray, desktop shortcut or `quire --water`: log a glass without opening the window."""
        from .notify import notify
        seen = self.services.water.drink_glass()
        text = (_("{drunk} of {goal} ml today").format(drunk=seen.drunk, goal=seen.goal) if seen.goal
                else _("{drunk} ml today").format(drunk=seen.drunk))
        notify(_("Glass of water logged"), text)

    def show_view(self, view):
        """Show a page, also one inside Health (sleep / water / medicine)."""
        for part, page in self.health.pages.items():
            if page is view:
                self.health.show_part(part)
                view = self.health
        self.show_page(self.stack.indexOf(view))

    def show_page(self, index: int):
        if self.stack.currentWidget() is self.notes and index != 3:
            self.notes.flush()
        self.stack.setCurrentIndex(index)
        self.sidebar.group.button(index).setChecked(True)
        if self.stack.currentWidget() is self.school:
            self._school_news(0)

    def _focus_status(self, remaining: str):
        """Show the running focus timer on its sidebar entry and in the title bar."""
        button = self.sidebar.group.button(self.stack.indexOf(self.focus))
        gap = button.text()[:len(button.text()) - len(button.text().lstrip(" "))]  # rail beside-icon gap
        button.setText(gap + _("Focus") + (f"\n{remaining}" if remaining else ""))  # rail: time under the name
        self.setWindowTitle(_("{remaining} · Quire").format(remaining=remaining) if remaining else _("Quire"))

    def _school_news(self, count: int):
        button = self.sidebar.group.button(self.stack.indexOf(self.school))
        seen = self.stack.currentWidget() is self.school
        badge = "\n" + _("{count} new").format(count=count) if count and not seen else ""
        button.setText(_("School") + badge)

    def _shortcut(self, keys, slot):
        action = QAction(self)
        action.setShortcut(QKeySequence(keys))
        action.setShortcutContext(Qt.ApplicationShortcut)
        action.triggered.connect(slot)
        self.addAction(action)

    def _shortcuts(self):
        for i in range(min(9, len(self.PAGES))):
            self._shortcut(f"Ctrl+{i + 1}", lambda _checked=False, i=i: self.show_page(i))
        self._shortcut("Ctrl+N", self.new_note)
        self._shortcut("Ctrl+I", self.new_idea)
        self._shortcut("Ctrl+Q", self.quit_app)
        self._shortcut("Ctrl+T", self.new_task)
        self._shortcut("Ctrl+Shift+E", self.new_event)
        self._shortcut("Ctrl+Shift+C", self.open_courses)
        self._shortcut("Ctrl+Shift+W", self.new_shift)
        self._shortcut("Ctrl+,", self.open_settings)
        self._shortcut("Ctrl+D", self._go_today)
        self._shortcut("Ctrl+R", lambda: self.school.sync())
        self._shortcut(QKeySequence.Find, self._search_notes)
        self._shortcut(QKeySequence.Quit, self.close)

    def _more_menu(self) -> QMenu:
        menu = QMenu(self)
        entries = [
            (_("New task"), "Ctrl+T", self.new_task),
            (_("New event"), "Ctrl+Shift+E", self.new_event),
            (_("New note"), "Ctrl+N", self.new_note),
            (_("New work shift"), "Ctrl+Shift+W", self.new_shift),
            None,
            (_("Courses && timetable"), "Ctrl+Shift+C", self.open_courses),
            (_("Jobs"), None, lambda: JobsDialog(self.services, self).exec()),
            (_("Sync school register"), "Ctrl+R", lambda: self.school.sync()),
            None,
            (_("Settings…"), "Ctrl+,", self.open_settings),
            (_("Check for updates…"), None, lambda: self.updater.check_now()),
            (_("Keyboard shortcuts"), None, self.show_shortcuts),
            (_("About Quire"), None, self.about),
            None,
            (_("Quit Quire"), "Ctrl+Q", self.quit_app),
        ]
        for entry in entries:
            if entry is None:
                menu.addSeparator()
                continue
            text, keys, slot = entry
            action = menu.addAction(text, slot)
            if keys:
                action.setShortcut(QKeySequence(keys))
                action.setShortcutVisibleInContextMenu(True)
                action.setShortcutContext(Qt.WidgetShortcut)  # the window-level ones fire
        return menu

    # ---- actions ----------------------------------------------------------

    def new_note(self):
        self.show_page(3)
        self.notes.new_note()

    def new_task(self):
        TaskDialog(self.services, due=self.today.day, parent=self).exec()

    def new_event(self):
        EventDialog(self.services, day=self.today.day, parent=self).exec()

    def open_settings(self):
        SettingsDialog(self.services, self.backup, self, self.sync, self.updater).exec()

    def new_shift(self):
        ShiftDialog(self.services, day=self.today.day, parent=self).exec()

    def open_courses(self):
        CoursesDialog(self.services, self).exec()

    def new_topic_note(self, course_id: int, topic: str):
        self.show_page(3)
        self.notes.new_topic_note(course_id, topic)

    def open_class_note(self, course_id, day):
        self.show_page(3)
        self.notes.open_class_note(course_id, day)

    def _go_today(self):
        self.show_page(0)
        self.today.set_day(self.services.planner.today())

    def _search_notes(self):
        self.show_page(3)
        self.notes.search.setFocus()
        self.notes.search.selectAll()

    def _flush(self):
        self.notes.flush()

    def backup(self):
        self._flush()
        path, _filter = QFileDialog.getSaveFileName(
            self, _("Back up data"), f"quire-backup-{date.today().isoformat()}.db",
            _("Quire database") + " (*.db)")
        if path:
            self.services.storage.backup_to(path)
            QMessageBox.information(self, _("Backed up"), _("Saved a copy of your data to\n{path}").format(path=path))

    def open_data_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.services.storage.location.parent)))

    def show_shortcuts(self):
        pages = " / ".join(_(label) for _icon, label in self.PAGES)
        rows = [("Ctrl+1 … 7", pages), ("Ctrl+,", _("Settings")),
                ("Ctrl+Shift+W", _("New work shift")), ("Ctrl+D", _("Jump to today")),
                ("Ctrl+R", _("Sync school register")), ("Ctrl+N", _("New note")),
                ("Ctrl+T", _("New task")), ("Ctrl+Shift+E", _("New event")),
                ("Ctrl+Shift+C", _("Courses & timetable")), ("Ctrl+F", _("Search notes")),
                ("Ctrl+= / Ctrl+- / Ctrl+0", _("Zoom in / out / fit the day"))]
        table = "".join(f"<tr><td style='padding:3px 18px 3px 0'><b>{k}</b></td><td>{v}</td></tr>"
                        for k, v in rows)
        QMessageBox.information(self, _("Keyboard shortcuts"), f"<table>{table}</table>")

    def about(self):
        QMessageBox.about(
            self, _("About Quire"),
            f"<h3>Quire {__version__}</h3>"
            f"<p>{_('Notes, day planner and school timetable.')}</p>"
            f"<p>{_('By {developer}').format(developer=DEVELOPER)} · "
            f"<a href='{HOMEPAGE}'>{HOMEPAGE}</a></p>"
            f"<p>{_('Free software under the GNU General Public License, version 3 or later.')}"
            f" <a href='{HOMEPAGE}/blob/main/LICENSE'>{_('Licence')}</a></p>"
            f"<p>{_('Your data lives in:')}<br><code>{self.services.storage.location}</code></p>")

    def closeEvent(self, event):
        self._flush()
        self.passwords.lock()  # window away (tray or quit): vault locked
        settings = QSettings()
        settings.setValue("window/geometry", self.saveGeometry())
        settings.setValue("window/tab", self.stack.currentIndex())
        if (self.tray is not None and not self._quitting
                and self.services.startup.background_on_close()):
            # Keep running in the tray: reminders and syncing carry on.
            event.ignore()
            self.hide()
            if not settings.value("tray/told", False, type=bool):
                settings.setValue("tray/told", True)
                self.tray.tell(_("Quire is still running"), _(
                    "Reminders and sync keep working. Click the tray icon to open Quire, or "
                    "quit it from there or with Ctrl+Q."))
            return
        super().closeEvent(event)
        if self.tray is not None:
            QApplication.quit()

    def _agenda_changed(self, topic):
        if topic in (Topic.COURSES, Topic.EVENTS, Topic.TASKS, Topic.WORK):
            self._calendar_timer.start()  # a burst of changes (a sync) writes the file once

    def _publish_calendar(self):
        try:
            self.services.calendar.publish()
        except OSError as e:
            print("calendar file:", e, file=sys.stderr)

    def bring_back(self):
        """Show the window again (tray click, or Quire launched a second time)."""
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def quit_app(self):
        self._quitting = True
        self.close()
        QApplication.quit()

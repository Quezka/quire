"""Running in the background: the tray icon, and making sure only one Quire runs at a time
(launching it again brings the running one back instead of opening the database twice)."""
from __future__ import annotations

import getpass
import hashlib

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .. import APP_ID
from .i18n import _
from .icons import APP_ICON


def instance_name(database: str) -> str:
    """One name per user and database, so a `--demo` copy can run next to the real one."""
    digest = hashlib.sha1(database.encode()).hexdigest()[:10]
    return f"{APP_ID}-{getpass.getuser()}-{digest}"


class SingleInstance(QObject):
    """The first Quire listens; later ones ask it to show its window, then exit."""

    activated = Signal()
    water_requested = Signal()  # `quire --water` while this one runs

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self.name = name
        self.server: QLocalServer | None = None

    def already_running(self, command: bytes = b"show") -> bool:
        """True if another Quire answered (and was asked to show itself, or to run `command`)."""
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        if socket.waitForConnected(300):
            socket.write(command + b"\n")
            socket.waitForBytesWritten(300)
            socket.disconnectFromServer()
            return True
        return False

    def wait_until_gone(self, seconds: float = 8.0) -> bool:
        """After a restart: the copy that started this one is still closing, so give it time to go
        (without asking it to show itself). False if it is still there, then it isn't quitting."""
        import time
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            socket = QLocalSocket()
            socket.connectToServer(self.name)
            if not socket.waitForConnected(200):
                return True
            socket.disconnectFromServer()
            time.sleep(0.1)
        return False

    def listen(self) -> None:
        QLocalServer.removeServer(self.name)  # left behind by a crash
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._connection)
        self.server.listen(self.name)

    def _connection(self):
        while self.server.hasPendingConnections():
            connection = self.server.nextPendingConnection()
            connection.readyRead.connect(lambda c=connection: self._command(bytes(c.readAll())))
            connection.disconnected.connect(connection.deleteLater)


    def _command(self, data: bytes) -> None:
        if data.strip() == b"water":
            self.water_requested.emit()
        else:
            self.activated.emit()


class Tray(QObject):
    """The tray icon: click it to bring Quire back; its menu can quit."""

    show_requested = Signal()
    quit_requested = Signal()
    idea_requested = Signal()
    water_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.icon = QSystemTrayIcon(QIcon(str(APP_ICON)), self)
        self.icon.setToolTip(_("Quire"))
        menu = QMenu()
        open_action = QAction(_("Open Quire"), menu)
        open_action.triggered.connect(self.show_requested)
        idea_action = QAction(_("New idea…"), menu)
        idea_action.triggered.connect(self.idea_requested)
        water_action = QAction(_("Drank a glass of water"), menu)
        water_action.triggered.connect(self.water_requested)
        quit_action = QAction(_("Quit Quire"), menu)
        quit_action.triggered.connect(self.quit_requested)
        menu.addAction(open_action)
        menu.addAction(idea_action)
        menu.addAction(water_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        self._menu = menu
        self.icon.setContextMenu(menu)
        self.icon.activated.connect(self._activated)

    @staticmethod
    def available() -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable()

    def show(self):
        self.icon.show()

    def _activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_requested.emit()

    def tell(self, title: str, text: str):
        self.icon.showMessage(title, text, QIcon(str(APP_ICON)), 6000)


def quit_app():
    QApplication.quit()

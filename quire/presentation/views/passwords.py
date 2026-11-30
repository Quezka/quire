"""Passwords: a vault on this computer only (encrypted with a master password, never synced).
Locked -> create or unlock. Open -> list | details; copy puts it on the clipboard for 30 s."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QPushButton, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from quezka_ui.widgets import Split

from ...application.errors import ApplicationError
from ...application.services import Services
from ...application.errors import DomainError
from ..bridge import ChangeRelay
from ..i18n import _
from .common import Card, Page, button, label, primary_button

CLIPBOARD_SECONDS = 30
STRENGTH = ("", "Very weak", "Weak", "Fair", "Good", "Strong")


def _secret_field(placeholder: str = "") -> QLineEdit:
    field = QLineEdit(placeholderText=placeholder, echoMode=QLineEdit.Password)
    field.setMinimumHeight(40)
    return field


class PasswordsView(Page):
    def __init__(self, services: Services, relay: ChangeRelay | None = None, parent=None):
        super().__init__(parent)
        self.vault = services.vault
        self.title.setText(_("Passwords"))
        self.subtitle.setText(_("Kept on this computer only, encrypted with your master password. Never synced."))
        self._current: str | None = None
        self._deleted = None
        self._clip = ""
        self.lock_button = button(_("Lock"), "key")
        self.lock_button.clicked.connect(self.lock)
        self.add_actions(self.lock_button)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._locked_page())
        self.pages.addWidget(self._open_page())
        self.root.addWidget(self.pages, 1)

        self._idle = QTimer(self, interval=15_000, timeout=self._check_idle)
        self._idle.start()
        self._clip_timer = QTimer(self, singleShot=True, interval=CLIPBOARD_SECONDS * 1000, timeout=self._clear_clipboard)
        self.refresh()

    # ---- locked ----

    def _locked_page(self) -> QWidget:
        card = Card(padding=24)
        card.setMaximumWidth(520)
        self.lock_title = QLabel()
        self.lock_title.setStyleSheet("font-size: 18pt; font-weight: 700;")
        self.lock_hint = label("", "hint")
        self.lock_hint.setWordWrap(True)
        self.master = _secret_field(_("Master password"))
        self.master_again = _secret_field(_("Master password again"))
        self.master.returnPressed.connect(self._unlock_or_create)
        self.master_again.returnPressed.connect(self._unlock_or_create)
        self.lock_error = label("", "danger")
        self.lock_error.setWordWrap(True)
        self.unlock_button = primary_button(_("Unlock"), "key")
        self.unlock_button.clicked.connect(self._unlock_or_create)
        card.add(self.lock_title)
        card.add(self.lock_hint)
        card.add(self.master)
        card.add(self.master_again)
        card.add(self.lock_error)
        card.add(self.unlock_button)
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.addWidget(card, 0, Qt.AlignHCenter | Qt.AlignTop)
        column.addStretch()
        return holder

    def _unlock_or_create(self):
        try:
            if self.vault.exists():
                self.vault.unlock(self.master.text())
            else:
                self.vault.create(self.master.text(), self.master_again.text())
        except (ApplicationError, DomainError) as e:
            self.lock_error.setText(_(str(e)))
            self.master.selectAll()
            self.master.setFocus()
            return
        self.master.clear()
        self.master_again.clear()
        self.lock_error.clear()
        self.refresh()

    # ---- open ----

    def _open_page(self) -> QWidget:
        self.search = QLineEdit(placeholderText=_("Search"), clearButtonEnabled=True, objectName="search")
        self.search.textChanged.connect(lambda _t: self._fill())
        add = primary_button(_("Add"), "plus")
        add.clicked.connect(self._new)
        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(add)
        self.list = QListWidget(objectName="recent")
        self.list.currentItemChanged.connect(lambda item, _prev: self._show(item.data(Qt.UserRole) if item else None))
        left = Card(padding=12)
        left.body.addLayout(top)
        left.add(self.list, 1)

        self.f_title = QLineEdit()
        self.f_user = QLineEdit()
        self.f_pass = _secret_field()
        self.f_pass.textChanged.connect(self._strength)
        self.f_url = QLineEdit(placeholderText="https://…")
        self.f_notes = QPlainTextEdit()
        self.f_notes.setFixedHeight(90)
        show = QToolButton(objectName="icon", checkable=True, toolTip=_("Show the password"))
        show.setText(_("Show"))
        show.toggled.connect(lambda on: self.f_pass.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        generate = QToolButton(objectName="icon", toolTip=_("Make up a strong password"))
        generate.setText(_("Generate"))
        generate.clicked.connect(self._generate)
        pass_row = QHBoxLayout()
        pass_row.addWidget(self.f_pass, 1)
        pass_row.addWidget(show)
        pass_row.addWidget(generate)
        self.strength = label("", "hint")
        copy_user = button(_("Copy username"), "copy")
        copy_user.clicked.connect(lambda: self._copy(self.f_user.text(), _("Username copied.")))
        copy_pass = button(_("Copy password"), "copy")
        copy_pass.clicked.connect(lambda: self._copy(self.f_pass.text(), _("Password copied. It leaves the clipboard in 30 seconds.")))
        copies = QHBoxLayout()
        copies.addWidget(copy_user)
        copies.addWidget(copy_pass)
        copies.addStretch()
        form = QFormLayout()
        form.addRow(_("Name"), self.f_title)
        form.addRow(_("Username"), self.f_user)
        form.addRow(_("Password"), pass_row)
        form.addRow("", self.strength)
        form.addRow(_("Website"), self.f_url)
        form.addRow(_("Notes"), self.f_notes)
        save = primary_button(_("Save"), "check")
        save.clicked.connect(self._save)
        self.delete_button = button(_("Delete"), "trash")
        self.delete_button.clicked.connect(self._delete)
        self.undo = QPushButton(_("Undo"))
        self.undo.clicked.connect(self._undo)
        self.undo.hide()
        self.notice = label("", "muted")
        actions = QHBoxLayout()
        actions.addWidget(self.notice, 1)
        actions.addWidget(self.undo)
        actions.addWidget(self.delete_button)
        actions.addWidget(save)
        right = Card(padding=16)
        right.body.addLayout(form)
        right.body.addLayout(copies)
        right.body.addStretch()
        right.body.addLayout(actions)

        split = Split("quire-passwords")
        split.add(left, size=280).add(right, 1)
        return split

    def _fill(self):
        keep = self._current
        self.list.blockSignals(True)
        self.list.clear()
        chosen = None
        for x in self.vault.logins(self.search.text()):
            item = QListWidgetItem(x.title + (f"\n{x.username}" if x.username else ""))
            item.setData(Qt.UserRole, x.id)
            self.list.addItem(item)
            if x.id == keep:
                chosen = item
        self.list.blockSignals(False)
        if chosen is not None:
            self.list.setCurrentItem(chosen)
        elif self.list.count() and keep is None:
            self.list.setCurrentRow(0)
            self._show(self.list.item(0).data(Qt.UserRole))
        elif not self.list.count():
            self._show(None)

    def _show(self, login_id: str | None):
        self._current = login_id
        x = self.vault.login(login_id) if login_id else None
        self.f_title.setText(x.title if x else "")
        self.f_user.setText(x.username if x else "")
        self.f_pass.setText(x.password if x else "")
        self.f_url.setText(x.url if x else "")
        self.f_notes.setPlainText(x.notes if x else "")
        self.delete_button.setEnabled(x is not None)

    def _new(self):
        self.list.clearSelection()
        self._show(None)
        self.f_title.setFocus()

    def _save(self):
        try:
            saved = self.vault.save(self._current, self.f_title.text(), self.f_user.text(), self.f_pass.text(),
                                    self.f_url.text(), self.f_notes.toPlainText())
        except (ApplicationError, DomainError) as e:
            self._say(_(str(e)))
            return
        self._current = saved.id
        self._fill()
        self._say(_("Saved."))

    def _delete(self):
        if self._current is None:
            return
        self._deleted = self.vault.login(self._current)
        self.vault.delete(self._current)
        self._current = None
        self._fill()
        self._say(_("Deleted."), undo=True)

    def _undo(self):
        if self._deleted is not None:
            self.vault.restore(self._deleted)
            self._current = self._deleted.id
            self._deleted = None
            self._fill()
        self._say("")

    def _generate(self):
        self.f_pass.setText(self.vault.generate_password())
        self.vault.touch()

    def _strength(self, text: str):
        self.strength.setText(_(STRENGTH[self.vault.strength(text) + 1]) if text else "")

    def _copy(self, text: str, message: str):
        if not text:
            return
        QGuiApplication.clipboard().setText(text)
        self._clip = text
        self._clip_timer.start()
        self.vault.touch()
        self._say(message)

    def _clear_clipboard(self):
        board = QGuiApplication.clipboard()
        if board.text() == self._clip:  # only ours: never wipe something the user copied since
            board.clear()
        self._clip = ""

    def _say(self, text: str, undo: bool = False):
        self.notice.setText(text)
        self.undo.setVisible(undo)

    # ---- state ----

    def lock(self):
        self.vault.lock()
        self._current = None
        self.refresh()

    def _check_idle(self):
        if self.vault.lock_if_idle():
            self.refresh()

    def refresh(self):
        open_ = self.vault.unlocked
        self.pages.setCurrentIndex(1 if open_ else 0)
        self.lock_button.setVisible(open_)
        if open_:
            self._fill()
            return
        new = not self.vault.exists()
        self.lock_title.setText(_("Make your vault") if new else _("Unlock your passwords"))
        self.lock_hint.setText(
            _("Choose a master password of at least 8 characters. Nobody can recover it: if you forget it, the "
              "passwords inside are lost.") if new else
            _("It locks itself after 5 minutes without use."))
        self.master_again.setVisible(new)
        self.unlock_button.setText(_("Create the vault") if new else _("Unlock"))

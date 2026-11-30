"""Edit dialogs for courses, events and tasks."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Callable

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
    QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QTimeEdit, QVBoxLayout,
)

from ..application.services import Services
from ..application.errors import DomainError
from ..application.inputs import (
    CourseInput, EventInput, JobInput, NotebookInput, PatternInput, RoutineInput, ShiftInput,
    SlotInput, TaskInput,
)
from ..application.records import CourseRecord, NotebookRecord
from ..application.types import EVERY_DAY, WORK_DAYS, TaskKind
from .formatting import (
    KIND_LABELS, fmt_days, long_date, fmt_duration, fmt_min, fmt_range, money, pay_text, plural,
)
from .preferences import preferences
from .widgets import (
    PALETTE, AmountEdit, ColorButton, DaysPicker, SpinBox, color_icon, min_to_qtime,
    qtime_to_min,
)
from .i18n import N_, _, month_name, weekday_name, weekday_names
from quezka_ui.fit import exec_menu


def to_qdate(d: date) -> QDate:
    return QDate(d.year, d.month, d.day)


def fill_course_combo(combo: QComboBox, courses: list[CourseRecord], none_label: str):
    """(Re)populate a course picker, keeping the current selection if it still exists."""
    current = combo.currentData()
    combo.blockSignals(True)
    combo.clear()
    combo.addItem(none_label, None)
    for c in courses:
        combo.addItem(color_icon(c.color), c.name, c.id)
    select_data(combo, current)
    combo.blockSignals(False)


def select_data(combo: QComboBox, value):
    idx = combo.findData(value) if value is not None else 0
    combo.setCurrentIndex(max(idx, 0))


def confirm(parent, title: str, text: str) -> bool:
    return QMessageBox.question(parent, title, text) == QMessageBox.Yes


def attempt(parent, action: Callable[[], object]) -> bool:
    """Run a use case, showing rule violations to the user instead of raising."""
    try:
        action()
    except DomainError as e:
        QMessageBox.warning(parent, _("Can't save"), _(str(e)))
        return False
    return True


def _time_edit(minutes: int) -> QTimeEdit:
    edit = QTimeEdit(min_to_qtime(minutes))
    edit.setDisplayFormat("HH:mm")
    return edit


def _buttons(dialog: QDialog, on_save, on_delete=None, delete_label=None) -> QDialogButtonBox:
    buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    buttons.accepted.connect(on_save)
    buttons.rejected.connect(dialog.reject)
    buttons.button(QDialogButtonBox.Save).setObjectName("primary")
    if on_delete:
        delete = buttons.addButton(delete_label or _("Delete"), QDialogButtonBox.DestructiveRole)
        delete.setObjectName("danger")
        delete.clicked.connect(on_delete)
    return buttons


class CourseDialog(QDialog):
    def __init__(self, services: Services, course_id=None, parent=None):
        super().__init__(parent)
        self.timetable = services.timetable
        self.school = services.school
        self.school_sync = services.school_sync
        self.course_id = course_id
        self._external_id = None
        self.setWindowTitle(_("Edit course") if course_id else _("New course"))
        self.setMinimumWidth(510)

        self.name = QLineEdit(placeholderText=_("e.g. Biology"))
        self.teacher = QLineEdit(placeholderText=_("optional"))
        self.room = QLineEdit(placeholderText=_("default room, optional"))
        used = {c.color for c in self.timetable.courses()}
        self.color = ColorButton(next((c for c in PALETTE if c not in used),
                                      PALETTE[len(used) % len(PALETTE)]))

        form = QFormLayout()
        form.addRow(_("Name"), self.name)
        form.addRow(_("Teacher"), self.teacher)
        form.addRow(_("Room"), self.room)
        form.addRow(_("Colour"), self.color)

        # Which register subject feeds homework and grades into this course.
        self.subject = None
        links = self.school.subject_links()
        if links:
            register = self.school_sync.status().register
            self.subject = QComboBox()
            self.subject.addItem(_("Not linked"), None)
            for link in links:
                text = link.subject.name
                if link.course and link.course.id != course_id:
                    text += "   " + _("(now in {course})").format(course=link.course.name)
                self.subject.addItem(text, link.subject.external_id)
            self.subject.currentIndexChanged.connect(self._subject_picked)
            hint = QLabel(_("Homework, tests and grades for this {register} subject go into this "
                            "course. Linking merges any course the sync created for it.").format(
                                register=register))
            hint.setObjectName("hint")
            hint.setWordWrap(True)
            form.addRow(_("{register} subject").format(register=register), self.subject)
            form.addRow("", hint)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([_("Day"), _("Start"), _("End"), _("Room (if different)")])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 130)
        self.table.setMinimumHeight(180)

        add = QPushButton(_("Add class time"))
        add.clicked.connect(lambda: self._add_row())
        remove = QPushButton(_("Remove selected"))
        remove.clicked.connect(self._remove_rows)
        row_buttons = QHBoxLayout()
        row_buttons.addWidget(add)
        row_buttons.addWidget(remove)
        row_buttons.addStretch()

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addSpacing(6)
        layout.addWidget(QLabel(_("<b>Weekly timetable</b>")))
        layout.addWidget(self.table)
        layout.addLayout(row_buttons)
        layout.addWidget(_buttons(self, self._save, self._delete if course_id else None,
                                  _("Delete course")))

        if course_id:
            c = self.timetable.course(course_id)
            self.name.setText(c.name)
            self.teacher.setText(c.teacher)
            self.room.setText(c.room)
            self.color.setColor(c.color)
            self._external_id = c.external_id
            for s in c.slots:
                self._add_row(s.weekday, s.time.start, s.time.end, s.room)
        if self.subject is not None:
            self.subject.blockSignals(True)
            select_data(self.subject, self._external_id)
            self.subject.blockSignals(False)

    def _subject_picked(self):
        # Naming a new course after its subject saves typing.
        if not self.name.text().strip() and self.subject.currentData():
            self.name.setText(self.subject.currentText().split("   (")[0])

    def _add_row(self, weekday=None, start=None, end=None, room=""):
        row = self.table.rowCount()
        if weekday is None:
            if row:  # Same times as the previous row, on the next day.
                prev_day, start, end, _room = self._row_values(row - 1)
                weekday = (prev_day + 1) % 7
            else:
                weekday, start, end = 0, 9 * 60, 10 * 60
        self.table.insertRow(row)
        day = QComboBox()
        day.addItems(weekday_names())
        day.setCurrentIndex(weekday)
        self.table.setCellWidget(row, 0, day)
        self.table.setCellWidget(row, 1, _time_edit(start))
        self.table.setCellWidget(row, 2, _time_edit(end))
        self.table.setCellWidget(row, 3, QLineEdit(room))

    def _row_values(self, row):
        return (
            self.table.cellWidget(row, 0).currentIndex(),
            qtime_to_min(self.table.cellWidget(row, 1).time()),
            qtime_to_min(self.table.cellWidget(row, 2).time()),
            self.table.cellWidget(row, 3).text().strip(),
        )

    def _remove_rows(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        if not rows and self.table.rowCount():
            rows = [self.table.rowCount() - 1]
        for r in rows:
            self.table.removeRow(r)

    def _save(self):
        slots = tuple(SlotInput(*self._row_values(r)) for r in range(self.table.rowCount()))
        for number, slot in enumerate(slots, 1):
            if slot.end <= slot.start:
                QMessageBox.warning(self, _("Check class times"), _("Class time {number}: {problem}").format(number=number, problem=_("The end time must be after the start time.")))
                return
        data = CourseInput(self.name.text().strip(), self.teacher.text().strip(),
                           self.room.text().strip(), self.color.color(), slots)

        def save():
            # The use case keeps the course's register link; relinking is a separate one.
            self.course_id = self.timetable.save_course(self.course_id, data)

        if not attempt(self, save):
            return
        chosen = self.subject.currentData() if self.subject is not None else self._external_id
        if chosen != self._external_id and not attempt(
                self, lambda: self.school_sync.link_course(self.course_id, chosen)):
            return
        self.accept()

    def _delete(self):
        if confirm(self, _("Delete course"), _("Delete this course and its timetable?\nIts notes and tasks are kept, just unlinked.")):
            self.timetable.delete_course(self.course_id)
            self.accept()


class CoursesDialog(QDialog):
    """List of courses with add / edit."""

    def __init__(self, services: Services, parent=None):
        super().__init__(parent)
        self.services = services
        self.setWindowTitle(_("Courses & timetable"))
        self.setMinimumSize(480, 380)

        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self._edit)
        add = QPushButton(_("Add course…"))
        add.clicked.connect(self._add)
        edit = QPushButton(_("Edit…"))
        edit.clicked.connect(lambda: self._edit(self.list.currentItem()))
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.accept)

        side = QVBoxLayout()
        side.addWidget(add)
        side.addWidget(edit)
        side.addStretch()
        body = QHBoxLayout()
        body.addWidget(self.list, 1)
        body.addLayout(side)
        layout = QVBoxLayout(self)
        layout.addLayout(body)
        layout.addWidget(close)
        self._reload()

    def _reload(self):
        self.list.clear()
        for c in self.services.timetable.courses():
            when = ", ".join(f"{weekday_names()[s.weekday][:3]} {fmt_min(s.time.start)}"
                             for s in c.slots) or _("no class times yet")
            item = QListWidgetItem(color_icon(c.color, 14), f"{c.name}\n{when}")
            item.setData(Qt.UserRole, c.id)
            self.list.addItem(item)

    def _add(self):
        if CourseDialog(self.services, parent=self).exec():
            self._reload()

    def _edit(self, item):
        if item and CourseDialog(self.services, item.data(Qt.UserRole), self).exec():
            self._reload()


class NotebookDialog(QDialog):
    """A notebook: a group of notes that isn't a class. New, or rename/recolour/delete."""

    def __init__(self, services: Services, notebook: NotebookRecord | None = None, parent=None):
        super().__init__(parent)
        self.services = services
        self.notebook = notebook
        self.result: NotebookRecord | None = None  # the saved notebook (None if deleted)
        self.deleted = False
        self.setWindowTitle(_("Edit notebook") if notebook else _("New notebook"))
        self.setMinimumWidth(340)
        self.name = QLineEdit(objectName="titleEdit", placeholderText=_("e.g. Ideas, Trips, Project X"))
        used = {n.color for n in services.notes.notebooks()}
        self.color = ColorButton(notebook.color if notebook else
                                 next((c for c in PALETTE if c not in used), PALETTE[0]))
        if notebook:
            self.name.setText(notebook.name)
        form = QFormLayout()
        form.addRow(_("Colour"), self.color)
        hint = QLabel(_("Notebooks group notes that don't belong to a class."), objectName="hint")
        hint.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addWidget(self.name)
        layout.addLayout(form)
        layout.addWidget(hint)
        layout.addWidget(_buttons(self, self._save, self._delete if notebook else None,
                                  _("Delete notebook")))

    def _save(self):
        data = NotebookInput(self.name.text(), self.color.color())

        def save():
            self.result = (self.services.notes.update_notebook(self.notebook.id, data)
                           if self.notebook else self.services.notes.create_notebook(data))

        if attempt(self, save):
            self.accept()

    def _delete(self):
        notes = self.notebook.notes
        if not confirm(self, _("Delete notebook"), _(
                "Delete the notebook “{name}”? Its {notes} stay, but aren't in any notebook.").format(
                    name=self.notebook.name, notes=plural(notes, "note"))):
            return
        self.services.notes.delete_notebook(self.notebook.id)
        self.deleted = True
        self.accept()


class EventDialog(QDialog):
    def __init__(self, services: Services, event_id=None, day: date | None = None,
                 start: int = 9 * 60, milestone: bool = False, parent=None):
        super().__init__(parent)
        self.planner = services.planner
        self.event_id = event_id
        self.setWindowTitle(_("Edit event") if event_id else _("New event"))
        self.setMinimumWidth(357)

        self.title = QLineEdit(placeholderText=_("What's happening?"))
        self.date = QDateEdit(calendarPopup=True)
        self.date.setDisplayFormat("ddd d MMM yyyy")
        self.start = _time_edit(start)
        self.end = _time_edit(min(start + 60, 24 * 60 - 1))
        self.milestone = QCheckBox(_("Milestone: a moment with no duration"))
        self.all_day = QCheckBox(_("All day"))
        self.color = ColorButton("#8a8f98")
        self.details = QPlainTextEdit(placeholderText=_("Details (optional)"))
        self.details.setFixedHeight(90)

        self.to_label = QLabel(_("to"))
        times = QHBoxLayout()
        times.addWidget(self.start)
        times.addWidget(self.to_label)
        times.addWidget(self.end)
        times.addStretch()
        self.milestone.toggled.connect(self._milestone_toggled)
        self.all_day.toggled.connect(self._all_day_toggled)

        form = QFormLayout()
        form.addRow(_("Title"), self.title)
        form.addRow(_("Date"), self.date)
        form.addRow("", self.all_day)
        form.addRow(_("Time"), times)
        form.addRow("", self.milestone)
        self._form = form
        form.addRow(_("Colour"), self.color)
        form.addRow(_("Details"), self.details)
        self.quiet = QCheckBox(_("Do Not Disturb during this event"))
        form.addRow("", self.quiet)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(_buttons(self, self._save, self._delete if event_id else None))

        if event_id:
            e = self.planner.event(event_id)
            self.title.setText(e.title)
            self.date.setDate(to_qdate(e.day))
            self.start.setTime(min_to_qtime(e.time.start))
            self.end.setTime(min_to_qtime(e.time.end))
            self.milestone.setChecked(e.is_milestone)
            self.all_day.setChecked(e.is_all_day)
            self.color.setColor(e.color)
            from ..application.services.quiet import marked_quiet, with_quiet_mark
            self.quiet.setChecked(marked_quiet(e.title, e.details))
            self.details.setPlainText(with_quiet_mark(e.details, False))  # the box shows the mark
        else:
            self.date.setDate(to_qdate(day or self.planner.today()))
            self.milestone.setChecked(milestone)

    def _all_day_toggled(self, on: bool):
        """An all-day event has no times, and isn't a milestone."""
        self._form.setRowVisible(3, not on)  # the times
        self._form.setRowVisible(4, not on)  # the milestone switch
        if on:
            self.milestone.setChecked(False)

    def _milestone_toggled(self, on: bool):
        self.end.setVisible(not on)
        self.to_label.setVisible(not on)
        if on:
            self.setWindowTitle(_("Edit milestone") if self.event_id else _("New milestone"))
            self.title.setPlaceholderText(_("e.g. Wake up"))
        else:
            self.setWindowTitle(_("Edit event") if self.event_id else _("New event"))
            self.title.setPlaceholderText(_("What's happening?"))

    def _save(self):
        from ..application.services.quiet import with_quiet_mark

        def save():
            data = EventInput(self.date.date().toPython(), qtime_to_min(self.start.time()),
                              qtime_to_min(self.end.time()), self.title.text().strip(),
                              with_quiet_mark(self.details.toPlainText(), self.quiet.isChecked()),
                              self.color.color(), self.milestone.isChecked(), self.all_day.isChecked())
            self.planner.save_event(self.event_id, data)

        if attempt(self, save):
            self.accept()

    def _delete(self):
        if confirm(self, _("Delete event"), _("Delete this event?")):
            self.planner.delete_event(self.event_id)
            self.accept()


class RoutineDialog(QDialog):
    """A milestone that repeats on chosen weekdays, like "Wake up" at 06:00 every day."""

    def __init__(self, services: Services, routine_id=None, parent=None):
        super().__init__(parent)
        self.planner = services.planner
        self.routine_id = routine_id
        self.setWindowTitle(_("Edit routine") if routine_id else _("New routine"))
        self.setMinimumWidth(357)

        self.title = QLineEdit(placeholderText=_("e.g. Wake up"))
        self.time = _time_edit(6 * 60)
        from PySide6.QtWidgets import QSpinBox
        # 0 = a moment (wake up); > 0 = takes room in the day (shower 20 min) -> plan my day works around it
        self.length = QSpinBox(minimum=0, maximum=12 * 60, singleStep=5, suffix=" " + _("min"))
        self.length.setSpecialValueText(_("A moment"))
        self.color = ColorButton("#f5a524")
        self.days = []
        days = QHBoxLayout()
        for weekday, name in enumerate(weekday_names()):
            box = QCheckBox(name[:3])
            box.setChecked(True)
            self.days.append(box)
            days.addWidget(box)
        week = QHBoxLayout()
        for text, picked in ((_("Every day"), EVERY_DAY), (_("Weekdays"), WORK_DAYS)):
            button = QPushButton(text)
            button.clicked.connect(lambda checked=False, p=picked: self._pick(p))
            week.addWidget(button)
        week.addStretch()

        form = QFormLayout()
        form.addRow(_("Title"), self.title)
        form.addRow(_("Time"), self.time)
        form.addRow(_("Lasts"), self.length)
        form.addRow(_("Repeats"), days)
        form.addRow("", week)
        form.addRow(_("Colour"), self.color)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(_buttons(self, self._save, self._delete if routine_id else None))

        if routine_id:
            r = self.planner.routine(routine_id)
            self.title.setText(r.title)
            self.time.setTime(min_to_qtime(r.minute))
            self.length.setValue(r.minutes)
            self.color.setColor(r.color)
            self._pick(r.weekdays)

    def _pick(self, weekdays):
        for weekday, box in enumerate(self.days):
            box.setChecked(weekday in weekdays)

    def _save(self):
        def save():
            data = RoutineInput(self.title.text().strip(), qtime_to_min(self.time.time()),
                                tuple(d for d, box in enumerate(self.days) if box.isChecked()),
                                self.color.color(), self.length.value())
            self.planner.save_routine(self.routine_id, data)

        if attempt(self, save):
            self.accept()

    def _delete(self):
        if confirm(self, _("Delete routine"), _("Delete this routine? Every day it repeats on "
                                                "goes with it.")):
            self.planner.delete_routine(self.routine_id)
            self.accept()


class TaskDialog(QDialog):
    """Create or edit a task: title first, then what it is, when it's due, and details."""

    def __init__(self, services: Services, task_id=None, due: date | None = None,
                 course_id=None, kind: TaskKind = TaskKind.TASK, parent=None):
        super().__init__(parent)
        self.services = services
        self.tasks = services.tasks
        self.task_id = task_id
        self.setWindowTitle(_("Edit task") if task_id else _("New task"))
        self.setMinimumWidth(459)

        self.title = QLineEdit(placeholderText=_("What needs doing?"), objectName="titleEdit")
        self.kind = QComboBox()
        for k, label in KIND_LABELS.items():
            self.kind.addItem(label, k)
        self.course = QComboBox()
        fill_course_combo(self.course, services.timetable.courses(), _("No course"))
        self.course.currentIndexChanged.connect(self._course_changed)

        self.has_due = QCheckBox(_("Due"))
        self.due = QDateEdit(calendarPopup=True)
        self.due.setDisplayFormat("ddd d MMM yyyy")
        self.has_due.toggled.connect(self.due.setEnabled)
        today = services.planner.today()
        quick = QHBoxLayout()
        quick.setSpacing(4)
        self.next_class = None
        for text, pick in ((_("Today"), lambda: today),
                           (_("Tomorrow"), lambda: today + timedelta(days=1)),
                           (_("Next week"), lambda: today + timedelta(days=7)),
                           (_("Next class"), self._next_class_day)):
            button = QPushButton(text, objectName="segment")
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _on=False, pick=pick: self._set_due(pick()))
            quick.addWidget(button)
            if pick == self._next_class_day:
                self.next_class = button
        quick.addStretch()

        self.details = QPlainTextEdit(placeholderText=_("Details, pages, links… (optional)"))
        self.details.setMinimumHeight(120)
        self.completed = QCheckBox(_("Completed"))
        self.imported = QLabel(objectName="hint")
        self.imported.setWordWrap(True)

        what = QHBoxLayout()
        what.setSpacing(8)
        what.addWidget(self.kind, 1)
        what.addWidget(self.course, 2)
        due_row = QHBoxLayout()
        due_row.addWidget(self.has_due)
        due_row.addWidget(self.due, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(10)
        layout.addWidget(self.title)
        layout.addLayout(what)
        layout.addSpacing(4)
        layout.addLayout(due_row)
        layout.addLayout(quick)
        layout.addSpacing(4)
        layout.addWidget(self.details, 1)
        layout.addWidget(self.completed)
        layout.addWidget(self.imported)
        layout.addWidget(_buttons(self, self._save, self._delete if task_id else None))

        external = None
        if task_id:
            t = self.tasks.task(task_id)
            self.title.setText(t.title)
            kind, course_id, due = t.kind, t.course_id, t.due
            self.details.setPlainText(t.details)
            self.completed.setChecked(t.done)
            external = t.imported
        else:
            self.completed.hide()
        select_data(self.kind, kind)
        select_data(self.course, course_id)
        self.has_due.setChecked(due is not None)
        self.due.setEnabled(due is not None)
        self.due.setDate(to_qdate(due or today))
        register = services.school_sync.status().register
        self.imported.setText(_("This came from {register}. If the teacher changes it, the next "
                                "sync updates the title, date and details again.").format(
                                    register=register) if external else "")
        self.imported.setVisible(bool(external))
        self._course_changed()
        self.title.setFocus()

    def _next_class_day(self):
        course_id = self.course.currentData()
        if course_id is None:
            return None
        return self.services.timetable.next_meeting(course_id, self.services.planner.today())

    def _course_changed(self):
        if self.next_class is not None:
            day = self._next_class_day()
            self.next_class.setEnabled(day is not None)
            self.next_class.setToolTip(long_date(day) if day else
                                       _("Pick a course with class times first"))

    def _set_due(self, day: date | None):
        if day is not None:
            self.has_due.setChecked(True)
            self.due.setDate(to_qdate(day))

    def _save(self):
        # Qt hands str-based enums back as plain strings; turn it back into a TaskKind.
        data = TaskInput(self.title.text(), TaskKind(self.kind.currentData()),
                         self.course.currentData(),
                         self.due.date().toPython() if self.has_due.isChecked() else None,
                         self.details.toPlainText(), self.completed.isChecked())
        if attempt(self, lambda: self.tasks.save(self.task_id, data)):
            self.accept()

    def _delete(self):
        if confirm(self, _("Delete task"), _("Delete this task?")):
            self.tasks.delete(self.task_id)
            self.accept()


def class_menu(parent, services: Services, course_id: int, day: date, pos,
               open_note: Callable[[int, date], None]):
    """Menu shown when a class block is activated in the day or week view."""
    menu = QMenu(parent)
    note = menu.addAction(_("Open class notes"))
    homework = menu.addAction(_("Add homework…"))
    edit = menu.addAction(_("Edit course…"))
    chosen = menu.exec(pos)
    if chosen is note:
        open_note(course_id, day)
    elif chosen is homework:
        due = services.timetable.next_meeting(course_id, day) or day
        TaskDialog(services, due=due, course_id=course_id, kind=TaskKind.HOMEWORK,
                   parent=parent).exec()
    elif chosen is edit:
        CourseDialog(services, course_id, parent).exec()


# Common withholding on student jobs (Italy). Estimates only: the real figure
# depends on the contract and on total yearly income.
DEDUCTION_PRESETS = [
    (N_("No deductions"), 0.0),
    (N_("Occasional work: ritenuta d'acconto (20%)"), 20.0),
    (N_("Employee: INPS contributions (9.19%)"), 9.19),
    (N_("Custom…"), None),
]


class JobDialog(QDialog):
    def __init__(self, services: Services, job_id=None, parent=None):
        super().__init__(parent)
        self.services = services
        self.work = services.work
        self.job_id = job_id
        self.setWindowTitle(_("Edit job") if job_id else _("New job"))
        self.setMinimumWidth(527)

        self.name = QLineEdit(placeholderText=_("e.g. Pizzeria Da Mario"))
        used = {j.color for j in self.work.jobs()}
        self.color = ColorButton(next((c for c in reversed(PALETTE) if c not in used), PALETTE[-2]))
        currency = preferences().currency_symbol()
        self.pay_mode = QComboBox()
        self.pay_mode.addItem(_("By the hour"), "hourly")
        self.pay_mode.addItem(_("Fixed monthly pay"), "monthly")
        self.rate = AmountEdit(placeholderText=_("e.g. 8.50 (optional)"))
        rate_row = QHBoxLayout()
        rate_row.addWidget(self.rate, 1)
        rate_row.addWidget(QLabel(_("{currency} per hour, before tax").format(currency=currency)))
        self.monthly = AmountEdit(placeholderText=_("e.g. 446.23 (optional)"))
        self.mensilities = QComboBox()
        for count, text in ((12, N_("12 payments a year")),
                            (13, N_("13 payments (with tredicesima)")),
                            (14, N_("14 payments (tredicesima and quattordicesima)"))):
            self.mensilities.addItem(_(text), count)
        select_data(self.mensilities, 13)
        monthly_row = QHBoxLayout()
        monthly_row.addWidget(self.monthly, 1)
        monthly_row.addWidget(QLabel(_("{currency} per payment, before tax").format(
            currency=currency)))

        self.has_contract = QCheckBox(_("The contract has dates"))
        self.contract_start = QDateEdit(calendarPopup=True)
        self.contract_end = QDateEdit(calendarPopup=True)
        for edit in (self.contract_start, self.contract_end):
            edit.setDisplayFormat("d MMM yyyy")
        today = date.today()
        self.contract_start.setDate(to_qdate(today))
        self.contract_end.setDate(to_qdate(today + timedelta(days=180)))
        contract_row = QHBoxLayout()
        contract_row.addWidget(self.contract_start)
        contract_row.addWidget(QLabel(_("to")))
        contract_row.addWidget(self.contract_end)
        contract_row.addStretch()
        self.has_contract.toggled.connect(self._pay_changed)

        self.tax_model = QComboBox()
        self.tax_model.addItem(_("Italian employee (INPS + IRPEF)"), "italy")
        self.tax_model.addItem(_("Flat percentage"), "flat")
        self.inps = AmountEdit(placeholderText="9.19")
        self.inps.setMaximumWidth(90)
        self.addizionali = AmountEdit(placeholderText="0")
        self.addizionali.setMaximumWidth(90)
        italy_row = QHBoxLayout()
        italy_row.addWidget(QLabel(_("INPS")))
        italy_row.addWidget(self.inps)
        italy_row.addWidget(QLabel("%"))
        italy_row.addSpacing(12)
        italy_row.addWidget(QLabel(_("Regional + municipal tax")))
        italy_row.addWidget(self.addizionali)
        italy_row.addWidget(QLabel("%"))
        italy_row.addStretch()
        self.cuneo = QCheckBox(_("Low-income bonus (cuneo fiscale)"))

        self.preset = QComboBox()
        for text, value in DEDUCTION_PRESETS:
            self.preset.addItem(_(text), value)
        self.deductions = AmountEdit(placeholderText="0")
        self.deductions.setMaximumWidth(90)
        deduction_row = QHBoxLayout()
        deduction_row.addWidget(self.preset, 1)
        deduction_row.addWidget(self.deductions)
        deduction_row.addWidget(QLabel("%"))
        self.preset.currentIndexChanged.connect(self._preset_picked)
        self.deductions.textEdited.connect(self._deductions_typed)
        self.pay_mode.currentIndexChanged.connect(self._pay_changed)
        self.tax_model.currentIndexChanged.connect(self._pay_changed)

        self.form = form = QFormLayout()
        form.addRow(_("Name"), self.name)
        form.addRow(_("Colour"), self.color)
        form.addRow(_("Pay"), self.pay_mode)
        self._rows = {"hourly": self._row(form, _("Hourly pay"), rate_row),
                      "monthly": self._row(form, _("Monthly pay"), monthly_row),
                      "payments": self._row(form, _("Payments"), self.mensilities),
                      "contract": self._row(form, _("Contract"), self.has_contract),
                      "dates": self._row(form, "", contract_row)}
        form.addRow(_("Tax & deductions"), self.tax_model)
        self._rows["italy"] = self._row(form, "", italy_row)
        self._rows["cuneo"] = self._row(form, "", self.cuneo)
        self._rows["flat"] = self._row(form, "", deduction_row)
        hint = QLabel(_("Take-home pay is an estimate: it follows the Italian rules for an employee, but what's really withheld depends on your contract and your total income for the year."), objectName="hint")
        hint.setWordWrap(True)
        form.addRow("", hint)
        self.payslips = QPushButton(_("Payslips…"))
        self.payslips.clicked.connect(lambda: PayslipsDialog(self.services, self.job_id, self).exec())
        self.payslips.setVisible(job_id is not None)
        form.addRow("", self.payslips)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([_("Days"), _("Start"), _("End"), _("Unpaid break")])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setMinimumHeight(160)
        add = QPushButton(_("Add regular shift"))
        add.clicked.connect(lambda: self._add_row())
        remove = QPushButton(_("Remove selected"))
        remove.clicked.connect(self._remove_rows)
        row_buttons = QHBoxLayout()
        row_buttons.addWidget(add)
        row_buttons.addWidget(remove)
        row_buttons.addStretch()

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addSpacing(6)
        layout.addWidget(QLabel(_("<b>Weekly schedule</b>")))
        schedule_hint = QLabel(_("Shifts you work every week. They show up in Week next to your classes. Changes apply from this week on."), objectName="hint")
        schedule_hint.setWordWrap(True)
        layout.addWidget(schedule_hint)
        layout.addWidget(self.table)
        layout.addLayout(row_buttons)
        layout.addWidget(_buttons(self, self._save, self._delete if job_id else None,
                                  _("Delete job")))

        if job_id:
            job = self.work.job(job_id)
            self.name.setText(job.name)
            self.color.setColor(job.color)
            self.rate.setAmount(job.hourly_rate)
            self._set_deductions(job.deductions)
            select_data(self.pay_mode, job.pay_mode)
            self.monthly.setAmount(job.monthly_pay)
            select_data(self.mensilities, job.mensilities)
            self.has_contract.setChecked(bool(job.contract_start or job.contract_end))
            if job.contract_start:
                self.contract_start.setDate(to_qdate(job.contract_start))
            if job.contract_end:
                self.contract_end.setDate(to_qdate(job.contract_end))
            select_data(self.tax_model, job.tax_model)
            self.inps.setText(f"{job.inps:g}")
            self.addizionali.setText(f"{job.addizionali:g}" if job.addizionali else "")
            self.cuneo.setChecked(job.cuneo)
            # One row per time slot, with every day it repeats on.
            rows: dict[tuple, list[int]] = {}
            for p in job.weekly:
                rows.setdefault((p.start, p.duration, p.break_minutes), []).append(p.weekday)
            for (start, duration, pause), days in rows.items():
                self._add_row(days, start, (start + duration) % (24 * 60), pause)
        else:
            self._set_deductions(0.0)
            select_data(self.tax_model, "italy")  # new jobs start with the Italian rules
            self.inps.setText("9.19")
        self._pay_changed()

    # ---- pay -----------------------------------------------------------------------

    @staticmethod
    def _row(form: QFormLayout, label: str, field) -> int:
        """Add a row that can be shown or hidden; returns its index."""
        form.addRow(label, field)
        return form.rowCount() - 1

    def _pay_changed(self):
        hourly = self.pay_mode.currentData() == "hourly"
        italy = self.tax_model.currentData() == "italy"
        dated = self.has_contract.isChecked()
        show = {"hourly": hourly, "monthly": not hourly, "payments": not hourly,
                "contract": True, "dates": dated, "italy": italy, "cuneo": italy,
                "flat": not italy}
        for name, visible in show.items():
            self.form.setRowVisible(self._rows[name], visible)

    # ---- deductions ---------------------------------------------------------------

    def _set_deductions(self, value: float):
        self.deductions.setText(f"{value:g}")
        self._deductions_typed()

    def _preset_picked(self):
        value = self.preset.currentData()
        if value is not None:
            self.deductions.setText(f"{value:g}")
        else:
            self.deductions.setFocus()
            self.deductions.selectAll()

    def _deductions_typed(self):
        try:
            value = self.deductions.amount() or 0.0
        except ValueError:
            return
        index = next((i for i, (_text, v) in enumerate(DEDUCTION_PRESETS) if v == value),
                     len(DEDUCTION_PRESETS) - 1)
        self.preset.blockSignals(True)
        self.preset.setCurrentIndex(index)
        self.preset.blockSignals(False)

    # ---- weekly schedule ------------------------------------------------------------

    def _add_row(self, days=None, start=17 * 60, end=21 * 60, pause=0):
        row = self.table.rowCount()
        if days is None:
            days = WORK_DAYS if not row else []
        self.table.insertRow(row)
        self.table.setCellWidget(row, 0, DaysPicker(days))
        self.table.setCellWidget(row, 1, _time_edit(start))
        self.table.setCellWidget(row, 2, _time_edit(end))
        pause_box = SpinBox(maximum=240, singleStep=5, suffix=" " + _("min"))
        pause_box.setSpecialValueText(_("None"))
        pause_box.setValue(pause)
        self.table.setCellWidget(row, 3, pause_box)

    def _remove_rows(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        if not rows and self.table.rowCount():
            rows = [self.table.rowCount() - 1]
        for r in rows:
            self.table.removeRow(r)

    def _schedule(self) -> list[PatternInput] | None:
        patterns = []
        for r in range(self.table.rowCount()):
            days = self.table.cellWidget(r, 0).days()
            if not days:
                QMessageBox.warning(self, _("Pick the days"),
                                    _("Regular shift {number} has no days selected.").format(number=r + 1))
                return None
            start = qtime_to_min(self.table.cellWidget(r, 1).time())
            end = qtime_to_min(self.table.cellWidget(r, 2).time())
            pause = self.table.cellWidget(r, 3).value()
            patterns += [PatternInput(d, start, end, pause) for d in days]
        return patterns

    # ---- save -------------------------------------------------------------------------

    def _save(self):
        try:
            rate = self.rate.amount()
            monthly = self.monthly.amount()
            deductions = self.deductions.amount() or 0.0
            inps = self.inps.amount()
            addizionali = self.addizionali.amount() or 0.0
        except ValueError:
            QMessageBox.warning(self, _("Check the numbers"),
                                _("Type the pay, contributions and deductions as numbers, like 8.50 or 8,50. Leave the pay empty if you don't want to track it."))
            return
        weekly = self._schedule()
        if weekly is None:
            return
        dated = self.has_contract.isChecked()
        start = self.contract_start.date().toPython() if dated else None
        end = self.contract_end.date().toPython() if dated else None
        data = JobInput(self.name.text(), self.color.color(), rate, deductions,
                        self.pay_mode.currentData(), monthly, self.mensilities.currentData(),
                        start, end, self.tax_model.currentData(), 9.19 if inps is None else inps,
                        addizionali, fixed_term=dated, cuneo=self.cuneo.isChecked())

        def save():
            self.job_id = self.work.save_job(self.job_id, data, weekly=weekly)

        if attempt(self, save):
            self.accept()

    def _delete(self):
        if confirm(self, _("Delete job"), _("Delete this job, its weekly schedule and all of its shifts?")):
            self.work.delete_job(self.job_id)
            self.accept()


class PayslipsDialog(QDialog):
    """A job's pay month by month, worked out like a payslip."""

    COLUMNS = (N_("Month"), N_("Gross"), N_("Contributions"), N_("IRPEF"), N_("Surtax"),
               N_("Bonus"), N_("Net"), N_("TFR"))

    def __init__(self, services: Services, job_id: int, parent=None):
        super().__init__(parent)
        self.work = services.work
        self.job_id = job_id
        self.setWindowTitle(_("Payslips"))
        self.setMinimumSize(760, 420)
        self.year = SpinBox(minimum=2000, maximum=2100)
        self.year.setValue(date.today().year)
        self.year.valueChanged.connect(self._reload)
        top = QHBoxLayout()
        top.addWidget(QLabel(_("Year")))
        top.addWidget(self.year)
        top.addStretch()
        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels([_(c) for c in self.COLUMNS])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        self.empty = QLabel(_("This job pays nothing in this year yet."), objectName="hint")
        note = QLabel(_("Estimates. The year is worked out as a whole (IRPEF after the employee detrazione for the days worked) and spread over the months. The TFR is set aside for you and isn't part of the net pay. A tredicesima counts a month when you work at least 15 days of it."), objectName="hint")
        note.setWordWrap(True)
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.empty)
        layout.addWidget(note)
        layout.addWidget(close)
        self._reload()

    def _reload(self):
        slips = self.work.payslips(self.job_id, self.year.value())
        self.empty.setVisible(not slips)
        self.table.setVisible(bool(slips))
        self.table.setRowCount(0)
        rows = [(month_name(date(s.year, s.month, 1)), s.gross, s.contributions, s.irpef,
                 s.addizionali, s.bonus, s.net, s.tfr) for s in slips]
        if len(rows) > 1:
            rows.append((_("Total"), *(round(sum(r[i] for r in rows), 2) for i in range(1, 8))))
        for values in rows:
            row = self.table.rowCount()
            self.table.insertRow(row)
            for col, value in enumerate(values):
                item = QTableWidgetItem(value if col == 0 else money(value))
                if col:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(row, col, item)


class JobsDialog(QDialog):
    def __init__(self, services: Services, parent=None):
        super().__init__(parent)
        self.services = services
        self.setWindowTitle(_("Jobs & work schedule"))
        self.setMinimumSize(460, 340)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self._edit)
        add = QPushButton(_("Add job…"))
        add.clicked.connect(self._add)
        edit = QPushButton(_("Edit…"))
        edit.clicked.connect(lambda: self._edit(self.list.currentItem()))
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.accept)
        side = QVBoxLayout()
        side.addWidget(add)
        side.addWidget(edit)
        side.addStretch()
        body = QHBoxLayout()
        body.addWidget(self.list, 1)
        body.addLayout(side)
        layout = QVBoxLayout(self)
        layout.addLayout(body)
        layout.addWidget(close)
        self._reload()

    def _reload(self):
        self.list.clear()
        for job in self.services.work.jobs():
            details = []
            if job.pay_mode == "monthly" and job.monthly_pay:
                details.append(_("{amount} × {count} a year").format(
                    amount=money(job.monthly_pay), count=job.mensilities))
            elif job.pay_mode == "hourly" and job.hourly_rate:
                rate = _("{amount} / hour").format(amount=money(job.hourly_rate))
                if job.tax_model == "flat" and job.deductions:
                    rate += f" (−{job.deductions:g}%)"
                details.append(rate)
            slots: dict[tuple, list[int]] = {}
            for p in job.weekly:
                slots.setdefault((p.start, p.duration), []).append(p.weekday)
            details += [f"{fmt_days(days)} {fmt_min(start)}–{fmt_min((start + dur) % 1440)}"
                        for (start, dur), days in slots.items()]
            item = QListWidgetItem(color_icon(job.color, 14),
                                   job.name + "\n" + (" · ".join(details) or _("no schedule yet")))
            item.setData(Qt.UserRole, job.id)
            self.list.addItem(item)

    def _add(self):
        if JobDialog(self.services, parent=self).exec():
            self._reload()

    def _edit(self, item):
        if item and JobDialog(self.services, item.data(Qt.UserRole), self).exec():
            self._reload()


class ShiftDialog(QDialog):
    """A one-off shift, a repeating one, or this week's change to a regular shift."""

    REPEAT_NONE, REPEAT_WEEKLY, REPEAT_WORKDAYS, REPEAT_DAILY, REPEAT_CUSTOM = range(5)

    def __init__(self, services: Services, shift_id=None, day: date | None = None,
                 start: int = 17 * 60, parent=None, job_id=None, end: int | None = None,
                 break_minutes: int = 0, replaces: tuple[int, date, int] | None = None):
        super().__init__(parent)
        self.services = services
        self.work = services.work
        self.shift_id = shift_id
        self.replaces = replaces
        self.setWindowTitle(_("Edit shift") if shift_id else
                            _("Change this week's shift") if replaces else _("New shift"))
        self.setMinimumWidth(408)

        self.job = QComboBox()
        new_job = QPushButton(_("New job…"))
        new_job.clicked.connect(self._new_job)
        job_row = QHBoxLayout()
        job_row.addWidget(self.job, 1)
        job_row.addWidget(new_job)

        self.date = QDateEdit(calendarPopup=True)
        self.date.setDisplayFormat("ddd d MMM yyyy")
        self.start = _time_edit(start)
        self.end = _time_edit(end if end is not None else min(start + 4 * 60, 24 * 60 - 1))
        self.next_day = QLabel("", objectName="hint")
        times = QHBoxLayout()
        times.addWidget(self.start)
        times.addWidget(QLabel(_("to")))
        times.addWidget(self.end)
        times.addWidget(self.next_day)
        times.addStretch()

        self.break_min = SpinBox(maximum=240, singleStep=5, suffix=" " + _("min"))
        self.break_min.setSpecialValueText(_("No break"))
        self.break_min.setValue(break_minutes)

        self.repeat = QComboBox()
        self.days = DaysPicker()
        self.has_until = QCheckBox(_("Ends on"))
        self.until = QDateEdit(calendarPopup=True)
        self.until.setDisplayFormat("ddd d MMM yyyy")
        self.has_until.toggled.connect(self.until.setEnabled)
        self.until.setEnabled(False)
        until_row = QHBoxLayout()
        until_row.addWidget(self.has_until)
        until_row.addWidget(self.until, 1)

        self.notes = QPlainTextEdit(placeholderText=_("Notes (optional)"))
        self.notes.setFixedHeight(64)
        self.summary = QLabel("", objectName="muted")
        self.clash = QLabel("", objectName="danger")
        self.clash.setWordWrap(True)

        form = QFormLayout()
        form.addRow(_("Job"), job_row)
        form.addRow(_("Date"), self.date)
        form.addRow(_("Time"), times)
        form.addRow(_("Unpaid break"), self.break_min)
        can_repeat = shift_id is None and replaces is None
        if can_repeat:
            form.addRow(_("Repeat"), self.repeat)
            form.addRow("", self.days)
            form.addRow("", until_row)
        form.addRow(_("Notes"), self.notes)
        form.addRow("", self.summary)
        form.addRow("", self.clash)
        self._repeat_rows = [self.days, self.has_until, self.until]

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(_buttons(self, self._save, self._delete if shift_id else None))

        self._fill_jobs(select=job_id)
        if shift_id:
            shift = self.work.shift(shift_id)
            select_data(self.job, shift.job_id)
            self.date.setDate(to_qdate(shift.day))
            self.start.setTime(min_to_qtime(shift.start))
            self.end.setTime(min_to_qtime(shift.end % (24 * 60)))
            self.break_min.setValue(shift.break_minutes)
            self.notes.setPlainText(shift.notes)
        else:
            self.date.setDate(to_qdate(day or services.planner.today()))
        self.until.setDate(self.date.date().addDays(7 * 12))
        self._fill_repeat()
        self.repeat.currentIndexChanged.connect(self._repeat_changed)
        self.date.dateChanged.connect(self._fill_repeat)
        for signal in (self.job.currentIndexChanged, self.date.dateChanged,
                       self.start.timeChanged, self.end.timeChanged,
                       self.break_min.valueChanged, self.repeat.currentIndexChanged,
                       self.days.changed, self.has_until.toggled, self.until.dateChanged):
            signal.connect(self._update_preview)
        self._repeat_changed()
        self._update_preview()

    # ---- repeat -----------------------------------------------------------------

    def _fill_repeat(self):
        index = max(self.repeat.currentIndex(), 0)
        weekday = weekday_name(self.date.date().toPython())
        self.repeat.blockSignals(True)
        self.repeat.clear()
        self.repeat.addItems([_("Doesn't repeat"), _("Every week on {weekday}").format(weekday=weekday),
                              _("Every work day (Mon–Fri)"), _("Every day"), _("Custom days…")])
        self.repeat.setCurrentIndex(index)
        self.repeat.blockSignals(False)
        self._repeat_changed()

    def _repeat_days(self) -> list[int]:
        choice = self.repeat.currentIndex()
        if choice == self.REPEAT_WEEKLY:
            return [self.date.date().toPython().weekday()]
        if choice == self.REPEAT_WORKDAYS:
            return list(WORK_DAYS)
        if choice == self.REPEAT_DAILY:
            return list(EVERY_DAY)
        if choice == self.REPEAT_CUSTOM:
            return self.days.days()
        return []

    def _repeating(self) -> bool:
        return (self.shift_id is None and self.replaces is None
                and self.repeat.currentIndex() > self.REPEAT_NONE)

    def _repeat_changed(self):
        repeating = self._repeating()
        custom = self.repeat.currentIndex() == self.REPEAT_CUSTOM
        self.days.setVisible(repeating and custom)
        if custom and not self.days.days():
            self.days.setDays([self.date.date().toPython().weekday()])
        self.has_until.setVisible(repeating)
        self.until.setVisible(repeating)

    # ---- jobs -------------------------------------------------------------------

    def _fill_jobs(self, select=None):
        current = select if select is not None else self.job.currentData()
        self.job.blockSignals(True)
        self.job.clear()
        for job in self.work.jobs():
            self.job.addItem(color_icon(job.color), job.name, job.id)
        if current is not None:
            select_data(self.job, current)
        self.job.blockSignals(False)

    def _new_job(self):
        dialog = JobDialog(self.services, parent=self)
        if dialog.exec():
            self._fill_jobs(select=dialog.job_id)
            self._update_preview()

    # ---- preview ----------------------------------------------------------------

    def _shift(self) -> ShiftInput:
        return ShiftInput(self.job.currentData() or 0, self.date.date().toPython(),
                          qtime_to_min(self.start.time()), qtime_to_min(self.end.time()),
                          self.break_min.value(), self.notes.toPlainText().strip())

    def _update_preview(self):
        shift = self._shift()
        preview = self.work.preview(shift)
        self.next_day.setText(_("ends next day") if preview.ends_next_day else "")
        text = _("{duration} paid").format(duration=fmt_duration(max(preview.paid_minutes, 0)))
        if preview.pay is not None and preview.paid_minutes > 0:
            text += "  ·  ≈ " + pay_text(preview.pay, preview.net)
        if self._repeating():
            days = self._repeat_days()
            text += "  ·  " + (_("each {days}").format(days=fmt_days(days)) if days
                               else _("pick the days"))
        self.summary.setText(text)
        try:
            items = self.services.planner.items_between(shift.day, shift.day + timedelta(days=1))
            clashes = self.work.clashes(self.shift_id, shift, items, self.replaces)
        except DomainError:
            clashes = []
        self.clash.setText(_("Overlaps {items}").format(items=", ".join(
            f"{c.title} ({fmt_range(c.time)})" for c in clashes)) if clashes else "")
        self.clash.setVisible(bool(clashes))

    # ---- save -------------------------------------------------------------------

    def _save(self):
        if self.job.currentData() is None:
            QMessageBox.information(self, _("Add a job first"),
                                    _("Create the job this shift is for with “New job…”."))
            return
        shift = self._shift()
        if self._repeating():
            until = self.until.date().toPython() if self.has_until.isChecked() else None
            action = lambda: self.work.add_weekly(  # noqa: E731
                shift.job_id, self._repeat_days(), shift.start, shift.end,
                shift.break_minutes, since=shift.day, until=until)
        else:
            action = lambda: self.work.save_shift(  # noqa: E731
                self.shift_id, shift, replaces=self.replaces)
        if attempt(self, action):
            self.accept()

    def _delete(self):
        if confirm(self, _("Delete shift"), _("Delete this shift?")):
            self.work.delete_shift(self.shift_id)
            self.accept()


def weekly_shift_menu(parent, services: Services, job_id: int, origin: tuple[date, int], pos):
    """Menu for one week's occurrence of a regular shift."""
    day, start = origin
    job = services.work.job(job_id)
    pattern = next((p for p in job.weekly if p.weekday == day.weekday() and p.start == start),
                   None)
    menu = QMenu(parent)
    change = menu.addAction(_("Change just this week…"))
    skip = menu.addAction(_("Skip this week"))
    menu.addSeparator()
    edit = menu.addAction(_("Edit {name}'s weekly schedule…").format(name=job.name))
    chosen = menu.exec(pos)
    if chosen is skip:
        services.work.skip_occurrence(job_id, day, start)
    elif chosen is change and pattern is not None:
        ShiftDialog(services, day=day, start=start, job_id=job_id,
                    end=(start + pattern.duration) % (24 * 60),
                    break_minutes=pattern.break_minutes, replaces=(job_id, day, start),
                    parent=parent).exec()
    elif chosen is edit:
        JobDialog(services, job_id, parent).exec()


class PlanDayDialog(QDialog):
    """Plan my day: suggested blocks for the day's tasks in the free time; tick the ones to keep."""

    def __init__(self, services: Services, day, parent=None):
        super().__init__(parent)
        from .formatting import fmt_min
        self.services, self.day = services, day
        self.setWindowTitle(_("Plan my day"))
        self.slots = services.planner.suggest_day(day)
        layout = QVBoxLayout(self)
        intro = QLabel(_("Time for your tasks, between what's already on. Untick what you don't want.")
                       if self.slots else
                       _("Nothing to plan: no open tasks for this day, or no free time left."))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.boxes = []
        for slot in self.slots:
            box = QCheckBox(f"{fmt_min(slot.start)}–{fmt_min(slot.end)}  {slot.title}")
            box.setChecked(True)
            self.boxes.append(box)
            layout.addWidget(box)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        if self.slots:
            buttons.addButton(_("Add to my day"), QDialogButtonBox.AcceptRole)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _accept(self):
        chosen = [s for s, box in zip(self.slots, self.boxes) if box.isChecked()]
        self.services.planner.accept_plan(self.day, chosen)
        self.accept()


def add_menu(parent, services: Services, day_provider) -> QMenu:
    """The "+ Add" button's menu: plan my day, an event or a work shift on the shown day."""
    menu = QMenu(parent)
    menu.addAction(_("Plan my day…"), lambda: PlanDayDialog(services, day_provider(), parent).exec())
    menu.addSeparator()
    menu.addAction(_("Event…"), lambda: EventDialog(services, day=day_provider(),
                                                 parent=parent).exec())
    menu.addAction(_("Milestone…"), lambda: EventDialog(services, day=day_provider(),
                                                     milestone=True, parent=parent).exec())
    menu.addAction(_("Routine…"), lambda: RoutineDialog(services, parent=parent).exec())
    menu.addAction(_("Work shift…"), lambda: ShiftDialog(services, day=day_provider(),
                                                      parent=parent).exec())
    return menu


def new_item_menu(parent, services: Services, day: date, minute: int, pos=None):
    """Double-clicking empty time asks what to add there."""
    from PySide6.QtGui import QCursor

    menu = QMenu(parent)
    event = menu.addAction(_("Event…"))
    milestone = menu.addAction(_("Milestone…"))
    shift = menu.addAction(_("Work shift…"))
    chosen = exec_menu(menu, pos or QCursor.pos())
    if chosen is event:
        EventDialog(services, day=day, start=minute, parent=parent).exec()
    elif chosen is milestone:
        EventDialog(services, day=day, start=minute, milestone=True, parent=parent).exec()
    elif chosen is shift:
        ShiftDialog(services, day=day, start=minute, parent=parent).exec()

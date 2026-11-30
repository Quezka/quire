"""Meals: the week's plan (day x breakfast/lunch/dinner/snack), what to cook ahead, and the shopping list."""
from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFormLayout, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
                               QPushButton, QVBoxLayout, QWidget)

from quezka_ui.widgets import Split

from ...application.bus import Topic
from ...application.errors import DomainError
from ...application.inputs import MealInput
from ...application.services import Services
from ...application.services.meals import week_start
from ..bridge import ChangeRelay
from ..dialogs import to_qdate
from ..i18n import N_, _
from quezka_ui.i18n import weekday_short
from .common import Card, Page, button, label, primary_button

SLOT_NAMES = {"breakfast": N_("Breakfast"), "lunch": N_("Lunch"), "dinner": N_("Dinner"), "snack": N_("Snack")}


class MealDialog(QDialog):
    def __init__(self, services: Services, meal_id: int | None = None, day: date | None = None, slot: str = "dinner",
                 parent=None):
        super().__init__(parent)
        self.meals, self.meal_id = services.meals, meal_id
        self.setWindowTitle(_("Edit meal") if meal_id else _("New meal"))
        self.setMinimumWidth(420)
        self.title = QLineEdit(placeholderText=_("e.g. Pasta with tomatoes"))
        self.day = QDateEdit(calendarPopup=True)
        self.day.setDisplayFormat("ddd d MMM yyyy")
        self.slot = QComboBox()
        for key in self.meals.SLOTS:
            self.slot.addItem(_(SLOT_NAMES[key]), key)
        self.ingredients = QPlainTextEdit(placeholderText=_("One ingredient per line"))
        self.ingredients.setFixedHeight(120)
        self.prep = QCheckBox(_("Cook it ahead on"))
        self.prep_day = QDateEdit(calendarPopup=True)
        self.prep_day.setDisplayFormat("ddd d MMM")
        self.prep.toggled.connect(self.prep_day.setEnabled)
        prep_row = QHBoxLayout()
        prep_row.addWidget(self.prep)
        prep_row.addWidget(self.prep_day)
        prep_row.addStretch()
        self.error = label("", "danger")
        form = QFormLayout()
        form.addRow(_("Meal"), self.title)
        form.addRow(_("Day"), self.day)
        form.addRow(_("When"), self.slot)
        form.addRow(_("Ingredients"), self.ingredients)
        form.addRow(_("Meal prep"), prep_row)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        if meal_id:
            delete = buttons.addButton(_("Delete"), QDialogButtonBox.DestructiveRole)
            delete.clicked.connect(self._delete)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.error)
        layout.addWidget(buttons)
        if meal_id:
            m = self.meals.meal(meal_id)
            self.title.setText(m.title)
            day, slot = m.day, m.slot
            self.ingredients.setPlainText(m.ingredients)
            self.prep.setChecked(m.prep_day is not None)
            self.prep_day.setDate(to_qdate(m.prep_day or day - timedelta(days=1)))
        else:
            day = day or date.today()
            self.prep_day.setDate(to_qdate(day - timedelta(days=1)))
        self.day.setDate(to_qdate(day))
        self.slot.setCurrentIndex(max(0, self.slot.findData(slot)))
        self.prep_day.setEnabled(self.prep.isChecked())

    def _save(self):
        data = MealInput(self.day.date().toPython(), self.slot.currentData(), self.title.text(),
                         self.ingredients.toPlainText(), self.prep_day.date().toPython() if self.prep.isChecked() else None)
        try:
            self.meals.save(self.meal_id, data)
        except DomainError as e:
            self.error.setText(_(str(e)))
            return
        self.accept()

    def _delete(self):
        self.meals.delete(self.meal_id)
        self.accept()


class MealsView(Page):
    def __init__(self, services: Services, relay: ChangeRelay, parent=None):
        super().__init__(parent)
        self.services = services
        self.meals = services.meals
        self.start = week_start(services.planner.today())
        self.title.setText(_("Meals"))
        prev_btn = button("", "chevron-left")
        prev_btn.setToolTip(_("Previous week"))
        prev_btn.clicked.connect(lambda: self._move(-7))
        this_btn = button(_("This week"))
        this_btn.clicked.connect(lambda: self._move(None))
        next_btn = button("", "chevron-right")
        next_btn.setToolTip(_("Next week"))
        next_btn.clicked.connect(lambda: self._move(7))
        copy = button(_("Plan next week the same"), "copy")
        copy.clicked.connect(self._copy_week)
        self.add_actions(prev_btn, this_btn, next_btn, copy)

        # week grid: a row per day, a column per slot; each cell = its meals + a "+"
        self.grid_card = Card(padding=12)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(8)
        self.grid.setVerticalSpacing(6)
        self.grid_card.body.addLayout(self.grid)
        self.grid_card.body.addStretch()

        self.prep_card = Card(_("Meal prep this week"))
        self.prep_list = label("", "muted")
        self.prep_list.setWordWrap(True)
        self.prep_list.setTextFormat(Qt.RichText)
        self.prep_card.add(self.prep_list)
        self.shop_card = Card(_("Shopping list"))
        copy_list = button(_("Copy"), "copy")
        copy_list.clicked.connect(self._copy_list)
        self.shop_card.title_row.addWidget(copy_list)
        self.shop = QListWidget(objectName="recent")
        self.shop.itemChanged.connect(self._ticked)
        self.shop_card.add(self.shop, 1)
        side = QWidget()
        side_col = QVBoxLayout(side)
        side_col.setContentsMargins(0, 0, 0, 0)
        side_col.setSpacing(16)
        side_col.addWidget(self.prep_card)
        side_col.addWidget(self.shop_card, 1)

        body = Split("quire-meals")
        body.add(self.grid_card, 3).add(side, size=320)
        self.root.addWidget(body, 1)
        relay.changed.connect(lambda topic: self.refresh() if topic is Topic.MEALS else None)
        self.refresh()

    def _move(self, days: int | None):
        self.start = week_start(self.services.planner.today()) if days is None else self.start + timedelta(days=days)
        self.refresh()

    def _copy_week(self):
        self.meals.copy_week(self.start, self.start + timedelta(days=7))
        self._move(7)

    def _edit(self, meal_id=None, day=None, slot="dinner"):
        if MealDialog(self.services, meal_id, day, slot, self).exec():
            self.refresh()

    def _bought_key(self) -> str:
        return f"meals/bought/{self.start.isoformat()}"

    def _ticked(self, item: QListWidgetItem):
        bought = [self.shop.item(i).data(Qt.UserRole) for i in range(self.shop.count())
                  if self.shop.item(i).checkState() == Qt.Checked]
        QSettings().setValue(self._bought_key(), bought)  # ticks: this computer only, per week

    def _copy_list(self):
        lines = [f"- {self.shop.item(i).data(Qt.UserRole)}" for i in range(self.shop.count())
                 if self.shop.item(i).checkState() != Qt.Checked]
        QGuiApplication.clipboard().setText("\n".join(lines))

    def refresh(self):
        today = self.services.planner.today()
        end = self.start + timedelta(days=6)
        self.subtitle.setText(f"{self.start.day:02d}/{self.start.month:02d} – {end.day:02d}/{end.month:02d}")
        week = self.meals.week(self.start)
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        for col, slot in enumerate(self.meals.SLOTS, start=1):
            head = label(_(SLOT_NAMES[slot]), "muted")
            head.setStyleSheet("font-weight: 700;")
            self.grid.addWidget(head, 0, col)
        for row in range(7):
            day = self.start + timedelta(days=row)
            day_label = QLabel(f"{weekday_short(day)} {day.day}")
            day_label.setStyleSheet("font-weight: 700;" + (" color: palette(highlight);" if day == today else ""))
            self.grid.addWidget(day_label, row + 1, 0)
            for col, slot in enumerate(self.meals.SLOTS, start=1):
                cell = QWidget()
                box = QVBoxLayout(cell)
                box.setContentsMargins(0, 0, 0, 0)
                box.setSpacing(2)
                for m in (x for x in week if x.day == day and x.slot == slot):
                    b = QPushButton(m.title, objectName="chip")
                    b.setToolTip(m.ingredients or m.title)
                    b.setCursor(Qt.PointingHandCursor)
                    b.clicked.connect(lambda _c=False, i=m.id: self._edit(i))
                    box.addWidget(b)
                add = QPushButton("+", objectName="flat")
                add.setToolTip(_("Add a meal"))
                add.setCursor(Qt.PointingHandCursor)
                add.clicked.connect(lambda _c=False, d=day, s=slot: self._edit(None, d, s))
                box.addWidget(add, 0, Qt.AlignLeft)
                self.grid.addWidget(cell, row + 1, col)
        for col in range(1, 5):
            self.grid.setColumnStretch(col, 1)
        # prep: grouped by the day you cook
        prep = sorted((m for m in self.meals.week(self.start - timedelta(days=7)) + week
                       if m.prep_day is not None and self.start - timedelta(days=1) <= m.prep_day <= end),
                      key=lambda m: (m.prep_day, m.day))
        lines, current = [], None
        for m in prep:
            if m.prep_day != current:
                current = m.prep_day
                lines.append(f"<b>{weekday_short(current)} {current.day}</b>")
            lines.append(f"• {m.title} <span style='color:gray'>({weekday_short(m.day)} {m.day.day})</span>")
        self.prep_list.setText("<br>".join(lines) if lines else _("Nothing to cook ahead. Tick “Cook it ahead on” in a meal."))
        # shopping
        bought = set(QSettings().value(self._bought_key(), []) or [])
        self.shop.blockSignals(True)
        self.shop.clear()
        for item, count in self.meals.shopping(self.start):
            row = QListWidgetItem(item + (f"  ×{count}" if count > 1 else ""))
            row.setData(Qt.UserRole, item)
            row.setFlags(row.flags() | Qt.ItemIsUserCheckable)
            row.setCheckState(Qt.Checked if item in bought else Qt.Unchecked)
            self.shop.addItem(row)
        if not self.shop.count():
            empty = QListWidgetItem(_("Add ingredients to your meals and they show up here."))
            empty.setFlags(Qt.NoItemFlags)
            self.shop.addItem(empty)
        self.shop.blockSignals(False)

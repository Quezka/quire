"""The morning / evening digest as text: for the desktop notification and for the Digest button on Today."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout

from ..application.services import Digest
from .formatting import fmt_min
from .i18n import _


def title(d: Digest) -> str:
    return _("Good morning") if d.morning else _("Good evening")


def _join(items: list[str]) -> str:
    """"a", "a and b", "a, b and c" (spoken list)."""
    if len(items) <= 1:
        return "".join(items)
    return _("{first} and {last}").format(first=", ".join(items[:-1]), last=items[-1])


def lines(d: Digest) -> list[str]:
    """The digest as short spoken sentences: read like someone telling you about your day."""
    morning = d.morning
    out = [_("Here's your day.") if morning else _("Here's a look at tomorrow.")]
    timed = list(d.items)
    if not timed and not d.all_day:
        out.append(_("Nothing planned today: the day is yours.") if morning
                   else _("Nothing planned tomorrow: a free day."))
    for t in d.all_day:
        out.append(_("All day long: {title}.").format(title=t))
    if len(timed) == 1:
        m, t = timed[0]
        out.append(_("Just one thing: {title} at {time}.").format(title=t, time=fmt_min(m)))
    elif timed:
        out.append(_("First, at {time}: {title}.").format(time=fmt_min(timed[0][0]), title=timed[0][1]))
        for m, t in timed[1:-1]:
            out.append(_("Then at {time}: {title}.").format(time=fmt_min(m), title=t))
        m, t = timed[-1]
        out.append(_("And last, at {time}: {title}.").format(time=fmt_min(m), title=t))
    if d.more:
        out.append(_("Plus {n} more after that.").format(n=d.more))
    if d.routines:
        out.append(_("Your usual routines too: {list}.").format(
            list=_join([_("{title} at {time}").format(title=t, time=fmt_min(m)) for m, t in d.routines])))
    if d.meals:
        slot = {"breakfast": _("for breakfast"), "lunch": _("for lunch"), "dinner": _("for dinner"), "snack": _("as a snack")}
        out.append(_("To eat: {list}.").format(list=_join([f"{t} {slot.get(s, '')}".strip() for s, t in d.meals])))
    if d.prep:
        out.append(_("Cook ahead today: {list}.").format(list=_join(list(d.prep))))
    if len(d.due) == 1:
        out.append(_("Don't forget: {task}.").format(task=d.due[0]))
    elif d.due:
        out.append(_("Things to get done: {list}.").format(list=_join(list(d.due))))
    if d.overdue == 1:
        out.append(_("One task is running late. Just start it, even for five minutes."))
    elif d.overdue:
        out.append(_("{n} tasks are running late. No pressure: pick one and just start.").format(n=d.overdue))
    if len(d.ideas) == 1:
        out.append(_("You had an idea: {idea}.").format(idea=d.ideas[0]))
    elif d.ideas:
        out.append(_("You had a few ideas: {list}.").format(list=_join(list(d.ideas))))
    if d.idea_back:
        out.append(_("Remember this one? {idea}").format(idea=d.idea_back))
    out.append(_("Have a good day!") if morning else _("Sleep well."))
    return out


class DigestDialog(QDialog):
    """The digest right now, any time of day."""

    def __init__(self, d: Digest, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title(d))
        layout = QVBoxLayout(self)
        for line in lines(d):
            text = QLabel(line, wordWrap=True)
            text.setTextInteractionFlags(Qt.TextSelectableByMouse)
            layout.addWidget(text)
        layout.addStretch(1)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(self.reject)
        layout.addWidget(box)
        self.setMinimumWidth(420)

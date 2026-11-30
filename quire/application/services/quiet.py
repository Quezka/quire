from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from ..dto import ItemKind
from ..ports import Clock, KeyValueStore, QuietSwitch
from .planner import PlannerService

CHECK_DAYS = 1  # look this many days past today for what is coming
QUIET_TAG = "#quiet"  # in an event's title or details: silence just this one (synced with the event, no new field)


def marked_quiet(title: str, details: str) -> bool:
    """`#quiet` as a word in the title or details (same rule as the phone's `Quiet.marked`)."""
    words = (title + " " + details).lower().split()
    return QUIET_TAG in (w.strip(".,;:!?()") for w in words)


def with_quiet_mark(details: str, on: bool) -> str:
    """Details with the `#quiet` mark added (own line at the end) or every one taken out."""
    kept = [line for line in details.splitlines() if line.strip().lower() != QUIET_TAG]
    kept = [" ".join(w for w in line.split(" ") if w.lower() != QUIET_TAG) if QUIET_TAG in line.lower() else line
            for line in kept]
    text = "\n".join(kept).rstrip()
    if on:
        text = (text + "\n" if text else "") + QUIET_TAG
    return text


@dataclass(frozen=True)
class QuietSettings:
    """Silence notifications while these things are on. Milestones and routines have no
    duration, so they never silence anything."""

    enabled: bool = False
    classes: bool = True
    events: bool = True
    shifts: bool = False
    marked_only: bool = False  # events: only those marked #quiet


@dataclass(frozen=True)
class QuietStatus:
    active: bool
    until: datetime | None  # when the current quiet period ends
    next_start: datetime | None  # when the next one begins, if not quiet now


def merge_periods(periods: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    """Sorted, with overlapping or touching periods joined (a shift over midnight is one)."""
    merged: list[tuple[datetime, datetime]] = []
    for start, end in sorted(periods):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def status_at(periods: list[tuple[datetime, datetime]], now: datetime) -> QuietStatus:
    for start, end in merge_periods(periods):
        if start <= now < end:
            return QuietStatus(True, end, None)
    upcoming = [start for start, _end in merge_periods(periods) if start > now]
    return QuietStatus(False, None, min(upcoming) if upcoming else None)


class QuietService:
    """Turns the computer's Do Not Disturb on while a class, event or shift is on, and off
    again afterwards. Only undoes what it did itself."""

    PREFIX = "quiet."

    def __init__(self, planner: PlannerService, settings: KeyValueStore, clock: Clock,
                 switch: QuietSwitch):
        self._planner = planner
        self._settings = settings
        self._clock = clock
        self._switch = switch

    # ---- settings ----

    def settings(self) -> QuietSettings:
        d = QuietSettings()

        def flag(name: str, default: bool) -> bool:
            value = self._settings.get(self.PREFIX + name)
            return default if value is None else value == "1"

        return QuietSettings(flag("enabled", d.enabled), flag("classes", d.classes),
                             flag("events", d.events), flag("shifts", d.shifts),
                             flag("marked_only", d.marked_only))

    def save_settings(self, settings: QuietSettings):
        for name in ("enabled", "classes", "events", "shifts", "marked_only"):
            self._settings.set(self.PREFIX + name, "1" if getattr(settings, name) else "0")
        self.tick()

    def available(self) -> bool:
        return self._switch.available()

    def method(self) -> str:
        return self._switch.name

    # ---- what is quiet when ----

    def _wanted(self, item, settings: QuietSettings) -> bool:
        kind = item.kind
        if kind is ItemKind.CLASS:
            return settings.classes
        if kind is ItemKind.EVENT:
            if marked_quiet(item.title, item.details):
                return True  # marked by hand: always, even with events off
            return settings.events and not settings.marked_only
        if kind in (ItemKind.SHIFT, ItemKind.WEEKLY_SHIFT):
            return settings.shifts
        return False

    def periods(self, now: datetime, settings: QuietSettings | None = None):
        settings = settings or self.settings()
        today = now.date()
        found = []
        for item in self._planner.items_between(today, today + timedelta(days=CHECK_DAYS)):
            if item.is_milestone or item.is_all_day or not self._wanted(item, settings):
                continue
            midnight = datetime.combine(item.day, time())
            found.append((midnight + timedelta(minutes=item.time.start),
                          midnight + timedelta(minutes=item.time.end)))
        return merge_periods(found)

    def status(self) -> QuietStatus:
        settings = self.settings()
        if not settings.enabled:
            return QuietStatus(False, None, None)
        now = self._clock.now()
        return status_at(self.periods(now, settings), now)

    # ---- applying ----

    def tick(self) -> bool:
        """Bring the computer in line with the schedule; true while quiet."""
        want = self.status().active and self._switch.available()
        owned = self._settings.get(self.PREFIX + "applied") == "1"
        if want and not owned:
            # Noted first: if switching fails halfway it is still ours to undo, and it is never switched on
            # twice (the second time would read our own "off" as the way things were, and restore that).
            self._settings.set(self.PREFIX + "applied", "1")
            self._switch.set_quiet(True)
            print("quiet: on", file=sys.stderr, flush=True)
        elif not want and owned:
            self._undo()
        return want

    def _undo(self):
        """Forgotten only once the switch says it worked: otherwise the next tick tries again."""
        try:
            self._switch.set_quiet(False)
        except Exception as e:  # noqa: BLE001 (a command that failed or hung: try again in a moment)
            print("quiet: couldn't switch off:", e, file=sys.stderr, flush=True)
            return
        self._settings.set(self.PREFIX + "applied", None)
        print("quiet: off", file=sys.stderr, flush=True)

    def release(self):
        """Give the notifications back (Quire is closing, or it crashed while quiet)."""
        if self._settings.get(self.PREFIX + "applied") == "1":
            self._undo()

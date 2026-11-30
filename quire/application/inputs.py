"""Request models: what callers hand to use cases to create or change things.

Only the fields a user can edit. The use case loads the stored entity and applies
these, so fields the caller doesn't know about (sync ids, history) survive.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from ..domain import TaskKind


@dataclass(frozen=True)
class SlotInput:
    weekday: int
    start: int
    end: int
    room: str = ""


@dataclass(frozen=True)
class CourseInput:
    name: str
    teacher: str = ""
    room: str = ""
    color: str = "#4f7cff"
    slots: tuple[SlotInput, ...] = ()


@dataclass(frozen=True)
class EventInput:
    day: date
    start: int
    end: int
    title: str
    details: str = ""
    color: str = "#8a8f98"
    milestone: bool = False  # a point in time with no duration; `end` is ignored
    all_day: bool = False  # the whole day; `start` and `end` are ignored


@dataclass(frozen=True)
class SleepInput:
    day: date  # the day you woke up
    asleep: int
    woke: int
    quality: int | None = None
    note: str = ""


@dataclass(frozen=True)
class WaterProfileInput:
    height_cm: float
    weight_kg: float
    glass_ml: int = 250
    remind: bool = True
    start: int = 8 * 60
    end: int = 22 * 60
    manual_goal: int | None = None  # None: from height and weight


@dataclass(frozen=True)
class MedicineInput:
    name: str
    dose: str = ""
    times: tuple[int, ...] = ()
    weekdays: tuple[int, ...] = ()  # none chosen: every day
    active: bool = True
    notes: str = ""


@dataclass(frozen=True)
class RoutineInput:
    title: str
    minute: int
    weekdays: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    color: str = "#f5a524"
    minutes: int = 0  # 0 = a moment


@dataclass(frozen=True)
class TaskInput:
    title: str
    kind: TaskKind = TaskKind.TASK
    course_id: int | None = None
    due: date | None = None
    details: str = ""
    done: bool = False


@dataclass(frozen=True)
class NoteInput:
    body: str
    course_id: int | None = None
    pinned: bool = False
    topic: str = ""
    notebook_id: int | None = None  # instead of a class: one or the other


@dataclass(frozen=True)
class NotebookInput:
    name: str
    color: str = "#8a8f98"


@dataclass(frozen=True)
class JobInput:
    name: str
    color: str = "#0090ff"
    hourly_rate: float | None = None
    deductions: float = 0.0
    pay_mode: str = "hourly"
    monthly_pay: float | None = None
    mensilities: int = 13
    contract_start: date | None = None
    contract_end: date | None = None
    tax_model: str = "flat"
    inps: float = 9.19
    addizionali: float = 0.0
    fixed_term: bool = True
    cuneo: bool = False
    payday: int | None = None  # add the pay to Money by itself on this day of the month
    pays_previous_month: bool = True


@dataclass(frozen=True)
class PatternInput:
    """One weekly shift; `end` at or before `start` means it ends the next day."""

    weekday: int
    start: int
    end: int
    break_minutes: int = 0


@dataclass(frozen=True)
class ShiftInput:
    job_id: int
    day: date
    start: int
    end: int  # at or before `start` means the next day
    break_minutes: int = 0
    notes: str = ""


@dataclass(frozen=True)
class MealInput:
    day: date
    slot: str
    title: str
    ingredients: str = ""
    prep_day: date | None = None

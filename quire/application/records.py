"""Response models: what use cases hand to the outside, instead of domain entities.

Read-only snapshots with the same field names the entities have, so callers can
read them naturally but can't mutate domain state or depend on domain types.
The `*_record` functions map entities to records; only use cases call them.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from ..domain import (
    Absence, AbsenceKind, Book, DocumentKind, Notice, SchoolDocument,
    Course, Event, Grade, Job, Lesson, Note, Notebook, Payslip, Routine, Shift, SleepLog, SleepStats, WaterLog, ShiftPattern, Subject, Task, TaskKind,
    TimeRange, MILESTONE_MINUTES,
)
from ..domain.focus import FocusSettings, Phase


@dataclass(frozen=True)
class TimeSpan:
    start: int  # minutes after midnight
    end: int

    @property
    def duration(self) -> int:
        return self.end - self.start


@dataclass(frozen=True)
class SlotRecord:
    weekday: int
    time: TimeSpan
    room: str = ""


@dataclass(frozen=True)
class CourseRecord:
    id: int
    name: str
    teacher: str
    room: str
    color: str
    slots: tuple[SlotRecord, ...]
    external_id: str | None  # the register subject it's linked to, if any


@dataclass(frozen=True)
class EventRecord:
    id: int
    day: date
    time: TimeSpan
    title: str
    details: str
    color: str

    @property
    def is_milestone(self) -> bool:
        return self.time.duration == MILESTONE_MINUTES

    @property
    def is_all_day(self) -> bool:
        return self.time.duration == 24 * 60


@dataclass(frozen=True)
class RoutineRecord:
    id: int
    title: str
    minute: int
    weekdays: tuple[int, ...]
    color: str
    minutes: int = 0


@dataclass(frozen=True)
class PlanSlot:
    """A suggested block of time for a task (plan my day)."""
    start: int
    end: int
    title: str
    task_id: int | None = None


@dataclass(frozen=True)
class WaterProfile:
    height_cm: float | None
    weight_kg: float | None
    glass_ml: int
    remind: bool
    start: int  # minute of day the reminders begin
    end: int
    manual_goal: int | None = None  # chosen by hand; otherwise it comes from height and weight


@dataclass(frozen=True)
class WaterEntry:
    id: int
    at: int
    ml: int


@dataclass(frozen=True)
class WaterOverview:
    profile: WaterProfile
    goal: int | None  # None until height and weight are set
    drunk: int
    expected: int  # what the pace says you should have had by now
    entries: tuple[WaterEntry, ...]  # today, oldest first
    week: tuple[tuple[date, int], ...]  # the last 7 days, oldest first
    streak: int = 0  # days in a row the goal was reached (today counts once reached)
    average: int = 0  # ml a day over the last 7 days, today left out (it isn't over yet)
    day: date | None = None  # the day `drunk` and `entries` are about
    on_goal: int = 0  # days of `week` that reached the goal


@dataclass(frozen=True)
class MedicineRecord:
    id: int
    name: str
    dose: str
    times: tuple[int, ...]
    weekdays: tuple[int, ...]
    active: bool
    notes: str


@dataclass(frozen=True)
class DoseRecord:
    medicine_id: int
    name: str
    dose: str
    day: date
    planned: int  # minute of the day; -1 for an extra one
    done: bool  # ticked, either way
    taken: bool  # False with `done`: skipped on purpose
    at: int | None
    late: bool


@dataclass(frozen=True)
class MedicineWeek:
    planned: int
    taken: int


@dataclass(frozen=True)
class MealRecord:
    id: int
    day: date
    slot: str  # breakfast | lunch | dinner | snack
    title: str
    ingredients: str
    prep_day: date | None


@dataclass(frozen=True)
class LoginRecord:
    """A saved login from the vault (this device only)."""
    id: str
    title: str
    username: str
    password: str
    url: str
    notes: str
    updated: str


@dataclass(frozen=True)
class IdeaRecord:
    id: int
    text: str
    created: datetime
    done: bool
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class SleepRecord:
    day: date  # the day you woke up
    asleep: int
    woke: int
    minutes: int
    quality: int | None
    note: str


@dataclass(frozen=True)
class SleepOverview:
    """The last nights, the goal and what they add up to."""

    goal_hours: float
    wake_goal: int  # minute of day
    bedtime_goal: int
    nights: tuple[SleepRecord, ...]  # oldest first
    average_minutes: int
    average_bedtime: int | None
    average_wake: int | None
    average_quality: float | None
    enough: int
    shortfall_minutes: int
    bedtime_spread: int = 0
    regularity: str = ""  # "steady", "mixed" or "irregular"
    streak: int = 0
    last_week_average: int | None = None  # the average of the seven nights before these seven
    focus_after_enough: int | None = None  # average focus minutes on days after a night that reached the goal
    focus_after_short: int | None = None  # ... after one that didn't
    asleep_since: int | None = None  # minute of day you said you were going to sleep, while it's unfinished
    days: tuple[tuple[date, SleepRecord | None], ...] = ()  # every day of the period, oldest first
    last_night: SleepRecord | None = None  # the night you woke from today
    bedtime_in: int = 0  # minutes from now until the bedtime goal


@dataclass(frozen=True)
class TaskRecord:
    id: int
    title: str
    kind: TaskKind
    course_id: int | None
    due: date | None
    done: bool
    details: str
    imported: bool  # came from the school register

    def is_overdue(self, today: date) -> bool:
        return not self.done and self.due is not None and self.due < today


@dataclass(frozen=True)
class NoteRecord:
    id: int
    title: str
    body: str
    course_id: int | None
    pinned: bool
    topic: str
    updated: datetime | None
    notebook_id: int | None = None


@dataclass(frozen=True)
class NotebookRecord:
    id: int
    name: str
    color: str
    notes: int  # how many notes are filed in it


@dataclass(frozen=True)
class ImageRecord:
    """A picture in notes: the bytes to show, and whether Ligature can edit it."""

    uid: str
    mime: str
    data: bytes
    diagram: bool = False


@dataclass(frozen=True)
class PatternRecord:
    """One weekly shift of a job's schedule."""

    weekday: int
    start: int
    duration: int
    break_minutes: int
    since: date | None
    until: date | None

    @property
    def end(self) -> int:
        return self.start + self.duration


@dataclass(frozen=True)
class JobRecord:
    id: int
    name: str
    color: str
    hourly_rate: float | None
    deductions: float
    weekly: tuple[PatternRecord, ...]  # the schedule that applies from today on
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
    payday: int | None = None
    pays_previous_month: bool = True


@dataclass(frozen=True)
class PayslipRecord:
    """One month of a job's pay, worked out like a payslip."""

    year: int
    month: int
    gross: float
    extra: float  # tredicesima / quattordicesima inside gross
    contributions: float
    irpef: float
    addizionali: float
    bonus: float
    net: float
    tfr: float


@dataclass(frozen=True)
class ShiftRecord:
    id: int | None  # None for occurrences of a weekly schedule
    job_id: int
    day: date
    start: int
    duration: int
    break_minutes: int
    notes: str
    recurring: bool

    @property
    def end(self) -> int:
        return self.start + self.duration

    @property
    def ends_next_day(self) -> bool:
        return self.end > 24 * 60

    @property
    def paid_minutes(self) -> int:
        return self.duration - self.break_minutes


@dataclass(frozen=True)
class GradeRecord:
    external_id: str
    subject: str
    day: date
    display: str
    value: float | None
    component: str
    period: str
    notes: str
    cancelled: bool
    course_id: int | None

    @property
    def counts(self) -> bool:
        return self.value is not None and not self.cancelled


@dataclass(frozen=True)
class LessonRecord:
    day: date
    subject: str
    topic: str
    teacher: str
    hour: int
    course_id: int | None


@dataclass(frozen=True)
class SubjectRecord:
    external_id: str
    name: str
    teachers: tuple[str, ...]


@dataclass(frozen=True)
class FocusSettingsData:
    """Timer lengths; used both to show the settings and to change them."""

    work_minutes: int = 25
    short_break_minutes: int = 5
    long_break_minutes: int = 15
    rounds: int = 4
    auto_continue: bool = True


@dataclass(frozen=True)
class FocusState:
    phase: Phase
    remaining_seconds: float
    progress: float  # 0..1 through the current phase
    running: bool
    started: bool  # the phase has begun (it may be paused)
    round: int
    rounds: int
    completed: int  # focus sessions finished in this cycle
    block_left_seconds: float | None = None  # a focus block is on: how long it still lasts


@dataclass(frozen=True)
class FocusEvent:
    """A phase just ended."""

    phase: Phase
    next_phase: Phase
    block_done: bool = False  # the whole focus block just ended


@dataclass(frozen=True)
class AbsenceRecord:
    day: date
    kind: AbsenceKind
    hour: int | None  # from the register, or else the one you entered
    justified: bool
    reason: str
    hours_missed: int
    id: str = ""
    hour_is_yours: bool = False  # the register has no hour; `hour` is what you entered

    @property
    def needs_hour(self) -> bool:
        """A late entry or early exit the register gave no hour for."""
        return self.kind in (AbsenceKind.LATE, AbsenceKind.EARLY_EXIT) and (
            self.hour is None or self.hour_is_yours)


@dataclass(frozen=True)
class AttachmentRecord:
    number: int
    file_name: str


@dataclass(frozen=True)
class NoticeRecord:
    id: str
    code: str
    pub_id: str
    title: str
    category: str
    published: date
    valid_until: date | None
    read: bool
    attachments: tuple[AttachmentRecord, ...]


@dataclass(frozen=True)
class BookRecord:
    isbn: str
    title: str
    subject: str
    author: str
    publisher: str
    volume: str
    price: float | None
    to_buy: bool
    owned: bool
    new_adoption: bool


@dataclass(frozen=True)
class DocumentRecord:
    id: str
    title: str
    kind: DocumentKind
    link: str


# ---- mapping (used by the use cases) ------------------------------------------------

def span(time: TimeRange) -> TimeSpan:
    return TimeSpan(time.start, time.end)


def course_record(c: Course) -> CourseRecord:
    return CourseRecord(c.id, c.name, c.teacher, c.room, c.color,
                        tuple(SlotRecord(s.weekday, span(s.time), s.room) for s in c.slots),
                        c.external_id)


def notebook_record(n: Notebook, notes: int = 0) -> NotebookRecord:
    return NotebookRecord(n.id, n.name, n.color, notes)


def event_record(e: Event) -> EventRecord:
    return EventRecord(e.id, e.day, span(e.time), e.title, e.details, e.color)


def sleep_record(s: SleepLog) -> SleepRecord:
    return SleepRecord(s.day, s.asleep, s.woke, s.minutes, s.quality, s.note)


def routine_record(r: Routine) -> RoutineRecord:
    return RoutineRecord(r.id, r.title, r.minute, tuple(r.weekdays), r.color, r.minutes)


def task_record(t: Task) -> TaskRecord:
    return TaskRecord(t.id, t.title, t.kind, t.course_id, t.due, t.done, t.details,
                      t.external_id is not None)


def note_record(n: Note) -> NoteRecord:
    return NoteRecord(n.id, n.title, n.body, n.course_id, n.pinned, n.topic, n.updated,
                      n.notebook_id)


def pattern_record(p: ShiftPattern) -> PatternRecord:
    return PatternRecord(p.weekday, p.start, p.duration, p.break_minutes, p.since, p.until)


def job_record(j: Job, today: date) -> JobRecord:
    return JobRecord(j.id, j.name, j.color, j.hourly_rate, j.deductions,
                     tuple(pattern_record(p) for p in j.active_schedule(today)),
                     j.pay_mode, j.monthly_pay, j.mensilities, j.contract_start,
                     j.contract_end, j.tax_model, j.inps, j.addizionali, j.fixed_term,
                     j.cuneo, j.payday, j.pays_previous_month)


def payslip_record(p: Payslip) -> PayslipRecord:
    return PayslipRecord(p.year, p.month, p.gross, p.extra, p.contributions, p.irpef,
                         p.addizionali, p.bonus, p.net, p.tfr)


def shift_record(s: Shift) -> ShiftRecord:
    return ShiftRecord(s.id, s.job_id, s.day, s.start, s.duration, s.break_minutes, s.notes,
                       s.recurring)


def grade_record(g: Grade) -> GradeRecord:
    return GradeRecord(g.external_id, g.subject, g.day, g.display, g.value, g.component,
                       g.period, g.notes, g.cancelled, g.course_id)


def lesson_record(l: Lesson) -> LessonRecord:
    return LessonRecord(l.day, l.subject, l.topic, l.teacher, l.hour, l.course_id)


def subject_record(s: Subject) -> SubjectRecord:
    return SubjectRecord(s.external_id, s.name, s.teachers)


def focus_settings_data(s: FocusSettings) -> FocusSettingsData:
    return FocusSettingsData(s.work_minutes, s.short_break_minutes, s.long_break_minutes,
                             s.rounds, s.auto_continue)


def absence_record(a: Absence, hours_that_day: int) -> AbsenceRecord:
    return AbsenceRecord(a.day, a.kind, a.known_hour, a.justified, a.reason,
                         a.hours_missed(hours_that_day), a.external_id,
                         a.hour is None and a.own_hour is not None)


def notice_record(n: Notice) -> NoticeRecord:
    return NoticeRecord(n.external_id, n.code, n.pub_id, n.title, n.category, n.published,
                        n.valid_until, n.read,
                        tuple(AttachmentRecord(a.number, a.file_name) for a in n.attachments))


def book_record(b: Book) -> BookRecord:
    return BookRecord(b.isbn, b.title, b.subject, b.author, b.publisher, b.volume, b.price,
                      b.to_buy, b.owned, b.new_adoption)


def document_record(d: SchoolDocument) -> DocumentRecord:
    return DocumentRecord(d.external_id, d.title, d.kind, d.link)

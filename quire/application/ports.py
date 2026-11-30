"""Interfaces the application needs from the outside world.

Infrastructure provides the implementations; the application only ever
depends on these protocols.
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Protocol

from dataclasses import dataclass

from ..domain.ideas import Idea
from ..domain.medicine import DoseLog, Medicine
from ..domain import (
    Absence, Book, Course, Event, FocusSession, Grade, Job, Lesson, Note, Notebook, NoteImage, Notice, Routine, SleepLog, WaterLog,
    SchoolDocument,
    Shift, Subject, Task, TaskKind,
)


class CourseRepository(Protocol):
    def list(self) -> list[Course]: ...
    def get(self, course_id: int) -> Course | None: ...
    def add(self, course: Course) -> int: ...
    def update(self, course: Course) -> None: ...
    def delete(self, course_id: int) -> None: ...
    def merge_into(self, source_id: int, target_id: int) -> None:
        """Move every task, note, grade and lesson of `source` to `target`, then delete it."""
        ...


class EventRepository(Protocol):
    def between(self, first: date, last: date) -> list[Event]: ...
    def get(self, event_id: int) -> Event | None: ...
    def add(self, event: Event) -> int: ...
    def update(self, event: Event) -> None: ...
    def delete(self, event_id: int) -> None: ...


class SleepRepository(Protocol):
    def get(self, day: date) -> SleepLog | None: ...
    def between(self, first: date, last: date) -> list[SleepLog]: ...
    def put(self, log: SleepLog) -> None: ...
    def delete(self, day: date) -> None: ...
    # "going to bed" time, shared by every device (sync kind `sleep_state`)
    def pending(self) -> datetime | None: ...
    def set_pending(self, since: datetime | None) -> None: ...


class WaterRepository(Protocol):
    def between(self, first: date, last: date) -> list[WaterLog]: ...
    def add(self, log: WaterLog) -> int: ...
    def delete(self, log_id: int) -> None: ...


class SystemCalendar(Protocol):
    """The computer's own calendar app."""

    def can_subscribe(self) -> bool: ...
    def publish(self, text: str) -> None: ...
    def connect(self) -> None: ...
    def disconnect(self) -> None: ...
    def open(self) -> None: ...


class MedicineRepository(Protocol):
    def all(self) -> list[Medicine]: ...
    def get(self, medicine_id: int) -> Medicine | None: ...
    def add(self, medicine: Medicine) -> int: ...
    def update(self, medicine: Medicine) -> None: ...
    def delete(self, medicine_id: int) -> None: ...
    def logs_between(self, first: date, last: date) -> list[DoseLog]: ...
    def add_log(self, log: DoseLog) -> int: ...
    def delete_log(self, log_id: int) -> None: ...


class IdeaRepository(Protocol):
    def list(self) -> list[Idea]: ...
    def get(self, idea_id: int) -> Idea | None: ...
    def add(self, idea: Idea) -> int: ...
    def update(self, idea: Idea) -> None: ...
    def delete(self, idea_id: int) -> None: ...


class QuietSwitch(Protocol):
    """Turns the computer's Do Not Disturb on and off."""

    name: str  # the desktop it works on, for the settings text

    def available(self) -> bool: ...
    def set_quiet(self, on: bool) -> None: ...


class RoutineRepository(Protocol):
    def list(self) -> list[Routine]: ...
    def get(self, routine_id: int) -> Routine | None: ...
    def add(self, routine: Routine) -> int: ...
    def update(self, routine: Routine) -> None: ...
    def delete(self, routine_id: int) -> None: ...


class JobRepository(Protocol):
    """Jobs are loaded and saved together with their weekly schedule."""

    def list(self) -> list[Job]: ...
    def get(self, job_id: int) -> Job | None: ...
    def add(self, job: Job) -> int: ...
    def update(self, job: Job) -> None: ...
    def delete(self, job_id: int) -> None: ...


class ShiftRepository(Protocol):
    def starting_between(self, first: date, last: date) -> list[Shift]: ...
    def skipped(self, first: date, last: date) -> set[tuple[int, date, int]]:
        """Weekly-schedule occurrences the user skipped, as (job id, day, start)."""
        ...
    def skip(self, job_id: int, day: date, start: int) -> None: ...
    def get(self, shift_id: int) -> Shift | None: ...
    def add(self, shift: Shift) -> int: ...
    def update(self, shift: Shift) -> None: ...
    def delete(self, shift_id: int) -> None: ...


class TaskRepository(Protocol):
    def list(self, include_done: bool = True, course_id: int | None = None) -> list[Task]: ...
    def by_external_prefix(self, prefix: str) -> list[Task]: ...
    def due_on(self, day: date) -> list[Task]: ...
    def open_due_before(self, day: date) -> list[Task]: ...
    def get(self, task_id: int) -> Task | None: ...
    def add(self, task: Task) -> int: ...
    def update(self, task: Task) -> None: ...
    def delete(self, task_id: int) -> None: ...


class NotebookRepository(Protocol):
    def list(self) -> list[Notebook]: ...
    def get(self, notebook_id: int) -> Notebook | None: ...
    def add(self, notebook: Notebook) -> int: ...
    def update(self, notebook: Notebook) -> None: ...
    def delete(self, notebook_id: int) -> None:
        """Its notes stay, filed nowhere."""
        ...
    def note_count(self, notebook_id: int) -> int: ...


class NoteRepository(Protocol):
    def search(self, text: str = "", course_id: int | None = None,
               notebook_id: int | None = None) -> list[Note]: ...
    def find_by_title(self, title: str, course_id: int | None) -> Note | None: ...
    def topics(self, course_id: int | None, notebook_id: int | None = None) -> list[str]: ...
    def rename_topic(self, course_id: int | None, old: str, new: str,
                     notebook_id: int | None = None) -> int: ...
    def get(self, note_id: int) -> Note | None: ...
    def add(self, note: Note) -> int: ...
    def update(self, note: Note) -> None: ...
    def delete(self, note_id: int) -> None: ...


class ImageRepository(Protocol):
    """Pictures shown in notes."""

    def get(self, uid: str) -> NoteImage | None: ...
    def add(self, image: NoteImage) -> int: ...
    def replace(self, uid: str, mime: str, data: bytes) -> None: ...


class DiagramEditor(Protocol):
    """Ligature, the diagram app, for editing a diagram picture from a note."""

    def available(self) -> bool: ...
    def is_diagram(self, data: bytes) -> bool:
        """Whether the picture has a Ligature diagram inside it."""
        ...
    def open(self, name: str, data: bytes) -> str:
        """Put the picture in a file, open it in Ligature, and return the file's path.
        Ligature saves back into that file."""
        ...
    def read(self, path: str) -> bytes | None: ...


class JournalRepository(Protocol):
    def get(self, day: date) -> str: ...
    def put(self, day: date, body: str) -> None: ...


class Storage(Protocol):
    @property
    def location(self) -> Path: ...
    def backup_to(self, dest: Path) -> None: ...


class Clock(Protocol):
    def today(self) -> date: ...
    def now(self) -> datetime: ...


class FocusLogRepository(Protocol):
    def add(self, session: FocusSession) -> None: ...
    def between(self, first: date, last: date) -> list[FocusSession]: ...
    def recent_labels(self, limit: int) -> list[str]:
        """Ad-hoc projects (sessions without a task), most recently used first."""
        ...


class KeyValueStore(Protocol):
    """Small persistent settings, e.g. when the last sync happened."""

    def get(self, key: str) -> str | None: ...
    def set(self, key: str, value: str | None) -> None: ...


class SchoolRecordRepository(Protocol):
    """Grades and lesson topics mirrored from the school register."""

    def grades(self) -> list[Grade]: ...
    def replace_grades(self, grades: list[Grade]) -> None: ...
    def lessons_between(self, first: date, last: date) -> list[Lesson]: ...
    def replace_lessons(self, first: date, last: date, lessons: list[Lesson]) -> None: ...
    def subjects(self) -> list[Subject]: ...
    def replace_subjects(self, subjects: list[Subject]) -> None: ...
    def absences(self) -> list[Absence]: ...
    def replace_absences(self, absences: list[Absence]) -> None: ...
    def notices(self) -> list[Notice]: ...
    def replace_notices(self, notices: list[Notice]) -> None: ...
    def set_notice_read(self, external_id: str) -> None: ...
    def books(self) -> list[Book]: ...
    def replace_books(self, books: list[Book]) -> None: ...
    def documents(self) -> list[SchoolDocument]: ...
    def replace_documents(self, documents: list[SchoolDocument]) -> None: ...
    def school_days(self) -> list[date]:
        """Days with lessons this school year, from the register's calendar."""
        ...
    def replace_school_days(self, days: list[date]) -> None: ...


# ---- school register (e.g. Classeviva) ----------------------------------------

@dataclass(frozen=True)
class Credentials:
    username: str
    password: str


class CredentialStore(Protocol):
    """Somewhere safe to keep the register password (e.g. the OS keyring)."""

    def load(self) -> Credentials | None: ...
    def save(self, credentials: Credentials) -> None: ...
    def clear(self) -> None: ...


@dataclass(frozen=True)
class RemoteSubject:
    id: str
    name: str
    teachers: tuple[str, ...] = ()


@dataclass(frozen=True)
class RemoteAssignment:
    """Homework, a test or a note a teacher put on the register's agenda."""

    id: str
    day: date
    kind: TaskKind
    text: str
    subject_id: str | None = None
    subject_name: str = ""
    author: str = ""
    # Where it came from. The "agenda" feed is complete for the dates asked for, so
    # anything missing from it was deleted; the "homework" feed only lists current
    # items, so missing ones are kept.
    feed: str = "agenda"
    done: bool = False  # already marked done on the register


@dataclass(frozen=True)
class RemoteGrade:
    id: str
    day: date
    subject_id: str | None
    subject_name: str
    display: str
    value: float | None
    component: str = ""
    period: str = ""
    notes: str = ""
    cancelled: bool = False


@dataclass(frozen=True)
class RemoteLesson:
    id: str
    day: date
    subject_id: str | None
    subject_name: str
    topic: str
    teacher: str = ""
    hour: int = 0


@dataclass(frozen=True)
class RegisterAccount:
    student_name: str


@dataclass(frozen=True)
class RegisterSnapshot:
    """Everything fetched in one sync, before it touches local storage.

    A part that couldn't be fetched is None (not empty), so applying the snapshot
    leaves the local copy of that part alone; `problems` says what went wrong.
    """

    account: RegisterAccount
    subjects: tuple[RemoteSubject, ...] | None = ()
    assignments: tuple[RemoteAssignment, ...] | None = ()
    homework: tuple[RemoteAssignment, ...] | None = ()
    grades: tuple[RemoteGrade, ...] | None = ()
    lessons: tuple[RemoteLesson, ...] | None = ()
    assignment_window: tuple[date, date] | None = None
    lesson_window: tuple[date, date] | None = None
    absences: tuple[Absence, ...] | None = ()
    notices: tuple[Notice, ...] | None = ()
    books: tuple[Book, ...] | None = ()
    documents: tuple[SchoolDocument, ...] | None = ()
    school_days: tuple[date, ...] | None = ()
    problems: tuple[str, ...] = ()


class SchoolRegister(Protocol):
    """A school's electronic register. Implementations do network I/O only."""

    name: str  # shown to the user, e.g. "Classeviva"

    def login(self, credentials: Credentials) -> RegisterAccount: ...
    def subjects(self) -> list[RemoteSubject]: ...
    def assignments(self, first: date, last: date) -> list[RemoteAssignment]: ...
    def homework(self) -> list[RemoteAssignment]:
        """Homework set through the register's homework feature, if it has one."""
        ...
    def grades(self) -> list[RemoteGrade]: ...
    def lessons(self, first: date, last: date) -> list[RemoteLesson]: ...
    def absences(self) -> list[Absence]:
        """Absences, late entries and early exits this school year."""
        ...
    def notices(self) -> list[Notice]: ...
    def open_notice(self, notice: Notice) -> str:
        """Open the notice as the register's own app does, which also marks it read there;
        returns its text ("" when it has none, e.g. it is all in the attachments)."""
        ...
    def notice_attachment(self, notice: Notice, number: int) -> bytes: ...
    def books(self) -> list[Book]: ...
    def documents(self) -> list[SchoolDocument]: ...
    def document_file(self, document: SchoolDocument) -> bytes: ...
    def school_days(self) -> list[date]: ...


# ---- sync between devices -------------------------------------------------------

@dataclass(frozen=True)
class SyncRecord:
    """One synced thing (a course with its class times, a task, a note, …) in a form every
    device understands: stable ids instead of local row numbers.

    `modified` is an ISO-8601 UTC time with milliseconds; the newer change wins.
    """

    kind: str  # "course", "event", "routine", "task", "note", "journal", "job", "shift", "focus"
    uid: str
    modified: str
    deleted: bool = False
    data: dict | None = None

    @property
    def key(self) -> tuple[str, str]:
        return self.kind, self.uid


class SyncStore(Protocol):
    """This device's side of sync: what changed here, and applying what changed elsewhere."""

    def outgoing(self) -> list[SyncRecord]:
        """Every record changed (or deleted) here since it was last sent."""
        ...

    def apply(self, records: list[SyncRecord]) -> set[tuple[str, str]]:
        """Take in records from other devices where they're newer than ours; returns the
        (kind, uid) of those applied. Records whose parent hasn't arrived yet wait for the
        next sync."""
        ...

    def mark_sent(self, records: list[SyncRecord]) -> None:
        """They reached the cloud: stop sending them, unless they changed again since."""
        ...

    def pending(self) -> int: ...

    def clear_all(self) -> None:
        """Delete every synced record here without sending deletions (to take the cloud's copy)."""
        ...

    def mark_all_dirty(self) -> None:
        """Send everything again at the next sync (e.g. after moving to another backend). Safe:
        the receiving side keeps the newest version of each record."""
        ...


FIREBASE, SERVER = "firebase", "server"


@dataclass(frozen=True)
class CloudConfig:
    """Where to sync. For Firebase, `project_id` and `api_key` are the project's; for a Quire
    server, `project_id` is the server's address and `api_key` is unused."""

    project_id: str
    api_key: str
    backend: str = FIREBASE


@dataclass(frozen=True)
class CloudSession:
    user_id: str
    email: str
    token: str  # short-lived
    refresh_token: str  # long-lived; kept in the keyring


class CloudBackend(Protocol):
    """A cloud database with accounts (e.g. Firebase). Network only: safe on a worker thread."""

    def sign_up(self, config: CloudConfig, email: str, password: str,
                invite: str = "") -> CloudSession:
        """`invite` is the code a Quire server may ask for; Firebase ignores it."""
        ...

    def sign_in(self, config: CloudConfig, email: str, password: str) -> CloudSession: ...
    def refresh(self, config: CloudConfig, refresh_token: str) -> CloudSession: ...

    def pull(self, config: CloudConfig, session: CloudSession,
             cursor: str | None) -> tuple[list[SyncRecord], str | None]:
        """Records that reached the cloud after `cursor` (None: all), and the new cursor."""
        ...

    def push(self, config: CloudConfig, session: CloudSession,
             records: list[SyncRecord]) -> None: ...


# ---- updates ------------------------------------------------------------------------

@dataclass(frozen=True)
class ReleaseAsset:
    name: str
    url: str
    size: int
    sha256: str | None = None  # published checksum, when the host provides one


@dataclass(frozen=True)
class ReleaseInfo:
    version: str  # e.g. "0.12.0"
    notes: str  # Markdown
    page_url: str
    assets: tuple[ReleaseAsset, ...]


class ReleaseFeed(Protocol):
    """Where new versions are published (e.g. GitHub releases). Network only."""

    def latest(self) -> ReleaseInfo | None: ...

    def download(self, asset: ReleaseAsset, progress) -> str:
        """Fetch the file, check its size and checksum, and return its local path.
        `progress(done_bytes, total_bytes)` is called as it goes."""
        ...


class UpdateInstaller(Protocol):
    """Installs a downloaded release on this platform."""

    def supported(self) -> bool:
        """False when this copy can't update itself (e.g. running from source)."""
        ...

    def pick(self, assets: tuple[ReleaseAsset, ...]) -> ReleaseAsset | None: ...

    def install(self, path: str) -> bool:
        """Install it. True: the installer took over and the app must quit now (it will be
        started again). False: installed, restart the app to use the new version."""
        ...


# ---- starting with the system ---------------------------------------------------------

class LoginItem(Protocol):
    """Starting the app when the user logs in (an autostart entry, a Run key, …)."""

    def supported(self) -> bool: ...
    def enabled(self) -> bool: ...
    def set_enabled(self, on: bool) -> None:
        """Raises OSError if the system refused."""
        ...


class VaultFile(Protocol):
    """Where the encrypted vault lives (a file beside the database; never synced)."""

    def read(self) -> bytes | None: ...

    def write(self, data: bytes) -> None: ...


class VaultCrypto(Protocol):
    """Key from the master password (slow on purpose) and authenticated encryption.
    `open` raises ValueError when the key is wrong or the data was changed."""

    def new_salt(self, size: int) -> bytes: ...

    def derive(self, master: str, salt: bytes) -> bytes: ...

    def seal(self, key: bytes, plain: bytes) -> bytes: ...

    def open(self, key: bytes, sealed: bytes) -> bytes: ...

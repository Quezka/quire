"""Composition root: the only module that knows every layer and wires them together."""
from __future__ import annotations

from pathlib import Path

from .application.bus import ChangeBus
from . import HOMEPAGE, __version__
from .application.ports import (
    CloudBackend, DiagramEditor, Clock, CredentialStore, LoginItem, QuietSwitch, ReleaseFeed, SchoolRegister,
    UpdateInstaller,
)
from .application.services import (
    CalendarService, DigestService, FocusService, IdeaService, MedicineService, QuietService, SleepService, WaterService, NoteService, PlannerService, ReminderService, SchoolRecordsService,
    SchoolSyncService, Services, StartupService, SyncService, TaskService, TimetableService,
    MealService, UpdateService, VaultService, WorkService,
)
from .infrastructure.classeviva import ClassevivaRegister
from .infrastructure.clock import SystemClock
from .infrastructure.credentials import KeyringCredentialStore
from .infrastructure.cloud import RoutingCloud
from .infrastructure.ligature import LigatureApp
from .infrastructure.login_item import platform_login_item
from .infrastructure.system_calendar import platform_calendar
from .infrastructure.quiet import platform_quiet
from .infrastructure.repositories import (
    SqliteCourseRepository, SqliteEventRepository, SqliteRoutineRepository, SqliteSleepRepository, SqliteWaterRepository, SqliteMedicineRepository, SqliteIdeaRepository, SqliteFocusLogRepository, SqliteJobRepository,
    SqliteJournalRepository,
    SqliteImageRepository, SqliteKeyValueStore, SqliteNotebookRepository, SqliteNoteRepository, SqliteSchoolRecordRepository,
    SqliteShiftRepository, SqliteTaskRepository,
    SqliteMealRepository,
)
from .infrastructure.sqlite import SqliteDatabase
from .infrastructure.sync_store import SqliteSyncStore
from .infrastructure.updates import GitHubReleaseFeed, platform_installer
from .infrastructure.vault import MemoryVaultFile, ScryptAesGcm, VaultFileOnDisk


def build_services(db_path: str | Path, clock: Clock | None = None,
                   register: SchoolRegister | None = None,
                   credentials: CredentialStore | None = None,
                   cloud: CloudBackend | None = None,
                   sync_secrets: CredentialStore | None = None,
                   releases: ReleaseFeed | None = None,
                   installer: UpdateInstaller | None = None,
                   login_item: LoginItem | None = None,
                   diagrams: DiagramEditor | None = None,
                   quiet: QuietSwitch | None = None,
                   calendar=None,
                   vault=None,
                   ) -> tuple[Services, SqliteDatabase]:
    db = SqliteDatabase(db_path)
    clock = clock or SystemClock()
    bus = ChangeBus()
    courses = SqliteCourseRepository(db)
    events = SqliteEventRepository(db)
    tasks = SqliteTaskRepository(db)
    notes = SqliteNoteRepository(db)
    notebooks = SqliteNotebookRepository(db)
    images = SqliteImageRepository(db)
    journal = SqliteJournalRepository(db)
    jobs = SqliteJobRepository(db)
    shifts = SqliteShiftRepository(db)
    settings = SqliteKeyValueStore(db)
    records = SqliteSchoolRecordRepository(db)
    register = register or ClassevivaRegister()
    planner = PlannerService(courses, events, tasks, journal, clock, bus, jobs, shifts,
                              SqliteRoutineRepository(db))
    tasks_service = TaskService(tasks, courses, clock, bus)
    notes_service = NoteService(notes, courses, clock, bus, images, diagrams or LigatureApp(), notebooks)
    ideas = IdeaService(SqliteIdeaRepository(db), clock, bus, tasks_service, notes_service, settings)
    meals = MealService(SqliteMealRepository(db), clock, bus)
    services = Services(
        timetable=TimetableService(courses, bus),
        planner=planner,
        tasks=tasks_service,
        notes=notes_service,
        school=SchoolRecordsService(courses, tasks, records, clock, register.name.lower()),
        school_sync=SchoolSyncService(register, credentials or KeyringCredentialStore(),
                                      courses, tasks, records, settings, clock, bus),
        work=WorkService(jobs, shifts, clock, bus),
        focus=FocusService(SqliteFocusLogRepository(db), settings, tasks, courses, clock, bus, events),
        sleep=SleepService(SqliteSleepRepository(db), settings, clock, bus,
                           SqliteFocusLogRepository(db)),
        water=WaterService(SqliteWaterRepository(db), settings, clock, bus),
        medicine=MedicineService(SqliteMedicineRepository(db), clock, bus),
        ideas=ideas,
        digest=DigestService(planner, tasks_service, ideas, settings, clock, meals),
        calendar=CalendarService(planner, tasks_service, calendar or platform_calendar(), settings, clock),
        quiet=QuietService(planner, settings, clock, quiet or platform_quiet()),
        reminders=ReminderService(planner, settings, clock),
        sync=SyncService(SqliteSyncStore(db), cloud or RoutingCloud(),
                         sync_secrets or KeyringCredentialStore("sync"), settings, clock, bus),
        updates=UpdateService(
            releases or GitHubReleaseFeed(HOMEPAGE.removeprefix("https://github.com/"),
                                          __version__),
            installer or platform_installer(), settings, clock, __version__),
        startup=StartupService(login_item or platform_login_item(), settings),
        meals=meals,
        vault=VaultService(vault or (MemoryVaultFile() if str(db_path) == ":memory:" else
                                     VaultFileOnDisk(Path(db_path).with_suffix(".vault"))), ScryptAesGcm(), clock),
        storage=db,
        bus=bus,
    )
    return services, db

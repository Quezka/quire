from __future__ import annotations

from dataclasses import dataclass

from ..bus import ChangeBus
from ..ports import Storage
from .focus import FocusService, FocusStats
from .ideas import IdeaService
from .digest import Digest, DigestService
from .quiet import QuietService, QuietSettings
from .sleep import SleepService
from .calendar import CalendarService
from .medicine import MedicineService
from .water import WaterService
from .notes import NoteService
from .planner import PlannerService
from .reminders import Reminder, ReminderService, ReminderSettings
from .school import SchoolSyncService
from .school_records import SchoolRecordsService
from .startup import StartupService
from .sync import SyncResult, SyncService, SyncStatus
from .tasks import TaskService
from .timetable import TimetableService
from .updates import AvailableUpdate, UpdateService
from .vault import VaultService
from .meals import MealService
from .work import WorkService


@dataclass(frozen=True)
class Services:
    """Everything the presentation layer is allowed to talk to."""

    timetable: TimetableService
    planner: PlannerService
    tasks: TaskService
    notes: NoteService
    school: SchoolRecordsService  # grades, homework, lessons: what's been synced
    school_sync: SchoolSyncService  # the register account and syncing
    work: WorkService
    focus: FocusService
    sleep: SleepService
    water: WaterService
    medicine: MedicineService
    ideas: IdeaService  # quick ideas, looked at again in the digest
    digest: DigestService  # morning and evening summary
    calendar: CalendarService
    quiet: QuietService  # Do Not Disturb while things are on
    reminders: ReminderService
    sync: SyncService  # between your devices, through a cloud account
    updates: UpdateService  # new versions of Quire itself
    startup: StartupService  # background running and starting at login
    vault: VaultService  # saved passwords, this device only
    meals: MealService  # meal plan, prep and shopping list (synced)
    storage: Storage
    bus: ChangeBus


__all__ = ["Services", "FocusService", "FocusStats", "NoteService", "PlannerService", "Reminder", "ReminderService", "ReminderSettings", "SchoolRecordsService", "QuietService", "QuietSettings", "SchoolSyncService", "SleepService", "WaterService", "StartupService", "SyncResult", "SyncService", "SyncStatus", "TaskService",
           "TimetableService", "AvailableUpdate", "UpdateService", "WorkService"]

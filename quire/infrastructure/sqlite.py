"""SQLite connection, schema and backup."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 22

SCHEMA = """
CREATE TABLE IF NOT EXISTS courses (
    id       INTEGER PRIMARY KEY,
    name     TEXT NOT NULL,
    teacher  TEXT NOT NULL DEFAULT '',
    room     TEXT NOT NULL DEFAULT '',
    color    TEXT NOT NULL DEFAULT '#4f7cff',
    external_id TEXT
);
CREATE TABLE IF NOT EXISTS class_slots (
    id        INTEGER PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    weekday   INTEGER NOT NULL,
    start_min INTEGER NOT NULL,
    end_min   INTEGER NOT NULL,
    room      TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS events (
    id        INTEGER PRIMARY KEY,
    day       TEXT NOT NULL,
    start_min INTEGER NOT NULL,
    end_min   INTEGER NOT NULL,
    title     TEXT NOT NULL,
    details   TEXT NOT NULL DEFAULT '',
    color     TEXT NOT NULL DEFAULT '#8a8f98'
);
CREATE TABLE IF NOT EXISTS routines (
    id        INTEGER PRIMARY KEY,
    title     TEXT NOT NULL,
    start_min INTEGER NOT NULL,
    weekdays  TEXT NOT NULL DEFAULT '0,1,2,3,4,5,6',
    color     TEXT NOT NULL DEFAULT '#f5a524',
    minutes   INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS tasks (
    id        INTEGER PRIMARY KEY,
    title     TEXT NOT NULL,
    kind      TEXT NOT NULL DEFAULT 'task',
    course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
    due       TEXT,
    done      INTEGER NOT NULL DEFAULT 0,
    details   TEXT NOT NULL DEFAULT '',
    external_id TEXT
);
CREATE TABLE IF NOT EXISTS notebooks (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL,
    color TEXT NOT NULL DEFAULT '#8a8f98'
);
CREATE TABLE IF NOT EXISTS notes (
    id        INTEGER PRIMARY KEY,
    title     TEXT NOT NULL DEFAULT 'Untitled',
    body      TEXT NOT NULL DEFAULT '',
    course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
    pinned    INTEGER NOT NULL DEFAULT 0,
    updated   TEXT NOT NULL,
    topic     TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS note_images (
    id    INTEGER PRIMARY KEY,
    uid   TEXT,
    mime  TEXT NOT NULL,
    data  BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS journal (
    day  TEXT PRIMARY KEY,
    body TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS sleep_logs (
    day     TEXT PRIMARY KEY,
    asleep  INTEGER NOT NULL,
    woke    INTEGER NOT NULL,
    quality INTEGER,
    note    TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS sleep_state (
    id    INTEGER PRIMARY KEY CHECK (id = 1),
    since TEXT
);
CREATE TABLE IF NOT EXISTS water_logs (
    id     INTEGER PRIMARY KEY,
    day    TEXT NOT NULL,
    at_min INTEGER NOT NULL,
    ml     INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_water_day ON water_logs(day);
CREATE TABLE IF NOT EXISTS medicines (
    id       INTEGER PRIMARY KEY,
    name     TEXT NOT NULL,
    dose     TEXT NOT NULL DEFAULT '',
    times    TEXT NOT NULL DEFAULT '',
    weekdays TEXT NOT NULL DEFAULT '',
    active   INTEGER NOT NULL DEFAULT 1,
    notes    TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS medicine_doses (
    id          INTEGER PRIMARY KEY,
    medicine_id INTEGER NOT NULL REFERENCES medicines(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,
    planned     INTEGER NOT NULL,
    taken       INTEGER NOT NULL DEFAULT 1,
    at_min      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_dose_day ON medicine_doses(day);
CREATE TABLE IF NOT EXISTS meals (
    id          INTEGER PRIMARY KEY,
    day         TEXT NOT NULL,
    slot        TEXT NOT NULL,
    title       TEXT NOT NULL,
    ingredients TEXT NOT NULL DEFAULT '',
    prep_day    TEXT
);
CREATE INDEX IF NOT EXISTS idx_meals_day ON meals(day);
CREATE TABLE IF NOT EXISTS ideas (
    id      INTEGER PRIMARY KEY,
    text    TEXT NOT NULL,
    created TEXT NOT NULL,
    done    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS transactions (
    id       INTEGER PRIMARY KEY,
    day      TEXT NOT NULL,
    cents    INTEGER NOT NULL,
    income   INTEGER NOT NULL DEFAULT 0,
    category TEXT NOT NULL DEFAULT '',
    note     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_transaction_day ON transactions(day);
CREATE TABLE IF NOT EXISTS grades (
    external_id TEXT PRIMARY KEY,
    subject     TEXT NOT NULL,
    day         TEXT NOT NULL,
    display     TEXT NOT NULL,
    value       REAL,
    component   TEXT NOT NULL DEFAULT '',
    period      TEXT NOT NULL DEFAULT '',
    notes       TEXT NOT NULL DEFAULT '',
    cancelled   INTEGER NOT NULL DEFAULT 0,
    course_id   INTEGER REFERENCES courses(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS lessons (
    external_id TEXT PRIMARY KEY,
    day         TEXT NOT NULL,
    subject     TEXT NOT NULL,
    topic       TEXT NOT NULL DEFAULT '',
    teacher     TEXT NOT NULL DEFAULT '',
    hour        INTEGER NOT NULL DEFAULT 0,
    course_id   INTEGER REFERENCES courses(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS register_subjects (
    external_id TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    teachers    TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS jobs (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    color       TEXT NOT NULL DEFAULT '#0090ff',
    hourly_rate REAL,
    deductions  REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS shifts (
    id            INTEGER PRIMARY KEY,
    job_id        INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    day           TEXT NOT NULL,
    start_min     INTEGER NOT NULL,
    duration_min  INTEGER NOT NULL,
    break_min     INTEGER NOT NULL DEFAULT 0,
    notes         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_shifts_day ON shifts(day);
CREATE TABLE IF NOT EXISTS shift_patterns (
    id           INTEGER PRIMARY KEY,
    job_id       INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    weekday      INTEGER NOT NULL,
    start_min    INTEGER NOT NULL,
    duration_min INTEGER NOT NULL,
    break_min    INTEGER NOT NULL DEFAULT 0,
    since        TEXT,
    until        TEXT
);
CREATE TABLE IF NOT EXISTS shift_skips (
    job_id    INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    day       TEXT NOT NULL,
    start_min INTEGER NOT NULL,
    PRIMARY KEY (job_id, day, start_min)
);
CREATE TABLE IF NOT EXISTS focus_sessions (
    id       INTEGER PRIMARY KEY,
    started  TEXT NOT NULL,
    minutes  INTEGER NOT NULL,
    task_id  INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
    label    TEXT NOT NULL DEFAULT '',
    complete INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_focus_started ON focus_sessions(started);
CREATE TABLE IF NOT EXISTS register_items (
    kind        TEXT NOT NULL,      -- 'absence', 'notice', 'book', 'document'
    external_id TEXT NOT NULL,
    day         TEXT,
    data        TEXT NOT NULL,      -- JSON
    PRIMARY KEY (kind, external_id)
);
CREATE TABLE IF NOT EXISTS school_days (day TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_day ON events(day);
CREATE INDEX IF NOT EXISTS idx_lessons_day ON lessons(day);
CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(due);
"""


class SqliteDatabase:
    """Owns the connection. Also implements the application's Storage port."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._migrate()

    def _migrate(self):
        """Create missing tables and bring older databases up to SCHEMA_VERSION."""
        self.conn.executescript(SCHEMA)
        # v2: sync ids for records imported from a school register.
        self._add_column("courses", "external_id", "TEXT")
        self._add_column("tasks", "external_id", "TEXT")
        # v4 (register_subjects), v5 (jobs, shifts), v6 (shift_patterns, shift_skips),
        # v7 (focus_sessions), v10 (register_items, school_days), v12 (note_images) and
        # v13 (notebooks)
        # add tables, which SCHEMA creates.
        # v6: share of pay withheld for tax per job.
        self._add_column("jobs", "deductions", "REAL NOT NULL DEFAULT 0")
        # v8: what a focus session was spent on (task title or ad-hoc project).
        self._add_column("focus_sessions", "label", "TEXT NOT NULL DEFAULT ''")
        # v11: focus sessions cut short (skipped or reset) are logged as not complete.
        self._add_column("focus_sessions", "complete", "INTEGER NOT NULL DEFAULT 1")
        # v3: topics group notes within a course.
        self._add_column("notes", "topic", "TEXT NOT NULL DEFAULT ''")
        # v13: notebooks, groups of notes that aren't classes (table made by SCHEMA).
        self._add_column("notes", "notebook_id",
                         "INTEGER REFERENCES notebooks(id) ON DELETE SET NULL")
        # v14: monthly pay, contract dates and the Italian tax model per job.
        for column, definition in (
                ("pay_mode", "TEXT NOT NULL DEFAULT 'hourly'"), ("monthly_pay", "REAL"),
                ("mensilities", "INTEGER NOT NULL DEFAULT 13"), ("contract_start", "TEXT"),
                ("contract_end", "TEXT"), ("tax_model", "TEXT NOT NULL DEFAULT 'flat'"),
                ("inps", "REAL NOT NULL DEFAULT 9.19"), ("addizionali", "REAL NOT NULL DEFAULT 0"),
                ("fixed_term", "INTEGER NOT NULL DEFAULT 1"),
                ("cuneo", "INTEGER NOT NULL DEFAULT 0"),
                # v19: payday, the pay added to Money by itself
                ("payday", "INTEGER"), ("pays_previous_month", "INTEGER NOT NULL DEFAULT 1"),
                ("payday_since", "TEXT")):
            self._add_column("jobs", column, definition)
        self.conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_tasks_external"
                          " ON tasks(external_id) WHERE external_id IS NOT NULL")
        # v20: ideas (table made by SCHEMA); money no longer used (its table stays).
        # v21: routines last a while (0 = a moment); sleep_state (table made by SCHEMA).
        # v22: meals (table made by SCHEMA).
        self._add_column("routines", "minutes", "INTEGER NOT NULL DEFAULT 0")
        # v9: change tracking for sync between devices (ids, timestamps, tombstones).
        from .sync_store import install
        install(self.conn)
        self.conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        self.conn.commit()

    def _add_column(self, table: str, column: str, definition: str):
        columns = {row["name"] for row in self.conn.execute(f"PRAGMA table_info({table})")}
        if column not in columns:
            self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    @property
    def location(self) -> Path:
        return self.path

    def backup_to(self, dest: str | Path):
        with sqlite3.connect(str(dest)) as out:
            self.conn.backup(out)

    def close(self):
        self.conn.close()

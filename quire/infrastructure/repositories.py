"""SQLite implementations of the application's repository ports."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import json

from ..domain.ideas import Idea
from ..domain.meals import Meal
from ..domain.medicine import DoseLog, Medicine
from ..domain import (
    Absence, AbsenceKind, Book, ClassSlot, Course, DocumentKind, Event, FocusSession, Grade, Job,
    Lesson, Note, Notebook, NoteImage, Notice, NoticeAttachment, Routine, SchoolDocument, Shift, ShiftPattern, SleepLog, WaterLog,
    Subject, Task,
    TaskKind, TimeRange,
)
from .sqlite import SqliteDatabase


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


class _Repo:
    def __init__(self, db: SqliteDatabase):
        self._conn = db.conn

    def _all(self, sql, *args):
        return self._conn.execute(sql, args).fetchall()

    def _one(self, sql, *args):
        return self._conn.execute(sql, args).fetchone()

    def _write(self, sql, *args) -> int:
        with self._conn:
            return self._conn.execute(sql, args).lastrowid


class SqliteCourseRepository(_Repo):
    def _load(self, rows) -> list[Course]:
        courses = {r["id"]: Course(r["name"], r["teacher"], r["room"], r["color"], [], r["id"],
                                   r["external_id"])
                   for r in rows}
        if courses:
            marks = ",".join("?" * len(courses))
            for s in self._all(f"SELECT * FROM class_slots WHERE course_id IN ({marks})"
                               " ORDER BY weekday, start_min", *courses):
                courses[s["course_id"]].slots.append(
                    ClassSlot(s["weekday"], TimeRange(s["start_min"], s["end_min"]), s["room"]))
        return list(courses.values())

    def list(self) -> list[Course]:
        return self._load(self._all("SELECT * FROM courses ORDER BY name COLLATE NOCASE"))

    def get(self, course_id):
        found = self._load(self._all("SELECT * FROM courses WHERE id = ?", course_id))
        return found[0] if found else None

    def _write_slots(self, course: Course):
        self._conn.execute("DELETE FROM class_slots WHERE course_id = ?", (course.id,))
        self._conn.executemany(
            "INSERT INTO class_slots (course_id, weekday, start_min, end_min, room)"
            " VALUES (?, ?, ?, ?, ?)",
            [(course.id, s.weekday, s.time.start, s.time.end, s.room) for s in course.slots])

    def add(self, course: Course) -> int:
        with self._conn:
            cur = self._conn.execute(
                "INSERT INTO courses (name, teacher, room, color, external_id)"
                " VALUES (?, ?, ?, ?, ?)",
                (course.name, course.teacher, course.room, course.color, course.external_id))
            course.id = cur.lastrowid
            self._write_slots(course)
        return course.id

    def update(self, course: Course):
        with self._conn:
            self._conn.execute(
                "UPDATE courses SET name = ?, teacher = ?, room = ?, color = ?, external_id = ?"
                " WHERE id = ?",
                (course.name, course.teacher, course.room, course.color, course.external_id,
                 course.id))
            self._write_slots(course)

    def delete(self, course_id):
        self._write("DELETE FROM courses WHERE id = ?", course_id)

    def merge_into(self, source_id, target_id):
        with self._conn:
            for table in ("tasks", "notes", "grades", "lessons"):
                self._conn.execute(f"UPDATE {table} SET course_id = ? WHERE course_id = ?",
                                   (target_id, source_id))
            self._conn.execute("DELETE FROM courses WHERE id = ?", (source_id,))


class SqliteEventRepository(_Repo):
    @staticmethod
    def _event(r) -> Event:
        return Event(date.fromisoformat(r["day"]), TimeRange(r["start_min"], r["end_min"]),
                     r["title"], r["details"], r["color"], r["id"])

    def between(self, first, last):
        rows = self._all("SELECT * FROM events WHERE day BETWEEN ? AND ? ORDER BY day, start_min",
                         first.isoformat(), last.isoformat())
        return [self._event(r) for r in rows]

    def get(self, event_id):
        r = self._one("SELECT * FROM events WHERE id = ?", event_id)
        return self._event(r) if r else None

    def add(self, e: Event) -> int:
        return self._write(
            "INSERT INTO events (day, start_min, end_min, title, details, color)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            e.day.isoformat(), e.time.start, e.time.end, e.title, e.details, e.color)

    def update(self, e: Event):
        self._write(
            "UPDATE events SET day = ?, start_min = ?, end_min = ?, title = ?, details = ?,"
            " color = ? WHERE id = ?",
            e.day.isoformat(), e.time.start, e.time.end, e.title, e.details, e.color, e.id)

    def delete(self, event_id):
        self._write("DELETE FROM events WHERE id = ?", event_id)


class SqliteRoutineRepository(_Repo):
    @staticmethod
    def _routine(r) -> Routine:
        days = tuple(sorted({int(d) for d in r["weekdays"].split(",") if d.strip().isdigit()}))
        return Routine(r["title"], r["start_min"], days, r["color"], r["id"], r["minutes"] or 0)

    def list(self) -> list[Routine]:
        return [self._routine(r) for r in
                self._all("SELECT * FROM routines ORDER BY start_min, title COLLATE NOCASE")]

    def get(self, routine_id):
        r = self._one("SELECT * FROM routines WHERE id = ?", routine_id)
        return self._routine(r) if r else None

    def add(self, routine: Routine) -> int:
        return self._write(
            "INSERT INTO routines (title, start_min, weekdays, color, minutes) VALUES (?, ?, ?, ?, ?)",
            routine.title, routine.minute, ",".join(map(str, routine.weekdays)), routine.color, routine.minutes)

    def update(self, routine: Routine):
        self._write("UPDATE routines SET title = ?, start_min = ?, weekdays = ?, color = ?, minutes = ?"
                    " WHERE id = ?", routine.title, routine.minute,
                    ",".join(map(str, routine.weekdays)), routine.color, routine.minutes, routine.id)

    def delete(self, routine_id):
        self._write("DELETE FROM routines WHERE id = ?", routine_id)


class SqliteTaskRepository(_Repo):
    _ORDER = " ORDER BY due IS NULL, due, title COLLATE NOCASE"

    @staticmethod
    def _task(r) -> Task:
        try:
            kind = TaskKind(r["kind"])
        except ValueError:
            kind = TaskKind.TASK
        return Task(r["title"], kind, r["course_id"], _date(r["due"]), bool(r["done"]),
                    r["details"], r["id"], r["external_id"])

    def list(self, include_done=True, course_id=None):
        where, args = [], []
        if not include_done:
            where.append("done = 0")
        if course_id is not None:
            where.append("course_id = ?")
            args.append(course_id)
        sql = "SELECT * FROM tasks" + (" WHERE " + " AND ".join(where) if where else "")
        return [self._task(r) for r in self._all(sql + self._ORDER, *args)]

    def by_external_prefix(self, prefix):
        escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return [self._task(r) for r in
                self._all("SELECT * FROM tasks WHERE external_id LIKE ? ESCAPE '\\'",
                          escaped + "%")]

    def due_on(self, day):
        return [self._task(r) for r in
                self._all("SELECT * FROM tasks WHERE due = ?" + self._ORDER, day.isoformat())]

    def open_due_before(self, day):
        return [self._task(r) for r in
                self._all("SELECT * FROM tasks WHERE due < ? AND done = 0" + self._ORDER,
                          day.isoformat())]

    def get(self, task_id):
        r = self._one("SELECT * FROM tasks WHERE id = ?", task_id)
        return self._task(r) if r else None

    def add(self, t: Task) -> int:
        return self._write(
            "INSERT INTO tasks (title, kind, course_id, due, done, details, external_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            t.title, t.kind.value, t.course_id, t.due.isoformat() if t.due else None,
            int(t.done), t.details, t.external_id)

    def update(self, t: Task):
        self._write(
            "UPDATE tasks SET title = ?, kind = ?, course_id = ?, due = ?, done = ?, details = ?,"
            " external_id = ? WHERE id = ?",
            t.title, t.kind.value, t.course_id, t.due.isoformat() if t.due else None,
            int(t.done), t.details, t.external_id, t.id)

    def delete(self, task_id):
        self._write("DELETE FROM tasks WHERE id = ?", task_id)


class SqliteImageRepository(_Repo):
    def get(self, uid):
        r = self._one("SELECT * FROM note_images WHERE uid = ?", uid)
        return NoteImage(r["uid"], r["mime"], bytes(r["data"]), r["id"]) if r else None

    def add(self, image: NoteImage) -> int:
        return self._write("INSERT INTO note_images (uid, mime, data) VALUES (?, ?, ?)",
                           image.uid, image.mime, image.data)

    def replace(self, uid, mime, data):
        self._write("UPDATE note_images SET mime = ?, data = ? WHERE uid = ?", mime, data, uid)


class SqliteNotebookRepository(_Repo):
    @staticmethod
    def _notebook(r) -> Notebook:
        return Notebook(r["name"], r["color"], r["id"])

    def list(self) -> list[Notebook]:
        return [self._notebook(r) for r in self._all("SELECT * FROM notebooks ORDER BY name")]

    def get(self, notebook_id):
        r = self._one("SELECT * FROM notebooks WHERE id = ?", notebook_id)
        return self._notebook(r) if r else None

    def add(self, n: Notebook) -> int:
        return self._write("INSERT INTO notebooks (name, color) VALUES (?, ?)", n.name, n.color)

    def update(self, n: Notebook):
        self._write("UPDATE notebooks SET name = ?, color = ? WHERE id = ?", n.name, n.color, n.id)

    def delete(self, notebook_id):
        self._write("DELETE FROM notebooks WHERE id = ?", notebook_id)  # its notes stay, unfiled

    def note_count(self, notebook_id) -> int:
        return self._one("SELECT COUNT(*) FROM notes WHERE notebook_id = ?", notebook_id)[0]


class SqliteNoteRepository(_Repo):
    @staticmethod
    def _note(r) -> Note:
        return Note(r["body"], r["course_id"], bool(r["pinned"]),
                    datetime.fromisoformat(r["updated"]) if r["updated"] else None, r["id"],
                    r["topic"], r["notebook_id"])

    def search(self, text="", course_id=None, notebook_id=None):
        where, args = [], []
        if text:
            escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            where.append("(body LIKE ? ESCAPE '\\' OR topic LIKE ? ESCAPE '\\')")
            args += [f"%{escaped}%"] * 2
        if course_id is not None:
            where.append("course_id = ?")
            args.append(course_id)
        if notebook_id is not None:
            where.append("notebook_id = ?")
            args.append(notebook_id)
        sql = "SELECT * FROM notes" + (" WHERE " + " AND ".join(where) if where else "")
        return [self._note(r) for r in
                self._all(sql + " ORDER BY pinned DESC, updated DESC, id DESC", *args)]

    def find_by_title(self, title, course_id):
        r = self._one("SELECT * FROM notes WHERE title = ? AND course_id IS ? ORDER BY id LIMIT 1",
                      title, course_id)
        return self._note(r) if r else None

    def get(self, note_id):
        r = self._one("SELECT * FROM notes WHERE id = ?", note_id)
        return self._note(r) if r else None

    def topics(self, course_id, notebook_id=None):
        return [r["topic"] for r in self._all(
            "SELECT DISTINCT topic FROM notes WHERE course_id IS ? AND notebook_id IS ?"
            " AND topic != ''", course_id, notebook_id)]

    def rename_topic(self, course_id, old, new, notebook_id=None):
        # Leaves `updated` alone: refiling isn't editing.
        with self._conn:
            return self._conn.execute(
                "UPDATE notes SET topic = ? WHERE course_id IS ? AND notebook_id IS ?"
                " AND topic = ?", (new, course_id, notebook_id, old)).rowcount

    @staticmethod
    def _updated(n: Note) -> str:
        return (n.updated or datetime.now()).isoformat(timespec="seconds")

    def add(self, n: Note) -> int:
        return self._write(
            "INSERT INTO notes (title, body, course_id, pinned, updated, topic, notebook_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            n.title, n.body, n.course_id, int(n.pinned), self._updated(n), n.topic, n.notebook_id)

    def update(self, n: Note):
        self._write(
            "UPDATE notes SET title = ?, body = ?, course_id = ?, pinned = ?, updated = ?,"
            " topic = ?, notebook_id = ? WHERE id = ?",
            n.title, n.body, n.course_id, int(n.pinned), self._updated(n), n.topic,
            n.notebook_id, n.id)

    def delete(self, note_id):
        self._write("DELETE FROM notes WHERE id = ?", note_id)


class SqliteJournalRepository(_Repo):
    def get(self, day):
        r = self._one("SELECT body FROM journal WHERE day = ?", day.isoformat())
        return r["body"] if r else ""

    def put(self, day, body):
        if body.strip():
            self._write("INSERT INTO journal (day, body) VALUES (?, ?)"
                        " ON CONFLICT(day) DO UPDATE SET body = excluded.body",
                        day.isoformat(), body)
        else:
            self._write("DELETE FROM journal WHERE day = ?", day.isoformat())


class SqliteSleepRepository(_Repo):
    @staticmethod
    def _log(r) -> SleepLog:
        return SleepLog(date.fromisoformat(r["day"]), r["asleep"], r["woke"], r["quality"], r["note"])

    def get(self, day):
        r = self._one("SELECT * FROM sleep_logs WHERE day = ?", day.isoformat())
        return self._log(r) if r else None

    def between(self, first, last):
        return [self._log(r) for r in self._all(
            "SELECT * FROM sleep_logs WHERE day BETWEEN ? AND ? ORDER BY day",
            first.isoformat(), last.isoformat())]

    def put(self, log: SleepLog):
        self._write("INSERT INTO sleep_logs (day, asleep, woke, quality, note)"
                    " VALUES (?, ?, ?, ?, ?) ON CONFLICT(day) DO UPDATE SET"
                    " asleep = excluded.asleep, woke = excluded.woke,"
                    " quality = excluded.quality, note = excluded.note",
                    log.day.isoformat(), log.asleep, log.woke, log.quality, log.note)

    def delete(self, day):
        self._write("DELETE FROM sleep_logs WHERE day = ?", day.isoformat())

    def pending(self):
        r = self._one("SELECT since FROM sleep_state WHERE id = 1")
        try:
            return datetime.fromisoformat(r["since"]) if r and r["since"] else None
        except ValueError:
            return None

    def set_pending(self, since):
        value = since.isoformat(timespec="minutes") if since else None
        self._write("INSERT INTO sleep_state (id, since) VALUES (1, ?)"
                    " ON CONFLICT(id) DO UPDATE SET since = excluded.since", value)


class SqliteIdeaRepository(_Repo):
    @staticmethod
    def _idea(r) -> Idea:
        return Idea(r["text"], datetime.fromisoformat(r["created"]), bool(r["done"]), r["id"])

    def list(self):
        return [self._idea(r) for r in self._all("SELECT * FROM ideas ORDER BY created DESC, id DESC")]

    def get(self, idea_id):
        row = self._one("SELECT * FROM ideas WHERE id = ?", idea_id)
        return self._idea(row) if row else None

    def add(self, idea: Idea) -> int:
        return self._write("INSERT INTO ideas (text, created, done) VALUES (?, ?, ?)",
                           idea.text, idea.created.isoformat(timespec="seconds"), int(idea.done))

    def update(self, idea: Idea) -> None:
        self._write("UPDATE ideas SET text = ?, created = ?, done = ? WHERE id = ?",
                    idea.text, idea.created.isoformat(timespec="seconds"), int(idea.done), idea.id)

    def delete(self, idea_id) -> None:
        self._write("DELETE FROM ideas WHERE id = ?", idea_id)


class SqliteMealRepository(_Repo):
    @staticmethod
    def _meal(r) -> Meal:
        return Meal(date.fromisoformat(r["day"]), r["slot"], r["title"], r["ingredients"],
                    date.fromisoformat(r["prep_day"]) if r["prep_day"] else None, r["id"])

    def between(self, first, last):
        return [self._meal(r) for r in self._all(
            "SELECT * FROM meals WHERE day BETWEEN ? AND ? ORDER BY day, slot, id", first.isoformat(), last.isoformat())]

    def prep_between(self, first, last):
        return [self._meal(r) for r in self._all(
            "SELECT * FROM meals WHERE prep_day BETWEEN ? AND ? ORDER BY prep_day, day, id",
            first.isoformat(), last.isoformat())]

    def get(self, meal_id):
        row = self._one("SELECT * FROM meals WHERE id = ?", meal_id)
        return self._meal(row) if row else None

    def add(self, meal: Meal) -> int:
        return self._write("INSERT INTO meals (day, slot, title, ingredients, prep_day) VALUES (?, ?, ?, ?, ?)",
                           meal.day.isoformat(), meal.slot, meal.title, meal.ingredients,
                           meal.prep_day.isoformat() if meal.prep_day else None)

    def update(self, meal: Meal) -> None:
        self._write("UPDATE meals SET day = ?, slot = ?, title = ?, ingredients = ?, prep_day = ? WHERE id = ?",
                    meal.day.isoformat(), meal.slot, meal.title, meal.ingredients,
                    meal.prep_day.isoformat() if meal.prep_day else None, meal.id)

    def delete(self, meal_id) -> None:
        self._write("DELETE FROM meals WHERE id = ?", meal_id)


class SqliteWaterRepository(_Repo):
    @staticmethod
    def _log(r) -> WaterLog:
        return WaterLog(date.fromisoformat(r["day"]), r["at_min"], r["ml"], r["id"])

    def between(self, first, last):
        return [self._log(r) for r in self._all(
            "SELECT * FROM water_logs WHERE day BETWEEN ? AND ? ORDER BY day, at_min, id",
            first.isoformat(), last.isoformat())]

    def add(self, log: WaterLog) -> int:
        return self._write("INSERT INTO water_logs (day, at_min, ml) VALUES (?, ?, ?)",
                           log.day.isoformat(), log.at, log.ml)

    def delete(self, log_id):
        self._write("DELETE FROM water_logs WHERE id = ?", log_id)


def _numbers(text: str) -> tuple[int, ...]:
    return tuple(int(x) for x in text.split(",") if x.strip().isdigit())


def _joined(numbers) -> str:
    return ",".join(str(n) for n in numbers)


class SqliteMedicineRepository(_Repo):
    @staticmethod
    def _medicine(r) -> Medicine:
        return Medicine(r["name"], r["dose"], _numbers(r["times"]), _numbers(r["weekdays"]), bool(r["active"]),
                        r["notes"], r["id"])

    @staticmethod
    def _log(r) -> DoseLog:
        return DoseLog(r["medicine_id"], date.fromisoformat(r["day"]), r["planned"], bool(r["taken"]), r["at_min"], r["id"])

    def all(self):
        return [self._medicine(r) for r in self._all("SELECT * FROM medicines ORDER BY name COLLATE NOCASE, id")]

    def get(self, medicine_id):
        row = self._one("SELECT * FROM medicines WHERE id = ?", medicine_id)
        return self._medicine(row) if row else None

    def add(self, m: Medicine) -> int:
        return self._write("INSERT INTO medicines (name, dose, times, weekdays, active, notes) VALUES (?, ?, ?, ?, ?, ?)",
                           m.name, m.dose, _joined(m.times), _joined(m.weekdays), int(m.active), m.notes)

    def update(self, m: Medicine) -> None:
        self._write("UPDATE medicines SET name = ?, dose = ?, times = ?, weekdays = ?, active = ?, notes = ? WHERE id = ?",
                    m.name, m.dose, _joined(m.times), _joined(m.weekdays), int(m.active), m.notes, m.id)

    def delete(self, medicine_id) -> None:
        self._write("DELETE FROM medicines WHERE id = ?", medicine_id)

    def logs_between(self, first, last):
        return [self._log(r) for r in self._all("SELECT * FROM medicine_doses WHERE day BETWEEN ? AND ? ORDER BY day, id",
                                                first.isoformat(), last.isoformat())]

    def add_log(self, log: DoseLog) -> int:
        return self._write("INSERT INTO medicine_doses (medicine_id, day, planned, taken, at_min) VALUES (?, ?, ?, ?, ?)",
                           log.medicine_id, log.day.isoformat(), log.planned, int(log.taken), log.at)

    def delete_log(self, log_id) -> None:
        self._write("DELETE FROM medicine_doses WHERE id = ?", log_id)


class SqliteSchoolRecordRepository(_Repo):
    @staticmethod
    def _grade(r) -> Grade:
        return Grade(r["external_id"], r["subject"], date.fromisoformat(r["day"]), r["display"],
                     r["value"], r["component"], r["period"], r["notes"], bool(r["cancelled"]),
                     r["course_id"])

    @staticmethod
    def _lesson(r) -> Lesson:
        return Lesson(r["external_id"], date.fromisoformat(r["day"]), r["subject"], r["topic"],
                      r["teacher"], r["hour"], r["course_id"])

    def grades(self):
        return [self._grade(r) for r in self._all("SELECT * FROM grades ORDER BY day DESC")]

    def replace_grades(self, grades):
        with self._conn:
            self._conn.execute("DELETE FROM grades")
            self._conn.executemany(
                "INSERT OR REPLACE INTO grades (external_id, subject, day, display, value,"
                " component, period, notes, cancelled, course_id)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(g.external_id, g.subject, g.day.isoformat(), g.display, g.value, g.component,
                  g.period, g.notes, int(g.cancelled), g.course_id) for g in grades])

    def lessons_between(self, first, last):
        return [self._lesson(r) for r in self._all(
            "SELECT * FROM lessons WHERE day BETWEEN ? AND ? ORDER BY day, hour",
            first.isoformat(), last.isoformat())]

    def replace_lessons(self, first, last, lessons):
        with self._conn:
            self._conn.execute("DELETE FROM lessons WHERE day BETWEEN ? AND ?",
                               (first.isoformat(), last.isoformat()))
            self._conn.executemany(
                "INSERT OR REPLACE INTO lessons (external_id, day, subject, topic, teacher, hour,"
                " course_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(l.external_id, l.day.isoformat(), l.subject, l.topic, l.teacher, l.hour,
                  l.course_id) for l in lessons])


    def subjects(self):
        return [Subject(r["external_id"], r["name"],
                        tuple(t for t in r["teachers"].split("\n") if t))
                for r in self._all("SELECT * FROM register_subjects ORDER BY name COLLATE NOCASE")]

    def replace_subjects(self, subjects):
        with self._conn:
            self._conn.execute("DELETE FROM register_subjects")
            self._conn.executemany(
                "INSERT OR REPLACE INTO register_subjects (external_id, name, teachers)"
                " VALUES (?, ?, ?)",
                [(s.external_id, s.name, "\n".join(s.teachers)) for s in subjects])

    # ---- absences, notices, books, documents: JSON rows in register_items ------------

    def _items(self, kind: str, order: str = "day DESC"):
        return [json.loads(r["data"]) for r in self._all(
            f"SELECT data FROM register_items WHERE kind = ? ORDER BY {order}", kind)]

    def _replace(self, kind: str, rows: list[tuple[str, str | None, dict]]):
        with self._conn:
            self._conn.execute("DELETE FROM register_items WHERE kind = ?", (kind,))
            self._conn.executemany(
                "INSERT OR REPLACE INTO register_items (kind, external_id, day, data)"
                " VALUES (?, ?, ?, ?)",
                [(kind, key, day, json.dumps(data)) for key, day, data in rows])

    def absences(self):
        return [Absence(d["id"], date.fromisoformat(d["day"]), AbsenceKind(d["kind"]),
                        d.get("hour"), d.get("justified", False), d.get("reason", ""),
                        d.get("hours", 0), d.get("own_hour")) for d in self._items("absence")]

    def replace_absences(self, absences):
        self._replace("absence", [(a.external_id, a.day.isoformat(), {
            "id": a.external_id, "day": a.day.isoformat(), "kind": a.kind.value,
            "hour": a.hour, "justified": a.justified, "reason": a.reason, "hours": a.hours,
            "own_hour": a.own_hour})
            for a in absences])

    def notices(self):
        return [Notice(d["id"], d["code"], d["pub_id"], d["title"], d.get("category", ""),
                       date.fromisoformat(d["published"]),
                       date.fromisoformat(d["valid_until"]) if d.get("valid_until") else None,
                       d.get("read", False),
                       tuple(NoticeAttachment(n, name) for n, name in d.get("attachments", [])))
                for d in self._items("notice", "day DESC, external_id DESC")]

    def _notice_row(self, n: Notice):
        return (n.external_id, n.published.isoformat(), {
            "id": n.external_id, "code": n.code, "pub_id": n.pub_id, "title": n.title,
            "category": n.category, "published": n.published.isoformat(),
            "valid_until": n.valid_until.isoformat() if n.valid_until else None,
            "read": n.read, "attachments": [[a.number, a.file_name] for a in n.attachments]})

    def replace_notices(self, notices):
        self._replace("notice", [self._notice_row(n) for n in notices])

    def set_notice_read(self, external_id):
        found = [n for n in self.notices() if n.external_id == external_id]
        if found:
            found[0].read = True
            key, day, data = self._notice_row(found[0])
            self._write("UPDATE register_items SET data = ? WHERE kind = 'notice'"
                        " AND external_id = ?", json.dumps(data), key)

    def books(self):
        return [Book(**d) for d in self._items("book", "external_id")]

    def replace_books(self, books):
        self._replace("book", [(f"{b.subject}|{b.isbn}|{b.title}", None, {
            "isbn": b.isbn, "title": b.title, "subject": b.subject, "author": b.author,
            "publisher": b.publisher, "volume": b.volume, "price": b.price,
            "to_buy": b.to_buy, "owned": b.owned, "new_adoption": b.new_adoption})
            for b in books])

    def documents(self):
        return [SchoolDocument(d["id"], d["title"], DocumentKind(d["kind"]), d.get("link", ""))
                for d in self._items("document", "external_id")]

    def replace_documents(self, documents):
        self._replace("document", [(d.external_id, None, {
            "id": d.external_id, "title": d.title, "kind": d.kind.value, "link": d.link})
            for d in documents])

    def school_days(self):
        return [date.fromisoformat(r["day"]) for r in self._all(
            "SELECT day FROM school_days ORDER BY day")]

    def replace_school_days(self, days):
        with self._conn:
            self._conn.execute("DELETE FROM school_days")
            self._conn.executemany("INSERT OR IGNORE INTO school_days (day) VALUES (?)",
                                   [(d.isoformat(),) for d in days])


class SqliteKeyValueStore(_Repo):
    def get(self, key):
        r = self._one("SELECT value FROM settings WHERE key = ?", key)
        return r["value"] if r else None

    def set(self, key, value):
        if value is None:
            self._write("DELETE FROM settings WHERE key = ?", key)
        else:
            self._write("INSERT INTO settings (key, value) VALUES (?, ?)"
                        " ON CONFLICT(key) DO UPDATE SET value = excluded.value", key, value)


class SqliteJobRepository(_Repo):
    def _load(self, rows) -> list[Job]:
        jobs = {r["id"]: Job(
            r["name"], r["color"], r["hourly_rate"], r["id"], deductions=r["deductions"],
            pay_mode=r["pay_mode"], monthly_pay=r["monthly_pay"], mensilities=r["mensilities"],
            contract_start=_date(r["contract_start"]), contract_end=_date(r["contract_end"]),
            tax_model=r["tax_model"], inps=r["inps"], addizionali=r["addizionali"],
            fixed_term=bool(r["fixed_term"]), cuneo=bool(r["cuneo"]), payday=r["payday"],
            pays_previous_month=bool(r["pays_previous_month"]), payday_since=_date(r["payday_since"]))
            for r in rows}
        if jobs:
            marks = ",".join("?" * len(jobs))
            for p in self._all(f"SELECT * FROM shift_patterns WHERE job_id IN ({marks})"
                               " ORDER BY weekday, start_min", *jobs):
                jobs[p["job_id"]].schedule.append(ShiftPattern(
                    p["weekday"], p["start_min"], p["duration_min"], p["break_min"],
                    _date(p["since"]), _date(p["until"]), p["id"]))
        return list(jobs.values())

    def list(self):
        return self._load(self._all("SELECT * FROM jobs ORDER BY name COLLATE NOCASE"))

    def get(self, job_id):
        found = self._load(self._all("SELECT * FROM jobs WHERE id = ?", job_id))
        return found[0] if found else None

    def _write_schedule(self, job: Job):
        self._conn.execute("DELETE FROM shift_patterns WHERE job_id = ?", (job.id,))
        self._conn.executemany(
            "INSERT INTO shift_patterns (job_id, weekday, start_min, duration_min, break_min,"
            " since, until) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(job.id, p.weekday, p.start, p.duration, p.break_minutes,
              p.since.isoformat() if p.since else None,
              p.until.isoformat() if p.until else None) for p in job.schedule])

    @staticmethod
    def _pay_columns(job: Job) -> tuple:
        return (job.name, job.color, job.hourly_rate, job.deductions, job.pay_mode,
                job.monthly_pay, job.mensilities,
                job.contract_start.isoformat() if job.contract_start else None,
                job.contract_end.isoformat() if job.contract_end else None, job.tax_model,
                job.inps, job.addizionali, int(job.fixed_term), int(job.cuneo), job.payday,
                int(job.pays_previous_month), job.payday_since.isoformat() if job.payday_since else None)

    def add(self, job: Job) -> int:
        with self._conn:
            job.id = self._conn.execute(
                "INSERT INTO jobs (name, color, hourly_rate, deductions, pay_mode, monthly_pay,"
                " mensilities, contract_start, contract_end, tax_model, inps, addizionali,"
                " fixed_term, cuneo, payday, pays_previous_month, payday_since)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                self._pay_columns(job)).lastrowid
            self._write_schedule(job)
        return job.id

    def update(self, job: Job):
        with self._conn:
            self._conn.execute(
                "UPDATE jobs SET name = ?, color = ?, hourly_rate = ?, deductions = ?,"
                " pay_mode = ?, monthly_pay = ?, mensilities = ?, contract_start = ?,"
                " contract_end = ?, tax_model = ?, inps = ?, addizionali = ?, fixed_term = ?,"
                " cuneo = ?, payday = ?, pays_previous_month = ?, payday_since = ? WHERE id = ?",
                (*self._pay_columns(job), job.id))
            self._write_schedule(job)

    def delete(self, job_id):
        self._write("DELETE FROM jobs WHERE id = ?", job_id)


class SqliteShiftRepository(_Repo):
    @staticmethod
    def _shift(r) -> Shift:
        return Shift(r["job_id"], date.fromisoformat(r["day"]), r["start_min"], r["duration_min"],
                     r["break_min"], r["notes"], r["id"])

    def starting_between(self, first, last):
        return [self._shift(r) for r in self._all(
            "SELECT * FROM shifts WHERE day BETWEEN ? AND ? ORDER BY day, start_min",
            first.isoformat(), last.isoformat())]

    def get(self, shift_id):
        r = self._one("SELECT * FROM shifts WHERE id = ?", shift_id)
        return self._shift(r) if r else None

    def add(self, s: Shift) -> int:
        return self._write(
            "INSERT INTO shifts (job_id, day, start_min, duration_min, break_min, notes)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            s.job_id, s.day.isoformat(), s.start, s.duration, s.break_minutes, s.notes)

    def update(self, s: Shift):
        self._write(
            "UPDATE shifts SET job_id = ?, day = ?, start_min = ?, duration_min = ?,"
            " break_min = ?, notes = ? WHERE id = ?",
            s.job_id, s.day.isoformat(), s.start, s.duration, s.break_minutes, s.notes, s.id)

    def delete(self, shift_id):
        self._write("DELETE FROM shifts WHERE id = ?", shift_id)

    def skipped(self, first, last):
        return {(r["job_id"], date.fromisoformat(r["day"]), r["start_min"]) for r in self._all(
            "SELECT * FROM shift_skips WHERE day BETWEEN ? AND ?",
            first.isoformat(), last.isoformat())}

    def skip(self, job_id, day, start):
        self._write("INSERT OR IGNORE INTO shift_skips (job_id, day, start_min) VALUES (?, ?, ?)",
                    job_id, day.isoformat(), start)


class SqliteFocusLogRepository(_Repo):
    def add(self, session: FocusSession) -> None:
        self._write("INSERT INTO focus_sessions (started, minutes, task_id, label, complete)"
                    " VALUES (?, ?, ?, ?, ?)", session.started.isoformat(timespec="seconds"),
                    session.minutes, session.task_id, session.label, int(session.complete))

    def between(self, first, last):
        rows = self._all("SELECT * FROM focus_sessions WHERE started >= ? AND started < ?"
                         " ORDER BY started", first.isoformat(),
                         (last + timedelta(days=1)).isoformat())
        return [FocusSession(datetime.fromisoformat(r["started"]), r["minutes"], r["task_id"],
                             r["label"], bool(r["complete"])) for r in rows]

    def recent_labels(self, limit):
        rows = self._all("SELECT label FROM focus_sessions WHERE task_id IS NULL AND label != ''"
                         " GROUP BY label ORDER BY MAX(started) DESC LIMIT ?", limit)
        return [r["label"] for r in rows]

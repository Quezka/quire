package io.github.quezka.quire.data

import io.github.quezka.quire.domain.Idea
import io.github.quezka.quire.domain.Ideas
import io.github.quezka.quire.domain.Agenda
import io.github.quezka.quire.domain.AgendaItem
import io.github.quezka.quire.domain.Course
import io.github.quezka.quire.domain.DayAgenda
import io.github.quezka.quire.domain.Event
import io.github.quezka.quire.domain.FocusSession
import io.github.quezka.quire.domain.Job
import io.github.quezka.quire.domain.Note
import io.github.quezka.quire.domain.Notebook
import io.github.quezka.quire.domain.Payslip
import io.github.quezka.quire.domain.Routine
import io.github.quezka.quire.domain.SleepLog
import io.github.quezka.quire.domain.WaterLog
import io.github.quezka.quire.domain.DoseLog
import io.github.quezka.quire.domain.Medicine
import io.github.quezka.quire.domain.Shift
import io.github.quezka.quire.domain.ShiftPattern
import io.github.quezka.quire.domain.Task
import io.github.quezka.quire.domain.Work
import io.github.quezka.quire.domain.WorkSummary
import io.github.quezka.quire.domain.monday
import io.github.quezka.quire.domain.normalizeTopic
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.serialization.json.JsonPrimitive
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.temporal.ChronoUnit

/**
 * Typed access for the screens. Every change bumps [version], which the UI watches, and
 * calls [onLocalChange] so a sync can follow shortly after.
 */
class Repository(
    private val records: Records,
    private val today: () -> LocalDate = LocalDate::now,
    private val now: () -> LocalDateTime = LocalDateTime::now,
) {
    private val _version = MutableStateFlow(0)
    val version: StateFlow<Int> = _version
    var onLocalChange: () -> Unit = {}
    var onChanged: () -> Unit = {} // any change, local or synced (reminders re-plan)

    private fun changed(local: Boolean = true) {
        _version.value += 1
        if (local) onLocalChange()
        onChanged()
    }

    /** After a sync or a reset: redraw, but it's not a new local edit. */
    fun refreshed() = changed(local = false)

    fun today(): LocalDate = today.invoke()
    fun now(): LocalDateTime = now.invoke()

    // ---- reading ----

    fun courses(): List<Course> = distinctImports(records.live("course")).first.map(Codec::course)
        .sortedBy { it.name.lowercase() }

    /** Courses by uid, including the uid of a duplicate import (see [distinctImports]). */
    fun courseIndex(): Map<String, Course> {
        val (kept, alias) = distinctImports(records.live("course"))
        val byUid = kept.map(Codec::course).associateBy { it.uid }
        return byUid + alias.mapNotNull { (from, to) -> byUid[to]?.let { from to it } }
    }
    fun course(uid: String): Course? = records.get("course", uid)?.let(Codec::course)

    fun events(): List<Event> = records.live("event").mapNotNull(Codec::event)
    fun event(uid: String): Event? = records.get("event", uid)?.let(Codec::event)
    fun sleepLogs(): List<SleepLog> = records.live("sleep").mapNotNull(Codec::sleep).sortedBy { it.day }
    fun sleep(day: LocalDate): SleepLog? = records.get("sleep", Codec.sleepUid(day))?.let(Codec::sleep)
    fun saveSleep(log: SleepLog) {
        require(log.valid()) { "Not a night's sleep" }
        val uid = Codec.sleepUid(log.day)
        records.save("sleep", uid, Codec.sleepData(log.copy(note = log.note.trim()), records.get("sleep", uid)?.data))
        changed()
    }
    /** "Going to bed" time shared by every device (kind `sleep_state`, uid `pending`, 0.52). */
    fun sleepPending(): java.time.LocalDateTime? = records.get("sleep_state", "pending")?.data
        ?.let { (it["since"] as? kotlinx.serialization.json.JsonPrimitive)?.contentOrNullSafe() }
        ?.let { runCatching { java.time.LocalDateTime.parse(it) }.getOrNull() }
    fun setSleepPending(since: java.time.LocalDateTime?) {
        records.save("sleep_state", "pending", kotlinx.serialization.json.JsonObject(mapOf(
            "since" to (since?.let { kotlinx.serialization.json.JsonPrimitive(it.withSecond(0).withNano(0).toString()) }
                ?: kotlinx.serialization.json.JsonNull))))
        changed()
    }
    fun deleteSleep(day: LocalDate) {
        records.delete("sleep", Codec.sleepUid(day))
        changed()
    }
    fun waterLogs(): List<WaterLog> = records.live("water").mapNotNull(Codec::water).sortedWith(compareBy({ it.day }, { it.at }))
    fun waterOn(day: LocalDate): List<WaterLog> = waterLogs().filter { it.day == day }
    /** Now or, for a day you forgot, on that day at the same time of day. */
    /** Returns the new entry's uid, so it can be undone. */
    fun addWater(ml: Int, day: LocalDate? = null): String {
        require(ml in 1..io.github.quezka.quire.domain.WATER_MAX_SIP) { "Not a sensible amount" }
        val n = now()
        val log = WaterLog(Codec.newUid(), day ?: n.toLocalDate(), n.hour * 60 + n.minute, ml)
        records.save("water", log.uid, Codec.waterData(log, null))
        changed()
        return log.uid
    }
    fun deleteWater(uid: String) {
        records.delete("water", uid)
        changed()
    }
    fun medicines(): List<Medicine> = records.live("medicine").map(Codec::medicine).sortedBy { it.name.lowercase() }
    fun doseLogs(): List<DoseLog> = records.live("dose").mapNotNull(Codec::dose)
    fun saveMedicine(m: Medicine) {
        records.save("medicine", m.uid, Codec.medicineData(m, records.get("medicine", m.uid)?.data))
        changed()
    }
    fun deleteMedicine(uid: String) {
        doseLogs().filter { it.medicineUid == uid }.forEach { records.delete("dose", it.uid) }
        records.delete("medicine", uid)
        changed()
    }
    /** Tick a dose as taken or skipped; doing it again changes it, never adds a second one. */
    fun markDose(medicineUid: String, day: LocalDate, planned: Int, taken: Boolean) {
        val n = now()
        val at = if (day == n.toLocalDate()) n.hour * 60 + n.minute else planned.coerceAtLeast(0)
        val existing = doseLogs().firstOrNull { it.medicineUid == medicineUid && it.day == day && it.planned == planned }
        val log = DoseLog(existing?.uid ?: Codec.newUid(), medicineUid, day, planned, taken, at)
        records.save("dose", log.uid, Codec.doseData(log, records.get("dose", log.uid)?.data))
        changed()
    }
    fun unmarkDose(medicineUid: String, day: LocalDate, planned: Int) {
        doseLogs().filter { it.medicineUid == medicineUid && it.day == day && it.planned == planned }
            .forEach { records.delete("dose", it.uid) }
        changed()
    }
    // ---- meals (synced kind `meal`) ----
    fun meals(): List<io.github.quezka.quire.domain.Meal> = records.live("meal").mapNotNull(Codec::meal)
    fun mealsBetween(first: LocalDate, last: LocalDate) = meals().filter { it.day in first..last }
        .sortedWith(compareBy({ it.day }, { io.github.quezka.quire.domain.Meals.SLOTS.indexOf(it.slot) }))
    fun prepOn(day: LocalDate) = meals().filter { it.prepDay == day }.sortedBy { it.day }
    fun saveMeal(m: io.github.quezka.quire.domain.Meal) {
        val uid = m.uid.ifEmpty { Codec.newUid() }
        records.save("meal", uid, Codec.mealData(m.copy(uid = uid), records.get("meal", uid)?.data))
        changed()
    }
    fun deleteMeal(uid: String) { records.delete("meal", uid); changed() }

    fun ideas(): List<Idea> = Ideas.sorted(records.live("idea").mapNotNull(Codec::idea))
    fun addIdea(text: String): Idea? {
        val clean = text.trim()
        if (!Ideas.valid(clean)) return null
        val idea = Idea(Codec.newUid(), clean, now().withNano(0))
        records.save("idea", idea.uid, Codec.ideaData(idea, null))
        changed()
        return idea
    }
    fun setIdeaDone(uid: String, done: Boolean) {
        val idea = ideas().firstOrNull { it.uid == uid } ?: return
        records.save("idea", uid, Codec.ideaData(idea.copy(done = done), records.get("idea", uid)?.data))
        changed()
    }
    fun deleteIdea(uid: String) {
        records.delete("idea", uid)
        changed()
    }
    fun editIdea(uid: String, text: String) {
        val idea = ideas().firstOrNull { it.uid == uid } ?: return
        if (!Ideas.valid(text.trim())) return
        records.save("idea", uid, Codec.ideaData(idea.copy(text = text.trim()), records.get("idea", uid)?.data))
        changed()
    }
    /** Undo a delete: same text and time, a new record. */
    fun restoreIdea(idea: Idea) {
        records.save("idea", Codec.newUid(), Codec.ideaData(idea.copy(uid = ""), null))
        changed()
    }
    /** The idea becomes a task (first line = title, rest = details); the idea is then done. */
    fun ideaToTask(uid: String, due: LocalDate?): Task? {
        val idea = ideas().firstOrNull { it.uid == uid } ?: return null
        val rest = idea.text.trim().split("\n", limit = 2).getOrNull(1)?.trim().orEmpty()
        val task = saveTask(Task(Codec.newUid(), Ideas.firstLine(idea.text).ifEmpty { idea.text.take(120) }, due = due,
            details = rest))
        setIdeaDone(uid, true)
        return task
    }
    /** The idea becomes a note (first line as its heading); the idea is then done. */
    fun ideaToNote(uid: String): Note? {
        val idea = ideas().firstOrNull { it.uid == uid } ?: return null
        val lines = idea.text.trim().split("\n", limit = 2)
        val body = "# " + lines[0].trim() + (lines.getOrNull(1)?.let { "\n\n" + it.trim() } ?: "")
        val note = saveNote(Note(Codec.newUid(), body))
        setIdeaDone(uid, true)
        return note
    }
    fun routines(): List<Routine> = records.live("routine").map(Codec::routine)
    fun routine(uid: String): Routine? = records.get("routine", uid)?.let(Codec::routine)
    fun tasks(): List<Task> = distinctImports(records.live("task")).first.map(Codec::task)
    fun task(uid: String): Task? = records.get("task", uid)?.let(Codec::task)
    fun notes(): List<Note> = records.live("note").map(Codec::note)
        .sortedWith(compareByDescending<Note> { it.pinned }.thenByDescending { it.updated })
    fun note(uid: String): Note? = records.get("note", uid)?.let(Codec::note)
    fun notebooks(): List<Notebook> = records.live("notebook").map(Codec::notebook)
        .sortedBy { it.name.lowercase() }
    fun notebook(uid: String): Notebook? = records.get("notebook", uid)?.takeIf { !it.deleted }?.let(Codec::notebook)
    fun image(uid: String): ByteArray? = records.get("image", uid)?.takeIf { !it.deleted }?.let(Codec::image)
    fun jobs(): List<Job> = records.live("job").map(Codec::job).sortedBy { it.name.lowercase() }
    fun job(uid: String): Job? = records.get("job", uid)?.let(Codec::job)
    fun shifts(): List<Shift> = records.live("shift").mapNotNull(Codec::shift)
    fun shift(uid: String): Shift? = records.get("shift", uid)?.let(Codec::shift)
    fun focusSessions(): List<FocusSession> = records.live("focus").mapNotNull(Codec::focus)
    fun journal(day: LocalDate): String = Codec.journalBody(records.get("journal", Codec.journalUid(day)))

    fun day(day: LocalDate): DayAgenda {
        val items = Agenda.itemsOn(day, courses(), events(), jobs(), shifts(), routines())
        return DayAgenda(day, items, Agenda.tasksFor(day, today(), tasks()), journal(day))
    }

    /** The seven days from [monday], each with its timeline items. */
    fun week(monday: LocalDate): List<Pair<LocalDate, List<AgendaItem>>> {
        val courses = courses(); val events = events(); val jobs = jobs(); val shifts = shifts()
        val routines = routines()
        return (0L..6L).map { monday.plusDays(it) }.map { it to Agenda.itemsOn(it, courses, events, jobs, shifts, routines) }
    }

    fun tasksDue(first: LocalDate, last: LocalDate): List<Task> =
        tasks().filter { t -> t.due != null && t.due in first..last }

    fun workWeek(): WorkSummary = Work.week(jobs(), shifts(), today())
    fun workMonth(): WorkSummary = Work.month(jobs(), shifts(), today())
    fun payslips(job: Job, year: Int): List<Payslip> = Work.payslips(job, year, shifts())
    fun shiftNet(job: Job, shift: Shift, gross: Double): Double = Work.shiftNet(job, shift, gross, shifts())

    // ---- tasks and notes ----

    fun saveTask(task: Task): Task {
        val saved = task.copy(title = task.title.trim().ifEmpty { "Untitled task" })
        records.save("task", saved.uid, Codec.taskData(saved, records.get("task", saved.uid)?.data))
        changed()
        return saved
    }

    fun setDone(uid: String, done: Boolean) {
        task(uid)?.let { saveTask(it.copy(done = done)) }
    }

    fun deleteTask(uid: String) {
        for (same in sameTask(uid)) records.delete("task", same)
        changed()
    }

    fun saveNote(note: Note): Note {
        val saved = note.copy(topic = normalizeTopic(note.topic),
            notebookUid = if (note.courseUid != null) null else note.notebookUid,
            updated = now().truncatedTo(ChronoUnit.SECONDS).toString())
        records.save("note", saved.uid, Codec.noteData(saved, records.get("note", saved.uid)?.data))
        changed()
        return saved
    }

    fun deleteNote(uid: String) {
        records.delete("note", uid)
        changed()
    }

    fun saveNotebook(notebook: Notebook): Notebook {
        val saved = notebook.copy(name = notebook.name.trim().ifEmpty { "Untitled notebook" })
        records.save("notebook", saved.uid, Codec.notebookData(saved, records.get("notebook", saved.uid)?.data))
        changed()
        return saved
    }

    /** Delete a notebook; its notes stay, filed nowhere (as on the desktop). */
    fun deleteNotebook(uid: String) {
        for (n in notes().filter { it.notebookUid == uid }) {
            records.save("note", n.uid, Codec.noteData(n.copy(notebookUid = null), records.get("note", n.uid)?.data))
        }
        records.delete("notebook", uid)
        changed()
    }

    /** Like the desktop: an empty day note is deleted rather than kept blank. */
    fun saveJournal(day: LocalDate, body: String) {
        val uid = Codec.journalUid(day)
        if (body.isBlank()) records.delete("journal", uid)
        else records.save("journal", uid, Codec.journalData(day, body))
        changed()
    }

    // ---- events and courses ----

    fun saveEvent(event: Event): Event {
        val saved = event.copy(title = event.title.trim().ifEmpty { "Untitled event" })
        records.save("event", saved.uid, Codec.eventData(saved, records.get("event", saved.uid)?.data))
        changed()
        return saved
    }

    fun deleteEvent(uid: String) {
        records.delete("event", uid)
        changed()
    }

    fun saveRoutine(routine: Routine): Routine {
        val saved = routine.copy(title = routine.title.trim().ifEmpty { "Untitled routine" },
            weekdays = routine.weekdays.ifEmpty { (0..6).toSet() })
        records.save("routine", saved.uid, Codec.routineData(saved, records.get("routine", saved.uid)?.data))
        changed()
        return saved
    }

    fun deleteRoutine(uid: String) {
        records.delete("routine", uid)
        changed()
    }

    fun saveCourse(course: Course): Course {
        val saved = course.copy(name = course.name.trim().ifEmpty { "Untitled course" },
            slots = course.slots.sortedWith(compareBy({ it.weekday }, { it.start })))
        records.save("course", saved.uid, Codec.courseData(saved, records.get("course", saved.uid)?.data))
        changed()
        return saved
    }

    /** Delete a course; its tasks and notes stay, without a course (as on the desktop). */
    fun deleteCourse(uid: String) {
        for (t in tasks().filter { it.courseUid == uid }) {
            records.save("task", t.uid, Codec.taskData(t.copy(courseUid = null), records.get("task", t.uid)?.data))
        }
        for (n in notes().filter { it.courseUid == uid }) {
            records.save("note", n.uid, Codec.noteData(n.copy(courseUid = null), records.get("note", n.uid)?.data))
        }
        records.delete("course", uid)
        changed()
    }

    // ---- work ----

    /** Save a job; [weekly] (when given) becomes its schedule from this week on, keeping
     *  the weeks already worked as they were. */
    fun saveJob(job: Job, weekly: List<ShiftPattern>? = null): Job {
        var saved = job.copy(name = job.name.trim().ifEmpty { "Job" })
        if (weekly != null) saved = saved.copy(patterns = Work.reschedule(saved.patterns, weekly, today().monday()))
        records.save("job", saved.uid, Codec.jobData(saved, records.get("job", saved.uid)?.data))
        changed()
        return saved
    }

    /** Delete a job together with all of its shifts. */
    fun deleteJob(uid: String) {
        for (s in shifts().filter { it.jobUid == uid }) s.uid?.let { records.delete("shift", it) }
        records.delete("job", uid)
        changed()
    }

    /** Save a one-off shift, optionally copied to the next [repeatWeeks] weeks. [replaces]
     *  is a weekly occurrence (day, start) this shift stands in for, e.g. a different time
     *  just this week. */
    fun saveShift(shift: Shift, repeatWeeks: Int = 0, replaces: Pair<LocalDate, Int>? = null) {
        val uid = shift.uid ?: Codec.newUid()
        records.save("shift", uid, Codec.shiftData(shift, records.get("shift", uid)?.data))
        for (week in 1..repeatWeeks.coerceIn(0, Work.MAX_REPEAT_WEEKS)) {
            val copy = shift.copy(day = shift.day.plusWeeks(week.toLong()))
            records.save("shift", Codec.newUid(), Codec.shiftData(copy, null))
        }
        if (replaces != null) job(shift.jobUid)?.let { skipIn(it, replaces) }
        changed()
    }

    fun deleteShift(uid: String) {
        records.delete("shift", uid)
        changed()
    }

    /** Take one week's occurrence of a weekly shift off the schedule. */
    fun skipOccurrence(jobUid: String, day: LocalDate, start: Int) {
        job(jobUid)?.let { skipIn(it, day to start) }
        changed()
    }

    private fun skipIn(job: Job, occurrence: Pair<LocalDate, Int>) {
        val updated = job.copy(skips = job.skips + occurrence)
        records.save("job", job.uid, Codec.jobData(updated, records.get("job", job.uid)?.data))
    }

    // ---- focus ----

    fun logFocus(session: FocusSession) {
        records.save("focus", session.uid, Codec.focusData(session))
        changed()
    }

    // ---- register imports ----

    /** A task or course imported from the register by both the phone and the computer
     *  (before they had synced) exists twice, under two uids. The desktop folds them into
     *  one row when they reach it; here the most recently changed one is shown, and
     *  references to the other lead to it. */
    private fun distinctImports(list: List<SyncRecord>): Pair<List<SyncRecord>, Map<String, String>> {
        val alias = mutableMapOf<String, String>()
        val kept = mutableListOf<SyncRecord>()
        val byExternal = list.groupBy { r -> externalId(r) ?: "uid:${r.uid}" }
        for ((_, same) in byExternal) {
            val keep = same.maxWith(compareBy({ it.modified }, { it.uid }))
            kept += keep
            for (other in same) if (other.uid != keep.uid) alias[other.uid] = keep.uid
        }
        return kept to alias
    }

    private fun externalId(r: SyncRecord) =
        (r.data?.get("external_id") as? JsonPrimitive)?.takeIf { it.isString }?.content

    /** Every uid of the same task (normally just [uid]). */
    private fun sameTask(uid: String): List<String> {
        val external = records.get("task", uid)?.let(::externalId) ?: return listOf(uid)
        return records.live("task").filter { externalId(it) == external }.map { it.uid }
    }

    /** Apply a batch of changes made by the register sync as one local change. */
    fun <T> batch(block: Records.() -> T): T {
        val result = records.block()
        changed()
        return result
    }

    fun pending() = records.pending()
}

private fun kotlinx.serialization.json.JsonPrimitive.contentOrNullSafe(): String? =
    if (this is kotlinx.serialization.json.JsonNull) null else content

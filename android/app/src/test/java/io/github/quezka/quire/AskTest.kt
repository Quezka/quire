package io.github.quezka.quire

import io.github.quezka.quire.ask.ActionState
import io.github.quezka.quire.ask.AskController
import io.github.quezka.quire.ask.AskProblem
import io.github.quezka.quire.ask.LanguageModel
import io.github.quezka.quire.ask.ModelException
import io.github.quezka.quire.ask.ModelState
import io.github.quezka.quire.data.MemoryRowStore
import io.github.quezka.quire.data.Records
import io.github.quezka.quire.data.Repository
import io.github.quezka.quire.domain.Ask
import io.github.quezka.quire.domain.AskAction
import io.github.quezka.quire.domain.AskData
import io.github.quezka.quire.domain.Note
import io.github.quezka.quire.domain.Task
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate

/** scripted model: one reply per call, or a failure */
class FakeModel(private val replies: List<Any>, var found: ModelState = ModelState.READY) : LanguageModel {
    val prompts = mutableListOf<String>()
    override suspend fun state() = found
    override fun download(): Flow<Float?> = flow { emit(null); emit(0.5f); found = ModelState.READY }
    override suspend fun warmUp() = Unit
    override fun reply(system: String, prompt: String): Flow<String> = flow {
        prompts += prompt
        when (val r = replies[prompts.size - 1]) {
            is AskProblem -> throw ModelException(r)
            is String -> { emit(r.take(3)); emit(r) }
        }
    }
}

@OptIn(ExperimentalCoroutinesApi::class)
class AskTest {
    private val today = LocalDate.of(2026, 12, 21) // monday
    private val essay = Task("u1", "History essay", due = today.minusDays(1))
    private val refs = mapOf("T1" to essay)

    private fun data(tasks: List<Task> = emptyList(), notes: List<Note> = emptyList()) =
        AskData(today.atTime(14, 5), listOf(today to emptyList()), emptyList(), tasks, notes, emptyList())

    private fun action(raw: String) = Ask.parse(raw, refs, today).action

    @Test fun proposalsAreRead() {
        assertEquals(AskAction.AddTask("Buy milk", today.plusDays(1)), action("TASK: Buy milk | 2026-12-22"))
        assertEquals(AskAction.AddTask("Buy milk", null), action("**TASK:** Buy milk | none"))
        assertEquals(AskAction.AddEvent("Dentist", LocalDate.of(2026, 12, 25), 900, 960), action("EVENT: Dentist | 2026-12-25 | 15:00 | none"))
        assertEquals(AskAction.AddEvent("Gym", today, 1080, 1170), action("event: Gym | today | 18:00 | 19:30\nEnjoy!"))
        assertEquals(AskAction.AddIdea("A shelf"), action("IDEA: A shelf"))
        assertEquals(AskAction.FinishTask("u1", "History essay"), action("DONE: t1"))
    }

    @Test fun brokenProposalsAreNeverGuessed() {
        for (raw in listOf("EVENT: Dentist | friday | 15:00", "EVENT: Dentist | 2026-12-25 | none", "EVENT: X | 2026-13-40 | 10:00",
            "EVENT: X | 2026-12-25 | 25:10", "DONE: T9", "TASK: | 2026-12-22", "", "ANSWER:")) {
            val reply = Ask.parse(raw, refs, today)
            assertTrue(raw, reply.unclear)
            assertNull(raw, reply.action)
        }
    }

    @Test fun halfWrittenCommandsStayHidden() {
        assertEquals("", Ask.partial("ANS"))
        assertEquals("", Ask.partial("TASK: Buy"))
        assertEquals("You are fr", Ask.partial("ANSWER: You are fr"))
        assertEquals("Hello there", Ask.partial("Hello there"))
    }

    @Test fun promptHoldsDatesTasksAndMatchingNotesOnly() {
        val p = Ask.prompt("Cosa dicono gli appunti sui mitocondri?", data(listOf(essay, Task("d", "Done one", done = true)), listOf(
            Note("n1", "# Biologia\nI mitocondri producono ATP"), Note("n2", "# Diary\nprivate"))), emptyList(), "Italian")
        assertTrue("2026-12-22 (tomorrow)" in p.text)
        assertTrue("T1 History essay (overdue since 2026-12-20)" in p.text)
        assertTrue("producono ATP" in p.text)
        assertFalse("private" in p.text)
        assertFalse("Done one" in p.text)
        assertEquals("u1", p.refs["T1"]?.uid)
    }

    @Test fun longDataIsCutAndCutTasksAreNotReferable() {
        val many = (1..60).map { Task("u$it", "Task number $it " + "x".repeat(80), due = today) }
        val p = Ask.prompt("hi", data(many), emptyList(), "English", maxContext = 1500)
        assertTrue(p.text.length < 2600)
        assertTrue(p.refs.isNotEmpty() && p.refs.size < 25)
        assertTrue(p.refs.keys.all { Regex("(?m)^$it ").containsMatchIn(p.text) })
    }

    private fun TestScope.controller(model: FakeModel): Pair<AskController, Repository> {
        val repo = Repository(Records(MemoryRowStore()), today = { today })
        val c = AskController(repo, model, kotlinx.coroutines.CoroutineScope(UnconfinedTestDispatcher(testScheduler))) { "English" }
        c.check()
        return c to repo
    }

    @Test fun nothingIsSavedUntilConfirmedAndUndoTakesItBack() = runTest {
        val (c, repo) = controller(FakeModel(listOf("TASK: Buy milk | 2026-12-22")))
        c.ask("remind me to buy milk")
        val id = c.state.value.turns.single().id
        assertTrue(repo.tasks().isEmpty())
        c.confirm(id); c.confirm(id)
        assertEquals("Buy milk", repo.tasks().single().title)
        assertEquals(ActionState.SAVED, c.state.value.turns.single().actionState)
        c.undo(id)
        assertTrue(repo.tasks().isEmpty())
    }

    @Test fun tooLongIsRetriedShorterAndOtherProblemsAreShown() = runTest {
        val (c, _) = controller(FakeModel(listOf(AskProblem.TOO_LONG, "ANSWER: Fine", AskProblem.BUSY, "ANSWER: Now")))
        c.ask("one")
        assertEquals("Fine", c.state.value.turns.last().text)
        c.ask("two")
        assertEquals(AskProblem.BUSY, c.state.value.turns.last().problem)
        c.retry(c.state.value.turns.last().id)
        assertEquals(2, c.state.value.turns.size)
        assertEquals("Now", c.state.value.turns.last().text)
    }

    @Test fun theModelIsDownloadedFirst() = runTest {
        val (c, _) = controller(FakeModel(listOf("ANSWER: Hi"), ModelState.DOWNLOADABLE))
        c.ask("too early")
        assertTrue(c.state.value.turns.isEmpty())
        c.download()
        assertEquals(ModelState.READY, c.state.value.model)
    }
}

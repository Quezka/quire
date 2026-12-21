package io.github.quezka.quire.ask

import io.github.quezka.quire.data.Codec
import io.github.quezka.quire.data.Repository
import io.github.quezka.quire.domain.Ask
import io.github.quezka.quire.domain.AskAction
import io.github.quezka.quire.domain.AskData
import io.github.quezka.quire.domain.AskReply
import io.github.quezka.quire.domain.Event
import io.github.quezka.quire.domain.Task
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

enum class ActionState { PROPOSED, SAVED, DROPPED }

data class Turn(
    val id: Int,
    val question: String,
    val text: String = "",
    val running: Boolean = true,
    val action: AskAction? = null,
    val actionState: ActionState = ActionState.PROPOSED,
    val savedUid: String? = null,
    val problem: AskProblem? = null,
)

data class AskState(
    val model: ModelState = ModelState.CHECKING,
    val progress: Float? = null,
    val downloadProblem: AskProblem? = null,
    val turns: List<Turn> = emptyList(),
) {
    val running get() = turns.lastOrNull()?.running == true
}

/** one talk, memory only (gone when app closed) ; scope = main thread <- sqlite */
class AskController(
    private val repo: Repository,
    private val model: LanguageModel,
    private val scope: CoroutineScope,
    private val language: () -> String,
) {
    private val _state = MutableStateFlow(AskState())
    val state: StateFlow<AskState> = _state
    private var answering: Job? = null
    private var downloading: Job? = null
    private var nextId = 1

    /** on each open of screen <- model can arrive | leave meanwhile */
    fun check() {
        if (downloading?.isActive == true) return
        scope.launch {
            val found = model.state()
            if (downloading?.isActive == true) return@launch
            _state.update { it.copy(model = found) }
            when (found) {
                ModelState.READY -> model.warmUp()
                ModelState.DOWNLOADING -> download() // join running one -> progress
                else -> Unit
            }
        }
    }

    fun download() {
        if (downloading?.isActive == true) return
        _state.update { it.copy(model = ModelState.DOWNLOADING, progress = null, downloadProblem = null) }
        downloading = scope.launch {
            try {
                model.download().collect { p -> _state.update { it.copy(progress = p) } }
                val found = model.state()
                _state.update { it.copy(model = found, progress = null) }
                if (found == ModelState.READY) model.warmUp()
            } catch (e: ModelException) {
                _state.update { it.copy(model = ModelState.DOWNLOADABLE, progress = null, downloadProblem = e.problem) }
            }
        }
    }

    fun ask(question: String) {
        val q = question.trim().take(Ask.MAX_QUESTION)
        if (q.isEmpty() || _state.value.running || _state.value.model != ModelState.READY) return
        val history = _state.value.turns.mapNotNull { t -> said(t)?.let { t.question to it } }
        val id = nextId++
        _state.update { it.copy(turns = it.turns + Turn(id, q)) }
        answering = scope.launch {
            try {
                val reply = try { answer(id, q, history, Ask.MAX_CONTEXT) } catch (e: ModelException) {
                    if (e.problem != AskProblem.TOO_LONG) throw e
                    answer(id, q, emptyList(), Ask.MAX_CONTEXT / 2) // ru | long titles = more tokens
                }
                change(id) {
                    it.copy(text = reply.text, action = reply.action, running = false,
                        problem = if (reply.unclear) AskProblem.UNCLEAR else null)
                }
            } catch (e: ModelException) {
                change(id) { it.copy(running = false, problem = e.problem) }
            } catch (e: CancellationException) {
                change(id) { it.copy(running = false) }
                throw e
            }
        }
    }

    private suspend fun answer(id: Int, q: String, history: List<Pair<String, String>>, max: Int): AskReply {
        val prompt = Ask.prompt(q, data(), history, language(), max)
        var raw = ""
        model.reply(prompt.system, prompt.text).collect { soFar ->
            raw = soFar
            change(id) { it.copy(text = Ask.partial(soFar)) }
        }
        return Ask.parse(raw, prompt.refs, repo.today())
    }

    fun stop() { answering?.cancel() }

    fun retry(id: Int) {
        val turn = turn(id) ?: return
        if (_state.value.running) return
        _state.update { s -> s.copy(turns = s.turns.filter { it.id != id }) }
        ask(turn.question)
    }

    fun clear() {
        stop()
        _state.update { it.copy(turns = emptyList()) }
    }

    /** only place where assistant writes data ; called from user tap only */
    fun confirm(id: Int) {
        val turn = turn(id) ?: return
        if (turn.actionState == ActionState.SAVED) return
        val uid = when (val a = turn.action ?: return) {
            is AskAction.AddTask -> repo.saveTask(Task(Codec.newUid(), a.title, due = a.due)).uid
            is AskAction.AddEvent -> repo.saveEvent(Event(Codec.newUid(), a.day, a.start, a.end, a.title)).uid
            is AskAction.AddIdea -> repo.addIdea(a.text)?.uid ?: return
            is AskAction.FinishTask -> { repo.setDone(a.uid, true); a.uid }
        }
        change(id) { it.copy(actionState = ActionState.SAVED, savedUid = uid) }
    }

    fun undo(id: Int) {
        val turn = turn(id) ?: return
        val uid = turn.savedUid ?: return
        when (turn.action ?: return) {
            is AskAction.AddTask -> repo.deleteTask(uid)
            is AskAction.AddEvent -> repo.deleteEvent(uid)
            is AskAction.AddIdea -> repo.deleteIdea(uid)
            is AskAction.FinishTask -> repo.setDone(uid, false)
        }
        change(id) { it.copy(actionState = ActionState.PROPOSED, savedUid = null) }
    }

    fun drop(id: Int) = change(id) { it.copy(actionState = ActionState.DROPPED) }

    private fun turn(id: Int) = _state.value.turns.firstOrNull { it.id == id }
    private fun change(id: Int, how: (Turn) -> Turn) =
        _state.update { s -> s.copy(turns = s.turns.map { if (it.id == id) how(it) else it }) }

    private fun said(t: Turn): String? = when (val a = t.action) {
        null -> t.text.ifEmpty { null }
        is AskAction.AddTask -> "(proposed task: ${a.title}, ${a.due ?: "no date"})"
        is AskAction.AddEvent -> "(proposed event: ${a.title}, ${a.day})"
        is AskAction.AddIdea -> "(proposed idea: ${a.text})"
        is AskAction.FinishTask -> "(proposed to finish: ${a.title})"
    }

    private fun data(): AskData {
        val today = repo.today()
        val days = (repo.week(today)).map { (d, items) -> d to items }
        val later = repo.events().filter { it.day > today.plusDays(6) && it.day <= today.plusDays(60) }
            .sortedWith(compareBy({ it.day }, { it.start })).take(10)
        return AskData(today.atTime(repo.now().toLocalTime()), days, later, repo.tasks(), repo.notes(), repo.ideas())
    }
}

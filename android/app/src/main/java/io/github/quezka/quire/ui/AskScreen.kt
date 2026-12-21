package io.github.quezka.quire.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.AddComment
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Event
import androidx.compose.material.icons.filled.Lightbulb
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material.icons.outlined.RadioButtonUnchecked
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import io.github.quezka.quire.R
import io.github.quezka.quire.ask.ActionState
import io.github.quezka.quire.ask.AskController
import io.github.quezka.quire.ask.AskProblem
import io.github.quezka.quire.ask.ModelState
import io.github.quezka.quire.ask.Turn
import io.github.quezka.quire.domain.Ask
import io.github.quezka.quire.domain.AskAction
import java.time.LocalDate

/** ask in own words -> answer from own data, or 1 proposed change to confirm */
@Composable
fun AskScreen(ask: AskController, today: LocalDate, back: () -> Unit) {
    val state by ask.state.collectAsState()
    LaunchedEffect(Unit) { ask.check() }
    var draft by rememberSaveable { mutableStateOf("") }
    Scaffold(containerColor = MaterialTheme.colorScheme.background, topBar = {
        PageBar(stringResource(R.string.ask_title), back) {
            if (state.turns.isNotEmpty()) IconButton(onClick = ask::clear) {
                Icon(Icons.Filled.AddComment, stringResource(R.string.ask_new))
            }
        }
    }, bottomBar = {
        // talk stays readable when model leaves ; no field then
        if (state.model == ModelState.READY) AskField(draft, { draft = it }, state.running, ask::ask, ask::stop)
    }) { pad ->
        Box(Modifier.fillMaxSize().padding(pad)) {
            when {
                state.turns.isNotEmpty() -> Talk(ask, state.turns, today) { draft = it }
                state.model == ModelState.CHECKING -> Unit // < 1 s, no flash
                state.model == ModelState.READY -> Suggestions(ask::ask)
                state.model == ModelState.UNAVAILABLE -> Setup(stringResource(R.string.ask_unavailable_title),
                    stringResource(R.string.ask_unavailable)) {
                    val context = LocalContext.current
                    Button(onClick = {
                        // no play store (degoogled) -> nothing to open
                        runCatching { context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW,
                            android.net.Uri.parse("market://details?id=com.google.android.aicore"))) }
                    }) { Text(stringResource(R.string.ask_open_store)) }
                    FilledTonalButton(onClick = ask::check) { Text(stringResource(R.string.ask_check_again)) }
                }
                state.model == ModelState.DOWNLOADING -> Setup(stringResource(R.string.ask_downloading_title),
                    stringResource(R.string.ask_downloading)) {
                    val p = state.progress
                    if (p == null) LinearProgressIndicator(Modifier.fillMaxWidth())
                    else LinearProgressIndicator({ p }, Modifier.fillMaxWidth())
                }
                else -> Setup(stringResource(R.string.ask_download_title), stringResource(R.string.ask_download_why),
                    state.downloadProblem?.let { stringResource(problemText(it)) }) {
                    Button(onClick = ask::download) { Text(stringResource(R.string.ask_download)) }
                }
            }
        }
    }
}

@Composable
private fun Setup(title: String, text: String, problem: String? = null, action: @Composable () -> Unit) {
    Column(Modifier.fillMaxWidth().widthIn(max = 640.dp).verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)) {
        Text(title, style = MaterialTheme.typography.headlineSmall)
        Text(text, style = MaterialTheme.typography.bodyLarge)
        if (problem != null) Text(problem, style = MaterialTheme.typography.bodyLarge, color = MaterialTheme.colorScheme.error)
        action()
    }
}

@Composable
private fun Suggestions(ask: (String) -> Unit) {
    // examples at bottom <- near thumb + field
    androidx.compose.foundation.layout.BoxWithConstraints(Modifier.fillMaxSize()) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).heightIn(min = maxHeight).padding(16.dp),
            verticalArrangement = Arrangement.SpaceBetween) {
            Column(Modifier.padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(stringResource(R.string.ask_hello), style = MaterialTheme.typography.headlineSmall)
                Text(stringResource(R.string.ask_private), style = MaterialTheme.typography.bodyLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                for (id in listOf(R.string.ask_try_today, R.string.ask_try_first, R.string.ask_try_free, R.string.ask_try_task)) {
                    val text = stringResource(id)
                    Surface(onClick = { ask(text) }, Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp),
                        color = MaterialTheme.colorScheme.secondaryContainer) {
                        Box(Modifier.heightIn(min = 56.dp).padding(horizontal = 16.dp, vertical = 12.dp), contentAlignment = Alignment.CenterStart) {
                            Text(text, style = MaterialTheme.typography.titleMedium)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun AskField(text: String, change: (String) -> Unit, running: Boolean, send: (String) -> Unit, stop: () -> Unit) {
    val focus = LocalFocusManager.current
    fun go() {
        if (running || text.isBlank()) return
        send(text); change(""); focus.clearFocus()
    }
    Row(Modifier.fillMaxWidth().navigationBarsPadding().imePadding().padding(16.dp, 8.dp, 16.dp, 12.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedTextField(text, { change(it.take(Ask.MAX_QUESTION)) }, Modifier.weight(1f),
            placeholder = { Text(stringResource(R.string.ask_placeholder)) }, maxLines = 4,
            shape = RoundedCornerShape(28.dp),
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = ImeAction.Send),
            keyboardActions = KeyboardActions(onSend = { go() }))
        if (running) FilledIconButton(onClick = stop, Modifier.size(56.dp)) {
            Icon(Icons.Filled.Stop, stringResource(R.string.ask_stop))
        } else FilledIconButton(onClick = ::go, Modifier.size(56.dp), enabled = text.isNotBlank()) {
            Icon(Icons.AutoMirrored.Filled.Send, stringResource(R.string.ask_send))
        }
    }
}

@Composable
private fun Talk(ask: AskController, turns: List<Turn>, today: LocalDate, edit: (String) -> Unit) {
    val list = rememberLazyListState()
    val last = turns.last()
    // follow answer while it grows
    LaunchedEffect(turns.size, last.text.length, last.action) { list.scrollToItem(turns.size - 1, Int.MAX_VALUE / 2) }
    LazyColumn(Modifier.fillMaxSize(), list, contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(32.dp)) {
        items(turns, key = { it.id }) { turn ->
            Column(Modifier.fillMaxWidth().semantics { if (!turn.running) liveRegion = LiveRegionMode.Polite },
                verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(turn.question, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                if (turn.text.isNotEmpty()) SelectionContainer {
                    Text(plain(turn.text), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Medium)
                }
                if (turn.running && turn.text.isEmpty()) {
                    Text(stringResource(R.string.ask_thinking), style = MaterialTheme.typography.bodyLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    LinearProgressIndicator(Modifier.fillMaxWidth())
                }
                turn.action?.let { Proposal(it, turn.actionState, today, { ask.confirm(turn.id) }, { ask.drop(turn.id) }, { ask.undo(turn.id) }) }
                turn.problem?.let {
                    Text(stringResource(problemText(it)), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Medium)
                    // same words again -> same misread ; so edit, not retry
                    if (turn.id == last.id) {
                        if (it == AskProblem.UNCLEAR) FilledTonalButton(onClick = { edit(turn.question) }) { Text(stringResource(R.string.ask_edit)) }
                        else FilledTonalButton(onClick = { ask.retry(turn.id) }) { Text(stringResource(R.string.ask_retry)) }
                    }
                }
            }
        }
    }
}

@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun Proposal(action: AskAction, state: ActionState, today: LocalDate, save: () -> Unit, drop: () -> Unit, undo: () -> Unit) {
    val context = LocalContext.current
    val icon: ImageVector; val title: String; val detail: String?; val verb: Int; val done: Int
    when (action) {
        is AskAction.AddTask -> {
            icon = Icons.Outlined.RadioButtonUnchecked; title = action.title; verb = R.string.ask_add_task; done = R.string.ask_task_added
            detail = action.due?.let { context.getString(R.string.due_on, relativeDateInline(context, it, today)) }
                ?: context.getString(R.string.no_due_date)
        }
        is AskAction.AddEvent -> {
            icon = Icons.Filled.Event; title = action.title; verb = R.string.ask_add_event; done = R.string.ask_event_added
            detail = longDate(action.day, today) + ", " + span(action.start, action.end)
        }
        is AskAction.AddIdea -> {
            icon = Icons.Filled.Lightbulb; title = action.text; verb = R.string.ask_add_idea; done = R.string.ask_idea_added; detail = null
        }
        is AskAction.FinishTask -> {
            icon = Icons.Filled.CheckCircle; title = action.title; verb = R.string.ask_finish; done = R.string.ask_finished; detail = null
        }
    }
    // saved | dropped = 1 quiet row ; open proposal = only big card
    if (state != ActionState.PROPOSED) {
        Row(Modifier.fillMaxWidth().heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            val saved = state == ActionState.SAVED
            if (saved) Icon(Icons.Filled.Check, null, tint = MaterialTheme.colorScheme.tertiary)
            Column(Modifier.weight(1f)) {
                Text(title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Medium, maxLines = 2,
                    overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis)
                Text(stringResource(if (saved) done else R.string.ask_dropped) + if (saved && detail != null) ". $detail" else "",
                    style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            if (saved) TextButton(onClick = undo, Modifier.heightIn(min = 48.dp)) {
                Text(stringResource(R.string.undo), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
            }
        }
        return
    }
    Card(Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp), colors = CardDefaults.cardColors(containerColor = Glass.surface())) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Icon(icon, null, Modifier.size(24.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(title, style = MaterialTheme.typography.titleMedium)
                    if (detail != null) Text(detail, style = MaterialTheme.typography.bodyMedium)
                }
            }
            // ru | big font: second button drops to next line, never breaks a word
            androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = save, Modifier.heightIn(min = 52.dp)) {
                    Text(stringResource(verb), style = MaterialTheme.typography.titleMedium)
                }
                TextButton(onClick = drop, Modifier.heightIn(min = 52.dp)) {
                    Text(stringResource(R.string.ask_drop), style = MaterialTheme.typography.titleMedium)
                }
            }
        }
    }
}

/** way in from today */
@Composable
fun AskEntry(open: () -> Unit) {
    Surface(onClick = open, Modifier.fillMaxWidth(), shape = RoundedCornerShape(28.dp), color = MaterialTheme.colorScheme.surfaceVariant) {
        Row(Modifier.heightIn(min = 56.dp).padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Icon(Icons.Filled.AutoAwesome, null, tint = MaterialTheme.colorScheme.primary)
            Text(stringResource(R.string.ask_placeholder), style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

/** model writes some markdown anyway -> plain list */
private fun plain(text: String) = text.replace("**", "").replace(Regex("(?m)^\\s*[*-] +"), "• ")

private fun problemText(p: AskProblem) = when (p) {
    AskProblem.BUSY -> R.string.ask_busy
    AskProblem.QUOTA -> R.string.ask_quota
    AskProblem.BACKGROUND -> R.string.ask_background
    AskProblem.TOO_LONG -> R.string.ask_too_long
    AskProblem.UNAVAILABLE -> R.string.ask_gone
    AskProblem.DISK -> R.string.ask_disk
    AskProblem.UNCLEAR -> R.string.ask_unclear
    AskProblem.OTHER -> R.string.ask_failed
}

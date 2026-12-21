package io.github.quezka.quire

import android.Manifest
import android.content.Intent
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.layout.PaddingValues
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.runtime.CompositionLocalProvider
import dev.chrisbanes.haze.HazeState
import dev.chrisbanes.haze.haze
import io.github.quezka.quire.ui.LocalBottomInset
import io.github.quezka.quire.ui.glass
import io.github.quezka.quire.ui.glassStyle
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.material3.MaterialTheme
import androidx.compose.ui.graphics.Color
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Notes
import androidx.compose.material.icons.filled.CalendarViewWeek
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.GridView
import androidx.compose.material.icons.filled.Today
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import io.github.quezka.quire.ui.CoursesScreen
import io.github.quezka.quire.ui.FocusScreen
import io.github.quezka.quire.ui.MoreScreen
import io.github.quezka.quire.ui.Motion
import io.github.quezka.quire.ui.Motion.push
import io.github.quezka.quire.ui.NoteEditor
import io.github.quezka.quire.ui.NotesScreen
import io.github.quezka.quire.ui.QuireTheme
import io.github.quezka.quire.ui.SchoolScreen
import io.github.quezka.quire.ui.SettingsScreen
import io.github.quezka.quire.ui.SleepScreen
import io.github.quezka.quire.ui.WaterScreen
import io.github.quezka.quire.ui.TaskEditor
import io.github.quezka.quire.ui.TasksScreen
import io.github.quezka.quire.ui.TodayScreen
import io.github.quezka.quire.ui.WeekScreen
import io.github.quezka.quire.ui.WorkScreen
import java.time.LocalDate

/** Pages reached from the More tab. */
enum class Page { SCHOOL, WORK, FOCUS, SLEEP, WATER, MEDICINE, COURSES, SETTINGS, IDEAS, PASSWORDS, MEALS, ASK }

class MainActivity : ComponentActivity() {
    companion object {
        // Tabs are 0-4; 10 + a Page's position opens that page under More.
        const val TAB_SCHOOL = 10
        const val TAB_FOCUS = 12
        const val TAB_IDEAS = 18
        private const val ASKING = "ask:" // != any note uid
    }

    private var requested by mutableStateOf<Int?>(null)
    private var addTask by mutableStateOf(false) // from the widget's + button
    private var noteRequested by mutableStateOf<String?>(null) // from the notes widget

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        requested = intent?.let(::tabExtra)
        addTask = intent?.let(::newTaskExtra) == true
        noteRequested = intent?.getStringExtra("note")
        val container = container
        setContent {
            QuireTheme {
                val version by container.repository.version.collectAsState()
                var tab by rememberSaveable { mutableStateOf(0) }
                var page by rememberSaveable { mutableStateOf<Page?>(null) }
                var openNote by rememberSaveable { mutableStateOf<String?>(null) }
                var asking by rememberSaveable { mutableStateOf(false) } // over the tabs, like a note
                var editingTask by rememberSaveable { mutableStateOf<String?>(null) }
                var newTaskDue by rememberSaveable { mutableStateOf<LocalDate?>(null) }
                var newTask by rememberSaveable { mutableStateOf(false) }

                // Opened from a notification: go where it points.
                LaunchedEffect(requested) {
                    when (val r = requested) {
                        null -> Unit
                        in 0..4 -> { tab = r; page = null }
                        10 + Page.ASK.ordinal -> asking = true
                        else -> { tab = 4; page = Page.entries[r - 10]; asking = false }
                    }
                    requested = null
                }
                LaunchedEffect(noteRequested) {
                    noteRequested?.let { tab = 3; page = null; openNote = it.ifEmpty { null } }
                    noteRequested = null
                }
                LaunchedEffect(addTask) {
                    if (addTask) { newTaskDue = null; newTask = true; addTask = false }
                }
                AskForNotifications()

                BackHandler(enabled = asking) { asking = false }
                AnimatedContent(if (asking) ASKING else openNote, transitionSpec = { push(forward = targetState != null) },
                    label = "note") { note ->
                    if (note == ASKING) {
                        io.github.quezka.quire.ui.AskScreen(container.ask, container.repository.today()) { asking = false }
                    } else if (note != null) {
                        Scaffold(containerColor = Color.Transparent) { padding ->
                            // The editor lifts itself above the keyboard; the bar's own inset is already in `padding`.
                            Box(Modifier.padding(padding).consumeWindowInsets(padding)) {
                                NoteEditor(container.repository, version, note) { openNote = null }
                            }
                        }
                    } else {
                        val tabs = rememberPagerState(initialPage = tab) { 5 }
                        // The bar and the pages follow each other: a swipe changes the tab, a tap slides the pages.
                        LaunchedEffect(tab) { if (tabs.currentPage != tab) tabs.animateScrollToPage(tab) }
                        LaunchedEffect(tabs.settledPage) { tab = tabs.settledPage }
                        val pagesHaze = remember { HazeState() }
                        Scaffold(bottomBar = {
                            NavigationBar(containerColor = MaterialTheme.colorScheme.surfaceContainerHighest) {
                                val items = listOf(
                                    Triple(R.string.nav_today, Icons.Filled.Today, 0),
                                    Triple(R.string.nav_week, Icons.Filled.CalendarViewWeek, 1),
                                    Triple(R.string.nav_tasks, Icons.Filled.CheckCircle, 2),
                                    Triple(R.string.nav_notes, Icons.AutoMirrored.Filled.Notes, 3),
                                    Triple(R.string.nav_more, Icons.Filled.GridView, 4),
                                )
                                for ((label, icon, index) in items) {
                                    NavigationBarItem(selected = tabs.targetPage == index,
                                        onClick = { if (tab == index) page = null; tab = index },
                                        icon = { Icon(icon, null) }, label = { Text(stringResource(label)) })
                                }
                            }
                        }) { padding ->
                            Box(Modifier.padding(top = padding.calculateTopPadding()).fillMaxSize()) {
                              CompositionLocalProvider(LocalBottomInset provides padding.calculateBottomPadding()) {
                                HorizontalPager(tabs, Modifier.fillMaxSize(), beyondViewportPageCount = 1, key = { it }) { shown ->
                                    when (shown) {
                                        0 -> TodayScreen(container, version,
                                            openTask = { editingTask = it }, openAsk = { asking = true },
                                            newTask = { newTaskDue = it; newTask = true })
                                        1 -> WeekScreen(container.repository, version) { editingTask = it }
                                        2 -> TasksScreen(container.repository, version) { uid ->
                                            if (uid == null) { newTaskDue = null; newTask = true } else editingTask = uid
                                        }
                                        3 -> NotesScreen(container.repository, version) { openNote = it }
                                        else -> MorePages(container, version, page) { if (it == Page.ASK) asking = true else page = it }
                                    }
                                }
                              }
                            }
                        }
                    }
                }
                val task = editingTask
                if (task != null || newTask) {
                    TaskEditor(container.repository, task, defaultDue = if (newTask) newTaskDue else null) {
                        editingTask = null; newTask = false
                    }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        requested = tabExtra(intent)
        addTask = newTaskExtra(intent)
        noteRequested = intent.getStringExtra("note")
    }

    override fun onStop() {
        super.onStop()
        container.vault.lock() // app out of sight: vault locked
    }

    override fun onResume() {
        super.onResume()
        container.quiet.update()  // an alarm the phone swallowed is put right as soon as you look
        container.sync.syncNow() // pick up what changed on the computer
        container.focus.tick(announce = false)
        container.reminders.plan()
        container.hub.keepListening()
        container.vault.lockIfIdle() // listener dropped by the system -> bind again
    }
}

@Composable
private fun MorePages(container: Container, version: Int, page: Page?, open: (Page?) -> Unit) {
    BackHandler(enabled = page != null) { open(null) }
    AnimatedContent(page, transitionSpec = { push(forward = targetState != null) }, label = "page") { shown ->
        val back = { open(null) }
        // more pages: end above the nav bar (were drawn under it => last rows hidden, e.g. settings about)
        // consume => inner scaffolds no add the system bar inset again
        val bottom = if (shown == null) 0.dp else LocalBottomInset.current
        Box(Modifier.fillMaxSize().padding(bottom = bottom).consumeWindowInsets(PaddingValues(bottom = bottom))) {
        when (shown) {
            null -> MoreScreen(container, open)
            Page.SCHOOL -> SchoolScreen(container, version, back)
            Page.WORK -> WorkScreen(container.repository, version, back)
            Page.FOCUS -> FocusScreen(container, version, back)
            Page.SLEEP -> SleepScreen(container, version, back)
            Page.WATER -> WaterScreen(container, version, back)
            Page.MEDICINE -> io.github.quezka.quire.ui.MedicineScreen(container, version, back)
            Page.COURSES -> CoursesScreen(container.repository, version, back)
            Page.SETTINGS -> SettingsScreen(container, back)
            Page.IDEAS -> io.github.quezka.quire.ui.IdeasScreen(container, version, back)
            Page.PASSWORDS -> io.github.quezka.quire.ui.PasswordsScreen(container, back)
            Page.ASK -> Unit // drawn over the tabs
            Page.MEALS -> io.github.quezka.quire.ui.MealsScreen(container, version, back)
        }
        }
    }
}

/** Once, on Android 13+: ask to show notifications (reminders, focus, school news). */
@Composable
private fun AskForNotifications() {
    if (Build.VERSION.SDK_INT < 33) return
    var asked by rememberSaveable { mutableStateOf(false) }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}
    LaunchedEffect(Unit) {
        if (!asked) {
            asked = true
            launcher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }
}

// launcher shortcuts (res/xml/shortcuts.xml) can only carry strings; widgets and notifications send int/bool
private fun tabExtra(intent: android.content.Intent): Int? =
    (intent.extras?.get("tab")?.toString()?.toIntOrNull())?.takeIf { it >= 0 }

private fun newTaskExtra(intent: android.content.Intent): Boolean =
    intent.extras?.get("new_task")?.toString() == "true"

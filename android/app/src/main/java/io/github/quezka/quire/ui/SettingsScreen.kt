package io.github.quezka.quire.ui

import androidx.compose.runtime.key
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.clickable
import android.content.Intent
import android.os.Build
import android.provider.Settings as AndroidSettings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import io.github.quezka.quire.BuildConfig
import io.github.quezka.quire.Container
import io.github.quezka.quire.R
import io.github.quezka.quire.notify.ReminderSettings
import io.github.quezka.quire.sync.Backends
import io.github.quezka.quire.sync.CloudConfig
import io.github.quezka.quire.sync.DeviceLink
import io.github.quezka.quire.sync.SyncEngine
import io.github.quezka.quire.sync.SyncManager
import io.github.quezka.quire.update.Release
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.util.Locale

@Composable
fun SettingsScreen(container: Container, back: () -> Unit) {
    val sync = container.sync
    val state by sync.state.collectAsState()
    val status = state.status
    val context = LocalContext.current
    var signingOut by remember { mutableStateOf(false) }

    Column(Modifier.fillMaxSize()) {
        PageBar(stringResource(R.string.nav_settings), back)
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Panel(stringResource(R.string.sync), Modifier.animateContentSize(Motion.gentle())) {
                if (status.setUp) {
                    Text(stringResource(R.string.signed_in_as, status.email))
                    val last = status.lastSync?.atZone(ZoneId.systemDefault())?.format(
                        DateTimeFormatter.ofLocalizedDateTime(FormatStyle.SHORT).withLocale(Locale.getDefault()))
                    Hint(last?.let { stringResource(R.string.last_synced, it) } ?: stringResource(R.string.never_synced))
                    if (status.pending > 0) Hint(pluralStringResource(R.plurals.changes_waiting, status.pending, status.pending))
                    if (status.problem.isNotEmpty()) Text(syncMessage(context, status.problem),
                        color = MaterialTheme.colorScheme.error)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = sync::syncNow, enabled = !state.running) {
                            Text(stringResource(if (state.running) R.string.syncing else R.string.sync_now))
                        }
                        OutlinedButton(onClick = { signingOut = true }) { Text(stringResource(R.string.sign_out)) }
                    }
                } else {
                    if (status.problem.isNotEmpty()) Text(syncMessage(context, status.problem),
                        color = MaterialTheme.colorScheme.error)
                    LinkSetup(container)
                    SyncSetup(sync, status.projectId, status.email, status.backend)
                }
            }
            AssistantPanel(container)
            RemindersPanel(container)
            QuietPanel(container)
            if (!io.github.quezka.quire.BuildConfig.AI_PREVIEW) UpdatesPanel(container)
            CurrencyPanel(container)
            Panel(stringResource(R.string.about)) {
                Text(stringResource(R.string.version, BuildConfig.VERSION_NAME))
                Hint(stringResource(R.string.licence))
                val uri = LocalUriHandler.current
                TextButton(onClick = { uri.openUri("https://github.com/Quezka/quire") }) {
                    Text(stringResource(R.string.source_code))
                }
            }
        }
    }
    if (signingOut) ConfirmDialog(stringResource(R.string.sign_out_question),
        stringResource(R.string.sign_out), onConfirm = { sync.disconnect(); signingOut = false },
        onDismiss = { signingOut = false })
}

/** Scan the QR code the computer shows (Settings → Sync → Set up your phone). */
@Composable
private fun LinkSetup(container: Container) {
    val context = LocalContext.current
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    fun use(text: String?) {
        if (text == null) return
        val link = DeviceLink.parse(text)
        if (link == null) { error = context.getString(R.string.not_a_quire_code); return }
        busy = true; error = null
        container.sync.connectWithLink(link) { failure ->
            if (failure != null) { busy = false; error = syncMessage(context, failure.message); return@connectWithLink }
            val user = link.registerUser
            val password = link.registerPassword
            if (user != null && password != null) scope.launch {
                runCatching { withContext(Dispatchers.IO) { container.school.connect(user, password); container.syncSchool() } }
                busy = false
            } else busy = false
        }
    }
    val scanner = rememberLauncherForActivityResult(ScanContract()) { use(it.contents) }
    Hint(stringResource(R.string.link_help))
    Button(enabled = !busy, onClick = {
        scanner.launch(ScanOptions().setDesiredBarcodeFormats(ScanOptions.QR_CODE)
            .setPrompt(context.getString(R.string.scan_prompt)).setBeepEnabled(false).setOrientationLocked(false))
    }) {
        Icon(Icons.Filled.QrCodeScanner, null)
        Text("  " + stringResource(if (busy) R.string.connecting else R.string.scan_code))
    }
    error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    Hint(stringResource(R.string.or_by_hand))
}

@Composable
private fun SyncSetup(sync: SyncManager, project: String, email: String, backend: String) {
    val context = LocalContext.current
    // A new setup starts with a Quire server; one that was on Firebase shows what it used.
    var useServer by rememberSaveable { mutableStateOf(backend == Backends.SERVER || project.isEmpty()) }
    var address by rememberSaveable { mutableStateOf(if (backend == Backends.SERVER) project else "") }
    var invite by rememberSaveable { mutableStateOf("") }
    var projectId by rememberSaveable { mutableStateOf(if (backend == Backends.SERVER) "" else project) }
    var apiKey by rememberSaveable { mutableStateOf("") }
    var mail by rememberSaveable { mutableStateOf(email) }
    var password by rememberSaveable { mutableStateOf("") }
    var create by rememberSaveable { mutableStateOf(false) }
    var takeCloud by rememberSaveable { mutableStateOf(true) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    Hint(stringResource(R.string.sync_off))
    SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
        SegmentedButton(selected = useServer, onClick = { useServer = true },
            shape = SegmentedButtonDefaults.itemShape(0, 2)) { Text(stringResource(R.string.quire_server)) }
        SegmentedButton(selected = !useServer, onClick = { useServer = false },
            shape = SegmentedButtonDefaults.itemShape(1, 2)) { Text(stringResource(R.string.firebase)) }
    }
    if (useServer) {
        Hint(stringResource(R.string.server_help))
        OutlinedTextField(address, { address = it }, Modifier.fillMaxWidth(), singleLine = true,
            label = { Text(stringResource(R.string.server_address)) },
            placeholder = { Text("https://sync.example.com") },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri))
    } else {
        Hint(stringResource(R.string.sync_help))
        OutlinedTextField(projectId, { projectId = it }, Modifier.fillMaxWidth(), singleLine = true,
            label = { Text(stringResource(R.string.project_id)) })
        OutlinedTextField(apiKey, { apiKey = it }, Modifier.fillMaxWidth(), singleLine = true,
            label = { Text(stringResource(R.string.api_key)) })
    }
    SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
        SegmentedButton(selected = !create, onClick = { create = false },
            shape = SegmentedButtonDefaults.itemShape(0, 2)) { Text(stringResource(R.string.existing_account)) }
        SegmentedButton(selected = create, onClick = { create = true },
            shape = SegmentedButtonDefaults.itemShape(1, 2)) { Text(stringResource(R.string.new_account)) }
    }
    OutlinedTextField(mail, { mail = it }, Modifier.fillMaxWidth(), singleLine = true,
        label = { Text(stringResource(R.string.email)) },
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email))
    OutlinedTextField(password, { password = it }, Modifier.fillMaxWidth(), singleLine = true,
        label = { Text(stringResource(R.string.password)) },
        visualTransformation = PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password))
    AnimatedVisibility(create && useServer) {
        OutlinedTextField(invite, { invite = it }, Modifier.fillMaxWidth(), singleLine = true,
            label = { Text(stringResource(R.string.invite_code)) },
            supportingText = { Text(stringResource(R.string.invite_hint)) })
    }
    AnimatedVisibility(!create) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(takeCloud, { takeCloud = it })
            Text(stringResource(R.string.take_cloud_copy))
        }
    }
    error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    Button(enabled = !busy, onClick = {
        val problem = if (useServer) SyncEngine.checkServer(address, mail, password)
        else SyncEngine.check(projectId, apiKey, mail, password)
        if (problem != null) { error = syncMessage(context, problem); return@Button }
        busy = true; error = null
        val config = if (useServer) SyncEngine.serverConfig(address)!!
        else CloudConfig(projectId.trim(), apiKey.trim())
        sync.connect(config, mail, password, create, takeCloudCopy = !create && takeCloud,
            invite = invite) { failure ->
            busy = false
            error = failure?.let { syncMessage(context, it.message) }
        }
    }) { Text(stringResource(if (busy) R.string.connecting else R.string.connect)) }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun RemindersPanel(container: Container) {
    val context = LocalContext.current
    var settings by remember { mutableStateOf(container.reminders.settings()) }
    var allowed by remember { mutableStateOf(container.notifier.allowed()) }
    fun save(new: ReminderSettings) { settings = new; container.reminders.save(new) }
    LaunchedEffect(Unit) { allowed = container.notifier.allowed() }
    Panel(stringResource(R.string.reminders)) {
        if (!allowed) {
            Text(stringResource(R.string.notifications_off), color = MaterialTheme.colorScheme.error)
            OutlinedButton(onClick = {
                context.startActivity(Intent(AndroidSettings.ACTION_APP_NOTIFICATION_SETTINGS)
                    .putExtra(AndroidSettings.EXTRA_APP_PACKAGE, context.packageName))
            }) { Text(stringResource(R.string.allow_notifications)) }
        }
        Hint(stringResource(R.string.remind_me))
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            for (choice in ReminderSettings.CHOICES) FilterChip(settings.minutesBefore == choice,
                { save(settings.copy(minutesBefore = choice)) },
                label = { Text(when (choice) {
                    null -> stringResource(R.string.off)
                    0 -> stringResource(R.string.at_start)
                    else -> stringResource(R.string.minutes_before, choice)
                }) })
        }
        AnimatedVisibility(settings.minutesBefore != null) {
            Column {
                for ((label, value, set) in listOf(
                    Triple(R.string.for_events, settings.events) { v: Boolean -> settings.copy(events = v) },
                    Triple(R.string.for_classes, settings.classes) { v: Boolean -> settings.copy(classes = v) },
                    Triple(R.string.for_shifts, settings.shifts) { v: Boolean -> settings.copy(shifts = v) },
                )) Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(stringResource(label), Modifier.weight(1f))
                    Switch(value, { save(set(it)) })
                }
            }
        }
        if (Build.VERSION.SDK_INT >= 31 && !context.getSystemService(android.app.AlarmManager::class.java).canScheduleExactAlarms()) {
            Hint(stringResource(R.string.exact_alarms_off))
            TextButton(onClick = {
                context.startActivity(Intent(AndroidSettings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM,
                    android.net.Uri.parse("package:" + context.packageName)))
            }) { Text(stringResource(R.string.allow_exact_alarms)) }
        }
    }
}

@Composable
private fun AssistantPanel(container: Container) {
    val context = LocalContext.current
    val assistant = container.assistant
    val hub = container.hub
    var shown by remember { mutableStateOf(0) }
    var access by remember { mutableStateOf(hub.access()) }
    LaunchedEffect(Unit) { access = hub.access() }
    @Composable
    fun row(title: Int, hint: Int, on: Boolean, set: (Boolean) -> Unit) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(stringResource(title))
                Hint(stringResource(hint))
            }
            Switch(on, { set(it); shown++ })
        }
    }
    Panel(stringResource(R.string.assistant), Modifier.animateContentSize(Motion.gentle())) {
        key(shown) {
            row(R.string.assistant_glance, R.string.assistant_glance_hint, assistant.isOn("glance")) { assistant.set("glance", it) }
            if (assistant.isOn("glance")) {
                row(R.string.assistant_aod, R.string.assistant_aod_hint, assistant.onAlwaysOnDisplay) { assistant.onAlwaysOnDisplay = it }
                if (assistant.onAlwaysOnDisplay) {
                    if (Build.VERSION.SDK_INT < 36) Hint(stringResource(R.string.assistant_aod_old))
                    else if (!container.notifier.canPromote()) OutlinedButton(onClick = {
                        runCatching { context.startActivity(Intent("android.settings.APP_NOTIFICATION_PROMOTION_SETTINGS")
                            .putExtra(AndroidSettings.EXTRA_APP_PACKAGE, context.packageName)) }
                    }) { Text(stringResource(R.string.assistant_aod_allow)) }
                }
            }
            row(R.string.assistant_digest, R.string.assistant_digest_hint, assistant.isOn("digest")) { assistant.set("digest", it) }
            row(R.string.assistant_nudges, R.string.assistant_nudges_hint, assistant.isOn("nudges")) { assistant.set("nudges", it) }
            // your own times (were fixed at 7:30 / 21:30 / 15:00)
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TimeButton(stringResource(R.string.assistant_morning_at), assistant.morningAt, { assistant.setTime("morning_at", it); shown++ })
                TimeButton(stringResource(R.string.assistant_evening_at), assistant.eveningAt, { assistant.setTime("evening_at", it); shown++ })
                TimeButton(stringResource(R.string.assistant_nudge_at), assistant.nudgeAt, { assistant.setTime("nudge_at", it); shown++ })
            }
            row(R.string.hub, R.string.hub_hint, hub.enabled) { hub.enabled = it; assistant.plan() }
            if (hub.enabled) {
                if (!access) OutlinedButton(onClick = {
                    context.startActivity(Intent("android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS"))
                }) { Text(stringResource(R.string.hub_access)) }
                Text(stringResource(R.string.hub_batch))
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for (h in listOf(0, 1, 2, 3, 4)) FilterChip(hub.batchHours == h, { hub.batchHours = h; assistant.plan(); shown++ },
                        label = { Text(if (h == 0) stringResource(R.string.hub_batch_never) else hoursText(h * 60)) })
                }
                val apps = remember(shown) { hub.appsNamed() }
                if (apps.isNotEmpty()) {
                    var open by remember { mutableStateOf(false) }
                    var query by remember { mutableStateOf("") }
                    // folded by default <- long list crowded settings (user 2026-11-16)
                    Row(Modifier.fillMaxWidth().clickable { open = !open }.padding(vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Text(stringResource(R.string.hub_apps) + " (${apps.size})", Modifier.weight(1f),
                            style = MaterialTheme.typography.titleSmall)
                        androidx.compose.material3.Icon(if (open) Icons.Filled.KeyboardArrowUp else Icons.Filled.KeyboardArrowDown, null)
                    }
                    if (open && apps.size > 6) OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth(),
                        singleLine = true, placeholder = { Text(stringResource(R.string.hub_apps_search)) })
                    if (open) for ((pkg, label) in apps.filter { query.isBlank() || it.second.contains(query, true) }) {
                        val rule = hub.rule(pkg)
                        Row(Modifier.fillMaxWidth().clickable {
                            val next = io.github.quezka.quire.notify.Hub.Rule.entries.let { it[(it.indexOf(rule) + 1) % it.size] }
                            hub.setRule(pkg, next); shown++
                        }.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text(label, Modifier.weight(1f))
                            Text(stringResource(when (rule) {
                                io.github.quezka.quire.notify.Hub.Rule.PASS -> R.string.hub_rule_pass
                                io.github.quezka.quire.notify.Hub.Rule.HOLD -> R.string.hub_rule_hold
                                io.github.quezka.quire.notify.Hub.Rule.MUTE -> R.string.hub_rule_mute
                            }), color = MaterialTheme.colorScheme.primary)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun QuietPanel(container: Container) {
    val context = LocalContext.current
    var settings by remember { mutableStateOf(container.quiet.settings()) }
    var access by remember { mutableStateOf(container.quiet.hasAccess()) }
    fun save(new: io.github.quezka.quire.domain.QuietSettings) { settings = new; container.quiet.save(new) }
    LaunchedEffect(Unit) { access = container.quiet.hasAccess() }
    Panel(stringResource(R.string.quiet_title)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(stringResource(R.string.quiet_switch), Modifier.weight(1f))
            Switch(settings.enabled, { save(settings.copy(enabled = it)) })
        }
        AnimatedVisibility(settings.enabled) {
            Column {
                if (!access) {
                    Text(stringResource(R.string.quiet_no_access), color = MaterialTheme.colorScheme.error)
                    OutlinedButton(onClick = {
                        context.startActivity(Intent(AndroidSettings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS))
                    }) { Text(stringResource(R.string.quiet_allow)) }
                }
                for ((label, value, set) in listOf(
                    Triple(R.string.for_classes, settings.classes) { v: Boolean -> settings.copy(classes = v) },
                    Triple(R.string.for_events, settings.events) { v: Boolean -> settings.copy(events = v) },
                    Triple(R.string.quiet_marked_only, settings.markedOnly) { v: Boolean -> settings.copy(markedOnly = v) },
                    Triple(R.string.for_shifts, settings.shifts) { v: Boolean -> settings.copy(shifts = v) },
                )) Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(stringResource(label), Modifier.weight(1f))
                    Switch(value, { save(set(it)) })
                }
            }
        }
        Hint(stringResource(R.string.quiet_hint))
    }
}

@Composable
private fun UpdatesPanel(container: Container) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var checking by remember { mutableStateOf(false) }
    var release by remember { mutableStateOf<Release?>(null) }
    var message by remember { mutableStateOf<String?>(null) }
    var progress by remember { mutableFloatStateOf(-1f) }
    Panel(stringResource(R.string.updates), Modifier.animateContentSize(Motion.gentle())) {
        val found = release
        if (found == null) {
            Button(enabled = !checking, onClick = {
                checking = true; message = null
                scope.launch {
                    val result = runCatching { withContext(Dispatchers.IO) { container.updater.check() } }
                    checking = false
                    result.onSuccess { release = it; if (it == null) message = context.getString(R.string.up_to_date) }
                        .onFailure { message = it.message }
                }
            }) { Text(stringResource(if (checking) R.string.checking else R.string.check_for_updates)) }
        } else {
            Text(stringResource(R.string.update_available, found.version))
            if (progress >= 0) LinearProgressIndicator({ progress }, Modifier.fillMaxWidth())
            Button(enabled = progress < 0, onClick = {
                progress = 0f
                scope.launch {
                    val result = runCatching {
                        withContext(Dispatchers.IO) { container.updater.install(found) { p -> progress = p } }
                    }
                    progress = -1f
                    result.onFailure { message = it.message }
                }
            }) { Text(stringResource(R.string.download_and_install)) }
        }
        message?.let { Hint(it) }
    }
}

@Composable
private fun CurrencyPanel(container: Container) {
    var code by remember { mutableStateOf(container.settings.get("currency") ?: "EUR") }
    var shown by remember { mutableIntStateOf(0) }
    Panel(stringResource(R.string.currency)) {
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            for (c in listOf("EUR", "USD", "GBP", "CHF", "RUB")) FilterChip(code == c, {
                code = c; container.settings.set("currency", c); currencyCode = c; shown++
            }, label = { Text(c) })
        }
        Hint(stringResource(R.string.currency_example, money(12.5)).let { if (shown >= 0) it else it })
    }
}

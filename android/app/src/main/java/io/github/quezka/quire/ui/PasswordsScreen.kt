package io.github.quezka.quire.ui

import android.content.ClipData
import android.content.ClipDescription
import android.content.ClipboardManager
import android.os.Build
import android.os.PersistableBundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.Button
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.SnackbarResult
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import io.github.quezka.quire.Container
import io.github.quezka.quire.R
import io.github.quezka.quire.domain.Login
import io.github.quezka.quire.domain.Passwords
import io.github.quezka.quire.vault.Vault
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private const val CLIPBOARD_MS = 30_000L

/** Passwords on this phone only (encrypted, never synced). No screenshots while open; locks when the app goes away. */
@Composable
fun PasswordsScreen(container: Container, back: () -> Unit) {
    val vault = container.vault
    val context = LocalContext.current
    val activity = context as? ComponentActivity
    DisposableEffect(Unit) {
        activity?.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        onDispose { activity?.window?.clearFlags(WindowManager.LayoutParams.FLAG_SECURE) }
    }
    var version by remember { mutableIntStateOf(0) }
    var editing by remember { mutableStateOf<Login?>(null) }
    var creating by remember { mutableStateOf(false) }
    val snackbar = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()
    fun say(message: String, undo: (() -> Unit)? = null) = scope.launch {
        snackbar.currentSnackbarData?.dismiss()
        val r = snackbar.showSnackbar(message, actionLabel = undo?.let { context.getString(R.string.undo) })
        if (r == SnackbarResult.ActionPerformed) undo?.invoke()
    }
    fun copy(text: String, message: Int) {
        if (text.isEmpty()) return
        val board = context.getSystemService(ClipboardManager::class.java)
        val clip = ClipData.newPlainText("Quire", text)
        if (Build.VERSION.SDK_INT >= 33) clip.description.extras = PersistableBundle().apply {
            putBoolean(ClipDescription.EXTRA_IS_SENSITIVE, true) // keyboard previews hide it
        }
        board.setPrimaryClip(clip)
        vault.touch()
        say(context.getString(message))
        scope.launch {
            delay(CLIPBOARD_MS)
            if (board.primaryClip?.getItemAt(0)?.text?.toString() == text) {
                if (Build.VERSION.SDK_INT >= 28) board.clearPrimaryClip() else board.setPrimaryClip(ClipData.newPlainText("", ""))
            }
        }
    }
    LaunchedEffect(version) { // idle lock while the screen stays open
        while (vault.unlocked) { delay(15_000); if (vault.lockIfIdle()) { editing = null; version++ } }
    }

    Scaffold(snackbarHost = { SnackbarHost(snackbar) }, containerColor = MaterialTheme.colorScheme.background,
        floatingActionButton = {
            if (vault.unlocked && editing == null) FloatingActionButton(onClick = { creating = true; editing = Login("", "") }) {
                Icon(Icons.Filled.Add, stringResource(R.string.add))
            }
        }) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).imePadding()) {
            PageBar(stringResource(R.string.nav_passwords), { if (editing != null) editing = null else back() }) {
                if (vault.unlocked) IconButton(onClick = { vault.lock(); editing = null; version++ }) {
                    Icon(Icons.Filled.Lock, stringResource(R.string.vault_lock))
                }
            }
            val e = editing
            when {
                !vault.unlocked -> Locked(vault) { version++ }
                e != null -> Editor(e, copy = ::copy, close = { editing = null; creating = false; version++ },
                    delete = if (creating) null else ({
                        vault.delete(e.id); editing = null; version++
                        say(context.getString(R.string.vault_deleted)) { vault.restore(e); version++ }
                    })) { l ->
                    try {
                        vault.save(l.id.ifEmpty { null }, l.title, l.username, l.password, l.url, l.notes)
                        editing = null; creating = false; version++
                        say(context.getString(R.string.vault_saved))
                    } catch (p: Vault.Problem) { say(context.getString(problem(p.reason))) }
                }
                else -> LoginList(vault, version, open = { creating = false; editing = it }, copy = ::copy)
            }
        }
    }
}

private fun problem(r: Vault.Reason) = when (r) {
    Vault.Reason.SHORT -> R.string.vault_short
    Vault.Reason.DIFFERENT -> R.string.vault_different
    Vault.Reason.WRONG -> R.string.vault_wrong
    Vault.Reason.EXISTS -> R.string.vault_exists
    Vault.Reason.DAMAGED -> R.string.vault_damaged
    Vault.Reason.LOCKED -> R.string.vault_locked
    Vault.Reason.NO_NAME -> R.string.vault_no_name
}

@Composable
private fun Locked(vault: Vault, opened: () -> Unit) {
    val new = !vault.exists()
    var master by remember { mutableStateOf("") }
    var again by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<Int?>(null) }
    fun go() {
        try {
            if (new) vault.create(master, again) else vault.unlock(master)
            master = ""; again = ""; error = null; opened()
        } catch (p: Vault.Problem) { error = problem(p.reason) }
    }
    Column(Modifier.fillMaxWidth().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(stringResource(if (new) R.string.vault_make else R.string.vault_unlock_title), style = MaterialTheme.typography.headlineSmall)
        Text(stringResource(if (new) R.string.vault_make_hint else R.string.vault_unlock_hint),
            color = MaterialTheme.colorScheme.onSurfaceVariant)
        val keys = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done)
        OutlinedTextField(master, { master = it }, Modifier.fillMaxWidth(), label = { Text(stringResource(R.string.vault_master)) },
            visualTransformation = PasswordVisualTransformation(), singleLine = true, keyboardOptions = keys,
            keyboardActions = KeyboardActions(onDone = { go() }))
        if (new) OutlinedTextField(again, { again = it }, Modifier.fillMaxWidth(), label = { Text(stringResource(R.string.vault_master_again)) },
            visualTransformation = PasswordVisualTransformation(), singleLine = true, keyboardOptions = keys,
            keyboardActions = KeyboardActions(onDone = { go() }))
        error?.let { Text(stringResource(it), color = MaterialTheme.colorScheme.error) }
        Button(onClick = ::go, Modifier.fillMaxWidth()) { Text(stringResource(if (new) R.string.vault_create else R.string.vault_unlock)) }
    }
}

@Composable
private fun LoginList(vault: Vault, version: Int, open: (Login) -> Unit, copy: (String, Int) -> Unit) {
    var query by remember { mutableStateOf("") }
    val all = remember(version, query) { vault.logins(query) }
    OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth().padding(16.dp, 0.dp, 16.dp, 8.dp),
        leadingIcon = { Icon(Icons.Filled.Search, null) }, singleLine = true, placeholder = { Text(stringResource(R.string.vault_search)) })
    if (all.isEmpty()) Text(stringResource(R.string.vault_empty), Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
    LazyColumn(Modifier.fillMaxSize(), contentPadding = androidx.compose.foundation.layout.PaddingValues(bottom = 96.dp)) {
        items(all, key = { it.id }) { l ->
            Row(Modifier.fillMaxWidth().clickable { open(l) }.padding(16.dp, 10.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(l.title, style = MaterialTheme.typography.titleMedium)
                    if (l.username.isNotEmpty()) Text(l.username, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                IconButton(onClick = { copy(l.password, R.string.vault_password_copied) }) {
                    Icon(Icons.Filled.ContentCopy, stringResource(R.string.vault_copy_password))
                }
            }
        }
    }
}

@Composable
private fun Editor(start: Login, copy: (String, Int) -> Unit, close: () -> Unit, delete: (() -> Unit)?, save: (Login) -> Unit) {
    var title by remember { mutableStateOf(start.title) }
    var user by remember { mutableStateOf(start.username) }
    var pass by remember { mutableStateOf(start.password) }
    var url by remember { mutableStateOf(start.url) }
    var notes by remember { mutableStateOf(start.notes) }
    var shown by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        OutlinedTextField(title, { title = it }, Modifier.fillMaxWidth(), label = { Text(stringResource(R.string.vault_name)) }, singleLine = true)
        OutlinedTextField(user, { user = it }, Modifier.fillMaxWidth(), label = { Text(stringResource(R.string.vault_username)) }, singleLine = true,
            trailingIcon = { IconButton(onClick = { copy(user, R.string.vault_username_copied) }) { Icon(Icons.Filled.ContentCopy, null) } })
        OutlinedTextField(pass, { pass = it }, Modifier.fillMaxWidth(), label = { Text(stringResource(R.string.vault_password)) }, singleLine = true,
            visualTransformation = if (shown) VisualTransformation.None else PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
            trailingIcon = {
                Row {
                    IconButton(onClick = { shown = !shown }) { Icon(if (shown) Icons.Filled.VisibilityOff else Icons.Filled.Visibility, null) }
                    IconButton(onClick = { copy(pass, R.string.vault_password_copied) }) { Icon(Icons.Filled.ContentCopy, null) }
                }
            })
        Row(verticalAlignment = Alignment.CenterVertically) {
            val levels = listOf(R.string.vault_very_weak, R.string.vault_weak, R.string.vault_fair, R.string.vault_good, R.string.vault_strong)
            if (pass.isNotEmpty()) Text(stringResource(levels[Passwords.strength(pass)]), Modifier.weight(1f),
                color = MaterialTheme.colorScheme.onSurfaceVariant) else Spacer(Modifier.weight(1f))
            TextButton(onClick = { pass = Passwords.generate(); shown = true }) { Text(stringResource(R.string.vault_generate)) }
        }
        OutlinedTextField(url, { url = it }, Modifier.fillMaxWidth(), label = { Text(stringResource(R.string.vault_website)) }, singleLine = true)
        OutlinedTextField(notes, { notes = it }, Modifier.fillMaxWidth().height(120.dp), label = { Text(stringResource(R.string.vault_notes)) })
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = close, Modifier.weight(1f)) { Text(stringResource(R.string.cancel)) }
            Button(onClick = { save(start.copy(title = title, username = user, password = pass, url = url, notes = notes)) }, Modifier.weight(1f)) {
                Text(stringResource(R.string.vault_save))
            }
        }
        if (delete != null) TextButton(onClick = delete) { Text(stringResource(R.string.delete), color = MaterialTheme.colorScheme.error) }
    }
}

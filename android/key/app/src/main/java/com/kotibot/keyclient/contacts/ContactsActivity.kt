package com.kotibot.keyclient.contacts

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.kotibot.keyclient.ui.theme.kotiBotColors
import com.kotibot.keyclient.ui.theme.kotiBotTheme
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private data class Entry(val href: String?, val etag: String?, val contact: Contact)

class ContactsActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { kotiBotTheme { Surface(Modifier.fillMaxSize().safeDrawingPadding(), color = kotiBotColors.Background) { ContactsApp() } } }
    }
}

@Composable
private fun fieldColors() = TextFieldDefaults.colors(
    focusedContainerColor = kotiBotColors.Background2,
    unfocusedContainerColor = kotiBotColors.Background2,
    focusedIndicatorColor = androidx.compose.ui.graphics.Color.Transparent,
    unfocusedIndicatorColor = androidx.compose.ui.graphics.Color.Transparent
)

@Composable
private fun ContactsApp() {
    val context = LocalContext.current
    val settings = remember { ContactsSettings(context) }
    val scope = rememberCoroutineScope()
    var signedIn by remember { mutableStateOf(settings.isSignedIn) }
    var entries by remember { mutableStateOf<List<Entry>>(emptyList()) }
    var loading by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf("") }
    var editing by remember { mutableStateOf<Entry?>(null) }
    var query by remember { mutableStateOf("") }

    fun client() = CardDavClient(settings.host, settings.email, settings.password)

    fun fail(error: Exception) {
        message = if (error is CardDavException) error.message.orEmpty() else "Could not reach ${settings.host}. Are you on the home network?"
        if (error is CardDavException && error.code == 401) signedIn = false
    }

    fun refresh() {
        scope.launch {
            loading = true
            message = ""
            try {
                entries = withContext(Dispatchers.IO) { client().list() }.map { (card, contact) -> Entry(card.href, card.etag, contact) }
            } catch (error: Exception) {
                fail(error)
            }
            loading = false
        }
    }

    LaunchedEffect(signedIn) { if (signedIn) refresh() }

    if (!signedIn) {
        SignIn(settings) { signedIn = true }
        return
    }

    editing?.let { entry ->
        BackHandler { editing = null }
        Editor(
            entry = entry,
            onBack = { editing = null },
            onSave = { contact ->
                scope.launch {
                    try {
                        withContext(Dispatchers.IO) { client().save(contact, entry.href, entry.etag) }
                        editing = null
                        refresh()
                    } catch (error: Exception) { fail(error); editing = null }
                }
            },
            onDelete = if (entry.href == null) null else ({
                scope.launch {
                    try {
                        withContext(Dispatchers.IO) { client().delete(entry.href, entry.etag) }
                        editing = null
                        refresh()
                    } catch (error: Exception) {
                        fail(error)
                        editing = null
                    }
                }
                Unit
            })
        )
        return
    }

    Column(Modifier.fillMaxSize().padding(16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Contacts", style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
            IconButton(onClick = { refresh() }) { Icon(Icons.Default.Refresh, "Refresh") }
            IconButton(onClick = { editing = Entry(null, null, Contact()) }) { Icon(Icons.Default.Add, "Add contact") }
        }
        TextField(
            value = query, onValueChange = { query = it }, singleLine = true, colors = fieldColors(),
            placeholder = { Text("Search") }, modifier = Modifier.fillMaxWidth()
        )
        if (message.isNotEmpty()) Text(message, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(vertical = 8.dp))
        if (loading) LinearProgressIndicator(Modifier.fillMaxWidth().padding(vertical = 8.dp))

        val shown = entries.filter { entry ->
            val c = entry.contact
            query.isBlank() || (listOf(c.name, c.organization) + c.phones + c.emails).any { it.contains(query, ignoreCase = true) }
        }

        LazyColumn(Modifier.fillMaxSize().padding(top = 8.dp)) {
            items(shown, key = { it.href ?: it.contact.uid }) { entry ->
                Column(
                    Modifier.fillMaxWidth().padding(vertical = 2.dp).background(kotiBotColors.Background2)
                        .clickable { editing = entry }.padding(12.dp)
                ) {
                    Text(entry.contact.title)
                    val detail = (entry.contact.phones.take(1) + entry.contact.emails.take(1)).joinToString("  ")
                    if (detail.isNotEmpty()) Text(detail, color = kotiBotColors.TextSubdued, style = MaterialTheme.typography.bodySmall)
                }
            }
            if (!loading && shown.isEmpty()) item { Text("No contacts", color = kotiBotColors.TextSubdued, modifier = Modifier.padding(12.dp)) }
        }
    }
}

@Composable
private fun SignIn(settings: ContactsSettings, onDone: () -> Unit) {
    val scope = rememberCoroutineScope()
    var host by rememberSaveable { mutableStateOf(settings.host) }
    var email by rememberSaveable { mutableStateOf(settings.email) }
    var password by rememberSaveable { mutableStateOf("") }
    var message by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }

    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Contacts", style = MaterialTheme.typography.headlineSmall)
        Text("Use your KotiBot email and the device password from Settings → Contacts on the dashboard.", color = kotiBotColors.TextSubdued)
        TextField(host, { host = it }, label = { Text("Server") }, singleLine = true, colors = fieldColors(), modifier = Modifier.fillMaxWidth())
        TextField(email, { email = it }, label = { Text("Email") }, singleLine = true, colors = fieldColors(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email), modifier = Modifier.fillMaxWidth())
        TextField(password, { password = it }, label = { Text("Device password") }, singleLine = true, colors = fieldColors(),
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password), modifier = Modifier.fillMaxWidth())
        if (message.isNotEmpty()) Text(message, color = MaterialTheme.colorScheme.error)
        Button(enabled = !busy && host.isNotBlank() && email.isNotBlank() && password.isNotEmpty(), onClick = {
            scope.launch {
                busy = true
                message = ""
                try {
                    withContext(Dispatchers.IO) { CardDavClient(host, email, password).check() }
                    settings.host = host
                    settings.email = email
                    settings.password = password
                    onDone()
                } catch (error: Exception) {
                    message = if (error is CardDavException) error.message.orEmpty() else "Could not reach $host. Are you on the home network?"
                }
                busy = false
            }
        }) { Text(if (busy) "Checking…" else "Sign in") }
    }
}

@Composable
private fun Editor(entry: Entry, onBack: () -> Unit, onSave: (Contact) -> Unit, onDelete: (() -> Unit)?) {
    val original = entry.contact
    var name by remember { mutableStateOf(original.name) }
    var phones by remember { mutableStateOf(original.phones.joinToString("\n")) }
    var emails by remember { mutableStateOf(original.emails.joinToString("\n")) }
    var organization by remember { mutableStateOf(original.organization) }
    var note by remember { mutableStateOf(original.note) }
    var confirmDelete by remember { mutableStateOf(false) }

    fun lines(text: String) = text.lines().map { it.trim() }.filter { it.isNotEmpty() }
    val contact = original.copy(name = name.trim(), phones = lines(phones), emails = lines(emails), organization = organization.trim(), note = note.trim())
    val canSave = contact.name.isNotEmpty() || contact.phones.isNotEmpty() || contact.emails.isNotEmpty()

    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = onBack) { Icon(Icons.Default.ArrowBack, "Back") }
            Text(if (entry.href == null) "New contact" else "Edit contact", style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
            if (onDelete != null) IconButton(onClick = { confirmDelete = true }) { Icon(Icons.Default.Delete, "Delete") }
        }
        TextField(name, { name = it }, label = { Text("Name") }, singleLine = true, colors = fieldColors(), modifier = Modifier.fillMaxWidth())
        TextField(phones, { phones = it }, label = { Text("Phones, one per line") }, colors = fieldColors(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone), modifier = Modifier.fillMaxWidth())
        TextField(emails, { emails = it }, label = { Text("Emails, one per line") }, colors = fieldColors(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email), modifier = Modifier.fillMaxWidth())
        TextField(organization, { organization = it }, label = { Text("Organization") }, singleLine = true, colors = fieldColors(), modifier = Modifier.fillMaxWidth())
        TextField(note, { note = it }, label = { Text("Note") }, colors = fieldColors(), modifier = Modifier.fillMaxWidth())
        Button(enabled = canSave, onClick = { onSave(contact) }) { Text("Save") }
    }

    if (confirmDelete && onDelete != null) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            title = { Text("Delete ${original.title}?") },
            confirmButton = { TextButton(onClick = { confirmDelete = false; onDelete() }) { Text("Delete") } },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("Cancel") } }
        )
    }
}

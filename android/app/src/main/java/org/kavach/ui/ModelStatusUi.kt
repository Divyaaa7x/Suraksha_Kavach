package org.kavach.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import org.kavach.model.LinearModel
import org.kavach.model.ModelState
import org.kavach.model.ModelWork

private fun label(state: ModelState): String = when (state) {
    ModelState.NOT_CHECKED -> "Not checked yet"
    ModelState.MANIFEST_FETCHING -> "Checking for the model…"
    ModelState.MANIFEST_INVALID -> "Model list rejected"
    ModelState.PENDING_NETWORK -> "Waiting for network"
    ModelState.QUEUED -> "Queued"
    ModelState.DOWNLOADING -> "Downloading"
    ModelState.PAUSED -> "Paused"
    ModelState.VERIFYING -> "Verifying"
    ModelState.READY -> "Ready"
    ModelState.FAILED_RETRYABLE -> "Failed · will retry"
    ModelState.FAILED_PERMANENT -> "Failed"
    ModelState.INCOMPATIBLE -> "Needs a newer app"
    ModelState.INSUFFICIENT_STORAGE -> "Not enough storage"
    ModelState.ROLLBACK_ACTIVE -> "Using the previous model"
}

private fun size(bytes: Long) =
    if (bytes >= 1_000_000) "%.1f MB".format(bytes / 1_000_000.0) else "${(bytes + 999) / 1000} kB"

/** Download status of the text model, shown on the Regions page. */
@Composable
fun ModelCard() {
    val context = LocalContext.current
    val store = remember { ModelWork.store(context) }
    val s by store.status.collectAsState()
    Column(Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
        Text("Report category model", fontWeight = FontWeight.SemiBold, fontSize = 17.sp)
        Text("Suggests a category for report notes, on this phone. " +
            if (s.expectedBytes > 0) "Download size ${size(s.expectedBytes)}." else "Download size not known yet.",
            fontSize = 13.sp)
        Text(label(s.state) + (s.active?.let { " · version ${it.version} installed" } ?: ""), fontSize = 13.sp)
        if (s.detail.isNotEmpty()) Text(s.detail, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (s.state == ModelState.DOWNLOADING && s.expectedBytes > 0) LinearProgressIndicator(
            progress = { s.downloadedBytes.toFloat() / s.expectedBytes },
            modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Wi-Fi only", Modifier.weight(1f), fontSize = 13.sp)
            Switch(checked = s.wifiOnly, onCheckedChange = { ModelWork.setWifiOnly(context, it) })
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { ModelWork.retry(context) }) {
                Text(if (s.paused) "Resume" else if (s.state == ModelState.READY) "Check now" else "Retry")
            }
            if (!s.paused && s.state != ModelState.READY) TextButton(onClick = { ModelWork.pause(context) }) {
                Text("Pause")
            }
        }
    }
}

/** A suggestion under the report note. It is never saved and never changes a crossing's status. */
@Composable
fun CategorySuggestion(note: String) {
    if (note.isBlank()) return
    val context = LocalContext.current
    val store = remember { ModelWork.store(context) }
    val status by store.status.collectAsState()
    val text by produceState("Checking category…", note, status.active) {
        delay(300)
        value = withContext(Dispatchers.Default) {
            val loaded = store.model()
            if (loaded == null) "Category suggestion: model unavailable" else {
                val guess = loaded.model.predict(note).label
                val shown = if (guess == LinearModel.UNKNOWN) "UNKNOWN (not confident)" else guess
                "Suggested category: $shown · model ${loaded.version} · suggestion only"
            }
        }
    }
    Text(text, Modifier.padding(top = 4.dp), fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

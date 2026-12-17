package io.github.glili35.racecontrol.pilote

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import io.github.glili35.racecontrol.core.ConnectionCheck
import io.github.glili35.racecontrol.core.Gt7Receiver
import io.github.glili35.racecontrol.core.Invitation
import io.github.glili35.racecontrol.core.InvitationException
import kotlinx.coroutines.delay
import java.util.Locale

@Composable
fun PiloteApp(
    settings: Settings,
    onStart: () -> Unit,
    onStop: () -> Unit,
    onCheck: (String, (ConnectionCheck) -> Unit) -> Unit,
    readClipboard: () -> String?,
) {
    val state by PilotController.state.collectAsStateWithLifecycle()
    var invitationText by remember { mutableStateOf(settings.invitation) }
    var ps5Ip by remember { mutableStateOf(settings.ps5Ip) }
    val parsed = remember(invitationText) {
        if (invitationText.isBlank()) null
        else try { Result.success(Invitation.parse(invitationText)) } catch (e: InvitationException) { Result.failure(e) }
    }
    val invitation = parsed?.getOrNull()
    val car = state.car ?: invitation?.car

    // L'écran reste allumé pendant la transmission pour lire les messages.
    val view = LocalView.current
    DisposableEffect(state.running) {
        view.keepScreenOn = state.running
        onDispose { view.keepScreenOn = false }
    }

    Box(Modifier.fillMaxSize().background(Palette.Background).safeDrawingPadding(), contentAlignment = Alignment.TopCenter) {
        Column(
            Modifier.widthIn(max = 760.dp).fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Header(car)
            state.note?.let { NoteBanner(it, PilotController::dismissNote) }
            state.error?.let { Message(it, Palette.Danger) }
            if (state.running) {
                Running(state, onStop)
            } else {
                Setup(
                    invitationText = invitationText,
                    onInvitation = { invitationText = it; settings.invitation = it },
                    parsed = parsed,
                    ps5Ip = ps5Ip,
                    onPs5Ip = { ps5Ip = it; settings.ps5Ip = it },
                    onStart = onStart,
                    onCheck = onCheck,
                    readClipboard = readClipboard,
                )
            }
        }
    }
}

@Composable
private fun Header(car: Int?) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text("Race Control", color = Palette.Text, fontSize = 24.sp, fontWeight = FontWeight.ExtraBold)
            Text("Poste pilote", color = Palette.Muted, fontSize = 14.sp)
        }
        if (car != null) {
            Box(
                Modifier.background(Palette.car(car).copy(alpha = 0.18f), RoundedCornerShape(10.dp))
                    .border(2.dp, Palette.car(car), RoundedCornerShape(10.dp)).padding(horizontal = 14.dp, vertical = 6.dp),
            ) {
                Text("Voiture $car", color = Palette.car(car), fontWeight = FontWeight.Bold, fontSize = 18.sp)
            }
        }
    }
}

@Composable
private fun Card(content: @Composable () -> Unit) {
    Column(
        Modifier.fillMaxWidth().background(Palette.Panel, RoundedCornerShape(14.dp))
            .border(1.dp, Palette.Border, RoundedCornerShape(14.dp)).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) { content() }
}

@Composable
private fun Message(text: String, color: Color) {
    Box(
        Modifier.fillMaxWidth().background(color.copy(alpha = 0.14f), RoundedCornerShape(10.dp))
            .border(1.dp, color.copy(alpha = 0.6f), RoundedCornerShape(10.dp)).padding(12.dp)
            .semantics { liveRegion = LiveRegionMode.Polite },
    ) { Text(text, color = Palette.Text) }
}

@Composable
private fun NoteBanner(note: EngineerNote, onDismiss: () -> Unit) {
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(note) {
        while (true) {
            now = System.currentTimeMillis()
            delay(1000)
        }
    }
    val age = ((now - note.receivedAtMillis) / 1000).coerceAtLeast(0)
    val fresh = age < 30
    Column(
        Modifier.fillMaxWidth()
            .background(if (fresh) Palette.NoteBackground else Palette.Raised, RoundedCornerShape(14.dp))
            .border(2.dp, if (fresh) Palette.Warning else Palette.Border, RoundedCornerShape(14.dp))
            .padding(16.dp)
            .semantics { liveRegion = LiveRegionMode.Assertive },
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("INGÉNIEUR · ${ago(age)}", color = Palette.NoteTime, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            TextButton(onClick = onDismiss) { Text("OK", color = Palette.NoteText, fontWeight = FontWeight.Bold) }
        }
        Text(note.text, color = Palette.NoteText, fontSize = 30.sp, fontWeight = FontWeight.ExtraBold, lineHeight = 36.sp)
    }
}

private fun ago(seconds: Long) = when {
    seconds < 5 -> "à l’instant"
    seconds < 60 -> "il y a $seconds s"
    else -> "il y a ${seconds / 60} min"
}

@Composable
private fun Setup(
    invitationText: String,
    onInvitation: (String) -> Unit,
    parsed: Result<Invitation>?,
    ps5Ip: String,
    onPs5Ip: (String) -> Unit,
    onStart: () -> Unit,
    onCheck: (String, (ConnectionCheck) -> Unit) -> Unit,
    readClipboard: () -> String?,
) {
    var check by remember(invitationText) { mutableStateOf<ConnectionCheck?>(null) }
    var checking by remember { mutableStateOf(false) }
    val ipValid = ps5Ip.isBlank() || Gt7Receiver.isIpv4(ps5Ip.trim())
    val invitation = parsed?.getOrNull()

    Card {
        Text("1. Invitation de l’ingénieur", color = Palette.Text, fontWeight = FontWeight.Bold, fontSize = 17.sp)
        Text("Ton ingénieur copie l’invitation de ta voiture et te l’envoie. Colle-la ici.", color = Palette.Muted)
        OutlinedTextField(
            value = invitationText,
            onValueChange = onInvitation,
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
            label = { Text("Invitation (gt7rc://… ou gt7relay://…)") },
            visualTransformation = PasswordVisualTransformation(),
            isError = parsed?.isFailure == true,
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { readClipboard()?.let { onInvitation(it.trim()) } }) { Text("Coller") }
            if (invitationText.isNotEmpty()) OutlinedButton(onClick = { onInvitation("") }) { Text("Effacer") }
        }
        when {
            invitation != null -> Text("✓ ${invitation.summary}", color = Palette.Good)
            parsed?.isFailure == true -> Text(parsed.exceptionOrNull()?.message ?: "Invitation invalide", color = Palette.Danger)
        }
    }

    Card {
        Text("2. PlayStation 5", color = Palette.Text, fontWeight = FontWeight.Bold, fontSize = 17.sp)
        Text(
            "Le téléphone doit être sur le même Wi-Fi que la PS5. Laisse l’adresse vide : la console est trouvée automatiquement.",
            color = Palette.Muted,
        )
        OutlinedTextField(
            value = ps5Ip,
            onValueChange = onPs5Ip,
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
            label = { Text("Adresse IP de la PS5 (facultatif)") },
            placeholder = { Text("ex. 192.168.1.30") },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
            isError = !ipValid,
            supportingText = {
                Text(if (ipValid) "PS5 : Paramètres › Réseau › État de la connexion" else "Adresse IPv4 attendue, par exemple 192.168.1.30")
            },
        )
    }

    Card {
        Text("3. Transmission", color = Palette.Text, fontWeight = FontWeight.Bold, fontSize = 17.sp)
        OutlinedButton(
            enabled = invitation != null && !checking,
            onClick = {
                checking = true
                check = null
                onCheck(invitationText) { result -> check = result; checking = false }
            },
        ) { Text(if (checking) "Vérification…" else "Vérifier la liaison avec l’ingénieur") }
        check?.let { Message(it.message, if (it.ok) Palette.Good else Palette.Danger) }
        Button(
            enabled = invitation != null && ipValid,
            onClick = onStart,
            modifier = Modifier.fillMaxWidth().height(56.dp),
        ) { Text("Démarrer la transmission", fontSize = 18.sp, fontWeight = FontWeight.Bold) }
        Text(
            "Un seul appareil par PS5 : ferme le logiciel PC du pilote s’il est ouvert. Rien n’est enregistré sur le téléphone.",
            color = Palette.Muted, fontSize = 13.sp,
        )
    }
}

@Composable
private fun Running(state: PilotUiState, onStop: () -> Unit) {
    val linkOk = state.linkStatus.startsWith("Télémétrie")
    val ps5Ok = state.dashboard != null
    Card {
        StatusLine(if (ps5Ok) Palette.Good else Palette.Warning,
            if (ps5Ok) "PS5 reçue${state.ps5Address?.let { " ($it)" } ?: ""} · ${state.packetsPerSecond.toInt()} paquets/s"
            else state.receiverStatus.ifEmpty { "En attente de la PS5…" })
        StatusLine(if (linkOk) Palette.Good else Palette.Warning, state.linkStatus.ifEmpty { "Connexion à l’ingénieur…" })
        if (!ps5Ok) {
            Text("Lance une course ou un essai dans GT7. Vérifie que la PS5 et le téléphone sont sur le même Wi-Fi.",
                color = Palette.Muted, fontSize = 13.sp)
        }
    }
    state.dashboard?.let { Dashboard(it) }
    Button(
        onClick = onStop,
        modifier = Modifier.fillMaxWidth().height(56.dp),
        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF7F1D1D), contentColor = Palette.Text),
    ) { Text("Arrêter la transmission", fontSize = 18.sp, fontWeight = FontWeight.Bold) }
    Text("La transmission continue écran éteint. Elle s’arrête depuis ce bouton ou la notification.",
        color = Palette.Muted, fontSize = 13.sp, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth())
}

@Composable
private fun StatusLine(color: Color, text: String) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(12.dp).background(color, CircleShape))
        Spacer(Modifier.size(10.dp))
        Text(text, color = Palette.Text)
    }
}

@Composable
private fun Dashboard(d: Dashboard) {
    Card {
        Row(Modifier.height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Metric("Vitesse km/h", "${d.speedKmh.toInt()}", big = true)
            Metric("Rapport", if (d.gear == 0) "N" else "${d.gear}", big = true)
            Metric("Régime tr/min", "${d.rpm.toInt()}")
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Metric("Tour", if (d.totalLaps > 0) "${d.lap}/${d.totalLaps}" else "${d.lap}")
            Metric("Position", if (d.position > 0) "P${d.position}" + if (d.positionTotal > 0) "/${d.positionTotal}" else "" else "—")
            Metric("Carburant", d.fuelPercent?.let { String.format(Locale.FRANCE, "%.0f %%", it) } ?: "—")
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Metric("Dernier tour", lapTime(d.lastLapMs))
            Metric("Meilleur tour", lapTime(d.bestLapMs))
        }
        Text("Pneus (°C)", color = Palette.Muted, fontSize = 13.sp)
        val t = d.tyreTemperatures
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Tyre("AVG", t.getOrNull(0)); Tyre("AVD", t.getOrNull(1))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Tyre("ARG", t.getOrNull(2)); Tyre("ARD", t.getOrNull(3))
        }
        if (d.paused) Text("Jeu en pause", color = Palette.Warning, fontWeight = FontWeight.Bold)
    }
}

@Composable
private fun RowScope.Metric(label: String, value: String, big: Boolean = false) {
    Column(
        Modifier.weight(1f).fillMaxHeight().background(Palette.Raised, RoundedCornerShape(10.dp))
            .padding(horizontal = 12.dp, vertical = 10.dp),
    ) {
        Text(label, color = Palette.Muted, fontSize = 12.sp)
        Text(value, color = Palette.Text, fontSize = if (big) 32.sp else 22.sp, fontWeight = FontWeight.Bold, maxLines = 1)
    }
}

@Composable
private fun RowScope.Tyre(label: String, temperature: Float?) {
    val color = when {
        temperature == null -> Palette.Muted
        temperature < 60 -> Palette.Accent
        temperature <= 100 -> Palette.Good
        else -> Palette.Danger
    }
    Row(
        Modifier.weight(1f).background(Palette.Raised, RoundedCornerShape(10.dp)).padding(horizontal = 12.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(label, color = Palette.Muted, fontSize = 13.sp, modifier = Modifier.weight(1f))
        Text(temperature?.let { "${it.toInt()}" } ?: "—", color = color, fontSize = 20.sp, fontWeight = FontWeight.Bold)
    }
}

private fun lapTime(ms: Long): String {
    if (ms <= 0 || ms >= 0xFFFFFFFFL) return "—"
    val minutes = ms / 60_000
    val seconds = (ms % 60_000) / 1000.0
    return String.format(Locale.ROOT, "%d:%06.3f", minutes, seconds)  // Comme le poste PC.
}

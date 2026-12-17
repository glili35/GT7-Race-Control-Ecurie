package io.github.glili35.racecontrol.pilote

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

/** Couleurs du poste PC (racecontrol/qtui.py). */
object Palette {
    val Background = Color(0xFF0B1220)
    val Surface = Color(0xFF111B2B)
    val Panel = Color(0xFF152233)
    val Raised = Color(0xFF1C2C41)
    val Border = Color(0xFF25394E)
    val Text = Color(0xFFECF3FA)
    val Muted = Color(0xFF9DB0C5)
    val Accent = Color(0xFF38BDF8)
    val Primary = Color(0xFF0E7490)
    val Good = Color(0xFF34D399)
    val Warning = Color(0xFFF59E0B)
    val Danger = Color(0xFFF87171)
    val NoteBackground = Color(0xFF5A3A06)
    val NoteText = Color(0xFFFFF3C4)
    val NoteTime = Color(0xFFFCD34D)
    val Cars = listOf(Color(0xFF38BDF8), Color(0xFFC084FC), Color(0xFFFBBF24), Color(0xFF34D399))

    fun car(number: Int?) = number?.let { Cars.getOrNull(it - 1) } ?: Accent
}

@Composable
fun PiloteTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = darkColorScheme(
            primary = Palette.Primary, onPrimary = Palette.Text,
            secondary = Palette.Accent, onSecondary = Palette.Background,
            background = Palette.Background, onBackground = Palette.Text,
            surface = Palette.Surface, onSurface = Palette.Text,
            surfaceVariant = Palette.Panel, onSurfaceVariant = Palette.Muted,
            outline = Palette.Border, error = Palette.Danger,
        ),
        content = content,
    )
}

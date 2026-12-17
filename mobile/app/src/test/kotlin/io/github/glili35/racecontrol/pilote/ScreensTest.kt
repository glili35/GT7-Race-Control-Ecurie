package io.github.glili35.racecontrol.pilote

import android.graphics.Bitmap
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.activity.ComponentActivity
import android.graphics.Canvas
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w411dp-h1000dp-xhdpi")
class ScreensTest {
    @get:Rule
    val rule = createAndroidComposeRule<ComponentActivity>()

    private val settings get() = Settings(RuntimeEnvironment.getApplication())

    // Invitation fictive (mêmes valeurs que les vecteurs de test du cœur).
    private val invitation = "gt7rc://eyJ2IjoxLCJob3N0IjoiMTkyLjE2OC4xLjIwIiwicG9ydCI6NDc4MDAsImNhciI6MywidG9rZW4iOiJBQUVDQXdRRkJnY0lDUW9MREEwT0R4QVJFaE1VRlJZWEdCa2FHeHdkSGg4IiwiZmluZ2VycHJpbnQiOiJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiIn0"

    private fun show(clipboard: String? = null) = rule.setContent {
        PiloteTheme {
            PiloteApp(settings, onStart = {}, onStop = {}, onCheck = { _, _ -> }, readClipboard = { clipboard })
        }
    }

    private fun capture(name: String) {
        rule.waitForIdle()
        val view = rule.activity.window.decorView
        val bitmap = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
        view.draw(Canvas(bitmap))
        val dir = File("build/screenshots").apply { mkdirs() }
        File(dir, "$name.png").outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    @Test
    fun setupScreenAcceptsPastedInvitation() {
        settings.invitation = ""
        PilotController.show(PilotUiState())
        show(clipboard = "  $invitation\n")
        rule.onNodeWithText("Démarrer la transmission").assertIsNotEnabled()
        capture("1-configuration-vide")
        rule.onNodeWithText("Coller").performClick()
        rule.onNodeWithText("✓ Voiture 3 · connexion directe vers 192.168.1.20:47800").assertExists()
        rule.onNodeWithText("Démarrer la transmission").assertIsEnabled()
        assertEquals(invitation, settings.invitation)
        capture("2-configuration-invitation")
    }

    @Test
    fun runningScreenShowsDashboardAndEngineerNote() {
        settings.invitation = invitation
        PilotController.show(
            PilotUiState(
                running = true, car = 3, linkStatus = "Télémétrie transmise à l’ingénieur",
                receiverStatus = "PS5 détectée : 192.168.1.30", ps5Address = "192.168.1.30", packetsPerSecond = 59.5,
                dashboard = Dashboard(212.4, 5, 7350f, 7, 24, 2, 4, 62.5, listOf(82f, 85f, 91f, 104f),
                    92_345, 91_870, onTrack = true, paused = false),
                telemetryAgeMs = 12,
                note = EngineerNote("BOX ce tour", System.currentTimeMillis()),
            ),
        )
        show()
        rule.onNodeWithText("BOX ce tour").assertExists()
        rule.onNodeWithText("1:32.345").assertExists()
        rule.onNodeWithText("7/24").assertExists()
        capture("3-transmission")
        rule.onNodeWithText("OK").performClick()
        rule.onNodeWithText("BOX ce tour").assertDoesNotExist()
    }
}

package io.github.glili35.racecontrol.pilote

import android.Manifest
import android.content.ClipboardManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import io.github.glili35.racecontrol.core.ConnectionCheck
import io.github.glili35.racecontrol.core.ConnectionChecks

class MainActivity : ComponentActivity() {
    private val notificationPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        // Refus possible : la transmission fonctionne, seule la notification manque.
        PilotService.start(this)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val settings = Settings(this)
        setContent {
            PiloteTheme {
                PiloteApp(
                    settings = settings,
                    onStart = ::startTransmission,
                    onStop = { PilotService.stop(this) },
                    onCheck = { text, done -> check(text, done) },
                    readClipboard = ::clipboardText,
                )
            }
        }
    }

    private fun startTransmission() {
        PilotController.clearError()
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
        } else {
            PilotService.start(this)
        }
    }

    private fun check(text: String, done: (ConnectionCheck) -> Unit) {
        Thread({
            val result = ConnectionChecks.check(text)
            runOnUiThread { done(result) }
        }, "gt7-pilot-check").start()
    }

    private fun clipboardText(): String? {
        val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        return clipboard.primaryClip?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.coerceToText(this)?.toString()
    }
}

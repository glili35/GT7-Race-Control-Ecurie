package io.github.glili35.racecontrol.pilote

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.net.wifi.WifiManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import io.github.glili35.racecontrol.core.InvitationException
import io.github.glili35.racecontrol.core.PilotSession
import java.io.IOException

/**
 * Service de premier plan : capte la PS5 et transmet à l'ingénieur, écran
 * éteint compris. Aucune mesure n'est enregistrée sur le téléphone.
 */
class PilotService : Service() {
    private val main = Handler(Looper.getMainLooper())
    private var session: PilotSession? = null
    private var wifiLock: WifiManager.WifiLock? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private var shownStatus: String? = null
    @Volatile private var starting = false

    private val ticker = object : Runnable {
        override fun run() {
            session?.let {
                PilotController.refresh(it)
                updateNotification(PilotController.state.value.linkStatus)
            }
            main.postDelayed(this, REFRESH_MS)
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopTransmission()
            return START_NOT_STICKY
        }
        createChannels()
        ServiceCompat.startForeground(this, NOTIFICATION_ID, notification("Démarrage…"),
            if (Build.VERSION.SDK_INT >= 29) ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE else 0)
        if (session == null && !starting) begin()
        return START_NOT_STICKY
    }

    private fun begin() {
        val settings = Settings(this)
        val created = try {
            PilotSession(settings.invitation, settings.ps5Ip.ifBlank { null },
                onNote = { text, at -> main.post { onNote(text, at) } })
        } catch (e: InvitationException) {
            fail("Invitation invalide : colle une nouvelle invitation de l’ingénieur.")
            return
        } catch (e: IllegalArgumentException) {
            fail("Adresse IP de la PS5 invalide.")
            return
        }
        starting = true
        acquireLocks()
        Thread({
            val error = try {
                created.start()
                null
            } catch (e: IOException) {
                e.message ?: "Impossible d’écouter la PS5."
            }
            main.post {
                starting = false
                if (error != null) {
                    fail(error)
                } else {
                    session = created
                    main.removeCallbacks(ticker)
                    main.post(ticker)
                }
            }
        }, "gt7-pilot-start").start()
    }

    private fun onNote(text: String, at: Long) {
        PilotController.note(text, at)
        if (!canNotify()) return
        val note = NotificationCompat.Builder(this, CHANNEL_NOTES)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("Ingénieur")
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setCategory(NotificationCompat.CATEGORY_MESSAGE)
            .setContentIntent(openApp())
            .setAutoCancel(true)
            .setTimeoutAfter(180_000)
            .build()
        post(NOTE_NOTIFICATION_ID, note)
    }

    private fun fail(message: String) {
        PilotController.stopped(message)
        releaseLocks()
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun stopTransmission() {
        main.removeCallbacks(ticker)
        val current = session
        session = null
        if (current != null) Thread({ current.stop() }, "gt7-pilot-stop").start()
        PilotController.stopped()
        releaseLocks()
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        main.removeCallbacks(ticker)
        session?.let { s -> Thread({ s.stop() }, "gt7-pilot-stop").start() }
        session = null
        if (PilotController.state.value.running) PilotController.stopped()
        releaseLocks()
        super.onDestroy()
    }

    @Suppress("DEPRECATION")
    private fun acquireLocks() {
        val wifi = applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager
        val mode = if (Build.VERSION.SDK_INT >= 29) WifiManager.WIFI_MODE_FULL_LOW_LATENCY else WifiManager.WIFI_MODE_FULL_HIGH_PERF
        wifiLock = wifi.createWifiLock(mode, "racecontrol:wifi").apply { setReferenceCounted(false); acquire() }
        val power = getSystemService(Context.POWER_SERVICE) as PowerManager
        wakeLock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "racecontrol:transmission").apply {
            setReferenceCounted(false)
            acquire(MAX_RACE_MS)
        }
    }

    private fun releaseLocks() {
        wifiLock?.takeIf { it.isHeld }?.release()
        wakeLock?.takeIf { it.isHeld }?.release()
        wifiLock = null
        wakeLock = null
    }

    private fun createChannels() {
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL_SERVICE, getString(R.string.channel_service),
            NotificationManager.IMPORTANCE_LOW).apply { description = getString(R.string.channel_service_description) })
        manager.createNotificationChannel(NotificationChannel(CHANNEL_NOTES, getString(R.string.channel_notes),
            NotificationManager.IMPORTANCE_HIGH).apply {
            description = getString(R.string.channel_notes_description)
            setSound(null, null)  // Pas de son : une vibration suffit.
            enableVibration(true)
        })
    }

    private fun openApp(): PendingIntent = PendingIntent.getActivity(this, 0,
        Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    private fun notification(status: String): Notification {
        val stop = PendingIntent.getService(this, 1, Intent(this, PilotService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return NotificationCompat.Builder(this, CHANNEL_SERVICE)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(getString(R.string.notification_title))
            .setContentText(status)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .setContentIntent(openApp())
            .addAction(0, getString(R.string.notification_stop), stop)
            .build()
    }

    /** Notifications autorisées (Android 13+ : permission accordée par le pilote). */
    private fun canNotify(): Boolean =
        (Build.VERSION.SDK_INT < 33 || ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
            == PackageManager.PERMISSION_GRANTED) && NotificationManagerCompat.from(this).areNotificationsEnabled()

    private fun post(id: Int, notification: Notification) {
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) return
        try {
            NotificationManagerCompat.from(this).notify(id, notification)
        } catch (e: SecurityException) {
            // Permission retirée entre-temps : la transmission continue.
        }
    }

    private fun updateNotification(status: String) {
        if (status == shownStatus || status.isEmpty()) return
        shownStatus = status
        if (canNotify()) post(NOTIFICATION_ID, notification(status))
    }

    companion object {
        private const val CHANNEL_SERVICE = "transmission"
        private const val CHANNEL_NOTES = "engineer_notes"
        private const val NOTIFICATION_ID = 1
        private const val NOTE_NOTIFICATION_ID = 2
        private const val REFRESH_MS = 200L
        private const val MAX_RACE_MS = 26L * 3600 * 1000  // Au-delà d'une course de 24 h.
        private const val ACTION_STOP = "io.github.glili35.racecontrol.pilote.STOP"

        fun start(context: Context) =
            ContextCompat.startForegroundService(context, Intent(context, PilotService::class.java))

        fun stop(context: Context) {
            context.startService(Intent(context, PilotService::class.java).setAction(ACTION_STOP))
        }
    }
}

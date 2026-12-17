package io.github.glili35.racecontrol.pilote

import android.content.Context
import androidx.core.content.edit

/** Réglages privés de l'appli (exclus des sauvegardes) : invitation et IP de la PS5. */
class Settings(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("pilote", Context.MODE_PRIVATE)

    var invitation: String
        get() = prefs.getString(KEY_INVITATION, "") ?: ""
        set(value) = prefs.edit { putString(KEY_INVITATION, value.trim()) }

    var ps5Ip: String
        get() = prefs.getString(KEY_PS5_IP, "") ?: ""
        set(value) = prefs.edit { putString(KEY_PS5_IP, value.trim()) }

    private companion object {
        const val KEY_INVITATION = "invitation"
        const val KEY_PS5_IP = "ps5_ip"
    }
}

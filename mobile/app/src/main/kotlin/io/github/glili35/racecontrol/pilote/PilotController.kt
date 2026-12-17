package io.github.glili35.racecontrol.pilote

import io.github.glili35.racecontrol.core.PilotSession
import io.github.glili35.racecontrol.core.Telemetry
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

/** Mesures affichées sur le tableau de bord du pilote. */
data class Dashboard(
    val speedKmh: Double,
    val gear: Int,
    val rpm: Float,
    val lap: Int,
    val totalLaps: Int,
    val position: Int,
    val positionTotal: Int,
    val fuelPercent: Double?,
    val tyreTemperatures: List<Float>,
    val lastLapMs: Long,
    val bestLapMs: Long,
    val onTrack: Boolean,
    val paused: Boolean,
) {
    companion object {
        fun from(t: Telemetry) = Dashboard(
            t.speedKmh, t.currentGear, t.rpm, t.currentLap, t.totalLaps, t.racePosition, t.racePositionTotal,
            t.fuelPercent, t.tyreTemperatures, t.lastLapMs, t.bestLapMs, t.onTrack, t.paused,
        )
    }
}

data class EngineerNote(val text: String, val receivedAtMillis: Long)

data class PilotUiState(
    val running: Boolean = false,
    val car: Int? = null,
    val linkStatus: String = "",
    val receiverStatus: String = "",
    val ps5Address: String? = null,
    val packetsPerSecond: Double = 0.0,
    val dashboard: Dashboard? = null,
    val telemetryAgeMs: Long? = null,
    val note: EngineerNote? = null,
    val error: String? = null,
)

/** État partagé entre le service de transmission et l'écran. */
object PilotController {
    private val mutable = MutableStateFlow(PilotUiState())
    val state: StateFlow<PilotUiState> = mutable.asStateFlow()

    fun refresh(session: PilotSession) {
        val s = session.state()
        mutable.update {
            it.copy(
                running = true, car = s.car, linkStatus = s.linkStatus, receiverStatus = s.receiverStatus,
                ps5Address = s.stats?.ps5Address, packetsPerSecond = s.stats?.packetsPerSecond ?: 0.0,
                telemetryAgeMs = s.stats?.lastTelemetryAgeMs,
                dashboard = s.telemetry?.takeIf { (s.stats?.lastTelemetryAgeMs ?: Long.MAX_VALUE) < 3000 }?.let(Dashboard::from),
                error = null,
            )
        }
    }

    fun note(text: String, at: Long) = mutable.update { it.copy(note = EngineerNote(text, at)) }

    fun dismissNote() = mutable.update { it.copy(note = null) }

    fun stopped(error: String? = null) = mutable.update {
        PilotUiState(running = false, car = it.car, note = it.note, error = error,
            linkStatus = if (error == null) "Transmission arrêtée" else "")
    }

    /** Tests et aperçus uniquement. */
    internal fun show(state: PilotUiState) {
        mutable.value = state
    }

    fun clearError() = mutable.update { it.copy(error = null) }
}

package io.github.glili35.racecontrol.core

/**
 * Mesures transmises à l'ingénieur : noms, bornes et types identiques à
 * `racecontrol/transport.py` (_FIELDS, _ARRAYS). Le poste ingénieur refuse
 * un entier écrit comme décimal : les champs entiers restent des Long.
 */
object TelemetryPayload {
    private class Field(val lower: Double, val upper: Double, val integer: Boolean)

    private val BASE = linkedMapOf(
        "speed_kmh" to Field(-18.0, 720.0, false), "rpm" to Field(0.0, 30_000.0, false),
        "current_gear" to Field(0.0, 15.0, true), "throttle_percent" to Field(0.0, 100.0, false),
        "brake_percent" to Field(0.0, 100.0, false), "fuel_level" to Field(0.0, 100_000.0, false),
        "fuel_capacity" to Field(0.0, 100_000.0, false), "current_lap" to Field(0.0, 32_767.0, true),
        "total_laps" to Field(0.0, 32_767.0, true), "best_lap_ms" to Field(0.0, 4294967295.0, true),
        "last_lap_ms" to Field(0.0, 4294967295.0, true), "race_position" to Field(-32_768.0, 32_767.0, true),
        "race_position_total" to Field(-32_768.0, 32_767.0, true),
        "position_x" to Field(-10_000_000.0, 10_000_000.0, false),
        "position_y" to Field(-10_000_000.0, 10_000_000.0, false),
        "position_z" to Field(-10_000_000.0, 10_000_000.0, false),
        "flags" to Field(0.0, 65_535.0, true), "car_id" to Field(0.0, 4294967295.0, true),
    )
    private val EXTRA = linkedMapOf(
        "boost" to Field(-10.0, 10.0, false), "oil_pressure" to Field(-100.0, 1_000.0, false),
        "water_temperature" to Field(-100.0, 400.0, false), "oil_temperature" to Field(-100.0, 400.0, false),
        "suggested_gear" to Field(0.0, 15.0, true), "rpm_alert_min" to Field(-32_768.0, 32_767.0, true),
        "rpm_alert_max" to Field(-32_768.0, 32_767.0, true), "calculated_max_speed" to Field(-32_768.0, 32_767.0, true),
        "time_of_day_ms" to Field(-2147483648.0, 2147483647.0, true), "body_height" to Field(-100.0, 100.0, false),
        "clutch_pedal" to Field(-10.0, 10.0, false), "clutch_engagement" to Field(-10.0, 10.0, false),
        "gearbox_rpm" to Field(-100_000.0, 100_000.0, false), "transmission_top_speed" to Field(-1_000.0, 1_000.0, false),
        "packet_id" to Field(-2147483648.0, 2147483647.0, true),
    )
    private class Array(val count: Int, val lower: Double, val upper: Double)
    private val ARRAYS = linkedMapOf(
        "tyre_temperatures" to Array(4, -100.0, 300.0), "suspension_heights" to Array(4, -100.0, 100.0),
        "wheel_angular_speeds" to Array(4, -10_000.0, 10_000.0), "tyre_radii" to Array(4, 0.0, 10.0),
        "gear_ratios" to Array(8, -1_000.0, 1_000.0), "angular_velocity" to Array(3, -100.0, 100.0),
    )

    private fun values(t: Telemetry): Map<String, Any?> = mapOf(
        "speed_kmh" to t.speedMs.toDouble() * 3.6, "rpm" to t.rpm.toDouble(),
        "current_gear" to t.currentGear.toLong(), "throttle_percent" to t.throttlePercent,
        "brake_percent" to t.brakePercent, "fuel_level" to t.fuelLevel.toDouble(),
        "fuel_capacity" to t.fuelCapacity.toDouble(), "current_lap" to t.currentLap.toLong(),
        "total_laps" to t.totalLaps.toLong(), "best_lap_ms" to t.bestLapMs, "last_lap_ms" to t.lastLapMs,
        "race_position" to t.racePosition.toLong(), "race_position_total" to t.racePositionTotal.toLong(),
        "position_x" to t.positionX.toDouble(), "position_y" to t.positionY.toDouble(),
        "position_z" to t.positionZ.toDouble(), "flags" to t.flags.toLong(), "car_id" to t.carId,
        "boost" to t.boost.toDouble(), "oil_pressure" to t.oilPressure.toDouble(),
        "water_temperature" to t.waterTemperature.toDouble(), "oil_temperature" to t.oilTemperature.toDouble(),
        "suggested_gear" to t.suggestedGear.toLong(), "rpm_alert_min" to t.rpmAlertMin.toLong(),
        "rpm_alert_max" to t.rpmAlertMax.toLong(), "calculated_max_speed" to t.calculatedMaxSpeed.toLong(),
        "time_of_day_ms" to t.timeOfDayMs.toLong(), "body_height" to t.bodyHeight?.toDouble(),
        "clutch_pedal" to t.clutchPedal?.toDouble(), "clutch_engagement" to t.clutchEngagement?.toDouble(),
        "gearbox_rpm" to t.gearboxRpm?.toDouble(), "transmission_top_speed" to t.transmissionTopSpeed?.toDouble(),
        "packet_id" to t.packetId.toLong(),
        "tyre_temperatures" to t.tyreTemperatures, "suspension_heights" to t.suspensionHeights,
        "wheel_angular_speeds" to t.wheelAngularSpeeds, "tyre_radii" to t.tyreRadii,
        "gear_ratios" to t.gearRatios, "angular_velocity" to t.angularVelocity,
    )

    /**
     * Charge prête à transmettre, ou null si une mesure principale est hors
     * bornes (le poste PC n'envoie pas non plus un tel échantillon).
     * [legacy] : seulement les champs compris par un poste ingénieur 0.10.
     */
    fun build(t: Telemetry, legacy: Boolean = false): Map<String, Any>? {
        val raw = values(t)
        val result = LinkedHashMap<String, Any>()
        val scalars = if (legacy) BASE else BASE + EXTRA
        for ((name, field) in scalars) {
            val value = raw[name] ?: continue
            val number = (value as Number).toDouble()
            if (!number.isFinite() || number < field.lower || number > field.upper) return null
            result[name] = if (field.integer) (value as Number).toLong() else number
        }
        for ((name, spec) in ARRAYS) {
            if (legacy && name != "tyre_temperatures") continue
            val items = (raw[name] as List<*>).map { (it as Number?)?.toDouble() }
            if (name == "tyre_temperatures") {
                if (items.size != spec.count || items.any { it == null || !it.isFinite() || it < spec.lower || it > spec.upper }) return null
                result[name] = items.map { it!! }
                continue
            }
            // Mesure complémentaire aberrante : inconnue, sans bloquer l'envoi.
            val cleaned = items.map { v -> v?.takeIf { it.isFinite() && it >= spec.lower && it <= spec.upper } }
            if (cleaned.size == spec.count && cleaned.any { it != null }) result[name] = cleaned
        }
        return result
    }

    val LEGACY_NAMES: Set<String> = BASE.keys + "tyre_temperatures"
}

package io.github.glili35.racecontrol.core

import java.nio.ByteBuffer
import java.nio.ByteOrder

/** Paquet rejeté : taille inconnue, déchiffrement ou valeurs incohérentes. */
class PacketException(message: String) : Exception(message)

/** Télémétrie GT7 décodée ; mêmes champs et mêmes contrôles que le poste PC. */
data class Telemetry(
    val packetFormat: Char,
    val positionX: Float, val positionY: Float, val positionZ: Float,
    val velocityX: Float, val velocityY: Float, val velocityZ: Float,
    val rpm: Float,
    val fuelLevel: Float, val fuelCapacity: Float,
    val speedMs: Float,
    val boost: Float, val oilPressure: Float, val waterTemperature: Float, val oilTemperature: Float,
    val tyreTemperatures: List<Float>,
    val currentLap: Int, val totalLaps: Int,
    val bestLapMs: Long, val lastLapMs: Long,
    val racePosition: Int, val racePositionTotal: Int,
    val flags: Int,
    val currentGear: Int, val suggestedGear: Int,
    val throttleRaw: Int, val brakeRaw: Int,
    val wheelAngularSpeeds: List<Float>,
    val tyreRadii: List<Float>,
    val carId: Long,
    // Champs complémentaires : inconnus (null) plutôt que rejet du paquet.
    val rotation: List<Float?>,
    val angularVelocity: List<Float?>,
    val bodyHeight: Float?,
    val packetId: Int,
    val timeOfDayMs: Int,
    val rpmAlertMin: Int, val rpmAlertMax: Int,
    val calculatedMaxSpeed: Int,
    val suspensionHeights: List<Float?>,
    val clutchPedal: Float?, val clutchEngagement: Float?,
    val gearboxRpm: Float?, val transmissionTopSpeed: Float?,
    val gearRatios: List<Float?>,
) {
    val speedKmh: Double get() = speedMs * 3.6
    val throttlePercent: Double get() = throttleRaw * 100.0 / 255.0
    val brakePercent: Double get() = brakeRaw * 100.0 / 255.0
    val onTrack: Boolean get() = flags and 1 != 0
    val paused: Boolean get() = flags and 2 != 0
    val loading: Boolean get() = flags and 4 != 0
    val fuelPercent: Double? get() =
        if (fuelCapacity > 0 && fuelLevel in 0f..fuelCapacity) fuelLevel * 100.0 / fuelCapacity else null
}

object Gt7Packet {
    /** Clé GT7 : 32 premiers octets de la chaîne documentée. */
    val KEY: ByteArray = "Simulator Interface Packet GT7 ver 0.0".toByteArray(Charsets.US_ASCII).copyOf(32)
    private const val MAGIC = 0x47375330
    private const val IV_OFFSET = 0x40
    private val FORMATS = mapOf(296 to 'A', 316 to 'B', 344 to '~', 368 to 'C')
    private val CONSTANTS = mapOf('A' to 0xDEADBEAF.toInt(), 'B' to 0xDEADBEEF.toInt(),
        '~' to 0x55FABB4F, 'C' to 0xDEADBEEF.toInt())

    fun nonce(datagram: ByteArray, constant: Int): ByteArray {
        val iv1 = ByteBuffer.wrap(datagram, IV_OFFSET, 4).order(ByteOrder.LITTLE_ENDIAN).int
        return ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN).putInt(iv1 xor constant).putInt(iv1).array()
    }

    fun decrypt(datagram: ByteArray): Pair<Char, ByteArray> {
        val format = FORMATS[datagram.size] ?: throw PacketException("Taille de paquet inconnue : ${datagram.size} octets.")
        val plain = Salsa20.xor(KEY, nonce(datagram, CONSTANTS.getValue(format)), datagram)
        if (ByteBuffer.wrap(plain, 0, 4).order(ByteOrder.LITTLE_ENDIAN).int != MAGIC) {
            throw PacketException("Échec de vérification du marqueur G7S0.")
        }
        return format to plain
    }

    fun decode(datagram: ByteArray): Telemetry {
        val (format, data) = decrypt(datagram)
        if (data.size < 0x128) throw PacketException("Paquet déchiffré trop court.")
        val b = ByteBuffer.wrap(data).order(ByteOrder.LITTLE_ENDIAN)
        fun f(o: Int): Float = b.getFloat(o).also {
            if (!it.isFinite()) throw PacketException("Valeur flottante invalide à l'offset 0x${o.toString(16)}.")
        }
        fun soft(o: Int): Float? = b.getFloat(o).takeIf { it.isFinite() }
        fun floats(o: Int, n: Int = 4) = List(n) { f(o + it * 4) }
        fun softs(o: Int, n: Int = 4) = List(n) { soft(o + it * 4) }
        fun u8(o: Int) = data[o].toInt() and 0xff
        fun i16(o: Int) = b.getShort(o).toInt()
        fun u16(o: Int) = b.getShort(o).toInt() and 0xffff
        fun u32(o: Int) = b.getInt(o).toLong() and 0xffffffffL
        val gear = u8(0x90)
        val t = Telemetry(
            packetFormat = format,
            positionX = f(0x04), positionY = f(0x08), positionZ = f(0x0C),
            velocityX = f(0x10), velocityY = f(0x14), velocityZ = f(0x18),
            rpm = f(0x3C),
            fuelLevel = f(0x44), fuelCapacity = f(0x48),
            speedMs = f(0x4C),
            boost = f(0x50), oilPressure = f(0x54), waterTemperature = f(0x58), oilTemperature = f(0x5C),
            tyreTemperatures = floats(0x60),
            currentLap = i16(0x74), totalLaps = i16(0x76),
            bestLapMs = u32(0x78), lastLapMs = u32(0x7C),
            racePosition = i16(0x84), racePositionTotal = i16(0x86),
            flags = u16(0x8E),
            currentGear = gear and 0x0F, suggestedGear = (gear shr 4) and 0x0F,
            throttleRaw = u8(0x91), brakeRaw = u8(0x92),
            wheelAngularSpeeds = floats(0xA4),
            tyreRadii = floats(0xB4),
            carId = u32(0x124),
            rotation = softs(0x1C, 3),
            angularVelocity = softs(0x2C, 3),
            bodyHeight = soft(0x38),
            packetId = b.getInt(0x70),
            timeOfDayMs = b.getInt(0x80),
            rpmAlertMin = i16(0x88), rpmAlertMax = i16(0x8A),
            calculatedMaxSpeed = i16(0x8C),
            suspensionHeights = softs(0xC4),
            clutchPedal = soft(0xF4), clutchEngagement = soft(0xF8),
            gearboxRpm = soft(0xFC), transmissionTopSpeed = soft(0x100),
            gearRatios = softs(0x104, 8),
        )
        validate(t)
        return t
    }

    private fun validate(t: Telemetry) {
        if (t.rpm !in 0f..30000f) throw PacketException("Régime moteur incohérent : ${t.rpm}")
        if (t.speedMs !in -5f..200f) throw PacketException("Vitesse incohérente : ${t.speedMs} m/s")
        if (t.fuelCapacity < 0) throw PacketException("Capacité de carburant négative.")
        if (t.fuelLevel < 0) throw PacketException("Niveau de carburant négatif.")
        if (t.currentLap < 0) throw PacketException("Numéro de tour négatif.")
        if (t.totalLaps < 0) throw PacketException("Nombre total de tours négatif.")
        t.tyreTemperatures.forEachIndexed { i, v ->
            if (v !in -100f..300f) throw PacketException("Température du pneu $i incohérente : $v")
        }
    }
}

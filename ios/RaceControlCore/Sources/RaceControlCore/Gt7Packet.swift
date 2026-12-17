import Foundation

public struct PacketError: Error, CustomStringConvertible {
    public let description: String
    init(_ message: String) { description = message }
}

/// Mesures d'un paquet GT7 (offsets identiques à racecontrol/telemetry/decoder.py).
public struct Telemetry: Equatable {
    public var packetFormat: Character
    public var positionX: Float, positionY: Float, positionZ: Float
    public var velocityX: Float, velocityY: Float, velocityZ: Float
    public var rpm: Float
    public var fuelLevel: Float, fuelCapacity: Float
    public var speedMs: Float
    public var boost: Float, oilPressure: Float, waterTemperature: Float, oilTemperature: Float
    public var tyreTemperatures: [Float]
    public var currentLap: Int, totalLaps: Int
    public var bestLapMs: Int64, lastLapMs: Int64
    public var racePosition: Int, racePositionTotal: Int
    public var flags: Int
    public var currentGear: Int, suggestedGear: Int
    public var throttleRaw: Int, brakeRaw: Int
    public var wheelAngularSpeeds: [Float]
    public var tyreRadii: [Float]
    public var carId: Int64
    // Champs complémentaires : inconnus (nil) plutôt que rejet du paquet.
    public var rotation: [Float?]
    public var angularVelocity: [Float?]
    public var bodyHeight: Float?
    public var packetId: Int
    public var timeOfDayMs: Int
    public var rpmAlertMin: Int, rpmAlertMax: Int
    public var calculatedMaxSpeed: Int
    public var suspensionHeights: [Float?]
    public var clutchPedal: Float?, clutchEngagement: Float?
    public var gearboxRpm: Float?, transmissionTopSpeed: Float?
    public var gearRatios: [Float?]

    public var speedKmh: Double { Double(speedMs) * 3.6 }
    public var throttlePercent: Double { Double(throttleRaw) * 100.0 / 255.0 }
    public var brakePercent: Double { Double(brakeRaw) * 100.0 / 255.0 }
    public var onTrack: Bool { flags & 1 != 0 }
    public var paused: Bool { flags & 2 != 0 }
    public var loading: Bool { flags & 4 != 0 }
    public var fuelPercent: Double? {
        fuelCapacity > 0 && fuelLevel >= 0 && fuelLevel <= fuelCapacity ? Double(fuelLevel) * 100.0 / Double(fuelCapacity) : nil
    }
}

public enum Gt7Packet {
    public static let key: [UInt8] = Array("Simulator Interface Packet GT7 ver 0.0".utf8.prefix(32))
    static let magic: UInt32 = 0x47375330
    static let formats: [Int: Character] = [296: "A", 316: "B", 344: "~", 368: "C"]
    static let constants: [Character: UInt32] = ["A": 0xDEADBEAF, "B": 0xDEADBEEF, "~": 0x55FABB4F, "C": 0xDEADBEEF]

    static func u32(_ d: [UInt8], _ o: Int) -> UInt32 {
        UInt32(d[o]) | UInt32(d[o + 1]) << 8 | UInt32(d[o + 2]) << 16 | UInt32(d[o + 3]) << 24
    }

    static func leBytes(_ v: UInt32) -> [UInt8] {
        [UInt8(truncatingIfNeeded: v), UInt8(truncatingIfNeeded: v >> 8),
         UInt8(truncatingIfNeeded: v >> 16), UInt8(truncatingIfNeeded: v >> 24)]
    }

    public static func decrypt(_ datagram: [UInt8]) throws -> (Character, [UInt8]) {
        guard let format = formats[datagram.count] else {
            throw PacketError("Taille de paquet inconnue : \(datagram.count) octets.")
        }
        let iv1 = u32(datagram, 0x40)
        let nonce = leBytes(iv1 ^ constants[format]!) + leBytes(iv1)
        let plain = Salsa20.xor(key: key, nonce: nonce, data: datagram)
        guard u32(plain, 0) == magic else { throw PacketError("Échec de vérification du marqueur G7S0.") }
        return (format, plain)
    }

    public static func decode(_ datagram: [UInt8]) throws -> Telemetry {
        let (format, d) = try decrypt(datagram)
        guard d.count >= 0x128 else { throw PacketError("Paquet déchiffré trop court.") }
        func raw(_ o: Int) -> Float { Float(bitPattern: u32(d, o)) }
        func f(_ o: Int) throws -> Float {
            let v = raw(o)
            guard v.isFinite else { throw PacketError("Valeur flottante invalide à l'offset 0x\(String(o, radix: 16)).") }
            return v
        }
        func soft(_ o: Int) -> Float? { let v = raw(o); return v.isFinite ? v : nil }
        func floats(_ o: Int, _ n: Int = 4) throws -> [Float] { try (0..<n).map { try f(o + $0 * 4) } }
        func softs(_ o: Int, _ n: Int = 4) -> [Float?] { (0..<n).map { soft(o + $0 * 4) } }
        func u8(_ o: Int) -> Int { Int(d[o]) }
        func i16(_ o: Int) -> Int { Int(Int16(bitPattern: UInt16(d[o]) | UInt16(d[o + 1]) << 8)) }
        func u16(_ o: Int) -> Int { Int(UInt16(d[o]) | UInt16(d[o + 1]) << 8) }
        func i32(_ o: Int) -> Int { Int(Int32(bitPattern: u32(d, o))) }
        func ul(_ o: Int) -> Int64 { Int64(u32(d, o)) }
        let gear = u8(0x90)
        let t = Telemetry(
            packetFormat: format,
            positionX: try f(0x04), positionY: try f(0x08), positionZ: try f(0x0C),
            velocityX: try f(0x10), velocityY: try f(0x14), velocityZ: try f(0x18),
            rpm: try f(0x3C),
            fuelLevel: try f(0x44), fuelCapacity: try f(0x48),
            speedMs: try f(0x4C),
            boost: try f(0x50), oilPressure: try f(0x54), waterTemperature: try f(0x58), oilTemperature: try f(0x5C),
            tyreTemperatures: try floats(0x60),
            currentLap: i16(0x74), totalLaps: i16(0x76),
            bestLapMs: ul(0x78), lastLapMs: ul(0x7C),
            racePosition: i16(0x84), racePositionTotal: i16(0x86),
            flags: u16(0x8E),
            currentGear: gear & 0x0F, suggestedGear: (gear >> 4) & 0x0F,
            throttleRaw: u8(0x91), brakeRaw: u8(0x92),
            wheelAngularSpeeds: try floats(0xA4),
            tyreRadii: try floats(0xB4),
            carId: ul(0x124),
            rotation: softs(0x1C, 3),
            angularVelocity: softs(0x2C, 3),
            bodyHeight: soft(0x38),
            packetId: i32(0x70),
            timeOfDayMs: i32(0x80),
            rpmAlertMin: i16(0x88), rpmAlertMax: i16(0x8A),
            calculatedMaxSpeed: i16(0x8C),
            suspensionHeights: softs(0xC4),
            clutchPedal: soft(0xF4), clutchEngagement: soft(0xF8),
            gearboxRpm: soft(0xFC), transmissionTopSpeed: soft(0x100),
            gearRatios: softs(0x104, 8)
        )
        try validate(t)
        return t
    }

    static func validate(_ t: Telemetry) throws {
        guard (0...30000).contains(t.rpm) else { throw PacketError("Régime moteur incohérent : \(t.rpm)") }
        guard (-5...200).contains(t.speedMs) else { throw PacketError("Vitesse incohérente : \(t.speedMs) m/s") }
        guard t.fuelCapacity >= 0 else { throw PacketError("Capacité de carburant négative.") }
        guard t.fuelLevel >= 0 else { throw PacketError("Niveau de carburant négatif.") }
        guard t.currentLap >= 0 else { throw PacketError("Numéro de tour négatif.") }
        guard t.totalLaps >= 0 else { throw PacketError("Nombre total de tours négatif.") }
        for (i, v) in t.tyreTemperatures.enumerated() where !(-100...300).contains(v) {
            throw PacketError("Température du pneu \(i) incohérente : \(v)")
        }
    }
}

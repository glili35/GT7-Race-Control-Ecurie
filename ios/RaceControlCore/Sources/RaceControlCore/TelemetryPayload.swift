/// Mesures transmises à l'ingénieur : noms, bornes et types identiques à
/// racecontrol/transport.py et mobile/core (TelemetryPayload.kt).
public enum TelemetryPayload {
    struct Field { let name: String; let lower: Double; let upper: Double; let integer: Bool }
    struct ArraySpec { let name: String; let count: Int; let lower: Double; let upper: Double }

    static let base: [Field] = [
        .init(name: "speed_kmh", lower: -18, upper: 720, integer: false),
        .init(name: "rpm", lower: 0, upper: 30_000, integer: false),
        .init(name: "current_gear", lower: 0, upper: 15, integer: true),
        .init(name: "throttle_percent", lower: 0, upper: 100, integer: false),
        .init(name: "brake_percent", lower: 0, upper: 100, integer: false),
        .init(name: "fuel_level", lower: 0, upper: 100_000, integer: false),
        .init(name: "fuel_capacity", lower: 0, upper: 100_000, integer: false),
        .init(name: "current_lap", lower: 0, upper: 32_767, integer: true),
        .init(name: "total_laps", lower: 0, upper: 32_767, integer: true),
        .init(name: "best_lap_ms", lower: 0, upper: 4294967295, integer: true),
        .init(name: "last_lap_ms", lower: 0, upper: 4294967295, integer: true),
        .init(name: "race_position", lower: -32_768, upper: 32_767, integer: true),
        .init(name: "race_position_total", lower: -32_768, upper: 32_767, integer: true),
        .init(name: "position_x", lower: -10_000_000, upper: 10_000_000, integer: false),
        .init(name: "position_y", lower: -10_000_000, upper: 10_000_000, integer: false),
        .init(name: "position_z", lower: -10_000_000, upper: 10_000_000, integer: false),
        .init(name: "flags", lower: 0, upper: 65_535, integer: true),
        .init(name: "car_id", lower: 0, upper: 4294967295, integer: true),
    ]
    static let extra: [Field] = [
        .init(name: "boost", lower: -10, upper: 10, integer: false),
        .init(name: "oil_pressure", lower: -100, upper: 1_000, integer: false),
        .init(name: "water_temperature", lower: -100, upper: 400, integer: false),
        .init(name: "oil_temperature", lower: -100, upper: 400, integer: false),
        .init(name: "suggested_gear", lower: 0, upper: 15, integer: true),
        .init(name: "rpm_alert_min", lower: -32_768, upper: 32_767, integer: true),
        .init(name: "rpm_alert_max", lower: -32_768, upper: 32_767, integer: true),
        .init(name: "calculated_max_speed", lower: -32_768, upper: 32_767, integer: true),
        .init(name: "time_of_day_ms", lower: -2147483648, upper: 2147483647, integer: true),
        .init(name: "body_height", lower: -100, upper: 100, integer: false),
        .init(name: "clutch_pedal", lower: -10, upper: 10, integer: false),
        .init(name: "clutch_engagement", lower: -10, upper: 10, integer: false),
        .init(name: "gearbox_rpm", lower: -100_000, upper: 100_000, integer: false),
        .init(name: "transmission_top_speed", lower: -1_000, upper: 1_000, integer: false),
        .init(name: "packet_id", lower: -2147483648, upper: 2147483647, integer: true),
    ]
    static let arrays: [ArraySpec] = [
        .init(name: "tyre_temperatures", count: 4, lower: -100, upper: 300),
        .init(name: "suspension_heights", count: 4, lower: -100, upper: 100),
        .init(name: "wheel_angular_speeds", count: 4, lower: -10_000, upper: 10_000),
        .init(name: "tyre_radii", count: 4, lower: 0, upper: 10),
        .init(name: "gear_ratios", count: 8, lower: -1_000, upper: 1_000),
        .init(name: "angular_velocity", count: 3, lower: -100, upper: 100),
    ]

    public static let legacyNames: Set<String> = Set(base.map(\.name) + ["tyre_temperatures"])

    enum Value { case int(Int64), double(Double), missing }

    static func scalar(_ t: Telemetry, _ name: String) -> Value {
        func d(_ f: Float?) -> Value { f.map { .double(Double($0)) } ?? .missing }
        switch name {
        case "speed_kmh": return .double(t.speedKmh)
        case "rpm": return d(t.rpm)
        case "current_gear": return .int(Int64(t.currentGear))
        case "throttle_percent": return .double(t.throttlePercent)
        case "brake_percent": return .double(t.brakePercent)
        case "fuel_level": return d(t.fuelLevel)
        case "fuel_capacity": return d(t.fuelCapacity)
        case "current_lap": return .int(Int64(t.currentLap))
        case "total_laps": return .int(Int64(t.totalLaps))
        case "best_lap_ms": return .int(t.bestLapMs)
        case "last_lap_ms": return .int(t.lastLapMs)
        case "race_position": return .int(Int64(t.racePosition))
        case "race_position_total": return .int(Int64(t.racePositionTotal))
        case "position_x": return d(t.positionX)
        case "position_y": return d(t.positionY)
        case "position_z": return d(t.positionZ)
        case "flags": return .int(Int64(t.flags))
        case "car_id": return .int(t.carId)
        case "boost": return d(t.boost)
        case "oil_pressure": return d(t.oilPressure)
        case "water_temperature": return d(t.waterTemperature)
        case "oil_temperature": return d(t.oilTemperature)
        case "suggested_gear": return .int(Int64(t.suggestedGear))
        case "rpm_alert_min": return .int(Int64(t.rpmAlertMin))
        case "rpm_alert_max": return .int(Int64(t.rpmAlertMax))
        case "calculated_max_speed": return .int(Int64(t.calculatedMaxSpeed))
        case "time_of_day_ms": return .int(Int64(t.timeOfDayMs))
        case "body_height": return d(t.bodyHeight)
        case "clutch_pedal": return d(t.clutchPedal)
        case "clutch_engagement": return d(t.clutchEngagement)
        case "gearbox_rpm": return d(t.gearboxRpm)
        case "transmission_top_speed": return d(t.transmissionTopSpeed)
        case "packet_id": return .int(Int64(t.packetId))
        default: return .missing
        }
    }

    static func list(_ t: Telemetry, _ name: String) -> [Float?] {
        switch name {
        case "tyre_temperatures": return t.tyreTemperatures.map { $0 }
        case "suspension_heights": return t.suspensionHeights
        case "wheel_angular_speeds": return t.wheelAngularSpeeds.map { $0 }
        case "tyre_radii": return t.tyreRadii.map { $0 }
        case "gear_ratios": return t.gearRatios
        case "angular_velocity": return t.angularVelocity
        default: return []
        }
    }

    /// Charge prête à transmettre, ou nil si une mesure principale est hors bornes.
    /// `legacy` : seulement les champs compris par un poste ingénieur 0.10.
    public static func build(_ t: Telemetry, legacy: Bool = false) -> [String: JSON]? {
        var result: [String: JSON] = [:]
        for field in legacy ? base : base + extra {
            let number: Double
            switch scalar(t, field.name) {
            case .missing: continue
            case .int(let i): number = Double(i)
            case .double(let v): number = v
            }
            guard number.isFinite, number >= field.lower, number <= field.upper else { return nil }
            if case .int(let i) = scalar(t, field.name), field.integer {
                result[field.name] = .int(i)
            } else if field.integer {
                result[field.name] = .int(Int64(number))
            } else {
                result[field.name] = .double(number)
            }
        }
        for spec in arrays {
            if legacy && spec.name != "tyre_temperatures" { continue }
            let items: [Double?] = list(t, spec.name).map { v in v.map { Double($0) } }
            if spec.name == "tyre_temperatures" {
                guard items.count == spec.count,
                      items.allSatisfy({ v in v.map { $0.isFinite && $0 >= spec.lower && $0 <= spec.upper } ?? false })
                else { return nil }
                result[spec.name] = .array(items.map { .double($0!) })
                continue
            }
            // Mesure complémentaire aberrante : inconnue, sans bloquer l'envoi.
            let cleaned: [Double?] = items.map { v in v.flatMap { $0.isFinite && $0 >= spec.lower && $0 <= spec.upper ? $0 : nil } }
            if cleaned.count == spec.count && cleaned.contains(where: { $0 != nil }) {
                result[spec.name] = .array(cleaned.map { $0.map(JSON.double) ?? .null })
            }
        }
        return result
    }
}

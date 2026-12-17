import CryptoKit
import Foundation

/// Chiffrement du relais, identique à racecontrol/relay_protocol.py :
/// sous-clé HKDF-SHA256 (sel = session, info = contexte JSON trié), AES-256-GCM,
/// nonce = version (4 octets) + séquence (8 octets), données authentifiées JSON.
public enum RelayCrypto {
    static let version: Int64 = 1
    static let samplePurpose = "GT7RC relay session key"
    static let notePurpose = "GT7RC relay engineer notes"

    struct CryptoError: Error {}

    static func hex(_ text: String) -> [UInt8] {
        var out: [UInt8] = []
        var index = text.startIndex
        while index < text.endIndex {
            let next = text.index(index, offsetBy: 2)
            out.append(UInt8(text[index..<next], radix: 16)!)
            index = next
        }
        return out
    }

    static func subkey(room: String, car: Int, key: String, session: String, purpose: String) throws -> SymmetricKey {
        let info = try JSONCodec.data(.object(["v": .int(version), "room": .string(room), "car": .int(Int64(car)),
                                               "purpose": .string(purpose)]))
        guard let secret = Base64URL.decode(key) else { throw CryptoError() }
        return HKDF<SHA256>.deriveKey(inputKeyMaterial: SymmetricKey(data: secret), salt: hex(session),
                                      info: info, outputByteCount: 32)
    }

    static func nonce(_ sequence: Int64) throws -> AES.GCM.Nonce {
        var bytes = [UInt8](repeating: 0, count: 12)
        let v = UInt32(version)
        for i in 0..<4 { bytes[i] = UInt8(truncatingIfNeeded: v >> (24 - 8 * UInt32(i))) }
        let s = UInt64(bitPattern: sequence)
        for i in 0..<8 { bytes[4 + i] = UInt8(truncatingIfNeeded: s >> (56 - 8 * UInt64(i))) }
        return try AES.GCM.Nonce(data: bytes)
    }

    static func sampleAAD(room: String, car: Int, session: String, sequence: Int64, challenge: String) throws -> Data {
        try JSONCodec.data(.object(["v": .int(version), "room": .string(room), "car": .int(Int64(car)),
                                    "session": .string(session), "sequence": .int(sequence), "challenge": .string(challenge)]))
    }

    static func noteAAD(room: String, car: Int, session: String, sequence: Int64) throws -> Data {
        try JSONCodec.data(.object(["v": .int(version), "room": .string(room), "car": .int(Int64(car)), "op": .string("note"),
                                    "session": .string(session), "sequence": .int(sequence)]))
    }

    static func seal(_ key: SymmetricKey, _ sequence: Int64, _ aad: Data, _ plaintext: Data) throws -> [UInt8] {
        let box = try AES.GCM.seal(plaintext, using: key, nonce: try nonce(sequence), authenticating: aad)
        return [UInt8](box.ciphertext) + [UInt8](box.tag)  // Même format que AESGCM (Python).
    }

    static func open(_ key: SymmetricKey, _ sequence: Int64, _ aad: Data, _ payload: [UInt8]) throws -> Data {
        guard payload.count >= 16 else { throw CryptoError() }
        let box = try AES.GCM.SealedBox(nonce: try nonce(sequence), ciphertext: Array(payload.dropLast(16)), tag: Array(payload.suffix(16)))
        return try AES.GCM.open(box, using: key, authenticating: aad)
    }

    static func parts(_ invitation: Invitation) throws -> (url: String, room: String, car: Int, key: String) {
        guard case .relay(let url, let room, let car, _, let key) = invitation else { throw CryptoError() }
        return (url, room, car, key)
    }

    /// Trame « sample » ; une session/séquence ne doit jamais être réutilisée.
    public static func encryptSample(_ invitation: Invitation, session: String, sequence: Int64, challenge: String,
                                     telemetry: [String: JSON], ageMs: Double) throws -> [String: JSON] {
        let p = try parts(invitation)
        guard sequence >= 1, (0...1000).contains(ageMs) else { throw CryptoError() }
        let plaintext = try JSONCodec.data(.object(["telemetry": .object(telemetry), "age_ms": .double(ageMs)]))
        let key = try subkey(room: p.room, car: p.car, key: p.key, session: session, purpose: samplePurpose)
        let encrypted = try seal(key, sequence, try sampleAAD(room: p.room, car: p.car, session: session, sequence: sequence,
                                                               challenge: challenge), plaintext)
        return ["v": .int(version), "op": .string("sample"), "session": .string(session), "sequence": .int(sequence),
                "challenge": .string(challenge), "payload": .string(Base64URL.encode(encrypted))]
    }

    /// Déchiffre une trame « sample » (tests et outils) : (télémétrie, âge).
    public static func decryptSample(_ invitation: Invitation, frame: [String: JSON]) throws -> ([String: JSON], Double) {
        let p = try parts(invitation)
        guard let session = frame["session"]?.stringValue, let sequence = frame["sequence"]?.intValue,
              let challenge = frame["challenge"]?.stringValue, let payload = frame["payload"]?.stringValue.flatMap(Base64URL.decode)
        else { throw CryptoError() }
        let key = try subkey(room: p.room, car: p.car, key: p.key, session: session, purpose: samplePurpose)
        let raw = try open(key, sequence, try sampleAAD(room: p.room, car: p.car, session: session, sequence: sequence,
                                                         challenge: challenge), payload)
        let data = try JSONCodec.parse(raw)
        guard let telemetry = data["telemetry"]?.objectValue, let age = data["age_ms"]?.numberValue else { throw CryptoError() }
        return (telemetry, age)
    }

    /// Messages de l'ingénieur : (époque, liste), ou erreur si non authentifiés.
    public static func decryptNote(_ invitation: Invitation, frame: [String: JSON]) throws -> (JSON?, JSON?) {
        let p = try parts(invitation)
        guard Set(frame.keys) == ["v", "op", "session", "sequence", "payload"], frame["v"]?.intValue == version,
              frame["op"]?.stringValue == "note", let session = frame["session"]?.stringValue, session.fullMatch("[0-9a-f]{32}"),
              let sequence = frame["sequence"]?.intValue, sequence >= 1,
              let payload = frame["payload"]?.stringValue.flatMap(Base64URL.decode), (16...2048).contains(payload.count)
        else { throw CryptoError() }
        let key = try subkey(room: p.room, car: p.car, key: p.key, session: session, purpose: notePurpose)
        let raw = try open(key, sequence, try noteAAD(room: p.room, car: p.car, session: session, sequence: sequence), payload)
        let data = try JSONCodec.parse(raw)
        guard data.keys == ["epoch", "notes"] else { throw CryptoError() }
        return (data["epoch"], data["notes"])
    }

    /// Chiffre une livraison de messages (tests : symétrique de l'ingénieur).
    public static func encryptNote(_ invitation: Invitation, session: String, sequence: Int64, epoch: String,
                                   notes: [JSON]) throws -> [String: JSON] {
        let p = try parts(invitation)
        let key = try subkey(room: p.room, car: p.car, key: p.key, session: session, purpose: notePurpose)
        let plaintext = try JSONCodec.data(.object(["epoch": .string(epoch), "notes": .array(notes)]))
        let encrypted = try seal(key, sequence, try noteAAD(room: p.room, car: p.car, session: session, sequence: sequence), plaintext)
        return ["v": .int(version), "op": .string("note"), "session": .string(session), "sequence": .int(sequence),
                "payload": .string(Base64URL.encode(encrypted))]
    }
}

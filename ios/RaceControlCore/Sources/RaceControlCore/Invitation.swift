import Foundation

public struct InvitationError: Error, CustomStringConvertible, LocalizedError {
    public let description: String
    public var errorDescription: String? { description }
    init(_ message: String) { description = message }
}

/// Invitation copiée depuis le poste ingénieur : directe (gt7rc://) ou relais (gt7relay://).
public enum Invitation: Equatable, CustomStringConvertible {
    case direct(host: String, port: Int, car: Int, token: String, fingerprint: String)
    case relay(url: String, room: String, car: Int, token: String, key: String)

    public static let protocolVersion: Int64 = 1

    public var car: Int {
        switch self {
        case .direct(_, _, let car, _, _), .relay(_, _, let car, _, _): return car
        }
    }

    /// Ce qu'on peut afficher sans révéler de secret.
    public var summary: String {
        switch self {
        case .direct(let host, let port, let car, _, _): return "Voiture \(car) · connexion directe vers \(host):\(port)"
        case .relay(let url, _, let car, _, _): return "Voiture \(car) · relais \(URLComponents(string: url)?.host ?? "?")"
        }
    }

    /// Jamais le jeton ni la clé.
    public var description: String {
        switch self {
        case .direct(let host, let port, let car, _, _): return "Direct(\(host):\(port), voiture \(car))"
        case .relay(let url, _, let car, _, _): return "Relay(\(url), voiture \(car))"
        }
    }

    public static func parse(_ text: String) throws -> Invitation {
        let value = text.trimmingCharacters(in: .whitespacesAndNewlines)
        if value.hasPrefix("gt7rc://") { return try parseDirect(String(value.dropFirst(8))) }
        if value.hasPrefix("gt7relay://") { return try parseRelay(String(value.dropFirst(11))) }
        throw InvitationError("Invitation attendue : gt7rc://… ou gt7relay://…")
    }

    static func decode(_ encoded: String, max: Int) throws -> [String: JSON] {
        guard !encoded.isEmpty, encoded.count <= max, encoded.fullMatch("[A-Za-z0-9_-]+={0,2}"),
              let bytes = Base64URL.decode(encoded), let text = String(bytes: bytes, encoding: .utf8),
              let object = try? JSONCodec.parseObject(text)
        else { throw InvitationError("Invitation invalide") }
        return object
    }

    static func car(_ value: JSON?) throws -> Int {
        guard let v = value?.intValue, (1...4).contains(v) else { throw InvitationError("Numéro de voiture invalide") }
        return Int(v)
    }

    static func parseDirect(_ encoded: String) throws -> Invitation {
        let data = try decode(encoded, max: 2002)
        guard Set(data.keys) == ["v", "host", "port", "car", "token", "fingerprint"], data["v"]?.intValue == protocolVersion else {
            throw InvitationError("Invitation ingénieur invalide ou incompatible")
        }
        guard let host = data["host"]?.stringValue, validHost(host) else { throw InvitationError("Adresse ingénieur invalide") }
        guard let port = data["port"]?.intValue, (1...65535).contains(port) else { throw InvitationError("Port ingénieur invalide") }
        guard let token = data["token"]?.stringValue, token.fullMatch("[A-Za-z0-9_-]{43}") else { throw InvitationError("Invitation invalide") }
        guard let fingerprint = data["fingerprint"]?.stringValue, fingerprint.fullMatch("[0-9a-f]{64}") else {
            throw InvitationError("Invitation invalide")
        }
        return .direct(host: host, port: Int(port), car: try car(data["car"]), token: token, fingerprint: fingerprint)
    }

    static func validHost(_ host: String) -> Bool {
        if host.isEmpty || host.count > 253 || host != host.trimmingCharacters(in: .whitespacesAndNewlines) { return false }
        if host.contains(where: { "/\\@?#% \t\r\n\0".contains($0) }) { return false }
        if isIPv4(host) { return true }
        if host.contains(":") { return host.allSatisfy { $0.isASCII && ($0.isLetter || $0.isNumber || $0 == ":" || $0 == ".") } }
        guard host.fullMatch("[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?") else { return false }
        return host.split(separator: ".", omittingEmptySubsequences: false).allSatisfy {
            !$0.isEmpty && $0.count <= 63 && !$0.hasPrefix("-") && !$0.hasSuffix("-")
        }
    }

    /// IPv4 littérale stricte (pas de zéro initial).
    public static func isIPv4(_ text: String) -> Bool {
        let parts = text.split(separator: ".", omittingEmptySubsequences: false)
        return parts.count == 4 && parts.allSatisfy { p in
            !p.isEmpty && p.count <= 3 && p.allSatisfy { $0.isASCII && $0.isNumber } && Int(p)! <= 255 && (p == "0" || !p.hasPrefix("0"))
        }
    }

    static func secret(_ value: JSON?) throws -> String {
        guard let text = value?.stringValue, text.fullMatch("[A-Za-z0-9_-]{43}"),
              let bytes = Base64URL.decode(text), bytes.count == 32, Base64URL.encode(bytes) == text
        else { throw InvitationError("Secret de relais invalide") }
        return text
    }

    public static func validRelayURL(_ url: String) -> Bool {
        if url.isEmpty || url.count > 1024 { return false }
        if url.unicodeScalars.contains(where: { $0.value < 33 || $0.value == 127 || "\\@?#%".unicodeScalars.contains($0) }) { return false }
        guard let c = URLComponents(string: url), let scheme = c.scheme, scheme == "ws" || scheme == "wss",
              url.hasPrefix("\(scheme)://"), c.user == nil, c.password == nil, c.percentEncodedPath == "/relay/v1",
              c.query == nil, c.fragment == nil, let rawHost = c.host, !rawHost.isEmpty
        else { return false }
        if let port = c.port, !(1...65535).contains(port) { return false }
        let host = rawHost.trimmingCharacters(in: CharacterSet(charactersIn: "[]"))
        // WS sans chiffrement uniquement vers la boucle locale (essai).
        return scheme == "wss" || host == "127.0.0.1" || host == "::1"
    }

    static func parseRelay(_ encoded: String) throws -> Invitation {
        let data = try decode(encoded, max: 4000)
        guard Set(data.keys) == ["v", "url", "room", "car", "token", "key"], data["v"]?.intValue == protocolVersion else {
            throw InvitationError("Invitation de relais invalide ou incompatible")
        }
        guard let url = data["url"]?.stringValue, validRelayURL(url) else { throw InvitationError("Adresse de relais invalide") }
        guard let room = data["room"]?.stringValue, room.fullMatch("[0-9a-f]{32}") else { throw InvitationError("Invitation de relais invalide") }
        return .relay(url: url, room: room, car: try car(data["car"]), token: try secret(data["token"]), key: try secret(data["key"]))
    }
}

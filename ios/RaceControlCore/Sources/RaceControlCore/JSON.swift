import Foundation

/// Valeur JSON stricte : un entier reste un entier (le poste ingénieur refuse
/// un entier écrit comme décimal), clés dupliquées refusées.
public indirect enum JSON: Equatable {
    case null
    case bool(Bool)
    case int(Int64)
    case double(Double)
    case string(String)
    case array([JSON])
    case object([String: JSON])

    public subscript(key: String) -> JSON? {
        if case .object(let o) = self { return o[key] }
        return nil
    }

    public var stringValue: String? { if case .string(let s) = self { return s }; return nil }
    public var intValue: Int64? { if case .int(let i) = self { return i }; return nil }
    public var objectValue: [String: JSON]? { if case .object(let o) = self { return o }; return nil }
    public var arrayValue: [JSON]? { if case .array(let a) = self { return a }; return nil }
    /// Nombre (entier ou décimal) en Double.
    public var numberValue: Double? {
        switch self {
        case .int(let i): return Double(i)
        case .double(let d): return d
        default: return nil
        }
    }
    public var keys: Set<String> { Set(objectValue?.keys.map { $0 } ?? []) }
}

public struct JSONError: Error, CustomStringConvertible {
    public let description: String
    init(_ message: String) { description = message }
}

public enum JSONCodec {
    static let maxDepth = 16
    static let maxValues = 8192

    // MARK: Écriture (clés triées par point de code, sans espaces, comme dumps_frame)

    public static func write(_ value: JSON) throws -> String {
        var out = ""
        try append(&out, value)
        return out
    }

    public static func data(_ value: JSON) throws -> Data { Data(try write(value).utf8) }

    static func sortedKeys(_ keys: Dictionary<String, JSON>.Keys) -> [String] {
        keys.sorted { a, b in
            a.unicodeScalars.lexicographicallyPrecedes(b.unicodeScalars) { $0.value < $1.value }
        }
    }

    private static func append(_ out: inout String, _ value: JSON) throws {
        switch value {
        case .null: out += "null"
        case .bool(let b): out += b ? "true" : "false"
        case .int(let i): out += String(i)
        case .double(let d):
            guard d.isFinite else { throw JSONError("Nombre JSON non fini") }
            out += "\(d)"  // Représentation la plus courte, relue à l'identique par Python.
        case .string(let s): appendString(&out, s)
        case .array(let items):
            out += "["
            for (index, item) in items.enumerated() {
                if index > 0 { out += "," }
                try append(&out, item)
            }
            out += "]"
        case .object(let o):
            out += "{"
            for (index, key) in sortedKeys(o.keys).enumerated() {
                if index > 0 { out += "," }
                appendString(&out, key)
                out += ":"
                try append(&out, o[key]!)
            }
            out += "}"
        }
    }

    private static func appendString(_ out: inout String, _ s: String) {
        out += "\""
        for scalar in s.unicodeScalars {
            switch scalar {
            case "\"": out += "\\\""
            case "\\": out += "\\\\"
            case "\n": out += "\\n"
            case "\r": out += "\\r"
            case "\t": out += "\\t"
            case "\u{08}": out += "\\b"
            case "\u{0C}": out += "\\f"
            default:
                if scalar.value < 0x20 {
                    out += String(format: "\\u%04x", scalar.value)
                } else {
                    out.unicodeScalars.append(scalar)
                }
            }
        }
        out += "\""
    }

    // MARK: Lecture

    public static func parse(_ text: String) throws -> JSON {
        var parser = Parser(Array(text.unicodeScalars))
        let value = try parser.value(0)
        parser.skipSpace()
        guard parser.pos == parser.chars.count else { throw JSONError("JSON invalide") }
        return value
    }

    public static func parse(_ data: Data) throws -> JSON {
        guard let text = String(data: data, encoding: .utf8) else { throw JSONError("JSON non UTF-8") }
        return try parse(text)
    }

    public static func parseObject(_ text: String) throws -> [String: JSON] {
        guard let o = try parse(text).objectValue else { throw JSONError("Objet JSON attendu") }
        return o
    }

    private struct Parser {
        let chars: [Unicode.Scalar]
        var pos = 0
        var count = 0

        init(_ chars: [Unicode.Scalar]) { self.chars = chars }

        var current: Unicode.Scalar? { pos < chars.count ? chars[pos] : nil }

        mutating func skipSpace() {
            while let c = current, c == " " || c == "\t" || c == "\r" || c == "\n" { pos += 1 }
        }

        mutating func value(_ depth: Int) throws -> JSON {
            count += 1
            guard depth <= JSONCodec.maxDepth, count <= JSONCodec.maxValues else { throw JSONError("JSON trop profond") }
            skipSpace()
            guard let c = current else { throw JSONError("JSON incomplet") }
            switch c {
            case "{": return try object(depth)
            case "[": return try array(depth)
            case "\"": return .string(try string())
            case "t": try literal("true"); return .bool(true)
            case "f": try literal("false"); return .bool(false)
            case "n": try literal("null"); return .null
            default:
                if c == "-" || ("0"..."9").contains(c) { return try number() }
                throw JSONError("JSON invalide")
            }
        }

        mutating func literal(_ word: String) throws {
            for s in word.unicodeScalars {
                guard current == s else { throw JSONError("JSON invalide") }
                pos += 1
            }
        }

        mutating func object(_ depth: Int) throws -> JSON {
            pos += 1
            var result: [String: JSON] = [:]
            skipSpace()
            if current == "}" { pos += 1; return .object(result) }
            while true {
                skipSpace()
                guard current == "\"" else { throw JSONError("JSON invalide") }
                let key = try string()
                skipSpace()
                guard current == ":" else { throw JSONError("JSON invalide") }
                pos += 1
                guard result[key] == nil else { throw JSONError("Clé JSON dupliquée") }
                result[key] = try value(depth + 1)
                skipSpace()
                guard let c = current else { throw JSONError("JSON incomplet") }
                pos += 1
                if c == "," { continue }
                if c == "}" { return .object(result) }
                throw JSONError("JSON invalide")
            }
        }

        mutating func array(_ depth: Int) throws -> JSON {
            pos += 1
            var result: [JSON] = []
            skipSpace()
            if current == "]" { pos += 1; return .array(result) }
            while true {
                result.append(try value(depth + 1))
                skipSpace()
                guard let c = current else { throw JSONError("JSON incomplet") }
                pos += 1
                if c == "," { continue }
                if c == "]" { return .array(result) }
                throw JSONError("JSON invalide")
            }
        }

        mutating func hex4() throws -> UInt32 {
            guard pos + 4 <= chars.count else { throw JSONError("Texte JSON invalide") }
            let text = String(String.UnicodeScalarView(chars[pos..<pos + 4]))
            guard let v = UInt32(text, radix: 16) else { throw JSONError("Texte JSON invalide") }
            pos += 4
            return v
        }

        mutating func string() throws -> String {
            pos += 1
            var out = String.UnicodeScalarView()
            while true {
                guard let c = current else { throw JSONError("Texte JSON incomplet") }
                pos += 1
                if c == "\"" { return String(out) }
                if c.value < 0x20 { throw JSONError("Caractère de contrôle dans le JSON") }
                if c != "\\" { out.append(c); continue }
                guard let e = current else { throw JSONError("Texte JSON incomplet") }
                pos += 1
                switch e {
                case "\"": out.append("\"")
                case "\\": out.append("\\")
                case "/": out.append("/")
                case "b": out.append("\u{08}")
                case "f": out.append("\u{0C}")
                case "n": out.append("\n")
                case "r": out.append("\r")
                case "t": out.append("\t")
                case "u":
                    var v = try hex4()
                    if (0xD800...0xDBFF).contains(v), current == "\\", pos + 1 < chars.count, chars[pos + 1] == "u" {
                        pos += 2
                        let low = try hex4()
                        guard (0xDC00...0xDFFF).contains(low) else { throw JSONError("Texte JSON invalide") }
                        v = 0x10000 + ((v - 0xD800) << 10) + (low - 0xDC00)
                    }
                    guard let scalar = Unicode.Scalar(v) else { throw JSONError("Texte JSON invalide") }
                    out.append(scalar)
                default: throw JSONError("Échappement JSON invalide")
                }
            }
        }

        mutating func digits() {
            while let c = current, ("0"..."9").contains(c) { pos += 1 }
        }

        mutating func number() throws -> JSON {
            let start = pos
            if current == "-" { pos += 1 }
            digits()
            var decimal = false
            if current == "." { decimal = true; pos += 1; digits() }
            if current == "e" || current == "E" {
                decimal = true
                pos += 1
                if current == "+" || current == "-" { pos += 1 }
                digits()
            }
            let raw = String(String.UnicodeScalarView(chars[start..<pos]))
            if !decimal, let i = Int64(raw) { return .int(i) }
            guard let d = Double(raw), d.isFinite else { throw JSONError("Nombre JSON invalide") }
            return .double(d)
        }
    }
}

import Foundation

/// Messages de l'ingénieur côté pilote : dédoublonnés et remis une seule fois
/// (même règle que racecontrol/notes.py).
public final class NoteInbox {
    public static let maxText = 80
    public static let maxPerDelivery = 4

    private let lock = NSLock()
    private let onNote: (String, Date) -> Void
    public private(set) var epoch = ""
    public private(set) var lastId: Int64 = 0

    public init(onNote: @escaping (String, Date) -> Void) { self.onNote = onNote }

    public func header() -> String {
        lock.lock(); defer { lock.unlock() }
        return "\(epoch.isEmpty ? String(repeating: "0", count: 16) : epoch):\(lastId)"
    }

    /// Traite une livraison ; retourne le dernier identifiant reçu (pour l'accusé).
    @discardableResult
    public func receive(epoch newEpoch: JSON?, notes: JSON?) throws -> Int64 {
        guard let e = newEpoch?.stringValue, e.fullMatch("[0-9a-f]{16}"), let list = notes?.arrayValue, list.count <= Self.maxPerDelivery else {
            throw InvitationError("Livraison de messages invalide.")
        }
        var items: [(Int64, String)] = []
        for item in list {
            guard let o = item.objectValue, Set(o.keys) == ["id", "text"], let id = o["id"]?.intValue, id > 0, id < (1 << 53) else {
                throw InvitationError("Message invalide.")
            }
            items.append((id, try Self.clean(o["text"])))
        }
        items.sort { $0.0 < $1.0 }
        var fresh: [String] = []
        lock.lock()
        if e != epoch {
            epoch = e  // Poste ingénieur redémarré : nouvelle numérotation.
            lastId = 0
        }
        for (id, text) in items where id > lastId {
            lastId = id
            fresh.append(text)
        }
        let last = lastId
        lock.unlock()
        let now = Date()
        for text in fresh { onNote(text, now) }
        return last
    }

    public static func clean(_ value: JSON?) throws -> String {
        guard let text = value?.stringValue else { throw InvitationError("Message attendu sous forme de texte.") }
        let replaced = String(String.UnicodeScalarView(text.unicodeScalars.map { $0.value < 0x20 || $0.value == 0x7F ? " " : $0 }))
        let words = replaced.components(separatedBy: .whitespacesAndNewlines).filter { !$0.isEmpty }
        let joined = words.joined(separator: " ")
        guard !joined.isEmpty else { throw InvitationError("Message vide.") }
        return String(joined.prefix(maxText))
    }
}

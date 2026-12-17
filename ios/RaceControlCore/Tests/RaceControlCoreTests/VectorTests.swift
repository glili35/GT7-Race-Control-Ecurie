import Darwin
import Foundation
import XCTest
@testable import RaceControlCore

/// Vecteurs produits par scripts/mobile_vectors.py à partir du code du poste PC.
enum Vectors {
    static let all: [String: JSON] = {
        let root = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().deletingLastPathComponent()
        let file = root.appendingPathComponent("mobile/core/src/test/resources/vectors.json")
        let text = try! String(contentsOf: file, encoding: .utf8)
        return try! JSONCodec.parseObject(text)
    }()
    static var packets: [[String: JSON]] { all["packets"]!.arrayValue!.map { $0.objectValue! } }
    static var invitations: [String: JSON] { all["invitations"]!.objectValue! }
    static var relay: [String: JSON] { all["relay"]!.objectValue! }

    static func hex(_ text: String) -> [UInt8] { RelayCrypto.hex(text) }

    /// Comparaison stricte : un entier reste entier, un décimal identique au bit près.
    static func same(_ expected: JSON?, _ actual: JSON?) -> Bool { expected == actual }
}

final class PacketTests: XCTestCase {
    func testDecodesLikeThePcStation() throws {
        var checked = 0
        for (index, vector) in Vectors.packets.enumerated() {
            let datagram = Vectors.hex(vector["hex"]!.stringValue!)
            if vector["ok"] != .bool(true) {
                XCTAssertThrowsError(try Gt7Packet.decode(datagram), "paquet \(index)")
                continue
            }
            let t = try Gt7Packet.decode(datagram)
            XCTAssertEqual(vector["speed_kmh"]!.numberValue!, t.speedKmh, "vitesse \(index)")
            XCTAssertEqual(vector["throttle_percent"]!.numberValue!, t.throttlePercent)
            XCTAssertEqual(vector["brake_percent"]!.numberValue!, t.brakePercent)
            XCTAssertEqual(vector["on_track"], .bool(t.onTrack))
            XCTAssertEqual(vector["paused"], .bool(t.paused))
            XCTAssertEqual(vector["loading"], .bool(t.loading))
            let payload = TelemetryPayload.build(t).map(JSON.object)
            XCTAssertEqual(vector["payload"], payload, "charge \(index)")
            XCTAssertEqual(vector["legacy"], TelemetryPayload.build(t, legacy: true).map(JSON.object), "charge 0.10 \(index)")
            // Le JSON envoyé se relit à l'identique.
            XCTAssertEqual(payload, try JSONCodec.parse(try JSONCodec.write(payload!)), "JSON \(index)")
            checked += 1
        }
        XCTAssertEqual(checked, 9)
    }

    func testSalsa20IsSymmetric() {
        let key = (0..<32).map { UInt8($0) }
        let nonce = (0..<8).map { UInt8($0 * 3) }
        let data = (0..<200).map { UInt8(truncatingIfNeeded: $0 * 7) }
        let encrypted = Salsa20.xor(key: key, nonce: nonce, data: data)
        XCTAssertNotEqual(encrypted, data)
        XCTAssertEqual(Salsa20.xor(key: key, nonce: nonce, data: encrypted), data)
    }
}

final class InvitationTests: XCTestCase {
    func testDirect() throws {
        let fields = Vectors.invitations["direct_fields"]!.objectValue!
        let invitation = try Invitation.parse("  \(Vectors.invitations["direct"]!.stringValue!)\n")
        guard case .direct(let host, let port, let car, let token, let fingerprint) = invitation else { return XCTFail() }
        XCTAssertEqual(fields["host"]?.stringValue, host)
        XCTAssertEqual(fields["port"]?.intValue, Int64(port))
        XCTAssertEqual(fields["car"]?.intValue, Int64(car))
        XCTAssertEqual(fields["token"]?.stringValue, token)
        XCTAssertEqual(fields["fingerprint"]?.stringValue, fingerprint)
        XCTAssertFalse(invitation.description.contains(token))
        XCTAssertEqual(invitation.summary, "Voiture 3 · connexion directe vers 192.168.1.20:47800")
    }

    func testRelay() throws {
        let fields = Vectors.invitations["relay_fields"]!.objectValue!
        let invitation = try Invitation.parse(Vectors.invitations["relay"]!.stringValue!)
        guard case .relay(let url, let room, let car, let token, let key) = invitation else { return XCTFail() }
        XCTAssertEqual(fields["url"]?.stringValue, url)
        XCTAssertEqual(fields["room"]?.stringValue, room)
        XCTAssertEqual(fields["car"]?.intValue, Int64(car))
        XCTAssertEqual(fields["key"]?.stringValue, key)
        XCTAssertFalse(invitation.description.contains(key) || invitation.description.contains(token))
    }

    func testRejectsInvalid() {
        for text in Vectors.invitations["invalid"]!.arrayValue! {
            XCTAssertThrowsError(try Invitation.parse(text.stringValue!), text.stringValue!)
        }
    }

    func testRelayURLRules() {
        XCTAssertTrue(Invitation.validRelayURL("wss://relais.example.net/relay/v1"))
        XCTAssertTrue(Invitation.validRelayURL("ws://127.0.0.1:8765/relay/v1"))
        XCTAssertFalse(Invitation.validRelayURL("ws://192.168.1.4/relay/v1"))
        XCTAssertFalse(Invitation.validRelayURL("https://relais.example.net/relay/v1"))
        XCTAssertTrue(Invitation.isIPv4("192.168.1.30"))
        XCTAssertFalse(Invitation.isIPv4("192.168.1.300"))
        XCTAssertFalse(Invitation.isIPv4("01.2.3.4"))
    }
}

final class RelayCryptoTests: XCTestCase {
    let relay = Vectors.relay
    let invitation = try! Invitation.parse(Vectors.invitations["relay"]!.stringValue!)

    func testDecryptsPythonSample() throws {
        let (telemetry, age) = try RelayCrypto.decryptSample(invitation, frame: relay["sample"]!.objectValue!)
        XCTAssertEqual(JSON.object(telemetry), relay["sample_telemetry"])
        XCTAssertEqual(age, relay["sample_age_ms"]!.numberValue!)
    }

    func testEncryptsExactlyLikePython() throws {
        let frame = try RelayCrypto.encryptSample(invitation, session: relay["session"]!.stringValue!, sequence: 8,
                                                  challenge: relay["challenge"]!.stringValue!,
                                                  telemetry: relay["simple_telemetry"]!.objectValue!,
                                                  ageMs: relay["simple_age_ms"]!.numberValue!)
        XCTAssertEqual(try JSONCodec.write(.object(frame)), try JSONCodec.write(relay["simple_frame"]!))
    }

    func testRoundTrip() throws {
        let telemetry = relay["sample_telemetry"]!.objectValue!
        let frame = try RelayCrypto.encryptSample(invitation, session: relay["session"]!.stringValue!, sequence: 11,
                                                  challenge: relay["challenge"]!.stringValue!, telemetry: telemetry, ageMs: 40)
        let (decoded, age) = try RelayCrypto.decryptSample(invitation, frame: frame)
        XCTAssertEqual(decoded, telemetry)
        XCTAssertEqual(age, 40)
    }

    func testDecryptsPythonNote() throws {
        let (epoch, notes) = try RelayCrypto.decryptNote(invitation, frame: relay["note"]!.objectValue!)
        XCTAssertEqual(epoch, relay["note_epoch"])
        XCTAssertEqual(notes, relay["notes"])
    }

    func testRejectsTamperedNote() throws {
        var note = relay["note"]!.objectValue!
        note["sequence"] = .int(note["sequence"]!.intValue! + 1)
        XCTAssertThrowsError(try RelayCrypto.decryptNote(invitation, frame: note))
        guard case .relay(let url, let room, _, let token, let key) = invitation else { return XCTFail() }
        let other = Invitation.relay(url: url, room: room, car: 3, token: token, key: key)
        XCTAssertThrowsError(try RelayCrypto.decryptNote(other, frame: relay["note"]!.objectValue!))
    }
}

final class NoteInboxTests: XCTestCase {
    func testDeliversEachNoteOnceInOrder() throws {
        var received: [String] = []
        let inbox = NoteInbox { text, _ in received.append(text) }
        XCTAssertEqual(inbox.header(), "0000000000000000:0")
        let epoch = JSON.string("0123456789abcdef")
        func note(_ id: Int64, _ text: String) -> JSON { .object(["id": .int(id), "text": .string(text)]) }
        XCTAssertEqual(try inbox.receive(epoch: epoch, notes: .array([note(5, "B"), note(4, " A\n  a ")])), 5)
        XCTAssertEqual(try inbox.receive(epoch: epoch, notes: .array([note(5, "B")])), 5)
        XCTAssertEqual(received, ["A a", "B"])
        XCTAssertEqual(inbox.header(), "0123456789abcdef:5")
        XCTAssertEqual(try inbox.receive(epoch: .string("fedcba9876543210"), notes: .array([note(1, "C")])), 1)
        XCTAssertEqual(received, ["A a", "B", "C"])
        XCTAssertThrowsError(try inbox.receive(epoch: epoch, notes: .array([note(9, "ok"), note(10, "  ")])))
        XCTAssertEqual(received.count, 3)
        XCTAssertEqual(try NoteInbox.clean(.string(String(repeating: "x", count: 200))).count, 80)
    }

    func testJSONStrictness() {
        XCTAssertThrowsError(try JSONCodec.parse("{\"a\":1,\"a\":2}"))
        XCTAssertEqual(try JSONCodec.parse("5"), .int(5))
        XCTAssertEqual(try JSONCodec.parse("5.0"), .double(5))
        XCTAssertEqual(try JSONCodec.write(.object(["b": .int(1), "a": .array([.double(1.5), .null])])), "{\"a\":[1.5,null],\"b\":1}")
        XCTAssertEqual(try JSONCodec.parse("\"\\u00e9\\ud83c\\udfc1\""), .string("é🏁"))
    }
}

final class ReceiverTests: XCTestCase {
    func testHeartbeatAndDecodeOnLoopback() throws {
        // Fausse PS5 : socket UDP sur la boucle locale.
        let ps5 = Darwin.socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)
        defer { Darwin.close(ps5) }
        var addr = Gt7Receiver.address("127.0.0.1", 0)
        _ = withUnsafePointer(to: &addr) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
            Darwin.bind(ps5, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) } }
        var length = socklen_t(MemoryLayout<sockaddr_in>.size)
        _ = withUnsafeMutablePointer(to: &addr) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
            Darwin.getsockname(ps5, $0, &length) } }
        let ps5Port = Int(UInt16(bigEndian: addr.sin_port))
        var timeout = timeval(tv_sec: 3, tv_usec: 0)
        Darwin.setsockopt(ps5, SOL_SOCKET, SO_RCVTIMEO, &timeout, socklen_t(MemoryLayout<timeval>.size))

        let listenPort = 40_000 + Int.random(in: 0..<20_000)
        let received = NSCondition()
        var count = 0
        let receiver = try Gt7Receiver(ps5Ip: "127.0.0.1", listenPort: listenPort, heartbeatPort: ps5Port,
                                       heartbeatIntervalMs: 200, bindAddress: "127.0.0.1",
                                       onTelemetry: { _ in received.lock(); count += 1; received.broadcast(); received.unlock() })
        try receiver.start()
        defer { receiver.stop() }
        var byte: UInt8 = 0
        XCTAssertEqual(Darwin.recv(ps5, &byte, 1, 0), 1)
        XCTAssertEqual(byte, 0x41)
        var target = Gt7Receiver.address("127.0.0.1", UInt16(listenPort))
        for vector in Vectors.packets {
            var bytes = Vectors.hex(vector["hex"]!.stringValue!)
            _ = withUnsafePointer(to: &target) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                Darwin.sendto(ps5, &bytes, bytes.count, 0, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) } }
        }
        received.lock()
        let deadline = Date().addingTimeInterval(3)
        while count < 9 && received.wait(until: deadline) {}
        received.unlock()
        Thread.sleep(forTimeInterval: 0.2)
        let stats = receiver.stats()
        XCTAssertEqual(stats.decoded, 9)
        XCTAssertEqual(stats.invalid, 3)
        XCTAssertEqual(stats.ps5Address, "127.0.0.1")
    }
}

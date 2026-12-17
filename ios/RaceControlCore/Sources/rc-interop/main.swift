// Outil de test d'interopérabilité avec le poste ingénieur Python
// (scripts/check_mobile_interop.py), mêmes commandes que le client Kotlin.
// L'invitation est lue dans un fichier, jamais en argument.
import Foundation
import RaceControlCore

func emit(_ object: [String: JSON]) {
    if let line = try? JSONCodec.write(.object(object)) {
        print(line)
        fflush(stdout)
    }
}

func read(_ path: String) -> String { (try? String(contentsOfFile: path, encoding: .utf8)) ?? "" }

func hexBytes(_ text: String) -> [UInt8] {
    var out: [UInt8] = []
    var index = text.startIndex
    while index < text.endIndex {
        let next = text.index(index, offsetBy: 2)
        out.append(UInt8(text[index..<next], radix: 16) ?? 0)
        index = next
    }
    return out
}

let args = CommandLine.arguments
switch args.count > 1 ? args[1] : "" {
case "decode":
    for line in read(args[2]).split(separator: "\n") where !line.trimmingCharacters(in: .whitespaces).isEmpty {
        do {
            let t = try Gt7Packet.decode(hexBytes(line.trimmingCharacters(in: .whitespaces)))
            emit(["ok": .bool(true), "payload": TelemetryPayload.build(t).map(JSON.object) ?? .null,
                  "legacy": TelemetryPayload.build(t, legacy: true).map(JSON.object) ?? .null])
        } catch {
            emit(["ok": .bool(false), "error": .string("\(error)")])
        }
    }
case "check":
    let check = ConnectionChecks.check(read(args[2]))
    emit(["ok": .bool(check.ok), "code": .string(check.code), "message": .string(check.message)])
case "run":
    let session = try PilotSession(invitation: read(args[2]), ps5Ip: args[3], listenPort: Int(args[4])!,
                                   heartbeatPort: Int(args[5])!, bindAddress: "127.0.0.1",
                                   onNote: { text, _ in emit(["event": .string("note"), "text": .string(text)]) })
    try session.start()
    var lastLink = ""
    let end = Date().addingTimeInterval(Double(args[6])!)
    while Date() < end {
        Thread.sleep(forTimeInterval: 0.1)
        let state = session.state()
        if state.linkStatus != lastLink {
            lastLink = state.linkStatus
            emit(["event": .string("link"), "status": .string(lastLink)])
        }
    }
    let stats = session.state().stats
    session.stop()
    emit(["event": .string("done"), "decoded": .int(Int64(stats?.decoded ?? 0)), "invalid": .int(Int64(stats?.invalid ?? 0)),
          "rejected": .int(Int64(stats?.rejected ?? 0))])
default:
    FileHandle.standardError.write(Data("Usage : decode <fichier> | check <invitation> | run <invitation> <ip> <port> <port-hb> <s>\n".utf8))
    exit(2)
}

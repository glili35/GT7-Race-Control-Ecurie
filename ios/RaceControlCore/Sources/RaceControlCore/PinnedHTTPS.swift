import CryptoKit
import Foundation
import Network
import Security

public struct PinMismatchError: Error {}
public struct LinkError: Error, CustomStringConvertible {
    public let description: String
    init(_ message: String) { description = message }
}

/// Requête HTTPS unique vers le poste ingénieur : TLS 1.2+, confiance = empreinte
/// SHA-256 du certificat fournie dans l'invitation (le nom d'hôte n'est pas vérifié).
/// Le poste ingénieur ferme la connexion après chaque réponse.
enum PinnedHTTPS {
    static func sha256Hex(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    static func constantTimeEqual(_ a: String, _ b: String) -> Bool {
        let x = Array(a.utf8), y = Array(b.utf8)
        guard x.count == y.count else { return false }
        var diff: UInt8 = 0
        for i in 0..<x.count { diff |= x[i] ^ y[i] }
        return diff == 0
    }

    final class State {
        let lock = NSLock()
        var pinFailed = false
        var buffer = Data()
        var finished = false
        var error: Error?
    }

    /// POST bloquant ; retourne (statut, corps). À appeler hors du fil principal.
    static func post(host: String, port: Int, fingerprint: String, path: String, headers: [(String, String)],
                     body: Data, timeout: TimeInterval, maxResponse: Int = 65_536) throws -> (Int, Data) {
        let queue = DispatchQueue(label: "racecontrol.https")
        let state = State()
        let tls = NWProtocolTLS.Options()
        sec_protocol_options_set_min_tls_protocol_version(tls.securityProtocolOptions, .TLSv12)
        sec_protocol_options_set_verify_block(tls.securityProtocolOptions, { _, trust, complete in
            let secTrust = sec_trust_copy_ref(trust).takeRetainedValue()
            var ok = false
            if let chain = SecTrustCopyCertificateChain(secTrust) as? [SecCertificate], let leaf = chain.first {
                ok = constantTimeEqual(sha256Hex(SecCertificateCopyData(leaf) as Data), fingerprint)
            }
            if !ok { state.lock.lock(); state.pinFailed = true; state.lock.unlock() }
            complete(ok)
        }, queue)
        let tcp = NWProtocolTCP.Options()
        tcp.connectionTimeout = max(1, Int(timeout.rounded(.up)))
        tcp.noDelay = true
        let parameters = NWParameters(tls: tls, tcp: tcp)
        parameters.preferNoProxies = true
        guard let nwPort = NWEndpoint.Port(rawValue: UInt16(port)) else { throw LinkError("Port invalide") }
        let connection = NWConnection(host: NWEndpoint.Host(host), port: nwPort, using: parameters)
        let done = DispatchSemaphore(value: 0)

        func finish(_ error: Error?) {
            state.lock.lock()
            let first = !state.finished
            if first { state.finished = true; state.error = error }
            state.lock.unlock()
            if first { done.signal() }
        }

        func receive() {
            connection.receive(minimumIncompleteLength: 1, maximumLength: 16_384) { data, _, complete, error in
                if let data = data, !data.isEmpty {
                    state.lock.lock()
                    state.buffer.append(data)
                    let size = state.buffer.count
                    let full = responseComplete(state.buffer)
                    state.lock.unlock()
                    if size > maxResponse { finish(LinkError("Réponse trop grande")); return }
                    if full { finish(nil); return }
                }
                if let error = error { finish(error); return }
                if complete { finish(nil); return }
                receive()
            }
        }

        var request = "POST \(path) HTTP/1.1\r\nHost: \(hostHeader(host, port))\r\nContent-Length: \(body.count)\r\nConnection: close\r\n"
        for (name, value) in headers { request += "\(name): \(value)\r\n" }
        request += "\r\n"
        var payload = Data(request.utf8)
        payload.append(body)

        connection.stateUpdateHandler = { s in
            switch s {
            case .ready:
                connection.send(content: payload, completion: .contentProcessed { error in
                    if let error = error { finish(error) } else { receive() }
                })
            case .failed(let error): finish(error)
            case .waiting(let error): finish(error)  // Réseau indisponible : pas d'attente infinie.
            case .cancelled: finish(LinkError("Connexion annulée"))
            default: break
            }
        }
        connection.start(queue: queue)
        let timedOut = done.wait(timeout: .now() + timeout) == .timedOut
        connection.cancel()
        state.lock.lock()
        let pinFailed = state.pinFailed, error = state.error, buffer = state.buffer
        state.lock.unlock()
        if pinFailed { throw PinMismatchError() }
        if timedOut { throw LinkError("Délai dépassé") }
        if let error = error { throw error }
        return try parseResponse(buffer)
    }

    static func hostHeader(_ host: String, _ port: Int) -> String {
        host.contains(":") ? "[\(host)]:\(port)" : "\(host):\(port)"
    }

    static let headerEnd = Data("\r\n\r\n".utf8)

    static func split(_ data: Data) -> (head: String, body: Data)? {
        guard let range = data.range(of: headerEnd) else { return nil }
        guard let head = String(data: data[data.startIndex..<range.lowerBound], encoding: .isoLatin1) else { return nil }
        return (head, Data(data[range.upperBound...]))
    }

    static func contentLength(_ head: String) -> Int? {
        for line in head.components(separatedBy: "\r\n").dropFirst() {
            let parts = line.split(separator: ":", maxSplits: 1)
            if parts.count == 2, parts[0].trimmingCharacters(in: .whitespaces).lowercased() == "content-length" {
                return Int(parts[1].trimmingCharacters(in: .whitespaces))
            }
        }
        return nil
    }

    static func responseComplete(_ data: Data) -> Bool {
        guard let (head, body) = split(data), let length = contentLength(head) else { return false }
        return body.count >= length
    }

    static func parseResponse(_ data: Data) throws -> (Int, Data) {
        guard let (head, body) = split(data) else { throw LinkError("Réponse incomplète") }
        let status = head.components(separatedBy: "\r\n").first?.split(separator: " ")
        guard let fields = status, fields.count >= 2, fields[0].hasPrefix("HTTP/1."), let code = Int(fields[1]) else {
            throw LinkError("Réponse invalide")
        }
        let length = contentLength(head) ?? body.count
        guard body.count >= length else { throw LinkError("Réponse incomplète") }
        return (code, body.prefix(length))
    }
}

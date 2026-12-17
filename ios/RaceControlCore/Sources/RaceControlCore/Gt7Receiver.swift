import Darwin
import Foundation

/// Compteurs publics du récepteur (aucune donnée personnelle).
public struct ReceiverStats: Equatable {
    public var datagrams: Int
    public var decoded: Int
    public var rejected: Int
    public var invalid: Int
    public var packetsPerSecond: Double
    public var ps5Address: String?
    public var lastTelemetryAgeMs: Int?
    public var broadcastBlocked: Bool
}

public struct ReceiverError: Error, CustomStringConvertible, LocalizedError {
    public let description: String
    public var errorDescription: String? { description }
}

/// Récepteur UDP Gran Turismo 7 (comme racecontrol/telemetry/receiver.py) :
/// écoute sur 33740, heartbeat « A » vers 33739 toutes les 1,6 s.
/// Sur iOS, la diffusion générale demande une autorisation Apple spéciale :
/// sans elle, l'adresse de la PS5 doit être saisie.
public final class Gt7Receiver {
    static let staleNs: UInt64 = 3_000_000_000

    public let ps5Ip: String?
    let listenPort: UInt16, heartbeatPort: UInt16, heartbeatIntervalMs: Int, bindAddress: String
    private let onTelemetry: (Telemetry) -> Void
    private let onStatus: (String) -> Void

    private let lock = NSLock()
    private var fd: Int32 = -1
    private var running = false
    private var receiver: Thread?
    private var heartbeat: Thread?
    private var discovered: String?
    private var lastTelemetry: UInt64?
    private var staleNotified = false
    private var lastRejectionLog: UInt64 = 0
    private var counts = (datagrams: 0, decoded: 0, rejected: 0, invalid: 0)
    private var recent: [UInt64] = []
    private var broadcastBlocked = false

    public init(ps5Ip: String? = nil, listenPort: Int = 33740, heartbeatPort: Int = 33739, heartbeatIntervalMs: Int = 1600,
                bindAddress: String = "0.0.0.0", onTelemetry: @escaping (Telemetry) -> Void = { _ in },
                onStatus: @escaping (String) -> Void = { _ in }) throws {
        let ip = ps5Ip?.trimmingCharacters(in: .whitespacesAndNewlines)
        if let ip = ip, !ip.isEmpty, !Invitation.isIPv4(ip) { throw ReceiverError(description: "Adresse IPv4 PS5 invalide") }
        guard (1...65535).contains(listenPort), (1...65535).contains(heartbeatPort), heartbeatIntervalMs > 0 else {
            throw ReceiverError(description: "Ports invalides")
        }
        self.ps5Ip = (ip?.isEmpty ?? true) ? nil : ip
        self.listenPort = UInt16(listenPort)
        self.heartbeatPort = UInt16(heartbeatPort)
        self.heartbeatIntervalMs = heartbeatIntervalMs
        self.bindAddress = bindAddress
        self.onTelemetry = onTelemetry
        self.onStatus = onStatus
    }

    public var isRunning: Bool { lock.lock(); defer { lock.unlock() }; return running }

    static func address(_ ip: String, _ port: UInt16) -> sockaddr_in {
        var a = sockaddr_in()
        a.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        a.sin_family = sa_family_t(AF_INET)
        a.sin_port = port.bigEndian
        inet_pton(AF_INET, ip, &a.sin_addr)
        return a
    }

    public func start() throws {
        lock.lock()
        if running { lock.unlock(); return }
        discovered = nil; lastTelemetry = nil; staleNotified = false; broadcastBlocked = false
        let s = Darwin.socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)
        guard s >= 0 else { lock.unlock(); throw ReceiverError(description: "Socket UDP indisponible") }
        var on: Int32 = 1
        Darwin.setsockopt(s, SOL_SOCKET, SO_BROADCAST, &on, socklen_t(MemoryLayout<Int32>.size))
        var timeout = timeval(tv_sec: 0, tv_usec: 250_000)
        Darwin.setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &timeout, socklen_t(MemoryLayout<timeval>.size))
        var addr = Self.address(bindAddress, listenPort)
        let bound = withUnsafePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.bind(s, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) }
        }
        guard bound == 0 else {
            let busy = errno == EADDRINUSE
            Darwin.close(s)
            lock.unlock()
            throw ReceiverError(description: busy
                ? "Le port UDP \(listenPort) est déjà utilisé. Ferme l'autre application de télémétrie."
                : "Impossible d'écouter la PS5 sur le port \(listenPort).")
        }
        fd = s
        running = true
        let r = Thread { [weak self] in self?.receiveLoop() }
        r.name = "gt7-udp-receiver"
        let h = Thread { [weak self] in self?.heartbeatLoop() }
        h.name = "gt7-heartbeat"
        receiver = r; heartbeat = h
        lock.unlock()
        r.start(); h.start()
        onStatus("Écoute de la PS5 sur le port \(listenPort)")
    }

    public func stop() {
        lock.lock()
        guard running else { lock.unlock(); return }
        running = false
        let s = fd
        fd = -1
        let threads = [receiver, heartbeat]
        receiver = nil; heartbeat = nil
        lock.unlock()
        shutdown(s, SHUT_RDWR)
        Darwin.close(s)
        let deadline = Date().addingTimeInterval(2)
        for t in threads.compactMap({ $0 }) where t != Thread.current {
            while t.isExecuting && Date() < deadline { Thread.sleep(forTimeInterval: 0.02) }
        }
        onStatus("Récepteur PS5 arrêté")
    }

    public func stats() -> ReceiverStats {
        let now = DispatchTime.now().uptimeNanoseconds
        lock.lock(); defer { lock.unlock() }
        recent.removeAll { now &- $0 > 2_000_000_000 }
        return ReceiverStats(datagrams: counts.datagrams, decoded: counts.decoded, rejected: counts.rejected,
                             invalid: counts.invalid, packetsPerSecond: Double(recent.count) / 2,
                             ps5Address: ps5Ip ?? discovered,
                             lastTelemetryAgeMs: lastTelemetry.map { Int((now &- $0) / 1_000_000) },
                             broadcastBlocked: broadcastBlocked)
    }

    /// Source verrouillée : IP saisie, ou console découverte dont la télémétrie a moins de 3 s.
    private func activeSource(_ now: UInt64) -> String? {
        if let ip = ps5Ip { return ip }
        guard let last = lastTelemetry, now &- last <= Self.staleNs else { return nil }
        return discovered
    }

    private func heartbeatTargets() -> [String] {
        lock.lock()
        let source = activeSource(DispatchTime.now().uptimeNanoseconds)
        lock.unlock()
        if let source = source { return [source] }
        var targets = ["255.255.255.255"]
        var interfaces: UnsafeMutablePointer<ifaddrs>?
        if getifaddrs(&interfaces) == 0 {
            var cursor = interfaces
            while let entry = cursor?.pointee {
                let flags = Int32(entry.ifa_flags)
                if flags & IFF_UP != 0, flags & IFF_LOOPBACK == 0, flags & IFF_BROADCAST != 0,
                   entry.ifa_addr?.pointee.sa_family == sa_family_t(AF_INET), let broadcast = entry.ifa_dstaddr {
                    var host = [CChar](repeating: 0, count: Int(NI_MAXHOST))
                    if getnameinfo(broadcast, socklen_t(MemoryLayout<sockaddr_in>.size), &host, socklen_t(host.count),
                                   nil, 0, NI_NUMERICHOST) == 0 {
                        let text = String(cString: host)
                        if !targets.contains(text) { targets.append(text) }
                    }
                }
                cursor = entry.ifa_next
            }
            freeifaddrs(interfaces)
        }
        return targets
    }

    private func heartbeatLoop() {
        var payload: UInt8 = 0x41  // « A »
        while isRunning {
            lock.lock(); let s = fd; lock.unlock()
            if s < 0 { break }
            var blocked = false
            for target in heartbeatTargets() {
                var addr = Self.address(target, heartbeatPort)
                let sent = withUnsafePointer(to: &addr) {
                    $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                        Darwin.sendto(s, &payload, 1, 0, $0, socklen_t(MemoryLayout<sockaddr_in>.size))
                    }
                }
                if sent < 0 && target != ps5Ip { blocked = true }
            }
            lock.lock(); broadcastBlocked = ps5Ip == nil && blocked && discovered == nil; lock.unlock()
            let end = Date().addingTimeInterval(Double(heartbeatIntervalMs) / 1000)
            while isRunning && Date() < end { Thread.sleep(forTimeInterval: 0.05) }
        }
    }

    private func receiveLoop() {
        var buffer = [UInt8](repeating: 0, count: 4096)
        while isRunning {
            lock.lock(); let s = fd; lock.unlock()
            if s < 0 { break }
            var source = sockaddr_in()
            var length = socklen_t(MemoryLayout<sockaddr_in>.size)
            let n = withUnsafeMutablePointer(to: &source) {
                $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.recvfrom(s, &buffer, buffer.count, 0, $0, &length) }
            }
            if n < 0 {
                if errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR { checkStale(); continue }
                break
            }
            var ipBuffer = [CChar](repeating: 0, count: Int(INET_ADDRSTRLEN))
            inet_ntop(AF_INET, &source.sin_addr, &ipBuffer, socklen_t(INET_ADDRSTRLEN))
            let sourceIp = String(cString: ipBuffer)
            let now = DispatchTime.now().uptimeNanoseconds
            lock.lock()
            let expected = activeSource(now)
            if let expected = expected, expected != sourceIp {
                counts.rejected += 1
                let log = lastRejectionLog == 0 || now &- lastRejectionLog >= 30_000_000_000
                if log { lastRejectionLog = now }
                lock.unlock()
                if log { onStatus("Paquets ignorés : autre source que la PS5 sélectionnée") }
                continue
            }
            counts.datagrams += 1
            lock.unlock()
            guard let telemetry = try? Gt7Packet.decode(Array(buffer[0..<n])) else {
                lock.lock(); counts.invalid += 1; lock.unlock()
                continue
            }
            lock.lock()
            counts.decoded += 1
            let newDiscovery = ps5Ip == nil && discovered != sourceIp
            discovered = sourceIp
            let stamp = DispatchTime.now().uptimeNanoseconds
            lastTelemetry = stamp
            staleNotified = false
            broadcastBlocked = false
            recent.append(stamp)
            if recent.count > 400 { recent.removeFirst(recent.count - 400) }
            lock.unlock()
            if newDiscovery { onStatus("PS5 détectée : \(sourceIp)") }
            onTelemetry(telemetry)
        }
    }

    private func checkStale() {
        lock.lock()
        guard let last = lastTelemetry, DispatchTime.now().uptimeNanoseconds &- last >= Self.staleNs, !staleNotified else {
            lock.unlock(); return
        }
        staleNotified = true
        lock.unlock()
        onStatus("Aucune donnée PS5 valide depuis plus de 3 secondes")
    }
}

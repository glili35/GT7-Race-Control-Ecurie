/// Salsa20/20, clé 32 octets, nonce 8 octets, compteur 64 bits partant de zéro
/// (comme PyCryptodome côté PC et mobile/core côté Android).
public enum Salsa20 {
    private static let sigma: [UInt32] = [0x61707865, 0x3320646e, 0x79622d32, 0x6b206574]

    public static func xor(key: [UInt8], nonce: [UInt8], data: [UInt8]) -> [UInt8] {
        precondition(key.count == 32 && nonce.count == 8)
        var state = [UInt32](repeating: 0, count: 16)
        state[0] = sigma[0]; state[5] = sigma[1]; state[10] = sigma[2]; state[15] = sigma[3]
        for i in 0..<4 {
            state[1 + i] = le(key, i * 4)
            state[11 + i] = le(key, 16 + i * 4)
        }
        state[6] = le(nonce, 0)
        state[7] = le(nonce, 4)
        var out = [UInt8](repeating: 0, count: data.count)
        var counter: UInt64 = 0
        var offset = 0
        while offset < data.count {
            state[8] = UInt32(truncatingIfNeeded: counter)
            state[9] = UInt32(truncatingIfNeeded: counter >> 32)
            let block = core(state)
            let n = min(64, data.count - offset)
            for i in 0..<n { out[offset + i] = data[offset + i] ^ block[i] }
            offset += n
            counter &+= 1
        }
        return out
    }

    private static func le(_ b: [UInt8], _ i: Int) -> UInt32 {
        UInt32(b[i]) | UInt32(b[i + 1]) << 8 | UInt32(b[i + 2]) << 16 | UInt32(b[i + 3]) << 24
    }

    private static func rotl(_ v: UInt32, _ n: UInt32) -> UInt32 { (v << n) | (v >> (32 - n)) }

    private static func core(_ input: [UInt32]) -> [UInt8] {
        var x = input
        func r(_ a: Int, _ b: Int, _ c: Int, _ n: UInt32) { x[a] ^= rotl(x[b] &+ x[c], n) }
        for _ in 0..<10 {
            r(4, 0, 12, 7); r(8, 4, 0, 9); r(12, 8, 4, 13); r(0, 12, 8, 18)
            r(9, 5, 1, 7); r(13, 9, 5, 9); r(1, 13, 9, 13); r(5, 1, 13, 18)
            r(14, 10, 6, 7); r(2, 14, 10, 9); r(6, 2, 14, 13); r(10, 6, 2, 18)
            r(3, 15, 11, 7); r(7, 3, 15, 9); r(11, 7, 3, 13); r(15, 11, 7, 18)
            r(1, 0, 3, 7); r(2, 1, 0, 9); r(3, 2, 1, 13); r(0, 3, 2, 18)
            r(6, 5, 4, 7); r(7, 6, 5, 9); r(4, 7, 6, 13); r(5, 4, 7, 18)
            r(11, 10, 9, 7); r(8, 11, 10, 9); r(9, 8, 11, 13); r(10, 9, 8, 18)
            r(12, 15, 14, 7); r(13, 12, 15, 9); r(14, 13, 12, 13); r(15, 14, 13, 18)
        }
        var out = [UInt8](repeating: 0, count: 64)
        for i in 0..<16 {
            let v = x[i] &+ input[i]
            out[i * 4] = UInt8(truncatingIfNeeded: v)
            out[i * 4 + 1] = UInt8(truncatingIfNeeded: v >> 8)
            out[i * 4 + 2] = UInt8(truncatingIfNeeded: v >> 16)
            out[i * 4 + 3] = UInt8(truncatingIfNeeded: v >> 24)
        }
        return out
    }
}

package io.github.glili35.racecontrol.core

/**
 * Salsa20/20 (D. J. Bernstein), clé de 32 octets, nonce de 8 octets, compteur
 * de bloc 64 bits partant de zéro : le même algorithme que PyCryptodome
 * utilisé par le poste PC pour déchiffrer les paquets GT7.
 */
object Salsa20 {
    private val SIGMA = "expand 32-byte k".toByteArray(Charsets.US_ASCII)

    fun xor(key: ByteArray, nonce: ByteArray, data: ByteArray): ByteArray {
        require(key.size == 32) { "Clé Salsa20 de 32 octets attendue" }
        require(nonce.size == 8) { "Nonce Salsa20 de 8 octets attendu" }
        val state = IntArray(16)
        state[0] = le(SIGMA, 0); state[5] = le(SIGMA, 4); state[10] = le(SIGMA, 8); state[15] = le(SIGMA, 12)
        for (i in 0 until 4) state[1 + i] = le(key, i * 4)
        for (i in 0 until 4) state[11 + i] = le(key, 16 + i * 4)
        state[6] = le(nonce, 0)
        state[7] = le(nonce, 4)
        val out = ByteArray(data.size)
        val block = ByteArray(64)
        var counter = 0L
        var offset = 0
        while (offset < data.size) {
            state[8] = counter.toInt()
            state[9] = (counter ushr 32).toInt()
            core(state, block)
            val n = minOf(64, data.size - offset)
            for (i in 0 until n) out[offset + i] = (data[offset + i].toInt() xor block[i].toInt()).toByte()
            offset += n
            counter++
        }
        return out
    }

    private fun le(b: ByteArray, i: Int): Int =
        (b[i].toInt() and 0xff) or ((b[i + 1].toInt() and 0xff) shl 8) or
            ((b[i + 2].toInt() and 0xff) shl 16) or ((b[i + 3].toInt() and 0xff) shl 24)

    private fun core(input: IntArray, output: ByteArray) {
        val x = input.copyOf()
        fun r(a: Int, b: Int, c: Int, n: Int) {
            x[a] = x[a] xor Integer.rotateLeft(x[b] + x[c], n)
        }
        repeat(10) {
            r(4, 0, 12, 7); r(8, 4, 0, 9); r(12, 8, 4, 13); r(0, 12, 8, 18)
            r(9, 5, 1, 7); r(13, 9, 5, 9); r(1, 13, 9, 13); r(5, 1, 13, 18)
            r(14, 10, 6, 7); r(2, 14, 10, 9); r(6, 2, 14, 13); r(10, 6, 2, 18)
            r(3, 15, 11, 7); r(7, 3, 15, 9); r(11, 7, 3, 13); r(15, 11, 7, 18)
            r(1, 0, 3, 7); r(2, 1, 0, 9); r(3, 2, 1, 13); r(0, 3, 2, 18)
            r(6, 5, 4, 7); r(7, 6, 5, 9); r(4, 7, 6, 13); r(5, 4, 7, 18)
            r(11, 10, 9, 7); r(8, 11, 10, 9); r(9, 8, 11, 13); r(10, 9, 8, 18)
            r(12, 15, 14, 7); r(13, 12, 15, 9); r(14, 13, 12, 13); r(15, 14, 13, 18)
        }
        for (i in 0 until 16) {
            val v = x[i] + input[i]
            output[i * 4] = v.toByte()
            output[i * 4 + 1] = (v ushr 8).toByte()
            output[i * 4 + 2] = (v ushr 16).toByte()
            output[i * 4 + 3] = (v ushr 24).toByte()
        }
    }
}

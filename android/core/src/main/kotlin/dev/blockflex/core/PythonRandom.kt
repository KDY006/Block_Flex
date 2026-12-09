package dev.blockflex.core

// MT19937 with CPython's integer seed and 53-bit output, for repeatable cross-platform rollouts.
internal class PythonRandom(seed: Long) {
    private val state = IntArray(624)
    private var index = state.size

    init {
        val magnitude = if (seed >= 0) seed.toULong() else 0UL - seed.toULong()
        val high = (magnitude shr 32).toInt()
        val key = if (high == 0) intArrayOf(magnitude.toInt()) else intArrayOf(magnitude.toInt(), high)
        state[0] = 19650218
        for (i in 1 until state.size) {
            val prev = state[i - 1]
            state[i] = 1812433253 * (prev xor (prev ushr 30)) + i
        }
        var i = 1
        var j = 0
        repeat(state.size) {
            val prev = state[i - 1]
            state[i] = (state[i] xor ((prev xor (prev ushr 30)) * 1664525)) + key[j] + j
            i++
            j = (j + 1) % key.size
            if (i == state.size) {
                state[0] = state.last()
                i = 1
            }
        }
        repeat(state.size - 1) {
            val prev = state[i - 1]
            state[i] = (state[i] xor ((prev xor (prev ushr 30)) * 1566083941)) - i
            i++
            if (i == state.size) {
                state[0] = state.last()
                i = 1
            }
        }
        state[0] = Int.MIN_VALUE
    }

    private fun nextWord(): Int {
        if (index == state.size) {
            for (i in state.indices) {
                val bits = (state[i] and Int.MIN_VALUE) or (state[(i + 1) % state.size] and Int.MAX_VALUE)
                val parity = if (bits and 1 == 0) 0 else 0x9908b0df.toInt()
                state[i] = state[(i + 397) % state.size] xor (bits ushr 1) xor parity
            }
            index = 0
        }
        var word = state[index++]
        word = word xor (word ushr 11)
        word = word xor ((word shl 7) and 0x9d2c5680.toInt())
        word = word xor ((word shl 15) and 0xefc60000.toInt())
        return word xor (word ushr 18)
    }

    fun nextDouble(): Double {
        val a = nextWord() ushr 5
        val b = nextWord() ushr 6
        return (a * 67108864.0 + b) / 9007199254740992.0
    }
}

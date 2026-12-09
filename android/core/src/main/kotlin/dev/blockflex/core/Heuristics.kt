package dev.blockflex.core

private val NOT_COL_0 = 0xfefefefefefefefeUL.toLong()
private const val NOT_COL_7 = 0x7f7f7f7f7f7f7f7fL
private const val NOT_COL_67 = 0x3f3f3f3f3f3f3f3fL
private const val NOT_COL_4567 = 0x0f0f0f0f0f0f0f0fL
private const val COL_0 = 0x0101010101010101L
private val COL_7 = 0x8080808080808080UL.toLong()
private const val ROW_0 = 0xffL
private val ROW_7 = 0xff00000000000000UL.toLong()
private const val NOT_ROW_7 = 0x00ffffffffffffffL

data class BoardMetrics(
    val emptyCount: Int,
    val fit3x3: Int,
    val fit2x2: Int,
    val fit1x5: Int,
    val fit5x1: Int,
    val transitions: Int,
    val isolatedHoles: Int,
    val largestEmptyRegion: Int,
    val emptyComponents: Int,
    val tinyPocketCells: Int
)

data class HeuristicWeights(
    val emptyCell: Double = 2.5,
    val fit3x3: Double = 1.5,
    val no3x3Penalty: Double = -45.0,
    val fit2x2: Double = 1.0,
    val fitLine5: Double = 0.7,
    val noLine5AxisPenalty: Double = -20.0,
    val largestRegion: Double = 1.2,
    val extraComponentPenalty: Double = -4.0,
    val isolatedHolePenalty: Double = -12.0,
    val tinyPocketCellPenalty: Double = -4.0,
    val transitionPenalty: Double = -1.2,
    val linesCleared: Double = 3.5
)

fun analyzeMask(mask: Long): BoardMetrics = analyzeMask(mask, includeRegions = true)

private fun analyzeMask(mask: Long, includeRegions: Boolean): BoardMetrics {
    val empty = mask.inv()
    val h2 = empty and (empty ushr 1) and NOT_COL_7
    val h3 = h2 and (empty ushr 2) and NOT_COL_67
    val h4 = h2 and (h2 ushr 2) and NOT_COL_67
    val h5 = h4 and (empty ushr 4) and NOT_COL_4567
    val v2 = empty and (empty ushr 8)
    val v4 = v2 and (v2 ushr 16)
    val v5 = v4 and (empty ushr 32)
    val transitions = ((mask xor (mask ushr 1)) and NOT_COL_7).countOneBits() +
        ((mask xor (mask ushr 8)) and NOT_ROW_7).countOneBits()
    val up = (mask shl 8) or ROW_0
    val down = (mask ushr 8) or ROW_7
    val left = ((mask shl 1) and NOT_COL_0) or COL_0
    val right = ((mask ushr 1) and NOT_COL_7) or COL_7
    var largest = 0
    var components = 0
    var pocketCells = 0
    var unvisited = if (includeRegions) empty else 0L
    while (unvisited != 0L) {
        components++
        var region = unvisited and -unvisited
        do {
            val previous = region
            region = (region or ((region shl 1) and NOT_COL_0) or
                ((region ushr 1) and NOT_COL_7) or (region shl 8) or (region ushr 8)) and empty
        } while (region != previous)
        val size = region.countOneBits()
        largest = maxOf(largest, size)
        if (size <= 2) pocketCells += size
        unvisited = unvisited and region.inv()
    }
    return BoardMetrics(
        empty.countOneBits(), (h3 and (h3 ushr 8) and (h3 ushr 16)).countOneBits(),
        (h2 and (h2 ushr 8)).countOneBits(), h5.countOneBits(), v5.countOneBits(),
        transitions, (empty and up and down and left and right).countOneBits(),
        largest, components, pocketCells
    )
}

class HeuristicEvaluator(private val weights: HeuristicWeights = HeuristicWeights()) {
    fun evaluate(board: Board, linesCleared: Int = 0): Double = evaluateMask(board.mask, linesCleared)

    fun evaluateMask(mask: Long, linesCleared: Int = 0): Double {
        val m = analyzeMask(mask)
        val w = weights
        val score = m.emptyCount * w.emptyCell + m.fit3x3 * w.fit3x3 + m.fit2x2 * w.fit2x2 +
            (m.fit1x5 + m.fit5x1) * w.fitLine5 + m.largestEmptyRegion * w.largestRegion +
            maxOf(0, m.emptyComponents - 1) * w.extraComponentPenalty +
            m.isolatedHoles * w.isolatedHolePenalty + m.tinyPocketCells * w.tinyPocketCellPenalty +
            m.transitions * w.transitionPenalty + linesCleared * w.linesCleared
        return applyFitPenalties(score, m)
    }

    fun evaluateMaskFast(mask: Long, linesCleared: Int = 0): Double {
        val m = analyzeMask(mask, includeRegions = false)
        val w = weights
        val score = m.emptyCount * (w.emptyCell + w.largestRegion * 0.5) +
            m.fit3x3 * w.fit3x3 + m.fit2x2 * w.fit2x2 + (m.fit1x5 + m.fit5x1) * w.fitLine5 +
            m.isolatedHoles * w.isolatedHolePenalty + m.transitions * w.transitionPenalty +
            linesCleared * w.linesCleared
        return applyFitPenalties(score, m)
    }

    private fun applyFitPenalties(score: Double, metrics: BoardMetrics): Double {
        var adjusted = score
        if (metrics.fit3x3 == 0) adjusted += weights.no3x3Penalty
        if (metrics.fit1x5 == 0) adjusted += weights.noLine5AxisPenalty
        if (metrics.fit5x1 == 0) adjusted += weights.noLine5AxisPenalty
        return adjusted
    }
}

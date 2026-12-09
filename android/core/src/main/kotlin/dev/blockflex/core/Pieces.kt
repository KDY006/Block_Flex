package dev.blockflex.core

import kotlin.random.Random

data class PieceSpec(val piece: Piece, val weight: Double)

private fun spec(name: String, weight: Double, vararg lines: String) =
    PieceSpec(Piece.fromLines(lines.toList(), name), weight)

val standardPieceSpecs = listOf(
    spec("1x1", 1.0, "X"),
    spec("1x2", 2.0, "XX"),
    spec("2x1", 2.0, "X", "X"),
    spec("1x3", 2.5, "XXX"),
    spec("3x1", 2.5, "X", "X", "X"),
    spec("1x4", 2.0, "XXXX"),
    spec("4x1", 2.0, "X", "X", "X", "X"),
    spec("1x5", 1.5, "XXXXX"),
    spec("5x1", 1.5, "X", "X", "X", "X", "X"),
    spec("2x2", 3.0, "XX", "XX"),
    spec("3x3", 1.5, "XXX", "XXX", "XXX"),
    spec("2x3", 1.5, "XXX", "XXX"),
    spec("3x2", 1.5, "XX", "XX", "XX"),
    spec("L3_TL", 2.0, "XX", "X."),
    spec("L3_TR", 2.0, "XX", ".X"),
    spec("L3_BL", 2.0, "X.", "XX"),
    spec("L3_BR", 2.0, ".X", "XX"),
    spec("L5_TL", 1.2, "XXX", "X..", "X.."),
    spec("L5_TR", 1.2, "XXX", "..X", "..X"),
    spec("L5_BL", 1.2, "X..", "X..", "XXX"),
    spec("L5_BR", 1.2, "..X", "..X", "XXX"),
    spec("L4_1", 1.5, "X.", "X.", "XX"),
    spec("L4_2", 1.5, ".X", ".X", "XX"),
    spec("L4_3", 1.5, "XX", "X.", "X."),
    spec("L4_4", 1.5, "XX", ".X", ".X"),
    spec("L4_5", 1.5, "XXX", "X.."),
    spec("L4_6", 1.5, "XXX", "..X"),
    spec("L4_7", 1.5, "X..", "XXX"),
    spec("L4_8", 1.5, "..X", "XXX"),
    spec("T_D", 1.8, "XXX", ".X."),
    spec("T_U", 1.8, ".X.", "XXX"),
    spec("T_R", 1.8, "X.", "XX", "X."),
    spec("T_L", 1.8, ".X", "XX", ".X"),
    spec("S_H", 1.3, ".XX", "XX."),
    spec("Z_H", 1.3, "XX.", ".XX"),
    spec("S_V", 1.3, "X.", "XX", ".X"),
    spec("Z_V", 1.3, ".X", "XX", "X."),
    spec("D2_A", 0.6, "X.", ".X"),
    spec("D2_B", 0.6, ".X", "X."),
    spec("D3_A", 0.5, "X..", ".X.", "..X"),
    spec("D3_B", 0.5, "..X", ".X.", "X.."),
)

class PieceCatalog(specs: List<PieceSpec> = standardPieceSpecs) {
    val pieces = specs.map(PieceSpec::piece)
    private var total = 0.0
    private val cumulative = DoubleArray(specs.size) { index ->
        require(specs[index].weight.isFinite() && specs[index].weight >= 0)
        total += specs[index].weight
        total
    }

    init { require(total.isFinite() && total > 0) }

    fun sampleHand(count: Int = 3, nextDouble: () -> Double = Random::nextDouble): List<Piece> =
        List(count) {
            val point = total * nextDouble()
            val index = cumulative.indexOfFirst { it > point }
            pieces[if (index < 0) pieces.lastIndex else index]
        }
}

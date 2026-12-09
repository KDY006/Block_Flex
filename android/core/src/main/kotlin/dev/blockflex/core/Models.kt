package dev.blockflex.core

const val BOARD_SIZE = 8
private const val COLUMN_ZERO = 0x0101010101010101L
private val rows = LongArray(8) { 0xffL shl (8 * it) }
private val cols = LongArray(8) { COLUMN_ZERO shl it }

fun cellBit(row: Int, col: Int): Long = 1L shl (row * BOARD_SIZE + col)

internal fun fullRows(mask: Long): Long {
    var bits = mask and (mask ushr 4)
    bits = bits and (bits ushr 2)
    return bits and (bits ushr 1) and COLUMN_ZERO
}

internal fun fullColumns(mask: Long): Long {
    var bits = mask and (mask ushr 32)
    bits = bits and (bits ushr 16)
    return bits and (bits ushr 8) and 0xff
}

internal fun clearLines(mask: Long, rows: Long, cols: Long): Long =
    mask and ((rows * 0xff) or (cols * COLUMN_ZERO)).inv()

data class Cell(val row: Int, val col: Int)
data class Placement(val row: Int, val col: Int, val mask: Long)

class Piece(cells: Collection<Cell>, val name: String = "") {
    val cells: List<Cell>
    val height: Int
    val width: Int
    val localMask: Long
    val placements: List<Placement>
    val cellCount get() = cells.size

    init {
        require(cells.isNotEmpty())
        val top = cells.minOf { it.row }
        val left = cells.minOf { it.col }
        this.cells = cells.map { Cell(it.row - top, it.col - left) }.distinct()
            .sortedWith(compareBy(Cell::row, Cell::col))
        height = this.cells.maxOf { it.row } + 1
        width = this.cells.maxOf { it.col } + 1
        require(height in 1..BOARD_SIZE && width in 1..BOARD_SIZE)
        localMask = this.cells.fold(0L) { mask, cell -> mask or cellBit(cell.row, cell.col) }
        placements = buildList {
            for (row in 0..BOARD_SIZE - height) {
                for (col in 0..BOARD_SIZE - width) add(Placement(row, col, maskAt(row, col)))
            }
        }
    }

    fun fitsAt(row: Int, col: Int): Boolean =
        row in 0..BOARD_SIZE - height && col in 0..BOARD_SIZE - width

    fun maskAt(row: Int, col: Int): Long {
        require(fitsAt(row, col))
        return localMask shl (row * BOARD_SIZE + col)
    }

    fun toLines(): List<String> = renderMask(localMask, height, width)

    override fun equals(other: Any?): Boolean = other is Piece && localMask == other.localMask
    override fun hashCode(): Int = localMask.hashCode()

    companion object {
        fun fromLines(lines: List<String>, name: String = "") = Piece(readCells(lines), name)
    }
}

data class Board(val mask: Long = 0L) {
    val filledCount: Int get() = mask.countOneBits()
    val emptyCount: Int get() = 64 - filledCount

    fun isOccupied(row: Int, col: Int): Boolean {
        require(row in 0 until BOARD_SIZE && col in 0 until BOARD_SIZE)
        return mask and cellBit(row, col) != 0L
    }

    fun canPlace(piece: Piece, row: Int, col: Int): Boolean =
        piece.fitsAt(row, col) && mask and piece.maskAt(row, col) == 0L

    fun canPlaceAny(piece: Piece): Boolean = piece.placements.any { mask and it.mask == 0L }

    fun place(piece: Piece, row: Int, col: Int): PlacementResult {
        val pieceMask = piece.maskAt(row, col)
        require(mask and pieceMask == 0L)
        val combined = mask or pieceMask
        return PlacementResult(
            this, Board(combined), Board(clearLines(combined, fullRows(combined), fullColumns(combined))),
            pieceMask,
            rows.indices.filter { combined and rows[it] == rows[it] },
            cols.indices.filter { combined and cols[it] == cols[it] }
        )
    }

    fun toLines(): List<String> = renderMask(mask, BOARD_SIZE, BOARD_SIZE)

    companion object {
        fun fromLines(lines: List<String>): Board {
            val rows = lines.map(String::trim)
            require(rows.size == BOARD_SIZE && rows.all { it.length == BOARD_SIZE })
            return Board(readCells(rows).fold(0L) { mask, cell -> mask or cellBit(cell.row, cell.col) })
        }
    }
}

private fun readCells(lines: List<String>): List<Cell> = buildList {
    lines.forEachIndexed { row, line ->
        line.trimEnd().forEachIndexed { col, symbol ->
            when (symbol) {
                'X', 'x' -> add(Cell(row, col))
                '.' -> Unit
                else -> throw IllegalArgumentException("Invalid cell at ${row + 1}, ${col + 1}")
            }
        }
    }
}

private fun renderMask(mask: Long, height: Int, width: Int): List<String> = List(height) { row ->
    buildString { for (col in 0 until width) append(if (mask and cellBit(row, col) != 0L) 'X' else '.') }
}

data class PlacementResult(
    val boardBefore: Board,
    val boardAfterPlace: Board,
    val boardAfterClear: Board,
    val pieceMask: Long,
    val clearedRows: List<Int>,
    val clearedCols: List<Int>
) {
    val linesCleared: Int get() = clearedRows.size + clearedCols.size
}

data class GameState(
    val board: Board,
    val pieces: List<Piece>,
    val score: Int = 0,
    val combo: Int = 0,
    val linesClearedTotal: Int = 0
) {
    val isTurnComplete: Boolean get() = pieces.isEmpty()

    fun applyMove(pieceIndex: Int, row: Int, col: Int): Pair<GameState, PlacementResult> {
        val piece = pieces[pieceIndex]
        val result = board.place(piece, row, col)
        val lines = result.linesCleared
        val newCombo = if (lines > 0) combo + 1 else 0
        val bonus = 10 * lines * (lines + 1) / 2 * maxOf(1, newCombo)
        return GameState(
            result.boardAfterClear, pieces.filterIndexed { index, _ -> index != pieceIndex },
            score + piece.cellCount + bonus, newCombo, linesClearedTotal + lines
        ) to result
    }
}

data class MoveStep(
    val stepNumber: Int,
    val pieceIndex: Int,
    val piece: Piece,
    val row: Int,
    val col: Int,
    val placement: PlacementResult
)

data class TurnPlan(
    val initialBoard: Board,
    val pieces: List<Piece>,
    val steps: List<MoveStep>,
    val finalBoard: Board,
    val totalLinesCleared: Int,
    val score: Double,
    val solverName: String,
    val elapsedMs: Double,
    val simulations: Int = 0
) {
    val isComplete: Boolean get() = steps.size == pieces.size
}

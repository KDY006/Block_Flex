package dev.blockflex.core

import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.sqrt
import kotlin.random.Random

interface Solver {
    val name: String
    fun solve(state: GameState, checkActive: () -> Unit = {}): TurnPlan
}

private data class Position(val board: Long, val used: Int)
private data class Action(val pieceIndex: Int, val row: Int, val col: Int)
private data class Path(val lines: Int, val actions: List<Action>)
private data class Candidate(val board: Long, val path: Path, val score: Double)
private data class SearchResult(val completed: List<Candidate>, val partial: Candidate?)

private class TurnSearch(private val evaluator: HeuristicEvaluator, private val checkActive: () -> Unit) {
    private inline fun expand(
        position: Position,
        pieces: List<Piece>,
        last: Boolean,
        skipIdentical: Boolean,
        visit: (Position, Int, Int, Placement) -> Unit
    ) {
        val shapes = if (skipIdentical) HashSet<Piece>(pieces.size) else null
        for ((index, piece) in pieces.withIndex()) {
            val bit = 1 shl index
            if (position.used and bit != 0 || shapes?.add(piece) == false) continue
            val used = if (last) 0 else position.used or bit
            for (placement in piece.placements) {
                if (position.board and placement.mask != 0L) continue
                val combined = position.board or placement.mask
                val rows = fullRows(combined)
                val cols = fullColumns(combined)
                visit(
                    Position(clearLines(combined, rows, cols), used),
                    rows.countOneBits() + cols.countOneBits(), index, placement
                )
            }
        }
    }

    fun candidates(state: GameState, beamWidth: Int?): SearchResult {
        require(state.pieces.size in 1..3)
        var layer = linkedMapOf(Position(state.board.mask, 0) to Path(0, emptyList()))
        for (depth in state.pieces.indices) {
            val next = LinkedHashMap<Position, Path>()
            val last = depth == state.pieces.lastIndex
            for ((position, path) in layer) {
                checkActive()
                expand(position, state.pieces, last, skipIdentical = true) { target, lines, index, placement ->
                    val total = path.lines + lines
                    val prior = next[target]
                    if (prior == null || total > prior.lines) {
                        next[target] = Path(total, path.actions + Action(index, placement.row, placement.col))
                    }
                }
            }
            if (next.isEmpty()) {
                return SearchResult(emptyList(), score(layer).maxBy { it.score })
            }
            layer = if (last) next else trim(next, beamWidth, Path::lines)
        }
        return SearchResult(score(layer).sortedByDescending(Candidate::score), null)
    }

    private fun score(layer: Map<Position, Path>): List<Candidate> =
        layer.map { (pos, path) -> Candidate(pos.board, path, evaluator.evaluateMask(pos.board, path.lines)) }

    fun rolloutTurn(board: Long, pieces: List<Piece>): Long? {
        var layer = linkedMapOf(Position(board, 0) to 0)
        for (depth in pieces.indices) {
            checkActive()
            val next = LinkedHashMap<Position, Int>()
            val last = depth == pieces.lastIndex
            for ((pos, previousLines) in layer) {
                expand(pos, pieces, last, skipIdentical = false) { target, lines, _, _ ->
                    val total = previousLines + lines
                    if (total > (next[target] ?: -1)) next[target] = total
                }
            }
            if (next.isEmpty()) return null
            if (last) return next.maxBy { (pos, lines) -> evaluator.evaluateMaskFast(pos.board, lines) }.key.board
            layer = trim(next, 2) { it }
        }
        return null
    }

    private fun <V> trim(
        layer: LinkedHashMap<Position, V>,
        width: Int?,
        lineCount: (V) -> Int
    ): LinkedHashMap<Position, V> {
        if (width == null || layer.size <= width) return layer
        // Stable ordering preserves Python's first-seen tie breaks.
        return layer.entries.map { entry ->
            entry to evaluator.evaluateMaskFast(entry.key.board, lineCount(entry.value))
        }.sortedByDescending { it.second }.take(width).associateTo(LinkedHashMap()) {
            it.first.key to it.first.value
        }
    }
}

private fun reconstruct(
    state: GameState,
    candidate: Candidate,
    solverName: String,
    startNs: Long,
    simulations: Int = 0
): TurnPlan {
    var board = state.board
    val steps = candidate.path.actions.mapIndexed { index, action ->
        val piece = state.pieces[action.pieceIndex]
        val placement = board.place(piece, action.row, action.col)
        board = placement.boardAfterClear
        MoveStep(index + 1, action.pieceIndex, piece, action.row, action.col, placement)
    }
    return TurnPlan(
        state.board, state.pieces, steps, board, candidate.path.lines, candidate.score,
        solverName, (System.nanoTime() - startNs) / 1e6, simulations
    )
}

class HeuristicSolver(
    private val evaluator: HeuristicEvaluator = HeuristicEvaluator(),
    private val beamWidth: Int? = 250
) : Solver {
    init { require(beamWidth == null || beamWidth > 0) }

    override val name = "HeuristicSolver"

    override fun solve(state: GameState, checkActive: () -> Unit): TurnPlan {
        val start = System.nanoTime()
        val result = TurnSearch(evaluator, checkActive).candidates(state, beamWidth)
        val best = result.completed.firstOrNull() ?: checkNotNull(result.partial)
        return reconstruct(state, best, name, start)
    }
}

class MCTSSolver(
    private val evaluator: HeuristicEvaluator = HeuristicEvaluator(),
    private val catalog: PieceCatalog = PieceCatalog(),
    private val numSimulations: Int = 120,
    private val timeLimitSeconds: Double? = 1.5,
    private val rolloutDepth: Int = 6,
    private val topK: Int = 12,
    private val exploration: Double = 0.7,
    private val beamWidth: Int? = 250,
    private val seed: Long? = null
) : Solver {
    init {
        require(numSimulations >= 0 && rolloutDepth > 0 && topK > 0)
        require(beamWidth == null || beamWidth > 0)
    }

    override val name = "MCTSSolver"

    override fun solve(state: GameState, checkActive: () -> Unit): TurnPlan {
        val start = System.nanoTime()
        val search = TurnSearch(evaluator, checkActive)
        val result = search.candidates(state, beamWidth)
        val candidates = result.completed.take(topK)
        if (candidates.size <= 1) {
            return reconstruct(state, candidates.firstOrNull() ?: checkNotNull(result.partial), name, start)
        }

        val visits = IntArray(candidates.size)
        val rewards = DoubleArray(candidates.size)
        val random = PythonRandom(seed ?: Random.nextLong())
        val futures = ArrayList<List<List<Piece>>>()
        var simulations = 0
        for (index in 0 until numSimulations) {
            checkActive()
            if (index >= candidates.size && timeLimitSeconds != null &&
                (System.nanoTime() - start) / 1e9 >= timeLimitSeconds
            ) break
            val arm = if (index < candidates.size) index else {
                val logTotal = ln(index.toDouble())
                candidates.indices.maxBy {
                    rewards[it] / visits[it] + exploration * sqrt(logTotal / visits[it])
                }
            }
            val visit = visits[arm]
            if (visit == futures.size) {
                futures.add(List(rolloutDepth) { catalog.sampleHand(3, random::nextDouble) })
            }
            rewards[arm] += survival(search, candidates[arm].board, futures[visit])
            visits[arm]++
            simulations++
        }
        val min = candidates.last().score
        val span = maxOf(1e-6, candidates.first().score - min)
        val best = candidates.indices.maxBy {
            val mean = if (visits[it] > 0) rewards[it] / visits[it] else -1.0
            mean + 0.02 * ((candidates[it].score - min) / span)
        }
        return reconstruct(state, candidates[best], name, start, simulations)
    }

    private fun survival(search: TurnSearch, start: Long, hands: List<List<Piece>>): Double {
        var board = start
        for ((turn, hand) in hands.withIndex()) {
            board = search.rolloutTurn(board, hand) ?: return turn.toDouble() / rolloutDepth
        }
        val health = evaluator.evaluateMaskFast(board)
        return 1.0 + 0.1 / (1.0 + exp(-health / 40.0))
    }
}

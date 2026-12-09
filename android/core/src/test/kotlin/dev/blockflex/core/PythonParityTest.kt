package dev.blockflex.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test
import java.io.File

class PythonParityTest {
    private val evaluator = HeuristicEvaluator()

    @Test
    fun metricsAndScoresMatchPythonIncludingBit63() {
        for (line in golden("metrics.tsv")) {
            val fields = line.split('\t')
            val mask = fields[0].toULong(16).toLong()
            val m = analyzeMask(mask)
            val metrics = listOf(m.emptyCount, m.fit3x3, m.fit2x2, m.fit1x5, m.fit5x1, m.transitions,
                m.isolatedHoles, m.largestEmptyRegion, m.emptyComponents, m.tinyPocketCells)
            assertEquals(fields[0], fields.subList(1, 11).map(String::toInt), metrics)
            assertEquals(fields[11].toDouble(), evaluator.evaluateMask(mask, 2), 0.0)
            assertEquals(fields[12].toDouble(), evaluator.evaluateMaskFast(mask, 2), 0.0)
        }
    }

    @Test
    fun samplePlansMatchBothPythonSolvers() {
        val examples = File(System.getProperty("blockflex.examples"))
        val tested = HashSet<Pair<String, String>>()
        for (line in golden("solutions.tsv")) {
            val fields = line.split('\t')
            val (file, solverName) = fields
            val state = readExample(examples.resolve(file))
            val solver: Solver = when (solverName) {
                "HeuristicSolver" -> HeuristicSolver()
                "MCTSSolver" -> MCTSSolver(numSimulations = 24, timeLimitSeconds = null, rolloutDepth = 3, seed = 42)
                else -> error(solverName)
            }
            val plan = solver.solve(state)
            assertEquals("$file $solverName", fields[2], hex(plan.finalBoard.mask))
            assertEquals(fields[3].toDouble(), plan.score, 0.0)
            assertEquals(fields[4].toInt(), plan.totalLinesCleared)
            assertEquals(fields[5].toBoolean(), plan.isComplete)
            assertEquals(fields[6].toInt(), plan.simulations)
            assertEquals(fields[7], plan.steps.joinToString(";") { "${it.pieceIndex},${it.row},${it.col}" })
            assertEquals(fields[8], plan.steps.joinToString(";") {
                val p = it.placement
                val rows = p.clearedRows.sumOf { row -> 1 shl row }
                val cols = p.clearedCols.sumOf { col -> 1 shl col }
                "${hex(p.boardAfterPlace.mask)},${hex(p.boardAfterClear.mask)},$rows,$cols"
            })
            tested.add(file to solverName)
        }
        val expected = examples.listFiles()!!.filter { it.extension == "txt" }.flatMap { file ->
            listOf(file.name to "HeuristicSolver", file.name to "MCTSSolver")
        }.toSet()
        assertEquals(expected, tested)
    }

    @Test
    fun lastCellClearsCrossingRowAndColumnSimultaneously() {
        val mask = 0x7f80808080808080L
        val single = Piece.fromLines(listOf("X"))
        val result = Board(mask).place(single, 7, 7)
        assertEquals(0xff80808080808080UL.toLong(), result.boardAfterPlace.mask)
        assertEquals(listOf(7), result.clearedRows)
        assertEquals(listOf(7), result.clearedCols)
        assertEquals(Board(), result.boardAfterClear)
    }

    @Test
    fun blockedHandReportsNoCompletePlan() {
        val piece = Piece.fromLines(listOf("XX"))
        val plan = HeuristicSolver().solve(GameState(Board(0xaaaaaaaaaaaaaaaaUL.toLong()), listOf(piece)))
        assertFalse(plan.isComplete)
        assertEquals(emptyList<MoveStep>(), plan.steps)
    }

    @Test
    fun pythonSeedMatches53BitRandomValues() {
        val random = PythonRandom(42)
        val expected = listOf(0.6394267984578837, 0.025010755222666936, 0.27502931836911926)
        assertEquals(expected, List(expected.size) { random.nextDouble() })
    }

    private fun golden(file: String) = checkNotNull(javaClass.getResource("/$file")).readText().lineSequence()
        .filter(String::isNotBlank).toList()

    private fun hex(mask: Long) = mask.toULong().toString(16).padStart(16, '0')

    private fun readExample(file: File): GameState {
        val blocks = ArrayList<List<String>>()
        var block = ArrayList<String>()
        for (line in file.readLines()) {
            val text = line.trim()
            if (text.startsWith("//") || text.startsWith("#")) continue
            if (text.isEmpty()) {
                if (block.isNotEmpty()) blocks.add(block)
                block = ArrayList()
            } else block.add(text)
        }
        if (block.isNotEmpty()) blocks.add(block)
        return GameState(Board.fromLines(blocks.first()), blocks.drop(1).map { Piece.fromLines(it) })
    }
}

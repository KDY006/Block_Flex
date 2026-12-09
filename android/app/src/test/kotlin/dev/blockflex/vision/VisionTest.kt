package dev.blockflex.vision

import ar.com.hjg.pngj.ImageLineInt
import ar.com.hjg.pngj.PngReader
import dev.blockflex.core.Board
import dev.blockflex.core.Piece
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs
import kotlin.math.roundToInt

class VisionTest {
    @Test
    fun detectsThreePiecesOnCompactDisplay() {
        verify(Screen(480, 960, Rect(32, 211, 416, 416)), listOf(square, line, diagonal))
    }

    @Test
    fun detectsMissingMiddleSlotOnTallDisplayWithCutout() {
        verify(Screen(1080, 2400, Rect(53, 586, 976, 976), cutout = true), listOf(square, null, diagonal))
    }

    @Test
    fun detectsOnlyCenterPieceOnTablet() {
        verify(Screen(800, 1280, Rect(96, 291, 608, 608)), listOf(null, line, null))
    }

    @Test
    fun detectsBoardAndRemainingPiecesInAndroidScreenshots() {
        val fixtures = mapOf(
            "fixture-three-480x960.png" to listOf(square, line, diagonal),
            "fixture-two-960x480.png" to listOf(square, null, diagonal),
            "fixture-one-cutout-720x1440.png" to listOf(null, line, null)
        )
        for ((file, pieces) in fixtures) {
            val frame = readScreenshot(file)
            val layout = AutoDetectLayout.detect(frame)
            assertTrue(file, layout.confidence > 0)
            val detection = KotlinBoardVisionDetector().detect(frame, layout.profile(frame))
            assertEquals(file, board, detection.board)
            assertEquals(file, pieces, detection.slots.map { it.piece })
        }
    }

    private fun readScreenshot(file: String): PixelFrame {
        val source = checkNotNull(javaClass.getResourceAsStream("/screenshots/$file"))
        val png = PngReader(source)
        try {
            val info = png.imgInfo
            require(info.bitDepth == 8 && !info.indexed && !info.greyscale)
            val pixels = IntArray(info.cols * info.rows)
            for (y in 0 until info.rows) {
                val colors = (png.readRow() as ImageLineInt).scanline
                for (x in 0 until info.cols) {
                    val offset = x * info.channels
                    pixels[y * info.cols + x] = (255 shl 24) or
                        (colors[offset] shl 16) or (colors[offset + 1] shl 8) or colors[offset + 2]
                }
            }
            return PixelFrame(info.cols, info.rows, pixels)
        } finally {
            png.close()
        }
    }

    @Test
    fun usesLaptopCalibrationSchema() {
        val json = """
            {
              "window_title_pattern":"AirPlayer",
              "board_norm":{"x":0.1,"y":0.2,"width":0.8,"height":0.4},
              "tray_norm":{"x":0.1,"y":0.62,"width":0.8,"height":0.2},
              "tray_cell_ratio":0.42,
              "board_threshold_lab":20,
              "tray_threshold_lab":26,
              "board_bg_lab":[20,128,125],
              "tray_bg_lab":null
            }
        """.trimIndent()
        val profile = CalibrationProfile.fromJson(json)
        assertEquals("AirPlayer", profile.windowTitlePattern)
        assertEquals(Lab(20.0, 128.0, 125.0), profile.boardBgLab)
        assertEquals(null, profile.trayBgLab)
        assertEquals(Rect(40, 160, 320, 320), profile.boardNorm.resolve(400, 800))
        assertEquals(profile, CalibrationProfile.fromJson(profile.toJson()))
    }

    private fun verify(screen: Screen, pieces: List<Piece?>) {
        val frame = screen.render(pieces)
        val layout = AutoDetectLayout.detect(frame)
        val tolerance = screen.board.width / 32
        assertTrue("board bounds: ${layout.board} vs ${screen.board}",
            abs(layout.board.x - screen.board.x) <= tolerance &&
                abs(layout.board.y - screen.board.y) <= tolerance &&
                abs(layout.board.width - screen.board.width) <= tolerance)
        val detection = KotlinBoardVisionDetector().detect(frame, layout.profile(frame))
        assertEquals(board, detection.board)
        assertEquals(pieces, detection.slots.map { it.piece })
        assertEquals(pieces.map { it != null }, detection.slots.map { it.occupied })
        assertEquals(pieces.filterNotNull(), detection.gameState().pieces)
    }

    private data class Screen(val width: Int, val height: Int, val board: Rect, val cutout: Boolean = false) {
        fun render(pieces: List<Piece?>): PixelFrame {
            val pixels = IntArray(width * height) { 0xff253d72.toInt() }
            fun rectangle(x: Int, y: Int, w: Int, h: Int, color: Int) {
                for (row in y until y + h) pixels.fill(color, row * width + x, row * width + x + w)
            }
            rectangle(0, 0, width, (height * 0.04).roundToInt(), 0xff182646.toInt())
            if (cutout) rectangle(width / 2 - 72, 0, 144, 81, 0xff000000.toInt())
            rectangle(board.x, board.y, board.width, board.height, 0xff121e36.toInt())
            val cell = board.width / 8
            val gap = maxOf(2, cell / 16)
            for (row in 0..7) for (col in 0..7) {
                val color = if (VisionTest.board.isOccupied(row, col)) {
                    palette[(row + col) % palette.size]
                } else 0xff1f3356.toInt()
                rectangle(board.x + col * cell + gap, board.y + row * cell + gap,
                    cell - 2 * gap, cell - 2 * gap, color)
            }
            val unit = cell / 2
            val centerY = board.bottom + (board.height * 0.23).roundToInt()
            for ((index, piece) in pieces.withIndex()) {
                if (piece == null) continue
                val centerX = board.x + ((index + 0.5) * board.width / 3).roundToInt()
                val left = centerX - piece.width * unit / 2
                val top = centerY - piece.height * unit / 2
                for (point in piece.cells) {
                    rectangle(left + point.col * unit, top + point.row * unit, unit - 2, unit - 2, palette[index])
                }
            }
            return PixelFrame(width, height, pixels)
        }
    }

    companion object {
        private val board = Board.fromLines(listOf(
            "....X...", ".X......", "..XX....", "........", "...XXX..", "......X.", "X.......", ".......X"
        ))
        private val square = Piece.fromLines(listOf("XX", "XX"))
        private val line = Piece.fromLines(List(5) { "X" })
        private val diagonal = Piece.fromLines(listOf("X.", ".X"))
        private val palette = intArrayOf(0xffed4d68.toInt(), 0xff57c686.toInt(), 0xfff3b746.toInt(), 0xff61b4f3.toInt())
    }
}

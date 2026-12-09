package dev.blockflex.vision

import kotlin.math.abs
import kotlin.math.roundToInt

class PixelFrame(val width: Int, val height: Int, val pixels: IntArray) {
    init { require(width > 0 && height > 0 && pixels.size == width * height) }
    operator fun get(x: Int, y: Int): Int = pixels[y * width + x]
}

data class DetectedLayout(val board: Rect, val tray: Rect, val confidence: Double) {
    fun profile(frame: PixelFrame) =
        CalibrationProfile(board.normalize(frame.width, frame.height), tray.normalize(frame.width, frame.height))
}

object AutoDetectLayout {
    private data class Square(val x: Int, val y: Int, val size: Int, val score: Double)

    fun detect(frame: PixelFrame): DetectedLayout {
        require(frame.width >= 120 && frame.height >= 120)
        val coarse = GridEdges(frame, 360)
        val fine = GridEdges(frame, 900)
        val minSize = maxOf(32, coarse.width / 4)
        val maxSize = minOf(coarse.width, (coarse.height * 0.76).toInt())
        val candidates = ArrayList<Square>()
        for (size in minSize..maxSize step 2) {
            val maxY = minOf(coarse.height - size - size / 10, (coarse.height * 0.68).toInt())
            for (y in 0..maxY step 3) {
                for (x in 0..coarse.width - size step 3) {
                    candidates.add(Square(x, y, size, coarse.score(x, y, size)))
                }
            }
        }

        val ratio = fine.scale / coarse.scale
        val visited = HashSet<Triple<Int, Int, Int>>()
        var best: Square? = null
        for (candidate in candidates.sortedByDescending { it.score }) {
            if (!visited.add(Triple(candidate.x / 5, candidate.y / 5, candidate.size / 5))) continue
            val x = (candidate.x * ratio).roundToInt()
            val y = (candidate.y * ratio).roundToInt()
            val size = (candidate.size * ratio).roundToInt()
            val radius = maxOf(4, (ratio * 3).roundToInt())
            for (dy in -radius..radius step 2) for (dx in -radius..radius step 2) {
                for (ds in -radius..radius step 2) {
                    val score = fine.score(x + dx, y + dy, size + ds)
                    if (score > (best?.score ?: 8.0)) best = Square(x + dx, y + dy, size + ds, score)
                }
            }
            if (visited.size >= 18) break
        }

        val square = best
        val board = if (square == null) {
            val size = minOf((frame.width * 0.90).toInt(), (frame.height * 0.53).toInt())
            Rect((frame.width - size) / 2, (frame.height * 0.22).toInt(), size, size)
        } else {
            val size = (square.size / fine.scale).roundToInt()
            Rect((square.x / fine.scale).roundToInt(), (square.y / fine.scale).roundToInt(), size, size)
                .clamp(frame.width, frame.height)
        }
        val top = minOf(frame.height - 20, board.bottom + maxOf(2, (0.02 * board.height).roundToInt()))
        val pad = (board.width * 0.02).roundToInt()
        val tray = Rect(board.x - pad, top, board.width + pad * 2, maxOf(48, (board.height * 0.45).roundToInt()))
            .clamp(frame.width, frame.height)
        return DetectedLayout(board, tray, square?.score ?: 0.0)
    }

    private class GridEdges(frame: PixelFrame, maxSide: Int) {
        val scale = minOf(1.0, maxSide.toDouble() / maxOf(frame.width, frame.height))
        val width = (frame.width * scale).roundToInt()
        val height = (frame.height * scale).roundToInt()
        private val stride = width + 1
        private val horizontal = IntArray(stride * (height + 1))
        private val vertical = IntArray(horizontal.size)

        init {
            val gray = IntArray(width * height)
            for (y in 0 until height) for (x in 0 until width) {
                val x0 = (x / scale).toInt()
                val y0 = (y / scale).toInt()
                val x1 = ((x + 1) / scale).toInt().coerceIn(x0 + 1, frame.width)
                val y1 = ((y + 1) / scale).toInt().coerceIn(y0 + 1, frame.height)
                var sum = 0
                for (sy in y0 until y1) for (sx in x0 until x1) {
                    val color = frame[sx, sy]
                    sum += (77 * (color ushr 16 and 255) + 150 * (color ushr 8 and 255) + 29 * (color and 255)) ushr 8
                }
                gray[y * width + x] = sum / ((x1 - x0) * (y1 - y0))
            }
            for (y in 0 until height) {
                var sumX = 0
                var sumY = 0
                for (x in 0 until width) {
                    val row = y * width
                    val gx = abs(gray[row + minOf(x + 1, width - 1)] - gray[row + maxOf(x - 1, 0)])
                    val gy = abs(gray[minOf(y + 1, height - 1) * width + x] - gray[maxOf(y - 1, 0) * width + x])
                    sumX += minOf(28, gx)
                    sumY += minOf(28, gy)
                    val index = (y + 1) * stride + x + 1
                    horizontal[index] = horizontal[index - stride] + sumX
                    vertical[index] = vertical[index - stride] + sumY
                }
            }
        }

        private fun sum(integral: IntArray, left: Int, top: Int, right: Int, bottom: Int): Int =
            integral[bottom * stride + right] - integral[bottom * stride + left] -
                integral[top * stride + right] + integral[top * stride + left]

        fun score(x: Int, y: Int, size: Int): Double {
            if (size < 28 || x < 0 || y < 0 || x + size > width || y + size > height) return -1e9
            var midX = 0.0
            var midY = 0.0
            for (cell in 0..7) {
                val middle = ((cell + 0.5) * size / 8).roundToInt()
                midX += sum(horizontal, x + middle, y, x + middle + 1, y + size)
                midY += sum(vertical, x, y + middle, x + size, y + middle + 1)
            }
            var score = 0.0
            for (line in 0..8) {
                val expected = (line * size / 8.0).roundToInt()
                var peakX = 0
                var peakY = 0
                val tolerance = if (scale >= 0.35) 2 else 1
                for (offset in expected - tolerance..expected + tolerance) {
                    val col = (x + offset).coerceIn(0, width - 1)
                    val row = (y + offset).coerceIn(0, height - 1)
                    peakX = maxOf(peakX, sum(horizontal, col, y, col + 1, y + size))
                    peakY = maxOf(peakY, sum(vertical, x, row, x + size, row + 1))
                }
                score += minOf(3.0, peakX / (midX / 8 + size * 2)) - 1.0
                score += minOf(3.0, peakY / (midY / 8 + size * 2)) - 1.0
                // Favor grids with continuous boundaries over isolated high-contrast content.
                score += (peakX + peakY) / (28.0 * size) * 0.65
            }
            return score + 2.0 * size / minOf(width, height)
        }
    }
}

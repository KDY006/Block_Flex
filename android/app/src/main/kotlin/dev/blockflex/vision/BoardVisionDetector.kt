package dev.blockflex.vision

import dev.blockflex.core.Board
import dev.blockflex.core.Cell
import dev.blockflex.core.GameState
import dev.blockflex.core.Piece
import dev.blockflex.core.cellBit
import dev.blockflex.core.standardPieceSpecs
import kotlin.math.abs
import kotlin.math.cbrt
import kotlin.math.pow
import kotlin.math.roundToInt

data class TraySlot(val index: Int, val bounds: Rect, val piece: Piece?, val confidence: Double, val occupied: Boolean)

data class Detection(val board: Board, val boardBounds: Rect, val slots: List<TraySlot>) {
    fun gameState(boardOverride: Board = board) = GameState(boardOverride, slots.mapNotNull { it.piece })
}

interface BoardVisionDetector {
    fun detect(frame: PixelFrame, profile: CalibrationProfile): Detection
}

class KotlinBoardVisionDetector : BoardVisionDetector {
    override fun detect(frame: PixelFrame, profile: CalibrationProfile): Detection {
        val board = profile.boardNorm.resolve(frame.width, frame.height)
        val tray = profile.trayNorm.resolve(frame.width, frame.height)
        require(board.width >= 32 && board.height >= 32 && tray.width >= 12 && tray.height >= 4)
        return Detection(classify(frame, board, profile), board, detectTray(frame, tray, board.width, profile))
    }

    private fun classify(frame: PixelFrame, board: Rect, profile: CalibrationProfile): Board {
        val samples = List(64) { index ->
            val patch = cellPatch(board, index / 8, index % 8, 8, 8)
            val step = maxOf(1, minOf(patch.width, patch.height) / 10)
            val colors = ArrayList<ColorSample>()
            for (y in patch.y until patch.bottom step step) {
                for (x in patch.x until patch.right step step) colors.add(sample(frame[x, y]))
            }
            val count = colors.size
            BoardSample(
                Lab(colors.sumOf { it.lab.l } / count, colors.sumOf { it.lab.a } / count, colors.sumOf { it.lab.b } / count),
                colors.sumOf { it.value } / count,
                colors.sumOf { it.saturation } / count,
                colors.map { it.value }.sorted()[(0.85 * (count - 1)).roundToInt()]
            )
        }
        val sorted = samples.sortedBy { it.value }
        val dark = sorted.count { it.value < 120.0 }
        val background = profile.boardBgLab ?: medianLab(sorted.take(if (dark >= 4) maxOf(3, (dark * 0.4).toInt()) else 4).map { it.lab })
        val value = labValue(background)
        val threshold = profile.boardThresholdLab
        var mask = 0L
        for ((index, cell) in samples.withIndex()) {
            if (deltaSquared(cell.lab, background) >= threshold * threshold ||
                (cell.highValue - value >= threshold * 1.35 && cell.saturation >= 50)
            ) mask = mask or cellBit(index / 8, index % 8)
        }
        return Board(mask)
    }

    private fun detectTray(frame: PixelFrame, tray: Rect, boardWidth: Int, profile: CalibrationProfile): List<TraySlot> {
        val baseUnit = maxOf(8.0, boardWidth / 8.0 * profile.trayCellRatio)
        val segments = List(3) { index ->
            val x = tray.x + (tray.width * index / 3.0).roundToInt()
            val end = tray.x + (tray.width * (index + 1) / 3.0).roundToInt()
            segment(frame, Rect(x, tray.y, end - x, tray.height), baseUnit, profile)
        }
        val decoded = listOf(0.76, 0.84, 0.92, 1.0, 1.08, 1.16, 1.25).map { factor ->
            val pieces = segments.map { decode(it, maxOf(6.0, baseUnit * factor)) }
            val score = pieces.sumOf { if (it == null) 0.0 else 2.0 + it.confidence } - 0.15 * abs(factor - 1.0)
            pieces to score
        }.maxBy { it.second }.first
        return segments.mapIndexed { index, segment ->
            val result = decoded[index]
            val piece = result?.let { Piece(it.cells, "Mảnh ${index + 1}") }
            TraySlot(index, segment.slot, piece, result?.confidence ?: if (segment.bounds == null) 1.0 else 0.0, segment.bounds != null)
        }
    }

    private data class Segment(val slot: Rect, val foreground: BooleanArray, val bounds: Rect?)
    private data class Decoded(val cells: List<Cell>, val confidence: Double)

    private fun segment(frame: PixelFrame, slot: Rect, unit: Double, profile: CalibrationProfile): Segment {
        val width = slot.width
        val height = slot.height
        val margin = maxOf(2, minOf(4, minOf(width, height) / 10))
        val background = profile.trayBgLab ?: medianLab(buildList {
            for (y in 0 until height step 2) for (x in 0 until width step 2) {
                if (x < margin || x >= width - margin || y < margin || y >= height - margin) {
                    add(sample(frame[slot.x + x, slot.y + y]).lab)
                }
            }
        })
        val backgroundValue = labValue(background)
        val threshold = profile.trayThresholdLab
        val foreground = BooleanArray(width * height)
        var previousColor = 0
        var previousSample: ColorSample? = null
        for (y in 0 until height) for (x in 0 until width) {
            val color = frame[slot.x + x, slot.y + y]
            val value = previousSample?.takeIf { color == previousColor } ?: sample(color)
            previousColor = color
            previousSample = value
            foreground[y * width + x] = deltaSquared(value.lab, background) >= threshold * threshold ||
                (value.value - backgroundValue >= threshold * 1.1 && value.saturation >= 45)
        }
        val grown = morphology(foreground, width, height, dilate = true)
        val closed = morphology(grown, width, height, dilate = false)
        return cleanComponents(slot, closed, unit)
    }

    private fun morphology(input: BooleanArray, width: Int, height: Int, dilate: Boolean): BooleanArray {
        val output = BooleanArray(input.size)
        for (y in 0 until height) for (x in 0 until width) {
            var value = !dilate
            scan@ for (ny in maxOf(0, y - 1)..minOf(height - 1, y + 1)) {
                for (nx in maxOf(0, x - 1)..minOf(width - 1, x + 1)) {
                    if (input[ny * width + nx] == dilate) {
                        value = dilate
                        break@scan
                    }
                }
            }
            output[y * width + x] = value
        }
        return output
    }

    private fun cleanComponents(slot: Rect, pixels: BooleanArray, unit: Double): Segment {
        val width = slot.width
        val clean = BooleanArray(pixels.size)
        val queue = IntArray(pixels.size)
        val minArea = maxOf(12, (0.12 * unit * unit).roundToInt())
        var left = width
        var top = slot.height
        var right = 0
        var bottom = 0
        var count = 0
        for (start in pixels.indices) {
            if (!pixels[start]) continue
            var head = 0
            var end = 1
            pixels[start] = false
            queue[0] = start
            while (head < end) {
                val index = queue[head++]
                val x = index % width
                val y = index / width
                for (ny in maxOf(0, y - 1)..minOf(slot.height - 1, y + 1)) {
                    for (nx in maxOf(0, x - 1)..minOf(width - 1, x + 1)) {
                        val next = ny * width + nx
                        if (pixels[next]) {
                            pixels[next] = false
                            queue[end++] = next
                        }
                    }
                }
            }
            if (end < minArea) continue
            for (i in 0 until end) {
                val index = queue[i]
                clean[index] = true
                left = minOf(left, index % width)
                top = minOf(top, index / width)
                right = maxOf(right, index % width + 1)
                bottom = maxOf(bottom, index / width + 1)
            }
            count += end
        }
        val bounds = if (count >= maxOf(16, (0.22 * unit * unit).roundToInt())) Rect(left, top, right - left, bottom - top) else null
        return Segment(slot, clean, bounds)
    }

    private fun decode(segment: Segment, unit: Double): Decoded? {
        val bounds = segment.bounds ?: return null
        if (bounds.width < 4 || bounds.height < 4) return null
        var bestCost = Double.POSITIVE_INFINITY
        var best: Decoded? = null
        for (rows in 1..5) for (cols in 1..5) {
            val w = bounds.width.toDouble() / cols
            val h = bounds.height.toDouble() / rows
            if (maxOf(w, h) < 3) continue
            val aspect = abs(w - h) / maxOf(w, h)
            val scale = abs((w + h) * 0.5 - unit) / unit
            if (aspect > 0.42 || scale > 0.65) continue
            val cells = ArrayList<Cell>()
            var ambiguity = 0.0
            for (row in 0 until rows) for (col in 0 until cols) {
                val patch = cellPatch(bounds, row, col, rows, cols)
                var filled = 0
                for (y in patch.y until patch.bottom) for (x in patch.x until patch.right) {
                    if (segment.foreground[y * segment.slot.width + x]) filled++
                }
                val ratio = filled.toDouble() / (patch.width * patch.height)
                if (ratio >= 0.42) cells.add(Cell(row, col))
                ambiguity += minOf(ratio, 1.0 - ratio)
            }
            if (cells.isEmpty() || cells.first().row != 0 || cells.last().row != rows - 1 ||
                cells.none { it.col == 0 } || cells.none { it.col == cols - 1 }) continue
            ambiguity /= rows * cols
            val bonus = if (cells in catalogShapes) 0.18 else 0.0
            val cost = 2 * scale + 1.8 * aspect + 2.8 * ambiguity - bonus
            if (cost < bestCost) {
                bestCost = cost
                best = Decoded(cells, (1.0 - 2 * ambiguity - 0.4 * scale).coerceIn(0.0, 1.0))
            }
        }
        return best
    }

    private fun cellPatch(bounds: Rect, row: Int, col: Int, rows: Int, cols: Int): Rect {
        val w = bounds.width.toDouble() / cols
        val h = bounds.height.toDouble() / rows
        val x = (bounds.x + (col + 0.22) * w).roundToInt().coerceAtMost(bounds.right - 1)
        val y = (bounds.y + (row + 0.22) * h).roundToInt().coerceAtMost(bounds.bottom - 1)
        val right = (bounds.x + (col + 0.78) * w).roundToInt().coerceIn(x + 1, bounds.right)
        val bottom = (bounds.y + (row + 0.78) * h).roundToInt().coerceIn(y + 1, bounds.bottom)
        return Rect(x, y, right - x, bottom - y)
    }
}

private val catalogShapes = standardPieceSpecs.map { it.piece.cells }.toSet()
private data class BoardSample(val lab: Lab, val value: Double, val saturation: Double, val highValue: Double)
private data class ColorSample(val lab: Lab, val value: Double, val saturation: Double)

private val linearRgb = DoubleArray(256) { i ->
    val channel = i / 255.0
    if (channel <= 0.04045) channel / 12.92 else ((channel + 0.055) / 1.055).pow(2.4)
}

private fun sample(argb: Int): ColorSample {
    val red = argb ushr 16 and 255
    val green = argb ushr 8 and 255
    val blue = argb and 255
    val r = linearRgb[red]
    val g = linearRgb[green]
    val b = linearRgb[blue]
    val x = labCurve((0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047)
    val y = labCurve(0.2126729 * r + 0.7151522 * g + 0.0721750 * b)
    val z = labCurve((0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883)
    val value = maxOf(red, green, blue).toDouble()
    val saturation = if (value == 0.0) 0.0 else 255 * (value - minOf(red, green, blue)) / value
    return ColorSample(Lab((116 * y - 16) * 2.55, 500 * (x - y) + 128, 200 * (y - z) + 128), value, saturation)
}

private fun labCurve(value: Double): Double = if (value > 0.008856) cbrt(value) else 7.787 * value + 16.0 / 116.0

private fun labValue(lab: Lab): Double {
    fun inverse(t: Double) = if (t > 6.0 / 29.0) t * t * t else (t - 16.0 / 116.0) / 7.787
    val fy = (lab.l / 2.55 + 16.0) / 116.0
    val x = 0.95047 * inverse(fy + (lab.a - 128) / 500)
    val y = inverse(fy)
    val z = 1.08883 * inverse(fy - (lab.b - 128) / 200)
    val max = maxOf(3.2404542 * x - 1.5371385 * y - 0.4985314 * z,
        -0.9692660 * x + 1.8760108 * y + 0.0415560 * z, 0.0556434 * x - 0.2040259 * y + 1.0572252 * z)
    return 255 * (if (max <= 0.0031308) 12.92 * max else 1.055 * max.pow(1.0 / 2.4) - 0.055).coerceIn(0.0, 1.0)
}

private fun deltaSquared(a: Lab, b: Lab): Double =
    (a.l - b.l) * (a.l - b.l) + (a.a - b.a) * (a.a - b.a) + (a.b - b.b) * (a.b - b.b)

private fun medianLab(samples: List<Lab>): Lab {
    fun median(component: (Lab) -> Double): Double {
        val sorted = samples.map(component).sorted()
        return (sorted[(sorted.size - 1) / 2] + sorted[sorted.size / 2]) * 0.5
    }
    return Lab(median(Lab::l), median(Lab::a), median(Lab::b))
}

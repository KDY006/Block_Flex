package dev.blockflex

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.view.MotionEvent
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import dev.blockflex.vision.CalibrationProfile
import dev.blockflex.vision.PixelFrame
import dev.blockflex.vision.Rect
import kotlin.math.abs
import kotlin.math.roundToInt

internal class CalibrationOverlay(
    context: Context,
    frame: PixelFrame,
    initial: CalibrationProfile,
    confidence: Double?,
    save: (CalibrationProfile) -> Unit,
    cancel: () -> Unit
) : LinearLayout(context) {
    private val editor = CalibrationEditor(context, frame, initial)
    private val choice = Button(context)

    init {
        orientation = VERTICAL
        setBackgroundColor(panelColor)
        addView(TextView(context).apply {
            text = if (confidence == 0.0) "Kéo khung để căn bàn cờ và khay mảnh."
            else "Căn bàn cờ 8×8 và khay. Kéo góc để đổi kích thước."
            setTextColor(Color.WHITE)
            textSize = 15f
            setPadding(context.dp(12), context.dp(8), context.dp(12), context.dp(6))
        })
        addView(editor, LayoutParams(LayoutParams.MATCH_PARENT, 0, 1f))
        addView(LinearLayout(context).apply {
            fun action(label: String, click: () -> Unit) = Button(context).apply {
                text = label
                isAllCaps = false
                setOnClickListener { click() }
            }
            choice.text = "Bàn cờ"
            choice.isAllCaps = false
            choice.setOnClickListener {
                editor.boardSelected = !editor.boardSelected
                choice.text = if (editor.boardSelected) "Bàn cờ" else "Khay"
                editor.invalidate()
            }
            addView(choice, LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f))
            addView(action("Hủy", cancel), LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f))
            addView(action("Lưu") { save(editor.profile()) }, LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f))
        })
    }
}

private class CalibrationEditor(
    context: Context, private val frame: PixelFrame, private val initial: CalibrationProfile
) : View(context) {
    private val screenshot = Bitmap.createBitmap(frame.pixels, frame.width, frame.height, Bitmap.Config.ARGB_8888)
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private var board = initial.boardNorm.resolve(frame.width, frame.height)
    private var tray = initial.trayNorm.resolve(frame.width, frame.height)
    private var scale = 1f
    private var offsetX = 0f
    private var offsetY = 0f
    private var startX = 0f
    private var startY = 0f
    private var dragOrigin: Rect? = null
    private var resizing = false
    var boardSelected = true

    init { contentDescription = "Ảnh hiệu chỉnh bàn cờ và khay mảnh" }

    fun profile() = initial.copy(
        boardNorm = board.normalize(frame.width, frame.height),
        trayNorm = tray.normalize(frame.width, frame.height)
    )

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        val padding = context.dp(8)
        scale = minOf((w - padding * 2).coerceAtLeast(1).toFloat() / frame.width,
            (h - padding * 2).coerceAtLeast(1).toFloat() / frame.height)
        offsetX = (w - frame.width * scale) / 2f
        offsetY = (h - frame.height * scale) / 2f
    }

    override fun onDraw(canvas: Canvas) {
        paint.style = Paint.Style.FILL
        paint.color = Color.WHITE
        canvas.drawBitmap(screenshot, null, RectF(offsetX, offsetY, offsetX + frame.width * scale, offsetY + frame.height * scale), paint)
        drawRegion(canvas, board, 8, 8, accentColor, boardSelected)
        drawRegion(canvas, tray, 1, 3, 0xff62bcff.toInt(), !boardSelected)
    }

    private fun drawRegion(canvas: Canvas, rect: Rect, rows: Int, cols: Int, color: Int, selected: Boolean) {
        val left = offsetX + rect.x * scale
        val top = offsetY + rect.y * scale
        val width = rect.width * scale
        val height = rect.height * scale
        paint.color = color
        paint.style = Paint.Style.STROKE
        paint.strokeWidth = context.dp(if (selected) 3 else 1).toFloat()
        canvas.drawRect(left, top, left + width, top + height, paint)
        paint.strokeWidth = 1f
        for (row in 1 until rows) canvas.drawLine(left, top + height * row / rows, left + width, top + height * row / rows, paint)
        for (col in 1 until cols) canvas.drawLine(left + width * col / cols, top, left + width * col / cols, top + height, paint)
        if (selected) {
            paint.style = Paint.Style.FILL
            canvas.drawCircle(left + width, top + height, context.dp(7).toFloat(), paint)
        }
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        val x = (event.x - offsetX) / scale
        val y = (event.y - offsetY) / scale
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                val active = if (boardSelected) board else tray
                val tolerance = context.dp(20) / scale
                resizing = abs(x - active.right) <= tolerance && abs(y - active.bottom) <= tolerance
                if (!resizing && (x < active.x || x > active.right || y < active.y || y > active.bottom)) return false
                dragOrigin = active
                startX = x
                startY = y
            }
            MotionEvent.ACTION_MOVE -> {
                val origin = dragOrigin ?: return false
                val dx = (x - startX).roundToInt()
                val dy = (y - startY).roundToInt()
                val updated = if (resizing && boardSelected) {
                    val side = (origin.width + (dx + dy) / 2).coerceIn(32, minOf(frame.width - origin.x, frame.height - origin.y))
                    Rect(origin.x, origin.y, side, side)
                } else if (resizing) {
                    Rect(origin.x, origin.y, (origin.width + dx).coerceIn(32, frame.width - origin.x),
                        (origin.height + dy).coerceIn(16, frame.height - origin.y))
                } else Rect((origin.x + dx).coerceIn(0, frame.width - origin.width),
                    (origin.y + dy).coerceIn(0, frame.height - origin.height), origin.width, origin.height)
                if (boardSelected) board = updated else tray = updated
                invalidate()
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                dragOrigin = null
                if (event.actionMasked == MotionEvent.ACTION_UP) performClick()
            }
        }
        return true
    }

    override fun performClick(): Boolean = super.performClick()

    override fun onDetachedFromWindow() {
        screenshot.recycle()
        super.onDetachedFromWindow()
    }
}

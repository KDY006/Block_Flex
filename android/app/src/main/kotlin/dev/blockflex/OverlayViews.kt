package dev.blockflex

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.widget.TextView
import dev.blockflex.core.TurnPlan
import dev.blockflex.vision.Detection
import dev.blockflex.vision.Rect
import kotlin.math.abs

internal val panelColor = Color.rgb(20, 32, 43)
internal val accentColor = Color.rgb(130, 226, 170)

internal fun roundedBackground(context: Context, color: Int, radius: Int) = GradientDrawable().apply {
    setColor(color)
    cornerRadius = context.dp(radius).toFloat()
}

internal class FloatingBubbleView(
    context: Context,
    private val move: (dx: Int, dy: Int) -> Unit,
    private val snap: () -> Unit
) : TextView(context) {
    private val slop = ViewConfiguration.get(context).scaledTouchSlop
    private var startX = 0f
    private var startY = 0f
    private var lastX = 0f
    private var lastY = 0f
    private var dragging = false
    private var held = false
    private val longPress = Runnable { held = performLongClick() }

    init {
        text = "Giải"
        textSize = 14f
        gravity = android.view.Gravity.CENTER
        setTextColor(Color.rgb(8, 35, 24))
        setTypeface(typeface, Typeface.BOLD)
        background = roundedBackground(context, accentColor, 26)
        elevation = context.dp(6).toFloat()
        contentDescription = "Chạm để giải, nhấn giữ để mở công cụ"
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                if (!isEnabled) return true
                startX = event.rawX
                startY = event.rawY
                lastX = startX
                lastY = startY
                dragging = false
                held = false
                isPressed = true
                postDelayed(longPress, ViewConfiguration.getLongPressTimeout().toLong())
            }
            MotionEvent.ACTION_MOVE -> {
                if (held) return true
                if (!dragging && (abs(event.rawX - startX) > slop || abs(event.rawY - startY) > slop)) {
                    dragging = true
                    isPressed = false
                    removeCallbacks(longPress)
                }
                if (dragging) {
                    val dx = (event.rawX - lastX).toInt()
                    val dy = (event.rawY - lastY).toInt()
                    move(dx, dy)
                    lastX += dx
                    lastY += dy
                }
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                removeCallbacks(longPress)
                isPressed = false
                if (dragging) snap()
                else if (!held && isEnabled && event.actionMasked == MotionEvent.ACTION_UP) performClick()
            }
        }
        return true
    }

    override fun onDetachedFromWindow() {
        removeCallbacks(longPress)
        super.onDetachedFromWindow()
    }
}

internal class HintOverlayView(context: Context) : View(context) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val colors = intArrayOf(0xff62eb9c.toInt(), 0xffffba55.toInt(), 0xff62bcff.toInt())
    private var result: Pair<Detection, TurnPlan>? = null
    var visibleStep = 0
        private set

    init { importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO }

    fun show(detection: Detection, plan: TurnPlan) {
        result = detection to plan
        visibleStep = 0
        invalidate()
    }

    fun clear() {
        result = null
        visibleStep = 0
        invalidate()
    }

    fun cycle() {
        val count = result?.second?.steps?.size ?: return
        visibleStep = (visibleStep + 1) % (count + 1)
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        val (detection, plan) = result ?: return
        val origin = IntArray(2)
        getLocationOnScreen(origin)
        val save = canvas.save()
        canvas.translate(-origin[0].toFloat(), -origin[1].toFloat())
        val board = detection.boardBounds
        val cellWidth = board.width / 8f
        val cellHeight = board.height / 8f
        val slots = detection.slots.filter { it.piece != null }
        for ((index, step) in plan.steps.withIndex()) {
            if (visibleStep != 0 && visibleStep != index + 1) continue
            val color = colors[index]
            for (cell in step.piece.cells) {
                val left = board.x + (step.col + cell.col) * cellWidth
                val top = board.y + (step.row + cell.row) * cellHeight
                val rect = RectF(left, top, left + cellWidth, top + cellHeight)
                rect.inset(context.dp(2).toFloat(), context.dp(2).toFloat())
                paint.color = color
                paint.style = Paint.Style.FILL
                paint.alpha = 76
                canvas.drawRoundRect(rect, 5f, 5f, paint)
                paint.style = Paint.Style.STROKE
                paint.alpha = 255
                paint.strokeWidth = context.dp(2).toFloat()
                canvas.drawRoundRect(rect, 5f, 5f, paint)
            }
            val first = step.piece.cells.first()
            badge(canvas, board.x + (step.col + first.col + 0.5f) * cellWidth,
                board.y + (step.row + first.row + 0.5f) * cellHeight, color, index + 1)
            val slot: Rect = slots[step.pieceIndex].bounds
            paint.style = Paint.Style.STROKE
            paint.strokeWidth = context.dp(2).toFloat()
            paint.color = color
            canvas.drawRoundRect(slot.x + 2f, slot.y + 2f, slot.right - 2f, slot.bottom - 2f, 6f, 6f, paint)
            badge(canvas, slot.x + context.dp(13).toFloat(), slot.y + context.dp(13).toFloat(), color, index + 1)
        }
        canvas.restoreToCount(save)
    }

    private fun badge(canvas: Canvas, x: Float, y: Float, color: Int, step: Int) {
        paint.style = Paint.Style.FILL
        paint.color = color
        canvas.drawCircle(x, y, context.dp(10).toFloat(), paint)
        paint.color = Color.BLACK
        paint.textSize = context.dp(14).toFloat()
        paint.typeface = Typeface.DEFAULT_BOLD
        paint.textAlign = Paint.Align.CENTER
        canvas.drawText(step.toString(), x, y - (paint.ascent() + paint.descent()) * 0.5f, paint)
    }
}

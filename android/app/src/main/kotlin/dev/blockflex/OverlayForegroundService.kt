package dev.blockflex

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.input.InputManager
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.provider.Settings
import android.util.AtomicFile
import android.util.Log
import android.view.Display
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.GridLayout
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import dev.blockflex.core.Board
import dev.blockflex.core.HeuristicSolver
import dev.blockflex.core.MCTSSolver
import dev.blockflex.core.cellBit
import dev.blockflex.vision.AutoDetectLayout
import dev.blockflex.vision.CalibrationProfile
import dev.blockflex.vision.Detection
import dev.blockflex.vision.KotlinBoardVisionDetector
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

class OverlayForegroundService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private lateinit var windows: WindowManager
    private lateinit var displayManager: DisplayManager
    private lateinit var geometry: DisplayGeometry
    private var capture: ScreenCapture? = null
    private var request: Job? = null
    private var bubble: FloatingBubbleView? = null
    private var bubbleParams: WindowManager.LayoutParams? = null
    private var hint: HintOverlayView? = null
    private var panel: View? = null
    private var showHints = true
    private var lastDetection: Detection? = null
    private val detector = KotlinBoardVisionDetector()
    private val displayChanges = object : DisplayManager.DisplayListener {
        override fun onDisplayAdded(displayId: Int) = Unit
        override fun onDisplayRemoved(displayId: Int) = Unit

        override fun onDisplayChanged(displayId: Int) {
            if (displayId == Display.DEFAULT_DISPLAY) updateDisplayGeometry()
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        updateDisplayGeometry()
    }

    private fun updateDisplayGeometry() {
        val current = displayGeometry()
        if (current == geometry) return
        val params = bubbleParams
        val wasRight = params != null && params.x + params.width / 2 >= geometry.width / 2
        geometry = current
        request?.cancel()
        closePanel()
        lastDetection = null
        hint?.clear()
        if (params != null) {
            params.width = dp(52)
            params.height = dp(52)
            params.x = if (wasRight) geometry.width - params.width else 0
            params.y = params.y.coerceIn(0, maxOf(0, geometry.height - params.height))
            bubble?.let { windows.updateViewLayout(it, params) }
        }
    }

    override fun onCreate() {
        super.onCreate()
        windows = getSystemService(WindowManager::class.java)
        displayManager = getSystemService(DisplayManager::class.java)
        geometry = displayGeometry()
        displayManager.registerDisplayListener(displayChanges, Handler(Looper.getMainLooper()))
    }

    @Suppress("DEPRECATION")
    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == STOP) {
            stopSelf()
            return START_NOT_STICKY
        }
        if (capture != null) return START_NOT_STICKY
        val consent = if (Build.VERSION.SDK_INT >= 33) intent?.getParcelableExtra(CONSENT, Intent::class.java)
            else intent?.getParcelableExtra(CONSENT)
        if (consent == null || !Settings.canDrawOverlays(this)) {
            stopSelf()
            return START_NOT_STICKY
        }
        try {
            val notification = notification()
            if (Build.VERSION.SDK_INT >= 29) {
                startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
            } else startForeground(NOTIFICATION_ID, notification)
            val projection = checkNotNull(getSystemService(MediaProjectionManager::class.java)
                .getMediaProjection(RESULT_OK, consent))
            capture = ScreenCapture(this, projection) {
                message("Phiên chụp đã kết thúc. Mở Block Flex để bật lại.")
                stopSelf()
            }
            attachOverlays()
            running = true
        } catch (failure: RuntimeException) {
            Log.w(TAG, "Could not start assistant", failure)
            message("Không thể bật trợ lý. Mở Block Flex và cấp lại quyền.")
            stopSelf()
        }
        return START_NOT_STICKY
    }

    private fun notification(): Notification {
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL, "Trợ lý nổi", NotificationManager.IMPORTANCE_LOW))
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val stop = PendingIntent.getService(this, 1, Intent(this, javaClass).setAction(STOP), PendingIntent.FLAG_IMMUTABLE)
        return Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_block_flex)
            .setContentTitle("Block Flex đang bật")
            .setContentText("Chạm nút nổi để chụp bàn cờ")
            .setContentIntent(open)
            .setOngoing(true)
            .addAction(Notification.Action.Builder(null, "Tắt trợ lý", stop).build())
            .build()
    }

    private fun attachOverlays() {
        val full = WindowManager.LayoutParams.MATCH_PARENT
        val hints = HintOverlayView(this)
        val hintParams = overlayParams(full, full).apply {
            flags = flags or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS
            alpha = if (Build.VERSION.SDK_INT >= 31) {
                minOf(0.78f, getSystemService(InputManager::class.java).maximumObscuringOpacityForTouch)
            } else 1f
            if (Build.VERSION.SDK_INT >= 28) layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            if (Build.VERSION.SDK_INT >= 30) fitInsetsTypes = 0
        }
        windows.addView(hints, hintParams)
        hint = hints

        val params = overlayParams(dp(52), dp(52)).apply {
            x = geometry.width - width
            y = geometry.height / 3
            if (Build.VERSION.SDK_INT >= 28) layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
        }
        val button = FloatingBubbleView(this, { dx, dy ->
            params.x = (params.x + dx).coerceIn(0, geometry.width - params.width)
            params.y = (params.y + dy).coerceIn(dp(24), maxOf(dp(24), geometry.height - params.height - dp(24)))
            bubble?.let { windows.updateViewLayout(it, params) }
        }, {
            params.x = if (params.x + params.width / 2 < geometry.width / 2) 0 else geometry.width - params.width
            bubble?.let { windows.updateViewLayout(it, params) }
        }).apply {
            setOnClickListener { requestFrame(calibrate = false) }
            setOnLongClickListener { showTools(); true }
        }
        windows.addView(button, params)
        bubble = button
        bubbleParams = params
    }

    private fun overlayParams(width: Int, height: Int) = WindowManager.LayoutParams(
        width, height, WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
        PixelFormat.TRANSLUCENT
    ).apply { gravity = Gravity.TOP or Gravity.LEFT }

    private fun requestFrame(calibrate: Boolean) {
        val session = capture ?: return
        val control = bubble ?: return
        updateDisplayGeometry()
        if (request?.isActive == true) return
        closePanel()
        request = scope.launch {
            val initialGeometry = geometry
            val file = calibrationFile(initialGeometry)
            control.isEnabled = false
            hint?.visibility = View.INVISIBLE
            control.visibility = View.INVISIBLE
            try {
                delay(60)
                val frame = session.take(initialGeometry)
                control.visibility = View.VISIBLE
                control.text = "…"
                hint?.visibility = if (showHints) View.VISIBLE else View.INVISIBLE
                val saved = withContext(Dispatchers.IO) { readCalibration(file) }
                val layout = if (saved == null || calibrate) withContext(Dispatchers.Default) {
                    AutoDetectLayout.detect(frame)
                } else null
                val profile = saved ?: checkNotNull(layout).profile(frame)
                if (calibrate || layout?.confidence == 0.0) {
                    val proposed = if (calibrate && layout != null && layout.confidence > 0) {
                        profile.copy(
                            boardNorm = layout.board.normalize(frame.width, frame.height),
                            trayNorm = layout.tray.normalize(frame.width, frame.height)
                        )
                    } else profile
                    showCalibration(frame, proposed, layout?.confidence, file)
                } else {
                    val detected = withContext(Dispatchers.Default) { detector.detect(frame, profile) }
                    if (geometry != initialGeometry) return@launch
                    lastDetection = detected
                    render(detected, initialGeometry)
                }
            } catch (_: TimeoutCancellationException) {
                message("Chưa nhận được ảnh màn hình. Chạm nút nổi để thử lại.")
            } catch (canceled: CancellationException) {
                throw canceled
            } catch (failure: SecurityException) {
                Log.w(TAG, "Capture permission expired", failure)
                message("Phiên chụp đã hết hạn. Mở Block Flex để bật lại.")
                stopSelf()
            } catch (failure: RuntimeException) {
                Log.w(TAG, "Could not read board", failure)
                message(failure.message?.takeIf { it.startsWith("Màn hình") || it.startsWith("Hãy bật") }
                    ?: "Không đọc được bàn cờ. Hãy thử hiệu chỉnh khung.")
            } finally {
                control.text = "Giải"
                control.isEnabled = true
                control.visibility = View.VISIBLE
                hint?.visibility = if (showHints && panel !is CalibrationOverlay) View.VISIBLE else View.INVISIBLE
            }
        }
    }

    private suspend fun render(detection: Detection, expected: DisplayGeometry) {
        hint?.clear()
        if (detection.slots.any { it.occupied && (it.piece == null || it.confidence < 0.45) }) {
            message("Có mảnh chưa nhận diện rõ. Chờ hiệu ứng kết thúc hoặc hiệu chỉnh khay.")
            return
        }
        val state = detection.gameState()
        if (state.pieces.isEmpty()) {
            message("Khay đang trống. Kiểm tra khung hoặc chụp khi lượt mới bắt đầu.")
            return
        }
        val useMcts = getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(PREF_MCTS, false)
        val plan = withContext(Dispatchers.Default) {
            val solver = if (useMcts) MCTSSolver() else HeuristicSolver()
            solver.solve(state) { ensureActive() }
        }
        if (expected != geometry) return
        hint?.show(detection, plan)
        if (!plan.isComplete) message(if (plan.steps.isEmpty()) "Không có nước đặt hợp lệ."
            else "Chỉ đặt được ${plan.steps.size}/${state.pieces.size} mảnh.")
    }

    private fun showTools() {
        if (panel != null) {
            closePanel()
            return
        }
        val menu = panelLayout()
        menu.addView(action("Bước kế tiếp") {
            hint?.cycle()
            val step = hint?.visibleStep ?: 0
            message(if (step == 0) "Hiện tất cả bước" else "Bước $step")
            closePanel()
        })
        menu.addView(action(if (showHints) "Ẩn gợi ý" else "Hiện gợi ý") {
            showHints = !showHints
            hint?.visibility = if (showHints) View.VISIBLE else View.INVISIBLE
            closePanel()
        })
        menu.addView(action("Sửa bàn cờ 8×8") {
            val detection = lastDetection
            if (detection == null) {
                closePanel()
                message("Chụp bàn cờ trước khi sửa ô.")
            } else showBoardEditor(detection)
        }.apply { isEnabled = lastDetection != null })
        menu.addView(action("Hiệu chỉnh khung") { requestFrame(calibrate = true) })
        menu.addView(action("Tắt trợ lý") { stopSelf() })
        showPanel(menu, dp(185))
    }

    private fun showBoardEditor(detection: Detection) {
        val editor = panelLayout()
        editor.addView(TextView(this).apply {
            text = "Chạm ô để sửa trạng thái"
            setTextColor(Color.WHITE)
            textSize = 15f
            setPadding(dp(4), dp(6), dp(4), dp(6))
        })
        var mask = detection.board.mask
        val size = minOf(
            dp(37), (geometry.width - dp(40)) / 8,
            ((geometry.height - dp(160)) / 8).coerceAtLeast(dp(16))
        )
        val grid = GridLayout(this).apply { columnCount = 8; rowCount = 8 }
        for (row in 0..7) for (col in 0..7) {
            val bit = cellBit(row, col)
            val cell = action("") {}
            fun update() {
                val occupied = mask and bit != 0L
                cell.text = if (occupied) "×" else "·"
                cell.contentDescription = "Hàng ${row + 1}, cột ${col + 1}, ${if (occupied) "có gạch" else "trống"}"
                cell.background = roundedBackground(this, if (occupied) 0xff376952.toInt() else 0xff2a3b49.toInt(), 3)
            }
            cell.minimumWidth = 0
            cell.minimumHeight = 0
            cell.minWidth = 0
            cell.minHeight = 0
            cell.setPadding(0, 0, 0, 0)
            cell.setOnClickListener { mask = mask xor bit; update() }
            update()
            grid.addView(cell, GridLayout.LayoutParams().apply {
                width = size
                height = size
                setMargins(1, 1, 1, 1)
            })
        }
        editor.addView(grid)
        editor.addView(action("Giải lại") {
            closePanel()
            if (request?.isActive == true) return@action
            val edited = detection.copy(board = Board(mask))
            lastDetection = edited
            val expected = geometry
            request = scope.launch { render(edited, expected) }
        })
        editor.addView(action("Đóng") { closePanel() })
        showPanel(editor, WindowManager.LayoutParams.WRAP_CONTENT, centered = true)
    }

    private fun showCalibration(frame: dev.blockflex.vision.PixelFrame, profile: CalibrationProfile, confidence: Double?, file: AtomicFile) {
        hint?.clear()
        lastDetection = null
        val editor = CalibrationOverlay(this, frame, profile, confidence, { updated ->
            closePanel()
            scope.launch {
                try {
                    withContext(Dispatchers.IO) { saveCalibration(file, updated) }
                    message("Đã lưu hiệu chỉnh. Chạm nút nổi để giải.")
                } catch (failure: Exception) {
                    if (failure is CancellationException) throw failure
                    message("Không lưu được hiệu chỉnh.")
                }
            }
        }, { closePanel(); hint?.visibility = if (showHints) View.VISIBLE else View.INVISIBLE })
        showPanel(editor, minOf(dp(500), geometry.width - dp(24)), centered = true,
            height = minOf(dp(740), geometry.height - dp(80)))
    }

    private fun panelLayout() = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(8), dp(8), dp(8), dp(8))
        background = roundedBackground(this@OverlayForegroundService, panelColor, 12)
    }

    private fun action(label: String, click: () -> Unit) = Button(this).apply {
        text = label
        isAllCaps = false
        setOnClickListener { click() }
    }

    private fun showPanel(view: View, width: Int, centered: Boolean = false, height: Int = WindowManager.LayoutParams.WRAP_CONTENT) {
        closePanel()
        val params = overlayParams(width, height)
        if (centered) params.gravity = Gravity.CENTER else {
            val anchor = checkNotNull(bubbleParams)
            params.x = if (anchor.x == 0) anchor.width else maxOf(0, anchor.x - width)
            params.y = anchor.y.coerceIn(dp(24), maxOf(dp(24), geometry.height - dp(300)))
        }
        windows.addView(view, params)
        panel = view
    }

    private fun closePanel() {
        panel?.let(windows::removeViewImmediate)
        panel = null
    }

    private fun calibrationFile(geometry: DisplayGeometry): AtomicFile {
        val directory = if (geometry.rotation == 0) filesDir else File(filesDir, "rotation_${geometry.rotation}")
        return AtomicFile(File(directory, "calibration_android.json"))
    }

    private fun readCalibration(file: AtomicFile): CalibrationProfile? = try {
        CalibrationProfile.fromJson(file.readFully().toString(Charsets.UTF_8))
    } catch (failure: Exception) {
        if (failure !is java.io.FileNotFoundException) Log.w(TAG, "Could not read calibration", failure)
        null
    }

    private fun saveCalibration(file: AtomicFile, profile: CalibrationProfile) {
        val out = file.startWrite()
        try {
            out.write(profile.toJson().toByteArray(Charsets.UTF_8))
            file.finishWrite(out)
        } catch (failure: Exception) {
            file.failWrite(out)
            throw failure
        }
    }

    private fun message(text: String) = Toast.makeText(this, text, Toast.LENGTH_SHORT).show()

    override fun onDestroy() {
        running = false
        displayManager.unregisterDisplayListener(displayChanges)
        scope.cancel()
        capture?.close()
        capture = null
        closePanel()
        hint?.let(windows::removeViewImmediate)
        bubble?.let(windows::removeViewImmediate)
        hint = null
        bubble = null
        stopForeground(STOP_FOREGROUND_REMOVE)
        super.onDestroy()
    }

    companion object {
        internal const val CONSENT = "projection_consent"
        private const val STOP = "dev.blockflex.STOP"
        private const val CHANNEL = "overlay"
        private const val NOTIFICATION_ID = 1
        private const val RESULT_OK = android.app.Activity.RESULT_OK
        private const val TAG = "BlockFlex"
        var running = false
            private set
    }
}

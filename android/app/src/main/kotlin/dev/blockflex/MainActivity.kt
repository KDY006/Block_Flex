package dev.blockflex

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Typeface
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

internal const val PREFS = "block_flex"
internal const val PREF_MCTS = "use_mcts"

@Suppress("DEPRECATION")
class MainActivity : Activity() {
    private lateinit var overlayStatus: TextView
    private lateinit var notificationStatus: TextView
    private lateinit var captureStatus: TextView
    private lateinit var overlayPermission: Button
    private lateinit var notificationPermission: Button
    private lateinit var start: Button
    private lateinit var stop: Button
    private var waitingForCaptureConsent = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        waitingForCaptureConsent = savedInstanceState?.getBoolean("waitingForCaptureConsent") == true
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(24), dp(20), dp(24), dp(24))
            setOnApplyWindowInsetsListener { view, insets ->
                view.setPadding(dp(24), dp(20) + insets.systemWindowInsetTop,
                    dp(24), dp(24) + insets.systemWindowInsetBottom)
                insets
            }
        }
        setContentView(ScrollView(this).apply { addView(layout) })
        fun text(value: String, size: Float, bold: Boolean = false): TextView = TextView(this).apply {
            text = value
            textSize = size
            if (bold) setTypeface(typeface, Typeface.BOLD)
            setPadding(0, dp(8), 0, dp(4))
            layout.addView(this)
        }
        fun button(value: String, action: () -> Unit): Button = Button(this).apply {
            text = value
            isAllCaps = false
            setOnClickListener { action() }
            layout.addView(this)
        }

        text("Block Flex", 30f, true)
        text("Trợ lý xếp khối 8×8", 17f)
        text("Quyền ứng dụng", 20f, true)
        overlayStatus = text("", 15f)
        overlayPermission = button("Cho phép hiển thị trên ứng dụng khác") {
            startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
        }
        notificationStatus = text("", 15f)
        notificationPermission = button("Cho phép thông báo") {
            if (Build.VERSION.SDK_INT >= 33 &&
                (shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS) ||
                    !getPreferences(MODE_PRIVATE).getBoolean("requestedNotifications", false))
            ) {
                getPreferences(MODE_PRIVATE).edit().putBoolean("requestedNotifications", true).apply()
                requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 3)
            } else {
                startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName))
            }
        }
        captureStatus = text("", 15f)
        text("Thuật toán", 20f, true)
        val preferences = getSharedPreferences(PREFS, MODE_PRIVATE)
        val heuristic = RadioButton(this).apply { id = View.generateViewId(); text = "Heuristic · nhanh" }
        val mcts = RadioButton(this).apply { id = View.generateViewId(); text = "MCTS · mô phỏng lượt sau" }
        layout.addView(RadioGroup(this).apply {
            orientation = RadioGroup.VERTICAL
            addView(heuristic)
            addView(mcts)
            check(if (preferences.getBoolean(PREF_MCTS, false)) mcts.id else heuristic.id)
            setOnCheckedChangeListener { _, selected -> preferences.edit().putBoolean(PREF_MCTS, selected == mcts.id).apply() }
        })
        start = button("Bật trợ lý nổi") { requestCapture() }
        stop = button("Tắt trợ lý nổi") {
            stopService(Intent(this, OverlayForegroundService::class.java))
            layout.postDelayed({ refresh() }, 250)
        }
        text("Mở bàn cờ rồi chạm nút nổi để giải. Nhấn giữ nút để hiệu chỉnh khung, sửa ô hoặc xem từng bước.", 15f)
    }

    private fun requestCapture() {
        if (waitingForCaptureConsent || OverlayForegroundService.running) return
        if (!Settings.canDrawOverlays(this)) {
            overlayPermission.performClick()
            return
        }
        val manager = getSystemService(MediaProjectionManager::class.java)
        val intent = if (Build.VERSION.SDK_INT >= 34) {
            manager.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
        } else manager.createScreenCaptureIntent()
        waitingForCaptureConsent = true
        startActivityForResult(intent, CAPTURE_REQUEST)
    }

    override fun onResume() {
        super.onResume()
        refresh()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putBoolean("waitingForCaptureConsent", waitingForCaptureConsent)
        super.onSaveInstanceState(outState)
    }

    private fun refresh() {
        val overlay = Settings.canDrawOverlays(this)
        val notifications = if (Build.VERSION.SDK_INT >= 33) {
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED &&
                getSystemService(android.app.NotificationManager::class.java).areNotificationsEnabled()
        } else getSystemService(android.app.NotificationManager::class.java).areNotificationsEnabled()
        val running = OverlayForegroundService.running
        overlayStatus.text = if (overlay) "Hiển thị trên ứng dụng khác · đã cấp" else "Hiển thị trên ứng dụng khác · cần cấp"
        notificationStatus.text = if (notifications) "Thông báo · đã bật" else "Thông báo · đang tắt"
        captureStatus.text = if (running) "Chụp màn hình · phiên đang hoạt động" else "Chụp màn hình · xác nhận khi bật trợ lý"
        overlayPermission.visibility = if (overlay) View.GONE else View.VISIBLE
        notificationPermission.visibility = if (notifications) View.GONE else View.VISIBLE
        start.isEnabled = !waitingForCaptureConsent && !running
        stop.visibility = if (running) View.VISIBLE else View.GONE
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        refresh()
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != CAPTURE_REQUEST) return
        waitingForCaptureConsent = false
        if (resultCode == RESULT_OK && data != null && Settings.canDrawOverlays(this)) {
            startForegroundService(Intent(this, OverlayForegroundService::class.java)
                .putExtra(OverlayForegroundService.CONSENT, data))
            moveTaskToBack(true)
        } else Toast.makeText(this, "Cần chọn chia sẻ màn hình để trợ lý đọc bàn cờ.", Toast.LENGTH_LONG).show()
        refresh()
    }

    companion object { private const val CAPTURE_REQUEST = 10 }
}

internal fun android.content.Context.dp(value: Int): Int =
    (value * resources.displayMetrics.density + 0.5f).toInt()

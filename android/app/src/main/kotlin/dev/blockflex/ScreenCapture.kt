package dev.blockflex

import android.content.Context
import android.graphics.PixelFormat
import android.graphics.Point
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.Image
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.view.Display
import android.view.WindowManager
import dev.blockflex.vision.PixelFrame
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout

internal data class DisplayGeometry(val width: Int, val height: Int, val rotation: Int, val densityDpi: Int)

@Suppress("DEPRECATION")
internal fun Context.displayGeometry(): DisplayGeometry {
    val display = getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY)
    if (Build.VERSION.SDK_INT >= 30) {
        val bounds = getSystemService(WindowManager::class.java).maximumWindowMetrics.bounds
        return DisplayGeometry(bounds.width(), bounds.height(), display.rotation, resources.configuration.densityDpi)
    }
    val size = Point()
    display.getRealSize(size)
    return DisplayGeometry(size.x, size.y, display.rotation, resources.configuration.densityDpi)
}

internal class ScreenCapture(
    private val context: Context,
    private val projection: MediaProjection,
    private val onStopped: () -> Unit
) : AutoCloseable {
    private val main = Handler(Looper.getMainLooper())
    private var display: VirtualDisplay? = null
    private var displayGeometry: DisplayGeometry? = null
    private var closed = false
    private var capturedWidth = 0
    private var capturedHeight = 0

    private val callback = object : MediaProjection.Callback() {
        override fun onStop() = onStopped()

        override fun onCapturedContentResize(width: Int, height: Int) {
            capturedWidth = width
            capturedHeight = height
        }
    }

    init { projection.registerCallback(callback, main) }

    suspend fun take(geometry: DisplayGeometry): PixelFrame {
        check(!closed)
        if (displayGeometry != geometry) {
            capturedWidth = 0
            capturedHeight = 0
            displayGeometry = geometry
        }
        val reader = ImageReader.newInstance(geometry.width, geometry.height, PixelFormat.RGBA_8888, 3)
        try {
            val existing = display
            if (existing == null) {
                display = checkNotNull(projection.createVirtualDisplay(
                    "Block Flex capture", geometry.width, geometry.height, geometry.densityDpi,
                    DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, reader.surface, null, main
                ))
            } else {
                existing.resize(geometry.width, geometry.height, geometry.densityDpi)
                existing.surface = reader.surface
            }
            return withTimeout(2_500) {
                val image = awaitFrame(reader)
                try {
                    check(context.displayGeometry() == geometry) { "Màn hình vừa xoay. Hãy chụp lại." }
                    check(capturedWidth == 0 || capturedWidth == geometry.width && capturedHeight == geometry.height) {
                        "Hãy bật lại trợ lý và chọn chia sẻ toàn bộ màn hình."
                    }
                    withContext(Dispatchers.Default) { image.toPixelFrame() }
                } finally {
                    image.close()
                }
            }
        } finally {
            reader.setOnImageAvailableListener(null, null)
            display?.surface = null
            reader.close()
        }
    }

    private suspend fun awaitFrame(reader: ImageReader): Image =
        suspendCancellableCoroutine { continuation ->
            reader.setOnImageAvailableListener({ source ->
                val image = source.acquireLatestImage() ?: return@setOnImageAvailableListener
                source.setOnImageAvailableListener(null, null)
                continuation.resume(image) { _, frame, _ -> frame.close() }
            }, main)
        }

    private fun Image.toPixelFrame(): PixelFrame {
        val plane = planes.single()
        val buffer = plane.buffer
        val width = width
        val height = height
        val pixels = IntArray(width * height)
        val row = ByteArray(width * plane.pixelStride)
        for (y in 0 until height) {
            buffer.position(y * plane.rowStride)
            buffer.get(row)
            for (x in 0 until width) {
                val index = x * plane.pixelStride
                val r = row[index].toInt() and 255
                val g = row[index + 1].toInt() and 255
                val b = row[index + 2].toInt() and 255
                pixels[y * width + x] = (255 shl 24) or (r shl 16) or (g shl 8) or b
            }
        }
        return PixelFrame(width, height, pixels)
    }

    override fun close() {
        if (closed) return
        closed = true
        projection.unregisterCallback(callback)
        display?.release()
        display = null
        projection.stop()
    }
}

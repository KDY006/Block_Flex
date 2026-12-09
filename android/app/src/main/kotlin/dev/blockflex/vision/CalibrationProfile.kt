package dev.blockflex.vision

import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.roundToInt

data class Rect(val x: Int, val y: Int, val width: Int, val height: Int) {
    init { require(width > 0 && height > 0) }
    val right get() = x + width
    val bottom get() = y + height

    fun clamp(width: Int, height: Int): Rect {
        val left = x.coerceIn(0, width - 1)
        val top = y.coerceIn(0, height - 1)
        return Rect(left, top, right.coerceIn(left + 1, width) - left, bottom.coerceIn(top + 1, height) - top)
    }

    fun normalize(width: Int, height: Int) =
        NormalizedRect(x.toDouble() / width, y.toDouble() / height, this.width.toDouble() / width, this.height.toDouble() / height)
}

data class NormalizedRect(val x: Double, val y: Double, val width: Double, val height: Double) {
    init { require(x.isFinite() && y.isFinite() && width in 0.0..1.0 && height in 0.0..1.0 && width > 0 && height > 0) }

    fun resolve(width: Int, height: Int): Rect =
        Rect((x * width).roundToInt(), (y * height).roundToInt(),
            (this.width * width).roundToInt().coerceAtLeast(1),
            (this.height * height).roundToInt().coerceAtLeast(1)).clamp(width, height)

    internal fun toJson() = JSONObject().put("x", x).put("y", y).put("width", width).put("height", height)

    companion object {
        internal fun fromJson(json: JSONObject) =
            NormalizedRect(json.getDouble("x"), json.getDouble("y"), json.getDouble("width"), json.getDouble("height"))
    }
}

/** OpenCV's 8-bit Lab scaling, shared with calibration.json on Windows. */
data class Lab(val l: Double, val a: Double, val b: Double) {
    fun toJson(): JSONArray = JSONArray().put(l).put(a).put(b)
}

data class CalibrationProfile(
    val boardNorm: NormalizedRect,
    val trayNorm: NormalizedRect,
    val windowTitlePattern: String = "3uTools",
    val trayCellRatio: Double = 0.5,
    val boardThresholdLab: Double = 22.0,
    val trayThresholdLab: Double = 24.0,
    val boardBgLab: Lab? = null,
    val trayBgLab: Lab? = null
) {
    init {
        require(trayCellRatio in 0.1..2.0 && boardThresholdLab in 1.0..255.0 && trayThresholdLab in 1.0..255.0)
    }

    fun toJson(): String = JSONObject().put("board_norm", boardNorm.toJson())
        .put("tray_norm", trayNorm.toJson()).put("window_title_pattern", windowTitlePattern)
        .put("tray_cell_ratio", trayCellRatio).put("board_threshold_lab", boardThresholdLab)
        .put("tray_threshold_lab", trayThresholdLab)
        .put("board_bg_lab", boardBgLab?.toJson() ?: JSONObject.NULL)
        .put("tray_bg_lab", trayBgLab?.toJson() ?: JSONObject.NULL).toString(2)

    companion object {
        fun fromJson(text: String): CalibrationProfile {
            val json = JSONObject(text)
            fun lab(key: String): Lab? = json.optJSONArray(key)?.let {
                Lab(it.getDouble(0), it.getDouble(1), it.getDouble(2))
            }
            return CalibrationProfile(
                NormalizedRect.fromJson(json.getJSONObject("board_norm")),
                NormalizedRect.fromJson(json.getJSONObject("tray_norm")),
                json.optString("window_title_pattern", "3uTools"),
                json.optDouble("tray_cell_ratio", 0.5),
                json.optDouble("board_threshold_lab", 22.0),
                json.optDouble("tray_threshold_lab", 24.0),
                lab("board_bg_lab"), lab("tray_bg_lab")
            )
        }
    }
}

"""Interactive visual ROI calibration dialog for 3uTools screenshots."""

from __future__ import annotations

import cv2
import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap, QBrush
from PyQt6.QtWidgets import (
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from block_blast.models import BOARD_SIZE
from block_blast.vision.calibration import CalibrationProfile, Rect
from block_blast.vision.detector import (
    VisionDetectionResult,
    VisionDetector,
    auto_detect_layout,
)


def bgr_to_qpixmap(bgr_img: np.ndarray) -> QPixmap:
    rgb = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2RGB)
    h, w, ch = rgb.shape
    bytes_per_line = ch * w
    qimg = QImage(rgb.data, w, h, bytes_per_line, QImage.Format.Format_RGB888).copy()
    return QPixmap.fromImage(qimg)


class CalibrationCanvas(QWidget):
    """Interactive canvas allowing users to drag and resize Board and Tray ROIs."""

    _HANDLE_RADIUS = 8.0

    def __init__(self, bgr_img: np.ndarray, board_rect: Rect, tray_rect: Rect) -> None:
        super().__init__()
        self._img_h, self._img_w = bgr_img.shape[:2]
        self._pixmap = bgr_to_qpixmap(bgr_img)
        self.board_rect = board_rect
        self.tray_rect = tray_rect
        self._test_result: VisionDetectionResult | None = None

        self._drag_target: str | None = None  # "board" or "tray"
        self._drag_mode: str | None = None    # "move", "tl", "tr", "bl", "br"
        self._drag_start_img = QPointF()
        self._drag_orig_rect = Rect(0, 0, 1, 1)

        self.setMinimumSize(360, 480)
        self.setMouseTracking(True)

    def set_test_result(self, result: VisionDetectionResult | None) -> None:
        self._test_result = result
        self.update()

    def set_rects(self, board_rect: Rect, tray_rect: Rect) -> None:
        self.board_rect = board_rect
        self.tray_rect = tray_rect
        self._test_result = None
        self.update()

    def _compute_transform(self) -> tuple[float, float, float]:
        """Return `(scale, offset_x, offset_y)` mapping image pixels to widget space."""
        w = max(1.0, float(self.width()))
        h = max(1.0, float(self.height()))
        scale = min(w / self._img_w, h / self._img_h)
        ox = (w - self._img_w * scale) * 0.5
        oy = (h - self._img_h * scale) * 0.5
        return scale, ox, oy

    def _img_to_widget(self, rect: Rect) -> QRectF:
        scale, ox, oy = self._compute_transform()
        return QRectF(
            ox + rect.x * scale,
            oy + rect.y * scale,
            rect.width * scale,
            rect.height * scale,
        )

    def _widget_to_img_point(self, pt: QPointF) -> QPointF:
        scale, ox, oy = self._compute_transform()
        return QPointF((pt.x() - ox) / scale, (pt.y() - oy) / scale)

    @staticmethod
    def _corners(rect: QRectF) -> dict[str, QPointF]:
        return {
            "tl": rect.topLeft(),
            "tr": rect.topRight(),
            "bl": rect.bottomLeft(),
            "br": rect.bottomRight(),
        }

    def _hit_test(self, pos: QPointF) -> tuple[str | None, str | None]:
        for name, rect in (("board", self.board_rect), ("tray", self.tray_rect)):
            wrect = self._img_to_widget(rect)
            for corner_name, cpt in self._corners(wrect).items():
                if (pos - cpt).manhattanLength() <= self._HANDLE_RADIUS * 1.6:
                    return name, corner_name
        for name, rect in (("board", self.board_rect), ("tray", self.tray_rect)):
            if self._img_to_widget(rect).contains(pos):
                return name, "move"
        return None, None

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            target, mode = self._hit_test(pos)
            if target is not None:
                self._drag_target = target
                self._drag_mode = mode
                self._drag_start_img = self._widget_to_img_point(pos)
                self._drag_orig_rect = (
                    self.board_rect if target == "board" else self.tray_rect
                )
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        pos = event.position()
        if self._drag_target is None:
            _, mode = self._hit_test(pos)
            if mode in ("tl", "br"):
                self.setCursor(Qt.CursorShape.SizeFDiagCursor)
            elif mode in ("tr", "bl"):
                self.setCursor(Qt.CursorShape.SizeBDiagCursor)
            elif mode == "move":
                self.setCursor(Qt.CursorShape.SizeAllCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        cur = self._widget_to_img_point(pos)
        dx = int(round(cur.x() - self._drag_start_img.x()))
        dy = int(round(cur.y() - self._drag_start_img.y()))
        o = self._drag_orig_rect

        if self._drag_mode == "move":
            nx = max(0, min(self._img_w - o.width, o.x + dx))
            ny = max(0, min(self._img_h - o.height, o.y + dy))
            updated = Rect(nx, ny, o.width, o.height)
        else:
            x0, y0, x1, y1 = o.x, o.y, o.right, o.bottom
            if self._drag_mode in ("tl", "bl"):
                x0 = max(0, min(x1 - 40, o.x + dx))
            if self._drag_mode in ("tr", "br"):
                x1 = min(self._img_w, max(x0 + 40, o.right + dx))
            if self._drag_mode in ("tl", "tr"):
                y0 = max(0, min(y1 - 40, o.y + dy))
            if self._drag_mode in ("bl", "br"):
                y1 = min(self._img_h, max(y0 + 40, o.bottom + dy))
            updated = Rect(x0, y0, x1 - x0, y1 - y0)

        if self._drag_target == "board":
            self.board_rect = updated
        else:
            self.tray_rect = updated
        self._test_result = None
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        self._drag_target = None
        self._drag_mode = None
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(15, 23, 42))

        scale, ox, oy = self._compute_transform()
        target_rect = QRectF(ox, oy, self._img_w * scale, self._img_h * scale)
        painter.drawPixmap(target_rect.toRect(), self._pixmap)

        # Draw 8x8 Board ROI + internal 8x8 gridlines
        b_rect = self._img_to_widget(self.board_rect)
        painter.setPen(QPen(QColor(34, 197, 94), 2.5))
        painter.setBrush(QBrush(QColor(34, 197, 94, 22)))
        painter.drawRect(b_rect)

        grid_pen = QPen(QColor(34, 197, 94, 150), 1.0)
        painter.setPen(grid_pen)
        cw = b_rect.width() / BOARD_SIZE
        ch = b_rect.height() / BOARD_SIZE
        for k in range(1, BOARD_SIZE):
            painter.drawLine(
                QPointF(b_rect.x() + k * cw, b_rect.top()),
                QPointF(b_rect.x() + k * cw, b_rect.bottom()),
            )
            painter.drawLine(
                QPointF(b_rect.left(), b_rect.y() + k * ch),
                QPointF(b_rect.right(), b_rect.y() + k * ch),
            )

        # Draw detected occupied overlay markers if Test Detect was run
        if self._test_result is not None:
            occ_grid = self._test_result.board_result.occupied_grid
            painter.setFont(QFont("Segoe UI", max(7, int(min(cw, ch) * 0.38)), QFont.Weight.Bold))
            for r in range(BOARD_SIZE):
                for c in range(BOARD_SIZE):
                    cell_rect = QRectF(
                        b_rect.x() + c * cw, b_rect.y() + r * ch, cw, ch
                    )
                    if occ_grid[r][c]:
                        painter.setPen(QPen(QColor(250, 204, 21), 1.5))
                        painter.setBrush(QBrush(QColor(250, 204, 21, 70)))
                        painter.drawRect(cell_rect.adjusted(2, 2, -2, -2))
                        painter.drawText(cell_rect, Qt.AlignmentFlag.AlignCenter, "X")

        # Draw 3-Piece Tray ROI + 3 slot dividers
        t_rect = self._img_to_widget(self.tray_rect)
        painter.setPen(QPen(QColor(6, 182, 212), 2.5))
        painter.setBrush(QBrush(QColor(6, 182, 212, 22)))
        painter.drawRect(t_rect)
        slot_w = t_rect.width() / 3.0
        painter.setPen(QPen(QColor(6, 182, 212, 160), 1.5, Qt.PenStyle.DashLine))
        for k in (1, 2):
            painter.drawLine(
                QPointF(t_rect.x() + k * slot_w, t_rect.top()),
                QPointF(t_rect.x() + k * slot_w, t_rect.bottom()),
            )

        # Corner handles for both rectangles
        for color, wrect in ((QColor(34, 197, 94), b_rect), (QColor(6, 182, 212), t_rect)):
            painter.setBrush(QBrush(color))
            painter.setPen(QPen(QColor(15, 23, 42), 1.2))
            for cpt in self._corners(wrect).values():
                painter.drawEllipse(cpt, 5.5, 5.5)


class CalibrationDialog(QDialog):
    """Modal calibration dialog for aligning the 8x8 board and 3-piece tray."""

    def __init__(
        self,
        bgr_img: np.ndarray,
        existing_profile: CalibrationProfile | None = None,
        window_title_pattern: str = "3uTools",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Hiệu chỉnh Vùng Nhận diện (8x8 & Khay 3 Mảnh)")
        self.resize(940, 680)
        self._bgr_img = bgr_img
        self._img_h, self._img_w = bgr_img.shape[:2]
        self._window_title_pattern = (
            existing_profile.window_title_pattern
            if existing_profile is not None
            else window_title_pattern
        )

        img_container = Rect(0, 0, self._img_w, self._img_h)
        if existing_profile is not None:
            board_rect, tray_rect = existing_profile.resolve_rects(img_container)
            tray_ratio = existing_profile.tray_cell_ratio
            board_thresh = existing_profile.board_threshold_lab
            tray_thresh = existing_profile.tray_threshold_lab
        else:
            board_rect, tray_rect, tray_ratio = auto_detect_layout(bgr_img)
            board_thresh = 22.0
            tray_thresh = 24.0

        self.canvas = CalibrationCanvas(bgr_img, board_rect, tray_rect)

        # Controls panel on the right
        controls = QWidget()
        controls.setFixedWidth(310)
        ctrl_layout = QVBoxLayout(controls)

        info_label = QLabel(
            "Kéo khung Xanh Lá vào khít lưới 8x8.\n"
            "Kéo khung Xanh Dương bao quanh 3 mảnh chờ."
        )
        info_label.setWordWrap(True)
        ctrl_layout.addWidget(info_label)

        btn_auto = QPushButton("Tự động tìm khung (Auto-Detect)")
        btn_auto.clicked.connect(self._on_auto_detect)
        ctrl_layout.addWidget(btn_auto)

        params_group = QGroupBox("Thông số OpenCV")
        form = QFormLayout(params_group)

        self.spin_ratio = QDoubleSpinBox()
        self.spin_ratio.setRange(0.30, 0.80)
        self.spin_ratio.setSingleStep(0.02)
        self.spin_ratio.setValue(tray_ratio)
        form.addRow("Tỉ lệ ô khay / ô bảng:", self.spin_ratio)

        self.spin_board_thresh = QDoubleSpinBox()
        self.spin_board_thresh.setRange(8.0, 60.0)
        self.spin_board_thresh.setSingleStep(1.0)
        self.spin_board_thresh.setValue(board_thresh)
        form.addRow("Ngưỡng màu Bàn cờ:", self.spin_board_thresh)

        self.spin_tray_thresh = QDoubleSpinBox()
        self.spin_tray_thresh.setRange(8.0, 60.0)
        self.spin_tray_thresh.setSingleStep(1.0)
        self.spin_tray_thresh.setValue(tray_thresh)
        form.addRow("Ngưỡng màu Khay mảnh:", self.spin_tray_thresh)

        ctrl_layout.addWidget(params_group)

        btn_test = QPushButton("Kiểm tra nhận diện (Test Detect)")
        btn_test.clicked.connect(self._on_test_detect)
        ctrl_layout.addWidget(btn_test)

        self.preview_box = QTextEdit()
        self.preview_box.setReadOnly(True)
        self.preview_box.setFont(QFont("Consolas", 9))
        self.preview_box.setPlaceholderText("Bấm 'Kiểm tra nhận diện' để xem kết quả ma trận '.' / 'X'...")
        ctrl_layout.addWidget(self.preview_box, stretch=1)

        btn_row = QHBoxLayout()
        btn_cancel = QPushButton("Hủy")
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Lưu cấu hình")
        btn_save.setDefault(True)
        btn_save.clicked.connect(self.accept)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_save)
        ctrl_layout.addLayout(btn_row)

        root = QHBoxLayout(self)
        root.addWidget(self.canvas, stretch=1)
        root.addWidget(controls)

    def build_profile(self) -> CalibrationProfile:
        container = Rect(0, 0, self._img_w, self._img_h)
        return CalibrationProfile(
            window_title_pattern=self._window_title_pattern,
            board_norm=self.canvas.board_rect.to_normalized(container),
            tray_norm=self.canvas.tray_rect.to_normalized(container),
            tray_cell_ratio=float(self.spin_ratio.value()),
            board_threshold_lab=float(self.spin_board_thresh.value()),
            tray_threshold_lab=float(self.spin_tray_thresh.value()),
        )

    def _on_auto_detect(self) -> None:
        board_rect, tray_rect, ratio = auto_detect_layout(self._bgr_img)
        self.canvas.set_rects(board_rect, tray_rect)
        self.spin_ratio.setValue(ratio)
        self._on_test_detect()

    def _on_test_detect(self) -> None:
        profile = self.build_profile()
        detector = VisionDetector(profile)
        result = detector.detect_state(self._bgr_img)
        self.canvas.set_test_result(result)

        lines = [
            f"Ô trống: {result.board_result.board.empty_count}/64",
            *result.board_result.board.to_lines(),
            "",
            f"Ước lượng ô khay: {result.estimated_tray_unit_px:.1f} px",
        ]
        for slot in result.slot_results:
            if slot.piece is None:
                label = "Chưa đọc được hình dạng" if slot.bbox_in_slot is not None else "Trống"
                lines.append(f"Slot {slot.slot_index + 1}: ({label})")
            else:
                lines.append(
                    f"Slot {slot.slot_index + 1} ({slot.piece.height}x{slot.piece.width}, "
                    f"tin cậy {slot.confidence * 100:.0f}%):"
                )
                lines.extend("  " + ln for ln in slot.piece.to_lines())

        self.preview_box.setPlainText("\n".join(lines))

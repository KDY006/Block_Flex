"""Transparent click-through PyQt6 screen overlay for 3uTools."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen, QBrush
from PyQt6.QtWidgets import QWidget
import win32api
import win32con

from block_blast.models import BOARD_SIZE, TurnPlan
from block_blast.vision.calibration import Rect
from block_blast.vision.capture import exclude_window_from_capture
from block_blast.vision.detector import VisionDetectionResult

# Distinct high-contrast colors for Steps 1, 2, 3
STEP_COLORS: tuple[QColor, ...] = (
    QColor(34, 197, 94),   # Step 1: Emerald Green
    QColor(245, 158, 11),  # Step 2: Amber Orange
    QColor(6, 182, 212),   # Step 3: Cyan Blue
)


def physical_rect_to_qt_rect(phys_rect: Rect) -> tuple[QRect, float]:
    """Convert physical screen coordinates to Qt logical QRect and DPR."""
    cx = phys_rect.x + phys_rect.width // 2
    cy = phys_rect.y + phys_rect.height // 2

    target_screen = QGuiApplication.primaryScreen()
    mon_phys_x = 0
    mon_phys_y = 0

    try:
        hmon = win32api.MonitorFromPoint((cx, cy), win32con.MONITOR_DEFAULTTONEAREST)
        mon_info = win32api.GetMonitorInfo(hmon)
        mon_left, mon_top, _, _ = mon_info["Monitor"]
        mon_device = mon_info.get("Device", "")
        mon_phys_x = mon_left
        mon_phys_y = mon_top
        for screen in QGuiApplication.screens():
            if screen.name() == mon_device:
                target_screen = screen
                break
    except Exception:
        pass

    if target_screen is None:
        return QRect(phys_rect.x, phys_rect.y, phys_rect.width, phys_rect.height), 1.0

    dpr = float(target_screen.devicePixelRatio() or 1.0)
    sg = target_screen.geometry()
    qt_x = sg.x() + int(round((phys_rect.x - mon_phys_x) / dpr))
    qt_y = sg.y() + int(round((phys_rect.y - mon_phys_y) / dpr))
    qt_w = max(1, int(round(phys_rect.width / dpr)))
    qt_h = max(1, int(round(phys_rect.height / dpr)))
    return QRect(qt_x, qt_y, qt_w, qt_h), dpr


class OverlayWindow(QWidget):
    """Click-through transparent overlay drawn on top of the mirrored iPhone game."""

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._container_phys: Rect | None = None
        self._dpr: float = 1.0
        self._detection: VisionDetectionResult | None = None
        self._plan: TurnPlan | None = None
        self._active_step_filter: int | None = None  # None = show all steps; 0/1/2 = single step
        self._capture_excluded = False

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        if not self._capture_excluded:
            self._capture_excluded = exclude_window_from_capture(int(self.winId()))

    def clear_hints(self) -> None:
        self._plan = None
        self._detection = None
        self._active_step_filter = None
        self.update()

    def set_solution(
        self,
        container_phys: Rect,
        detection: VisionDetectionResult,
        plan: TurnPlan,
        active_step_filter: int | None = None,
    ) -> None:
        """Bind overlay geometry to `container_phys` and display `plan`."""
        self._container_phys = container_phys
        self._detection = detection
        self._plan = plan
        self._active_step_filter = active_step_filter

        qt_rect, dpr = physical_rect_to_qt_rect(container_phys)
        self._dpr = dpr
        self.setGeometry(qt_rect)
        self.show()
        self.raise_()
        if not self._capture_excluded:
            self._capture_excluded = exclude_window_from_capture(int(self.winId()))
        self.update()

    def cycle_step_filter(self) -> int | None:
        """Cycle between showing all steps (`None`) and individual steps `0, 1, ...`."""
        if self._plan is None or not self._plan.steps:
            self._active_step_filter = None
            return None

        if self._active_step_filter is None:
            self._active_step_filter = 0
        elif self._active_step_filter + 1 < len(self._plan.steps):
            self._active_step_filter += 1
        else:
            self._active_step_filter = None
        self.update()
        return self._active_step_filter

    @property
    def active_step_filter(self) -> int | None:
        return self._active_step_filter

    def _to_local_rect(self, phys_rect: Rect) -> QRectF:
        assert self._container_phys is not None
        dpr = self._dpr or 1.0
        return QRectF(
            (phys_rect.x - self._container_phys.x) / dpr,
            (phys_rect.y - self._container_phys.y) / dpr,
            phys_rect.width / dpr,
            phys_rect.height / dpr,
        )

    def paintEvent(self, event) -> None:  # type: ignore[override]
        if (
            self._container_phys is None
            or self._detection is None
            or self._plan is None
        ):
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        board_qrect = self._to_local_rect(self._detection.board_rect)
        tray_qrect = self._to_local_rect(self._detection.tray_rect)
        cell_w = board_qrect.width() / BOARD_SIZE
        cell_h = board_qrect.height() / BOARD_SIZE

        # Subtle alignment frame around board & tray
        frame_pen = QPen(QColor(255, 255, 255, 90), 1.5, Qt.PenStyle.DashLine)
        painter.setPen(frame_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(board_qrect)
        painter.drawRect(tray_qrect)

        # Map original piece_index in `plan` back to tray slot index (handling partial turns!)
        non_empty_slots = [s for s in self._detection.slot_results if s.piece is not None]

        # Determine which steps to display
        steps_to_draw = (
            [self._plan.steps[self._active_step_filter]]
            if self._active_step_filter is not None
            and self._active_step_filter < len(self._plan.steps)
            else list(self._plan.steps)
        )

        # Draw in reverse order when showing all steps so Step 1 sits crispest on top
        draw_sequence = list(reversed(steps_to_draw))

        for step in draw_sequence:
            step_idx = step.step_number - 1
            color = STEP_COLORS[step_idx % len(STEP_COLORS)]
            is_single_view = self._active_step_filter is not None
            fill_alpha = 95 if (step_idx == 0 or is_single_view) else 52

            # 1. Highlight cleared rows / cols subtly
            if step.placement.lines_cleared > 0 and (step_idx == 0 or is_single_view):
                clear_fill = QColor(color.red(), color.green(), color.blue(), 32)
                clear_pen = QPen(QColor(color.red(), color.green(), color.blue(), 140), 1.5, Qt.PenStyle.DotLine)
                painter.setBrush(QBrush(clear_fill))
                painter.setPen(clear_pen)
                for r in step.placement.cleared_rows:
                    painter.drawRect(
                        QRectF(board_qrect.x(), board_qrect.y() + r * cell_h, board_qrect.width(), cell_h)
                    )
                for c in step.placement.cleared_cols:
                    painter.drawRect(
                        QRectF(board_qrect.x() + c * cell_w, board_qrect.y(), cell_w, board_qrect.height())
                    )

            # 2. Draw piece cells on the 8x8 board
            inset = max(1.5, min(cell_w, cell_h) * 0.08)
            cell_rects: list[QRectF] = []
            for dr, dc in step.piece.cells:
                rr = step.row + dr
                cc = step.col + dc
                rect = QRectF(
                    board_qrect.x() + cc * cell_w + inset,
                    board_qrect.y() + rr * cell_h + inset,
                    cell_w - 2 * inset,
                    cell_h - 2 * inset,
                )
                cell_rects.append(rect)

            painter.setBrush(QBrush(QColor(color.red(), color.green(), color.blue(), fill_alpha)))
            pen_style = Qt.PenStyle.SolidLine if (step_idx == 0 or is_single_view) else Qt.PenStyle.DashLine
            painter.setPen(QPen(color, 2.8 if (step_idx == 0 or is_single_view) else 2.2, pen_style))
            for cr in cell_rects:
                painter.drawRoundedRect(cr, 4.0, 4.0)

            # Number badge on first cell of placed piece
            if cell_rects:
                anchor = cell_rects[0]
                badge_r = max(9.0, min(cell_w, cell_h) * 0.28)
                badge_center = QPointF(anchor.x() + badge_r + 2, anchor.y() + badge_r + 2)
                painter.setBrush(QBrush(color))
                painter.setPen(QPen(QColor(15, 23, 42), 1.5))
                painter.drawEllipse(badge_center, badge_r, badge_r)

                font = QFont("Segoe UI", max(8, int(badge_r * 0.9)), QFont.Weight.Bold)
                painter.setFont(font)
                painter.setPen(QPen(QColor(15, 23, 42)))
                painter.drawText(
                    QRectF(
                        badge_center.x() - badge_r,
                        badge_center.y() - badge_r,
                        badge_r * 2,
                        badge_r * 2,
                    ),
                    Qt.AlignmentFlag.AlignCenter,
                    str(step.step_number),
                )

            # 3. Highlight matching source piece slot in the bottom tray
            if step.piece_index < len(non_empty_slots):
                slot_res = non_empty_slots[step.piece_index]
                slot_qrect = self._to_local_rect(slot_res.slot_rect)
                slot_box = slot_qrect.adjusted(3, 3, -3, -3)
                painter.setBrush(
                    QBrush(QColor(color.red(), color.green(), color.blue(), 28))
                )
                painter.setPen(QPen(color, 3.0, pen_style))
                painter.drawRoundedRect(slot_box, 8.0, 8.0)

                # Step badge on top of the tray slot
                pill_w = 54.0
                pill_h = 22.0
                pill_rect = QRectF(
                    slot_box.center().x() - pill_w / 2.0,
                    slot_box.top() - pill_h * 0.45,
                    pill_w,
                    pill_h,
                )
                painter.setBrush(QBrush(color))
                painter.setPen(QPen(QColor(15, 23, 42), 1.2))
                painter.drawRoundedRect(pill_rect, 10.0, 10.0)
                painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, f"Bước {step.step_number}")

        # 4. Status Banner directly above the 8x8 board
        if self._active_step_filter is not None:
            mode_text = f"Đang xem: Bước {self._active_step_filter + 1}/{len(self._plan.steps)} (F9 chuyển)"
        elif self._plan.is_complete:
            order_str = "→".join(str(s.piece_index + 1) for s in self._plan.steps)
            mode_text = (
                f"✓ {len(self._plan.steps)} mảnh ({order_str}) | "
                f"Ăn {self._plan.total_lines_cleared} đường | {self._plan.elapsed_ms:.0f}ms"
            )
        else:
            mode_text = f"⚠ GAME OVER: Đặt tối đa {len(self._plan.steps)}/{len(self._plan.pieces)} mảnh"

        banner_h = 24.0
        banner_rect = QRectF(
            board_qrect.x(),
            max(2.0, board_qrect.y() - banner_h - 4.0),
            board_qrect.width(),
            banner_h,
        )
        painter.setBrush(QBrush(QColor(15, 23, 42, 215)))
        painter.setPen(QPen(QColor(148, 163, 184, 180), 1.2))
        painter.drawRoundedRect(banner_rect, 6.0, 6.0)
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.setPen(QPen(QColor(248, 250, 252)))
        painter.drawText(banner_rect, Qt.AlignmentFlag.AlignCenter, mode_text)

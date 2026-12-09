"""Main control panel, global hotkeys, and real-time 3uTools workflow."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PyQt6.QtCore import QAbstractNativeEventFilter, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
import win32con

from block_blast.app.calibration_dialog import CalibrationDialog
from block_blast.app.overlay import OverlayWindow
from block_blast.models import BOARD_SIZE, Board, TurnPlan
from block_blast.solver import HeuristicSolver, MCTSSolver, Solver
from block_blast.vision.calibration import (
    DEFAULT_CALIBRATION_PATH,
    CalibrationProfile,
    Rect,
)
from block_blast.vision.capture import (
    WindowInfo,
    capture_window,
    enable_dpi_awareness,
    find_window,
    get_window_rect,
    list_candidate_windows,
)
from block_blast.vision.detector import (
    BoardDetectionResult,
    SlotDetectionResult,
    VisionDetectionResult,
    VisionDetector,
    auto_detect_layout,
)

_HOTKEY_SOLVE_ID = 1001
_HOTKEY_STEP_ID = 1002
_HOTKEY_TOGGLE_ID = 1003


class _HotkeyBridge(QObject):
    solve_triggered = pyqtSignal()
    step_triggered = pyqtSignal()
    toggle_triggered = pyqtSignal()


class _Win32HotkeyFilter(QAbstractNativeEventFilter):
    """Receives Windows WM_HOTKEY events regardless of which window has focus."""

    def __init__(self, bridge: _HotkeyBridge) -> None:
        super().__init__()
        self._bridge = bridge

    def nativeEventFilter(self, event_type, message):  # type: ignore[override]
        if event_type == b"windows_generic_MSG" and message is not None:
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if msg.message == win32con.WM_HOTKEY:
                hk_id = int(msg.wParam)
                if hk_id == _HOTKEY_SOLVE_ID:
                    self._bridge.solve_triggered.emit()
                elif hk_id == _HOTKEY_STEP_ID:
                    self._bridge.step_triggered.emit()
                elif hk_id == _HOTKEY_TOGGLE_ID:
                    self._bridge.toggle_triggered.emit()
        return False, 0


class MainControlWindow(QMainWindow):
    """Floating control window orchestrating 3uTools capture, OpenCV, Solver, and Overlay."""

    def __init__(
        self,
        calibration_path: Path = DEFAULT_CALIBRATION_PATH,
        register_hotkeys: bool = True,
    ) -> None:
        super().__init__()
        enable_dpi_awareness()
        self.setWindowTitle("Block Blast Assistant (iPhone + 3uTools)")
        self.setMinimumWidth(420)
        self.resize(440, 740)

        self._calibration_path = Path(calibration_path)
        self._profile: CalibrationProfile | None = None
        if self._calibration_path.is_file():
            try:
                self._profile = CalibrationProfile.load(self._calibration_path)
            except Exception:
                self._profile = None

        self._overlay = OverlayWindow()
        self._windows: list[WindowInfo] = []
        self._active_hwnd: int | None = None
        self._last_container_rect: Rect | None = None
        self._last_detection: VisionDetectionResult | None = None
        self._last_plan: TurnPlan | None = None
        self._last_test_image: np.ndarray | None = None
        self._overlay_visible = True
        self._is_solving = False

        self._track_timer = QTimer(self)
        self._track_timer.setInterval(400)
        self._track_timer.timeout.connect(self._sync_overlay_to_window)
        self._track_timer.start()

        self._hotkey_bridge = _HotkeyBridge()
        self._hotkey_bridge.solve_triggered.connect(self.on_solve_clicked)
        self._hotkey_bridge.step_triggered.connect(self.on_cycle_step)
        self._hotkey_bridge.toggle_triggered.connect(self.on_toggle_overlay)
        self._native_filter: _Win32HotkeyFilter | None = None
        self._hotkeys_registered = False

        self._build_ui()
        self._apply_dark_theme()
        self.refresh_windows()

        if register_hotkeys:
            self._register_global_hotkeys()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSpacing(10)

        # 1. Target 3uTools Window Section
        win_group = QGroupBox("1. Cửa sổ 3uTools / iPhone Mirror")
        win_layout = QVBoxLayout(win_group)

        row_win = QHBoxLayout()
        self.combo_windows = QComboBox()
        row_win.addWidget(self.combo_windows, stretch=1)
        self.btn_refresh = QPushButton("Làm mới")
        self.btn_refresh.clicked.connect(self.refresh_windows)
        row_win.addWidget(self.btn_refresh)
        win_layout.addLayout(row_win)

        row_cal = QHBoxLayout()
        self.btn_calibrate = QPushButton("Hiệu chỉnh khung (Calibrate)")
        self.btn_calibrate.clicked.connect(self.on_calibrate_clicked)
        row_cal.addWidget(self.btn_calibrate)

        self.btn_load_image = QPushButton("Mở ảnh test...")
        self.btn_load_image.clicked.connect(self.on_load_test_image)
        row_cal.addWidget(self.btn_load_image)

        self.btn_export_txt = QPushButton("Lưu .txt")
        self.btn_export_txt.clicked.connect(self.on_export_txt)
        row_cal.addWidget(self.btn_export_txt)
        win_layout.addLayout(row_cal)

        self.lbl_calibration = QLabel()
        self._update_calibration_label()
        win_layout.addWidget(self.lbl_calibration)
        layout.addWidget(win_group)

        # 2. Solver & Hotkey Controls
        solve_group = QGroupBox("2. Giải thế cờ & Lớp phủ (Overlay)")
        solve_layout = QVBoxLayout(solve_group)

        row_alg = QHBoxLayout()
        row_alg.addWidget(QLabel("Thuật toán:"))
        self.combo_solver = QComboBox()
        self.combo_solver.addItem("Heuristic (Nhanh < 0.1s)", "heuristic")
        self.combo_solver.addItem("MCTS (Mô phỏng 6 lượt ~1.2s)", "mcts")
        row_alg.addWidget(self.combo_solver, stretch=1)

        self.chk_on_top = QCheckBox("Luôn nổi")
        self.chk_on_top.setChecked(True)
        self.chk_on_top.toggled.connect(self._on_always_on_top_toggled)
        row_alg.addWidget(self.chk_on_top)
        solve_layout.addLayout(row_alg)

        self.btn_solve = QPushButton("CHỤP & GIẢI NGAY (F8)")
        self.btn_solve.setMinimumHeight(42)
        self.btn_solve.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        self.btn_solve.clicked.connect(self.on_solve_clicked)
        solve_layout.addWidget(self.btn_solve)

        row_overlay_btns = QHBoxLayout()
        self.btn_step = QPushButton("Chuyển Bước (F9)")
        self.btn_step.clicked.connect(self.on_cycle_step)
        row_overlay_btns.addWidget(self.btn_step)

        self.btn_toggle_overlay = QPushButton("Ẩn/Hiện Overlay (F10)")
        self.btn_toggle_overlay.clicked.connect(self.on_toggle_overlay)
        row_overlay_btns.addWidget(self.btn_toggle_overlay)
        solve_layout.addLayout(row_overlay_btns)

        self.lbl_status = QLabel("Sẵn sàng. Mở game trên iPhone qua 3uTools rồi nhấn F8.")
        self.lbl_status.setWordWrap(True)
        solve_layout.addWidget(self.lbl_status)
        layout.addWidget(solve_group)

        # 3. Interactive 8x8 Verification Grid (Click cell to fix misreads)
        grid_group = QGroupBox("3. Kiểm tra nhanh bàn cờ 8x8 (Bấm vào ô để sửa . ↔ X)")
        grid_v = QVBoxLayout(grid_group)
        grid_widget = QWidget()
        grid_layout = QGridLayout(grid_widget)
        grid_layout.setSpacing(2)
        grid_layout.setContentsMargins(2, 2, 2, 2)
        self._cell_buttons: list[list[QPushButton]] = []
        for r in range(BOARD_SIZE):
            row_btns: list[QPushButton] = []
            for c in range(BOARD_SIZE):
                btn = QPushButton(".")
                btn.setFixedSize(28, 28)
                btn.setCheckable(True)
                btn.clicked.connect(lambda checked, rr=r, cc=c: self._on_cell_toggled(rr, cc, checked))
                grid_layout.addWidget(btn, r, c)
                row_btns.append(btn)
            self._cell_buttons.append(row_btns)
        grid_v.addWidget(grid_widget, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(grid_group)

        # 4. Step-by-step Text Summary
        out_group = QGroupBox("4. Chi tiết nước đi & 3 mảnh nhận diện")
        out_v = QVBoxLayout(out_group)
        self.txt_output = QTextEdit()
        self.txt_output.setReadOnly(True)
        self.txt_output.setFont(QFont("Consolas", 9))
        out_v.addWidget(self.txt_output)
        layout.addWidget(out_group, stretch=1)

        self._on_always_on_top_toggled(True, reshow=False)

    def _apply_dark_theme(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget { background-color: #0f172a; color: #e2e8f0; }
            QGroupBox {
                border: 1px solid #334155; border-radius: 6px;
                margin-top: 8px; padding-top: 8px; font-weight: bold;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #38bdf8; }
            QPushButton {
                background-color: #1e293b; border: 1px solid #475569;
                border-radius: 5px; padding: 5px 10px; color: #f8fafc;
            }
            QPushButton:hover { background-color: #334155; }
            QPushButton#solve_btn { background-color: #16a34a; border-color: #22c55e; }
            QComboBox, QTextEdit {
                background-color: #1e293b; border: 1px solid #475569;
                border-radius: 4px; padding: 4px; color: #f8fafc;
            }
            """
        )
        self.btn_solve.setObjectName("solve_btn")
        self.btn_solve.setStyleSheet(
            "QPushButton { background-color: #16a34a; border: 1px solid #22c55e; border-radius: 6px; color: #ffffff; }"
            "QPushButton:hover { background-color: #15803d; }"
        )
        self._refresh_mini_grid_styles()

    def _refresh_mini_grid_styles(self) -> None:
        for row_btns in self._cell_buttons:
            for btn in row_btns:
                if btn.isChecked():
                    btn.setText("X")
                    btn.setStyleSheet(
                        "background-color: #3b82f6; color: #ffffff; font-weight: bold; border: 1px solid #60a5fa;"
                    )
                else:
                    btn.setText(".")
                    btn.setStyleSheet(
                        "background-color: #1e293b; color: #64748b; border: 1px solid #334155;"
                    )

    def _on_always_on_top_toggled(self, checked: bool, reshow: bool = True) -> None:
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, checked)
        if reshow or was_visible:
            self.show()

    def _register_global_hotkeys(self) -> None:
        app = QApplication.instance()
        if app is None:
            return
        try:
            self._native_filter = _Win32HotkeyFilter(self._hotkey_bridge)
            app.installNativeEventFilter(self._native_filter)
            user32 = ctypes.windll.user32
            ok1 = user32.RegisterHotKey(None, _HOTKEY_SOLVE_ID, 0, win32con.VK_F8)
            ok2 = user32.RegisterHotKey(None, _HOTKEY_STEP_ID, 0, win32con.VK_F9)
            ok3 = user32.RegisterHotKey(None, _HOTKEY_TOGGLE_ID, 0, win32con.VK_F10)
            self._hotkeys_registered = bool(ok1 or ok2 or ok3)
        except Exception:
            self._hotkeys_registered = False

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._track_timer.stop()
        if self._hotkeys_registered:
            try:
                user32 = ctypes.windll.user32
                for hk_id in (_HOTKEY_SOLVE_ID, _HOTKEY_STEP_ID, _HOTKEY_TOGGLE_ID):
                    user32.UnregisterHotKey(None, hk_id)
            except Exception:
                pass
        app = QApplication.instance()
        if app is not None and self._native_filter is not None:
            app.removeNativeEventFilter(self._native_filter)
        self._overlay.close()
        super().closeEvent(event)

    def _update_calibration_label(self) -> None:
        if self._profile is None:
            self.lbl_calibration.setText(
                "Chưa hiệu chỉnh khung (sẽ tự động tìm hoặc mở hộp thoại hiệu chỉnh)."
            )
            self.lbl_calibration.setStyleSheet("color: #fbbf24;")
        else:
            self.lbl_calibration.setText(
                f"Đã tải cấu hình: {self._calibration_path.name} "
                f"(Tỉ lệ khay {self._profile.tray_cell_ratio:.2f})"
            )
            self.lbl_calibration.setStyleSheet("color: #4ade80;")

    def refresh_windows(self) -> None:
        prev_hwnd = self.combo_windows.currentData()
        self._windows = list_candidate_windows()
        self.combo_windows.clear()
        for win in self._windows:
            self.combo_windows.addItem(win.display_label, win.hwnd)

        if prev_hwnd is not None:
            idx = self.combo_windows.findData(prev_hwnd)
            if idx >= 0:
                self.combo_windows.setCurrentIndex(idx)
                return

        if self._profile is not None and self._profile.window_title_pattern:
            matched = find_window(title_pattern=self._profile.window_title_pattern)
            if matched is not None:
                idx = self.combo_windows.findData(matched.hwnd)
                if idx >= 0:
                    self.combo_windows.setCurrentIndex(idx)

    def _capture_selected_window(self) -> tuple[np.ndarray, Rect, str]:
        hwnd = self.combo_windows.currentData()
        if hwnd is None:
            raise RuntimeError("Không có cửa sổ nào được chọn. Hãy mở 3uTools trước rồi bấm Làm mới.")

        # Capture the mirror without the previous suggestion or status banner.
        was_visible = self._overlay.isVisible()
        if was_visible:
            self._overlay.hide()
            QApplication.processEvents()
            time.sleep(0.05)

        try:
            img, rect = capture_window(int(hwnd))
        finally:
            if was_visible and self._overlay_visible:
                self._overlay.show()

        win_title = self.combo_windows.currentText()
        return img, rect, win_title

    def on_calibrate_clicked(self) -> None:
        if self._last_test_image is not None and self.combo_windows.currentData() is None:
            img = self._last_test_image
            win_title = "TestImage"
        else:
            try:
                img, _, win_title = self._capture_selected_window()
            except Exception as exc:
                if self._last_test_image is not None:
                    img = self._last_test_image
                    win_title = "TestImage"
                else:
                    QMessageBox.warning(self, "Không chụp được cửa sổ", str(exc))
                    return

        dlg = CalibrationDialog(
            bgr_img=img,
            existing_profile=self._profile,
            window_title_pattern=win_title.replace("[Mirror] ", "").split(" (")[0],
            parent=self,
        )
        if dlg.exec():
            self._profile = dlg.build_profile()
            self._profile.save(self._calibration_path)
            self._update_calibration_label()
            self.lbl_status.setText("Đã lưu cấu hình hiệu chỉnh! Nhấn F8 để giải ngay.")

    def on_load_test_image(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Chọn ảnh chụp màn hình Block Blast",
            "",
            "Images (*.png *.jpg *.jpeg *.bmp)",
        )
        if not path_str:
            return
        img = cv2.imread(path_str)
        if img is None:
            QMessageBox.warning(self, "Lỗi mở ảnh", f"Không đọc được file ảnh: {path_str}")
            return
        self._active_hwnd = None
        self._last_test_image = img
        self._overlay.clear_hints()
        self._overlay.hide()
        self._run_pipeline_on_image(img, container_rect=None)

    def _build_solver(self) -> Solver:
        alg = self.combo_solver.currentData()
        if alg == "mcts":
            return MCTSSolver(num_simulations=100, time_limit_s=1.3, rollout_depth=6)
        return HeuristicSolver()

    def _sync_overlay_to_window(self) -> None:
        """Keep OverlayWindow aligned when the 3uTools window moves, resizes, or minimizes."""
        if (
            self._active_hwnd is None
            or not self._overlay_visible
            or self._last_plan is None
            or self._last_detection is None
            or self._profile is None
        ):
            return

        new_rect = get_window_rect(self._active_hwnd)
        if new_rect is None:
            if self._overlay.isVisible():
                self._overlay.hide()
            return

        if new_rect == self._last_container_rect:
            if not self._overlay.isVisible():
                self._overlay.show()
            return

        board_rect, tray_rect = self._profile.resolve_rects(new_rect)
        slot_w = tray_rect.width / 3.0
        updated_slots = tuple(
            SlotDetectionResult(
                slot_index=s.slot_index,
                slot_rect=Rect(
                    tray_rect.x + int(round(s.slot_index * slot_w)),
                    tray_rect.y,
                    int(round((s.slot_index + 1) * slot_w)) - int(round(s.slot_index * slot_w)),
                    tray_rect.height,
                ),
                piece=s.piece,
                bbox_in_slot=s.bbox_in_slot,
                confidence=s.confidence,
                bg_lab=s.bg_lab,
            )
            for s in self._last_detection.slot_results
        )
        updated_det = VisionDetectionResult(
            board_result=BoardDetectionResult(
                board=self._last_detection.board_result.board,
                board_rect=board_rect,
                bg_lab=self._last_detection.board_result.bg_lab,
                delta_e_grid=self._last_detection.board_result.delta_e_grid,
                occupied_grid=self._last_detection.board_result.occupied_grid,
            ),
            slot_results=updated_slots,
            board_rect=board_rect,
            tray_rect=tray_rect,
            estimated_tray_unit_px=self._last_detection.estimated_tray_unit_px,
        )
        self._last_container_rect = new_rect
        self._last_detection = updated_det
        active_step = self._overlay.active_step_filter
        self._overlay.set_solution(
            new_rect, updated_det, self._last_plan, active_step_filter=active_step
        )

    def on_export_txt(self) -> None:
        if self._last_detection is None:
            QMessageBox.information(
                self, "Chưa có dữ liệu", "Hãy chụp & giải (F8) hoặc mở ảnh test trước khi xuất .txt."
            )
            return
        state = self._last_detection.to_game_state()
        if state is None:
            QMessageBox.warning(self, "Thiếu mảnh gạch", "Chưa nhận diện đủ dữ liệu khay mảnh để xuất.")
            return

        path_str, _ = QFileDialog.getSaveFileName(
            self,
            "Lưu thế cờ ra file .txt",
            "captured_state.txt",
            "Text Files (*.txt)",
        )
        if not path_str:
            return
        chunks = ["\n".join(state.board.to_lines())]
        for p in state.pieces:
            chunks.append("\n".join(p.to_lines()))
        Path(path_str).write_text("\n\n".join(chunks) + "\n", encoding="utf-8")
        self.lbl_status.setText(f"Đã xuất thế cờ ra {Path(path_str).name}")

    def on_solve_clicked(self) -> None:
        if self._is_solving:
            return
        self._is_solving = True
        self._last_plan = None
        self._last_detection = None
        self._overlay.clear_hints()
        self.txt_output.clear()
        try:
            try:
                img, win_rect, win_title = self._capture_selected_window()
                hwnd_val = self.combo_windows.currentData()
                self._active_hwnd = int(hwnd_val) if hwnd_val is not None else None
            except Exception as exc:
                if self._last_test_image is not None:
                    self._active_hwnd = None
                    self._run_pipeline_on_image(self._last_test_image, container_rect=None)
                    return
                self.lbl_status.setText(f"Lỗi chụp màn hình: {exc}")
                return

            if self._profile is None:
                b_rect, t_rect, ratio = auto_detect_layout(img)
                container = Rect(0, 0, img.shape[1], img.shape[0])
                auto_profile = CalibrationProfile(
                    window_title_pattern=win_title.replace("[Mirror] ", "").split(" (")[0],
                    board_norm=b_rect.to_normalized(container),
                    tray_norm=t_rect.to_normalized(container),
                    tray_cell_ratio=ratio,
                )
                dlg = CalibrationDialog(
                    bgr_img=img,
                    existing_profile=auto_profile,
                    window_title_pattern=auto_profile.window_title_pattern,
                    parent=self,
                )
                if not dlg.exec():
                    self.lbl_status.setText("Đã hủy hiệu chỉnh lần đầu.")
                    return
                self._profile = dlg.build_profile()
                self._profile.save(self._calibration_path)
                self._update_calibration_label()

            self._run_pipeline_on_image(img, container_rect=win_rect)
        finally:
            self._is_solving = False

    def _run_pipeline_on_image(
        self, bgr_img: np.ndarray, container_rect: Rect | None
    ) -> None:
        if self._profile is None:
            b_rect, t_rect, ratio = auto_detect_layout(bgr_img)
            container = Rect(0, 0, bgr_img.shape[1], bgr_img.shape[0])
            self._profile = CalibrationProfile(
                board_norm=b_rect.to_normalized(container),
                tray_norm=t_rect.to_normalized(container),
                tray_cell_ratio=ratio,
            )
            self._update_calibration_label()

        detector = VisionDetector(self._profile)
        detection = detector.detect_state(bgr_img, container_rect=container_rect)
        self._last_container_rect = container_rect
        self._last_detection = detection

        self._sync_mini_grid(detection.board_result.board)
        self._solve_from_detection(detection)

    def _sync_mini_grid(self, board: Board) -> None:
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                btn = self._cell_buttons[r][c]
                btn.blockSignals(True)
                btn.setChecked(board.is_occupied(r, c))
                btn.blockSignals(False)
        self._refresh_mini_grid_styles()

    def _read_mini_grid_board(self) -> Board:
        lines: list[str] = []
        for r in range(BOARD_SIZE):
            row_str = "".join("X" if self._cell_buttons[r][c].isChecked() else "." for c in range(BOARD_SIZE))
            lines.append(row_str)
        return Board.from_lines(lines)

    def _on_cell_toggled(self, row: int, col: int, checked: bool) -> None:
        _ = (row, col, checked)
        self._refresh_mini_grid_styles()
        if self._last_detection is None:
            return
        edited_board = self._read_mini_grid_board()
        updated_board_res = BoardDetectionResult(
            board=edited_board,
            board_rect=self._last_detection.board_result.board_rect,
            bg_lab=self._last_detection.board_result.bg_lab,
            delta_e_grid=self._last_detection.board_result.delta_e_grid,
            occupied_grid=tuple(
                tuple(edited_board.is_occupied(r, c) for c in range(BOARD_SIZE))
                for r in range(BOARD_SIZE)
            ),
        )
        updated_det = VisionDetectionResult(
            board_result=updated_board_res,
            slot_results=self._last_detection.slot_results,
            board_rect=self._last_detection.board_rect,
            tray_rect=self._last_detection.tray_rect,
            estimated_tray_unit_px=self._last_detection.estimated_tray_unit_px,
        )
        self._last_detection = updated_det
        self._solve_from_detection(updated_det)

    def _solve_from_detection(self, detection: VisionDetectionResult) -> None:
        state = detection.to_game_state()
        if state is None:
            self._last_plan = None
            self._overlay.clear_hints()
            self._overlay.hide()
            if detection.unreadable_slots:
                slots = ", ".join(str(index + 1) for index in detection.unreadable_slots)
                status = f"Chưa đọc được hình dạng mảnh ở ô khay {slots}."
            else:
                status = "Không nhận diện được mảnh gạch nào trong khay."
            self.lbl_status.setText(status)
            self.txt_output.setPlainText(
                f"{status}\n"
                "Đợi hiệu ứng kết thúc rồi bấm F8. Nếu vẫn thiếu mảnh, kiểm tra khung và ngưỡng màu khay."
            )
            return

        solver = self._build_solver()
        self.lbl_status.setText(f"Đang giải bằng {solver.name}...")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        QApplication.processEvents()
        try:
            plan = solver.solve(state)
        finally:
            QApplication.restoreOverrideCursor()
        self._last_plan = plan

        if self._last_container_rect is not None:
            self._overlay_visible = True
            self._overlay.set_solution(self._last_container_rect, detection, plan)

        # Render concise summary in control window
        lines: list[str] = []
        if plan.is_complete:
            status = (
                "Đã cập nhật gợi ý lên Overlay! (F9: xem từng bước, F10: ẩn/hiện)"
                if self._last_container_rect is not None
                else "Đã giải xong ảnh test (chỉ hiển thị trong bảng kết quả)."
            )
            lines.append(
                f"✓ ĐẶT HẾT {len(plan.steps)}/{len(plan.pieces)} MẢNH | "
                f"Ăn {plan.total_lines_cleared} đường | {plan.elapsed_ms:.1f} ms"
            )
            for step in plan.steps:
                clear_info = (
                    f" (ăn {step.placement.lines_cleared} đường)"
                    if step.placement.lines_cleared > 0
                    else ""
                )
                lines.append(
                    f"  Bước {step.step_number}: {step.piece.name or f'Mảnh {step.piece_index + 1}'} "
                    f"-> (hàng {step.row + 1}, cột {step.col + 1}){clear_info}"
                )
        else:
            status = "Không có lời giải cho lượt hiện tại."
            lines.append(
                f"{status} Chỉ đặt được tối đa {len(plan.steps)}/{len(plan.pieces)} mảnh."
            )

        lines.append("")
        lines.append("Các mảnh nhận diện từ khay:")
        for s in detection.slot_results:
            if s.piece is None:
                lines.append(f"  Ô {s.slot_index + 1}: (Trống)")
            else:
                shape_inline = " / ".join(s.piece.to_lines())
                lines.append(
                    f"  Ô {s.slot_index + 1} ({s.confidence * 100:.0f}%): {shape_inline}"
                )

        self.txt_output.setPlainText("\n".join(lines))
        self.lbl_status.setText(status)

    def on_cycle_step(self) -> None:
        if self._last_plan is None or not self._last_plan.is_complete or self._last_container_rect is None:
            return
        if not self._overlay.isVisible():
            self._overlay_visible = True
            self._overlay.show()
        step_idx = self._overlay.cycle_step_filter()
        if step_idx is None:
            self.lbl_status.setText("Overlay: Đang hiện tất cả các bước.")
        else:
            self.lbl_status.setText(f"Overlay: Chỉ hiện Bước {step_idx + 1}.")

    def on_toggle_overlay(self) -> None:
        if self._last_container_rect is None or self._last_detection is None or self._last_plan is None:
            return
        if self._overlay.isVisible():
            self._overlay.hide()
            self._overlay_visible = False
            if self._last_plan.is_complete:
                self.lbl_status.setText("Overlay: Đã ẩn (nhấn F10 để hiện lại).")
        else:
            self._overlay_visible = True
            self._overlay.set_solution(self._last_container_rect, self._last_detection, self._last_plan)
            if self._last_plan.is_complete:
                self.lbl_status.setText("Overlay: Đang hiển thị.")


def run_app(calibration_path: str | Path = DEFAULT_CALIBRATION_PATH) -> int:
    """Launch the PyQt6 Block Blast Assistant GUI application."""
    enable_dpi_awareness()
    app = QApplication.instance() or QApplication(sys.argv)
    win = MainControlWindow(calibration_path=Path(calibration_path))
    win.show()
    return app.exec()

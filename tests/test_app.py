"""GUI smoke tests for PyQt6 OverlayWindow, CalibrationDialog, and MainControlWindow."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest
from PyQt6.QtWidgets import QApplication

from block_blast.app.calibration_dialog import CalibrationDialog
from block_blast.app.main_window import MainControlWindow
from block_blast.app.overlay import OverlayWindow, physical_rect_to_qt_rect
from block_blast.models import BOARD_SIZE, Board, Piece
from block_blast.parser import parse_file
from block_blast.solver import HeuristicSolver
from block_blast.vision.calibration import CalibrationProfile, Rect
from block_blast.vision.detector import VisionDetector


def _make_screenshot(
    board: Board,
    slot_pieces: tuple[Piece | None, Piece | None, Piece | None],
) -> tuple[np.ndarray, Rect, Rect]:
    w, h = 440, 900
    img = np.full((h, w, 3), (95, 45, 28), dtype=np.uint8)
    bs = 368
    bx, by = (w - bs) // 2, 190
    board_rect = Rect(bx, by, bs, bs)
    cv2.rectangle(img, (bx, by), (bx + bs, by + bs), (62, 32, 20), -1)
    cell_px = bs // BOARD_SIZE
    for r in range(BOARD_SIZE):
        for c in range(BOARD_SIZE):
            x0, y0 = bx + c * cell_px, by + r * cell_px
            col = (40, 180, 245) if board.is_occupied(r, c) else (75, 39, 25)
            cv2.rectangle(img, (x0 + 2, y0 + 2), (x0 + cell_px - 2, y0 + cell_px - 2), col, -1)
    tray_rect = Rect(bx - 10, by + bs + 32, bs + 20, 160)
    unit = cell_px // 2
    slot_w = tray_rect.width / 3.0
    for idx, piece in enumerate(slot_pieces):
        if piece is None:
            continue
        px0 = tray_rect.x + int((idx + 0.5) * slot_w) - (piece.width * unit) // 2
        py0 = tray_rect.y + 80 - (piece.height * unit) // 2
        for dr, dc in piece.cells:
            x0, y0 = px0 + dc * unit, py0 + dr * unit
            cv2.rectangle(img, (x0 + 1, y0 + 1), (x0 + unit - 1, y0 + unit - 1), (75, 210, 90), -1)
    return img, board_rect, tray_rect


_QAPP: QApplication | None = None


def _ensure_qapp() -> QApplication:
    global _QAPP
    inst = QApplication.instance()
    if inst is not None:
        _QAPP = inst  # type: ignore[assignment]
        return _QAPP
    _QAPP = QApplication([])
    return _QAPP


def test_overlay_window_renders_and_cycles_steps() -> None:
    _ensure_qapp()
    board = Board.from_lines(
        [
            "........",
            "........",
            "XXXX.XXX",
            "........",
            "........",
            "........",
            "........",
            "........",
        ]
    )
    pieces = (
        Piece.from_lines(["X"]),
        Piece.from_lines(["XX", "XX"]),
        Piece.from_lines(["XXX"]),
    )
    img, board_rect, tray_rect = _make_screenshot(board, pieces)
    container = Rect(0, 0, img.shape[1], img.shape[0])
    profile = CalibrationProfile(
        board_norm=board_rect.to_normalized(container),
        tray_norm=tray_rect.to_normalized(container),
    )
    screen_container = Rect(100, 80, img.shape[1], img.shape[0])
    det = VisionDetector(profile).detect_state(img, container_rect=screen_container)
    state = det.to_game_state()
    assert state is not None
    plan = HeuristicSolver().solve(state)

    overlay = OverlayWindow()
    overlay.set_solution(screen_container, det, plan)
    # Trigger paint offscreen
    pixmap = overlay.grab()
    assert pixmap.width() > 0 and pixmap.height() > 0

    assert overlay.cycle_step_filter() == 0
    assert overlay.cycle_step_filter() == 1
    assert overlay.cycle_step_filter() == 2
    assert overlay.cycle_step_filter() is None

    overlay.clear_hints()
    overlay.close()


def test_calibration_dialog_auto_detect_and_test_preview() -> None:
    _ensure_qapp()
    board = Board.empty()
    pieces = (
        Piece.from_lines(["XXX"]),
        Piece.from_lines(["XX", "XX"]),
        Piece.from_lines(["X", "X"]),
    )
    img, _, _ = _make_screenshot(board, pieces)
    dlg = CalibrationDialog(bgr_img=img)
    dlg._on_auto_detect()
    dlg._on_test_detect()
    profile = dlg.build_profile()
    assert 0.0 < profile.board_norm.width < 1.0
    assert "Slot 1" in dlg.preview_box.toPlainText()
    dlg.close()


def test_main_control_window_pipeline_and_cell_editing(tmp_path: Path) -> None:
    _ensure_qapp()
    board = Board.from_lines(
        [
            "........",
            "..XX....",
            "........",
            "........",
            "........",
            "........",
            "........",
            "........",
        ]
    )
    pieces = (
        Piece.from_lines(["XX"]),
        Piece.from_lines(["XX", "XX"]),
        Piece.from_lines(["XXX"]),
    )
    img, board_rect, tray_rect = _make_screenshot(board, pieces)
    container = Rect(0, 0, img.shape[1], img.shape[0])
    cal_path = tmp_path / "calibration.json"
    CalibrationProfile(
        board_norm=board_rect.to_normalized(container),
        tray_norm=tray_rect.to_normalized(container),
    ).save(cal_path)

    win = MainControlWindow(calibration_path=cal_path, register_hotkeys=False)
    win._run_pipeline_on_image(img, container_rect=None)

    assert "ĐẶT HẾT 3/3 MẢNH" in win.txt_output.toPlainText()
    assert win._cell_buttons[1][2].isChecked()
    assert not win._cell_buttons[0][0].isChecked()

    # Simulate user clicking cell (0, 0) to flip '.' -> 'X' and re-solve
    win._cell_buttons[0][0].setChecked(True)
    win._on_cell_toggled(0, 0, True)
    assert win._last_detection is not None
    assert win._last_detection.board_result.board.is_occupied(0, 0)

    qt_rect, dpr = physical_rect_to_qt_rect(Rect(50, 50, 400, 800))
    assert qt_rect.width() > 0 and dpr >= 1.0
    win.close()


def test_f8_recaptures_remaining_pieces_and_reports_no_solution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ensure_qapp()
    sample = parse_file(Path(__file__).resolve().parents[1] / "examples/sample_order_matters.txt")
    square, vertical, horizontal = sample.pieces
    before_turn = list(sample.board.to_lines())
    before_turn[1] = ".....XXX"
    img, board_rect, tray_rect = _make_screenshot(
        Board.from_lines(before_turn), (square, horizontal, vertical)
    )
    container = Rect(0, 0, img.shape[1], img.shape[0])
    screen_container = Rect(100, 80, container.width, container.height)
    cal_path = tmp_path / "calibration.json"
    CalibrationProfile(
        board_norm=board_rect.to_normalized(container),
        tray_norm=tray_rect.to_normalized(container),
    ).save(cal_path)

    win = MainControlWindow(calibration_path=cal_path, register_hotkeys=False)
    win.combo_windows.clear()
    win.combo_windows.addItem("Test mirror", 1)

    def capture_frame(hwnd: int) -> tuple[np.ndarray, Rect]:
        assert hwnd == 1
        assert not win._overlay.isVisible()
        return img, screen_container

    monkeypatch.setattr("block_blast.app.main_window.capture_window", capture_frame)
    try:
        win._hotkey_bridge.solve_triggered.emit()
        assert "ĐẶT HẾT 3/3" in win.txt_output.toPlainText()
        assert win._overlay.isVisible()
        win._overlay._capture_excluded = True

        board = Board.from_lines(before_turn).place(horizontal, 1, 0).board_after_clear
        assert board == sample.board
        img, _, _ = _make_screenshot(board, (square, None, vertical))
        win._hotkey_bridge.solve_triggered.emit()
        out = win.txt_output.toPlainText()
        assert "ĐẶT HẾT 2/2" in out
        assert "Bước 1: Mảnh 3 -> (hàng 2, cột 5) (ăn 3 đường)" in out
        assert "Bước 2: Mảnh 1" in out
        assert win._overlay.isVisible()

        board = board.place(vertical, 1, 4).board_after_clear
        img, _, _ = _make_screenshot(board, (square, None, None))
        win._hotkey_bridge.solve_triggered.emit()
        assert "ĐẶT HẾT 1/1 MẢNH | Ăn 0 đường" in win.txt_output.toPlainText()

        # A narrow mark can be segmented as foreground but cannot decode to a piece.
        cv2.rectangle(img, (345, 630), (347, 710), (75, 210, 90), -1)
        win._hotkey_bridge.solve_triggered.emit()
        assert "Chưa đọc được hình dạng mảnh ở ô khay 3" in win.lbl_status.text()
        assert not win._overlay.isVisible()

        checkerboard = Board.from_lines(["X.X.X.X.", ".X.X.X.X"] * 4)
        img, _, _ = _make_screenshot(checkerboard, (square, None, Piece.from_lines(["X"])))
        win._hotkey_bridge.solve_triggered.emit()
        assert "Không có lời giải" in win.lbl_status.text()
        assert "tối đa 1/2" in win.txt_output.toPlainText()
        assert "Bước 1:" not in win.txt_output.toPlainText()
        assert win._overlay.isVisible()
        assert win._last_plan is not None and win._last_detection is not None
        partial_step = win._last_plan.steps[0]
        board_area = win._overlay._to_local_rect(win._last_detection.board_rect)
        overlay_image = win._overlay.grab().toImage()
        dpr = overlay_image.devicePixelRatio()
        x = round((board_area.x() + (partial_step.col + 0.5) * board_area.width() / BOARD_SIZE) * dpr)
        y = round((board_area.y() + (partial_step.row + 0.5) * board_area.height() / BOARD_SIZE) * dpr)
        assert overlay_image.pixelColor(x, y).alpha() == 0
        win._hotkey_bridge.step_triggered.emit()
        assert win._overlay.active_step_filter is None
        assert "Không có lời giải" in win.lbl_status.text()

        img, _, _ = _make_screenshot(checkerboard, (None, None, None))
        win._hotkey_bridge.solve_triggered.emit()
        win._hotkey_bridge.toggle_triggered.emit()
        assert "Không nhận diện được mảnh" in win.lbl_status.text()
        assert not win._overlay.isVisible()
        assert win._last_plan is None
    finally:
        win.close()

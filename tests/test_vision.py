"""Unit and integration tests for OpenCV recognition and calibration."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from block_blast.models import BOARD_SIZE, Board, Piece
from block_blast.solver import HeuristicSolver
from block_blast.vision.calibration import CalibrationProfile, NormalizedRect, Rect
from block_blast.vision.detector import VisionDetector, auto_detect_layout


# Realistic vibrant BGR block colors (including dark blue close to navy bg!)
_BLOCK_COLORS_BGR = (
    (60, 75, 240),   # Red
    (40, 165, 250),  # Orange
    (50, 220, 245),  # Yellow
    (75, 200, 80),   # Green
    (235, 200, 45),  # Cyan
    (235, 115, 45),  # Bright Blue
    (210, 70, 175),  # Purple
)


def _draw_glossy_block(
    img: np.ndarray, x0: int, y0: int, size: int, bgr: tuple[int, int, int]
) -> None:
    pad = max(1, int(size * 0.06))
    bx0, by0 = x0 + pad, y0 + pad
    bx1, by1 = x0 + size - pad, y0 + size - pad
    if bx1 <= bx0 or by1 <= by0:
        return
    cv2.rectangle(img, (bx0, by0), (bx1, by1), bgr, thickness=-1)
    # 3D top/left glossy highlight + dark bottom/right bevel
    hi = tuple(min(255, int(c * 1.25 + 35)) for c in bgr)
    lo = tuple(max(0, int(c * 0.65)) for c in bgr)
    cv2.line(img, (bx0, by0), (bx1, by0), hi, max(1, size // 12))
    cv2.line(img, (bx0, by0), (bx0, by1), hi, max(1, size // 12))
    cv2.line(img, (bx0, by1), (bx1, by1), lo, max(1, size // 12))
    cv2.line(img, (bx1, by0), (bx1, by1), lo, max(1, size // 12))


def render_synthetic_3utools_screenshot(
    board: Board,
    slot_pieces: tuple[Piece | None, Piece | None, Piece | None],
    width: int = 440,
    height: int = 900,
    tray_ratio: float = 0.50,
) -> tuple[np.ndarray, Rect, Rect]:
    """Render a realistic 3uTools-style portrait Block Blast screenshot."""
    # Deep indigo Block Blast background (BGR)
    img = np.full((height, width, 3), (95, 45, 28), dtype=np.uint8)

    # Simulated 3uTools top bar + top score HUD
    cv2.rectangle(img, (0, 0), (width, 36), (48, 44, 40), thickness=-1)
    cv2.putText(img, "3uTools AirPlayer", (12, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (220, 220, 220), 1)
    cv2.putText(img, "12450", (width // 2 - 40, 120), cv2.FONT_HERSHEY_DUPLEX, 1.1, (255, 255, 255), 2)

    # 8x8 Board container
    board_size_px = 368  # 46 px per cell
    bx = (width - board_size_px) // 2
    by = 190
    board_rect = Rect(bx, by, board_size_px, board_size_px)

    # Darker navy board frame and grid lines
    cv2.rectangle(img, (bx - 8, by - 8), (bx + board_size_px + 8, by + board_size_px + 8), (55, 26, 16), -1)
    cv2.rectangle(img, (bx, by), (bx + board_size_px, by + board_size_px), (62, 32, 20), -1)

    cell_px = board_size_px // BOARD_SIZE
    for r in range(BOARD_SIZE):
        for c in range(BOARD_SIZE):
            cx0 = bx + c * cell_px
            cy0 = by + r * cell_px
            cv2.rectangle(
                img,
                (cx0 + 2, cy0 + 2),
                (cx0 + cell_px - 2, cy0 + cell_px - 2),
                (75, 39, 25),
                thickness=-1,
            )
            if board.is_occupied(r, c):
                color = _BLOCK_COLORS_BGR[(r * 3 + c) % len(_BLOCK_COLORS_BGR)]
                _draw_glossy_block(img, cx0, cy0, cell_px, color)

    # Bottom 3-piece tray
    ty = by + board_size_px + 32
    th = 160
    tray_rect = Rect(bx - 10, ty, board_size_px + 20, th)
    slot_w = tray_rect.width / 3.0
    unit_px = int(round(cell_px * tray_ratio))

    for slot_idx, piece in enumerate(slot_pieces):
        if piece is None:
            continue
        sx_center = tray_rect.x + int(round((slot_idx + 0.5) * slot_w))
        sy_center = tray_rect.y + th // 2
        pw = piece.width * unit_px
        ph = piece.height * unit_px
        px0 = sx_center - pw // 2
        py0 = sy_center - ph // 2
        color = _BLOCK_COLORS_BGR[(slot_idx * 2 + 1) % len(_BLOCK_COLORS_BGR)]
        for dr, dc in piece.cells:
            _draw_glossy_block(img, px0 + dc * unit_px, py0 + dr * unit_px, unit_px, color)

    return img, board_rect, tray_rect


def test_calibration_profile_roundtrip_and_negative_monitor_clamp(tmp_path: Path) -> None:
    container = Rect(-1920, 0, 440, 900)
    board = Rect(-1920 + 36, 190, 368, 368)
    tray = Rect(-1920 + 26, 590, 388, 160)

    profile = CalibrationProfile(
        window_title_pattern="3uTools",
        board_norm=board.to_normalized(container),
        tray_norm=tray.to_normalized(container),
        tray_cell_ratio=0.52,
        board_threshold_lab=21.5,
    )
    save_path = profile.save(tmp_path / "calibration.json")
    loaded = CalibrationProfile.load(save_path)

    res_board, res_tray = loaded.resolve_rects(container)
    assert res_board == board
    assert res_tray == tray
    assert loaded.tray_cell_ratio == 0.52


def test_detector_accurate_with_calibrated_rois_and_diagonal_pieces() -> None:
    board = Board.from_lines(
        [
            "XX......",
            "XX..XX..",
            "....XX..",
            "XXXX....",
            "........",
            "..XXX...",
            ".....XXX",
            "X......X",
        ]
    )
    p1 = Piece.from_lines(["X.", ".X"])         # 2x2 diagonal
    p2 = Piece.from_lines(["XXX", ".X."])       # T shape
    p3 = Piece.from_lines(["X", "X", "X", "X", "X"])  # 5x1 bar

    img, board_rect, tray_rect = render_synthetic_3utools_screenshot(board, (p1, p2, p3))
    container = Rect(0, 0, img.shape[1], img.shape[0])
    profile = CalibrationProfile(
        board_norm=board_rect.to_normalized(container),
        tray_norm=tray_rect.to_normalized(container),
        tray_cell_ratio=0.50,
    )
    det = VisionDetector(profile).detect_state(img)

    assert det.board_result.board == board
    assert det.pieces == (p1, p2, p3)

    state = det.to_game_state()
    assert state is not None
    plan = HeuristicSolver().solve(state)
    assert plan.is_complete


def test_detector_handles_partial_midturn_empty_slots() -> None:
    board = Board.empty()
    p_mid = Piece.from_lines(["XX", "XX"])
    img, board_rect, tray_rect = render_synthetic_3utools_screenshot(
        board, (None, p_mid, None)
    )
    container = Rect(0, 0, img.shape[1], img.shape[0])
    profile = CalibrationProfile(
        board_norm=board_rect.to_normalized(container),
        tray_norm=tray_rect.to_normalized(container),
    )
    det = VisionDetector(profile).detect_state(img)
    assert det.slot_results[0].piece is None
    assert det.slot_results[1].piece == p_mid
    assert det.slot_results[2].piece is None
    assert det.pieces == (p_mid,)


def test_auto_detect_layout_finds_board_and_tray_on_synthetic_3utools() -> None:
    board = Board.from_lines(
        [
            "........",
            ".XXX....",
            ".X.X....",
            "........",
            "....XXXX",
            "........",
            "XX......",
            "XX......",
        ]
    )
    p1 = Piece.from_lines(["XXX", "XXX", "XXX"])
    p2 = Piece.from_lines(["XXXX"])
    p3 = Piece.from_lines(["XX", "X."])

    img, true_board, _ = render_synthetic_3utools_screenshot(board, (p1, p2, p3))
    det_board, det_tray, ratio = auto_detect_layout(img)

    # Detected board should align tightly with true 8x8 board
    assert abs(det_board.x - true_board.x) <= 8
    assert abs(det_board.y - true_board.y) <= 8
    assert abs(det_board.width - true_board.width) <= 10
    assert det_tray.y >= det_board.bottom

    container = Rect(0, 0, img.shape[1], img.shape[0])
    profile = CalibrationProfile(
        board_norm=det_board.to_normalized(container),
        tray_norm=det_tray.to_normalized(container),
        tray_cell_ratio=ratio,
    )
    result = VisionDetector(profile).detect_state(img)
    assert result.board_result.board == board
    assert result.pieces == (p1, p2, p3)


def test_auto_detect_layout_wide_3utools_window_with_sidebar() -> None:
    board = Board.from_lines(
        [
            "XX......",
            "XX......",
            "....XXX.",
            "........",
            "..XX....",
            "..XX....",
            "........",
            "....XXXX",
        ]
    )
    p1 = Piece.from_lines(["XX", "XX"])
    p2 = Piece.from_lines(["XXX"])
    p3 = Piece.from_lines(["X", "X", "X"])

    phone_img, true_board, _ = render_synthetic_3utools_screenshot(board, (p1, p2, p3))
    # Embed portrait mirror into a wide 1100x900 3uTools desktop window with sidebar
    wide = np.full((900, 1100, 3), (235, 232, 228), dtype=np.uint8)
    # Sidebar text/lines on the left
    cv2.rectangle(wide, (0, 0), (260, 900), (245, 245, 245), -1)
    for y in range(80, 600, 48):
        cv2.rectangle(wide, (24, y), (220, y + 24), (200, 200, 200), -1)
    x_offset = 450
    wide[:, x_offset : x_offset + phone_img.shape[1]] = phone_img

    det_board, det_tray, ratio = auto_detect_layout(wide)
    expected_x = true_board.x + x_offset
    assert abs(det_board.x - expected_x) <= 10
    assert abs(det_board.y - true_board.y) <= 10
    assert abs(det_board.width - true_board.width) <= 12

    container = Rect(0, 0, wide.shape[1], wide.shape[0])
    profile = CalibrationProfile(
        board_norm=det_board.to_normalized(container),
        tray_norm=det_tray.to_normalized(container),
        tray_cell_ratio=ratio,
    )
    result = VisionDetector(profile).detect_state(wide)
    assert result.board_result.board == board
    assert result.pieces == (p1, p2, p3)


def test_detector_dark_blue_blocks_and_varied_tray_ratios() -> None:
    board = Board.from_lines(
        [
            "X.......",
            ".X......",
            "..X.....",
            "...X....",
            "........",
            "........",
            "........",
            "........",
        ]
    )
    p1 = Piece.from_lines(["XXX"])
    p2 = Piece.from_lines(["XX", "XX"])
    p3 = Piece.from_lines(["X"])

    for ratio in (0.40, 0.62):
        img, board_rect, tray_rect = render_synthetic_3utools_screenshot(
            board, (p1, p2, p3), tray_ratio=ratio
        )
        # Repaint cell (0, 0) as a dark-blue block close to the navy background
        cell_px = board_rect.width // BOARD_SIZE
        _draw_glossy_block(img, board_rect.x, board_rect.y, cell_px, (150, 75, 38))

        container = Rect(0, 0, img.shape[1], img.shape[0])
        profile = CalibrationProfile(
            board_norm=board_rect.to_normalized(container),
            tray_norm=tray_rect.to_normalized(container),
            tray_cell_ratio=0.50,  # Intentionally keep default 0.50 to test auto-refinement
        )
        det = VisionDetector(profile).detect_state(img)
        assert det.board_result.board == board
        assert det.pieces == (p1, p2, p3)

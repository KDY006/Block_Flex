"""OpenCV recognition of the 8x8 Block Blast board and 3-piece tray."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from block_blast.models import BOARD_SIZE, Board, GameState, Piece
from block_blast.pieces import STANDARD_PIECE_SPECS
from block_blast.vision.calibration import CalibrationProfile, Rect

_CATALOG_CELL_SETS: frozenset[tuple[tuple[int, int], ...]] = frozenset(
    spec.piece.cells for spec in STANDARD_PIECE_SPECS
)


@dataclass(frozen=True)
class BoardDetectionResult:
    """Result of classifying the 64 cells of the 8x8 board."""

    board: Board
    board_rect: Rect
    bg_lab: tuple[float, float, float]
    delta_e_grid: tuple[tuple[float, ...], ...]
    occupied_grid: tuple[tuple[bool, ...], ...]


@dataclass(frozen=True)
class SlotDetectionResult:
    """Result of extracting one piece from a bottom-tray slot."""

    slot_index: int
    slot_rect: Rect
    piece: Piece | None
    bbox_in_slot: Rect | None
    confidence: float
    bg_lab: tuple[float, float, float]


@dataclass(frozen=True)
class VisionDetectionResult:
    """Combined OpenCV recognition output for a single captured frame."""

    board_result: BoardDetectionResult
    slot_results: tuple[SlotDetectionResult, ...]
    board_rect: Rect
    tray_rect: Rect
    estimated_tray_unit_px: float

    @property
    def pieces(self) -> tuple[Piece, ...]:
        return tuple(s.piece for s in self.slot_results if s.piece is not None)

    @property
    def unreadable_slots(self) -> tuple[int, ...]:
        """Indices of slots with visible foreground but no decoded shape."""
        return tuple(
            s.slot_index
            for s in self.slot_results
            if s.piece is None and s.bbox_in_slot is not None
        )

    def to_game_state(self) -> GameState | None:
        pieces = self.pieces
        if not pieces or self.unreadable_slots:
            return None
        return GameState(board=self.board_result.board, pieces=pieces)


def _grid_periodicity_score_from_profiles(
    col_prof: np.ndarray,
    row_prof: np.ndarray,
    s: int,
    min_img_dim: float,
) -> float:
    """Fast 1D-profile 8x8 periodicity score."""
    idx_lines = np.rint(np.arange(BOARD_SIZE + 1) * (s / BOARD_SIZE)).astype(np.int32)
    idx_lines = np.clip(idx_lines, 0, s - 1)
    idx_mids = np.rint((np.arange(BOARD_SIZE) + 0.5) * (s / BOARD_SIZE)).astype(np.int32)
    idx_mids = np.clip(idx_mids, 0, s - 1)

    mid_x = float(col_prof[idx_mids].mean())
    mid_y = float(row_prof[idx_mids].mean())

    score = 0.0
    for px in idx_lines:
        lo = max(0, int(px) - 1)
        hi = min(s, int(px) + 2)
        vx = float(col_prof[lo:hi].max())
        vy = float(row_prof[lo:hi].max())
        score += min(3.0, vx / (mid_x + 2.0)) - 1.0
        score += min(3.0, vy / (mid_y + 2.0)) - 1.0

    size_bonus = 2.0 * (s / max(1.0, min_img_dim))
    return score + size_bonus


def _grid_periodicity_score(
    gx: np.ndarray,
    gy: np.ndarray,
    gray: np.ndarray | None,
    x: int,
    y: int,
    s: int,
    check_edges: bool = True,
) -> float:
    """Score how strongly an `(x, y, s, s)` box aligns with an 8x8 Block Blast board."""
    if s < 32 or x < 0 or y < 0 or x + s > gx.shape[1] or y + s > gx.shape[0]:
        return -1e9

    col_prof = gx[y : y + s, x : x + s].mean(axis=0)
    row_prof = gy[y : y + s, x : x + s].mean(axis=1)
    base_score = _grid_periodicity_score_from_profiles(
        col_prof, row_prof, s, float(min(gx.shape[0], gx.shape[1]))
    )

    edge_penalty = 0.0
    if check_edges and gray is not None:
        cell = max(4, s // BOARD_SIZE)
        inner_p25 = float(
            np.percentile(gray[y + cell : y + s - cell, x + cell : x + s - cell], 25)
        )
        for strip in (
            gray[y : y + cell, x : x + s],
            gray[y + s - cell : y + s, x : x + s],
            gray[y : y + s, x : x + cell],
            gray[y : y + s, x + s - cell : x + s],
        ):
            diff = abs(float(np.percentile(strip, 25)) - inner_p25)
            if diff > 15.0:
                edge_penalty += (diff - 15.0) * 0.15

    return base_score - edge_penalty


def auto_detect_layout(bgr_img: np.ndarray) -> tuple[Rect, Rect, float]:
    """Automatically locate the 8x8 board and 3-piece tray in a Block Blast screenshot.

    Returns:
        (board_rect, tray_rect, estimated_tray_cell_ratio)
    """
    img_h, img_w = bgr_img.shape[:2]
    if img_h < 120 or img_w < 120:
        raise ValueError("Image too small to detect Block Blast layout.")

    full_gray = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    fgx = np.minimum(np.abs(cv2.Sobel(full_gray, cv2.CV_32F, 1, 0, ksize=3)), 22.0)
    fgy = np.minimum(np.abs(cv2.Sobel(full_gray, cv2.CV_32F, 0, 1, ksize=3)), 22.0)

    # Downscale for fast multi-scale search; dilate edges so thin gridlines survive scaling
    max_dim = max(img_h, img_w)
    scale = min(1.0, 360.0 / max_dim)
    small_w = max(64, int(round(img_w * scale)))
    small_h = max(64, int(round(img_h * scale)))

    small_gray = cv2.resize(full_gray, (small_w, small_h), interpolation=cv2.INTER_AREA)
    gx_blur = cv2.dilate(fgx, np.ones((3, 3), dtype=np.float32))
    gy_blur = cv2.dilate(fgy, np.ones((3, 3), dtype=np.float32))
    gx = cv2.resize(gx_blur, (small_w, small_h), interpolation=cv2.INTER_AREA)
    gy = cv2.resize(gy_blur, (small_w, small_h), interpolation=cv2.INTER_AREA)

    # Integral images reduce 2D projection inside the sliding window from O(s^2) to O(s)
    int_gx = cv2.integral(gx)
    int_gy = cv2.integral(gy)
    min_small_dim = float(min(small_h, small_w))

    def _fast_coarse_score(x: int, y: int, s: int) -> float:
        col_prof = np.diff(int_gx[y + s, x : x + s + 1] - int_gx[y, x : x + s + 1]) / s
        row_prof = np.diff(int_gy[y : y + s + 1, x + s] - int_gy[y : y + s + 1, x]) / s
        return _grid_periodicity_score_from_profiles(col_prof, row_prof, s, min_small_dim)

    # Candidate square sizes leaving room below for the 3-piece tray
    min_s = max(36, int(min(small_w, small_h) * 0.25))
    max_s = min(int(small_w * 0.98), int(small_h * 0.76))
    if max_s <= min_s:
        max_s = min(small_w, small_h) - 8

    candidates: list[tuple[float, int, int, int]] = []

    # 1. Contour-based square candidates (sensitive thresholds for dark-on-dark borders)
    edges = cv2.Canny(small_gray.astype(np.uint8), 16, 55)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    for cnt in contours:
        cx, cy, cw, ch = cv2.boundingRect(cnt)
        if cw < min_s or ch < min_s or cw > max_s or ch > max_s:
            continue
        aspect = cw / max(1, ch)
        if 0.88 <= aspect <= 1.12 and cy + int(cw * 1.12) <= small_h:
            cs = min(small_w - cx, small_h - cy, int(round((cw + ch) * 0.5)))
            if cs >= min_s:
                candidates.append((_fast_coarse_score(cx, cy, cs), cx, cy, cs))

    # 2. Fast O(s) integral coarse sliding grid scan across scales
    step_s = max(6, (max_s - min_s) // 12)
    for s in range(min_s, max_s + 1, step_s):
        step_xy = max(5, s // 16)
        max_y = min(small_h - int(s * 1.15), int(small_h * 0.65))
        if max_y < 0:
            max_y = small_h - s
        for y in range(0, max(1, max_y + 1), step_xy):
            for x in range(0, max(1, small_w - s + 1), step_xy):
                if float(small_gray[y : y + s : 8, x : x + s : 8].std()) < 3.0:
                    continue
                candidates.append((_fast_coarse_score(x, y, s), x, y, s))

    if not candidates:
        bs = int(min(img_w * 0.88, img_h * 0.48))
        bx = (img_w - bs) // 2
        by = int(img_h * 0.22)
    else:
        # Re-rank top-20 spatially diverse coarse candidates at full resolution
        candidates.sort(key=lambda t: t[0], reverse=True)
        top_full: list[tuple[float, int, int, int]] = []
        seen_cells: set[tuple[int, int, int]] = set()
        for _, cx, cy, cs in candidates:
            bucket = (cx // 8, cy // 8, cs // 8)
            if bucket in seen_cells:
                continue
            seen_cells.add(bucket)
            fx = int(round(cx / scale))
            fy = int(round(cy / scale))
            fs = min(img_w - fx, img_h - fy, int(round(cs / scale)))
            if fs < 40:
                continue
            f_score = _grid_periodicity_score(fgx, fgy, full_gray, fx, fy, fs, check_edges=True)
            top_full.append((f_score, fx, fy, fs))
            if len(top_full) >= 20:
                break

        if top_full:
            best_fine_score, bx, by, bs = max(top_full, key=lambda t: t[0])
        else:
            _, cx, cy, cs = candidates[0]
            bx = int(round(cx / scale))
            by = int(round(cy / scale))
            bs = int(round(cs / scale))
            best_fine_score = _grid_periodicity_score(
                fgx, fgy, full_gray, bx, by, bs, check_edges=True
            )

        # Test 1-cell shifts and fine local coordinate adjustments at full resolution
        cell_est = max(8, bs // BOARD_SIZE)
        base_x, base_y, base_s = bx, by, bs
        for sr in (-1, 0, 1):
            for sc in (-1, 0, 1):
                tx = base_x + sc * cell_est
                ty = base_y + sr * cell_est
                if tx < 0 or ty < 0 or tx + base_s > img_w or ty + base_s > img_h:
                    continue
                cand_sc = _grid_periodicity_score(
                    fgx, fgy, full_gray, tx, ty, base_s, check_edges=True
                )
                if cand_sc > best_fine_score:
                    best_fine_score = cand_sc
                    bx, by = tx, ty

        int_fgx = cv2.integral(fgx)
        int_fgy = cv2.integral(fgy)
        min_full_dim = float(min(img_h, img_w))

        def _fast_full_score(x: int, y: int, s: int) -> float:
            if s < 32 or x < 0 or y < 0 or x + s > img_w or y + s > img_h:
                return -1e9
            col_prof = np.diff(int_fgx[y + s, x : x + s + 1] - int_fgx[y, x : x + s + 1]) / s
            row_prof = np.diff(int_fgy[y : y + s + 1, x + s] - int_fgy[y : y + s + 1, x]) / s
            return _grid_periodicity_score_from_profiles(col_prof, row_prof, s, min_full_dim)

        fine_range = max(6, int(round(0.035 * bs)))
        fine_step = max(1, fine_range // 6)
        base_x, base_y, base_s = bx, by, bs
        best_fine_grid = _fast_full_score(base_x, base_y, base_s)
        for ds in range(-fine_range, fine_range + 1, fine_step):
            s_try = base_s + ds
            if s_try < 40:
                continue
            for dy in range(-fine_range, fine_range + 1, fine_step):
                for dx in range(-fine_range, fine_range + 1, fine_step):
                    sc = _fast_full_score(base_x + dx, base_y + dy, s_try)
                    if sc > best_fine_grid:
                        best_fine_grid = sc
                        bx, by, bs = base_x + dx, base_y + dy, s_try

    board_rect = Rect(bx, by, bs, bs).clamp(img_w, img_h)

    # Infer 3-piece tray directly beneath the 8x8 board (tall enough for 5x1 pieces)
    tray_y = min(img_h - 20, board_rect.bottom + max(2, int(round(0.02 * board_rect.height))))
    tray_h = min(img_h - tray_y, max(48, int(round(0.45 * board_rect.height))))
    pad_x = int(round(0.02 * board_rect.width))
    tray_x = max(0, board_rect.x - pad_x)
    tray_w = min(img_w - tray_x, board_rect.width + 2 * pad_x)
    tray_rect = Rect(tray_x, tray_y, tray_w, tray_h).clamp(img_w, img_h)

    return board_rect, tray_rect, 0.50


def _estimate_board_bg_lab(
    mean_lab: np.ndarray,
    mean_v: np.ndarray,
    calibrated_bg_lab: tuple[float, float, float] | None,
) -> np.ndarray:
    if calibrated_bg_lab is not None:
        return np.array(calibrated_bg_lab, dtype=np.float32)

    flat_lab = mean_lab.reshape(-1, 3)
    flat_v = mean_v.reshape(-1)
    order = np.argsort(flat_v)

    dark_indices = [idx for idx in order if flat_v[idx] < 120.0]
    if len(dark_indices) >= 4:
        take = max(3, int(len(dark_indices) * 0.4))
        sample_idx = dark_indices[:take]
    else:
        sample_idx = order[:4]

    return np.median(flat_lab[sample_idx], axis=0).astype(np.float32)


def _estimate_slot_bg_lab(
    slot_lab: np.ndarray,
    calibrated_bg_lab: tuple[float, float, float] | None,
) -> np.ndarray:
    if calibrated_bg_lab is not None:
        return np.array(calibrated_bg_lab, dtype=np.float32)

    h, w = slot_lab.shape[:2]
    margin = max(2, min(4, min(h, w) // 10))
    border_pixels = np.concatenate(
        [
            slot_lab[:margin, :, :].reshape(-1, 3),
            slot_lab[-margin:, :, :].reshape(-1, 3),
            slot_lab[:, :margin, :].reshape(-1, 3),
            slot_lab[:, -margin:, :].reshape(-1, 3),
        ],
        axis=0,
    )
    return np.median(border_pixels, axis=0).astype(np.float32)


def _decode_piece_grid(
    fg_crop: np.ndarray,
    unit_prior: float,
) -> tuple[Piece | None, float]:
    """Fit the best `(rows, cols)` grid onto a cropped binary piece mask."""
    bh, bw = fg_crop.shape[:2]
    if bh < 4 or bw < 4:
        return None, 0.0

    best_cost = float("inf")
    best_piece: Piece | None = None
    best_conf = 0.0

    for rows in range(1, 6):
        cell_h = bh / rows
        for cols in range(1, 6):
            cell_w = bw / cols
            max_dim = max(cell_w, cell_h)
            if max_dim < 3.0:
                continue
            aspect_err = abs(cell_w - cell_h) / max_dim
            if aspect_err > 0.42:
                continue

            avg_cell = 0.5 * (cell_w + cell_h)
            scale_err = abs(avg_cell - unit_prior) / max(1.0, unit_prior)
            if scale_err > 0.65:
                continue

            fill_ratios = np.zeros((rows, cols), dtype=np.float32)
            for r in range(rows):
                y0 = int(round((r + 0.22) * cell_h))
                y1 = max(y0 + 1, int(round((r + 0.78) * cell_h)))
                for c in range(cols):
                    x0 = int(round((c + 0.22) * cell_w))
                    x1 = max(x0 + 1, int(round((c + 0.78) * cell_w)))
                    patch = fg_crop[y0:y1, x0:x1]
                    fill_ratios[r, c] = float(patch.mean()) / 255.0

            occ = fill_ratios >= 0.42
            if not np.any(occ):
                continue

            # Ambiguity is low when every sub-cell is near 0.0 or 1.0
            ambiguity = float(np.minimum(fill_ratios, 1.0 - fill_ratios).mean())

            cells = tuple(
                (r, c)
                for r in range(rows)
                for c in range(cols)
                if occ[r, c]
            )
            try:
                candidate_piece = Piece(cells=cells)
            except ValueError:
                continue

            # Ensure tight bounding box actually spans rows x cols
            if candidate_piece.height != rows or candidate_piece.width != cols:
                continue

            catalog_bonus = -0.18 if candidate_piece.cells in _CATALOG_CELL_SETS else 0.0
            cost = 2.0 * scale_err + 1.8 * aspect_err + 2.8 * ambiguity + catalog_bonus

            if cost < best_cost:
                best_cost = cost
                best_piece = candidate_piece
                best_conf = max(0.0, min(1.0, 1.0 - ambiguity * 2.0 - scale_err * 0.4))

    return best_piece, best_conf


class VisionDetector:
    """Converts a Block Blast screenshot into a `GameState` using OpenCV."""

    def __init__(self, profile: CalibrationProfile) -> None:
        self.profile = profile

    def detect_board(self, board_bgr: np.ndarray, board_rect: Rect) -> BoardDetectionResult:
        """Classify all 64 cells of the 8x8 board crop."""
        bh, bw = board_bgr.shape[:2]
        lab = cv2.cvtColor(board_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
        hsv = cv2.cvtColor(board_bgr, cv2.COLOR_BGR2HSV).astype(np.float32)

        mean_lab = np.zeros((BOARD_SIZE, BOARD_SIZE, 3), dtype=np.float32)
        mean_v = np.zeros((BOARD_SIZE, BOARD_SIZE), dtype=np.float32)
        mean_s = np.zeros((BOARD_SIZE, BOARD_SIZE), dtype=np.float32)
        p85_v = np.zeros((BOARD_SIZE, BOARD_SIZE), dtype=np.float32)

        for r in range(BOARD_SIZE):
            cy0 = r * bh / BOARD_SIZE
            cy1 = (r + 1) * bh / BOARD_SIZE
            pad_y = (cy1 - cy0) * 0.22
            y0 = max(0, int(round(cy0 + pad_y)))
            y1 = min(bh, max(y0 + 1, int(round(cy1 - pad_y))))

            for c in range(BOARD_SIZE):
                cx0 = c * bw / BOARD_SIZE
                cx1 = (c + 1) * bw / BOARD_SIZE
                pad_x = (cx1 - cx0) * 0.22
                x0 = max(0, int(round(cx0 + pad_x)))
                x1 = min(bw, max(x0 + 1, int(round(cx1 - pad_x))))

                mean_lab[r, c] = lab[y0:y1, x0:x1].mean(axis=(0, 1))
                v_patch = hsv[y0:y1, x0:x1, 2]
                s_patch = hsv[y0:y1, x0:x1, 1]
                mean_v[r, c] = float(v_patch.mean())
                mean_s[r, c] = float(s_patch.mean())
                p85_v[r, c] = float(np.percentile(v_patch, 85))

        bg_lab = _estimate_board_bg_lab(mean_lab, mean_v, self.profile.board_bg_lab)
        bg_hsv = cv2.cvtColor(
            np.clip(bg_lab.reshape(1, 1, 3), 0, 255).astype(np.uint8),
            cv2.COLOR_LAB2BGR,
        )
        bg_v = float(cv2.cvtColor(bg_hsv, cv2.COLOR_BGR2HSV)[0, 0, 2])

        thresh = self.profile.board_threshold_lab
        lines: list[str] = []
        delta_grid: list[tuple[float, ...]] = []
        occ_grid: list[tuple[bool, ...]] = []

        for r in range(BOARD_SIZE):
            row_chars: list[str] = []
            row_deltas: list[float] = []
            row_occ: list[bool] = []
            for c in range(BOARD_SIZE):
                de = float(np.linalg.norm(mean_lab[r, c] - bg_lab))
                hi_diff = float(p85_v[r, c] - bg_v)
                is_occ = (de >= thresh) or (hi_diff >= thresh * 1.35 and mean_s[r, c] >= 50.0)
                row_chars.append("X" if is_occ else ".")
                row_deltas.append(round(de, 2))
                row_occ.append(is_occ)
            lines.append("".join(row_chars))
            delta_grid.append(tuple(row_deltas))
            occ_grid.append(tuple(row_occ))

        return BoardDetectionResult(
            board=Board.from_lines(lines),
            board_rect=board_rect,
            bg_lab=(float(bg_lab[0]), float(bg_lab[1]), float(bg_lab[2])),
            delta_e_grid=tuple(delta_grid),
            occupied_grid=tuple(occ_grid),
        )

    def _segment_slot_foreground(
        self, slot_bgr: np.ndarray, unit_est: float
    ) -> tuple[np.ndarray, Rect | None, tuple[float, float, float]]:
        slot_lab = cv2.cvtColor(slot_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
        slot_hsv = cv2.cvtColor(slot_bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
        bg_lab = _estimate_slot_bg_lab(slot_lab, self.profile.tray_bg_lab)

        bg_bgr = cv2.cvtColor(
            np.clip(bg_lab.reshape(1, 1, 3), 0, 255).astype(np.uint8),
            cv2.COLOR_LAB2BGR,
        )
        bg_v = float(cv2.cvtColor(bg_bgr, cv2.COLOR_BGR2HSV)[0, 0, 2])

        de_map = np.linalg.norm(slot_lab - bg_lab.reshape(1, 1, 3), axis=2)
        v_diff = slot_hsv[:, :, 2] - bg_v
        s_map = slot_hsv[:, :, 1]

        thresh = self.profile.tray_threshold_lab
        fg_bool = (de_map >= thresh) | ((v_diff >= thresh * 1.1) & (s_map >= 45.0))
        fg = fg_bool.astype(np.uint8) * 255

        # Gentle 3x3 close patches specular highlights inside a block without merging gaps
        fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((3, 3), dtype=np.uint8))

        # Remove tiny specks via connected-component area filtering
        min_area = max(12, int(round(0.12 * (unit_est ** 2))))
        num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
        cleaned = np.zeros_like(fg)
        for lbl in range(1, num_labels):
            if int(stats[lbl, cv2.CC_STAT_AREA]) >= min_area:
                cleaned[labels == lbl] = 255

        ys, xs = np.where(cleaned > 0)
        if len(xs) < max(16, int(round(0.22 * (unit_est ** 2)))):
            return cleaned, None, (float(bg_lab[0]), float(bg_lab[1]), float(bg_lab[2]))

        x0, x1 = int(xs.min()), int(xs.max()) + 1
        y0, y1 = int(ys.min()), int(ys.max()) + 1
        return (
            cleaned,
            Rect(x0, y0, x1 - x0, y1 - y0),
            (float(bg_lab[0]), float(bg_lab[1]), float(bg_lab[2])),
        )

    def detect_tray_pieces(
        self, tray_bgr: np.ndarray, tray_rect: Rect, board_cell_px: float
    ) -> tuple[tuple[SlotDetectionResult, ...], float]:
        """Extract up to 3 pieces from the bottom tray region."""
        th, tw = tray_bgr.shape[:2]
        base_unit = max(8.0, board_cell_px * self.profile.tray_cell_ratio)

        slot_crops: list[tuple[int, Rect, np.ndarray, Rect | None, tuple[float, float, float]]] = []
        for idx in range(3):
            sx0 = int(round(idx * tw / 3.0))
            sx1 = int(round((idx + 1) * tw / 3.0))
            slot_bgr = tray_bgr[:, sx0:sx1]
            slot_rect = Rect(tray_rect.x + sx0, tray_rect.y, sx1 - sx0, th)
            mask, bbox, bg_lab = self._segment_slot_foreground(slot_bgr, base_unit)
            slot_crops.append((idx, slot_rect, mask, bbox, bg_lab))

        # Try refined unit priors around base_unit to pick the most jointly consistent scale
        non_empty = [c for c in slot_crops if c[3] is not None]
        best_unit = base_unit
        if non_empty:
            best_joint_score = -1e9
            for factor in (0.76, 0.84, 0.92, 1.0, 1.08, 1.16, 1.25):
                u_try = max(6.0, base_unit * factor)
                total_conf = 0.0
                valid_count = 0
                for _, _, mask, bbox, _ in non_empty:
                    assert bbox is not None
                    crop = mask[bbox.y : bbox.bottom, bbox.x : bbox.right]
                    piece, conf = _decode_piece_grid(crop, u_try)
                    if piece is not None:
                        valid_count += 1
                        total_conf += conf
                # Slight preference for staying close to configured ratio on ties
                joint_score = valid_count * 2.0 + total_conf - 0.15 * abs(factor - 1.0)
                if joint_score > best_joint_score:
                    best_joint_score = joint_score
                    best_unit = u_try

        results: list[SlotDetectionResult] = []
        for idx, slot_rect, mask, bbox, bg_lab in slot_crops:
            if bbox is None:
                results.append(
                    SlotDetectionResult(
                        slot_index=idx,
                        slot_rect=slot_rect,
                        piece=None,
                        bbox_in_slot=None,
                        confidence=1.0,
                        bg_lab=bg_lab,
                    )
                )
                continue

            crop = mask[bbox.y : bbox.bottom, bbox.x : bbox.right]
            piece, conf = _decode_piece_grid(crop, best_unit)
            if piece is not None:
                piece = Piece(cells=piece.cells, name=f"Mảnh {idx + 1}")
            results.append(
                SlotDetectionResult(
                    slot_index=idx,
                    slot_rect=slot_rect,
                    piece=piece,
                    bbox_in_slot=bbox,
                    confidence=conf,
                    bg_lab=bg_lab,
                )
            )

        return tuple(results), best_unit

    def detect_state(
        self, full_bgr: np.ndarray, container_rect: Rect | None = None
    ) -> VisionDetectionResult:
        """Detect the full 8x8 board and 3-piece tray inside `full_bgr`."""
        img_h, img_w = full_bgr.shape[:2]
        local_bounds = Rect(0, 0, img_w, img_h)
        board_rect, tray_rect = self.profile.resolve_rects(local_bounds)

        board_crop = full_bgr[
            board_rect.y : board_rect.bottom, board_rect.x : board_rect.right
        ]
        tray_crop = full_bgr[
            tray_rect.y : tray_rect.bottom, tray_rect.x : tray_rect.right
        ]

        board_res = self.detect_board(board_crop, board_rect=board_rect)
        board_cell_px = board_rect.width / float(BOARD_SIZE)
        slot_results, unit_px = self.detect_tray_pieces(
            tray_crop, tray_rect=tray_rect, board_cell_px=board_cell_px
        )

        # If caller gave screen container offset, translate ROIs to screen space
        if container_rect is not None:
            screen_board = Rect(
                container_rect.x + board_rect.x,
                container_rect.y + board_rect.y,
                board_rect.width,
                board_rect.height,
            )
            screen_tray = Rect(
                container_rect.x + tray_rect.x,
                container_rect.y + tray_rect.y,
                tray_rect.width,
                tray_rect.height,
            )
            screen_slots = tuple(
                SlotDetectionResult(
                    slot_index=s.slot_index,
                    slot_rect=Rect(
                        container_rect.x + s.slot_rect.x,
                        container_rect.y + s.slot_rect.y,
                        s.slot_rect.width,
                        s.slot_rect.height,
                    ),
                    piece=s.piece,
                    bbox_in_slot=s.bbox_in_slot,
                    confidence=s.confidence,
                    bg_lab=s.bg_lab,
                )
                for s in slot_results
            )
            board_res = BoardDetectionResult(
                board=board_res.board,
                board_rect=screen_board,
                bg_lab=board_res.bg_lab,
                delta_e_grid=board_res.delta_e_grid,
                occupied_grid=board_res.occupied_grid,
            )
            return VisionDetectionResult(
                board_result=board_res,
                slot_results=screen_slots,
                board_rect=screen_board,
                tray_rect=screen_tray,
                estimated_tray_unit_px=unit_px,
            )

        return VisionDetectionResult(
            board_result=board_res,
            slot_results=slot_results,
            board_rect=board_rect,
            tray_rect=tray_rect,
            estimated_tray_unit_px=unit_px,
        )

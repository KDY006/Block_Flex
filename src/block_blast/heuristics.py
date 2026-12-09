"""Survival-oriented bitboard heuristics for evaluating Block Blast boards."""

from __future__ import annotations

from dataclasses import dataclass

from block_blast.models import CELL_COUNT, FULL_BOARD_MASK, Board

_NOT_COL_0 = 0xFEFEFEFEFEFEFEFE
_NOT_COL_7 = 0x7F7F7F7F7F7F7F7F
_NOT_COL_67 = 0x3F3F3F3F3F3F3F3F
_NOT_COL_4567 = 0x0F0F0F0F0F0F0F0F

_COL_0 = 0x0101010101010101
_COL_7 = 0x8080808080808080
_ROW_0 = 0x00000000000000FF
_ROW_7 = 0xFF00000000000000
_NOT_ROW_7 = 0x00FFFFFFFFFFFFFF


@dataclass(frozen=True)
class BoardMetrics:
    """Structural health features extracted from an 8x8 board."""

    empty_count: int
    fit_3x3: int
    fit_2x2: int
    fit_1x5: int
    fit_5x1: int
    transitions: int
    isolated_holes: int
    largest_empty_region: int
    empty_components: int
    tiny_pocket_cells: int


@dataclass(frozen=True)
class HeuristicWeights:
    """Tunable weights emphasizing infinite survival over greedy scoring."""

    empty_cell: float = 2.5
    fit_3x3: float = 1.5
    no_3x3_penalty: float = -45.0
    fit_2x2: float = 1.0
    fit_line5: float = 0.7
    no_line5_axis_penalty: float = -20.0
    largest_region: float = 1.2
    extra_component_penalty: float = -4.0
    isolated_hole_penalty: float = -12.0
    tiny_pocket_cell_penalty: float = -4.0
    transition_penalty: float = -1.2
    lines_cleared: float = 3.5


def analyze_mask(board_mask: int) -> BoardMetrics:
    """Extract structural survival metrics from a 64-bit board mask."""
    empty = (~board_mask) & FULL_BOARD_MASK
    empty_count = empty.bit_count()

    # Horizontal runs of empty cells
    h2 = empty & ((empty >> 1) & _NOT_COL_7)
    h3 = h2 & ((empty >> 2) & _NOT_COL_67)
    h4 = h2 & ((h2 >> 2) & _NOT_COL_67)
    h5 = h4 & ((empty >> 4) & _NOT_COL_4567)

    # Vertical runs of empty cells
    v2 = empty & (empty >> 8)
    v4 = v2 & (v2 >> 16)
    v5 = v4 & (empty >> 32)

    fit_2x2 = (h2 & (h2 >> 8)).bit_count()
    fit_3x3 = (h3 & (h3 >> 8) & (h3 >> 16)).bit_count()
    fit_1x5 = h5.bit_count()
    fit_5x1 = v5.bit_count()

    # Transitions between occupied and empty cells (lower => more compact)
    h_trans = ((board_mask ^ (board_mask >> 1)) & _NOT_COL_7).bit_count()
    v_trans = ((board_mask ^ (board_mask >> 8)) & _NOT_ROW_7).bit_count()
    transitions = h_trans + v_trans

    # 1x1 trapped holes (empty cell with all 4 orthogonal neighbors occupied or border)
    up_occ = ((board_mask << 8) & FULL_BOARD_MASK) | _ROW_0
    down_occ = (board_mask >> 8) | _ROW_7
    left_occ = ((board_mask << 1) & _NOT_COL_0) | _COL_0
    right_occ = ((board_mask >> 1) & _NOT_COL_7) | _COL_7
    isolated_holes = (empty & up_occ & down_occ & left_occ & right_occ).bit_count()

    # Connected empty regions via bitboard flood-fill
    unvisited = empty
    largest_region = 0
    component_count = 0
    tiny_pocket_cells = 0

    while unvisited:
        component_count += 1
        comp = unvisited & -unvisited
        while True:
            expanded = (
                comp
                | ((comp << 1) & _NOT_COL_0)
                | ((comp >> 1) & _NOT_COL_7)
                | ((comp << 8) & FULL_BOARD_MASK)
                | (comp >> 8)
            ) & empty
            if expanded == comp:
                break
            comp = expanded
        size = comp.bit_count()
        if size > largest_region:
            largest_region = size
        if size <= 2:
            tiny_pocket_cells += size
        unvisited &= ~comp

    return BoardMetrics(
        empty_count=empty_count,
        fit_3x3=fit_3x3,
        fit_2x2=fit_2x2,
        fit_1x5=fit_1x5,
        fit_5x1=fit_5x1,
        transitions=transitions,
        isolated_holes=isolated_holes,
        largest_empty_region=largest_region,
        empty_components=component_count,
        tiny_pocket_cells=tiny_pocket_cells,
    )


class HeuristicEvaluator:
    """Scores an 8x8 board state based on survival heuristics."""

    def __init__(self, weights: HeuristicWeights | None = None) -> None:
        self.weights = weights or HeuristicWeights()

    def evaluate_mask(self, board_mask: int, lines_cleared: int = 0) -> float:
        """Compute survival score for a raw 64-bit `board_mask`."""
        w = self.weights
        m = analyze_mask(board_mask)

        score = (
            m.empty_count * w.empty_cell
            + m.fit_3x3 * w.fit_3x3
            + m.fit_2x2 * w.fit_2x2
            + (m.fit_1x5 + m.fit_5x1) * w.fit_line5
            + m.largest_empty_region * w.largest_region
            + max(0, m.empty_components - 1) * w.extra_component_penalty
            + m.isolated_holes * w.isolated_hole_penalty
            + m.tiny_pocket_cells * w.tiny_pocket_cell_penalty
            + m.transitions * w.transition_penalty
            + lines_cleared * w.lines_cleared
        )
        if m.fit_3x3 == 0:
            score += w.no_3x3_penalty
        if m.fit_1x5 == 0:
            score += w.no_line5_axis_penalty
        if m.fit_5x1 == 0:
            score += w.no_line5_axis_penalty
        return score

    def evaluate_mask_fast(self, board_mask: int, lines_cleared: int = 0) -> float:
        """Ultra-fast heuristic (skips flood-fill) for high-volume MCTS rollouts."""
        w = self.weights
        empty = (~board_mask) & FULL_BOARD_MASK
        empty_count = empty.bit_count()

        h2 = empty & ((empty >> 1) & _NOT_COL_7)
        h3 = h2 & ((empty >> 2) & _NOT_COL_67)
        h4 = h2 & ((h2 >> 2) & _NOT_COL_67)
        h5 = h4 & ((empty >> 4) & _NOT_COL_4567)

        v2 = empty & (empty >> 8)
        v4 = v2 & (v2 >> 16)
        v5 = v4 & (empty >> 32)

        fit_2x2 = (h2 & (h2 >> 8)).bit_count()
        fit_3x3 = (h3 & (h3 >> 8) & (h3 >> 16)).bit_count()
        fit_1x5 = h5.bit_count()
        fit_5x1 = v5.bit_count()

        h_trans = ((board_mask ^ (board_mask >> 1)) & _NOT_COL_7).bit_count()
        v_trans = ((board_mask ^ (board_mask >> 8)) & _NOT_ROW_7).bit_count()

        up_occ = ((board_mask << 8) & FULL_BOARD_MASK) | _ROW_0
        down_occ = (board_mask >> 8) | _ROW_7
        left_occ = ((board_mask << 1) & _NOT_COL_0) | _COL_0
        right_occ = ((board_mask >> 1) & _NOT_COL_7) | _COL_7
        isolated_holes = (empty & up_occ & down_occ & left_occ & right_occ).bit_count()

        score = (
            empty_count * (w.empty_cell + w.largest_region * 0.5)
            + fit_3x3 * w.fit_3x3
            + fit_2x2 * w.fit_2x2
            + (fit_1x5 + fit_5x1) * w.fit_line5
            + isolated_holes * w.isolated_hole_penalty
            + (h_trans + v_trans) * w.transition_penalty
            + lines_cleared * w.lines_cleared
        )
        if fit_3x3 == 0:
            score += w.no_3x3_penalty
        if fit_1x5 == 0:
            score += w.no_line5_axis_penalty
        if fit_5x1 == 0:
            score += w.no_line5_axis_penalty
        return score

    def evaluate(self, board: Board, lines_cleared: int = 0) -> float:
        """Compute survival score for a `Board` object."""
        return self.evaluate_mask(board.mask, lines_cleared=lines_cleared)

    def analyze(self, board: Board) -> BoardMetrics:
        """Extract `BoardMetrics` for a `Board` object."""
        return analyze_mask(board.mask)


def max_possible_empty_count() -> int:
    return CELL_COUNT

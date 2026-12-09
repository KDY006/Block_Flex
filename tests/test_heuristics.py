"""Unit tests for bitboard survival heuristics."""

from __future__ import annotations

import random

from block_blast.heuristics import HeuristicEvaluator, analyze_mask
from block_blast.models import BOARD_SIZE, Board, Piece


def _count_piece_fits_naive(board: Board, piece: Piece) -> int:
    return len(board.valid_placements(piece))


def test_analyze_mask_matches_naive_fits_on_random_boards() -> None:
    p3x3 = Piece.from_lines(["XXX", "XXX", "XXX"])
    p2x2 = Piece.from_lines(["XX", "XX"])
    p1x5 = Piece.from_lines(["XXXXX"])
    p5x1 = Piece.from_lines(["X", "X", "X", "X", "X"])

    rng = random.Random(123)
    for _ in range(100):
        mask = rng.getrandbits(64)
        board = Board(mask)
        metrics = analyze_mask(mask)

        assert metrics.empty_count == 64 - mask.bit_count()
        assert metrics.fit_3x3 == _count_piece_fits_naive(board, p3x3)
        assert metrics.fit_2x2 == _count_piece_fits_naive(board, p2x2)
        assert metrics.fit_1x5 == _count_piece_fits_naive(board, p1x5)
        assert metrics.fit_5x1 == _count_piece_fits_naive(board, p5x1)


def test_isolated_holes_and_empty_components() -> None:
    # Top-left 2x2 is blocked around (0, 0) making (0, 0) an isolated 1x1 hole,
    # and another 1x2 pocket at (0, 6..7)
    lines = [
        ".X....XX",
        "XX....XX",
        "........",
        "........",
        "........",
        "........",
        "........",
        "........",
    ]
    board = Board.from_lines(lines)
    metrics = analyze_mask(board.mask)
    assert metrics.isolated_holes == 1
    assert metrics.empty_components == 2
    assert metrics.tiny_pocket_cells == 1


def test_evaluator_prefers_compact_board_over_checkerboard() -> None:
    # Both have 32 filled cells and 32 empty cells!
    compact_lines = [
        "XXXX....",
        "XXXX....",
        "XXXX....",
        "XXXX....",
        "XXXX....",
        "XXXX....",
        "XXXX....",
        "XXXX....",
    ]
    checker_lines = [
        "X.X.X.X." if r % 2 == 0 else ".X.X.X.X" for r in range(BOARD_SIZE)
    ]
    compact = Board.from_lines(compact_lines)
    checker = Board.from_lines(checker_lines)

    evaluator = HeuristicEvaluator()
    assert compact.empty_count == checker.empty_count == 32
    assert evaluator.evaluate(compact) > evaluator.evaluate(checker) + 100.0

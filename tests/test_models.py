"""Unit tests for core models and bitboard operations."""

from __future__ import annotations

import random

import pytest

from block_blast.models import (
    BOARD_SIZE,
    COL_MASKS,
    ROW_MASKS,
    Board,
    GameState,
    Piece,
    cell_bit,
    place_bitmask,
)


def _naive_place_bitmask(board_mask: int, piece_mask: int) -> tuple[int, int]:
    after = board_mask | piece_mask
    clear_mask = 0
    lines = 0
    for r_mask in ROW_MASKS:
        if (after & r_mask) == r_mask:
            clear_mask |= r_mask
            lines += 1
    for c_mask in COL_MASKS:
        if (after & c_mask) == c_mask:
            clear_mask |= c_mask
            lines += 1
    return after & ~clear_mask, lines


def test_bit_parallel_place_matches_naive_reference() -> None:
    rng = random.Random(42)
    for _ in range(500):
        board_mask = rng.getrandbits(64)
        # Ensure piece mask doesn't overlap everything so clears happen frequently
        piece_mask = rng.getrandbits(64) & 0x0F0F0F0F0F0F0F0F
        assert place_bitmask(board_mask, piece_mask) == _naive_place_bitmask(
            board_mask, piece_mask
        )


def test_simultaneous_row_and_column_cross_clear() -> None:
    lines = [
        "....X...",
        "....X...",
        "....X...",
        "XXXX.XXX",
        "....X...",
        "....X...",
        "....X...",
        "....X...",
    ]
    board = Board.from_lines(lines)
    dot = Piece.from_lines(["X"])
    res = board.place(dot, 3, 4)

    assert res.cleared_rows == (3,)
    assert res.cleared_cols == (4,)
    assert res.lines_cleared == 2
    assert res.board_after_clear.mask == 0
    assert res.board_after_place.is_occupied(3, 4)


def test_piece_normalization_and_bounds() -> None:
    piece = Piece.from_lines(["...", ".X.", "XX."], name="L")
    assert piece.height == 2
    assert piece.width == 2
    assert piece.cells == ((0, 1), (1, 0), (1, 1))
    assert piece.cell_count == 3
    assert len(piece.placements) == 49

    with pytest.raises(ValueError):
        piece.mask_at(7, 0)
    with pytest.raises(ValueError):
        piece.mask_at(0, 7)


def test_board_placement_validation_and_game_state() -> None:
    board = Board.empty()
    p1 = Piece.from_lines(["XX", "XX"])
    p2 = Piece.from_lines(["XXX"])

    state = GameState(board=board, pieces=(p1, p2))
    next_state, res = state.apply_move(0, 0, 0)
    assert res.lines_cleared == 0
    assert next_state.board.filled_count == 4
    assert len(next_state.pieces) == 1
    assert not next_state.is_turn_complete

    with pytest.raises(ValueError):
        next_state.board.place(p2, 0, 0)

    final_state, _ = next_state.apply_move(0, 5, 5)
    assert final_state.is_turn_complete
    assert final_state.pieces == ()
    assert final_state.score == 4 + 3


def test_board_ascii_rendering() -> None:
    board = Board.empty()
    ascii_out = board.to_ascii(with_axes=True, one_based=True, highlight_mask=cell_bit(0, 0))
    assert "1 2 3 4 5 6 7 8" in ascii_out
    assert "1 | @" in ascii_out
    assert board.empty_count == BOARD_SIZE * BOARD_SIZE

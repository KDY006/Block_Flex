"""Unit tests for `.txt` state file parsing."""

from __future__ import annotations

from pathlib import Path

import pytest

from block_blast.parser import ParseError, parse_file, parse_text


VALID_SAMPLE = """\
// Sample board
........
..XX....
..XX....
........
........
........
........
........

# Piece 1
XX
XX

# Piece 2
XXX

# Piece 3
X
X
X
"""


def test_parse_valid_text() -> None:
    state = parse_text(VALID_SAMPLE, require_three_pieces=True)
    assert state.board.filled_count == 4
    assert len(state.pieces) == 3
    assert state.pieces[0].height == 2 and state.pieces[0].width == 2
    assert state.pieces[1].height == 1 and state.pieces[1].width == 3
    assert state.pieces[2].height == 3 and state.pieces[2].width == 1


def test_parse_space_separated_board_rows() -> None:
    text = """\
. . . . . . . .
. X . . . . . .
. . . . . . . .
. . . . . . . .
. . . . . . . .
. . . . . . . .
. . . . . . . .
. . . . . . . .

XX
"""
    state = parse_text(text)
    assert state.board.is_occupied(1, 1)
    assert state.board.filled_count == 1
    assert len(state.pieces) == 1


@pytest.mark.parametrize(
    "bad_text",
    [
        "........\n",  # no pieces
        "........\n" * 7 + "\nX\n",  # only 7 rows
        ".......\n" + "........\n" * 7 + "\nX\n",  # row length 7
        "....Z...\n" + "........\n" * 7 + "\nX\n",  # invalid char
        "........\n" * 8 + "\n X\nXX\n",  # space inside piece
        "........\n" * 8 + "\n...\n...\n",  # piece with no X
        "........\n" * 8 + "\nX\n\nX\n\nX\n\nX\n",  # 4 pieces
    ],
)
def test_parse_invalid_inputs_raise_parse_error(bad_text: str) -> None:
    with pytest.raises(ParseError):
        parse_text(bad_text)


def test_parse_strict_three_pieces_error() -> None:
    text = "........\n" * 8 + "\nX\n\nXX\n"
    with pytest.raises(ParseError):
        parse_text(text, require_three_pieces=True)


def test_parse_file_missing(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        parse_file(tmp_path / "does_not_exist.txt")

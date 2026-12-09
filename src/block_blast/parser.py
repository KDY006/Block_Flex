"""Parser for Block Blast `.txt` state files."""

from __future__ import annotations

from pathlib import Path

from block_blast.models import BOARD_SIZE, Board, GameState, Piece


class ParseError(ValueError):
    """Raised when a `.txt` state file violates the expected format."""


def _split_blocks(text: str) -> list[list[tuple[int, str]]]:
    """Split input text into contiguous blocks separated by blank lines.

    Lines starting with `#` or `//` are ignored as comments.
    """
    blocks: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = []

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if stripped.startswith("//") or stripped.startswith("#"):
            continue
        if not stripped:
            if current:
                blocks.append(current)
                current = []
            continue
        current.append((line_no, raw_line.rstrip("\r\n").rstrip()))

    if current:
        blocks.append(current)
    return blocks


def _parse_board_block(block: list[tuple[int, str]]) -> Board:
    if len(block) != BOARD_SIZE:
        first_line = block[0][0]
        raise ParseError(
            f"Board block starting at line {first_line} must have {BOARD_SIZE} rows, got {len(block)}."
        )

    normalized_rows: list[str] = []
    for line_no, row_text in block:
        trimmed = row_text.strip()
        # Also allow space-separated 8-cell rows (e.g. ". X . . . . . .")
        tokens = trimmed.split()
        if len(tokens) == BOARD_SIZE and all(len(tok) == 1 for tok in tokens):
            row_chars = "".join(tokens)
        else:
            row_chars = trimmed

        if len(row_chars) != BOARD_SIZE:
            raise ParseError(
                f"Line {line_no}: board row must have {BOARD_SIZE} cells ('.' or 'X'), got '{row_text}'."
            )
        for col_idx, ch in enumerate(row_chars, start=1):
            if ch not in (".", "X", "x"):
                raise ParseError(
                    f"Line {line_no}, col {col_idx}: invalid character '{ch}'. Expected '.' or 'X'."
                )
        normalized_rows.append(row_chars)

    return Board.from_lines(normalized_rows)


def _parse_piece_block(block: list[tuple[int, str]], piece_num: int) -> Piece:
    lines: list[str] = []
    for line_no, raw in block:
        if " " in raw or "\t" in raw:
            raise ParseError(
                f"Line {line_no} (Piece #{piece_num}): unexpected whitespace inside piece row '{raw}'. "
                "Use '.' for empty cells."
            )
        for col_idx, ch in enumerate(raw, start=1):
            if ch not in (".", "X", "x"):
                raise ParseError(
                    f"Line {line_no}, col {col_idx} (Piece #{piece_num}): invalid character '{ch}'. "
                    "Expected '.' or 'X'."
                )
        lines.append(raw)

    try:
        return Piece.from_lines(lines, name=f"Mảnh {piece_num}")
    except ValueError as exc:
        first_line = block[0][0]
        raise ParseError(f"Piece #{piece_num} starting at line {first_line}: {exc}") from exc


def parse_text(text: str, require_three_pieces: bool = False) -> GameState:
    """Parse a Block Blast state from text into a `GameState`.

    Format:
        - 8x8 board using '.' and 'X'
        - blank line
        - 1 to 3 piece matrices using '.' and 'X', separated by blank lines.
    """
    blocks = _split_blocks(text)
    if len(blocks) < 2:
        raise ParseError(
            "Input must contain an 8x8 board block followed by at least 1 piece block separated by blank lines."
        )

    board = _parse_board_block(blocks[0])
    piece_blocks = blocks[1:]

    if require_three_pieces and len(piece_blocks) != 3:
        raise ParseError(f"Expected 3 pieces after board, got {len(piece_blocks)}.")
    if len(piece_blocks) > 3:
        raise ParseError(f"Expected at most 3 pieces after board, got {len(piece_blocks)}.")

    pieces = tuple(
        _parse_piece_block(block, idx) for idx, block in enumerate(piece_blocks, start=1)
    )
    return GameState(board=board, pieces=pieces)


def parse_file(path: str | Path, require_three_pieces: bool = False) -> GameState:
    """Read and parse a `.txt` Block Blast state file."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"State file not found: {file_path}")
    text = file_path.read_text(encoding="utf-8")
    return parse_text(text, require_three_pieces=require_three_pieces)

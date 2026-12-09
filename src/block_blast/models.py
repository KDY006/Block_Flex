"""Core domain models and bitboard operations for Block Blast."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

BOARD_SIZE = 8
CELL_COUNT = BOARD_SIZE * BOARD_SIZE
FULL_BOARD_MASK = (1 << CELL_COUNT) - 1

ROW_MASKS: tuple[int, ...] = tuple(0xFF << (r * BOARD_SIZE) for r in range(BOARD_SIZE))
COL_MASKS: tuple[int, ...] = tuple(0x0101010101010101 << c for c in range(BOARD_SIZE))

_COL_0_BROADCAST = 0x0101010101010101


def cell_bit(row: int, col: int) -> int:
    """Return the single-bit mask for `(row, col)` on an 8x8 board."""
    return 1 << (row * BOARD_SIZE + col)


def place_bitmask(board_mask: int, piece_mask: int) -> tuple[int, int]:
    """Place `piece_mask` onto `board_mask` and clear all full rows/columns.

    Returns:
        (final_board_mask, lines_cleared)
    """
    after_place = board_mask | piece_mask

    # Bit-parallel detection of full rows (8 bits per row).
    r = after_place & (after_place >> 4)
    r &= r >> 2
    r &= r >> 1
    full_rows_bits = r & _COL_0_BROADCAST
    row_clear_mask = full_rows_bits * 0xFF

    # Bit-parallel detection of full columns (1 bit per column across 8 rows).
    c = after_place & (after_place >> 32)
    c &= c >> 16
    c &= c >> 8
    full_cols_bits = c & 0xFF
    col_clear_mask = full_cols_bits * _COL_0_BROADCAST

    clear_mask = row_clear_mask | col_clear_mask
    lines_cleared = full_rows_bits.bit_count() + full_cols_bits.bit_count()
    return after_place & ~clear_mask, lines_cleared


def place_bitmask_detail(
    board_mask: int, piece_mask: int
) -> tuple[int, int, tuple[int, ...], tuple[int, ...]]:
    """Place `piece_mask` onto `board_mask` and return detailed clear info.

    Returns:
        (after_place_mask, after_clear_mask, cleared_rows, cleared_cols)
    """
    after_place = board_mask | piece_mask
    cleared_rows = tuple(
        r for r, r_mask in enumerate(ROW_MASKS) if (after_place & r_mask) == r_mask
    )
    cleared_cols = tuple(
        c for c, c_mask in enumerate(COL_MASKS) if (after_place & c_mask) == c_mask
    )

    clear_mask = 0
    for r in cleared_rows:
        clear_mask |= ROW_MASKS[r]
    for c in cleared_cols:
        clear_mask |= COL_MASKS[c]

    return after_place, after_place & ~clear_mask, cleared_rows, cleared_cols


@dataclass(frozen=True)
class Piece:
    """Immutable representation of a Block Blast piece and its board placements."""

    cells: tuple[tuple[int, int], ...]
    name: str = field(default="", compare=False)
    height: int = field(init=False)
    width: int = field(init=False)
    local_mask: int = field(init=False)
    placements: tuple[tuple[int, int, int], ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.cells:
            raise ValueError("Piece must contain at least one filled cell.")

        min_r = min(r for r, _ in self.cells)
        min_c = min(c for _, c in self.cells)
        normalized = tuple(sorted({(r - min_r, c - min_c) for r, c in self.cells}))

        max_r = max(r for r, _ in normalized)
        max_c = max(c for _, c in normalized)
        height = max_r + 1
        width = max_c + 1
        if height > BOARD_SIZE or width > BOARD_SIZE:
            raise ValueError(
                f"Piece dimensions ({height}x{width}) exceed {BOARD_SIZE}x{BOARD_SIZE} board."
            )

        local_mask = 0
        for dr, dc in normalized:
            local_mask |= cell_bit(dr, dc)

        placements: list[tuple[int, int, int]] = []
        for r in range(BOARD_SIZE - height + 1):
            row_shift = r * BOARD_SIZE
            for c in range(BOARD_SIZE - width + 1):
                placements.append((r, c, local_mask << (row_shift + c)))

        object.__setattr__(self, "cells", normalized)
        object.__setattr__(self, "height", height)
        object.__setattr__(self, "width", width)
        object.__setattr__(self, "local_mask", local_mask)
        object.__setattr__(self, "placements", tuple(placements))

    @classmethod
    def from_lines(cls, lines: Sequence[str], name: str = "") -> Piece:
        """Build a `Piece` from ASCII lines containing `.` (empty) and `X` (filled)."""
        if not lines:
            raise ValueError("Piece lines cannot be empty.")

        cells: list[tuple[int, int]] = []
        for r, raw_line in enumerate(lines):
            line = raw_line.rstrip()
            for c, ch in enumerate(line):
                if ch in ("X", "x"):
                    cells.append((r, c))
                elif ch == ".":
                    continue
                else:
                    raise ValueError(
                        f"Invalid character '{ch}' in piece definition at row {r + 1}, col {c + 1}."
                    )

        if not cells:
            raise ValueError("Piece must contain at least one 'X' cell.")
        return cls(cells=tuple(cells), name=name)

    @property
    def cell_count(self) -> int:
        return len(self.cells)

    def mask_at(self, row: int, col: int) -> int:
        """Return the 64-bit board mask of this piece placed with top-left at `(row, col)`."""
        if row < 0 or col < 0 or row + self.height > BOARD_SIZE or col + self.width > BOARD_SIZE:
            raise ValueError(
                f"Placement ({row}, {col}) out of bounds for {self.height}x{self.width} piece."
            )
        return self.local_mask << (row * BOARD_SIZE + col)

    def to_lines(self) -> list[str]:
        """Render piece bounding box as `.` and `X` lines."""
        cell_set = set(self.cells)
        return [
            "".join("X" if (r, c) in cell_set else "." for c in range(self.width))
            for r in range(self.height)
        ]

    def to_ascii(self) -> str:
        return "\n".join(self.to_lines())


@dataclass(frozen=True)
class PlacementResult:
    """Detailed outcome of placing one piece on a board."""

    board_before: Board
    board_after_place: Board
    board_after_clear: Board
    piece_mask: int
    cleared_rows: tuple[int, ...]
    cleared_cols: tuple[int, ...]

    @property
    def lines_cleared(self) -> int:
        return len(self.cleared_rows) + len(self.cleared_cols)


@dataclass(frozen=True)
class Board:
    """Immutable 8x8 Block Blast board backed by a 64-bit integer mask."""

    mask: int = 0

    def __post_init__(self) -> None:
        if self.mask < 0 or self.mask > FULL_BOARD_MASK:
            raise ValueError(f"Board mask out of 64-bit range: {self.mask}")

    @classmethod
    def empty(cls) -> Board:
        return cls(0)

    @classmethod
    def from_lines(cls, lines: Sequence[str]) -> Board:
        """Create a `Board` from 8 lines of 8 characters (`.` or `X`)."""
        if len(lines) != BOARD_SIZE:
            raise ValueError(f"Board must have exactly {BOARD_SIZE} rows, got {len(lines)}.")

        mask = 0
        for r, raw_line in enumerate(lines):
            line = raw_line.strip()
            if len(line) != BOARD_SIZE:
                raise ValueError(
                    f"Board row {r + 1} must have exactly {BOARD_SIZE} characters, got {len(line)}."
                )
            for c, ch in enumerate(line):
                if ch in ("X", "x"):
                    mask |= cell_bit(r, c)
                elif ch == ".":
                    continue
                else:
                    raise ValueError(
                        f"Invalid character '{ch}' on board at row {r + 1}, col {c + 1}."
                    )
        return cls(mask)

    @property
    def filled_count(self) -> int:
        return self.mask.bit_count()

    @property
    def empty_count(self) -> int:
        return CELL_COUNT - self.mask.bit_count()

    def is_occupied(self, row: int, col: int) -> bool:
        if not (0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE):
            raise IndexError(f"Coordinates ({row}, {col}) out of 8x8 bounds.")
        return bool(self.mask & cell_bit(row, col))

    def can_place(self, piece: Piece, row: int, col: int) -> bool:
        if row < 0 or col < 0 or row + piece.height > BOARD_SIZE or col + piece.width > BOARD_SIZE:
            return False
        return (self.mask & piece.mask_at(row, col)) == 0

    def valid_placements(self, piece: Piece) -> list[tuple[int, int, int]]:
        """Return all valid `(row, col, piece_mask)` placements for `piece`."""
        m = self.mask
        return [(r, c, p_mask) for r, c, p_mask in piece.placements if (m & p_mask) == 0]

    def can_place_any(self, piece: Piece) -> bool:
        m = self.mask
        return any((m & p_mask) == 0 for _, _, p_mask in piece.placements)

    def place(self, piece: Piece, row: int, col: int) -> PlacementResult:
        """Place `piece` at `(row, col)` and clear any completed rows/columns."""
        p_mask = piece.mask_at(row, col)
        if self.mask & p_mask:
            raise ValueError(f"Cannot place piece at ({row}, {col}): overlaps existing blocks.")

        after_place_mask, after_clear_mask, cleared_rows, cleared_cols = place_bitmask_detail(
            self.mask, p_mask
        )
        return PlacementResult(
            board_before=self,
            board_after_place=Board(after_place_mask),
            board_after_clear=Board(after_clear_mask),
            piece_mask=p_mask,
            cleared_rows=cleared_rows,
            cleared_cols=cleared_cols,
        )

    def to_lines(self) -> list[str]:
        """Return 8 rows of `.` and `X`."""
        lines: list[str] = []
        for r in range(BOARD_SIZE):
            row_chars = [
                "X" if (self.mask & cell_bit(r, c)) else "." for c in range(BOARD_SIZE)
            ]
            lines.append("".join(row_chars))
        return lines

    def to_ascii(
        self,
        with_axes: bool = True,
        one_based: bool = True,
        highlight_mask: int = 0,
        highlight_char: str = "@",
    ) -> str:
        """Render the board in ASCII, optionally with coordinate axes and highlighted cells."""
        start = 1 if one_based else 0
        out: list[str] = []
        if with_axes:
            col_header = " ".join(str(start + c) for c in range(BOARD_SIZE))
            out.append(f"   {col_header}")
            out.append("  +" + "-" * (BOARD_SIZE * 2 + 1) + "+")

        for r in range(BOARD_SIZE):
            cells: list[str] = []
            for c in range(BOARD_SIZE):
                bit = cell_bit(r, c)
                if highlight_mask & bit:
                    cells.append(highlight_char)
                elif self.mask & bit:
                    cells.append("X")
                else:
                    cells.append(".")
            row_str = " ".join(cells)
            if with_axes:
                out.append(f"{start + r} | {row_str} |")
            else:
                out.append("".join(cells))

        if with_axes:
            out.append("  +" + "-" * (BOARD_SIZE * 2 + 1) + "+")
        return "\n".join(out)


@dataclass(frozen=True)
class GameState:
    """Complete turn state consisting of an 8x8 board and remaining pieces."""

    board: Board
    pieces: tuple[Piece, ...]
    score: int = 0
    combo: int = 0
    lines_cleared_total: int = 0

    @property
    def is_turn_complete(self) -> bool:
        return len(self.pieces) == 0

    def apply_move(
        self, piece_index: int, row: int, col: int
    ) -> tuple[GameState, PlacementResult]:
        """Place `pieces[piece_index]` at `(row, col)` and return the next `GameState`."""
        if not (0 <= piece_index < len(self.pieces)):
            raise IndexError(f"piece_index {piece_index} out of range for {len(self.pieces)} pieces.")

        piece = self.pieces[piece_index]
        result = self.board.place(piece, row, col)
        lines = result.lines_cleared
        new_combo = self.combo + 1 if lines > 0 else 0
        clear_bonus = (10 * lines * (lines + 1) // 2) * max(1, new_combo) if lines > 0 else 0
        new_score = self.score + piece.cell_count + clear_bonus
        remaining = self.pieces[:piece_index] + self.pieces[piece_index + 1 :]

        next_state = GameState(
            board=result.board_after_clear,
            pieces=remaining,
            score=new_score,
            combo=new_combo,
            lines_cleared_total=self.lines_cleared_total + lines,
        )
        return next_state, result


@dataclass(frozen=True)
class MoveStep:
    """One placement step inside a turn solution."""

    step_number: int
    piece_index: int
    piece: Piece
    row: int
    col: int
    placement: PlacementResult


@dataclass(frozen=True)
class TurnPlan:
    """Complete (or best partial) solution plan for a turn."""

    initial_board: Board
    pieces: tuple[Piece, ...]
    steps: tuple[MoveStep, ...]
    final_board: Board
    total_lines_cleared: int
    is_complete: bool
    score: float
    solver_name: str
    elapsed_ms: float
    metadata: dict[str, Any] = field(default_factory=dict)

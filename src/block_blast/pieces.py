"""Standard Block Blast piece catalog for MCTS simulations and testing."""

from __future__ import annotations

import random
from dataclasses import dataclass

from block_blast.models import Piece


@dataclass(frozen=True)
class PieceSpec:
    """Catalog entry with a piece definition and relative sampling weight."""

    piece: Piece
    weight: float


def _make_spec(name: str, lines: list[str], weight: float) -> PieceSpec:
    return PieceSpec(piece=Piece.from_lines(lines, name=name), weight=weight)


STANDARD_PIECE_SPECS: tuple[PieceSpec, ...] = (
    # Single & small lines
    _make_spec("1x1", ["X"], 1.0),
    _make_spec("1x2", ["XX"], 2.0),
    _make_spec("2x1", ["X", "X"], 2.0),
    _make_spec("1x3", ["XXX"], 2.5),
    _make_spec("3x1", ["X", "X", "X"], 2.5),
    _make_spec("1x4", ["XXXX"], 2.0),
    _make_spec("4x1", ["X", "X", "X", "X"], 2.0),
    _make_spec("1x5", ["XXXXX"], 1.5),
    _make_spec("5x1", ["X", "X", "X", "X", "X"], 1.5),
    # Squares & rectangles
    _make_spec("2x2", ["XX", "XX"], 3.0),
    _make_spec("3x3", ["XXX", "XXX", "XXX"], 1.5),
    _make_spec("2x3", ["XXX", "XXX"], 1.5),
    _make_spec("3x2", ["XX", "XX", "XX"], 1.5),
    # Small L (3 cells, 4 rotations)
    _make_spec("L3_TL", ["XX", "X."], 2.0),
    _make_spec("L3_TR", ["XX", ".X"], 2.0),
    _make_spec("L3_BL", ["X.", "XX"], 2.0),
    _make_spec("L3_BR", [".X", "XX"], 2.0),
    # Big L (5 cells, 4 rotations)
    _make_spec("L5_TL", ["XXX", "X..", "X.."], 1.2),
    _make_spec("L5_TR", ["XXX", "..X", "..X"], 1.2),
    _make_spec("L5_BL", ["X..", "X..", "XXX"], 1.2),
    _make_spec("L5_BR", ["..X", "..X", "XXX"], 1.2),
    # J / L tetrominoes (4 cells, 8 orientations)
    _make_spec("L4_1", ["X.", "X.", "XX"], 1.5),
    _make_spec("L4_2", [".X", ".X", "XX"], 1.5),
    _make_spec("L4_3", ["XX", "X.", "X."], 1.5),
    _make_spec("L4_4", ["XX", ".X", ".X"], 1.5),
    _make_spec("L4_5", ["XXX", "X.."], 1.5),
    _make_spec("L4_6", ["XXX", "..X"], 1.5),
    _make_spec("L4_7", ["X..", "XXX"], 1.5),
    _make_spec("L4_8", ["..X", "XXX"], 1.5),
    # T tetrominoes (4 orientations)
    _make_spec("T_D", ["XXX", ".X."], 1.8),
    _make_spec("T_U", [".X.", "XXX"], 1.8),
    _make_spec("T_R", ["X.", "XX", "X."], 1.8),
    _make_spec("T_L", [".X", "XX", ".X"], 1.8),
    # S / Z tetrominoes (4 orientations)
    _make_spec("S_H", [".XX", "XX."], 1.3),
    _make_spec("Z_H", ["XX.", ".XX"], 1.3),
    _make_spec("S_V", ["X.", "XX", ".X"], 1.3),
    _make_spec("Z_V", [".X", "XX", "X."], 1.3),
    # Diagonals (rarer)
    _make_spec("D2_A", ["X.", ".X"], 0.6),
    _make_spec("D2_B", [".X", "X."], 0.6),
    _make_spec("D3_A", ["X..", ".X.", "..X"], 0.5),
    _make_spec("D3_B", ["..X", ".X.", "X.."], 0.5),
)


class PieceCatalog:
    """Weighted catalog of standard Block Blast pieces."""

    def __init__(self, specs: tuple[PieceSpec, ...] = STANDARD_PIECE_SPECS) -> None:
        if not specs:
            raise ValueError("PieceCatalog requires at least one PieceSpec.")
        self.specs = specs
        self._pieces = tuple(spec.piece for spec in specs)
        self._weights = tuple(spec.weight for spec in specs)

    @property
    def pieces(self) -> tuple[Piece, ...]:
        return self._pieces

    def sample_hand(
        self, count: int = 3, rng: random.Random | None = None
    ) -> tuple[Piece, ...]:
        """Sample a random hand of `count` pieces according to catalog weights."""
        generator = rng if rng is not None else random
        return tuple(generator.choices(self._pieces, weights=self._weights, k=count))

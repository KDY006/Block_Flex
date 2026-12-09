"""Block Blast Solver package (Phase 1: Core Solver)."""

from block_blast.heuristics import HeuristicEvaluator, HeuristicWeights
from block_blast.models import (
    BOARD_SIZE,
    Board,
    GameState,
    MoveStep,
    Piece,
    PlacementResult,
    TurnPlan,
)
from block_blast.parser import ParseError, parse_file, parse_text
from block_blast.pieces import PieceCatalog
from block_blast.solver import HeuristicSolver, MCTSSolver, Solver

__all__ = [
    "BOARD_SIZE",
    "Board",
    "GameState",
    "HeuristicEvaluator",
    "HeuristicSolver",
    "HeuristicWeights",
    "MCTSSolver",
    "MoveStep",
    "ParseError",
    "Piece",
    "PieceCatalog",
    "PlacementResult",
    "Solver",
    "TurnPlan",
    "parse_file",
    "parse_text",
]

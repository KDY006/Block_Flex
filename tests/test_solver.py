"""Unit tests for HeuristicSolver, MCTSSolver, and CLI."""

from __future__ import annotations

from pathlib import Path

from block_blast.cli import main as cli_main
from block_blast.formatter import format_plan
from block_blast.heuristics import HeuristicEvaluator
from block_blast.models import Board, GameState, Piece
from block_blast.parser import parse_file
from block_blast.solver import HeuristicSolver, MCTSSolver


EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"


def test_heuristic_solver_finds_critical_piece_order() -> None:
    state = parse_file(EXAMPLES_DIR / "sample_order_matters.txt", require_three_pieces=True)
    solver = HeuristicSolver()
    plan = solver.solve(state)

    assert plan.is_complete
    assert len(plan.steps) == 3
    # Piece 2 (index 1, 3x1) MUST go first at (row=1, col=4) 0-based to clear 3 rows!
    first = plan.steps[0]
    assert first.piece_index == 1
    assert (first.row, first.col) == (1, 4)
    assert first.placement.lines_cleared == 3
    assert plan.total_lines_cleared >= 3


def test_heuristic_solver_on_combo_sample() -> None:
    state = parse_file(EXAMPLES_DIR / "sample_combo.txt", require_three_pieces=True)
    plan = HeuristicSolver().solve(state)

    assert plan.is_complete
    assert len(plan.steps) == 3
    assert plan.elapsed_ms < 500.0


def test_heuristic_solver_empty_board_is_fast() -> None:
    board = Board.empty()
    pieces = (
        Piece.from_lines(["XXX", "XXX", "XXX"]),
        Piece.from_lines(["XXXXX"]),
        Piece.from_lines(["XX", "XX"]),
    )
    plan = HeuristicSolver().solve(GameState(board=board, pieces=pieces))
    assert plan.is_complete
    assert plan.elapsed_ms < 500.0


def test_heuristic_solver_handles_duplicate_pieces() -> None:
    board = Board.empty()
    dot = Piece.from_lines(["XX"])
    plan = HeuristicSolver().solve(GameState(board=board, pieces=(dot, dot, dot)))
    assert plan.is_complete
    assert len(plan.steps) == 3
    assert {s.piece_index for s in plan.steps} == {0, 1, 2}


def test_forced_game_over_returns_best_partial_plan() -> None:
    # Checkerboard: 1x1 fits without clearing any line, while 2x2 and 1x3 can never fit
    lines = ["X.X.X.X." if r % 2 == 0 else ".X.X.X.X" for r in range(8)]
    board = Board.from_lines(lines)
    pieces = (
        Piece.from_lines(["XX", "XX"]),
        Piece.from_lines(["X"]),
        Piece.from_lines(["XXX"]),
    )
    plan = HeuristicSolver().solve(GameState(board=board, pieces=pieces))
    assert not plan.is_complete
    assert len(plan.steps) == 1
    assert plan.steps[0].piece_index == 1
    assert "Không có lời giải" in format_plan(plan)
    assert "Bước 1:" not in format_plan(plan)


def test_pruned_search_retries_before_reporting_no_solution() -> None:
    class PreferFewerClears(HeuristicEvaluator):
        def evaluate_mask_fast(self, mask: int, lines_cleared: int = 0) -> float:
            return -lines_cleared

    sample = parse_file(EXAMPLES_DIR / "sample_order_matters.txt")
    state = GameState(sample.board, sample.pieces[:2])
    evaluator = PreferFewerClears()
    for solver in (
        HeuristicSolver(evaluator=evaluator, beam_width=1),
        MCTSSolver(evaluator=evaluator, heuristic_beam_width=1, num_simulations=12, seed=42),
    ):
        plan = solver.solve(state)
        assert plan.is_complete
        assert plan.steps[0].piece_index == 1
        assert plan.steps[0].placement.cleared_rows == (1, 2, 3)


def test_mcts_solver_reproducible_and_completes_order_matters() -> None:
    state = parse_file(EXAMPLES_DIR / "sample_order_matters.txt", require_three_pieces=True)
    s1 = MCTSSolver(num_simulations=40, rollout_depth=4, time_limit_s=3.0, seed=7)
    s2 = MCTSSolver(num_simulations=40, rollout_depth=4, time_limit_s=3.0, seed=7)

    p1 = s1.solve(state)
    p2 = s2.solve(state)

    assert p1.is_complete
    assert p1.steps[0].piece_index == 1
    assert (p1.steps[0].row, p1.steps[0].col) == (1, 4)
    assert [(s.piece_index, s.row, s.col) for s in p1.steps] == [
        (s.piece_index, s.row, s.col) for s in p2.steps
    ]
    assert p1.metadata["simulations"] > 0


def test_cli_runs_end_to_end(capsys: object) -> None:
    exit_code = cli_main([str(EXAMPLES_DIR / "sample_order_matters.txt"), "--strict-three"])
    assert exit_code == 0

    exit_code_mcts = cli_main(
        [
            str(EXAMPLES_DIR / "sample_combo.txt"),
            "--solver",
            "mcts",
            "--simulations",
            "30",
            "--rollout-depth",
            "3",
            "--seed",
            "1",
        ]
    )
    assert exit_code_mcts == 0
    _ = capsys  # silence unused warning if needed

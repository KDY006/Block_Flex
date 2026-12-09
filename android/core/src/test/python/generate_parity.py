"""Refresh the JVM golden files from the existing Python solver."""
from dataclasses import astuple
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "src"))

from block_blast.heuristics import HeuristicEvaluator, analyze_mask
from block_blast.parser import parse_file
from block_blast.solver import HeuristicSolver, MCTSSolver


def row(*values):
    return "\t".join(str(value) for value in values)


def plan_columns(name, plan):
    actions = ";".join(f"{s.piece_index},{s.row},{s.col}" for s in plan.steps)
    detail = ";".join(
        f"{s.placement.board_after_place.mask:016x},{s.placement.board_after_clear.mask:016x},"
        f"{sum(1 << r for r in s.placement.cleared_rows)},{sum(1 << c for c in s.placement.cleared_cols)}"
        for s in plan.steps
    )
    return row(name, plan.solver_name, f"{plan.final_board.mask:016x}", plan.score,
               plan.total_lines_cleared, plan.is_complete, plan.metadata.get("simulations", 0),
               actions, detail)


def main():
    metrics = []
    solutions = []
    masks = [0, 1 << 63, 0x8000000000000001, 0xAAAAAAAAAAAAAAAA, (1 << 64) - 1]
    for example in sorted((ROOT / "examples").glob("*.txt")):
        state = parse_file(example)
        masks.append(state.board.mask)
        for solver in (HeuristicSolver(), MCTSSolver(
            num_simulations=24, time_limit_s=None, rollout_depth=3, seed=42
        )):
            solutions.append(plan_columns(example.name, solver.solve(state)))

    evaluator = HeuristicEvaluator()
    for mask in masks:
        metrics.append(row(f"{mask:016x}", *astuple(analyze_mask(mask)),
                           evaluator.evaluate_mask(mask, 2), evaluator.evaluate_mask_fast(mask, 2)))

    target = ROOT / "android/core/src/test/resources"
    target.mkdir(parents=True, exist_ok=True)
    for file, rows in (("metrics.tsv", metrics), ("solutions.tsv", solutions)):
        (target / file).write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

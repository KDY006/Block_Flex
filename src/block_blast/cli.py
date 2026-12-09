"""Command-line interface for the Block Blast Solver."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from block_blast.formatter import format_plan
from block_blast.parser import ParseError, parse_file
from block_blast.solver import HeuristicSolver, MCTSSolver, Solver


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="block-blast",
        description="Giải thế cờ Block Blast 8x8 từ file .txt (tối ưu sinh tồn).",
    )
    parser.add_argument(
        "input_file",
        type=Path,
        help="Đường dẫn file .txt chứa bàn cờ 8x8 và các mảnh gạch.",
    )
    parser.add_argument(
        "--solver",
        choices=("heuristic", "mcts"),
        default="heuristic",
        help="Thuật toán giải: 'heuristic' (nhanh <0.1s) hoặc 'mcts' (mô phỏng nhiều lượt). Mặc định: heuristic.",
    )
    parser.add_argument(
        "--simulations",
        type=int,
        default=120,
        help="Số lượt mô phỏng tối đa cho MCTS (mặc định: 120).",
    )
    parser.add_argument(
        "--time-limit",
        type=float,
        default=1.5,
        help="Giới hạn thời gian (giây) cho MCTS (mặc định: 1.5).",
    )
    parser.add_argument(
        "--rollout-depth",
        type=int,
        default=6,
        help="Số lượt tương lai mô phỏng trong mỗi rollout MCTS (mặc định: 6).",
    )
    parser.add_argument(
        "--zero-based",
        action="store_true",
        help="Hiển thị tọa độ bắt đầu từ 0 (0..7) thay vì 1 (1..8).",
    )
    parser.add_argument(
        "--strict-three",
        action="store_true",
        help="Bắt buộc file input phải có đúng 3 mảnh gạch.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Random seed cho MCTS để tái lập kết quả.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    args = build_parser().parse_args(argv)

    try:
        state = parse_file(args.input_file, require_three_pieces=args.strict_three)
    except (FileNotFoundError, ParseError, ValueError) as exc:
        print(f"Lỗi đọc file '{args.input_file}': {exc}", file=sys.stderr)
        return 1

    solver: Solver
    if args.solver == "mcts":
        solver = MCTSSolver(
            num_simulations=args.simulations,
            time_limit_s=args.time_limit,
            rollout_depth=args.rollout_depth,
            seed=args.seed,
        )
    else:
        solver = HeuristicSolver()

    plan = solver.solve(state)
    print(format_plan(plan, one_based=not args.zero_based))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

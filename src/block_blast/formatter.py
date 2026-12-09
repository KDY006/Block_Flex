"""Console ASCII formatting for Block Blast turn solutions."""

from __future__ import annotations

from block_blast.heuristics import analyze_mask
from block_blast.models import Piece, TurnPlan


def _format_pieces_row(pieces: tuple[Piece, ...]) -> list[str]:
    """Format 1..3 pieces side by side for compact console display."""
    if not pieces:
        return []

    max_h = max(p.height for p in pieces)
    blocks: list[list[str]] = []
    for idx, piece in enumerate(pieces, start=1):
        header = f"Mảnh {idx} ({piece.height}x{piece.width})"
        p_lines = piece.to_lines()
        col_w = max(len(header), piece.width)
        padded = [header.ljust(col_w)]
        for r in range(max_h):
            row_str = p_lines[r] if r < len(p_lines) else ""
            padded.append(row_str.ljust(col_w))
        blocks.append(padded)

    return ["   ".join(block[r] for block in blocks) for r in range(max_h + 1)]


def format_plan(plan: TurnPlan, one_based: bool = True) -> str:
    """Format a `TurnPlan` as readable step-by-step Vietnamese instructions."""
    offset = 1 if one_based else 0
    coord_label = "1-based" if one_based else "0-based"
    lines: list[str] = []

    lines.append("=" * 56)
    lines.append(
        f"BLOCK BLAST SOLVER | {plan.solver_name} | {plan.elapsed_ms:.1f} ms | Hệ tọa độ: {coord_label}"
    )
    if plan.is_complete:
        lines.append(
            f"Trạng thái: ĐẶT HẾT {len(plan.pieces)}/{len(plan.pieces)} MẢNH | "
            f"Tổng số đường ăn: {plan.total_lines_cleared}"
        )
    else:
        lines.append(
            f"CẢNH BÁO GAME OVER: Chỉ đặt được tối đa {len(plan.steps)}/{len(plan.pieces)} mảnh | "
            f"Số đường ăn: {plan.total_lines_cleared}"
        )

    if plan.metadata:
        meta_parts: list[str] = []
        if "simulations" in plan.metadata and plan.metadata["simulations"]:
            meta_parts.append(f"Mô phỏng MCTS: {plan.metadata['simulations']}")
        if "avg_turns_survived" in plan.metadata:
            meta_parts.append(
                f"Sống trung bình: {plan.metadata['avg_turns_survived']}/{plan.metadata.get('rollout_depth', '?')} lượt"
            )
        if "full_survival_rate" in plan.metadata:
            pct = float(plan.metadata["full_survival_rate"]) * 100.0
            meta_parts.append(f"Tỷ lệ sống hết rollout: {pct:.1f}%")
        if meta_parts:
            lines.append(" | ".join(meta_parts))

    lines.append("=" * 56)
    lines.append("Các mảnh hiện có:")
    lines.extend(_format_pieces_row(plan.pieces))
    lines.append("")

    if not plan.steps:
        lines.append("Không có nước đi hợp lệ nào trên bàn cờ hiện tại.")
        lines.append(plan.initial_board.to_ascii(with_axes=True, one_based=one_based))
        return "\n".join(lines)

    for step in plan.steps:
        r_disp = step.row + offset
        c_disp = step.col + offset
        piece_num = step.piece_index + 1
        p = step.placement

        lines.append(
            f"Bước {step.step_number}: Đặt Mảnh {piece_num} tại (row={r_disp}, col={c_disp})"
        )
        if p.lines_cleared > 0:
            cleared_desc: list[str] = []
            if p.cleared_rows:
                rows_str = ", ".join(str(r + offset) for r in p.cleared_rows)
                cleared_desc.append(f"Hàng [{rows_str}]")
            if p.cleared_cols:
                cols_str = ", ".join(str(c + offset) for c in p.cleared_cols)
                cleared_desc.append(f"Cột [{cols_str}]")
            lines.append(
                f"  -> Ăn {p.lines_cleared} đường ({'; '.join(cleared_desc)})"
            )
            lines.append("  Vị trí đặt (@ = mảnh mới):")
            lines.append(
                p.board_after_place.to_ascii(
                    with_axes=True,
                    one_based=one_based,
                    highlight_mask=p.piece_mask,
                    highlight_char="@",
                )
            )
            lines.append("  Bàn cờ sau khi ăn gạch:")
            lines.append(p.board_after_clear.to_ascii(with_axes=True, one_based=one_based))
        else:
            lines.append("  -> Không ăn đường nào (@ = mảnh mới):")
            lines.append(
                p.board_after_place.to_ascii(
                    with_axes=True,
                    one_based=one_based,
                    highlight_mask=p.piece_mask,
                    highlight_char="@",
                )
            )
        lines.append("")

    metrics = analyze_mask(plan.final_board.mask)
    lines.append("-" * 56)
    lines.append(
        f"Đánh giá bàn cờ cuối: Ô trống={metrics.empty_count}/64 | "
        f"Chỗ 3x3={metrics.fit_3x3} | Chỗ 1x5={metrics.fit_1x5} | "
        f"Chỗ 5x1={metrics.fit_5x1} | Lỗ kẹt 1x1={metrics.isolated_holes}"
    )
    lines.append("-" * 56)
    return "\n".join(lines)

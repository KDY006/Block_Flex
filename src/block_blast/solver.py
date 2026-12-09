"""Search algorithms (HeuristicSolver and MCTSSolver) for Block Blast."""

from __future__ import annotations

import math
import random
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

from block_blast.heuristics import HeuristicEvaluator
from block_blast.models import (
    GameState,
    MoveStep,
    Piece,
    TurnPlan,
    place_bitmask,
)
from block_blast.pieces import PieceCatalog


@dataclass(frozen=True)
class _CandidatePath:
    """Compact internal representation of a multi-step placement sequence."""

    actions: tuple[tuple[int, int, int], ...]  # (piece_index, row, col)
    final_mask: int
    total_lines_cleared: int
    score: float


class Solver(ABC):
    """Abstract base class for Block Blast turn solvers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable solver identifier."""

    @abstractmethod
    def solve(self, state: GameState) -> TurnPlan:
        """Compute the best placement plan for the pieces in `state`."""


def _reconstruct_plan(
    state: GameState,
    candidate: _CandidatePath,
    solver_name: str,
    elapsed_ms: float,
    metadata: dict[str, object] | None = None,
) -> TurnPlan:
    """Expand a compact `_CandidatePath` into a rich `TurnPlan` with `MoveStep` details."""
    current_board = state.board
    steps: list[MoveStep] = []
    total_lines = 0

    for step_num, (piece_idx, row, col) in enumerate(candidate.actions, start=1):
        piece = state.pieces[piece_idx]
        placement = current_board.place(piece, row, col)
        total_lines += placement.lines_cleared
        steps.append(
            MoveStep(
                step_number=step_num,
                piece_index=piece_idx,
                piece=piece,
                row=row,
                col=col,
                placement=placement,
            )
        )
        current_board = placement.board_after_clear

    return TurnPlan(
        initial_board=state.board,
        pieces=state.pieces,
        steps=tuple(steps),
        final_board=current_board,
        total_lines_cleared=total_lines,
        is_complete=len(steps) == len(state.pieces),
        score=candidate.score,
        solver_name=solver_name,
        elapsed_ms=elapsed_ms,
        metadata=metadata or {},
    )


def _search_turn_candidates(
    board_mask: int,
    pieces: tuple[Piece, ...],
    evaluator: HeuristicEvaluator,
    beam_width: int | None = 250,
) -> tuple[list[_CandidatePath], _CandidatePath | None]:
    """Search placements for all permutations of `pieces`.

    Uses layer-by-layer expansion with exact `(board_mask, used_mask)` transposition
    deduplication. When `beam_width` is set and an intermediate layer exceeds it,
    only the top `beam_width` intermediate states (by fast heuristic) are expanded.
    If that pruned search finds no full plan, verify feasibility without pruning.

    Returns:
        (complete_candidates_sorted_desc, best_partial_candidate_if_incomplete)
    """
    n_pieces = len(pieces)
    if n_pieces == 0:
        raise ValueError("At least one piece is required to search.")

    # Map identical piece shapes to avoid symmetrical duplicate states across permutations
    shape_to_id: dict[tuple[tuple[int, int], ...], int] = {}
    shape_ids: list[int] = []
    for p in pieces:
        if p.cells not in shape_to_id:
            shape_to_id[p.cells] = len(shape_to_id)
        shape_ids.append(shape_to_id[p.cells])

    # Layer entry: key = (mask, used_mask) -> (lines_cleared, actions, heuristic_est)
    current_layer: dict[tuple[int, int], tuple[int, tuple[tuple[int, int, int], ...]]] = {
        (board_mask, 0): (0, ())
    }

    best_partial: _CandidatePath | None = None
    eval_fast = evaluator.evaluate_mask_fast
    pruned = False

    for depth in range(n_pieces):
        next_layer: dict[tuple[int, int], tuple[int, tuple[tuple[int, int, int], ...]]] = {}
        is_final_step = depth == n_pieces - 1

        for (cur_mask, used_mask), (cur_lines, actions) in current_layer.items():
            tried_shapes: set[int] = set()
            for piece_idx in range(n_pieces):
                bit = 1 << piece_idx
                if used_mask & bit:
                    continue
                s_id = shape_ids[piece_idx]
                if s_id in tried_shapes:
                    continue
                tried_shapes.add(s_id)

                new_used = used_mask | bit
                piece = pieces[piece_idx]
                for r, c, p_mask in piece.placements:
                    if cur_mask & p_mask:
                        continue
                    nxt_mask, cleared = place_bitmask(cur_mask, p_mask)
                    nxt_lines = cur_lines + cleared

                    # On the final step, all pieces are used -> key only by nxt_mask
                    dedup_key = (nxt_mask, 0) if is_final_step else (nxt_mask, new_used)
                    prev = next_layer.get(dedup_key)
                    if prev is None or nxt_lines > prev[0]:
                        next_layer[dedup_key] = (
                            nxt_lines,
                            actions + ((piece_idx, r, c),),
                        )

        if not next_layer:
            if pruned:
                return _search_turn_candidates(board_mask, pieces, evaluator, beam_width=None)
            # Forced Game Over before placing all pieces; pick best partial from current_layer
            for (cur_mask, _), (cur_lines, actions) in current_layer.items():
                score = evaluator.evaluate_mask(cur_mask, lines_cleared=cur_lines)
                cand = _CandidatePath(
                    actions=actions,
                    final_mask=cur_mask,
                    total_lines_cleared=cur_lines,
                    score=score,
                )
                if (
                    best_partial is None
                    or len(cand.actions) > len(best_partial.actions)
                    or (len(cand.actions) == len(best_partial.actions) and cand.score > best_partial.score)
                ):
                    best_partial = cand
            return [], best_partial

        if not is_final_step and beam_width is not None and len(next_layer) > beam_width:
            pruned = True
            scored_items = sorted(
                next_layer.items(),
                key=lambda item: eval_fast(item[0][0], lines_cleared=item[1][0]),
                reverse=True,
            )[:beam_width]
            current_layer = dict(scored_items)
        else:
            current_layer = next_layer

    # Score all unique final board states with the full evaluator
    candidates: list[_CandidatePath] = []
    for (final_mask, _), (total_lines, actions) in current_layer.items():
        score = evaluator.evaluate_mask(final_mask, lines_cleared=total_lines)
        candidates.append(
            _CandidatePath(
                actions=actions,
                final_mask=final_mask,
                total_lines_cleared=total_lines,
                score=score,
            )
        )

    candidates.sort(key=lambda c: c.score, reverse=True)
    return candidates, None


class HeuristicSolver(Solver):
    """Fast turn solver evaluating all piece orders with survival heuristics."""

    def __init__(
        self,
        evaluator: HeuristicEvaluator | None = None,
        beam_width: int | None = 250,
    ) -> None:
        self.evaluator = evaluator or HeuristicEvaluator()
        self.beam_width = beam_width

    @property
    def name(self) -> str:
        return "HeuristicSolver"

    def solve(self, state: GameState) -> TurnPlan:
        if not state.pieces:
            raise ValueError("GameState must contain at least 1 piece to solve.")

        t0 = time.perf_counter()
        candidates, best_partial = _search_turn_candidates(
            board_mask=state.board.mask,
            pieces=state.pieces,
            evaluator=self.evaluator,
            beam_width=self.beam_width,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        if candidates:
            best = candidates[0]
            return _reconstruct_plan(
                state=state,
                candidate=best,
                solver_name=self.name,
                elapsed_ms=elapsed_ms,
                metadata={"unique_final_boards": len(candidates)},
            )

        assert best_partial is not None
        return _reconstruct_plan(
            state=state,
            candidate=best_partial,
            solver_name=self.name,
            elapsed_ms=elapsed_ms,
            metadata={"forced_game_over": True},
        )


def _fast_rollout_turn(
    board_mask: int,
    hand: tuple[Piece, ...],
    evaluator: HeuristicEvaluator,
    beam_width: int = 4,
) -> tuple[bool, int]:
    """Fast beam-search turn simulator used inside MCTS rollouts.

    Returns:
        (survived_full_turn, next_board_mask)
    """
    n_pieces = len(hand)
    current_layer: dict[tuple[int, int], int] = {(board_mask, 0): 0}
    eval_fast = evaluator.evaluate_mask_fast

    for depth in range(n_pieces):
        next_layer: dict[tuple[int, int], int] = {}
        is_final = depth == n_pieces - 1

        for (cur_mask, used_mask), cur_lines in current_layer.items():
            for piece_idx in range(n_pieces):
                bit = 1 << piece_idx
                if used_mask & bit:
                    continue
                new_used = used_mask | bit
                piece = hand[piece_idx]
                for _, _, p_mask in piece.placements:
                    if cur_mask & p_mask:
                        continue
                    nxt_mask, cleared = place_bitmask(cur_mask, p_mask)
                    nxt_lines = cur_lines + cleared
                    key = (nxt_mask, 0) if is_final else (nxt_mask, new_used)
                    prev_lines = next_layer.get(key)
                    if prev_lines is None or nxt_lines > prev_lines:
                        next_layer[key] = nxt_lines

        if not next_layer:
            return False, board_mask

        if is_final:
            best_mask = max(
                next_layer.items(),
                key=lambda item: eval_fast(item[0][0], lines_cleared=item[1]),
            )[0][0]
            return True, best_mask

        if len(next_layer) > beam_width:
            top_items = sorted(
                next_layer.items(),
                key=lambda item: eval_fast(item[0][0], lines_cleared=item[1]),
                reverse=True,
            )[:beam_width]
            current_layer = dict(top_items)
        else:
            current_layer = next_layer

    return False, board_mask


class MCTSSolver(Solver):
    """Monte Carlo Tree Search solver simulating future random turns for survival."""

    def __init__(
        self,
        evaluator: HeuristicEvaluator | None = None,
        catalog: PieceCatalog | None = None,
        num_simulations: int = 120,
        time_limit_s: float | None = 1.5,
        rollout_depth: int = 6,
        top_k_candidates: int = 12,
        exploration_c: float = 0.7,
        heuristic_beam_width: int | None = 250,
        seed: int | None = None,
    ) -> None:
        self.evaluator = evaluator or HeuristicEvaluator()
        self.catalog = catalog or PieceCatalog()
        self.num_simulations = num_simulations
        self.time_limit_s = time_limit_s
        self.rollout_depth = rollout_depth
        self.top_k_candidates = top_k_candidates
        self.exploration_c = exploration_c
        self.heuristic_beam_width = heuristic_beam_width
        self.seed = seed

    @property
    def name(self) -> str:
        return "MCTSSolver"

    def _simulate_survival(
        self, start_mask: int, hands: list[tuple[Piece, ...]]
    ) -> tuple[float, int, bool]:
        """Roll out `rollout_depth` future 3-piece turns from `start_mask`."""
        mask = start_mask
        turns_survived = 0

        for hand in hands:
            ok, mask = _fast_rollout_turn(mask, hand, self.evaluator, beam_width=2)
            if not ok:
                reward = turns_survived / self.rollout_depth
                return reward, turns_survived, False
            turns_survived += 1

        health = self.evaluator.evaluate_mask_fast(mask, lines_cleared=0)
        health_bonus = 0.1 / (1.0 + math.exp(-health / 40.0))
        return 1.0 + health_bonus, turns_survived, True

    def solve(self, state: GameState) -> TurnPlan:
        if not state.pieces:
            raise ValueError("GameState must contain at least 1 piece to solve.")

        t0 = time.perf_counter()
        candidates, best_partial = _search_turn_candidates(
            board_mask=state.board.mask,
            pieces=state.pieces,
            evaluator=self.evaluator,
            beam_width=self.heuristic_beam_width,
        )

        if not candidates:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            assert best_partial is not None
            return _reconstruct_plan(
                state=state,
                candidate=best_partial,
                solver_name=self.name,
                elapsed_ms=elapsed_ms,
                metadata={"forced_game_over": True, "simulations": 0},
            )

        top_candidates = candidates[: self.top_k_candidates]
        if len(top_candidates) == 1:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return _reconstruct_plan(
                state=state,
                candidate=top_candidates[0],
                solver_name=self.name,
                elapsed_ms=elapsed_ms,
                metadata={"simulations": 0, "candidates": 1},
            )

        n_arms = len(top_candidates)
        visits = [0] * n_arms
        total_rewards = [0.0] * n_arms
        total_turns = [0] * n_arms
        full_survivals = [0] * n_arms

        # Common Random Numbers: the k-th visit to any arm shares the same future hand sequence,
        # drastically reducing variance when comparing candidate moves.
        rng = random.Random(self.seed)
        shared_futures: list[list[tuple[Piece, ...]]] = []
        sims_run = 0

        for sim_idx in range(self.num_simulations):
            if self.time_limit_s is not None and (time.perf_counter() - t0) >= self.time_limit_s:
                if sim_idx >= n_arms:
                    break

            if sim_idx < n_arms:
                arm = sim_idx
            else:
                log_total = math.log(sim_idx)
                best_ucb = -float("inf")
                arm = 0
                for idx in range(n_arms):
                    mean_r = total_rewards[idx] / visits[idx]
                    ucb = mean_r + self.exploration_c * math.sqrt(log_total / visits[idx])
                    if ucb > best_ucb:
                        best_ucb = ucb
                        arm = idx

            visit_k = visits[arm]
            while len(shared_futures) <= visit_k:
                shared_futures.append(
                    [self.catalog.sample_hand(3, rng=rng) for _ in range(self.rollout_depth)]
                )

            reward, turns, survived_all = self._simulate_survival(
                top_candidates[arm].final_mask, shared_futures[visit_k]
            )
            visits[arm] += 1
            total_rewards[arm] += reward
            total_turns[arm] += turns
            if survived_all:
                full_survivals[arm] += 1
            sims_run += 1

        # Select candidate maximizing average survival + subtle heuristic prior tie-breaker
        max_h = max(c.score for c in top_candidates)
        min_h = min(c.score for c in top_candidates)
        h_span = max(1e-6, max_h - min_h)

        best_idx = max(
            range(n_arms),
            key=lambda i: (
                (total_rewards[i] / visits[i]) if visits[i] > 0 else -1.0
            )
            + 0.02 * ((top_candidates[i].score - min_h) / h_span),
        )
        best_cand = top_candidates[best_idx]
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        best_visits = max(1, visits[best_idx])
        metadata = {
            "simulations": sims_run,
            "candidates": n_arms,
            "rollout_depth": self.rollout_depth,
            "avg_turns_survived": round(total_turns[best_idx] / best_visits, 2),
            "full_survival_rate": round(full_survivals[best_idx] / best_visits, 3),
            "heuristic_score": round(best_cand.score, 2),
        }
        return _reconstruct_plan(
            state=state,
            candidate=best_cand,
            solver_name=self.name,
            elapsed_ms=elapsed_ms,
            metadata=metadata,
        )

from __future__ import annotations

from typing import Any

import numpy as np
from rapidfuzz.distance import Levenshtein
from scipy.stats import kendalltau

from parser_eval.schemas import MatchedPair

__all__ = [
    "MAIN_BODY_FLOW_CATEGORIES",
    "sequence_edit_distance",
    "eval_reading_order",
]

MAIN_BODY_FLOW_CATEGORIES = {
    "title", "text_block", "table", "figure", "equation_isolated", "code_txt",
    "table_caption", "figure_caption", "table_footnote", "figure_footnote", "page_footnote",
}


def sequence_edit_distance(gt_seq: list[int], pred_seq: list[int]) -> float:
    """
    Computes element-level Normalized Edit Distance between two integer reading-order sequences.
    """
    if gt_seq == pred_seq:
        return 0.0
    max_len = max(len(gt_seq), len(pred_seq))
    if max_len == 0:
        return 0.0
    dist = Levenshtein.distance(gt_seq, pred_seq)
    return float(dist) / float(max_len)


def eval_reading_order(matched_pairs: list[MatchedPair]) -> dict[str, Any]:
    """
    Evaluates main-body reading order on matched pairs:
      - Filters out running chrome (header, footer, page_number, ignore)
      - Sorts matched body pairs by gt.reading_order vs. pred.reading_order
      - Computes element-level Normalized Edit Distance and Kendall's Tau
    """
    body_pairs = [m for m in matched_pairs if m.gt.category in MAIN_BODY_FLOW_CATEGORIES]
    n = len(body_pairs)
    if n <= 1:
        return {
            "num_body_blocks": n,
            "read_order_edit_dist": 0.0,
            "read_order_sim": 1.0,
            "kendall_tau": 1.0,
        }

    gt_ordered = sorted(
        enumerate(body_pairs),
        key=lambda item: (
            item[1].gt.reading_order if item[1].gt.reading_order >= 0 else 10**9,
            item[1].gt.bbox[1],
            item[1].gt.bbox[0],
        ),
    )
    gt_seq = [idx for idx, _ in gt_ordered]

    pred_ordered = sorted(
        enumerate(body_pairs),
        key=lambda item: (
            item[1].pred.reading_order if item[1].pred.reading_order >= 0 else 10**9,
            item[1].pred.bbox[1],
            item[1].pred.bbox[0],
        ),
    )
    pred_seq = [idx for idx, _ in pred_ordered]

    ro_edit_dist = sequence_edit_distance(gt_seq, pred_seq)

    gt_rank_pos = {block_idx: rank for rank, block_idx in enumerate(gt_seq)}
    pred_rank_pos = {block_idx: rank for rank, block_idx in enumerate(pred_seq)}
    tau_val, _ = kendalltau(
        [gt_rank_pos[i] for i in range(n)],
        [pred_rank_pos[i] for i in range(n)],
    )
    tau_clean = float(tau_val) if not np.isnan(tau_val) else 1.0

    return {
        "num_body_blocks": n,
        "read_order_edit_dist": round(ro_edit_dist, 6),
        "read_order_sim": round(1.0 - ro_edit_dist, 6),
        "kendall_tau": round(tau_clean, 6),
    }
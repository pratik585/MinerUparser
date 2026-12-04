from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np
from scipy.optimize import linear_sum_assignment

from parser_eval.alignment.geometry import bbox_area, compute_iop, compute_iou
from parser_eval.alignment.merging import merge_split_gts, merge_split_predictions
from parser_eval.schemas import DocumentBlock, MatchedPair, PageAlignmentResult

__all__ = [
    "CHROME_CATEGORIES",
    "align_page_blocks",
    "compute_page_layout_metrics",
    "align_corpus",
]

CHROME_CATEGORIES = {"header", "footer", "page_number", "abandon", "ignore"}


def _safe_prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    """Computes (Precision, Recall, F1) safely without zero-division errors."""
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    return round(prec, 4), round(rec, 4), round(f1, 4)


def compute_page_layout_metrics(res: PageAlignmentResult) -> dict[str, float | int]:
    """
    Computes three complementary layout detection metric views for a single page:
      1. Spatial (category-agnostic localization TP/FP/FN)
      2. Strict Category (requires both IoU match AND exact category agreement)
      3. Body-Only (filters out running headers, footers, and page numbers)
    """
    spatial_tp = len(res.matched_pairs)
    spatial_fp = len(res.unmatched_pred)
    spatial_fn = len(res.unmatched_gt)
    sp_prec, sp_rec, sp_f1 = _safe_prf(spatial_tp, spatial_fp, spatial_fn)

    cat_tp = sum(1 for m in res.matched_pairs if m.category_matched)
    cat_mismatch = spatial_tp - cat_tp
    strict_fp = spatial_fp + cat_mismatch
    strict_fn = spatial_fn + cat_mismatch
    st_prec, st_rec, st_f1 = _safe_prf(cat_tp, strict_fp, strict_fn)

    body_tp = sum(1 for m in res.matched_pairs if m.gt.category not in CHROME_CATEGORIES)
    body_fp = sum(1 for p in res.unmatched_pred if p.category not in CHROME_CATEGORIES)
    body_fn = sum(1 for g in res.unmatched_gt if g.category not in CHROME_CATEGORIES)
    bd_prec, bd_rec, bd_f1 = _safe_prf(body_tp, body_fp, body_fn)

    mean_iou = round(float(np.mean([m.iou for m in res.matched_pairs])), 4) if res.matched_pairs else 0.0

    return {
        "tp": spatial_tp,
        "fp": spatial_fp,
        "fn": spatial_fn,
        "spatial_precision": sp_prec,
        "spatial_recall": sp_rec,
        "spatial_f1": sp_f1,
        "strict_category_precision": st_prec,
        "strict_category_recall": st_rec,
        "strict_category_f1": st_f1,
        "body_only_precision": bd_prec,
        "body_only_recall": bd_rec,
        "body_only_f1": bd_f1,
        "mean_iou": mean_iou,
    }


def align_page_blocks(
    page_key: str,
    gt_blocks: list[DocumentBlock],
    pred_blocks: list[DocumentBlock],
    standard_iou_thresh: float = 0.50,
    tiny_iou_thresh: float = 0.30,
    tiny_area_cutoff: float = 0.002,
    tight_iop_thresh: float = 0.85,
    iop_merge_thresh: float = 0.70,
    iog_merge_thresh: float = 0.70,
    min_merged_iou: float = 0.50,
    category_tie_bonus: float = 0.05,
) -> PageAlignmentResult:
    """
    Performs bidirectional-merged, category-agnostic 1-to-1 bipartite matching on a page.
    """
    raw_valid_gt = [b for b in gt_blocks if bbox_area(b.bbox) > 1e-9]
    raw_valid_pred = [b for b in pred_blocks if bbox_area(b.bbox) > 1e-9]

    effective_pred, pred_merge_count = merge_split_predictions(
        raw_valid_gt,
        raw_valid_pred,
        iop_threshold=iop_merge_thresh,
        min_merged_iou=min_merged_iou,
    )
    effective_gt, gt_merge_count = merge_split_gts(
        raw_valid_gt,
        effective_pred,
        iog_threshold=iog_merge_thresh,
        min_merged_iou=min_merged_iou,
    )

    active_gt_count = sum(1 for b in effective_gt if not b.ignore)
    pred_count = len(effective_pred)

    if not effective_gt or not effective_pred:
        res = PageAlignmentResult(
            page_key=page_key,
            matched_pairs=[],
            unmatched_gt=[b for b in effective_gt if not b.ignore],
            unmatched_pred=list(effective_pred),
            ignored_matches=0,
            merged_pred_groups=pred_merge_count,
            merged_gt_groups=gt_merge_count,
            total_active_gt=active_gt_count,
            total_pred_after_merge=pred_count,
        )
        res.layout_metrics = compute_page_layout_metrics(res)
        return res

    num_gt = len(effective_gt)
    num_pred = len(effective_pred)

    INVALID_COST = 1e6
    cost_matrix = np.full((num_gt, num_pred), INVALID_COST, dtype=np.float64)
    iou_matrix = np.zeros((num_gt, num_pred), dtype=np.float64)

    for i, gt in enumerate(effective_gt):
        gt_area = bbox_area(gt.bbox)
        for j, pred in enumerate(effective_pred):
            iou = compute_iou(gt.bbox, pred.bbox)
            iou_matrix[i, j] = iou

            pred_area = bbox_area(pred.bbox)
            is_tiny = min(gt_area, pred_area) < tiny_area_cutoff
            required_thresh = tiny_iou_thresh if is_tiny else standard_iou_thresh

            is_tight_contained = (
                gt.category == pred.category
                and is_tiny
                and compute_iop(gt.bbox, pred.bbox) >= tight_iop_thresh
                and iou >= 0.20
            )

            if iou >= required_thresh or is_tight_contained:
                bonus = category_tie_bonus if gt.category == pred.category else 0.0
                cost_matrix[i, j] = -(iou + bonus)

    row_indices, col_indices = linear_sum_assignment(cost_matrix)

    matched_pairs: list[MatchedPair] = []
    matched_gt_idx: set[int] = set()
    matched_pred_idx: set[int] = set()
    ignored_matches = 0

    for r, c in zip(row_indices, col_indices):
        if cost_matrix[r, c] >= INVALID_COST:
            continue

        gt_block = effective_gt[r]
        pred_block = effective_pred[c]
        iou_val = float(iou_matrix[r, c])

        matched_gt_idx.add(int(r))
        matched_pred_idx.add(int(c))

        if gt_block.ignore:
            ignored_matches += 1
            continue

        matched_pairs.append(
            MatchedPair(
                gt=gt_block,
                pred=pred_block,
                iou=iou_val,
                category_matched=(gt_block.category == pred_block.category),
            )
        )

    unmatched_gt = [
        effective_gt[i] for i in range(num_gt)
        if i not in matched_gt_idx and not effective_gt[i].ignore
    ]
    unmatched_pred = [
        effective_pred[j] for j in range(num_pred)
        if j not in matched_pred_idx
    ]

    result = PageAlignmentResult(
        page_key=page_key,
        matched_pairs=matched_pairs,
        unmatched_gt=unmatched_gt,
        unmatched_pred=unmatched_pred,
        ignored_matches=ignored_matches,
        merged_pred_groups=pred_merge_count,
        merged_gt_groups=gt_merge_count,
        total_active_gt=active_gt_count,
        total_pred_after_merge=pred_count,
    )

    assert len(result.matched_pairs) + len(result.unmatched_gt) + result.ignored_matches == result.total_active_gt, (
        f"GT conservation failed on {page_key}"
    )
    assert len(result.matched_pairs) + len(result.unmatched_pred) + result.ignored_matches == result.total_pred_after_merge, (
        f"Pred conservation failed on {page_key}"
    )

    result.layout_metrics = compute_page_layout_metrics(result)
    return result


def align_corpus(
    gt_pages: dict[str, list[DocumentBlock]],
    pred_pages: dict[str, list[DocumentBlock]],
    align_cfg: dict[str, Any] | None = None,
) -> tuple[dict[str, PageAlignmentResult], dict[str, Any]]:
    """Runs block alignment across all shared page keys and returns (page_results, corpus_summary)."""
    cfg = align_cfg or {}
    page_results: dict[str, PageAlignmentResult] = {}

    total_tp = total_fp = total_fn = total_cat_agreed = 0
    total_pred_merges = total_gt_merges = 0
    all_ious: list[float] = []
    confusion_counter: Counter[tuple[str, str]] = Counter()

    for page_key in sorted(set(gt_pages) & set(pred_pages)):
        res = align_page_blocks(
            page_key=page_key,
            gt_blocks=gt_pages[page_key],
            pred_blocks=pred_pages[page_key],
            standard_iou_thresh=float(cfg.get("standard_iou_thresh", 0.50)),
            tiny_iou_thresh=float(cfg.get("tiny_iou_thresh", 0.30)),
            tiny_area_cutoff=float(cfg.get("tiny_area_cutoff", 0.002)),
            tight_iop_thresh=float(cfg.get("tight_iop_thresh", 0.85)),
            iop_merge_thresh=float(cfg.get("iop_merge_thresh", 0.70)),
            iog_merge_thresh=float(cfg.get("iog_merge_thresh", 0.70)),
            min_merged_iou=float(cfg.get("min_merged_iou", 0.50)),
            category_tie_bonus=float(cfg.get("category_tie_bonus", 0.05)),
        )
        page_results[page_key] = res

        total_tp += len(res.matched_pairs)
        total_fp += len(res.unmatched_pred)
        total_fn += len(res.unmatched_gt)
        total_pred_merges += res.merged_pred_groups
        total_gt_merges += res.merged_gt_groups

        for pair in res.matched_pairs:
            all_ious.append(pair.iou)
            if pair.category_matched:
                total_cat_agreed += 1
            else:
                confusion_counter[(pair.gt.category, pair.pred.category)] += 1

    precision = total_tp / (total_tp + total_fp) if (total_tp + total_fp) else 0.0
    recall = total_tp / (total_tp + total_fn) if (total_tp + total_fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    summary = {
        "matched_pairs": total_tp,
        "unmatched_gt": total_fn,
        "unmatched_pred": total_fp,
        "merged_pred_groups": total_pred_merges,
        "merged_gt_groups": total_gt_merges,
        "spatial_precision": round(precision, 4),
        "spatial_recall": round(recall, 4),
        "spatial_f1": round(f1, 4),
        "mean_iou": round(float(np.mean(all_ious)), 4) if all_ious else 0.0,
        "median_iou": round(float(np.median(all_ious)), 4) if all_ious else 0.0,
        "category_agreement_rate": round(total_cat_agreed / total_tp, 4) if total_tp else 0.0,
        "cross_category_counts": {f"{g}->{p}": c for (g, p), c in confusion_counter.most_common()},
    }
    return page_results, summary
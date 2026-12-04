from __future__ import annotations

from dataclasses import replace

from parser_eval.alignment.geometry import bbox_area, compute_iog, compute_iop, compute_iou
from parser_eval.schemas import DocumentBlock

__all__ = [
    "merge_split_predictions",
    "merge_split_gts",
]


def _resolve_merged_gt_category(frags: list[DocumentBlock]) -> str:
    """Chooses the dominant semantic category when merging multiple GT blocks into one."""
    cats = {f.category for f in frags}
    if "equation_isolated" in cats:
        return "equation_isolated"
    if "table" in cats:
        return "table"
    if "figure" in cats:
        return "figure"
    if "text_block" in cats:
        return "text_block"
    return frags[0].category


def merge_split_predictions(
    gt_blocks: list[DocumentBlock],
    pred_blocks: list[DocumentBlock],
    iop_threshold: float = 0.70,
    min_merged_iou: float = 0.50,
) -> tuple[list[DocumentBlock], int]:
    """
    Direction 1 (Many Preds -> 1 GT):
    Merges 2+ predicted fragments contained inside a single GT block when their union improves IoU.
    """
    used_pred_indices: set[int] = set()
    merged_blocks: list[DocumentBlock] = []
    merge_count = 0

    for gt in gt_blocks:
        if gt.ignore or bbox_area(gt.bbox) <= 1e-9:
            continue

        candidate_indices = [
            idx for idx, p in enumerate(pred_blocks)
            if idx not in used_pred_indices
            and bbox_area(p.bbox) > 1e-9
            and compute_iop(gt.bbox, p.bbox) >= iop_threshold
        ]

        if len(candidate_indices) >= 2:
            frags_sorted = sorted([pred_blocks[i] for i in candidate_indices], key=lambda b: b.reading_order)
            union_bbox = (
                min(f.bbox[0] for f in frags_sorted),
                min(f.bbox[1] for f in frags_sorted),
                max(f.bbox[2] for f in frags_sorted),
                max(f.bbox[3] for f in frags_sorted),
            )
            union_iou = compute_iou(gt.bbox, union_bbox)
            best_single_iou = max(compute_iou(gt.bbox, f.bbox) for f in frags_sorted)

            if union_iou >= min_merged_iou and union_iou > best_single_iou:
                primary = frags_sorted[0]
                virtual_pred = replace(
                    primary,
                    block_id="+".join(f.block_id for f in frags_sorted),
                    bbox=union_bbox,
                    text=" ".join(f.text for f in frags_sorted if f.text) or None,
                    latex=" ".join(f.latex for f in frags_sorted if f.latex) or None,
                    html="\n".join(f.html for f in frags_sorted if f.html) or None,
                )
                merged_blocks.append(virtual_pred)
                used_pred_indices.update(candidate_indices)
                merge_count += 1

    for idx, p in enumerate(pred_blocks):
        if idx not in used_pred_indices:
            merged_blocks.append(p)

    return merged_blocks, merge_count


def merge_split_gts(
    gt_blocks: list[DocumentBlock],
    pred_blocks: list[DocumentBlock],
    iog_threshold: float = 0.70,
    min_merged_iou: float = 0.50,
) -> tuple[list[DocumentBlock], int]:
    """
    Direction 2 (Many GTs -> 1 Pred):
    Merges 2+ active GT blocks contained inside a single predicted block when their union improves IoU
    (e.g., GT equation_isolated + equation_caption inside 1 MinerU equation block, or merged paragraphs).
    """
    used_gt_indices: set[int] = set()
    merged_gts: list[DocumentBlock] = []
    merge_count = 0

    for pred in pred_blocks:
        if pred.ignore or bbox_area(pred.bbox) <= 1e-9:
            continue

        candidate_indices = [
            idx for idx, g in enumerate(gt_blocks)
            if idx not in used_gt_indices
            and not g.ignore
            and bbox_area(g.bbox) > 1e-9
            and compute_iog(g.bbox, pred.bbox) >= iog_threshold
        ]

        if len(candidate_indices) >= 2:
            frags_sorted = sorted([gt_blocks[i] for i in candidate_indices], key=lambda b: b.reading_order)
            union_bbox = (
                min(f.bbox[0] for f in frags_sorted),
                min(f.bbox[1] for f in frags_sorted),
                max(f.bbox[2] for f in frags_sorted),
                max(f.bbox[3] for f in frags_sorted),
            )
            union_iou = compute_iou(union_bbox, pred.bbox)
            best_single_iou = max(compute_iou(f.bbox, pred.bbox) for f in frags_sorted)

            if union_iou >= min_merged_iou and union_iou > best_single_iou:
                resolved_cat = _resolve_merged_gt_category(frags_sorted)

                if resolved_cat == "equation_isolated":
                    eq_parts = [f.latex for f in frags_sorted if f.latex]
                    cap_parts = [f.text.strip("()") for f in frags_sorted if f.category == "equation_caption" and f.text]
                    combined_latex = " ".join(eq_parts)
                    if cap_parts:
                        combined_latex = f"{combined_latex} \\tag{{{cap_parts[0]}}}"
                    combined_text = None
                else:
                    combined_latex = " ".join(f.latex for f in frags_sorted if f.latex) or None
                    combined_text = " ".join(f.text for f in frags_sorted if f.text) or None

                primary = frags_sorted[0]
                virtual_gt = replace(
                    primary,
                    block_id="+".join(f.block_id for f in frags_sorted),
                    category=resolved_cat,
                    bbox=union_bbox,
                    text=combined_text,
                    latex=combined_latex or None,
                    html="\n".join(f.html for f in frags_sorted if f.html) or None,
                )
                merged_gts.append(virtual_gt)
                used_gt_indices.update(candidate_indices)
                merge_count += 1

    for idx, g in enumerate(gt_blocks):
        if idx not in used_gt_indices:
            merged_gts.append(g)

    return merged_gts, merge_count
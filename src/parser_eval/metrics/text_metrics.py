from __future__ import annotations

from typing import Any, Optional

from bs4 import BeautifulSoup
from rapidfuzz.distance import Levenshtein

from parser_eval.schemas import DocumentBlock

__all__ = [
    "normalized_edit_distance",
    "extract_table_linear_text",
    "eval_text_pair",
]


def normalized_edit_distance(gt_str: str, pred_str: str) -> float:
    """
    Computes Normalized Edit Distance (NED) in [0.0, 1.0] (lower is better: 0.0 = exact match).
    Formula: Levenshtein(gt, pred) / max(|gt|, |pred|)
    """
    if gt_str == pred_str:
        return 0.0
    max_len = max(len(gt_str), len(pred_str))
    if max_len == 0:
        return 0.0
    dist = Levenshtein.distance(gt_str, pred_str)
    return float(dist) / float(max_len)


def extract_table_linear_text(canonical_html: Optional[str]) -> str:
    """Extracts cell text joined by spaces for Table Content NED or cross-category text fallback."""
    if not canonical_html:
        return ""
    soup = BeautifulSoup(canonical_html, "html.parser")
    cells = [td.get_text("", strip=True) for td in soup.find_all("td")]
    return " ".join(c for c in cells if c)


def eval_text_pair(gt_block: DocumentBlock, pred_block: Optional[DocumentBlock]) -> dict[str, Any]:
    """
    Evaluates a single text-bearing block (or missed GT block when pred_block is None).
    """
    gt_text = gt_block.text or ""
    if pred_block is None:
        return {
            "gt_block_id": gt_block.block_id,
            "pred_block_id": None,
            "category": gt_block.category,
            "is_missed_gt": True,
            "gt_char_len": len(gt_text),
            "text_edit_dist": 1.0,
            "text_sim": 0.0,
        }

    pred_text = pred_block.text or pred_block.latex or extract_table_linear_text(pred_block.html) or ""
    edit_dist = normalized_edit_distance(gt_text, pred_text)

    return {
        "gt_block_id": gt_block.block_id,
        "pred_block_id": pred_block.block_id,
        "category": gt_block.category,
        "is_missed_gt": False,
        "gt_char_len": max(len(gt_text), 1),
        "text_edit_dist": round(edit_dist, 6),
        "text_sim": round(1.0 - edit_dist, 6),
    }
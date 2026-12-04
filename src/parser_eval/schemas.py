from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any, Optional

__all__ = [
    "DocumentBlock",
    "MatchedPair",
    "PageAlignmentResult",
    "save_canonical_pages",
    "load_canonical_pages",
    "save_alignment_artifact",
    "load_alignment_artifact",
]


@dataclass
class DocumentBlock:
    """Canonical representation of a layout element common for GT and Predicted."""
    block_id: str
    category: str
    bbox: tuple[float, float, float, float]   # [x0, y0, x1, y1] normalized to [0.0, 1.0]
    reading_order: int
    text: Optional[str] = None
    latex: Optional[str] = None
    html: Optional[str] = None
    image_path: Optional[str] = None
    parent_block_id: Optional[str] = None     # Parent body block_id for captions/footnotes ('parent_son')
    truncated_group_id: Optional[str] = None  # Shared group ID for split paragraphs ('truncated')
    ignore: bool = False


@dataclass
class MatchedPair:
    """Represents one aligned (Ground Truth, Prediction) block pair."""
    gt: DocumentBlock
    pred: DocumentBlock
    iou: float
    category_matched: bool


@dataclass
class PageAlignmentResult:
    """Holds all alignment outcomes, audit counts, and layout metrics for a single page."""
    page_key: str
    matched_pairs: list[MatchedPair] = field(default_factory=list)
    unmatched_gt: list[DocumentBlock] = field(default_factory=list)     # False Negatives (ignore=False only)
    unmatched_pred: list[DocumentBlock] = field(default_factory=list)   # False Positives
    ignored_matches: int = 0
    merged_pred_groups: int = 0                                         # Many Preds -> 1 GT merges
    merged_gt_groups: int = 0                                           # Many GTs -> 1 Pred merges
    total_active_gt: int = 0
    total_pred_after_merge: int = 0
    layout_metrics: dict[str, float | int] = field(default_factory=dict)


def _deserialize_block(raw_dict: dict[str, Any]) -> DocumentBlock:
    """Converts a raw JSON dict back into a DocumentBlock with a 4-float tuple bbox."""
    data = dict(raw_dict)
    data["bbox"] = tuple(data["bbox"])
    return DocumentBlock(**data)


def save_canonical_pages(
    pages_dict: dict[str, list[DocumentBlock]],
    output_path: Path,
) -> None:
    """Serializes {page_key: list[DocumentBlock]} to UTF-8 JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    serializable = {
        page_key: [asdict(block) for block in blocks]
        for page_key, blocks in sorted(pages_dict.items())
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(serializable, f, ensure_ascii=False, indent=2)


def load_canonical_pages(artifact_path: Path) -> dict[str, list[DocumentBlock]]:
    """Deserializes a canonical JSON artifact back into {page_key: list[DocumentBlock]}."""
    with open(artifact_path, "r", encoding="utf-8") as f:
        raw_pages: dict[str, list[dict[str, Any]]] = json.load(f)

    return {
        page_key: [_deserialize_block(item) for item in block_dicts]
        for page_key, block_dicts in raw_pages.items()
    }


def save_alignment_artifact(
    alignment_results: dict[str, PageAlignmentResult],
    output_path: Path,
) -> None:
    """Serializes per-page alignment states and layout metrics to UTF-8 JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, dict[str, Any]] = {}

    for page_key, res in sorted(alignment_results.items()):
        payload[page_key] = {
            "page_key": res.page_key,
            "layout_metrics": res.layout_metrics,
            "audit_counts": {
                "ignored_matches": res.ignored_matches,
                "merged_pred_groups": res.merged_pred_groups,
                "merged_gt_groups": res.merged_gt_groups,
                "total_active_gt": res.total_active_gt,
                "total_pred_after_merge": res.total_pred_after_merge,
            },
            "matched_pairs": [
                {
                    "gt": asdict(pair.gt),
                    "pred": asdict(pair.pred),
                    "iou": round(float(pair.iou), 6),
                    "category_matched": bool(pair.category_matched),
                }
                for pair in res.matched_pairs
            ],
            "unmatched_gt": [asdict(b) for b in res.unmatched_gt],
            "unmatched_pred": [asdict(b) for b in res.unmatched_pred],
        }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def load_alignment_artifact(artifact_path: Path) -> dict[str, PageAlignmentResult]:
    """Loads an alignment JSON artifact into strongly typed PageAlignmentResult objects."""
    with open(artifact_path, "r", encoding="utf-8") as f:
        raw_payload: dict[str, Any] = json.load(f)

    rehydrated: dict[str, PageAlignmentResult] = {}
    for page_key, page_data in raw_payload.items():
        audit = page_data.get("audit_counts", {})
        rehydrated[page_key] = PageAlignmentResult(
            page_key=page_key,
            layout_metrics=page_data.get("layout_metrics", {}),
            ignored_matches=int(audit.get("ignored_matches", 0)),
            merged_pred_groups=int(audit.get("merged_pred_groups", 0)),
            merged_gt_groups=int(audit.get("merged_gt_groups", 0)),
            total_active_gt=int(audit.get("total_active_gt", 0)),
            total_pred_after_merge=int(audit.get("total_pred_after_merge", 0)),
            matched_pairs=[
                MatchedPair(
                    gt=_deserialize_block(pair["gt"]),
                    pred=_deserialize_block(pair["pred"]),
                    iou=float(pair["iou"]),
                    category_matched=bool(pair["category_matched"]),
                )
                for pair in page_data.get("matched_pairs", [])
            ],
            unmatched_gt=[_deserialize_block(b) for b in page_data.get("unmatched_gt", [])],
            unmatched_pred=[_deserialize_block(b) for b in page_data.get("unmatched_pred", [])],
        )

    return rehydrated
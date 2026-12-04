from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from parser_eval.schemas import DocumentBlock

__all__ = [
    "parse_gt_relations",
    "resolve_true_page_dimensions",
    "normalize_omnidoc_bbox",
    "extract_gt_payloads",
    "to_canonical_gt_page",
    "load_omnidocbench_gt",
]


def parse_gt_relations(
    relations: list[dict[str, Any]],
) -> tuple[dict[int, str], dict[int, str]]:
    """
    Parses extra.relation into two lookup maps:
      1. truncated_map: {anno_id: "trunc_<root_id>"} for 'truncated' relations
      2. parent_map:    {child_anno_id: str(parent_anno_id)} for 'parent_son' relations
    """
    parent_uf: dict[int, int] = {}
    parent_map: dict[int, str] = {}

    def find(x: int) -> int:
        while parent_uf.get(x, x) != x:
            parent_uf[x] = parent_uf.get(parent_uf[x], parent_uf[x])
            x = parent_uf[x]
        return x

    for rel in relations:
        rel_type = rel.get("relation_type") or rel.get("relation")
        src = rel.get("source_anno_id")
        tgt = rel.get("target_anno_id")
        if src is None or tgt is None:
            continue

        if rel_type == "truncated":
            root_s, root_t = find(src), find(tgt)
            if root_s != root_t:
                parent_uf[root_t] = root_s

        elif rel_type == "parent_son":
            parent_map[int(tgt)] = str(src)

    truncated_map = {anno_id: f"trunc_{find(anno_id)}" for anno_id in parent_uf}
    return truncated_map, parent_map


def resolve_true_page_dimensions(gt_page: dict[str, Any]) -> tuple[float, float]:
    """Detects and corrects swapped width/height in OmniDocBench page_info."""
    page_info = gt_page["page_info"]
    w = float(page_info["width"])
    h = float(page_info["height"])

    all_xs = [x for det in gt_page.get("layout_dets", []) for x in det["poly"][0::2]]
    all_ys = [y for det in gt_page.get("layout_dets", []) for y in det["poly"][1::2]]

    if all_xs and all_ys:
        max_x, max_y = max(all_xs), max(all_ys)
        if (max_y > h * 1.02 and max_y <= w * 1.02 and max_x <= h * 1.02) or (
            max_x > w * 1.02 and max_x <= h * 1.02 and max_y <= w * 1.02
        ):
            return h, w

    return w, h


def normalize_omnidoc_bbox(
    poly: list[float],
    page_width: float,
    page_height: float,
) -> tuple[float, float, float, float]:
    xs = poly[0::2]
    ys = poly[1::2]
    x0 = min(1.0, max(0.0, min(xs) / page_width))
    y0 = min(1.0, max(0.0, min(ys) / page_height))
    x1 = min(1.0, max(0.0, max(xs) / page_width))
    y1 = min(1.0, max(0.0, max(ys) / page_height))
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def extract_gt_payloads(
    det: dict[str, Any],
    category: str,
) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Routes OmniDocBench GT fields into (text, latex, html)."""
    raw_text = (det.get("text") or "").strip() or None
    raw_latex = (det.get("latex") or "").strip() or None
    raw_html = (det.get("html") or "").strip() or None

    if raw_text is None and category not in {"table", "equation_isolated", "figure"}:
        spans = det.get("line_with_spans") or []
        if spans:
            parts = [
                (s.get("latex") or s.get("text") or "")
                for s in spans
                if not s.get("ignore", False)
            ]
            joined = "".join(parts).strip()
            raw_text = joined or None

    if category == "table":
        return None, raw_latex, raw_html

    if category == "equation_isolated":
        return None, (raw_latex or raw_text), None

    if category == "figure":
        return None, None, None

    return raw_text, raw_latex, raw_html


def to_canonical_gt_page(gt_page: dict[str, Any]) -> tuple[str, list[DocumentBlock]]:
    """Converts one OmniDocBench page dict into (page_key, list[DocumentBlock])."""
    page_info = gt_page["page_info"]
    page_width, page_height = resolve_true_page_dimensions(gt_page)
    page_key = Path(page_info["image_path"]).stem

    relations = (gt_page.get("extra") or {}).get("relation") or []
    trunc_map, parent_map = parse_gt_relations(relations)

    blocks: list[DocumentBlock] = []
    for idx, det in enumerate(gt_page.get("layout_dets", [])):
        anno_id = det.get("anno_id", idx)
        raw_cat = det["category_type"]
        is_ignored = bool(det.get("ignore", False) or raw_cat == "abandon")
        category = "ignore" if is_ignored else raw_cat

        raw_order = det.get("order")
        reading_order = int(raw_order) if raw_order is not None else -1

        text_val, latex_val, html_val = extract_gt_payloads(det, category)

        blocks.append(
            DocumentBlock(
                block_id=str(anno_id),
                category=category,
                bbox=normalize_omnidoc_bbox(det["poly"], page_width, page_height),
                reading_order=reading_order,
                text=text_val,
                latex=latex_val,
                html=html_val,
                image_path=None,
                parent_block_id=parent_map.get(anno_id),
                truncated_group_id=trunc_map.get(anno_id),
                ignore=is_ignored,
            )
        )

    return page_key, blocks


def load_omnidocbench_gt(gt_file: Path) -> dict[str, list[DocumentBlock]]:
    """Loads OmniDocBench JSON and returns {page_key: list[DocumentBlock]}."""
    with open(gt_file, "r", encoding="utf-8") as f:
        ground_truth_pages: list[dict[str, Any]] = json.load(f)

    canonical_gt_pages: dict[str, list[DocumentBlock]] = {}
    for gt_page in ground_truth_pages:
        page_key, blocks = to_canonical_gt_page(gt_page)
        canonical_gt_pages[page_key] = blocks

    return canonical_gt_pages
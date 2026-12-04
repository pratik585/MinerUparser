from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from typing import Optional

from bs4 import BeautifulSoup

from parser_eval.normalization.text_cleaner import clean_text_payload, stitch_text_fragments
from parser_eval.schemas import DocumentBlock, MatchedPair, PageAlignmentResult

__all__ = [
    "clean_html_table_payload",
    "normalize_block_payload",
    "build_normalized_aligned_pages",
]


def clean_html_table_payload(raw_html: Optional[str]) -> Optional[str]:
    """
    Normalizes HTML tables into a canonical DOM string for TEDS and cell-text comparison:
      - Unwraps <thead>, <tbody>, <tfoot> so flat and sectioned tables have identical tree depth
      - Converts <th> to <td> so header cells match uniformly
      - Strips cosmetic attributes (style, class, width, border), retaining only rowspan & colspan
      - Runs clean_text_payload() on the text inside every table cell
    """
    if raw_html is None:
        return None

    soup = BeautifulSoup(raw_html, "html.parser")
    table = soup.find("table")
    if table is None:
        return clean_text_payload(raw_html)

    for wrapper in table.find_all(["thead", "tbody", "tfoot"]):
        wrapper.unwrap()

    for tag in table.find_all(True):
        if tag.name == "th":
            tag.name = "td"

        if tag.name not in {"table", "tr", "td"}:
            tag.unwrap()
            continue

        clean_attrs = {}
        for attr in ("rowspan", "colspan"):
            val = tag.attrs.get(attr)
            if val is not None and str(val).strip() not in {"", "1"}:
                clean_attrs[attr] = str(val).strip()
        tag.attrs = clean_attrs

    for cell in table.find_all("td"):
        raw_cell_text = cell.get_text(" ", strip=True)
        normalized_cell = clean_text_payload(raw_cell_text) or ""
        cell.clear()
        if normalized_cell:
            cell.string = normalized_cell

    canonical_html = "".join(line.strip() for line in str(table).splitlines())
    return canonical_html


def normalize_block_payload(block: DocumentBlock) -> DocumentBlock:
    """Returns a copy of DocumentBlock with normalized text or html based on its category."""
    if block.category in {"figure", "equation_isolated", "ignore"}:
        return block

    if block.category == "table":
        norm_html = clean_html_table_payload(block.html) if block.html else None
        norm_text = clean_text_payload(block.text) if block.text else None
        return replace(block, html=norm_html, text=norm_text)

    norm_text = clean_text_payload(block.text)
    return replace(block, text=norm_text)


def build_normalized_aligned_pages(
    aligned_pages: dict[str, PageAlignmentResult],
) -> dict[str, PageAlignmentResult]:
    """
    Stitches multi-fragment truncated_group_id pairs on each page and normalizes
    all text and table payloads on both matched_pairs and unmatched_gt blocks.
    """
    normalized_pages: dict[str, PageAlignmentResult] = {}

    for page_key, res in sorted(aligned_pages.items()):
        standalone_pairs: list[MatchedPair] = []
        trunc_groups: dict[str, list[MatchedPair]] = defaultdict(list)

        for pair in res.matched_pairs:
            if pair.gt.truncated_group_id and pair.gt.category not in {"table", "figure", "equation_isolated"}:
                trunc_groups[pair.gt.truncated_group_id].append(pair)
            else:
                standalone_pairs.append(pair)

        stitched_pairs: list[MatchedPair] = []
        for _, group_pairs in sorted(trunc_groups.items()):
            ordered = sorted(group_pairs, key=lambda m: (m.gt.reading_order, m.gt.block_id))
            primary = ordered[0]

            merged_gt_text = stitch_text_fragments([m.gt.text or "" for m in ordered])
            merged_pred_text = stitch_text_fragments([m.pred.text or "" for m in ordered])
            avg_iou = sum(m.iou for m in ordered) / len(ordered)

            merged_gt = replace(
                primary.gt,
                block_id="+".join(m.gt.block_id for m in ordered),
                text=merged_gt_text,
            )
            merged_pred = replace(
                primary.pred,
                block_id="+".join(m.pred.block_id for m in ordered),
                text=merged_pred_text,
            )
            stitched_pairs.append(
                MatchedPair(
                    gt=merged_gt,
                    pred=merged_pred,
                    iou=round(avg_iou, 6),
                    category_matched=all(m.category_matched for m in ordered),
                )
            )

        norm_matched = [
            MatchedPair(
                gt=normalize_block_payload(m.gt),
                pred=normalize_block_payload(m.pred),
                iou=m.iou,
                category_matched=m.category_matched,
            )
            for m in (standalone_pairs + stitched_pairs)
        ]
        norm_unmatched_gt = [normalize_block_payload(g) for g in res.unmatched_gt]

        normalized_pages[page_key] = PageAlignmentResult(
            page_key=res.page_key,
            layout_metrics=res.layout_metrics,
            ignored_matches=res.ignored_matches,
            merged_pred_groups=res.merged_pred_groups,
            merged_gt_groups=res.merged_gt_groups,
            total_active_gt=res.total_active_gt,
            total_pred_after_merge=res.total_pred_after_merge,
            matched_pairs=norm_matched,
            unmatched_gt=norm_unmatched_gt,
            unmatched_pred=res.unmatched_pred,
        )

    return normalized_pages
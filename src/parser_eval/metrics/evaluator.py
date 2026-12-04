from __future__ import annotations

from collections import defaultdict
from typing import Any

import numpy as np

from parser_eval.metrics.order_metrics import eval_reading_order
from parser_eval.metrics.table_metrics import eval_table_pair
from parser_eval.metrics.text_metrics import eval_text_pair
from parser_eval.schemas import PageAlignmentResult

__all__ = [
    "SKIPPED_CONTENT_CATEGORIES",
    "run_full_evaluation",
]

SKIPPED_CONTENT_CATEGORIES = {"figure", "equation_isolated", "ignore"}


def run_full_evaluation(
    normalized_pages: dict[str, PageAlignmentResult],
) -> dict[str, Any]:
    """Runs end-to-end penalty-adjusted Text, Table, and Reading Order evaluation across all pages."""
    page_reports: dict[str, Any] = {}

    all_text_evals: list[dict[str, Any]] = []
    all_table_evals: list[dict[str, Any]] = []
    all_ro_evals: list[dict[str, Any]] = []
    by_category_text: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for page_key, res in sorted(normalized_pages.items()):
        page_text_evals: list[dict[str, Any]] = []
        page_table_evals: list[dict[str, Any]] = []

        for pair in res.matched_pairs:
            cat = pair.gt.category
            if cat in SKIPPED_CONTENT_CATEGORIES:
                continue
            elif cat == "table":
                t_res = eval_table_pair(pair.gt, pair.pred)
                page_table_evals.append(t_res)
                all_table_evals.append(t_res)
            else:
                txt_res = eval_text_pair(pair.gt, pair.pred)
                page_text_evals.append(txt_res)
                all_text_evals.append(txt_res)
                by_category_text[cat].append(txt_res)

        for missed_gt in res.unmatched_gt:
            cat = missed_gt.category
            if cat in SKIPPED_CONTENT_CATEGORIES:
                continue
            elif cat == "table":
                t_res = eval_table_pair(missed_gt, None)
                page_table_evals.append(t_res)
                all_table_evals.append(t_res)
            else:
                txt_res = eval_text_pair(missed_gt, None)
                page_text_evals.append(txt_res)
                all_text_evals.append(txt_res)
                by_category_text[cat].append(txt_res)

        ro_res = eval_reading_order(res.matched_pairs)
        all_ro_evals.append(ro_res)

        page_text_ed = float(np.mean([x["text_edit_dist"] for x in page_text_evals])) if page_text_evals else None
        page_table_teds = float(np.mean([x["table_teds"] for x in page_table_evals])) if page_table_evals else None
        page_table_teds_s = float(np.mean([x["table_teds_struct"] for x in page_table_evals])) if page_table_evals else None
        page_table_ed = float(np.mean([x["table_edit_dist"] for x in page_table_evals])) if page_table_evals else None

        page_reports[page_key] = {
            "page_key": page_key,
            "layout_metrics": res.layout_metrics,
            "summary_metrics": {
                "text_edit_dist": round(page_text_ed, 4) if page_text_ed is not None else None,
                "text_sim": round(1.0 - page_text_ed, 4) if page_text_ed is not None else None,
                "table_teds": round(page_table_teds, 4) if page_table_teds is not None else None,
                "table_teds_struct": round(page_table_teds_s, 4) if page_table_teds_s is not None else None,
                "table_edit_dist": round(page_table_ed, 4) if page_table_ed is not None else None,
                "read_order_edit_dist": round(ro_res["read_order_edit_dist"], 4),
                "read_order_sim": round(ro_res["read_order_sim"], 4),
                "kendall_tau": round(ro_res["kendall_tau"], 4),
            },
            "block_details": {
                "text_blocks": page_text_evals,
                "table_blocks": page_table_evals,
                "reading_order": ro_res,
            },
        }

    corpus_text_ed_block = float(np.mean([x["text_edit_dist"] for x in all_text_evals]))
    total_chars = sum(max(x["gt_char_len"], 1) for x in all_text_evals)
    corpus_text_ed_weighted = sum(
        x["text_edit_dist"] * max(x["gt_char_len"], 1) for x in all_text_evals
    ) / total_chars

    corpus_table_teds = float(np.mean([x["table_teds"] for x in all_table_evals])) if all_table_evals else 0.0
    corpus_table_teds_s = float(np.mean([x["table_teds_struct"] for x in all_table_evals])) if all_table_evals else 0.0
    corpus_table_ed = float(np.mean([x["table_edit_dist"] for x in all_table_evals])) if all_table_evals else 0.0

    corpus_ro_ed = float(np.mean([x["read_order_edit_dist"] for x in all_ro_evals]))
    corpus_ro_tau = float(np.mean([x["kendall_tau"] for x in all_ro_evals]))

    category_breakdown = {}
    for cat, items in sorted(by_category_text.items()):
        cat_ed = float(np.mean([x["text_edit_dist"] for x in items]))
        category_breakdown[cat] = {
            "count": len(items),
            "missed_gt": sum(1 for x in items if x["is_missed_gt"]),
            "text_edit_dist": round(cat_ed, 4),
            "text_sim": round(1.0 - cat_ed, 4),
        }

    partial_composite = (((1.0 - corpus_text_ed_block) * 100.0) + (corpus_table_teds * 100.0)) / 2.0

    corpus_summary = {
        "evaluation_mode": "end_to_end_penalty_adjusted",
        "total_pages": len(page_reports),
        "total_text_blocks_evaluated": len(all_text_evals),
        "total_tables_evaluated": len(all_table_evals),
        "text_edit_dist_block_avg": round(corpus_text_ed_block, 4),
        "text_sim_block_avg": round(1.0 - corpus_text_ed_block, 4),
        "text_edit_dist_char_weighted": round(corpus_text_ed_weighted, 4),
        "text_sim_char_weighted": round(1.0 - corpus_text_ed_weighted, 4),
        "table_teds": round(corpus_table_teds, 4),
        "table_teds_struct": round(corpus_table_teds_s, 4),
        "table_edit_dist": round(corpus_table_ed, 4),
        "table_content_sim": round(1.0 - corpus_table_ed, 4),
        "read_order_edit_dist": round(corpus_ro_ed, 4),
        "read_order_sim": round(1.0 - corpus_ro_ed, 4),
        "read_order_kendall_tau": round(corpus_ro_tau, 4),
        "partial_composite_score_no_cdm": round(partial_composite, 2),
        "by_text_category": category_breakdown,
    }

    return {"corpus_summary": corpus_summary, "pages": page_reports}
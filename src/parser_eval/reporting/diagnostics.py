from __future__ import annotations

from typing import Any

from parser_eval.metrics.order_metrics import MAIN_BODY_FLOW_CATEGORIES
from parser_eval.schemas import PageAlignmentResult

__all__ = ["inspect_bad_parsed_pages"]


def inspect_bad_parsed_pages(
    eval_report: dict[str, Any],
    normalized_pages: dict[str, PageAlignmentResult],
    txt_ed_threshold: float = 0.12,
    ro_ed_threshold: float = 0.10,
    top_k_blocks: int = 4,
) -> None:
    """
    Drills down into pages exceeding text or reading-order error thresholds,
    printing worst-scoring blocks and exact reading-order sequence swaps.
    """
    flagged_pages = []
    for pk, pdata in sorted(eval_report["pages"].items()):
        sm = pdata["summary_metrics"]
        txt_ed = sm["text_edit_dist"] or 0.0
        ro_ed = sm["read_order_edit_dist"] or 0.0
        if txt_ed >= txt_ed_threshold or ro_ed >= ro_ed_threshold:
            flagged_pages.append((txt_ed + ro_ed, pk, pdata))

    flagged_pages.sort(reverse=True)
    print(f"\n[DIAGNOSTICS] Flagged {len(flagged_pages)} outlier pages (TxtED >= {txt_ed_threshold} or RO_ED >= {ro_ed_threshold}):")

    for _, pk, pdata in flagged_pages:
        sm = pdata["summary_metrics"]
        res = normalized_pages[pk]
        print("-" * 100)
        print(
            f"OUTLIER PAGE: {pk}\n"
            f"  TxtED={sm['text_edit_dist']:.4f} | TEDS={sm['table_teds']} | "
            f"RO_ED={sm['read_order_edit_dist']:.4f} | KendallTau={sm['kendall_tau']:.4f}"
        )

        pair_lookup = {m.gt.block_id: m for m in res.matched_pairs}
        missed_lookup = {g.block_id: g for g in res.unmatched_gt}

        bad_blocks = sorted(
            pdata["block_details"]["text_blocks"],
            key=lambda x: x["text_edit_dist"],
            reverse=True,
        )[:top_k_blocks]

        for b in bad_blocks:
            gt_id = b["gt_block_id"]
            if b["is_missed_gt"]:
                gt_blk = missed_lookup[gt_id]
                print(f"  - GT[{gt_id}] ({b['category']}) | EditDist=1.0000 [MISSED IN PRED]")
                print(f"    GT  : {repr((gt_blk.text or '')[:95])}")
            else:
                pair = pair_lookup[gt_id]
                print(
                    f"  - GT[{gt_id}] <-> Pred[{b['pred_block_id']}] ({b['category']}) | "
                    f"EditDist={b['text_edit_dist']:.4f} | IoU={pair.iou:.3f}"
                )
                print(f"    GT  : {repr((pair.gt.text or '')[:95])}")
                print(f"    Pred: {repr((pair.pred.text or '')[:95])}")

        if sm["read_order_edit_dist"] > 0:
            body_pairs = [m for m in res.matched_pairs if m.gt.category in MAIN_BODY_FLOW_CATEGORIES]
            gt_sorted = sorted(
                body_pairs,
                key=lambda m: (m.gt.reading_order if m.gt.reading_order >= 0 else 10**9, m.gt.bbox[1], m.gt.bbox[0]),
            )
            pred_sorted = sorted(
                body_pairs,
                key=lambda m: (m.pred.reading_order if m.pred.reading_order >= 0 else 10**9, m.pred.bbox[1], m.pred.bbox[0]),
            )
            print("  - GT Order  :", [f"GT[{m.gt.block_id}](ord={m.gt.reading_order})" for m in gt_sorted])
            print("  - Pred Order:", [f"GT[{m.gt.block_id}](pred_ord={m.pred.reading_order})" for m in pred_sorted])
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

__all__ = ["export_evaluation_artifacts"]


def export_evaluation_artifacts(
    eval_report: dict[str, Any],
    output_dir: Path,
    parser_name: str = "mineru",
) -> dict[str, Path]:
    """
    Exports evaluation results into four standalone artifacts namespaced by parser_name:
      1. eval_results_<parser>.json         : Complete structured JSON report
      2. eval_summary_report_<parser>.txt   : Fixed-width plain-text console scoreboard
      3. eval_summary_report_<parser>.md    : GitHub-ready Markdown tables
      4. eval_page_scoreboard_<parser>.csv  : Flat per-page metrics CSV
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    cs = eval_report["corpus_summary"]
    pages = eval_report["pages"]

    # 1. Complete JSON report
    json_path = output_dir / f"eval_results_{parser_name}.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(eval_report, f, ensure_ascii=False, indent=2)

    # 2. Fixed-width plain-text report
    txt_lines: list[str] = []
    header = (
        f"{'Page Key':64s} | {'TxtED↓':>6s} | {'TEDS↑':>6s} | {'TEDS-S↑':>7s} | "
        f"{'TblED↓':>6s} | {'RO_ED↓':>6s} | {'Tau↑':>6s}"
    )
    txt_lines.append(header)
    txt_lines.append("-" * len(header))

    for pk, pdata in sorted(pages.items()):
        sm = pdata["summary_metrics"]
        txt_s = f"{sm['text_edit_dist']:6.4f}" if sm["text_edit_dist"] is not None else "   N/A"
        teds_s = f"{sm['table_teds']:6.4f}" if sm["table_teds"] is not None else "   N/A"
        tedss_s = f"{sm['table_teds_struct']:7.4f}" if sm["table_teds_struct"] is not None else "    N/A"
        tbled_s = f"{sm['table_edit_dist']:6.4f}" if sm["table_edit_dist"] is not None else "   N/A"
        txt_lines.append(
            f"{pk:64s} | {txt_s} | {teds_s} | {tedss_s} | "
            f"{tbled_s} | {sm['read_order_edit_dist']:6.4f} | {sm['kendall_tau']:6.4f}"
        )

    txt_lines.append("\n" + "=" * 80)
    txt_lines.append(f"   CORPUS-WIDE EVALUATION SUMMARY [{parser_name.upper()}] (END-TO-END PENALTY)   ")
    txt_lines.append("=" * 80)
    txt_lines.append(f"Text Edit Dist (Block Avg) ↓   : {cs['text_edit_dist_block_avg']:.4f}  (Sim ↑: {cs['text_sim_block_avg']:.2%})")
    txt_lines.append(f"Text Edit Dist (Char-Wtd)  ↓   : {cs['text_edit_dist_char_weighted']:.4f}  (Sim ↑: {cs['text_sim_char_weighted']:.2%})")
    txt_lines.append(f"Table TEDS (Full)          ↑   : {cs['table_teds']:.4f}  ({cs['table_teds']*100:.2f}%)")
    txt_lines.append(f"Table TEDS-S (Structure)   ↑   : {cs['table_teds_struct']:.4f}  ({cs['table_teds_struct']*100:.2f}%)")
    txt_lines.append(f"Table Content Edit Dist    ↓   : {cs['table_edit_dist']:.4f}  (Sim ↑: {cs['table_content_sim']:.2%})")
    txt_lines.append(f"Reading Order Edit Dist    ↓   : {cs['read_order_edit_dist']:.4f}  (Sim ↑: {cs['read_order_sim']:.2%})")
    txt_lines.append(f"Reading Order Kendall Tau  ↑   : {cs['read_order_kendall_tau']:.4f}")
    txt_lines.append(f"Partial Composite (Text+Tbl) ↑ : {cs['partial_composite_score_no_cdm']:.2f} / 100")

    txt_lines.append("\n--- Per-Category Text Breakdown ---")
    for cat, stats in cs["by_text_category"].items():
        txt_lines.append(
            f"  {cat:18s} | N={stats['count']:3d} (Missed={stats['missed_gt']}) | "
            f"EditDist ↓ = {stats['text_edit_dist']:.4f} | Sim ↑ = {stats['text_sim']:.2%}"
        )

    txt_path = output_dir / f"eval_summary_report_{parser_name}.txt"
    txt_path.write_text("\n".join(txt_lines) + "\n", encoding="utf-8")

    # 3. Markdown report
    md_lines: list[str] = [
        f"# OmniDocBench Evaluation Report — `{parser_name}` (End-to-End Penalty-Adjusted)",
        "",
        "## Corpus-Wide Summary",
        "",
        "| Metric | Score | Complement / Notes |",
        "| :--- | :---: | :--- |",
        f"| **Text Edit Dist (Block Avg) ↓** | `{cs['text_edit_dist_block_avg']:.4f}` | Similarity ↑: **{cs['text_sim_block_avg']:.2%}** ({cs['total_text_blocks_evaluated']} blocks) |",
        f"| **Text Edit Dist (Char-Weighted) ↓** | `{cs['text_edit_dist_char_weighted']:.4f}` | Similarity ↑: **{cs['text_sim_char_weighted']:.2%}** |",
        f"| **Table TEDS (Full) ↑** | `{cs['table_teds']:.4f}` | **{cs['table_teds']*100:.2f}%** ({cs['total_tables_evaluated']} tables) |",
        f"| **Table TEDS-S (Structure) ↑** | `{cs['table_teds_struct']:.4f}` | **{cs['table_teds_struct']*100:.2f}%** |",
        f"| **Table Content Edit Dist ↓** | `{cs['table_edit_dist']:.4f}` | Content Sim ↑: **{cs['table_content_sim']:.2%}** |",
        f"| **Reading Order Edit Dist ↓** | `{cs['read_order_edit_dist']:.4f}` | Similarity ↑: **{cs['read_order_sim']:.2%}** |",
        f"| **Reading Order Kendall Tau ↑** | `{cs['read_order_kendall_tau']:.4f}` | Rank correlation |",
        f"| **Partial Composite (Text + Table) ↑** | `{cs['partial_composite_score_no_cdm']:.2f} / 100` | Formula CDM deferred on Windows |",
        "",
        "## Per-Category Text Breakdown",
        "",
        "| Category | Count | Missed GT | Text Edit Dist ↓ | Text Similarity ↑ |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]
    for cat, stats in cs["by_text_category"].items():
        md_lines.append(
            f"| `{cat}` | {stats['count']} | {stats['missed_gt']} | "
            f"`{stats['text_edit_dist']:.4f}` | **{stats['text_sim']:.2%}** |"
        )

    md_lines.extend([
        "",
        "## Per-Page Scoreboard",
        "",
        "| Page Key | TxtED ↓ | TEDS ↑ | TEDS-S ↑ | TblED ↓ | RO_ED ↓ | Kendall Tau ↑ |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    for pk, pdata in sorted(pages.items()):
        sm = pdata["summary_metrics"]
        txt_s = f"`{sm['text_edit_dist']:.4f}`" if sm["text_edit_dist"] is not None else "N/A"
        teds_s = f"`{sm['table_teds']:.4f}`" if sm["table_teds"] is not None else "N/A"
        tedss_s = f"`{sm['table_teds_struct']:.4f}`" if sm["table_teds_struct"] is not None else "N/A"
        tbled_s = f"`{sm['table_edit_dist']:.4f}`" if sm["table_edit_dist"] is not None else "N/A"
        md_lines.append(
            f"| `{pk}` | {txt_s} | {teds_s} | {tedss_s} | "
            f"{tbled_s} | `{sm['read_order_edit_dist']:.4f}` | `{sm['kendall_tau']:.4f}` |"
        )

    md_path = output_dir / f"eval_summary_report_{parser_name}.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    # 4. Flat CSV scoreboard
    csv_path = output_dir / f"eval_page_scoreboard_{parser_name}.csv"
    fieldnames = [
        "page_key",
        "spatial_f1",
        "strict_category_f1",
        "mean_iou",
        "text_edit_dist",
        "text_sim",
        "table_teds",
        "table_teds_struct",
        "table_edit_dist",
        "read_order_edit_dist",
        "read_order_sim",
        "kendall_tau",
    ]
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for pk, pdata in sorted(pages.items()):
            lm = pdata["layout_metrics"]
            sm = pdata["summary_metrics"]
            writer.writerow({
                "page_key": pk,
                "spatial_f1": lm.get("spatial_f1"),
                "strict_category_f1": lm.get("strict_category_f1"),
                "mean_iou": lm.get("mean_iou"),
                "text_edit_dist": sm["text_edit_dist"],
                "text_sim": sm["text_sim"],
                "table_teds": sm["table_teds"],
                "table_teds_struct": sm["table_teds_struct"],
                "table_edit_dist": sm["table_edit_dist"],
                "read_order_edit_dist": sm["read_order_edit_dist"],
                "read_order_sim": sm["read_order_sim"],
                "kendall_tau": sm["kendall_tau"],
            })

    return {
        "json": json_path,
        "txt": txt_path,
        "md": md_path,
        "csv": csv_path,
    }
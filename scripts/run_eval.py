from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import yaml

from parser_eval.adapters import MinerUAdapter, ParserAdapter, load_omnidocbench_gt
from parser_eval.alignment import align_corpus
from parser_eval.metrics import run_full_evaluation
from parser_eval.normalization import build_normalized_aligned_pages
from parser_eval.reporting import export_evaluation_artifacts, inspect_bad_parsed_pages
from parser_eval.schemas import save_alignment_artifact, save_canonical_pages


def _resolve_adapter(parser_name: str) -> ParserAdapter:
    registry: dict[str, ParserAdapter] = {
        "mineru": MinerUAdapter(),
    }
    key = parser_name.lower().strip()
    if key not in registry:
        raise ValueError(f"Unsupported parser '{parser_name}'. Available: {sorted(registry.keys())}")
    return registry[key]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run end-to-end document parser evaluation against OmniDocBench.")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/eval_config.yaml"),
        help="Path to YAML evaluation config file.",
    )
    parser.add_argument(
        "--diagnostics",
        action="store_true",
        help="Print detailed worst-block and reading-order diagnostics for outlier pages.",
    )
    args = parser.parse_args()

    with open(args.config, "r", encoding="utf-8") as f:
        cfg: dict[str, Any] = yaml.safe_load(f)

    parser_name: str = cfg.get("parser_name", "mineru")
    paths_cfg = cfg["paths"]
    align_cfg = cfg.get("alignment", {})
    eval_cfg = cfg.get("evaluation", {})

    gt_file = Path(paths_cfg["ground_truth_file"])
    pred_dir = Path(paths_cfg["predictions_dir"])
    artifacts_dir = Path(paths_cfg["artifacts_dir"])

    print("=" * 80)
    print(f"DOCUMENT PARSER EVALUATION PIPELINE  |  Parser: {parser_name.upper()}")
    print("=" * 80)

    # --------------------------------------------------------------------------
    # STAGE 1: Ingestion & Canonical Block Normalization
    # --------------------------------------------------------------------------
    print("\n[Stage 1/3] Ingesting Ground Truth & Parser Predictions...")
    gt_pages = load_omnidocbench_gt(gt_file)
    adapter = _resolve_adapter(parser_name)
    pred_pages = adapter.load_pages(pred_dir)

    matched_keys = sorted(set(gt_pages) & set(pred_pages))
    missing_in_pred = sorted(set(gt_pages) - set(pred_pages))
    extra_in_pred = sorted(set(pred_pages) - set(gt_pages))

    print(f"  GT pages loaded     : {len(gt_pages)}")
    print(f"  Pred pages loaded   : {len(pred_pages)}")
    print(f"  Matched page keys   : {len(matched_keys)} (Missing={len(missing_in_pred)}, Extra={len(extra_in_pred)})")

    gt_canon_path = artifacts_dir / "canonical_blocks" / "canonical_gt_demo.json"
    pred_canon_path = artifacts_dir / "canonical_blocks" / f"canonical_{parser_name}_demo.json"
    save_canonical_pages(gt_pages, gt_canon_path)
    save_canonical_pages(pred_pages, pred_canon_path)
    print(f"  Saved Stage 1 JSONs : {gt_canon_path}, {pred_canon_path}")

    # --------------------------------------------------------------------------
    # STAGE 2: Bidirectional Spatial Alignment & Layout Scoring
    # --------------------------------------------------------------------------
    print("\n[Stage 2/3] Running Bidirectional Spatial Alignment & Layout Scoring...")
    aligned_pages, layout_summary = align_corpus(gt_pages, pred_pages, align_cfg=align_cfg)

    print(
        f"  Matched Pairs (TP)  : {layout_summary['matched_pairs']} | "
        f"Missed GT (FN): {layout_summary['unmatched_gt']} | "
        f"Extra Pred (FP): {layout_summary['unmatched_pred']}"
    )
    print(
        f"  Split Merges        : Pred(M->1)={layout_summary['merged_pred_groups']}, "
        f"GT(1->M)={layout_summary['merged_gt_groups']}"
    )
    print(
        f"  Spatial Layout F1   : {layout_summary['spatial_f1']:.4f} "
        f"(Prec={layout_summary['spatial_precision']:.4f}, Rec={layout_summary['spatial_recall']:.4f}) | "
        f"Mean IoU={layout_summary['mean_iou']:.4f}"
    )

    aligned_path = artifacts_dir / "matched_pair" / f"aligned_pages_{parser_name}.json"
    save_alignment_artifact(aligned_pages, aligned_path)
    print(f"  Saved Stage 2 JSON  : {aligned_path}")

    # --------------------------------------------------------------------------
    # STAGE 3: Payload Normalization, Content Metrics & Report Export
    # --------------------------------------------------------------------------
    print("\n[Stage 3/3] Normalizing Payloads & Computing Content/Reading-Order Metrics...")
    normalized_pages = build_normalized_aligned_pages(aligned_pages)
    norm_aligned_path = artifacts_dir / "matched_pair" / f"aligned_pages_{parser_name}_normalized.json"
    save_alignment_artifact(normalized_pages, norm_aligned_path)

    eval_report = run_full_evaluation(normalized_pages)
    cs = eval_report["corpus_summary"]

    print("-" * 80)
    print(f"  Text Edit Dist (Block Avg) ↓   : {cs['text_edit_dist_block_avg']:.4f}  (Sim ↑: {cs['text_sim_block_avg']:.2%})")
    print(f"  Text Edit Dist (Char-Wtd)  ↓   : {cs['text_edit_dist_char_weighted']:.4f}  (Sim ↑: {cs['text_sim_char_weighted']:.2%})")
    print(f"  Table TEDS (Full)          ↑   : {cs['table_teds']:.4f}  ({cs['table_teds']*100:.2f}%)")
    print(f"  Table TEDS-S (Structure)   ↑   : {cs['table_teds_struct']:.4f}  ({cs['table_teds_struct']*100:.2f}%)")
    print(f"  Table Content Edit Dist    ↓   : {cs['table_edit_dist']:.4f}  (Sim ↑: {cs['table_content_sim']:.2%})")
    print(f"  Reading Order Edit Dist    ↓   : {cs['read_order_edit_dist']:.4f}  (Sim ↑: {cs['read_order_sim']:.2%})")
    print(f"  Reading Order Kendall Tau  ↑   : {cs['read_order_kendall_tau']:.4f}")
    print(f"  Partial Composite (Text+Tbl) ↑ : {cs['partial_composite_score_no_cdm']:.2f} / 100")
    print("-" * 80)

    exported = export_evaluation_artifacts(
        eval_report=eval_report,
        output_dir=artifacts_dir / "evaluation",
        parser_name=parser_name,
    )
    print("  Exported Evaluation Artifacts:")
    for fmt, out_path in exported.items():
        print(f"    - [{fmt.upper():4s}] {out_path}")

    if args.diagnostics:
        inspect_bad_parsed_pages(
            eval_report=eval_report,
            normalized_pages=normalized_pages,
            txt_ed_threshold=float(eval_cfg.get("bad_page_txt_ed_thresh", 0.12)),
            ro_ed_threshold=float(eval_cfg.get("bad_page_ro_ed_thresh", 0.10)),
            top_k_blocks=int(eval_cfg.get("bad_page_top_k_blocks", 4)),
        )

    print("\nPipeline completed successfully.")


if __name__ == "__main__":
    main()
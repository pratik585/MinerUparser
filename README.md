# Document Parser Evaluation Engine (`parser-eval`)

An end-to-end, adapter-driven Python evaluation harness for benchmarking document intelligence and PDF parsing engines (starting with **MinerU**) against **OmniDocBench** ground-truth annotations.

Unlike naive evaluation scripts that only score matched blocks—artificially inflating accuracy when a parser drops difficult headers, captions, or footnotes—this engine enforces **end-to-end penalty-adjusted scoring**, bidirectional spatial granularity alignment, and automated failure-mode diagnostics to inform production RAG ingestion routing.

---

## Key Capabilities

* **Parser-Agnostic Ingestion (`ParserAdapter` Protocol):** Normalizes heterogeneous parser outputs (nested container blocks, split spans, raw HTML tables) and OmniDocBench ground truth (including automatic swapped `width`/`height` page metadata correction and `truncated`/`parent_son` relation graphs) into a unified `DocumentBlock` schema.
* **Bidirectional Spatial Alignment:** Solves `Many-to-1` (over-segmented predictions) and `1-to-Many` (merged ground-truth blocks such as isolated equations + equation tags) granularity mismatches prior to 1-to-1 Hungarian bipartite matching (`scipy.optimize.linear_sum_assignment`).
* **Three-Tier Payload Normalization:**
  * **Text & Inline Math:** AST-based LaTeX-to-Unicode conversion (`pylatexenc`), domain symbol mapping, structural macro unwrapping, Unicode NFKC normalization, and CJK-aware whitespace/fragment stitching.
  * **HTML Tables:** Canonical DOM normalization (`BeautifulSoup4`) unwrapping `<thead>`/`<tbody>`/`<tfoot>`, standardizing `<th>` $\rightarrow$ `<td>`, stripping cosmetic attributes while preserving `rowspan`/`colspan`, and normalizing cell text.
* **Multi-Modal Evaluation Suite:**
  * **Layout Detection:** Spatial (category-agnostic), Strict Category-Aware, and Body-Only Precision/Recall/F1 + Mean IoU.
  * **Text Recognition:** Block-average and character-weighted Normalized Edit Distance (`RapidFuzz`).
  * **Table Structure & Content:** Full **TEDS**, Structure-Only **TEDS-S** (`APTED`), and linearized cell-content Edit Distance.
  * **Reading Order:** Main-body sequence Edit Distance and **Kendall's $\tau$** rank correlation.
* **Failure-Mode Outlier Diagnostics:** Automatically flags degraded pages and prints block-level diffs and reading-order sequence inversions.

---

## Architecture & Repository Layout

```text
MinerUparser/
├── configs/
│   └── eval_config.yaml               # Paths, IoU/merge thresholds, and diagnostic cutoffs
├── scripts/
│   └── run_eval.py                    # End-to-end CLI runner (Stages 1 -> 3)
├── src/
│   └── parser_eval/
│       ├── schemas.py                 # Canonical DocumentBlock, MatchedPair & JSON I/O
│       ├── adapters/
│       │   ├── base.py                # ParserAdapter runtime protocol
│       │   ├── mineru.py              # MinerU JSON flattener & canonical adapter
│       │   └── omnidocbench.py        # OmniDocBench GT adapter & relation parser
│       ├── alignment/
│       │   ├── geometry.py            # IoU, IoP, IoG & bounding-box sanitization
│       │   ├── merging.py             # Bidirectional split-block merging (M->1 & 1->M)
│       │   └── matcher.py             # Hungarian assignment & layout metric rollups
│       ├── normalization/
│       │   ├── text_cleaner.py        # 3-tier LaTeX AST / Unicode / CJK normalizer
│       │   └── table_cleaner.py       # DOM table canonicalizer & truncated-group stitcher
│       ├── metrics/
│       │   ├── text_metrics.py        # Normalized Edit Distance (NED)
│       │   ├── table_metrics.py       # APTED TEDS & TEDS-S tree-edit similarity
│       │   ├── order_metrics.py       # Reading-order NED & Kendall's Tau
│       │   └── evaluator.py           # End-to-end penalty-adjusted corpus aggregator
│       └── reporting/
│           ├── exporters.py           # JSON, TXT, Markdown & CSV scoreboard exporters
│           └── diagnostics.py         # Outlier page & reading-order swap drill-down



├── artifacts/
│   ├── canonical_blocks/              # Stage 1 normalized GT & parser block JSONs
│   ├── matched_pair/                  # Stage 2 & 3 aligned & payload-normalized JSONs
│   └── evaluation/                    # Final scoreboards (JSON, MD, CSV, TXT)
└── pyproject.toml


## MinerU Benchmark Results (OmniDocBench 18-Page Demo Set)

Evaluated in `end_to_end_penalty_adjusted` mode, where unmatched active ground-truth blocks incur worst-case penalties (`EditDist = 1.0`, `TEDS = 0.0`) to reflect true end-to-end RAG ingestion completeness:

### Corpus-Wide Summary

| Metric | Score | Complement / Notes |
| :--- | :---: | :--- |
| **Spatial Layout F1 ↑** | **`0.9900`** | `346 TP`, `3 FN`, `4 FP` (`Precision = 98.86%`, `Recall = 99.14%`, `mIoU = 0.8928`) |
| **Bidirectional Split Merges** | **`41`** | `23` Pred (`M -> 1`) + `18` GT (`1 -> M`) granularity mismatches resolved |
| **Text Edit Dist (Block Avg) ↓** | **`0.1797`** | Text Similarity ↑: **`82.03%`** (`311` blocks evaluated) |
| **Text Edit Dist (Char-Weighted) ↓** | **`0.2296`** | Text Similarity ↑: **`77.04%`** |
| **Table TEDS (Full) ↑** | **`0.9728`** | **`97.28%`** combined HTML grid + cell content accuracy (`10` tables) |
| **Table TEDS-S (Structure) ↑** | **`0.9850`** | **`98.50%`** pure cell/span topology accuracy |
| **Table Content Edit Dist ↓** | **`0.0215`** | Linearized cell content similarity ↑: **`97.85%`** |
| **Reading Order Edit Dist ↓** | **`0.0665`** | Reading order similarity ↑: **`93.35%`** |
| **Reading Order Kendall's $\tau$ ↑** | **`0.9167`** | Rank correlation across main-body layout flow |
| **Partial Composite (Text + Table) ↑** | **`89.66 / 100`** | Formula CDM excluded on Windows |

> **Full Reports:** See [`artifacts/evaluation/eval_summary_report_mineru.md`](artifacts/evaluation/eval_summary_report_mineru.md) for per-category and per-page tables, or [`artifacts/evaluation/eval_page_scoreboard_mineru.csv`](artifacts/evaluation/eval_page_scoreboard_mineru.csv) for flat tabular metrics.

---

## Quickstart

### 1. Environment Setup (`uv` + Python 3.11+)
Clone the repository, create an isolated virtual environment, and install `parser-eval` in editable mode:

```powershell
git clone [https://github.com/pratik585/MinerUparser.git](https://github.com/pratik585/MinerUparser.git)
cd MinerUparser

uv venv
.venv\Scripts\activate
uv pip install -e .

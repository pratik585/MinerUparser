# OmniDocBench Evaluation Report — `mineru` (End-to-End Penalty-Adjusted)

## Corpus-Wide Summary

| Metric | Score | Complement / Notes |
| :--- | :---: | :--- |
| **Text Edit Dist (Block Avg) ↓** | `0.1797` | Similarity ↑: **82.03%** (311 blocks) |
| **Text Edit Dist (Char-Weighted) ↓** | `0.2296` | Similarity ↑: **77.04%** |
| **Table TEDS (Full) ↑** | `0.9728` | **97.28%** (10 tables) |
| **Table TEDS-S (Structure) ↑** | `0.9850` | **98.50%** |
| **Table Content Edit Dist ↓** | `0.0215` | Content Sim ↑: **97.85%** |
| **Reading Order Edit Dist ↓** | `0.0665` | Similarity ↑: **93.35%** |
| **Reading Order Kendall Tau ↑** | `0.9167` | Rank correlation |
| **Partial Composite (Text + Table) ↑** | `89.66 / 100` | Formula CDM deferred on Windows |

## Per-Category Text Breakdown

| Category | Count | Missed GT | Text Edit Dist ↓ | Text Similarity ↑ |
| :--- | :---: | :---: | :---: | :---: |
| `figure_caption` | 7 | 0 | `0.1362` | **86.38%** |
| `figure_footnote` | 1 | 0 | `0.0000` | **100.00%** |
| `footer` | 6 | 0 | `0.0245` | **97.55%** |
| `header` | 23 | 3 | `0.1901` | **80.99%** |
| `page_footnote` | 1 | 0 | `0.0105` | **98.95%** |
| `page_number` | 15 | 0 | `0.0444` | **95.56%** |
| `table_caption` | 8 | 0 | `0.0443` | **95.57%** |
| `table_footnote` | 1 | 0 | `0.0000` | **100.00%** |
| `text_block` | 195 | 0 | `0.2431` | **75.69%** |
| `title` | 54 | 0 | `0.0364` | **96.36%** |

## Per-Page Scoreboard

| Page Key | TxtED ↓ | TEDS ↑ | TEDS-S ↑ | TblED ↓ | RO_ED ↓ | Kendall Tau ↑ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `docstructbench_dianzishu_zhongwenzaixian-o.O-60599898.pdf_30` | `0.0009` | N/A | N/A | N/A | `0.2500` | `0.7143` |
| `docstructbench_dianzishu_zhongwenzaixian-o.O-61520814.pdf_185` | `0.0168` | `0.9939` | `1.0000` | `0.0078` | `0.0000` | `1.0000` |
| `docstructbench_dianzishu_zhongwenzaixian-o.O-61522235.pdf_170` | `0.0048` | `0.9800` | `1.0000` | `0.0142` | `0.0000` | `1.0000` |
| `docstructbench_dianzishu_zhongwenzaixian-o.O-61569294.pdf_128` | `0.2383` | N/A | N/A | N/A | `0.8000` | `-0.2000` |
| `docstructbench_llm-raw-scihub-o.O-j.chroma.2005.05.085.pdf_4` | `0.0177` | `1.0000` | `1.0000` | `0.0000` | `0.0000` | `1.0000` |
| `docstructbench_llm-raw-scihub-o.O-j.physletb.2004.06.101.pdf_3` | `0.0164` | N/A | N/A | N/A | `0.0000` | `1.0000` |
| `eastmoney_62b4149b1612ce28d20f26cd5c5b2e18f80b26fca6e4452e090376a2fe72eae3.pdf_0` | `0.0144` | `0.9315` | `0.9595` | `0.0679` | `0.0000` | `1.0000` |
| `jiaocaineedrop_Chapter9.pdf_46` | `0.1198` | `1.0000` | `1.0000` | `0.0000` | `0.0000` | `1.0000` |
| `jiaocaineedrop_Evans_PDE_Solution_Chapter_6_Second-Order_Elliptic_Equations.pdf_5` | `0.0398` | N/A | N/A | N/A | `0.0000` | `1.0000` |
| `jiaocaineedrop_jiaocai_needrop_en_1898` | `0.0183` | `1.0000` | `1.0000` | `0.0000` | `0.0000` | `1.0000` |
| `jiaocaineedrop_jiaocai_needrop_en_3361` | `0.1229` | N/A | N/A | N/A | `0.0714` | `0.9947` |
| `newspaper_1cddf9d22ca549f3a86cf1512a3110cc_1` | `0.4862` | N/A | N/A | N/A | `0.0750` | `0.9918` |
| `newspaper_5e266dfd9c498cab274e12a7b4a75755_4` | `0.1444` | N/A | N/A | N/A | `0.0000` | `1.0000` |
| `notes_1ba14cb325bc448f7201b20502ecf2b5_15` | `0.2101` | `0.9767` | `1.0000` | `0.0345` | `0.0000` | `1.0000` |
| `notes_f7f010b78016aeebd76e56d9283eb67f_49` | `0.0618` | `0.9834` | `1.0000` | `0.0226` | `0.0000` | `1.0000` |
| `yanbaopptmerge_0c79d327060dbf9f1582d03c235dadb039533a19091d2c0d24f2ad95d267f79b.pdf_2` | `0.0063` | `0.9310` | `0.9310` | `0.0000` | `0.0000` | `1.0000` |
| `yanbaopptmerge_SE05.pdf_7` | `0.0261` | N/A | N/A | N/A | `0.0000` | `1.0000` |
| `yanbaopptmerge_yanbaoPPT_145` | `0.0089` | N/A | N/A | N/A | `0.0000` | `1.0000` |

from __future__ import annotations

from typing import Any, Optional

from apted import APTED, Config
from bs4 import BeautifulSoup

from parser_eval.metrics.text_metrics import extract_table_linear_text, normalized_edit_distance
from parser_eval.schemas import DocumentBlock

__all__ = [
    "compute_teds",
    "eval_table_pair",
]


class _TableTreeNode:
    """Lightweight DOM node for APTED Tree-Edit-Distance-based Similarity (TEDS)."""

    def __init__(self, tag: str, colspan: str = "", rowspan: str = "", content: str = ""):
        self.tag = tag
        self.colspan = colspan
        self.rowspan = rowspan
        self.content = content
        self.children: list[_TableTreeNode] = []

    def size(self) -> int:
        return 1 + sum(child.size() for child in self.children)


class _TEDSConfig(Config):
    """Official TEDS cost model (Zhong et al., ICDAR 2020 / OmniDocBench)."""

    def rename(self, node1: _TableTreeNode, node2: _TableTreeNode) -> float:
        if (
            node1.tag != node2.tag
            or node1.colspan != node2.colspan
            or node1.rowspan != node2.rowspan
        ):
            return 1.0
        if node1.tag == "td":
            return normalized_edit_distance(node1.content, node2.content)
        return 0.0

    def delete(self, node: _TableTreeNode) -> float:
        return 1.0

    def insert(self, node: _TableTreeNode) -> float:
        return 1.0


def _html_to_teds_tree(canonical_html: str, include_content: bool = True) -> _TableTreeNode:
    """Converts normalized canonical HTML into a _TableTreeNode tree."""
    soup = BeautifulSoup(canonical_html, "html.parser")
    table_tag = soup.find("table")
    if table_tag is None:
        return _TableTreeNode("table")

    def _build(el: Any) -> _TableTreeNode:
        colspan = str(el.attrs.get("colspan", ""))
        rowspan = str(el.attrs.get("rowspan", ""))
        text = el.get_text("", strip=True) if (el.name == "td" and include_content) else ""
        node = _TableTreeNode(el.name, colspan=colspan, rowspan=rowspan, content=text)
        for child in el.find_all(recursive=False):
            if child.name in {"tr", "td"}:
                node.children.append(_build(child))
        return node

    return _build(table_tag)


def compute_teds(gt_html: Optional[str], pred_html: Optional[str], include_content: bool = True) -> float:
    """
    Computes TEDS (include_content=True) or TEDS-S (include_content=False) in [0.0, 1.0] (higher is better).
    """
    if not gt_html and not pred_html:
        return 1.0
    if not gt_html or not pred_html:
        return 0.0

    tree_gt = _html_to_teds_tree(gt_html, include_content=include_content)
    tree_pred = _html_to_teds_tree(pred_html, include_content=include_content)
    max_nodes = max(tree_gt.size(), tree_pred.size())
    if max_nodes == 0:
        return 1.0

    edit_dist = APTED(tree_gt, tree_pred, _TEDSConfig()).compute_edit_distance()
    return max(0.0, 1.0 - (float(edit_dist) / float(max_nodes)))


def eval_table_pair(gt_block: DocumentBlock, pred_block: Optional[DocumentBlock]) -> dict[str, Any]:
    """
    Evaluates a single table block (or missed GT table when pred_block is None).
    """
    gt_html = gt_block.html or ""
    gt_linear_text = extract_table_linear_text(gt_html)

    if pred_block is None:
        return {
            "gt_block_id": gt_block.block_id,
            "pred_block_id": None,
            "is_missed_gt": True,
            "table_teds": 0.0,
            "table_teds_struct": 0.0,
            "table_edit_dist": 1.0,
            "table_content_sim": 0.0,
        }

    pred_html = pred_block.html
    teds_full = compute_teds(gt_html, pred_html, include_content=True)
    teds_struct = compute_teds(gt_html, pred_html, include_content=False)

    pred_linear_text = extract_table_linear_text(pred_html) if pred_html else (pred_block.text or "")
    content_edit_dist = normalized_edit_distance(gt_linear_text, pred_linear_text)

    return {
        "gt_block_id": gt_block.block_id,
        "pred_block_id": pred_block.block_id,
        "is_missed_gt": False,
        "table_teds": round(teds_full, 6),
        "table_teds_struct": round(teds_struct, 6),
        "table_edit_dist": round(content_edit_dist, 6),
        "table_content_sim": round(1.0 - content_edit_dist, 6),
    }
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

from parser_eval.schemas import DocumentBlock

__all__ = [
    "MinerUAdapter",
    "flatten_mineru_page_blocks",
    "extract_mineru_payloads",
    "to_canonical_mineru_block",
]

CONTAINER_TYPES = {"image", "table", "chart", "code", "list", "index"}
BODY_SUBTYPES = {"image_body", "table_body", "chart_body", "code_body", "algorithm_body"}
ANNOTATION_SUBTYPES = {
    "image_caption", "image_footnote",
    "table_caption", "table_footnote",
    "chart_caption", "chart_footnote",
    "code_caption", "code_footnote",
}

MINERU_TO_CANONICAL: dict[str, str] = {
    "doc_title": "title",
    "paragraph_title": "title",
    "text": "text_block",
    "equation": "equation_isolated",
    "table_body": "table",
    "table_caption": "table_caption",
    "table_footnote": "table_footnote",
    "image_body": "figure",
    "image_caption": "figure_caption",
    "image_footnote": "figure_footnote",
    "chart_body": "figure",
    "chart_caption": "figure_caption",
    "chart_footnote": "figure_footnote",
    "code_body": "code_txt",
    "algorithm_body": "code_txt",
    "code_caption": "code_txt_caption",
    "header": "header",
    "footer": "footer",
    "page_number": "page_number",
    "page_footnote": "page_footnote",
    "aside_text": "abandon",
}


def flatten_mineru_page_blocks(page_blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Unpacks container blocks and injects '_parent_block_id' onto child captions/footnotes."""
    flattened: list[dict[str, Any]] = []

    for block in page_blocks:
        block_type = block.get("type")

        if block_type in CONTAINER_TYPES:
            children = block.get("content", [])

            body_id: Optional[str] = None
            for child in children:
                if child.get("type") in BODY_SUBTYPES and child.get("index") is not None:
                    body_id = str(child["index"])
                    break
            if body_id is None and block.get("index") is not None:
                body_id = str(block["index"])

            for sub_block in children:
                sub_type = sub_block.get("type")
                if sub_type in CONTAINER_TYPES:
                    flattened.extend(sub_block.get("content", []))
                else:
                    enriched = dict(sub_block)
                    if sub_type in ANNOTATION_SUBTYPES and body_id is not None:
                        enriched["_parent_block_id"] = body_id
                    flattened.append(enriched)
        else:
            flattened.append(block)

    return flattened


def extract_mineru_payloads(
    raw_block: dict[str, Any],
    category: str,
) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Routes MinerU block content into (text, latex, html) based on canonical category."""
    raw_content = raw_block.get("content")

    if category == "table":
        html_str = raw_content.strip() if isinstance(raw_content, str) and raw_content.strip() else None
        return None, None, html_str

    if category == "equation_isolated":
        if isinstance(raw_content, str):
            return None, (raw_content.strip() or None), None
        if isinstance(raw_content, list):
            joined = "".join(span.get("content", "") for span in raw_content).strip()
            return None, (joined or None), None
        return None, None, None

    if category == "figure":
        return None, None, None

    if isinstance(raw_content, str):
        return (raw_content.strip() or None), None, None

    if isinstance(raw_content, list):
        parts: list[str] = []
        for span in raw_content:
            span_type = span.get("type")
            span_text = span.get("content", "")
            if span_type == "equation_inline":
                parts.append(f"${span_text}$")
            elif span_type == "code_inline":
                parts.append(f"`{span_text}`")
            elif span_type == "hyperlink":
                link_text = "".join(s.get("content", "") for s in span.get("content", []))
                parts.append(link_text)
            else:
                parts.append(span_text)
        joined = "".join(parts).strip()
        return (joined or None), None, None

    return None, None, None


def to_canonical_mineru_block(raw_block: dict[str, Any], fallback_order: int) -> DocumentBlock:
    raw_type = raw_block["type"]
    category = MINERU_TO_CANONICAL[raw_type]
    order = raw_block.get("index") if raw_block.get("index") is not None else fallback_order
    x0, y0, x1, y1 = raw_block["bbox"]

    text_val, latex_val, html_val = extract_mineru_payloads(raw_block, category)

    return DocumentBlock(
        block_id=str(order),
        category=category,
        bbox=(float(x0), float(y0), float(x1), float(y1)),
        reading_order=int(order),
        text=text_val,
        latex=latex_val,
        html=html_val,
        image_path=raw_block.get("image_path"),
        parent_block_id=raw_block.get("_parent_block_id"),
        truncated_group_id=None,
        ignore=(category == "abandon"),
    )


class MinerUAdapter:
    """ParserAdapter implementation for MinerU JSON outputs."""

    parser_name: str = "mineru"

    def load_pages(self, source_path: Path) -> dict[str, list[DocumentBlock]]:
        canonical_pages: dict[str, list[DocumentBlock]] = {}

        for filename in sorted(os.listdir(source_path)):
            if not filename.endswith(".json"):
                continue

            file_path = source_path / filename
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            page_key = Path(filename).stem
            for page in data.get("pages", []):
                flattened_blocks = flatten_mineru_page_blocks(page.get("blocks", []))
                canonical_pages[page_key] = [
                    to_canonical_mineru_block(raw_block, fallback_order=idx)
                    for idx, raw_block in enumerate(flattened_blocks)
                ]

        return canonical_pages
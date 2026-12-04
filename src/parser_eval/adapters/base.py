from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from parser_eval.schemas import DocumentBlock

__all__ = ["ParserAdapter"]


@runtime_checkable
class ParserAdapter(Protocol):
    """Contract that every parser ingestion adapter (MinerU, Docling, etc.) must satisfy."""

    parser_name: str

    def load_pages(self, source_path: Path) -> dict[str, list[DocumentBlock]]:
        """Reads raw parser outputs from disk and returns {page_key: list[DocumentBlock]}."""
        ...
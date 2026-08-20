"""Extract Kaithi-Hindi training pairs from normalized PDF text."""

from __future__ import annotations

from dataclasses import dataclass

from backend.services.pair_parsers import (
    parse_delimited_lines,
    parse_labeled_blocks,
    parse_line_pairs,
    parse_vertical_page_pairs,
)


@dataclass(frozen=True)
class PairExtractionResult:
    records: tuple[dict, ...]
    strategy: str | None = None


class PairExtractionService:
    """Parse line-based, table, side-by-side, and labeled Kaithi-Hindi layouts."""

    _PARSERS: tuple[tuple[str, object], ...] = (
        ("labeled_blocks", parse_labeled_blocks),
        ("delimited_lines", parse_delimited_lines),
        ("vertical_page_pairs", parse_vertical_page_pairs),
        ("line_pairs", parse_line_pairs),
    )

    def extract(self, text: str) -> PairExtractionResult:
        for strategy, parser in self._PARSERS:
            records = parser(text)
            if records:
                return PairExtractionResult(records=tuple(records), strategy=strategy)
        return PairExtractionResult(records=())

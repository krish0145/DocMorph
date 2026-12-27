"""Shared parser and validator for user-supplied PDF page ranges."""

from __future__ import annotations

import re

from app.core.exceptions import ValidationError

_RANGE_PART_RE = re.compile(r"^\s*(\d+)\s*(?:[-–—]\s*(\d+)\s*)?$")


def parse_page_selection(expr: str, total_pages: int) -> list[int]:
    """Parse expressions like '1', '1-5', '1,3,7', '2-5,8,10-12' into sorted 1-based pages."""
    if total_pages <= 0:
        raise ValidationError("Document contains no pages.", code="EMPTY_PDF")
    cleaned = (expr or "").strip()
    if not cleaned:
        raise ValidationError(
            "Please specify at least one page number or range.", code="INVALID_PAGE_RANGE"
        )

    selected: set[int] = set()
    for part in cleaned.split(","):
        part = part.strip()
        if not part:
            continue
        match = _RANGE_PART_RE.match(part)
        if not match:
            raise ValidationError(
                f"Invalid page range syntax: '{part}'.",
                code="INVALID_PAGE_RANGE",
                recovery_hint="Use formats like 1, 1-5, 1,3,7 or 2-5,8,10-12.",
            )
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) is not None else start
        if start < 1 or end < 1:
            raise ValidationError("Page numbers must start at 1.", code="INVALID_PAGE_RANGE")
        if start > end:
            raise ValidationError(
                f"Invalid range '{start}-{end}': start page exceeds end page.",
                code="INVALID_PAGE_RANGE",
            )
        if end > total_pages:
            raise ValidationError(
                f"Page {end} exceeds the document's total page count ({total_pages}).",
                code="INVALID_PAGE_RANGE",
            )
        selected.update(range(start, end + 1))

    if not selected:
        raise ValidationError("No valid pages were selected.", code="INVALID_PAGE_RANGE")
    return sorted(selected)


def parse_split_ranges(expr: str, total_pages: int) -> list[tuple[int, int]]:
    """Parse custom ranges into separate (start, end) 1-based tuples for Split PDF."""
    cleaned = (expr or "").strip()
    if not cleaned:
        raise ValidationError("Please enter one or more page ranges.", code="INVALID_PAGE_RANGE")

    ranges: list[tuple[int, int]] = []
    for part in cleaned.split(","):
        part = part.strip()
        if not part:
            continue
        match = _RANGE_PART_RE.match(part)
        if not match:
            raise ValidationError(
                f"Invalid range '{part}'.",
                code="INVALID_PAGE_RANGE",
                recovery_hint="Example: 1-3, 4-6, 7",
            )
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) is not None else start
        if start < 1 or end > total_pages or start > end:
            raise ValidationError(
                f"Range '{part}' is invalid for a {total_pages}-page PDF.",
                code="INVALID_PAGE_RANGE",
            )
        ranges.append((start, end))

    if not ranges:
        raise ValidationError("No valid ranges found.", code="INVALID_PAGE_RANGE")
    return ranges

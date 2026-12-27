"""Smart Date Replace service supporting common numeric and textual date formats.

Reuses Smart Replace engines so:
- PDF dates undergo true content-stream redaction removal.
- DOCX dates undergo full OOXML run-preserving replacement (all headers/footers/tables).
- Legacy .DOC converts cleanly via LibreOffice before detection/replacement.
- Ambiguous dates (e.g., 05/08/2026 where both day and month <= 12) are explicitly flagged.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from docx import Document as DocxDocument

from app.config import Settings
from app.core.document_store import DocumentRecord
from app.core.exceptions import ValidationError
from app.core.job_manager import JobRecord
from app.services.smart_replace import (
    ReplaceRule,
    _ensure_doc_as_docx,
    _extract_paragraph_segments,
    _iter_docx_xml_paragraphs,
    smart_replace_task,
)
from app.utils.page_ranges import parse_page_selection

_MONTH_NAMES = [
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
_MONTH_ABBR = [m[:3] for m in _MONTH_NAMES]
_MONTH_MAP = {name.lower(): idx for idx, name in enumerate(_MONTH_NAMES) if name}
_MONTH_MAP.update({abbr.lower(): idx for idx, abbr in enumerate(_MONTH_ABBR) if abbr})
_MONTH_MAP["sept"] = 9

_DATE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("iso", re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")),
    ("dmy_slash", re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")),
    ("dmy_dash", re.compile(r"\b(\d{1,2})-(\d{1,2})-(\d{4})\b")),
    ("dmy_dot", re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")),
    (
        "d_month_y",
        re.compile(
            r"\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|"
            r"September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)"
            r",?\s+(\d{4})\b",
            re.IGNORECASE,
        ),
    ),
    (
        "month_d_y",
        re.compile(
            r"\b(January|February|March|April|May|June|July|August|September|October|"
            r"November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)"
            r"\s+(\d{1,2}),?\s+(\d{4})\b",
            re.IGNORECASE,
        ),
    ),
]


def _classify_date_match(pattern_key: str, m: re.Match[str]) -> tuple[str, bool, str | None]:
    """Return (matched_str, is_ambiguous, normalized_iso_or_None)."""
    raw = m.group(0)
    ambiguous = False
    iso: str | None = None
    try:
        if pattern_key == "iso":
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            iso = dt.date(y, mo, d).isoformat()
        elif pattern_key in {"dmy_slash", "dmy_dash", "dmy_dot"}:
            a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if 1 <= a <= 12 and 1 <= b <= 12 and a != b:
                ambiguous = True
            # Assume DD/MM/YYYY as primary default when valid
            if 1 <= b <= 12 and 1 <= a <= 31:
                iso = dt.date(y, b, a).isoformat()
            elif 1 <= a <= 12 and 1 <= b <= 31:
                iso = dt.date(y, a, b).isoformat()
        elif pattern_key == "d_month_y":
            d, mo_s, y = int(m.group(1)), m.group(2).lower(), int(m.group(3))
            iso = dt.date(y, _MONTH_MAP[mo_s], d).isoformat()
        elif pattern_key == "month_d_y":
            mo_s, d, y = m.group(1).lower(), int(m.group(2)), int(m.group(3))
            iso = dt.date(y, _MONTH_MAP[mo_s], d).isoformat()
    except ValueError:
        return raw, True, None
    return raw, ambiguous, iso


def parse_replacement_date(value: str) -> dt.date:
    """Parse YYYY-MM-DD or DD/MM/YYYY strictly, validating real calendar dates and leap years."""
    cleaned = value.strip()
    dmy_match = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", cleaned)
    if dmy_match:
        d, m, y = int(dmy_match.group(1)), int(dmy_match.group(2)), int(dmy_match.group(3))
        try:
            return dt.date(y, m, d)
        except ValueError as exc:
            raise ValidationError(
                f"Invalid calendar date '{cleaned}'. Check day, month, and leap year.",
                code="INVALID_DATE",
            ) from exc
    try:
        return dt.date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValidationError(
            f"Invalid replacement date '{value}'. Use DD/MM/YYYY or YYYY-MM-DD format.",
            code="INVALID_DATE",
        ) from exc


def format_date_like(template_raw: str, new_date: str) -> str:
    """Format DD/MM/YYYY or YYYY-MM-DD `new_date` matching the visual pattern of `template_raw`."""
    parsed = parse_replacement_date(new_date)

    for key, pat in _DATE_PATTERNS:
        m = pat.fullmatch(template_raw.strip())
        if not m:
            continue
        if key == "iso":
            return parsed.isoformat()
        if key == "dmy_slash":
            pad = len(m.group(1)) == 2 or len(m.group(2)) == 2
            return (
                f"{parsed.day:02d}/{parsed.month:02d}/{parsed.year}"
                if pad
                else f"{parsed.day}/{parsed.month}/{parsed.year}"
            )
        if key == "dmy_dash":
            return f"{parsed.day:02d}-{parsed.month:02d}-{parsed.year}"
        if key == "dmy_dot":
            return f"{parsed.day:02d}.{parsed.month:02d}.{parsed.year}"
        if key == "d_month_y":
            mo_token = m.group(2)
            full_name = len(mo_token) > 4
            comma = "," if "," in template_raw else ""
            mo_out = _MONTH_NAMES[parsed.month] if full_name else _MONTH_ABBR[parsed.month]
            return f"{parsed.day} {mo_out}{comma} {parsed.year}"
        if key == "month_d_y":
            mo_token = m.group(1)
            full_name = len(mo_token) > 4
            comma = "," if "," in template_raw else ""
            mo_out = _MONTH_NAMES[parsed.month] if full_name else _MONTH_ABBR[parsed.month]
            return f"{mo_out} {parsed.day}{comma} {parsed.year}"

    return parsed.isoformat()


def detect_dates_in_document(
    document: DocumentRecord,
    *,
    page_range: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Scan PDF, DOCX, or DOC for common date tokens and flag ambiguous numeric dates."""
    import pymupdf

    if document.is_encrypted:
        raise ValidationError(
            "Cannot scan a password-protected document.", code="PASSWORD_REQUIRED"
        )

    found: list[dict[str, Any]] = []
    seen_unique: dict[str, dict[str, Any]] = {}

    def _scan_text(text: str, page_num: int, location: str) -> None:
        for key, pat in _DATE_PATTERNS:
            for m in pat.finditer(text):
                raw, ambiguous, iso = _classify_date_match(key, m)
                if raw not in seen_unique:
                    seen_unique[raw] = {
                        "date_text": raw,
                        "format_key": key,
                        "iso_guess": iso,
                        "ambiguous": ambiguous,
                        "count": 0,
                        "pages": [],
                        "locations": [],
                    }
                entry = seen_unique[raw]
                entry["count"] += 1
                if page_num not in entry["pages"]:
                    entry["pages"].append(page_num)
                if location not in entry["locations"]:
                    entry["locations"].append(location)
                found.append({"date_text": raw, "page": page_num, "location": location})

    if document.extension == ".pdf":
        doc = pymupdf.open(str(document.file_path))
        try:
            pages = (
                parse_page_selection(page_range, doc.page_count)
                if page_range and page_range.strip()
                else list(range(1, doc.page_count + 1))
            )
            for pno in pages:
                _scan_text(doc[pno - 1].get_text("text") or "", pno, f"Page {pno}")
        finally:
            doc.close()
    elif document.extension in {".docx", ".doc"}:
        docx_path = (
            _ensure_doc_as_docx(document, settings)
            if document.extension == ".doc"
            else document.file_path
        )
        wdoc = DocxDocument(str(docx_path))
        for _loc_id, label, p_elem in _iter_docx_xml_paragraphs(wdoc):
            txt, _segs = _extract_paragraph_segments(p_elem)
            if txt:
                _scan_text(txt, 1, label)
    else:
        raise ValidationError("Smart Date Replace supports PDF, DOCX, and DOC files.")

    unique_dates = list(seen_unique.values())
    return {
        "document_type": document.extension.lstrip("."),
        "total_occurrences": len(found),
        "unique_dates_count": len(unique_dates),
        "dates": unique_dates,
        "has_ambiguous": any(d["ambiguous"] for d in unique_dates),
    }


def apply_date_replace_task(
    job: JobRecord,
    document: DocumentRecord,
    *,
    replacements: list[dict[str, Any]],
    page_range: str | None = None,
    output_filename: str | None = None,
    settings: Settings | None = None,
) -> None:
    """Apply explicit date replacements preserving original date formatting."""
    if not replacements:
        raise ValidationError("Select at least one date to replace.")

    rules: list[ReplaceRule] = []
    for idx, item in enumerate(replacements, start=1):
        old_raw = str(item.get("old_date", "")).strip()
        new_iso = str(item.get("new_date", "")).strip()
        new_literal = str(item.get("replacement_text", "")).strip()
        if not old_raw:
            continue
        formatted_new = new_literal if new_literal else format_date_like(old_raw, new_iso)
        rules.append(
            ReplaceRule(
                rule_id=f"date_{idx}",
                find_text=old_raw,
                replace_text=formatted_new,
                case_sensitive=False,
                whole_word=False,
            )
        )

    if not rules:
        raise ValidationError("No valid date replacement rules provided.")

    smart_replace_task(
        job,
        document,
        rules=rules,
        page_range=page_range,
        output_filename=output_filename,
        settings=settings,
    )
    job.metadata["date_mode"] = True
    job.metadata["date_rules"] = [
        {"old_date": r.find_text, "new_date": r.replace_text} for r in rules
    ]

"""
Extracts of a document for a language model, and checks of its answers.

The classification notebooks (03_matching/02, 05_citation_network/02 and 04)
send the model one document with all the identifiers found in it. A document
can run to several hundred thousand characters, so the model reads extracts,
taken in this order of priority:

1. the beginning of the document (parties, subject of the action);
2. its end (the operative part);
3. a window on either side of the first mention of every identifier;
4. the same around every further mention, while the total stays within a limit.

Overlapping windows are merged, and each extract is headed with its character
positions. ``batch_targets`` splits the identifiers of a long document into
several requests, so that parts 1-3 of each request stay within the limit and
no document has to be set aside.

The model copies the identifiers' ``job_id`` back with its answers. It
occasionally drops, adds or replaces a character of a ``job_id``;
``repair_job_ids`` maps such a copy to the requested one when the pairing is
unambiguous, and ``results_by_job_id`` accepts a reply in which some
identifiers are missing (only those are then retried).
"""

from __future__ import annotations

import json
import re
from typing import Any, Iterable

__all__ = [
    "clean_model_text", "parse_hit_spans", "merge_intervals", "BudgetExceededError",
    "build_document_input", "batch_targets", "one_edit_apart", "repair_job_ids", "results_by_job_id",
]

_ILLEGAL_MODEL_CHARS_RE = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]")


class BudgetExceededError(Exception):
    """The required extracts alone exceed the character limit."""


def clean_model_text(text: Any) -> str:
    """Remove control characters, keep line structure."""
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    return _ILLEGAL_MODEL_CHARS_RE.sub("", text).encode("utf-8", errors="replace").decode("utf-8")


def parse_hit_spans(value: Any) -> list[tuple[int, int]]:
    """``[[start, end], ...]`` as stored in ``hit_spans_json``."""
    try:
        raw = json.loads(str(value or "[]"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid hit_spans_json: {value!r}") from exc
    spans = []
    for item in raw:
        if not isinstance(item, list) or len(item) != 2:
            raise ValueError(f"Invalid hit span: {item!r}")
        start, end = int(item[0]), int(item[1])
        if start < 0 or end < start:
            raise ValueError(f"Invalid hit span boundaries: {item!r}")
        spans.append((start, end))
    return spans


def merge_intervals(intervals: Iterable[tuple[int, int]], *, text_length: int) -> list[tuple[int, int]]:
    """Clip to the text and merge overlapping intervals."""
    clipped = sorted((max(0, int(s)), min(text_length, int(e)))
                     for s, e in intervals if int(e) > 0 and int(s) < text_length)
    merged: list[list[int]] = []
    for start, end in clipped:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(s, e) for s, e in merged]


def _size(intervals: list[tuple[int, int]]) -> int:
    return sum(e - s for s, e in intervals)


def _windows(row: dict[str, Any], text_length: int, hit_context: int) -> list[tuple[int, int]]:
    spans = parse_hit_spans(row["hit_spans_json"])
    if not spans:
        raise ValueError(f"Identifier {row['job_id']} has no stored hit positions")
    for s, e in spans:
        if s > text_length or e > text_length:
            raise ValueError(f"Stored regex span [{s}, {e}] exceeds the text length {text_length:,}. "
                             "Rerun the regex notebook if the text changed.")
    return [(max(0, s - hit_context), min(text_length, e + hit_context)) for s, e in spans]


def batch_targets(rows: list[dict[str, Any]], *, text_length: int, beginning: int, ending: int,
                  hit_context: int, max_chars: int, max_targets: int) -> list[list[dict[str, Any]]]:
    """Split the identifiers of one document into requests.

    Identifiers are taken in the order of their first mention; a request is
    closed when one more identifier would make parts 1-3 exceed ``max_chars``
    or the request would hold more than ``max_targets`` identifiers."""
    anchors = [(0, min(beginning, text_length)), (max(0, text_length - ending), text_length)]
    ordered = sorted(rows, key=lambda r: _windows(r, text_length, hit_context)[0][0])
    batches, current, required = [], [], list(anchors)
    for row in ordered:
        first = _windows(row, text_length, hit_context)[0]
        candidate = merge_intervals(required + [first], text_length=text_length)
        if current and (len(current) >= max_targets or _size(candidate) > max_chars):
            batches.append(current)
            current, required = [], list(anchors)
            candidate = merge_intervals(required + [first], text_length=text_length)
        current.append(row)
        required = candidate
    if current:
        batches.append(current)
    return batches


def build_document_input(source_text: str, rows: list[dict[str, Any]], *, beginning: int, ending: int,
                         hit_context: int, max_chars: int, kind: str) -> tuple[str, list[tuple[int, int]]]:
    """The extracts for the identifiers ``rows`` of one document, and their positions.

    ``kind`` names the identifiers in the heading ("Court-case reference").
    Raises ``BudgetExceededError`` if parts 1-3 alone exceed ``max_chars``."""
    text = clean_model_text(source_text)
    n = len(text)
    required = [(0, min(beginning, n)), (max(0, n - ending), n)]
    extra = []
    for row in rows:
        windows = _windows(row, n, hit_context)
        required.append(windows[0])
        extra.extend(windows[1:])
    selected = merge_intervals(required, text_length=n)
    if _size(selected) > max_chars:
        raise BudgetExceededError(f"Required input ({_size(selected):,} chars) exceeds {max_chars:,} "
                                  f"for {len(rows)} identifiers.")
    for interval in extra:
        candidate = merge_intervals(selected + [interval], text_length=n)
        if _size(candidate) <= max_chars:
            selected = candidate
    sections = [f"The extracts below contain the beginning and ending of the document plus local "
                f"context around every detected {kind}. Overlapping windows have been merged."]
    for index, (s, e) in enumerate(selected, start=1):
        sections.extend(["", f"===== SOURCE CHARACTERS {s}:{e} | SECTION {index}/{len(selected)} =====", text[s:e]])
    return clean_model_text("\n".join(sections)), selected


def one_edit_apart(a: str, b: str) -> bool:
    """True if one job_id is the other with one character replaced,
    or with one or two characters dropped."""
    if a == b or abs(len(a) - len(b)) > 2:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    remaining = iter(long_)
    return all(ch in remaining for ch in short)


def repair_job_ids(by_id: dict[str, dict], expected: set[str]) -> dict[str, dict]:
    """Map job_ids copied with one character wrong to the requested ones, if unambiguous."""
    missing = expected - set(by_id)
    for returned in sorted(set(by_id) - expected):
        matches = [job_id for job_id in missing if one_edit_apart(returned, job_id)]
        if len(matches) == 1 and not any(one_edit_apart(returned, other) for other in expected - {matches[0]}):
            item = by_id.pop(returned)
            item["job_id"] = matches[0]
            by_id[matches[0]] = item
            missing.discard(matches[0])
    return by_id


def results_by_job_id(parsed: Any, expected: set[str]) -> dict[str, dict]:
    """The answers of one reply by job_id, after repairing mistyped job_ids.

    Raises ``ValueError`` if the reply has no results list, a duplicate or an
    unknown job_id, or no answer at all; identifiers left out are simply
    absent from the result."""
    results = parsed.get("results") if isinstance(parsed, dict) else None
    if not isinstance(results, list):
        raise ValueError("Response does not contain a results list")
    by_id: dict[str, dict] = {}
    for item in results:
        if not isinstance(item, dict):
            raise ValueError("Response contains a non-object result")
        job_id = str(item.get("job_id", "")).strip()
        if not job_id:
            raise ValueError("Response result is missing job_id")
        if job_id in by_id:
            raise ValueError(f"Duplicate result for job_id {job_id}")
        by_id[job_id] = item
    by_id = repair_job_ids(by_id, expected)
    unknown = set(by_id) - expected
    if unknown:
        raise ValueError(f"Response contains job_ids that were not requested: {sorted(unknown)[:10]}")
    if not by_id:
        raise ValueError("Response contains no result for any requested job_id")
    return by_id


assert one_edit_apart("abcdef0123456789", "abcdef012345678") and not one_edit_apart("abc", "xyz")
assert merge_intervals([(0, 5), (3, 9), (20, 30)], text_length=25) == [(0, 9), (20, 25)]

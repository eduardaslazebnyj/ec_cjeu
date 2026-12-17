"""
JSONL checkpoint files: the restart state of downloads, text extraction and
model runs.

Each long-running notebook appends one JSON record per finished item to a
file under ``logs/<source>/``. On restart it reads the file, keeps the latest
record for each item, and skips items whose record shows the work is done
and its result is still intact on disk. Appending (never rewriting) means an
interrupted run loses at most the line being written; a half-written last
line is skipped when reading.
"""

from __future__ import annotations

import json
import os
import re
import warnings
from pathlib import Path
from typing import Any, Callable, Iterable

from paths import resolve_repo_path
from table_io import is_blank, json_safe, sha256_file

__all__ = [
    "read_jsonl", "append_jsonl", "write_jsonl", "latest_by_key",
    "load_latest", "text_state_is_reusable", "file_state_is_reusable",
    "record_matches",
]

_SHA256_HEX = re.compile(r"[0-9a-f]{64}")


def _same_file(stored: Any, path: Path) -> bool:
    """Whether a path stored in a record names ``path``. Tolerates the older
    ``ec_cjeu/...`` form, Windows separators and absolute paths."""
    resolved = resolve_repo_path(stored)
    return resolved is not None and os.path.abspath(resolved) == os.path.abspath(path)


def read_jsonl(path: Path | str, *, strict: bool = False) -> list[dict[str, Any]]:
    """All records of a JSONL file, in file order; ``[]`` if it does not exist.

    Lines that are not valid JSON (typically a half-written last line after
    an interruption) are skipped with a warning that gives their count. With
    ``strict=True`` they raise ``ValueError`` instead.
    """
    path = Path(path)
    if not path.exists():
        return []

    records: list[dict[str, Any]] = []
    bad_lines: list[int] = []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                if strict:
                    raise ValueError(f"{path.name}, line {line_number}: invalid JSON ({exc})") from exc
                bad_lines.append(line_number)
                continue
            if isinstance(record, dict):
                records.append(record)

    if bad_lines:
        warnings.warn(
            f"{path.name}: skipped {len(bad_lines)} unreadable line(s) "
            f"(first: line {bad_lines[0]}).",
            stacklevel=2,
        )
    return records


def append_jsonl(path: Path | str, record: dict[str, Any], *, sort_keys: bool = True) -> None:
    """Append one record as a JSON line and write it to disk at once.

    Values are passed through ``table_io.json_safe`` first; the folder is
    created if needed.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(json_safe(record), ensure_ascii=False, sort_keys=sort_keys) + "\n"
    # If an interrupted run left a half-written last line, start on a new line
    # so that only that line is lost.
    if path.exists() and path.stat().st_size > 0:
        with path.open("rb") as handle:
            handle.seek(-1, os.SEEK_END)
            if handle.read(1) != b"\n":
                line = "\n" + line
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())


def write_jsonl(path: Path | str, records: Iterable[dict[str, Any]], *, sort_keys: bool = False) -> Path:
    """Write records to a JSONL file, replacing it. Written to a temporary
    file first and then renamed, so an interruption never leaves half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(json_safe(record), ensure_ascii=False, sort_keys=sort_keys) + "\n")
    tmp.replace(path)
    return path


def latest_by_key(
    records: Iterable[dict[str, Any]],
    key: str | Callable[[dict[str, Any]], Any],
    *,
    order_by: str | None = None,
) -> dict[str, dict[str, Any]]:
    """Latest record for each key.

    ``key`` is a field name (e.g. ``"record_id"``) or a function returning the
    key; records whose key is blank are ignored. By default the last record in
    file order wins. With ``order_by`` (e.g. ``"classified_at"``) the record
    with the largest value of that field wins, ties going to the later one.
    """
    get_key = key if callable(key) else (lambda record: record.get(key))
    latest: dict[str, dict[str, Any]] = {}
    for record in records:
        raw_key = get_key(record)
        if is_blank(raw_key):
            continue
        record_key = str(raw_key).strip()
        if order_by is not None and record_key in latest:
            if str(record.get(order_by) or "") < str(latest[record_key].get(order_by) or ""):
                continue
        latest[record_key] = record
    return latest


def load_latest(
    path: Path | str,
    key: str | Callable[[dict[str, Any]], Any],
    *,
    order_by: str | None = None,
) -> dict[str, dict[str, Any]]:
    """``read_jsonl`` followed by ``latest_by_key``."""
    return latest_by_key(read_jsonl(path), key, order_by=order_by)


def text_state_is_reusable(
    record: dict[str, Any] | None,
    *,
    raw_sha256: str,
    text_path: Path,
    path_field: str = "clean_file_path",
    sha_field: str = "clean_sha256",
    ok_statuses: Iterable[str] = ("success", "review"),
    status_field: str = "processing_status",
    version: str | Iterable[str] | None = None,
    version_field: str = "processing_version",
    extra_path_fields: Iterable[str] = (),
    force: bool = False,
) -> bool:
    """True if an earlier text extraction can be reused instead of redone.

    All of these must hold:

    * ``force`` is False and there is a record;
    * its status is one of ``ok_statuses``;
    * if ``version`` is given (one version or several), the record has one of them;
    * the raw file is unchanged (same ``raw_sha256``);
    * the record points at ``text_path`` (stored as ``data/...``, the older
      ``ec_cjeu/data/...`` or with Windows separators) and that file exists,
      is not empty and still has the SHA-256 stored in ``sha_field``;
    * every field in ``extra_path_fields`` (e.g. ``"markdown_path"``) names
      a non-empty file.

    Field names differ between notebooks: the Commission notebooks 04 and 07
    use ``path_field="text_path", sha_field="text_sha256"``; 10 and
    02_court/04 use the defaults.
    """
    if force or not record:
        return False
    if record.get(status_field) not in set(ok_statuses):
        return False
    if version is not None:
        accepted = {version} if isinstance(version, str) else set(version)
        if record.get(version_field) not in accepted:
            return False
    if str(record.get("raw_sha256", "")).lower() != str(raw_sha256).lower():
        return False
    if not _same_file(record.get(path_field), text_path):
        return False
    if not text_path.exists() or text_path.stat().st_size <= 0:
        return False
    for field in extra_path_fields:
        extra = resolve_repo_path(record.get(field))
        if extra is None or not extra.exists() or extra.stat().st_size <= 0:
            return False
    stored_sha = str(record.get(sha_field, "")).lower()
    if not _SHA256_HEX.fullmatch(stored_sha):
        return False
    return sha256_file(text_path) == stored_sha


def file_state_is_reusable(
    record: dict[str, Any] | None,
    *,
    path_field: str = "relative_path",
    ok_statuses: Iterable[str] = ("downloaded", "already_present"),
    status_field: str = "status",
    force: bool = False,
) -> bool:
    """True if an earlier download can be reused: the record's status is one
    of ``ok_statuses`` and the file it names exists and is not empty."""
    if force or not record:
        return False
    if record.get(status_field) not in set(ok_statuses):
        return False
    path = resolve_repo_path(record.get(path_field))
    return bool(path and path.is_file() and path.stat().st_size > 0)


def record_matches(
    record: dict[str, Any] | None,
    *,
    expected: dict[str, Any],
    allowed: dict[str, Iterable[Any]] | None = None,
    require_no_error: bool = True,
    force: bool = False,
) -> bool:
    """True if a stored model result can be reused.

    ``expected`` lists fields that must be equal (e.g. model name,
    classification version, input text hash); ``allowed`` lists fields whose
    value must be in a set (e.g. ``{"document_class": DOCUMENT_CLASSES}``).
    With ``require_no_error`` a non-empty ``error`` field rejects the record.
    """
    if force or not record:
        return False
    if any(record.get(field) != value for field, value in expected.items()):
        return False
    if allowed and any(record.get(field) not in set(values) for field, values in allowed.items()):
        return False
    if require_no_error and str(record.get("error", "") or "").strip():
        return False
    return True
